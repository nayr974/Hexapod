import sqlite3,json,collections
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
MAX=c.execute("select max(id) from ledger").fetchone()[0]
def id_at(ts):
    lo,hi=7000000,MAX
    while lo<hi:
        m=(lo+hi)//2
        r=c.execute("select ts from ledger where id>=? order by id limit 1",(m,)).fetchone()
        if r is None or r[0]>=ts: hi=m
        else: lo=m+1
    return lo
a,b=id_at("2026-12-01T03:21:30"),id_at("2026-12-01T03:22:05")
cnt=collections.Counter()
for lid,ts,src,wr,js in c.execute("select id,ts,source,writer,json from ledger where id between ? and ?",(a,b)):
    try: d=json.loads(js)
    except Exception: continue
    ev=d.get("event") if isinstance(d,dict) else None
    cnt[(src,wr,ev)]+=1
    if 'standing up' in js or 'r3f1f7a392756' in js or (ev and ('act' == ev or 'decision' in str(ev) or 'raise' in str(ev))):
        print(lid,ts,src,wr,ev,js[:3000]); print()
for k,v in cnt.most_common(60): print(v,k)
