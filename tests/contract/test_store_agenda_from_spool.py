"""TASK 137 E1: migration 0019, the agenda's carry-over from the proposal spool.

WHAT 0019 IS FOR, and the thing it deliberately does NOT do. Plan E1 said "the
proposal spool's rows migrate"; that was withdrawn, because the spool is the inner
voice's live propose/pick/deliver path and `rituals.spool_blocked`'s double-greet
guard, and `docs/contracts/store.md` freezes its three keys as a rule. So 0019
COPIES unexpired proposals into the agenda and leaves the spool exactly as it was.
Every test here drives one of those two halves.

FIXTURES BY CALLING THE WRITER: the spool rows are written by `deliver.spool`, the
function the inner voice really uses, so a row shape this file invented could not
pass -- and the TTLs under test are that module's own (`deliver.ROWS`).

**EVERY STAMP COMES FROM SQLITE'S CLOCK, NOT PYTHON'S, AND THAT IS THE WHOLE
POINT OF `_sqlite_now`.** The migration's cutoff is `strftime('%s','now')` inside a
`.sql` file: it has no parameters, so neither a test nor a caller can inject it, and
the clock it reads is the REAL one whatever `time.time()` has been made to say.

The first version of this file stamped the spool rows with `time.time()` and
`make test-clock` caught it at all three offsets: under a +30-day shift the
"expired" proposal was stamped a month in Python's future, SQLite compared it
against the real now, and the migration CARRIED a row the test exists to watch it
skip. That is the clock-domain crossing CLAUDE.md names -- an instrument placed
inside the boundary it is meant to observe across, the same shape as the two gaze
rigs that ticked the body on the real clock while their frames carried injected
stamps -- and the fix is not to except the test but to build the fixture in the
clock domain its SUBJECT reads. With that done these tests are shift-independent,
which is what a clock gate should be able to say about them.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from brain.mind_loop import deliver
from brain.store import MIGRATIONS_DIR, Store
from brain.store.migrate import applied_version
from brain.store.migrate import migrate as apply_migrations

AGENDA_KEY = "mind.agenda"
SPOOL_KEYS = ("mind.proposal.moment", "mind.proposal.reflective", "mind.proposal.ritual")
#: The `spool` origin's shelf life in `mind/agenda.py`, which is the reflective
#: row's own TTL. Written here as the number the migration's arithmetic uses, so a
#: change on either side shows up as a disagreement rather than as a silent drift.
SPOOL_SHELF_S = 1800.0


def _sqlite_now(conn: sqlite3.Connection) -> float:
    """The clock the MIGRATION reads, which is not the clock the tests run on.

    `0019`'s cutoff is `CAST(strftime('%s','now') AS REAL)` and a `.sql` file takes
    no parameters, so this is the only way for a fixture to agree with it. Read
    through the store's own connection rather than a second one, so there is no
    chance of two connections disagreeing about the second.
    """
    return float(conn.execute("SELECT CAST(strftime('%s', 'now') AS REAL)").fetchone()[0])


def _rewind_to(db: Path, version: int) -> sqlite3.Connection:
    """Open `db` and take it back to `version` -- BOTH MARKERS.

    One helper for both migrations under test, parameterised by the floor, so the
    bookkeeping lesson below is written once.
    """
    conn = sqlite3.connect(str(db))
    conn.execute("DELETE FROM schema_migrations WHERE version > ?", (version,))
    conn.execute("UPDATE state SET json = ? WHERE key = 'schema_version'",
                 (str(version),))
    conn.commit()
    assert applied_version(conn) == version, (
        "the rewind did not take; the test would be of nothing")
    return conn


def _rewind(db: Path) -> sqlite3.Connection:
    """Open `db` and take it back to 18 -- BOTH MARKERS.

    **A DRY RUN THAT LEAVES THE BOOKKEEPING ROW IS A DRY RUN OF NOTHING** (task 111
    D.1): `applied_version` reads `schema_migrations`, so setting only
    `state.schema_version` back leaves the runner correctly doing nothing while the
    check reports success over the un-migrated database. The assertion below is the
    one that catches that, and it is why this helper asserts rather than returns.
    """
    conn = _rewind_to(db, 18)
    conn.execute("DELETE FROM state WHERE key = ?", (AGENDA_KEY,))
    conn.commit()
    return conn


def _agenda(conn: sqlite3.Connection) -> dict | None:
    row = conn.execute("SELECT json FROM state WHERE key = ?", (AGENDA_KEY,)).fetchone()
    return json.loads(row[0]) if row and row[0] else None


def _spool_rows(conn: sqlite3.Connection) -> dict[str, dict]:
    out = {}
    for key in SPOOL_KEYS:
        row = conn.execute("SELECT json FROM state WHERE key = ?", (key,)).fetchone()
        if row and row[0]:
            out[key] = json.loads(row[0])
    return out


def test_0019_is_the_newest_migration_and_is_discovered(tmp_path: Path) -> None:
    names = sorted(path.name for path in MIGRATIONS_DIR.glob("*.sql"))
    assert "0019_agenda_from_spool.sql" in names
    assert "0020_turns_source_social.sql" in names
    with Store.open(tmp_path / "hexapod.db") as store:
        #: DERIVED, not typed: a literal here is the fault 0019 exposed in
        #: test_store_social_source.py within an hour of being written.
        assert store.schema_version == max(int(name[:4]) for name in names)


def test_0019_CARRIES_an_unexpired_proposal_and_keeps_its_REMAINING_LIFE(
    tmp_path: Path,
) -> None:
    """**The assertion that matters, and the one a careless migration fails.**

    A reflective proposal with 60 s left of its 1800 s TTL must become an item with
    60 s left -- NOT a fresh 1800. The migration back-dates `created_ts` to
    `expires_at - 1800` so the agenda's own ageing lands on the proposal's own
    deadline. Writing `now` instead would re-anchor a remainder at the migration,
    which is task 135's restart fault wearing a migration's clothes.
    """
    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
        now = _sqlite_now(store._conn)
        deliver.spool(store, now=now - 1740.0, shape="share-thought",
                      proposal_text="a sentence about his evening",
                      observation="he mentioned the window", run_id="r1")
    conn = _rewind(db)
    apply_migrations(conn, now="2026-10-02T23:00:00Z")

    payload = _agenda(conn)
    assert payload is not None, "nothing was carried"
    assert payload["version"] == 1 and payload["raised"] == {}
    items = payload["items"]
    assert len(items) == 1
    left = float(items[0]["created_ts"]) + SPOOL_SHELF_S - now
    #: 60 s, not 1800. The tolerance covers the seconds the test itself takes.
    assert 55.0 <= left <= 65.0, left
    conn.close()


def test_0019_carries_the_ID_and_the_SHAPE_and_NEVER_THE_WORDS(tmp_path: Path) -> None:
    """The proposal text is the robot's own sentence about Ryan's evening, and the
    observation is drawn from what he said. The item carries the spool record's
    `id` (a `p<hex>` slug) and its `shape` (a slug), and the agenda's rows are read
    under the `social` source, whose rule is kinds, times and counts (design 3.9).
    """
    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
        record = deliver.spool(store, now=_sqlite_now(store._conn), shape="ask",
                              proposal_text="ask him whether the window is fixed",
                              observation="he said the window sticks", run_id="r1")
    conn = _rewind(db)
    apply_migrations(conn, now="2026-10-02T23:00:00Z")
    item = _agenda(conn)["items"][0]

    assert item["subject"] == record["id"] and item["subject"].startswith("p")
    assert item["id"] == f"spool:-:{record['id']}"
    assert item["why"] == "ask"
    assert item["origin"] == "spool" and item["target"] is None
    assert item["best_moment"] == "any" and item["must_by"] is None
    assert item["value"] == 7.0 and item["shelf_life_s"] == SPOOL_SHELF_S
    #: NO WORDS, asserted over the whole rendered item rather than key by key: a
    #: whitelist of keys to check is the fault that let three characters of his
    #: speech through a length filter (CLAUDE.md, 2026-10-02).
    blob = json.dumps(item)
    for word in ("window", "sticks", "ask him", "proposal_text", "observation",
                 "referent"):
        assert word not in blob, word
    conn.close()


def test_0019_SKIPS_an_expired_proposal_and_an_empty_slot(tmp_path: Path) -> None:
    """An expired proposal is not carried: the TTL is the spool's own judgement
    that it is no longer worth saying, and a migration that revived it would be
    overruling that. An empty object is the absence of a proposal (the contract's
    own words), so it is not an item either."""
    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
        now = _sqlite_now(store._conn)
        #: A moment proposal with a 45 s TTL, spooled a minute ago: expired.
        deliver.spool(store, now=now - 60.0, shape="comment",
                      proposal_text="look at that", observation="o", run_id="r1")
        #: And a reflective slot cleared to `{}`, which is how the spool says
        #: "nothing here" without deleting a `state` row.
        deliver.clear(store, "reflective")
    conn = _rewind(db)
    apply_migrations(conn, now="2026-10-02T23:00:00Z")
    #: NO ROW AT ALL, not a row with an empty list: a store with nothing to carry
    #: should look exactly as it did, which is the common case after the wipe.
    assert _agenda(conn) is None
    conn.close()


def test_0019_on_a_store_with_NO_SPOOL_AT_ALL_writes_nothing(tmp_path: Path) -> None:
    db = tmp_path / "hexapod.db"
    with Store.open(db):
        pass
    conn = _rewind(db)
    apply_migrations(conn, now="2026-10-02T23:00:00Z")
    assert _agenda(conn) is None
    assert applied_version(conn) == max(
        int(path.name[:4]) for path in MIGRATIONS_DIR.glob("*.sql"))
    conn.close()


def test_0019_LEAVES_THE_SPOOL_EXACTLY_AS_IT_WAS(tmp_path: Path) -> None:
    """**The withdrawal of "the rows migrate", asserted.**

    The spool is the inner voice's live path (`loop.py:406,627,660,690,879`) and
    `rituals.spool_blocked` reads `mind.proposal.ritual` as its double-greet guard.
    Moving or emptying those rows would change the knob-off path at the landing
    restart, so this asserts byte equality of all three before and after -- and
    that the guard still reads the row it is built to read.
    """
    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
        now = _sqlite_now(store._conn)
        deliver.spool(store, now=now, shape="ritual-beat", proposal_text="good morning",
                      observation="he just came in", run_id="r1")
        deliver.spool(store, now=now, shape="share-thought", proposal_text="a thought",
                      observation="o", run_id="r2")
    conn = _rewind(db)
    before = _spool_rows(conn)
    assert set(before) == {"mind.proposal.ritual", "mind.proposal.reflective"}
    apply_migrations(conn, now="2026-10-02T23:00:00Z")
    assert _spool_rows(conn) == before
    conn.close()

    #: And the guard that reads it still fires, driven through the function rather
    #: than by inspecting the row -- `spool_blocked` is the thing that must not have
    #: been broken, and asserting the row would not have proved it.
    from mind import rituals
    with Store.open(db) as store:
        assert rituals.spool_blocked(store) is True


def test_0019_DOES_NOT_CLOBBER_an_agenda_a_running_brain_already_wrote(
    tmp_path: Path,
) -> None:
    """`ON CONFLICT DO NOTHING`: a row that exists is NEWER than this migration, and
    overwriting it would lose items the brain had collected. Driven by leaving a
    real agenda row in place across the rewind, which is the one case the `DELETE`
    in `_rewind` exists to create rather than hide."""
    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
        now = _sqlite_now(store._conn)
        deliver.spool(store, now=now, shape="share-thought", proposal_text="a thought",
                      observation="o", run_id="r1")
    conn = _rewind(db)
    mine = {"version": 1, "items": [{"id": "loom:-:x", "subject": "x", "origin": "loom",
                                     "target": None, "best_moment": "any", "value": 5.0,
                                     "shelf_life_s": 86400.0, "must_by": None,
                                     "why": "loom", "created_ts": now}],
            "raised": {"loom:-:x": "2026-10-02"}}
    conn.execute(
        "INSERT INTO state (key, ts, updated_at, writer, json) VALUES (?, ?, ?, ?, ?)",
        (AGENDA_KEY, "2026-10-02T22:00:00Z", "2026-10-02T22:00:00Z",
         "mind.agenda", json.dumps(mine)))
    conn.commit()
    apply_migrations(conn, now="2026-10-02T23:00:00Z")
    assert _agenda(conn) == mine
    conn.close()


def test_0019_is_IDEMPOTENT_across_a_second_open(tmp_path: Path) -> None:
    """A migration that ran is not re-run, so a carried item cannot be duplicated
    by a restart -- and the agenda the brain has since edited survives one."""
    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
        deliver.spool(store, now=_sqlite_now(store._conn), shape="share-thought",
                      proposal_text="a thought", observation="o", run_id="r1")
    conn = _rewind(db)
    apply_migrations(conn, now="2026-10-02T23:00:00Z")
    first = _agenda(conn)
    conn.close()
    assert first is not None and len(first["items"]) == 1
    with Store.open(db) as store:
        #: DERIVED. The literal 19 that stood here went red the moment 0020 was
        #: written, in this file, an hour after I had corrected the same literal in
        #: somebody else's -- which is the whole argument for deriving it.
        assert store.schema_version == max(
            int(path.name[:4]) for path in MIGRATIONS_DIR.glob("*.sql"))
    conn = sqlite3.connect(str(db))
    assert _agenda(conn) == first
    assert conn.execute(
        "SELECT COUNT(*) FROM schema_migrations WHERE version = 19").fetchone()[0] == 1
    conn.close()


# --------------------------------- migration 0020: turns.source gains `social`


def _turns_columns(db: Path) -> list[str]:
    conn = sqlite3.connect(str(db))
    try:
        return [row[1] for row in conn.execute("PRAGMA table_info(turns)")]
    finally:
        conn.close()


def _turns_indexes(db: Path) -> set[str]:
    conn = sqlite3.connect(str(db))
    try:
        return {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'turns'"
            " AND name NOT LIKE 'sqlite_%'")}
    finally:
        conn.close()


def test_0020_lets_a_SOCIAL_row_be_written_at_all(tmp_path: Path) -> None:
    """**The CHECK constraint is what made task 137 E2 a two-part change.** The
    brief named the engine line that writes `source='social'` and not the column
    that refused it; a test got `sqlite3.IntegrityError: CHECK constraint failed`
    rather than the schema being read first. The live tuple was three values and
    not the two the plan names -- `overheard` has been there since 0001."""
    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
        row_id = store.append("turns", {
            "session_id": "reachy", "turn_seq": 1, "role": "user",
            "text": "(the directive)", "source": "social", "run_id": "r1",
        }, writer="brain.turn.engine")
        assert store.query("turns", where={"id": row_id})[0]["source"] == "social"
        #: And a value nobody declared is still refused, so the widening did not
        #: turn the column into a free-text field.
        import pytest as _pytest
        with _pytest.raises(Exception, match="CHECK"):
            store.append("turns", {"session_id": "reachy", "role": "user",
                                   "text": "x", "source": "telepathy"}, writer="w")


def test_0020_KEEPS_THE_FOUR_COLUMNS_AND_TWO_INDEXES_A_COPY_OF_0002_WOULD_DROP(
    tmp_path: Path,
) -> None:
    """**The step that matters most in this migration.** It rebuilds `turns` on
    0002's method, and since 0002 the table gained `speech_outcome`, `spoken_ms`,
    `chunks` (0009) and `source_proposal_run` (0010) plus the `turns_speech` and
    `turns_proposal` indexes. A rebuild that copied 0002's eleven columns would have
    destroyed every speech outcome and every proposal attribution in the store and
    left two indexes missing, with nothing failing at the time.

    Driven on a database that HAS such rows, so the assertion is about the data and
    not only about the shape.
    """
    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
        kept = store.append("turns", {
            "session_id": "reachy", "turn_seq": 1, "role": "assistant",
            "text": "I did say that", "run_id": "r1",
            "speech_outcome": "spoken", "spoken_ms": 2400, "chunks": 7,
            "source_proposal_run": "p-run-1",
        }, writer="w")
    conn = _rewind_to(db, 19)
    apply_migrations(conn, now="2026-10-02T23:00:00Z")
    conn.close()

    assert {"speech_outcome", "spoken_ms", "chunks", "source_proposal_run"} <= set(
        _turns_columns(db))
    assert {"turns_session_seq", "turns_run", "turns_ts", "turns_speech",
            "turns_proposal"} <= _turns_indexes(db)
    with Store.open(db) as store:
        row = store.query("turns", where={"id": kept})[0]
        assert row["speech_outcome"] == "spoken" and row["spoken_ms"] == 2400
        assert row["chunks"] == 7 and row["source_proposal_run"] == "p-run-1"


def test_0020_keeps_the_rows_and_REBUILDS_THE_FTS_INDEX_over_the_new_table(
    tmp_path: Path,
) -> None:
    """`turns_fts` is FTS5 EXTERNAL CONTENT over `turns`, so dropping the table
    would leave the index pointing at one that no longer exists, and `ALTER TABLE
    ... RENAME` does not rewrite another virtual table's `content=` argument
    (0002's header). The index must still find a word written BEFORE the rebuild."""
    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
        store.append("turns", {"session_id": "reachy", "turn_seq": 1, "role": "user",
                               "text": "the hummingbird came back", "source": "voice"},
                     writer="w")
    conn = _rewind_to(db, 19)
    apply_migrations(conn, now="2026-10-02T23:00:00Z")
    found = conn.execute(
        "SELECT t.text FROM turns_fts f JOIN turns t ON t.id = f.rowid "
        "WHERE turns_fts MATCH ?", ("hummingbird",)).fetchall()
    assert [r[0] for r in found] == ["the hummingbird came back"]
    #: And a row written AFTER the rebuild is indexed by the new triggers.
    conn.close()
    with Store.open(db) as store:
        store.append("turns", {"session_id": "reachy", "turn_seq": 2, "role": "user",
                               "text": "a kestrel this time", "source": "social"},
                     writer="w")
    conn = sqlite3.connect(str(db))
    after = conn.execute(
        "SELECT COUNT(*) FROM turns_fts WHERE turns_fts MATCH ?", ("kestrel",)
    ).fetchone()[0]
    assert after == 1
    conn.close()
