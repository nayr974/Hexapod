# 565: every social.act and social.outcome row in the window, compacted. Read-only.
import sqlite3, json, datetime
con = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("now", datetime.datetime.now(datetime.timezone.utc).isoformat())
A, B = "2026-11-17T08:00:00Z", "2026-11-20T00:40:00Z"
for ev in ("social.act", "social.outcome", "social.submit", "agenda.raised", "agenda.taken_up", "social.own_line.taken_up"):
    for i, ts, js in con.execute("""select id, ts, json from ledger where source='social'
            and json_extract(json,'$.event')=? and ts>=? and ts<? order by id""", (ev, A, B)):
        d = json.loads(js)
        c = d.get("cause")
        if isinstance(c, dict):
            c = {k: (v if not isinstance(v, (dict, list)) else "<%s>" % type(v).__name__) for k, v in c.items()}
            if "words" in c and isinstance(c["words"], str): c["words"] = c["words"][:60]
        out = {k: d.get(k) for k in d if k not in ("cause", "event", "ts")}
        for k in ("want",):
            if isinstance(out.get(k), str): out[k] = out[k][:60]
        print(ev, i, ts, json.dumps(out, default=str)[:400], "CAUSE", json.dumps(c, default=str)[:400])
