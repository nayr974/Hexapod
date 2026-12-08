"""BRIEF 900b: the warm that follows a landed reply runs before his next turn.

Live (brain.log, 2026-12-08 21:52-21:54Z), on every reply: "ambient jobs held
(audio.start)", "resumed after 4.90s (audio.end)", then "the prefix warm for
session reachy waits for the last audio chunk", "... was aborted_for_voice
(warm aborted on speech onset)", "... was dropped (voice:reachy)".

900's tests reached the seal with `store.append` alone and a hold raised by
hand: no `RunObserver`, so no audio marks, and no speech-outcome recorder, so
no `audio.end` write. On the live path the recorder's `set_speech_outcome`
(the reply's `spoken` mark, written at `audio.end`) fires the store's `turns`
hook a second time; `Brain._on_turn_row` read the same assistant row as a reply
just landed and started a second seal and a second landed warm of the same head
at the last audio chunk -- the warm his next turn then aborted
(`voice_admission.run_warm`), re-deferred (`_defer_warm`, held through the
admission predicate: "waits for the last audio chunk") and dropped.

These drive the reply through the gateway's driven speech (`RunObserver`, wired
to `Brain._on_speech` exactly as `_mount_voice` wires it) with its audio marks,
and the real recorder bound to the store. DOUBLES ONLY: 900's one-slot engine,
a real `Store` under tmp_path.
"""

from __future__ import annotations

import asyncio
import types

import pytest
from brain.gateway_voice.driven import RunObserver
from brain.mind_loop import speech_outcome

from tests.rules import test_583_the_tail_is_warm_before_he_speaks as t583
from tests.rules import test_900_a_warm_finishes_after_each_reply_lands as t900
from tests.rules.live_state import no_live_state_dir  # noqa: F401

SESSION = t900.SESSION


@pytest.fixture
def store(tmp_path):
    with t583.Store.open(tmp_path / "bench-900b.db") as s:
        yield s


def _live(store, monkeypatch, engine, *, socket: bool = True):
    """900's brain, with the hold moved by the observer's marks (not by hand)
    and the speech-outcome recorder writing to this store.

    `socket`: the reply's driven socket has its speech in hand at the terminal
    (`RunObserver._pending_speech`, task 79), so the terminal writes no
    outcome and `audio.end` writes `spoken` -- the live order. Without it the
    terminal writes the provisional `silent` (733 B)."""
    brain, hold = t900._brain(store, monkeypatch, engine, speaking=False)
    brain.scheduler = types.SimpleNamespace(speech_hold=hold, hold=hold.hold,
                                            release=hold.release)
    monkeypatch.setattr(speech_outcome.RECORDER, "_store", store)
    observer = RunObserver(hub=None, session_id=SESSION, on_speech=brain._on_speech)
    if socket:
        observer._pending_speech = lambda: True
    return brain, hold, observer


def _outcome(store) -> str | None:
    rows = [r for r in store.query("turns") if r.get("role") == "assistant"]
    return rows[-1].get("speech_outcome") if rows else None


async def _reply(store, observer, run_id: str, his: str, said: str) -> None:
    """One reply as the live path delivers it: ack, first token (the hold),
    the run's rows (`_finalize`), the terminal frame, then audio.start."""
    await observer.on_frame({"type": "user_message_ack", "run_id": run_id,
                             "client_msg_id": f"c-{run_id}"})
    await observer.on_frame({"type": "assistant_delta", "run_id": run_id,
                             "text": said.split()[0]})
    t583.his(store, run_id, his)
    # `_finalize`'s row: no outcome yet (583's `answer` marks it `spoken` at
    # once, which is the step this path leaves to `audio.end`).
    store.append("turns", {"session_id": SESSION, "role": "assistant", "text": said,
                           "run_id": run_id}, writer="test")
    await observer.on_frame({"type": "run_state", "run_id": run_id, "state": "final"})
    observer.note_audio(True, "audio.start", run_id=run_id)


@pytest.mark.asyncio
async def test_a_live_reply_is_warmed_while_its_audio_plays_and_not_again_at_its_end(
        store, monkeypatch):
    engine = t900._Engine()
    brain, hold, observer = _live(store, monkeypatch, engine)
    said = "The sleeve was printed in Ohio."
    await _reply(store, observer, "r900b-1", "and the sleeve", said)
    assert _outcome(store) is None, "precondition: the terminal wrote no outcome"

    assert await t900._until(lambda: any(t900._covers(r, said) for r in engine.completed)), (
        "no warm covering the reply finished while its audio played")
    await t900._settle(brain)
    assert hold.held(), "precondition: the reply's audio is still playing"
    sent = len(engine.requests)

    observer.note_audio(False, "audio.end", run_id="r900b-1")
    assert _outcome(store) == "spoken", (
        "precondition: the recorder wrote the reply's audio.end mark")
    await asyncio.sleep(0.2)
    await t900._settle(brain)
    assert len(engine.requests) == sent, (
        "a second warm of the same rows went out at the reply's last audio "
        "chunk -- the one his next turn aborts and drops")
    assert brain.landed_warms["started"] == 1


@pytest.mark.asyncio
async def test_his_turn_after_the_audio_finds_no_warm_to_abort_or_drop(store, monkeypatch):
    """The live log's tail: his turn arrives after audio.end. With the reply
    already warmed during its audio, nothing is in flight or pending for it."""
    engine = t900._Engine(hold_s=t900.WARM_HOLD_S)
    brain, _hold, observer = _live(store, monkeypatch, engine)
    said = "The kitchen light is off."
    await _reply(store, observer, "r900b-2", "is the kitchen light on", said)
    # The warm of the reply's rows holds the slot for WARM_HOLD_S: let it
    # finish while the audio plays (no abort comes; the robot is speaking).
    assert await t900._until(lambda: engine._abort is not None)
    await t900._settle(brain, timeout=t900.WARM_HOLD_S + 5.0)
    assert any(t900._covers(r, said) for r in engine.completed)

    observer.note_audio(False, "audio.end", run_id="r900b-2")
    await asyncio.sleep(0.2)
    # His onset, then his turn's admission: what RunEngine.submit calls.
    assert engine._abort is None, "a warm was on the engine when he spoke"
    assert not brain._warm_pending, "a warm was owed to the release he talks over"
    await t900._settle(brain, timeout=t900.WARM_HOLD_S + 5.0)


@pytest.mark.asyncio
async def test_the_audio_hold_still_defers_other_ambient_warms(store, monkeypatch):
    """(2): the hold is kept for everything else; only the landed reply's
    warm (`warm_landed`, `audio_ok`) goes through it."""
    engine = t900._Engine()
    brain, hold, observer = _live(store, monkeypatch, engine)
    await _reply(store, observer, "r900b-3", "what time is it", "It is four.")
    await t900._settle(brain)
    assert hold.held()
    sent = len(engine.requests)
    row = await brain.warm_prefix(SESSION, repeat=True)
    assert row.get("deferred") is True, "an ordinary warm went out under the audio hold"
    assert len(engine.requests) == sent
    observer.note_audio(False, "audio.end", run_id="r900b-3")
    await t900._settle(brain)


@pytest.mark.asyncio
async def test_a_provisional_silent_line_heard_at_audio_end_is_warmed_again(
        store, monkeypatch):
    """The other order (no socket had the speech at the terminal): the line
    read `silent` and was left out of the warm; `spoken` at `audio.end`
    changes its bytes, so that mark is still taken as new rows."""
    engine = t900._Engine()
    brain, _hold, observer = _live(store, monkeypatch, engine, socket=False)
    said = "The record was pressed twice."
    await _reply(store, observer, "r900b-4", "how many pressings", said)
    await t900._settle(brain)
    assert _outcome(store) == "silent", "precondition: the provisional mark"
    observer.note_audio(False, "audio.end", run_id="r900b-4")
    assert _outcome(store) == "spoken"
    assert await t900._until(lambda: any(t900._covers(r, said) for r in engine.completed)), (
        "the heard line's warm was not sent")
    await t900._settle(brain)
