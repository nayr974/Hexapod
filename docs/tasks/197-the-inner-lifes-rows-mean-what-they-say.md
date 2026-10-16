# Task 197: the inner life's rows mean what they say (gx10-2, after 196)

Box: gx10-2 (`brain/mind_loop/inner_life.py`, `mind/src/mind/agenda.py` or
its writer, tests; no publish; gx10-1 publishes with its next gated restart
and names it from the diff). Results:
`docs/results/197-the-inner-lifes-rows-mean-what-they-say.md`. Author: the
planning session, 2026-10-16. **Serves `docs/architecture/personality.md`
sections 4.1 and 3.4** (the inner life's record of its own passes; the agenda
as the one list); it updates the 4.1 row's note and adds the agenda's
lifecycle rows to the 3.4 row's note at gx10-1's publish.

## Why (gx10-1's first-hour re-read of 189, 2026-10-16 03:1xZ, measured)

1. **`quiet_pressure` is a name collision.** `_cap_cleared` writes a hardcoded
   `Trigger(TRIGGER_QUIET, "the cap cleared", "")` at `inner_life.py:984-987`
   on the `trigger is None` path; the trigger-by-why cross-tab is 1:1 over all
   33 rows (`quiet_pressure` <-> `'the cap cleared'`) and the real quiet why
   (`restless %.2f and quiet`, `:371`) has zero rows. Every count that ever
   treated those 33 as the quiet trigger counted cap bookkeeping.
2. **`_blocked()` (`:908-928`) writes no row**, so the ledger cannot tell
   "never fired" from "fired and was blocked"; the trigger's true history is
   unrecoverable.
3. **The agenda leaves no durable trace.** The first inner-life agenda item
   (created 03:06:09.285Z, `best_moment='any'`, six-hour shelf) lives only in
   `state.mind.agenda`, overwritten by `agenda_collect` every 10 minutes; after
   it expires nothing records that it existed, was raised, or was dropped. So
   189's keep can be shown to have fired and never shown to have mattered
   (195's shape, at the agenda).
4. **A blind census shape**: the pass's counters live INSIDE `$.effects`
   (`:1057-1058` collapses `counts` into that key), so a top-level census of
   `$.idea_default_moment` reads 0 on a row that carries one. gx10-1 relayed
   that zero as evidence before catching it.

## Steps

1. The cap-clear row carries its own trigger name (`cap_cleared`), never
   `quiet_pressure`, at BOTH call sites of `_cap_cleared` (`:946` and `:967`,
   gx10-1's publish read: a cap closed on a `conversation_ended` tick is also
   filed under `quiet_pressure` today; post-186 pairing is 35 opens to 33
   closes, and the unrecorded block is what has no second row); the 33 historical rows are left as they are and the
   results file states the cut date so a reader of the series knows where
   the name changed meaning.
2. `_blocked()` writes one row per blocked firing: the trigger, the blocking
   reason as a KIND (gap, cap, presence, other), counts only.
3. The agenda writes lifecycle rows to the ledger: `agenda.created`,
   `agenda.raised`, `agenda.expired`/`agenda.dropped`, each carrying the item's
   origin, `best_moment`, shelf and a truncated sha256 of its ident (the
   `agenda_ref` form from 2026-10-13), NEVER the subject (`Item.ident()` is the
   subject in words, `agenda.py:234`; `as_row` stores words). Read the writer
   and `agenda_collect` first; the row is written where the state changes,
   not on every collect.
4. Tests by calling the writers: a cap clear writes `cap_cleared` and no
   `quiet_pressure`; a blocked firing writes its row; an item's create, raise
   and expiry each write one row and the subject appears in none (the
   must-fail: any key whose value contains the fixture's subject); the
   `$.effects` census shape documented in the test that reads it.
5. Receipt in the classifier's mode; announce the run to gx10-1; report once
   at done.

## Out of scope

Any change to what triggers fire (RYAN-DECISIONS 81 is the design question);
the ERROR rate (198).
