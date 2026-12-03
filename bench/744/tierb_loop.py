"""Brief 744 arm E (2): Tier B kept busy, ONE bench call at a time (tierb_call.py:
user bench-744, priority 10), until <stop file> exists; each call's record is kept.
Stops itself if MemAvailable < 24 GiB.
usage: python3 -I tierb_loop.py <stop file> <outdir> <words> <max_tokens>"""
import os
import subprocess
import sys

stop, outdir, words, mx = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
B = os.path.dirname(os.path.abspath(__file__))
os.makedirs(outdir, exist_ok=True)
i = 0
while not os.path.exists(stop):
    kb = int([l for l in open("/proc/meminfo") if l.startswith("MemAvailable:")][0].split()[1])
    if kb < 24 * 1024 * 1024:
        break
    subprocess.run([sys.executable, "-I", f"{B}/tierb_call.py", words, mx, f"{outdir}/{i:03d}.json"])
    i += 1
