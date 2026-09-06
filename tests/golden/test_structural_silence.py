"""Golden: structural silence -- the head-hold classifier and the sentinel.

Ported from RRRobot `brain/tests/golden/test_wake_parse.py` at commit
`fae7481`.

Disposition of the source file: 21 tests -- 9 carried, 3 carried-failing,
2 re-derived, 7 dropped. Full mapping in `bench/13/golden/dispositions.tsv`.

Part C fixes, 2026-09-06: of this file's three carried-failing tests, two now
pass and one is deliberately kept. The `SAY:` strip folds case, so the
head-hold and the stripper are one behaviour (ruling 4). The trailing-sentinel
wake decline stays `xfail(strict=True)` and its rule is now recorded in
`docs/rules/brain-core.md` section 4 for the wake split to carry (ruling 5).
See `docs/results/13-console-and-golden-tests.md`, "Part C fixes (rulings
1-5)".

The eight dropped tests are all of `_parse_wake_output`, the structured-wake
reasoning/speech split. `docs/rules/brain-core.md` section 4, "Structured
wakes hold everything", port note: "**re-derive**: plan 6.1 re-derives the
inner voice; keep the 'reasoning never reaches TTS' rule". There is no wake
proc, no `inner_voice` frame and no `_parse_wake_output` in
`brain/src/brain/` (grep), so the split has nothing to test against and the
rule it protects -- reasoning never reaches TTS -- is carried by the sentinel
tests below rather than by that function.

One consequence is recorded here because it is a coverage gap, not a
passing test: RRRobot's sentinel-led and prose-wrapped declines
(`STAY_SILENT (because ...)`, `SAY: STAY_SILENT (note)`, the 2026-06-18 and
2026-06-29 bugs) were suppressed by `_parse_wake_output`, NOT by the head-hold
-- RRRobot's own `_heartbeat_class` returns `"no"` for both, exactly as
`classify_head` does. Dropping the wake split therefore drops that guard, and
nothing in `brain/src/brain/` replaces it. See `docs/results/13-...`, Part C.

What did survive is the head-hold: `_heartbeat_class` -> `classify_head`,
`_strip_lead` -> `strip_lead`, `_contains_sentinel` -> `contains_sentinel`,
`_strip_say_prefix` -> `brain.context.emotion_tags.SAY_PREFIX_RE`, and the
streaming hold itself as `SilenceHold`.
"""

from __future__ import annotations

import pytest
from brain.context.emotion_tags import SAY_PREFIX_RE, parse_reply
from brain.turn.gates import (
    HEAD_HOLD_MAX_CHARS,
    SENTINELS,
    SILENT_SENTINEL,
    SilenceHold,
    classify_head,
    contains_sentinel,
    strip_lead,
)


def strip_say_prefix(text: str) -> str:
    """RRRobot's `_strip_say_prefix`, spelled with the brain's own regex."""
    return SAY_PREFIX_RE.sub("", text)


def hold(*deltas: str) -> tuple[list[str], str, bool]:
    """Feed a run's deltas through one `SilenceHold`.

    Returns (what was emitted per delta, the flush text, declined) -- the
    three things RRRobot's engine did with the classifier's verdict.
    """
    h = SilenceHold()
    emitted = [out for out in (h.feed(d) for d in deltas) if out]
    flushed, declined = h.flush()
    return emitted, flushed, declined


# ==========================================================================
# the sentinel, whole-turn
# ==========================================================================


def test_bare_sentinel_no_marker_is_clean_decline():
    """CARRIED from `test_wake_parse.py::test_bare_sentinel_no_marker_is_clean_decline`."""
    emitted, flushed, declined = hold("STAY_SILENT")
    assert emitted == [] and flushed == "" and declined is True


def test_leading_tag_then_wrapped_sentinel_is_decline():
    """CARRIED from `test_wake_parse.py::test_leading_tag_then_wrapped_sentinel_is_decline`.

    Tagged + wrapped sentinel: the tag must NOT rescue a clear decline.
    """
    emitted, flushed, declined = hold("[EMOTION:calm] **STAY_SILENT**")
    assert emitted == [] and flushed == "" and declined is True


def test_marker_then_wrapped_sentinel_is_silent():
    """CARRIED from `test_wake_parse.py::test_marker_then_wrapped_sentinel_is_silent`.

    RRRobot's fixture put reasoning before the `SAY:`; that half belongs to
    the dropped wake split, so what is carried is the payload: a cue followed
    by a backtick-wrapped sentinel is a decline. `brain/turn/gates.py:938-948`
    is why the cue is part of the lead: task 11 Part F caught the robot saying
    "SAY: STAY_SILENT" out loud when it was not.
    """
    emitted, flushed, declined = hold("SAY: `STAY_SILENT`")
    assert emitted == [] and flushed == "" and declined is True


def test_midchain_sentinel_mention_does_not_suppress_real_speech():
    """CARRIED from `test_wake_parse.py`,
    `::test_midchain_sentinel_mention_does_not_suppress_real_speech`.

    "STAY_SILENT" mentioned mid-sentence, after real words, is prose: the head
    diverged on the first word, so the hold released and the run speaks.
    """
    emitted, flushed, declined = hold("I could STAY_SILENT, but he asked me directly.")
    assert declined is False
    assert "".join(emitted) + flushed == "I could STAY_SILENT, but he asked me directly."


def test_fail_open_greeting_not_ending_in_sentinel_still_speaks():
    """CARRIED from `test_wake_parse.py`,
    `::test_fail_open_greeting_not_ending_in_sentinel_still_speaks`.

    Guard: real speech is unaffected -- no underscore token, never a false
    decline.
    """
    line = "[EMOTION:warm] Hey Ryan, I'll stay quiet so you can focus."
    emitted, flushed, declined = hold(line)
    assert declined is False
    assert "".join(emitted) + flushed == line


# ==========================================================================
# the streaming classifier: maybe | no | yes
# ==========================================================================


def test_heartbeat_holds_partial_say_marker():
    """CARRIED from `test_wake_parse.py::test_heartbeat_holds_partial_say_marker`.

    Streaming: a partial "SAY" must HOLD (so the whole cue can be stripped),
    not flush as prose.
    """
    assert classify_head("SAY") == "maybe"
    assert classify_head("SAY:") == "maybe"
    assert classify_head("SAY: STAY_SILENT") == "yes"  # sentinel after the cue -> silent
    assert classify_head("SAY: [EMOTION:happy] Morning") == "no"  # real prose -> will flush


def test_heartbeat_normal_prose_unaffected():
    """CARRIED from `test_wake_parse.py::test_heartbeat_normal_prose_unaffected`."""
    assert classify_head("Morning, Ryan.") == "no"
    assert classify_head("STAY_SILENT") == "yes"
    assert classify_head("S") == "maybe"  # 1-char hold on the way to the cue
    assert classify_head("Sure") == "no"


def test_strip_lead_handles_say_then_tags():
    """CARRIED from `test_wake_parse.py::test_strip_lead_handles_say_then_tags`."""
    assert strip_lead("SAY: [EMOTION:x] [LOOK:y] hi") == "hi"
    assert strip_lead("SAY: STAY_SILENT") == "STAY_SILENT"  # over-applied cue -> still a decline
    # and the other order, which the model writes just as often
    assert strip_lead("[EMOTION:x] SAY: STAY_SILENT") == "STAY_SILENT"


def test_strip_say_prefix_keeps_tags():
    """CARRIED from `test_wake_parse.py::test_strip_say_prefix_keeps_tags`.

    The literal "SAY:" must NOT reach TTS; the `[EMOTION:..]` tags after it
    must survive to the tag parser (2026-06-14).
    """
    assert (
        strip_say_prefix("SAY: [EMOTION:happy] [LOOK:ryan] Morning, Ryan.")
        == "[EMOTION:happy] [LOOK:ryan] Morning, Ryan."
    )
    # and the speech path itself: the cue is recorded, never spoken.
    speech, tags, cues = parse_reply("SAY: [EMOTION:happy] Morning, Ryan.", head=True)
    assert speech.strip() == "Morning, Ryan."
    assert [t.label for t in tags] == ["EMOTION"]
    assert cues and cues[0].upper().startswith("SAY")


def test_strip_say_prefix_is_case_insensitive():
    """CARRIED from `test_wake_parse.py::test_strip_say_prefix_keeps_tags`, second line."""
    assert strip_say_prefix("say:  Hi") == "Hi"


def test_strip_say_prefix_noop_without_marker():
    """CARRIED from `test_wake_parse.py::test_strip_say_prefix_noop_without_marker`."""
    assert strip_say_prefix("[EMOTION:happy] Morning") == "[EMOTION:happy] Morning"
    assert strip_say_prefix("Morning, Ryan.") == "Morning, Ryan."


def test_contains_sentinel_helper():
    """RE-DERIVED from `test_wake_parse.py::test_contains_sentinel_helper`.

    Decision: `docs/rules/brain-core.md` section 4, "Sentinel", port note
    "verbatim `STAY_SILENT`; **drop the alias** (plan 6.1 drops it)". Every
    line of the original is carried except `_contains_sentinel("HEARTBEAT_OK")`,
    which is inverted: `brain/turn/gates.py:216-217` declares
    `SENTINELS = ("STAY_SILENT",)`.
    """
    assert contains_sentinel("STAY_SILENT")
    assert contains_sentinel("STAY_SILENT (because …)")  # leading + prose
    assert contains_sentinel("SAY: STAY_SILENT (note)")  # prose-wrapped payload
    assert contains_sentinel("nah. `STAY_SILENT`")  # backtick-wrapped, trailing
    assert contains_sentinel("I could STAY_SILENT here")  # embedded
    # ...but genuine speech NEVER contains the underscore token
    assert not contains_sentinel("I'll stay silent for now.")
    assert not contains_sentinel("[EMOTION:warm] Morning, Ryan.")
    # the dropped alias
    assert not contains_sentinel("HEARTBEAT_OK")
    assert SENTINELS == (SILENT_SENTINEL,) == ("STAY_SILENT",)


def test_sentinel_helpers():
    """RE-DERIVED from `test_wake_parse.py::test_sentinel_helpers`.

    Decision: `docs/rules/brain-core.md` section 4, "Whole-turn SILENT test",
    verbatim -- "`seq == 0` and still classifying and the held text contains a
    sentinel token **anywhere**", with `engine.py:1298-1301` (review
    2026-06-30, finding #11) and `engine.py:163-170` (2026-06-29, "positional
    checks were whack-a-mole") as the reason. `_is_sentinel` and
    `_ends_in_sentinel` were the positional checks; they have no successor by
    design, so their cases are re-expressed against the two functions that
    replaced them.
    """
    # `_is_sentinel`'s cases: a head that IS the sentinel, wrapped or tagged.
    assert classify_head("STAY_SILENT") == "yes"
    assert classify_head("`STAY_SILENT`") == "yes"
    assert classify_head("SAY: **STAY_SILENT**") == "yes"
    assert classify_head("[EMOTION:calm] STAY_SILENT.") == "yes"
    # "not JUST a sentinel" was a `_is_sentinel` false; contains-anywhere is
    # deliberately true for it, and the head-hold is what decides, not this.
    assert contains_sentinel("STAY_SILENT now please")

    # `_ends_in_sentinel`'s cases, through the hold that consumes them.
    assert hold("reasoning here.\n\n`STAY_SILENT`")[2] is False, (
        "prose first: the head diverged, so the turn speaks -- the trailing "
        "sentinel belongs to the dropped wake split, not to the head-hold"
    )
    assert not contains_sentinel("I'll stay silent for now.")
    assert not contains_sentinel("[EMOTION:warm] Morning, Ryan.")


def test_head_hold_fail_open_cap():
    """CARRIED constant, `docs/rules/brain-core.md` section 4,
    `HEAD_HOLD_MAX_CHARS` 512: "over the cap the hold flushes as speech".

    Not a test of the original file -- `test_wake_parse.py` never exercised
    the cap -- but the constant is one of the nine areas the brief names and
    the cap is the fail-open half of the same classifier.
    """
    assert HEAD_HOLD_MAX_CHARS == 512
    h = SilenceHold()
    # a head that stays a plausible lead forever: tags, never diverging.
    assert len("[EMOTION:calm] " * 40) > HEAD_HOLD_MAX_CHARS
    assert h.feed("[EMOTION:calm] " * 40) != ""  # over the cap -> released as speech
    assert h.classifying is False


# ==========================================================================
# the guard the wake split used to carry
# ==========================================================================


@pytest.mark.xfail(
    strict=True,
    reason=(
        "CARRIED-FAILING. RRRobot suppressed a decline whose sentinel TRAILS free reasoning "
        "-- `_parse_wake_output` (`brain/reachyd/turn/engine.py:154-186`): '_contains_sentinel "
        "anywhere in the output is an explicit DECLINE and wins over the fail-open rescue ... "
        "so a presence/greeting wake never vocalizes the thought chain + token'. That is "
        "`brain/tests/golden/test_wake_parse.py:52-64` (2026-06-18, Ryan's catch) and "
        "`:333-343` (2026-06-29). `docs/rules/brain-core.md` section 4, 'Structured wakes hold "
        "everything', port note: 're-derive ... KEEP the reasoning never reaches TTS rule'. "
        "This brain has no wake split (`grep -rn _parse_wake_output brain/src` is empty) and "
        "the head-hold cannot cover it: `classify_head` reads the leading prose and releases "
        "on the first delta (`brain/turn/gates.py:998-1021`), so the whole chain plus the "
        "token is spoken and persisted. The rule has no successor YET, and the xfail is the "
        "disposition rather than an oversight: task 13 Part C ruling 5 -- 'Inert until a wake "
        "trigger exists; record it as a rule the wake split must bring with it, xfail stays.' "
        "THE RULE IS `docs/rules/brain-core.md` section 4, 'Hexapod decisions on this section', "
        "second entry: a sentinel token anywhere in a wake's output is a decline and wins over "
        "the fail-open rescue. Whatever re-derives the inner voice (plan 6.1, Phase 3/4) "
        "carries it, and this assertion is what will say so on the day it does."
    ),
)
def test_a_trailing_sentinel_wake_decline_is_not_spoken():
    """CARRIED from `test_wake_parse.py`,
    `::test_presence_decline_with_trailing_backtick_sentinel_is_silent` and
    `::test_trailing_sentinel_beats_fail_open_plain`."""
    full = (
        "Ryan's back after 27 minutes, settling in at the desk. Not talking to me. "
        "Normal afternoon rhythm — no reason to comment.\n\n`STAY_SILENT`"
    )
    emitted, flushed, declined = hold(full)
    assert declined is True
    assert "".join(emitted) + flushed == ""

    emitted, flushed, declined = hold("He's just typing, screen-focused. STAY_SILENT")
    assert declined is True
    assert "".join(emitted) + flushed == ""
