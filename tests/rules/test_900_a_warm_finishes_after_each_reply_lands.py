"""BRIEF 900: a warm finishes after each reply lands.

Read 899 (`bench/899/decomposition.txt`): on 353 of 676 of his turns no warm
had finished since the last reply, and the history rows past the cached head
cost a mean 278 uncached tokens against 34 when one had. The post-reply warm
(`Brain.per_turn_seal`, briefs 582/583) waited for the reply's last audio
chunk (`_defer_warm`), and his next turn -- p50 7.2 s after the reply landed --
dropped it; a reply that landed while the warm before it was in flight was
owed to a seal nobody ran.

The build: when a reply's rows are written (the store's `turns` hook,
`_on_turn_row`), the warm that covers them starts at once as ambient work
(`Brain.warm_landed`), keyed on the head it covers; his next turn aborts it
(`abort_ambient`) as before; a newer head supersedes an older one in flight,
and the same head is never warmed twice at once. No timer.

The engine here is 583's word-count model: a message costs its words, and
the cache holds whole `BLOCK`s of what a request shares with the warm before
it. DOUBLES ONLY, a real `Store` under tmp_path. Every arm was seen red on
the tree before 900.
"""

from __future__ import annotations

import asyncio
import time
import types

import pytest
from brain.context import history as history_mod
from brain.gateway import AmbientAborted, TextDelta, TurnRequest, UsageDelta
from brain.scheduler.hold import SpeechHold

from tests.conftest import OFFLINE_TIER_A
from tests.rules import test_583_the_tail_is_warm_before_he_speaks as t583
from tests.rules.live_state import no_live_state_dir  # noqa: F401

SESSION = t583.SESSION
INNER = "reachy-iv"
#: The fake engine's first token after a turn has the slot (its floor).
FLOOR_S = 0.05
#: How long a warm holds the slot when nothing aborts it.
WARM_HOLD_S = 3.0
#: The bound on "not delayed": the floor plus scheduling slack, a small
#: fraction of what waiting behind the warm would cost.
NOT_DELAYED_S = FLOOR_S + 0.25


@pytest.fixture
def store(tmp_path):
    with t583.Store.open(tmp_path / "bench-900.db") as s:
        yield s


class _Engine:
    """One slot, as the engine's prefill is one at a time. A warm (priority
    >= 1, the ambient registry's test) holds the slot until `gate` is set or
    `hold_s` passes, unless `abort_ambient` -- what `RunEngine.submit` calls
    the moment his voice turn is admitted -- stops it first. A turn takes the
    slot and gives its first token `FLOOR_S` later."""

    def __init__(self, *, hold_s: float = 0.0, gated: bool = False) -> None:
        self.hold_s = hold_s
        self.gate = asyncio.Event() if gated else None
        self.slot = asyncio.Lock()
        self.requests: list = []      # every request that reached the engine
        self.completed: list = []     # warm requests that ran to their end
        self.aborted: list = []
        self.aborts: list[str] = []
        self._abort: asyncio.Event | None = None

    def abort_ambient(self, *, tier: str = "a", reason: str = "voice",
                      consumer: str | None = None) -> list[str]:
        self.aborts.append(reason)
        ev = self._abort
        if ev is None or ev.is_set():
            return []
        ev.set()
        return ["warm"]

    def warms(self) -> list:
        return [r for r in self.requests if int(r.priority) >= 1]

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run(req)

    async def _run(self, req):
        if int(req.priority) < 1:
            async with self.slot:
                await asyncio.sleep(FLOOR_S)
                yield TextDelta(text="Yes.")
            return
        async with self.slot:
            ev = asyncio.Event()
            self._abort = ev
            stop = asyncio.ensure_future(ev.wait())
            done = asyncio.ensure_future(
                self.gate.wait() if self.gate is not None else asyncio.sleep(self.hold_s))
            try:
                await asyncio.wait({stop, done}, return_when=asyncio.FIRST_COMPLETED)
            finally:
                stop.cancel()
                done.cancel()
                self._abort = None
            if ev.is_set():
                self.aborted.append(req)
                raise AmbientAborted("warm aborted by his turn", tier="a",
                                     priority=int(req.priority), consumer="warm")
            self.completed.append(req)
            yield UsageDelta(prompt_tokens=17_400, cached_tokens=17_248, completion_tokens=3)


def _brain(store, monkeypatch, engine: _Engine, *, speaking: bool = True):
    """A per-turn brain on 583's assembler, its store hook armed (the real
    "a reply's rows were written" signal), and the reply's audio still
    streaming when `speaking` (the hold the old warm waited behind)."""
    from brain.app import Brain, Config

    brain = Brain(Config(prompts_root=str(t583.PROMPTS), tier_a_url=OFFLINE_TIER_A,
                         session_id=SESSION, history_reseal_min_s=30.0,
                         history_layout=history_mod.LAYOUT_PER_TURN,
                         history_fold_silence_s=0.0))
    brain.store = store
    brain.gateway = engine
    brain.assembler = t583.assembler(store)
    brain.aligned = brain.assembler.aligned
    monkeypatch.setattr(Brain, "prefix_token_counter", lambda self, specs=None: t583.stub_tokens)
    hold = SpeechHold()
    brain.scheduler = types.SimpleNamespace(speech_hold=hold)
    brain._arm_per_turn_seal()
    if speaking:
        hold.hold("audio")
    return brain, hold


def _flights(brain) -> list:
    return [t for _key, t in getattr(brain, "_landed_flights", {}).values()]


async def _settle(brain, timeout: float = 5.0) -> None:
    """Every seal and warm the hook started, finished."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        await asyncio.sleep(0)
        await asyncio.sleep(0.01)
        pending = [t for t in (brain._history_task, *_flights(brain))
                   if t is not None and not t.done()]
        if not pending:
            return
        await asyncio.wait(pending, timeout=max(0.01, end - time.monotonic()))
    raise AssertionError("a seal or warm did not finish")


async def _until(predicate, timeout: float = 2.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        await asyncio.sleep(0.01)
    return bool(predicate())


def _covers(req, said: str) -> bool:
    return {"role": "assistant", "content": said} in req.messages


@pytest.mark.asyncio
async def test_after_a_reply_his_next_turn_re_reads_only_his_words(store, monkeypatch):
    """The reply lands while its audio still streams and he speaks before the
    last chunk would have released a deferred warm: his turn's uncached
    history is the small figure (his message), not the reply's rows."""
    engine = _Engine()
    brain, _hold = _brain(store, monkeypatch, engine, speaking=False)
    t583.his(store, "r0", "who pressed that record")
    t583.answer(store, "r0", "It was pressed in California, at a small plant by the sea.")
    await _settle(brain)
    assert engine.completed, "precondition: a quiet reply is warmed"

    _hold.hold("audio")
    t583.his(store, "r1", "and the sleeve")
    t583.answer(store, "r1", "The sleeve was printed in Ohio.")
    await _settle(brain)

    words = "who printed the label"
    t583.his(store, "r2", words)
    built = brain.assembler.build(words, speaker="Ryan", session_id=SESSION)
    last_warm = engine.completed[-1]
    assert _covers(last_warm, "The sleeve was printed in Ohio."), (
        "no warm covering the reply finished before his next turn")
    assert t583.uncached(built, last_warm) == t583.message_tokens(built.messages[-1]), (
        "his turn re-read the reply's history rows")


@pytest.mark.asyncio
async def test_a_turn_arriving_mid_warm_is_not_delayed_by_it(store, monkeypatch):
    """The warm holds the engine for 3 s. His turn arrives while it is on the
    engine: the abort frees the slot and his first token comes at the floor."""
    engine = _Engine(hold_s=WARM_HOLD_S)
    brain, _hold = _brain(store, monkeypatch, engine)
    t583.his(store, "r1", "is the kitchen light on")
    t583.answer(store, "r1", "The kitchen light is off.")
    assert await _until(lambda: engine._abort is not None), (
        "no warm was on the engine after the reply landed")
    warm_requests = len(engine.warms())

    t0 = time.monotonic()
    assert engine.abort_ambient(tier="a", reason=f"voice:{SESSION}") == ["warm"]
    req = TurnRequest(tier="a", priority=0, deadline_s=10.0,
                      messages=[{"role": "user", "content": "hi"}],
                      tags={"consumer": "turn"})
    first = None
    async for delta in engine.stream_turn(req):
        if isinstance(delta, TextDelta):
            first = time.monotonic() - t0
            break
    assert first is not None
    assert first < NOT_DELAYED_S, f"his first token waited {first * 1000:.0f} ms"
    await _settle(brain)
    assert len(engine.aborted) == 1
    assert len(engine.warms()) == warm_requests, "the aborted warm was sent again"
    assert not engine.completed, "an aborted warm completed"


@pytest.mark.asyncio
async def test_two_replies_in_quick_succession_make_one_warm_for_the_later_head(
        store, monkeypatch):
    engine = _Engine(gated=True)
    brain, _hold = _brain(store, monkeypatch, engine)
    t583.his(store, "r1", "is the kitchen light on")
    t583.answer(store, "r1", "The kitchen light is off.")
    assert await _until(lambda: engine._abort is not None), (
        "no warm was on the engine after the first reply landed")
    first = engine.warms()[-1]
    assert _covers(first, "The kitchen light is off.")

    store.append("turns", {"session_id": SESSION, "role": "assistant",
                           "text": "And the hall light is on.", "run_id": "r2"},
                 writer="test")
    assert await _until(lambda: len(engine.warms()) >= 2
                        and _covers(engine.warms()[-1], "And the hall light is on.")), (
        "the later head's warm did not start while the earlier one was in flight")
    sent = len(engine.requests)
    # The same head signalled again while its warm is in flight: no second warm.
    brain._schedule_per_turn_seal(SESSION)
    await asyncio.sleep(0.1)
    assert len(engine.requests) == sent, "a second warm for the same rows"

    engine.gate.set()
    await _settle(brain)
    assert engine.completed, "no warm finished"
    assert all(_covers(r, "And the hall light is on.") for r in engine.completed), (
        "a warm of the earlier head ran to its end beside the later one")
    assert len(engine.completed) <= brain.config.prefix_warm_max_passes, (
        "more than one warm's passes completed")


@pytest.mark.asyncio
async def test_an_unprompted_line_is_warmed_at_once_too(store, monkeypatch):
    engine = _Engine()
    brain, _hold = _brain(store, monkeypatch, engine)
    store.append("turns", {"session_id": SESSION, "role": "user", "text": "(the directive)",
                           "source": "presence", "run_id": "u1"}, writer="test")
    store.append("turns", {"session_id": SESSION, "role": "assistant",
                           "text": "Welcome back.", "run_id": "u1"}, writer="test")
    await _settle(brain)
    assert engine.completed and _covers(engine.completed[-1], "Welcome back."), (
        "the unprompted line's warm waited for its last audio chunk")


@pytest.mark.asyncio
async def test_an_inner_turn_is_left_out(store, monkeypatch):
    """LEFT OUT, and why: an inner turn's rows are on `reachy-iv`, which holds
    no tail (`NO_TAIL_SESSIONS`) and is not in his prompt, so a warm after it
    covers none of his next turn's bytes; and brief 665 measured the inner
    voice's bursts evicting his prefix, so a warm of its own prefix started
    at once would add to that. Its seal keeps the deferred warm."""
    assert INNER in history_mod.NO_TAIL_SESSIONS
    engine = _Engine()
    brain, _hold = _brain(store, monkeypatch, engine)
    store.append("turns", {"session_id": INNER, "role": "user", "text": "(a thought)",
                           "source": "inner_life", "run_id": "i1"}, writer="test")
    store.append("turns", {"session_id": INNER, "role": "assistant",
                           "text": "He seemed tired.", "run_id": "i1"}, writer="test")
    await _settle(brain)
    assert not engine.requests, "an inner turn's warm went out while the reply spoke"
    assert not getattr(brain, "_landed_flights", {}), "an inner turn took the landed warm"
