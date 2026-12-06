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
"""
from __future__ import annotations

import dataclasses

import pytest

from brain.row_keys import (
    SPEAKING_REASON_CANCELLED,
    SPEAKING_REASON_DRAINED,
)
from brain.social import addressing as addr
from brain.social import question_floor as qf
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
    return addr.step_voice(state, text=text, names=NAMES, now=now, **kw)


def named(now=T0):
    step = say(addr.closed(now), NAMED, now)
    assert step.admit and step.state.state == srows.ADDRESSING_OPEN
    assert step.state.token == "robot", "the hour's own open: the `robot` token"
    return step.state


# ======================================================= (a) the state machine


def test_a_canned_line_followed_by_room_speech_admits_nothing():
    """02:36:13Z: opened by name, answered by the lost line, then the game
    chat. Pre-843 every line was admitted `open` and the lost line's audio
    re-stamped the window each time."""
    state = named()
    state = _no_reply(state, T0 + 1.5)                     # the run's end
    state = addr.step_speech_started(state, now=T0 + 1.6).state
    state = _ended(state, T0 + 4.4, LINE_NOT_A_REPLY)      # its audio
    admitted = []
    now = T0 + 6.0
    for text in GAME_CHAT:
        step = say(state, text, now)
        state = step.state
        admitted.append(step.admit)
        now += 3.0
    assert admitted == [False] * len(GAME_CHAT), admitted
    assert state.renewal == srows.ADDRESSING_RENEWAL_SPENT


def test_a_canned_line_moves_no_window():
    """The lost line's audio is not a base: `spoke_at` stays where the last
    real reply put it, so the conversation can close `unanswered`."""
    state = named()
    state = _ended(state, T0 + 3.0)                        # a real reply
    state = say(state, "Go on.", T0 + 5.0).state           # his one answer
    state = _no_reply(state, T0 + 6.0)
    state = _ended(state, T0 + 9.0, LINE_NOT_A_REPLY)
    assert state.spoke_at == T0 + 3.0


def test_a_silent_run_on_his_named_line_holds_no_place_for_the_room():
    """A withheld reply (SILENT, 842's offline acknowledgement among them)
    has no audio edge at all; its END is what spends the turn."""
    state = _no_reply(named(), T0 + 2.0)
    assert say(state, "Grab the one on the left.", T0 + 4.0).admit is False


def test_ten_lines_to_another_person_after_one_real_exchange_are_overheard_from_the_second():
    """One real exchange (his named line, a reply that ran to its end), then
    ten lines of the game chat. The first is admitted as his answer to the
    reply; the robot's reply to it is talked over by the second (the hour's
    shape: 160 of its replies were cut or cancelled); from the second on all
    are overheard."""
    state = named()
    state = addr.step_speech_started(state, now=T0 + 1.0).state
    state = _ended(state, T0 + 4.0)
    verdicts = []
    now = T0 + 6.0
    for n, text in enumerate(GAME_CHAT):
        step = say(state, text, now)
        state = step.state
        verdicts.append(step.admit)
        if step.admit and n + 1 < len(GAME_CHAT):
            state = addr.step_speech_started(state, now=now + 1.0).state
            state = _ended(state, now + 2.5, LINE_CUT)     # talked over
        now += 3.0
    assert verdicts == [True] + [False] * 9, verdicts
    assert state.overheard == 9


def test_the_same_ten_with_no_reply_between_them():
    """And with the robot saying nothing at all after his one answer: the
    window held ONE answer, and a line inside it is not one on that alone."""
    state = _ended(named(), T0 + 4.0)
    verdicts = []
    for i, text in enumerate(GAME_CHAT):
        step = say(state, text, T0 + 6.0 + i)
        state = step.state
        verdicts.append(step.admit)
    assert verdicts == [True] + [False] * 9, verdicts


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
    or his gaze, is his side renewing the conversation."""
    state = _ended(named(), T0 + 4.0)
    state = say(state, "Go on.", T0 + 5.0).state
    assert say(state, "Not too bad.", T0 + 7.0).admit is False
    for kw in ({"question": True}, {"spoke": True}, {"gaze": True}, {"unmuted": True}):
        try:
            step = say(state, "Not too bad.", T0 + 7.0, **kw)
        except TypeError:  # the tree before 843 takes no `gaze`
            pytest.fail("no gaze input on the state machine")
        assert step.admit is True, kw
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
async def test_wired_a_canned_run_and_its_audio_hold_the_room_out(store):
    """The gate reads the run's END (`on_terminal`: FINAL with the lost
    line) and its audio's falling edge; the game chat after is overheard."""
    stack = stack_for(store)
    assert await hears(stack, NAMED)
    stack.on_terminal(run_of("r843a", LOST_LINE), RunState.FINAL)
    stack.note_speech_started("clause_enqueued", "r843a")
    stack.clock.advance(3.0)
    stack.note_speech_ended(SPEAKING_REASON_DRAINED, "r843a")
    assert [await hears(stack, t) for t in GAME_CHAT[:5]] == [False] * 5


@pytest.mark.asyncio
async def test_wired_a_reply_talked_over_keeps_no_window(store):
    """The gateway's `reply_cancelled` edge is a cut: after his one answer,
    the reply to it talked over by the next room line holds nothing."""
    stack = stack_for(store)
    assert await hears(stack, NAMED)
    stack.on_terminal(run_of("r843b", "Sure, go ahead."), RunState.FINAL)
    stack.note_speech_ended(SPEAKING_REASON_DRAINED, "r843b")
    assert await hears(stack, GAME_CHAT[0]) is True
    stack.note_speech_started("clause_enqueued", "r843c")
    stack.note_speech_ended(SPEAKING_REASON_CANCELLED, "r843c")
    assert [await hears(stack, t) for t in GAME_CHAT[1:6]] == [False] * 5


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


def test_a_remark_decided_and_then_cut_off_holds_no_answer():
    """The robot's own remark inside an open conversation keeps the window
    open for his answer only once its audio has run to its end. Decided and
    then talked over (`reply_cancelled`), or decided and never played, it
    holds nothing: the room line after it is overheard."""
    state = _ended(named(), T0 + 4.0)
    state = say(state, "Go on.", T0 + 5.0).state            # his one answer
    decided = addr.step_robot_spoke(state, who="id:Ryan", now=T0 + 8.0).state
    assert say(decided, GAME_CHAT[8], T0 + 9.0).admit is False, "never played"
    cut = addr.step_speech_started(decided, now=T0 + 8.5).state
    cut = _ended(cut, T0 + 9.0, LINE_CUT)
    assert say(cut, GAME_CHAT[8], T0 + 11.0).admit is False, "talked over"
    #: Played to its end, it holds his answer.
    whole = addr.step_speech_started(decided, now=T0 + 8.5).state
    whole = _ended(whole, T0 + 12.0)
    assert say(whole, "Yeah, it's going well.", T0 + 14.0).admit is True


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


def test_a_line_the_floor_reads_as_not_its_answer_is_overheard():
    """After a reply to a line that came in on the window alone, a room line
    the floor reads as NOT the answer to the robot's line (another subject,
    another voice, already answered) is overheard; where the floor could
    not read the robot's line at all it cannot tell, and the line is let in."""
    state = _past_one_answer()
    try:
        refused = say(state, GAME_CHAT[8], T0 + 36.0, not_an_answer=True)
    except TypeError:
        pytest.fail("the state machine takes no reading that a line is not an answer")
    assert refused.admit is False and refused.overhear is True
    assert refused.why == srows.ADDRESSING_WHY_UNRENEWED
    assert say(state, GAME_CHAT[8], T0 + 36.0).admit is True


@pytest.mark.asyncio
async def test_wired_a_room_line_off_the_robots_subject_is_overheard(store):
    """Through the gate: the floor reads the robot's newest whole line from
    the turns, and a room line on another subject after the robot's reply
    to a window-alone line is overheard."""
    stack = stack_for(store)
    rows = [_row("user", NAMED, source="voice", speaker="speaker_1", run_id="r1"),
            _row("assistant", "Hey. Eating at the desk again, huh.", outcome="spoken",
                 run_id="r1")]
    for row in rows:
        body = {k: v for k, v in row.items() if k != "id" and v is not None}
        store.append("turns", {"session_id": "reachy", "turn_seq": 0, **body},
                     writer="bench-843")
    assert await hears(stack, NAMED)
    stack.note_speech_ended(SPEAKING_REASON_DRAINED, "r1")
    assert await hears(stack, "yeah can you try putting some music on in the office")
    for row in (_row("user", "yeah can you try putting some music on in the office",
                     source="voice", speaker="speaker_1", run_id="r2"),
                _row("assistant", "Harvest is going in the office speakers now.",
                     outcome="spoken", run_id="r2")):
        body = {k: v for k, v in row.items() if k != "id" and v is not None}
        store.append("turns", {"session_id": "reachy", "turn_seq": 0, **body},
                     writer="bench-843")
    stack.note_speech_ended(SPEAKING_REASON_DRAINED, "r2")
    assert await hears(stack, "Grab the megaphone before the gondola leaves.") is False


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
