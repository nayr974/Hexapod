"""bench/15/scripts/pingstats.py -- task 15 Part B percentiles.

    ping ... | tee out.txt
    uv run python bench/15/scripts/pingstats.py <ping-output-file> [...]

Parses the per-packet `time=` lines of an iputils `ping` capture and prints
tx/rx/loss and min/p50/p95/p99/max in ms -> bench/15/partB/03, 04.
Read-only: it takes files on argv and writes only stdout.
"""
import re, sys, statistics

def pct(v, p):
    v = sorted(v)
    k = (len(v)-1)*p
    lo, hi = int(k), min(int(k)+1, len(v)-1)
    return v[lo] + (v[hi]-v[lo])*(k-lo)

for path in sys.argv[1:]:
    txt = open(path).read()
    # split into ping runs by the "PING " banner
    blocks = re.split(r'(?m)^PING ', txt)[1:]
    for b in blocks:
        target = b.split('\n', 1)[0]
        times = [float(x) for x in re.findall(r'time=([0-9.]+) ms', b)]
        m = re.search(r'(\d+) packets transmitted, (\d+) received.*?([0-9.]+)% packet loss', b, re.S)
        tx, rx, loss = (m.group(1), m.group(2), m.group(3)) if m else ('?', '?', '?')
        if not times:
            print(f"{path}: {target}: NO REPLIES  tx={tx} rx={rx} loss={loss}%")
            continue
        print(f"{path}\n  target: {target}\n  tx={tx} rx={rx} loss={loss}%  "
              f"min={min(times):.3f} p50={statistics.median(times):.3f} "
              f"p95={pct(times,0.95):.3f} p99={pct(times,0.99):.3f} max={max(times):.3f} ms  "
              f"mean={statistics.mean(times):.3f} n={len(times)}")
