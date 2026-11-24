"""BRIEF 608: a search or fetch that fails does not end the looking.

`personality.md` section 6 (research and findings) and section 3 (the turn:
tools). STEP 1 on gx10-1's store since 11-17: 300 `web_search` calls, 9 failed
outright (each on ddgs's LAST engine error: grokipedia 6, google 2, mojeek 1)
and 129 came back empty (ddgs reads an engine's non-200 as an empty page);
123 `web_fetch` calls, 26 failed across 19 hosts (HTTP 403 11, 404 11, not
text 2, 503 1, DNS 1). Every failure was an inner-life pass's; 2 of the 9 goal
lookups that hit one found nothing and were stamped as an attempt.

THE WIRING UNDER TEST:

* `web_search` asks its named routes (`web.SEARCH_ROUTES`) in order; a refused
  route (`web.RouteRefused`, a non-200, any error) is stamped on
  `web.SearchRoutes` and the next route is asked; the dead route is asked
  again by its own pressure (`ROUTE_REFUSED_W` halving every
  `ROUTE_REFUSED_HL_S` against `ROUTE_WANT`), not on every call.
* A failed `web_fetch` is a plain result (`web.unread_page`): which page, why,
  and that nothing from it is known; the pass's result carries it
  (`inner_life.unread_of`), and a reading step that found nothing and lost its
  source (`goals.lost_sources`) is `reflective.SOURCE_LOST`: no attempt stamp.
* Decision 216: a web read under a deferrable scope (an inner-life or research
  pass) is tracked on it (`web.deferrable_read`) and cancelled by
  `ModelGateway.abort_deferrable` when a reply becomes certain; a reply's own
  read (`deferrable.outside()`) is the reply and is not.

DOUBLES ONLY: an `httpx.MockTransport`, a route double, a real `Store` under
tmp_path, a gateway on a mock transport. Nothing reaches the network.
"""

from __future__ import annotations

import asyncio
import dataclasses
import threading
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from brain.gateway import GatewayConfig, ModelGateway, TierConfig, deferrable
from brain.mind_loop import inner_life, reflective
from brain.scheduler.hold import SpeechHold
from brain.social import rows
from brain.store import Store
from brain.tools import ToolContext, web
from brain.tools.config import ToolsConfig
from mind.common import epoch

from mind import goals, residents

URL = "https://support.example.invalid/hc/articles/115004752888-back-lights"
LOOKUP = ("I will look up the official rules for the Vector robot online so I can explain "
          "what its back lights mean to him when he next sits at the desk.")
TITLE = "Find out what the green light on the shelf means"
HITS = [{"title": "Back lights", "body": "Green means charged.", "href": "https://b/1"}]


def config(**overrides) -> ToolsConfig:
    return dataclasses.replace(ToolsConfig.from_env({}), **overrides)


def tools(**kw) -> dict:
    return {t.name: t for t in web.build(config(), **kw)}


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-608.db") as handle:
        yield handle


def seeded_wall(store) -> float:
    """The test's instant, from a row it seeds (no date literal)."""
    store.append("ledger", {"source": rows.SOURCE, "json": {"event": "bench.608.seed"}},
                 writer="test.608")
    got = store.query("ledger", order="id desc", limit=1)
    at = epoch(got[0].get("ts"))
    assert at is not None
    return float(at)


# ------------------------------------------------ (1) a refused route falls through


class Routes:
    """A route double: google refuses with a 403, every other route answers."""

    def __init__(self, dead: tuple[str, ...] = ("google",)) -> None:
        self.dead = dead
        self.asked: list[Any] = []

    def __call__(self, query, *, max_results, timeout_s, route=None):
        self.asked.append(route)
        if route is None or route in self.dead:
            raise RuntimeError("HTTP 403 Forbidden")
        return list(HITS)


@pytest.mark.asyncio
async def test_a_403_from_the_first_route_yields_results_from_the_second():
    """RED on pre-608 code: one ddgs call, its 403 the whole answer."""
    routes = Routes()
    got = await tools(search=routes)["web_search"].executor({"query": "vector lights"},
                                                             ToolContext())
    assert got["ok"] is True, got
    assert got["count"] == 1 and "Green means charged." in got["text"]
    assert routes.asked[:2] == [web.SEARCH_ROUTES[0], web.SEARCH_ROUTES[1]]
    assert got["route"] == web.SEARCH_ROUTES[1]


@pytest.mark.asyncio
async def test_the_dead_route_is_asked_again_by_its_own_pressure_not_every_call():
    """Its refusal is stamped on the route: the next call does not ask it; once
    the refusal's pressure has fallen to the want (one half-life), it is asked
    in its turn again, and an answer clears it. No timer, no count."""
    now = [1_000_000.0]
    table = web.SearchRoutes(clock=lambda: now[0])
    routes = Routes()
    search = tools(search=routes, routes=table)["web_search"]

    await search.executor({"query": "a"}, ToolContext())
    assert "google" in table.refused
    routes.asked.clear()
    now[0] += web.ROUTE_REFUSED_HL_S * 0.5
    await search.executor({"query": "b"}, ToolContext())
    assert "google" not in routes.asked, routes.asked

    routes.dead = ()
    routes.asked.clear()
    now[0] += web.ROUTE_REFUSED_HL_S * 0.5
    got = await search.executor({"query": "c"}, ToolContext())
    assert routes.asked == ["google"] and got["route"] == "google"
    assert "google" not in table.refused


def test_a_routes_non_200_is_a_refusal_naming_its_status_not_an_empty_page(monkeypatch):
    """ddgs reads an engine's 403 as an empty page (`BaseSearchEngine.request`
    returns None), so a dead route looked like an empty index. The route call
    raises `RouteRefused("HTTP 403")` instead. RED on pre-608 code."""
    from ddgs.engines import ENGINES

    class Engine:
        def __init__(self, proxy=None, timeout=None, **_k):
            self.http_client = SimpleNamespace(
                request=lambda *a, **k: SimpleNamespace(status_code=403, text=""))

        def request(self, *a, **k):  # ddgs's own: None on a non-200
            return None

        def search(self, query, **_k):
            return self.request("GET", "https://route.invalid/", params={"q": query})

    monkeypatch.setitem(ENGINES["text"], "google", Engine)
    with pytest.raises(web.RouteRefused, match="HTTP 403"):
        web._route_search("x", max_results=5, timeout_s=1.0, route="google")


# ------------------------------------- (2) a failed fetch is a plain result


@pytest.mark.asyncio
@pytest.mark.parametrize(("handler", "why"), [
    (lambda request: httpx.Response(403, content=b"no"), "refused"),
    (lambda request: httpx.Response(404, content=b"no"), "not there"),
])
async def test_a_failed_fetch_says_which_page_could_not_be_read_and_why(handler, why):
    """RED on pre-608 code: `{"ok": False, "status": 403, "error": ...}` with no
    page and no sentence the model can act on."""
    got = await tools(transport=httpx.MockTransport(handler))["web_fetch"].executor(
        {"url": URL}, ToolContext())
    assert got["ok"] is False and got["url"] == URL
    assert got["text"].startswith(f"Could not read {URL}: ") and why in got["text"]
    assert "use another result, or say it could not be read" in got["text"]
    assert got[web.UNREAD].startswith(f"{URL}: ")


@pytest.mark.asyncio
async def test_a_site_whose_name_does_not_resolve_is_said_to_be_gone():
    """The 21:24:42Z 11-23 instance: `[Errno -2] Name or service not known`."""
    def handler(request):
        raise httpx.ConnectError("[Errno -2] Name or service not known")

    got = await tools(transport=httpx.MockTransport(handler))["web_fetch"].executor(
        {"url": URL}, ToolContext())
    assert "does not resolve" in got["text"] and URL in got["text"]


def test_the_pass_result_carries_what_its_web_reads_could_not_read(store):
    """`inner_life.unread_of`: the run's failed reads, from its own
    `tool_calls` rows; a read a reply stopped and a good read are not."""
    lost = f"{URL}: the page is not there (HTTP 404)"
    other = "the search for 'x': every route refused"
    for run, name, result in [
            ("r-608", "web_fetch", {"ok": False, "url": URL, web.UNREAD: lost}),
            ("r-608", "web_fetch", {"ok": False, "aborted": web.ABORTED_FOR_REPLY}),
            ("r-608", "web_search", {"ok": True, "count": 1, "text": "- t: b [h]"}),
            ("r-608", "web_search", {"ok": False, web.UNREAD: other}),
            ("r-other", "web_fetch", {"ok": False, "url": URL, web.UNREAD: lost})]:
        store.append("tool_calls", {"run_id": run, "name": name, "arguments": {},
                                    "result": result, "ms": 1, "error": None},
                     writer="test.608")
    assert inner_life.unread_of(store, "r-608") == [lost, other]
    assert inner_life.unread_of(store, "r-none") == []


# -------------- (2b) a research step that lost its source is not an attempt


class Reading:
    """THE READING PASS DOUBLE (`InnerLife.mull(topic=)`): found nothing; its
    one fetch failed, as `_pass`'s result says (`unread`)."""

    def __init__(self, unread: list[str]) -> None:
        self.unread = unread

    async def mull(self, why: str = "", *, topic: str = "", now=None, **_k) -> dict:
        return {"run_id": "r-608", "found": [], "gist": "", "unread": list(self.unread)}


def _lookup_goal(store, at: float) -> dict:
    state = goals.load(store)
    goal = goals.mint(state, title=TITLE, now=at, next_step=LOOKUP)
    assert goal is not None
    state["focus_id"] = goal["id"]
    goals.save(store, state, now=at)
    return goal


def _step(store, wall: float, goal: dict, unread: list[str]) -> dict:
    loop = SimpleNamespace(store=store, now=lambda: wall, gateway=None,
                           held=lambda: False, holder=lambda: "",
                           inner_life=Reading(unread))
    jobs = reflective.ReflectiveJobs(loop, reflective.ReflectiveConfig(relief=True))
    return asyncio.run(jobs.run_goal_daily_step(goal["id"], by="mull"))


def test_a_research_step_whose_source_could_not_be_read_is_not_stamped_an_attempt(store):
    """RED on pre-608 code: `_reading_once` stamped the attempt
    (`model unreachable`), holding the step behind `RETRY_S` as if a dead
    tier had been asked."""
    wall = seeded_wall(store)
    goal = _lookup_goal(store, wall)
    lost = f"{URL}: the site's name does not resolve, so the site may be gone"

    out = _step(store, wall, goal, [lost])

    assert out["outcome"] == getattr(reflective, "SOURCE_LOST", "source lost"), out
    state = residents.load_reflective(store)
    assert residents.last_attempt(state, goals.STEP_NAME) is None
    jobs = reflective.ReflectiveJobs(SimpleNamespace(store=store), reflective.ReflectiveConfig(
        relief=True))
    assert jobs.goal_step_due(wall)[0] is True
    live = goals.find(goals.load(store), goal["id"])
    assert live["next_step"] == LOOKUP
    assert URL in live[goals.LOOKUP_FAILED_FIELD]["why"], live[goals.LOOKUP_FAILED_FIELD]


def test_a_step_that_read_nothing_and_lost_nothing_is_still_an_attempt(store):
    """The guard is the lost source alone: a reading that reached nothing with
    every read good is stamped as before (`UNREACHABLE`, the retry floor)."""
    wall = seeded_wall(store)
    goal = _lookup_goal(store, wall)

    out = _step(store, wall, goal, [])

    assert out["outcome"] == reflective.UNREACHABLE, out
    assert residents.last_attempt(residents.load_reflective(store), goals.STEP_NAME) == wall


# --------------------- (3) a research read under way is aborted by a reply


def gateway(hold: SpeechHold) -> ModelGateway:
    cfg = GatewayConfig(
        a=TierConfig(base_url="http://tier-a.invalid", served_model_name="tier-a"),
        b=TierConfig(base_url="http://tier-b.invalid", served_model_name="tier-b"),
    )
    return ModelGateway(cfg, transport=httpx.MockTransport(lambda r: httpx.Response(500)),
                        ambient_hold=hold)


def _coming(hold: SpeechHold, gate: ModelGateway, run: str = "r-his-reply") -> list[str]:
    """`RunEngine._reply_coming`'s two lines: the hold rises, and the
    deferrable work in flight is aborted."""
    assert hold.reply_coming(run)
    return gate.abort_deferrable(reason=f"reply coming ({run})")


class Page:
    """A page that answers only when told to: the fetch is under way."""

    def __init__(self) -> None:
        self.asked = asyncio.Event()
        self.release = asyncio.Event()
        self.cancelled = False

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.asked.set()
        try:
            await self.release.wait()
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        return httpx.Response(200, content=b"<p>green: charged</p>",
                              headers={"content-type": "text/html"})


@pytest.mark.asyncio
async def test_a_research_fetch_under_way_is_aborted_when_reply_coming_rises():
    """RED on pre-608 code: the read ran on to its 10 s timeout while the
    reply waited, and its pass did not know it had lost anything."""
    hold = SpeechHold()
    gate = gateway(hold)
    page = Page()
    fetch = tools(transport=httpx.MockTransport(page))["web_fetch"]

    with deferrable.deferrable("inner_life pass", nested=True) as scope:
        task = asyncio.ensure_future(fetch.executor({"url": URL}, ToolContext(gateway=gate)))
        await asyncio.wait_for(page.asked.wait(), 1.0)
        stopped = _coming(hold, gate)
        got = await asyncio.wait_for(task, 1.0)

    assert "web_fetch" in stopped
    assert scope.lost == ["web_fetch"]
    assert page.cancelled is True
    assert got["ok"] is False and got["aborted"] == web.ABORTED_FOR_REPLY
    assert web.UNREAD not in got  # not a lost source: the pass runs again


@pytest.mark.asyncio
async def test_a_research_read_due_while_a_reply_is_coming_does_not_start():
    hold = SpeechHold()
    gate = gateway(hold)
    page = Page()
    fetch = tools(transport=httpx.MockTransport(page))["web_fetch"]
    _coming(hold, gate)

    with deferrable.deferrable("inner_life pass", nested=True) as scope:
        got = await asyncio.wait_for(
            fetch.executor({"url": URL}, ToolContext(gateway=gate)), 1.0)

    assert not page.asked.is_set()
    assert scope.lost == ["web_fetch"] and got["aborted"] == web.ABORTED_FOR_REPLY


@pytest.mark.asyncio
async def test_a_research_search_under_way_is_aborted_too():
    hold = SpeechHold()
    gate = gateway(hold)
    entered, release = threading.Event(), threading.Event()

    def slow(query, *, max_results, timeout_s, route=None):
        entered.set()
        release.wait(5.0)
        return list(HITS)

    search = tools(search=slow)["web_search"]
    try:
        with deferrable.deferrable("inner_life pass", nested=True) as scope:
            task = asyncio.ensure_future(search.executor({"query": "x"},
                                                         ToolContext(gateway=gate)))
            for _ in range(200):
                if entered.is_set():
                    break
                await asyncio.sleep(0.005)
            stopped = _coming(hold, gate)
            got = await asyncio.wait_for(task, 1.0)
    finally:
        release.set()
    assert "web_search" in stopped and scope.lost == ["web_search"]
    assert got["aborted"] == web.ABORTED_FOR_REPLY


@pytest.mark.asyncio
async def test_the_replys_own_fetch_is_the_reply_and_is_not_aborted():
    """A fetch his turn called runs `outside()` any scope (`RunEngine.
    _reply_coming` drives a reply's run so): the reply hold rising aborts
    nothing of it."""
    hold = SpeechHold()
    gate = gateway(hold)
    page = Page()
    fetch = tools(transport=httpx.MockTransport(page))["web_fetch"]

    with deferrable.outside():
        task = asyncio.ensure_future(fetch.executor({"url": URL}, ToolContext(gateway=gate)))
        await asyncio.wait_for(page.asked.wait(), 1.0)
    stopped = _coming(hold, gate)
    page.release.set()
    got = await asyncio.wait_for(task, 1.0)

    assert "web_fetch" not in stopped
    assert got["ok"] is True and "green: charged" in got["text"]
