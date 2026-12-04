# Summarise shm_samples.txt: WAL frames appended per second, checkpoint cycles (mxFrame resets),
# the longest time from a checkpoint's first backfill to its completion, and the largest WAL in frames.
import sys, datetime as dt
rows = []
for line in open(sys.argv[1] if len(sys.argv) > 1 else "shm_samples.txt"):
    p = line.split()
    if len(p) < 8 or not p[0][:2].isdigit(): continue
    t = dt.datetime.strptime(p[0], "%H:%M:%S.%f"); rows.append((t, int(p[1]), int(p[2])))
appended = 0; resets = 0; maxf = 0; ck = []; start = None
for (t0, m0, b0), (t1, m1, b1) in zip(rows, rows[1:]):
    maxf = max(maxf, m1)
    if m1 >= m0: appended += m1 - m0
    else: resets += 1; appended += m1
    if b1 > 0 and start is None and b0 == 0: start = t1
    if start is not None and m1 < m0:
        ck.append((t1 - start).total_seconds()); start = None
span = (rows[-1][0] - rows[0][0]).total_seconds()
ck.sort()
print(f"span {span:.0f} s; frames appended {appended} ({appended/span:.0f}/s, {appended*4096/span/1e6:.2f} MB/s, {appended*4096/span*86400/1e9:.0f} GB/day of WAL writes)")
print(f"WAL restarts {resets} (one per {span/max(1,resets):.1f} s); largest WAL {maxf} frames ({maxf*4096/1e6:.1f} MB)")
print(f"first backfill to restart: n {len(ck)}, median {ck[len(ck)//2]:.2f} s, max {ck[-1]:.2f} s" if ck else "no complete checkpoint")
