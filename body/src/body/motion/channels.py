"""Channel state — one spring-mass-damper per scalar DOF.

The robot's commanded pose decomposes into 9 independent scalar channels:
6 head DOFs (xyz translation + roll/pitch/yaw Euler), body yaw, and two
antenna joint angles. Rotations are bounded well below gimbal-lock range
in normal operation, so Euler is fine and per-channel decoupling is
correct.

Starting parameters are the v0 values from §4.4 of
docs/motor-control-rewrite.md. They're tuned during Phase E/F on
hardware.
"""

from __future__ import annotations

from dataclasses import dataclass


# Channel indices. Use these constants when emitting pulls/impulses/etc.
# from a voice — they're stable across `Channel` storage changes.
CH_HEAD_TX = 0
CH_HEAD_TY = 1
CH_HEAD_TZ = 2
CH_HEAD_ROLL = 3
CH_HEAD_PITCH = 4
CH_HEAD_YAW = 5
CH_BODY_YAW = 6
CH_ANT_LEFT = 7
CH_ANT_RIGHT = 8
N_CHANNELS = 9

CHANNEL_NAMES: list[str] = [
    "head.tx", "head.ty", "head.tz",
    "head.roll", "head.pitch", "head.yaw",
    "body_yaw",
    "ant_left", "ant_right",
]

#: THE FACING CHANNELS: the two that decide where the head POINTS, and so the
#: two an animation must give up if it is not to pull the head off the person
#: the robot is talking to (body 0.8.10, brief 156(b)). This is the BODY's
#: channel vocabulary and it stays here, off the wire: the `emotion` frame
#: carries a boolean (`facing`) and WHICH channels that boolean means is this
#: module's business, so the brain never has to know the body's channel list
#: and the body can re-draw this tuple without a protocol change.
#:
#: The other seven are deliberately NOT here, and each for its own reason:
#:
#:   * `head.roll` -- `AttentionVoice` discards the roll component on purpose
#:     and never pulls this channel, so an emotion's head-cock is uncontested
#:     and costs the face nothing. `thinking`'s side-tilt and `curious`'s cock
#:     are expression, not bearing.
#:   * `head.tx/ty/tz` -- translation, bounded by the channels' own soft
#:     limits (+-0.04 / +-0.04 / +-0.03 m). At a conversational 1 m the whole
#:     0.03 m `tz` range is 1.72 deg of bearing, so `happy`'s "boing" is not
#:     a facing move at any authority.
#:   * `body_yaw` -- the body turning is not the head leaving the face, and
#:     `curious`'s matched body lean is half of what makes the tilt read.
#:   * `ant_left/ant_right` -- antennas. No bearing at all.
#:
#: The MODULATIONS (mass / stiffness / damping) are not channels and are never
#: dropped: a sad robot tracks sluggishly and an excited one snappily because
#: the emotion reshapes the channel the tracking runs through. That is the
#: blend, and it survives `facing: false` intact.
FACING_CHANNELS: tuple[int, ...] = (CH_HEAD_PITCH, CH_HEAD_YAW)


@dataclass
class Channel:
    """A single spring-mass-damper channel.

    `damping_base` isn't here on purpose — damping is computed adaptively
    each tick as `2*sqrt(mass_eff * k_total)` to stay critically damped
    when voice weights change. The `damping_mul` knob on the bus lets
    emotions deliberately over/under-damp a channel.

    `rest` is where the channel sits when no voice is pulling. `rest_weight`
    is a tiny built-in spring weight that keeps the channel "alive" by
    pulling it home — at 0.1, a single voice with weight 1.0 dominates
    (steady state ~91% toward the voice's target). The rest pull also
    contributes to the effective stiffness used for damping calculation.
    """
    p: float = 0.0          # current commanded position
    v: float = 0.0          # current commanded velocity
    mass_base: float = 1.0
    stiffness_base: float = 16.0
    rest: float = 0.0
    rest_weight: float = 0.1
    rate_limit: float = 4.0   # max |v| post-integration
    soft_lo: float = -1.4
    soft_hi: float = 1.4


def build_default_channels() -> list[Channel]:
    """The 9-channel set with starting parameters per §4.4 of the design doc.

    Order MUST match the CH_* index constants. Tested by
    `test_default_channels_match_index_constants`.

    Tuning history:
      v0 had `rest_weight=0.1` on most channels. With voice weights in
      the 0.3–1.0 range this gave the channel ~75–91% of the voice
      target at steady state — visually OK but read as "subtle" in
      practice. Lowering to `0.04` raises the dominant-voice ratio to
      ~88–96% so a `[LOOK:left]` actually visibly moves the head and
      a `[EMOTION:sad]` actually visibly droops the antennas.

      Faster rate limits compensate: voices now reach their targets
      decisively within ~0.5–1 s of activation.
    """
    # Head translation: small range. New rest_weight=0.04 lets voices
    # dominate; rate_limit doubled so big targets are reachable.
    head_t_kwargs = dict(
        mass_base=1.0, stiffness_base=16.0,
        rest=0.0, rest_weight=0.04,
        rate_limit=0.40, soft_lo=-0.04, soft_hi=0.04,
    )
    # Rotation channels all share the same rate_limit (8 rad/s, well
    # under the antenna SDK limit) so face-tracking transients don't
    # cause roll to lag yaw — that'd make the head look "untilted"
    # while turning sideways.
    # Rotation stiffness, raised over successive tuning passes:
    # 16 → 24 (Phase H) → 36. Each bump cuts lag behind a moving face.
    # At gaze pull weight 1.5, ω ≈ √(36*1.54) ≈ 7.4 rad/s → ~0.41s
    # settling (was ~0.5s at k=24, ~0.6s at k=16). Damping is recomputed
    # adaptively each tick as 2√(m·k) — critical at ANY stiffness — so a
    # higher k is pure snappier convergence: no overshoot, no ring. The
    # 36 bump rode on the camera/CPU rework making vision latency low
    # and steady enough to track this hard (docs/cpu-contention-review.md).
    head_r_kwargs = dict(
        mass_base=1.0, stiffness_base=36.0,
        rest=0.0, rest_weight=0.04,
        rate_limit=8.0, soft_lo=-0.6, soft_hi=0.6,
    )

    return [
        # head.tx, head.ty
        Channel(**head_t_kwargs),
        Channel(**head_t_kwargs),
        # head.tz
        Channel(
            mass_base=1.0, stiffness_base=16.0,
            rest=0.0, rest_weight=0.04,
            rate_limit=0.30, soft_lo=-0.03, soft_hi=0.03,
        ),
        # head.roll, head.pitch
        Channel(**head_r_kwargs),
        Channel(**head_r_kwargs),
        # head.yaw — wider range than roll/pitch, same stiffness bump.
        # soft limit at ±1.6 rad (≈92°): the previous ±1.4 (≈80°) was
        # conservative — when tracking_scale rose to 0.95 the head
        # started clamping for faces at the edge of the camera frame.
        # If the SDK daemon has its own hard clamp below this, we just
        # hit that instead; no worse than the previous clamp.
        Channel(
            mass_base=1.0, stiffness_base=36.0,
            rest=0.0, rest_weight=0.04,
            rate_limit=8.0, soft_lo=-1.6, soft_hi=1.6,
        ),
        # body_yaw — heavier (mass=2) and softer (k=8) so body rotation
        # feels weighty but still moves visibly. rest_weight further
        # lowered because body inertia already provides a natural
        # "settle" feel.
        #
        # Soft limit raised 60° → 92° (≈π/2 + a hair). The previous 60°
        # was a conservative initial choice; the SDK imposes no body
        # rotation limit (the dynamixel servo's lower/upper are 0/4095
        # = full 360°), so we can match the head's working envelope
        # and let the body actually catch up to a sustained off-axis
        # face track instead of stopping ~10° short.
        Channel(
            mass_base=2.0, stiffness_base=8.0,
            rest=0.0, rest_weight=0.03,
            rate_limit=3.0, soft_lo=-1.6, soft_hi=1.6,
        ),
        # Antennas — wide range, higher stiffness, lots of room. Rate
        # limit at SDK ceiling minus a small margin (SDK = 8 rad/s).
        #
        # `rate_limit` 7.5 rad/s = 430 deg/s IS NOT THE ANTENNAS' SPEED LIMIT
        # AND NEVER WAS (task 319, 2026-10-30). It is the SDK daemon's clamp
        # mirrored so the daemon's own clamp is not visible as a ratchet, and
        # it never binds: on a step target the speed is the SPRING's, not the
        # limiter's, and the fastest antenna path in the system measures
        # 429.72 deg/s ('excited') -- under it by a hair after years of
        # tuning. Ryan's "the speed limit we put in" is `budget.py`'s
        # `ANTENNA_CAP_DEG_PER_S`, 61.25 deg/s, enforced at `integrator.step`
        # on the post-integration velocity regardless of writer. Two bounds,
        # two meanings; retuning this one is a different change.
        # Soft limit raised ±2.7 → ±3.0 (155° → 172°) so sad's "near-
        # 180° droop" intent can land. If hardware/SDK clamps tighter,
        # we just hit that clamp instead — no worse than the previous
        # ±2.7 cap.
        Channel(
            mass_base=1.0, stiffness_base=25.0,
            rest=0.0, rest_weight=0.04,
            rate_limit=7.5, soft_lo=-3.0, soft_hi=3.0,
        ),
        Channel(
            mass_base=1.0, stiffness_base=25.0,
            rest=0.0, rest_weight=0.04,
            rate_limit=7.5, soft_lo=-3.0, soft_hi=3.0,
        ),
    ]
