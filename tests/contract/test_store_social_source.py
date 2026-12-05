"""Migration 0018: the `social` ledger source (social autonomy, package A1).

`brain/store/migrations/0018_ledger_social.sql`. What the migration must do is
what 0005 to 0008 did, plus one thing none of them had to: keep migration
0016's expression index, which lives on the table the rebuild drops. So the
database below is a REAL version-17 one -- today's `schema.sql` with the
`social` value taken back out, and the real 0001 to 0017 run over it -- and
the assertions are the rows, the index, the FTS index and the CHECK after
the real 0018 has run.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path

import pytest
import sqlite_vec
from brain.context import recall
from brain.store import MIGRATIONS_DIR, Store, utcnow
from brain.store.migrate import migrate as apply_migrations

SOCIAL_LINE = ("               'loom', 'reverie', 'replay', 'preoccupation', 'belief',\n"
               "               'social')),")
V17_LINE = "               'loom', 'reverie', 'replay', 'preoccupation', 'belief')),"

#: Rows a v17 store holds, from three sources, one of them event-shaped so the
#: 0016 index has something to cover and one carrying a word FTS can find.
V17_ROWS = (
    ("perception", {"event": "person.enter", "key": "anon:ab12"}),
    ("gateway", {"event": "tool_loop", "calls": 2}),
    ("memory", {"event": "remember_fact", "note": "kettle"}),
)


def _v17_database(tmp_path: Path) -> Path:
    head = (MIGRATIONS_DIR.parent / "schema.sql").read_text(encoding="utf-8")
    assert SOCIAL_LINE in head, "schema.sql no longer matches the v17 patch"
    root = tmp_path / "v17"
    (root / "migrations").mkdir(parents=True)
    (root / "schema.sql").write_text(head.replace(SOCIAL_LINE, V17_LINE, 1),
                                     encoding="utf-8")
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if int(path.name[:4]) <= 17:
            shutil.copy(path, root / "migrations" / path.name)
    db = tmp_path / "hexapod.db"
    conn = sqlite3.connect(str(db), isolation_level=None)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.enable_load_extension(True)
        sqlite_vec.load(conn)
        conn.enable_load_extension(False)
        assert apply_migrations(conn, now=utcnow(), directory=root / "migrations") == 17
        for source, payload in V17_ROWS:
            conn.execute(
                "INSERT INTO ledger (ts, writer, source, json) VALUES (?, ?, ?, ?)",
                (utcnow(), "brain.test", source, json.dumps(payload)))
        # The control: a v17 ledger refuses the new source, so the acceptance
        # after the migration is the migration's doing.
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO ledger (ts, writer, source, json) VALUES (?, ?, ?, ?)",
                (utcnow(), "brain.test", "social", "{}"))
    finally:
        conn.close()
    return db


#: The migrations this build carries, read from the directory rather than listed,
#: so a new one cannot make this file wrong by existing.
MIGRATION_FILES = sorted(path.name for path in MIGRATIONS_DIR.glob("*.sql"))


def _indexes(db: Path) -> set[str]:
    conn = sqlite3.connect(str(db))
    try:
        return {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'ledger'")}
    finally:
        conn.close()


def test_0018_widens_a_version_17_ledger_and_keeps_its_rows_and_both_indexes(
    tmp_path: Path,
) -> None:
    db = _v17_database(tmp_path)
    assert {"ledger_source_ts", "ledger_source_event_id"} <= _indexes(db)
    with Store.open(db) as store:
        #: AT LEAST 18, AND WHATEVER THIS BUILD'S NEWEST IS -- derived, not typed.
        #: A literal 18 here is the "version in four places" fault: opening a v17
        #: database runs EVERY later migration, so task 137's 0019 turned this red
        #: (`assert 19 == 18`) in a file 0019 does not touch. What 0018 is
        #: responsible for is the rows, the sources and the two indexes below; the
        #: version number is the migrator's business.
        newest = max(int(name[:4]) for name in MIGRATION_FILES)
        assert store.schema_version == newest >= 18
        rows = store.query("ledger", order="id")
        assert [r["id"] for r in rows] == [1, 2, 3]
        assert [(r["source"], r["json"]) for r in rows] == list(V17_ROWS)
        row_id = store.append(
            "ledger", {"source": "social", "json": {"event": "social.gaze_policy",
                                                     "policy": "explore"}},
            writer="brain.social")
        assert store.query("ledger", where={"id": row_id})[0]["source"] == "social"
        # 0018 rebuilt `ledger_fts` over the new table; BRIEF 797's 0030
        # drops it, and the old row is still in `ledger` by its id.
        assert "ledger_fts" not in store.tables
        assert "kettle" in json.dumps(store.query("ledger", where={"id": 3})[0]["json"])
    # 0016's index is recreated, not lost with the dropped table.
    assert {"ledger_source_ts", "ledger_source_event_id"} <= _indexes(db)


def test_the_event_index_is_the_one_the_series_query_uses_after_0018(
    tmp_path: Path,
) -> None:
    db = _v17_database(tmp_path)
    with Store.open(db):
        pass
    conn = sqlite3.connect(str(db))
    try:
        plan = " ".join(str(row[-1]) for row in conn.execute(
            "EXPLAIN QUERY PLAN SELECT id FROM ledger WHERE source = ? "
            "AND json_extract(json, '$.event') = ? ORDER BY id DESC",
            ("perception", "person.enter")))
    finally:
        conn.close()
    assert "ledger_source_event_id" in plan


def test_the_social_source_is_kept_out_of_recall() -> None:
    """The design's privacy line: the robot's own bid log is not memory."""
    assert "social" not in recall.LEDGER_SOURCES
