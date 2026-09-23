"""The clause silence trim: the head, the tail, the bound, and the pre-roll.

Task 74, implementing gx10-2's B.7/B.7b/B.7c/B.7d measurement of stored PCM.

What that measurement found, and why each test below exists:

* **The head is constant, not proportional.** Over ten clauses of 17-191
  characters the leading silence ran 450-900 ms (median 490, mean 546, sd 133)
  at r = -0.455 against character count -- the 17-character clause carried a
  680 ms head. So the trim is DETECTED per clause and a constant is never
  subtracted: `test_a_zero_head_and_a_tail_are_trimmed_to_the_onset`.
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

The bound and the pass-through are the two shapes that must not be touched at
all: a clause whose head runs past `CLAUSE_TRIM_HEAD_MAX_MS` goes out as it
came in with the overrun RECORDED, and a clause that starts on its first
sample comes out byte for byte.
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
    CLAUSE_TRIM_POSTROLL_MS,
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
#: A 165 ms trailing run, read back in whole 10 ms frames from the end: the
#: frame that straddles the last speech sample counts as audio, so sixteen
#: frames of silence are found, not sixteen and a half.
TAIL_FOUND_MS = 160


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


def test_a_zero_head_and_a_tail_are_trimmed_to_the_onset() -> None:
    """gx10-2's median clause: a 480 ms head and a 165 ms tail."""
    head, body, tail = quiet(480), quiet(300, SPEECH), quiet(165)
    trim = new_trim()
    out = feed_all(trim, head + body + tail)

    # 480 ms of head less the 40 ms pre-roll that is kept.
    assert trim.head_trim_ms == pytest.approx(480 - CLAUSE_TRIM_PREROLL_MS, abs=0.5)
    assert trim.head_trim_bounded is False
    assert trim.onset_level_db == pytest.approx(dbfs(SPEECH), abs=0.5)

    # The tail is measured in whole 10 ms frames back from the END, so a 165 ms
    # run reads as sixteen silent frames plus a seventeenth that straddles the
    # last of the speech and is therefore audio: 160 ms of silence found, 40 ms
    # of post-roll kept, 120 ms cut. The 5 ms the quantisation leaves behind is
    # the price of never cutting into a frame that holds any speech at all.
    assert trim.tail_trim_ms == pytest.approx(TAIL_FOUND_MS - CLAUSE_TRIM_POSTROLL_MS, abs=0.5)

    # What survives is pre-roll + speech + what the post-roll and the frame
    # quantisation leave of the tail, in that order.
    kept_tail = 165 - (TAIL_FOUND_MS - CLAUSE_TRIM_POSTROLL_MS)
    assert len(out) == ms_bytes(CLAUSE_TRIM_PREROLL_MS + 300 + kept_tail)
    assert out[: ms_bytes(CLAUSE_TRIM_PREROLL_MS)] == quiet(CLAUSE_TRIM_PREROLL_MS)
    assert out[ms_bytes(CLAUSE_TRIM_PREROLL_MS) : ms_bytes(CLAUSE_TRIM_PREROLL_MS + 300)] == body
    assert out[ms_bytes(CLAUSE_TRIM_PREROLL_MS + 300) :] == quiet(kept_tail)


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
    assert trim.tail_trim_ms == 0.0
    assert trim.head_trim_bounded is False


# --------------------------------------------------------------------------
# 4. the bound
# --------------------------------------------------------------------------


def test_a_head_past_the_bound_is_sent_as_is_and_recorded() -> None:
    """Past `CLAUSE_TRIM_HEAD_MAX_MS` the clause goes out whole and says so."""
    head = quiet(CLAUSE_TRIM_HEAD_MAX_MS + 300)
    body = quiet(300, SPEECH)
    trim = new_trim()
    out = feed_all(trim, head + body)

    assert trim.head_trim_bounded is True
    assert trim.head_trim_ms == 0.0
    assert out == head + body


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


def test_the_trim_writes_its_four_fields_on_the_clause_row() -> None:
    trim = new_trim()
    feed_all(trim, quiet(480) + quiet(300, SPEECH) + quiet(165))
    trace = TtsTrace()
    trace.clause_start("Hello there.")
    trace.clause_end(pause_ms=200, trim=trim)
    row = trace.clauses[0].as_row(RATE)

    assert set(CLAUSE_TRIM_FIELDS) <= set(row)
    assert row["head_trim_ms"] == pytest.approx(440, abs=0.5)
    assert row["tail_trim_ms"] == pytest.approx(120, abs=0.5)
    assert row["onset_level_db"] == pytest.approx(dbfs(SPEECH), abs=0.5)
    assert row["head_trim_bounded"] is False


def test_a_clause_row_with_no_trim_carries_the_fields_as_nulls() -> None:
    """Every construction site keeps working: the fields are optional and a
    clause that was never trimmed says so rather than claiming a zero trim."""
    trace = TtsTrace()
    trace.clause_start("Hello there.")
    trace.clause_end(pause_ms=200)
    row = trace.clauses[0].as_row(RATE)
    assert row["head_trim_ms"] is None
    assert row["tail_trim_ms"] is None
    assert row["onset_level_db"] is None
    assert row["head_trim_bounded"] is None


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
    assert trim.tail_trim_ms == 0.0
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
    assert trim.tail_trim_ms == 0.0


def test_the_tail_never_holds_more_than_its_own_window() -> None:
    """Whatever the engine's chunking, the tail withholds at most
    `CLAUSE_TRIM_TAIL_MAX_MS` + the post-roll -- so a short clause's FIRST
    audio is never waiting on a second chunk behind it."""
    trim = ClauseSilenceTrim(sample_rate=RATE, head=False)
    step = ms_bytes(CHUNK_MS)
    out = trim.feed(quiet(CHUNK_MS, SPEECH))
    held = step - sum(len(p) for p in out)
    assert held == ms_bytes(CLAUSE_TRIM_TAIL_MAX_MS + CLAUSE_TRIM_POSTROLL_MS)


def test_the_trim_disabled_is_a_pass_through() -> None:
    trim = ClauseSilenceTrim(sample_rate=RATE, enabled=False)
    pcm = quiet(480) + quiet(300, SPEECH) + quiet(165)
    assert feed_all(trim, pcm) == pcm
    assert trim.head_trim_ms == 0.0
    assert trim.tail_trim_ms == 0.0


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
async def test_over_the_gateway_the_head_goes_and_the_pause_survives(
    lookahead: int, monkeypatch
) -> None:
    """The socket gets the trimmed clause and then the WHOLE 200 ms pause.

    The contract's inter-clause pause is the gateway's own zeros, appended
    after the engine's last byte by `_send_frames(self._silence(...))`, so it
    never passes through the trim -- and a trim that reached it would eat the
    boundary the Pi hears between clauses.
    """
    monkeypatch.setenv(CLAUSE_TRIM_HEAD_ENV, "1")
    pcm = quiet(480) + quiet(300, SPEECH) + quiet(165)
    rows: list = []
    sends = await speak_one(ShapedTtsEngine(pcm), lookahead, rows)

    kept_tail = 165 - (TAIL_FOUND_MS - CLAUSE_TRIM_POSTROLL_MS)
    trimmed = pcm[ms_bytes(480 - CLAUSE_TRIM_PREROLL_MS) : len(pcm) - ms_bytes(165 - kept_tail)]
    pause = quiet(PAUSE_SENTENCE_MS)
    assert b"".join(sends.binary) == trimmed + pause

    trace = [row for row in rows if row.get("event") == TTS_TRACE_EVENT][0]
    clause = trace["clauses"][0]
    assert clause["head_trim_ms"] == pytest.approx(440, abs=0.5)
    assert clause["tail_trim_ms"] == pytest.approx(120, abs=0.5)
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


def test_with_the_hold_off_nothing_is_withheld_and_the_tail_is_still_cut() -> None:
    """**The half that ships.** Every chunk leaves as it arrives -- the pieces
    out are the chunks in, in the same order, until the tail's window -- and
    the trailing silence is still cut, because the onset is still MEASURED."""
    trim = ClauseSilenceTrim(sample_rate=RATE, head=False)
    head, body, tail = quiet(480), quiet(300, SPEECH), quiet(165)
    step = ms_bytes(CHUNK_MS)
    pcm = head + body + tail
    first: list[bytes] = []
    for start in range(0, len(pcm), step):
        first.append(bytes(b"".join(trim.feed(pcm[start : start + step]))))

    # The first chunk is let straight out but for the tail's own window:
    # nothing waits on a chunk behind it.
    assert first[0] == pcm[: step - ms_bytes(CLAUSE_TRIM_TAIL_MAX_MS + CLAUSE_TRIM_POSTROLL_MS)]
    assert trim.head_trim_ms == 0.0
    assert trim.head_trim_bounded is False
    # ...and the onset was still measured, so the tail is still cut.
    assert trim.onset_level_db == pytest.approx(dbfs(SPEECH), abs=0.5)
    out = b"".join(first) + b"".join(trim.flush())
    assert trim.tail_trim_ms == pytest.approx(TAIL_FOUND_MS - CLAUSE_TRIM_POSTROLL_MS, abs=0.5)
    assert out == pcm[: len(pcm) - ms_bytes(trim.tail_trim_ms)]


@pytest.mark.parametrize("lookahead", [1, 0])
@pytest.mark.asyncio
async def test_over_the_gateway_the_default_holds_nothing_back(lookahead: int) -> None:
    """The same clause over the gateway with the environment as deployed: the
    head is untouched, the tail is cut, and the pause still survives."""
    pcm = quiet(480) + quiet(300, SPEECH) + quiet(165)
    rows: list = []
    sends = await speak_one(ShapedTtsEngine(pcm), lookahead, rows)

    cut = TAIL_FOUND_MS - CLAUSE_TRIM_POSTROLL_MS
    assert b"".join(sends.binary) == pcm[: len(pcm) - ms_bytes(cut)] + quiet(PAUSE_SENTENCE_MS)
    clause = [row for row in rows if row.get("event") == TTS_TRACE_EVENT][0]["clauses"][0]
    assert clause["head_trim_ms"] == 0.0
    assert clause["tail_trim_ms"] == pytest.approx(cut, abs=0.5)
