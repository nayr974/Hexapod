# Task 174: the migration row reads a demotion as a promotion (gx10-2 builds, gx10-1 lands)

Box: gx10-2 builds (perception code, in a worktree); gx10-1 runs the golden
replays and publishes, because the recordings live only on gx10-1
(`~/bench-archive/31`, the 5 MB rule) and a perception change is not landed
until the box holding them has run them. Results:
`docs/results/174-the-migration-row-reads-a-demotion-as-a-promotion.md`.
Author: the planning session, 2026-10-14. Named as "a legibility fix is a named
task" in CLAUDE.md's 2026-10-13 entry on the demoted key (gx10-1's finding) and
in `people.py`'s own docstring ("NOT fixed here").

## The fault (read in the hour this brief was written)

- `room.py:1260-1283`, `_ledger_event`: every emitted event's `key` is passed
  through `self._redirect(key)`; when the redirect moves it, the row's `key`
  becomes the SURVIVOR and the original spelling is stamped into
  `retired_from` (:1278-1282). Right for `person.enter` against a retired row
  (task 36 D.1, the eight rows), and wrong for `person.key_migrated`, whose
  `key` IS the new spelling: a demotion `id:Ryan -> anon:450ed9` is written
  `key=id:Ryan retired_from=anon:450ed9 was_key=id:Ryan`, which reads as a
  promotion.
- `people.py:385-412` (the migration docstring): binned on the RAW `key`, 588
  of 1,314 rows record a down-migration as reaching or keeping the top rung
  (`tr: -> id:` 336, `id: -> id:` 252); the truth needs
  `COALESCE(retired_from, key)` against `was_key`, a reconstruction every
  reader must know to perform. `was_key` is written at `people.py:606`.
- The planning session relayed a wrong story ("re-minted as an anonymous
  stranger every ~4 minutes") into a ruling on 2026-10-13 partly because the
  rows read backwards; `key_migrated_down` is now an alarm whose healthy
  value is 0, and an alarm whose rows read as its opposite is not readable.

## Steps

1. **The migration row carries its direction, written by the writer.** The
   `person.key_migrated` payload gains `to_key` (the new spelling as migrated,
   BEFORE any redirect) and `direction` in {`up`, `down`, `lateral`} computed
   from the rung prefixes of `was_key` and `to_key` at the writer (the rung
   order the docstring states: `tr:` < `anon:` < `id:`). `_ledger_event`'s
   redirect of `key` and its `retired_from` stay as they are for every event;
   the migration row is readable from its own fields without the COALESCE.
2. **Both row-key modules, one commit.** `brain/row_keys.py` and
   `perception/row_keys.py` are deliberate duplicates held equal by
   `tests/rules/test_row_keys.py::test_the_two_keys_modules_agree`; the two
   new keys land in both, with the direction vocabulary as a declared set.
3. **The test reproduces the pre-fix row on the pre-fix code.** A fixture
   built by CALLING the writer (never a hand-written dict) drives one
   demotion (`id:` -> `anon:`) through a room whose redirect map points the
   anon key at the id survivor, and asserts: the row's `to_key` is the anon
   spelling, `direction == "down"`, and `key`/`retired_from` carry the
   redirect exactly as today. Reverse-apply the writer change and show the
   fixture's row reading `key=id:...` with no direction (the defect), in the
   results. A promotion and a lateral drive the other two values.
4. **The docstring's "NOT fixed here" sentence goes**, replaced by the field
   names; the reconstruction query stays in the docstring as the way to read
   rows written BEFORE this landing, dated by the landing commit.
5. **Receipt and hand-off.** Four gates on gx10-2 (its receipt names the
   replays as skipped, by count); announce the receipt to gx10-1 directly;
   gx10-1 runs the replays on the union and publishes with the perception
   unit's restart, its step line reading the first `person.key_migrated` row
   after the restart for the two new keys by `sorted(keys)`.

## Out of scope

- Repairing historical rows (never rewritten; the COALESCE form reads them).
- Any change to which key a track migrates to (168 and the 2026-10-13
  `carried_identity` fix own that).

## Acceptance

- Results 174 with the reverse-apply reading, the three-direction fixture,
  the row-keys test green on both modules; the perception unit's post-restart
  first migration row carrying `to_key` and `direction` (gx10-1's step line).
- Report once at done.
