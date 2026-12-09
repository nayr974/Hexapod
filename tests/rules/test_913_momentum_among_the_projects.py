"""BRIEF 913 (projects P2; personality.md 6.1; design
`docs/research/projects-design-2026-12-09.md` section 3 and section 9 row 2;
decision 386): momentum among the projects it carries.

Before: the goal just stepped was passed over at the next mull (483), and
every goal shared one step want, so a project whose step had just moved its
work waited out its own step's pressure (2.0 halving every 12 h) like any
goal. Now a project's step leaves its verdict on the goal: a judgement that
the work it wrote moved the stage (`moved`) or ticked it (`done`) raises the
project's own want (`goals.drive`, +1.5), a step that wrote or found nothing
or was judged no further on lowers it (-0.5), and the pass-over is not
applied to a project whose last step moved its work. The shared step
pressure (219) is cleared by the base want alone, so the day's count is
unchanged; an ask of his raised in the same mull goes first.

Each test reads only names that exist before 913 (the verdict travels in the
judge's JSON as `moved`), so on the pre-913 code each fails on its own
assertion, not at import. No engine is reached: the Tier B answers are a
scripted transport that answers by the pass asked, and the Tier A drive is
859c's double.

First, the two behaviour tests 911 lacked (each seen red by reverting its
line): the plan call refusing a hands-on stage, and the friction bar.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import pytest
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from brain.turn import ManualClock, RunEngine
from mind.common import cas_update

from mind import asked, goals, projects
from tests.rules import pages_harness as H
from tests.rules import relief_bench
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_859c_an_ask_spends_what_caused_it_and_waits_out_a_dead_engine import (
    THINKS,
    Drive,
)
from tests.rules.test_911_projects_a_staged_plan_and_a_work import (
    FOUR,
    SUBJECT,
    _page,
    _project_goal,
)

OTHER = "Sea glass"
DAY_S = 86400.0
#: The next mull after the shared step pressure (219) has cleared.
NEXT = goals.SET_STEP_HL_S + 120.0
JUDGE_HEAD = "You judge one stage"
STEP_HEAD = "working on a project"
ORDINARY = {"thought": "ok", "text": "Wrote three of them down.",
            "step": "Write a short list of what I remember about them"}
PLAIN_STEP = "Write a short list of the shore birds I remember seeing"


def stages(tag: str, n: int = 7) -> list[dict[str, str]]:
    """`n` real stages whose `what` names the project, so the judge's prompt
    says which project it judges."""
    return [{"what": f"Write part {i + 1} of the {tag} notes in my own words",
             "done_when": f"part {i + 1} of the {tag} notes is written out"}
            for i in range(n)]


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "projects-913.db") as handle:
        yield handle


class Answers:
    """The Tier B transport, answering by the pass asked: a project's act,
    a judgement (its verdict by the project's tag in the stage), or an
    ordinary goal's step. `sent` is each request's (kind, tag)."""

    def __init__(self, verdicts: dict[str, dict[str, Any]]) -> None:
        self.verdicts = verdicts
        self.sent: list[tuple[str, str]] = []

    def _tag(self, user: str) -> str:
        return next((t for t in self.verdicts if f"the {t} notes" in user), "")

    async def handle(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        system = next((m["content"] for m in body["messages"] if m["role"] == "system"), "")
        user = next((m["content"] for m in body["messages"] if m["role"] == "user"), "")
        if JUDGE_HEAD in system:
            tag = self._tag(user)
            payload: dict[str, Any] = self.verdicts[tag]
            self.sent.append(("judge", tag))
        elif STEP_HEAD in system:
            tag = self._tag(user)
            payload = {"thought": "on", "added": f"More of the {tag} notes, written.",
                       "sources": [], "revises": False}
            self.sent.append(("act", tag))
        else:
            payload = dict(ORDINARY)
            self.sent.append(("ordinary", ""))
        return httpx.Response(200, json={
            "id": "chatcmpl-913", "object": "chat.completion", "model": "fixture-b",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": json.dumps(payload)}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})


MOVED = {"verdict": "not yet", "moved": True, "why": "a part is written, more to come"}
TICKED = {"verdict": "done", "moved": True, "why": "the part is written out"}
NO_FURTHER = {"verdict": "not yet", "moved": False, "why": "it added nothing the stage needs"}


def _loop(store: Any, clock: dict, answers: Answers):
    """The mind loop for one store: the reflective faculties on the scripted
    Tier B transport, the mull's own pass on 859c's Tier A double."""
    engine = RunEngine(store=store, gateway=Drive(*[THINKS] * 4),
                       broadcast=lambda s, f: None, clock=ManualClock(1000.0),
                       merge_window_s=0.0)
    loop = MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: clock["t"])
    jobs = relief_bench.wire(loop, httpx.MockTransport(answers.handle))
    return il.InnerLife(loop), jobs


def _ordinary(store: Any, at: float, title: str = "Learn the shore birds") -> dict:
    state = goals.load(store)
    made = goals.mint(state, title=title, now=at, kind="practice", origin="self",
                      motivation="I keep seeing them", next_step=PLAIN_STEP)
    assert made is not None
    goals.save(store, state, now=at)
    return made


def _wants(store: Any, now: float, *kinds: str) -> list[str]:
    """The held wants a tick would raise the mull with, of these kinds."""
    return [k for k, v in il.held_wants(store, now) if v > 0.0
            and k.split(":", 1)[0] in kinds]


def _mull(faculty: Any, clock: dict, now: float, wants: list[str]) -> dict[str, Any]:
    clock["t"] = now
    return asyncio.run(faculty.mull("act", now=now, wants=wants))


def _stepped(got: dict[str, Any]) -> str:
    return str((got.get("goal_step") or {}).get("goal") or "")


def _world(store: Any) -> tuple[float, dict, dict]:
    """A project of its own on its page and an ordinary goal of the same want,
    both minted two days ago and never stepped."""
    wall = H.wall(store)
    _page(store, SUBJECT, wall - 2 * DAY_S)
    project = _project_goal(store, SUBJECT, wall - 2 * DAY_S, stages=stages("tide"))
    other = _ordinary(store, wall - 2 * DAY_S)
    assert goals.step_want(project) == goals.step_want(other), "equal want"
    return wall, project, other


# ------------------------------------------- 911's behaviour tests it lacked


def test_911_THE_PLAN_CALL_REFUSES_A_HANDS_ON_STAGE(store):
    """The start's ONE Tier A plan call, answered with three real stages and
    one that needs hands: the plan written holds the three. RED with
    `stage_refusal`'s `needs_hands` line reverted (four stages, the shelf in)."""
    at = H.wall(store)
    _page(store, SUBJECT, at)
    goal = _project_goal(store, SUBJECT, at)
    hands = {"what": "Pick up the tide book on the shelf and copy its chart",
             "done_when": "the tide chart is copied out by hand"}
    transport, _sent = relief_bench.engine({"thought": "Yes.", "stages": [*FOUR[:3], hands]})
    clock = {"t": at}
    loop = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: clock["t"])
    jobs = relief_bench.wire(loop, transport)
    out = asyncio.run(jobs.run_goal_daily_step(goal["id"], by="test"))
    assert out.get("planned") is True, out
    written = goals.find(goals.load(store), goal["id"])[projects.STAGES_FIELD]
    assert [s["what"] for s in written] == [s["what"] for s in FOUR[:3]], \
        "the hands-on stage is not in the plan"


def test_911_THE_FRICTION_BAR_HOLDS_A_THIRD_AT_THE_ORDINARY_WANT(store):
    """Two projects held: a fresh start's want (12.0) is under the bar
    11.0 x (1 + (2/2)^3) = 22.0, so it is held and the row says so; with
    none held the same want starts. RED with `friction`'s line reverted to
    a flat 1.0 (the bar stays 11.0 and the third starts)."""
    at = H.wall(store)
    _page(store, SUBJECT, at)
    for i in range(2):
        _project_goal(store, f"{SUBJECT} {i}", at, title=f"Held project {i}", stages=FOUR)
    fresh = _project_goal(store, SUBJECT, at, title="A fresh one")
    assert projects.route(store, fresh["id"], at) == "", "held by the friction"
    row = [r["json"] for r in store.query("ledger", where={"source": goals.LEDGER_SOURCE},
                                          order="id")
           if (r.get("json") or {}).get("event") == projects.EVENT_START_HELD][-1]
    assert (row["held"], row["want"], row["bar"]) == (2, 12.0, 22.0), row


# ------------------------------------------------------------- 913 momentum


def test_A_PROJECT_WHOSE_STEP_MOVED_ITS_WORK_IS_TAKEN_AT_THE_NEXT_MULL_ahead_of_an_equal_goal(
        store):
    """The mull steps the project; its judgement says the work moved the
    stage. At the next mull (the shared pressure cleared) the project, not the
    ordinary goal of equal want, is the held step and the mull takes it,
    though the last mull that ran stepped it. RED pre-913: the project's own
    step pressure (1.9 against a want of 1.0) held it and the ordinary goal
    was the step."""
    wall, project, other = _world(store)
    answers = Answers({"tide": MOVED})
    clock = {"t": wall}
    faculty, _jobs = _loop(store, clock, answers)
    first = _mull(faculty, clock, wall, [f"goal_step:{project['id']}"])
    assert _stepped(first) == project["id"] and first["goal_step"]["judged"]["verdict"] \
        == "not yet", first
    wants = _wants(store, wall + NEXT, "goal_step")
    assert wants == [f"goal_step:{project['id']}"], wants
    second = _mull(faculty, clock, wall + NEXT, wants)
    assert _stepped(second) == project["id"], second
    assert answers.sent == [("act", "tide"), ("judge", "tide")] * 2
    assert goals.find(goals.load(store), other["id"]).get(goals.STEP_AT_FIELD) is None


def test_AFTER_A_DRY_STEP_IT_IS_NOT_taken_ahead_of_an_ordinary_goal(store):
    """The project's step is judged no further on. Thirteen hours on, when
    its own step's pressure (0.95) would no longer hold a goal of the
    ordinary want, the ordinary goal is the step and the project still
    rests. RED pre-913: equal wants, and the project, the most recently
    progressed (the focus), went first."""
    wall, project, other = _world(store)
    answers = Answers({"tide": NO_FURTHER})
    clock = {"t": wall}
    faculty, _jobs = _loop(store, clock, answers)
    first = _mull(faculty, clock, wall, [f"goal_step:{project['id']}"])
    assert _stepped(first) == project["id"], first
    later = wall + 13 * 3600.0
    wants = _wants(store, later, "goal_step")
    assert wants == [f"goal_step:{other['id']}"], wants
    second = _mull(faculty, clock, later, wants)
    assert _stepped(second) == other["id"], second


def test_TWO_PROJECTS_the_productive_one_takes_consecutive_steps_and_the_dry_one_rests(store):
    """A dry project and a productive one. The dry one's step is judged no
    further on; then the productive one is stepped, ticks a stage, and is
    taken again at each next mull while its work moves; the dry one is not
    stepped again. RED pre-913: after its first step the productive one was
    held by its own pressure (and passed over), so the third mull had no
    step to take."""
    wall = H.wall(store)
    born = wall - 2 * DAY_S
    _page(store, SUBJECT, born)
    _page(store, OTHER, born)
    productive = _project_goal(store, SUBJECT, born, title="Tide pool notes",
                               stages=stages("tide"))
    dry = _project_goal(store, OTHER, born, title="Sea glass notes", stages=stages("glass"))
    answers = Answers({"tide": TICKED, "glass": NO_FURTHER})
    clock = {"t": wall}
    faculty, _jobs = _loop(store, clock, answers)
    order = [_stepped(_mull(faculty, clock, wall, [f"goal_step:{dry['id']}"]))]
    for k in (1, 2, 3):
        now = wall + k * NEXT
        wants = _wants(store, now, "goal_step")
        assert wants == [f"goal_step:{productive['id']}"], (k, wants)
        order.append(_stepped(_mull(faculty, clock, now, wants)))
    assert order == [dry["id"], productive["id"], productive["id"], productive["id"]]
    got = goals.find(goals.load(store), productive["id"])
    assert projects.progress(got) == 3, "each step ticked its stage"
    assert answers.sent.count(("act", "glass")) == 1, "the dry one rests"


def _ask_with_words(store: Any, now: float) -> dict[str, Any]:
    """An open ask of his, last passed on ten minutes ago, with his words
    placed on it since (890)."""
    _, item = asked.ask(store, what="think about a name for yourself", turn=55029,
                        now=now - 7200.0, by=asked.BY_BACKSTOP,
                        subject="a new name for itself")

    def op(rows: dict[str, Any]) -> None:
        it = asked.find(rows, item["id"])
        it["last_pass_at"] = now - 600.0
        it["passes"] = 1

    cas_update(store, asked.STATE, [op], writer=asked.WRITER, shape=asked._shape)
    item = asked.by_key(store, asked.key_of(item))
    outcome, _held = asked.place_talk(store, asked.key_of(item), turn=56314,
                                      said="We could just call you Owlbot.",
                                      at=now - 60.0, now=now - 60.0)
    assert outcome == "placed"
    return item


def test_AN_ASK_OF_HIS_WITH_WORDS_PLACED_STILL_GOES_FIRST(store):
    """A project whose step moved its work, an ordinary goal, and an ask of
    his with his words placed, all held at the next mull: the mull works the
    ask and steps no goal. The mull after it takes the project, its
    momentum kept. RED pre-913: a due goal's step took the mull the ask
    raised too."""
    wall, project, _other = _world(store)
    answers = Answers({"tide": MOVED})
    clock = {"t": wall}
    faculty, _jobs = _loop(store, clock, answers)
    assert _stepped(_mull(faculty, clock, wall, [f"goal_step:{project['id']}"])) \
        == project["id"]
    later = wall + NEXT
    item = _ask_with_words(store, later)
    wants = _wants(store, later, "goal_step", "asked")
    assert f"asked:{item['id']}" in wants and any(w.startswith("goal_step:") for w in wants)
    got = _mull(faculty, clock, later, wants)
    assert not got.get("goal_step"), got
    assert asked.by_key(store, asked.key_of(item))["passes"] == 2, "the ask was worked"
    after = later + il.HELD_RECOVER_S + 60.0
    wants = _wants(store, after, "goal_step")
    assert wants == [f"goal_step:{project['id']}"], wants
    assert _stepped(_mull(faculty, clock, after, wants)) == project["id"]


# ----------------------------------------------------- the day's count (219)


def _replay_day(path: Any, *, with_projects: bool) -> tuple[list[str], dict[str, str]]:
    """A day replayed through the step's own choice (`goals.daily_step_goal`:
    each goal's gates and the ONE shared pressure) and the real step
    (`run_goal_daily_step`: the project's act and judgement, or the ordinary
    step), a tick every ten minutes. Two projects (one whose every step moves
    its work, one judged no further on each time) and ten ordinary goals; or,
    `with_projects` false, the same twelve as ordinary goals. Returns the
    goals stepped in order and each project's name by id."""
    with Store.open(path) as store:
        wall = H.wall(store)
        born = wall - 2 * DAY_S
        names: dict[str, str] = {}
        for tag, subject in (("tide", SUBJECT), ("glass", OTHER)):
            _page(store, subject, born)
            if with_projects:
                made = _project_goal(store, subject, born, title=f"{tag} notes",
                                     stages=stages(tag))
            else:
                made = _ordinary(store, born, title=f"{tag} notes")
            names[made["id"]] = tag
        for i in range(10):
            _ordinary(store, born, title=f"Ordinary goal number {i}")
        answers = Answers({"tide": MOVED, "glass": NO_FURTHER})
        clock = {"t": wall}
        _faculty, jobs = _loop(store, clock, answers)
        order: list[str] = []
        for k in range(144):
            now = wall + k * 600.0
            clock["t"] = now
            due = goals.daily_step_goal(goals.load(store), now)
            if due is None:
                continue
            before = goals.find(goals.load(store), due["id"]).get(goals.STEP_AT_FIELD)
            asyncio.run(jobs.run_goal_daily_step(str(due["id"]), by="replay"))
            if goals.find(goals.load(store), due["id"]).get(goals.STEP_AT_FIELD) != before:
                order.append(str(due["id"]))
        return order, names


def test_THE_DAYS_STEP_COUNT_IS_UNCHANGED_OVER_A_REPLAYED_DAY(tmp_path):
    """The same day with two projects among the goals and with none: the same
    number of steps (the shared pressure, 219), and with the projects the
    productive one took steps in a row while the dry one rested. RED pre-913
    on the second: a step's own pressure held every goal about 12 h, so no
    goal took two in a row."""
    plain, _ = _replay_day(tmp_path / "plain.db", with_projects=False)
    moved, names = _replay_day(tmp_path / "moved.db", with_projects=True)
    assert len(plain) >= 20, plain
    assert len(moved) == len(plain), (len(moved), len(plain))
    tide = next(i for i, t in names.items() if t == "tide")
    glass = next(i for i, t in names.items() if t == "glass")
    in_a_row = max((n for n in range(1, len(moved) + 1)
                    if any(moved[j:j + n] == [tide] * n for j in range(len(moved)))),
                   default=0)
    assert in_a_row >= 3, f"the productive project's longest run was {in_a_row}"
    assert moved.count(glass) <= 1, "the dry one rests"
