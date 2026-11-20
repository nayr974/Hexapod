# 565 (d): pages whose asks carry route "asked"; for each such curiosity key, its row's status and
# how it closed; plus any social.act / social.l4 / agenda row that names the key in the window. Read-only.
import sqlite3, json, datetime
con = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("now", datetime.datetime.now(datetime.timezone.utc).isoformat())
asked = []
for key, upd, js in con.execute("select key, updated_at, json from state where key like 'mind.page.%' or key like 'page.%' or key like 'mind.pages.%'"):
    try: d = json.loads(js)
    except Exception: continue
    asks = d.get("asks") or {}
    lv = d.get("levels") or {}
    lasks = lv.get("asks") if isinstance(lv, dict) else None
    srcs = [("asks", asks)] + ([("levels.asks", lasks)] if lasks else [])
    for where, a in srcs:
        if isinstance(a, dict):
            for lid, v in a.items():
                if isinstance(v, dict) and v.get("route") == "asked":
                    asked.append((key, where, lid, v))
print("asked entries", len(asked), "pages", len({a[0] for a in asked}))
for key, where, lid, v in asked:
    ck = str(v.get("key") or "")
    row = con.execute("select updated_at, json from state where key=?", (ck,)).fetchone()
    r = json.loads(row[1]) if row else {}
    print(key, where, lid, "n", v.get("n"), "at", v.get("at"), "closed", v.get("closed"), "answered", v.get("answered"),
          "| cur", ck, "status", r.get("status"), "via", r.get("resolve_via"), "src", str(r.get("resolved_source") or r.get("source") or "")[:40],
          "upd", row[0] if row else None, "| q", str(v.get("question") or "")[:90])
