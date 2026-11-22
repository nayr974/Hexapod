"""BRIEF 579: the read-ahead's copy of what it serves leaves the loop.

`personality.md` section 10 (the social decider's moment) and
`docs/rules/turn-latency-invariants.md`. Since 573 the loop watch on gx10-1
logged `the event loop was held 2xx ms (task social-moment) in _serve
(read_ahead.py:748); stack: copy.py deepcopy <- _deepcopy_dict <-
_deepcopy_list ...` 106 times, worst about 300 ms: the read was taken on a
worker thread, and the COPY of its answer was made on the loop, every time
it was served -- with 557c's `hold_scan` that is every person and curiosity
row (1,354 then).

Now the worker that reads also makes the value the loop serves: an
immutable snapshot (`read_ahead.FrozenRow` / `FrozenRows`), handed to every
caller by reference. Three arms:

1. 2,000 held rows, a tick that is served the scan many times: the loop
   watch (the live `LoopLagWatch`) sees no stall over its threshold.
2. A caller that tries to change what it was served cannot, and the next
   caller is served the same snapshot, unchanged; a caller that wants to
   change rows takes `thawed()` (its own copy) -- off the loop.
3. The 557 guard, widened: a copy of a held scan ON THE LOOP raises under
   test (`ReadOnTheLoop`, recorded in `LOOP_READS`) and is said once per site
   live.

DOUBLES ONLY: a real `Store` on tmp_path, never the live one. Arm 1 is the
one timing arm, and it is the brief's own: its bound is the watch's.
"""

from __future__ import annotations

import asyncio
import copy
import gc
import logging
import time
from typing import Any

import pytest
from brain.loop_watch import LOOP_LAG_MS, LoopLagWatch
from brain.store import Store
from brain.store import read_ahead as ra
from brain.store.read_ahead import ReadAhead

PREFIX = "curiosity.579-"
ROWS = 2000
#: How many times one tick is served the whole scan (`read_curiosities` is
#: called per candidate and per subject; the live tick reads it several times).
SERVES = 8
SCAN_WHERE = {"key": {"like": f"{PREFIX}%"}}


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-579.db") as handle:
        yield handle


@pytest.fixture()
def drained():
    """The guard's records, kept out of the suite's autouse check so an arm
    can name them."""
    ra.LOOP_READS.clear()
    yield ra.LOOP_READS
    ra.LOOP_READS.clear()


def _seed(store: Any, n: int = ROWS) -> None:
    """`n` curiosity rows, each shaped as the live ones are (a question, its
    status, a history of askings)."""
    for i in range(n):
        store.set("state", f"{PREFIX}{i:05d}", {"json": {
            "question": f"why does the loom hum on day {i}", "status": "open",
            "asked": [{"at": float(j), "by": "robot", "words": ["the", "loom", str(j)]}
                      for j in range(10)],
            "meta": {"weight": i % 7, "tags": ["loom", "rain"]}}}, writer="test")


def _ahead(store: Any) -> ReadAhead:
    ahead = ReadAhead(store, name=f"read-ahead-579-{id(store)}")
    ahead.hold_scan("t579.curiosities", "state", where=SCAN_WHERE, order="key")
    return ahead


def _scan(ahead: ReadAhead) -> Any:
    return ahead.query("state", where=SCAN_WHERE, order="key", limit=None)


async def _prefetched(ahead: ReadAhead) -> None:
    await asyncio.to_thread(ahead.prefetch)


# --------------------------------------------- 1. no stall across a tick


@pytest.mark.asyncio
async def test_two_thousand_held_rows_hold_the_loop_under_the_watch(store, drained) -> None:
    """2,000 held rows, a tick served the whole scan `SERVES` times and a
    member row each time. The live watch sees no stall. MUTATION: serve a
    `copy.deepcopy` of the answer in `_serve` (the pre-579 line 748) and the
    tick holds the loop several hundred ms (and the guard of arm 3 raises
    on the first copy); freeze nothing in `prefetch` and arm 2 fails."""
    _seed(store)
    ahead = _ahead(store)
    #: The suite's own heap is moved out of the collector's reach first: in
    #: a full run a generation-2 collection over it (another 200 ms band,
    #: 573's `gc` note, no callee) is not this arm's to measure.
    gc.collect()
    gc.freeze()
    watch = LoopLagWatch(threshold_ms=LOOP_LAG_MS, report_min_s=0.0)
    assert watch.start()
    try:
        await asyncio.sleep(0.25)
        for _ in range(3):
            await _prefetched(ahead)
            with ahead.serving():
                for i in range(SERVES):
                    rows = _scan(ahead)
                    assert len(rows) == ROWS
                    assert ahead.get("state", f"{PREFIX}{i:05d}")["json"]["status"] == "open"
            await asyncio.sleep(0.25)
    finally:
        watch.stop()
        gc.unfreeze()
    assert watch.stalls == 0 and watch.worst_ms < LOOP_LAG_MS, watch.snapshot()
    assert ahead.live == 0 and ahead.served == 3 * SERVES * 2, ahead.describe()
    assert not drained, drained


# --------------------------------------------- 2. a mutating caller


@pytest.mark.asyncio
async def test_a_caller_that_mutates_its_served_value_does_not_change_the_next(
        store, drained) -> None:
    """The first caller tries every way of changing what it was served; each
    raises, and the next caller in the tick is served the SAME snapshot (by
    reference: nothing was copied for it), equal to the store's rows. A caller
    that does want to change them takes `thawed()`, its own copy, off the
    loop. MUTATION: hand out the prefetch's answer unfrozen (drop `_frozen`
    in `prefetch`) and the first caller's edit is what the second is served."""
    _seed(store, 50)
    want = store.query("state", where=SCAN_WHERE, order="key")
    ahead = _ahead(store)
    await _prefetched(ahead)
    with ahead.serving():
        first = _scan(ahead)
        row = ahead.get("state", f"{PREFIX}00003")
        for edit in (lambda: first.append({"key": "x"}), lambda: first.pop(),
                     lambda: first.sort(key=str), lambda: first.__setitem__(0, {}),
                     lambda: first.__delitem__(0), lambda: first.extend([{}]),
                     lambda: first[0].__setitem__("key", "y"),
                     lambda: first[0]["json"].update(status="closed"),
                     lambda: first[0]["json"]["asked"].append({}),
                     lambda: first[1]["json"]["meta"].setdefault("new", 1),
                     lambda: row["json"].__setitem__("status", "closed"),
                     lambda: row.pop("key")):
            with pytest.raises(TypeError):
                edit()
        second = _scan(ahead)
        again = ahead.get("state", f"{PREFIX}00003")
    assert second is first, "the second caller was handed a copy: the loop copied"
    assert second == want and again == want[3]
    assert not drained, drained
    #: A caller that edits takes its own copy, off the loop (a worker thread).
    mine = await asyncio.to_thread(ra.thawed, first)
    mine[0]["json"]["status"] = "closed"
    mine.append({"key": "x"})
    assert type(mine) is list and type(mine[0]) is dict and type(mine[0]["json"]) is dict
    assert first == want and first[0]["json"]["status"] == "open"
    #: Plain shapes still read as plain: a dict and a list to every reader.
    assert isinstance(first, list) and isinstance(first[0], dict)
    assert {**first[0]}["key"] == want[0]["key"] and dict(first[0]) == want[0]


# --------------------------------------------- 3. the guard, widened


@pytest.mark.asyncio
async def test_the_guard_raises_on_an_on_loop_copy_of_a_scan(store, drained) -> None:
    """On the loop, `copy.deepcopy`, `copy.copy` and `thawed` of a served
    scan each raise `ReadOnTheLoop` under test and are recorded; off the loop
    each is a plain copy. A single small row may still be copied on the loop:
    under the watch's threshold by measurement here. MUTATION: drop the
    `_copied_on_the_loop` call in `FrozenRows.__deepcopy__` and the first
    `pytest.raises` fails."""
    _seed(store, 200)
    ahead = _ahead(store)
    await _prefetched(ahead)
    with ahead.serving():
        rows = _scan(ahead)
        one = ahead.get("state", f"{PREFIX}00007")
        for copier in (copy.deepcopy, ra.thawed):
            with pytest.raises(ra.ReadOnTheLoop, match="copy of a held set"):
                copier(rows)
        at = time.perf_counter()
        mine = copy.deepcopy(one)
        took_ms = (time.perf_counter() - at) * 1000
    assert len(drained) == 2 and all("copy of a held set" in r for r in drained), drained
    drained.clear()
    assert type(mine) is dict and mine == one and took_ms < LOOP_LAG_MS / 10, took_ms
    #: Off the loop, a copy is a copy.
    plain = await asyncio.to_thread(copy.deepcopy, rows)
    assert type(plain) is list and plain == rows and not drained


@pytest.mark.asyncio
async def test_the_guard_says_an_on_loop_copy_once_per_site_live(
        store, drained, monkeypatch, caplog) -> None:
    """Live (`STRICT` False) an on-loop copy is said once per call site,
    with its stack, and made; nothing raises."""
    monkeypatch.setattr(ra, "STRICT", False)
    monkeypatch.setattr(ra, "_SAID_SITES", set())
    _seed(store, 20)
    ahead = _ahead(store)
    await _prefetched(ahead)
    with caplog.at_level(logging.WARNING, logger="brain.store.read_ahead"):
        with ahead.serving():
            rows = _scan(ahead)
            copies = [copy.deepcopy(rows) for _ in range(3)]
    said = [r for r in caplog.records if "copy of a held set" in r.getMessage()]
    assert len(said) == 1, [r.getMessage() for r in said]
    assert "test_579" in said[0].getMessage()
    assert all(type(c) is list and c == rows for c in copies)
    assert not drained


# --------------------------------------------- 2b. the callers that mutated


def _seed_route(store: Any, now: float) -> None:
    from mind import common, route
    common.write_state(store, route.STATE, {"pressure": {"explore": 0.8},
                                            "last_tick_at": now}, writer=route.WRITER)


def _route(store: Any, now: float) -> Any:
    from mind import route
    return route.discharge(store, drive="explore", now=now)


def _seed_attention(store: Any, now: float) -> None:
    from mind import attention, common
    common.write_state(store, attention.STATE, {"version": attention.STATE_VERSION,
                                                "targets": {}}, writer=attention.WRITER)


def _attention(store: Any, now: float) -> Any:
    from mind import attention, cooling
    state = attention.load(store)
    assert state[cooling.STATE_KEY] == {}
    return state


def _seed_goals(store: Any, now: float) -> None:
    from mind import common, goals
    common.write_state(store, goals.STATE, {"goals": [
        {"id": "g1", "text": "learn the loom", "next_step": goals.ACTIVE_FALLBACK}],
        "archived": [], "version": 1}, writer=goals.WRITER)


def _goals(store: Any, now: float) -> Any:
    from mind import goals
    state = goals.load(store)
    assert state["goals"][0]["next_step"] == ""
    return state


def _seed_topics(store: Any, now: float) -> None:
    for name in ("a", "b"):
        store.set("state", f"curiosity.579-{name}", {"json": {
            "question": "why does the loom hum when it rains", "status": "open"}},
            writer="test")


def _topics(store: Any, now: float) -> Any:
    from mind import topics
    merged = topics.merge_duplicates(store, "curiosity.579-a", now=now)
    assert merged == ["curiosity.579-b"], merged
    return merged


@pytest.mark.parametrize("seed, call", [
    (_seed_route, _route),          # mind/route.py `load` -> `discharge`
    (_seed_attention, _attention),  # mind/attention.py `load`
    (_seed_goals, _goals),          # mind/goals.py `load`
    (_seed_topics, _topics),        # mind/topics.py `merge_duplicates`
], ids=["route.discharge", "attention.load", "goals.load", "topics.merge_duplicates"])
def test_each_caller_that_mutated_its_served_row_edits_its_own_copy(
        tmp_path, seed, call) -> None:
    """The four readers inside the moment's tick that changed what they were
    served (found by tracing the tick's reads): each, served the snapshot,
    edits its own copy, and the snapshot the next caller is served is
    unchanged. MUTATION: undo any one fix (e.g. `return state` in
    `route.load`) and its case raises `TypeError` on the snapshot."""
    now = time.time()
    with Store.open(tmp_path / "bench-579b.db") as store:
        seed(store, now)
        ahead = ReadAhead(store, name="read-ahead-579b")
        with ahead.serving():
            call(ahead, now)                      # recorded: read live once
        seed(store, now)                          # the rows as they were
        ahead.prefetch()
        before = {k: ra._thaw(v[1]) for k, v in ahead._ahead.items()}
        assert before, "nothing was taken ahead"
        with ahead.serving():
            call(ahead, now)
        assert ahead.served, ahead.describe()
        assert {k: ra._thaw(v[1]) for k, v in ahead._ahead.items()} == before


# --------------------------------------------- 2c. a write fails soft live


@pytest.mark.asyncio
async def test_a_live_write_into_a_snapshot_is_said_once_and_breaks_nothing(
        store, drained, monkeypatch, caplog) -> None:
    """Live (`STRICT` False) a caller that writes into what it was served is
    not broken: its write is made on the object it holds, the first write
    per call site is said once, and the snapshot is never served again --
    the next caller is handed the spare the worker froze with it (equal to
    the store's rows), and once the spare is dirtied too the call is read
    live. Under test the same write raises (`test_a_caller_that_mutates_...`).
    MUTATION: drop the `snap.dirty = True` in `_written_into` and the next
    caller is served the first caller's edit; raise in it live and the
    caller breaks."""
    monkeypatch.setattr(ra, "STRICT", False)
    monkeypatch.setattr(ra, "_SAID_WRITES", set())
    monkeypatch.setattr(ra, "_SAID_SITES", set())
    _seed(store, 50)
    want = store.query("state", where=SCAN_WHERE, order="key")
    ahead = _ahead(store)
    await _prefetched(ahead)
    with caplog.at_level(logging.WARNING, logger="brain.store.read_ahead"):
        with ahead.serving():
            first = _scan(ahead)
            for row in first[:3]:
                row["json"]["status"] = "closed"           # one site, three writes
            first.append({"key": "mine"})                  # a second site
            assert first[0]["json"]["status"] == "closed" and first[-1] == {"key": "mine"}
            second = _scan(ahead)
            member = ahead.get("state", f"{PREFIX}00001")
            assert second is not first and second == want, "the edit reached the next caller"
            assert member == want[1] and member is second[1]
            second.sort(key=lambda r: r["key"], reverse=True)   # the spare, dirtied
            third = _scan(ahead)
    said = [r.getMessage() for r in caplog.records
            if "into a served snapshot" in r.getMessage()]
    assert len(said) == 3, said
    assert all("test_579" in m for m in said), said
    assert third == want and ahead.live == 1 and ahead.dirtied == 2, ahead.describe()
    assert not drained
