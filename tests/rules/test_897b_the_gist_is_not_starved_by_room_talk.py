"""BRIEF 897 (b): THE GIST IS NOT STARVED BY ROOM TALK (personality.md 2.2;
decision 216: cancelled work resumes after).

A gist call aborted at a voice onset (`perception/gist.py`, the watcher and
`abort_for_voice`) was due again only once the onset file read not busy. An
utterance the addressing gate stores as overheard buys no run, so nothing
cleared its onset before the 30 s ceiling, and room talk held the gist off
for as long as it went on. Now the brain publishes the ruling beside the
onset (`OnsetWriter.note_overheard` writes `ONSET_OVERHEARD`), the gist
reads a ruled onset as nobody's turn, and the aborted call is made again at
once; a new onset is a new ruling and aborts it again. An addressed turn
still cancels it first, and its slot runs as soon as the reply is over, not
at the next minute's tick.

Each test was seen RED on 76a9d6c9c.
"""

from __future__ import annotations

import time
from types import SimpleNamespace

from brain.scheduler.hold import SpeechHold
from brain.speech_onset import VOICE_TRIGGERS, OnsetWriter
from perception.speech_onset import OnsetReader

from perception import gist as gist_mod
from tests.rules.test_600_what_a_voice_turn_still_waits_behind import (
    _Client,
    _Faces,
    _QuietStore,
    _settle,
    _slot,
)

RUN = "r897-his-turn"


def _onset(writer: OnsetWriter) -> None:
    now = time.time()
    writer.note_onset(first_voiced_wall=now, open_wall=now)


def _stage(path: str, client: _Client, clock: list[float], **over):
    return gist_mod.GistStage(_Faces(), client=client, clock=lambda: clock[0],
                              store=_QuietStore(), onset=OnsetReader(path),
                              onset_watch_s=0.01, **over)


def test_an_onset_ruled_overheard_reruns_the_aborted_gist_at_once(tmp_path):
    """Room talk: an onset aborts the call; the classifier rules the voice
    overheard and the very next tick makes the call again, the onset still
    busy. A second voice mid-run is a new onset: it aborts that call too,
    and its ruling runs the slot a third time. RED before 897: the ruling
    was never written to the file, so the slot waited out the onset."""
    path = str(tmp_path / "speech-onset.json")
    writer = OnsetWriter(path)
    writer.start()
    client = _Client()
    clock = [0.0]
    stage = _stage(path, client, clock)
    try:
        stage(_slot())
        assert _settle(lambda: client.calls == 1), "the slot's call is out"
        grid = stage._next_slot_at
        _onset(writer)
        assert _settle(lambda: stage.counters.aborted == 1), "an onset aborts the call"
        clock[0] = 1.0
        stage(_slot())
        time.sleep(0.05)
        assert client.calls == 1, "nothing runs before the voice is ruled"
        assert writer.note_overheard() is True
        clock[0] = 2.0
        stage(_slot())
        assert _settle(lambda: client.calls == 2), \
            "the aborted gist was not made again when the voice was ruled overheard"
        time.sleep(0.05)
        assert stage.counters.aborted == 1, "a ruled voice aborted the rerun"
        # A second voice in the room, mid-run: a new onset, not yet ruled.
        _onset(writer)
        assert _settle(lambda: stage.counters.aborted == 2), \
            "a new onset mid-run did not abort the rerun"
        assert writer.note_overheard() is True
        clock[0] = 3.0
        stage(_slot())
        assert _settle(lambda: client.calls == 3), \
            "the second aborted call was not made again at its ruling"
        client.answer()
        assert _settle(lambda: stage.counters.ok == 1)
        assert stage._next_slot_at == grid, "the reruns moved the 60 s grid"
    finally:
        client.answer()
        stage.close()


class _LaggingSpeech:
    """The store's yield: the robot's own speech row still reads busy for one
    probe after the reply hold has fallen at the reply's last audio."""

    def __init__(self) -> None:
        self.reads = 0
        #: Armed by the test at the reply's last audio.
        self.busy_reads = 0

    def busy(self):
        self.reads += 1
        if self.busy_reads > 0:
            self.busy_reads -= 1
            return True, gist_mod.REASON_SPEAKING, {"busy": True}
        return False, "", {}

    def describe(self):
        return {"enabled": True}


def test_an_addressed_turns_gist_resumes_after_its_reply(tmp_path):
    """His onset becomes his turn: the call is cancelled first, as now, and
    nothing runs through his turn or the reply. When the reply is over the
    slot runs at the next tick the store's yield finds quiet -- not at the
    next minute's. RED before 897: a due-again slot the store's yield still
    found speaking was skipped and spent, so the gist waited for the grid."""
    path = str(tmp_path / "speech-onset.json")
    writer = OnsetWriter(path)
    writer.start()
    hold = SpeechHold()
    hold.publish = writer.note_reply_hold
    client = _Client()
    clock = [0.0]
    speech = _LaggingSpeech()
    stage = _stage(path, client, clock, speech=speech)
    try:
        stage(_slot())
        assert _settle(lambda: client.calls == 1)
        grid = stage._next_slot_at
        _onset(writer)
        assert _settle(lambda: stage.counters.aborted == 1), "his onset aborts the call"
        trigger = sorted(VOICE_TRIGGERS)[0]
        writer.note_run_state(run_id=RUN, session_id=None, trigger=trigger,
                              state=SimpleNamespace(stored="PENDING", terminal=False))
        assert hold.reply_coming(RUN)
        writer.note_run_state(run_id=RUN, session_id=None, trigger=trigger,
                              state=SimpleNamespace(stored="FINAL", terminal=True))
        for t in (1.0, 2.0):
            clock[0] = t
            stage(_slot())
        time.sleep(0.05)
        assert client.calls == 1, "a gist started through his turn or its reply"
        speech.busy_reads = 1
        assert hold.reply_over(RUN, "last audio")
        clock[0] = 3.0
        stage(_slot())
        clock[0] = 4.0
        stage(_slot())
        assert _settle(lambda: client.calls == 2), \
            "the addressed turn's gist did not resume after its reply"
        assert clock[0] < grid, "it ran before the next minute's tick"
        client.answer()
        assert _settle(lambda: stage.counters.ok == 1)
    finally:
        client.answer()
        stage.close()
