"""Brief 649 slice 4 (the plan's 7.3, 7.4 and 7.10): the agenda, speaking up,
addressing in full, and the questions kept for him.

Four views in `brain.console.social_views`, one per card, each over a few
`state` rows and the `social` ledger. What is asserted:

  * every state key and event name a view reads is its WRITER'S constant, and
    is spelled in the file that writes it;
  * each view answers a store seeded THROUGH THE WRITERS (`agenda.offer`,
    `curiosity.add`, `bid.act_row`, `moment.initiate_row`, the addressing
    state's own `as_row`) and an empty one, where nothing is a zero that
    should be a "not written yet";
  * the agenda's order and each item's "held by" are `mind.agenda`'s own
    arithmetic, and the view never calls `agenda.load` (which writes);
  * "since when" is the transition row's wall time and never the state row's
    monotonic stamp; the question the room emptied on is not called the one
    holding the floor; a curiosity's `held` is brief 625's hold and what
    makes it a question for him is its route; a `curiosity.answered` row is
    a judgement of an exchange, not an answer;
  * a sentence is built from a row's closed words and never from its prose;
  * the curiosity rows are read through brief 648's status column under a
    cap, never by the bare prefix;
  * every bad parameter is a 400 before the store is read, the row caps
    hold, the routes shed, and nothing is written.

The arms that take `client` go through the route.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

import pytest
from brain.console import ledger_views, social_views
from brain.console.errors import ConsoleError

from . import test_console_api as _console_api
from .test_console_api import auth
from .test_console_ledger import _busy_body

#: 838: THIS MODULE OWNS THE CONSOLE FIXTURES IT USES. A module-level fixture is
#: bound to its module; `tests/contract/conftest.py`'s re-exports were bound to a
#: Dir node that a root-level `tests/` path in the same run replaces, and then
#: they were "not found" (tests/test_838_collection_order_owns_its_fixtures.py).
store = _console_api.store
seeded = _console_api.seeded
hub = _console_api.hub
systemctl = _console_api.systemctl
app = _console_api.app
client = _console_api.client

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACT = REPO_ROOT / "docs" / "contracts" / "console-api.md"

WRITER = "test-649-s4"
ROUTES = ("/api/mind/agenda", "/api/social/speaking_up", "/api/social/addressing",
          "/api/mind/questions")

#: His words and the robot's, as the fixtures below write them. A SENTENCE a
#: view builds, and a count or a label, never carries one of these.
WANT = "ask whether the tap in the kitchen still drips"
CAUSE = "the tap was dripping when he walked past"
ANSWER = "the blue one with the chipped handle"


def _led(store: Any, source: str, payload: dict[str, Any]) -> int:
    return store.append("ledger", {"source": source, "json": payload}, writer=WRITER)


def _clock(store: Any) -> float:
    """The newest ledger row's own stamp, as an epoch: the arm's clock, so no
    arm names a date."""
    row = store.query("ledger", order="id desc", limit=1)[0]
    at = ledger_views._epoch(row["ts"])
    assert at is not None
    return at


def _iso(at: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(at)) + "Z"


def _gate(store: Any, *, admit: bool, trace: list[str], reason: str = "",
          addressing: dict[str, Any] | None = None) -> int:
    """One gate row in the shape `turn/gates.py:_record` writes (held to that
    writer by `test_the_gate_row_is_the_shape_the_sentences_read`): a drop's
    `gate` is the deciding verdict, an admit's is the whole trace joined."""
    return _led(store, "gateway", {
        "kind": "gate", "session_id": "reachy", "speaker": None, "trigger": "voice",
        "admit": admit, "gate": " ".join(trace) if admit else trace[-1],
        "reason": reason, "trace": trace,
        "modes": {"rest": "enforce", "floor": "shadow", "addressing": "enforce"},
        "detail": {"addressing": addressing} if addressing else {},
        "rest": {"w": 0.0, "resting": False}, "ms": 1.5})


# ---- the names --------------------------------------------------------------

#: Every `social` event a view reads, with the file that writes it and the
#: text that spells it there. TRANSCRIBED, and checked against the writers
#: below, so a card over an event nothing writes fails here.
VIEW_EVENTS = (
    ("agenda.created", "mind/src/mind/agenda.py", 'EVENT_CREATED = "agenda.created"'),
    ("agenda.raised", "mind/src/mind/agenda.py", 'EVENT_RAISED = "agenda.raised"'),
    ("agenda.declined", "mind/src/mind/agenda.py", 'EVENT_DECLINED = "agenda.declined"'),
    ("agenda.expired", "mind/src/mind/agenda.py", 'EVENT_EXPIRED = "agenda.expired"'),
    ("agenda.superseded", "mind/src/mind/agenda.py", 'EVENT_SUPERSEDED = "agenda.superseded"'),
    ("agenda.taken_up", "mind/src/mind/agenda.py", 'EVENT_TAKEN_UP = "agenda.taken_up"'),
    ("agenda.reopened", "mind/src/mind/agenda.py", 'EVENT_REOPENED = "agenda.reopened"'),
    ("agenda.family_cooled", "mind/src/mind/agenda.py",
     'EVENT_STEPPED = "agenda.family_cooled"'),
    ("agenda.moment_any", "mind/src/mind/agenda.py", 'EVENT_MOMENT_ANY = "agenda.moment_any"'),
    ("agenda.cooled", "mind/src/mind/cooling.py", 'EVENT_COOLED = "agenda.cooled"'),
    ("agenda.answered", "mind/src/mind/cooling.py", 'EVENT_ANSWERED = "agenda.answered"'),
    ("mind.say", "mind/src/mind/say.py", 'EVENT = "mind.say"'),
    ("social.act", "brain/src/brain/social/rows.py", 'ACT = "social.act"'),
    ("social.outcome", "brain/src/brain/social/rows.py", 'OUTCOME = "social.outcome"'),
    ("social.submit", "brain/src/brain/social/rows.py", 'SUBMIT = "social.submit"'),
    ("social.initiate", "brain/src/brain/social/rows.py", 'INITIATE = "social.initiate"'),
    ("social.openness", "brain/src/brain/social/rows.py", 'OPENNESS_ROW = "social.openness"'),
    ("social.decision", "brain/src/brain/row_keys.py", 'DECISION_EVENT = "social.decision"'),
    ("social.addressing", "brain/src/brain/social/rows.py",
     'ADDRESSING_KEY = "social.addressing"'),
    ("social.dismissal", "brain/src/brain/social/rows.py",
     'DISMISSAL_EVENT = "social.dismissal"'),
    ("social.question_left", "brain/src/brain/social/question_floor.py",
     'EVENT_LEFT = "social.question_left"'),
)


def test_every_name_a_view_reads_is_its_writers_own() -> None:
    """THE PLAN'S NAMES WERE LEADS. Each state key and event is held equal to
    the constant of the module that writes it, each event is found spelled in
    that module's file and is a name `/api/ledger` would take, and the list
    above is exactly what the views read."""
    from brain.social import last_bid, moment, own_line, question_floor, rows
    from brain.turn import gates

    from brain import row_keys
    from mind import agenda, cooling, say

    assert social_views.SOURCE == rows.SOURCE == agenda.LEDGER_SOURCE == cooling.LEDGER_SOURCE
    assert (social_views.GATE_SOURCE, social_views.NOBODY_IN_VIEW) == (
        gates.LEDGER_SOURCE, gates.ROOM_NOBODY)
    assert rows.ADDRESSING_WHY_NOBODY_VISIBLE == gates.ROOM_NOBODY
    assert social_views.AGENDA_STATE == agenda.STATE
    assert set(social_views.AGENDA_RAISE_EVENTS) == {
        agenda.EVENT_RAISED, agenda.EVENT_DECLINED, agenda.EVENT_TAKEN_UP,
        agenda.EVENT_STEPPED, cooling.EVENT_ANSWERED, cooling.EVENT_COOLED}
    assert set(social_views.AGENDA_LIFE_EVENTS) == {
        agenda.EVENT_CREATED, agenda.EVENT_EXPIRED, agenda.EVENT_SUPERSEDED,
        agenda.EVENT_REOPENED, agenda.EVENT_MOMENT_ANY}
    assert social_views.SAY_EVENT == say.EVENT
    assert (social_views.MOMENT_STATE, social_views.DECLINES_STATE,
            social_views.LAST_BID_STATE, social_views.OWN_LINE_STATE) == (
        rows.MOMENT_STATE, moment.DECLINES_STATE, last_bid.STATE_KEY, own_line.STATE_KEY)
    assert social_views.DECISION_EVENTS == (rows.ACT, rows.OUTCOME, rows.SUBMIT, rows.INITIATE)
    assert social_views.SNAP_EVENT == row_keys.DECISION_EVENT
    assert row_keys.DECISION_SOURCE == social_views.SOURCE
    assert social_views.OPENNESS_EVENT == rows.OPENNESS_ROW
    assert social_views.ADDRESSING_STATE == rows.ADDRESSING_KEY == rows.ADDRESSING_EVENT
    assert social_views.ADDRESSING_EVENT == rows.ADDRESSING_EVENT
    assert (social_views.QUESTION_LEFT_STATE, social_views.QUESTION_LEFT_EVENT) == (
        question_floor.LEFT_STATE_KEY, question_floor.EVENT_LEFT)
    assert social_views.DISMISSAL_EVENT == rows.DISMISSAL_EVENT
    #: The judgement of his words (brief 638), on the curiosity ledger's source.
    from mind import curiosity

    answers = (REPO_ROOT / "brain/src/brain/mind_loop/curiosity_answers.py").read_text(
        encoding="utf-8")
    assert f'LEDGER_EVENT = "{social_views.ANSWERED_EVENT}"' in answers
    assert "LEDGER_SOURCE = curiosity_engine.LEDGER_SOURCE" in answers
    assert social_views.ANSWERED_SOURCE == curiosity.LEDGER_SOURCE
    assert ledger_views.parse({"source": social_views.ANSWERED_SOURCE,
                               "event": social_views.ANSWERED_EVENT}).events
    #: The words a sentence maps are the writers' vocabularies, whole.
    assert set(social_views.ACT_WORDS) == set(rows.ACT_KINDS)
    assert set(social_views.VERDICT_WORDS) == set(rows.OUTCOME_VERDICTS)
    assert rows.ADDRESSING_WHYS <= set(social_views.ADDRESSING_WORDS)
    assert set(rows.WINDOW_OPENERS) <= set(social_views.ADDRESSING_WORDS)

    read = (set(social_views.AGENDA_RAISE_EVENTS) | set(social_views.AGENDA_LIFE_EVENTS)
            | set(social_views.DECISION_EVENTS) | set(social_views.ADDRESSING_COUNTED)
            | {social_views.SAY_EVENT, social_views.SNAP_EVENT, social_views.OPENNESS_EVENT})
    assert read == {event for event, _rel, _spelled in VIEW_EVENTS}
    assert set(social_views.AGENDA_COUNTED) <= read
    for event, rel, spelled in VIEW_EVENTS:
        assert spelled in (REPO_ROOT / rel).read_text(encoding="utf-8"), (event, rel)
        ask = ledger_views.parse({"source": social_views.SOURCE, "event": event, "days": "1"})
        assert ask.events == (event,)


def test_the_question_holding_the_floor_is_stored_in_no_row() -> None:
    """THE ONE THING THE PLAN NAMES THAT HAS NO SOURCE, checked against the
    tree so the day it gains a writer this arm says the card must change. The
    floor is computed for each voice turn (`question_floor.read`); the only
    thing the module stores is the question the room EMPTIED on, and no other
    module spells a state key about a question."""
    floor = (REPO_ROOT / "brain/src/brain/social/question_floor.py").read_text(encoding="utf-8")
    left = floor.split("\ndef left(", 1)[1]
    assert 'store.set("state", LEFT_STATE_KEY, {"json": {"turn_id": turn_id, "ts": iso(wall)}}' \
        in left.replace("\n                  ", " ")
    assert floor.count('store.set("state"') == 1, "the floor stores something more now"
    spelled = set()
    for root in ("mind/src", "brain/src"):
        for path in sorted((REPO_ROOT / root).rglob("*.py")):
            #: Relative to the repository: the checkout itself may sit under
            #: a directory of any name.
            if "console" in path.relative_to(REPO_ROOT).parts:
                continue
            spelled |= set(re.findall(r'"((?:social|mind)\.[a-z_.]*question[a-z_.]*)"',
                                      path.read_text(encoding="utf-8")))
    assert spelled == {"social.question_left"}, spelled


def test_an_answered_row_is_a_judgement_of_an_exchange_not_an_answer() -> None:
    """THE WRITER, read (`curiosity_answers.AnswerJudge.apply`): one row per
    judgement, whatever it found, naming the keys his words answered, the
    rows closed with them and the realizations settled. The sentence is built
    from those counts and the turn's id."""
    answers = (REPO_ROOT / "brain/src/brain/mind_loop/curiosity_answers.py").read_text(
        encoding="utf-8")
    apply = answers.split("    def apply(self, ex: Exchange", 1)[1].split("\n    def ", 1)[0]
    assert ('"event": LEDGER_EVENT, "at": iso(now), "pass": pass_name, "run_id": ex.run_id,'
            in apply)
    assert '"turn": int(turn_id), "candidates": len(pool), "ms": ms, "tier": TIER,' in apply
    #: BRIEF 725 (C5): and what the call was shown, the voiced rows first.
    assert '"shown": [k for k, _r, _s in pool], "voiced": [k for k, _r, _s in pool[:nvoiced]]}' \
        in apply
    assert "row.update(outcome=JUDGED, answered=keys, closed=closed, settled=settled)" in apply
    assert 'row.update(outcome=FAILED, error=error or "not an answer")' in apply
    assert re.search(r'^JUDGED = "judged"$', answers, re.M)
    row = {"event": "curiosity.answered", "pass": "exchange", "turn": 41, "candidates": 3,
           "outcome": "judged", "answered": ["curiosity.a"],
           "closed": ["curiosity.a", "curiosity.b"], "settled": ["curiosity.loom-1"]}
    assert social_views.judgement_sentence(row) == (
        "His turn 41: answered 1 question(s), 2 row(s) closed with them; "
        "settled 1 realization(s)")
    assert social_views.judgement_sentence({**row, "answered": [], "closed": [], "settled": []}) \
        == "His turn 41: answered none of the 3 close to it"
    assert social_views.judgement_sentence({"turn": 41, "outcome": "failed", "error": "deadline"}) \
        == "His turn 41: the judgement failed (deadline)"


# ---- the agenda -------------------------------------------------------------


def _an_agenda(store: Any, now: float) -> dict[str, str]:
    """Three items through `agenda.offer`, one of them raised five minutes
    ago (through `mark_raised` and its lifecycle row, as `perform` does)."""
    from mind import agenda

    ids = {}
    for name, item in (
            ("plain", agenda.Item(subject=WANT, origin="deliberation", target="id:ryan",
                                  why="deliberation")),
            ("loud", agenda.Item(subject="what the search for the lighthouse found",
                                 origin="goal", value_asked=12.0, why="goal")),
            ("raised", agenda.Item(subject="the song that was playing at noon",
                                   origin="deliberation", why="deliberation"))):
        ref, created = agenda.offer(store, item, now=now - 600)
        assert ref and created, name
        ids[name] = item.ident()
    state = agenda.load(store, now=now)
    agenda.mark_raised(state, ids["raised"], now=now - 300)
    assert agenda.save(store, state)
    agenda.log_lifecycle(store, agenda.EVENT_RAISED, ident=ids["raised"],
                         origin="deliberation", now=now - 300)
    return ids


def test_the_agenda_is_the_deciders_order_with_what_holds_each_item(seeded: Any) -> None:
    """Every item, in `agenda.by_want`'s order, priced by the agenda's own
    functions; an item a raise still presses on says so in the decider's own
    word; a `social` row's `agenda_ref` resolves to its item."""
    from mind.candidates import ref_for

    from mind import agenda

    now = _clock(seeded)
    ids = _an_agenda(seeded, now)
    now = _clock(seeded)
    got = social_views.agenda(seeded, now=now)
    state = seeded.get("state", agenda.STATE)["json"]
    assert [i["id"] for i in got["items"]] == [
        row["id"] for row in agenda.by_want(state, state["items"], now=now)]
    by_id = {i["id"]: i for i in got["items"]}
    assert got["items"][0]["id"] == ids["loud"] and by_id[ids["loud"]]["want"] == 12.0
    assert by_id[ids["plain"]]["standing"] == "waiting"
    assert by_id[ids["plain"]]["held_by"] is None
    assert by_id[ids["plain"]]["target"] == "id:ryan"
    held = by_id[ids["raised"]]
    assert (held["standing"], held["held_by"]) == ("held", agenda.DUE_RAISE_PRESSURE)
    assert 290 <= held["raised_age_s"] <= 320
    assert held["raise_pressure"] > held["want_ratio"]
    assert held["shelf_left_s"] < held["shelf_life_s"]
    summary = got["summary"]
    assert (summary["n"], summary["waiting"], summary["held"]) == (3, 2, 1)
    assert (summary["strongest_want"], summary["strongest_origin"]) == (12.0, "goal")
    assert summary["raised_today"] == 1 and summary["created_today"] == 3
    assert summary["last_raised_age_s"] is not None
    assert [r["json"]["event"] for r in got["raised"]] == ["agenda.raised"]
    assert got["raised"][0]["json"]["agenda_ref"] == held["ref"] == ref_for(ids["raised"])
    assert {r["json"]["event"] for r in got["lifecycle"]} == {"agenda.created"}
    assert got["absent"] == {}
    assert got["counts"]["events"]["agenda.raised"]["today"] == 1


def test_a_raw_item_is_listed_as_superseded_and_the_view_never_writes(seeded: Any) -> None:
    """READ-ONLY. `agenda.load` supersedes a raw (loom, reverie, inner life)
    item on first touch and SAVES; a console read that did that would be a
    page writing the mind's state. The row is written here as an older build
    left it, and after the view it is byte for byte what it was."""
    from mind import agenda

    now = _clock(seeded)
    raw = agenda.Item(subject="curiosity.loom-abc123", origin=agenda.RAW_ORIGINS[0],
                      why="loom").as_row(now=now - 60)
    assert agenda.SUPERSEDED_FIELD not in raw
    seeded.set("state", agenda.STATE, {"json": {"version": 1, "items": [raw], "raised": {}}},
               writer=WRITER)
    before = seeded.get("state", agenda.STATE)
    ledger_before = seeded.query("ledger", order="id desc", limit=1)[0]["id"]
    got = social_views.agenda(seeded, now=now)
    assert [i["standing"] for i in got["items"]] == ["superseded"]
    assert got["items"][0]["held_by"] == agenda.DUE_SUPERSEDED
    assert got["summary"]["superseded"] == 1 and got["summary"]["strongest_want"] is None
    assert seeded.get("state", agenda.STATE) == before, "the view wrote the agenda's row"
    assert seeded.query("ledger", order="id desc", limit=1)[0]["id"] == ledger_before
    source = (REPO_ROOT / "brain/src/brain/console/social_views.py").read_text(encoding="utf-8")
    code = "\n".join(line for line in source.split('"""', 2)[2].splitlines()
                     if not line.lstrip().startswith("#"))
    assert "agenda_mod.load(" not in code, "the view loads the agenda, which writes"
    for write in ("store.set(", "store.append(", "write_state(", ".save("):
        assert write not in code, f"the views call {write}"


def test_the_families_and_the_cooling_are_read_from_the_same_row(seeded: Any) -> None:
    """What is cooling: a family stepped after a raise he did not take up
    (`agenda.family_cool`) holds its items, and a topic cooled by the watcher
    (`cooling.cool`) is listed with its factor now."""
    from mind import agenda, cooling

    now = _clock(seeded)
    _an_agenda(seeded, now)
    state = agenda.load(seeded, now=now)
    agenda.note_family_raise(state, "curiosity.the-tap", now=now - 120)
    assert agenda.family_cool(state, "curiosity.the-tap", raised_ts=now - 120) is not None
    cooling.cool(state, "abcdef0123456789", now=now - 120)
    assert agenda.save(seeded, state)
    got = social_views.agenda(seeded, now=now)
    fam = got["families"]["rows"][0]
    assert (fam["family"], fam["state"], fam["step"]) == ("curiosity.the-tap", "cooling", 1)
    assert fam["holds"] is True and fam["pressure"] > 1.0 and fam["until_in_s"] > 0
    assert got["families"]["holding"] == 1
    topic = got["cooling"]["rows"][0]
    assert topic["topic_key"] == "abcdef0123456789" and topic["unanswered"] == 1
    assert 0.25 <= topic["factor"] < 1.0


# ---- speaking up ------------------------------------------------------------


def _decisions(store: Any, now: float) -> None:
    """One of each row the path from an occasion to an act writes, each built
    by its own writer."""
    from brain.social import bid, moment, rows, submit

    _led(store, "social", moment.initiate_row(
        ts=_iso(now - 50), occasion="dc1", opening=None, who=None, skipped_answered=0,
        drained={}, decided=0, refused={}, held=3, kind=rows.INITIATE_KIND_DECLINED,
        why=rows.DECLINE_ASLEEP,
        declined_since_last={"speaking": 4, "first": "a", "last": "b"}))
    _led(store, "social", moment.initiate_row(
        ts=_iso(now - 40), occasion="e1", opening=rows.OPENING_ATTENTIVE, who=None,
        skipped_answered=0, drained={"curiosity": 2}, decided=0, refused={"cost": 2},
        held=3, held_by={"said": 1}, welcome=[0.41, 0.62]))
    _led(store, "social", moment.initiate_row(
        ts=_iso(now - 35), occasion="e2", opening=rows.OPENING_ARRIVAL, who=None,
        skipped_answered=0, drained={"agenda": 1}, decided=0, refused={"posterior": 1},
        held=3))
    _led(store, "social", moment.initiate_row(
        ts=_iso(now - 30), occasion="e3", opening=rows.OPENING_ATTENTIVE, who=None,
        skipped_answered=0, drained={"agenda": 1}, decided=1, refused={}, held=3,
        welcome=[0.8]))
    _led(store, "social", bid.act_row(
        ts=_iso(now - 29), kind=rows.ACT_GLANCE, rung=rows.RUNG_GLANCE, who="id:ryan",
        why=rows.WHY_SCENE_ARM, opening=rows.OPENING_ATTENTIVE, delivered=True, clients=1,
        openness=rows.OPENNESS_AVAILABLE, f=0.4, origin="curiosity", want=WANT,
        cause=bid.cause_row(kind="curiosity", source="curiosity.the-tap", why=CAUSE,
                            value=4.0, cost=1.0)))
    _led(store, "social", bid.outcome_row(
        ts=_iso(now - 25), act="a", kind=rows.ACT_GLANCE, rung=rows.RUNG_GLANCE,
        who="id:ryan", verdict=rows.OUTCOME_POSITIVE, level=0.5, window_s=4.0,
        posterior=rows.POSTERIOR_INITIATED, window_from=rows.OUTCOME_FROM_ACT,
        verdict_by=rows.OUTCOME_BY_LEVEL))
    submit._record(store, {"delivered": False, "reason": "speaking", "admission": None,
                           "run_id": None, "agenda_id": "", "why": "deliberation",
                           "checks": {"speaking": False, "tts": True}})
    _led(store, "social", bid.act_row(
        ts=_iso(now - 5), kind=rows.ACT_WORDS, rung=rows.RUNG_WORDS, who=None, why="agenda",
        opening=None, delivered=False, clients=0, openness=rows.OPENNESS_AVAILABLE, f=None))


def test_each_decision_is_a_sentence_from_its_own_row(seeded: Any) -> None:
    """Acted, held or declined, with the reason the ROW carries: built from
    the writers' rows, newest first. No sentence carries the want or the
    cause's words, which sit on the same row."""
    now = _clock(seeded)
    _decisions(seeded, now)
    now = _clock(seeded)
    got = social_views.speaking_up(seeded, now=now)
    told = [(d["event"], d["standing"], d["sentence"]) for d in got["decisions"]]
    assert told == [
        ("social.act", "acted",
         "Acted: a spoken line (rung 4) because agenda; it reached no body (0 connected)"),
        ("social.submit", "declined", "Did not speak its line: speaking (shut: speaking)"),
        ("social.outcome", "outcome", "Its glance: he took it well (judged by level over 4 s)"),
        ("social.act", "acted",
         "Acted: a glance (rung 0) toward id:ryan at attentive_episode from curiosity "
         "because scene_arm"),
        ("social.initiate", "acted", "An occasion at attentive_episode: 1 decided"),
        ("social.initiate", "declined", "The gate refused at arrival: posterior ×1"),
        ("social.initiate", "held",
         "Held back at attentive_episode: said ×1; refused cost ×2"),
        ("social.initiate", "declined",
         "Declined before the gate was asked: asleep (the run before it: speaking ×4)"),
    ], told
    assert {d["standing"] for d in got["decisions"]} <= set(social_views.STANDINGS)
    for decision in got["decisions"]:
        assert WANT not in decision["sentence"] and CAUSE not in decision["sentence"]
    #: The row itself rides beside the sentence, for the page: the gate's
    #: draws are on the occasion's row.
    drew = [d["json"]["welcome"] for d in got["decisions"] if d["event"] == "social.initiate"]
    assert [0.41, 0.62] in drew
    summary = got["summary"]
    assert (summary["acts_today"], summary["outcomes_today"], summary["occasions_today"]) \
        == (2, 1, 4)
    assert (summary["last_standing"], summary["last_event"]) == ("acted", "social.act")
    assert summary["last_age_s"] is not None and summary["last_act_age_s"] is not None
    #: No state row was written, and each says so; no decline is a zero.
    assert summary["declines_today"] is None
    for key in (social_views.MOMENT_STATE, social_views.DECLINES_STATE,
                social_views.LAST_BID_STATE, social_views.OWN_LINE_STATE):
        assert "has no row yet" in got["absent"][key], key
    assert got["moment"] is None and got["last_bid"] is None


def test_the_score_is_how_its_acts_of_the_window_landed(
        seeded: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """BRIEF 649 SLICE 7 (the plan's section 5, "is it pestering or
    welcome?"): of the acts of its own over the count's window, how many were
    judged and how each landed, from the outcome rows' own `verdict`. An
    outcome from before the window is not counted; a read that stops at its
    cap inside the window says its tallies are floors. Counts only."""
    from brain.social import bid, rows

    assert set(social_views.VERDICT_WORDS) == set(rows.OUTCOME_VERDICTS)
    assert social_views.speaking_up(seeded, now=_clock(seeded))["score"] == {
        "days": social_views.DAYS_DEFAULT, "day": "robot", "from": social_views.speaking_up(
            seeded, now=_clock(seeded))["counts"]["from"],
        "acts": 0, "judged": 0, "positive": 0, "neutral": 0, "negative": 0, "capped": False,
        "cap": {"name": "SCORE_ROWS", "value": social_views.SCORE_ROWS}}

    def outcome(verdict: str) -> None:
        at = _clock(seeded)
        _led(seeded, "social", bid.act_row(
            ts=_iso(at), kind=rows.ACT_GLANCE, rung=rows.RUNG_GLANCE, who="id:ryan",
            why=rows.WHY_SCENE_ARM, opening=rows.OPENING_ATTENTIVE, delivered=True, clients=1,
            openness=rows.OPENNESS_AVAILABLE, f=0.4, want=WANT))
        _led(seeded, "social", bid.outcome_row(
            ts=_iso(at), act="a", kind=rows.ACT_GLANCE, rung=rows.RUNG_GLANCE, who="id:ryan",
            verdict=verdict, level=0.5, window_s=4.0, posterior=rows.POSTERIOR_INITIATED,
            window_from=rows.OUTCOME_FROM_ACT, verdict_by=rows.OUTCOME_BY_LEVEL))

    for verdict in (rows.OUTCOME_POSITIVE, rows.OUTCOME_POSITIVE, rows.OUTCOME_NEUTRAL,
                    rows.OUTCOME_NEGATIVE):
        outcome(verdict)
    #: An act that reached no body has no outcome: tried, never judged.
    _led(seeded, "social", bid.act_row(
        ts=_iso(_clock(seeded)), kind=rows.ACT_WORDS, rung=rows.RUNG_WORDS, who=None,
        why="agenda", opening=None, delivered=False, clients=0,
        openness=rows.OPENNESS_AVAILABLE, f=None))
    now = _clock(seeded)
    got = social_views.speaking_up(seeded, now=now)
    score = got["score"]
    assert (score["acts"], score["judged"]) == (5, 4)
    assert (score["positive"], score["neutral"], score["negative"]) == (2, 1, 1)
    assert score["capped"] is False and score["from"] == got["counts"]["from"]
    assert WANT not in str(score)
    #: The window is the count's: read from a week on, every row above is
    #: before it and none is counted.
    later = social_views.speaking_up(seeded, now=now + 9 * 86400.0)["score"]
    assert (later["acts"], later["judged"], later["positive"]) == (0, 0, 0)
    assert later["capped"] is False
    #: A read that stops at its cap inside the window says so.
    monkeypatch.setattr(social_views, "SCORE_ROWS", 3)
    floor = social_views.speaking_up(seeded, now=now)["score"]
    assert floor["judged"] == 3 and floor["capped"] is True
    assert floor["cap"] == {"name": "SCORE_ROWS", "value": 3}
    monkeypatch.undo()
    #: The contract says the key, its fields and its bound.
    text = CONTRACT.read_text(encoding="utf-8")
    assert "`score` is how its acts of the count's window" in text
    assert f"**{social_views.SCORE_ROWS}** of them (`SCORE_ROWS`)" in text
    for field in score:
        assert field in text.split("`score` is how its acts", 1)[1].split("\n\n", 1)[0], field


def test_an_answer_to_his_look_and_a_snap_judgement_say_which_they_are(seeded: Any) -> None:
    from brain.decision.rows import decision_row
    from brain.social import bid, rows

    now = _clock(seeded)
    _led(seeded, "social", bid.act_row(
        ts=_iso(now), kind=rows.ACT_GLANCE, rung=rows.RUNG_GLANCE, who="id:ryan",
        why="answer", opening=rows.OPENING_ATTENTIVE, delivered=True, clients=1,
        openness=rows.OPENNESS_ENGAGED, f=0.7,
        cause=bid.cause_row(kind=bid.CAUSE_ANSWER, source=rows.OPENING)))
    _led(seeded, "social", decision_row(
        kind="worth", options=("yes", "no"), probs={"yes": 0.81, "no": 0.19}, chosen="yes",
        live_answer="yes", consumed=True, min_p=0.6, ts=now, latency_ms=41))
    _led(seeded, "social", decision_row(
        kind="dismissal", options=("yes", "no"), probs=None, chosen=None, live_answer=None,
        consumed=False, min_p=0.6, ts=now, fallback=True, fallback_reason="not_configured"))
    got = social_views.speaking_up(seeded, now=_clock(seeded))
    assert got["decisions"][0]["sentence"] == (
        "Answered his look with a glance (rung 0) toward id:ryan at attentive_episode "
        "because answer")
    assert [s["sentence"] for s in got["snaps"]] == [
        "Asked “dismissal”: no answer; fell back: not_configured",
        "Asked “worth”: chose yes (p 0.81); acted on"]


def test_the_deciders_state_is_aged_from_its_own_stamp(seeded: Any) -> None:
    """`social.moment` carries durations AS OF ITS OWN `ts` (it is written on
    change). A withdrawal with 100 s left on a row 40 s old has 60 s left,
    and one that ran out is not listed. The declines are the day's only while
    the row's day is the robot's day now. The last bid's words are on the
    answer for the page and in no summary field."""
    from brain.social import moment, rows
    from mind.common import DEFAULT_TZ
    from mind.reach_out import robot_day

    now = _clock(seeded)
    seeded.set("state", rows.MOMENT_STATE, {"json": moment.moment_row(
        ts=_iso(now - 40), openness=rows.OPENNESS_WITHDRAWN, openness_since_s=10.0,
        focus=[moment.focus_entry(who="id:ryan", f=0.7, raised_by="addressed", since_s=5.0)],
        policy="follow", withdrawn={"id:ryan": 100.0, "id:sam": 20.0}, episodes={},
        cooldowns={}, boredom_s=None, held=[{"ref": "a"}, {"ref": "b"}],
        pressure={"curiosity:-:said": 1.25})}, writer=WRITER)
    seeded.set("state", social_views.DECLINES_STATE, {"json": {
        "day": robot_day(now, DEFAULT_TZ), "counts": {"asleep": 7, "speaking": 2},
        "run": {}, "prev": None, "first": None, "last": _iso(now - 90)}}, writer=WRITER)
    seeded.set("state", social_views.LAST_BID_STATE, {"json": {
        "at": now - 200, "rung": 4, "kind": "remark", "who": "id:ryan", "want": WANT,
        "said": "Is the tap still dripping?", "origin": "deliberation", "taken_up": True,
        "taken_up_at": now - 190, "state": "want", "parts": ["speech"], "act_why": "agenda",
        "words": CAUSE}}, writer=WRITER)
    got = social_views.speaking_up(seeded, now=now)
    state = got["moment"]
    assert state["openness"] == "withdrawn" and state["policy"] == "follow"
    assert 49 <= state["openness_for_s"] <= 52 and 39 <= state["age_s"] <= 42
    assert [w["who"] for w in state["withdrawn"]] == ["id:ryan"]
    assert 58 <= state["withdrawn"][0]["left_s"] <= 61
    assert state["held_n"] == 2 and state["pressure"] == {"curiosity:-:said": 1.25}
    assert state["focus"] == [{"who": "id:ryan", "f": 0.7, "band": "high",
                               "raised_by": "addressed"}]
    assert got["declines"]["counts"] == {"asleep": 7, "speaking": 2}
    assert got["declines"]["current"] is True and got["summary"]["declines_today"] == 9
    bid_ = got["last_bid"]
    assert (bid_["kind"], bid_["taken_up"], bid_["want"]) == ("remark", True, WANT)
    assert 199 <= bid_["age_s"] <= 201 and 189 <= bid_["taken_up_age_s"] <= 191
    assert WANT not in repr(got["summary"]) and CAUSE not in repr(got["summary"])
    #: A row of another day is not today's count.
    seeded.set("state", social_views.DECLINES_STATE, {"json": {
        "day": "1999-01-01", "counts": {"asleep": 7}}}, writer=WRITER)
    stale = social_views.speaking_up(seeded, now=now)
    assert stale["declines"]["current"] is False and stale["summary"]["declines_today"] == 0


# ---- was that for me --------------------------------------------------------


def test_the_gate_row_is_the_shape_the_sentences_read() -> None:
    """THE WRITER, read: a gate row has no `event`, its `gate` is the
    decision's `which` (a drop's verdict, an admit's whole trace), and the
    addressing gate's own account rides under `detail.addressing`."""
    gates = (REPO_ROOT / "brain/src/brain/turn/gates.py").read_text(encoding="utf-8")
    record = gates.split("    def _record(", 1)[1].split("\n    def ", 1)[0]
    for said in ('"kind": "gate",', '"admit": decision.admit,', '"gate": decision.which,',
                 '"reason": decision.reason,', '"trace": trace,',
                 '"detail": dict(details or {}),'):
        assert said in record, said
    assert '"event"' not in record
    assert "return GateDecision.admitted(\" \".join(trace) or \"gates:off\")" in gates
    assert "False, ruling.verdict, ruling.reason, overhear=ruling.overhear" in gates
    assert 'details["addressing"] = dict(detail)' in gates
    for key in ('"why": step.why,', '"who": step.state.who,', '"token": step.state.token,',
                '"room": room_word,', 'detail["question"] = question[1]'):
        assert key in gates, key
    assert 'f"addressing:{ROOM_NOBODY}"' in gates and 'f"addressing:{step.why}"' in gates


def test_each_gate_decision_is_a_sentence_and_the_empty_room_rule_is_marked(
        seeded: Any) -> None:
    """Each admit and drop in a sentence from the gate row's own fields; the
    nobody-in-view rule's refusals shown as such; today's taken and left
    counted from the rows read. A row carries no word of the line, so no
    sentence can."""
    _busy_body(seeded)                      # three plain gate rows under telemetry
    _gate(seeded, admit=True, trace=["rest:awake", "floor:solo", "addressing:name"],
          addressing={"why": "name", "token": "reachy", "who": "id:ryan",
                      "question": "no_question", "room": "present"})
    _gate(seeded, admit=False, trace=["rest:awake", "addressing:nobody-visible"],
          reason="not addressed to the robot; stored as overheard",
          addressing={"why": "nobody-visible", "room": "nobody-visible"})
    _gate(seeded, admit=False, trace=["rest:asleep"], reason="asleep: only its name wakes it")
    _gate(seeded, admit=True, trace=["rest:awake", "floor:shadow:margin:ambient",
                                     "addressing:open"],
          addressing={"why": "open", "who": "id:ryan"})
    got = social_views.addressing(seeded, now=_clock(seeded), limit=4)
    told = [(d["admit"], d["verdict"], d["nobody_in_view"], d["sentence"])
            for d in got["decisions"]]
    assert told == [
        (True, "addressing:open", False,
         "Took the line: the conversation was open; a gate in shadow would have dropped "
         "it (floor:shadow:margin:ambient)"),
        (False, "rest:asleep", False,
         "Left the line: asleep: only its name wakes it (the rest gate)"),
        (False, "addressing:nobody-visible", True,
         "Left the line: nobody was in view and the line did not carry its name "
         "(the addressing gate)"),
        (True, "addressing:name", False,
         "Took the line: it heard its name (“reachy”)"),
    ], told
    assert got["decisions"][3]["question"] == "no_question"
    #: The page is the newest four; the day is counted over every row read,
    #: the three under the body's telemetry among them.
    day = got["today"]
    assert (day["taken"], day["left"], day["nobody_in_view"]) == (4, 3, 1)
    #: Every verdict is `<gate>:<word>`, as the gate writes it: the busy
    #: body's drop is a `rest:asleep` (its fixture once said bare `addressing`,
    #: the plan's swap of `gate` and `reason`).
    assert day["left_by_verdict"] == {"addressing:nobody-visible": 1, "rest:asleep": 2}
    assert day["capped"] is False and got["scan"]["capped"] is False


def test_the_days_count_is_a_floor_when_every_row_read_was_todays(
        seeded: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(social_views, "GATE_COUNT_ROWS", 3)
    for _ in range(5):
        _gate(seeded, admit=True, trace=["addressing:open"])
    got = social_views.addressing(seeded, now=_clock(seeded))
    assert got["today"]["taken"] == 3 and got["today"]["capped"] is True
    assert got["today"]["cap"] == {"name": "GATE_COUNT_ROWS", "value": 3}
    assert len(got["decisions"]) == 3


def test_since_when_is_the_transitions_wall_time_never_the_monotonic_stamp(
        seeded: Any) -> None:
    """THE STATE ROW'S `since` IS ON THE GATE'S MONOTONIC CLOCK (the fault
    228 step 1b recorded: read as a wall time it published the box's uptime).
    The wall time a state was entered is the newest transition row INTO it,
    which the gate stamps from its wall clock. The window's seconds left are
    the running process's and are not served here, with the reason; its
    length is the code's constant."""
    from brain.social import addressing, rows

    state = addressing.Addressing(
        state=rows.ADDRESSING_OPEN, who="id:ryan", since=12.5,
        opened_by=rows.ADDRESSING_BY_NAME, token="reachy", overheard=2, spoke_at=13.0)
    seeded.set("state", rows.ADDRESSING_KEY, {"json": state.as_row()}, writer=WRITER)
    older = addressing.Transition(frm=rows.ADDRESSING_OPEN, to=rows.ADDRESSING_CLOSED,
                                  reason=rows.ADDRESSING_BY_SILENCE)
    opened = addressing.Transition(frm=rows.ADDRESSING_CLOSED, to=rows.ADDRESSING_OPEN,
                                   reason=rows.ADDRESSING_BY_NAME, who="id:ryan",
                                   token="reachy", chars=31)
    _led(seeded, "social", {"event": rows.ADDRESSING_EVENT, "ts": "x", **older.as_row()})
    entered = _led(seeded, "social", {"event": rows.ADDRESSING_EVENT, "ts": "x",
                                      **opened.as_row()})
    now = _clock(seeded) + 30
    got = social_views.addressing(seeded, now=now)
    assert got["state"]["state"] == "open" and got["state"]["who"] == "id:ryan"
    assert (got["state"]["opened_by"], got["state"]["token"], got["state"]["overheard"]) \
        == ("name", "reachy", 2)
    row = seeded.query("ledger", where={"id": entered}, limit=1)[0]
    assert got["state"]["since_ts"] == row["ts"]
    assert 29 <= got["state"]["since_age_s"] <= 32
    assert "since" not in got["state"] and "spoke_at" not in got["state"]
    assert 12.5 not in got["state"].values() and 13.0 not in got["state"].values()
    assert got["reply_window_s"] == addressing.REPLY_WINDOW_S
    assert "monotonic" in got["absent"]["state.window_left_s"]
    assert "/api/health" in got["absent"]["state.window_left_s"]
    assert [t["sentence"] for t in got["transitions"]] == [
        "closed → open: name, with id:ryan", "open → closed: silence"]
    #: A state nothing among the rows read entered has no wall time, and says so.
    seeded.set("state", rows.ADDRESSING_KEY, {"json": addressing.Addressing(
        state=rows.ADDRESSING_OPENING, since=40.0).as_row()}, writer=WRITER)
    none = social_views.addressing(seeded, now=now)
    assert none["state"]["since_ts"] is None and "monotonic" in none["absent"]["state.since_ts"]


def test_a_dismissal_and_the_question_the_room_emptied_on(seeded: Any) -> None:
    """`social.dismissal` in a sentence; who it has turned away from, from the
    decider's state; and `social.question_left` as what it is, the question
    the room emptied on, with the question holding the floor named as having
    no source."""
    from brain.social import moment, question_floor, rows

    now = _clock(seeded)
    for withdrew, branch, verdict in ((True, rows.DISMISSAL_BRANCH_CONFIRMED, "yes"),
                                      (False, None, "no")):
        _led(seeded, "social", {
            "event": rows.DISMISSAL_EVENT, "ts": _iso(now), rows.DISMISSAL_PHRASE_INDEX: 2,
            rows.DISMISSAL_CHARS: 14, rows.DISMISSAL_WHO: None,
            rows.DISMISSAL_VERDICT: verdict, rows.DISMISSAL_P: 0.91, rows.DISMISSAL_MS: 40,
            rows.DISMISSAL_FALLBACK: False, rows.DISMISSAL_WITHDREW: withdrew,
            rows.DISMISSAL_FOR_S: 600.0 if withdrew else None, rows.DISMISSAL_BRANCH: branch})
    seeded.set("state", rows.MOMENT_STATE, {"json": moment.moment_row(
        ts=_iso(now), openness=rows.OPENNESS_WITHDRAWN, openness_since_s=0.0, focus=[],
        policy=None, withdrawn={"id:ryan": 600.0}, episodes={}, cooldowns={},
        boredom_s=None, held=[])}, writer=WRITER)
    seeded.set("state", question_floor.LEFT_STATE_KEY,
               {"json": {"turn_id": 41, "ts": _iso(now - 120)}}, writer=WRITER)
    _led(seeded, "social", {"event": question_floor.EVENT_LEFT, "question_turn": 41,
                            "kind": question_floor.KIND_REPLY,
                            "curiosity": "curiosity.is-the-tap-still-dripping",
                            "action": "added", "why": None})
    got = social_views.addressing(seeded, now=_clock(seeded))
    assert [d["sentence"] for d in got["dismissals"]] == [
        "Heard a be-quiet phrase and stayed: no (p 0.91)",
        "Told to be quiet: it withdrew for 600 s (confirmed)"]
    assert got["withdrawn"][0]["who"] == "id:ryan" and got["withdrawn"][0]["left_s"] > 590
    left = got["question_left"]
    assert (left["turn_id"], left["curiosity"], left["action"]) == (
        41, "curiosity.is-the-tap-still-dripping", "added")
    assert 115 <= left["age_s"] <= 125
    assert got["absent"]["question_waiting"].startswith("no source:")
    assert got["counts"]["events"]["social.dismissal"]["today"] == 2


# ---- the questions kept for him ---------------------------------------------


def _curiosities(store: Any, now: float) -> dict[str, str]:
    """Through the writers: two questions for him (one held while he cannot be
    asked), one to search, one he answered, one the night closed, a
    realization and a glance."""
    from mind import curiosity, residents

    keys = {}
    for name, question, via, age in (
            ("dinner", "What does he want for dinner on Friday?", "ask him", 4000),
            ("walk", "Did he enjoy the walk by the river?", "asked", 3000),
            ("search", "How tall is the tallest lighthouse in Brittany?", "", 2500),
            ("mug", "Which mug in the cupboard is the one he likes?", "ask him", 2000),
            ("night", "Is the heron at the pond the same bird each morning?", "", 1500)):
        added = curiosity.add(store, question, now=now - age, resolve_via=via)
        assert added["action"] == "added", (name, added)
        keys[name] = added["key"]
    assert curiosity.resolve(store, keys["mug"], ANSWER, now=now - 100, via="asked",
                             source="turn:7")["ok"]
    assert curiosity.resolve(store, keys["night"], "probably", now=now - 90,
                             via=curiosity.NIGHTLY_VIA)["ok"]
    #: BRIEF 625's hold, by its own function: at this pass he could not be asked.
    row = residents._raw(store, keys["walk"])
    residents._write(store, keys["walk"], curiosity.age(row, now - 10, could_ask=False))
    keys["loom"] = residents.arm_curiosity(
        store, now=now - 50, faculty="mind.loom", kind=residents.KIND_LOOM,
        arm_id="loom-abc123", question="the hum he asked about is the fridge, not the fan",
        watch_terms=["hum"], refractory_s=600.0)
    keys["glance"] = residents.arm_curiosity(
        store, now=now - 40, faculty="brain.social.moment", kind=residents.KIND_VIEW_OBJECT,
        arm_id="view.object.kettle", question="a kettle on the counter",
        watch_terms=["kettle"], refractory_s=600.0, origin=residents.VIEW_ORIGIN)
    return keys


def test_the_questions_for_him_are_the_asked_route_loudest_first(seeded: Any) -> None:
    """A question for him is a curiosity whose ROUTE is to ask him
    (`pursuit.route_of`), in `pursuit.asked_rows`' own order. `held` is brief
    625's hold, counted. A realization and a glance are neither; a question he
    answered is a resolved row with his turn as its source, listed with the
    length of what he said and never the words."""
    from mind import agenda, pursuit

    now = _clock(seeded)
    keys = _curiosities(seeded, now)
    state = agenda.load(seeded, now=now)
    agenda.note_family_raise(state, keys["dinner"], now=now - 700)
    assert agenda.save(seeded, state)
    _led(seeded, social_views.ANSWERED_SOURCE, {
        "event": social_views.ANSWERED_EVENT, "at": _iso(now), "pass": "exchange",
        "run_id": "run-1", "turn": 7, "candidates": 2, "ms": 310, "tier": "b",
        "outcome": "judged", "answered": [keys["mug"]], "closed": [keys["mug"]], "settled": []})
    now = _clock(seeded)
    got = social_views.questions(seeded, now=now)
    assert [q["key"] for q in got["questions"]] == [
        key for key, _row in pursuit.asked_rows(seeded, now=now)]
    assert {q["key"] for q in got["questions"]} == {keys["dinner"], keys["walk"]}
    by_key = {q["key"]: q for q in got["questions"]}
    walk, dinner = by_key[keys["walk"]], by_key[keys["dinner"]]
    assert walk["held"] is True and walk["held_s"] > 0 and dinner["held"] is False
    assert dinner["text"] == "What does he want for dinner on Friday?"
    assert dinner["resolve_via"] == "ask_him" and dinner["kind"] == "question"
    assert 3990 <= dinner["arm_age_s"] <= 4015
    assert dinner["asked_n"] == 1 and 690 <= dinner["asked_age_s"] <= 715
    assert walk["asked_n"] == 0 and walk["asked_age_s"] is None
    assert got["summary"] == {"for_him": 2, "held": 1, "oldest_age_s": dinner["arm_age_s"],
                              "asked": 1, "realizations": 1, "answered": 1}
    assert got["by_route"] == {"asked": 2, "search": 1, "look": 0, "observe": 0}
    assert got["arms"] == 1, "the glance is an arm, not a question"
    assert [r["key"] for r in got["realizations"]["items"]] == [keys["loom"]]
    assert got["realizations"]["by_kind"] == {"loom": 1}
    assert got["realizations"]["items"][0]["text"].startswith("the hum he asked about")
    answered = got["answered"]
    assert [a["key"] for a in answered] == [keys["mug"]], "the night's closure is not his answer"
    assert answered[0]["source"] == "turn:7" and answered[0]["answer_chars"] == len(ANSWER)
    assert 95 <= answered[0]["answered_age_s"] <= 105
    assert ANSWER not in repr(got), "his answer was copied onto the page's route"
    assert [j["sentence"] for j in got["judgements"]] == [
        "His turn 7: answered 1 question(s), 1 row(s) closed with them"]
    assert got["counts"]["events"][social_views.ANSWERED_EVENT]["today"] == 1
    assert got["absent"] == {}
    assert got["scan"]["live"]["capped"] is False and got["scan"]["resolved"]["capped"] is False


class _Spy:
    """The store, with every `query` it is asked recorded."""

    def __init__(self, store: Any) -> None:
        self._store = store
        self.asked: list[tuple[str, dict[str, Any]]] = []

    def query(self, table: str, **kw: Any) -> Any:
        self.asked.append((table, kw))
        return self._store.query(table, **kw)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._store, name)


def test_the_curiosity_rows_are_read_by_status_under_a_cap(
        seeded: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """BRIEF 648's READ, NOT THE PREFIX. Every `state` query the view makes is
    an exact key or carries the `curiosity_status` column (migration 0028's
    index), spelled by `residents.curiosity_where`, with a row cap; and a
    population past the cap says the counts are the scan's."""
    from mind import residents

    now = _clock(seeded)
    _curiosities(seeded, now)
    spy = _Spy(seeded)
    social_views.questions(spy, now=now)
    state_reads = [kw for table, kw in spy.asked if table == "state"]
    assert len(state_reads) == 3, state_reads
    by_status = [kw for kw in state_reads if "curiosity_status" in kw["where"]]
    assert [kw["where"] for kw in by_status] == [
        residents.curiosity_where(status=residents.LIVE_STATUSES),
        residents.curiosity_where(status=residents.RESOLVED_STATUSES)]
    for kw in by_status:
        assert kw["limit"] == social_views.CURIOSITY_SCAN + 1
    for kw in state_reads:
        if kw not in by_status:
            assert kw["where"] == {"key": [social_views.AGENDA_STATE]}, kw
    monkeypatch.setattr(social_views, "CURIOSITY_SCAN", 2)
    capped = social_views.questions(seeded, now=now)
    assert capped["scan"]["live"] == {"name": "CURIOSITY_SCAN", "value": 2, "scanned": 2,
                                      "capped": True}
    assert "the scan's" in capped["absent"]["live.scan"]


# ---- an empty store ---------------------------------------------------------


def test_an_empty_store_answers_every_view_and_says_what_is_missing(store: Any) -> None:
    """Nothing written yet is not a fault and is not a zero where a zero would
    be a reading: each view answers, names each missing row, and counts only
    what it could count."""
    now = time.time()
    agenda = social_views.agenda(store, now=now)
    assert agenda["items"] == [] and agenda["summary"]["n"] is None
    assert agenda["summary"]["strongest_want"] is None
    assert "has no row yet" in agenda["absent"]["items"]
    assert agenda["raised"] == [] and agenda["say"] == []
    assert agenda["summary"]["raised_today"] == 0, "a count of rows is a reading"
    assert agenda["summary"]["last_raised_age_s"] is None

    spoke = social_views.speaking_up(store, now=now)
    assert spoke["decisions"] == [] and spoke["snaps"] == [] and spoke["openness"] == []
    assert spoke["summary"]["last_standing"] is None
    assert spoke["summary"]["declines_today"] is None and spoke["summary"]["acts_today"] == 0
    assert len(spoke["absent"]) == 4

    heard = social_views.addressing(store, now=now)
    assert heard["state"] is None and "not the same as `closed`" in heard["absent"]["state"]
    assert heard["decisions"] == [] and heard["today"]["taken"] == 0
    assert heard["withdrawn"] is None and heard["question_left"] is None
    assert heard["reply_window_s"] > 0

    asked = social_views.questions(store, now=now)
    assert asked["questions"] == [] and asked["answered"] == [] and asked["judgements"] == []
    assert asked["summary"] == {"for_him": 0, "held": 0, "oldest_age_s": None, "asked": 0,
                                "realizations": 0, "answered": 0}
    assert asked["by_route"] == {"asked": 0, "search": 0, "look": 0, "observe": 0}


# ---- the boundary, the caps, the routes -------------------------------------

BAD = (
    ({"limit": "0"}, "limit is out of range"),
    ({"limit": str(social_views.ROWS_MAX + 1)}, "limit is out of range"),
    ({"limit": "-3"}, "limit is out of range"),
    ({"limit": "ten"}, "limit must be a whole number"),
    ({"limit": "4.5"}, "limit must be a whole number"),
    ({"days": "0"}, "days is out of range"),
    ({"days": str(social_views.DAYS_MAX + 1)}, "days is out of range"),
    ({"days": "week"}, "days must be a whole number"),
)


def test_every_bad_parameter_is_refused_with_400_before_any_read() -> None:
    """VALIDATED AT THE BOUNDARY (CLAUDE.md). `parse` is handed no store."""
    for params, word in BAD:
        with pytest.raises(ConsoleError) as refused:
            social_views.parse(params)
        assert refused.value.status == 400, params
        assert word in refused.value.message, (params, refused.value.message)
        assert isinstance(refused.value.detail, dict) and refused.value.detail
    with pytest.raises(ConsoleError) as refused:
        social_views.parse({"limit": "9" * 4000})
    assert len(repr(refused.value.detail)) < 200
    #: The inside edges, and nothing given.
    assert social_views.parse({}) == social_views.Ask(
        limit=social_views.ROWS_DEFAULT, days=social_views.DAYS_DEFAULT)
    edge = social_views.parse({"limit": str(social_views.ROWS_MAX),
                               "days": str(social_views.DAYS_MAX)})
    assert (edge.limit, edge.days) == (social_views.ROWS_MAX, social_views.DAYS_MAX)
    assert social_views.parse({"limit": " ", "days": ""}) == social_views.Ask()
    assert social_views.DAYS_MAX == ledger_views.DAYS_MAX


def test_the_row_caps_hold(seeded: Any) -> None:
    """`limit` bounds every list however many rows there are."""
    from brain.social import bid, rows

    from mind import agenda, curiosity

    now = _clock(seeded)
    for index in range(12):
        _led(seeded, "social", bid.act_row(
            ts=_iso(now), kind=rows.ACT_GLANCE, rung=0, who=None, why="w", opening=None,
            delivered=True, clients=1, openness=rows.OPENNESS_AVAILABLE, f=None))
        _gate(seeded, admit=True, trace=["addressing:open"])
        agenda.log_lifecycle(seeded, agenda.EVENT_RAISED, ident=f"deliberation:-:item {index}",
                             origin="deliberation", now=now)
        #: `origin="page"`: a templated question is not checked for overlap
        #: with the open ones (`curiosity.NEAR_CHECKED_ORIGINS`), so each of
        #: these is its own row and not a re-arm of the first.
        assert curiosity.add(seeded, f"Does he like the number {index} bus route home?",
                             now=now - index, resolve_via="ask him",
                             origin="page")["action"] == "added"
    now = _clock(seeded)
    assert len(social_views.speaking_up(seeded, now=now, limit=5)["decisions"]) == 5
    assert len(social_views.addressing(seeded, now=now, limit=5)["decisions"]) == 5
    assert social_views.addressing(seeded, now=now, limit=5)["today"]["taken"] == 12
    assert len(social_views.agenda(seeded, now=now, limit=5)["raised"]) == 5
    asked = social_views.questions(seeded, now=now, limit=5)
    assert len(asked["questions"]) == 5 and asked["summary"]["for_him"] == 12
    assert social_views.ROWS_MAX <= 1000 and social_views.GATE_COUNT_ROWS <= ledger_views.KIND_SCAN


def test_the_views_write_nothing(seeded: Any) -> None:
    """Read-only: no ledger row and no state write, from any of the four."""
    now = _clock(seeded)
    _an_agenda(seeded, now)
    _decisions(seeded, now)
    _curiosities(seeded, now)
    last = seeded.query("ledger", order="id desc", limit=1)[0]["id"]
    states = {row["key"]: row for row in seeded.query("state", limit=1000)}
    now = _clock(seeded)
    for view in (social_views.agenda, social_views.speaking_up, social_views.addressing):
        view(seeded, now=now, limit=10, days=3)
    social_views.questions(seeded, now=now)
    assert seeded.query("ledger", order="id desc", limit=1)[0]["id"] == last
    assert {row["key"]: row for row in seeded.query("state", limit=1000)} == states


def test_the_four_routes_answer_behind_the_token(client: Any, seeded: Any) -> None:
    """Through the route: each answers its view's keys, takes `limit` and
    `days`, and asks for the token before anything else."""
    now = _clock(seeded)
    _an_agenda(seeded, now)
    _decisions(seeded, now)
    _gate(seeded, admit=True, trace=["addressing:open"])
    _curiosities(seeded, now)
    keys = {
        "/api/mind/agenda": ("summary", "items", "families", "cooling", "raised",
                             "lifecycle", "say", "counts", "absent"),
        "/api/social/speaking_up": ("summary", "moment", "declines", "last_bid", "own_line",
                                    "decisions", "snaps", "openness", "counts", "absent"),
        "/api/social/addressing": ("state", "reply_window_s", "today", "decisions",
                                   "transitions", "dismissals", "withdrawn", "question_left",
                                   "counts", "absent"),
        "/api/mind/questions": ("summary", "by_route", "questions", "realizations",
                                "answered", "judgements", "counts", "scan", "absent"),
    }
    assert tuple(keys) == ROUTES
    for route, wanted in keys.items():
        assert client.get(route).status_code in (401, 403), route
        response = client.get(f"{route}?limit=3&days=2", headers=auth())
        assert response.status_code == 200, (route, response.status_code)
        body = response.json()
        for key in wanted:
            assert key in body, (route, key)
        assert body["limit"] == 3
        if "counts" in wanted:
            #: Speaking up counts on the robot's day, as its declines are.
            day = "robot" if route == "/api/social/speaking_up" else "utc"
            assert body["counts"]["days"] == 2 and body["counts"]["day"] == day, route
    assert len(client.get("/api/mind/agenda", headers=auth()).json()["items"]) == 3
    spoke = client.get("/api/social/speaking_up?limit=2", headers=auth()).json()
    assert len(spoke["decisions"]) == 2


def test_the_routes_answer_400_in_the_contracts_error_shape(client: Any) -> None:
    for route in ROUTES:
        for params, word in BAD:
            query = "&".join(f"{key}={value}" for key, value in params.items())
            response = client.get(f"{route}?{query}", headers=auth())
            assert response.status_code == 400, (route, query, response.status_code)
            error = response.json()["error"]
            assert error["code"] == 400 and word in error["message"], (route, query)
        assert client.get(f"{route}?limit=0").status_code in (401, 403)


def test_the_routes_shed_rather_than_queue(
        client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Each counts or scans, so each goes through the gate the overview, the
    series and the ledger's count share, and answers 503 rather than wait
    behind them; released, the next read is answered."""
    from brain.console import api as apimod

    from .test_console_ledger import ShutGate

    monkeypatch.setattr(apimod, "_overview_gate", ShutGate())
    for route in ROUTES:
        shed = client.get(route, headers=auth())
        assert shed.status_code == 503, route
        assert shed.json()["error"]["detail"]["retry_after_s"] == 1
    monkeypatch.undo()
    for route in ROUTES:
        for _ in range(2):
            assert client.get(route, headers=auth()).status_code == 200, route


def test_the_contract_carries_the_four_routes_and_their_bounds() -> None:
    """`docs/contracts/console-api.md`: the routes in its table, a section
    that names what each reads, the bounds by value and the 400."""
    text = CONTRACT.read_text(encoding="utf-8")
    for row in ("| `GET /api/mind/agenda?limit=&days=` |",
                "| `GET /api/social/speaking_up?limit=&days=` |",
                "| `GET /api/social/addressing?limit=&days=` |",
                "| `GET /api/mind/questions?limit=&days=` |"):
        assert row in text, row
    section = text.split(
        "## The agenda, speaking up, addressing and the questions (brief 649 slice 4)", 1)
    assert len(section) == 2, "the contract has no section for slice 4's views"
    body = section[1].split("\n## ", 1)[0]
    for said in ("`mind.agenda`", "`social.moment`", "`social.declines`", "`social.last_bid`",
                 "`social.own_line`", "`social.addressing`", "`social.question_left`",
                 "`social.dismissal`", "`social.initiate`", "`social.decision`",
                 "`mind.say`", "`held_by`", "`standing`", "`sentence`", "`since_ts`",
                 "`reply_window_s`", "`nobody_in_view`", "`by_route`", "`answer_chars`",
                 "`judgements`", "`curiosity.answered`",
                 "monotonic", "no source", "**400**", "**503**", "curiosity_status",
                 "No index and no migration"):
        assert said in body, f"the contract does not say {said}"
    for value in (social_views.ROWS_DEFAULT, social_views.ROWS_MAX, social_views.DAYS_DEFAULT,
                  social_views.DAYS_MAX, social_views.FAMILIES_SHOWN):
        assert f"**{value}**" in body, value
    for scanned in (social_views.GATE_COUNT_ROWS, social_views.CURIOSITY_SCAN):
        assert f"{scanned:,}" in body, scanned


def test_speaking_up_counts_its_acts_on_the_day_its_declines_are_counted_on(seeded: Any) -> None:
    """ONE CARD, ONE DAY. `declines_today` is the moment's own robot-day count
    (`state.social.declines`, 04:00 to 04:00 local) and no ledger row recounts
    it per UTC day, so the card's acts are counted on the robot's day too,
    and the answer says so. The arm's day is its own row's, read back."""
    from mind.common import DEFAULT_TZ
    from mind.reach_out import robot_day

    _led(seeded, social_views.SOURCE, {"event": social_views.ACT_EVENT})
    now = _clock(seeded)
    got = social_views.speaking_up(seeded, now=now)
    assert got["counts"]["day"] == "robot"
    assert got["counts"]["to"] == robot_day(now, DEFAULT_TZ)
    assert got["summary"]["acts_today"] == 1
    assert ledger_views.robot_day_of(_iso(now)) == robot_day(now, DEFAULT_TZ)
    assert ledger_views.counts(seeded, social_views.SOURCE, (social_views.ACT_EVENT,), 1,
                               now=now)["day"] == "utc"


def test_a_robot_day_count_is_on_the_robot_day_where_the_two_days_part(seeded: Any) -> None:
    """The robot's day (04:00 to 04:00 local) and UTC's part for some hours
    of every day. The arm's `now` is found from its own row's stamp: the
    first hour at or after it where the two days differ, so the arm tests the
    parting whatever the clock says when it runs."""
    from mind.common import DEFAULT_TZ
    from mind.reach_out import robot_day

    _led(seeded, social_views.SOURCE, {"event": social_views.ACT_EVENT})
    at = _clock(seeded)
    utc_day = lambda t: time.strftime("%Y-%m-%d", time.gmtime(t))  # noqa: E731
    now = next(at + h * 3600.0 for h in range(48)
               if utc_day(at + h * 3600.0) != robot_day(at + h * 3600.0, DEFAULT_TZ))
    robot = ledger_views.counts(seeded, social_views.SOURCE, (social_views.ACT_EVENT,), 2,
                                now=now, robot_day=True)
    utc = ledger_views.counts(seeded, social_views.SOURCE, (social_views.ACT_EVENT,), 2,
                              now=now)
    assert (robot["day"], robot["to"]) == ("robot", robot_day(now, DEFAULT_TZ))
    assert (utc["day"], utc["to"]) == ("utc", utc_day(now))
    assert robot["to"] != utc["to"]
    #: The row is counted on its own robot day in the one, its UTC day in the other.
    assert robot["events"][social_views.ACT_EVENT]["by_day"].get(
        robot_day(at, DEFAULT_TZ)) == 1
    assert utc["events"][social_views.ACT_EVENT]["by_day"].get(utc_day(at)) == 1


def test_the_score_puts_each_outcome_on_the_robot_day_its_counts_are_on() -> None:
    """ONE CARD, ONE DAY, for the score too. Speaking up counts on the
    robot's day (04:00 to 04:00 local), so the score's window starts on a
    robot day and each outcome is put on its robot day. An outcome at 02:00
    UTC is on the previous robot day (18:00 or 19:00 local the evening
    before), so a window that starts on that UTC date leaves it out; read
    by its UTC date it would be counted. The stamps are built from the clock,
    not typed."""
    import datetime as dt

    from mind.common import DEFAULT_TZ
    from mind.reach_out import robot_day

    today = dt.datetime.now(dt.UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    early = today + dt.timedelta(hours=2)
    stamp = early.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    assert robot_day(early.timestamp(), DEFAULT_TZ) < stamp[:10]

    class Rows:
        def query(self, table: str, where: Any = None, order: Any = None,
                  limit: Any = None) -> list[dict[str, Any]]:
            return [{"id": 1, "ts": stamp, "source": "social",
                     "json": {"event": social_views.OUTCOME_EVENT, "verdict": "positive"}}]

    counts = {"day": "robot", "days": 1, "from": stamp[:10], "events": {}}
    got = social_views._score(Rows(), counts, {})
    assert got is not None and got["day"] == "robot"
    assert (got["judged"], got["positive"]) == (0, 0), got
    utc = social_views._score(Rows(), {**counts, "day": "utc"}, {})
    assert (utc["judged"], utc["positive"]) == (1, 1), utc
