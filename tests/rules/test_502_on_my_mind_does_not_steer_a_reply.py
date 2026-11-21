"""Brief 502: what is on its mind does not steer a reply onto a subject he
did not raise.

Decision 189 (Ryan: it "got fixated on one topic (magic card sleeves) and kept
bringing it up multiple times"). 500's step 0 (`bench/500/step0.md`): four
replies steered onto the sleeves by the sealed `## On my mind`, whose sleeve
curiosity and dust preoccupation reached every reply. 502:

  1. the section's preoccupations and curiosities are under 500's subject
     pressure: an item the robot has lately spoken on (and he has not raised)
     is held out of the seal, and given by the tail to a turn of his on it;
     items on one subject (a shared content word) take one place;
  2. the section is written as background, not a thing to say;
  3. it changes when its membership does, not every turn;
  4. 501's two gaps: "mute yourself" coalesced or merged into another run,
     or said on a turn whose reply the Pi refused, still mutes.

Everything runs on doubles: a temp-file store, scripted gateways, a list for a
hub. Nobody mutes or unmutes the live mic as a test.
"""

from __future__ import annotations

import asyncio
import dataclasses
import functools
import time
import types
from typing import Any

import pytest
from brain.app import Brain
from brain.body import v2
from brain.body.mute import MuteSwitch
from brain.body.telemetry import BodyTelemetry
from brain.context import blocks as blocks_mod
from brain.context.blocks import ON_MY_MIND_HEADER, ON_MY_MIND_INSTRUCTION, render_on_my_mind
from brain.decision import questions as q
from brain.decision.client import Decision
from brain.social import addressing as addr
from brain.store import Store
from brain.turn import Admission, ManualClock, RunEngine, Turn
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack
from mind.common import write_state

from brain import row_keys
from mind import curiosity, subject
from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import (
    SESSION,
    _clocked,
    concern,
    sealed_brain,
)

SLEEVE_Q = "Did he finish sleeving the Magic cards he sorted on Sunday?"
SLEEVE_DUST = "The card sleeves on the shelf are gathering dust."
SLEEVE_BRAND = "Which sleeve brand does he trust for his commander decks?"
KETTLE_Q = "What album was playing when the kettle boiled over?"
FIGURINE_Q = "Does the figurine on the desk belong to someone visiting?"
#: The robot's own line on the sleeves, worded unlike any item above.
ROBOT_SLEEVE_LINE = "How's the sleeve marathon going, Ryan?"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def said(store, role: str, text: str, *, run: str) -> None:
    store.append("turns", {"session_id": SESSION, "role": role, "text": text,
                           "source": "voice" if role == "user" else None,
                           "run_id": run}, writer="test")


#: BRIEF 504: the live interest that names the sleeves (gx10-1, 2026-11-16),
#: so "sleeve" is distinctive for the store and joins by itself under the one
#: matcher (`subject.match_words`); before 504 any one shared word did.
SLEEVE_INTEREST = {"interests": [{"topic": "Dragon Shield Sleeves", "status": "active",
                                  "charge": 0.2}]}


def the_sleeve_mind(store, *, now: float) -> None:
    write_state(store, "mind.interests", SLEEVE_INTEREST, writer="test.502")
    concern(store, "po-dust", SLEEVE_DUST, now=now - 600)
    curiosity.add(store, SLEEVE_Q, now=now - 500)
    curiosity.add(store, KETTLE_Q, now=now - 400)


def the_robot_raised_the_sleeves(store) -> None:
    """He spoke of the weather; the robot answered with the sleeves."""
    said(store, "user", "It is raining again this afternoon.", run="r0")
    said(store, "assistant", ROBOT_SLEEVE_LINE, run="r0")


def everything(ctx: Any) -> str:
    return "\n".join(str(m.get("content") or "") for m in ctx.messages)


# =========================================================================
# 1. subject pressure on the section
# =========================================================================


def test_a_reply_on_another_subject_is_built_without_the_sleeve_items(store):
    now = time.time()
    the_sleeve_mind(store, now=now)
    the_robot_raised_the_sleeves(store)
    brain = sealed_brain(store)

    sealed = brain.prelude.on_my_mind
    assert KETTLE_Q in sealed, "an item on another subject stays in the seal"
    assert SLEEVE_Q not in sealed and SLEEVE_DUST not in sealed, sealed

    ctx = brain.assembler.build("What should I cook for dinner tonight?",
                                session_id=SESSION)
    text = everything(ctx)
    assert SLEEVE_Q not in text and SLEEVE_DUST not in text
    assert KETTLE_Q in text


def test_a_turn_on_the_sleeves_has_them(store):
    now = time.time()
    the_sleeve_mind(store, now=now)
    the_robot_raised_the_sleeves(store)
    brain = sealed_brain(store)

    ctx = brain.assembler.build("I bought a new box of card sleeves today.",
                                session_id=SESSION)
    tail = ctx.tail_text  # BRIEF 577: the tail may span the context message and his
    assert SLEEVE_DUST in tail or SLEEVE_Q in tail, "the held item reaches his turn on it"
    assert ON_MY_MIND_INSTRUCTION not in tail, "the tail's item is not a second copy of the seal"
    # And the prefix is the same one the off-subject turn is built on.
    other = brain.assembler.build("What should I cook for dinner tonight?",
                                  session_id=SESSION)
    assert other.messages[0]["content"] == ctx.messages[0]["content"]


def test_with_nothing_said_on_them_the_sleeve_items_are_sealed(store):
    """The pressure is what holds them out: no robot line, no hold."""
    now = time.time()
    the_sleeve_mind(store, now=now)
    said(store, "user", "It is raining again this afternoon.", run="r0")
    said(store, "assistant", "Rain suits the plants on the windowsill.", run="r0")
    brain = sealed_brain(store)
    assert SLEEVE_DUST in brain.prelude.on_my_mind


def test_he_raised_it_himself_so_nothing_is_held(store):
    """500's rule: a subject he raised costs the robot's line nothing."""
    now = time.time()
    the_sleeve_mind(store, now=now)
    said(store, "user", "I spent all morning sleeving my cards.", run="r0")
    said(store, "assistant", ROBOT_SLEEVE_LINE, run="r0")
    brain = sealed_brain(store)
    assert SLEEVE_DUST in brain.prelude.on_my_mind


def test_three_items_on_one_subject_take_one_place():
    now = 2_000_000.0
    payload = {
        "mind.preoccupation": {"concerns": [
            {"id": "po-a", "concern": SLEEVE_DUST, "strength": 1.0, "last": now - 60}]},
        "curiosities": {
            "curiosity.a-sleeve-q": {"question": SLEEVE_Q, "status": "open"},
            "curiosity.b-sleeve-brand": {"question": SLEEVE_BRAND, "status": "open"},
            "curiosity.c-kettle": {"question": KETTLE_Q, "status": "open"},
            "curiosity.d-figurine": {"question": FIGURINE_Q, "status": "open"},
        },
        blocks_mod.SUBJECT_LEXICON_KEY: subject.lexicon_from(None, SLEEVE_INTEREST),
    }
    text = render_on_my_mind(payload, now=now, budget=None)
    on_sleeves = [t for t in (SLEEVE_DUST, SLEEVE_Q, SLEEVE_BRAND) if t in text]
    assert on_sleeves == [SLEEVE_DUST], text
    assert KETTLE_Q in text and FIGURINE_Q in text, "the places go to other subjects"


# =========================================================================
# 2. background, not a thing to say
# =========================================================================


def test_the_section_says_it_is_background_and_the_reply_answers_his_turn():
    text = ON_MY_MIND_INSTRUCTION.lower()
    assert "background" in text
    assert "answers what he just said" in text
    assert "only where it bears on his turn" in text
    payload = {"curiosities": {"curiosity.k": {"question": KETTLE_Q, "status": "open"}}}
    block = render_on_my_mind(payload, now=2_000_000.0)
    assert block.startswith(ON_MY_MIND_HEADER) and ON_MY_MIND_INSTRUCTION in block
    assert blocks_mod.approx_tokens(block) <= blocks_mod.ON_MY_MIND_BUDGET_TOKENS


# =========================================================================
# 3. the re-seal follows the membership, not the turns
# =========================================================================


@pytest.mark.asyncio
async def test_an_unchanged_membership_causes_no_reseal_and_a_held_item_does(store):
    now = time.time()
    the_sleeve_mind(store, now=now)
    said(store, "user", "It is raining again this afternoon.", run="r0")
    said(store, "assistant", "Rain suits the plants on the windowsill.", run="r0")
    brain = sealed_brain(store)
    clock = _clocked(brain)
    assert SLEEVE_DUST in brain.assembler.prelude

    # A turn on the plants: the flag goes up, the section is the same.
    said(store, "user", "The basil by the window looks happier.", run="r1")
    said(store, "assistant", "It does, the leaves are fuller.", run="r1")
    assert brain.mind_reseal.dirty, "a line said can change the membership"
    first = await brain.mind_reseal.tick()
    assert first is not None and first.get("reason") == "unchanged", first
    assert brain.mind_reseal.reseals == 0, "an unchanged membership costs no re-seal"

    # The robot raises the sleeves: the membership changes, one re-seal.
    clock.t += 1
    said(store, "user", "Anything else on your mind?", run="r2")
    said(store, "assistant", ROBOT_SLEEVE_LINE, run="r2")
    second = await brain.mind_reseal.tick()
    assert second and second["ran"] and second["ok"], second
    assert brain.mind_reseal.reseals == 1
    assert SLEEVE_DUST not in brain.assembler.prelude
    assert any(SLEEVE_DUST in text for _, text in brain.assembler.on_my_mind_held)
    assert brain.prelude.on_my_mind_counts["held"] >= 1


# =========================================================================
# 4. 501's two gaps
# =========================================================================


class _Hub:
    def __init__(self) -> None:
        self.frames: list[tuple[dict, Any]] = []

    def broadcast(self, frame: dict, session: Any = None) -> int:
        self.frames.append((frame, session))
        return 1


def _decision(chosen: str, p: float = 0.97) -> Decision:
    other = [o for o in q.DISMISSAL.options if o != chosen]
    rest = (1.0 - p) / len(other)
    return Decision(kind=q.DISMISSAL.kind, chosen=chosen,
                    probs={chosen: p, **{o: rest for o in other}},
                    latency_ms=7, state_chars=11)


T0 = 1_000.0


@pytest.fixture()
def rig(store):
    hub = _Hub()
    switch = MuteSwitch(store, broadcast=hub.broadcast, writer="brain.body")
    cfg = dataclasses.replace(GateConfig(), presence_mode=MODE_OFF, rest_mode=MODE_OFF,
                              floor_mode=MODE_OFF, addressing_mode=MODE_ENFORCE)
    clock = ManualClock(T0)
    stack = GateStack(config=cfg, store=store, clock=clock,
                      wall_clock=lambda: 1_761_000_000.0)
    stack.addressing = addr.step_wake(addr.closed(T0), who="id:Ryan", now=T0).state
    stack.bind(withdraw=lambda who, for_s: None,
               ask_dismissal=lambda text: _decision(q.DISMISSAL_YES),
               mute_by_voice=functools.partial(Brain._voice_mute,
                                               types.SimpleNamespace(mute=switch)))
    return types.SimpleNamespace(store=store, switch=switch, stack=stack, clock=clock)


class _Hang:
    """Parks every stream until `release`."""

    def __init__(self) -> None:
        self.release = asyncio.Event()
        self.requests: list[Any] = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run()

    async def _run(self):
        from brain.gateway import TextDelta

        await self.release.wait()
        yield TextDelta(text="Muting my microphone.")

    async def aclose(self) -> None:
        pass


def _engine(rig: Any, gateway: Any, **kw: Any) -> RunEngine:
    return RunEngine(store=rig.store, gateway=gateway, broadcast=lambda sid, f: None,
                     clock=rig.clock, gate=rig.stack, **kw)


def his(text: str, n: int) -> Turn:
    return Turn(text=text, trigger="voice", via="voice", speaker="id:Ryan",
                speaker_epoch="e1", session_id=SESSION, client_msg_id=f"m{n}")


@pytest.mark.asyncio
async def test_mute_yourself_coalesced_into_the_queued_turn_still_mutes(rig):
    gateway = _Hang()
    engine = _engine(rig, gateway, merge_window_s=0.0)
    await engine.submit(his("tell me about the weather", 1))
    await asyncio.sleep(0)
    queued, first = await engine.submit(his("and the wind", 2))
    request = his("actually, mute yourself", 3)
    again, second = await engine.submit(request)
    assert (first, second) == (Admission.QUEUED, Admission.COALESCED)
    assert again == queued and request.run_id != queued, "the request's own run never runs"

    rig.stack.note_speaker_drained(request.run_id)
    assert rig.switch.read() is False
    rig.stack.note_speaker_drained(queued)
    assert rig.switch.read() is True, "the run that spoke the joined turn mutes"
    gateway.release.set()
    await engine.drain()


@pytest.mark.asyncio
async def test_mute_yourself_merged_into_a_new_run_still_mutes(rig):
    gateway = _Hang()
    engine = _engine(rig, gateway)
    active, _ = await engine.submit(his("Reachy, mute yourself", 1))
    await asyncio.sleep(0)
    rig.clock.advance(1.0)
    merged, admission = await engine.submit(his("for a while please", 2))
    assert admission is Admission.RUN_NOW and merged != active, admission

    rig.stack.note_speaker_drained(active)
    assert rig.switch.read() is False, "the aborted run's end is not the acknowledgement's"
    rig.stack.note_speaker_drained(merged)
    assert rig.switch.read() is True
    gateway.release.set()
    await engine.drain()


@pytest.mark.asyncio
async def test_mute_yourself_on_a_refused_reply_still_mutes(rig):
    turn = Turn(text="mute yourself", trigger="voice", speaker="id:Ryan",
                run_id="r502refused01")
    assert (await rig.stack.decide(turn)).admit
    telemetry = BodyTelemetry(rig.store)
    telemetry.set_window_base(rig.stack.note_speaker_drained)
    telemetry.set_never_spoken(rig.stack.note_speaker_refused)
    parsed = v2.parse({"type": "speaker_report", "ts": "2026-11-16T12:00:00.000Z",
                       "run_id": "r502refused01", "end_reason": "refused",
                       "refused_why": "replaced", "samples_out": 0, "played_s": 0.0,
                       "device_rate": 16000})
    telemetry.speaker_report(parsed.data, session_id=SESSION)
    assert rig.switch.read() is True, "nothing was heard, and the mute is still set"
    rows = [r["json"] for r in rig.store.query("ledger", order="id asc")
            if r["json"].get("event") == row_keys.BODY_MUTE_BY_VOICE_EVENT]
    assert len(rows) == 1 and rows[0]["cause"]["run_id"] == "r502refused01"


def test_the_brain_binds_the_refused_report_to_the_gate():
    import inspect

    source = inspect.getsource(Brain._bind_speaker_base)
    assert "set_never_spoken(self._addressing_never_spoken)" in source
    assert "note_speaker_refused" in inspect.getsource(Brain._addressing_never_spoken)
