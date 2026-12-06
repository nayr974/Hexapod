"""860: a small HTTP load for the d3 and TTS bench copies (run on their netns).

d3:  POST 127.0.0.1:18920/v1/chat/completions (bench key), 32 tokens, every 10 s.
tts: POST 127.0.0.1:8000/v1/audio/speech (bench key), one sentence as wav, every 10 s.
"""
import os
import sys
import time

import httpx

KEY = "bench860"
mode = sys.argv[1]
seconds = float(os.environ.get("BENCH_SECONDS", "900"))
if mode == "d3":
    base, health = "http://127.0.0.1:18920", "/health"
    path = "/v1/chat/completions"
    body = {"model": "decision-d3-flash", "max_tokens": 32,
            "messages": [{"role": "user", "content": "Should the robot greet a person who "
                          "just walked in? Answer yes or no."}]}
else:
    base, health = "http://127.0.0.1:8000", "/health"
    path = "/v1/audio/speech"
    body = {"model": "tts", "input": "Good evening. The kitchen light is still on.",
            "voice": "ref_voice", "response_format": "wav"}
hdr = {"Authorization": f"Bearer {KEY}"}
with httpx.Client(timeout=120) as c:
    for _ in range(900):
        try:
            if c.get(base + health, timeout=2).status_code == 200:
                break
        except httpx.HTTPError:
            pass
        time.sleep(1)
    else:
        raise SystemExit("never healthy")
    print(time.strftime("%H:%M:%SZ", time.gmtime()), "ready", flush=True)
    t0 = time.monotonic()
    ok = errs = 0
    while time.monotonic() - t0 < seconds:
        try:
            r = c.post(base + path, json=body, headers=hdr)
            r.raise_for_status()
            ok += 1
            if ok == 1:
                print("first", r.status_code, len(r.content), "B", flush=True)
        except Exception as exc:  # noqa: BLE001 -- a bench counts failures
            errs += 1
            print("error", type(exc).__name__, str(exc)[:160], flush=True)
        time.sleep(10)
    print(mode, "ok", ok, "errors", errs, "seconds", round(time.monotonic() - t0, 1), flush=True)
