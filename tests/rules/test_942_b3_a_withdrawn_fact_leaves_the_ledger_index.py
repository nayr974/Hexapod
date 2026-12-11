"""BRIEF 942 (b3, decision 393): a withdrawn fact's `remember_fact` row
leaves recall's ledger index (`ledger_recall_fts`) by trigger (migration
0036) when its withdrawal row is written, so the ledger leg's k by rank is
taken from standing facts only. The `ledger` rows stay for the off-turn
readers. A fact told again after it stays; a second withdrawal deletes
nothing (the index's integrity holds). The catch-up
(`tools/catch_up_942_withdrawn_facts.py`) removes the rows withdrawn before:
dry run by default, `--apply` refused while the brain is active, idempotent.

Real store (tmp); no engine.
"""

from __future__ import annotations

import importlib.util
import math
import time
from pathlib import Path

import pytest
from brain.store import Store

from tests.rules.live_state import no_live_state_dir  # noqa: F401

WRITER = "tests.942b3"
ROOT = Path(__file__).resolve().parents[2]
QUERY = "does Ryan drink green tea every morning"
GONE = "fact.ryan.pref.k1"
KEPT = "fact.ryan.pref.k2"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-942b3.db") as handle:
        yield handle


def _remember(store, key: str, fact: str) -> int:
    return store.append("ledger", {"source": "memory", "json": {
        "event": "remember_fact", "key": key, "fact": fact, "who": "ryan",
        "session_id": "bench-942"}}, writer=WRITER)


def _withdraw(store, key: str) -> int:
    return store.append("ledger", {"source": "memory", "json": {
        "event": "fact.retracted", "key": key, "why": "wrong", "session_id": "bench-942"}},
        writer=WRITER)


def _leg(store, k: int) -> list[int]:
    from brain.context.recall import _ledger_fts_leg

    return [h.source_id for h in _ledger_fts_leg(store, QUERY, k)]


def _indexed(store, token: str = "remember") -> int:
    return store.read_sql("SELECT count(*) FROM ledger_recall_fts "
                          "WHERE ledger_recall_fts MATCH ?", (token,))[0][0]


def _intact(store) -> None:
    #: The index's own structure (rank 0: an external-content index holds a
    #: subset of `ledger` by design, so the content comparison never applies).
    store._conn.execute("INSERT INTO ledger_recall_fts (ledger_recall_fts) "
                        "VALUES ('integrity-check')")


def test_a_withdrawn_fact_nearer_the_words_is_absent_and_the_standing_one_present(store):
    gone = _remember(store, GONE, "Ryan drinks green tea every morning")
    kept = _remember(store, KEPT, "Ryan drinks coffee most mornings")
    _withdraw(store, GONE)
    got = _leg(store, 1)
    assert got == [kept], f"the withdrawn fact {gone} took the k: {got}"
    assert gone not in _leg(store, 10)
    #: The record keeps it.
    assert store.query("ledger", where={"id": gone})
    _intact(store)


def test_told_again_after_it_stays_and_a_second_withdrawal_deletes_nothing(store):
    _remember(store, GONE, "Ryan drinks green tea every morning")
    _withdraw(store, GONE)
    again = _remember(store, GONE, "Ryan drinks green tea every morning again")
    assert again in _leg(store, 5)
    _withdraw(store, KEPT)
    _withdraw(store, GONE)
    _withdraw(store, GONE)
    assert again not in _leg(store, 5)
    _intact(store)


def test_rows_and_time_do_not_follow_ten_thousand_withdrawn_rows(store):
    kept = [_remember(store, f"{KEPT}{i}", f"Ryan drinks coffee most mornings {i}")
            for i in range(5)]

    def best() -> float:
        out = math.inf
        for _ in range(9):
            t0 = time.perf_counter()
            _leg(store, 5)
            out = min(out, time.perf_counter() - t0)
        return out

    base = best()
    #: One fact restated ten thousand times, then withdrawn.
    for i in range(10_000):
        _remember(store, GONE, f"Ryan drinks green tea every morning, said {i}")
    _withdraw(store, GONE)
    got = _leg(store, 5)
    assert sorted(got) == kept, got
    #: Rows the index holds for the search: the standing facts only.
    assert _indexed(store) == 5
    #: FTS5 keeps a delete as a tombstone until its segments merge (its
    #: automerge, as writes come); merged, the search reads standing rows.
    store._conn.execute("INSERT INTO ledger_recall_fts (ledger_recall_fts) "
                        "VALUES ('optimize')")
    assert best() < base * 3 + 0.002
    #: The off-turn readers keep every row.
    assert len(store.query("ledger", where={"source": "memory"})) == 10_006
    _intact(store)


def _tool():
    spec = importlib.util.spec_from_file_location(
        "catch_up_942_withdrawn_facts", ROOT / "tools/catch_up_942_withdrawn_facts.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_catch_up_removes_the_rows_withdrawn_before_dry_refused_idempotent(tmp_path):
    path = tmp_path / "hexapod-942b3-catch.db"
    with Store.open(path) as store:
        #: Withdrawn before 0036's trigger.
        store._conn.execute("DROP TRIGGER ledger_recall_fts_withdrawn")
        store._conn.execute("DELETE FROM ledger_recall_never "
                            "WHERE event IN ('fact.retracted', 'fact.superseded')")
        gone = [_remember(store, f"{GONE}{i}", "Ryan drinks green tea every morning")
                for i in range(3)]
        kept = _remember(store, KEPT, "Ryan drinks coffee most mornings")
        for i in range(3):
            _withdraw(store, f"{GONE}{i}")
        assert _indexed(store) == 4
    tool = _tool()
    dry = tool.run(str(path), apply=False)
    #: Three facts' rows and their three withdrawal rows.
    assert dry["dry_run"] and dry["to_remove"] == 6 and dry["keys_withdrawn"] == 3
    with pytest.raises(SystemExit, match="refused"):
        tool.run(str(path), apply=True, active=lambda: "active")
    assert tool.run(str(path), apply=True, active=lambda: "inactive")["removed"] == 6
    assert tool.run(str(path), apply=False)["to_remove"] == 0
    assert tool.run(str(path), apply=True, active=lambda: "inactive")["removed"] == 0
    with Store.open(path) as store:
        assert _indexed(store) == 1 and _leg(store, 5) == [kept]
        assert all(store.query("ledger", where={"id": g}) for g in gone)
        _intact(store)
