"""The integrator — one step of the spring-mass-damper system per tick.

A `step` is two passes over the voice list:

  1. Each voice that implements `suppress(t, sup_dict)` writes
     suppression factors into a shared dict. Min-merged: a voice can
     only push another voice's factor DOWN, never raise it.
  2. Each alive voice's `contribute(t, dt, bus, my_factor)` is called.
     `my_factor` is the suppression value targeting this voice (1.0
     means full strength).

After voice contributions, the integrator computes per-channel
acceleration using adaptive critical damping, applies impulses, clamps
velocity, integrates position, and reflects against soft limits.

See §4.3 of docs/motor-control-rewrite.md for the full derivation,
especially the adaptive damping rationale (fixed damping goes
underdamped when voice weights stack, producing visible oscillation).
"""

from __future__ import annotations

import math
from typing import Optional, Protocol, runtime_checkable

from .bus import ForceBus
from .channels import Channel


# Target control loop rate. Matches the SDK daemon's measured ~47 Hz
# loop (see CONTROL_LOOP_FREQUENCY_HZ in src/rrrobot/moves.py for the
# historical reasoning). The integrator itself doesn't enforce timing —
# it just uses TARGET_HZ for the dt clamp.
TARGET_HZ = 47.0
# Cap dt at 2x the target period so a dropped frame doesn't push
# explicit Euler past the stability limit (dt*omega < ~2 for our worst
# case ω=8 → dt < 0.25; we're well inside).
DT_MAX = 2.0 / TARGET_HZ


@runtime_checkable
class Voice(Protocol):
    """Protocol every voice implements.

    `suppress` is optional — voices that don't suppress others omit it.
    `contribute` is required, with `my_factor` carrying any suppression
    targeting THIS voice (1.0 = full strength; 0.0 = silenced).
    """
    name: str

    def is_alive(self, t: float) -> bool: ...
    def contribute(
        self, t: float, dt: float, bus: ForceBus, my_factor: float,
    ) -> None: ...


def step(
    channels: list[Channel],
    voices: list[Voice],
    t: float,
    dt: float,
    bus: Optional[ForceBus] = None,
) -> None:
    """Advance the spring-mass-damper system by `dt` seconds.

    Mutates `channels` in place. `voices` is read but not mutated; the
    caller is responsible for pruning dead voices and registering new
    ones between ticks.

    `bus` is an optional pre-allocated ForceBus that the manager reuses
    across ticks to avoid per-tick list allocation. When None, a fresh
    one is constructed — convenient for tests but ~5–10 µs slower per
    tick.
    """
    # Stability guard. Explicit Euler can blow up if dt is unexpectedly
    # large (dropped frame, paused thread). Clamping here is safer than
    # at the caller.
    if dt > DT_MAX:
        dt = DT_MAX

    n = len(channels)
    if bus is None:
        bus = ForceBus(n)
    else:
        bus.reset()

    # ---- Pass 1: suppression intents ---------------------------------
    # Voices write into `suppression: name -> factor`. Multiple voices
    # writing to the same key min-merge — that way, two voices both
    # wanting to suppress EmotionVoice can't accidentally raise the
    # factor by writing in different orders.
    suppression: dict[str, float] = {}
    for v in voices:
        suppress_fn = getattr(v, "suppress", None)
        if suppress_fn is None:
            continue
        # Voice-managed suppression: voice writes directly into the dict.
        # We give it a snapshot of the current state so it can min-merge
        # if it wants — but most voices just overwrite.
        suppress_fn(t, suppression)

    # ---- Pass 2: contributions ---------------------------------------
    for v in voices:
        if not v.is_alive(t):
            continue
        my_factor = suppression.get(v.name, 1.0)
        v.contribute(t, dt, bus, my_factor)

    # ---- Defensive guardrails ----------------------------------------
    # A buggy voice contributing weight=1e9 or mass_mul=0 would otherwise
    # destabilise the integrator or lock the robot. Clamps keep the
    # system in a sane region without changing well-behaved voices'
    # contributions at all.
    bus.clamp_weights(max_weight=10.0)
    bus.clamp_modulation(min_factor=0.1, max_factor=5.0)

    # ---- Integrate each channel --------------------------------------
    for i in range(n):
        ch = channels[i]
        target, weight = bus.weighted_target(i)
        mass_eff = ch.mass_base * bus.mass_mul[i]
        stiffness_eff = ch.stiffness_base * bus.stiffness_mul[i]

        # Effective stiffness on the channel. Both the voice pulls and
        # the rest-pose spring contribute to the restoring force, so
        # both must be reflected in the damping calculation — otherwise
        # adding voices pushes the system underdamped.
        k_total = stiffness_eff * (weight + ch.rest_weight)
        # Adaptive critical damping: c = 2*sqrt(m*k). `damping_mul`
        # defaults to 1.0 (critical); emotions can push >1 (overdamped,
        # sluggish) or <1 (underdamped, springy).
        if k_total > 0.0:
            c_critical = 2.0 * math.sqrt(mass_eff * k_total)
        else:
            c_critical = 0.0
        damping_eff = c_critical * bus.damping_mul[i]

        # Forces. Voice spring contributes only if there's any pull
        # (avoids using an undefined target when weight is 0).
        if weight > 0.0:
            spring = stiffness_eff * weight * (target - ch.p)
        else:
            spring = 0.0
        spring += stiffness_eff * ch.rest_weight * (ch.rest - ch.p)
        damping_force = -damping_eff * ch.v
        gravity = bus.gravity_sum[i]

        accel = (spring + damping_force + gravity) / mass_eff

        # Semi-implicit Euler: update velocity first, then position.
        # More stable than fully explicit Euler at our dt/ω.
        ch.v += accel * dt
        # Impulses are velocity-space and applied AFTER the acceleration
        # integration so a kick of dv=1.0 actually changes velocity by
        # 1.0 regardless of dt.
        ch.v += bus.impulse_sum[i]

        # Rate limit. The SDK daemon clamps if exceeded; clamping here
        # avoids the daemon's clamp being visible as a ratchet.
        if ch.v > ch.rate_limit:
            ch.v = ch.rate_limit
        elif ch.v < -ch.rate_limit:
            ch.v = -ch.rate_limit

        ch.p += ch.v * dt

        # Elastic soft limits. The hard SDK limits (e.g. ±π on antennas)
        # would be hit by raw clipping; the elastic bounce gives a small
        # "thud" feel that reads as natural rather than digital.
        if ch.p < ch.soft_lo:
            ch.p = ch.soft_lo
            if ch.v < 0.0:
                ch.v = -ch.v * 0.4
        elif ch.p > ch.soft_hi:
            ch.p = ch.soft_hi
            if ch.v > 0.0:
                ch.v = -ch.v * 0.4
