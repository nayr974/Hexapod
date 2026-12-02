"""BRIEF 730: WHAT IT HAS REACHES THE AGENDA (landing B of the redesign of what it
brings up, `docs/research/what-it-brings-up-design-2026-12-01.md` 3.3, 3.4 and
7 row B).

Three producers on the existing agenda, each an agenda writer on the existing
collect, every item worded by 728's telling frame. This file holds the first
landing, FOUND, and what rides it:

* CARRIED FROM 728: `last_bid`'s cause line and its wordless-act line (an act
  with nothing behind it) are first person, him in the third, never "you";
* a question it resolved by search yields one telling and not a second;
* a sourced detail written by the pass after a conversation yields an item at
  once, linked to that talk, its grounds the URL and the turn of his that
  raised it.

Each test failed first on the code before 730 (`ecb7b319b`). Fixture text only;
the store is a tmp one.
"""

from __future__ import annotations

import time

import pytest
from brain.store import Store

from .test_728_it_tells_what_it_has import WANT, _second_person


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


# ------------------------------------------- carried from 728: last_bid's two lines

SEEN = "a mug was set down on the desk"


def _wordless_row(*, state: str, cause: dict | None = None, rung: int | None = None,
                  words: str = "") -> dict:
    from brain.social import last_bid

    return {"delivered": True, "state": state, "at": time.time() - 30.0,
            "rung": sorted(last_bid.SLOT_RUNGS)[-1] if rung is None else rung,
            "who": "id:Ryan", "parts": ["glance", "emotion"],
            **({"cause": cause} if cause else {}), **({"words": words} if words else {})}


@pytest.mark.parametrize("kind", ["curiosity", "rhythm", "mull", "attention", "event"])
def test_the_cause_line_is_first_person_with_him_in_the_third(kind):
    """Planning's 730 ruling (from 728's ruling 2): the line after a wordless
    act with a cause said "You looked over ... because this was on your mind
    ... You had nothing more to tell than that. If asked what's up or why,
    that is your true answer." -- the second person the 728 frame took out."""
    from brain.social import last_bid

    row = _wordless_row(state=last_bid.STATE_CAUSE,
                        cause={"kind": kind, "opening": "arrival"}, words=WANT)
    line = last_bid.line(row, now=time.time())
    assert line and WANT in line, line
    assert line.startswith("I "), line
    assert _second_person(line, note=WANT) == [], line
    plain = last_bid.line(_wordless_row(state=last_bid.STATE_CAUSE,
                                        cause={"kind": kind, "opening": "attentive_episode"}),
                          now=time.time())
    assert _second_person(plain) == [], plain


@pytest.mark.parametrize("opening", ["", "attentive_episode", "ambient_gate", "noticed"])
def test_the_wordless_act_with_nothing_behind_it_is_first_person(opening):
    """The act with nothing recorded behind it ("You flashed your eyes ...
    because you heard talk in the room; there was nothing more behind it")."""
    from brain.social import last_bid

    row = _wordless_row(state=last_bid.STATE_NONE,
                        cause={"opening": opening} if opening else None)
    line = last_bid.line(row, now=time.time())
    assert line and line.startswith("I "), line
    assert _second_person(line) == [], line
    assert "my true answer" in line


# ------------------------------------------------------------------ 1. FOUND

QUESTION = "which of the Star Trek Secret Lair cards are reversible"
FOUND_TEXT = ("Nine of the 35 Star Trek Secret Lair cards are reversible, so each "
              "needs a side chosen before it is sleeved")
URL = "https://mtg.fandom.com/wiki/Reversible_card"


def _his_turn(store, text: str, *, at: float, session: str = "reachy",
              role: str = "user", source: str | None = "voice") -> int:
    """A turn, stamped at `at` (the store stamps now; the row is moved back)."""
    import sqlite3

    from mind.common import iso

    tid = int(store.append("turns", {"session_id": session, "role": role,
                                     **({"source": source} if source else {}),
                                     "text": text, "turn_seq": 1}, writer="test"))
    con = sqlite3.connect(store.path)
    try:
        con.execute("UPDATE turns SET ts = ? WHERE id = ?", (iso(at), tid))
        con.commit()
    finally:
        con.close()
    return tid


def _question(store, *, at: float) -> str:
    from mind import curiosity

    return curiosity.add(store, QUESTION, now=at)["key"]


def _items(store, *, now: float) -> list:
    from mind import found

    return [i for i in found.agenda_items(store, now=now) if i.origin == "found"]


def test_a_question_resolved_by_search_yields_one_telling_and_not_a_second(store):
    """A RESOLVE with a URL source (the inner life's pass) is a `found` item
    whose note is what it found; it is the same one item at every collect, and
    once spoken it is told and never offered again."""
    from brain.mind_loop import inner_life
    from brain.social import perform

    from mind import agenda, telling

    at = time.time() - 3600.0
    key = _question(store, at=at - 60.0)
    assert inner_life._detail_curiosity(
        store, {"key": key, "text": FOUND_TEXT, "source": URL}, now=at - 30.0,
        stamp={"pass": "quiet"})
    assert inner_life._resolve_curiosity(store, {"key": key, "source": URL}, now=at,
                                         stamp={"pass": "quiet"})
    now = at + 600.0
    first = _items(store, now=now)
    assert len(first) == 1, first
    item = first[0]
    assert item.store_key.startswith("found.") and item.family == key
    assert agenda.Item.value.fget(item) > 0
    #: The telling: what it found, worded as read, a `tell`.
    decision = {"origin": "found", "store_key": item.store_key, "agenda_id": item.ident()}
    lines = telling.ground_lines(telling.grounds(store, decision, now=now))
    assert lines and lines[0].startswith("I read (mtg.fandom.com"), lines
    assert telling.form_of(store, decision, now=now) == telling.TELL
    from mind import residents

    assert FOUND_TEXT in residents.note_for_key(store, item.store_key)
    #: Not a second: the next collect offers the same one item.
    again = _items(store, now=now + 600.0)
    assert [i.ident() for i in again] == [item.ident()]
    #: Told once: spoken, it is marked and offered no more.
    state = agenda.load(store, now=now)
    agenda.add(state, item, now=now)
    agenda.save(store, state)
    assert perform._tell_produced(store, decision, at=now + 700.0)
    assert _items(store, now=now + 1200.0) == []
    assert all(r.get("origin") != "found"
               for r in agenda.load(store, now=now + 1200.0).get("items") or ())


def test_a_resolve_without_a_url_and_a_detail_from_another_pass_make_nothing(store):
    from brain.mind_loop import inner_life

    at = time.time() - 3600.0
    key = _question(store, at=at - 60.0)
    turn = _his_turn(store, "They are all foils, every one of them", at=at - 30.0)
    #: A detail from a quiet pass stays a topic's work (two-work bar).
    assert inner_life._detail_curiosity(
        store, {"key": key, "text": FOUND_TEXT, "source": URL}, now=at - 20.0,
        stamp={"pass": "quiet"})
    #: A RESOLVE from his turn is his answer, not a lookup.
    assert inner_life._resolve_curiosity(store, {"key": key, "source": f"turn:{turn}"},
                                         now=at, stamp={"pass": "quiet"})
    assert _items(store, now=at + 600.0) == []


def test_a_sourced_detail_after_a_talk_is_an_item_at_once_linked_to_that_talk(store):
    """The pass that follows a conversation writes a sourced DETAIL; the
    harvester offers it at the next collect (one piece of work: no topic would
    yet), its grounds the URL and the turn of his that raised it, and the
    item carries the talk it came from."""
    from brain.mind_loop import inner_life

    from mind import found, telling, topics

    at = time.time() - 1800.0
    key = _question(store, at=at - 900.0)
    _his_turn(store, "Remind me to grab more sleeves later", at=at - 400.0)
    raised = _his_turn(store, "I wonder which of the Star Trek cards are reversible",
                       at=at - 200.0)
    counts = inner_life.apply_effects(
        store, [{"kind": "DETAIL", "key": key, "text": FOUND_TEXT, "source": URL}],
        now=at, session_id="reachy", run_id="r-730", trigger="conversation_ended",
        talk_end=at - 120.0)
    assert counts.get("DETAIL") == 1, counts
    #: No topic offers it yet (one piece of work).
    assert not [i for i in topics.agenda_items(store, now=at + 60.0) if i.store_key == key]
    items = _items(store, now=at + 60.0)
    assert len(items) == 1, items
    item = items[0]
    entry = found.by_key(store, item.store_key)
    assert entry["kind"] == "after_talk" and entry["turn"] == raised
    assert entry["talk"] == {"session": "reachy", "ended_at": round(at - 120.0, 3)}
    assert "after the talk" in item.why
    lines = telling.ground_lines(telling.grounds(
        store, {"origin": "found", "store_key": item.store_key}, now=at + 60.0))
    assert lines[0].startswith("I read (mtg.fandom.com")
    assert any(line.startswith("he told me on ") and "reversible" in line for line in lines), lines
    #: Fresh for hours, not days: a day later it is worth less, by `fresh`.
    later = _items(store, now=at + 20 * 3600.0)
    assert later and later[0].value < item.value


def test_a_lookup_told_as_i_looked_it_up_is_speakable_and_narrating_a_check_is_not():
    """The bench's first found line ("I looked up korma after we talked. The
    word just means braised ...") was refused as narration of checking: the
    announcement a lookup is told with (design 3.3, "I looked that up") was
    the same pattern as "looking it up". The past tense is a report; the
    present still narrates."""
    from brain.social import l4

    note = "What I looked up after we talked: korma means braised in yogurt"
    for line in ("I looked up korma after we talked. The word just means braised.",
                 "I looked it up: korma just means braised in yogurt."):
        assert l4.unspeakable(line, subject="korma", note=note) == "", line
    for line in ("Let me look it up, korma might mean braised.",
                 "I'm looking it up now: korma means braised.",
                 "I'll look that up, korma is braised I think."):
        assert l4.unspeakable(line, subject="korma", note=note) == l4.UNSPEAKABLE_NARRATION


@pytest.mark.asyncio
async def test_no_store_read_is_added_on_the_loop_by_a_found_item(store) -> None:
    """A found item priced in the served tick (557's read spy, 650's served
    tick): its note's row is read ahead, on the worker thread. RED before:
    `get state mind.found` <- `found.note` <- `note_for_key` <- `_offer_words`
    read on the loop."""
    from brain.store import read_ahead as ra

    from mind import agenda, found
    from tests.rules.test_650_the_moments_subject_matching_does_not_hold_the_loop import (
        _rig,
        _served,
    )

    wall = time.time()
    _his_turn(store, "the star trek cards came today", at=wall - 3000.0)
    store.set("state", found.STATE, {"json": {"cursor": 1, "entries": [
        {"id": "e1", "kind": "resolved", "key": "curiosity.x", "question": "q",
         "text": "nine of the 35 cards are reversible", "url": "https://x.example/a",
         "at": wall - 60.0, "told_at": None}]}}, writer="test")
    agenda.offer(store, agenda.Item(subject="e1 cards", origin="found", value_asked=8.0,
                                    store_key="found.e1"), now=wall - 30.0)
    row = next(r for r in store.get("state", agenda.STATE)["json"]["items"]
               if r.get("store_key") == "found.e1")
    cand = agenda.to_candidate(row, now=wall)
    slow, ahead, gate = await _rig(store, [wall])
    ra.LOOP_READS.clear()
    slow.arm()
    await _served(ahead, gate, lambda: gate.price(cand, episode="e1", present=["id:Ryan"]))
    assert not ra.LOOP_READS, list(ra.LOOP_READS)
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"
