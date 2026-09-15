"""Body FOLLOW: the five-second consensus, lifted. Not body spill.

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


class BodyFollow:
    """The consensus window and the sticky body target it produces.

    Three inputs and one output. The inputs are a source of the COMMANDED
    head yaw (`MovementManager.get_commanded_head_yaw`, which is the same
    cross-thread getter the old app's camera worker read), a monotonic clock,
    and which of four states the gaze slot is in each tick. The output is
    `target_rad`, which `gaze.GazeConsumer` arbitrates against the per-tick
    spill.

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

    # -- the four things a tick can be ---------------------------------------

    def update(self) -> float:
        """A tick with a live gaze target. Advance the window; maybe fire.

        Returns the body target after this tick, so a caller that wants the
        value does not have to reach for the attribute.
        """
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
        source = self.head_yaw_source
        if source is None:
            return None
        try:
            return float(source())
        except Exception:  # noqa: BLE001 -- never break the tick
            self.reads_failed += 1
            return None


def arbitrate(spill_rad: float, follow_rad: float) -> float:
    """Spill versus follow: the larger ABSOLUTE wins, sign preserved.

    `camera_worker.py:1694-1700` verbatim in intent: "Use the more aggressive
    of the two (max absolute value, preserving sign). Spill is per-tick;
    follow is sticky."

    The obvious-and-wrong forms, both of which a reader reaches for first:

      * `follow if follow else spill` -- follow is sticky, so once it has
        fired it would pin the body and a head driven to its soft limit would
        sit there, which is the exact thing spill exists to prevent;
      * `spill + follow` -- at a sustained off-axis track both are large and
        the same direction, so their sum runs the body past the clamp that
        each of them separately respects.

    Both are written out in `tests/body/motion/test_body_follow.py`, where
    they fail.
    """
    return spill_rad if abs(spill_rad) > abs(follow_rad) else follow_rad


__all__ = [
    "DEAD_ZONE_DEG",
    "DEAD_ZONE_RAD",
    "HOLD_JITTER_RAD",
    "HOLD_S",
    "JITTER_DEG",
    "MAX_DEG",
    "MAX_RAD",
    "RETARGET_EPS_RAD",
    "BodyFollow",
    "arbitrate",
]
