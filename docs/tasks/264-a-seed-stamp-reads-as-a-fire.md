# 264: a reflective faculty's seed stamp reads as a fire

**Serves `docs/architecture/personality.md` section 4** (the inner life's
reflective passes; row 4.3 belief and its health fields); gx10-2 moves row 4.3
(belief) if the published field changes. Box: gx10-2 (mind code, worktree),
after its 262 and 240 (c) span. Results:
`docs/results/264-a-seed-stamp-reads-as-a-fire.md`. Receipt by the classifier,
mode as it falls, the reason line quoted in results. Publish is gx10-1's next
gated restart.

## Why

Results 263 section 7 (gx10-1, 2026-10-24): `/health.mind.reflective.last.belief`
carries a stamp (2026-09-07T05:00:35.762Z) on a faculty that has never fired.
`residents.seed` writes `now - refractory + offset` at boot so the first pass is
due promptly, and belief's (900, 600) lands the seed 300 s before boot, to the
millisecond of `mind.reflective`'s first write. A reader taking `last.<faculty>`
as a fire time reports belief as having run; 263's verdict survived only because
gx10-1 followed the writer.

## Steps

1. Read every writer of `/health.mind.reflective.last.*` and of the row it is
   read from, and every reader of it (console, tests, tools) by grep in every
   spelling; list them in results with the branch each reads.
2. Separate the two meanings so no reader can confuse them: the seed stays
   where the scheduler needs it; a fire is published under its own name
   (`fired_at` or the one the readers already assume), written only on an
   executed pass, absent on a faculty that has never run (absent, never a
   placeholder). `HEALTH_WRITES` in `brain/row_keys.py` and its perception twin
   follow, held equal by `tests/rules/test_row_keys.py`.
3. Tests: the seed alone leaves the fire field absent; one executed pass sets
   it; the pre-fix code is seen to publish the seed as `last` first. The
   fixture reaches the state by `residents.seed` and the pass, never by
   assigning the row.
4. Results: the writer and reader lists, the field as published before and
   after, the receipt reason line; the step line at publish reads the new field
   absent for belief and present for a faculty that fired that boot.

Constraints: worktree with `UV_PROJECT_ENVIRONMENT` and `UV_NO_SYNC=1`; no turn
to the robot's live session; the brain's live store is not read from gx10-2;
counts and field names by default in results and messages (decision 107);
receipt hold announced one line; report once at DONE in the fixed shape.
