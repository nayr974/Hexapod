import sqlite3,json,gzip,base64,sys,time
t0=time.time()
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro",uri=True)
c.execute("pragma query_only=1")
EV="json_extract(json,'$.event')"
START='2026-11-15T23:00:00'
def byev(src,ev,minid=0):
    out=[]
    for i,ts,w,j in c.execute(f"select id,ts,writer,json from ledger where source=? and {EV}=? and id>? order by id desc",(src,ev,minid)):
        if ts<START: break
        out.append({"id":i,"ts":ts,"writer":w,"j":json.loads(j)})
    return out[::-1]
th=byev('appraiser','subconscious.thought')
lk=byev('appraiser','subconscious.look')
minid=th[0]['id']-200000
ids=set()
for r in th:
    for ci in r['j'].get('cites') or []:
        if ci.get('table')=='ledger': ids.add(ci['id'])
    op=((r['j'].get('effect') or {}).get('attention') or {}).get('opening')
    if op: ids.add(op)
cited={}
ids=sorted(ids)
for k in range(0,len(ids),500):
    ch=ids[k:k+500]
    for i,ts,src,j in c.execute("select id,ts,source,json from ledger where id in (%s)"%",".join("?"*len(ch)),ch):
        b=json.loads(j)
        if b.get('event')=='sev_event':
            b={k2:b.get(k2) for k2 in ('event','text','doing','actor','salience','novelty','novelty_prior','confirmed','trigger','vl_score','emitted','motion','interval','tier')}
        cited[i]={"ts":ts,"source":src,"j":b}
def slim_init(b):
    return {k:b.get(k) for k in ('event','ts','occasion','who','decided','refused','held','kind','why','chosen','held_by')}
ini=[]
for i,ts,j in c.execute(f"select id,ts,json from ledger where source='social' and {EV}='social.initiate' and id>? order by id desc",(minid,)):
    if ts<START: break
    b=json.loads(j)
    if str(b.get('occasion') or '').startswith('op'):
        ini.append({"id":i,"ts":ts,"j":slim_init(b)})
l4=[{"id":r['id'],"ts":r['ts'],"j":r['j']} for r in byev('social','social.l4',minid)]
ops=byev('social','social.opening',minid)
ops=[{"id":r['id'],"ts":r['ts'],"j":r['j']} for r in ops if r['j'].get('kind')=='noticed']
out={"read_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"thoughts":th,"looks":lk,"cited":cited,"initiate":ini,"l4":l4,"noticed_openings":ops}
sys.stdout.write(base64.b64encode(gzip.compress(json.dumps(out).encode())).decode())
sys.stderr.write("secs %.1f th %d lk %d cited %d ini %d l4 %d ops %d\n"%(time.time()-t0,len(th),len(lk),len(cited),len(ini),len(l4),len(ops)))
