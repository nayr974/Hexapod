# marker: 290 step 2b, gx10-1, agent scratch /tmp/.../290-step2b -- flap shape from the LOG
import re, sys, collections
from datetime import datetime, timezone
LOG = sys.argv[1]
STAMP = re.compile(r'^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),(\d{3}) ')
# de-dup selector: every roonapi log line is emitted twice; the "roonapi: " form is one per event
PATS = {
 "lost_remote":  "roonapi: on_error Connection to remote host was lost.",
 "session_disc": "roonapi: Session unexpectedly disconnected!",
 "will_reconn":  "roonapi: Socket connection lost! Will try to reconnect in 20s",
}
ev = collections.defaultdict(list)
other = collections.Counter()
n_lines = 0
with open(LOG, encoding="utf-8", errors="replace") as fh:
    for line in fh:
        if "roonapi" not in line:
            continue
        n_lines += 1
        m = STAMP.match(line)
        if not m:
            continue
        t = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        t = t.timestamp() + int(m.group(2))/1000.0
        hit = None
        for k, p in PATS.items():
            if p in line:
                hit = k; break
        if hit:
            ev[hit].append(t)
        elif "roonapi: " in line:
            other[line.split("roonapi: ",1)[1].strip()[:70]] += 1
print(f"roonapi-bearing lines scanned: {n_lines}")
print("PATTERN MATCHES (the 'roonapi: ' de-dup form), all-time in this file:")
for k in PATS:
    print(f"  {k:13s} n={len(ev[k])}  pattern={PATS[k]!r}")
print("OTHER 'roonapi: ' lines, by text (top 8), so the pattern's complement is visible:")
for txt, n in other.most_common(8):
    print(f"  {n:6d}  {txt}")
BOOT = datetime(2026,10,26,5,15,34,tzinfo=timezone.utc).timestamp()
last = max(max(v) for v in ev.values() if v)
def fmt(ts): return datetime.fromtimestamp(ts, timezone.utc).strftime("%H:%M:%S.%f")[:-3]
print(f"\nlast roonapi event in file: {fmt(last)}Z")
for k in PATS:
    v = [t for t in ev[k] if t >= BOOT]
    print(f"since the 05:15:34Z brain start: {k:13s} n={len(v)} (all-time in file {len(ev[k])})")
print("\n=== THE LAST 60 SECONDS OF CYCLE LINES, window [last-60, last] ===")
w0 = last - 60.0
print(f"window: {fmt(w0)}Z .. {fmt(last)}Z")
for k in PATS:
    v = sorted(t for t in ev[k] if w0 <= t <= last)
    gaps = [round(v[i+1]-v[i],3) for i in range(len(v)-1)]
    print(f"  {k:13s} n={len(v)}  per-min={len(v)}  consecutive gaps s: {gaps}")
# concurrency: each watcher emits exactly ONE "Will try to reconnect in 20s" per cycle.
# so the count inside ONE cycle period = the number of watchers reconnecting at once.
wr = sorted(ev["will_reconn"])
sd = sorted(ev["session_disc"])
print("\n=== PER-WATCHER PERIOD, measured ===")
# pair each will_reconn at T with the next session_disc after T+21 (watcher sleeps 21 s, then rebuilds)
per = []
for t in wr:
    nxt = [u for u in sd if u > t + 20.5]
    if nxt:
        per.append(round(nxt[0]-t,3))
tail = per[-30:]
print(f"  will_reconn -> first session_disc at >= T+20.5 s, last 30 pairs: min={min(tail)} max={max(tail)} median={sorted(tail)[len(tail)//2]}")
# the cycle period per watcher, from the 21 s sleep plus the new socket's life:
print("\n=== HOW MANY SOCKETS ARE RECONNECTING AT ONCE ===")
for P in (21.0, 23.0, 25.0):
    best = 0; at = None
    for t in wr:
        c = sum(1 for u in wr if t <= u < t + P)
        if c > best: best, at = c, t
    # the count in the LAST full period before `last`
    lastc = sum(1 for u in wr if last - P <= u <= last)
    print(f"  period {P:>5.1f}s: distinct 'will reconnect' events in the last period = {lastc}"
          f"   (max over the file = {best} at {fmt(at)}Z)")
print("\n=== RATE GROWTH, session_disc per minute since the boot ===")
bym = collections.Counter()
for t in ev["session_disc"]:
    if t >= BOOT:
        bym[datetime.fromtimestamp(t, timezone.utc).strftime("%H:%M")] += 1
ks = sorted(bym)
print("  first 3 minutes with any: " + ", ".join(f"{k}={bym[k]}" for k in ks[:3]))
print("  last 6 minutes:           " + ", ".join(f"{k}={bym[k]}" for k in ks[-6:]))
