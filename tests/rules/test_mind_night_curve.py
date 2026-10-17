"""Task 212: the needs grow slower while the house sleeps.

`docs/architecture/personality.md` 5.2 and 5.4 -- a need is a quantity shaped by
the robot's energy, and night is energy and not a gate. RYAN-DECISIONS 86,
2026-10-17 00:52Z, verbatim: "I think we should slow them at night."

The stimulation need (`drives.restless_level`) and the connection need
(`drives.social_level`) divide their ramps by the ONE night curve the rest
scalar's circadian energy already reads (`mind.common.REST_CIRCADIAN_CURVE`,
moved there from `brain/turn/gates.py` by this task so there is a single owner
both packages can import). The division is INSIDE the time integral.

WHAT COULD BE WRONG HERE AND WOULD BE SILENT

  * **`elapsed / mult(now)` instead of the integral.** It reads plausibly and
    makes a CLIFF: at 22:59 a 299-minute idle is `ramp(299) = 1.0` and two
    minutes later `ramp(301) / 2.02 = 0.495`. Arm 1 measures the crossing
    INSTANT, which is the only reading that can tell an integral from a
    pointwise divide.
  * **A flattened curve.** Every number here comes out of the constants, so a
    curve quietly reduced to all-1x would move the crossing back onto the flat
    one. Arms 1, 2 and 3 each drive that mutant and assert it is caught, so the
    mutant's death is executable and not a sentence in a results file.
  * **The day slowed.** 08:00 to 21:00 is 1x, so the knob must be invisible
    there -- and "invisible" is asserted as exact float equality, not
    `approx`, because the whole claim is that the arithmetic is untouched.
  * **A knob that is declared and never consulted.** Arm 4 drives
    `MindLoop.tick_drives`, the production caller, in both positions, rather
    than asserting that `MindConfig` has a field.
  * **Two curves wearing one name.** Arm 5 counts the DEFINITION SITES by AST
    over both packages and prints its denominator, because a name grep matches
    imports, docstrings and test names (the 183 rule).
  * **A figure nobody can read a night from.** Arm 5 also asserts the
    multiplier reaches the append-only `mood_history` row, not only the
    `state.mind.drives` row, which is overwritten every ten minutes.

NOTHING HERE ASSIGNS A MULTIPLIER OR A BOUNDARY VALUE. Every state is reached by
driving the production path at a wall instant in the robot's zone; the crossings
are found by BISECTION on that path and compared against instants derived from
the constants, so a fixture can never sit on the comparison it is testing.

Instants are absolute epochs derived from one fixed local date, so
`make test-clock`'s offsets cannot move them; the date's window is asserted
free of a DST transition rather than assumed.
"""

from __future__ import annotations

import ast
import asyncio
import datetime as dt
import pathlib
from zoneinfo import ZoneInfo

import pytest
from brain.mind_loop import residents
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.social import rows
from brain.social.moment import RUNG_COST
from brain.store import Store
from mind.common import (
    DEFAULT_TZ,
    REST_CIRCADIAN_CURVE,
    circadian_effective_minutes,
    circadian_mult,
    local_hour_float,
)
from mind.drives import (
    RESTLESS_AFTER_MIN,
    RESTLESS_FULL_MIN,
    SOCIAL_FULL_MIN,
    VALUE_PER_RESTLESS,
    PresenceSample,
)

from mind import common, drives, mood

ZONE = ZoneInfo(DEFAULT_TZ)

#: **THE LIVE VALUE OF THE KNOB, AND THE FIXTURES USE IT** (the pipeline-default
#: rule: a knob that picks a code path is set in every test helper from the LIVE
#: value, read from the running process, never from the dataclass default).
#: `BRAIN_REST_CIRCADIAN=1` in gx10-1's brain child, read from the child's
#: environ by the one name at the 01:44Z restart, 2026-10-17 01:55Z. The
#: dataclass default is False and stays the way back; `_levels` below takes this
#: as its default so the arms exercise the robot that is running.
LIVE_CIRCADIAN = True

#: A date in the middle of this zone's permanent-DST stretch. Not picked blind:
#: `test_the_window_has_no_dst_transition_in_it` asserts the offset is constant
#: across every instant these arms use, so a tzdata move fails loudly here
#: instead of turning a night reading into a day one (the 2026-03-08 permanent
#: DST move already did that to `test_rest_circadian` once).
DAY = dt.date(2026, 7, 15)


def at(hour: float, *, day: dt.date = DAY) -> float:
    """A wall instant in the ROBOT's zone, as epoch seconds."""
    whole = int(hour)
    minute = int(round((hour - whole) * 60))
    return dt.datetime(day.year, day.month, day.day, whole, minute, tzinfo=ZONE).timestamp()


def local(ts: float) -> dt.datetime:
    return dt.datetime.fromtimestamp(ts, ZONE)


def hhmm(ts: float) -> str:
    return f"{local(ts):%Y-%m-%d %H:%M:%S}"


# --------------------------------------------------------------------------
# what the floor IS, derived -- never a literal
# --------------------------------------------------------------------------

#: The mull's price against what a full need is worth. `moment.py:2509`'s
#: `worth = value * VALUE_PER_RESTLESS` is the conversion and `RUNG_COST` is the
#: table it is spent in, so this ratio is the level the need must reach before
#: the inner life can be afforded at all.
FLOOR = RUNG_COST[rows.RUNG_MULL] / VALUE_PER_RESTLESS
#: And the EFFECTIVE minutes of disengagement that reaches it on the ramp.
NEED_MIN = RESTLESS_AFTER_MIN + FLOOR * (RESTLESS_FULL_MIN - RESTLESS_AFTER_MIN)


def test_the_floor_and_the_minutes_come_out_of_the_constants():
    """The derivation this file rests on, stated once and checked.

    Not a tautology: it pins the three constants the whole file's arithmetic
    depends on against each other, so a change to `RUNG_COST[RUNG_MULL]`,
    `VALUE_PER_RESTLESS` or the ramp bounds fails HERE with a readable message
    rather than as four unexplained crossing failures below.
    """
    assert RUNG_COST[rows.RUNG_MULL] == 11.0, RUNG_COST
    assert VALUE_PER_RESTLESS == 16.0
    assert (RESTLESS_AFTER_MIN, RESTLESS_FULL_MIN) == (75.0, 210.0)
    assert FLOOR == pytest.approx(0.6875), FLOOR
    assert NEED_MIN == pytest.approx(167.8125), NEED_MIN
    assert 0.0 < FLOOR < 1.0, (
        f"the mull's floor is {FLOOR}; outside (0, 1) no need can ever reach "
        f"it and every arm below would be measuring a saturation")


def test_the_window_has_no_dst_transition_in_it():
    """The guard that keeps these instants meaning what they say."""
    offsets = {
        local(at(0) + hour * 3600.0).utcoffset()
        for hour in range(-24, 60)
    }
    assert len(offsets) == 1, (
        f"the 84-hour window around {DAY} crosses a DST transition in "
        f"{DEFAULT_TZ} (offsets {sorted(map(str, offsets))}); pick a date "
        f"inside one offset or these arms read the wrong local hour")


# --------------------------------------------------------------------------
# the production path
# --------------------------------------------------------------------------


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def _anchor(store, anchor_ts: float) -> None:
    """Seed the one thing the stimulation need ramps from, through its WRITER.

    `mood.fresh_state` is what sets `last_engaged_at`, and `drives.tick` reads
    `state.mind.mood`'s field. Building the row by hand here would be the
    reader-invents-the-shape fault; one `mood.tick` at the anchor instant is
    the writer saying it.
    """
    mood.tick(store, anchor_ts, inputs=mood.MoodInputs(present=()))
    row = store.get("state", "mind.mood")
    got = (row or {}).get("json", {}).get("last_engaged_at")
    assert got == pytest.approx(anchor_ts), (
        f"the anchor did not land: `last_engaged_at` is {got!r}, not "
        f"{anchor_ts!r} -- every crossing below would be measured from the "
        f"wrong instant")


def _row(store, now: float, *, circadian: bool = LIVE_CIRCADIAN) -> dict:
    """One tick of the PRODUCTION writer: `residents.drives_tick`."""
    return residents.drives_tick(store, now, tz=DEFAULT_TZ, circadian=circadian)


def _restless(store, now: float, *, circadian: bool = LIVE_CIRCADIAN) -> float:
    return float(_row(store, now, circadian=circadian)["levels"]["restless"])


def _crossing(store, anchor_ts: float, *, circadian: bool, limit_h: float = 36.0):
    """The first instant the need reaches the floor, found on the live path.

    Bisection, so the fixture never has to solve the boundary: it brackets the
    crossing between an instant that is strictly below the floor and one that is
    at or above it, and the assertions compare the INSTANT against one derived
    from the constants. Returns None if the floor is never reached inside
    `limit_h`, which is a reading and not a failure (arm 1's flat/real pair
    needs to be able to say "never").
    """
    lo, hi = 0.0, limit_h * 3600.0
    if _restless(store, anchor_ts + hi, circadian=circadian) < FLOOR:
        return None
    assert _restless(store, anchor_ts + lo, circadian=circadian) < FLOOR, (
        "the need is already at the floor at the anchor itself; the bracket "
        "is not a bracket")
    for _ in range(34):          # 36 h / 2**34 is well under a millisecond
        mid = (lo + hi) / 2.0
        if _restless(store, anchor_ts + mid, circadian=circadian) >= FLOOR:
            hi = mid
        else:
            lo = mid
    return anchor_ts + hi


def _flatten(monkeypatch, *, mult: float = 1.0) -> None:
    """THE MUTANT: the curve forced flat, through the pieces the walk reads.

    `CIRCADIAN_PIECES` is derived from the curve at import, so patching the
    curve alone would leave the integral reading the real one -- which is
    exactly the "the mutant was never tested" shape. The pieces are rebuilt
    from a flat curve by the module's own builder, so the mutant exercises the
    same code the robot does.
    """
    flat = tuple((hour, mult) for hour, _ in REST_CIRCADIAN_CURVE)
    monkeypatch.setattr(common, "REST_CIRCADIAN_CURVE", flat)
    monkeypatch.setattr(common, "CIRCADIAN_PIECES", common._circadian_pieces(flat))


# --------------------------------------------------------------------------
# ARM 1 -- the night arm: a 23:00 anchor, driven to 08:00
# --------------------------------------------------------------------------


def test_arm_1_the_night_moves_the_crossing_from_0148_to_0740(store, monkeypatch):
    """A need anchored at 23:00 with nobody around crosses HOURS later.

    Both endpoints are derived from the constants and the curve, never typed:
    the flat crossing is `NEED_MIN` minutes after the anchor, and the real one
    is the instant at which the integral `dt / mult(t)` first reaches
    `NEED_MIN` minutes.
    """
    anchor = at(23)
    _anchor(store, anchor)

    flat_expected = anchor + NEED_MIN * 60.0
    flat = _crossing(store, anchor, circadian=False)
    assert flat is not None, "the need never reaches the floor at 1x"
    assert flat == pytest.approx(flat_expected, abs=1.0), (
        f"the 1x crossing is {hhmm(flat)}, not the derived "
        f"{hhmm(flat_expected)}: with the knob off the need is not the plain "
        f"ramp any more")

    #: The real-curve instant, derived by inverting the integral the same way
    #: the production path integrates it -- a SECOND route to the number, so
    #: the arm is not comparing the walk against itself.
    real_expected = _invert_integral(anchor, NEED_MIN)
    real = _crossing(store, anchor, circadian=True)
    assert real is not None, (
        f"the need never reached the floor within 36 h of {hhmm(anchor)} under "
        f"the real curve; the damper has become a door")
    assert real == pytest.approx(real_expected, abs=2.0), (
        f"the real-curve crossing is {hhmm(real)}, the derived instant is "
        f"{hhmm(real_expected)}")

    #: THE CLAIM: it MOVED, and by hours.
    delay_h = (real - flat) / 3600.0
    assert real > flat, (
        f"the night curve did not delay the crossing at all (flat "
        f"{hhmm(flat)}, real {hhmm(real)})")
    assert delay_h == pytest.approx(5.8766, abs=0.02), (
        f"the delay is {delay_h:.4f} h; the curve's own arithmetic over this "
        f"anchor gives 5.8766 h (01:48 -> 07:40 local)")
    assert local(flat).hour == 1 and local(flat).minute in (47, 48), hhmm(flat)
    assert local(real).hour == 7 and local(real).minute in (40, 41), hhmm(real)

    #: **AND `elapsed / mult(now)` IS REFUTED HERE.** A pointwise divide would
    #: put the crossing where `ramp(elapsed / mult) >= FLOOR`, i.e. at
    #: `NEED_MIN * mult(t)` minutes -- a different instant, and one that moves
    #: DISCONTINUOUSLY as the hour changes.
    pointwise = _restless_pointwise(anchor, real)
    integral = _restless(store, real, circadian=True)
    assert integral != pytest.approx(pointwise, abs=1e-6), (
        f"at {hhmm(real)} the integral and the forbidden "
        f"`elapsed / mult(now)` agree ({integral} vs {pointwise}); this arm "
        f"cannot tell them apart and the cliff would ship unseen")

    #: THE MUTANT: flatten the curve and the real crossing collapses onto the
    #: flat one, so this arm is the thing that catches it.
    _flatten(monkeypatch)
    mutant = _crossing(store, anchor, circadian=True)
    assert mutant == pytest.approx(flat_expected, abs=1.0), (
        f"with the curve flattened the crossing is {hhmm(mutant)}; it should "
        f"be the 1x instant {hhmm(flat_expected)}, which is what makes the "
        f"assertions above a test of the curve and not of the plumbing")


def _invert_integral(anchor: float, minutes: float) -> float:
    """The instant at which `minutes` EFFECTIVE minutes have accrued.

    An independent inversion of `circadian_effective_minutes`: the arm above
    compares the production path's crossing against this, so a bug shared
    between the two would have to be a bug in the integral itself, which the
    flat-curve mutant and the day arm pin from the other side.
    """
    lo, hi = 0.0, 72 * 3600.0
    for _ in range(50):
        mid = (lo + hi) / 2.0
        if circadian_effective_minutes(anchor, anchor + mid, tz=DEFAULT_TZ) >= minutes:
            hi = mid
        else:
            lo = mid
    return anchor + hi


def _restless_pointwise(anchor: float, now: float) -> float:
    """**THE FORBIDDEN FORM**, built here only so an arm can refute it."""
    from mind.common import ramp

    elapsed_min = (now - anchor) / 60.0
    return ramp(elapsed_min / circadian_mult(local_hour_float(now, DEFAULT_TZ)),
                RESTLESS_AFTER_MIN, RESTLESS_FULL_MIN)


def test_the_forbidden_pointwise_divide_makes_THE_NEED_FALL_and_the_integral_does_not():
    """**WHY `elapsed / mult(now)` IS FORBIDDEN, MEASURED -- AND NOT FOR THE
    REASON THE BRIEF GAVE.**

    Brief 212 forbade the pointwise divide on the grounds that it is a CLIFF:
    "at 22:59 the level is `ramp(299) = 1.0`; at 23:01 it would be
    `ramp(301) / 2.02 = 0.495`, halving the need in two minutes". That
    arithmetic does not hold for this curve, and the first version of this test
    asserted it and failed: `REST_CIRCADIAN_CURVE` rises LINEARLY from 1.0 at
    21:00 to 2.0 at 23:00, so `circadian_mult` at 22:59 is already 1.9917 (not
    about 1.0) and at 23:01 it is 2.0167. The curve is continuous, so
    `elapsed / mult(now)` is continuous too and there is no two-minute halving
    anywhere in it. Measured, 2026-10-17, and recorded rather than quietly
    rewritten, because a prohibition resting on arithmetic that does not
    reproduce is a prohibition the next reader will overturn.

    **THE PROHIBITION IS RIGHT, FOR A WORSE FAULT THAN A CLIFF: the pointwise
    form is NON-MONOTONE.** With an anchor at 17:00 and nobody in the room it
    reads 1.0000 at 21:00, 0.9259 at 22:00, 0.7778 at 23:00, 0.4815 at
    midnight and 0.3333 at 01:00 -- the need SHRINKING by two thirds across
    eight hours of being ignored, because the divisor under the whole elapsed
    span grows as the evening deepens. Then it climbs again at dawn. A need
    that falls while it is unmet is not a slower need, it is a different
    quantity; and a cliff at least announces itself at one instant, where this
    is wrong for four hours at a stretch.

    The integral cannot do it: every instant it adds is discounted at the rate
    in force while it was lived, and nothing already accrued can be re-rated.
    That is the whole structural difference and it is what this arm reads.
    """
    #: **TWO ANCHORS, EACH CHOSEN FOR WHAT IT MUST SHOW**, which is the
    #: where-a-wrong-rule-and-a-right-one-agree lesson: with a 21:00 anchor the
    #: forbidden form reads 0.0 at EVERY hour of the night (its divided span
    #: never leaves the ramp's dead zone below 75 min), so a single anchor
    #: would have made this arm pass on a clamp rather than on the property.
    #: 17:00 puts the forbidden form inside the ramp's live band all evening;
    #: 22:00 leaves the integral still climbing, so monotonicity is asserted
    #: over something that moves.
    fall_anchor = at(17)
    fall_grid = [fall_anchor + step * 900.0 for step in range(16, 41)]  # 21:00..03:00
    pointwise = [_restless_pointwise(fall_anchor, t) for t in fall_grid]
    assert 0.0 < min(pointwise) and max(pointwise) <= 1.0, (
        f"the forbidden form is clamped somewhere in {min(pointwise)}..."
        f"{max(pointwise)}; this anchor cannot show a fall and the arm would "
        f"pass on the ramp's dead zone")
    falls = [(hhmm(fall_grid[i]), pointwise[i - 1], pointwise[i])
             for i in range(1, len(fall_grid))
             if pointwise[i] < pointwise[i - 1] - 1e-12]
    assert falls, (
        "the forbidden `elapsed / mult(now)` form no longer falls anywhere "
        "between 21:00 and 03:00; the curve changed shape and the reason this "
        "form is forbidden needs re-deriving before the prohibition is quoted "
        "again")
    assert max(pointwise) - min(pointwise) > 0.3, (
        f"the forbidden form's range over the night is only "
        f"{max(pointwise) - min(pointwise)}; this arm is not discriminating")

    rise_anchor = at(22)
    rise_grid = [rise_anchor + step * 900.0 for step in range(1, 49)]   # to 10:00
    integral = [drives.restless_level(rise_anchor, t, circadian=True)
                for t in rise_grid]
    regressions = [(hhmm(rise_grid[i]), integral[i - 1], integral[i])
                   for i in range(1, len(rise_grid))
                   if integral[i] < integral[i - 1] - 1e-12]
    assert regressions == [], (
        f"the need FELL while nobody was in the room, at {regressions}; the "
        f"damper has been applied to the whole elapsed span at some instant "
        f"rather than inside the integral, which is the one shape brief 212 "
        f"forbids")
    #: AND IT IS NOT MONOTONE BY BEING FLAT: it must actually climb across the
    #: damped band, or `regressions == []` would pass on a need that had
    #: stopped growing -- and it must climb THROUGH the 4x plateau, which is
    #: where a damper misapplied as a door would have stalled it.
    assert integral[0] < 1.0 and integral[-1] == 1.0, (integral[0], integral[-1])
    plateau = [(t, v) for t, v in zip(rise_grid, integral, strict=True)
               if circadian_mult(local_hour_float(t, DEFAULT_TZ)) == 4.0]
    assert len(plateau) >= 8, len(plateau)
    assert plateau[-1][1] > plateau[0][1], (
        f"the need did not grow at all across the 4x plateau "
        f"({plateau[0][1]} -> {plateau[-1][1]}); the damper is a gate")


# --------------------------------------------------------------------------
# ARM 2 -- the dinner arm: a 21:00 anchor still reaches the floor by 08:00
# --------------------------------------------------------------------------


def test_arm_2_a_21_00_anchor_is_slowed_and_not_switched_off(store, monkeypatch):
    """THE LEVER SLOWS; IT DOES NOT CLOSE A DOOR.

    21:00 and not 18:00: an 18:00 anchor's flat crossing is 20:48, entirely
    inside the 1x day, so it is NON-DISCRIMINATING -- the curve cannot move it
    and the arm would pass against a damper that did nothing. 21:00's flat
    crossing (23:48) falls strictly inside the damped band so the lever has
    something to act on, and its real crossing is still before 08:00 so the
    arm can assert "slowed, not switched off" as two separate readings.
    """
    anchor = at(21)
    _anchor(store, anchor)

    flat_expected = anchor + NEED_MIN * 60.0
    flat = _crossing(store, anchor, circadian=False)
    real = _crossing(store, anchor, circadian=True)
    assert flat is not None and real is not None
    assert flat == pytest.approx(flat_expected, abs=1.0), hhmm(flat)

    #: THE FLAT CROSSING IS INSIDE THE DAMPED BAND -- asserted, not assumed,
    #: because that is the whole reason this anchor was chosen over 18:00.
    assert circadian_mult(local_hour_float(flat, DEFAULT_TZ)) > 1.0, (
        f"the 1x crossing {hhmm(flat)} falls where the curve is 1x, so this "
        f"anchor cannot discriminate a damper from no damper -- the 18:00 "
        f"case this arm exists to avoid")

    #: SLOWED.
    assert real > flat
    delay_h = (real - flat) / 3600.0
    assert delay_h == pytest.approx(4.0728, abs=0.02), f"{delay_h:.4f} h"
    assert local(flat).hour == 23 and local(flat).minute in (47, 48), hhmm(flat)
    assert local(real).hour == 3 and local(real).minute in (52, 53), hhmm(real)

    #: NOT SWITCHED OFF: the floor is still reached, and before the curve
    #: returns to 1x at 08:00.
    morning = at(8, day=DAY + dt.timedelta(days=1))
    assert real < morning, (
        f"the need anchored at dinner did not reach the floor until "
        f"{hhmm(real)}, after the curve is back at 1x ({hhmm(morning)}); the "
        f"damper has become a gate")
    assert _restless(store, morning, circadian=True) >= FLOOR

    #: THE MUTANT.
    _flatten(monkeypatch)
    mutant = _crossing(store, anchor, circadian=True)
    assert mutant == pytest.approx(flat_expected, abs=1.0), hhmm(mutant)


# --------------------------------------------------------------------------
# ARM 3 -- the day arm: 08:00 to 21:00 is byte-identical
# --------------------------------------------------------------------------

#: Every hour whose whole ramp window can sit inside the 1x band.
DAY_HOURS = (10, 11, 13, 15, 17, 19, 20)


@pytest.mark.parametrize("hour", DAY_HOURS)
def test_arm_3_the_day_is_byte_identical(store, hour):
    """Between 08:00 and 21:00 the knob changes NOTHING, to the last bit.

    `==` and not `approx`: the claim is that the arithmetic is untouched, and
    an `approx` here would pass a damper of 1.000001. The anchor is inside the
    same 1x stretch as `now`, asserted, so this is a reading about the curve's
    daytime value and not about a window that happens to average out.
    """
    now = at(hour)
    anchor = now - 90 * 60.0
    assert circadian_mult(local_hour_float(anchor, DEFAULT_TZ)) == 1.0
    assert circadian_mult(local_hour_float(now, DEFAULT_TZ)) == 1.0

    _anchor(store, anchor)
    off = _row(store, now, circadian=False)
    on = _row(store, now, circadian=True)
    assert on["levels"] == off["levels"], (
        f"at {hhmm(now)} the knob moved the levels: on {on['levels']} against "
        f"off {off['levels']}; the curve is 1x here and must be invisible")
    assert on["levels"]["restless"] == drives.restless_level(anchor, now), (
        "the day level is not the plain ramp any more")
    assert on["circadian_mult"] == 1.0, on["circadian_mult"]

    #: And the connection need too, on the same instants.
    samples = [PresenceSample(ts=anchor, present=True),
               PresenceSample(ts=now, present=True)]
    assert drives.social_level(samples, now, last_exchange_ts=anchor,
                               circadian=True) == drives.social_level(
        samples, now, last_exchange_ts=anchor, circadian=False)


def test_arm_3_a_mutant_that_slows_the_day_goes_red(store, monkeypatch):
    """The day arm's own discriminating power, driven.

    A curve at 2x everywhere -- which is "the damper leaked into the day" --
    must make the knob visible at a daytime hour. Without this the equalities
    above would also pass on a build where the circadian branch was never
    reached at all.
    """
    now, hour = at(13), 13
    anchor = now - 90 * 60.0
    _anchor(store, anchor)
    _flatten(monkeypatch, mult=2.0)
    off = _row(store, now, circadian=False)
    on = _row(store, now, circadian=True)
    assert on["levels"]["restless"] < off["levels"]["restless"], (
        f"a 2x curve at {hour}:00 left the day level unchanged "
        f"({on['levels']['restless']}); the day arm above is measuring "
        f"nothing")
    assert on["circadian_mult"] == 2.0, on["circadian_mult"]


# --------------------------------------------------------------------------
# ARM 4 -- the knob
# --------------------------------------------------------------------------


def test_arm_4_the_knob_is_an_allowlist_and_off_by_code_default():
    """`BRAIN_REST_CIRCADIAN` reaches `MindConfig` in the ALLOWLIST form.

    Not `app._flag`, which is a DENYLIST where a typo turns a knob ON. The
    three readings are the two positions and the typo.
    """
    assert MindConfig().rest_circadian is False, "the way back is the default"
    assert MindConfig.from_env({}).rest_circadian is False
    assert MindConfig.from_env({"BRAIN_REST_CIRCADIAN": "1"}).rest_circadian is True
    assert MindConfig.from_env({"BRAIN_REST_CIRCADIAN": "on"}).rest_circadian is True
    assert MindConfig.from_env({"BRAIN_REST_CIRCADIAN": "flase"}).rest_circadian is False, (
        "a typo turned the knob ON: this is being read through a denylist")


@pytest.mark.parametrize("knob", [False, True])
def test_arm_4_the_production_caller_threads_the_knob(store, knob):
    """`MindLoop.tick_drives` -- the CALLER, not the field.

    A knob declared and read is not a knob consulted. This drives the real
    coroutine the scheduler calls and reads the row it wrote, in both
    positions, at a 4x hour where the two must differ.
    """
    night = at(3, day=DAY + dt.timedelta(days=1))
    anchor = night - 150 * 60.0
    _anchor(store, anchor)
    assert circadian_mult(local_hour_float(night, DEFAULT_TZ)) == 4.0

    loop = MindLoop(store=store, gateway=None,
                    config=MindConfig(enabled=True, tz=DEFAULT_TZ,
                                      rest_circadian=knob),
                    clock=lambda: night)
    row = asyncio.run(loop.tick_drives())

    assert row["circadian_mult"] == (4.0 if knob else 1.0), (
        f"the row's multiplier is {row['circadian_mult']} with the knob "
        f"{knob}; `tick_drives` is not threading `rest_circadian`")
    plain = drives.restless_level(anchor, night)
    if knob:
        assert row["levels"]["restless"] < plain, (
            f"the knob is ON and the need read {row['levels']['restless']}, "
            f"the same as the undamped {plain}")
    else:
        assert row["levels"]["restless"] == plain, (
            f"the knob is OFF and the need read {row['levels']['restless']} "
            f"against the undamped {plain}; the way back is not exact")


def test_arm_4_off_is_201s_arithmetic_exactly_at_every_hour(store):
    """Knob off: the need is `ramp(elapsed_min)` at all 24 hours, bit for bit."""
    for hour in range(24):
        now = at(hour)
        anchor = now - 150 * 60.0
        assert drives.restless_level(anchor, now, circadian=False) == drives.restless_level(
            anchor, now), "the default of `circadian` is no longer False"
        from mind.common import ramp
        assert drives.restless_level(anchor, now, circadian=False) == ramp(
            150.0, RESTLESS_AFTER_MIN, RESTLESS_FULL_MIN), (
            f"at {hour}:00 the knob-off need is not the plain ramp")


def test_arm_4_off_keeps_the_connection_needs_quiet_hours_rule(store):
    """And the connection need's way back is today's zeroing, not 1x.

    Brief 212: "off, the curve is 1x and the needs grow as today". For the
    connection need "as today" is the quiet-hours ZEROING -- weighting a night
    interval by 1/1 would count it in full, which is a third behaviour nobody
    designed. So the branch is on the KNOB and not on the multiplier, and this
    is the reading that says so.
    """
    night = at(2, day=DAY + dt.timedelta(days=1))
    samples = [PresenceSample(ts=night - 1800.0, present=True),
               PresenceSample(ts=night, present=True)]
    assert common.quiet_hours(night - 1800.0, tz=DEFAULT_TZ) is True

    off = drives.social_level(samples, night, last_exchange_ts=night - 1800.0,
                              circadian=False)
    on = drives.social_level(samples, night, last_exchange_ts=night - 1800.0,
                             circadian=True)
    assert off == 0.0, (
        f"the knob-off connection need accrued {off} inside quiet hours; "
        f"today's zeroing is gone and the way back is not today")
    assert on > 0.0, (
        "the knob-on connection need is still zero inside quiet hours -- the "
        "hard night gate is still there and 86 has not been implemented; you "
        "cannot slow something that is already zero")
    #: AND IT IS SLOW: the 30 minutes of a 4x hour are worth 7.5.
    assert on == pytest.approx(7.5 / SOCIAL_FULL_MIN, rel=1e-9), on


# --------------------------------------------------------------------------
# ARM 5 -- the one-owner pin, by AST, and the row field
# --------------------------------------------------------------------------

SRC_ROOTS = (
    pathlib.Path(__file__).resolve().parents[2] / "brain" / "src",
    pathlib.Path(__file__).resolve().parents[2] / "mind" / "src",
)


def _ast_census() -> tuple[int, list[str], list[str], int]:
    """(files scanned, curve assignment sites, `circadian_mult` defs).

    **BY AST NODE, NOT BY GREP.** A name grep over these trees matches the
    import in `gates.py`, the docstrings that explain the move, and this file's
    own test names; only an `Assign` whose target is the name is a definition,
    and only a `FunctionDef` of that name is a reader's definition. The count
    of FILES SCANNED is returned and printed so the pin states its denominator
    -- a walk pointed at the wrong directory returns a clean 0 and reads
    exactly like a tree with no second copy.
    """
    scanned = 0
    curve_sites: list[str] = []
    fn_sites: list[str] = []
    for root in SRC_ROOTS:
        assert root.is_dir(), f"{root} is not a directory; the walk is blind"
        for path in sorted(root.rglob("*.py")):
            scanned += 1
            tree = ast.parse(path.read_text(), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, (ast.Assign, ast.AnnAssign)):
                    targets = ([node.target] if isinstance(node, ast.AnnAssign)
                               else list(node.targets))
                    for target in targets:
                        if isinstance(target, ast.Name) and (
                                target.id == "REST_CIRCADIAN_CURVE"):
                            curve_sites.append(f"{path}:{node.lineno}")
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if node.name == "circadian_mult":
                        fn_sites.append(f"{path}:{node.lineno}")
    return scanned, curve_sites, fn_sites, len(SRC_ROOTS)


def test_arm_5_the_night_curve_has_exactly_one_definition_site(capsys):
    """ONE OWNER, counted by AST over both packages, with its denominator.

    The 183 rule: a set two modules must agree on has ONE owner both import,
    and a test finds definition SITES by AST and reads VALUES by import.
    """
    scanned, curve_sites, fn_sites, roots = _ast_census()
    with capsys.disabled():
        print(f"\n  ARM 5 AST census: {scanned} .py files under {roots} src roots")
        print(f"  REST_CIRCADIAN_CURVE assignment sites: {curve_sites}")
        print(f"  circadian_mult FunctionDef sites:      {fn_sites}")

    assert scanned > 100, (
        f"only {scanned} files scanned under {[str(r) for r in SRC_ROOTS]}; "
        f"the walk is pointed at the wrong tree and its zeros mean nothing")
    assert len(curve_sites) == 1, (
        f"{len(curve_sites)} assignments of REST_CIRCADIAN_CURVE: "
        f"{curve_sites}. Two copies is two night curves wearing one name.")
    assert len(fn_sites) == 1, (
        f"{len(fn_sites)} definitions of circadian_mult: {fn_sites}")
    assert curve_sites[0].endswith("mind/src/mind/common.py:" + str(
        _lineno_of_curve())), curve_sites
    assert "/mind/src/mind/common.py:" in fn_sites[0], fn_sites

    #: AND THE VALUES, BY IMPORT: the rest scalar's namespace and the needs'
    #: owner are the SAME OBJECT, not two equal literals.
    from brain.turn import gates

    assert gates.REST_CIRCADIAN_CURVE is REST_CIRCADIAN_CURVE
    assert gates.circadian_mult is circadian_mult


def _lineno_of_curve() -> int:
    """Where the one assignment is, read from the file rather than typed."""
    path = pathlib.Path(common.__file__)
    tree = ast.parse(path.read_text(), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = ([node.target] if isinstance(node, ast.AnnAssign)
                       else list(node.targets))
            for target in targets:
                if isinstance(target, ast.Name) and target.id == "REST_CIRCADIAN_CURVE":
                    return node.lineno
    raise AssertionError("mind/common.py does not assign REST_CIRCADIAN_CURVE")


def test_arm_5_the_state_row_carries_the_multiplier(store):
    """`residents.drives_tick`'s row, which answers "what is it now"."""
    night = at(3, day=DAY + dt.timedelta(days=1))
    _anchor(store, night - 3600.0)
    row = _row(store, night, circadian=True)
    assert "circadian_mult" in row, sorted(row)
    assert row["circadian_mult"] == circadian_mult(
        local_hour_float(night, DEFAULT_TZ)) == 4.0

    #: and it is PERSISTED, not merely returned.
    stored = store.get("state", "mind.drives")
    assert stored["json"]["circadian_mult"] == 4.0, stored["json"]


def test_arm_5_the_append_only_row_carries_the_multiplier(store):
    """**AND THIS IS THE ONE A NIGHT CAN BE READ FROM.**

    Brief 212 item 4 named `drives.tick` as the writer. It writes nothing, and
    the row it was pointing at (`state.mind.drives`) is a `state` row
    overwritten every ten minutes: by morning it holds ONE value, so "a night's
    figure readable from rows" cannot be met there (CLAUDE.md: a state row
    answers "what is it now", never "how long has it been"; duration questions
    go to append-only rows). `mood_history` is append-only, already carries the
    three levels (192 step 0a), and is what `drives.chronic` reads back -- so
    the multiplier goes beside the levels it grew under, read THROUGH the
    drives row rather than recomputed at the mood tick's own clock.
    """
    night = at(3, day=DAY + dt.timedelta(days=1))
    _anchor(store, night - 3 * 3600.0)
    _row(store, night, circadian=True)            # writes `mind.drives`
    mood.tick(store, night + 60.0)                # reads it, writes the ledger

    history = [r["json"] for r in store.query("ledger", where={"source": "mood"}, order="id asc")
               if isinstance(r.get("json"), dict)
               and r["json"].get("event") == "mood_history"]
    assert history, "no mood_history row was written"
    latest = history[-1]
    assert "circadian_mult" in latest, sorted(latest)
    assert latest["circadian_mult"] == 4.0, latest["circadian_mult"]
    assert latest["drives"], (
        "the levels are empty on the row that carries the multiplier, so the "
        "pair a night is read from is half missing (192 step 0a's fault)")

    #: THE PAIR IS ONE READING: the multiplier on the row is the one those
    #: levels were computed under, which is why it is read through the drives
    #: row and not recomputed. A mood tick an hour later, with no new drives
    #: tick, must still report the multiplier the levels grew under.
    mood.tick(store, night + 3 * 3600.0)
    rows_now = [r["json"] for r in store.query("ledger", where={"source": "mood"}, order="id asc")
                if isinstance(r.get("json"), dict)
                and r["json"].get("event") == "mood_history"]
    assert rows_now[-1]["circadian_mult"] == 4.0, (
        f"the later row reports {rows_now[-1]['circadian_mult']}, which is the "
        f"multiplier at the MOOD tick's hour and not the one its levels grew "
        f"under")


def test_a_pre_212_store_reads_none_and_not_one(store):
    """"Not measured" and "1x" are different facts (the three-zeros rule)."""
    night = at(3, day=DAY + dt.timedelta(days=1))
    _anchor(store, night - 3600.0)
    #: A drives row as a pre-212 writer left it: no `circadian_mult` key. Built
    #: from the production writer's output with the key REMOVED, so it cannot
    #: drift from the real shape.
    row = _row(store, night, circadian=True)
    row.pop("circadian_mult")
    from mind.common import write_state
    write_state(store, "mind.drives", row, writer=drives.WRITER)

    mood.tick(store, night + 60.0)
    history = [r["json"] for r in store.query("ledger", where={"source": "mood"}, order="id asc")
               if isinstance(r.get("json"), dict)
               and r["json"].get("event") == "mood_history"]
    assert history[-1]["circadian_mult"] is None, (
        f"a row with no multiplier reported "
        f"{history[-1]['circadian_mult']!r}; a pre-212 row and a 1x row now "
        f"read alike")


# --------------------------------------------------------------------------
# the integral itself: midnight, multi-day, and the knob-off identity
# --------------------------------------------------------------------------


def test_the_pieces_tile_the_whole_day_and_come_from_the_curve():
    """`CIRCADIAN_PIECES` is DERIVED; midnight is not a special case."""
    pieces = common.CIRCADIAN_PIECES
    assert pieces[0][0] == 0.0 and pieces[-1][1] == 24.0, pieces
    for (lo, hi, _, _), (next_lo, _, _, _) in zip(pieces, pieces[1:], strict=False):
        assert hi == next_lo, (pieces, "a gap or an overlap between pieces")
        assert hi > lo
    #: Each piece's endpoints agree with the curve's own reader, which is the
    #: only thing that makes the walk and `circadian_mult` one curve.
    for lo, hi, m0, k in pieces:
        assert circadian_mult(lo) == pytest.approx(m0), (lo, m0)
        assert circadian_mult(hi - 1e-9) == pytest.approx(m0 + k * (hi - lo), abs=1e-6)


def test_the_integral_is_exact_over_a_flat_piece():
    """A span wholly inside the 4x plateau is `elapsed / 4`, closed form."""
    start = at(2, day=DAY + dt.timedelta(days=1))      # 02:00, inside 01..05
    end = at(4, day=DAY + dt.timedelta(days=1))        # 04:00, still inside
    assert circadian_mult(local_hour_float(start, DEFAULT_TZ)) == 4.0
    assert circadian_mult(local_hour_float(end, DEFAULT_TZ)) == 4.0
    assert circadian_effective_minutes(start, end, tz=DEFAULT_TZ) == pytest.approx(
        120.0 / 4.0, rel=1e-12)


def test_the_integral_crosses_midnight_without_a_seam():
    """Additivity across 00:00, which is where a wrap bug would live."""
    before = at(23)
    after = at(1, day=DAY + dt.timedelta(days=1))
    midnight = at(0, day=DAY + dt.timedelta(days=1))
    whole = circadian_effective_minutes(before, after, tz=DEFAULT_TZ)
    halves = (circadian_effective_minutes(before, midnight, tz=DEFAULT_TZ)
              + circadian_effective_minutes(midnight, after, tz=DEFAULT_TZ))
    assert whole == pytest.approx(halves, rel=1e-12), (whole, halves)
    #: 23:00 to 01:00 runs 2x -> 4x linearly, so `ln(2) / 1` hours.
    import math
    assert whole == pytest.approx(math.log(2.0) * 60.0, rel=1e-9), whole


def test_the_integral_is_additive_over_three_days():
    """An anchor three days old: additive, monotone, and well under elapsed."""
    start = at(23)
    days = [start + n * 86400.0 for n in range(4)]
    whole = circadian_effective_minutes(days[0], days[-1], tz=DEFAULT_TZ)
    parts = sum(circadian_effective_minutes(a, b, tz=DEFAULT_TZ)
                for a, b in zip(days, days[1:], strict=False))
    assert whole == pytest.approx(parts, rel=1e-9), (whole, parts)
    elapsed_min = (days[-1] - days[0]) / 60.0
    assert 0.0 < whole < elapsed_min, (whole, elapsed_min)
    #: Each of the three days is the same local window, so each contributes the
    #: same effective minutes -- a walk that lost a day would break this.
    per_day = [circadian_effective_minutes(a, b, tz=DEFAULT_TZ)
               for a, b in zip(days, days[1:], strict=False)]
    assert per_day[0] == pytest.approx(per_day[1], rel=1e-9)
    assert per_day[1] == pytest.approx(per_day[2], rel=1e-9)


def test_a_three_day_old_anchor_reaches_the_floor_through_the_job(store):
    """The multi-day case on the PRODUCTION path, not just the primitive."""
    anchor = at(23) - 3 * 86400.0
    _anchor(store, anchor)
    now = at(23)
    assert _restless(store, now, circadian=True) == 1.0, (
        "a need unmet for three days is not saturated; the walk or its cap "
        "lost the span")


def test_the_cap_is_exact_for_the_ramp_and_bounds_the_walk():
    """`cap_minutes` may stop the walk only where `ramp` is already 1.0."""
    anchor = at(23) - 10 * 86400.0
    now = at(23)
    capped = circadian_effective_minutes(anchor, now, tz=DEFAULT_TZ,
                                         cap_minutes=RESTLESS_FULL_MIN)
    assert capped >= RESTLESS_FULL_MIN, capped
    #: The cap changes the NUMBER and not the ramp's answer, which is the only
    #: property it is allowed to have.
    uncapped = circadian_effective_minutes(anchor, now, tz=DEFAULT_TZ)
    assert uncapped > capped
    from mind.common import ramp
    assert ramp(capped, RESTLESS_AFTER_MIN, RESTLESS_FULL_MIN) == ramp(
        uncapped, RESTLESS_AFTER_MIN, RESTLESS_FULL_MIN) == 1.0


def test_an_empty_or_inverted_span_is_zero_and_no_anchor_is_still_zero():
    """The branches a damper must not eat."""
    now = at(23)
    assert circadian_effective_minutes(now, now, tz=DEFAULT_TZ) == 0.0
    assert circadian_effective_minutes(now, now - 3600.0, tz=DEFAULT_TZ) == 0.0
    #: **NO ANCHOR IS NOT NIGHT**: 201's branch, checked before the integral.
    assert drives.restless_level(None, now, circadian=True) == 0.0
    assert drives.restless_level(None, now, circadian=False) == 0.0


def test_growth_is_left_alone_by_the_curve():
    """`competence_level` is days-scaled and takes no knob (brief 212)."""
    import inspect

    sig = inspect.signature(drives.competence_level)
    assert "circadian" not in sig.parameters, sig
    now = at(3, day=DAY + dt.timedelta(days=1))
    stamps = [now - 0.75 * 86400.0]
    assert drives.competence_level(stamps, now) == pytest.approx(0.5)
