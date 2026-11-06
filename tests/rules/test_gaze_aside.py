"""226: following a face includes looking away from it.

Ryan, 2026-10-18, verbatim: *"have we disabled the robot's idle behavior? It
now is just looking at me 100% of the time"*. Nothing was disabled; the
look-aside had never been built. `moment.render` returns `Follow(who)` for the
engaged band with a comment promising "a look aside every 6-12 s",
`glance_aside_period_s` had owned the cadence since, and it had NO PRODUCTION
CALLER. `tick` had no `Follow` branch at all, so a face-passing policy pushed
nothing and the head held his face at perception's ~9 Hz with no break.

Measured on gx10-1 before the fix: `follow` in force unbroken 18 m 43 s, 9,868
of 9,876 frames passed, `glances 0`, 28 to 75 asides due over the span and 0
taken.

**EVERY ARM BELOW THAT ASSERTS A BEHAVIOUR WAS WRITTEN AFTER DRIVING IT.** Four
of them exist because driving the code found something reasoning had not: the
double-goal draw, the two refusal counters double-counting, `robot_speaking`
not being retained on the `Moment`, and the seam being asked at 10 Hz while the
band says none. None would have been caught by the arms the brief asked for.
"""

from __future__ import annotations

import random

import pytest
from brain.body.gaze_policy import (
    ASIDE_RECHECK_S,
    AWAY_CLEAR_DEG,
    Explore,
    Follow,
    GazePolicyDriver,
)

BAND = (15.0, 40.0)        # rows.GLANCE_ASIDE_HIGH_S
DWELL = (0.6, 1.5)         # rows.GLANCE_ASIDE_DWELL_S
HIS_YAW = 12.0
WHO = "id:Ryan"


def face(yaw: float = HIS_YAW) -> dict:
    return {"target": {"yaw_deg": yaw, "pitch_deg": 0.0}, "label": "Ryan",
            "who": WHO, "track_id": 1, "ttl_ms": 500}


def driver(*, seed: int = 7, band=lambda _f: BAND, dwell=DWELL,
           defer=None, on_aside=None, rest=None, policy=None):
    d = GazePolicyDriver(policy or Follow(who=WHO), rng=random.Random(seed),
                         aside_band=band, aside_dwell=dwell,
                         aside_defer=defer, on_aside=on_aside,
                         rest=rest or (lambda: (0.0, False)))
    d.last_face_who, d.last_face_yaw, d.last_face_pitch = WHO, HIS_YAW, 0.0
    return d


def run(d, seconds: float, *, frames: bool = True, step: float = 0.1,
        speaking=None) -> dict:
    """Tick (and optionally feed faces) for `seconds`, collecting what moved."""
    out: dict = {"passed": 0, "dropped": 0, "goals": {}, "pushes": 0}
    t = 0.0
    while t < seconds:
        if speaking is not None:
            speaking(t)
        before = d.counts.asides
        pushed = d.tick(t)
        if pushed is not None:
            out["pushes"] += 1
            #: BRIEF 378: only the DWELL's pushes are the aside's goal; the
            #: return that follows it is aimed back at him.
            if d.counts.asides and d._aside_until is not None:
                out["goals"].setdefault(d.counts.asides, set()).add(round(d.goal_yaw, 6))
        if before != d.counts.asides:
            out.setdefault("starts", []).append(round(t, 2))
        if frames:
            if d.on_frame(face(), t) is not None:
                out["passed"] += 1
            else:
                out["dropped"] += 1
        t += step
    return out


# --------------------------------------------------------------- it happens


def test_A_FOLLOWED_FACE_GETS_LOOKED_AWAY_FROM():
    """The whole point. Before 226 this was 0 over any span."""
    d = driver()
    got = run(d, 180.0)
    assert d.counts.asides >= 4, got
    assert got["dropped"] > 0, "the face was never withheld"
    assert got["passed"] > got["dropped"], "the robot stopped following him"


def test_THE_CADENCE_STAYS_INSIDE_THE_BAND_IT_WAS_GIVEN():
    d = driver()
    got = run(d, 300.0)
    starts = got["starts"]
    gaps = [b - a for a, b in zip(starts, starts[1:], strict=False)]
    assert gaps, starts
    assert all(BAND[0] <= g <= BAND[1] for g in gaps), gaps


@pytest.mark.parametrize("seed", [7, 11, 23, 42])
def test_EXACTLY_ONE_SYNTHETIC_TARGET_PER_ASIDE(seed):
    """**THE BUG DRIVING IT FOUND.** The first cut handed `_explore_step` the
    dwell BAND, and `_explore_step` schedules its next goal at
    `at + uniform(band)`. Dwell and goal interval came from the same
    (0.6, 1.5), so whenever the goal draw came out shorter than the dwell draw
    the aside got a SECOND target -- about half of them. At seed 7 over 120 s,
    asides 1, 2 and 4 took one goal and aside 3 took two (-50.0 and 50.0).

    An arm asserting "a target was pushed" passes on two. A push COUNT is
    wrong either way, because `_explore_step` legitimately pushes many slew
    steps toward ONE goal. The discriminating quantity is DISTINCT GOALS.
    """
    d = driver(seed=seed)
    got = run(d, 300.0)
    per = {k: len(v) for k, v in got["goals"].items()}
    assert per, got
    assert set(per.values()) == {1}, per


def test_THE_ASIDE_LOOKS_AWAY_FROM_HIM_AND_NOT_ANYWHERE():
    d = driver()
    got = run(d, 300.0)
    for goals in got["goals"].values():
        for yaw in goals:
            assert abs(yaw - HIS_YAW) >= AWAY_CLEAR_DEG, (yaw, HIS_YAW)


def test_THE_FACE_IS_WITHHELD_FOR_THE_DWELL_AND_PASSES_AFTER():
    """RYAN-DECISIONS 68's reason, in the aside: for a face-passing policy the
    stop must live in `on_frame` too. A `tick`-only aside would push a
    synthetic target while perception's face frames kept arriving at ~9 Hz,
    and the head would never leave him."""
    d = driver()
    t = 0.0
    while d.counts.asides == 0 and t < 120.0:
        d.tick(t)
        t += 0.1
    assert d.counts.asides == 1, "no aside to test"
    assert d.on_frame(face(), t) is None, "the face passed during the dwell"
    t = d._aside_until + 0.01
    d.tick(t)
    assert d.on_frame(face(), t) is not None, "the face never came back"


# ------------------------------------------------------ the five zeros apart


def test_EVERY_REASON_FOR_NO_ASIDE_IS_ITS_OWN_COUNTER():
    """**A ZERO THAT SAYS WHICH ZERO IT IS.** `asides 0` alone cannot tell the
    band correctly saying none (what `Explore` reads) from nothing being wired
    -- and the second is reachable in production, because the cadence reads `f`
    off `self.social_moment`, which `app.py` builds only under
    `BRAIN_SOCIAL_MOMENT`. With that knob off the asides vanish silently: the
    fail-open-below-ERROR family, five recorded instances in CLAUDE.md.

    They are also MUTUALLY EXCLUSIVE. The first cut let a throwing seam
    increment both `no_band` and `band_error`, so a reader saw 600 and 600 and
    could not tell 600 events from 1,200 -- an ambiguity inside the counter
    added to remove one.
    """
    ticks = 600

    unwired = GazePolicyDriver(Follow(who=WHO), rng=random.Random(7))
    none_band = driver(band=lambda _f: None)
    throws = driver(band=lambda _f: 1 / 0)
    working = driver()
    for d in (unwired, none_band, throws, working):
        run(d, ticks / 10.0, frames=False)

    assert (unwired.counts.asides, unwired.counts.asides_unwired) == (0, ticks)
    assert none_band.counts.asides == 0 and none_band.counts.asides_no_band == ticks
    assert none_band.counts.asides_band_error == 0
    assert throws.counts.asides == 0 and throws.counts.asides_band_error > 0
    assert working.counts.asides > 0
    for d in (unwired, none_band, throws):
        assert d.counts.asides_unwired + d.counts.asides_no_band \
            + d.counts.asides_band_error == ticks, "the refusals must be addable"


def test_A_THROWN_CADENCE_LEAVES_THE_REASON_WHERE_HEALTH_SEES_IT():
    d = driver(band=lambda _f: 1 / 0)
    run(d, 30.0, frames=False)
    assert "aside_band" in (d.last_error or ""), d.last_error


def test_A_THROWN_ROW_WRITER_NEVER_STOPS_THE_HEAD():
    """A row never stops the head -- the contract `set` and `_rest` keep."""
    d = driver(on_aside=lambda *_a: 1 / 0)
    got = run(d, 180.0, frames=False)
    assert d.counts.asides > 0 and got["pushes"] > 0
    assert "on_aside" in (d.last_error or ""), d.last_error


# ------------------------------------------------------------ he and it speak


def test_AN_ASIDE_DUE_WHILE_HE_SPEAKS_IS_DEFERRED_NOT_DROPPED():
    """Design 3.1: a listener looks at the speaker. **DEFERRED**, because
    re-drawing would mean the more he talks the less the robot ever looks
    away, which inverts the rule's own reason."""
    speaking = {"now": False}
    d = driver(defer=lambda: speaking["now"])
    got = run(d, 40.0, frames=False,
              speaking=lambda t: speaking.__setitem__("now", 15.0 <= t < 25.0))
    assert d.counts.asides_deferred > 0, "nothing was held back"
    first = got["starts"][0]
    assert 25.0 <= first <= 25.2, (
        f"the aside fired at {first}, not on the first tick after he stopped")


def test_THE_REST_FACTOR_STRETCHES_THE_CADENCE():
    """And it is the DRIVER's factor, passed into the seam, so the cadence and
    the slew that executes it scale by one reading of one quantity."""
    from brain.social.moment import glance_aside_period_s

    def band(factor):
        return glance_aside_period_s(f=0.94, robot_speaking=False,
                                     rest_factor=factor)

    awake = driver(band=band, rest=lambda: (0.0, False))
    sleepy = driver(band=band, rest=lambda: (0.6, False))
    for d in (awake, sleepy):
        run(d, 180.0, frames=False)
    assert awake.counts.asides > sleepy.counts.asides, (
        awake.counts.asides, sleepy.counts.asides)


def test_RESTING_TAKES_NO_ASIDES_AT_ALL():
    """RYAN-DECISIONS 68: asleep, every policy stops. `tick` returns through
    `_asleep` before the aside branch is reached."""
    d = driver(rest=lambda: (1.0, True))
    run(d, 180.0, frames=False)
    assert d.counts.asides == 0


# ------------------------------------------------- it costs the quiet nothing


def test_A_REFUSING_SEAM_IS_NOT_ASKED_TEN_TIMES_A_SECOND():
    """The wiring behind the seam reads the scene's conversation row, so a
    quiet `Explore` would have cost a store read per tick to be told "no
    asides" each time. The counter still measures TICKS WITHOUT A CADENCE
    rather than enquiries -- throttling the question must not shrink the
    symptom."""
    asks: list[float] = []
    d = driver(band=lambda f: asks.append(f) or None)
    run(d, 60.0, frames=False)
    assert len(asks) <= int(60.0 / ASIDE_RECHECK_S) + 2, len(asks)
    assert d.counts.asides_no_band == 600, d.counts.asides_no_band


def test_A_POLICY_THAT_IS_NOT_FOLLOW_TAKES_NO_ASIDES():
    d = driver(policy=Explore())
    run(d, 180.0, frames=False)
    assert d.counts.asides == 0


# ------------------------------------------------------------- reverse-apply


def test_THE_PRE_226_DRIVER_PASSES_EVERY_FRAME_AND_TAKES_NO_ASIDE():
    """REVERSE-APPLY. Before 226 `tick` had no `Follow` branch and `on_frame`
    had no dwell clause, so 60 s of `Follow` passed every face frame and took
    no aside -- the live defect, measured on gx10-1 as 9,868 of 9,876 passed
    with `glances 0`.

    Driven by the production class with its seams UNWIRED, which is exactly
    the pre-226 code path: both `aside_band` and `aside_dwell` None.
    """
    d = GazePolicyDriver(Follow(who=WHO), rng=random.Random(7))
    d.last_face_who, d.last_face_yaw, d.last_face_pitch = WHO, HIS_YAW, 0.0
    got = run(d, 60.0)
    assert d.counts.asides == 0, "the pre-226 path took an aside"
    assert got["dropped"] == 0, "the pre-226 path withheld a frame"
    assert got["passed"] == 600, got["passed"]

    after = driver()
    got2 = run(after, 60.0)
    assert after.counts.asides > 0 and got2["dropped"] > 0, (
        "the fix changes nothing on this fixture")
