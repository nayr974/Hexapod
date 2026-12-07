"""BRIEF 863: positions can form.

`docs/architecture/personality.md` section 7 and
`docs/research/reasoned-opinions-design-2026-12-02.md` sections 2 and 3; his
answer 2 there: the refusal "is about facts of him as a person, not about his
things". O1 formed none in four days because of two faults:

(a) THE REFUSAL IS BY SHARE: a page is refused only when more than half of its
    kept members are `fact.<him>.*` or told by him, counted together.
(b, this land) A HOST GIVEN AT FILING IS KEPT: `pages.file` read hosts only
    inside URLs, so the bare hosts route 1 gives a goal's finding were dropped.
And a page named for a speaker (a diarizer's tag, "someone") is refused.

The model is a scripted stub: no Tier A call. Every stamp is the store's own
(`H.wall`).
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from brain.store import Store

from mind import goals, interests, pages
from mind import position as P
from tests.rules import pages_harness as H

HEAT = "Heat pumps"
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


# --------------------------------------------------- the host kept at filing


def test_a_goal_finding_filed_by_the_night_keeps_its_host_on_the_row(store) -> None:
    #: THE ROOT CAUSE: route 1 handed `file` the finding's hosts already read
    #: off its URLs, and `file` read hosts only inside URLs, so it dropped them.
    page = _page(store, HEAT, H.wall(store))
    goal = H.goal(store, "read about heat pumps in the cold", subject=HEAT, at=H.wall(store))
    out = goals.record_lookup(store, goal["id"], {"run_id": "r-863", "found": [
        {"kind": "DETAIL", "text": ROW_A, "source": A_URL}]}, now=H.wall(store), by="test")
    key = goals.finding_key(goal["id"], int(out["finding"]))
    H.run_pages(store, H.wall(store))
    #: BRIEF 864: a finding keyed under a subject page's name is filed by its
    #: meaning, in the brain's leg (the verdict stubbed to that page).
    from brain.context import page_reads
    from mind.common import DEFAULT_TZ

    class _Gateway:
        ambient_hold = None

        async def embed(self, texts, **_kw):
            return [[1.0] + [0.0] * 383 for _t in texts]

        async def complete_json(self, request):
            return {"page": page["id"]}

    at = H.wall(store)
    asyncio.run(page_reads.file_reads(store, _Gateway(), target_date=H.day_of(at),
                                      now=H.night_now(at), tz=DEFAULT_TZ))
    filed = {r["ref"]: r for r in H.events(store, pages.EV_FILED)}
    assert filed[key]["page"] == page["id"]
    assert filed[key].get("hosts") == ["energy.example.com"]


def test_step_1_shows_a_sourced_row_naming_him_and_no_told_row(store) -> None:
    #: BRIEF 863c (decision 372): a row with a stored host is a source
    #: whatever its text says; what he told it is never one.
    page, at = _two_hosts(store)
    _finding(store, pages.load_page(store, page["id"]),
             "What Ryan said about heat pumps: his house runs cold in January.",
             "https://third.example.net/y", at=at)
    #: A fact about him on the page too: under half, so the page is not refused.
    _kept(store, page["id"], "fact.ryan.home.heating", pages.K_FACT, pages.TOLD, at)
    script = Script(form=_form(), test={"arguments": [], "claim": _form()["claim"]})
    out = asyncio.run(P.run(store, page["id"], ask=script, search=one_search))
    assert out["outcome"] == P.HELD, out
    shown = script.user("position_form")
    assert ROW_A in shown and ROW_B in shown and "January" in shown
    assert "fact.ryan" not in shown
    assert all(len(c["messages"]) == 2 for c in script.calls)


# ------------------------------------------------------------ a vague page


def test_a_page_named_for_a_speaker_is_refused(store) -> None:
    at = H.wall(store)
    for name in ("speaker_1", "someone"):
        page = _page(store, name, at)
        _finding(store, page, ROW_A, A_URL, at=at)
        _finding(store, pages.load_page(store, page["id"]), ROW_B, B_URL, at=at)
        held = pages.load_page(store, page["id"])
        assert P.refusal(held) != "", (name, held.get("name"))
        assert P.refusal(held) == P.WHY_VAGUE
    assert P.want(store, at, fresh=True) == ""



# ------------------------------------------- a page about him or its workings


def _sourced_page(store, name: str, at: float) -> dict:
    page = _page(store, name, at)
    _finding(store, page, ROW_A, A_URL, at=at)
    _finding(store, pages.load_page(store, page["id"]), ROW_B, B_URL, at=at)
    return pages.load_page(store, page["id"])


def test_a_page_about_him_or_its_own_workings_may_hold_a_view(store) -> None:
    """Decision 372 (his words on the two guards: "opinions about those two are
    fine"): a page named for him, calling him "he", or on the robot's own
    workings is eligible like any other; only the share rule, the speaker marks,
    no taste or told row as a source and two hosts hold (863c)."""
    at = H.wall(store)
    for name in ("thoughts about Ryan",
                 "whether the hard manager line he struggled with",
                 "the robot's internal reflection on the unread", "mofi records"):
        held = _sourced_page(store, name, at)
        assert P.refusal(held) == "", (name, P.refusal(held))
