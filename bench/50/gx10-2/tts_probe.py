#!/usr/bin/env python3
"""One timed TTS synthesis on gx10-2, recording BOTH first-byte conventions.

WHY BOTH: on 2026-09-19 a bench that stamped its clock when r.read(65536)
returned reported "TTFB" that was really time-to-first-64KB, and a second
instrument on this box carried the identical defect at the identical buffer
size. The two agreed, which looked like corroboration and was one bug seen
twice. So this records the TRUE first byte (read1, returns on any data) AND the
first-N-bytes figure side by side, labelled, and never calls the second one TTFB.

  first_byte_s   read1(1) -- the moment audio was actually available
  first_4096_s   the moment 4096 bytes had arrived (gx10-1's read(4096) convention)
  produce_s      last byte
"""
import argparse, datetime, json, os, subprocess, sys, urllib.request

def now(): return datetime.datetime.now(datetime.timezone.utc)

ap = argparse.ArgumentParser()
ap.add_argument("--label", required=True, help="e.g. during-render / beside-none")
ap.add_argument("--url", default="http://192.168.200.2:8013/v1/audio/speech")
ap.add_argument("--text", default="The access log line marks arrival, not completion.")
ap.add_argument("--voice", default="ref_voice")
a = ap.parse_args()

key = ""
try:
    r = subprocess.run(["docker", "inspect", "qwen3-tts-vc", "--format",
                        "{{range .Config.Env}}{{println .}}{{end}}"],
                       capture_output=True, text=True, timeout=15)
    for ln in r.stdout.splitlines():
        if ln.startswith("TTS_API_KEY=") or ln.startswith("API_KEY="):
            key = ln.split("=", 1)[1]; break
except Exception:
    pass

body = json.dumps({"model": "tts-1", "input": a.text, "voice": a.voice,
                   "response_format": "pcm"}).encode()
h = {"Content-Type": "application/json"}
if key: h["Authorization"] = "Bearer " + key

t0 = now()
req = urllib.request.Request(a.url, data=body, headers=h)
with urllib.request.urlopen(req, timeout=300) as r:
    t_hdr = now()
    b = r.read1(1); t_first = now(); n = len(b)
    t_4096 = None
    while True:
        c = r.read1(65536)
        if not c: break
        n += len(c)
        if t_4096 is None and n >= 4096: t_4096 = now()
    t_end = now()
s = lambda t: None if t is None else round((t - t0).total_seconds(), 4)
print(json.dumps({
    "label": a.label,
    "send_utc": t0.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
    "headers_s": s(t_hdr),
    "first_byte_s": s(t_first),       # TRUE first byte
    "first_4096_s": s(t_4096),        # gx10-1's read(4096) convention -- NOT ttfb
    "produce_s": s(t_end),
    "pcm_bytes": n,
    "audio_s": round(n / 2 / 24000, 3),
}))
