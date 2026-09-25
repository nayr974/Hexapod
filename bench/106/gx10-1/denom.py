#!/usr/bin/env python3
"""106 item 2: which denominator. READ ONLY, same describe-window
construction as gap.py / e3.py (sev_event started_at + call_ms)."""
import sqlite3, bisect
from datetime import datetime, timezone
DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db = sqlite3.connect(DB, uri=True); db.execute("PRAGMA query_only=ON")
def T(s):
    for f in ("%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%SZ"):
        try: return datetime.strptime(s, f).replace(tzinfo=timezone.utc).timestamp()
        except (ValueError, TypeError): pass
ERA = "2026-09-19T05:35:08"; ABORT = "2026-09-20T21:44:45"

def windows(since):
    W = []
    for s, c in db.execute(
        "select json_extract(json,'$.started_at'),json_extract(json,'$.call_ms') "
        "from ledger where writer='perception.sev' "
        "and json_extract(json,'$.event')='sev_event' and ts>=?", (since,)):
        t = T(s)
        if t and c: W.append((t, t + c/1000.0))
    W.sort(); return W, [w[0] for w in W]

def inflight(W, S, t):
    i = bisect.bisect_right(S, t) - 1
    while i >= 0 and S[i] > t - 30:
        if W[i][1] >= t: return True
        i -= 1
    return False

for label, since in (("ERA   (>=%s)" % ERA, ERA), ("POST-ABORT (>=%s)" % ABORT, ABORT)):
    W, S = windows(since)
    allp = [r[0] for r in db.execute(
        "select p.ts from runs p where p.state='PENDING' and p.writer='brain.turn' "
        "and p.session_id='reachy' and p.ts>=? order by p.ts", (since,))]
    strp = [r[0] for r in db.execute(
        "select p.ts from runs p join runs s on s.run_id=p.run_id and s.state='STREAMING' "
        "where p.state='PENDING' and p.writer='brain.turn' and p.session_id='reachy' "
        "and p.ts>=? and s.ttft_ms is not null order by p.ts", (since,))]
    na = sum(1 for ts in allp if inflight(W, S, T(ts)))
    ns = sum(1 for ts in strp if inflight(W, S, T(ts)))
    unstreamed = [ts for ts in allp if ts not in set(strp)]
    nu = sum(1 for ts in unstreamed if inflight(W, S, T(ts)))
    print(f"{label}")
    print(f"  ALL PENDINGs            : {na:3d} / {len(allp):3d} = {100*na/len(allp):.1f} %")
    print(f"  PENDINGs with a TTFT    : {ns:3d} / {len(strp):3d} = {100*ns/len(strp):.1f} %")
    print(f"  the difference (no TTFT): {nu:3d} / {len(unstreamed):3d}  <- never tested by gap.py/e3.py")

# --- the PRE-abort arm of the same comparison (A.2's "17/124 = 13.7 %") ---
W, S = windows(ERA)
for lbl, extra in (("PRE-ABORT (era .. abort)", " and p.ts<'%s'" % ABORT),):
    allp = [r[0] for r in db.execute(
        "select p.ts from runs p where p.state='PENDING' and p.writer='brain.turn' "
        "and p.session_id='reachy' and p.ts>=?" + extra + " order by p.ts", (ERA,))]
    strp = [r[0] for r in db.execute(
        "select p.ts from runs p join runs s on s.run_id=p.run_id and s.state='STREAMING' "
        "where p.state='PENDING' and p.writer='brain.turn' and p.session_id='reachy' "
        "and p.ts>=?" + extra + " and s.ttft_ms is not null order by p.ts", (ERA,))]
    na = sum(1 for ts in allp if inflight(W, S, T(ts)))
    ns = sum(1 for ts in strp if inflight(W, S, T(ts)))
    print(f"{lbl}")
    print(f"  ALL PENDINGs         : {na:3d} / {len(allp):3d} = {100*na/len(allp):.1f} %")
    print(f"  PENDINGs with a TTFT : {ns:3d} / {len(strp):3d} = {100*ns/len(strp):.1f} %")

# --- what 457 is: the window that produces it ---
for lbl, since in (("ts>='2026-09-19' (midnight)", "2026-09-19"),
                   ("ts>=era 05:35:08", ERA)):
    n = db.execute("select count(*) from runs where state='PENDING' and writer='brain.turn' "
                   "and session_id='reachy' and ts>=?", (since,)).fetchone()[0]
    print(f"  PENDINGs {lbl:30s} = {n}")
