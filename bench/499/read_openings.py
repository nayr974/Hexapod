import sqlite3, json, os
p=os.path.expanduser("~/.local/share/hexapod/hexapod.db")
c=sqlite3.connect("file:"+p+"?mode=ro", uri=True)
def L(j):
    d=json.loads(j)
    if isinstance(d,str): d=json.loads(d)
    return d
since="2026-11-16T01:31:00"
out={"open":[], "init":[], "pres":[], "acts":[], "turns":[]}
for i,ts,w,j in c.execute("select id,ts,writer,json from ledger where ts>=? order by id",(since,)):
    if w not in ("brain.social.scene","brain.social.moment","perception.room","brain.social.perform","brain.social.bid"): continue
    d=L(j); ev=d.get("event")
    if ev=="social.opening": out["open"].append([i,ts,d.get("kind"),d.get("who")])
    elif ev=="social.initiate" and d.get("kind")=="occasion": out["init"].append([ts,d.get("occasion"),(d.get("drained") or {}).get("agenda",0),d.get("decided"),d.get("refused"),d.get("welcome")])
    elif ev in ("person.enter","person.leave") and d.get("key")=="id:Ryan": out["pres"].append([ts,ev])
    elif ev=="social.act" and w=="brain.social.perform": out["acts"].append([ts,d.get("rung"),d.get("delivered"),d.get("origin"),d.get("why")])
cols=[r[1] for r in c.execute("pragma table_info(turns)")]
for r in c.execute("select id,ts,role,source,session_id from turns where ts>=? and role='user' order by id",(since,)):
    out["turns"].append(list(r))
print(json.dumps(out))
