"""BRIEF 925: the yardstick's frozen sample and his labels, read ONCE on gx10-1
by the PARENT (a gx10-2 builder may not read the store's perception rows).

  ssh ryan@192.168.88.1 'python3 -I -' < bench/925/read_labels925.py > LABELS.json

Store opened `mode=ro`; the two reads are tools/bakeoff.py's SAMPLE_SQL and
LABELS_SQL verbatim (newest label row per clip). Prints one JSON object: per
clip of the sample, in its order, his three closed answers (or skip) and the
sample's middle frame's file name (so the arms' frame choice can be checked).
Nothing else: no who, no names, no frames.
"""
import json
import pathlib
import sqlite3

DB = "file:" + str(pathlib.Path.home() / ".local/share/hexapod/hexapod.db") + "?mode=ro"
SAMPLE_SQL = "select json from state where key = 'yardstick.sample'"
LABELS_SQL = ("select id, ts, json from ledger where source = 'console' "
              "and json_extract(json, '$.event') = 'yardstick.label' order by id")

conn = sqlite3.connect(DB, uri=True)
sample = json.loads(conn.execute(SAMPLE_SQL).fetchone()[0])
latest = {}
for rid, ts, raw in conn.execute(LABELS_SQL):
    body = json.loads(raw)
    if isinstance(body, dict) and isinstance(body.get("clip"), str):
        latest[body["clip"]] = body
out = {"frozen_at": sample.get("frozen_at"), "version": sample.get("version"), "clips": []}
for cid in sample.get("clip_ids") or ():
    held = (sample.get("clips") or {}).get(cid) or {}
    files = [pathlib.PurePath(str(f)).name for f in held.get("files") or ()]
    lab = latest.get(cid) or {}
    out["clips"].append({"clip": cid, "kind": held.get("kind"),
                         "mid": files[len(files) // 2] if files else None,
                         "skip": bool(lab.get("skip")) if lab else None,
                         "people": lab.get("people"), "doing": lab.get("doing"),
                         "interruptible": lab.get("interruptible")})
print(json.dumps(out))
