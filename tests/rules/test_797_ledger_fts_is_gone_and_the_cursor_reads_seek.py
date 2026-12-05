"""BRIEF 797: `ledger_fts` dropped, and the two cursor reads seek instead of sort.

MEASURED (docs/results/794-store-health.md, gx10-1 2026-12-04, read-only):
the file was 7.28 GB, of which `ledger_fts` -- an FTS5 index over EVERY
ledger row's whole json, fed by three triggers -- was 1.61 GB, and nothing in
production searched it (recall's ledger leg reads `ledger_recall_fts` since
496; the old index was only that leg's fallback for a store without the new
one, and the console's generic `/api/state/ledger_fts`). Ryan: "Drop the
index." Every append paid one FTS insert for it.

The same measurement's section 4: presence's perception-cursor read
(`mind_loop/presence.py:read_undelivered`, 222.9 ms, ~60 a minute) and the
scene's gateway-cursor read (`social/scene.py:SceneTask._rows_after`, 297.3
ms, >= 12 a minute) are `source = ? AND id > ? ORDER BY id LIMIT n`, which
the only source-led indexes could answer by SORTING every row of the source
(3.2 M and 4.6 M) to keep 50 or 100. `ledger(source, id)` makes each a range
seek; `turns(session_id, id)` does the same for the session's newest-lines
reads (`RunEngine._late_lines`).

Migration 0030 does all of it, then `ANALYZE`. These arms:
  * an append writes no `ledger_fts` row and no trigger feeding it remains,
    on a fresh store and on a store migrated from 0029's shape;
  * each hot read's PLAN, captured off the store's own connections as the
    real reader sends it, names its new index and sorts nothing;
  * the migration is idempotent: a second run of its SQL changes nothing.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from brain.mind_loop import presence
from brain.social.scene import SceneTask
from brain.store import Store
from brain.store import migrate as migrate_mod
from brain.turn.engine import RunEngine

MIGRATION = "0030_drop_ledger_fts_cursor_indexes.sql"
STORE_DIR = Path(migrate_mod.__file__).parent
WRITER = "test-797"


def _objects(conn: sqlite3.Connection) -> dict[str, tuple[str, str]]:
    """Every schema object, as `name -> (type, sql)`."""
    return {r[1]: (r[0], r[2] or "") for r in conn.execute(
        "SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_stat%'")}


def _no_ledger_fts(conn: sqlite3.Connection) -> None:
    objects = _objects(conn)
    fts = sorted(n for n in objects if n == "ledger_fts" or n.startswith("ledger_fts_"))
    assert fts == [], f"ledger_fts or its shadow tables remain: {fts}"
    feeding = sorted(n for n, (kind, sql) in objects.items()
                     if kind == "trigger" and "ledger_fts" in sql.replace("ledger_recall_fts", ""))
    assert feeding == [], f"a trigger still feeds ledger_fts: {feeding}"


def _store_at_0029(tmp_path: Path) -> Path:
    """A database migrated to 0029 by the migrator itself: the shape gx10-1's
    store had before this brief, `ledger_fts` and its triggers included (0018
    recreates them on any database, fresh or not)."""
    older = tmp_path / "older"
    (older / "migrations").mkdir(parents=True)
    shutil.copy(STORE_DIR / "schema.sql", older / "schema.sql")
    for path in migrate_mod.discover():
        if path[0] <= 29:
            shutil.copy(path[2], older / "migrations" / path[2].name)
    db = tmp_path / "s.db"
    conn = sqlite3.connect(db, isolation_level=None)
    try:
        conn.enable_load_extension(True)
        import sqlite_vec
        sqlite_vec.load(conn)
        conn.enable_load_extension(False)
        assert migrate_mod.migrate(conn, now="2026-12-04T00:00:00.000Z",
                                   directory=older / "migrations") == 29
        for i in range(5):
            conn.execute("INSERT INTO ledger (ts, writer, source, json) VALUES (?, ?, ?, ?)",
                         ("2026-12-04T00:00:00.000Z", WRITER, "memory",
                          json.dumps({"event": "mark_moment", "text": f"the kettle {i}"})))
        assert conn.execute("SELECT COUNT(*) FROM ledger_fts").fetchone()[0] == 5, (
            "the 0029 fixture must carry the old index, or the arm below proves nothing")
    finally:
        conn.close()
    return db


def test_an_append_writes_no_fts_row_and_no_trigger_remains(tmp_path):
    with Store.open(tmp_path / "fresh.db") as store:
        store.append("ledger", {"source": "memory", "json": {
            "event": "mark_moment", "text": "the kettle is loud"}}, writer=WRITER)
        _no_ledger_fts(store._conn)
        assert "ledger_fts" not in store.tables

    db = _store_at_0029(tmp_path)
    with Store.open(db) as store:
        _no_ledger_fts(store._conn)
        # Nothing was removed from the ledger itself, and recall's own index
        # (0024) still finds the old rows and a new one.
        assert [r["id"] for r in store.query("ledger", order="id")] == [1, 2, 3, 4, 5]
        fresh = store.append("ledger", {"source": "memory", "json": {
            "event": "mark_moment", "text": "the kettle again"}}, writer=WRITER)
        hits = store.query("ledger_recall_fts", where={"ledger_recall_fts": "kettle"})
        assert {h["id"] for h in hits} == {1, 2, 3, 4, 5, fresh}
        _no_ledger_fts(store._conn)


# ------------------------------------------------------------------ the plans


def _seed(store: Store) -> None:
    """Two sources interleaved, so neither is the whole table, and a session's
    turns among another's."""
    for i in range(120):
        store.append("ledger", {"source": "perception", "json": {
            "event": "person.enter" if i % 3 else "object.enter", "n": i}}, writer=WRITER)
        store.append("ledger", {"source": "gateway", "json": {
            "event": "body.pose" if i % 4 else "turn_marks", "n": i}}, writer=WRITER)
    for i in range(60):
        store.append("turns", {"session_id": "reachy" if i % 2 else "bench-797",
                               "turn_seq": i, "role": "user" if i % 2 else "assistant",
                               "text": f"line {i}", "source": "voice"}, writer=WRITER)


def _reads(store: Store, table: str, read: Callable[[], Any]) -> list[str]:
    """Every SELECT on `table` the call sends, values expanded (393's method)."""
    seen: list[str] = []
    with store.reading() as reader:
        pass
    conns = (store._conn, reader)

    def trace(sql: str) -> None:
        if sql.lstrip().upper().startswith("SELECT") and f'"{table}"' in sql:
            seen.append(sql)

    for conn in conns:
        conn.set_trace_callback(trace)
    try:
        read()
    finally:
        for conn in conns:
            conn.set_trace_callback(None)
    return seen


def _plan(store: Store, sql: str) -> str:
    return " | ".join(r[3] for r in store._conn.execute("EXPLAIN QUERY PLAN " + sql))


def _one_plan(store: Store, table: str, read: Callable[[], Any]) -> str:
    reads = _reads(store, table, read)
    assert len(reads) == 1, reads
    return _plan(store, reads[0])


def test_presences_perception_cursor_read_seeks_ledger_source_id(tmp_path):
    with Store.open(tmp_path / "s.db") as store:
        _seed(store)
        plan = _one_plan(store, "ledger",
                         lambda: presence.read_undelivered(store, after_id=40))
        assert plan.startswith(
            "SEARCH ledger USING INDEX ledger_source_id (source=? AND id>?)"), plan
        assert "TEMP B-TREE" not in plan, plan


def test_the_scenes_gateway_cursor_read_seeks_ledger_source_id(tmp_path):
    with Store.open(tmp_path / "s.db") as store:
        _seed(store)
        task = SimpleNamespace(_store=store)
        plan = _one_plan(store, "ledger",
                         lambda: SceneTask._rows_after(task, "gateway", 40))
        assert plan.startswith(
            "SEARCH ledger USING INDEX ledger_source_id (source=? AND id>?)"), plan
        assert "TEMP B-TREE" not in plan, plan


def test_the_sessions_newest_lines_seek_turns_session_id(tmp_path):
    with Store.open(tmp_path / "s.db") as store:
        _seed(store)
        engine = SimpleNamespace(store=store)
        plan = _one_plan(store, "turns",
                         lambda: RunEngine._late_lines(engine, "reachy", 50))
        assert plan.startswith(
            "SEARCH turns USING INDEX turns_session_id (session_id=? AND id<?)"), plan
        assert "TEMP B-TREE" not in plan, plan


def test_the_event_reads_keep_the_event_index(tmp_path):
    """The new source-led index must not take an event read away from 0016's:
    `source = ? AND event = ? ORDER BY id DESC` stays a seek of both."""
    with Store.open(tmp_path / "s.db") as store:
        _seed(store)
        plan = _one_plan(store, "ledger", lambda: store.query(
            "ledger", where={"source": "perception", "event": "person.enter"},
            order="id desc", limit=16))
        assert "ledger_source_event_id" in plan, plan
        assert "TEMP B-TREE" not in plan, plan


# -------------------------------------------------------------- idempotence


def test_the_migration_is_idempotent(tmp_path):
    db = _store_at_0029(tmp_path)
    with Store.open(db) as store:
        _seed(store)
    conn = sqlite3.connect(db, isolation_level=None)
    try:
        import sqlite_vec
        conn.enable_load_extension(True)
        sqlite_vec.load(conn)
        conn.enable_load_extension(False)
        before = _objects(conn)
        rows = conn.execute("SELECT COUNT(*), MAX(id) FROM ledger").fetchone()
        versions = conn.execute("SELECT version FROM schema_migrations").fetchall()
        assert ("ledger_source_id" in before and "turns_session_id" in before), sorted(before)
        assert conn.execute("SELECT COUNT(*) FROM sqlite_master "
                            "WHERE name = 'sqlite_stat1'").fetchone()[0] == 1, "ANALYZE ran"
        conn.executescript(migrate_mod.render(STORE_DIR / "migrations" / MIGRATION))
        conn.executescript(migrate_mod.render(STORE_DIR / "migrations" / MIGRATION))
        assert _objects(conn) == before
        assert conn.execute("SELECT COUNT(*), MAX(id) FROM ledger").fetchone() == rows
        assert conn.execute("SELECT version FROM schema_migrations").fetchall() == versions
        _no_ledger_fts(conn)
    finally:
        conn.close()
    # And the migrator itself runs nothing the second time.
    with Store.open(db) as store:
        assert store.schema_version == migrate_mod.discover()[-1][0] >= 30
