"""TASK 132 B2: the structured gist -- the parser, the confirm, the fold.

The parser's inputs are the shapes the WRITER produces, and the writer here is
Tier B: a sentence with the two lines, a sentence without them (which is every
answer in the store today, because the prompt is held under `bench/132/` and not
applied), the lines in either order, and a reply cut off by `GIST_MAX_TOKENS`,
which is the EXPECTED case and not an error.

The fold is driven through `GistStage` rather than asserted on a dict, so a key
this file invents cannot pass: the eleven invented keys of task 112 all had
tests that agreed with the reader.
"""

from __future__ import annotations

import numpy as np
import pytest
from brain.context.blocks import SCENE_PREFIX, _gist_line, as_epoch, render_room
from brain.row_keys import ROOM_GIST
from perception.gist import (
    ACTIVITIES,
    ACTIVITY_CONFIRM_N,
    ACTIVITY_DESK,
    ACTIVITY_EATING,
    ACTIVITY_KEY,
    ACTIVITY_MOVING,
    ACTIVITY_UNKNOWN,
    INTERRUPTIBLE_KEY,
    ActivityConfirm,
    parse_structured,
)
from perception.row_keys import (
    GIST_ACTIVITY,
    GIST_FOLD_KEYS,
    GIST_INTERRUPTIBLE,
    GIST_TEXT,
)

from perception import gist as gist_mod

# ------------------------------------------------------------- the parser


def test_a_sentence_with_both_lines_parses_into_three_values():
    text, activity, interruptible, raw = parse_structured(
        "A man sits at a desk with headphones on.\n"
        "activity: desk\n"
        "interruptible: 0.3")
    assert text == "A man sits at a desk with headphones on."
    assert activity == ACTIVITY_DESK
    assert interruptible == 0.3
    assert raw is None


def test_TODAYS_ANSWER_still_parses_and_says_unknown():
    """Every answer in the store is this shape: the prompt is held, not applied.
    The parser lands first and must be correct against the unlined answer, or
    the two halves cannot be committed separately (the prompt rule)."""
    text, activity, interruptible, raw = parse_structured(
        "Two people stand in a bright kitchen preparing food.")
    assert text == "Two people stand in a bright kitchen preparing food."
    assert activity == ACTIVITY_UNKNOWN
    assert interruptible is None
    assert raw is None, "an absent line is not an invented activity"


@pytest.mark.parametrize("answer", [
    "A man eats at a table.\nactivity: eating\ninterruptible: 0.8",
    "A man eats at a table.\ninterruptible: 0.8\nactivity: eating",
    "activity: eating\ninterruptible: 0.8\nA man eats at a table.",
    "A man eats at a table.\nACTIVITY: Eating\nInterruptible: 0.8",
    "A man eats at a table.\n- activity: eating\n- interruptible: 0.8",
    "A man eats at a table.\nactivity = eating\ninterruptible = 0.8",
])
def test_the_lines_are_taken_in_either_order_and_in_the_shapes_a_model_uses(answer):
    text, activity, interruptible, _raw = parse_structured(answer)
    assert text == "A man eats at a table."
    assert activity == ACTIVITY_EATING
    assert interruptible == 0.8


def test_a_sentence_that_CONTAINS_the_key_AND_A_COLON_is_not_eaten():
    """A description may use the word with a colon after it, and an unanchored
    search would delete everything from there to the end of the line.

    **THE FIRST FIXTURE HERE DID NOT DISCRIMINATE.** It was "A man is talking:
    activity around him is busy", where the colon follows `talking` and not
    `activity`, so NO pattern matched and the test passed against an unanchored
    one too -- a fixture where a right reader and a wrong one give the same
    answer, which is where the tidiest input usually sits (task 112 group 5).
    The mutation audit is what found it: dropping the `^` scored as a HOLE.

    Protected TWICE, which is why no single mutant can break it: the pattern is
    anchored with `^` AND applied with `re.match`, which anchors by itself. The
    audit names the `^`-only mutant as EQUIVALENT rather than closing it with a
    fixture, and this test is driven against the two-guard removal.
    """
    line = "A man pauses his activity: a mug of coffee sits beside him."
    text, activity, _i, _r = parse_structured(line)
    assert text == line, "the sentence was eaten from the key onward"
    assert activity == ACTIVITY_UNKNOWN


def test_the_anchor_and_the_match_are_BOTH_guards():
    """Asserted on the pattern and the call, because the audit cannot: with
    either guard alone the sentence above survives, so a single-change mutant
    proves nothing and a reader who removes one will see every test still pass.
    """
    import inspect

    assert gist_mod._STRUCTURED_LINE.pattern.startswith("^"), \
        "the pattern lost its anchor; `re.match` is then the only guard left"
    #: TASK 133 PART B followed the parser's rename: `parse_structured` is now a
    #: four-field VIEW of `parse_answer`, which is where the match lives. The
    #: second assertion is new and keeps the view from growing a parse of its
    #: own, which is the only way the guard above could be bypassed again.
    source = inspect.getsource(gist_mod.parse_answer)
    assert "_STRUCTURED_LINE.match(" in source, \
        "the parser switched to `search`; the `^` is then the only guard left"
    assert "_STRUCTURED_LINE.search(" not in source
    view = inspect.getsource(gist_mod.parse_structured)
    assert "parse_answer(" in view, "the four-field view grew a parser of its own"
    assert "_STRUCTURED_LINE" not in view


# ---------------------------------------- the ceiling cuts, which is normal


@pytest.mark.parametrize(("cut", "why"), [
    ("A man sits at a desk.\nactivity: des", "the enum word is half-written"),
    ("A man sits at a desk.\nactivity:", "the key with no value"),
    ("A man sits at a desk.\nactivity: desk\ninterruptible:", "the second key bare"),
    ("A man sits at a desk.\nactivity: desk\ninterrup", "the second key half-written"),
    ("A man sits at a desk.\ninterruptible", "the key alone, no colon"),
])
def test_a_reply_cut_off_at_the_ceiling_keeps_the_SENTENCE_and_strips_the_fragment(cut, why):
    """`GIST_MAX_TOKENS` ends the reply mid-token, so this is the expected shape
    and not an error. The sentence survives whole, and the fragment does NOT
    reach `text` -- `blocks._gist_line` renders `text` to the model, so a
    dangling `interrup` would be read as part of the room."""
    text, activity, interruptible, _raw = parse_structured(cut)
    assert text == "A man sits at a desk.", why
    assert activity in ACTIVITIES
    assert interruptible is None or 0.0 <= interruptible <= 1.0


def test_a_cut_fragment_is_only_stripped_at_the_END():
    """A short word mid-answer is the model's sentence, not a cut key: the cut
    can only be at the end, so stripping anywhere else would delete prose."""
    text, _a, _i, _r = parse_structured("activ\nA man sits at a desk.")
    assert text == "activ A man sits at a desk."


def test_a_short_word_is_never_read_as_a_cut_key():
    text, _a, _i, _r = parse_structured("A man sits.\nin")
    assert text == "A man sits. in", "two letters is a word, not a cut key name"


# ------------------------------------------------- the closed vocabulary


def test_a_word_outside_the_enum_is_unknown_AND_is_recorded():
    """The enum is closed, so `dancing` is not an activity. But "the model said
    something not in the list" and "the model said nothing" need telling apart,
    or a prompt that never landed looks exactly like a model inventing
    activities -- so the word rides `activity_raw`."""
    text, activity, _i, raw = parse_structured(
        "A man moves about the room.\nactivity: dancing")
    assert text == "A man moves about the room."
    assert activity == ACTIVITY_UNKNOWN
    assert raw == "dancing"


def test_the_recorded_word_is_bounded_so_the_row_cannot_carry_prose():
    """A `perception` ledger row is recall's corpus and is never pruned, so this
    field is capped: an unbounded `activity_raw` would be a second text field on
    the one row whose docstring exists to keep text off it."""
    _t, _a, _i, raw = parse_structured(
        "A man sits.\nactivity: " + "x" * 200)
    assert raw is not None and len(raw) <= 32


@pytest.mark.parametrize(("value", "expected"), [
    ("0", 0.0), ("1", 1.0), ("0.", 0.0), ("0.75", 0.75), (".5", 0.5),
    ("0.7 (he is working)", 0.7),
    ("7", None), ("-0.2", None), ("1.5", None), ("high", None), ("", None),
])
def test_the_number_is_in_RANGE_or_it_is_unknown(value, expected):
    """NOT CLAMPED: a 7 is a model that did not answer the question asked, and
    clamping it to 1.0 would turn a broken reading into a confident one."""
    _t, _a, interruptible, _r = parse_structured(f"A man sits.\ninterruptible: {value}")
    assert interruptible == expected


# ------------------------------------------------ the two-gist confirm


def test_a_change_needs_TWO_consecutive_gists():
    c = ActivityConfirm()
    assert c.offer(ACTIVITY_DESK) == ACTIVITY_UNKNOWN, "one gist is not a change"
    assert c.offer(ACTIVITY_DESK) == ACTIVITY_DESK
    assert c.need == ACTIVITY_CONFIRM_N == 2


def test_a_single_flicker_is_refused_and_the_held_value_stands():
    """The reason the rule exists: one 640 px frame and a 60-token answer would
    otherwise steer the robot for the 60 s until the next gist."""
    c = ActivityConfirm()
    c.offer(ACTIVITY_DESK)
    c.offer(ACTIVITY_DESK)
    assert c.offer(ACTIVITY_EATING) == ACTIVITY_DESK
    assert c.offer(ACTIVITY_DESK) == ACTIVITY_DESK
    assert c.describe()["refused"] >= 2
    assert c.describe()["changes"] == 1


def test_two_DIFFERENT_readings_in_a_row_confirm_neither():
    c = ActivityConfirm()
    c.offer(ACTIVITY_DESK)
    c.offer(ACTIVITY_DESK)
    assert c.offer(ACTIVITY_EATING) == ACTIVITY_DESK
    assert c.offer(ACTIVITY_MOVING) == ACTIVITY_DESK, "they must AGREE, not merely differ"
    assert c.offer(ACTIVITY_MOVING) == ACTIVITY_MOVING


def test_ONE_unparseable_answer_does_not_wipe_a_known_activity():
    """`unknown` is confirmed the same way, deliberately: a single cut-off reply
    is not evidence the person stopped doing what they were doing."""
    c = ActivityConfirm()
    c.offer(ACTIVITY_DESK)
    c.offer(ACTIVITY_DESK)
    assert c.offer(ACTIVITY_UNKNOWN) == ACTIVITY_DESK
    assert c.offer(ACTIVITY_UNKNOWN) == ACTIVITY_UNKNOWN, "two in a row DO mean unknown"


def test_a_word_outside_the_enum_cannot_be_confirmed_into_the_value():
    """The confirm is the second gate on the vocabulary, not a bypass of it."""
    c = ActivityConfirm()
    assert c.offer("dancing") == ACTIVITY_UNKNOWN
    assert c.offer("dancing") == ACTIVITY_UNKNOWN
    assert c.value == ACTIVITY_UNKNOWN


def test_the_enum_is_closed_and_unknown_is_in_it():
    assert len(ACTIVITIES) == 7
    assert ACTIVITY_UNKNOWN in ACTIVITIES
    assert len(set(ACTIVITIES)) == len(ACTIVITIES)


def test_the_fold_census_names_both_new_keys():
    assert ACTIVITY_KEY in GIST_FOLD_KEYS
    assert INTERRUPTIBLE_KEY in GIST_FOLD_KEYS
    #: 8 since task 133 Part B added `people_in_frame` (7 after task 132's two).
    assert len(GIST_FOLD_KEYS) == 8


# ----------------------------------------- the fold, through the real stage
#
# `_do` is driven directly, as `test_perception_sev.py` drives its own stage, so
# the parse happens at the PRODUCTION call site and the fold is the real one. The
# only double is the Tier B client, which is a network service; it returns the
# triple the real client returns, never a pair, so a caller that stopped reading
# `finish_reason` would fail here.

class _Client:
    """Tier B's shape: (text, usage, finish_reason). One scripted reply per call."""

    def __init__(self, *answers: str, finish_reason: str = "stop") -> None:
        self.answers = list(answers)
        self.finish_reason = finish_reason
        self.calls = 0

    def complete(self, messages):
        self.calls += 1
        answer = self.answers[min(self.calls - 1, len(self.answers) - 1)]
        return (answer, {"prompt_tokens": 300, "completion_tokens": 44},
                self.finish_reason)

    def describe(self):
        return {"url": "http://example:8004", "model": "tier-b"}


class _Faces:
    def __init__(self, frame):
        self._frame = frame
        self.last = type("L", (), {"fresh": True, "etag": "e1",
                                   "frame_wh": (1920, 1080)})()


def _stage(client, clock=None):
    frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    frame[:, :, 1] = 200
    now = [0.0] if clock is None else clock
    stage = gist_mod.GistStage(_Faces(frame), client=client,
                              clock=lambda: now[0], start=False)
    return stage, frame, now


def _run(stage, frame, ts="2026-10-02T07:30:00.000Z"):
    stage._do((frame, ts, "e1"))


def test_the_fold_carries_the_two_keys_BESIDE_text_and_never_inside_it():
    client = _Client("A man sits at a desk.\nactivity: desk\ninterruptible: 0.6")
    stage, frame, _now = _stage(client)
    _run(stage, frame)
    _run(stage, frame)                       # the confirm needs two
    fold = stage.fold()
    assert fold is not None
    assert set(fold) == GIST_FOLD_KEYS, sorted(fold)
    assert fold[GIST_TEXT] == "A man sits at a desk."
    assert "activity" not in fold[GIST_TEXT]
    assert fold[GIST_ACTIVITY] == ACTIVITY_DESK
    assert fold[GIST_INTERRUPTIBLE] == 0.6


def test_the_folds_activity_is_the_CONFIRMED_one_not_the_last_reading():
    """They are different questions, and the fold answers the one a consumer
    acts on. `last_good` still holds its own reading, which is on the row."""
    client = _Client(
        "A man sits at a desk.\nactivity: desk",
        "A man sits at a desk.\nactivity: desk",
        "A blur crosses the frame.\nactivity: moving",
    )
    stage, frame, _now = _stage(client)
    _run(stage, frame)
    _run(stage, frame)
    _run(stage, frame)
    assert stage.last_good.activity == ACTIVITY_MOVING, "the reading is kept"
    assert stage.fold()[GIST_ACTIVITY] == ACTIVITY_DESK, "the flicker is not published"


def test_an_answer_that_is_ONLY_the_two_lines_is_not_ok_and_is_not_folded():
    """No sentence is no description of the room, which is what `ok` has always
    meant -- so the fold withholds. The reading is not lost: it is on the row."""
    client = _Client("activity: desk\ninterruptible: 0.6")
    stage, frame, _now = _stage(client)
    _run(stage, frame)
    assert stage.last.ok is False
    assert stage.last.activity == ACTIVITY_DESK, "the reading survives on the result"
    assert "structured lines and no sentence" in (stage.last.error or "")
    assert stage.fold() is None


def test_a_failed_call_does_not_vote_in_the_confirm():
    """An engine outage must not read as a change of activity: only a successful
    gist is a reading of the room."""
    client = _Client("A man sits at a desk.\nactivity: desk")
    stage, frame, _now = _stage(client)
    _run(stage, frame)
    _run(stage, frame)
    assert stage.fold()[GIST_ACTIVITY] == ACTIVITY_DESK
    stage.client = _Client("")                       # Tier B answers nothing
    _run(stage, frame)
    _run(stage, frame)
    _run(stage, frame)
    assert stage.activity.value == ACTIVITY_DESK, "a dead engine voted"
    assert stage.activity.describe()["pending"] is None


def test_the_call_row_carries_the_enum_the_number_and_NO_description():
    """The row's own docstring is the argument: `ledger` is never pruned and a
    perception row is recall's corpus, so the enum and the number ride it and the
    sentence does not."""
    client = _Client("A shirtless man sits at a desk.\nactivity: desk\n"
                     "interruptible: 0.2")
    stage, frame, _now = _stage(client)
    _run(stage, frame)
    row = stage._call_row(stage.last)
    assert row[GIST_ACTIVITY] == ACTIVITY_DESK
    assert row[GIST_INTERRUPTIBLE] == 0.2
    assert row["activity_raw"] is None
    assert row["chars"] == len("A shirtless man sits at a desk.")
    assert "text" not in row, "the description must not reach the ledger"
    for value in row.values():
        assert "shirtless" not in str(value), row


def test_describe_shows_the_confirms_own_state():
    """"Why is the Scene line still saying desk" is answered here, not from two
    rows and an inference."""
    client = _Client("A man sits at a desk.\nactivity: desk",
                     "A man sits at a desk.\nactivity: desk",
                     "A man eats.\nactivity: eating")
    stage, frame, _now = _stage(client)
    _run(stage, frame)
    _run(stage, frame)
    _run(stage, frame)
    shown = stage.describe()["activity"]
    assert shown["activity"] == ACTIVITY_DESK
    assert shown["pending"] == ACTIVITY_EATING and shown["pending_n"] == 1
    assert shown["need"] == 2


# --------------------------------------------- the brain's Scene line
#
# THE FIXTURE CROSSES THE BOUNDARY BY CALLING THE WRITER: the room row below
# carries the fold that perception's own `GistStage.fold()` produced, not a dict
# shaped like it. That is the only way this test can fail when the parser stops
# stripping -- a hand-written fold would share the reader's spelling and pass
# over a `text` with `activity: desk` still in it.

ROOM_TS = "2026-10-02T07:30:00.000Z"


def _room(fold):
    return {"ts": ROOM_TS, "camera_ok": True, "camera": "ok", "people": 1,
            "unknowns": 0, "n_present": 1, "names": ["Ryan"], "roster": [],
            "events": [], ROOM_GIST: fold, "writer": "perception.room"}


def _fold_from_tier_b(answer, *, times=2):
    client = _Client(answer)
    stage, frame, _now = _stage(client)
    for _ in range(times):
        _run(stage, frame)
    return stage.fold()


def test_the_scene_line_renders_the_SENTENCE_and_no_structured_text():
    """The line goes in front of the model, so `activity: desk` in it would be
    read as part of the room -- and a number the model has not been told how to
    use is worse than no number."""
    fold = _fold_from_tier_b(
        "A man sits at a desk with headphones on.\n"
        "activity: desk\ninterruptible: 0.6")
    # `now` is derived from the ROW'S OWN stamp plus a stated interval, never a
    # literal (task 112 C.10): the fold's age is computed against it, so a
    # hard-coded `now` would arm this test on the calendar.
    now = as_epoch(fold["ts"]) + 5.0
    line = _gist_line(_room(fold), now=now)
    assert line.startswith(SCENE_PREFIX)
    assert "A man sits at a desk with headphones on." in line
    assert "activity" not in line.lower()
    assert "interruptible" not in line.lower()
    assert "0.6" not in line


def test_the_room_block_carries_the_sentence_and_not_the_two_lines():
    fold = _fold_from_tier_b(
        "Two people talk in a bright kitchen.\nactivity: talking\ninterruptible: 0.1")
    now = as_epoch(fold["ts"]) + 5.0
    block = render_room(_room(fold), now=now)
    assert "Two people talk in a bright kitchen." in block
    assert "activity" not in block.lower()
    assert "interruptible" not in block.lower()


def test_the_scene_line_is_WITHHELD_on_the_empty_store_and_on_a_lineless_fold():
    """Shown the empty input as well as the seeded one: six per-node rules for
    one status dot agreed on seeded data and disagreed on an empty store (112
    C.1), which is where a right renderer and a wrong one part."""
    assert _gist_line({}, now=0.0) == ""
    assert _gist_line(_room(None), now=0.0) == ""
    assert _gist_line(_room({}), now=0.0) == ""
    # A fold whose answer carried NO structured lines still renders, unchanged:
    # this is every row in the store today.
    fold = _fold_from_tier_b("A man sits at a desk with headphones on.")
    now = as_epoch(fold["ts"]) + 5.0
    assert "A man sits at a desk" in _gist_line(_room(fold), now=now)


def test_a_fold_that_is_ONLY_the_structured_lines_renders_NOTHING():
    """The guard that matters if the model ever answers the enum and not the
    question: an empty sentence must withhold the line, not render `Scene
    (vlm, 5s ago): ` with nothing after it."""
    client = _Client("activity: desk\ninterruptible: 0.6")
    stage, frame, _now = _stage(client)
    _run(stage, frame)
    assert stage.fold() is None, "an answer with no sentence must not fold"


def test_the_ceiling_was_RAISED_BY_THE_MEASURED_COST_and_says_so():
    """`GIST_MAX_TOKENS` is 60 + 21, the MAX paired increment measured over 40
    interleaved pairs (p50 +10, p95 +11), not a round number and not the median:
    a ceiling exists for the tail. Asserted so a later edit cannot quietly put
    back a guess -- and the comment must keep naming the measurement, because the
    next reader's question is "where does 81 come from".
    """
    import inspect

    assert gist_mod.GIST_MAX_TOKENS == 81
    source = inspect.getsource(gist_mod)
    head = source[:source.index("GIST_MAX_TOKENS = 81")]
    block = head[head.rindex("#: RAISED"):]
    assert "p95 +11" in block and "MAX +21" in block, \
        "the constant no longer names the measurement it came from"
    assert "empty room" in block, \
        "the comment must keep naming what the measurement could NOT see"
