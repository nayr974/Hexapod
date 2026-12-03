"""BRIEF 772 (personality.md 7.2): A PAIR IS PROPOSED ONLY WHEN IT STANDS OUT
FOR BOTH PAGES.

On 12-03 10,314 link proposals were pending across 153 pages, 89% of all
pairs: `LINK_FLOOR` alone separated nothing on the embedding model, every page
carried a `PROPOSED_JUMP` and every card was due every night. A pair is now
proposed only when each page is among the other's `RELATED_SHOWN` nearest
(ranked over all live pages with a vector, before any ruled pair is set
aside) and the score is at or above the floor. The pending ones are
re-screened once by the same rule; a page left with no proposal loses the
proposal's jump, so it is not due for it.

Each arm failed on the code before the brief.
"""

from __future__ import annotations

import math

import pytest
from brain.store import Store

from mind import page_cards, page_links, pages
from tests.rules import pages_harness as H

NAMES = ("Anouk", "Bertil", "Cosima", "Dagny", "Eamon",
         "Fenella", "Gaspard", "Hesper", "Ingmar", "Jolyon")
#: Ten angles on one arc: every pair is within 1.10 rad (cosine 0.45, above
#: the floor), and no two gaps are equal, so the nearest are never a tie.
ARC = (0.0, 0.10, 0.22, 0.36, 0.52, 0.66, 0.78, 0.92, 1.02, 1.10)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-772.db") as handle:
        yield handle


def at_angle(theta: float) -> list[float]:
    return [math.cos(theta), math.sin(theta), *([0.0] * 382)]


def carded(store, names) -> tuple[float, dict[str, str]]:
    """One person page per name, each carded by one night. Returns the
    night's clock and `{name: page id}`."""
    at = H.wall(store)
    for name in names:
        H.told_fact(store, name, f"{name} is his friend", run_id=f"run-{name}")

    def reply(messages):
        name = messages[-1]["content"].splitlines()[0].removeprefix("Page: ").split(" (")[0]
        return H.card_reply(known=[(f"{name} is his friend", ["is his friend"])],
                            gist=f"{name}: his friend", summary="His friend.")(messages)

    out = H.night(store, at, H.Gateway(*([reply] * len(names))))
    ids = {str(p["name"]): str(p["id"]) for p in pages.all_pages(store)}
    assert sorted(out["written"]) == sorted(ids[n] for n in names), out
    return at, ids


def pending(store, pid: str) -> dict[str, int]:
    return {str(p["to"]): int(p["n"]) for p in pages.load_page(store, pid).get("proposals") or ()}


def test_ten_pages_all_above_the_floor_propose_only_mutual_top_three(store) -> None:
    _, ids = carded(store, NAMES)
    vectors = {ids[n]: at_angle(t) for n, t in zip(NAMES, ARC, strict=True)}
    for a in vectors:
        for b in vectors:
            if a < b:
                assert page_links.cosine(vectors[a], vectors[b]) >= page_links.LINK_FLOOR

    made = page_links.propose(store, vectors, now=H.wall(store))

    #: Worked by hand from the arc: each page's three nearest, kept when mutual.
    want = {("Anouk", "Bertil"), ("Anouk", "Cosima"), ("Bertil", "Cosima"),
            ("Bertil", "Dagny"), ("Cosima", "Dagny"), ("Dagny", "Eamon"),
            ("Eamon", "Fenella"), ("Fenella", "Gaspard"),
            ("Gaspard", "Hesper"), ("Gaspard", "Ingmar"),
            ("Hesper", "Ingmar"), ("Hesper", "Jolyon"), ("Ingmar", "Jolyon")}
    name_of = {v: k for k, v in ids.items()}
    got = {tuple(sorted((name_of[a], name_of[b]))) for a, b, _ in made}
    assert got == want
    assert len(H.events(store, pages.EV_LINK_PROPOSED)) == len(want)
    for n in NAMES:
        assert len(pending(store, ids[n])) <= page_links.RELATED_SHOWN


#: Five pages for the ruled and re-screen arms: X's three nearest are A, B
#: and C; Y stands apart, and X is among Y's three nearest but Y is X's fourth.
FIVE = {"Xanthe": 0.0, "Alaric": 0.05, "Brisco": -0.05, "Corwin": 0.08, "Yestin": 0.5}


def five(store) -> tuple[float, dict[str, str], dict[str, list[float]]]:
    at, ids = carded(store, FIVE)
    return at, ids, {ids[n]: at_angle(t) for n, t in FIVE.items()}


def test_a_page_whose_three_nearest_are_ruled_gets_no_proposal_from_the_fourth(store) -> None:
    at, ids, vectors = five(store)
    x = ids["Xanthe"]
    for other in ("Alaric", "Brisco", "Corwin"):
        a, b = pages.load_page(store, x), pages.load_page(store, ids[other])
        assert page_links.refuse_pair(store, a, b, why="refused", now=at)
        pages.save_page(store, a, now=at)
        pages.save_page(store, b, now=at)

    made = page_links.propose(store, vectors, now=at + 10.0)

    assert x not in {p for a, b, _ in made for p in (a, b)}, made
    assert pending(store, x) == {}, "a ruled neighbour is not replaced by the next one down"
    assert pending(store, ids["Yestin"]) == {}


def stale_pending(store):
    """A pending proposal the floor alone made (X with Y, which does not
    stand out for X) beside one that does (X with A), both made by the
    proposing writer as the night before the brief did."""
    at, ids, vectors = five(store)
    x, y, a = ids["Xanthe"], ids["Yestin"], ids["Alaric"]
    assert page_links.propose_pair(store, x, y, 0.8776, now=at)
    assert page_links.propose_pair(store, x, a, 0.9988, now=at)
    return at, ids, vectors


def test_the_rescreen_withdraws_a_stale_pair_keeps_a_standing_one_once(store) -> None:
    at, ids, vectors = stale_pending(store)
    x, y, a = ids["Xanthe"], ids["Yestin"], ids["Alaric"]
    kept_n = (pending(store, x)[a], pending(store, a)[x])
    proposed_before = H.events(store, pages.EV_LINK_PROPOSED)

    page_links.propose(store, vectors, now=at + 10.0)

    assert y not in pending(store, x) and x not in pending(store, y), "withdrawn from both"
    assert (pending(store, x)[a], pending(store, a)[x]) == kept_n, "the standing one keeps n"
    for pid, other in ((x, y), (y, x)):
        assert other not in (pages.load_page(store, pid).get("refused_links") or ()), (
            "a withdrawal is not a refusal")
    (row,) = H.events(store, pages.EV_LINK_WITHDRAWN)
    assert row["count"] == 1 and row["kept"] == 1
    assert row["rule"] == page_links.STANDS_OUT_RULE
    assert H.events(store, pages.EV_LINK_PROPOSED)[:len(proposed_before)] == proposed_before
    after = {pid: pages.load_page(store, pid) for pid in ids.values()}
    events_after = H.events(store, *pages.REVIEW_EVENTS)

    page_links.propose(store, vectors, now=at + 20.0)

    assert len(H.events(store, pages.EV_LINK_WITHDRAWN)) == 1, "re-screened once"
    assert H.events(store, *pages.REVIEW_EVENTS) == events_after
    for pid, page in after.items():
        now_page = pages.load_page(store, pid)
        assert now_page.get("proposals") == page.get("proposals"), pid
        assert now_page.get("jumps") == page.get("jumps"), pid


def test_a_page_with_no_proposal_left_and_no_other_reason_is_not_due(store) -> None:
    at, ids, vectors = stale_pending(store)
    x, y = ids["Xanthe"], ids["Yestin"]
    when = at + 60.0
    assert page_cards.wants_card(pages.load_page(store, y), when), (
        "the control: the stale proposal made Y due")

    page_links.propose(store, vectors, now=at + 10.0)

    page = pages.load_page(store, y)
    assert not page.get("proposals")
    assert page_links.PROPOSED_JUMP_WHY not in [j.get("why") for j in page.get("jumps") or ()]
    assert not page_cards.wants_card(page, when), "no proposal left, no other reason: not due"
    assert page_cards.wants_card(pages.load_page(store, x), when), (
        "the control: X still holds a pending proposal")
