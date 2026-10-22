# 246: the receipt checks its shared infrastructure against origin

Box: **gx10-2** (`tools/four_gates.sh`, `tools/window_receipt.sh`, `tools/receipt_mode.py`). Author: the planning session, 2026-10-22 10:08Z, on gx10-1's gates241 pre-flight finding (gx10-2 found the scope). **Serves: none** (an operational tool); section 14's rule read. Third person. Order on gx10-2: after 245.

## The fault, measured (gx10-1, 2026-10-22 10:1xZ)

`tools/receipt_mode.py:81-87` enumerates `SHARED_INFRA` (`tests/conftest.py`, `tools/pytest_clock_shift`, `pyproject.toml`, `Makefile`, `tools/four_gates.sh`) as the paths a change to which forces FULL because it reaches tests the span does not name. Three of the five were STALE in gx10-1's live tree at 10:04Z (`pyproject.toml`, `Makefile`, `four_gates.sh`; the live `four_gates.sh` 79 lines behind origin and missing 234's `OUTAGE_SEEN` refusal), because the pull-is-the-publish rule holds that checkout at its last receipted commit: the box more careful about the robot's code is the one whose gate configuration goes stale, and the staleness measures the time since it last published. A stale copy reaches tests the receipt does not name, the same set as the FULL rule's, the other direction in time. gx10-1 launched gates241 from its worktree's `tools/` for that reason, by hand. (gx10-1 first also reported a `-qq` doubling from the two trees and withdrew it: `addopts` from one tree and the Makefile from the other is a combination that exists in neither; the count is one per tree.)

## Steps

(Amended 2026-10-22 10:50Z with gx10-2's three sibling findings, same files, one landing.)

0. **Re-read the premises** (`SHARED_INFRA` as imported; which tree each receipt entry point resolves its tools from on each box; what the wrapper already asserts about its own path). Record what does not reproduce.

1. **A pre-flight check**: the receipt reads the sha256 of each `SHARED_INFRA` path in the tree it is about to certify against `origin/main` after a fetch, prints each pair, and REFUSES (its own exit code, named) when any differs, naming the path; the one override is explicit and logged, as `--cross-hold` is. The check runs in the receipt's own entry points on both boxes (the wrapper and the script), by a named line, with a test asserting the call (the `box_census.sh` no-caller shape).

2. **Tests**: a planted stale `Makefile` refuses by name; all five equal proceeds; the override logs its reason.

## Acceptance

Results 246; receipt FULL by the classifier (a change to `four_gates.sh`), announced to gx10-1.

3. **The receipt names its own tree**: beside HEAD and TREE the receipt prints `REPO <path> (derived from BASH_SOURCE)`, so a reader can tell a worktree's tools from the live tree's.

4. **The census evidence row prints the MATCHED TOKEN and its index**, never a wider slice of argv: the `MIDGATE-OWN` row today prints `argv[0..2]`, so a process the `-m` scan matched on a later token is printed without the token that matched it; the repair is the token and its index beside the three, not a wider window, because whole command lines in a receipt are what the truncation exists to prevent.

5. **gx10-2's nightly timer and a receipt do not collide**: the box's own `hexapod-nightly-receipt.timer` fires 09:30Z daily and the grid enumerates only the brain's cron, so a receipt overlapping that hour is voided by the census (gates242c, exit 97 at 4 min 48 s, the census right); the nightly refuses while a `gates*` unit is active and logs the skip (box-local: gx10-1 has no such timer). Tests for each.

6. **The test gate names what it proved** (added 2026-10-22 16:38Z from gates251): `pytest -q` prints no test names, so a FULL receipt proves the engine-down case at SUITE granularity only and cannot answer a per-file question it was taken for (gates251 could not give `tests/test_four_gates.py`'s own figure); the test gate runs with `-rs` and prints a per-file passed/failed line for each test file in the span, kept in the receipt.

7. **The watcher's DONE line carries the receipt's verdict** (added 2026-10-22 19:12Z from gates253's void): `arm_watcher.sh` TERMs `make` cleanly at the ceiling and exits 0, so after a timeout the unit reads `Result=success`, `ExecMainStatus=0`, byte-identical to a finished receipt, and only the `LOST MEASUREMENT` log line tells them apart; the cheaper check (`systemctl --user show -p Result`) reads green for a receipt that never reached its verdict. The DONE line carries the verdict (or LOST) and the watcher's exit follows it, so no path exists where the unit says success and the log says lost. The grid's `verdict CLEAR (declared outage: none; nothing to verify)` is the worked example of step 6's shape, the denominator INSIDE the verdict; the nvrm rows (`nvrm=0` beside `kernel-lines=4`) are the counterexample one screen below.

8. **The FULL ceiling is 7200 s** (measured: gates253's gates ran 4,300 s against a 3,600 s ceiling and were killed inside test-clock's +400 offset with every finished gate green; test-orders alone 1,738 s, test-clock three suites at about 1,870 s each; the suite grew into the ceiling and the next FULL receipt on either box would have hit it). The ceiling is derived from the last three FULL receipts' durations plus a margin, printed at arming, never a round number.
