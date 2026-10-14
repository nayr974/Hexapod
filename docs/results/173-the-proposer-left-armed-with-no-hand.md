# Results 173: the proposer was left registered with its only arming hand gone

Box: gx10-2 (the code); the finding and every live figure are gx10-1's.
Brief: `docs/tasks/173-the-proposer-left-armed-with-no-hand.md`. Landed with
172 and its riders in one receipt.

**Provenance**: `(gx10-1, measured there)` is a reading off the store or the
running brain on the box that has them; `(measured here)` is this box's own
source read or test run. gx10-2 has no store and never will.

## 1. The fault, in one sentence and three dates

`mind_propose` has `schedule=None` -- an ARMED job -- and the only thing that
can arm it is an `act` verdict inside `tick_appraise`. `superseded_jobs()`
removes `mind_appraise` when `BRAIN_SOCIAL_MOMENT=1`. So the job stayed
registered, armed, `last_status='success'`, and could never fire again.

Three layers, each with its own date (gx10-1, measured there):

| | when | what |
|---|---|---|
| 1 | 2026-10-06T15:00:38.716Z | the last `act` verdict of all time; the proposer's PENDING row is 15:00:38.726Z, **ten milliseconds later** -- the arming link caught in the act |
| 2 | 2026-10-10T06:57:55Z | the appraiser goes silent: `route=hold, why="appraiser unreachable"` |
| 3 | 2026-10-12T22:39:50Z | **the hand was deregistered by a knob**; `jobs.updated_at` for `mind_appraise` and `mind_route` freezes there while eight siblings carry the 2026-10-14T10:43:59Z brain start |

`quiet=True` means no ledger row and no error row, and job registration was
published on no `/health` key (gx10-1 walked all 36 top-level keys). The only
detector was `jobs.updated_at` for `mind_appraise` being older than the
current brain start. **On any box with the knob on, the inner voice retires in
silence.**

## 2. What landed

**A job whose every arming hand is superseded is superseded with it.**
`MindLoop.ARMED_BY` is the DECLARED arming graph -- for each `schedule=None`
job, every job that can arm it -- and `superseded_jobs()` now returns the
fixed point: `{mind_route, mind_appraise, mind_propose}` under the knob,
`frozenset()` without it (measured here). A fixed point and not one pass,
because an armed job could be another armed job's hand and one pass would
leave a second-order orphan registered.

**Published.** `/health.mind.jobs` carries `registered` and `superseded`, by
name, read off what `attach` actually did. Two lists rather than one, because
a job that RAISED inside `add_job` belongs to neither -- `attach` logs that at
WARNING -- and a single list could not tell "withheld deliberately" from "did
not register".

**Said once at boot.** For each superseded job that is an armed consumer,
`attach` logs one WARNING naming the job and its hands. These jobs leave no
row anywhere, so the boot log is where a reader will be.

**The stale sentence is gone.** `superseded_jobs()`'s docstring said "EMPTY
WHEN THE KNOB IS OFF, which is every box today"; the knob is on on gx10-1 and
has been since 2026-10-12, which is how this went eight days unnoticed. The
docstring now says what was true, when, and that it is not any more.

## 3. ONE CORRECTION TO THE BRIEF, from the source

Brief 173 step 1 asks that `superseded_jobs()` return "`PROPOSE_JOB`,
`DELIVER_JOB`" alongside the two. **`mind_deliver` is NOT orphaned and
superseding it would take a hand that still exists** (measured here, by
reading the `_arm(` call sites): `_arm(DELIVER_JOB)` has two sites,
`tick_residents` (`loop.py:546`, on its own `due` path) and `run_deliver`
itself -- and `superseded_jobs` leaves `mind_residents` registered BY DESIGN,
"the residents' bookkeeping is nobody's duplicate". What is true of
`mind_deliver` under the knob is that its spool goes empty once nothing
proposes, which is a consequence, not an orphan.

The first draft of `ARMED_BY` here had `mind_propose` arming `mind_deliver`,
which the source also refutes. **The test caught it**, which is the whole
reason the test reads the source rather than agreeing with the map.

## 4. The tests, and what each would catch

| test | what breaks it |
|---|---|
| `test_the_knob_ON_supersedes_THE_PROPOSER_WITH_ITS_HAND_and_says_so` | the orphan returning; also asserts `mind_deliver` STAYS, and that the WARNING names both job and hand |
| `test_the_arming_graph_matches_the_SOURCE` | a new `_arm(` site, or a new armed job, or a hand removed -- read out of `loop.py` with `ast` and compared against the declared map, self-arms subtracted |
| `test_NO_REGISTERED_ARMED_JOB_IS_ORPHANED_under_either_knob` | ANY future knob that removes an arming job without removing what it arms; the invariant over the job table, driven on both arms |
| `test_health_publishes_WHAT_WAS_REGISTERED_AND_WHAT_WAS_WITHHELD` | the lists overlapping, or the two together not accounting for the job table |

**SELF-ARMS ARE NOT HANDS** and the graph test subtracts them: `run_propose`
re-arms `mind_propose` on its held path and `run_deliver` re-arms
`mind_deliver`, but a job that only ever re-arms itself can never START, so a
self-arm cannot keep a job alive once its real hands are gone.

**All four arms were driven RED on the pre-fix `superseded_jobs()`** by
reverse-applying the three lines, with the file restored byte-identically
afterwards and `git diff` on that path asserted equal to what it was before
the arm (a post-condition that names what it compares to, since this tree's
work was uncommitted at the time).

## 5. Decision 71 is Ryan's, and nothing was built for it

Whether the inner voice's proposals come back through the moment's gate is
his. What a re-arming would need, named rather than built:

* **a hand**: the moment's gate arming `PROPOSE_JOB` on its own `act`-shaped
  decision, since `tick_appraise` is the thing the knob replaced. The graph
  above is where that hand would be declared, and
  `test_NO_REGISTERED_ARMED_JOB_IS_ORPHANED` is what would then stop holding
  `mind_propose` superseded.
* **the sleep door**: the proposer's `read_only` run reading the rest scalar,
  which landed in this same commit as task 171's follow-up (`MindLoop.asleep`,
  the producer-side door in `run_propose` and `run_deliver`). A re-armed
  proposer therefore already refuses while the robot sleeps.
* **layer 2 first**: re-arming alone would change nothing while the appraiser
  is unreachable (2026-10-10T06:57:55Z onward). That read is gx10-1's -- Tier
  A's own health at that instant, the appraiser's client, or the knob's
  earlier arming -- and it governs the proposer whether or not it is re-armed.

## 6. What this does NOT do

* **It does not re-arm anything.** With the knob on, the inner voice is now
  OFF by declaration instead of off by accident, and `/health.mind.jobs`
  says which.
* **It does not fix layer 2.** The appraiser's silence predates the knob flip
  by two days and is named for gx10-1 above.
* **It does not touch `knob_jobs()`**, whose own docstring carries the same
  "every box today" phrasing about a DIFFERENT knob (`BRAIN_SOCIAL_SPEECH`).
  That one is still off on both boxes, so the sentence is true today; it is
  the same shape of claim and will go stale the same way, and is named here
  rather than edited in a commit about something else.
## 7. The receipt, and the red gate that was NOT this task's

**Two receipts, because the first was red for a reason that had nothing to do
with 173.**

| receipt | HEAD / TREE | window | verdict |
|---|---|---|---|
| `gates173` | `6fed68f3` / `94744d5a` | 2026-10-14T12:00:35Z → 12:56:31Z | **`sum-of-exits 2 over 5 gates`** — lint 0, test 0, test-overlay 0, **test-orders 2**, test-clock 0 |
| `gates173b` | `79a5ce89` / `fed7bc05` | 2026-10-14T13:21:13Z → 14:16:53Z | **`sum-of-exits 0 over 5 gates`** — every gate 0, `dirty-lines` 0 at both ends, `nvrm-in-window 0` |

`gates173`'s one anchored FAILED was
`tests/test_voice_admission.py::test_onset_between_passes_defers_then_resumes`
in **order 1 of 3 (seed 1620215752)**, orders 2 and 3 green — a **test-side
wait race** in a file this task does not touch: the poll exited on
`len(requests) >= 3` while the quantity the next assertion reads
(`pass_state`) is published one step later. Diagnosed to its mechanism, fixed
with a conjunction wait plus a positive control that holds the window open
deliberately, and recorded with its denominator in
**`docs/results/130-phase-a-arming.md`**'s new order-dependent tally (which is
deliberately NOT the replay-gate tally in the same file: different question,
same units).

**A red gate is a red gate**: nothing published on `gates173`, the re-run rule
covers only the replay gate's stderr-guard shape and not an order-dependent
assertion, and the commit that landed says so. 173's own tests were green in
both receipts.

**The cross-box push hold**, for the record, because the first version of my
own reasoning about it was wrong: gx10-1 and gx10-2 are **different machines**,
so a receipt's `census` cannot see the other box's pytest and the two receipts
ran concurrently without either voiding the other. The hold is about **pushes
only**. It ran from gx10-1's announcement to its guard at 14:28:51Z, expired
unanswered, and `79a5ce89` went to origin at 14:29:2xZ with `origin/main` still
at the merge-base `c8653773` — so the receipted tree *was* the union tree and
no rebase intervened between the gates and the push.
