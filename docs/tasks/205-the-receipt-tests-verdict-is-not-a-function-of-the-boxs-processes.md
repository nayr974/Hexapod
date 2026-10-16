# Task 205: the receipt tests' verdict is not a function of the box's processes (gx10-2, before 199 and 204)

Box: gx10-2 (`tests/test_four_gates.py`, `tools/four_gates.sh`, a stub census
under `tests/`). Results:
`docs/results/205-the-receipt-tests-verdict-is-not-a-function-of-the-boxs-processes.md`.
Author: the planning session, 2026-10-16. **Serves: none** (receipt tooling; no
behaviour of the robot).

## Why (gx10-2's finding at 202's close; both nightlies of 2026-10-16 RED)

`tests/test_four_gates.py` stubs `make` and then drives the REAL
`tools/box_census.sh`, which is deliberately unforgeable (absolute path, no env
override: the hole its own tests left open for ten days, 161). So 18 of its arms
VOID whenever any other pytest runs on the box, and the nightly on gx10-2 reds
against its own session's test runs; both of today's nightlies came back RED
(results `nightly-receipts.md`, 8c6a3b02), and a reader who did not dig would
attribute them to the tree. The glob-parametrize fault in a gate's clothing: there
coverage was a function of disk state, here the verdict is a function of process
state. A gate that fails on the clock trains the push past it, and a nightly that
reds on the box's own activity trains the morning reader to ignore red.

## Steps

1. The arms that drive the real `four_gates.sh` drive a COPY of the script in a
   tmpfs tree beside a STUB census on the copy's path, so the census the arms
   see is the stub's output and the tracked `box_census.sh` stays unforgeable for
   every real receipt. The stub prints the real census's output shape (read from
   `tools/box_census.sh`, asserted against one real invocation's format) and is
   driven once to a VOID verdict and once to a clean one.
2. One arm proves the property the brief is named for: with a second pytest
   running on the box (a subprocess the test itself starts and stops by its
   PID), every arm still passes; before the fix the same arm goes red.
3. The two failures NOT explained by the census (last night's nightly:
   `test_arm_watcher.py` 1, `test_reconcile_collection.py` 4) are read by their
   anchored FAILED lines and either fixed here, each with its cause, or named
   open in the results with the line that fails.
4. `nightly-receipts.md` gets a dated note on today's two reds naming the census
   cause and gx10-2's own crossing (its pytest and `make test` inside the
   nightly's gates), so the table's reds are attributed.

## Acceptance

Results 205 with the arms' output, step 2's before/after, step 3's disposition,
and the first green nightly after the landing cited by date. Receipt in the
classifier's mode. Report once at done.
