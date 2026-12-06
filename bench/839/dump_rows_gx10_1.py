"""Brief 839: the rows 787 and 802 read, read again (run ON gx10-1 from stdin).

  ssh ryan@192.168.88.1 python3 -I - < bench/839/dump_rows_gx10_1.py > <scratch>/data/store_rows.json

Stdlib only. The store is opened `mode=ro` (benchguard's DB_URI). Three reads,
nothing else: the frozen sample (`state` key `yardstick.sample`), his label
rows (`ledger`, source console, event `yardstick.label`; a clip's NEWEST row
is its label, as `tools/bakeoff.read_labels`), and S2's `yardstick.gesture`
rows (802: session g-20261205T222055Z; S1 is excluded). The SQL is
`tools/bakeoff.py`'s SAMPLE_SQL and LABELS_SQL verbatim.
"""
import json
import sqlite3
import sys

DB_URI = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
SAMPLE_SQL = "select json from state where key = 'yardstick.sample'"
LABELS_SQL = ("select id, ts, json from ledger where source = 'console' "
              "and json_extract(json, '$.event') = 'yardstick.label' order by id")
GESTURE_SQL = ("select id, ts, json from ledger where source = 'console' "
               "and json_extract(json, '$.event') = 'yardstick.gesture' "
               "and json_extract(json, '$.session') = 'g-20261205T222055Z' order by id")

conn = sqlite3.connect(DB_URI, uri=True)
row = conn.execute(SAMPLE_SQL).fetchone()
sample = json.loads(row[0]) if row else None
labels = {}
for rid, ts, raw in conn.execute(LABELS_SQL):
    body = json.loads(raw)
    if isinstance(body, dict) and isinstance(body.get("clip"), str):
        labels[body["clip"]] = {**body, "row": int(rid), "ts": ts}
gestures = []
for rid, ts, raw in conn.execute(GESTURE_SQL):
    body = json.loads(raw)
    gestures.append({**body, "id": int(rid), "ts": ts})
json.dump({"sample": sample, "labels": labels, "gestures": gestures,
           "queries": [SAMPLE_SQL, LABELS_SQL, GESTURE_SQL]}, sys.stdout)
