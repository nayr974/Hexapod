"""BRIEF 387 (1): overheard speech is not his turn.

The evening read of 2026-11-06: the "Fix You" lyrics (18:03 to 18:51Z) counted
as his turn for the aside deferral, and `mind.say` counted 30 "voice turn"
refusals in a child that heard only overheard turns. The cause is the speech
ONSET: an utterance the addressing classifier stores as `overheard` buys no
run, so nothing clears the onset before its 30 s ceiling, and every reader of
"his turn" (`moment.his_turn_live`, `moment.his_speech_live`, the voice
admission behind the `mind.say` valve) read the busy onset as his.

Built: the classifier's ruling is kept on the onset (`OnsetWriter.note_overheard`,
noted by the run engine's gate-drop branch), carried on the scene as
`onset_overheard`, and refused by all three readers -- while an onset NOT yet
ruled still defers, so nothing talks over him before the classifier has spoken,
and an addressed voice turn is his turn exactly as before.

Every arm drives the real `OnsetWriter`, the real `SceneTask`, the real
`RunEngine` and the real `SayTask` on a real store under tmp_path.
"""

from __future__ import annotations

import time
from typing import Any

import pytest
from brain.row_keys import ROOM_STATE_KEY
from brain.scheduler.hold import SpeechHold
from brain.social import moment as moment_mod
from brain.social import scene as scene_mod
from brain.store import Store
from brain.turn import GateDecision, Turn
from brain.voice_admission import VoiceAdmission
from mind.common import iso

from brain import speaking_state, speech_onset

from .test_364_what_it_wants_to_say_is_deliberated import (
    anchor,
    build,
    one,
    seed_room,
)
from .test_run_engine import ScriptedGateway, make_engine

SESSION = "reachy"


@pytest.fixture()
def store(tmp_path):
    """A real store under tmp_path, NOT named `hexapod.db`."""
    with Store.open(tmp_path / "bench-387.db") as handle:
        yield handle


@pytest.fixture()
def onset(tmp_path):
    """A fresh process-wide onset writer, restored after the arm."""
    speaking_before = speaking_state.WRITER
    speaking_state.WRITER = speaking_state.SpeakingWriter()
    writer = speech_onset.OnsetWriter(str(tmp_path / "speech-onset.json"))
    before = speech_onset.set_writer(writer)
    writer.start()
    #: BRIEF 389: a ruling is keyed by the session's commit mark, a process
    #: singleton; another file's mark must not key this file's rulings.
    from brain.turn.committed import COMMITS

    COMMITS.clear()
    yield writer
    COMMITS.clear()
    speech_onset.set_writer(before)
    speaking_state.WRITER = speaking_before


def _speech(writer: speech_onset.OnsetWriter) -> None:
    """The VAD's trigger: somebody in the room has begun to speak."""
    at = time.time()
    writer.note_onset(first_voiced_wall=at, open_wall=at, session_id=SESSION)


def _ruled_overheard(writer: speech_onset.OnsetWriter) -> None:
    """The classifier's ruling, through the writer's own door."""
    assert writer.note_overheard(session_id=SESSION) is True


def _room(store) -> None:
    store.set("state", ROOM_STATE_KEY, {"json": {
        "ts": iso(time.time()), "camera_ok": True, "camera": "ok", "people": 1,
        "unknowns": 0, "n_present": 1, "names": ["Ryan"],
        "identity_states": {"Ryan": "present"}, "events": [], "gist": None,
        "roster": [{"key": "id:Ryan", "identity": "Ryan", "pid": None,
                    "attentive": False, "present_s": 30.0}]}},
        writer="perception.room")


def _conversation(store) -> dict[str, Any]:
    """The scene's conversation block, from the REAL scene task's reading."""
    _room(store)
    task = scene_mod.SceneTask(store, scene_mod.SceneFeed())
    scene = task.compute()
    assert scene is not None
    return scene["conversation"]


def _his_turn(store) -> None:
    store.append("turns", {"session_id": SESSION, "role": "user", "text": "hey robot",
                           "speaker": "speaker_1", "source": "voice"},
                 writer="brain.turn.engine")


def _admission(*, voice_in_flight: bool = False) -> VoiceAdmission:
    engine = type("E", (), {"voice_in_flight": lambda self: voice_in_flight})()
    brain = type("B", (), {"engine": engine, "_record_swallow": None,
                           "_speech_hold": lambda self: None})()
    return VoiceAdmission(brain)


# ------------------------------------------ the scene: his_turn_live, his_speech_live


def test_an_overheard_turn_does_not_make_it_his_turn(store, onset):
    """WHAT REDS THIS (pre-387): the onset has no ruling, the scene carries none,
    and a busy onset is his turn whatever the classifier said."""
    _speech(onset)
    _ruled_overheard(onset)
    conv = _conversation(store)
    assert conv["onset_busy"] is True, "the room IS speaking"
    assert conv["onset_overheard"] is True
    assert moment_mod.his_turn_live(conv) is False
    assert moment_mod.his_speech_live(conv) is False


def test_an_onset_not_yet_ruled_still_defers(store, onset):
    """Nothing talks over him before the classifier has spoken: an unruled onset
    is his, and a NEW onset after an overheard ruling is a new question."""
    _speech(onset)
    conv = _conversation(store)
    assert conv["onset_overheard"] is False
    assert moment_mod.his_turn_live(conv) is True
    assert moment_mod.his_speech_live(conv) is True
    _ruled_overheard(onset)
    _speech(onset)
    again = _conversation(store)
    assert again["onset_overheard"] is False
    assert moment_mod.his_turn_live(again) is True


def test_an_addressed_voice_turn_is_his_turn(store, onset):
    """His addressed turn is stored `source='voice'`; it is his turn, onset or
    not, ruled or not -- the ruling refuses an onset, never his turn."""
    _speech(onset)
    _ruled_overheard(onset)
    _his_turn(store)
    conv = _conversation(store)
    assert conv["onset_overheard"] is True, "the onset was ruled overheard..."
    assert conv["since_last_turn_end_s"] is not None
    assert moment_mod.his_turn_live(conv) is True, "...and his turn is still his"


def test_a_run_bound_to_the_onset_is_his_whatever_the_ruling(onset):
    _speech(onset)
    _ruled_overheard(onset)
    state = type("S", (), {"stored": "PENDING", "terminal": False})()
    onset.note_run_state(run_id="r-387", session_id=SESSION, trigger="voice", state=state)
    assert onset.snapshot()["overheard"] is False


# ------------------------------------------------ the engine notes the ruling


class _Overhears:
    """The addressing gate's enforced drop, as `GateStack._apply` returns it."""

    def decide(self, turn: Turn) -> GateDecision:
        return GateDecision(False, "addressing:overheard", "not addressed",
                            overhear=True)


@pytest.mark.asyncio
async def test_the_engine_marks_the_onset_when_the_classifier_overhears(store, onset):
    """WHAT REDS THIS (pre-387): the drop wrote its `overheard` row and left
    the onset busy and unruled until its ceiling."""
    from brain.turn.clock import ManualClock

    engine, _sink = make_engine(store, ScriptedGateway([]), ManualClock(1000.0),
                                gate=_Overhears())
    _speech(onset)
    run_id, _admission_state = await engine.submit(
        Turn(text="when you try your best but you don't succeed", session_id=SESSION))
    assert run_id is None
    assert [r["source"] for r in store.query("turns")] == ["overheard"]
    snap = onset.snapshot()
    assert snap["busy_effective"] is True and snap["overheard"] is True
    assert snap["ruled_overheard"] == 1


# --------------------------------------------- mind.say: the "voice turn" refusal


@pytest.mark.asyncio
async def test_an_overheard_turn_does_not_refuse_mind_say(store, onset):
    """WHAT REDS THIS (pre-387): the valve's admission read the busy onset, so
    `mind.say` refused as "voice turn" for as long as the room spoke."""
    now = anchor(store)
    seed_room(store, now)
    hold = SpeechHold(clock=lambda: now)
    hold.admission = _admission().busy
    _speech(onset)
    _ruled_overheard(onset)
    task, sent = build(store, now, one(), held=hold.held)
    out = await task.tick()
    assert out.get("why") != "voice turn", out
    assert out["status"] == "asked", out
    assert len(sent) == 1, "the question went to the tier"
    assert task.health()["not_asked"]["voice turn"] == 0


@pytest.mark.asyncio
async def test_an_addressed_voice_turn_refuses_mind_say(store, onset):
    """His voice run in flight -- and an onset not yet ruled -- still refuse."""
    now = anchor(store)
    seed_room(store, now)
    for admission, ruled in ((_admission(voice_in_flight=True), True),
                             (_admission(), False)):
        hold = SpeechHold(clock=lambda: now)
        hold.admission = admission.busy
        _speech(onset)
        if ruled:
            _ruled_overheard(onset)
        task, sent = build(store, now, one(), held=hold.held)
        out = await task.tick()
        assert out == {"status": "not asked", "why": "voice turn"}, out
        assert sent == []
