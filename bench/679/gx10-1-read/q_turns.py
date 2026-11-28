import sqlite3, json
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
T0 = '2026-11-28T18:29:00Z'
for (i, ts, j) in c.execute("select id, ts, json from ledger where source='model_gateway' and ts >= ? order by id", (T0,)):
    d = json.loads(j)
    if isinstance(d, str): d = json.loads(d)
    if d.get('method') == 'stream_turn':
        print(json.dumps({"_ev": "mg", "_id": i, **d}))
for r in c.execute("select id, ts, run_id, text, speech_outcome, spoken_ms, source from turns where ts >= ? and role='assistant' order by id", (T0,)):
    print(json.dumps({"_ev": "turn", "id": r[0], "ts": r[1], "run_id": r[2], "text": r[3], "outcome": r[4], "spoken_ms": r[5], "source": r[6]}))
