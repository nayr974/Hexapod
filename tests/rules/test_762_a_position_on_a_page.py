"""BRIEF 762: a position on a page (landing O1 of the reasoned-opinions design).

`docs/research/reasoned-opinions-design-2026-12-02.md` (draft 2), sections 2,
3, 6 and 7 (O1's row). His words (2026-12-01): "it shouldn't mirror my
opinions it should reason out its own".

The model is a scripted stub (`Script`): NO Tier A call is made. Every rule
under test is the code's, applied to what the script says.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from brain.mind_loop import position_pass
from brain.store import Store

from mind import goals, interests, page_cards, pages
from mind import position as P
from tests.rules import pages_harness as H

SUBJECT = "Heat pumps"
A_URL = "https://www.energy.example.com/heat-pumps-cold"
B_URL = "https://research.example.org/cop-study"
C_URL = "https://energy.example.com/another"
ROW_A = "Air-source heat pumps keep a COP above two at minus fifteen."
ROW_B = "A field study measured lower bills after a heat pump replaced oil."
ROW_HIM = "What Ryan said about heat pumps: his house runs cold in January."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-762.db") as handle:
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
    """The two calls, scripted by schema name; every call kept."""

    def __init__(self, form: Any = None, test: Any = None) -> None:
        self.replies = {"position_form": form, "position_test": test}
        self.calls: list[dict[str, Any]] = []

    async def __call__(self, messages, schema, *, schema_name, consumer, max_tokens):
        self.calls.append({"messages": list(messages), "schema": schema,
                           "name": schema_name, "consumer": consumer})
        got = self.replies[schema_name]
        if isinstance(got, BaseException):
            raise got
        return got

    def user(self, name: str) -> str:
        return next(c["messages"][1]["content"] for c in self.calls if c["name"] == name)


async def no_search(query: str) -> list[dict[str, str]]:
    return [{"text": "Critics say heat pumps struggle in deep cold.",
             "url": "https://critic.example.net/x"}]


def _page(store, at: float) -> dict:
    seed = H.his_turn(store, "tell me about heat pumps")
    state = interests.load(store)
    interests.touch(state, SUBJECT, source=interests.SOURCE_THEME, ref=f"turn:{seed}", now=at)
    interests.assign_ids(state)
    interests.save(store, state, now=at)
    entry = interests.find(interests.load(store), SUBJECT)
    page = pages.empty_page(entry[interests.ID_FIELD], name=SUBJECT)
    pages.save_page(store, page, now=at)
    return page


def _finding(store, page: dict, text: str, url: str, *, at: float, subject: str = SUBJECT
             ) -> str:
    goal = H.goal(store, f"read about {text[:20]}", subject=subject, at=at)
    out = goals.record_lookup(store, goal["id"], {"run_id": "r-762", "found": [
        {"kind": "DETAIL", "text": text, "source": url}]}, now=at, by="test")
    assert out["advanced"], out
    key = goals.finding_key(goal["id"], int(out["finding"]))
    assert pages.file(store, page, key, kind=pages.K_FINDING, via=pages.VIA_KEY,
                      standing=pages.FOUND, now=at, text=text)
    pages.save_page(store, page, now=at)
    return key


def _turn(store, page: dict, text: str, *, at: float) -> str:
    tid = H.his_turn(store, text)
    assert pages.file(store, page, f"t{tid}", kind=pages.K_TURN, via=pages.VIA_MATCHED,
                      standing=pages.TOLD, now=at)
    pages.save_page(store, page, now=at)
    return f"t{tid}"


def _form(claim: str = "I think heat pumps are worth it in a cold climate.",
          refs=(("r1",), ("r2",))) -> dict:
    return {"verdict": P.A_VIEW, "claim": claim,
            "reasons": [{"text": "they keep working in deep cold", "refs": list(refs[0])},
                        {"text": "the bills came down", "refs": list(refs[1])}],
            "against": {"text": "critics say they struggle; the measured COP says not",
                        "refs": ["s1"]},
            "would_change": "a study of real bills at minus twenty-five"}


def _run(store, pid: str, script: Script, **kw) -> dict:
    return asyncio.run(P.run(store, pid, ask=script, search=no_search, **kw))


def _two_hosts(store) -> tuple[dict, float]:
    at = H.wall(store)
    page = _page(store, at)
    _finding(store, page, ROW_A, A_URL, at=at)
    _finding(store, page, ROW_B, B_URL, at=at)
    return pages.load_page(store, page["id"]), at


# ------------------------------------------------------------ the filing


def test_the_host_is_stored_when_a_row_is_filed(store) -> None:
    page, _ = _two_hosts(store)
    filed = [r for r in H.events(store, pages.EV_FILED) if r.get("kind") == pages.K_FINDING]
    assert [r.get("hosts") for r in filed] == [["energy.example.com"],
                                              ["research.example.org"]]
    rebuilt, _ = pages.membership(pages.series(store))
    assert sorted(m.get("hosts")[0] for m in rebuilt[page["id"]].values()
                  if m.get("kind") == pages.K_FINDING) == ["energy.example.com",
                                                          "research.example.org"]


# -------------------------------------------------------------- step 1


def test_two_hosts_yield_a_position_citing_both(store) -> None:
    page, _ = _two_hosts(store)
    script = Script(form=_form())
    out = _run(store, page["id"], script)
    held = pages.load_page(store, page["id"])[P.FIELD]
    assert out["outcome"] == P.HELD, out
    assert sorted(held["hosts"]) == ["energy.example.com", "research.example.org"]
    cited = {ref for r in held["reasons"] for ref in r["refs"]}
    assert len(cited) == 2 and all(ref.startswith("mind.goals.finding:") for ref in cited)
    assert held["against"]["sources"] == ["https://critic.example.net/x"]
    #: No arguments of his on the page: held with no second call.
    assert [c["name"] for c in script.calls] == ["position_form"]
    assert [r["what"] for r in H.events(store, pages.EV_POSITION)] == ["formed", "tested"]


def test_one_host_yields_none_and_spends_no_call(store) -> None:
    at = H.wall(store)
    page = _page(store, at)
    _finding(store, page, ROW_A, A_URL, at=at)
    _finding(store, page, ROW_B, C_URL, at=at)
    script = Script(form=_form())
    out = _run(store, page["id"], script)
    assert out["outcome"] == "none" and out["why"] == P.WHY_ONE_HOST, out
    assert script.calls == []
    assert pages.load_page(store, page["id"]).get(P.FIELD) is None


def test_reasons_on_one_host_are_refused(store) -> None:
    page, _ = _two_hosts(store)
    out = _run(store, page["id"], Script(form=_form(refs=(("r1",), ("r1",)))))
    assert out["why"] == P.WHY_ONE_HOST, out
    assert pages.load_page(store, page["id"]).get(P.FIELD) is None


def test_a_sourced_row_naming_him_is_shown_and_his_words_are_no_reason(store) -> None:
    #: BRIEF 863c (decision 372): a row filed with a host is a source
    #: whatever its text says; was dropped before counting (863c's page).
    page, at = _two_hosts(store)
    page = pages.load_page(store, page["id"])
    _finding(store, page, ROW_HIM, "https://third.example.net/y", at=at,
             subject="Ryan's house")
    script = Script(form=_form())
    _run(store, page["id"], script)
    shown = script.user("position_form")
    assert ROW_A in shown and ROW_B in shown and "January" in shown
    assert "is not a reason and may not be cited as one" in P.FORM_SYSTEM
    #: Neither call is given a head or a tool: two messages. BRIEF 865: the
    #: system message ends with the call's own rules (the soul and what it
    #: cares about come first).
    assert all(len(c["messages"]) == 2 for c in script.calls)
    assert script.calls[0]["messages"][0]["content"].endswith(P.FORM_SYSTEM)


def test_a_taste_is_never_a_source(store) -> None:
    page, at = _two_hosts(store)
    page = pages.load_page(store, page["id"])
    assert pages.file(store, page, "mind.opinions:coffee", kind=pages.K_NOTE,
                      via=pages.VIA_KEY, standing=pages.FOUND, now=at,
                      text="I like strong coffee", hosts=["https://taste.example.net/z"])
    pages.save_page(store, page, now=at)
    rows = P.source_rows(store, pages.load_page(store, page["id"]))
    assert [r["ref"] for r in rows if "opinions" in r["ref"]] == []
    assert all("coffee" not in r["text"] for r in rows)


def test_step_1_is_stored_untested_when_step_2_is_cancelled(store) -> None:
    page, at = _two_hosts(store)
    _turn(store, pages.load_page(store, page["id"]), "they are noisy so not worth it", at=at)
    script = Script(form=_form(), test=asyncio.CancelledError())
    with pytest.raises(asyncio.CancelledError):
        _run(store, page["id"], script)
    held = pages.load_page(store, page["id"])[P.FIELD]
    assert held["state"] == P.UNTESTED
    assert held["claim"] == _form()["claim"]
    #: The next want finishes the test; it is never spoken meanwhile.
    assert P.want(store, at, fresh=True) == page["id"]
    assert P.recall_lines(pages.load_page(store, page["id"])) == []


def test_a_factual_page_yields_no_row(store) -> None:
    page, at = _two_hosts(store)
    out = _run(store, page["id"], Script(form={**_form(), "verdict": P.A_FACT}))
    assert out == {"outcome": "none", "page": page["id"], "why": P.A_FACT}
    assert pages.load_page(store, page["id"]).get(P.FIELD) is None
    assert [r.get("position") for r in H.events(store, pages.EV_POSITION)] == [None]
    #: Not wanted again until a host it has not seen arrives.
    assert P.want(store, at, fresh=True) == ""


def test_a_page_mostly_facts_about_him_is_refused(store) -> None:
    #: BRIEF 863 (a): by share, not by any one fact (that page is eligible:
    #: `test_863_positions_can_form`).
    page, at = _two_hosts(store)
    page = pages.load_page(store, page["id"])
    for ref in ("fact.ryan.diet.no-meat", "fact.ryan.diet.no-dairy", "fact.ryan.home.cold"):
        assert pages.file(store, page, ref, kind=pages.K_FACT,
                          via=pages.VIA_KEY, standing=pages.THOUGHT, now=at)
    pages.save_page(store, page, now=at)
    script = Script(form=_form())
    out = _run(store, page["id"], script)
    assert out["outcome"] == "refused" and out["why"] == P.WHY_HIM
    assert script.calls == [] and P.want(store, at, fresh=True) == ""


def test_a_page_mostly_told_is_refused(store) -> None:
    page, at = _two_hosts(store)
    page = pages.load_page(store, page["id"])
    for n in range(3):
        _turn(store, page, f"heat pumps are great, point {n}", at=at)
        page = pages.load_page(store, page["id"])
    assert pages.keep(store, page, next(m["ref"] for m in pages.members(page)
                                        if m["kind"] == pages.K_TURN), now=at)
    for m in pages.members(page):
        if m["kind"] == pages.K_TURN:
            pages.keep(store, page, m["ref"], now=at)
    pages.save_page(store, page, now=at)
    assert P.refusal(pages.load_page(store, page["id"])) == P.WHY_HIM


# -------------------------------------------------------------- step 2


def test_step_2_is_unattributed_and_the_turn_ids_are_attached_in_code(store) -> None:
    page, at = _two_hosts(store)
    tid = _turn(store, pages.load_page(store, page["id"]), "they are too noisy", at=at)
    test = {"arguments": [{"n": 1, "verdict": P.OUTWEIGHED, "defeats": 0, "stands": 1,
                           "evidence": [], "why": "noise is a model's, not the kind's"}],
            "claim": _form()["claim"]}
    script = Script(form=_form(), test=test)
    out = _run(store, page["id"], script)
    assert out["outcome"] == P.HELD
    shown = script.user("position_test")
    assert "they are too noisy" in shown
    assert tid not in shown and "Ryan" not in shown and " he " not in shown
    held = pages.load_page(store, page["id"])[P.FIELD]
    assert held["offered"] == [{"turn": tid, "verdict": P.OUTWEIGHED, "stands": 1,
                                "why": "noise is a model's, not the kind's"}]


def test_moved_is_refused_without_a_defeated_reason_or_a_newer_row(store) -> None:
    page, at = _two_hosts(store)
    _turn(store, pages.load_page(store, page["id"]), "they fail below minus twenty", at=at)
    moved = {"arguments": [{"n": 1, "verdict": P.MOVED, "defeats": 1, "stands": 0,
                            "evidence": [], "why": "fair point"}],
             "claim": "I think heat pumps are not worth it."}
    out = _run(store, page["id"], Script(form=_form(), test=moved))
    held = pages.load_page(store, page["id"])[P.FIELD]
    assert out["outcome"] == P.HELD
    assert held["claim"] == _form()["claim"] and held["history"] == []
    assert held["offered"][0]["refused"] == P.WHY_NO_EFFORT
    no_reason = P.read_test({**moved, "arguments": [{**moved["arguments"][0],
                                                     "defeats": 0, "evidence": ["n1"]}]},
                            held, [{"token": "a1", "ref": "t1", "text": "x"}],
                            [{"token": "n1"}])
    assert no_reason[0][0]["refused"] == P.WHY_NO_DEFEAT and no_reason[1] == P.HELD


def test_moved_with_a_newer_row_revises_and_keeps_the_old_claim(store) -> None:
    position = {"claim": "old view", "reasons": [{"text": "a", "refs": ["x"]},
                                                 {"text": "b", "refs": ["y"]}]}
    reply = {"arguments": [{"n": 1, "verdict": P.MOVED, "defeats": 2, "stands": 0,
                            "evidence": ["n1"], "why": "the new study"}], "claim": "new view"}
    offered, state, claim = P.read_test(reply, position,
                                        [{"token": "a1", "ref": "t9", "text": "x"}],
                                        [{"token": "n1"}])
    assert (state, claim) == (P.REVISED, "new view")
    assert offered == [{"turn": "t9", "verdict": P.MOVED, "why": "the new study",
                        "defeats": 2, "evidence": ["n1"]}]


# ------------------------------------------------------- the want, the price


def test_one_position_want_at_a_time_and_its_own_rows_arm_nothing(store) -> None:
    page, at = _two_hosts(store)
    other = _page_named(store, "Solar panels", at)
    _finding(store, other, "Panels pay back in nine years here.", "https://a.example.ca/p", at=at)
    _finding(store, pages.load_page(store, other["id"]), "Prices fell by half.",
             "https://b.example.io/q", at=at)
    wanted = P.want(store, at, fresh=True)
    assert wanted in (page["id"], other["id"])
    P._RUNNING.add("someone")
    assert P.want(store, at, fresh=True) == ""
    assert position_pass.want_keys(store, at) == []
    P._RUNNING.clear()
    P.forget_want()
    dirty = pages.load_page(store, wanted).get("dirty")
    _run(store, wanted, Script(form=_form()))
    after = pages.load_page(store, wanted)
    assert after.get("dirty") == dirty
    left = P.want(store, at, fresh=True)
    assert left and left != wanted
    assert position_pass.want_keys(store, at + 1.0) == [f"{P.WANT_KIND}:{left}"]


def _page_named(store, name: str, at: float) -> dict:
    seed = H.his_turn(store, f"tell me about {name}")
    state = interests.load(store)
    interests.touch(state, name, source=interests.SOURCE_THEME, ref=f"turn:{seed}", now=at)
    interests.assign_ids(state)
    interests.save(store, state, now=at)
    entry = interests.find(interests.load(store), name)
    page = pages.empty_page(entry[interests.ID_FIELD], name=name)
    pages.save_page(store, page, now=at)
    return page


# ---------------------------------------------------- where it is read


def test_the_card_never_shows_it_and_recall_returns_it_apart(store) -> None:
    page, _ = _two_hosts(store)
    _run(store, page["id"], Script(form=_form()))
    held = pages.load_page(store, page["id"])
    held["card_at"] = held.get("ts")
    assert all(_form()["claim"] not in line for line in page_cards.render_card(held))
    got = H.call(store, "recall_memory", {"about": SUBJECT})
    assert got["ok"], got
    assert got["position"][0].endswith(_form()["claim"])
    assert all(_form()["claim"] not in line for line in got["memories"])


def test_the_console_page_view_carries_it(store) -> None:
    from brain.console import pages_views

    page, _ = _two_hosts(store)
    _run(store, page["id"], Script(form=_form()))
    view = pages_views.page(store, page["id"])
    shown = view["position"]["position"]
    assert shown["claim"] == _form()["claim"] and shown["state"] == P.HELD
    assert all(row["line"] for r in shown["reasons"] for row in r["rows"])
    assert any(r.get("event") == pages.EV_POSITION for r in view["series"])


# ------------------------------------------------------------ the launcher


class _Gateway:
    def __init__(self) -> None:
        self.requests: list[Any] = []

    async def complete_json(self, req):
        self.requests.append(req)
        return {"verdict": P.A_FACT, "claim": "", "reasons": [],
                "against": {"text": "", "refs": []}, "would_change": ""}


def test_the_launcher_asks_tier_a_with_two_messages_and_no_tool(store) -> None:
    page, at = _two_hosts(store)
    gateway = _Gateway()
    searched: list[tuple[str, dict]] = []

    async def tool(name, args):
        searched.append((name, args))
        return {"ok": True, "text": "Text from the web\n- Cold: they struggle "
                                     "[https://critic.example.net/x]"}

    class Mind:
        pass

    mind = Mind()
    mind.gateway, mind.music_tool = gateway, tool

    class Inner:
        pass

    inner = Inner()
    inner.store, inner.mind = store, mind
    got, goal = asyncio.run(position_pass.held_position(
        inner, at, ["goal_step:x", f"{P.WANT_KIND}:{page['id']}"]))
    assert got is not None and got["trigger"] == P.WANT_KIND and goal == ""
    (req,) = gateway.requests
    assert req.tier == "a" and len(req.messages) == 2 and req.prefix_id is None
    assert not getattr(req, "tools", None)
    assert req.messages[0]["content"].endswith(P.FORM_SYSTEM)
    assert "critic.example.net" in req.messages[1]["content"]
    assert searched == [("web_search", {"query": P.opposing_query(page),
                                        "max_results": P.HITS_MAX})]


def test_held_wants_carries_the_position_want(store) -> None:
    from brain.mind_loop.inner_life import held_wants

    page, at = _two_hosts(store)
    held_wants(store, at, session=H.SESSION)
    P.wait_refresh()
    keys = [k for k, _v in held_wants(store, at, session=H.SESSION)]
    assert f"{P.WANT_KIND}:{page['id']}" in keys


def test_the_want_reads_no_page_on_the_loop_inside_the_ticks_read_ahead(store) -> None:
    """`held_wants` runs inside the social moment's tick (`moment.
    _mull_candidates`), on the loop inside the read-ahead's `serving()`. RED
    on 51386dba4: `want` read every page row there (`pages.all_pages`), a
    `ReadOnTheLoop` that test_557's whole tick also met. Now the tick reads
    nothing and the pages are read on a worker thread."""
    from brain.store import read_ahead as ra

    page, at = _two_hosts(store)
    ahead = ra.ReadAhead(store)

    async def tick() -> list[str]:
        with ahead.serving():
            return position_pass.want_keys(ahead, at)

    ra.LOOP_READS.clear()
    assert asyncio.run(tick()) == []
    assert ra.LOOP_READS == [], ra.LOOP_READS
    P.wait_refresh()
    assert asyncio.run(tick()) == [f"{P.WANT_KIND}:{page['id']}"]
    assert ra.LOOP_READS == [], ra.LOOP_READS
