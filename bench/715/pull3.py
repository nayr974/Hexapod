"""715 (4): the live agenda's items with their record's own words (by
`store_key`) and whether each was ever submitted to be said (`social.submit`
rows naming its id). READ-ONLY on gx10-1."""
import json
import sqlite3
import sys

c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
r = c.execute("select json from state where key='mind.agenda'").fetchone()
items = json.loads(r[0]).get("items") or []
read_at = c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0]
submitted = {}
for (j,) in c.execute("select json from ledger where source='social' and "
                      "json_extract(json,'$.event')='social.submit'"):
    aid = json.loads(j).get("agenda_id")
    if aid:
        submitted[aid] = submitted.get(aid, 0) + 1
out = []
for it in items:
    words = ""
    key = it.get("store_key") or ""
    if key:
        s = c.execute("select json from state where key=?", (key,)).fetchone()
        if s:
            body = json.loads(s[0])
            words = str(body.get("question") or body.get("fact") or body.get("title") or "")
    out.append({"id": it.get("id"), "origin": it.get("origin"), "store_key": key,
                "subject": it.get("subject"), "words": words,
                "submitted": submitted.get(it.get("id"), 0)})
json.dump({"read_at": read_at, "items": out}, sys.stdout)
