# 565: shape peek, gateway body.sfx / body.emotion / body.gesture rows; counts by writer and by a few fields. Read-only.
import sqlite3, json, collections
con = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
A, B = "2026-11-17T08:00:00Z", "2026-11-20T00:40:00Z"
for ev in ("body.sfx", "body.emotion", "body.gesture", "body.speaker", "body.gaze_hold"):
    c = collections.Counter(); n = 0
    for i, ts, w, js in con.execute("""select id, ts, writer, json from ledger where source='gateway'
            and json_extract(json,'$.event')=? and ts>=? and ts<? order by id""", (ev, A, B)):
        d = json.loads(js); n += 1
        if n <= 2: print(ev, i, ts, w, js[:500])
        c[(w, str(d.get("name") or d.get("sound") or d.get("tag") or d.get("emotion"))[:30], str(d.get("why") or d.get("cause") or d.get("reason") or d.get("origin"))[:30])] += 1
    for k, v in c.most_common(25): print("  ", ev, k, v)
