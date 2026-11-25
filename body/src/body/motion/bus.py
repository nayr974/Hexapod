"""ForceBus — per-tick scratchpad for voice contributions.

Voices call `pull` / `impulse` / `gravity` / `modulate` to express their
intent for the tick. The integrator reads the accumulated values and
turns them into per-channel acceleration.

Constructed fresh each tick (or reset via `reset`) — there is no
multi-tick state inside the bus. This guarantees commutativity within a
contribution pass.

See §4 of docs/motor-control-rewrite.md for the contribution-type
semantics. Quick recap:

  - pull(ch, target, weight): "I want this channel at `target`."
    Multiple pulls weight-average their targets; the total weight scales
    the spring force.
  - impulse(ch, dv): "Kick this channel's velocity by `dv` right now."
    One-shot velocity-space delta; spring naturally restores.
  - gravity(ch, force): "Add a constant force regardless of position."
    Tilts the channel's equilibrium without dictating a target.
  - modulate(ch, mass_mul, damping_mul, stiffness_mul): scale the
    channel's physics multiplicatively. Multiple voices' multiplications
    compound.
  - offset(ch, d): "Hold this channel `d` away from wherever the rest of
    the bus puts it." Body 0.8.22, brief 629: shifts every target on the
    channel and its rest by `d`, so the equilibrium moves by exactly `d`
    whatever the other pulls weigh -- a posture UNDER every other voice,
    where a pull would be averaged against the look and a gravity divided
    by however much stiffness happens to be pulling. Summed linearly.
"""

from __future__ import annotations


class ForceBus:
    """Per-tick contribution accumulator.

    All public methods are idempotent within a tick (adding zero is a
    no-op) and commutative across voices in the same pass — which is
    why the integrator can iterate voices in any order.
    """

    __slots__ = (
        "n",
        "target_sum", "weight_sum",
        "gravity_sum", "impulse_sum", "offset_sum",
        "mass_mul", "damping_mul", "stiffness_mul",
    )

    def __init__(self, n: int) -> None:
        self.n = n
        # Pull accumulators. After all contributions: weighted target is
        # target_sum / weight_sum; weight is weight_sum.
        self.target_sum: list[float] = [0.0] * n
        self.weight_sum: list[float] = [0.0] * n
        # Constant force biases. Summed linearly.
        self.gravity_sum: list[float] = [0.0] * n
        # Velocity-space kicks. Summed linearly; applied after the
        # acceleration integration step (so an impulse always has the
        # full effect it asked for, independent of dt).
        self.impulse_sum: list[float] = [0.0] * n
        # Equilibrium offsets (body 0.8.22, brief 629). Summed linearly.
        self.offset_sum: list[float] = [0.0] * n
        # Modulation multipliers. Default 1.0 = no change. Voices
        # contribute multiplicatively; the integrator clamps to a sane
        # range before using them.
        self.mass_mul: list[float] = [1.0] * n
        self.damping_mul: list[float] = [1.0] * n
        self.stiffness_mul: list[float] = [1.0] * n

    def reset(self) -> None:
        """Zero all accumulators and reset modulation multipliers to 1.0.

        Called by the integrator at the start of each tick so the
        manager can reuse a single bus across ticks — avoids allocating
        7 new length-n lists per tick (≈300 list slots/sec at 47 Hz),
        which is the biggest GC pressure source in the hot path.

        Local-variable caching of the seven list attributes is a
        deliberate micro-opt: avoids 7×n LOAD_ATTR bytecodes per call,
        bringing the reset cost down from ~50 µs to ~10 µs at n=9.
        """
        n = self.n
        target_sum = self.target_sum
        weight_sum = self.weight_sum
        gravity_sum = self.gravity_sum
        impulse_sum = self.impulse_sum
        offset_sum = self.offset_sum
        mass_mul = self.mass_mul
        damping_mul = self.damping_mul
        stiffness_mul = self.stiffness_mul
        for i in range(n):
            target_sum[i] = 0.0
            weight_sum[i] = 0.0
            gravity_sum[i] = 0.0
            impulse_sum[i] = 0.0
            offset_sum[i] = 0.0
            mass_mul[i] = 1.0
            damping_mul[i] = 1.0
            stiffness_mul[i] = 1.0

    # -- Voice-facing API -------------------------------------------------

    def pull(self, ch: int, target: float, weight: float) -> None:
        """Express 'I want channel `ch` at `target`' with relative strength `weight`.

        Weight 0 is a no-op. Multiple pulls accumulate as a weighted
        average of targets — see `weighted_target`.

        Negative weights are clamped to 0 (a pull that pushes away is
        not a thing; use `gravity` for that).
        """
        if weight <= 0.0:
            return
        self.target_sum[ch] += target * weight
        self.weight_sum[ch] += weight

    def impulse(self, ch: int, dv: float) -> None:
        """Kick `ch`'s velocity by `dv` (rad/s or m/s, matching the channel)."""
        self.impulse_sum[ch] += dv

    def gravity(self, ch: int, force: float) -> None:
        """Add a constant force bias to `ch`.

        Equivalent to a virtual gravitational pull. Combined with the
        channel's rest-pose spring, this shifts the equilibrium to
        `rest + force / (rest_weight * stiffness_eff)`. Use for emotion
        biases like "sad antennas droop" — see §4.2 of the design doc.
        """
        self.gravity_sum[ch] += force

    def offset(self, ch: int, d: float) -> None:
        """Hold `ch` `d` away from the equilibrium the rest of the bus sets
        (rad or m, matching the channel). See the module docstring."""
        self.offset_sum[ch] += d

    def modulate(
        self,
        ch: int,
        *,
        mass_mul: float = 1.0,
        damping_mul: float = 1.0,
        stiffness_mul: float = 1.0,
    ) -> None:
        """Multiplicatively scale `ch`'s physics for this tick.

        Multiple voices compound: two voices each contributing
        `mass_mul=2.0` produce a 4× mass for the tick. The integrator
        clamps the final multipliers to a sane range so a buggy voice
        can't lock the robot.
        """
        if mass_mul != 1.0:
            self.mass_mul[ch] *= mass_mul
        if damping_mul != 1.0:
            self.damping_mul[ch] *= damping_mul
        if stiffness_mul != 1.0:
            self.stiffness_mul[ch] *= stiffness_mul

    # -- Integrator-facing API --------------------------------------------

    def weighted_target(self, ch: int) -> tuple[float, float]:
        """Returns (average target, total weight) for channel `ch`.

        Total weight is what the integrator uses to scale the spring
        force; the rest pull adds on top of it. With weight=0 (no voice
        pulled on this channel), the returned target is undefined but
        the integrator treats it as a no-op.
        """
        w = self.weight_sum[ch]
        if w <= 0.0:
            return 0.0, 0.0
        return self.target_sum[ch] / w, w

    def clamp_weights(self, max_weight: float = 10.0) -> None:
        """Defensive cap on the per-channel total pull weight.

        Prevents a runaway voice from dominating to the point where the
        adaptive damping calculation blows up. The scaling preserves the
        weighted target (since both target_sum and weight_sum scale
        together).
        """
        for i in range(self.n):
            if self.weight_sum[i] > max_weight:
                scale = max_weight / self.weight_sum[i]
                self.target_sum[i] *= scale
                self.weight_sum[i] = max_weight

    def clamp_modulation(
        self, min_factor: float = 0.1, max_factor: float = 5.0,
    ) -> None:
        """Defensive cap on modulation multipliers.

        Same idea as `clamp_weights`. A buggy voice contributing
        `mass_mul=0` would otherwise cause a divide-by-zero or insane
        accelerations.
        """
        for i in range(self.n):
            self.mass_mul[i] = _clamp(self.mass_mul[i], min_factor, max_factor)
            self.damping_mul[i] = _clamp(self.damping_mul[i], min_factor, max_factor)
            self.stiffness_mul[i] = _clamp(self.stiffness_mul[i], min_factor, max_factor)


def _clamp(x: float, lo: float, hi: float) -> float:
    if x < lo:
        return lo
    if x > hi:
        return hi
    return x
