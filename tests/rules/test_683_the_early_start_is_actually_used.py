"""Brief 683: the early start is actually used.

672's speculative submit adopted 0 of 23 live: 13 `prompt_differs`, 9
`changed_final`, 1 `more_speech`. The commit now adopts what the pause sent
when nothing that would change the reply has changed -- his final words, the
directive, the speaker's label, what recall returned, the late tail, the
invited reads, the trigger, read-only -- and the volatile lines (an age in
seconds, the clock) are taken as the pause had them.

1. a half-second-old room line and a clock across a minute still adopt, on the
   live shape (the pause untagged, the commit tagged, his face in view), and
   the turn's recorded prompt is the pause's;
2. a changed final word aborts, named;
3. a different recall result aborts, named, and the block it showed in;
4. the commit reuses the pause's recall when its inputs are unchanged;
5. a non-adopted speculation's model_gateway row is marked speculative and is
   left out of his turns' cost and latency reads;
6. an adoption share under one half over twenty turns is a fault.

Real `Store` on tmp_path; the Tier A double is 672's.
"""

from __future__ import annotations

import asyncio
import json
import time
from types import SimpleNamespace

import httpx
import pytest
from brain.context.blocks import TailBlock, ago, render_now, render_tail
from brain.context.recall import RecallResult
from brain.gateway import GatewayConfig, ModelGateway, TierConfig
from brain.gateway import ledger as gw_ledger
from brain.gateway_voice import speculate as speculate_mod
from brain.store import Store
from brain.turn import Turn
from brain.turn import binder as binder_mod
from brain.turn import speculation as spec_mod

from tests.rules.test_672_the_reply_starts_while_it_waits import (
    REPLY,
    SESSION,
    WORDS,
    Gateway,
    deltas_of,
    engine_for,
    ledger,
    sent,
    voice_session,
)

pytestmark = pytest.mark.asyncio


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-683.db") as handle:
        yield handle

#: 2026-11-28T18:30:59.8Z: the commit, half a second later, is in the next
#: minute, so `## Now` reads differently at the two builds.
T0 = 1_796_322_659.8


class Clock:
    """The assembler's wall clock, moved by the test."""

    def __init__(self) -> None:
        self.t = T0

    def __call__(self) -> float:
        return self.t


class Assembler:
    """`ContextAssembler.build`'s shape: the clock, a room line whose age is
    the clock's, recall, his line with its label, the directive."""

    def __init__(self, clock: Clock, seen_at: float) -> None:
        self.clock = clock
        self.seen_at = seen_at
        self.builds: list[float] = []

    def build(self, user_text, *, recall="", speaker=None, session_id=None,
              system_context="", **_own):
        now = self.clock()
        self.builds.append(now)
        slots = (
            TailBlock("now", render_now(now), protected=True),
            TailBlock("room", f"Seen {ago(now - self.seen_at)}. 1 person (1 known)."),
            TailBlock("recall", recall),
            TailBlock("user", f"{speaker}: {user_text}" if speaker else user_text,
                      protected=True),
            TailBlock("system_context", system_context, protected=True),
        )
        messages = [{"role": "system", "content": "You are the robot. " + system_context},
                    {"role": "user", "content": render_tail(slots)}]
        return SimpleNamespace(messages=messages, slots=slots, noticed=None,
                               bid_cause=None, invited=None)


class Binder:
    """One named face in view: what live had on 12 of the 13."""

    clock = staticmethod(time.time)

    def look(self, now=None):
        return binder_mod.Decision(outcome=binder_mod.BOUND, pid="450ed9", name="Ryan",
                                   confidence=0.95, faces=1, age_s=0.2)


def untagged(words: str = WORDS) -> Turn:
    """The pause's turn as the gateway makes it live: no diarizer tag yet."""
    return Turn(text=words, session_id=SESSION, trigger="voice", via="voice")


def tagged(words: str = WORDS) -> Turn:
    """The commit's turn as the Pi submits it: the final's tag and epoch."""
    return Turn(text=words, session_id=SESSION, trigger="voice", via="voice",
                speaker="speaker_1", speaker_epoch="831789c4")


class Recall:
    """The recall hook, one scripted answer per call (the jitter)."""

    def __init__(self, *answers: RecallResult, delay_s: tuple[float, ...] = ()) -> None:
        self.answers = list(answers)
        self.delay_s = list(delay_s)
        self.calls: list[str] = []

    async def __call__(self, store, text, *, deadline_s=None, gateway=None, exclude=(),
                       session_id=None):
        index = len(self.calls)
        self.calls.append(text)
        if index < len(self.delay_s):
            await asyncio.sleep(self.delay_s[index])
        return self.answers[min(index, len(self.answers) - 1)]


def hits(*lines: str) -> RecallResult:
    block = "## Recall\n" + "\n".join(f"- {x}" for x in lines)
    return RecallResult(block=block, legs=("fts",))


def commit_row(store) -> dict:
    (row,) = ledger(store, "commit_to_submit")
    return row["speculation"]


# ------------------------------- 1. the volatile lines are the pause's own


async def test_a_half_second_old_room_line_and_the_clock_still_adopt(store):
    clock = Clock()
    asm = Assembler(clock, seen_at=T0 - 0.4)
    gateway = Gateway()
    engine, sink = engine_for(store, gateway, assembler=asm, face_binder=Binder())
    assert await engine.speculate(untagged())
    spec = await sent(engine)
    #: Half a second: the room line ages a second, the clock a minute.
    clock.t = T0 + 0.5
    await asyncio.sleep(0.05)
    await engine.submit(tagged())
    await engine.settle()
    outcome = commit_row(store)
    assert outcome["outcome"] == "adopted", outcome
    assert len(gateway.requests) == 1
    assert deltas_of(sink) == REPLY
    #: The turn's prompt is the pause's own, its volatile lines as the pause
    #: had them, and it is recorded as the turn's.
    assert outcome["prompt"] == spec.spec_id
    body = gateway.requests[0].messages[-1]["content"]
    assert "Seen 0 s ago" in body and render_now(T0) in body and "Ryan: " + WORDS in body
    (req1,) = [r for r in ledger(store, "turn_request") if r["request_index"] == 1]
    sent_body = gateway.requests[0].messages
    assert [m["chars"] for m in req1["messages"]] == [len(m["content"]) for m in sent_body]


async def test_only_volatile_lines_are_set_aside_by_the_block_comparison():
    pause = (("now", render_now(T0)), ("room", "Seen 0 s ago. 1 person."),
             ("user", "Ryan: hello"))
    commit = (("now", render_now(T0 + 0.5)), ("room", "Seen 1 s ago. 1 person."),
              ("user", "Ryan: hello"))
    assert spec_mod.block_difference(pause, commit) is None
    assert spec_mod.volatile_difference(pause, commit) == ["now", "room"]
    moved = commit[:2] + (("user", "speaker_1: hello"),)
    assert spec_mod.block_difference(pause, moved) == "user"
    assert {name for name, _what, _re in spec_mod.VOLATILE} >= {"now", "seen_ago"}


async def test_the_gateways_pause_carries_the_sockets_last_tag_as_its_guess():
    """The diarizer's tags ride the engine's final, so a pause has none; it
    carries the socket's last final's tag and epoch, and the engine predicts
    the commit's label from it (checked at the commit, never bound)."""
    from tests.rules.test_672_the_reply_starts_while_it_waits import FakeEngine

    fake = FakeEngine()
    session = voice_session(fake)
    session._spec_speaker_hint = ("speaker_1", "831789c4")
    ep = session.endpointer
    ep._speech_start_at = 0.0
    ep.latest_text = WORDS
    windows = round(speculate_mod.PAUSE_S / speculate_mod.WINDOW_S)
    for _ in range(5):
        session._note_vad_frame(0.0, 0.9, 0.1)
    for _ in range(windows):
        session._note_vad_frame(0.0, 0.01, 0.0)
    for _ in range(10):
        await asyncio.sleep(0)
    (turn,) = fake.started
    assert (turn.speaker, turn.speaker_epoch) == ("speaker_1", "831789c4")


# ----------------------------------------------- 2. a changed final aborts


async def test_a_changed_final_word_aborts_and_says_so(store):
    gateway = Gateway(tail_s=1.0)
    engine, _sink = engine_for(store, gateway, face_binder=Binder())
    assert await engine.speculate(untagged())
    spec = await sent(engine)
    changed = WORDS.replace("Canada", "Alaska")
    engine.speculation_final(SESSION, changed)
    await engine.submit(tagged(changed))
    await engine.settle()
    assert spec.ended == spec_mod.CAUSE_CHANGED
    health = engine.speculation_health()
    assert health["aborted"][spec_mod.CAUSE_CHANGED] == 1 and health["adopted"] == 0
    #: A turn, counted in the share; the reply is the commit's own request.
    assert health["recent_turns"] == 1 and health["recent_adopted"] == 0
    assert len(gateway.requests) == 2


# ------------------------------------ 3. a different recall result aborts


async def test_a_different_recall_result_aborts_naming_recall(store):
    """The pause's recall was cut at its deadline (so not reusable); the
    commit's read found something: what recall returned differs."""
    recall = Recall(hits("the kettle trips the breaker"), hits("the kettle trips the breaker"),
                    delay_s=(0.3, 0.0))
    gateway = Gateway(tail_s=1.0)
    engine, _sink = engine_for(store, gateway, assembler=Assembler(Clock(), T0),
                               face_binder=Binder(), recall=recall, recall_deadline_s=0.05)
    assert await engine.speculate(untagged())
    spec = await sent(engine)
    await asyncio.sleep(0.3)
    await engine.submit(tagged())
    await engine.settle()
    assert len(recall.calls) == 2, "a pause's read cut at its deadline is read again"
    outcome = commit_row(store)
    assert outcome["cause"] == spec_mod.CAUSE_PROMPT, outcome
    assert outcome["differs"] == "recall" and outcome["block"] == "recall", outcome
    assert spec.ended == spec_mod.CAUSE_PROMPT
    assert engine.speculation_health()["differs"] == {"recall": 1}


# -------------------------- 4. the commit reuses the pause's recall result


async def test_the_commit_reuses_the_pauses_recall_when_its_inputs_are_unchanged(store):
    """The live jitter: a second read of the same words finds one more line.
    Read once, at the pause, and the commit takes that result."""
    recall = Recall(hits("Mount Logan, 5,959 m"), hits("Mount Logan, 5,959 m", "a new line"))
    gateway = Gateway()
    engine, _sink = engine_for(store, gateway, assembler=Assembler(Clock(), T0),
                               face_binder=Binder(), recall=recall)
    assert await engine.speculate(untagged())
    await sent(engine)
    await engine.submit(tagged())
    await engine.settle()
    assert recall.calls == [WORDS], recall.calls
    outcome = commit_row(store)
    assert outcome["outcome"] == "adopted" and outcome["recall_reused"] is True, outcome
    (row,) = ledger(store, "recall")
    assert row["marks"]["reused"] == outcome["prompt"]


# ------------------ 5. a speculation nobody adopted is not his turn's cost


def _sse(text: str) -> list[bytes]:
    chunk = {"id": "chatcmpl-683", "choices": [{"index": 0, "delta": {"content": text}}]}
    usage = {"id": "chatcmpl-683", "choices": [{"index": 0, "delta": {},
                                                 "finish_reason": "stop"}],
             "usage": {"prompt_tokens": 120, "completion_tokens": 9}}
    return [f"data: {json.dumps(chunk)}\n\n".encode(),
            f"data: {json.dumps(usage)}\n\n".encode(), b"data: [DONE]\n\n"]


async def test_a_non_adopted_speculations_row_is_marked_and_left_out_of_his_turns(store):
    async def stream(parts):
        await asyncio.sleep(0.05)
        for i, part in enumerate(parts):
            yield part
            if i == 0:
                await asyncio.sleep(0.4)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/event-stream"},
                              content=stream(_sse(REPLY)))

    gw = ModelGateway(
        GatewayConfig(a=TierConfig(base_url="http://127.0.0.1:1/v1", served_model_name="a"),
                      b=TierConfig(base_url="http://127.0.0.1:1/v1", served_model_name="b")),
        ledger=gw_ledger.store_ledger_sink(store), transport=httpx.MockTransport(handler))
    try:
        engine, _sink = engine_for(store, gw, face_binder=Binder())
        assert await engine.speculate(untagged())
        await sent(engine)
        await engine.submit(tagged(WORDS + " And K2?"))
        await engine.settle()
        await asyncio.sleep(0.6)
    finally:
        await gw.aclose()
    rows = store.query("ledger", where={"source": "model_gateway"})
    bodies = [gw_ledger._row_body(r) for r in rows]
    (marked,) = [b for b in bodies if b.get("speculative")]
    assert marked["tags"]["consumer"] == spec_mod.CONSUMER
    assert marked["speculation"]["outcome"] == "aborted"
    assert marked["speculation"]["cause"] == spec_mod.CAUSE_CHANGED
    his = gw_ledger.his_turn_calls(rows)
    assert len(his) == 1 and not his[0].get("speculative")
    read = gw_ledger.his_turn_cost_latency(rows)
    assert read["calls"] == 1 and read["prompt_tokens"] == 120
    assert all(t > 0 for t in read["ttft_ms"])


# ------------------------------- 6. the share is a fault under one half


async def test_an_adoption_share_under_one_half_over_twenty_turns_is_a_fault():
    stats = spec_mod.SpeculationStats()
    for i in range(20):
        if i >= 11:
            stats.note_adopted(100)
        else:
            stats.note_abort(spec_mod.CAUSE_PROMPT, differs="speaker_label", block="user")
    #: His voice going on is not a turn of its own.
    stats.note_abort(spec_mod.CAUSE_MORE_SPEECH)
    health = stats.health()
    assert health["recent_turns"] == 20 and health["recent_adopted"] == 9
    assert health["adopted_share_recent"] == 0.45
    assert health["fault"] and "9 of the last 20" in health["fault"]
    assert health["differs"] == {"speaker_label": 11} and health["blocks"] == {"user": 11}
    stats.note_adopted(100)
    assert stats.health()["fault"] is None, "10 of 20 is one half, not under it"
    fresh = spec_mod.SpeculationStats()
    for _ in range(19):
        fresh.note_abort(spec_mod.CAUSE_CHANGED)
    assert fresh.health()["fault"] is None, "under twenty turns is not yet a reading"
