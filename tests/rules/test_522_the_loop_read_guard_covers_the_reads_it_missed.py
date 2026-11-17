"""BRIEF 522: the loop-read guard covers the reads it missed.

521 put a door on `ReadAhead._read` (`get`, `query`, `read`): on the loop
thread outside `serving()` it raises under test and reads on a thread live.
The boot after 521 logged it once (`_lifespan` -> `MomentTask.describe` ->
`Moment._restless_level`), and three kinds of read never met it:

(1) The boot's `describe` takes no store read on the loop: the moment reads
    its restless level in its constructor (built on a worker thread).
(2) A read the front hands out through `__getattr__` (`read_sql`, `reading`,
    `pragma`, `current_session_id`, `schema_version`) meets the same door:
    raised under test on the loop, read on a thread live.
(3) The worth decider reads through the social read-ahead (the app binds it
    there), and its reads on `perform`'s path -- the scene row in `ask`, the
    agenda in a consumed `drop` -- are taken on a worker thread.
(4) `/health`'s last-bid blocks read through the social read-ahead, so a read
    of them on the loop meets the door; the console takes them on a thread
    (`Brain.read_social_store_health`) before `brain.health()`.

Every assertion is about the thread a read ran on, never a duration.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import types

import pytest
from brain.store import Store
from brain.store import read_ahead as ra
from brain.store.read_ahead import ReadAhead


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture()
def drained():
    """The loop reads a test provokes on purpose, kept out of the suite's
    autouse check (`tests/conftest.py`)."""
    ra.LOOP_READS.clear()
    yield ra.LOOP_READS
    ra.LOOP_READS.clear()


def _reads_by_thread(monkeypatch, cls=Store, names=("get", "query", "read_sql")):
    """Every read the STORE itself makes, with the thread it ran on."""
    made: list[tuple[int, str]] = []
    for name in names:
        real = getattr(cls, name)

        def spy(self, *args, _real=real, _name=name, **kwargs):
            made.append((threading.get_ident(), _name))
            return _real(self, *args, **kwargs)

        monkeypatch.setattr(cls, name, spy)
    return made


# ------------------------------------------------------- (1) the boot's describe


def test_the_boots_describe_reads_nothing_on_the_loop(store, monkeypatch, drained):
    """The app builds the moment on a worker thread, then logs
    `social moment: attached (describe())` on the loop before any tick."""
    from brain.social import moment as moment_mod
    from mind.common import write_state

    from tests.rules.test_521_no_store_read_on_the_loop_outside_the_read_ahead import (
        _wall_now,
    )

    write_state(store, "mind.drives", {"levels": {"restless": 0.8}}, writer="test")
    ahead = ReadAhead(store)
    made = _reads_by_thread(monkeypatch)
    loop: list[int] = []

    def build():
        moment = moment_mod.Moment(ahead, clock=lambda: 1000.0, wall=_wall_now)
        gate = moment_mod.Gate(ahead, moment, clock=lambda: 1000.0, wall=_wall_now,
                               rng=None)
        return moment_mod.MomentTask(ahead, moment, gate=gate, clock=lambda: 1000.0)

    async def boot():
        loop.append(threading.get_ident())
        task = await asyncio.to_thread(build)
        return task.describe()

    described = asyncio.run(boot())
    on_loop = [name for t, name in made if t == loop[0]]
    assert not on_loop and not drained, f"the boot read on the loop: {on_loop} {list(drained)}"
    assert described["moment"]["restless"] == pytest.approx(0.8), described["moment"]


# ----------------------------------------------- (2) the reads `__getattr__` hands


_GETATTR_READS = {
    "read_sql": lambda a: a.read_sql("SELECT COUNT(*) FROM turns"),
    "pragma": lambda a: a.pragma("user_version"),
    "current_session_id": lambda a: a.current_session_id(),
    "schema_version": lambda a: a.schema_version,
    "reading": lambda a: _read_in_block(a),
}


def _read_in_block(a):
    with a.reading() as conn:
        return conn.execute("SELECT 1").fetchall()


@pytest.mark.parametrize("name", sorted(_GETATTR_READS))
def test_a_getattr_read_on_the_loop_outside_serving_raises_under_test(
        store, drained, name):
    ahead = ReadAhead(store)
    take = _GETATTR_READS[name]

    async def on_loop():
        return take(ahead)

    raised: BaseException | None = None
    try:
        asyncio.run(on_loop())
    except Exception as exc:  # noqa: BLE001 - the door's own raise, named below
        raised = exc
    assert type(raised).__name__ == "ReadOnTheLoop", f"{name} did not raise: {raised!r}"
    assert drained and name in drained[0], list(drained)
    drained.clear()

    async def off_loop():
        return await asyncio.to_thread(take, ahead)

    asyncio.run(off_loop())
    take(ahead)

    async def served():
        with ahead.serving():
            return take(ahead)

    asyncio.run(served())
    assert not drained, list(drained)


def test_live_a_getattr_read_on_the_loop_is_taken_on_a_thread(
        store, drained, monkeypatch, caplog):
    monkeypatch.setattr(ra, "STRICT", False)
    monkeypatch.setattr(ra, "_SAID_SITES", set())
    ahead = ReadAhead(store)
    made = _reads_by_thread(monkeypatch, names=("read_sql",))
    loop: list[int] = []

    async def twice():
        loop.append(threading.get_ident())
        return [ahead.read_sql("SELECT 7 AS n")[0]["n"] for _ in range(2)]

    with caplog.at_level(logging.WARNING, logger=ra.__name__):
        got = asyncio.run(twice())
    assert got == [7, 7]
    assert made and all(t != loop[0] for t, _ in made), "the live read ran on the loop"
    said = [r.getMessage() for r in caplog.records if "on the loop" in r.getMessage()]
    assert len(said) == 1 and "twice" in said[0], said
    assert not drained


# ------------------------------------------------------------ (3) the deciders


def test_the_app_binds_the_deciders_over_the_social_read_ahead(store):
    from brain.app import Brain
    from brain.social import moment as moment_mod

    ahead = ReadAhead(store)
    moment = moment_mod.Moment(store, clock=lambda: 1000.0, wall=lambda: 1.0)
    task = moment_mod.MomentTask(store, moment, clock=lambda: 1000.0)
    fake = types.SimpleNamespace(store=store, social_store=ahead, social_moment=moment,
                                 _decision_env=staticmethod(lambda n, d="": d))
    Brain._bind_social_deciders(fake, task)
    assert task._decider._store is ahead
    assert task._response_decider._store is ahead


def test_a_consumed_drop_on_performs_path_reads_nothing_on_the_loop(
        store, monkeypatch, drained):
    """`ask` reads the scene row and a consumed `drop` reads the agenda; both
    run in `perform`, on the loop outside `serving()`."""
    from brain.social import perform as perform_mod

    from mind import agenda
    from tests.rules.test_social_decide_worth import (
        BASE_WALL,
        SESSION,
        _agenda_decision,
        _client,
        _decider,
        _scene,
        _SubmitEngine,
    )

    _scene(store)
    decision, _task, moment = _agenda_decision(store)
    client, _opener = _client(probs={"raise": 0.02, "hold": 0.03, "drop": 0.95})
    decider = _decider(ReadAhead(store), moment, client=client)
    engine = _SubmitEngine(store, "I keep thinking about that tap.")
    made = _reads_by_thread(monkeypatch)
    loop: list[int] = []

    async def go():
        loop.append(threading.get_ident())
        return await perform_mod.perform(decision, store=store, engine=engine,
                                         speech_enabled=True, tts_ok=lambda: True,
                                         session_id=SESSION, opening="op1",
                                         decider=decider, now=BASE_WALL)

    out = asyncio.run(go())
    assert not drained, f"a decider read on the loop: {list(drained)}"
    assert out["reason"] == perform_mod.REFUSAL_WORTH_DROP, out
    assert decider.dropped == 1
    assert agenda.spent_today(agenda.load(store), decision["agenda_id"], now=BASE_WALL)
    assert made, "the decider made no read"


# --------------------------------------------------------- (4) /health's last bid


def _health_brain(store):
    from brain.app import Brain

    fake = types.SimpleNamespace(store=store, social_store=ReadAhead(store),
                                 social_moment_task=None, gates=None)
    fake._addressing_health = dict
    fake._decision_health = dict
    fake._addressed_shadow_health = dict
    fake._last_bid_health = lambda: Brain._last_bid_health(fake)
    return fake


def test_the_last_bid_health_read_on_the_loop_meets_the_door(store, drained):
    from brain.app import Brain

    fake = _health_brain(store)

    async def on_loop():
        return Brain.social_health(fake)

    asyncio.run(on_loop())
    assert drained and any("last_bid" in r or "state" in r for r in drained), list(drained)


def test_the_last_bid_health_is_read_off_the_loop_and_published(
        store, monkeypatch, drained):
    from brain.app import Brain
    from brain.social import last_bid

    fake = _health_brain(store)
    made = _reads_by_thread(monkeypatch)
    loop: list[int] = []

    async def health():
        loop.append(threading.get_ident())
        await asyncio.to_thread(Brain.read_social_store_health, fake)
        return Brain.social_health(fake)

    got = asyncio.run(health())
    assert not drained, list(drained)
    assert made and all(t != loop[0] for t, _ in made), "a last-bid read ran on the loop"
    assert tuple(got["last_bid"]) == last_bid.HEALTH_FIELDS
    assert "error" not in got["last_bid"] and "error" not in got["last_bid_cause"], got


def test_the_console_takes_the_social_store_reads_on_a_thread(store):
    from brain.console.health import HealthMonitor

    seen: list[tuple[str, int]] = []

    class _Brain:
        def read_social_store_health(self):
            seen.append(("reads", threading.get_ident()))

        def health(self):
            seen.append(("health", threading.get_ident()))
            return {}

    loop: list[int] = []

    async def go():
        loop.append(threading.get_ident())
        return await HealthMonitor(brain=_Brain(), units=(), engines=()).health()

    asyncio.run(go())
    assert [s for s, _ in seen] == ["reads", "health"], seen
    assert seen[0][1] != loop[0], "the social store reads ran on the loop"
    assert seen[1][1] == loop[0]
