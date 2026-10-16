# Task 193: the light receipt, the nightly full run, and the engine stop only for perception (gx10-2, after 192)

Box: gx10-2 builds (`tools/four_gates.sh`, `tools/push_gate.sh`, a nightly
timer unit under `deploy/gx10-2/`, tests); gx10-1 adopts the light mode in
its wrapper and asserts the wiring on its box. Results:
`docs/results/193-the-light-receipt-and-the-nightly-full-run.md`. Author: the
planning session, 2026-10-15. **Serves: none** (the landing procedure, not the
robot's behaviour). Ruled by Ryan, RYAN-DECISIONS 76, verbatim: "sure let's
adopt 76".

## Step 0 (small, first): the tokenizer declaration

`nvidia/Qwen3.8-Flash-Next-FP4-Local` (revision b9ce18a6) joins
`tests/rules/test_align_head_candidate.py`'s `DECLARED` with its reason (the
next Tier A engine, downloaded 2026-10-15 by 194 stage 1), and the docstring
of `test_AN_UNDECLARED_REPO_ON_A_TMP_HUB_IS_FOUND_AND_NAMED` gets a dated
correction: something undeclared WAS present on gx10-1 from 22:52Z that day
and the `if extra:` branch executed in production for the first time. The
tokenizer is byte-identical to the live checkpoint's, so the parametrised
case adds no new assertion, only its name.

## What changes

Today every landing runs five gates (lint, test, test-overlay, test-orders,
test-clock), about 58 minutes at 8,803 tests, and a receipt on gx10-1 stops
Tier A for the replay arm. From this brief:

1. **Two receipt modes, chosen by the diff, never by hand.** The receipt
   computes the code paths of the span it certifies (the receipted tree against
   `merge-base` with origin/main, as the push gate does) and classifies:
   FULL when any path is under `perception/`, is a replay test (`-m replay`
   marked, found by collection, not by filename), or is shared test
   infrastructure (`tests/conftest.py`, `tools/pytest_clock_shift*`,
   `pyproject.toml`'s pytest section, the Makefile's test targets,
   `four_gates.sh` itself); LIGHT otherwise. LIGHT runs `make lint` and one
   `make test`, no engine stop, no grid read needed; FULL runs the five gates
   as today with the engine stop. The mode and the classifier's reasons are
   the receipt header's first lines, and a landing names its mode in the
   step line.
2. **The engine stops only in FULL mode.** The stop exists for the replay
   arm's GPU collision with the engine (the SIGSEGV family); a LIGHT receipt
   declares no outage and never arms the restart timer. The classifier is
   driven against a planted `perception/` path (FULL), a planted
   `tests/rules/` replay test (FULL), a `brain/` change (LIGHT) and a
   `docs/` change (the docs-only route, unchanged).
3. **The nightly full run.** A `systemd --user` timer on gx10-2 (its own
   cgroup, absolute paths, `WorkingDirectory=`, a ceiling) checks out
   origin/main into a tmpfs worktree at 09:30Z (after the robot's nightly
   window and the box's quiet), runs the five gates with no engine (gx10-2
   has none), writes the verdict to `~/bench-archive/nightly/<date>/` with the
   tree hash, the per-gate exits and the anchored FAILED lines, and appends
   one line to a tracked `docs/results/nightly-receipts.md` at the box's next
   push (date, tree, verdict, the failing tests' names). A RED nightly is a
   message from gx10-2's session to the planning session that morning with
   the failing names; GREEN is recorded and not announced. The timer is driven
   once by hand before it is trusted, its first log line read, and
   `ExecMainStartTimestamp`'s emptiness on a transient unit remembered (153 A).
   The nightly's worktree is asserted to hold NO `.venv` before the gates run,
   and no test fixture may build from `$REPO/.venv`: gates190b went red on ten
   failures in 192's two new test files because both built their fixture from
   that path, which exists in a main checkout and never in a worktree (gx10-1,
   2026-10-16 00:30Z; fixed by borrowing the running venv through `sys.prefix`,
   not `Path(sys.executable).resolve()`, which follows uv's symlink out of the
   venv to the base interpreter).
4. **The push gate's union requirement follows the mode**: a code push whose
   span classifies LIGHT needs `make lint` and `make test` on the union; FULL
   as today. `union_check.py` is unchanged.
5. **Tests**: the classifier's four arms above; the mode line present in the
   header; a LIGHT receipt that arms no restart timer and declares no outage;
   the nightly's verdict file shape with a planted red; `tests/test_four_gates.py`
   updated for the two modes with a stubbed `make`.
6. **gx10-1's half**: `window_receipt.sh` passes the mode through (or lets the
   receipt choose it), asserted on gx10-1 by a dry run that prints the mode
   for a known LIGHT span and a known FULL span, named in its next publish's
   step line.

7. **The window's cost line names the faculty passes it eats** (ruled 2026-10-16
   from 198: all 24 of the inner life's ERROR passes sat inside four receipt
   windows, six per window, the whole hourly budget, while the cost line read
   '0 of his turns'). Beside his turns and the ERROR runs split by the paired
   turn's source, the line counts ERROR runs with `runs.gate = 'gates:not-voice'`
   inside [stop, serve line] by `session_id` (the inner life's `reachy-iv` named),
   with the query and a non-zero control. `runs.writer` is `brain.turn` on 14,025
   of 14,037 rows and does not identify the caller; `gate` does.
   SPLIT (ruled 2026-10-16 04:5xZ on gx10-2's read: the cost line is not in
   `four_gates.sh`, it lives in gx10-1's `window_receipt.sh`, because
   [stop, serve line] is a window only the engine's box has and the query needs
   `hexapod.db`, which gx10-2 must never have): gx10-2 builds the QUERY as a
   tracked tool under `tools/` with a `--self-test` against a seeded fixture
   (LIGHT; rides with 195, not gates193b's tree); gx10-1 wires it into
   `window_receipt.sh`'s cost line and runs it on its next window.
   ADDED 2026-10-16 12:18Z (gx10-1's 194c window, 10:40:07.842Z to 11:00:31.036Z): a
   consumer's OWN ledger rows are not its cost. The window held 20 `mind.inner_life`
   rows and so did the 20.4 minutes before it, every one `blocked='resting'` with
   no `run_id`; a row without a `run_id` never reached the engine, so the outage
   cost 0 passes where a row count would have said 20. The cost line counts rows
   that carry a `run_id` (the `runs` table, by gate and session, as above), never
   the faculty's bookkeeping rows, and prints the same count over the equal-length
   interval before the stop as its control.
   ADDED AGAIN 2026-10-16 12:41Z (gx10-1's own correction, results 194 stage 3): the same
   window cost 11 `model_gateway` rows with a non-null error (all `TierUnavailable`,
   `tier='a'`) against 0 in three adjacent control windows, and `runs` had written
   nothing since 07:39:07.707Z, so a `runs`-only line reads it clean. The cost line
   counts BOTH tables (`runs` by gate and session; `model_gateway` errors by tier),
   each beside adjacent controls, and names a zero as exposure when its consumer
   has been silent for hours.
   RETRACTED 2026-10-16 18:07Z (gx10-1's second census of the same window): the 11 were NOT
   in the window. By hour, tier-a `TierUnavailable` on 2026-10-16 is 00Z 9, 01Z 7,
   02Z 1, 05Z 2 (the failed stage-3 attempts) and 0 inside 10:40:09 to 11:00:31Z,
   where `runs` also held 0 rows of any kind; hours 08Z to 14Z carry zero runs on
   each of 10-14, 10-15 and 10-16. The original zero stood, for a reason neither
   reading gave: an empty house. The RULE stands (both tables, adjacent controls,
   a silent consumer's zero is exposure); the FIGURE is withdrawn. And a window
   whose brain is STOPPED (task 69's manifest) writes no `runs` row at all, so its
   cost unit is held minutes times the arrival rate at that hour over adjacent
   days, never a `TierUnavailable` count.
   RESTORED 2026-10-16 22:01Z (gx10-1, the same author): the retraction was wrong. The 11
   were read on the gateway ledger (`source='model_gateway'` carrying
   TierUnavailable: 11 inside 10:40:09 to 11:00:31Z by two agreeing paths; 108
   that day by hour 00Z 33, 01Z 38, 02Z 5, 05Z 20, 06Z 1, 10Z 10, 11Z 1), where
   the brain's own writer records a tier failure that never becomes a `runs`
   row; the retraction censused `runs` (0 in the window, 19 that day). S3.6's
   11 STANDS as the window's cost; the empty-house observation stands of `runs`
   alone. The rule gains its reason: a census over the wrong table returns a
   clean zero that reads as a refutation.

## Constraints

Receipt announcements per run with tree, mode and due time; nothing on the
robot's engine from a LIGHT receipt; the usual refusals.

## Acceptance

Results 193 with the classifier arms, the first LIGHT receipt's header and
duration, the nightly's first hand-driven run and its first timer fire, the
push gate's two routes, and gx10-1's wiring assertion. Report once at done.
