# tests/sim

Sim. `REWRITE-PLAN.md` section 8: "MuJoCo and Isaac Lab for the base, per
`DESIGN-SUMMARY.md` 8.1." The assets under test are in `base/sim/` -- the
MuJoCo model, the Isaac Lab environment, and the actuator identification
scripts -- and the controller under test is `base/`'s side of the base
protocol (`docs/contracts/base-protocol-v1.md`).

This is the one test directory whose subject is not the brain: it is where a
base behaviour can be exercised without the hexapod on the floor, and where an
actuator identification result is checked against the model it was fitted to.
Simulator-pinned and slower than the rest of the tree; expect it to be
selected explicitly rather than run on every change.
