import sqlite3, json, collections
DB="file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
db=sqlite3.connect(DB,uri=True)
c=collections.Counter(); first={}; last={}
for ts,j in db.execute("""select ts,json from ledger where writer='perception.gist'
     and json_extract(json,'$.event')='gist_skipped' order by ts"""):
    r=json.loads(j).get("reason")
    c[r]+=1; first.setdefault(r,ts); last[r]=ts
for r,n in c.most_common():
    print(f"{r:20s} {n:5d}  first {first[r]}  last {last[r]}")
print()
print("gist_call rows:", db.execute("""select count(*),min(ts),max(ts) from ledger
   where writer='perception.gist' and json_extract(json,'$.event')='gist_call'""").fetchone())
