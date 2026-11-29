import sqlite3,json,gzip,base64,sys,time,collections
t0=time.time()
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro",uri=True)
c.execute("pragma query_only=1")
EV="json_extract(json,'$.event')"
START='2026-11-15T23:00:00'
cols="id,ts,session_id,turn_seq,role,text,speaker,source,run_id,speech_outcome,superseded_by"
rows=[dict(zip(cols.split(","),r)) for r in c.execute(f"select {cols} from turns where ts>=? order by ts",(START,))]
sess=collections.Counter(r['session_id'] for r in rows)
def byev(src,ev,start=START):
    out=[]
    for i,ts,j in c.execute(f"select id,ts,json from ledger where source=? and {EV}=? order by id desc",(src,ev)):
        if ts<start: break
        out.append({"id":i,"ts":ts,"j":json.loads(j)})
    return out[::-1]
mx=byev('mood','mood.exchange'); mh=byev('mood','mood_history')
il=byev('route','mind.inner_life'); ilm=byev('route','mind.inner_life.mull')
pe=[]
for ev in ('person.enter','person.reappear','person.leave'):
    pe+=[{"id":r['id'],"ts":r['ts'],"j":{k:r['j'].get(k) for k in ('event','identity','key','who','name')}} for r in byev('perception',ev)]
cur=[{"key":k,"ts":ts,"j":json.loads(j)} for k,ts,j in c.execute("select key,ts,json from state where key>='curiosity.' and key<'curiosity/'")]
cur=[x for x in cur if (x['j'].get('origin')=='subconscious') or x['ts']>=START]
st={}
for k in ('mind.subconscious','mind.subconscious.cursor','mind.subconscious.surface','mind.subconscious.carried','mind.mood'):
    r=c.execute("select json from state where key=?",(k,)).fetchone()
    st[k]=json.loads(r[0]) if r else None
out={"turns":rows,"sessions":dict(sess),"mood_exchange":mx,"mood_history":mh,"inner_life":il,"inner_life_mull":ilm,"person":pe,"curiosities":cur,"state":st}
sys.stdout.write(base64.b64encode(gzip.compress(json.dumps(out).encode())).decode())
sys.stderr.write("secs %.1f turns %d sess %s mx %d mh %d il %d ilm %d pe %d cur %d\n"%(time.time()-t0,len(rows),dict(sess),len(mx),len(mh),len(il),len(ilm),len(pe),len(cur)))
