"""BRIEF 620: search leans on the route that works.

`personality.md` section 6 (the agenda: research and findings) and section 3
(the turn: tools). Decision 218 ("Lean into the one that works, yahoo. I want
to avoid a paid API"), decision 229 ("There should probably be a rate limit on
searches if we're doing 8-16 lookups?"), decision 216 (the reply is never
queued behind background work).

THE WIRING UNDER TEST:

* `web.SEARCH_ROUTES` is yahoo alone: google, brave, mojeek, startpage and
  duckduckgo (a bot challenge, `bench/620/`) leave the walk; wikipedia is a
  page-name lookup asked for by name (`source: "wikipedia"`).
* `web.parse_yahoo` reads yahoo's page: titles, the REAL url out of its
  redirect wrapper, snippets; a redirect (its bot check) or a non-200 is a
  REFUSAL (`RouteRefused`, stamped, the route rests by 608's pressure), a blank
  page is EMPTY (the next route), a results page with no web result is a TRUE
  NO-RESULT (`NoResults`: the search ends, one route a search).
* `web.HostPacer` (process-wide `web.PACER`): two requests to one host are
  never closer than its gap; a reply's search takes the next slot ahead of a
  waiting research search, and a waiting research search gives its slot up
  when a reply is coming (608's deferrable read).

RECORDED FIXTURES under `tests/fixtures/web_620/` (gx10-2, bench session).
A FAKE CLOCK and a fake sleep: nothing here sleeps or reaches the network.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import pathlib
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest
from brain.gateway import deferrable
from brain.tools import ToolContext, web
from brain.tools.config import ToolsConfig

FIXTURES = pathlib.Path(__file__).resolve().parents[1] / "fixtures" / "web_620"
YAHOO = "search.yahoo.com"
GAP = 6.0
JITTER = 1.5
REMOVED = ("google", "brave", "mojeek", "startpage", "duckduckgo", "grokipedia")
HITS = [{"title": f"T{i}", "body": f"B{i}", "href": f"https://e.invalid/{i}"}
        for i in range(5)]


def config() -> ToolsConfig:
    return dataclasses.replace(ToolsConfig.from_env({}))


def recorded(name: str) -> web.Page:
    if name.endswith(".json"):
        got = json.loads((FIXTURES / name).read_text())
        return web.Page(got["status"], got["body"], url=got.get("url", ""),
                        headers=got["headers"])
    return web.Page(200, (FIXTURES / name).read_text(encoding="utf-8"))


class Clock:
    """A fake monotonic clock; `sleep` advances it, after `gate` when set."""

    def __init__(self, gate: asyncio.Event | None = None) -> None:
        self.now = 1_000.0
        self.gate = gate

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        """A sleep that is cancelled before it ends moves no time."""
        if self.gate is not None:
            await self.gate.wait()
        until = self.now + seconds
        await asyncio.sleep(0)
        self.now = max(self.now, until)


class Pacer:
    """The production pacer (`web.HostPacer`), noting the fake instant each
    slot is let go (a thread's own clock read would come late)."""

    def __init__(self, clock: Clock, rng=lambda: 0.5) -> None:
        self.inner = web.HostPacer({YAHOO: GAP}, jitter_s=JITTER, clock=clock,
                                   sleep=clock.sleep, rng=rng)
        self.clock = clock
        self.granted: list[float] = []

    def __getattr__(self, name):
        return getattr(self.inner, name)

    async def slot(self, host, **kw) -> None:
        await self.inner.slot(host, **kw)
        self.granted.append(self.clock())


def pacer(clock: Clock, rng=lambda: 0.5) -> Pacer:
    return Pacer(clock, rng)


class Recorder:
    """A route double that notes the fake clock and the query at each call."""

    def __init__(self, clock: Clock, hits=HITS) -> None:
        self.clock = clock
        self.hits = hits
        self.calls: list[tuple[float, str, str, int]] = []

    def __call__(self, query, *, max_results, timeout_s, route=None, page=1):
        self.calls.append((self.clock(), query, route, page))
        return list(self.hits)[:max_results]


def tools(**kw) -> dict:
    return {t.name: t for t in web.build(config(), **kw)}


async def spin(n: int = 30) -> None:
    for _ in range(n):
        await asyncio.sleep(0)


# ------------------------------------- (1) the pacer: one gap a host, every caller


def test_two_searches_to_one_host_are_never_closer_than_its_gap():
    """Six searches, three at once and three one after another, from a reply
    and a research step: no two of their requests to yahoo are closer than
    the gap, and none waits more than the gap and its jitter past the last."""
    clock = Clock()
    rec = Recorder(clock)
    paced = pacer(clock, rng=iter([0.0, 1.0, 0.3, 0.9, 0.1, 0.6] * 3).__next__)
    search = tools(search=rec, pacer=paced)["web_search"].executor

    async def run() -> None:
        #: BRIEF 620b: the gap binds research and inner-life searches; a
        #: reply's goes at once (`test_a_replys_search_issued_...`).
        with deferrable.deferrable("research-620"):
            at_once = [asyncio.ensure_future(search({"query": f"at once {i}"}, ToolContext()))
                       for i in range(3)]
        await asyncio.gather(*at_once)
        for i in range(3):
            with deferrable.deferrable("research-620"):
                await search({"query": f"after {i}"}, ToolContext())

    asyncio.run(run())
    assert len(rec.calls) == 6
    times = paced.granted
    assert len(times) == 6
    gaps = [b - a for a, b in zip(times, times[1:], strict=False)]
    assert all(g >= GAP for g in gaps), gaps
    assert all(g <= GAP + JITTER for g in gaps), gaps


def test_a_search_after_part_of_the_gap_waits_out_the_rest():
    """A request two seconds short of the gap after the last waits the rest:
    the slot opens at the gap and its jitter, never earlier."""
    clock = Clock()
    paced = pacer(clock, rng=lambda: 0.0)
    search = tools(search=Recorder(clock), pacer=paced)["web_search"].executor

    async def run() -> None:
        with deferrable.deferrable("research-620"):
            await search({"query": "first"}, ToolContext())
            clock.now += GAP - 2.0
            await search({"query": "second"}, ToolContext())

    asyncio.run(run())
    assert paced.granted[1] - paced.granted[0] == pytest.approx(GAP)


def test_the_production_build_shares_one_process_pacer(monkeypatch):
    """Two tool sets built without a pacer (a reply's and an inner-life
    pass's, say) are spaced by the one process-wide `web.PACER`."""
    clock = Clock()
    monkeypatch.setattr(web, "PACER", pacer(clock))
    rec = Recorder(clock)
    monkeypatch.setattr(web, "_route_search", rec)
    first = {t.name: t for t in web.build(config())}["web_search"].executor
    second = {t.name: t for t in web.build(config())}["web_search"].executor

    async def run() -> None:
        with deferrable.deferrable("research-620"):
            await first({"query": "one"}, ToolContext())
            await second({"query": "two"}, ToolContext())

    asyncio.run(run())
    assert [q for _, q, *_ in rec.calls] == ["one", "two"]
    assert web.PACER.granted[1] - web.PACER.granted[0] >= GAP
    assert web.HOST_GAPS[YAHOO] >= 3.0, "a few seconds, the brief's floor"


# ----------------------------- (2) a reply's search passes a waiting research


def test_a_replys_search_passes_a_waiting_research_search():
    """A research search is waiting for yahoo's slot when his reply's search
    arrives: the reply's request goes first (decision 216), at once (620b)."""

    async def run() -> list[str]:
        gate = asyncio.Event()
        clock = Clock(gate)
        rec = Recorder(clock)
        paced = pacer(clock)
        search = tools(search=rec, pacer=paced)["web_search"].executor
        await paced.slot(YAHOO)  # a request just went: the next waits a gap
        with deferrable.deferrable("research-620"):
            research = asyncio.ensure_future(search({"query": "research"}, ToolContext()))
        await spin()
        with deferrable.outside():
            reply = asyncio.ensure_future(search({"query": "reply"}, ToolContext()))
        await spin()
        assert [q for _, q, *_ in rec.calls] == ["reply"]
        gate.set()
        await asyncio.gather(research, reply)
        return [q for _, q, *_ in rec.calls]

    assert asyncio.run(run()) == ["reply", "research"]


def test_a_waiting_research_search_gives_up_its_slot_when_a_reply_is_coming():
    """608's deferrable read: the research search waiting for its slot sees
    the reply hold up as it wakes, gives the slot up and returns the stopped
    result; its pass has lost it (`scope.lost`) and runs again after."""
    held = [False]
    ctx = SimpleNamespace(gateway=SimpleNamespace(
        ambient_hold=SimpleNamespace(reply_held=lambda: held[0])))

    async def run():
        gate = asyncio.Event()
        clock = Clock(gate)
        rec = Recorder(clock)
        paced = pacer(clock)
        search = tools(search=rec, pacer=paced)["web_search"].executor
        await paced.slot(YAHOO)
        with deferrable.deferrable("research-620") as scope:
            research = asyncio.ensure_future(search({"query": "research"}, ctx))
        await spin()
        held[0] = True
        gate.set()
        return await research, scope, rec

    got, scope, rec = asyncio.run(run())
    assert rec.calls == []
    assert got["aborted"] == web.ABORTED_FOR_REPLY and got["ok"] is False
    assert scope.lost == ["web_search"]


# -------------------------------------------- (3) yahoo's page, parsed robustly


def test_a_recorded_yahoo_page_parses_to_results_with_real_urls(monkeypatch):
    """The recorded page's seven web results, each with its title, snippet
    and the real url out of yahoo's `r.search.yahoo.com/.../RU=` wrapper."""
    asked = []

    def http(method, url, *, params=None, timeout_s):
        asked.append((method, url, dict(params or {})))
        return recorded("yahoo_results.html")

    monkeypatch.setattr(web, "_http", http)
    hits = web._route_search("Deerhunter new album", max_results=10, timeout_s=5.0,
                             route="yahoo")
    assert asked == [("GET", web.YAHOO_URL, {"p": "Deerhunter new album"})]
    assert len(hits) == 7
    for hit in hits:
        parts = urlsplit(hit["href"])
        assert parts.scheme == "https" and parts.netloc, hit
        assert "yahoo.com" not in parts.netloc and "/RU=" not in hit["href"], hit
        assert hit["title"] and hit["body"], hit
    assert hits[0]["href"] == "https://pitchfork.com/artists/5094-deerhunter/"
    assert hits[0]["title"] == "Deerhunter - Albums, Songs, and News | Pitchfork"
    assert "en.wikipedia.org/wiki/Deerhunter_discography" in hits[1]["href"]


def test_yahoos_other_recorded_layout_parses_too():
    """The `section.algo` layout yahoo served after its cookie handshake the
    same day: the title without the site's name and url, the real url."""
    hits = web.parse_yahoo(recorded("yahoo_results_new_layout.html"))
    assert len(hits) == 10
    assert hits[0] == {
        "title": "Wingspan Expansions \u2022 Wingsplain",
        "href": "https://wingsplain.com/category/wingspan-expansions/",
        "body": hits[0]["body"]}
    assert hits[0]["body"].startswith("Wingspan Asia Expansion")
    for hit in hits:
        assert "yahoo.com" not in urlsplit(hit["href"]).netloc and "https://" not in hit["title"]


def test_yahoos_redirect_wrapper_unwraps_to_the_real_url():
    wrapped = ("https://r.search.yahoo.com/_ylt=A2R;_ylu=Y29s/RV=2/RE=1/RO=10/"
               "RU=https%3a%2f%2fexample.org%2fa%3fb%3dc/RK=2/RS=xyz-")
    assert web.unwrap_yahoo(wrapped) == "https://example.org/a?b=c"
    assert web.unwrap_yahoo("https://example.org/") == "https://example.org/"


def test_a_recorded_yahoo_refusal_is_a_refusal_not_an_empty(monkeypatch):
    """Yahoo's refusal as 611's bench recorded it (HTTP 500 at its 25th
    request, ~3.5 s apart): a refusal naming its status, stamped on the route
    (which then rests by 608's pressure), and the search says it could not
    be made, never that it found nothing."""
    monkeypatch.setattr(web, "_http", lambda *a, **k: recorded("yahoo_refusal.json"))
    with pytest.raises(web.RouteRefused, match="HTTP 500"):
        web._route_search("x", max_results=5, timeout_s=5.0, route="yahoo")

    table = web.SearchRoutes()
    got = asyncio.run(tools(search=web._route_search, routes=table,
                            pacer=web.HostPacer({}))["web_search"].executor(
        {"query": "Deerhunter new album"}, ToolContext()))
    assert "yahoo" in table.refused and "HTTP 500" in table.refused["yahoo"][1]
    assert got["ok"] is False and web.FOUND_NOTHING not in got
    assert "could not be made" in got["text"]


def test_yahoos_cookie_handshake_is_followed_and_a_page_left_at_it_is_refused(monkeypatch):
    """Every fresh client's first yahoo search is a 307 to `/_bv/v.gif`, which
    sets a cookie and sends it back to the search (`bench/620/`): the request
    keeps cookies and follows it. A page LEFT at `/_bv/` is a refusal."""
    import sys

    made = []

    class Client:
        def __init__(self, **kw):
            made.append(kw)

        def request(self, method, url, params=None):
            return SimpleNamespace(status_code=200, text="<html></html>", url=url,
                                   headers={"content-type": "text/html"})

    monkeypatch.setitem(sys.modules, "primp", SimpleNamespace(Client=Client))
    web._http("GET", web.YAHOO_URL, params={"p": "x"}, timeout_s=5.0)
    assert made[0]["follow_redirects"] is True and made[0]["cookie_store"] is True
    left = web.Page(200, "GIF89a", url="https://search.yahoo.com/_bv/v.gif?orig=x",
                    headers={"content-type": "image/gif"})
    with pytest.raises(web.RouteRefused, match="bot check"):
        web.parse_yahoo(left)


def test_a_non_200_is_a_refusal_and_a_blank_page_is_an_empty():
    with pytest.raises(web.RouteRefused, match="HTTP 500"):
        web.parse_yahoo(web.Page(500, "oops"))
    assert web.parse_yahoo(web.Page(200, "  ")) == []
    with pytest.raises(web.RouteRefused, match="not its results"):
        web.parse_yahoo(web.Page(200, "<html><body>Please verify</body></html>"))


def test_the_recorded_no_result_page_is_a_true_no_result_and_ends_the_search(monkeypatch):
    """Yahoo's results page for a query it has no web result for (videos
    only): a TRUE NO-RESULT. The search ends on it: one route a search."""
    with pytest.raises(web.NoResults):
        web.parse_yahoo(recorded("yahoo_no_result.html"))
    asked = []

    def searcher(query, *, max_results, timeout_s, route=None, page=1):
        asked.append(route)
        if route == "a":
            return web.parse_yahoo(recorded("yahoo_no_result.html"))
        return list(HITS)

    got = asyncio.run(tools(search=searcher, routes=web.SearchRoutes(("a", "b")))[
        "web_search"].executor({"query": "aber mit afrika"}, ToolContext()))
    assert asked == ["a"]
    assert got == web.empty_search("aber mit afrika")


def test_a_thin_first_page_asks_the_second_in_its_own_slot():
    clock = Clock()
    calls = []

    def searcher(query, *, max_results, timeout_s, route=None, page=1):
        calls.append((clock(), page))
        return HITS[:1] if page == 1 else HITS[:4]

    paced = pacer(clock)
    search = tools(search=searcher, pacer=paced)["web_search"].executor

    async def research():
        with deferrable.deferrable("research-620"):
            return await search({"query": "thin"}, ToolContext())

    got = asyncio.run(research())
    assert [p for _, p in calls] == [1, 2]
    assert paced.granted[1] - paced.granted[0] >= GAP
    assert got["count"] == 4 and got["route"] == "yahoo"
    #: BRIEF 620b: a reply's search never waits a gap, so it asks no second page.
    calls.clear()
    replied = asyncio.run(search({"query": "thin"}, ToolContext()))
    assert [p for _, p in calls] == [1] and replied["count"] == 1


# ------------------------------------------------ (4) the walk: removed routes


def test_the_walk_calls_no_removed_route(monkeypatch):
    """Production's route function under a recording transport: a search
    that answers and one that is refused reach yahoo's host and no other."""
    assert web.SEARCH_ROUTES == ("yahoo",)
    assert not set(REMOVED) & set(web.SEARCH_ROUTES)
    hosts = []
    answer = {"page": recorded("yahoo_results.html")}

    def http(method, url, *, params=None, timeout_s):
        hosts.append(urlsplit(url).netloc)
        return answer["page"]

    monkeypatch.setattr(web, "_http", http)
    search = tools(search=web._route_search, pacer=web.HostPacer({}))["web_search"]
    got = asyncio.run(search.executor({"query": "Deerhunter"}, ToolContext()))
    assert got["ok"] is True and got["route"] == "yahoo"
    answer["page"] = recorded("yahoo_refusal.json")
    asyncio.run(search.executor({"query": "Deerhunter"}, ToolContext()))
    assert set(hosts) == {YAHOO}, hosts


def test_wikipedia_is_a_page_name_lookup_asked_for_by_name():
    asked = []

    def searcher(query, *, max_results, timeout_s, route=None, page=1):
        asked.append(route)
        return HITS[:1]

    search = tools(search=searcher)["web_search"].executor
    asyncio.run(search({"query": "Deerhunter", "source": "wikipedia"}, ToolContext()))
    asyncio.run(search({"query": "Deerhunter"}, ToolContext()))
    bad = asyncio.run(search({"query": "Deerhunter", "source": "google"}, ToolContext()))
    assert asked == ["wikipedia", "yahoo"]  # a reply's thin page asks no second (620b)
    assert bad["ok"] is False and "source must be one of" in bad["error"]
    assert web.SEARCH_PARAMETERS["properties"]["source"]["enum"] == ["web", "wikipedia"]


def test_a_refused_route_rests_research_but_not_a_reply():
    """608's pressure paces the one route: just after its refusal a research
    search is not made (it says the site is resting and lost its source); a
    reply's search still asks it."""
    now = [5_000_000.0]
    table = web.SearchRoutes(clock=lambda: now[0])
    table.refuse("yahoo", "RouteRefused: HTTP 500", now[0])
    asked = []

    def searcher(query, *, max_results, timeout_s, route=None, page=1):
        asked.append(query)
        return list(HITS)

    search = tools(search=searcher, routes=table)["web_search"].executor

    async def research():
        with deferrable.deferrable("research-620"):
            return await search({"query": "research"}, ToolContext())

    rested = asyncio.run(research())
    assert asked == [] and rested["resting"] == "yahoo" and web.UNREAD in rested
    replied = asyncio.run(search({"query": "reply"}, ToolContext()))
    assert asked == ["reply"] and replied["ok"] is True
    assert "yahoo" not in table.refused


# ------------------- BRIEF 620b: a reply's search does not wait on the gap


def test_a_replys_search_issued_1_s_after_a_research_search_is_sent_without_waiting():
    """His reply's search 1 s after a research search's request goes out at
    once: no gap, no sleep. Two close yahoo requests happen only so."""
    clock = Clock()
    slept: list[float] = []
    paced = pacer(clock)
    real_sleep = clock.sleep

    async def sleep(seconds):
        slept.append(seconds)
        await real_sleep(seconds)

    paced.inner.sleep = sleep
    rec = Recorder(clock)
    search = tools(search=rec, pacer=paced)["web_search"].executor

    async def run() -> None:
        with deferrable.deferrable("research-620"):
            await search({"query": "research"}, ToolContext())
        clock.now += 1.0
        slept.clear()
        with deferrable.outside():
            await search({"query": "reply"}, ToolContext())

    asyncio.run(run())
    assert [q for _, q, *_ in rec.calls] == ["research", "reply"]
    assert paced.granted[1] - paced.granted[0] == pytest.approx(1.0)
    assert slept == []


def test_the_next_research_search_after_a_replys_waits_a_full_gap_from_it():
    """The reply's request still charges the pacer: the next deferrable
    search waits a full gap from the reply, not from the research before it."""
    clock = Clock()
    paced = pacer(clock, rng=lambda: 0.0)
    search = tools(search=Recorder(clock), pacer=paced)["web_search"].executor

    async def run() -> None:
        with deferrable.deferrable("research-620"):
            await search({"query": "research 1"}, ToolContext())
        clock.now += 1.0
        await search({"query": "reply"}, ToolContext())
        with deferrable.deferrable("research-620"):
            await search({"query": "research 2"}, ToolContext())

    asyncio.run(run())
    first, reply, second = paced.granted
    assert reply - first == pytest.approx(1.0)
    assert second - reply == pytest.approx(GAP)


def test_a_replys_search_is_bounded_at_12_s_and_research_keeps_the_longer_bound(monkeypatch):
    """A reply's search keeps 620's first 12 s (the search budget and 4 s);
    the tool's outer bound, research's, still carries one slot's wait. A reply
    search past its bound is a timed-out result, not the registry's later one."""
    import threading

    cfg = config()
    assert web.reply_timeout_s(cfg) == 12.0 == cfg.web_search_timeout_s + 4.0
    assert tools(search=Recorder(Clock()))["web_search"].timeout_s == \
        12.0 + web.PACE_ALLOWANCE_S
    release = threading.Event()

    def stuck(query, **_k):
        release.wait(5.0)
        return list(HITS)

    monkeypatch.setattr(web, "reply_timeout_s", lambda _cfg: 0.05)
    search = tools(search=stuck)["web_search"].executor

    async def run():
        try:
            return await search({"query": "slow"}, ToolContext())
        finally:
            release.set()  # the stuck thread ends before the loop closes

    got = asyncio.run(run())
    assert got["ok"] is False and got["timed_out"] is True
    assert "timed out after" in got["error"]


def test_waiting_research_searches_go_in_the_order_they_came():
    """Deferrable searches waiting on one host take their slots first come,
    first served, each a full gap after the last."""

    async def run() -> list[str]:
        gate = asyncio.Event()
        clock = Clock(gate)
        rec = Recorder(clock)
        paced = pacer(clock)
        search = tools(search=rec, pacer=paced)["web_search"].executor
        await paced.slot(YAHOO)
        tasks = []
        for name in ("first", "second", "third"):
            with deferrable.deferrable("research-620"):
                tasks.append(asyncio.ensure_future(search({"query": name}, ToolContext())))
            await spin()
        gate.set()
        await asyncio.gather(*tasks)
        return [q for _, q, *_ in rec.calls]

    assert asyncio.run(run()) == ["first", "second", "third"]
