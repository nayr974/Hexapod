# 244: the console's knobs table tells Ryan the wrong gate modes

Box: **gx10-2** (the console; `brain/console/knobs.py`, `console/api.py`, `console/events.py`); **gx10-1** publishes. Author: the planning session, 2026-10-22 08:45Z, on gx10-1's census for 228 (results 228's census part, cf31e52a). Serves **`docs/architecture/personality.md` section 11** (the console shows the mind as it is) and section 14's rule. Third person. Order on gx10-2: after 228.

## The fault, measured (gx10-1, 2026-10-22; results 228 carries the queries)

The `knobs` table reads `gate.rest|shadow`, `gate.presence|shadow`, `gate.floor|shadow` and `gate.floor_theta0|0.5`. The live robot runs `BRAIN_GATE_REST=enforce` (three surfaces agree: `brain.env:147`, the brain child's environ read for that one name, and the `modes` object on 507 of 507 gate rows in the week to 2026-10-22, `{presence: shadow, rest: enforce, floor: shadow}`), and the code's `FLOOR_THETA0` is 0.35 with no env override. `GateConfig.from_env` reads the ENVIRONMENT (built at `app.py:1481`) and never `knobs`; `knobs`' only readers are the three console modules. Nothing in the turn path misbehaves; Ryan's console misreports his robot's gate modes and its floor bar, and a sizing read off `knobs` would have the rest gate's five refusals invisible. The authority for a mode is the `modes` object on the gate's own row or the running child's environ.

## Steps

0. **Re-read the premises** (every writer of `knobs`, by call graph and by the table's `writer` column, not by a grep of one file; what `console/knobs.py` renders and whether it labels its source; whether any knob in the table has a live reader outside the console). Record what does not reproduce.

1. **The console reads the live value, not a mirror.** For the gate modes and the floor bar the console's source becomes the running configuration (the brain publishes `GateConfig`'s modes and theta on `/health` under a declared block, or the newest gate row's `modes`; the worker chooses and says why), and the `knobs` rows for them are either written FROM that source at boot or removed, never left as a second speller. Every remaining `knobs` row is classified: live-read by the brain, a console-only mirror, or dead, with the census in the results.

2. **Tests**: a fixture that sets a mode in the env and asserts the console's rendered value follows it with `knobs` saying otherwise (the discriminating row, where the mirror and the truth disagree); the `/health` block declared in `row_keys` if that route is taken.

3. **The publish read** (gx10-1): the console's gate panel against the child's environ after the restart, agreeing on all three modes and theta.

## Acceptance

Results 244; receipt by `tools/receipt_mode.py` (brain and console: LIGHT), announced to gx10-1. The 11 row annotated.

DONE 2026-10-22 17:20Z (gx10-2; on origin 9a119fab, tree 7a6f334f, 17:14:06Z; gates244 LIGHT green, 9,857 plus 14; the 11 audit row moves to live with the landing; the console reads the gate modes and the floor bar from the live configuration, not the `knobs` mirror; publish gx10-1's).
