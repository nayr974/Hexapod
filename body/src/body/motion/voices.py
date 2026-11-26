"""Voice implementations.

Each voice contributes to the per-tick ForceBus via `contribute(t, dt,
bus, my_factor)`. Optional `suppress(t, sup_dict)` writes into the
suppression dict during pass 1.

This module builds up incrementally across phases:

  Phase B:
    - EmotionVoice          — modulation + pulls + gravity per active emotion
    - SurprisedImpulseVoice — one-shot kick fired on surprised bumps

  Phase C (this file's expansion):
    - BreathingVoice        — idle "alive" oscillation
    - LookVoice             — `[LOOK:dir]` transient pull
    - NodVoice              — VAD-end one-shot pitch dip
    - GazeStandinVoice      — reads camera_worker.get_gaze_baseline() and
                              contributes pulls. Phase F replaces with
                              AttentionVoice reading raw targets.
    - ParkVoice             — basic shutdown / stop_moves voice

  Phase D:
    - SpeechWobbleVoice, ProcessingVoice, ListeningVoice

  Phase F:
    - AttentionVoice (replaces GazeStandinVoice once camera_worker
      becomes a raw-target emitter)

  Phase G:
    - DirectedTurnVoice (richer than the Phase C stub)

  Post-rewrite (2026-06-10):
    - MoodVoice — a change of ambient brain mood → one low arrival that fades

See §5 of docs/motor-control-rewrite.md for the full catalogue.

Naming note: GazeStandinVoice carries the name "AttentionVoice" so that
other voices that suppress it (LookVoice, ParkVoice) don't need to
change when Phase F swaps the implementation. The name is the
suppression key; the class identity is internal.
"""

from __future__ import annotations

import logging
import math
import time
from typing import TYPE_CHECKING, Any, Optional

from .channels import (
    CH_ANT_LEFT,
    CH_ANT_RIGHT,
    CH_BODY_YAW,
    CH_HEAD_PITCH,
    CH_HEAD_ROLL,
    CH_HEAD_TX,
    CH_HEAD_TY,
    CH_HEAD_TZ,
    CH_HEAD_YAW,
    FACING_CHANNELS,
    N_CHANNELS,
)
from .emotion import MAX_INTENSITY, EmotionState
from .emotion_specs import EMOTION_SPECS

if TYPE_CHECKING:
    from .bus import ForceBus


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------
# EmotionVoice — generic spec evaluator
#
# The voice itself is dumb: it walks `EMOTION_SPECS` for each active
# emotion and translates each declarative rule into bus.modulate /
# bus.pull / bus.gravity calls. To add or tweak emotions, edit
# `emotion_specs.py` — no changes here needed.
# ---------------------------------------------------------------------


class EmotionVoice:
    """Single voice that evaluates `EMOTION_SPECS` against the current
    `EmotionState`. Always alive — when no emotions are active, the
    contribute() body returns immediately.

    Reads state via `state.snapshot()` once per tick to avoid holding
    any state-side iterator open during contribute().
    """

    name = "EmotionVoice"

    def __init__(self, state: "EmotionState") -> None:
        self.state = state

    def is_alive(self, t: float) -> bool:
        return True

    def contribute(
        self, t: float, dt: float, bus: "ForceBus", my_factor: float,
    ) -> None:
        if my_factor <= 0.0:
            return
        # Direct read instead of snapshot() — we're on the tick thread,
        # the only mutator. snapshot() would build a fresh dict every
        # tick for no safety gain.
        intensities = self.state.intensities
        if not intensities:
            return

        bump_times = self.state.bump_times
        for name, intensity in intensities.items():
            spec = EMOTION_SPECS.get(name)
            if spec is None:
                continue
            alpha = min(1.0, intensity / MAX_INTENSITY) * my_factor
            if alpha < 0.01:
                continue
            # Wall time of most recent bump for this emotion. Used by
            # per-rule lifetime_s envelopes; falls back to `t` when the
            # state was populated directly (e.g. tests) so the envelope
            # treats the rule as just bumped (full strength).
            bump_t = bump_times.get(name, t)
            # BODY 0.8.10, BRIEF 156(b). A composed social act during an
            # active conversation arrives with `facing: false` on the wire and
            # gives up the two channels that decide where the head POINTS,
            # keeping everything else -- so the act still reads as the act and
            # the head stays on the person being talked to. The default is the
            # empty set, i.e. every channel the spec names, which is this
            # build's behaviour for every other caller.
            _evaluate_spec(
                spec, t, alpha, bus, bump_t,
                skip_channels=(
                    FACING_CHANNELS if name in self.state.no_facing else ()
                ),
            )


def _lifetime_envelope(t: float, bump_t: float, lifetime_s: Optional[float]) -> float:
    """Linear fade from 1.0 at `bump_t` to 0.0 at `bump_t + lifetime_s`.

    Returns 1.0 when `lifetime_s` is None (no fast decay). Negative
    elapsed (bump in the future) is clamped to 1.0 — defensive against
    out-of-order time arrivals.
    """
    if lifetime_s is None:
        return 1.0
    elapsed = t - bump_t
    if elapsed <= 0.0:
        return 1.0
    if elapsed >= lifetime_s:
        return 0.0
    return 1.0 - elapsed / lifetime_s


def _evaluate_spec(
    spec, t: float, alpha: float, bus: "ForceBus", bump_t: float,
    *, skip_channels: tuple[int, ...] = (),
    oscillate: bool = True,
) -> None:
    """Translate one `EmotionSpec` (at the given α) into bus calls.

    `skip_channels` withholds this evaluation's PULLS on the named channels
    (body 0.8.10, brief 156(b): the facing channels of a composed act during
    an active conversation). It is deliberately narrow:

      * PULLS only -- static, oscillating and gravity. The MODULATIONS
        (mass / stiffness / damping) still land on every channel, so a sad
        robot still tracks sluggishly and an excited one snappily. The
        emotion reshapes the channel the tracking runs through; it just does
        not aim it.
      * Empty by default, so every caller that does not pass it gets this
        build's full behaviour. ABSENT MEANS TODAY, at this layer as on the
        wire.

    `oscillate=False` (body 0.8.18, brief 470, decision 180) withholds EVERY
    oscillating pull, at any frequency. Only `MoodVoice` passes it; True, the
    default, is every reactive caller's unchanged behaviour.

    Walks rules in this order: global modulation, per-channel
    modulation, static pulls, oscillating pulls, gravity, then the
    optional `custom` callback. Order doesn't matter for the final
    bus state (everything accumulates), but evaluating modulation
    first keeps the per-tick CPU profile predictable.

    `bump_t` is the wall-clock time the emotion was most recently
    bumped (or refreshed by the hold path). Used to evaluate per-rule
    `lifetime_s` envelopes — see `_lifetime_envelope`.
    """
    # Global modulation — applied to every channel.
    gm = spec.global_modulation
    if gm is not None:
        mass_mul = 1.0 + gm.mass * alpha
        stiffness_mul = 1.0 + gm.stiffness * alpha
        damping_mul = 1.0 + gm.damping * alpha
        for ch in range(N_CHANNELS):
            bus.modulate(
                ch,
                mass_mul=mass_mul,
                stiffness_mul=stiffness_mul,
                damping_mul=damping_mul,
            )

    # Per-channel modulation.
    for mod in spec.modulations:
        bus.modulate(
            mod.channel,
            mass_mul=1.0 + mod.mass * alpha,
            stiffness_mul=1.0 + mod.stiffness * alpha,
            damping_mul=1.0 + mod.damping * alpha,
        )

    # Static pulls — constant target with α-scaled weight, optionally
    # further attenuated by a per-rule fast-decay envelope.
    for p in spec.static_pulls:
        if p.channel in skip_channels:
            continue
        env = _lifetime_envelope(t, bump_t, p.lifetime_s)
        if env <= 0.0:
            continue
        bus.pull(p.channel, target=p.target, weight=p.weight * alpha * env)

    # Oscillating pulls — sinusoidal target with α-scaled weight.
    for osc in (spec.oscillating_pulls if oscillate else ()):
        if osc.channel in skip_channels:
            continue
        env = _lifetime_envelope(t, bump_t, osc.lifetime_s)
        if env <= 0.0:
            continue
        phase = 2.0 * math.pi * osc.freq_hz * t + osc.phase
        if osc.noise_freq_hz > 0.0 and osc.noise_amp != 0.0:
            phase += osc.noise_amp * math.sin(
                2.0 * math.pi * osc.noise_freq_hz * t
            )
        if osc.shape == "abs_sin":
            sample = abs(math.sin(phase))
        else:  # "sin" (default)
            sample = math.sin(phase)
        bus.pull(
            osc.channel,
            target=osc.amplitude * sample,
            weight=osc.weight * alpha * env,
        )

    # Gravity — constant force bias, α-scaled.
    for g in spec.gravity_pulls:
        if g.channel in skip_channels:
            continue
        env = _lifetime_envelope(t, bump_t, g.lifetime_s)
        if env <= 0.0:
            continue
        bus.gravity(g.channel, g.force * alpha * env)

    # Escape hatch for rules that don't fit existing types.
    if spec.custom is not None:
        spec.custom(t, alpha, bus)


# ---------------------------------------------------------------------
# SurprisedImpulseVoice — one-shot, registered by the bump handler
# ---------------------------------------------------------------------


class SurprisedImpulseVoice:
    """Fires a single round of impulses on its first tick, then dies.

    The MovementManager creates one of these in response to an
    `emotion_bump("surprised", delta)` command, alongside writing the
    delta into EmotionState. Separating the one-shot kick from the
    persistent state lets EmotionVoice stay stateless (no "did I
    already fire this?" bookkeeping per tick).

    `intensity` here is the bump delta — bigger surprises kick harder.
    """

    name = "SurprisedImpulseVoice"

    #: TASK 319. The two antenna channels are exempt from the speed budget
    #: while this voice is alive, which is **exactly one tick**: `is_alive`
    #: is `not self._dead` and `contribute` sets `_dead` on every path, so
    #: the integrator collects this lease on the tick the impulse fires and
    #: never again. That is the whole of it, and it is deliberate.
    #:
    #: WHY A LEASE AT ALL FOR ONE TICK. The impulse IS the gesture: a
    #: velocity-space kick of +-5.0 rad/s, measured at the real integrator at
    #: **286.48 deg/s** peak on both antennas, 4.7x the 61.25 deg/s cap. Capped
    #: on its own tick it would not be a kick, it would be a pull -- the "OH!"
    #: becomes a lean. So the kick goes out at full speed and the SETTLE is
    #: capped from the next tick on, which is the ramp-instead-of-snap trade
    #: `budget.py` names. head.pitch and head.tz take no lease because neither
    #: is capped at all.
    #:
    #: The checkable property, same two-way test as the head's two: a finite,
    #: self-terminating gesture (one tick, no envelope to outlive) with a fixed
    #: amplitude the wire cannot name -- `emotion_bump("surprised", delta)`
    #: scales the kick by alpha and cannot ask for a different kick.
    speed_cap_lease = (CH_ANT_LEFT, CH_ANT_RIGHT)

    def __init__(self, intensity: float, t_start: float) -> None:
        # α normalised the same way EmotionVoice does it.
        self.alpha = min(1.0, intensity / MAX_INTENSITY)
        self.t_start = t_start
        self._dead = False

    def is_alive(self, t: float) -> bool:
        return not self._dead

    def contribute(
        self, t: float, dt: float, bus: "ForceBus", my_factor: float,
    ) -> None:
        # Always die after one contribute() — whether we fire or are
        # suppressed. The manager prunes us on the next tick.
        if my_factor > 0.0:
            eff = self.alpha * my_factor
            # Antennas pop outward; head jolts up. v3 HALVES v2's kicks:
            # the fast snap drove the motors near their rate limit, loud
            # enough that the mic/VAD caught the motor noise as speech and
            # fired a (hallucinated) barge-in. Half the kick velocity ≈ half
            # the motor speed, so the throw takes ~twice as long and is much
            # quieter; the held surprised pose (StaticPulls in the spec)
            # still makes the reaction read instead of a subtle flinch.
            bus.impulse(CH_ANT_LEFT, +5.0 * eff)
            bus.impulse(CH_ANT_RIGHT, -5.0 * eff)
            bus.impulse(CH_HEAD_TZ, +0.3 * eff)
            # Plus a quick head jerk back — adds "OH!" energy.
            # -pitch = head up, so a "jerk back" is negative.
            bus.impulse(CH_HEAD_PITCH, -1.5 * eff)
        self._dead = True


# ---------------------------------------------------------------------
# ConfusedShakeVoice — one-shot, finite "no" head-shake
# ---------------------------------------------------------------------


class ConfusedShakeVoice:
    """A short, finite "no" head-shake fired on a `confused` emotion bump.

    Replaces the old `confused` EmotionSpec, whose `oscillating_pulls`
    could not express "a couple of shakes, then stop": OscillatingPull is
    phase-locked to wall-clock `t` (so the shake began mid-cycle) and
    keeps running until the emotion's half-life decays α below the prune
    floor — ~23 s of slowly-shrinking sway at the old half_life_s=4.0.

    This voice owns its own clock instead. Every oscillation is phased
    off `t_start`, so the gesture begins and ends cleanly at center,
    runs for exactly `TOTAL_S`, then dies — no half-life, no tail. Same
    one-shot-transient pattern as NodVoice / SurprisedImpulseVoice.

    The gesture is a brisk left-right head_yaw shake (the "no"), with the
    antenna wag and head-roll tilt carried over from the old `confused`
    spec for the bewildered character. A trapezoidal amplitude envelope
    ramps everything in fast and back out to zero — so the antennas and
    roll, each at its own frequency, also settle cleanly at TOTAL_S
    rather than being cut off mid-swing.
    """

    name = "ConfusedShakeVoice"

    #: TASK 145. head.yaw is exempt from the head-speed budget while this
    #: voice is alive. MEASURED 2026-10-06 at the real integrator, 47 Hz:
    #: this gesture peaks at **335.43 deg/s**, 5.5x above the top of the
    #: entire interval the budget's headroom may legally sit in. Capping it
    #: would not slow the shake, it would delete it -- a 1.8 Hz +-20 deg
    #: shake needs ~230 deg/s to exist at all. The lease is a checkable
    #: property and not a trusted writer: this is a finite, self-terminating
    #: gesture (TOTAL_S = 1.11 s, phased off `t_start`, no half-life, no
    #: tail) whose amplitude the wire cannot name. `budget.py` carries the
    #: residual this leaves -- a start-rate cap, which is brief 145 item 1.
    #:
    #: TASK 319 ADDS THE TWO ANTENNAS, for the same reason and on the same
    #: two-way test. The WAG is the other half of this gesture's character:
    #: 1.25 Hz, +-1.2 rad commanded, measured **134.87 deg/s** peak at the
    #: real integrator -- 2.2x the 61.25 deg/s antenna cap. At the cap the
    #: antennas would travel 0.43 rad of a 1.25 Hz half-period against a
    #: commanded 1.2, so the bewildered wag would read as a slow lean while
    #: the head shook. The gesture is finite and self-terminating (TOTAL_S =
    #: 1.11 s, every channel phased off `t_start` under one trapezoidal
    #: envelope that lands each of them back at centre) and its amplitude is
    #: not on the wire, which is the property the lease is granted on.
    speed_cap_lease = (CH_HEAD_YAW, CH_ANT_LEFT, CH_ANT_RIGHT)

    # --- Yaw "no" shake ------------------------------------------------
    # Exactly N_CYCLES full cycles: TOTAL_S works out to 1.11 s and the
    # yaw lands back at sin(2π·2.0) = 0, i.e. dead center. 1.8 Hz sits
    # near the yaw channel's natural frequency at YAW_WEIGHT, so the head
    # can actually follow at amplitude instead of attenuating hard.
    YAW_FREQ_HZ = 1.8
    N_CYCLES = 2.0
    TOTAL_S = N_CYCLES / YAW_FREQ_HZ          # 1.11 s
    # At ~1.8 Hz the spring-mass-damper channel only tracks a fraction of
    # the commanded target, so the target amplitude is deliberately large
    # and the weight high enough to dominate gaze. Net visible swing is
    # roughly ±20–25°; tune on hardware — the exact gain depends on
    # whether gaze is also pulling yaw at the time.
    YAW_AMPLITUDE = 1.1
    YAW_WEIGHT = 3.0

    # --- Antenna wag + head-roll tilt (kept from the old `confused`) ---
    ANT_AMPLITUDE = 1.2
    ANT_FREQ_HZ = 1.25
    ANT_WEIGHT = 0.7
    ROLL_AMPLITUDE = 0.45
    ROLL_FREQ_HZ = 1.0
    ROLL_WEIGHT = 0.4

    # --- Amplitude envelope -------------------------------------------
    # Trapezoid over the normalised run: a quick ramp-in keeps the first
    # shake decisive, a longer ramp-out winds the gesture down and brings
    # every channel (each at its own frequency) back to center by the
    # end. The envelope scales the oscillation AMPLITUDE; pull weight
    # stays full for the whole burst — so the voice actively drives each
    # channel back to center as it closes, rather than relying on another
    # voice (gaze, rest spring) to catch an abandoned channel.
    RAMP_IN_FRAC = 0.10
    RAMP_OUT_FRAC = 0.30
    #: BRIEF 377: THE YAW'S PHASE, set so the shake's MEAN is its centre.
    #: Under the 0.10 / 0.30 trapezoid two cycles of sin(2*pi*f*t) do not
    #: cancel (the second is wound down harder than the first was wound up),
    #: and the commanded "no" had a mean of +4.58 deg (at alpha 1): the shake
    #: leaned to one side of what it was shaking at. A phase offset phi
    #: zeroes it: the mean of env(u) * sin(4*pi*u + phi) is
    #: cos(phi) * S + sin(phi) * C with S, C the envelope's sine and cosine
    #: moments, so phi = atan(-S / C), computed below from the envelope
    #: itself and not typed. The envelope is unchanged (0 at both ends, so
    #: the phase adds no step at the start and the wind-down still lands the
    #: head on the centre), and so are the antennas and the roll.
    YAW_PHASE_RAD: float = 0.0          # set after the class body

    def __init__(
        self,
        intensity: float,
        t_start: float,
        *,
        gaze: Optional[Any] = None,
        start_yaw: float = 0.0,
    ) -> None:
        # α normalised the same way EmotionVoice does it — a stronger
        # bump shakes harder.
        self.alpha = min(1.0, intensity / MAX_INTENSITY)
        self.t_start = t_start
        # BRIEF 377, DECISION 146: the "no" is a gesture AT what the robot
        # looks at, not a turn away from it. It is centred on the gaze
        # target -- `gaze` is the same `camera_worker` duck type
        # `AttentionVoice` reads, asked every tick so a moving target is
        # followed through the shake -- and, with no target, on the yaw
        # the head held when the shake fired (`start_yaw`). It used to be
        # centred on 0.0, the body's straight ahead, at weight 3.0 against
        # gaze's 0.75, which pulled the face up to half the bearing off a
        # person standing to one side.
        self._gaze = gaze
        self._start_yaw = float(start_yaw)

    def _centre_yaw(self) -> float:
        if self._gaze is not None:
            try:
                tgt = self._gaze.get_attention_target()
            except Exception:  # noqa: BLE001 -- AttentionVoice logs this one
                tgt = None
            if (tgt is not None and tgt.weight > 0.0
                    and tgt.head_xyzrpy is not None):
                return float(tgt.head_xyzrpy[5])
        return self._start_yaw

    def is_alive(self, t: float) -> bool:
        return (t - self.t_start) < self.TOTAL_S

    def _envelope(self, u: float) -> float:
        """Trapezoidal amplitude envelope over the normalised run u ∈ [0, 1]."""
        if u < self.RAMP_IN_FRAC:
            return u / self.RAMP_IN_FRAC
        if u > 1.0 - self.RAMP_OUT_FRAC:
            return max(0.0, (1.0 - u) / self.RAMP_OUT_FRAC)
        return 1.0

    def contribute(
        self, t: float, dt: float, bus: "ForceBus", my_factor: float,
    ) -> None:
        if my_factor <= 0.0:
            return
        elapsed = t - self.t_start
        if elapsed < 0.0 or elapsed >= self.TOTAL_S:
            return
        gate = self.alpha * my_factor          # weight scaler (constant)
        if gate <= 0.0:
            return
        # Envelope scales the oscillation AMPLITUDE — weight stays full,
        # so the shake holds authority over its channels right up to the
        # end and drives them back to center as the envelope closes.
        env = self._envelope(elapsed / self.TOTAL_S)

        # Yaw "no" shake — phased off t_start; the envelope is 0 there, so
        # it starts on the centre, and the centre is the gaze target
        # (brief 377). YAW_PHASE_RAD makes the commanded mean the centre.
        yaw = self._centre_yaw() + env * self.YAW_AMPLITUDE * math.sin(
            2.0 * math.pi * self.YAW_FREQ_HZ * elapsed + self.YAW_PHASE_RAD
        )
        bus.pull(CH_HEAD_YAW, target=yaw, weight=self.YAW_WEIGHT * gate)

        # Antenna wag — 180° out of phase, wagging in opposition.
        ant = env * self.ANT_AMPLITUDE * math.sin(
            2.0 * math.pi * self.ANT_FREQ_HZ * elapsed
        )
        bus.pull(CH_ANT_LEFT,  target=+ant, weight=self.ANT_WEIGHT * gate)
        bus.pull(CH_ANT_RIGHT, target=-ant, weight=self.ANT_WEIGHT * gate)

        # Head-roll tilt reinforcing the "what?" shake.
        roll = env * self.ROLL_AMPLITUDE * math.sin(
            2.0 * math.pi * self.ROLL_FREQ_HZ * elapsed
        )
        bus.pull(CH_HEAD_ROLL, target=roll, weight=self.ROLL_WEIGHT * gate)


def _zero_mean_phase(voice_cls) -> float:
    """The yaw phase that makes the "no" shake's commanded mean its centre.

    Midpoint sums of the envelope's sine and cosine moments over the shake's
    N_CYCLES; of the two roots of tan(phi) = -S / C the one nearer zero, so
    the gesture keeps its start-to-the-left-or-right character.
    """
    n = 4000
    cycles = voice_cls.N_CYCLES
    s = c = 0.0
    for k in range(n):
        u = (k + 0.5) / n
        e = voice_cls._envelope(voice_cls, u)
        s += e * math.sin(2.0 * math.pi * cycles * u)
        c += e * math.cos(2.0 * math.pi * cycles * u)
    return math.atan(-s / c)


ConfusedShakeVoice.YAW_PHASE_RAD = _zero_mean_phase(ConfusedShakeVoice)


# ---------------------------------------------------------------------
# BreathingVoice — continuous low-weight idle oscillation
# ---------------------------------------------------------------------


class BreathingVoice:
    """Tiny sinusoidal head bob and antenna sway. Always alive.

    Weight is deliberately low (~0.05) so any other voice with weight
    ≥0.2 drowns this out without explicit suppression. The point of the
    voice is to keep the robot looking "alive" during long idle
    stretches; an emotion or look gesture should override it cleanly.

    Rest-depth modulation (the doze feature): as the body sinks
    (`set_rest_depth`), breathing SLOWS (z frequency halves toward
    depth 1) and DEEPENS (amplitude up ~50%), and the antenna sway
    fades out — hanging antennas don't wag. Phase is integrated (not
    `f·t`) so a frequency change never causes a phase-jump twitch.

    AND SINCE TASK 134 IT IS ALSO SUPPRESSED BY DEPTH, so at depth 1 this
    voice contributes NOTHING: Ryan, 2026-10-02 (RYAN-DECISIONS 34), "I'd
    rather the robot be totally silent while sleeping and if there is any
    sleeping effect it should be removed." The re-shaping above still applies
    on the way down -- breathing slows and deepens as she sinks -- and then
    stops, rather than continuing slower for ever. The measured cost of not
    stopping was 0.300 sends/s on a resting robot (08:07:38Z to 08:09:08Z),
    which is this voice's `head.tz` crossing the 1 mm send dedup.
    """

    name = "BreathingVoice"

    # Z bob: ~0.1 Hz, amplitude ~12 mm at full weight (v2 — was 5 mm).
    Z_AMPLITUDE = 0.012
    Z_FREQUENCY = 0.1
    # Antenna sway: ~0.5 Hz, opposing phase. v2 doubles amplitude.
    ANT_AMPLITUDE = math.radians(30.0)
    ANT_FREQUENCY = 0.5
    # Low weight so other voices easily dominate — kept low even after
    # v2 boosts because breathing should never compete with intent.
    WEIGHT = 0.08

    def __init__(self) -> None:
        self._rest_depth = 0.0
        self._z_phase = 0.0
        self._ant_phase = 0.0
        #: Body 0.8.22, brief 629: `() -> (rate_mul, depth_mul)`, the held
        #: mood's pace of breathing (`MoodVoice.breath`). None is 1x, 1x.
        self.pace = None

    def set_rest_depth(self, depth: float) -> None:
        """0..1 doze depth (tick thread, via the manager's rest dispatch)."""
        self._rest_depth = max(0.0, min(1.0, float(depth)))

    def is_alive(self, t: float) -> bool:
        return True

    def contribute(
        self, t: float, dt: float, bus: "ForceBus", my_factor: float,
    ) -> None:
        if my_factor <= 0.0:
            return
        d = self._rest_depth
        rate, depth = self.pace() if self.pace is not None else (1.0, 1.0)
        # Integrated phase: continuous through frequency changes (the rest
        # depth's and, since brief 629, the mood's pace).
        self._z_phase += 2.0 * math.pi * self.Z_FREQUENCY * (1.0 - 0.5 * d) * rate * dt
        self._ant_phase += 2.0 * math.pi * self.ANT_FREQUENCY * rate * dt
        w = self.WEIGHT * my_factor
        z = self.Z_AMPLITUDE * (1.0 + 0.5 * d) * depth * math.sin(self._z_phase)
        bus.pull(CH_HEAD_TZ, target=z, weight=w)
        sway = self.ANT_AMPLITUDE * (1.0 - d) * math.sin(self._ant_phase)
        # Opposing phase between antennas — gentle "alive" wobble.
        bus.pull(CH_ANT_LEFT, target=+sway, weight=w)
        bus.pull(CH_ANT_RIGHT, target=-sway, weight=w)


# ---------------------------------------------------------------------
# The held posture of the felt mood (body 0.8.22, brief 629)
# ---------------------------------------------------------------------

#: The mind's resting valence (`mind.mood.BASE_V`, rule 1) and the centre of
#: its arousal (`mind.mood.CIRC_CENTER`, rule 4): the mood that holds no
#: posture. Carried as numbers (the body imports nothing of the brain's) and
#: held equal to the mind's by test.
POSTURE_NEUTRAL_V = 0.28
POSTURE_NEUTRAL_A = 0.42
#: The felt scale's ends (`V_FLOOR`/`V_CEIL`, `A_FLOOR`/`A_CEIL`): a valence or
#: arousal at an end is a full posture that way.
POSTURE_V_LO, POSTURE_V_HI = -0.5, 1.0
POSTURE_A_LO, POSTURE_A_HI = 0.0, 1.0
#: The dominant tag's strength makes a mood plainer: up to this much more.
POSTURE_TAG_GAIN = 0.5
#: Carriage (height and pitch) is mostly valence, a little arousal; the lean
#: is mostly arousal, a little valence: sour and quiet sinks and draws back,
#: sour and keyed up sinks and leans in, bright and lively rises and leans in.
POSTURE_CARRIAGE_W = (0.7, 0.3)
POSTURE_LEAN_W = (0.3, 0.7)
#: At a full posture (metres, radians). HEIGHT and LEAN carry what reads
#: across the room; PITCH is held inside decision 185's band ("any persisting
#: pose needs to be subtle": with no reply emotion the head holds within about
#: 3 degrees, 0.05 rad, of its look) and roll is never touched (decision 184).
POSTURE_TZ_M = 0.015
POSTURE_TX_M = 0.012
POSTURE_PITCH_RAD = 0.045
#: The antennas take part and the posture reads without them: a small,
#: equal and mirrored lift or droop. The right antenna is a hardware fault
#: (decision 226) and is never driven harder than the left.
POSTURE_ANT_RAD = 0.25
#: The pace of idle motion: breathing rate and depth, and the head channels'
#: damping (a keyed-up head moves briskly, a low one heavily).
POSTURE_BREATH_RATE = 0.4
POSTURE_BREATH_DEPTH = 0.3
POSTURE_DAMPING = 0.25
POSTURE_DAMPING_RANGE = (0.85, 1.25)
#: The head channels the posture's pace modulates.
POSTURE_HEAD_CHANNELS = (CH_HEAD_TX, CH_HEAD_TY, CH_HEAD_TZ,
                         CH_HEAD_ROLL, CH_HEAD_PITCH, CH_HEAD_YAW)


def _unit(x: float, centre: float, lo: float, hi: float) -> float:
    """`x` as -1..1 around `centre`, each side scaled to its own end."""
    if x >= centre:
        return min(1.0, (x - centre) / max(1e-9, hi - centre))
    return max(-1.0, (x - centre) / max(1e-9, centre - lo))


def mood_posture(valence: float, arousal: float, intensity: float = 0.0) -> dict:
    """BRIEF 629: the posture the felt mood holds, as offsets and paces.

    A function of the felt valence and arousal (each -1..1 around the mind's
    rest, `_unit`) and the dominant tag's strength (0..1, which makes a mood
    up to `POSTURE_TAG_GAIN` plainer): carriage `c` raises the head and tips
    it up (+tz, -pitch, since +pitch is down), the lean `l` brings it forward
    (+tx), and arousal sets the pace. Linear, so a mild mood is a hint and a
    strong one plain: a tenth of the valence scale over rest is about 1.5 mm,
    the floor with low energy and a strong tag is the full 15 mm down, 12 mm
    back and 2.6 degrees down. Antennas mirrored and equal (decision 226)."""
    dv = _unit(float(valence), POSTURE_NEUTRAL_V, POSTURE_V_LO, POSTURE_V_HI)
    da = _unit(float(arousal), POSTURE_NEUTRAL_A, POSTURE_A_LO, POSTURE_A_HI)
    gain = 1.0 + POSTURE_TAG_GAIN * max(0.0, min(1.0, float(intensity)))
    cw, ca = POSTURE_CARRIAGE_W
    lv, la = POSTURE_LEAN_W
    c = max(-1.0, min(1.0, gain * (cw * dv + ca * da)))
    lean = max(-1.0, min(1.0, gain * (lv * dv + la * da)))
    pace = max(-1.0, min(1.0, gain * da))
    lo, hi = POSTURE_DAMPING_RANGE
    return {
        "tz": POSTURE_TZ_M * c,
        "pitch": -POSTURE_PITCH_RAD * c,
        "tx": POSTURE_TX_M * lean,
        "ant_left": POSTURE_ANT_RAD * c,
        "ant_right": -POSTURE_ANT_RAD * c,
        "breath_rate": 1.0 + POSTURE_BREATH_RATE * pace,
        "breath_depth": 1.0 + POSTURE_BREATH_DEPTH * abs(c),
        "damping": max(lo, min(hi, 1.0 - POSTURE_DAMPING * pace)),
    }


#: The posture with no mood: every offset 0, every pace 1x.
POSTURE_NONE = mood_posture(POSTURE_NEUTRAL_V, POSTURE_NEUTRAL_A, 0.0)

#: BRIEF 629r (body 0.8.24): the held posture is REVERTED. Ryan, on body
#: 0.8.23: "The robot just jerked quickly to an unexpected pose and is now
#: stuck looking up and right when a [EMOTION:happy] tag was used". Until the
#: cause is fixed (brief 629c) MoodVoice holds no posture: no equilibrium
#: offset, no damping modulation, no breathing pace; the arrival gesture on a
#: tag change plays exactly as on body 0.8.21. The frame's valence and
#: arousal still reach `set_mood` and `mood_posture` still computes, so 629c
#: brings the posture back by turning this on with its fix.
HOLD_MOOD_POSTURE = False


# ---------------------------------------------------------------------
# MoodVoice — ambient mood → a held posture and a low arrival that fades
# ---------------------------------------------------------------------


class MoodVoice:
    """The brain's ambient mood: a held POSTURE, and a low ARRIVAL that fades.

    The brain broadcasts a `mood` frame (dominant A1 episode tag +
    intensity, and the felt valence and arousal) on robot connect and on
    every change of its mood row (brief 629: no knob; ~15 min ticks plus
    every event's push). This voice evaluates the SAME `EMOTION_SPECS`
    entry as a reactive emotion would, scaled down -- but only when the
    dominant mood CHANGES, and only for as long as a reactive emotion's
    decay lasts.

    A MOOD ARRIVES AND FADES; THE BODY HOLDS NOTHING (body 0.8.19, brief 475,
    decisions 180, 181 and 184). 470 took the motion out of a held mood and
    left its STATIC pulls held for good, so a mood whose spec cocks the head
    (curious's roll 0.15, thinking's 0.40) was a head tilted for as long as
    the mood lasted -- Ryan: "the robot's head is now tilted right basically
    100% of the time". Decision 180: "The emotions were to decay"; 181: "Maybe
    it triggers every so often, instead of a persistant movement". So:

      1. A change of dominant mood -- the pushed TAG differs from the tag
         held, intensity ignored; None -> tag counts, a re-send of the same
         tag does not -- starts ONE arrival. The arrival is a private
         `EmotionState` bumped with the mood (intensity x `MAX_INTENSITY`)
         at the change: its envelope is that state's own exponential decay
         at the spec's `half_life_s`, pruned at `PRUNE_THRESHOLD`, which is
         the reactive `[EMOTION:x]` decay itself, same shape and length,
         not a copy of it. The spec's per-rule `lifetime_s` gestures run
         from the change time as before.
      2. `AMBIENT_SCALE` caps it at a fraction of a reactive emotion -- a low
         arrival, not a performance -- and still no `OscillatingPull` at any
         frequency (`oscillate=False`, brief 470): static pulls, gravity,
         modulation and the arrival gesture only.
      3. Once the arrival has decayed the voice contributes ZERO until the
         dominant mood changes again; a refresh of the same mood plays
         nothing.
      4. Reactive crossfade, unchanged: the arrival scales by (1 - reactive
         dominant alpha), so a live `[EMOTION:x]` bump owns the stage alone.

    The mood's other occasion (467's `mood_emotion`: the brain opens an
    unprompted line with the mood's tag as its `[EMOTION:x]`) is the reactive
    path's, through `EmotionVoice`, and is untouched here.

    AND THE BODY HOLDS A POSTURE FOR THE FELT MOOD (body 0.8.22, brief 629,
    decision 231: "more noticable"). The frame's valence and arousal, read
    and dropped until now, and the dominant tag's strength set a posture
    (`mood_posture`): head height and pitch, a lean, the pace of breathing and
    of idle motion. It is held, continuously, as an equilibrium OFFSET
    (`ForceBus.offset`) under every other voice -- the look still aims the
    head and a reply's emotion still plays, all of it from the posture -- and
    it is not crossfaded by a reactive emotion. It eases toward each frame
    over `EASE_S`, fades with the rest depth (a sleeping robot holds the doze
    pose alone), is suppressed with the rest of this voice by a park, and
    eases back to none when no frame has come for `STALE_S` (a brain that
    has gone must not leave the robot slumped). A frame with no valence (a
    v1 brain) holds none. No roll, pitch inside decision 185's band.
    """

    name = "MoodVoice"

    # Fraction of a full-intensity emotion at mood intensity 1.0.
    AMBIENT_SCALE = 0.35
    #: BRIEF 629: the mind's rest, where no posture is held (`mood_posture`).
    NEUTRAL_VALENCE = POSTURE_NEUTRAL_V
    NEUTRAL_AROUSAL = POSTURE_NEUTRAL_A
    #: The posture's time constant toward each frame: a shift reads as a
    #: settling, not a jump.
    EASE_S = 3.0
    #: No frame for this long and the posture eases back to none. The brain
    #: pushes on every change and the mind ticks every 15 minutes.
    STALE_S = 45 * 60.0
    #: Below this on every offset the eased posture IS none.
    POSTURE_EPS = 1e-5

    def __init__(self, emotion_state: "EmotionState") -> None:
        self._emotion_state = emotion_state
        self._tag: Optional[str] = None
        self._intensity = 0.0
        self._set_t = 0.0          # last refresh
        self._change_t = 0.0       # last dominant-tag change (arrival start)
        # The arrival: a reactive emotion's own decay, bumped at the change.
        self._arrival = EmotionState()
        #: BRIEF 629: the posture the last frame asked for (None: none), the
        #: eased posture held now (None: none), when the frame came, and the
        #: rest depth it fades with.
        self._posture_target: Optional[dict] = None
        self._posture: Optional[dict] = None
        self._posture_t: Optional[float] = None
        self._rest_depth = 0.0

    def set_mood(self, tag: Optional[str], intensity: float, t: float,
                 *, valence: Optional[float] = None,
                 arousal: Optional[float] = None) -> None:
        """Update the mood. Called on the tick thread via the manager's
        command queue. A change of tag starts one arrival; a refresh of the
        same tag only updates the stored intensity. `tag=None` clears.

        BRIEF 629: `valence` and `arousal` (the frame's felt mood) set the
        held posture; None for either holds none."""
        try:
            level = max(0.0, min(1.0, float(intensity)))
        except (TypeError, ValueError):
            level = 0.0
        if tag != self._tag:
            self._change_t = t
            self._arrival = EmotionState()
            if tag is not None and level > 0.0:
                self._arrival.bump(tag, level * MAX_INTENSITY, t)
        self._tag = tag
        self._intensity = level
        self._set_t = t
        try:
            v = float(valence) if valence is not None else None
            a = float(arousal) if arousal is not None else None
        except (TypeError, ValueError):
            v = a = None
        if v is None or a is None or not (math.isfinite(v) and math.isfinite(a)):
            self._posture_target = None
        else:
            self._posture_target = mood_posture(v, a, level if tag is not None else 0.0)
        self._posture_t = t

    def set_rest_depth(self, depth: float) -> None:
        """0..1 doze depth (tick thread, the manager's rest dispatch)."""
        self._rest_depth = max(0.0, min(1.0, float(depth)))

    def posture(self) -> dict:
        """The posture held now (eased), or `POSTURE_NONE`."""
        return dict(self._posture) if self._posture is not None else dict(POSTURE_NONE)

    def breath(self) -> tuple[float, float]:
        """`(rate_mul, depth_mul)` for `BreathingVoice.pace`."""
        p = self._posture
        if p is None:
            return 1.0, 1.0
        return p["breath_rate"], p["breath_depth"]

    def is_alive(self, t: float) -> bool:
        return True   # always registered; silent outside an arrival

    def _ease_posture(self, t: float, dt: float) -> None:
        target = self._posture_target
        if (target is not None and self._posture_t is not None
                and t - self._posture_t > self.STALE_S):
            target = None
        if target is None and self._posture is None:
            return
        goal = target if target is not None else POSTURE_NONE
        cur = self._posture if self._posture is not None else dict(POSTURE_NONE)
        k = 1.0 - math.exp(-max(0.0, dt) / self.EASE_S)
        self._posture = {key: cur[key] + (goal[key] - cur[key]) * k for key in goal}
        if target is None and all(
                abs(self._posture[key] - POSTURE_NONE[key]) < self.POSTURE_EPS
                for key in POSTURE_NONE):
            self._posture = None

    def _hold_posture(self, bus: "ForceBus", f: float) -> None:
        p = self._posture
        if p is None or f <= 0.0:
            return
        bus.offset(CH_HEAD_TZ, p["tz"] * f)
        bus.offset(CH_HEAD_TX, p["tx"] * f)
        bus.offset(CH_HEAD_PITCH, p["pitch"] * f)
        bus.offset(CH_ANT_LEFT, p["ant_left"] * f)
        bus.offset(CH_ANT_RIGHT, p["ant_right"] * f)
        damping = 1.0 + (p["damping"] - 1.0) * f
        if damping != 1.0:
            for ch in POSTURE_HEAD_CHANNELS:
                bus.modulate(ch, damping_mul=damping)

    def contribute(
        self, t: float, dt: float, bus: "ForceBus", my_factor: float,
    ) -> None:
        if my_factor <= 0.0:
            return
        # BRIEF 629: the held posture, under everything, faded by the doze.
        # BRIEF 629r: NOT HELD (`HOLD_MOOD_POSTURE`), so `posture()` stays
        # `POSTURE_NONE`, no offset reaches the bus and `breath()` is 1x, 1x:
        # this voice is the arrival alone, as on body 0.8.21.
        if HOLD_MOOD_POSTURE:
            self._ease_posture(t, dt)
            self._hold_posture(bus, my_factor * (1.0 - self._rest_depth))
        if self._tag is None:
            return
        spec = EMOTION_SPECS.get(self._tag)
        if spec is None:
            return
        self._arrival.decay(t)
        envelope = self._arrival.alpha(self._tag)
        if envelope <= 0.0:
            return
        # Reactive crossfade -- a live emotion bump takes the stage alone.
        cross = 1.0
        name, _ = self._emotion_state.dominant()
        if name is not None:
            cross = max(0.0, 1.0 - self._emotion_state.alpha(name))
        alpha = envelope * self.AMBIENT_SCALE * cross * my_factor
        if alpha < 0.01:
            return
        _evaluate_spec(
            spec, t, alpha, bus, self._change_t, oscillate=False,
        )


# ---------------------------------------------------------------------
# RestingVoice — the doze body (brain `rest` frame → depth-scaled pose)
# ---------------------------------------------------------------------


class RestingVoice:
    """The doze body. Consumes the brain's `rest` frame — a continuous
    depth 0..1 plus the one `resting` boolean — and renders the whole
    behavioral arc from the gradient (no staged scripts):

      * pose — head SINKS (−tz) and tilts slightly UP (negative pitch,
        overcoming the +5° head-down send offset), antennas droop
        outward (left −, right +; the sleepy-spec signs); all pulls
        scale with depth, so it settles progressively.
      * heaviness — damping↑ / stiffness↓ on the head channels scale
        with depth, so anything still moving while drowsy (a glance, a
        look command) executes slower. Same modulate idiom as emotions.
      * suppression — attention/reaction/listening voices fade with
        (1 − depth): glances get lazy, the listening perk turns
        half-hearted, and at full depth they're silent.
      * one-shots, each latched once per doze cycle (the MoodVoice
        trial's lesson — no repetitive tics): a yawn-stretch at drowsy
        onset, nod-off drift+catch cycles while fighting it, a settle
        sigh as the resting pose lands, and a trigger-shaped rouse on
        wake (fast for a name/arrival, gentle for a self-wake).
      * surface / settle — when the Inner Voice deliberates while she
        dozes, a `surface` event HALF-rouses the body (head lifts partway
        toward the drowsy pose, antennas STAY down) so the decision is
        visible; a `settle` sinks it back, a `wake` full-rouses. This is
        a pure overlay: the brain leaves W/depth untouched, so a declined
        turn drifts back rather than re-descending.

    The commanded depth is EASED locally, so waking is a rouse rather
    than a snap, and a stir (brain drops depth a notch) shows as the
    body easing up a touch. Staleness fail-AWAKE: the brain keepalives
    the frame while dozing; with nothing heard for STALE_AFTER_S the
    target eases to awake — a dead brain can't pin the body asleep.
    """

    name = "RestingVoice"

    #: TASK 134 ITEM 1, AND BREATHING IS IN IT NOW BY RYAN'S WORD. He said on
    #: 2026-10-02 (RYAN-DECISIONS 34): "I'd rather the robot be totally silent
    #: while sleeping and if there is any sleeping effect it should be removed."
    #: Measured first, 08:07:38Z to 08:09:08Z with the robot resting at both
    #: ends: `sends_attempted` +27 in 90 s, **0.300/s**, which is the breathing
    #: voice's `head.tz` crossing the 1 mm send dedup about once every three
    #: seconds. No sleep sound effect existed to remove (eleven banks); the
    #: noise was the MOTION, and this is where it stops.
    SUPPRESS_TARGETS = (
        "AttentionVoice", "MotionReactionVoice", "ListeningVoice",
        "ProcessingVoice", "LookVoice", "NodVoice", "DirectedTurnVoice",
        "SpeechWobbleVoice",
        "BreathingVoice",
    )

    # Depth easing (per-second rates). Sinking is slow — the brain's own
    # depth ramp is minutes-long; this just smooths the 0.05 frame steps.
    SINK_RATE = 0.10
    ROUSE_FAST_S = 0.6       # name / arrival / direct speech
    ROUSE_GENTLE_S = 1.8     # the Inner Voice waking itself to say something

    # Heaviness at full depth.
    DAMPING_MUL_MAX = 2.5
    STIFFNESS_MUL_MIN = 0.65

    # Nod-off cycles (the fight before surrender).
    NOD_BAND = (0.55, 0.95)
    NOD_PERIOD_MAX_S = 40.0  # at the shallow edge of the band
    NOD_PERIOD_MIN_S = 15.0  # at the deep edge
    NOD_DRIFT_S = 4.0        # slow pitch-down drift...
    NOD_DRIFT_PITCH = 0.35   # ...toward this much head-down (+pitch = down)
    NOD_CATCH_DV = -0.9      # ...then the catch: a quick head-up impulse

    YAWN_AT = 0.35           # drowsy onset — one stretch per doze cycle

    #: BRIEF 637 (2): A DAYTIME DOZE IS NOT THE NIGHT'S SLEEP. The frame's
    #: `sleep` (how far under the resting line, brain `RestScalar.sleep_depth`)
    #: says which: under `DEEP_SLEEP_AT` the body holds the doze pose -- the
    #: head and the left antenna at `DOZE_POSE_FRAC` of the sleep pose, no
    #: post-sleep antenna surrender -- and from it the full pose. A deliberate
    #: duplicate of brain `gates.REST_DEEP_AT`, held equal by test. A frame
    #: with no `sleep` (a brain before 637, the connect push) shows the full
    #: pose, as before. The pose eases between the two at `POSE_FRAC_RATE`/s.
    DEEP_SLEEP_AT = 0.4
    DOZE_POSE_FRAC = 0.5
    POSE_FRAC_RATE = 0.05
    #: BRIEF 637 (5): woken by a trigger out of deep sleep, the body comes up
    #: slowly -- groggy -- and does not flinch; out of a doze, as before.
    ROUSE_GROGGY_S = 6.0
    STALE_AFTER_S = 300.0    # no frame for 5 min → ease awake
    STALE_FADE_RATE = 0.02   # per-second target fade once stale

    # Surface overlay (IV deliberation half-rouse). Head/eyes lift toward the drowsy pose while
    # antennas stay down; W is untouched brain-side so this is a body-only overlay.
    SURFACE_POSE_FRAC = 0.5   # head holds at ~half the rest tilt while surfaced (perked to think)
    SURFACE_RATE = 1.0        # per-second ease UP into the surfaced pose
    UNSURFACE_RATE = 0.5      # per-second ease back down on settle (a gentle sink)
    SURFACE_TIMEOUT_S = 20.0  # auto-settle if no settle/wake arrives (lost frame / hung turn)

    def __init__(self, *, enabled: bool = True, pitch: float = -0.20,
                 tz: float = -0.028, ant_droop: float = 2.3, ant_full: float = 2.9,
                 ant_settle_s: float = 240.0,
                 head_weight: float = 0.7, ant_weight: float = 0.6) -> None:
        self._enabled = bool(enabled)
        self._pitch = float(pitch)
        self._tz = float(tz)
        self._ant = abs(float(ant_droop))
        self._ant_full = max(self._ant, abs(float(ant_full)))
        self._ant_settle_s = max(1.0, float(ant_settle_s))
        self._head_w = float(head_weight)
        self._ant_w = float(ant_weight)
        self._resting_since: Optional[float] = None   # the resting flip time (post-sleep surrender clock)
        self._target = 0.0        # brain-commanded depth
        self._depth = 0.0         # eased local depth (what the body shows)
        self._resting = False
        self._rouse_rate = 1.0 / self.ROUSE_GENTLE_S
        self._last_set_t: Optional[float] = None
        # surface overlay (IV deliberation): eased 0→1 lift of head/eyes, antennas unaffected
        self._surfaced = False
        self._surface_level = 0.0
        self._surface_at: Optional[float] = None
        # one-shot latches, reset when the body is fully up
        self._yawned = False
        self._settled = False
        self._startle = False
        self._nod_at: Optional[float] = None
        # BRIEF 637: the doze/deep split and the groggy rouse
        self._aware = False           # the last frame carried `sleep`
        self._deep_seen = False       # deep sleep reached since the body was last up
        self._pose_frac = 1.0         # eased share of the sleep pose shown
        self.groggy_rouses = 0

    def _pose_target(self) -> float:
        """BRIEF 637: the share of the sleep pose to show now."""
        if not self._aware or self._deep_seen:
            return 1.0
        return self.DOZE_POSE_FRAC

    # --- input (tick thread, via the manager's command queue) ----------
    def set_resting(self, depth: float, resting: bool,
                    event: Optional[str], reason: str, t: float,
                    sleep: Optional[float] = None) -> None:
        if not self._enabled:
            return
        was_aware = self._aware
        self._aware = sleep is not None
        if self._aware and not was_aware and self._depth <= 0.0:
            self._pose_frac = self._pose_target()   # a fresh doze starts at its own pose
        self._last_set_t = t
        self._target = max(0.0, min(1.0, float(depth)))
        was_resting = self._resting
        self._resting = bool(resting) and self._target > 0.0
        if self._resting and not was_resting:
            self._resting_since = t        # start the slow antenna surrender
        elif not self._resting:
            self._resting_since = None
        if event == "surface":
            self._surfaced = True          # IV deliberating — half-rouse (head/eyes up, antennas stay)
            self._surface_at = t
        elif event == "settle":
            self._surfaced = False         # declined — sink back into the doze
            self._surface_at = None
        elif event == "wake":
            self._surfaced = False         # full wake overrides any surface overlay
            self._surface_at = None
            fast = reason in ("name", "presence", "voice", "web", "speech")
            self._rouse_rate = 1.0 / (self.ROUSE_FAST_S if fast else self.ROUSE_GENTLE_S)
            if self._deep_seen and reason != "rested":
                # BRIEF 637 (5): a trigger out of deep sleep -- groggy, slow, no flinch.
                self._rouse_rate = 1.0 / self.ROUSE_GROGGY_S
                self.groggy_rouses += 1
            elif fast and self._depth > 0.9:
                self._startle = True     # woken from far under — a small flinch
            self._deep_seen = False
        if self._resting and sleep is not None and float(sleep) >= self.DEEP_SLEEP_AT:
            self._deep_seen = True

    def is_alive(self, t: float) -> bool:
        return True   # always registered; gated by depth

    # --- pass 1: fade the attentive voices with depth -------------------
    def suppress(self, t: float, sup: dict[str, float]) -> None:
        if self._depth <= 0.0:
            return
        f = max(0.0, 1.0 - self._depth)
        for name in self.SUPPRESS_TARGETS:
            sup[name] = min(sup.get(name, 1.0), f)

    # --- pass 2: the body ------------------------------------------------
    def contribute(
        self, t: float, dt: float, bus: "ForceBus", my_factor: float,
    ) -> None:
        # Staleness fail-awake (frame-age on the tick clock).
        if (self._last_set_t is not None and self._target > 0.0
                and (t - self._last_set_t) > self.STALE_AFTER_S):
            self._target = max(0.0, self._target - self.STALE_FADE_RATE * dt)
            self._resting = self._resting and self._target > 0.0
            if not self._resting:
                self._resting_since = None
        # Ease the shown depth toward the commanded one.
        if self._depth < self._target:
            self._depth = min(self._target, self._depth + self.SINK_RATE * dt)
        elif self._depth > self._target:
            self._depth = max(self._target, self._depth - self._rouse_rate * dt)
        # Surface overlay easing (+ safety auto-settle if a settle/wake frame never arrives).
        if (self._surfaced and self._surface_at is not None
                and (t - self._surface_at) > self.SURFACE_TIMEOUT_S):
            self._surfaced = False
            self._surface_at = None
        s_tgt = 1.0 if self._surfaced else 0.0
        if self._surface_level < s_tgt:
            self._surface_level = min(s_tgt, self._surface_level + self.SURFACE_RATE * dt)
        elif self._surface_level > s_tgt:
            self._surface_level = max(s_tgt, self._surface_level - self.UNSURFACE_RATE * dt)

        # BRIEF 637: ease the doze/deep share of the pose.
        p_tgt = self._pose_target()
        if self._pose_frac < p_tgt:
            self._pose_frac = min(p_tgt, self._pose_frac + self.POSE_FRAC_RATE * dt)
        elif self._pose_frac > p_tgt:
            self._pose_frac = max(p_tgt, self._pose_frac - self.POSE_FRAC_RATE * dt)

        d = self._depth
        if d <= 0.0:
            self._deep_seen = False
            self._pose_frac = self._pose_target()
            self._yawned = self._settled = False       # fully up: re-arm the arc
            self._nod_at = None
            self._surfaced = False; self._surface_level = 0.0; self._surface_at = None
            return
        if my_factor <= 0.0:
            return

        # Heaviness — everything the head still does while drowsy is slower.
        damping = 1.0 + (self.DAMPING_MUL_MAX - 1.0) * d
        stiffness = 1.0 - (1.0 - self.STIFFNESS_MUL_MIN) * d
        for ch in (CH_HEAD_TX, CH_HEAD_TY, CH_HEAD_TZ,
                   CH_HEAD_ROLL, CH_HEAD_PITCH, CH_HEAD_YAW):
            bus.modulate(ch, damping_mul=damping, stiffness_mul=stiffness)

        # The pose, settling progressively with depth. While SURFACED the head/tz targets ease
        # UP toward the drowsy pose (s_scale 1→SURFACE_POSE_FRAC) so she perks partway to think;
        # the antennas below are deliberately NOT surface-scaled — they stay hung.
        s_scale = (1.0 - self._surface_level * (1.0 - self.SURFACE_POSE_FRAC)) * self._pose_frac
        hw = self._head_w * d * my_factor
        aw = self._ant_w * d * my_factor
        bus.pull(CH_HEAD_PITCH, target=self._pitch * s_scale, weight=hw)   # negative = look UP
        bus.pull(CH_HEAD_TZ, target=self._tz * s_scale, weight=hw)         # negative = sink
        # Post-sleep antenna surrender: once RESTING, the droop keeps deepening over the
        # next minutes — the target eases from the doze droop toward the full hang, and the
        # pull firms up with it so the springs actually get there (at the base weight the
        # rest-pose spring dilutes the target; sleep should win it slowly, not instantly).
        ant_t = self._ant * self._pose_frac
        if self._resting and self._resting_since is not None and self._pose_target() >= 1.0:
            k = min(1.0, max(0.0, (t - self._resting_since) / self._ant_settle_s))
            ant_t = self._ant + (self._ant_full - self._ant) * k
            aw *= 1.0 + k
        bus.pull(CH_ANT_LEFT, target=-ant_t, weight=aw)          # droop: left −, right +
        bus.pull(CH_ANT_RIGHT, target=+ant_t, weight=aw)

        # One yawn-stretch at drowsy onset: antennas splay out, chin lifts.
        if not self._yawned and d >= self.YAWN_AT:
            self._yawned = True
            bus.impulse(CH_ANT_LEFT, -2.2 * my_factor)
            bus.impulse(CH_ANT_RIGHT, +2.2 * my_factor)
            bus.impulse(CH_HEAD_PITCH, -0.5 * my_factor)         # brief chin-up
            bus.impulse(CH_HEAD_TZ, +0.08 * my_factor)
        # The settle sigh as the resting pose lands (once per doze).
        if self._resting and not self._settled and d >= 0.95:
            self._settled = True
            bus.impulse(CH_HEAD_TZ, -0.05 * my_factor)           # one deeper breath-dip
        # The startle flinch when yanked awake from far under.
        if self._startle:
            self._startle = False
            bus.impulse(CH_ANT_LEFT, +2.5 * my_factor)
            bus.impulse(CH_ANT_RIGHT, -2.5 * my_factor)
            bus.impulse(CH_HEAD_PITCH, -0.8 * my_factor)

        # Nod-off cycles: fighting sleep on the way down, never once resting.
        lo, hi = self.NOD_BAND
        if self._resting or not (lo <= d < hi):
            self._nod_at = None
            return
        if self._nod_at is None:
            frac = (d - lo) / (hi - lo)
            period = self.NOD_PERIOD_MAX_S + (self.NOD_PERIOD_MIN_S - self.NOD_PERIOD_MAX_S) * frac
            self._nod_at = t + period
        elif t >= self._nod_at:
            phase = t - self._nod_at
            if phase < self.NOD_DRIFT_S:
                # the slow surrender: chin drifts down, weight growing with the drift
                w = 0.5 * d * (phase / self.NOD_DRIFT_S) * my_factor
                bus.pull(CH_HEAD_PITCH, target=self.NOD_DRIFT_PITCH, weight=w)
            else:
                bus.impulse(CH_HEAD_PITCH, self.NOD_CATCH_DV * my_factor)  # the catch
                self._nod_at = None                               # reschedule next cycle


# ---------------------------------------------------------------------
# LookVoice — transient directional pull
# ---------------------------------------------------------------------


# Direction offsets in CHANNEL units (meters, radians). v2 doubles the
# legacy values — at the small head soft-limit (±35° roll/pitch, ±80°
# yaw) there's plenty of headroom, and the v1 numbers read as too
# polite for the "look this way" gesture.
_LOOK_DELTAS: dict[str, tuple[float, float, float, float, float, float]] = {
    # (tx, ty, tz, roll, pitch, yaw)
    "left":  (0.0, 0.0, 0.000,    0.0,                0.0,                  math.radians(40.0)),
    "right": (0.0, 0.0, 0.000,    0.0,                0.0,                  math.radians(-40.0)),
    "up":    (0.0, 0.0, 0.015,    0.0,                math.radians(-20.0),  0.0),
    "down":  (0.0, 0.0, -0.010,   0.0,                math.radians(12.0),   0.0),
    "front": (0.0, 0.0, 0.000,    0.0,                0.0,                  0.0),
}


class LookVoice:
    """One-shot directional look. Envelope: 100 ms ramp-up, 600 ms hold,
    400 ms ramp-down → 1.1 s total. Suppresses face tracking for the
    duration so the look gesture isn't drowned out by gaze pulling
    back to the user's face.

    Weight peaks at ~1.0 — strong enough to dominate gaze (which usually
    has weight ~1.5 but gets suppressed to ~0.15 below) while still
    losing to a higher-priority voice like DirectedTurnVoice.
    """

    name = "LookVoice"

    #: TASK 145. head.yaw is exempt from the head-speed budget while this
    #: voice is alive. MEASURED 2026-10-06 at the real integrator, 47 Hz:
    #: `LookVoice("left")` peaks at **125.75 deg/s**, 2.1x above the top of
    #: the interval the budget's headroom may legally sit in, so no headroom
    #: leaves this glance as it is. Finite (TOTAL_S = 1.4 s) and its
    #: amplitude is a fixed 40 deg from `_LOOK_DELTAS`: `[LOOK:left]` picks
    #: one of five directions and cannot pick a bearing.
    speed_cap_lease = (CH_HEAD_YAW,)

    RAMP_UP_S = 0.1
    HOLD_S = 0.8           # v2: longer hold so the user sees the look land
    RAMP_DOWN_S = 0.5
    TOTAL_S = RAMP_UP_S + HOLD_S + RAMP_DOWN_S
    PEAK_WEIGHT = 2.0      # v2: doubled — dominates gaze decisively
    # While alive, suppress face tracking strongly so the look isn't
    # fighting gaze for the channel. v2: even more aggressive than v1.
    GAZE_SUPPRESSION = 0.05

    def __init__(self, direction: str, t_start: float) -> None:
        self.direction = direction
        self.t_start = t_start
        # Convert direction to per-channel offsets.
        offsets = _LOOK_DELTAS.get(direction, _LOOK_DELTAS["front"])
        self._offsets = offsets

    def is_alive(self, t: float) -> bool:
        return (t - self.t_start) < self.TOTAL_S

    def _envelope(self, t: float) -> float:
        elapsed = t - self.t_start
        if elapsed < 0:
            return 0.0
        if elapsed < self.RAMP_UP_S:
            return _smoothstep(elapsed / self.RAMP_UP_S)
        if elapsed < self.RAMP_UP_S + self.HOLD_S:
            return 1.0
        # Ramp down phase.
        decay_t = elapsed - self.RAMP_UP_S - self.HOLD_S
        return _smoothstep(1.0 - decay_t / self.RAMP_DOWN_S)

    def suppress(self, t: float, sup: dict[str, float]) -> None:
        # Drop gaze's influence while we're alive. The envelope governs
        # *our* contribution; suppression is a flat factor that we apply
        # only while the voice has any envelope at all.
        if not self.is_alive(t):
            return
        # Min-merge — if another voice is already pushing gaze lower,
        # respect that.
        sup["AttentionVoice"] = min(
            sup.get("AttentionVoice", 1.0), self.GAZE_SUPPRESSION,
        )
        # A deliberate look also silences the aesthetic motion reflex so it can't tug the gesture.
        sup["MotionReactionVoice"] = min(
            sup.get("MotionReactionVoice", 1.0), self.GAZE_SUPPRESSION,
        )

    def contribute(
        self, t: float, dt: float, bus: "ForceBus", my_factor: float,
    ) -> None:
        w = self._envelope(t) * self.PEAK_WEIGHT * my_factor
        if w <= 0.0:
            return
        tx, ty, tz, roll, pitch, yaw = self._offsets
        if tx != 0.0:
            bus.pull(CH_HEAD_TX, target=tx, weight=w)
        if ty != 0.0:
            bus.pull(CH_HEAD_TY, target=ty, weight=w)
        if tz != 0.0:
            bus.pull(CH_HEAD_TZ, target=tz, weight=w)
        if roll != 0.0:
            bus.pull(CH_HEAD_ROLL, target=roll, weight=w)
        if pitch != 0.0:
            bus.pull(CH_HEAD_PITCH, target=pitch, weight=w)
        if yaw != 0.0:
            bus.pull(CH_HEAD_YAW, target=yaw, weight=w)


# ---------------------------------------------------------------------
# NodVoice — one-shot pitch impulse
# ---------------------------------------------------------------------


class NodVoice:
    """Single downward impulse on head.pitch. The spring's natural
    critical-damped return brings the head back to its gaze rest.

    v3 dropped the v2 two-kick design: the v2 second kick added
    +1.2 rad/s at the moment the head was already starting to recover,
    producing a rapid upward swing that read as "head jerking backward"
    when fired right after a VAD beep. With a single, gentler kick the
    motion is unambiguously a polite nod-down → smooth recovery, with
    no abrupt direction reversal.

    Math: +2.0 rad/s impulse on a critically-damped pitch spring with
    typical background gaze weight 1.5 (ω≈5) gives peak displacement
    ≈ 2.0/(5·e) ≈ 0.147 rad ≈ 8.4° below gaze — visible but polite.
    Sign: +pitch is head-down on this hardware (verified via
    create_head_pose), so a "nod" requires a positive impulse.
    """

    name = "NodVoice"

    FIRST_KICK = +2.0
    TOTAL_S = 0.6  # voice stays alive long enough for the spring to settle

    def __init__(self, t_start: float) -> None:
        self.t_start = t_start
        self._first_fired = False

    def is_alive(self, t: float) -> bool:
        return (t - self.t_start) < self.TOTAL_S

    def contribute(
        self, t: float, dt: float, bus: "ForceBus", my_factor: float,
    ) -> None:
        if self._first_fired:
            return
        elapsed = t - self.t_start
        if elapsed >= 0:
            bus.impulse(CH_HEAD_PITCH, self.FIRST_KICK * my_factor)
            self._first_fired = True


# ---------------------------------------------------------------------
# ListeningVoice — antenna lift while user is speaking
# ---------------------------------------------------------------------


class ListeningVoice:
    """Pulls antennas toward the "listening" pose while active.

    `set_active(True)` engages the pull; the integrator's spring + the
    weight ramp give the gentle 0.6 s settle naturally — no explicit
    alpha-ramp code needed (which was the dance in `moves.py:1247`).

    Under emotion modulation (e.g. sad), the pull's `target` is still
    +0.35 rad but the channel's higher mass + lower stiffness mean the
    antennas only partially reach it. That's the §5.8 acceptance
    criterion: sad + listening yields a "trying to lift but can't quite"
    pose, which is exactly the desired interaction.
    """

    name = "ListeningVoice"

    # Antenna target while listening — splay outward (signs match
    # sad's outward-droop convention: LEFT negative, RIGHT positive).
    # Reads as ears flaring out attentively, like a deer turning its
    # ears. Earlier version pointed them inward/up; outward is more
    # visibly distinct from the neutral pose.
    LEFT_TARGET = math.radians(-40.0)
    RIGHT_TARGET = math.radians(40.0)
    WEIGHT = 1.0   # v2: doubled — antennas should land on the listening pose

    def __init__(self) -> None:
        self._active = False

    def set_active(self, active: bool, t: float) -> None:
        """Toggle. Called from the tick thread via the command queue."""
        self._active = bool(active)

    def is_alive(self, t: float) -> bool:
        return True   # always registered; gated by `_active`

    def contribute(
        self, t: float, dt: float, bus: "ForceBus", my_factor: float,
    ) -> None:
        if not self._active or my_factor <= 0.0:
            return
        w = self.WEIGHT * my_factor
        bus.pull(CH_ANT_LEFT, target=self.LEFT_TARGET, weight=w)
        bus.pull(CH_ANT_RIGHT, target=self.RIGHT_TARGET, weight=w)


# ---------------------------------------------------------------------
# ProcessingVoice — "thinking" head sway + antenna scan
# ---------------------------------------------------------------------


class ProcessingVoice:
    """Continuous thinking animation while `_processing` is on.

    Replaces `_update_thinking_offsets` in the legacy moves.py:926.
    Same sinusoid math — slow yaw drift, slight upward pitch with
    oscillation, gentle z-bob, asymmetric antenna scan — but expressed
    as voice pulls so emotion modulation applies for free (sad makes
    thinking even slower; excited makes it springier).

    Engage/disengage is smoothed with an amplitude envelope: 0→1 over
    `RAMP_UP_S` on activation, then `DECAY_RATE_PER_S` to ramp back
    down when deactivated. This is the same gentle fade-in/out the
    legacy code had — without it, the head snaps into the sway.
    """

    name = "ProcessingVoice"

    # Envelope timings — match the legacy `_update_thinking_offsets`.
    RAMP_UP_S = 0.5
    DECAY_RATE_PER_S = 2.0  # amplitude decays at 2.0 per second

    # v2: doubled across the board. Thinking should read as "I'm
    # working on it" not "I'm slightly stirring".
    YAW_AMP = math.radians(25.0)
    YAW_FREQ = 0.15
    PITCH_BASE = math.radians(12.0)
    PITCH_AMP = math.radians(6.0)
    PITCH_FREQ = 0.2
    Z_AMP = 0.008
    Z_FREQ = 0.12
    ANT_AMP = math.radians(45.0)
    ANT_FREQ = 0.4
    ANT_PHASE_OFFSET = 1.2  # ~70° phase lead between left and right

    # v2: weights doubled so the channel actually reaches the swing
    # amplitudes — was 0.3 / 0.3.
    HEAD_WEIGHT = 0.7
    ANT_WEIGHT = 0.7

    def __init__(self) -> None:
        self._active = False
        self._amplitude = 0.0           # 0..1 envelope value
        self._start_t = 0.0             # t when set_active(True) was called

    def set_active(self, active: bool, t: float) -> None:
        if bool(active) == self._active:
            return
        self._active = bool(active)
        if self._active:
            # Resume the ramp from wherever the amplitude currently is
            # so a rapid off→on doesn't snap _amplitude back to 0.
            # `_start_t = t - amp * RAMP_UP_S` makes the next envelope
            # eval compute `(t - start_t)/RAMP_UP_S = amp`, picking up
            # where we left off.
            self._start_t = t - self._amplitude * self.RAMP_UP_S

    def is_alive(self, t: float) -> bool:
        return True

    def _update_envelope(self, t: float, dt: float) -> float:
        """Advance the envelope; returns the latest amplitude in [0, 1]."""
        if self._active:
            elapsed = t - self._start_t
            self._amplitude = min(1.0, max(0.0, elapsed / self.RAMP_UP_S))
        elif self._amplitude > 0.0:
            self._amplitude = max(0.0, self._amplitude - self.DECAY_RATE_PER_S * dt)
        return self._amplitude

    def contribute(
        self, t: float, dt: float, bus: "ForceBus", my_factor: float,
    ) -> None:
        amp = self._update_envelope(t, dt)
        if amp < 1e-3 or my_factor <= 0.0:
            return
        # Use t directly for sinusoid phase. The legacy code used
        # `t - start_t`, but using absolute t avoids a phase reset on
        # rapid re-engagement; at our slow frequencies the human eye
        # can't tell the difference.
        eff_head = self.HEAD_WEIGHT * amp * my_factor
        eff_ant = self.ANT_WEIGHT * amp * my_factor

        yaw_target = self.YAW_AMP * math.sin(2.0 * math.pi * self.YAW_FREQ * t)
        pitch_target = self.PITCH_BASE + self.PITCH_AMP * math.sin(
            2.0 * math.pi * self.PITCH_FREQ * t,
        )
        z_target = self.Z_AMP * math.sin(2.0 * math.pi * self.Z_FREQ * t)

        bus.pull(CH_HEAD_YAW, target=yaw_target, weight=eff_head)
        bus.pull(CH_HEAD_PITCH, target=pitch_target, weight=eff_head)
        bus.pull(CH_HEAD_TZ, target=z_target, weight=eff_head)

        ant_phase = 2.0 * math.pi * self.ANT_FREQ * t
        left_target = self.ANT_AMP * math.sin(ant_phase)
        right_target = self.ANT_AMP * math.sin(ant_phase + self.ANT_PHASE_OFFSET)
        bus.pull(CH_ANT_LEFT, target=left_target, weight=eff_ant)
        bus.pull(CH_ANT_RIGHT, target=right_target, weight=eff_ant)


# ---------------------------------------------------------------------
# SpeechWobbleVoice — amplitude-driven head bob during TTS playback
# ---------------------------------------------------------------------


class SpeechWobbleVoice:
    """TTS amplitude → time-varying pulls on z / roll / pitch / yaw.

    Replaces the 6-tuple offset path. Amplitude is updated externally
    via `update_amplitude(rms, t)`, called each tick by the manager
    with the value it samples from the audio subprocess's shared-
    memory slot (T1.2 — `MovementManager._sample_amplitude`).

    Staleness protection: the audio bridge zeroes the shared slot when
    the subprocess stops or crashes, so a dead subprocess reads as
    amplitude 0.0 — the wobble fades out instead of running on a stale
    non-zero value.

    Each channel gets a sinusoid at its own frequency — the §5.7 numbers
    match the legacy `HeadWobbler._compute_offsets`:
      z   at 8 rad/s ≈ 1.27 Hz  (vertical bob)
      roll at 3 rad/s ≈ 0.48 Hz (sway)
      pitch at 5 rad/s ≈ 0.80 Hz (nod variation)
      yaw at 2 rad/s ≈ 0.32 Hz (drift)

    Weight scales with amplitude so silence (amp≈0) gives weight≈0 and
    the voice contributes nothing — no need for a separate gate. The
    integrator's spring naturally smooths the staircase between
    amplitude updates (which arrive at ~30 Hz vs the integrator's 47 Hz).
    """

    name = "SpeechWobbleVoice"

    # Target amplitudes (peak displacement at amp=1).
    Z_TARGET_AMP = 0.025
    ROLL_TARGET_AMP = 0.55
    PITCH_TARGET_AMP = 0.30
    YAW_TARGET_AMP = 0.20

    # Per-channel angular frequencies (rad/s) — kept from legacy.
    Z_OMEGA = 8.0
    ROLL_OMEGA = 3.0
    PITCH_OMEGA = 5.0
    PITCH_PHASE = 0.5
    YAW_OMEGA = 2.0

    # v5: PER-CHANNEL weights instead of a global BASE_WEIGHT + gaze
    # suppression. The previous design (suppress AttentionVoice
    # uniformly while speaking) released gaze on ALL channels — which
    # meant the head would jerk away from the user's face whenever
    # TTS started. With per-channel weights, wobble dominates the
    # expressive channels (roll / pitch / z) while gaze still wins
    # the facing channel (yaw and head translation). Robot bobs as it
    # talks, AND keeps looking at the user.
    #
    # Gaze's weight is BASE_WEIGHT=1.5 from AttentionVoice. To win a
    # channel decisively, wobble's effective weight (amp * Wch) must
    # be ~2-3x that. At amp=0.5 the wobble weight on roll is
    # 0.5*5.0=2.5 vs gaze 1.5 → wobble owns ~62% of roll. On yaw it's
    # 0.5*0.5=0.25 vs gaze 1.5 → gaze owns ~84% (head stays facing).
    ROLL_WEIGHT = 5.0
    PITCH_WEIGHT = 4.0
    Z_WEIGHT = 3.0
    YAW_WEIGHT = 0.5

    # Threshold below which we treat amplitude as zero. Matches
    # `HeadWobbler._ZERO_EMIT_THRESHOLD = 1e-4`.
    AMP_THRESHOLD = 1e-4

    # Maximum reduction applied when an emotion is at α=1.0. The
    # remaining wobble weight is `1.0 - EMOTION_SUPPRESSION`, i.e.
    # 0.4× at full emotion intensity. Wobble stays clearly visible
    # for "the robot talks with its body" — emotion just regains
    # enough authority that its held pose isn't averaged away.
    EMOTION_SUPPRESSION = 0.6

    def __init__(self, emotion_state: Optional["EmotionState"] = None) -> None:
        self._amplitude = 0.0
        # Optional reference. When provided, the per-tick contribute()
        # call scales every channel's weight by (1 - EMOTION_SUPPRESSION
        # * dominant_alpha) so emotions remain expressive during speech.
        self._emotion_state = emotion_state

    def update_amplitude(self, rms: float, t: float = 0.0) -> None:
        """Set the latest RMS amplitude. Called from the manager's
        lock-protected setter; the voice itself reads only on its tick."""
        self._amplitude = float(rms)

    def is_alive(self, t: float) -> bool:
        return True

    def contribute(
        self, t: float, dt: float, bus: "ForceBus", my_factor: float,
    ) -> None:
        amp = self._amplitude
        if amp < self.AMP_THRESHOLD or my_factor <= 0.0:
            return
        # Sinusoid targets per channel, scaled by amplitude. The
        # integrator's spring smooths the path between targets.
        z = amp * self.Z_TARGET_AMP * math.sin(self.Z_OMEGA * t)
        roll = amp * self.ROLL_TARGET_AMP * math.sin(self.ROLL_OMEGA * t)
        pitch = amp * self.PITCH_TARGET_AMP * math.sin(
            self.PITCH_OMEGA * t + self.PITCH_PHASE,
        )
        yaw = amp * self.YAW_TARGET_AMP * math.sin(self.YAW_OMEGA * t)
        # Emotion suppression: when an emotion is active, scale wobble
        # weights down so the emotion's held pose stays readable through
        # the speech bob. At α=1.0 the factor is 0.4; at α=0 (neutral),
        # it's 1.0. Antennas aren't touched by wobble at all, so emotion
        # antenna pulls already dominate naturally.
        emotion_factor = 1.0
        if self._emotion_state is not None:
            name, _ = self._emotion_state.dominant()
            if name is not None:
                emotion_factor = 1.0 - self.EMOTION_SUPPRESSION * self._emotion_state.alpha(name)
        # Per-channel weight × amplitude × suppression — gives each
        # channel its own balance against gaze. Roll/pitch/z dominate;
        # yaw stays subordinate so gaze keeps the robot facing.
        amp_factor = amp * my_factor * emotion_factor
        bus.pull(CH_HEAD_TZ, target=z, weight=self.Z_WEIGHT * amp_factor)
        bus.pull(CH_HEAD_ROLL, target=roll, weight=self.ROLL_WEIGHT * amp_factor)
        bus.pull(CH_HEAD_PITCH, target=pitch, weight=self.PITCH_WEIGHT * amp_factor)
        bus.pull(CH_HEAD_YAW, target=yaw, weight=self.YAW_WEIGHT * amp_factor)


# ---------------------------------------------------------------------
# AttentionVoice — Phase F reader of CameraWorker.get_attention_target()
# ---------------------------------------------------------------------


class AttentionVoice:
    """Phase F replacement for GazeStandinVoice.

    Reads `camera_worker.get_attention_target()` each tick — that's the
    RAW look_at_image / scan target, NOT a spring-smoothed pose. The
    integrator's per-channel spring does the smoothing. The benefit
    over GazeStandinVoice's double-smoothing path:

      1. Emotion modulation applies to face tracking too. A sad robot's
         head channels are heavier and softer; face tracking is
         automatically sluggish to match. An excited robot tracks
         snappier. One pipeline.

      2. No double-smoothing artefact. The legacy path had a spring
         inside CameraWorker, then another spring inside the integrator
         — different ω and ζ. Folding them into one set of dynamics
         removes drift between the two settling times.

    Like GazeStandinVoice, this voice discards the roll component to
    avoid the XYZ-Euler-decomposition artefact that gave a sideways
    head tilt for users sitting off-axis in both yaw and pitch.

    `camera_worker` is duck-typed: must expose `get_attention_target()`
    returning an `AttentionTarget` (see camera_worker.py). None camera
    worker (e.g. tests, camera-less context) → no contribution.
    """

    name = "AttentionVoice"

    # Base weight at AttentionTarget.weight=1.0. The AttentionTarget
    # already attenuates by source (face=1.0, scan=0.6, etc.); this
    # constant lets the operator tune the overall gaze authority.
    BASE_WEIGHT = 1.5

    # Maximum gaze reduction when an emotion is at α=1.0. Set lower
    # than SpeechWobble's (0.6) because we still want the robot to
    # face the user during emotions — gaze just needs to stop
    # averaging the emotion's held pose toward neutral.
    EMOTION_SUPPRESSION = 0.5

    # Suppress repeated identical error logs. We log the FIRST failure
    # immediately, then at most one log per `_LOG_INTERVAL_S` window.
    _LOG_INTERVAL_S = 5.0

    # Perception-latency compensation, in seconds. The vision pipeline
    # (inference + frame/event sampling + transport) reports the face
    # ~this stale; `contribute()` subtracts latency × head velocity from
    # the target to cancel the resulting overshoot. Too low → residual
    # settle overshoot; too high → the head trails a moving face.
    #
    # 0.10 → 0.085: the camera/CPU rework (docs/cpu-contention-review.md)
    # cut locked inference to a steady ~37 ms (was ~50 ms nominal,
    # spiking to ~130 ms under load). End-to-end latency is now both
    # lower and consistent, so a fixed compensation is finally accurate.
    # Tune against observed settling behaviour.
    LATENCY_COMP_S = 0.085

    def __init__(
        self,
        camera_worker: Optional[Any],
        emotion_state: Optional["EmotionState"] = None,
        channels: Optional[list] = None,
    ) -> None:
        self.camera_worker = camera_worker
        self._emotion_state = emotion_state
        # Integrator channel list — read-only here, for velocity-based
        # latency compensation. None (tests / camera-less context) →
        # compensation is skipped and the voice behaves as a plain
        # raw-target follower.
        self._channels = channels
        self._last_log_t: float = -1e9   # so the first error logs

    def is_alive(self, t: float) -> bool:
        return True

    def contribute(
        self, t: float, dt: float, bus: "ForceBus", my_factor: float,
    ) -> None:
        if my_factor <= 0.0 or self.camera_worker is None:
            return
        try:
            tgt = self.camera_worker.get_attention_target()
        except Exception as e:  # noqa: BLE001
            # Camera worker unhealthy — skip the contribution this tick.
            # Rate-limited log so a persistent failure doesn't flood
            # the journal but is visible.
            if t - self._last_log_t > self._LOG_INTERVAL_S:
                logger.warning("AttentionVoice: get_attention_target failed: %s", e)
                self._last_log_t = t
            return
        if tgt.weight <= 0.0 or tgt.head_xyzrpy is None:
            return
        tx, ty, tz, _roll_discarded, pitch, yaw = tgt.head_xyzrpy
        # --- Perception-latency compensation -------------------------
        # The vision pipeline reports the face ~LATENCY_COMP_S stale,
        # and `look_at_image` pairs that stale pixel with the CURRENT
        # head pose — so while the head is moving the computed target
        # overshoots the true face direction by (head velocity ×
        # latency). That is a positive-velocity-feedback term: it drags
        # the closed tracking loop's damping ratio below 1, which is
        # the residual overshoot-and-ring on settle (the loop GAIN is
        # already ~1, fixed via the camera intrinsics). Subtracting
        # latency × channel velocity cancels the term — the loop regains
        # full damping, and as a bonus a moving face is tracked without
        # the latency lag-offset. Self-zeroing: head still (v≈0) → no
        # correction. `ch.v` is the integrator's own smooth velocity
        # state, not a noisy finite difference, so it is clean to feed
        # back here.
        if self._channels is not None:
            comp = self.LATENCY_COMP_S
            tx -= comp * self._channels[CH_HEAD_TX].v
            ty -= comp * self._channels[CH_HEAD_TY].v
            tz -= comp * self._channels[CH_HEAD_TZ].v
            pitch -= comp * self._channels[CH_HEAD_PITCH].v
            yaw -= comp * self._channels[CH_HEAD_YAW].v
        # -------------------------------------------------------------
        # Emotion suppression: when an emotion is active, scale gaze
        # weight down so emotion held-poses (pitch, tz, body_yaw, etc.)
        # aren't averaged toward gaze's neutral targets. yaw stays
        # at the full-suppressed weight too — even at 0.75 (1.5 × 0.5),
        # it still beats any emotion's yaw weight, so the robot keeps
        # facing the user.
        emotion_factor = 1.0
        if self._emotion_state is not None:
            name, _ = self._emotion_state.dominant()
            if name is not None:
                emotion_factor = 1.0 - self.EMOTION_SUPPRESSION * self._emotion_state.alpha(name)
        weight = self.BASE_WEIGHT * tgt.weight * my_factor * emotion_factor
        # Edge-aware responsiveness: the camera worker raises head_gain
        # for a face off-centre so the HEAD channels get a higher pull
        # weight -> higher spring ω -> faster convergence onto an edge
        # face. Body yaw deliberately stays on the un-boosted `weight` so
        # body-follow (`bodyfollow.LEAD_S` is derived from this weight)
        # and the gaze-vs-emotion body balance
        # are unchanged. getattr defaults to 1.0 for any target without
        # the field (e.g. test fakes), preserving today's behaviour.
        head_weight = weight * (getattr(tgt, "head_gain", 1.0) or 1.0)
        # Per-channel pulls. Roll is left to wobble / rest — see the
        # docstring + GazeStandinVoice's rationale for why we drop it.
        bus.pull(CH_HEAD_TX, target=float(tx), weight=head_weight)
        bus.pull(CH_HEAD_TY, target=float(ty), weight=head_weight)
        bus.pull(CH_HEAD_TZ, target=float(tz), weight=head_weight)
        bus.pull(CH_HEAD_PITCH, target=float(pitch), weight=head_weight)
        bus.pull(CH_HEAD_YAW, target=float(yaw), weight=head_weight)
        if tgt.body_yaw is not None:
            bus.pull(CH_BODY_YAW, target=float(tgt.body_yaw), weight=weight)


# ---------------------------------------------------------------------
# MotionReactionVoice — aesthetic "react to motion" reflex (default-OFF)
# ---------------------------------------------------------------------


class MotionReactionVoice:
    """An INTERESTED watch toward in-frame motion — purely aesthetic, default-OFF.

    Reads `camera_worker.get_motion_reaction()` — `(yaw_offset_rad, pitch_offset_rad, intensity 0..1,
    monotonic_ts)` the camera tick stamps when it frame-diffs a COMPACT (non-ego) moving region (a
    hand, someone walking in). The behaviour is "watch with interest", NOT a startle flick: on a new
    event the head adopts a SUSTAINED gaze target toward the motion (current head pose + the offset, a
    closed loop that converges onto the moving thing) and an `interest` level decays over
    `release_s`. Each tick it pulls head.yaw + head.pitch toward that target with weight ∝ interest, so
    the head smoothly leans toward the motion and LINGERS there; new events while the motion continues
    refresh interest + re-target (following); when the motion stops, interest decays and face-gaze
    eases the head back. The earlier velocity-impulse design read as a "flinch" (one kick, snap back) —
    a sustained position hold reads as attention.

    Both axes matter: the tracked person is centered HORIZONTALLY (gaze points at their face) but their
    motion — hands, mug — happens BELOW the face, so reacting in 2D makes the head dip toward it. The
    pull weight (`weight`, > face-gaze 1.5) lets the look actually land on the motion rather than be
    averaged away. Interest has a floor per event (`0.4 + intensity`) so even small motion earns a
    gentle look. Motion already dead-center → target ≈ current pose → no movement (it's already
    watching), which is correct. `channels` (the integrator's channel list) is read for the current
    head pose; None → the target is offset from 0 (still works, just absolute-from-rest).

    `camera_worker` is duck-typed (must expose `get_motion_reaction()`); None → no contribution. Gated
    at the SOURCE (camera self-gates on `config.MOTION_REACT_ENABLED`); off → reaction stays None,
    interest decays to 0, and this voice is a cheap no-op.
    """

    name = "MotionReactionVoice"

    def __init__(
        self,
        camera_worker: Optional[Any],
        *,
        weight: float = 2.5,
        release_s: float = 1.2,
        gaze_duck: float = 0.8,
        channels: Optional[list] = None,
    ) -> None:
        self.camera_worker = camera_worker
        self._weight = float(weight)
        self._release_s = max(0.1, float(release_s))
        self._gaze_duck = max(0.0, min(1.0, float(gaze_duck)))
        self._channels = channels
        self._last_ts = 0.0                     # de-dupe: re-target only on a new camera event
        self._interest = 0.0                    # 0..1 envelope; decays over release_s
        self._tgt_yaw: Optional[float] = None
        self._tgt_pitch: Optional[float] = None

    def is_alive(self, t: float) -> bool:
        return True

    def suppress(self, t: float, sup: "dict[str, float]") -> None:
        """Duck face-gaze while interested so the head actually LOOKS at the motion instead of leaning
        toward a blend of motion+face. Scaled by interest: at full interest gaze drops to
        (1 - gaze_duck); as interest decays the duck lifts and gaze eases the head back to the face.
        Reads last tick's interest (suppress runs in pass 1, before contribute) — a tick of lag is
        imperceptible. Min-merge so a stronger suppressor (Look/DoA/Park) still wins."""
        if self._interest <= 0.02 or self._gaze_duck <= 0.0:
            return
        factor = 1.0 - self._gaze_duck * self._interest
        sup["AttentionVoice"] = min(sup.get("AttentionVoice", 1.0), factor)

    def contribute(
        self, t: float, dt: float, bus: "ForceBus", my_factor: float,
    ) -> None:
        if my_factor <= 0.0 or self.camera_worker is None:
            self._interest = 0.0
            return
        try:
            react = self.camera_worker.get_motion_reaction()
        except Exception:                       # camera worker unhealthy — let interest lapse
            react = None
        if react:
            offset_yaw, offset_pitch, intensity, ts = react
            if ts != self._last_ts:             # a new motion event → re-target + refresh interest
                self._last_ts = ts
                cur_yaw = self._channels[CH_HEAD_YAW].p if self._channels is not None else 0.0
                cur_pitch = self._channels[CH_HEAD_PITCH].p if self._channels is not None else 0.0
                # Closed loop: target = where the head is now + the motion's offset from the current
                # view. As the head leans in, the next offset shrinks, so the target converges onto the
                # moving thing instead of overshooting. +yaw = left, +pitch = down.
                self._tgt_yaw = cur_yaw + float(offset_yaw)
                self._tgt_pitch = cur_pitch + float(offset_pitch)
                # Refresh interest. A small floor means even faint motion earns a subtle look while a
                # big, deliberate motion (a wave) commands a full watch — so it doesn't obsessively
                # stare at small continuous motion (typing). Sustained motion keeps this topped up.
                self._interest = min(1.0, 0.3 + 0.7 * float(intensity))
        # Interest lapses over release_s once events stop arriving → the head eases back to the face.
        self._interest = max(0.0, self._interest - dt / self._release_s)
        if self._interest <= 0.02 or self._tgt_yaw is None:
            return
        w = self._weight * self._interest * my_factor
        bus.pull(CH_HEAD_YAW, target=self._tgt_yaw, weight=w)
        bus.pull(CH_HEAD_PITCH, target=self._tgt_pitch, weight=w)


# ---------------------------------------------------------------------
# DirectedTurnVoice — ReSpeaker DoA-driven turn toward a sound source
# ---------------------------------------------------------------------


class DirectedTurnVoice:
    """One-shot turn-and-hold gesture aiming the head at a given yaw.

    Used by the audio coordinator when ReSpeaker's DoA estimate flags
    a sound source off-axis from the currently-tracked face. The voice:

      - Pulls `head.yaw` and `body_yaw` hard toward the DoA direction
        (PEAK_WEIGHT=4.0 — beats gaze decisively even at full BASE_WEIGHT=1.5).
      - SUPPRESSES `AttentionVoice` to ~0 during the turn-and-hold
        so face tracking doesn't drag the head back mid-gesture.
      - After the hold expires, weight decays smoothly to 0 over
        `release_duration`, releasing the channel back to AttentionVoice.

    Envelope (phases sum to TOTAL_S):
      1. Ramp-up over `turn_duration` (smoothstep)
      2. Hold at peak for `hold_duration`
      3. Ramp-down over `release_duration` (smoothstep)

    Body yaw target is `yaw * BODY_FRACTION` so the body absorbs part
    of the rotation — the head leads, the body follows.
    """

    name = "DirectedTurnVoice"

    #: TASK 145, AND THE ABSENCE IS THE DECISION. This voice holds NO
    #: `speed_cap_lease` although it is the fastest thing in the system --
    #: measured 2026-10-06 at the real integrator, 173.42 deg/s for a 60 deg
    #: turn over a 0.5 s ramp and 265.90 deg/s for 92 deg. Three reasons, and
    #: they are the opposite of LookVoice's: its amplitude IS a bearing the
    #: WIRE names (`look_at` with `kind != "person"` -> `look_yaw_with_hold`);
    #: the DoA input behind that path has an open sign question (brief 145
    #: item 5c -- `doa_deg` has 0 negatives in 101,387 rows) and rose 35-fold
    #: in the fifteen minutes before 2026-10-06's disarm; and it is therefore
    #: exactly the storming writer the budget exists for. So it is CAPPED,
    #: and that is a real behaviour change on a path that has never turned a
    #: real head from this package (`motion/consumer.py:62`).

    PEAK_WEIGHT = 4.0
    BODY_FRACTION = 0.2     # body rotates 20% of the head yaw
    RELEASE_DURATION_S = 0.5
    GAZE_SUPPRESSION = 0.0  # gaze fully silenced during turn+hold

    def __init__(
        self,
        yaw: float,
        turn_duration: float,
        hold_duration: float,
        t_start: float,
        pitch: float = 0.0,        # head.pitch target (rad). -pitch = head UP on this hardware. 0 = leave
                                   # pitch to gaze/breathing (the default — a plain yaw turn).
    ) -> None:
        self.yaw_target = float(yaw)
        self.body_yaw_target = self.yaw_target * self.BODY_FRACTION
        self.pitch_target = float(pitch)
        self.turn_duration = max(0.01, float(turn_duration))
        self.hold_duration = max(0.0, float(hold_duration))
        self.t_start = float(t_start)
        # Phase boundaries (relative to t_start).
        self._t_hold_start = self.turn_duration
        self._t_release_start = self.turn_duration + self.hold_duration
        self._t_end = self._t_release_start + self.RELEASE_DURATION_S

    def is_alive(self, t: float) -> bool:
        return (t - self.t_start) < self._t_end

    def _envelope(self, t: float) -> float:
        """0..1 weight envelope across the gesture lifetime."""
        elapsed = t - self.t_start
        if elapsed < 0.0:
            return 0.0
        if elapsed < self._t_hold_start:
            return _smoothstep(elapsed / self.turn_duration)
        if elapsed < self._t_release_start:
            return 1.0
        if elapsed < self._t_end:
            decay_t = elapsed - self._t_release_start
            return _smoothstep(1.0 - decay_t / self.RELEASE_DURATION_S)
        return 0.0

    def suppress(self, t: float, sup: dict[str, float]) -> None:
        """Silence AttentionVoice while the turn is in progress (any
        non-zero envelope). After voice dies, normal gaze resumes."""
        if not self.is_alive(t):
            return
        if self._envelope(t) <= 0.0:
            return
        sup["AttentionVoice"] = min(
            sup.get("AttentionVoice", 1.0), self.GAZE_SUPPRESSION,
        )
        # A DoA turn outranks the aesthetic motion reflex — silence it so it doesn't dilute the turn.
        sup["MotionReactionVoice"] = min(
            sup.get("MotionReactionVoice", 1.0), self.GAZE_SUPPRESSION,
        )

    def contribute(
        self, t: float, dt: float, bus: "ForceBus", my_factor: float,
    ) -> None:
        env = self._envelope(t)
        if env <= 0.0 or my_factor <= 0.0:
            return
        w = env * self.PEAK_WEIGHT * my_factor
        bus.pull(CH_HEAD_YAW, target=self.yaw_target, weight=w)
        bus.pull(CH_BODY_YAW, target=self.body_yaw_target, weight=w)
        if self.pitch_target != 0.0:
            # Optional pitch (e.g. glance UP toward a standing person when turning to an off-camera sound).
            # Rides the same envelope, so it holds through the turn then releases the channel back to gaze.
            bus.pull(CH_HEAD_PITCH, target=self.pitch_target, weight=w)


# ---------------------------------------------------------------------
# ParkVoice — high-weight pull to neutral with broad suppression
# ---------------------------------------------------------------------


class ParkVoice:
    """Pulls every channel toward 0 and suppresses everything else.

    Used by `stop_moves` and shutdown. Self-deregisters once all
    channels are at-rest (|p| and |v| both below thresholds).

    Suppression list matches §5.10 of the design doc: everything that
    could fight the park gets pushed to 0 — including emotion's mass
    modulation, which would otherwise make a sad shutdown take ~5 s.
    """

    name = "ParkVoice"

    WEIGHT = 2.0
    P_THRESHOLD = 1e-3
    V_THRESHOLD = 1e-3
    # Max time before we give up and declare done anyway (so a stuck
    # voice doesn't pin park forever).
    MAX_DURATION_S = 5.0

    SUPPRESSED = (
        "AttentionVoice", "EmotionVoice", "BreathingVoice",
        "ListeningVoice", "ProcessingVoice", "SpeechWobbleVoice",
        "LookVoice", "DirectedTurnVoice", "MoodVoice", "MotionReactionVoice",
        # NodVoice and SurprisedImpulseVoice fire velocity-space
        # impulses — if a nod or surprise lands during park, the
        # impulse adds to the park-trajectory velocity and lengthens
        # shutdown. Park needs a clean settle.
        "NodVoice", "SurprisedImpulseVoice",
        # A held doze pose (and its damping modulation) would fight the
        # park trajectory the same way — park wins over rest.
        "RestingVoice",
    )

    def __init__(self, channels: list, t_start: float) -> None:
        # Manager passes its `channels` list so we can check at-rest
        # status. Not stored beyond what's needed for is_alive().
        self._channels = channels
        self.t_start = t_start
        self._dead = False

    def is_alive(self, t: float) -> bool:
        if self._dead:
            return False
        if (t - self.t_start) > self.MAX_DURATION_S:
            self._dead = True
            return False
        # Check at-rest: every channel must be near 0 in both p and v.
        for ch in self._channels:
            if abs(ch.p) > self.P_THRESHOLD or abs(ch.v) > self.V_THRESHOLD:
                return True
        # All channels at rest — done.
        self._dead = True
        return False

    def suppress(self, t: float, sup: dict[str, float]) -> None:
        if self._dead:
            return
        for name in self.SUPPRESSED:
            sup[name] = min(sup.get(name, 1.0), 0.0)

    def contribute(
        self, t: float, dt: float, bus: "ForceBus", my_factor: float,
    ) -> None:
        w = self.WEIGHT * my_factor
        for i in range(N_CHANNELS):
            bus.pull(i, target=0.0, weight=w)


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------


def _smoothstep(x: float) -> float:
    """Standard smoothstep — accepts x in [0, 1]; clamps outside that."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    return x * x * (3.0 - 2.0 * x)
