# 565: body.rest rows (gateway) in the window: shape census, then the rest-state timeline intersected with
# Ryan's presence (as q_main.py): seconds present per state. Plus brain_started rows inside presence. Read-only.
import sqlite3, json, datetime, collections, bisect
A, B = "2026-11-17T08:00:00.000Z", "2026-11-20T00:40:00.000Z"
con = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("now", datetime.datetime.now(datetime.timezone.utc).isoformat())
def P(ts): return datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))
tA, tB = P(A), P(B)
ivs = []; op = None
for i, ts, ev in con.execute("""select id, ts, json_extract(json,'$.event') from ledger where source='perception'
        and json_extract(json,'$.event') in ('person.enter','person.leave') and json_extract(json,'$.key')='id:Ryan'
        and ts >= '2026-11-10' order by id"""):
    if ev == "person.enter":
        if op is None: op = P(ts)
    elif op is not None:
        a, b = max(op, tA), min(P(ts), tB)
        if a < b: ivs.append((a, b))
        op = None
if op is not None and op < tB: ivs.append((max(op, tA), tB))
def overlap(a, b): return sum(max(0.0, (min(b, y) - max(a, x)).total_seconds()) for x, y in ivs)
rows = []; shapes = collections.Counter(); n = 0
for i, ts, js in con.execute("""select id, ts, json from ledger where source='gateway' and json_extract(json,'$.event')='body.rest'
        and ts >= '2026-11-16T20:00:00Z' and ts < ? order by id""", (B,)):
    d = json.loads(js); n += 1
    if n <= 3: print("SAMPLE", i, ts, js[:400])
    st = ("resting" if d.get("resting") else "quiet" if d.get("quiet") else "dim(depth>0)" if float(d.get("depth") or 0) > 0 else "awake"); shapes[(str(st), str(d.get("reason") or d.get("why"))[:30])] += 1
    rows.append((P(ts), str(st), float(d.get("depth") or 0), str(d.get("reason")), float(d.get("w") or 0)))
for k, v in shapes.most_common(20): print("  shape", k, v)
# timeline: each row's state holds until the next row
sec = collections.Counter(); byreason = collections.Counter(); ws = collections.defaultdict(list)
entered = None
for k, ((t, st, dep, why, w), nxt) in enumerate(zip(rows, rows[1:] + [(tB, None, 0, None, 0)])):
    if k == 0 or rows[k - 1][1] != st: entered = why
    a, b = max(t, tA), min(nxt[0], tB)
    if a < b:
        o = overlap(a, b); sec[st] += o; byreason[(st, entered)] += o
        if o > 0: ws[st].append(w)
print("PRESENT_SECONDS_BY (state, reason on the row that entered it)", {k: round(v) for k, v in byreason.items()})
import statistics
print("MEDIAN_W_ON_PRESENT_ROWS", {k: round(statistics.median(v), 3) for k, v in ws.items()})
print("PRESENT_SECONDS_BY_REST_STATE", {k: round(v) for k, v in sec.items()}, "total_present_s", round(sum((b - a).total_seconds() for a, b in ivs)))
k = 0
for i, ts, js in con.execute("""select id, ts, json from ledger where source='gateway' and json_extract(json,'$.event')='brain_started' and ts>=? and ts<? order by id""", (A, B)):
    t = P(ts); inside = any(x <= t < y for x, y in ivs); k += inside
print("brain_started in window, inside presence:", k)
