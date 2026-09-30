"""Task 111 B.3: the head tap, from the body's sensor to the brain's mute.

Ryan, 2026-09-25 19:39Z, verbatim: "I want the head tap to mute and unmute."

`frames.py:282 touch()` had no caller, so the brain's gesture recogniser --
complete and tested since task 39 Part E -- had never been fed once. These are
the tests of the WHOLE SEQUENCE across the two boxes' code, which is the only
place the fault could have hidden: every existing test of either half injects
its own input, and the production path between them is the one nothing drove.

Each test drives a real `TouchReporter`, validates every frame it emits against
`docs/contracts/body-protocol-v2.schema.json`, parses it with the brain's real
`v2.parse`, feeds it to a real `GestureRecogniser` over a real `MuteSwitch`
against a real `Store`, and reads the mute back out of the store.

WHAT IS NOT DRIVEN HERE, AND WHY. `server.dispatch` takes the brain's own
`time.monotonic()` for the gesture's clock, so a test going through it cannot
place two knocks a second apart -- they would arrive microseconds apart and be
read as one knock's ringing, which is the detector working correctly and a test
proving nothing. So the touch frame is handed to the recogniser the way
`server.py:664-674` hands it over, one line, with the clock the test drives.
Dispatch's routing has its own tests; the subject here is the sequence.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import pathlib

import jsonschema
import pytest
from body.motion.touch import (
    ACCEL_MS2,
    MAX_CMD_SPEED,
    REQUIRE_ACCEL,
    SETTLE_S,
    TouchReporter,
)
from brain.body import v2
from brain.body.gesture import TOUCH_WARMUP_S, GestureRecogniser
from brain.body.mute import MuteSwitch
from brain.store import Store

from body import frames as bf

REPO = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = json.loads(
    (REPO / "docs" / "contracts" / "body-protocol-v2.schema.json").read_text("utf-8")
)
VALIDATOR = jsonschema.Draft202012Validator(SCHEMA)

T0 = dt.datetime(2026, 9, 25, 11, 0, 0, tzinfo=dt.UTC)
POLL_S = 1.0 / 50.0

#: A head pose at rest: identity rotation, the head 0.2 m up. Rows, not slices
#: -- `head.HeadPose` indexes by row and so does an `ndarray`.
REST = (
    (1.0, 0.0, 0.0, 0.0),
    (0.0, 1.0, 0.0, 0.0),
    (0.0, 0.0, 1.0, 0.2),
    (0.0, 0.0, 0.0, 1.0),
)
#: Gravity as the accelerometer reports it while the robot sits still.
GRAVITY = (0.0, 0.0, 9.81)
#: A knock: well above `ACCEL_MS2` (6.0), inside the 7-16 m/s^2 the hardware
#: measured for real knocks on 2026-07-11.
KNOCK = (10.0, 0.0, 9.81)


class Manager:
    """Only `get_touch_snapshot()` is reached, which is the whole seam."""

    def __init__(self) -> None:
        self.cmd_head: object | None = REST
        self.max_speed = 0.0

    def get_touch_snapshot(self):
        return self.cmd_head, self.max_speed


class Source:
    """The SDK object's two reads. On the robot this is `ReachyMini`."""

    def __init__(self) -> None:
        self.head = REST
        self.accel: tuple[float, float, float] | None = GRAVITY

    def get_current_head_pose(self):
        return self.head

    @property
    def imu(self):
        return None if self.accel is None else {"accelerometer": self.accel}


class Rig:
    """A reporter driven one poll at a time, its frames on the wire and in the brain."""

    def __init__(self, tmp_path, **kw) -> None:
        self.manager = Manager()
        self.source = Source()
        self.t = 0.0
        self.sent: list[dict] = []
        self.send_ok = True
        self.reporter = TouchReporter(
            self.manager, self._send, bf.touch,
            source=self.source, now_iso=self.wall_iso, **kw,
        )
        self.store = Store.open(tmp_path / "store.db")
        self.frames_pushed: list[dict] = []
        self.switch = MuteSwitch(
            self.store, broadcast=self._push, writer="test-gesture",
        )
        self.rows: list[dict] = []
        self.gesture = GestureRecogniser(self.switch, ledger=self.rows.append)

    def wall_iso(self) -> str:
        return bf.iso_ms(T0 + dt.timedelta(seconds=self.t))

    def _push(self, frame, session=None) -> int:
        self.frames_pushed.append(frame)
        return 1

    def _send(self, frame: dict) -> bool:
        VALIDATOR.validate(frame)
        self.sent.append(frame)
        if not self.send_ok:
            return False
        #: Straight into the brain, the way `server.py:664-674` does it: the
        #: real parser, then the recogniser with this test's clock.
        parsed = v2.parse(frame)
        assert parsed is not None, f"the brain did not recognise {frame}"
        assert parsed.kind == "touch"
        self.gesture.touch(
            {**parsed.data, "ts": frame.get("ts")}, session_id="reachy", now=self.t,
        )
        return True

    def poll(self, n: int = 1) -> None:
        for _ in range(n):
            self.t += POLL_S
            self.reporter.sample(self.t, POLL_S)

    def knock(self) -> None:
        """One physical knock: the accelerometer spikes for one sample."""
        self.source.accel = KNOCK
        self.poll()
        self.source.accel = GRAVITY
        self.poll()

    def muted(self) -> bool:
        return self.switch.read()


@pytest.fixture
def rig(tmp_path):
    r = Rig(tmp_path)
    #: Let the baselines prime and the body read as settled before anything is
    #: asked of it; without this the first sample of any channel primes rather
    #: than fires, which is the detectors' design and not the test's subject.
    r.poll(10)
    #: The body has been up for an hour, so the far side's warm-up is long past
    #: -- test 2 is the one that drives the warm-up deliberately.
    r.gesture.note_uptime("reachy", 3600.0, now=r.t)
    return r


# ==========================================================================
# 1. the sequence Ryan asked for: mute, and unmute
# ==========================================================================


def test_two_knocks_a_second_apart_mute_the_robot_and_two_more_unmute_it(rig) -> None:
    """**THE TEST THE FEATURE IS.** Nothing in either half of this was broken;
    the two halves had simply never met, because the body had no caller for
    `frames.touch`.

    The gap is 1.0 s, which is the cadence the hardware measured on 2026-07-11
    ("natural bump-bump cadence ~1.0-1.1 s") and which is why the far side's
    max gap is 1.4 and not the constructor default of 0.9 that would have
    expired it.
    """
    assert rig.muted() is False

    rig.knock()
    rig.poll(48)          # ~0.96 s later, inside the 1.4 s max gap
    rig.knock()
    assert rig.muted() is True, "the first double tap muted the robot"

    #: Past the 2.0 s cooldown -- inside it the second pair is swallowed, which
    #: is what stops one knock's ringing flickering the mute.
    rig.poll(120)
    rig.knock()
    rig.poll(48)
    rig.knock()
    assert rig.muted() is False, "and the second double tap unmuted it -- both"

    #: One ledger row per DETECTED tap, and both of these fired.
    fired = [row for row in rig.rows if row.get("fired")]
    assert len(fired) == 2, rig.rows
    assert [row["muted"] for row in fired] == [True, False]
    assert all(row["gesture"] == "double_tap" for row in fired)


def test_both_edges_reach_the_wire_for_every_knock(rig) -> None:
    """The far side's expiry branch depends on it, in its own words: "the body
    sends both edges, so the detector sees the gaps it needs without a timer of
    its own". A press-only stream leaves that branch unreachable."""
    rig.knock()
    assert [f["touched"] for f in rig.sent] == [True, False]
    press, release = rig.sent
    assert press["sensor"] == "head" and release["sensor"] == "head"
    assert press["held_ms"] is None, "a press has held nothing yet"
    assert release["held_ms"] == 20, "one poll at 50 Hz, in ms"


def test_one_knock_alone_never_moves_the_mute(rig) -> None:
    """A lone knock expires. This is the case a press-only body would have got
    wrong the other way, and it is the commonest touch there is -- the robot
    gets bumped."""
    rig.knock()
    rig.poll(200)             # four seconds: far past the 1.4 s max gap
    assert rig.muted() is False
    assert rig.rows == [], "nothing was DETECTED, so there is no row to write"


# ==========================================================================
# 2. the warm-up sequence: a body that has just booted
# ==========================================================================


def test_a_real_double_tap_inside_the_warmup_is_detected_and_does_not_fire(
    tmp_path,
) -> None:
    """**THE ROBOT MUST NOT MUTE ITSELF AT BOOT**, which is what
    `TOUCH_WARMUP_S` is for: "motor enable, neutral goto, load spikes" all read
    as touch, and a muted robot looks like a robot that is not listening.

    The sequence is what matters: the body reports the edges either way -- it
    judges nothing, so it cannot be the thing that suppresses -- and the far
    side detects the pair and refuses to fire it. A suppression that left no
    trace would be indistinguishable from a dead sensor, so the row is written
    with its reason.
    """
    rig = Rig(tmp_path)
    rig.poll(10)
    #: The body booted two seconds ago, and says so the way a `status` frame
    #: does (contract 3.10's `uptime_s`, via `note_uptime`).
    rig.gesture.note_uptime("reachy", 2.0, now=rig.t)

    rig.knock()
    rig.poll(48)
    rig.knock()

    assert rig.muted() is False, "the warm-up refused it"
    assert len(rig.sent) == 4, "and the BODY still reported all four edges"
    detected = [row for row in rig.rows if not row["fired"]]
    assert len(detected) == 1 and detected[0]["suppressed"] == "warmup", rig.rows

    #: The same tap once the warm-up is past. `note_uptime` is called again as
    #: a live body would, and the recorded start can only move backwards, so
    #: this cannot re-arm the suppression.
    rig.poll(int((TOUCH_WARMUP_S + 1.0) / POLL_S))
    rig.gesture.note_uptime("reachy", 2.0 + rig.t, now=rig.t)
    rig.knock()
    rig.poll(48)
    rig.knock()
    assert rig.muted() is True, "and the same gesture fires once the body is warm"


# ==========================================================================
# 3. the self-motion sequence: the robot's own gesture is not a tap
# ==========================================================================


def test_the_robots_own_move_is_not_a_tap_and_a_knock_after_it_still_is(
    tmp_path,
) -> None:
    """**THE SEQUENCE THAT WOULD HAVE MUTED THE ROBOT EVERY TIME IT MOVED.**

    While a commanded move is in flight the servos lag it, so the
    commanded-versus-measured deviation the pose-jerk channel reads is large
    and fast -- the robot's own tracking error, not a hand. The gate is the
    commanded speed, and the sequence has three parts that a predicate test
    cannot cover: the move, the settle, and a real knock after it. The middle
    one is the trap: a stale previous sample carried across the move reads the
    whole move as one jerk on the FIRST settled poll, which is why
    `PoseJerk.reset()` is called on every unsettled sample and not merely once
    when the move begins.

    Driven with `require_accel=False` (task 118): the pose channel's own gate is
    the subject, and since decision 20 the robot's default never sends a
    pose-only knock at all.
    """
    rig = Rig(tmp_path, require_accel=False)
    rig.poll(10)
    rig.gesture.note_uptime("reachy", 3600.0, now=rig.t)
    #: No accelerometer at all: a Lite unit, so the pose-jerk channel is the
    #: only one and this test cannot pass by the other channel's silence.
    rig.source.accel = None
    rig.poll(5)
    before = len(rig.sent)

    #: The robot moves itself: a channel above the 0.6 rad/s gate, and servo
    #: lag growing to 6 mm over five polls -- rates far above the 0.035 m/s
    #: knock floor.
    rig.manager.max_speed = MAX_CMD_SPEED + 0.4
    for lag in (0.002, 0.004, 0.005, 0.006, 0.006):
        rig.source.head = (
            REST[0], REST[1], (0.0, 0.0, 1.0, 0.2 + lag), REST[3],
        )
        rig.poll()
    assert len(rig.sent) == before, "not one touch frame while the robot moved itself"

    #: It stops, AND THE DEFLECTION STAYS -- the servos hold a steady-state
    #: error at the new pose, which is the whole reason a baseline exists. This
    #: is what makes the next assertion the trap it is: a `_prev` carried from
    #: before the move would meet a deviation 6 mm larger on the first settled
    #: poll and read the entire move as one jerk.
    rig.manager.max_speed = 0.0
    rig.poll(int(SETTLE_S / POLL_S) - 1)
    assert len(rig.sent) == before, "nor inside the settle window after it"

    #: The first SETTLED poll after the move. Nothing may come out of it: the
    #: jerk detector was reset on every unsettled sample, so this poll primes
    #: rather than fires.
    rig.poll(3)
    assert len(rig.sent) == before, (
        "and nothing on the first settled poll either -- a stale previous "
        "sample here reads the robot's own completed move as a knock"
    )

    #: Now a real knock on the pose channel: 1 mm on top of the held deflection
    #: in one poll is 0.05 m/s, above the floor, and the tracker's slow
    #: baseline has not absorbed it.
    rig.source.head = (REST[0], REST[1], (0.0, 0.0, 1.0, 0.207), REST[3])
    rig.poll()
    assert len(rig.sent) > before, (
        "and a knock after the move is still a knock -- the gate closed on the "
        "robot's own motion, not on touch itself"
    )
    assert rig.reporter.snapshot()["spikes_pose"] >= 1
    assert rig.reporter.snapshot()["imu"] == "absent", (
        "and it did it with no IMU, which is the only channel a Lite unit has"
    )


# ==========================================================================
# the surrounding properties, each one line
# ==========================================================================


def test_a_send_that_fails_is_counted_and_never_queued(rig) -> None:
    rig.send_ok = False
    rig.knock()
    assert rig.reporter.snapshot()["frames_dropped"] == 2
    assert rig.reporter.snapshot()["frames_sent"] == 0


def test_the_accel_baseline_does_not_follow_a_spike(rig) -> None:
    """A baseline dragged up by a sustained level makes the next knock quietly
    harder to see, which reads as a flaky sensor rather than as a wrong line.

    **THE ASSERTION IS THE HIGH-PASSED MAGNITUDE, NOT A SPIKE COUNT**, and that
    correction is the point. Counting spikes across this sequence cannot tell
    the two implementations apart: the high pass is SYMMETRIC, so a baseline
    that crept up to the held level then reads the DROP back to gravity as a
    spike of its own, and both versions arrive at two. The property is that the
    baseline did not move, so the measurement is how far from it the signal
    still is after four seconds against the channel's own 1.0 s tau.
    """
    rig.source.accel = KNOCK
    rig.poll(200)
    held = rig.reporter._accel.last_hp
    assert held > ACCEL_MS2, (
        f"after 4 s held at {KNOCK}, the high-passed magnitude is {held:.2f}, "
        f"below the {ACCEL_MS2} threshold: the baseline followed the level, so "
        "a knock on top of it could no longer be seen"
    )
    #: And the structural half: a level that stays above threshold spikes ONCE.
    assert rig.reporter.snapshot()["spikes_accel"] == 1


def test_a_body_that_has_never_moved_is_settled(tmp_path) -> None:
    """`_last_fast_t` is None before any fast sample, and None must mean
    SETTLED: requiring a first fast sample would leave the gate shut until the
    robot moved itself once, so a knock on a robot sitting still since boot --
    the likeliest first tap there is -- would be the one case that could never
    be seen."""
    rig = Rig(tmp_path)
    rig.poll(3)
    rig.gesture.note_uptime("reachy", 3600.0, now=rig.t)
    rig.knock()
    assert rig.reporter.snapshot()["spikes"] == 1


def test_the_robots_own_gesture_shakes_the_IMU_and_that_is_not_a_tap(
    tmp_path,
) -> None:
    """The accel channel needs the settle gate as much as the pose one does.

    A commanded gesture shakes the accelerometer exactly as a hand does, and
    this is the case the pose-channel test could not cover because it runs on a
    Lite unit with no IMU at all. The baseline is still FED while unsettled --
    gravity has to keep tracking through the move or the first settled sample
    reads the new posture as a knock -- and only the COUNTING is gated.
    """
    rig = Rig(tmp_path)
    rig.poll(10)
    rig.gesture.note_uptime("reachy", 3600.0, now=rig.t)
    before = len(rig.sent)

    rig.manager.max_speed = MAX_CMD_SPEED + 0.4
    for _ in range(5):
        rig.source.accel = KNOCK
        rig.poll()
        rig.source.accel = GRAVITY
        rig.poll()
    assert len(rig.sent) == before, (
        "the robot's own gesture shook the IMU five times and not one touch "
        "frame went out"
    )
    assert rig.reporter.snapshot()["unsettled_samples"] >= 10

    rig.manager.max_speed = 0.0
    rig.poll(int(SETTLE_S / POLL_S) + 2)
    rig.knock()
    assert len(rig.sent) > before, "and a knock once it has settled still is one"


def test_a_rotation_only_knock_is_seen_by_the_rotation_leg(tmp_path) -> None:
    """`rate_rot_rad_s` is the SECONDARY leg and nothing drove it.

    A knock on the side of the head twists it without moving its centre, so the
    translation leg reads nothing and the whole detection rests on the
    rotation one. With the leg dropped this is a knock the robot cannot feel,
    and no other test would have said so. `require_accel=False`, as above.
    """
    rig = Rig(tmp_path, require_accel=False)
    rig.poll(10)
    rig.gesture.note_uptime("reachy", 3600.0, now=rig.t)
    rig.source.accel = None          # pose channel alone, as on a Lite unit
    rig.poll(5)
    before = len(rig.sent)

    #: 0.05 rad of roll in one poll is 2.5 rad/s, above the 1.5 floor, with the
    #: translation IDENTICAL so the primary leg contributes nothing.
    th = 0.05
    c, sn = math.cos(th), math.sin(th)
    rig.source.head = (
        (1.0, 0.0, 0.0, 0.0),
        (0.0, c, -sn, 0.0),
        (0.0, sn, c, 0.2),
        (0.0, 0.0, 0.0, 1.0),
    )
    rig.poll()
    assert len(rig.sent) > before, "the rotation leg saw it"
    assert rig.reporter.snapshot()["spikes_pose"] >= 1
    assert abs(rig.reporter._jerk.last_rate) < 0.035, (
        "and the translation leg did NOT -- this knock moved no centre, so the "
        "test cannot pass by the primary leg"
    )


def test_the_threshold_is_below_the_measured_knock_range() -> None:
    """Hardware 2026-07-11: real knocks 7-16 m/s^2. A threshold inside that
    range would miss the soft half of real taps."""
    assert ACCEL_MS2 < 7.0


# ==========================================================================
# 4. Task 118, RYAN-DECISIONS 20: a knock counts only when the accelerometer
#    agrees, and the double tap stays a toggle
# ==========================================================================


def _jerk(rig, lift: float) -> None:
    """The head deflected by `lift` metres in one poll with the IMU quiet: the
    shape the pose channel read as a knock 1,095 times on 2026-09-28."""
    rig.source.head = (REST[0], REST[1], (0.0, 0.0, 1.0, 0.2 + lift), REST[3])
    rig.poll()


def test_the_default_is_the_decision() -> None:
    assert REQUIRE_ACCEL is True


def test_the_robots_own_head_motion_every_twenty_seconds_never_mutes_it(rig) -> None:
    """**THE PHANTOMS OF 2026-09-28, REPLAYED.** A pose-jerk pair 0.9 s apart
    every twenty seconds, with the accelerometer at gravity throughout: before
    the fix, each pair was a double tap and the mute toggled 33 times in fifteen
    minutes. Now not one touch frame goes out, the mute never moves, and the
    refusals are counted where `/status` shows them."""
    before = len(rig.sent)
    lift = 0.0
    for _ in range(6):                       # two minutes of phantoms
        lift += 0.002
        _jerk(rig, lift)
        rig.poll(44)                         # 0.9 s, inside the 1.4 s max gap
        lift += 0.002
        _jerk(rig, lift)
        rig.poll(int(20.0 / POLL_S))
    snap = rig.reporter.snapshot()
    assert len(rig.sent) == before, "a pose-only spike reached the wire"
    assert rig.muted() is False
    assert snap["spikes_pose"] == 0 and snap["pose_only_ignored"] >= 12, snap
    assert snap["require_accel"] is True


def test_a_real_knock_still_mutes_and_unmutes(rig) -> None:
    """The feature Ryan kept: the accelerometer agrees on a real knock, and the
    double tap is still the toggle, both ways."""
    rig.knock()
    rig.poll(48)
    rig.knock()
    assert rig.muted() is True
    rig.poll(120)
    rig.knock()
    rig.poll(48)
    rig.knock()
    assert rig.muted() is False
    assert rig.reporter.snapshot()["spikes_accel"] == 4


def test_a_knock_both_channels_see_is_one_press(rig) -> None:
    """A knock that also jerks the head arrives on both channels in the same
    poll; the accelerometer is what agrees, and it is one press, not two."""
    rig.source.accel = KNOCK
    _jerk(rig, 0.003)
    rig.source.accel = GRAVITY
    rig.poll()
    assert [f["touched"] for f in rig.sent] == [True, False]
    assert rig.reporter.snapshot()["pose_only_ignored"] == 0


def test_with_no_imu_no_tap_can_be_felt_and_status_says_why(tmp_path) -> None:
    """A unit with no accelerometer has nothing to agree with. Under the
    decision it feels no tap at all rather than falling back to the channel that
    made the phantoms, and its state says so."""
    rig = Rig(tmp_path)
    rig.poll(10)
    rig.gesture.note_uptime("reachy", 3600.0, now=rig.t)
    rig.source.accel = None
    rig.poll(5)
    _jerk(rig, 0.005)
    rig.poll(48)
    _jerk(rig, 0.010)
    snap = rig.reporter.snapshot()
    assert rig.sent == [] and rig.muted() is False
    assert snap["imu"] == "absent" and snap["pose_only_ignored"] == 2
