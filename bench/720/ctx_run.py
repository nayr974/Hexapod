CJSON=r'''[{"id": 45074, "ts": "2026-11-28T04:11:55.625Z", "run": "rab469da849ec"}, {"id": 45076, "ts": "2026-11-28T04:12:14.589Z", "run": "ra4b3e395a55a"}, {"id": 45189, "ts": "2026-11-28T08:05:12.291Z", "run": "r682497fbdc7b"}, {"id": 45373, "ts": "2026-11-28T18:55:29.910Z", "run": "r51e957f04594"}, {"id": 45391, "ts": "2026-11-28T19:16:37.954Z", "run": "rd3d70f94fa3a"}, {"id": 45425, "ts": "2026-11-28T22:06:47.351Z", "run": "rf324cba1e01d"}, {"id": 45473, "ts": "2026-11-29T00:15:22.226Z", "run": "r09ad9150988c"}, {"id": 45506, "ts": "2026-11-29T01:35:41.690Z", "run": "r38ce07259af1"}, {"id": 45527, "ts": "2026-11-29T02:10:49.372Z", "run": "r3f7e9a674a3b"}, {"id": 45541, "ts": "2026-11-29T02:12:37.132Z", "run": "re391c32dead5"}, {"id": 45553, "ts": "2026-11-29T02:14:17.154Z", "run": "r268659c25bae"}, {"id": 45767, "ts": "2026-11-29T03:55:13.103Z", "run": "r093ef8d65ff6"}, {"id": 45787, "ts": "2026-11-29T04:47:56.603Z", "run": "r9bb68b7db64d"}, {"id": 45795, "ts": "2026-11-29T04:50:55.202Z", "run": "rfb15cb6ab617"}, {"id": 45877, "ts": "2026-11-29T06:53:35.475Z", "run": "rcf0dbccc5f17"}, {"id": 45884, "ts": "2026-11-29T07:03:40.640Z", "run": "r4a7d0dde6aec"}, {"id": 45898, "ts": "2026-11-29T07:06:27.553Z", "run": "rdfa9bc280c15"}, {"id": 46112, "ts": "2026-11-29T20:17:22.253Z", "run": "rb553276fe241"}, {"id": 46114, "ts": "2026-11-29T20:17:30.510Z", "run": "r4ba566f1592a"}, {"id": 46147, "ts": "2026-11-29T20:58:17.534Z", "run": "r2f967db4f9b9"}, {"id": 47168, "ts": "2026-11-30T06:51:34.676Z", "run": "r403d38ee1d31"}, {"id": 47222, "ts": "2026-11-30T07:37:47.335Z", "run": "r353bb6eb36ab"}, {"id": 47241, "ts": "2026-11-30T08:14:51.855Z", "run": "r6345f2d2a1e7"}, {"id": 47287, "ts": "2026-11-30T16:13:59.641Z", "run": "r52b2f5239262"}, {"id": 47360, "ts": "2026-11-30T19:44:57.033Z", "run": "ra4f6d5aff631"}, {"id": 47676, "ts": "2026-11-30T21:54:23.885Z", "run": "r23a6ac924ee8"}, {"id": 47761, "ts": "2026-12-01T01:08:44.019Z", "run": "r906cc10ef8f1"}, {"id": 47792, "ts": "2026-12-01T01:58:18.318Z", "run": "ra60a9f8dc0fc"}, {"id": 47794, "ts": "2026-12-01T01:58:28.212Z", "run": "r0bb66f5f2211"}, {"id": 47796, "ts": "2026-12-01T01:58:40.916Z", "run": "r176ea448ad1f"}, {"id": 45155, "ts": "2026-11-28T06:52:50.582Z", "run": "r0b60080822ca"}, {"id": 45335, "ts": "2026-11-28T18:31:19.060Z", "run": "r71bb7f54cd79"}, {"id": 45343, "ts": "2026-11-28T18:33:31.221Z", "run": "r8ac55f2067f1"}, {"id": 45347, "ts": "2026-11-28T18:36:52.185Z", "run": "r9e0c405a867b"}, {"id": 45349, "ts": "2026-11-28T18:37:03.626Z", "run": "r09b4b45b223f"}]'''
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
