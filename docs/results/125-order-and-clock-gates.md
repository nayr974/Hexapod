# Task 125: the order and clock gates, run from the cloud

Ryan, 2026-09-30, in the cloud session ("all, in order"), item 5: run
`make test-orders` and `make test-clock` here, and fix or record anything they
find.

- **Who and where:** a cloud Claude Code session, directly on `main` from
  `da7e2bb`.
- **The container:** 4 cores, no GPU, no cv2 (so the numpy crop path), and
  Python 3.12. None of this is either GX10.

## 1. `make test-orders` (3 orders)

**The first attempt is void.** It started at 04:43:25Z on `390cfd3`, and task
124's edits to `brain/console` and the tests landed while its orders 2 and 3
ran. So it is not a receipt of any tree (CLAUDE.md), and it was not read as
one. Its order 1 ran before those edits and failed only the mint-crop timing
test (section 3.2), with two read-only review agents loading the CPU beside
it.

**The second run** was on the committed tree `da7e2bb`, with nothing else
running and nothing written:

| order | seed | exit | result |
|---|---|---|---|
| 1 | 824541435 | 0 | 6,903 passed, 30 skipped, 1 xfailed |
| 2 | 1601842858 | 1 | 2 failed: the two tests of section 3 |
| 3 | 1269197729 | 0 | green |

The gate exits 2 on order 2.

## 2. `make test-clock` (+30, +180, +400 days)

Run on the tree carrying this task's test fix, 2026-09-30 05:46:02Z to
06:10:00Z, with nothing else running. The per-offset failure sets are from
`/tmp/test-clock.<d>.log`, by anchored `FAILED path::` lines:

| offset | failed | gate's verdict |
|---|---|---|
| +30 | the 5 known artefacts, exactly | OK |
| +180 | the 5 known artefacts, exactly | OK |
| +400 | the 5 artefacts **and** `test_perception_mint_crops.py::test_the_crop_costs_the_tick_less_than_a_millisecond` | "1 CALENDAR FINDING", exit 2 |

**The +400 finding is not a calendar finding.** CLAUDE.md warns that this
gate's label is not its cause: it compares the failure set with the artefact
list and calls anything extra "a literal the clock has walked past". Checked
against the unshifted run, the extra test is the one section 3.2 measures red
about 17 % of the time with NO shift (7 of 40, twice), and it holds no
calendar literal. So nothing in `tests/` is inside a window the clock is
walking towards out to 400 days. The artefact list is not stale: all five still
fail at every offset.

## 3. The two failures, each measured to its cause

### 3.1 `test_the_stream_delivers_a_run_state_within_100ms_of_the_engine_emitting_one`: a race in the test, fixed

**It was not a timing failure.** The assertion that failed was
`assert 'heartbeat' == 'run_state'`:
- the fixture's heartbeat period is 0.2 s (`heartbeat_s=0.2`);
- the test read "the next event" after `hello`;
- when more than 0.2 s passed between the two, a heartbeat came first.

**Measured before it was touched:**
- 0 of 40 solo runs failed quiet;
- 0 of 40 failed with two CPU-burning processes on the 4 cores;
- 0 of 10 replays of order 2's seed on its file failed.

It fails only inside a whole-tree run, where the gap after `hello` can exceed
0.2 s.

**Reproduced deterministically:** a 0.25 s pause injected after `hello` failed
it 3 of 3, with the same assertion. The probe was removed afterwards (no
`PROBE` line remains).

**Fixed in the test, by the contract's own rule:** a client skips heartbeats.
A `_next_frame` helper reads past them; the run-state test and the two replay
tests use it. The heartbeat test still reads raw. With the fix, the same 0.25 s
probe passes. The 100 ms budget is untouched: it is measured from the
broadcast to the frame's arrival, and a heartbeat before it does not delay it.

### 3.2 `test_the_crop_costs_the_tick_less_than_a_millisecond`: this container is slower than the box the ceiling protects

**Measured:**
- 7 of 40 solo runs failed quiet, and 7 of 40 with two CPU burners, so CPU
  contention does not move it.
- The failure's own record reads **p50 1.937 ms, p95 2.161 ms** on the numpy
  path against a 2.0 ms ceiling, at 1.798 ms user time per capture, with a
  quiet box (pressure 0, load 0.4).

**What that means.** The cost of the work itself is ~90 % of the ceiling here.
The test's docstring records the ceiling as measured on gx10-1 (numpy path p95
1.963 ms, "98 percent of the ceiling"), and it says in capitals that the
ceiling IS NOT A TOLERANCE.

**Not changed.** A slower CPU than the robot's box fails a budget written for
the robot's box. That is the guard working, not a defect. Results 114 section
8.6 recorded 2 of 10 on this container earlier. The honest statement is: **on
a cloud container this test fails at about 17 %, and a red receipt here that
names only this test is this container's, not the code's.**

## 4. Gates

- **`make lint`:** ruff clean, and shadow-lint clean on 492 files.
- **`make test`** on the final tree, 2026-09-30 06:10:26Z to 06:18:31Z:
  - **6,903 passed, 30 skipped, 1 xfailed, exit 0**, with zero test-verdict
    lines;
  - no file was written during the run; the mint-crop test passed on this run.
- **This task's own two gates are sections 1 and 2.** The order gate's
  receipt is on `da7e2bb`; the clock gate's is on this task's tree.
