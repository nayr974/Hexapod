"""The brain's `gaze` frame, as the thing `AttentionVoice` reads every tick.

TASK 38 D.2 (contract 4.10, all three shapes) and D.4 (contract 4.11,
`look_at`). `docs/rules/body-motion.md` sections 6, 7 and 8.

THE SEAM, IN ONE SENTENCE

  `AttentionVoice.contribute` calls `camera_worker.get_attention_target()`
  once per tick and pulls the channels toward what comes back
  (`voices.py:1297-1368`). `GazeConsumer` satisfies that duck type. The old
  app's producer was a 1,842-line camera worker with its own state machine;
  over v2 the state machine is perception's and what arrives is a target.

  Everything that used to be producer-side and is now perception's is gone
  from here on purpose: the face selection (rules section 8), the producer
  velocity lead (rules 7's `_FACE_VEL_LEAD_S`), the intrinsics solve
  (section 9). What stays is what the BODY must own because it is about the
  body's own dynamics or about a brain that went quiet:

    * the voice-side velocity lead (`AttentionVoice.LATENCY_COMP_S`, which
      leads on the HEAD's velocity, not the target's -- rules 6 records that
      these are two independent leads cancelling different terms, and only
      the head-velocity one can live on the body);
    * the edge gain, because it is a weight on the body's own springs --
      and, since window 5, the RATE at which it is safe to spend it, because
      that too is a fact about the body's own springs and not about the
      picture (see WINDOW 5 below, and `max_safe_edge_gain`);
    * the acquire ramp, because it eases the body's own step;
    * the WAITING decay, because a brain that stopped sending must not read
      as a person who left (rules 7's port note, in as many words).

WHY THE STATE LIVES IN `BodyState` AND NOT HERE

  `body/frames.py:_apply_gaze` is already the contract's consumer: it is
  what `tests/contract/test_body_protocol_v2.py` asserts against, and it is
  called from the link's receive thread for every inbound frame. A second
  copy of "what is the current target" would be two sources of truth for one
  wire field, which is the fault family CLAUDE.md names twice. So this class
  READS `BodyState` and enforces the two rules the pure applier cannot
  (expiry, which needs a clock, and the local lock, which needs a tracker).

  Thread note, and it is the manager's own discipline: `apply` writes
  `state.target` / `state.hold` from the receive thread while `tick` and
  `get_attention_target` read them from the 47 Hz tick thread. Each is a
  single attribute read of an immutable-in-practice dataclass, copied into a
  local before use -- the same pattern `manager.get_commanded_pose` uses and
  for the same reason. No lock is taken on the tick path.

THE FOUR LOAD-BEARING PROPERTIES OF `gaze.hold` (contract 4.10.3)

  Each is a test in `tests/body/motion/test_gaze_consumer.py`, and three of
  the four are what a quick read misses.

  1. A HOLD SUPPRESSES THE BODY'S LOCAL TRACKER. Nothing else in the
     protocol does -- `rest` "suppresses sound-seeking turns and idle
     glances but not face-following, and parks no pose" (4.8). This frame
     exists because task 31 C.3 could not record a person sequence: the
     Pi's own face tracker panned the head across the room during the take
     and nothing in the brain could stop it.

  2. IT SUPPRESSES THE LOCAL TRACKER **EVEN IN FALLBACK MODE**. 6.3 keeps
     the Coral tracker behind a flag, and a body on that fallback ignores
     `gaze` TARGETS -- it does not ignore a hold. "A hold that the fallback
     could override would not solve the problem it exists for."

     MADE IMPOSSIBLE, NOT NAMED (the D.1 pattern). The local tracker is a
     private constructor argument with no accessor, `get_attention_target`
     is the only method that consults it, and the hold branch returns
     BEFORE the fallback branch is reached. The obvious-and-wrong form --
     test fallback first, because "fallback means the local tracker wins"
     reads as the whole point of a fallback -- is written out as a subclass
     in the tests, where it fails.

  3. ITS TTL IS A DEADLINE ON A COMMAND, NOT A STALENESS HORIZON. A
     target's `ttl_ms` is short (400 ms) and answers "how long is this
     measurement good for"; a hold's is long (120 s) and answers "how long
     am I under orders". Same field, same release rule, different quantity
     -- so the consumer must not apply a staleness policy to a hold, and
     must not treat a long TTL as a suspicious target.

  4. A HOLD EXPIRES ON ITS OWN, WITH OR WITHOUT A LINK (invariant 17). It
     is not converge state and is never replayed: `brain.body.v2.
     CONVERGE_ORDER` is `("mood", "mute", "beeps", "rest")` and the test
     asserts `"gaze"` is absent from the BRAIN's own constant rather than
     from a string typed here.

     MADE IMPOSSIBLE: the deadline is computed by `frames.hold_expired`
     from the frame's own `ts`, a wire timestamp set once at construction.
     Nothing in this module refreshes `Hold.since`, and nothing measures the
     hold against "when a frame last arrived". A consumer that refreshed the
     deadline on each tick would pin the head for ever after a LAN flap;
     that form is a subclass in the tests and it fails.

     This module also ends a hold AT ONCE when the socket dies
     (`on_link_down`), which is stricter than invariant 17's floor and
     inside it: the invariant guarantees a hold always ends, and ending
     sooner cannot violate that. The floor is tested separately, with
     `on_link_down` never called, so the TTL path is proved not to depend on
     the hook.

WINDOW 5: WHY THE EDGE BOOST IS NOW RATE-AWARE, WRITTEN BEFORE THE CHANGE

  Ryan judged window 4: "the movement is more responsive but also less
  natural than the previous tracking. It seems to hunt more the further I
  move away from center, overshooting, then wobbling back and forth for a
  bit." It is in the rows and it is distance-dependent -- 256 completions,
  direction reversals 33-38 % inside 30 deg of centre and 62-65 % beyond it,
  median correction 0.85 deg inside and 7.27 deg beyond (results 38 F.12).

  THE MECHANISM (F.13), and the candidate it rules out. The integrator still
  ticks at 46.98 Hz, measured -- the rate its spring constants were tuned at,
  so "the constants against the tick" is RULED OUT; the tick is not what
  changed. What changed is the TARGET rate: the old app's local tracker fed
  `AttentionVoice` at ~25 Hz (`attention.ATTENTION_TICK_HZ`) and perception
  feeds it at the fresh-frame rate, 5.531 Hz in window 2 and 7.30 Hz in
  window 4. Between targets the integrator chases a stale aim. The edge gain
  then raises the head channels' pull weight by up to `EDGE_BOOST_MAX` --
  "a higher pull weight -> higher spring omega -> faster convergence onto an
  edge face" (`voices.py:1347-1354`) -- and only outside `EDGE_BOOST_R0`,
  which is exactly where the reversals double. Adaptive critical damping
  does not save it: `docs/rules/body-motion.md:125` calls `c = 2*sqrt(mk)`
  (`integrator.py:128-136`) "what makes the edge gain (section 6) free", and
  it is free at 25 Hz -- critical damping is a CONTINUOUS-TIME property, and
  sampled at 7.3 Hz with omega raised 40 % the loop that matters is not
  critically damped.

  (Citation note, spot-checked 2026-09-15: that sentence lives in section
  4's adaptive-damping row at `docs/rules/body-motion.md:125`, pointing AT
  section 6; F.13 and the brief attribute it to section 6 itself. The claim
  is unchanged; the line number is corrected here. `voices.py:1350-1356` in
  F.13 is the RRRobot copy's numbering; this package's copy is 1347-1354.)

  THE CHANGE, AND WHY IT AND NOT THE OTHER ONE. `max_safe_edge_gain` below
  withholds the boost when the measured target period exceeds the boosted
  spring's time constant. The other candidate -- extrapolating the target
  from its own velocity between arrivals -- would also remove the symptom,
  but it improves a stale aim WHATEVER the cause of the staleness, so it
  would mask a wrong diagnosis. This one makes the symptom rate-dependent in
  a predictable direction and therefore CONFIRMS the mechanism when it works
  and falsifies it when it does not. A rule against a patch, and slice 3 adds
  a third consumer of this same loop, which is why the rule is worth more.

  NOTHING ELSE IS TUNED. `TARGET_GAIN`, `EDGE_BOOST_MAX/R0/R1`,
  `ACQUIRE_RAMP_S`, the WAITING decay, the spill constants and every channel
  constant are untouched. A second simultaneous change would make window 5's
  confirmation read unreadable, which is the whole reason the read comes
  first.

UNTESTED UNTIL THE ROBOT (window 3), recorded here and not only in a report

  * Nothing here has moved a motor. Every weight below is carried
    arithmetic from `docs/rules/body-motion.md`, not a measurement on this
    box, and `HOLD_WEIGHT` in particular is taste with no source.
  * `TARGET_GAIN` is the old app's `tracking_scale = 0.95`, "a deliberate
    stability margin we must not spend" against this lens's +-5-10 % HFOV
    tolerance (rules section 9). Over v2 the pixel-to-angle conversion
    happens in PERCEPTION, so the margin must be applied on EXACTLY ONE
    SIDE. It is applied here, once, and Part E must not apply another.
    Applying it twice undershoots by 9.75 %, which is the safe direction
    (a gain above 1 rings; a gain below 1 only falls short) but is still
    wrong, and it is the reason the constant has a name instead of being
    multiplied in inline.
  * THE RATE-AWARE EDGE BOOST (window 5) HAS NEVER MOVED A MOTOR. The
    arithmetic below is checkable on this box and the two directions of the
    rule are tested; the claim that withholding the boost at 7.3 Hz removes
    the hunting Ryan saw is UNTESTED and is the thing window 5's read
    decides. If the reversal rate at 30-45 deg does not fall, the diagnosis
    is wrong and this change should come out rather than be tuned.
  * BODY-FOLLOW IS NOT CARRIED. Rules 7 has two body rules: **spill**
    (immediate, so a head at its yaw soft limit does not wait) and
    **follow** (a 5 s consensus, "the head can then re-centre"). Spill is
    here because it is pure and because a joint pinned at its limit is
    visible. Follow is not: it needs the 5 s stability window over the
    commanded head yaw and a hexapod's body turn is a gait, not a servo
    (rules 7's own port note says re-derive). The consequence Ryan may see
    in window 3: standing far off-axis, the head reaches its limit and the
    body does not slowly rotate to let it re-centre.
"""

from __future__ import annotations

import logging
import math
from typing import Any

from .. import frames as protocol
from .attention import (
    ATTENTION_TICK_HZ,
    FACE_LOST_DELAY_S,
    AttentionTarget,
    waiting_weight,
)
from .channels import (
    CH_HEAD_PITCH,
    CH_HEAD_TX,
    CH_HEAD_TY,
    CH_HEAD_TZ,
    CH_HEAD_YAW,
    Channel,
    build_default_channels,
)
from .headframe import to_channels
from .voices import AttentionVoice

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# The constants, each with the rules-file row it comes from.
# ---------------------------------------------------------------------------

#: Rules section 9, `camera_worker.py:470`. The closed-loop target gain, held
#: below 1.0 as a stability margin. Applied ONCE, here. See the module
#: docstring: Part E must not apply a second one.
TARGET_GAIN = 0.95

#: Rules section 7, `camera_worker.py:278-281`. The edge gain's curve. `r` is
#: the aim point's normalised radius from frame centre; below R0 there is no
#: boost (a dead zone covering ordinary jitter), above R1 it is maxed, and
#: smoothstep between so there is no kink.
EDGE_BOOST_MAX = 0.40
EDGE_BOOST_R0 = 0.45
EDGE_BOOST_R1 = 0.95

#: Rules section 7, `camera_worker.py:167`. The acquire ramp: smoothstep on
#: the target WEIGHT over this window, armed on a NEW track and not on the
#: same track reappearing. Rules 7's port note names the v2 mapping in as
#: many words: "a new track is an acquire (ramp), the same track reappearing
#: is not".
ACQUIRE_RAMP_S = 0.4

#: Rules section 7, `camera_worker.py:177`. After WAITING has decayed to zero
#: the head drifts home on the rest spring and does NOT scan for this long.
#: "Prevents the head from saccading the room when the user briefly looks
#: away (phone glance, looking at a screen, side-eye)".
CALM_HOLD_S = 30.0

#: Rules section 7, `camera_worker.py:140-153`. Body spill: immediate body
#: rotation once head yaw demand exceeds the threshold, so the head does not
#: sit at its soft limit waiting for a slow consensus loop.
SPILL_THRESHOLD_DEG = 40.0
SPILL_RANGE_DEG = 60.0
SPILL_MAX_FRACTION = 0.5

#: A hold's authority. Taste, with no source in the old app -- there is no
#: hold there. 1.0 puts it level with a locked face, which is the reading
#: that makes "hold this pose" mean what it says.
HOLD_WEIGHT = 1.0

#: What produced the target now on the slot. Spelled ONCE, here, and asserted
#: exhaustively by `test_every_source_the_consumer_can_emit_is_declared` so a
#: new branch cannot invent a source string nothing knows about.
SOURCES: tuple[str, ...] = (
    "hold",      # a standing `gaze.hold` (4.10.3)
    "gaze",      # a live `gaze.target` from perception (4.10.1)
    "look",      # a `look_at` the brain resolved (4.11), provisional
    "local",     # the body's own tracker, in fallback mode (6.3)
    "waiting",   # the release decay: no target, weight falling 1.0 -> 0.0
    "neutral",   # no opinion at all
)

#: Contract 4.11's `kind` set, spelled from the schema's enum order.
LOOK_KINDS: tuple[str, ...] = ("person", "object", "place", "raw")


def smoothstep(u: float) -> float:
    """`u^2 (3 - 2u)` on a clamped `u`. The old app's easing, twice over."""
    u = min(1.0, max(0.0, u))
    return u * u * (3.0 - 2.0 * u)


def edge_gain(x_norm: float, y_norm: float) -> float:
    """Rules section 7's curve: `1 + 0.40 * smoothstep(r between R0 and R1)`.

    `x_norm` and `y_norm` are the aim point in `[-1, 1]` from frame centre.

    WHY THE GAIN IS ON THE WEIGHT AND NOT ON THE TARGET, carried verbatim
    because rules 7 calls it the cleanest statement in the tree: "look_at_image
    returns the geometrically exact centring pose, so the *target* gain is a
    closed-loop gain that must stay <= 1.0 -- a >1 target aims past the face
    and rings. ... The pull WEIGHT is a different knob entirely: the
    integrator recomputes damping every tick as 2*sqrt(m*k), so the channel
    stays critically damped at ANY weight -- raising it is pure speed with no
    overshoot and no ring, and it leaves the loop gain (and that margin)
    untouched at 0.95." (`camera_worker.py:255-268`)

    Speed is free, gain is not. That is why `TARGET_GAIN` is 0.95 and fixed
    while this returns up to 1.40.

    Self-attenuating, and that is the rule rather than a nicety: as the head
    turns toward an edge face, the face projects back toward centre, `r`
    shrinks and the boost relaxes toward 1.
    """
    r = math.hypot(x_norm, y_norm)
    if r <= EDGE_BOOST_R0:
        return 1.0
    span = EDGE_BOOST_R1 - EDGE_BOOST_R0
    u = 1.0 if span <= 0.0 else (r - EDGE_BOOST_R0) / span
    return 1.0 + EDGE_BOOST_MAX * smoothstep(u)


def edge_gain_from_image(image: dict[str, float] | None) -> float:
    """The edge gain from contract 4.10.1's `image` bbox, or 1.0 without one.

    `image` is "the same target as a normalised bbox of the frame perception
    decoded, for the body's own tracker to lock onto -- the ROI hint it uses
    today -- so a body with a local tracker and a body without one both work
    from one frame." Its `x, y, w, h` are fractions of the frame in `[0, 1]`,
    so the centre is `x + w/2` and the conversion to the curve's `[-1, 1]` is
    `2c - 1`.

    A target with no `image` returns 1.0 -- exactly what
    `voices.py:1357`'s `getattr(tgt, "head_gain", 1.0) or 1.0` does for a
    target without the field, so a perception that omits the hint behaves as
    the un-boosted case rather than as an error.
    """
    if not image:
        return 1.0
    try:
        cx = float(image.get("x", 0.0)) + float(image.get("w", 0.0)) / 2.0
        cy = float(image.get("y", 0.0)) + float(image.get("h", 0.0)) / 2.0
    except (TypeError, ValueError):
        return 1.0
    return edge_gain(2.0 * cx - 1.0, 2.0 * cy - 1.0)


# ---------------------------------------------------------------------------
# WINDOW 5: THE RATE-AWARE EDGE BOOST
# ---------------------------------------------------------------------------
#
# Everything from here to `body_spill_rad` is task 38 window 5's ONE change,
# and the argument for it is written down BEFORE it rather than after.
# `docs/results/38-thin-body-app-slice-2.md` F.11, F.12, F.13.

#: The five channels `AttentionVoice` multiplies by `head_gain`
#: (`voices.py:1354-1359`: the five `bus.pull(..., weight=head_weight)` calls).
#: Body yaw is deliberately NOT here -- it rides the un-boosted `weight`, and
#: so the rule below must not be computed against its spring.
#:
#: MADE IMPOSSIBLE, NOT NAMED: `test_the_rule_is_computed_against_exactly_the
#: _channels_the_voice_boosts` parses `voices.py` and asserts this tuple is
#: the set of channel constants that call actually names. A channel retune or
#: a sixth boosted pull cannot silently leave the rule reading the wrong
#: spring.
BOOSTED_CHANNELS: tuple[int, ...] = (
    CH_HEAD_TX, CH_HEAD_TY, CH_HEAD_TZ, CH_HEAD_PITCH, CH_HEAD_YAW,
)

#: How many inter-arrival intervals the in-band rate estimate keeps, and how
#: few it will answer on. NOT physics and not tuning: the physics is entirely
#: in `max_safe_edge_gain`, which reads the channels' own constants. These two
#: are the estimator's window, and they are a judgement -- 8 intervals is
#: about 1.1 s at window 4's 7.3 Hz and 0.32 s at 25 Hz, long enough for a
#: median to survive two or three outlying gaps and short enough to notice a
#: rate change inside a second. 3 is the fewest intervals a median means
#: anything on.
RATE_WINDOW_N = 8
RATE_MIN_SAMPLES = 3


def head_spring_omega(
    bus_weight: float, channel: Channel,
) -> float:
    """The channel's undamped natural frequency at a given bus pull weight.

    Read straight off `integrator.step`: `k_total = stiffness_eff * (weight +
    rest_weight)` (`integrator.py:128`) and `accel = (spring + ...) / mass_eff`
    (`integrator.py:151`), so `omega = sqrt(k_total / mass_eff)`. Nothing here
    is a new constant; it is the integrator's own arithmetic, named.

    Nothing in the shipped path calls this: `max_safe_edge_gain` solves the
    same relation algebraically. It exists so the derivation is CHECKABLE --
    `test_the_derivation_is_an_identity_not_a_story` inverts the solve
    through this function and asserts `omega(g_allowed) * T == 1` at the
    binding channel. A reader who doubts the algebra can run it.
    """
    k_total = channel.stiffness_base * (bus_weight + channel.rest_weight)
    if k_total <= 0.0 or channel.mass_base <= 0.0:
        return 0.0
    return math.sqrt(k_total / channel.mass_base)


def max_safe_edge_gain(
    target_period_s: float,
    *,
    weight: float,
    channels: list | None = None,
) -> float:
    """The largest edge gain whose spring still outruns the target it chases.

    THE RULE, IN ONE LINE: a head channel may be boosted only while the
    boosted spring's time constant is at least as long as the period between
    fresh targets -- `omega(g) * T <= 1`, i.e. `tau(g) >= T`.

    THE DERIVATION, so the next person can check the physics and not the
    taste. All of it is arithmetic on constants that live in `channels.py`
    and `voices.py`; no number below is chosen here.

      The spring. `integrator.step` gives each channel
          k_total = stiffness_base * (w_bus + rest_weight)
          omega   = sqrt(k_total / mass_base)
      and damps it adaptively at `c = 2*sqrt(m*k)` (`integrator.py:128-136`).
      The gaze pull arrives as
          w_bus = AttentionVoice.BASE_WEIGHT * target.weight * my_factor
                  * emotion_factor * head_gain            (`voices.py:1346-1354`)
      so the edge gain `g` enters omega under a square root.

      The numbers, for the head ROTATION channels (`channels.py`
      `head_r_kwargs`: mass 1.0, stiffness 36.0, rest_weight 0.04) at a
      locked target (`target.weight` 1.0, no suppression, no emotion), which
      is `w_bus = 1.5 * g`:

          g = 1.00 (no boost)   k_total = 55.44   omega = 7.446   tau = 134.3 ms
          g = 1.40 (EDGE_BOOST_MAX)  k_total = 77.04   omega = 8.777   tau = 113.9 ms

      The head TRANSLATION channels (stiffness 16.0) run at omega 4.964
      un-boosted -- slower, longer tau, so they are never the binding
      constraint. The rule below takes the MINIMUM admissible gain over all
      five boosted channels rather than asserting which one binds.

      The target period, measured (F.13, F.17), not assumed:

          25 Hz   (the old app's local tracker)   T =  40.0 ms
          7.30 Hz (window 4, camera at 15 fps)    T = 137.0 ms
          5.531 Hz (window 2, camera at 8 fps)    T = 180.8 ms

      Against the boosted tau = 113.9 ms:

          25 Hz    T/tau = 0.35   -- three fresh aims per time constant
          7.30 Hz  T/tau = 1.20   -- the spring arrives before the aim does
          5.531 Hz T/tau = 1.59

      WHERE THE BOOST BECOMES UNSAFE. Solving `omega(g) * T <= 1` for g:

          g <= (mass / (stiffness * T**2) - rest_weight) / w_bus_unboosted

      At the rotation channels' constants and w_bus_unboosted = 1.5 the two
      crossings are exactly the two omegas above, read as frequencies:

          full 1.40 boost is admissible at and above  8.777 Hz
          ANY boost at all is admissible above        7.446 Hz
          below 7.446 Hz the formula returns < 1.0 and is clamped to 1.0

      That is not a coincidence and it is the point: `tau = 1/omega`, so the
      rate at which the boost runs out is the spring's own omega, read as a
      frequency.

      THE ONE THING HERE THAT IS A JUDGEMENT, SAID PLAINLY. Every NUMBER
      above is read from `channels.py` and `voices.py`; none is chosen here.
      But the CRITERION -- `omega(g) * T <= 1`, one time constant per fresh
      target -- IS a choice, and it is the only one in this function. A
      stricter reading is defensible and would withdraw the boost sooner:
      `omega * T <= 0.5` (two aims per time constant) puts the any-boost
      floor at 14.9 Hz rather than 7.446, which today's camera cannot reach
      at any setting. A Nyquist-flavoured criterion on the natural frequency
      `f_n = omega / 2*pi` differs from this one by 2*pi and would withdraw
      the boost far later.

      This criterion was chosen because it is the weakest one that still
      predicts window 4: at 7.30 Hz it withdraws the boost almost exactly,
      and at the old app's 25 Hz it withdraws nothing. A stricter criterion
      would also have "worked" while changing behaviour at rates nobody has
      complained about, which would make the change unfalsifiable -- it
      would improve the feel whether or not the mechanism is right.

      So: the physics fixes the SHAPE (boost falls as the target slows, by
      `sqrt`, from constants nobody here picked) and the judgement fixes the
      THRESHOLD. If window 5's confirmation read is clean the threshold is
      corroborated; if the hunting persists at `head_gain == 1.0`, the
      threshold is not the thing to move -- the change comes out.

      WINDOW 4 SAT AT 7.30 Hz, about 2 % BELOW THE FLOOR. So this rule
      predicts the edge boost was very nearly fully withdrawn at the rate
      Ryan judged -- which is what makes it a falsifiable change rather than
      a softening: at 8.8 Hz or better it does nothing at all.

    WHAT THIS DOES NOT DO, AND WHY NOT (the rule against the patch). The
    other candidate was to EXTRAPOLATE the target from its own velocity
    between arrivals. That also fixes the symptom -- but it improves a stale
    aim whatever the cause of the staleness, so a wrong diagnosis would be
    masked rather than exposed. This change instead makes the symptom
    rate-dependent in a predictable direction, so window 5's read either
    confirms the mechanism or falsifies it. Slice 3 adds audio and a THIRD
    consumer of this same loop, which is why the rule is worth more here
    than the fix.

    `weight` is `AttentionTarget.weight` -- the acquire ramp's or the WAITING
    decay's, not a fixed 1.0 -- because the constraint is on the spring that
    will actually exist. `my_factor` and `emotion_factor` are not visible
    from here and are assumed 1.0; both only ever REDUCE the bus weight,
    which lowers omega and lengthens tau, so assuming them away withholds
    the boost slightly earlier than strictly necessary. That is the safe
    side: the symptom is over-boosting.

    UNTESTED UNTIL THE ROBOT. Every claim about how this FEELS is untested --
    nothing on this box has a motor. What is testable here is the arithmetic
    and the two directions of the rule, and that is all that is claimed.
    """
    span = 1.0 + EDGE_BOOST_MAX
    if target_period_s <= 0.0:
        # No period means nothing goes stale: the un-rate-limited case.
        return span
    chans = build_default_channels() if channels is None else channels
    w_unboosted = AttentionVoice.BASE_WEIGHT * float(weight)
    if w_unboosted <= 0.0:
        # The gain multiplies a zero pull; it cannot destabilise anything.
        return span
    allowed = span
    t2 = target_period_s * target_period_s
    for index in BOOSTED_CHANNELS:
        ch = chans[index]
        if ch.stiffness_base <= 0.0 or ch.mass_base <= 0.0:
            continue
        # omega(g)**2 * T**2 <= 1  <=>  k*(w_unboosted*g + rest)/m <= 1/T**2
        ceiling = (ch.mass_base / (ch.stiffness_base * t2) - ch.rest_weight)
        allowed = min(allowed, ceiling / w_unboosted)
    return min(span, max(1.0, allowed))


def rate_aware_edge_gain(
    raw_gain: float,
    target_period_s: float | None,
    *,
    weight: float,
    channels: list | None = None,
) -> float:
    """`edge_gain`'s answer, withheld when the targets are too slow to carry it.

    `target_period_s` of `None` means "not measured yet" and returns 1.0 --
    see `GazeConsumer.target_period_s`. A `raw_gain` of 1.0 or less is
    returned untouched: there is nothing to withhold inside the dead zone,
    and the un-boosted spring is NOT tuned by this change.

    OLD BEHAVIOUR, REACHABLE AND IDENTICAL: at the old app's 25 Hz
    (`attention.ATTENTION_TICK_HZ`) `max_safe_edge_gain` returns 11.5, far
    above `1 + EDGE_BOOST_MAX`, so this is `raw_gain` exactly. Asserted by
    `test_at_the_old_apps_25_hz_the_boost_is_bit_for_bit_what_it_always_was`.
    """
    if raw_gain <= 1.0:
        return raw_gain
    if target_period_s is None:
        return 1.0
    return min(
        raw_gain,
        max_safe_edge_gain(target_period_s, weight=weight, channels=channels),
    )


def body_spill_rad(head_yaw_rad: float) -> float:
    """Rules section 7: immediate body rotation when the head demand is far off.

    `alpha = min(1, (|yaw| - threshold) / range) * max_fraction`, and the body
    target is `head_yaw * alpha`, sign preserved. Zero inside the threshold.

    "IMMEDIATE body rotation when head yaw demand exceeds threshold.
    Complements the slow-build body-follow stability check above: spill kicks
    in fast when the head is pointing far off-axis (e.g. a face at the edge
    of the camera) so the head doesn't sit at its yaw soft limit for 5 seconds
    waiting for the body to catch up." (`camera_worker.py:140-145`)

    The generalisable rule, and the reason this half is carried while
    body-follow is not: a joint at its limit must not wait on a slow
    consensus loop.
    """
    deg = math.degrees(abs(head_yaw_rad))
    if deg <= SPILL_THRESHOLD_DEG:
        return 0.0
    alpha = min(1.0, (deg - SPILL_THRESHOLD_DEG) / SPILL_RANGE_DEG) * SPILL_MAX_FRACTION
    return head_yaw_rad * alpha


def _head_xyzrpy(yaw_deg: float, pitch_deg: float) -> tuple[float, ...]:
    """Contract head-frame degrees to `AttentionTarget.head_xyzrpy`.

    Six components, because the field is six or `None` and "no opinion" is a
    third state that must not be spelled as zeros by accident. The three
    translations ARE zeros here and that is a decision, not a gap: over v2
    perception sends two angles, so the body has no opinion about head
    translation and the honest way to say "sit at the zero pose" in a
    six-tuple is zeros. Roll is zero and is discarded by the voice anyway
    (`voices.py:1314`).

    THE PITCH SIGN IS INVERTED HERE and it does not happen in this function:
    `headframe.to_channels` is the one place either direction is spelled, so
    this file and `pose_out.py` cannot disagree about which way up the robot
    is. See `headframe.py`'s docstring -- the sign was wrong in the source
    tree until its own v5.

    UNTESTED UNTIL THE ROBOT: the old app's targets carried real tx/ty/tz out
    of the IK solve, so a face far off-axis got a small translation as well as
    a rotation. Whether the difference is visible has never been measured.
    """
    angles = to_channels(yaw_deg=yaw_deg, pitch_deg=pitch_deg)
    return (
        0.0,
        0.0,
        0.0,
        0.0,
        angles.pitch_rad * TARGET_GAIN,
        angles.yaw_rad * TARGET_GAIN,
    )


class GazeConsumer:
    """Contract 4.10 and 4.11, as an `AttentionVoice` producer.

    Construct it with the shell's `BodyState` (the one `frames.apply` writes)
    and drive it with `tick(now_iso)` once per motion tick;
    `get_attention_target()` is what the voice calls, with no arguments,
    which is why the tick hands the time in rather than the getter reading a
    clock of its own.

    `local_tracker` is D.5's Coral tracker or `None`. It is stored private
    and has no accessor on purpose -- see property 2 in the module docstring.
    """

    __slots__ = (
        "state",
        "_tracker",
        "fallback",
        "_now_iso",
        "_locked_track_id",
        "_acquired_at",
        "_released_at",
        "_last_target",
        "_last_pose",
        "_last_head_gain",
        "_arrivals",
        "_last_arrival_iso",
        "_look",
        "_look_until_iso",
        "_channels",
        "lock_drops",
        "acquires",
        "releases",
        "holds",
        "hold_releases",
        "looks",
    )

    def __init__(
        self,
        state: protocol.BodyState,
        *,
        local_tracker: Any = None,
        fallback: bool = False,
        channels: list | None = None,
    ) -> None:
        self.state = state
        self._tracker = local_tracker
        #: Contract 4.10.4 / REWRITE-PLAN 6.3: when the measured round trip
        #: is worse than the body's own loop, the body IGNORES `gaze` targets
        #: and keeps its own. It does NOT ignore a hold. The threshold is
        #: Part E.3's to measure; this flag is what it sets.
        self.fallback = bool(fallback)
        self._channels = channels

        #: The wire-clock "now" the current tick is evaluating at. Set by
        #: `tick`, read by `get_attention_target`. `None` before the first
        #: tick, which is a real state: the voice can be called first.
        self._now_iso: str | None = None

        #: The local lock, as `track_id`. A CHANGE drops it (4.10.1, and
        #: rules 8's sticky rule read the other way round: sticky keeps the
        #: robot from swapping people mid-sentence, and a `track_id` change is
        #: exactly what has to override it).
        self._locked_track_id: Any = None
        self._acquired_at: str | None = None
        self._released_at: str | None = None
        self._last_target: protocol.Target | None = None
        #: The last real aim, held through WAITING. Rules 7: WAITING holds
        #: the LAST target, and it keeps the last `head_gain` too -- "matters
        #: when the face was lost while off-centre" (`camera_worker.py:1818`).
        self._last_pose: tuple[float, float] | None = None
        self._last_head_gain: float = 1.0

        #: WINDOW 5. The in-band target-rate estimate: the last
        #: `RATE_WINDOW_N` intervals between targets the tick thread actually
        #: NOTICED, in seconds, and the tick-clock time of the last one.
        #:
        #: MEASURED, NOT CONFIGURED. There is no `BODY_MOTION_TARGET_HZ` and
        #: there must not be one: perception's fresh-frame rate moved 5.531
        #: -> 7.30 Hz between two windows of the same slice with no code
        #: change on this side (results 38 F.17), so a configured rate would
        #: have been wrong on the second day and silently so.
        #:
        #: BOTH ENDS ARE THE SAME CLOCK. These are two `now_iso` values from
        #: the shell's `Clock.wall_iso()`, differenced -- no crossing into
        #: the brain's `ts` domain (rules 19.3: the motion system has exactly
        #: one clock-domain crossing and this is not it). It is also the
        #: physically operative quantity: how long the spring chases one aim
        #: before a fresh one arrives. Transport jitter and a dropped target
        #: both LENGTHEN it, which withholds more boost -- the safe side.
        self._arrivals: list[float] = []
        self._last_arrival_iso: str | None = None

        #: A `look_at` the brain resolved, held as a provisional target until
        #: perception's next `gaze` frame supersedes it. See `look_at`.
        self._look: tuple[float, float] | None = None
        self._look_until_iso: str | None = None

        self.lock_drops = 0
        self.acquires = 0
        self.releases = 0
        self.holds = 0
        self.hold_releases = 0
        self.looks = 0

    # -- the deadlines ------------------------------------------------------

    def tick(self, now_iso: str) -> None:
        """Notice new frames, enforce every deadline. Once per motion tick.

        `now_iso` is a wire-shaped timestamp because every deadline in 4.10
        is measured from a `ts` the BRAIN wrote, and mixing that with a local
        monotonic clock would be a second clock-domain crossing -- rules 19.3
        records that the motion system has exactly one, and this is not it.
        The shell's `Clock.wall_iso()` is the caller.

        The order is the contract's: a frame that arrived is noticed before
        its deadline is checked, so a target that was already stale when it
        landed releases on the same tick rather than getting one free one.
        """
        self._now_iso = now_iso

        target = self.state.target
        if target is not None and target is not self._last_target:
            self._on_new_target(target, now_iso)
        elif target is None and self._last_target is not None:
            # 4.10.2, the RELEASE shape. `frames.apply` clears `state.target`
            # on its own thread, so from here the only evidence a release
            # frame arrived is that the target this consumer was holding has
            # gone. Entering WAITING here rather than only in the TTL branch
            # is what makes "releases at once, without waiting for a TTL"
            # true -- and it is a DECAY, not a step, for the reason in
            # `release_target`. The gap this closes was found by a test, not
            # by reading: without it an explicit release fell straight
            # through to `neutral` and the head snapped home in one tick.
            self.release_target(now_iso)

        hold = self.state.hold
        if hold is not None and _expired(protocol.hold_expired, hold, now_iso):
            # Invariant 17, the ordinary path: a hold ends at its TTL. Note
            # what is NOT here -- no check on whether a frame arrived, and no
            # refresh of `hold.since`. See property 4.
            self._release_hold("ttl")

        target = self.state.target
        if target is not None and _expired(protocol.target_expired, target, now_iso):
            # 4.10.1: "the body holds the target this long past `ts` and then
            # releases to its own behaviour (idle glances)". The release is
            # the WAITING decay, not a step -- see `release_target`.
            self.release_target(now_iso)

        if self._look_until_iso is not None:
            elapsed = _ms_between_or_none(self._look_until_iso, now_iso)
            if elapsed is not None and elapsed >= 0.0:
                self._look = None
                self._look_until_iso = None

    def on_link_down(self) -> None:
        """The socket died. End any hold at once (D.2's fourth end condition).

        Contract 4.10.3 names three end conditions and invariant 17 adds "a
        hold whose connection dies still ends at its TTL". Ending it AT ONCE
        is stricter and inside that guarantee: nothing can extend a hold, and
        a head pinned on a pose by a brain that can no longer release it is
        the failure the invariant exists to forbid.

        The TTL path does not depend on this hook, and
        `test_a_hold_ends_at_its_deadline_with_no_link_and_no_hook` proves it
        by never calling it.
        """
        if self.state.hold is not None:
            self._release_hold("link down")
        # A target is left alone deliberately: it has its own short TTL and
        # lapses into WAITING within `ttl_ms`, which is the hold-then-relax
        # behaviour rules 7 asks for. Dropping it here would make a 250 ms
        # reconnect read as the person leaving.

    def on_session_reset(self) -> None:
        """Contract 4.9: a session boundary releases a held gaze."""
        if self.state.hold is not None:
            self._release_hold("session reset")

    # -- `look_at`, contract 4.11 (D.4) -------------------------------------

    def look_at(
        self,
        yaw_deg: float,
        pitch_deg: float,
        *,
        kind: str = "raw",
        hold_ms: int | None = None,
        now_iso: str,
    ) -> bool:
        """A `person` look, as a provisional target. Returns True if taken.

        THE DECISION, MADE AGAINST THE REAL MOTION CODE (Pi-side item 14).

        Contract 4.11 leaves the room named: "Whether a `person` answer arms
        the body's selector rather than turning open-loop is Pi-side item 14,
        a slice-2 decision that has to be made against the real motion code."

        With the Coral fallback OFF -- which is how D.5 ships it, and which
        returns `HEAD_TRACKER_TYPE` to its own code default -- THERE IS NO
        SELECTOR TO ARM. The body has no local face tracker running at all;
        every target it has comes from perception over the socket. So the
        only thing a `person` look can do is drive the target and let
        perception's next `gaze` frame take over, and the decision is forced
        rather than chosen.

        WHAT MAKES IT A REAL DECISION IS THE MECHANISM, AND IT IS WHERE A
        QUICK READ GOES WRONG. The obvious implementation is the old app's:
        `manager.look_yaw_with_hold(yaw_deg, 0.5, 2.5)`, which is what task
        35 Part H's fall-through replacement would have used. That registers
        a `DirectedTurnVoice`, and `DirectedTurnVoice.GAZE_SUPPRESSION` is
        `0.0` -- "gaze fully silenced during turn+hold" (`voices.py:1502`).
        A person look implemented that way SUPPRESSES THE VERY MECHANISM the
        answer depends on: perception's next gaze frame cannot take over,
        because `AttentionVoice` is silenced for the whole turn-and-hold
        window. Three seconds, no lock, no re-acquire -- precisely the open
        loop results 36 G.5 says an answer would replace a closed loop with.

        So a `person` look does NOT go through `look_yaw_with_hold`. It
        occupies the gaze slot itself, at the same weight and through the
        same voice, so the next real `gaze.target` supersedes it in one tick
        with no suppression to wait out. `hold_ms` bounds how long the
        provisional aim stands if perception never speaks; `None` means it
        stands until a target or a release arrives.

        Every other `kind` is treated as `raw` and belongs to the caller's
        `look_yaw_with_hold` path -- an open-loop directed turn is the right
        shape for a shelf, which is not going to be tracked. A body that
        treated EVERY kind as raw would also be conformant (4.11).

        UNTESTED UNTIL THE ROBOT, AND STRUCTURALLY SO: task 35 Part H's
        person branch is OFF, so no `look_at` with `kind: "person"` is sent
        today. This branch cannot be exercised live until that flag flips,
        and flipping it is not this task's.
        """
        if kind != "person":
            return False
        self._look = (float(yaw_deg), float(pitch_deg))
        self._look_until_iso = (
            None if hold_ms is None else _iso_plus_ms(now_iso, int(hold_ms))
        )
        self.looks += 1
        log.info(
            "look_at(person) taken as a provisional gaze target: "
            "yaw=%.1f pitch=%.1f hold_ms=%s -- perception's next gaze frame "
            "supersedes it (contract 4.11, task 38 D.4)",
            yaw_deg, pitch_deg, hold_ms,
        )
        return True

    # -- what the voice reads -----------------------------------------------

    def get_attention_target(self) -> AttentionTarget:
        """One target per tick. The ORDER of these branches is the contract.

        1. A HOLD wins over everything, including the local tracker and
           including fallback mode (property 2). This branch is first and
           returns, which is what makes the suppression structural rather
           than a flag someone has to remember to check.
        2. In FALLBACK mode the body ignores `gaze` targets and uses its own
           tracker (6.3) -- reached only because there is no hold.
        3. A live `gaze.target`, with the acquire ramp and the edge gain.
        4. A provisional `look_at` (4.11, `kind: person`).
        5. WAITING: the linear decay after a release or a TTL lapse.
        6. No opinion.
        """
        # -- 1. the hold ----------------------------------------------------
        hold = self.state.hold
        if hold is not None:
            return AttentionTarget(
                head_xyzrpy=_head_xyzrpy(hold.yaw_deg, hold.pitch_deg),
                body_yaw=None,
                weight=HOLD_WEIGHT,
                source="hold",
                head_gain=1.0,
            )

        # -- 2. the fallback ------------------------------------------------
        if self.fallback and self._tracker is not None:
            local = self._tracker.get_attention_target()
            if local is not None:
                return local

        # -- 3. a live target -----------------------------------------------
        target = self.state.target
        if target is not None:
            return self._target_to_attention(target)

        # -- 4. a resolved look ---------------------------------------------
        if self._look is not None:
            yaw_deg, pitch_deg = self._look
            head = _head_xyzrpy(yaw_deg, pitch_deg)
            return AttentionTarget(
                head_xyzrpy=head,
                body_yaw=self._spill(head[5]),
                weight=1.0,
                source="look",
                head_gain=1.0,
            )

        # -- 5. the release decay -------------------------------------------
        waiting = self._waiting_target()
        if waiting is not None:
            return waiting

        # -- 6. no opinion --------------------------------------------------
        return AttentionTarget(
            head_xyzrpy=None, body_yaw=None, weight=0.0, source="neutral"
        )

    def local_tracker_suppressed(self) -> bool:
        """Property 1, as a readable fact. True exactly while a hold stands.

        `frames.BodyState.local_tracker_suppressed` is the applier's copy of
        the same fact; this reads it off the hold itself so the two cannot
        drift, and `test_the_suppression_flag_and_the_hold_cannot_disagree`
        asserts they agree over every transition.
        """
        return self.state.hold is not None

    def snapshot(self) -> dict[str, Any]:
        """What `/status` shows. Counts, not judgements."""
        hold = self.state.hold
        target = self.state.target
        period = self.target_period_s()
        return {
            "hold": None if hold is None else {
                "yaw_deg": hold.yaw_deg,
                "pitch_deg": hold.pitch_deg,
                "ttl_ms": hold.ttl_ms,
                "since": hold.since,
            },
            "target_track_id": None if target is None else target.track_id,
            "locked_track_id": self._locked_track_id,
            "local_tracker_suppressed": self.local_tracker_suppressed(),
            "fallback": self.fallback,
            "holds": self.holds,
            "hold_releases": self.hold_releases,
            "acquires": self.acquires,
            "releases": self.releases,
            "lock_drops": self.lock_drops,
            "looks": self.looks,
            # WINDOW 5's confirmation read, armed here rather than owed:
            # F.16's lesson is that the instrument existed and was not
            # switched on. These three are what the read needs and they are
            # counts and measurements, never judgements.
            "target_hz": None if period is None else round(1.0 / period, 3),
            "target_period_samples": len(self._arrivals),
            "edge_gain_ceiling": (
                None if period is None
                else round(
                    max_safe_edge_gain(
                        period, weight=1.0, channels=self._channels
                    ),
                    4,
                )
            ),
        }

    # -- counting, which is never state -------------------------------------

    def note_frame(self, frame: dict) -> None:
        """Count what an inbound `gaze` frame was, for `/status`.

        `frames.apply` returns a bool and nothing else, so the COUNTS live
        here. They are counts and never state: every decision above reads
        `BodyState`, so a missed `note_frame` costs a number on a status page
        and changes no behaviour.
        """
        if frame.get("type") != "gaze":
            return
        if "hold" in frame:
            if frame.get("hold") is None:
                self.hold_releases += 1
            else:
                self.holds += 1
        elif "target" in frame and frame.get("target") is None:
            self.releases += 1

    # -- internals ----------------------------------------------------------

    def _on_new_target(self, target: protocol.Target, now_iso: str) -> None:
        """A target the consumer has not seen before: the lock and the ramp.

        WINDOW 5 also samples the arrival interval here, because this is the
        one place that runs exactly once per target the tick thread notices --
        which is the definition of "a fresh aim for the spring".
        """
        self._note_arrival(now_iso)
        previous = self._last_target
        self._last_target = target
        self._last_pose = (target.yaw_deg, target.pitch_deg)
        self._last_head_gain = edge_gain_from_image(target.image)
        # A real target ends a provisional look -- 4.11's whole point is that
        # perception takes over.
        self._look = None
        self._look_until_iso = None
        self._released_at = None
        if previous is not None and target.track_id != self._locked_track_id:
            # 4.10.1: "`track_id` is stable while the person is tracked; a
            # change drops the body's local lock, as today."
            self.lock_drops += 1
            drop = getattr(self._tracker, "drop_lock", None)
            if callable(drop):
                drop()
        if previous is None or target.track_id != self._locked_track_id:
            # Rules 7's acquire ramp, and its EXCEPTION, which is the
            # interesting half: a NEW track ramps; the SAME track reappearing
            # does not, "since that path was holding the last target anyway"
            # (`camera_worker.py:155-160`). Ramping a path that was already
            # holding the target adds a stall for nothing.
            self._locked_track_id = target.track_id
            self._acquired_at = target.ts
            self.acquires += 1

    def _note_arrival(self, now_iso: str) -> None:
        """One inter-arrival sample, on the tick clock. WINDOW 5."""
        previous, self._last_arrival_iso = self._last_arrival_iso, now_iso
        if previous is None:
            return
        ms = _ms_between_or_none(previous, now_iso)
        if ms is None or ms <= 0.0:
            # A clock that went backwards, or two arrivals inside one
            # millisecond. Not a sample -- dropping it leaves the estimate
            # where it was rather than inventing an interval.
            return
        self._arrivals.append(ms / 1000.0)
        if len(self._arrivals) > RATE_WINDOW_N:
            del self._arrivals[0]

    def target_period_s(self) -> float | None:
        """The MEDIAN interval between noticed targets, or `None`. WINDOW 5.

        `None` means "fewer than `RATE_MIN_SAMPLES` intervals in hand", and
        it is a real state, not a missing value: the consumer is asked for a
        gain from the first tick, and a rate cannot be measured from one
        arrival.

        WHAT HAPPENS BEFORE ENOUGH SAMPLES EXIST, said out loud because it is
        a judgement: `rate_aware_edge_gain` returns 1.0 -- NO BOOST. The
        alternative, boosting until proven unsafe, is the direction that
        produced window 4's hunting, and the cost of being wrong the other
        way is the un-boosted spring, which is exactly what every target
        inside `EDGE_BOOST_R0` gets anyway and what nobody has complained
        about. Three intervals is 0.41 s at window 4's 7.3 Hz and 0.12 s at
        25 Hz -- shorter than the 0.4 s acquire ramp in both cases, so the
        unmeasured window is inside the step the head is already easing.

        MEDIAN, not mean: one long gap (a dropped target, a lost lock, a LAN
        hiccup) must move the estimate without owning it, and the mean is
        owned by a single 30 s gap for the next eight arrivals.
        """
        n = len(self._arrivals)
        if n < RATE_MIN_SAMPLES:
            return None
        ordered = sorted(self._arrivals)
        mid = n // 2
        if n % 2:
            return ordered[mid]
        return 0.5 * (ordered[mid - 1] + ordered[mid])

    def _edge_gain_now(self, raw_gain: float, weight: float) -> float:
        """The edge gain this tick may actually spend. WINDOW 5, one place.

        Applied on the way OUT, in both emission paths, and never on the way
        in: `_last_head_gain` keeps the raw geometric gain so rules 7's "hold
        the last lock's edge boost" still means the boost that lock had, and
        the rate rule is re-evaluated against the rate that holds NOW.
        """
        return rate_aware_edge_gain(
            raw_gain,
            self.target_period_s(),
            weight=weight,
            channels=self._channels,
        )

    def release_target(self, now_iso: str) -> None:
        """Enter WAITING. The release is a DECAY, never a step.

        Rules section 7 calls the step-down "the single most transferable bug
        on the page": a discrete confidence step in a weighted-sum controller
        is visible as a twitch, and "the v2 `gaze` consumer must not step its
        weight when a frame is late". `attention.waiting_weight` is D.1's
        function and this is the caller it was lifted for.

        THE READING OF 4.10.2 THIS MAKES, SAID OUT LOUD because it is a
        judgement and not a transcription: "Releases at once, without waiting
        for a TTL" means the RELEASE PATH starts at once -- it does not mean
        the weight steps to zero in one tick. An explicit release and a TTL
        lapse both enter WAITING; the difference is only that the explicit one
        does not wait out the remaining TTL. Ryan's eye in window 3 is what
        confirms it, and a step here would reintroduce the head ping-pong in
        the one place he is judging the head.
        """
        self._released_at = now_iso
        self.state.target = None
        self._last_target = None
        self._acquired_at = None
        # WINDOW 5: the arrival ring is NOT cleared. A release is not evidence
        # about the rate, and the silence that follows one is measured the
        # moment a target returns -- the gap becomes the next interval, which
        # withholds the boost for the first arrivals after a long absence.
        # That is the right answer and it falls out rather than being cased.

    def _release_hold(self, why: str) -> None:
        hold, self.state.hold = self.state.hold, None
        self.state.local_tracker_suppressed = False
        self.hold_releases += 1
        if hold is not None:
            log.info(
                "gaze hold released (%s): it stood from %s for %d ms",
                why, hold.since, hold.ttl_ms,
            )

    def _waiting_target(self) -> AttentionTarget | None:
        """The three-phase face-lost machine (rules section 7), over v2.

        WAITING for `FACE_LOST_DELAY_S` with the weight decaying LINEARLY
        1.0 -> 0.0; then CALM_HOLD for `CALM_HOLD_S` at weight 0, the head
        drifting home on the rest spring, and NO scanning -- "prevents the
        head from saccading the room when the user briefly looks away (phone
        glance, looking at a screen, side-eye)". Beyond that this returns
        `None` and the idle behaviour is `idle.py`'s.
        """
        if self._released_at is None or self._last_pose is None:
            return None
        if self._now_iso is None:
            return None
        elapsed_ms = _ms_between_or_none(self._released_at, self._now_iso)
        if elapsed_ms is None or elapsed_ms < 0.0:
            return None
        elapsed_s = elapsed_ms / 1000.0
        if elapsed_s >= FACE_LOST_DELAY_S + CALM_HOLD_S:
            return None
        weight = waiting_weight(elapsed_s)
        yaw_deg, pitch_deg = self._last_pose
        head = _head_xyzrpy(yaw_deg, pitch_deg)
        return AttentionTarget(
            head_xyzrpy=head,
            body_yaw=self._spill(head[5]),
            weight=weight,
            source="waiting",
            # Rules 7: "Hold the last lock's edge boost so the WAITING hold
            # weights the head channels consistently with the track it's
            # holding (matters when the face was lost while off-centre)."
            # WINDOW 5: held at the raw gain and rate-limited on the way out,
            # against the DECAYING weight -- as the pull weakens, omega falls
            # and the same boost becomes admissible again.
            head_gain=self._edge_gain_now(self._last_head_gain, weight),
        )

    def _spill(self, head_yaw_rad: float) -> float | None:
        """Body spill, or `None` for "no opinion" when inside the threshold."""
        spill = body_spill_rad(head_yaw_rad)
        return None if spill == 0.0 else spill

    def _target_to_attention(self, target: protocol.Target) -> AttentionTarget:
        head = _head_xyzrpy(target.yaw_deg, target.pitch_deg)
        weight = 1.0
        if self._acquired_at is not None and self._now_iso is not None:
            elapsed = _ms_between_or_none(self._acquired_at, self._now_iso)
            ramp_ms = ACQUIRE_RAMP_S * 1000.0
            if elapsed is not None and 0.0 <= elapsed < ramp_ms:
                weight = smoothstep(elapsed / ramp_ms)
        return AttentionTarget(
            head_xyzrpy=head,
            body_yaw=self._spill(head[5]),
            weight=weight,
            source="gaze",
            head_gain=self._edge_gain_now(edge_gain_from_image(target.image), weight),
        )


def _expired(fn, value, now_iso: str) -> bool:
    """`frames.hold_expired` / `target_expired`, with an unparseable ts safe.

    A malformed `ts` from the brain must not wedge the deadline: the safe
    side is to treat it as expired, because a hold that cannot be measured is
    a hold that cannot be ended, which is invariant 17's failure.
    """
    try:
        return bool(fn(value, now_iso))
    except (ValueError, TypeError):
        return True


def _ms_between_or_none(start: str, end: str) -> float | None:
    try:
        return protocol._ms_between(start, end)
    except (ValueError, TypeError):
        return None


def _iso_plus_ms(now_iso: str, ms: int) -> str | None:
    try:
        when = protocol._parse(now_iso)
    except (ValueError, TypeError):
        return None
    import datetime as _dt

    return protocol.iso_ms(when + _dt.timedelta(milliseconds=max(0, ms)))


__all__ = [
    "ACQUIRE_RAMP_S",
    "ATTENTION_TICK_HZ",
    "BOOSTED_CHANNELS",
    "CALM_HOLD_S",
    "EDGE_BOOST_MAX",
    "EDGE_BOOST_R0",
    "EDGE_BOOST_R1",
    "FACE_LOST_DELAY_S",
    "HOLD_WEIGHT",
    "LOOK_KINDS",
    "SOURCES",
    "SPILL_MAX_FRACTION",
    "SPILL_RANGE_DEG",
    "RATE_MIN_SAMPLES",
    "RATE_WINDOW_N",
    "SPILL_THRESHOLD_DEG",
    "TARGET_GAIN",
    "GazeConsumer",
    "body_spill_rad",
    "edge_gain",
    "edge_gain_from_image",
    "head_spring_omega",
    "max_safe_edge_gain",
    "rate_aware_edge_gain",
    "smoothstep",
    "waiting_weight",
]
