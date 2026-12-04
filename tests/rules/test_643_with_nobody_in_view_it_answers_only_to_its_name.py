"""BRIEF 643 (decision 243): with nobody in view it answers only to its name.

The live case (gx10-1, read-only): at 03:17:51Z speaker_1, with no binding,
said "Okay." into a room perception read fresh, camera working and empty
(n_present 0), and it was admitted as `addressing:question`: the robot's own
question (turn 42142, "... Have you got the words down or is that still
homework?", spoken inside a reply 1 h 43 m before) still held the floor,
because `question_floor` puts no clock on a question, and its other-speaker
test needs more than one person in the room.

The rule, in the addressing decision and in no second gate: a fresh room,
camera working, nobody in it and nobody held present admits an utterance only
when it carries the robot's name (`gates.name_in` over `all_names`, the sleep
name gate's matcher). A waiting question, an open conversation and a reply
window admit nothing there; the line is overheard, why `nobody-visible`; a
name-admitted line opens no window, so the next one needs the name again.
Blind is not empty: a dark camera or no perception admits as before and
the gate row says which (a row past room-sense's bound is unknown since 745
(4), and admits only the name). When the room empties, the robot's
waiting question stops holding the floor and goes back among the questions
it keeps for him (625's curiosity rows), to be asked when he is there. The
robot does not speak unprompted to an empty room.

Every clock derives from a row this file seeds; no date literal, no sleep.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.social import addressing as addr
from brain.social import question_floor as qf
from brain.social import rows as social_rows
from brain.store import Store
from brain.turn import Admission, Turn
from brain.turn.gates import VOICE_PRESENCE_GRACE_S, room_age

from mind import agenda, curiosity, pursuit
from tests.rules.test_359_a_glance_waits_only_for_the_one_it_was_aimed_at import Rig
from tests.rules.test_520_his_answer_to_the_robots_question_is_his_turn import (
    gate_rows,
    his_last,
    seed,
)

EPOCH = "e643"
#: Turns 42141 and 42142 as gx10-1 holds them: his line, the robot's reply
#: with its question.
HIS = "That's the name of the song."
ASKED = ("[EMOTION:happy] [LOOK:ryan] Fix You. Good pick, and it's an easy one to "
         "sing. Have you got the words down or is that still homework?")
QUESTION = "Have you got the words down or is that still homework?"
#: 03:17:51Z, 1 h 43 m 16 s after the question.
OKAY = "Okay."
WAITED_S = 6196.0
#: The words this landing names (read with a fallback so the pre-643 tree
#: fails on behaviour, not on a missing name).
NOBODY = getattr(social_rows, "ADDRESSING_WHY_NOBODY_VISIBLE", "nobody-visible")
LEFT = getattr(qf, "WHY_LEFT", "left")


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-643.db") as handle:
        yield handle


class Room(Rig):
    """359's rig with the room under the test's hand: who is in it, the
    camera, how old the row is, and who the room holds with no face."""

    def __init__(self, store, **room: Any) -> None:
        self.room: dict[str, Any] = {"people": ["id:Ryan"], "n_present": 1}
        self.room.update(room)
        self.stale = False
        super().__init__(store)
        self.stack.session_id = "reachy"

    def _room(self) -> None:
        payload = dict(self.room)
        now = self.at + self.elapsed
        payload["ts"] = now - (3 * 3600.0 if self.stale else 0.0)
        self.store.set("state", "room_now", {"json": payload}, writer="perception.room")

    def empty(self, **extra: Any) -> None:
        self.room = {"people": [], "n_present": 0, "unknowns": 0, **extra}
        self._room()

    def present(self) -> None:
        self.room = {"people": ["id:Ryan"], "n_present": 1, "names": ["Ryan"],
                     "identity_states": {"Ryan": "present"}}
        self._room()

    @property
    def wall(self) -> float:
        return self.at + self.elapsed


def started_long_ago(rig: Room) -> None:
    """652d: an empty room is evidence only once the buffer has run since the
    stack's start (nobody seen, "I know nothing" is not "empty")."""
    rig.advance(VOICE_PRESENCE_GRACE_S + 1.0)


def question_waiting(store) -> None:
    seed(store, [
        {"role": "user", "text": HIS, "source": "voice", "speaker": "speaker_1",
         "speaker_epoch": EPOCH, "run_id": "r513e"},
        {"role": "assistant", "text": ASKED, "speech_outcome": "spoken", "run_id": "r513e"},
    ])


def addressing(store) -> dict[str, Any]:
    return gate_rows(store)[-1]["detail"]["addressing"]


# ------------------------------------------------------ 1. the 03:17:51Z case


@pytest.mark.asyncio
async def test_THE_03_17_51_CASE_a_nameless_line_in_a_fresh_empty_room_is_not_admitted(store):
    """RED on the pre-643 tree: admitted `addressing:question` by a question
    1 h 43 m old. MUTATION: drop the empty-room clause from `step_voice`."""
    rig = Room(store)
    question_waiting(store)
    rig.advance(WAITED_S)
    rig.empty()
    #: the floor would still hold it open: that is what the rule overrides
    assert qf.read(store, session_id="reachy", text=OKAY, speaker="speaker_1",
                   speaker_epoch=EPOCH, n_present=0, wall=rig.wall)[:2] == (
        True, qf.WHY_QUESTION)

    assert await rig.say(OKAY, speaker_epoch=EPOCH) is Admission.DROPPED
    assert rig.gateway.calls == 0
    assert his_last(rig) == "overheard"
    gate = gate_rows(store)[-1]
    assert gate["admit"] is False
    assert gate["gate"] == f"addressing:{NOBODY}"
    assert addressing(store)["room"] == NOBODY


@pytest.mark.asyncio
async def test_the_same_line_with_the_name_is_admitted(store):
    rig = Room(store)
    question_waiting(store)
    rig.advance(WAITED_S)
    rig.empty()
    assert await rig.say("Okay Reachy.", speaker_epoch=EPOCH) is not Admission.DROPPED
    assert his_last(rig) == "voice"
    assert gate_rows(store)[-1]["admit"] is True


@pytest.mark.asyncio
async def test_an_open_conversation_admits_nothing_nameless_in_an_empty_room(store):
    """An open conversation is no exception either. RED on the pre-643 tree
    (the OPEN state admitted it)."""
    rig = Room(store)
    assert await rig.say("Reachy, are you there?") is not Admission.DROPPED
    assert rig.stack.addressing.open
    #: past the presence grace, which still holds him for a moment
    rig.advance(VOICE_PRESENCE_GRACE_S + 1.0)
    rig.empty()
    assert rig.stack.addressing.open
    assert await rig.say("never mind then") is Admission.DROPPED
    assert his_last(rig) == "overheard"


@pytest.mark.asyncio
async def test_robot_is_not_its_name(store):
    """The name is the sleep gate's list (`all_names`); 228's `robot` opener
    is not the robot's name."""
    rig = Room(store)
    started_long_ago(rig)
    rig.empty()
    assert await rig.say("okay robot") is Admission.DROPPED


# ------------------------------------------------ 2. blind is not empty


@pytest.mark.asyncio
#: BRIEF 745 (4): a row past room-sense's bound (60 s) no longer admits: it is
#: `room-unknown` and only the name admits there
#: (`test_745_a_stale_room_is_not_presence.py`). This rig's stale row is 3 h.
@pytest.mark.parametrize("blind, word", [("camera", "camera-dark")])
async def test_a_dark_camera_or_a_stale_row_admits_with_its_why(store, blind, word):
    """RED on the pre-643 tree: admitted, but no row said the room could not
    be seen. MUTATION: read a dark camera as an empty room."""
    rig = Room(store)
    question_waiting(store)
    rig.advance(WAITED_S)
    if blind == "camera":
        rig.empty(camera_ok=False)
    else:
        rig.stale = True
        rig.empty()
        assert not room_age(store.get("state", "room_now")["json"], rig.wall).fresh
    assert await rig.say(OKAY, speaker_epoch=EPOCH) is not Admission.DROPPED
    assert his_last(rig) == "voice"
    seen = addressing(store)
    assert seen["why"] == social_rows.ADDRESSING_BY_QUESTION
    assert seen["room"] == word


@pytest.mark.asyncio
async def test_no_perception_at_all_admits_and_says_so(store):
    rig = Room(store)
    question_waiting(store)
    rig.advance(WAITED_S)
    store.set("state", "room_now", {"json": {}}, writer="perception.room")
    assert await rig.say(OKAY, speaker_epoch=EPOCH) is not Admission.DROPPED
    assert addressing(store)["room"] == "no-perception"


# ------------------------------------- held present: a face lost is not gone


@pytest.mark.asyncio
async def test_held_present_with_his_face_lost_admits(store):
    """No face in the count, but the room holds him (`identity_states`,
    perception's tri-state: `uncertain` within the linger) -- rulings 94 and
    103: a lost track is "cannot see", never "left". MUTATION: read the
    count alone."""
    rig = Room(store)
    question_waiting(store)
    rig.advance(30.0)
    rig.empty(identity_states={"Ryan": "uncertain"})
    assert await rig.say(OKAY, speaker_epoch=EPOCH) is not Admission.DROPPED
    assert his_last(rig) == "voice"
    assert addressing(store)["room"] == "held"


@pytest.mark.asyncio
async def test_a_moment_after_he_was_seen_he_is_still_held_present(store):
    """The presence grace (`BRAIN_GATE_PRESENCE_GRACE_S`): one empty snapshot
    a few seconds after a present one must never deafen a live exchange."""
    rig = Room(store)
    question_waiting(store)
    assert await rig.say("Hm, let me think.", speaker_epoch=EPOCH) is not Admission.DROPPED
    rig.advance(5.0)
    rig.empty()
    assert await rig.say("yes, mostly", speaker_epoch=EPOCH) is not Admission.DROPPED
    assert addressing(store)["room"] == "recent-presence-grace"


# ------------------------- after a name in an empty room, the name again


@pytest.mark.asyncio
async def test_after_a_name_admitted_reply_in_an_empty_room_the_next_needs_the_name(store):
    """RED on the pre-643 tree: the name OPENED the conversation and the next
    nameless line was admitted inside it. MUTATION: let the name open in an
    empty room."""
    rig = Room(store)
    started_long_ago(rig)
    rig.empty()
    assert await rig.say("Reachy, what's the weather?") is not Admission.DROPPED
    assert not rig.stack.addressing.open
    assert rig.stack.addressing.window_left(rig.clock.now()) is None
    rig.advance(4.0)
    rig.empty()
    assert await rig.say("and tomorrow?") is Admission.DROPPED
    assert his_last(rig) == "overheard"
    assert await rig.say("Reachy, and tomorrow?") is not Admission.DROPPED


# --------------------------- 3. he leaves: the question waits for him


async def _leave(rig: Room) -> None:
    """The room empties and stays empty past the absence hysteresis; the
    social tick reports it, as `MomentTask._tick_addressing` does, and the
    job it starts off the loop is awaited."""
    rig.empty()
    rig.stack.note_tick(present=False)
    #: 652d: past the hysteresis AND the buffer -- the room is empty only on
    #: evidence (his direction never known here, so the buffer alone decides)
    rig.advance(max(addr.ABSENCE_HYSTERESIS_S, VOICE_PRESENCE_GRACE_S) + 1.0)
    rig.empty()
    rig.stack.note_tick(present=False)
    settle = getattr(rig.stack, "settle_question_left", None)  # absent before 643
    if settle is not None:
        await settle()


def _floor(rig: Room, text: str = OKAY) -> tuple[bool, str]:
    return qf.read(rig.store, session_id="reachy", text=text, speaker="speaker_1",
                   speaker_epoch=EPOCH, n_present=1, wall=rig.wall)[:2]


@pytest.mark.asyncio
async def test_a_departure_closes_the_questions_opening_and_it_is_offered_on_return(store):
    """RED on the pre-643 tree: the question held the floor through his
    absence, so the first nameless line after he came back was admitted as
    its answer, and nothing kept the question for him. MUTATION: drop the
    `left` clause from `question_floor.floor`, or the return to the
    curiosity rows from `question_floor.left`."""
    from brain.social import moment as moment_mod

    from tests.rules.pages_harness import his_turn
    from tests.rules.test_585_an_armed_question_reaches_him import _quiet_settled, _task

    rig = Room(store)
    rig.present()
    question_waiting(store)
    assert _floor(rig) == (True, qf.WHY_QUESTION)

    await _leave(rig)
    assert _floor(rig) == (False, LEFT)
    kept = [(k, r) for k, r in curiosity.open_rows(store)
            if QUESTION.lower().rstrip("?") in str(r.get("question") or "").lower()]
    assert len(kept) == 1, curiosity.open_rows(store)
    key, row = kept[0]
    assert pursuit.route_of(key, row) == pursuit.ROUTE_ASKED
    #: one event: a second empty tick does not return it twice
    rig.advance(5.0)
    rig.empty()
    rig.stack.note_tick(present=False)
    assert await rig.stack.settle_question_left() is None, "a second job ran"
    assert len([1 for k, _ in curiosity.open_rows(store) if k == key]) == 1

    #: he is back: a nameless line is no longer the question's answer
    rig.advance(60.0)
    rig.present()
    rig.stack.note_tick(present=True)
    assert await rig.say(OKAY, speaker_epoch=EPOCH) is Admission.DROPPED
    assert his_last(rig) == "overheard"

    #: ...and once the talk has paused, the question is offered to him
    #: again: an agenda item that is due at the quiet opening, at its full
    #: want, and the decider's act is on that question.
    his_turn(store, "right, that's done")
    wall = rig.wall + moment_mod.HIS_TURN_FADE_S + 1.0
    store.set("state", "room_now", {"json": {
        "ts": wall, "people": ["id:Ryan"], "names": ["Ryan"], "n_present": 1,
        "identity_states": {"Ryan": "present"}}}, writer="perception.room")
    agenda.collect(store, now=wall, writers=(pursuit,))
    state = agenda.load(store, now=wall)
    items = [r for r in state["items"] if r.get("store_key") == key]
    assert items, "the question he left behind is not on the agenda"
    assert agenda.due_refusal(state, items[0], now=wall, moment=social_rows.OPENING_QUIET_SETTLED,
                              present=["id:Ryan"]) == ""
    assert curiosity.effective_salience(curiosity.open_rows(store)[0][1], wall) == \
        pytest.approx(curiosity.SPIKE_SALIENCE, abs=0.05)
    acted = [d for d in _quiet_settled(_task(store, wall), 7) if d.get("act")]
    assert acted and all(key in (d.get("store_key"), d.get("candidate_why")) for d in acted), \
        acted


@pytest.mark.asyncio
async def test_a_blind_room_is_no_departure(store):
    """A stale row says nothing about whether he left: the question holds."""
    rig = Room(store)
    rig.present()
    question_waiting(store)
    rig.stale = True
    await _leave(rig)
    assert _floor(rig) == (True, qf.WHY_QUESTION)


# ------------------------------ 4. no unprompted speech to an empty room


@pytest.mark.asyncio
@pytest.mark.parametrize("trigger", ["proactive", "iv_proposal_deliver", "ritual"])
async def test_no_unprompted_speech_to_an_empty_room(store, trigger):
    """The robot's own spoken turns (`states.SPOKEN_ROBOT_TRIGGERS` that are
    its own, and `ritual`) are refused while the room reads fresh and empty,
    why `nobody-visible`; with him there, or the room unseen, they run."""
    rig = Room(store)
    started_long_ago(rig)
    rig.empty()
    decision = await rig.stack.decide(Turn(text="(speak first)", trigger=trigger))
    assert decision.admit is False
    assert decision.which.endswith(NOBODY)

    rig.present()
    assert (await rig.stack.decide(Turn(text="(speak first)", trigger=trigger))).admit
    rig.stale = True
    rig.empty()
    assert (await rig.stack.decide(Turn(text="(speak first)", trigger=trigger))).admit


@pytest.mark.asyncio
async def test_a_timer_and_an_inner_life_pass_are_not_refused_in_an_empty_room(store):
    """His timer (535: "even if nobody is around") is his reaching, and the
    inner life is never spoken."""
    rig = Room(store)
    rig.empty()
    for trigger in ("timer", "inner_life"):
        assert (await rig.stack.decide(Turn(text="(pass)", trigger=trigger))).admit, trigger


def test_nobody_visible_is_one_word():
    """The verdict, the room reading and `presence_decision` say one word."""
    from brain.turn import gates

    empty = {"ts": 1000.0, "camera_ok": True, "people": [], "unknowns": 0}
    assert gates.presence_decision(empty, 1000.0, fresh_s=60.0) == (False, NOBODY)
    assert gates.ROOM_NOBODY == NOBODY


# ------------- (c) refused for nobody visible: no stir, no wake (planning)


def _dozing(store, *, rest_mode: str = "enforce"):
    """A gate stack whose rest scalar is in the resting band, the room fresh
    and empty, the clocks derived from a row this file seeds."""
    import dataclasses

    from brain.turn import ManualClock
    from brain.turn.gates import REST_REST_AT, GateConfig, GateStack

    at = qf_seed_wall(store)
    clock = ManualClock(at)
    #: 652d: the stack started the buffer before the row, so the empty room
    #: is evidence and not "I know nothing"
    now = [at - VOICE_PRESENCE_GRACE_S - 1.0]
    stack = GateStack(config=dataclasses.replace(
        GateConfig(), rest_mode=rest_mode, floor_mode="off", addressing_mode="enforce",
        wake_names=("Reggie", "Reachy"), wake_aliases=()),
        store=store, clock=clock, wall_clock=lambda: now[0])
    now[0] = at
    stack.rest.tick(clock.now())
    stack.rest.w = REST_REST_AT - 0.01
    stack.rest._recompute(clock.now())
    assert stack.rest.resting
    store.set("state", "room_now", {"json": {"ts": at, "camera_ok": True, "people": [],
                                             "unknowns": 0}}, writer="perception.room")
    return stack


def qf_seed_wall(store) -> float:
    from tests.rules.pages_harness import wall

    return wall(store)


@pytest.mark.asyncio
async def test_a_nameless_line_into_an_empty_room_stirs_and_wakes_nothing(store):
    """Planning's ruling (c): refused as `nobody-visible`, the line stirs
    nothing and wakes nothing -- the check sits ahead of the rest stir and the
    early wake, as the old order had it ("an empty-room drop never stirs the
    sleeper"). RED on e681473f: the rest gate stirred first (`rest:stir`, a
    rest frame, W raised). MUTATION: move the check back behind the rest gate."""
    stack = _dozing(store)
    w, depth = stack.rest.w, stack.rest.depth
    decision = await stack.decide(Turn(text="a voice from the television", speaker="tv"))
    assert decision.admit is False
    assert decision.which == f"addressing:{NOBODY}"
    assert decision.frames == (), decision.frames
    assert stack.rest.w == w and stack.rest.depth == depth
    assert stack.rest.resting


@pytest.mark.asyncio
async def test_the_name_into_an_empty_room_still_wakes_it(store):
    """The name gate's wake, unchanged: the name is answered and wakes it."""
    stack = _dozing(store)
    decision = await stack.decide(Turn(text="Reachy, wake up", speaker="speaker_1"))
    assert decision.admit
    assert not stack.rest.resting
    assert any(f.get("type") == "rest" for f in decision.frames), decision.frames
