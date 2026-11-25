"""BRIEF 621: it does more on its own.

`personality.md` section 4 (the inner life) and section 6 (the agenda: goals,
research and findings); decisions 219 ("Yes, I think it should do more on its
own."), 230 ("It becomes 16."), 216 (a voice turn cancels anything that will
delay it) and 220 (nothing lands switched off). Each arm was seen RED on the
tree before 621 (origin/main 99e0ce2e):

1. A private pass (`Turn.pass_kind`) has its OWN tool-loop bound, 16
   (`engine.MAX_PASS_TOOL_ITERATIONS`); a voice turn keeps 8. RED: both
   stopped at the engine's one `max_tool_iterations`.
2. The research frame states 16, read from that constant on the running
   engine; `BRAIN_TOOL_MAX_ITERATIONS` moves the voice bound only. RED: the
   frame stated 8.
3. Over a simulated day (a fake clock, one mull tick a minute) with more goals
   wanting a step than the day holds, the shared step pressure lets about 24
   through (`goals.SET_STEP_HL_S`, one hour), and none starts while a reply is
   coming. RED: about 10 (2.4 h).
4. A step is offered its goal's findings so far, and its pass does not
   re-issue a search already made for that goal that came back empty
   (`web.searched_empty`). RED: the route was asked again.
5. A goal whose step found nothing rests by its own pressure and another goal
   takes the turn. RED: the same goal was due again at once.

EVERY INSTANT IS DERIVED FROM A SEEDED ROW (no date literal). Every store is a
real `Store` under tmp_path. No network: a route double answers every search.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import os
from types import SimpleNamespace
from typing import Any

import pytest
from brain.mind_loop import inner_life, reflective
from brain.scheduler.hold import SpeechHold
from brain.store import Store
from brain.tools import ToolRegistry, web
from brain.tools.config import ToolsConfig
from brain.turn import ManualClock, RunEngine, Turn
from brain.turn import engine as engine_mod
from mind.common import epoch

from mind import goals, residents
from tests.rules.test_tool_loop import ScriptedGateway, call, echo_registry, text, tool_loop_rows

TICK_S = 60.0
DAY_S = 86_400.0
SPIN = 60
RUN = "r-his-reply"
TOPICS = ("the chickadees at the feeder", "how sourdough starter rises", "the tide tables",
          "why the kettle clicks off", "the constellations over the yard",
          "how the heat pump defrosts", "the history of the old mill",
          "which ferns like shade", "how a pendulum clock is regulated",
          "the migration of monarch butterflies", "how bees make wax",
          "what makes a rainbow double", "the rules of cribbage", "how moss spreads")
QUERY = "Eilik robot charging indicator light color"
TITLE = "Find out what the green light on the shelf means"
LOOKUP = ("I will look up what the little robot's green light means so I can tell him "
          "when he next sits at the desk.")
OTHER_TITLE = "Learn the birds that come to his feeder"
OTHER_STEP = "Read about the five most common feeder birds in his region"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-621.db") as handle:
        yield handle


def seeded_wall(store) -> float:
    """The instant this file works from: the stamp of a row it seeded."""
    store.append("ledger", {"source": "mood", "json": {"event": "bench.621.seed"}},
                 writer="test.621")
    at = epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"])
    assert at is not None
    return float(at)


# =============================== (1) a pass's own bound, the voice turn's kept


@pytest.mark.asyncio
async def test_a_pass_may_take_a_ninth_tool_call_and_a_voice_turn_may_not(store):
    """The model asks for a tool on every request. A voice turn stops at 8
    (unchanged); a private pass goes on to 16 and is then told no lookup is
    possible (`PASS_NO_LOOKUP`, 610), so it concludes from what it has. RED
    before 621: the pass also stopped at 8."""
    voice_seen: list[dict] = []
    gateway = ScriptedGateway([[*text("."), call("look", "{}")]])
    voice = RunEngine(store=store, gateway=gateway, broadcast=lambda s, f: None,
                      clock=ManualClock(1_000.0), tools=echo_registry(voice_seen))
    await voice.submit(Turn(text="do the thing"))
    await voice.settle()
    assert len(voice_seen) == engine_mod.MAX_TOOL_ITERATIONS == 8

    pass_seen: list[dict] = []
    gateway = ScriptedGateway([[*text("."), call("look", "{}")]])
    private = RunEngine(store=store, gateway=gateway, broadcast=lambda s, f: None,
                        clock=ManualClock(2_000.0),
                        tools=echo_registry(pass_seen, read_only=True))
    await private.submit(Turn(text="[private] think", session_id="reachy-iv",
                              read_only=True, pass_kind=inner_life.TRIGGER_QUIET))
    await private.settle()
    assert len(pass_seen) > 8, "a pass could not take a ninth tool call"
    assert len(pass_seen) == engine_mod.MAX_PASS_TOOL_ITERATIONS == 16
    told = [m for r in gateway.requests[-2:] for m in (r.messages or ())
            if isinstance(m, dict) and m.get("content") == engine_mod.PASS_NO_LOOKUP]
    assert told, "the pass at its bound was not told to conclude"
    rows = tool_loop_rows(store)
    assert [r["max_iterations"] for r in rows] == [8, 16]
    assert all(r["cap_hit"] for r in rows)


def test_the_env_override_moves_the_voice_bound_and_not_the_pass_bound(monkeypatch):
    """617's `BRAIN_TOOL_MAX_ITERATIONS` stays the voice turn's knob; the pass
    bound is its own constant with no variable."""
    from brain.app import Config

    monkeypatch.setenv(engine_mod.TOOL_ITERATIONS_ENV, "5")
    cfg = Config.from_env(dict(os.environ))
    built = RunEngine(store=None, gateway=None, broadcast=lambda s, f: None,
                      clock=ManualClock(1.0), max_tool_iterations=cfg.tool_max_iterations)
    assert built.max_tool_iterations == 5
    assert built.max_pass_tool_iterations == 16
    voice = SimpleNamespace(turn=Turn(text="hi"))
    private = SimpleNamespace(turn=Turn(text="x", pass_kind=inner_life.TRIGGER_QUIET))
    assert built.iteration_bound(voice) == 5
    assert built.iteration_bound(private) == 16


# ============================================== (2) the frame states 16


def test_the_research_frame_states_16(tmp_path, monkeypatch):
    """The figure the model is told is the pass bound, read from the running
    engine (613's rule), and an override of the voice bound does not move it.
    RED before 621: "At most 8 tool calls"."""
    from brain.mind_loop.loop import MindConfig, MindLoop

    monkeypatch.setenv(engine_mod.TOOL_ITERATIONS_ENV, "5")
    with Store.open(tmp_path / "frame-621.db") as handle:
        built = RunEngine(store=handle, gateway=None, broadcast=lambda s, f: None,
                          clock=ManualClock(1.0), max_tool_iterations=5)
        for eng in (None, built):
            loop = MindLoop(store=handle, gateway=None, engine=eng,
                            config=MindConfig.from_env(dict(os.environ)),
                            clock=lambda: 1_788_000_000.0)
            frame = inner_life.InnerLife(loop)._frame_for(inner_life.quiet_trigger(0.5),
                                                          research=True)
            assert "At most 16 tool calls" in frame, frame
    assert inner_life.MAX_TOOL_CALLS_RESEARCH == engine_mod.MAX_PASS_TOOL_ITERATIONS


# ======================================= (3) about 24 steps a simulated day


class Tier:
    """Tier B, answering every step at once, counting what it was asked."""

    def __init__(self, hold: SpeechHold) -> None:
        self.ambient_hold = hold
        self.asked = 0

    async def complete_json(self, _req: Any) -> dict:
        self.asked += 1
        return {"thought": "On it.", "text": f"Worked on it, step {self.asked}."}

    def abort_deferrable(self, *, reason: str = "") -> list[str]:
        return []


def _wanted_day(store, wall: float):
    """More goals wanting a step than a day holds: each doable, none a lookup."""
    from .test_mind_loop_reflective import FakeScheduler, build

    state = goals.load(store)
    for topic in TOPICS:
        assert goals.mint(state, title=f"Understand {topic}", now=wall,
                          next_step=f"Read about {topic}") is not None
    goals.save(store, state, now=wall)
    clock = {"t": wall}
    hold = SpeechHold()
    tier = Tier(hold)
    jobs = build(store, relief=True, gateway=tier, clock=lambda: clock["t"])
    jobs._scheduler = FakeScheduler()
    jobs.mind._hold = hold
    return jobs, tier, hold, clock


def _step_ats(store) -> list[float]:
    out = []
    for row in store.query("ledger", order="id asc"):
        body = json.loads(row["json"]) if isinstance(row["json"], str) else row["json"]
        if body.get("event") == goals.EVENT_DAILY_STEP:
            out.append(float(body["at"]))
    return out


async def _spin() -> None:
    for _ in range(SPIN):
        await asyncio.sleep(0.004)


async def _simulate(store, jobs, tier, hold, clock, wall: float, *,
                    reply: tuple[float, float] | None = None) -> None:
    """One mull tick a minute for a day: the due goal (the shared pressure's
    gate, `goals.daily_step_goal`) is stepped through the real harness
    (`run_goal_daily_step` -> `run_asked`: the reply wait, the attempt). In
    the `reply` window a reply is coming (the reply hold up): a due step is
    started and must not reach Tier B until the reply is over."""
    waiting: asyncio.Future | None = None
    t = 0.0
    while t < DAY_S:
        clock["t"] = wall + t
        inside = reply is not None and reply[0] <= t < reply[1]
        if reply is not None and t == reply[0]:
            assert hold.reply_coming(RUN)
        if reply is not None and t == reply[1]:
            assert hold.reply_over(RUN, "last audio")
            if waiting is not None:
                await asyncio.wait_for(waiting, 5.0)
                waiting = None
        due = goals.daily_step_goal(goals.load(store), clock["t"])
        if due is not None and waiting is None:
            work = jobs.run_goal_daily_step(str(due["id"]), by="mull")
            if inside:
                asked = tier.asked
                waiting = asyncio.ensure_future(work)
                await _spin()
                assert tier.asked == asked, "a step started while a reply was coming"
                assert not waiting.done()
            else:
                got = await work
                assert got.get("advanced") is True, got
        t += TICK_S
    assert waiting is None


@pytest.mark.asyncio
async def test_a_simulated_day_of_wanted_work_takes_about_24_steps(store):
    """RED before 621: ten (one step per 2.4 h half-life)."""
    wall = seeded_wall(store)
    jobs, tier, hold, clock = _wanted_day(store, wall)
    await _simulate(store, jobs, tier, hold, clock, wall)
    ats = _step_ats(store)
    assert 22 <= len(ats) <= 25, f"{len(ats)} steps in a day of wanted work"
    assert tier.asked == len(ats)
    #: Pressure, not a count: every gap is the half-life and one tick past it.
    gaps = [b - a for a, b in zip(ats, ats[1:], strict=False)]
    assert min(gaps) > goals.SET_STEP_HL_S


@pytest.mark.asyncio
async def test_no_step_starts_while_a_reply_is_coming(store):
    """A reply is coming for two hours of the simulated day: the step that
    falls due waits, reaches Tier B only at the reply's end, and nothing is
    stepped inside the window; the day still takes about its share."""
    wall = seeded_wall(store)
    jobs, tier, hold, clock = _wanted_day(store, wall)
    window = (6 * 3600.0, 8 * 3600.0)
    await _simulate(store, jobs, tier, hold, clock, wall, reply=window)
    ats = [a - wall for a in _step_ats(store)]
    assert not [a for a in ats if window[0] <= a < window[1]], ats
    assert window[1] in ats, "the step that waited did not run at the reply's end"
    assert residents.last_attempt(residents.load_reflective(store),
                                  goals.STEP_NAME) is None
    assert 20 <= len(ats) <= 25, len(ats)


# ============================ (4) a step does not re-issue its goal's empty search


class Routes:
    """A search route double: every route answers an empty page."""

    def __init__(self) -> None:
        self.asked: list[str] = []

    def __call__(self, query, *, max_results, timeout_s, route=None, page=1):
        self.asked.append(query)
        return []


class Pass:
    """THE READING PASS, end to end below the faculty: `InnerLife.turn` builds
    the pass's turn (reading the step's scope), a real `RunEngine` runs it
    with the real web tools over a route double, and the model double asks
    `web_search` for `QUERY` once, then concludes."""

    def __init__(self, store, routes: Routes, wall: float) -> None:
        from brain.mind_loop.loop import MindConfig, MindLoop

        self.store = store
        self.routes = routes
        self.topics: list[str] = []
        loop = MindLoop(store=store, gateway=None, engine=None,
                        config=MindConfig(enabled=True, inner_life=True),
                        clock=lambda: wall)
        self.faculty = inner_life.InnerLife(loop)

    async def mull(self, why: str = "", *, topic: str = "", now=None, **_k) -> dict:
        self.topics.append(topic)
        cfg = dataclasses.replace(ToolsConfig.from_env({}))
        tools = ToolRegistry(web.build(cfg, search=self.routes))
        gateway = ScriptedGateway([[call("web_search", json.dumps({"query": QUERY}))],
                                   text("Nothing came of it.")])
        eng = RunEngine(store=self.store, gateway=gateway, broadcast=lambda s, f: None,
                        clock=ManualClock(3_000.0), tools=tools)
        run_id, _ = await eng.submit(self.faculty.turn(inner_life.quiet_trigger(0.5),
                                                       research=True))
        await eng.settle()
        #: Read as the pass's own return reads it; absent before 621, so the
        #: arms fail on what they assert there, not on a missing name.
        dead = getattr(inner_life, "searched_empty_of", lambda *_a: [])
        return {"run_id": run_id, "found": [], "gist": "",
                "unread": inner_life.unread_of(self.store, run_id),
                "searched_empty": dead(self.store, run_id)}


def _lookup_goal(store, at: float) -> dict:
    state = goals.load(store)
    goal = goals.mint(state, title=TITLE, now=at, next_step=LOOKUP)
    assert goal is not None
    state["focus_id"] = goal["id"]
    goals.save(store, state, now=at)
    return goal


def _step(store, wall: float, goal: dict, read: Any) -> dict:
    loop = SimpleNamespace(store=store, now=lambda: wall, gateway=None,
                           held=lambda: False, holder=lambda: "", inner_life=read)
    jobs = reflective.ReflectiveJobs(loop, reflective.ReflectiveConfig(relief=True))
    return asyncio.run(jobs.run_goal_daily_step(goal["id"], by="mull"))


def test_a_step_does_not_reissue_its_goals_empty_search(store):
    """Step one searches `QUERY` and it comes back empty (611): SOURCE_LOST,
    the search kept on the goal. Step two is told so, and when its pass asks
    for `QUERY` again the tool answers that it was already made, with no
    route asked. RED before 621: the route was asked a second time."""
    wall = seeded_wall(store)
    goal = _lookup_goal(store, wall)
    routes = Routes()
    read = Pass(store, routes, wall)

    first = _step(store, wall, goal, read)
    assert first["outcome"] == reflective.SOURCE_LOST, first
    asked = len(routes.asked)
    assert asked >= 1 and set(routes.asked) == {QUERY}

    _step(store, wall + 60.0, goal, read)
    assert len(routes.asked) == asked, "the step re-issued its goal's empty search"
    live = goals.find(goals.load(store), goal["id"])
    assert goals.searched_empty(live) == [QUERY]
    assert repr(QUERY) in read.topics[1] and "do not make them again" in read.topics[1]
    calls = [r for r in store.query("tool_calls", order="id asc")
             if r.get("name") == "web_search"]
    assert calls[-1]["result"].get(web.REPEATED) is True, calls[-1]["result"]


def test_a_step_is_offered_its_goals_findings_so_far(store):
    """The lookup's topic carries what the goal has found already."""
    wall = seeded_wall(store)
    goal = _lookup_goal(store, wall)
    state = goals.load(store)
    live = goals.find(state, goal["id"])
    live[goals.FINDINGS_FIELD] = [{"n": 1, "at": "x", "text": "Green means it is charged",
                                   goals.SOURCES_FIELD: ["https://e/1"]}]
    goals.save(store, state, now=wall)
    offered = goals.lookup_step(store, goal["id"])
    assert offered is not None
    assert "found for it so far: Green means it is charged" in offered["topic"]


# ========================= (5) a goal whose step found nothing rests by its pressure


def test_a_goal_whose_step_found_nothing_rests_and_another_takes_the_turn(store):
    """The focus goal's lookup comes back empty (no attempt stamped, 608). The
    next due goal is the OTHER one, and the first is due again only once its
    own pressure clears. RED before 621: the same goal was due again at once."""
    wall = seeded_wall(store)
    goal = _lookup_goal(store, wall)
    state = goals.load(store)
    other = goals.mint(state, title=OTHER_TITLE, now=wall, next_step=OTHER_STEP)
    assert other is not None
    goals.save(store, state, now=wall)
    assert goals.daily_step_goal(goals.load(store), wall)["id"] == goal["id"]

    out = _step(store, wall, goal, Pass(store, Routes(), wall))
    assert out["outcome"] == reflective.SOURCE_LOST, out
    after = goals.daily_step_goal(goals.load(store), wall + TICK_S)
    assert after is not None and after["id"] == other["id"], after
    #: Its own pressure, not a count: due again once the want clears it.
    state = goals.load(store)
    for g in state["goals"]:
        if g["id"] == other["id"]:
            g["status"] = "paused"
    goals.save(store, state, now=wall)
    later = wall + goals.STEP_HL_S + TICK_S
    assert goals.daily_step_goal(goals.load(store), wall + TICK_S) is None
    assert goals.daily_step_goal(goals.load(store), later)["id"] == goal["id"]
