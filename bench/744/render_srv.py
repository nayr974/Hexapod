"""Brief 744: render texts through a BENCH voice server (127.0.0.1:8015, no key)
as the brain sends a clause (voice ref_voice, response_format pcm), and keep
each sentence's PCM. Never pointed at the live unit.
usage: python3 -I render_srv.py <texts.json> <outdir> [reps]"""
import json
import os
import sys
import time
import urllib.request

URL = "http://127.0.0.1:8015"
T = json.load(open(sys.argv[1]))
out = sys.argv[2]
reps = int(sys.argv[3]) if len(sys.argv) > 3 else 1
os.makedirs(out, exist_ok=True)
rows = []
for rep in range(reps):
    for i, t in zip(T["ids"], T["texts"]):
        body = json.dumps({"model": "tts-1", "input": t, "voice": "ref_voice",
                           "response_format": "pcm"}).encode()
        req = urllib.request.Request(f"{URL}/v1/audio/speech", data=body,
                                     headers={"Content-Type": "application/json"})
        t0 = time.perf_counter()
        first, pcm = None, b""
        with urllib.request.urlopen(req, timeout=120) as r:
            while True:
                b = r.read(4096)
                if not b:
                    break
                if first is None:
                    first = (time.perf_counter() - t0) * 1000.0
                pcm += b
        total = (time.perf_counter() - t0) * 1000.0
        a = len(pcm) / 48000.0
        rows.append({"id": i, "rep": rep, "first_byte_ms": first, "total_ms": total,
                     "audio_s": a, "xrt": a / (total / 1000.0), "t": time.time()})
        if rep == 0:
            open(f"{out}/{i}.pcm", "wb").write(pcm)
        print(json.dumps(rows[-1]), flush=True)
json.dump(rows, open(f"{out}/rows.json", "w"))
