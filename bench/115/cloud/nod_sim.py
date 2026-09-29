"""Task 115: drive the REAL MovementManager through a doze and read what the
touch gate would see during RestingVoice's nod-off cycle.

    uv run --no-sync python bench/115/cloud/nod_sim.py [depth]

No robot, no servo model: this reads the COMMANDED side only -- the catch
times, the max channel speed the touch gate compares with MAX_CMD_SPEED, and
the commanded head pitch -- which is everything `TouchReporter` is given
about the robot's own motion.
"""
from __future__ import annotations

import sys

from body.motion.channels import CH_HEAD_PITCH
from body.motion.manager import MovementManager
from body.motion.touch import MAX_CMD_SPEED, SETTLE_S


class Sink:
    def set_target(self, head=None, antennas=None, body_yaw=None) -> None:
        pass


def main() -> None:
    depth = float(sys.argv[1]) if len(sys.argv) > 1 else 0.934
    hz = 47.0
    dt = 1.0 / hz
    mgr = MovementManager(current_robot=Sink())
    rv = mgr._resting_voice
    t = 1000.0
    mgr.set_resting(depth, False, None, "test")
    catches, over_gate = [], []
    peak = []
    for i in range(int(240 * hz)):
        t += dt
        if i % int(60 * hz) == 0:                 # the brain's keepalive
            mgr.set_resting(depth, False, None, "test")
        was = rv._nod_at
        mgr._tick(t, dt)
        if was is not None and rv._nod_at is None and t >= was:
            catches.append(round(t, 2))
        speed = max(abs(ch.v) for ch in mgr.channels)
        pitch_v = abs(mgr.channels[CH_HEAD_PITCH].v)
        if catches and t - catches[-1] < 1.5:
            peak.append((round(t - catches[-1], 3), round(speed, 3), round(pitch_v, 3)))
        if speed > MAX_CMD_SPEED:
            over_gate.append(round(t, 2))
    gaps = [round(b - a, 2) for a, b in zip(catches, catches[1:], strict=False)]
    print(f"depth {depth} (eased {rv._depth:.3f}); catches {len(catches)}; gaps {gaps}")
    print(f"ticks over the gate's {MAX_CMD_SPEED} rad/s: {len(over_gate)}")
    first = catches[1] if len(catches) > 1 else None
    if first:
        rows = [p for p in peak if 0 <= p[0] < 1.5]
        mx = max(rows, key=lambda r: r[1]) if rows else None
        print(f"max channel speed within 1.5 s of a catch: {mx} "
              f"(s after catch, max |v| rad/s, |pitch v|); settle_s {SETTLE_S}")
        # When does the gate close and reopen around one catch, and how fast
        # is the commanded head still moving once it has reopened?
        one = [r for r in peak if r[0] < 1.5][: int(1.5 * hz)]
        closed = [r[0] for r in one if r[1] > MAX_CMD_SPEED]
        if closed:
            reopen = closed[-1] + SETTLE_S
            after = [r for r in one if r[0] >= reopen]
            print(f"gate closed {closed[0]:.3f}..{closed[-1]:.3f} s after the catch, "
                  f"reopens at {reopen:.3f} s")
            for want in (0.0, 0.1, 0.25, 0.5, 1.0):
                row = next((r for r in after if r[0] >= reopen + want), None)
                if row:
                    print(f"  reopen+{want:.2f} s: commanded |pitch v| {row[2]} rad/s")


if __name__ == "__main__":
    main()
