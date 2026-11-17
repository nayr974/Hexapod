"""BRIEF 520: his answer to the robot's own question is his turn. 3.2 and 3.3.

Decision 194 (Ryan, 2026-11-17: "the robot asked a question, but when I
answered the answer "She's my partner" was overheard and not responded to").

STEP 0 (gx10-1, read-only): at 05:25:17.240Z the robot spoke first (turn
29630, run r7726c96b8a3b, a curiosity remark on the arrival opening): "Ryan,
quick question I've been sitting on. Who's Allison? ...". Its act row
(ledger 6521987) named `who: id:Ryan`, but the window it opened (6521988)
was `closed -> opening` by `remark` with `who: null, who_source: none`: the
decision carries its person as `who` and `MomentTask._note_spoke` read a
`target` key no production decision has, and the roster of that tick held
`anon:450ed9` (he resolved to `id:Ryan` 1.1 s later), so no fallback named
him either. His answer 16.4 s on (turn 29631, speaker_1, "She's my partner.")
was ruled `addressing:no_who` (gate row 6522088, window_left_s 88.99, A 0.0)
and stored overheard.

So two fixes, each with an arm here that fails on the pre-fix code: the
window carries the decision's own person; and a question the robot has put
to him leaves the floor open to his answer, past the reply window and past an
opening aimed at nobody, until he answers, changes the subject or the
conversation ends -- never over a mute or a "be quiet" of his, and never for
a line bound to another speaker. The store is never named `hexapod.db`.
"""

from __future__ import annotations

import pytest
from brain.social import addressing as addr
from brain.social import question_floor as qf
from brain.social import rows as social_rows
from brain.store import Store

from tests.rules.test_359_a_glance_waits_only_for_the_one_it_was_aimed_at import Rig
from tests.rules.test_385_a_window_opens_on_speech import Acts, _words

RYAN = "id:Ryan"
STRANGER = "anon:450ed9"
EPOCH = "d8263d36"
#: The step 0 rows, as gx10-1 holds them (turns 29629 to 29631).
PROMPT = ("(nothing was said to you — you are choosing to speak first. Say the one "
          "thing you have been meaning to say, in your own words, in a sentence or two.)")
QUESTION = ("[EMOTION:curious] [LOOK:ryan] Ryan, quick question I've been sitting on. "
            "Who's Allison? She keeps showing up in what you've mentioned, and I've "
            "never actually written her down.")
REMARK = "[EMOTION:happy] [LOOK:ryan] Good. Nothing worse than an itch you can't scratch."
ANSWER = "She's my partner."


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-520.db") as handle:
        yield handle


def row(role, text, *, source=None, speaker=None, outcome=None, run_id=None,
        ident=0, speaker_epoch=EPOCH):
    return {"id": ident, "role": role, "text": text, "source": source,
            "speaker": speaker, "speaker_epoch": speaker_epoch if speaker else None,
            "speech_outcome": outcome, "run_id": run_id}


def unprompted(said=QUESTION, *, before=()):
    """His earlier rows, then the robot's own line spoken first."""
    rows = list(before)
    rows.append(row("user", PROMPT, source="social", run_id="r77", ident=29629))
    rows.append(row("assistant", said, outcome="spoken", run_id="r77", ident=29630))
    return rows


def floor(turns, text=ANSWER, **kw):
    kw.setdefault("speaker", "speaker_1")
    kw.setdefault("speaker_epoch", EPOCH)
    kw.setdefault("n_present", 1)
    return qf.floor(turns, text=text, **kw)


# ============================================================ the pure reading


def test_the_step_0_rows_hold_the_floor_open_for_his_answer():
    live, why, detail = floor(unprompted())
    assert (live, why) == (True, qf.WHY_QUESTION)
    assert detail["question_turn"] == 29630
    assert detail["kind"] == qf.KIND_UNPROMPTED


def test_a_question_inside_a_reply_holds_it_open_too():
    turns = [row("user", "Magia.", source="voice", speaker="speaker_1", ident=1),
             row("assistant", "[LOOK:ryan] Magia? Is that something on screen?",
                 outcome="spoken", ident=2)]
    live, why, detail = floor(turns, "No, it's a show.")
    assert (live, why, detail["kind"]) == (True, qf.WHY_QUESTION, qf.KIND_REPLY)


def test_no_question_pending_holds_nothing_open():
    #: 532 (decision 196): a spoken line that asked nothing opens the floor
    #: too, for its reply window; past it, nothing is held open.
    assert floor(unprompted(REMARK))[:2] == (True, qf.WHY_SPOKE)
    assert floor(unprompted(REMARK), age_s=addr.REPLY_WINDOW_S * 4)[:2] == (
        False, qf.WHY_WINDOW)
    #: A question he never heard (the line was not spoken) is no question.
    turns = unprompted()
    turns[-1]["speech_outcome"] = "silent"
    assert floor(turns)[:2] == (False, qf.WHY_NO_QUESTION)


def test_once_he_has_answered_the_floor_is_shut():
    turns = [*unprompted(), row("user", ANSWER, source="voice", speaker="speaker_1")]
    assert floor(turns, "And she plays cards.")[:2] == (False, qf.WHY_ANSWERED)


def test_a_change_of_subject_is_not_the_answer():
    assert floor(unprompted(), "pass me the remote please now")[:2] == (
        False, qf.WHY_SUBJECT)
    #: ...and a line of his on the question's own subject is (the one
    #: matcher's rule; live, the store's lexicon makes a rare name enough).
    assert floor(unprompted(), "Allison? Quick question back, is she written down now")[0]


def test_the_conversation_ending_shuts_it_and_the_first_edge_is_its_own_speech():
    assert floor(unprompted(), ended=(1.0,))[:2] == (True, qf.WHY_QUESTION)
    assert floor(unprompted(), ended=(1.0, 2.0))[:2] == (False, qf.WHY_CONVERSATION)


def test_a_mute_or_a_be_quiet_of_his_holds():
    assert floor(unprompted(), muted=True)[:2] == (False, qf.WHY_MUTED)
    quiet = [row("user", "Be quiet.", source="voice", speaker="speaker_1", ident=5)]
    assert floor(unprompted(before=quiet))[:2] == (False, qf.WHY_TOLD_SILENT)


def test_a_line_bound_to_another_speaker_stays_overheard():
    his = [row("user", "It is.", source="voice", speaker="speaker_1", ident=5)]
    assert floor(unprompted(before=his), speaker="speaker_2", n_present=2)[:2] == (
        False, qf.WHY_OTHER_SPEAKER)
    #: One person in the room: a relabel is still him (turn_route's inversion).
    assert floor(unprompted(before=his), speaker="speaker_2", n_present=1)[0] is True


# ============================================================ the state machine


def test_the_state_machine_admits_a_pending_answer_where_it_overheard_it():
    nobody = addr.step_robot_spoke(addr.closed(1000.0), who=None, now=1000.0).state
    held = addr.step_voice(nobody, text=ANSWER, speaker="speaker_1", names=("Reachy",),
                           now=1016.4, roster="fresh")
    assert (held.admit, held.why) == (False, social_rows.ADDRESSING_WHY_NO_WHO)
    step = addr.step_voice(nobody, text=ANSWER, speaker="speaker_1", names=("Reachy",),
                           now=1016.4, roster="fresh", question=True)
    assert step.admit and not step.overhear
    assert step.transition.reason == social_rows.ADDRESSING_BY_QUESTION
    assert step.state.state == social_rows.ADDRESSING_OPEN
    #: CLOSED, long past any window: still his turn.
    late = addr.step_voice(addr.closed(1000.0), text=ANSWER, speaker="speaker_1",
                           names=("Reachy",), now=9000.0, roster="fresh", question=True)
    assert late.admit and late.transition.reason == social_rows.ADDRESSING_BY_QUESTION


# ============================================================ wired: the gate


def seed(store, rows, writer="bench-520"):
    for r in rows:
        body = {k: v for k, v in r.items() if k not in ("id", "ts") and v is not None}
        store.append("turns", {"session_id": "reachy", "turn_seq": 0, **body},
                     writer=writer)


def his_last(rig):
    """The `source` of his newest row (an admitted turn is followed by the
    robot's reply, whose row is the assistant's)."""
    rows = rig.store.query("turns", where={"session_id": "reachy", "role": "user"},
                           order="id desc", limit=1)
    return rows[0]["source"]


def gate_rows(store):
    return [r["json"] for r in store.query("ledger", where={"source": "gateway"},
                                           order="id asc")
            if (r.get("json") or {}).get("kind") == "gate"]


async def the_question_then(rig, text=ANSWER, *, speaker="speaker_1", wait=16.4,
                            said=QUESTION, before=()):
    seed(rig.store, unprompted(said, before=before))
    rig.act(None, social_rows.RUNG_WORDS)
    assert rig.stack.addressing.who is None
    rig.advance(wait)
    return await rig.say(text, speaker=speaker, speaker_epoch=EPOCH)


@pytest.mark.asyncio
async def test_THE_STEP_0_CASE_his_answer_to_a_window_aimed_at_nobody_is_answered(store):
    rig = Rig(store)
    admission = await the_question_then(rig)
    assert his_last(rig) == "voice", "his answer was stored overheard"
    assert admission is not None
    gate = gate_rows(store)[-1]
    assert gate["admit"] is True and gate["gate"] == "addressing:question"
    assert gate["detail"]["addressing"]["question"] == qf.WHY_QUESTION
    assert rig.transitions()[-1]["reason"] == social_rows.ADDRESSING_BY_QUESTION


@pytest.mark.asyncio
async def test_a_short_answer_far_past_the_window_is_admitted(store):
    rig = Rig(store)
    await the_question_then(rig, "My partner.", wait=addr.REPLY_WINDOW_S * 4)
    assert his_last(rig) == "voice"


@pytest.mark.asyncio
async def test_the_same_line_with_no_question_pending_is_overheard_as_before(store):
    rig = Rig(store)
    await the_question_then(rig, said=REMARK, wait=addr.REPLY_WINDOW_S * 4)
    assert his_last(rig) == "overheard"
    #: 532: the remark's own reply window has run out, so nothing holds.
    assert gate_rows(store)[-1]["detail"]["addressing"]["question"] == qf.WHY_WINDOW


@pytest.mark.asyncio
async def test_under_be_quiet_it_stays_overheard(store):
    rig = Rig(store)
    quiet = [row("user", "Be quiet.", source="voice", speaker="speaker_1")]
    await the_question_then(rig, before=quiet)
    assert his_last(rig) == "overheard"


@pytest.mark.asyncio
async def test_under_the_mute_it_stays_overheard(store):
    from brain.body.mute import MUTE_STATE_KEY, MUTE_STATE_TABLE

    rig = Rig(store)
    store.set(MUTE_STATE_TABLE, MUTE_STATE_KEY, {"json": True}, writer="brain.console")
    await the_question_then(rig)
    assert his_last(rig) == "overheard"


@pytest.mark.asyncio
async def test_another_speakers_line_stays_overheard(store):
    rig = Rig(store)
    his = [row("user", "It is.", source="voice", speaker="speaker_1")]
    store.set("state", "room_now", {"json": {"ts": rig.at, "people": [RYAN, "id:Ana"],
                                             "n_present": 2}}, writer="perception.room")
    seed(store, unprompted(before=his))
    rig.act(None, social_rows.RUNG_WORDS)
    rig.clock.advance(16.4)
    rig.elapsed += 16.4
    store.set("state", "room_now", {"json": {"ts": rig.at + rig.elapsed,
                                             "people": [RYAN, "id:Ana"],
                                             "n_present": 2}}, writer="perception.room")
    await rig.say(ANSWER, speaker="speaker_2", speaker_epoch=EPOCH)
    assert his_last(rig) == "overheard"


# ====================================================== wired: the window's who


@pytest.mark.asyncio
async def test_THE_STEP_0_WINDOW_carries_the_decisions_own_person(store, monkeypatch):
    """The production decision names its person as `who` (`moment._decide`'s
    dict); the step 0 tick's roster held only the not-yet-resolved anon key."""
    acts = Acts(store, monkeypatch, present=(STRANGER,))
    acts.result = _words(QUESTION)
    await acts.rig.task._perform({"who": RYAN, "rung": social_rows.RUNG_WORDS,
                                  "act": True, "why": "act"})
    assert acts.rig.stack.addressing.who == RYAN
    assert acts.rig.transitions()[-1]["who_source"] == social_rows.WHO_SOURCE_ITEM

