#!/usr/bin/env python3
"""Task 75 A.1 rate arithmetic + A.3: the gist's own outcome. Reads only."""
import sqlite3, json, bisect, statistics as st
from datetime import datetime, timezone

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
def iso(s):
    return None if s is None else datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()
db = sqlite3.connect(DB, uri=True)

G = []
for (j,) in db.execute("""SELECT json FROM ledger WHERE writer='perception.gist'
        AND json_extract(json,'$.event')='gist_call' ORDER BY ts"""):
    d = json.loads(j)
    s, ms = iso(d.get("started_at")), d.get("call_ms")
    if s is None or not ms: continue
    G.append((s, s + ms/1000.0, d))
G.sort()
ms = [d["call_ms"] for _,_,d in G]
span = G[-1][1] - G[0][0]
print(f"gist calls n={len(G)}  call_ms p50 {st.median(ms):.0f}  p90 {sorted(ms)[int(.9*len(ms))]:.0f}  max {max(ms):.0f}")
print(f"era {span/3600:.1f} h; calls/hour {len(G)/(span/3600):.1f} (a 60 s grid would give 60.0)")
print(f"DUTY CYCLE = sum(call_ms)/wall = {sum(ms)/1000.0/span*100:.2f}%  "
      f"-> naive exposure 1 reply in {span*1000/sum(ms):.1f}")

# skips
SK = {}
for (j,) in db.execute("""SELECT json FROM ledger WHERE writer='perception.gist'
        AND json_extract(json,'$.event')='gist_skipped'"""):
    d = json.loads(j); SK[d.get("reason")] = SK.get(d.get("reason"),0)+1
print(f"gist_skipped by reason: {SK}  (total {sum(SK.values())})")

# --- reply windows, Ryan's session, every terminal reason (the gist yields on
#     STATE, not on how the reply ended) -------------------------------------
W = []
for (j,) in db.execute("""SELECT json FROM ledger WHERE json_extract(json,'$.event')='tts_trace'
        AND json_extract(json,'$.session_id')='reachy' ORDER BY ts"""):
    d = json.loads(j)
    t0 = iso(d.get("t0_ts")); tot = d.get("totals") or {}
    end = tot.get("t_last_sent_ms") or tot.get("t_last_chunk_ms")
    if t0 is None or end is None: continue
    W.append((t0, t0 + end/1000.0, d))
W.sort()
ws = [w[0] for w in W]; we = [w[1] for w in W]
print(f"\nreply windows (session reachy, all reasons): {len(W)}")

started_in, overlapped = [], 0
for s, e, d in G:
    hit = False
    i = bisect.bisect_right(ws, e) - 1
    j = i
    while j >= 0 and ws[j] > s - 600.0:
        if we[j] >= s:
            hit = True
            if ws[j] <= s <= we[j]:
                started_in.append((s, d, W[j]))
        j -= 1
    overlapped += hit
print(f"A.3 gist calls overlapping a reply at all : {overlapped}")
print(f"A.3 gist calls that STARTED inside one    : {len(started_in)}")
for s, d, w in started_in:
    print(f"   start {d['started_at']}  call {d['call_ms']:.0f} ms | reply t0 {w[2]['t0_ts']} "
          f"reason={w[2]['reason']} run={w[2]['run_id']} "
          f"drive={w[2].get('drive')} driven={w[2].get('driven')} "
          f"into-reply {(s-w[0]):.1f}s of {(w[1]-w[0]):.1f}s")
