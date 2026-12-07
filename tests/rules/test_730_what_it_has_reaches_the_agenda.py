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
from typing import Any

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
    assert inner_life._resolve_curiosity(store, {"key": key, "source": f"turn:{turn}",
                                                 #: BRIEF 879 (b): the statement
                                                 "statement": "the Secret Lair cards "
                                                 "reversible: they are all foils, "
                                                 "every one of them"},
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


# -------------------------------------------------------------- 3. FOLLOW-UPS


@pytest.fixture()
def him(monkeypatch):
    """His roster key, as the live roster gives it (`people.roster_key_for`)."""
    from mind import people

    monkeypatch.setattr(people, "roster_key_for", lambda store, name, **kw: ("id:Ryan", ""))
    return "id:Ryan"


def _arrives(store, *, at: float, key: str = "id:Ryan") -> None:
    """Perception's arrival row for him (`person.enter`), stamped at `at`."""
    import sqlite3

    from mind.common import iso

    rid = store.append("ledger", {"source": "perception", "json": {
        "event": "person.enter", "at": iso(at), "key": key}}, writer="test")
    con = sqlite3.connect(store.path)
    try:
        con.execute("UPDATE ledger SET ts = ? WHERE id = ?", (iso(at), rid))
        con.commit()
    finally:
        con.close()


def test_a_plan_with_a_day_yields_a_follow_up_due_after_it_when_he_is_next_there(store, him):
    """A durable intent of his ("thursday", said on a Monday) is a follow-up
    due from the end of that Thursday, offered when he is next there after it
    (perception's `person.enter`), flagged private by default (a plan), an
    `ask`."""
    import datetime as dt
    from zoneinfo import ZoneInfo

    from mind.common import DEFAULT_TZ, write_state

    from mind import followups, telling

    zone = ZoneInfo(DEFAULT_TZ)
    today = dt.datetime.fromtimestamp(time.time(), zone).date()
    monday = today - dt.timedelta(days=today.weekday() + 7)
    thursday = monday + dt.timedelta(days=3)
    said = dt.datetime(monday.year, monday.month, monday.day, 10, tzinfo=zone).timestamp()
    write_state(store, followups.DURABLE_STATE, {"intents": [
        {"ts": said, "date": monday.isoformat(), "speaker": "speaker_1",
         "text": "I've got the clinic on Thursday morning", "intent": "go to the clinic",
         "when_hint": "thursday", "status": "open", "id": "go to the clinic"},
        {"ts": said, "date": monday.isoformat(), "text": "I should tidy up some day",
         "intent": "tidy up", "status": "open", "id": "tidy up"}]}, writer="test")
    end = dt.datetime(thursday.year, thursday.month, thursday.day, tzinfo=zone).timestamp() \
        + 86400.0
    _arrives(store, at=end - 7200.0)
    #: Not due yet; then due, but he has not been there since.
    assert followups.agenda_items(store, now=end - 3600.0) == []
    assert followups.agenda_items(store, now=end + 3600.0) == []
    _arrives(store, at=end + 5 * 3600.0)
    items = followups.agenda_items(store, now=end + 5 * 3600.0 + 60.0)
    assert len(items) == 1, items
    item = items[0]
    assert item.origin == "followup" and item.value > 0
    assert item.private == followups.FLAG_PLAN
    entry = followups.by_key(store, item.store_key)
    assert entry["due_at"] == end and entry["day"] == thursday.isoformat()
    decision = {"origin": "followup", "store_key": item.store_key}
    assert telling.form_of(store, decision, now=end) == telling.ASK
    from mind import residents

    note = residents.note_for_key(store, item.store_key)
    assert note.startswith("He told me he would go to the clinic") and note.endswith("?")


def test_an_ended_event_of_his_own_calendar_yields_one_and_a_public_one_none(store, him):
    """Offered while the scene holds him; flagged private (his calendar)."""
    from mind.common import iso

    from mind import followups

    now = time.time()
    events = [{"calendar": "personal", "public": False, "title": "Dentist", "day": "x",
               "all_day": False, "start": iso(now - 7200.0), "end": iso(now - 3600.0),
               "time": "9:00 AM"},
              {"calendar": "personal", "public": False, "title": "Later thing", "day": "x",
               "all_day": False, "start": iso(now + 3600.0), "end": iso(now + 7200.0)},
              {"calendar": "city", "public": True, "title": "Market", "day": "x",
               "all_day": True, "start": iso(now - 2 * 86400.0)}]
    store.set("state", followups.CACHE_KEY, {"json": {"events": events}}, writer="test")
    assert followups.agenda_items(store, now=now) == [], "not while he is away"
    store.set("state", "social.scene", {"json": {"people": [{"who": him}]}}, writer="test")
    items = followups.agenda_items(store, now=now)
    assert [followups.by_key(store, i.store_key)["about"] for i in items] == ["Dentist"]
    assert items[0].private == followups.FLAG_CALENDAR
    assert "How did Dentist go?" in followups.note(store, items[0].store_key)


def test_the_calendar_row_carries_its_end():
    import datetime as dt
    from zoneinfo import ZoneInfo

    from brain.integrations import ical

    zone = ZoneInfo("America/Vancouver")
    start = dt.datetime(2026, 12, 3, 9, 0, tzinfo=zone)
    text = ("BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:1\nSUMMARY:Clinic\n"
            "DTSTART;TZID=America/Vancouver:20261203T090000\n"
            "DTEND;TZID=America/Vancouver:20261203T103000\nEND:VEVENT\nEND:VCALENDAR\n")
    rows = ical.parse_events(text, calendar="personal", public=False,
                             start=start - dt.timedelta(hours=5),
                             end=start + dt.timedelta(days=1), tz=zone)
    want = (start + dt.timedelta(minutes=90)).astimezone(dt.UTC)
    assert rows[0]["end"] == want.isoformat().replace("+00:00", "Z")


SESSION_LIVE = "reachy"


def test_a_cite_to_a_turn_that_is_not_his_is_refused(store):
    """The night's call names follow-ups by the turn ids they rest on; each
    cite is checked in code. One citing a robot line, an overheard line or a
    bench session's turn, or no turn, is refused whole; one citing his voice
    turns on the live session is kept, with its flag and every turn quoted."""
    from mind import followups

    now = time.time()
    his = _his_turn(store, "My sister is having surgery on Friday", at=now - 3600.0)
    his2 = _his_turn(store, "The surgery is at the general hospital", at=now - 3550.0)
    robot = _his_turn(store, "I hope your sister's surgery goes well", at=now - 3500.0,
                      role="assistant", source=None)
    heard = _his_turn(store, "someone talking about surgery", at=now - 3400.0,
                      source="overheard")
    bench = _his_turn(store, "My sister is having surgery", at=now - 3300.0,
                      session="bench-730-x")

    def one(**kw):
        base = {"about": "his sister's surgery", "ask": "How did your sister's surgery go?",
                "turns": [his, his2], "flag": "health", "when": "", "matters": "person",
                "why": "his sister"}
        return {"followups": [dict(base, **kw)]}

    kept, refused = followups.accept(store, one(), session=SESSION_LIVE, now=now,
                                     day="2026-12-01")
    assert len(kept) == 1 and kept[0]["flag"] == "health" and kept[0]["cites"] == [his, his2]
    assert [q["id"] for q in kept[0]["said"]] == [his, his2], "every turn quoted"
    for bad in ([his, robot], [heard], [bench], []):
        kept, refused = followups.accept(store, one(turns=bad), session=SESSION_LIVE,
                                         now=now, day="2026-12-01")
        assert kept == [] and len(refused) == 1, bad


def test_a_weak_cite_is_refused(store):
    """Planning's ruling (a): "Long and wet." cited for card protectors: his
    turn, and no subject word of the item in it."""
    from mind import followups

    now = time.time()
    wet = _his_turn(store, "Long and wet.", at=now - 3600.0)
    sleeves = _his_turn(store, "I bought matte sleeves for the Magic cards", at=now - 3000.0)
    payload = {"followups": [
        {"about": "Buying Magic: The Gathering card protectors", "turns": [wet],
         "ask": "Did you finish sleeving those Magic cards?", "flag": "none",
         "matters": "plan", "why": "a purchase"},
        {"about": "Buying Magic: The Gathering card protectors", "turns": [sleeves],
         "ask": "Did you finish sleeving those Magic cards?", "flag": "none",
         "matters": "plan", "why": "a purchase"}]}
    kept, refused = followups.accept(store, payload, session=SESSION_LIVE, now=now,
                                     day="2026-12-01")
    assert [k["cites"] for k in kept] == [[sleeves]]
    assert refused[0]["turns"] == [wet] and "subject word" in refused[0]["why"]
    #: With a strong cite beside it, the weak one is dropped and not quoted;
    #: a three-letter word ("dad") is a subject word.
    dad = _his_turn(store, "Give me a reminder at one thirty to call my dad", at=now - 900.0)
    payload = {"followups": [
        {"about": "Call to his dad", "turns": [dad, wet], "ask": "Did you reach your dad?",
         "flag": "person", "matters": "person", "why": "his dad"}]}
    kept, refused = followups.accept(store, payload, session=SESSION_LIVE, now=now,
                                     day="2026-12-01")
    assert refused == [] and kept[0]["cites"] == [dad] and kept[0]["dropped_cites"] == [wet]
    assert [q["id"] for q in kept[0]["said"]] == [dad]


def test_the_nightly_call_asks_for_few_ranked_and_due_the_next_morning(store, monkeypatch,
                                                                         him):
    """One call over his turns of the day (none of the robot's), at most three,
    each with why it matters; the rank is the consequence weight, so the gate
    orders them; each is due the next morning and offered when he is next
    there, never all at local midnight; a held calendar follow-up the call
    says is plainly not private is cleared."""
    import datetime as dt
    from zoneinfo import ZoneInfo

    from mind.common import DEFAULT_TZ

    from mind import becoming, followups

    zone = ZoneInfo(DEFAULT_TZ)
    day = dt.datetime.fromtimestamp(time.time(), zone).date() - dt.timedelta(days=2)
    noon = dt.datetime(day.year, day.month, day.day, 12, tzinfo=zone).timestamp()
    t1 = _his_turn(store, "I have a job interview at Telus on Thursday", at=noon)
    t2 = _his_turn(store, "My dad is coming to visit next week", at=noon + 60.0)
    _his_turn(store, "Good luck with that", at=noon + 10.0, role="assistant", source=None)
    state = followups.load(store)
    state["entries"] = [{"id": "ev1", "kind": "event", "about": "Haircut", "flag": "calendar",
                         "due_at": noon - 3600.0, "told_at": None}]
    followups.save(store, state)
    seen = {}

    def call_json(digest, messages, schema, **kw):
        seen["messages"] = messages
        return {"followups": [
            {"about": "the Telus job interview", "ask": "How did the interview go?",
             "turns": [t1], "flag": "work", "when": "", "matters": "plan",
             "why": "a job he wants"},
            {"about": "his dad's visit", "ask": "Is your dad still coming to visit?",
             "turns": [t2], "flag": "person", "when": "", "matters": "person",
             "why": "his dad"},
            {"about": "made up", "ask": "?", "turns": [t1 + 99], "flag": "none",
             "matters": "plan", "why": "x"},
            {"about": "a fourth", "ask": "?", "turns": [t1], "flag": "none",
             "matters": "plan", "why": "x"}],
            "not_private": ["ev1"]}, ""

    monkeypatch.setattr(becoming, "call_json", call_json)
    out = followups.nightly(store, type("D", (), {"session_id": SESSION_LIVE})(), day)
    assert out["kept"] == 2 and out["refused"] == 1, out
    system, user = seen["messages"][0]["content"], seen["messages"][-1]["content"]
    assert "At most 3" in system and "did you get any sleep" in system
    assert f"[turn {t1} " in user and "Good luck" not in user and "[ev1] Haircut" in user
    entries = {e["id"]: e for e in followups.load(store)["entries"]}
    assert entries["ev1"]["flag"] == "", "cleared by the call"
    talk = [e for e in entries.values() if e["kind"] == "talk"]
    morning = followups.morning_after(day)
    assert all(e["due_at"] == morning for e in talk)
    assert [e["consequence"] for e in talk] == [1.0, 0.85]
    #: Due the next morning, not offered until he is there after it.
    assert followups.agenda_items(store, now=morning + 60.0) == []
    _arrives(store, at=morning + 1800.0)
    items = followups.agenda_items(store, now=morning + 1900.0)
    by = {followups.by_key(store, i.store_key)["about"]: i.value for i in items}
    assert by["the Telus job interview"] > by["his dad's visit"]


def _followup_candidate(store, *, wall: float, flag: str = "health"):
    from mind import agenda, followups

    entry = {"id": "f730", "kind": "talk", "about": "his sister's surgery",
             "ask": "How did your sister's surgery go?", "cites": [], "said": "",
             "day": "x", "due_at": wall - 60.0, "flag": flag, "told_at": None}
    state = followups.load(store)
    state["entries"] = [entry]
    followups.save(store, state)
    item = agenda.Item(subject="f730 his sister's surgery", origin="followup",
                       target="id:Ryan", value_asked=8.0, store_key="followup.f730",
                       private=flag)
    agenda.offer(store, item, now=wall - 30.0)
    row = next(r for r in store.get("state", agenda.STATE)["json"]["items"]
               if r.get("store_key") == "followup.f730")
    assert row.get("private", "") == flag
    return agenda.to_candidate(row, now=wall)


def test_a_flagged_follow_up_pays_the_weight_with_someone_else_here_and_none_in_the_talk(
        store):
    """His ruling (answer 5): "It holds them, unless topics that are already in
    discussion." The same candidate, priced three ways: alone with him (no
    weight), with another person present (10.0 on the floor, `held_by`
    private when it is what holds it), and with another person present while
    its subject is in the open exchange (no weight). An unflagged one never
    pays it."""
    from brain.social import moment as moment_mod

    from mind import followups
    from tests.rules.test_557_the_social_moment_reads_the_store_off_the_loop import (
        _plain_gate,
    )

    wall = time.time()
    _his_turn(store, "what a day", at=wall - 3000.0)
    cand = _followup_candidate(store, wall=wall)
    assert cand.meta.get("private") == "health"
    alone = _plain_gate(store, wall).price(cand, episode="e1", present=["id:Ryan"])
    guest = _plain_gate(store, wall).price(cand, episode="e1",
                                           present=["id:Ryan", "anon:7"])
    assert alone.get("private") == 0.0 and guest["private"] == followups.PRIVATE_W
    assert guest["floor"] == pytest.approx(alone["floor"] + followups.PRIVATE_W)
    assert guest["pressures"][moment_mod.PRIVATE_HELD_BY] == followups.PRIVATE_W
    #: In the talk: he just said it himself.
    _his_turn(store, "my sister's surgery went fine actually", at=wall - 20.0)
    talk = _plain_gate(store, wall).price(cand, episode="e1", present=["id:Ryan", "anon:7"])
    assert talk["private"] == 0.0 and "in the talk" in talk["private_why"]
    #: Unflagged: nothing.
    plain = _followup_candidate(store, wall=wall, flag="")
    got = _plain_gate(store, wall).price(plain, episode="e1", present=["id:Ryan", "anon:7"])
    assert "private" not in got and moment_mod.PRIVATE_HELD_BY not in got["pressures"]


@pytest.mark.asyncio
async def test_no_store_read_is_added_on_the_loop(store) -> None:
    """A found and a flagged follow-up item priced in the served tick
    (557's read spy, 650's served tick): every read their notes and the
    private weight need is taken ahead, on the worker thread. RED before 730:
    `get state mind.followups` (and the others) read on the loop."""
    from brain.store import read_ahead as ra

    from mind import agenda, found
    from tests.rules.test_650_the_moments_subject_matching_does_not_hold_the_loop import (
        _rig,
        _served,
    )

    wall = time.time()
    _his_turn(store, "my sister's surgery is tomorrow", at=wall - 3000.0)
    flagged = _followup_candidate(store, wall=wall)

    store.set("state", found.STATE, {"json": {"cursor": 1, "entries": [
        {"id": "e1", "kind": "resolved", "key": "curiosity.x", "question": "q",
         "text": "the reversible cards are nine of 35", "url": "https://x.example/a",
         "at": wall - 60.0, "told_at": None}]}}, writer="test")
    for key, origin in (("found.e1", "found"),):
        agenda.offer(store, agenda.Item(subject=f"{key} x", origin=origin, value_asked=8.0,
                                        store_key=key), now=wall - 30.0)
    rows_now = store.get("state", agenda.STATE)["json"]["items"]
    cands = [agenda.to_candidate(r, now=wall) for r in rows_now]
    cands = [c for c in cands if c is not None]
    assert {c.meta["origin"] for c in cands} >= {"found", "followup"}
    slow, ahead, gate = await _rig(store, [wall])
    ra.LOOP_READS.clear()
    slow.arm()
    got = await _served(ahead, gate, lambda: [
        gate.price(c, episode="e1", present=["id:Ryan", "anon:7"]) for c in cands])
    assert not ra.LOOP_READS, list(ra.LOOP_READS)
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"
    by = {c.meta["origin"]: g for c, g in zip(cands, got, strict=True)}
    assert by["followup"]["private"] == 10.0
    del flagged


def test_each_producers_note_row_is_the_one_its_note_reads():
    from mind import asked, feed, followups, found, interests, position, reach

    #: BRIEF 752: and the interest producer's (an interest's row, a taste's).
    assert reach.NOTE_ROWS == {found.KEY_PREFIX: found.STATE,
                               followups.KEY_PREFIX: followups.STATE,
                               feed.KEY_PREFIX: feed.STATE,
                               interests.KEY_PREFIX: interests.STATE,
                               interests.KEY_PREFIX + interests.TASTE_PREFIX:
                                   "mind.opinions",
                               #: BRIEF 859: his ask's note.
                               asked.KEY_PREFIX: asked.STATE,
                               #: BRIEF 867: a view of its own to tell.
                               position.TELL_PREFIX: position.TELL_STATE}
    assert set(reach.TOLD_ONCE) == {found.ORIGIN, followups.ORIGIN, feed.ORIGIN,
                                    interests.ORIGIN, asked.ORIGIN, position.TELL_ORIGIN}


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




# ---------------------------------- 3. FOLLOW-UPS, as revised by planning (12-02)

#: The two spoken lines of the first follow-ups bench that recounted an
#: exchange their grounds did not hold, with the grounds they were handed.
RECOUNTED = (
    ("Hey — you said Saturday you were testing my updated personality, and then we "
     "got to butterbot and I forgot to ask how it went. Did the new version pass?",
     ["he told me on Saturday 28 November: “We're testing your updated personality, OG.”"]),
    ("You were asking about a gift for an eighteen-year-old, and we left it at "
     "headphones or a gift card. Did you figure out what to get for the kid?",
     ["he told me on Sunday 29 November: “What do you got for a teenage boy "
      "adolescent for Christmas?”"]),
)


@pytest.mark.parametrize("line,grounds", RECOUNTED)
def test_a_recount_in_we_beyond_its_grounds_is_refused(store, line, grounds):
    """715's check, extended to a recount in "we" and measured against the
    line's grounds: both bench lines are refused. RED before: neither was a
    recount (`claims` read only "you said"/"I asked"), so both were spoken."""
    from brain.social import l4

    from mind import recount

    assert any(c.kind == recount.WE for c in recount.claims(line)), recount.claims(line)
    assert l4.unsupported_recount(store, line, grounds) == l4.UNSPEAKABLE_UNSUPPORTED


def test_a_recount_in_we_its_grounds_hold_passes(store):
    from brain.social import l4

    line = "We talked about the Chef PR and the case key guard. Did the comment go in?"
    grounds = ["he told me on Friday 27 November: “I've been reviewing the chef PR, "
               "the case key guard needs a comment.”"]
    assert l4.unsupported_recount(store, line, grounds) == ""


def test_a_follow_ups_frame_says_it_refers_only_to_its_quotes():
    from brain.social import l4

    frame = l4.words_frame(subject="x", origin="followup", note="He told me X. How did it go?",
                           store_key="followup.f1", grounds=["he told me on Monday: “X”"],
                           form=l4.ASK_FORM)
    assert l4.FOLLOWUP_ONLY_FRAME in frame
    other = l4.words_frame(subject="x", origin="topic", note="n", store_key="curiosity.x",
                           grounds=["he told me on Monday: “X”"])
    assert l4.FOLLOWUP_ONLY_FRAME not in other


# ------------------------------------ 3. FOLLOW-UPS, planning's second rulings (12-02)


def test_a_follow_up_is_for_the_date_it_falls_on_and_says_it_relative_to_now(store, him):
    """Planning's ruling (5), the bench's #9: "Avoiding work tomorrow." said on
    the 30th was asked about on the 1st as "yesterday". The call returns the
    DATE it falls on (said on day D, "tomorrow" is D+1); it is due only after
    that date has passed (the morning after it), never on it; its note says the
    date as it stands to now, computed in code. RED before: due the morning
    after the day he SAID it, which is the day itself, and no date in the note."""
    import datetime as dt
    from zoneinfo import ZoneInfo

    from mind.common import DEFAULT_TZ

    from mind import followups

    zone = ZoneInfo(DEFAULT_TZ)
    said_day = dt.datetime.fromtimestamp(time.time(), zone).date() - dt.timedelta(days=5)
    falls = said_day + dt.timedelta(days=1)
    noon = dt.datetime(said_day.year, said_day.month, said_day.day, 12, tzinfo=zone).timestamp()
    t = _his_turn(store, "Avoiding work tomorrow.", at=noon)
    payload = {"followups": [{"about": "Avoiding work tomorrow", "turns": [t],
                              "ask": "Did the break from work help?", "flag": "work",
                              "matters": "plan", "why": "a day off he planned",
                              "date": falls.isoformat()}]}
    kept, _refused = followups.accept(store, payload, session=SESSION_LIVE, now=noon,
                                      day=said_day.isoformat())
    entry = kept[0]
    assert entry["for_date"] == falls.isoformat()
    assert entry["due_at"] == followups.morning_after(falls), "due after the day, not on it"
    on_the_day = dt.datetime(falls.year, falls.month, falls.day, 9, tzinfo=zone).timestamp()
    assert not followups.offerable(entry, now=on_the_day, there_since=on_the_day)
    after = followups.morning_after(falls) + 3600.0
    assert followups.offerable(entry, now=after, there_since=after)
    note = followups.note_of(entry, now=after)
    assert f"that was for yesterday ({falls.isoformat()})" in note, note
    #: The night's question, written that night, names no day of its own.
    assert followups.undated("How did the transcriber tests go today?") == \
        "How did the transcriber tests go?"
    assert followups.undated("Did you get to call your dad earlier?") == \
        "Did you get to call your dad?"
    later = followups.note_of(entry, now=after + 2 * 86400.0)
    assert f"that was for last {falls:%A}" in later, later


#: The bench's #5, its quoted grounds and its why-it-matters line.
PREMISE_LINE = ("Hey Ryan, did that guard comment get added to the Chef PR, and did we "
                "settle on using the separate generic key?")
PREMISE_GROUNDS = [
    "he told me on Friday 27 November: “Um what was it? I've been reviewing the chef PR.”",
    "he told me on Friday 27 November: “Have a separate guard just for the key and then "
    "just the endpoints that we're expecting the key to come across. Use that guard?”",
    "he told me on Friday 27 November: “API key, I kind of took it as like the intro key. "
    "We could make it a chef's specific one if we wanna to close that public door.”",
    "I worked this out myself: why it matters to him: he decided to tighten it up and "
    "asked for a comment to be left on the PR regarding the guard."]


def test_a_follow_ups_question_that_brings_its_own_premise_is_refused_after_a_retry():
    """Planning's ruling (6), the bench's #5: "generic" is in neither its
    quotes nor its why line. The question is refused (asked once more, then
    not said: a retry reason); the same question without the premise passes.
    RED before: no such check, and the line was spoken."""
    from brain.social import l4

    assert l4.unfounded_question(PREMISE_LINE, PREMISE_GROUNDS) == l4.UNSPEAKABLE_PREMISE
    assert l4.UNSPEAKABLE_PREMISE in l4.RETRY_REASONS
    clean = "Hey Ryan, did that guard comment get added to the Chef PR?"
    assert l4.unfounded_question(clean, PREMISE_GROUNDS) == ""
    #: How a thing turned out is asked with words of its own ("arrived",
    #: "hold up"); a premise is a thing his words do not name.
    antenna = ["he told me: “It'll probably be hot until I can get a replacement. I put "
               "in a warranty request.”"]
    assert l4.unfounded_question("Has the warranty replacement arrived yet?", antenna) == ""
    assert l4.unfounded_question("Did support send a new motor?", antenna) == \
        l4.UNSPEAKABLE_PREMISE
    #: Wired: a follow-up's run is held to it at the remark's terminal.
    l4._note_context("r-730-premise", {"subject": "x", "note": "n"}, store=None,
                     grounds=PREMISE_GROUNDS)
    assert l4.precheck_run("r-730-premise", PREMISE_LINE) == l4.UNSPEAKABLE_PREMISE
    assert l4.precheck_run("r-730-premise", clean) == ""
    l4._forget_run("r-730-premise")


def test_a_follow_up_line_on_the_wrong_day_is_refused():
    """Planning's ruling (5), the re-bench's #9: "You said yesterday you were
    avoiding work." -- he said it two days before (Monday), the day he meant
    was yesterday. A day tied to his saying must be the day he said it; any
    day word must be one the frame's dates make true now. RED before: the
    line passed every check (715 reads "yesterday" as no subject word)."""
    import datetime as dt
    from zoneinfo import ZoneInfo

    from brain.social import l4
    from mind.common import DEFAULT_TZ

    zone = ZoneInfo(DEFAULT_TZ)
    said = dt.date(2026, 11, 30)
    falls = said + dt.timedelta(days=1)
    now = dt.datetime(2026, 12, 2, 7, 10, tzinfo=zone).timestamp()
    grounds = [f"he told me on {said:%A} {said.day} {said:%B}: “Avoiding work tomorrow.”"]
    note = (f"He told me last {said:%A} ({said.isoformat()}) about Avoiding work; that was "
            f"for yesterday ({falls.isoformat()}). Did you manage to stay off work?")
    bad = "You said yesterday you were avoiding work. Did you pull it off?"
    assert l4.wrong_day(bad, grounds, note, now=now) == l4.UNSPEAKABLE_WRONG_DAY
    assert l4.wrong_day("You said Monday you were avoiding work today.", grounds, note,
                        now=now) == l4.UNSPEAKABLE_WRONG_DAY
    for good in ("You said Monday you were avoiding work. Did you pull it off yesterday?",
                 "You were avoiding work yesterday. Did it help?",
                 "Did the day off help?"):
        assert l4.wrong_day(good, grounds, note, now=now) == "", good
    assert l4.UNSPEAKABLE_WRONG_DAY in l4.RETRY_REASONS
    #: The re-bench's #8: "You mentioned a few weeks ago about getting my
    #: antenna replaced", the day after he said it.
    antenna = [f"he told me on {said:%A} {said.day} {said:%B}: “Probably gonna be a few weeks "
               "before we get a replacement for your antenna.”"]
    next_day = dt.datetime(2026, 12, 1, 7, 10, tzinfo=zone).timestamp()
    assert l4.wrong_day("You mentioned a few weeks ago about getting my antenna replaced.",
                        antenna, "", now=next_day) == l4.UNSPEAKABLE_WRONG_DAY
    assert l4.wrong_day("You said a day ago it would be a few weeks. Any update?",
                        antenna, "", now=next_day) == ""
    #: And the fifth bench's: "It's been a couple days since you mentioned".
    assert l4.wrong_day("It's been a couple days since you mentioned the antenna.",
                        antenna, "", now=next_day) == l4.UNSPEAKABLE_WRONG_DAY


def test_a_follow_up_line_that_is_only_a_name_or_has_no_question_or_point_is_refused():
    """Planning's round-3 ruling, the bench's #8: "Allison". A follow-up's
    line that is only a name, or has neither a question nor a point, is asked
    once more, then refused; a question, or a line with a point, passes.
    RED before: "Allison" passed every check and was spoken."""
    from brain.social import l4

    grounds = ["he told me on Saturday 28 November: “Allison says there's something "
               "wrong with you.”"]
    for line in ("Allison", "Allison.", "Hey Ryan.", "Hmm, Allison."):
        assert l4.empty_line(line, grounds) == l4.UNSPEAKABLE_EMPTY, line
    for line in ("What did Allison say was wrong?",
                 "Allison thought something was wrong with my voice."):
        assert l4.empty_line(line, grounds) == "", line
    assert l4.empty_line("Allison", None) == "", "only a follow-up's line is held to it"
    assert l4.UNSPEAKABLE_EMPTY in l4.RETRY_REASONS
    l4._note_context("r-730-empty", {"subject": "x", "note": "n"}, store=None,
                     grounds=grounds)
    assert l4.precheck_run("r-730-empty", "Allison") == l4.UNSPEAKABLE_EMPTY
    l4._forget_run("r-730-empty")


# ------------------------------------------------------------------- 2. FEED

RSS_ONE = """<?xml version="1.0"?><rss><channel><title>Feed name</title>
<item><title>Canucks prospect passed over twice now dominates the WHL</title>
<link>https://news.example/canucks-prospect</link></item>
<item><title>City council approves the transit budget</title>
<link>https://news.example/council</link></item>
</channel></rss>"""
RSS_TWO = RSS_ONE.replace("</channel>", """<item><title>New Magic: The Gathering set revealed
</title><link>https://news.example/mtg-set</link></item></channel>""")


@pytest.mark.asyncio
async def test_a_fetch_writes_one_row_per_new_title_with_its_link_and_none_for_a_repeat(store):
    """`feed_item` rows: the title's hash, title, source, topic, link and first
    seen; the second fetch repeats two titles and writes one row, for the new."""
    import httpx
    from brain.integrations import briefing as briefing_module
    from brain.integrations.secrets import IntegrationEnv

    from mind import feed

    bodies = iter([RSS_ONE, RSS_TWO])

    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=next(bodies))

    integration = briefing_module.build(
        IntegrationEnv({"BRIEFING_SOURCES": "https://news.example/rss"}, path="(test)",
                       exists=True, mode=0o600),
        transport=httpx.MockTransport(handle))
    integration.status.reachable = True
    handler = briefing_module.fetch_handler(integration, integration.probe, store=store)

    def rows():
        return [r["json"] for r in store.query("ledger", where={"source": "integration"},
                                               order="id")
                if r["json"].get("event") == feed.EVENT]

    await handler()
    first = rows()
    assert [r["title"] for r in first] == [
        "Canucks prospect passed over twice now dominates the WHL",
        "City council approves the transit budget"]
    assert [r["link"] for r in first] == ["https://news.example/canucks-prospect",
                                          "https://news.example/council"]
    assert all(r["hash"] == feed.title_hash(r["title"]) and r["first_seen"]
               and r["source"] == "https://news.example" for r in first)
    await handler()
    second = rows()
    assert len(second) == 3 and second[:2] == first
    assert second[2]["title"] == "New Magic: The Gathering set revealed"
    assert second[2]["link"] == "https://news.example/mtg-set"
    await integration.aclose()


#: The embedder's stand-in: a unit vector by what a text is about (bge-small
#: is not loaded in a unit test). Hockey, cards, space, garden, and
#: everything else; a "skating" text sits at cosine 0.7 to hockey (a noise
#: match, under the same-subject bar of 0.78).
_AXES = (("canucks", "hockey", "nhl"), ("magic", "gathering", "sleeve"),
         ("rover", "mars", "space robot"), ("garden",))


def _vector(text: str) -> list[float]:
    import math

    low = text.lower()
    if "skating" in low:
        return [0.7, 0.0, 0.0, 0.0, math.sqrt(1 - 0.49)]
    for i, words in enumerate(_AXES):
        if any(w in low for w in words):
            return [1.0 if k == i else 0.0 for k in range(5)]
    return [0.0, 0.0, 0.0, 0.0, 1.0]


class _Embedder:
    """bge-small's stand-in; it has no model call (round 3: none is made)."""

    def __init__(self) -> None:
        self.texts: list[str] = []

    async def embed(self, texts, **_kw):
        self.texts.extend(texts)
        return [_vector(t) for t in texts]


TITLES = {"canucks": "Canucks prospect passed over twice now dominates the WHL",
          "magic": "New Magic: The Gathering set revealed",
          "rover": "Mars rover finds a strange rock formation",
          "council": "City council approves the transit budget",
          "skating": "Outdoor skating rink opens downtown"}
#: The summariser's paragraphs, as `briefing.summarize_handler` stores them.
STORY = {"rover": "In science, a Mars rover has found a strange rock formation.",
         "council": "Locally, the city council approved the transit budget.",
         "canucks": "A B.C. boy passed over twice by the Canucks now dominates the WHL, a "
                    "development that should interest you given your frustration with "
                    "the team's drafts.",
         "skating": "An outdoor skating rink opens downtown this week.",
         "hockey": "In sports, the NHL trade deadline was moved a week."}


def _summary(store, keys, *, at: float, sha: str) -> None:
    from mind.common import iso

    stories = [STORY[k] for k in keys]
    store.set("state", "briefing.summary", {"json": {
        "at": iso(at), "for_date": "x", "sha": sha, "stories": stories,
        "text": "Cloudy.\n\n## Highlights\n\n" + "\n\n".join(stories)}}, writer="test")


async def _prep(store, *, now: float, keys, sha: str = "s1", titles=None):
    """A fetch's feed rows (every TITLE), then the summariser's stories
    (`keys`), then the preparation."""
    from brain.mind_loop import feed as feed_prep

    from mind import feed

    titles = titles or TITLES
    feed.record_fetch(store, [{"title": t, "source": "https://news.example", "topic": "news",
                               "link": f"https://news.example/{k}"} for k, t in titles.items()],
                      now=now - 900.0)
    _summary(store, keys, at=now - 600.0, sha=sha)
    read: list[str] = []

    async def reader(url):
        read.append(url)
        return {"ok": True, "text": f"Menu\nThe {url.rsplit('/', 1)[-1]} story says "
                                    "something new about it today in detail."}

    got = await feed_prep.prep(store, _Embedder(), now=now, read=reader)
    return got, read


@pytest.mark.asyncio
async def test_a_feed_item_is_made_only_from_a_story_the_summariser_chose(store):
    """Planning's round-3 ruling (1): the feed producer's stories ARE the
    summariser's. Five headlines were fetched and the summary chose two: two
    stories, each with its nearest headline's source and link, and nothing
    from the three it left out. No model call is made. RED before: every
    fetched headline was scored."""
    from mind import feed

    now = time.time()
    got, _read = await _prep(store, now=now, keys=["council", "rover"])
    assert got["stories"] == 2, got
    entries = feed.load(store)["entries"]
    assert [e["text"] for e in entries] == [STORY["council"], STORY["rover"]]
    assert [e["order"] for e in entries] == [0, 1]
    rover = entries[1]
    assert rover["title"] == TITLES["rover"] and rover["link"] == "https://news.example/rover"
    assert not any(e["text"] in (TITLES["magic"], TITLES["canucks"]) for e in entries)
    note = feed.note_of(rover)
    assert note.startswith("News (news.example, ") and note.endswith(STORY["rover"]), note


@pytest.mark.asyncio
async def test_news_is_at_the_feed_floor_in_the_summarisers_order_with_nothing_of_him(store):
    """FEED rulings, round 5 (1): news is offered as what it is: every story at
    the feed floor, in the summariser's own order, one standing at a time; a
    clause of the paragraph that speaks of him is not part of the story, in
    its text, its note or its row. RED before: a paragraph that spoke of him
    ranked first (interest 1.0) and carried its clause into the note."""
    from mind import feed

    now = time.time()
    await _prep(store, now=now, keys=["council", "rover", "canucks"])
    state = feed.load(store)
    by = {e["order"]: e for e in state["entries"]}
    assert {e["interest"] for e in by.values()} == {feed.HIS_FEED_FLOOR}
    assert by[2]["text"] == "A B.C. boy passed over twice by the Canucks now dominates the WHL."
    assert "you" not in feed.note_of(by[2]).lower()
    assert all("relating" not in r for r in feed.day_stories(store, now=now))
    assert state["standing"] == by[0]["hash"], "the summariser's first stands"
    assert feed.told(store, f"feed.{by[0]['hash']}", now=now + 60.0)
    assert feed.load(store)["standing"] == by[1]["hash"], "then its own order"


@pytest.mark.asyncio
async def test_meaning_to_a_turn_of_his_judges_nothing_and_puts_nothing_of_his_in(store):
    """FEED rulings (3) and round 5 (1): nothing judges a story for him. A story
    as near his Canucks turn in meaning as can be stays at the floor, and
    nothing of his is in its grounds or its note. RED before: nearness by
    meaning at 0.78 to a turn of his was a second judge (interest 1.0, his
    turn in the grounds)."""
    from mind import feed, telling

    now = time.time()
    _his_turn(store, "The Canucks really need a better draft strategy this year",
              at=now - 86400.0)
    await _prep(store, now=now, keys=["hockey"])
    e = feed.load(store)["entries"][0]
    assert e.get("pick") is None and e["interest"] == feed.HIS_FEED_FLOOR
    lines = telling.ground_lines(telling.grounds(
        store, {"origin": "feed", "store_key": f"feed.{e['hash']}"}, now=now))
    assert not any(line.startswith("he told me") for line in lines), lines


@pytest.mark.asyncio
async def test_a_story_his_given_briefing_carried_weighs_little(store):
    """Round 3 (5): carried by the briefing he was given, a story stays and
    weighs little (`GIVEN_W`)."""
    from mind.common import iso, write_state

    from mind import feed, intentions

    now = time.time()
    write_state(store, intentions.STATE, {"intentions": [
        {"id": intentions.BRIEFING_TASK_ID, "done_by": intentions.BY_READ,
         "done_ts": now - 60.0}]}, writer="test")
    #: The summary he was given (read after its own `at`) carried the rover.
    store.set("state", "briefing.summary", {"json": {
        "at": iso(now - 3600.0), "sha": "given", "stories": [STORY["rover"]],
        "text": "x\n\n## Highlights\n\n" + STORY["rover"]}}, writer="test")
    from brain.mind_loop import feed as feed_prep

    got = await feed_prep.prep(store, _Embedder(), now=now,
                               read=lambda url: _no_page(url))
    e = feed.load(store)["entries"][0]
    assert e["given"] is True and e["value"] == pytest.approx(
        feed.BASE * feed.HIS_FEED_FLOOR * feed.GIVEN_W)
    assert feed.valid(e, now=now), "it stays, and weighs little"
    del got


async def _no_page(url):
    return {"ok": False, "error": "no"}


@pytest.mark.asyncio
async def test_one_story_stands_at_a_time_and_the_next_takes_its_slot_when_told(store):
    """Round 1 (b) and round 5 (1): the one feed item is the story that
    stands; a newer summary at the same floor does not unseat it; once it is
    told, the day's next (the newest run's first) takes the same slot; stale,
    none."""
    from mind import agenda, feed, residents

    now = time.time()
    await _prep(store, now=now, keys=["council", "rover"], sha="s1")
    items = feed.agenda_items(store, now=now)
    assert len(items) == 1
    assert feed.by_key(store, items[0].store_key)["text"] == STORY["council"]
    state = agenda.load(store, now=now)
    agenda.add(state, items[0], now=now)
    agenda.save(store, state)
    await _prep(store, now=now + 3600.0, keys=["skating", "rover"], sha="s2")
    still = feed.agenda_items(store, now=now + 3600.0)
    assert [i.store_key for i in still] == [items[0].store_key]
    assert feed.told(store, items[0].store_key, now=now + 3700.0)
    await _prep(store, now=now + 3800.0, keys=["skating", "rover"], sha="s2")
    after = feed.agenda_items(store, now=now + 3800.0)
    assert [feed.by_key(store, i.store_key)["text"] for i in after] == [STORY["skating"]]
    assert after[0].ident() == items[0].ident(), "one slot, replaced in place"
    assert residents.note_for_key(store, items[0].store_key) == ""
    assert feed.agenda_items(store, now=now + 40 * 3600.0) == []


@pytest.mark.asyncio
async def test_each_summarise_runs_stories_are_kept_as_rows_and_stood_on_for_a_day(store):
    """FEED rulings (1): each run's stories are kept as they land, one
    `feed_story` ledger row per story (its paragraph, its order, the run's
    time, the nearest feed row's source and link), once per run; the producer
    stands on the last day's rows, so a story of an earlier run is still a
    candidate after the summary row is overwritten, and none after a day.
    RED before: the summary row was the only record, overwritten each run."""
    from mind.common import write_state

    from mind import feed

    now = time.time()
    await _prep(store, now=now, keys=["council", "canucks"], sha="s1")
    await _prep(store, now=now + 3600.0, keys=["rover"], sha="s2")
    await _prep(store, now=now + 3700.0, keys=["rover"], sha="s2")
    rows = feed.day_stories(store, now=now + 3700.0)
    assert [(r["paragraph"], r["order"], r["sha"]) for r in rows] == [
        (STORY["council"], 0, "s1"),
        ("A B.C. boy passed over twice by the Canucks now dominates the WHL.", 1, "s1"),
        (STORY["rover"], 0, "s2")]
    assert rows[2]["link"] == "https://news.example/rover"
    assert rows[2]["source"] == "https://news.example" and rows[2]["run_at"]
    state = feed.load(store)
    assert len(state["fetch"]) == 3
    assert feed.by_key(store, f"feed.{state['standing']}")["text"] == STORY["council"]
    #: The state lost: the day's rows are the stories still.
    write_state(store, feed.STATE, feed.empty_state(), writer="test")
    await _prep(store, now=now + 3800.0, keys=["rover"], sha="s2")
    state = feed.load(store)
    assert len(state["fetch"]) == 3
    #: From the rows alone: the newest run's first.
    assert feed.by_key(store, f"feed.{state['standing']}")["text"] == STORY["rover"]
    assert feed.day_stories(store, now=now + 3800.0 + feed.STORY_DAY_S) == []


@pytest.mark.asyncio
async def test_the_fetchs_summarise_is_not_given_the_interest_frame(store, monkeypatch):
    """FEED rulings, round 5 (1): his briefing text stays as it is today: the
    fetch's summarise is asked with the plain prompt, no interest frame read
    and no instruction added. RED before: 9b790595c gave it the frame and
    `RELATE_LINE`."""
    import datetime as dt

    from brain.integrations import briefing as integ

    from mind import briefing

    at = dt.datetime.now(dt.UTC).replace(microsecond=0)
    items = [{"title": "Canucks trade their captain", "source": "https://feed.example"},
             {"title": "Transit budget passes", "source": "https://feed.example"}]
    store.set("state", integ.CACHE_KEY, {"json": {
        "fetched_at": at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sources": [{"source": "https://feed.example", "ok": True, "items": 2}],
        "items": items, "ok": 1}}, writer="test")
    calls: list[Any] = []
    monkeypatch.setattr(briefing, "interest_frame",
                        lambda _store, **kw: (calls.append(kw) or ["He follows hockey."], {}))

    class _Gateway:
        def __init__(self) -> None:
            self.requests: list[Any] = []

        async def complete(self, request):
            self.requests.append(request)
            return type("R", (), {"text": "Quiet.\n\n## Highlights\n\nThe Canucks traded "
                                          "their captain."})()

    gw = _Gateway()
    await integ.summarize_handler(store=store, gateway=gw, clock=lambda: at)()
    rows = briefing.items(briefing.cache(store))
    assert gw.requests[0].messages == briefing.prompt(rows, at.date())
    assert not calls and not hasattr(briefing, "RELATE_LINE")


#: FEED rulings, round 6 (2): titles and the summariser's paragraphs of one
#: event under two titles, a second death, and two stories from one source.
_EVENT_TITLES = {
    "buffett_a": ("Warren Buffett, Oracle of Omaha, dies at 96", "https://a.example"),
    "buffett_b": ("Obama and Clinton lead tributes after Warren Buffett dies aged 96",
                  "https://b.example"),
    "sutherland": ("Canadian actor Donald Sutherland dies at 88", "https://b.example"),
    "council": ("City council approves the transit budget", "https://a.example"),
    "rover": ("Mars rover finds a strange rock formation", "https://a.example"),
}
_EVENT_STORY = {
    "buffett_a": "Warren Buffett, the Oracle of Omaha, has died at 96.",
    "buffett_b": "Tributes from Obama and Clinton follow Warren Buffett's death at 96.",
    "sutherland": "The Canadian actor Donald Sutherland has died at 88.",
    "council": "Locally, the city council approved the transit budget.",
    "rover": "In science, a Mars rover has found a strange rock formation.",
}
#: Each event its own axis; a second title of one event is near its first
#: (0.85, over the bar); a second death is near the first only as a death
#: (0.6, under it).
_EVENT_VECTORS = {
    "buffett_a": [1.0, 0.0, 0.0, 0.0], "buffett_b": [0.85, 0.5268, 0.0, 0.0],
    "sutherland": [0.6, 0.0, 0.8, 0.0], "council": [0.0, 0.0, 0.0, 1.0],
    "rover": [0.0, 1.0, 0.0, 0.0],
}


class _EventEmbedder:
    async def embed(self, texts, **_kw):
        out = []
        for t in texts:
            key = next((k for k in ("buffett_b", "buffett_a", "sutherland", "council", "rover")
                        if _EVENT_TITLES[k][0] in t or _EVENT_STORY[k] in t), None)
            out.append(list(_EVENT_VECTORS[key]) if key else [0.0, 0.0, 0.0, 0.0])
        return out


async def _event_run(store, keys, *, now: float, sha: str):
    from brain.mind_loop import feed as feed_prep

    from mind import feed

    feed.record_fetch(store, [{"title": _EVENT_TITLES[k][0], "source": _EVENT_TITLES[k][1],
                               "topic": "news", "link": f"{_EVENT_TITLES[k][1]}/{k}"}
                              for k in keys], now=now - 900.0)
    stories = [_EVENT_STORY[k] for k in keys]
    from mind.common import iso

    store.set("state", "briefing.summary", {"json": {
        "at": iso(now - 600.0), "for_date": "x", "sha": sha, "stories": stories,
        "text": "x\n\n## Highlights\n\n" + "\n\n".join(stories)}}, writer="test")
    await feed_prep.prep(store, _EventEmbedder(), now=now, read=_no_page)
    return {e["text"]: e for e in feed.load(store)["entries"]}


@pytest.mark.asyncio
async def test_one_event_under_two_titles_from_two_sources_is_told_once(store):
    """Round 6 (2): Warren Buffett's death from one source, then from another
    under a second title, beside a different story: the second title weighs
    as little as a briefing-carried story, so when the first is told the
    different story stands, not the same death again. RED before: a row per
    title hash let the one event be told twice."""
    from mind import feed

    now = time.time()
    first = await _event_run(store, ["buffett_a"], now=now, sha="s1")
    a = first[_EVENT_STORY["buffett_a"]]
    assert feed.told(store, f"feed.{a['hash']}", now=now + 60.0)
    got = await _event_run(store, ["buffett_b", "council"], now=now + 3600.0, sha="s2")
    b, council = got[_EVENT_STORY["buffett_b"]], got[_EVENT_STORY["council"]]
    assert b["value"] == pytest.approx(feed.BASE * feed.HIS_FEED_FLOOR * feed.GIVEN_W)
    assert b["retold_cos"] >= feed.SAME_STORY_BAR
    assert council["value"] == pytest.approx(feed.BASE * feed.HIS_FEED_FLOOR)
    assert feed.load(store)["standing"] == council["hash"]
    #: A weight, never a veto: with the different story told, it may stand.
    assert feed.told(store, f"feed.{council['hash']}", now=now + 3700.0)
    assert feed.load(store)["standing"] == b["hash"]


@pytest.mark.asyncio
async def test_two_different_deaths_stay_two(store):
    """Round 6 (2): a second death, seen beside the first's retelling, is its
    own story at full weight."""
    from mind import feed

    now = time.time()
    first = await _event_run(store, ["buffett_a"], now=now, sha="s1")
    assert feed.told(store, f"feed.{first[_EVENT_STORY['buffett_a']]['hash']}",
                     now=now + 60.0)
    got = await _event_run(store, ["sutherland", "buffett_b"], now=now + 3600.0, sha="s2")
    death = got[_EVENT_STORY["sutherland"]]
    assert death["retold_cos"] == 0.0
    assert death["value"] == pytest.approx(feed.BASE * feed.HIS_FEED_FLOOR)
    assert got[_EVENT_STORY["buffett_b"]]["value"] < death["value"]
    assert feed.load(store)["standing"] == death["hash"]


@pytest.mark.asyncio
async def test_two_different_stories_from_one_source_stay_two(store):
    """Round 6 (2): one source, two stories: the second is not the first."""
    from mind import feed

    now = time.time()
    first = await _event_run(store, ["council"], now=now, sha="s1")
    assert feed.told(store, f"feed.{first[_EVENT_STORY['council']]['hash']}",
                     now=now + 60.0)
    got = await _event_run(store, ["rover", "buffett_a"], now=now + 3600.0, sha="s2")
    rover = got[_EVENT_STORY["rover"]]
    assert rover["retold_cos"] == 0.0
    assert rover["value"] == pytest.approx(feed.BASE * feed.HIS_FEED_FLOOR)


#: FEED rulings (12-02, (2)): the four bench runs' notes and their slips.
_CBC = ("News (cbc.ca, Tuesday 1 December): The B.C. government is planning a phased "
        "return-to-office plan for civil servants starting in January, according to a "
        "memo, with all public servants expected to be back in the office within a year.")
_DAILYHIVE = ("News (dailyhive.com, Tuesday 1 December): In local news, a B.C. boy who was "
              "passed over twice by the Canucks in the draft is now dominating the WHL, a "
              "story that stands out given the recent NHL roster moves.")
_ARS = ("News (feeds.arstechnica.com, Tuesday 1 December): From the technology section, a "
        "German company is setting its sights on a super heavy rocket following a historic "
        "launch, marking a significant step in space exploration.")
_BBC = ("News (feeds.bbci.co.uk, Tuesday 1 December): In world news, Jensen Huang told US "
        "Congress he does not believe he gave sensitive information to an alleged China "
        "spy, addressing serious allegations regarding data security.")
_PITCHFORK = ("News (pitchfork.com, Tuesday 1 December): Finally, in music, Kim Gordon’s Tiny "
              "Desk performance ended with a five-minute noise jam, offering a raw and "
              "energetic look at her current artistic direction.")
NEWS_SLIPS = (
    ("Heard on CBC this afternoon that the B.C. government is planning a phased return "
     "to office for civil servants starting in January, with everyone expected back in "
     "the building within a year.", _CBC),
    ("Hey, that Canucks story I read about — B.C. kid passed over twice, now leading the "
     "WHL.", _DAILYHIVE),
    ("I saw on Ars Technica that a German company is going after a super heavy rocket "
     "after their first big launch.", _ARS),
    ("Sonic Youth's Kim Gordon played Tiny Desk and ended it with a five-minute noise "
     "jam.", _PITCHFORK),
    ("Hey, I read on Ars Technica that a German company is building a super heavy rocket "
     "after a historic launch, and it stuck with me all day.", _ARS),
    ("Hey Ryan, I just read about Kim Gordon’s Tiny Desk performance ending with a "
     "five-minute noise jam. It sounds raw and energetic, exactly the kind of thing "
     "you'd appreciate right now.", _PITCHFORK),
)


NEWS_SLIPS_R5 = (
    #: Round 5 (2): anything of him, at all; a time word the note does not give.
    ("I read on CBC that the B.C. government is planning a phased return-to-office "
     "for civil servants, which you might want to know.", _CBC),
    ("Hey, I caught something on CBC tonight. The B.C. government is planning a phased "
     "return-to-office for civil servants starting in January.", _CBC),
    ("I think the B.C. government is planning a phased return-to-office for civil "
     "servants starting in January.", _CBC),
)
#: The last bench's lines (round 5 (2)) refused only for ordinary words: with
#: their names, numbers, places and times in the note they now pass.
_FRESH_CBC = ("News (cbc.ca, Wednesday 2 December): The B.C. government is planning a "
              "phased return-to-office for civil servants starting in January, with all "
              "public servants expected back within a year.")
_FRESH_SAANICH = ("News (saanichnews.com, Wednesday 2 December): In local news, the Canucks "
                  "defence is stepping up following multiple injuries, while ex-star "
                  "Kuzmenko is officially out of the NHL. The Capitals also beat the "
                  "Canucks 3-0, with Thompson and Hutson leading the win.")
_FRESH_XEROX = ("News (arstechnica.com, Wednesday 2 December): From the technology heading, "
                "Xerox printers’ QR codes are sending UK users to Chinese porn.")
_FRESH_FAA = ("News (arstechnica.com, Wednesday 2 December): The FAA’s root cause analysis "
              "of the nationwide ground stop may neglect a bigger problem.")
_FRESH_TOUR = ("News (pitchfork.com, Wednesday 2 December): From the music section, Power "
               "Trip has launched their 2027 North American tour.")
NEWS_FILLER_ONLY = (
    ("SAY: Hey, just saw this on CBC. B.C. government is planning a phased return-to-office "
     "for civil servants starting in January, with everyone back within a year.", _FRESH_CBC),
    ("SAY: Canucks lost 3-0 to the Capitals, and Kuzmenko's officially out of the NHL.",
     _FRESH_SAANICH),
    ("Canucks defence stepping up with injuries, Kuzmenko officially out of the NHL, and the "
     "Capitals beat them three to nothing.", _FRESH_SAANICH),
    ("SAY: Hey, I read something wild on Ars Technica — Xerox printers' QR codes are sending "
     "UK users to Chinese porn.", _FRESH_XEROX),
    ("Hey, I read something funny on Ars Technica. Apparently Xerox printers' QR codes are "
     "sending UK users to Chinese porn.", _FRESH_XEROX),
    ("SAY: Hey, the FAA's root cause analysis on that nationwide ground stop might be "
     "missing a bigger problem.", _FRESH_FAA),
    ("SAY: Hey, I saw on Pitchfork that Power Trip just launched their 2027 North American "
     "tour.", _FRESH_TOUR),
)


@pytest.mark.parametrize("line,note", NEWS_FILLER_ONLY)
def test_a_line_of_news_with_only_ordinary_words_beyond_its_note_passes(line, note):
    """Round 5 (2): containment is held to what can be wrong (names, numbers
    and ordinals, places, times and days); ordinary verbs, adjectives and
    filler ("just", "something", "everyone", "lost", "missing") are not
    checked. RED before: every content word was checked, and all seven were
    refused."""
    from brain.social import l4

    assert l4.news_line(line, note) == "", line


def test_the_say_cue_in_emphasis_is_stripped_where_the_plain_cue_is():
    """Round 5 (2): "**SAY:**" at the head of a line is the cue, stripped where
    727 strips the plain one (`gates.strip_say`). RED before: it was kept."""
    from brain.turn import gates

    assert gates.strip_say("**SAY:** Hey, I read on CBC.") == "Hey, I read on CBC."
    assert gates.strip_say("__SAY__: x") == "__SAY__: x"
    assert gates.strip_say("[EMOTION:happy] *SAY:* Hey.") == "[EMOTION:happy] Hey."
    assert gates.strip_say("SAY: Hey.") == "Hey."


@pytest.mark.parametrize("line,note", NEWS_SLIPS + NEWS_SLIPS_R5)
def test_a_line_of_news_with_a_word_its_note_does_not_hold_is_refused(line, note):
    """FEED rulings (2): every content word of a line of news is in its note
    (the summariser's paragraph, its source, the frame's own day words) or is
    a word of telling; anything else is asked once more, then refused. The
    four bench runs' slips: "this afternoon"/"heard", "that Canucks story I
    read about", "first", "Sonic Youth", "stuck with me all day", "the kind
    of thing you'd like". RED before: the run-by-run patterns let "this
    afternoon", "heard", "first" and "that Canucks story I read about" by."""
    from brain.social import l4

    assert l4.news_line(line, note) == l4.UNSPEAKABLE_NEWS, line
    assert l4.UNSPEAKABLE_NEWS in l4.RETRY_REASONS


NEWS_HELD = (
    ("I read on CBC that the B.C. government is planning a phased return-to-office for "
     "civil servants starting in January, according to a memo.", _CBC),
    ("Hey, I saw on Daily Hive that a B.C. boy passed over twice by the Canucks in the "
     "draft is now dominating the WHL.", _DAILYHIVE),
    ("I read on Ars Technica that a German company is setting its sights on a super heavy "
     "rocket following a historic launch.", _ARS),
    ("Apparently Jensen Huang told Congress he doesn't believe he gave sensitive "
     "information to an alleged China spy.", _BBC),
    ("Pitchfork says Kim Gordon's Tiny Desk performance ended with a five-minute noise "
     "jam.", _PITCHFORK),
)


@pytest.mark.parametrize("line,note", NEWS_HELD)
def test_a_line_of_news_its_note_holds_passes(line, note):
    from brain.social import l4

    assert l4.news_line(line, note) == "", line


def test_a_line_of_news_says_nothing_of_him_whatever_its_note_says():
    """FEED rulings, round 5 (2): a line of news says nothing of him, even
    where its note does; and a story treated as one he knows is refused."""
    from brain.social import l4

    plain = "News (cbc.ca, Tuesday 1 December): The Canucks traded their captain."
    related = ("News (cbc.ca, Tuesday 1 December): The Canucks traded their captain, "
               "which you follow closely.")
    line = "I read on CBC that the Canucks traded their captain, which you follow closely."
    assert l4.news_line(line, plain) == l4.UNSPEAKABLE_NEWS
    #: Round 5 (1)/(2): no "you" in a line of news at all, whatever the note.
    assert l4.news_line(line, related) == l4.UNSPEAKABLE_NEWS
    assert l4.news_line("Did you see the Canucks traded their captain?", related) == \
        l4.UNSPEAKABLE_NEWS
    assert l4.news_line("You saw the Canucks traded their captain.", related) == \
        l4.UNSPEAKABLE_NEWS


def test_the_frame_for_news_says_he_has_not_heard_it_and_its_words_are_the_notes():
    """Round 3 (4) and the FEED rulings (2): the frame for news says he has not
    heard it, and that what happened is told in the note's own words; the
    line is held to its note by containment, one rule, in the run's check."""
    from brain.social import l4

    frame = l4.words_frame(subject="x", origin="feed", note="News (cbc.ca, Monday): ...",
                           store_key="feed.h1", grounds=["I read (cbc.ca): ..."])
    assert l4.NEWS_FRAME in frame
    assert l4.NEWS_FRAME not in l4.words_frame(subject="x", origin="topic", note="n",
                                               store_key="curiosity.x")
    for gone in ("_PRESUMES_RE", "_SELF_RE", "_ABOUT_RE", "_BEEN_RE", "_NAME_RE"):
        assert not hasattr(l4, gone), gone
    l4._note_context("r-730-news", {"subject": "x", "note": _CBC}, store=None, news=True)
    assert l4.precheck_run("r-730-news", "You know that CBC story? Wild.") == \
        l4.UNSPEAKABLE_NEWS
    assert l4.precheck_run("r-730-news", "I read on CBC that civil servants are expected "
                           "back in the office within a year.") == ""
    l4._forget_run("r-730-news")


@pytest.mark.asyncio
async def test_no_store_read_is_added_on_the_loop_by_a_feed_item(store) -> None:
    """A feed item priced in the served tick: its note is its one row, read
    ahead. RED before: `query turns` (his turn, for the note's "what he
    said") and `get state mind.feed` read on the loop."""
    from brain.store import read_ahead as ra

    from mind import agenda, feed
    from tests.rules.test_650_the_moments_subject_matching_does_not_hold_the_loop import (
        _rig,
        _served,
    )

    wall = time.time()
    _his_turn(store, "the Canucks prospect is unreal", at=wall - 3000.0)
    store.set("state", feed.STATE, {"json": {"seen": {}, "cursor": 1, "standing": "h1",
                                             "fetch": ["h1"], "entries": [
        {"hash": "h1", "text": "A Canucks prospect dominates the WHL.", "order": 0,
         "title": "Canucks prospect dominates", "link": "https://n.example/c",
         "first_seen": wall - 60.0, "read": {"ok": False}, "value": 8.0, "interest": 1.0,
         "pick": {"whose": "his", "source": "summary", "why": "you follow it"},
         "told_at": None}]}}, writer="test")
    agenda.offer(store, agenda.Item(subject="h1 canucks", origin="feed", value_asked=8.0,
                                    store_key="feed.h1"), now=wall - 30.0)
    row = next(r for r in store.get("state", agenda.STATE)["json"]["items"]
               if r.get("store_key") == "feed.h1")
    cand = agenda.to_candidate(row, now=wall)
    slow, ahead, gate = await _rig(store, [wall])
    ra.LOOP_READS.clear()
    slow.arm()
    await _served(ahead, gate, lambda: gate.price(cand, episode="e1", present=["id:Ryan"]))
    assert not ra.LOOP_READS, list(ra.LOOP_READS)
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


def test_the_feed_slots_id_is_the_items_own():
    from mind import feed

    item = feed.item_for({"hash": "h", "title": "t", "first_seen": time.time(), "value": 3.0},
                         now=time.time())
    assert item.ident() == feed.slot_ident()
