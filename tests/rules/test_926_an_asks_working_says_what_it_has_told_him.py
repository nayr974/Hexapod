"""BRIEF 926 (personality.md 4, the ask; decisions 378, 384): an ask's
working block says what the robot has already told him, rides only on a turn
that is on its subject, and keeps thinking after it is told.

Live 2026-12-09 18:37Z: his "Hey robot." pulled t55029's block into the reply
(a greeting, "Morning, robot.", sat among the words placed on it, and THE ONE
MATCHER's within-rule put "robot" inside it); the block held no record that
Runa had been offered at 17:28Z or what he asked back ("Is Runa the, the one
that also means moon?"); and the ask, `told` since 12-07, had had no pass
since, so that talk never reached its thinking.

* (a) the block carries "What I have already said to him on this": its own
  HEARD lines on the subject (`speech_outcome` spoken or cut, 921's rule:
  told means heard), newest first, each with its time and his reply to it;
* (b) `talk_on` never matches against his words already placed on the ask,
  so a greeting, which shares no word with the ask's own texts, rides
  nothing and is not placed;
* (c) a `told` ask he has talked on since is worked again, and that pass
  restates the standing text.

Every time is derived from the rows the test seeds (one clock read, `NOW`).
"""

from __future__ import annotations

import re
import time
from typing import Any

import pytest
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.history import HistorySource
from brain.store import Store
from mind.common import epoch, iso, write_state

from mind import asked
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_404_what_is_on_its_mind_reaches_the_prompt import PROMPTS

SESSION = "reachy"
NAME = "a new name for itself, since thousands of kits are called Reachy"
WHAT = "I actually don't have one picked out. I was wondering if you might think about it."
TRIP = "where to go on the trip"
STANDING = ("Runa stays first on its own merits, a real given name, Old Norse run "
            "\"secret, whisper, rune\"; Rowan stays the genuine second.")
NOTES = ["Runa: Old Norse run, \"secret, whisper\"; a real given name.",
         "Rowan: a tree name, the genuine second."]
#: His words as t55029 held them on 12-09, the greeting among them.
HIS_WORDS = [(56990, "Morning, robot."), (57001, "John."),
             (57010, "I meant to say Enya-B")]
#: The 17:28 exchange, an hour before his turn.
OFFER = "What about Runa? It's Old Norse, a real given name: secret, whisper."
MOON = "Is Runa the, the one that also means moon?"
BACK = "No, that's Luna. Runa is the Old Norse one: secret, whisper, a given name."
#: A line of its own on the subject that never reached the room.
UNHEARD = "How about Rowan, the tree name, the genuine second?"
ASK_WORKING_SLOT = "ask_working"
TALK_AT = "talk_at"
RESTATE_ASK = "write one line REFLECT STANDING:"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "ask-926.db") as handle:
        yield handle


def turn(store: Any, role: str, text: str, at: float, *, outcome: str | None = None,
         run_id: str = "") -> int:
    row: dict[str, Any] = {"session_id": SESSION, "role": role, "text": text,
                           "run_id": run_id or f"r-{at:.0f}"}
    if role == "user":
        row["source"] = "voice"
    if outcome is not None:
        row["speech_outcome"] = outcome
    ident = int(store.append("turns", row, writer="test-926"))
    #: The store stamps `ts`; the row is set back to the hour it stands for.
    store._conn.execute("UPDATE turns SET ts = ? WHERE id = ?", (iso(at), ident))
    return ident


def the_ask(store: Any, now: float, *, state: str = asked.OPEN) -> dict[str, Any]:
    """t55029 as the store held it on 12-09: his words (a greeting among
    them), standing text and notes; asked two days before `now`."""
    asked_at = now - 2 * 86400.0
    _, item = asked.ask(store, what=WHAT, now=asked_at, session=SESSION, subject=NAME)
    st = asked.load(store)
    held = asked.find(st, asked.key_of(item))
    held[asked.HIS] = [{"turn": t, "at": round(asked_at + 60.0 * i, 3), "text": x}
                       for i, (t, x) in enumerate(HIS_WORDS)]
    held[asked.STANDING_TEXT] = STANDING
    held[asked.STANDING_AT] = round(asked_at + 600.0, 3)
    held["notes"] = [{"at": round(asked_at + 600.0, 3), "kind": "reflect", "text": t}
                     for t in NOTES]
    held["last_pass_at"] = round(asked_at + 600.0, 3)
    if state == asked.TOLD:
        held["state"] = asked.TOLD
        held["came_to"] = {"at": round(asked_at + 700.0, 3), "text": "Runa, first."}
        held["told_at"] = round(asked_at + 800.0, 3)
    write_state(store, asked.STATE, st, writer=asked.WRITER)
    #: BRIEF 943 (d): a row seeded around its writer takes its standing row too.
    asked.write_standing_row(store, st)
    return held


def working(store: Any, words: str) -> str:
    """The reply's tail for his turn `words`, as the engine builds it."""
    built = ContextAssembler(PROMPTS, count_tokens=lambda t: len(t.split()),
                             live=LiveBlockSource(store), history=HistorySource(store))
    ctx = built.build(words, session_id=SESSION,
                      ahead=built.take_ahead(SESSION, user_text=words, pending=words))
    return next((b.text for b in ctx.slots if b.name == ASK_WORKING_SLOT), "")


#: PLANNING'S RULINGS (12-10): the block ENDS with what he already knows,
#: built in code from its heard lines and his replies: the fact and the time,
#: at most a few content words naming what was offered, and HIS words
#: verbatim, never a sentence of its own; then the rule, in general terms.
KNOWS_HEAD = "I already told him where I stood on this at "
KNOWS_RULE = ("I speak from there: whether I still hold it, what he said about it, and "
              "anything new since; I do not give it again as if it were news.")


def listed(text: str) -> list[str]:
    """The block's "already told him" statements, in order."""
    return [line for line in text.splitlines() if line.startswith(KNOWS_HEAD)]


def at_words(at: float) -> str:
    return time.strftime("%Y-%m-%d %H:%MZ", time.gmtime(at))


def runs_of_six(line: str) -> set[tuple[str, ...]]:
    w = re.findall(r"[a-z0-9']+", line.lower())
    return {tuple(w[i:i + 6]) for i in range(len(w) - 5)}


def test_a_greeting_rides_no_ask_block(store):
    now = time.time()
    the_ask(store, now)
    #: Its heard line on the subject an hour before is not his greeting's
    #: exchange.
    turn(store, "assistant", BACK, now - 3600.0, outcome="spoken")
    assert working(store, "Hey robot.") == ""


def test_a_turn_on_the_subject_rides_with_the_offer_and_his_question_back(store):
    now = time.time()
    the_ask(store, now)
    hour = now - 3600.0
    turn(store, "user", "Any new thoughts on the name?", hour)
    offer = turn(store, "assistant", OFFER, hour + 5.0, outcome="spoken")
    turn(store, "user", MOON, hour + 20.0)
    back = turn(store, "assistant", BACK, hour + 25.0, outcome="cut")
    text = working(store, "Is Runa still the first name, or has Rowan taken it?")
    rows = {r["id"]: r for r in store.query("turns", where={"id": [offer, back]})}
    newest, older = listed(text)
    assert newest.startswith(f"{KNOWS_HEAD}{at_words(epoch(rows[back]['ts']))} (2 times "
                             f"since {at_words(epoch(rows[offer]['ts']))})"), text
    assert newest.endswith("he said nothing back."), text
    assert older.startswith(f"{KNOWS_HEAD}{at_words(epoch(rows[offer]['ts']))}"), text
    assert "Runa" in older and older.endswith(f"he answered: \u00ab{MOON}\u00bb."), text


def test_a_silent_or_cancelled_line_of_its_own_is_not_listed(store):
    now = time.time()
    the_ask(store, now)
    hour = now - 3600.0
    turn(store, "assistant", UNHEARD, hour, outcome="silent")
    offer = turn(store, "assistant", OFFER, hour + 30.0, outcome="spoken")
    turn(store, "assistant", UNHEARD + " Rowan, really.", hour + 60.0, outcome="cancelled")
    turn(store, "assistant", "Rowan again: the tree name, the genuine second.", hour + 90.0)
    text = working(store, "Is Runa still the first name, or has Rowan taken it?")
    at = epoch(store.query("turns", where={"id": offer})[0]["ts"])
    got = listed(text)
    assert len(got) == 1 and got[0].startswith(f"{KNOWS_HEAD}{at_words(at)} (once)"), text


def test_a_told_ask_with_new_words_of_his_gets_a_pass_that_restates(store):
    now = time.time()
    item = the_ask(store, now, state=asked.TOLD)
    key = asked.key_of(item)
    got, _ = asked.place_talk(store, key, turn=59420, said="Still Runa, huh?",
                              at=now - 60.0, now=now - 60.0)
    assert got == "placed"
    picked = asked.next_to_work(store, now)
    assert picked is not None and picked["key"] == key, picked
    assert dict(asked.held_wants(store, now)).get(asked.WANT_PREFIX + item["id"], 0.0) > 0.0
    assert RESTATE_ASK in asked.pass_observation(store, key, now=now)
    stands = "Runa holds, and he keeps coming back to it; Rowan is second."
    assert asked.note_pass(store, key, noted=[f"REFLECT STANDING: {stands}",
                                              "REFLECT Runa is not Luna."], now=now)
    after = asked.by_key(store, key)
    assert after[asked.STANDING_TEXT] == stands
    assert asked.next_to_work(store, now + 1.0) is None, "his words count as seen"


@pytest.mark.asyncio
async def test_a_greeting_is_not_placed_on_any_ask(store):
    from brain.mind_loop.curiosity_answers import AnswerJudge

    from tests.rules.test_888_the_talk_on_an_ask_reaches_it_and_its_working_rides import TierB

    now = time.time()
    name = the_ask(store, now)
    _, trip = asked.ask(store, what="think about where we should go for the trip",
                        now=now - 600.0, session=SESSION, subject=TRIP)
    st = asked.load(store)
    asked.find(st, asked.key_of(trip))[asked.HIS] = [
        {"turn": 57100, "at": round(now - 500.0, 3), "text": "Hello robot, Lisbon maybe."}]
    write_state(store, asked.STATE, st, writer=asked.WRITER)
    asked.write_standing_row(store, st)  # BRIEF 943 (d)
    app = AnswerJudge(store, TierB(), hold=lambda: None, now=time.time, session_id=SESSION)
    for heard, said in (("Hey robot.", "Hey! Good to see you."),
                        ("Morning, robot.", "Morning! How did you sleep?")):
        turn(store, "user", heard, time.time(), run_id=f"r-{heard}")
        turn(store, "assistant", said, time.time(), outcome="spoken", run_id=f"r-{heard}")
        assert app.exchange(heard=heard, said=said, who="Ryan", run_id=f"r-{heard}",
                            session_id=SESSION, final=True)
        await app.task
    placed = {i["id"]: i.get(TALK_AT) for i in asked.items(store)}
    assert placed == {name["id"]: None, trip["id"]: None}, placed


#: PLANNING'S FIX (12-10): the content words of the ask's OWN subject and
#: question match whatever the lexicon says of their commonness; the block's
#: own line keeps a turn about something else from bringing it up.
OFF_TOPIC_RULE = "If what he just said is not about this, I do not bring it up."


def test_his_new_thoughts_on_the_name_ride_the_block(store):
    the_ask(store, time.time())
    text = working(store, "Any new thoughts on the name?")
    assert STANDING in text, text


def test_a_word_of_one_asks_subject_rides_only_that_ask(store):
    now = time.time()
    the_ask(store, now)
    _, trip = asked.ask(store, what="think about where we should go for the trip",
                        now=now - 600.0, session=SESSION, subject=TRIP)
    st = asked.load(store)
    asked.find(st, asked.key_of(trip))[asked.STANDING_TEXT] = "Lisbon leads; Porto next."
    write_state(store, asked.STATE, st, writer=asked.WRITER)
    asked.write_standing_row(store, st)  # BRIEF 943 (d)
    text = working(store, "What's the name of that song that's playing?")
    assert STANDING in text and "Lisbon" not in text, text
    assert OFF_TOPIC_RULE in text, text
    assert "Runa" not in working(store, "Book the trip for Friday then?")


def test_the_blocks_last_lines_say_what_he_knows_then_the_rule(store):
    now = time.time()
    the_ask(store, now)
    hour = now - 3600.0
    turn(store, "user", "Any new thoughts on the name?", hour)
    offer = turn(store, "assistant", OFFER, hour + 5.0, outcome="spoken")
    turn(store, "user", MOON, hour + 20.0)
    text = working(store, "Any new thoughts on the name?")
    at = epoch(store.query("turns", where={"id": offer})[0]["ts"])
    last = text.splitlines()[-2:]
    assert last[0].startswith(f"{KNOWS_HEAD}{at_words(at)}") and last[0].endswith(
        f"he answered: \u00ab{MOON}\u00bb.") and last[1] == KNOWS_RULE, text


def test_no_line_of_the_block_repeats_six_words_of_its_own_spoken_line(store):
    now = time.time()
    the_ask(store, now)
    hour = now - 3600.0
    turn(store, "user", "Any new thoughts on the name?", hour)
    turn(store, "assistant", OFFER, hour + 5.0, outcome="spoken")
    turn(store, "user", MOON, hour + 20.0)
    turn(store, "assistant", BACK, hour + 25.0, outcome="spoken")
    text = working(store, "Any new thoughts on the name?")
    own = runs_of_six(OFFER) | runs_of_six(BACK)
    assert [ln for ln in text.splitlines() if runs_of_six(ln) & own] == [], text
    assert own and listed(text), text
