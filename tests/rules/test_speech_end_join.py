"""Task 95 B.5: the reply row names the speech_end mark it answers.

gx10-1's live reader pairs the row that carries the RUN with the row that
carries the true `speech_end`, and it does it on `socket_id` plus time --
because one socket writes many `turn_marks` rows (24 over 20 minutes on one
socket, per gx10-1's read) and only the reply's row knows the run.

**That join's failure mode is silent and cumulative.** An utterance that is
never answered has a `speech_end` row and no reply row, so a nearest-in-time
pairing hands that orphan to the NEXT reply, and every later pairing on the
socket is shifted by one. Nothing in the output says so.

The fix is a key: the reply's row carries the identity of the `speech_end`
mark it consumed, and the reader falls back to time only when the key is
absent -- saying which it used on every row.

Both tests below fail against the code before B.5.
"""

from __future__ import annotations

from brain.gateway_voice.marks import build_turn_marks_row, join_speech_end

WALL = 1_700_000_000.0


def anchor_row(socket_id, speech_end_mono, *, now_mono=1000.0):
    """The microphone socket's row: the true speech_end, no run."""
    return build_turn_marks_row(
        {"speech_end": speech_end_mono},
        session_id="reachy", socket_id=socket_id, run_id=None,
        now_monotonic=now_mono, now_wall=WALL)


def reply_row(socket_id, run_id, speech_end_mono, *, key=True, now_mono=1000.0,
              attach_mono=None):
    """The speaking socket's row: it has the run, and now the key."""
    at = speech_end_mono + 1.0 if attach_mono is None else attach_mono
    marks = {"attach": at, "first_audio": at + 0.4}
    return build_turn_marks_row(
        marks, session_id="reachy", socket_id=socket_id, run_id=run_id,
        now_monotonic=now_mono, now_wall=WALL,
        speech_end_key=(speech_end_mono if key else None))


def test_a_slow_reply_takes_an_unanswered_utterance_s_anchor_on_a_time_join():
    """THE FAILURE, DEMONSTRATED RATHER THAN ASSERTED.

    Two utterances on one socket: 100 s is answered, 130 s is never answered.
    The reply to 100 s is slow -- it attaches at 131 s, which is AFTER the
    orphan. A nearest-preceding time join therefore hands it the orphan's
    anchor, and every reading taken off that pairing is measured from the
    wrong end of speech. Nothing in the output says so.

    Both joins are run on the same data, so the test shows the defect instead
    of only claiming it.
    """
    answered = anchor_row("s1", 100.0)
    orphan = anchor_row("s1", 130.0)
    anchors = [answered, orphan]

    slow = reply_row("s1", "run-1", 100.0, attach_mono=131.0)

    by_time, how_time = join_speech_end(slow, anchors, allow_key=False)
    assert how_time == "time"
    assert by_time is orphan, (
        "precondition: a time join DOES take the orphan here -- if this fails "
        "the case no longer demonstrates the defect and must be rebuilt")

    by_key, how_key = join_speech_end(slow, anchors)
    assert how_key == "key"
    assert by_key is answered, "the key reaches past the unanswered utterance"

    #: And the span each pairing yields differs by the whole orphan gap, which
    #: is what makes the silent version expensive rather than merely untidy.
    assert by_key is not by_time


def test_a_socket_rotation_mid_turn_does_not_borrow_the_other_socket_s_anchor():
    """One turn's speech_end on the socket that heard it, the reply on the socket
    that took over. A socket_id join cannot pair them at all; the key can, and
    a row from a different session must still never be taken.
    """
    heard_on = anchor_row("s-old", 200.0)
    other_session = build_turn_marks_row(
        {"speech_end": 200.0}, session_id="another", socket_id="s-x",
        run_id=None, now_monotonic=1000.0, now_wall=WALL)
    spoken_on = reply_row("s-new", "run-9", 200.0)

    got, how = join_speech_end(spoken_on, [other_session, heard_on])
    assert how == "key"
    assert got is heard_on, "the key crosses the socket rotation"
    assert got is not other_session, "and never crosses the session"


def test_the_row_says_which_join_is_even_possible():
    """`join_speech_end` reports `none` rather than guessing when there is
    nothing to pair with -- absent, never wrong, as the rest of this file."""
    r = reply_row("s1", "run-1", 100.0)
    got, how = join_speech_end(r, [])
    assert got is None and how == "none"


# ------------------------------------------------- the handover, end to end


def test_the_registry_hands_the_stamp_to_the_socket_that_answers():
    """The two halves are written by two sockets, so the key has to travel.

    This is the wiring, not the pure function: the socket that heard the turn
    notes the stamp, and the socket that speaks takes it and puts it on its
    row, where `join_speech_end` then matches it against the anchor row's own
    `anchor_ts` by string equality.
    """
    from brain.gateway_voice.speech_end_registry import SpeechEndRegistry

    reg = SpeechEndRegistry()
    heard = anchor_row("s-mic", 100.0)
    reg.note("reachy", heard["anchor_ts"])

    spoken = build_turn_marks_row(
        {"attach": 101.0, "first_audio": 101.4},
        session_id="reachy", socket_id="s-speak", run_id="run-7",
        now_monotonic=1000.0, now_wall=WALL,
        speech_end_key=reg.peek("reachy"))

    assert spoken["speech_end_key"] == heard["anchor_ts"]
    got, how = join_speech_end(spoken, [heard])
    assert how == "key" and got is heard


def test_a_stale_slot_is_refused_rather_than_returned_wrong():
    """A stale anchor is worse than none: it would be labelled `key` and be
    wrong, which is the exact failure the key exists to remove."""
    import time as _t

    from brain.gateway_voice.speech_end_registry import (
        MAX_AGE_S,
        SpeechEndRegistry,
    )

    reg = SpeechEndRegistry()
    reg.note("reachy", "2026-09-25T00:00:00.000Z", now=_t.time() - (MAX_AGE_S + 1))
    assert reg.peek("reachy") is None
    reg.note("reachy", "2026-09-25T00:00:00.000Z")
    assert reg.peek("reachy") == "2026-09-25T00:00:00.000Z"


def test_peek_does_not_clear_because_one_turn_writes_more_than_one_row():
    """A cut row, a null-run row and the reply all answer the same mark. A
    `take` would give the key to the first and silently drop the rest to a
    time join."""
    from brain.gateway_voice.speech_end_registry import SpeechEndRegistry

    reg = SpeechEndRegistry()
    reg.note("reachy", "2026-09-25T00:00:00.000Z")
    assert reg.peek("reachy") == "2026-09-25T00:00:00.000Z"
    assert reg.peek("reachy") == "2026-09-25T00:00:00.000Z"
