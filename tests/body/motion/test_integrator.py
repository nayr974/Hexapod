"""Unit tests for the motion integrator core.

These tests run the integrator at a fixed simulated dt without any
hardware. They validate the math from §4 of docs/motor-control-rewrite.md:

  - Asymptotic settling with adaptive damping (no overshoot)
  - Weighted-average of stacked pulls
  - Impulses behave as velocity-space kicks
  - Gravity tilts equilibrium correctly
  - Modulation scales mass / stiffness / damping
  - Rate limit and soft limits hold
  - Two-pass voice processing: suppression set in pass 1 is read in pass 2
  - Defensive guardrails (clamp_weights, clamp_modulation)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import pytest

from body.motion.bus import ForceBus
from body.motion.channels import (
    CH_ANT_LEFT,
    CH_ANT_RIGHT,
    CH_BODY_YAW,
    CH_HEAD_PITCH,
    CH_HEAD_ROLL,
    CH_HEAD_TX,
    CH_HEAD_TY,
    CH_HEAD_TZ,
    CH_HEAD_YAW,
    CHANNEL_NAMES,
    N_CHANNELS,
    Channel,
    build_default_channels,
)
from body.motion.integrator import DT_MAX, TARGET_HZ, step


# Simulation default — fixed dt at the integrator's target rate.
DT = 1.0 / TARGET_HZ


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------


@dataclass
class FakeVoice:
    """Configurable test voice. Lets a test set pulls / impulses / etc.
    declaratively without writing a one-off voice class per case.

    Impulses fire ONCE — they're cleared after the first contribute()
    call — so a test can assert "one kick happened" without re-firing
    every tick. Pulls / gravities / modulations persist (these are
    "continuous" intent).
    """
    name: str = "fake"
    alive: bool = True
    pulls: list[tuple[int, float, float]] = field(default_factory=list)
    impulses: list[tuple[int, float]] = field(default_factory=list)
    gravities: list[tuple[int, float]] = field(default_factory=list)
    modulations: list[tuple[int, dict]] = field(default_factory=list)
    # If non-empty, this voice will write into the suppression dict
    # during pass 1. Key = target voice name, value = factor.
    suppress_targets: dict[str, float] = field(default_factory=dict)
    # Captured per-call so tests can assert what `my_factor` was on the
    # most recent contribute().
    last_my_factor: float = 1.0

    def is_alive(self, t: float) -> bool:
        return self.alive

    def suppress(self, t: float, sup: dict[str, float]) -> None:
        for name, factor in self.suppress_targets.items():
            # Min-merge so two voices targeting the same victim can't
            # accidentally raise the factor.
            sup[name] = min(sup.get(name, 1.0), factor)

    def contribute(
        self, t: float, dt: float, bus: ForceBus, my_factor: float,
    ) -> None:
        self.last_my_factor = my_factor
        for ch, target, weight in self.pulls:
            bus.pull(ch, target, weight * my_factor)
        for ch, force in self.gravities:
            bus.gravity(ch, force * my_factor)
        for ch, kwargs in self.modulations:
            bus.modulate(ch, **kwargs)
        # Impulses are one-shot: fire then clear.
        for ch, dv in self.impulses:
            bus.impulse(ch, dv * my_factor)
        self.impulses.clear()


def run_for(channels, voices, n_ticks: int, dt: float = DT, t_start: float = 0.0):
    """Run the integrator for `n_ticks` and return the position history
    for every channel. Useful for asserting "no overshoot" or "peaks at
    expected value"."""
    history: list[list[float]] = [[ch.p for ch in channels]]
    t = t_start
    for _ in range(n_ticks):
        step(channels, voices, t, dt)
        t += dt
        history.append([ch.p for ch in channels])
    return history


# ---------------------------------------------------------------------
# Channel module
# ---------------------------------------------------------------------


def test_default_channels_match_index_constants():
    """build_default_channels() returns 9 channels in CH_* order."""
    channels = build_default_channels()
    assert len(channels) == N_CHANNELS
    assert len(CHANNEL_NAMES) == N_CHANNELS
    # Body yaw is the heavy one — quick way to confirm ordering.
    assert channels[CH_BODY_YAW].mass_base == 2.0
    # Antennas have the highest stiffness.
    assert channels[CH_ANT_LEFT].stiffness_base == 25.0
    assert channels[CH_ANT_RIGHT].stiffness_base == 25.0
    # Head yaw has the widest soft range.
    assert channels[CH_HEAD_YAW].soft_hi == pytest.approx(1.6)


def test_channel_starts_at_zero():
    ch = Channel()
    assert ch.p == 0.0
    assert ch.v == 0.0


# ---------------------------------------------------------------------
# ForceBus basics
# ---------------------------------------------------------------------


def test_bus_pull_weight_zero_is_noop():
    bus = ForceBus(N_CHANNELS)
    bus.pull(CH_HEAD_YAW, target=1.0, weight=0.0)
    bus.pull(CH_HEAD_YAW, target=1.0, weight=-0.5)  # negative ignored
    target, weight = bus.weighted_target(CH_HEAD_YAW)
    assert weight == 0.0


def test_bus_pull_weighted_average():
    """Two pulls on the same channel weight-average their targets."""
    bus = ForceBus(N_CHANNELS)
    bus.pull(CH_HEAD_YAW, target=1.0, weight=1.0)
    bus.pull(CH_HEAD_YAW, target=-1.0, weight=3.0)
    target, weight = bus.weighted_target(CH_HEAD_YAW)
    # (1*1 + -1*3) / (1+3) = -0.5
    assert target == pytest.approx(-0.5)
    assert weight == pytest.approx(4.0)


def test_bus_modulation_compounds():
    bus = ForceBus(N_CHANNELS)
    bus.modulate(CH_HEAD_YAW, mass_mul=2.0)
    bus.modulate(CH_HEAD_YAW, mass_mul=3.0)
    assert bus.mass_mul[CH_HEAD_YAW] == pytest.approx(6.0)


def test_bus_clamp_weights_preserves_target():
    """Clamping high weights shouldn't change which target the channel
    eventually settles toward — only the spring strength."""
    bus = ForceBus(N_CHANNELS)
    bus.pull(CH_HEAD_YAW, target=0.5, weight=100.0)
    target_before, _ = bus.weighted_target(CH_HEAD_YAW)
    bus.clamp_weights(max_weight=10.0)
    target_after, weight_after = bus.weighted_target(CH_HEAD_YAW)
    assert target_after == pytest.approx(target_before)
    assert weight_after == pytest.approx(10.0)


def test_bus_clamp_modulation():
    bus = ForceBus(N_CHANNELS)
    bus.modulate(CH_HEAD_YAW, mass_mul=100.0)
    bus.modulate(CH_HEAD_PITCH, mass_mul=0.001)
    bus.clamp_modulation(min_factor=0.1, max_factor=5.0)
    assert bus.mass_mul[CH_HEAD_YAW] == pytest.approx(5.0)
    assert bus.mass_mul[CH_HEAD_PITCH] == pytest.approx(0.1)


# ---------------------------------------------------------------------
# Asymptotic settling (single pull, default rest weight)
# ---------------------------------------------------------------------


def test_single_pull_asymptotes_to_weighted_average_of_voice_and_rest():
    """A single voice at weight=1, target=1, rest=0, rest_weight=0.1.

    Steady state: spring forces balance, so
        weight*(target - p) + rest_weight*(rest - p) = 0
        => p = (weight*target + rest_weight*rest) / (weight + rest_weight)
        = (1*1 + 0.1*0) / 1.1 ≈ 0.9091
    """
    ch = Channel(
        mass_base=1.0, stiffness_base=16.0,
        rest=0.0, rest_weight=0.1,
        rate_limit=10.0, soft_lo=-10.0, soft_hi=10.0,
    )
    voice = FakeVoice(pulls=[(0, 1.0, 1.0)])
    history = run_for([ch], [voice], n_ticks=400)  # ~8.5 s
    final = history[-1][0]
    expected = (1.0 * 1.0 + 0.1 * 0.0) / 1.1
    assert final == pytest.approx(expected, abs=1e-3)


def test_single_pull_no_overshoot_under_critical_damping():
    """With damping_mul=1.0 (critical), the response is monotonic to
    the target. No tick should produce a position past the steady-state
    value."""
    ch = Channel(
        mass_base=1.0, stiffness_base=16.0,
        rest=0.0, rest_weight=0.1,
        rate_limit=10.0, soft_lo=-10.0, soft_hi=10.0,
    )
    voice = FakeVoice(pulls=[(0, 1.0, 1.0)])
    history = run_for([ch], [voice], n_ticks=300)
    steady = (1.0 * 1.0 + 0.1 * 0.0) / 1.1
    peak = max(row[0] for row in history)
    # Small tolerance for discrete-time discretisation; critical damping
    # in continuous time has zero overshoot, but discrete Euler at
    # finite dt can introduce a few percent.
    assert peak <= steady * 1.02, (
        f"Critical damping should not overshoot but peak={peak:.4f} "
        f"vs steady-state={steady:.4f}"
    )


def test_settling_time_at_ω_around_4():
    """With our default parameters (k=16, m=1, rest_weight=0.1, voice weight=1.0):
    effective k_total = 16 * 1.1 = 17.6; ω = sqrt(17.6) ≈ 4.2;
    settling-to-5% time ≈ 3/ω ≈ 0.71 s."""
    ch = Channel(
        mass_base=1.0, stiffness_base=16.0,
        rest=0.0, rest_weight=0.1,
        rate_limit=10.0, soft_lo=-10.0, soft_hi=10.0,
    )
    voice = FakeVoice(pulls=[(0, 1.0, 1.0)])
    steady = 1.0 / 1.1
    # Run until p is within 5% of steady, count ticks.
    t = 0.0
    ticks_to_settle = None
    for i in range(2000):
        step([ch], [voice], t, DT)
        t += DT
        if abs(ch.p - steady) / steady < 0.05:
            ticks_to_settle = i + 1
            break
    assert ticks_to_settle is not None
    settle_time = ticks_to_settle * DT
    # Expect between 0.5 and 1.0 s; theoretical is 0.71 s.
    assert 0.4 < settle_time < 1.2, f"Settle time {settle_time:.3f}s out of range"


# ---------------------------------------------------------------------
# Stacked voices
# ---------------------------------------------------------------------


def test_two_voices_with_opposite_targets_balance_near_zero():
    """Voice A pulls to +1 with weight 0.5; voice B pulls to -1 with
    weight 0.5. The weighted-average target is 0, so equilibrium sits
    near 0 (with a tiny tilt from rest=0 reinforcing)."""
    ch = Channel(
        mass_base=1.0, stiffness_base=16.0,
        rest=0.0, rest_weight=0.1,
        rate_limit=10.0, soft_lo=-10.0, soft_hi=10.0,
    )
    a = FakeVoice(name="a", pulls=[(0, +1.0, 0.5)])
    b = FakeVoice(name="b", pulls=[(0, -1.0, 0.5)])
    history = run_for([ch], [a, b], n_ticks=400)
    assert history[-1][0] == pytest.approx(0.0, abs=1e-3)


def test_two_voices_same_direction_higher_total_weight_overpowers_rest():
    """Voice A weight 1.0 target +1.0, voice B weight 1.0 target +1.0.
    Combined weight 2.0, target avg +1.0, rest weight 0.1.
    Steady-state: (2*1 + 0.1*0) / 2.1 ≈ 0.952 — closer to target than
    a single voice would get (which was 0.909)."""
    ch = Channel(
        mass_base=1.0, stiffness_base=16.0,
        rest=0.0, rest_weight=0.1,
        rate_limit=10.0, soft_lo=-10.0, soft_hi=10.0,
    )
    a = FakeVoice(name="a", pulls=[(0, +1.0, 1.0)])
    b = FakeVoice(name="b", pulls=[(0, +1.0, 1.0)])
    history = run_for([ch], [a, b], n_ticks=400)
    assert history[-1][0] == pytest.approx(2.0 / 2.1, abs=1e-3)


# ---------------------------------------------------------------------
# Impulse
# ---------------------------------------------------------------------


def test_impulse_produces_peak_displacement_then_returns():
    """An impulse kicks velocity once, then the channel oscillates back
    to rest under the rest-pose spring. With critical damping it should
    swing past zero then come back without overshooting."""
    ch = Channel(
        mass_base=1.0, stiffness_base=16.0,
        rest=0.0, rest_weight=0.1,
        rate_limit=10.0, soft_lo=-10.0, soft_hi=10.0,
    )
    voice = FakeVoice(impulses=[(0, -1.5)])
    # First tick fires the impulse (which clears it inside FakeVoice).
    history = run_for([ch], [voice], n_ticks=600)
    # Initial velocity kick is -1.5, so first peak displacement is negative.
    min_p = min(row[0] for row in history)
    max_p = max(row[0] for row in history)
    # Just sanity-check: peak negative is bigger than 0.05 (real motion),
    # and we return near rest by the end of the sim.
    assert min_p < -0.05, f"Impulse should produce visible displacement, got min_p={min_p}"
    assert abs(history[-1][0]) < 0.01, (
        f"Channel should be near rest after long sim; got {history[-1][0]}"
    )
    # Critical damping → max should be ~0 (no overshoot past rest).
    assert max_p < 0.02


def test_impulse_independent_of_dt():
    """Impulse semantics: dv is applied directly, not as acceleration*dt.
    A given impulse value produces the same velocity step at any dt."""
    # Wider range so dt doesn't trigger soft limit bounces.
    ch1 = Channel(rate_limit=10.0, soft_lo=-10.0, soft_hi=10.0)
    ch2 = Channel(rate_limit=10.0, soft_lo=-10.0, soft_hi=10.0)
    v1 = FakeVoice(impulses=[(0, 1.0)])
    v2 = FakeVoice(impulses=[(0, 1.0)])
    # One tick at default dt vs one tick at half dt — both should bump
    # velocity to ≈1.0 (minus a small bit from the first acceleration
    # half-step under the rest pull, which is negligible at t=0, p=0).
    step([ch1], [v1], t=0.0, dt=DT)
    step([ch2], [v2], t=0.0, dt=DT * 0.5)
    # ch1 had more dt → velocity then integrated into position once;
    # ch2 had less. But the impulse velocity itself is dt-independent.
    # At p=0 with no pull, the only force is from rest=0 (zero), so
    # both should have v ≈ 1.0 immediately after the impulse.
    assert ch1.v == pytest.approx(1.0, abs=1e-6)
    assert ch2.v == pytest.approx(1.0, abs=1e-6)


def test_impulse_clears_after_one_tick():
    """Our FakeVoice clears impulses after firing. The integrator
    should not re-apply the same impulse on subsequent ticks."""
    ch = Channel(rate_limit=10.0, soft_lo=-10.0, soft_hi=10.0)
    voice = FakeVoice(impulses=[(0, 1.0)])
    step([ch], [voice], t=0.0, dt=DT)
    v_after_kick = ch.v
    assert v_after_kick == pytest.approx(1.0, abs=1e-6)
    # Run another 5 ticks; no further impulse, velocity should decay
    # back toward zero under the rest spring.
    for _ in range(5):
        step([ch], [voice], t=0.0, dt=DT)
    assert abs(ch.v) < v_after_kick


# ---------------------------------------------------------------------
# Gravity
# ---------------------------------------------------------------------


def test_gravity_alone_shifts_equilibrium():
    """With no voice pull, just a gravity force, the channel settles at
    p_eq where rest_spring + gravity = 0:
        rest_weight * stiffness * (rest - p_eq) + gravity = 0
        => p_eq = rest + gravity / (rest_weight * stiffness)

    For our defaults: rest_weight=0.1, stiffness=16, gravity=-1.6
    => p_eq = 0 + (-1.6 / 1.6) = -1.0
    """
    ch = Channel(
        mass_base=1.0, stiffness_base=16.0,
        rest=0.0, rest_weight=0.1,
        rate_limit=10.0, soft_lo=-10.0, soft_hi=10.0,
    )
    voice = FakeVoice(gravities=[(0, -1.6)])
    history = run_for([ch], [voice], n_ticks=600)
    expected = 0.0 + (-1.6) / (0.1 * 16.0)
    assert history[-1][0] == pytest.approx(expected, abs=5e-3)


def test_gravity_with_opposing_pull_finds_balanced_equilibrium():
    """The §5.8 / §4 case: sad's gravity vs listening's pull.

    Pull: weight=0.5, target=0.5. Gravity: -1.6.
    Spring forces at equilibrium (v=0, accel=0):
      stiffness * weight * (target - p) + stiffness * rest_weight * (rest - p) + gravity = 0
      16 * 0.5 * (0.5 - p) + 16 * 0.1 * (0 - p) + (-1.6) = 0
      4 - 8p - 1.6p - 1.6 = 0
      2.4 = 9.6p
      p ≈ 0.25
    """
    ch = Channel(
        mass_base=1.0, stiffness_base=16.0,
        rest=0.0, rest_weight=0.1,
        rate_limit=10.0, soft_lo=-10.0, soft_hi=10.0,
    )
    listen = FakeVoice(name="listen", pulls=[(0, 0.5, 0.5)])
    sad = FakeVoice(name="sad", gravities=[(0, -1.6)])
    history = run_for([ch], [listen, sad], n_ticks=600)
    expected = 2.4 / 9.6  # ≈ 0.25
    assert history[-1][0] == pytest.approx(expected, abs=5e-3)


# ---------------------------------------------------------------------
# Modulation
# ---------------------------------------------------------------------


def test_mass_modulation_slows_response():
    """Doubling mass roughly halves the natural frequency (ω = sqrt(k/m)),
    which roughly doubles the time to reach steady state."""
    # Two identical channels and voices; one channel will be modulated
    # to mass×4 via a separate "mass voice".
    ch_normal = Channel(rate_limit=10.0, soft_lo=-10.0, soft_hi=10.0)
    ch_heavy = Channel(rate_limit=10.0, soft_lo=-10.0, soft_hi=10.0)
    pull_normal = FakeVoice(name="pull_n", pulls=[(0, 1.0, 1.0)])
    pull_heavy = FakeVoice(name="pull_h", pulls=[(0, 1.0, 1.0)])
    heavy_mass = FakeVoice(name="mass", modulations=[(0, dict(mass_mul=4.0))])

    # Run each independently for the same number of ticks.
    t = 0.0
    for _ in range(50):
        step([ch_normal], [pull_normal], t, DT)
        step([ch_heavy], [pull_heavy, heavy_mass], t, DT)
        t += DT

    # Normal channel should be closer to its target than the heavy one.
    assert ch_normal.p > ch_heavy.p, (
        f"Heavy (mass×4) channel should lag behind normal — "
        f"normal={ch_normal.p:.3f}, heavy={ch_heavy.p:.3f}"
    )


def test_stiffness_modulation_changes_settling():
    """Reducing stiffness lowers ω, slowing the approach to target."""
    ch_normal = Channel(rate_limit=10.0, soft_lo=-10.0, soft_hi=10.0)
    ch_soft = Channel(rate_limit=10.0, soft_lo=-10.0, soft_hi=10.0)
    pull = FakeVoice(name="pull", pulls=[(0, 1.0, 1.0)])
    soft = FakeVoice(name="soft", modulations=[(0, dict(stiffness_mul=0.25))])

    t = 0.0
    for _ in range(50):
        step([ch_normal], [pull], t, DT)
        step([ch_soft], [pull, soft], t, DT)
        t += DT

    assert ch_normal.p > ch_soft.p


# ---------------------------------------------------------------------
# Rate limit and soft limits
# ---------------------------------------------------------------------


def test_rate_limit_caps_velocity():
    """A massive impulse should be capped at rate_limit, never exceed it."""
    ch = Channel(
        rate_limit=3.0, soft_lo=-10.0, soft_hi=10.0,
        stiffness_base=16.0, rest_weight=0.1, mass_base=1.0,
    )
    voice = FakeVoice(impulses=[(0, 100.0)])  # huge kick
    step([ch], [voice], t=0.0, dt=DT)
    # After the impulse, velocity is clamped to ±rate_limit.
    assert abs(ch.v) <= 3.0 + 1e-9


def test_soft_limit_bounces_elastically():
    """A channel driven hard past its soft limit should bounce with
    velocity reduced (elastic factor)."""
    ch = Channel(
        rate_limit=10.0, soft_lo=-1.0, soft_hi=1.0,
        stiffness_base=16.0, rest_weight=0.1, mass_base=1.0,
    )
    # Pull strongly to +5 (way past soft_hi=1.0).
    voice = FakeVoice(pulls=[(0, 5.0, 5.0)])
    history = run_for([ch], [voice], n_ticks=200)
    # Position must stay at or below soft_hi after first impact.
    assert all(row[0] <= 1.0 + 1e-9 for row in history)


# ---------------------------------------------------------------------
# Suppression / two-pass
# ---------------------------------------------------------------------


def test_suppression_set_in_pass_1_reduces_voice_in_pass_2():
    """A voice that gets a my_factor < 1.0 should contribute proportionally less."""
    ch = Channel(
        rate_limit=10.0, soft_lo=-10.0, soft_hi=10.0,
        stiffness_base=16.0, rest_weight=0.1, mass_base=1.0,
    )
    # Victim is named explicitly so the suppressor can target it.
    victim = FakeVoice(name="victim", pulls=[(0, 1.0, 1.0)])
    suppressor = FakeVoice(name="sup", suppress_targets={"victim": 0.0})
    history = run_for([ch], [suppressor, victim], n_ticks=600)
    # With my_factor=0, victim contributes weight=0 effectively, so
    # only the rest pull is active. Channel settles at rest=0.
    assert history[-1][0] == pytest.approx(0.0, abs=1e-3)
    # And the captured my_factor confirms the path was exercised.
    assert victim.last_my_factor == 0.0


def test_suppression_min_merges():
    """Two suppressors targeting the same victim min-merge their factors."""
    ch = Channel(rate_limit=10.0, soft_lo=-10.0, soft_hi=10.0)
    victim = FakeVoice(name="victim", pulls=[(0, 1.0, 1.0)])
    suppressor_a = FakeVoice(name="a", suppress_targets={"victim": 0.5})
    suppressor_b = FakeVoice(name="b", suppress_targets={"victim": 0.2})
    step([ch], [suppressor_a, suppressor_b, victim], t=0.0, dt=DT)
    # The lower factor (0.2) wins.
    assert victim.last_my_factor == pytest.approx(0.2)


def test_voice_without_suppress_method_is_skipped_cleanly():
    """A voice that doesn't implement suppress() shouldn't break pass 1."""

    # Define a minimal voice — no suppress method.
    class MinimalVoice:
        name = "min"

        def is_alive(self, t):
            return True

        def contribute(self, t, dt, bus, my_factor):
            bus.pull(CH_HEAD_YAW, target=0.5, weight=1.0)

    channels = build_default_channels()
    voices = [MinimalVoice()]
    step(channels, voices, t=0.0, dt=DT)
    # No exception means pass 1 handled the missing suppress() correctly.
    assert channels[CH_HEAD_YAW].p > 0.0


def test_dead_voice_skipped_in_contribute():
    """A voice with is_alive=False should not contribute, even if
    `contribute` would otherwise produce output."""
    ch = Channel(rate_limit=10.0, soft_lo=-10.0, soft_hi=10.0)
    voice = FakeVoice(alive=False, pulls=[(0, 1.0, 1.0)])
    history = run_for([ch], [voice], n_ticks=200)
    # Channel should still be at zero (only rest is pulling).
    assert history[-1][0] == pytest.approx(0.0, abs=1e-6)


# ---------------------------------------------------------------------
# dt clamp
# ---------------------------------------------------------------------


def test_dt_clamped_to_max():
    """A large dt should be clamped to DT_MAX — the channel position
    after one tick should match running with DT_MAX, not the requested dt."""
    ch_a = Channel(rate_limit=10.0, soft_lo=-10.0, soft_hi=10.0)
    ch_b = Channel(rate_limit=10.0, soft_lo=-10.0, soft_hi=10.0)
    voice_a = FakeVoice(name="a", pulls=[(0, 1.0, 1.0)])
    voice_b = FakeVoice(name="b", pulls=[(0, 1.0, 1.0)])

    # Channel A: one huge dt (will be clamped).
    step([ch_a], [voice_a], t=0.0, dt=1.0)
    # Channel B: one tick at DT_MAX explicitly.
    step([ch_b], [voice_b], t=0.0, dt=DT_MAX)

    assert ch_a.p == pytest.approx(ch_b.p, rel=1e-6)
    assert ch_a.v == pytest.approx(ch_b.v, rel=1e-6)


# ---------------------------------------------------------------------
# Independence across channels
# ---------------------------------------------------------------------


def test_pull_on_one_channel_doesnt_affect_another():
    """A voice pulling on head.yaw shouldn't move head.pitch."""
    channels = build_default_channels()
    voice = FakeVoice(pulls=[(CH_HEAD_YAW, 0.5, 1.0)])
    run_for(channels, [voice], n_ticks=100)
    # head.yaw moves; head.pitch stays at rest.
    assert channels[CH_HEAD_YAW].p > 0.1
    assert abs(channels[CH_HEAD_PITCH].p) < 1e-6


def test_all_channels_independent():
    """Apply different pulls to each channel; each should settle at its
    own expected steady-state regardless of the others."""
    channels = build_default_channels()
    voices = [
        FakeVoice(name=f"v{i}", pulls=[(i, 0.5 * (1 if i % 2 == 0 else -1), 1.0)])
        for i in range(N_CHANNELS)
    ]
    run_for(channels, voices, n_ticks=600)
    # Each channel should be near its own steady-state. We don't check
    # exact values (the per-channel rest_weight varies); just that the
    # sign of each commanded position matches the sign of its pull target.
    for i, ch in enumerate(channels):
        target_sign = 1 if i % 2 == 0 else -1
        # Body yaw is slower (mass=2, low stiffness) — wider tolerance.
        assert ch.p * target_sign > 0, (
            f"Channel {i} ({CHANNEL_NAMES[i]}) sign mismatch: p={ch.p}"
        )
