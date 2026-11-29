"""BRIEF 665: his answer to its bid is as fast as any turn.

The read (14 days, gx10-1): the bid does not break his prefix; the inner
voice's passes EVICTED it. The engine (vLLM, `--mamba-cache-mode align`) keeps
one 508-block pool of 1,600-token blocks for one attention and three Mamba
groups, evicts least-recently-used, and has no pin; so his prefix stays only
by being the most recently used. Three things stopped that:

* `PeriodicWarm.hold()` counted runs on EVERY session, so the warm of his
  prefix stopped for the whole of an inner-voice burst;
* the bid's audio deferred the warm (`Brain._defer_warm`) and his onset then
  dropped it;
* every step of an inner-voice run re-rendered the tail ahead of its tool
  messages, so each step re-prefilled everything after the seal (on
  `reachy-iv`, 1,354 later steps cached exactly the first step's 30,400 /
  32,000 / 33,600 while the prompt grew to 64k).

And (c): a first call cut at its first clause has no `cached_tokens` (637 of
1,092), so the derived uncached is written beside the null.
"""

from __future__ import annotations

import asyncio
import os
import pathlib
from types import SimpleNamespace

import pytest
from brain.app import WARM_PRIORITY, Brain, Config
from brain.context import ContextAssembler, HistorySource
from brain.context.warm_loop import (
    HELD_RUN_IN_FLIGHT,
    PREFIX_WARM_PERIOD_S,
    TRIGGER_BID,
    TRIGGER_BURST_END,
    TRIGGER_PERIODIC,
    PeriodicWarm,
)
from brain.gateway import (
    AMBIENT_PRIORITY,
    HOLD_EXEMPT_TAG,
    HOLD_EXEMPT_TURN_PATH,
    INNER_LIFE_WIRE_PRIORITY,
    TextDelta,
    ToolCallDelta,
    UsageDelta,
)
from brain.gateway.gateway import _with_derived_uncached, derived_uncached
from brain.gateway.ledger import LedgerRow
from brain.row_keys import (
    UNCACHED_DERIVED,
    UNCACHED_DERIVED_FROM,
    UNCACHED_DERIVED_TTFT,
    WARM_TRIGGER,
)
from brain.store import Store
from brain.tools import Tool, ToolRegistry
from brain.turn import ManualClock, RunEngine, Turn

from tests.conftest import OFFLINE_TIER_A
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
SESSION = "reachy"
IV = "reachy-iv"


def stub_tokens(text: str) -> int:
    """`tests/rules/test_history.py`'s stub: words / 0.75."""
    return int(round(len(text.split()) / 0.75))


@pytest.fixture()
def store(tmp_path):
    st = Store.open(tmp_path / "hexapod.db")
    yield st
    st.close()


# =====================================================================
# the warm loop's doubles (`tests/test_prefix_warm_periodic.py`'s shapes)
# =====================================================================


class Clock:
    def __init__(self, at: float = 1_000.0) -> None:
        self.at = at

    def __call__(self) -> float:
        return self.at

    def advance(self, s: float) -> None:
        self.at += s


class Engine:
    def __init__(self) -> None:
        self.active: dict[str, str | None] = {}

    def sessions(self):
        return tuple(self.active)

    def active_run_id(self, s):
        return self.active.get(s)

    def queued_run_id(self, s):
        return None


class WarmBrain:
    """The loop's view of `Brain`. `gate`, when set, holds each warm open until
    the test releases it, so a test can see what waits on the warm."""

    def __init__(self, clock: Clock) -> None:
        self.clock = clock
        self.ready = True
        self.engine = Engine()
        self.config = SimpleNamespace(tier_a_url="", session_id=SESSION)
        self._warm_last_at: float | None = None
        self.kwargs: list[dict] = []
        self.gate: asyncio.Event | None = None
        self.finished = 0

    async def warm_prefix(self, session_id=None, **kw):
        self.kwargs.append(kw)
        if self.gate is not None:
            await self.gate.wait()
        self._warm_last_at = self.clock()
        self.finished += 1
        return {"ran": True, "ok": True, "ms": 256, "prompt_tokens": 28_817,
                "cached_tokens": 28_800}


async def until(cond, tries: int = 500) -> None:
    """Yield to the loop until `cond()` (a warm's counter read hops threads)."""
    for _ in range(tries):
        if cond():
            return
        await asyncio.sleep(0.002)


# =====================================================================
# (b) hold() counts his session only
# =====================================================================


@pytest.mark.asyncio
async def test_an_inner_voice_run_never_stops_the_warm_of_his_prefix():
    clock = Clock()
    brain = WarmBrain(clock)
    loop = PeriodicWarm(brain, period_s=60.0, clock=clock)
    clock.advance(1_000)

    # The inner voice is mid-burst: the warm of HIS prefix goes ahead.
    brain.engine.active[IV] = "iv-run"
    assert loop.hold() is None
    assert await loop.tick() is not None
    assert len(brain.kwargs) == 1

    # His own run in flight still holds it: its prefill is on his prefix.
    brain.engine.active[SESSION] = "his-run"
    clock.advance(1_000)
    assert loop.hold() == HELD_RUN_IN_FLIGHT
    assert await loop.tick() is None
    assert len(brain.kwargs) == 1


def test_the_period_is_sixty_seconds():
    assert PREFIX_WARM_PERIOD_S == 60.0
    assert Config.from_env({}).prefix_warm_period_s == 60.0


# =====================================================================
# (b) a warm when a burst ends, inside the interval
# =====================================================================


@pytest.mark.asyncio
async def test_a_warm_starts_when_a_burst_of_inner_voice_passes_ends():
    clock = Clock()
    brain = WarmBrain(clock)
    loop = PeriodicWarm(brain, period_s=60.0, clock=clock)
    clock.advance(1_000)
    assert await loop.tick() is not None          # a periodic warm at t
    assert brain.finished == 1

    brain.engine.active[IV] = "iv-run"            # the burst
    clock.advance(10)
    assert await loop.tick() is None              # inside the interval
    clock.advance(10)
    brain.engine.active[IV] = None                # the burst ends at t+20
    row = await loop.tick()
    assert row is not None, "the burst's end must warm his prefix, interval or not"
    assert row[WARM_TRIGGER] == TRIGGER_BURST_END
    assert brain.finished == 2

    # And only once: the next quiet tick inside the interval does nothing.
    clock.advance(5)
    assert await loop.tick() is None
    assert loop.triggers == {TRIGGER_PERIODIC: 1, TRIGGER_BURST_END: 1}


# =====================================================================
# (b) a warm when the decider chooses to bid, and the bid waits for it
# =====================================================================


@pytest.mark.asyncio
async def test_restore_warms_now_and_returns_when_the_warm_has_finished():
    clock = Clock()
    brain = WarmBrain(clock)
    loop = PeriodicWarm(brain, period_s=60.0, clock=clock)
    brain._warm_last_at = clock()                 # just warmed: inside the interval
    brain.gate = asyncio.Event()

    task = asyncio.create_task(loop.restore(TRIGGER_BID))
    await until(lambda: brain.kwargs)
    assert len(brain.kwargs) == 1, "the bid's warm is sent at once"
    assert not task.done(), "restore must not return before the warm finishes"
    brain.gate.set()
    row = await task
    assert row is not None and row[WARM_TRIGGER] == TRIGGER_BID
    assert brain.finished == 1

    # His own run in flight: nothing is sent and the bid does not wait.
    brain.engine.active[SESSION] = "his-run"
    brain.gate = None
    assert await loop.restore(TRIGGER_BID) is None
    assert len(brain.kwargs) == 1


@pytest.mark.asyncio
async def test_a_bid_spoken_or_wordless_goes_out_once_the_warm_has_finished(store):
    from brain.social import perform as perform_mod
    from brain.social import rows

    order: list[str] = []
    gate = asyncio.Event()

    async def restore():
        order.append("warm sent")
        await gate.wait()
        order.append("warm finished")

    class Answerer:
        def initiate(self, **kw):
            order.append(f"bid rung {kw['rung']}")
            return {"delivered": True}

    wordless = min(r for r in rows.BUILT_RUNGS if r not in
                   (rows.RUNG_WORDS, rows.RUNG_OPEN, rows.RUNG_MULL))
    task = asyncio.create_task(perform_mod.perform(
        {"act": True, "rung": wordless, "why": "x"}, store=store,
        answerer=Answerer(), restore=restore))
    await until(lambda: order)
    await asyncio.sleep(0.2)                      # real time for every thread hop
    assert order == ["warm sent"], order
    gate.set()
    await task
    assert order == ["warm sent", "warm finished", f"bid rung {wordless}"], order

    # A spoken bid waits the same way: nothing reaches the engine first.
    order.clear()
    gate.clear()
    submitted: list = []

    class Eng:
        async def submit(self, turn):
            submitted.append(turn)
            return None, "busy"

    task = asyncio.create_task(perform_mod.perform(
        {"act": True, "rung": rows.RUNG_WORDS, "why": "x"}, store=store,
        engine=Eng(), speech_enabled=True, restore=restore))
    await until(lambda: order)
    await asyncio.sleep(0.2)
    assert order == ["warm sent"] and submitted == [], (order, submitted)
    gate.set()
    await task
    assert order[:2] == ["warm sent", "warm finished"]


@pytest.mark.asyncio
async def test_a_mull_is_not_a_bid_and_does_not_wait():
    from brain.social import perform as perform_mod
    from brain.social import rows

    called: list = []

    async def restore():
        called.append(1)

    await perform_mod.perform({"act": True, "rung": rows.RUNG_MULL}, store=None,
                              restore=restore)
    assert called == []


# =====================================================================
# (b) the bid's audio does not defer the warm
# =====================================================================


class WarmGateway:
    def __init__(self) -> None:
        self.requests: list = []
        self.block: asyncio.Event | None = None

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run()

    async def _run(self):
        if self.block is not None:
            await self.block.wait()
        yield UsageDelta(prompt_tokens=14_407, cached_tokens=14_400, completion_tokens=3)


def brain_with(gateway, store=None) -> Brain:
    brain = Brain(Config(prompts_root=str(PROMPTS), tier_a_url=OFFLINE_TIER_A,
                         session_id=SESSION))
    brain.assembler = ContextAssembler(
        PROMPTS, count_tokens=stub_tokens,
        history=HistorySource(store) if store is not None else None)
    brain.gateway = gateway
    return brain


@pytest.mark.asyncio
async def test_the_robots_audio_does_not_defer_the_loops_warm():
    from brain.scheduler.hold import SpeechHold

    gateway = WarmGateway()
    brain = brain_with(gateway)
    hold = SpeechHold()
    brain.scheduler = SimpleNamespace(speech_hold=hold)
    hold.hold("the bid's audio")

    # The loop's warm goes out under the audio, on his turn's path.
    result = await brain.warm_prefix(SESSION, audio_ok=True)
    assert result.get("deferred") is not True and result["ran"] is True
    assert len(gateway.requests) == 1
    assert gateway.requests[0].tags.get(HOLD_EXEMPT_TAG) == HOLD_EXEMPT_TURN_PATH

    # And the loop asks for exactly that.
    clock = Clock()
    loop_brain = WarmBrain(clock)
    loop = PeriodicWarm(loop_brain, period_s=60.0, clock=clock)
    clock.advance(1_000)
    await loop.tick()
    assert loop_brain.kwargs[-1].get("audio_ok") is True


# =====================================================================
# (b) the inner life yields to the warm at the engine
# =====================================================================


def test_the_inner_lifes_requests_are_served_behind_the_warm():
    # vLLM `--scheduling-policy priority` serves LOWER first.
    assert INNER_LIFE_WIRE_PRIORITY > WARM_PRIORITY
    # And it is still ambient, so his voice still aborts it.
    assert INNER_LIFE_WIRE_PRIORITY >= AMBIENT_PRIORITY


# =====================================================================
# (a) a run's steps append: the base is not re-rendered between steps
# =====================================================================


class TickingAssembler:
    """An assembler whose tail moves on every build, as `## Now` and the
    room's `Seen N s ago` do between two steps of a pass."""

    def __init__(self) -> None:
        self.builds = 0

    def build(self, user_text, **kw):
        self.builds += 1
        return SimpleNamespace(
            messages=[{"role": "system", "content": "STABLE PREFIX + SEALED HISTORY"},
                      {"role": "user", "content": f"## Now {self.builds} s\n{user_text}"}],
            slots=(), noticed=None, bid_cause=None, invited=None)


class ScriptedGateway:
    def __init__(self, script) -> None:
        self.script = script
        self.requests: list = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run(self.script[min(len(self.requests), len(self.script)) - 1])

    async def _run(self, deltas):
        for d in deltas:
            yield d
        yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=5)


@pytest.mark.asyncio
async def test_each_step_of_a_run_starts_with_every_message_of_the_step_before(store):
    async def look(args, ctx):
        return "a mug on the desk"

    registry = ToolRegistry([Tool(
        name="look", description="look", executor=look, timeout_s=5.0, family="demo",
        parameters={"type": "object", "properties": {}, "additionalProperties": False})])
    gateway = ScriptedGateway([
        [ToolCallDelta(id="c1", name="look", arguments_json="{}")],
        [ToolCallDelta(id="c2", name="look", arguments_json="{}")],
        [TextDelta(text="It is a mug.")],
    ])
    engine = RunEngine(store=store, gateway=gateway, broadcast=lambda s, f: None,
                       clock=ManualClock(1_000.0), tools=registry,
                       assembler=TickingAssembler())
    await engine.submit(Turn(text="what is that", session_id=IV))
    await engine.settle()

    sent = [list(r.messages) for r in gateway.requests]
    assert len(sent) == 3, len(sent)
    for before, after in zip(sent, sent[1:], strict=False):
        assert after[:len(before)] == before, (
            "a later step re-rendered a message ahead of the tool transcript, "
            "so the engine re-prefills every tool result after it")
        assert len(after) > len(before)


# =====================================================================
# the prefix across a bid (the read's finding, held)
# =====================================================================


def history_assembler(store) -> ContextAssembler:
    asm = ContextAssembler(PROMPTS, count_tokens=stub_tokens,
                           history=HistorySource(store))
    asm.align(stub_tokens)
    return asm


def persist(store, run, user, reply, *, source=None):
    store.append("turns", {"session_id": SESSION, "role": "user", "text": user,
                           "run_id": run, "source": source}, writer="test")
    store.append("turns", {"session_id": SESSION, "role": "assistant",
                           "text": reply, "run_id": run}, writer="test")


def seal(asm):
    region = asm.histories.get(SESSION)
    if region is not None and region.needs_reseal:
        asm.seal_history(SESSION, stub_tokens)


def test_his_turn_after_a_bid_shares_his_prefix_up_to_the_first_new_entry(store):
    asm = history_assembler(store)
    persist(store, "r0", "good morning robot", "good morning")
    asm.build("x", session_id=SESSION)
    seal(asm)

    before = asm.build("what is the kitchen light doing", session_id=SESSION)
    persist(store, "r1", "what is the kitchen light doing", "it is off")
    seal(asm)
    # THE BID: a remark on his session, its user row `social`, then its reply.
    persist(store, "r2", "(the robot raises something)",
            "I was wondering about the plant on the sill", source="social")
    seal(asm)
    after = asm.build("what's up", session_id=SESSION)

    sys_before, sys_after = before.messages[0]["content"], after.messages[0]["content"]
    first_new = sys_after.index("what is the kitchen light doing")
    # The entry starts at the line break that separates it from the last one.
    first_new = sys_after.rfind("\n", 0, first_new)
    shared = os.path.commonprefix([sys_before, sys_after])
    assert len(shared) >= first_new, (
        f"his prefix breaks at {len(shared)}, before the first new history "
        f"entry at {first_new}: {sys_after[len(shared):len(shared) + 80]!r}")
    # The bid's additions sit after that point, and his words in the tail.
    assert sys_after.index("the plant on the sill") > first_new
    assert "the plant on the sill" not in sys_before
    assert "what's up" in after.messages[-1]["content"]


@pytest.mark.asyncio
async def test_a_warm_cancelled_by_his_onset_leaves_no_shorter_prefix(store):
    persist(store, "r0", "good morning robot", "good morning")
    gateway = WarmGateway()
    brain = brain_with(gateway, store)
    brain.aligned = brain.assembler.align(stub_tokens)
    brain.assembler.build("x", session_id=SESSION)
    seal(brain.assembler)

    def prefix():
        built = brain.assembler.build("Say ok.", session_id=SESSION, sealed_only=True)
        region = brain.assembler.histories[SESSION]
        return built.messages[0]["content"], region.sealed_blocks

    text0, blocks0 = prefix()
    speaking = [False]
    brain.voice_admission.busy = lambda: speaking[0]
    gateway.block = asyncio.Event()
    task = asyncio.create_task(brain.warm_prefix(SESSION, audio_ok=True))
    await until(lambda: gateway.requests)
    assert len(gateway.requests) == 1
    speaking[0] = True                            # his onset
    result = await asyncio.wait_for(task, 5)
    assert result.get("ok") is not True
    text1, blocks1 = prefix()
    assert blocks1 >= blocks0
    assert text1.startswith(text0), "the cancelled warm shortened his prefix"


# =====================================================================
# (c) the uncached count on a first call that ended early
# =====================================================================


def row(**kw) -> LedgerRow:
    base = dict(ts="t", method="stream_turn", tier="a", priority=0, prefix_id=None,
                deadline_s=None, ttft_ms=10_132.849, total_ms=10_200.0,
                prompt_tokens=24_420, cached_tokens=None, completion_tokens=None,
                reasoning_tokens=None, finish_reason=None, request_id=None,
                system_sha=None, error="GeneratorExit", error_message="")
    base.update(kw)
    return LedgerRow(**base)


def test_an_early_ended_first_call_carries_the_derived_uncached():
    out = _with_derived_uncached(row()).as_dict()
    # (10,132.849 - 237.9) / 0.4715 = 20,986, the 2026-11-26T03:34:16Z turn.
    assert out[UNCACHED_DERIVED] == 20_986
    assert out[UNCACHED_DERIVED_FROM] == UNCACHED_DERIVED_TTFT
    assert out["cached_tokens"] is None, "the engine's column is never written"

    # A completed call has the engine's own number and gets nothing derived.
    done = _with_derived_uncached(row(error=None, cached_tokens=24_000)).as_dict()
    assert UNCACHED_DERIVED not in done
    # Clamped to the prompt, never negative, absent without a first token.
    assert derived_uncached(60_000.0, 24_420) == 24_420
    assert derived_uncached(100.0, 24_420) == 0
    assert UNCACHED_DERIVED not in _with_derived_uncached(row(ttft_ms=None)).as_dict()
