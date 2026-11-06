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

  * **H >= 1.574, and this is the bound that chose 1.75.** The fastest
    CONTINUOUS-target path measured at the body on 2026-10-06 is the
    `curious` emotion spec's yaw pull: **55.10 deg/s**, landing -43.08 deg,
    measured as peak |head.yaw v| over 200 ticks of the real integrator at
    47 Hz. 55.10 / 35.0 = 1.574. A cap below that slows a shipped emotion.
    BRIEF 377 (decision 146, body 0.8.15) REMOVED THAT PULL: no emotion
    pulls head.yaw any more, so no shipped emotion is on this floor today
    and the bound is kept as the reason 1.75 was chosen, not as a live
    constraint. The headroom is NOT re-chosen here; that is not 377's.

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

  1.75 sits inside all three: it clears `curious` by 11%, keeps the 35 deg/s
  orient ramp (measured 33.95 deg/s peak) at 1.80x margin, and refuses
  tonight's instantaneous peak by 2.36x.

AND THE ANTENNAS, 2026-10-30 (TASK 319, RYAN'S DECISION 126)

  His words, in his own session: "when the robot does it's bid for attention,
  it's antennas move very fast and don't seem to adhere to the speed limit we
  put in". They did not, and the reason is the one the first paragraph above
  gives one channel over: `caps` named head.yaw alone, and the antennas' only
  velocity bound was `channels.py`'s `rate_limit` of 7.5 rad/s = 430 deg/s,
  which never binds because a spring step's peak is the SPRING's and not the
  limiter's. So every antenna writer was unbounded IN EFFECT. Measured at the
  real integrator at 47 Hz in this worktree, peak |v| over 200 ticks:

      EmotionVoice 'excited'       429.72 deg/s   (a 3 Hz +-2.0 rad pull)
      a 3.0 rad antenna step       316.28 deg/s
      EmotionVoice 'surprised'     231.12 deg/s
      EmotionVoice 'sad'           220.83 deg/s
      SurprisedImpulseVoice        286.48 deg/s   (the +-5.0 rad/s impulse)
      EmotionVoice 'happy'         173.28 deg/s
      EmotionVoice 'angry'         149.95 deg/s
      ConfusedShakeVoice           134.87 deg/s   (the wag)
      EmotionVoice 'curious' 1.0    84.04 deg/s
      BreathingVoice (the sway)      16.74 deg/s

  **AND THE BID'S OWN RUNG, WHICH BRIEF 319 HAS WRONG AND WHICH IS WORTH
  WRITING DOWN.** The brief names rung 1 (`bid.initiate`, `emotion curious
  0.2`) as the unbounded writer. It is not over the cap: measured here,
  `curious` at 0.2 peaks at **32.55 deg/s** on ant_left and 12.99 on
  ant_right, and rung 2's `curious` 0.4 at 50.04 / 20.41 -- all four under
  61.25. The bid rung that DOES exceed is rung 3, the valence rung
  (`bid.valence_tag`, intensity <= `RUNG3_MAX_INTENSITY` 0.4): `happy` 0.4
  peaks at **71.35 deg/s** and `sad` 0.4 at **177.39** on both antennas. So
  the complaint is real and the cap is the answer; the writer the brief names
  is not the one that was over it, and a reader who takes rung 1 for the cause
  will re-derive a cap from 32.55 deg/s.

  ONE CAP, NOT TWO. `ANTENNA_CAP_DEG_PER_S` is `HEAD_YAW_CAP_DEG_PER_S` --
  assigned, not retyped -- because what Ryan put in is one speed limit and
  this is it. A second number for the antennas is HIS to set; the constant's
  own comment says so, and until he sets one the two cannot drift.

  WHAT THE CAP COSTS, BECAUSE IT IS NOT NOTHING. At 61.25 deg/s = 1.069 rad/s
  an antenna travels 0.178 rad in a 3 Hz half-period, so `excited`'s +-2.0 rad
  3 Hz oscillation and `happy`'s 1.2 Hz one are flattened to a fraction of
  their commanded amplitude, and `sad`'s droop and `surprised`'s held pose
  arrive about 3x slower rather than smaller (a static pull keeps pulling, so
  a capped step still lands -- it ramps instead of snapping). That is the
  trade the one speed limit buys, it is visible in the robot, and it is the
  first thing to show him.

WHAT IT DOES NOT COVER, SAID OUT LOUD

  Two of the body's own voices are FINITE one-shot gestures whose whole
  character is speed, measured on 2026-10-06 at the real integrator:

      LookVoice('left')          125.75 deg/s   (a fixed 40 deg glance)
      ConfusedShakeVoice(a=1.0)  335.43 deg/s   (the "no" shake, 1.8 Hz)
                                 329.83 deg/s since brief 377 phased the
                                 yaw so the shake's mean is the gaze target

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

  THE SAME TWO-WAY TEST, APPLIED TO THE ANTENNAS (319). Two antenna paths are
  finite gestures whose whole character is speed, and they hold a lease on
  `CH_ANT_LEFT`/`CH_ANT_RIGHT`: `ConfusedShakeVoice`'s wag (134.87 deg/s,
  1.25 Hz, 1.11 s, phased off `t_start`) and `SurprisedImpulseVoice`'s
  +-5.0 rad/s impulse (286.48 deg/s), which lives for exactly ONE tick and
  therefore leases exactly one. Everything else on those two channels is a
  CONTINUOUS target -- the emotion specs' static and oscillating pulls, the
  `alive` sway, the perked-antenna twitch, the doze droop -- and the cap is
  for them. The residual the one-tick lease leaves is small and real: the
  jolt's kick goes out at full speed on its firing tick and is capped from
  the next, so the throw ramps instead of snapping. It is counted as
  `leased_ticks` like the head's.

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

  AND SINCE 319 EVERY COUNTER IS ALSO KEPT PER CHANNEL, under `per_channel`
  in `detail()`, because with three capped channels a single `clamped_ticks`
  cannot answer the question Ryan's report asks -- "are the ANTENNAS inside
  the limit" -- and an aggregate that cannot be split reads as an answer about
  whichever channel the reader had in mind. The flat counters stay and are the
  sum, so every existing reader (`health.detail()`, the `status` frame,
  `brain/body/telemetry.py:head_speed_counters`) is unchanged. `per_channel`
  is a BODY-side key: `HEAD_SPEED_KEYS` does not name it, so it is read at the
  body's own `/status` and does not reach `/health` until a brain-side brief
  adds it there. Each channel carries its own `cap_deg_per_s` as well as its
  counts, so the day a second antenna number exists the surface already says
  which channel is held to what.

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

from .channels import CH_ANT_LEFT, CH_ANT_RIGHT, CH_HEAD_YAW, CHANNEL_NAMES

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

#: deg/s, THE ANTENNAS' BOUND -- TASK 319, Ryan's decision 126. ASSIGNED from
#: the head's and not derived again, so the two cannot drift and there is
#: exactly ONE speed limit in this module: "the speed limit we put in" is one
#: number, and his report is that the antennas do not obey it.
#:
#: **A SECOND NUMBER IS HIS TO SET.** If the antennas should be allowed to move
#: faster than the head -- they are light, they carry no camera and no bearing,
#: and `excited`'s 3 Hz wag is flattened at 61.25 deg/s (the module docstring
#: has the arithmetic) -- that is a judgement about how the robot should look,
#: which is his and not a derivation. Replace this line with its own
#: `max(...) * ANTENNA_HEADROOM` the day he gives a number; until then the
#: equality is the design and `test_the_antenna_cap_is_the_head_s_by_construction`
#: holds it.
ANTENNA_CAP_DEG_PER_S = HEAD_YAW_CAP_DEG_PER_S
#: rad/s, the integrator's own unit. Same one-conversion rule as the head's.
ANTENNA_CAP_RAD_PER_S = math.radians(ANTENNA_CAP_DEG_PER_S)

_DEG = 180.0 / math.pi


@dataclass
class _ChannelBudget:
    """One capped channel's own counters and its own rising-edge state.

    The rising edge is the reason this type exists rather than a dict of ints:
    with three channels sharing one `_clamping` flag, head.yaw clamping on a
    tick would clear the antennas' edge state inside the same tick and
    `clamped_moves` would count interleavings instead of episodes. One flag
    per channel is the only spelling in which "one per episode" is true of
    each of them.
    """

    moving_ticks: int = 0
    clamped_ticks: int = 0
    clamped_moves: int = 0
    leased_ticks: int = 0
    peak_refused_deg_per_s: float = 0.0
    #: Whether the previous tick was clamping THIS channel. Private.
    clamping: bool = False


@dataclass
class HeadSpeedBudget:
    """The cap, the lease and the refusal counters. One per manager.

    `caps` maps a channel index to its cap in rad/s. THREE channels have one
    since task 319: head.yaw, which is the quantity Ryan asked about in 2026-
    10-06 and the only one with a declared slew to derive a cap FROM, and
    ant_left / ant_right, which are the quantity he asked about on 2026-10-30
    ("its antennas move very fast and don't seem to adhere to the speed limit
    we put in", decision 126) and are held to the SAME number by construction.

    head.pitch, head.roll, body_yaw and the three translations stay
    deliberately unbudgeted -- there is no declared angular slew for any of
    them anywhere in either package, and a cap invented for a channel nobody
    has measured is a number waiting through a green receipt. The antennas are
    not an exception to that rule: their cap is not invented, it is the head's
    own, which is the only sense in which "the speed limit we put in" is one
    limit rather than two.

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
        default_factory=lambda: {
            CH_HEAD_YAW: HEAD_YAW_CAP_RAD_PER_S,
            CH_ANT_LEFT: ANTENNA_CAP_RAD_PER_S,
            CH_ANT_RIGHT: ANTENNA_CAP_RAD_PER_S,
        }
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

    #: EVERY COUNTER ABOVE, KEPT PER CHANNEL (319). The flat ones are the sum
    #: over the capped channels and stay the wire's spelling; this is how a
    #: reader answers "are the ANTENNAS inside the limit", which is the
    #: question Ryan's report asks and which a sum cannot answer. Keyed by
    #: channel index; every channel in `caps` gets a row on construction, so a
    #: reader never has to tell "this channel was not capped" from "this
    #: channel has not moved" -- `moving_ticks` is in the row and says which.
    per_channel: dict[int, _ChannelBudget] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for index in self.caps:
            self.per_channel.setdefault(index, _ChannelBudget())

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
        per = self.per_channel.get(index)
        if per is None:
            per = self.per_channel[index] = _ChannelBudget()
        speed = abs(v)
        if speed <= 0.0:
            per.clamping = False
            return v
        self.moving_ticks += 1
        per.moving_ticks += 1
        if leased:
            self.leased_ticks += 1
            per.leased_ticks += 1
            per.clamping = False
            return v
        if speed <= cap:
            per.clamping = False
            return v
        self.clamped_ticks += 1
        per.clamped_ticks += 1
        if not per.clamping:
            self.clamped_moves += 1
            per.clamped_moves += 1
            per.clamping = True
        refused = speed * _DEG
        if refused > self.peak_refused_deg_per_s:
            self.peak_refused_deg_per_s = refused
        if refused > per.peak_refused_deg_per_s:
            per.peak_refused_deg_per_s = refused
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

        `cap_deg_per_s` and `headroom` are the HEAD's and stay the head's
        spelling: three channels share one number by construction (319), and
        `per_channel` carries each channel's own cap so the day a second
        antenna number exists this surface already distinguishes them. The
        object's name stays `head_speed` -- renaming a wire key the brain's
        `head_speed_counters` and the v2 schema both name by hand would be a
        protocol change for a word, and the schema's own
        `additionalProperties: true` is what makes `per_channel` legal here.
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
            #: TASK 319. The same counters split by channel, with each
            #: channel's own cap beside them. Keyed by the body's channel
            #: NAME, which is the spelling `last_reason` already uses, so the
            #: two surfaces name the same thing the same way. Every capped
            #: channel appears whether or not it has ever moved: the key set
            #: IS the population, and a missing row would read as a channel
            #: with nothing to report rather than one that is not capped.
            "per_channel": {
                (CHANNEL_NAMES[i] if 0 <= i < len(CHANNEL_NAMES) else str(i)): {
                    "cap_deg_per_s": round(self.caps[i] * _DEG, 2),
                    "moving_ticks": per.moving_ticks,
                    "clamped_ticks": per.clamped_ticks,
                    "clamped_moves": per.clamped_moves,
                    "leased_ticks": per.leased_ticks,
                    "peak_refused_deg_per_s": round(per.peak_refused_deg_per_s, 1),
                }
                for i, per in sorted(self.per_channel.items())
                if i in self.caps
            },
        }


__all__ = [
    "ANTENNA_CAP_DEG_PER_S",
    "ANTENNA_CAP_RAD_PER_S",
    "HEADROOM",
    "HEAD_YAW_CAP_DEG_PER_S",
    "HEAD_YAW_CAP_RAD_PER_S",
    "ORIENT_SLEW_DEG_PER_S",
    "SLEW_DEG_PER_S",
    "HeadSpeedBudget",
]
