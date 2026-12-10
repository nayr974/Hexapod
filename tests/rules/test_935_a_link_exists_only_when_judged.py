"""BRIEF 935: a link between two pages exists only when it has been judged.

personality.md 7.2 (topic pages; decision 330). Before 935 two pages that
held the same kept row were linked with no model (`page_links.shared`), and a
goal's page was linked to its broad interest the same way: 12-10's read found
2,322 shared links, many on one stray row. Now:

(a) A SHARED ROW IS A PROPOSAL to the writer the vector route uses
    (`page_links.rule`), which keeps the pair only with a reason and a cited
    ground shown. 935b: the writer is asked whether the two pages' SUBJECTS
    connect (one would naturally lead to the other); code checks only that
    the support it cites exists, so a kept link is never dropped by a check
    the writer was not told of (item #31). The goal link too, and his person
    page gets no rule of its own.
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


def test_two_pages_whose_subjects_connect_get_one_with_its_ground(store) -> None:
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


def test_a_keep_on_a_cited_row_of_one_page_is_kept_as_the_writer_kept_it(store) -> None:
    """935b, item #31's path in the writer's rule: the writer keeps the pair
    citing a row of its own page whose words do not spell the other page's
    name. The writer judged that the subjects connect; code checks only that
    the cited row exists, so the link is kept on that ground."""
    at = H.wall(store)
    both = _turn(store, "we played a game tonight")
    mine = _turn(store, "she taught me the opening with the knight")
    held = _saved(store, at, _page("allison", "Allison", (both, "we played a game tonight"),
                                   (mine, "she taught me the opening with the knight")),
                  _page("chess", "Chess", (both, "we played a game tonight")))
    page_links.shared(store, held, now=at)
    for page in held.values():
        pages.save_page(store, page, now=at)
    page = pages.load_page(store, "allison")
    (token,) = page_links.ruling_tokens(page)

    reply, cited = _keep(page, token, "she taught him the game", mine)
    out = page_links.rule(store, page, reply, cited, now=at + 1.0)

    assert out["links_kept"] == 1 and out["links_refused"] == 0
    link = page_links.link_of(page, "chess")
    assert link is not None and link["refs"] == [mine]
    assert H.events(store, pages.EV_LINK_REFUSED) == []


def test_a_keep_citing_no_row_shown_is_refused(store) -> None:
    """Code still checks that the cited support exists."""
    at = H.wall(store)
    both = _turn(store, "Allison is teaching me chess")
    held = _saved(store, at, _page("allison", "Allison", (both, "Allison is teaching me chess")),
                  _page("chess", "Chess", (both, "Allison is teaching me chess")))
    page_links.shared(store, held, now=at)
    for page in held.values():
        pages.save_page(store, page, now=at)
    page = pages.load_page(store, "allison")
    (token,) = page_links.ruling_tokens(page)

    reply = {"links": [{"to": token, "keep": True, "why": "she teaches it", "refs": ["r9"]}]}
    out = page_links.rule(store, page, reply, lambda raw: page_cards._cited(raw, {}),
                          now=at + 1.0)

    assert out["links_kept"] == 0 and page_links.link_of(page, "chess") is None


def test_a_link_to_his_person_page_needs_the_same_judgement(store) -> None:
    at = H.wall(store)
    row = _turn(store, "I fixed the kettle")
    held = {pages.PRIMARY: _page(pages.PRIMARY, "Ryan", (row, "I fixed the kettle")),
            "kettle": _page("kettle", "Kettle", (row, "I fixed the kettle"))}
    held[pages.PRIMARY]["kind"] = interests.KIND_PERSON

    page_links.shared(store, held, now=at)

    assert page_links.link_of(held[pages.PRIMARY], "kettle") is None
    assert page_links.pair_state(held[pages.PRIMARY], "kettle") == "proposed"
    #: 935b: the writer's judgement settles it, as for any page.
    for page in held.values():
        pages.save_page(store, page, now=at)
    page = pages.load_page(store, pages.PRIMARY)
    (token,) = page_links.ruling_tokens(page)
    reply, cited = _keep(page, token, "he fixed it", row)
    assert page_links.rule(store, page, reply, cited, now=at + 1.0)["links_kept"] == 1
    assert page_links.link_of(page, "kettle")["refs"] == [row]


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


def test_the_pair_judgement_keeps_a_reasoned_keep_on_a_ground_shown() -> None:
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
    #: 935b: the writer judged the connection; a ground on one page stands.
    assert page_links.judge_verdict({"keep": True, "why": "x", "refs": ["g1"]},
                                    a, b, [lone])[0] is True
    #: Code still checks the cited support exists and is more than a digest.
    assert page_links.judge_verdict({"keep": True, "why": "x", "refs": ["g7"]},
                                    a, b, grounds)[0] is False
    assert page_links.judge_verdict({"keep": True, "why": "x", "refs": ["g1"]},
                                    a, b, [{**lone, "rollup": True}])[0] is False
    assert page_links.judge_verdict({"keep": True, "why": "x", "refs": ["g1"]},
                                    a, b, [{**lone, "on": []}])[0] is False
    msgs = page_links.judge_messages(a, b, grounds)
    assert "[g2] (on A and B) ok" in msgs[-1]["content"]


def test_item_31_a_kept_link_is_not_dropped_by_a_check_the_writer_was_not_told_of() -> None:
    """The live replay's item #31: the writer kept the pair citing [g1] in
    its reason, a ground on Page A only whose words do not spell Page B's
    name, and the verdict read survives=false (the `names_subject` test in
    `judge_verdict`)."""
    a = _page("display", "Kitchen display", ("t1", "the green light shows it is cycling"))
    b = _page("calendar", "Family calendar")
    grounds = [{"token": "g1", "ref": "t1", "on": ["display"], "rollup": False,
                "text": "the green light means the display is cycling between time, "
                        "calendar and weather"}]
    why = ("Ground [g1] on Page A explicitly links the green light to the display's "
           "cycling between time, calendar and weather")

    ok, said, refs = page_links.judge_verdict({"keep": True, "why": why, "refs": []},
                                              a, b, grounds)

    assert ok is True, said
    assert said == why and refs == ["t1"]


def test_a_judged_shared_link_stands_on_its_cited_row_on_one_page() -> None:
    """935a with 935: a shared row only proposes, so a link the writer kept
    via that route is the writer's: its ground is the cited row on either
    page. A shared link never judged (before 935) still needs a row on both."""
    a = _page("allison", "Allison", ("t1", "she taught me the opening"))
    b = _page("chess", "Chess")
    judged = {"to": "chess", "refs": ["t1"], "source": page_links.SOURCE_SHARED,
              "judged": True}

    assert page_links.ground_left(judged, a, b) == ["t1"]
    assert page_links.ground_left({**judged, "judged": False}, a, b) == []


def test_the_judge_is_asked_whether_the_subjects_connect() -> None:
    """935b (ii): both prompts ask what the bar measures, and say as a rule
    that a shared surface word, a hub page or a third subject in the ground
    is not a connection; neither asks whether the ground is about both."""
    for prompt in (page_links.JUDGE_SYSTEM, page_links.RULING_HEADER):
        said = " ".join(prompt.split())
        assert "subjects connect" in said and "naturally lead to the other" in said
        assert "shared surface word" in said and "hub page" in said
        assert "third subject" in said and "not a connection" in said
        assert "about both" not in said.lower()


def test_every_link_schema_is_bounded() -> None:
    assert cap_of(page_links.JUDGE_SCHEMA) > 0
    assert cap_of({"type": "object", "properties": {"links": page_links.LINKS_SCHEMA}}) > 0


def test_a_hub_page_is_asked_about_a_bounded_few_a_write() -> None:
    hub = pages.empty_page("hub", name="Hub")
    hub["proposals"] = [{"to": f"p{n}", "n": n} for n in range(1, 30)]
    assert len(page_links.ruling_tokens(hub)) == page_links.RULINGS_MAX
