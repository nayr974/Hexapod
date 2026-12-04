"""BRIEF 766 (10): a told story stays told.

The told flag lived only in a state entry; the entries are capped at `KEPT`
and a story the cap let go was rebuilt from the day's rows UNTOLD, so it could
stand and be told again. And a failed read of the day's rows pruned every
entry but the standing one. Now the told hashes are kept apart from the cap,
and a failed read prunes nothing.
"""

from __future__ import annotations

import time

import pytest
from brain.store import Store

from mind import feed


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


def _stories(store, first: int, count: int, *, at: float) -> list[str]:
    entries = [{"hash": f"h{i:03d}", "text": f"Story number {i} happened today in town.",
                "order": i} for i in range(first, first + count)]
    feed.record_stories(store, entries, run_at=at, sha=f"s{first}")
    return [e["hash"] for e in entries]


def test_a_told_story_the_cap_let_go_is_not_rebuilt_untold(store):
    now = time.time()
    hashes = _stories(store, 0, 45, at=now - 600.0)
    feed.take_summary(store, now=now)
    kept = {e["hash"] for e in feed.load(store)["entries"]}
    told_h = hashes[10]
    assert told_h in kept
    assert feed.told(store, f"feed.{told_h}", now=now + 10.0)
    #: Ten more stories: the cap lets the told one go, then a take rebuilds it.
    _stories(store, 45, 10, at=now - 300.0)
    for k in range(3):
        feed.take_summary(store, now=now + 20.0 + k)
        state = feed.load(store)
        again = [e for e in state["entries"] if e["hash"] == told_h]
        assert all(e.get("told_at") for e in again), f"take {k}: rebuilt untold: {again}"
        assert state["standing"] != told_h, f"take {k}: a told story stands again"


def test_a_failed_read_of_the_days_rows_prunes_nothing(store, monkeypatch):
    now = time.time()
    _stories(store, 0, 5, at=now - 600.0)
    feed.take_summary(store, now=now)
    before = feed.load(store)
    assert len(before["entries"]) == 5

    def broken(*_a, **_kw):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(store, "read_sql", broken)
    feed.take_summary(store, now=now + 60.0)
    monkeypatch.undo()
    after = feed.load(store)
    assert [e["hash"] for e in after["entries"]] == [e["hash"] for e in before["entries"]]
    assert after["fetch"] == before["fetch"]
