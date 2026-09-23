#!/usr/bin/env python3
"""Task 74 worked cases: is the gateway's audio send FLOW-CONTROLLED downstream?

Reads the 200 newest audio_end tts_trace rows on session 'reachy' READ-ONLY and,
per reply, measures the LEAD -- seconds of PCM handed to send_bytes minus wall
seconds elapsed -- at the instant each chunk's send begins, and how long that
send took (t_sent_to_pi_ms - t_chunk_received_ms, both the gateway's own stamps).

If the pipe were open-loop, send duration would be independent of lead.
If it is flow-controlled by a bounded downstream buffer, sends are ~0 ms below
some lead and block above it, and the lead is capped.
"""
import sqlite3, json
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db=sqlite3.connect(DB,uri=True)
q="""SELECT ts,json FROM ledger
     WHERE json_extract(json,'$.event')='tts_trace'
       AND json_extract(json,'$.reason')='audio_end'
       AND json_extract(json,'$.session_id')='reachy'
     ORDER BY ts DESC LIMIT 200"""
rows=list(db.execute(q))
print(f"CONTROL: {len(rows)} audio_end traces read (a zero here would be a real zero)")
buckets={}   # lead bucket -> [n, n_blocked>50ms, max_block]
maxlead=[]; firstblock=[]; replies=0; withchunks=0
for ts,j in rows:
    d=json.loads(j); ch=d.get('chunks') or []
    sr=d.get('sample_rate') or 24000
    replies+=1
    if not ch or ch[0][3] is None: continue
    withchunks+=1
    cum=0; ml=-9; fb=None
    for idx,b,rec,sent in ch:
        if sent is None: continue
        lead = cum/(2.0*sr) - rec/1000.0
        block = sent-rec
        ml=max(ml,lead)
        k=int(lead)            # 1-second buckets
        e=buckets.setdefault(k,[0,0,0.0]); e[0]+=1
        if block>50: e[1]+=1; e[2]=max(e[2],block); fb = lead if fb is None else fb
        cum+=b
    maxlead.append(ml)
    if fb is not None: firstblock.append(fb)
print(f"replies with a per-chunk list: {withchunks}/{replies}")
print(f"\nSEND DURATION vs LEAD (lead = audio handed to socket minus wall elapsed, at send start)")
print(f"{'lead bucket s':>14} {'chunks':>8} {'blocked>50ms':>13} {'%':>7} {'worst block ms':>15}")
for k in sorted(buckets):
    n,nb,mb=buckets[k]
    print(f"{k:>10} - {k+1:<2} {n:>8} {nb:>13} {100*nb/n:>6.1f}% {mb:>15.1f}")
def pct(v,p):
    v=sorted(v); return v[min(len(v)-1,int(len(v)*p))]
print(f"\nMAX LEAD per reply (n={len(maxlead)}): min {min(maxlead):.2f}  p50 {pct(maxlead,.5):.2f}  p90 {pct(maxlead,.9):.2f}  MAX {max(maxlead):.2f}")
print(f"LEAD AT FIRST BLOCK per reply that blocked (n={len(firstblock)}): min {min(firstblock):.2f}  p50 {pct(firstblock,.5):.2f}  max {max(firstblock):.2f}")
