"""BRIEF 935: a link between two pages exists only when it has been judged.

personality.md 7.2 (topic pages; decision 330). Before 935 two pages that
held the same kept row were linked with no model (`page_links.shared`), and a
goal's page was linked to its broad interest the same way: 12-10's read found
2,322 shared links, many on one stray row. Now:

(a) A SHARED ROW IS A PROPOSAL to the writer the vector route uses
    (`page_links.rule`), which keeps the pair only with a reason and a cited
    ground about BOTH pages' subjects (`about_both`). The goal link too, and
    his person page gets no rule of its own.
(b) A LINK FOLLOWS ITS GROUND: unfiling its ground withdraws it by row
    (`pages.unfile` -> `ground_gone`), nothing deleted; the other side follows
    at the next link pass, and a rewrite nudges only pages still linked.
(c) The pair judgement the catch-up and the bar replay use
    (`judge_verdict`) reads a reply by the same rule.
"""

from __future__ import annotations

import pytest
from brain.store import Store
from mind.common import iso
from mind.position import cap_of

from mind import interests, page_cards, page_links, pages
from tests.rules import pages_harness as H


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-935.db") as handle:
        yield handle


def _page(pid: str, name: str, *members: tuple[str, str]) -> dict:
    page = pages.empty_page(pid, name=name)
    page["members"] = [{"ref": ref, "kind": pages.K_TURN, "standing": pages.TOLD,
                        "held": pages.HELD_KEPT, "text": text} for ref, text in members]
    return page


def _saved(store, at: float, *made: dict) -> dict[str, dict]:
    for page in made:
        pages.save_page(store, page, now=at)
    return {p["id"]: p for p in made}


def _turn(store, text: str) -> str:
    return f"t{H.his_turn(store, text)}"


def _keep(page: dict, token: str, why: str, ref: str) -> tuple[dict, object]:
    reply = {"links": [{"to": token, "keep": True, "why": why, "refs": ["r1"]}]}
    return reply, (lambda raw: page_cards._cited(raw, {"r1": ref}))


def _linked(store, at: float, a: dict, b: dict, ref: str) -> None:
    """A judged link between two pages on one ground, saved (set as the
    writer's keep leaves it, so the arm runs on the code before 935 too)."""
    for page, other in ((a, b), (b, a)):
        page["links"] = [{"to": other["id"], "name": other["name"], "why": "judged",
                          "refs": [ref], "strength": 1.0, "at": iso(at),
                          "source": page_links.SOURCE_SHARED, "judged": True}]
    for page in (a, b):
        page["card_at"] = iso(at)
        pages.save_page(store, page, now=at)


# --------------------------------------------- (a) a shared row proposes


def test_two_pages_sharing_one_stray_row_get_no_link(store) -> None:
    at = H.wall(store)
    stray = _turn(store, "ok sounds good")
    held = {"kettle": _page("kettle", "Kettle", (stray, "ok sounds good")),
            "chess": _page("chess", "Chess", (stray, "ok sounds good"))}

    page_links.shared(store, held, now=at)

    assert page_links.link_of(held["kettle"], "chess") is None
    assert page_links.link_of(held["chess"], "kettle") is None
    assert H.events(store, pages.EV_LINK_KEPT) == []
    assert page_links.pair_state(held["kettle"], "chess") == "proposed", "to the writer"


def test_two_pages_whose_shared_row_is_about_both_get_one_with_its_ground(store) -> None:
    at = H.wall(store)
    both = _turn(store, "Allison is teaching me chess")
    held = _saved(store, at, _page("allison", "Allison", (both, "Allison is teaching me chess")),
                  _page("chess", "Chess", (both, "Allison is teaching me chess")))
    page_links.shared(store, held, now=at)
    for page in held.values():
        pages.save_page(store, page, now=at)
    page = pages.load_page(store, "allison")
    (token,) = page_links.ruling_tokens(page)

    reply, cited = _keep(page, token, "she is teaching him chess", both)
    out = page_links.rule(store, page, reply, cited, now=at + 1.0)

    assert out["links_kept"] == 1
    link = page_links.link_of(page, "chess")
    assert link is not None and link["why"] == "she is teaching him chess"
    assert link["refs"] == [both] and link.get("judged") is True
    assert page_links.link_of(pages.load_page(store, "chess"), "allison")["refs"] == [both]


def test_a_keep_on_a_row_about_one_page_only_is_refused(store) -> None:
    """The writer cites a row of its own page that does not name the other
    page's subject: no link, a refusal with the reason."""
    at = H.wall(store)
    both = _turn(store, "we played a game tonight")
    mine = _turn(store, "Allison is his partner")
    held = _saved(store, at, _page("allison", "Allison", (both, "we played a game tonight"),
                                   (mine, "Allison is his partner")),
                  _page("chess", "Chess", (both, "we played a game tonight")))
    page_links.shared(store, held, now=at)
    for page in held.values():
        pages.save_page(store, page, now=at)
    page = pages.load_page(store, "allison")
    (token,) = page_links.ruling_tokens(page)

    reply, cited = _keep(page, token, "she plays", mine)
    out = page_links.rule(store, page, reply, cited, now=at + 1.0)

    assert out["links_kept"] == 0 and out["links_refused"] == 1
    assert page_links.link_of(page, "chess") is None
    (row,) = H.events(store, pages.EV_LINK_REFUSED)
    assert row["why"] == page_links.NOT_ABOUT_BOTH_WHY


def test_a_link_to_his_person_page_needs_the_same_judgement(store) -> None:
    at = H.wall(store)
    row = _turn(store, "I fixed the kettle")
    held = {pages.PRIMARY: _page(pages.PRIMARY, "Ryan", (row, "I fixed the kettle")),
            "kettle": _page("kettle", "Kettle", (row, "I fixed the kettle"))}
    held[pages.PRIMARY]["kind"] = interests.KIND_PERSON

    page_links.shared(store, held, now=at)

    assert page_links.link_of(held[pages.PRIMARY], "kettle") is None
    assert page_links.pair_state(held[pages.PRIMARY], "kettle") == "proposed"


def test_a_goal_link_is_proposed_not_kept(store) -> None:
    at = H.wall(store)
    state = interests.load(store)
    interests.touch(state, "Woodworking", source=interests.SOURCE_THEME,
                    ref=f"turn:{H.his_turn(store, 'I love woodworking')}", now=at)
    interests.save(store, state, now=at)
    broad = str(pages.resolve_entry(state, subject="Woodworking")[interests.ID_FIELD])
    goal_ref = "goal:g1"
    held = {"dovetails": _page("dovetails", "Dovetails", (goal_ref, "learn dovetails")),
            broad: _page(broad, "Woodworking")}

    pages._link_goal_pages(store, state, held, [("dovetails", "Woodworking", goal_ref)], now=at)

    assert page_links.link_of(held["dovetails"], broad) is None
    assert page_links.pair_state(held["dovetails"], broad) == "proposed"
    (p,) = held["dovetails"]["proposals"]
    assert p["via"] == pages.GOAL_LINK_SOURCE and p["grounds"] == [goal_ref]


# --------------------------------------------- (b) a link follows its ground


def test_unfiling_the_ground_withdraws_the_link(store) -> None:
    at = H.wall(store)
    ground = _turn(store, "Allison is teaching me chess")
    a = _page("allison", "Allison", (ground, "Allison is teaching me chess"))
    b = _page("chess", "Chess", (ground, "Allison is teaching me chess"))
    _linked(store, at, a, b, ground)

    assert pages.unfile(store, a, ground, why="not about this page", now=at + 1.0)

    assert page_links.link_of(a, "chess") is None
    (gone,) = a["retracted_links"]
    assert gone["to"] == "chess" and gone["refs"] == [ground], "withdrawn, not deleted"
    (row,) = [r for r in H.events(store, pages.EV_LINK_WITHDRAWN)
              if r.get("rule") == page_links.GROUND_GONE_RULE]
    assert {row["page"], row["other"]} == {"allison", "chess"}
    held = {"allison": a, "chess": b}
    page_links.shared(store, held, now=at + 2.0)
    assert page_links.link_of(b, "allison") is None, "the other side follows"


def test_a_rewrite_nudges_only_pages_still_linked(store) -> None:
    at = H.wall(store)
    ground = _turn(store, "Allison is teaching me chess")
    a = _page("allison", "Allison", (ground, "Allison is teaching me chess"))
    b = _page("chess", "Chess", (ground, "Allison is teaching me chess"))
    _linked(store, at, a, b, ground)
    chess = pages.load_page(store, "chess")
    pages.unfile(store, chess, ground, why="not about this page", now=at + 1.0)
    pages.save_page(store, chess, now=at + 1.0)

    nudged = page_links.nudge_linked(store, pages.load_page(store, "allison"), now=at + 2.0)

    assert nudged == 0
    assert not [j for j in pages.load_page(store, "chess").get("jumps") or ()
                if j.get("why") == page_links.LINKED_JUMP_WHY]


# --------------------------------------------- (c) the pair judgement


def test_the_pair_judgement_keeps_only_a_ground_about_both() -> None:
    a = _page("allison", "Allison", ("t1", "Allison is teaching me chess"), ("t2", "ok"))
    b = _page("chess", "Chess", ("t2", "ok"))
    grounds = [{"token": "g1", "ref": "t1", "on": ["allison"], "rollup": False,
                "text": "Allison is teaching me chess"},
               {"token": "g2", "ref": "t2", "on": ["allison", "chess"], "rollup": False,
                "text": "ok"}]
    lone = {"token": "g1", "ref": "t3", "on": ["allison"], "rollup": False,
            "text": "Allison is his partner"}

    assert page_links.judge_verdict({"keep": True, "why": "she teaches it", "refs": ["g1"]},
                                    a, b, grounds)[0] is True
    assert page_links.judge_verdict({"keep": True, "why": "", "refs": ["g1"]},
                                    a, b, grounds)[0] is False
    assert page_links.judge_verdict({"keep": False, "why": "no", "refs": []},
                                    a, b, grounds)[0] is False
    assert page_links.judge_verdict({"keep": True, "why": "x", "refs": ["g1"]},
                                    a, b, [lone])[0] is False
    msgs = page_links.judge_messages(a, b, grounds)
    assert "[g2] (on A and B) ok" in msgs[-1]["content"]


def test_every_link_schema_is_bounded() -> None:
    assert cap_of(page_links.JUDGE_SCHEMA) > 0
    assert cap_of({"type": "object", "properties": {"links": page_links.LINKS_SCHEMA}}) > 0


def test_a_hub_page_is_asked_about_a_bounded_few_a_write() -> None:
    hub = pages.empty_page("hub", name="Hub")
    hub["proposals"] = [{"to": f"p{n}", "n": n} for n in range(1, 30)]
    assert len(page_links.ruling_tokens(hub)) == page_links.RULINGS_MAX
