# Task 84: remove the dead code (gx10-1)

Box: **gx10-1**. Written 2026-09-24 from Ryan's words: "Let's clean up
any dead code such as the speech lookahead."

## What is dead, and why

- The clause lookahead (task 71): the producer running a clause ahead,
  the per-lane hold and byte budget, the ContextVar trace cursor, the
  held-audio cancel path, `BRAIN_CLAUSE_LOOKAHEAD` and its `=0` path,
  the sequence and gap tests built for it. Results 78 Part C measured
  the speech service's lock as structural (one graph set with shared
  buffers and KV caches per process), so a second synthesis can never
  overlap the first in this engine; the lookahead can gain nothing here
  and results 71's park is closed. The two-process route, if ever
  taken, would be a new design, not this code.
- The rolling tail window of 18:05Z (`_roll_tail` and
  `CLAUSE_TRIM_POSTROLL_MS`), already replaced by the pause subtraction;
  confirm nothing remains.
- Any other path tonight's work retired: the bench-only stand-in hooks
  live under `deploy/tts-standin/` and are gx10-2's, not this brief's;
  the `MIND_UNITS` probe list is empty by design and stays (its probe
  returning `unknown` is the fix, not dead code).

## Part A: the inventory (read first)

A.1. List every symbol, env knob, test, and doc line that exists only
for the lookahead, with file:line, and for each whether anything else
references it (a grep for every name, including in tests and in
`docs/rules/`). Anything shared with the serial path (the cutter, the
pause, the trim, `_speech_pending`) stays and is named as shared.

A.2. The same for the tail window, and for any knob whose only remaining
value is its default because the feature behind it is gone.

## Part B: the removal

B.1. Remove what A names as lookahead-only, in one commit per feature,
each message naming the results file that retired it. The serial path's
behaviour is byte-identical afterwards: the tests that drove the
`BRAIN_CLAUSE_LOOKAHEAD=0` path against the pre-lookahead code (results
71) are the receipt for that, run before and after. Tests that existed
only to exercise the lookahead go with it; tests that exercise the
serial path stay.

B.2. `docs/rules/turn-latency-invariants.md` and `voice-gateway.md` are
updated in the same push: the lookahead entry reads as history with
its results and the structural reason it is gone, never deleted.

B.3. Whole-tree receipt on a clean tree; one gated restart with the
knobs printed (the `BRAIN_CLAUSE_LOOKAHEAD` line removed from the env
file, with the backup and comment as before); Ryan's next replies read
for the boundary table unchanged against tonight's.

## Record

`docs/results/84-dead-code.md`: the inventory, the commits, the
before-and-after receipt, and the list of what was judged shared and
kept. Done means the tree carries no lookahead symbol outside the
history sections of the rules and results.
