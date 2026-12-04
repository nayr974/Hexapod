import sqlite3, json
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
rows = c.execute("""select ts, json from ledger where json_extract(json,'$.event')='turn_marks'
  and ts >= '2026-11-27' and json_extract(json,'$.clip_path') is not null order by ts""").fetchall()
out = []
for ts, j in rows:
    d = json.loads(j)
    rid = d.get("run_id")
    t = None
    if rid:
        t = c.execute("select text, session_id, source, ts from turns where run_id=? and role='user'",
                      (rid,)).fetchone()
    sp = d.get("speaker") if isinstance(d.get("speaker"), dict) else {}
    out.append(dict(ts=ts, clip=d.get("clip_path"), first=d.get("first_text"), second=d.get("second_text"),
                    stood=t[0] if t else None, sess=(t[1] if t else d.get("session_id")),
                    rule=d.get("second_pass_rule"), status=d.get("second_pass_status"),
                    secs=d.get("pcm_seconds"), differ=d.get("texts_differ"),
                    talk_s=sp.get("talk_s"), run_id=rid, turn_ts=t[3] if t else None))
print("JSON" + json.dumps(out))
