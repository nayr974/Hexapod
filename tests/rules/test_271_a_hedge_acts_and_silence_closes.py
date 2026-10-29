"""271: a hedge on "be quiet" acts, and an OPEN conversation closes by silence.

Two of Ryan's rulings, answered in his own session on 2026-10-24 04:47Z.

**DECISION 106 (a)** -- *"only `not_dismissal` saves"*. 253 made the engine's
`dismissal` verdict the one thing that could silence the robot, so a hedge, a
denial, no answer, an unreachable service and no service configured all left
it talking. 261 then measured the cost on live rows: the engine hedged on
BOTH of Ryan's real dismissals and neither acted. The acting set flips, the
floor comes off the question, and five branches withdraw where one did.

**DECISION 104 (b)** -- his "Yes." to *"close 30 s after its last speech with
no reply, so it stops answering unaddressed speech sooner."* Before this an
OPEN conversation closed only on gaze decay, a departure, the mute or a
dismissal: say the name once and a silent room kept it answering unaddressed
speech indefinitely.

**DECISION 105** is a test and not a change: the robot still answers the
sentence that tells it to be quiet. It is pinned here so step 1 cannot drop
it, which is the only way that ruling could be lost -- nothing else in 271
touches `admit`.

The pre-fix reds each arm produces are named in its own docstring.
"""

from __future__ import annotations

import dataclasses

import pytest
from brain.decision import questions as q
from brain.social import addressing as addr
from brain.social import rows as social_rows

T0 = 1_000.0


def _opened(now: float = T0, *, spoke_at: float | None = None):
    """An OPEN conversation: he said the robot's name and it answered."""
    state = addr.step_voice(
        addr.closed(now), text="Reachy, are you there?",
        speaker="id:Ryan", names=("reachy",), now=now,
    ).state
    assert state.state == social_rows.ADDRESSING_OPEN, state
    if spoke_at is None:
        return state
    return addr.step_speech_ended(state, now=spoke_at).state


# --------------------------------------------------------------------------
# step 2 -- decision 104 (b): an OPEN conversation closes by its own silence
# --------------------------------------------------------------------------


def test_271_2_A_A_REPLY_AT_29_S_KEEPS_THE_CONVERSATION_OPEN():
    """The window is `REPLY_WINDOW_S` and the test is strictly inside it.

    This arm is GREEN pre-fix and post-fix, and it is here as the control
    for the one below: a change that closed an OPEN state too early would
    pass B and fail here, and only the pair distinguishes "closes by
    silence" from "closes".
    """
    state = _opened(spoke_at=T0)
    step = addr.step_tick(state, now=T0 + 29.0, best_f=None)

    assert step.transition is None
    assert step.state.state == social_rows.ADDRESSING_OPEN


def test_271_2_B_NO_REPLY_BY_30_S_CLOSES_IT_WITH_THE_NEW_REASON():
    """**RED ON THE PRE-271 CODE**, where an OPEN state had no silence close
    at all and this tick returned `transition is None`:

        AssertionError: assert None is not None

    `REPLY_WINDOW_S` exactly, not past it: `inside_window` is `<`, so the
    window is over AT 30.0 and a caller who sets 30 means 30.
    """
    state = _opened(spoke_at=T0)
    step = addr.step_tick(state, now=T0 + addr.REPLY_WINDOW_S, best_f=None)

    assert step.transition is not None
    assert step.transition.reason == social_rows.ADDRESSING_BY_UNANSWERED
    assert step.transition.frm == social_rows.ADDRESSING_OPEN
    assert step.transition.to == social_rows.ADDRESSING_CLOSED
    assert step.state.state == social_rows.ADDRESSING_CLOSED


def test_271_2_C_THE_NEW_REASON_IS_DECLARED_AND_IS_NOT_silence():
    """`silence` is the OPENING close and `unanswered` the OPEN one. They
    fire on the same quantity from two different states, and one word for
    both would make "how often did a named conversation time out"
    unanswerable from the rows -- which is the question 104 was asked to
    settle."""
    assert social_rows.ADDRESSING_BY_UNANSWERED in social_rows.ADDRESSING_REASONS
    assert social_rows.ADDRESSING_BY_UNANSWERED != social_rows.ADDRESSING_BY_SILENCE


def test_271_2_D_window_left_STAYS_OPENING_ONLY_AND_None_IS_NOT_ZERO():
    """The brief's constraint, and 228 step 1b's health-surface contract.

    The new close reads `inside_window`, which answers in ANY state; it does
    NOT widen `window_left`, which answers only for OPENING so that `None`
    ("the robot has not spoken") stays distinct from `0.0` ("the window ran
    out") on `/health`.
    """
    open_state = _opened(spoke_at=T0)
    assert open_state.window_left(T0 + 1.0) is None, "OPEN has no window_left"
    assert open_state.inside_window(T0 + 1.0) is True, "but it IS inside one"
    assert open_state.inside_window(T0 + addr.REPLY_WINDOW_S + 1.0) is False

    #: An OPENING state still answers, and still answers 0.0 rather than None
    #: once the window has run out.
    opening = addr.step_robot_spoke(addr.closed(T0), who="id:Ryan", now=T0).state
    assert opening.state == social_rows.ADDRESSING_OPENING
    assert opening.window_left(T0 + 1.0) == pytest.approx(addr.REPLY_WINDOW_S - 1.0)
    assert opening.window_left(T0 + addr.REPLY_WINDOW_S + 1.0) == 0.0


def test_271_2_E_A_CONVERSATION_THE_ROBOT_NEVER_ANSWERED_DOES_NOT_CLOSE():
    """`spoke_at is None` -- he spoke and the robot has not finished replying
    -- must not close: the window never ran, and closing on a window that
    never started would silence the robot mid-answer. This is the same guard
    decay carries and it is asserted separately because the two closes now
    have two conditions over one field."""
    state = _opened()
    assert state.spoke_at is None
    step = addr.step_tick(state, now=T0 + 9_999.0, best_f=None)

    assert step.transition is None
    assert step.state.state == social_rows.ADDRESSING_OPEN


def test_271_2_F_DECAY_KEEPS_ITS_OWN_REASON_AND_IS_STILL_REACHABLE():
    """**THE ORDERING ARM, AND IT IS THE ONE A WRONG BUILD PASSES EVERY
    OTHER TEST WITHOUT.**

    `unanswered`'s predicate is strictly weaker than decay's -- decay is the
    same elapsed window PLUS a gaze figure under the band. Placed above
    decay in `step_tick` it would make `ADDRESSING_BY_DECAY` unreachable for
    OPEN, the only state that can produce it, silently deleting a reason
    from step 6's publish read while every other arm here stayed green.

    Same state, same instant; the only difference is whether a gaze reading
    is present.
    """
    state = _opened(spoke_at=T0)
    now = T0 + addr.REPLY_WINDOW_S + 1.0

    decayed = addr.step_tick(state, now=now, best_f=0.0,
                             follow_f=social_rows.FOCUS_FOLLOW_F)
    unanswered = addr.step_tick(state, now=now, best_f=None)

    assert decayed.transition.reason == social_rows.ADDRESSING_BY_DECAY
    assert unanswered.transition.reason == social_rows.ADDRESSING_BY_UNANSWERED


def test_271_2_G_THE_MUTE_AND_A_DEPARTURE_STILL_OUTRANK_IT():
    """"One close per tick and the order is the precedence". The mute is
    Ryan's hand and a departure is a fact about the room; neither becomes
    `unanswered` just because the window also happens to have run out."""
    state = _opened(spoke_at=T0)
    now = T0 + addr.REPLY_WINDOW_S + 1.0

    muted = addr.step_tick(state, now=now, muted=True, best_f=None)
    assert muted.transition.reason == social_rows.ADDRESSING_BY_MUTE

    waiting = dataclasses.replace(state, absent_since=now - 31.0)
    gone = addr.step_tick(waiting, now=now, present=False, best_f=None)
    assert gone.transition.reason == social_rows.ADDRESSING_BY_DEPARTURE


def test_271_2_H_A_CLOSED_STATE_IS_STILL_A_NO_OP():
    """The tick runs at the tick rate, so the cheapest path must stay free of
    rows. A second `unanswered` for a conversation already closed would be a
    row per tick for ever."""
    closed = addr.step_tick(_opened(spoke_at=T0),
                            now=T0 + 99.0, best_f=None).state
    again = addr.step_tick(closed, now=T0 + 199.0, best_f=None)

    assert again.transition is None
    assert again.why == social_rows.ADDRESSING_WHY_CLOSED


# --------------------------------------------------------------------------
# step 3 -- decision 105: the robot still answers the dismissal
# --------------------------------------------------------------------------


def test_271_3_THE_SENTENCE_THAT_SILENCES_THE_ROBOT_IS_STILL_ANSWERED():
    """**DECISION 105 (a), his "Yes.", pinned so step 1 cannot drop it.**

    228's design is that the dismissal is HIS turn and belongs in his
    transcript, so the robot answers it ("Okay.") and what the close buys is
    the withdrawal, not a deletion. 271 widens what counts as a dismissal
    fivefold, and every one of those paths runs through this same `_close`
    -- so if `admit` were ever flipped, it would be flipped for all five at
    once and this is the only arm that would say so.
    """
    step = addr.step_voice(
        _opened(), text="be quiet", speaker="id:Ryan", names=("reachy",),
        now=T0, dismissal_confirmed=True,
    )

    assert step.transition.reason == social_rows.ADDRESSING_BY_DISMISSAL
    assert step.state.state == social_rows.ADDRESSING_CLOSED
    assert step.admit is True, "decision 105 (a): the robot still answers it"


# --------------------------------------------------------------------------
# step 1 -- the branch vocabulary is closed and enumerated
# --------------------------------------------------------------------------


def test_271_1_THE_FIVE_WITHDRAWING_BRANCHES_ARE_DECLARED_ONCE():
    """The brief: "a constant list the test enumerates".

    Five words for five situations that 253 could not tell apart, because it
    had one outcome for all of them. `verdict` speaks only for the two where
    an answer arrived; without this key a row with `verdict` NULL and
    `withdrew` true would be three distinct facts wearing one shape -- the
    engine answered nothing, the engine was unreachable, no engine was
    configured -- and the first is a model problem while the third is a
    deployment one.
    """
    assert social_rows.DISMISSAL_BRANCHES == (
        "confirmed", "hedge", "no_answer", "unreachable", "unconfigured",
    )
    assert len(set(social_rows.DISMISSAL_BRANCHES)) == 5
    assert social_rows.DISMISSAL_BRANCH in social_rows.DISMISSAL_ROW_KEYS


def test_271_1_THE_ACTING_SET_AND_THE_BRANCHES_COVER_THE_SAME_GROUND():
    """The two halves of 106 (a) must not drift: every ANSWER that acts has a
    branch word, and the one answer that saves has none.

    `confirmed` and `hedge` are the two members of `DISMISSAL_WITHDRAWING`;
    the other three branches are situations in which there is no answer to
    be in a set at all, which is why they live at the gate and not here.
    """
    answered = {social_rows.DISMISSAL_BRANCH_CONFIRMED,
                social_rows.DISMISSAL_BRANCH_HEDGE}
    assert len(q.DISMISSAL_WITHDRAWING) == len(answered)
    unanswered_branches = set(social_rows.DISMISSAL_BRANCHES) - answered
    assert unanswered_branches == {"no_answer", "unreachable", "unconfigured"}
