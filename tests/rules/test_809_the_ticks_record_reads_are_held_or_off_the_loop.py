"""BRIEF 809: no state read runs on the loop inside the moment's `serving()`.

`personality.md` section 9 (the reply path's reads; 798, 805). 804's boot
said one read-ahead miss, `get state` <- `residents._raw` <- `topics.follow`
<- `_taste_of` <- `_affect` <- `price`; the day's log (12-04/05, 60 lines
`not taken ahead`) named eleven more stacks, every one under
`agenda.load` <- `MomentTask._agenda_candidates`: `drop_closed_sources`'
record reads, and `worth.stamp`'s grounds (`telling.record_grounds`,
`_stamp_camera`, `unusual_bound`) -- the first touch of an item the mind loop
wrote while the prefetch ran.

1. `follow` (and the taste's record read, `topics.record_row`) inside
   `serving()` on the loop reads the moment's HELD sets (the rows carrying
   `merged_into`, the resolved rows), never a row by its key.
2. The agenda is loaded on the prefetch's worker thread before the tick
   (`MomentTask._load_agenda_ahead`), its first touch included, and the
   served tick's drain and held join read that state (`_tick_agenda`), so no
   first touch is on the loop; an item written during the prefetch is the
   next tick's.

THE DOUBLE: a real `Store` on tmp_path behind a wrapper whose every read on
the loop thread RAISES, and which counts every read the arm makes. Every
instant is the rig's own clock or `time.time()` read once.
"""

from __future__ import annotations

import asyncio
import time
import types
from typing import Any

import pytest
from brain.social import moment as moment_mod
from brain.store import Store
from brain.store import read_ahead as ra
from brain.store.read_ahead import ReadAhead, _on_loop
from mind.common import read_state, write_state

from mind import agenda, topics, worth

READS = frozenset({"get", "query", "read_sql", "reading", "pragma", "query_one_row"})
LIVE = "curiosity.which-lamp-he-means"
MIDDLE = "curiosity.which-lamp-it-was"
OLD = "curiosity.which-lamp-is-it"
SETTLED = "curiosity.what-the-hum-was"


class LoopRaises:
    """The real store; once armed, every read is counted, and a read on the
    loop's thread raises (the store must not be reached there)."""

    def __init__(self, store: Any) -> None:
        self._store = store
        self.armed = False
        self.reads: list[str] = []

    def __getattr__(self, name: str) -> Any:
        found = getattr(self._store, name)
        if name not in READS:
            return found

        def call(*args: Any, **kwargs: Any) -> Any:
            if self.armed:
                self.reads.append(f"{name} {args[:2]}")
                if _on_loop():
                    raise AssertionError(f"a store read on the loop: {name} {args[:2]}")
            return found(*args, **kwargs)

        return call


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-809.db") as handle:
        yield handle


@pytest.fixture()
def drained():
    """The loop reads an arm provokes, kept out of the suite's autouse check
    (`tests/conftest.py`) so the arm can name them."""
    ra.LOOP_READS.clear()
    yield ra.LOOP_READS
    ra.LOOP_READS.clear()


def _curiosity(store: Any, key: str, **body: Any) -> None:
    store.set("state", key, {"json": {"question": key.split(".", 1)[1].replace("-", " "),
                                      "kind": "question", "salience": 0.3, **body}},
              writer="test")


def _chain(store: Any) -> None:
    """OLD -> MIDDLE -> LIVE by `merged_into`; SETTLED resolved."""
    _curiosity(store, LIVE, status="open")
    _curiosity(store, MIDDLE, status="archived", archived_why="merged", merged_into=LIVE)
    _curiosity(store, OLD, status="archived", archived_why="merged", merged_into=MIDDLE)
    _curiosity(store, SETTLED, status="resolved", answer="the fridge")


async def _ahead(store: Any) -> tuple[LoopRaises, ReadAhead]:
    """The read-ahead as `app.py` builds it, its tick reads held and taken."""
    double = LoopRaises(store)
    ahead = ReadAhead(double)

    def build() -> None:
        moment_mod.hold_tick_reads(ahead)
        ahead.prefetch()

    await asyncio.to_thread(build)
    double.armed = True
    return double, ahead


@pytest.mark.asyncio
async def test_follow_inside_serving_reads_no_row_and_answers_from_the_held_set(
        store, drained) -> None:
    """RED before 809: each hop was `residents._raw`, a `get` of a key no
    hold named, refused on the loop (`ReadOnTheLoop`, read as no row), so
    `follow` stopped at its first key."""
    _chain(store)
    want = topics.follow(store, OLD)
    assert want == LIVE
    double, ahead = await _ahead(store)
    with ahead.serving():
        got = [topics.follow(ahead, k) for k in (OLD, MIDDLE, LIVE, SETTLED)]
    assert got == [LIVE, LIVE, LIVE, SETTLED]
    assert not double.reads, f"the store was read inside serving(): {double.reads}"
    assert not drained, f"read(s) not taken ahead: {drained}"


@pytest.mark.asyncio
async def test_a_records_row_inside_serving_comes_from_the_held_sets(store, drained) -> None:
    """The taste's record read (`_taste_of`'s `read_row`): a resolved or
    merged record, outside the live scan, is the held set's row. RED before
    809: `topics.record_row` did not exist; the taste read `_raw`."""
    _chain(store)
    double, ahead = await _ahead(store)
    with ahead.serving():
        got = {k: topics.record_row(ahead, k) for k in (OLD, SETTLED, LIVE)}
    assert got == {k: topics.record_row(store, k) for k in (OLD, SETTLED, LIVE)}
    assert got[SETTLED]["answer"] == "the fridge"
    assert not double.reads, f"the store was read inside serving(): {double.reads}"
    assert not drained, f"read(s) not taken ahead: {drained}"


def _item(ident: str, key: str, now: float) -> dict[str, Any]:
    return {"id": ident, "subject": key.split(".", 1)[1].replace("-", " "),
            "origin": "curiosity", "store_key": key, "family": key, "why": "curiosity",
            "best_moment": "any", "created_ts": now, "shelf_life_s": 86400.0}


def _items(store: Any) -> dict[str, dict[str, Any]]:
    return {str(r.get("id")): r for r in (read_state(store, agenda.STATE) or {}).get("items")
            or ()}


@pytest.mark.asyncio
async def test_an_item_written_during_the_prefetch_is_first_touched_off_the_loop(
        store, drained) -> None:
    """The day's eleven `agenda.load` stacks: an item the mind loop wrote
    while the prefetch ran was first touched by the tick's drain, on the
    loop (its record's `get`, its grounds' ledger and turns reads). RED
    before 809: the drain's `agenda.load` read the new items' records
    inside `serving()`. Now the tick drains the agenda loaded ahead; the
    next tick's worker loads, drops and stamps the new items."""
    wall = time.time()
    _chain(store)
    state = agenda.empty_state()
    state["items"] = [_item("a809-live", LIVE, wall)]
    assert write_state(store, agenda.STATE, state, writer="test")
    double = LoopRaises(store)
    ahead = ReadAhead(double)
    clock = [1000.0]

    def build() -> Any:
        moment = moment_mod.Moment(ahead, clock=lambda: clock[0], wall=lambda: wall)
        gate = moment_mod.Gate(ahead, moment, clock=lambda: clock[0], wall=lambda: wall,
                               rng=None)
        return moment_mod.MomentTask(ahead, moment, gate=gate, clock=lambda: clock[0])

    task = await asyncio.to_thread(build)
    taken = ahead.prefetch
    once = [True]

    def written_during_the_prefetch() -> int:
        """The mind loop's write, between the hold and the prefetch's take
        (the first tick's only)."""
        if once:
            once.clear()
            got = read_state(store, agenda.STATE) or {}
            got = {**got, "items": [*(got.get("items") or ()),
                                    _item("a809-merged", OLD, wall),
                                    _item("a809-settled", SETTLED, wall)]}
            assert write_state(store, agenda.STATE, got, writer="test")
        return taken()

    ahead.prefetch = written_during_the_prefetch  # type: ignore[method-assign]
    double.armed = True

    async def tick() -> list[Any]:
        clock[0] += 1.0
        return await moment_mod.MomentTask._tick_read_ahead(types.SimpleNamespace(
            _store=ahead, _before_tick=task._before_tick, _gate=task._gate,
            tick=lambda: (task._agenda_candidates({}, clock[0]), task._agenda_rows())))

    first, rows = await tick()
    assert not drained, f"read(s) not taken ahead in the first tick: {drained}"
    assert {str((c.meta or {}).get("agenda_id")) for c in first} <= {"a809-live"}
    assert [r["id"] for r in rows] == ["a809-live"], "the held join read another agenda"
    await tick()
    assert not drained, f"read(s) not taken ahead in the second tick: {drained}"
    items = _items(store)
    assert "a809-merged" not in items, "the merged record's item was not dropped"
    assert "a809-settled" not in items, "the resolved record's item was not dropped"
    assert worth.KIND_FIELD in items["a809-live"], "the live item was never stamped"
