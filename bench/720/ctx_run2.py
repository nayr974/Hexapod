CJSON=r'''[{"id": 47316, "ts": "2026-11-30T17:51:11.788Z", "run": "rf221050133b9"}, {"id": 45113, "ts": "2026-11-28T06:24:25.623Z", "run": "r142b9a36b759"}, {"id": 47348, "ts": "2026-11-30T19:43:51.600Z", "run": "r4c737b5444b1"}, {"id": 47729, "ts": "2026-11-30T22:31:34.549Z", "run": "r96b2df7c07bd"}, {"id": 45812, "ts": "2026-11-29T05:30:46.202Z", "run": "rb75cf7c4dd7b"}]'''
import sqlite3,json,sys,datetime
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
C=json.loads(CJSON)
MAX=c.execute("select max(id) from ledger").fetchone()[0]
def id_at(ts):
    lo,hi=7000000,MAX
    while lo<hi:
        m=(lo+hi)//2
        r=c.execute("select ts from ledger where id>=? order by id limit 1",(m,)).fetchone()
        if r is None or r[0]>=ts: hi=m
        else: lo=m+1
    return lo
def shift(ts,s):
    d=datetime.datetime.fromisoformat(ts.replace("Z","+00:00"))+datetime.timedelta(seconds=s)
    return d.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]+"Z"
res=[]
for x in C:
    a,b=id_at(shift(x["ts"],-600)),id_at(shift(x["ts"],2))
    o={"id":x["id"],"ts":x["ts"],"sev":[],"thoughts":[],"req":None,"room":[]}
    for lid,ts,src,wr,js in c.execute("select id,ts,source,writer,json from ledger where id between ? and ? and source in ('perception','appraiser','gateway') and writer in ('perception.sev','brain.mind_loop','brain.turn','perception.room')",(a,b)):
        try: d=json.loads(js)
        except Exception: continue
        ev=d.get("event") if isinstance(d,dict) else None
        if ev=="sev_event": o["sev"].append([lid,d.get("ts"),d.get("text"),d.get("doing"),d.get("emitted"),d.get("salience")])
        elif ev=="subconscious.thought": o["thoughts"].append([lid,ts,d.get("thought"),d.get("strength"),d.get("kind")])
        elif ev=="turn_request" and d.get("run_id")==x["run"] and d.get("request_index")==1: o["req"]={"noticed":d.get("noticed"),"room":d.get("room_block"),"bid":d.get("bid_cause"),"directive_chars":d.get("directive_chars"),"lid":lid}
        elif ev in ("person.enter","person.leave"): o["room"].append([lid,ts,ev,d.get("key")])
    res.append(o)
print(json.dumps(res))
