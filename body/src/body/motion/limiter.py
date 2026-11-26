"""The last bound before the SDK: every pose the body sends (brief 629c).

WHERE IT SITS. `MovementManager._tick` steps the integrator (every voice:
attention, body-follow, the gestures, the mood's arrival, the doze and the
wake -- `RestingVoice` -- are all voices), then hands the nine channel
positions to `SendLimiter.apply`, and `_assemble_pose` builds the
`set_target` pose from what `apply` returns and from nothing else. So there
is no path from a voice to `ReachyMini.set_target` that does not pass here.
The one other SDK motion call, the start assert's `goto_target` to the neutral
pose (`sdk.assert_start_pose`), is a fixed pose inside every bound below, ramped
by the SDK's own minimum-jerk interpolation over `sdk.START_POSE_GOTO_S`; the
limiter starts from that pose (`SendLimiter.reset`), so the first send ramps
away from where the goto ended. `tests/rules/test_629c_the_send_limiter.py`
holds both.

WHAT IT BOUNDS, AND WHERE EACH NUMBER COMES FROM.

  1. POSITION, per axis: each channel's own soft limits
     (`channels.build_default_channels`, `channels.py:116`, `:133`, `:144`,
     `:158`, `:174`, `:196`, `:201`), and head tx / ty inside
     `workspace.TXY_BOUND_M` (10 mm), the domain the workspace table was
     measured over.
  2. HEAD YAW RELATIVE TO THE BODY: within `workspace.MAX_RELATIVE_YAW_RAD`,
     65 deg, the IK's own `max_relative_yaw`
     (`reachy_mini/kinematics/analytical_kinematics.py:88` on the Pi).
  3. REACHABILITY: head height held at or under `workspace.max_tz` for the
     pose's roll, sent pitch and relative yaw, so no pose the daemon's IK
     would refuse is sent (`workspace.py` has the table and its source).
  4. SPEED, per channel: the channel's `rate_limit` (same lines as 1), and on
     the channels the head-speed budget caps -- head yaw and both antennas,
     61.25 deg/s (`budget.py:278`, `:295`) -- that cap, unless a finite
     gesture holds the budget's lease on that channel this tick (the budget's
     own rule, `budget.py`; the manager reads the lease off the budget's
     counters).
  5. ACCELERATION, per channel: the channel's `rate_limit / DT_MAX`
     (`integrator.py:51`, DT_MAX = 2 ticks): no channel goes from still to
     its full speed in less than the integrator's own stability window, so
     no command is a step. Measured against every emotion spec, the looks,
     the nod and +-1.5 rad gaze steps through the real integrator, the
     motion the voices make peaks at 94 rad/s^2 on pitch and 50 on yaw
     (bound 188), 196 on the antennas (bound 176: surprised's antenna kick,
     the one gesture this softens, by a tick).

  When the integrator's output keeps all five -- which it does in ordinary
  motion -- `apply` returns it unchanged, to the float.

WHAT IS SENT IS WHAT IS REPORTED. `MovementManager.get_commanded_pose` and
`get_commanded_head_yaw` (the `pose` frame perception composes with, and
body-follow's input) read the LIMITED pose, so a bound that binds never
puts a gap between what the brain is told and where the head was sent.

LOGGED ONCE PER EPISODE. Each kind of bound that binds opens an episode with
one line (WARNING for position, relative yaw and workspace, where part of a
command is refused; INFO for speed and acceleration, where it is ramped); the
episode closes, with one INFO line, after
`QUIET_S` with that kind not binding. Counts are on `/status`
(`motion_seam.send_limiter`).

THE RELATIVE-YAW LINE ON THE HEAD IS RANKED (brief 642, the planning session's
ruling of 11-26). The head held at 65 deg from the body while the body turns
after it, or while body-follow is inside its hold (`bodyfollow.HOLD_S`) and
about to act, is the bound doing its job: the episode opens at INFO. Only a
head that stays on the bound past that hold with no body turn following is a
fault, and that is one WARNING in the episode, when it becomes true. A body
held back by the head (the bound on `body.yaw`) is still a WARNING at once.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Iterable, Sequence
from typing import Any

from . import workspace
from .bodyfollow import HOLD_S as BODY_FOLLOW_HOLD_S
from .budget import HeadSpeedBudget
from .channels import (
    CH_ANT_LEFT,
    CH_ANT_RIGHT,
    CH_BODY_YAW,
    CH_HEAD_PITCH,
    CH_HEAD_ROLL,
    CH_HEAD_TX,
    CH_HEAD_TY,
    CH_HEAD_TZ,
    CH_HEAD_YAW,
    CHANNEL_NAMES,
)
from .integrator import DT_MAX

log = logging.getLogger(__name__)

#: The kinds of bound, in the order `apply` applies them.
KINDS: tuple[str, ...] = ("position", "relative_yaw", "workspace", "speed", "accel")
#: The kinds that ramp a command rather than refuse part of it: logged at
#: INFO (the start pose's first ticks are one). The other three -- a position,
#: a relative yaw or a height the body will not send -- are WARNINGs.
_RAMPS = frozenset({"speed", "accel"})
#: An episode of one kind ends after this long with that kind not binding.
QUIET_S = 0.5
#: Below this a difference between asked and sent is float noise, not a bound.
_EPS = 1e-9
#: The order the channels are tracked in: the head's yaw first, held within
#: 65 deg of the body's LAST sent yaw; then the body's, held within 65 deg of
#: the head's yaw just decided (so the body can never leave the head behind
#: faster than the head may turn); head tz last (its bound is a function of
#: the sent roll, pitch and relative yaw).
_ORDER = (CH_HEAD_YAW, CH_BODY_YAW, CH_HEAD_ROLL, CH_HEAD_PITCH,
          CH_HEAD_TX, CH_HEAD_TY, CH_ANT_LEFT, CH_ANT_RIGHT, CH_HEAD_TZ)


class _Episode:
    __slots__ = ("active", "since", "last_bound", "episodes", "ticks",
                 "worst", "channel", "last_turn", "warned", "warnings")

    def __init__(self) -> None:
        self.active = False
        self.since = 0.0
        self.last_bound = 0.0
        self.episodes = 0
        self.ticks = 0
        self.worst = 0.0
        self.channel: str | None = None
        #: Brief 642, the relative-yaw episode on the head only: when the body
        #: was last sent turning toward the head, whether this episode has
        #: warned, and how many episodes ever did.
        self.last_turn = 0.0
        self.warned = False
        self.warnings = 0


class SendLimiter:
    """The five bounds, stateful (speed and acceleration need the last send)."""

    def __init__(self, channels: Sequence[Any], *, pitch_offset_rad: float,
                 caps: dict[int, float] | None = None) -> None:
        self.n = len(channels)
        self.pitch_offset_rad = float(pitch_offset_rad)
        self.lo = [float(ch.soft_lo) for ch in channels]
        self.hi = [float(ch.soft_hi) for ch in channels]
        for i in (CH_HEAD_TX, CH_HEAD_TY):
            self.lo[i] = max(self.lo[i], -workspace.TXY_BOUND_M)
            self.hi[i] = min(self.hi[i], workspace.TXY_BOUND_M)
        self.rate = [float(ch.rate_limit) for ch in channels]
        self.amax = [r / DT_MAX for r in self.rate]
        self.caps = dict(HeadSpeedBudget().caps if caps is None else caps)
        self.out: list[float] = [0.0] * self.n
        self.vel: list[float] = [0.0] * self.n
        self._episodes = {k: _Episode() for k in KINDS}
        self._t = 0.0
        #: Ticks on which the reachability guard held pitch, roll or yaw back
        #: (it may then decelerate faster than `amax`: reachability wins).
        self.guard_ticks = 0
        self.last_guarded = False

    # -- state -------------------------------------------------------------

    def reset(self, pose: Sequence[float]) -> None:
        """Start from `pose`, still (the start pose the goto ended at)."""
        self.out = [float(x) for x in pose]
        self.vel = [0.0] * self.n

    def vmax(self, i: int, leased: Iterable[int] = ()) -> float:
        cap = self.caps.get(i)
        if cap is None or i in leased:
            return self.rate[i]
        return min(self.rate[i], cap)

    def sent_pitch(self, pose: Sequence[float]) -> float:
        return pose[CH_HEAD_PITCH] + self.pitch_offset_rad

    def reachable(self, pose: Sequence[float]) -> bool:
        return workspace.reachable(
            pose[CH_HEAD_TZ], pose[CH_HEAD_ROLL], self.sent_pitch(pose),
            pose[CH_HEAD_YAW] - pose[CH_BODY_YAW])

    # -- the one call --------------------------------------------------------

    def apply(self, desired: Sequence[float], dt: float, t: float,
              leased: Iterable[int] = ()) -> list[float]:
        """The pose to send for `desired` (the channel positions), `dt` after
        the last send, at time `t` (episode clock only)."""
        self._t = t
        leased = frozenset(leased)
        bound: dict[str, tuple[int, float]] = {}

        def note(kind: str, ch: int, by: float) -> None:
            if abs(by) > (bound.get(kind, (ch, 0.0))[1]):
                bound[kind] = (ch, abs(by))

        if dt <= 0.0:
            return list(self.out)
        # The integrator's own clamp (`integrator.py:105`): a stalled tick is
        # not licence for a bigger step.
        dt = min(dt, DT_MAX)
        prev = list(self.out)
        want = [float(x) for x in desired]
        #: Brief 642: which way the head is held by the relative bound this
        #: tick (+1 / -1), or 0 when it is not.
        head_held = 0.0
        # 1. position
        for i in range(self.n):
            clamped = min(self.hi[i], max(self.lo[i], want[i]))
            if abs(clamped - want[i]) > _EPS:
                note("position", i, want[i] - clamped)
            want[i] = clamped
        new = list(prev)
        vel = list(self.vel)
        for i in _ORDER:
            target = want[i]
            if i in (CH_HEAD_YAW, CH_BODY_YAW):
                # 2. head relative to the body: the head against the body's
                # last sent yaw, then the body against the head's new one
                other = prev[CH_BODY_YAW] if i == CH_HEAD_YAW else new[CH_HEAD_YAW]
                lo = other - workspace.MAX_RELATIVE_YAW_RAD
                hi = other + workspace.MAX_RELATIVE_YAW_RAD
                rel = min(hi, max(lo, target))
                if abs(rel - target) > _EPS:
                    note("relative_yaw", i, target - rel)
                    if i == CH_HEAD_YAW:
                        head_held = math.copysign(1.0, target - rel)
                target = rel
            elif i == CH_HEAD_TZ:
                # 3. reachability, against the roll, pitch and yaw being sent
                top = workspace.max_tz(new[CH_HEAD_ROLL], self.sent_pitch(new),
                                       new[CH_HEAD_YAW] - new[CH_BODY_YAW])
                if target > top + _EPS:
                    note("workspace", i, target - top)
                    target = top
            new[i], vel[i] = self._track(i, prev[i], self.vel[i], target, dt,
                                         leased, note)
        # The hard bounds again, after tracking: a channel decelerating at
        # `amax` can overrun a bound it was moving toward, and a bound is not
        # overrun. Such a tick may decelerate harder than `amax`; it is
        # counted (`guard_ticks`) with the reachability guard below.
        self.last_guarded = False
        for i in range(self.n):
            c = min(self.hi[i], max(self.lo[i], new[i]))
            if c != new[i]:
                new[i] = c
                vel[i] = (c - prev[i]) / dt
                self.last_guarded = True
        for i, other in ((CH_HEAD_YAW, prev[CH_BODY_YAW]), (CH_BODY_YAW, None)):
            ref = new[CH_HEAD_YAW] if other is None else other
            lo = ref - workspace.MAX_RELATIVE_YAW_RAD
            hi = ref + workspace.MAX_RELATIVE_YAW_RAD
            c = min(hi, max(lo, new[i]))
            if c != new[i]:
                new[i] = c
                vel[i] = (c - prev[i]) / dt
                self.last_guarded = True
        # The guard: a pose the table refuses is never sent. Height lags its
        # bound only when pitch, roll or yaw moved faster than height may
        # fall; then those are held back along their own path to the last
        # sent pose (reachable by induction) until the pose solves.
        if not self.reachable(new):
            self.last_guarded = True
            note("workspace", CH_HEAD_TZ, new[CH_HEAD_TZ] - prev[CH_HEAD_TZ])
            new[CH_HEAD_TZ] = min(new[CH_HEAD_TZ], prev[CH_HEAD_TZ])
            lo_a, hi_a = 0.0, 1.0
            moved = (CH_HEAD_ROLL, CH_HEAD_PITCH, CH_HEAD_YAW, CH_BODY_YAW)
            trial = list(new)
            for _ in range(20):
                mid = 0.5 * (lo_a + hi_a)
                for i in moved:
                    trial[i] = prev[i] + mid * (new[i] - prev[i])
                if self.reachable(trial):
                    lo_a = mid
                else:
                    hi_a = mid
            for i in moved:
                new[i] = prev[i] + lo_a * (new[i] - prev[i])
                vel[i] = (new[i] - prev[i]) / dt
            vel[CH_HEAD_TZ] = (new[CH_HEAD_TZ] - prev[CH_HEAD_TZ]) / dt
        if self.last_guarded:
            self.guard_ticks += 1
        self.out = new
        self.vel = vel
        # Brief 642: the body is turning toward the held head when its sent
        # velocity has the sign of the head's excess.
        turning = head_held != 0.0 and vel[CH_BODY_YAW] * head_held > _EPS
        self._account(bound, body_turning=turning)
        return list(new)

    def _track(self, i: int, p: float, v0: float, target: float, dt: float,
               leased: frozenset, note) -> tuple[float, float]:
        """Move toward `target` under channel `i`'s speed and acceleration
        bounds, braking so it can stop at the target."""
        err = target - p
        if abs(err) <= _EPS and abs(v0) <= _EPS:
            return target, 0.0
        vmax = self.vmax(i, leased)
        amax = self.amax[i]
        v_want = err / dt
        v_brake = math.sqrt(2.0 * amax * abs(err))
        v = max(-v_brake, min(v_brake, v_want))
        if abs(v) > vmax:
            v = math.copysign(vmax, v)
        if abs(v - v_want) > 1e-6 and abs(v_want) > vmax:
            note("speed", i, v_want - v)
        lo, hi = v0 - amax * dt, v0 + amax * dt
        if v < lo or v > hi:
            note("accel", i, (v - v0) / dt)
            v = min(hi, max(lo, v))
        new = p + v * dt
        if abs(new - target) <= 1e-12:
            new = target
        return new, v

    # -- episodes --------------------------------------------------------------

    def _account(self, bound: dict[str, tuple[int, float]], *,
                 body_turning: bool = False) -> None:
        t = self._t
        for kind, ep in self._episodes.items():
            hit = bound.get(kind)
            if hit is not None:
                ch, by = hit
                ep.ticks += 1
                ep.last_bound = t
                ranked = kind == "relative_yaw" and ch == CH_HEAD_YAW
                if not ep.active:
                    ep.active = True
                    ep.since = t
                    ep.episodes += 1
                    ep.worst = by
                    ep.channel = CHANNEL_NAMES[ch]
                    ep.warned = False
                    ep.last_turn = t
                    if ranked:
                        log.info(
                            "send limiter: the relative_yaw bound holds head.yaw "
                            "(asked %.4f beyond what was sent) while %s; logged "
                            "once per episode, a WARNING only if the head stays "
                            "on it %.1f s with no body turn following", by,
                            "the body turns toward it" if body_turning
                            else "body-follow has its hold to turn the body",
                            BODY_FOLLOW_HOLD_S)
                    else:
                        log.log(
                            logging.INFO if kind in _RAMPS else logging.WARNING,
                            "send limiter: the %s bound holds %s (asked %.4f beyond "
                            "what was sent); logged once per episode",
                            kind, CHANNEL_NAMES[ch], by)
                else:
                    ep.worst = max(ep.worst, by)
                if ranked:
                    if body_turning:
                        ep.last_turn = t
                    elif not ep.warned and t - ep.last_turn >= BODY_FOLLOW_HOLD_S:
                        ep.warned = True
                        ep.warnings += 1
                        log.warning(
                            "send limiter: the relative_yaw bound has held head.yaw "
                            "%.1f s with no body turn following (worst %.4f); "
                            "logged once per episode", t - ep.last_turn, ep.worst)
            elif ep.active and t - ep.last_bound >= QUIET_S:
                ep.active = False
                log.info("send limiter: the %s bound released after %.2f s "
                         "(worst %.4f on %s)", kind, ep.last_bound - ep.since,
                         ep.worst, ep.channel)

    def detail(self) -> dict[str, Any]:
        """`/status` `motion_seam.send_limiter`: counts and magnitudes only."""
        return {
            kind: {"episodes": ep.episodes, "ticks": ep.ticks,
                   "active": ep.active, "channel": ep.channel,
                   "worst": round(ep.worst, 4), "warnings": ep.warnings}
            for kind, ep in self._episodes.items()
        } | {"guard_ticks": self.guard_ticks}


# ---------------------------------------------------------------------------
# A refused pose made visible: the commanded head against the measured one
# ---------------------------------------------------------------------------

#: The rotation between the last SENT head pose and the MEASURED one
#: (`ReachyMini.get_current_head_pose()`, the daemon's forward kinematics of
#: the joints) that counts as "the head is not where it was sent", rad. 14
#: deg: the head-speed budget's 61.25 deg/s against a servo lag of a tenth
#: of a second is 6 deg, so a following head stays well inside it.
FOLLOW_GAP_RAD = 0.25
#: How long the gap must hold to be an episode: longer than any leased
#: gesture (the confused shake is 1.11 s at most 3 rad/s, its lag far
#: shorter), shorter than a person waiting for a head to move.
FOLLOW_HOLD_S = 1.0
#: The gap under which an episode ends.
FOLLOW_CLEAR_RAD = 0.10
#: The manager reads the measured pose every this many ticks (~9 Hz).
FOLLOW_EVERY_TICKS = 5


def rotation_gap_rad(a: Any, b: Any) -> float:
    """The angle of the rotation between two 4x4 poses' rotation blocks."""
    trace = 0.0
    for i in range(3):
        for k in range(3):
            trace += float(a[k][i]) * float(b[k][i])
    c = max(-1.0, min(1.0, (trace - 1.0) / 2.0))
    return math.acos(c)


class FollowWatch:
    """Whether the head follows what is sent, from the body's own reading.

    WHY THE BODY'S OWN READING AND NOT THE DAEMON'S LOG. The refusal the
    daemon logs ("IK error: ... head pose not achievable") is in the DAEMON's
    journal; the body's `set_target` returns normally either way and the SDK
    hands it nothing that says so. What the body CAN read is the head's
    measured pose, the daemon's forward kinematics of its joints, which is
    what `touch.py` already reads at 50 Hz. A head that stays more than
    `FOLLOW_GAP_RAD` from the last sent pose for `FOLLOW_HOLD_S` is a frozen
    head whatever froze it -- a refused pose, a torque-off motor, a stalled
    daemon -- with acknowledged sends behind it. One WARNING per episode; the
    end of the episode is one INFO line; counts on `/status`
    (`motion_seam.head_follow`).
    """

    def __init__(self) -> None:
        self.episodes = 0
        self.active = False
        self.read_errors = 0
        self.available: bool | None = None
        self.last_gap_deg: float | None = None
        self.worst_gap_deg = 0.0
        self._over_since: float | None = None

    def check(self, source: Any, commanded: Any, t: float) -> None:
        """One reading at time `t`. Never raises."""
        read = getattr(source, "get_current_head_pose", None)
        if read is None or commanded is None:
            self.available = False if read is None else self.available
            return
        try:
            measured = read()
            gap = rotation_gap_rad(commanded, measured)
        except Exception:  # noqa: BLE001 -- pre-first-frame, a shape we were not promised
            self.read_errors += 1
            return
        self.available = True
        self.last_gap_deg = round(math.degrees(gap), 2)
        if gap > FOLLOW_GAP_RAD:
            if self._over_since is None:
                self._over_since = t
            if not self.active and t - self._over_since >= FOLLOW_HOLD_S:
                self.active = True
                self.episodes += 1
                self.worst_gap_deg = math.degrees(gap)
                log.warning(
                    "head follow: the head is %.1f deg from the pose sent and has "
                    "been for %.1f s while the sends are acknowledged -- a pose "
                    "the daemon refused, or a head that cannot move; logged once "
                    "per episode", math.degrees(gap), t - self._over_since)
            elif self.active:
                self.worst_gap_deg = max(self.worst_gap_deg, math.degrees(gap))
        else:
            if gap < FOLLOW_CLEAR_RAD:
                if self.active:
                    log.info("head follow: the head follows again (worst %.1f deg)",
                             self.worst_gap_deg)
                self.active = False
            self._over_since = None if not self.active else self._over_since

    def detail(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "episodes": self.episodes,
            "active": self.active,
            "last_gap_deg": self.last_gap_deg,
            "worst_gap_deg": round(self.worst_gap_deg, 2),
            "read_errors": self.read_errors,
            "gap_bound_deg": round(math.degrees(FOLLOW_GAP_RAD), 1),
            "hold_s": FOLLOW_HOLD_S,
        }
