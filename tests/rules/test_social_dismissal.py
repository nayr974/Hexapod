"""TASK 253: a dismissal is confirmed by the decision engine before it silences.

RYAN-DECISIONS 98, his words: *"add 'I'm busy', but I'm worried these words /
phrases will get caught out of turn. Can we use the decision engine to decide
if the given sentance is telling the robot to silence?"* and, on the window,
*"let's make it not 15 minutes, let's make it 30 minutes"*.

So the phrase list stops being the decision and becomes the CANDIDATE: a
sentence that matches is put to `questions.DISMISSAL`, and only a confirmed
answer at or above its floor takes `Moment.withdraw`. Everything else -- a
hedge, a denial, no answer, a timeout, an unreachable service, no service
configured at all -- withdraws nothing and writes a row saying which.

**THE ASYMMETRY POINTS THE OPPOSITE WAY FROM `addressed`'s, which is why the
one-sidedness is asserted here as a set rather than traced through a branch.**
For `addressed` the live path already replies and the engine can only SUPPRESS.
Here the live path after 253 withdraws nothing and the engine can only ENABLE,
so every failure mode leaves the robot talking. That is a real loss -- a box
with its engine down stops honouring "be quiet" entirely, where the pre-253
regex honoured it -- and it is the direction 98 chose: a dismissal he has to
repeat costs him a sentence, a wrong one costs him half an hour.

THE REVERSE-APPLY IS `test_THE_PRE_253_PATH_WITHDREW_ON_THE_PHRASE_ALONE`: the
same fixture with the confirmation bypassed, withdrawing on a sentence nobody
aimed at the robot. A fix's test reproduces the defect on the pre-fix code
(CLAUDE.md, 2026-10-03).
"""

from __future__ import annotations

import dataclasses

import brain.row_keys as bk
import pytest
from brain.decision import questions as q
from brain.decision.client import Decision
from brain.social import addressing as addr
from brain.social import rows as social_rows
from brain.store import Store
from brain.turn import ManualClock, Turn
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack

T0 = 1_000.0
WALL = 1_761_000_000.0


# --------------------------------------------------------------------------
# the question itself
# --------------------------------------------------------------------------


def test_THE_DISMISSAL_QUESTION_IS_DECLARED_ONCE_AND_ITS_FLOOR_WITH_IT():
    """One declaration, in `ALL_QUESTIONS`, with a floor and a declared kind.

    The kind is asserted against `row_keys.DECISION_KINDS` because the row
    writer and the question would otherwise be two places the vocabulary
    lives, which is the drift `RESPONSE_TO_VERDICT`'s own note records.
    """
    assert q.DISMISSAL in q.ALL_QUESTIONS
    assert q.DISMISSAL.kind == bk.DECISION_KIND_DISMISSAL
    assert q.DISMISSAL.kind in bk.DECISION_KINDS
    assert q.DISMISSAL.options == (q.DISMISSAL_YES, q.DISMISSAL_NO, q.DISMISSAL_UNCLEAR)
    #: 255 step 3: 0.55, from gx10-1's held-out twenty. The 0.9 this line
    #: used to assert came off results 157's BINARY arm by way of
    #: `addressed`, which is the provenance fault 255 exists to repair; the
    #: floor's own figures and what the floor is NOT doing are asserted in
    #: this file's step 3 block.
    assert q.DEFAULT_MIN_P[q.DISMISSAL.kind] == 0.55


def test_271_ONLY_not_dismissal_SAVES_AND_THE_ASYMMETRY_IS_STILL_A_SET():
    """**271, DECISION 106 (a), AND THE SET FLIPS.** His ruling: a hedge on a
    candidate phrase now acts, and only `not_dismissal` saves.

    253 built this as `frozenset({DISMISSAL_YES})` -- the engine could only
    ENABLE a withdrawal -- and 261 then measured what that cost: the engine
    hedged on BOTH of his real dismissals and neither acted. The engine's
    job is now to VETO, which is the pre-253 direction with a veto added.

    `unclear` is still the option that matters; it has simply changed sides.
    """
    assert q.DISMISSAL_WITHDRAWING == frozenset({q.DISMISSAL_YES, q.DISMISSAL_UNCLEAR})
    assert q.DISMISSAL_NO not in q.DISMISSAL_WITHDRAWING, "the one that saves"
    assert q.DISMISSAL_UNCLEAR in q.DISMISSAL_WITHDRAWING, "271: a hedge acts"
    #: Every option is either withdrawing or not; a fourth option arriving
    #: without a decision about which side it is on fails here.
    assert set(q.DISMISSAL.options) >= q.DISMISSAL_WITHDRAWING
    #: And the complement is exactly one option, which is what "only
    #: `not_dismissal` saves" means stated as a set rather than as prose.
    assert set(q.DISMISSAL.options) - q.DISMISSAL_WITHDRAWING == {q.DISMISSAL_NO}


def decision(chosen: str, p: float) -> Decision:
    other = [o for o in q.DISMISSAL.options if o != chosen]
    rest = (1.0 - p) / len(other)
    return Decision(kind=q.DISMISSAL.kind, chosen=chosen,
                    probs={chosen: p, **{o: rest for o in other}},
                    latency_ms=7, state_chars=11)


@pytest.mark.parametrize(
    ("chosen", "p", "consumed"),
    [
        (q.DISMISSAL_YES, 0.99, True),
        #: AT the floor, not above it: `clears` is `>=` and a caller who sets
        #: 0.9 means 0.9 is enough.
        (q.DISMISSAL_YES, 0.9, True),
        (q.DISMISSAL_YES, 0.89, False),
        (q.DISMISSAL_NO, 0.99, False),
        #: 271: `unclear` is in the acting set now, so it is consumed when it
        #: clears -- the GATED half of the change, before the floor is taken
        #: off the question entirely below.
        (q.DISMISSAL_UNCLEAR, 0.99, True),
        (q.DISMISSAL_UNCLEAR, 0.89, False),
    ],
)
def test_CONSUME_STILL_HONOURS_THE_FLOOR_WHEN_IT_IS_GATED(chosen, p, consumed):
    taken = q.consume(decision(chosen, p), min_p=0.9,
                      allowed=q.DISMISSAL_WITHDRAWING)
    assert (taken is not None) is consumed
    if consumed:
        assert taken == chosen


@pytest.mark.parametrize(
    ("chosen", "p", "consumed"),
    [
        #: **271: THE FLOOR NO LONGER GATES THIS QUESTION.** Decision 106 (a)
        #: in one table: the SAME answers that fail the floor above are taken
        #: here, and the only thing that still refuses is `not_dismissal`.
        (q.DISMISSAL_YES, 0.01, True),
        (q.DISMISSAL_UNCLEAR, 0.01, True),
        (q.DISMISSAL_UNCLEAR, 0.47, True),
        (q.DISMISSAL_NO, 0.99, False),
        (q.DISMISSAL_NO, 0.01, False),
    ],
)
def test_271_UNGATED_CONSUME_TAKES_EVERYTHING_BUT_not_dismissal(chosen, p, consumed):
    taken = q.consume(decision(chosen, p), min_p=0.9,
                      allowed=q.DISMISSAL_WITHDRAWING, gated=False)
    assert (taken is not None) is consumed
    if consumed:
        assert taken == chosen


def test_271_THE_OTHER_THREE_QUESTIONS_KEEP_THEIR_FLOORS_AND_ACTING_SETS():
    """**THE BLAST RADIUS, ASSERTED OVER EVERY KIND IN `DEFAULT_MIN_P`.**

    The brief's own constraint: "the other questions' acting sets and floors
    are untouched, asserted by a test over every kind". `gated` defaults to
    True, so this holds by construction -- and construction is exactly what
    a later edit changes without noticing, which is why it is a test.
    """
    for kind, floor in q.DEFAULT_MIN_P.items():
        if kind == q.DISMISSAL.kind:
            continue
        question = next(x for x in q.ALL_QUESTIONS if x.kind == kind)
        chosen = question.options[0]
        under = Decision(kind=kind, chosen=chosen,
                         probs={chosen: floor - 0.1,
                                **{o: 0.0 for o in question.options[1:]}},
                         latency_ms=3, state_chars=5)
        assert q.consume(under, min_p=floor, allowed=None) is None, (
            f"{kind}: an answer under its floor must still be refused")


def test_NO_ANSWER_AT_ALL_IS_NOT_A_DISMISSAL():
    """The engine down, the service unconfigured and a malformed reply all
    arrive here as None, and None can never withdraw."""
    assert q.consume(None, min_p=0.9, allowed=q.DISMISSAL_WITHDRAWING) is None


# --------------------------------------------------------------------------
# the candidate, and the three readers of the phrase list
# --------------------------------------------------------------------------


def test_THE_SEVEN_HAVE_ONE_DECLARATION_AND_THE_SHARED_REGEX_DID_NOT_MOVE():
    """**THE PREMISE BRIEF 253 DID NOT ACCOUNT FOR, PINNED.**

    The brief names two readers of `TOLD_SILENT_RE`. There are three:
    `social/addressing.py` (the withdrawal, which 253 gates),
    `mind_loop/route_effects.capture_told_silent` (a GLOBAL `told_silent_at`
    with no person in it, consumed by the gate as a damper) and
    `social/decide.py`'s sibling flag (which decides nothing). Widening the
    SHARED regex would have put "I'm busy Thursday, remind me" into the
    global damper at a site the confirmation never sees -- the exact failure
    98 asks to prevent -- so the candidate list is a second regex from the
    SAME tuple, and this arm is what proves the shared one did not move.
    """
    from mind.route import DISMISSAL_CANDIDATE_PHRASES, TOLD_SILENT_PHRASES, TOLD_SILENT_RE

    assert TOLD_SILENT_RE.pattern == (
        r"\b(be quiet|not now|shut up|hush|quiet down|leave me alone|stop talking)\b"
    ), "the pre-253 literal, byte for byte"
    assert len(TOLD_SILENT_PHRASES) == 7
    assert DISMISSAL_CANDIDATE_PHRASES[:7] == TOLD_SILENT_PHRASES
    assert len(DISMISSAL_CANDIDATE_PHRASES) == 8


def test_THE_GLOBAL_DAMPER_STILL_DOES_NOT_SEE_RYANS_NEW_PHRASE(store):
    """**DRIVEN THROUGH `capture_told_silent` ITSELF, not through its import.**

    The import is what brief 253 got wrong, so reading it back would test the
    same assumption that was wrong. This writes the utterance into the state
    the function actually reads and asserts the damper is NOT stamped for
    Ryan's new phrase and IS stamped for one of the seven.
    """
    from brain.mind_loop import residents
    from brain.mind_loop.route_effects import capture_told_silent
    from mind.common import write_state

    def heard(text: str) -> None:
        write_state(store, residents.UTTERANCE_STATE,
                    {"items": [{"ts": WALL, "text": text}]}, writer="test")

    heard("I'm busy Thursday, remind me")
    assert capture_told_silent(store, WALL) is False, "the new phrase is not the damper's"
    assert addr.dismissal_candidate_in("I'm busy Thursday, remind me") is not None

    heard("be quiet")
    assert capture_told_silent(store, WALL) is True, "the seven still stamp it"


@pytest.mark.parametrize(
    ("text", "index"),
    [
        ("be quiet", 0),
        ("not now", 1),
        ("stop talking", 6),
        ("I'm busy", 7),
        ("Im busy", 7),
    ],
)
def test_A_CANDIDATE_IS_ITS_INDEX_IN_THE_LIST_AND_NEVER_ITS_TEXT(text, index):
    """The row carries the index so step 5 can count false friends by phrase
    without the row ever holding a fragment of what he said."""
    assert addr.dismissal_candidate_in(text) == index


@pytest.mark.parametrize("text", ["stop the music", "quiet", "later", "", "hello"])
def test_A_SENTENCE_WITH_NO_PHRASE_IS_NOT_EVEN_ASKED_ABOUT(text):
    """The cheapest way to not silence the robot wrongly is to not raise the
    candidate. "stop the music" is the brief's own example and it does not
    match: bare `stop` is on neither list, so the sentence never reaches the
    engine at all."""
    assert addr.dismissal_candidate_in(text) is None


# --------------------------------------------------------------------------
# the wiring, through the real gate
# --------------------------------------------------------------------------


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


def stack_for(store, *, ask=None, **knobs) -> GateStack:
    knobs.setdefault("presence_mode", MODE_OFF)
    knobs.setdefault("rest_mode", MODE_OFF)
    knobs.setdefault("floor_mode", MODE_OFF)
    knobs.setdefault("addressing_mode", MODE_ENFORCE)
    stack = GateStack(config=dataclasses.replace(GateConfig(), **knobs),
                      store=store, clock=ManualClock(T0), wall_clock=lambda: WALL)
    stack.addressing = addr.step_wake(addr.closed(T0), who="id:Ryan", now=T0).state
    if ask is not None:
        stack.bind(ask_dismissal=ask)
    return stack


def dismissal_rows(store):
    return [r["json"] for r in store.query("ledger", order="id asc")
            if r["json"].get("event") == social_rows.DISMISSAL_EVENT]


async def drive(stack, text):
    return await stack.decide(Turn(text=text, trigger="voice", speaker="id:Ryan"))


@pytest.mark.asyncio
async def test_A_CONFIRMED_DISMISSAL_WITHDRAWS_FOR_THIRTY_MINUTES_AND_SAYS_SO(store):
    taken: list[tuple[str, float]] = []
    stack = stack_for(store, ask=lambda text: decision(q.DISMISSAL_YES, 0.97))
    stack.bind(withdraw=lambda who, for_s: taken.append((who, for_s)))

    await drive(stack, "not now")

    assert taken == [("id:Ryan", 1800.0)]
    assert stack.addressing.state == social_rows.ADDRESSING_CLOSED
    row = dismissal_rows(store)[-1]
    assert row[social_rows.DISMISSAL_VERDICT] == q.DISMISSAL_YES
    assert row[social_rows.DISMISSAL_WITHDREW] is True
    assert row[social_rows.DISMISSAL_FOR_S] == 1800.0
    assert row[social_rows.DISMISSAL_PHRASE_INDEX] == 1
    assert row[social_rows.DISMISSAL_P] == pytest.approx(0.97)
    assert row[social_rows.DISMISSAL_FALLBACK] is None


@pytest.mark.asyncio
async def test_not_dismissal_IS_THE_ONE_ANSWER_THAT_STILL_SAVES(store):
    """**"I'm busy Thursday, remind me" is the sentence this task exists for.**
    A candidate, asked, answered `not_dismissal`, and nothing happens -- but
    the row is written, because step 5's question is how many candidates were
    false friends and a silent refusal is not countable.

    271 leaves this arm alone on purpose: it is the ONLY path through the
    gate that still declines to withdraw, so it is the control for every
    inverted arm below.
    """
    taken: list[tuple[str, float]] = []
    stack = stack_for(store, ask=lambda text: decision(q.DISMISSAL_NO, 0.99))
    stack.bind(withdraw=lambda who, for_s: taken.append((who, for_s)))

    await drive(stack, "I'm busy Thursday, remind me")

    assert taken == []
    assert stack.addressing.state == social_rows.ADDRESSING_OPEN, "still talking"
    row = dismissal_rows(store)[-1]
    assert row[social_rows.DISMISSAL_VERDICT] == q.DISMISSAL_NO
    assert row[social_rows.DISMISSAL_WITHDREW] is False
    assert row[social_rows.DISMISSAL_FOR_S] is None
    assert row[social_rows.DISMISSAL_PHRASE_INDEX] == 7
    assert row[social_rows.DISMISSAL_BRANCH] is None, "nothing acted"


@pytest.mark.asyncio
async def test_271_A_HEDGE_NOW_ACTS_AND_THE_ROW_SAYS_hedge(store):
    """**RED ON THE PRE-271 CODE**, where `unclear` was outside the acting
    set and withdrew nothing. 261's two live rows are this case: the engine
    hedged on both of Ryan's real dismissals and the robot kept talking."""
    taken: list[tuple[str, float]] = []
    stack = stack_for(store, ask=lambda text: decision(q.DISMISSAL_UNCLEAR, 0.99))
    stack.bind(withdraw=lambda who, for_s: taken.append((who, for_s)))

    await drive(stack, "I'm busy Thursday, remind me")

    assert taken == [("id:Ryan", 1800.0)]
    assert stack.addressing.state == social_rows.ADDRESSING_CLOSED
    row = dismissal_rows(store)[-1]
    assert row[social_rows.DISMISSAL_VERDICT] == q.DISMISSAL_UNCLEAR
    assert row[social_rows.DISMISSAL_WITHDREW] is True
    assert row[social_rows.DISMISSAL_FOR_S] == 1800.0
    assert row[social_rows.DISMISSAL_BRANCH] == social_rows.DISMISSAL_BRANCH_HEDGE


@pytest.mark.asyncio
@pytest.mark.parametrize("chosen", [q.DISMISSAL_YES, q.DISMISSAL_UNCLEAR])
async def test_271_AN_ANSWER_UNDER_THE_FLOOR_ACTS_BECAUSE_THE_FLOOR_IS_OFF(
    store, chosen
):
    """**RED ON THE PRE-271 CODE FOR BOTH VALUES.** 0.5 is under the 0.55
    floor, and decision 106 (a) is that the floor no longer gates this
    question: "a hedge under the floor acts" is his ruling applied to the
    one place it is spendable.

    The 253 pairing this replaces -- `verdict: dismissal` beside `withdrew:
    false` meaning "the floor refused a hedge" -- cannot occur any more, and
    `DISMISSAL_BRANCH` is where that discrimination went.
    """
    taken: list[tuple[str, float]] = []
    stack = stack_for(store, ask=lambda text: decision(chosen, 0.5))
    stack.bind(withdraw=lambda who, for_s: taken.append((who, for_s)))

    await drive(stack, "be quiet")

    assert taken == [("id:Ryan", 1800.0)]
    row = dismissal_rows(store)[-1]
    assert row[social_rows.DISMISSAL_VERDICT] == chosen
    assert row[social_rows.DISMISSAL_WITHDREW] is True
    assert row[social_rows.DISMISSAL_P] == pytest.approx(0.5), "under 0.55, and it acted"


@pytest.mark.asyncio
async def test_A_LOWER_FLOOR_TAKES_THE_SAME_ANSWER(store):
    """The floor is the gate config's and is readable without a deploy."""
    taken: list[tuple[str, float]] = []
    stack = stack_for(store, ask=lambda text: decision(q.DISMISSAL_YES, 0.5),
                      dismissal_min_p=0.4)
    stack.bind(withdraw=lambda who, for_s: taken.append((who, for_s)))

    await drive(stack, "be quiet")

    assert taken == [("id:Ryan", 1800.0)]


@pytest.mark.asyncio
async def test_NO_SERVICE_CONFIGURED_IS_A_NAMED_ROW_AND_NOT_A_SILENT_PASS(store):
    """158's rule, which this path inherits: "a knob ON with no client must be
    a ROW with `fallback_reason: not_configured` and not a silent
    pass-through". Here it is `not_bound`, and it must not read as a refusal
    by the engine -- the engine was never asked."""
    stack = stack_for(store)
    assert stack.ask_dismissal is None

    await drive(stack, "be quiet")

    row = dismissal_rows(store)[-1]
    assert row[social_rows.DISMISSAL_FALLBACK] == "not_bound"
    assert row[social_rows.DISMISSAL_VERDICT] is None
    assert row[social_rows.DISMISSAL_MS] is None, "no call, so no latency"
    #: **271 INVERTS THIS LINE AND IT IS RED ON THE PRE-271 CODE.** Decision
    #: 106 (a) names "none configured" among the branches that withdraw, so
    #: a box with no asker honours "be quiet" on the phrase alone -- the
    #: pre-253 behaviour, reached deliberately rather than by regression.
    #: The row still says WHICH branch, so the loss of confirmation stays
    #: countable instead of looking like an engine that said yes.
    assert row[social_rows.DISMISSAL_WITHDREW] is True
    assert row[social_rows.DISMISSAL_BRANCH] == social_rows.DISMISSAL_BRANCH_UNCONFIGURED


@pytest.mark.asyncio
async def test_AN_ASKER_THAT_RAISES_WITHDRAWS_NOTHING_AND_COUNTS_UNDER_ITS_OWN_SITE(
    store,
):
    """The decision service falling over is not the addressing gate failing.

    The turn is still judged and still answered; what is lost is a withdrawal
    that may have been owed, which is why the slug is `turn.gate.dismissal`
    and not `turn.gate.addressing`.
    """
    swallowed: list[tuple[str, str]] = []
    def boom(text):
        raise RuntimeError("the decision service is down")

    stack = stack_for(store, ask=boom)
    stack._swallowed = lambda site, exc: swallowed.append((site, type(exc).__name__))

    out = await drive(stack, "be quiet")

    assert swallowed == [(bk.SWALLOWED_SITE_GATE_DISMISSAL, "RuntimeError")]
    assert out.admit is True, "the turn is still his"
    row = dismissal_rows(store)[-1]
    assert row[social_rows.DISMISSAL_FALLBACK] == "RuntimeError"
    #: 271: an unreachable engine WITHDRAWS (decision 106 (a)). The slug is
    #: still this site's, so "the decision service fell over" and "the
    #: addressing gate failed" stay two different counts -- that half of
    #: the 253 arm is unchanged and is what the first assertion holds.
    assert row[social_rows.DISMISSAL_WITHDREW] is True
    assert row[social_rows.DISMISSAL_BRANCH] == social_rows.DISMISSAL_BRANCH_UNREACHABLE
    assert stack.addressing.state == social_rows.ADDRESSING_CLOSED


@pytest.mark.asyncio
async def test_NO_DECISION_SERVICE_READS_AS_NOT_CONFIGURED_AND_NOT_AS_NO_ANSWER(store):
    """**THE LIVE CASE ON THIS BOX, AND THE DEFECT IT CAUGHT.**

    gx10-2 has no `~/.config/hexapod/brain.env` at all, so
    `DecisionClient.from_env` returns None and EVERY candidate here takes
    this branch. The first version of the wiring returned None for it, which
    the row recorded as `no_answer` -- the engine was asked and declined to
    speak -- when nothing had been asked. 158 already had the rule and the
    word: "a knob ON with no client must be a ROW with `fallback_reason:
    not_configured` and not a silent pass-through". Found by looking for the
    service before writing step 3's pre-registration, not by a test.
    """
    from brain.decision import client as dclient

    stack = stack_for(store, ask=lambda text: dclient.REASON_NOT_CONFIGURED)

    await drive(stack, "be quiet")

    row = dismissal_rows(store)[-1]
    assert row[social_rows.DISMISSAL_FALLBACK] == dclient.REASON_NOT_CONFIGURED
    assert row[social_rows.DISMISSAL_FALLBACK] != "no_answer"
    assert row[social_rows.DISMISSAL_VERDICT] is None
    assert row[social_rows.DISMISSAL_MS] is None, "never asked, so no latency"
    #: 271: withdraws, under the same branch as `not_bound` -- both are "no
    #: engine configured" -- while `fallback` keeps the two apart, which is
    #: the distinction 158's rule and this test's own docstring are about.
    assert row[social_rows.DISMISSAL_WITHDREW] is True
    assert row[social_rows.DISMISSAL_BRANCH] == social_rows.DISMISSAL_BRANCH_UNCONFIGURED


@pytest.mark.asyncio
async def test_THE_BRAINS_ASKER_SAYS_NOT_CONFIGURED_WITH_NO_CLIENT():
    """The producing side of the arm above, at `Brain._ask_dismissal`."""
    from brain.app import Brain
    from brain.decision import client as dclient

    brain = Brain.__new__(Brain)
    brain._decision_client = None
    assert Brain._ask_dismissal(brain, "be quiet") == dclient.REASON_NOT_CONFIGURED


@pytest.mark.asyncio
async def test_AN_ASKER_THAT_ANSWERS_NOTHING_IS_NO_ANSWER_AND_NOT_A_DENIAL(store):
    """A timeout, an HTTP error and a malformed reply all arrive as None. The
    row says `no_answer` and NOT `not_dismissal`: "the engine said no" and
    "the engine did not answer" are different facts about the same silence."""
    taken: list[tuple[str, float]] = []
    stack = stack_for(store, ask=lambda text: None)
    stack.bind(withdraw=lambda who, for_s: taken.append((who, for_s)))

    await drive(stack, "shut up")

    row = dismissal_rows(store)[-1]
    assert row[social_rows.DISMISSAL_VERDICT] is None
    assert row[social_rows.DISMISSAL_FALLBACK] == "no_answer"
    assert row[social_rows.DISMISSAL_MS] is not None, "it was asked, so it took time"
    #: **271, AND THIS IS THE BRANCH THE GATE HAD TO DECIDE POSITIVELY.**
    #: `consume` returns None here AND for `not_dismissal`; reading that
    #: None as "do not withdraw" would have reinstated 253's direction for
    #: every failure mode while the acting set made the change look done.
    assert row[social_rows.DISMISSAL_WITHDREW] is True
    assert row[social_rows.DISMISSAL_BRANCH] == social_rows.DISMISSAL_BRANCH_NO_ANSWER
    assert taken == [("id:Ryan", 1800.0)]


@pytest.mark.asyncio
async def test_A_TURN_WITH_NO_CANDIDATE_NEVER_REACHES_THE_ENGINE(store):
    """What bounds the cost to the phrase rate rather than the turn rate."""
    asked: list[str] = []
    stack = stack_for(store, ask=lambda text: asked.append(text) or None)

    await drive(stack, "what's the weather like")

    assert asked == []
    assert dismissal_rows(store) == [], "no candidate, no row"


@pytest.mark.asyncio
async def test_THE_ROW_CARRIES_A_LENGTH_AND_NEVER_THE_SENTENCE(store):
    """CLAUDE.md's privacy rule, and it matters more on this row than on any
    other in the layer: the sentences it samples are by construction the ones
    where he is telling the robot to go away."""
    text = "I'm busy right now, please leave me alone for a while"
    stack = stack_for(store, ask=lambda t: decision(q.DISMISSAL_YES, 0.99))

    await drive(stack, text)

    row = dismissal_rows(store)[-1]
    assert row[social_rows.DISMISSAL_CHARS] == len(text)
    assert set(row) - {"event", "ts"} == social_rows.DISMISSAL_ROW_KEYS
    blob = repr(row).lower()
    for word in ("busy", "alone", "please", "while"):
        assert word not in blob, f"{word!r} reached the row"


@pytest.mark.asyncio
async def test_THE_PRE_253_PATH_WITHDREW_ON_THE_PHRASE_ALONE(store):
    """**THE REVERSE-APPLY.** The same fixture with the confirmation bypassed
    -- which is exactly what the pre-253 code did, since `step_voice` closed
    on `dismissal_in(text)` with no second condition -- withdraws thirty
    minutes of this person's bids on a sentence nobody aimed at the robot.

    Driven at the state machine rather than through the gate, because the gate
    is where the confirmation now lives and the defect lived below it.
    """
    before = addr.step_wake(addr.closed(T0), who="id:Ryan", now=T0).state

    pre_253 = addr.step_voice(
        before, text="I'm busy Thursday, remind me", speaker="id:Ryan",
        names=("Reggie", "Reachy"), now=T0 + 1.0, roster="fresh",
        dismissal_confirmed=True,
    )
    post_253 = addr.step_voice(
        before, text="I'm busy Thursday, remind me", speaker="id:Ryan",
        names=("Reggie", "Reachy"), now=T0 + 1.0, roster="fresh",
    )

    assert pre_253.state.state == social_rows.ADDRESSING_CLOSED
    assert pre_253.transition.reason == social_rows.ADDRESSING_BY_DISMISSAL
    assert post_253.state.state == social_rows.ADDRESSING_OPEN
    assert post_253.transition is None


# ==========================================================================
# 255 step 3: the floor from a measured distribution, and what it is not
# ==========================================================================


def test_THE_DISMISSAL_FLOOR_COMES_FROM_THE_HELD_OUT_SET_AND_ERRS_UPWARD():
    """**THE FIRST FLOOR ON THIS SERVICE SET FROM A MEASURED DISTRIBUTION.**

    Every figure before it was 0.9 or 0.8, traced by results 255 §1.3 to
    results 157's labelled arm -- median margin 0.9953 on a BINARY question
    -- governing three- and four-option ones.

    f* is 0.47, the lowest value rejecting every false friend in gx10-1's
    held-out twenty. RYAN-DECISIONS 99, his words "sure, err toward talking
    is fine", sends the margin UP and never down, so the shipped floor is
    0.55: about four times f*'s margin over the one false friend that
    reaches a floor at all, and 4 of 10 held-out positives honoured where
    0.47 honours 7.
    """
    assert q.DEFAULT_MIN_P[q.DISMISSAL.kind] == 0.55
    assert q.DEFAULT_MIN_P[q.DISMISSAL.kind] > 0.47, "ruling 99: upward, never down"
    #: AND IT IS NOT INERT, which is the ceiling on erring upward: at 0.78
    #: and above no held-out positive acts and the question would join the
    #: three that are not usable. Erring toward talking past that point
    #: deletes the feature decision 98 asked for.
    assert q.DEFAULT_MIN_P[q.DISMISSAL.kind] < 0.78
    assert q.DISMISSAL.kind not in q.NOT_USABLE


def test_THE_FLOOR_THE_GATE_APPLIES_IS_THE_FLOOR_THAT_IS_DECLARED():
    """**IT WAS TWO NUMBERS THAT HAPPENED TO AGREE, AND STEP 3 SET THE ONE
    NOTHING READ.**

    `GateConfig.dismissal_min_p` held a literal 0.9 and `from_env` held
    another, while `questions.DEFAULT_MIN_P[DISMISSAL.kind]` -- the
    declaration, the figure results files cite and the one step 3 set from
    gx10-1's measured twenty -- had **no reader anywhere in `brain/src`**.
    So changing it changed nothing the robot does, and a reader looking up
    "the dismissal floor" would have found 0.55 while the gate applied 0.9.

    Caught by grepping for readers after changing the value, not by any
    test: the arithmetic was right, the comment was right, and the number
    was dead. The fault 255 exists to repair, committed inside the repair.
    """
    from brain.turn.gates import GateConfig

    declared = q.DEFAULT_MIN_P[q.DISMISSAL.kind]
    assert GateConfig().dismissal_min_p == declared, "the field default"
    assert GateConfig.from_env({}).dismissal_min_p == declared, "from_env"
    #: AND THE KNOB STILL WINS, so a floor can be moved without a deploy.
    assert GateConfig.from_env(
        {"BRAIN_GATE_DISMISSAL_MIN_P": "0.7"}).dismissal_min_p == 0.7

    #: **AND NOBODY SPELLS IT AGAIN.** Asserted by AST rather than by
    #: comparing two expressions, because a comparison would be a third
    #: spelling -- the same cure `GateConfig.addressing_openers` took.
    import ast
    import pathlib

    src = pathlib.Path(q.__file__).resolve().parents[2]
    literals = []
    for path in sorted(src.rglob("*.py")):
        tree = ast.parse(path.read_text(), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.keyword) or node.arg != "dismissal_min_p":
                continue
            if isinstance(node.value, ast.Constant):
                literals.append(f"{path.name}:{node.lineno}")
    assert literals == [], f"the gate's floor is spelled as a literal at {literals}"


def test_THE_FLOOR_IS_NOT_WHAT_REJECTS_MOST_OF_THE_FALSE_FRIENDS():
    """**READ FROM THE ARTEFACT, NOT FROM THE PROSE ABOUT IT.**

    `consume` gates on TWO independent mechanisms -- `clears(min_p)` and
    `chosen not in allowed` -- and for `dismissal` the acting set is the one
    doing the work: 9 of 10 false friends chose `not_dismissal` or
    `unclear`, which cannot act at any floor. Exactly one reaches a floor.

    So the floor's own contribution is 1 of 10 and 0.9 -> 0.47 -> 0.55 is
    not a tuning curve on the mechanism protecting him. This arm computes
    both figures from `bench/255/step2-run.json` so the claim in
    `DEFAULT_MIN_P`'s comment cannot drift from the data it describes.
    """
    import json
    import pathlib

    art = pathlib.Path(__file__).resolve().parents[2] / "bench/255/step2-run.json"
    rows = [r for r in json.loads(art.read_text())["records"]
            if r["kind"] == "dismissal" and r["repeat"] == 1]
    assert len(rows) == 20, len(rows)

    ff = [r for r in rows if r["class"] == "false_friend"]
    reach_floor = [r for r in ff if r["chosen_in_acting_set"]]
    assert len(ff) == 10
    assert len(reach_floor) == 1, "the comment says one; the artefact must agree"
    assert reach_floor[0]["top_p"] == pytest.approx(0.4424, abs=5e-5)

    floor = q.DEFAULT_MIN_P[q.DISMISSAL.kind]
    assert floor > reach_floor[0]["top_p"]
    honoured = [r for r in rows
                if r["class"] == "positive" and r["chosen_in_acting_set"]
                and r["top_p"] >= floor]
    assert len(honoured) == 4, "the comment's 4 of 10, recomputed"


def test_THE_THREE_UNUSABLE_QUESTIONS_SAY_WHY_AND_TWO_OF_THE_REASONS_DIFFER():
    """**ONE WORD OVER THREE SUBJECTS WOULD HAVE BEEN THE VACUOUS CLAUSE.**

    `worth` and `response` are not usable because their measured twenty
    shows no separating value. `addressed` is not usable because **there is
    no twenty at all** -- the shadow knob is unset on both boxes, so the
    question 255 step 1 wired has been asked by nobody.

    The denominator is the tell: two of those sentences can carry a figure
    and the third cannot carry any. Collapsing them would make "not usable"
    mean two different things in one map.
    """
    assert set(q.NOT_USABLE) == {q.WORTH.kind, q.RESPONSE.kind, q.ADDRESSED.kind}
    assert "flat" in q.NOT_USABLE[q.WORTH.kind]
    assert "false-friend class" in q.NOT_USABLE[q.RESPONSE.kind]
    #: **THE HANDLE CHANGED AND THE DISTINCTION DID NOT (255 §8.15).** This
    #: asserted `"never asked" in` the addressed reason, which pinned the
    #: words "the shadow knob is unset, so there is no distribution" -- a
    #: claim about the ENVIRONMENT in a constant that
    #: `/health.social.decision` copies verbatim and never reconciles against
    #: the counters beside it. The hour Ryan runs decision 100 that reason
    #: would have gone on saying the knob is unset while `asked` climbed.
    #:
    #: So the reason now names the DURABLE half, which is also the half that
    #: made it a different kind of reason in the first place: this question is
    #: unconsumed because nothing spends it (ruling 61), where the other two
    #: are unconsumable because their held-out sets show no separating floor.
    #: The live half -- whether it is being asked at all -- belongs to `asked`
    #: and `max_top_p`, which are read.
    assert "no consumer" in q.NOT_USABLE[q.ADDRESSED.kind]
    assert "ruling 61" in q.NOT_USABLE[q.ADDRESSED.kind]
    #: The two kinds of reason are still not interchangeable text: only one of
    #: them says nothing spends the answer, and only the other two speak about
    #: a measured set.
    spends = {k: ("no consumer" in v) for k, v in q.NOT_USABLE.items()}
    assert spends == {q.WORTH.kind: False, q.RESPONSE.kind: False,
                      q.ADDRESSED.kind: True}
    #: And NO reason asserts the state of a knob -- the rule that produced the
    #: change, pinned over the whole map in
    #: tests/rules/test_decision_inert.py as well.
    for reason in q.NOT_USABLE.values():
        assert "unset" not in reason.lower()
        assert "never asked" not in reason.lower()


def test_NOTHING_CONSUMES_A_QUESTION_RECORDED_NOT_USABLE():
    """Not usable means UNCONSUMED, not "given a high number".

    A floor set so high that nothing clears it looks identical in the rows
    to a question nobody wired, which is the state all four were in for nine
    days. The map is the fact; the number beside it is only something to
    compare against.
    """
    import ast
    import pathlib

    src = pathlib.Path(q.__file__).resolve().parents[2]
    spends = []
    for path in sorted(src.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(), filename=str(path))):
            if isinstance(node, ast.Call) and getattr(
                    node.func, "attr", getattr(node.func, "id", "")) == "consume":
                dump = ast.dump(node)
                for kind in ("WORTH", "RESPONSE", "ADDRESSED"):
                    if f"{kind}_" in dump or f"{kind}." in dump:
                        spends.append(f"{path.name}:{node.lineno} {kind}")
    assert spends == [], f"a not-usable question is being consumed: {spends}"
