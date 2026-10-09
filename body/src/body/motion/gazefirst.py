"""Gaze is the base pull; an emotion is an additive offset on top of it.

RYAN'S COMPLAINT, 2026-10-09 15:3xZ, which this module is the answer to

    "Let's focus on the head movements, I'm still seeing strange jerky
    motion and the robot is not tracking my face or looking at anything.
    In the original pi app, there as a vector based motion system with
    weight. Movements were only addative force to th motions and they all
    blended. Did we not port that over?"

  The blend WAS ported and it is `bus.ForceBus` -- `pull` / `impulse` /
  `gravity` / `modulate`, weight-averaged per channel and integrated by one
  spring-mass-damper per DOF (`integrator.step`). Nothing was missing. What
  was wrong was the WEIGHTS, and they were wrong deliberately, in writing:

      emotion_specs.py  "weight 2.0 to dominate gaze tracking"   (happy pitch)
      emotion_specs.py  "weight 1.0 dominates gaze's tz ..."     (happy tz)
      voices.py         "the weight high enough to dominate gaze" (the shake)
      voices.py         AttentionVoice.EMOTION_SUPPRESSION = 0.5

  The last of those is the load-bearing one: the gaze voice HALVED ITS OWN
  WEIGHT whenever any emotion was active, so the only voice whose job is
  "look at the person" was the one voice that stood down. Measured at the
  real integrator on 2026-10-09 (47 Hz, head already on the face, the
  emotion then fired, worst |head - face| over 6 s), ELEVEN of the twelve
  rows exceeded 3 deg of facing error:

      curious      55.04 deg      surprised    18.01 deg
      happy        31.60 deg      affectionate 14.87 deg
      focused      30.95 deg      sleepy       12.72 deg
      angry        30.14 deg      excited       9.61 deg
      thinking     24.57 deg      sad           8.21 deg
                                  confused      3.04 deg

  `confused` carries NO motion rules at all and still read 3.04 deg against
  gaze's own 1.56 deg, because EMOTION_SUPPRESSION alone doubles the rest
  spring's undershoot at a 60 deg bearing. That row is the suppression's
  cost with every other variable removed.

WHAT THIS MODULE IS

  The one arithmetic that makes "an emotion can never capture the facing
  channels" a true statement rather than a per-emotion hope. It is NOT a cap
  per emotion: `scale_facing_pulls` is applied once over every facing-channel
  pull a spec evaluation produced, so two pulls on one channel, or two
  concurrent emotions, cannot sum past the bound -- the same reason
  `budget.py` lives in the integrator and not in each writer.

  It scales the pulls TOGETHER by one factor, so an emotion's SHAPE (the
  ratio between its static pose and its oscillation, the phase, the
  frequency) is untouched and only its AUTHORITY moves.

THE TWO FACING CHANNELS, AND THE FOUR THAT ARE DELIBERATELY NOT

  `head.yaw` and `head.pitch` are where the head POINTS. They are bounded.

  * `head.roll` -- `AttentionVoice` does not pull roll at all (it discards
    the roll component on purpose, `voices.py`'s own docstring), so an
    emotion's roll tilt is uncontested and costs the face nothing. Thinking's
    0.40 rad side-tilt and curious's head-cock are untouched.
  * `head.tx/ty/tz` -- translation, bounded by the channels' own soft limits
    (+-0.04 / +-0.04 / +-0.03 m). At a conversational 1 m the whole 0.03 m
    tz range is 1.72 deg of bearing, under the tolerance below, so happy's
    "boing" cannot cost the face more than the tolerance even at full
    authority. Untouched.
  * `body_yaw` -- not the head. Untouched.
  * The MODULATIONS (mass / stiffness / damping) are untouched, which is the
    point of `AttentionVoice`'s own docstring item 1: a sad robot tracks
    sluggishly and an excited one snappily because the emotion reshapes the
    channel the tracking runs through. That IS the blend Ryan is describing
    and it survives this change intact.

THE TOLERANCE, AND WHY IT IS NOT TASTE

  `FACING_TOL_RAD` is the pointing error the gaze loop ALREADY spends by
  design, at the largest bearing the design reaches:

      gaze.TARGET_GAIN = 0.95   -- the old app's `tracking_scale`, "a
          deliberate stability margin we must not spend" against this lens's
          +-5-10 % HFOV tolerance (`gaze.py:103-107`). So every commanded
          bearing is deliberately undershot by 5 %.
      the design's reach = +-60 deg -- `ORIENT_TTL_S` 3.0 s over a +-60 deg
          orient, the figure `budget.py`'s floor-one bound is derived from.

      0.05 * 60 deg = 3.00 deg

  An emotion that adds less than that adds less than the undershoot the
  tracking loop already accepts as invisible, so it cannot be the thing
  Ryan is seeing. The number is ONE tolerance for both channels and is
  derived at the design reach; the REACH used in the bound below is each
  channel's own soft limit, which is a different question (how far the gaze
  voice can command) and so a different number.

THE BOUND, DERIVED

  At steady state `integrator.step` solves `W*(T - p) + r*(0 - p) = 0` for
  the channel, where `W` is the total pull weight, `T` the weight-averaged
  target and `r` the channel's `rest_weight`. With gaze pulling the face at
  `theta` with weight `Wg` and emotion pulls `(T_i, w_i)`:

      p = (Wg*theta + sum w_i*T_i) / (Wg + sum w_i + r)

      p - theta = [ sum w_i*(T_i - theta) - r*theta ] / (Wg + sum w_i + r)

  The `r*theta` term is gaze's OWN pre-existing undershoot (1.56 deg at a
  60 deg bearing, measured) and is not the emotion's to pay. Bounding the
  emotion's term over every bearing the channel can represent
  (|T_i - theta| <= |T_i| + REACH):

      E = sum w_i*(|T_i| + REACH) / (Wg + sum w_i + r)  <=  FACING_TOL_RAD

  so with `M = sum w_i*(|T_i| + REACH)` and `W = sum w_i`, the single scale
  factor that satisfies it is

      s = FACING_TOL_RAD * (Wg + r) / (M - FACING_TOL_RAD * W)

  clamped to 1.0 (no scaling needed when `M <= tol*W`). This is EXACT, not a
  heuristic: it is the solution of `s*M <= tol*(Wg + s*W + r)`.

WHAT IT GUARANTEES, AND THE THREE THINGS IT DOES NOT

  Guaranteed: while gaze is pulling a face at its full designed weight, one
  spec evaluation's facing-channel pulls move the head at most
  `FACING_TOL_RAD` off the face, for ANY bearing inside the channel's soft
  limits and ANY emotion in `EMOTION_SPECS`, present or future.

  NOT guaranteed, said out loud:

  1. **Composition across the two spec-evaluating voices.** `EmotionVoice`
     and `MoodVoice` both evaluate `EMOTION_SPECS` and contribute
     independently, so their facing terms can sum. They are bounded in
     practice by `MoodVoice`'s own reactive crossfade (`cross = 1 - reactive
     alpha`, so a full reactive bump silences the mood). MEASURED at a
     60/15 deg face over four emotion/mood pairs and five reactive alphas:
     the worst total is 3.78 deg at alpha 1.0, which is 0.83x the ONE-voice
     budget -- the composition does not reach the single-voice bound, let
     alone twice it, and `tests/body/motion/test_gaze_first.py` drives it
     across alpha so the day the crossfade changes this goes red rather than
     stale. A single shared accumulator across two voices would make the bus
     order-dependent, which `bus.py:8` guarantees it is not.
  2. **Gaze at less than its full weight.** `Wg` below is the DESIGN weight.
     When the camera worker lowers it (a scan target, a face lost and
     decaying through `attention.waiting_weight`) the emotion's share rises
     and it SHOULD -- that is the blend letting the emotion through as gaze
     lets go. The bound is a statement about a tracked face.
  3. **`spec.custom`.** The escape hatch gets the raw bus and is not routed
     through the collector. No shipped spec uses it (grep: 0 in
     `emotion_specs.py`) and `test_no_shipped_spec_uses_the_custom_hatch`
     fails the day one does.
"""

from __future__ import annotations

import math

from .channels import CH_HEAD_PITCH, CH_HEAD_YAW, build_default_channels

#: The two channels that decide where the head POINTS. Module docstring says
#: why roll, the three translations and body_yaw are not here.
FACING_CHANNELS: tuple[int, ...] = (CH_HEAD_PITCH, CH_HEAD_YAW)

#: `AttentionVoice.BASE_WEIGHT`. Spelled here rather than imported because
#: `voices` imports this module; `test_the_gaze_weight_is_spelled_once`
#: asserts the two equal, the same discipline `budget.py` keeps for the
#: brain's two declared slews. A divergence is a failed test, not a drift.
GAZE_BASE_WEIGHT = 1.5

#: `gaze.TARGET_GAIN` is 0.95, so 0.05 of every commanded bearing is
#: deliberately given up as a stability margin. Spelled, and pinned by
#: `test_the_tolerance_is_the_margin_the_gaze_loop_already_spends`.
GAZE_GAIN_MARGIN = 0.05

#: `budget.py`'s floor-one bound: `ORIENT_TTL_S` 3.0 s over a +-60 deg reach.
#: The bearing the tolerance is derived AT -- not the bearing the bound holds
#: over, which is each channel's own soft limit.
DESIGN_REACH_DEG = 60.0

#: rad. 0.05 * 60 deg = 3.00 deg. The product is never typed out, so the
#: tolerance follows the gain margin and the reach if either moves.
FACING_TOL_RAD = GAZE_GAIN_MARGIN * math.radians(DESIGN_REACH_DEG)


def _reaches() -> dict[int, float]:
    """Each facing channel's soft limit, READ OUT OF THE BUILDER.

    Never copied: `emotion_specs.py`'s own soft-limit crib went stale for
    exactly this reason and now reads the builder too.
    """
    chans = build_default_channels()
    out: dict[int, float] = {}
    for i in FACING_CHANNELS:
        ch = chans[i]
        out[i] = max(abs(ch.soft_lo), abs(ch.soft_hi))
    return out


#: `{CH_HEAD_PITCH: 0.6, CH_HEAD_YAW: 1.6}` as the builder has them today.
FACING_REACH_RAD: dict[int, float] = _reaches()

#: The head-rotation channels' `rest_weight`, read out of the builder for the
#: same reason. All of pitch/yaw share one value today; the max is taken so a
#: future split is bounded by the weakest rest spring, which is the
#: conservative side (a smaller `r` means a smaller allowance).
HEAD_ROT_REST_WEIGHT: float = min(
    build_default_channels()[i].rest_weight for i in FACING_CHANNELS
)


def facing_scale(
    pulls: list[tuple[float, float, float]],
    *,
    reach_rad: float,
    gaze_weight: float = GAZE_BASE_WEIGHT,
    rest_weight: float = HEAD_ROT_REST_WEIGHT,
    tol_rad: float = FACING_TOL_RAD,
) -> float:
    """The single factor every facing pull on one channel is scaled by.

    `pulls` is `[(bus_target, weight, bound_magnitude), ...]` in channel
    units. The third element and not the first is what the bound is computed
    on: for a static pull they are the same number, and for an oscillation
    `bound_magnitude` is the AMPLITUDE while `bus_target` is this tick's
    sample, so one constant factor bounds the whole cycle and the waveform's
    shape is not flattened. Returns a value in (0, 1]: 1.0 when the pulls
    already satisfy the bound, otherwise the exact solution of
    `s*M <= tol*(Wg + s*W + r)` from the module docstring.

    Scaling the pulls TOGETHER is deliberate -- the emotion's shape is the
    ratio between them, and clamping each pull separately would both distort
    the shape and let two pulls sum past the bound.
    """
    if not pulls:
        return 1.0
    total_w = 0.0
    moment = 0.0
    for _target, weight, bound in pulls:
        if weight <= 0.0:
            continue
        total_w += weight
        moment += weight * (abs(bound) + reach_rad)
    if total_w <= 0.0:
        return 1.0
    denom = moment - tol_rad * total_w
    if denom <= 0.0:
        # Even at unbounded weight the pulls cannot reach the tolerance.
        return 1.0
    if tol_rad <= 0.0:
        # A zero tolerance (alpha 0) means no facing authority at all.
        return 0.0
    s = tol_rad * (gaze_weight + rest_weight) / denom
    return 1.0 if s >= 1.0 else s


def scale_facing_pulls(
    collected: dict[int, list[tuple[float, float, float]]],
    alpha: float = 1.0,
) -> dict[int, float]:
    """Per-channel scale factors for one spec evaluation's facing pulls.

    `collected` maps a facing channel index to its
    `[(bus_target, weight, bound_magnitude), ...]`.
    Returns the same keys mapped to the factor the caller multiplies each of
    that channel's weights by before it reaches the bus.

    `alpha` SCALES THE TOLERANCE, and it has to. Without it the bound is on
    the RESULT, so every intensity above a threshold lands on the same
    bounded weight and the emotion's facing offset is intensity-INDEPENDENT:
    measured, `happy`'s pitch bound bites for every alpha above 0.0367, so
    the chin-up would hold a constant 3.00 deg for 96 % of the emotion's life
    and then COLLAPSE when alpha finally crossed under -- a cliff in the one
    place this task exists to remove one, and `MoodVoice`'s 0.35 ambient
    scale would read identically to a full reactive bump. With the tolerance
    scaled, the scale factor comes out constant in alpha (the alphas cancel:
    `tol*a*(Wg+r) / (a*M' - tol*a*W')`), so the facing weight is exactly
    proportional to intensity and the designed fade -- half-life, the
    per-rule `lifetime_s` envelopes, the mood crossfade -- survives intact.
    """
    a = max(0.0, min(1.0, float(alpha)))
    tol = FACING_TOL_RAD * a
    return {
        ch: facing_scale(pulls, reach_rad=FACING_REACH_RAD[ch], tol_rad=tol)
        for ch, pulls in collected.items()
    }


__all__ = [
    "DESIGN_REACH_DEG",
    "FACING_CHANNELS",
    "FACING_REACH_RAD",
    "FACING_TOL_RAD",
    "GAZE_BASE_WEIGHT",
    "GAZE_GAIN_MARGIN",
    "HEAD_ROT_REST_WEIGHT",
    "facing_scale",
    "scale_facing_pulls",
]
