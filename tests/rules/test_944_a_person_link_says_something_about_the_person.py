"""BRIEF 944 (decision 394; serves section 7.2): that two pages concern the
same person is not a connection between their subjects.

The link judgement (935b's: the pair judge, `page_links.judge_messages`, and
the writer's rulings, `page_links.ruling_lines`) is told so IN GENERAL TERMS,
for any person's page and not his by name: a link to a person's page is kept
only when its ground says something about the PERSON beyond the thing being
theirs or done by them (what they are like, what they want, a relation to
someone, a standing fact about them). The judge names which in `about`, and
a keep whose `about` is "only that it is theirs" (or names nothing) is not
kept. A pair with no person's page is judged exactly as before: the same
system words, the same schema, the same verdict.

The tools: `tools/replay_944_bar.py` (the bar's items through the new
judgement, read-only, a bench session) and `tools/catch_up_944_person_links.py`
(the held links touching a person's page judged again: a dry run, and
`--apply` withdrawing by row, refused while the brain is active, idempotent).

Stub engine; no model, no live store.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from brain.store import Store
from mind.common import iso
from mind.position import REPLY_CHARS_PER_TOKEN, REPLY_INDENT, cap_of

from mind import interests, page_links, pages
from tests.rules import pages_harness as H

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-944.db") as handle:
        yield handle


def _tools():
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import catch_up_944_person_links as P
        import replay_944_bar as R
    finally:
        sys.path.remove(str(ROOT / "tools"))
    return P, R


class Stub:
    """The gateway's `complete_json`, scripted by the prompt's text."""

    def __init__(self, answer) -> None:
        self.answer, self.requests = answer, []

    async def complete_json(self, req: Any) -> dict:
        self.requests.append(req)
        return self.answer(req.messages[-1]["content"])


def _person(pid: str, name: str) -> dict:
    return pages.empty_page(pid, name=name, kind=interests.KIND_PERSON)


def _ground(a: dict, b: dict, text: str) -> list[dict]:
    return [{"token": "g1", "ref": "t1", "on": [a["id"], b["id"]], "rollup": False,
             "text": text}]


ONLY_THEIRS = {"keep": True, "why": "it is hers", "refs": ["g1"],
               "about": "no more than theirs, done or said by them"}
WHAT_LIKE = {"keep": True, "why": "she is patient when she teaches", "refs": ["g1"],
             "about": "a preference or habit"}
#: 935b's pair judgement, as it stood at 912ef507: a pair with no person's
#: page is told exactly these bytes (944b (a)).
JUDGE_SYSTEM_935B = (
    "You keep the topic pages of a robot's memory. Rule on one question: do the two "
    "pages' subjects connect, so that one would naturally lead to the other? Keep the "
    "pair only if the subjects connect, naming the connection in one short clause and "
    "citing in refs the ground shown below that supports it (a day's digest is not "
    "support). Rule: a shared surface word, a hub page or a third subject in the ground "
    "is not a connection. Otherwise refuse it (keep false). Reply as JSON.")
RULING_HEADER_935B = (
    "Proposed links to other pages of mine. Rule on each in `links`: do this page's "
    "subject and the other page's subject connect, so that one would naturally lead to "
    "the other? Keep it only if the subjects connect, naming the connection in one short "
    "clause and citing in refs the row shown above that supports it (a day's digest is "
    "not support); otherwise refuse it. Rule: a shared surface word, a hub page or a "
    "third subject in the row is not a connection:")


def test_a_person_link_whose_ground_is_only_that_it_is_theirs_is_not_kept() -> None:
    allison, chess = _person("allison", "Allison"), pages.empty_page("chess", name="Chess")
    grounds = _ground(allison, chess, "Allison's chess set is on the shelf")
    assert ONLY_THEIRS["about"] == page_links.ABOUT_ONLY_THEIRS
    ok, why, _ = page_links.judge_verdict(ONLY_THEIRS, allison, chess, grounds)
    assert ok is False and "theirs" in why
    #: 944b: the drop side is narrow: a keep naming no `about` is not dropped.
    bare = {k: v for k, v in ONLY_THEIRS.items() if k != "about"}
    assert page_links.judge_verdict(bare, chess, allison, grounds)[0] is True
    #: His page, by its id, is a person's page like any other.
    him = pages.empty_page(pages.PRIMARY, name="Ryan")
    assert page_links.judge_verdict(ONLY_THEIRS, him, chess, grounds)[0] is False


def test_a_person_link_whose_ground_says_what_the_person_is_like_is_kept() -> None:
    allison, chess = _person("allison", "Allison"), pages.empty_page("chess", name="Chess")
    grounds = _ground(allison, chess, "Allison is patient when she teaches me chess")
    ok, why, refs = page_links.judge_verdict(WHAT_LIKE, allison, chess, grounds)
    assert ok is True and why == WHAT_LIKE["why"] and refs == ["t1"]
    #: 944b: the first bar dropped "Allison is a housemate" as only hers.
    house = {**WHAT_LIKE, "why": "Allison is his housemate", "about": "a relation"}
    assert page_links.judge_verdict(house, allison, chess, grounds)[0] is True
    for about in page_links.PERSON_ABOUT[:-1]:
        assert page_links.judge_verdict({**WHAT_LIKE, "about": about}, allison, chess,
                                        grounds)[0] is True, about


def test_the_person_rule_names_the_keep_side_concretely_and_the_drop_side_narrowly() -> None:
    rule = page_links.JUDGE_PERSON_RULE
    for words in ("KEPT when its ground tells something about the person",
                  "a relation (a housemate, a coworker, a friend)", "a preference or habit",
                  "a standing fact", "a want",
                  "DROPPED only when the ground says no more than that the thing is theirs, "
                  "was done by them, or was said by them"):
        assert words in rule, words
    assert "beyond" not in rule and "beyond" not in page_links.RULING_PERSON_RULE


def test_the_person_rule_is_told_in_general_terms_on_a_person_pair_only() -> None:
    allison, chess = _person("allison", "Allison"), pages.empty_page("chess", name="Chess")
    msgs = page_links.judge_messages(allison, chess, _ground(allison, chess, "x"))
    system = msgs[0]["content"]
    assert system.startswith(page_links.JUDGE_SYSTEM.removesuffix(" Reply as JSON."))
    assert page_links.JUDGE_PERSON_RULE in system
    assert "Page A (a person's page)" in msgs[1]["content"]
    assert page_links.judge_schema(allison, chess) is page_links.JUDGE_PERSON_SCHEMA
    for words in (page_links.JUDGE_PERSON_RULE, page_links.RULING_PERSON_RULE):
        assert pages.PRIMARY not in words.lower(), "for any person, not his by name"


def test_a_non_person_link_is_judged_as_before() -> None:
    bees, honey = pages.empty_page("bees", name="Bees"), pages.empty_page("honey", name="Honey")
    grounds = _ground(bees, honey, "the bees made honey")
    msgs = page_links.judge_messages(bees, honey, grounds)
    assert msgs[0]["content"] == page_links.JUDGE_SYSTEM == JUDGE_SYSTEM_935B, "byte for byte"
    assert page_links.RULING_HEADER == RULING_HEADER_935B
    assert "person" not in msgs[1]["content"]
    assert page_links.judge_schema(bees, honey) is page_links.JUDGE_SCHEMA
    reply = {"keep": True, "why": "bees make honey", "refs": ["g1"]}
    assert page_links.judge_verdict(reply, bees, honey, grounds) == (
        True, "bees make honey", ["t1"])


def test_the_writer_is_told_the_person_rule_only_where_a_person_page_is_ruled(store) -> None:
    at = H.wall(store)
    allison, chess = _person("allison", "Allison"), pages.empty_page("chess", name="Chess")
    bees = pages.empty_page("bees", name="Bees")
    for page in (allison, chess, bees):
        page["card_at"] = iso(at)
        page["summary"] = f"about {page['name']}"
    chess["proposals"] = [{"to": "allison", "n": 1, "score": 0.9, "at": iso(at)}]
    bees["proposals"] = [{"to": "chess", "n": 2, "score": 0.9, "at": iso(at)}]
    for page in (allison, chess, bees):
        pages.save_page(store, page, now=at)
    lines = page_links.ruling_lines(store, chess)
    assert lines[1] == page_links.RULING_HEADER, "935b's header, word for word"
    assert "(a person's page)" in lines[2] and lines[-1] == page_links.RULING_PERSON_RULE
    assert page_links.ruling_lines(store, bees)[1:] == [page_links.RULING_HEADER,
                                                       "[l2] Chess: about Chess"]


@pytest.mark.parametrize("name", ["JUDGE_SCHEMA", "JUDGE_PERSON_SCHEMA"])
def test_a_max_size_indented_reply_parses_under_its_cap(name: str) -> None:
    """946's bar broke on a reply cut at its cap: the widest reply the schema
    allows, written indented, fits `cap_of` and parses whole."""
    schema = getattr(page_links, name)
    props = schema["properties"]
    widest: dict[str, Any] = {"keep": False, "why": "w" * props["why"]["maxLength"],
                              "refs": ["r" * 12] * props["refs"]["maxItems"]}
    if "about" in props:
        widest["about"] = max(props["about"]["enum"], key=len)
    text = json.dumps(widest, indent=REPLY_INDENT)
    assert len(text) <= cap_of(schema) * REPLY_CHARS_PER_TOKEN
    assert json.loads(text[:int(cap_of(schema) * REPLY_CHARS_PER_TOKEN)]) == widest


def _seed(store) -> float:
    at = H.wall(store)
    hers = f"t{H.his_turn(store, 'Allison is patient when she teaches me chess')}"
    set_ = f"t{H.his_turn(store, 'that is Allison chess set')}"
    honey = f"t{H.his_turn(store, 'the bees made honey')}"
    rows = {"allison": _person("allison", "Allison"),
            "chess": pages.empty_page("chess", name="Chess"),
            "shelf": pages.empty_page("shelf", name="Shelf"),
            "bees": pages.empty_page("bees", name="Bees"),
            "honey": pages.empty_page("honey", name="Honey")}
    filed = {"allison": [hers, set_], "chess": [hers], "shelf": [set_],
             "bees": [honey], "honey": [honey]}
    texts = {hers: "Allison is patient when she teaches me chess",
             set_: "that is Allison chess set", honey: "the bees made honey"}
    for pid, refs in filed.items():
        rows[pid]["members"] = [{"ref": r, "kind": pages.K_TURN, "standing": pages.TOLD,
                                 "held": pages.HELD_KEPT, "text": texts[r]} for r in refs]
        rows[pid]["card_at"] = iso(at)
    for x, y, ref in (("allison", "chess", hers), ("allison", "shelf", set_),
                      ("bees", "honey", honey)):
        for page, other in ((rows[x], rows[y]), (rows[y], rows[x])):
            page.setdefault("links", []).append({
                "to": other["id"], "name": other["name"], "why": "linked", "refs": [ref],
                "strength": 1.0, "at": iso(at), "source": "vector", "judged": True})
    for page in rows.values():
        pages.save_page(store, page, now=at)
    return at


def _person_judge(body: str) -> dict:
    if "patient" in body:
        return WHAT_LIKE
    return ONLY_THEIRS


def test_the_person_links_catch_up_withdraws_by_row_once(store, monkeypatch) -> None:
    P, _ = _tools()
    _seed(store)
    gw = Stub(_person_judge)
    held = P.held_person_pairs(store)
    assert {(p["a"], p["b"]) for p in held["pairs"]} == {("allison", "chess"),
                                                          ("allison", "shelf")}
    judged = asyncio.run(P.judge_all(store, gw, held))
    assert {(j["a"], j["b"]): j["verdict"] for j in judged} == {
        ("allison", "chess"): "kept", ("allison", "shelf"): "withdrawn"}
    for req in gw.requests:
        assert req.tags["session_id"] == P.SESSION != "reachy"
        assert "about" in req.schema["properties"]
    lines = P.report(judged, held)
    assert "person links judged: 2; kept 1, withdrawn 1, failed 0" in lines[0]
    plan = P.plan_of(judged)
    assert [(p["a"], p["b"]) for p in plan] == [("allison", "shelf")], "withdrawals only"
    monkeypatch.setattr(P, "brain_active", lambda: "active")
    assert P.apply_checked(store, plan) == 2, "refused while the brain is active"
    monkeypatch.setattr(P, "brain_active", lambda: "inactive")
    assert P.apply_checked(store, plan) == 0
    assert page_links.link_of(pages.load_page(store, "allison"), "shelf") is None
    assert pages.load_page(store, "shelf")["retracted_links"], "withdrawn, not deleted"
    assert page_links.link_of(pages.load_page(store, "allison"), "chess") is not None
    assert page_links.link_of(pages.load_page(store, "bees"), "honey") is not None
    assert P.apply_plan(store, plan, now=H.wall(store)) == {"skipped": 1}, "idempotent"


def test_the_bar_replay_prints_one_line_per_item(store, tmp_path) -> None:
    _, R = _tools()
    _seed(store)
    sample = [
        {"item": 1, "page_a": {"name": "Allison", "card": "a friend"},
         "page_b": {"name": "Chess", "card": "a game"},
         "ground": "Allison is patient when she teaches me chess"},
        {"item": 2, "page_a": {"name": "Allison", "card": "a friend"},
         "page_b": {"name": "Shelf", "card": "a shelf"}, "ground": "that is Allison chess set"},
        {"item": 3, "page_a": {"name": "Bees", "card": "insects"},
         "page_b": {"name": "Honey", "card": "food"}, "ground": "the bees made honey"}]
    key = {"1": {"page_a_id": "allison", "page_b_id": "chess", "source": "vector"},
           "2": {"page_a_id": "allison", "page_b_id": "shelf", "source": "shared"},
           "3": {"page_a_id": "bees", "page_b_id": "honey", "source": "vector"}}
    gw = Stub(lambda body: WHAT_LIKE if "patient" in body or "honey" in body
              else ONLY_THEIRS)
    rows, ms = asyncio.run(R.replay(store, gw, sample, key, deadline_s=5.0))
    assert [(r["item"], r["survives"]) for r in rows] == [(1, True), (2, False), (3, True)]
    assert all(set(r) == {"item", "survives", "why"} for r in rows)
    assert "Allison: a friend" in gw.requests[0].messages[-1]["content"], "the sample's card"
    assert all(r.deadline_s == 5.0 and r.tags["session_id"] == R.SESSION for r in gw.requests)
    assert "about" not in gw.requests[2].schema["properties"], "a non-person pair as before"
    assert len(ms) == 3
