"""BRIEF 863: positions can form.

`docs/architecture/personality.md` section 7 and
`docs/research/reasoned-opinions-design-2026-12-02.md` sections 2 and 3; his
answer 2 there: the refusal "is about facts of him as a person, not about his
things". O1 formed none in four days because of two faults:

(a) THE REFUSAL IS BY SHARE: a page is refused only when more than half of its
    kept members are `fact.<him>.*` or told by him, counted together.
(b) WHAT IT READS IS FILED WITH ITS HOST: a web read (`tool_calls`, a search
    or a fetch that came back) on a subject with a page becomes a member of
    that page, kept, its hosts stored at filing; it mints no page.

The reads are made by the web tools themselves (`brain.tools.web.build` with
its search and transport seams: no network), and logged as the turn engine
logs a call (`tool_calls`). The model is a scripted stub: no Tier A call.
Every stamp is the store's own (`H.wall`), read AFTER the reads it seeds, so
the night's target day is the reads' own day or the next.
"""

from __future__ import annotations

import asyncio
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
A_URL = "https://www.energy.example.com/heat-pumps-cold"
B_URL = "https://research.example.org/cop-study"
ROW_A = "Air-source heat pumps keep a COP above two at minus fifteen."
ROW_B = "A field study measured lower bills after a heat pump replaced oil."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-863.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _fresh():
    P.forget_want()
    P._RUNNING.clear()
    P._BACKOFF.clear()
    yield
    P.forget_want()
    P._RUNNING.clear()
    P._BACKOFF.clear()


class Script:
    def __init__(self, form: Any = None, test: Any = None) -> None:
        self.replies = {"position_form": form, "position_test": test}
        self.calls: list[dict[str, Any]] = []

    async def __call__(self, messages, schema, *, schema_name, consumer, max_tokens):
        self.calls.append({"messages": list(messages), "name": schema_name})
        return self.replies[schema_name]

    def user(self, name: str) -> str:
        return next(c["messages"][1]["content"] for c in self.calls if c["name"] == name)


async def one_search(query: str) -> list[dict[str, str]]:
    return [{"text": "Critics say heat pumps struggle in deep cold.",
             "url": "https://critic.example.net/x"}]


def _form(refs=(("r1",), ("r2",))) -> dict:
    return {"verdict": P.A_VIEW, "claim": "I think heat pumps are worth it in the cold.",
            "reasons": [{"text": "they keep working in deep cold", "refs": list(refs[0])},
                        {"text": "the bills came down", "refs": list(refs[1])}],
            "against": {"text": "critics say they struggle; the COP says not",
                        "refs": ["s1"]},
            "would_change": "a study of real bills at minus twenty-five"}


def _page(store, name: str, at: float) -> dict:
    seed = H.his_turn(store, f"tell me about {name.lower()}")
    state = interests.load(store)
    interests.touch(state, name, source=interests.SOURCE_THEME, ref=f"turn:{seed}", now=at)
    interests.assign_ids(state)
    interests.save(store, state, now=at)
    entry = interests.find(interests.load(store), name)
    page = pages.empty_page(entry[interests.ID_FIELD], name=name)
    pages.save_page(store, page, now=at)
    return page


def _finding(store, page: dict, text: str, url: str, *, at: float) -> str:
    goal = H.goal(store, f"read about {text[:20]}", subject=HEAT, at=at)
    out = goals.record_lookup(store, goal["id"], {"run_id": "r-863", "found": [
        {"kind": "DETAIL", "text": text, "source": url}]}, now=at, by="test")
    key = goals.finding_key(goal["id"], int(out["finding"]))
    assert pages.file(store, page, key, kind=pages.K_FINDING, via=pages.VIA_KEY,
                      standing=pages.FOUND, now=at, text=text)
    pages.save_page(store, page, now=at)
    return key


def _kept(store, pid: str, ref: str, kind: str, standing: str, at: float) -> None:
    page = pages.load_page(store, pid)
    assert pages.file(store, page, ref, kind=kind, via=pages.VIA_KEY, standing=standing,
                      now=at)
    pages.save_page(store, page, now=at)


def _two_hosts(store) -> tuple[dict, float]:
    at = H.wall(store)
    page = _page(store, HEAT, at)
    _finding(store, page, ROW_A, A_URL, at=at)
    _finding(store, page, ROW_B, B_URL, at=at)
    return pages.load_page(store, page["id"]), at


# ---------------------------------------------------------------- the reads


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


def _read(store, name: str, args: dict[str, Any], *, run_id: str = "r-read-863") -> int:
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


def _member(store, pid: str, ref: str) -> dict | None:
    page = pages.load_page(store, pid)
    return pages.member(page, ref) if page is not None else None


# ------------------------------------------------------- (a) the refusal


def test_a_page_with_one_fact_about_him_and_two_hosts_is_eligible(store) -> None:
    page, at = _two_hosts(store)
    _kept(store, page["id"], "fact.ryan.home.heating", pages.K_FACT, pages.TOLD, at)
    page = pages.load_page(store, page["id"])
    assert P.refusal(page) == ""
    assert P.want(store, at, fresh=True) == page["id"]
    script = Script(form=_form())
    out = asyncio.run(P.run(store, page["id"], ask=script, search=one_search))
    assert out["outcome"] == P.HELD, out
    assert pages.load_page(store, page["id"])[P.FIELD]["state"] == P.HELD


def test_a_page_mostly_facts_about_him_or_told_is_refused(store) -> None:
    page, at = _two_hosts(store)
    pid = page["id"]
    #: Two found, one fact about him (of standing thought), one told turn:
    #: exactly half is NOT refused.
    _kept(store, pid, "fact.ryan.home.heating", pages.K_FACT, pages.THOUGHT, at)
    _kept(store, pid, f"t{H.his_turn(store, 'heat pumps are great')}", pages.K_TURN,
          pages.TOLD, at)
    assert P.refusal(pages.load_page(store, pid)) == ""
    #: One more told row: three of five, the fact and the told COUNTED
    #: TOGETHER (the fact alone is one of five, the told two of five).
    _kept(store, pid, f"t{H.his_turn(store, 'mine is noisy at night')}", pages.K_TURN,
          pages.TOLD, at)
    held = pages.load_page(store, pid)
    assert P.refusal(held) == P.WHY_HIM
    script = Script(form=_form())
    out = asyncio.run(P.run(store, pid, ask=script, search=one_search))
    assert out == {"outcome": "refused", "page": pid, "why": P.WHY_HIM}
    assert script.calls == [] and P.want(store, at, fresh=True) == ""


# ------------------------------------------------------ (b) the reads filed


def test_a_web_read_on_a_subject_with_a_page_becomes_a_member_with_its_host(store) -> None:
    page = _page(store, HEAT, H.wall(store))
    searched = _read(store, "web_search", {"query": "heat pumps in a cold climate"})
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
    #: The host is on the ledger row (the truth), not only on the page view.
    filed = {r["ref"]: r for r in H.events(store, pages.EV_FILED)}
    assert filed[f"tool_calls:{searched}"]["hosts"] == got["hosts"]
    #: And it is a position's source, its read's words shown.
    rows = P.source_rows(store, pages.load_page(store, page["id"]))
    assert {r["ref"] for r in rows} == {f"tool_calls:{searched}", f"tool_calls:{fetched}"}
    assert P.want(store, at, fresh=True) == page["id"]
    #: A second night files nothing twice.
    H.run_pages(store, H.wall(store))
    assert [r["ref"] for r in H.events(store, pages.EV_FILED)].count(
        f"tool_calls:{searched}") == 1


def test_a_goal_finding_filed_by_the_night_keeps_its_host_on_the_row(store) -> None:
    #: THE ROOT CAUSE: route 1 handed `file` the finding's hosts already read
    #: off its URLs, and `file` read hosts only inside URLs, so it dropped them.
    page = _page(store, HEAT, H.wall(store))
    goal = H.goal(store, "read about heat pumps in the cold", subject=HEAT, at=H.wall(store))
    out = goals.record_lookup(store, goal["id"], {"run_id": "r-863", "found": [
        {"kind": "DETAIL", "text": ROW_A, "source": A_URL}]}, now=H.wall(store), by="test")
    key = goals.finding_key(goal["id"], int(out["finding"]))
    H.run_pages(store, H.wall(store))
    filed = {r["ref"]: r for r in H.events(store, pages.EV_FILED)}
    assert filed[key]["page"] == page["id"]
    assert filed[key].get("hosts") == ["energy.example.com"]


def test_reads_on_two_different_subjects_do_not_cross_file(store) -> None:
    at = H.wall(store)
    heat, bread = _page(store, HEAT, at), _page(store, BREAD, at)
    on_heat = _read(store, "web_search", {"query": "heat pumps defrost cycle"})
    on_bread = _read(store, "web_search", {"query": "sourdough bread starter hydration"})
    H.run_pages(store, H.wall(store))
    assert _member(store, heat["id"], f"tool_calls:{on_heat}") is not None
    assert _member(store, bread["id"], f"tool_calls:{on_bread}") is not None
    assert _member(store, heat["id"], f"tool_calls:{on_bread}") is None
    assert _member(store, bread["id"], f"tool_calls:{on_heat}") is None
    filed = [r["page"] for r in H.events(store, pages.EV_FILED)
             if str(r.get("ref")).startswith(pages.READ_PREFIX)]
    assert sorted(filed) == sorted([heat["id"], bread["id"]])


def test_a_read_with_no_matching_page_files_nowhere_and_mints_no_page(store) -> None:
    page = _page(store, HEAT, H.wall(store))
    on_heat = _read(store, "web_search", {"query": "heat pumps noise levels"})
    stray = _read(store, "web_search", {"query": "byzantine mosaic tesserae glass"})
    stray_fetch = _read(store, "web_fetch",
                        {"url": "https://www.delta.example.com/byzantine-mosaics"})
    before = {str(e.get(interests.ID_FIELD)) for e in
              interests.entries(interests.load(store), status=None)}
    H.run_pages(store, H.wall(store))
    #: The read beside it on a page subject IS filed (the path runs) ...
    assert _member(store, page["id"], f"tool_calls:{on_heat}") is not None
    #: ... and the stray reads are on no page and started none.
    refs = {r["ref"] for r in H.events(store, pages.EV_FILED)}
    assert f"tool_calls:{stray}" not in refs and f"tool_calls:{stray_fetch}" not in refs
    after = {str(e.get(interests.ID_FIELD)) for e in
             interests.entries(interests.load(store), status=None)}
    assert after == before
    assert not any("byzantine" in str(p.get("id")) for p in pages.all_pages(store))


def test_step_1_still_holds_no_row_naming_him(store) -> None:
    page = _page(store, HEAT, H.wall(store))
    _read(store, "web_search", {"query": "heat pumps cold climate performance"})
    _read(store, "web_fetch", {"url": "https://www.gamma.example.net/heat-pumps"})
    named = _read(store, "web_search", {"query": "heat pumps Ryan asked about for his house"})
    at = H.wall(store)
    H.run_pages(store, at)
    assert _member(store, page["id"], f"tool_calls:{named}") is not None
    #: A fact about him on the page too: under half, so the page is not refused.
    _kept(store, page["id"], "fact.ryan.home.heating", pages.K_FACT, pages.TOLD, at)
    script = Script(form=_form(), test={"arguments": [], "claim": _form()["claim"]})
    out = asyncio.run(P.run(store, page["id"], ask=script, search=one_search))
    assert out["outcome"] == P.HELD, out
    shown = script.user("position_form")
    assert "cold climate performance" in shown
    assert "Ryan" not in shown and "his house" not in shown
    assert all(len(c["messages"]) == 2 for c in script.calls)


# ---------------------------------------------------------------- the catch-up


def _catch_up() -> Any:
    import importlib.util
    import pathlib

    path = pathlib.Path(__file__).resolve().parents[2] / "tools" / "catch_up_863_file_hosts.py"
    spec = importlib.util.spec_from_file_location("catch_up_863_file_hosts", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _everything(store) -> tuple:
    import json

    return (json.dumps(store.query("state", order="key"), sort_keys=True, default=str),
            [r["id"] for r in store.query("ledger", order="id")])


def test_the_catch_up_files_by_the_same_rule_and_its_dry_run_writes_nothing(store) -> None:
    C = _catch_up()
    page = _page(store, HEAT, H.wall(store))
    on_heat = _read(store, "web_search", {"query": "heat pumps in deep cold"})
    _read(store, "web_search", {"query": "byzantine mosaic tesserae glass"})
    before = _everything(store)
    planned = C.plan(store)
    assert [(f["ref"], pid) for f, pid in planned["filings"]] == [
        (f"tool_calls:{on_heat}", page["id"])]
    assert planned["eligible_after_ab"] == [page["id"]]
    assert _everything(store) == before
    got = pages.file_reads(store, [f for f, _pid in planned["filings"]], now=H.wall(store))
    assert got == {"filed": 1, "no_page": 0}
    assert _member(store, page["id"], f"tool_calls:{on_heat}")["hosts"] == [
        "alpha.example.com", "beta.example.org"]
