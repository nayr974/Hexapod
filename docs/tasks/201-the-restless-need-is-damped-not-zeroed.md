# Task 201: the restless need is damped at night, not zeroed (gx10-1, after 191's receipt; publish with a gated restart)

Box: gx10-1 (`mind/src/mind/drives.py`, its readers in `brain/src/brain/mind_loop/`,
tests; publish by a gated restart, LIGHT under 193 unless the classifier says
otherwise). Results: `docs/results/201-the-restless-need-is-damped-not-zeroed.md`.
Author: the planning session, 2026-10-16. **Serves `docs/architecture/personality.md`
sections 5.2 and 4.1** (a need is a quantity, never a switch; the inner life
reads a real need); it moves the 5.2 row's note and the 4.1 row's note at the
publish. Ruled by Ryan, RYAN-DECISIONS 83, verbatim: "No hard counters or
timers, only triggers and pressure up or down on needs."

## Why (results 200, gx10-2)

`drives.restless_level` (`drives.py:146-150`) returns 0.0 outright in quiet
hours (23:00-08:00 America/Vancouver) and when there is no anchor. That is the
one gate in the mind that DESTROYS the quantity rather than opposing it: the
social gate already carries quiet hours as a damper (`W_QUIET` 22.0 against an
act bid of 16.0, `gate.py:326-336`), so the night is met there without a
door, and a sufficiently starved need could in principle still win, which is
the gradient Ryan asked for. Every later step of the inner-life redesign (202)
reads a real need only after this one lands, which is why it is first and on
its own.

## Steps

1. `restless_level` ramps on time since engagement whatever the hour (the
   `RESTLESS_AFTER_MIN` 75 to `RESTLESS_FULL_MIN` 210 ramp unchanged); quiet
   hours stop being a condition inside the need. The no-anchor case stays 0.0
   (no engagement ever recorded is a different fact from night).
2. Every reader of the need that relied on the night zero is enumerated by
   AST (the mind loop's quiet trigger at `inner_life.py:366` is one; the mood
   builder's drives are another; find the rest) and each is checked for what
   it does with a non-zero night value TODAY, before the change lands: the
   quiet trigger still has its 0.6 floor and 1800 s gap until 202 removes
   them, so the only live behaviour change tonight is that the floor can be
   reached at night, and 202's dampers are what then hold the pass off. State
   in the results whether any reader needs the quiet-hours damper added to it
   in THIS brief (because 202 is not yet live) or whether the existing doors
   already hold; if a reader would fire at night with no damper, that reader
   gets `W_QUIET`'s equivalent in this landing, never a new switch.
3. Tests by calling the writer: the level at 03:00 Vancouver after 156 minutes
   of disengagement reads 0.6 (today 0.0), the no-anchor case still 0.0; the
   reverse-apply shows the night zero; a test drives the mood row's
   `$.drives.restless` through a night tick and asserts it non-zero.
4. The restart's step line names the span and the mode, prints the first mood
   row's drives after the boot, and reads the first inner-life row of the
   night for its trigger and why (counts and kinds).

## Acceptance

Results 201 with the reader census, the two drives, the restart's step line
and the 5.2 and 4.1 notes moved. Report once at done.
