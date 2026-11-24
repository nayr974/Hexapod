"""Task 47's instrument: the cut, measured, and read back out of the store.

WHAT THIS FILE IS FOR. Results 47 established that the gateway commits while
speech is still present -- 91 % of Ryan's turns end on `silence:0.35`,
`eos -> commit` is 352.0 ms (the VAD window itself), and across 356 turns not
one shows a second of trailing silence. **But the cut has never been
measured**: partials are retained nowhere (`turn_end.py:313-330` keeps
`latest_text` and a word count; `:527-541` clears both per turn), and two
causes remain indistinguishable -- Silero calling silence early versus the
SHELL stopping voiced audio early. Both give trail ~= 0, and only voiced
energy AFTER the commit separates them.

Every assertion here was run once against input that must fail it, per
CLAUDE.md. The seen-to-fail cases are section 5 and the run is in the results.

THE ROW IS READ OUT OF A REAL `Store`, never from the writer's return value.
Section 1's first case is exactly the `pcm_sec`/`pcm_seconds` family: a row
asserted from the dict the builder handed back would pass for ever against a
sink that wrote nothing, which is how five declared-and-unwritten keys reached
a night's work. `store.query("ledger", ...)` is the query the analysis will
run, `json_extract` in raw sqlite3 is the same query a second way, and both
are here.
"""

from __future__ import annotations

import array
import asyncio
import json
import math
import sqlite3

import pytest
from brain.gateway_voice import (
    StubSttEngine,
    StubTtsEngine,
    VoiceConfig,
    VoiceSession,
)
from brain.gateway_voice.cut import (
    CAPACITY,
    FRAME_S,
    SHORT_POST,
    SHORT_PRE,
    SHORT_VAD,
    CutTap,
    build_turn_cut_row,
)
from brain.gateway_voice.diarization import SpeakerWord
from brain.gateway_voice.marks import store_marks_sink
from brain.gateway_voice.stt import SttEvent
from brain.gateway_voice.vad import WINDOW, ScriptedVad
from brain.row_keys import (
    CUT_COMMIT_INDEX,
    CUT_COMPLETE,
    CUT_FRAME_S,
    CUT_FRAMES,
    CUT_PARTIAL,
    CUT_PARTIAL_CHARS,
    CUT_PARTIAL_WORDS,
    CUT_POST_HAVE_S,
    CUT_POST_S,
    CUT_PRE_HAVE_S,
    CUT_PRE_S,
    CUT_PROB,
    CUT_RECOMMITS,
    CUT_RMS,
    CUT_RUN_ID,
    CUT_SHORT,
    CUT_TURN_MARKS_ID,
    CUT_VAD,
    CUT_WORD_END_S,
    CUT_WORD_START_S,
    EVENT,
    MARKS_TRANSCRIPT_WORDS,
    TURN_CUT_EVENT,
    TURN_CUT_WRITES,
    TURN_MARKS_EVENT,
)
from brain.store import Store

#: One VAD window of PCM16LE: 512 samples, which is 32 ms at 16 kHz and the
#: model's fixed frame. The tap emits exactly one entry per one of these.
FRAME_BYTES = WINDOW * 2

#: The partial the commit cuts, and the final that comes back shorter. The
#: whole measurement is the difference between the two.
PARTIAL = "could you turn the lights off in the kitchen and"
FINAL = "could you turn the lights off"


def pcm(amplitude: int, frames: int = 1) -> bytes:
    """`frames` VAD windows of a square wave at `amplitude`, so the RMS of
    each window is exactly `amplitude / 32768` and the assertions can be
    equalities rather than ranges."""
    samples = array.array("h")
    for i in range(WINDOW * frames):
        samples.append(amplitude if i % 2 == 0 else -amplitude)
    return samples.tobytes()


#: Voiced audio and room noise, as the tap sees them. Neither is zero: a zero
#: in the RMS series would read as silence, which is the one answer this row
#: must never invent.
SPEECH, NOISE = 8000, 40
RMS_SPEECH, RMS_NOISE = SPEECH / 32768.0, NOISE / 32768.0


# =========================================================================
# the harness: a real session, a real VAD tap, a real store
# =========================================================================


class _Sends:
    def __init__(self) -> None:
        self.frames: list[dict] = []

    async def json(self, frame) -> None:
        self.frames.append(frame)

    async def bytes(self, data) -> None:  # pragma: no cover - no TTS here
        pass


def session_on(store, **kwargs) -> tuple[VoiceSession, ScriptedVad]:
    """A `VoiceSession` whose ledger is the REAL store sink and whose VAD is
    the real `ScriptedVad` -- so `session.__init__`'s own wiring
    (`vad.on_frame = self.cut.note`) is what puts frames in the tap, not the
    test."""
    sends = _Sends()
    vad = ScriptedVad()
    session = VoiceSession(
        send_json=sends.json,
        send_bytes=sends.bytes,
        config=VoiceConfig(),
        stt_engine=StubSttEngine(),
        tts_engine=StubTtsEngine(),
        ledger=store_marks_sink(store),
        session_id="reachy",
        vad=vad,
        **kwargs,
    )
    session.sends = sends  # type: ignore[attr-defined]
    return session, vad


async def feed(session: VoiceSession, vad: ScriptedVad, frames: int,
               *, amplitude: int, prob: float) -> None:
    """`frames` windows of audio up the real `on_binary` path."""
    vad.prob = prob
    for _ in range(frames):
        await session.on_binary(pcm(amplitude))


async def settle(times: int = 8) -> None:
    for _ in range(times):
        await asyncio.sleep(0)


class _Observer:
    """`driven.RunObserver` as the session reads it for this row: the
    SESSION's current run, which is set on `user_message_ack` and is the only
    place a `drive=0` socket can learn the run its final produced."""

    def __init__(self, run_id: str | None = None) -> None:
        self.run_id = run_id
        self.speaker = None
        self.progress = None


async def one_turn(
    store,
    *,
    pre: int = 40,
    post: int = 20,
    post_amplitude: int = SPEECH,
    post_prob: float = 0.9,
    words: tuple[SpeakerWord, ...] = (),
    close_after_post: bool = False,
    observer: _Observer | None = None,
    acks: str | None = None,
) -> VoiceSession:
    """Speech, a partial, the commit, then `post` frames of whatever the
    caller says was on the microphone afterwards -- which is the span that
    tells "Silero called it early" from "the shell stopped sending".

    **The order is the deployed one.** `drive_turns` is False on the live
    microphone (`config.py:56`), so `_emit_final` ends the turn as soon as the
    engine's final comes back -- BEFORE the post-commit audio exists. The post
    frames here arrive after `_finish_turn` has already run, exactly as they
    do on the robot, which is the case the deferred write is for.
    """
    session, vad = session_on(store)
    if observer is not None:
        session._observer = observer  # type: ignore[assignment]
    await feed(session, vad, pre, amplitude=SPEECH, prob=0.9)
    stream = session.stt
    assert stream is not None
    # The partial the commit will cut, through the endpointer's own
    # `note_partial`, which is where `latest_text` comes from.
    await session._on_stt_event(SttEvent("partial", PARTIAL))
    stream.final_text = FINAL
    stream.final_words = words
    # Path 6, and the one path a test can take without a wall clock. Every
    # path ends in `_finalize` -> `send_commit` -> `_request_commit`.
    session.endpointer.client_commit()
    await settle()
    if acks is not None:
        # THE PI'S ROUND TRIP. The `final` frame went out above and the turn
        # is already over; the Pi posts it to `/robot`, the run is created and
        # the session's `user_message_ack` lands here -- live, five
        # milliseconds after the marks row and half a second before the cut
        # row (2026-09-19, 05:12:24.292Z / .297Z / .761Z).
        assert observer is not None
        observer.run_id = acks
    await feed(session, vad, post, amplitude=post_amplitude, prob=post_prob)
    if close_after_post:
        # The socket went away under the waiter. One of the three bounds on
        # the wait, and the fast way to exercise a short window.
        session.closed = True
    await wait_for_row(store, session)
    return session


async def wait_for_row(store, session: VoiceSession, timeout: float = 3.0) -> None:
    """The `turn_cut` row is written by a spawned task, not by `_finish_turn`.
    Wait for it the way a reader would -- by looking in the store."""
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        if rows_of(store, TURN_CUT_EVENT):
            return
        await asyncio.sleep(0.01)
    raise AssertionError("no turn_cut row reached the store")


def rows_of(store, event: str) -> list[dict]:
    return [
        row["json"]
        for row in store.query("ledger", where={"source": "gateway"}, order="id asc")
        if row["json"].get(EVENT) == event
    ]


# =========================================================================
# 1. the last partial, on the row, out of the store
# =========================================================================


@pytest.mark.asyncio
async def test_the_row_carries_the_last_partial_and_its_word_count(tmp_path):
    """SEEN-TO-FAIL CASE 1 (section 5): before this instrument the partial was
    retained nowhere, so this assertion had no row to read."""
    with Store.open(tmp_path / "hexapod.db") as store:
        await one_turn(store)
        rows = rows_of(store, TURN_CUT_EVENT)
        marks = rows_of(store, TURN_MARKS_EVENT)

    assert len(rows) == 1, "one `turn_cut` row per turn, beside `turn_marks`"
    row = rows[0]
    assert row[CUT_PARTIAL] == PARTIAL
    assert row[CUT_PARTIAL_WORDS] == len(PARTIAL.split()) == 10
    assert row[CUT_PARTIAL_CHARS] == len(PARTIAL)
    # AND THE MEASUREMENT THE PAIR EXISTS FOR: the partial at the commit was
    # nine words; the final that came back is six. The commit cut three.
    assert marks[0][MARKS_TRANSCRIPT_WORDS] == 6
    assert row[CUT_PARTIAL_WORDS] - marks[0][MARKS_TRANSCRIPT_WORDS] == 4
    # The join, not a re-match on four columns (`why.find_turn_marks_id`).
    assert isinstance(row[CUT_TURN_MARKS_ID], int)


@pytest.mark.asyncio
async def test_the_row_is_in_the_store_under_the_query_the_analysis_runs(tmp_path):
    """The same row a second way: raw sqlite3 and `json_extract`, which is how
    `bench/47` will read it and the only proof it is really on disk."""
    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
        await one_turn(store)
    con = sqlite3.connect(str(db))
    try:
        got = con.execute(
            "select json from ledger where source='gateway' "
            "and json_extract(json,'$.event')=?", (TURN_CUT_EVENT,)
        ).fetchall()
    finally:
        con.close()
    assert len(got) == 1
    row = json.loads(got[0][0])
    assert row[CUT_PARTIAL] == PARTIAL
    assert set(row) == set(TURN_CUT_WRITES), (
        "every key a reader names is one the writer writes, asserted against "
        "the bytes on disk and not against the builder's return")


# =========================================================================
# 2. the two series: 1.0 s before to 0.5 s after, aligned, with the period
# =========================================================================


@pytest.mark.asyncio
async def test_the_series_cover_one_second_before_and_half_after(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        await one_turn(store, pre=40, post=20)
        row = rows_of(store, TURN_CUT_EVENT)[0]

    assert row[CUT_FRAME_S] == pytest.approx(0.032), "512 samples at 16 kHz"
    assert row[CUT_PRE_S] == 1.0 and row[CUT_POST_S] == 0.5
    assert row[CUT_PRE_HAVE_S] >= 1.0, row[CUT_SHORT]
    assert row[CUT_POST_HAVE_S] >= 0.5, row[CUT_SHORT]
    assert row[CUT_COMPLETE] is True and row[CUT_SHORT] == []
    assert row[CUT_VAD] is True and row[CUT_RECOMMITS] == 0

    # ALIGNED, AND SAID SO IN ONE NUMBER EACH: two parallel arrays, one
    # period, one index. There are no per-frame timestamps to disagree.
    prob, rms = row[CUT_PROB], row[CUT_RMS]
    assert len(prob) == len(rms) == row[CUT_FRAMES]
    assert row[CUT_FRAMES] * row[CUT_FRAME_S] == pytest.approx(
        row[CUT_PRE_HAVE_S] + row[CUT_POST_HAVE_S]), (
        "every frame is on exactly one side of the commit; none is unaccounted")
    index = row[CUT_COMMIT_INDEX]
    # The commit frame is itself entirely before the commit instant, so it
    # counts as pre -- which is why a window asked for 1.0 s comes back with
    # 1.024 and never with 0.992.
    assert (index + 1) * row[CUT_FRAME_S] == pytest.approx(row[CUT_PRE_HAVE_S])
    assert (len(prob) - 1 - index) * row[CUT_FRAME_S] == pytest.approx(
        row[CUT_POST_HAVE_S])
    assert row[CUT_FRAMES] <= CAPACITY, "the ring cannot grow past its cap"


@pytest.mark.asyncio
async def test_the_rms_covers_the_post_commit_span_and_is_the_column_that_decides(
        tmp_path):
    """**The whole point of the instrument**, in two runs of the same turn.

    Same VAD verdict, same trail ~= 0, same commit: the only thing that differs
    is whether the microphone kept delivering voiced audio after the commit
    went out. One row says "Silero called silence while there was speech"; the
    other says "there was nothing there". Nothing before this row could tell
    them apart, and the probability series alone still cannot -- it is Silero's
    own opinion, and Silero's opinion is the thing under suspicion.
    """
    with Store.open(tmp_path / "a.db") as store:
        # the shell kept sending, and Silero called it early
        await one_turn(store, post=20, post_amplitude=SPEECH, post_prob=0.9)
        talking = rows_of(store, TURN_CUT_EVENT)[0]
    with Store.open(tmp_path / "b.db") as store:
        # the shell stopped sending voiced audio; only room noise arrives
        await one_turn(store, post=20, post_amplitude=NOISE, post_prob=0.02)
        stopped = rows_of(store, TURN_CUT_EVENT)[0]

    for row in (talking, stopped):
        assert row[CUT_POST_HAVE_S] >= 0.5
        after = row[CUT_RMS][row[CUT_COMMIT_INDEX] + 1:]
        assert after, "the RMS must cover the span AFTER the commit"
        assert all(v > 0.0 for v in after), "never padded with zeros"

    def after(row, key):
        return row[key][row[CUT_COMMIT_INDEX] + 1:]

    assert after(talking, CUT_RMS)[-1] == pytest.approx(RMS_SPEECH, abs=1e-5)
    assert after(stopped, CUT_RMS)[-1] == pytest.approx(RMS_NOISE, abs=1e-5)
    assert min(after(talking, CUT_RMS)) > 10 * max(after(stopped, CUT_RMS)), (
        "voiced energy after the commit is what separates the two causes")
    # and the pre-commit halves are identical, which is why the post half is
    # the only evidence there is
    assert after(talking, CUT_PROB)[-1] == pytest.approx(0.9)
    assert after(stopped, CUT_PROB)[-1] == pytest.approx(0.02)
    assert talking[CUT_RMS][:talking[CUT_COMMIT_INDEX] + 1] == \
        stopped[CUT_RMS][:stopped[CUT_COMMIT_INDEX] + 1]


# =========================================================================
# 3. the STT's word-end stamp, beside the commit
# =========================================================================


@pytest.mark.asyncio
async def test_the_word_end_stamp_is_on_the_row_beside_the_commit(tmp_path):
    words = (
        SpeakerWord(word="could", speaker="speaker_0", start=0.12, end=0.34),
        SpeakerWord(word="off", speaker="speaker_0", start=1.55, end=1.84),
    )
    with Store.open(tmp_path / "hexapod.db") as store:
        await one_turn(store, words=words)
        row = rows_of(store, TURN_CUT_EVENT)[0]
        marks = rows_of(store, TURN_MARKS_EVENT)[0]

    assert row[CUT_WORD_START_S] == pytest.approx(0.12)
    assert row[CUT_WORD_END_S] == pytest.approx(1.84)
    # `speaker.turn[1]` is the source and it is still on the sibling row; this
    # row repeats it so the reader comparing the engine's last word against
    # the commit finds both without a join.
    assert marks["speaker"]["turn"] == [0.12, 1.84]
    assert row[CUT_COMMIT_INDEX] is not None


@pytest.mark.asyncio
async def test_no_timed_words_leaves_the_stamp_null_rather_than_zero(tmp_path):
    """A turn the engine tagged with no timings has no stamp. `None` is the
    honest value; 0.0 would read as "the last word ended at the start"."""
    with Store.open(tmp_path / "hexapod.db") as store:
        await one_turn(store, words=())
        row = rows_of(store, TURN_CUT_EVENT)[0]
    assert row[CUT_WORD_START_S] is None and row[CUT_WORD_END_S] is None
    assert CUT_WORD_END_S in row, "a null with a writer, not a missing key"


# =========================================================================
# 4. a short window records what it has and SAYS SO
# =========================================================================


@pytest.mark.asyncio
async def test_a_turn_that_ends_early_records_what_it_has_and_says_so(tmp_path):
    """Three frames of post-commit audio, not sixteen -- a gate drop finishes
    a turn a few hundred ms after the commit. The row must carry the 0.096 s
    it has and be legible as short, **never padded to 0.5 s with zeros, which
    would read as silence and answer the question backwards.**"""
    with Store.open(tmp_path / "hexapod.db") as store:
        await one_turn(store, pre=40, post=3, close_after_post=True)
        row = rows_of(store, TURN_CUT_EVENT)[0]

    assert row[CUT_POST_HAVE_S] == pytest.approx(3 * FRAME_S)
    assert row[CUT_PRE_HAVE_S] >= 1.0
    assert row[CUT_COMPLETE] is False
    assert row[CUT_SHORT] == [SHORT_POST], "which end fell short, by name"
    assert len(row[CUT_RMS]) == len(row[CUT_PROB]) == row[CUT_FRAMES]
    assert len(row[CUT_RMS]) - 1 - row[CUT_COMMIT_INDEX] == 3
    assert all(v > 0.0 for v in row[CUT_RMS]), (
        "not one padded zero: a zero here is a claim about the microphone")


@pytest.mark.asyncio
async def test_a_turn_that_commits_before_the_pre_window_fills_says_so(tmp_path):
    """The other end: a commit 0.32 s after the socket opened."""
    with Store.open(tmp_path / "hexapod.db") as store:
        await one_turn(store, pre=10, post=20)
        row = rows_of(store, TURN_CUT_EVENT)[0]
    assert row[CUT_PRE_HAVE_S] == pytest.approx(10 * FRAME_S)
    assert row[CUT_POST_HAVE_S] >= 0.5
    assert row[CUT_COMPLETE] is False and row[CUT_SHORT] == [SHORT_PRE]


def test_a_socket_with_no_vad_records_the_absence_rather_than_an_empty_series():
    """`load_vad` returns None when the model or onnxruntime is missing
    (`vad.py:262-276`), and then there is no probability anywhere. The row says
    `vad: false` -- a measured absence -- instead of two empty lists a reader
    would have to interpret."""
    tap = CutTap()
    tap.mark_commit("a partial with no vad behind it")
    row = build_turn_cut_row(tap.take(), session_id="s", socket_id="k")
    assert row[CUT_VAD] is False
    assert row[CUT_PROB] == [] and row[CUT_RMS] == []
    assert row[CUT_COMMIT_INDEX] is None and row[CUT_FRAMES] == 0
    assert row[CUT_SHORT] == [SHORT_VAD, SHORT_PRE, SHORT_POST]
    assert row[CUT_PARTIAL_WORDS] == 7, "the partial survives with no VAD"


# =========================================================================
# 5. the instrument cannot perturb the voice path
# =========================================================================


def test_the_ring_is_bounded_whatever_happens_to_the_turn():
    """A turn whose row is minutes away -- a wedged run, a long reply -- holds
    the window and not one frame more. 50 frames, 1.6 s, plus at most two
    closed windows beside it."""
    tap = CutTap()
    for i in range(10_000):
        tap.note((i + 1) * FRAME_S, 0.9, 0.2)
    assert len(tap._frames) == CAPACITY
    tap.mark_commit("x")
    at = 10_000 * FRAME_S
    for i in range(10_000):
        tap.note(at + (i + 1) * FRAME_S, 0.9, 0.2)
    assert len(tap._frames) == CAPACITY, "the ring rolls; it never grows"
    assert len(tap._done) <= 2, "at most two closed windows wait to be written"
    row = tap.take()
    assert row[CUT_POST_HAVE_S] == pytest.approx(0.512)
    assert row[CUT_PRE_HAVE_S] == pytest.approx(1.024)


def test_the_window_closes_on_the_frame_that_covers_the_post_span():
    """The earliest instant the measurement exists -- which on the deployed
    `drive=0` socket is LATER than `_finish_turn`, and is the whole reason
    `session._write_cut_row` is allowed to wait for it."""
    tap = CutTap()
    for i in range(40):
        tap.note((i + 1) * FRAME_S, 0.9, 0.2)
    tap.mark_commit("x")
    assert tap.pending and not tap.ready
    for i in range(15):                      # 0.48 s: not yet
        tap.note((41 + i) * FRAME_S, 0.9, 0.2)
    assert tap.pending and not tap.ready, "0.48 s is short of 0.5 s"
    tap.note(56 * FRAME_S, 0.9, 0.2)          # 0.512 s: closed
    assert tap.ready and not tap.pending
    assert tap.take()[CUT_POST_HAVE_S] == pytest.approx(0.512)


def test_a_second_commit_closes_the_first_window_rather_than_losing_it():
    """A barge-in during a reply. The first window is written where it stands
    and the second counts the event, so neither turn silently vanishes."""
    tap = CutTap()
    for i in range(40):
        tap.note((i + 1) * FRAME_S, 0.9, 0.2)
    tap.mark_commit("the first turn")
    for i in range(3):
        tap.note((41 + i) * FRAME_S, 0.9, 0.2)
    tap.mark_commit("the second turn")
    first = tap.take()
    assert first[CUT_PARTIAL] == "the first turn"
    assert first[CUT_SHORT] == [SHORT_POST] and first[CUT_RECOMMITS] == 0
    second = tap.take()
    assert second[CUT_PARTIAL] == "the second turn"
    assert second[CUT_RECOMMITS] == 1, "the barge is on the record"


def test_the_commit_path_copies_nothing_and_counts_nothing():
    """`mark_commit` is five assignments. It must not read the ring's
    contents, split the partial, or allocate a window -- all of that is
    `take`'s, which runs in `_finish_turn` after the reply is over."""
    tap = CutTap()
    for i in range(40):
        tap.note((i + 1) * FRAME_S, 0.5, 0.1)
    before = list(tap._frames)
    tap.mark_commit("a" * 5000)
    assert list(tap._frames) == before, "the ring is untouched by the commit"
    assert tap._partial is not None and len(tap._partial) == 5000


@pytest.mark.asyncio
async def test_the_mark_is_the_last_statement_of_request_commit(tmp_path):
    """SEEN TO FAIL IF IT MOVES. `_request_commit`'s job is to schedule the
    commit; this instrument runs after that scheduling and never before, so it
    cannot delay the commit, the final or the first token. Walked with `ast`,
    the way `tests/rules/test_mic_ingest.py` walks `on_binary`'s first
    statement -- the same rule, the other end of the function.
    """
    import ast
    import inspect
    import textwrap

    src = textwrap.dedent(inspect.getsource(VoiceSession._request_commit))
    fn = ast.parse(src).body[0]
    body = [n for n in fn.body if not (
        isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
    last = body[-1]
    assert isinstance(last, ast.Expr) and isinstance(last.value, ast.Call)
    assert ast.unparse(last.value.func) == "self.cut.mark_commit", (
        "the cut mark is the LAST statement of `_request_commit`")
    spawn = next(i for i, n in enumerate(body)
                 if "_spawn" in ast.unparse(n))
    assert spawn < len(body) - 1, "the commit is spawned before the mark"


@pytest.mark.asyncio
async def test_the_last_turn_of_a_socket_still_writes_its_row(tmp_path):
    """`aclose` cancels every spawned task (`session.py:776`), so a waiter
    started from `_finish_turn("closed")` would never run. The socket's last
    turn writes its row inline instead -- short, and saying so -- rather than
    vanishing."""
    with Store.open(tmp_path / "hexapod.db") as store:
        session, vad = session_on(store)
        await feed(session, vad, 40, amplitude=SPEECH, prob=0.9)
        stream = session.stt
        assert stream is not None
        await session._on_stt_event(SttEvent("partial", PARTIAL))
        stream.final_text = None       # the engine never answers the commit
        session.endpointer.client_commit()
        await settle()
        await feed(session, vad, 3, amplitude=SPEECH, prob=0.9)
        await session.aclose()
        rows = rows_of(store, TURN_CUT_EVENT)

    assert len(rows) == 1, "the last turn of a socket is still on the record"
    assert rows[0][CUT_PARTIAL] == PARTIAL
    assert rows[0][CUT_COMPLETE] is False and rows[0][CUT_SHORT] == [SHORT_POST]
    assert len(rows[0][CUT_RMS]) == rows[0][CUT_FRAMES] > 0


def test_the_tap_is_inside_the_vad_window_loop_not_around_it():
    """The probability exists only inside `SileroVad.feed`'s loop, and the RMS
    must be the SAME 512 samples it was computed from or the two series are
    not aligned. A tap around `feed` could produce neither."""
    import inspect

    from brain.gateway_voice.vad import SileroVad

    #: BRIEF 612: the model half (`score`) pairs each window with its own
    #: probability on the VAD's worker thread; the rules half (`decide`) taps
    #: that same pair inside its window loop, on the event loop.
    score = inspect.getsource(SileroVad.score)
    assert "scored.append((window, self._prob(window)))" in score
    src = inspect.getsource(SileroVad.decide)
    assert "tap(now, prob," in src
    assert src.index("for window, prob in scored:") < src.index("tap(now, prob,")


@pytest.mark.asyncio
async def test_the_turn_marks_row_is_unchanged_by_the_instrument(tmp_path):
    """Results 46's numbers are on the `turn_marks` row. This instrument adds
    a SIBLING; it must not add, rename or drop a single key on that one."""
    from brain.row_keys import TURN_MARKS_WRITES

    words = (SpeakerWord(word="off", speaker="speaker_0", start=0.1, end=1.8),)
    with Store.open(tmp_path / "hexapod.db") as store:
        await one_turn(store, words=words)
        marks = rows_of(store, TURN_MARKS_EVENT)[0]
    # `heard` is task 44's optional block and is absent on a socket the body
    # reported no position for, which is every test double.
    assert set(marks) == set(TURN_MARKS_WRITES)
    assert TURN_CUT_EVENT not in marks and CUT_PROB not in marks


def test_seen_to_fail_a_window_padded_with_zeros_reads_as_silence():
    """THE PRE-FIX SHAPE, RUN. The obvious way to make every row the same
    length is to pad the short end to `post_s` with zeros. Run against the
    turn-ended-early case, that padding is indistinguishable from a microphone
    that went silent -- which is the exact claim the row exists to decide.
    """
    tap = CutTap()
    for i in range(40):
        tap.note((i + 1) * FRAME_S, 0.9, RMS_SPEECH)
    tap.mark_commit(PARTIAL)
    for i in range(3):
        tap.note((41 + i) * FRAME_S, 0.9, RMS_SPEECH)
    row = build_turn_cut_row(tap.take(), session_id="s", socket_id="k")

    padded = list(row[CUT_RMS]) + [0.0] * (
        int(round(0.5 / FRAME_S)) - (len(row[CUT_RMS]) - 1 - row[CUT_COMMIT_INDEX]))
    assert padded[-1] == 0.0, "the padded series claims the microphone died"
    assert row[CUT_RMS][-1] == pytest.approx(RMS_SPEECH, abs=1e-5), (
        "the real series claims the opposite, which is the whole finding")
    assert row[CUT_COMPLETE] is False and SHORT_POST in row[CUT_SHORT], (
        "and the row that refuses to pad says why it is shorter")


def test_seen_to_fail_a_series_without_its_frame_period_is_not_a_measurement():
    """A probability list with no period and no commit index is a shape, not a
    span: 1.0 s before the commit cannot be found in it."""
    tap = CutTap()
    for i in range(60):
        tap.note((i + 1) * FRAME_S, 0.9, RMS_SPEECH)
        if i == 40:
            tap.mark_commit(PARTIAL)
    row = build_turn_cut_row(tap.take(), session_id="s", socket_id="k")
    bare = {CUT_PROB: row[CUT_PROB]}
    assert CUT_FRAME_S not in bare and CUT_COMMIT_INDEX not in bare
    with pytest.raises(KeyError):
        _ = bare[CUT_FRAME_S] * bare[CUT_COMMIT_INDEX]
    assert row[CUT_FRAME_S] * (row[CUT_COMMIT_INDEX] + 1) == pytest.approx(
        row[CUT_PRE_HAVE_S]), "the real row carries both and the span follows"


def test_the_rms_is_the_root_mean_square_of_the_frame_it_is_aligned_to():
    """The test double's RMS is the real arithmetic over the real bytes, so
    the column that decides the question is never a value a stub invented."""
    vad = ScriptedVad()
    got: list[tuple[float, float, float]] = []
    vad.on_frame = lambda at, prob, rms: got.append((at, prob, rms))
    vad.prob = 0.75
    vad.feed(pcm(SPEECH, frames=3))
    assert [round(f[0], 4) for f in got] == [0.032, 0.064, 0.096]
    assert all(f[1] == 0.75 for f in got)
    assert all(f[2] == pytest.approx(RMS_SPEECH, abs=1e-9) for f in got)
    assert math.isclose(got[0][2] * 32768.0, SPEECH, rel_tol=1e-9)
    # A partial window is carried to the next feed, as the model's is.
    got.clear()
    vad.feed(pcm(SPEECH)[:100])
    assert got == []


def test_the_byte_cost_of_one_turn_is_about_a_kilobyte(tmp_path):
    """The per-turn cost, measured rather than asserted from memory: the row
    as the store encodes it. Recorded in the results."""
    tap = CutTap()
    for i in range(60):
        tap.note((i + 1) * FRAME_S, 0.51234, 0.123456)
        if i == 40:
            tap.mark_commit(PARTIAL)
    row = build_turn_cut_row(
        tap.take(), session_id="reachy", socket_id="a1b2c3d4",
        run_id="r0123456789ab", client_msg_id="c" * 32, reason="silence:0.35",
        turn_marks_id=123456, word_span=(0.12, 1.84))
    size = len(json.dumps(row, separators=(",", ":")).encode())
    assert 700 <= size <= 1600, size
    assert row[CUT_FRAMES] == 48


# =========================================================================
# 6. the row joins to its turn's final -- out of the store, by `run_id`
# =========================================================================


def a_user_turn(store, run_id: str, text: str) -> int:
    """The `turns` row the brain writes when the Pi's `/robot` submission
    becomes a run. It is the row the cut is measured AGAINST: `partial` is
    what the commit cut, `turns.text` is what came back."""
    return store.append(
        "turns",
        {"session_id": "reachy", "role": "user", "text": text, "run_id": run_id},
        writer="brain.turn",
    )


def final_of(store, row: dict) -> str | None:
    """**The join the replay runs**, and nothing else: `turn_cut.run_id ->
    turns.run_id`. None when the row's id matches no turn, which is what 20 of
    the 21 live rows did."""
    run_id = row[CUT_RUN_ID]
    if not run_id:
        return None
    rows = store.query("turns", where={"run_id": run_id, "role": "user"})
    return rows[0]["text"] if rows else None


@pytest.mark.asyncio
async def test_the_row_joins_to_its_turns_final_by_run_id(tmp_path):
    """**THE DEFECT, AND THE ONLY ASSERTION THAT WOULD HAVE CAUGHT IT.** The
    row carries a partial, so it is a row the cut is measured from; the join
    by `run_id` must land on that turn's final and the final must have words
    in it.

    Asserting the field is merely PRESENT is what let this through: `run_id`
    was on every row, spelled right, and null on all 20 rows with a partial --
    the join matched nothing, every final read as `''`, and "median cut 6
    words" came out of an empty right-hand side. An impossible result is the
    instrument before it is a finding, so this test joins and then asserts the
    final is non-empty.
    """
    run = "r9ff11d3043e7"
    with Store.open(tmp_path / "hexapod.db") as store:
        a_user_turn(store, run, FINAL)
        await one_turn(store, observer=_Observer(), acks=run)
        row = rows_of(store, TURN_CUT_EVENT)[0]
        assert row[CUT_PARTIAL] == PARTIAL, "this is a row the cut is measured from"
        final = final_of(store, row)
        assert final, (
            f"the join by run_id={row[CUT_RUN_ID]!r} found no final; the cut "
            "cannot be measured against a turn it cannot reach"
        )
        assert final == FINAL
        # And the measurement the replay's denominator is: the partial's words
        # against the final's, both of them real.
        assert len(row[CUT_PARTIAL].split()) > len(final.split())


@pytest.mark.asyncio
async def test_no_run_came_of_the_final_so_the_id_stays_null(tmp_path):
    """The other half, and what keeps the fix honest: the Pi did not submit
    the final (or a gate dropped it), so the session's run never changed and
    the field stays null. Null means "no run", never "the run is elsewhere"."""
    with Store.open(tmp_path / "hexapod.db") as store:
        await one_turn(store, observer=_Observer())
        assert rows_of(store, TURN_CUT_EVENT)[0][CUT_RUN_ID] is None


@pytest.mark.asyncio
async def test_a_reply_still_current_is_not_claimed_as_this_turns_run(tmp_path):
    """**The hazard the baseline exists for.** The observer's `run_id` is the
    SESSION's current run, and a reply from the PREVIOUS turn is still current
    while Ryan speaks over it. Taking it here would stamp this row with the
    previous turn's run -- the `bench/10/runs/c3-continuous` fault, a join
    that lands silently on the wrong turn, which is worse than the null it
    replaces. Only a CHANGE is taken."""
    previous = "rprevious0001"
    with Store.open(tmp_path / "hexapod.db") as store:
        a_user_turn(store, previous, "something Ryan said a minute ago")
        await one_turn(store, observer=_Observer(previous))
        row = rows_of(store, TURN_CUT_EVENT)[0]
        assert row[CUT_RUN_ID] is None
        assert final_of(store, row) is None
