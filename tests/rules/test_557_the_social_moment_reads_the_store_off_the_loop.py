"""BRIEF 557: the social moment reads the store off the event loop.

`personality.md` section 3 (the social layer) and
`docs/rules/turn-latency-invariants.md`. gx10-1's brain.log, 2026-11-18:
`brain.loop_watch` held 201 ms by task `social-moment` in `read_sql`
(store.py:420) <- `read_ahead.py:663 guarded` <- `inner_life.since_his_turn_s`
<- `Gate._his_turn_damper` <- `_dampers` <- `price` <- `_initiate` <- `tick`
at 20:48:27Z, and 1545 ms in `query` (store.py:638) <- `read_ahead.py:558
_read` <- `Gate._recent_act_term` <- `price` at 20:38:38Z; 7 of the 14
loop-watch lines in that log were the moment's.

THE CAUSES, each an arm below:

(1) a raw read (`read_sql`) on the serving thread passed straight through
    `ReadAhead.__getattr__` to the store: never recorded, never taken ahead,
    read on the loop EVERY tick (his turn, the conversation's newest turn and
    lines, the arrival wake, the migration drain's start);
(2) a call the read-ahead had no answer for -- the first tick after boot, or
    the price's reads after `KEEP_TICKS` ticks without an opening priced --
    was read live on the loop;
(3) the tick's own `social` row, patched into 496's id-descending answer, was
    read back by id ON the loop;
(4) nothing caught any of it under test: 521's guard covered the loop
    OUTSIDE `serving()` only.

THE WIRING UNDER TEST: `ReadAhead.hold` (a call the tick will make, taken at
every prefetch from the first and never dropped); `read_via(..., sources=)`
(a raw read scoped to its ledger sources); `Store.last_append` (the row an
append wrote, as `query` returns it, kept by the read-ahead for its patch);
`ReadAhead._missed` (a read on the loop inside `serving()` that was not served
from the prefetch: raised under test, said once per site live). The moment,
its gate and its task hold their reads at construction (`hold_tick_reads`);
the drain's cursor is placed on a worker thread before the first tick
(`MomentTask._before_tick`) and its read re-held when the cursor moves.

DOUBLES ONLY: a real `Store` under tmp_path (never the live one), 490's read
spy (a read on the loop's thread is named with its stack). Every assertion is
about the thread a read ran on, never a duration. Every instant derives from a
row this file seeds (no date literal).
"""

from __future__ import annotations

import asyncio
import logging
import threading
import types
from typing import Any

import pytest
from brain.social import bid as bid_mod
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store
from brain.store import read_ahead as ra
from brain.store.read_ahead import ReadAhead
from mind.candidates import Candidate

from tests.contract.test_490_periodic_ticks_hold_no_loop import ReadSpy

WHO = "id:Ryan"
SESSION = "reachy"


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-557.db") as handle:
        yield handle


@pytest.fixture()
def drained():
    """The loop reads a test provokes on purpose, kept out of the suite's
    autouse check (`tests/conftest.py`)."""
    ra.LOOP_READS.clear()
    yield ra.LOOP_READS
    ra.LOOP_READS.clear()


def _his_turn(store: Any, text: str = "what are you looking at") -> float:
    """His voice turn; the wall instant it was stamped at."""
    rid = store.append("turns", {"session_id": SESSION, "role": "user",
                                 "source": "voice", "text": text}, writer="test")
    return moment_mod._epoch(store.query("turns", where={"id": rid})[0]["ts"])


def _act(store: Any, *, at: float, rung: int = rows.RUNG_GLANCE) -> int:
    return store.append("ledger", {"source": rows.SOURCE, "json": bid_mod.act_row(
        ts=moment_mod._iso(at), kind="glance", rung=rung, who=WHO, why="test",
        opening=None, delivered=True, clients=1, openness="open", f=None)},
        writer="test")


async def _built(fn):
    """As `app.py` builds the moment's parts: on a worker thread."""
    return await asyncio.to_thread(fn)


async def _tick(ahead: ReadAhead, tick) -> Any:
    """`MomentTask._tick_read_ahead` around `tick`."""
    return await moment_mod.MomentTask._tick_read_ahead(
        types.SimpleNamespace(_store=ahead, tick=tick, _before_tick=lambda: None))


async def _parts(store: Any, wall: float, *, spy: bool = True):
    """A spy, the read-ahead over it, and a moment and gate built over that."""
    slow = ReadSpy(store, armed=True)
    ahead = ReadAhead(slow if spy else store)
    now = [1000.0]
    moment = await _built(lambda: moment_mod.Moment(
        ahead, clock=lambda: now[0], wall=lambda: wall))
    gate = await _built(lambda: moment_mod.Gate(
        ahead, moment, clock=lambda: now[0], wall=lambda: wall, rng=None))
    return slow, ahead, moment, gate, now


def _plain_gate(store: Any, wall: float, now: float = 1000.0):
    moment = moment_mod.Moment(store, clock=lambda: now, wall=lambda: wall)
    return moment_mod.Gate(store, moment, clock=lambda: now, wall=lambda: wall, rng=None)


# ------------------------------------------------- (1) the raw reads


@pytest.mark.asyncio
async def test_the_his_turn_damper_reads_off_the_loop_from_the_first_tick(store) -> None:
    """The 201 ms stack: `_dampers` -> `_his_turn_damper` ->
    `inner_life.since_his_turn_s`, on the first tick after the gate is built
    and on every tick after. RED before 557: its `read_sql` passed straight
    through the read-ahead to the store, on the loop, every tick."""
    wall = _his_turn(store) + 30.0
    slow, ahead, _m, gate, now = await _parts(store, wall)
    want = _plain_gate(store, wall)._dampers(now=1000.0, muted=False,
                                              unmuted_at=None, speaking=False)
    assert want[0] > 0.0 and want[1] == "his_turn", want
    got = []
    for _ in range(3):
        now[0] += 1.0
        got.append(await _tick(ahead, lambda: gate._dampers(
            now=now[0], muted=False, unmuted_at=None, speaking=False)))
    assert got == [want] * 3
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


@pytest.mark.asyncio
async def test_the_withdrawal_reads_his_turn_off_the_loop(store) -> None:
    """`Moment.withdraw_pressure` reads his turn through the same reader."""
    wall = _his_turn(store) + 30.0
    slow, ahead, moment, _g, now = await _parts(store, wall)
    moment.withdraw(WHO, for_s=600.0)
    first = await _tick(ahead, lambda: moment.withdraw_pressure(WHO))
    assert first > 0.0
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


@pytest.mark.asyncio
async def test_the_empty_bid_runs_resets_read_off_the_loop(store) -> None:
    """`Gate._reset_empty_bid_run`'s three reads (the last bid, his turn, the
    arrival wake) while a run is going, on the first tick. RED before 557:
    his turn and the arrival wake were raw reads on the loop."""
    from brain.social import empty_bid

    at = _his_turn(store)
    store.append("ledger", {"source": "perception", "json": {
        "event": "wake", "kind": "arrival:Ryan"}}, writer="test")
    slow, ahead, moment, gate, _now = await _parts(store, at + 30.0)
    await _built(lambda: moment.note_empty_bid(WHO, at=at - 60.0))
    cause = await _tick(ahead, gate._reset_empty_bid_run)
    assert cause == empty_bid.RESET_ADDRESSED
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


@pytest.mark.asyncio
async def test_the_arrival_wake_is_read_off_the_loop(store) -> None:
    """`inner_life._newest_arrival` alone (the run's third reset), served
    after the tick's own `social` row and perception's own row since the
    prefetch: a read scoped to perception is not made the tick's own by a
    `social` row, so it is served (stale by a row that is not a wake)."""
    from brain.mind_loop.inner_life import _newest_arrival

    at = _his_turn(store)
    store.append("ledger", {"source": "perception", "json": {
        "event": "wake", "kind": "arrival:Ryan"}}, writer="test")
    slow, ahead, _m, _g, _now = await _parts(store, at)
    want = _newest_arrival(store)

    def tick():
        store.append("ledger", {"source": "perception", "json": {"event": "person.enter"}},
                     writer="test")
        ahead.append("ledger", {"source": rows.SOURCE, "json": {"event": "bench.557"}},
                     writer="test")
        return _newest_arrival(ahead)

    assert await _tick(ahead, tick) == want and want[1] == "arrival:Ryan"
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


@pytest.mark.asyncio
async def test_the_conversations_lines_are_read_off_the_loop(store) -> None:
    """`_subject_pressure` -> `_conversation_lines`: the newest turn id, the
    session's lines and the lexicon, on the first tick. RED before 557: the
    newest id and the lines were raw reads on the loop."""
    wall = _his_turn(store, "why does the kettle click") + 5.0
    store.append("turns", {"session_id": SESSION, "role": "assistant", "source": "voice",
                           "text": "the kettle clicks when it cools"}, writer="test")
    slow, ahead, _m, gate, _now = await _parts(store, wall)
    want = _plain_gate(store, wall)._conversation_lines(wall)
    assert want and "cool" in want[-1]["words"], want
    assert await _tick(ahead, lambda: gate._conversation_lines(wall)) == want
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


# ---------------------------------- (2) the first tick and a quiet spell


@pytest.mark.asyncio
async def test_the_recent_act_term_is_served_on_the_first_tick(store) -> None:
    """The 1545 ms stack's read, on the first tick after the gate is built:
    no earlier tick made it. RED before 557: a call never made was read live
    on the loop."""
    at = _his_turn(store)
    _act(store, at=at - 10.0)
    slow, ahead, _m, gate, _now = await _parts(store, at)
    want = _plain_gate(store, at)._recent_act_term(WHO, rows.RUNG_GLANCE)
    assert want > 0.0
    got = await _tick(ahead, lambda: gate._recent_act_term(WHO, rows.RUNG_GLANCE))
    assert got == pytest.approx(want)
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


@pytest.mark.asyncio
async def test_the_recent_act_term_is_served_after_a_quiet_spell(store, monkeypatch) -> None:
    """The price is made at an opening; between openings the moment ticks on
    its queue. Past `KEEP_TICKS` ticks without one, 498 dropped the call and
    the next price read it on the loop. RED before 557."""
    monkeypatch.setattr(ra, "KEEP_TICKS", 3)
    at = _his_turn(store)
    _act(store, at=at - 10.0)
    slow, ahead, _m, gate, _now = await _parts(store, at)
    plan = {"price": True}

    def tick():
        return gate._recent_act_term(WHO, rows.RUNG_GLANCE) if plan["price"] else None

    first = await _tick(ahead, tick)
    plan["price"] = False
    for _ in range(5):
        await _tick(ahead, tick)
    plan["price"] = True
    slow.arm()
    assert await _tick(ahead, tick) == pytest.approx(first) and first > 0.0
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


# ------------------------------------------- (3) the tick's own rows


@pytest.mark.asyncio
async def test_the_ticks_own_act_is_priced_without_a_read_on_the_loop(store) -> None:
    """The tick writes an act row of its own and then prices: the answer is
    the prefetch's plus that row, kept from the write. RED before 557: the
    row was read back by id on the loop (496's patch)."""
    at = _his_turn(store)
    slow, ahead, _m, gate, _now = await _parts(store, at)
    assert await _tick(ahead, lambda: gate._recent_act_term(WHO, rows.RUNG_GLANCE)) == 0.0

    def tick():
        ahead.append("ledger", {"source": rows.SOURCE, "json": bid_mod.act_row(
            ts=moment_mod._iso(at - 5.0), kind="glance", rung=rows.RUNG_GLANCE,
            who=WHO, why="test", opening=None, delivered=True, clients=1,
            openness="open", f=None)}, writer="test")
        return gate._recent_act_term(WHO, rows.RUNG_GLANCE)

    got = await _tick(ahead, tick)
    assert got == pytest.approx(_plain_gate(store, at)._recent_act_term(WHO, rows.RUNG_GLANCE))
    assert got > 0.0 and ahead.patched >= 1, ahead.describe()
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


def test_the_row_an_append_wrote_is_the_row_a_query_returns(store) -> None:
    """`Store.last_append`: what the read-ahead patches with is exactly what a
    read by id would have given."""
    rid = store.append("ledger", {"source": rows.SOURCE, "json": {"event": "x", "n": [1, 2]}},
                       writer="test")
    assert store.last_append("ledger") == store.query("ledger", where={"id": rid})[0]
    assert store.last_append("turns") is None, "another table's last row is not this one"


def test_the_row_a_set_left_is_the_row_a_get_returns(store) -> None:
    """`Store.last_set`: the row the upsert itself returned, on insert and on
    update, is what a `get` then returns; a `set_if` that did not land is not
    recorded as written."""
    store.set("state", "bench.557", {"json": {"n": 1}}, writer="test")
    assert store.last_set("state", "bench.557") == store.get("state", "bench.557")
    store.set("state", "bench.557", {"json": {"n": 2}}, writer="other")
    assert store.last_set("state", "bench.557") == store.get("state", "bench.557")
    assert store.set_if("state", "bench.557", {"json": {"n": 3}}, expect={"json": {"n": 9}},
                        writer="test") is False
    assert store.last_set("state", "bench.557")["json"] == {"n": 2}
    assert store.last_set("state", "bench.other") is None


@pytest.mark.asyncio
async def test_the_ticks_own_set_is_read_back_without_a_read_on_the_loop(store) -> None:
    """The tick writes a `state` row (the route's discharge does) and then
    reads it (the told-silent damper): answered with the row its write left.
    A `key LIKE 'prefix%'` read of the same table is not the tick's own
    unless the tick set a key under that prefix (the open curiosities)."""
    slow, ahead, _m, _g, _now = await _parts(store, _his_turn(store))
    ahead.hold("bench", "query", "state", where={"key": {"like": "curiosity.%"}},
               order="key", limit=None)

    def tick():
        ahead.set("state", "mind.route", {"json": {"told_silent_at": 7.0}}, writer="test")
        return (ahead.get("state", "mind.route"),
                ahead.query("state", where={"key": {"like": "curiosity.%"}},
                            order="key", limit=None))

    row, curiosities = await _tick(ahead, tick)
    assert row == store.get("state", "mind.route") and row["json"]["told_silent_at"] == 7.0
    assert curiosities == []
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


def test_a_set_if_that_did_not_land_is_read_again(store) -> None:
    """551's compare-and-set inside a tick: the tick's own write is served
    back, but once a later `set_if` finds the row moved, the re-read its
    writer makes is a read (here, off any loop), never the tick's own row."""
    ahead = ReadAhead(store)
    with ahead.serving():
        ahead.set("state", "bench.557", {"json": {"n": 1}}, writer="test")
        assert ahead.get("state", "bench.557")["json"] == {"n": 1}
        other = threading.Thread(target=store.set, args=("state", "bench.557",
                                                         {"json": {"n": 2}}),
                                 kwargs={"writer": "other"})
        other.start()
        other.join()
        assert ahead.set_if("state", "bench.557", {"json": {"n": 3}},
                            expect={"json": {"n": 1}}, writer="test") is False
        assert ahead.get("state", "bench.557")["json"] == {"n": 2}


# ------------------------------------------ (4) the drain's first tick


@pytest.mark.asyncio
async def test_the_key_migration_drain_reads_off_the_loop_from_the_first_tick(store) -> None:
    """`MomentTask._apply_migrations`: the cursor's start (the kept cursor,
    the newest rows) and the rows past it. RED before 557: the start was read
    on the loop in the first tick, and the rows past each new cursor too."""
    from brain.row_keys import PERSON_KEY_MIGRATED

    wall = _his_turn(store)
    slow, ahead, moment, gate, now = await _parts(store, wall)
    task = await _built(lambda: moment_mod.MomentTask(ahead, moment, gate=gate,
                                                      clock=lambda: now[0]))
    moment.note("anon:450ed9", rows.FOCUS_RAISED_ADDRESSED)
    for key in ("anon:450ed9", "id:Ryan"):
        moved = await moment_mod.MomentTask._tick_read_ahead(types.SimpleNamespace(
            _store=ahead, tick=task._apply_migrations, _before_tick=task._before_tick))
        assert moved == (1 if key == "id:Ryan" else 0)
        store.append("ledger", {"source": rows.PERCEPTION_SOURCE, "json": {
            "event": PERSON_KEY_MIGRATED, "key": "id:Ryan",
            "retired_from": "anon:450ed9"}}, writer="test")
    assert moment.focus_of("id:Ryan") == 1.0
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


# ----------------------------------------------- the whole tick


async def _rig(store: Any):
    from tests.rules import test_social_initiate as si

    now = [1000.0]

    def wall() -> float:
        return si.BASE_WALL + now[0] - 1000.0

    slow = ReadSpy(store, armed=True)
    ahead = ReadAhead(slow)
    answerer = si._Answerer()

    def build():
        moment = moment_mod.Moment(ahead, rest=si._Rest(0.0), clock=lambda: now[0], wall=wall)
        gate = moment_mod.Gate(ahead, moment, clock=lambda: now[0], wall=wall, rng=None)
        return moment_mod.MomentTask(ahead, moment, answerer=answerer, gate=gate,
                                     clock=lambda: now[0])

    task = await _built(build)
    return si, slow, ahead, task, now, wall


@pytest.mark.asyncio
async def test_a_whole_tick_reads_nothing_on_the_loop_from_the_first(store) -> None:
    """`MomentTask._tick_read_ahead` over the read-ahead `app.py` builds, a
    person in the scene, an agenda intention and an opening each tick: the
    first tick after the task is built reads nothing on the loop, nor does any
    after. RED before 557: 40 reads on the loop in the first tick, and his turn
    and the conversation's newest turn on every tick after."""
    si, slow, ahead, task, now, wall = await _rig(store)
    store.append("turns", {"session_id": SESSION, "role": "user", "source": "voice",
                           "text": "water the plants"}, writer="test")
    si.an_agenda_intention(store, wall=wall())
    si.scene_row(store, wall=wall())
    seen: dict[int, list[str]] = {}
    for n in range(4):
        si.an_opening(store, wall=wall())
        slow.arm()
        await task._tick_read_ahead()
        seen[n] = list(slow.on_loop)
        now[0] += 300.0
        si.scene_row(store, wall=wall())
    assert task.decided >= 1, "no candidate was priced"
    assert not any(seen.values()), f"a store read ran on the loop thread: {seen}"


@pytest.mark.asyncio
async def test_the_price_a_tick_computes_is_the_same_served(store) -> None:
    """The moment's decisions are unchanged: for a seeded state (his turn 30 s
    ago, an act of the robot's 10 s ago), `price` over the
    plain store and `price` inside a served tick are the same dict."""
    at = _his_turn(store) + 30.0
    _act(store, at=at - 10.0)
    glance = Candidate(source="curiosity", target=WHO, value=4.0,
                       lowest_rung=rows.RUNG_GLANCE, why="curiosity")
    words = Candidate(source="agenda", target=WHO, value=6.0, lowest_rung=rows.RUNG_WORDS,
                      why="intention", meta={"origin": "intention", "agenda_id": "",
                                             "subject": "what are you looking at"})
    from tests.rules.test_social_initiate import scene_row

    scene_row(store, who=WHO, wall=at)
    plain = _plain_gate(store, at)
    want = [plain.price(c, episode="e1", present=[WHO]) for c in (glance, words)]
    assert want[0]["recent_added"] > 0.0 and want[0]["dampers"] > 0.0, want[0]
    slow, ahead, moment, gate, now = await _parts(store, at)
    task = await _built(lambda: moment_mod.MomentTask(ahead, moment, gate=gate,
                                                      clock=lambda: now[0]))
    got = await moment_mod.MomentTask._tick_read_ahead(types.SimpleNamespace(
        _store=ahead, _before_tick=task._before_tick,
        tick=lambda: [gate.price(c, episode="e1", present=[WHO]) for c in (glance, words)]))
    assert got == want
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


# ------------------------------------------------ (5) the guard


@pytest.mark.asyncio
async def test_a_read_the_prefetch_did_not_take_fails_the_test(store, drained) -> None:
    """A read on the loop inside `serving()` that the prefetch did not take
    (a call never made, or a raw read) raises under test and is recorded, so
    a new on-loop read from the moment fails a test, not a log line. RED
    before 557: both were read on the loop in silence."""
    ahead = ReadAhead(store)
    for read in (lambda: ahead.query("ledger", where={"source": "console"}, limit=1),
                 lambda: ahead.read_sql("SELECT MAX(id) FROM turns")):
        with pytest.raises(ra.ReadOnTheLoop):
            await _tick(ahead, read)
    assert len(drained) == 2 and "test_557" in drained[0], list(drained)
    drained.clear()


@pytest.mark.asyncio
async def test_live_a_missed_read_is_said_once_per_site_and_answered(
        store, drained, monkeypatch, caplog) -> None:
    monkeypatch.setattr(ra, "STRICT", False)
    monkeypatch.setattr(ra, "_SAID_SITES", set())
    ahead = ReadAhead(store)
    rid = store.append("ledger", {"source": "console", "json": {"event": "x"}}, writer="test")
    got = []
    with caplog.at_level(logging.WARNING, logger=ra.__name__):
        for n in range(2):
            got.append(await _tick(ahead, lambda n=n: ahead.query(
                "ledger", where={"source": "console", "id": {">=": rid - n}}, limit=1)))
    assert [g[0]["id"] for g in got] == [rid, rid]
    said = [r.getMessage() for r in caplog.records if "not taken ahead" in r.getMessage()]
    assert len(said) == 1, said
    assert not drained


def test_a_held_call_is_taken_at_the_first_prefetch_and_never_dropped(
        store, monkeypatch) -> None:
    monkeypatch.setattr(ra, "KEEP_TICKS", 2)
    ahead = ReadAhead(store)
    ahead.hold("bench", "get", "state", "mute")
    assert ahead.prefetch() == 1
    for _ in range(5):
        with ahead.serving():
            pass
    assert ahead.prefetch() == 1, "a held call outlived KEEP_TICKS"
    ahead.hold("bench", "get", "state", "mind.mood")
    ahead.prefetch()
    assert [k for k in ahead._ahead] == [ra._call_key("get", ("state", "mind.mood"), {})], (
        "re-holding a slot replaces its call")


# ------------------------------- (6) 557's follow-up: the view's curiosity


def _view_rig(store: Any, wall: float):
    async def build():
        slow, ahead, moment, gate, now = await _parts(store, wall)
        task = await _built(lambda: moment_mod.MomentTask(ahead, moment, gate=gate,
                                                          clock=lambda: now[0]))
        return slow, ahead, moment, task
    return build()


async def _view_tick(ahead: ReadAhead, moment: Any, task: Any, **view: Any) -> Any:
    """`_tick_read_ahead` around `Moment._note_view`, as `Moment.tick` reaches
    it (`moment.py`, `_interesting_view` -> `_note_view`)."""
    return await moment_mod.MomentTask._tick_read_ahead(types.SimpleNamespace(
        _store=ahead, _moment=moment, _before_tick=task._before_tick,
        tick=lambda: moment._note_view(**view)))


@pytest.mark.asyncio
async def test_a_view_curiosity_is_armed_off_the_loop(store, drained) -> None:
    """Live 2026-11-18 22:29:17Z, the first line 557's guard wrote: `get state`
    on the loop inside `serving()` <- `common.cas_row` <- `residents.
    arm_curiosity` <- `Moment._note_view` <- `Moment.tick`. A view arms its
    curiosity under a key built from the label, which no prefetch can know.
    The arm (its label reads and its compare-and-set) runs after the tick on
    a worker thread; the row is the one a plain arm writes. RED before the
    follow-up: `ReadOnTheLoop` under test."""
    from mind import residents

    wall = _his_turn(store)
    slow, ahead, moment, task = await _view_rig(store, wall)
    await _view_tick(ahead, moment, task, why="object", subject="kettle")
    assert not drained, list(drained)
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"
    key = f"{residents.CURIOSITY_PREFIX}view.object.kettle"
    row = store.get("state", key)
    assert row is not None and moment.curiosities_noted == 1
    assert row["json"]["times"] == 1 and "kettle" in row["json"]["question"]


@pytest.mark.asyncio
async def test_the_view_arm_still_compares_and_sets_on_the_row_as_it_is(store, drained) -> None:
    """The compare-and-set still reads the row for real: a row another writer
    moved before the arm is re-armed from what it now holds (`times` counts
    on from it), never from a copy the tick took ahead."""
    from mind import residents

    wall = _his_turn(store)
    slow, ahead, moment, task = await _view_rig(store, wall)
    await _view_tick(ahead, moment, task, why="activity", subject="cooking")
    key = f"{residents.CURIOSITY_PREFIX}view.activity.cooking"
    first = store.get("state", key)["json"]
    store.set("state", key, {"json": {**first, "times": 7}}, writer="other")
    moment._view_noted = None
    await _view_tick(ahead, moment, task, why="activity", subject="cooking")
    assert store.get("state", key)["json"]["times"] == 8
    assert not drained, list(drained)
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"
