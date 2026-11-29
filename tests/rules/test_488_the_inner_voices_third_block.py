"""BRIEF 488 (1): the inner voice's third block, and what "stable" may claim.

The live reading (gx10-1, 2026-11-15, the ledger's `consumer: warm` rows for
`reachy-iv` after the 05:23:59Z boot): the reseal at 05:25:31Z grew the region
from 2 blocks to 3 (prefix 24000 -> 25600), and the two warm passes after it
read `queries 25617 / hits 24000` both times. Pass 2 had pass 1's fingerprint
and pass 1's count, so it was called `stable` and the warm stopped: the third
block (24000..25600) was REPEATED and NOT CACHED, and no third pass was sent.
The first warm of the same boot shows what a third pass does on this engine
(24017: hits 22400, then 24000).

1. THE BYTES REPEAT. Two consecutive inner-voice passes, after a seal, carry
   the warm's sealed system text whole and byte for byte, and that text ends
   on a block boundary -- so the miss is not a byte that changes before the
   boundary. (A pin: it held on the pre-fix code too, which is the finding.)
2. "STABLE" COVERS THE REPEATED PREFIX. A pass whose hits fall short of the
   sealed boundary (to the last full block) is not `stable`, even when it
   repeats the previous pass's count on the same fingerprint: the next pass
   is sent, and at the cap it is `incomplete_at_cap`. Seen to fail first: the
   pre-fix warm stopped after two passes and said `stable`.

Driven through the production builders (`InnerLife.mull`, the real
`RunEngine`, the real `ContextAssembler`, `Brain.warm_prefix`); no model is
called. Every instant is the box's clock; no date literal.
"""

from __future__ import annotations

import pathlib
import time
from types import SimpleNamespace

import pytest
from brain.context import history as history_mod
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.gateway import TextDelta, UsageDelta
from brain.mind_loop import deliver
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from brain.turn import ManualClock, RunEngine

from tests.conftest import OFFLINE_TIER_A
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
IV = deliver.PROPOSER_SESSION
#: The engine's block on gx10-1 (`BRAIN_PREFIX_BLOCK`).
BLOCK = 1600
#: The sealed shape's floor above the boundary on this template.
TAIL = 17


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-488.db") as s:
        yield s


def stub_tokens(text: str) -> int:
    return int(round(len(text.split()) / 0.75))


def assembler(store) -> ContextAssembler:
    return ContextAssembler(PROMPTS, count_tokens=stub_tokens, block=BLOCK,
                            live=LiveBlockSource(store, count_tokens=stub_tokens),
                            history=history_mod.HistorySource(store))


class ScriptedGateway:
    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.requests: list = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run(self.replies.pop(0) if self.replies else "")

    async def _run(self, reply):
        if reply:
            yield TextDelta(text=reply)

    async def aclose(self) -> None:
        pass


def say(store, session: str, run: str, user: str, reply: str) -> None:
    store.append("turns", {"session_id": session, "role": "user", "text": user,
                           "run_id": run}, writer="test")
    store.append("turns", {"session_id": session, "role": "assistant",
                           "text": reply, "run_id": run}, writer="test")


# ------------------------------------------------ (1) the bytes repeat


@pytest.mark.asyncio
async def test_two_consecutive_inner_voice_passes_share_the_sealed_prefix_byte_for_byte(store):
    asm = assembler(store)
    asm.align(stub_tokens)
    gw = ScriptedGateway(*[f"THOUGHT the room has settled, pass {i}." for i in range(8)])
    engine = RunEngine(store=store, gateway=gw, assembler=asm,
                       broadcast=lambda s, f: None, clock=ManualClock(time.time()),
                       merge_window_s=0.0)
    loop = MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, inner_life=True), clock=time.time)
    for _ in range(3):
        await il.InnerLife(loop).mull("act")
    asm.refresh_history(IV)  # the brain's seal reads the store first
    asm.seal_history(IV, stub_tokens)
    for _ in range(3):  # the region GROWS: the third block of the live reading
        await il.InnerLife(loop).mull("act")
    asm.refresh_history(IV)
    reseed = asm.seal_history(IV, stub_tokens)
    assert reseed is not None and reseed.reason == "grew"
    warm_a = asm.build("", session_id=IV, sealed_only=True).messages
    warm_b = asm.build("", session_id=IV, sealed_only=True).messages
    assert warm_a == warm_b, "two warm renders differ"
    sealed = warm_a[0]["content"]
    assert stub_tokens(sealed) % BLOCK == 0, "the seal is not on a block boundary"

    before = len(gw.requests)
    await il.InnerLife(loop).mull("act")
    await il.InnerLife(loop).mull("act")
    first, second = (r.messages[0]["content"] for r in gw.requests[before:before + 2])
    assert first.startswith(sealed), "pass 1 does not carry the sealed prefix whole"
    assert second.startswith(sealed), "pass 2 does not carry the sealed prefix whole"
    assert first[:len(sealed)] == second[:len(sealed)] == sealed


# ------------------------------------------------ (2) "stable" covers the repeat


class CountingGateway:
    """Answers each warm with `prompt = sealed + 17` and a scripted hit count,
    expressed in blocks short of the last full block; resolves the request's
    ledger provider the way the gateway does at row time."""

    def __init__(self, short_by: list[int]) -> None:
        self.short_by = list(short_by)
        self.requests: list = []
        self.rows: list[dict] = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run(req)

    async def _run(self, req):
        prompt = stub_tokens(req.messages[0]["content"]) + TAIL
        full = (prompt - 1) // BLOCK * BLOCK
        cached = full - BLOCK * self.short_by.pop(0)
        yield UsageDelta(prompt_tokens=prompt, cached_tokens=cached, completion_tokens=8)
        if callable(req.ledger_extra):
            self.rows.append(req.ledger_extra(SimpleNamespace(
                cached_tokens=cached, prompt_tokens=prompt, error=None)))


def brain_for(store, monkeypatch, short_by: list[int]):
    from brain.app import Brain, Config

    brain = Brain(Config(prompts_root=str(PROMPTS), tier_a_url=OFFLINE_TIER_A,
                         history_reseal_min_s=0.0))
    brain.store = store
    brain.gateway = CountingGateway(short_by)
    brain.assembler = ContextAssembler(PROMPTS, count_tokens=stub_tokens, block=BLOCK,
                                       history=history_mod.HistorySource(store),
                                       on_history_reseed=lambda r: None)
    brain.aligned = brain.assembler.align(stub_tokens)
    monkeypatch.setattr(Brain, "prefix_token_counter", lambda self, specs=None: stub_tokens)
    for i in range(12):
        say(store, IV, f"iv{i}", f"[inner life; private] the room, look {i}",
            f"THOUGHT the room is quiet and the lamp is on, look {i}.")
    return brain


@pytest.mark.asyncio
async def test_a_repeated_count_short_of_the_sealed_prefix_is_not_stable(store, monkeypatch):
    """05:25:33/34Z: 24000 of 25617 twice, then a third pass that caches it."""
    brain = brain_for(store, monkeypatch, short_by=[1, 1, 0])
    result = await brain.warm_prefix(IV, seal_first=True)
    states = [p["state"] for p in result["passes"]]
    assert len(brain.gateway.requests) == 3, f"the warm stopped at {states}"
    assert states == ["growing", "growing", "stable"]
    assert result["pass_state"] == "stable"
    repeated = result["repeated_prefix"]
    assert repeated and repeated % BLOCK == 0
    assert result["cached_tokens"] == repeated, "stable means the whole repeat is cached"
    assert [r["warm_pass_state"] for r in brain.gateway.rows] == states, \
        "the ledger row says what the result says"


@pytest.mark.asyncio
async def test_a_repeat_that_never_reaches_the_sealed_prefix_ends_incomplete(store, monkeypatch):
    brain = brain_for(store, monkeypatch, short_by=[1, 1, 1])
    result = await brain.warm_prefix(IV, seal_first=True)
    assert len(brain.gateway.requests) == 3
    assert result["pass_state"] == "incomplete_at_cap", result["passes"]
    assert "stable" not in [r["warm_pass_state"] for r in brain.gateway.rows]


@pytest.mark.asyncio
async def test_a_repeat_that_covers_the_sealed_prefix_is_stable_as_before(store, monkeypatch):
    """The control: 22417/22400 twice (`reachy`, the same boot) is stable at 2."""
    brain = brain_for(store, monkeypatch, short_by=[0, 0])
    result = await brain.warm_prefix(IV, seal_first=True)
    assert len(brain.gateway.requests) == 2
    assert result["pass_state"] == "stable"
