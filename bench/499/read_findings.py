import sqlite3, json, os
p=os.path.expanduser("~/.local/share/hexapod/hexapod.db")
c=sqlite3.connect("file:"+p+"?mode=ro", uri=True)
def L(j):
    d=json.loads(j)
    if isinstance(d,str): d=json.loads(d)
    return d
since="2026-11-16T01:30:00"
want={"goals.lookup","agenda.created","agenda_collect","social.act","social.outcome","person.enter","person.leave","interests.fed","goals.closed","agenda.raised","agenda.dropped"}
for i,ts,w,j in c.execute("select id,ts,writer,json from ledger where ts>=? order by id",(since,)):
    d=L(j)
    ev=d.get("event") if isinstance(d,dict) else None
    if ev in want or (ev and (ev.startswith("goals.") or ev.startswith("interests.") or ev.startswith("agenda"))):
        s=json.dumps(d)
        if ev=="goals.lookup": s=json.dumps({k:d.get(k) for k in ("goal","found","n","step","agenda","interest","kind","slot","why")})+" FINDING:"+str(d.get("finding"))[:300]
        print(i,ts,w,s[:700])
