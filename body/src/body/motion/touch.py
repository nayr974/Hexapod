"""`touch` out: the raw bump edge of contract 3.6, and NOTHING else.

TASK 111 B.3, from Ryan's decision of 2026-09-25 19:39Z, his words: "I want
the head tap to mute and unmute." `frames.py:282 touch()` has had no caller
since the package existed, so no tap could arrive and the brain's gesture
recogniser -- complete, tested and live since task 39 Part E -- has never once
been fed. This module is that caller.

WHAT THIS MODULE MAY NOT DO, AND THE SPLIT IS THE WHOLE DESIGN

  Contract 3.6: "Edge-triggered, and the body judges NOTHING." So the pairing
  of two knocks into a gesture, the 2 s cooldown, the 10 s warm-up and the
  mute itself are all on the far side of the wire, in
  `brain/body/gesture.py`, which already carries them with Ryan's decision and
  the measured thresholds. What is HERE is sensing: a knock happened, or it
  did not. The old app did both jobs in one thread
  (`RRRobot/robot/src/rrrobot/touch.py`); this is its lower half.

  The line is not arbitrary. A knock is visible only to something holding the
  commanded head pose, the measured head pose and the accelerometer at 50 Hz,
  and all three live on the Pi. A gesture is a rule about time, and rules
  live on the GX10 (6.6: "the touch shadow thresholds are rules implemented
  on the GX10"). Putting the pairing here would have given the robot two
  places to look for why a tap did nothing.

BOTH EDGES GO ON THE WIRE, AND THAT IS A REQUIREMENT OF THE FAR SIDE

  `gesture.GestureRecogniser.touch` says it: "A release carries `held_ms` and
  is fed in as a non-spike, which is what expires a lone first knock -- the
  body sends both edges, so the detector sees the gaps it needs without a
  timer of its own." A knock is an impulse, not a contact, so the release is
  not a separate physical event; it is sent on the poll after the press with
  the elapsed milliseconds, which is what gives the far side its non-spike
  sample. A press-only stream would not false-fire (a stale first knock is
  re-armed rather than paired) but it would leave the far side's expiry
  branch permanently unreached, and an unreachable branch is the fault this
  repo keeps finding.

TWO CHANNELS, AND SINCE TASK 118 THE ACCELEROMETER MUST AGREE

  RYAN, 2026-09-30 (RYAN-DECISIONS 20): a knock counts only when the
  accelerometer agrees, and the double tap stays a toggle. On 2026-09-28 the
  pose channel alone produced 1,095 of 1,111 spikes and 33 phantom double taps
  in fifteen minutes, the robot's own head motion read as a knock (task 111;
  task 115 searched for the motion's source). So by default a press goes on the
  wire only on an ACCELEROMETER spike. A pose-jerk spike without one is counted
  in `pose_only_ignored` and sent nowhere. With no IMU at all, no tap can be
  felt, and `/status` says why rather than a Lite unit going back to phantoms.
  `require_accel=False` restores the OR of the two channels described below,
  for a unit whose owner chooses it; nothing on the robot passes it.

  The channels, as they were built (task 111 B.3):

  * ACCELEROMETER. `|a|` high-passed against an EMA gravity baseline. Present
    on the wireless unit and absent on a Lite one, and a knock is a ~20 ms
    transient that a 50 Hz cache can miss outright -- which is why there is a
    second channel rather than a faster poll.
  * POSE JERK. A knock deflects the head MECHANICALLY for ~100 ms, visible as
    commanded-versus-measured deviation appearing far faster than any gradual
    contact. Needs no IMU, so it is the only channel on a Lite unit, and it is
    what catches the taps the accel cache misses.

  A single knock that trips both lands inside the far side's
  `BUMP_MIN_GAP_S` (0.15 s, "closer = same knock") and is counted once there.
  So OR-ing (with `require_accel=False`) cannot manufacture a double tap, and
  this module needs no ringing guard of its own beyond each channel's
  refractory.

THE VALUES ARE THE MEASURED ONES, WITH THEIR MEASUREMENTS

  Verified 2026-09-25 against the read-only checkout at
  `~/repos/RRRobot/robot/src/rrrobot/config.py:549-566`, each with the
  trailing comment that records how it was arrived at. The comments are
  carried below rather than summarised, because the number without its
  hardware date is a number somebody will later "tune".

WHY A THREAD OF ITS OWN, AND WHAT IT COSTS

  `pose_out.PoseReporter` already runs an instrument thread at about the tick
  rate and offers an `on_poll` hook, and riding it would be one thread rather
  than two. It is NOT taken, for two reasons, and the cost is stated instead
  of hidden: riding `on_poll` would make the touch feature's liveness depend
  on `BODY_POSE`'s, an invisible coupling between two features Ryan can switch
  independently; and the three EMAs here are integrated against `dt`, which
  `on_poll()` does not carry and which this loop clamps against a scheduler
  stall. The cost is one more daemon thread at 50 Hz whose sample is a few
  microseconds of arithmetic over cached reads.

WHAT IS UNTESTED UNTIL THE ROBOT

  Every read of the SDK object: `get_current_head_pose()` and `imu`. Neither
  exists on this box, both are exercised here through injected stand-ins, and
  a unit missing either degrades to the other channel with ONE log line rather
  than raising at 50 Hz. The thresholds' relationship to a real human knock is
  hardware-measured by the old app and inherited, not re-measured here; the
  first real tap is the first exercise of that inheritance, and results 111
  records it as such.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from typing import Any

log = logging.getLogger(__name__)

__all__ = [
    "ACCEL_MS2",
    "ACCEL_TAU_S",
    "BASELINE_TAU_S",
    "MAX_CMD_SPEED",
    "POSE_RATE_M_S",
    "POSE_RATE_RAD_S",
    "REFRACTORY_S",
    "SETTLE_S",
    "REQUIRE_ACCEL",
    "TOUCH_HZ",
    "TOUCH_SENSOR",
    "AccelSpikes",
    "DisturbanceTracker",
    "PoseJerk",
    "TouchReporter",
    "head_pose_error",
    "trace_inner",
]

#: `config.py:550`: "poll rate; daemon publishes feedback at 50 Hz". Polling
#: faster than the publisher only re-reads the same cached sample.
TOUCH_HZ = 50.0

#: `config.py:552`: "rad/s; any channel faster = the robot is moving itself.
#: Sits under the 0.8 rad/s audible-motion floor (motion-report shadow data) so
#: gaze-tracking micro-motion doesn't hold the gate closed".
MAX_CMD_SPEED = 0.6

#: `config.py:553`: "quiet this long after motion before samples count".
SETTLE_S = 0.35

#: `config.py:554`: "EMA tau absorbing steady-state servo error
#: (droop/calibration) from the pose-jerk channel's deviation signal".
BASELINE_TAU_S = 3.0

#: `config.py:555`: "high-passed |accel| spike = one bump -- hardware
#: 2026-07-11: real knocks 7-16 m/s^2". The threshold sits below the measured
#: range, not inside it.
ACCEL_MS2 = 6.0

#: `config.py:556`: "EMA tau removing gravity/posture from the accel".
ACCEL_TAU_S = 1.0

#: `config.py:561`: "d(dev_trans)/dt spike floor -- hardware 2026-07-11: real
#: bumps 0.04-0.08, noise/strokes <= 0.01". A stroke builds the same deflection
#: about ten times slower, which is what the RATE separates.
POSE_RATE_M_S = 0.035

#: `config.py:562`: "d(dev_rot)/dt spike floor -- 0.5 tripped on servo jitter
#: (hardware 2026-07-11); rotation is the SECONDARY leg".
POSE_RATE_RAD_S = 1.5

#: `config.py:563`: "one knock's ringing = one spike".
REFRACTORY_S = 0.08

#: RYAN-DECISIONS 20, 2026-09-30: "a knock counts only when the accelerometer
#: agrees". The default every caller on the robot gets.
REQUIRE_ACCEL = True

#: `frames.TOUCH_SENSORS`' first member, and `gesture.GESTURE_SENSOR`. The far
#: side ignores a touch frame on any other sensor, so the two spellings have to
#: agree; there is one gesture and it is on the head.
TOUCH_SENSOR = "head"


def trace_inner(a: Any, b: Any) -> float:
    """`trace(A^T B)` for the 3x3 rotation blocks of two 4x4 poses.

    Written as the Frobenius inner product -- `sum(A[i][k] * B[i][k])` -- which
    is what `(A^T B)_kk` summed over k reduces to, so no matrix is transposed
    or multiplied in a package that has no numpy (`head.py` writes its own
    rotation composition out for the same reason).

    Indexing is ROW THEN COLUMN, never `m[:3, 3]`: the commanded pose may be a
    stdlib `head.HeadPose`, whose `__getitem__` takes an int and returns a row,
    and the measured pose is the SDK's `ndarray`. `m[i][j]` is the one spelling
    both answer, which is what makes the seam "interchangeable" in the sense
    `head.py` claims for it.
    """
    return float(sum(a[i][k] * b[i][k] for i in range(3) for k in range(3)))


def head_pose_error(cmd: Any, meas: Any) -> tuple[tuple[float, float, float], float]:
    """`(translation error vector in m, rotation error angle in rad)`.

    The rotation error is the geodesic angle of `R_cmd^-1 R_meas`, from the
    trace identity `trace(R) = 1 + 2 cos(theta)`; `cos` is clamped into
    `[-1, 1]` because a pose that has been through floating point can put it a
    few ulps outside and `acos` would raise on a perfectly good sample.

    The TRANSLATION comes back as a vector and not a norm on purpose: the
    baseline the tracker subtracts is a steady-state offset with a DIRECTION
    (servo droop pulls one way), and subtracting norms would leave the droop in
    the signal while cancelling part of the knock.
    """
    dx = float(meas[0][3]) - float(cmd[0][3])
    dy = float(meas[1][3]) - float(cmd[1][3])
    dz = float(meas[2][3]) - float(cmd[2][3])
    cos = (trace_inner(cmd, meas) - 1.0) / 2.0
    return (dx, dy, dz), math.acos(min(1.0, max(-1.0, cos)))


class DisturbanceTracker:
    """Split the pose error into a slow baseline and the fast deviation.

    Servos hold a steady-state error -- a few mm and a degree or two of droop
    that varies with pose -- so the raw error cannot be thresholded. This keeps
    an EMA of the translation-error VECTOR and of the rotation angle, and
    reports the distance from it. A knock's ~100 ms deflection is far faster
    than `tau_s`, so it passes through essentially untouched.

    `RRRobot/robot/src/rrrobot/touch.py:56-88`, arithmetic for arithmetic, with
    the 3-vector as a tuple instead of an `ndarray`.
    """

    __slots__ = ("tau_s", "_base", "_rot_base", "_primed")

    def __init__(self, *, tau_s: float = BASELINE_TAU_S) -> None:
        self.tau_s = float(tau_s)
        self._base: tuple[float, float, float] = (0.0, 0.0, 0.0)
        self._rot_base = 0.0
        self._primed = False

    def update(
        self, trans: tuple[float, float, float], rot: float, dt: float
    ) -> tuple[float, float]:
        """One sample; returns `(translation deviation m, rotation deviation rad)`.

        The FIRST sample primes the baseline and reports zero deviation, which
        is why `reset()` is what must be called across an unsettled gap: a
        baseline carried through the robot's own move would read that move's
        tracking error as a deviation on the first settled sample.
        """
        if not self._primed:
            self._base = trans
            self._rot_base = rot
            self._primed = True
            return 0.0, 0.0
        bx, by, bz = self._base
        dev_trans = math.sqrt(
            (trans[0] - bx) ** 2 + (trans[1] - by) ** 2 + (trans[2] - bz) ** 2
        )
        dev_rot = abs(rot - self._rot_base)
        alpha = min(1.0, dt / max(1e-6, self.tau_s))
        self._base = (
            bx + alpha * (trans[0] - bx),
            by + alpha * (trans[1] - by),
            bz + alpha * (trans[2] - bz),
        )
        self._rot_base += alpha * (rot - self._rot_base)
        return dev_trans, dev_rot

    def reset(self) -> None:
        self._primed = False


class AccelSpikes:
    """One physical knock -> one spike, from the accelerometer.

    High-passes `|a|` against an EMA gravity/posture baseline; a RISING edge
    above `thresh_ms2` is a spike, and a refractory window then swallows the
    same knock's ringing. `touch.py:91-137`.

    The baseline adapts only BELOW the threshold, so a spike cannot drag the
    thing it is measured against upwards -- which would make a second knock in
    a pair quietly harder to see than the first.
    """

    __slots__ = ("thresh_ms2", "tau_s", "refractory_s", "_base", "_above",
                 "_last_spike_t", "last_hp")

    def __init__(self, *, thresh_ms2: float = ACCEL_MS2, tau_s: float = ACCEL_TAU_S,
                 refractory_s: float = REFRACTORY_S) -> None:
        self.thresh_ms2 = float(thresh_ms2)
        self.tau_s = float(tau_s)
        self.refractory_s = float(refractory_s)
        self._base: tuple[float, float, float] | None = None
        self._above = False
        self._last_spike_t: float | None = None
        #: The latest high-passed magnitude, for the diagnostic line. A
        #: calibration that cannot see how far under the threshold it sat is a
        #: calibration by guesswork.
        self.last_hp = 0.0

    def update(self, accel: tuple[float, float, float], now: float, dt: float) -> bool:
        if self._base is None:
            self._base = accel
            return False
        bx, by, bz = self._base
        hp = math.sqrt(
            (accel[0] - bx) ** 2 + (accel[1] - by) ** 2 + (accel[2] - bz) ** 2
        )
        self.last_hp = hp
        if hp < self.thresh_ms2:
            alpha = min(1.0, dt / max(1e-6, self.tau_s))
            self._base = (
                bx + alpha * (accel[0] - bx),
                by + alpha * (accel[1] - by),
                bz + alpha * (accel[2] - bz),
            )
        rising = hp >= self.thresh_ms2 and not self._above
        self._above = hp >= self.thresh_ms2
        if not rising:
            return False
        if (self._last_spike_t is not None
                and (now - self._last_spike_t) < self.refractory_s):
            return False
        self._last_spike_t = now
        return True

    def reset(self) -> None:
        self._base = None
        self._above = False


class PoseJerk:
    """One knock -> one spike, from the pose-error deviation instead of the IMU.

    A bump makes millimetres of deflection appear within a sample or two; a pet
    stroke builds the same deflection about ten times slower, so thresholding
    the RATE of change of the deviation separates them. Rising edge plus
    refractory, exactly as `AccelSpikes`. `touch.py:140-178`.
    """

    __slots__ = ("rate_trans_m_s", "rate_rot_rad_s", "refractory_s", "_prev_trans",
                 "_prev_rot", "_above", "_last_spike_t", "last_rate", "last_rate_rot")

    def __init__(self, *, rate_trans_m_s: float = POSE_RATE_M_S,
                 rate_rot_rad_s: float = POSE_RATE_RAD_S,
                 refractory_s: float = REFRACTORY_S) -> None:
        self.rate_trans_m_s = float(rate_trans_m_s)
        self.rate_rot_rad_s = float(rate_rot_rad_s)
        self.refractory_s = float(refractory_s)
        self._prev_trans: float | None = None
        self._prev_rot = 0.0
        self._above = False
        self._last_spike_t: float | None = None
        self.last_rate = 0.0
        self.last_rate_rot = 0.0

    def update(self, dev_trans: float, dev_rot: float, now: float, dt: float) -> bool:
        if self._prev_trans is None:
            self._prev_trans, self._prev_rot = dev_trans, dev_rot
            return False
        rate_t = (dev_trans - self._prev_trans) / max(1e-6, dt)
        rate_r = (dev_rot - self._prev_rot) / max(1e-6, dt)
        self._prev_trans, self._prev_rot = dev_trans, dev_rot
        self.last_rate = rate_t
        self.last_rate_rot = rate_r
        hit = rate_t > self.rate_trans_m_s or rate_r > self.rate_rot_rad_s
        rising = hit and not self._above
        self._above = hit
        if not rising:
            return False
        if (self._last_spike_t is not None
                and (now - self._last_spike_t) < self.refractory_s):
            return False
        self._last_spike_t = now
        return True

    def reset(self) -> None:
        """Forget the previous sample.

        Called across an unsettled gap: a stale `prev` from before the robot's
        own move would read that move as a jerk on the first settled sample,
        which is a self-inflicted tap on every gesture the robot performs.
        """
        self._prev_trans = None
        self._above = False


class TouchReporter(threading.Thread):
    """Contract 3.6's producer. `send(frame) -> bool`, and False is fine.

    A touch edge that could not be sent is genuinely lost -- unlike `pose`,
    there is no next sample carrying the same information -- so it is counted
    in `frames_dropped` rather than allowed to make the stream look complete.
    It is NOT queued: a tap that arrives at the brain a reconnect later is a
    mute toggling by itself minutes after the knock, which is worse than a tap
    that did nothing.

    NOTHING HERE PAIRS, DEBOUNCES, OR SUPPRESSES AT START-UP. See the module
    docstring; the far side owns all three, and `source` on every frame says
    which channel saw it so a reader of the ledger can tell an accel tap from
    a pose-jerk one without either side guessing.
    """

    def __init__(
        self,
        manager: Any,
        send: Any,
        build: Any,
        *,
        source: Any = None,
        now_iso: Any = None,
        touch_hz: float = TOUCH_HZ,
        max_cmd_speed: float = MAX_CMD_SPEED,
        settle_s: float = SETTLE_S,
        monotonic: Any = None,
        require_accel: bool = REQUIRE_ACCEL,
    ) -> None:
        super().__init__(name="body-touch-out", daemon=True)
        self.manager = manager
        self._send = send
        #: `frames.touch`, injected so this module builds no wire frame of its
        #: own -- one builder, one schema, one test, as `pose_out` does.
        self._build = build
        #: The object with `get_current_head_pose()` and `imu`. On the robot it
        #: is the SDK's `ReachyMini`, which is the SAME object as the motion
        #: sink; here it is a stand-in. None means neither channel can read,
        #: which is reported once and then costs nothing per poll.
        self._source = source
        self._now_iso = now_iso
        #: Injected so a test drives the clock rather than sleeping on it.
        self._monotonic = time.monotonic if monotonic is None else monotonic
        self.poll_s = 1.0 / max(1.0, float(touch_hz))
        self.max_cmd_speed = float(max_cmd_speed)
        self.settle_s = float(settle_s)
        self.require_accel = bool(require_accel)

        self._stopping = threading.Event()
        self._tracker = DisturbanceTracker()
        self._accel = AccelSpikes()
        self._jerk = PoseJerk()
        self._last_fast_t: float | None = None
        #: Set when a press has gone out and its release has not. The release
        #: is what the far side reads as a non-spike, so this is the one piece
        #: of state that must survive a poll.
        self._pressed_at: float | None = None

        #: Counters, all of them reported on `/status` through `snapshot`. A
        #: touch feature that is silent is indistinguishable from a touch
        #: feature that is broken unless the numbers are visible, and this one
        #: is SUPPOSED to be silent almost always.
        self.spikes = 0
        self.spikes_accel = 0
        self.spikes_pose = 0
        #: Pose-jerk spikes with no accelerometer spike beside them, which the
        #: robot's own head motion produces and a knock does not (decision 20).
        #: Counted, never sent: this is the number that shows the phantoms are
        #: still happening and being refused.
        self.pose_only_ignored = 0
        self.frames_sent = 0
        self.frames_dropped = 0
        self.samples = 0
        self.unsettled_samples = 0
        self.read_errors = 0
        self._imu_state = ""
        self._pose_state = ""

    # -- the loop ------------------------------------------------------------

    def run(self) -> None:
        prev = self._monotonic()
        while not self._stopping.wait(self.poll_s):
            now = self._monotonic()
            #: Clamped so a scheduler stall does not smear the three EMAs or
            #: manufacture a rate spike out of a long `dt`.
            dt = min(now - prev, 4.0 * self.poll_s)
            prev = now
            try:
                self.sample(now, dt)
            except Exception:  # noqa: BLE001 - an instrument is not an app exit
                self.read_errors += 1
                log.debug("touch: sample failed", exc_info=True)

    def stop(self) -> None:
        self._stopping.set()

    # -- one sample ----------------------------------------------------------

    def sample(self, now: float, dt: float) -> bool:
        """One poll. Returns whether a spike was reported. Public for tests.

        The order is: read the commanded snapshot, decide whether the body is
        quiet, then the pose channel, then the accel channel, then the frames.
        The two channels are both evaluated even when the first has fired, so
        their baselines stay converged and `last_hp` / `last_rate` remain
        readable for a calibration line.
        """
        self.samples += 1
        cmd_head, max_speed = self.manager.get_touch_snapshot()
        if max_speed > self.max_cmd_speed:
            self._last_fast_t = now
        #: NONE MEANS SETTLED, and the direction matters. `None` is "no
        #: channel has been fast since this thread started", which is a quiet
        #: body, not an unknown one; requiring a first fast sample would have
        #: left the gate shut until the robot moved itself once, so a knock on
        #: a robot sitting still since boot -- the likeliest first tap there
        #: is -- would have been the one case that could not be seen. The old
        #: app spelled the same thing by seeding `_last_fast_t = 0.0` against a
        #: monotonic clock (`touch.py:252`), which is settled from the first
        #: poll. Start-up's own settling is the FAR side's warm-up, not this
        #: gate's business.
        settled = (
            self._last_fast_t is None
            or (now - self._last_fast_t) >= self.settle_s
        )
        if not settled:
            self.unsettled_samples += 1

        pose_spike = self._sample_pose(cmd_head, settled, now, dt)
        accel_spike = self._sample_accel(settled, now, dt)
        if pose_spike and not accel_spike and self.require_accel:
            # The accelerometer did not agree: not a knock (decision 20).
            self.pose_only_ignored += 1
            pose_spike = False
        if pose_spike or accel_spike:
            self.spikes += 1
            self._press(now, "accel" if accel_spike else "pose")
            return True
        self._release_if_due(now)
        return False

    def _sample_pose(self, cmd_head: Any, settled: bool, now: float, dt: float) -> bool:
        if cmd_head is None:
            return False            # nothing commanded yet; no reference
        meas = self._measured(cmd_head)
        if meas is None:
            return False
        trans, rot = head_pose_error(cmd_head, meas)
        if not settled:
            #: The servos are lagging a commanded gesture, so the error is the
            #: robot's own and not a hand. Drop the sample AND forget the
            #: previous one, or the first settled sample reads the whole move
            #: as one jerk. The tracker's baseline is left alone: it
            #: re-converges on its own tau.
            self._jerk.reset()
            return False
        dev_trans, dev_rot = self._tracker.update(trans, rot, dt)
        return self._jerk.update(dev_trans, dev_rot, now, dt)

    def _sample_accel(self, settled: bool, now: float, dt: float) -> bool:
        accel = self._accel_read()
        if accel is None:
            return False
        #: Fed even while unsettled so the gravity baseline keeps tracking, but
        #: only COUNTED when settled -- the robot's own gestures shake the IMU
        #: as surely as a hand does.
        return self._accel.update(accel, now, dt) and settled

    # -- the two reads, each degrading once and loudly -----------------------

    def _measured(self, _cmd: Any) -> Any:
        if self._source is None:
            return None
        try:
            meas = self._source.get_current_head_pose()
        except Exception as exc:  # noqa: BLE001 - the WS client asserts pre-first-frame
            self.read_errors += 1
            self._say("_pose_state", "unreadable",
                      "touch: the head pose is not readable yet (%s); the "
                      "pose-jerk channel is idle until it is", exc)
            return None
        self._say("_pose_state", "ok", "touch: the head pose reads; the "
                  "pose-jerk channel is active")
        return meas

    def _accel_read(self) -> tuple[float, float, float] | None:
        if self._source is None:
            return None
        try:
            imu = self._source.imu
        except Exception:  # noqa: BLE001 - a Lite unit has no attribute at all
            imu = None
        if imu is None:
            self._say("_imu_state", "absent",
                      "touch: no IMU (a Lite unit, or no data yet); "
                      + ("a knock needs the accelerometer to agree, so no tap can "
                         "be felt until it reads" if self.require_accel
                         else "bump detection is on the pose-jerk channel alone"))
            return None
        try:
            a = imu["accelerometer"]
            out = (float(a[0]), float(a[1]), float(a[2]))
        except Exception:  # noqa: BLE001 - a shape we were not promised
            self.read_errors += 1
            self._say("_imu_state", "misshaped",
                      "touch: the IMU answered a shape with no readable "
                      "3-axis accelerometer; that channel is off")
            return None
        self._say("_imu_state", "ok", "touch: the IMU feed is present; the "
                  "accel bump channel is active")
        return out

    def _say(self, slot: str, state: str, msg: str, *args: Any) -> None:
        """Log a channel's state ONCE per change, never per poll.

        At 50 Hz a per-sample log is 4.3 million lines a day into the Pi's
        volatile journal, which would push out everything else in it. Keyed on
        the state so a channel that comes back says so -- a one-shot
        `_logged` flag would report the loss and never the recovery, which is
        how a degraded robot looks healthy in a journal.
        """
        if getattr(self, slot) == state:
            return
        setattr(self, slot, state)
        (log.info if state == "ok" else log.warning)(msg, *args)

    # -- the wire ------------------------------------------------------------

    def _press(self, now: float, channel: str) -> None:
        if channel == "accel":
            self.spikes_accel += 1
        else:
            self.spikes_pose += 1
        log.info(
            "touch: bump spike (%s, hp=%.2f m/s2, pose rate=%.3f m/s / %.2f rad/s)",
            channel, self._accel.last_hp, self._jerk.last_rate, self._jerk.last_rate_rot,
        )
        #: A press while one is already outstanding replaces it rather than
        #: nesting: two spikes inside one poll period are one knock's ringing
        #: to any reader, and a nested press would owe two releases.
        self._pressed_at = now
        self._emit(touched=True, held_ms=None)

    def _release_if_due(self, now: float) -> None:
        if self._pressed_at is None:
            return
        held = max(0, int(round((now - self._pressed_at) * 1000.0)))
        self._pressed_at = None
        self._emit(touched=False, held_ms=held)

    def _emit(self, *, touched: bool, held_ms: int | None) -> None:
        try:
            frame = self._build(
                TOUCH_SENSOR, touched, held_ms,
                **({} if self._now_iso is None else {"ts": self._now_iso()}),
            )
        except Exception:  # noqa: BLE001 - a builder that refuses is a bug here
            self.read_errors += 1
            log.exception("touch: the frame could not be built")
            return
        try:
            ok = bool(self._send(frame))
        except Exception:  # noqa: BLE001 - the link is allowed to be down
            ok = False
        if ok:
            self.frames_sent += 1
        else:
            self.frames_dropped += 1

    # -- what /status shows --------------------------------------------------

    def snapshot(self) -> dict[str, Any]:
        """For `/status`, so a silent touch feature can be told from a broken one.

        `imu` and `pose` are the two channels' states as `_say` last set them:
        `""` means that channel has not been reached yet, which is a different
        fact from `absent`.
        """
        return {
            "poll_s": round(self.poll_s, 4),
            "max_cmd_speed": self.max_cmd_speed,
            "settle_s": self.settle_s,
            "samples": self.samples,
            "unsettled_samples": self.unsettled_samples,
            "spikes": self.spikes,
            "spikes_accel": self.spikes_accel,
            "spikes_pose": self.spikes_pose,
            "require_accel": self.require_accel,
            "pose_only_ignored": self.pose_only_ignored,
            "frames_sent": self.frames_sent,
            "frames_dropped": self.frames_dropped,
            "read_errors": self.read_errors,
            "imu": self._imu_state,
            "pose": self._pose_state,
            "press_outstanding": self._pressed_at is not None,
        }
