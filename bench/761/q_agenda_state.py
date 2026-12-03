# 761: the agenda's current items with a camera/door worth (state rows holding '"door"'), read-only.
import sqlite3, json
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("box now", c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0])
Q = "select key, updated_at, length(json) from state where json like '%\"door\"%'"
print(Q)
for k, u, n in c.execute(Q).fetchall():
    print(k, u, n)
    d = json.loads(c.execute("select json from state where key=?", (k,)).fetchone()[0])
    items = d.get("items") if isinstance(d, dict) else None
    if isinstance(items, list):
        for it in items:
            w = it.get("worth") if isinstance(it, dict) else None
            if isinstance(w, dict) and w.get("camera"):
                print("  ", it.get("origin"), it.get("created_at") or it.get("at"), "door=", w.get("door"), w.get("door_weight"), "|", str(it.get("want") or it.get("note") or it.get("topic"))[:160])
    else:
        s = json.dumps(d); i = s.find('"door"'); print("  ctx:", s[max(0, i-400):i+200])
