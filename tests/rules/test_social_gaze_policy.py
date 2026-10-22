"""Social autonomy A1: the gaze policy the relay consults.

`brain/body/gaze_policy.py`; the plan's A1 test list. Every sequence here runs
through the REAL chain `tests/rules/test_body_gaze_relay.py` built: perception's
own `GazeStage` writing its own `GazeDocument`, the relay polling it, the hub,
and the body's own applier and consumer, with every frame validated against the
frozen v2 schema on the way in (`Rig.deliver`). So a synthetic target that the
body would refuse, or a face frame the policy should have dropped, fails here
the way it would fail on the robot.

What these do NOT test, and what the results file lists as untested: that the
head's motion under `Explore` reads as "watching the room" to a person, which
is Ryan's eye in a window, and the relay-frame rate on a live robot.
"""

from __future__ import annotations

import random

import numpy as np
import pytest
from brain.app import Config
from brain.body.gaze_policy import (
    AWAY_CLEAR_DEG,
    EXPLORE_PERIOD_S,
    FOLLOW_ANY,
    ID_KEY_PREFIX,
    ORIENT_SLEW_DEG_PER_S,
    POLICY_ENV,
    SLEW_DEG_PER_S,
    SLEW_DT_MAX_S,
    SYNTH_TTL_MS,
    TRACK_WHO_PREFIX,
    YAW_MAX_DEG,
    Away,
    Explore,
    Follow,
    GazePolicyDriver,
    Glance,
    Orient,
    boot_policy,
    describe,
    frame_who,
    slew,
)
from brain.social import rows as social_rows
from brain.store import Store
from perception.align import Pose
from perception.detect_faces import Detection
from perception.faces_stage import Face
from perception.gallery import Match

from perception import gaze as pgaze
from tests.rules.test_body_gaze_relay import Rig, face

SEED = 20260930


def is_synthetic(frame: dict) -> bool:
    """The reading rule in `gaze_policy.py`'s header: no person, no image."""
    return (isinstance(frame.get("target"), dict) and frame.get("track_id") is None
            and "image" not in frame and frame.get("frame_ts") == frame.get("ts"))


def is_face(frame: dict) -> bool:
    return isinstance(frame.get("target"), dict) and frame.get("track_id") is not None


def run(rig: Rig, seconds: float, *, with_face: bool = True, x: float = 1200.0,
        dt: float = 0.125) -> list[tuple[float, dict]]:
    """Tick perception, poll the relay, deliver to the body; (wall, frame) pairs."""
    out: list[tuple[float, dict]] = []
    steps = int(round(seconds / dt))
    for _ in range(steps):
        rig.tick([face(x=x)] if with_face else [], dt=dt)
        rig.poll()
        for frame in rig.deliver():
            out.append((rig.wall[0], frame))
    return out


def with_policy(rig: Rig, policy, *, seed: int = SEED) -> GazePolicyDriver:
    driver = GazePolicyDriver(policy, rng=random.Random(seed), at=rig.wall[0])
    rig.relay.policy = driver
    return driver


# ---- the default is today's relay ----------------------------------------


def test_the_knob_is_off_in_code_and_the_boot_policy_is_follow_any() -> None:
    assert Config.from_env({}).gaze_policy is False
    assert Config.from_env({POLICY_ENV: "1"}).gaze_policy is True
    assert boot_policy(False) == FOLLOW_ANY
    assert isinstance(boot_policy(True), Explore)


def test_follow_any_relays_every_face_frame_and_makes_none_of_its_own(tmp_path) -> None:
    rig = Rig(tmp_path)
    assert rig.relay.policy.policy == FOLLOW_ANY
    rig.acquire()
    frames = run(rig, 20.0)
    assert frames, "the rig produced nothing; the test measures nothing"
    assert all(is_face(f) or f.get("target") is None or "hold" in f for _, f in frames)
    assert not any(is_synthetic(f) for _, f in frames)
    assert rig.relay.counters.policy_dropped == 0
    # every frame past the cursor was pushed: nothing filtered
    assert rig.relay.counters.pushed == rig.relay.counters.frames_new


# ---- explore ---------------------------------------------------------------


def test_explore_with_a_person_present_watches_the_room_and_checks_in(tmp_path) -> None:
    rig = Rig(tmp_path)
    rig.acquire()
    policy = Explore(checkin_s=(30.0, 90.0), checkin_dwell_s=1.5)
    driver = with_policy(rig, policy)
    frames = run(rig, 200.0)
    synth = [(t, f) for t, f in frames if is_synthetic(f)]
    faces = [(t, f) for t, f in frames if is_face(f)]
    assert synth, "explore made no target of its own"
    # The face is mostly NOT on the slot: the design's "follow well under half".
    assert len(faces) < 0.5 * len(frames)
    # A check-in happened, and none was more than the draw's upper bound apart.
    assert driver.counts.checkins >= 2
    checkin_times = []
    for t, _ in faces:
        if not checkin_times or t - checkin_times[-1] > 5.0:
            checkin_times.append(t)
    gaps = [b - a for a, b in zip(checkin_times, checkin_times[1:], strict=False)]
    assert gaps and all(g <= 90.0 + 2.0 for g in gaps)
    # Each check-in passed the face for about its dwell, not for ever.
    for start in checkin_times:
        run_len = max(t for t, _ in faces if start <= t < start + 5.0) - start
        assert run_len <= policy.checkin_dwell_s + 0.25


def test_explore_targets_obey_the_slew_limit_and_carry_the_producers_ttl(tmp_path) -> None:
    rig = Rig(tmp_path)
    with_policy(rig, Explore())
    frames = [(t, f) for t, f in run(rig, 60.0, with_face=False) if is_synthetic(f)]
    assert len(frames) > 100
    for (t0, a), (t1, b) in zip(frames, frames[1:], strict=False):
        step = abs(b["target"]["yaw_deg"] - a["target"]["yaw_deg"])
        # the slew moves at most SLEW_DEG_PER_S per second of relay time, and
        # a single call's step is clamped at SLEW_DT_MAX_S
        allowed = SLEW_DEG_PER_S * max(t1 - t0, SLEW_DT_MAX_S) + 0.05
        assert step <= allowed, (t0, t1, step, allowed)
        assert b["ttl_ms"] == SYNTH_TTL_MS
    yaws = [f["target"]["yaw_deg"] for _, f in frames]
    assert max(yaws) - min(yaws) > 30.0, "the head did not move around the room"


def test_explore_goes_on_with_no_document_at_all(tmp_path) -> None:
    """Perception down: the relay still pushes the policy's own targets."""
    rig = Rig(tmp_path)
    with_policy(rig, Explore())
    for _ in range(40):
        rig.wall[0] += 0.125
        rig.poll()
    assert rig.relay.counters.absent == 40
    assert any(is_synthetic(f) for f in rig.drain())


def test_explore_goals_are_counted_once_each_and_never_per_tick() -> None:
    """`counts.explore_goals` is DISTINCT GOALS, beside the policy's own counts.

    It is the observable `social/moment.py`'s F1 discharge was missing. F1
    ("looking at something new discharges a little restlessness") could only
    see the policy BECOMING `explore`, because the goal timer lives in this
    class and nothing published a goal count, so it shipped one discharge per
    EPISODE and named the per-GOAL version as owed. A consumer now discharges
    on this count's DELTA.

    The two traps this pins, both of which would make the number useless to
    that consumer:

      * IT MUST NOT COUNT TICKS. At rest depth 1 the factor is 0 and
        `_explore_step` parks the goal at the origin and sets
        `_next_goal_at = at`, so `at >= _next_goal_at` is true again on the
        NEXT tick and on every tick after. An increment one level up -- in the
        enclosing `if` rather than the minting branch -- would read as hundreds
        of new goals while the head was deliberately still.
      * IT MUST NOT COUNT `Away` GOALS. `_explore_step` serves `Away` too, and
        F1's consumer only discharges while `kind == "explore"`; a count that
        moved under `Away` would hand it a delta it must not act on.
    """
    #: THE CROSS-CHECK IS INDEPENDENT OF THE COUNTER: the goal PAIR this driver
    #: is steering toward, sampled after every tick, and the number of times it
    #: changed. That is "a new bearing was chosen" read off the driver's state,
    #: not off the instrument under test.
    def drive(driver, *, span_s: float, step_s: float = 0.1) -> int:
        pairs, at = [], 0.0
        while at < span_s:
            at += step_s
            driver.tick(at)
            pairs.append((round(driver.goal_yaw, 6), round(driver.goal_pitch, 6)))
        changes = sum(1 for a, b in zip(pairs, pairs[1:], strict=False) if a != b)
        return changes + 1          # the first sample IS the first goal

    awake = GazePolicyDriver(Explore(), rng=random.Random(7), at=0.0)
    observed = drive(awake, span_s=300.0)
    counted = awake.counts.explore_goals
    assert counted == observed, (
        f"the counter says {counted} goals, the goal bearing changed "
        f"{observed} times")
    #: AND THE COUNT IS IN THE BAND THE PERIOD IMPLIES, so a counter stuck at 1
    #: -- or running at the tick rate -- fails here even if it agreed with
    #: itself.
    lo, hi = EXPLORE_PERIOD_S
    assert 300.0 / hi - 1 <= counted <= 300.0 / lo + 1, (
        f"{counted} goals in 300 s is outside the {EXPLORE_PERIOD_S} s band")

    #: DEPTH 1: the head holds still, so NO new goal is minted however many
    #: ticks pass. `resting` is False on purpose -- at True, `tick`
    #: short-circuits to `_asleep` and never reaches `_explore_step`, which is
    #: the branch under test.
    still = GazePolicyDriver(Explore(), rng=random.Random(7), at=0.0,
                             rest=lambda: (1.0, False))
    drive(still, span_s=300.0)
    assert still.counts.explore_goals == 0, (
        f"{still.counts.explore_goals} goals at depth 1: the counter is "
        f"counting ticks spent still, not goals")
    assert still.counts.asleep == 0, "resting was False; this is the depth arm"

    #: `Away` reaches the same method and must not move it.
    away = GazePolicyDriver(Away(who="id:Ryan"), rng=random.Random(7), at=0.0)
    assert drive(away, span_s=300.0) > 1, "away minted no goals; nothing tested"
    assert away.counts.explore_goals == 0, (
        f"{away.counts.explore_goals}: `Away` goals must not reach a count "
        f"F1's consumer discharges on")


# ---- glance ------------------------------------------------------------------


def test_glance_passes_the_face_for_its_dwell_then_returns_to_explore(tmp_path) -> None:
    rig = Rig(tmp_path)
    rig.acquire()
    driver = with_policy(rig, Explore(checkin_s=(500.0, 600.0)))
    run(rig, 5.0)
    who = driver.last_face_who
    assert who is not None
    start = rig.wall[0]
    rig.relay.set_policy(Glance(who, dwell_s=2.0), now=start)
    frames = run(rig, 6.0)
    during = [f for t, f in frames if t < start + 2.0]
    after = [f for t, f in frames if t > start + 2.5]
    assert during and all(not is_synthetic(f) for f in during)
    assert any(is_face(f) for f in during)
    assert after and all(not is_face(f) for f in after)
    assert any(is_synthetic(f) for f in after)
    assert isinstance(driver.policy, Explore)


def test_a_glance_at_someone_else_passes_nothing_of_this_face(tmp_path) -> None:
    rig = Rig(tmp_path)
    rig.acquire()
    with_policy(rig, Follow(None))
    rig.relay.set_policy(Glance("somebody-else", dwell_s=3.0), now=rig.wall[0])
    frames = run(rig, 2.0)
    assert not any(is_face(f) for _, f in frames)


# ---- away --------------------------------------------------------------------


def test_away_never_pushes_that_persons_face_and_keeps_clear_of_their_bearing(tmp_path) -> None:
    rig = Rig(tmp_path)
    rig.acquire()
    driver = with_policy(rig, Follow(None))
    run(rig, 2.0)
    who = driver.last_face_who
    face_yaw = driver.last_face_yaw
    assert who is not None and face_yaw is not None
    rig.relay.set_policy(Away(who), now=rig.wall[0])
    frames = run(rig, 60.0)
    assert not any(is_face(f) and frame_who(f) == who for _, f in frames)
    synth = [f for _, f in frames if is_synthetic(f)]
    assert synth
    # once the slew has carried it clear, it stays clear
    settled = synth[len(synth) // 4:]
    assert all(abs(f["target"]["yaw_deg"] - face_yaw) >= AWAY_CLEAR_DEG - 1.0
               for f in settled)


# ---- orient ------------------------------------------------------------------


def test_orient_turns_to_a_bearing_then_returns_and_a_face_ends_it_early(tmp_path) -> None:
    rig = Rig(tmp_path)
    driver = with_policy(rig, Explore(checkin_s=(500.0, 600.0)))
    run(rig, 3.0, with_face=False)
    start = rig.wall[0]
    rig.relay.set_policy(Orient(yaw_deg=50.0, ttl_s=3.0), now=start)
    frames = run(rig, 2.9, with_face=False)
    yaws = [f["target"]["yaw_deg"] for _, f in frames if is_synthetic(f)]
    assert yaws and yaws[-1] > yaws[0]
    assert isinstance(driver.policy, Orient)
    run(rig, 0.5, with_face=False)
    assert isinstance(driver.policy, Explore)
    # A face while orienting: the orient found what it turned for.
    rig.relay.set_policy(Orient(yaw_deg=-40.0, ttl_s=10.0), now=rig.wall[0])
    rig.acquire()
    run(rig, 0.5)
    assert isinstance(driver.policy, Explore)


# ---- the cadence Ryan asked for ----------------------------------------------


def test_the_idle_rendering_is_half_the_frequency_and_half_the_speed(tmp_path) -> None:
    """Ryan, 2026-10-02, after an hour of live `Explore`: "I would say the robot
    is a little too active in looking around right now while idle. I would half
    the frequency of movement and speed of movement for these idle motions".

    The constants AND the two behaviours that follow from them, so a revert to
    `(4.0, 10.0)` / `35.0` cannot pass: at the old period some gap between
    goals would be shorter than 8 s (they were drawn from 4-10 s), and the
    observed yaw rate would be 35 deg/s and not 17.5.
    """
    #: DOUBLED BY RYAN (RYAN-DECISIONS 43, task 142 Part 1): a calmer head, three to seven
    #: new goals a minute being what he objected to.
    assert EXPLORE_PERIOD_S == (16.0, 40.0)
    assert SLEW_DEG_PER_S == 17.5
    assert ORIENT_SLEW_DEG_PER_S == 35.0, "the orient reflex is not an idle motion"

    rig = Rig(tmp_path)
    # no face and a check-in far out of the window: nothing but explore here
    driver = with_policy(rig, Explore(checkin_s=(5000.0, 6000.0)))
    dt = 0.125
    goals: list[tuple[float, float]] = []
    samples: list[tuple[float, float]] = []
    #: **THE SPAN SCALES WITH THE PERIOD** (142 Part 1 doubled it to 16-40 s): 300 s gave
    #: 12 or more gaps at 8-20 s and only 10 at 16-40, so a literal 300 would have made this
    #: test's own sample size the thing that failed. Twelve gaps need at least
    #: `12 x max(period)`, and the span is written as that rather than as a number.
    span_s = 12.0 * EXPLORE_PERIOD_S[1] + 60.0
    for _ in range(int(round(span_s / dt))):
        rig.tick([], dt=dt)
        rig.poll()
        for frame in rig.deliver():
            if is_synthetic(frame):
                samples.append((rig.wall[0], frame["target"]["yaw_deg"]))
        if not goals or goals[-1][1] != driver.goal_yaw:
            goals.append((rig.wall[0], driver.goal_yaw))

    # THE FREQUENCY HALF. A goal is drawn `uniform(*EXPLORE_PERIOD_S)` after
    # the last one and acted on at the next poll, so every gap lies in
    # [EXPLORE_PERIOD_S[0], EXPLORE_PERIOD_S[1] + dt] -- 16 to 40 s since 142 Part 1,
    # 8 to 20 before it. Under (4.0, 10.0) gaps reached down to 4 s.
    gaps = [b[0] - a[0] for a, b in zip(goals, goals[1:], strict=False)]
    assert len(gaps) >= 12, (len(gaps), f"{span_s} s produced too few goals to measure")
    #: THE BOUNDS ARE THE CONSTANT'S, so the doubling is asserted where the behaviour is
    #: rather than only at the constant's definition.
    assert min(gaps) >= EXPLORE_PERIOD_S[0] - 1e-6, (min(gaps), sorted(gaps)[:4])
    assert max(gaps) <= EXPLORE_PERIOD_S[1] + dt, (max(gaps), sorted(gaps)[-4:])

    # THE SPEED HALF, measured off the wire and not off the constant: the
    # fastest the pushed target ever moved. 17.5 deg/s, not 35.
    rates = [abs(y1 - y0) / (t1 - t0)
             for (t0, y0), (t1, y1) in zip(samples, samples[1:], strict=False)
             if t1 > t0]
    assert rates, "no synthetic target was pushed; the test measures nothing"
    assert max(rates) > 8.0, (max(rates), "the head barely moved; not a real run")
    assert max(rates) <= 17.5 + 0.5, (max(rates), "the idle slew is not halved")


def test_the_orient_reflex_runs_at_full_speed_awake_and_is_silent_asleep() -> None:
    """BOTH facts about the orient reflex's speed, in one place on purpose.

    The reflex has been changed twice within one hour on 2026-10-02 and the two
    changes pull in opposite directions, so a reader who met only one of them
    would infer the wrong interaction:

      1. AWAKE IT RUNS AT FULL SPEED, `ORIENT_SLEW_DEG_PER_S` (35 deg/s), which
         is why it was split out of Ryan's halving of the idle slew. It turns to
         at most `YAW_MAX_DEG` and is handed back after `ORIENT_TTL_S`: 60 deg
         takes 1.71 s at 35 deg/s and 3.43 s at the halved 17.5, so halving it
         globally would mean the head never reaching the bearing it turned
         toward before the policy it interrupted resumed. It is NOT scaled by
         `1 - depth` either, for the same arithmetic -- a drowsy orient that
         crawls is an orient that never arrives.
      2. ASLEEP IT IS SILENT. Ryan's second rule ("once the eyes are blank it
         should stop completely"): a sleeping robot does not turn to a sound. So
         sleep does not SLOW the reflex, it switches it OFF, and `resting` is
         the boolean that does it.

    The rest state here comes from a real `RestScalar` driven through its own
    inputs; nothing assigns `depth` or `resting`. The gradient and the rest of
    the stop live in `tests/rules/test_social_gaze_rest.py`.
    """
    import time as _time

    from brain.body.orient import ORIENT_TTL_S
    from brain.turn import ManualClock
    from brain.turn.gates import MODE_ENFORCE, GateConfig, RestScalar

    def noon() -> _time.struct_time:
        """Outside quiet hours, so `tau_s()` is not halved under us."""
        return _time.struct_time((2026, 10, 2, 12, 0, 0, 4, 275, 0))

    clock = ManualClock()
    scalar = RestScalar(GateConfig(rest_mode=MODE_ENFORCE, rest_tau_min=1.0),
                        clock, localtime=noon)
    scalar.wake("boot")

    def orient_run() -> float | None:
        driver = GazePolicyDriver(Explore(), rng=random.Random(SEED), at=0.0,
                                  rest=lambda: (scalar.depth, scalar.resting))
        driver.set(Orient(yaw_deg=YAW_MAX_DEG, ttl_s=ORIENT_TTL_S), 0.0)
        at, last = 0.0, None
        while at < ORIENT_TTL_S - 0.125:
            at += 0.125
            frame = driver.tick(at)
            if frame is not None:
                last = frame["target"]["yaw_deg"]
        assert isinstance(driver.policy, Orient), "the orient ended before it arrived"
        return last

    # 1. AWAKE: it arrives, which it can only do at the unhalved rate.
    assert scalar.depth == 0.0 and not scalar.resting
    assert orient_run() == pytest.approx(YAW_MAX_DEG, abs=0.5)

    # ... and still at full speed while merely DROWSY: the reflex is not scaled.
    while scalar.depth < 0.6:
        clock.advance(0.5)
        scalar.tick()
    assert 0.6 <= scalar.depth < 1.0 and not scalar.resting, scalar.depth
    assert orient_run() == pytest.approx(YAW_MAX_DEG, abs=0.5), (
        scalar.depth, "a drowsy orient was slowed and never arrived")

    # 2. ASLEEP: silent. Not slower -- nothing at all, and the head stays put.
    while not scalar.resting:
        clock.advance(0.5)
        scalar.tick()
    driver = GazePolicyDriver(Explore(), rng=random.Random(SEED), at=0.0,
                              rest=lambda: (scalar.depth, scalar.resting))
    driver.set(Orient(yaw_deg=YAW_MAX_DEG, ttl_s=ORIENT_TTL_S), 0.0)
    before = (driver.yaw, driver.pitch)
    pushed = [f for f in (driver.tick(n * 0.125) for n in range(1, 24))
              if f is not None]
    assert pushed == [], (len(pushed), "a sleeping robot turned toward a sound")
    assert (driver.yaw, driver.pitch) == before, "the head moved while asleep"
    assert driver.counts.synthetic == 0
    assert driver.counts.asleep > 0


# ---- the row -----------------------------------------------------------------


def test_every_policy_change_writes_one_social_row_with_kinds_and_no_bearing(tmp_path) -> None:
    from brain.app import Brain

    with Store.open(tmp_path / "hexapod.db") as store:
        class _Owner:
            pass

        owner = _Owner()
        owner.store = store
        #: TASK 242: the writer now reads the decider's own numbers through
        #: `Brain._gaze_decision`, so the stub owner carries the REAL method
        #: bound to it. Without it the attribute error is swallowed by the
        #: driver's own `on_change` guard and this arm reads zero rows, which
        #: is how it failed when 242 landed -- a row writer that raises is a
        #: silence, not a red, which is worth knowing about this seam.
        owner.social_moment = None
        owner._gaze_decision = lambda: Brain._gaze_decision(owner)
        driver = GazePolicyDriver(
            FOLLOW_ANY, rng=random.Random(SEED),
            on_change=lambda p, prev, at: Brain._gaze_policy_row(owner, p, prev, at))
        driver.set(Explore(), 1.0)
        driver.set(Glance("anon:ab12", dwell_s=2.0), 2.0)
        driver.set(Explore(), 3.0)        # the glance ending
        driver.set(Explore(), 4.0)        # no change: no row
        rows = store.query("ledger", where={"source": social_rows.SOURCE}, order="id")
    assert [r["json"]["policy"] for r in rows] == ["explore", "glance", "explore"]
    assert [r["json"]["from"] for r in rows] == ["follow", "explore", "glance"]
    for r in rows:
        assert r["json"]["event"] == social_rows.GAZE_POLICY
        assert set(r["json"]) <= social_rows.GAZE_POLICY_KEYS
        assert not {"yaw_deg", "pitch_deg", "bearing"} & set(r["json"])
    assert describe(Glance("anon:ab12", dwell_s=2.0)) == {
        "policy": "glance", "who": "anon:ab12", "dwell_s": 2.0}


def test_a_row_that_fails_to_write_never_stops_the_head() -> None:
    def boom(*_a):
        raise RuntimeError("the store is gone")

    driver = GazePolicyDriver(FOLLOW_ANY, rng=random.Random(SEED), on_change=boom)
    assert driver.set(Explore(), 1.0) is True
    assert isinstance(driver.policy, Explore)
    assert driver.last_error and "the store is gone" in driver.last_error


def test_a_policy_that_raises_fails_open_to_todays_relay(tmp_path) -> None:
    rig = Rig(tmp_path)
    rig.acquire()

    class Broken(GazePolicyDriver):
        def on_frame(self, frame, at):
            raise RuntimeError("bug")

    rig.relay.policy = Broken(FOLLOW_ANY)
    frames = run(rig, 2.0)
    assert any(is_face(f) for _, f in frames)
    assert rig.relay.last_error and "bug" in rig.relay.last_error


@pytest.mark.parametrize("policy", [Follow(None), Explore(), Away("x"),
                                    Orient(yaw_deg=10.0), Glance(None, 1.0)])
def test_the_relay_snapshot_names_the_policy(tmp_path, policy) -> None:
    rig = Rig(tmp_path)
    with_policy(rig, policy)
    snap = rig.relay.snapshot()
    assert snap["policy"]["policy"] == policy.kind


# ---- where the slew starts when the policy changes ---------------------------
#
# RYAN, 2026-10-06 01:1xZ: "the robot's head has started making large fast
# movements randomly, something is wrong with it's motion in the last update
# today". The cause was `_enter`'s two unconditional teleports of the slew's
# INTERNAL yaw to `last_face_yaw` (`gaze_policy.py`, `_adopted_face_yaw`'s
# docstring carries the mechanism and the measurement). These four tests are a
# SEQUENCE each, not a predicate: the fault lives in the composition of
# `set` -> `_enter` -> `slew`, and every one of the 23 fast moves in the live
# data was a TRANSITION (`explore -> orient`), which no test of one policy in
# isolation can reach.

#: `synthetic_target` rounds the pushed yaw to 2 decimals; that is the whole
#: tolerance these assertions need, and it is the rounding and not a fudge.
ROUND_TOL_DEG = 0.01


def orient_step_deg(dt: float) -> float:
    """One `Orient` slew step over `dt`, FROM THE CONSTANTS.

    Never a literal: this repo has been bitten repeatedly by a number tuned to
    a constant that later moved (`SLEW_DEG_PER_S` and `EXPLORE_PERIOD_S` were
    both halved on 2026-10-02 and the period doubled again on 10-05). If
    `ORIENT_SLEW_DEG_PER_S` or `SLEW_DT_MAX_S` move, this moves with them.
    """
    return ORIENT_SLEW_DEG_PER_S * min(max(0.0, dt), SLEW_DT_MAX_S)


def walk_the_head_off_the_face(rig, driver, face_yaw: float, *, dt: float = 0.125,
                               limit: int = 3_000) -> float:
    """Tick `Explore` until the head is FAR from `face_yaw`; returns its yaw.

    "Far" is four `Orient` steps, so a reader that starts the slew at the face
    and one that starts it at the head cannot agree to within the rounding --
    the discriminating state, not the tidy one. The number of ticks is not a
    constant on purpose (`Rig.acquire`'s reason): how long the explore slew
    takes to leave the face's bucket is `EXPLORE_PERIOD_S` and `Buckets`'
    business, and a pinned tick count would go red the day either moved.
    """
    want = 4.0 * orient_step_deg(dt)
    for _ in range(limit):
        run(rig, dt, with_face=False, dt=dt)
        if abs(driver.yaw - face_yaw) >= want:
            return driver.yaw
    raise AssertionError(
        f"the head stayed within {want} deg of the face bearing; the sequence "
        "cannot tell the two readers apart and the test measures nothing")


def first_synthetic_after(rig, *, dt: float = 0.125) -> float:
    """The yaw of the FIRST synthetic target pushed after one `dt` tick.

    `_enter` levels `_next_push_at` to the entry instant, so the very next
    tick pushes: this is the first target the body sees under the new policy,
    which is the frame Ryan was watching.
    """
    frames = run(rig, dt, with_face=False, dt=dt)
    synth = [f for _, f in frames if is_synthetic(f)]
    assert len(synth) == 1, (len(synth), "the tick did not push exactly one "
                             "synthetic target; the test measures the wrong frame")
    return synth[0]["target"]["yaw_deg"]


def test_entering_orient_from_explore_slews_from_the_head_not_the_last_face(tmp_path) -> None:
    """`follow` -> `explore` -> `orient`: the fault, as a sequence.

    Under `Explore` the head is on a synthetic target of our own making, so
    `last_face_yaw` is a bearing it is NOWHERE NEAR. Moving the slew's yaw
    there on entry made the reflex's first pushed target the whole teleport
    distance in one frame, and there is no rate limiter downstream of the
    brain (`body/motion/channels.py:127-131`: head.yaw `rate_limit=8.0` rad/s,
    458 deg/s, with `stiffness_base=36.0`), so the spring executed it at its
    own natural speed, measured at ~86 deg/s -- 2.5x this module's own
    `ORIENT_SLEW_DEG_PER_S`.

    Two assertions, because the fix has to hold in both readings: the pushed
    target is one step from where the head ACTUALLY was, and the implied
    angular velocity of that first move is inside the declared slew rate. The
    second is the live signature (all 23 of the over-35 deg/s moves were this
    transition, at a mean lag of 0.05 s), so a regression is legible as the
    thing Ryan reported and not only as an arithmetic mismatch.
    """
    dt = 0.125
    rig = Rig(tmp_path)
    rig.acquire()
    driver = with_policy(rig, Follow(None))
    run(rig, 2.0, dt=dt)
    face_yaw = driver.last_face_yaw
    assert face_yaw is not None, "no face bearing was learned; the rig is wrong"

    rig.relay.set_policy(Explore(checkin_s=(1e6, 2e6)), now=rig.wall[0])
    head_yaw = walk_the_head_off_the_face(rig, driver, face_yaw, dt=dt)

    rig.relay.set_policy(Orient(yaw_deg=YAW_MAX_DEG, ttl_s=3.0), now=rig.wall[0])
    pushed = first_synthetic_after(rig, dt=dt)

    step = orient_step_deg(dt)
    assert abs(pushed - head_yaw) <= step + ROUND_TOL_DEG, (
        pushed, head_yaw, face_yaw, step,
        "the orient's first target is not one slew step from where the head "
        "was: the slew was teleported to the last face bearing")
    assert pushed == pytest.approx(slew(head_yaw, YAW_MAX_DEG, dt,
                                        rate=ORIENT_SLEW_DEG_PER_S),
                                   abs=ROUND_TOL_DEG)
    # the fault's own signature: the implied speed of the first move
    assert abs(pushed - head_yaw) / dt <= ORIENT_SLEW_DEG_PER_S + ROUND_TOL_DEG / dt, (
        abs(pushed - head_yaw) / dt, "the first move after explore -> orient is "
        "faster than ORIENT_SLEW_DEG_PER_S")
    # and it went TOWARD the bearing it turned for. Every one of the 23 live
    # fast moves went away from the sound, onto a negative yaw `doa_deg` can
    # never produce (0 negatives in 100,818 rows, min 0.0, max 180.0).
    assert pushed > head_yaw, (pushed, head_yaw, "the reflex turned away from "
                               "the bearing it was given")


def test_entering_explore_from_orient_does_not_adopt_the_face_bearing_either(tmp_path) -> None:
    """The sibling branch, `orient -> explore`, is the same fault.

    It accounts for 2 of the 23 live fast moves (as `glance -> explore`) and
    not for the x8, but the branch's own comment states the premise that makes
    it wrong: "entering explore from a face is a turn away from the face". It
    is fixed in the same commit, because leaving half of one fault in place is
    how this family comes back.
    """
    dt = 0.125
    rig = Rig(tmp_path)
    rig.acquire()
    driver = with_policy(rig, Follow(None))
    run(rig, 2.0, dt=dt)
    face_yaw = driver.last_face_yaw
    assert face_yaw is not None

    rig.relay.set_policy(Explore(checkin_s=(1e6, 2e6)), now=rig.wall[0])
    walk_the_head_off_the_face(rig, driver, face_yaw, dt=dt)
    rig.relay.set_policy(Orient(yaw_deg=YAW_MAX_DEG, ttl_s=60.0), now=rig.wall[0])
    run(rig, 1.0, with_face=False, dt=dt)
    head_yaw = driver.yaw
    assert abs(head_yaw - face_yaw) >= 4.0 * orient_step_deg(dt), (
        head_yaw, face_yaw, "the orient left the head beside the face bearing; "
        "the sequence cannot tell the two readers apart")

    rig.relay.set_policy(Explore(checkin_s=(1e6, 2e6)), now=rig.wall[0])
    assert driver.yaw == pytest.approx(head_yaw), (
        driver.yaw, head_yaw, face_yaw,
        "entering explore from an orient adopted the last face bearing; the "
        "head was on a synthetic target, not on the face")


@pytest.mark.parametrize("arriving", [Orient(yaw_deg=YAW_MAX_DEG, ttl_s=3.0),
                                      Explore(checkin_s=(1e6, 2e6))])
def test_leaving_follow_still_starts_the_slew_at_the_face_bearing(tmp_path, arriving) -> None:
    """THE PREMISE WHERE IT HOLDS, which the fix must not break.

    Under `Follow` the head IS on the face: `on_frame` passes perception's
    own target through untouched and this module's slew is not what moved it.
    So `last_face_yaw` is where the head is, and starting the slew there is
    the only thing that makes the next motion a turn and not a jump -- the
    original comment's intent, kept. A fix that refused the adoption here
    would be worse than the bug: every `follow -> explore` would start its
    slew from a yaw minutes stale.
    """
    dt = 0.125
    rig = Rig(tmp_path)
    rig.acquire()
    driver = with_policy(rig, Follow(None))
    run(rig, 2.0, dt=dt)
    face_yaw = driver.last_face_yaw
    assert face_yaw is not None
    # the slew's internal yaw is NOT the face bearing before the change: under
    # `Follow` nothing in this module moved it, which is the whole point.
    assert driver.yaw != pytest.approx(face_yaw)

    rig.relay.set_policy(arriving, now=rig.wall[0])
    assert driver.yaw == pytest.approx(face_yaw), (
        driver.yaw, face_yaw, arriving,
        "leaving a face-passing policy no longer starts the slew at the face")


def test_a_glance_is_a_face_policy_so_leaving_it_adopts_the_bearing(tmp_path) -> None:
    """`explore` -> `glance` -> `orient` adopts the face bearing. THE ORDERING.

    This is the test that forbids the one-line shape, and it is here because
    `self.previous` IS NOT THE OUTGOING POLICY. `set` captures the outgoing one
    in a local (`gaze_policy.py:485`) and assigns `self.previous` only when
    that local is neither a `Glance` nor an `Orient` (`:489-490`), because
    `self.previous` is the RETURN target for a transient policy -- `_resolve_
    then`'s answer. So leaving a glance, `self.previous` still holds whatever
    ran before the glance (here `Explore`), and an `_enter` that read it would
    refuse the adoption in exactly the case the premise holds: a `Glance` was
    passing the face's own frames, so the head is ON the face. Hence `_enter`
    takes the outgoing policy as a parameter.
    """
    dt = 0.125
    rig = Rig(tmp_path)
    rig.acquire()
    driver = with_policy(rig, Follow(None))
    run(rig, 2.0, dt=dt)
    who, face_yaw = driver.last_face_who, driver.last_face_yaw
    assert who is not None and face_yaw is not None

    rig.relay.set_policy(Explore(checkin_s=(1e6, 2e6)), now=rig.wall[0])
    head_yaw = walk_the_head_off_the_face(rig, driver, face_yaw, dt=dt)

    # the glance puts the head back on the face through perception's frames;
    # this module's own yaw stays where explore left it, which is why the
    # adoption below is the right answer and not a coincidence.
    rig.relay.set_policy(Glance(who, dwell_s=60.0), now=rig.wall[0])
    run(rig, 1.0, dt=dt)
    assert driver.yaw == pytest.approx(head_yaw)
    face_yaw = driver.last_face_yaw

    rig.relay.set_policy(Orient(yaw_deg=YAW_MAX_DEG, ttl_s=3.0), now=rig.wall[0])
    # the ordering fact itself, recorded where a reader of the fix will look:
    assert isinstance(driver.previous, Explore), (
        driver.previous, "`self.previous` is the RETURN target, not the policy "
        "just left; `_enter` must be told the outgoing one")
    assert driver.yaw == pytest.approx(face_yaw), (
        driver.yaw, face_yaw, head_yaw,
        "leaving a glance did not adopt the face bearing: the fix read "
        "`self.previous`, which holds the policy before the glance")


# ---- the roster key: the namespace the two halves match in -------------------
#
# TASK gazewho, 2026-10-09. Ryan: "the robot is not tracking my face or looking
# at anything." Every `Follow` L3 can render carries a ROSTER KEY (`id:Ryan`)
# and every frame perception emits carries the contract's bare `label`
# (`Ryan`), so `on_frame`'s `passes = policy.who is None or who == policy.who`
# was False for every frame and `policy: follow` with nothing moving is what
# "working" looked like from the outside.
#
# WHY EVERY TEST ABOVE WAS GREEN THROUGH IT, which is the fault worth keeping:
# they take `who = driver.last_face_who` and then follow THAT. The expectation
# runs through the function under test, so the two halves could not disagree --
# the "expectation computed by the code under test" fault, in a namespace.
# Every test below spells the key as a LITERAL in the space `social/scene.py`
# publishes it, and never asks the matcher what it thinks the frame is about.

RYAN_EMB = np.asarray([1, 0, 0, 0, 0, 0, 0, 0], dtype=np.float32)

#: `social/scene.py:scene_person`: "`who` is the roster key as `room_now`
#: already carries it, so for a named person it is `id:<name>`". Read LIVE at
#: 2026-10-09T16:17:27Z from `state.social.scene`: `who = 'id:Ryan'`.
RYAN_KEY = "id:Ryan"
#: What the wire carried in the same minute (16:16:15Z, all 16 frames of the
#: live document): `label='Ryan'`, `track_id=6`.
RYAN_LABEL = "Ryan"


def named_face(x: float = 1200.0, *, label: str = RYAN_LABEL,
               cos: float = 0.62) -> Face:
    """One detected, identifiable, gallery-matched face, from the REAL `Match`.

    The pattern and the reason are `tests/rules/test_perception_arrival_wake.py`'s
    (task 112 C.13): built from the real class, a field added to `Match` is a
    field this fixture has. `cos` is over rules 2's strict-entry bar so the
    track reaches `known` on its own; nothing here sets `status` or `label` on
    the track by hand.
    """
    det = Detection(
        bbox=(x, 400.0, x + 200.0, 600.0), score=0.9,
        landmarks=np.zeros((5, 2), dtype=np.float32),
        pose=Pose(yaw_ratio=0.1, eye_roll_deg=0.0),
        admitted=True, identifiable=True,
    )
    #: `key=label` is the nine-file established spelling of this helper (the
    #: bank key is not load-bearing for the TRACK's label, which is what the
    #: frame carries); inventing a tenth convention here would be a fixture
    #: shape no writer produces.
    return Face(detection=det, embedding=RYAN_EMB,
                match=Match(label=label, key=label, score=cos,
                            best=cos, n_compared=1, gap=None))


def acquire_named(rig: Rig, *, label: str = RYAN_LABEL, x: float = 1200.0,
                  limit: int = 120) -> None:
    """Tick a NAMED face until the producer emits a target carrying its label.

    The tick count is not a constant on purpose, for `Rig.acquire`'s reason:
    how long a track takes to reach `known` is the room model's business. The
    loop's exit condition is the LABEL ON THE FRAME and not `targets_built`,
    because a target built before the track is named carries `label: null` and
    would measure the unnamed case under a named test's name.
    """
    for _ in range(limit):
        rig.tick([named_face(x=x, label=label)])
        if rig.stage.targets_built and rig.stage.last_frame is not None \
                and rig.stage.last_frame.get("label") == label:
            return
    raise AssertionError(
        f"the producer never emitted a frame labelled {label!r} in {limit} "
        "ticks; the rig is wrong and the tests below measure nothing")


def run_named(rig: Rig, seconds: float, *, label: str = RYAN_LABEL,
              x: float = 1200.0, dt: float = 0.125
              ) -> list[tuple[float, dict]]:
    """`run`, with the face perception has NAMED."""
    out: list[tuple[float, dict]] = []
    for _ in range(int(round(seconds / dt))):
        rig.tick([named_face(x=x, label=label)], dt=dt)
        rig.poll()
        for frame in rig.deliver():
            out.append((rig.wall[0], frame))
    return out


def test_the_id_prefix_is_one_constant() -> None:
    """The brain's two copies of rules 5's top rung are held equal here.

    `perception/people.py:387` is the writer and the brain may not import it
    (`brain/row_keys.py`'s header: there is no package both may import), so the
    prefix is duplicated the way `row_keys` is -- and a duplicate with no test
    is how the two spellings of a key get written on two different days.
    """
    from brain.tools.enrolment import ID_KEY_PREFIX as ENROLMENT_PREFIX

    assert ID_KEY_PREFIX == ENROLMENT_PREFIX == "id:"
    assert TRACK_WHO_PREFIX == "track:"


def test_frame_who_speaks_the_roster_key_for_a_frame_perception_really_built() -> None:
    """The unit fact, on perception's OWN builder rather than a dict.

    `perception/gaze.py:build_target` is the function that writes the live
    document (`gaze.py:815-816` passes `track_id=self._wire_track_id(...)`,
    `label=entity.identity`), so a frame from it is the shape the brain sees.
    """
    frame = pgaze.build_target(
        yaw_deg=-12.4, pitch_deg=3.1, frame_ts="2026-10-09T16:16:15.040Z",
        ttl_ms=400, image={"x": 0.62, "y": 0.41, "w": 0.08, "h": 0.11},
        track_id=6, label=RYAN_LABEL, confidence=0.87,
        ts="2026-10-09T16:16:15.058Z")
    assert frame["label"] == RYAN_LABEL, "the builder no longer carries `label`"
    assert frame_who(frame) == RYAN_KEY

    # the unnamed case keeps the frame's own only other handle
    anon = pgaze.build_target(
        yaw_deg=0.0, pitch_deg=0.0, frame_ts="2026-10-09T16:16:15.040Z",
        track_id=6, label=None, ts="2026-10-09T16:16:15.058Z")
    assert frame_who(anon) == "track:6"
    assert frame_who({}) is None


def test_a_follow_on_the_roster_key_relays_the_face_it_names(tmp_path) -> None:
    """THE DEFECT, END TO END, on the real chain with the real roster key.

    Pre-fix this delivers nothing: `frame_who` answered `'Ryan'`, the policy
    said `'id:Ryan'`, and every face frame was dropped.
    """
    rig = Rig(tmp_path)
    acquire_named(rig)
    driver = with_policy(rig, Follow(RYAN_KEY))
    frames = run_named(rig, 6.0)

    faces = [f for _, f in frames if is_face(f)]
    assert faces, (
        f"a Follow({RYAN_KEY!r}) delivered no face frame at all: "
        f"passed={driver.counts.passed} dropped={driver.counts.dropped} "
        f"delivered={rig.relay.counters.delivered}")
    assert all(f["label"] == RYAN_LABEL for f in faces), (
        "the rig delivered frames the producer had not named; the test would "
        "pass for the unnamed reason")
    assert driver.counts.dropped == 0, driver.counts
    assert rig.relay.counters.policy_dropped == 0
    # THE BODY'S OWN STATE, which is what "the head follows him" means: the
    # frame was delivered, validated against the frozen v2 schema, and applied
    # by `body/frames.py:_apply_gaze` to `state.target` with his name on it.
    assert rig.state.target is not None, "nothing reached the body's state"
    assert rig.state.target.label == RYAN_LABEL, rig.state.target


def test_the_readable_instrument_is_passed_against_dropped_over_a_window(
        tmp_path) -> None:
    """THE COUNTER PAIR, both polarities, because the policy NAME says nothing.

    `/health` read `policy: follow` while `passed` sat frozen at 22 and
    `dropped` climbed by exactly the cursor's advance (live, 2026-10-09
    16:04-16:05Z). So the pin is the PAIR over a window and in both
    directions: the person the policy names must move `passed` and leave
    `dropped` at zero, and a different person must do the reverse.
    """
    rig = Rig(tmp_path)
    acquire_named(rig)
    driver = with_policy(rig, Follow(RYAN_KEY))
    run_named(rig, 4.0)
    named = (driver.counts.passed, driver.counts.dropped)
    assert named[0] > 0 and named[1] == 0, (
        named, "a Follow on the roster key did not pass its own person's frames")

    # the same rig, the same frames, a policy naming somebody else
    before = (driver.counts.passed, driver.counts.dropped)
    assert rig.relay.set_policy(Follow("id:Somebody-Else"), now=rig.wall[0]), (
        "the relay refused the second policy, so the arm below would be "
        "measuring the FIRST one still in force")
    run_named(rig, 4.0)
    after = (driver.counts.passed, driver.counts.dropped)
    assert after[1] > before[1], (
        before, after, "a Follow on another person dropped nothing: the "
        "matcher has stopped discriminating and `Away`/`Glance` cannot refuse")
    assert after[0] == before[0], (
        before, after, "frames passed for a person the policy does not name")


def mint_anon(rig: Rig, pid: str = "1b7ef7") -> str:
    """Give this rig's live track a pid and let the room model re-key it.

    THE KEY IS PRODUCED BY PRODUCTION, NOT BY THIS HELPER. The pid is set on
    the `Track` and then the real `PeopleModel` is ticked: `people.py:860`
    calls `entity_key(track, now)`, which takes the `anon:` rung because the
    track carries a pid and no carried identity, and `_bind` migrates the
    existing row onto the new key at `:1098`. So the returned string is the
    roster key the room really filed this person under -- asserted below
    against `people.entities`, because a helper that merely FORMATTED
    `f"anon:{pid}"` would agree with a wrong `entity_key` and this is the
    fixture that has to be able to disagree with the code.

    `Rig.face` has no embedding, so the gallery's own mint path (a cluster
    reaching `MINT_FRAMES`) cannot run here; the pid is injected at the one
    attribute that path would set, which leaves the LADDER and the MIGRATION
    -- the two things these arms are about -- entirely production's.
    """
    tracks = list(rig.persons.tracker.detected())
    assert len(tracks) == 1, [t.track_id for t in tracks]
    tracks[0].pid = pid
    for _ in range(3):
        rig.tick([face()])
    key = f"anon:{pid}"
    assert set(rig.persons.people.entities) == {key}, (
        sorted(rig.persons.people.entities),
        "the room model did not re-key the row onto the anon rung, so the "
        "arms below would be measuring the tr: rung under an anon: name")
    assert rig.persons.people.key_migrated_up == 1, (
        rig.persons.people.key_migrated_up,
        "the row did not MIGRATE; a second row was opened instead")
    return key


def test_an_unnamed_person_is_followed_once_the_frame_carries_the_roster_key(
        tmp_path) -> None:
    """TASK 224: THE HALF THAT WAS NOT FIXED, NOW FIXED -- THIS ARM FLIPPED.

    It used to be `test_an_unnamed_person_still_cannot_be_followed`, and it
    pinned the limitation so that a fix would go red deliberately. This is
    that red, resolved: contract 4.10.1 now carries `who`, the roster key off
    perception's own `PersonEntity.key` (`perception/gaze.py:build_target`),
    so `frame_who` answers `anon:<pid>` where it could only answer
    `track:<int>` before and a `Follow('anon:…')` matches the person it is
    about. Ryan, who asked for it: "It should still track and look at a face
    that it is in an active conversation with, following the same decaying
    logic as with a known face."

    WHAT CLOSED IT IS THE FRAME, NOT A LOOSER MATCHER. The companion arm below
    drives a frame for one `anon:` person under a `Follow` naming another and
    asserts it is still dropped -- letting an unmatched frame pass would take
    away the one thing a targeted policy does.

    The frame is built by perception's real `build_target` inside the rig's
    real `GazeStage`, from a key the real `entity_key` produced; see
    `mint_anon`. No hand-written dict appears in either arm, because a fixture
    that spelled the key itself would agree with a wrong writer.
    """
    rig = Rig(tmp_path)
    rig.acquire()                      # the UNNAMED face `Rig.face` builds
    key = mint_anon(rig)
    driver = with_policy(rig, Follow(key))
    frames = run(rig, 3.0)
    assert any(is_face(f) for _, f in frames), (
        "no face frame reached the body for a Follow on the person's own "
        "roster key: the anon rung is still being dropped")
    assert driver.counts.passed > 0, driver.counts
    assert driver.counts.dropped == 0, driver.counts
    #: The seam itself, asserted where it broke: the frame's own answer.
    face_frames = [f for _, f in frames if is_face(f)]
    assert frame_who(face_frames[-1]) == key, (
        frame_who(face_frames[-1]), key,
        "the frame's who is not the roster key the room filed the person "
        "under, which is the whole of the fault this arm covers")


def test_a_frame_for_another_anon_person_is_still_dropped(tmp_path) -> None:
    """The refusal the flip above must NOT have cost: same rung, other person.

    `anon:aaaa` under `Follow('anon:bbbb')` is a frame about somebody the
    policy is not about, and it is dropped. Without this arm the flip is
    satisfiable by a matcher that passes everything, which is the cure the
    old docstring refused by name.
    """
    rig = Rig(tmp_path)
    rig.acquire()
    key = mint_anon(rig, pid="aaaaaa")
    other = "anon:bbbbbb"
    assert other != key
    driver = with_policy(rig, Follow(other))
    frames = run(rig, 3.0)
    assert not any(is_face(f) for _, f in frames)
    assert driver.counts.dropped > 0, driver.counts
    assert driver.counts.passed == 0, driver.counts


def test_the_bottom_rung_is_carried_too_and_is_not_the_wire_integer(
        tmp_path) -> None:
    """A person with no pid yet is `tr:<hex>`, and the frame says so.

    This is the rung the OLD code could not spell at all: `_wire_track_id`
    maps the tracker's 6-hex id to the contract's integer, so `frame_who`
    answered `track:<int>` -- a namespace no roster ever uses. It now answers
    the tracker's own `tr:<hex>`, which is what `people.entity_key` returns
    before a pid is minted, so the two agree by construction.

    Whether a `Follow('tr:…')` is ever RENDERED is the moment's business (its
    roster is the scene's people, `id:` and `anon:`) and is recorded as read,
    not changed here -- brief 224 step 2.
    """
    rig = Rig(tmp_path)
    rig.acquire()
    keys = sorted(rig.persons.people.entities)
    assert len(keys) == 1 and keys[0].startswith("tr:"), keys
    driver = with_policy(rig, Follow(keys[0]))
    frames = run(rig, 3.0)
    face_frames = [f for _, f in frames if is_face(f)]
    assert face_frames, "the bottom rung passed no frame"
    assert frame_who(face_frames[-1]) == keys[0]
    assert not frame_who(face_frames[-1]).startswith(TRACK_WHO_PREFIX), (
        "the frame fell back to the wire-integer spelling, so `who` was "
        "absent from a frame perception built on this code")
    assert driver.counts.passed > 0 and driver.counts.dropped == 0, driver.counts


def test_a_frame_from_an_older_perception_still_reads_by_the_old_ladder(
        tmp_path) -> None:
    """The fallback's reason: a brain restarted before perception.

    The two processes publish independently, so this brain can be handed
    frames built before `who` existed. Those read by the old ladder --
    `id:<label>` else `track:<id>` -- and a `Follow('id:Ryan')` on such a
    frame still works, which is what keeps a restart from blinding the head.

    Built by CALLING the real builder and then removing the key, rather than
    by typing a dict, so the arm keeps testing a real 4.10.1 frame minus one
    field and cannot drift from the writer's shape.
    """
    import perception.gaze as pgaze_mod

    frame = pgaze_mod.build_target(
        yaw_deg=1.0, pitch_deg=2.0, frame_ts="t", ttl_ms=400,
        track_id=7, label="Ryan", who="id:Ryan", ts="t")
    assert frame_who(frame) == "id:Ryan"
    del frame["who"]
    assert frame_who(frame) == f"{ID_KEY_PREFIX}Ryan"
    del frame["label"]
    assert frame_who(frame) == f"{TRACK_WHO_PREFIX}7"


def test_a_null_who_from_a_keyed_producer_is_not_rewritten_into_a_label_key(
        tmp_path) -> None:
    """The fallback is for an ABSENT key, and this arm is why it is not for a
    null one -- except that it is, and deliberately, with the reason pinned.

    `build_target` writes `who` UNCONDITIONALLY (null when the stage has no
    key), never `if who is not None`, because a key that vanishes when it is
    null collapses "no roster key" and "this producer does not publish one"
    into the same blank -- the fault `gaze_policy.py`'s own policy snapshot
    had. So a null `who` beside a `label` is a frame from a keyed producer
    that genuinely had no key, and reading it as `id:<label>` is the right
    answer for it AND for the older-perception frame above; what matters is
    that the KEY is always present, which is what this asserts.
    """
    import perception.gaze as pgaze_mod

    frame = pgaze_mod.build_target(
        yaw_deg=1.0, pitch_deg=2.0, frame_ts="t", ttl_ms=400,
        track_id=7, label="Ryan", ts="t")
    assert "who" in frame, sorted(frame)
    assert frame["who"] is None
    assert frame_who(frame) == f"{ID_KEY_PREFIX}Ryan"
