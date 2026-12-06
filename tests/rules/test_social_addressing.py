"""TASK 228: the addressing state -- answered when addressed, overheard otherwise.

Design 3.2 and 3.3. Brief 228 step 5 asks for the state machine driven through
EVERY transition from writer-built rows, the row per transition, the
restart-to-CLOSED, and -- by reverse-apply -- the pre-fix gate admitting an
overheard utterance in a solo room, "the live behaviour his ask is about".

WHY THE PURE ARMS OUTNUMBER THE WIRED ONES. The state machine is a pure
function of facts the gate reads, so every transition is reachable without a
store, a clock or an engine; the wired arms then prove the GATE reads the right
facts and writes what came back. That split is deliberate: a suite that can
only reach a transition through `RunEngine.submit` tests the engine on every
arm and the transition on none of them.

THE REVERSE-APPLY ARM IS THE ONE THAT MATTERS MOST (`test_THE_PRE_228_GATE_...`):
it drives the SAME fixture with `addressing_mode=off` and asserts the robot
answers an utterance nobody addressed to it, which is what the live robot does
today and what Ryan asked to have stopped. A fix's test reproduces the defect
on the pre-fix code; a mutant-against-tests audit would only show that a
regression is caught (CLAUDE.md, 2026-10-03).
"""

from __future__ import annotations

import dataclasses

import pytest
from brain.social import addressing as addr
from brain.social import rows as social_rows
from brain.store import Store
from brain.turn import Admission, ManualClock, RunEngine, Turn
from brain.turn.gates import (
    MODE_ENFORCE,
    MODE_OFF,
    MODE_SHADOW,
    GateConfig,
    GateStack,
)

#: The LIVE wake list plus the token opener 1 adds. `DEFAULT_WAKE_NAMES` is
#: ("Reggie", "Reachy") and `BRAIN_WAKE_NAMES` can override it, so the fixtures
#: carry Reggie -- the name that IS live and that brief 228's own prose never
#: mentioned (its 08:32Z amendment (c)).
NAMES = ("Reggie", "Reachy", social_rows.ADDRESSING_ROBOT_TOKEN)

T0 = 1_000.0


def closed() -> addr.Addressing:
    return addr.closed(T0)


def opened(who: str = "id:Ryan", *, now: float = T0,
           spoke_at: float | None = None) -> addr.Addressing:
    """OPEN, reached BY THE PRODUCTION PATH (opener 3's touch), never assigned.

    `spoke_at` goes on through `step_robot_spoke` for the same reason the
    state does -- 260 makes `decay` and `departure` depend on it, and an arm
    that assigned the stamp would be testing the assignment. None is an OPEN
    conversation the robot has not spoken in, which after 260 is a state
    where neither of those two closes anything.

    171's lesson: a fixture that assigns the state it wants sits wherever the
    assignment puts it, and the first predicate change moves every arm built
    that way. `step_wake` is the entry point a touch takes.
    """
    state = addr.step_wake(addr.closed(now), who=who, now=now).state
    if spoke_at is None:
        return state
    return addr.step_robot_spoke(state, who=who, now=spoke_at).state


def opening(
    who: str = "id:Ryan", *, now: float = T0, spoke_at: float | None = None
) -> addr.Addressing:
    step = addr.step_arrival(addr.closed(now), who=who, now=now)
    if spoke_at is None:
        return step.state
    return addr.step_robot_spoke(step.state, who=who, now=spoke_at).state


def say(state, text, *, now=T0 + 1.0, speaker="id:Ryan", roster="fresh", in_flight=False,
        dismissal_confirmed=False):
    return addr.step_voice(
        state, text=text, speaker=speaker, names=NAMES, now=now,
        roster=roster, in_flight=in_flight,
        #: TASK 253: DEFAULTS FALSE, which is the point -- every arm written
        #: before 253 keeps driving an unconfirmed sentence, and the seven
        #: phrase arms had to be changed by hand to keep passing. A default of
        #: True would have let the whole file go on asserting the pre-253
        #: behaviour without anybody noticing the gate had been added.
        dismissal_confirmed=dismissal_confirmed,
    )


# --------------------------------------------------------------------------
# CLOSED: the room's talk is overheard
# --------------------------------------------------------------------------


def test_A_CLOSED_CONVERSATION_OVERHEARS_THE_ROOM_AND_ANSWERS_NOTHING():
    """The headline. 97.2 percent of gated utterances cleared the solo bypass
    in the census week; this is what they do now."""
    step = say(closed(), "did you see the game last night")

    assert step.admit is False
    assert step.overhear is True
    assert step.why == social_rows.ADDRESSING_WHY_OVERHEARD
    assert step.state.state == social_rows.ADDRESSING_CLOSED
    assert step.state.overheard == 1
    #: NO TRANSITION ROW. An overheard utterance changes no state, and a row
    #: per overheard turn would make the ledger a sampler of the room.
    assert step.transition is None


def test_THE_OVERHEARD_COUNT_IS_CARRIED_TO_THE_OPEN_THAT_CLEARS_IT():
    """The console badge's number: "what did it miss while it was closed"."""
    state = closed()
    for n in range(3):
        state = say(state, f"room talk {n}").state
    assert state.overheard == 3

    step = say(state, "reggie what time is it")
    assert step.transition is not None
    assert step.transition.overheard == 3, "the count rides the transition"
    assert step.state.overheard == 0, "and the state starts the conversation clean"


# --------------------------------------------------------------------------
# opener 1: the name, in every spelling, with its token on the row
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text,token",
    [
        ("reggie are you there", "reggie"),
        ("Reggie, hello", "reggie"),
        ("hey reachy what time is it", "reachy"),
        ("REACHY!", "reachy"),
        ("robot, stop the music", "robot"),
        ("hey robot", "robot"),
    ],
)
def test_OPENER_1_OPENS_ON_THE_NAME_AND_PUTS_ITS_TOKEN_ON_THE_ROW(text, token):
    """Opener 1 is the live list PLUS `robot`, and WHICH one is on the row.

    The token is not decoration. The census put `\\brobot\\b` in 48 of 492 of
    his turns against the name's 11, so opener 1 is a 5.4x widening of what
    opens a conversation, and a boolean `name_hit` would have made the two
    unreadable apart for ever after (brief 228's 08:45Z amendment, point 5b).
    """
    step = say(closed(), text)

    assert step.admit is True
    assert step.state.state == social_rows.ADDRESSING_OPEN
    assert step.state.token == token
    assert step.transition.reason == social_rows.ADDRESSING_BY_NAME
    assert step.transition.token == token


@pytest.mark.parametrize("text", ["that was preachy", "reachyness is a word now",
                                  "the robotic arm", "robotics class"])
def test_OPENER_1_DOES_NOT_HIT_INSIDE_A_LONGER_WORD(text):
    """`floor.py:72-73`'s rule, which the gate's own pattern carries: "'preachy'
    and 'reachyness' must NOT hit". `robotic` is the same rule on the new
    token, and it is the one the brief names."""
    step = say(closed(), text)

    assert step.admit is False, text
    assert step.overhear is True
    assert step.state.state == social_rows.ADDRESSING_CLOSED


def test_THE_NAME_OPENS_FROM_ANY_STATE_AND_NEVER_FROM_A_SECOND_SPELLING():
    """One pattern, the gate's own, so a name added to `BRAIN_WAKE_NAMES`
    reaches this module with no edit."""
    assert addr.name_token("hi reggie", NAMES) == "reggie"
    assert addr.name_token("hi reggie", ()) is None, "no names, no hits, no raise"
    #: From OPENING the name still opens, and the reason is `name` rather than
    #: `reply`: he addressed it, which is a stronger fact than the window.
    step = say(opening(), "reachy yes")
    assert step.transition.reason == social_rows.ADDRESSING_BY_NAME


# --------------------------------------------------------------------------
# opener 2: the arrival. opener 3: the touch and the console
# --------------------------------------------------------------------------


def test_OPENER_2_TAKES_ITS_PERSON_FROM_THE_WAKE_AND_NOT_FROM_THE_TURN():
    """The arrival greeting reaches the engine as `presence.turn_for` with
    `via=None`, so `turns.source` is NULL for it -- one of the three robot
    paths that read identically to "a person on an unrecognised channel"
    (brief 163). A state machine that took `who` from that turn would open
    with nobody, which is why `step_arrival` takes it as an argument."""
    step = addr.step_arrival(closed(), who="id:Ryan", now=T0)

    assert step.state.state == social_rows.ADDRESSING_OPENING
    assert step.state.who == "id:Ryan"
    assert step.transition.reason == social_rows.ADDRESSING_BY_ARRIVAL
    assert step.transition.who == "id:Ryan"


def test_OPENER_3_IS_OPEN_FOR_A_TOUCH_AND_OPENING_WHEN_THE_ROBOT_GOES_FIRST():
    """The brief's own fork: "OPEN with the person present, or OPENING if the
    robot speaks first"."""
    touch = addr.step_wake(closed(), who="id:Ryan", now=T0)
    assert touch.state.state == social_rows.ADDRESSING_OPEN

    console = addr.step_wake(closed(), who="id:Ryan", now=T0, speaks_first=True)
    assert console.state.state == social_rows.ADDRESSING_OPENING
    assert console.transition.reason == social_rows.ADDRESSING_BY_WAKE


def test_OPENER_4_IS_DECLARED_AND_UNREACHABLE_UNTIL_STEP_3_WIRES_IT():
    """**A rule that cannot be exercised yet is recorded as untested, not as
    implemented** (CLAUDE.md). `addressed` is opener 4, the no-name opener,
    ON by Ryan's word and built in step 3; its word is declared now so step
    1's vocabulary is complete rather than growing under a reader.

    THIS ARM GOES RED WHEN STEP 3 LANDS, by design: the landing that makes
    opener 4 reachable is the landing that must delete this assertion and
    replace it with the gaze arms the brief asks for.
    """
    assert social_rows.ADDRESSING_BY_ADDRESSED in social_rows.ADDRESSING_REASONS
    produced = set()
    for text in ("room talk", "reggie hello", "not now"):
        for state in (closed(), opened(), opening()):
            step = say(state, text)
            if step.transition is not None:
                produced.add(step.transition.reason)
    assert social_rows.ADDRESSING_BY_ADDRESSED not in produced


# --------------------------------------------------------------------------
# the reply window (step 4's base) and the silence that closes it
# --------------------------------------------------------------------------


def test_A_REPLY_INSIDE_THE_WINDOW_TURNS_AN_OPENING_INTO_A_CONVERSATION():
    """RYAN-DECISIONS 94: "a 20 second reply window instead of 12"."""
    state = opening(spoke_at=T0)
    assert state.window_left(T0) == pytest.approx(addr.REPLY_WINDOW_S)

    step = say(state, "yes I did", now=T0 + 19.0)
    assert step.state.state == social_rows.ADDRESSING_OPEN
    assert step.transition.reason == social_rows.ADDRESSING_BY_REPLY


def test_PAST_THE_WINDOW_THE_OPENING_CLOSES_ON_SILENCE_AND_THE_LINE_IS_OVERHEARD():
    """The close is `silence` -- the robot spoke and nobody replied in time --
    and the late utterance is then judged against CLOSED. Two facts, so two
    steps, which is why the window's end does not quietly answer a sentence
    that was not for the robot."""
    #: 260 / DECISION 103 and 296: the offsets are the WINDOW's and no
    #: longer literals. A turn inside it is a reply; one a second past it is
    #: this arm's late sentence. 296 took the window from 30.0 s to a floor
    #: derived from his measured reply gaps, and a literal 31.0 here stopped
    #: being past anything.
    step = say(opening(spoke_at=T0), "...and then he left",
               now=T0 + addr.REPLY_WINDOW_S + 1.0)

    assert step.transition.reason == social_rows.ADDRESSING_BY_SILENCE
    assert step.state.state == social_rows.ADDRESSING_CLOSED
    assert step.admit is False and step.overhear is True


def test_THE_WINDOW_IS_NONE_AND_NOT_ZERO_WHEN_THE_ROBOT_HAS_NOT_SPOKEN():
    """A blank must not collapse two causes: None means nothing is being
    waited for, 0.0 means the wait ran out. An OPENING with no `spoke_at`
    cannot time out, so an arrival the robot never got to greet does not
    close itself on a window that never started."""
    assert opening().window_left(T0 + 10_000.0) is None
    assert opened().window_left(T0) is None, "an OPEN conversation has no window"
    #: 260 / DECISION 103, 296: 25 s in, the window has the rest of itself
    #: left; a second past it, 0.0. The `None`-is-not-`0.0` contract this arm
    #: exists for is untouched -- only the figure moved, twice now, which is
    #: why it is read from the constant and compared with `approx` (94.344 is
    #: not exact in binary and 30.0 was).
    assert opening(spoke_at=T0).window_left(T0 + 25.0) == pytest.approx(
        addr.REPLY_WINDOW_S - 25.0)
    assert opening(spoke_at=T0).window_left(
        T0 + addr.REPLY_WINDOW_S + 1.0) == 0.0

    quiet = addr.step_tick(opening(), now=T0 + 10_000.0, present=True)
    assert quiet.state.state == social_rows.ADDRESSING_OPENING
    assert quiet.transition is None


def test_A_ROBOT_UTTERANCE_INSIDE_AN_OPEN_CONVERSATION_CHANGES_NOTHING():
    """The brief's own line, and the reason it is here: `step_robot_spoke`
    re-stamps the window's base so step 4 has one, and writes no row."""
    step = addr.step_robot_spoke(opened(), who="id:Ryan", now=T0 + 5.0)

    assert step.state.state == social_rows.ADDRESSING_OPEN
    assert step.state.spoke_at == T0 + 5.0
    assert step.transition is None


def test_A_REMARK_FROM_CLOSED_OPENS_A_WINDOW_OF_ITS_OWN():
    step = addr.step_robot_spoke(closed(), who="id:Ryan", now=T0)

    assert step.state.state == social_rows.ADDRESSING_OPENING
    assert step.transition.reason == social_rows.ADDRESSING_BY_REMARK
    assert step.state.window_left(T0 + 1.0) == pytest.approx(addr.REPLY_WINDOW_S - 1.0)


# --------------------------------------------------------------------------
# the dismissal, in the live phrases and not the brief's
# --------------------------------------------------------------------------


@pytest.mark.parametrize("phrase", ["be quiet", "not now", "shut up", "hush",
                                    "quiet down", "leave me alone", "stop talking"])
def test_EACH_LIVE_DISMISSAL_PHRASE_CLOSES_AN_OPEN_CONVERSATION(phrase):
    """The live seven, driven through the real `DISMISSAL_CANDIDATE_RE` rather
    than a list typed here -- which is the fault that found them: brief 228's
    prose named five phrases as if they existed and only ONE is on both lists.

    TASK 253: each is now driven CONFIRMED, because a phrase alone no longer
    closes anything. The unconfirmed half of the same seven is the arm below.
    """
    step = say(opened(), f"{phrase} please", dismissal_confirmed=True)

    assert step.transition.reason == social_rows.ADDRESSING_BY_DISMISSAL
    assert step.state.state == social_rows.ADDRESSING_CLOSED
    #: ADMITTED, DELIBERATELY: the utterance that dismissed the robot is his
    #: turn and belongs in his transcript. What it buys is the withdrawal.
    assert step.admit is True


@pytest.mark.parametrize("phrase", ["quiet", "stop", "later"])
def test_THE_PHRASES_THE_BRIEF_INVENTED_ARE_STILL_NOT_EVEN_CANDIDATES(phrase):
    """Three of brief 228's four invented phrases are on NEITHER list.

    "I'm busy" was the fourth and RYAN-DECISIONS 98 added it -- to the
    CANDIDATE list only, which is the arm below. Bare `stop` is still absent,
    so "stop the music" cannot even be asked about, and that is deliberate:
    the cheapest way to not silence the robot wrongly is to not raise the
    candidate at all.
    """
    assert addr.dismissal_candidate_in(phrase) is None, phrase
    step = say(opened(), phrase, dismissal_confirmed=True)
    assert step.state.state == social_rows.ADDRESSING_OPEN, "still talking"
    assert step.transition is None, "a confirmation cannot invent a candidate"


@pytest.mark.parametrize("phrase", ["be quiet", "not now", "shut up", "hush",
                                    "quiet down", "leave me alone",
                                    "stop talking", "I'm busy"])
def test_THE_SAME_PHRASE_UNCONFIRMED_CLOSES_NOTHING(phrase):
    """**THE REVERSE-APPLY, AND IT IS THE WHOLE OF 253 IN ONE ARM.** Every one
    of these closed the conversation and withdrew the person's bids before
    this landing, on the regex alone. RYAN-DECISIONS 98, his words: "I'm
    worried these words / phrases will get caught out of turn. Can we use the
    decision engine to decide if the given sentance is telling the robot to
    silence?" Unconfirmed, each is now an ordinary utterance.
    """
    assert addr.dismissal_candidate_in(f"{phrase} please") is not None
    step = say(opened(), f"{phrase} please")
    assert step.state.state == social_rows.ADDRESSING_OPEN
    assert step.transition is None


def test_IM_BUSY_IS_A_CANDIDATE_AND_IS_ON_NEITHER_OF_THE_OTHER_TWO_READERS():
    """RYAN-DECISIONS 98's phrase, and the three readers it does NOT reach.

    `TOLD_SILENT_RE` has two readers besides this module --
    `mind_loop.route_effects.capture_told_silent`, which stamps a GLOBAL
    `told_silent_at` with no person in it, and `social.decide`'s sibling flag,
    which decides nothing. Neither is behind 253's confirmation, so widening
    the SHARED regex would have put "I'm busy Thursday, remind me" into the
    global damper at a site the decision engine never sees -- the very thing
    98 asks to prevent. Both regexes are built from one tuple, so the seven
    still have one declaration.
    """
    from mind.route import DISMISSAL_CANDIDATE_PHRASES, TOLD_SILENT_PHRASES, TOLD_SILENT_RE

    assert addr.dismissal_candidate_in("I'm busy") is not None
    assert TOLD_SILENT_RE.search("I'm busy") is None
    assert set(DISMISSAL_CANDIDATE_PHRASES) - set(TOLD_SILENT_PHRASES) == {"i'?m busy"}
    #: The seven are a PREFIX of the candidates, so an index read off either
    #: list means the same phrase.
    assert DISMISSAL_CANDIDATE_PHRASES[:len(TOLD_SILENT_PHRASES)] == TOLD_SILENT_PHRASES


def test_THE_WITHDRAWAL_IS_THIRTY_MINUTES_AND_THE_MOMENT_OWNS_IT():
    """RYAN-DECISIONS 94 said fifteen; 98 amended it on 2026-10-22, his words:
    "let's make it not 15 minutes, let's make it 30 minutes". The owner is
    `Moment.withdraw(who, for_s=)`, which had no production caller at all
    before 228 step 1 -- so the `withdrawn` openness, one of design 3.3's five
    states, was unreachable in production until then.

    Doubling it is why the confirmation lands in the same change: a wrong
    answer now costs him half an hour of a robot that will not answer.
    """
    from brain.social.moment import Moment

    assert addr.WITHDRAW_S == 1800.0
    assert hasattr(Moment, "withdraw")


# --------------------------------------------------------------------------
# the closes nothing says out loud
# --------------------------------------------------------------------------


def test_THE_ENGAGED_BAND_ENDING_CLOSES_THE_CONVERSATION():
    """`decay`: F under `FOCUS_FOLLOW_F`, the moment's own figure and its own
    edge, both PASSED IN so this module holds no fourth spelling of rules 5's
    ladder (242's reason for `ID_RUNG_PREFIX`)."""
    #: 260 / DECISION 103 ("gaze dropping should only matter after this
    #: duration"): decay needs the robot's speech to have been over for the
    #: WHOLE window, so `now` is one second past it -- read from the
    #: constant, since 296 moved it.
    step = addr.step_tick(opened(spoke_at=T0),
                          now=T0 + addr.REPLY_WINDOW_S + 1.0,
                          best_f=social_rows.FOCUS_FOLLOW_F - 0.01,
                          follow_f=social_rows.FOCUS_FOLLOW_F)

    assert step.transition.reason == social_rows.ADDRESSING_BY_DECAY
    assert step.state.state == social_rows.ADDRESSING_CLOSED


def test_A_LEVEL_AT_THE_EDGE_IS_STILL_ENGAGED_AND_AN_ABSENT_ONE_CLOSES_NOTHING():
    """The edge is `>=` at `band()` and must stay `>=` here, or a credit of
    exactly `FOCUS_FOLLOW_F` -- which `FOCUS_LOOK_FULL` is -- would close the
    conversation it just opened. And `best_f is None` is NOT a low level: an
    absent reading closes nothing, because the roster being unreadable is the
    one thing that must never mute the robot."""
    at_edge = addr.step_tick(opened(), now=T0 + 1.0,
                             best_f=social_rows.FOCUS_FOLLOW_F,
                             follow_f=social_rows.FOCUS_FOLLOW_F)
    assert at_edge.state.state == social_rows.ADDRESSING_OPEN
    assert at_edge.transition is None

    blind = addr.step_tick(opened(), now=T0 + 1.0, best_f=None,
                           follow_f=social_rows.FOCUS_FOLLOW_F)
    assert blind.state.state == social_rows.ADDRESSING_OPEN


def test_THE_MUTE_AND_THE_DEPARTURE_EACH_CLOSE_UNDER_THEIR_OWN_NAME():
    """Five close reasons because step 6's publish read is "closes by reason",
    and a sixth cause arriving as a blank would be unreadable."""
    muted = addr.step_tick(opened(), now=T0 + 1.0, muted=True)
    assert muted.transition.reason == social_rows.ADDRESSING_BY_MUTE

    #: **260'S AMENDMENT: ONE ABSENT TICK IS A DETECTION GAP, NOT A
    #: DEPARTURE.** Two of Ryan's three overheard turns on 2026-10-23 followed
    #: a departure taken 7 ms after a `person.leave` for a track that re-keyed
    #: 13.5 s later (results 259 §3.2). So the first absent tick only starts
    #: the clock, and the close needs `REPLY_WINDOW_S` of continuous absence.
    starting = addr.step_tick(opened(), now=T0 + 1.0, present=False)
    assert starting.transition is None, "one absent tick closes nothing"
    assert starting.state.absent_since == T0 + 1.0

    gone = addr.step_tick(starting.state, now=T0 + 32.0, present=False)
    assert gone.transition.reason == social_rows.ADDRESSING_BY_DEPARTURE

    #: THE ORDER IS THE PRECEDENCE: his hand outranks the room's reading.
    #: And the mute still outranks a departure that IS due -- Ryan's hand is
    #: not noisy, so 260 left it immediate and before the absence clock.
    both = addr.step_tick(starting.state, now=T0 + 32.0, present=False,
                          muted=True)
    assert both.transition.reason == social_rows.ADDRESSING_BY_MUTE


def test_A_TICK_ON_A_CLOSED_STATE_IS_A_NO_OP_WITH_NO_ROW():
    """Which is what makes it safe to call every tick."""
    step = addr.step_tick(closed(), now=T0 + 10_000.0, best_f=0.0,
                          follow_f=social_rows.FOCUS_FOLLOW_F, present=False, muted=True)

    assert step.transition is None
    assert step.state.state == social_rows.ADDRESSING_CLOSED


# --------------------------------------------------------------------------
# 260: THE WINDOW RUNS FROM THE END OF THE ROBOT'S SPEECH
#
# RYAN-DECISIONS 103, his words: "I think this is too agressive let's up this
# to 30 seconds after the robot has last finished speaking (important that
# it's after the robot finishes speaking, not when it starts speaking), and
# gaze dropping should only matter after this duration".
#
# The five arms the brief asks for, (a) to (e). Four of them FAIL ON THE
# PRE-FIX CODE and the failure each one takes is quoted VERBATIM in its
# docstring, because an arm that passes both ways pins nothing. The tree they
# were run against is fabf2d0d, this change's parent -- NOT the 929d42cc the
# brief names, which is what the planning session read.
#
# (b) is the exception and says so: it passes before and after, and exists so
# that (a) cannot be satisfied by deleting the decay close altogether.
# Reproduced with the parent checked out into a detached worktree and
# PYTHONPATH pointed at ITS `brain/src`; without that the editable install
# resolves `brain` to the working tree and all five arms pass vacuously.
# That near-miss is in the results file.)
# --------------------------------------------------------------------------


def test_260a_GAZE_DROPPING_INSIDE_THE_WINDOW_CLOSES_NOTHING():
    """(a) OPEN, the robot finished speaking 10 s ago, his gaze is under the
    follow edge: **nothing closes.** He is being given 30 s to answer and
    looking away during them is not a refusal -- it is what a person does
    while thinking.

    PRE-FIX, on fabf2d0d: `decay` had no regard for when the robot last
    spoke, so this closed the conversation on the tick --

        AssertionError: inside the window, decay closes nothing
        assert Transition(frm='open', to='closed', reason='decay',
                          who='id:Ryan', ...) is None
    """
    step = addr.step_tick(opened(spoke_at=T0), now=T0 + 10.0,
                          best_f=social_rows.FOCUS_FOLLOW_F - 0.01,
                          follow_f=social_rows.FOCUS_FOLLOW_F)

    assert step.transition is None, "inside the window, decay closes nothing"
    assert step.state.state == social_rows.ADDRESSING_OPEN


def test_260b_GAZE_DROPPING_PAST_THE_WINDOW_IS_STILL_A_DECAY():
    """(b) The same room one second past the window: `decay` closes it.

    **THE ONE ARM OF THE FIVE THAT PASSES ON THE PRE-FIX TREE TOO**, and it
    is here for exactly that reason: the window DELAYS the decay, it does not
    remove it -- 103 says gaze dropping "should only matter after this
    duration", not that it stops mattering -- and (a) on its own would be
    satisfied by deleting the decay close altogether.
    """
    step = addr.step_tick(opened(spoke_at=T0),
                          now=T0 + addr.REPLY_WINDOW_S + 1.0,
                          best_f=social_rows.FOCUS_FOLLOW_F - 0.01,
                          follow_f=social_rows.FOCUS_FOLLOW_F)

    assert step.transition.reason == social_rows.ADDRESSING_BY_DECAY
    assert step.state.state == social_rows.ADDRESSING_CLOSED


def test_260c_HIS_TURN_25_S_AFTER_A_TEN_SECOND_SENTENCE_IS_A_REPLY():
    """(c) The brief's own scenario, and the one results 259 measured. The
    robot STARTS at T0, FINISHES at T0+10, and he answers at T0+35 -- 25 s
    after the sound in the room stopped, which is inside any reading of
    "30 seconds after the robot has last finished speaking".

    PRE-FIX, TWICE OVER: the base was the start (T0) and the window was 20 s,
    so T0+35 was 15 s past a window that had expired at T0+20. The turn
    closed the OPENING by `silence` and was OVERHEARD -- exactly the shape of
    the three turns brief 259 found. On fabf2d0d, with the re-stamp line
    dropped because `step_speech_ended` does not exist there --

        AssertionError: assert 'silence' == 'reply'

    The end stamp goes on through `step_speech_ended`, never by assignment:
    the arm is about the production path putting it there.
    """
    started = opening(spoke_at=T0)
    assert started.spoke_at == T0, "the occasion is the provisional base"

    finished = addr.step_speech_ended(started, now=T0 + 10.0).state
    assert finished.spoke_at == T0 + 10.0, "and the end of speech re-stamps it"
    assert finished.state == social_rows.ADDRESSING_OPENING

    step = say(finished, "sorry, say that again", now=T0 + 35.0)

    assert step.transition.reason == social_rows.ADDRESSING_BY_REPLY
    assert step.state.state == social_rows.ADDRESSING_OPEN
    assert step.admit is True and step.overhear is False


def test_260d_AN_OPEN_CONVERSATION_THE_ROBOT_HAS_NOT_SPOKEN_IN_DECAYS_NOTHING():
    """(d) OPEN with `spoke_at` None -- he spoke and the robot has not
    finished answering yet -- and a gaze under the edge. **Nothing closes.**

    `spoke_at` None is an ABSENT base, not a base of zero, and the direction
    an absence falls is the direction this whole layer falls: the failure
    that leaves the robot listening is the one he can correct by saying
    something (RYAN-DECISIONS 98's reasoning).

    PRE-FIX, on fabf2d0d: `decay` read `best_f` alone, so the stamp being
    absent changed nothing --

        AssertionError: assert Transition(frm='open', to='closed',
                                          reason='decay', ...) is None
    """
    state = opened()
    assert state.spoke_at is None

    step = addr.step_tick(state, now=T0 + 10_000.0,
                          best_f=social_rows.FOCUS_FOLLOW_F - 0.01,
                          follow_f=social_rows.FOCUS_FOLLOW_F)

    assert step.transition is None
    assert step.state.state == social_rows.ADDRESSING_OPEN


def test_260e_A_DETECTION_GAP_IS_NOT_A_DEPARTURE_AND_A_REAL_ABSENCE_IS():
    """(e) The amendment's arm. One absent tick followed by a present one
    closes nothing and leaves NO clock behind; 31 s of continuous absence is
    a departure.

    THE MEASURED FAULT: two of Ryan's three overheard turns on 2026-10-23
    followed a `departure` taken 7 ms after a `person.leave` for a track that
    re-keyed 13.5 s later -- nine leaves and twelve re-key enters for one
    track in fifteen minutes (results 259 Section 3.2). He never left.

    PRE-FIX, on fabf2d0d: `step_tick` closed on `not present` with no
    hysteresis at all, so the first line of this arm is where it goes --

        AssertionError: one absent tick is a detection gap
        assert Transition(frm='open', to='closed', reason='departure',
                          who='id:Ryan', ...) is None
    """
    #: Past the window on purpose: the hysteresis has to be the thing doing
    #: the work here, not the window gate that also guards this branch.
    gap = addr.step_tick(opened(spoke_at=T0), now=T0 + 100.0, present=False)
    assert gap.transition is None, "one absent tick is a detection gap"
    assert gap.state.absent_since == T0 + 100.0

    #: **271 MOVED THIS LEG'S STATE AND NOT ITS SUBJECT.** Decision 104 (b)
    #: closes an OPEN conversation whose reply window has run out, on any
    #: tick -- so with `spoke_at=T0` still 113.5 s behind, the present tick
    #: below would close by `unanswered` and this arm would be asserting
    #: 104 (b) by accident instead of the hysteresis it is named for. The
    #: robot having spoken at T0 + 100 is also the ordinary case: speaking
    #: is what re-stamps the window. The absent legs above and below are
    #: untouched, because that branch returns before the new close.
    resumed = dataclasses.replace(gap.state, spoke_at=T0 + 100.0)
    back = addr.step_tick(resumed, now=T0 + 113.5, present=True,
                          best_f=social_rows.FOCUS_FOLLOW_F,
                          follow_f=social_rows.FOCUS_FOLLOW_F)
    assert back.transition is None
    assert back.state.absent_since is None, (
        "a present tick CLEARS the clock; nine leaves in fifteen minutes "
        "must not accumulate into a departure from a room he never left")

    #: And a real absence still closes: the clock restarts at the next gap
    #: and runs the full window.
    again = addr.step_tick(back.state, now=T0 + 200.0, present=False)
    assert again.state.absent_since == T0 + 200.0
    gone = addr.step_tick(again.state, now=T0 + 231.0, present=False)
    assert gone.transition.reason == social_rows.ADDRESSING_BY_DEPARTURE


# --------------------------------------------------------------------------
# 260 AMENDMENT 2 (step 7): a name inside a dismissal is not an opener
# --------------------------------------------------------------------------


@pytest.mark.parametrize("state_fn", [closed, opened])
def test_260f_A_CONFIRMED_DISMISSAL_OUTRANKS_THE_NAME_IN_THE_SAME_SENTENCE(
    state_fn
):
    """(f) **THE SENTENCE RYAN ACTUALLY SAID.** At 20:04Z on 2026-10-23 he
    said "Not now, Reachy." and the robot answered.

    `step_voice`'s clause 2 was the name and clause 3 the confirmed
    dismissal, so an utterance carrying both opened by `name` and the
    dismissal clause was never reached. Addressing somebody by name while
    telling them to stop is ordinary English: the sentence that holds both is
    the NORMAL way to say it.

    From CLOSED and from OPEN alike, because the name opens "from any state"
    and so the fault did not need a conversation to be running.

    PRE-FIX, on fabf2d0d, both parametrisations --

        AssertionError: assert 'name' == 'dismissal'
          - dismissal
          + name
    """
    step = say(state_fn(), "Not now, Reachy.", dismissal_confirmed=True)

    assert step.transition.reason == social_rows.ADDRESSING_BY_DISMISSAL
    assert step.state.state == social_rows.ADDRESSING_CLOSED
    #: THE ROW KEEPS THE TOKEN IT SAW. The amendment asks for this by name:
    #: without it a dismissal that named the robot is indistinguishable on
    #: the surface from one that named nobody, and that difference is the
    #: whole subject of the amendment.
    assert step.transition.token == "reachy"
    #: `admit` STAYS True -- 228's design, and whether the robot should
    #: answer the sentence that tells it to be quiet is RYAN-DECISIONS 105,
    #: asked 2026-10-23 and OPEN. This arm pins today's answer so the ruling
    #: has something to change.
    assert step.admit is True and step.overhear is False


def test_AN_UNCONFIRMED_CANDIDATE_STILL_FALLS_THROUGH_TO_THE_NAME():
    """The amendment's other half, and the reason 253 put an engine between a
    candidate phrase and a close: "I'm busy" is a thing people say in the
    middle of a conversation they are having, and a name in the same sentence
    is evidence FOR the conversation, not against it."""
    step = say(closed(), "Not now, Reachy.", dismissal_confirmed=False)

    assert step.transition.reason == social_rows.ADDRESSING_BY_NAME
    assert step.state.state == social_rows.ADDRESSING_OPEN
    assert step.transition.token == "reachy"


def test_THE_FIRST_DISMISSAL_PHRASE_IS_INDEX_ZERO_AND_ZERO_IS_NOT_ABSENT():
    """`dismissal_candidate_in` returns an INDEX, and the first phrase's is
    0 -- which is falsy. The clause tests `is not None` and must keep doing
    so: `if dismissal_candidate_in(text)` would silently exempt exactly one
    phrase from the whole mechanism, and it would be the first one in the
    list. Absent is not zero, here as everywhere in this layer.
    """
    from mind.route import DISMISSAL_CANDIDATE_PHRASES

    phrase = DISMISSAL_CANDIDATE_PHRASES[0]
    assert addr.dismissal_candidate_in(phrase) == 0

    step = say(opened(), f"{phrase}, Reachy", dismissal_confirmed=True)
    assert step.transition.reason == social_rows.ADDRESSING_BY_DISMISSAL


# --------------------------------------------------------------------------
# 260 step 2: the end-of-speech re-stamp itself
# --------------------------------------------------------------------------


def test_THE_END_OF_SPEECH_RE_STAMPS_AN_OPENING_WITHOUT_REOPENING_IT():
    """Why `step_speech_ended` exists rather than a second call to
    `step_robot_spoke`: outside OPEN that one routes to `_opening`, which
    builds a FRESH `Addressing`. Re-stamping an OPENING through it would
    restart `since`, clear `token`, zero `overheard` and drop the absence
    clock of the very conversation the re-stamp was meant to extend.

    OPENING is also the state that matters: `window_left` returns None
    unless `state.opening`.
    """
    started = addr.step_arrival(addr.closed(T0), who="id:Ryan", now=T0).state
    started = addr.step_robot_spoke(started, who="id:Ryan", now=T0).state
    started = dataclasses.replace(started, overheard=4, token="Reggie",
                                  absent_since=T0 + 2.0)

    step = addr.step_speech_ended(started, now=T0 + 10.0)

    assert step.state.spoke_at == T0 + 10.0
    assert step.transition is None, "it is not a transition and writes no row"
    assert step.state.state == social_rows.ADDRESSING_OPENING
    assert step.state.since == T0, "the episode clock does not restart"
    assert step.state.token == "Reggie"
    assert step.state.overheard == 4
    assert step.state.absent_since == T0 + 2.0, (
        "the absence clock is about the room and this edge is about the robot")


def test_THE_END_OF_SPEECH_OPENS_NOTHING_FROM_CLOSED():
    """Nothing is waiting for a reply, so there is no base to move. Opening a
    conversation off the end of the robot's own audio is a different decision
    from the one 103 makes, and this step does not quietly take it."""
    step = addr.step_speech_ended(closed(), now=T0 + 10.0)

    assert step.state == closed(), "byte for byte the state it was handed"
    assert step.transition is None
    assert step.why == social_rows.ADDRESSING_WHY_CLOSED


def test_THE_END_OF_SPEECH_MOVES_THE_BASE_FORWARD_IN_AN_OPEN_CONVERSATION():
    """OPEN has no `window_left`, so the stamp's whole job there is the two
    260 gates -- `decay` and `departure` both refuse to close inside the
    window after it. A 41.8 s sentence is the measured case: with the base at
    the start it expired 21.8 s before the robot fell quiet."""
    state = opened(spoke_at=T0)
    long_sentence_over = addr.step_speech_ended(state, now=T0 + 41.8).state

    assert long_sentence_over.spoke_at == T0 + 41.8
    assert long_sentence_over.inside_window(T0 + 50.0) is True, (
        "21.8 s after the pre-260 window expired, he is still inside this one")
    #: PAST THE WINDOW FROM THE SENTENCE'S OWN END, read from the constant:
    #: 296 made the window longer than the 30.2 s this literal assumed.
    assert long_sentence_over.inside_window(
        T0 + 41.8 + addr.REPLY_WINDOW_S + 0.1) is False


# --------------------------------------------------------------------------
# the roster's freshness word: the fail-open, named
# --------------------------------------------------------------------------


@pytest.mark.parametrize("word", ["stale", "no-row", "no-ts"])
def test_AN_UNREADABLE_ROSTER_ADMITS_AND_SAYS_WHICH_BLINDNESS_IT_WAS(word):
    """`engine.py`'s reason for the solo bypass, KEPT: "the floor gate must
    never mute a one-on-one chat over a dead perception file". What changes is
    that the cause is on the row instead of being a default of 1 nobody could
    see -- `room_age`'s own four-state word (`gates.py:571-581`), of which
    only `fresh` is a statement about now.

    AND IT OPENS NOTHING. A blind reading is not evidence a conversation
    started, so admitting one utterance must not open a conversation that then
    admits everything after it.
    """
    step = say(closed(), "anything at all", roster=word)

    assert step.admit is True
    assert step.why == f"{social_rows.ADDRESSING_WHY_CANNOT_TELL}:{word}"
    assert step.overhear is False
    assert step.transition is None
    assert step.state.state == social_rows.ADDRESSING_CLOSED


def test_A_FRESH_ROSTER_IS_NOT_A_BLIND_ONE():
    """The control for the arm above: the same utterance, one word different,
    and the robot overhears it. Without this the fail-open arm passes on a
    module that admits everything."""
    assert "fresh" not in addr.ROSTER_CANNOT_TELL
    step = say(closed(), "anything at all", roster="fresh")
    assert step.admit is False and step.overhear is True


# --------------------------------------------------------------------------
# the merge the floor gate could not see (brief 228, point 5a)
# --------------------------------------------------------------------------


def test_THE_FRAGMENT_OF_A_NAMED_UTTERANCE_IS_ADMITTED_BY_THE_STATE():
    """THE WEEK'S ONE WOULD-BE FLOOR DROP, DRIVEN AS THE SEQUENCE IT WAS.

    `floor:name` at 03:48:36.760Z, `turn_cut` at 37.897Z, then the fragment at
    38.574Z scored alone as ambient and `turn_merged` 1 ms later. The floor
    gate's continuation clause tests `turn.supersedes_run_id`, which
    `_merge_locked` sets AFTER the gate runs, so it fired 0 times against 80
    merges. Here the fragment arrives while the state is OPEN, so it is
    admitted for the right reason and no exemption is needed.
    """
    named = say(closed(), "reachy what is the weather", now=T0)
    assert named.state.state == social_rows.ADDRESSING_OPEN

    fragment = say(named.state, "in the morning", now=T0 + 1.814)
    assert fragment.admit is True
    assert fragment.why == social_rows.ADDRESSING_WHY_OPEN
    assert fragment.transition is None


def test_A_CONTINUATION_IS_NEVER_RE_ASKED_EVEN_FROM_CLOSED():
    """The cheap short-circuit, kept: "the floor was granted when fragment 1
    passed" (`engine.py:674-680`). It admits WITHOUT touching the state, so a
    continuation cannot open a conversation either."""
    step = say(closed(), "...and the rest of it", in_flight=True)

    assert step.admit is True
    assert step.why == social_rows.ADDRESSING_WHY_IN_FLIGHT
    assert step.transition is None
    assert step.state.state == social_rows.ADDRESSING_CLOSED


def test_A_SECOND_PERSON_SPEAKING_IN_AN_OPEN_CONVERSATION_IS_ADMITTED_TODAY():
    """STEP 2's SUBJECT, PINNED AT ITS STEP-1 BEHAVIOUR so the change is
    visible when it lands: in OPEN the ADDRESSED verdict will suppress an
    utterance addressed to another person, and until step 2 wires it every
    voice in an open conversation is admitted."""
    step = say(opened("id:Ryan"), "what do you think", speaker="anon:450ed9")

    assert step.admit is True
    assert step.state.who == "id:Ryan", "the conversation's person is unchanged"


# --------------------------------------------------------------------------
# the rows, and what they must never carry
# --------------------------------------------------------------------------


def test_THE_TRANSITION_ROW_IS_EXACTLY_THE_DECLARED_KEYS():
    """An EQUALITY set, like `GAZE_ASIDES_WRITES`: a writer that starts
    writing a ninth field fails the contract rather than publishing an
    undeclared key."""
    step = say(closed(), "reggie hello")

    assert set(step.transition.as_row()) == social_rows.ADDRESSING_ROW_KEYS


def test_THE_STATE_ROW_IS_EXACTLY_THE_DECLARED_KEYS():
    assert set(opened().as_row()) == social_rows.ADDRESSING_STATE_KEYS


def test_NO_ROW_CARRIES_HIS_WORDS_AND_THE_LENGTH_IS_THE_LENGTH():
    """CLAUDE.md's privacy rule, as an assertion and not a habit: a service
    row records what it handled, never what was said. `chars` is an int, so
    there is no text field to forget."""
    secret = "reachy the front door code is nine four two"
    step = say(closed(), secret)

    row = step.transition.as_row()
    assert row[social_rows.ADDRESSING_CHARS] == len(secret)
    for key, value in row.items():
        assert not isinstance(value, str) or value not in secret or key in {
            social_rows.ADDRESSING_TOKEN,
        }, f"{key} carries text from the utterance"
    #: The one string from the utterance that IS on the row is the matched
    #: wake token, which is the robot's own name by construction.
    assert row[social_rows.ADDRESSING_TOKEN] == "reachy"


def test_EVERY_REASON_A_TRANSITION_CAN_CARRY_IS_DECLARED():
    """The closed vocabulary, checked by driving every entry point rather
    than by reading the constants: a producer cannot add a twelfth reason in
    silence."""
    produced = set()
    for step in (
        say(closed(), "reggie hi"),
        say(opened(), "not now", dismissal_confirmed=True),
        say(opening(spoke_at=T0), "yes", now=T0 + 1.0),
        say(opening(spoke_at=T0), "late", now=T0 + 99.0),
        addr.step_arrival(closed(), who="id:Ryan", now=T0),
        addr.step_wake(closed(), who="id:Ryan", now=T0),
        addr.step_wake(closed(), who="id:Ryan", now=T0, speaks_first=True),
        addr.step_robot_spoke(closed(), who="id:Ryan", now=T0),
        addr.step_tick(opened(), now=T0, muted=True),
        #: 260: each of these two now needs the condition decision 103 added
        #: -- `REPLY_WINDOW_S` of continuous absence for a departure, and
        #: speech that ended a whole window ago for a decay. THIS arm's
        #: subject is that every reason a transition can carry is declared,
        #: so it needs a state that actually produces each reason rather
        #: than the cheapest call that used to.
        addr.step_tick(dataclasses.replace(
            opened(), absent_since=T0 - addr.ABSENCE_HYSTERESIS_S - 1.0),
                       now=T0, present=False),
        addr.step_tick(opened(spoke_at=T0 - addr.REPLY_WINDOW_S - 1.0),
                       now=T0, best_f=0.0,
                       follow_f=social_rows.FOCUS_FOLLOW_F),
        #: **271 / DECISION 104 (b): THE EMISSION SITE FOR `unanswered`.**
        #: The SAME state as the decay arm above with no gaze reading --
        #: which is the whole difference between the two reasons, and why
        #: this line sits directly beneath that one. `best_f is None` closes
        #: nothing by decay ("an absent reading is not a low one"), so what
        #: closes here is the window alone.
        addr.step_tick(opened(spoke_at=T0 - addr.REPLY_WINDOW_S - 1.0),
                       now=T0, best_f=None),
        #: BRIEF 520: his answer to the robot's pending question.
        addr.step_voice(closed(), text="my partner", speaker="id:Ryan", names=NAMES,
                        now=T0 + 1.0, roster="fresh", question=True),
        #: BRIEF 532: his reply to a line the robot spoke that asked nothing.
        addr.step_voice(closed(), text="two please", speaker="id:Ryan", names=NAMES,
                        now=T0 + 1.0, roster="fresh", spoke=True),
        #: BRIEF 801: his line just after his console unmute, weighed.
        addr.step_voice(closed(), text="we beat it", speaker="id:Ryan", names=NAMES,
                        now=T0 + 1.0, roster="fresh", unmuted=True),
    ):
        assert step.transition is not None
        produced.add(step.transition.reason)

    assert produced <= social_rows.ADDRESSING_REASONS
    #: Thirteen of the declared reasons are reachable here in one step; opener
    #: 4's is wired by step 3, and 843c's `doubt` needs a run of unfitting
    #: lines, driven in test_843c's own arms.
    assert social_rows.ADDRESSING_REASONS - produced == {
        social_rows.ADDRESSING_BY_ADDRESSED, social_rows.ADDRESSING_BY_DOUBT
    }


def test_EVERY_WHY_A_VERDICT_CAN_CARRY_IS_DECLARED():
    whys = {
        say(closed(), "room talk").why,
        say(opened(), "more").why,
        say(closed(), "x", roster="no-row").why.split(":")[0],
        say(closed(), "x", in_flight=True).why,
        addr.step_tick(closed(), now=T0).why,
    }
    assert whys <= social_rows.ADDRESSING_WHYS


def test_A_RESTART_READS_BACK_AS_CLOSED_WHATEVER_THE_ROW_SAYS():
    """Brief 228 step 1: "restored at boot as CLOSED (a restart never resumes
    a conversation)". A persisted OPEN would outlive the process that earned
    it and answer the first thing said in an empty room hours later."""
    live = opened("id:Ryan").as_row()
    assert live[social_rows.ADDRESSING_STATE] == social_rows.ADDRESSING_OPEN

    #: `from_row` is for a reader that ASKS for the row's own state...
    assert addr.from_row(live).state == social_rows.ADDRESSING_OPEN
    #: ...and the gate's boot path does not ask: it builds CLOSED.
    stack = GateStack(config=GateConfig())
    assert stack.addressing.state == social_rows.ADDRESSING_CLOSED
    assert stack.addressing.who is None


@pytest.mark.parametrize("row", [None, {}, {"state": "chatty"}, {"state": 7},
                                 {"state": "open", "since": "soon"}])
def test_A_MALFORMED_STATE_ROW_READS_AS_CLOSED_AND_NEVER_RAISES(row):
    """Total over a bad row, because this is read inside a gate that must
    fail open: a raise here would be an exception on the turn path."""
    state = addr.from_row(row, now=T0)

    assert state.state in social_rows.ADDRESSING_STATES
    if row and row.get("state") == "open":
        #: 228 STEP 1b: the stamp is no longer PARSED at all, so there is no
        #: unparseable case left to have an answer for. `from_row` takes
        #: `now` for `since` and None for `spoke_at`, because a monotonic
        #: stamp in a persisted row belongs to a clock that no longer exists
        #: -- the row survives a reboot and carries no boot id.
        assert state.since is None, "no stamp at all, not the row's and not now's"
        assert state.spoke_at is None, "and its twin, which reaches arithmetic"
    else:
        assert state.state == social_rows.ADDRESSING_CLOSED


# ==========================================================================
# THE WIRED GATE: what it reads, what it writes, and the pre-228 behaviour
# ==========================================================================

#: NO MODULE-LEVEL `pytestmark = pytest.mark.asyncio` HERE, DELIBERATELY: a
#: `pytestmark` applies to the whole FILE wherever it is written, so the first
#: version of this file marked all 55 pure arms as coroutines and pytest
#: warned 55 times. The async arms below carry the mark themselves.


class WallClock:
    def __init__(self, start: float = 1_700_000_000.0) -> None:
        self.t = float(start)

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += float(seconds)


class ScriptedGateway:
    """Streams one delta, so an admitted turn becomes a real run and a dropped
    one demonstrably does not."""

    def __init__(self, text: str = "hi") -> None:
        self.calls = 0
        self.text = text

    def stream_turn(self, request):
        self.calls += 1
        return self._run()

    async def _run(self):
        from brain.gateway import TextDelta

        if self.text:
            yield TextDelta(text=self.text)

    async def complete_json(self, request):
        return {"verdict": None}

    async def aclose(self) -> None:
        pass


class Sink:
    def __init__(self) -> None:
        self.frames: list[dict] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append(dict(frame))


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


@pytest.fixture
def wall():
    return WallClock()


def write_room(store, wall, *, n_people=1, ts=None, gaze=None):
    """ONE PERSON BY DEFAULT, which is the room this robot is actually in and
    the room the solo bypass cleared 488 of 502 utterances in."""
    room = {
        "ts": wall() if ts is None else ts,
        "camera_ok": True,
        "people": n_people,
        "unknowns": 0,
    }
    if gaze is not None:
        room["gaze"] = gaze
    store.set("state", "room_now", {"json": room}, writer="perception.room")


def make_engine(store, clock, wall, **knobs):
    """The addressing gate enforcing and the other three off, so an arm's
    verdict is this gate's and not three gates' sum."""
    knobs.setdefault("rest_mode", MODE_OFF)
    knobs.setdefault("floor_mode", MODE_OFF)
    knobs.setdefault("addressing_mode", MODE_ENFORCE)
    knobs.setdefault("wake_names", ("Reggie", "Reachy"))
    knobs.setdefault("wake_aliases", ())
    knobs.setdefault("floor_classifier", False)
    gateway = ScriptedGateway()
    stack = GateStack(
        config=dataclasses.replace(GateConfig(), **knobs),
        store=store, gateway=gateway, clock=clock, wall_clock=wall,
    )
    engine = RunEngine(
        store=store, gateway=gateway, broadcast=Sink(), clock=clock, gate=stack
    )
    return engine, gateway, stack


def confirming(chosen="dismissal", p=0.99):
    """An asker that answers `chosen` at `p`. TASK 253.

    A FUNCTION AND NOT A DEFAULT ON `make_engine`: the honest default for a
    box is no asker at all (no decision service configured), and an arm that
    wants a withdrawal has to say so. The pre-253 arms got their withdrawal
    from the regex and would have gone on passing against a default that
    confirmed everything.
    """
    from brain.decision.client import Decision

    other = [o for o in ("dismissal", "not_dismissal", "unclear") if o != chosen]
    rest = (1.0 - p) / len(other)
    probs = {chosen: p, **{o: rest for o in other}}

    def ask(text):
        return Decision(kind="dismissal", chosen=chosen, probs=probs,
                        latency_ms=7, state_chars=len(text))

    return ask


def turns_of(store, session_id: str = "reachy"):
    return store.query("turns", where={"session_id": session_id}, order="id asc")


def addressing_rows(store):
    out = []
    for row in store.query("ledger", where={"source": social_rows.SOURCE}, order="id asc"):
        payload = row.get("json") or {}
        if payload.get("event") == social_rows.ADDRESSING_EVENT:
            out.append(payload)
    return out


def gate_rows(store):
    out = []
    for row in store.query("ledger", where={"source": "gateway"}, order="id asc"):
        payload = row.get("json") or {}
        if payload.get("kind") == "gate":
            out.append(payload)
    return out


@pytest.mark.asyncio
async def test_THE_PRE_228_GATE_ANSWERS_AN_UTTERANCE_NOBODY_ADDRESSED_TO_IT(
    store, clock, wall
):
    """**THE REVERSE-APPLY ARM: the live behaviour his ask is about.**

    With the addressing gate OFF -- which is the robot as it runs today -- an
    utterance in a one-person room with no name in it is ANSWERED, because
    `n_present <= 1` is the floor gate's solo bypass and solo means respond.
    The same fixture with the gate enforcing is the arm below, and the pair is
    the whole of 228 in two assertions.

    A fix's test reproduces the defect on the pre-fix code (CLAUDE.md,
    2026-10-03): without this arm the suite would show only that a regression
    is caught, never that the fault was ever there.
    """
    engine, gateway, _stack = make_engine(
        store, clock, wall, addressing_mode=MODE_OFF, floor_mode=MODE_ENFORCE
    )
    write_room(store, wall, n_people=1)

    _run_id, admission = await engine.submit(
        Turn(text="did you see the game last night", trigger="voice", speaker="speaker_1")
    )
    await engine.settle()

    assert admission is Admission.RUN_NOW, "the pre-228 robot answers the room"
    assert gateway.calls == 1, "and it spends a model call doing it"
    assert [t["source"] for t in turns_of(store)] == ["voice", None], (
        "his turn stored as `voice` and the reply beside it, neither overheard"
    )


@pytest.mark.asyncio
async def test_THE_SAME_UTTERANCE_IS_OVERHEARD_ONCE_THE_GATE_ENFORCES(
    store, clock, wall
):
    """The pair of the arm above, one knob apart."""
    engine, gateway, stack = make_engine(store, clock, wall)
    write_room(store, wall, n_people=1)

    _run_id, admission = await engine.submit(
        Turn(text="did you see the game last night", trigger="voice", speaker="speaker_1")
    )
    await engine.settle()

    assert admission is Admission.DROPPED
    assert gateway.calls == 0, "no model call for a line that was not for it"
    #: **NEW BEHAVIOUR, NOT A RE-POINTING.** A gate drop has always written a
    #: `turn_dropped` ledger row and NO `turns` row; `overheard` had one
    #: writer, one caller on the body websocket and no production emitter, so
    #: this is a row the robot has never written in anger (brief 228's 08:45Z
    #: correction, point 1).
    assert [t["source"] for t in turns_of(store)] == ["overheard"]
    assert turns_of(store)[0]["text"] == "did you see the game last night"
    assert stack.addressing.overheard == 1


@pytest.mark.asyncio
async def test_THE_NAME_OPENS_IT_AND_THE_NEXT_LINE_IS_ANSWERED(store, clock, wall):
    """Opener 1 end to end, and the follow-up that needs no name -- which is
    the whole reason this is a state and not a score."""
    engine, gateway, stack = make_engine(store, clock, wall)
    write_room(store, wall, n_people=1)

    _run, first = await engine.submit(
        Turn(text="reachy what time is it", trigger="voice", speaker="speaker_1")
    )
    await engine.settle()
    assert first is Admission.RUN_NOW
    assert stack.addressing.state == social_rows.ADDRESSING_OPEN
    assert stack.addressing.token == "reachy"

    _run, second = await engine.submit(
        Turn(text="and tomorrow", trigger="voice", speaker="speaker_1")
    )
    await engine.settle()
    assert second is Admission.RUN_NOW, "a conversation does not re-earn itself"
    assert gateway.calls == 2
    assert [t["source"] for t in turns_of(store)] == ["voice", None, "voice", None]


@pytest.mark.asyncio
async def test_THE_TRANSITION_WRITES_ONE_SOCIAL_ROW_AND_THE_STATE_ROW(
    store, clock, wall
):
    """One `ledger` row per TRANSITION and none per turn, plus the `state`
    row the console badge reads."""
    engine, _gateway, _stack = make_engine(store, clock, wall)
    write_room(store, wall, n_people=1)

    for text in ("room talk one", "room talk two", "reggie hello", "and again"):
        await engine.submit(Turn(text=text, trigger="voice", speaker="speaker_1"))
        await engine.settle()

    rows = addressing_rows(store)
    assert len(rows) == 1, "four turns, one transition"
    row = rows[0]
    assert row[social_rows.ADDRESSING_REASON] == social_rows.ADDRESSING_BY_NAME
    assert row[social_rows.ADDRESSING_FROM] == social_rows.ADDRESSING_CLOSED
    assert row[social_rows.ADDRESSING_TO] == social_rows.ADDRESSING_OPEN
    assert row[social_rows.ADDRESSING_OVERHEARD] == 2, "what it missed, on the row"
    assert set(row) == social_rows.ADDRESSING_ROW_KEYS | {"event", "ts"}

    state = (store.get("state", social_rows.ADDRESSING_KEY) or {}).get("json")
    assert state[social_rows.ADDRESSING_STATE] == social_rows.ADDRESSING_OPEN
    assert set(state) == social_rows.ADDRESSING_STATE_KEYS


@pytest.mark.asyncio
async def test_THE_GATE_ROW_CARRIES_THE_MODE_THE_WHY_AND_THE_NUMBERS(
    store, clock, wall
):
    """The census's own ask (brief 228's 08:45Z amendment, point 6):
    `Ruling.detail` was built and never persisted, so eight days of shadow
    rows carry a verdict with none of the numbers behind it."""
    engine, _gateway, _stack = make_engine(store, clock, wall, floor_mode=MODE_SHADOW)
    write_room(store, wall, n_people=1)

    await engine.submit(Turn(text="room talk", trigger="voice", speaker="speaker_1"))
    await engine.settle()

    row = gate_rows(store)[-1]
    assert row["admit"] is False
    assert row["gate"] == f"addressing:{social_rows.ADDRESSING_WHY_OVERHEARD}"
    assert row["modes"]["addressing"] == MODE_ENFORCE
    assert row["detail"]["addressing"]["roster"] == "fresh"
    assert row["detail"]["addressing"]["why"] == social_rows.ADDRESSING_WHY_OVERHEARD
    #: The floor gate ran in shadow on the same turn, so its numbers are here
    #: too -- the before-distribution step 6 needs.
    assert {"A", "theta", "margin", "n_present"} <= set(row["detail"]["floor"])


@pytest.mark.asyncio
async def test_SHADOW_RECORDS_THE_TRANSITION_AND_STORES_NO_OVERHEARD_ROW(
    store, clock, wall
):
    """The way back, and it must be honest: in shadow the turn becomes a real
    exchange, so filing it as overheard as well would be two rows claiming
    two different things about one utterance."""
    engine, gateway, _stack = make_engine(store, clock, wall, addressing_mode=MODE_SHADOW)
    write_room(store, wall, n_people=1)

    _run, admission = await engine.submit(
        Turn(text="room talk", trigger="voice", speaker="speaker_1")
    )
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert gateway.calls == 1
    assert [t["source"] for t in turns_of(store)] == ["voice", None]
    assert "addressing:shadow" in gate_rows(store)[-1]["trace"][0]


@pytest.mark.asyncio
async def test_AN_UNREADABLE_ROSTER_KEEPS_THE_ROBOT_ANSWERING(store, clock, wall):
    """The fail-open, wired: no `state.room_now` row at all -- a dead
    perception file -- and the robot still answers, with `no-row` on its own
    gate row rather than a 1 nobody can see."""
    engine, gateway, _stack = make_engine(store, clock, wall)

    _run, admission = await engine.submit(
        Turn(text="did you see the game", trigger="voice", speaker="speaker_1")
    )
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert gateway.calls == 1
    assert turns_of(store)[0]["source"] == "voice"
    detail = gate_rows(store)[-1]["detail"]["addressing"]
    assert detail["roster"] == "no-row"
    assert gate_rows(store)[-1]["gate"] == "addressing:cannot_tell:no-row"


@pytest.mark.asyncio
async def test_A_STALE_ROSTER_IS_A_DIFFERENT_BLINDNESS_AND_SAYS_SO(
    store, clock, wall
):
    """`stale` and `no-row` are two causes and were one default of 1.

    BRIEF 745 (4): a row this old (120 s) is past room-sense's bound, so the
    room is unknown and only the robot's name admits; before 745 this line
    was admitted as `cannot_tell:stale`, as his "Um" was at 12-02 23:53:49Z.
    The row still says which blindness it was."""
    engine, _gateway, stack = make_engine(store, clock, wall)
    write_room(store, wall, n_people=1,
               ts=wall() - (stack.config.floor_n_present_fresh_s + 30.0))

    _run, admission = await engine.submit(
        Turn(text="did you see the game", trigger="voice", speaker="speaker_1")
    )
    await engine.settle()

    assert admission is Admission.DROPPED
    seen = gate_rows(store)[-1]["detail"]["addressing"]
    assert seen["roster"] == "stale" and seen["room"] == "room-unknown"


@pytest.mark.asyncio
async def test_A_NON_VOICE_TURN_NEVER_REACHES_THIS_GATE(store, clock, wall):
    """The three gates below `_decide`'s trigger check are voice-only by
    design (`engine.py:777`), and the arrival greeting arrives as
    `trigger='presence'`: if this gate judged it, the robot's own greeting
    would be overheard and the state would never open."""
    engine, _gateway, stack = make_engine(store, clock, wall)
    write_room(store, wall, n_people=1)

    _run, admission = await engine.submit(
        Turn(text="hello again", trigger="presence", via=None, speaker="id:Ryan")
    )
    await engine.settle()

    assert admission is Admission.RUN_NOW
    assert addressing_rows(store) == []
    assert stack.addressing.state == social_rows.ADDRESSING_CLOSED


@pytest.mark.asyncio
async def test_THE_LIVE_DEFAULT_IS_ENFORCE_AND_THE_WAY_BACK_IS_ONE_WORD():
    """The one gate that ships enforcing, pinned so a default cannot drift.

    The other three default to `shadow` because enforcing them changes how the
    robot treats its user and WHEN that starts is his to throw; this one is the
    opposite case -- a shadow addressing gate is indistinguishable from today,
    so shipping it in shadow would land the whole of 228 as a no-op wearing a
    feature's name.
    """
    assert GateConfig().addressing_mode == MODE_ENFORCE
    assert GateConfig.from_env({}).addressing_mode == MODE_ENFORCE
    assert GateConfig.from_env(
        {"BRAIN_GATE_ADDRESSING": "shadow"}
    ).addressing_mode == MODE_SHADOW
    assert GateConfig.from_env(
        {"BRAIN_GATE_ADDRESSING": "off"}
    ).addressing_mode == MODE_OFF
    #: AN UNREADABLE VALUE IS THE DEFAULT, NOT AN ERROR -- `_mode`'s own
    #: contract, and the reason a typo in brain.env cannot silently disarm the
    #: gate (the `_flag` denylist fault from the other side).
    assert GateConfig.from_env(
        {"BRAIN_GATE_ADDRESSING": "enfroce"}
    ).addressing_mode == MODE_ENFORCE


@pytest.mark.asyncio
async def test_A_CONFIRMED_DISMISSAL_WITHDRAWS_THAT_PERSONS_BIDS_FOR_THIRTY_MINUTES(
    store, clock, wall
):
    """RYAN-DECISIONS 94 as amended by 98: a CONFIRMED hard dismissal withdraws
    that person's bids for thirty minutes, wired to its owner.

    `Moment.withdraw` is per person with an explicit window and had NO
    production caller before this landing, so design 3.3's `withdrawn` openness
    was unreachable in production. The told-silent damper cannot be the owner:
    it is a global scalar with a half-life and "no person and no act in it" in
    its own words (`decide.py:622`).
    """
    engine, _gateway, stack = make_engine(store, clock, wall)
    write_room(store, wall, n_people=1)
    taken: list[tuple[str, float]] = []
    stack.bind(withdraw=lambda who, for_s: taken.append((who, for_s)),
               ask_dismissal=confirming())

    await engine.submit(Turn(text="reachy hello", trigger="voice", speaker="id:Ryan"))
    await engine.settle()
    await engine.submit(Turn(text="not now", trigger="voice", speaker="id:Ryan"))
    await engine.settle()

    assert taken == [("id:Ryan", 1800.0)]
    assert stack.addressing.state == social_rows.ADDRESSING_CLOSED
    assert addressing_rows(store)[-1][social_rows.ADDRESSING_REASON] == (
        social_rows.ADDRESSING_BY_DISMISSAL
    )


@pytest.mark.asyncio
async def test_A_DISMISSAL_CLOSES_THE_CONVERSATION_WITH_NO_MOMENT_TO_WITHDRAW_FROM(
    store, clock, wall
):
    """The withdrawal is what a dismissal BUYS, not what it means. On a box
    with `BRAIN_SOCIAL_MOMENT=0` there is no moment, and "be quiet" must still
    be heard as "be quiet"."""
    engine, _gateway, stack = make_engine(store, clock, wall)
    write_room(store, wall, n_people=1)
    assert stack.withdraw is None, "precondition: nothing bound"
    stack.bind(ask_dismissal=confirming())

    await engine.submit(Turn(text="reachy hello", trigger="voice", speaker="id:Ryan"))
    await engine.settle()
    await engine.submit(Turn(text="be quiet", trigger="voice", speaker="id:Ryan"))
    await engine.settle()

    assert stack.addressing.state == social_rows.ADDRESSING_CLOSED


@pytest.mark.asyncio
async def test_A_WITHDRAWAL_THAT_RAISES_DOES_NOT_COST_THE_CLOSE(store, clock, wall):
    """The guard is driven through the handler it sits under, not only in
    isolation (CLAUDE.md, 2026-09-25)."""
    engine, _gateway, stack = make_engine(store, clock, wall)
    write_room(store, wall, n_people=1)

    def boom(who, for_s):
        raise RuntimeError("the moment was mid-tick")

    stack.bind(withdraw=boom, ask_dismissal=confirming())
    await engine.submit(Turn(text="reachy hello", trigger="voice", speaker="id:Ryan"))
    await engine.settle()
    _run, admission = await engine.submit(
        Turn(text="leave me alone", trigger="voice", speaker="id:Ryan")
    )
    await engine.settle()

    assert admission is Admission.RUN_NOW, "his dismissal is still his turn"
    assert stack.addressing.state == social_rows.ADDRESSING_CLOSED


def test_THE_BRAINS_WITHDRAW_CALLABLE_SAYS_WHETHER_IT_TOOK():
    """`False` with no moment on the process and `True` when it took, because
    a bare None would collapse "nothing to withdraw from" into "done"."""
    from brain.app import Brain

    class StubMoment:
        def __init__(self):
            self.calls = []

        def withdraw(self, who, *, for_s):
            self.calls.append((who, for_s))

    brain = Brain.__new__(Brain)
    brain.social_moment = None
    assert Brain._social_withdraw(brain, "id:Ryan", 900.0) is False

    brain.social_moment = StubMoment()
    assert Brain._social_withdraw(brain, "id:Ryan", 900.0) is True
    assert brain.social_moment.calls == [("id:Ryan", 900.0)]
    #: KEYWORD, because `Moment.withdraw(self, who, *, for_s)` takes it as one
    #: and a positional call would be a TypeError inside a swallow.
    import inspect

    from brain.social.moment import Moment

    sig = inspect.signature(Moment.withdraw)
    assert sig.parameters["for_s"].kind is inspect.Parameter.KEYWORD_ONLY


@pytest.mark.asyncio
async def test_THE_BADGE_REACHES_THE_CONSOLE_ROUTES_OWN_ANSWER(store, clock, wall):
    """**THE ARM THAT ASSERTS THE ROUTE'S ANSWER AND NOT ONLY THE STORE.**

    The console's overview reads `state` through a key WHITELIST
    (`overview_views.STATE_KEYS`), so a row the brain writes is invisible to
    the whole page until its key is named there -- which is how a reader's
    whitelist has twice dropped the field that answers the question. A test
    that asserted the store would have passed with the badge publishing `null`
    and a reason that was false.
    """
    from brain.console import overview_views

    engine, _gateway, _stack = make_engine(store, clock, wall)
    write_room(store, wall, n_people=1)

    for text in ("room talk one", "room talk two", "reggie hello"):
        await engine.submit(Turn(text=text, trigger="voice", speaker="id:Ryan"))
        await engine.settle()

    body = overview_views.overview(store, now=wall())
    assert body["quiet"]["addressing"] == social_rows.ADDRESSING_OPEN
    assert body["quiet"]["addressed_by"] == "id:Ryan"
    assert body["quiet"]["overheard_since_open"] == 0, "cleared by the open"
    for field in ("addressing", "addressed_by", "overheard_since_open"):
        assert f"quiet.{field}" not in body["absent"], field


def test_THE_BADGE_IS_NULL_WITH_A_REASON_BEFORE_THE_FIRST_VOICE_TURN(store):
    """And the three nulls name ONE cause, because they go null together: no
    row means no state, no person and no count. A 0 count here would be a
    reading nobody wrote."""
    from brain.console import overview_views

    body = overview_views.overview(store, now=1_700_000_000.0)

    assert body["quiet"]["addressing"] is None
    assert body["quiet"]["overheard_since_open"] is None
    for field in ("addressing", "addressed_by", "overheard_since_open"):
        assert "has no row yet" in body["absent"][f"quiet.{field}"], field


def test_THE_HEALTH_BLOCK_CARRIES_THE_STATE_AND_ITS_MODE():
    """Brief 228 step 1: published on `/health.social`. `window_left_s` is
    None and not 0.0 when the robot has not spoken, because a blank that
    collapses "nothing is being waited for" into "the wait is over" is the
    fault 242 took out of the openness row's `why`."""
    from brain.app import Brain

    brain = Brain.__new__(Brain)
    brain.gates = GateStack(config=GateConfig())
    block = Brain._addressing_health(brain)

    assert block["mode"] == MODE_ENFORCE
    assert block[social_rows.ADDRESSING_STATE] == social_rows.ADDRESSING_CLOSED
    assert block["window_left_s"] is None

    #: **228 STEP 1b: `since` IS GONE FROM THIS SURFACE AND `open_for_s`
    #: REPLACES IT.** The stamp is CLOCK_MONOTONIC and reached the page under
    #: a name that reads as an age: decoded against gx10-1's boot it claimed
    #: a conversation opened five hours before the process started. The state
    #: row keeps it, because monotonic is right for a state machine comparing
    #: its own stamps; the human surface gets a derived age or nothing.
    assert social_rows.ADDRESSING_SINCE not in block
    #: 260: `absent_since` LEAVES BY THE SAME DOOR AND FOR THE SAME REASON.
    #: It is a second CLOCK_MONOTONIC stamp and it reached this page the
    #: moment the field joined `as_row()`; `absent_for_s` is the derived
    #: duration, None when the room reads present.
    assert social_rows.ADDRESSING_ABSENT_SINCE not in block
    #: 296: `speaking_since` IS THE THIRD STAMP OUT THE SAME DOOR. It joined
    #: `as_row()` with the rising edge of the robot's own speech, and a
    #: CLOCK_MONOTONIC float on a human page reads as a time before the box
    #: booted. The derived `speaking` is what this surface publishes.
    assert social_rows.ADDRESSING_SPEAKING_SINCE not in block
    assert set(block) == (
        (social_rows.ADDRESSING_STATE_KEYS
         - {social_rows.ADDRESSING_SINCE, social_rows.ADDRESSING_ABSENT_SINCE,
            social_rows.ADDRESSING_SPEAKING_SINCE})
        | {"mode", "window_left_s", "open_for_s", "absent_for_s", "clock_read",
           "speaking"}
    )

    #: OFF THE LOOP `LoopClock.now()` raises, and the block must still be a
    #: block. `clock_read` says which, so None in the two derived fields is
    #: never read as "no window and no stamp".
    assert block["clock_read"] is False
    assert block["open_for_s"] is None

    brain.gates = None
    assert Brain._addressing_health(brain)["mode"] is None


def test_ABSENT_FOR_S_IS_DRIVEN_TO_A_REAL_NUMBER_AT_THE_SURFACE():
    """**THE ARM `window_left_s` DID NOT HAVE**, written here first.

    That field's two-clock fault shipped with a pin that asserted only
    `None`, which is the one branch the fault cannot reach -- so the fixed
    line was never executed by anything and a comment claiming otherwise
    stood for two days (`_addressing_health`'s own docstring, point 1).
    `absent_for_s` is new on this surface in 260, so its non-None branch is
    driven on the way in rather than after somebody finds it wrong.
    """
    from brain.app import Brain

    clock = ManualClock(T0)
    brain = Brain.__new__(Brain)
    brain.gates = GateStack(config=GateConfig(), clock=clock)
    brain.gates.addressing = addr.step_tick(
        opened(spoke_at=T0), now=T0 + 100.0, present=False).state

    clock.advance(113.5)
    block = Brain._addressing_health(brain)

    assert block["clock_read"] is True
    assert block["absent_for_s"] == pytest.approx(13.5)
    assert social_rows.ADDRESSING_ABSENT_SINCE not in block

    #: AND None WHEN THE ROOM READS PRESENT -- not 0.0, which would be "the
    #: wait just started" and is a different fact.
    brain.gates.addressing = opened(spoke_at=T0)
    assert Brain._addressing_health(brain)["absent_for_s"] is None


def test_OPEN_FOR_S_ON_A_BOOT_STATE_IS_NONE_AND_NOT_THE_BOXS_UPTIME():
    """**THE LIVE FAULT MY OWN `since` FIX INTRODUCED**, measured by gx10-1 on
    the running robot 41 s after a restart: `open_for_s: 56941.433` on a
    `closed` state, tracking `/proc/uptime` to 13 ms.

    The mechanism: `gates.py` builds its boot state with a bare `closed()`,
    `closed`'s `now` defaulted to 0.0, and `open_for_s` is `now - since` on a
    MONOTONIC clock -- so `now - 0.0` is seconds since boot. The health
    surface's guard said "None when there is no stamp" and was unreachable,
    because a default one file away supplied the zero it tested for:
    `a-getattr-default-cannot-report-absent`, inside the fix written to cure
    a stamp fault.

    **AND IT WAS WORSE THAN WHAT IT REPLACED.** The raw monotonic `since` was
    a number a reader would question; 56941.433 looks like a plausible
    duration. A cure that makes the wrong answer more believable is worse
    than no cure, which is why this arm asserts the ABSENCE and not merely
    that the figure changed.

    Driven with a clock reading a large uptime, which is the live condition
    -- a clock near zero would pass against the defect.
    """
    from brain.app import Brain

    brain = Brain.__new__(Brain)
    brain.gates = GateStack(config=GateConfig())
    brain.gates.clock = type("C", (), {"now": staticmethod(lambda: 56_941.433)})()

    block = Brain._addressing_health(brain)

    assert block["clock_read"] is True, "the clock answered, so None is a real reading"
    assert block[social_rows.ADDRESSING_STATE] == social_rows.ADDRESSING_CLOSED
    assert block["open_for_s"] is None, "a state nobody entered has no duration"

    #: And the complement, so the field is not simply always None: a state
    #: that WAS entered reports the seconds since, on the same clock.
    brain.gates.addressing = addr.step_wake(
        addr.closed(56_900.0), who="id:Ryan", now=56_900.0).state
    assert Brain._addressing_health(brain)["open_for_s"] == 41.433


def test_WINDOW_LEFT_S_IS_DRIVEN_TO_A_REAL_NUMBER_AT_THE_SURFACE():
    """**THE ARM §6.5(b) ASKED FOR, AND IT WAS NOT THERE WHEN WE SAID IT WAS.**

    gx10-1's 2026-10-23 read: the only pin on `_addressing_health` ran OFF
    THE LOOP, asserting `window_left_s is None` -- and that is the
    `now is None` arm, in which `state.window_left` is never called at all.
    So the surface fix for the two-clock fault had zero pins that execute
    the fixed line, and both results 228 §7.7 and this method's own comment
    claimed otherwise. The arm was one step further from the bug than when
    the bug was found.

    This drives it: an OPENING state with a real `spoke_at`, a clock that
    answers, and an assertion on the NUMBER. Against the pre-fix code --
    `time.time()` where the gate's monotonic clock belongs -- the subtraction
    is about -1.79e9 and `max(0.0, ...)` floors it to 0.0, so this arm reads
    0.0 instead of 12.5 and fails. That is the reverse-apply the original
    fix shipped without.
    """
    from brain.app import Brain

    brain = Brain.__new__(Brain)
    brain.gates = GateStack(config=GateConfig())
    brain.gates.clock = type("C", (), {"now": staticmethod(lambda: 56_907.5)})()
    #: Spoke 7.5 s ago on the same clock, so all but 7.5 s of the window
    #: remains -- the figure is the constant's, which has moved twice.
    brain.gates.addressing = addr.step_robot_spoke(
        addr.closed(56_900.0), who="id:Ryan", now=56_900.0).state

    block = Brain._addressing_health(brain)

    assert block["clock_read"] is True
    assert block[social_rows.ADDRESSING_STATE] == social_rows.ADDRESSING_OPENING
    #: 260 / DECISION 103, then 296: this arm's subject is the CLOCK --
    #: `time.time()` here floors it to 0.0 -- which is unchanged; only the
    #: figure moves with the constant, so the figure is taken FROM it.
    assert block["window_left_s"] == pytest.approx(addr.REPLY_WINDOW_S - 7.5), \
        "the gate's monotonic clock; `time.time()` here floors to 0.0"
    assert block["window_left_s"] > 0.0, "and it is not the floored sentinel"


def test_THE_OPENERS_PUBLISHED_ARE_THE_MATCHER_THE_GATE_ACTUALLY_USES():
    """**TWO SPELLINGS OF ONE EXPRESSION, AND NOTHING RED IF THEY DIVERGE.**

    gx10-1's read: `addressing_openers` had 0 pins anywhere in `tests/`, and
    it is `[*config.all_names, ADDRESSING_ROBOT_TOKEN]` in `app.py` against
    `(*self.config.all_names, rows_mod.ADDRESSING_ROBOT_TOKEN)` in
    `gates.py`. Equal today, element for element, nine both sides -- and
    that is the point: a field published to explain what opens a
    conversation is worth nothing the moment it stops being the list the
    gate matches on, and only a test can notice.

    Asserted against the GATE'S OWN expression rather than against a
    literal, so the pin cannot drift into being a third spelling.
    """
    import ast
    import pathlib

    cfg = GateConfig()
    openers = cfg.addressing_openers

    assert social_rows.ADDRESSING_ROBOT_TOKEN in openers, \
        "`robot` is what both live opens matched, and `wake_names` omits it"
    assert len(openers) > len(cfg.wake_names), \
        "it is WIDER than wake_names, which is the whole reason it exists"
    assert set(cfg.all_names) < set(openers)

    #: **AND NOBODY REBUILDS IT.** The cure for two spellings is one owner,
    #: so this asserts by AST that no file in `brain/src` constructs the
    #: matcher inline again -- `ADDRESSING_ROBOT_TOKEN` may be MENTIONED, but
    #: not alongside an `all_names` star-unpack, which is what both copies
    #: were. A test comparing two expressions would have been a third
    #: spelling; this forbids the second.
    src = pathlib.Path(addr.__file__).resolve().parents[3]
    built = []
    for path in sorted(src.rglob("*.py")):
        tree = ast.parse(path.read_text(), filename=str(path))
        #: The OWNER is the property itself; every other construction is a
        #: second spelling. Located by the function it sits in, not by a
        #: line number -- the citations in this family have drifted three
        #: times tonight.
        owners = {id(n) for fn in ast.walk(tree)
                  if isinstance(fn, ast.FunctionDef)
                  and fn.name == "addressing_openers"
                  for n in ast.walk(fn)}
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Tuple, ast.List)):
                continue
            dumped = ast.dump(node)
            if "Starred" in dumped and "all_names" in dumped \
                    and "ADDRESSING_ROBOT_TOKEN" in dumped:
                built.append((path.name, node.lineno, id(node) in owners))

    assert [b for b in built if not b[2]] == [], \
        f"the matcher is spelled outside its owner: {built}"
    assert len(built) == 1, f"one construction, in the property: {built}"
