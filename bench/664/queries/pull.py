import sqlite3,json,sys,gzip
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro",uri=True)
W0="2026-11-15T02:46:00"
out={"W0":W0}
out["now"]=c.execute("select max(ts) from ledger where source='social'").fetchone()[0]
st={}
for k,j,ts,u,w in c.execute("select key,json,ts,updated_at,writer from state where key in ('mind.agenda','mind.goals','mind.intentions','mind.rituals','mind.curiosity','mind.topics')"):
    st[k]={"json":json.loads(j),"ts":ts,"updated_at":u,"writer":w}
out["state"]=st
cur={}
for k,j,ts,u,w in c.execute("select key,json,ts,updated_at,writer from state where key>='curiosity.' and key<'curiosity/'"):
    d=json.loads(j)
    # drop heavy work text beyond 300 chars
    cur[k]={"json":d,"ts":ts,"updated_at":u,"writer":w}
out["curiosity"]=cur
EV=["agenda.created","agenda.expired","agenda.raised","agenda.source_closed","agenda.answered","agenda.not_his","agenda.cooled","agenda.taken_up","agenda.family_cooled","agenda.reopened","agenda.declined","agenda.superseded","agenda.moment_any","topic.work","topic.merged","social.submit","social.own_line.taken_up","social.question_left","night.note","mind.say","mind.relief","social.outcome","social.dismissal","social.act"]
led=[]
for ev in EV:
    for i,ts,w,j in c.execute("select id,ts,writer,json from ledger where source='social' and json_extract(json,'$.event')=? and ts>=?",(ev,W0)):
        led.append({"id":i,"ts":ts,"writer":w,"source":"social","j":json.loads(j)})
ini=[]
for i,ts,j in c.execute("select id,ts,json from ledger where source='social' and json_extract(json,'$.event')='social.initiate' and ts>=?",(W0,)):
    d=json.loads(j)
    if d.get("chosen"): ini.append({"id":i,"ts":ts,"chosen":d.get("chosen"),"who":d.get("who"),"opening":d.get("opening")})
out["initiate_chosen"]=ini
for src,ev in (("appraiser","subconscious.thought"),("route","mind.notice")):
    for i,ts,w,j in c.execute("select id,ts,writer,json from ledger where source=? and json_extract(json,'$.event')=? and ts>=?",(src,ev,W0)):
        d=json.loads(j)
        if d.get("agenda_ref"): led.append({"id":i,"ts":ts,"writer":w,"source":src,"j":d})
out["ledger"]=led
tu=[]
for row in c.execute("select id,ts,session_id,turn_seq,role,text,source,speech_outcome,run_id from turns where ts>=? and session_id='reachy'",(W0,)):
    tu.append(dict(zip(["id","ts","session_id","turn_seq","role","text","source","speech_outcome","run_id"],row)))
out["turns"]=tu
out["turn_cols"]=[r[1] for r in c.execute("pragma table_info(turns)")]
out["sessions"]=c.execute("select session_id,count(*),min(ts),max(ts) from turns where ts>=? group by session_id",(W0,)).fetchall()
out["run_sessions"]=c.execute("select session_id,count(*) from runs where ts>=? group by session_id",(W0,)).fetchall()
sys.stdout.buffer.write(gzip.compress(json.dumps(out).encode()))
