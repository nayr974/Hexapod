import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
def id_at(ts):
    lo,hi=8000000,c.execute("select max(id) from ledger").fetchone()[0]
    while lo<hi:
        m=(lo+hi)//2
        r=c.execute("select ts from ledger where id>=? order by id limit 1",(m,)).fetchone()
        if r[0]<ts: lo=m+1
        else: hi=m
    return lo
a,b=id_at('2026-12-01T01:57:40'),id_at('2026-12-01T01:58:20')
print(a,b)
for r in c.execute("select id,ts,source,writer,json from ledger where id between ? and ? and writer not in ('perception.objects','perception.faces') order by id",(a,b)):
    print(r[0],r[1],r[2],r[3],r[4][:1500])
print("RUNS")
for r in c.execute("select * from runs where run_id='ra60a9f8dc0fc'"): print(r)
for r in c.execute("select * from tool_calls where run_id='ra60a9f8dc0fc'"): print(r)
