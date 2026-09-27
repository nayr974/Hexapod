"""Which call emitted the clause the speaker got, and the floor on the flush.

Task 31, and it starts from a run that was read wrong. Task 29 left three
layers of the opening clause on the record --

    raw model text        `first_clause_chars`         engine   114 / 68 / 82
    after `parse_tags`    `first_clause_spoken_chars`  engine    94 / 48 / 63
    what the SPEAKER got  `tts_trace` clause 0         speaker   39 / 67 / 15

-- and run 3, `rc6c907da4b13`, is the row that does not fit: a 37-character
floor was live, the engine's spoken head was 63, and the speaker's clause 0
was 15. The suspicion was `VoiceSession._flush_cutter`, which breaks the task
10 deadlock (`bench/10/runs/d-paced/BLOCK.md`) by emitting what the cutter
holds and therefore goes around the floor by construction.

**It was not the flush.** `test_run_3_clause_zero_was_the_forced_ceiling`
reproduces all eleven of that run's clause lengths from the reply the store
holds, and clause 0 came out of `_cut`'s FORCED ceiling: no boundary cleared
the 37-character floor inside 70 characters, so `_forced` fell back to the
last `,;:` in the window -- which was the colon inside an `[EMOTION:focused]`
tag that had arrived split across deltas and was never stripped. The flush did
fire on that run, and it emitted clause 2 (49 characters), where no floor
applies.

So this file does two things. It pins the emitter's NAME onto every clause and
into the `tts_trace` row, so the question is a column and never an inference
again; and it holds the mid-stream flush to the floor, which was the right
change to make whether or not it was this run's defect.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from brain.context.emotion_tags import parse_tags
from brain.gateway_voice import StubSttEngine, StubTtsEngine, VoiceConfig
from brain.gateway_voice.driven import RunObserver
from brain.gateway_voice.session import VoiceSession
from brain.gateway_voice.tts import (
    CLAUSE_TEXT_MAX_CHARS,
    EMIT_BOUNDARY,
    EMIT_CLIENT,
    EMIT_END_OF_STREAM,
    EMIT_FLUSH,
    EMIT_FORCED,
    EMIT_REASONS,
    TTS_TRACE_EVENT,
    ClauseCutter,
    emit_reason_of,
    open_tag_at,
    shape_text,
)
from brain.turn.pacing import PacingConfig, SpeechProgress

asyncio_test = pytest.mark.asyncio

#: `PacingConfig(first_clause_min_s=2.0).first_clause_min_chars`, results 29's
#: affine fit inverted at its p5 lower bound. Asserted below rather than
#: trusted: this whole file is "at floor 37".
FLOOR = 37


def hold(**kwargs) -> PacingConfig:
    return PacingConfig(mode="first_clause_hold", **kwargs)


# --------------------------------------------------------------------------
# run `rc6c907da4b13`, from the store
# --------------------------------------------------------------------------

#: The reply `turns.text` holds for run `rc6c907da4b13`
#: (`~/.local/share/hexapod/hexapod.db`, session `bench19-speak`,
#: 2026-09-11T18:53Z, the third clean run of `bench/30/gx10-1/t29B-affine`).
#: Copied, not read from the store: a test may not depend on a live database,
#: and the eleven clause lengths below are what makes the copy checkable.
RUN3_REPLY = (
    "Ryan. [EMOTION:focused] Eighteen. Rather than describe the hole a "
    "nineteenth way, I went and got one thing. Ryan. [EMOTION:focused] "
    "Eighteen, and I have something with a timestamp on it. The Park "
    "Service's own schedule: the Morning Observance at the Wall of Names ran "
    "8:30–10:30 Eastern and has finished; the Afternoon Ceremony in "
    "Memorial Plaza is the one ahead of us today, both on the NPS livestream. "
    "[EMOTION:thinking] That's what I've been working on — trading "
    "description for sources, because for seventeen answers everything I told "
    "you came out of a room I can't see. [EMOTION:angry] And the rest is "
    "flatly unchanged: camera dark twelve hours, thinking and speech models "
    "still unreachable, same four names gone. So I can bring you the world, "
    "or I can report on being broken, and only one of those is news."
)

#: Where request 1 stopped. The `decode_pacing` row says
#: `first_clause_chars: 82` / `first_clause_spoken_chars: 63`, and 82 is the
#: head `cut_at_first_clause` returned -- through "way, ". The abort fires on
#: the delta that COMPLETES the boundary, so the two characters after it ("I")
#: were emitted with it and were in the session's cutter when request 1 ended.
RUN3_REQUEST1_END = 84

#: `tts_trace` row 23737, `[c["chars"] for c in row["clauses"]]`. Eleven
#: clauses, and the `chars` are post-`shape_text` because that is where
#: `clause_start` is called.
RUN3_CLAUSE_CHARS = [15, 18, 49, 23, 5, 72, 188, 27, 169, 143, 93]


def deltas(text: str, size: int = 4) -> list[str]:
    """`text` as a stream of small deltas.

    Four characters is about one Qwen3 token of English prose, and the size is
    not load-bearing for run 3: the reproduction below is identical at 3, 4, 5,
    6, 8 and 12. What IS load-bearing is that `[EMOTION:focused]` is split
    across deltas, because `_on_delta` runs `parse_tags` per delta and a split
    tag is not stripped -- the limitation `VoiceSession._on_delta` documents,
    and half of what run 3 is made of.
    """
    return [text[i : i + size] for i in range(0, len(text), size)]


def feed_as_deltas(cutter: ClauseCutter, text: str, *, at_head: bool = True, carry: str = ""):
    """`_on_delta`'s half of the path: the tag carry, `parse_tags`, the cut.

    **Task 32 changed what this models and that is the point.** It used to be
    `parse_tags` per delta and nothing else, which is why it reproduced run 3
    to the character: a split `[EMOTION:focused]` was matched by neither half
    and stayed in the text. `VoiceSession._on_delta` now carries the text after
    an unmatched `[` into the next delta (`open_tag_at`, the same function the
    session calls), so the tag reaches the strip whole. This mirrors that, and
    `feed_pre_fix` below keeps the old model so the diagnosis stays testable.

    Returns `(clauses, at_head, carry)` because the carry outlives the call --
    a reply split into two requests hands it to the second one, exactly as the
    session does.
    """
    out = []
    for raw_delta in deltas(text):
        #: `delta` is what this tick EMITS; `raw_delta` is what arrived. The
        #: carry is the reason they are different values and not one name.
        delta, carry = carry + raw_delta, ""
        start = open_tag_at(delta)
        if start is not None:
            carry, delta = delta[start:], delta[:start]
        speech, _tags = parse_tags(delta, head=at_head)
        if delta.strip():
            at_head = False
        out += cutter.feed(speech)
    return out, at_head, carry


def feed_pre_fix(cutter: ClauseCutter, text: str, *, at_head: bool = True):
    """`_on_delta` as it was BEFORE task 32: no carry, so a split tag survives.

    Kept because the diagnosis has to stay falsifiable. It is what put
    `[EMOTION:focused]` into the cutter as literal text on run 3, and the tests
    that use it are the ones that show each new guard working on that text.
    """
    out = []
    for delta in deltas(text):
        speech, _tags = parse_tags(delta, head=at_head)
        if delta.strip():
            at_head = False
        out += cutter.feed(speech)
    return out


def test_the_floor_under_test_is_the_one_that_was_live() -> None:
    assert hold(first_clause_min_s=2.0).first_clause_min_chars == FLOOR


#: **What the SAME eleven clauses become once task 32 is in.** The reply is
#: unchanged, the deltas are unchanged, the floor is unchanged; the only
#: difference is that `[EMOTION:focused]` now reaches `parse_tags` whole, so no
#: clause carries a tag and no cut falls inside one.
#:
#: Clause 0 is **63 characters** -- which is the number the engine's own
#: `decode_pacing` row recorded as `first_clause_spoken_chars` for this run.
#: The two cutters now agree on this run's opening, and that agreement is the
#: whole of the fix: the speaker's 15 and the engine's 63 were the same clause.
#:
#: Ten, not eleven, because the clause that used to be cut in half no longer is.
RUN3_CLAUSE_CHARS_FIXED = [63, 1, 23, 5, 54, 188, 27, 150, 127, 93]


def test_run_3_clause_zero_was_the_forced_ceiling() -> None:
    """**The answer to "which call emitted it", reproduced to the character.**

    THE DIAGNOSIS, unchanged and still falsifiable. `feed_pre_fix` is
    `_on_delta` as it was -- `parse_tags` per delta, no carry -- and the cutter
    is built with the hold-back defeated (`open_tag_max_chars=0`), so this is
    run 3's text in run 3's cutter:

    * `_first_boundary` skipped "Ryan." (5 spoken characters) and "Eighteen."
      (15) because both are under the 37-character floor -- which is the floor
      working -- and found no clause mark, because the only `:` inside the
      first 70 characters is the one in `[EMOTION:focused]` and it is not
      followed by a space.
    * So the buffer reached `first_max_chars` = 70 with no boundary and `_cut`
      forced one. Clause 0's emitter is `forced`, NOT `flush` -- the reading
      task 31 was written to settle, and it still holds.

    **What has changed is where the forced cut falls, and that is task 32 item
    2.** `_forced`'s mark fallback used to take the LAST `,;:` in the window --
    the colon inside the unstripped tag, at index 14 -- and hand the TTS the
    string `"Ryan. [EMOTION:"`, which the robot said out loud. It now ignores
    marks inside brackets, so with both of the other two guards switched off it
    still refuses that colon and falls back to the last space outside the tag.
    Fifteen characters becomes sixty-five.

    The `15` on `tts_trace` row 23737 is consistent with `"Ryan. [EMOTION:"`
    and equally consistent with `"Ryan. Eighteen."`; the row records `chars`
    and no text, so it cannot tell them apart, and neither can this test. That
    gap is closed going forward -- `ClauseMark.text` is on the row from now on
    -- but every clause length in this file remains a REPLAY, not a record.
    """
    cutter = ClauseCutter(first_min_chars=FLOOR, open_tag_max_chars=0)
    out = feed_pre_fix(cutter, RUN3_REPLY[:RUN3_REQUEST1_END])
    for clause in out:
        print(f"  {emit_reason_of(clause):13} {len(shape_text(clause)):4} {shape_text(clause)!r}")
    assert emit_reason_of(out[0]) == EMIT_FORCED, "the ceiling, not the flush"
    assert shape_text(out[0]) == (
        "Ryan. [EMOTION:focused] Eighteen. Rather than describe the hole a"
    ), "item 2 alone: the mark scan refuses the colon inside the tag"
    assert "[EMOTION:" not in shape_text(out[0])[-9:], "and never ends inside one"


def test_run_3_is_cut_clean_once_the_tag_is_re_joined() -> None:
    """**The fix, on the same reply, through the same deltas.** Task 32.

    `feed_as_deltas` is now `_on_delta` as it is: the text after an unmatched
    `[` is carried into the next delta, so `parse_tags` sees the tag whole and
    strips it. Run 3's ten clauses come out with no bracket in any of them --
    and clause 0 is 63 characters, the exact `first_clause_spoken_chars` the
    engine's `decode_pacing` row recorded for this run.

    Clauses 6, 9 and 10 of the recorded run each BEGAN with a literal
    `[EMOTION:...]`; here their descendants open with words.
    """
    cutter = ClauseCutter(first_min_chars=FLOOR)
    out, at_head, carry = feed_as_deltas(cutter, RUN3_REPLY[:RUN3_REQUEST1_END])
    out += cutter.flush(EMIT_FLUSH)  # the hold's `request_flush`, mid-stream
    rest, _at_head, carry = feed_as_deltas(
        cutter, RUN3_REPLY[RUN3_REQUEST1_END:], at_head=at_head, carry=carry
    )
    out += rest
    out += cutter.flush(EMIT_END_OF_STREAM)

    for clause in out:
        print(f"  {emit_reason_of(clause):13} {len(shape_text(clause)):4} {shape_text(clause)!r}")
    assert carry == "", "every tag in this reply closed"
    assert [len(shape_text(c)) for c in out] == RUN3_CLAUSE_CHARS_FIXED
    assert shape_text(out[0]) == (
        "Ryan. Eighteen. Rather than describe the hole a nineteenth way,"
    )
    assert len(shape_text(out[0])) == 63, "the engine's own first_clause_spoken_chars"
    assert emit_reason_of(out[0]) == EMIT_BOUNDARY, "a boundary, not the ceiling"
    # THE THING RYAN COULD HEAR. Not one clause carries a bracket.
    assert not any("[" in str(c) or "]" in str(c) for c in out), [str(c) for c in out]


def test_the_floor_did_its_own_job_on_run_3s_head() -> None:
    """The other half of the finding, stated separately so it is not lost.

    The floor was not bypassed at the boundary scan: it skipped both of the
    sentence ends that the 15-character clause 0 was blamed on. What reached
    the speaker was short for a different reason -- `_forced`'s comma fallback
    matching punctuation inside an `[EMOTION:...]` tag that `parse_tags` never
    saw whole, which is what task 32 fixes three ways over.
    """
    head = RUN3_REPLY[:RUN3_REQUEST1_END]
    spoken, _ = parse_tags(head, head=True)
    # Whole, the head is 63 spoken characters and cuts where the engine cut.
    cutter = ClauseCutter(first_min_chars=FLOOR)
    whole = cutter.feed(spoken)
    assert len(whole[0]) == 63, whole
    assert emit_reason_of(whole[0]) == EMIT_BOUNDARY
    # Split across deltas with no carry, the tag survives and the scan finds no
    # boundary at all before the ceiling.
    assert ClauseCutter(first_min_chars=FLOOR)._first_boundary(head[:70]) is None


# --------------------------------------------------------------------------
# the four emitters, at floor 37
# --------------------------------------------------------------------------


def test_the_vocabulary_is_closed_and_the_cutter_only_uses_it() -> None:
    """Task 32 adds `head_end` and nothing else; the other five are unmoved."""
    assert EMIT_REASONS == (
        "boundary",
        "forced",
        "flush",
        "end_of_stream",
        "head_end",
        "client",
    )


def test_boundary_forced_flush_and_end_of_stream_at_floor_37() -> None:
    """One cutter-level case per emitter, at the floor that was live."""
    # boundary: a mark that clears the floor.
    boundary = ClauseCutter(first_min_chars=FLOOR).feed(
        "Ryan. I had another look at the garden shed today, and here is the rest. "
    )
    assert emit_reason_of(boundary[0]) == EMIT_BOUNDARY
    assert len(boundary[0]) >= FLOOR

    # forced: no boundary clears the floor inside `first_max_chars`.
    run_on = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima"
    forced = ClauseCutter(first_min_chars=500).feed("Ryan. " + run_on)
    assert emit_reason_of(forced[0]) == EMIT_FORCED
    assert 0 < len(forced[0]) <= ClauseCutter().first_max_chars

    # flush: the deadlock escape, named by its caller.
    cutter = ClauseCutter(first_min_chars=FLOOR)
    assert cutter.feed("Ryan. Eighteen is the count, and that is where it stands") == []
    held = cutter.flush(EMIT_FLUSH)
    assert emit_reason_of(held[0]) == EMIT_FLUSH

    # end_of_stream: the run's terminal, and the default, because that is the
    # call `flush()` has always been.
    ended = ClauseCutter(first_min_chars=FLOOR)
    assert ended.feed("Yes.") == [], "the floor withholds the cut"
    assert [emit_reason_of(c) for c in ended.flush()] == [EMIT_END_OF_STREAM]
    assert ended.flush.__defaults__ == (EMIT_END_OF_STREAM,)


def test_a_clause_is_still_a_string_everywhere_it_was_one() -> None:
    """`Clause` is a `str` subclass so the reason costs no caller anything."""
    clauses = ClauseCutter().feed("Sure, I can do that. Anything else? ")
    assert clauses == ["Sure, I can do that.", "Anything else?"]
    assert isinstance(clauses[0], str)
    assert "".join(ClauseCutter().feed("Yes. No. ")) == "Yes.No."
    assert emit_reason_of("a plain string") == EMIT_CLIENT


# --------------------------------------------------------------------------
# the mid-stream flush holds to the floor
# --------------------------------------------------------------------------


def test_a_mid_stream_flush_below_the_floor_is_refused() -> None:
    cutter = ClauseCutter(first_min_chars=FLOOR)
    cutter.feed("Ryan. Eighteen.")
    assert cutter.may_flush_mid_stream() is False, "15 spoken characters, floor 37"
    cutter.feed(" Rather than describe the hole a nineteenth way")
    assert cutter.may_flush_mid_stream() is True, "now it is over the floor"


def test_the_ceiling_is_the_flushs_way_out_and_so_is_a_later_clause() -> None:
    """Neither exit may be more patient than `_cut` itself."""
    # One word, no mark, no space: `_forced` finds nothing, so the ceiling
    # arrives without a cut -- and the flush is allowed again there.
    cutter = ClauseCutter(first_min_chars=500)
    cutter.feed("x" * (ClauseCutter().first_max_chars - 1))
    assert cutter.may_flush_mid_stream() is False
    cutter.feed("x")
    assert cutter.may_flush_mid_stream() is True, "the ceiling has arrived"

    # And the floor is clause 0's alone.
    later = ClauseCutter(first_min_chars=FLOOR)
    later.feed("Ryan, that is a long enough opening to clear the floor. and then ")
    assert later.cuts == 1
    assert later.may_flush_mid_stream() is True


def test_with_no_floor_the_flush_is_never_held() -> None:
    """The unset default, which is every deployment that has set no knob."""
    for text in ("", "Ryan.", "Ryan. Eighteen.", "no mark at all in this one"):
        cutter = ClauseCutter()
        cutter.feed(text)
        assert cutter.may_flush_mid_stream() is True, text


# --------------------------------------------------------------------------
# the same four, through the real socket, into the row
# --------------------------------------------------------------------------


def driven_session(pacing, *, env=None, trace=False, ledger=None):
    """A driven `VoiceSession` on a run engine paced by `pacing`.

    The deployed shape (contract 2.3 / v1.1): the Pi opens one socket per
    reply and sends `{"type": "tts", "driven": true}`, so `attach_driven`
    builds the cutter under test.
    """

    async def send_json(_payload):
        pass

    async def send_bytes(_payload):
        pass

    observer = RunObserver(hub=None, session_id="reachy")
    observer.progress = SpeechProgress()
    session = VoiceSession(
        send_json=send_json,
        send_bytes=send_bytes,
        config=VoiceConfig.from_env(dict(env or {})),
        stt_engine=StubSttEngine(),
        tts_engine=StubTtsEngine(ms_per_char=0.05),
        engine=SimpleNamespace(pacing=pacing),
        observers=None,
        drive=False,
        trace=trace,
        ledger=ledger,
    )
    session._observer = observer
    return session, observer


async def drain(session) -> None:
    # Always yield once: `_flush_cutter` spawns its synthesis and returns, so
    # a drain that checks before it yields would miss the task it is waiting
    # for -- and then the run's terminal would flush the same buffer instead.
    await asyncio.sleep(0)
    for _ in range(10_000):
        if not session._speech_pending():
            return
        await asyncio.sleep(0.001)


async def emitted(
    session, observer, chunks, *, flush_after=None, head_end_after=None,
    run_id="rc6c907da4b13",
):
    """Attach, stream `chunks` as deltas, terminate, and report what was cut.

    `flush_after` is the index after which the engine's deadlock escape is
    called, as the hold's poll does -- returned alongside, because whether the
    speaker agreed to flush is the assertion in two tests below.

    `head_end_after` is the same for task 32's other hook: the index after
    which the engine reports that request 1 has ended and the hold is armed
    (`SpeechProgress.note_head_end`, which the engine calls once, where it arms
    the hold).
    """
    seen: list[tuple[str, str]] = []
    speak_clause = session._speak_clause

    async def record(clause):
        seen.append((str(clause), emit_reason_of(clause)))
        await speak_clause(clause)

    session._speak_clause = record
    flushed: list[bool] = []
    await observer.on_frame({"type": "user_message_ack", "run_id": run_id})
    await session.attach_driven()
    for index, chunk in enumerate(chunks):
        await observer.on_frame(
            {"type": "assistant_delta", "run_id": run_id, "text": chunk}
        )
        if flush_after == index:
            flushed.append(session._flush_cutter())
            await drain(session)
        if head_end_after == index:
            session._progress_if_speaker().note_head_end()
            await drain(session)
    await observer.on_frame({"type": "run_state", "run_id": run_id, "state": "final"})
    await drain(session)
    return seen, flushed


@asyncio_test
async def test_the_socket_stamps_each_of_the_three_emitters_at_floor_37() -> None:
    """boundary, forced and flush, on the real session, at the live floor."""
    pacing = hold(first_clause_min_s=2.0)

    # boundary
    session, observer = driven_session(pacing)
    seen, _ = await emitted(
        session, observer, ["Ryan. I had another look at the garden shed today, ", "and more. "]
    )
    print("boundary:", seen)
    assert seen[0] == ("Ryan. I had another look at the garden shed today,", EMIT_BOUNDARY)

    # forced -- no boundary clears the floor inside the ceiling, and no tag is
    # involved. Run 3's own shape used to be the example here; task 32 is why
    # it no longer is (see `test_run_3_through_the_socket_speaks_no_tag`).
    session, observer = driven_session(hold(first_clause_min_s=20.0))
    seen, _ = await emitted(
        session,
        observer,
        deltas(
            "Ryan. alpha bravo charlie delta echo foxtrot golf hotel india "
            "juliet kilo lima mike november"
        ),
    )
    print("forced:", seen[:2])
    assert seen[0][1] == EMIT_FORCED
    assert 0 < len(seen[0][0]) <= ClauseCutter().first_max_chars

    # flush -- held text released mid-stream, above the floor.
    session, observer = driven_session(pacing)
    seen, flushed = await emitted(
        session,
        observer,
        ["Ryan. Eighteen, and there is no mark at the end"],
        flush_after=0,
    )
    print("flush:", seen, flushed)
    assert flushed == [True]
    assert seen[0][1] == EMIT_FLUSH


@asyncio_test
async def test_the_socket_refuses_a_mid_stream_flush_below_the_floor() -> None:
    """**The fix.** The engine asks; the speaker says "nothing to release yet".

    `False` is the answer the engine already knows how to read (`the wait
    continues`), and more text is what lifts it -- which is what the second
    half asserts: the same reply, one more delta, and the flush goes through.
    """
    pacing = hold(first_clause_min_s=2.0)
    session, observer = driven_session(pacing)
    seen, flushed = await emitted(session, observer, ["Ryan. Eighteen."], flush_after=0)
    print("held:", seen, flushed)
    assert flushed == [False], "15 spoken characters is under the floor"
    # Nothing was swallowed: the terminal flush still speaks the whole reply.
    assert [text for text, _ in seen] == ["Ryan. Eighteen."]
    assert [reason for _, reason in seen] == [EMIT_END_OF_STREAM]

    session, observer = driven_session(pacing)
    seen, flushed = await emitted(
        session,
        observer,
        ["Ryan. Eighteen.", " Rather than describe the hole a nineteenth way"],
        flush_after=1,
    )
    print("released:", seen, flushed)
    assert flushed == [True]
    assert seen[0][1] == EMIT_FLUSH


@asyncio_test
async def test_end_of_stream_still_speaks_a_reply_shorter_than_the_floor() -> None:
    """fd29951's rule, unchanged: a short WHOLE reply is never swallowed."""
    session, observer = driven_session(hold(first_clause_min_s=2.0))
    seen, _ = await emitted(session, observer, ["Yes."])
    assert seen == [("Yes.", EMIT_END_OF_STREAM)]


@asyncio_test
async def test_the_unset_floor_flushes_exactly_as_it_did_before() -> None:
    """Byte-identical at the default, proved from what the socket speaks.

    Every knob unset: the flush is never refused, and the clauses are the ones
    a bare `ClauseCutter` cuts.
    """
    corpus = [
        "Ryan.",
        "Ryan. Eighteen.",
        "Yes.",
        "Sure, I can do that. Anything else? ",
        "no boundary at all in this one",
    ]
    for text in corpus:
        session, observer = driven_session(hold())
        assert session._cutter.first_min_chars == 0
        seen, flushed = await emitted(session, observer, [text], flush_after=0)
        # The expected side is a bare cutter taking the socket's own two calls
        # in the socket's own order -- the mid-stream flush, then the stream's
        # end. Neither mentions the floor, which is what this test is about.
        #
        # 2026-09-11: the two calls were one before the cut-point rule, because
        # a mid-stream flush emitted the whole buffer. It now emits up to the
        # last complete word and the terminal takes the rest, so `'...in this
        # one'` flushes as `'...in this'` + `'one'`: mid-stream, a buffer
        # ending in a letter may be a word the model is still writing, and
        # `'Camera'` + `"'s been dark"` is what assuming otherwise cost.
        bare = ClauseCutter()
        head = bare.feed(text)
        print(f"  {text!r:40} {[t for t, _ in seen]}")
        assert flushed == [bool(bare.buffer.strip())], text
        expected = head + bare.flush(EMIT_FLUSH) + bare.flush(EMIT_END_OF_STREAM)
        assert [t for t, _ in seen] == [str(c) for c in expected], text


@asyncio_test
async def test_the_trace_row_carries_the_emitter_for_clause_zero() -> None:
    """The point of all of it: `emit_reason` is a column on every clause."""
    rows: list[dict] = []
    session, observer = driven_session(
        hold(first_clause_min_s=2.0), trace=True, ledger=rows.append
    )
    await emitted(session, observer, deltas(RUN3_REPLY[:RUN3_REQUEST1_END]))
    await session.aclose()
    trace = [row for row in rows if row.get("event") == TTS_TRACE_EVENT]
    assert trace, rows
    clauses = trace[0]["clauses"]
    for clause in clauses:
        print(clause["index"], clause["chars"], clause["emit_reason"], repr(clause["text"]))
    assert clauses[0]["emit_reason"] == EMIT_BOUNDARY
    assert clauses[0]["chars"] == 63, "task 32: the engine's own spoken head"
    assert all(c["emit_reason"] in EMIT_REASONS for c in clauses)
    # **Task 32: the row carries the TEXT too.** Without it a recorded `15` is
    # ambiguous between "Ryan. Eighteen." and "Ryan. [EMOTION:" -- the two
    # readings this whole file exists to tell apart -- and no stored row on this
    # box has ever had the field.
    assert clauses[0]["text"] == (
        "Ryan. Eighteen. Rather than describe the hole a nineteenth way,"
    )
    assert clauses[0]["text_truncated"] is False
    assert all(len(c["text"]) <= CLAUSE_TEXT_MAX_CHARS for c in clauses)


@asyncio_test
async def test_the_trace_row_bounds_a_long_clause_but_not_its_count() -> None:
    """`chars` is the full length; `text` is bounded and says when it was cut."""
    rows: list[dict] = []
    session, observer = driven_session(hold(), trace=True, ledger=rows.append)
    long_clause = "word " * 40 + "and that is the end of it."
    await emitted(session, observer, [long_clause])
    await session.aclose()
    clauses = [row for row in rows if row.get("event") == TTS_TRACE_EVENT][0]["clauses"]
    biggest = max(clauses, key=lambda c: c["chars"])
    print(biggest["chars"], biggest["text_truncated"], repr(biggest["text"]))
    assert biggest["chars"] > CLAUSE_TEXT_MAX_CHARS, "a clause long enough to bound"
    assert biggest["text_truncated"] is True
    assert len(biggest["text"]) == CLAUSE_TEXT_MAX_CHARS
    assert biggest["text"] == str(biggest["text"])[:CLAUSE_TEXT_MAX_CHARS]


@asyncio_test
async def test_run_3_through_the_socket_speaks_no_tag() -> None:
    """**The end of the defect, on the real session.** Task 32.

    Run 3's request 1, delta for delta, through a driven `VoiceSession` at the
    floor that was live. Nothing the socket speaks contains a bracket, and
    clause 0 is the engine's own 63-character head rather than a 15-character
    slice ending inside `[EMOTION:`.
    """
    session, observer = driven_session(hold(first_clause_min_s=2.0))
    seen, _ = await emitted(session, observer, deltas(RUN3_REPLY[:RUN3_REQUEST1_END]))
    print("run 3 through the socket:", seen)
    # `shape_text` is what the TTS is actually asked for (`_enqueue` applies it
    # and `clause_start` counts it); the join left by a tag that ended a delta
    # is a double space, and that is where it goes.
    assert (shape_text(seen[0][0]), seen[0][1]) == (
        "Ryan. Eighteen. Rather than describe the hole a nineteenth way,",
        EMIT_BOUNDARY,
    )
    assert not any("[" in text or "]" in text for text, _ in seen)


@asyncio_test
async def test_a_tts_frame_the_pi_cut_is_stamped_client() -> None:
    """Contract 4.2's per-clause socket: this cutter decided nothing."""
    rows: list[dict] = []
    session, _observer = driven_session(PacingConfig(), trace=True, ledger=rows.append)
    await session.on_tts({"type": "tts", "text": "Ryan. ", "flush": True})
    await drain(session)
    await session.aclose()
    trace = [row for row in rows if row.get("event") == TTS_TRACE_EVENT]
    assert trace[0]["clauses"][0]["emit_reason"] == EMIT_CLIENT
