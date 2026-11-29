"""BRIEF 329: a spoken act waits ten seconds for his reply.

**RYAN'S OWN RULING, DECISION 127, IN HIS WORDS:** "Learning from your replies:
four seconds for a reply is too short, make it 10 seconds."

**WHAT THE WINDOW WAS AND WHY IT WAS THAT.** 326 opens a spoken act's outcome
window at the END of the robot's speech and closes it `OUTCOME_WINDOW_S` later,
which is 4.0 s -- and `bid.register`'s own note at the registration site says
the number was sized for a GLANCE ("`rows.OUTCOME_WINDOW_S` is 4 s and was
sized for a glance"). 327 then handed that same window to the response decider,
so both consumers of a remark's outcome were asking about four seconds.

**WHAT MOVES AND WHAT DOES NOT.** One new constant,
`rows.SPOKEN_OUTCOME_WINDOW_S = 10.0`, is used for every SPEECH-END entry: the
registration's due instant, the row's `window_s`, and the one `_WindowRead`
327 built -- which stays ONE read, handed to the decider and to the reply
branch alike. A FRAME's entry keeps `OUTCOME_WINDOW_S` at 4.0, because a rung 0
to 3 act is sent and it is over and four seconds after it is him talking rather
than him answering (this module's own precedence note, and 327's byte-pinned
frame row, which is still green). The 180 s no-audio abandon
(`rows.AWAIT_SPEECH_END_S`) stands: it is a leak bound on a registration whose
speech never ended and not a window.

**THE WINDOW IS NOW THE ENTRY'S, WHICH IS THE SHAPE 326 ALREADY CHOSE.**
`_Waiting` has carried `window_from` and `from_ts` together since 326 -- the
word the row prints and the instant it names, set at the one site that opens a
window so neither can disagree with the other. `window_s` is the third field of
that same fact and is set in the same breath, so nothing downstream computes a
window: `score`, `_utterances` and the decider's call all read `entry.window_s`.
A module-level constant read at any of those three would be a second spelling
of "which window is this act's", which is the fault 326's own tuple was built
against.

**EACH ARM NAMES THE MUTATION THAT REDS IT AND WHICH LEVEL IT PROVES.**
"""

from __future__ import annotations

import pathlib
import time

import pytest
from brain.social import bid as bid_mod
from brain.social import decide as decide_mod
from brain.social import rows
from brain.store import Store

from brain import row_keys as rk
from tests.rules.test_326_a_raise_is_an_act_that_gets_an_outcome import BASE_WALL
from tests.rules.test_327_the_decider_reads_the_same_window_the_outcome_does import (
    ACT_BEHIND_S,
    ENGAGED,
    Rig327,
    _reads_recorded,
)

#: HIS REPLY LANDS THIS LONG AFTER THE SPEECH ENDS: outside the 4 s window the
#: glance was sized for and inside the 10 s window decision 127 asks for. The
#: brief's own number, and the arms assert the gap they GOT by reading the rows
#: back rather than trusting this constant.
HIS_REPLY_AFTER_SPEECH_END_S = 8.0


# =========================================================== the tree under test
#
# **A BARE `make test` FROM A WORKTREE WITHOUT `PYTHONPATH` TESTS THE LIVE
# TREE** (CLAUDE.md, THE LIVE TREE). RELATIVE, because a spelled worktree root
# can only ever pass in the tree that wrote it
# (`tests/test_no_worktree_root_is_spelled.py`).

ROOT = pathlib.Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("module", [bid_mod, rows])
def test_the_EDITED_MODULES_RESOLVED_INSIDE_THIS_TREE(module):
    """MUTATION: run this file with no `PYTHONPATH` from a worktree and it reds,
    naming the live tree's path.

    LEVEL: the import system. It proves nothing about the brief and everything
    about whether the arms below are about this tree.
    """
    source = pathlib.Path(module.__file__).resolve()
    assert source.is_relative_to(ROOT), f"{module.__name__} came from {source}"
    assert pathlib.Path(__file__).resolve().is_relative_to(ROOT)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture()
def store2(tmp_path):
    with Store.open(tmp_path / "second.db") as handle:
        yield handle


def _spoken_act_eight_seconds_before_his_turn(rig: Rig327, said: str) -> dict:
    """327's fixture at decision 127's distance, and the gap is MEASURED.

    The store's own clock stamps his turn and the test cannot drive it, so the
    one instant it cannot set is the origin and the other two are placed behind
    it -- 327's rule, because a typed stamp against a stored one is this
    repository's two-clock fault.
    """
    base = time.time()
    rig.wall[0] = base - HIS_REPLY_AFTER_SPEECH_END_S
    out = rig.raise_once(said, now=base - ACT_BEHIND_S)
    assert rig.speech_ends() is True, "the window has to be open to score"
    rig.his_turn("Oh, the one in the hallway.")
    return out


# ============================================== clause 1: the two constants


def test_THE_TWO_WINDOWS_ARE_DISTINCT_AND_PINNED_BY_NAME():
    """**TWO NUMBERS, TWO NAMES, AND THE PIN IS BY NAME AND NOT BY POSITION.**
    A single constant moved to 10.0 would have widened a GLANCE's window too,
    which is the thing clause 1 of this brief forbids in two places.

    MUTATION: set either to the other's value and this reds; give the spoken
    window 4.0 and the arms below red with his reply outside it.

    LEVEL: `brain/social/rows.py`. It is a pin, not a reading.
    """
    assert rows.SPOKEN_OUTCOME_WINDOW_S == 10.0, "decision 127, in his words"
    assert rows.OUTCOME_WINDOW_S == 4.0, "the glance's, unchanged since 141"
    assert rows.SPOKEN_OUTCOME_WINDOW_S != rows.OUTCOME_WINDOW_S
    #: AND THE 180 s NO-AUDIO ABANDON IS NEITHER OF THEM AND STANDS. It bounds
    #: a registration whose speech NEVER ENDED and writes no row; a reader who
    #: took it for a window would read a raise as scored eleven times over.
    assert rows.AWAIT_SPEECH_END_S == 180.0
    #: Exported, because a constant a caller cannot name is a literal.
    assert "SPOKEN_OUTCOME_WINDOW_S" in rows.__all__


# ======================================= clause 2: the spoken act's own window


def test_HIS_REPLY_EIGHT_SECONDS_AFTER_THE_SPEECH_SCORES_POSITIVE_BY_REPLY(store):
    """**THE WHOLE OF DECISION 127.** A delivered rung-4 raise, its speech ends,
    and he answers 8 s later -- outside the glance's four seconds, inside the
    ten decision 127 asks for. The verdict is POSITIVE and `verdict_by: reply`,
    with the attentive level reading False underneath it: 3.8's answered moment
    is the lived one.

    PRE-329 the window closes at 4 s, his turn falls outside it, `_replied_in`
    reads an empty window and the row is scored on the LEVEL -- `negative`,
    which teaches the posterior the opposite of what happened. That is exactly
    what Ryan reported.

    MUTATION: pass `rows.OUTCOME_WINDOW_S` as the speech-end entry's `window_s`
    (the pre-329 line) and this reds with `verdict_by: level` and
    `verdict: negative`.

    LEVEL: the real `perform`, the real `SpeakingWriter` bind, the real
    `Answerer.score` and the production `first_utterance_in_window`; no decider,
    so the branch under test is the reply one.
    """
    rig = Rig327(store)
    _spoken_act_eight_seconds_before_his_turn(rig, "I keep thinking about that window.")

    #: THE GAPS ARE MEASURED, NOT ASSUMED: this is the premise of the arm, and a
    #: fixture that drifted would otherwise prove something else quietly.
    gaps = rig.gaps()
    assert gaps["his_after_speech_end"] > rows.OUTCOME_WINDOW_S, gaps
    assert gaps["his_after_speech_end"] < rows.SPOKEN_OUTCOME_WINDOW_S, gaps
    assert gaps["his_after_act"] > rows.SPOKEN_OUTCOME_WINDOW_S, \
        f"the act's own ts must be outside the NEW window too: {gaps}"

    rig.advance(rows.SPOKEN_OUTCOME_WINDOW_S + 0.1)
    written = rig.score(attentive={"id:Ryan": False})

    assert len(written) == 1, written
    row = written[0]
    assert row["verdict"] == rows.OUTCOME_POSITIVE
    assert row["verdict_by"] == rows.OUTCOME_BY_REPLY
    assert row["level"] is False, "the level said no and the reply overrode it"
    assert rig.answerer.describe()["verdict_by_reply"] == 1


def test_THE_SPOKEN_ROW_CARRIES_window_s_TEN_AND_window_from_speech_end(store):
    """The row says which window it was scored over, so a census of the two
    populations is possible at all: `window_s` 10.0 beside `window_from:
    speech_end`, and `OUTCOME_KEYS` unchanged by this brief.

    MUTATION: write `rows.OUTCOME_WINDOW_S` into `outcome_row`'s `window_s`
    while the deadline uses the spoken one and this reds -- which is the
    two-spellings fault this brief's `entry.window_s` exists to refuse, and the
    worst one here: the row would claim four seconds for evidence gathered over
    ten.

    LEVEL: the real `score` and the real `outcome_row` validator.
    """
    rig = Rig327(store)
    _spoken_act_eight_seconds_before_his_turn(rig, "One more thing about it.")
    rig.advance(rows.SPOKEN_OUTCOME_WINDOW_S + 0.1)
    row = rig.score(attentive={"id:Ryan": True})[0]

    assert row["window_s"] == rows.SPOKEN_OUTCOME_WINDOW_S == 10.0
    assert row["window_from"] == rows.OUTCOME_FROM_SPEECH_END
    assert set(row) == rows.OUTCOME_KEYS, "329 adds no field to the row"
    #: AND IT IS ON THE RECORD under the social source, exactly once.
    assert [r["window_s"] for r in rig.outcomes()] == [10.0]


def test_THE_WINDOW_DOES_NOT_CLOSE_AT_FOUR_SECONDS(store):
    """**THE DEADLINE MOVED AND NOT ONLY THE LABEL**, which is this box's
    `label-not-the-arithmetic` fault family: a row that said 10.0 while the
    entry was still scored at 4 s would pass every arm above.

    At 4.1 s past the speech end the entry is NOT due and no row is written; at
    10.1 s it is. The two reads are the same entry, one tick apart.

    MUTATION: leave `_open_at_speech_end`'s deadline on `rows.OUTCOME_WINDOW_S`
    and keep the row's `window_s` at the spoken value, and this reds on the
    FIRST read -- a row written at 4.1 s.

    LEVEL: the real `score` over the real pending list.
    """
    rig = Rig327(store)
    _spoken_act_eight_seconds_before_his_turn(rig, "Still thinking.")
    assert rig.answerer.describe()["pending"] == 1

    rig.advance(rows.OUTCOME_WINDOW_S + 0.1)
    assert rig.score(attentive={"id:Ryan": True}) == [], \
        "a spoken act is not due at four seconds any more"
    assert rig.answerer.describe()["pending"] == 1

    rig.advance(rows.SPOKEN_OUTCOME_WINDOW_S - rows.OUTCOME_WINDOW_S)
    assert len(rig.score(attentive={"id:Ryan": True})) == 1
    assert rig.answerer.describe()["pending"] == 0


# ================================ clause 3: the one read, over the new window


def test_THE_DECIDERS_READ_STARTS_AT_SPEECH_END_AND_SPANS_TEN_SECONDS(store):
    """**327's ARM, WIDENED TO THE SECOND ARGUMENT.** 327 proved the START was
    the entry's; this proves the SPAN is too, and both are read off the
    PRODUCTION reader rather than counted on a double -- `_reads_recorded`
    wraps `decide.first_utterance_in_window` itself, so what it reports is what
    the production path did.

    ONE read, from the entry's `from_ts`, over 10 s -- and 327's sharing is
    intact: the decider and the reply branch are handed the same `_WindowRead`.

    MUTATION: pass `rows.OUTCOME_WINDOW_S` to `_utterances` (the pre-329 line)
    and this reds on the recorded `window_s` -- and his reply at 8 s then falls
    outside the read while the row still says 10.0, which is the quiet version
    of this fault.

    LEVEL: the real `ResponseDecider` over the real `DecisionClient` (the stub
    is the HTTP opener alone), the real `Answerer.score` and the real reader.
    """
    rig = Rig327(store)
    _spoken_act_eight_seconds_before_his_turn(rig, "And the light on the sill.")
    entry_from_ts = rig.answerer._pending[-1].from_ts

    with _reads_recorded() as calls:
        decider = rig.real_decider(probs=ENGAGED)
        rig.advance(rows.SPOKEN_OUTCOME_WINDOW_S + 0.1)
        written = rig.score(attentive={"id:Ryan": False}, decider=decider)

    assert len(written) == 1
    assert len(calls) == 1, f"two consumers, ONE read; got {calls}"
    assert calls[0]["after_ts"] == entry_from_ts
    assert calls[0]["window_s"] == rows.SPOKEN_OUTCOME_WINDOW_S
    #: AND THE ENGINE REALLY SAW HIS WORDS, which is what a 4 s read would have
    #: denied it -- the dead top rung 327 opened, now reachable at his cadence.
    assert decider.asked == 1 and decider.consumed == 1, decider.fallbacks
    assert decider.no_utterance == 0 and decider.blind_reads == 0
    assert written[0]["verdict_by"] == rows.OUTCOME_BY_DECIDER
    assert written[0]["window_s"] == rows.SPOKEN_OUTCOME_WINDOW_S


# ================================================= clause 4: a frame is untouched


def test_A_FRAMES_ROW_IS_BYTE_IDENTICAL_WITH_window_s_FOUR(store):
    """**A GLANCE STILL WAITS FOUR SECONDS, AND THE ROW IS PINNED AS BYTES.**
    A rung 0 to 3 act is a FRAME: it is sent and it is over, the act and the end
    of the act are one instant, and a turn of his four seconds after one is him
    talking rather than him answering. Widening it would have changed the
    meaning of 2,489 live rows' successors with no ruling behind it -- decision
    127 is about replies.

    The byte form is the one a key quietly changing type cannot satisfy
    (`level: False` and `level: 0` compare equal in Python and serialise
    differently). 327's own frame arm pins the same row from the other side and
    is still green.

    MUTATION: use `rows.SPOKEN_OUTCOME_WINDOW_S` for `register`'s no-run-id
    branch and this reds on `window_s` and on the bytes; keep the label at 4.0
    and move only the deadline and it reds on the first `score`, which is the
    arithmetic half.

    LEVEL: the real `Answerer.register` and `score` and the real `outcome_row`.
    """
    import json

    rig = Rig327(store)
    rig.wall[0] = BASE_WALL
    act = rig.answerer.initiate(rung=rows.RUNG_COMPOSED, who="id:Ryan",
                                why="curiosity")
    assert act is not None
    entry = rig.answerer._pending[-1]
    assert entry.window_from == rows.OUTCOME_FROM_ACT
    assert entry.window_s == rows.OUTCOME_WINDOW_S == 4.0

    #: DUE AT FOUR SECONDS, as it always was.
    rig.advance(rows.OUTCOME_WINDOW_S + 0.1)
    written = rig.score(attentive={"id:Ryan": True})
    assert len(written) == 1, "a frame's deadline did not move"
    row = written[0]
    assert row["window_s"] == rows.OUTCOME_WINDOW_S
    assert row["window_from"] == rows.OUTCOME_FROM_ACT
    assert json.dumps(row, sort_keys=True) == json.dumps({
        "event": rows.OUTCOME,
        "ts": "2026-10-03T04:00:00.000Z",
        "act": "curiosity",
        "kind": rows.ACT_COMPOSED,
        "rung": rows.RUNG_COMPOSED,
        "who": "id:Ryan",
        "verdict": rows.OUTCOME_POSITIVE,
        "level": True,
        "window_s": 4.0,
        "posterior": rows.POSTERIOR_INITIATED,
        "origin": "",
        "window_from": rows.OUTCOME_FROM_ACT,
        "verdict_by": rows.OUTCOME_BY_LEVEL,
        #: BRIEF 632: a frame is no bid at a lowered bar.
        "engaged": False,
    }, sort_keys=True)


def test_A_FRAME_IS_STILL_READ_OVER_FOUR_SECONDS(store):
    """The other half of clause 4, at the READ and not the row: a frame's
    `_WindowRead` spans four seconds, so the two populations are gathered over
    the windows their rows name.

    **IT PASSES ON THE PRE-329 CODE AND THAT IS WHAT IT IS FOR**: it is the
    COMPLEMENT of the arms above, and a fix right for one branch that leaves a
    hole where the other used to sit looks correct in both the diff and the
    tests. Its force is the named mutation, not its green.

    MUTATION: read every entry over `rows.SPOKEN_OUTCOME_WINDOW_S` and this
    reds on the recorded `window_s` -- the narrowing-whose-complement-went-
    unwritten fault, which is the one a fix for a spoken act invites.

    LEVEL: the real reader through the real `score`, with the real decider on.
    """
    rig = Rig327(store)
    rig.wall[0] = time.time()
    act = rig.answerer.initiate(rung=rows.RUNG_COMPOSED, who="id:Ryan",
                                why="curiosity")
    assert act is not None
    rig.his_turn("I am right here.")

    with _reads_recorded() as calls:
        decider = rig.real_decider(probs=ENGAGED)
        rig.advance(rows.OUTCOME_WINDOW_S + 0.1)
        written = rig.score(attentive={"id:Ryan": True}, decider=decider)

    assert len(written) == 1
    assert len(calls) == 1, calls
    assert calls[0]["after_ts"] == str(act["ts"]), \
        "a frame is read from its own ts (327's clause 1)"
    assert calls[0]["window_s"] == rows.OUTCOME_WINDOW_S


# ================================================== clause 5: the health keys


def test_HEALTH_SOCIAL_ANSWERER_NAMES_BOTH_WINDOWS(store):
    """**BOTH, BY NAME, IN ONE GET.** A block naming one window would leave a
    reader of a `window_s: 4.0` row unable to tell "a frame" from "a remark on a
    box that did not have this landing", which is the distinction the two keys
    exist for. A knob's state is read from the running child and never from a
    brief -- and a constant's is no different.

    MUTATION: drop either key and this reds naming it; name them with one key
    and the pair's denominator line reds.

    LEVEL: the real `Brain.health()` over a real `MomentTask` and `Answerer`.
    """
    import tests.test_health_social_block as hs

    brain = hs._brain()
    brain.social_moment_task = hs._task(store, now=[1000.0])
    answerer = brain.health()["social"]["answerer"]

    assert answerer["spoken_window_s"] == rows.SPOKEN_OUTCOME_WINDOW_S == 10.0
    assert answerer["frame_window_s"] == rows.OUTCOME_WINDOW_S == 4.0
    #: BESIDE, not instead of: 326's and 327's counters are all still there.
    for name in ("awaiting", "speech_end_opened", "speech_end_withdrawn",
                 "speech_end_closed", "speech_end_abandoned", "verdict_by_reply"):
        assert name in answerer, sorted(answerer)


def test_THE_ENTRY_CARRIES_ITS_OWN_WINDOW_AND_NOTHING_RECOMPUTES_ONE():
    """**THE CENSUS IS OVER THE WRITER AND NOT OVER THE NAME.** Every use of
    either window constant inside `Answerer` must be at a site that OPENS a
    window (`register`'s frame branch, `_open_at_speech_end`); everywhere else
    reads `entry.window_s`. Keyed on the constant's name alone this would pass
    over a site that read the module constant into a row, which is this
    repository's AST-census fault one level up.

    MUTATION: read `rows.OUTCOME_WINDOW_S` in `score`, `_utterances` or the
    decider's call and this reds naming the function it was read in.

    LEVEL: `brain/social/bid.py`'s source, parsed. It proves the shape, and the
    arms above prove the behaviour.
    """
    import ast

    source = pathlib.Path(bid_mod.__file__).resolve()
    tree = ast.parse(source.read_text())
    windows = {"OUTCOME_WINDOW_S", "SPOKEN_OUTCOME_WINDOW_S"}
    #: The three functions allowed to name a window constant: the two that OPEN
    #: one, and `describe`, which REPORTS both to `/health` and opens nothing.
    #: A closed list with its own denominator, so a fourth site is a failure
    #: here rather than a second spelling in production.
    opens = {"register", "_open_at_speech_end", "describe"}
    found: dict[str, set[str]] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue
        for inner in ast.walk(node):
            if (isinstance(inner, ast.Attribute) and inner.attr in windows
                    and isinstance(inner.value, ast.Name)
                    and inner.value.id == "rows"):
                found.setdefault(node.name, set()).add(inner.attr)
    assert set(found) == opens, \
        f"a window constant is named outside the two opening sites: {found}"
    assert found["_open_at_speech_end"] == {"SPOKEN_OUTCOME_WINDOW_S"}
    assert found["register"] == {"OUTCOME_WINDOW_S"}
    #: BOTH, so the health block cannot come to report one of the two.
    assert found["describe"] == windows


def test_THE_WINDOW_IS_PART_OF_THE_ENTRY_AND_SET_WITH_ITS_WORD(store, store2):
    """`_Waiting` carries the word, the instant AND the span, set together at
    the one site that opens a window -- 326's own rule for the first two,
    extended to the third rather than left as a constant three callers look up.

    MUTATION: default `window_s` on `_Waiting` and this reds on the frame's
    entry if the default is the spoken window, and on the remark's if it is the
    frame's; either way one of the two is silently wrong.

    LEVEL: `Answerer`'s pending list, read directly.
    """
    spoken = Rig327(store)
    _spoken_act_eight_seconds_before_his_turn(spoken, "A remark.")
    entry = spoken.answerer._pending[-1]
    assert (entry.window_from, entry.window_s) == (
        rows.OUTCOME_FROM_SPEECH_END, rows.SPOKEN_OUTCOME_WINDOW_S)
    assert entry.deadline == pytest.approx(
        spoken.now[0] + rows.SPOKEN_OUTCOME_WINDOW_S)

    frame = Rig327(store2)
    frame.wall[0] = BASE_WALL
    assert frame.answerer.initiate(rung=rows.RUNG_COMPOSED, who="id:Ryan",
                                   why="curiosity") is not None
    centry = frame.answerer._pending[-1]
    assert (centry.window_from, centry.window_s) == (
        rows.OUTCOME_FROM_ACT, rows.OUTCOME_WINDOW_S)
    assert centry.deadline == pytest.approx(
        frame.now[0] + rows.OUTCOME_WINDOW_S)
    #: AND THE TWO ENTRIES AGREE WITH THE ROWS THEY PRODUCE, which is the pair
    #: the label-not-the-arithmetic rule asks for.
    assert decide_mod._epoch(entry.from_ts) is not None
    assert rk.TURN_ROLE_HIS == "user", "the population's role, unchanged"
