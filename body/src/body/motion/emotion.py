"""Emotion state + spec types.

Two concerns split across this file:

  1. `EmotionState` — the runtime intensities (per-name floats with
     decay). Owned by `MovementManager`, mutated only on the tick
     thread (see §12 of docs/motor-control-rewrite.md).

  2. `EmotionSpec` + its rule types (`Modulation`, `StaticPull`,
     `OscillatingPull`, `Gravity`, `GlobalModulation`) — the declarative
     description of HOW an emotion changes the bus contributions.
     These are evaluated by `EmotionVoice` each tick. The actual
     specs live in `emotion_specs.py` so the data is in one place.

To add or tweak an emotion, edit `emotion_specs.py`. To extend WHAT
an emotion can do (new rule types, new fields), edit this file.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Optional, TYPE_CHECKING

from .channels import CH_BODY_YAW, CH_HEAD_YAW

if TYPE_CHECKING:
    from .bus import ForceBus


# Maximum intensity any single emotion can reach. Sets the cap on bump
# accumulation and the denominator of the normalized α used by
# EmotionVoice.
MAX_INTENSITY = 1.5

# Half-life fallback for any emotion missing from EMOTION_SPECS. Each
# spec carries its own `half_life_s`; this is just the default for
# spec-less emotions (which shouldn't normally happen).
DEFAULT_HALF_LIFE_S = 12.0

# Below this intensity we drop the emotion entirely. Aligned with
# EmotionVoice's alpha-cutoff (alpha < 0.01 skips contribution): at
# intensity = 0.015 the alpha is exactly 0.01, so anything below 0.015
# would contribute nothing — prune instead of keeping dead state alive.
PRUNE_THRESHOLD = 0.015


# `EMOTION_SPECS` lives in `emotion_specs.py`, which imports this
# module's dataclasses — a cycle. Import it lazily on first use and
# cache it module-wide so `EmotionState.decay()` (called every tick)
# doesn't re-run the `import` statement 47×/s (T3.1).
_EMOTION_SPECS_CACHE = None


def _natural_decay_s(name: str, intensity: float) -> float:
    """Seconds for `intensity` to reach `PRUNE_THRESHOLD` at `name`'s half-life."""
    spec = _emotion_specs().get(name)
    hl = spec.half_life_s if spec is not None else DEFAULT_HALF_LIFE_S
    if intensity <= PRUNE_THRESHOLD:
        return 0.0
    return hl * math.log2(intensity / PRUNE_THRESHOLD)


def _emotion_specs():
    """Lazily-imported, cached `EMOTION_SPECS` mapping."""
    global _EMOTION_SPECS_CACHE
    if _EMOTION_SPECS_CACHE is None:
        from .emotion_specs import EMOTION_SPECS
        _EMOTION_SPECS_CACHE = EMOTION_SPECS
    return _EMOTION_SPECS_CACHE


# ---------------------------------------------------------------------
# BRIEF 377, DECISION 146 (body 0.8.15). AN EMOTION NEVER TURNS THE HEAD.
#
# Ryan, 2026-11-06: "the animations shouldn't turn the head in my opinion,
# routations or up and down drops are font, but the face should always face
# the object being looked at". So the three PULL types refuse `head.yaw` at
# construction, and a spec module that names one cannot be imported. A
# `Modulation` of yaw (its mass, stiffness, damping) is not a pull: it
# reshapes the dynamics the tracker runs through and never moves the target,
# so it is allowed. Gestures (`ConfusedShakeVoice`) are voices, not specs, and
# are centred on the gaze target instead.
#
# BRIEF 379, DECISION 147 (body 0.8.16). NOR THE BODY. Ryan, 2026-11-06:
# "emotions should not turn the body". 377 found the integrator does not
# counter-rotate the head for body yaw, and the camera's azimuth is
# `body_yaw + head_yaw` (`manager.py`'s camera pose), so a body turn is a face
# turn. The same three pull types refuse `body_yaw` too, the centre LOCKS
# included (focused's and angry's `StaticPull(CH_BODY_YAW, 0.0, ...)`): the
# only other voices on body yaw are the gaze's and the sound-look's, so a lock
# at 0 kept nothing still and pulled the body off the tracker by up to 20 deg.
# A body-yaw `Modulation` is not a pull and is allowed.
# ---------------------------------------------------------------------


def _refuse_yaw_pull(rule: object, channel: int) -> None:
    if channel == CH_HEAD_YAW:
        raise ValueError(
            f"{type(rule).__name__} on head.yaw: an emotion never turns the "
            "head off what it looks at (decision 146, brief 377); carry the "
            "look on roll, pitch or the antennas instead"
        )
    if channel == CH_BODY_YAW:
        raise ValueError(
            f"{type(rule).__name__} on body_yaw: an emotion never turns the "
            "body (decision 147, brief 379); body yaw is the gaze's and the "
            "tracker's alone, so carry the motion on roll, pitch, the head's "
            "height or the antennas instead"
        )


# ---------------------------------------------------------------------
# Spec rule types — declarative description of an emotion's effects.
#
# Every value in these dataclasses is interpreted at α=1.0 (full
# intensity). EmotionVoice scales by α when evaluating the spec.
# ---------------------------------------------------------------------


@dataclass(frozen=True)
class Modulation:
    """Per-channel mass/stiffness/damping multipliers.

    Each field is an *additive offset* to 1.0, scaled by α:
        mass_mul     = 1 + mass     * α
        stiffness_mul = 1 + stiffness * α
        damping_mul   = 1 + damping  * α

    So mass=1.0 doubles the channel's effective mass at full intensity.
    mass=-0.5 halves it. mass=0 (default) leaves it untouched.

    Channel is one of the CH_* constants from channels.py.
    """
    channel: int
    mass: float = 0.0
    stiffness: float = 0.0
    damping: float = 0.0


@dataclass(frozen=True)
class GlobalModulation:
    """Same as `Modulation` but applied to every channel (head 6 DOFs +
    body yaw + 2 antennas)."""
    mass: float = 0.0
    stiffness: float = 0.0
    damping: float = 0.0


@dataclass(frozen=True)
class StaticPull:
    """Constant target pull. Equivalent to:
        bus.pull(channel, target, weight * α)
    `target` is in channel units (radians for rotation, meters for
    translation). `weight` is the pull authority at α=1.

    `lifetime_s` applies a *fast* linear-fade envelope on top of α.
    Set it when a per-channel pull should expire faster than the
    emotion's overall half_life_s. Example: sad's head-pitch droop
    fades in 3 s so face tracking regains the head; sad's antennas
    keep the full half-life so the droop lingers.
    """
    channel: int
    target: float
    weight: float
    lifetime_s: Optional[float] = None

    def __post_init__(self) -> None:
        _refuse_yaw_pull(self, self.channel)


@dataclass(frozen=True)
class OscillatingPull:
    """Sinusoidal target pull. The voice computes:
        phase   = 2π * freq_hz * t + phase_offset
        if noise_freq_hz > 0:
            phase += noise_amp * sin(2π * noise_freq_hz * t)
        target  = amplitude * shape(phase)
        weight  = base_weight * α
        bus.pull(channel, target, weight)

    `shape` can be:
      - "sin":     standard sin (oscillates ± amplitude)
      - "abs_sin": |sin| (positive-only, "perky bounce" feel; 2× freq visually)

    `noise_freq_hz` + `noise_amp` add a second sinusoid to the PHASE,
    producing irregular oscillation. Useful for "confused" / unsettled
    emotions. Set noise_amp=0 (default) for clean sinusoid.

    `lifetime_s` — same semantics as `StaticPull.lifetime_s`.
    """
    channel: int
    amplitude: float
    freq_hz: float
    weight: float
    phase: float = 0.0
    shape: str = "sin"
    noise_freq_hz: float = 0.0
    noise_amp: float = 0.0
    lifetime_s: Optional[float] = None

    def __post_init__(self) -> None:
        _refuse_yaw_pull(self, self.channel)


@dataclass(frozen=True)
class Gravity:
    """Constant force bias on a channel. Equivalent to:
        bus.gravity(channel, force * α)
    Use for "weight" feel — sad antennas droop, etc.

    `lifetime_s` — same semantics as `StaticPull.lifetime_s`."""
    channel: int
    force: float
    lifetime_s: Optional[float] = None

    def __post_init__(self) -> None:
        _refuse_yaw_pull(self, self.channel)


@dataclass
class EmotionSpec:
    """Declarative behavior for one emotion.

    `name` matches the key in `EMOTION_SPECS` and the string the LLM
    emits in `[EMOTION:name]`. `half_life_s` controls how fast the
    intensity decays after a bump.

    Each rule list is iterated by EmotionVoice. Empty lists are free.

    `custom` is an escape hatch for rules that don't fit the existing
    rule types — receives (t, alpha, bus) and can do anything. Use
    sparingly; new rule types belong in this file alongside the others.
    """
    name: str
    half_life_s: float = 12.0
    global_modulation: Optional[GlobalModulation] = None
    modulations: list[Modulation] = field(default_factory=list)
    static_pulls: list[StaticPull] = field(default_factory=list)
    oscillating_pulls: list[OscillatingPull] = field(default_factory=list)
    gravity_pulls: list[Gravity] = field(default_factory=list)
    custom: Optional[Callable[[float, float, "ForceBus"], None]] = None


# ---------------------------------------------------------------------
# Runtime state
# ---------------------------------------------------------------------


@dataclass
class EmotionState:
    """Mutable state vector tracking active emotions.

    Mutation rules:
      - `bump` / `decay` are called only on the tick thread.
      - `snapshot` is called by voices on the tick thread; it returns
        a shallow copy that the voice may read freely.

    No lock — the command queue serialises all writes through the tick
    thread. See §6.2 of docs/motor-control-rewrite.md.
    """
    intensities: dict[str, float] = field(default_factory=dict)
    # Wall-clock time the emotion was most recently bumped (or set via
    # the debug hold path). Used by per-rule `lifetime_s` envelopes —
    # see `EmotionVoice._envelope`. Pruned in lockstep with
    # `intensities`.
    bump_times: dict[str, float] = field(default_factory=dict)
    #: Names whose FACING channels are withheld for this activation (body
    #: 0.8.10, brief 156(b)). Populated only when the `emotion` frame said
    #: `facing: false` -- a composed social act during an active conversation.
    #: An ABSENT name means today's behaviour, every channel the spec names,
    #: which is what keeps this half independent of the brain's half.
    #: Pruned in lockstep with `intensities`, like `bump_times`.
    no_facing: set[str] = field(default_factory=set)
    #: ONE DECAY PER ACTIVATION (body 0.8.19, brief 475's ruling, decision
    #: 185: "Any peristing pose needs to be subtle"). When a name is bumped
    #: while NOT live, the time its natural half-life decay reaches
    #: `PRUNE_THRESHOLD` is its END. A re-send while it is still live plays
    #: (the intensity rises, the per-rule gestures restart) but does NOT move
    #: the end: from then on the name decays exponentially onto its original
    #: end and is pruned there, so an emotion re-sent every few seconds no
    #: longer holds its tilt for good. A name bumped once is never in
    #: `rebumped` and decays exactly as before (the per-reply tilt, unchanged).
    #: Pruned in lockstep with `intensities`.
    ends: dict[str, float] = field(default_factory=dict)
    rebumped: set[str] = field(default_factory=set)
    last_update: float = 0.0

    def bump(
        self, name: str, delta: float = 0.8, t: float = 0.0, *,
        facing: bool = True,
    ) -> None:
        """Add `delta` to `name`'s intensity, capped at MAX_INTENSITY.

        Time `t` is the wall-clock at the moment of the bump. Decay
        between `last_update` and `t` is applied to all active emotions
        BEFORE the new delta is added — otherwise a bump would land on
        a stale (un-decayed) intensity. With per-tick bumps the
        difference is sub-1%, but cross-tick stacking gets the right
        long-window behaviour.

        If `bump` is called with `t` earlier than `last_update`, we
        keep the existing `last_update` — it's a monotonic clock, so
        out-of-order arrivals shouldn't happen, but defending against
        it cheaply.
        """
        # Apply any pending decay first so the bump adds to the current
        # (decayed) value. decay() updates last_update; if t == last_update
        # the call is a no-op so two bumps in the same tick stack cleanly.
        self.decay(t)
        live = name in self.intensities
        current = self.intensities.get(name, 0.0)
        self.intensities[name] = min(MAX_INTENSITY, current + delta)
        if live and name in self.ends:
            self.rebumped.add(name)
        else:
            self.rebumped.discard(name)
            self.ends[name] = t + _natural_decay_s(name, self.intensities[name])
        # Stamp bump time — used by per-rule fast-decay envelopes (e.g.
        # sad's head-pitch lifetime_s=3 so face tracking gets the head
        # back). Bumps refresh the stamp so re-bumping a fading emotion
        # restarts its lifetime.
        self.bump_times[name] = t
        # The flag is per ACTIVATION, so a re-bump re-states it rather than
        # inheriting the previous one: the same tag can arrive as a composed
        # act (facing withheld) and later as an idle animation (facing full),
        # and a sticky flag would silently flatten the second one. `facing`
        # defaults True so every existing caller keeps today's behaviour.
        if facing:
            self.no_facing.discard(name)
        else:
            self.no_facing.add(name)
        # In the no-intensities case decay() returned early without
        # updating last_update — ensure it's set so the next decay() has
        # a sane reference.
        if t > self.last_update:
            self.last_update = t

    def decay(self, t: float) -> None:
        """Exponentially decay all active intensities by `t - last_update`.

        Half-life is per-emotion from `EMOTION_SPECS[name].half_life_s`,
        defaulting to `DEFAULT_HALF_LIFE_S` for unknown names.
        Intensities under `PRUNE_THRESHOLD` are removed.
        """
        elapsed = t - self.last_update
        if elapsed <= 0.0:
            return
        # `_emotion_specs()` lazily imports + caches EMOTION_SPECS so
        # this per-tick path doesn't re-run an `import` statement (T3.1).
        specs = _emotion_specs()
        for name in list(self.intensities.keys()):
            if name in self.rebumped:
                # Onto the first activation's end, exponentially: the factor
                # that takes the intensity to PRUNE_THRESHOLD exactly at it.
                end = self.ends[name]
                remaining = end - self.last_update
                if t >= end or remaining <= 0.0:
                    self.forget(name)
                    continue
                level = self.intensities[name]
                if level > PRUNE_THRESHOLD:
                    self.intensities[name] = level * (
                        PRUNE_THRESHOLD / level) ** (elapsed / remaining)
                continue
            spec = specs.get(name)
            hl = spec.half_life_s if spec is not None else DEFAULT_HALF_LIFE_S
            self.intensities[name] *= 0.5 ** (elapsed / hl)
            if self.intensities[name] < PRUNE_THRESHOLD:
                self.forget(name)
        self.last_update = t

    def forget(self, name: str) -> None:
        """Drop `name` and everything kept in lockstep with it."""
        self.intensities.pop(name, None)
        self.bump_times.pop(name, None)
        self.no_facing.discard(name)
        self.ends.pop(name, None)
        self.rebumped.discard(name)

    def snapshot(self) -> dict[str, float]:
        """Read-only copy of current intensities. Cheap; no allocations
        in the steady-state empty case."""
        if not self.intensities:
            return {}
        return dict(self.intensities)

    def alpha(self, name: str) -> float:
        """Normalised intensity ∈ [0, 1] used as the multiplier inside
        EmotionVoice's spec evaluation. Convenience for the most common
        access pattern."""
        return min(1.0, self.intensities.get(name, 0.0) / MAX_INTENSITY)

    def dominant(self) -> tuple[str | None, float]:
        """Return (name, intensity) of the strongest active emotion, or
        (None, 0.0) when nothing is active. Used for debug surfacing
        and decision-logging."""
        if not self.intensities:
            return None, 0.0
        name = max(self.intensities, key=self.intensities.__getitem__)
        return name, self.intensities[name]

    def is_active(self) -> bool:
        """True iff any emotion has a non-negligible intensity."""
        return bool(self.intensities)
