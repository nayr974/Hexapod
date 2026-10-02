"""What the gaze relay pushes: the policy L3 sets. Social autonomy, package A1.

`docs/architecture/social-autonomy-design.md` 3.1 and the plan's A1.

THE PROBLEM THIS SOLVES. The relay (`gaze_relay.py`) is the one writer of the
gaze slot, and until this module it relayed perception's face target verbatim:
whenever perception had a face the head was locked on it. Two reviews found
that every social act built on top of that was either a no-op or a stare. A
`gaze hold` is released by the next relay target (`body/frames.py:873-875`,
contract 4.10.3 rule 2) and a `look_at kind=person` is provisional and
superseded within a frame. With Ryan alone in the room, "glance at him" did
nothing because the head was already on him, and "look away" lasted 181 ms.

So no other layer touches the slot. The relay stays its only writer and asks
THIS module, frame by frame, what to do:

  * `Follow(who)`: perception's face frames; with `who=None`, all of them
    (today's relay);
  * `Glance(who, dwell_s, then)`: the face for `dwell_s`, then `then` (or the
    policy before it);
  * `Explore(...)`: its own targets around the room at a slew limit (a new
    goal every `EXPLORE_PERIOD_S`, moving at `SLEW_DEG_PER_S`; both are half
    what first went live -- see `SLEW_DEG_PER_S`), with a check-in: the face
    passed through for `checkin_dwell_s` every `checkin_s` while a face is
    present;
  * `Away(who)`: explore targets that avoid `who`'s last bearing; `who`'s
    frames dropped;
  * `Orient(yaw, ttl_s, then)`: one target at a bearing for `ttl_s`, then
    `then`; a face ends it early.

A TARGET THIS MODULE MAKES IS A REAL CONTRACT 4.10.1 FRAME, built by
`v2.build_gaze_target`, and it passes the relay's two gates like any other.
Four fields say it is ours and not perception's, and they are the reading
rule for anyone who later measures the feed on the body:

  * `label` and `track_id` are null (4.10.1: "`label` is the identity or
    null"); a synthetic target has no person;
  * there is no `image`, so a body with a local tracker gets no ROI hint;
  * `frame_ts` equals `ts`. 4.10.4's `ts - frame_ts` is perception's latency,
    and for a synthetic frame it is ZERO, which would pull the body's latency
    distribution down if pooled. `GazePolicyDriver.synthetic` counts them and
    the body's reader must exclude `track_id is null and image is absent`.

HOLDS ARE NEVER FILTERED. A `hold` or hold release is a command from
perception (task 31's recording pin), not a face; it passes in every policy.

WHAT THIS MODULE DOES NOT DO. It does not decide WHICH policy: L3 does
(`brain/social/moment.py`, phase C), and until then the relay runs
`Follow(None)`, today's behaviour, unless `BRAIN_GAZE_POLICY=1` makes the
boot policy `Explore`. It does not see speech, so "switch `Follow` to a new
speaker after 2 s of speech from the new bearing" (the plan's A1 test list)
cannot live here: it needs the DoA row (A2) and the scene's speech state
(B1), and it is recorded as C1's.

ONE PERSON AT A TIME. Perception selects one face and keeps a sticky lock
(`perception/gaze.py`, `select`/`emit_target`), so the relay sees at most one
person's frames at once. `who` is matched against what that frame carries:
the `label` when perception knows the person, else `track:<track_id>`
(`frame_who`). A policy naming someone perception is not currently locked on
cannot make perception look at them; it can only refuse the frames of the one
it is locked on (`Away`) or wait (`Follow`, `Glance`).
"""

from __future__ import annotations

import datetime as _dt
import math
import random
from dataclasses import dataclass
from typing import Any

from . import v2

Frame = dict[str, Any]

#: The knob. OFF in code: the relay then runs `Follow(None)`, which passes
#: every face frame exactly as before this module existed. `1` makes the boot
#: policy `Explore`, the design's default for "available". Read by
#: `brain.app.Config.from_env` with this constant as the key.
POLICY_ENV = "BRAIN_GAZE_POLICY"

#: The head's reach for an explore target, in degrees either side. `idle.py`'s
#: `REFRESH_YAW_MAX_RAD` (60 deg), the body's own number for the same job.
YAW_MAX_DEG = 60.0
#: The pitch band an explore target is drawn from: a little down to a little
#: up, so the room is scanned at the height things and people are.
PITCH_RANGE_DEG = (-6.0, 10.0)
#: How fast an EXPLORE (or `Away`) target moves: HALF `idle.py`'s
#: `REFRESH_SLEW_DEG_PER_S` (35 deg/s), which is where this started. The relay
#: steps the target toward the goal at this rate rather than jumping, so the
#: body's springs see a moving target and not a 60-degree step.
#:
#: WHY HALF. Ryan watched an hour of live `Explore` (`BRAIN_GAZE_POLICY=1`
#: from 05:49:42Z) and rejected the rendering on 2026-10-02: "I would say the
#: robot is a little too active in looking around right now while idle. I
#: would half the frequency of movement and speed of movement for these idle
#: motions". This is the SPEED half; `EXPLORE_PERIOD_S` is the frequency half.
SLEW_DEG_PER_S = 17.5
#: `Orient` keeps the body's original 35 deg/s, and this is the one place the
#: two differ. An orient is a REFLEX toward a sound, not an idle motion: it is
#: not what Ryan was watching, and halving it would break it arithmetically.
#: `orient.py`'s `ORIENT_TTL_S` is 3.0 s and its reach is +-`YAW_MAX_DEG`
#: (60 deg), so 60 deg takes 1.71 s at 35 deg/s and 3.43 s at 17.5 -- the head
#: would be handed back before it ever arrived at the bearing it turned for.
ORIENT_SLEW_DEG_PER_S = 35.0
#: The longest step the slew takes in one call; a stalled loop must not turn
#: into one large jump (`idle.py`'s `REFRESH_SLEW_DT_MAX_S`).
SLEW_DT_MAX_S = 0.2
#: How often a synthetic target is pushed: perception's measured fresh rate
#: (contract 4.10, 5.5 Hz), so the body sees the same cadence either way.
SYNTH_PERIOD_S = 0.18
#: A synthetic target's `ttl_ms`: perception's `TARGET_TTL_MS`, so a relay
#: that stops pushing releases on the body exactly as perception's would.
SYNTH_TTL_MS = 400
#: A face frame newer than this means a person is present for a check-in.
PRESENT_S = 2.0
#: `Away` keeps its targets at least this far from the person's last bearing.
AWAY_CLEAR_DEG = 35.0
#: `ExploreBuckets`, ported from `body/motion/idle.py`: twelve buckets over
#: +-120 deg, of which the reachable ones are used.
N_BUCKETS = 12
BUCKET_RANGE_DEG = 120.0
#: The "available" rendering: a new explore goal every 8-20 s, a check-in
#: every 30-90 s held 1.5 s. The design's 3.3 says 4-10 s for the goal and
#: that is what went live; Ryan rejected it as too active (see
#: `SLEW_DEG_PER_S`) and this is the FREQUENCY half of his halving. The
#: check-in cadence he did not complain about and it is unchanged.
EXPLORE_PERIOD_S = (8.0, 20.0)
CHECKIN_S = (30.0, 90.0)
CHECKIN_DWELL_S = 1.5


# ---- the policies ---------------------------------------------------------


@dataclass(frozen=True)
class Follow:
    """Pass the face frames of `who`, or of anyone when `who` is None."""

    who: str | None = None
    kind: str = "follow"


@dataclass(frozen=True)
class Glance:
    """Pass `who`'s face for `dwell_s`, then `then` (None: the previous one)."""

    who: str | None
    dwell_s: float
    then: Any = None
    kind: str = "glance"


@dataclass(frozen=True)
class Explore:
    """Watch the room; check in on a present face now and then."""

    period_s: tuple[float, float] = EXPLORE_PERIOD_S
    checkin_s: tuple[float, float] = CHECKIN_S
    checkin_dwell_s: float = CHECKIN_DWELL_S
    kind: str = "explore"


@dataclass(frozen=True)
class Away:
    """Explore, avoiding `who`'s bearing; never pass `who`'s frames."""

    who: str | None
    period_s: tuple[float, float] = EXPLORE_PERIOD_S
    kind: str = "away"


@dataclass(frozen=True)
class Orient:
    """One target at a bearing for `ttl_s` (a sound, A2), then `then`."""

    yaw_deg: float
    pitch_deg: float = 0.0
    ttl_s: float = 3.0
    then: Any = None
    kind: str = "orient"


Policy = Follow | Glance | Explore | Away | Orient

#: The default when the knob is off: today's behaviour, every face passed.
FOLLOW_ANY = Follow(None)


def boot_policy(enabled: bool) -> Policy:
    """`Explore()` when the knob is on, else `Follow(None)` (today)."""
    return Explore() if enabled else FOLLOW_ANY


def describe(policy: Policy) -> dict[str, Any]:
    """The row a policy change writes: its kind and its target key, no more.

    No bearing of a person goes into the row (the plan's A1 "Rows" line):
    `room_now` already carries where people are, and a second copy in the
    ledger is a second place to wipe.
    """
    out: dict[str, Any] = {"policy": policy.kind}
    who = getattr(policy, "who", None)
    if who is not None:
        out["who"] = who
    if isinstance(policy, Glance):
        out["dwell_s"] = round(float(policy.dwell_s), 3)
    if isinstance(policy, Orient):
        out["ttl_s"] = round(float(policy.ttl_s), 3)
    return out


# ---- frames ---------------------------------------------------------------


def frame_who(frame: Frame) -> str | None:
    """Who a perception frame is about: its label, else `track:<id>`, else None."""
    label = frame.get("label")
    if isinstance(label, str) and label:
        return label
    track = frame.get("track_id")
    if isinstance(track, int) and not isinstance(track, bool):
        return f"track:{track}"
    return None


def is_face_target(frame: Any) -> bool:
    return isinstance(frame, dict) and isinstance(frame.get("target"), dict)


def is_hold(frame: Any) -> bool:
    return isinstance(frame, dict) and "hold" in frame


def _iso(at: float) -> str:
    return v2.iso_ms(_dt.datetime.fromtimestamp(float(at), _dt.UTC))


def synthetic_target(yaw_deg: float, pitch_deg: float, *, at: float) -> Frame:
    """A 4.10.1 target the relay made: no person, no image, `frame_ts == ts`."""
    ts = _iso(at)
    return v2.build_gaze_target(
        yaw_deg=round(float(yaw_deg), 2), pitch_deg=round(float(pitch_deg), 2),
        frame_ts=ts, ttl_ms=SYNTH_TTL_MS, ts=ts)


def slew(current: float, goal: float, dt_s: float, *,
         rate: float = SLEW_DEG_PER_S) -> float:
    """Move at most `rate` deg/s toward `goal`; `dt_s` clamped.

    The default is the explore rate. The ONLY caller that passes anything else
    is the `Orient` branch of `_step_and_push`, which passes
    `ORIENT_SLEW_DEG_PER_S`. The face-follow path does not come through here
    at all: `on_frame` returns perception's frame untouched, so neither rate
    has any bearing on how fast the robot tracks a face.
    """
    step = float(rate) * min(max(0.0, dt_s), SLEW_DT_MAX_S)
    delta = goal - current
    if abs(delta) <= step:
        return goal
    return current + math.copysign(step, delta)


class Buckets:
    """`body/motion/idle.py`'s `ExploreBuckets`, in degrees, brain-side.

    Twelve azimuth buckets; the one the head points into is stamped as swept;
    the next goal is the longest un-swept reachable one. `exclude` drops the
    buckets whose centre lies within `AWAY_CLEAR_DEG` of a bearing (`Away`).
    """

    def __init__(self) -> None:
        self.swept_at: list[float | None] = [None] * N_BUCKETS

    @staticmethod
    def centre(index: int) -> float:
        width = 2.0 * BUCKET_RANGE_DEG / N_BUCKETS
        return -BUCKET_RANGE_DEG + width * (index + 0.5)

    @staticmethod
    def index_for(yaw_deg: float) -> int | None:
        if abs(yaw_deg) > BUCKET_RANGE_DEG:
            return None
        width = 2.0 * BUCKET_RANGE_DEG / N_BUCKETS
        return min(N_BUCKETS - 1, max(0, int((yaw_deg + BUCKET_RANGE_DEG) // width)))

    def sweep(self, yaw_deg: float, at: float) -> None:
        index = self.index_for(yaw_deg)
        if index is not None:
            self.swept_at[index] = at

    def coldest(self, at: float, *, exclude: float | None = None) -> float:
        best: int | None = None
        best_age = -1.0
        for index in range(N_BUCKETS):
            centre = self.centre(index)
            if abs(centre) > YAW_MAX_DEG:
                continue
            if exclude is not None and abs(centre - exclude) < AWAY_CLEAR_DEG:
                continue
            swept = self.swept_at[index]
            age = math.inf if swept is None else at - swept
            if age > best_age:
                best, best_age = index, age
        if best is None:
            # Every reachable bucket is excluded: look to the far side of the
            # envelope from the person, which is what "away" means.
            side = -1.0 if (exclude or 0.0) >= 0.0 else 1.0
            return side * YAW_MAX_DEG
        return self.centre(best)


@dataclass
class DriverCounts:
    """Counters for `/health`; never state."""

    passed: int = 0
    dropped: int = 0
    synthetic: int = 0
    checkins: int = 0
    changes: int = 0


class GazePolicyDriver:
    """The policy in force, and what it does with each frame and each tick.

    Two calls from the relay, both with the relay's clock:

      * `on_frame(frame, at)` for every perception frame that passed the
        cursor: returns the frame to push, or None to drop it;
      * `tick(at)` once per poll: returns a synthetic frame when one is due.

    Deterministic under an injected `rng`, so a test's sequence is the robot's.
    """

    def __init__(self, policy: Policy = FOLLOW_ANY, *, rng: random.Random | None = None,
                 on_change: Any = None, at: float = 0.0) -> None:
        self.rng = rng or random.Random()
        #: called with `(policy, previous, at)` on every change; the relay's
        #: owner writes the `social.gaze_policy` row from it. Never raises
        #: into the relay (see `set`).
        self.on_change = on_change
        self.counts = DriverCounts()
        self.buckets = Buckets()
        self.policy: Policy = policy
        self.previous: Policy = FOLLOW_ANY
        self.since = float(at)
        self.last_face_at: float | None = None
        self.last_face_yaw: float | None = None
        self.last_face_pitch: float | None = None
        self.last_face_who: str | None = None
        # the synthetic target's state
        self.yaw = 0.0
        self.pitch = 0.0
        self.goal_yaw = 0.0
        self.goal_pitch = 0.0
        self._last_step_at: float | None = None
        self._next_goal_at = float(at)
        self._next_push_at = float(at)
        self._next_checkin_at = self._draw_checkin(float(at))
        self._checkin_until: float | None = None
        self.last_error: str | None = None
        self._enter(policy, float(at))

    # ---- setting the policy ------------------------------------------

    def set(self, policy: Policy, at: float) -> bool:
        """Put `policy` in force. False when it is already the one in force."""
        if policy == self.policy:
            return False
        previous = self.policy
        # A glance or an orient returns to what was in force before it, so a
        # chain of them must not return to one another: the one to return to
        # is the last policy that was not transient.
        if not isinstance(previous, (Glance, Orient)):
            self.previous = previous
        self.policy = policy
        self.since = float(at)
        self.counts.changes += 1
        self._enter(policy, float(at))
        if self.on_change is not None:
            try:
                self.on_change(policy, previous, float(at))
            except Exception as exc:  # noqa: BLE001 - a row never stops the head
                self.last_error = f"on_change: {type(exc).__name__}: {exc}"
        return True

    def _enter(self, policy: Policy, at: float) -> None:
        if isinstance(policy, (Explore, Away)):
            # Start the synthetic target where the head last was, so entering
            # explore from a face is a turn away from the face, not a jump.
            if self.last_face_yaw is not None:
                self.yaw = self.last_face_yaw
                self.pitch = self.last_face_pitch or 0.0
            self._last_step_at = at
            self._next_goal_at = at
            self._next_push_at = at
            self._checkin_until = None
            if isinstance(policy, Explore):
                self._next_checkin_at = self._draw_checkin(at, policy)
        elif isinstance(policy, Orient):
            self.yaw = self.last_face_yaw if self.last_face_yaw is not None else self.yaw
            self.goal_yaw = max(-YAW_MAX_DEG, min(YAW_MAX_DEG, float(policy.yaw_deg)))
            self.goal_pitch = float(policy.pitch_deg)
            self._last_step_at = at
            self._next_push_at = at

    def _resolve_then(self, then: Any) -> Policy:
        return then if then is not None else self.previous

    def _draw_checkin(self, at: float, policy: Any = None) -> float:
        lo, hi = policy.checkin_s if isinstance(policy, Explore) else CHECKIN_S
        return at + self.rng.uniform(lo, hi)

    # ---- the per-frame decision --------------------------------------

    def on_frame(self, frame: Frame, at: float) -> Frame | None:
        """The frame to push for this perception frame, or None to drop it."""
        self._expire(at)
        if is_hold(frame):
            self.counts.passed += 1
            return frame
        if is_face_target(frame):
            self.last_face_at = at
            self.last_face_yaw = float(frame["target"]["yaw_deg"])
            self.last_face_pitch = float(frame["target"]["pitch_deg"])
            self.last_face_who = frame_who(frame)
        policy = self.policy
        who = frame_who(frame) if is_face_target(frame) else self.last_face_who
        passes = False
        if isinstance(policy, Follow):
            passes = policy.who is None or who == policy.who
        elif isinstance(policy, Glance):
            passes = policy.who is None or who == policy.who
        elif isinstance(policy, Explore):
            passes = self._checkin_until is not None and at < self._checkin_until
        elif isinstance(policy, Orient):
            if is_face_target(frame):
                # A face where the sound was: the orient found what it turned
                # for, and the policy it interrupted takes over from here.
                self.set(self._resolve_then(policy.then), at)
                return self.on_frame(frame, at)
        # Away never passes a face: it is exploring away from one.
        if passes:
            self.counts.passed += 1
            return frame
        self.counts.dropped += 1
        return None

    # ---- the per-poll tick -------------------------------------------

    def tick(self, at: float) -> Frame | None:
        """A synthetic target when one is due, else None."""
        self._expire(at)
        policy = self.policy
        if isinstance(policy, Explore):
            if self._checkin_until is not None:
                if at < self._checkin_until:
                    return None
                # The check-in is over: resume from where the face was.
                self._checkin_until = None
                if self.last_face_yaw is not None:
                    self.yaw = self.last_face_yaw
                    self.pitch = self.last_face_pitch or 0.0
                self._next_goal_at = at
            if at >= self._next_checkin_at:
                self._next_checkin_at = self._draw_checkin(at, policy)
                if self._present(at):
                    self._checkin_until = at + float(policy.checkin_dwell_s)
                    self.counts.checkins += 1
                    return None
            return self._explore_step(at, policy.period_s, exclude=None)
        if isinstance(policy, Away):
            exclude = self.last_face_yaw if self.last_face_who == policy.who \
                or policy.who is None else None
            return self._explore_step(at, policy.period_s, exclude=exclude)
        if isinstance(policy, Orient):
            return self._step_and_push(at)
        return None

    def _present(self, at: float) -> bool:
        return self.last_face_at is not None and at - self.last_face_at <= PRESENT_S

    def _explore_step(self, at: float, period: tuple[float, float], *,
                      exclude: float | None) -> Frame | None:
        if at >= self._next_goal_at:
            self.goal_yaw = self.buckets.coldest(at, exclude=exclude)
            self.goal_pitch = self.rng.uniform(*PITCH_RANGE_DEG)
            self._next_goal_at = at + self.rng.uniform(*period)
        return self._step_and_push(at)

    def _step_and_push(self, at: float) -> Frame | None:
        dt = 0.0 if self._last_step_at is None else at - self._last_step_at
        self._last_step_at = at
        rate = (ORIENT_SLEW_DEG_PER_S if isinstance(self.policy, Orient)
                else SLEW_DEG_PER_S)
        self.yaw = slew(self.yaw, self.goal_yaw, dt, rate=rate)
        self.pitch = slew(self.pitch, self.goal_pitch, dt, rate=rate)
        self.buckets.sweep(self.yaw, at)
        if at < self._next_push_at:
            return None
        self._next_push_at = at + SYNTH_PERIOD_S
        self.counts.synthetic += 1
        return synthetic_target(self.yaw, self.pitch, at=at)

    def _expire(self, at: float) -> None:
        """End a `Glance` or an `Orient` whose time is up."""
        policy = self.policy
        if isinstance(policy, Glance) and at - self.since >= float(policy.dwell_s):
            self.set(self._resolve_then(policy.then), at)
        elif isinstance(policy, Orient) and at - self.since >= float(policy.ttl_s):
            self.set(self._resolve_then(policy.then), at)

    # ---- what a reader sees ------------------------------------------

    def snapshot(self, *, at: float) -> dict[str, Any]:
        return {
            **describe(self.policy),
            "since_s": round(max(0.0, at - self.since), 3),
            "checkin": self._checkin_until is not None and at < self._checkin_until,
            "counts": dict(self.counts.__dict__),
            "last_error": self.last_error,
        }


__all__ = [
    "CHECKIN_DWELL_S",
    "CHECKIN_S",
    "EXPLORE_PERIOD_S",
    "FOLLOW_ANY",
    "ORIENT_SLEW_DEG_PER_S",
    "POLICY_ENV",
    "SLEW_DEG_PER_S",
    "SYNTH_PERIOD_S",
    "SYNTH_TTL_MS",
    "YAW_MAX_DEG",
    "Away",
    "Buckets",
    "Explore",
    "Follow",
    "Glance",
    "GazePolicyDriver",
    "Orient",
    "Policy",
    "boot_policy",
    "describe",
    "frame_who",
    "slew",
    "synthetic_target",
]
