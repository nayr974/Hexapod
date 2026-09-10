#!/usr/bin/env python3
"""Task 26 Part B.2: standalone TTS synthesis with the pair idle.

Lifted from bench/17/partC/standalone.py's tts_once(), with two changes:
  * BIND is the fabric address (192.168.200.2), which is where the engines bind
    now -- task 17 measured over 10.0.0.46 (Wi-Fi), which is a different path.
  * the text is task 19 Part B's FIXED 18.72 s text, not task 17's one short
    sentence, so the real-time factor is comparable with task 19's cells.

Note when comparing: task 17's 556.2 ms first chunk was measured on the SHORT
sentence over Wi-Fi. First-chunk time should be largely independent of text
length, but it is not the same measurement, and the RTF certainly is not.

  ~/venvs/vllm/bin/python bench/26/gx10-2/partB/tts_standalone.py [runs]
"""
import asyncio, os, sys, time
from pathlib import Path
import httpx

BIND = "192.168.200.2"
TTS = f"http://{BIND}:8013"
SR, BPS = 24000, 2
TEXT = Path("bench/19/partB/fixed-text.txt").read_text().strip()

# Task 22 put a key on the engines: /health is open, /v1/audio/speech is not
# (401 without it). The key is read from the ENVIRONMENT, sourced by the caller
# from ~/.config/hexapod/speech-box.env (mode 600, gitignored). It is never
# written into this file, never printed, and never committed.
KEY = os.environ.get("TTS_API_KEY", "")
HEADERS = {"Authorization": f"Bearer {KEY}"} if KEY else {}


async def once():
    body = {"model": "tts-1", "input": TEXT, "voice": "ref_voice",
            "response_format": "pcm"}
    total, first_ms = 0, None
    t0 = time.perf_counter()
    async with httpx.AsyncClient(timeout=180) as c:
        async with c.stream("POST", f"{TTS}/v1/audio/speech", json=body,
                            headers=HEADERS) as r:
            r.raise_for_status()
            async for chunk in r.aiter_bytes():
                if not chunk:
                    continue
                if first_ms is None:
                    first_ms = (time.perf_counter() - t0) * 1000
                total += len(chunk)
    wall = time.perf_counter() - t0
    audio = total / (SR * BPS)
    return first_ms, wall, total, audio, (audio / wall if wall else float("nan"))


async def main(n):
    print(f"text: {len(TEXT)} chars, endpoint {TTS}/v1/audio/speech")
    print(f"auth: {'Bearer key present (' + str(len(KEY)) + ' chars)' if KEY else 'NONE -- expect 401'}")
    rows = []
    for i in range(n):
        f, w, b, a, rtf = await once()
        rows.append((f, w, a, rtf))
        print(f"  run {i+1}: first chunk {f:7.1f} ms | wall {w:6.2f} s | "
              f"audio {a:6.2f} s | {b:,} B | RTF(audio/wall) {rtf:.3f}")
    fs = sorted(r[0] for r in rows); rt = sorted(r[3] for r in rows)
    med = lambda v: v[len(v)//2]
    print(f"\n  median first chunk : {med(fs):.1f} ms   (task 17: 556.2 ms, short sentence over Wi-Fi)")
    print(f"  median RTF          : {med(rt):.3f}      (task 19 local-idle: 1.285)")
    print(f"  audio seconds       : {rows[0][2]:.2f}   (task 19 fixed text: 18.72)")

asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 3))
