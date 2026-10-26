# marker: 290 step 2b, gx10-1 -- cycle counts bounded at a boot epoch, from the LOG
import re, sys
from datetime import datetime, timezone
LOG, BOOT = sys.argv[1], float(sys.argv[2])
STAMP = re.compile(r'^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),(\d{3}) ')
PATS = {"lost_remote": "roonapi: on_error Connection to remote host was lost.",
        "session_disc": "roonapi: Session unexpectedly disconnected!",
        "will_reconn": "roonapi: Socket connection lost! Will try to reconnect in 20s"}
ev = {k: [] for k in PATS}
scanned = 0
with open(LOG, encoding="utf-8", errors="replace") as fh:
    for line in fh:
        if "roonapi" not in line:
            continue
        scanned += 1
        m = STAMP.match(line)
        if not m:
            continue
        t = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp() + int(m.group(2))/1000
        for k, p in PATS.items():
            if p in line:
                ev[k].append(t)
print(f"   roonapi-bearing lines scanned (all-time control): {scanned}")
for k in PATS:
    v = sorted(t for t in ev[k] if t >= BOOT)
    allt = len(ev[k])
    first = datetime.fromtimestamp(v[0], timezone.utc).strftime("%H:%M:%S.%f")[:-3]+"Z" if v else "ABSENT (no line since the boot)"
    print(f"   {k:13s} since boot n={len(v):4d}   all-time {allt:5d}   first since boot {first}")
wr = sorted(t for t in ev["will_reconn"] if t >= BOOT)
if wr:
    best = max(sum(1 for u in wr if t <= u < t + 21.0) for t in wr)
    print(f"   reconnect loops alive, max over any 21.0 s period since the boot: {best}")
else:
    print("   reconnect loops alive: 0 -- no 'will reconnect' line exists since the boot (a count, not a blind read: the control above is non-zero)")
