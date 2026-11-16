"""Brief 501 (decision 190): "mute yourself" turns on the console mute.

Ryan: "In addition to the "be quiet" feature where it goes back to overhearing
things, add a "mute yourself" command that turns on the actual microphone
mute".

THE MUTE is the console's, `state.mute`, whose one writer is
`brain/body/mute.py:MuteSwitch.set` (source `voice`). THE RECOGNITION is the
gate's, on the same route as "be quiet" (`turn/gates.py`, after the addressing
gate has admitted his voice turn). THE ORDER: the turn carries a line asking
for one short acknowledgement, and the mute goes on when the Pi's
`speaker_report` for that turn's run lands (`GateStack.note_speaker_drained`),
never before. One `body.mute_by_voice` row names the turn.

Everything here runs on doubles: a temp-file store, a list for a hub. Nobody
mutes or unmutes the live mic as a test.
"""

from __future__ import annotations

import dataclasses
import functools
import types
from typing import Any

import pytest
from brain.app import Brain
from brain.body import mute as mutemod
from brain.body.mute import MUTE_KNOB, MUTE_STATE_KEY, MUTE_STATE_TABLE, MuteSwitch
from brain.decision import questions as q
from brain.decision.client import Decision
from brain.social import addressing as addr
from brain.social import rows as social_rows
from brain.store import Store
from brain.turn import ManualClock, Turn
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack

from brain import row_keys

T0 = 1_000.0
WALL = 1_761_000_000.0
RUN = "r501ack000001"
#: Pre-501 there is no such row or source; spelled here so every arm fails on
#: what the robot DID rather than on a missing import.
EVENT = getattr(row_keys, "BODY_MUTE_BY_VOICE_EVENT", "body.mute_by_voice")
SOURCE_VOICE = getattr(mutemod, "SOURCE_VOICE", "voice")


class _Hub:
    """`ConsoleAPI.broadcast`'s shape: `(frame, session) -> clients`."""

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


@pytest.fixture()
def rig(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        hub = _Hub()
        switch = MuteSwitch(store, broadcast=hub.broadcast, writer="brain.body")
        withdrawn: list[tuple[str, float]] = []
        cfg = dataclasses.replace(GateConfig(), presence_mode=MODE_OFF,
                                  rest_mode=MODE_OFF, floor_mode=MODE_OFF,
                                  addressing_mode=MODE_ENFORCE)
        stack = GateStack(config=cfg, store=store, clock=ManualClock(T0),
                          wall_clock=lambda: WALL)
        #: A conversation he has opened, as every "be quiet" test starts.
        stack.addressing = addr.step_wake(addr.closed(T0), who="id:Ryan", now=T0).state
        stack.bind(withdraw=lambda who, for_s: withdrawn.append((who, for_s)),
                   ask_dismissal=lambda text: _decision(q.DISMISSAL_YES))
        #: The app's own seam, over a brain-shaped object holding the switch.
        seam = getattr(Brain, "_voice_mute", None)
        if seam is not None:
            stack.bind(mute_by_voice=functools.partial(
                seam, types.SimpleNamespace(mute=switch)))
        yield types.SimpleNamespace(store=store, hub=hub, switch=switch,
                                    stack=stack, withdrawn=withdrawn)


def voice(text: str, *, run_id: str = RUN, trigger: str = "voice") -> Turn:
    return Turn(text=text, trigger=trigger, speaker="id:Ryan", run_id=run_id)


async def say(rig: Any, turn: Turn) -> Any:
    return await rig.stack.decide(turn)


def drained(rig: Any, run_id: str = RUN) -> None:
    """The Pi's `speaker_report` for `run_id`: the acknowledgement's audio ended."""
    rig.stack.note_speaker_drained(run_id)


def one_person_in_the_room(rig: Any) -> None:
    """A fresh roster of one, so a CLOSED conversation's speech is judged
    overheard rather than admitted by the roster's fail-open."""
    rig.store.set("state", "room_now", {"json": {
        "ts": WALL, "camera_ok": True, "people": 1, "unknowns": 0}},
        writer="perception.room")


def mute_rows(store: Any) -> list[dict]:
    return [r["json"] for r in store.query("ledger", order="id asc")
            if r["json"].get("event") == EVENT]


def muted(rig: Any) -> bool:
    return rig.switch.read()


# =========================================================================
# the brief's five tests
# =========================================================================


@pytest.mark.asyncio
async def test_1_mute_yourself_in_his_voice_turn_sets_the_mute_by_voice_and_one_row(rig):
    turn = voice("Reachy, mute yourself.")
    decision = await say(rig, turn)
    assert decision.admit, "his turn is answered: the acknowledgement"
    assert turn.system_context and "mute" in turn.system_context.lower(), \
        "the reply is asked for one short acknowledgement"
    drained(rig)

    assert muted(rig) is True
    assert rig.store.get(MUTE_STATE_TABLE, MUTE_STATE_KEY)["json"] is True
    assert rig.store.get("knobs", MUTE_KNOB)["value"] == 1, "the console's mirror"
    assert rig.hub.frames == [({"type": "mute", "muted": True}, None)]
    rows = mute_rows(rig.store)
    assert len(rows) == 1, rows
    line = rows[0]
    assert line["action"] == "mute" and line["muted"] is True
    assert line["source"] == SOURCE_VOICE
    cause = line["cause"]
    assert cause["run_id"] == RUN, "the row names the turn that caused it"
    assert cause["who"] == "id:Ryan"
    assert cause["phrase_index"] == 0
    assert rig.withdrawn == [], "mute yourself is not a dismissal"
    drained(rig)
    assert len(mute_rows(rig.store)) == 1, "a request is acted on once"


@pytest.mark.parametrize(("text", "index"), [
    ("mute yourself", 0),
    ("Mute your microphone please", 1),
    ("could you mute your mic", 1),
    ("Mute the mic, Reachy.", 2),
    ("mute the microphone", 2),
])
def test_1b_the_plain_variants_are_recognised(text, index):
    assert addr.mute_request_in(text) == index


@pytest.mark.parametrize("text", [
    "unmute yourself", "be quiet", "don't mute yourself", "do not mute the mic",
    "the mute button", "I muted the TV", "",
])
def test_1c_what_is_not_a_mute_request(text):
    assert addr.mute_request_in(text) is None


@pytest.mark.asyncio
async def test_2_be_quiet_still_does_only_what_it_did(rig):
    turn = voice("Be quiet, Reachy.")
    await say(rig, turn)
    drained(rig)

    assert rig.withdrawn == [("id:Ryan", 1800.0)], "the dismissal is unchanged"
    assert rig.stack.addressing.state == social_rows.ADDRESSING_CLOSED
    assert turn.system_context is None
    assert muted(rig) is False
    assert rig.store.get(MUTE_STATE_TABLE, MUTE_STATE_KEY) is None, "never written"
    assert rig.hub.frames == []
    assert mute_rows(rig.store) == []
    await _his_next_request_does_mute(rig)


@pytest.mark.asyncio
async def test_3_overheard_speech_sets_nothing(rig):
    """Not addressed to the robot: the conversation is CLOSED and no name."""
    one_person_in_the_room(rig)
    rig.stack.addressing = addr.closed(T0)
    turn = voice("so then she said mute yourself")
    decision = await say(rig, turn)
    assert not decision.admit and decision.overhear, "stored as overheard"
    drained(rig)

    assert muted(rig) is False
    assert mute_rows(rig.store) == []
    assert rig.hub.frames == []
    await _his_next_request_does_mute(rig)


@pytest.mark.asyncio
async def test_3b_the_robots_own_speech_sets_nothing(rig):
    """A robot-origin turn (its own remark) carrying the phrase, and the robot's
    own reply's report for a run nobody asked about: neither mutes."""
    turn = voice("Maybe I should mute yourself, ha.", trigger="proactive",
                 run_id="r501remark001")
    await say(rig, turn)
    drained(rig, "r501remark001")
    drained(rig, "r501otherreply")

    assert muted(rig) is False
    assert mute_rows(rig.store) == []
    await _his_next_request_does_mute(rig)


@pytest.mark.asyncio
async def test_3c_shadow_mode_overheard_speech_sets_nothing(rig):
    """In shadow the gate admits what it would have dropped; the mute does not
    ride a turn the gate judged overheard."""
    rig.stack.config = dataclasses.replace(rig.stack.config, addressing_mode="shadow")
    one_person_in_the_room(rig)
    rig.stack.addressing = addr.closed(T0)
    decision = await say(rig, voice("she told him to mute yourself"))
    assert decision.admit
    drained(rig)
    assert muted(rig) is False
    assert mute_rows(rig.store) == []
    rig.stack.config = dataclasses.replace(rig.stack.config, addressing_mode=MODE_ENFORCE)
    await _his_next_request_does_mute(rig)


async def _his_next_request_does_mute(rig: Any) -> None:
    """Each "nothing" arm is followed by this one, so a gate that mutes on no
    request at all (the pre-501 robot) cannot pass a test of restraint."""
    rig.stack.addressing = addr.step_wake(addr.closed(T0), who="id:Ryan", now=T0).state
    await say(rig, voice("mute yourself", run_id="r501second001"))
    drained(rig, "r501second001")
    assert muted(rig) is True, "his own request does mute"
    assert len(mute_rows(rig.store)) == 1


@pytest.mark.asyncio
async def test_4_the_mute_is_set_after_the_acknowledgements_audio_ends(rig):
    await say(rig, voice("mute the mic"))
    assert muted(rig) is False, "not at the gate: the acknowledgement is still owed"
    assert rig.hub.frames == []
    rig.stack.note_speech_ended("drained", RUN)
    assert muted(rig) is False, "the gateway's drain is not the room's end"
    drained(rig, "r501earlierreply")
    assert muted(rig) is False, "another reply's audio ending is not this one's"
    drained(rig)
    assert muted(rig) is True
    assert mute_rows(rig.store)[0]["cause"]["run_id"] == RUN


@pytest.mark.asyncio
async def test_5_a_leave_after_it_releases_the_mute_as_489_does(rig):
    await say(rig, voice("mute yourself"))
    drained(rig)
    assert muted(rig) is True
    leave = {"event": row_keys.PERSON_LEAVE, "at": "later", "key": "id:Ryan",
             "identity": "Ryan"}
    #: The leave's instant is derived from the mute's own row: a minute after it.
    row = rig.store.get(MUTE_STATE_TABLE, MUTE_STATE_KEY)
    at = (mutemod._epoch(row.get("updated_at")) or 0.0) + 60.0
    released = rig.switch.release_on_leave(leave, row_id=42, ts=at)
    assert released is not None and released["source"] == mutemod.SOURCE_LEAVE
    assert muted(rig) is False
    assert rig.hub.frames[-1] == ({"type": "mute", "muted": False}, None)


@pytest.mark.asyncio
async def test_6_the_gate_off_recognises_nothing(rig):
    """Like "be quiet": with the addressing gate off nothing judges whether the
    sentence was the robot's, so nothing mutes."""
    rig.stack.config = dataclasses.replace(rig.stack.config, addressing_mode=MODE_OFF)
    turn = voice("mute yourself")
    await say(rig, turn)
    drained(rig)
    assert turn.system_context is None
    assert muted(rig) is False
    rig.stack.config = dataclasses.replace(rig.stack.config, addressing_mode=MODE_ENFORCE)
    await _his_next_request_does_mute(rig)


def test_7_the_source_and_the_row_are_declared():
    assert mutemod.SOURCE_VOICE == "voice"
    assert mutemod.SOURCE_VOICE in mutemod.MUTE_SOURCES
    assert row_keys.BODY_MUTE_BY_VOICE_EVENT == "body.mute_by_voice"
    assert row_keys.BODY_MUTE_BY_VOICE_EVENT in row_keys.BODY_EVENTS


def test_8_the_brain_binds_the_seam_and_the_room_end_reaches_the_gate():
    """The wiring, read off the source (a whole `Brain` is not built here):
    the gate stack is bound to `Brain._voice_mute`, and the Pi's speaker
    report reaches `GateStack.note_speaker_drained` through the window-base
    hook 260 installed."""
    import ast
    import inspect

    import brain.app as app_mod

    tree = ast.parse(inspect.getsource(app_mod))
    bound = [kw.value for node in ast.walk(tree) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute) and node.func.attr == "bind"
             for kw in node.keywords if kw.arg == "mute_by_voice"]
    assert len(bound) == 1
    assert isinstance(bound[0], ast.Attribute) and bound[0].attr == "_voice_mute"
    assert "note_speaker_drained" in inspect.getsource(Brain._addressing_speaker_base)
    assert "set_window_base(self._addressing_speaker_base)" in inspect.getsource(
        Brain._bind_speaker_base)
