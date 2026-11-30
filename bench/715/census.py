import sqlite3,json,re
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
RE=re.compile(r"\b(you (?:said|told|asked|called|mentioned|threw|gave|answered|wanted|were saying|meant|said earlier|brought up|put|showed|played|corrected|did|used|described|explained|talked)|I asked you|you'd (?:said|asked|told|just)|when you (?:said|asked|told|called)|your (?:line|words|answer|question)|he (?:said|told|asked|called|mentioned))\b",re.I)
since='2026-11-27T22:24'
acts={}
for r in c.execute("select id,ts,json from ledger where source='social' and ts>=? and json_extract(json,'$.event')='social.act' order by id",(since,)):
    j=json.loads(r[2]);
    for p in j.get('parts') or []: acts[p]=(r[0],j.get('origin'),j.get('want'),j.get('why'),j.get('kind'),j.get('outcome'))
out=[]
for r in c.execute("select id,ts,run_id,speech_outcome,text from turns where ts>=? and session_id='reachy' and role='assistant' order by ts",(since,)):
    # only unprompted: preceding user turn of same run is social/presence/timer
    u=c.execute("select source from turns where run_id=? and role='user' limit 1",(r[2],)).fetchone()
    src=u[0] if u else None
    if src in ('voice','web','overheard'): continue
    a=acts.get(r[2])
    hit=RE.search(r[4] or '') or (a and a[2] and RE.search(a[2]))
    if hit:
        out.append(dict(turn=r[0],ts=r[1],run=r[2],outcome=r[3],src=src,text=(r[4] or '')[:300],act=a))
for o in out: print(json.dumps(o))
print(len(out),'recount-like unprompted lines;', len(acts),'acts')
