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


# ================================================================
# Task 95 Part B, second round (2026-09-25). gx10-1's Part A read found the
# guard fix above was not enough: the mark was still taken on the PREVIOUS
# run's id, `first_heard` anchored on ITSELF (15 exact zeros), and once the
# `speech_end` anchor was required there were no usable readings at all. The
# true span is p50 3,134.6 ms.
#
# Each of the three below is driven against the unchanged code first.
# ================================================================


def _marks_row(marks, **kw):
    kw.setdefault("session_id", "reachy")
    kw.setdefault("socket_id", "s1")
    kw.setdefault("run_id", RUN_A)
    kw.setdefault("now_monotonic", 100.0)
    kw.setdefault("now_wall", 1_700_000_000.0)
    return build_turn_marks_row(marks, **kw)


def test_the_heard_block_is_asked_for_the_current_run_not_the_one_that_just_ended():
    """`_audio_run_id` survives a terminal ON PURPOSE, so a late cancel can name
    the reply that just ended -- `session.py:3529` says so in the file's own
    words, about a different method, and calls reading it there "exactly what
    declined replies 2 and 3".

    `_finish_turn` used it as a FALLBACK when the socket had no current reply,
    which dates this turn's first sound against the previous reply's run. That
    is not a smaller error than the one already fixed; it is the same error one
    layer up.
    """
    from brain.gateway_voice.config import VoiceConfig
    from brain.gateway_voice.session import VoiceSession

    asked: list[str | None] = []

    async def _send_json(frame):
        return None

    async def _send_bytes(data):
        return None

    s = VoiceSession(send_json=_send_json, send_bytes=_send_bytes,
                     config=VoiceConfig(), stt_engine=None, tts_engine=None,
                     ledger=lambda row: None)
    s._heard_block = lambda run_id: asked.append(run_id) or None
    s._turn_run_id = None
    s._audio_run_id = RUN_B          # the reply that ALREADY ENDED
    s._finish_turn("test")

    assert asked, "_finish_turn did not ask for a heard block at all"
    assert asked[0] != RUN_B, (
        "the first-sound mark was taken on the run that just ended "
        f"({RUN_B}); a stale run dates this turn against the last one")
    assert asked[0] is None


def test_first_heard_never_anchors_on_itself():
    """With no ordered mark present, the anchor fell through to `min(present)`
    -- and if `first_heard` was the only mark, it became its own anchor, so
    `eos_to_first_heard_ms` was EXACTLY 0. gx10-1 counted 15 of them.

    Zero is the one value this span can never legitimately take: it says the
    robot's first sound reached the room at the instant Ryan stopped talking.
    """
    row = _marks_row({"first_heard": 50.0})
    assert row["anchor"] != "first_heard", (
        "first_heard became its own anchor, which makes the span 0 by "
        "construction")
    assert row["chain"]["eos_to_first_heard_ms"] != 0


def test_a_first_heard_reading_is_refused_unless_its_anchor_is_speech_end():
    """The span is only the thing Ryan feels when it is measured from the VAD's
    `speech_end`. Anchored on `commit` or `final` it is a shorter, different
    quantity wearing the same field name, and gx10-1's read found those mixed
    into the same column.

    The reader is where this is enforced, because the row must still record
    what it saw.
    """
    from brain.gateway_voice.marks import first_heard_ms

    good = _marks_row({"speech_end": 10.0, "first_heard": 13.2})
    assert first_heard_ms(good) == pytest.approx(3200.0, abs=1.0)

    commit_anchored = _marks_row({"commit": 10.0, "first_heard": 13.2})
    assert commit_anchored["chain"]["eos_to_first_heard_ms"] is not None, (
        "precondition: the row still computes a span off whatever anchor won")
    assert first_heard_ms(commit_anchored) is None, (
        "a span anchored on commit is not eos-to-first-heard and must not be "
        "read as one")


def test_a_first_heard_reading_below_the_floor_is_refused():
    """The 300 ms floor, second after the anchor check. Nothing in the chain --
    STT final, the model's first token, TTS, the link, ALSA -- can deliver
    sound in under 300 ms, so a smaller reading is an instrument fault and not
    a fast turn. gx10-1's true p50 is 3,134.6 ms, an order of magnitude above
    the floor, so this rejects faults without touching real readings.
    """
    from brain.gateway_voice.marks import FIRST_HEARD_FLOOR_MS, first_heard_ms

    assert FIRST_HEARD_FLOOR_MS == 300.0
    too_fast = _marks_row({"speech_end": 10.0, "first_heard": 10.1})   # 100 ms
    assert first_heard_ms(too_fast) is None
    just_over = _marks_row({"speech_end": 10.0, "first_heard": 10.31})  # 310 ms
    assert first_heard_ms(just_over) == pytest.approx(310.0, abs=1.0)


# ------------------------------------------------- Part C: the unclaimed leg


def test_the_gap_between_the_stt_final_and_the_request_is_split_three_ways():
    """gx10-1's read left ~690 ms between the STT's final and the request
    leaving the brain with no span over it, so a regression there could not be
    attributed. Three marks and four spans divide it, and none carries text.
    """
    from brain.gateway_voice.marks import MARK_NAMES

    for name in ("stt_final", "turn_built", "request_sent"):
        assert name in MARK_NAMES

    row = _marks_row({
        "speech_end": 10.0, "stt_final": 10.40, "final": 10.55,
        "turn_built": 10.62, "request_sent": 11.09,
    })
    chain = row["chain"]
    assert chain["stt_final_to_final_ms"] == pytest.approx(150.0, abs=1.0)
    assert chain["final_to_turn_built_ms"] == pytest.approx(70.0, abs=1.0)
    assert chain["turn_built_to_request_sent_ms"] == pytest.approx(470.0, abs=1.0)
    #: The three thirds reconcile with the whole leg, which is what makes a
    #: displaced one visible rather than merely recorded.
    assert chain["stt_final_to_request_sent_ms"] == pytest.approx(690.0, abs=1.0)
    assert (chain["stt_final_to_final_ms"] + chain["final_to_turn_built_ms"]
            + chain["turn_built_to_request_sent_ms"]) == pytest.approx(
                chain["stt_final_to_request_sent_ms"], abs=0.1)

    #: No text on any of them -- the marks are instants.
    for key in ("stt_final", "turn_built", "request_sent"):
        assert isinstance(row["marks_ms"][key], float)
