"""Route 2 probe 2: the extraction's accuracy, wall time and token cost with
thinking OFF, over the five utterances the design names."""
import json, statistics, sys, time
import httpx
sys.path.insert(0, "/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad")
from probe_thinking_off import SCHEMA, SYSTEM, URL, MODEL

CASES = [
    ("Ryan.", "Ryan", False),
    ("I am Ryan, you muppet.", "Ryan", False),
    ("Hi Richie, I am Ryan.", "Ryan", False),
    ("My brother Ryan is coming over tomorrow, and his friend Justin is bringing the amplifier.", None, False),
    ("Are you there?", None, False),
    ("Nothing much. Just tired.", None, False),
    ("I'd rather not say.", None, True),
]

def run(text, max_tokens, temperature=0.7):
    b = {
        "model": MODEL,
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": text}],
        "priority": 0,
        "chat_template_kwargs": {"enable_thinking": False},
        "max_tokens": max_tokens,
        "temperature": temperature,
        "response_format": {"type": "json_schema", "json_schema":
                            {"name": "spoken_name", "schema": SCHEMA, "strict": True}},
    }
    t0 = time.perf_counter()
    r = httpx.post(f"{URL}/v1/chat/completions", json=b, timeout=120.0)
    ms = (time.perf_counter() - t0) * 1000.0
    d = r.json()
    ch = d["choices"][0]
    raw = (ch["message"].get("content") or "")
    try:
        obj = json.loads(raw)
    except ValueError:
        obj = None
    return obj, raw, ch["finish_reason"], d["usage"]["completion_tokens"], ms

if __name__ == "__main__":
    repeats = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    max_tokens = int(sys.argv[2]) if len(sys.argv) > 2 else 512
    times, toks, bad = [], [], []
    total = 0
    for text, want_name, want_ref in CASES:
        ok = 0
        for _ in range(repeats):
            obj, raw, fin, ct, ms = run(text, max_tokens)
            times.append(ms); toks.append(ct); total += 1
            good = obj is not None and obj.get("name") == want_name and bool(obj.get("refused")) == want_ref
            if good: ok += 1
            else: bad.append((text, raw, fin, ct))
        print(f"{ok:2d}/{repeats}  want name={want_name!r} refused={want_ref}  <- {text[:60]!r}")
    print(f"\ncorrect {total - len(bad)}/{total}")
    print(f"wall ms: min {min(times):.0f} p50 {statistics.median(times):.0f} "
          f"max {max(times):.0f}   completion tokens: min {min(toks)} p50 "
          f"{statistics.median(toks)} max {max(toks)}")
    for row in bad[:10]:
        print("  MISS", row)
