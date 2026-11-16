"""BRIEF 479: a good goal is not thrown away for a missing field.

`personality.md` section 4 (the inner life: goals). On 478's once-run for
robot-day 11-13 the model proposed "Identify Slay the Spire 2 melody
character" and "Find out Ryan's job title and career goals" and BOTH were
refused twice because its answers carried no `cites` field; its update to the
audit goal was dropped because it wrote `audit_internal_search_tool_reliability`
and the stored id has spaces (`dropped_ids` 2, the focus among them). Each arm
here reproduces one of those on the pre-479 code.

EVERY DAY IS DERIVED FROM A SEEDED ROW (CLAUDE.md, TESTS): each target day is
the robot-day of the turn just seeded.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any

import jsonschema
import pytest
from brain.store import Store
from mind.common import DEFAULT_TZ, epoch
from mind.nightly import Digest as Context

from mind import goals, reach_out

TZ = DEFAULT_TZ
DAY = 86400.0
SESSION = "reachy"
MELODY = "Identify Slay the Spire 2 melody character"
HIS_MELODY = "That melody from Slay the Spire 2, which character plays it?"
OLD_TITLES = ("Voice the Atlas Sound recommendation", "Investigate acoustic geolocation risks",
              "Audit internal search tool reliability",
              "Develop a verification protocol for temporal cross-referencing")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


class Gateway:
    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.messages: list[list[dict]] = []
        self.schemas: list[dict] = []

    @property
    def calls(self) -> int:
        return len(self.messages)

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer="nightly"):
        self.messages.append(list(messages))
        self.schemas.append(dict(schema))
        return self.replies.pop(0) if self.replies else {"new": [], "update": []}


def _robot_day(at: float) -> _dt.date:
    return _dt.date.fromisoformat(reach_out.robot_day(at, TZ))


def _his_turn(store, text: str) -> dict:
    turn_id = store.append("turns", {"session_id": SESSION, "role": "user",
                                     "source": "voice", "text": text}, writer="test.479")
    return store.query("turns", where={"id": turn_id}, limit=1)[0]


def _night(store, gateway, day):
    return goals.nightly(store, Context(target_date=day, data={"day_summary": "a day"},
                                        gateway=gateway, session_id=SESSION), day)


def _rows(store, event: str) -> list[dict]:
    rows = store.query("ledger", where={"source": goals.LEDGER_SOURCE}, order="id desc",
                       limit=500)
    return [r["json"] for r in rows if r["json"].get("event") == event]


def _new(title: str, **extra: Any) -> dict:
    return {"title": title, "kind": "project", "horizon": "near", "about": "world",
            "motivation": "he asked about it today",
            "next_step": "Look it up tonight and tell him tomorrow", **extra}


def _seed_old(store, at: float) -> list[dict]:
    state = goals.load(store)
    old = [goals.mint(state, title=t, now=at) for t in OLD_TITLES]
    goals.save(store, state, now=at)
    assert all(g is not None and not g.get(goals.CITES_FIELD) for g in old)
    return old


def test_an_answer_WITHOUT_CITES_fails_the_SCHEMA_the_call_is_given(store):
    """11-13: both new goals came back with no `cites` member at all. RED on
    pre-479 code: `cites` is optional, so the answer is schema-valid."""
    turn = _his_turn(store, HIS_MELODY)
    day = _robot_day(epoch(turn["ts"]))
    gateway = Gateway({"new": [], "update": []})
    _night(store, gateway, day)
    (schema,) = gateway.schemas
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"new": [{"title": MELODY}]}, schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"new": [{"title": MELODY, "cites": []}]}, schema)
    #: Only a token the pass was shown is a citation the shape allows.
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"new": [{"title": MELODY, "cites": ["t999999"]}]}, schema)
    #: BRIEF 480 (1): a new goal also carries its first step.
    jsonschema.validate({"new": [{"title": MELODY, "cites": [f"t{turn['id']}"],
                                  "next_step": "Look it up and tell him when he is back"}]},
                        schema)


def test_an_UNCITED_goal_his_turn_CARRIES_is_minted_cited_by_MATCH_with_that_turn(store):
    """11-13: "Identify Slay the Spire 2 melody character", no `cites`, refused
    twice. RED on pre-479 code: refused, sent back, refused again."""
    _his_turn(store, "What is on the calendar tomorrow?")
    turn = _his_turn(store, HIS_MELODY)
    _his_turn(store, "Okay, goodnight.")
    day = _robot_day(epoch(turn["ts"]))
    #: One with no `cites` member, one citing a turn it was never shown.
    #: BRIEF 495: the second is its own goal, not a rewording of the first
    #: ("Name the Slay the Spire 2 character with that melody" is now refused
    #: as a duplicate by content, `goals.duplicates`). BRIEF 508: by the one
    #: matcher "Learn which Slay the Spire 2 character plays that tune" is
    #: MELODY's subject too (slay, spire, character), so the second shares one
    #: word with it and two with his turn.
    gateway = Gateway({"update": [], "new": [
        _new(MELODY), _new("Learn who plays that melody", cites=["t999999"])]})
    out = _night(store, gateway, day)
    assert gateway.calls == 1, "a carried goal is not sent back"
    assert out["minted"] == 2 and out["refused"] == 0, out
    minted = goals.active_goals(goals.load(store))
    assert [g["title"] for g in minted][0] == MELODY
    for goal in minted:
        assert goal[goals.CITES_FIELD] == [f"t{turn['id']}"], goal
        assert goal[goals.CITED_BY_FIELD] == goals.CITED_BY_MATCH, goal
        assert goal[goals.FROM_FIELD] == [{"kind": goals.CITE_TURN, "ref": turn["id"]}]


def test_a_goal_NO_TURN_CARRIES_and_one_about_its_OWN_SEARCH_are_refused_WITH_TEXT(store):
    """The match never makes a citation out of nothing, and never mints a goal
    about the robot's own search. RED on pre-479 code: the search goal is
    refused as `uncited`, not for what it is about."""
    turn = _his_turn(store, "Your search kept failing on the reliability of that tool.")
    day = _robot_day(epoch(turn["ts"]))
    nobody = "Learn the history of Byzantine mosaics"
    search = "Audit internal search tool reliability"
    gateway = Gateway({"update": [], "new": [_new(nobody), _new(search)]},
                      {"update": [], "new": [_new(nobody)]})
    out = _night(store, gateway, day)
    assert out["minted"] == 0, out
    (row,) = _rows(store, goals.REFUSED_EVENT)
    whys = {r["title"]: r["why"] for r in row[goals.REFUSED_GOALS_FIELD]}
    assert whys == {nobody: goals.REFUSED_UNCITED, search: goals.REFUSED_WORKINGS}, whys
    kept = next(r for r in row[goals.REFUSED_GOALS_FIELD] if r["title"] == nobody)
    assert kept["next_step"] == "Look it up tonight and tell him tomorrow"
    assert goals.active_goals(goals.load(store)) == []


def test_an_UNDERSCORED_id_updates_the_goal_stored_WITH_SPACES_and_a_miss_keeps_its_TEXT(
        store):
    """11-13: `audit_internal_search_tool_reliability` against the stored
    "audit internal search tool reliability", update and focus both dropped.
    RED on pre-479 code: `dropped_ids` 3, nothing updated, no text kept."""
    turn = _his_turn(store, "Nothing much today.")
    day = _robot_day(epoch(turn["ts"]))
    _seed_old(store, epoch(turn["ts"]) - 2 * DAY)
    long_title = OLD_TITLES[3]
    assert goals.goal_id(long_title) != goals.slug(long_title), "the id is truncated"
    gateway = Gateway({"new": [], "focus": "audit_internal_search_tool_reliability",
                       "update": [
                           {"id": "audit_internal_search_tool_reliability",
                            "progress_delta": 0.1, "progress_note": "ran three probes"},
                           #: A miss on the (truncated) id, found by its title.
                           {"id": "develop_a_verification_protocol_for_temporal_"
                                  "cross-referencing", "progress_delta": 0.05},
                           {"id": "no-such-goal", "progress_note": "kept, not lost"}]})
    out = _night(store, gateway, day)
    assert out["updated"] == 2 and out["dropped_ids"] == 1, out
    state = goals.load(store)
    audit = goals.find(state, "audit internal search tool reliability")
    assert audit["progress"] == pytest.approx(0.1)
    assert goals.find(state, goals.goal_id(long_title))["progress"] == pytest.approx(0.05)
    assert state["focus_id"] == "audit internal search tool reliability"
    (passed,) = _rows(store, goals.PASS_EVENT)
    (dropped,) = passed[goals.DROPPED_FIELD]
    assert dropped["id"] == "no-such-goal" and dropped["progress_note"] == "kept, not lost"
    assert dropped["as"] == "update"


def test_minting_a_MATCHED_goal_ARCHIVES_the_old_UNCITED_four(store):
    """471's rule, run by a goal the match cited. RED on pre-479 code: the
    goal is refused, nothing is minted, the four uncited goals stand."""
    turn = _his_turn(store, HIS_MELODY)
    day = _robot_day(epoch(turn["ts"]))
    old = _seed_old(store, epoch(turn["ts"]) - 5 * DAY)
    gateway = Gateway({"update": [], "new": [_new(MELODY)]})
    out = _night(store, gateway, day)
    assert out["minted"] == 1 and out["uncited_archived"] == len(OLD_TITLES), out
    after = goals.load(store)
    assert [g["title"] for g in goals.active_goals(after)] == [MELODY]
    archived = {g["id"]: g for g in after["archived"]}
    assert all(archived[g["id"]][goals.RETIRED_FIELD] == goals.RETIRED_UNCITED for g in old)
