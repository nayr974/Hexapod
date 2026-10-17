# Task 217: a field nothing can write is a fossil (gx10-2 builds; gx10-1 publishes and reads)

Box: gx10-2 for the code (`brain/src/brain/mind_loop/loop.py`, `brain/row_keys.py`, tests). gx10-1 for the publish and the read of `/health` after it.
Results: `docs/results/217-a-field-nothing-can-write-is-a-fossil.md`.
Author: the planning session, 2026-10-17. **Serves `docs/architecture/personality.md`
section 11** (the console is an observatory: a surface that asserts something
false about right now is worse than one that is silent) and section 14's rule
that a faculty is never superseded without its row saying so. gx10-2's finding
at 14:2xZ, on gx10-1's live read.

## What is known before the brief is sent (2026-10-17 14:18Z; the writers were read by gx10-2, cited here)

- `/health.mind.last_tick` reads `{'at': '2026-10-12T22:39:50.492Z', 'state':
  'absent'}` on a child four minutes old while the mind demonstrably ran that
  morning (drives row 08:59:13.950Z, `mood_history` through 08:49Z, 21 jobs
  registered). It is published at `mind_loop/loop.py:1183` from `state.mind.loop`
  (read at `:1157`), and that row has exactly FOUR writers, all inside
  `tick_appraise` (`loop.py:649`, `:662`, `:711`, `:748`); `tick_appraise` is
  `APPRAISE_JOB = "mind_appraise"` (`:84`, `:1416`), which `superseded_jobs()`
  removes; the live `/health.mind.jobs` reads `superseded n=3 [mind_appraise,
  mind_propose, mind_route]`. The writer was DEREGISTERED on 2026-10-12, which is
  the stamp; nothing can write the row again, so unlike `last_appraisal` (which
  self-heals when the appraiser runs) this one is frozen for good.
- The name is the harm: `last_tick` under `/health.mind` reads as when the mind
  last ticked, and `state: 'absent'` is the appraiser's word for nobody present,
  so the surface asserts something specific and false about now, and a reader
  diagnosing a quiet robot concludes the mind is dead.
- `HEALTH_WRITES` (`brain/row_keys.py`) is asserted EQUAL to `health()`'s top-level
  keys (`test_row_keys.py:376`); a key nested under `mind` needs no declaration
  there, which is how this one stayed.

LANDED 1f3d56a9 (code, test, the 4.1 note in personality.md) and 789bcf23
(results 217, census script, receipt) at 2026-10-17T16:20:56Z and 16:32:47Z
(gx10-2; gates217 LIGHT green 16:21:54Z to 16:31:09Z, 9,180 passed). The census
found THREE fossil fields, not one: `last_tick`, `last_appraisal` (the brief's
contrast case, itself a fossil) and `proposals.pending`. The after read waits on
gx10-1's publish (RYAN-DECISIONS 92).

## Steps

1. **Census.** Every key `/health` publishes, and every `state` row a `/health`
   key is read from, whose writers ALL sit inside a job `superseded_jobs()`
   removes (today `mind_appraise`, `mind_propose`, `mind_route`): writers found
   by following the calls from each row's constant (never a grep for the name in
   one file), the job each writer runs under named. The table is the finding;
   `mind.last_tick` is its first row.
2. **The field goes with its job (ruled).** `last_tick` is removed from
   `/health.mind`, and every other key the census finds is removed with its job
   or re-pointed at a live writer with the new name saying whose tick it is;
   nothing is renamed to keep a frozen value on the surface. `state.mind.loop`
   is left in the store (the wipe covers it; a stray row is listed, not
   deleted).
3. **The rule becomes a test.** A test walks the published `/health` keys (and
   the `state` rows they read) against the writers by AST and asserts that no
   key's writer set lies entirely inside the superseded set; the fixture that
   drives it red is a published key whose only writer is a superseded job (the
   pre-fix tree is that fixture; the reverse-apply arm shows it).
4. **Receipt and publish.** Brain code only, LIGHT, announced per run to gx10-1.
   gx10-1 publishes at its next gated restart and reads `/health.mind`'s key list
   before and after (the key absent after; the census's other keys as the table
   says). The console's panel that rendered `last_tick`, if any, is read for
   what it shows now.
5. **The architecture of record.** The worker notes the removed key beside the
   4.2 row's superseded entry and says so; the planning session owns the prose.
   [CORRECTED 2026-10-17 16:36Z on gx10-2's read: 4.2 is research on its own; the
   superseded appraise/propose chain lives in the 4.1 row, where the note went.]

## Done means

The census table; `last_tick` gone from `/health.mind`; every other fossil the
census found removed or re-pointed; the test red on the pre-fix tree and green
after; gx10-1's before/after key list. Not done: a rename that keeps a frozen
value on the surface.
