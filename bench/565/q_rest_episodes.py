# 565: the robot's non-awake runs (body.rest resting/quiet/depth>0, as q_rest.py) that overlap Ryan's presence,
# each with the present seconds inside it and whether one of his quiet/sleep asks (q_turns.py's words) fell in
# the 10 min before the run began or inside it. Read-only.
import sqlite3, json, datetime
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
asks = [P(ts) for ts, t in con.execute("""select ts, text from turns where role='user' and source in ('voice','web') and session_id='reachy'
        and ts >= '2026-11-16T20:00:00Z' and ts < ?""", (B,)) if any(w in (t or "").lower() for w in ("quiet", "sleep", "nap", "shut up", "silen"))]
rows = []
for ts, js in con.execute("""select ts, json from ledger where source='gateway' and json_extract(json,'$.event')='body.rest'
        and ts >= '2026-11-16T20:00:00Z' and ts < ? order by id""", (B,)):
    d = json.loads(js); rows.append((P(ts), not (not d.get("resting") and not d.get("quiet") and float(d.get("depth") or 0) == 0)))
runs = []; s = None
for (t, nz), nxt in zip(rows, rows[1:] + [(tB, None)]):
    if nz and s is None: s = t
    if s is not None and (nxt[1] is False or nxt[1] is None):
        runs.append((s, nxt[0])); s = None
tot = asked = asked60 = 0
for a, b in runs:
    o = overlap(max(a, tA), min(b, tB))
    if o <= 0: continue
    ask = any(a - datetime.timedelta(minutes=10) <= x < b for x in asks)
    ask60 = any(a - datetime.timedelta(minutes=60) <= x < b for x in asks)
    tot += o; asked += o * ask; asked60 += o * ask60
    print("RUN", a.isoformat()[:19], b.isoformat()[:19], "present_min %.1f" % (o / 60), "his_ask<=10min" if ask else ("his_ask<=60min" if ask60 else "-"))
print("NONAWAKE_PRESENT_H %.2f of which his ask within 10 min before or inside %.2f, within 60 min %.2f" % (tot / 3600, asked / 3600, asked60 / 3600))
