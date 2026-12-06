"""BRIEF 843: an open conversation is renewed by HIS side, not the robot's.

The case (personality.md 3.2, the addressing window): 12-06 02:36Z to 03:36Z
he was talking to somebody else in a game's voice chat, and 375 of 387 voice
turns were admitted `open`. Each line of the robot's -- the canned lost line
244 times, and replies the room's next line talked over -- kept the window
open, so the next room line was admitted, answered, and renewed it again.
The hour opened on "Hello." answered by the lost line, then "Sorry, one sec,
my robot's trying to talk ..." (the `robot` token, an open by name), the
lost line again, and the game chat.

Two changes to what counts as evidence, no counter and no timer:

(a) a line that is not a reply to him -- a canned fault line, 842's
    engine-down notice, a withheld or silent run -- opens and renews nothing,
    and a reply cut off by the room's next line keeps no window either;
(b) a reply of the robot's that ran to its end keeps the window open for ONE
    answer of his; beyond it a line of his is admitted only on its own
    evidence (his name for it, a pending question of the robot's, his gaze,
    801's unmute), and a line calling somebody else by name ("Can't hear you,
    Allison.") is evidence against.

Every arm here is red on the tree before 843 and green after, except the
control at the end (an ordinary back-and-forth with him), which is the
existing behaviour held and is green on both.

**843b REVERSED (b) AND THE CUT HALF OF (a)** (personality.md 3.2): replayed
over his own 745 exchange lines of 11-29 to 12-06 the one-answer limit, the
floor's `not_an_answer` and a cut reply keeping no window refused 156 of
them. The arms that held those refusals were removed with it; their inverse
is `test_843b_his_line_is_admitted_unless_there_is_evidence_against_it.py`.
What stays here is what 843b kept: a canned line moves no window, the lost
line holds no floor, a KNOWN person called is evidence against, his own
evidence renews, and the control.
"""
from __future__ import annotations

import dataclasses

import pytest
from brain.social import addressing as addr
from brain.social import question_floor as qf
from brain.social import rows as srows
from brain.store import Store
from brain.turn import ManualClock, Turn
from brain.turn.engine import LOST_LINE
from brain.turn.gates import GateConfig, GateStack
from brain.turn.turns import Run

T0 = 1_000.0
WALL = 1_761_000_000.0
NAMES = ("reachy", "robot")
EPOCH = "1b76f149"

#: The rows' shape: the hour's own lines, in order (turns 53514 on).
NAMED = "Sorry, one sec, my robot's trying to talk and I'm I've got a muffle."
GAME_CHAT = (
    "Hi.",
    "Go on.",
    "Not too bad.",
    "'Cause I didn't think.",
    "Others like play a game, join voice chat.",
    "Okay, I'll join I'll see you in the game.",
    "Hello. Hello.",
    "Which way are we going?",
    "Grab the one on the left.",
    "Nice, that was close.",
)
ALLISON = "Can't hear you, Allison."

#: Before 843 these names do not exist; the arms below then drive the tree
#: as it was, so they go red by ASSERTION and not by an import error.
LINE_NOT_A_REPLY = getattr(srows, "ADDRESSING_LINE_NOT_A_REPLY", "not_a_reply")
LINE_CUT = getattr(srows, "ADDRESSING_LINE_CUT", "cut")


def _ended(state, now, line=None, run_id=None):
    """The falling edge, with the line's kind where the tree reads one."""
    if line is None:
        return addr.step_speech_ended(state, now=now, run_id=run_id).state
    try:
        return addr.step_speech_ended(state, now=now, run_id=run_id, line=line).state
    except TypeError:  # the tree before 843: every edge was a reply
        return addr.step_speech_ended(state, now=now, run_id=run_id).state


def _no_reply(state, now):
    """The run ended with no reply to him (843's `ended_without_reply`)."""
    step = getattr(addr, "ended_without_reply", None)
    return state if step is None else step(state, now=now).state


def say(state, text, now, **kw):
    kw.setdefault("speaker", "speaker_1")
    kw.setdefault("roster", "fresh")
    #: 843b: only a person it KNOWS called by name is evidence against.
    kw.setdefault("known_names", frozenset({"allison"}))
    return addr.step_voice(state, text=text, names=NAMES, now=now, **kw)


def named(now=T0):
    step = say(addr.closed(now), NAMED, now)
    assert step.admit and step.state.state == srows.ADDRESSING_OPEN
    assert step.state.token == "robot", "the hour's own open: the `robot` token"
    return step.state


# ======================================================= (a) the state machine




def test_a_canned_line_moves_no_window():
    """The lost line's audio is not a base: `spoke_at` stays where the last
    real reply put it, so the conversation can close `unanswered`."""
    state = named()
    state = _ended(state, T0 + 3.0)                        # a real reply
    state = say(state, "Go on.", T0 + 5.0).state           # his one answer
    state = _no_reply(state, T0 + 6.0)
    state = _ended(state, T0 + 9.0, LINE_NOT_A_REPLY)
    assert state.spoke_at == T0 + 3.0








def test_a_line_calling_somebody_else_by_name_is_overheard():
    """02:56:26Z, inside an open conversation: evidence against."""
    state = named()
    step = say(state, ALLISON, T0 + 2.0)
    assert step.admit is False and step.overhear is True
    assert step.why == getattr(srows, "ADDRESSING_WHY_NAMES_ANOTHER", "names-another")
    #: The robot's own name still wins, and a name that is not a call is
    #: not another person.
    assert say(state, "Can't hear you, Reachy.", T0 + 3.0).admit is True
    assert say(addr.closed(T0), ALLISON, T0 + 1.0, question=True).admit is False


def test_his_own_evidence_renews_beyond_the_one_answer():
    """Past the one answer, a pending question of the robot's he answers,
    or his gaze, is his side renewing the conversation (`renewed`); since
    843b the line is admitted without it too, as `open`."""
    state = _ended(named(), T0 + 4.0)
    state = say(state, "Go on.", T0 + 5.0).state
    assert say(state, "Not too bad.", T0 + 7.0).why == srows.ADDRESSING_WHY_OPEN
    for kw in ({"question": True}, {"spoke": True}, {"gaze": True}, {"unmuted": True}):
        try:
            step = say(state, "Not too bad.", T0 + 7.0, **kw)
        except TypeError:  # the tree before 843 takes no `gaze`
            pytest.fail("no gaze input on the state machine")
        assert step.admit is True, kw
        assert step.why == srows.ADDRESSING_WHY_RENEWED, kw
        assert step.state.renewal == srows.ADDRESSING_RENEWAL_HIS, kw


# ======================================================= (a) the question floor


def _row(role, text, **kw):
    return {"role": role, "text": text, "speaker": kw.get("speaker"),
            "speaker_epoch": EPOCH if kw.get("speaker") else None,
            "source": kw.get("source"), "speech_outcome": kw.get("outcome"),
            "run_id": kw.get("run_id"), "id": kw.get("ident", 0)}


def test_the_lost_line_is_not_a_question_holding_the_floor():
    """It asks "Could you say it again?", so before 843 the question floor
    held his next line as its answer, opening a CLOSED conversation by
    `question` on any room line."""
    turns = [_row("user", "Hello.", source="voice", speaker="speaker_1", run_id="r1"),
             _row("assistant", LOST_LINE, outcome="spoken", run_id="r1")]
    ok, why, _ = qf.floor(turns, text="Okay, I'll join.", speaker="speaker_1",
                          speaker_epoch=EPOCH, n_present=1)
    assert (ok, why) == (False, qf.WHY_NO_QUESTION)


# ======================================================= wired: the gate


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-843.db") as s:
        s.set("state", "room_now",
              {"json": {"ts": WALL, "people": ["id:Ryan"], "n_present": 1}},
              writer="perception.room")
        yield s


def stack_for(store):
    clock = ManualClock(T0)
    return GateStack(config=dataclasses.replace(GateConfig()), store=store,
                     clock=clock, wall_clock=lambda: WALL)


async def hears(stack, text):
    out = await stack.decide(Turn(text=text, trigger="voice", speaker="speaker_1"))
    stack.clock.advance(3.0)
    return bool(out.admit)


def run_of(run_id, text):
    return Run(run_id=run_id, session_id="reachy",
               turn=Turn(text="Hello.", trigger="voice", speaker="speaker_1"),
               generation=0, started_at=0.0, text=text)






@pytest.mark.asyncio
async def test_wired_from_closed_the_lost_line_opens_nothing(store):
    """CLOSED, the lost line the robot's newest spoken row: a room line is
    overheard, not his answer to "Could you say it again?"."""
    for row in (_row("user", "Hello.", source="voice", speaker="speaker_1", run_id="r9"),
                _row("assistant", LOST_LINE, outcome="spoken", run_id="r9")):
        body = {k: v for k, v in row.items() if k != "id" and v is not None}
        store.append("turns", {"session_id": "reachy", "turn_seq": 0, **body},
                     writer="bench-843")
    stack = stack_for(store)
    assert await hears(stack, GAME_CHAT[2]) is False


# ======================================================= the robot's own remark




# ======================================================= P: his answer to its line


def _past_one_answer():
    """Named, a whole reply, his one answer on the window alone, and the
    robot's whole reply to THAT line (296's shape up to its line 5)."""
    state = _ended(named(), T0 + 4.0)
    state = say(state, "yeah can you try putting some music on in the office again",
                T0 + 5.0).state
    return _ended(state, T0 + 30.0)


def test_his_answer_to_the_robots_line_is_his_own_evidence():
    """The question floor's `spoke` (his first line after a line of the
    robot's that played whole, his tag, its subject) is evidence of his own
    inside OPEN: admitted as `renewed`, and it renews (`his`)."""
    step = say(_past_one_answer(), "thank you. can you give me more details on that",
               T0 + 36.0, spoke=True)
    assert step.admit is True
    assert step.why == getattr(srows, "ADDRESSING_WHY_RENEWED", "renewed")
    assert step.evidence == srows.ADDRESSING_BY_SPOKE
    assert step.state.renewal == srows.ADDRESSING_RENEWAL_HIS






# ======================================================= the control


def test_CONTROL_an_ordinary_back_and_forth_with_him_is_unchanged():
    """GREEN BEFORE AND AFTER, BY DESIGN: his named line, then each reply of
    the robot's running to its end and his answer to it -- admitted every
    time, as `test_296_unanswered_window`'s recorded exchange is."""
    state = named()
    now = T0
    for text in ("yeah can you try putting some music on again",
                 "thank you. can you give me more details on that",
                 "okay, and the one after that"):
        state = addr.step_speech_started(state, now=now + 1.0).state
        state = _ended(state, now + 5.0)
        step = say(state, text, now + 9.0)
        assert step.admit is True and step.why == srows.ADDRESSING_WHY_OPEN, text
        state = step.state
        now += 10.0
