"""BRIEF 772b (personality.md 7.2): A PENDING LINK WHOSE OTHER PAGE IS MERGED
OR FORGOTTEN IS WITHDRAWN.

772's re-screen collects a pending pair only when both pages are listed, and
runs once; on 12-04 it left 1155 pending pairs that name a merged or
forgotten page, never to be looked at again. The page vectors' nightly step
(`page_vectors.embed_pages`) now runs `page_links.withdraw_not_live` every
night: each pending proposal whose other page is not live is withdrawn from
both rows where they exist, with ONE `page.link_withdrawn` row naming its own
rule (`NOT_LIVE_RULE`), which 772's run-once check does not read as its own.

Each arm failed on the code before the brief.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.context import page_vectors
from brain.store import Store
from mind.common import append_ledger

from mind import page_links, pages
from tests.rules import pages_harness as H
from tests.rules.test_772_a_link_stands_out_for_both_pages import FIVE, at_angle, carded, pending


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-772b.db") as handle:
        yield handle


def five_with_vectors(store) -> tuple[float, dict[str, str], dict[str, list[float]]]:
    """The five pages of 772, each with its vector held as the nightly step
    reads it (`page_vectors.vectors`), so no embed is needed."""
    at, ids = carded(store, FIVE)
    vectors = {ids[n]: at_angle(t) for n, t in FIVE.items()}
    for pid, vector in vectors.items():
        page = pages.load_page(store, pid)
        store.set("state", page_vectors.vector_key(pid), {"json": {
            "page": pid, "card_at": page.get("card_at"), "at": at, "vector": vector}},
            writer="test")
    return at, ids, vectors


def night(store, now: float) -> dict:
    return asyncio.run(page_vectors.embed_pages(store, None, now=now))


def mark(store, pid: str, **fields) -> None:
    page = pages.load_page(store, pid)
    page.update(fields)
    pages.save_page(store, page, now=H.wall(store))


def withdrawn_rows(store, rule: str) -> list[dict]:
    return [r for r in H.events(store, pages.EV_LINK_WITHDRAWN) if r.get("rule") == rule]


def standing_and_dead(store, **dead):
    """X with A (both live, standing out) and X with Y pending; then Y is
    marked as `dead` says (merged or forgotten), its row still holding X."""
    at, ids, vectors = five_with_vectors(store)
    x, y, a = ids["Xanthe"], ids["Yestin"], ids["Alaric"]
    assert page_links.propose_pair(store, x, a, 0.9988, now=at)
    assert page_links.propose_pair(store, x, y, 0.8776, now=at)
    mark(store, y, **dead)
    assert y in pending(store, x) and x in pending(store, y), "the control: pending on both"
    return at, ids, vectors


def assert_withdrawn_from_both(store, x: str, y: str) -> None:
    assert y not in pending(store, x) and x not in pending(store, y), "withdrawn from both"
    for pid, other in ((x, y), (y, x)):
        assert other not in (pages.load_page(store, pid).get("refused_links") or ()), (
            "a withdrawal is not a refusal")


def test_a_pending_proposal_to_a_merged_page_is_withdrawn_from_both_rows(store) -> None:
    at, ids, _ = standing_and_dead(store, merged_into="elsewhere")
    x, y, a = ids["Xanthe"], ids["Yestin"], ids["Alaric"]
    kept_n = (pending(store, x)[a], pending(store, a)[x])

    night(store, at + 10.0)

    assert_withdrawn_from_both(store, x, y)
    assert (pending(store, x)[a], pending(store, a)[x]) == kept_n, "live-live pair stays"


def test_a_pending_proposal_to_a_forgotten_page_is_withdrawn(store) -> None:
    at, ids, _ = standing_and_dead(store, forgotten=True)
    x, y, a = ids["Xanthe"], ids["Yestin"], ids["Alaric"]

    night(store, at + 10.0)

    assert_withdrawn_from_both(store, x, y)
    assert a in pending(store, x) and x in pending(store, a)


def test_a_pending_proposal_to_a_page_absent_from_the_store_is_withdrawn(store) -> None:
    at, ids, _ = five_with_vectors(store)
    x, a = ids["Xanthe"], ids["Alaric"]
    assert page_links.propose_pair(store, x, a, 0.9988, now=at)
    page = pages.load_page(store, x)
    page["proposals"] = [*page["proposals"], {"to": "ghost", "score": 0.9, "at": "x", "n": 9}]
    pages.save_page(store, page, now=at)
    assert pages.load_page(store, "ghost") is None

    night(store, at + 10.0)

    assert "ghost" not in pending(store, x), "the absent one goes"
    assert a in pending(store, x) and x in pending(store, a), "the live one stays"
    (row,) = withdrawn_rows(store, page_links.NOT_LIVE_RULE)
    assert row["count"] == 1 and row["pages"] == [x]


def test_the_row_carries_the_count_and_its_own_rule_once_a_night(store) -> None:
    at, ids, _ = standing_and_dead(store, merged_into="elsewhere")
    x, y = ids["Xanthe"], ids["Yestin"]

    night(store, at + 10.0)

    (row,) = withdrawn_rows(store, page_links.NOT_LIVE_RULE)
    assert row["rule"] == page_links.NOT_LIVE_RULE == "other_page_not_live"
    assert page_links.NOT_LIVE_RULE != page_links.STANDS_OUT_RULE
    assert row["count"] == 1 and row["pages"] == sorted([x, y])
    assert row["pending"] == 2 and row["left"] == 1
    before = H.events(store, pages.EV_LINK_WITHDRAWN)

    night(store, at + 20.0)

    assert H.events(store, pages.EV_LINK_WITHDRAWN) == before, "nothing to withdraw, no row"


def test_the_rescreen_runs_once_beside_it_not_tripped_by_its_row(store) -> None:
    at, ids, vectors = five_with_vectors(store)
    x, y = ids["Xanthe"], ids["Yestin"]
    #: Another rule's withdrawal row is on the ledger before 772's first run.
    append_ledger(store, pages.LEDGER_SOURCE, {
        "event": pages.EV_LINK_WITHDRAWN, "count": 1, "rule": "other_page_not_live",
        "at": at}, writer=page_links.WRITER)
    assert page_links.propose_pair(store, x, y, 0.8776, now=at)

    page_links.propose(store, vectors, now=at + 10.0)

    assert y not in pending(store, x), "772's re-screen still ran"
    assert len(withdrawn_rows(store, page_links.STANDS_OUT_RULE)) == 1
    assert page_links.propose_pair(store, x, y, 0.8776, now=at + 15.0)

    page_links.propose(store, vectors, now=at + 20.0)

    assert y in pending(store, x), "and only once"
    assert len(withdrawn_rows(store, page_links.STANDS_OUT_RULE)) == 1
