"""BRIEF 521: no read of the store runs on the loop outside the read-ahead.

Live 2026-11-17 05:2xZ the loop watch caught the social moment holding the
loop 801 ms in `store.query` by `read_ahead.py:404 _read` (the read taken
outside `ReadAhead.serving()`) <- `perception_views.person_last_bearing` <-
`bid.address` <- `perform.address_listener` <- `perform._words`: a perform
read 516 did not move. 516 moved the callers its one stack named; this closes
the door instead.

(1) `address_listener`'s bearing read runs on a worker thread, through the
    production chain (`perform` -> `_words` -> `address_listener` ->
    `Answerer.address`) over a `ReadAhead`, and the head still turns to the
    stored bearing.
(2) A read through the read-ahead, on the loop thread and outside
    `serving()`, raises under test (`ReadOnTheLoop`) and is recorded; off the
    loop, or inside `serving()`, it is the store's read as before.
(3) Live (the strict mode off) it never raises: the read is taken on a
    thread, its answer returned, and one warning per call site carries the
    stack.
(4) The spoken-up line's whole `_words` path, over a `ReadAhead`, records no
    read on the loop: every caller there was moved.

The suite's own autouse check (`tests/conftest.py`) fails any test that
recorded such a read, so the suite green with the guard on is the proof that
no covered caller remains.
"""

from __future__ import annotations

import asyncio
import logging
import threading

import pytest
from brain.console import perception_views
from brain.store import Store
from brain.store import read_ahead as ra
from brain.store.read_ahead import ReadAhead, ReadOnTheLoop

from tests.rules.test_473_speaking_up_turns_to_the_listener import (  # noqa: F401
    SEEN_YAW,
    WHO,
    _decision,
    _seed_last_seen,
    _wall_now,
    rig,
    spoken,
)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture()
def drained():
    """The loop reads this test itself provokes, taken out of the record so
    the suite's autouse check sees only the ones nobody meant."""
    reads = getattr(ra, "LOOP_READS", [])
    reads.clear()
    yield reads
    reads.clear()


def _ahead_rig(store, rig):  # noqa: F811 - the 473 rig, a fixture
    relay, answerer, clock = rig
    ahead = ReadAhead(store)
    answerer._store = ahead
    return ahead, relay, answerer, clock


# ------------------------------------------------- (1) address_listener's read


def test_the_addressing_bearing_is_read_off_the_loop(
        store, rig, spoken, monkeypatch, drained):  # noqa: F811 - the 473 fixtures
    from brain.social import perform, rows

    ahead, relay, answerer, clock = _ahead_rig(store, rig)
    at = _wall_now()
    _seed_last_seen(store, yaw_deg=SEEN_YAW, age_s=3600.0, at=at)
    decision = _decision(store, at=at)
    threads: list[int] = []
    real = perception_views.person_last_bearing

    def spy(*args, **kwargs):
        threads.append(threading.get_ident())
        return real(*args, **kwargs)

    monkeypatch.setattr(perception_views, "person_last_bearing", spy)
    loop: list[int] = []

    async def go():
        loop.append(threading.get_ident())
        return await perform.perform(decision, store=ahead, answerer=answerer,
                                     speech_enabled=True, now=at)

    out = asyncio.run(go())
    assert out["performed"] is True, out
    assert threads, "the bearing was never read"
    assert loop[0] not in threads, "the addressing bearing was read on the loop thread"
    assert out["act"]["look"] == rows.ADDRESS_LOOK_LAST_SEEN
    assert out["act"]["look_bearing_deg"] == pytest.approx(SEEN_YAW)


# ------------------------------------------------- (2) the door, under test


def test_a_read_on_the_loop_outside_serving_raises_under_test(store, drained):
    ahead = ReadAhead(store)
    store.set("entities", "k", {"kind": "object"}, writer="test")

    async def on_loop():
        return ahead.get("entities", "k")

    raised: BaseException | None = None
    try:
        asyncio.run(on_loop())
    except Exception as exc:  # noqa: BLE001 - the door's own raise, named below
        raised = exc
    assert type(raised).__name__ == "ReadOnTheLoop", f"the loop read did not raise: {raised!r}"
    assert drained and "test_521" in drained[0], drained
    drained.clear()

    async def off_loop():
        return await asyncio.to_thread(ahead.get, "entities", "k")

    assert asyncio.run(off_loop())["kind"] == "object"
    assert ahead.get("entities", "k")["kind"] == "object", "no loop, no door"

    async def served():
        with ahead.serving():
            return ahead.get("entities", "k")

    #: BRIEF 557: inside `serving()` the read is answered from the prefetch;
    #: one the prefetch did not take is refused there too.
    with pytest.raises(ReadOnTheLoop):
        asyncio.run(served())
    assert drained and "test_521" in drained[0], drained
    drained.clear()
    ahead.hold("bench", "get", "entities", "k")
    ahead.prefetch()
    assert asyncio.run(served())["kind"] == "object"
    assert not drained


# ------------------------------------------------- (3) live: never a crash


def test_live_a_loop_read_is_taken_on_a_thread_and_said_once_per_site(
        store, drained, monkeypatch, caplog):
    monkeypatch.setattr(ra, "STRICT", False, raising=False)
    monkeypatch.setattr(ra, "_SAID_SITES", set(), raising=False)
    ahead = ReadAhead(store)
    store.set("entities", "k", {"kind": "object"}, writer="test")
    threads: list[int] = []
    real = Store.get

    def spy(self, *args, **kwargs):
        threads.append(threading.get_ident())
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Store, "get", spy)
    loop: list[int] = []

    async def twice():
        loop.append(threading.get_ident())
        return [ahead.get("entities", "k") for _ in range(2)]

    with caplog.at_level(logging.WARNING, logger=ra.__name__):
        got = asyncio.run(twice())
    assert [g["kind"] for g in got] == ["object", "object"]
    assert threads and loop[0] not in threads, "the live fallback read on the loop"
    said = [r for r in caplog.records if "on the loop" in r.getMessage()]
    assert len(said) == 1, [r.getMessage() for r in said]
    assert "twice" in said[0].getMessage(), "the line names its stack"
    assert not drained, "live mode records nothing for the test check"


# ------------------------------------------------- (4) the whole spoken-up line


def test_the_spoken_up_line_takes_no_read_on_the_loop(
        store, rig, spoken, drained, monkeypatch):  # noqa: F811 - the 473 fixtures
    """Every read the read-ahead makes for `perform` (which runs outside
    `serving()`) is made on a thread that is not the loop's."""
    from brain.social import perform

    ahead, relay, answerer, clock = _ahead_rig(store, rig)
    at = _wall_now()
    _seed_last_seen(store, yaw_deg=SEEN_YAW, age_s=60.0, at=at)
    decision = _decision(store, at=at)
    made = _loop_calls(monkeypatch)
    loop: list[int] = []

    async def go():
        loop.append(threading.get_ident())
        return await perform.perform(decision, store=ahead, answerer=answerer,
                                     speech_enabled=True, now=at)

    out = asyncio.run(go())
    assert out["performed"] is True, out
    assert made, "the rig made no read through the read-ahead"
    on_loop = [(m, a) for t, m, a in made if t == loop[0]]
    assert not on_loop, f"read on the loop outside serving: {on_loop}"
    assert not drained, f"read on the loop outside serving at {list(drained)}"


# ------------------------------------------------- (5) and (6): the static walk


def _loop_calls(monkeypatch):
    """Every read the read-ahead makes, with its thread."""
    made: list[tuple[int, str, str]] = []
    real = ReadAhead._read

    def spy(self, method, *args, **kwargs):
        made.append((threading.get_ident(), method, repr(args[0])[:60] if args else ""))
        return real(self, method, *args, **kwargs)

    monkeypatch.setattr(ReadAhead, "_read", spy)
    return made


def test_a_look_at_a_thing_resolves_its_bearing_off_the_loop(tmp_path, monkeypatch,
                                                             drained):
    """`perform`'s direct path to `Answerer.initiate(look_at=)`: the thing's
    bearing (`look.glance_for`, an `entities` read) is resolved on a worker
    thread, and the glance is still the bearing glance at it."""
    import time as _time

    from brain.body.gaze_policy import is_bearing_glance
    from brain.social import bid as bid_mod
    from brain.social import moment as moment_mod
    from brain.social import perform, rows

    from tests.rules.test_452_the_room_gets_a_wordless_answer import _Hub, _Relay

    with Store.open(tmp_path / "hexapod.db") as handle:
        now = _time.time()
        handle.set("entities", "obj:shelf:1", {
            "kind": "object", "label": "shelf", "yaw": -0.6596, "frame": "head_camera",
            "last_seen": perception_views._iso(now), "confidence": 0.99, "source": "head"},
            writer="perception.objects")
        ahead = ReadAhead(handle)
        moment = moment_mod.Moment(handle, clock=lambda: now, wall=lambda: now)
        relay, hub = _Relay(), _Hub()
        ans = bid_mod.Answerer(ahead, moment, hub=hub, relay=relay, session_id="bench-521",
                               clock=lambda: now, wall=lambda: now)
        made = _loop_calls(monkeypatch)
        loop: list[int] = []
        decision = {"act": True, "rung": rows.RUNG_GLANCE, "who": None,
                    "source": "attention", "look_label": "shelf", "why": "act"}

        async def go():
            loop.append(threading.get_ident())
            return await perform.perform(decision, store=ahead, answerer=ans, now=now)

        out = asyncio.run(go())
    assert out["performed"] is True, out
    assert is_bearing_glance(relay.policies[-1]) and relay.policies[-1].label == "shelf"
    on_loop = [(m, a) for t, m, a in made if t == loop[0]]
    assert made and not on_loop, f"read on the loop outside serving: {on_loop}"


def test_the_moment_tasks_attention_spend_is_off_the_loop(store, monkeypatch, drained):
    """`MomentTask._perform` runs outside `serving()` too: the attention spend
    after a performed attention act (`attention.note_act`) reads the store."""
    from brain.social import moment as moment_mod
    from brain.social import perform, rows

    from mind import attention

    at = _wall_now()
    attention.add(store, "mug", 15.0, now=at, thought="the mug is new")
    ahead = ReadAhead(store)
    moment = moment_mod.Moment(store, clock=lambda: 1000.0, wall=lambda: at)
    gate = moment_mod.Gate(store, moment, clock=lambda: 1000.0, wall=lambda: at, rng=None)
    task = moment_mod.MomentTask(store, moment, gate=gate, clock=lambda: 1000.0)
    task._store = ahead

    async def performed(decision, **kw):
        return {"performed": True, "reason": "", "rung": decision.get("rung")}

    monkeypatch.setattr(perform, "perform", performed)
    made = _loop_calls(monkeypatch)
    loop: list[int] = []

    async def go():
        loop.append(threading.get_ident())
        return await task._perform({"act": True, "rung": rows.RUNG_GLANCE, "who": None,
                                    "source": "attention", "attention_target": "mug",
                                    "why": "act"})

    out = asyncio.run(go())
    assert out["performed"] is True, out
    assert made, "the spend made no read"
    on_loop = [(m, a) for t, m, a in made if t == loop[0]]
    assert not on_loop, f"read on the loop outside serving: {on_loop}"


def test_the_health_blocks_social_describe_reads_nothing_on_the_loop(store, monkeypatch,
                                                                     drained):
    """`Brain.health()` runs on the loop (`console/health.py`), and its social
    block is `MomentTask.describe()` over the read-ahead: `Moment.describe`
    read `state.mind.drives` there for `restless`. It publishes the level the
    last tick read instead."""
    from brain.social import moment as moment_mod
    from mind.common import write_state

    write_state(store, "mind.drives", {"levels": {"restless": 0.8}}, writer="test")
    ahead = ReadAhead(store)
    moment = moment_mod.Moment(ahead, clock=lambda: 1000.0, wall=_wall_now)
    gate = moment_mod.Gate(ahead, moment, clock=lambda: 1000.0, wall=_wall_now, rng=None)
    task = moment_mod.MomentTask(ahead, moment, gate=gate, clock=lambda: 1000.0)
    with ahead.serving():
        moment.tick(present=[])
    made = _loop_calls(monkeypatch)
    loop: list[int] = []

    async def go():
        loop.append(threading.get_ident())
        return task.describe()

    described = asyncio.run(go())
    on_loop = [(m, a) for t, m, a in made if t == loop[0]]
    assert not on_loop, f"read on the loop outside serving: {on_loop} {list(drained)}"
    assert described["moment"]["restless"] == pytest.approx(0.8), described["moment"]
