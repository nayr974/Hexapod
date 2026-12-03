"""Brief 747: the four sentences x3 through the BENCH server (127.0.0.1:8015, no
key); prints first byte and the PCM's sha256 per render. Never the live unit.
usage: python3 -I render_bench.py <out.json>"""
import hashlib, json, sys, time, urllib.request
TEXTS = [
    "Karaoke. I have been sitting here philosophizing about a goose while you were warming up your voice.",
    "I would pick something with a chorus I could get wrong convincingly.",
    "I will back you up. But I am doing it lying down.",
    "I will back you up.",
]
rows = []
for run in range(3):
    for i, t in enumerate(TEXTS):
        body = json.dumps({"model": "tts-1", "input": t, "voice": "ref_voice", "response_format": "pcm"}).encode()
        req = urllib.request.Request("http://127.0.0.1:8015/v1/audio/speech", data=body,
                                     headers={"Content-Type": "application/json"})
        t0 = time.perf_counter(); first = None; pcm = b""
        with urllib.request.urlopen(req, timeout=120) as r:
            while True:
                b = r.read(4096)
                if not b:
                    break
                if first is None:
                    first = (time.perf_counter() - t0) * 1000
                pcm += b
        rows.append({"run": run, "s": f"s{i}", "first_byte_ms": first, "audio_s": len(pcm) / 48000,
                     "sha256": hashlib.sha256(pcm).hexdigest()})
        print(rows[-1]["s"], run, round(first), rows[-1]["sha256"][:16], flush=True)
json.dump(rows, open(sys.argv[1], "w"), indent=1)
