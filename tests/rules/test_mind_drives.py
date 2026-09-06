"""Drives' rules: three levels, and the shared primitives underneath them.

`docs/rules/mind-affect.md` section 3 (rules 97-106), plus the two primitives
the section shares with mood (`ramp`, rule 104) and with every engine
(`quiet_hours`, rule 106). Rule ids are in each docstring as `[rules N, M]`.
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import quiet_hours, ramp, slug
from mind.drives import PresenceSample

from mind import drives, mood

TZ = ZoneInfo("America/Vancouver")


def at(hour: int, minute: int = 0, *, day: int = 7) -> float:
    return _dt.datetime(2026, 9, day, hour, minute, tzinfo=TZ).timestamp()


NOON = at(12)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def test_the_three_drives_and_no_rest():
    """[rule 97] "There is NO 'rest' drive (removed 2026-06-14 ...)"."""
    assert drives.DRIVES == ("social", "restless", "competence")
    assert "rest" not in drives.DRIVES
    assert "stimulation" not in drives.DRIVES   # renamed to `restless` 2026-06-14


def test_constants():
    """[rules 98, 99, 100, 102, 103, 105] the numbers, with their commits."""
    assert drives.SOCIAL_FULL_MIN == 120                 # `a81f083`: "was 240"
    assert drives.SOCIAL_ABSENT_RATE == 0.5
    assert drives.SOCIAL_DEEPFOCUS_RATE == 0.25          # `f0d578d`, deep focus
    assert drives.SOCIAL_LOOKBACK_S == 12 * 3600
    assert drives.SOCIAL_LEAD_S == 660
    assert drives.SOCIAL_INTERVAL_CAP_MIN == 30
    assert (drives.RESTLESS_AFTER_MIN, drives.RESTLESS_FULL_MIN) == (75, 210)
    assert drives.COMPETENCE_FULL_DAYS == 1.5            # "3->1.5 (Ryan: 3d under-eager)"
    assert (drives.CHRONIC_DAYS, drives.CHRONIC_WEIGHT_CAP_S, drives.CHRONIC_LAST_WEIGHT_S) == (
        7, 3600, 900,
    )


def test_restless_shares_moods_constants():
    """[rule 102] "mirror mood.py's ramp" -- one copy, not two."""
    assert (drives.RESTLESS_AFTER_MIN, drives.RESTLESS_FULL_MIN) == (
        mood.BORED_AFTER_MIN, mood.BORED_FULL_MIN,
    )


@pytest.mark.parametrize(
    ("value", "lo", "hi", "expected"),
    [(0, 75, 210, 0.0), (75, 75, 210, 0.0), (142.5, 75, 210, 0.5),
     (210, 75, 210, 1.0), (400, 75, 210, 1.0), (5, 5, 5, 1.0)],
)
def test_ramp(value, lo, hi, expected):
    """[rule 104] 0 at or below lo, 1 at or above hi, linear between."""
    assert ramp(value, lo, hi) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("hour", "start", "end", "quiet"),
    [
        (23, 23, 8, True), (2, 23, 8, True), (7, 23, 8, True), (8, 23, 8, False),
        (12, 23, 8, False), (22, 23, 8, False),
        (3, 1, 7, True), (8, 1, 7, False), (0, 1, 7, False),   # the same-day window
        (12, 5, 5, False),                                     # start == end: never
    ],
)
def test_quiet_hours_both_window_forms(hour, start, end, quiet):
    """[rule 106] the bug this constant exists to prevent.

    "some used the wrap-only form (TRUE 24/7 for a same-day window like 1-7 ->
    silently zeroed the social/restless drives)" (`1ebc791` 2026-06-22).
    """
    assert quiet_hours(at(hour), start=start, end=end) is quiet


# --------------------------------------------------------------- social


def test_social_level_walks_the_samples():
    """[rules 99, 100] two hours absent at half rate is one hour of debt."""
    start = at(12)
    samples = [PresenceSample(ts=start + i * 600, present=False) for i in range(13)]
    level = drives.social_level(samples, start + 7200, last_exchange_ts=start)
    assert level == pytest.approx(120 * 0.5 / 120)


def test_social_deep_focus_is_not_neglect():
    """[rule 99] "busy != neglecting ... ~4h absorbed silence -> ~0.5"."""
    start = at(9)
    samples = [
        PresenceSample(ts=start + i * 600, present=True, deep_focus=True) for i in range(25)
    ]
    level = drives.social_level(samples, start + 4 * 3600, last_exchange_ts=start)
    assert level == pytest.approx(0.5, abs=0.02)


def test_social_present_and_free_is_full_rate():
    """[rule 99] present and not absorbed accrues at 1.0."""
    start = at(9)
    samples = [PresenceSample(ts=start + i * 600, present=True) for i in range(13)]
    assert drives.social_level(samples, start + 7200, last_exchange_ts=start) == pytest.approx(1.0)


def test_social_quiet_hours_do_not_accrue():
    """[rules 99, 106] "quiet hours 0": the night owes nothing."""
    start = at(1)
    samples = [PresenceSample(ts=start + i * 600, present=False) for i in range(13)]
    assert drives.social_level(samples, start + 7200, last_exchange_ts=start) == 0.0


def test_social_interval_is_capped_at_thirty_minutes():
    """[rule 100] a gap in the samples is not evidence of two hours alone."""
    start = at(9)
    samples = [
        PresenceSample(ts=start, present=False),
        PresenceSample(ts=start + 7200, present=False),
    ]
    level = drives.social_level(samples, start + 7200, last_exchange_ts=start)
    assert level == pytest.approx(30 * 0.5 / 120)


def test_social_missing_deep_focus_reads_full_rate():
    """[rule 100] "rows without `deep_focus` read as full rate"."""
    start = at(9)
    rows = [PresenceSample(ts=start + i * 600, present=True, deep_focus=None) for i in range(7)]
    assert drives.social_rate(rows[0]) == drives.SOCIAL_PRESENT_RATE


def test_last_exchange_ts_bounds_the_window(store):
    """[rules 100, 101] the walk starts at the last exchange, not twelve hours back."""
    assert drives.read_last_exchange_ts(store) == 0.0
    store.append("turns", {"session_id": "s", "role": "user", "text": "hi"}, writer="test")
    assert drives.read_last_exchange_ts(store) > 0


# ------------------------------------------------------------- restless


@pytest.mark.parametrize(
    ("idle_min", "hour", "expected"),
    [(0, 12, 0.0), (75, 12, 0.0), (142.5, 12, 0.5), (210, 12, 1.0), (400, 12, 1.0),
     (400, 2, 0.0)],
)
def test_restless_level(idle_min, hour, expected):
    """[rule 102] the ramp, and zero in quiet hours."""
    now = at(hour)
    assert drives.restless_level(now - idle_min * 60, now) == pytest.approx(expected)


def test_restless_without_an_anchor_is_zero():
    """[rule 102] "0 if no `last_engaged_at`"."""
    assert drives.restless_level(None, NOON) == 0.0


# ----------------------------------------------------------- competence


@pytest.mark.parametrize(
    ("days", "expected"),
    [(0, 0.0), (0.75, 0.5), (1.5, 1.0), (5, 1.0)],
)
def test_competence_level(days, expected):
    """[rule 103] days since the newest growth timestamp over 1.5 days."""
    assert drives.competence_level([NOON - days * 86400], NOON) == pytest.approx(expected)


def test_competence_with_no_ledger_is_zero_not_half():
    """[rule 103] "a MISSING growth ledger must not fake a mid need"."""
    assert drives.competence_level([], NOON) == 0.0
    assert drives.competence_level([None], NOON) == 0.0


def test_competence_takes_the_latest_of_several():
    """[rule 103] curiosity pursuits and the goal date are one max, not two."""
    stamps = [NOON - 5 * 86400, NOON - 0.75 * 86400, NOON - 3 * 86400]
    assert drives.competence_level(stamps, NOON) == pytest.approx(0.5)


# -------------------------------------------------------------- chronic


def test_chronic_is_time_weighted():
    """[rule 105] "a daemon that's off overnight doesn't over/under-count"."""
    rows = [
        {"ts": NOON - 3600, "drives": {"social": 1.0, "restless": 0.0, "competence": 0.0}},
        {"ts": NOON - 900, "drives": {"social": 0.0, "restless": 1.0, "competence": 0.0}},
    ]
    out = drives.chronic(rows, NOON)
    # weights: 2700 s capped to 3600 -> 2700, then the last row's 900 s.
    assert out["social"] == pytest.approx(2700 / 3600)
    assert out["restless"] == pytest.approx(900 / 3600)


def test_chronic_caps_a_gap_at_an_hour():
    """[rule 105] a row followed by a six-hour gap is worth one hour."""
    rows = [
        {"ts": NOON - 6 * 3600, "drives": {"social": 1.0}},
        {"ts": NOON - 60, "drives": {"social": 0.0}},
    ]
    out = drives.chronic(rows, NOON)
    assert out["social"] == pytest.approx(3600 / (3600 + 900))


def test_chronic_window_and_empty():
    """[rule 105] rows outside the seven days do not count, and none is zero."""
    old = [{"ts": NOON - 8 * 86400, "drives": {"social": 1.0}}]
    assert drives.chronic(old, NOON) == dict.fromkeys(drives.DRIVES, 0.0)
    assert drives.chronic([], NOON) == dict.fromkeys(drives.DRIVES, 0.0)


def test_chronic_reads_the_mood_history_ledger(store):
    """[rules 71, 105] the levels come back out of the rows the mood tick wrote."""
    for index in range(3):
        mood.tick(store, NOON - (3 - index) * 900,
                  inputs=mood.MoodInputs(present=("ryan",), drives={"social": 0.5}))
    rows = drives.read_history(store, NOON)
    assert len(rows) == 3
    assert drives.chronic(rows, NOON)["social"] == pytest.approx(0.5)


# --------------------------------------------------------- the whole tick


def test_tick_reads_the_store_and_writes_nothing(store):
    """[rule 97] "Owns no state": the tick returns levels and leaves no row."""
    before = store.query("state")
    out = drives.tick(store, NOON)
    assert set(out) == set(drives.DRIVES)
    assert store.query("state") == before


def test_tick_reads_last_engaged_at_from_mood(store):
    """[discrepancy 3] the one drive that is not a function of the ledgers.

    `restless_level` reads `last_engaged_at`, which is mood state. The port
    makes the dependency explicit -- `levels()` takes it as an argument -- and
    the tick reads it from `state.mind.mood` rather than pretending otherwise.
    """
    mood.tick(store, NOON - 4 * 3600, inputs=mood.MoodInputs(present=()))
    assert drives.tick(store, NOON)["restless"] > 0


def test_presence_samples_are_perception_ledger_rows(store):
    """[rule 100] re-derived: `presence_samples.jsonl` is `source = "perception"`."""
    assert drives.read_presence_samples(store, NOON) == []
    store.append("ledger", {"source": "perception",
                            "json": {"ts": NOON - 600, "present": True, "deep_focus": False}},
                 writer="test")
    samples = drives.read_presence_samples(store, NOON)
    assert [(s.present, s.deep_focus) for s in samples] == [(True, False)]


def test_lane_election_constants():
    """[section 3 tail] the lanes and their thresholds, for Part C's election."""
    assert drives.LANE_OF_DRIVE == {
        "social": "connection", "restless": "stimulation", "competence": "growth",
    }
    assert (drives.LANE_ELECT_FLOOR, drives.LANE_HOLD_UNTIL) == (0.30, 0.25)
    assert (drives.LANE_STEAL_MARGIN, drives.LANE_DWELL_S) == (0.15, 300)
    assert drives.DRIVE_ACT_COOLDOWN_S == 1800
    assert (drives.BAND_HIGH_ON, drives.BAND_HIGH_OFF) == (0.7, 0.65)


def test_slug_is_the_one_normaliser():
    """[rule 111] lowercase, non-alphanumerics to spaces, trimmed.

    A **run** of non-alphanumerics becomes one space, not one space each: every
    consumer of `slug` compares whole words (rules 57, 114, 146), and a run of
    separators is a word boundary, not several. Recorded as a difference from
    the rule's literal "non-alphanumerics to spaces" in
    `docs/results/14-mind-slice-1.md`.
    """
    assert slug("The Smile — Wall_of Eyes!") == "the smile wall of eyes"
    assert slug("  Teapot  ") == "teapot"
    assert slug(None) == ""
