import sqlite3,json,collections
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro",uri=True)
W0="2026-11-15T02:46:00"
cnt=collections.Counter()
for ts,j in c.execute("select ts,json from ledger where source='social' and ts>=?",(W0,)):
    try: e=json.loads(j).get("event","")
    except Exception: e="?"
    cnt[e]+=1
for k,v in cnt.most_common(): print(v,k)
print(c.execute("select min(ts),max(ts) from ledger where source='social' and ts>=?",(W0,)).fetchone())
