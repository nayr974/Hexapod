"""Brief 511: a "mute yourself" he barges over still mutes.

501 set the mute when the Pi's speaker report for the acknowledgement's run
landed. A barge cut that acknowledgement, and the mute he asked for rode on
it: a report that came back `cancelled` set it before his barging words were
read (so "no, don't" could not take it back), and a cut with no report at all
-- an abort before any audio, a queued request dropped by the barge, a TTS
engine that could not speak -- never set it.

Now the request is held apart from the spoken acknowledgement. A cut or a
failed acknowledgement still ends in the microphone muted and one
`body.mute_by_voice` row that says the acknowledgement was cut (`ack`); a cut
by his barge waits for his barging words, and the one case that does not mute
is those words taking it back, which writes its own row,
`body.mute_taken_back`. No timer is added.

Everything here runs on the switch's double (a temp-file store, a list for a
hub). Nobody mutes or unmutes the live mic as a test.
"""

from __future__ import annotations

import asyncio
import dataclasses
import functools
import inspect
import types
from typing import Any

import pytest
from brain.app import Brain
from brain.body.mute import MuteSwitch
from brain.body.telemetry import BodyTelemetry
from brain.social import addressing as addr
from brain.speaking_state import SpeakingWriter
from brain.store import Store
from brain.turn import ManualClock, Turn
from brain.turn.engine import Admission, RunEngine
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack
from brain.turn.states import RunState
from brain.turn.turns import Run

from brain import row_keys

T0 = 1_000.0
WALL = 1_761_000_000.0
SESSION = "s511"
RUN = "r511ack000001"
BARGE = "r511barge0001"
EVENT = row_keys.BODY_MUTE_BY_VOICE_EVENT
#: Pre-511 there is no such row; spelled here so the arms fail on what the
#: robot DID rather than on a missing import.
TAKEN_BACK = getattr(row_keys, "BODY_MUTE_TAKEN_BACK_EVENT", "body.mute_taken_back")


class _Hub:
    def __init__(self) -> None:
        self.frames: list[tuple[dict, Any]] = []

    def broadcast(self, frame: dict, session: Any = None) -> int:
        self.frames.append((frame, session))
        return 1


def _brain(stack: GateStack, switch: MuteSwitch) -> Any:
    """A brain-shaped object carrying `Brain`'s own seams over the doubles:
    every `_addressing_*` / `_voice_*` method the class has, bound to it."""
    ns = types.SimpleNamespace(gates=stack, mute=switch, social_answerer=None)
    for name, fn in vars(Brain).items():
        if callable(fn) and (name.startswith("_addressing_") or name.startswith("_voice_mute")
                             or name.startswith("_bind_speak") or name == "_bind_speech_edges"):
            setattr(ns, name, functools.partial(fn, ns))
    return ns


@pytest.fixture()
def rig(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        hub = _Hub()
        switch = MuteSwitch(store, broadcast=hub.broadcast, writer="brain.body")
        cfg = dataclasses.replace(GateConfig(), presence_mode=MODE_OFF,
                                  rest_mode=MODE_OFF, floor_mode=MODE_OFF,
                                  addressing_mode=MODE_ENFORCE)
        stack = GateStack(config=cfg, store=store, clock=ManualClock(T0),
                          wall_clock=lambda: WALL)
        stack.addressing = addr.step_wake(addr.closed(T0), who="id:Ryan", now=T0).state
        brain = _brain(stack, switch)
        stack.bind(withdraw=lambda who, for_s: None,
                   mute_by_voice=brain._voice_mute,
                   **({"mute_taken_back": brain._voice_mute_taken_back}
                      if hasattr(brain, "_voice_mute_taken_back") else {}))
        #: The Pi's speaker reports reach the gate the way the app wires them.
        telemetry = BodyTelemetry(store)
        Brain._bind_speaker_base(brain, telemetry)
        #: And the gateway's speech edges, with its unspoken reply.
        writer = SpeakingWriter(store)
        Brain._bind_speech_edges(brain, writer)
        yield types.SimpleNamespace(store=store, hub=hub, switch=switch, stack=stack,
                                    telemetry=telemetry, writer=writer)


def voice(text: str, *, run_id: str = RUN) -> Turn:
    return Turn(text=text, trigger="voice", speaker="id:Ryan", run_id=run_id)


async def say(rig: Any, turn: Turn) -> Any:
    return await rig.stack.decide(turn)


def report(rig: Any, run_id: str, end_reason: str, **extra: Any) -> None:
    """The Pi's `speaker_report` for `run_id`."""
    rig.telemetry.speaker_report({"run_id": run_id, "end_reason": end_reason,
                                  "played_s": 0.4, **extra}, session_id=SESSION)


def terminal(rig: Any, run_id: str, state: RunState, reason: str) -> None:
    """The engine's terminal for the acknowledgement's run (`on_terminal`)."""
    run = Run(run_id=run_id, session_id=SESSION, turn=voice("mute yourself", run_id=run_id),
              generation=0, started_at=T0, state=state, finalized=True, reason=reason)
    rig.stack.on_terminal(run, state)


def rows(store: Any, event: str = EVENT) -> list[dict]:
    return [r["json"] for r in store.query("ledger", order="id asc")
            if r["json"].get("event") == event]


def muted(rig: Any) -> bool:
    return rig.switch.read()


async def _his_next_request_does_mute(rig: Any) -> None:
    """Each "does not mute" arm ends with this, so a gate that never mutes
    cannot pass a test of restraint."""
    before = len(rows(rig.store))
    await say(rig, voice("mute yourself", run_id="r511second01"))
    report(rig, "r511second01", "drained")
    assert muted(rig) is True, "his own next request does mute"
    assert len(rows(rig.store)) == before + 1


# =========================================================================
# 1. a barge over the acknowledgement still mutes
# =========================================================================


@pytest.mark.asyncio
async def test_1_a_barge_over_the_acknowledgement_still_mutes(rig):
    """The live order (body `_on_barge_in` -> `_cancel_run`): the Pi clears the
    speaker and reports the run `cancelled`, sends `chat.abort barge_in` (the
    engine's terminal for the run), then his barging words arrive as a turn."""
    await say(rig, voice("Reachy, mute yourself."))
    report(rig, RUN, "cancelled")
    assert muted(rig) is False, "held for his barging words, not set over them"
    terminal(rig, RUN, RunState.ABORTED, "barge_in")
    assert muted(rig) is False
    await say(rig, voice("okay, thanks", run_id=BARGE))

    assert muted(rig) is True
    line = rows(rig.store)
    assert len(line) == 1, line
    cause = line[0]["cause"]
    assert cause["run_id"] == RUN, "the row names the turn that asked"
    assert cause.get("ack") == "cut", "the row says the acknowledgement was cut"
    assert cause.get("ack_end") == "cancelled"
    assert cause.get("barged_by") == BARGE, "and which turn of his came over it"
    assert rows(rig.store, TAKEN_BACK) == []
    report(rig, BARGE, "drained")
    assert len(rows(rig.store)) == 1, "acted on once"


@pytest.mark.asyncio
async def test_1b_a_barge_before_any_audio_still_mutes(rig):
    """Cut before the Pi spoke a sample: no speaker report ever lands, only
    the abort's terminal."""
    await say(rig, voice("mute your mic"))
    terminal(rig, RUN, RunState.ABORTED, "barge_in")
    assert muted(rig) is False, "held for his words"
    await say(rig, voice("what's the time", run_id=BARGE))
    assert muted(rig) is True
    assert rows(rig.store)[0]["cause"].get("ack") == "cut"
    assert rows(rig.store)[0]["cause"].get("ack_end") == "barge_in"


class _Hang:
    def __init__(self) -> None:
        self.release = asyncio.Event()

    def stream_turn(self, req):
        return self._run()

    async def _run(self):
        from brain.gateway import TextDelta

        await self.release.wait()
        yield TextDelta(text="Sure.")

    async def aclose(self) -> None:
        pass


def _his(text: str, n: int) -> Turn:
    return Turn(text=text, trigger="voice", via="voice", speaker="id:Ryan",
                speaker_epoch="e1", session_id=SESSION, client_msg_id=f"m{n}")


@pytest.mark.asyncio
@pytest.mark.parametrize(("words", "mutes"), [("thanks", True), ("no, don't", False)])
async def test_1d_a_queued_request_the_barge_dropped(rig, words, mutes):
    """503 noted it: the barge's `drop_queued` (`barge-drop-queued`) drops a
    queued "mute yourself" with no run. Through the real engine."""
    engine = RunEngine(store=rig.store, gateway=(gateway := _Hang()),
                       broadcast=lambda sid, f: None, clock=ManualClock(T0),
                       gate=rig.stack, merge_window_s=0.0)
    await engine.submit(_his("tell me about the weather", 1))
    await asyncio.sleep(0)
    request = _his("mute yourself", 2)
    _, admission = await engine.submit(request)
    assert admission is Admission.QUEUED
    await engine.abort(SESSION, None, reason="barge_in", promote=False,
                       drop_queued=True, origin="body")
    dropped = [r for r in rig.store.query("runs", where={"run_id": request.run_id})
               if r["state"] == "ABORTED"]
    assert dropped and dropped[0]["gate"] == "barge-drop-queued"
    assert muted(rig) is False, "held for his barging words"
    await engine.submit(_his(words, 3))
    assert muted(rig) is mutes
    gateway.release.set()
    await engine.drain()
    if mutes:
        assert rows(rig.store)[0]["cause"].get("ack_end") == "barge-drop-queued"
    else:
        assert len(rows(rig.store, TAKEN_BACK)) == 1


# =========================================================================
# 2. a TTS failure still mutes
# =========================================================================


@pytest.mark.asyncio
async def test_2_a_tts_failure_still_mutes(rig):
    """The TTS engine is unreachable, so the acknowledgement is never spoken
    (`VoiceSession._open_tts`'s `tts_unavailable` drop). The mute is set at
    the failure, not left waiting for a report that will not come."""
    await say(rig, voice("mute yourself"))
    unspoken = getattr(rig.writer, "note_unspoken", None)
    if unspoken is not None:
        unspoken("tts_unavailable", session_id=SESSION, run_id=RUN)
    assert muted(rig) is True
    cause = rows(rig.store)[0]["cause"]
    assert cause.get("ack") == "failed" and cause.get("ack_end") == "tts_unavailable"
    #: The Pi's cancel of that run, after it, adds nothing.
    report(rig, RUN, "cancelled")
    assert len(rows(rig.store)) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(("state", "reason", "ack"), [
    (RunState.ERROR, "gateway-error", "failed"),
    (RunState.ABORTED, "preempt", "cut"),
    (RunState.SILENT, "silent", "unspoken"),
])
async def test_2b_a_run_that_ends_unspoken_for_any_other_cause_mutes_at_its_end(
        rig, state, reason, ack):
    await say(rig, voice("mute yourself"))
    terminal(rig, RUN, state, reason)
    assert muted(rig) is True, "no barge, so nothing to wait for"
    cause = rows(rig.store)[0]["cause"]
    assert cause.get("ack") == ack and cause.get("ack_end") == reason


def test_2c_the_voice_session_reports_the_unspoken_reply():
    """The wiring, off the source: the TTS-unavailable drop tells the speaking
    writer, and the brain binds that writer's hook to the gate."""
    from brain.gateway_voice import session as session_mod

    assert "note_unspoken" in inspect.getsource(session_mod.VoiceSession._open_tts)
    assert "bind_reply_unspoken" in inspect.getsource(Brain._bind_speech_edges)
    assert "set_speech_cut" in inspect.getsource(Brain._bind_speaker_base)


# =========================================================================
# 3. a barge that takes it back does not mute
# =========================================================================


@pytest.mark.asyncio
@pytest.mark.parametrize("words", ["No, don't.", "wait, never mind", "don't mute yourself",
                                   "nevermind", "not yet", "nope"])
async def test_3_a_barge_that_takes_it_back_does_not_mute(rig, words):
    await say(rig, voice("mute yourself"))
    report(rig, RUN, "cancelled")
    terminal(rig, RUN, RunState.ABORTED, "barge_in")
    await say(rig, voice(words, run_id=BARGE))

    assert muted(rig) is False
    assert rows(rig.store) == [], "no mute row"
    assert rig.hub.frames == [], "nothing was broadcast"
    back = rows(rig.store, TAKEN_BACK)
    assert len(back) == 1, back
    assert back[0]["cause"]["run_id"] == RUN
    assert back[0]["cause"]["barged_by"] == BARGE
    assert back[0]["cause"]["ack"] == "cut"
    report(rig, BARGE, "drained")
    report(rig, RUN, "drained")
    assert muted(rig) is False, "a request taken back is gone"
    await _his_next_request_does_mute(rig)


@pytest.mark.asyncio
async def test_3b_taken_back_while_the_acknowledgement_is_still_owed(rig):
    """His words over the acknowledgement before any cut reached the gate
    (the engine merges a fragment into the run in flight)."""
    await say(rig, voice("mute yourself"))
    await say(rig, voice("no wait, don't", run_id=BARGE))
    report(rig, RUN, "drained")
    assert muted(rig) is False
    assert rows(rig.store) == []
    assert rows(rig.store, TAKEN_BACK)[0]["cause"]["ack"] == "owed"
    await _his_next_request_does_mute(rig)


@pytest.mark.parametrize("text", ["no, don't", "No.", "wait, never mind", "Oh wait, nevermind",
                                  "don't mute yourself", "do not mute the mic", "not yet",
                                  "nope", "forget it", "cancel that", "actually no"])
def test_3c_what_takes_it_back(text):
    assert addr.mute_take_back_in(text) is not None


@pytest.mark.parametrize("text", ["okay, thanks", "mute yourself", "yes please",
                                  "I'm not sure what you mean", "what's the time",
                                  "stop", "know what", ""])
def test_3d_what_does_not_take_it_back(text):
    assert addr.mute_take_back_in(text) is None


# =========================================================================
# 4. the unbarged path is unchanged
# =========================================================================


@pytest.mark.asyncio
async def test_4_the_unbarged_path_is_unchanged(rig):
    await say(rig, voice("mute yourself"))
    assert muted(rig) is False, "not before the acknowledgement"
    report(rig, RUN, "drained")
    assert muted(rig) is True
    line = rows(rig.store)
    assert len(line) == 1
    cause = line[0]["cause"]
    assert (cause["run_id"], cause["who"], cause["phrase_index"]) == (RUN, "id:Ryan", 0)
    assert cause.get("ack") == "heard" and cause.get("ack_end") == "drained"
    assert "barged_by" not in cause
    assert rig.hub.frames == [({"type": "mute", "muted": True}, None)]
    assert rows(rig.store, TAKEN_BACK) == []
