"""The 2026-12-03 pool fault, the engine's half: every stream a run opens is
closed when the run is aborted, superseded or merged forward.

`RunEngine.abort` cancelled the drive task and THEN read `session.stream` to
close it -- but the drive's own `finally` had already set `session.stream =
None`, so abort's close never ran. When the cancel reached the drive while it
was suspended INSIDE the stream (awaiting a token) the cancellation closed the
stream anyway; when it was suspended anywhere else in the loop body (BRIEF
727's asked-again check embeds on a worker thread between two deltas) the
gateway generator was left at its `yield` with its connection, for the
async-generator finalizer to close once the generator is freed. Here that is a
tick later (refcounting frees it); it is the next FULL collection if anything
keeps the drive's frame alive, and the brain defers full collections while a
reply is coming (`scheduler/collector.py`, BRIEF 612). That durable hold was
NOT reproduced here: the crowd window replay (2.) is green on the code before
this fix too. What is fixed is that nothing is left to the finalizer.

1. an abort that lands while the run is parked outside its stream has closed
   the stream when `abort` returns (RED before this fix);
2. the crowd window before the fault (22:15-22:25Z on 12-03: 98 turn ends, 79
   speculative starts, 29 barges, 17 merges; `tests/fixtures/
   pool_crowd_window_1203.txt`, one `offset_s event` per line, reduced
   read-only from gx10-1's brain.log, no text) replayed on a bench session
   against a stand-in Tier A that accepts every stream and never sends a first
   token: after every turn end and barge the open streams are at most the
   active run's and the live speculation's, and at the end there are none and
   the pool's in-use count is 0;
3. his voice turn's request carries `HIS_TURN_TAG`; a pass at another wire
   priority does not.
"""

from __future__ import annotations

import asyncio
import gc
import json
import pathlib

import httpx
import pytest
from brain.gateway import GatewayConfig, InMemoryLedger, ModelGateway, TierConfig
from brain.gateway.pool import HIS_TURN_TAG
from brain.store import Store
from brain.tools import ToolRegistry
from brain.turn import RunEngine, Turn
from brain.turn.clock import LoopClock
from brain.turn.pacing import MODE_FIRST_CLAUSE_HOLD, PacingConfig, SpeechProgress

pytestmark = pytest.mark.asyncio

SESSION = "bench-pool-1203"
FIXTURE = pathlib.Path(__file__).resolve().parents[1] / "fixtures" / "pool_crowd_window_1203.txt"
#: The window's 600 s replayed in about 1.2 s: the ORDER and the spacing of
#: the events are the log's, the waits between them are scaled.
SCALE = 0.002


class _Body(httpx.AsyncByteStream):
    """One response body: open until the gateway closes the response, which
    is what hands a real pool's connection back."""

    def __init__(self, owner: StandIn) -> None:
        self.owner = owner
        self.closed = False
        owner.open += 1
        owner.opened += 1

    async def __aiter__(self):
        if self.owner.first is not None:
            chunk = {"id": "chatcmpl-pool", "choices": [
                {"index": 0, "delta": {"content": self.owner.first}}]}
            yield f"data: {json.dumps(chunk)}\n\n".encode()
        await asyncio.Event().wait()
        yield b""

    async def aclose(self) -> None:
        if not self.closed:
            self.closed = True
            self.owner.open -= 1


class StandIn:
    """Tier A that accepts the stream and sends `first` (or nothing) and then
    nothing more: counts the response bodies still open."""

    def __init__(self, first: str | None = None) -> None:
        self.first = first
        self.open = 0
        self.opened = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/event-stream"},
                              stream=_Body(self))

    def gateway(self) -> ModelGateway:
        cfg = GatewayConfig(
            a=TierConfig(base_url="http://127.0.0.1:1/v1", served_model_name="a"),
            b=TierConfig(base_url="http://127.0.0.1:1/v1", served_model_name="b"))
        return ModelGateway(cfg, ledger=InMemoryLedger(), transport=httpx.MockTransport(self))


class Sink:
    def __call__(self, session_id, frame) -> None:
        pass


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-pool.db") as handle:
        yield handle


def his(words: str) -> Turn:
    return Turn(text=words, session_id=SESSION, trigger="voice", via="voice")


def engine_for(store, gateway, **kwargs) -> RunEngine:
    kwargs.setdefault("tools", ToolRegistry([]))
    return RunEngine(store=store, gateway=gateway, broadcast=Sink(), clock=LoopClock(),
                     **kwargs)


def _pacing(mode: str) -> dict:
    if mode == "continuous":
        return {}
    progress = SpeechProgress()
    return {"pacing": PacingConfig(mode=MODE_FIRST_CLAUSE_HOLD, hold_max_s=0.0),
            "speech_progress": lambda sid: progress}


async def _ticks(n: int = 5) -> None:
    for _ in range(n):
        await asyncio.sleep(0)


# ------------------------------- 1. parked outside the stream at the abort


@pytest.mark.parametrize("mode", ["continuous", "first_clause_hold"])
async def test_an_abort_while_the_run_is_parked_outside_its_stream_closes_it(store, mode):
    tier_a = StandIn(first="Well, ")
    gateway = tier_a.gateway()
    engine = engine_for(store, gateway, merge_window_s=0.0, **_pacing(mode))
    parked = asyncio.Event()

    async def asked_again_check(session, run, *, final=False) -> str:
        #: BRIEF 727's check of an opening question: an await in the read
        #: loop's body, between two deltas, outside the generator.
        parked.set()
        await asyncio.Event().wait()
        return ""

    engine._settle_asked = asked_again_check
    was_enabled = gc.isenabled()
    #: As during a reply (`CollectorHold.defer`): no full collection runs.
    gc.disable()
    try:
        run_id, _ = await engine.submit(his("Is it raining?"))
        await asyncio.wait_for(parked.wait(), 5)
        assert tier_a.open == 1
        assert gateway.pool_health("a")["in_use"] == 1
        assert await engine.abort(SESSION, run_id, reason="barge-in") is True
        #: No tick in between: `abort` itself closes the stream. Before the
        #: fix its close read `session.stream` after the drive had cleared it,
        #: and the stream was left to the async-generator finalizer -- prompt
        #: here, where nothing else holds the drive's frame, and as late as
        #: the next full collection where something does.
        assert tier_a.open == 0, "the aborted run's stream is still open"
        assert gateway.pool_health("a")["in_use"] == 0
    finally:
        if was_enabled:
            gc.enable()
        await engine.drain()
        await gateway.aclose()


# -------------------------------------- 2. the crowd window, replayed


def _events() -> list[tuple[float, str]]:
    out = []
    for line in FIXTURE.read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            offset, kind = line.split(None, 1)
            out.append((float(offset), kind.strip()))
    return out


def _changed_final_follows(events, i) -> bool:
    """Did the log abort this utterance's speculation as `changed_final`?"""
    for _, kind in events[i + 1:i + 4]:
        if kind == "spec_abort:changed_final":
            return True
        if kind in ("turn_end", "spec_start"):
            return False
    return False


def _live_streams(engine: RunEngine) -> int:
    """What may hold a stream at this instant: the active run and the live
    speculation, one each."""
    session = engine._sessions.get(SESSION)
    active = 1 if session is not None and session.active is not None else 0
    spec = engine._speculations.get(SESSION)
    return active + (1 if spec is not None and spec.live else 0)


async def test_the_crowd_window_replayed_leaves_no_stream_open(store):
    events = _events()
    assert len(events) > 400
    tier_a = StandIn(first=None)
    gateway = tier_a.gateway()
    engine = engine_for(store, gateway)
    n = 0
    words = "utterance 0"
    worst: list[tuple[float, str, int, int]] = []
    prev = events[0][0]
    try:
        for i, (offset, kind) in enumerate(events):
            await asyncio.sleep(max(0.0, offset - prev) * SCALE)
            prev = offset
            if kind == "spec_start":
                n += 1
                words = f"utterance {n}"
                await engine.speculate(his(words))
            elif kind.startswith("spec_abort:") and kind != "spec_abort:changed_final":
                engine.abandon_speculation(SESSION, kind.split(":", 1)[1])
            elif kind == "turn_end":
                text = f"{words} changed" if _changed_final_follows(events, i) else words
                await engine.submit(his(text))
            elif kind == "barge":
                await engine.abort(SESSION, None, reason="barge-in", drop_queued=True)
            else:
                continue
            await _ticks()
            if kind in ("turn_end", "barge"):
                if tier_a.open > _live_streams(engine):
                    worst.append((offset, kind, tier_a.open, _live_streams(engine)))
        assert tier_a.opened > 20, tier_a.opened
        assert not worst, f"streams left open after an abort or merge: {worst[:5]}"
    finally:
        await engine.abort(SESSION, None, reason="shutdown", drop_queued=True)
        engine.abandon_speculation(SESSION, "closed")
        await _ticks(20)
        open_at_end = tier_a.open
        in_use = gateway.pool_health("a")["in_use"]
        await engine.drain()
        await gateway.aclose()
    assert open_at_end == 0
    assert in_use == 0


# ----------------------------------------------- 3. whose turn it is


async def test_his_voice_turn_is_tagged_his_and_a_speculation_is_not(store):
    seen = []

    class Gateway:
        def stream_turn(self, req):
            seen.append(req)
            return self._run()

        async def _run(self):
            return
            yield

        async def aclose(self) -> None:
            pass

    engine = engine_for(store, Gateway(), merge_window_s=0.0)
    await engine.submit(his("Is it raining?"))
    await engine.drain()
    await engine.submit(Turn(text="a thought", session_id=SESSION, trigger="voice",
                             via="voice", wire_priority=1))
    await engine.drain()
    assert seen[0].tags.get(HIS_TURN_TAG) == "1"
    assert HIS_TURN_TAG not in seen[1].tags
