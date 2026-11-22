import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro",uri=True)
out={}
for k,ts,j in c.execute("select key,updated_at,json from state where key like 'mind.page.%'"):
    p=json.loads(j)
    if not isinstance(p,dict): continue
    out[k[len('mind.page.'):]]={"name":p.get("name"),"updated":ts,"forgotten":bool(p.get("forgotten")),"merged_into":p.get("merged_into"),
      "proposals":[{"to":x.get("to"),"at":x.get("at"),"n":x.get("n")} for x in (p.get("proposals") or []) if isinstance(x,dict)],
      "links":[{"to":x.get("to"),"source":x.get("source"),"at":x.get("at")} for x in (p.get("links") or []) if isinstance(x,dict)],
      "refused":p.get("refused_links") or []}
r=c.execute("select max(id),max(ts) from ledger").fetchone()
print(json.dumps({"pages":out,"ledger_max":r}))
