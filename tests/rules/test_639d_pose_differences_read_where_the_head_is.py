"""Brief 639d: the two readers of pose DIFFERENCES use the measured head.

639, 639b and 639c moved gaze, the roster bearing and the object bearings to
the pose the head is in (`PoseReader.frame_pose`). Two users of how far the
head MOVED still read the pose the body was SENT: `sev._pose_px` (the slew
guard's pose witness: how far the picture moved between two frames because the
head moved) and `body_pose.HeadPoseMotion` (the tracker's camera-motion
shift). When the head does not follow what it was sent -- a refused pose, a
stalled motor, a limiter clipping -- each counted camera motion that did not
happen and missed motion that did.

639d: both read the measured head through `frame_pose(..., sent_fallback=False)`
-- the one reader, with its fallback turned off -- and with no measured pose
fresh enough for the instant they take their existing no-pose path (`None` /
`NoCameraMotion`), never the sent pose as a stand-in.

Each test was run red on 17ee7bc5 (before 639d).
"""

from __future__ import annotations

import math

import pytest
from perception.body_pose import HeadPoseMotion, PoseReader, pose_shift_px
from perception.pixel_scale import DECODED_W
from perception.sev import GRAY_W, SevStage

from tests.rules.test_639_gaze_works_from_where_the_head_is import WALL0, Rows, _row

#: The pose frame's cadence (10 Hz) and each measurement's stated age.
STEP_S = 0.1
AGE_MS = 10.0


class Rig:
    """A real `PoseReader` fed `state.body_pose` rows by the brain's writer."""

    def __init__(self) -> None:
        self.rows = Rows()
        self.wall = [WALL0]
        self.seq = 0
        self.reader = PoseReader(self.rows.get, clock=lambda: self.wall[0])

    def pose(self, *, sent: float, measured: float | None,
             age_ms: float = AGE_MS) -> None:
        """One pose frame received at the rig's wall clock, then a step."""
        self.seq += 1
        self.rows.row = _row(self.seq, self.wall[0], sent=(sent, 0.0),
                             measured=None if measured is None else (measured, 0.0),
                             age_ms=age_ms)
        self.reader.poll()

    def step(self) -> None:
        self.wall[0] += STEP_S

    def ramp(self, n: int, *, sent: tuple[float, float],
             measured: tuple[float, float] | None) -> None:
        """`n` pose frames, sent (and measured) going linearly a -> b."""
        for i in range(n):
            u = i / (n - 1)
            self.pose(sent=sent[0] + u * (sent[1] - sent[0]),
                      measured=(None if measured is None
                                else measured[0] + u * (measured[1] - measured[0])))
            if i < n - 1:
                self.step()


# ---------------------------------------------------------------------------
# sev._pose_px: the slew guard
# ---------------------------------------------------------------------------


def _gray_px(d_yaw_deg: float) -> float:
    """What a yaw delta moves the picture, in the guard's gray pixels."""
    dx, dy = pose_shift_px(d_yaw_deg=d_yaw_deg, d_pitch_deg=0.0)
    return math.hypot(dx, dy) * (GRAY_W / float(DECODED_W))


def _sev_px(tmp_path, rig: Rig) -> float | None:
    """The slew guard's pose witness over the ramp's first and last frame."""
    stage = SevStage(object(), pose=rig.reader, start=False,
                     yield_to_speech=False, keyframe_dir=str(tmp_path / "kf"))
    t0 = WALL0 - AGE_MS / 1000.0
    t1 = rig.wall[0] - AGE_MS / 1000.0
    return stage._pose_px(t0, t1)


def test_sev_the_head_sent_20_deg_and_staying_put_is_no_camera_motion(tmp_path):
    """Sent 0 -> 20 deg, the head measured at 0 throughout: the picture did not
    move, so the guard's pose witness says no motion. RED before 639d: the
    sent delta, 20 deg (25.3 gray px)."""
    rig = Rig()
    rig.ramp(6, sent=(0.0, 20.0), measured=(0.0, 0.0))
    px = _sev_px(tmp_path, rig)
    assert px is not None, "a measured head was there: this is not the no-pose path"
    assert px == 0.0


def test_sev_the_head_moving_with_nothing_sent_is_camera_motion(tmp_path):
    """Sent held at 0, the head measured moving 0 -> 20 deg (a voice or a hand
    pushed it): the picture moved, and the guard's pose witness says so. RED
    before 639d: the sent delta, 0."""
    rig = Rig()
    rig.ramp(6, sent=(0.0, 0.0), measured=(0.0, 20.0))
    px = _sev_px(tmp_path, rig)
    assert px is not None
    assert px == pytest.approx(_gray_px(20.0))
    assert px > 0.0


# ---------------------------------------------------------------------------
# body_pose.HeadPoseMotion: the tracker's camera-motion shift
# ---------------------------------------------------------------------------


def test_motion_the_head_sent_20_deg_and_staying_put_is_no_shift():
    """RED before 639d: the shift was the sent 20 deg, every track thrown
    across the frame with the head not moving."""
    rig = Rig()
    motion = HeadPoseMotion(rig.reader)
    rig.pose(sent=0.0, measured=0.0)
    assert motion.shift(0.0) == (0.0, 0.0)
    rig.step()
    rig.pose(sent=20.0, measured=0.0)
    assert motion.shift(0.0) == (0.0, 0.0)
    assert motion.bumps == 0
    assert motion.skipped_no_pose == 0, "the measured head was there"


def test_motion_the_head_moving_with_nothing_sent_is_a_shift():
    """RED before 639d: the sent pose did not move, so no shift."""
    rig = Rig()
    motion = HeadPoseMotion(rig.reader)
    rig.pose(sent=0.0, measured=0.0)
    motion.shift(0.0)
    rig.step()
    rig.pose(sent=0.0, measured=20.0)
    dx, dy = motion.shift(0.0)
    assert dx > 0 and dy == 0.0
    assert motion.bumps == 1
    assert motion.last_delta_deg == (20.0, 0.0)


# ---------------------------------------------------------------------------
# No measured pose: the no-pose path, never the sent pose
# ---------------------------------------------------------------------------


def test_a_missing_or_stale_measured_pose_takes_the_no_pose_path(tmp_path):
    """The sent pose is fresh and moves 20 deg; the frames carry no
    measurement (an older body, or the daemon unreadable), then a measurement
    too old for the instant. Both readers take their no-pose path: the guard's
    witness is None (not used) and the tracker's shift is `NoCameraMotion`,
    counted. RED before 639d: both used the sent 20 deg."""
    rig = Rig()
    rig.ramp(6, sent=(0.0, 20.0), measured=None)
    assert _sev_px(tmp_path, rig) is None

    rig = Rig()
    motion = HeadPoseMotion(rig.reader)
    rig.pose(sent=0.0, measured=None)
    assert motion.shift(0.0) == (0.0, 0.0)
    rig.step()
    rig.pose(sent=20.0, measured=None)
    assert motion.shift(0.0) == (0.0, 0.0)
    assert motion.skipped_no_pose == 2
    assert motion.bumps == 0

    # stale: the body says each measurement is a second old.
    rig = Rig()
    motion = HeadPoseMotion(rig.reader)
    rig.pose(sent=0.0, measured=0.0, age_ms=1000.0)
    motion.shift(0.0)
    rig.step()
    rig.pose(sent=20.0, measured=20.0, age_ms=1000.0)
    assert motion.shift(0.0) == (0.0, 0.0)
    assert motion.skipped_no_pose == 2


# ---------------------------------------------------------------------------
# An over-wide bracket: the head could have gone and come back inside it
# ---------------------------------------------------------------------------

#: Two measurements 0.5 s apart: wider than `MEASURED_STALE_S` (0.3 s), so a
#: frame between them has no measured pose -- though each frame below is
#: within 0.3 s of the nearer measurement, which is all 4628e3e3 checked.
WIDE_S = 0.5


def _wide_bracket() -> Rig:
    rig = Rig()
    rig.pose(sent=0.0, measured=0.0)
    rig.wall[0] = WALL0 + WIDE_S
    rig.pose(sent=0.0, measured=0.0)
    return rig


def test_two_frames_inside_an_over_wide_bracket_read_none_for_the_slew_guard(tmp_path):
    """RED on 4628e3e3: both frames were interpolated (0.0, a still head the
    readings cannot vouch for)."""
    rig = _wide_bracket()
    stage = SevStage(object(), pose=rig.reader, start=False,
                     yield_to_speech=False, keyframe_dir=str(tmp_path / "kf"))
    t0 = WALL0 - AGE_MS / 1000.0
    assert stage._pose_px(t0 + 0.1, t0 + 0.2) is None


def test_two_frames_inside_an_over_wide_bracket_read_none_for_the_tracker():
    """The tracker asks at its reader's clock; set inside the bracket, both
    ticks take the no-pose path. RED on 4628e3e3: neither did."""
    rig = _wide_bracket()
    motion = HeadPoseMotion(rig.reader)
    t0 = WALL0 - AGE_MS / 1000.0
    for at in (t0 + 0.1, t0 + 0.2):
        rig.wall[0] = at
        assert motion.shift(0.0) == (0.0, 0.0)
    assert motion.skipped_no_pose == 2


def test_a_bracket_inside_the_bound_is_still_interpolated(tmp_path):
    """The control: the 10 Hz cadence (0.1 s brackets) is interpolated and the
    witness is the delta between the two frames' poses."""
    rig = Rig()
    rig.ramp(3, sent=(0.0, 0.0), measured=(0.0, 20.0))
    stage = SevStage(object(), pose=rig.reader, start=False,
                     yield_to_speech=False, keyframe_dir=str(tmp_path / "kf"))
    t0 = WALL0 - AGE_MS / 1000.0
    assert stage._pose_px(t0 + 0.05, t0 + 0.15) == pytest.approx(_gray_px(10.0), rel=1e-4)
