"""A6 of the social-autonomy plan: night is energy, not a gate.

`BRAIN_REST_CIRCADIAN` (default OFF) turns the rest scalar's one-step
quiet-hours halving into a curve on local hour, and caps what a wake grants
by a ceiling that falls to 0.6 at the deep of the night.

WHAT COULD BE WRONG HERE AND WOULD BE SILENT

  * **The knob changing today's robot while off.** Off must be byte-identical:
    the same tau at every hour and a wake to exactly 1.0.
  * **The curve read in the wrong zone.** The scalar's default `localtime` is
    the process zone, which on gx10-1 is UTC; 03:00Z is 20:00 in Vancouver. The
    production path (nothing injected, knob on) is driven through the wall
    clock here, at an hour where UTC and Vancouver give different answers.
  * **A predicate right and the sequence wrong.** The sequence tests drive the
    WATCHER (the production ticker) through quiet -> drowsy -> wake -> drowsy
    with the hour advancing on the same clock, and read the `body.rest` rows.
  * **The ceiling pushed under the drowsy threshold** by a config, which would
    leave a woken robot drowsy on the spot.

Dates are derived from today, never literals; the curve reads only the hour,
and the DST test finds next year's transitions in the zone from the zone.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import math
import time as _time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.body.rest_watch import RestWatcher
from brain.row_keys import BODY_REST_EVENT, EVENT
from brain.turn import ManualClock
from brain.turn.gates import (
    MODE_ENFORCE,
    MODE_OFF,
    REST_CIRCADIAN_CURVE,
    REST_CIRCADIAN_TZ,
    REST_DROWSY_AT,
    GateConfig,
    RestScalar,
    circadian_mult,
)

TAU_MIN = 60.0
TAU_S = TAU_MIN * 60.0
ZONE = ZoneInfo(REST_CIRCADIAN_TZ)


# --------------------------------------------------------------------------
# harness
# --------------------------------------------------------------------------


def _today_at(hour: float) -> dt.datetime:
    """Today's date (in the zone) at `hour` local, as an aware datetime."""
    today = dt.datetime.now(ZONE).date()
    base = dt.datetime(today.year, today.month, today.day, tzinfo=ZONE)
    return base + dt.timedelta(seconds=hour * 3600.0)


def localtime_on(clock: ManualClock, hour: float):
    """A `localtime` that starts at `hour` today and advances with `clock`.

    The hour moves with the scalar's own monotonic clock, so a sequence that
    runs 16 minutes reads 16 minutes of local time, as the robot would.
    """
    start = _today_at(hour)
    t0 = clock.now()

    def localtime() -> _time.struct_time:
        return (start + dt.timedelta(seconds=clock.now() - t0)).timetuple()

    return localtime


def fixed(hour: float):
    moment = _today_at(hour).timetuple()
    return lambda: moment


def build(clock, *, localtime, circadian: bool, ledger=None, **knobs):
    """A watcher over a real `RestScalar`, the same shape as the watcher tests."""
    knobs.setdefault("rest_mode", MODE_ENFORCE)
    knobs.setdefault("rest_tau_min", TAU_MIN)
    config = dataclasses.replace(GateConfig(), rest_circadian=circadian, **knobs)
    scalar = RestScalar(config, clock, localtime=localtime)
    watcher = RestWatcher(
        scalar, push=lambda frame, session=None: 1, store=None, session_id="s1",
        ledger=ledger, clock=clock,
    )
    return watcher, scalar


def minutes_to_drowsy(watcher, scalar, clock, *, limit_s: float = 4 * 3600.0) -> float:
    """Tick the watcher every 20 s until W falls under drowsy; minutes taken."""
    t0 = clock.now()
    while scalar.w >= scalar.config.rest_drowsy_at:
        clock.advance(watcher.period_s)
        watcher.tick()
        assert clock.now() - t0 < limit_s, "never became drowsy"
    return (clock.now() - t0) / 60.0


# --------------------------------------------------------------------------
# the curve
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("hour", "mult"),
    [
        # every anchor
        (8.0, 1.0), (21.0, 1.0), (23.0, 2.0), (1.0, 4.0), (5.0, 4.0),
        # the day, flat
        (12.0, 1.0), (15.5, 1.0), (20.99, 1.0),
        # between anchors, fractional hours interpolate
        (22.0, 1.5), (22.5, 1.75), (0.0, 3.0), (23.5, 2.5), (0.5, 3.5),
        (3.0, 4.0), (6.5, 2.5), (7.0, 2.0), (7.75, 1.25),
    ],
)
def test_curve_at_anchors_and_between(hour, mult):
    assert circadian_mult(hour) == pytest.approx(mult, abs=1e-9)


def test_curve_constant_names_the_plan_anchors():
    """1x day, 2x at 23:00, 4x 01:00-05:00, 1x by 08:00, 1x until 21:00."""
    anchors = {h % 24: m for h, m in REST_CIRCADIAN_CURVE}
    assert anchors == {8.0: 1.0, 21.0: 1.0, 23.0: 2.0, 1.0: 4.0, 5.0: 4.0}


def test_scalar_reads_minutes_not_just_the_hour():
    clock = ManualClock(0.0)
    _, scalar = build(clock, localtime=fixed(22.5), circadian=True)
    assert scalar.tau_mult() == pytest.approx(1.75)
    assert scalar.tau_s() == pytest.approx(TAU_S / 1.75)


def test_zone_is_the_schedulers():
    """The curve's zone is the scheduler's (jobs.yaml) and the context's."""
    import yaml
    from brain.context.blocks import DEFAULT_TZ

    jobs = Path(__file__).resolve().parents[2] / "brain/src/brain/scheduler/jobs.yaml"
    assert yaml.safe_load(jobs.read_text())["timezone"] == REST_CIRCADIAN_TZ
    assert DEFAULT_TZ == REST_CIRCADIAN_TZ


# --------------------------------------------------------------------------
# knob off: today's scalar, exactly
# --------------------------------------------------------------------------


@pytest.mark.parametrize("hour", [0.0, 2.0, 3.0, 7.5, 8.0, 12.0, 21.5, 22.0, 23.0])
def test_knob_off_is_todays_tau_and_wake(hour):
    clock = ManualClock(0.0)
    _, scalar = build(clock, localtime=fixed(hour), circadian=False)
    quiet = hour >= 23 or hour < 8
    assert scalar.tau_s() == (TAU_S / 2.0 if quiet else TAU_S)
    assert scalar.tau_mult() == (2.0 if quiet else 1.0)
    assert scalar.wake_ceiling() == 1.0
    scalar.w = 0.2
    scalar.wake("name", now=0.0)
    assert scalar.w == 1.0


def test_knob_is_off_by_default_and_parsed_from_env():
    assert GateConfig().rest_circadian is False
    assert GateConfig.from_env({}).rest_circadian is False
    assert GateConfig.from_env({"BRAIN_REST_CIRCADIAN": "1"}).rest_circadian is True
    assert GateConfig.from_env({"BRAIN_REST_CIRCADIAN": "0"}).rest_circadian is False
    assert GateConfig.from_env({}).rest_circadian_tz == REST_CIRCADIAN_TZ


def test_knob_off_default_localtime_is_the_process_zone():
    """Off, nothing injected: `time.localtime`, as before."""
    scalar = RestScalar(GateConfig(), ManualClock(0.0))
    assert scalar.localtime is _time.localtime


# --------------------------------------------------------------------------
# the production path: nothing injected, the wall clock in the zone
# --------------------------------------------------------------------------


def test_production_path_reads_the_zone_not_utc():
    """03:00 in Vancouver is 10:00 or 11:00 UTC: 4x here, 1x if read in UTC."""
    wall = _today_at(3.0).timestamp()
    assert dt.datetime.fromtimestamp(wall, dt.UTC).hour in (10, 11)
    config = dataclasses.replace(GateConfig(), rest_mode=MODE_ENFORCE, rest_circadian=True)
    scalar = RestScalar(config, ManualClock(0.0), wall_clock=lambda: wall)
    assert scalar.tau_mult() == pytest.approx(4.0)
    assert scalar.wake_ceiling() == pytest.approx(0.6)
    noon = _today_at(12.0).timestamp()
    scalar = RestScalar(config, ManualClock(0.0), wall_clock=lambda: noon)
    assert scalar.tau_mult() == pytest.approx(1.0)
    assert scalar.wake_ceiling() == pytest.approx(1.0)


def test_unknown_zone_falls_back_and_boots():
    config = dataclasses.replace(
        GateConfig(), rest_circadian=True, rest_circadian_tz="Not/AZone"
    )
    wall = _today_at(3.0).timestamp()
    scalar = RestScalar(config, ManualClock(0.0), wall_clock=lambda: wall)
    assert scalar.tau_mult() == pytest.approx(4.0)


def _dst_transitions(year: int) -> list[dt.date]:
    """The dates in `year` on which the zone's UTC offset changes."""
    out = []
    day = dt.date(year, 1, 1)
    while day.year == year:
        noon = dt.datetime(day.year, day.month, day.day, 12, tzinfo=ZONE)
        prev = noon - dt.timedelta(days=1)
        if noon.utcoffset() != prev.utcoffset():
            out.append(day)
        day += dt.timedelta(days=1)
    return out


@pytest.mark.parametrize("which", [0, 1])
def test_dst_transition_day_is_sane(which):
    """Across a spring-forward and a fall-back, every 15 minutes of wall time:
    no crash, the multiplier within [1, 4], 4x across the 01:00 to 05:00
    plateau where both transitions land, and no jump bigger than the curve's
    steepest 15 minutes.

    THE YEAR IS A LITERAL AND MUST STAY ONE. This read `now.year + 1` until
    2026-10-01, when it began failing on both boxes: America/Vancouver has NO
    offset change after 2026-03-08 in tzdata 2026c -- British Columbia's
    permanent DST -- so `_dst_transitions(2027)` is empty and the
    `len(...) == 2` precondition is gone for this zone PERMANENTLY, not until
    next January. The Python `tzdata` package is not installed, so `zoneinfo`
    reads the host's `/usr/share/zoneinfo` and the suite's answer depends on a
    system package rather than on anything in this repo.

    The subject under test is THE CURVE ACROSS AN OFFSET CHANGE, which is a
    fact about the code and not about the calendar, so it is tested on a year
    that still has both transitions in every tzdata. Do not "modernise" this
    back to a computed year: a date a test derives from the clock is as fragile
    as one it hard-codes, and which is right depends on whether the subject is
    anchored to the calendar or to a fact about the world. This one is not.
    """
    #: 2025 has both transitions (2025-03-09, 2025-11-02) in every tzdata
    #: release; see the docstring before changing it.
    year = 2025
    transitions = _dst_transitions(year)
    assert len(transitions) == 2, transitions
    day = transitions[which]
    start = dt.datetime(day.year, day.month, day.day, tzinfo=ZONE) - dt.timedelta(days=1)
    wall = [start.timestamp()]
    config = dataclasses.replace(GateConfig(), rest_mode=MODE_ENFORCE, rest_circadian=True)
    scalar = RestScalar(config, ManualClock(0.0), wall_clock=lambda: wall[0])
    prev = None
    for _ in range(2 * 24 * 4):
        mult = scalar.tau_mult()
        local = dt.datetime.fromtimestamp(wall[0], ZONE)
        assert 1.0 <= mult <= 4.0
        if 1 <= local.hour < 5:
            assert mult == pytest.approx(4.0), local
        if 9 <= local.hour < 21:
            assert mult == pytest.approx(1.0), local
        if prev is not None:
            assert abs(mult - prev) <= 0.25 + 1e-9, local
        assert REST_DROWSY_AT + 0.2 <= scalar.wake_ceiling() <= 1.0
        prev = mult
        wall[0] += 15 * 60


# --------------------------------------------------------------------------
# sequences, through the watcher
# --------------------------------------------------------------------------


def test_sequence_at_three_am():
    """Quiet from W=1 to drowsy in ~15.7 min (tau 15 min); a wake to 0.6;
    drowsy again in ~8.1 min. The rows carry the curve's evidence."""
    rows: list[dict[str, Any]] = []
    clock = ManualClock(1_000.0)
    watcher, scalar = build(
        clock, localtime=localtime_on(clock, 3.0), circadian=True, ledger=rows.append
    )
    watcher.tick()
    assert scalar.w == 1.0

    first = minutes_to_drowsy(watcher, scalar, clock)
    assert first == pytest.approx(15.0 * math.log(1 / 0.35), abs=0.5)

    scalar.wake("name")
    assert scalar.w == pytest.approx(0.6)
    watcher.tick()
    assert not scalar.resting and scalar.depth == 0.0, "a woken robot is awake"

    second = minutes_to_drowsy(watcher, scalar, clock)
    assert second == pytest.approx(15.0 * math.log(0.6 / 0.35), abs=0.5)

    rest_rows = [r for r in rows if r.get(EVENT) == BODY_REST_EVENT]
    assert rest_rows, "the watcher wrote no body.rest row"
    for row in rest_rows:
        assert row["tau_mult"] == pytest.approx(4.0)
        assert row["wake_ceiling"] == pytest.approx(0.6)
        assert row["tau_s"] == pytest.approx(TAU_S / 4.0, abs=0.1)
        # the keys that were there before are still there
        assert {"reason", "w", "depth", "resting", "sent", "mode"} <= set(row)


@pytest.mark.parametrize("circadian", [False, True])
def test_sequence_at_noon_is_unchanged_by_the_knob(circadian):
    """The same sequence at 12:00: 63 min to drowsy, a wake to 1.0, 63 again,
    with the knob on or off."""
    rows: list[dict[str, Any]] = []
    clock = ManualClock(1_000.0)
    watcher, scalar = build(
        clock, localtime=localtime_on(clock, 12.0), circadian=circadian, ledger=rows.append
    )
    watcher.tick()
    first = minutes_to_drowsy(watcher, scalar, clock)
    assert first == pytest.approx(60.0 * math.log(1 / 0.35), abs=0.5)
    scalar.wake("name")
    assert scalar.w == 1.0
    second = minutes_to_drowsy(watcher, scalar, clock)
    assert second == pytest.approx(first, abs=0.5)
    rest_rows = [r for r in rows if r.get(EVENT) == BODY_REST_EVENT]
    assert rest_rows
    assert all(r["tau_mult"] == 1.0 and r["wake_ceiling"] == 1.0 for r in rest_rows)


def test_knob_off_at_three_am_is_the_old_halving():
    """Off at 03:00: tau halves (30 min), a wake gives 1.0 -- today's robot."""
    clock = ManualClock(1_000.0)
    watcher, scalar = build(clock, localtime=localtime_on(clock, 3.0), circadian=False)
    watcher.tick()
    first = minutes_to_drowsy(watcher, scalar, clock)
    assert first == pytest.approx(30.0 * math.log(1 / 0.35), abs=0.5)
    scalar.wake("name")
    assert scalar.w == 1.0


# --------------------------------------------------------------------------
# the ceiling's floor, and what a wake must not do
# --------------------------------------------------------------------------


@pytest.mark.parametrize("drowsy_at", [0.35, 0.5, 0.7, 0.9])
def test_ceiling_never_under_drowsy_plus_margin(drowsy_at):
    clock = ManualClock(0.0)
    _, scalar = build(
        clock, localtime=fixed(3.0), circadian=True,
        rest_drowsy_at=drowsy_at, rest_rest_at=0.15,
    )
    ceiling = scalar.wake_ceiling()
    assert ceiling >= min(1.0, drowsy_at + 0.2) - 1e-9
    assert ceiling <= 1.0
    scalar.w = 0.0
    scalar.wake("name", now=0.0)
    assert scalar.w >= drowsy_at, "a woken robot must not be drowsy"
    assert scalar.depth == 0.0


def test_a_wake_never_lowers_w():
    """At 03:00 with W 0.8 (a conversation still going), a wake keeps 0.8."""
    clock = ManualClock(0.0)
    _, scalar = build(clock, localtime=fixed(3.0), circadian=True)
    scalar.w = 0.8
    scalar.wake("spoke", now=0.0)
    assert scalar.w == pytest.approx(0.8)


def test_disabled_scalar_wakes_to_one():
    """Rest mode off holds the robot awake; the ceiling does not apply."""
    clock = ManualClock(0.0)
    _, scalar = build(clock, localtime=fixed(3.0), circadian=True, rest_mode=MODE_OFF)
    assert scalar.wake_ceiling() == 1.0
    scalar.tick(0.0)
    clock.advance(3600.0)
    scalar.tick()
    assert scalar.w == 1.0
