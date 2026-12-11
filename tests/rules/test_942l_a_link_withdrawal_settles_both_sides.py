"""BRIEF 942 (rider, planning): a link withdrawn with its ground
(`page_links.ground_gone`, from `pages.unfile`) settles BOTH pages' link
lists in the same write, not at the next link pass (live: the Ryan page
listed 144 links where 113 pairs stand). The sides already out of step are
withdrawn by `tools/catch_up_942_link_twins.py`: dry run by default,
`--apply` refused while the brain is active, idempotent; its write is under
`interests.one_writer` (`page_links.withdraw_stale_twins`).
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from brain.store import Store
from mind.common import iso

from mind import page_links, pages
from tests.rules import pages_harness as H

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-942l.db") as handle:
        yield handle


def _page(pid: str, name: str, *refs: str) -> dict:
    page = pages.empty_page(pid, name=name)
    page["members"] = [{"ref": r, "kind": pages.K_TURN, "standing": pages.TOLD,
                        "held": pages.HELD_KEPT, "text": r} for r in refs]
    return page


def _link(store, at: float, a: dict, b: dict, refs: list[str]) -> None:
    for page, other in ((a, b), (b, a)):
        page["links"] = [*(x for x in page.get("links") or () if x["to"] != other["id"]),
                         {"to": other["id"], "name": other["name"], "why": "kept",
                          "refs": list(refs), "strength": 1.0, "at": iso(at),
                          "source": page_links.SOURCE_SHARED}]
    for page in (a, b):
        pages.save_page(store, page, now=at)


def test_after_a_withdrawal_the_other_page_no_longer_holds_the_link(store) -> None:
    at = H.wall(store)
    a, b = _page("ryan", "Ryan", "t1"), _page("chess", "Chess", "t1")
    _link(store, at, a, b, ["t1"])
    assert pages.unfile(store, a, "t1", why="not about this page", now=at + 1.0)
    other = pages.load_page(store, "chess")
    assert page_links.link_of(other, "ryan") is None, \
        "the other page still lists the withdrawn link"
    (gone,) = other["retracted_links"]
    assert gone["to"] == "ryan" and gone["rule"] == page_links.GROUND_GONE_RULE


def _tool():
    spec = importlib.util.spec_from_file_location(
        "catch_up_942_link_twins", ROOT / "tools/catch_up_942_link_twins.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_catch_up_settles_the_sides_out_of_step(tmp_path) -> None:
    path = tmp_path / "pages-942l-catch.db"
    with Store.open(path) as store:
        at = H.wall(store)
        a, b = _page("ryan", "Ryan", "t1"), _page("chess", "Chess", "t1")
        _link(store, at, a, b, ["t1"])
        #: As 935a's one-sided write left it: this side gone, the twin held.
        page_links._withdraw_side(a, page_links.link_of(a, "chess"), why="gone",
                                  now=at + 1.0)
        pages.save_page(store, a, now=at + 1.0)
    tool = _tool()
    dry = tool.run(str(path), apply=False)
    assert dry["dry_run"] and dry["to_withdraw"] == 1 and dry["link_entries"] == 1
    with pytest.raises(SystemExit, match="refused"):
        tool.run(str(path), apply=True, active=lambda: "active")
    done = tool.run(str(path), apply=True, active=lambda: "inactive", now=at + 2.0)
    assert done["withdrawn"] == 1
    assert tool.run(str(path), apply=False)["to_withdraw"] == 0
    with Store.open_read_only(path) as store:
        assert page_links.link_of(pages.load_page(store, "chess"), "ryan") is None
