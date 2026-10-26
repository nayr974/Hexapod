# marker: 290 step 2b, gx10-1 -- watcher census over time, from the LOG
import re, sys
from datetime import datetime, timezone
LOG = sys.argv[1]
P = 21.0
STAMP = re.compile(r'^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),(\d{3}) ')
PAT = "roonapi: Socket connection lost! Will try to reconnect in 20s"
ts = []
with open(LOG, encoding="utf-8", errors="replace") as fh:
    for line in fh:
        if PAT not in line: continue
        m = STAMP.match(line)
        if not m: continue
        t = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp() + int(m.group(2))/1000
        ts.append(t)
BOOT = datetime(2026,10,26,5,15,34,tzinfo=timezone.utc).timestamp()
ts = sorted(t for t in ts if t >= BOOT)
print(f"pattern {PAT!r}: n={len(ts)} since the 05:15:34Z start")
print("one watcher emits exactly ONE such line per cycle, so the count inside one")
print(f"{P}s period IS the number of reconnect watchers alive:")
end = ts[-1]
t = ts[0]
while t <= end:
    c = sum(1 for u in ts if t <= u < t + P)
    print(f"  {datetime.fromtimestamp(t, timezone.utc).strftime('%H:%M:%S')}Z  watchers={c}")
    t += 300.0
c = sum(1 for u in ts if end - P < u <= end)
print(f"  LAST FULL PERIOD ending {datetime.fromtimestamp(end, timezone.utc).strftime('%H:%M:%S.%f')[:-3]}Z  watchers={c}")
