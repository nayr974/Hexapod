"""BRIEF 863b: what it reads is filed with its host, by a STRICT subject match.

`docs/architecture/personality.md` section 7; the reasoned-opinions design,
sections 2 and 3. A web read (`tool_calls`, a search or a fetch that came
back) files to a page ONLY by (i) the pass's own link (the goal or curiosity
it was working, held by one page) or else (ii) the page's WHOLE subject
phrase in the read's query or title. Never on shared single words, never to
a page named for a speaker, never minting. Kept, hosts stored at filing.

The reads are made by the web tools themselves (`brain.tools.web.build` with
its search and transport seams: no network), logged as the turn engine logs
a call (`tool_calls`). Every stamp is the store's own (`H.wall`), read AFTER
the reads it seeds, so the night's target day is the reads' own day or the
next (the window is the target note-day and the one before).
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import pathlib
from typing import Any

import httpx
import pytest
from brain.store import Store
from brain.tools import ToolContext, web
from brain.tools.config import ToolsConfig

from mind import goals, interests, pages
from mind import position as P
from tests.rules import pages_harness as H

HEAT = "Heat pumps"
BREAD = "Sourdough bread"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-863b.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _fresh():
    P.forget_want()
    yield
    P.forget_want()


def _page(store, name: str, at: float) -> dict:
    seed = H.his_turn(store, f"tell me about {name.lower()}")
    state = interests.load(store)
    interests.touch(state, name, source=interests.SOURCE_THEME, ref=f"turn:{seed}", now=at)
    interests.assign_ids(state)
    interests.save(store, state, now=at)
    entry = interests.find(interests.load(store), name)
    assert entry is not None, name
    page = pages.empty_page(entry[interests.ID_FIELD], name=name)
    pages.save_page(store, page, now=at)
    return page


def _hits(query: str) -> list[dict[str, str]]:
    slug = "-".join(query.lower().split()[:3])
    return [{"title": f"{query} explained", "body": f"What is known about {query}.",
             "href": f"https://www.alpha.example.com/{slug}"},
            {"title": f"{query}: a study", "body": "Measured over a winter.",
             "href": f"https://beta.example.org/{slug}"}]


def _search(query, max_results, timeout_s, route, **_kw):
    return _hits(query)


def _page_html(request: httpx.Request) -> httpx.Response:
    title = request.url.path.strip("/").replace("-", " ").title()
    return httpx.Response(200, headers={"content-type": "text/html"},
                          text=f"<html><head><title>{title}</title></head>"
                               f"<body><p>{title}: what it is and how it works.</p></body>"
                               "</html>")


def _read(store, name: str, args: dict[str, Any], *, run_id: str = "r-read-863b") -> int:
    """One web read as a turn makes it: the tool's own executor (seams, no
    network), then the `tool_calls` row the turn engine writes."""
    tools = {t.name: t for t in web.build(ToolsConfig.from_env({}), search=_search,
                                          transport=httpx.MockTransport(_page_html))}
    result = asyncio.run(tools[name].executor(
        args, ToolContext(store=store, session_id=H.SESSION, run_id=run_id)))
    assert result.get("ok") is True, result
    return int(store.append("tool_calls", {"run_id": run_id, "name": name,
                                           "arguments": args, "result": result},
                            writer="brain.turn"))


def _search_read(store, query: str, **kw: Any) -> int:
    return _read(store, "web_search", {"query": query}, **kw)


def _member(store, pid: str, ref: str) -> dict | None:
    page = pages.load_page(store, pid)
    return pages.member(page, ref) if page is not None else None


def _filed(store) -> dict[str, str]:
    return {str(r["ref"]): str(r["page"]) for r in H.events(store, pages.EV_FILED)
            if str(r.get("ref")).startswith("tool_calls:")}


# ------------------------------------------------------------------ filing


def test_a_web_read_on_a_subject_with_a_page_becomes_a_member_with_its_host(store) -> None:
    page = _page(store, HEAT, H.wall(store))
    searched = _search_read(store, "heat pumps in a cold climate")
    fetched = _read(store, "web_fetch", {"url": "https://www.gamma.example.net/heat-pumps"})
    at = H.wall(store)
    H.run_pages(store, at)
    got = _member(store, page["id"], f"tool_calls:{searched}")
    assert got is not None, pages.members(pages.load_page(store, page["id"]))
    assert got["kind"] == pages.K_READ and got["standing"] == pages.FOUND
    assert got["held"] == pages.HELD_KEPT
    assert got["hosts"] == ["alpha.example.com", "beta.example.org"]
    fetch = _member(store, page["id"], f"tool_calls:{fetched}")
    assert fetch is not None and fetch["hosts"] == ["gamma.example.net"]
    filed = {r["ref"]: r for r in H.events(store, pages.EV_FILED)}
    assert filed[f"tool_calls:{searched}"]["hosts"] == got["hosts"]
    rows = P.source_rows(store, pages.load_page(store, page["id"]))
    assert {r["ref"] for r in rows} == {f"tool_calls:{searched}", f"tool_calls:{fetched}"}
    assert P.want(store, at, fresh=True) == page["id"]
    H.run_pages(store, H.wall(store))
    assert [r["ref"] for r in H.events(store, pages.EV_FILED)].count(
        f"tool_calls:{searched}") == 1


def test_reads_on_two_different_subjects_do_not_cross_file(store) -> None:
    at = H.wall(store)
    heat, bread = _page(store, HEAT, at), _page(store, BREAD, at)
    on_heat = _search_read(store, "heat pumps defrost cycle")
    on_bread = _search_read(store, "sourdough bread starter hydration")
    H.run_pages(store, H.wall(store))
    assert _filed(store) == {f"tool_calls:{on_heat}": heat["id"],
                             f"tool_calls:{on_bread}": bread["id"]}


def test_a_read_with_no_matching_page_files_nowhere_and_mints_no_page(store) -> None:
    page = _page(store, HEAT, H.wall(store))
    on_heat = _search_read(store, "heat pumps noise levels")
    stray = _search_read(store, "byzantine mosaic tesserae glass")
    stray_fetch = _read(store, "web_fetch",
                        {"url": "https://www.delta.example.com/byzantine-mosaics"})
    before = {str(e.get(interests.ID_FIELD)) for e in
              interests.entries(interests.load(store), status=None)}
    H.run_pages(store, H.wall(store))
    filed = _filed(store)
    assert filed.get(f"tool_calls:{on_heat}") == page["id"]
    assert f"tool_calls:{stray}" not in filed and f"tool_calls:{stray_fetch}" not in filed
    after = {str(e.get(interests.ID_FIELD)) for e in
             interests.entries(interests.load(store), status=None)}
    assert after == before


@pytest.mark.parametrize(("name", "control", "stray"), [
    ("Magic: The Gathering", "Magic the Gathering Star Trek welcome decks",
     "Mary Winspear Centre Sidney Indigenous Disability and Wellness Gathering"),
    ("BC conservation officer complaints system",
     "how to file a BC conservation officer complaints system review",
     "Memories without Survival: Personal Identity and the Ascending Reticular "
     "Activating System"),
    ("mouse charger LED", "why does a mouse charger LED blink amber",
     "\"Light Willie\" blues musician"),
])
def test_a_shared_word_does_not_file_a_read(store, name: str, control: str,
                                            stray: str) -> None:
    page = _page(store, name, H.wall(store))
    good = _search_read(store, control)
    bad = _search_read(store, stray)
    H.run_pages(store, H.wall(store))
    filed = _filed(store)
    assert filed.get(f"tool_calls:{good}") == page["id"]
    assert f"tool_calls:{bad}" not in filed


def test_the_pass_s_own_link_files_a_read_that_names_no_page(store) -> None:
    at = H.wall(store)
    heat = _page(store, HEAT, at)
    goal = H.goal(store, "read about heat pumps in the cold", subject=HEAT, at=at)
    goals.record_lookup(store, goal["id"], {"run_id": "r-goal-863b", "found": [
        {"kind": "DETAIL", "text": "A COP above two at minus fifteen.",
         "source": "https://energy.example.com/x"}]}, now=at, by="test")
    linked = _search_read(store, "coefficient of performance at minus twenty",
                          run_id="r-goal-863b")
    unlinked = _search_read(store, "coefficient of performance at minus thirty")
    H.run_pages(store, H.wall(store))
    filed = _filed(store)
    assert filed.get(f"tool_calls:{linked}") == heat["id"]
    assert f"tool_calls:{unlinked}" not in filed


def test_a_page_named_for_a_speaker_takes_no_read(store) -> None:
    at = H.wall(store)
    heat = _page(store, HEAT, at)
    vague = _page(store, "someone", at)
    on_heat = _search_read(store, "heat pumps for someone with a small house")
    only_vague = _search_read(store, "how to tell someone no politely")
    H.run_pages(store, H.wall(store))
    filed = _filed(store)
    assert filed.get(f"tool_calls:{on_heat}") == heat["id"]
    assert f"tool_calls:{only_vague}" not in filed
    assert vague["id"] not in filed.values()


# ---------------------------------------------------------------- the catch-up


def _catch_up() -> Any:
    path = pathlib.Path(__file__).resolve().parents[2] / "tools" / "catch_up_863b_file_hosts.py"
    spec = importlib.util.spec_from_file_location("catch_up_863b_file_hosts", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _everything(store) -> tuple:
    return (json.dumps(store.query("state", order="key"), sort_keys=True, default=str),
            [r["id"] for r in store.query("ledger", order="id")])


def test_the_catch_up_dry_run_writes_nothing_and_apply_waits_for_the_brain(
        store, monkeypatch, tmp_path) -> None:
    C = _catch_up()
    page = _page(store, HEAT, H.wall(store))
    #: The pages have started before the reads (`since`: the first `page.filed`
    #: row).
    seed = f"t{H.his_turn(store, 'heat pumps again')}"
    assert pages.file(store, page, seed, kind=pages.K_TURN, via=pages.VIA_KEY,
                      standing=pages.TOLD, now=H.wall(store))
    pages.save_page(store, page, now=H.wall(store))
    on_heat = _search_read(store, "heat pumps in deep cold")
    _search_read(store, "byzantine mosaic tesserae glass")
    before = _everything(store)
    got = C.plan(store)
    assert _everything(store) == before
    assert [(r["ref"], pid, how) for r, pid, how in got["filings"]] == [
        (f"tool_calls:{on_heat}", page["id"], pages.VIA_PHRASE)]
    assert got["eligible_after"] == [page["id"]] and got["eligible_before"] == []
    monkeypatch.setattr(C, "brain_active", lambda: "active")
    with pytest.raises(SystemExit, match="refused"):
        C.apply(str(tmp_path / "pages-863b.db"), expect=len(got["filings"]), now=0.0)
    assert _everything(store) == before
