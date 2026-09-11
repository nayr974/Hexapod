"""A cut may not land inside a word. Ryan heard the gap inside "THAT'S".

**The defect, 2026-09-11 21:20:14Z, run `rd7b7413aa25b`.**

    idx0  forced    'A woodchuck would chuck all it could chuck if a woodchuck could chuck'
    idx1  flush     'wood, that'
    idx2  boundary  "'s the actual answer, and the number people like is about 700 pounds..."

`that` and `'s` are in different clauses, so they are two TTS requests with a
pause between them, and Ryan heard the seam.

**The mechanism is not what the standing hypothesis said.** `_END_OK`
accepting an apostrophe as a legal clause end is not it: the cut lands *after*
a complete word and the apostrophe *opens* the next clause. Four confirmed
instances that evening, all the same shape:

    'wood, that'                 -> "'s the actual answer..."   flush
    'Camera'                     -> "'s been dark thirteen..."  flush
    'they'                       -> "'re coming down, and..."   flush
    '...Give me a moment, I'     -> "'ll go get one fact..."     head_end

Over all 413 clauses since 19:59:58Z, **38 clause pairs continue the same word
or phrase**, by the emitter of the clause before the break: flush 24, forced
12, head_end 2, and `boundary` never. Never `boundary`, because `_first_mark`
has always required the mark it cuts on to be followed by whitespace ("1.5",
"e.g."). The fix generalises that one requirement to the other three exits:
**a mid-stream cut may land only where the next character is whitespace**,
which is "at the end of a complete word" without a dictionary or a list of
contraction suffixes.

The tests below are one per shape Ryan and the trace produced, plus the two
that must NOT change: a genuine closing quote is still a legal end, and the
deadlock escape (`bench/10/runs/d-paced/BLOCK.md`) still always releases.
"""

from __future__ import annotations

from brain.gateway_voice.tts import (
    EMIT_END_OF_STREAM,
    EMIT_FLUSH,
    EMIT_FORCED,
    EMIT_HEAD_END,
    ClauseCutter,
    last_word_end,
)

#: Run `rd7b7413aa25b`'s clause 1 buffer and the delta that followed it.
RUN_BUFFER = "wood, that"
RUN_NEXT = "'s the actual answer, and the number people like is about 700 pounds"


def flushed(buffer: str, *, reason: str = EMIT_FLUSH, **kwargs) -> tuple[list[str], str]:
    """Feed a cutter one buffer, flush it mid-stream, and report both halves."""
    cutter = ClauseCutter(**kwargs)
    cutter.buffer = buffer
    out = [str(c) for c in cutter.flush(reason)]
    return out, cutter.buffer


# --------------------------------------------------------------- the rule


def test_the_rule_is_the_next_character_and_nothing_else():
    """`last_word_end`: the last index whose successor is whitespace."""
    assert last_word_end("hello world") == 4  # before the space, after "hello"
    assert last_word_end("wood, that") == 4  # the comma; "that" may be unfinished
    assert last_word_end("hello ") == 4  # trailing space completes the word
    assert last_word_end("Camera") is None  # one unfinished word: hold
    assert last_word_end("") is None


def test_a_contraction_is_never_split_wherever_the_apostrophe_came_from():
    """`that's`, `they're`, `I'll`, `Camera's`, and the curly `’s`.

    One rule covers all five and needs no suffix list: the character after the
    cut is an apostrophe, not whitespace, so the position is inside a word.
    """
    for word in ("that", "they", "I", "Camera", "wood, that"):
        for quote in ("'", "’"):
            text = word + quote
            index = last_word_end(text)
            assert index is None or not text[index + 1 :].startswith(quote), (
                f"{text!r} was cut immediately before its apostrophe"
            )


def test_o_clock_is_one_word_and_has_no_cut_point_in_it():
    """The apostrophe is mid-word and is not a contraction suffix; the rule is
    the same rule and it does not need to know the difference."""
    assert last_word_end("o'clock") is None
    assert last_word_end("it is o'clock") == 4  # after "is", never inside the word


def test_a_closing_quote_is_still_a_legal_clause_end():
    """The regression the rule must not cause: `..."` followed by a space is a
    complete word plus its punctuation, and cutting after it is correct."""
    text = 'is what she said." And then'
    index = last_word_end('is what she said." ')
    assert index == 17 and text[index] == '"'


# -------------------------------------------------------- the three paths


def test_the_flush_leaves_the_unfinished_word_in_the_buffer():
    """Run `rd7b7413aa25b`'s exact buffer: the flush emits `wood,` and keeps
    ` that`, so `that` and `'s` arrive in one clause instead of two."""
    out, rest = flushed(RUN_BUFFER)
    assert out == ["wood,"]
    # The whitespace after the cut is the separator and goes with the clause
    # that was emitted, exactly as taking `cuttable` whole used to do.
    assert rest == "that"
    # and the next delta completes the word rather than opening a clause with
    # an apostrophe.
    cutter = ClauseCutter()
    cutter.buffer = rest + RUN_NEXT
    assert "that's" in cutter.cuttable


def test_the_flush_holds_when_there_is_no_whitespace_at_all():
    """`Camera` with `'s been dark` still to come: nothing may be released."""
    out, rest = flushed("Camera")
    assert out == [] and rest == "Camera"


def test_head_end_obeys_the_same_rule():
    """`'...Give me a moment, I'` -> `"'ll go get one fact..."`, the one
    head_end instance of the four."""
    out, rest = flushed("Give me a moment, I", reason=EMIT_HEAD_END)
    assert out == ["Give me a moment,"]
    assert rest == "I"


def test_the_forced_cut_will_not_take_a_mark_that_is_inside_a_word():
    """`_forced`'s mark fallback took the last `,;:` in the window without
    asking what followed it, so `"at 3:"` + `"30 pm"` was available to it.
    `_first_mark` has required the whitespace since the beginning."""
    text = "the meeting is at 3:30 and it runs long enough to need a cut here"
    cutter = ClauseCutter(first_max_chars=20)
    cutter.buffer = text
    clauses = [str(c) for c in cutter.feed("")]
    assert clauses, "the ceiling must still force a cut"
    assert not clauses[0].endswith(":"), clauses[0]
    # the space before the time, not the colon inside it
    assert clauses[0] == "the meeting is at"
    assert cutter.buffer.lstrip().startswith("3:30")


# ------------------------------------------- what must not stop being true


def test_the_deadlock_escape_still_always_releases_at_the_ceiling():
    """`bench/10/runs/d-paced/BLOCK.md`: text in the cutter counts as *emitted*
    and never *spoken*, so the engine waits for the cutter and the cutter waits
    for the engine. The flush is what breaks it, and a cut-point rule that
    could refuse forever would put the hang back.

    It cannot: a single unbroken token that reaches the ceiling goes out whole.
    """
    ceiling = 30
    token = "x" * ceiling
    out, rest = flushed(token, first_max_chars=ceiling)
    assert out == [token] and rest == ""
    # one character short of the ceiling it is still held, which is the whole
    # of the rule -- and the next character either completes the word or
    # reaches the ceiling.
    out, rest = flushed("x" * (ceiling - 1), first_max_chars=ceiling)
    assert out == [] and rest == "x" * (ceiling - 1)


def test_has_flush_point_answers_the_same_question_the_flush_does():
    """`VoiceSession._flush_cutter` reports to the run engine's wait, where
    `False` means "nothing to release; waiting is all you can do". Answering
    True and then emitting nothing is what would turn the rule into a stall."""
    cutter = ClauseCutter()
    cutter.buffer = "Camera"
    assert cutter.has_flush_point() is False
    assert cutter.flush(EMIT_FLUSH) == []
    cutter.buffer = "Camera is "
    assert cutter.has_flush_point() is True
    assert [str(c) for c in cutter.flush(EMIT_FLUSH)] == ["Camera is"]


def test_the_end_of_the_stream_still_empties_the_buffer_whole():
    """fd29951's rule: a short whole reply is never swallowed, and the stream's
    end is the one flush with nothing more coming."""
    out, rest = flushed("Camera", reason=EMIT_END_OF_STREAM)
    assert out == ["Camera"] and rest == ""


def test_a_boundary_cut_is_untouched():
    """`boundary` produced none of the 38 and is not changed by any of this."""
    cutter = ClauseCutter()
    clauses = [(str(c), c.reason) for c in cutter.feed("It is done. And then more text")]
    assert clauses and clauses[0] == ("It is done.", "boundary")


def test_the_forced_cut_still_fires_and_still_names_itself():
    cutter = ClauseCutter(first_max_chars=20)
    clauses = [(str(c), c.reason) for c in cutter.feed("one two three four five six seven")]
    assert clauses and clauses[0][1] == EMIT_FORCED
