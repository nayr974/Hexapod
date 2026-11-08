"""Brief 400: an unknown bracket is not a tag, and is never spoken.

Ryan, 2026-11-08 03:16Z, on the Gemma 4 engine's first night: "the robot has
started to more often use [whisper], which isn't actually a tag, Can we strip
this out?" The store read on gx10-1 (assistant turns since the 03:07:53Z
restart, 23 of them): 17 carried a bracket outside the vocabulary --
`[whisper]` 13, `[laughing]` 2, `[curious]` 2, `[thinking]` 1. The last two
were already stripped from speech as bare cues; `[whisper]` and `[laughing]`
reached the TTS, because `AGENTS.md` "Voice delivery" invited free-form
bracket cues and the parser passed them through on purpose.

THE VOCABULARY IS NOW CLOSED. `[EMOTION:x]`, `[LOOK:x]`, `[DANCE:x]`,
`[FACE_TRACKING:x]` and `[STOP]` are tags and are lifted as before; any other
`[word]` or `[WORD:arg]` is removed from the spoken text and from the model's
history line, and counted by its lowercased token on
`/health.voice.unknown_tags`. Nothing is written to the ledger for it. A known
tag with an unknown argument (`[EMOTION:wistful]`) is the body's to drop, as it
always was: it is lifted here, not stripped as unknown, and counted under
`/health.voice.unknown_args`.
"""

from __future__ import annotations

import pytest
from brain.context import emotion_tags as T
from brain.context.history import SessionHistory

from .test_clause_emit_reason import deltas, driven_session, emitted, hold

asyncio_test = pytest.mark.asyncio


@pytest.fixture
def counts():
    T.BRACKET_COUNTS.clear()
    try:
        yield T.BRACKET_COUNTS
    finally:
        T.BRACKET_COUNTS.clear()


def _spoken(seen) -> str:
    return " ".join(text for text, _ in seen)


def _history_line(text: str) -> str:
    history = SessionHistory("s400", block=32)
    history.append_rows([
        {"id": 1, "role": "user", "text": "hello", "run_id": "r1",
         "ts": "2026-11-08T03:12:50.000Z", "source": "voice"},
        {"id": 2, "role": "assistant", "text": text, "run_id": "r1",
         "ts": "2026-11-08T03:12:53.589Z"},
    ])
    return history.lines_text().splitlines()[-1]


# --------------------------------------------------------------------------
# the parser
# --------------------------------------------------------------------------


def test_whisper_is_not_spoken() -> None:
    speech, tags, stripped = T.parse_delta("[whisper] I missed you", head=True)
    assert speech.strip() == "I missed you"
    assert tags == []
    assert stripped == ["whisper"]
    # Nothing to the ledger: `RunEngine._record_stripped_cues` writes a row
    # from `parse_reply`'s cue list, and an unknown bracket is not in it.
    speech, _, cues = T.parse_reply("[whisper] hi [thinking]", head=True)
    assert speech.strip() == "hi"
    assert cues == ["[thinking]"]


def test_the_emotion_is_kept_and_the_whisper_dropped() -> None:
    speech, tags, stripped = T.parse_delta("[EMOTION:happy] [whisper] hi", head=True)
    assert speech.strip() == "hi"
    assert tags == [T.ActionTag("EMOTION", "happy")]
    assert stripped == ["whisper"]


def test_the_live_shapes_are_all_stripped() -> None:
    """Turn 19618's text, verbatim, and the other cues the night produced."""
    text = ("[EMOTION:thinking] [LOOK:ryan] [thinking] Swapped my brand? "
            "[curious] [LOOK:ryan] What do you mean by that?")
    speech, tags, stripped = T.parse_delta(text, head=True)
    assert "[" not in speech
    assert [t.label for t in tags] == ["EMOTION", "LOOK", "LOOK"]
    assert stripped == ["thinking", "curious"]
    for cue in ("[laughing]", "[long pause]", "[in a tiny voice]", "[Whisper]",
                "[inner-voice]", "[stayed silent]"):
        speech, _, stripped = T.parse_delta(f"Okay {cue} fine.")
        assert speech == "Okay fine.", cue
        assert stripped == [cue[1:-1].lower()], cue


def test_a_known_tag_with_an_unknown_argument_is_not_stripped_as_unknown(counts) -> None:
    speech, tags, stripped = T.parse_delta("[EMOTION:wistful] Oh well.", head=True)
    assert tags == [T.ActionTag("EMOTION", "wistful")], "lifted as a tag, as before"
    assert stripped == [], "not an unknown bracket"
    assert speech.strip() == "Oh well."
    T.BRACKET_COUNTS.note(stripped, tags)
    assert counts.snapshot() == {"unknown_tags": {}, "unknown_args": {"wistful": 1}}


def test_a_bracket_in_quoted_speech_is_dropped_too_by_design() -> None:
    """BY DESIGN: the robot reading "he wrote [sic]" aloud loses the "[sic]".
    The rule is lexical and closed; a bracket that is not a tag is never
    spoken, whoever wrote it, because the speaker cannot tell a quotation
    from a stage direction and Ryan hears both the same way."""
    speech, _, stripped = T.parse_delta('He wrote "the [sic] report".')
    assert speech == 'He wrote "the report".'
    assert stripped == ["sic"]


def test_the_marks_offsets_still_index_the_spoken_text() -> None:
    """`parse_marks` and `parse_reply` share one scan, so the unknown strip
    moves the offset exactly as it moves the speech."""
    text = "[whisper] Hi there. [EMOTION:happy] Yes."
    speech = T.strip_tags(text, head=True)
    (mark,) = T.parse_marks(text, head=True)
    assert speech[: mark.spoken_offset].strip() == "Hi there."


def test_nothing_the_strip_matches_outlives_the_carry_bound() -> None:
    """The strip's longest match is held whole by the delta carry, so a split
    unknown bracket always reaches the parser in one piece."""
    from brain.gateway_voice.tts import OPEN_TAG_MAX_CHARS

    longest = "[" + "a" * T.UNKNOWN_BRACKET_MAX_CHARS + "]"
    assert T.parse_delta(longest)[2] == ["a" * T.UNKNOWN_BRACKET_MAX_CHARS]
    assert len(longest) <= OPEN_TAG_MAX_CHARS
    too_long = "[" + "a" * (T.UNKNOWN_BRACKET_MAX_CHARS + 1) + "]"
    assert T.parse_delta(too_long)[2] == [], "past the bound it is prose"


# --------------------------------------------------------------------------
# the history line
# --------------------------------------------------------------------------


def test_the_history_line_records_without_the_whisper() -> None:
    line = _history_line("[whisper] I missed you")
    assert line.endswith(": I missed you"), line


def test_the_history_line_keeps_the_tags() -> None:
    line = _history_line(
        "[EMOTION:thinking] [LOOK:ryan] [whisper] Brain surgery? [laughing] Ha.")
    assert "[whisper]" not in line and "[laughing]" not in line
    assert "[EMOTION:thinking] [LOOK:ryan] Brain surgery? Ha." in line, line


def test_a_promise_behind_a_whisper_is_still_a_promise() -> None:
    from brain.context.history import is_bare_promise

    assert is_bare_promise(
        T.strip_unknown_brackets("[EMOTION:thinking] [whisper] Let me check."), 0)


# --------------------------------------------------------------------------
# the stream
# --------------------------------------------------------------------------


@asyncio_test
async def test_the_socket_does_not_speak_whisper(counts) -> None:
    session, observer = driven_session(hold())
    seen, _ = await emitted(session, observer, deltas("[whisper] I missed you."))
    assert _spoken(seen) == "I missed you."
    assert counts.snapshot()["unknown_tags"] == {"whisper": 1}


@asyncio_test
async def test_a_bracket_split_across_two_deltas_is_held_and_dropped_whole(counts) -> None:
    session, observer = driven_session(hold())
    seen, _ = await emitted(
        session, observer, ["[EMOTION:happy] Come closer. [whi", "sper] I have news."])
    assert "whi" not in _spoken(seen) and "sper" not in _spoken(seen), seen
    assert _spoken(seen).replace("  ", " ") == "Come closer. I have news."
    assert counts.snapshot()["unknown_tags"] == {"whisper": 1}


@asyncio_test
async def test_the_counts_are_by_lowercased_token(counts) -> None:
    session, observer = driven_session(hold())
    await emitted(session, observer, deltas(
        "[EMOTION:wistful] [Whisper] One. [whisper] Two. [laughing] Three."))
    assert counts.snapshot() == {
        "unknown_tags": {"whisper": 2, "laughing": 1},
        "unknown_args": {"wistful": 1},
    }


def test_the_counter_is_bounded_and_a_copy(counts) -> None:
    for i in range(T.BRACKET_COUNTS_MAX_KEYS + 5):
        counts.note([f"cue{i}"], [])
    got = counts.snapshot()["unknown_tags"]
    assert len(got) == T.BRACKET_COUNTS_MAX_KEYS + 1
    assert got[T.BRACKET_COUNTS_OTHER] == 5
    got["forged"] = 1
    assert "forged" not in counts.snapshot()["unknown_tags"]


def test_health_voice_carries_unknown_tags(counts) -> None:
    """Through the real `Brain.health()`."""
    import tests.test_health_social_block as hs

    counts.note(["whisper"], [T.ActionTag("EMOTION", "wistful")])
    block = hs._brain().health()["voice"]
    assert block["unknown_tags"] == {"whisper": 1}
    assert block["unknown_args"] == {"wistful": 1}


# --------------------------------------------------------------------------
# the prompt
# --------------------------------------------------------------------------


def test_the_prompt_states_the_vocabulary_once_and_invites_no_cue() -> None:
    import pathlib

    root = pathlib.Path(__file__).resolve().parents[2]
    agents = (root / "prompts" / "AGENTS.md").read_text(encoding="utf-8")
    assert "[whisper]" not in agents.replace("`[whisper]`", ""), (
        "no line may invite a bracket cue")
    assert "free-form cues in brackets" not in agents
    assert agents.count(T.VOCABULARY_PROMPT_LINE) == 1
