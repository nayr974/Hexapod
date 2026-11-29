"""BRIEF 618: a store read does not hold the loop.

Live 2026-11-24 16:13:59Z the loop watch held the loop 257 ms in
`store.query` under `residents.read_curiosities` <- `curiosity.open_rows` <-
`topics.live` <- `mind_say`'s `due_for`: the path that decides whether the
robot speaks up, so it runs exactly when a reply may be about to start. The
same read reached the loop through the scene tick's bind (`bind_event`), and
616's `loop.reply_hold` rows named the assembly's live-block reads
(`own_line.ended_after`, `LiveBlockSource._state`) inside replies.

Each read is now awaited on a worker thread through the store's read
connections, or (`state.rest`) answered from its sole writer's memory:

* `SayTask.tick` -- every read (the rest row, the roster, the agenda, the
  live topics, `asked_due`, the context, the item's filing) off the loop;
* `InnerLife._scene_tick` -- `bind_event` on a worker thread, its curiosity
  note a compare-and-set so a write from the loop between is kept;
* `RunEngine` -- `ContextAssembler.take_ahead` awaited before each build, the
  live blocks rendered from it;
* `RestScalar.rest_row` -- `state.rest` as `save`/`load` last left it.

THE PROBE IS A HAND-OFF, NOT A DURATION. The slow store double's curiosity
read blocks until a coroutine on the loop releases it: on a worker thread the
coroutine runs and releases it; on the loop's own thread nothing else can run,
so the read waits out its bound and records that the loop never ticked. No
sleep is measured and no log is raced. Every instant is the store's own stamp.
"""

from __future__ import annotations

import asyncio
import threading
import types
from typing import Any

import pytest
from brain.mind_loop import inner_life as il
from brain.mind_loop import say as say_task
from brain.store import Store
from brain.turn import ManualClock
from brain.turn.gates import GateConfig, RestScalar
from mind.common import epoch

from mind import agenda, residents
from tests.contract.test_490_periodic_ticks_hold_no_loop import ReadSpy
from tests.rules import test_364_what_it_wants_to_say_is_deliberated as t364
from tests.rules import test_380_a_scene_event_reaches_the_mind as t380
from tests.rules.live_state import no_live_state_dir  # noqa: F401

#: How long the double's read waits for the loop before it records that the
#: loop never ticked. A bound on the FAILING path only: a passing arm is
#: released by the probe at its first tick.
RELEASE_WAIT_S = 10.0


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-618.db") as handle:
        yield handle


class SlowCuriosities:
    """The real store, whose `curiosity.*` read blocks until the loop ticks."""

    def __init__(self, store: Any) -> None:
        self._store = store
        self.entered = threading.Event()
        self.released = threading.Event()
        #: One entry per curiosity read: did the loop tick while it waited?
        self.ticked: list[bool] = []

    def query(self, table: str, where: dict | None = None, *args: Any, **kwargs: Any) -> Any:
        key = (where or {}).get("key")
        if table == "state" and isinstance(key, dict) and \
                str(key.get("like") or "").startswith(residents.CURIOSITY_PREFIX):
            self.entered.set()
            self.ticked.append(self.released.wait(RELEASE_WAIT_S))
        return self._store.query(table, where, *args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._store, name)


async def probed(slow: SlowCuriosities, work: Any) -> Any:
    """Run `work` with a loop probe beside it that releases the read."""
    done = False

    async def probe() -> None:
        while not done:
            if slow.entered.is_set():
                slow.released.set()
            await asyncio.sleep(0.001)

    task = asyncio.create_task(probe())
    try:
        return await work
    finally:
        done = True
        await task


def seed_curiosity(store: Any, question: str, *, now: float) -> str:
    key = residents.curiosity_key(question)
    store.set("state", key, {"json": {"question": question, "status": "open",
                                      "salience": 0.8, "at": now}},
              writer="test.618")
    return key


# ----------------------------------------------- the loop probe (the brief's 1)


@pytest.mark.asyncio
async def test_a_loop_probe_ticks_during_mind_says_curiosity_read(store):
    now = t364.anchor(store)
    t364.seed_room(store, now)
    t364.moment(store, now)
    seed_curiosity(store, "what the blue mug is for", now=now)
    slow = SlowCuriosities(store)
    task, _sent = t364.build(slow, now, t364.one())

    out = await probed(slow, task.tick())

    assert out["outcome"] == "item", out
    assert slow.ticked, "the tick never read the curiosities"
    assert all(slow.ticked), f"the loop did not tick during the read: {slow.ticked}"


@pytest.mark.asyncio
async def test_a_loop_probe_ticks_during_the_scene_binds_curiosity_read(store, monkeypatch):
    now = t380.seeded_now(store)
    key = seed_curiosity(store, "why he keeps the blue mug overhead", now=now)
    slow = SlowCuriosities(store)
    box = [now]
    _loop, faculty, _gw = t380.bench(slow, box, "THOUGHT nothing")
    #: the scene tick alone: no pass is chosen, so nothing but the bind reads
    monkeypatch.setattr(il, "choose_trigger", lambda *a, **k: None)
    t380.strong(store, now - 2.0, text="lifts the blue mug overhead", name="Ryan")

    await probed(slow, faculty.run())

    assert slow.ticked, "the scene tick never read the curiosities"
    assert all(slow.ticked), f"the loop did not tick during the read: {slow.ticked}"
    notes = (store.get("state", key) or {})["json"].get(il.BIND_FIELD) or []
    assert len(notes) == 1, "the bind did not land"


# ------------------------------------- the value served from memory (the 2)


def test_the_rest_row_served_from_memory_equals_the_stores_after_each_save(store):
    scalar = RestScalar(GateConfig(), ManualClock())
    assert scalar.rest_row() is None, "nothing saved, nothing held"
    scalar.save(store)
    assert scalar.rest_row() == store.get("state", "rest")["json"]
    scalar.resting, scalar.w = True, 0.125
    scalar.save(store)
    held = scalar.rest_row()
    assert held == store.get("state", "rest")["json"]
    assert held["resting"] is True and held["w"] == 0.125
    #: a copy: a caller's edit is not the scalar's row
    held["resting"] = False
    assert scalar.rest_row() == store.get("state", "rest")["json"]
    #: and a scalar built after a restart holds the row it restored from
    again = RestScalar(GateConfig(), ManualClock())
    again.load(store)
    assert again.rest_row() == store.get("state", "rest")["json"]


@pytest.mark.asyncio
async def test_mind_say_reads_resting_from_the_rest_scalar_and_not_the_store(store):
    scalar = RestScalar(GateConfig(), ManualClock())
    scalar.resting = True
    scalar.save(store)
    stamp = epoch(store.get("state", "rest")["json"]["ts"])
    assert stamp is not None
    spy = ReadSpy(store)
    task, sent = t364.build(spy, stamp, t364.one())
    task.mind.rest_row = scalar.rest_row  # `MindLoop`'s door, as `app.py` binds it

    out = await task.tick()

    assert out == {"status": "not asked", "why": say_task.NOT_RESTING}, out
    assert spy.reads == [], f"the rest row was read from the store: {spy.reads}"
    assert sent == []
    #: the row it answered from is the one the store holds
    assert scalar.rest_row() == store.get("state", "rest")["json"]


# ------------------------------- no synchronous store call (the brief's 3)


@pytest.mark.asyncio
async def test_the_deciders_whole_tick_reads_nothing_on_the_loop(store):
    """An item asked for and filed: every read the tick makes, made off the
    loop. A NEW synchronous read anywhere on this path fails here."""
    now = t364.anchor(store)
    t364.seed_room(store, now)
    t364.moment(store, now)
    seed_curiosity(store, "what the blue mug is for", now=now)
    spy = ReadSpy(store)
    task, sent = t364.build(spy, now, t364.one())

    out = await task.tick()

    assert out["outcome"] == "item", out
    assert len(sent) == 1
    assert {"get", "query"} <= set(spy.reads), spy.reads
    assert not spy.on_loop, "a store read ran on the loop thread:\n" + "\n".join(spy.on_loop)


@pytest.mark.asyncio
async def test_the_deciders_due_refusal_reads_nothing_on_the_loop(store):
    """The tick that stops at a raisable item (`due_for`, `topics.live`)."""
    now = t364.anchor(store)
    t364.seed_room(store, now)
    agenda.offer(store, agenda.Item(subject="the landlord's visit", origin="ritual",
                                    target="id:Ryan"), now=now)
    spy = ReadSpy(store)
    task, sent = t364.build(spy, now, t364.one())

    out = await task.tick()

    assert out.get("why") == say_task.NOT_DUE, out
    assert sent == []
    assert spy.reads, "the tick read nothing at all"
    assert not spy.on_loop, "a store read ran on the loop thread:\n" + "\n".join(spy.on_loop)


def test_a_build_served_ahead_reads_no_live_row_on_the_loop_and_is_the_same_prompt(store):
    """The reply's live blocks: `take_ahead` on a worker thread, then the build
    reads none of their rows and renders the same messages."""
    from brain.context.assembly import ContextAssembler, LiveBlockSource
    from brain.social import own_line

    now = t364.anchor(store)
    t364.seed_room(store, now)
    store.set("state", own_line.STATE_KEY, {"json": {
        "said": "I found out what the sticker means", "session_id": "reachy",
        "at": now - 30.0}}, writer="test.618")

    def tokens(text: str) -> int:
        return len(text.split())

    spy = ReadSpy(store, armed=False)
    asm = ContextAssembler(t364.REPO / "prompts", count_tokens=tokens, block=1600,
                           live=LiveBlockSource(spy, count_tokens=tokens))
    asm.align(tokens)
    live = asm.build("what is it", session_id="reachy", now=now).messages

    async def turn() -> list[dict[str, Any]]:
        ahead = await asyncio.to_thread(asm.take_ahead, "reachy")
        spy.arm()
        return asm.build("what is it", session_id="reachy", now=now, ahead=ahead).messages

    served = asyncio.run(turn())

    assert served == live, "the prompt served ahead is not the prompt read live"
    assert spy.reads == [], f"the build read on the loop: {spy.on_loop}"


# ---------------------------------------- nothing lost (the bind's write)


def test_a_write_between_the_binds_read_and_its_write_is_kept(store):
    now = t380.seeded_now(store)
    key = seed_curiosity(store, "why he keeps the blue mug overhead", now=now)
    ev = types.SimpleNamespace(text="Ryan lifts the blue mug overhead", actor="Ryan",
                               ledger_id=7, id="sev_7")

    class Interleaved:
        """The real store; the first read of the row lets another writer in."""

        def __init__(self, inner: Any) -> None:
            self._inner, self.first = inner, True

        def get(self, table: str, k: str) -> Any:
            got = self._inner.get(table, k)
            if table == "state" and k == key and self.first:
                self.first = False
                row = dict(got["json"])
                row["salience"] = 0.95
                self._inner.set("state", key, {"json": row}, writer="test.618.other")
            return got

        def __getattr__(self, name: str) -> Any:
            return getattr(self._inner, name)

    bound = il.bind_event(Interleaved(store), ev, now=now)

    assert ("curiosity", key) in bound, bound
    row = store.get("state", key)["json"]
    assert row["salience"] == 0.95, "the other writer's update was lost"
    assert [n["ledger_id"] for n in row.get(il.BIND_FIELD) or []] == [7]



@pytest.mark.asyncio
async def test_a_turn_through_the_engine_reads_no_live_row_on_the_loop(store):
    """`RunEngine` awaits `take_ahead` before it builds the turn's messages, so
    the live source's every read is on a worker thread."""
    from brain.context.assembly import ContextAssembler, LiveBlockSource
    from brain.turn import RunEngine, Turn

    now = t364.anchor(store)
    t364.seed_room(store, now)

    def tokens(text: str) -> int:
        return len(text.split())

    spy = ReadSpy(store)
    asm = ContextAssembler(t364.REPO / "prompts", count_tokens=tokens, block=1600,
                           live=LiveBlockSource(spy, count_tokens=tokens))
    asm.align(tokens)
    gateway = t380.ScriptedPass("It is a mug.")
    engine = RunEngine(store=store, gateway=gateway, broadcast=lambda s, f: None,
                       clock=ManualClock(1000.0), merge_window_s=0.0, assembler=asm)

    await engine.submit(Turn(text="what is it", trigger="voice"))
    await engine.settle()

    assert gateway.requests, "the turn never reached the gateway"
    assert {"get", "query"} <= set(spy.reads), spy.reads
    assert not spy.on_loop, "a live-block read ran on the loop thread:\n" + "\n".join(
        spy.on_loop)
