import sqlite3
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
rows=list(c.execute("select id,ts,role,source,run_id,speech_outcome,text from turns where session_id='reachy' and id<=47892 and id>46500 order by id"))
out=[];prev=None
for r in rows:
    if r[2]=='assistant' and prev and prev[3]=='social' and prev[4]==r[4]:
        out.append(r)
    prev=r
last=out[-20:]
n=0
for r in last:
    t=(r[6] or "").replace("SAY:","").strip()
    hit=t.startswith("On another subject")
    n+=hit
    print(r[0],r[1],r[5],"HIT" if hit else "   ",t[:90])
print("began with 'On another subject':",n,"of",len(last))
print("since 47892:",[ (r[0],r[1]) for r in c.execute("select id,ts from turns where session_id='reachy' and id>47892 and role='assistant' and text like 'On another subject%'")])
