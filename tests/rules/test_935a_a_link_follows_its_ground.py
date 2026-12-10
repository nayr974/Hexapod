"""BRIEF 935a: a link follows its ground.

personality.md 7.2 (topic pages; decision 330). Before 935a `pages.unfile`
never touched links: a link kept on a shared row stayed when that row left
one of its pages (12-10's read: 1,171 shared links whose row was no longer on
both pages), and a judged link stayed when its cited row was gone. Now
unfiling the ground withdraws the link by row (moved to `retracted_links`,
one `page.link_withdrawn` row; nothing deleted), the other side follows at the
next link pass, a rewrite nudges only pages still linked, and the links held
before are cleared by `tools/catch_up_935a_links.py`.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from brain.store import Store
from mind.common import iso

from mind import page_links, pages
from tests.rules import pages_harness as H

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-935a.db") as handle:
        yield handle


def _page(pid: str, name: str, *refs: str) -> dict:
    page = pages.empty_page(pid, name=name)
    page["members"] = [{"ref": r, "kind": pages.K_TURN, "standing": pages.TOLD,
                        "held": pages.HELD_KEPT, "text": r} for r in refs]
    return page


def _link(store, at: float, a: dict, b: dict, refs: list[str], *,
          source: str = page_links.SOURCE_SHARED) -> None:
    """A kept link as the link pass leaves it, on both pages, saved."""
    for page, other in ((a, b), (b, a)):
        page["links"] = [*(x for x in page.get("links") or () if x["to"] != other["id"]),
                         {"to": other["id"], "name": other["name"], "why": "kept",
                          "refs": list(refs), "strength": 1.0, "at": iso(at),
                          "source": source}]
        page["card_at"] = iso(at)
    for page in (a, b):
        pages.save_page(store, page, now=at)


def _withdrawn(store) -> list[dict]:
    return [r for r in H.events(store, pages.EV_LINK_WITHDRAWN)
            if r.get("rule") == page_links.GROUND_GONE_RULE]


def test_unfiling_the_last_shared_row_withdraws_the_link(store) -> None:
    at = H.wall(store)
    a, b = _page("allison", "Allison", "t1"), _page("chess", "Chess", "t1")
    _link(store, at, a, b, ["t1"])

    assert pages.unfile(store, a, "t1", why="not about this page", now=at + 1.0)

    assert page_links.link_of(a, "chess") is None
    (gone,) = a["retracted_links"]
    assert gone["to"] == "chess" and gone["refs"] == ["t1"], "withdrawn, not deleted"
    (row,) = _withdrawn(store)
    assert {row["page"], row["other"]} == {"allison", "chess"}
    page_links.shared(store, {"allison": a, "chess": b}, now=at + 2.0)
    assert page_links.link_of(b, "allison") is None, "the other side follows"


def test_a_link_with_another_shared_row_stands(store) -> None:
    at = H.wall(store)
    a, b = _page("allison", "Allison", "t1", "t2"), _page("chess", "Chess", "t1", "t2")
    _link(store, at, a, b, ["t1", "t2"])

    pages.unfile(store, a, "t1", why="not about this page", now=at + 1.0)

    link = page_links.link_of(a, "chess")
    assert link is not None and link["refs"] == ["t2"]
    assert _withdrawn(store) == []


def test_a_judged_vector_link_whose_cited_row_is_gone_is_withdrawn(store) -> None:
    at = H.wall(store)
    a, b = _page("allison", "Allison", "t1"), _page("chess", "Chess")
    _link(store, at, a, b, ["t1"], source=page_links.SOURCE_VECTOR)

    pages.unfile(store, a, "t1", why="not about this page", now=at + 1.0)

    assert page_links.link_of(a, "chess") is None
    (row,) = _withdrawn(store)
    assert row["via"] == page_links.SOURCE_VECTOR


def test_a_rewrite_nudges_only_pages_still_linked(store) -> None:
    at = H.wall(store)
    a, b = _page("allison", "Allison", "t1"), _page("chess", "Chess", "t1")
    _link(store, at, a, b, ["t1"])
    chess = pages.load_page(store, "chess")
    pages.unfile(store, chess, "t1", why="not about this page", now=at + 1.0)
    pages.save_page(store, chess, now=at + 1.0)

    assert page_links.nudge_linked(store, pages.load_page(store, "allison"), now=at + 2.0) == 0


def test_the_catch_up_withdraws_the_held_links_with_no_ground_once(store) -> None:
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import catch_up_935a_links as C
    finally:
        sys.path.remove(str(ROOT / "tools"))
    at = H.wall(store)
    a, b = _page("allison", "Allison", "t1", "t2"), _page("chess", "Chess", "t1")
    c, d = _page("kettle", "Kettle", "t9"), _page("tea", "Tea")
    _link(store, at, a, b, ["t1"])                      # t1 on both: stands
    _link(store, at, a, c, ["t2"])                      # t2 not on kettle: gone
    _link(store, at, c, d, ["t9"], source=page_links.SOURCE_VECTOR)  # t9 cited, held
    _link(store, at, a, d, ["t8"], source=page_links.SOURCE_VECTOR)  # t8 on neither

    got = C.held(store)
    gone = {(p["a"], p["b"]) for p in got["pairs"] if p["gone"]}
    lines = C.report(got)
    plan = C.plan_of(got)

    assert gone == {("allison", "kettle"), ("allison", "tea")}
    assert any(x.startswith("links per page before: ") for x in lines)
    assert C.apply_plan(store, plan, now=at + 5.0) == {"withdrawn": len(plan)}
    assert page_links.link_of(pages.load_page(store, "allison"), "kettle") is None
    assert pages.load_page(store, "kettle")["retracted_links"], "withdrawn, not deleted"
    assert C.apply_plan(store, plan, now=at + 6.0) == {"skipped": len(plan)}, "idempotent"
    assert not [p for p in C.held(store)["pairs"] if p["gone"]]
