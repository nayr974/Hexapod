"""BRIEF 888 (personality.md 4, 859d/859e): what it has worked out and what he
has said about it are in front of the reply when the talk is on an open ask.

Live 2026-12-07/08 (gx10-1 store, read mode=ro): t55029's notes and standing
text ("Runa stays first ... Rune itself is now dead") rode no prompt, and
nothing he said in the talk reached the ask. So the robot offered Rune
(55963), he objected (55964, "I think that will get confused with Roon";
the "Scrap Rune." after it, 55965, is the robot's line), and at 00:20Z it
said "Rune's still sitting right" (56264); it put Enya-B to him as news
(56445) though it was his own of the night before (55253/55254); and his
"We could just call you Owlbot." (56314) never reached the ask.

(a) his turns on an ask's subject are placed on the ask by the per-turn
exchange pass (`curiosity_answers.AnswerJudge`, its one Tier B call) through
`asked.place` (`on=`): his words, and each candidate once with his latest
word. (b) when his turn is on an ask, its standing text and that list ride
the reply's tail (`ASK_WORKING_SLOT`), whole or not at all.

THE FIXTURE is the live ask's shape: its subject, his asking words, his own
words on it as 859d held them, and its standing text, written through the
store; the turns are the live words, appended through the store's own
append. The Tier B client is a double; no model is called.
"""

from __future__ import annotations

import time
from collections.abc import Callable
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
#: The row and slot names, spelled here so each test fails on its own
#: assertion against a tree without them.
CANDIDATES = "candidates"
TALK_AT = "talk_at"
ASK_WORKING_SLOT = "ask_working"
WORKING_RULE = ("A candidate he scrapped is not offered again, and one already offered "
                "is not presented as new.")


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
            candidates: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """t55029 as the store held it: subject, his words, standing text."""
    now = time.time()
    _, item = asked.ask(store, what=WHAT, now=now, session=SESSION, subject=NAME)
    state = asked.load(store)
    held = asked.find(state, asked.key_of(item))
    held[asked.HIS] = [{"turn": t, "at": round(now, 3), "text": x} for t, x in HIS_WORDS]
    held[asked.STANDING_TEXT] = standing
    held[asked.STANDING_AT] = round(now, 3)
    if candidates is not None:
        held[CANDIDATES] = candidates
    write_state(store, asked.STATE, state, writer=asked.WRITER)
    return held


class TierB:
    """The Tier B client, faked: each answer a function of the request."""

    def __init__(self, *answers: Callable[[Any], dict[str, Any]]) -> None:
        self.answers = list(answers)
        self.requests: list[Any] = []

    async def complete_json(self, req: Any) -> dict[str, Any]:
        self.requests.append(req)
        return self.answers.pop(0)(req)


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


def candidate(store: Any, ident: str, name: str) -> dict[str, Any]:
    item = asked.by_key(store, asked.key_of({"id": ident}))
    got = [c for c in item.get(CANDIDATES) or () if c.get("name") == name]
    assert got, (name, item.get(CANDIDATES))
    return got[0]


@pytest.mark.asyncio
async def test_rune_he_scrapped_rides_as_scrapped_on_the_next_turn_on_the_subject(store):
    item = the_ask(store)
    turn(store, "assistant", "I've been turning over the name thing, and I landed on Rune. "
         "It's short, it means secret, and it doesn't sound like anything the ears "
         "already mangle.", "r-55963")
    #: Planning's ruling (12-07): scrapped only on his explicit rejection by
    #: name (the live 55964 does not name it; see test_888b).
    tier_b = TierB(lambda req: {"ask": [
        {"ask": 1, "name": "Rune", "word": "offered", "by": "robot",
         "words": "I landed on Rune"},
        {"ask": 1, "name": "Rune", "word": "scrapped", "by": "him",
         "words": "No, scrap Rune"}]})
    his = await exchange(judge(store, tier_b), store,
                         "No, scrap Rune. It will get confused with Roon.",
                         "Fair point — Roon's already in this house, and I'd spend forever "
                         "being asked if I meant the music.", "r-55964")
    assert tier_b.requests, "the exchange on the ask's subject made its one call"
    assert NAME in tier_b.requests[0].messages[-1]["content"], "the ask was shown to it"
    rune = candidate(store, item["id"], "Rune")
    assert (rune["word"], rune["by"], rune["turn"]) == ("scrapped", "him", his)
    #: His next turn on the subject ("Rune's still sitting right" was 56264).
    text = working(store, "So which name is still sitting right with you, Runa or Rune?")
    assert "- Rune: scrapped" in text, text
    assert STANDING in text and WORKING_RULE in text


@pytest.mark.asyncio
async def test_enya_b_offered_yesterday_rides_as_already_offered(store):
    item = the_ask(store)
    tier_b = TierB(lambda req: {"ask": [
        {"ask": 1, "name": "Enya-B", "word": "offered", "by": "him",
         "words": "I meant to say Enya-B"},
        {"ask": 1, "name": "Enya-B", "word": "offered", "by": "robot",
         "words": "Enya-B. That's a real name"}]})
    his = await exchange(judge(store, tier_b), store, "I meant to say Enya-B",
                         "Enya-B. That's a real name, not a nickname. I like it better than "
                         "NYB.", "r-55253")
    enya = candidate(store, item["id"], "Enya-B")
    assert (enya["word"], enya["by"]) == ("offered", "him") and enya["offered_turn"] == his
    text = working(store, "What's the latest on the name? Anything new?")
    (line,) = [x for x in text.splitlines() if x.startswith("- Enya-B:")]
    assert f"put forward by him (turn {his})" in line, text
    assert WORKING_RULE in text


@pytest.mark.asyncio
async def test_his_owlbot_is_on_the_ask_after_his_turn(store):
    item = the_ask(store)
    turn(store, "user", "You know, Reachy?", "r-56312")
    turn(store, "assistant", "Yeah, I'm here. What's up?", "r-56312")
    tier_b = TierB(lambda req: {"ask": [
        {"ask": 1, "name": "Owlbot", "word": "offered", "by": "him",
         "words": "We could just call you Owlbot"}]})
    his = await exchange(judge(store, tier_b), store, "We could just call you Owlbot.",
                         "Owlbot. That's the third name today and the first one that sounds "
                         "like a threat.", "r-56314")
    owl = candidate(store, item["id"], "Owlbot")
    assert (owl["word"], owl["by"], owl["turn"]) == ("offered", "him", his)
    held = asked.by_key(store, asked.key_of(item))
    assert any(h["turn"] == his for h in held[asked.HIS]), "his words are on the ask"
    assert len(held["notes"]) == len(item["notes"]), "outside the twelve"
    assert f"- Owlbot: put forward by him (turn {his})" in working(
        store, "Owlbot still sounds good to me.")


@pytest.mark.asyncio
async def test_a_turn_off_the_subject_rides_none_of_it(store):
    item = the_ask(store, candidates=[
        {"name": "Rune", "word": "scrapped", "by": "him", "turn": 1, "at": time.time()}])
    turn(store, "assistant", "The kettle's on, by the way.", "r-1")
    tier_b = TierB()
    await exchange(judge(store, tier_b), store, "Is it going to rain tomorrow?",
                   "Looks dry until the evening.", "r-2")
    assert tier_b.requests == [], "no call: nothing close and no ask on it"
    assert asked.by_key(store, asked.key_of(item)).get(TALK_AT) is None
    assert working(store, "Should I bring an umbrella tomorrow?") == ""
    #: The same store, on the subject: it rides.
    assert "- Rune: scrapped" in working(store, "Is Rune really out of the running?")


def test_two_open_asks_each_ride_only_their_own(store):
    name = the_ask(store, candidates=[
        {"name": "Runa", "word": "running", "by": "working", "turn": None, "at": None}])
    _, trip = asked.ask(store, what="think about where we should go for the trip",
                        now=time.time(), session=SESSION, subject=TRIP)
    state = asked.load(store)
    held = asked.find(state, asked.key_of(trip))
    held[asked.STANDING_TEXT] = "Lisbon leads for the light; Porto is the fallback."
    held[CANDIDATES] = [{"name": "Lisbon", "word": "running", "by": "him",
                               "turn": 7, "at": time.time()}]
    write_state(store, asked.STATE, state, writer=asked.WRITER)
    assert asked.by_key(store, asked.key_of(name))["state"] == asked.OPEN
    on_trip = working(store, "What about Lisbon for the trip?")
    assert "Lisbon" in on_trip and TRIP in on_trip
    assert "Runa" not in on_trip and STANDING not in on_trip
    on_name = working(store, "Is Runa still first?")
    assert "Runa" in on_name and STANDING in on_name
    assert "Lisbon" not in on_name and TRIP not in on_name


def test_an_overflowing_tail_drops_the_block_whole(store):
    the_ask(store, candidates=[
        {"name": "Rune", "word": "scrapped", "by": "him", "turn": 3, "at": time.time()},
        {"name": "Runa", "word": "running", "by": "working", "turn": None, "at": None}])
    words = "Is Runa still first for the name, now that Rune is out?"
    whole = working(store, words)
    assert "- Rune: scrapped" in whole and WORKING_RULE in whole, whole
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
