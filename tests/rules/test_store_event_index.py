"""Task 112 B.6: the ledger's event predicate, and THE PLAN, not the result.

gx10-1 measured why this exists (task 112 section 8g): the `gateway` source holds
416,077 `body.pose` rows against 10,237 `turn_marks`, so 94 percent of every
capped scan was rows no series uses, and the same cap returned 2 rows or 65
depending on what the robot had been doing.

**THESE TESTS ASSERT `EXPLAIN QUERY PLAN`.** A test on the RESULT passes whether
or not the index is used, so it cannot see the one way this breaks in practice:
SQLite matches an indexed expression against the query's, and rewriting the
predicate as `json ->> '$.event'` is a different expression that loses the index
silently and keeps answering.
"""

from __future__ import annotations

import sqlite3

from brain.store import Store
from brain.store.store import _EXPR_COLUMNS

SQL = ("SELECT id, ts, json FROM ledger WHERE source = ? "
       "AND {expr} = ? ORDER BY id DESC LIMIT 8001")
INDEX = "ledger_source_event_id"


def _store(tmp_path):
    with Store.open(tmp_path / "s.db") as st:
        for i in range(60):
            st.append("ledger", {"source": "gateway", "json": {
                "event": "turn_marks" if i % 6 == 0 else "body.pose"}}, writer="t")
    return sqlite3.connect(tmp_path / "s.db")


def _plan(db, sql):
    return " | ".join(r[-1] for r in db.execute("EXPLAIN QUERY PLAN " + sql,
                                                ("gateway", "turn_marks")))


def test_a_fresh_store_carries_the_event_index(tmp_path):
    db = _store(tmp_path)
    names = {r[0] for r in db.execute(
        "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='ledger'")}
    assert INDEX in names, "schema.sql carries it, so a fresh store needs no migration"


def test_the_writers_spelling_uses_the_index_AND_needs_no_sort(tmp_path):
    """The index serves the filter AND the order, so there is no temp B-tree.

    NOT a covering index: the series selects `json`, so the payload comes off the
    row. `(source, <expr>, id DESC)`'s third member is what removes the SORT,
    which is where the 52.2 -> 10.1 ms comes from on live-shaped data.
    """
    db = _store(tmp_path)
    plan = _plan(db, SQL.format(expr=_EXPR_COLUMNS[("ledger", "event")]))
    assert INDEX in plan, plan
    assert "TEMP B-TREE" not in plan, f"the index orders it: {plan}"


def test_the_arrow_spelling_SILENTLY_loses_the_index(tmp_path):
    """**THE TRAP, ASSERTED.** `json ->> '$.event'` answers identically and is a
    different expression, so it falls back to a source-only read that filters
    the event row by row (a sort of the source before 797; since 0030 a walk
    of `ledger_source_id`). A reader who tidies the predicate into an operator
    breaks the whole of B.6 and nothing else would say so."""
    db = _store(tmp_path)
    plan = _plan(db, SQL.format(expr="json ->> '$.event'"))
    assert INDEX not in plan and "<expr>" not in plan, (
        "if this ever stops being true SQLite has learned to match the operator "
        f"form and the warning in migration 0016 can be relaxed: {plan}"
    )


def test_whitespace_and_qualification_do_NOT_matter(tmp_path):
    """Measured, so the constant does not have to be byte-exact at every call
    site -- only the FUNCTION form matters, not how it is spaced."""
    db = _store(tmp_path)
    for expr in ("json_extract(json,'$.event')",
                 "json_extract(ledger.json, '$.event')"):
        assert INDEX in _plan(db, SQL.format(expr=expr)), expr


def test_the_predicate_reaches_sql_through_the_store(tmp_path):
    """And the result, which is the cheap half: the store's `event` key filters
    in SQL, so a caller's `limit` counts MATCHING rows."""
    with Store.open(tmp_path / "s2.db") as st:
        for i in range(60):
            st.append("ledger", {"source": "gateway", "json": {
                "event": "turn_marks" if i % 6 == 0 else "body.pose"}}, writer="t")
        got = st.query("ledger", where={"source": "gateway", "event": "turn_marks"},
                       order="id desc", limit=5)
        assert len(got) == 5
        assert {r["json"]["event"] for r in got} == {"turn_marks"}
