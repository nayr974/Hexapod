# 565: every social.l4 words row in the window, with origin, admitted, reason, run_id. Read-only.
import sqlite3, json, datetime
con = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("now", datetime.datetime.now(datetime.timezone.utc).isoformat())
for i, ts, js in con.execute("""select id, ts, json from ledger where source='social' and json_extract(json,'$.event')='social.l4'
        and json_extract(json,'$.job')='words' and ts >= '2026-11-17T08:00:00Z' and ts < '2026-11-20T00:40:00Z' order by id"""):
    d = json.loads(js)
    print(i, ts, d.get("origin"), "admitted", d.get("admitted"), "reason", repr(d.get("reason")), "rung", d.get("rung"), "pressure", d.get("pressure"), "strength", d.get("strength"), d.get("run_id"))
