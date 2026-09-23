#!/usr/bin/env python3
"""Task 74 worked cases, part 2: what a CLAUSE BOUNDARY costs in the audio itself,
and whether TEXT STALL pairs sit at mid-sentence cuts.

READ-ONLY. Population: the 200 newest audio_end tts_trace rows on session 'reachy'
(Ryan's own; bench sessions excluded by session_id before anything is counted).
No clause text is printed -- only the CLASS of its final character.
"""
import sqlite3, json
db=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro",uri=True)
q="""SELECT ts,json FROM ledger
     WHERE json_extract(json,'$.event')='tts_trace'
       AND json_extract(json,'$.reason')='audio_end'
       AND json_extract(json,'$.session_id')='reachy'
     ORDER BY ts DESC LIMIT 200"""
rows=list(db.execute(q)); print(f"CONTROL: {len(rows)} traces (a zero would be a real zero)")
SENT=set('.!?…'); MARK=set(',;:-—–')
xs=[];ys=[];pairs=[]
for ts,j in rows:
    d=json.loads(j); cl=sorted(d['clauses'],key=lambda c:c['index'])
    for c in cl:
        if c.get('audio_seconds') and c.get('chars'):
            xs.append(c['chars']); ys.append(c['audio_seconds'])
    for a,b in zip(cl,cl[1:]):
        if b['index']!=a['index']+1: continue
        if a.get('t_first_chunk_ms') is None or b.get('t_first_chunk_ms') is None: continue
        t=(a.get('text') or '').rstrip(); last=t[-1] if t else ''
        kind='sentence' if last in SENT else ('mark' if last in MARK else 'midsent')
        rd=(b['t_request_ms']-a['t_request_ms'])/1000.0
        stall = rd > a['audio_seconds']
        pairs.append((kind, stall, a['chars'], a['audio_seconds'], round(rd-a['audio_seconds'],3), ts))
n=len(xs); mx=sum(xs)/n; my=sum(ys)/n
k=sum((x-mx)*(y-my) for x,y in zip(xs,ys))/sum((x-mx)**2 for x in xs); a0=my-k*mx
print(f"\nFIT over {n} clauses: audio_seconds = {a0:.3f} + {k:.5f} x chars")
print(f"  -> per-clause FIXED audio cost {a0*1000:.0f} ms (engine lead-in + tail, inside audio_seconds)")
print(f"  -> speaking rate {1/k:.1f} chars/s of speech")
print(f"  -> PLUS the gateway's own inter-clause pause_ms (200 on every clause but the reply's first)")
print(f"  => a clause boundary costs about {a0*1000+200:.0f} ms of silence in the stream, at EVERY boundary")
print(f"\nCROSS-CHECK on the two worked replies: turn_marks pcm_seconds - trace audio_seconds")
for tid,lab in ((543561,'15:17'),(545200,'15:44')):
    r=db.execute("SELECT json FROM ledger WHERE id=?",(tid,)).fetchone()
    if r:
        m=json.loads(r[0])
        if m.get('event')=='turn_marks': print(f"   {lab}: pcm_seconds {m['pcm_seconds']}")
print(f"\nSTALL RATE BY THE CUT'S TERMINAL MARK  (stall = t_request delta > previous audio_seconds)")
print(f"{'cut ends in':>12} {'pairs':>7} {'stalls':>7} {'rate':>8} {'median prev chars':>19}")
for kind in ('sentence','mark','midsent'):
    P=[p for p in pairs if p[0]==kind]; S=[p for p in P if p[1]]
    ch=sorted(p[2] for p in P)
    print(f"{kind:>12} {len(P):>7} {len(S):>7} {100*len(S)/max(1,len(P)):>7.1f}% {ch[len(ch)//2] if ch else 0:>19}")
print(f"\nTOTAL pairs {len(pairs)}, stalls {sum(1 for p in pairs if p[1])}")
