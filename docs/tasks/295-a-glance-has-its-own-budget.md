# 295: a glance has its own budget, and a question is never mistaken for an arm

**Serves `docs/architecture/personality.md` sections 6.2 (curiosity) and 11 (the console).** Box: **gx10-2** (code; gx10-1 publishes at its next gated restart and takes the per-budget census). Results: `docs/results/295-a-glance-has-its-own-budget.md`. Receipt by the classifier, mode as it falls, the reason line quoted in results. Author: the planning session, 2026-10-29 03:34Z, from results 289's 6.1 part (gx10-2). Order on gx10-2: step 1 now; step 2 after gx10-1's census from 289's publish is in results 289 part 4. Third person.

## Why

289 moved the robot's glances (`view.*`) out of the durable budget, where they crowded Ryan's questions, into the reflective one. Results 289's 6.1 part measured what that budget is: `REFLECTIVE_CAP` 10 against the three faculties' own caps 4 + 3 + 2 = 9, one slot of headroom, while 284 counted 32 open glance rows. So glances now archive the loom's, the reverie's and the preoccupation's arms, which is the wrong faculty paying. And the same part found that `is_arm` is a string prefix on a slugified key: a question of Ryan's whose first word is a faculty name (`loom weaving` becomes `curiosity.loom-weaving`) has read as that faculty's arm since the prefixes were introduced, in the budget, in the console's census and against the faculty's cap. A question of his is never an arm; arm-ness belongs to the WRITER, not to the spelling of the key.

## Step 1 (now): arm-ness is the writer's, on the row

1. Every row the faculties write carries a `kind` field (`loom`, `reverie`, `preoccupation`, `view`); Ryan's questions carry `question`. `mind/residents.py` `is_arm` and every caller found by AST read the field, falling back to the prefix ONLY for rows written before the field existed (a dated fallback with its own test, removed by a later brief once the census says no such row is live). The reader's fixture is built by calling each writer.
2. The collision is fixed by the field: `curiosity.loom-weaving` written by `mind.residents` as a question reads `question`, stays durable, is never archived by a faculty cap; the test seeds exactly 289's three collision cases and the pre-fix code is seen to fail.
3. The console's census buckets by the field; `curiosity_items` shows the kind it already shows (284), from the same field.

## Step 2 (after the census): the glance budget

4. A third budget, `GLANCE_CAP`, sized from gx10-1's per-budget census at 289's publish (results 289 part 4: open glances by kind and age; the rule is a floor from the measured distribution, never by analogy): the cap holds the glances a day of looking produces at 284's `VIEW_NEW_AFTER_S`, stated with the census row it came from. `decay_curiosities` archives the oldest glance past the cap and never a faculty arm or a question for a glance's sake. `REFLECTIVE_CAP` stays 10 and is again the three faculties' with one spare, asserted. 289's `test_the_reflective_budget_has_one_slot_of_designed_headroom` is re-aimed: glances above the cap archive glances.
5. Results: the site list, the three collision cases before and after, the census row that sized the cap, rows 6.2 and 11 moved.

Constraints: nothing deleted; no store on this box; report once at DONE in the fixed shape.
