import sqlite3,json,re,sys,gzip
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro",uri=True)
A,B="2026-11-25T12:00:00","2026-11-28T12:00:00"
rows=c.execute("select id,ts,role,run_id,source,text from turns where ts>=? and ts<? and session_id='reachy-iv' order by id",(A,B)).fetchall()
out=[]
for i,r in enumerate(rows):
    if r[2]!="assistant": continue
    if not any(re.match(r"^\s*IDEA\b",l) for l in (r[5] or "").splitlines()): continue
    u=next((x for x in reversed(rows[:i]) if x[2]=="user" and x[3]==r[3]),None) or (rows[i-1] if i and rows[i-1][2]=="user" else None)
    if u is None: continue
    hist=c.execute("select role,text from turns where session_id='reachy-iv' and id<? order by id desc limit 8",(u[0],)).fetchall()[::-1]
    out.append({"assistant_id":r[0],"ts":r[1],"run_id":r[3],"user":u[5],"history":hist,"reply":r[5]})
sys.stdout.buffer.write(gzip.compress(json.dumps(out).encode()))
