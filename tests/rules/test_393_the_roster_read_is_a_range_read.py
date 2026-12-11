"""BRIEF 393 (3): the brain's main thread at 38% with the room empty.

MEASURED, gx10-1, 2026-11-07 18:2xZ, read-only (no profiler can attach there:
`kernel.yama.ptrace_scope` is 1, `perf_event_paranoid` 4, no py-spy, no
sudo). The brain's main thread: 44-46% CPU in `/proc/<pid>/task/<tid>/stat`
over 10 s, 48 context switches a second (not a poll loop: work), and 1,131 MB
read through 276,236 `read(2)`s of 4 KiB -- SQLite pages -- in those 10 s.
`RenderedViews.render_all`, timed on the live file through
`Store.open_read_only`: 197 ms of CPU and 54 MB per render, 189 ms of it in
`scan_entities`' object read. `on_write` renders on every `state` write (0.5 s
debounce) and `state.body_pose` is written about five times a second:
`ROOM.md` was rewritten 19 times in 10 s. About 375 ms of every second.

THE CAUSE IS A MISSING INDEX. `entities` holds 218,208 rows (216,899 objects)
against the 246 `ENTITY_SCAN`'s comment was sized on, and `kind = ? ORDER BY
last_seen DESC LIMIT 64` with only `entities_kind` sorts every object row to
keep 64 (`USE TEMP B-TREE FOR ORDER BY`, 215 ms on a copy of the table).
Migration 0022 adds `entities (kind, last_seen)`: 0.12 ms.

The arm reads the PLAN of the SQL the real readers send, captured off the
store's own connection, so it fails on the pre-fix schema whatever the box's
speed and passes on the new one at any table size.
"""

from __future__ import annotations

import pathlib

from brain.context.assembly import scan_entities
from brain.context.views import RenderedViews
from brain.store import Store


def _seed(store: Store, objects: int = 300, persons: int = 20) -> None:
    for i in range(objects):
        store.set("entities", f"obj:{i}", {
            "kind": "object", "label": f"thing{i % 7}",
            "last_seen": f"2026-11-07T18:{i % 60:02d}:{i % 59:02d}.000Z",
        }, writer="perception.room")
    for i in range(persons):
        store.set("entities", f"anon:{i}", {
            "kind": "person", "label": None,
            "last_seen": f"2026-11-07T17:{i % 60:02d}:00.000Z",
        }, writer="perception.room")


def _entity_reads(store: Store, read) -> list[str]:
    """Every SELECT on `entities` the call sends, with its values expanded."""
    seen: list[str] = []
    #: BRIEF 491: reads run on the store's read connections. A sequential
    #: reader on one thread is handed the same idle one each time, so warming
    #: it here and tracing it (beside the writer) sees every read the call sends.
    with store.reading() as reader:
        pass
    conns = (store._conn, reader)

    def trace(sql: str) -> None:
        if sql.lstrip().upper().startswith("SELECT") and '"entities"' in sql:
            seen.append(sql)

    for conn in conns:
        conn.set_trace_callback(trace)
    try:
        read()
    finally:
        for conn in conns:
            conn.set_trace_callback(None)
    return seen


def _plans(store: Store, sqls: list[str]) -> list[list[str]]:
    return [[row[3] for row in store._conn.execute("EXPLAIN QUERY PLAN " + sql)]
            for sql in sqls]


def test_THE_ROSTER_READ_IS_A_RANGE_READ_AND_NOT_A_SORT(tmp_path: pathlib.Path):
    with Store.open(tmp_path / "s.db") as store:
        _seed(store)
        reads = _entity_reads(store, lambda: scan_entities(store))
        assert len(reads) == 2, reads           # the person read and the object read
        for sql, plan in zip(reads, _plans(store, reads), strict=True):
            assert not any("TEMP B-TREE" in step for step in plan), (sql, plan)
            #: BRIEF 941 (a): the person read SEARCHes the standing index.
            want = "entities_person_standing" if "'person'" in sql else "entities_kind_last_seen"
            assert any(want in step for step in plan), (sql, plan)
        # An index changes the plan and not the answer: the 64 newest objects,
        # newest first, and a person with no `last_seen` last (SQLite sorts NULL
        # lowest under either plan).
        store.set("entities", "anon:never", {"kind": "person", "last_seen": None},
                  writer="perception.room")
        rows = scan_entities(store)
        objects = [r for r in rows if r["kind"] == "object"]
        persons = [r for r in rows if r["kind"] == "person"]
        assert len(persons) == 12 and len(objects) == 64
        want = sorted(store.query("entities", where={"kind": "object"}),
                      key=lambda r: r["last_seen"], reverse=True)[:64]
        assert [r["last_seen"] for r in objects] == [r["last_seen"] for r in want]
        assert all(p["last_seen"] is not None for p in persons)


def test_THE_VIEWS_RENDER_ON_A_STATE_WRITE_SORTS_NO_ENTITY_TABLE(tmp_path: pathlib.Path):
    """The path that cost the 38%: a `state` write fires `on_write`, which
    renders ROOM.md through the same scan. No read of `entities` in a render
    may sort the table."""
    with Store.open(tmp_path / "s.db") as store:
        _seed(store)
        views = RenderedViews.for_store(store, tmp_path / "views", debounce_s=0.0)
        views.register()
        reads = _entity_reads(store, lambda: store.set(
            "state", "body_pose", {"json": {"yaw_deg": 1.0}}, writer="brain.body"))
        assert reads, "the state write rendered no view, so this arm read nothing"
        for sql, plan in zip(reads, _plans(store, reads), strict=True):
            assert not any("TEMP B-TREE" in step for step in plan), (sql, plan)
