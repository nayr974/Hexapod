"""Brief 747: is the rebind on the call path? s0 through the BENCH server (127.0.0.1:8015)
asked 0.2 s after a ~5.9k-token bench call to the live Tier B leaves (user bench-747,
priority 10). Today's code gives a 2.4-2.6 s first byte here (results 744 E); with the
two-write mask about 0.9 s. usage: python3 -I beside_bench.py <out.json> [n]"""
import json, os, sys, threading, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import proof  # noqa: E402
proof.TTS_URL = "http://127.0.0.1:8015"
n = int(sys.argv[2]) if len(sys.argv) > 2 else 2
rows = [proof.beside("", proof.tierb_key(), 5600, 150, 0.2) for _ in range(n)]
for r in rows:
    print(round(r["tts"]["first_byte_ms"]), "ms first byte; Tier B TTFT", round(r["ttft_ms"] or -1), r["tts"]["sha256"][:16])
json.dump(rows, open(sys.argv[1], "w"), indent=1)
