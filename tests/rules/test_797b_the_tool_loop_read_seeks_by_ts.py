"""BRIEF 797b: a read 797's new index made slow.

`HistorySource._tool_loop_row` asks for `source = 'gateway' AND ts >= ?`
ordered by id. Once 797 added `ledger(source, id)` and ran ANALYZE, the
planner walked that index from the gateway's oldest row and filtered `ts` row
by row: 1.8 s warm on the live store, 13 s on the event loop in his reply at
02:12Z 12-05. Ordered by `ts`, the read seeks `ledger_source_ts`.

The statistics are the live store's own `sqlite_stat1` rows for the three
source-led indexes, read 02:14Z 12-05, so the planner here chooses as it does
there.
"""

from __future__ import annotations

from brain.context.history import HistorySource
from brain.store import Store

from tests.rules.live_state import no_live_state_dir  # noqa: F401

WRITER = "test-797b"
#: gx10-1's sqlite_stat1 for ledger, 02:14Z 12-05.
LIVE_STAT1 = (
    ("ledger", "ledger_source_id", "8700755 334645 1"),
    ("ledger", "ledger_source_event_id", "8700755 334645 27622 1"),
    ("ledger", "ledger_source_ts", "8700755 334645 1"),
)


def _seed(store: Store) -> None:
    for i in range(80):
        store.append("ledger", {"source": "gateway", "json": {
            "event": "body.pose" if i % 4 else "tool_loop", "n": i}}, writer=WRITER)
    conn = store._conn
    conn.execute("ANALYZE")
    conn.execute("DELETE FROM sqlite_stat1 WHERE tbl = 'ledger'")
    conn.executemany("INSERT INTO sqlite_stat1 (tbl, idx, stat) VALUES (?, ?, ?)", LIVE_STAT1)
    conn.execute("ANALYZE sqlite_schema")  # reload the statistics just written
    conn.commit()


def _ledger_reads(store: Store, read) -> list[str]:
    seen: list[str] = []
    with store.reading() as reader:
        pass
    conns = (store._conn, reader)

    def trace(sql: str) -> None:
        if sql.lstrip().upper().startswith("SELECT") and '"ledger"' in sql:
            seen.append(sql)

    for conn in conns:
        conn.set_trace_callback(trace)
    try:
        read()
    finally:
        for conn in conns:
            conn.set_trace_callback(None)
    return seen


def test_the_tool_loop_read_seeks_the_ts_index(tmp_path):
    """RED before 797b: `SEARCH ledger USING INDEX ledger_source_id (source=?)`."""
    with Store.open(tmp_path / "s.db") as store:
        _seed(store)
        source = HistorySource(store)
        rows = store.query("ledger", where={"source": "gateway"}, order="id desc", limit=1)
        stamp = str(rows[0]["ts"])
        reads = _ledger_reads(store, lambda: source._tool_loop_row("run-797b", stamp))
        assert len(reads) == 1, reads
        plan = " | ".join(r[3] for r in store._conn.execute("EXPLAIN QUERY PLAN " + reads[0]))
        assert "ledger_source_ts (source=? AND ts>?)" in plan, plan
        assert "TEMP B-TREE" not in plan, plan
