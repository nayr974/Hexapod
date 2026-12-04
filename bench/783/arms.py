"""Brief 783 steps 4-5: the arms, every request through tools/benchguard.py
(start refuses under 10 min of his last voice turn; the watch stops the arm at
his onset). Bench requests only, LOW priority (10 unless an arm says otherwise),
nothing to the brain or the robot's session. Uncollected bench script.

usage: python -I arms.py <arm> <base_url> <label> [--key]
  arm: frozen | decode | prio | voice
  --key: send the Tier B key (live unit), read here from speech-box.env by a
         non-executing parser and never printed.
Writes bench/783/<arm>-<label>.json. Holds the lock file while it runs.
"""
import json, os, pathlib, sys, threading, time, urllib.request

D = pathlib.Path(__file__).resolve().parent
REPO = D.parent.parent
sys.path.insert(0, str(REPO / "tools"))
import benchguard  # noqa: E402

LOCK = pathlib.Path("/tmp/claude-1000/-home-ryan/e4d14523-303e-4486-b396-5ac43f029c2b/scratchpad/783-arms.lock")
ENV = pathlib.Path("/home/ryan/.config/hexapod/speech-box.env")
TTS = "http://127.0.0.1:8013"
arm, BASE, LABEL = sys.argv[1], sys.argv[2].rstrip("/"), sys.argv[3]
USE_KEY = "--key" in sys.argv


def env_value(name):
    for line in ENV.read_text().splitlines():
        s = line.strip()
        if s.startswith("export "):
            s = s[7:]
        if s.startswith(name + "="):
            return s.split("=", 1)[1].strip().strip("'\"")
    return ""


TIERB_KEY = env_value("VLLM_API_KEY") if USE_KEY else ""
TTS_KEY = env_value("TTS_API_KEY")
G = None


def req(url, body, key):
    h = {"Content-Type": "application/json"}
    if key:
        h["Authorization"] = "Bearer " + key
    return urllib.request.Request(url, data=json.dumps(body).encode(), headers=h, method="POST")


def chat_stream(body, t0=None):
    """Stream one chat completion; return timings, text and usage."""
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
    b = {"model": "tier-b", "messages": messages, "priority": priority,
         "chat_template_kwargs": {"enable_thinking": False}, "max_tokens": max_tokens}
    b.update(kw)
    return b


def arm_frozen():
    out = []
    for r in json.loads((D / "frozen_requests.json").read_text()):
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


def arm_prio():
    """priority2: one slot frees at a time. lows 0-3 run (150/450/750/1050 tokens),
    lows 4-5 wait (sent at 1 s), the high one sent at 2 s. Lows 20, high 5 (all
    below the brain's own 0 and 1)."""
    res = {}; t0 = time.monotonic(); ths = []
    msgs = lambda tag: [{"role": "user", "content": f"Write a long story ({tag})."}]

    def one(tag, prio, mt):
        r = chat_stream(base_body(msgs(tag), mt, priority=prio, ignore_eos=True), t0=t0)
        r.pop("text"); r["priority"] = prio
        r["first_s"] = round(r["sent_s"] + (r["ttft_s"] or 0), 3)
        res[tag] = r
    for i, mt in enumerate((150, 450, 750, 1050)):
        ths.append(threading.Thread(target=one, args=(f"low{i}", 20, mt))); ths[-1].start()
    time.sleep(1.0)
    for i in (4, 5):
        ths.append(threading.Thread(target=one, args=(f"low{i}", 20, 300))); ths[-1].start()
    time.sleep(1.0)
    ths.append(threading.Thread(target=one, args=("high", 5, 40))); ths[-1].start()
    for t in ths:
        t.join()
    order = sorted(("low4", "low5", "high"), key=lambda k: res[k]["first_s"])
    res["order"] = order
    print("PRIORITY-ORDER", "YES" if order[0] == "high" else "NO", order,
          {k: res[k]["first_s"] for k in ("low0", "high", "low4", "low5")}, flush=True)
    return res


def arm_prio1():
    """step3's priority read 1: six lows (700 tokens, priority 20) fill the four
    slots and queue two; the high one (priority 5, 40 tokens) is sent at 2 s.
    Does it wait for a running batch of four to finish?"""
    res = {}; t0 = time.monotonic(); ths = []
    msgs = lambda tag: [{"role": "user", "content": f"Write a long story ({tag})."}]

    def one(tag, prio, mt):
        r = chat_stream(base_body(msgs(tag), mt, priority=prio, ignore_eos=True), t0=t0)
        r.pop("text"); r["priority"] = prio
        r["first_s"] = round(r["sent_s"] + (r["ttft_s"] or 0), 3)
        res[tag] = r
    for i in range(6):
        ths.append(threading.Thread(target=one, args=(f"low{i}", 20, 700))); ths[-1].start()
    time.sleep(2.0)
    one("high", 5, 40)
    for t in ths:
        t.join()
    print("PRIO1 high ttft", res["high"]["ttft_s"], "s; lows first", sorted(v["first_s"] for k, v in res.items() if k.startswith("low")), flush=True)
    return res


def tts_first_byte(text):
    body = {"model": "tts-1", "input": text, "voice": "ref_voice", "response_format": "pcm"}
    t = time.monotonic(); first = None; n = 0
    with G.urlopen(req(TTS + "/v1/audio/speech", body, TTS_KEY), timeout=120) as r:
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
    """The yield's case: the voice's first byte alone, then with one Tier B call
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
    held = LOCK.exists()  # the window's own lock (783) covers its arms
    if held and not LOCK.read_text().startswith("783"):
        raise SystemExit(f"REFUSED: {LOCK} held by someone else")
    G = benchguard.start()
    if not held:
        LOCK.write_text(f"783 {arm} {LABEL} pid {os.getpid()}\n")
    try:
        t = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        res = {"frozen": arm_frozen, "decode": arm_decode, "prio": arm_prio, "prio1": arm_prio1, "voice": arm_voice}[arm]()
        G.check()
        (D / f"{arm}-{LABEL}.json").write_text(json.dumps(
            {"arm": arm, "label": LABEL, "base": BASE, "started": t,
             "ended": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "result": res},
            ensure_ascii=False, indent=1))
        print("WROTE", f"{arm}-{LABEL}.json", flush=True)
    finally:
        if not held:
            LOCK.unlink(missing_ok=True)
        G.close()


main()
