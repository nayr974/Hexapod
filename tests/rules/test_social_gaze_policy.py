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

import pytest
from brain.app import Config
from brain.body.gaze_policy import (
    AWAY_CLEAR_DEG,
    EXPLORE_PERIOD_S,
    FOLLOW_ANY,
    ORIENT_SLEW_DEG_PER_S,
    POLICY_ENV,
    SLEW_DEG_PER_S,
    SLEW_DT_MAX_S,
    SYNTH_TTL_MS,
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
)
from brain.social import rows as social_rows
from brain.store import Store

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
