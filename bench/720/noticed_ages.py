import sqlite3,json,datetime
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
def ep(t): return datetime.datetime.fromisoformat(t.replace("Z","+00:00")).timestamp()
out=[]
for i,ts,js in c.execute("select id,ts,json from ledger where source='gateway' and json_extract(json,'$.event')='turn_request' and id>7300000 order by id"):
    d=json.loads(js)
    if d.get("session_id")!="reachy" or d.get("request_index")!=1: continue
    n=d.get("noticed")
    if not n or not n.get("ledger_id"): continue
    r=c.execute("select ts,json from ledger where id=?",(n["ledger_id"],)).fetchone()
    if not r: continue
    t=json.loads(r[1])
    out.append({"req":i,"ts":ts,"run":d.get("run_id"),"lid":n["ledger_id"],"text":n.get("text"),"strength":n.get("strength"),
                "thought_ts":r[0],"age_s":round(ep(ts)-ep(r[0]),1),"kind":t.get("kind"),"cites":t.get("cites")})
print(json.dumps(out))
