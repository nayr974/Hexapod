"""BRIEF 480: a new goal comes with its first step.

`personality.md` section 4 (the inner life: goals and their pursuit). 479's
once-run minted "Engage with the unboxed Star Trek MTG starter set" (his turns
24392, 24396) as the focus with the fixed sentence "Name one concrete thing I
can do or check next, and a cue for when." as its step, because the model gave
none; and its 3 updates went to goals the same pass archived (`updated` 3,
`uncited_archived` 4). Each arm here reproduces one of those on the pre-480
code.

EVERY DAY IS DERIVED FROM A SEEDED ROW (CLAUDE.md, TESTS): a target day is the
robot-day of the turn just seeded; the step faculty's clock starts inside the
robot-day of a seeded anchor turn. The store is the real one.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import json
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
BENCH_SESSION = "bench-480"
MTG = "Engage with the unboxed Star Trek MTG starter set"
HIS_MTG = "I just unboxed the Star Trek MTG starter set, the Magic decks are great."
PLACEHOLDER = goals.ACTIVE_FALLBACK
OLD_TITLES = ("Voice the Atlas Sound recommendation", "Investigate acoustic geolocation risks")
FIRST_STEP = "Ask him which of the two decks he opened first, when he next sits at the desk"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


class Gateway:
    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.schemas: list[dict] = []

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer="nightly"):
        self.schemas.append(dict(schema))
        return self.replies.pop(0) if self.replies else {"new": [], "update": []}


def _robot_day(at: float) -> _dt.date:
    return _dt.date.fromisoformat(reach_out.robot_day(at, TZ))


def _his_turn(store, text: str = HIS_MTG, *, session: str = SESSION) -> dict:
    turn_id = store.append("turns", {"session_id": session, "role": "user",
                                     "source": "voice", "text": text}, writer="test.480")
    return store.query("turns", where={"id": turn_id}, limit=1)[0]


def _night(store, gateway, day):
    return goals.nightly(store, Context(target_date=day, data={"day_summary": "a day"},
                                        gateway=gateway, session_id=SESSION), day)


def _rows(store, event: str) -> list[dict]:
    rows = store.query("ledger", where={"source": goals.LEDGER_SOURCE}, order="id desc",
                       limit=500)
    return [r["json"] for r in rows if r["json"].get("event") == event]


def _shown(store, row: dict, at: float) -> list[str]:
    """Every rendering of the goal row a turn or a pass reads: the Self block's
    goal line, the prelude's `On my mind` goal, the subconscious's want, and the
    nightly pass's own listing."""
    from brain.context import blocks, self_block
    from brain.mind_loop import subconscious

    ctx = self_block.Ctx(state={self_block.GOALS_KEY: row}, now=at)
    wants = json.dumps(subconscious.build_wants(store, at))
    return [self_block._goal(ctx), blocks.on_my_mind_goal(row), wants,
            goals.render_goal_line(goals.load(store)), goals.current_goals_str(goals.load(store))]


# ------------------------------------------------------- (1) the schema


def test_an_answer_with_NO_NEXT_STEP_fails_the_SCHEMA_the_call_is_given(store):
    """479's MTG goal came back with no `next_step`. RED on pre-480 code: the
    field is optional, so the answer is schema-valid."""
    turn = _his_turn(store)
    gateway = Gateway({"new": [], "update": []})
    _night(store, gateway, _robot_day(epoch(turn["ts"])))
    (schema,) = gateway.schemas
    token = f"t{turn['id']}"
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"new": [{"title": MTG, "cites": [token]}]}, schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"new": [{"title": MTG, "cites": [token], "next_step": ""}]},
                            schema)
    jsonschema.validate({"new": [{"title": MTG, "cites": [token],
                                  "next_step": FIRST_STEP}]}, schema)
    #: The prompt says what a first step is: the robot's own, and an occasion.
    assert "occasion" in json.dumps(goals.nightly_messages(goals.load(store), None))


# ------------------------------------------------- (2) the placeholder


def test_the_PLACEHOLDER_is_in_NO_STORED_GOAL_and_NO_RENDERED_BLOCK(store):
    """RED on pre-480 code: a goal minted with no step (the model's 479
    answer) is stored with the placeholder, and the goal line shows it."""
    turn = _his_turn(store)
    at = epoch(turn["ts"])
    out = _night(store, Gateway({"new": [{"title": MTG, "cites": [f"t{turn['id']}"],
                                          "about": "him", "kind": "project"}],
                                 "update": [], "focus": ""}), _robot_day(at))
    assert out["minted"] == 1, out
    row = goals.load(store)
    (goal,) = goals.active_goals(row)
    assert goal["next_step"] == ""
    #: An inert step is no step either, at the mint and on an update.
    state = goals.load(store)
    assert goals.mint(state, title="Another thing", now=at,
                      next_step="let it rest")["next_step"] == ""
    target = goals.find(state, goal["id"])
    goals.apply_update(state, target, {"next_step": "wait and see"}, now=at)
    assert target["next_step"] == ""
    assert PLACEHOLDER not in json.dumps(state)
    stored = store.query("state", where={"key": goals.STATE}, limit=1)
    assert stored and PLACEHOLDER not in json.dumps(stored[0]["json"])
    for shown in _shown(store, row, at):
        assert PLACEHOLDER not in shown, shown
    assert MTG in row["goal_line"]


def test_a_goal_STORED_WITH_THE_PLACEHOLDER_reads_and_renders_WITHOUT_A_STEP(store):
    """The live MTG goal's row was written before 480. RED on pre-480 code:
    `load` and the Self block hand the placeholder on."""
    at = epoch(_his_turn(store)["ts"])
    goal = {"id": goals.goal_id(MTG), "title": MTG, "kind": "project", "horizon": "near",
            "motivation": "", "next_step": PLACEHOLDER, "progress": 0.0,
            "progress_note": "", "status": goals.ACTIVE, "origin": "pass",
            "created": "x", "last_progressed": "x", "log": [], "cites": ["t1"]}
    store.set("state", goals.STATE, {"json": {
        "goals": [goal], "archived": [], "focus_id": goal["id"],
        "goal_line": f"Working toward: {MTG} (next: {PLACEHOLDER})", "version": 1}},
        writer="test.480")
    row = store.query("state", where={"key": goals.STATE}, limit=1)[0]["json"]
    state = goals.load(store)
    assert goals.find(state, goal["id"])["next_step"] == ""
    assert PLACEHOLDER not in json.dumps(state)
    for shown in _shown(store, row, at):
        assert PLACEHOLDER not in shown, shown
    assert f"Working toward: {MTG}" in _shown(store, row, at)[0]


# ------------------------------------- (3) archived before updates


def test_an_UPDATE_aimed_at_a_goal_ARCHIVED_in_the_SAME_PASS_is_NOT_APPLIED(store):
    """479: `updated` 3 and `uncited_archived` 4 on one pass. RED on pre-480
    code: the update lands on the old goal (its note, its progress), then the
    goal is retired, and the row says it was updated."""
    turn = _his_turn(store)
    at = epoch(turn["ts"])
    state = goals.load(store)
    old = [goals.mint(state, title=t, now=at - DAY, next_step="check it when he is in")
           for t in OLD_TITLES]
    goals.save(store, state, now=at - DAY)
    note = "Thought about it again; still nothing he asked for."
    out = _night(store, Gateway({
        "new": [{"title": MTG, "cites": [f"t{turn['id']}"], "about": "him",
                 "next_step": FIRST_STEP}],
        "update": [{"id": old[0]["id"], "progress_delta": 0.2, "progress_note": note,
                    "next_step": "Read up on it when the night is quiet"}],
        "focus": goals.goal_id(MTG)}), _robot_day(at))
    assert out["minted"] == 1 and out["uncited_archived"] == 2, out
    assert out["updated"] == 0, out
    after = goals.load(store)
    gone = next(g for g in after["archived"] if g["id"] == old[0]["id"])
    assert gone["progress"] == 0.0 and gone["progress_note"] == "" and not gone["log"]
    assert gone["next_step"] == "check it when he is in"
    (pass_row,) = _rows(store, goals.PASS_EVENT)
    assert pass_row["updates_archived"] == 1
    (dropped,) = pass_row[goals.DROPPED_FIELD]
    assert dropped["id"] == old[0]["id"] and dropped["as"] == goals.DROPPED_ARCHIVED
    assert dropped["progress_note"] == note
    assert after["last_pass"][goals.DROPPED_FIELD] == [dropped]
    (new,) = goals.active_goals(after)
    assert new["next_step"] == FIRST_STEP and after["focus_id"] == new["id"]


# ------------------------------------------ (2)/(4) the step faculty


def _harness(store, start: float, *replies: dict):
    from brain.mind_loop import inner_life
    from brain.mind_loop.loop import MindConfig, MindLoop
    from brain.turn import ManualClock, RunEngine

    from tests.rules import relief_bench
    from tests.rules.test_inner_life_research import ScriptedGateway

    clock = {"t": start}
    engine = RunEngine(store=store, gateway=ScriptedGateway(*["DETAIL x | y | z"] * 4),
                       broadcast=lambda s, f: None, clock=ManualClock(1000.0),
                       merge_window_s=0.0)
    loop = MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: clock["t"])
    transport, sent = relief_bench.engine(*replies)
    relief_bench.wire(loop, transport)
    return inner_life.InnerLife(loop), clock, sent


@pytest.mark.parametrize("seeded", ["", PLACEHOLDER])
def test_the_STEP_FACULTY_gives_a_STEPLESS_goal_its_first_step_at_its_next_run(
        store, seeded):
    """`InnerLife._idle_goal_step` -> `_daily_goal_step` ->
    `ReflectiveJobs.run_goal_daily_step` -> `goals.apply_daily_step`, over the
    real client at the transport. RED on pre-480 code: a goal with no step
    (or the placeholder, as the live MTG goal is stored) is never `doable`, so
    no tick runs for it and the goal stays stepless for ever."""
    from mind import daynotes

    anchor = epoch(_his_turn(store, "anchor", session=BENCH_SESSION)["ts"])
    start, _end = daynotes.note_day_bounds(_robot_day(anchor), TZ)
    state = goals.load(store)
    goal = goals.mint(state, title=MTG, now=start + 3600.0)
    goal["next_step"] = seeded
    goals.save(store, state, now=start + 3600.0)

    faculty, clock, sent = _harness(
        store, start + 2 * 3600.0,
        {"thought": "He has the decks out.", "next_step": FIRST_STEP})
    got = asyncio.run(faculty.mull("act", now=clock["t"]))
    assert got.get("goal_step", {}).get("step_written") is True, got
    assert len(sent) == 1
    body = json.dumps(sent[0])
    assert MTG in body and "next_step" in body and PLACEHOLDER not in body
    after = goals.find(goals.load(store), goal["id"])
    assert after["next_step"] == FIRST_STEP
    #: Writing the first step is not taking one: no step is logged today.
    assert not after.get("log") and not goals.stepped_today(after, clock["t"])
    (row,) = _rows(store, goals.EVENT_STEP_WRITTEN)
    assert row["goal"] == goal["id"] and row["step"] == FIRST_STEP
    assert f"(next: {FIRST_STEP})" in goals.load(store)["goal_line"]


def test_an_INERT_first_step_leaves_the_goal_stepless_and_is_asked_once_a_day(store):
    """An answer that names nothing to do is refused with its text, the goal
    stays without a step, and the faculty does not ask again that robot-day.
    RED on pre-480 code: there is no step-writing pass at all."""
    at = epoch(_his_turn(store)["ts"])
    state = goals.load(store)
    goal = goals.mint(state, title=MTG, now=at)
    goals.save(store, state, now=at)
    pass_ = goals.prepare_daily_step(store, at)
    assert pass_ is not None and pass_.writes_step and "next_step" in json.dumps(pass_.schema)
    got = goals.apply_daily_step(store, at, {"thought": "", "next_step": "let it rest"}, pass_)
    assert got.get("step_written") is False, got
    assert goals.find(goals.load(store), goal["id"])["next_step"] == ""
    (row,) = _rows(store, goals.EVENT_STEP_WRITTEN)
    assert row["refused"] and row["answer"] == "let it rest"
    assert goals.prepare_daily_step(store, at + 60.0) is None
    assert goals.prepare_daily_step(store, at + DAY) is not None
