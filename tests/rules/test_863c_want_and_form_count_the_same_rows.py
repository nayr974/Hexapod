"""BRIEF 863c: the want and the form step count the SAME rows.

`docs/architecture/personality.md` section 7 (audit row 7.2), the
reasoned-opinions design sections 2 and 3, decision 372 ("opinions about
those two are fine"). At 04:54:57Z 12-07 the want armed on the hard-manager
page (four hosts) and step 1 wrote "its sources rest on fewer than two
hosts", hosts [], because `source_rows` dropped every row whose text named
him before counting. Now ONE function (`position.sources`) decides a page's
sources for both, and a row carrying a stored host is a source whatever its
text says, his name included; a told row, a hostless row and a taste are not.

The model is a scripted stub: no Tier A call. Every stamp is the store's own
(`H.wall`).
"""

from __future__ import annotations

import asyncio
import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest
from brain.store import Store
from mind.common import iso

from mind import goals, interests, pages
from mind import position as P
from tests.rules import pages_harness as H

HARD = "whether the hard manager line he struggled with"
ROW_HE = "He said a hard line from a manager drives good staff out within a year."
ROW_RYAN = "Ryan's question: a survey found firm managers earn more trust over time."
ROW_RYAN_2 = "Asked for Ryan: exit interviews name a manager's tone more than pay."
ROW_A = "Air-source heat pumps keep a COP above two at minus fifteen."
ROW_B = "A field study measured lower bills after a heat pump replaced oil."
TOLD_VIEW = "I think heat pumps are a scam sold to people who never run the numbers."
TOOL = Path(__file__).resolve().parents[2] / "tools" / "catch_up_863c_rearm.py"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-863c.db") as handle:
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

    def call(self, name: str) -> list[dict[str, str]]:
        return next(c["messages"] for c in self.calls if c["name"] == name)


async def one_search(query: str) -> list[dict[str, str]]:
    return [{"text": "Some say a firm hand keeps a team on track.",
             "url": "https://critic.example.net/x"}]


def _form() -> dict:
    return {"verdict": P.A_VIEW, "claim": "I think a hard line costs a manager good people.",
            "reasons": [{"text": "staff leave within a year", "refs": ["r1"]},
                        {"text": "tone outweighs pay at exit", "refs": ["r2"]}],
            "against": {"text": "a firm hand keeps focus; the exits say otherwise",
                        "refs": ["s1"]},
            "would_change": "a study where firm managers kept staff longer"}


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


def _finding(store, pid: str, text: str, url: str, *, at: float, subject: str) -> str:
    goal = H.goal(store, f"read about {text[:20]}", subject=subject, at=at)
    out = goals.record_lookup(store, goal["id"], {"run_id": "r-863c", "found": [
        {"kind": "DETAIL", "text": text, "source": url}]}, now=at, by="test")
    key = goals.finding_key(goal["id"], int(out["finding"]))
    page = pages.load_page(store, pid)
    assert pages.file(store, page, key, kind=pages.K_FINDING, via=pages.VIA_KEY,
                      standing=pages.FOUND, now=at, text=text)
    pages.save_page(store, page, now=at)
    return key


def _filed(store, pid: str, ref: str, *, kind: str, standing: str, at: float,
           text: str = "", hosts: Any = None) -> None:
    page = pages.load_page(store, pid)
    assert pages.file(store, page, ref, kind=kind, via=pages.VIA_KEY, standing=standing,
                      now=at, text=text, hosts=hosts)
    pages.save_page(store, page, now=at)


def _told(store, pid: str, text: str, at: float) -> str:
    tid = f"t{H.his_turn(store, text)}"
    _filed(store, pid, tid, kind=pages.K_TURN, standing=pages.TOLD, at=at)
    return tid


def _hard_manager(store, at: float) -> str:
    """The 12-07 page: rows filed with hosts, each naming him."""
    pid = _page(store, HARD, at)["id"]
    _finding(store, pid, ROW_HE, "https://www.hbr.example.org/hard-line", at=at, subject=HARD)
    _finding(store, pid, ROW_RYAN, "https://survey.example.com/trust", at=at, subject=HARD)
    _finding(store, pid, ROW_RYAN_2, "https://exits.example.net/tone", at=at, subject=HARD)
    return pid


# ------------------------------------------------------------- the 12-07 page


def test_the_hard_manager_page_arms_and_forms(store) -> None:
    at = H.wall(store)
    pid = _hard_manager(store, at)
    assert P.want(store, at, fresh=True) == pid
    script = Script(form=_form(), test={"arguments": [], "claim": _form()["claim"]})
    out = asyncio.run(P.run(store, pid, ask=script, search=one_search))
    assert out["outcome"] == P.HELD, out
    held = pages.load_page(store, pid)[P.FIELD]
    assert held["state"] == P.HELD and len(held["hosts"]) == 2
    system, user = (m["content"] for m in script.call("position_form"))
    assert ROW_HE in user and ROW_RYAN in user
    #: What keeps the view its own: what a row reports him saying or
    #: thinking is no reason, and no row is attributed to him.
    assert ("is not a reason and may not be cited as one" in system
            and "sources themselves report" in system)


def test_a_page_whose_only_sources_name_him_forms(store) -> None:
    at = H.wall(store)
    pid = _page(store, "managers and trust", at)["id"]
    _finding(store, pid, ROW_RYAN, "https://survey.example.com/trust", at=at,
             subject="managers and trust")
    _finding(store, pid, ROW_RYAN_2, "https://exits.example.net/tone", at=at,
             subject="managers and trust")
    assert P.want(store, at, fresh=True) == pid
    script = Script(form=_form(), test={"arguments": [], "claim": _form()["claim"]})
    out = asyncio.run(P.run(store, pid, ask=script, search=one_search))
    assert out["outcome"] == P.HELD, out


def test_a_told_row_with_his_view_is_not_a_source(store) -> None:
    at = H.wall(store)
    pid = _page(store, "Heat pumps", at)["id"]
    _finding(store, pid, ROW_A, "https://www.energy.example.com/a", at=at, subject="Heat pumps")
    _finding(store, pid, ROW_B, "https://research.example.org/b", at=at, subject="Heat pumps")
    tid = _told(store, pid, TOLD_VIEW, at)
    #: A kept note it found with no host: never a source either.
    _filed(store, pid, "note:no-host", kind=pages.K_NOTE, standing=pages.FOUND, at=at,
           text="heat pumps hum at night")
    page = pages.load_page(store, pid)
    legacy = P.legacy_hosts(store)
    refs = [m["ref"] for m in P.sources(page, legacy)]
    assert tid not in refs and "note:no-host" not in refs and len(refs) == 2
    script = Script(form={**_form(), "verdict": P.TOO_THIN})
    asyncio.run(P.run(store, pid, ask=script, search=one_search))
    shown = script.call("position_form")[1]["content"]
    assert "scam" not in shown and "hum at night" not in shown
    assert ROW_A in shown and ROW_B in shown


# --------------------------------------------------- want and form, one count


def test_want_and_form_count_the_same_hosts_on_every_page(store) -> None:
    at = H.wall(store)
    mixed = {}
    mixed["hard"] = _hard_manager(store, at)
    pid = _page(store, "Heat pumps", at)["id"]
    _finding(store, pid, ROW_A, "https://www.energy.example.com/a", at=at, subject="Heat pumps")
    _finding(store, pid, ROW_B, "https://research.example.org/b", at=at, subject="Heat pumps")
    mixed["plain"] = pid
    pid = _page(store, "tea", at)["id"]
    _finding(store, pid, "Green tea holds less caffeine than coffee.",
             "https://tea.example.org/a", at=at, subject="tea")
    _finding(store, pid, "He said oolong is the best tea.", "https://leaf.example.com/b",
             at=at, subject="tea")
    _filed(store, pid, "mind.opinions:tea", kind=pages.K_NOTE, standing=pages.FOUND, at=at,
           text="I like oolong", hosts=["taste.example.net"])
    _told(store, pid, "tea is better than coffee", at)
    mixed["one-him"] = pid
    pid = _page(store, "chess openings", at)["id"]
    _finding(store, pid, "The Sicilian scores well for black.", "https://chess.example.org/s",
             at=at, subject="chess openings")
    _filed(store, pid, "mind.opinions:chess", kind=pages.K_NOTE, standing=pages.FOUND, at=at,
           text="I like the Sicilian", hosts=["taste.example.net"])
    mixed["one-host"] = pid

    legacy = P.legacy_hosts(store)
    for name, page_id in mixed.items():
        page = pages.load_page(store, page_id)
        wanted = P.eligible(page, legacy)
        script = Script(form={**_form(), "verdict": P.TOO_THIN})
        out = asyncio.run(P.run(store, page_id, ask=script, search=one_search))
        formed = pages.load_page(store, page_id)[P.TRIED_FIELD]["hosts"]
        if wanted:
            #: Armed: step 1 gates on the same hosts and reaches the call.
            assert sorted(wanted) == sorted(formed), (name, wanted, formed)
            assert out["why"] == P.TOO_THIN and script.calls, (name, out)
        else:
            assert len(formed) < P.HOSTS_MIN and script.calls == [], (name, formed)
    assert {n for n, pid in mixed.items()
            if P.eligible(pages.load_page(store, pid), legacy) or
            len(pages.load_page(store, pid)[P.TRIED_FIELD]["hosts"]) >= P.HOSTS_MIN} \
        == {"hard", "plain", "one-him"}


# --------------------------------------------------------------- the re-arm


def _tool():
    spec = importlib.util.spec_from_file_location("catch_up_863c_rearm", TOOL)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_the_rearm_clears_only_a_one_host_mark_since_863_and_deletes_nothing(
        store, monkeypatch) -> None:
    tool = _tool()
    at = H.wall(store)
    since = at - 60.0
    spent = _hard_manager(store, at)
    #: The old filter's mark, written after `since`, as the pass wrote it.
    P.record(store, spent, now=at, what="none",
             tried={"why": P.WHY_ONE_HOST, "hosts": [], "ts": iso(at)})
    older = _page(store, "older", at)["id"]
    P.record(store, older, now=at, what="none",
             tried={"why": P.WHY_ONE_HOST, "hosts": [], "ts": iso(since - 1.0)})
    fact = _page(store, "a fact", at)["id"]
    P.record(store, fact, now=at, what="none",
             tried={"why": P.A_FACT, "hosts": ["a.example", "b.example"], "ts": iso(at)})
    #: An old mark's hosts ([]) never cover the shared count, so the want
    #: alone would come back to it; the re-arm puts the why on the ledger.
    assert [r["page"] for r in tool.spent(store, since)] == [spent]
    members = len(pages.members(pages.load_page(store, spent)))
    ledger = len(store.query("ledger", order="id"))

    with pytest.raises(SystemExit):
        tool.rearm_all(store, expect=2, since=since, now=at)
    assert pages.load_page(store, spent)[P.TRIED_FIELD] is not None
    out = tool.rearm_all(store, expect=1, since=since, now=at)
    assert out == {"rearmed": [spent]}

    page = pages.load_page(store, spent)
    assert page[P.TRIED_FIELD] is None and len(pages.members(page)) == members
    assert pages.load_page(store, older)[P.TRIED_FIELD]["why"] == P.WHY_ONE_HOST
    assert pages.load_page(store, fact)[P.TRIED_FIELD]["why"] == P.A_FACT
    assert len(store.query("ledger", order="id")) == ledger + 1
    row = H.events(store, pages.EV_POSITION)[-1]
    assert row["what"] == "rearmed" and row["page"] == spent and "863c" in row["why"]
    assert row["cleared"]["why"] == P.WHY_ONE_HOST
    P.forget_want()
    assert P.want(store, at, fresh=True) == spent
    assert tool.spent(store, since) == []

    monkeypatch.setattr(tool, "brain_active", lambda: "active")
    with pytest.raises(SystemExit, match="refused"):
        tool.apply("unused.db", expect=0, since=since, now=at)
