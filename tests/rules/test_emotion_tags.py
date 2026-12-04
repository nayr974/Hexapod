"""The bracketed-cue channel, closed: `[thinking]`, `SAY:`, and the record.

`docs/rules/voice-gateway.md` section 12, "Open bracketed-cue channel": the
carried strip regex is exhaustive over `[LABEL:param]` and everything else in
brackets is passthrough text, which "the new gateway must either close or
specify". Task 09 Part C's smoke (`bench/09/partC/smoke.txt`, finding 1) is
what forced the choice: Tier A on task 08's prompt opened replies with a bare
`[thinking]` and once with a literal `SAY: `, and both were SPOKEN ALOUD.

So the channel is closed for exactly the vocabulary the carried prompts have
(`prompts/AGENTS.md`: the eleven `[EMOTION:x]` values, the five action labels,
and the wake turn's `SAY:` line), and since brief 400 (2026-11-08) closed for
everything else too: `AGENTS.md` "Voice delivery" used to make every other
bracketed word a free-form voice cue meant to reach the engine, and on the
Gemma 4 engine's first night the robot said "[whisper]" in 13 of 23 replies.
`tests/rules/test_400_an_unknown_bracket_is_not_a_tag.py` holds the new rule.

The last test is the record: `docs/contracts/store.md` gives `runs` no json
column, so a stripped cue lands in `ledger` with source `gateway`.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.context.emotion_tags import (
    BARE_CUE_WORDS,
    EPISODE_TAGS,
    instruct_for,
    parse_reply,
    parse_tags,
    strip_tags,
)
from brain.gateway import TextDelta
from brain.store import Store
from brain.turn import ManualClock, RunEngine, Turn
from brain.turn.rows import COMMIT_TO_SUBMIT_EVENT, TURN_REQUEST_EVENT

# --------------------------------------------------------------------------
# 1. the bare cue: `[thinking]` and its family
# --------------------------------------------------------------------------


def test_a_bare_thinking_cue_is_stripped_and_recorded() -> None:
    """The smoke's finding 1, first half: `[thinking]` is not `[EMOTION:thinking]`."""
    speech, tags, cues = parse_reply("[thinking] Let me look at that.")
    assert speech.strip() == "Let me look at that."
    assert cues == ["[thinking]"]
    # A cue is not an action: nothing is executed, and nothing is invented.
    assert tags == []


def test_every_bare_episode_tag_is_a_cue() -> None:
    """The eleven are a closed set (`AGENTS.md`: "COMPLETE AND ONLY valid set"),
    so a bare one of them is a malformed emotion tag, all eleven alike."""
    for tag in EPISODE_TAGS:
        speech, _, cues = parse_reply(f"[{tag}] hello")
        assert cues == [f"[{tag}]"], tag
        assert speech.strip() == "hello", tag
    assert set(EPISODE_TAGS) <= set(BARE_CUE_WORDS)


def test_a_bare_cue_is_case_insensitive_but_the_action_grammar_is_not() -> None:
    """`[Thinking]` is the same mistake as `[thinking]`. The action half keeps
    the carried regex's case sensitivity (`audio_segments.py:28-40`)."""
    assert parse_reply("[Thinking] hi")[2] == ["[Thinking]"]
    assert parse_reply("[THINKING] hi")[2] == ["[THINKING]"]
    # Lower-case `[emotion:happy]` is not an action tag and never was, and it
    # is not one of the closed cues. Since brief 400 it is an UNKNOWN bracket:
    # removed from the speech, not lifted, and not in the ledger's cue list.
    speech, tags, cues = parse_reply("[emotion:happy] hi")
    assert (tags, cues) == ([], [])
    assert speech == " hi"
    # `[STOP]` is still the ACTION tag it always was, and only the case the
    # carried regex never matched falls through to the cue branch.
    _, tags, cues = parse_reply("[STOP] hi")
    assert ([(t.label, t.param) for t in tags], cues) == ([("STOP", "")], [])
    _, tags, cues = parse_reply("[stop] hi")
    assert (tags, cues) == ([], ["[stop]"])


def test_a_free_form_voice_cue_is_stripped_since_brief_400() -> None:
    """Until brief 400 `AGENTS.md` "Voice delivery" made `[whisper]`,
    `[laughing]`, `[long pause]` cues that "pass through into the spoken text",
    and this test held them untouched. Ryan, 2026-11-08 03:16Z: "[whisper],
    which isn't actually a tag, Can we strip this out?" The line is gone from
    the prompt and the cue from the speech; it is not a ledger cue either."""
    for cue in ("[whisper]", "[laughing]", "[long pause]", "[in a tiny voice]"):
        assert parse_reply(f"{cue} come closer.") == (" come closer.", [], [])


# --------------------------------------------------------------------------
# 2. the `SAY:` prefix, at the head only
# --------------------------------------------------------------------------


def test_the_say_prefix_is_stripped_at_the_head() -> None:
    """`AGENTS.md`, "How a wake turn works": `SAY: <the words to speak>`, and
    "only what follows `SAY:` reaches the speaker"."""
    speech, _, cues = parse_reply("SAY: Hey Ryan!", head=True)
    assert speech == "Hey Ryan!"
    assert cues == ["SAY:"]
    # Leading whitespace and a newline before it are still the head.
    assert parse_reply("\n  SAY:   Hey Ryan!", head=True)[0] == "Hey Ryan!"
    assert parse_reply("SAY : Hey Ryan!", head=True)[2] == ["SAY :"]


def test_the_say_prefix_is_not_stripped_mid_sentence() -> None:
    """Anchored, so an ordinary verb survives. This is the whole reason the
    strip is a prefix rule and not a substring rule."""
    for text in (
        "I'll say: nothing at all.",
        "Hello. SAY: hi",
        "The rule is SAY: something.",
    ):
        assert parse_reply(text, head=True) == (text, [], [])


def test_the_say_prefix_is_stripped_whatever_its_case() -> None:
    """Task 13 Part C ruling 4, 2026-09-06, and a deliberate change:
    `SAY_PREFIX_RE` folds case, so the stripper and the head-hold classifier
    that holds the same cue (`brain/turn/gates.py:936-948`) are one behaviour.
    RRRobot had one behaviour too --
    `_LEADING_SAY_RE = re.compile(r"(?i)^say[ \t]*:[ \t]*")`,
    `brain/reachyd/turn/engine.py:119` -- and this restores it. Before the
    change a lowercase `say:` was HELD as a possible decline and then SPOKEN
    verbatim, which is the task 11 Part F failure with a different cue.
    """
    for text in ("say:  Hi", "Say: Hi", "sAy : Hi", "SAY: Hi"):
        speech, _, cues = parse_reply(text, head=True)
        assert speech == "Hi", text
        assert cues and cues[0].upper().startswith("SAY"), text


def test_the_say_prefix_and_the_head_hold_agree_on_case() -> None:
    """The pair that must not drift apart again: the classifier decides what is
    held, the stripper decides what is spoken, and a cue one folds and the
    other does not is a token read aloud. `docs/rules/brain-core.md` section 4
    records the rule; this is the executable half of it."""
    from brain.turn.gates import classify_head

    for text in ("SAY: STAY_SILENT", "say: stay_silent", "Say: STAY_SILENT"):
        assert classify_head(text) == "yes", text
    assert parse_reply("say: Hey Ryan!", head=True)[0] == "Hey Ryan!"
    assert classify_head("say: Hey Ryan!") == "no", "and neither one eats real speech"


def test_the_say_prefix_needs_head_to_be_asked_for() -> None:
    """`head` is the REPLY's head, not the chunk's: a delta in the middle of a
    stream must not have its text eaten because it happens to start a line."""
    text = "SAY: Hey Ryan!"
    assert parse_reply(text, head=False) == (text, [], [])
    assert parse_reply(text, head=True)[0] == "Hey Ryan!"


# --------------------------------------------------------------------------
# 3. cues and real tags together, and idempotence
# --------------------------------------------------------------------------


def test_cues_and_real_emotion_tags_survive_each_other() -> None:
    """The reply the smoke actually saw: a `SAY:` line, a bare cue, and a real
    `[EMOTION:x]` that must still become `instruct`."""
    speech, tags, cues = parse_reply(
        "SAY: [thinking] [EMOTION:happy] Sure, [LOOK:ryan] I can do that. [STOP]",
        head=True,
    )
    # The ends are preserved on purpose (the caller is reassembling a token
    # stream and a lost space joins two words); the clause cutter strips.
    assert speech == " Sure, I can do that. "
    assert cues == ["SAY:", "[thinking]"]
    assert [(t.label, t.param) for t in tags] == [
        ("EMOTION", "happy"),
        ("LOOK", "ryan"),
        ("STOP", ""),
    ]
    # The one table still answers for the real tag, unchanged.
    assert instruct_for("happy", "dramatic") == (
        "speak with bright, delighted happiness, energetic and warm"
    )


def test_the_strip_is_idempotent() -> None:
    """Running it again finds nothing: no cue is manufactured by the strip,
    and no text is eaten on the second pass."""
    original = "SAY: [thinking] [EMOTION:happy] Sure, [whisper] I can. [STOP]"
    once, tags, cues = parse_reply(original, head=True)
    twice, tags_again, cues_again = parse_reply(once, head=True)
    assert twice == once
    assert (tags_again, cues_again) == ([], [])
    assert (tags, cues) != ([], [])
    # And the two thin wrappers agree with it.
    assert parse_tags(original, head=True) == (once, tags)
    assert strip_tags(original, head=True) == once


def test_a_reply_with_no_cues_records_none() -> None:
    """The empty case, so "was anything stripped" is a real question."""
    assert parse_reply("[EMOTION:curious] What is that?", head=True)[2] == []
    assert parse_reply("", head=True) == ("", [], [])


# --------------------------------------------------------------------------
# 4. the record: `ledger`, source `gateway`
# --------------------------------------------------------------------------


class _ScriptedGateway:
    """The deltas of one reply, in the contract's own type."""

    def __init__(self, parts: list[str]) -> None:
        self.parts = parts

    def stream_turn(self, request):  # noqa: ANN001 - the engine's own shape
        async def run():
            for part in self.parts:
                yield TextDelta(text=part)

        return run()

    async def aclose(self) -> None:
        pass


def _run_one(store: Store, parts: list[str]) -> list[dict]:
    async def go() -> None:
        engine = RunEngine(
            merge_window_s=0.0,  # task 48 Part B: the queue path, not the route
            store=store,
            gateway=_ScriptedGateway(parts),
            broadcast=lambda session_id, frame: None,
            clock=ManualClock(1_000.0),
        )
        await engine.submit(Turn(text="hello", session_id="reachy"))
        await engine.drain()
        await engine.aclose()

    asyncio.run(go())
    rows = store.query("ledger", order="id asc")
    # EVERY `source='gateway'` EVENT, UNFILTERED, AND THE CALLER NAMES THE
    # WHOLE SET. Other instruments ride this source -- task 48 Part B's
    # `turn_admitted` on every admitted turn, task 73 Part A.2's
    # `turn_request` once per request the turn engine sends -- and this
    # helper used to drop them, which turned "no row" into "no row of mine"
    # and would have let a seventh instrument land here unread. The callers
    # assert the exact set instead, so a new row type fails a test rather
    # than passing through a filter.
    return [row["json"] for row in rows if row["source"] == "gateway"]


def test_the_run_engine_records_stripped_cues_in_the_ledger(tmp_path) -> None:
    """`docs/contracts/store.md`: `runs` has a fixed column list and no json
    column, so the record goes to `ledger` -- "every JSONL ledger" -- with
    source `gateway`. One row per reply that carried a cue."""
    with Store.open(tmp_path / "hexapod.db") as store:
        events = _run_one(store, ["SAY: [thinking] ", "Sure, I can do that."])
    # The whole of what this turn wrote on the shared source, named.
    # `turn_request` is this engine's per-REQUEST body record (task 73 Part
    # A.2) and rides every turn, cue or no cue; `turn_admitted` is task 48
    # Part B's. Neither is this module's, and both are named rather than
    # filtered so a new one cannot arrive unnoticed.
    #: Brief 667: and `commit_to_submit`, once per run at its first request.
    assert {e["event"] for e in events} == {
        "turn_admitted", TURN_REQUEST_EVENT, COMMIT_TO_SUBMIT_EVENT, "stripped_cues"}
    cues = [e for e in events if e["event"] == "stripped_cues"]
    assert len(cues) == 1
    assert cues[0]["cues"] == ["SAY:", "[thinking]"]
    assert cues[0]["session_id"] == "reachy"
    assert cues[0]["run_id"]


def test_a_clean_reply_writes_no_ledger_row(tmp_path) -> None:
    """No row for a reply the prompt got right, so the count is the signal."""
    with Store.open(tmp_path / "hexapod.db") as store:
        events = _run_one(store, ["[EMOTION:happy] Sure, I can do that."])
    # NO `stripped_cues` ROW, and nothing unexpected either: the set is
    # exactly the two instruments that ride every turn. Written as an
    # equality and not as `"stripped_cues" not in ...` for the same reason
    # as above -- "the count is the signal" only holds while the population
    # this reads is known.
    assert {e["event"] for e in events} == {"turn_admitted", TURN_REQUEST_EVENT,
                                            COMMIT_TO_SUBMIT_EVENT}


def test_the_assistant_turn_keeps_the_reply_verbatim(tmp_path) -> None:
    """The bracket strip is a SPEECH path rule: what the model said stays in
    `turns`, brackets included. BRIEF 788: the `SAY:` cue is not words, so
    the row is written through the one owner (`mind.words.words_for_him`)
    and keeps everything but the cue."""
    reply = "SAY: [thinking] Sure."
    with Store.open(tmp_path / "hexapod.db") as store:
        _run_one(store, [reply])
        rows = [r for r in store.query("turns", order="id asc") if r["role"] == "assistant"]
    assert [row["text"] for row in rows] == ["[thinking] Sure."]


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__]))
