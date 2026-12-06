"""Brief 839 (1) and (4): 783's frozen request set, decode and voice arms, on
F8, N4 and the live Qwen3.6, with identical prompts, sampling and seeds.

  python -I bench/839/arms839.py ARM BASE LABEL [--key]
    ARM:   frozen | decode | voice
    BASE:  http://127.0.0.1:18404 (bench engine, no key) or the live
           http://192.168.88.3:8004 with --key (VLLM_API_KEY read from
           speech-box.env by ONE name, never printed)
    LABEL: f8-mtp0 | f8-mtp1 | n4-mtp0 | n4-mtp1 | live

Writes bench/839/raw/<arm>-<label>.json. The requests are 783's, unchanged:
bench/783/frozen_requests.json (48: four families x 12), each with its own
JUDGING sampling, strict json_schema, thinking off, priority 10, plus ONE
change for every engine alike: `seed: 839`. Every request goes through
tools/benchguard.py (start check with planning's 30-min bound; stopped at his
onset, a stopped arm writes nothing and is rerun). Nothing goes to the brain
or to session 'reachy'.
"""
import json
import pathlib
import sys
import threading
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import common839 as C  # noqa: E402

FROZEN = C.REPO / "bench/783/frozen_requests.json"
TTS = "http://127.0.0.1:8013"
LOCK = C.SCR / "arms839.lock"
G = None
arm, BASE, LABEL = sys.argv[1], sys.argv[2].rstrip("/"), sys.argv[3]
TIERB_KEY = C.env_value("VLLM_API_KEY") if "--key" in sys.argv else ""


def req(url, body, key):
    h = {"Content-Type": "application/json"}
    if key:
        h["Authorization"] = "Bearer " + key
    return urllib.request.Request(url, data=json.dumps(body).encode(), headers=h, method="POST")


def chat_stream(body, t0=None):
    body = dict(body, stream=True, stream_options={"include_usage": True, "continuous_usage_stats": True})
    t0 = t0 if t0 is not None else time.monotonic()
    sent = time.monotonic()
    first = None; text = ""; usage = None; finish = None
    with G.urlopen(req(BASE + "/v1/chat/completions", body, TIERB_KEY), timeout=600) as r:
        for raw in r:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data: ") or line == "data: [DONE]":
                continue
            ch = json.loads(line[6:])
            usage = ch.get("usage") or usage
            for c in ch.get("choices", []):
                piece = (c.get("delta") or {}).get("content") or ""
                if piece and first is None:
                    first = time.monotonic()
                text += piece
                finish = c.get("finish_reason") or finish
    done = time.monotonic()
    ct = (usage or {}).get("completion_tokens")
    return {"sent_s": round(sent - t0, 3), "ttft_s": round(first - sent, 3) if first else None,
            "total_s": round(done - sent, 3), "completion_tokens": ct,
            "prompt_tokens": (usage or {}).get("prompt_tokens"),
            "cached_tokens": ((usage or {}).get("prompt_tokens_details") or {}).get("cached_tokens"),
            "decode_tok_s": round((ct - 1) / (done - first), 2) if (first and ct and ct > 1 and done > first) else None,
            "finish": finish, "text": text}


def base_body(messages, max_tokens, priority=10, **kw):
    b = {"model": "tier-b", "messages": messages, "priority": priority, "seed": C.SEED,
         "chat_template_kwargs": {"enable_thinking": False}, "max_tokens": max_tokens}
    b.update(kw)
    return b


def arm_frozen():
    out = []
    for r in json.loads(FROZEN.read_text()):
        rf = {"type": "json_schema", "json_schema": {"name": r["family"], "schema": r["schema"], "strict": True}}
        res = chat_stream(base_body(r["messages"], r["max_tokens"], response_format=rf, **r["sampling"]))
        try:
            res["answer"] = json.loads(res.pop("text"))
        except Exception as e:  # noqa: BLE001
            res["answer"] = None; res["parse_error"] = repr(e)[:200]
        out.append({"id": r["id"], "family": r["family"], **res})
        print(r["id"], res["ttft_s"], res["total_s"], res["completion_tokens"], flush=True)
    return out


def arm_decode():
    msgs = [{"role": "user", "content": "Write a long, detailed story about a lighthouse keeper."}]
    return [chat_stream(base_body(msgs, 256, ignore_eos=True, temperature=0.0)) | {"text": None} for _ in range(5)]


def tts_first_byte(text):
    body = {"model": "tts-1", "input": text, "voice": "ref_voice", "response_format": "pcm"}
    t = time.monotonic(); first = None; n = 0
    with G.urlopen(req(TTS + "/v1/audio/speech", body, C.env_value("TTS_API_KEY")), timeout=120) as r:
        while True:
            b = r.read(4096)
            if not b:
                break
            if first is None:
                first = time.monotonic()
            n += len(b)
    return {"first_byte_ms": round((first - t) * 1000, 1) if first else None, "bytes": n,
            "total_ms": round((time.monotonic() - t) * 1000, 1)}


def arm_voice():
    """783's yield case: the voice's first byte alone, then with one Tier B call
    (400 tokens, ignore_eos, priority 10) started 1.0 s earlier and in decode."""
    lines = ["Alright, I'll keep an eye on it.", "That sounds like a good plan to me.",
             "Hm, I'm not sure about that one.", "Okay, no potatoes then.",
             "Right, my mistake.", "Act three is further than I thought."]
    out = {"alone": [], "with_tier_b": []}
    for s in lines:
        out["alone"].append(tts_first_byte(s)); time.sleep(1.0)
    msgs = [{"role": "user", "content": "Write a long, detailed story about a lighthouse keeper."}]
    for s in lines:
        holder = {}
        th = threading.Thread(target=lambda: holder.update(chat_stream(base_body(msgs, 400, ignore_eos=True))))
        th.start(); time.sleep(1.0)
        fb = tts_first_byte(s)
        th.join()
        fb["tier_b_in_flight"] = holder.get("total_s", 0) > 1.0 + fb["total_ms"] / 1000.0
        fb["tier_b_total_s"] = holder.get("total_s")
        out["with_tier_b"].append(fb); time.sleep(1.0)
    med = lambda xs: sorted(xs)[len(xs) // 2]
    out["median_first_byte_ms"] = {k: med([x["first_byte_ms"] for x in out[k]]) for k in ("alone", "with_tier_b")}
    print("VOICE", out["median_first_byte_ms"], flush=True)
    return out


def main():
    global G
    if LOCK.exists():
        raise SystemExit(f"REFUSED: {LOCK} held ({LOCK.read_text().strip()})")
    G, beside = C.start_guard(f"{arm}-{LABEL}")
    LOCK.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    LOCK.write_text(f"839 {arm} {LABEL}\n")
    try:
        t = C.utc()
        res = {"frozen": arm_frozen, "decode": arm_decode, "voice": arm_voice}[arm]()
        G.check()
        C.RAW.mkdir(exist_ok=True)
        (C.RAW / f"{arm}-{LABEL}.json").write_text(json.dumps(
            {"arm": arm, "label": LABEL, "base": BASE, "seed": C.SEED, "started": t, "ended": C.utc(),
             "beside_turns": beside, "result": res}, ensure_ascii=False, indent=1))
        print("WROTE", f"{arm}-{LABEL}.json", flush=True)
    finally:
        LOCK.unlink(missing_ok=True)
        G.close()


main()
