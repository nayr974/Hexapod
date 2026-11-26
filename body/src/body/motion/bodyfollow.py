"""Body FOLLOW: the body turns with the head (brief 642), and the 5 s consensus.

BRIEF 642 (decision 242, his words: "I would like the body to start turning
sooner so I can follow a person walking past"). THE PURSUIT, `pursue`: while
a target is live, once the head's commanded yaw is `TURN_START_DEG` off the
body's SENT yaw the body is aimed at where the head is GOING -- the head
plus the target's own angular speed times `LEAD_S` -- and keeps turning until
that is back inside `DEAD_ZONE_DEG`, the head leading and re-centring on the
body as it catches up. Under the start a glance stays a glance and the body
is still. It is a pressure, not a schedule: the body channel's spring pulls
with a force that grows with how far off the head is and how fast the target
crosses; no counter, timer or cap is added (decisions 83, 187); 629c's
limiter bounds every send.

WHY SPILL WENT (the 20 relative-yaw episodes after the wake of 11-26 00:47Z,
read from the body's journal). Spill was a fraction of the head's demand
measured from the body's ZERO (nothing under 40 deg, at most half), and
`arbitrate` let the larger magnitude win, sign kept, against the sticky
consensus target. The 65 deg bound is on the head against where the body IS.
After the consensus turned the body to -46.3 deg, a target on the other side
(+48.75, demand +46.3) was 92.6 deg off the body but 46.3 off zero: spill
asked +2.4 deg, the sticky -46.3 out-ranked it, and the head ran to the bound
(+19.6, head-body 65.9) and sat there until the consensus re-fired 5 s later.
19 of the 20 episodes had the follow target on the far side of the head's new
aim. Neither the fraction nor the spring's lag was the cause: spill and the
bound read different yaws. The pursuit reads the body's sent yaw, so it is
the same yaw the bound holds, and it replaces both spill and the arbitration.

WHAT THE 5 S CONSENSUS IS NOW FOR. A still target between the dead zone and
the start (5 to 25 deg off) is one the pursuit leaves alone on purpose (a
glance), and the consensus is what squares the body up to it once the head
has stayed there `HOLD_S`. Past the start the pursuit has already faced it,
so the consensus finds nothing to do; it is not redundant, but it acts only
in that band.

THE TEXT BELOW IS THE TASK 39 LIFT, KEPT FOR THE CONSENSUS. Where it speaks of
spill and of `gaze.body_spill_rad`, that rule is gone (brief 642, above).

WHY THIS IS A SEPARATE THING FROM SPILL, AND WHY BOTH EXIST

  `docs/rules/body-motion.md` section 7 has two body rules and they are not
  two settings of one rule:

    * **spill** (`camera_worker.py:140-153`) is IMMEDIATE and per-tick. Once
      the head's yaw DEMAND passes 40 degrees the body absorbs a fraction of
      it at once, "so the head doesn't sit at its yaw soft limit for 5
      seconds waiting for the body to catch up". `gaze.body_spill_rad` is
      that half and it has been in this package since task 38 Part D.
    * **follow** (`camera_worker.py:119-138`, `1278-1352`) is a CONSENSUS.
      When the head has been pointing in a consistent direction for five
      seconds the body turns to where the head is pointing, and the head then
      re-centres on its own rest spring -- "leaving the robot facing the user
      with its body the way a person does after first tracking with eyes and
      neck".

  The generalisable rule the two encode between them, and the reason neither
  replaces the other: **a joint at its limit must not wait on a slow
  consensus loop, and a consensus loop must not be driven by a joint that has
  merely twitched.**

WHAT SETTLED THAT THE SDK DOES NOT DO THIS (results 39, "The body pivot,
settled by a read", 2026-09-15)

  `reachy_mini`'s `set_automatic_body_yaw(enabled)` is a thin wrapper that
  sets one daemon flag, read in `AnalyticalKinematics.ik`
  (`kinematics/analytical_kinematics.py:80-96`): with it on, the IK modulates
  the body yaw only far enough to keep the head REACHABLE -- relative yaw
  within 65 degrees, body within 160 degrees. **That is spill, at the IK
  level.** It has no notion of a gaze coming to rest, no timer and no
  re-centring, and its constructor default is `True`, so this shell has had
  IK-level spill for free all along. The five-second consensus is not in the
  SDK and never was; it is here.

  Note the two spills do not fight and the ordering is deliberate: this
  package's own spill starts at 40 degrees of demand, the IK's backstop only
  engages past 65 degrees of RELATIVE yaw, and the head channel's soft limit
  is 1.6 rad (91.7 degrees, `channels.py`). So the body has already begun
  absorbing long before the daemon's kinematics has an opinion.

WHAT IS CARRIED AND WHAT IS DROPPED

  Carried, with its source line:

    * the 5 s hold, the 8 degree jitter window, the 5 degree dead zone and
      the 90 degree clamp (`camera_worker.py:131-138`);
    * the window is measured on the COMMANDED head yaw -- what `set_target`
      is actually receiving -- and not on the demanded target
      (`camera_worker.py:1286-1296`). A demand that the head cannot reach
      would otherwise build a consensus the body then acts on;
    * the dead zone is measured against the body TARGET, not the body's
      commanded position, "so a body that's already caught up doesn't
      re-fire" and so the check does not re-fire "while the body spring is
      still converging on the previous target" (`camera_worker.py:1287-1290`,
      `1316-1321`);
    * firing CLEARS the window rather than restarting it, which blocks a
      re-fire "until the next stable window forms after the body has had a
      chance to settle" (`camera_worker.py:1343-1345`);
    * a brief detection dropout does NOT reset the window. In the old app
      that fell out of the call site -- `_update_body_follow_target` is
      called only from `_on_face_tick` (`camera_worker.py:1687`), so during
      WAITING the window simply does not advance while its clock keeps
      running. It is stated here as a rule instead of left as an accident,
      because over v2 the caller is a different shape;
    * the arbitration: "Use the more aggressive of the two (max absolute
      value, preserving sign). Spill is per-tick; follow is sticky."
      (`camera_worker.py:1694-1700`). That lives in `gaze.py`, at the one
      place a body yaw leaves this package.

  Dropped, each for a stated reason:

    * `_BODY_FOLLOW_OMEGA = 1.5` / `_BODY_FOLLOW_ZETA = 1.0`
      (`camera_worker.py:183-184`). **They are dead code in the old app** --
      defined, commented at length, and referenced by nothing: `grep` over
      the whole checkout finds only the definitions. The body's ramp is the
      integrator's own `body_yaw` channel (mass 2, stiffness 8,
      `channels.py`), exactly as the comment beside `_body_yaw_target` says:
      "the integrator's body_yaw spring chases `_body_yaw_target` directly;
      no internal spring here" (`camera_worker.py:494-497`). This is another
      instance of rules section 17's family -- a comment that describes
      something the code does not do.
    * the scan-cadence body yaw (`camera_worker.py:1190-1197`,
      `_SCAN_BODY_*`). Over v2 the idle behaviour is `idle.py`'s and the scan
      state machine is perception's; a second writer of the body target from
      a scan loop would be two owners of one channel.
    * `set_head_tracking_enabled`'s re-arm (`camera_worker.py:815-832`).
      There is no such switch on this body; the equivalents are a `gaze.hold`
      and the end of the WAITING window, and both are the caller's to spell.

THE CLOCK. `time.monotonic`, injected, and NOT the wire clock the rest of
`GazeConsumer` runs on. Every deadline in contract 4.10 is measured from a
`ts` the BRAIN wrote and has to stay in that domain; this one measures how
long THIS BODY's own head has been still, which is a local fact about local
hardware. Rules 19.3 records that the motion system has exactly one
clock-domain crossing, and this is not it. A body whose wall clock steps
(+5 h 21 m after a power cut, `shell/clock.py`) would otherwise fire, or
never fire, the consensus at the step.

UNTESTED UNTIL THE ROBOT

  Every number. The 5 s, the 8 degrees, the 5 degrees and the 90 degrees are
  the old app's, measured on the old app's body by taste, and this body is
  the same Reachy Mini -- so unlike most of the lift they are NOT
  re-derivations, they are carries. What has never been watched here is
  whether the body turn READS as deliberate with this package's channel
  constants, which is a window's judgement and not a test's.
"""

from __future__ import annotations

import logging
import math
import time
from typing import Any

log = logging.getLogger("body.motion.bodyfollow")

#: `camera_worker.py:131`. How long the commanded head yaw must stay inside
#: the jitter window before the body turns. THE HEADLINE NUMBER: it is what
#: Ryan means by "the body used to follow" and it is what the SDK does not do.
HOLD_S = 5.0

#: `camera_worker.py:132`. "window-reset threshold" -- a commanded head yaw
#: that moves further than this from the window's anchor is the user moving,
#: not jitter, and the window restarts from the new anchor.
JITTER_DEG = 8.0

#: `camera_worker.py:133`. "don't bother below this": under five degrees of
#: head-versus-body misalignment there is nothing worth turning for.
DEAD_ZONE_DEG = 5.0

#: `camera_worker.py:134-138`, carried with its argument: "Raised 60 -> 90 to
#: match the body channel's wider soft limit. With the prior 60 clamp, a head
#: sustaining 70-80 during face tracking left the body 10-20 behind --
#: visibly stopping short of the head's direction." This package's `body_yaw`
#: channel has the same wider limit (soft_lo/hi -1.6/1.6 rad = 91.7 degrees,
#: `channels.py`), so 90 is still just inside it rather than fighting it.
MAX_DEG = 90.0

#: `camera_worker.py:1328`. Below this the new target and the old one are the
#: same target -- "e.g. clamped and head still past the clamp" -- and the
#: retarget is skipped, log line and all.
RETARGET_EPS_RAD = 1e-3

HOLD_JITTER_RAD = math.radians(JITTER_DEG)
DEAD_ZONE_RAD = math.radians(DEAD_ZONE_DEG)
MAX_RAD = math.radians(MAX_DEG)

#: BRIEF 642. How far the head's yaw demand may be off the body's sent yaw
#: before the body turns with it. The planning session's starting figure, his
#: to change: under it a glance stays a glance and the body is still.
TURN_START_DEG = 25.0
TURN_START_RAD = math.radians(TURN_START_DEG)

#: BRIEF 642. The body channel's spring (`channels.py`: mass 2, stiffness 8,
#: rest weight 0.03) under the gaze's pull (`AttentionVoice.BASE_WEIGHT` 1.5)
#: is critically damped at omega = sqrt(8 * 1.53 / 2) = 2.474 rad/s, so it
#: trails a target moving at speed v by 2 v / omega. The pursuit aims the body
#: ahead of the head's demand by the target's own angular speed times
#: `LEAD_S` = 1 / omega, HALF that lag: the body turns at his speed and stays
#: v / omega behind, which is exactly the distance a critically damped spring
#: needs to stop without passing him when he stops (the error
#: (e0 + (e0 omega - v) t) exp(-omega t) never crosses zero for e0 >= v /
#: omega). Feeding forward the whole lag would put the body ON him while
#: walking and past him when he stopped. Held equal to the channel's own
#: constants by `tests/rules/test_642_the_body_turns_with_the_head.py`.
BODY_PULL_WEIGHT = 1.5
LEAD_S = 1.0 / math.sqrt(8.0 * (BODY_PULL_WEIGHT + 0.03) / 2.0)


class BodyFollow:
    """The pursuit (brief 642), the consensus window, and the sticky body
    target both produce.

    The inputs are a source of the COMMANDED head yaw (`MovementManager.
    get_commanded_head_yaw`, which is the same cross-thread getter the old
    app's camera worker read), a source of the body's SENT yaw (`get_commanded_
    body_yaw`, brief 642), a monotonic clock, the head's demand and the
    target's angular speed (`pursue`), and which of four states the gaze slot
    is in each tick. The output is `target_rad`, the one body yaw
    `gaze.GazeConsumer` hands the attention voice.

    `head_yaw_source` is OPTIONAL and `None` is a real state, not a bug: the
    consumer is constructed before the manager exists (`BodyShell.
    _build_motion` passes the consumer INTO the manager's constructor), so
    the source is bound a line later. With no source the window stays idle
    and the target stays zero, which is what a body with no integrator to ask
    should do -- and `tests/body/test_shell_motion_wiring.py` asserts the
    binding actually happened, because a producer nobody wired is the fault
    family this slice keeps finding (rules 19.4 records the old app's version
    of exactly this: drop the two re-bind lines and "gaze never sees a
    camera, the head never follows a face, and nothing errors").
    """

    __slots__ = (
        "head_yaw_source",
        "body_yaw_source",
        "turning",
        "turns",
        "_last_demand_rad",
        "_last_rate_rad_s",
        "_last_body_rad",
        "_now",
        "_hold_s",
        "target_rad",
        "_anchor_rad",
        "_stable_since",
        "fires",
        "resets",
        "reads_failed",
        "_last_head_rad",
    )

    def __init__(
        self,
        head_yaw_source: Any = None,
        *,
        now: Any = None,
        hold_s: float = HOLD_S,
    ) -> None:
        self.head_yaw_source = head_yaw_source
        self._now = now or time.monotonic
        self._hold_s = float(hold_s)
        #: The sticky body target, in radians. Zero means "centred", which is
        #: also "no opinion" once the spill is zero too -- see `gaze._spill`.
        self.target_rad: float = 0.0
        self._anchor_rad: float = 0.0
        #: `None` means no window is open. It is set to `None` again by a
        #: FIRE, which is what blocks an immediate re-fire.
        self._stable_since: float | None = None
        self.fires = 0
        self.resets = 0
        self.reads_failed = 0
        self._last_head_rad: float | None = None
        #: BRIEF 642. The body's SENT yaw (`MovementManager.
        #: get_commanded_body_yaw`), bound by `BodyShell._build_motion` beside
        #: the head's. `None` is a real state as above: the pursuit then
        #: measures from the body TARGET, where the body is going.
        self.body_yaw_source: Any = None
        #: True while the body is turning with the head: set when the demand
        #: passes `TURN_START_RAD` off the body, cleared when where the head is
        #: going is back inside `DEAD_ZONE_RAD`. A latch, not a counter.
        self.turning = False
        self.turns = 0
        self._last_demand_rad: float | None = None
        self._last_rate_rad_s = 0.0
        self._last_body_rad: float | None = None

    # -- brief 642: the body turns with the head -----------------------------

    def pursue(self, demand_rad: float, rate_rad_s: float = 0.0) -> float:
        """A tick with a live target: turn the body with the head. Brief 642.

        The head is the COMMANDED head yaw (`head_yaw_source`, what the
        limiter last sent), the same yaw the 65 degree bound holds against
        the body, so the body follows the head and never overtakes it;
        `demand_rad` (the target through the body's 0.95 margin, what the
        head channel is pulled to) stands in only when no head source is
        bound. `rate_rad_s` is the TARGET's own angular speed in the same
        units (`GazeConsumer` measures it from the targets perception builds
        off the measured head, brief 639), zero when it is not consistently
        moving. Returns the body target after this tick.

        The body turns once the head is `TURN_START_RAD` off the body's sent
        yaw; while it turns the body is aimed at where the head is going,
        `head + LEAD_S * rate`, through the body channel's spring, so the
        pull grows with the angle and with the speed; it stops turning when
        that is back inside `DEAD_ZONE_RAD` of the body, the target held
        where it was (sticky, as the consensus's is). Clamped to `MAX_RAD`,
        the body's range: past it the head carries on alone to its own bound.
        """
        head = self._read_head_yaw()
        demand = float(demand_rad) if head is None else head
        rate = float(rate_rad_s)
        body = self._read_body_yaw()
        if body is None:
            body = self.target_rad
        self._last_demand_rad = demand
        self._last_rate_rad_s = rate
        self._last_body_rad = body
        going = demand + LEAD_S * rate
        if not self.turning:
            if abs(demand - body) <= TURN_START_RAD:
                return self.target_rad
            self.turning = True
            self.turns += 1
            # The consensus has nothing to say while the body turns; its window
            # starts again from where the head is once the turn is done.
            self._stable_since = None
            log.info(
                "body follow: turning with the head (head %.1f deg, "
                "body %.1f deg, %.1f deg off; target crossing at %.1f deg/s)",
                math.degrees(demand), math.degrees(body),
                math.degrees(demand - body), math.degrees(rate),
            )
        if abs(going - body) <= DEAD_ZONE_RAD:
            self.turning = False
            return self.target_rad
        self.target_rad = max(-MAX_RAD, min(MAX_RAD, going))
        return self.target_rad

    # -- the four things a tick can be ---------------------------------------

    def update(self) -> float:
        """A tick with a live gaze target. Advance the window; maybe fire.

        Returns the body target after this tick, so a caller that wants the
        value does not have to reach for the attribute.
        """
        if self.turning:
            # Brief 642: the pursuit owns the body target while it turns.
            return self.target_rad
        head = self._read_head_yaw()
        if head is None:
            return self.target_rad
        now = self._now()
        self._last_head_rad = head

        if self._stable_since is None:
            # A fresh window, anchored where the head is now.
            self._anchor_rad = head
            self._stable_since = now
            return self.target_rad

        if abs(head - self._anchor_rad) > HOLD_JITTER_RAD:
            # The user moved, or the track jumped. Restart from the new
            # anchor rather than from zero: the head is still being tracked.
            self._anchor_rad = head
            self._stable_since = now
            return self.target_rad

        if now - self._stable_since < self._hold_s:
            return self.target_rad

        # Stable long enough. Act only if the head is still craning past
        # where the BODY TARGET points -- not past where the body currently
        # is, which would re-fire every tick while the spring converges.
        head_local = head - self.target_rad
        if abs(head_local) <= DEAD_ZONE_RAD:
            return self.target_rad

        new_target = max(-MAX_RAD, min(MAX_RAD, head))
        if abs(new_target - self.target_rad) < RETARGET_EPS_RAD:
            # Already there (the head is past the clamp and the body is at
            # it). Skip the log line; there is nothing to say once per tick.
            return self.target_rad

        log.info(
            "body follow: target %.1f deg -> %.1f deg (head %.1f deg commanded, "
            "head-body %.1f deg, stable %.1fs)",
            math.degrees(self.target_rad),
            math.degrees(new_target),
            math.degrees(head),
            math.degrees(head_local),
            now - self._stable_since,
        )
        self.target_rad = new_target
        self.fires += 1
        # Block a re-fire until a NEW window forms, after the body has had a
        # chance to settle (`camera_worker.py:1343-1345`).
        self._stable_since = None
        return self.target_rad

    def hold_window(self) -> float:
        """A tick during WAITING: neither advance the window nor clear it.

        The old app's behaviour, made explicit. Its stability window is only
        touched from the face path, so a detection dropout inside
        `face_lost_delay` leaves `_stable_since` where it was while its clock
        keeps running -- which is what "brief detection dropouts within
        `face_lost_delay` don't reset the window" means
        (`camera_worker.py:122-128`). A re-acquire three seconds into a
        five-second window therefore needs two more seconds, not five.
        """
        return self.target_rad

    def reset(self) -> str | None:
        """Centre the body and close the window. Returns a line, or `None`.

        `_reset_body_follow_state` (`camera_worker.py:1346-1352`): "Resets the
        stability window AND sets the body target back to 0; the integrator's
        body channel springs toward it." The old app calls it when WAITING
        expires into CALM_HOLD (`camera_worker.py:1836`) and on the tracking
        switch; here the callers are the end of WAITING and a standing
        `gaze.hold`.

        Returns `None` when there was nothing to reset, so a caller running
        at 47 Hz does not log once per tick.
        """
        if self._stable_since is None and self.target_rad == 0.0:
            return None
        self.resets += 1
        line = (
            f"body follow: released (target {math.degrees(self.target_rad):.1f} "
            f"deg -> 0.0 deg); the body springs back to centre"
        )
        self.turning = False
        self.target_rad = 0.0
        self._anchor_rad = 0.0
        self._stable_since = None
        return line

    # -- what a window reads --------------------------------------------------

    def stable_for_s(self) -> float | None:
        """How long the current window has stood, or `None` if none is open."""
        if self._stable_since is None:
            return None
        return max(0.0, self._now() - self._stable_since)

    def snapshot(self) -> dict[str, Any]:
        """For `/status`. Counts and the two angles, never a judgement."""
        stable = self.stable_for_s()
        return {
            "bound": self.head_yaw_source is not None,
            "hold_s": self._hold_s,
            "target_deg": round(math.degrees(self.target_rad), 2),
            "anchor_deg": round(math.degrees(self._anchor_rad), 2),
            "head_deg": (
                None
                if self._last_head_rad is None
                else round(math.degrees(self._last_head_rad), 2)
            ),
            "stable_for_s": None if stable is None else round(stable, 2),
            "fires": self.fires,
            "resets": self.resets,
            "reads_failed": self.reads_failed,
            #: Brief 642: the pursuit. `body_bound` false means the body's sent
            #: yaw was never wired and the pursuit measures from its target.
            "body_bound": self.body_yaw_source is not None,
            "turning": self.turning,
            "turns": self.turns,
            "turn_start_deg": TURN_START_DEG,
            "lead_s": round(LEAD_S, 3),
            "pursued_head_deg": _deg_or_none(self._last_demand_rad),
            "body_deg": _deg_or_none(self._last_body_rad),
            "rate_deg_s": round(math.degrees(self._last_rate_rad_s), 2),
        }

    # -- internals ------------------------------------------------------------

    def _read_head_yaw(self) -> float | None:
        """The commanded head yaw, or `None` when there is nobody to ask.

        Wrapped for the old app's reason, which is the tick's reason: "never
        let a glance break the tick" (`camera_worker.py:1294-1296` catches
        bare `Exception` around the same getter). A manager that is mid-stop,
        or a source that raises, costs this tick's consensus and nothing
        else -- but it is COUNTED, because a source that raises on every tick
        is a body-follow that silently never fires, which is precisely the
        shape rules 19.4 warns about for the old app's swallowed gaze read.
        """
        return self._read(self.head_yaw_source)

    def _read_body_yaw(self) -> float | None:
        """The body's sent yaw, or `None`; the same rule as the head's."""
        return self._read(self.body_yaw_source)

    def _read(self, source: Any) -> float | None:
        if source is None:
            return None
        try:
            return float(source())
        except Exception:  # noqa: BLE001 -- never break the tick
            self.reads_failed += 1
            return None


def _deg_or_none(rad: float | None) -> float | None:
    return None if rad is None else round(math.degrees(rad), 2)


__all__ = [
    "BODY_PULL_WEIGHT",
    "DEAD_ZONE_DEG",
    "DEAD_ZONE_RAD",
    "HOLD_JITTER_RAD",
    "HOLD_S",
    "JITTER_DEG",
    "LEAD_S",
    "MAX_DEG",
    "MAX_RAD",
    "RETARGET_EPS_RAD",
    "TURN_START_DEG",
    "TURN_START_RAD",
    "BodyFollow",
]
