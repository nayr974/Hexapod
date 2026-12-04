"""BRIEF 766 (7), (8): the second review of the mind library, follow-ups.

personality.md 7.4. Each test was red on d49fc9185 before its fix:

(7) A follow-up cites only a turn the night's call was SHOWN (an id of his
    from another day is refused), and a cite is weak unless it shares a whole
    subject word with the item ("interview" is not "interesting").
(8) A plan is offered only while it is still open (one he reported done is
    not asked about), and its day is the one in the clause that holds it.
"""

from __future__ import annotations

import datetime as dt
import time
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import DEFAULT_TZ, write_state

from mind import becoming, followups
from tests.rules.test_730_what_it_has_reaches_the_agenda import _his_turn

SESSION_LIVE = "reachy"
ZONE = ZoneInfo(DEFAULT_TZ)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


# --------------------------------------------------------- (7) the cites


def test_a_cite_to_a_turn_the_call_was_not_shown_is_refused(store, monkeypatch) -> None:
    """His turn on the live session three days before: his, but not one of
    the turns shown to the night's call."""
    day = dt.datetime.fromtimestamp(time.time(), ZONE).date() - dt.timedelta(days=2)
    noon = dt.datetime(day.year, day.month, day.day, 12, tzinfo=ZONE).timestamp()
    old = _his_turn(store, "I have a job interview at Telus soon", at=noon - 3 * 86400.0)
    today = _his_turn(store, "The Telus job interview is on Thursday", at=noon)

    def call_json(digest, messages, schema, **kw):
        return {"followups": [
            {"about": "the Telus job interview", "ask": "How did the interview go?",
             "turns": [old], "flag": "work", "matters": "plan", "why": "a job"},
            {"about": "the Telus job interview", "ask": "How did the interview go?",
             "turns": [today], "flag": "work", "matters": "plan", "why": "a job"}]}, ""

    monkeypatch.setattr(becoming, "call_json", call_json)
    out = followups.nightly(store, type("D", (), {"session_id": SESSION_LIVE})(), day)
    assert out["kept"] == 1 and out["refused"] == 1, out
    kept = [e for e in followups.load(store)["entries"] if e["kind"] == followups.KIND_TALK]
    assert [e["cites"] for e in kept] == [[today]]


def test_a_weak_cite_is_matched_on_whole_words(store) -> None:
    now = time.time()
    said = _his_turn(store, "That was an interesting talk last night", at=now - 3600.0)
    payload = {"followups": [
        {"about": "his interview", "ask": "How did the interview go?", "turns": [said],
         "flag": "work", "matters": "plan", "why": "a job"}]}
    kept, refused = followups.accept(store, payload, session=SESSION_LIVE, now=now,
                                     day="2026-12-01", shown=[said])
    assert kept == [] and "subject word" in refused[0]["why"], (kept, refused)
    #: A variant of the transcript is still one word ("cards" is "card").
    cards = _his_turn(store, "I sleeved my Magic cards", at=now - 1800.0)
    payload = {"followups": [
        {"about": "sleeving his Magic card", "ask": "Is the card sleeved?", "turns": [cards],
         "flag": "none", "matters": "plan", "why": "a hobby"}]}
    kept, _refused = followups.accept(store, payload, session=SESSION_LIVE, now=now,
                                      day="2026-12-01", shown=[cards])
    assert [k["cites"] for k in kept] == [[cards]]


# ---------------------------------------------------------- (8) his plans


def _monday() -> dt.date:
    today = dt.datetime.fromtimestamp(time.time(), ZONE).date()
    return today - dt.timedelta(days=today.weekday() + 7)


def _intent(*, text: str, intent: str, hint: str, status: str = "open") -> dict:
    monday = _monday()
    said = dt.datetime(monday.year, monday.month, monday.day, 10, tzinfo=ZONE).timestamp()
    return {"ts": said, "date": monday.isoformat(), "speaker": "speaker_1", "text": text,
            "intent": intent, "when_hint": hint, "status": status, "id": intent}


def test_a_plan_he_reported_done_is_not_offered(store) -> None:
    plan = _intent(text="I'll go to the clinic on Thursday", intent="go to the clinic",
                   hint="thursday")
    write_state(store, followups.DURABLE_STATE, {"intents": [plan]}, writer="test")
    now = time.time()
    state = followups.harvest(store, now=now)
    held = [e for e in state["entries"] if e["kind"] == followups.KIND_PLAN]
    assert len(held) == 1
    #: He said it was done: the intent is resolved.
    write_state(store, followups.DURABLE_STATE,
                {"intents": [dict(plan, status="resolved")]}, writer="test")
    state = followups.harvest(store, now=now)
    entry = next(e for e in state["entries"] if e["kind"] == followups.KIND_PLAN)
    due = float(entry["due_at"])
    assert not followups.offerable(entry, now=due + 60.0, there_since=due + 30.0)


def test_an_unread_intents_row_closes_no_plan(store, monkeypatch) -> None:
    plan = _intent(text="I'll go to the clinic on Thursday", intent="go to the clinic",
                   hint="thursday")
    write_state(store, followups.DURABLE_STATE, {"intents": [plan]}, writer="test")
    now = time.time()
    followups.harvest(store, now=now)
    real = followups.read_state
    monkeypatch.setattr(followups, "read_state", lambda st, key, *a, **k: None
                        if key == followups.DURABLE_STATE else real(st, key, *a, **k))
    state = followups.harvest(store, now=now)
    entry = next(e for e in state["entries"] if e["kind"] == followups.KIND_PLAN)
    due = float(entry["due_at"])
    assert followups.offerable(entry, now=due + 60.0, there_since=due + 30.0)


def test_the_day_is_the_one_in_the_clause_that_holds_the_plan() -> None:
    monday = _monday()
    late = _intent(text="I talked to my boss on Monday and I'll email him on Friday",
                   intent="email his boss", hint="monday")
    assert followups.plan_day(late) == monday + dt.timedelta(days=4)
    none = _intent(text="I talked to my boss on Monday and I'll email him",
                   intent="email his boss", hint="monday")
    assert followups.plan_day(none) is None
    plain = _intent(text="I've got the clinic on Thursday morning", intent="go to the clinic",
                    hint="thursday")
    assert followups.plan_day(plain) == monday + dt.timedelta(days=3)
