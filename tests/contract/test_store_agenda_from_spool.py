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

EVERY STAMP IS RELATIVE TO `time.time()` at the moment the test runs, because the
migration's cutoff is `strftime('%s','now')` in SQL and cannot be injected. That
makes these tests clock-dependent by construction, which is why they assert
RELATIVE remaining life (within tolerance) and never an absolute instant.
"""

from __future__ import annotations

import json
import sqlite3
import time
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


def _rewind(db: Path) -> sqlite3.Connection:
    """Open `db` and take it back to 18 -- BOTH MARKERS.

    **A DRY RUN THAT LEAVES THE BOOKKEEPING ROW IS A DRY RUN OF NOTHING** (task 111
    D.1): `applied_version` reads `schema_migrations`, so setting only
    `state.schema_version` back leaves the runner correctly doing nothing while the
    check reports success over the un-migrated database. The assertion below is the
    one that catches that, and it is why this helper asserts rather than returns.
    """
    conn = sqlite3.connect(str(db))
    conn.execute("DELETE FROM schema_migrations WHERE version = 19")
    conn.execute("UPDATE state SET json = '18' WHERE key = 'schema_version'")
    conn.execute("DELETE FROM state WHERE key = ?", (AGENDA_KEY,))
    conn.commit()
    assert applied_version(conn) == 18, "the rewind did not take; the test would be of nothing"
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
    assert names[-1] == "0019_agenda_from_spool.sql"
    with Store.open(tmp_path / "hexapod.db") as store:
        assert store.schema_version == 19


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
    now = time.time()
    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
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
    now = time.time()
    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
        record = deliver.spool(store, now=now, shape="ask",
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
    now = time.time()
    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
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
    assert applied_version(conn) == 19
    conn.close()


def test_0019_LEAVES_THE_SPOOL_EXACTLY_AS_IT_WAS(tmp_path: Path) -> None:
    """**The withdrawal of "the rows migrate", asserted.**

    The spool is the inner voice's live path (`loop.py:406,627,660,690,879`) and
    `rituals.spool_blocked` reads `mind.proposal.ritual` as its double-greet guard.
    Moving or emptying those rows would change the knob-off path at the landing
    restart, so this asserts byte equality of all three before and after -- and
    that the guard still reads the row it is built to read.
    """
    now = time.time()
    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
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
    now = time.time()
    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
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
    now = time.time()
    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
        deliver.spool(store, now=now, shape="share-thought", proposal_text="a thought",
                      observation="o", run_id="r1")
    conn = _rewind(db)
    apply_migrations(conn, now="2026-10-02T23:00:00Z")
    first = _agenda(conn)
    conn.close()
    assert first is not None and len(first["items"]) == 1
    with Store.open(db) as store:
        assert store.schema_version == 19
    conn = sqlite3.connect(str(db))
    assert _agenda(conn) == first
    assert conn.execute(
        "SELECT COUNT(*) FROM schema_migrations WHERE version = 19").fetchone()[0] == 1
    conn.close()
