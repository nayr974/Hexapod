"""BRIEF 916: the minting passes can actually offer a project of its own.

Decision 385 ("it starts projects itself, from its own interests: creative
pieces, learning, research it is personally interested in"), 386 (the friction
on starting), design `docs/research/projects-design-2026-12-09.md` sections 2
and 9; personality.md 6.1.

The live read of 12-09: the nightly pass at 08:52:43Z offered kind `project`
"Investigate Slay the Spire Defect synergy", citing ONLY his turns, and it was
refused `step_of_goal` (it shared words with a goal it held). A minted project
needed `subject` or an `i` cite for a page, and the nightly schema had no
`subject`. Here:

(a) the nightly pass and the idle mind's propose carry a `project` slot apart
    from `new` ("one project of your own you would take on, or none"), shown
    its interests, tastes, open questions and findings first; `subject` names
    the page (the title when blank);
(b) an enrichment choice of 370 to make, research or go deeper mints a project;
(c) a project offered on a goal of its own promotes that goal; one grounded
    only in his turns is refused `own_grown`.

Each test asserts with literals (the slot's name, the event, the refusal), so
on the pre-916 code each is red on its own assertion, never on a missing name.
EVERY DAY IS DERIVED FROM A SEEDED ROW (CLAUDE.md, TESTS).
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import time
import types
from typing import Any

import pytest
from brain.store import Store
from mind.common import DEFAULT_TZ, epoch
from mind.nightly import Digest as Context

from mind import goals, interests, pages, projects, reach_out, relief
from tests.rules import pages_harness as H

TZ = DEFAULT_TZ
SESSION = H.SESSION
SUBJECT = "Tide pools"
SLOT = "project"
OFFERED = "goals.project.offered"
FOUR = [
    {"what": "Write down what I already know about it",
     "done_when": "a list of at least five things with one line each"},
    {"what": "Compare three of them on how they work",
     "done_when": "three things compared on water, heat and hiding"},
    {"what": "Draft a short field guide page from the comparison",
     "done_when": "a draft page of about two hundred words exists"},
    {"what": "Revise the field guide page into its finished form",
     "done_when": "the finished page reads cleanly start to end"},
]


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "projects-916.db") as handle:
        yield handle


class Gateway:
    """The nightly call's transport: the replies in order, each call kept."""

    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.messages: list[list[dict]] = []
        self.schemas: list[dict] = []

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer="nightly"):
        self.messages.append(list(messages))
        self.schemas.append(dict(schema))
        return self.replies.pop(0) if self.replies else {"new": [], "update": []}


def _turn(store: Any, text: str) -> tuple[int, float]:
    """His turn on the live session, and the store's own stamp of it."""
    ident = H.his_turn(store, text)
    row = store.query("turns", where={"id": ident}, limit=1)[0]
    return ident, float(epoch(row.get("ts")) or H.wall(store))


def _day(at: float) -> _dt.date:
    return _dt.date.fromisoformat(reach_out.robot_day(at, TZ))


def _interest(store: Any, subject: str, at: float, *, page: bool = True) -> None:
    state = interests.load(store)
    interests.touch(state, subject, source=interests.SOURCE_THEME, ref="turn:1", now=at)
    interests.assign_ids(state)
    interests.save(store, state, now=at)
    if page:
        entry = interests.find(interests.load(store), subject)
        pages.save_page(store, pages.empty_page(entry[interests.ID_FIELD], name=subject),
                        now=at)


def _night(store: Any, gateway: Gateway, day: _dt.date) -> dict:
    return goals.nightly(store, Context(target_date=day, data={"day_summary": "a day"},
                                        gateway=gateway, session_id=SESSION), day)


def _rows(store: Any, event: str) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": goals.LEDGER_SOURCE},
                                           order="id")
            if (r.get("json") or {}).get("event") == event]


def _token(store: Any, day: _dt.date, kind: str, ref: str) -> str:
    sources = goals.mint_sources(store, day, tz=TZ, session=SESSION)
    return next(t for t, s in sources.items()
                if s.get("kind") == kind and str(s.get("ref")) == str(ref))


def _projects(store: Any) -> list[dict]:
    return [g for g in goals.load(store).get("goals") or ()
            if g.get("kind") == "project" and not goals.is_enrichment(g)]


def _seed_goal(store: Any, at: float, *, title: str, kind: str, cites_turn: int,
               stages: list[dict] | None = None, subject: str = "") -> dict:
    state = goals.load(store)
    made = goals.mint(state, title=title, now=at, kind=kind, origin="pass",
                      motivation="it came up", next_step="Look up what lives in them")
    assert made is not None
    made[goals.FROM_FIELD] = [{"kind": goals.CITE_TURN, "ref": cites_turn}]
    made[goals.CITES_FIELD] = [f"t{cites_turn}"]
    made["log"] = [{"at": made["created"], "note": "first looked into"}]
    if subject:
        made[goals.SUBJECT_FIELD] = subject
    if stages is not None:
        made[projects.STAGES_FIELD] = [{**s, "state": projects.OPEN} for s in stages]
    goals.save(store, state, now=at)
    return made


# ------------------------------------------------------------- (a) the slot


def test_the_nightly_prompt_shows_the_project_slot_with_its_interests_first_and_the_schema_carries_subject(  # noqa: E501
        store):
    turn, at = _turn(store, "I spent the whole evening playing Slay the Spire again")
    _interest(store, SUBJECT, at)
    #: BRIEF 924 (planning's binding definition): the slot shows an interest
    #: only when it has WORKED it; one read of its own kept on its page.
    entry = interests.find(interests.load(store), SUBJECT)
    page = pages.load_page(store, entry[interests.ID_FIELD])
    assert pages.file(store, page, "tool_calls:916", kind=pages.K_READ, via=pages.VIA_KEY,
                      standing=pages.FOUND, now=at)
    pages.save_page(store, page, now=at)
    gateway = Gateway({"new": [], "update": [], SLOT: []})
    _night(store, gateway, _day(at))
    system, user = (m["content"] for m in gateway.messages[0])
    assert "one project of your own you would take on, or none" in system, system
    lines = user.splitlines()
    head = next((i for i, line in enumerate(lines) if line.startswith("For the project slot")),
                None)
    assert head is not None, user
    slot = lines[head:]
    # Its own first: the interests head the slot, then its tastes and questions.
    assert slot[1] == "My interests:" and SUBJECT in slot[2], slot
    assert slot.index("My tastes:") < slot.index("My open questions:") \
        < slot.index("What I found out:"), slot
    # His turns of the day are not the slot's ground.
    assert not any(f"[t{turn}]" in line for line in slot), slot
    schema = gateway.schemas[0]["properties"]
    assert SLOT in schema, sorted(schema)
    item = schema[SLOT]["items"]
    assert "subject" in item["properties"] and "subject" in item["required"], item
    assert f"t{turn}" not in item["properties"]["cites"]["items"].get("enum", ()), item
    assert "subject" in schema["new"]["items"]["properties"]
    # The idle mind's propose carries the same slot.
    assert SLOT in goals.PROPOSE_SCHEMA["properties"]


def test_a_nightly_project_citing_no_interest_gets_its_page_and_its_plan_call(store):
    _turn_id, at = _turn(store, "the weather was grey all day")
    _night(store, Gateway({"new": [], "update": [], SLOT: [{
        "title": "Write a field guide to the tide pools", "subject": SUBJECT,
        "motivation": "I keep wondering how anything lives there", "cites": []}]}),
        _day(at))
    made = _projects(store)
    assert [g["title"] for g in made] == ["Write a field guide to the tide pools"], made
    goal = made[0]
    assert goal.get(goals.SUBJECT_FIELD) == SUBJECT and goal["origin"] == "self"
    page = projects.work_page(store, goal)
    assert page is not None, "no page was made from its subject"
    rows = _rows(store, OFFERED)
    assert len(rows) == 1 and rows[0]["status"] == "minted" and rows[0]["plan"] is True, rows
    assert rows[0]["page"] == page["id"]
    assert projects.route(store, goal["id"], rows[0]["at"]) == projects.PLAN_NAME


def test_none_mints_nothing_and_writes_no_refusal(store):
    _turn_id, at = _turn(store, "the weather was grey all day")
    _interest(store, SUBJECT, at)
    gateway = Gateway({"new": [], "update": [], SLOT: []})
    _night(store, gateway, _day(at))
    # "Or none" was a real answer to a real slot.
    assert SLOT in gateway.schemas[0]["properties"]
    assert _projects(store) == []
    assert _rows(store, OFFERED) == [] and _rows(store, goals.REFUSED_EVENT) == []


# ------------------------------------------------------- (b) the enrichment


@pytest.mark.asyncio
async def test_an_enrichment_choice_to_research_mints_a_project(store):
    from brain.mind_loop import activities as act

    at = H.wall(store)

    class Jobs:
        def goal_step_due(self, now: float) -> tuple[bool, str, float]:
            return True, "", 0.0

        async def run_goal_step(self, goal_id: str, *, by: str = "") -> dict[str, Any]:
            return {"goal": goal_id, "by": by}

    task = act.Activities(types.SimpleNamespace(store=store, reflective=Jobs(),
                                                now=lambda: at))
    task._relief_asked_at = at
    task._relief_t0 = time.monotonic()
    done = asyncio.get_running_loop().create_future()
    done.set_result({"outcome": "ran", "decided": True, "choice": relief.RESEARCH,
                     "title": "How barn owls hunt in the dark", "topic": "Barn owls",
                     "plan": ["read about their hearing", "write down what I learn"]})
    task._relief_task = done
    out = await task._relief(act.Readings(research_wired=True, research_quiet=True), at)
    made = _projects(store)
    assert [g["title"] for g in made] == ["How barn owls hunt in the dark"], (
        out, goals.load(store).get("goals"))
    assert goals.open_enrichment(goals.load(store)) is None
    assert projects.work_page(store, made[0]) is not None
    assert projects.route(store, made[0]["id"], at) == projects.PLAN_NAME


# ----------------------------------------------------- (c) the overlap


def test_an_offer_overlapping_its_own_ordinary_goal_promotes_it_and_keeps_its_log(store):
    turn, at = _turn(store, "what lives in the tide pools at the beach?")
    _interest(store, SUBJECT, at)
    title = "Make a field guide to the tide pools"
    held = _seed_goal(store, at, title=title, kind="practice", cites_turn=turn)
    day = _day(at)
    token = _token(store, day, goals.CITE_INTEREST, SUBJECT)
    _night(store, Gateway({"new": [{
        "title": title, "kind": "project", "cites": [token], "subject": SUBJECT,
        "about": "world", "next_step": "Look up what lives in them"}], "update": []}), day)
    goal = goals.find(goals.load(store), held["id"])
    assert goal is not None and goal["kind"] == "project", goal
    assert [g["id"] for g in _projects(store)] == [held["id"]]  # promoted, not a second
    assert goal["log"][0]["note"] == "first looked into", goal["log"]
    assert goal.get("promoted", {}).get("kind_was") == "practice", goal
    assert not any(r.get("why") in ("step_of_goal", "duplicate")
                   for row in _rows(store, goals.REFUSED_EVENT) for r in row["goals"])
    assert projects.route(store, goal["id"], at) == projects.PLAN_NAME


def test_an_offer_citing_only_his_turns_is_refused_naming_own_grown(store):
    """The live case of 12-09 08:52:43Z."""
    turn, at = _turn(store, "I keep losing with the Defect in Slay the Spire")
    _seed_goal(store, at, title="Investigate Slay the Spire Defect synergy",
               kind="practice", cites_turn=turn)
    day = _day(at)
    _night(store, Gateway({"new": [{
        "title": "Investigate Slay the Spire Defect synergy", "kind": "project",
        "cites": [f"t{turn}"], "about": "world", "subject": "Slay the Spire",
        "next_step": "Look up the Defect's orb synergies"}], "update": []}), day)
    refused = [r for row in _rows(store, goals.REFUSED_EVENT) for r in row["goals"]]
    assert [r["why"] for r in refused] == ["own_grown"], refused
    assert "only his turns" in refused[0].get("reason", ""), refused
    assert _projects(store) == [] or all(not projects.own_grown(g) for g in _projects(store))


# ---------------------------------------------------- 386: the friction


def test_with_four_projects_held_a_fifth_offer_is_held_by_the_friction(store):
    turn, at = _turn(store, "the weather was grey all day")
    for i in range(4):
        _seed_goal(store, at, title=f"Project number {i}", kind="project", cites_turn=turn,
                   stages=FOUR, subject=f"{SUBJECT} {i}")
    _night(store, Gateway({"new": [], "update": [], SLOT: [{
        "title": "Compose a sea shanty about the tide", "subject": "Sea shanties",
        "cites": []}]}), _day(at))
    fifth = [g for g in _projects(store) if g["title"] == "Compose a sea shanty about the tide"]
    assert len(fifth) == 1, _projects(store)
    rows = _rows(store, OFFERED)
    assert rows and rows[-1]["status"] == "minted" and rows[-1]["plan"] is False, rows
    assert rows[-1]["held"] == 4
    held = _rows(store, projects.EVENT_START_HELD)
    assert len(held) == 1 and held[0]["goal"] == fifth[0]["id"] and held[0]["held"] == 4, held
