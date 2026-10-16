# Task 198: a third of the inner life's model calls end in ERROR (gx10-1, a read; after 194 stage 3's outage closes)

Box: gx10-1 (the store, read-only; no code change until the classification is
in the results file). Results:
`docs/results/198-a-third-of-the-inner-lifes-calls-end-in-error.md`. Author:
the planning session, 2026-10-16. **Serves `docs/architecture/personality.md`
section 4.1** (the mulling pass must complete to have effects); it corrects the
4.1 row's note with the measured completion rate.

## Why

gx10-1's first-hour re-read of 189 (2026-10-16 03:1xZ): of the 74 passes the
faculty has ever run, the run's final state is FINAL 49, ERROR 24, STREAMING 1,
so 32.4 percent of every model call it has made ended in ERROR. Outside 189's
brief, undiagnosed, carried in results 189 as an open finding with its
denominator.

## Steps

1. The 24 ERROR runs by `run_id`, joined to their `runs` transition rows and
   the gateway's error rows: the error CLASS per run (TierUnavailable, an
   engine 5xx, a connect error, `AmbientHeld`, `AmbientAborted ...
   aborted_for_voice`, a timeout, a parse failure of the pass's output, other),
   with the query. The 2026-10-13 hold-owner fault (a social run killed by its
   own hold under `first_clause_hold`) and the priority system's designed
   aborts are candidates to rule in or out BY CLASS, not by assumption.
2. The classes against time: which fall inside announced Tier A outages
   (the receipt windows and the 2026-10-10 to 10-12 outage, bounded from the
   engine's serve lines), which fall beside Ryan's voice turns within the
   abort window, and which remain. A run that died because the engine was
   down is the window's cost, already counted; a run aborted for his voice is
   the design; what is left is the finding.
3. The pass's own output on the FINAL runs: how many wrote effects, how many
   wrote an empty effects dict (a pass that completed and did nothing is a
   different population from one that failed).
3a. `RESOLVE` and `REMEMBER` have been written 0 times in the faculty's life
   against NOTE 28 / FEEL 27 / REFLECT 26 / WONDER 20 / IDEA 2, with `malformed`
   1 all-time, so the parser is not eating them (results 189, the 4.2 read):
   read the frame's own lines that define those two effects (ours, quotable
   constants) and count, over the FINAL passes, outputs that attempt either in
   another spelling; a closed vocabulary in a prompt is a request, and the
   finding is whether the request is legible, named for a brief, not repaired.
4. Lengths and kinds only; the pass's text is the robot's own but its frame
   quotes his conversation, so no text leaves the store.

## Acceptance

Results 198 with the class table, its queries, the residual class named, and
either "no code change" or the named defect for a numbered brief. Report once
at done.
