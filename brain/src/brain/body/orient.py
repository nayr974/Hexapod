"""The orient reflex: turn toward a sound when no face holds the head. Social autonomy A2.

`docs/architecture/social-autonomy-design.md` 3.1 ("the orient reflex") and the
plan's A2. A person hears a sound off to one side and looks; a robot whose head
is locked on nothing should too, and one looking at a face should not be pulled
off it by a door.

THE RULE, as the plan states it, and where this module departs from it:

  * **no face on the slot**, read as NO FACE TRACKED: neither a face frame
    pushed nor one merely SEEN by the policy within `FACE_RECENT_S`. The
    plan's wording was the relay's `last_push_at` against the target TTL; two
    things make that wrong. A synthetic explore target the relay made itself
    is a push and is not a face (so `last_face_push_at`, not `last_push_at`);
    and under `Explore` the policy DROPS face frames between check-ins, so a
    person perception is tracking would never be on the slot and a sound
    would turn the head off them. The acceptance line is "zero orients while
    a face is tracked", and this is that;
  * **two consecutive samples >= 60 deg off the current yaw**: the DoA is in
    the head frame (contract 3.9), so "off the current yaw" is `|doa_deg|`
    itself, and the two samples must agree within `AGREE_DEG`;
  * **confidence >= 0.6**: DEPARTED FROM. The body sends `doa_confidence`
    null on every frame (`body/shell/audio.py`, `maybe_send_sensors` passes
    `doa_deg` alone), so a rule requiring 0.6 could never fire. A confidence
    that IS present is still held to the floor; a null one is replaced by the
    two-sample agreement, which is the stability a confidence would have
    summarised;
  * **one glance, `Orient` TTL 3 s**, then the policy it interrupted
    (`gaze_policy.Orient`); a face appearing ends it at once;
  * a refractory of `REFRACTORY_S` between orients, which the plan does not
    name: a television at 90 degrees would otherwise turn the head every
    three seconds for as long as it talked.

UNTESTED UNTIL A PI READING (the results file lists it): that the body's
`doa_deg` is non-null at all (contract 3.9 says it is null "until the array is
measured to expose one"), and that its zero is the head's forward direction
rather than the body's. If it is body-relative, `target_yaw` below is wrong by
the head's yaw and `HEAD_RELATIVE` flips.

Only when `BRAIN_GAZE_POLICY=1`: the reflex sets a gaze policy, and with the
knob off the relay's policy is today's `Follow(None)`, which this must not
change.
"""

from __future__ import annotations

from typing import Any

from .gaze_policy import YAW_MAX_DEG, Glance, Orient

#: A face seen (pushed or not) this recently means one is tracked. Perception's
#: fresh rate is 5.5 Hz (contract 4.10), so a tracked face is seen every 181 ms
#: on average; one second is five missed frames.
FACE_RECENT_S = 1.0
#: A bearing this far off the head's forward direction or more is worth a turn.
MIN_OFF_DEG = 60.0
#: Two consecutive samples agree when they are within this of each other.
AGREE_DEG = 20.0
#: ... and when the second arrives within this of the first (the body sends
#: at most 1 Hz on change, and re-sends an unchanged reading every 60 s).
PAIR_WINDOW_S = 2.5
#: A confidence, when the body sends one, must reach this.
CONFIDENCE_FLOOR = 0.6
#: The glance's length.
ORIENT_TTL_S = 3.0
#: The least time between two orients.
REFRACTORY_S = 10.0
#: Contract 3.9: the DoA is in the head frame. See the module header.
HEAD_RELATIVE = True


class OrientReflex:
    """Fed one DoA reading at a time by `BodyTelemetry.sensors`."""

    def __init__(self, relay: Any) -> None:
        self.relay = relay
        self._prev: tuple[float, float] | None = None   # (doa_deg, at)
        self.last_orient_at: float | None = None
        self.counts = {"samples": 0, "low_confidence": 0, "near": 0, "face_on_slot": 0,
                       "busy": 0, "refractory": 0, "unpaired": 0, "orients": 0}

    def feed(self, doa_deg: float, confidence: float | None,
             head_yaw_deg: float | None, at: float) -> bool:
        """One reading. True when it turned the head."""
        self.counts["samples"] += 1
        prev, self._prev = self._prev, (float(doa_deg), float(at))
        if confidence is not None and confidence < CONFIDENCE_FLOOR:
            self.counts["low_confidence"] += 1
            self._prev = None
            return False
        if abs(doa_deg) < MIN_OFF_DEG:
            self.counts["near"] += 1
            return False
        if prev is None or at - prev[1] > PAIR_WINDOW_S \
                or abs(prev[0]) < MIN_OFF_DEG or abs(prev[0] - doa_deg) > AGREE_DEG:
            self.counts["unpaired"] += 1
            return False
        seen = [t for t in (getattr(self.relay, "last_face_push_at", None),
                            getattr(self.relay.policy, "last_face_at", None))
                if t is not None]
        if seen and at - max(seen) <= FACE_RECENT_S:
            self.counts["face_on_slot"] += 1
            return False
        if isinstance(self.relay.policy.policy, (Orient, Glance)):
            self.counts["busy"] += 1
            return False
        if self.last_orient_at is not None and at - self.last_orient_at < REFRACTORY_S:
            self.counts["refractory"] += 1
            return False
        base = (head_yaw_deg or 0.0) if HEAD_RELATIVE else 0.0
        target = max(-YAW_MAX_DEG, min(YAW_MAX_DEG, base + (doa_deg + prev[0]) / 2.0))
        if not self.relay.set_policy(Orient(yaw_deg=round(target, 1), ttl_s=ORIENT_TTL_S),
                                     now=at):
            return False
        self.last_orient_at = at
        self._prev = None
        self.counts["orients"] += 1
        return True

    def snapshot(self) -> dict[str, Any]:
        return {"counts": dict(self.counts), "last_orient_at": self.last_orient_at}


__all__ = ["AGREE_DEG", "CONFIDENCE_FLOOR", "FACE_RECENT_S", "MIN_OFF_DEG", "ORIENT_TTL_S",
           "REFRACTORY_S", "OrientReflex"]
