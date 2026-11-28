"""BRIEF 671: with nobody in view, only a call wakes it.

The live case (gx10-1, read-only): at 02:20:56Z on 2026-11-28, into a room
perception read fresh and empty, speaker_1 said what the microphone heard as
"The one that Richie likes."; `stt_name_fixup` rewrote it to "Reachy", and
643's name-only branch admitted it (`rest:awake floor:name addressing:name`)
because the name matched anywhere in the line. Ryan's ruling: "1, only a
direct call wakes it". With nobody in view the name counts only when it CALLS
the robot -- alone, opening the line (after greeting or attention words), or
closing it as an address; a name told about the robot is a mention, refused
as `addressing:name-mentioned`. The near-name is rewritten only where it
calls. With somebody in view nothing changes. No timer: a call wakes it
however long it has been alone.

Part (3): the same turn's `turn_admitted` row said n_present=1 while the gate
row said 0; `or 1` in the engine collapsed the empty room's 0 into the blind
fallback.

Every clock derives from a row this file seeds; no date literal, no sleep.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest
from brain.social import addressing as addr
from brain.social import rows as social_rows
from brain.store import Store
from brain.turn import Admission, Turn, fixups
from brain.turn import engine as engine_mod
from brain.turn.gates import MODE_ENFORCE, MODE_SHADOW, SEEDED_WAKE_ALIASES

from tests.rules.test_520_his_answer_to_the_robots_question_is_his_turn import gate_rows
from tests.rules.test_643_with_nobody_in_view_it_answers_only_to_its_name import (
    Room,
    started_long_ago,
)

MENTIONED = getattr(social_rows, "ADDRESSING_WHY_NAME_MENTIONED", "name-mentioned")
#: A day and more alone: no timer, no absence rule.
LONG_ALONE_S = 30 * 3600.0
#: `addressing.CALL_*`, spelled here so the pre-671 tree fails on behaviour
#: and not at collection.
ALONE, OPENING, CLOSING = "alone", "opening", "closing"


def name_call(text, names):
    reading = getattr(addr, "name_call", None)
    assert reading is not None, "no call reading"
    return reading(text, names)


def apply_only_at(text, spans):
    rewrite = getattr(fixups, "apply_only_at", None)
    assert rewrite is not None, "no narrowed fixup"
    return rewrite(text, spans)


def seen_n_present(seen):
    read = getattr(engine_mod, "_seen_n_present", None)
    assert read is not None, "no n_present reading"
    return read(seen)


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-671.db") as handle:
        yield handle


class Live(Room):
    """643's room, with the live wake list (the seeded mishearings are wake
    names, as `GateConfig.all_names` has them) and the submitter's fixup."""

    def __init__(self, store, **room: Any) -> None:
        super().__init__(store, **room)
        #: gx10-1's modes on the 02:20:56Z row: rest enforce, floor shadow.
        self.stack.config = dataclasses.replace(
            self.stack.config, wake_aliases=SEEDED_WAKE_ALIASES,
            rest_mode=MODE_ENFORCE, floor_mode=MODE_SHADOW)

    async def say(self, text: str, speaker: str = "speaker_1",
                  speaker_epoch: str = "e671"):
        turn = Turn(text=text, trigger="voice", speaker=speaker,
                    speaker_epoch=speaker_epoch)
        #: `body/server.py`'s `chat.send`: once, at the submitter.
        fixups.fix_turn(turn)
        _run, admission = await self.engine.submit(turn)
        await self.engine.settle()
        return admission


def alone(store) -> Live:
    rig = Live(store)
    started_long_ago(rig)
    rig.advance(LONG_ALONE_S)
    rig.empty()
    return rig


def his_row(rig) -> dict[str, Any]:
    return rig.store.query("turns", where={"session_id": "reachy", "role": "user"},
                           order="id desc", limit=1)[0]


def gateway_events(store, event: str) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": "gateway"},
                                           order="id asc")
            if (r.get("json") or {}).get("event") == event]


# --------------------------------------------- 1. a call wakes it, alone


CALLS = [
    "Reachy.",
    "Reachy, what time is it?",
    "Hey Reachy, are you there?",
    "What time is it, Reachy?",
    "Richie, come here.",
]


@pytest.mark.asyncio
@pytest.mark.parametrize("text", CALLS)
async def test_a_call_is_admitted_with_nobody_in_view(store, text):
    rig = alone(store)
    assert await rig.say(text) is not Admission.DROPPED
    gate = gate_rows(store)[-1]
    assert gate["admit"] is True
    assert gate["detail"]["addressing"]["why"] == social_rows.ADDRESSING_BY_NAME
    assert gate["detail"]["addressing"]["room"] == "nobody-visible"


# ----------------------------------------- 2. a mention is refused, alone


MENTIONS = [
    "The one that Reachy likes.",
    "I told Reachy about it yesterday.",
    "The one that Richie likes.",
]


@pytest.mark.asyncio
@pytest.mark.parametrize("text", MENTIONS)
async def test_a_mention_is_refused_with_nobody_in_view(store, text):
    """THE 02:20:56Z CASE is the third. RED on the pre-671 tree: admitted
    `addressing:name`. MUTATION: drop the mention clause from `step_voice`
    (the early branch still refuses, so the gate word is the witness)."""
    rig = alone(store)
    assert await rig.say(text) is Admission.DROPPED
    assert rig.gateway.calls == 0
    gate = gate_rows(store)[-1]
    assert gate["admit"] is False
    assert gate["gate"] == f"addressing:{MENTIONED}"
    #: refused ahead of the rest and floor gates, as `nobody-visible` is: a
    #: mention stirs nothing and wakes nothing. MUTATION: the early branch
    #: back to `name_in`.
    assert gate["trace"] == [f"addressing:{MENTIONED}"], "a mention stirred a gate"
    assert his_row(rig)["source"] == "overheard"


# --------------------------------------------- the fixup, only where it calls


@pytest.mark.asyncio
async def test_with_nobody_in_view_a_mentioned_near_name_stays_as_heard(store):
    """RED on the pre-671 tree: stored "The one that Reachy likes." with an
    `stt_name_fixup` row."""
    rig = alone(store)
    await rig.say("The one that Richie likes.")
    assert his_row(rig)["text"] == "The one that Richie likes."
    assert gateway_events(store, "stt_name_fixup") == []


@pytest.mark.asyncio
async def test_with_nobody_in_view_a_calling_near_name_is_rewritten(store):
    rig = alone(store)
    await rig.say("Richie, come here.")
    assert his_row(rig)["text"] == "Reachy, come here."
    [fix] = gateway_events(store, "stt_name_fixup")
    assert fix["text_raw"] == "Richie, come here."


@pytest.mark.asyncio
async def test_with_him_in_view_the_fixup_rewrites_as_before(store):
    rig = Live(store)
    rig.present()
    await rig.say("The one that Richie likes.")
    assert his_row(rig)["text"] == "The one that Reachy likes."


def test_apply_only_at_keeps_the_person_rule_everywhere():
    raw = "Richie, Sydney said Richie left."
    call = name_call(raw, ("reachy", *SEEDED_WAKE_ALIASES))
    assert call is not None and call.position == OPENING
    assert apply_only_at(raw, ((call.start, call.end),)) == (
        "Reachy, Sidney said Richie left.")


# ----------------------------------------- 3. with him in view, unchanged


@pytest.mark.asyncio
async def test_with_a_person_in_view_the_mention_is_decided_exactly_as_before(store):
    """A name anywhere opens the conversation by name when he is in view, as
    it did before 671 (opener 1)."""
    rig = Live(store)
    rig.present()
    assert await rig.say("The one that Reachy likes.") is not Admission.DROPPED
    seen = gate_rows(store)[-1]["detail"]["addressing"]
    assert seen["why"] == social_rows.ADDRESSING_BY_NAME
    assert seen["to"] == social_rows.ADDRESSING_OPEN
    assert seen["token"] == "reachy"


# ---------------------------------- the closing position, both sides


NAMES = ("reachy", "reggie")


@pytest.mark.parametrize("text, position", [
    ("Reachy.", ALONE),
    ("Reachy? Reachy!", ALONE),
    ("Okay, thanks Reachy.", OPENING),
    ("Excuse me, Reachy, a question.", OPENING),
    ("What time is it, Reachy?", CLOSING),
    #: set off: a call at any length
    ("Can you uh see what's in the news for me today, Reachy?", CLOSING),
    ("Would you play the game slay the spider? Reachy?", CLOSING),
    #: run straight on, short: the short-utterance rule
    ("Are you glad Reachy?", CLOSING),
    ("what time is it reachy", CLOSING),
])
def test_name_call_finds_the_call(text, position):
    call = name_call(text, NAMES)
    assert call is not None and call.position == position


@pytest.mark.parametrize("text", [
    "The one that Reachy likes.",
    "I told Reachy about it yesterday.",
    #: closing, run straight on, five words ahead: a mention
    "I gave the charger to Reachy.",
    "When you start acting rational I'll call you Reachy.",
    #: possessive, even opening
    "Reachy's cousin took the hat.",
    #: an answer is not a greeting
    "Yeah, Reachy is a new record.",
    "That's right, Reachy. You don't have to bring it up.",
])
def test_name_call_refuses_a_mention(text):
    assert addr.name_token(text, NAMES) is not None
    assert name_call(text, NAMES) is None


# ------------------------------------------------- (3) n_present agrees


@pytest.mark.asyncio
async def test_turn_admitted_says_the_empty_room_the_gate_saw(store):
    """RED on the pre-671 tree: `turn_admitted.n_present` 1 against the
    gate's 0. MUTATION: restore `or 1`."""
    rig = alone(store)
    assert await rig.say("Reachy.") is not Admission.DROPPED
    [admitted] = gateway_events(store, "turn_admitted")
    assert admitted["n_present"] == 0
    assert admitted["n_present_fresh"] is True


def test_no_reading_is_still_the_blind_fallback():
    assert seen_n_present(None) == 1
    assert seen_n_present(type("S", (), {"n_present": 0})()) == 0
    assert seen_n_present(type("S", (), {"n_present": 2})()) == 2
