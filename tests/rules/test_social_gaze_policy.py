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
    FOLLOW_ANY,
    POLICY_ENV,
    SLEW_DEG_PER_S,
    SLEW_DT_MAX_S,
    SYNTH_TTL_MS,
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
