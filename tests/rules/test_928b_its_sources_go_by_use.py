"""BRIEF 928b: its own sources go BY USE, never by thresholds.

personality.md 4.4; brief 928's list was gated (three distinct days to be
listed, fourteen days unread to be dropped, 24 kept, 8 listed). Now each site
carries a `use` that a read raises by less the nearer it is to its limit and
that fades continuously unread; the list is the sites most used first. Each
test was seen RED on origin/main 31ddfe516 (928's gated list):

1. ten thousand reads in a simulated year leave use at or under its limit;
2. a year unread leaves it under 5% of its limit;
3. a source read weekly outranks one read once, a month ago;
4. no threshold gates listing (one read lists it; thirty sites are all
   listed; one unread past the old fourteen days is still listed);
5. an old row (its stored days) is migrated: its use is seeded from them.

Every instant is derived from a row the store stamped (no literal date).
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.store import Store
from mind.common import local_date

from mind import explore
from tests.rules.test_344_music_is_reached_for_not_executed import in_window

DAY = 86400.0
YEAR = 365 * DAY
LABEL = "jazz piano"


@pytest.fixture()
def now(tmp_path) -> float:
    """The store's own clock names the day: a real store, never `hexapod.db`."""
    with Store.open(tmp_path / "bench-928b.db") as handle:
        return in_window(handle)


def _read(state: dict[str, Any], site: str, at: float) -> None:
    explore.note_read(state, f"https://{site}/a", label=LABEL, now=at)


def test_ten_thousand_reads_in_a_year_stay_at_or_under_the_limit(now):
    state = explore.empty_state()
    step = YEAR / 10_000
    top = 0.0
    for i in range(10_000):
        _read(state, "example.org", now + i * step)
        u = explore.use_at(state["sources"]["example.org"], now + i * step)
        assert u <= explore.USE_LIMIT, (i, u)
        top = max(top, u)
    assert top > 0.95 * explore.USE_LIMIT, "a source read that often is near its limit"


def test_a_year_unread_leaves_use_under_five_percent(now):
    state = explore.empty_state()
    for i in range(365):
        _read(state, "example.org", now + i * DAY)
    entry = state["sources"]["example.org"]
    last = now + 364 * DAY
    assert explore.use_at(entry, last) > 0.5 * explore.USE_LIMIT
    assert explore.use_at(entry, last + YEAR) < 0.05 * explore.USE_LIMIT


def test_a_source_read_weekly_outranks_one_read_once_a_month_ago(now):
    state = explore.empty_state()
    end = now + 8 * 7 * DAY
    _read(state, "monthly.example.net", end - 30 * DAY)
    for week in range(8):
        _read(state, "weekly.example.org", now + week * 7 * DAY)
    assert explore.kept_sources(state, end) == ["weekly.example.org",
                                                "monthly.example.net"]


def test_no_threshold_gates_listing(now):
    for gone in ("RETURN_DAYS", "FADE_S", "SOURCES_MAX", "LIST_MAX"):
        assert not hasattr(explore, gone), f"{gone} is a gate"
    state = explore.empty_state()
    _read(state, "once.example.org", now)
    explore.fade(state, now)
    assert explore.kept_sources(state, now) == ["once.example.org"], \
        "one read is use, and the most used is shown"
    #: unread past the old fourteen days, it is less used, still listed
    later = now + 20 * DAY
    explore.fade(state, later)
    assert explore.kept_sources(state, later) == ["once.example.org"]
    #: thirty sites, each read: every one is listed (no 24 or 8)
    for i in range(30):
        _read(state, f"s{i}.example.org", later + i)
    explore.fade(state, later + 60)
    kept = explore.kept_sources(state, later + 60)
    assert len(kept) == 31 and kept[-1] == "once.example.org", kept
    #: storage tidies a site only once its use is under the floor
    gone = later + explore.USE_HL_S * 14
    dropped = explore.fade(state, gone)
    assert "once.example.org" in dropped and state["sources"] == {}


def test_an_old_rows_days_seed_its_use(now, tmp_path):
    days = [local_date(now - k * DAY) for k in (2, 1, 0)]
    with Store.open(tmp_path / "bench-928b-old.db") as store:
        explore.save(store, {"sources": {"example.org": {
            "url": "https://example.org/a", "days": days, "last": now,
            "about": [LABEL], "listed": True}}, "explored": {}})
        state = explore.load(store)
    entry = state["sources"]["example.org"]
    fresh = explore.empty_state()
    for k in (2, 1, 0):
        _read(fresh, "example.org", now - k * DAY)
    want = explore.use_at(fresh["sources"]["example.org"], now)
    assert explore.use_at(entry, now) == pytest.approx(want, rel=1e-4), entry
    assert "days" not in entry and "listed" not in entry, entry
    assert explore.kept_sources(state, now) == ["example.org"]
