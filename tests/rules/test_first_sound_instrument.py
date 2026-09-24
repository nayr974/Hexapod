"""Task 95 B.3: the end-to-end first-sound instrument's sequence.

`eos_to_first_heard_ms` is the one number Ryan feels -- from the moment he
stops talking to the moment the robot's first sound leaves the speaker. gx10-1's
07:04Z read found it populated on 303 of 5,468 `speech_end`-anchored rows and
NEGATIVE on 300 of them (p50 -26,723 ms, worst -8.3e6 ms), unchanged in the six
days since the field appeared.

The cause is `PlaybackTracker.first_sound`'s guard short-circuiting when the
held stamp has no run at all, so the microphone socket's row -- written first,
carrying the true `speech_end`, and asking with the reply's run -- was handed
whichever reply the tracker was holding. These tests drive that sequence and
the three the brief names beside it.

Every one of them fails against the code before task 95's change; that is the
point of writing them first.
"""

from __future__ import annotations

import pytest
from brain.gateway_voice.marks import build_turn_marks_row
from brain.gateway_voice.playback import PlaybackTracker

RUN_A = "run-aaaa"
RUN_B = "run-bbbb"


def frame(run_id, *, played=0, first_speech=None, state="position", rate=48000):
    f = {"state": state, "samples_played": played, "sample_rate": rate,
         "device_rate": rate, "buffered_at_start": 0}
    if run_id is not None:
        f["run_id"] = run_id
    if first_speech is not None:
        f["first_speech_sample"] = first_speech
    return f


def tracker():
    return PlaybackTracker("reachy")


# ------------------------------------------------- (1) the happy sequence


def test_speech_end_then_a_playback_frame_gives_arrival_minus_speech_end():
    """The field is the span it claims to be: the brain's stamp of the frame's
    arrival, minus the VAD's speech_end, both on the brain's clock."""
    t = tracker()
    t.note(frame(RUN_A, played=480, first_speech=0), now=10.0)
    found = t.first_sound(RUN_A)
    assert found is not None
    row = build_turn_marks_row(
        {"speech_end": 9.0, "first_heard": found.at},
        session_id="reachy", socket_id="s1", run_id=RUN_A,
        now_monotonic=12.0, now_wall=1_700_000_000.0)
    span = row["chain"]["eos_to_first_heard_ms"]
    assert span is not None
    assert span == pytest.approx((found.at - 9.0) * 1000.0, abs=0.01)
    assert span > 0


# ------------------------------------------------- (2) no frame at all


def test_a_reply_with_no_playback_frame_leaves_the_field_null_not_zero():
    """A cancelled or silent reply never played. NULL says that; 0 would say
    the robot was heard instantly, which is the one reading that is certainly
    false."""
    t = tracker()
    assert t.first_sound(RUN_A) is None
    row = build_turn_marks_row(
        {"speech_end": 9.0},
        session_id="reachy", socket_id="s1", run_id=RUN_A,
        now_monotonic=12.0, now_wall=1_700_000_000.0)
    assert row["chain"]["eos_to_first_heard_ms"] is None
    assert row["chain"]["eos_to_first_heard_ms"] != 0


# ------------------------------------------------- (3) two replies in flight


def test_two_replies_in_flight_each_keep_their_own_first_sound():
    """A barge and the turn that follows it are different runs. Asking with
    one run must never return the other's stamp."""
    t = tracker()
    t.note(frame(RUN_A, played=480, first_speech=0), now=10.0)
    a = t.first_sound(RUN_A)
    assert a is not None
    t.note(frame(RUN_B, played=480, first_speech=0), now=20.0)
    b = t.first_sound(RUN_B)
    assert b is not None
    assert b.at != a.at
    # and the finished run must not be answered with the new one's stamp
    assert t.first_sound(RUN_A) is None


# ------------------------------------------------- (4) the stamp fault's shape


def test_a_first_sound_older_than_speech_end_is_refused_not_negative():
    """The shape of the 300 bad rows: a stamp from an EARLIER reply differenced
    against this turn's speech_end. It must be refused, not reported."""
    t = tracker()
    t.note(frame(RUN_A, played=480, first_speech=0), now=10.0)   # an old reply
    # the next turn's reply is RUN_B and has played nothing yet
    assert t.first_sound(RUN_B) is None, (
        "RUN_B was handed RUN_A's stamp; that is the -26,723 ms row")
    row = build_turn_marks_row(
        {"speech_end": 100.0},
        session_id="reachy", socket_id="s1", run_id=RUN_B,
        now_monotonic=101.0, now_wall=1_700_000_000.0)
    assert row["chain"]["eos_to_first_heard_ms"] is None


# ------------------------------- (5) the mic-socket-first ordering, gx10-1's


def test_a_run_less_stamp_is_never_handed_to_a_named_run():
    """THE BUG, in its own shape. A playback frame that carries no run_id
    produced a stamp with run_id None, and the old guard
    (`if found.run_id and ...`) short-circuited on it, handing that stamp to
    every caller. The microphone socket's row is written FIRST and asks with
    the reply's run, so it collected the previous reply's sound."""
    t = tracker()
    t.note(frame(None, played=480, first_speech=0), now=10.0)
    held = t._first_sound
    assert held is not None, "the stamp is still recorded"
    assert t.first_sound(RUN_A) is None, (
        "a stamp that cannot name its run must never answer a named run")
    assert t.first_sound(RUN_B) is None


def test_a_frame_that_omits_the_run_does_not_discard_the_running_reply():
    """The other half: an omitted run is not evidence of a new reply, so it
    must not throw away the stamp the current one already earned."""
    t = tracker()
    t.note(frame(RUN_A, played=480, first_speech=0), now=10.0)
    first = t.first_sound(RUN_A)
    assert first is not None
    t.note(frame(None, played=960), now=10.5)          # run omitted
    still = t.first_sound(RUN_A)
    assert still is not None, "a run-less frame discarded RUN_A's first sound"
    assert still.at == first.at


def test_a_genuinely_new_run_still_resets():
    t = tracker()
    t.note(frame(RUN_A, played=480, first_speech=0), now=10.0)
    assert t.first_sound(RUN_A) is not None
    t.note(frame(RUN_B, played=0, state="start"), now=20.0)
    assert t.first_sound(RUN_A) is None
