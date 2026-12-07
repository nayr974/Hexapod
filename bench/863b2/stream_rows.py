"""Run ON gx10-1 via `ssh ryan@192.168.88.1 python3 - < stream_rows.py`: the
rows 863b2's proof needs, READ-ONLY (mode=ro), as JSON lines on stdout. Only
the robot's web reads, SUBJECT page rows (member words dropped), the goals
row and the mulls' run links: no person page, no face, no perception row."""
import json
import sqlite3

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
con = sqlite3.connect(DB, uri=True)
first = con.execute("SELECT min(ts) FROM ledger WHERE source='becoming' AND "
                    "json_extract(json,'$.event')='page.filed'").fetchone()[0]
print(json.dumps({"t": "since", "ts": first}))
for row in con.execute("SELECT id, ts, writer, run_id, name, arguments, result FROM tool_calls "
                       "WHERE name IN ('web_search','web_fetch') AND ts >= ? ORDER BY id",
                       (first,)):
    print(json.dumps({"t": "tool_calls", "row": dict(zip(
        ("id", "ts", "writer", "run_id", "name", "arguments", "result"), row,
        strict=True))}))
SUBJECT_IDS = set()
KEEP_M = ("ref", "kind", "via", "standing", "held", "at", "filed_at", "hosts")
for key, ts, upd, writer, raw in con.execute(
        "SELECT key, ts, updated_at, writer, json FROM state WHERE key LIKE 'mind.page.%'"):
    page = json.loads(raw)
    if page.get("kind") != "subject":
        continue
    SUBJECT_IDS.add(str(page.get("id")))
    page["members"] = [{k: m[k] for k in KEEP_M if k in m} for m in page.get("members") or ()]
    for drop in ("known", "missing", "unsure", "earlier", "open", "doing", "short", "stale",
                 "related", "unfiled"):
        page.pop(drop, None)
    print(json.dumps({"t": "state", "key": key, "ts": ts, "updated_at": upd, "writer": writer,
                      "json": page}))
#: RECALL (863b2): the interests row's subject entries only (id, topic, aliases,
#: kind, status, merge): what `page_names` reads. No person entry leaves.
for key, ts, upd, writer, raw in con.execute(
        "SELECT key, ts, updated_at, writer, json FROM state WHERE key='mind.interests'"):
    state = json.loads(raw)
    keep = ("id", "topic", "names", "kind", "status", "merged_into")
    state["interests"] = [{k: e[k] for k in keep if k in e} for e in state.get("interests") or ()
                      if isinstance(e, dict) and str(e.get("id")) in SUBJECT_IDS]
    print(json.dumps({"t": "state", "key": key, "ts": ts, "updated_at": upd, "writer": writer,
                      "json": {"interests": state["interests"]}}))
for key, ts, upd, writer, raw in con.execute(
        "SELECT key, ts, updated_at, writer, json FROM state WHERE key='mind.goals'"):
    print(json.dumps({"t": "state", "key": key, "ts": ts, "updated_at": upd, "writer": writer,
                      "json": json.loads(raw)}))
for rid, ts, raw in con.execute(
        "SELECT id, ts, json FROM ledger WHERE source='route' AND "
        "json_extract(json,'$.event')='mind.inner_life' AND ts >= datetime(?, '-1 day')",
        (first,)):
    p = json.loads(raw)
    print(json.dumps({"t": "mull", "id": rid, "ts": ts,
                      "json": {"event": p.get("event"), "run_id": p.get("run_id"),
                               "why": p.get("why")}}))
