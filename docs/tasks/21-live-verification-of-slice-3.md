# Task 21: slice 3 live, and task 19's loose ends on the units

For `gx10-1`, after task 19 is closed and pushed, on whichever arm task
19's Part E left the brain. Task 20 (`docs/results/20-mind-slice-3.md`,
`gx10-2`, code and tests only) put each reply's spoken outcome on its turn,
connected the wiring task 18 left owed, added the weekly jobs and sized
the eight integration deadlines. None of it has run against a real brain,
engine or reply; its results end with six things the live pass must
confirm. This task is that pass, plus three small unit-level items task 19
and task 20 recorded for the owner of the shared units.

Results go to `docs/results/21-live-verification-of-slice-3.md`. Raw
output under `bench/21/`; nothing over 5 MB.

## Part A: the tree on the box

1. Pull `main`. Before the restart, copy the live store to
   `~/bench-archive/21/` with its sha256 (the 5 MB rule), then restart the
   brain onto the tree: migration 0009 rebuilds `turns`; record the
   migration's wall time on the live store, the row count before and
   after, and that FTS survived (one search that worked before works
   after). The robot's sockets reconnect as they did in task 15.
2. `/health` after the warm, the scheduler's job table with the two new
   `weekly:` jobs and their next Sunday, the eight sized deadlines as the
   running brain computes them from its real inputs (task 20 D.1's six
   shape estimates replaced by the numbers), and the log rate over ten
   minutes against task 18 F.8.8's 0.35 lines a minute.

## Part B: a reply, marked

1. Ten harness turns as `bench/15/partD/run_turns.sh` runs them, on the
   `reachy` session so the Pi plays them. After each, the turn row's
   `speech_outcome`, `spoken_ms` and `chunks` from a read-only store
   handle, beside the Pi's `ws-speak summary` line for the same reply
   (`bench/15/partD/20-ryan_turns.py` knows how to join them). Expected:
   ten `spoken` rows, `chunks` equal to the clause count the gateway
   logged, `spoken_ms` within a chunk of the Pi's duration.
2. One reply cancelled before any audio (a harness barge-in inside the
   first-clause hold) and one cut after the first clause (a barge-in after
   the first audio frame): the rows read `cancelled` and `cut`, with
   `spoken_ms` zero and non-zero respectively. One tag-only reply reads
   `silent`. Record the harness commands.
3. The writeback drain on a live proposal: a delivering turn whose
   realization was spoken folds back as a moment; the same with a
   cancelled reply folds nothing. Show the two `ledger` rows.
4. If Ryan is at the robot: ten spoken turns, the same join, and the
   counts per session that `daily_digest` will read.

## Part C: tonight's window with the sizing on

The cron window runs untouched at 01:45 local. Report it the way task 18
F.2 did: one row per faculty, now 22, with each sized deadline beside the
time the call used, the eight integration prompts' real input sizes, the
`daily_digest` line for spoken against attempted replies per session, and
the corpus's marks as becoming saw them (the rendered corpus for the
target date, or its first and last 40 lines if it is long). The digest in
the robot's words, as before. GPU at 1 Hz through the window, samplers by
PID and stopped by PID.

## Part D: the units

1. The STT engine ignores SIGTERM and is SIGKILLed after
   `TimeoutStopSec=60` (task 19 Part A's note), which costs every arm
   switch and every restart a minute. An `ExecStop` that asks the engine
   to stop the way it will honour (its own shutdown route if it has one,
   else SIGINT, else a shorter `TimeoutStopSec` with the reason written
   in the unit), measured: stop time before and after, exit status.
2. The shared units carry `/home/ryan/Repos/Hexapod` as an absolute path,
   which has broken three things on `gx10-2` (its checkout is
   `/home/ryan/repos/Hexapod`). Decide whether the units carry a repo
   path at all (`%h`-relative, a `REPO=` line in the env file, or the
   absolute path kept with the case difference recorded as a
   per-box overlay), apply the smallest change that makes the unit tests
   pass on both checkouts, and record the decision in the units' header
   comments. `gx10-2`'s overlays under `deploy/gx10-2/` are read, not
   edited; if the decision changes what they must contain, say so in the
   results for that box's worker.
3. The console's jobs listing filters both `nightly:` and `weekly:`
   prefixes (task 20 D.4: 22 faculties a night against a 1,000-row cap),
   with a way to see the stamps on request.

## Acceptance

- Part A: the migration on the live store recorded; the brain warm with
  the weekly jobs armed; the eight deadlines as computed.
- Part B: the marked rows beside the Pi's lines, all four outcomes seen
  live, the drain's two ledger rows.
- Part C: the window table with sized deadlines, the corpus marks, the
  digest.
- Part D: the three items measured or decided and recorded.
- `make test` and `make lint` clean; nothing over 5 MB under `bench/`.

## Ryan's parts, none blocking

- Ten spoken turns, at the robot, whenever convenient; the rows will be
  there afterwards.
- The persona files, still the anchor for the digest's voice.

## Out of scope

Perception (the rhythm fold stays a no-op until Phase 4), the first real
Sunday (it comes when it comes; record it in the next results), the pair
and the cable, and any engine or model change. If something blocks a step,
record it and continue.
