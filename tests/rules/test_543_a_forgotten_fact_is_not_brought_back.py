"""543 (planning's ruling, from 542's finding): a turn whose only tie to a
page is a fact he has since had forgotten is not a candidate for that page.

Route 3 (`pages.collect_matched`) matched his turns of the day against every
page's names. The turn in which he told a fact usually says the fact's own
words, so after `forget_fact` that turn was still filed to the fact's page as
a candidate, and the nightly card writer, shown it, could put the forgotten
fact back as a known line through it. Now a turn that told a forgotten fact
(the fact row's `run_id` is the run that answered the turn) is matched with
the forgotten facts' words taken out; a turn that still names the page on its
own words stays a candidate. No row is deleted or rewritten.
"""

from __future__ import annotations

import pytest
from brain.store import Store
from brain.tools.memory import FACT_RETRACTED

from mind import pages
from tests.rules import pages_harness as H


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-543-forgotten.db") as handle:
        yield handle


def _tell(store, turn_text: str, fact: str, *, run_id: str) -> tuple[int, str]:
    turn = H.his_turn(store, turn_text, run_id=run_id)
    got = H.call(store, "remember_fact", {"who": "Allison", "fact": fact, "kind": "relation"},
                 run_id=run_id)
    assert got["ok"], got
    return turn, str(got["key"])


def test_the_turn_that_told_a_fact_is_a_candidate_while_the_fact_stands(store) -> None:
    """The control: the matcher does put this turn on her page."""
    at = H.wall(store)
    turn, _ = _tell(store, "Allison is my partner", "Allison is his partner", run_id="run-a")

    H.run_pages(store, at)

    got = pages.member(pages.load_page(store, "allison"), f"t{turn}")
    assert got is not None and got["held"] == pages.HELD_CANDIDATE


def test_a_forgotten_facts_telling_turn_is_not_a_candidate(store) -> None:
    """Fails on 542's `collect_matched`: the turn was filed as a candidate."""
    at = H.wall(store)
    turn, key = _tell(store, "Allison is my partner", "Allison is his partner", run_id="run-a")
    assert H.call(store, "forget_fact", {"key": key})["ok"]
    before = H.raw_rows(store)

    H.run_pages(store, at)

    page = pages.load_page(store, "allison")
    assert f"t{turn}" not in H.refs(page) and f"t{turn}" not in (page.get("unfiled") or {})
    assert not [r for r in H.events(store, pages.EV_FILED) if r["ref"] == f"t{turn}"]
    H.unchanged(before, H.raw_rows(store))


def test_a_telling_turn_that_also_names_the_page_stays(store) -> None:
    """The fact's words do not name her ("She is his partner"); the turn
    does, on its own words, so it is still a candidate on her page."""
    at = H.wall(store)
    turn, key = _tell(store, "Allison is my partner", "She is his partner", run_id="run-b")
    assert H.call(store, "forget_fact", {"key": key})["ok"]

    H.run_pages(store, at)

    got = pages.member(pages.load_page(store, "allison"), f"t{turn}")
    assert got is not None and got["held"] == pages.HELD_CANDIDATE
    assert "allison" in got["words"]


def test_the_forgotten_status_is_forget_facts_own() -> None:
    assert pages.FACT_FORGOTTEN == FACT_RETRACTED
