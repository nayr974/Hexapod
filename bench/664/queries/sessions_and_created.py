import sqlite3,json,collections
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro",uri=True)
W0="2026-11-15T02:46:00"
cnt=collections.Counter()
for s,n,mn,mx in c.execute("select session_id,count(*),min(ts),max(ts) from turns where ts>=? group by session_id order by 2 desc",(W0,)):
    print(n,s,mn,mx)
print("--- writers of social agenda rows")
for w,n in c.execute("select writer,count(*) from ledger where source='social' and ts>=? and json_extract(json,'$.event') like 'agenda%' group by writer",(W0,)): print(n,w)
cr=collections.Counter(); refs=collections.defaultdict(set)
for (j,) in c.execute("select json from ledger where source='social' and ts>=? and json_extract(json,'$.event')='agenda.created'",(W0,)):
    d=json.loads(j); cr[d.get("origin")]+=1; refs[d.get("origin")].add(d.get("agenda_ref"))
for k,v in cr.most_common(): print(v,len(refs[k]),k)
