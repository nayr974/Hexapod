"""Brief 640: it looks a little upward when it looks around (decision 240).

Ryan, 2026-11-25: "I'd like to add a slight upward looking bias towards looking
around. The robot is usually below any people around it not directly at
head-height" and "or some other algorithm for looking up more frequently".

THE CHOOSERS. Where the head looks when it is not tracking a face or a target
is chosen in two places, and both are driven here through the real driver:

  * `GazePolicyDriver._explore_step`, the one bearing chooser that `Explore`,
    `Away` and the look aside share;
  * `OrientReflex.feed`'s turn toward a sound (searching for who spoke), whose
    pitch is the driver's `look_pitch`.

The rest are the face's or a target's (follow, the hold, the return to him,
the arrival glance, the claim's orient, an object glance, 651's close look),
or the rest pose's (the sleep drift, depth 1). The body's own idle chooser
(`body/motion/idle.py`, `GlanceDriver` / `ExploreBuckets`) is yaw-only, off
(`IDLE_REFRESH_ENABLED`) and has no caller, so the body is unchanged.

THE FACE MAP'S SOURCE is the `body.pose` edge row: the head came to rest
following a named face. The rows here are written by the real writer
(`BodyTelemetry.pose`) into a real store and read back by the real reader
(`telemetry.settled_face_poses`).

Seeded RNG; no date literal; no sleep. The clock is the store's own wall
clock read once, because the rows' `ts` is the store's.
"""

from __future__ import annotations

import math
import random
import statistics
import time

from body.motion import channels as bch
from body.motion import gaze as bgaze
from body.motion import limiter as blimiter
from body.motion import manager as bmanager
from body.motion import voices as bvoices
from body.motion import workspace as bworkspace
from brain.body import BodyTelemetry
from brain.body import gaze_policy as gp
from brain.body import orient as orient_mod
from brain.body import telemetry as btel
from brain.body.gaze_policy import Away, Explore, Follow, GazePolicyDriver
from brain.body.gaze_relay import GazeRelay
from brain.body.hub import Hub
from brain.body.orient import OrientReflex
from brain.store import Store

#: The planning session's starting figure, the brief's own number, typed here
#: so the test does not read the figure it is testing from the code under test.
UPWARD_DEG = 8.0
SEED = 640
DT = 1.0
SPAN_S = 40_000.0


def goal_choices(driver: GazePolicyDriver, at0: float, *, span_s: float = SPAN_S,
                 dt: float = DT) -> tuple[list[tuple[float, float]], list[float]]:
    """Tick `driver` for `span_s`; every goal it chooses (yaw, pitch), and
    every pitch it pushes to the body."""
    goals: list[tuple[float, float]] = []
    pushed: list[float] = []
    last = None
    at = at0
    while at < at0 + span_s:
        at += dt
        frame = driver.tick(at)
        if frame is not None:
            pushed.append(float(frame["target"]["pitch_deg"]))
        now = (driver.goal_yaw, driver.goal_pitch, driver._next_goal_at)
        if now != last:
            goals.append((driver.goal_yaw, driver.goal_pitch))
            last = now
    return goals, pushed


def limiter_pitch_ok(pitch_deg: float) -> bool:
    """Is a gaze target at `pitch_deg` inside 629c's bounds as the body sends
    it: the head pitch channel's position bound with the mood posture's
    largest pitch on top either way, and reachable at the rest height?"""
    channels = bch.build_default_channels()
    lim = blimiter.SendLimiter(channels, pitch_offset_rad=bmanager.HEAD_PITCH_OFFSET_RAD)
    pitch_ch = bgaze._head_xyzrpy(0.0, pitch_deg)[4]
    lo, hi = lim.lo[bch.CH_HEAD_PITCH], lim.hi[bch.CH_HEAD_PITCH]
    for posture in (-bvoices.POSTURE_PITCH_RAD, 0.0, bvoices.POSTURE_PITCH_RAD):
        ch = pitch_ch + posture
        if not lo <= ch <= hi:
            return False
        if not bworkspace.reachable(0.0, 0.0, ch + lim.pitch_offset_rad, 0.0):
            return False
    return True


def seed_rows(store: Store, *, n: int, pose_yaw: float, pose_pitch: float,
              who: str = "id:ryan", policy: str = "follow") -> None:
    """`n` looks that settled on a face, written by the production writer."""
    telemetry = BodyTelemetry(store, gaze_target=lambda: (who, policy, 1.0))
    for _ in range(n):
        telemetry.pose({"yaw_deg": pose_yaw + 3.0, "pitch_deg": pose_pitch - 2.0,
                        "moving": True, "ts": None})
        telemetry.pose({"yaw_deg": pose_yaw, "pitch_deg": pose_pitch,
                        "moving": False, "ts": None})


def seeded_driver(store: Store, at: float, policy=None) -> GazePolicyDriver:
    driver = GazePolicyDriver(policy or Explore(), rng=random.Random(SEED), at=at)
    driver.seed_face_map(btel.settled_face_poses(store, at - gp.FACE_MAP_SEED_S), at)
    return driver


def pose_of_target(yaw: float, pitch: float) -> tuple[float, float]:
    """The `body.pose` a gaze target settles at, by the body's own numbers."""
    gain = bgaze.TARGET_GAIN
    return yaw * gain, pitch * gain - math.degrees(bmanager.HEAD_PITCH_OFFSET_RAD)


# ---- 1. the upward centre ---------------------------------------------------


def test_idle_choices_centre_upward_by_the_figure_and_stay_inside_the_limiter() -> None:
    for policy in (Explore(), Away(who=None)):
        driver = GazePolicyDriver(policy, rng=random.Random(SEED), at=0.0)
        goals, pushed = goal_choices(driver, 0.0)
        pitches = [p for _y, p in goals]
        assert len(pitches) > 900, len(pitches)
        mean = statistics.fmean(pitches)
        assert abs(mean - UPWARD_DEG) <= 0.5, (
            f"{policy.kind}: the idle pitch centres at {mean:.2f} deg, "
            f"not {UPWARD_DEG} up")
        spread = max(pitches) - min(pitches)
        assert 15.0 <= spread <= 16.0, f"the spread moved: {spread:.2f} deg"
        bad = [p for p in pitches + pushed if not limiter_pitch_ok(p)]
        assert not bad, f"{len(bad)} idle pitches past the limiter, e.g. {bad[:3]}"
    #: The figure against the camera's vertical field, derived from the 98 deg
    #: horizontal one over the 16:9 frame: the centre is well inside half of it.
    assert abs(gp.camera_vertical_field_deg() - 65.8) < 0.1
    assert gp.PITCH_CENTRE_DEG == UPWARD_DEG
    assert gp.PITCH_RANGE_DEG == (0.0, 16.0)


def test_the_turn_toward_a_sound_looks_upward(tmp_path) -> None:
    at = 1000.0
    relay = GazeRelay(Hub(), session_id="reachy", path=tmp_path / "absent.json",
                      clock=lambda: at,
                      policy=GazePolicyDriver(Explore(), rng=random.Random(SEED), at=at))
    reflex = OrientReflex(relay)
    #: 652b/652c: the array reads 0 to 180 with 90 ahead, below 90 left, so a
    #: head bearing of 80 deg left is the reading `DOA_AHEAD_DEG - 80`.
    assert reflex.feed(orient_mod.DOA_AHEAD_DEG - 80.0, None, 0.0, at) is False
    assert reflex.feed(orient_mod.DOA_AHEAD_DEG - 76.0, None, 0.0, at + 1.0) is True
    orient = relay.policy.policy
    assert isinstance(orient, gp.Orient)
    assert orient.pitch_deg == UPWARD_DEG, orient


# ---- 2. the face map weights the choice --------------------------------------


def test_a_face_map_weights_the_choices_toward_where_faces_were_found(tmp_path) -> None:
    face_yaw, face_pitch = 30.0, 22.0
    pose_yaw, pose_pitch = pose_of_target(face_yaw, face_pitch)
    at = time.time()
    with Store.open(tmp_path / "hexapod.db") as store:
        plain = GazePolicyDriver(Explore(), rng=random.Random(SEED), at=at)
        #: Below "enough": the upward centre alone, the very same choices.
        seed_rows(store, n=int(gp.FACE_MAP_ENOUGH // 2), pose_yaw=pose_yaw,
                  pose_pitch=pose_pitch)
        #: And rows that are not a settled look on a face teach nothing.
        seed_rows(store, n=200, pose_yaw=-pose_yaw, pose_pitch=-20.0, policy="explore")
        thin = seeded_driver(store, at)
        assert thin.face_map.seeded == int(gp.FACE_MAP_ENOUGH // 2)
        assert not thin.face_map.enough(at)
        plain_goals, _ = goal_choices(plain, at)
        assert goal_choices(thin, at)[0] == plain_goals, (
            "a map that does not hold enough changed the choice")

        seed_rows(store, n=200, pose_yaw=pose_yaw, pose_pitch=pose_pitch)
        full = seeded_driver(store, at)
        assert full.face_map.enough(at)
        full_goals, full_pushed = goal_choices(full, at)

    def in_face_bucket(goals):
        return sum(1 for y, _p in goals if abs(y - face_yaw) < 10.0) / len(goals)

    plain_mean = statistics.fmean(p for _y, p in plain_goals)
    full_mean = statistics.fmean(p for _y, p in full_goals)
    assert full_mean > plain_mean + 8.0, (plain_mean, full_mean)
    at_faces = [p for y, p in full_goals if abs(y - face_yaw) < 10.0]
    assert abs(statistics.fmean(at_faces) - face_pitch) < 2.0, statistics.fmean(at_faces)
    assert in_face_bucket(full_goals) > in_face_bucket(plain_goals) + 0.1, (
        in_face_bucket(plain_goals), in_face_bucket(full_goals))
    #: A weighting, never a rule: every bearing the plain head chose is still
    #: chosen.
    assert {round(y) for y, _p in full_goals} == {round(y) for y, _p in plain_goals}
    bad = [p for _y, p in full_goals if not limiter_pitch_ok(p)] + \
        [p for p in full_pushed if not limiter_pitch_ok(p)]
    assert not bad, bad[:3]


def test_the_bias_is_clipped_by_the_limiter_never_past_it(tmp_path) -> None:
    at = time.time()
    with Store.open(tmp_path / "hexapod.db") as store:
        seed_rows(store, n=400, pose_yaw=0.0, pose_pitch=60.0)
        driver = seeded_driver(store, at)
        goals, pushed = goal_choices(driver, at)
    pitches = [p for _y, p in goals] + pushed
    assert max(pitches) <= gp.PITCH_REACH_DEG
    assert max(pitches) > gp.PITCH_RANGE_DEG[1], "the map moved nothing"
    assert all(limiter_pitch_ok(p) for p in pitches)


def test_the_map_learns_live_and_fades_so_it_follows_a_moved_robot() -> None:
    driver = GazePolicyDriver(Follow(None), rng=random.Random(SEED), at=0.0)
    at = 0.0
    pose_yaw, pose_pitch = pose_of_target(30.0, 22.0)
    for _ in range(200):
        at += 2.0
        driver.on_frame({"target": {"yaw_deg": 30.0, "pitch_deg": 22.0},
                         "label": "ryan"}, at)
        driver.note_pose(pose_yaw, pose_pitch, True, at + 0.05)
        driver.note_pose(pose_yaw, pose_pitch, False, at + 0.5)
    assert driver.face_map.learned == 200
    assert abs(driver.face_map.centre_deg(30.0, at) - 22.0) < 1.5
    #: Moved: faces now found low and to the other side, for two days.
    later = at + 2 * gp.FACE_MAP_HALF_LIFE_S
    low_yaw, low_pitch = pose_of_target(-30.0, 2.0)
    for n in range(200):
        t = later + 2.0 * n
        driver.on_frame({"target": {"yaw_deg": -30.0, "pitch_deg": 2.0},
                         "label": "ryan"}, t)
        driver.note_pose(low_yaw, low_pitch, True, t + 0.05)
        driver.note_pose(low_yaw, low_pitch, False, t + 0.5)
    end = later + 400.0
    assert driver.face_map.weight[gp.Buckets.index_for(30.0)] < 60.0
    assert abs(driver.face_map.centre_deg(-30.0, end) - 2.0) < 3.0
    #: A head that settles while exploring, with no face sent, teaches nothing.
    idle = GazePolicyDriver(Explore(), rng=random.Random(SEED), at=0.0)
    idle.note_pose(0.0, 10.0, True, 1.0)
    idle.note_pose(0.0, 10.0, False, 2.0)
    assert idle.face_map.learned == 0


# ---- 3. tracking is the face's ----------------------------------------------


def test_a_tracked_face_target_is_unchanged_by_the_bias(tmp_path) -> None:
    at = time.time()
    with Store.open(tmp_path / "hexapod.db") as store:
        seed_rows(store, n=400, pose_yaw=20.0, pose_pitch=25.0)
        rows = btel.settled_face_poses(store, at - gp.FACE_MAP_SEED_S)
    #: The face walks across and up the frame; the head follows it under the
    #: room's `Follow(None)` and under a named `Follow` (469's move, then look).
    faces = [(-12.0 + 0.9 * n, -4.0 + 0.6 * n) for n in range(60)]
    for policy in (Follow(None), Follow(who="id:ryan")):
        out = {}
        for name in ("biased", "plain"):
            driver = GazePolicyDriver(policy, rng=random.Random(SEED), at=at)
            if name == "biased":
                driver.seed_face_map(rows, at)
                assert driver.face_map.enough(at)
            sent, t = [], at
            for yaw, pitch in faces:
                t += 0.6
                got = driver.on_frame({"target": {"yaw_deg": yaw, "pitch_deg": pitch},
                                       "label": "ryan", "frame_ts": None}, t)
                sent.append(None if got is None else
                            (round(got["target"]["yaw_deg"], 6),
                             round(got["target"]["pitch_deg"], 6)))
                driver.note_pose(*pose_of_target(*(sent[-1] or (yaw, pitch))), True,
                                 t + 0.05)
                driver.note_pose(*pose_of_target(*(sent[-1] or (yaw, pitch))), False,
                                 t + 0.4)
                driver.tick(t + 0.45)
            out[name] = sent
        assert out["biased"] == out["plain"], policy
        assert out["plain"][0] == faces[0], (
            "the face decides: the first look is the face's own bearing")
        moved = {p for p in out["plain"] if p is not None}
        assert len(moved) > 5, f"{policy}: the head did not follow the face"
        assert max(p for _y, p in moved) > 20.0, "the face's own climb was not followed"


# ---- 4. the rest pose --------------------------------------------------------


def test_the_rest_pose_is_unchanged_by_the_bias(tmp_path) -> None:
    at = time.time()
    with Store.open(tmp_path / "hexapod.db") as store:
        seed_rows(store, n=400, pose_yaw=20.0, pose_pitch=25.0)
        rows = btel.settled_face_poses(store, at - gp.FACE_MAP_SEED_S)
    state = {"depth": 1.0, "resting": False}
    driver = GazePolicyDriver(Explore(checkin_s=(1e6, 2e6)), rng=random.Random(SEED),
                              at=at, rest=lambda: (state["depth"], state["resting"]))
    driver.seed_face_map(rows, at)
    assert driver.face_map.enough(at)
    for n in range(1, 200):
        driver.tick(at + 0.1 * n)
    #: Depth 1, not yet asleep: the goal is the rest pose, not the map's.
    assert (driver.goal_yaw, driver.goal_pitch) == (0.0, 0.0)
    state["resting"] = True
    last = None
    for n in range(200, 2000):
        frame = driver.tick(at + 0.1 * n)
        if frame is not None:
            last = frame
    assert (driver.goal_yaw, driver.goal_pitch) == (0.0, gp.SLEEP_PITCH_DEG)
    assert last is None or last["target"]["pitch_deg"] == gp.SLEEP_PITCH_DEG
    assert gp.SLEEP_PITCH_DEG == 0.0


# ---- the declared body numbers ------------------------------------------------


def test_the_pose_conversion_is_the_bodys_own() -> None:
    assert gp.BODY_TARGET_GAIN == bgaze.TARGET_GAIN
    assert math.radians(gp.POSE_PITCH_OFFSET_DEG) == bmanager.HEAD_PITCH_OFFSET_RAD
    yaw, pitch = gp.target_of_pose(*pose_of_target(17.0, 9.0))
    assert abs(yaw - 17.0) < 1e-9 and abs(pitch - 9.0) < 1e-9
    assert limiter_pitch_ok(gp.PITCH_REACH_DEG) and limiter_pitch_ok(-gp.PITCH_REACH_DEG)
