#!/usr/bin/env python3
"""Task 73 Part B.1 -- THE CANDIDATE INVARIANT, TESTED DIRECTLY.

WHAT THIS PRODUCES
------------------
    $ python3 b1_invariant.py
    P(miss | at least one BARE PROMISE carried verbatim in the history region)
    vs P(miss | none carried), for three populations, and then the per-turn
    table for 2026-09-23 that decides it.

THE INVARIANT UNDER TEST
------------------------
`docs/tasks/73-promise-without-call.md` proposes adding to
`docs/rules/turn-latency-invariants.md`: "a bare promise in the history
predicts the next miss".  This file tests it WITHOUT the lag-1 pairing, so the
result does not inherit the pairing's run-structure confound.

A bare promise = a promise turn of the same session whose `tool_loop` row reads
`calls 0`, still carried VERBATIM in the append-only history region at send
time.  (X) In-region is a RECONSTRUCTION: `history_reseed.turns` gives the
region's turn count at that moment, and a prior turn is verbatim while fewer
turns have been appended since it than the region holds.  Past that a `summary`
reseed has replaced it with one summary line.

VERDICT: do NOT add the invariant.  It holds in aggregate and is falsified at
BOTH ENDS by tonight's own six turns -- the run began with zero bare promises
in the region and ended with three while calling.

READ-ONLY.  No request leaves the box.
"""
import bisect, json as J
from collections import defaultdict
from b1_promise import load

c, P = load()

reseed = defaultdict(list)
for ts, js in c.execute("select ts,json from ledger "
                        "where json_extract(json,'$.event')='history_reseed' order by ts"):
    d = J.loads(js)
    reseed[d["session_id"]].append((ts, d["turns"]))

def region_turns(sess, ts):
    best = None
    for r in reseed.get(sess, []):
        if r[0] <= ts:
            best = r
        else:
            break
    return best[1] if best else None

allturns = defaultdict(list)
for ts, sess in c.execute("select ts,session_id from turns order by ts"):
    allturns[sess].append(ts)

pop = [p for p in P if p["has_tl"]]
bysess = defaultdict(list)
for p in pop:
    bysess[p["sess"]].append(p)

rows = []
for sess, rs in bysess.items():
    rs.sort(key=lambda r: r["ts"])
    for i, p in enumerate(rs):
        regn = region_turns(sess, p["ts"])
        if regn is None:
            rows.append(dict(p=p, bare=None, sess=sess))
            continue
        lst = allturns[sess]
        j = bisect.bisect_right(lst, p["ts"])
        bare = sum(1 for q in rs[:i]
                   if (j - bisect.bisect_right(lst, q["ts"])) <= regn and not q["kept"])
        rows.append(dict(p=p, bare=bare, sess=sess))

def rate(sub, name):
    if not sub:
        print(f"  {name}: n=0"); return
    m = sum(1 for r in sub if not r["p"]["kept"])
    print(f"  {name:<52} n={len(sub):4}  missed={m:4}  P(miss)={m/len(sub):.0%}")

known = [r for r in rows if r["bare"] is not None]
print(f"promise turns with a measurable region: {len(known)} of {len(rows)}")
rate([r for r in known if r["bare"] == 0], "NO bare promise carried in the region")
rate([r for r in known if r["bare"] >= 1], "at least ONE bare promise carried")
rate([r for r in known if r["bare"] >= 2], "two or more bare promises carried")
for label, sel in [("session 'reachy' only", lambda r: r["sess"] == "reachy"),
                   ("bench19-speak excluded", lambda r: r["sess"] != "bench19-speak")]:
    print(f"\n{label}:")
    k = [r for r in known if sel(r)]
    rate([r for r in k if r["bare"] == 0], "NO bare promise carried")
    rate([r for r in k if r["bare"] >= 1], "at least ONE bare promise carried")

print("\nTHE TABLE THAT DECIDES IT -- 2026-09-23, session 'reachy':")
print("  (X) bare-promise count is a reconstruction; (R) the outcome is the "
      "tool_loop row")
for r in known:
    if r["p"]["ts"] >= "2026-09-23T04:00:00Z" and r["sess"] == "reachy":
        print(f"  {r['p']['ts'][11:19]}Z  {'KEPT  ' if r['p']['kept'] else 'MISSED'}  "
              f"bare promises in region = {r['bare']}")
print("  08:07:09Z missed with ZERO to imitate; 08:23:35Z kept with THREE.")
