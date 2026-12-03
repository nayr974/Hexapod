"""754 (1): the scene's kinds scored from a week of rows. READ-ONLY.

Run on gx10-1 from stdin:  ssh ryan@192.168.88.1 python3 - < bench/754/scene_kinds.py
Store opened `mode=ro`. Window: ledger ids >= the min id with ts in the last
7 days (gx10-1's clock, read in the same call). Population of interpretations:
`source='social'`, `json.event='social.l4'`, `job='interpret'`, a kind set.
Outcome A: a `person.leave` (source perception) within 600 s after the row's
`json.ts`; A2, a DEPARTURE: such a leave whose key does not `person.enter` again
within 600 s after it. Outcome B: a turn of his (session 'reachy', role user, source
voice/web) within 600 s after it whose text asks where something is
(WHERE_ASK below). Each kind against every other kinded interpretation in the
window (the base rate), with a one-sided hypergeometric (Fisher) p.
"""
import json, math, re, sqlite3, bisect, datetime as dt

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
WIN = 600.0
WHERE_ASK = re.compile(
    r"\bwhere(?:'s|\s+is|\s+are|\s+did|\s+do|\s+was|\s+were|\s+would|\s+could|\s+have|\s+the)\b"
    r"|\bhave you seen\b|\bdid you see (?:my|the|where)\b|\bcan(?:'t| ?not) find\b"
    r"|\bi(?:'m| am) looking for\b|\bwhere i (?:put|left)\b", re.I)

def ep(ts):
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()

def fisher_greater(a, b, c, d):
    # P(X >= a) for the 2x2 [[a,b],[c,d]], margins fixed.
    n1, n2, k = a + b, c + d, a + c
    N = n1 + n2
    tot = math.comb(N, k)
    return sum(math.comb(n1, x) * math.comb(n2, k - x) for x in range(a, min(n1, k) + 1)) / tot

c = sqlite3.connect(DB, uri=True)
now = c.execute("select strftime('%Y-%m-%dT%H:%M:%SZ','now')").fetchone()[0]
lo = c.execute("select min(id) from ledger where ts >= strftime('%Y-%m-%dT%H:%M:%fZ','now','-7 days')").fetchone()[0]
hi = c.execute("select max(id) from ledger").fetchone()[0]
interp = [(json.loads(j)["ts"], json.loads(j)["kind"], i) for i, j in c.execute(
    "select id, json from ledger where id >= ? and source='social' "
    "and json_extract(json,'$.event')='social.l4' and json_extract(json,'$.job')='interpret' "
    "and json_extract(json,'$.kind') is not null order by id", (lo,))]
pe = [(json.loads(j)["event"], json.loads(j).get("key"), ep(json.loads(j)["at"])) for (j,) in c.execute(
    "select json from ledger where id >= ? and source='perception' "
    "and json_extract(json,'$.event') in ('person.leave','person.enter') order by id", (lo,))]
leaves = sorted(t for e, _, t in pe if e == "person.leave")
enters = {}
for e, k, t in pe:
    if e == "person.enter":
        enters.setdefault(k, []).append(t)
for v in enters.values():
    v.sort()
# A DEPARTURE: a leave whose key does not enter again within WIN after it.
departs = sorted(t for e, k, t in pe if e == "person.leave"
                 and not any(t < x <= t + WIN for x in enters.get(k, [])))
t_lo = c.execute("select ts from ledger where id = ?", (lo,)).fetchone()[0]
his = [(ep(ts), tid, txt or "") for tid, ts, txt in c.execute(
    "select id, ts, text from turns where ts >= ? and session_id='reachy' and role='user' "
    "and source in ('voice','web') order by id", (t_lo,))]
asks = sorted((t, tid, txt) for t, tid, txt in his if WHERE_ASK.search(txt))
ask_t = [a[0] for a in asks]

def hit(times, t):
    i = bisect.bisect_right(times, t)
    return i < len(times) and times[i] <= t + WIN

kinds = sorted({k for _, k, _ in interp})
out = {"clock": now, "ledger_ids": [lo, hi], "turns_from_ts": t_lo, "interpretations": len(interp),
       "person_leave_rows": len(leaves), "his_turns": len(his), "where_asks": len(asks),
       "where_ask_examples": [[tid, txt[:120]] for _, tid, txt in asks],
       "by_kind": {}}
out["departures"] = len(departs)
out["distinct_where_ask_texts"] = len({txt for _, _, txt in asks})
present_kinds = [k for k in kinds if k != "unclear"]
for name, times in (("leave_10min", leaves), ("departure_10min", departs),
                    ("where_ask_10min", ask_t)):
    tab = {}
    for k in kinds:
        a = sum(1 for t, kk, _ in interp if kk == k and hit(times, t))
        n = sum(1 for _, kk, _ in interp if kk == k)
        c_ = sum(1 for t, kk, _ in interp if kk != k and hit(times, t))
        m = sum(1 for _, kk, _ in interp if kk != k)
        tab[k] = {"n": n, "hit": a, "rate": round(a / n, 3) if n else None,
                  "base_n": m, "base_hit": c_, "base_rate": round(c_ / m, 3) if m else None,
                  "p_greater": round(fisher_greater(a, n - a, c_, m - c_), 4)}
        # Against the other kinds that see someone (unclear left out).
        c2 = sum(1 for t, kk, _ in interp if kk != k and kk in present_kinds and hit(times, t))
        m2 = sum(1 for _, kk, _ in interp if kk != k and kk in present_kinds)
        tab[k].update({"seen_base_n": m2, "seen_base_hit": c2,
                       "seen_base_rate": round(c2 / m2, 3) if m2 else None,
                       "p_greater_seen": round(fisher_greater(a, n - a, c2, m2 - c2), 4) if m2 else None})
    out["by_kind"][name] = tab
out["looking_rows"] = [[i, round(t, 1), hit(ask_t, t)] for t, k, i in interp if k == "looking_for_something"]
out["leaving_rows"] = [[i, round(t, 1), hit(leaves, t), hit(departs, t)] for t, k, i in interp if k == "about_to_leave"]
print(json.dumps(out, indent=1))
