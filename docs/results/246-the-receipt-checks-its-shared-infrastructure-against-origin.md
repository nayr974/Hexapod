# 246: the receipt checks its shared infrastructure against origin

Box: gx10-2. Step 0 only, 2026-10-25 18:4xZ. **The build waits on gx10-1's
confirmation that a2676a8d's perception code is live on its box** (planning
holds 246 and 247 for that step line); this file records the premise reads the
brief asks for first, so the build is not written against a tree that has
moved. Every path is spelled from the repo root and every citation into
`four_gates.sh` and `window_receipt.sh` is by SYMBOL or by a quoted line,
because both files are under concurrent edit on the other box.

## 0. The premises, re-read against origin

Two of the brief's premises do not reproduce, and one of those two changes what
step 1 must be built out of.

**`SHARED_INFRA` is SIX paths, not five.** The brief's prose enumerates
`tests/conftest.py`, `tools/pytest_clock_shift`, `pyproject.toml`, `Makefile`
and `tools/four_gates.sh`. The tuple in `tools/receipt_mode.py` carries a sixth,
`tools/window_receipt.sh`, added by 274 step 6 with its own comment ("AND THE
WRAPPER, ON THE SAME GROUND AS THE GATES"). So **step 1's check iterates the
imported tuple and never re-spells it** -- a hand-typed list of five would have
shipped a pre-flight that silently skipped the wrapper, which is the same
defect class 248 was written to end, committed by the step that exists to catch
staleness.

**Step 9 is already landed, and its fault survives one level down.** The brief
says the wrapper takes the Tier A outage while `four_gates.sh`'s `$OUTAGES`
stays empty unless the operator also typed `--engine-outage`. In the current
`window_receipt.sh` the FULL branch appends `--engine-outage tier-a` to the
grid arguments itself and logs that THIS SCRIPT performs the outage, so the
grid can no longer print `declared outage: none` during an outage the wrapper
is performing. The `expect 000` half is landed too, as a three-way branch: NO
DOCKER ON THIS BOX, NO SUCH CONTAINER, or the real status, each naming
`docker stop` and `docker inspect` exit codes, with the denominator inside the
verdict line rather than beside it.

What did NOT land with it: `tools/four_gates.sh` still prints the conflated
`UNREADABLE (no docker, or no such container: <name>)` over the two opposite
events, and `window_receipt.sh`'s own comment names that line while declining
to inherit it. **So step 9's residue is a `four_gates.sh` change, not a
`window_receipt.sh` one**, and this file records it there so the build does not
re-do work 251 already did.

The rest reproduce, and are real work:

| step | premise | state at origin |
|---|---|---|
| 1 | no sha-vs-origin pre-flight exists in either entry point | confirmed absent |
| 3 | the receipt does not name its own tree | the VERDICT block prints `HEAD` and `TREE` and no `REPO`; the wrapper separately prints `this script's tree $SELF_REPO`, so the new line matches that spelling rather than inventing one |
| 4 | the census evidence row prints a wider slice than the match | confirmed: the `MIDGATE-OWN` row prints `argv[0..2]=` and never the matched token or its index |
| 5 | the nightly does not refuse while a `gates*` unit is active | confirmed: `tools/nightly_receipt.sh` has no such check; its verdicts are `NIGHTLY GREEN`/`NIGHTLY RED` only. Box-local -- the timer is `deploy/gx10-2/hexapod-nightly-receipt.timer` |
| 6 | the test gate names nothing per file | confirmed absent. The `-rs` half is 280's, on gx10-1; this step adds only the per-file passed/failed line |
| 8 | the ceiling is not derived | `--ceiling` is required and validated once (a non-numeric value refuses before anything arms), but no derivation and no print of how it was chosen; the header's worked example still says 5100 |

**A note on step 8's own evidence.** The brief derives 7200 s from gates253 and
names test-orders at about 1,738 s and test-clock at three suites of about
1,870 s. Those are gx10-1 figures for a FULL receipt. This box's last three
FULL receipts are the derivation that belongs in the printed line here, and the
step says the ceiling is "derived from the last three FULL receipts' durations
plus a margin, printed at arming, never a round number" -- so the number is
this box's, and 7200 is the brief's example rather than a constant to copy.

## 1. The architecture of record

**No row in `docs/architecture/personality.md` changes, and the reason is the
brief's own header line: "Serves: none (an operational tool)".** 246 changes
the receipt chain -- `tools/four_gates.sh`, `tools/window_receipt.sh`,
`tools/receipt_mode.py`, `tools/nightly_receipt.sh` -- and touches no faculty
of the mind, the social layer, perception's outputs, the body's expression or
the console. Section 14's audit is about what the robot DOES; a gate that
certifies the tree the robot runs is not a behaviour it has. Section 14 was
read before this was written, and no row names the receipt chain.

## 2. Build

Pending gx10-1's step line. Receipt will be FULL by the classifier, since the
span changes `tools/four_gates.sh`.
