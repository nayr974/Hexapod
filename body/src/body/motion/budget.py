"""The head's angular-speed budget: one bound the ASKER cannot reach.

RYAN'S QUESTION, 2026-10-06 01:3xZ, which this module is the answer to

    "why would the head movement and speed not be throttled?"

  It was throttled. The throttle lived entirely in the asker. The brain's
  `gaze_policy.slew()` is the only angular-velocity bound in the system
  (`brain/src/brain/body/gaze_policy.py:363`), it computes from the slew's
  OWN internal idea of where the head is, and `_enter` teleported that idea
  to the last face bearing (`:516`). So the slew was not bypassed -- it was
  lied to about its origin, and a 63 deg step went onto the wire undamped.
  Results 144 measured 91.2 deg/s against a declared 35.0.

  **Nothing downstream caught it.** The body's only velocity bound is the
  per-channel `rate_limit`, 8.0 rad/s = 458 deg/s on head.yaw
  (`channels.py:130`), enforced at `integrator.py` as "max |v|
  post-integration" (`channels.py:61`) -- and it never binds, because on a
  step target the speed is the SPRING's, not the limiter's. A critically
  damped step of amplitude A peaks at A*omega/e with omega ~= 7.4 rad/s, so
  458 deg/s is first reached at ~167 deg of step amplitude, while the body's
  own soft clamp is +-91.67 deg and the largest move ever measured was 92.

  This module is the backstop that makes a lying asker harmless: a bound in
  a place no caller can reach. **It does not replace the brain-side slew**
  (brief 145 item 5) -- `slew()` stays, the teleport fix (fb5ea164) stays.
  Removing either once this exists would move the single point of failure
  rather than remove it.

WHERE IT IS ENFORCED, AND WHY NOT WHERE THE BRIEF SAID

  Brief 145 item 2 says "applied where the command enters the motion
  system, not a retune of the channel". The second half is honoured exactly
  -- `rate_limit` and `stiffness_base` are untouched, this is a new and
  distinct bound beside `rate_limit`. The first half is NOT, and the reason
  is the brief's own item 4:

    "A cap tested per writer is two green tests and an unbounded head. The
    composition is the subject."

  A cap at each writer's entry is a cap in each writer -- the same shape as
  the fault it exists to close, one layer down. Two writers each entering
  inside the cap compose through `ForceBus.weighted_target` into a resolved
  target that moves faster than either: gaze holding -60 deg at weight 1.5
  while an emotion fires at +60 deg and weight 0.5 steps the WEIGHTED target
  by 30 deg in one tick, and neither writer exceeded anything.

  `integrator.step` is the only place in this package that writes `Channel.p`
  or `Channel.v` (verified: no other module in `body/src/` assigns either),
  so the resolved post-integration velocity is the one quantity every writer
  -- the brain's gaze stream, perception's face-follow, the emotion specs,
  `look_at`'s directed turn, and whatever arrives next -- must pass through.
  That is the only site at which "regardless of writer" is a true statement,
  so that is the site.

THE CAP, DERIVED AND NEVER TYPED OUT

  `HEAD_YAW_CAP_DEG_PER_S` is `max(SLEW_DEG_PER_S, ORIENT_SLEW_DEG_PER_S) *
  HEADROOM` and the product is never written down, so the cap follows the two
  declared slews if they move -- and both moved inside four days
  (2026-10-02, Ryan's halving of the idle slew; 2026-10-05).

  The two slews are the BRAIN's constants, spelled again here. That is the
  `MOTION_DETAIL_REQUIRED` discipline, not a copy: the body does not import
  the brain and the brain does not import the body, and
  `test_the_body_and_the_brain_agree_on_the_declared_slews` asserts the two
  spellings equal. A divergence is a failed test, not a silent drift.

THE HEADROOM: THREE MEASURED BOUNDS, ALL THREE PINNED BY TESTS

  A single-value pin goes green on a number nobody can re-derive, so the
  interval is pinned from both sides and the floor that actually SELECTS the
  value is pinned too.

  * **H >= 1.0.** Below it the cap refuses the orients the design intends:
    `ORIENT_TTL_S` is 3.0 s and the reach is +-60 deg, so a 60 deg orient
    takes 60/35 = 1.714 s at the declared slew and arrives; much slower and
    the head is handed back before it gets there.

  * **H >= 1.574 chose 1.75 and NO LONGER BINDS (re-derived 2026-10-09).**
    The fastest CONTINUOUS-target path measured at the body on 2026-10-06 was
    the `curious` emotion spec's yaw pull: **55.10 deg/s**, landing -43.08
    deg, measured as peak |head.yaw v| over 200 ticks of the real integrator
    at 47 Hz. 55.10 / 35.0 = 1.574. A cap below that slowed a shipped
    emotion.

    THAT PATH WAS ALSO A FAULT, and task gazeweights removed it. `curious`'s
    yaw sway carried spec weight 0.8 against a face tracker that suppressed
    itself to 0.75 for any active emotion, so the sway took the head up to
    **55.04 deg off a tracked face** -- Ryan, 2026-10-09: "the robot is not
    tracking my face". `gazefirst.py` now bounds every emotion's pulls on
    head.yaw and head.pitch, and the same measurement re-run reads **17.80
    deg/s**, a floor of 17.80 / 35.0 = **0.509**.

    So from 2026-10-09 the BINDING FLOOR IS FLOOR ONE (the orient's 1.0), and
    the re-derivation was taken over a POPULATION rather than one candidate:
    26 always-alive voices that touch head.yaw (11 specs through
    `EmotionVoice`, the same 11 through `MoodVoice`, `SpeechWobbleVoice` at
    amp 1.0, `BreathingVoice`), 400 ticks each. Top three: `curious` through
    either voice at 17.80 and `SpeechWobbleVoice(amp=1.0)` at 17.46 deg/s;
    everything else under 3.2.

    **H = 1.75 IS DELIBERATELY NOT RETUNED.** Lowering the one bound no
    writer can reach, on a measurement of a path that had just changed, in a
    task about weights, would be the argv-inheritance fault in a constant.
    The interval is now [1.0, 2.606) with nothing selecting inside it; moving
    1.75 is its own decision, with its own measurement and its own outage.

  * **H < 2.606.** At or above it the cap passes tonight's event as the
    LEDGER measured it (91.2 / 35.0 = 2.606) and the budget does nothing.

  **AND A UNIT TRAP IN THAT LAST BOUND, which brief 145 has wrong.** 91.2
  deg/s is an AVERAGE: results 144 derives it as a move's amplitude over its
  `held_s` from the `body.pose` completion row. This cap binds on the
  INSTANTANEOUS post-integration velocity, which for a critically damped
  step is ~1.58x its own average -- tonight's 63 deg step measured
  **144.37 deg/s** instantaneous against the ledger's 91.2. So the
  does-nothing ceiling for an instantaneous cap is 144.37 / 35.0 = 4.125,
  not 2.606. The ledger-derived 2.606 is the TIGHTER of the two and is
  therefore the binding ceiling; both are pinned, because a reader who
  re-derives the bound from the ledger and a reader who re-derives it from
  the integrator must not get two different intervals and no warning.

  1.75 sits inside all three: as of 2026-10-06 it cleared `curious` by 11%
  (61.25 against 55.10 -- and NOTE that 11% is against the ACHIEVED channel
  velocity, the quantity `apply` compares; against the sway's own TARGET rate
  of 2*pi*0.2*0.85 rad/s = 61.200 deg/s the margin was 0.05 deg/s, 0.082%,
  which is coincidence and not clearance, and is also not a number this cap
  ever reads). As of 2026-10-09 it clears the re-derived `curious` by 3.44x.
  It keeps the 35 deg/s orient ramp (measured 33.95 deg/s peak) at 1.80x
  margin and refuses 2026-10-06's instantaneous peak by 2.36x.

  AND THE CLAMP IS NOT THE SAWTOOTH. Measured 2026-10-09 at the real
  integrator on a 60 deg gaze step: unbounded the step peaks at 137.49 deg/s
  with 38.63 deg/s of velocity change in ONE tick; with this cap in force it
  is a flat ramp at 61.3 deg/s with **zero acceleration reversals** and a max
  of 3.05 deg/s per tick, `clamped_moves` 1. A velocity clamp on a critically
  damped step is a constant-rate approach, which is smoother than the step it
  replaced, so "jerky" is not this cap binding -- it is the TARGET stepping,
  and what steps the target is a discontinuous command (a synthetic explore
  waypoint, a re-acquired bearing) or an emotion firing and moving the
  weighted target under it. `gazefirst.py` closes the second of those.

WHAT IT DOES NOT COVER, SAID OUT LOUD

  Two of the body's own voices are FINITE one-shot gestures whose whole
  character is speed, measured on 2026-10-06 at the real integrator:

      LookVoice('left')          125.75 deg/s   (a fixed 40 deg glance)
      ConfusedShakeVoice(a=1.0)  335.43 deg/s   (the "no" shake, 1.8 Hz)

  Both are 2.1x and 5.5x above the ENTIRE interval the headroom may legally
  sit in, so no headroom leaves them as they are. Capping them would not
  slow them, it would delete them: a 1.8 Hz +-20 deg shake needs ~230 deg/s
  to exist at all, and at 61.25 deg/s the head would barely leave centre.
  Brief 145 derives its interval from `follow` alone and never measured
  these two; that is the brief's largest factual gap.

  So they hold a LEASE: `speed_cap_lease` names the channels a voice is
  exempt on, the lease lifts the budget for that channel for exactly the
  ticks the voice is alive, and every lifted tick is COUNTED. The lease is
  not "a writer we trust" -- it is a checkable property: a self-terminating
  gesture with a fixed envelope and a fixed amplitude that the wire cannot
  name. `[LOOK:left]` picks one of five directions; it cannot pick a bearing.

  **THE RESIDUAL, AND IT IS A REAL ONE.** A lease moves the leased paths'
  protection from a speed cap to a START-RATE cap, and the start-rate cap is
  brief 145 item 1, which that brief DEFERS with its own arithmetic (the
  designed cadences allow 19.75 starts/min and the storm ran at 19.3 -- at
  the ceiling, not above it, so a start-rate cap would not have refused
  2026-10-06). A brain storming `[LOOK:left]`/`[LOOK:right]` or `confused`
  would get 125 and 335 deg/s past this budget. That is named here, counted
  as `leased_ticks`, and left for item 1.

  `DirectedTurnVoice` is deliberately NOT leased although it is the fastest
  thing in the system (measured 173.42 deg/s for a 60 deg turn over a 0.5 s
  ramp, 265.90 deg/s for 92 deg): its amplitude IS a bearing the wire names,
  it is driven by `look_at` with `kind != "person"`, and the DoA input behind
  that path has an open sign question (brief 145 item 5c) and rose 35-fold
  in the fifteen minutes before the disarm. It is exactly the storming
  writer this budget exists for. It is capped, and that is a behaviour
  change on a path that has never turned a real head from this package
  (`consumer.py:62`).

WHAT THE COUNTERS MAY SAY, AND WHAT THEY MAY NOT

  CLAUDE.md's privacy rule, and `gaze_policy.describe()`'s own docstring:
  "No bearing of a person goes into the row ... a second copy in the ledger
  is a second place to wipe." **A person's bearing is their position.**

  So every number here is a MAGNITUDE or a REASON and none of them is a
  position: speeds, counts, and the words of the last refusal. No commanded
  goal, no channel position, no origin, no target. Brief 145 item 5a wants
  the commanded goal recorded somewhere and this is NOT that place; doing it
  here would put a bearing on the wire under a health field, which is the
  second copy that docstring refuses.

WHY A BOUND CAP IS NOT A `motion` FAULT (the owner's call, recorded)

  `motion` stays `ok`. It is the one field a reader consults for "is the
  motion system working", and a bound cap means it IS working -- it is
  refusing, which is the thing it was built to do. Reporting `fault` would
  make a correctly functioning backstop indistinguishable from a dead tick,
  which is the three-valued enum's own rule read backwards. The refusals are
  readable as counters; the health flag is not overloaded with them.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .channels import CH_HEAD_YAW, CHANNEL_NAMES

#: The brain's `gaze_policy.SLEW_DEG_PER_S`, spelled again here because the
#: body does not import the brain. HALF `idle.py`'s own 35 deg/s: Ryan's
#: 2026-10-02 ruling on the idle head ("I would half the frequency of
#: movement and speed of movement for these idle motions").
SLEW_DEG_PER_S = 17.5
#: The brain's `gaze_policy.ORIENT_SLEW_DEG_PER_S`. An orient is a REFLEX
#: toward a sound and keeps the body's original 35 deg/s: `ORIENT_TTL_S` is
#: 3.0 s over a +-60 deg reach, so 60 deg takes 1.71 s at 35 and 3.43 s at
#: 17.5 -- the head would be handed back before it arrived.
ORIENT_SLEW_DEG_PER_S = 35.0

#: The judgement inside the interval the module docstring derives. Its three
#: bounds are 1.0, 1.574 and 2.606 and all three are pinned by
#: `tests/body/motion/test_head_speed_budget.py`.
HEADROOM = 1.75

#: deg/s. The product is NEVER typed out, so the cap follows the two declared
#: slews when they move -- and both moved inside four days.
HEAD_YAW_CAP_DEG_PER_S = max(SLEW_DEG_PER_S, ORIENT_SLEW_DEG_PER_S) * HEADROOM
#: rad/s, the integrator's own unit. `Channel.v` is rad/s and nothing here
#: converts anything twice: the degrees above are the derivation's unit and
#: this is the only value `apply` compares against.
HEAD_YAW_CAP_RAD_PER_S = math.radians(HEAD_YAW_CAP_DEG_PER_S)

_DEG = 180.0 / math.pi


@dataclass
class HeadSpeedBudget:
    """The cap, the lease and the refusal counters. One per manager.

    `caps` maps a channel index to its cap in rad/s. Only head.yaw has one:
    it is the quantity Ryan asked about and the only one with a declared
    slew to derive a cap FROM. head.pitch, head.roll and body_yaw are
    deliberately unbudgeted -- there is no declared angular slew for any of
    them anywhere in either package, and a cap invented for a channel
    nobody has measured is a number waiting through a green receipt.

    THREADING. `apply` runs on the 47 Hz tick thread and `detail` on the
    HTTP thread. No lock is taken, deliberately: `apply` is inside the
    integrator's per-channel loop and a lock there is new cost on the hot
    path, while every counter here is a monotonically rising int that the
    tick thread alone writes. A reader can therefore see a dict assembled
    across two bumps, which cannot mislead -- the words are written before
    the count that describes them, so a reason is never newer than its
    counter.
    """

    caps: dict[int, float] = field(
        default_factory=lambda: {CH_HEAD_YAW: HEAD_YAW_CAP_RAD_PER_S}
    )

    #: Ticks on which a budgeted channel was moving at all (|v| > 0). The
    #: DENOMINATOR: `clamped_ticks` without it is a count with no scale.
    moving_ticks: int = 0
    #: Ticks on which the cap BOUND -- |v| was reduced.
    clamped_ticks: int = 0
    #: Rising edges of clamping: one per episode, not one per tick. At 47 Hz
    #: a tick count is not comparable with the moves/h that results 144
    #: measured, and this one is.
    clamped_moves: int = 0
    #: Ticks on which a finite-gesture lease lifted the cap. The lease is
    #: not silent: this is how a reader tells "the cap never bound" from
    #: "the cap was not in force".
    leased_ticks: int = 0
    #: The fastest |v| the cap has ever been ASKED for and refused, deg/s.
    #: A magnitude, and NOT what the head would have reached without the cap:
    #: the cap acts every tick, so the velocity never accumulates to the
    #: unbounded trajectory's peak. 2026-10-06's 63 deg step reads 144.4
    #: deg/s unbounded and ~106.7 here, the single-tick offer against a cap
    #: already holding. Spelled "refused" and not "peak" for that reason --
    #: the label-is-not-the-arithmetic fault family, in a field name.
    peak_refused_deg_per_s: float = 0.0
    #: The last refusal in words. Magnitudes and a channel name; never a
    #: position, a target or an origin.
    last_reason: str | None = None

    #: Whether the previous tick was clamping, for the rising edge. Private.
    _clamping: bool = False

    def apply(self, index: int, v: float, *, leased: bool = False) -> float:
        """Return `v` bounded by this channel's cap, counting what happened.

        Called once per budgeted channel per tick, from `integrator.step`,
        AFTER the channel's own `rate_limit` clamp and BEFORE the position
        integration -- so the bound value is what moves the head, not a
        number reported beside one that did.
        """
        cap = self.caps.get(index)
        if cap is None:
            return v
        speed = abs(v)
        if speed <= 0.0:
            self._clamping = False
            return v
        self.moving_ticks += 1
        if leased:
            self.leased_ticks += 1
            self._clamping = False
            return v
        if speed <= cap:
            self._clamping = False
            return v
        self.clamped_ticks += 1
        if not self._clamping:
            self.clamped_moves += 1
            self._clamping = True
        refused = speed * _DEG
        if refused > self.peak_refused_deg_per_s:
            self.peak_refused_deg_per_s = refused
        name = CHANNEL_NAMES[index] if 0 <= index < len(CHANNEL_NAMES) else str(index)
        self.last_reason = (
            f"{name} {refused:.1f} deg/s over the {cap * _DEG:.2f} deg/s cap"
        )
        return cap if v > 0.0 else -cap

    def detail(self) -> dict[str, object]:
        """The `status.motion_detail` keys, contract 3.10 (2026-10-06).

        Spelled under one `head_speed` object rather than six flat keys so a
        reader sees the cap beside the counts it produced, and so the whole
        budget is one key a brain can test for.
        """
        return {
            "cap_deg_per_s": round(HEAD_YAW_CAP_DEG_PER_S, 2),
            "headroom": HEADROOM,
            "moving_ticks": self.moving_ticks,
            "clamped_ticks": self.clamped_ticks,
            "clamped_moves": self.clamped_moves,
            "leased_ticks": self.leased_ticks,
            "peak_refused_deg_per_s": round(self.peak_refused_deg_per_s, 1),
            "last_reason": self.last_reason,
        }


__all__ = [
    "HEADROOM",
    "HEAD_YAW_CAP_DEG_PER_S",
    "HEAD_YAW_CAP_RAD_PER_S",
    "ORIENT_SLEW_DEG_PER_S",
    "SLEW_DEG_PER_S",
    "HeadSpeedBudget",
]
