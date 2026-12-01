import sqlite3,json
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
n=0
for k,u,js in c.execute("select key,updated_at,json from state where key like 'curiosity.%'"):
    try: d=json.loads(js)
    except Exception: continue
    if not isinstance(d,dict): continue
    q=str(d.get("question") or "")
    if d.get("ask_kind")=="a passing moment" or d.get("origin")=="activity" or "stand" in q.lower():
        n+=1
        print(k,u,d.get("origin"),d.get("kind"),d.get("ask_kind"),d.get("ask_moment_ts"),d.get("status"),"|",q[:200], "| keys:",sorted(d.keys())[:40] if n<3 else "")
print(n)
