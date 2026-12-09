"""BRIEF 843b: inside an open conversation his next line is ADMITTED unless
there is evidence AGAINST it.

personality.md 3.2. 843 admitted a line inside OPEN only where the
conversation held a place for it: one answer per whole reply (`spent`
after it), none after a reply he cut off, none where the question floor
read the line off the reply's subject (`not_an_answer`). Replayed over his
own 745 exchange lines of 11-29 to 12-06 (`bench/843/replay_his_lines.py`)
that refused 156 of them, among them "It's a card inside the spire." and
"Why do you make things up?". Being off the reply's subject is not evidence
against a line, and neither is his having cut the reply off.

KEPT from 843: a canned or fault line, a withheld or silent run open and
renew nothing (they move no window). THE ONLY REFUSALS INSIDE OPEN: a
KNOWN person called by name, and a second voice in a room of more than one.

Every arm is red on the tree before 843b (by assertion: the helper passes
only the inputs the tree takes).
"""
from __future__ import annotations

import dataclasses
import inspect

import pytest
from brain.row_keys import SPEAKING_REASON_CANCELLED, SPEAKING_REASON_DRAINED
from brain.social import addressing as addr
from brain.social import rows as srows
from brain.store import Store
from brain.turn import ManualClock, Turn
from brain.turn.engine import LOST_LINE
from brain.turn.gates import GateConfig, GateStack
from brain.turn.states import RunState
from brain.turn.turns import Run

T0 = 1_000.0
WALL = 1_761_000_000.0
NAMES = ("reachy", "robot")
KNOWN = frozenset({"allison", "alec", "kathy", "anthony"})
LINE_CUT = srows.ADDRESSING_LINE_CUT
NAMED = "Reachy, are you there?"

#: The ten lines planning quoted from the replay, each with the robot's line
#: before it (gx10-1 turns, 11-29 to 12-06).
TEN = (
    ("Oh. Well that's a better answer than I got out of my own guess.",
     "Probably gonna be a few weeks before we get a replacement for your antenna."),
    ("Right, Slay the Spire. Was the ball something in the game?",
     "It's a card inside the spire."),
    ("Hey.", "What have you been thinking about, Ramot?"),
    ("Ryan, I've got a lot of loose ends.",
     "I don't want you to chase anything down, I just wanted you to tell me "
     "what you've observed."),
    ("Right, eight-bit quant. That would explain the glitches.",
     "Now there haven't been really glitches with the 8-bits, we just wanted to "
     "improve performance."),
    ("The taller of the two shuffler designs.",
     "I don't think there were two shuffler designs, Sorichi."),
    ("You're right, I made that up.", "Why do you make things up?"),
    ("Go on.", "Your speech model went from sixteen bit to eight bit."),
    ("About me. What am I supposed to do in it?",
     "Um, you're supposed to be entertaining and show off your features. Why don't "
     "you start by introducing yourself and telling Anthony about you?"),
    ("One moment, checking. Right, for the camera then.",
     "And what do you know about the work that I do?"),
)

_TAKES = set(inspect.signature(addr.step_voice).parameters)


def say(state, text, now, **kw):
    """`step_voice` with the inputs this tree takes: on the tree before 843b
    `known_names` and `n_present` are dropped and the floor's reading that
    the line is off the robot's subject is passed as `not_an_answer`."""
    kw.setdefault("speaker", "speaker_1")
    kw.setdefault("roster", "fresh")
    off_subject = kw.pop("off_subject", False)
    if "not_an_answer" in _TAKES:
        kw["not_an_answer"] = off_subject
    kw = {k: v for k, v in kw.items() if k in _TAKES}
    return addr.step_voice(state, text=text, names=NAMES, now=now, **kw)


def named(now=T0):
    step = say(addr.closed(now), NAMED, now)
    assert step.admit and step.state.state == srows.ADDRESSING_OPEN
    return step.state


def reply(state, start, end, line=srows.ADDRESSING_LINE_REPLY):
    state = addr.step_speech_started(state, now=start).state
    return addr.step_speech_ended(state, now=end, line=line).state


def _mid_conversation():
    """Named, a whole reply, his answer on the window alone, and the robot's
    whole reply to THAT: the place each quoted line was said in."""
    state = reply(named(), T0 + 1.0, T0 + 4.0)
    state = say(state, "Go on.", T0 + 5.0, known_names=KNOWN).state
    return reply(state, T0 + 6.0, T0 + 12.0)


@pytest.mark.parametrize("robot,his", TEN, ids=[str(i) for i in range(1, 11)])
def test_each_quoted_line_is_admitted(robot, his):
    """Off the reply's subject (the floor's reading, now refusing nothing),
    or calling the robot by its name misheard: admitted, both after a whole
    reply and after a reply he cut off."""
    whole = say(_mid_conversation(), his, T0 + 14.0, off_subject=True,
                known_names=KNOWN, n_present=1)
    assert whole.admit is True, (his, whole.why)
    assert whole.why == srows.ADDRESSING_WHY_OPEN
    cut = reply(say(_mid_conversation(), "Mm.", T0 + 13.0, known_names=KNOWN).state,
                T0 + 13.5, T0 + 14.0, LINE_CUT)
    after = say(cut, his, T0 + 15.0, off_subject=True, known_names=KNOWN, n_present=1)
    assert after.admit is True, (his, after.why)


def test_a_known_person_named_is_refused_and_a_misheard_own_name_is_not():
    """"Can't hear you, Allison." calls a person it knows: evidence against,
    from any state. "Sorichi" is nobody it knows (five of five such
    refusals were its own name misheard). "telling Anthony about you" names
    Anthony as the person to be told, not as the one spoken to: no calling
    position, so even a known Anthony is no evidence."""
    state = named()
    allison = say(state, "Can't hear you, Allison.", T0 + 2.0, known_names=KNOWN)
    assert allison.admit is False and allison.overhear is True
    assert allison.why == srows.ADDRESSING_WHY_NAMES_ANOTHER
    sorichi = say(state, TEN[5][1], T0 + 3.0, known_names=KNOWN)
    assert sorichi.admit is True, sorichi.why
    assert say(state, TEN[8][1], T0 + 4.0, known_names=KNOWN).admit is True
    #: Nobody known (the read failed): no name is evidence against him.
    assert say(state, "Can't hear you, Allison.", T0 + 5.0, known_names=None).admit is True
    assert addr.called_known("Hey Allison, over here.", NAMES, KNOWN) == "Allison"


def test_a_canned_line_renews_nothing_and_refuses_nothing():
    """The lost line moves no window (it runs from the last real reply) and
    is no evidence against him either: his line inside that window is
    admitted; past it the conversation closes `unanswered` and a room line
    is overheard."""
    state = reply(named(), T0 + 1.0, T0 + 4.0)
    state = say(state, "Hello. Hello.", T0 + 5.0).state
    state = addr.ended_without_reply(state, now=T0 + 6.0).state
    state = reply(state, T0 + 6.5, T0 + 9.0, srows.ADDRESSING_LINE_NOT_A_REPLY)
    assert state.spoke_at == T0 + 4.0
    step = say(state, "Which way are we going?", T0 + 20.0)
    assert step.admit is True, step.why
    shut = addr.step_tick(step.state, now=T0 + 4.0 + addr.REPLY_WINDOW_S + 1.0)
    assert shut.state.state == srows.ADDRESSING_CLOSED
    assert say(shut.state, "Grab the one on the left.",
               T0 + 4.0 + addr.REPLY_WINDOW_S + 2.0).admit is False


def test_his_line_after_his_own_barge_in_is_admitted_and_the_cut_does_not_renew():
    """His barge-in IS him talking to it: his line after a reply he cut off
    is admitted. BRIEF 904 (b) amends 843b: the cut reply no longer renews
    the window (only a reply heard to its end does), so its base stays at
    the last whole reply's end."""
    state = reply(named(), T0 + 1.0, T0 + 4.0)
    state = say(state, "Go on.", T0 + 6.0).state
    state = reply(state, T0 + 7.0, T0 + 10.0, LINE_CUT)
    assert state.spoke_at == T0 + 4.0
    step = say(state, "No, the other one.", T0 + 11.0)
    assert step.admit is True, step.why
    late = T0 + 4.0 + addr.REPLY_WINDOW_S + 1.0
    assert addr.step_tick(step.state, now=late).state.state == srows.ADDRESSING_CLOSED


def test_a_second_voice_is_refused_only_in_a_room_of_more_than_one():
    """Opened with `speaker_1`: a `speaker_2` line in a room of two is a
    second voice; in a room of one it is the diarizer relabelling him (ten
    of his 745 replayed lines)."""
    state = named()
    two = say(state, "What's for dinner?", T0 + 2.0, speaker="speaker_2", n_present=2)
    assert two.admit is False and two.why == srows.ADDRESSING_WHY_SECOND_VOICE
    one = say(state, "Why would I want you to look at the boom?", T0 + 2.0,
              speaker="speaker_2", n_present=1)
    assert one.admit is True, one.why


# ======================================================= wired: the gate


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-843b.db") as s:
        s.set("state", "room_now",
              {"json": {"ts": WALL, "people": ["id:Ryan"], "n_present": 1}},
              writer="perception.room")
        s.set("state", "mind.people",
              {"json": {"version": 1, "people": {
                  "allison": {"display": "Allison", "aliases": []},
                  "reachy": {"display": "Reachy", "aliases": ["Richie", "robot"]}}}},
              writer="mind.people")
        yield s


def stack_for(store):
    return GateStack(config=dataclasses.replace(GateConfig()), store=store,
                     clock=ManualClock(T0), wall_clock=lambda: WALL)


async def hears(stack, text):
    out = await stack.decide(Turn(text=text, trigger="voice", speaker="speaker_1"))
    stack.clock.advance(3.0)
    return bool(out.admit)


def run_of(run_id, text):
    return Run(run_id=run_id, session_id="reachy",
               turn=Turn(text="Hello.", trigger="voice", speaker="speaker_1"),
               generation=0, started_at=0.0, text=text)


@pytest.mark.asyncio
async def test_wired_known_names_barge_in_and_a_canned_line(store):
    """Through the gate: the people it knows are read from `mind.people`;
    Allison called is overheard, "Sorichi" is not; a reply he talked over
    keeps the conversation; the lost line refuses nothing inside the window."""
    stack = stack_for(store)
    assert await hears(stack, NAMED)
    stack.note_speech_started("clause_enqueued", "r1")
    stack.note_speech_ended(SPEAKING_REASON_DRAINED, "r1")
    assert await hears(stack, "Can't hear you, Allison.") is False
    assert await hears(stack, TEN[5][1]) is True
    stack.note_speech_started("clause_enqueued", "r2")
    stack.note_speech_ended(SPEAKING_REASON_CANCELLED, "r2")
    assert await hears(stack, "No, the other one.") is True
    assert await hears(stack, "It's a card inside the spire.") is True
    stack.on_terminal(run_of("r3", LOST_LINE), RunState.FINAL)
    stack.note_speech_started("clause_enqueued", "r3")
    stack.note_speech_ended(SPEAKING_REASON_DRAINED, "r3")
    assert await hears(stack, "Your speech model went from sixteen bit to eight bit.") is True
