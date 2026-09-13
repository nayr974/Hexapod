"""`StoreIdleProbe.idle()` has answered "a run is in flight" for ever.

Read-only, against the live store (`mode=ro`). `runs` is append-only -- one row
per state transition -- so `where={"state": ["PENDING","STREAMING"]},
order="id desc", limit=1` returns the newest PENDING/STREAMING row ever
written, not a live run. Task 36 Part B's `SpeechProbe` reads the newest row
PER run_id instead; this script is why.

    uv run --no-sync python bench/36/gx10-1/partB/idle_probe_append_only.py
"""

from __future__ import annotations

import sqlite3

from perception.ingest_head import StoreIdleProbe

DB = "/home/ryan/.local/share/hexapod/hexapod.db"


def query(table, where=None, order=None, limit=None):
    """The three shapes `StoreIdleProbe` asks for, in SQL, read-only."""
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    clauses, params = [], []
    for name, want in (where or {}).items():
        if isinstance(want, list):
            clauses.append(f"{name} IN ({','.join('?' * len(want))})")
            params += want
        else:
            clauses.append(f"{name} = ?")
            params.append(want)
    sql = f"select * from {table}"
    if clauses:
        sql += " where " + " and ".join(clauses)
    if order:
        sql += f" order by {order}"
    if limit:
        sql += f" limit {int(limit)}"
    print(f"    {sql}   {params}")
    rows = [dict(r) for r in conn.execute(sql, params)]
    conn.close()
    return rows


if __name__ == "__main__":
    print("StoreIdleProbe.idle(), against the live store, read-only:")
    idle, why = StoreIdleProbe(query).idle()
    print(f"\n  idle={idle}  why={why!r}")
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    sql = ("select run_id, state, ts from runs where state in ('PENDING','STREAMING') "
           "order by id desc limit 1")
    run_id, state, ts = conn.execute(sql).fetchone()
    print(f"\n  the row it found: {run_id} {state} {ts}")
    sql2 = "select state, ts from runs where run_id = ? order by id desc limit 1"
    fstate, fts = conn.execute(sql2, (run_id,)).fetchone()
    print(f"  that run's NEWEST row: {fstate} {fts}  <- it finished")
    n, = conn.execute("select count(*) from runs").fetchone()
    d, = conn.execute("select count(distinct run_id) from runs").fetchone()
    leaked, = conn.execute(
        "select count(*) from (select run_id, max(id) mid from runs group by run_id) m "
        "join runs r on r.id = m.mid where r.state in ('PENDING','STREAMING')").fetchone()
    print(f"\n  runs rows: {n}   distinct run_id: {d}   "
          f"runs whose NEWEST row is non-terminal: {leaked}")
    conn.close()
