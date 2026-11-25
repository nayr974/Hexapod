"""BRIEF 611: a search that comes back empty.

`personality.md` section 6 (the agenda: research and findings). STEP 1 on
gx10-1's store since 11-17: 129 of 300 `web_search` calls came back empty,
every one before 608's routes were live (ddgs's auto backend, which records no
route). Their shapes did not tell them apart from the searches that answered
(the empty share is 0.39 to 0.49 in every length band, quoted or not, dated or
not). Re-run sequentially from gx10-2 through 608's routes (`bench/611/`):
10 of 129 return results now, all on yahoo; google 403, duckduckgo 202 and
brave 429 refuse at once, mojeek and startpage answer EMPTY even for one plain
word, wikipedia answers only a page name, and yahoo answered 10 of 24 and was
empty on a four-word query it answered two minutes later. THE ROUTES, NOT THE
QUERIES: the tool's description is unchanged (decision 70's one cached list).

THE WIRING UNDER TEST:

* 608 ALREADY asks the next route when a route answers empty
  (`web.build`'s `walk`); kept here as a regression test.
* An empty search is a plain result naming the query, saying it found
  nothing and to search again with fewer, plainer words
  (`web.empty_search`), and carrying `web.FOUND_NOTHING`.
* `inner_life.unread_of` names a run's empty searches when NO web read of the
  run brought anything back, so a reading step whose every search came back
  empty is `reflective.SOURCE_LOST` (608's path): no attempt stamped, no
  finding, the query named on the goal. A run with one good read is an
  attempt made with a source, stamped as before.
* ADDED on 610's finding: the research frame's tool-call figure
  (`inner_life.MAX_TOOL_CALLS_RESEARCH`) is READ from the engine's loop bound
  (`turn.engine.MAX_TOOL_ITERATIONS`, 8), not stated beside it as 10.

DOUBLES ONLY: a route double, a real `Store` under tmp_path. No network.
"""

from __future__ import annotations

import asyncio
import dataclasses
from types import SimpleNamespace
from typing import Any

import pytest
from brain.mind_loop import inner_life, reflective
from brain.social import rows
from brain.store import Store
from brain.tools import ToolContext, web
from brain.tools.config import ToolsConfig
from mind.common import epoch

from mind import goals, residents

QUERY = "Eilik robot charging indicator light color"
HITS = [{"title": "Eilik manual", "body": "Green means charged.", "href": "https://e/1"}]
TITLE = "Find out what the green light on the shelf means"
LOOKUP = ("I will look up what the little robot's green light means so I can tell him "
          "when he next sits at the desk.")


def tools(**kw) -> dict:
    cfg = ToolsConfig.from_env({})
    return {t.name: t for t in web.build(dataclasses.replace(cfg), **kw)}


def search(arguments: dict, searcher) -> dict:
    return asyncio.run(tools(search=searcher)["web_search"].executor(arguments,
                                                                     ToolContext()))


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-611.db") as handle:
        yield handle


def seeded_wall(store) -> float:
    """The test's instant, from a row it seeds (no date literal)."""
    store.append("ledger", {"source": rows.SOURCE, "json": {"event": "bench.611.seed"}},
                 writer="test.611")
    got = store.query("ledger", order="id desc", limit=1)
    at = epoch(got[0].get("ts"))
    assert at is not None
    return float(at)


class Routes:
    """A route double: the routes in `empty` answer an empty page."""

    def __init__(self, empty: tuple[str, ...]) -> None:
        self.empty = empty
        self.asked: list[Any] = []

    def __call__(self, query, *, max_results, timeout_s, route=None, page=1):
        self.asked.append(route)
        return [] if route in self.empty else list(HITS)


#: BRIEF 620: production walks yahoo alone; an empty answer's fall-through to
#: the next route is held on a two-route table of its own.
TWO = ("yahoo", "second")


# ------------------------------- (1) an empty first route yields the second's


def test_an_empty_first_route_yields_the_second_routes_results():
    """ALREADY TRUE UNDER 608 (`walk` asks the next route on an empty answer);
    a regression test. RED with the empty answer made the walk's last word."""
    routes = Routes(empty=(TWO[0],))
    got = asyncio.run(tools(search=routes, routes=web.SearchRoutes(TWO))[
        "web_search"].executor({"query": QUERY}, ToolContext()))
    assert got["ok"] is True and got["count"] == 1, got
    assert "Green means charged." in got["text"]
    assert routes.asked == [TWO[0], TWO[1]]
    assert got["route"] == TWO[1]


# ------------------------- (2) the empty result names the query, says shorten


def test_an_empty_search_names_its_query_and_says_to_use_fewer_words():
    """RED on pre-611 code: `{"ok": True, "count": 0, "text": "no results
    found"}`, which names nothing, so the next try was the same query."""
    routes = Routes(empty=web.SEARCH_ROUTES)
    got = search({"query": f"  {QUERY} "}, routes)
    assert routes.asked == list(web.SEARCH_ROUTES)
    assert got["ok"] is True and got["count"] == 0
    assert got["query"] == QUERY
    assert repr(QUERY) in got["text"] and "found nothing" in got["text"]
    assert "fewer" in got["text"] and "words" in got["text"]
    assert QUERY in got[web.FOUND_NOTHING]


# ------------------- (3) a step whose every search was empty stamps no source


def _seed_run(store, run: str, results: list[tuple[str, dict]]) -> None:
    for name, result in results:
        store.append("tool_calls", {"run_id": run, "name": name, "arguments": {},
                                    "result": result, "ms": 1, "error": None},
                     writer="test.611")


def _empty_result(query: str) -> dict:
    """The result the real tool writes for an empty search, from the tool."""
    return search({"query": query}, Routes(empty=web.SEARCH_ROUTES))


class Reading:
    """THE READING PASS DOUBLE (`InnerLife.mull(topic=)`): found nothing; its
    result's `unread` is what `inner_life.unread_of` reads off its run."""

    def __init__(self, store, run: str) -> None:
        self.store = store
        self.run = run

    async def mull(self, why: str = "", *, topic: str = "", now=None, **_k) -> dict:
        return {"run_id": self.run, "found": [], "gist": "",
                "unread": inner_life.unread_of(self.store, self.run)}


def _lookup_goal(store, at: float) -> dict:
    state = goals.load(store)
    goal = goals.mint(state, title=TITLE, now=at, next_step=LOOKUP)
    assert goal is not None
    state["focus_id"] = goal["id"]
    goals.save(store, state, now=at)
    return goal


def _step(store, wall: float, goal: dict, run: str) -> dict:
    loop = SimpleNamespace(store=store, now=lambda: wall, gateway=None,
                           held=lambda: False, holder=lambda: "",
                           inner_life=Reading(store, run))
    jobs = reflective.ReflectiveJobs(loop, reflective.ReflectiveConfig(relief=True))
    return asyncio.run(jobs.run_goal_daily_step(goal["id"], by="mull"))


def test_a_step_whose_every_search_came_back_empty_stamps_no_attempt(store):
    """RED on pre-611 code: an empty search was not a lost source, so the step
    was stamped an attempt (`UNREACHABLE`, behind `RETRY_S`) as if it had
    been made with something to read."""
    wall = seeded_wall(store)
    goal = _lookup_goal(store, wall)
    other = "Eilik robot green light"
    _seed_run(store, "r-611", [("web_search", _empty_result(QUERY)),
                               ("web_search", _empty_result(other))])

    out = _step(store, wall, goal, "r-611")

    assert out["outcome"] == reflective.SOURCE_LOST, out
    assert residents.last_attempt(residents.load_reflective(store), goals.STEP_NAME) is None
    live = goals.find(goals.load(store), goal["id"])
    assert live["next_step"] == LOOKUP
    assert not live.get(goals.FINDINGS_FIELD)
    why = live[goals.LOOKUP_FAILED_FIELD]["why"]
    assert QUERY in why and other in why, why


def test_a_step_with_one_search_that_answered_is_still_an_attempt(store):
    """The guard is EVERY search empty: one read that brought something back
    is an attempt made with a source, stamped as before."""
    wall = seeded_wall(store)
    goal = _lookup_goal(store, wall)
    answered = search({"query": "Eilik"}, Routes(empty=()))
    _seed_run(store, "r-611b", [("web_search", _empty_result(QUERY)),
                                ("web_search", answered)])

    assert inner_life.unread_of(store, "r-611b") == []
    out = _step(store, wall, goal, "r-611b")

    assert out["outcome"] == reflective.UNREACHABLE, out
    assert residents.last_attempt(residents.load_reflective(store), goals.STEP_NAME) == wall


# ------------ (4) the research frame states the bound the engine enforces


def test_the_research_frame_states_the_engines_own_tool_loop_bound():
    """ADDED 2026-11-24 on 610's finding: the frame promised 10 tool calls
    while `RunEngine`'s loop stops at `MAX_TOOL_ITERATIONS` (8), and 141 of
    314 research passes hit the 8. RED on pre-611 code: "At most 10"."""
    import ast
    import inspect

    from brain.mind_loop import loop as mind_loop
    from brain.turn import engine

    #: BRIEF 621: a pass's own bound now (16), not the voice turn's 8.
    bound = engine.MAX_PASS_TOOL_ITERATIONS
    assert inner_life.MAX_TOOL_CALLS_RESEARCH == bound
    assert f"At most {bound} tool calls" in inner_life.frame(
        inner_life.MAX_TOOL_CALLS_RESEARCH, research=True)
    #: The unset knob resolves to the same figure.
    assert mind_loop._research_calls(lambda _name: None) == bound
    #: READ, not restated: a literal (even an equal one) is a second spelling.
    tree = ast.parse(inspect.getsource(inner_life))
    held = [n.value for n in ast.walk(tree) if isinstance(n, ast.Assign)
            and any(getattr(t, "id", "") == "MAX_TOOL_CALLS_RESEARCH" for t in n.targets)]
    assert held and not any(isinstance(v, ast.Constant) for v in held), held
