# 246: the receipt checks its shared infrastructure against origin

Box: **gx10-2** (`tools/four_gates.sh`, `tools/window_receipt.sh`, `tools/receipt_mode.py`). Author: the planning session, 2026-10-22 10:08Z, on gx10-1's gates241 pre-flight finding (gx10-2 found the scope). **Serves: none** (an operational tool); section 14's rule read. Third person. Order on gx10-2: after 245.

## The fault, measured (gx10-1, 2026-10-22 10:1xZ)

`tools/receipt_mode.py:81-87` enumerates `SHARED_INFRA` (`tests/conftest.py`, `tools/pytest_clock_shift`, `pyproject.toml`, `Makefile`, `tools/four_gates.sh`) as the paths a change to which forces FULL because it reaches tests the span does not name. Three of the five were STALE in gx10-1's live tree at 10:04Z (`pyproject.toml`, `Makefile`, `four_gates.sh`; the live `four_gates.sh` 79 lines behind origin and missing 234's `OUTAGE_SEEN` refusal), because the pull-is-the-publish rule holds that checkout at its last receipted commit: the box more careful about the robot's code is the one whose gate configuration goes stale, and the staleness measures the time since it last published. A stale copy reaches tests the receipt does not name, the same set as the FULL rule's, the other direction in time. gx10-1 launched gates241 from its worktree's `tools/` for that reason, by hand. (gx10-1 first also reported a `-qq` doubling from the two trees and withdrew it: `addopts` from one tree and the Makefile from the other is a combination that exists in neither; the count is one per tree.)

## Steps

0. **Re-read the premises** (`SHARED_INFRA` as imported; which tree each receipt entry point resolves its tools from on each box; what the wrapper already asserts about its own path). Record what does not reproduce.

1. **A pre-flight check**: the receipt reads the sha256 of each `SHARED_INFRA` path in the tree it is about to certify against `origin/main` after a fetch, prints each pair, and REFUSES (its own exit code, named) when any differs, naming the path; the one override is explicit and logged, as `--cross-hold` is. The check runs in the receipt's own entry points on both boxes (the wrapper and the script), by a named line, with a test asserting the call (the `box_census.sh` no-caller shape).

2. **Tests**: a planted stale `Makefile` refuses by name; all five equal proceeds; the override logs its reason.

## Acceptance

Results 246; receipt FULL by the classifier (a change to `four_gates.sh`), announced to gx10-1.
