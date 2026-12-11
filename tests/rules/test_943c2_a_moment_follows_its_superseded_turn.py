"""BRIEF 943 (c2, decision 393): a marked moment STANDS (its diary; unfiling
it from a page says only the page was wrong), except that a moment whose
MARKED TURN was superseded follows the turn out of `_recall_moments`. The
exclusion is a query-time join on `turns.superseded_by` through `turns_run`
over the moments that matched, so nothing is stored and nothing is caught
up. A moment with no run (the mind's own, `residents.admit_moment`) stands.

Real store (tmp); seen RED on 525216efe (the superseded run's moment was
returned).
"""

from __future__ import annotations

import time
from collections import Counter

import pytest
from brain.store import Store
from brain.tools import memory

from mind import pages
from tests.rules.live_state import no_live_state_dir  # noqa: F401

WRITER = "tests.943c2"
SESSION = "bench-943c2"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-943c2.db") as handle:
        yield handle


def _turn(store, seq: int, text: str) -> int:
    return store.append("turns", {"session_id": SESSION, "turn_seq": seq, "role": "user",
                                  "text": text, "source": "voice", "run_id": f"run-{seq}"},
                        writer=WRITER)


def _moment(store, text: str, run_id: str | None) -> int:
    return store.append("ledger", {"source": "memory", "json": {
        "event": memory.MOMENT_EVENT, "family": "memory", "run_id": run_id,
        "session_id": SESSION if run_id else None, "moment": text,
        "significance": "notable", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ")}},
        writer=WRITER)


def _lines(store) -> list[str]:
    return memory._recall_moments(store, "memory", "kettle", None, Counter())


def test_a_moment_whose_marked_turn_was_superseded_leaves_and_the_rest_stand(store):
    first = _turn(store, 1, "the kettle is")
    second = _turn(store, 2, "the kettle is broken again")
    _moment(store, "he said the kettle (first try)", "run-1")
    _moment(store, "he told me the kettle broke again", "run-2")
    _moment(store, "I thought about the kettle on my own", None)
    assert len(_lines(store)) == 3
    assert store.mark_superseded(["run-1"], by=second, session_id=SESSION,
                                 writer=WRITER) == [first]
    lines = _lines(store)
    assert not any("first try" in line for line in lines), lines
    assert any("broke again" in line for line in lines)
    assert any("on my own" in line for line in lines)


def test_a_moment_unfiled_from_a_page_stands(store):
    _turn(store, 3, "the kettle")
    rid = _moment(store, "the kettle whistled", "run-3")
    page = pages.empty_page("kettle")
    page["name"] = "kettle"
    ref = f"moment:{rid}"
    page["members"] = [{"ref": ref, "kind": pages.K_MOMENT, "text": "the kettle whistled"}]
    assert pages.save_page(store, page, now=time.time())
    pages.withdraw(store, ref, now=time.time() + 1)
    assert any("whistled" in line for line in _lines(store))


def test_the_join_reads_only_the_matched_runs_by_the_run_index(store):
    plan = " ".join(str(r[-1]) for r in store.read_sql(
        "EXPLAIN QUERY PLAN SELECT run_id FROM turns WHERE run_id IN ('a', 'b') "
        "AND role = 'user' AND superseded_by > 0"))
    assert "turns_run" in plan, plan
