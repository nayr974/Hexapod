"""A tag split across deltas, and the three guards that stop it being spoken.

**The defect.** Clause 0 of run `rc6c907da4b13` was the literal text
`'Ryan. [EMOTION:'`, emitted with reason `forced` and handed to TTS to say out
loud. The chain, verified twice:

1. `_first_boundary` at floor 37 correctly skipped `"Ryan."` and
   `"Ryan. Eighteen."` -- 5 and 15 spoken characters, both under the floor.
2. `[EMOTION:focused]` arrived **split across deltas**, so `_on_delta`'s
   per-delta `parse_tags` never saw it whole and never stripped it: it sat in
   the cutter's buffer as literal text.
3. No boundary was available, the buffer hit `first_max_chars` (70), and `_cut`
   forced one.
4. `_forced`'s mark scan took the last `,;:` in the window -- **the colon
   inside the tag**.

Clauses 6, 9 and 10 of the same run each *begin* with a literal
`[EMOTION:...]`, for step 2 alone. Ryan can hear all of it.

**The three guards, each tested here on its own**, because a fix with one
point of failure in a path this long is a fix waiting to be routed around:

* `VoiceSession._on_delta` carries the text after an unmatched `[` into the
  next delta, so `parse_tags` sees the tag WHOLE -- step 2, at its source.
  This is the one that stops the words reaching the speaker at all.
* `ClauseCutter.cuttable` holds that same text back from EVERY cut, so no cut
  can land inside a tag -- step 3/4, whatever produced them. It is a property
  of the cutter and not of any one cut path, so a cut path added later gets it.
* `ClauseCutter._forced` ignores marks inside brackets -- step 4 exactly, and
  it holds even with the other two switched off, which is what the
  `open_tag_max_chars=0` arms below prove.

And `head_end`, which is not a guard but the latency the fix must not cost:
see `test_first_audio_does_not_wait_out_the_hold_for_the_floor`.
"""

from __future__ import annotations

import pytest
from brain.context.emotion_tags import parse_tags, strip_tags
from brain.gateway_voice.tts import (
    EMIT_BOUNDARY,
    EMIT_CLIENT,
    EMIT_END_OF_STREAM,
    EMIT_FLUSH,
    EMIT_FORCED,
    EMIT_HEAD_END,
    EMIT_REASONS,
    FIRST_CUT_MAX_CHARS,
    OPEN_TAG_MAX_CHARS,
    ClauseCutter,
    emit_reason_of,
    open_tag_at,
    shape_text,
)
from brain.store import Store
from brain.turn import ManualClock, RunEngine, SpeechProgress, Turn
from brain.turn.pacing import SpeechProgressRegistry

from .test_clause_emit_reason import (
    FLOOR,
    RUN3_REPLY,
    deltas,
    drain,
    driven_session,
    emitted,
    hold,
)
from .test_decode_pacing import PACING_POLL_S, BurstGateway

asyncio_test = pytest.mark.asyncio

TAG = "[EMOTION:focused]"


# --------------------------------------------------------------------------
# `open_tag_at`: one definition of "the last unmatched `[`"
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", None),
        ("no brackets here", None),
        ("Ryan. [EMOTION:focused] Eighteen.", None),  # matched: nothing held
        ("Ryan. [EMOTION:", 6),
        ("Ryan. [E", 6),
        ("[", 0),
        # The LAST unmatched one. An earlier `[` with a `]` after it is matched.
        ("[a] and then [EMOT", 13),
        # A DELIBERATE SIMPLIFICATION, pinned so it is a decision and not a
        # surprise: "the last `[`, if no `]` follows it". A nested pair closes
        # the outer bracket too. No tag nests, and the cost of being wrong here
        # is one cut inside a `[a [b] and` that the mark scan still guards.
        ("say [a [b] and", None),
        # A `]` with no `[` before it is ordinary text, not a close.
        ("closing ] alone", None),
    ],
)
def test_the_last_unmatched_bracket_is_what_is_held(text, expected) -> None:
    assert open_tag_at(text) == expected


def test_the_hold_back_is_bounded_so_a_stray_bracket_cannot_hang_a_reply() -> None:
    """`OPEN_TAG_MAX_CHARS`: the third release condition, and it is a guard.

    Text held inside the cutter is *emitted* and not *spoken*, so it counts
    against the run engine's release threshold while nothing but more text can
    release it -- `bench/10/runs/d-paced/BLOCK.md` one layer in. An unmatched
    `[` the model never closes would hold the reply against a `]` that is never
    coming. Past the bound it is prose, and prose is cut normally.

    48 is chosen to be longer than anything the tag grammar can produce; the
    longest real tag is checked here so the bound cannot be tightened under it
    by accident.
    """
    assert len("[FACE_TRACKING:something]") < OPEN_TAG_MAX_CHARS
    assert open_tag_at("[" + "x" * (OPEN_TAG_MAX_CHARS - 1)) == 0, "still a candidate"
    assert open_tag_at("[" + "x" * OPEN_TAG_MAX_CHARS) is None, "prose now"

    cutter = ClauseCutter()
    cutter.feed("She wrote [ and then kept going for a very long time indeed without ever ")
    cutter.feed("closing it, and the reply just carried on and on and on past the ceiling.")
    assert cutter.cuts > 0, "the cut still happens; nothing is hanging on the `[`"


# --------------------------------------------------------------------------
# 1. a tag split at EVERY delta boundary
# --------------------------------------------------------------------------

#: The reply the split is exercised on. The tail is long enough to clear the
#: 37-character floor, so the cut that follows is an ordinary boundary and the
#: test is about the tag and not about the floor.
SPLIT_REPLY = "Ryan. " + TAG + " Eighteen, and I have something with a timestamp on it. Yes."

#: What the speaker must be handed, at every split position: the reply with the
#: tag gone. `strip_tags` is the answer key, not a second implementation.
SPLIT_SPOKEN = strip_tags(SPLIT_REPLY, head=True).strip()


def session_path(text_deltas, *, first_min_chars: int = FLOOR):
    """`VoiceSession._on_delta` + `_on_terminal`, as functions.

    The carry, `parse_tags`, the cutter, the terminal flush -- the same four
    steps in the same order, so a split tag here is a split tag there.
    """
    cutter = ClauseCutter(first_min_chars=first_min_chars)
    carry, at_head, out, tags = "", True, [], []
    for raw_delta in text_deltas:
        #: `delta` is what this tick EMITS; `raw_delta` is what arrived. The
        #: carry is the reason they are different values and not one name.
        delta, carry = carry + raw_delta, ""
        start = open_tag_at(delta)
        if start is not None:
            carry, delta = delta[start:], delta[:start]
        speech, found = parse_tags(delta, head=at_head)
        tags += found
        if delta.strip():
            at_head = False
        out += cutter.feed(speech)
    if carry:  # `_flush_tag_carry`: the run ended with an unmatched `[`
        speech, found = parse_tags(carry, head=at_head)
        tags += found
        out += cutter.feed(speech)
    out += cutter.flush(EMIT_END_OF_STREAM)
    return out, tags


@pytest.mark.parametrize("split", list(range(1, len(TAG))))
def test_a_tag_split_at_every_delta_boundary_is_still_stripped(split) -> None:
    """**Every** way `[EMOTION:focused]` can straddle two deltas. Sixteen of
    them, not the one that happened to be in the store's reply.

    At each split position the tag is cut in two and the halves arrive in
    different deltas -- `"...[EMOT"` then `"ION:focused] ..."` -- which is the
    shape `parse_tags` matched neither half of. The carry re-joins them, so:
    no bracket reaches the speaker, the spoken text is the reply without the
    tag, and the `[EMOTION:focused]` is PARSED rather than merely deleted --
    it arms the emotion the model asked for, which the split tag never did.
    """
    head = "Ryan. " + TAG[:split]
    tail = TAG[split:] + " Eighteen, and I have something with a timestamp on it. Yes."
    clauses, tags = session_path([head, tail])

    spoken = shape_text(" ".join(str(c) for c in clauses))
    print(f"split at {split:2}: {[str(c) for c in clauses]}")
    assert not any("[" in str(c) or "]" in str(c) for c in clauses), "a tag reached TTS"
    assert spoken == SPLIT_SPOKEN
    assert [(t.label, t.param) for t in tags] == [("EMOTION", "focused")], (
        "the tag is parsed, not just deleted: a split one used to arm nothing"
    )


@pytest.mark.parametrize("size", [1, 2, 3, 4, 5, 6, 8, 12, 40])
def test_no_delta_size_can_put_a_bracket_through_the_cutter(size) -> None:
    """The same reply chopped nine different ways, including one character at
    a time -- which splits the tag in every place at once."""
    clauses, tags = session_path(deltas(SPLIT_REPLY, size))
    assert not any("[" in str(c) or "]" in str(c) for c in clauses), size
    assert shape_text(" ".join(str(c) for c in clauses)) == SPLIT_SPOKEN
    assert [(t.label, t.param) for t in tags] == [("EMOTION", "focused")]


@asyncio_test
@pytest.mark.parametrize("split", [1, 8, 9, 15, 16])
async def test_the_real_socket_speaks_no_half_tag_at_any_split(split) -> None:
    """The same thing through the deployed shape: a driven `VoiceSession`.

    Five split positions rather than sixteen because this one runs the whole
    socket; the cutter-level parametrisation above covers every position.
    Position 9 is the one that produced run 3's clause 0 -- the colon lands at
    the end of the first delta.
    """
    session, observer = driven_session(hold(first_clause_min_s=2.0))
    head = "Ryan. " + TAG[:split]
    tail = TAG[split:] + " Eighteen, and I have something with a timestamp on it. Yes."
    seen, _ = await emitted(session, observer, [head, tail])
    print(f"split {split}: {seen}")
    assert not any("[" in text or "]" in text for text, _ in seen)
    assert shape_text(" ".join(text for text, _ in seen)) == SPLIT_SPOKEN
    # And the tag did its job: the span it armed is what the TTS is instructed
    # with, which a split tag never managed.
    assert session._span is not None


# --------------------------------------------------------------------------
# 2. a literal `[` that never closes is PROSE, and is spoken
# --------------------------------------------------------------------------


def test_an_unclosed_bracket_in_prose_is_emitted_as_text_at_end_of_stream() -> None:
    """The hold-back's second release condition. **A literal `[` must never be
    swallowed.**

    A reply may simply contain a `[` -- a stage direction, a citation, a
    line of code read aloud. It is held back only while it could still become a
    tag; when the stream ends it was not one, so it is said as written.
    """
    cutter = ClauseCutter()
    assert cutter.feed("The label said [") == [], "held: it could still be a tag"
    assert cutter.cuttable == "The label said ", "and the rest of it is cuttable"
    assert cutter.buffer.endswith("["), "but nothing has been dropped"
    ended = cutter.flush()  # `_on_terminal`
    assert [str(c) for c in ended] == ["The label said ["]
    assert emit_reason_of(ended[0]) == EMIT_END_OF_STREAM


@asyncio_test
async def test_the_socket_speaks_an_unclosed_bracket_that_was_never_a_tag() -> None:
    """The same through the session, where the carry holds it instead.

    Both halves of the hold-back end at the same place -- `_on_terminal` drains
    the tag carry and then flushes the cutter -- so the reply arrives whole and
    in order.
    """
    session, observer = driven_session(hold())
    seen, _ = await emitted(
        session, observer, ["He opened the note and it said [", "no closing bracket at all"]
    )
    print(seen)
    assert "".join(text for text, _ in seen) == (
        "He opened the note and it said [no closing bracket at all"
    )


@asyncio_test
async def test_a_free_form_cue_is_held_whole_and_dropped_since_brief_400() -> None:
    """`[whisper]` is NOT a tag, and since brief 400 it is not spoken either
    (it used to be a voice cue `AGENTS.md` passed through). Split across the
    four-character deltas, it is still held whole by the carry and then
    removed whole -- no half of it reaches the engine."""
    session, observer = driven_session(hold())
    seen, _ = await emitted(session, observer, deltas("Come closer. [whisper] I have news."))
    print(seen)
    spoken = " ".join(text for text, _ in seen)
    assert "whisper" not in spoken and "[" not in spoken
    assert spoken == "Come closer. I have news."


# --------------------------------------------------------------------------
# 3. `_forced` ignores marks inside brackets, on its own
# --------------------------------------------------------------------------


def test_the_forced_mark_scan_refuses_punctuation_inside_a_tag() -> None:
    """**Item 2, with the other two guards switched off.** Belt and braces.

    `open_tag_max_chars=0` defeats the hold-back and the text is fed with no
    carry, so this is exactly the buffer run 3's cutter had. The forced cut
    used to return index 14 -- the colon in `[EMOTION:` -- and hand the TTS
    fifteen characters ending mid-tag. It now falls back to the last space
    OUTSIDE the tag.
    """
    buffer = "Ryan. [EMOTION:focused] Eighteen. Rather than describe the hole a nineteenth"
    index = ClauseCutter._forced(buffer, FIRST_CUT_MAX_CHARS)
    assert index is not None
    cut = buffer[: index + 1]
    print(repr(cut))
    assert cut == "Ryan. [EMOTION:focused] Eighteen. Rather than describe the hole a "
    assert not cut.rstrip().endswith(":"), "never on the colon inside the tag"

    naked = ClauseCutter(first_min_chars=FLOOR, open_tag_max_chars=0)
    out = naked.feed(buffer)
    assert emit_reason_of(out[0]) == EMIT_FORCED
    assert str(out[0]) != "Ryan. [EMOTION:"


def test_the_forced_scan_still_takes_a_mark_outside_brackets() -> None:
    """The guard is on brackets, not on marks: ordinary punctuation is
    unchanged, which is what keeps every pre-existing forced cut the same."""
    run_on = "alpha bravo charlie delta echo, foxtrot golf hotel india juliet kilo lima mike"
    index = ClauseCutter._forced(run_on, FIRST_CUT_MAX_CHARS)
    assert run_on[index] == ",", "the comma is outside any bracket and still wins"
    assert ClauseCutter._bracketed("a[b]c") == [False, True, True, True, False]
    assert ClauseCutter._bracketed("a[bc") == [False, True, True, True], "open runs to the end"


def test_a_cut_never_lands_inside_an_unfinished_tag_even_at_the_ceiling() -> None:
    """The hold-back on its own: the ceiling arrives while the tag is open.

    The buffer is over `first_max_chars` and would be cut -- but the cuttable
    part is not, so nothing is emitted until the `]` lands. This is the case
    `_forced` cannot help with, because the mark it would have taken is the
    only one there is.
    """
    cutter = ClauseCutter(first_min_chars=FLOOR)
    long_head = "a" * (FIRST_CUT_MAX_CHARS - 4) + " bb "
    assert cutter.feed(long_head + "[EMOTION:foc") != [], "the prose part cuts as usual"
    before = list(cutter.buffer)
    assert cutter.feed("") == [], "and the open tag is held"
    assert cutter.cuttable == "", "every cut path sees nothing to cut"
    assert cutter.may_flush_mid_stream() is True, "there is nothing to withhold"
    assert cutter.flush(EMIT_FLUSH) == [], "so a mid-stream flush emits nothing"
    assert list(cutter.buffer) == before, "and nothing was consumed"
    # The `]` arrives: the whole tag is stripped upstream, and what is left cuts.
    assert "".join(before).startswith("[EMOTION:")


# --------------------------------------------------------------------------
# 4. `head_end`: the emitter, and the latency it exists to refuse
# --------------------------------------------------------------------------


def test_head_end_emits_what_is_held_and_names_itself() -> None:
    cutter = ClauseCutter(first_min_chars=FLOOR)
    assert cutter.feed("Ryan. Eighteen.") == [], "under the floor, so it is held"
    assert cutter.may_flush_mid_stream() is False, "and a flush would be refused"
    out = cutter.head_end()
    assert [str(c) for c in out] == ["Ryan. Eighteen."]
    assert emit_reason_of(out[0]) == EMIT_HEAD_END
    assert cutter.buffer == ""


def test_head_end_is_a_no_op_once_clause_zero_has_gone_out() -> None:
    """It rescues the OPENING and nothing else: a boundary at or above the
    floor that came earlier leaves it with nothing to do."""
    cutter = ClauseCutter(first_min_chars=FLOOR)
    first = cutter.feed("Ryan. I had another look at the garden shed today, and more")
    assert emit_reason_of(first[0]) == EMIT_BOUNDARY
    assert cutter.head_end() == [], "clause 0 is already spoken"
    assert cutter.buffer.strip() == "and more", "and the tail is still the tail"


def test_head_end_holds_an_unfinished_tag_back_like_every_other_cut() -> None:
    """The new cut path is the proof that the hold-back is not per-path."""
    cutter = ClauseCutter(first_min_chars=FLOOR)
    cutter.feed("Ryan. Eighteen. [EMOTION:foc")
    out = cutter.head_end()
    assert [str(c) for c in out] == ["Ryan. Eighteen."]
    assert cutter.buffer == "[EMOTION:foc", "the half tag stayed behind"


@asyncio_test
async def test_the_socket_emits_head_end_when_the_engine_says_request_one_ended() -> None:
    """Through the real session, on the hook the engine actually calls."""
    session, observer = driven_session(hold(first_clause_min_s=2.0))
    seen, _ = await emitted(
        session, observer, ["Ryan. Eighteen."], head_end_after=0
    )
    print(seen)
    assert seen == [("Ryan. Eighteen.", EMIT_HEAD_END)]


@asyncio_test
async def test_the_head_end_hook_reports_nothing_to_release_when_there_is_none() -> None:
    session, observer = driven_session(hold(first_clause_min_s=2.0))
    await observer.on_frame({"type": "user_message_ack", "run_id": "r1"})
    await session.attach_driven()
    progress = session._progress_if_speaker()
    assert progress.note_head_end() is False, "nothing has been emitted yet"
    await observer.on_frame(
        {"type": "assistant_delta", "run_id": "r1", "text": "Ryan. Eighteen."}
    )
    assert progress.note_head_end() is True, "a held clause 0"
    await drain(session)
    assert progress.note_head_end() is False, "and it is not emitted twice"


# --------------------------------------------------------------------------
# 5. the measurement: first audio no longer waits out `hold_max_s`
# --------------------------------------------------------------------------


class FlooredSpeaker:
    """`CutterSpeaker` with a FLOOR and both of the engine's hooks.

    The voice session's three calls in the session's own order -- `note_emitted`
    on the stripped text, the cutter, `note_spoken` when a clause's audio has
    gone -- plus the two callbacks it registers: `_flush_cutter` and, when
    `head_end` is on, `_head_end`.

    `head_end=False` is the code as it shipped in `bf44dda`, which is the only
    honest way to measure what the new hook is worth.
    """

    def __init__(self, progress, *, first_min_chars: int, head_end: bool) -> None:
        self.progress = progress
        self.cutter = ClauseCutter(first_min_chars=first_min_chars)
        self.spoken: list[str] = []
        self.reasons: list[str] = []
        self.flushes = 0
        self.head_ends = 0
        progress.set_flush(self.flush)
        if head_end:
            progress.set_head_end(self.head_end)

    def hear(self, text: str) -> None:
        speech, _tags = parse_tags(text)
        self.progress.note_emitted(speech)
        for clause in self.cutter.feed(speech):
            self._speak(clause)

    def _speak(self, clause) -> None:
        if not self.spoken:
            self.progress.note_first_audio_sent()
        self.spoken.append(str(clause))
        self.reasons.append(emit_reason_of(clause))
        self.progress.note_spoken(str(clause))

    def flush(self) -> bool:
        if not self.cutter.cuttable.strip() or not self.cutter.may_flush_mid_stream():
            return False
        self.flushes += 1
        for clause in self.cutter.flush(EMIT_FLUSH):
            self._speak(clause)
        return True

    def head_end(self) -> bool:
        out = self.cutter.head_end()
        if not out:
            return False
        self.head_ends += 1
        for clause in out:
            self._speak(clause)
        return True

    def end(self) -> None:
        for clause in self.cutter.flush():
            self._speak(clause)


def floored_engine(store, clock, gateway, *, head_end: bool, floor: int, **kwargs):
    progress = SpeechProgress(chars_per_s=15.0)
    speaker = FlooredSpeaker(progress, first_min_chars=floor, head_end=head_end)
    registry = SpeechProgressRegistry()
    registry.attach("reachy", progress)

    def broadcast(session_id: str, frame: dict) -> None:
        if frame.get("type") == "assistant_delta":
            speaker.hear(frame["text"])
        elif frame.get("type") == "run_state":
            speaker.end()

    engine = RunEngine(
        store=store,
        gateway=gateway,
        broadcast=broadcast,
        clock=clock,
        speech_progress=registry.get,
        **kwargs,
    )
    return engine, speaker


#: Request 1 as the engine ends it: an opening under the floor, and a token
#: count equal to request 1's ceiling so the engine reads it as "cut short,
#: there is more reply" and arms the hold rather than finishing the run.
HELD_OPENING = "Ryan. Eighteen."
HOLD_CAP_S = 4.0


def _pacing_row(store) -> dict:
    rows = [
        row["json"]
        for row in store.query("ledger", where={"source": "gateway"}, order="id asc")
        if row["json"].get("event") == "decode_pacing"
    ]
    return rows[-1]


async def _run_the_hold(store, clock, *, head_end: bool):
    gateway = BurstGateway([(HELD_OPENING, 40), (" And here is the rest of it.", 8)])
    engine, speaker = floored_engine(
        store, clock, gateway, head_end=head_end, floor=FLOOR,
        # `first_clause_min_s=2.0` is floor 37 on BOTH cutters -- the engine's
        # `cut_at_first_clause` and the session's -- which is what
        # `PacingConfig.first_cut_min_chars` resolves them to on the robot's own
        # path. The engine therefore finds no boundary in this opening either,
        # request 1 ends at its ceiling, and the hold arms with the whole head
        # sitting in the speaker's cutter. That is the shape under test.
        pacing=hold(first_clause_min_s=2.0, burst_tokens=40, hold_max_s=HOLD_CAP_S,
                    one_request=False),  # BRIEF 680: the hold itself
        max_tokens=80,
    )
    await engine.submit(Turn(text="hello", client_msg_id="m1"))
    await engine.drain()
    # Poll the hold out in `PACING_POLL_S` steps, well past the cap, so the arm
    # that waits is measured waiting rather than cut off by the harness.
    for _ in range(int(HOLD_CAP_S / PACING_POLL_S) + 8):
        clock.advance(PACING_POLL_S)
        await engine.drain()
    return _pacing_row(store), speaker


@asyncio_test
async def test_first_audio_does_not_wait_out_the_hold_for_the_floor(tmp_path) -> None:
    """**The latency trade, measured, and refused.** Task 32 item 3.

    Both arms are the same engine, the same reply, the same floor and the same
    manual clock. The only difference is whether the speaker registered the
    `head_end` hook.

    * **Without it** -- the code as `bf44dda` shipped it -- clause 0 is under
      the floor, so the hold's poll asks for a flush and the speaker refuses
      (correctly: mid-stream, more text would have carried it over). But under
      `first_clause_hold` there IS no more text: request 1 ended and decode is
      held on the first audio frame that clause 0 would have produced. The hold
      runs to `hold_max_s`, four seconds, and `hold_release` is `cap`.
    * **With it**, the engine says "request 1 is over" at the instant the hold
      is armed, the speaker emits what it holds as `head_end`, the audio goes,
      and the hold releases on `audio_sent` in zero seconds of clock.

    Four seconds of first audio against none, on the same reply.
    """
    with Store.open(tmp_path / "without.db") as store:
        without, speaker_without = await _run_the_hold(
            store, ManualClock(1_000.0), head_end=False
        )
    print("without head_end:", without["hold_s"], without["hold_release"], speaker_without.reasons)

    with Store.open(tmp_path / "with.db") as store:
        with_hook, speaker_with = await _run_the_hold(
            store, ManualClock(1_000.0), head_end=True
        )
    print("with head_end:   ", with_hook["hold_s"], with_hook["hold_release"], speaker_with.reasons)

    # The arm that shipped: the cap, in full.
    assert without["hold_release"] == "cap"
    assert without["hold_s"] == pytest.approx(HOLD_CAP_S)
    assert without["head_end"] is False
    assert speaker_without.head_ends == 0
    assert speaker_without.flushes == 0, "the flush was refused, under the floor"

    # The arm with the hook: no wait at all, and the emitter says why.
    assert with_hook["hold_release"] == "audio_sent"
    assert with_hook["hold_s"] == pytest.approx(0.0, abs=1e-9)
    assert with_hook["head_end"] is True
    assert speaker_with.head_ends == 1
    assert speaker_with.reasons[0] == EMIT_HEAD_END
    assert speaker_with.spoken[0] == HELD_OPENING

    # The saving, stated as the number it is.
    assert without["hold_s"] - with_hook["hold_s"] == pytest.approx(HOLD_CAP_S)
    # And nothing was lost: both arms speak the whole reply.
    assert "".join(speaker_with.spoken).replace(" ", "") == (
        "".join(speaker_without.spoken).replace(" ", "")
    )


# --------------------------------------------------------------------------
# 6. the other emitters are unchanged, and the default is inert
# --------------------------------------------------------------------------


def test_all_five_cutter_emitters_are_still_correct_at_floor_37() -> None:
    """`head_end` is added beside the four; it replaces none of them."""
    boundary = ClauseCutter(first_min_chars=FLOOR).feed(
        "Ryan. I had another look at the garden shed today, and here is the rest. "
    )
    assert emit_reason_of(boundary[0]) == EMIT_BOUNDARY

    run_on = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima"
    forced = ClauseCutter(first_min_chars=500).feed("Ryan. " + run_on)
    assert emit_reason_of(forced[0]) == EMIT_FORCED

    flushed = ClauseCutter(first_min_chars=FLOOR)
    assert flushed.feed("Ryan. Eighteen is the count, and that is where it stands") == []
    assert emit_reason_of(flushed.flush(EMIT_FLUSH)[0]) == EMIT_FLUSH

    ended = ClauseCutter(first_min_chars=FLOOR)
    assert ended.feed("Yes.") == []
    assert emit_reason_of(ended.flush()[0]) == EMIT_END_OF_STREAM

    head = ClauseCutter(first_min_chars=FLOOR)
    assert head.feed("Ryan. Eighteen.") == []
    assert emit_reason_of(head.head_end()[0]) == EMIT_HEAD_END

    assert set(EMIT_REASONS) == {
        EMIT_BOUNDARY, EMIT_FORCED, EMIT_FLUSH, EMIT_END_OF_STREAM, EMIT_HEAD_END, EMIT_CLIENT,
    }


#: Replies with no `[` anywhere in them -- which is every reply the guards are
#: not for. On these, the new machinery has to be arithmetically inert.
NO_BRACKET_CORPUS = [
    "",
    "Ryan.",
    "Ryan. Eighteen.",
    "Yes.",
    "Sure, I can do that. Anything else? ",
    "no boundary at all in this one",
    "Sure, I can absolutely take care of all of that, right now",
    "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike",
    "Pi is 3.14 exactly. Yes, that is the number, and it always was.",
    "A! B? C... and then a much longer run of words that goes past the ceiling "
    "without ever reaching a sentence mark of any kind at all, on and on",
]


@pytest.mark.parametrize("text", NO_BRACKET_CORPUS)
def test_the_hold_back_is_inert_on_text_with_no_bracket_in_it(text) -> None:
    """**Byte-identical at the unset default, proved behaviourally.**

    Every cut path now scans `cuttable` instead of `buffer` and `_forced` masks
    brackets. On text with no `[` in it both are the identity, at every prefix
    of the stream and not merely at the end -- so the cut is the same
    computation on the same string, and the clauses are the ones the cutter
    always produced.
    """
    cutter = ClauseCutter()
    assert cutter.first_min_chars == 0, "the unset default"
    for i in range(len(text) + 1):
        probe = ClauseCutter()
        probe.buffer = text[:i]
        assert probe.cuttable == probe.buffer, f"held something back at {i}"
        assert not any(ClauseCutter._bracketed(text[:i])), "no character is masked"

    out = []
    for ch in text:
        out += cutter.feed(ch)
    out += cutter.flush()
    # The whole reply, in order, with nothing lost or duplicated -- which is
    # what "the same clauses" has to mean when the expected side cannot be
    # written from the old code.
    assert "".join(str(c) for c in out).replace(" ", "") == text.replace(" ", "")
    assert all(emit_reason_of(c) in EMIT_REASONS for c in out)


def test_the_default_cutter_still_cuts_the_clauses_it_always_cut() -> None:
    """The exact clauses, written out, for the shapes every other test uses."""
    assert ClauseCutter().feed("Sure, I can do that. Anything else? ") == [
        "Sure, I can do that.",
        "Anything else?",
    ]
    assert "".join(ClauseCutter().feed("Yes. No. ")) == "Yes.No."
    run_on = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima"
    forced = ClauseCutter().feed("Ryan. " + run_on)
    assert str(forced[0]) == "Ryan."
    assert emit_reason_of(forced[0]) == EMIT_BOUNDARY


@asyncio_test
async def test_the_unset_default_socket_speaks_the_reply_and_only_the_reply() -> None:
    """The default path end to end, on the reply the fix is about.

    With no floor set, what the socket speaks is exactly the reply with its
    tags removed -- nothing lost, nothing duplicated, no bracket anywhere. The
    cut POINTS are the streaming cutter's and are not asserted here (a cutter
    fed a reply in pieces has never cut it where one fed the whole reply does,
    which is a property of streaming and not of this change); the pre-existing
    suite pins those, and `test_the_unset_floor_flushes_exactly_as_it_did_before`
    pins the flush.
    """
    session, observer = driven_session(hold())
    assert session._cutter.first_min_chars == 0
    seen, _ = await emitted(session, observer, deltas(RUN3_REPLY))
    print([t for t, _ in seen])
    spoken = "".join(text for text, _ in seen)
    assert spoken.replace(" ", "") == strip_tags(RUN3_REPLY, head=True).replace(" ", "")
    assert "[" not in spoken and "]" not in spoken
