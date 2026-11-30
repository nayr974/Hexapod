"""715 commit 2 reads (READ-ONLY, gx10-1): the live agenda's items, the
inner voice's notes on Jon Funk / meet yourself, the connect->want pairs,
and a projection of turns for the offline grounding census."""
import sqlite3, json, sys
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
c.row_factory = sqlite3.Row
out = {}
r = c.execute("select ts, updated_at, json from state where key='mind.agenda'").fetchone()
out["agenda_read_at"] = c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0]
out["agenda"] = json.loads(r["json"]).get("items") if r else []
notes = []
for q in ("funk", '"meet yourself"', "meet AND yourself AND robot"):
    for t in c.execute("select t.id,t.ts,t.session_id,t.role,t.source,t.text from turns_fts f join turns t on t.id=f.rowid where turns_fts match ? and t.session_id='reachy-iv' order by t.id", (q,)):
        notes.append({"table": "turns", **dict(t)})
for q in ("funk", '"meet yourself"'):
    for t in c.execute("select l.id,l.ts,l.source,l.json from ledger_fts f join ledger l on l.id=f.rowid where ledger_fts match ? order by l.id", (q,)):
        notes.append({"table": "ledger", **dict(t)})
for t in c.execute("select key,updated_at,json from state where (json like '%Funk%' or json like '%eet yourself%') and key not in ('mind.agenda')"):
    notes.append({"table": "state", **dict(t)})
out["notes"] = notes
pairs = []
for t in c.execute("select id,ts,json from ledger where source='appraiser' and json_extract(json,'$.event')='subconscious.thought' and json_extract(json,'$.kind')='connect' order by id"):
    j = json.loads(t["json"])
    about = ((j.get("effect") or {}).get("attention") or {}).get("about") or ""
    meets = j.get("meets") or ""
    want = None
    if about.startswith("curiosity."):
        s = c.execute("select json from state where key=?", (about,)).fetchone()
        if s:
            want = json.loads(s["json"]).get("question")
    pairs.append({"id": t["id"], "ts": t["ts"], "thought": j.get("thought"), "meets": meets,
                  "about": about, "want": want, "cites": j.get("cites")})
out["pairs"] = pairs
json.dump(out, sys.stdout)
