"""BRIEF 740's bench, step 1 (read-only on gx10-1, stdin to `ssh ... python3 -`).

For each of 737's 36 sampled reflective outputs (argv: ids), the row itself and
what its pass was shown: the `memory` ledger rows before it (the newest 400,
`residents.SUBSTRATE_LIMIT`, bounded below by the min id at five days before
it), his turns on the live session up to its instant (the newest 60,
`residents.TURN_SCAN`) and the robot's reply on each of their runs. Opens the
store by the read-only URI. Prints JSON to stdout.
"""
import json
import sqlite3
import sys

URI = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"


def main(ids):
    c = sqlite3.connect(URI, uri=True)
    c.row_factory = sqlite3.Row
    now = c.execute("select strftime('%Y-%m-%dT%H:%M:%fZ','now')").fetchone()[0]
    out = {}
    for ident in ids:
        row = c.execute("select id, ts, source, json from ledger where id = ?",
                        (int(ident),)).fetchone()
        if row is None:
            out[ident] = None
            continue
        lo = c.execute("select min(id) from ledger where ts >= strftime("
                       "'%Y-%m-%dT%H:%M:%fZ', ?, '-5 days')", (row["ts"],)).fetchone()[0]
        memory = [dict(r) for r in c.execute(
            "select id, ts, source, json from ledger where source = 'memory' and id < ? "
            "and id >= ? order by id desc limit 400", (row["id"], lo or 0))]
        turns = [dict(r) for r in c.execute(
            "select id, ts, session_id, role, source, text, run_id, superseded_by from turns "
            "where session_id = 'reachy' and role = 'user' and ts <= ? order by id desc "
            "limit 60", (row["ts"],))]
        runs = sorted({t["run_id"] for t in turns if t["run_id"]})
        replies = [dict(r) for r in c.execute(
            "select id, ts, session_id, role, source, text, run_id from turns where role = "
            f"'assistant' and run_id in ({','.join('?' * len(runs))})", runs)] if runs else []
        out[ident] = {"row": dict(row), "memory": memory, "turns": turns, "replies": replies}
    print(json.dumps({"read_at": now, "rows": out}))


main(sys.argv[1:])
