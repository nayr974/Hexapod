"""Idle glances, explore buckets, and what `rest` does NOT suppress.

TASK 38 D.7. `docs/rules/body-motion.md` sections 10 and 11. "As today,
until Phase 6's spatial model" -- so the rules are carried and the numbers
are carried, and what is re-derived is marked.

THE GLANCE IS THE BODY'S, THE CHOICE OF WHERE IS NOT

  Rules section 10 splits it: the glance shape and its cadence are the Pi's
  (`audio_coordinator.py` driving `camera_worker`'s refresh slot), and the
  choice of WHERE to glance is perception's
  (`service/app/room_model.py:refresh_target`, served at
  `/attention/refresh_target`). That split survives into the shell unchanged.
  `GlanceDriver` below is the first half. `ExploreBuckets` is the second
  half's SELECTOR, carried here because it is pure selection over an injected
  snapshot -- the same property rules 19.8 records for `wide_attention.py`,
  "liftable verbatim" -- so Phase 6's spatial model has something to replace
  rather than something to reinvent.

  Default OFF, as today: `IDLE_REFRESH_ENABLED` is false in the old app's
  `config.py:490` and is marked "NEEDS LIVE VALIDATION when enabled". The
  shell ships it off for the same reason and the flag is named in the same
  words.

THE TRAP IN THE SELECTOR, MADE IMPOSSIBLE (the D.1 pattern)

  `room_model.py:1506-1509`, quoted in full because the reasoning generalises
  further than the code does:

    "Must restrict to in-envelope buckets: the out-of-envelope ones never get
     swept (the head can't reach them on a short glance), so they'd stay at
     0.0 and always win the min() -- pinning explore to the envelope edge
     forever instead of sweeping the interior. (review C1, 2026-06-18)"

  **"Never updated" sorts as "coldest" in any staleness scheme, so an
  unreachable item wins for ever.** Any least-recently-X selector needs a
  reachability filter. So:

    * `ExploreBuckets.coldest` takes `yaw_max_rad` KEYWORD-ONLY WITH NO
      DEFAULT. There is no way to ask for the coldest bucket without saying
      what the head can reach, so the filter cannot be forgotten;
    * the unfiltered form is written out as a subclass in the tests
      (`UnreachableAwareBuckets` -> `PinsToTheEdgeBuckets`), which fails and
      then DEMONSTRATES the pin: two hundred glances, every one to the same
      out-of-envelope bucket, the interior never swept.

THE `rest` EXCEPTION, WHICH IS THE POINT AND NOT A FOOTNOTE

  Rules section 11: of the fifteen voices, `RestingVoice.SUPPRESS_TARGETS`
  holds EIGHT. The other seven are absent, and no comment in the source says
  why. What that means, spelled out because it is the design:

    the sleeping robot still FEELS      `EmotionVoice`, `MoodVoice` keep
                                        their pose and their modulation
    still BREATHES                      `BreathingVoice` is not suppressed;
                                        it is RE-SHAPED by depth (slower,
                                        deeper, antennas still -- "hanging
                                        antennas don't wag")
    still STARTLES                      `SurprisedImpulseVoice` and
                                        `ConfusedShakeVoice` fire at full
                                        strength
    still PARKS on shutdown             `ParkVoice`, which suppresses
                                        `RestingVoice` -- park wins over rest

  Only the ATTENDING voices fade. Rules 11's port note: "That is the right
  division and it should be a test, because it is currently an omission from
  a tuple." `REST_SUPPRESSED` and `REST_EXEMPT` below are that tuple written
  as a partition, and `test_the_rest_partition_is_exhaustive_over_every_
  registered_voice` fails the day a voice is added to neither side. The old
  app cannot fail that way; it silently exempts.

WHICH SENSE OF "rest DOES NOT SUPPRESS FACE-FOLLOWING" THIS SLICE MEANS

  Rules 11 asks the question and leaves it to slice 2: "On the RRRobot code,
  'not face-following' is true only in the boolean sense -- the boolean does
  not gate face-following, but the *depth* fades `AttentionVoice` to zero at
  depth 1. Slice 2's `rest` consumer must decide which of the two it means,
  and say so."

  DECIDED: the contract's sentence is the BOOLEAN sense, and both halves of
  the code are carried unchanged.

    * the `resting` boolean gates two behaviours OUTRIGHT -- sound-seeking
      head turns (slice 3's, recorded here and not implemented) and idle
      glances (`GlanceDriver.may_glance` below). Neither is face-following;
    * the continuous `depth` fades the eight attending voices by
      `max(0, 1 - depth)`, which is the doze ITSELF and not a suppression of
      the gaze frame. At depth 0.4 the robot still follows a face, lazily,
      which is what "drowsy" means. At depth 1.0 it is asleep.

  The contract's sentence exists to separate `rest` from `gaze.hold` ("That
  is `gaze.hold`'s job"), and that separation is exactly the boolean one: a
  hold is a COMMAND that pins a pose and silences the tracker; rest is a
  STATE with a gradient. Reading the sentence as "the depth must not fade
  gaze either" would delete the doze.

  THE INTERACTION THIS LEAVES, FOUND BY WRITING THE ABOVE DOWN AND MEASURED
  RATHER THAN INFERRED. `gaze.hold` is delivered through `AttentionVoice`,
  and `AttentionVoice` is in `REST_SUPPRESSED`. So a hold commanded while
  the body is at depth 1.0 fades with the doze: the head does not hold.
  `test_a_hold_at_full_rest_depth_fades_with_the_doze` drives it and asserts
  the number, so the behaviour is recorded rather than assumed either way.

  It is left as the code does it, for two reasons and neither is inertia.
  (1) The case is slice 3's: `gaze.hold` exists for the recorder (task 31
  C.3), and the brain wakes the body before a take -- `rest`'s wake path
  lifts depth first, so depth is not 1.0 at the moment a hold is asked for.
  (2) Making a hold outrank the doze means editing `RestingVoice`, which is
  D.1-lifted code with 163 tests against it, to serve a case that cannot be
  exercised on this box. UNTESTED UNTIL SLICE 3, recorded here and in the
  results, which is the rule CLAUDE.md states for exactly this.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Section 10's constants. Every one carried; the port note says which would be
# re-derived on a body that can turn 360 degrees, and none of them is.
# ---------------------------------------------------------------------------

#: `config.py:490`. Default OFF, and marked "NEEDS LIVE VALIDATION when
#: enabled" in the source. Carried as a default and as a warning.
IDLE_REFRESH_ENABLED = False

#: `config.py:495-497`. ZERO glances within the holdoff of the last turn, then
#: the allowance ramps 0 -> 1 over the ramp. "mid-conversation pauses no
#: longer send the gaze wandering off to objects."
REFRESH_HOLDOFF_S = 60.0
REFRESH_RAMP_S = 240.0
#: Each period's tick fires with the allowance as its PROBABILITY, never as a
#: gate. Rules 10: "recovery from an interaction is a *ramp with a
#: probability*, not a step. A step makes every conversational pause look like
#: abandonment."
REFRESH_PERIOD_S = 18.0

#: `config.py:499`, `audio_coordinator.py:647`. The hard cap on time spent off
#: a person, and the multiplier when the mic gate keys on seeing a face.
OFF_PERSON_MAX_S = 6.0
OFF_PERSON_REQUIRE_FACE_MUL = 0.6

#: `audio_coordinator.py:680-699`. The dwell at the glance target.
GLANCE_DWELL_S = 2.0

#: `config.py:503`. The glance SLEWS, it does not spring: the commanded yaw
#: moves at most this per second, with dt clamped, and the spring smooths on
#: top. "a position spring's peak velocity scales with the error, so a distant
#: target snaps. A slew limit on the *target* is the fix, and it composes with
#: the spring."
REFRESH_SLEW_DEG_PER_S = 35.0
REFRESH_SLEW_DT_MAX_S = 0.2

#: `config.py:504`. The glance's pull weight -- its commitment. It outranks
#: idle scan and loses to a commanded turn, which is the layering.
REFRESH_WEIGHT = 0.85

#: `config.py:505-507`. Entry needs a face seen this recently, OR this much
#: idle time (IDLE-LONG, which widens the target set).
IDLE_PRESENT_FACE_S = 10.0
IDLE_RELAX_S = 120.0

#: `room_model.py:96-99`. Twelve buckets over 120 degrees EACH SIDE -- 240
#: total, 20 degrees a bucket. Re-derive on a body that can turn 360.
N_EXPLORE_BUCKETS = 12
EXPLORE_RANGE_RAD = math.radians(120.0)

#: `room_model.py:95`. What the head can reach on a short glance. The
#: reachability filter's argument, and the reason `coldest` demands it.
REFRESH_YAW_MAX_RAD = math.radians(60.0)

#: `room_model.py:90-91`. How often a thing is re-checked -- DECOUPLED from
#: how long it is remembered, which is a different number in a different file.
#: "collapsing them is a bug waiting."
REVERIFY_HORIZON_OBJECT_S = 120.0
REVERIFY_HORIZON_PERSON_S = 30.0

# ---------------------------------------------------------------------------
# Section 11's partition. Written as two tuples that must cover every voice.
# ---------------------------------------------------------------------------

#: `voices.py:591-595`. The eight the doze fades, each min-merged to
#: `factor = max(0, 1 - depth)`. Spelled here so the partition below can be
#: checked against the REAL `RestingVoice.SUPPRESS_TARGETS` rather than
#: against itself -- `test_the_rest_suppression_list_is_the_voices_own`.
REST_SUPPRESSED: tuple[str, ...] = (
    "AttentionVoice",
    "MotionReactionVoice",
    "ListeningVoice",
    "ProcessingVoice",
    "LookVoice",
    "NodVoice",
    "DirectedTurnVoice",
    "SpeechWobbleVoice",
    #: TASK 134 ITEM 1: moved here from `REST_EXEMPT` on Ryan's word
    #: (RYAN-DECISIONS 34, 2026-10-02): "I'd rather the robot be totally silent
    #: while sleeping and if there is any sleeping effect it should be removed."
    #: It carried the head bob AND the antenna sway, and at 0.300 sends/s on a
    #: resting robot it was the only thing still moving.
    "BreathingVoice",
)

#: The SIX the doze does not fade, with what each one means for a sleeping
#: robot. This is the exception, and it is the point.
#:
#: IT WAS SEVEN UNTIL TASK 134. `BreathingVoice` was exempt -- "she still
#: breathes", re-shaped rather than silenced -- and that was the design until
#: Ryan heard it: "I'd rather the robot be totally silent while sleeping and if
#: there is any sleeping effect it should be removed" (RYAN-DECISIONS 34,
#: 2026-10-02). The sentence below it was written about a robot nobody had
#: listened to at rest for ninety seconds; 0.300 sends/s is what it cost.
REST_EXEMPT: dict[str, str] = {
    "EmotionVoice": "she still feels: emotion keeps its pose and its modulation",
    "MoodVoice": "she still feels: ambient mood keeps colouring the body",
    "ConfusedShakeVoice": "she still startles, at full strength",
    "SurprisedImpulseVoice": "she still startles, at full strength",
    "ParkVoice": "she still parks on shutdown -- and park suppresses REST, "
                 "not the other way round",
    "RestingVoice": "the doze itself",
}


def rest_factor(depth: float) -> float:
    """`max(0, 1 - depth)`, the gradient every suppressed voice is merged to.

    Carried as a function rather than inlined so the GRADIENT is the thing
    with a name: "suppression scales with depth rather than switching. That is
    what makes 'drowsy' a state and not a mode."
    """
    return max(0.0, 1.0 - float(depth))


def refresh_allowance(idle_s: float, *, holdoff_s: float, ramp_s: float) -> float:
    """`audio_coordinator.py:592-600`. Zero, then a linear ramp, never a step.

    "ZERO glances within HOLDOFF of the last turn ... then the allowance ramps
    0->1 over RAMP so the glance cadence recovers gradually -- full look-around
    only once the room has been conversationally quiet for HOLDOFF+RAMP
    (default 60s + 240s = 5 min)."
    """
    if idle_s <= holdoff_s:
        return 0.0
    if ramp_s <= 0.0:
        return 1.0
    return min(1.0, (idle_s - holdoff_s) / ramp_s)


def off_person_cap_s(*, require_face: bool) -> float:
    """The hard cap on looking away, tightened when the mic gate needs a face.

    Rules 10 carries this as a WARNING and not only as a number: "looking away
    has a *hearing* cost when the mic gate keys on seeing a face. Slice 3 owns
    the gate; slice 2 owns the looking away." So the coupling is spelled on
    this side now, before the gate that depends on it exists.
    """
    cap = OFF_PERSON_MAX_S
    return cap * OFF_PERSON_REQUIRE_FACE_MUL if require_face else cap


def slew_toward(current_rad: float, target_rad: float, dt_s: float) -> float:
    """Move the commanded yaw at most `REFRESH_SLEW_DEG_PER_S` per second.

    `dt_s` is clamped at `REFRESH_SLEW_DT_MAX_S`, carried: a long stall must
    not turn into one huge step, which is the snap the slew exists to stop.
    """
    step = math.radians(REFRESH_SLEW_DEG_PER_S) * min(
        max(0.0, dt_s), REFRESH_SLEW_DT_MAX_S
    )
    delta = target_rad - current_rad
    if abs(delta) <= step:
        return target_rad
    return current_rad + math.copysign(step, delta)


# ---------------------------------------------------------------------------
# The explore buckets: pure selection over an injected snapshot.
# ---------------------------------------------------------------------------

@dataclass
class Entity:
    """One remembered thing with a bearing. Perception's row, as this needs it."""

    key: str
    bearing_rad: float
    last_seen_age_s: float
    #: `"person"` or anything else, which is an object for horizon purposes.
    kind: str = "object"

    def horizon_s(self) -> float:
        return (
            REVERIFY_HORIZON_PERSON_S
            if self.kind == "person"
            else REVERIFY_HORIZON_OBJECT_S
        )

    def staleness(self) -> float:
        """`age / horizon`. Overdue at >= 1.0. Decoupled from the memory TTL."""
        horizon = self.horizon_s()
        return 0.0 if horizon <= 0.0 else self.last_seen_age_s / horizon


class ExploreBuckets:
    """`room_model.py:96-99`, `1247-1264`, `1461-1517`, as a pure selector.

    Twelve azimuth buckets over the reach envelope; `sweep` stamps the one the
    camera currently covers; `coldest` returns the longest un-swept REACHABLE
    one. See the module docstring for why `yaw_max_rad` has no default.
    """

    def __init__(
        self,
        *,
        n_buckets: int = N_EXPLORE_BUCKETS,
        range_rad: float = EXPLORE_RANGE_RAD,
    ) -> None:
        self.n_buckets = int(n_buckets)
        self.range_rad = float(range_rad)
        #: Seconds-since-swept, one per bucket. `None` means never swept,
        #: which is what sorts as coldest and is the whole hazard.
        self.swept_at: list[float | None] = [None] * self.n_buckets

    def centre_rad(self, index: int) -> float:
        """The bucket's centre azimuth. Buckets span `-range .. +range`."""
        width = (2.0 * self.range_rad) / self.n_buckets
        return -self.range_rad + width * (index + 0.5)

    def index_for(self, yaw_rad: float) -> int | None:
        """Which bucket covers this azimuth, or `None` outside the envelope."""
        if abs(yaw_rad) > self.range_rad:
            return None
        width = (2.0 * self.range_rad) / self.n_buckets
        index = int((yaw_rad + self.range_rad) // width)
        return min(self.n_buckets - 1, max(0, index))

    def sweep(self, camera_yaw_rad: float, now_s: float) -> int | None:
        """`set_camera_pose` stamping the bucket the camera currently covers."""
        index = self.index_for(camera_yaw_rad)
        if index is not None:
            self.swept_at[index] = now_s
        return index

    def coldest(self, now_s: float, *, yaw_max_rad: float) -> int | None:
        """The longest un-swept bucket the head can REACH.

        `yaw_max_rad` is keyword-only and has no default on purpose: see the
        module docstring. A caller that does not know the envelope must say
        so rather than get an answer that pins the head to the edge for ever.
        """
        best_index: int | None = None
        best_age = -1.0
        for index in range(self.n_buckets):
            if abs(self.centre_rad(index)) > yaw_max_rad:
                continue
            swept = self.swept_at[index]
            age = float("inf") if swept is None else now_s - swept
            if age > best_age:
                best_age, best_index = age, index
        return best_index

    def refresh_target_rad(
        self,
        entities: list[Entity],
        now_s: float,
        *,
        yaw_max_rad: float,
    ) -> float | None:
        """`room_model.py:1461-1517`: most overdue entity, else coldest bucket.

        "Staleness is DECOUPLED from the memory TTL ... Off-camera = last_seen
        older than the in-view grace; only entities WITH a bearing are
        eligible. Pure-read." People break ties ahead of objects, which is why
        the sort key carries the kind and not only the number.

        Only entities inside the envelope compete, for the same reason the
        buckets are filtered: an overdue thing the head cannot turn to would
        win every selection and be re-checked never.
        """
        reachable = [e for e in entities if abs(e.bearing_rad) <= yaw_max_rad]
        overdue = [e for e in reachable if e.staleness() >= 1.0]
        if overdue:
            overdue.sort(key=lambda e: (-e.staleness(), e.kind != "person", e.key))
            return overdue[0].bearing_rad
        index = self.coldest(now_s, yaw_max_rad=yaw_max_rad)
        return None if index is None else self.centre_rad(index)


# ---------------------------------------------------------------------------
# The glance driver: the shape, the cadence, and the mutual exclusion.
# ---------------------------------------------------------------------------

@dataclass
class GlanceState:
    """What a glance is, while it is in flight."""

    active: bool = False
    #: `camera_worker.py:628-631`: re-entering re-aims but keeps the slew
    #: continuous, so the applied yaw carries over rather than restarting.
    applied_yaw_rad: float = 0.0
    target_yaw_rad: float = 0.0
    returning: bool = False
    started_at_s: float = 0.0


@dataclass
class GlanceCounts:
    fired: int = 0
    skipped_resting: int = 0
    skipped_listening_hold: int = 0
    skipped_no_recent_face: int = 0
    skipped_allowance: int = 0
    preempted: int = 0
    exits: int = 0
    reasons: list[str] = field(default_factory=list)


class GlanceDriver:
    """Rules section 10's first half: when to glance, and the glance's shape.

    Pure except for an injected `random` and clock. The SHAPE is
    `enter -> dwell -> return -> settle -> exit`, "all within the off-person
    cap", and the exit is unconditional -- `audio_coordinator.py:680-699` puts
    it in a `finally` and the reason is the rule: **a glance that cannot fail
    to hand the attention slot back**. Here that is `run_once`'s `finally`.

    `attention` is whatever owns the attention slot -- the object with
    `enter_refresh(yaw) / return_refresh() / exit_refresh()`. Over v2 that is
    nothing yet: the shell's gaze slot is `GazeConsumer` and the refresh
    source is not wired in slice 2 because the flag is off. The seam is here,
    typed loosely, so Phase 6 has one place to attach and so the cadence rules
    are carried with their reasons rather than rediscovered.
    """

    def __init__(
        self,
        attention: Any = None,
        *,
        enabled: bool = IDLE_REFRESH_ENABLED,
        rng: Any = None,
        require_face: bool = False,
    ) -> None:
        self.attention = attention
        self.enabled = bool(enabled)
        self.require_face = bool(require_face)
        self._rng = rng
        self.state = GlanceState()
        self.counts = GlanceCounts()
        #: `audio_coordinator.py:602-614`. Stamped when the user speaks or the
        #: robot replies: "the robot is (or just was) ENGAGED, not idle."
        self.last_interaction_s = 0.0
        self.resting = False
        #: `audio_coordinator.py:665-668`. The listening hold owns the refresh
        #: slot. Two features that both own the gaze slot must exclude each
        #: other BY A FLAG, "not by their timing constants happening not to
        #: overlap" -- which is the rule, and it is why this is a field.
        self.listening_hold = False

    def mark_interaction(self, now_s: float) -> None:
        """Voice pre-empts a glance: stamp the idle clock, hand the slot back."""
        self.last_interaction_s = now_s
        if self.state.active:
            self.counts.preempted += 1
            self.exit(now_s)

    def may_glance(
        self,
        now_s: float,
        *,
        last_face_s: float | None,
        idle_s: float,
    ) -> bool:
        """Every entry condition, each counted so a refusal is readable.

        A `False` here that nobody can explain is the fault this project keeps
        finding, so every branch increments a named counter instead of just
        returning.
        """
        if not self.enabled:
            return False
        if self.resting:
            # "dozing -- no worldview glances (the RestingVoice suppression is
            # the pose guarantee; this skips the churn too)."
            self.counts.skipped_resting += 1
            return False
        if self.listening_hold:
            self.counts.skipped_listening_hold += 1
            return False
        recent_face = last_face_s is not None and last_face_s <= IDLE_PRESENT_FACE_S
        if not recent_face and idle_s < IDLE_RELAX_S:
            self.counts.skipped_no_recent_face += 1
            return False
        allowance = refresh_allowance(
            now_s - self.last_interaction_s,
            holdoff_s=REFRESH_HOLDOFF_S,
            ramp_s=REFRESH_RAMP_S,
        )
        draw = 1.0 if self._rng is None else self._rng.random()
        if draw >= allowance:
            self.counts.skipped_allowance += 1
            return False
        return True

    # -- the shape ----------------------------------------------------------

    def enter(self, yaw_rad: float, now_s: float) -> None:
        """Take the slot. Re-entering re-aims but keeps the slew continuous."""
        if not self.state.active:
            self.state.applied_yaw_rad = 0.0
            self.state.started_at_s = now_s
            self.state.active = True
            self.counts.fired += 1
        self.state.target_yaw_rad = yaw_rad
        self.state.returning = False
        call = getattr(self.attention, "enter_refresh", None)
        if callable(call):
            call(yaw_rad)

    def advance(self, dt_s: float) -> float:
        """One tick of the slew. Returns the commanded HEAD yaw.

        HEAD ONLY, body left where it is: rules 10's row is explicit, and the
        reason carries even though the number does not -- "a partial head turn
        still brings the target into the wide camera FOV to re-detect it".
        The caller subtracts the current body yaw; `body_yaw` on the refresh
        target stays `None`, which is "no opinion".
        """
        target = 0.0 if self.state.returning else self.state.target_yaw_rad
        self.state.applied_yaw_rad = slew_toward(
            self.state.applied_yaw_rad, target, dt_s
        )
        return self.state.applied_yaw_rad

    def begin_return(self) -> None:
        self.state.returning = True
        call = getattr(self.attention, "return_refresh", None)
        if callable(call):
            call()

    def exit(self, now_s: float) -> None:
        """Hand the slot back and RE-ARM THE ACQUIRE RAMP. Idempotent.

        `camera_worker.py:638-642` clears `_face_acquire_time` here: "Ease
        re-entry so the hand-back doesn't snap (mirrors the scan->face acquire
        stamp)." So the seam calls `exit_refresh()` and the gaze consumer's
        next target ramps, which is `GazeConsumer`'s acquire branch.
        """
        if not self.state.active:
            return
        self.state.active = False
        self.state.returning = False
        self.counts.exits += 1
        call = getattr(self.attention, "exit_refresh", None)
        if callable(call):
            call()

    def run_once(self, yaw_rad: float, now_s: float, sleep: Any) -> None:
        """`enter -> dwell -> return -> settle -> exit`, exit in a `finally`.

        `sleep` is injected so a test runs the whole shape in no time at all
        and so nothing here blocks a tick thread. The two sleeps are the
        source's arithmetic, carried:

            dwell  = min(GLANCE_DWELL_S, off_person_max * 0.5)
            settle = max(0.5, off_person_max - GLANCE_DWELL_S)
        """
        cap = off_person_cap_s(require_face=self.require_face)
        dwell = min(GLANCE_DWELL_S, cap * 0.5)
        settle = max(0.5, cap - GLANCE_DWELL_S)
        try:
            self.enter(yaw_rad, now_s)
            sleep(dwell)
            self.begin_return()
            sleep(settle)
        finally:
            # The `finally` IS the rule. A glance that raised half way through
            # must still hand the attention slot back; the alternative is a
            # head parked on a bookshelf until the process restarts.
            self.exit(now_s)

    def snapshot(self) -> dict[str, Any]:
        counts = self.counts
        return {
            "enabled": self.enabled,
            "active": self.state.active,
            "resting": self.resting,
            "listening_hold": self.listening_hold,
            "fired": counts.fired,
            "exits": counts.exits,
            "preempted": counts.preempted,
            "skipped": {
                "resting": counts.skipped_resting,
                "listening_hold": counts.skipped_listening_hold,
                "no_recent_face": counts.skipped_no_recent_face,
                "allowance": counts.skipped_allowance,
            },
        }


__all__ = [
    "EXPLORE_RANGE_RAD",
    "GLANCE_DWELL_S",
    "IDLE_PRESENT_FACE_S",
    "IDLE_RELAX_S",
    "IDLE_REFRESH_ENABLED",
    "N_EXPLORE_BUCKETS",
    "OFF_PERSON_MAX_S",
    "OFF_PERSON_REQUIRE_FACE_MUL",
    "REFRESH_HOLDOFF_S",
    "REFRESH_PERIOD_S",
    "REFRESH_RAMP_S",
    "REFRESH_SLEW_DEG_PER_S",
    "REFRESH_SLEW_DT_MAX_S",
    "REFRESH_WEIGHT",
    "REFRESH_YAW_MAX_RAD",
    "REST_EXEMPT",
    "REST_SUPPRESSED",
    "REVERIFY_HORIZON_OBJECT_S",
    "REVERIFY_HORIZON_PERSON_S",
    "Entity",
    "ExploreBuckets",
    "GlanceCounts",
    "GlanceDriver",
    "GlanceState",
    "off_person_cap_s",
    "refresh_allowance",
    "rest_factor",
    "slew_toward",
]
