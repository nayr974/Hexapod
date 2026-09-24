"""The clause silence trim: the head, the tail, the bound, and the pre-roll.

Task 74, implementing gx10-2's B.7/B.7b/B.7c/B.7d measurement of stored PCM.

What that measurement found, and why each test below exists:

* **The head is constant, not proportional.** Over ten clauses of 17-191
  characters the leading silence ran 450-900 ms (median 490, mean 546, sd 133)
  at r = -0.455 against character count -- the 17-character clause carried a
  680 ms head. So the trim is DETECTED per clause and a constant is never
  subtracted: `test_a_zero_head_is_cut_to_the_onset_and_the_tail_is_only_
  measured`.
* **The head's quiet is not digital silence.** The "Okay, --" filler's 990 ms
  head had 3,672 of its first 14,400 samples exactly zero against 9,938 for the
  plain clause, so a trim keyed on exact zeros trims a first clause and a later
  one differently. The key is LEVEL:
  `test_a_filler_shaped_head_is_trimmed_to_the_onset_not_the_zero_run` is the
  test that separates the two, and a zero-keyed implementation passes the one
  above it and fails that one.
* **Every onset is ramped.** The first frame above -40 dBFS sat at -21 to -39
  dBFS and reached working level 20-40 ms later (four frames on a 169-character
  clause), so a cut AT the crossing clips the first phoneme's attack. Hence the
  pre-roll, and `test_a_ramped_onset_keeps_its_pre_roll`, which is the guard
  that stops this fix making the robot clip its own words.

The pass-through is the shape that must not be touched at all: a clause that
starts on its first sample comes out byte for byte.

**TASK 80 made the bound a bound on the CUT.** It used to bound only the
SCAN -- past `CLAUSE_TRIM_HEAD_MAX_MS` the clause went out as it came with
the overrun recorded, which meant the one clause the bound exists to protect
was the one clause that got no trim at all, and `head_trim_bounded = True`
was a record of a cut that had not happened. A head past the bound is now
cut TO the bound, less the pre-roll, and the scan stops there too, so the
cut no longer depends on how much of the clause the engine had delivered.
Task 80 also added the two fields that describe what a cut REMOVED rather
than where it fired: `head_max_db`, the loudest 10 ms frame among the bytes
actually dropped, and `onset_ms`, the onset's position, recorded whether or
not the head hold is on.

**THE TAIL IS NO LONGER CUT, AND NOTHING IS HELD FOR IT.** The first shape of
this trim held a rolling 440 ms window so that it could cut the trailing
silence off the end of the clause, which delayed every byte by the width of
the window -- 440 ms of audio, 295 ms of wall clock at the engine's rate and
258 ms measured end to end in `tests/rules/test_tool_turn_lookahead.py`, on
the first SOUND of every clause -- to buy back ~165 ms of silence at the end
of one. Silence is silence, so the tail is SWAPPED FOR THE PAUSE
instead: every byte leaves the instant it arrives, the trailing run is
measured off what has already been sent, and the gateway appends `pause_ms -
tail_ms` of its own zeros rather than `pause_ms`. The last section of this
file is that trade, including the half of it that costs something -- a ceiling
cut asks for no pause, so it has nothing to subtract from and keeps its tail.
"""

from __future__ import annotations

import asyncio
import math
from array import array

import pytest
from brain.gateway_voice import StubSttEngine, VoiceConfig
from brain.gateway_voice.session import VoiceSession
from brain.gateway_voice.tts import (
    CLAUSE_TRIM_FIELDS,
    CLAUSE_TRIM_HEAD_ENV,
    CLAUSE_TRIM_HEAD_MAX_MS,
    CLAUSE_TRIM_LEVEL_DBFS,
    CLAUSE_TRIM_PREROLL_MS,
    CLAUSE_TRIM_TAIL_MAX_MS,
    PAUSE_SENTENCE_MS,
    TERMINAL_MARK_CLAUSE,
    TERMINAL_MARK_FIELD,
    TERMINAL_MARK_NONE,
    TERMINAL_MARK_SENTENCE,
    TTS_TRACE_EVENT,
    ClauseSilenceTrim,
    TtsError,
    TtsTrace,
    clause_trim_head_enabled,
    note_engine_first_byte,
    note_engine_request,
    terminal_mark_class,
)

RATE = 24000
#: One chunk of the engine's `aiter_bytes` at `chunk_size 8`: 640 ms of audio,
#: which is why the 990 ms head of gx10-2's filler spans two of them.
CHUNK_MS = 640


def ms_bytes(ms: float) -> int:
    return int(RATE * 2 * ms / 1000)


def quiet(ms: float, amplitude: int = 0) -> bytes:
    """`ms` of a constant-amplitude square: RMS is exactly `amplitude`."""
    n = int(RATE * ms / 1000)
    if amplitude == 0:
        return bytes(2 * n)
    return array("h", [amplitude if i % 2 else -amplitude for i in range(n)]).tobytes()


def dbfs(amplitude: int) -> float:
    return 20.0 * math.log10(amplitude / 32768.0)


#: Well above the -50 dBFS threshold: -12.2 dBFS.
SPEECH = 8000
#: gx10-2's filler head, in level terms: quiet, not digitally silent. -59.9
#: dBFS, nine decibels under the threshold.
FILLER = 33
#: The ramp's foot: below the threshold but not zero, so a cut at the crossing
#: would be visible as its absence.
RAMP = 60
#: **The clipped word.** -55.0 dBFS: under the -50 threshold, so the
#: detector skips it and the head trim cuts it away, and well over the
#: measurement floor, so `head_max_db` can still see it in what was cut.
#: This is the level Ryan's report of clipped words needs an instrument for.
QUIET_WORD = 58
#: gx10-2's measured trailing run, and the tail of every clause built below.
#: It is measured exactly, not to the frame below: the run is counted forward
#: on the clause's own 10 ms grid, and 480 + 300 ms of head and body puts the
#: silence on a frame boundary, so 165 ms reads as 165.
TAIL_MS = 165


def feed_all(trim: ClauseSilenceTrim, pcm: bytes, chunk_ms: float = CHUNK_MS) -> bytes:
    """Push `pcm` through the trim in engine-sized chunks; return what it let out."""
    out = bytearray()
    step = ms_bytes(chunk_ms)
    for start in range(0, len(pcm), step):
        for piece in trim.feed(pcm[start : start + step]):
            out += piece
    for piece in trim.flush():
        out += piece
    return bytes(out)


def new_trim() -> ClauseSilenceTrim:
    return ClauseSilenceTrim(sample_rate=RATE)


# --------------------------------------------------------------------------
# 1. the measured shape: a silent head and a short tail
# --------------------------------------------------------------------------


def test_a_zero_head_is_cut_to_the_onset_and_the_tail_is_only_measured() -> None:
    """gx10-2's median clause: a 480 ms head and a 165 ms tail.

    The head is CUT -- it is still inside the trim when the decision is made.
    The tail is MEASURED and left exactly where it is, because by the time its
    last byte exists the first of it is already on the socket; what the
    measurement buys is a shorter pause after it, not a shorter clause.
    """
    head, body, tail = quiet(480), quiet(300, SPEECH), quiet(TAIL_MS)
    trim = new_trim()
    out = feed_all(trim, head + body + tail)

    # 480 ms of head less the 40 ms pre-roll that is kept.
    assert trim.head_trim_ms == pytest.approx(480 - CLAUSE_TRIM_PREROLL_MS, abs=0.5)
    assert trim.head_trim_bounded is False
    assert trim.onset_level_db == pytest.approx(dbfs(SPEECH), abs=0.5)
    assert trim.tail_ms == pytest.approx(TAIL_MS, abs=0.5)

    # What survives is pre-roll + speech + THE WHOLE TAIL, in that order.
    assert len(out) == ms_bytes(CLAUSE_TRIM_PREROLL_MS + 300 + TAIL_MS)
    assert out[: ms_bytes(CLAUSE_TRIM_PREROLL_MS)] == quiet(CLAUSE_TRIM_PREROLL_MS)
    assert out[ms_bytes(CLAUSE_TRIM_PREROLL_MS) : ms_bytes(CLAUSE_TRIM_PREROLL_MS + 300)] == body
    assert out[ms_bytes(CLAUSE_TRIM_PREROLL_MS + 300) :] == tail


# --------------------------------------------------------------------------
# 2. LEVEL, not zeros -- the test a zero-keyed trim fails
# --------------------------------------------------------------------------


def test_a_filler_shaped_head_is_trimmed_to_the_onset_not_the_zero_run() -> None:
    """The filler's 990 ms head: 100 ms of true zeros, then 890 ms of quiet.

    B.7c measured the filler's head as 3,672 exactly-zero samples in its first
    14,400 against the plain clause's 9,938 -- quiet, not silent. A trim keyed
    on the zero run stops 100 ms in and leaves 890 ms of the head on the wire;
    a trim keyed on level takes all 990 ms less the pre-roll.
    """
    head = quiet(100) + quiet(890, FILLER)
    body = quiet(300, SPEECH)
    trim = new_trim()
    out = feed_all(trim, head + body)

    assert dbfs(FILLER) < CLAUSE_TRIM_LEVEL_DBFS  # the head really is sub-threshold
    assert trim.head_trim_ms == pytest.approx(990 - CLAUSE_TRIM_PREROLL_MS, abs=0.5)
    # TASK 80: and the row now says WHAT was cut, not only how much. The
    # filler's quiet is nine decibels under the threshold and reads as
    # itself; a head of true digital silence reads `None` (below).
    assert trim.head_max_db == pytest.approx(dbfs(FILLER), abs=0.1)
    assert len(out) == ms_bytes(CLAUSE_TRIM_PREROLL_MS + 300)
    # The 40 ms kept are the filler's quiet, not zeros: the pre-roll is taken
    # from the signal and not synthesised.
    assert out[: ms_bytes(CLAUSE_TRIM_PREROLL_MS)] == quiet(CLAUSE_TRIM_PREROLL_MS, FILLER)


# --------------------------------------------------------------------------
# 3. nothing to trim
# --------------------------------------------------------------------------


def test_a_clause_with_no_head_passes_through_unchanged() -> None:
    pcm = quiet(300, SPEECH)
    trim = new_trim()
    out = feed_all(trim, pcm)

    assert out == pcm
    assert trim.head_trim_ms == 0.0
    assert trim.tail_ms == 0.0
    assert trim.head_trim_bounded is False


# --------------------------------------------------------------------------
# 4. the bound
# --------------------------------------------------------------------------


#: What the bound cuts: the bound itself, less the pre-roll that is kept
#: in front of an onset nobody has found yet.
BOUND_CUT_MS = CLAUSE_TRIM_HEAD_MAX_MS - CLAUSE_TRIM_PREROLL_MS


def test_a_head_past_the_bound_is_cut_to_the_bound_and_not_to_zero() -> None:
    """**TASK 80: the bound must CUT to the bound.**

    Before task 80 this path was `_release_head(0)`: the clause went out
    whole, `head_trim_ms` stayed at its initialised 0.0, and
    `head_trim_bounded = True` recorded a cut that had not happened -- so
    the one clause the bound exists to protect was the one clause that got
    no trim at all. The invariant now is

        cut = max(0, min(onset, CLAUSE_TRIM_HEAD_MAX_MS) - PREROLL)

    and the pre-roll guarantee survives the onset being unknown: no frame
    inside the bound crossed the threshold, so the onset is at or after the
    bound, so cutting the bound less the pre-roll leaves at least
    `CLAUSE_TRIM_PREROLL_MS` of audio in front of it wherever it is.
    """
    over = 300
    head = quiet(CLAUSE_TRIM_HEAD_MAX_MS + over)
    body = quiet(300, SPEECH)
    trim = new_trim()
    out = feed_all(trim, head + body)

    assert trim.head_trim_bounded is True
    # Cut to the bound. Not to zero, which is what it used to be.
    assert trim.head_trim_ms == pytest.approx(BOUND_CUT_MS, abs=0.5)
    assert out == (head + body)[ms_bytes(BOUND_CUT_MS) :]
    assert len(out) == len(head + body) - ms_bytes(BOUND_CUT_MS)
    # ...and not past the onset, which the sniff found after the release:
    # the pre-roll is intact without the scan ever having reached it.
    assert trim.onset_ms == pytest.approx(CLAUSE_TRIM_HEAD_MAX_MS + over, abs=0.5)
    assert trim.onset_ms - trim.head_trim_ms >= CLAUSE_TRIM_PREROLL_MS
    # What was cut was true silence, and the row says so rather than
    # leaving a reader to assume it.
    assert trim.head_max_db is None


def test_the_bound_is_the_same_cut_however_the_clause_was_delivered() -> None:
    """**The scan ceiling, and it is a ceiling now.**

    `_scan_head` scanned everything already buffered before testing the
    bound, so a clause the engine handed over in ONE write was cut at
    whatever position its onset sat at -- 3,910 ms here -- while the same
    waveform delivered in 640 ms pieces was not cut at all. Two different
    cuts for one waveform, decided by the transport. The scan stops at the
    bound now, so both are the bound.
    """
    pcm = quiet(3950) + quiet(300, SPEECH)
    one = new_trim()
    one_out = b"".join(one.feed(pcm)) + b"".join(one.flush())
    chunked = new_trim()
    chunked_out = feed_all(chunked, pcm)

    assert one.head_trim_ms == pytest.approx(BOUND_CUT_MS, abs=0.5)
    assert chunked.head_trim_ms == one.head_trim_ms
    assert one.head_trim_bounded is True
    assert chunked.head_trim_bounded is True
    assert one_out == pcm[ms_bytes(BOUND_CUT_MS) :]
    assert chunked_out == one_out
    # The onset is recorded where it really was, 2.7 s past the bound, so
    # the row says how far out the clause was and not merely that it was.
    assert one.onset_ms == pytest.approx(3950, abs=0.5)
    assert chunked.onset_ms == one.onset_ms


def test_a_clause_with_no_onset_is_bounded_only_when_it_outruns_the_bound() -> None:
    """The no-onset case, on both sides of the bound.

    A silent clause SHORTER than the bound still goes out byte for byte --
    the stream ended with no onset anywhere in it, so there is no speech to
    trim to and nothing is cut. That is what keeps `StubTtsEngine`'s
    clauses what they were. A silent clause LONGER than the bound cannot
    wait for an end that may never come, so the bound releases it and cuts
    to the bound: what is thrown away is 1,160 ms in which no 10 ms frame
    reached -70 dBFS, and `head_max_db` is the field that says so.
    """
    short = new_trim()
    pcm = quiet(360)
    assert feed_all(short, pcm) == pcm
    assert short.head_trim_ms == 0.0
    assert short.head_trim_bounded is False

    long = new_trim()
    silence = quiet(CLAUSE_TRIM_HEAD_MAX_MS + 500)
    out = feed_all(long, silence)
    assert long.head_trim_bounded is True
    assert long.head_trim_ms == pytest.approx(BOUND_CUT_MS, abs=0.5)
    assert out == silence[ms_bytes(BOUND_CUT_MS) :]
    # No onset anywhere in the clause, so none is claimed -- and no
    # trailing run either, since there was no speech for one to trail.
    assert long.tail_ms == 0.0
    assert long.onset_ms is None
    assert long.head_max_db is None
    # ...and the clause that never reached the bound claims neither.
    assert short.onset_ms is None
    assert short.head_max_db is None


def test_head_max_db_tells_a_cut_of_silence_from_one_that_ate_a_word() -> None:
    """**The assertion that would have caught a clipped word.**

    A cut that removed 800 ms of true silence and a cut that removed 600 ms
    of silence with a 200 ms quiet-but-real segment inside it wrote
    IDENTICAL rows: same `head_trim_ms`, same `onset_level_db` (the body's,
    because the detector skipped the quiet segment), same
    `head_trim_bounded`. Every field on the row was a fact about where the
    detector fired and none was a fact about the audio it threw away.

    So the clipped word is built here exactly as it would arrive --
    silence, a quiet real segment, silence, then the body -- and the only
    thing that separates it from the silent control is the new field.
    """
    assert dbfs(QUIET_WORD) < CLAUSE_TRIM_LEVEL_DBFS  # the detector skips it
    clipped = quiet(300) + quiet(200, QUIET_WORD) + quiet(300) + quiet(300, SPEECH)
    trim = new_trim()
    feed_all(trim, clipped)

    silent = new_trim()
    feed_all(silent, quiet(800) + quiet(300, SPEECH))

    # The two rows agree on every field they had before...
    assert trim.head_trim_ms == pytest.approx(800 - CLAUSE_TRIM_PREROLL_MS, abs=0.5)
    assert silent.head_trim_ms == trim.head_trim_ms
    assert silent.onset_level_db == trim.onset_level_db
    assert silent.head_trim_bounded == trim.head_trim_bounded
    assert silent.onset_ms == trim.onset_ms
    # ...and disagree on the one that describes what was cut.
    assert trim.head_max_db == pytest.approx(dbfs(QUIET_WORD), abs=0.1)
    assert silent.head_max_db is None
    assert trim.head_max_db != silent.head_max_db


def test_head_max_db_is_read_off_the_dropped_bytes_and_not_the_kept_ones() -> None:
    """The field is the loudest DROPPED frame, so the pre-roll is not in it.

    The same quiet segment, moved into the 40 ms the pre-roll keeps: it is
    still on the wire, so it was not cut, so `head_max_db` must not report
    it. A max taken over every frame the scan touched would.
    """
    kept = quiet(CLAUSE_TRIM_PREROLL_MS, QUIET_WORD)
    pcm = quiet(760) + kept + quiet(300, SPEECH)
    trim = new_trim()
    out = feed_all(trim, pcm)

    assert trim.head_trim_ms == pytest.approx(760, abs=0.5)
    assert out[: len(kept)] == kept  # it really is still there
    assert trim.head_max_db is None


# --------------------------------------------------------------------------
# 5. the pre-roll, and the first phoneme's attack
# --------------------------------------------------------------------------


def test_a_ramped_onset_keeps_its_pre_roll() -> None:
    """The 40 ms BEFORE the crossing survive, byte for byte.

    B.7d: the first frame over -40 dBFS sits at -21 to -39 dBFS and reaches
    working level 20-40 ms later, so the attack straddles the crossing. A cut
    at the crossing clips it. This asserts the signal either side of the cut,
    not just the number of bytes, because a trim that kept 40 ms of MANUFACTURED
    silence would satisfy a length assertion and still clip the attack.
    """
    foot = quiet(CLAUSE_TRIM_PREROLL_MS, RAMP)
    pcm = quiet(500) + foot + quiet(300, SPEECH)
    trim = new_trim()
    out = feed_all(trim, pcm)

    assert dbfs(RAMP) < CLAUSE_TRIM_LEVEL_DBFS  # the foot is under the threshold
    # The crossing is at 540 ms; the cut is 40 ms earlier.
    assert trim.head_trim_ms == pytest.approx(500, abs=0.5)
    assert out[: len(foot)] == foot
    assert out[len(foot) :] == quiet(300, SPEECH)


# --------------------------------------------------------------------------
# the record: the four fields and the cutter's terminal mark
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Hello there.", TERMINAL_MARK_SENTENCE),
        ("Really?", TERMINAL_MARK_SENTENCE),
        ("well, ", TERMINAL_MARK_CLAUSE),
        ("and then he said", TERMINAL_MARK_NONE),
        ("", TERMINAL_MARK_NONE),
    ],
)
def test_the_terminal_mark_class_is_the_cutters_own(text: str, expected: str) -> None:
    assert terminal_mark_class(text) == expected


def test_the_terminal_mark_is_decided_on_the_untruncated_text() -> None:
    """`CLAUSE_TEXT_MAX_CHARS` truncates the recorded text; the mark is taken
    from the whole clause, so a clause over the cap is still classifiable --
    which `pause_ms` cannot do for it, `PAUSE_CLAUSE_MS` being 0."""
    long_clause = "a" * 200 + ","
    trace = TtsTrace()
    trace.clause_start(long_clause)
    trace.clause_end()
    row = trace.clauses[0].as_row(RATE)
    assert row["text_truncated"] is True
    assert row[TERMINAL_MARK_FIELD] == TERMINAL_MARK_CLAUSE
    assert row["pause_ms"] == 0


def test_the_trim_writes_its_seven_fields_on_the_clause_row() -> None:
    """And `pause_applied_ms` sits BESIDE `pause_ms`, not over it: the row
    says what the contract asked for and what was actually played, so a
    reading of a boundary can tell the two apart."""
    trim = new_trim()
    feed_all(trim, quiet(480) + quiet(300, SPEECH) + quiet(TAIL_MS))
    trim.pause_after(PAUSE_SENTENCE_MS)
    trace = TtsTrace()
    trace.clause_start("Hello there.")
    trace.clause_end(pause_ms=PAUSE_SENTENCE_MS, trim=trim)
    row = trace.clauses[0].as_row(RATE)

    assert set(CLAUSE_TRIM_FIELDS) <= set(row)
    assert row["head_trim_ms"] == pytest.approx(440, abs=0.5)
    assert row["tail_ms"] == pytest.approx(TAIL_MS, abs=0.5)
    assert row["pause_ms"] == PAUSE_SENTENCE_MS
    assert row["pause_applied_ms"] == PAUSE_SENTENCE_MS - TAIL_MS
    assert row["onset_level_db"] == pytest.approx(dbfs(SPEECH), abs=0.5)
    assert row["head_trim_bounded"] is False
    # TASK 80's two, through the same tuple: where the speech started, and
    # how loud the loudest thing thrown away in front of it was.
    assert row["onset_ms"] == pytest.approx(480, abs=0.5)
    assert row["head_max_db"] is None
    assert len(CLAUSE_TRIM_FIELDS) == 7


def test_a_clause_row_with_no_trim_carries_the_fields_as_nulls() -> None:
    """Every construction site keeps working: the fields are optional and a
    clause that was never trimmed says so rather than claiming a zero trim."""
    trace = TtsTrace()
    trace.clause_start("Hello there.")
    trace.clause_end(pause_ms=200)
    row = trace.clauses[0].as_row(RATE)
    assert row["head_trim_ms"] is None
    assert row["tail_ms"] is None
    assert row["pause_applied_ms"] is None
    assert row["onset_level_db"] is None
    assert row["head_trim_bounded"] is None
    assert row["onset_ms"] is None
    assert row["head_max_db"] is None


# --------------------------------------------------------------------------
# the two shapes that must not change
# --------------------------------------------------------------------------


def test_a_clause_that_never_crosses_the_threshold_is_never_tail_trimmed() -> None:
    """No onset means no speech, and so no trailing run to cut away from it.

    This is what keeps a synthetic silent clause -- `StubTtsEngine`'s whole
    output, and every offline test that speaks through it -- byte for byte
    what it was.
    """
    pcm = quiet(360)
    trim = new_trim()
    assert feed_all(trim, pcm) == pcm
    # Zero, not 360: a clause that is all silence has no trailing run, so the
    # pause after it is the contract's own and `StubTtsEngine`'s clauses keep
    # every boundary they ever had.
    assert trim.tail_ms == 0.0
    assert trim.pause_after(PAUSE_SENTENCE_MS) == PAUSE_SENTENCE_MS
    assert trim.head_trim_ms == 0.0


def test_a_head_spanning_two_chunks_is_held_across_both() -> None:
    """A 700 ms head spans two 640 ms chunks: the first is released only when
    the second arrives and the onset is found in it, and what comes out is the
    clause from the pre-roll on, byte for byte.

    This is the case that makes the hold necessary at all -- a trim that
    decided on the first chunk alone would have already sent 640 ms of the
    head.
    """
    trim = new_trim()
    pcm = quiet(700) + quiet(1280, SPEECH)
    step = ms_bytes(CHUNK_MS)
    pieces: list[list[bytes]] = []
    for start in range(0, len(pcm), step):
        pieces.append(trim.feed(pcm[start : start + step]))

    assert pieces[0] == []  # the first chunk is held: the onset is not in it
    assert trim.head_trim_ms == pytest.approx(700 - CLAUSE_TRIM_PREROLL_MS, abs=0.5)
    out = b"".join(b"".join(p) for p in pieces) + b"".join(trim.flush())
    assert out == pcm[ms_bytes(700 - CLAUSE_TRIM_PREROLL_MS) :]
    assert trim.tail_ms == 0.0


def test_the_tail_holds_nothing_back_at_all() -> None:
    """**The unit-level statement of the fault this design replaces.**

    The rolling window held `CLAUSE_TRIM_TAIL_MAX_MS` + a post-roll of every
    chunk that passed it, which is 440 ms of added latency on the first sound
    of every clause. Now a chunk in is the same chunk out, whole, and the only
    thing kept is a copy of it for the measurement at the end.
    """
    trim = ClauseSilenceTrim(sample_rate=RATE, head=False)
    chunk = quiet(CHUNK_MS, SPEECH)
    assert trim.feed(chunk) == [chunk]
    second = quiet(CHUNK_MS, SPEECH)
    assert trim.feed(second) == [second]
    # ...and the bound is on the MEASUREMENT, which is all it bounds now.
    assert trim.flush() == []
    assert trim.tail_ms == 0.0
    tail = ClauseSilenceTrim(sample_rate=RATE, head=False)
    feed_all(tail, quiet(300, SPEECH) + quiet(CLAUSE_TRIM_TAIL_MAX_MS + 200))
    assert tail.tail_ms == pytest.approx(CLAUSE_TRIM_TAIL_MAX_MS, abs=0.5)


def test_the_trim_disabled_is_a_pass_through() -> None:
    trim = ClauseSilenceTrim(sample_rate=RATE, enabled=False)
    pcm = quiet(480) + quiet(300, SPEECH) + quiet(TAIL_MS)
    assert feed_all(trim, pcm) == pcm
    assert trim.head_trim_ms == 0.0
    # `None`, not 0.0: nothing was measured, which is why the pause is
    # returned whole. The two answers are different and the row keeps them so.
    assert trim.tail_ms is None
    assert trim.pause_after(PAUSE_SENTENCE_MS) == PAUSE_SENTENCE_MS


# --------------------------------------------------------------------------
# the live path: both clause paths, and the pause that must survive
# --------------------------------------------------------------------------


class ShapedTtsEngine:
    """A `TtsEngine` that yields ONE fixed clause of PCM, in engine-sized
    chunks, so the gateway's own path can be driven over a measured shape."""

    def __init__(
        self,
        pcm: bytes,
        *,
        chunk_ms: float = CHUNK_MS,
        fail_after_first: TtsError | None = None,
    ) -> None:
        self.sample_rate = RATE
        self._pcm = pcm
        self._step = ms_bytes(chunk_ms)
        self.fail_after_first = fail_after_first
        self.requests: list[tuple[str, str | None]] = []
        self.closed = False

    async def health(self) -> dict:
        return {"status": "ok"}

    async def stream(self, text: str, instruct: str | None = None):
        self.requests.append((text, instruct))
        note_engine_request()
        first = True
        for start in range(0, len(self._pcm), self._step):
            chunk = self._pcm[start : start + self._step]
            if first:
                note_engine_first_byte(len(chunk))
                first = False
            yield chunk
            if self.fail_after_first is not None:
                raise self.fail_after_first

    async def aclose(self) -> None:
        self.closed = True


class Sends:
    def __init__(self) -> None:
        self.frames: list[dict] = []
        self.binary: list[bytes] = []

    async def json(self, frame) -> None:
        self.frames.append(frame)

    async def bytes(self, data: bytes) -> None:
        self.binary.append(data)


async def speak_one(engine: ShapedTtsEngine, lookahead: int, rows: list) -> Sends:
    """One clause over a real `VoiceSession`. The knobs come from the
    environment, exactly as a deployed socket reads them."""
    sends = Sends()
    session = VoiceSession(
        send_json=sends.json,
        send_bytes=sends.bytes,
        config=VoiceConfig(clause_lookahead=lookahead),
        stt_engine=StubSttEngine(),
        tts_engine=engine,
        ledger=rows.append,
        trace=True,
    )
    await session.on_tts({"type": "tts", "text": "Hello there.", "flush": True})
    for _ in range(4000):
        if not session._speech_pending():
            break
        await asyncio.sleep(0.001)
    else:
        raise AssertionError("the TTS queue never drained")
    session._finish_turn("audio_end")
    return sends


#: `clause_lookahead=1` is the deployed path (`config.py:165`); 0 is the
#: serial path kept as the way back. Both wire the trim, so both are driven.
@pytest.mark.parametrize("lookahead", [1, 0])
@pytest.mark.asyncio
async def test_over_the_gateway_the_head_goes_and_the_pause_absorbs_the_tail(
    lookahead: int, monkeypatch
) -> None:
    """The socket gets the head-trimmed clause, whole, and then 35 ms.

    The contract's inter-clause pause is the gateway's own zeros, appended
    after the engine's last byte by `_send_frames(self._silence(...))`, so it
    never passes THROUGH the trim -- but it is what pays for the tail: the
    clause ended in 165 ms of silence, so 35 ms of the 200 is still owed and
    the boundary the Pi hears is the same length it always was. Both paths,
    because the measurement is taken on one task and spent on the other.
    """
    monkeypatch.setenv(CLAUSE_TRIM_HEAD_ENV, "1")
    pcm = quiet(480) + quiet(300, SPEECH) + quiet(TAIL_MS)
    rows: list = []
    sends = await speak_one(ShapedTtsEngine(pcm), lookahead, rows)

    trimmed = pcm[ms_bytes(480 - CLAUSE_TRIM_PREROLL_MS) :]
    pause = quiet(PAUSE_SENTENCE_MS - TAIL_MS)
    assert b"".join(sends.binary) == trimmed + pause

    trace = [row for row in rows if row.get("event") == TTS_TRACE_EVENT][0]
    clause = trace["clauses"][0]
    assert clause["head_trim_ms"] == pytest.approx(440, abs=0.5)
    assert clause["tail_ms"] == pytest.approx(TAIL_MS, abs=0.5)
    assert clause["pause_applied_ms"] == PAUSE_SENTENCE_MS - TAIL_MS
    assert clause["terminal_mark"] == TERMINAL_MARK_SENTENCE
    assert clause["pause_ms"] == PAUSE_SENTENCE_MS
    # The trace counts the bytes the SOCKET was given, the pause excluded --
    # the property `test_the_bytes_traced_are_the_bytes_the_socket_was_given`
    # asserts, restated over a clause that was actually trimmed.
    assert trace["totals"]["bytes"] == len(trimmed)


@pytest.mark.parametrize("lookahead", [1, 0])
@pytest.mark.asyncio
async def test_a_backend_failure_with_the_head_still_held_loses_no_audio(
    lookahead: int, monkeypatch
) -> None:
    """**The hold must never be able to lose audio.**

    A head longer than one engine chunk is still inside the trim when the
    backend raises, and a flush only on the success path drops it -- with it
    the clause's `audio.start`, and so the `audio.end` the Pi counts one of per
    `tts` request it sent (`cortex_client.py:311-314`). Caught by
    `test_a_backend_failure_is_on_the_clause_and_the_row_is_still_written`
    reading 0 chunks where it wants at least one; asserted here on the bytes.
    """
    monkeypatch.setenv(CLAUSE_TRIM_HEAD_ENV, "1")
    pcm = quiet(480) + quiet(300, SPEECH)
    engine = ShapedTtsEngine(pcm, chunk_ms=200, fail_after_first=TtsError("boom", status=500))
    rows: list = []
    sends = await speak_one(engine, lookahead, rows)

    # The first 200 ms chunk is wholly inside the head and was being held; no
    # frame of it ever crossed the threshold, so it passes through untrimmed.
    assert b"".join(sends.binary) == pcm[: ms_bytes(200)]
    kinds = [frame.get("type") for frame in sends.frames]
    assert "audio.start" in kinds and "error" in kinds and "audio.end" in kinds
    clause = [row for row in rows if row.get("event") == TTS_TRACE_EVENT][0]["clauses"][0]
    assert clause["error"] == "boom"
    assert clause["bytes"] == ms_bytes(200)
    assert clause["head_trim_ms"] == 0.0


# --------------------------------------------------------------------------
# the head hold's own switch, and what it is OFF by default
# --------------------------------------------------------------------------


def test_the_head_hold_is_off_unless_the_environment_says_on(monkeypatch) -> None:
    """The deployed default, asserted rather than described.

    The tail trim withholds nothing the socket would otherwise have had; the
    head trim can only work by HOLDING the clause's first chunks, and that
    hold moves the one ordering `tests/rules/test_tool_turn_lookahead.py`
    asserts as a rule. Until that is settled on the robot the hold is opt-in
    and this is what says so.
    """
    monkeypatch.delenv(CLAUSE_TRIM_HEAD_ENV, raising=False)
    assert clause_trim_head_enabled() is False
    for value in ("1", "true", "ON", " yes "):
        monkeypatch.setenv(CLAUSE_TRIM_HEAD_ENV, value)
        assert clause_trim_head_enabled() is True
    for value in ("0", "", "off", "no"):
        monkeypatch.setenv(CLAUSE_TRIM_HEAD_ENV, value)
        assert clause_trim_head_enabled() is False


def test_with_the_hold_off_the_onset_position_is_recorded_and_nothing_is_cut() -> None:
    """**TASK 80, and the highest-value half of it.**

    With the head hold off the onset is measured and its POSITION was
    thrown away, so `head_trim_ms` read 0.0 and the deployed path recorded
    nothing about where the speech in a clause actually started. `onset_ms`
    is that position, written on this path too -- which means a live
    population can be gathered on the engine the robot really speaks with,
    with the knob off, nothing held and nothing cut.

    The second half of this test is the regression guard on that claim:
    **bytes out == bytes in**, byte for byte, with the new field written.
    And the third is that the two paths agree -- the hold on cuts to
    exactly the position the hold off merely recorded.
    """
    off = ClauseSilenceTrim(sample_rate=RATE, head=False)
    pcm = quiet(480) + quiet(300, SPEECH) + quiet(TAIL_MS)
    out = feed_all(off, pcm)

    assert out == pcm  # nothing cut, and nothing added
    assert off.head_trim_ms == 0.0
    assert off.head_trim_bounded is False
    assert off.head_max_db is None  # nothing was dropped to have a level
    assert off.onset_ms == pytest.approx(480, abs=0.5)

    on = new_trim()
    on_out = feed_all(on, pcm)
    assert on.onset_ms == off.onset_ms
    assert on.head_trim_ms == pytest.approx(
        on.onset_ms - CLAUSE_TRIM_PREROLL_MS, abs=0.5
    )
    assert len(on_out) == len(pcm) - ms_bytes(on.head_trim_ms)


def test_with_the_hold_off_nothing_is_withheld_and_the_tail_is_still_measured() -> None:
    """**The half that ships.** Every chunk leaves as it arrives -- the pieces
    out are the chunks in, in the same order and whole -- and the trailing
    silence is still MEASURED, because the onset is still measured."""
    trim = ClauseSilenceTrim(sample_rate=RATE, head=False)
    head, body, tail = quiet(480), quiet(300, SPEECH), quiet(TAIL_MS)
    step = ms_bytes(CHUNK_MS)
    pcm = head + body + tail
    first: list[bytes] = []
    for start in range(0, len(pcm), step):
        first.append(bytes(b"".join(trim.feed(pcm[start : start + step]))))

    # Every chunk straight out, byte for byte: nothing waits on anything.
    assert first[0] == pcm[:step]
    assert b"".join(first) == pcm
    assert trim.head_trim_ms == 0.0
    assert trim.head_trim_bounded is False
    # ...and the onset was still measured, so the tail is still read.
    assert trim.onset_level_db == pytest.approx(dbfs(SPEECH), abs=0.5)
    out = b"".join(first) + b"".join(trim.flush())
    assert trim.tail_ms == pytest.approx(TAIL_MS, abs=0.5)
    assert out == pcm


@pytest.mark.parametrize("lookahead", [1, 0])
@pytest.mark.asyncio
async def test_over_the_gateway_the_default_holds_nothing_back(
    lookahead: int, monkeypatch
) -> None:
    """The same clause over the gateway with the environment as deployed: the
    clause goes out byte for byte and only the pause is shorter.

    **The knob is PINNED here and not inherited.** This test and the one above
    are what make this file readable as the canary for the deployed state, and
    a test that asserts "the default" while reading whatever the shell exports
    cannot tell the default from the shell: run under
    `BRAIN_CLAUSE_TRIM_HEAD=1` these two failed, which is the one state in
    which somebody is most likely to be running them.
    """
    monkeypatch.setenv(CLAUSE_TRIM_HEAD_ENV, "0")
    pcm = quiet(480) + quiet(300, SPEECH) + quiet(TAIL_MS)
    rows: list = []
    sends = await speak_one(ShapedTtsEngine(pcm), lookahead, rows)

    assert b"".join(sends.binary) == pcm + quiet(PAUSE_SENTENCE_MS - TAIL_MS)
    clause = [row for row in rows if row.get("event") == TTS_TRACE_EVENT][0]["clauses"][0]
    assert clause["head_trim_ms"] == 0.0
    assert clause["tail_ms"] == pytest.approx(TAIL_MS, abs=0.5)
    assert clause["pause_applied_ms"] == PAUSE_SENTENCE_MS - TAIL_MS


# --------------------------------------------------------------------------
# the tail is SWAPPED FOR THE PAUSE, never held for
# --------------------------------------------------------------------------


def test_a_tail_shorter_than_the_pause_is_taken_off_it() -> None:
    """The median clause: a 165 ms tail and a 200 ms sentence pause.

    Nothing is held and nothing is cut. The trailing run is measured off what
    has ALREADY BEEN SENT and the gateway appends 35 ms of its own zeros
    instead of 200, so the total silence at the boundary is what it always
    was and not one byte of it was waited for.
    """
    trim = ClauseSilenceTrim(sample_rate=RATE, head=False)
    pcm = quiet(480) + quiet(300, SPEECH) + quiet(165)
    out = feed_all(trim, pcm)

    assert trim.tail_ms == pytest.approx(165, abs=0.5)
    assert trim.pause_after(PAUSE_SENTENCE_MS) == 35
    assert trim.pause_applied_ms == 35
    assert len(out) == len(pcm)
    assert out == pcm


def test_a_ceiling_cut_keeps_its_tail_and_that_is_the_price() -> None:
    """**The half of this trade that costs something, asserted not described.**

    `PAUSE_CLAUSE_MS` is 0, so a ceiling cut -- the cutter breaking a long
    sentence mid-way -- asks for no pause at all and there is nothing to take
    the tail off. The clause's own 165 ms therefore stays on the wire, where
    the rolling window would have cut it. It is the deliberate cost of not
    holding: 165 ms of silence at a mid-sentence cut, against 295 ms of delay
    at the start of every clause in the reply.
    """
    trim = ClauseSilenceTrim(sample_rate=RATE, head=False)
    pcm = quiet(480) + quiet(300, SPEECH) + quiet(TAIL_MS)
    out = feed_all(trim, pcm)

    assert trim.tail_ms == pytest.approx(TAIL_MS, abs=0.5)
    assert trim.pause_after(0) == 0
    assert out == pcm


def test_a_tail_longer_than_the_pause_appends_nothing_and_is_not_cut() -> None:
    """A 300 ms tail against a 200 ms pause: the pause goes to zero and the
    tail STAYS. The audio is already on the wire by then -- that is the cost
    of not holding it, and it is the deliberate half of the trade."""
    trim = ClauseSilenceTrim(sample_rate=RATE, head=False)
    pcm = quiet(480) + quiet(300, SPEECH) + quiet(300)
    out = feed_all(trim, pcm)

    assert trim.tail_ms == pytest.approx(300, abs=0.5)
    assert trim.pause_after(PAUSE_SENTENCE_MS) == 0
    assert len(out) == len(pcm)
    assert out == pcm
