import sqlite3, json, sys
c = sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro', uri=True)
T0 = '2026-12-06T02:00'
out = {}
out['marks'] = [dict(id=i, ts=ts, **{k: j.get(k) for k in ('run_id','session_id','socket_id','client_msg_id','reason','clip_path','turn_started_utc','second_pass_clip_s','transcript_words','first_text','second_text','speaker','stt_source','driven')}) for i, ts, j in ((i, ts, json.loads(js)) for i, ts, js in c.execute("select id,ts,json from ledger where source='gateway' and json_extract(json,'$.event')='turn_marks' and ts>=?", (T0,)))]
out['admitted'] = [json.loads(js) | {'_id': i, '_ts': ts} for i, ts, js in c.execute("select id,ts,json from ledger where json_extract(json,'$.event')='turn_admitted' and ts>=?", (T0,))]
cols = [d[1] for d in c.execute("pragma table_info(turns)")]
out['turns'] = [dict(zip(cols, r)) for r in c.execute("select * from turns where ts>=?", (T0,))]
cols = [d[1] for d in c.execute("pragma table_info(speaker_bindings)")]
out['bindings'] = [dict(zip(cols, r)) for r in c.execute("select * from speaker_bindings where ts>=?", (T0,))]
json.dump(out, sys.stdout)
