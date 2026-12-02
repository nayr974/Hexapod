"""BRIEF 741's bench, step 1 (read-only on gx10-1, stdin to `ssh ... python3 -`).

Mode `lines`: every line the robot started itself on the live session in the
last seven days (the turn before it on the same run is `source='social'`),
with its outcome. Mode `runs RUN,RUN,...`: for each run, its `turn_request`
row (sampling, the tail as sent) and the system text sent just before it
(`prompt_text`, the row before the request), and his next turn within 120 s.
Opens the store by the read-only URI. Prints JSON to stdout.
"""
import json
import sqlite3
import sys

URI = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"


def main(argv):
    c = sqlite3.connect(URI, uri=True)
    c.row_factory = sqlite3.Row
    now = c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0]
    since = c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now','-7 days')").fetchone()[0]
    if argv[0] == "lines":
        rows = c.execute(
            "select a.id, a.ts, a.run_id, a.text, a.speech_outcome from turns a "
            "join turns u on u.run_id = a.run_id and u.role='user' and u.source='social' "
            "where a.session_id='reachy' and a.role='assistant' and a.ts >= ? "
            "and u.session_id='reachy' order by a.id", (since,)).fetchall()
        print(json.dumps({"read_at": now, "since": since, "lines": [dict(r) for r in rows]}))
        return
    runs = argv[1].split(",")
    lo = c.execute("select min(id) from ledger where ts >= ?", (since,)).fetchone()[0]
    out = {}
    for run in runs:
        req = c.execute("select id, json from ledger where id >= ? and source='gateway' "
                        "and json like ? and json like '%\"turn_request\"%' order by id limit 1",
                        (lo, f'%"run_id": "{run}"%')).fetchone()
        if req is None:
            out[run] = None
            continue
        sysrow = c.execute("select id, json from ledger where id < ? and id > ? - 5000 and "
                           "source='gateway' and json like '%\"prompt_text\"%' order by id desc "
                           "limit 1", (req["id"], req["id"])).fetchone()
        line = c.execute("select id, ts from turns where run_id=? and role='assistant' "
                         "and session_id='reachy'", (run,)).fetchone()
        nxt = c.execute("select id, ts, source, text from turns where session_id='reachy' "
                        "and role='user' and source in ('voice','web') and id > ? and "
                        "julianday(ts) - julianday(?) < 120.0/86400 order by id limit 1",
                        (line["id"], line["ts"])).fetchone() if line else None
        out[run] = {"request_id": req["id"], "request": json.loads(req["json"]),
                    "system_id": sysrow["id"] if sysrow else None,
                    "system": json.loads(sysrow["json"])["text"] if sysrow else None,
                    "his_next": dict(nxt) if nxt else None}
    print(json.dumps({"read_at": now, "runs": out}))


main(sys.argv[1:])
