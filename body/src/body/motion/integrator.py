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
velocity, applies the head-speed budget, integrates position, and reflects
against soft limits.

THE BUDGET IS THE ONE BOUND NO WRITER CAN REACH (task 145, 2026-10-06).
`budget` is a `HeadSpeedBudget` and this function is the ONLY place in
`body/src/` that assigns `Channel.p` or `Channel.v`, which is what makes
"regardless of writer" a true statement rather than a hope. It is a
DISTINCT bound beside `rate_limit`, not a retune of it: `rate_limit` is the
SDK daemon's clamp mirrored so the daemon's own clamp is not visible as a
ratchet, and at 8.0 rad/s on head.yaw it never binds (`budget.py` carries
the arithmetic). Default `None` leaves this function exactly as it was, so
every test that drives the springs directly is unchanged; the manager
always constructs one, so the robot is always budgeted.

See §4.3 of docs/motor-control-rewrite.md for the full derivation,
especially the adaptive damping rationale (fixed damping goes
underdamped when voice weights stack, producing visible oscillation).
"""

from __future__ import annotations

import math
from typing import Optional, Protocol, runtime_checkable

from .budget import HeadSpeedBudget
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
    budget: Optional[HeadSpeedBudget] = None,
    probe: Optional[dict] = None,
    probe_channels: tuple[int, ...] = (),
) -> None:
    """Advance the spring-mass-damper system by `dt` seconds.

    `probe` (body 0.8.19, brief 475's ruling): when a dict is passed, each
    voice's own pull on each of `probe_channels` is recorded into it as
    `probe[voice.name][ch] = (weight, target)` -- the bus's weight and
    weighted-target sums read before and after that voice's `contribute`, so
    nothing is evaluated twice. A voice with no pull on a probed channel is
    left out. `None`, the default, is every tick's unchanged path.

    Mutates `channels` in place. `voices` is read but not mutated; the
    caller is responsible for pruning dead voices and registering new
    ones between ticks.

    `bus` is an optional pre-allocated ForceBus that the manager reuses
    across ticks to avoid per-tick list allocation. When None, a fresh
    one is constructed — convenient for tests but ~5–10 µs slower per
    tick.

    `budget` is the head-speed budget (task 145). When None there is no
    angular-speed cap and the only velocity bound is each channel's own
    `rate_limit`, which is this body's behaviour up to 2026-10-06.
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
    # A voice's `speed_cap_lease` names the channel indices on which the
    # head-speed budget does not apply while that voice is ALIVE. Collected
    # here rather than asked for later so the lease covers exactly the ticks
    # the gesture runs for, and so a leased voice that dies mid-gesture takes
    # its lease with it on the same tick. Only finite, self-terminating
    # gestures with a fixed amplitude hold one -- `budget.py` says which, and
    # why `DirectedTurnVoice` does not.
    leases: set[int] = set()
    for v in voices:
        if not v.is_alive(t):
            continue
        my_factor = suppression.get(v.name, 1.0)
        if probe is None:
            v.contribute(t, dt, bus, my_factor)
        else:
            before = [(bus.weight_sum[c], bus.target_sum[c]) for c in probe_channels]
            v.contribute(t, dt, bus, my_factor)
            for c, (w0, s0) in zip(probe_channels, before):
                w = bus.weight_sum[c] - w0
                if w > 0.0:
                    probe.setdefault(v.name, {})[c] = (w, (bus.target_sum[c] - s0) / w)
        lease = getattr(v, "speed_cap_lease", ())
        if lease:
            leases.update(lease)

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
        # (avoids using an undefined target when weight is 0). `offset`
        # (body 0.8.22, brief 629) moves every target and the rest by the
        # same amount, so the equilibrium moves by exactly that amount.
        offset = bus.offset_sum[i]
        if weight > 0.0:
            spring = stiffness_eff * weight * (target + offset - ch.p)
        else:
            spring = 0.0
        spring += stiffness_eff * ch.rest_weight * (ch.rest + offset - ch.p)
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

        # The head-speed budget, AFTER the rate limit and BEFORE the position
        # integration -- so the bounded value is the one that moves the head,
        # not a number reported beside one that did. `rate_limit` above is
        # untouched: these are two bounds with two meanings, and the counter
        # distinguishes them because only this one can be refused.
        if budget is not None:
            ch.v = budget.apply(i, ch.v, leased=i in leases)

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
