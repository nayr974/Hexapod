"""BRIEF 532: what he says after the robot speaks up to him is his turn. 3.2.

Decision 196 (Ryan, 2026-11-17, the second time: "again it overheard my
answer after speaking up to me").

STEP 0 (gx10-1, read-only, `?mode=ro`): turn 29687 at 16:03:34.961Z is the
robot's own line (run rba9e3f7c8c42, `source='social'` prompt 29686, an
`origin: night` remark on the ARRIVAL opening of `anon:450ed9`, spoken 9,610
ms, drained 16:03:45.239Z): "[EMOTION:curious] Hey, while you were out I got
into that SACD versus vinyl thing. Also, the briefing has three stories if
you want them." Its act row named `who: null` and its window (ledger 6536852)
opened `closed -> opening` by `remark` with `who: null, who_source: none` --
the only face on that tick's roster was the not-yet-resolved anon key (he
resolved to `id:Ryan` at 16:03:41.671Z). His two lines, turns 29688 ("Sure,
give me the stories.", 16:03:53.700Z) and 29689 ("Give me the briefing.",
16:04:01.670Z), speaker_1, were each ruled `addressing:no_who` (gate rows
6536943 and 6536979: window_left_s 86.1 and 78.1, `question: no_question`)
and stored overheard. One reason each: the window was aimed at nobody, and
520's floor did not apply because the line held no "?".

So the rule is stated once, in `social/question_floor.py`, and read from the
one record every speaking route writes -- the robot's newest `spoken`
assistant row on his session: whatever the route and whether or not it
asked, his next line is his turn. A question holds the floor until he
answers (520); a line that asked nothing holds it for the reply window
(`addressing.REPLY_WINDOW_S`, 296's measured edge between his replies and
room speech) from the line's end. Never over a mute or a "be quiet" of his,
never for another speaker's line. The store is never named `hexapod.db`.
"""

from __future__ import annotations

import pytest
from brain.social import addressing as addr
from brain.social import question_floor as qf
from brain.social import rows as social_rows
from brain.store import Store
from brain.turn import states

from tests.rules.test_359_a_glance_waits_only_for_the_one_it_was_aimed_at import Rig

EPOCH = "dcdb4bb8"
PROMPT = ("(nothing was said to you — you are choosing to speak first. Say the one "
          "thing you have been meaning to say, in your own words, in a sentence or two.)")
#: Turn 29687, as gx10-1 holds it.
OFFER = ("[EMOTION:curious] Hey, while you were out I got into that SACD versus vinyl "
         "thing. Also, the briefing has three stories if you want them.")
FIRST = "Sure, give me the stories."
SECOND = "Give me the briefing."


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-532.db") as handle:
        yield handle


def seed(store, rows, writer="bench-532"):
    for r in rows:
        store.append("turns", {"session_id": "reachy", "turn_seq": 0,
                               **{k: v for k, v in r.items() if v is not None}},
                     writer=writer)


def line(source, said=OFFER, *, prompt=PROMPT, spoken_ms=9610, run_id="rba9e3f7c8c42"):
    """The robot's spoken line on his session, after the row that caused it."""
    first = {"role": "user", "text": prompt, "source": source, "run_id": run_id}
    if source in ("voice", "web"):
        first.update(speaker="speaker_1", speaker_epoch=EPOCH)
    return [first, {"role": "assistant", "text": said, "run_id": run_id,
                    "speech_outcome": "spoken", "spoken_ms": spoken_ms}]


def his(store):
    return [t["source"] for t in store.query(
        "turns", where={"session_id": "reachy", "role": "user"}, order="id asc")
        if t.get("speaker")]


def gate_rows(store):
    return [r["json"] for r in store.query("ledger", where={"source": "gateway"},
                                           order="id asc")
            if (r.get("json") or {}).get("kind") == "gate"]


# ============================================================ the step 0 replay


@pytest.mark.asyncio
async def test_THE_STEP_0_SEQUENCE_both_his_lines_after_the_offer_are_admitted(store):
    """The arrival remark with no "?", its window on nobody, then his two
    lines 18.7 s and 26.7 s after it -- both overheard on the pre-fix code."""
    rig = Rig(store)
    seed(store, line(states.SOCIAL_SOURCE))
    rig.act(None, social_rows.RUNG_WORDS)
    assert rig.stack.addressing.state == social_rows.ADDRESSING_OPENING
    assert rig.stack.addressing.who is None
    rig.advance(18.7)
    await rig.say(FIRST, speaker="speaker_1", speaker_epoch=EPOCH)
    rig.advance(8.0)
    await rig.say(SECOND, speaker="speaker_1", speaker_epoch=EPOCH)
    assert his(store) == ["voice", "voice"], "his answer was stored overheard"
    first = gate_rows(store)[0]
    assert first["admit"] is True and first["gate"] == f"addressing:{qf.WHY_SPOKE}"
    assert first["detail"]["addressing"]["question"] == qf.WHY_SPOKE
    assert rig.transitions()[-1]["reason"] == social_rows.ADDRESSING_BY_SPOKE


# ============================================================ every route


#: Every route the robot speaks by writes this one record: an assistant row on
#: his session, `speech_outcome='spoken'`, after the row that caused it. The
#: source of that row names the route (`turn/states.py:ROBOT_TURN_SOURCES`
#: for the robot's own, his channel for a reply).
ROUTES = {
    "reply_voice": "voice",
    "reply_console": "web",
    "social_remark_own_line_briefing_task": states.SOCIAL_SOURCE,
    "presence_greeting": states.ROBOT_TURN_SOURCES[states.PRESENCE_TRIGGER],
    "inner_voice_deliver_ritual_beat":
        states.ROBOT_TURN_SOURCES[states.IV_PROPOSAL_DELIVER_TRIGGER],
}


@pytest.mark.asyncio
@pytest.mark.parametrize("route", sorted(ROUTES))
async def test_after_every_speaking_route_his_next_line_is_his_turn(store, route):
    """A fresh gate (CLOSED, nothing noted by the route): the record alone opens."""
    rig = Rig(store)
    seed(store, line(ROUTES[route], said="[EMOTION:happy] The kettle's on."))
    rig.advance(12.0)
    await rig.say("Thanks, make it two.", speaker="speaker_1", speaker_epoch=EPOCH)
    assert his(store)[-1] == "voice", f"{route}: his next line was overheard"


def test_a_statement_with_no_question_mark_opens_the_floor_as_a_question_does():
    turns = line(states.SOCIAL_SOURCE)
    got = qf.floor(turns, text=FIRST, speaker="speaker_1", speaker_epoch=EPOCH,
                   n_present=1, age_s=8.0)
    assert got[:2] == (True, qf.WHY_SPOKE)
    asked = line(states.SOCIAL_SOURCE, said=OFFER.replace("them.", "them?"))
    assert qf.floor(asked, text=FIRST, speaker="speaker_1", speaker_epoch=EPOCH,
                    n_present=1, age_s=8.0)[:2] == (True, qf.WHY_QUESTION)


def test_a_statement_holds_the_reply_window_and_a_question_holds_past_it():
    late = addr.REPLY_WINDOW_S + 1.0
    kw = {"text": FIRST, "speaker": "speaker_1", "speaker_epoch": EPOCH, "n_present": 1}
    assert qf.floor(line("social"), age_s=addr.REPLY_WINDOW_S - 1.0, **kw)[0] is True
    assert qf.floor(line("social"), age_s=late, **kw)[:2] == (False, qf.WHY_WINDOW)
    asked = line("social", said="Want the stories?")
    assert qf.floor(asked, age_s=late, **kw)[:2] == (True, qf.WHY_QUESTION)


def test_the_state_machine_opens_by_spoke_where_it_overheard():
    nobody = addr.step_robot_spoke(addr.closed(1000.0), who=None, now=1000.0).state
    step = addr.step_voice(nobody, text=FIRST, speaker="speaker_1", names=("Reachy",),
                           now=1018.7, roster="fresh", spoke=True)
    assert step.admit and step.transition.reason == social_rows.ADDRESSING_BY_SPOKE
    assert step.state.state == social_rows.ADDRESSING_OPEN
    cold = addr.step_voice(addr.closed(1000.0), text=FIRST, speaker="speaker_1",
                           names=("Reachy",), now=1018.7, roster="fresh", spoke=True)
    assert cold.admit and cold.transition.reason == social_rows.ADDRESSING_BY_SPOKE


# ============================================================ what still holds


@pytest.mark.asyncio
async def test_under_be_quiet_it_stays_overheard(store):
    rig = Rig(store)
    seed(store, [{"role": "user", "text": "Be quiet.", "source": "voice",
                  "speaker": "speaker_1", "speaker_epoch": EPOCH},
                 *line(states.SOCIAL_SOURCE)])
    rig.act(None, social_rows.RUNG_WORDS)
    rig.advance(18.7)
    await rig.say(FIRST, speaker="speaker_1", speaker_epoch=EPOCH)
    assert his(store)[-1] == "overheard"


@pytest.mark.asyncio
async def test_under_the_mute_it_stays_overheard(store):
    from brain.body.mute import MUTE_STATE_KEY, MUTE_STATE_TABLE

    rig = Rig(store)
    store.set(MUTE_STATE_TABLE, MUTE_STATE_KEY, {"json": True}, writer="brain.console")
    seed(store, line(states.SOCIAL_SOURCE))
    rig.act(None, social_rows.RUNG_WORDS)
    rig.advance(18.7)
    await rig.say(FIRST, speaker="speaker_1", speaker_epoch=EPOCH)
    assert his(store) == ["overheard"]


def test_another_speakers_line_stays_overheard():
    before = [{"role": "user", "text": "It is.", "source": "voice",
               "speaker": "speaker_1", "speaker_epoch": EPOCH}]
    turns = [*before, *line(states.SOCIAL_SOURCE)]
    assert qf.floor(turns, text=FIRST, speaker="speaker_2", speaker_epoch=EPOCH,
                    n_present=2, age_s=8.0)[:2] == (False, qf.WHY_OTHER_SPEAKER)


@pytest.mark.asyncio
async def test_a_statement_long_past_the_window_is_overheard_as_before(store):
    rig = Rig(store)
    seed(store, line(states.SOCIAL_SOURCE, spoken_ms=0))
    rig.advance(addr.REPLY_WINDOW_S * 4)
    await rig.say("I wonder what's for dinner", speaker="speaker_1", speaker_epoch=EPOCH)
    assert his(store) == ["overheard"]
    assert gate_rows(store)[-1]["detail"]["addressing"]["question"] == qf.WHY_WINDOW
