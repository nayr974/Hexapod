"""BRIEF 941 (decision 393, the page split, ahead of the roster on planning's
order change): the turn reads a page by its small standing-only INDEX row
(id, name, kind, card line, vector key, finding refs), written by the page's
one writer (`pages.save_page`) whenever the page changes, and never the page
row whole with its link and member history. The page row stays the record,
read off the turn; nothing is deleted.

The arms on a real store in `tmp_path`: a turn-side reader's rows read and
bytes decoded do not grow with the page's history; a dead page is absent; the
off-turn readers still see everything; the catch-up (`tools/catch_up_941_
page_index.py`) is a dry run by default, refuses while the brain is active and
is idempotent.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib

import pytest
from brain.context import findings
from brain.store import Store
from brain.tools import memory

from mind import interests, pages
from tests.rules import pages_harness as H
from tests.rules.live_state import no_live_state_dir  # noqa: F401

ROOT = pathlib.Path(__file__).resolve().parents[2]
HISTORY = 2_000
FINDING = "goal-941.f1"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-941.db") as handle:
        yield handle


class Counting:
    """The store, counting the rows and the JSON bytes its `query` hands back."""

    def __init__(self, store) -> None:
        self.store = store
        self.rows = 0
        self.bytes = 0

    def query(self, table, where=None, order=None, limit=None):
        got = self.store.query(table, where, order, limit)
        self.rows += len(got)
        self.bytes += sum(len(json.dumps(r.get("json"))) for r in got)
        return got

    def __getattr__(self, name):
        return getattr(self.store, name)


def _page(store, pid: str, name: str, gist: str, at: float, **extra) -> dict:
    page = pages.empty_page(pid, name=name)
    page.update(gist=gist, card_at=pages.iso(at), **extra)
    page["members"] = [{"ref": FINDING, "kind": pages.K_FINDING, "held": pages.HELD_KEPT}]
    assert pages.save_page(store, page, now=at)
    return pages.load_page(store, pid)


def _grow_history(store, pid: str, at: float) -> None:
    """The page's history: links proposed, refused and retracted, unfiled
    members, work: none of it is the page's standing face."""
    page = pages.load_page(store, pid)
    page["links"] = [{"to": f"other-{i}", "state": "refused", "why": "not the same thing " * 4}
                     for i in range(HISTORY)]
    page["unfiled"] = {f"t{i}": "withdrawn" for i in range(HISTORY)}
    page["work"] = [{"step": f"step {i}", "at": pages.iso(at)} for i in range(HISTORY)]
    assert pages.save_page(store, page, now=at + 1.0)


def _turn_reads(store) -> tuple[Counting, list[str], dict]:
    spy = Counting(store)
    cards = memory.his_subject_cards(spy, "")
    index = findings._page_index(spy)
    return spy, cards, index


def test_a_turn_side_read_does_not_grow_with_the_pages_history(store) -> None:
    """RED before 941: both readers walked `all_pages`, so the page's 2,000
    links, unfiled members and work steps were decoded on the turn."""
    at = H.wall(store)
    _page(store, "garden", "garden", "He is planting garlic this fall.", at)
    before, cards_before, index_before = _turn_reads(store)
    _grow_history(store, "garden", at)
    after, cards_after, index_after = _turn_reads(store)
    assert cards_after == cards_before == ["He is planting garlic this fall."]
    assert index_after == index_before == {FINDING: ("garden", "garden", True)}
    assert after.rows == before.rows, "the turn read more rows as the history grew"
    assert after.bytes <= before.bytes + 64, (
        f"the turn decoded {after.bytes - before.bytes} more bytes as the history grew")
    whole = len(json.dumps(store.get("state", pages.page_key("garden"))["json"]))
    assert after.bytes * 20 < whole, "the turn's read is not small beside the page row"


def test_a_dead_page_is_absent_from_the_turn(store) -> None:
    """A merged page and a forgotten one give no card; a finding a forgotten
    page alone names is still kept back (live False); a merged page names
    nothing."""
    at = H.wall(store)
    _page(store, "garden", "garden", "He is planting garlic this fall.", at)
    _page(store, "old-garden", "old garden", "The old plot by the fence.", at,
          merged_into="garden")
    stone = pages.tombstone(_page(store, "fence", "fence", "The fence is leaning.", at))
    stone["members"] = [{"ref": "goal-941.f2", "kind": pages.K_FINDING}]
    assert pages.save_page(store, stone, now=at + 1.0)
    assert memory.his_subject_cards(store, "") == ["He is planting garlic this fall."]
    assert {r["id"] for r in pages.standing_index(store)} == {"garden"}
    index = findings._page_index(store)
    assert index[FINDING] == ("garden", "garden", True)
    assert index["goal-941.f2"][2] is False, "a forgotten page's finding was let through"
    row = store.get("state", pages.index_key("old-garden"))["json"]
    assert row["merged_into"] == "garden" and "card" not in row


def test_the_off_turn_readers_still_see_everything(store) -> None:
    """Nothing is deleted or moved off the page row: the whole page (its
    links, its unfiled members, its work) is there for `all_pages` and
    `load_page`; the index row sits beside it and is not a page."""
    at = H.wall(store)
    _page(store, "garden", "garden", "He is planting garlic this fall.", at)
    _grow_history(store, "garden", at)
    page = pages.load_page(store, "garden")
    assert len(page["links"]) == len(page["unfiled"]) == len(page["work"]) == HISTORY
    assert [p["id"] for p in pages.all_pages(store)] == ["garden"]
    row = store.get("state", pages.index_key("garden"))["json"]
    assert row == pages.index_row(page)
    assert row["vector_key"] == pages.vector_key("garden")
    assert row["kind"] == interests.KIND_SUBJECT and row["card"]


def test_a_later_save_is_not_overwritten_by_an_earlier_one(store) -> None:
    at = H.wall(store)
    page = _page(store, "garden", "garden", "First line.", at + 10.0)
    stale = dict(page, gist="Older line.", ts=at)
    assert pages.write_index(store, stale) is False
    assert store.get("state", pages.index_key("garden"))["json"]["card"] == "First line."


def _tool():
    path = ROOT / "tools/catch_up_941_page_index.py"
    spec = importlib.util.spec_from_file_location("catch_up_941_page_index", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_catch_up_builds_the_index_dry_first_refused_live_and_idempotent(tmp_path) -> None:
    db = tmp_path / "catch-up-941.db"
    with Store.open(db) as store:
        at = H.wall(store)
        _page(store, "garden", "garden", "He is planting garlic this fall.", at)
        _page(store, "fence", "fence", "The fence is leaning.", at)
        #: Pages written before 941: no index rows.
        for pid in ("garden", "fence"):
            store._conn.execute("DELETE FROM state WHERE key = ?", (pages.index_key(pid),))
        store._conn.commit()
        assert memory.his_subject_cards(store, "") == []
    tool = _tool()
    dry = tool.run(str(db), apply=False)
    assert dry["dry_run"] and dry["pages"] == 2 and dry["missing"] == 2 and dry["to_write"] == 2
    with Store.open(db) as store:
        assert pages.page_index(store) == [], "the dry run wrote"
    with pytest.raises(SystemExit, match="refused"):
        tool.run(str(db), apply=True, active=lambda: "active")
    done = tool.run(str(db), apply=True, active=lambda: "inactive")
    assert done["written"] == 2
    again = tool.run(str(db), apply=False)
    assert again["to_write"] == 0 and again["index_held"] == 2
    with Store.open(db) as store:
        assert sorted(memory.his_subject_cards(store, "")) == [
            "He is planting garlic this fall.", "The fence is leaning."]
