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
#: 02:00 America/Vancouver, inside the 23..8 quiet window (rule 106) -- the
#: hour task 201 stopped being an input. Asserted quiet by
#: `test_restless_ramps_inside_quiet_hours` rather than assumed, so a tzdata
#: or knob move cannot turn these tests into day-time readings in disguise.
NIGHT = at(2)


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
    #: BRIEF 705: an exchange is HIS line (`common.is_his_words`), so the row
    #: names his channel; the robot's own rows are the 705 test's.
    store.append("turns", {"session_id": "s", "role": "user", "source": "voice",
                           "text": "hi"}, writer="test")
    assert drives.read_last_exchange_ts(store) > 0


# ------------------------------------------------------------- restless


@pytest.mark.parametrize(
    ("idle_min", "hour", "expected"),
    [(0, 12, 0.0), (75, 12, 0.0), (142.5, 12, 0.5), (210, 12, 1.0), (400, 12, 1.0),
     #: TASK 201, 2026-10-16: the 02:00 rows used to be the one assertion
     #: pinning the night zero -- `(400, 2, 0.0)`. The hour is no longer an
     #: input, so each one now carries the ramp's own value and the four of
     #: them walk the ramp INSIDE quiet hours: below the start, at the start,
     #: midway, and past saturation.
     (0, 2, 0.0), (75, 2, 0.0), (142.5, 2, 0.5), (400, 2, 1.0)],
)
def test_restless_level(idle_min, hour, expected):
    """[rule 102, amended 2026-10-16] the ramp, whatever the hour.

    The night rows are the amendment: before task 201 the function returned
    0.0 inside quiet hours whatever the ramp said, and no damper replaced it.
    """
    now = at(hour)
    assert drives.restless_level(now - idle_min * 60, now) == pytest.approx(expected)


def test_restless_without_an_anchor_is_zero():
    """[rule 102] "0 if no `last_engaged_at`"."""
    assert drives.restless_level(None, NOON) == 0.0


def test_restless_ramps_inside_quiet_hours():
    """[rule 102, task 201] the need is a quantity at 03:00 too, not a switch.

    THE QUIET WINDOW IS ASSERTED FIRST, not assumed: if the bounds or tzdata
    moved, `NIGHT` would be a daytime instant and this test would read the
    day's ramp while claiming the night's -- the mirror of the fault the guard
    in `test_rearm_sequence`'s stage 5 was put there for. The disengagement is
    past `RESTLESS_AFTER_MIN`, which is what makes the reading non-zero and
    what the pre-201 function zeroed.
    """
    assert quiet_hours(NIGHT) is True, "NIGHT is not inside quiet hours any more"
    #: 142.5 min is the ramp's own midpoint (75 + (210 - 75) / 2), not 120 --
    #: the first draft of this line typed 120 and read 0.3333, which is the
    #: ramp being right about a number I had got wrong.
    assert drives.restless_level(NIGHT - 142.5 * 60, NIGHT) == pytest.approx(0.5)
    #: AND IT REACHES THE MULL'S CROSSING AT NIGHT, which is the whole point of
    #: 201: `drives.VALUE_PER_RESTLESS` 16.0 against the mull's cost, which is
    #: `moment.RUNG_COST[rows.RUNG_MULL]` 11.0
    #: (`brain/src/brain/social/moment.py:3022`), crosses at 0.6875 -- 167.8 min
    #: on the 75-to-210 ramp. The 16.0 is read from the constant so a change to
    #: it moves this line too; the 11.0 is a literal because a `mind` rules test
    #: does not import `brain.social`, and `tests/rules/test_social_value_scales.py`
    #: is where the two are multiplied out against each other.
    crossing = 11.0 / drives.VALUE_PER_RESTLESS
    idle_min = drives.RESTLESS_AFTER_MIN + crossing * (
        drives.RESTLESS_FULL_MIN - drives.RESTLESS_AFTER_MIN)
    assert idle_min == pytest.approx(167.8125)
    assert drives.restless_level(NIGHT - idle_min * 60, NIGHT) == pytest.approx(crossing)


def test_restless_without_an_anchor_is_zero_at_night_too():
    """[rule 102, task 201] the no-anchor branch SURVIVES the amendment.

    "No engagement ever recorded" is a different fact from night and keeps its
    own 0.0: there is no interval to ramp over, not a short one. Asserted
    inside quiet hours as well as at noon so the surviving branch cannot be
    mistaken for the removed one.
    """
    assert quiet_hours(NIGHT) is True
    assert drives.restless_level(None, NIGHT) == 0.0


def test_restless_level_does_not_read_the_hour():
    """[rule 102, task 201] the property: equal disengagement, equal level.

    ALL 24 HOURS, not a night sample against a day sample -- a closed class
    with a denominator, so "the hour is not an input" is a count (24 of 24)
    and not a shape to watch for. The expected value is the ramp itself,
    computed from the shared primitive, so this cannot pass by agreeing with a
    second copy of the same mistake.
    """
    idle_min = 142.5
    expected = ramp(idle_min, drives.RESTLESS_AFTER_MIN, drives.RESTLESS_FULL_MIN)
    readings = {
        hour: drives.restless_level(at(hour) - idle_min * 60, at(hour))
        for hour in range(24)
    }
    quiet = {hour for hour in range(24) if quiet_hours(at(hour))}
    assert quiet, "no hour of the day is inside quiet hours: the window is gone"
    assert [h for h, v in readings.items() if v != pytest.approx(expected)] == [], readings
    assert len(readings) == 24 and expected == pytest.approx(0.5)


def test_tick_carries_the_need_through_the_night(store):
    """[rules 97, 102; task 201] the writer's own chain, not just the function.

    `restless_level` -> `levels` -> `tick` is the whole production path to
    `state.mind.drives` (`residents.drives_tick`, every 600 s), so the night
    reading is asserted at the end of it: a 201 that fixed the leaf and left a
    second night condition anywhere above it would pass the tests above and
    still write 0.0 to the row the gate reads.
    """
    assert quiet_hours(NIGHT) is True
    mood.tick(store, NIGHT - 4 * 3600, inputs=mood.MoodInputs(present=()))
    assert drives.tick(store, NIGHT)["restless"] == pytest.approx(1.0)
    assert drives.levels(
        NIGHT, last_engaged_at=NIGHT - 142.5 * 60)["restless"] == pytest.approx(0.5)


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
                            #: BRIEF 705: the row carries its event; the read is by it.
                            "json": {"event": drives.PRESENCE_SAMPLE_EVENT,
                                     "ts": NOON - 600, "present": True, "deep_focus": False}},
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
