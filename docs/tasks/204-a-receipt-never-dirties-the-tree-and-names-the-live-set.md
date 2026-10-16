# Task 204: a receipt never dirties the tree it certifies, and the live set is deselected by name (gx10-2, small; after 202 and 199)

Box: gx10-2 (`tests/conftest.py`, `tools/four_gates.sh`, `tests/test_four_gates.py`).
Results: `docs/results/204-a-receipt-never-dirties-the-tree-and-names-the-live-set.md`.
Author: the planning session, 2026-10-16. **Serves: none** (receipt tooling; no
behaviour of the robot).

## Why (gx10-1's gates191d, 2026-10-16 09:4xZ)

Two things LIGHT (193) made visible. First, the receipt's own `make test` left
the tree dirty: `tests/conftest.py:112`'s `live_out_dir` fixture writes
`bench/08/live/<stamp>/` into the tracked tree when a `live` test runs, so the
push gate refused the byte-identical receipted tree (`TREE DIRTY (1 lines)`),
gx10-1 moved the artefact aside by hand, and no two receipts can run
back-to-back without committing it, because `receipt_mode.py` refuses a dirty
tree (rc 2). Second, the reason the directory existed at all: under LIGHT the
engine is not stopped, so the `live` tests, which skipped inside every FULL
receipt (162), now RUN inside the receipt against the robot's serving engine
and write their output into the tree. A receipt that changes what it certifies
by the mode it happens to run in, and that sends requests to the live engine
as a side effect of certifying a tree, is two defects in one fixture.

## Steps

1. `tools/four_gates.sh`'s test gate deselects the live set by name in BOTH
   modes (`-m "not live"` alongside the existing marker handling), prints the
   deselected count, and the verdict line names the live set OUT OF SCOPE by
   count, as 162 ruled; LIGHT and FULL then certify the same set. A test arm
   asserts the stubbed `make` saw the selector in each mode.
2. The `live` tests' output leaves the tree: `live_out_dir` defaults to
   `~/bench-archive/08-live/<stamp>/` (the long-running-writer rule: `bench/NN/`
   receives one deliberate copy when a record is wanted), `HEXAPOD_LIVE_OUT_DIR`
   still overrides; the docstring and the three users
   (`test_model_gateway.py`, `test_context.py`, `test_enrolment_wake_replay.py`)
   are read for any assertion on the old path. The historical
   `bench/08/gateway-live.txt` and `context-align.txt` are untouched.
3. An arm runs the real receipt script against a stub tree with `make` stubbed
   and asserts `git status --porcelain` is empty after it; a second arm plants
   a file under `bench/08/live/` and asserts the receipt names the dirty path
   before refusing.

## Acceptance

Results 204 with the arms' output, the deselected count from one real LIGHT
receipt on gx10-2, and the receipt mode (LIGHT expected: tools/ and tests/
infrastructure; the classifier decides). Report once at done.
