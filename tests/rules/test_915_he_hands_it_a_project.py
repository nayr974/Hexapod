"""BRIEF 915 (projects P4; personality.md 6.1; design
`docs/research/projects-design-2026-12-09.md` section 7's P4; decision 385):
he can hand it a project.

Before: a project grew only from the robot's own grounds (`projects.own_grown`);
a turn of his asking it to "take that on as a project" had no route, and a
project that cited only his turn was never started. Now a reply tool,
`start_project`, takes the words of his it acts on (`his_words`, which must
occur in his turn as transcribed, 882's rule) and the subject: it mints a goal
of kind `project` grounded in his turn (origin `ryan`, citing the turn), makes
or finds the subject's page, and queues the plan call (the goal routes to
`projects.PLAN_NAME` and its want is his answer's). His word outweighs 386's
friction on starting; once planned the project counts toward it like any
other. When the plan exists its stages are ONE finding on the goal, told once.
Offered only on a reply to his voice or web turn.

Driven through a real `RunEngine` over a scripted gateway of contract delta
types and a SQLite store in `tmp_path`. Each test reads only names that exist
on the 914 code (new events and statuses are spelled as strings here), so on
it each fails on its own assertion, not at import.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from brain.gateway import TextDelta, ToolCallDelta, UsageDelta
from brain.social import submit as social_submit
from brain.store import Store
from brain.tools import ToolRegistry
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from brain.turn import ManualClock, RunEngine, Turn

from mind import asked, goals, interests, pages, projects, residents
from tests.rules.live_state import no_live_state_dir  # noqa: F401

pytestmark = pytest.mark.asyncio

T0 = 1_000.0
TOOL = "start_project"
HANDED_EVENT = "goals.project.handed"
SUBJECT = "Haiku about the seasons"
HIS_LINE = ("I loved that little poem. Take that on as a project: write me a "
            "sequence of haiku about the seasons and show me.")
HIS_WORDS = "Take that on as a project"
PLAN = [
    {"what": "Read a handful of classic seasonal haiku and note what they do",
     "done_when": "notes on at least six haiku with one line each"},
    {"what": "Draft one haiku for each of the four seasons",
     "done_when": "four drafted haiku, one per season, exist"},
    {"what": "Revise the four into a finished sequence with a title",
     "done_when": "the finished titled sequence reads cleanly start to end"},
]


class ScriptedGateway:
    """Request k streams `script[k]`; the last repeats."""

    def __init__(self, script) -> None:
        self.script = [list(p) for p in script]
        self.requests: list[Any] = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run(self.script[min(len(self.requests) - 1, len(self.script) - 1)])

    async def _run(self, deltas):
        for delta in deltas:
            yield delta
        yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=5)

    async def aclose(self) -> None:
        pass


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-915.db") as handle:
        yield handle


def registry() -> ToolRegistry:
    reg = ToolRegistry()
    reg.register_family("memory", memory_tool.build(ToolsConfig.from_env({})))
    return reg


def call(name: str, arguments: dict[str, Any]) -> ToolCallDelta:
    return ToolCallDelta(id="p1", name=name, arguments_json=json.dumps(arguments))


def hand(his_words: str = HIS_WORDS, subject: str = SUBJECT) -> ToolCallDelta:
    return call(TOOL, {"his_words": his_words, "subject": subject})


def said(text: str = "I'll take that on as a project. [EMOTION:happy]") -> TextDelta:
    return TextDelta(text=text)


async def drive(store, turn: Turn, script) -> tuple[ScriptedGateway, str]:
    gateway = ScriptedGateway(script)
    engine = RunEngine(store=store, gateway=gateway, broadcast=lambda s, f: None,
                       gate=None, clock=ManualClock(T0), tools=registry())
    run_id, _admission = await engine.submit(turn)
    await engine.settle()
    assert run_id is not None
    return gateway, run_id


def his(text: str, *, via: str = "voice") -> Turn:
    return Turn(text=text, trigger=via, via=via, speaker="id:Ryan")


def tool_results(gateway) -> list[dict]:
    out = []
    for message in gateway.requests[-1].messages:
        if message.get("role") == "tool":
            out.append(json.loads(message["content"].split("\n")[0]))
    return out


def projects_of(store) -> list[dict]:
    return [g for g in goals.load(store).get("goals") or ()
            if str(g.get("kind") or "") == projects.KIND]


def handed_rows(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": goals.LEDGER_SOURCE},
                                           order="id")
            if (r.get("json") or {}).get("event") == HANDED_EVENT]


def his_turn_id(store, run_id: str) -> int:
    [row] = store.query("turns", where={"run_id": run_id, "role": "user"}, limit=1)
    return int(row["id"])


def _own_project(store, subject: str, at: float) -> dict:
    """One of its own projects, planned and active, on its own page."""
    state = interests.load(store)
    interests.touch(state, subject, source=interests.SOURCE_THEME, ref="seed", now=at)
    interests.assign_ids(state)
    interests.save(store, state, now=at)
    entry = interests.find(interests.load(store), subject)
    pages.save_page(store, pages.empty_page(entry[interests.ID_FIELD], name=subject), now=at)
    state = goals.load(store)
    made = goals.mint(state, title=f"Learn about {subject.lower()} for myself", now=at,
                      kind="project", origin="self", motivation="I keep wondering")
    made[goals.SUBJECT_FIELD] = subject
    made[projects.STAGES_FIELD] = [{**s, "state": projects.OPEN} for s in PLAN]
    goals.save(store, state, now=at)
    return made


def _plan(store, gid: str, now: float) -> dict:
    pass_ = projects.prepare_plan(store, now, goal_id=gid, by="test")
    assert pass_ is not None and pass_.system, "the plan call is the start's"
    return projects.apply_plan(store, now, {"stages": PLAN}, pass_)


async def test_1_take_that_on_as_a_project_mints_one_grounded_in_his_turn_with_its_plan_queued(
        store):
    gateway, run_id = await drive(store, his(HIS_LINE), [[hand()], [said()]])
    [result] = tool_results(gateway)
    made = projects_of(store)
    # RED on 914: there is no such tool; nothing is minted.
    assert len(made) == 1, (result, made)
    goal = made[0]
    turn_id = his_turn_id(store, run_id)
    assert result.get("ok") is True and result.get("goal") == goal["id"], result
    assert goal["origin"] == "ryan"
    assert {"kind": goals.CITE_TURN, "ref": turn_id} in [
        {"kind": f.get("kind"), "ref": f.get("ref")} for f in goal.get(goals.FROM_FIELD) or ()]
    assert goals.from_his_turn(goal)
    # The subject's page is made (or found) and is the project's work page.
    page = projects.work_page(store, goal)
    assert page is not None and pages.lookup(store, SUBJECT)["id"] == page["id"]
    # The plan call is queued: the next step on it is the plan, ahead of an
    # ordinary goal (its want is his answer's).
    assert projects.route(store, goal["id"], T0 + 60) == projects.PLAN_NAME
    assert goals.step_want(goal) > goals.STEP_WANT
    [row] = handed_rows(store)
    assert row["goal"] == goal["id"] and row["turn"] == turn_id
    assert row["his_words"] == HIS_WORDS
    # Planned, its stages are ONE agenda item, told once.
    assert _plan(store, goal["id"], T0 + 120)["planned"] is True
    items = [i for i in goals.untold_finding_items(store, now=T0 + 180)
             if goals.goal_of_key(i.store_key) == goal["id"]]
    assert len(items) == 1, items
    note = residents.note_for_key(store, items[0].store_key)
    assert all(s["what"] in note for s in PLAN), note
    assert goals.told(store, items[0].store_key, now=T0 + 240, said=note) is not None
    assert not [i for i in goals.untold_finding_items(store, now=T0 + 300)
                if goals.goal_of_key(i.store_key) == goal["id"]]


async def test_2_his_words_not_in_his_turn_are_refused_and_nothing_is_minted(store):
    gateway, _run_id = await drive(
        store, his(HIS_LINE), [[hand(his_words="make that a project")], [said()]])
    [result] = tool_results(gateway)
    # RED on 914: the refusal is "no such tool", not his words' own.
    assert result.get("status") == "not_his_words", result
    assert result.get("ok") is False
    assert projects_of(store) == [] and handed_rows(store) == []


async def test_3_with_four_held_his_project_starts_and_a_fifth_own_one_faces_the_higher_bar(
        store):
    own = [_own_project(store, s, T0) for s in
           ("Tide pools", "Sea glass", "Old maps", "Lichens")]
    state = goals.load(store)
    assert len(projects.active_projects(state)) == 4
    gateway, _run_id = await drive(store, his(HIS_LINE), [[hand()], [said()]])
    [result] = tool_results(gateway)
    handed = [g for g in projects_of(store) if g["id"] not in {o["id"] for o in own}]
    # RED on 914: nothing was minted for his word.
    assert len(handed) == 1, result
    gid = handed[0]["id"]
    # His word outweighs the friction: it starts whatever the number held.
    check = projects.start_check(goals.load(store), goals.find(goals.load(store), gid), T0)
    assert check["held"] == 4 and check["go"] is True, check
    assert projects.route(store, gid, T0 + 60) == projects.PLAN_NAME
    assert _plan(store, gid, T0 + 60)["planned"] is True
    # Then it counts toward the friction like any other.
    state = goals.load(store)
    assert len(projects.active_projects(state)) == 5
    fifth = _own_project(store, "Bird song", T0 + 120)
    fifth.pop(projects.STAGES_FIELD)
    state = goals.load(store)
    goals.find(state, fifth["id"]).pop(projects.STAGES_FIELD)
    goals.save(store, state, now=T0 + 120)
    check = projects.start_check(goals.load(store),
                                 goals.find(goals.load(store), fifth["id"]), T0 + 120)
    assert check["held"] == 5 and check["bar"] == round(projects.start_bar(5), 3)
    assert check["go"] is False
    assert projects.route(store, fifth["id"], T0 + 120) == ""


@pytest.mark.parametrize("kind", ["remark", "presence", "overheard", "afterthought"])
async def test_4_an_unprompted_run_is_refused(store, kind):
    if kind == "remark":
        turn = social_submit.remark_turn()
    elif kind == "presence":
        turn = Turn(text="Someone arrived.", trigger="presence", via=None)
    elif kind == "overheard":
        turn = Turn(text=HIS_LINE, trigger="overheard", via="overheard", speaker="id:Ryan")
    else:
        turn = Turn(text=HIS_LINE, trigger="afterthought", via="afterthought")
    gateway, _run_id = await drive(store, turn, [[hand()], [said()]])
    offered = {t["function"]["name"] for t in gateway.requests[0].tools or ()}
    # RED on 914: there is no such tool in the list at all. The list is the
    # prompt's head for every run (decision 70), so the wall is execution.
    assert TOOL in offered, sorted(offered)
    [result] = tool_results(gateway)
    assert result.get("ok") is not True, result
    # A read-only run is refused by the registry's wall; any other run that
    # is not a reply to his voice or web turn by the tool's own refusal.
    assert turn.read_only or result.get("status") == "not_his_turn", result
    assert projects_of(store) == [] and handed_rows(store) == []


async def test_5_think_about_x_for_me_with_think_over_called_mints_no_project(store):
    line = "Think about what a good name for the garden would be, for me."
    gateway, _run_id = await drive(
        store, his(line),
        [[call("think_over", {"what": "what a good name for the garden would be"})],
         [said("I'll think it over. [EMOTION:curious]")]])
    offered = {t["function"]["name"]: t["function"]["description"]
               for t in gateway.requests[0].tools or ()}
    # RED on 914: the model was never offered the choice.
    assert TOOL in offered, sorted(offered)
    assert "think_over" in offered[TOOL] and "stages" in offered[TOOL], offered[TOOL]
    [result] = tool_results(gateway)
    assert result.get("ok") is True, result
    assert len(asked.items(store)) == 1
    assert projects_of(store) == [] and handed_rows(store) == []
