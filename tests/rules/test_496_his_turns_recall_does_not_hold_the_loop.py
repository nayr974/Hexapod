"""BRIEF 496: his turn's recall does not hold the loop, and its search is quick.

Live, with him awake (gx10-1 `brain.loop_watch`, 2026-11-16 after 02:03Z):
`recall._ledger_fts_leg` held the loop 275-1800 ms on six turns, and the
moment's `_recent_act_term` 243-422 ms four times. Two causes, one per arm:

* the recall legs ran synchronously on the loop (`recall_for_turn` awaited the
  embed and then called `recall` inline), and the ledger leg searched an index
  of EVERY ledger row and filtered on `source` per match -- 3.7M matches for
  one sentence on the live store (bench/496/before-raw.txt);
* the moment's tick is served from the read-ahead (490 (3)), but any write to
  `ledger` by anyone unseated every ledger answer, and perception writes the
  ledger many times a second, so `_recent_act_term` was read live.

Each arm uses a real `Store` on tmp_path (never the live one), watched where it
says so by 490's `ReadSpy`, which names any read run on the loop's thread
(BRIEF 521: the thread, not a duration, is the assertion).
"""

from __future__ import annotations

import contextlib
import json
import shutil
import sqlite3
import types
from pathlib import Path
from typing import Any

import pytest
import sqlite_vec
from brain.context import recall as recall_mod
from brain.store import Store
from brain.store import migrate as migrate_mod

from tests.contract.test_490_periodic_ticks_hold_no_loop import ReadSpy

SESSION = "s496"
TEXT = "do you remember what happened with the kitchen kettle and the breaker"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-496.db") as handle:
        yield handle


def _ledger(store: Any, source: str, payload: dict[str, Any]) -> int:
    return store.append("ledger", {"source": source, "json": payload}, writer="test")


def _seed_recall(store: Any) -> dict[str, int]:
    ids = {
        "moment": _ledger(store, "memory", {
            "event": "mark_moment", "text": "the kitchen kettle tripped the breaker again"}),
        "fact": _ledger(store, "memory", {
            "event": "mark_moment", "text": "Ryan keeps the spare key under the blue planter"}),
        "enter": _ledger(store, "perception", {
            "event": "person.enter", "identity": "Ryan", "key": "id:Ryan"}),
        "scrobble": _ledger(store, "integration", {
            "event": "scrobble", "text": "Weird Fishes by Radiohead on the kitchen speaker"}),
        "job": _ledger(store, "scheduler", {"job": "morning_briefing", "status": "success"}),
    }
    # The machine kinds recall never wants, and a source it never reads.
    for n in range(30):
        _ledger(store, "perception", {"event": "object.re_mint", "label": "kettle",
                                      "key": f"obj:kettle:{n}", "prior_keys": n,
                                      "note": "kitchen kettle re-minted by the tracker"})
        _ledger(store, "perception", {"event": "sev_call", "describe_n": n,
                                      "result_class": "event", "form": "lines"})
        _ledger(store, "gateway", {"event": "body.pose", "note": "kitchen kettle breaker"})
    store.append("turns", {"session_id": SESSION, "turn_seq": 0, "role": "user",
                           "text": "the breaker in the kitchen went again", "speaker": "ryan",
                           "source": "voice"}, writer="test")
    return ids


# ----------------------------------------------------------- (1) off the loop


@pytest.mark.asyncio
async def test_recall_for_turn_reads_off_the_loop_thread(store) -> None:
    """Every read records whether it ran on the loop's thread; no leg may.
    The turn still gets its answer."""
    _seed_recall(store)
    slow = ReadSpy(store)
    result = await recall_mod.recall_for_turn(
        slow, TEXT, deadline_s=None, session_id=SESSION)
    assert len(slow.reads) >= 3, slow.reads
    assert result.hits, result
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


@pytest.mark.asyncio
async def test_recent_act_term_reads_off_the_loop_thread(store) -> None:
    """The tick as `MomentTask._tick_read_ahead` runs it, over the read-ahead
    `app.py` builds. Between the prefetch and the read, perception writes a
    ledger row of its own (as it does many times a second live): a write to
    another source cannot change a read of `social`, so it is served."""
    from brain.social import bid as bid_mod
    from brain.social import moment as moment_mod
    from brain.social import rows
    from brain.store.read_ahead import ReadAhead

    seeded = _ledger(store, rows.SOURCE, {"event": "bench.496"})
    wall = moment_mod._epoch(store.query("ledger", where={"id": seeded})[0]["ts"])
    _ledger(store, rows.SOURCE, bid_mod.act_row(
        ts=moment_mod._iso(wall - 10.0), kind="glance", rung=rows.RUNG_GLANCE,
        who="id:Ryan", why="test", opening=None, delivered=True, clients=1,
        openness="open", f=None))
    slow = ReadSpy(store, armed=False)
    ahead = ReadAhead(slow)
    gate = types.SimpleNamespace(_store=ahead, _wall=lambda: wall)

    def tick() -> float:
        _ledger(store, "perception", {"event": "person.enter", "identity": "Ryan"})
        return moment_mod.Gate._recent_act_term(gate, "id:Ryan", rows.RUNG_GLANCE)

    #: BRIEF 557: held, as the gate's construction holds it.
    moment_mod.hold_tick_reads(ahead)
    task = types.SimpleNamespace(_store=ahead, tick=tick)
    first = await moment_mod.MomentTask._tick_read_ahead(task)     # the record
    slow.arm()
    again = await moment_mod.MomentTask._tick_read_ahead(task)
    assert first > 0.0 and again == pytest.approx(first)
    assert slow.reads, "the prefetch read on its worker thread"
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


def test_the_read_ahead_patches_an_answer_with_the_ticks_own_rows(store) -> None:
    """The tick's own `social` rows mid-tick: an id-descending, limited read of
    `social` is answered from the prefetch plus those rows (read by id), and
    is the answer a live read gives. BRIEF 498: someone else's `social` row
    leaves the answer stale, served and refreshed at the next prefetch."""
    from brain.store.read_ahead import ReadAhead

    for n in range(5):
        _ledger(store, "social", {"n": n})
    ahead = ReadAhead(store)

    def recent() -> list[int]:
        got = ahead.query("ledger", where={"source": "social"}, order="id desc", limit=3)
        return [r["json"]["n"] for r in got]

    with ahead.serving():
        assert recent() == [4, 3, 2]
    ahead.prefetch()
    with ahead.serving():
        ahead.append("ledger", {"source": "social", "json": {"n": 5}}, writer="test")
        _ledger(store, "perception", {"n": -1})
        assert recent() == [5, 4, 3]
    assert ahead.served == 1 and ahead.live == 1, ahead.describe()
    ahead.prefetch()
    _ledger(store, "social", {"n": 6})                       # someone else's
    with ahead.serving():
        #: BRIEF 498: stale by it, served; the next prefetch brings it.
        assert recent() == [5, 4, 3]
    assert ahead.live == 1 and ahead.stale == 1, ahead.describe()
    ahead.prefetch()
    with ahead.serving():
        ahead.append("ledger", {"source": "social", "json": {"n": 7}}, writer="test")
        _ledger(store, "social", {"n": 8})                   # someone else's again
        #: Its own row on top of the prefetch; someone else's comes behind.
        assert recent() == [7, 6, 5]
    assert ahead.live == 1, ahead.describe()


# ------------------------------------------------------------- (2) quick


@contextlib.contextmanager
def _statements(store: Any, seen: list[tuple[str, tuple[Any, ...]]]):
    """Every statement `store`'s reads execute, with its parameters."""
    real = store.reading

    class Spy:
        def __init__(self, conn: Any) -> None:
            self._conn = conn

        def execute(self, sql: str, params: Any = ()) -> Any:
            seen.append((sql, tuple(params)))
            return self._conn.execute(sql, params)

        def __getattr__(self, name: str) -> Any:
            return getattr(self._conn, name)

    @contextlib.contextmanager
    def spying():
        with real() as conn:
            yield Spy(conn)

    store.reading = spying
    try:
        yield
    finally:
        del store.reading


def test_the_ledger_legs_plan_searches_the_recall_index(store) -> None:
    """From `EXPLAIN QUERY PLAN` of the statement the leg issues: a MATCH on
    `ledger_recall_fts`, the index of the rows recall can return, with no
    filter left to run per match. Before 496 it was a MATCH over every ledger
    row in `ledger_fts`, with `source IN (...)` read row by row after it."""
    _seed_recall(store)
    seen: list[tuple[str, tuple[Any, ...]]] = []
    with _statements(store, seen):
        hits = recall_mod._ledger_fts_leg(store, TEXT, 2)
    assert hits
    (sql, params), = [(s, p) for s, p in seen if "MATCH" in s]
    with store.reading() as conn:
        plan = [r["detail"] for r in conn.execute("EXPLAIN QUERY PLAN " + sql, params)]
    assert any("ledger_recall_fts VIRTUAL TABLE INDEX" in d and ":M" in d for d in plan), plan
    assert not any("ledger_fts " in d + " " for d in plan), plan
    assert '"source"' not in sql.split("WHERE", 1)[1], sql


def _migrations_up_to(tmp: Path, last: int) -> Path:
    """A copy of this build's migrations through `last`, with `schema.sql`
    beside them where `-- include:` looks for it."""
    root = tmp / "mig"
    (root / "migrations").mkdir(parents=True)
    src = migrate_mod.MIGRATIONS_DIR
    shutil.copy(src.parent / "schema.sql", root / "schema.sql")
    for version, _name, path in migrate_mod.discover(src):
        if version <= last:
            shutil.copy(path, root / "migrations" / path.name)
    return root / "migrations"


QUERIES = (
    TEXT,
    "where did I leave the spare key, under which planter was it",
    "what was that radiohead song playing on the kitchen speaker",
    "did the morning briefing job succeed today or not at all",
)


def test_recall_returns_the_same_rows_over_a_store_migrated_to_0024(tmp_path) -> None:
    """A store at 0023 holding the rows, then the landing's boot (`Store.open`,
    which applies 0024 and fills the index from the rows already there): for
    every query whose old answer held no kind recall never wants, the new
    answer is the same rows in the same order."""
    db = tmp_path / "pre-0024.db"
    conn = sqlite3.connect(str(db), isolation_level=None)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    migrate_mod.migrate(conn, now="2026-11-16T00:00:00.000Z",
                        directory=_migrations_up_to(tmp_path, 23))
    rows = [("memory", {"event": "mark_moment",
                        "text": "the kitchen kettle tripped the breaker again"}),
            ("memory", {"event": "remember_fact",
                        "text": "the spare key is under the blue planter"}),
            ("perception", {"event": "person.enter", "identity": "Ryan"}),
            ("integration", {"event": "scrobble",
                             "text": "Weird Fishes by Radiohead on the kitchen speaker"}),
            ("scheduler", {"job": "morning_briefing", "status": "success"}),
            ("gateway", {"event": "body.pose", "note": "kitchen kettle breaker key"})]
    for n in range(20):
        #: Recall's sources, kinds it never wants, sharing no word with
        #: the queries: what the backfill must leave out without moving a hit.
        rows.append(("perception", {"event": "object.re_mint", "label": "chair",
                                    "key": f"obj:chair:{n}", "prior_keys": n,
                                    "note": "re-minted by tracker after flicker"}))
    for source, payload in rows:
        conn.execute("INSERT INTO ledger (ts, writer, source, json) VALUES (?, ?, ?, ?)",
                     ("2026-11-16T00:00:01.000Z", "test", source, json.dumps(payload)))
    conn.close()

    #: BRIEF 797: recall's fallback to `ledger_fts` for a store without the
    #: new index is gone (migration 0030 drops the old index), so the OLD
    #: leg's answer is read here as that leg issued it, on the 0023 file.
    sources = recall_mod.LEDGER_SOURCES
    old = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        before = [[int(r[0]) for r in old.execute(
            "SELECT rowid FROM ledger_fts WHERE ledger_fts MATCH ? AND source IN ("
            + ", ".join("?" * len(sources)) + ") ORDER BY rank LIMIT ?",
            (recall_mod._match_query(q), *sources, recall_mod.K_FTS))] for q in QUERIES]
        kinds = {int(i): (json.loads(j) or {}).get("event")
                 for i, j in old.execute("SELECT id, json FROM ledger")}
    finally:
        old.close()
    assert all(before), before
    assert not {kinds[i] for ids in before for i in ids} & set(
        recall_mod.LEDGER_NEVER_EVENTS)

    with Store.open(db) as after_store:
        assert after_store.schema_version >= 24
        assert "ledger_recall_fts" in after_store.tables
        after = [[h.source_id for h in recall_mod._ledger_fts_leg(
            after_store, q, recall_mod.K_FTS)] for q in QUERIES]
    assert after == before


def test_the_recall_index_holds_only_what_recall_can_return(store) -> None:
    """The triggers keep the index in step on insert and delete; every kind in
    `LEDGER_NEVER_EVENTS` (the migration's `ledger_recall_never`, held equal
    here) and every source outside `LEDGER_SOURCES` stays out; and 0024 run a
    second time leaves the same index (it is idempotent)."""
    with store.reading() as conn:
        listed = {r[0] for r in conn.execute("SELECT event FROM ledger_recall_never")}
    assert listed == set(recall_mod.LEDGER_NEVER_EVENTS)

    def found(word: str) -> set[int]:
        return {int(r["id"]) for r in store.query(
            "ledger_recall_fts", where={"ledger_recall_fts": f'"{word}"'})}

    never = {_ledger(store, "perception", {"event": e, "note": "zebra"})
             for e in recall_mod.LEDGER_NEVER_EVENTS}
    other = _ledger(store, "gateway", {"event": "mark_moment", "note": "zebra"})
    kept = {_ledger(store, s, {"event": "mark_moment", "note": "zebra"})
            for s in recall_mod.LEDGER_SOURCES}
    kept.add(_ledger(store, "scheduler", {"job": "zebra", "status": "success"}))
    assert found("zebra") == kept and not (never | {other}) & found("zebra")

    gone = min(kept)
    with store._lock:
        store._conn.execute("DELETE FROM ledger WHERE id = ?", (gone,))
    assert found("zebra") == kept - {gone}

    sql = migrate_mod.render(migrate_mod.MIGRATIONS_DIR / "0024_ledger_recall_fts.sql")
    with store._lock:
        store._conn.executescript(sql)
    #: BRIEF 942 (b3): 0024 re-run knows its own list only; the two events
    #: migration 0036 added (a withdrawn fact's filing card) are its to keep
    #: out, and `tools/catch_up_942_withdrawn_facts.py` removes their rows.
    later = {r for r in never if store.query("ledger", where={"id": r})[0]["json"].get(
        "event") in ("fact.retracted", "fact.superseded")}
    assert found("zebra") - later == kept - {gone}
