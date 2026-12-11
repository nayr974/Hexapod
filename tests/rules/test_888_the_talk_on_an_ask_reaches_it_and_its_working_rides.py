"""BRIEF 888 (personality.md 4, 859d/859e): what it has worked out and what he
has said about it are in front of the reply when the talk is on an open ask.

Live 2026-12-07/08 (gx10-1 store, read mode=ro): t55029's notes and standing
text ("Runa stays first ... Rune itself is now dead") rode no prompt, and
nothing he said in the talk reached the ask. So the robot offered Rune
(55963) after its own notes had ruled it out, put Enya-B to him as news
(56445) though it was his own of the night before (55253/55254), and his
"We could just call you Owlbot." (56314) never reached the ask.

PLANNING'S FINAL RULING (12-08): no per-candidate list (two dry runs showed
the call cannot tell a candidate from a word). (a) his turns on an ask's
subject are placed on the ask by the exchange pass's CODE after its call
(`curiosity_answers.AnswerJudge.place_on_asks`, `asked.place_talk`, THE ONE
MATCHER), outside the twelve notes, with NO model call; (b) when his turn is
on an ask, its standing text, its notes and his newest placed words ride the
reply's tail (`ASK_WORKING_SLOT`), whole or not at all, with the line that
what the notes show as already put forward is not presented as new.

THE FIXTURE is the live ask's shape: its subject, his asking words, his own
words on it as 859d held them, its standing text and notes, written through
the store; the turns are the live words, appended through the store's own
append. The Tier B client is a double that fails any call made of it.
"""

from __future__ import annotations

import time
from typing import Any

import pytest
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.history import HistorySource
from brain.store import Store
from mind.common import write_state

from mind import asked
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import PROMPTS

SESSION = "reachy"
NAME = "a new name for itself, since thousands of kits are called Reachy"
WHAT = "I actually don't have one picked out. I was wondering if you might think about it."
#: His own words on it, as t55029 held them (859d).
HIS_WORDS = [
    (55223, "I think that's cute, but energy doesn't really sound like a name."),
    (55227, "Let's think on that a bit more. I like the concept of it, but calling you "
            "energy just doesn't sound like a name."),
    (55253, "I meant to say Enya-B"),
]
STANDING = ("Runa stays first on its own merits, a real given name, Old Norse run "
            "\"secret, whisper, rune\"; Rowan stays the genuine second. Rune itself is "
            "now dead: he calls the music system \"Rune\".")
TRIP = "where to go on the trip"
#: Its kept notes, as t55029's named its candidates (the live words).
NOTES = ["Runa: Old Norse run, \"secret, whisper\"; a real given name.",
         "Rowan: a tree name, the genuine second.",
         "Rune is out: he calls the music system Roon, and they sound alike."]
#: The row and slot names, spelled here so each test fails on its own
#: assertion against a tree without them.
TALK_AT = "talk_at"
ASK_WORKING_SLOT = "ask_working"
WORKING_RULE = "What my notes show as already put forward to him is not presented as new."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "ask-888.db") as handle:
        yield handle


def turn(store: Any, role: str, text: str, run_id: str) -> int:
    row = {"session_id": SESSION, "role": role, "text": text, "run_id": run_id}
    if role == "user":
        row["source"] = "voice"
    return int(store.append("turns", row, writer="test-888"))


def the_ask(store: Any, *, standing: str = STANDING,
            notes: list[str] = NOTES) -> dict[str, Any]:
    """t55029 as the store held it: subject, his words, standing text, notes."""
    now = time.time()
    _, item = asked.ask(store, what=WHAT, now=now, session=SESSION, subject=NAME)
    state = asked.load(store)
    held = asked.find(state, asked.key_of(item))
    held[asked.HIS] = [{"turn": t, "at": round(now, 3), "text": x} for t, x in HIS_WORDS]
    held[asked.STANDING_TEXT] = standing
    held[asked.STANDING_AT] = round(now, 3)
    held["notes"] = [{"at": round(now, 3), "kind": "reflect", "text": t} for t in notes]
    write_state(store, asked.STATE, state, writer=asked.WRITER)
    #: BRIEF 943 (d): a row seeded around its writer takes its standing row too.
    asked.write_standing_row(store, state)
    return held


class TierB:
    """The Tier B client, faked: any call made of it is recorded and fails."""

    def __init__(self) -> None:
        self.requests: list[Any] = []

    async def complete_json(self, req: Any) -> dict[str, Any]:
        self.requests.append(req)
        raise AssertionError("888 (a) places his turn with no model call")


def judge(store: Any, tier_b: Any):
    from brain.mind_loop.curiosity_answers import AnswerJudge

    return AnswerJudge(store, tier_b, hold=lambda: None, now=time.time, session_id=SESSION)


async def exchange(app: Any, store: Any, heard: str, said: str, run_id: str) -> int:
    """His turn and the reply, as the engine leaves them, then the hook."""
    his = turn(store, "user", heard, run_id)
    turn(store, "assistant", said, run_id)
    assert app.exchange(heard=heard, said=said, who="Ryan", run_id=run_id,
                        session_id=SESSION, final=True)
    await app.task
    return his


def working(store: Any, words: str) -> str:
    """The reply's tail for his turn `words`, as the engine builds it."""
    built = ContextAssembler(PROMPTS, count_tokens=lambda t: len(t.split()),
                             live=LiveBlockSource(store), history=HistorySource(store))
    ctx = built.build(words, session_id=SESSION,
                      ahead=built.take_ahead(SESSION, user_text=words, pending=words))
    return next((b.text for b in ctx.slots if b.name == ASK_WORKING_SLOT), "")


@pytest.mark.asyncio
async def test_his_turn_on_the_subject_is_placed_after_his_turn_with_no_model_call(store):
    item = the_ask(store)
    turn(store, "user", "You know, Reachy?", "r-56312")
    turn(store, "assistant", "Yeah, I'm here. What's up?", "r-56312")
    tier_b = TierB()
    his = await exchange(judge(store, tier_b), store,
                         "We could just call you Owlbot, as a name.",
                         #: BRIEF 926 (b): the exchange is on the ask by its own
                         #: texts (the reply names its candidates), never by his
                         #: words already placed on it.
                         "Owlbot. That's the third name today, after Runa and Rowan, and the "
                         "first one that sounds like a threat.", "r-56314")
    assert tier_b.requests == [], "no model call placed it"
    held = asked.by_key(store, asked.key_of(item))
    mine = [h for h in held[asked.HIS] if h["turn"] == his]
    assert mine and "Owlbot" in mine[0]["text"], held[asked.HIS]
    assert held.get(TALK_AT), "placed as it happened"
    assert held["notes"] == item["notes"], "outside the twelve"
    #: His next turn on the subject: his placed words ride with the rest.
    text = working(store, "Owlbot still sounds good to me as a name.")
    assert f"\"We could just call you Owlbot, as a name.\" (turn {his})" in text, text
    assert STANDING in text and WORKING_RULE in text


@pytest.mark.asyncio
async def test_a_turn_off_the_subject_places_and_rides_nothing(store):
    item = the_ask(store)
    turn(store, "assistant", "The kettle's on, by the way.", "r-1")
    tier_b = TierB()
    await exchange(judge(store, tier_b), store, "Is it going to rain tomorrow?",
                   "Looks dry until the evening.", "r-2")
    assert tier_b.requests == []
    held = asked.by_key(store, asked.key_of(item))
    assert held.get(TALK_AT) is None
    assert [h["turn"] for h in held[asked.HIS]] == [t for t, _x in HIS_WORDS]
    assert working(store, "Should I bring an umbrella tomorrow?") == ""
    #: The same store, on the subject: it rides.
    assert STANDING in working(store, "Is Runa still the first name, or has Rowan taken it?")


def test_two_open_asks_each_ride_only_their_own(store):
    name = the_ask(store)
    _, trip = asked.ask(store, what="think about where we should go for the trip",
                        now=time.time(), session=SESSION, subject=TRIP)
    state = asked.load(store)
    held = asked.find(state, asked.key_of(trip))
    held[asked.STANDING_TEXT] = "Lisbon leads for the light; Porto is the fallback."
    held["notes"] = [{"at": time.time(), "kind": "reflect", "text": "Porto: cheaper flights."}]
    write_state(store, asked.STATE, state, writer=asked.WRITER)
    asked.write_standing_row(store, state)  # BRIEF 943 (d)
    assert asked.by_key(store, asked.key_of(name))["state"] == asked.OPEN
    on_trip = working(store, "What about Lisbon for the trip?")
    assert "Lisbon leads" in on_trip and "Porto: cheaper" in on_trip and TRIP in on_trip
    assert "Runa" not in on_trip and STANDING not in on_trip
    on_name = working(store, "Is Runa still the first name, or has Rowan taken it?")
    assert STANDING in on_name and NOTES[0] in on_name
    assert "Lisbon" not in on_name and TRIP not in on_name


def test_the_asks_notes_ride_as_already_put_forward(store):
    the_ask(store)
    text = working(store, "Is Runa still the real given name you lean to, or something new?")
    for note in NOTES:
        assert f"- {note}" in text, text
    assert text.index(STANDING) < text.index(NOTES[0]) < text.index(WORKING_RULE)
    assert text.count(WORKING_RULE) == 1


def test_an_overflowing_tail_drops_the_block_whole(store):
    the_ask(store)
    words = "Is Runa still the first name, now that Rune is out?"
    whole = working(store, words)
    assert NOTES[2] in whole and WORKING_RULE in whole, whole
    built = ContextAssembler(PROMPTS, count_tokens=lambda t: len(t.split()),
                             live=LiveBlockSource(store), history=HistorySource(store))
    ahead = built.take_ahead(SESSION, user_text=words, pending=words)
    rode = dropped = 0
    for spill in (0, 40, 400, 4000):
        long_turn = (words + " " + "and so on " * spill).strip()
        ctx = built.build(long_turn, session_id=SESSION, ahead=ahead,
                          recall="## Recall\n" + "- an older line\n" * 30)
        text = next((b.text for b in ctx.slots if b.name == ASK_WORKING_SLOT), None)
        assert ASK_WORKING_SLOT not in ctx.truncated, spill
        if text is None:
            dropped += 1
            assert WORKING_RULE not in ctx.messages[-1]["content"], spill
            continue
        assert text == whole, (spill, text)
        rode += 1
    assert rode and dropped, (rode, dropped)
