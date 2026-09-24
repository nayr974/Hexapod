#!/usr/bin/env python3
"""Task 99 Part B: the five production request shapes against a stand-in.

B.1: "the production request shapes, built by the consumers' OWN builders".
Every system prompt, schema and token ceiling below is imported from the
module that ships it -- none is retyped here, because a retyped prompt is a
different prompt and the measurement would be of something the robot does not
send.

  intent         brain.mind_loop.residents  INTENT_SYSTEM / _SCHEMA / _MAX_TOKENS
  preoccupation  mind.preoccupation         SYSTEM + prepare()'s user, MAX_TOKENS
  gist           perception.gist            GIST_SYSTEM / QUESTION / GIST_MAX_TOKENS
  describe       brain.tools.camera         DESCRIBE_SYSTEM / describe_messages
  floor          brain.turn.gates           FLOOR_CLASSIFY_SYS / _SCHEMA / 24 tokens

THE IMAGE IS SYNTHETIC, at the production size (640 px, q85). The brief is
explicit that speed only is taken from it and never quality: it is noise, not
Ryan's house, and nothing about what the model SAYS of it means anything.

TTFT needs the stream, so this speaks the OpenAI-compatible endpoint directly
with stream=True and stream_options.include_usage, rather than through the
gateway -- the gateway returns a parsed object and the first-token moment is
gone by then.
"""
import argparse, base64, io, json, statistics, sys, time

sys.path.insert(0, "/home/ryan/repos/Hexapod/brain/src")
sys.path.insert(0, "/home/ryan/repos/Hexapod/mind/src")
sys.path.insert(0, "/home/ryan/repos/Hexapod/perception/src")
sys.path.insert(0, "/home/ryan/repos/Hexapod/bench/89/gx10-2")

import httpx

from brain.mind_loop.residents import INTENT_MAX_TOKENS, INTENT_SCHEMA, INTENT_SYSTEM
from brain.tools.camera import DEFAULT_QUESTION, DESCRIBE_SYSTEM
from brain.turn.gates import FLOOR_CLASSIFY_MAX_TOKENS
from perception.gist import GIST_MAX_TOKENS, GIST_SYSTEM, QUESTION as GIST_QUESTION
from mind import preoccupation

try:
    from brain.turn.gates import FLOOR_CLASSIFY_SYS, FLOOR_CLASSIFY_SCHEMA
except ImportError:  # the names moved; fail loudly rather than invent a prompt
    raise SystemExit("FLOOR_CLASSIFY_SYS/SCHEMA not importable -- do not retype it")

DESCRIBE_MAX_TOKENS = 600  # tools/config.py: task 88 B.1 moved 220 -> 600, a ceiling


def synthetic_frame() -> bytes:
    """640 px, quality 85 -- the production size. Content is noise on purpose."""
    from PIL import Image
    import random
    rnd = random.Random(99)
    img = Image.new("RGB", (640, 480))
    img.putdata([(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256))
                 for _ in range(640 * 480)])
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


def data_url(jpeg: bytes) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")


def shapes(store_user: str, jpeg: bytes):
    url = data_url(jpeg)
    return {
        "intent": dict(
            messages=[{"role": "system", "content": INTENT_SYSTEM},
                      {"role": "user", "content": "can you grab the blue mug from the shelf"}],
            max_tokens=INTENT_MAX_TOKENS, schema=INTENT_SCHEMA, name="intent"),
        "preoccupation": dict(
            messages=[{"role": "system", "content": preoccupation.SYSTEM},
                      {"role": "user", "content": store_user}],
            max_tokens=preoccupation.MAX_TOKENS, schema=dict(preoccupation.SCHEMA),
            name="preoccupation"),
        "gist": dict(
            messages=[{"role": "system", "content": GIST_SYSTEM},
                      {"role": "user", "content": [
                          {"type": "text", "text": GIST_QUESTION},
                          {"type": "image_url", "image_url": {"url": url}}]}],
            max_tokens=GIST_MAX_TOKENS, schema=None, name="gist"),
        "describe": dict(
            messages=[{"role": "system", "content": DESCRIBE_SYSTEM},
                      {"role": "user", "content": [
                          {"type": "text", "text": DEFAULT_QUESTION},
                          {"type": "image_url", "image_url": {"url": url}}]}],
            max_tokens=DESCRIBE_MAX_TOKENS, schema=None, name="describe"),
        "floor": dict(
            messages=[{"role": "system", "content": FLOOR_CLASSIFY_SYS},
                      {"role": "user", "content":
                       "heard: 'could you pass me that' | present: 1 | gaze: at_robot"}],
            max_tokens=FLOOR_CLASSIFY_MAX_TOKENS, schema=FLOOR_CLASSIFY_SCHEMA,
            name="floor"),
    }


def one(client, base, spec, model):
    #: PRODUCTION SENDS THINKING OFF. brain/gateway/gateway.py:1080 puts
    #: {"enable_thinking": bool(req.thinking)} in chat_template_kwargs, and
    #: JsonRequest.thinking defaults to False (types.py:119). The first run of
    #: this harness omitted the field entirely, so the server used its own
    #: default -- reasoning ON -- and four of five shapes spent their whole
    #: ceiling reasoning and emitted no content. That measured the harness,
    #: not the engine.
    body = {"model": model, "messages": spec["messages"],
            "max_tokens": spec["max_tokens"], "temperature": 0.0,
            "chat_template_kwargs": {"enable_thinking": False},
            "stream": True, "stream_options": {"include_usage": True}}
    if spec["schema"]:
        body["response_format"] = {"type": "json_schema", "json_schema":
                                   {"name": spec["name"], "schema": spec["schema"]}}
    #: Both delta kinds are counted and kept APART. TTFT is the first token of
    #: either kind -- a reasoning token is still the engine answering -- but a
    #: run that produced only reasoning is not the same as one that answered,
    #: and collapsing them is how the first run reported "no rows".
    t0 = time.perf_counter(); ttft = None; usage = None; finish = None
    n_content = 0; n_reason = 0; ttf_content = None
    with client.stream("POST", f"{base}/chat/completions", json=body) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line or not line.startswith("data: "):
                continue
            payload = line[6:]
            if payload.strip() == "[DONE]":
                break
            d = json.loads(payload)
            if d.get("usage"):
                usage = d["usage"]
            for ch in d.get("choices") or []:
                if ch.get("finish_reason"):
                    finish = ch["finish_reason"]
                d_ = ch.get("delta") or {}
                for kind in ("content", "reasoning"):
                    piece = d_.get(kind)
                    if not piece:
                        continue
                    now_ = time.perf_counter() - t0
                    if ttft is None:
                        ttft = now_
                    if kind == "content":
                        n_content += 1
                        if ttf_content is None:
                            ttf_content = now_
                    else:
                        n_reason += 1
    e2e = time.perf_counter() - t0
    comp = (usage or {}).get("completion_tokens") or 0
    #: The decode window and its DIVISOR are both reported. The first run
    #: printed 177,835 tok/s for the intent shape, which was 80 tokens over a
    #: near-zero interval; a rate whose divisor is not shown cannot be sanity
    #: checked by the person reading it.
    window = e2e - ttft if ttft is not None else None
    dec = (comp / window) if (window and window > 0.02 and comp) else None
    return dict(ttft_ms=None if ttft is None else ttft * 1000,
                ttf_content_ms=None if ttf_content is None else ttf_content * 1000,
                e2e_ms=e2e * 1000, decode_window_s=window,
                prompt_tokens=(usage or {}).get("prompt_tokens"),
                completion_tokens=comp, decode_tps=dec, finish=finish,
                content_deltas=n_content, reasoning_deltas=n_reason)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--label", required=True)
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--model", default="tier-b",
                    help="the served model name, as the recipe sets it")
    a = ap.parse_args()
    base = f"http://127.0.0.1:{a.port}/v1"

    import tempfile, pathlib
    from brain.store import Store
    from driver import seed
    with tempfile.TemporaryDirectory() as td:
        with Store.open(pathlib.Path(td) / "t.db") as store:
            # driver.seed's contract: each beat needs kind, ago_s, text and
            # (for moments) source. Read from the function rather than guessed.
            seed(store, [
                {"kind": "lived", "ago_s": 300.0,
                 "text": "the back gate swung open again", "source": "lived"},
                {"kind": "moment", "ago_s": 200.0,
                 "text": "he checked the latch twice", "source": "felt_unnamed"},
                {"kind": "lived", "ago_s": 100.0,
                 "text": "the gate was still open at dusk", "source": "lived"},
            ])
            p = preoccupation.prepare(store, time.time())
            store_user = p.user if p else "m1 (lived): the back gate swung open again"

    jpeg = synthetic_frame()
    print(f"  synthetic frame: {len(jpeg)} bytes, 640x480 q85")
    todo = shapes(store_user, jpeg)
    if a.only:
        todo = {k: v for k, v in todo.items() if k in a.only.split(",")}

    rows = {}
    with httpx.Client(timeout=180.0) as client:
        for name, spec in todo.items():
            got = []
            for i in range(a.n):
                try:
                    got.append(one(client, base, spec, a.model))
                except Exception as e:                        # noqa: BLE001
                    got.append(dict(error=f"{type(e).__name__}: {e}"))
            ok = [g for g in got if "error" not in g and g.get("ttft_ms") is not None]
            errs = [g for g in got if "error" in g]
            if ok:
                f = lambda k: [g[k] for g in ok if g.get(k) is not None]  # noqa: E731
                answered = [g for g in ok if g.get("content_deltas")]
                rows[name] = dict(
                    n=len(ok), errors=len(errs),
                    answered=len(answered),
                    reasoning_only=len(ok) - len(answered),
                    median_decode_window_s=(statistics.median(f("decode_window_s"))
                                            if f("decode_window_s") else None),
                    ttft_p50=statistics.median(f("ttft_ms")),
                    ttft_p90=sorted(f("ttft_ms"))[int(len(ok) * 0.9) - 1] if len(ok) > 1 else None,
                    e2e_p50=statistics.median(f("e2e_ms")),
                    decode_tps_p50=statistics.median(f("decode_tps")) if f("decode_tps") else None,
                    prompt_tokens=statistics.median(f("prompt_tokens")) if f("prompt_tokens") else None,
                    completion_tokens=statistics.median(f("completion_tokens")),
                    finishes=sorted({g["finish"] for g in ok if g.get("finish")}))
                r = rows[name]
                w = r.get("median_decode_window_s")
                print(f"  {name:14} n={r['n']:2} answered={r['answered']:2} "
                      f"reason_only={r['reasoning_only']:2} err={r['errors']}  "
                      f"TTFT p50 {r['ttft_p50']:7.1f} ms  e2e p50 {r['e2e_p50']:8.1f} ms  "
                      f"decode {r['decode_tps_p50'] or float('nan'):7.1f} tok/s "
                      f"(window {w if w is None else round(w,3)} s)  "
                      f"prompt {r['prompt_tokens']}  compl {r['completion_tokens']}  "
                      f"{','.join(r['finishes'])}")
            else:
                rows[name] = dict(n=0, errors=len(errs),
                                  first_error=errs[0]["error"] if errs else "no rows")
                print(f"  {name:14} ALL FAILED: {rows[name]['first_error'][:110]}")
    if a.out:
        old = json.loads(open(a.out).read()) if __import__("os").path.exists(a.out) else {}
        old[a.label] = rows
        open(a.out, "w").write(json.dumps(old, indent=2) + "\n")
        print(f"  wrote {a.out}")


if __name__ == "__main__":
    main()
