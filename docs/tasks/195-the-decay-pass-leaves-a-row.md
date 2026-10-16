# Task 195: the decay pass leaves a ledger row (gx10-2, after 193)

Box: gx10-2 (`mind/src/mind/curiosity.py`, tests; no publish; gx10-1 publishes
with its next gated restart and names it from the diff). Results:
`docs/results/195-the-decay-pass-leaves-a-row.md`. Author: the planning
session, 2026-10-16. **Serves `docs/architecture/personality.md` section 6.2**
(curiosity's three budgets and their decay); it updates the 6.2 audit row's
note with the row's first appearance at gx10-1's publish.

## Why

The decay pass (`decay_curiosities`, job `mind_curiosity_decay`, every 300 s)
records its aggregates only in the `state` row `mind.curiosity_decay`
(`curiosity.py:548`, `write_state`), which the next pass overwrites. On
2026-10-16 the pass at 02:21:50Z was never read and is unrecoverable: the
series after the restart is 02:16:50 `over_cap 5` / 02:21:50 NOT READ /
02:26:50 `over_cap 0`, and a claim about how `over_cap` behaves over time is a
spot reading (gx10-1's finding; all-time ledger events containing `decay`: 0).
`drop_curiosity` writes no ledger row either (routed earlier). The 190 publish
depends on this aggregate, and the record cannot depend on a value that is
overwritten every five minutes.

## Steps

1. The pass writes ONE ledger row per run (`source='mind'`, event
   `curiosity.decay`) carrying what the state row carries today (`decayed`,
   `abandoned`, `over_cap`, the per-budget archive counts by `archived_why`
   kind, the open count before and after) and the run's stamp; counts and
   kinds only, never a slug or a subject (the `curiosity.<slug>` keys carry
   his content). The state row stays as the "what is it now" surface.
2. `drop_curiosity` writes a row of the same shape (`curiosity.drop`, the
   `why` kind and the budget, never the slug).
3. The row keys land in BOTH `brain/row_keys.py` and `perception/row_keys.py`
   if either declares mind rows (read the modules first; the two are held equal
   by `tests/rules/test_row_keys.py::test_the_two_keys_modules_agree`).
4. Tests by calling the writer: a pass over a seeded store writes exactly one
   row whose counts equal the state row's; a pass that archives nothing writes
   a row with zeros (the row's absence must mean the job did not run, never
   that it had nothing to do); a reverse-apply shows the all-time count 0.
   The must-fail: a row carrying any key named `slug`, `subject` or `text`.
5. Receipt in the mode the classifier picks (`mind/` is LIGHT under 193);
   announce the run to gx10-1 with tree and due time; the push gate's union
   follows the mode.

## Acceptance

Results 195 with the row's shape, the two drives, the reverse-apply, and the
receipt's header. Report once at done.
