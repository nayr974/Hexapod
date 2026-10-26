# marker: 290 step 2b, gx10-1 -- both boots' cycle counts at +15 and +30 min, from the LOG
import re, sys
from datetime import datetime, timezone
LOG = sys.argv[1]
NOW = datetime.now(timezone.utc).timestamp()
STAMP = re.compile(r'^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),(\d{3}) ')
PAT = "roonapi: Session unexpectedly disconnected!"
WR = "roonapi: Socket connection lost! Will try to reconnect in 20s"
sd, wr, scanned = [], [], 0
with open(LOG, encoding="utf-8", errors="replace") as fh:
    for line in fh:
        if "roonapi" not in line:
            continue
        scanned += 1
        m = STAMP.match(line)
        if not m:
            continue
        t = (datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
             .replace(tzinfo=timezone.utc).timestamp() + int(m.group(2)) / 1000)
        if PAT in line:
            sd.append(t)
        elif WR in line:
            wr.append(t)
BOOTS = {"05:15:34Z boot": datetime(2026, 10, 26, 5, 15, 34, tzinfo=timezone.utc).timestamp(),
         "06:44:55Z boot": datetime(2026, 10, 26, 6, 44, 55, tzinfo=timezone.utc).timestamp()}
print(f"roonapi-bearing lines scanned (control): {scanned}")
print(f"read at {datetime.fromtimestamp(NOW, timezone.utc).strftime('%H:%M:%S')}Z")
for name, b in BOOTS.items():
    nxt = min([x for x in BOOTS.values() if x > b], default=float("inf"))
    for mins in (15, 30):
        want = b + mins * 60
        # A WINDOW THAT HAS NOT ELAPSED READS 0 BY CONSTRUCTION: that is ABSENT,
        # not a quiet subject. Clamp to the next boot and to NOW, and say which.
        hi = min(want, nxt, NOW)
        n = sum(1 for t in sd if b <= t < hi)
        loops = max([sum(1 for u in wr if t <= u < t + 21.0)
                     for t in wr if b <= t < hi], default=0)
        if hi >= want:
            note = ""
        elif hi == nxt:
            note = f"  [TRUNCATED at the next boot: {(hi - b) / 60:.2f} min elapsed]"
        else:
            note = (f"  [NOT YET ELAPSED: {(hi - b) / 60:.2f} of {mins} min"
                    f" -- ABSENT, not zero]")
        print(f"  {name}  +{mins:2d} min: cycles={n:4d}  loops_max={loops}{note}")
    first = [t for t in sd if t >= b and t < nxt]
    if first:
        stamp = datetime.fromtimestamp(first[0], timezone.utc).strftime("%H:%M:%S.%f")[:-3]
        print(f"  {name}  first cycle at +{(first[0] - b) / 60:.2f} min ({stamp}Z)")
    else:
        el = (min(nxt, NOW) - b) / 60
        print(f"  {name}  first cycle: ABSENT after {el:.2f} min of this child's life")
