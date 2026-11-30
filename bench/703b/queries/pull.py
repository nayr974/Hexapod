# 703 B: one read-only pull of gx10-1's store for the replay of 700's 799 pushes.
# Sent as: ssh ryan@192.168.88.1 'timeout 120 python3 -' < pull.py > pull.b64
# Indexed reads only: ledger_source_event_id (source + json event), the ledger
# primary key for cited rows, turns_ts.
import sqlite3,json,gzip,base64,sys,time
t0=time.time()
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro",uri=True)
c.execute("pragma query_only=1")
EV="json_extract(json,'$.event')"
START='2026-11-25T00:00:00'; END='2026-11-29T21:19:06'
def byev(src,ev,slim=None):
    out=[]
    for i,ts,j in c.execute(f"select id,ts,json from ledger where source=? and {EV}=? order by id desc",(src,ev)):
        if ts<START: break
        if ts>=END: continue
        b=json.loads(j)
        if slim: b={k:b.get(k) for k in slim}
        out.append({"id":i,"ts":ts,"j":b})
    return out[::-1]
th=byev('appraiser','subconscious.thought',('event','at','thought','kind','strength','touches','feeling','meets','filed','was','cites','effect'))
ids=sorted({ci['id'] for r in th for ci in (r['j'].get('cites') or []) if ci.get('table')=='ledger'})
cited={}
for k in range(0,len(ids),500):
    ch=ids[k:k+500]
    for i,ts,src,j in c.execute("select id,ts,source,json from ledger where id in (%s)"%",".join("?"*len(ch)),ch):
        b=json.loads(j)
        cited[i]={"source":src,"j":{k2:b.get(k2) for k2 in ('event','actor','identity','key','who','kind','emitted','text')}}
mx=byev('mood','mood.exchange'); mh=byev('mood','mood_history')
il=byev('route','mind.inner_life',('event','at','run_id','effects','trigger'))
pe=[]
for ev in ('person.enter','person.reappear'):
    pe+=byev('perception',ev,('event','identity','key','who','name'))
turns=[dict(zip(('id','ts','run_id','text'),r)) for r in c.execute(
    "select id,ts,run_id,text from turns where ts>=? and ts<? and role='assistant' and run_id is not null",(START,END)) if r[3] and 'FEEL' in r[3]]
mood=c.execute("select json from state where key='mind.mood'").fetchone()
out={"read_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"thoughts":th,"cited":cited,"mood_exchange":mx,
     "mood_history":mh,"inner_life":il,"person":pe,"feel_turns":turns,"mood_now":json.loads(mood[0]) if mood else None}
sys.stdout.write(base64.b64encode(gzip.compress(json.dumps(out).encode())).decode())
sys.stderr.write("secs %.1f th %d cited %d mx %d mh %d il %d pe %d turns %d\n"%(time.time()-t0,len(th),len(cited),len(mx),len(mh),len(il),len(pe),len(turns)))
