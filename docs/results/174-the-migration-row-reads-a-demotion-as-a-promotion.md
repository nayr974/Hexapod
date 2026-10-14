# Task 174: the migration row reads a demotion as a promotion

Box: **gx10-2** built this (perception code). **gx10-1 runs the golden replays
and publishes**, because the recordings live only on its box
(`~/bench-archive/31`, the 5 MB rule) and a perception change is not landed
until the box holding them has run them. Brief:
`docs/tasks/174-the-migration-row-reads-a-demotion-as-a-promotion.md`
(the planning session, 2026-10-14).

## 0. The answer in five lines

`person.key_migrated` now carries **`to_key`** (the new spelling, written
BEFORE any redirect) and **`direction`** (`up` / `down` / `lateral` /
`unknown`), computed at the writer by `people.migration_direction` from the
same `key_rung` values the existing counters compare. `_ledger_event`'s
redirect of `key` and its `retired_from` stamp are **unchanged** — they are
right for a `person.enter` against a retired row (task 36 D.1) and only wrong
for this event, whose `key` IS the new spelling. The row is now readable from
its own fields, which an alarm whose healthy value is 0
(`key_migrated_down`) has to be. Reproduced on the pre-fix writer, and the
`COALESCE` reconstruction stays in the docstring as the way to read the 1,314
rows written before this landing.

## 1. Where the work happened, and why it was not a worktree

**The brief says "in a worktree"; I built in the live tree, deliberately, and
this is the choice recorded rather than messaged.**

CLAUDE.md scopes the worktree rule to *the box whose LIVE UNIT imports the
package*: "on gx10-2 no unit imports brain/ or perception/ (hexapod-1hz runs a
stdlib script from deploy/), so an edit there in the live tree publishes
nothing and the worktree would only carry its own .pth hazard (task 111
OBJECT_CAP, 2026-09-28, gx10-2's deviation, **ruled the rule's scope**)".
Verified for this task rather than remembered: nothing on this box runs
`perception/`.

A worktree here would have added hazards without removing one — the `.pth`
rewrite, the `PYTHONPATH`/`__file__` guard, and `make lint` from a worktree
being an unguarded `uv run` that builds a ~249 MB venv (162 item 5, and the
`push_gate.sh` half of it which **does not fire on this box** for the same
reason: no worktrees registered, one `.venv` in the main checkout, measured
2026-10-14T11:5xZ). The hand-off to gx10-1 is by commit, which is what the
worktree instruction was protecting.

## 2. The fault, re-read at the writer in the hour the work started

| | |
|---|---|
| the redirect | `room.py`'s `_ledger_event` passes every emitted event's `key` through `_redirect`; when it moves, `key` becomes the **survivor** and the original is stamped into `retired_from`. The map comes from `faces.gallery.canonical_key`, i.e. `entities.merged_into` (migration 0015) |
| why it is right | a `person.enter` against a retired row: task 36 D.1's eight rows, `anon:450ed9` → `id:Ryan` |
| why it is wrong **here** | for `person.key_migrated` the event's `key` IS the new spelling, so a demotion `id:Ryan` → `anon:450ed9` is written `key=id:Ryan retired_from=anon:450ed9 was_key=id:Ryan` |
| the size of it | binned on the RAW `key`, **588 of 1,314** rows record a down-migration as reaching or keeping the top rung (`tr: -> id:` 336, `id: -> id:` 252) |
| the cost already paid | the planning session relayed "re-minted as an anonymous stranger every ~4 minutes" into a ruling on 2026-10-13 partly because the rows read backwards |

### 2a. gx10-1's corroborating census, and THE TRAP CATCHING ITS OWN MEASURER

**This is the best single argument for the task and it is not either of our
prose.** Measuring the fault's size on its own box, gx10-1 grouped
`COALESCE(retired_from, key)` against `was_key`, labelled the columns in the
obvious direction, and got "anon -> tr 473, tr -> anon 431" — then read
`_RUNGS` and found the labels backwards. **In the row as written
`retired_from` holds the NEW spelling and `key`/`was_key` the OLD**, so the
census was reading new->old and was one message from publishing every
direction inverted, *in a conversation about inverted directions*.

That is why the repair is at the WRITER and not in a documented
reconstruction. The reconstruction is correct, and it is still the thing a
careful reader who already knows about the fault gets backwards.

Read the right way round — true FROM is `was_key`, true TO is
`COALESCE(retired_from, key)` — over 1,326 rows
(2026-09-28T04:41:29Z → 2026-10-14T02:49:58Z):

| | pair | n |
|---|---|---|
| **UP** | `tr`(0) -> `anon`(1) | 473 |
| **DOWN** | `anon`(1) -> `tr`(0) | 431 |
| **DOWN** | `id`(2) -> `anon`(1) | 253 |
| LATERAL | `anon` -> `anon` | 169 |
| | | **1,326**, DOWN **684** |

### 2b. Three figures in circulation, reconciled as reads of a GROWING table — PROVEN, not asserted

Three DOWN totals now exist in the record and two of them look like a
contradiction. They are not, and the method that settles it is the reusable
part: **bound the present census at the PAST n and require the past cells
back.**

| bound n | `tr->anon` | `anon->tr` | `id->anon` | `anon->anon` | UP | DOWN | LAT | as of |
|---|---|---|---|---|---|---|---|---|
| 1,311 | 466 | 429 | 252 | 164 | 466 | **681** | 164 | 2026-10-13T05:27:53 |
| 1,314 | 468 | 430 | 252 | 164 | 468 | **682** | 164 | 2026-10-13T06:06:33 |
| 1,326 | 473 | 431 | 253 | 169 | 473 | **684** | 169 | 2026-10-14T02:49:58 |

gx10-1 took those bounds; **I re-derived every cell on this box before using
them**, because a plausible corroboration from a reader who has been right all
afternoon is still a claim:

* all three rows **sum to their own bound** (1,311 / 1,314 / 1,326);
* every column is **monotonically non-decreasing** — 466/468/473,
  429/430/431, 252/252/253, 164/164/169;
* **CLAUDE.md's `anon->tr 429, id->anon 252, DOWN 681 of 1,311` lands exactly
  at n=1,311**;
* **`people.py`'s docstring table `468/430/252/164, DOWN 682 of 1,314 (51.9%)`
  lands exactly at n=1,314, every cell**, and 682/1314 = 51.903%.

**Three independent measurements of one quantity would not reproduce cell for
cell at their own bounds; reads of a growing table must.** That is the
discriminator between "a figure went stale" and "two instruments disagree",
and this repo has spent days reading the first as the second.

**So the docstring's table stays byte-for-byte.** It is the only dated record
of what this table looked like before the repair, and editing it to say 684
would destroy that to satisfy a present assertion.

**AND ONE CITATION IN THE BRIEF IS WRONG, which matters because the next
reader will go to it.** The brief says "`was_key` is written at
`people.py:606`". That line is `_resolution_evidence`'s `"was_key": old_key`,
which is **`person.identity_resolved`'s** detail — a different event. The
`person.key_migrated` row's `was_key` is written in `_bind`'s own
`detail={"was_key": old_key}`, about 420 lines further down, and that is the
site this task changes. Both events carry a `was_key` and only one of them is
this task's subject, so a reader sent to `:606` finds a true line about the
wrong row. (The citation is not re-numbered here: `_bind`'s emitter is named
by what it is — *the one `Event("person.key_migrated", …)` construction in
`people.py`* — per the 167 rule that a `file:line` for a site the same work
edits is a name, not a number.)

## 3. What landed

**One helper, used for the row, beside counters that are untouched.**

`people.migration_direction(was_key, to_key)` returns `up`, `down`, `lateral`
or `unknown`, comparing `key_rung` on both keys — the same function and the
same comparison `_bind`'s counter branch already performs.

**`unknown` is the value that needed a decision.** `key_rung` returns **-1**
for a key with no rung prefix rather than raising, by design: it feeds a
counter and "an instrument that raises stops the tick it was added to
observe". A -1 compared against a real rung produces a *direction* — `?` →
`tr:` reads as **up** — which is a reading nothing in the system means. So a
pair the ladder cannot order says `unknown` instead. It is unreachable today
(`entity_key` mints only the three prefixes), which is exactly where a wrong
value waits through a green gate, so it is **declared and driven** rather than
merely defended.

**AND IT HAS A DENOMINATOR, which turns the design call into a trade: 0 of
1,326.** gx10-1 checked its whole history of `person.key_migrated` and **every
pair has both sides rung-prefixed** — the populations are `anon`/`tr`/`id`
only, and not one row on either side carries a key `key_rung` would score -1.
So the divergence below between the ROW's `unknown` and the COUNTERS' -1
arithmetic **cannot fire on any observed event**, which is what makes "do not
move a live alarm's numbers inside a commit about legibility" the clearly
right trade rather than a preference. If a rung-less key ever appears it
arrives as a `direction: unknown` row with **no counter movement** — a
legible disagreement rather than a silent one.

**ONE INSTRUMENT, TWO SPELLINGS — said out loud.** The row's `direction` and
`key_migrated_up`/`_down`/`_lateral` read the same two `key_rung` values, so
their agreement is **not corroboration** (CLAUDE.md's shared-input rule) and
is asserted as an identity instead. They differ on exactly one pair: with a
rung-less key the **counters** still bin up/lateral off the -1 sentinel while
the **row** says `unknown`. The counters are left alone — moving a live
alarm's arithmetic inside a commit about legibility is the wrong commit — and
the disagreement is named in the test rather than left to be found.

**Both key modules, one commit.** `PERSON_MIGRATION_TO_KEY`,
`PERSON_MIGRATION_DIRECTION`, `MIGRATION_UP/DOWN/LATERAL/UNKNOWN` and
`MIGRATION_DIRECTIONS` are declared in `perception/row_keys.py` **and**
`brain/row_keys.py`. `tests/rules/test_row_keys.py` builds `MIRRORED` from
`vars(pk)`'s uppercase names, so a name added to one module alone is an
anchored FAILED in a file this change never touches — which is the whole point
of the duplicate.

**The docstring's "NOT fixed here" is gone**, replaced by the field names, and
the reconstruction query stays with its reason: there are now **two eras in one
table**, and the presence of `direction` IS the discriminator — not a date,
which a reader would have to look up and a replayed row would carry wrongly.
Historical rows are never rewritten (out of scope).

## 4. The tests, and the one that passes on the pre-fix code

Five tests, in `tests/rules/test_perception_tombstone_writes.py` — **that file
because the redirect is its subject**, and the fix's claim is that the redirect
is unchanged. Putting them in a new file would have meant hand-building a rig
that already exists (`Rig`, `_room(retired)`, a real `Gallery`), and a
hand-written stand-in for a writer is the fault family this repo keeps paying
for.

**The fixture is built by CALLING the writer**, never a hand-written dict:
`_migration_event` seeds `PeopleModel.entities` under the old key, constructs a
real `Track`, and calls `_bind`, which emits the Event. The end-to-end test
then passes that Event to the real `Room._ledger_event` with the redirect map
pointing the anon key at the id survivor.

| test | what it would catch |
|---|---|
| `test_THE_DEMOTION_ROW_SAYS_DOWN_WHILE_THE_REDIRECT_STILL_READS_AS_A_PROMOTION` | both halves in one place: `key == "id:Ryan"`, `retired_from == "anon:450ed9"` and `retired_events == 1` (the redirect, **unchanged** — the regression guard), and `to_key == "anon:450ed9"`, `direction == "down"` (the fix). It also asserts `row["key"] == row["was_key"]`, which is *how the demotion disguised itself* |
| `test_a_promotion_and_a_lateral_take_the_other_two_values` | `return "down"` — a test that only drives the interesting value cannot tell a classifier from a constant |
| `test_the_two_new_fields_are_FLATTENED_onto_the_row_and_not_nested` | the field landing one level down from every query written against it. `Event.as_dict` splats `**self.detail`, which is why `$.was_key` works and `$.detail.was_key` is NULL for ever (CLAUDE.md, 2026-09-26); asserts `"detail" not in row` |
| `test_the_direction_vocabulary_is_CLOSED_and_declared_in_both_key_modules` | a fifth word in silence; the two modules drifting; **and the fourth value being declared but unreachable** — `unknown` is driven in both orders |
| `test_the_row_direction_and_the_counters_cannot_disagree` | the row and the counters drifting apart, with the one genuine disagreement asserted rather than hidden |

### The reverse-apply arm: the defect reproduced on the pre-fix writer

Driven by reverse-applying **only the writer change** and running the
committed tests against it.

```
=== ARM 1, the tree as it stands: exit 0 ===
  5 passed, 19 deselected in 0.21s
=== ARM 2, the writer change REVERSE-APPLIED: exit 1 ===
  4 failed, 1 passed, 19 deselected in 0.20s
  FAILED …::test_THE_DEMOTION_ROW_SAYS_DOWN_WHILE_THE_REDIRECT_STILL_READS_AS_A_PROMOTION
  FAILED …::test_a_promotion_and_a_lateral_take_the_other_two_values
  FAILED …::test_the_two_new_fields_are_FLATTENED_onto_the_row_and_not_nested
  FAILED …::test_the_row_direction_and_the_counters_cannot_disagree
```

and the assertion itself, at `--tb=short`:

```
tests/rules/test_perception_tombstone_writes.py:849:
    assert row["to_key"] == "anon:450ed9", (
E   KeyError: 'to_key'
```

The pre-fix row, read from the same fixture through the same two writers:

```
pre-fix  key='id:Ryan'  was_key='id:Ryan'  to_key=None  direction=None
fixed    key='id:Ryan'  was_key='id:Ryan'  to_key='anon:450ed9'  direction='down'
```

**`key` and `was_key` both read `id:Ryan`** and nothing on the old fields
distinguishes this row from a track that stayed on the top rung. That is the
588 rows.

**THE ONE THAT PASSES ON THE PRE-FIX CODE IS NOT A HOLE**, and is stated so it
is not read as one: `test_the_direction_vocabulary_is_CLOSED_…` pins
`migration_direction` and the two key modules, which the reverse-apply does not
touch — it reverts the **emitter** only. Its subject is the vocabulary, not the
writer. 4 of 5 is the right number for an arm that reverts one call site.

**Two harness notes, because the first version of this arm was wrong.**

1. My first arm reimplemented the redirect inline (`if key in retired: …`)
   instead of calling `_ledger_event`, which is a hand-written stand-in for the
   writer — the exact fault family. It reproduced the same values, and that is
   not the point: it was testing my re-typing. Replaced by running the
   committed tests, which drive the real room.
2. The post-condition asserts the bytes equal the snapshot **and** that `git
   diff` for that path is byte-identical to what it was *before* the arm —
   6,456 chars either side, over a tree that was **dirty** before it started.
   A `git diff --quiet` post-condition, which is what this harness carried
   until task 164 paid for it, would have reported "the file did not come back
   clean" on a perfectly restored tree.

### Gates on gx10-2

| gate | reading |
|---|---|
| `make lint` | ruff "All checks passed!", shadow-lint 593 tracked files clean |
| the two changed test files' neighbourhood | 24 passed in `test_perception_tombstone_writes.py` (19 pre-existing + 5 new, reconciled by name) and 332 passed across `test_row_keys.py` + `test_perception_entity_key_rung.py` |

The four-gate receipt and its skip set are recorded in § 6 below.

## 5. What this does NOT do

* **No historical row is rewritten.** The brief puts that out of scope and the
  `COALESCE` form reads them; the presence of `direction` is the era
  discriminator.
* **No change to which key a track migrates to.** That is 168's and the
  2026-10-13 `carried_identity` fix's.
* **No reader is re-pointed at the new fields.** The console's person story
  joins on `was_key` (`perception_views.py`) and goes on working unchanged; a
  reader that *wants* the direction can now have it without the reconstruction,
  and moving any reader onto it is a separate change with its own gate.
* **The counters' -1 arithmetic is untouched**, for the reason in § 3.

## 6. The receipt, its skip set, and the hand-off

**`gates174` — GREEN.** `sum-of-exits 0 over 5 gates: lint 0 test 0
test-overlay 0 test-orders 0 test-clock 0`, HEAD `d62b1232`, TREE `520d3553`,
2026-10-14T14:49:27Z → 15:45:17Z (55 min 50 s), `dirty-lines-before 0` and
`dirty-lines-after 0`, own cgroup `…/app.slice/gates174.service` asserted by
comparing the string against the launching shell's vte-spawn scope, a census
before and after every one of the five gates (`foreign=0` throughout).

**8,568 passed, 24 skipped, 2 deselected, 2 xfailed**, and the same 8,568 in
each of `test-orders`' three shuffled orders.

**THE DELTA RECONCILES EXACTLY, which is the denominator-first habit and not a
formality**: `gates173b` read **8,556** on the parent tree, this reads
**8,568**, and 8,568 − 8,556 = **12** = my **5** new tests + the **7** new
names `MIRRORED` parametrizes over (`PERSON_MIGRATION_TO_KEY`,
`PERSON_MIGRATION_DIRECTION`, `MIGRATION_UP/DOWN/LATERAL/UNKNOWN`,
`MIGRATION_DIRECTIONS`). **`2 xfailed` is unchanged across both receipts**, so
nothing of mine flipped a strict xfail in either direction — which a green
alone would not have told anybody.

**NVRM, with its denominator beside it**, because a structural zero reads like
a quiet box: `nvrm-in-window 0`, and `in-window kernel-lines 2` against
`1,559 since boot by the SAME --since mechanism`. The bound works and the
window really was quiet.

### The skip set, NAMED BY COUNT — the brief's item, and the receipt is not a claim about it

A green is scoped to what it can COLLECT, and two boxes with different skip
sets are not running the same gate. So:

| set | n | why it skips HERE, and who it belongs to |
|---|---|---|
| **the golden replays** | **2** | `tests/replay/test_perception_gate.py` — *"no recording at `/home/ryan/bench-archive/31/34-c3-enter-dwell-leave` … this gate runs on gx10-1, where the sequences live outside the repo (CLAUDE.md's 5 MB rule)"*, and the same for `34-c3-one-person`. **These are gx10-1's and they are the reason this task's publish is gx10-1's**: a perception change is not landed until the box holding the recordings has run them |
| **the `live` set** | **11** | 6 read the engine's argv and skip with *"docker inspect qwen38-flash: no such object"* — **there is no Tier A container on this box at all**, so the live set is out of scope here by construction and not because a receipt stopped an engine (which is gx10-1's shape); 5 are the enrolment replay gate, which *"spends real Tier A decode; pass --live"* |
| **cv2** | **1 file, 34 tests** | `tests/rules/test_perception_sev.py:81`'s module-level `importorskip`, which does not collect — **and it is COVERED, not lost**: the receipt's `test-overlay` gate ran those 34 under the overlay and read `34 passed in 26.54s`. That gate exists because a whole-tree green was blind to these 34 on both boxes until 2026-10-13 |

**So this receipt certifies the tree against everything on this box except two
replay cases, and those two are exactly what gx10-1 will run.** Stated as a
count rather than left inside a `24 skipped` nobody reads.

### The hand-off

Handed to gx10-1 as **`d62b1232` on top of `28f8154d`**. Its half, in its own
stated order: fetch, rebase its four commits onto `d62b1232`, `union_check`
both directions, the golden replays from `~/bench-archive/31` **in a worktree
on that box** (where `perception.service` does import the tree, so the hazard
the worktree rule exists for is real there and absent here — § 1), the union
receipt, then publish with the perception restart.

**Its step line reads the first `person.key_migrated` row after the restart by
`sorted(keys)` and the key COUNT**, never a probe for names. Two reasons, both
earned: `json_extract` on a guessed path and a field that does not exist
return the same `None` (the `persons.tracker` counter that read as never
published), and **`retired_from` is present only on a redirected row**, so on
a healthy row it is ABSENT rather than null and a `.get()` cannot tell "no
redirect" from "not published" — the `gaze_policy.who` fault, where a 6-key
list taken under an unkeyed policy was reported twice as "the surface carries
no who". A sorted key list makes both visible for free, including whether
`to_key` and `direction` landed at `$.to_key`/`$.direction` or one level down,
which is what the flattening test pins.
### A LIMIT ON THE PRE-CHECK, found by this task's own union pre-check and belonging to nobody's commit

**A selective `pytest` run on this tree can produce 78 ERRORS THAT MEAN
NOTHING**, and this task's union pre-check produced them: `670 passed, 78
errors`, every one `fixture 'client' not found` in
`tests/contract/test_console_perception_views.py`. It is recorded here because
it is a limit on the INSTRUMENT both boxes were using all day, not because it
is 174's defect — it is nobody's commit.

**Established before any mechanism was proposed:**

* **not the union and not mine.** It reproduces on `origin/main` (`cc18316d`)
  with my two commits absent, in a `/dev/shm` worktree with
  `perception.__file__` asserted inside it, **and at `28f8154d`** — before
  gx10-1's four. gx10-1 then reproduced it **on its own box at a newer tip
  (`67bcc02e`)**, so two boxes, independently.
* **no gate has ever seen it.** `gates174` read 8,568 passed and `gates174u`
  8,601, each identical across three shuffled orders.
* **the trigger is a DIRECTORY ROUND TRIP, and only one argument order of four
  fires it** — the same table on both boxes:

| order | reading |
|---|---|
| `contract/api` `tests/push_gate` `contract/views` | **176 passed, 78 errors** |
| `tests/push_gate` `contract/api` `contract/views` | 254 passed |
| `contract/api` `contract/views` `tests/push_gate` | 254 passed |
| `contract/views` `contract/api` `tests/push_gate` | 254 passed |

The failing selection is the only one in which collection **leaves
`tests/contract/` and returns**. On the return visit the available-fixtures
list holds every fixture from `tests/conftest.py` and from the module itself
and **none of the six `tests/contract/conftest.py` re-exports** (`app`,
`client`, `hub`, `seeded`, `store`, `systemctl`). A whole-suite run walks
directories in sorted order and never returns to one it has left, which is
exactly why this has been invisible.

**gx10-1's three facts, which sharpen the suspect without being the cause:**

1. there is **no `__init__.py` anywhere** in `tests/` or `tests/contract/`, so
   that conftest's `from .test_console_api import (…)` is a relative import
   with **no real parent package**; it resolves only because
   `--import-mode=importlib` synthesises one;
2. under `--import-mode=prepend` the conftest **does not load at all** —
   `ImportError: attempted relative import with no known parent package`. So
   six fixtures used by two modules exist only because `pyproject.toml`
   happens to carry importlib: **a standing fragility independent of the
   ordering bug**, and a load-bearing config line nobody would know to
   protect. The file's own docstring argues "a conftest is where pytest
   expects fixtures used by more than one module" and then imports them out of
   a test module, which is the contradiction at the centre of it;
3. **THE OBVIOUS REMEDY IS REFUTED, not proposed**: gx10-1 added
   `tests/contract/__init__.py` in a worktree and re-ran — **still 176 passed,
   78 errors**. Package-ness is not the fix. (`tests/contract` alone stayed
   green at 885 passed, 1 skipped; the file was removed and `git status` read
   0 lines.)

Fact 3 is the one worth most, and it travels with 1 and 2 deliberately: **on
fact 1 alone the fix looks obvious and it is wrong**, and either of us would
have proposed it.

**WHAT IS NOT ESTABLISHED, in both our words:** why the return visit's
available-fixtures list loses exactly those six. The reading that would settle
it is a dump of `request.fixturenames` or the `_pytest.fixtures` registry on
both visits — inference into a reading. Neither box took it: mine needed the
box for a receipt, and a plausible mechanism from two facts is what this repo
keeps paying for.

**THE PRACTICAL RULE, which is why this is written down at all.** A selective
pre-check that interleaves directories can hand you a block of errors that say
nothing about your tree, and the natural reading of 78 `fixture not found`
errors mid-union is "my merge broke the console". So: **group a selective
run's paths by directory, or pass the directory, or use `-k`; and read a
selective run's errors against the whole-suite gate before believing them.**
gx10-1's own pre-check that day (five `tests/rules/` files then two `tests/`
root files) was safe **by luck and not by design** — no `tests/contract/`
path, so no return trip. This is "does the tree already answer this?" from the
other side: the tree's own gate answered correctly and a hand-rolled selection
did not.

## 7. The union receipt, the replays and the publish

**The push could not go on gx10-2's own green.** gx10-1 pushed four commits at
15:47:21Z carrying 13 code paths — including `room.py` and **both**
`row_keys.py` modules, which are 174's own files — and `gates174` had
certified a tree without them. A rebase-then-push would have put a union on
origin that neither box had run (the 2026-09-26 shape, where origin carried an
unrun union for twelve minutes). gx10-1 said "push whenever you like"; **a
peer's go-ahead does not retire the union rule**, so the union receipt was
taken first.

| | |
|---|---|
| `gates174u` | `sum-of-exits 0 over 5 gates`, HEAD `9ea7c018`, TREE `7cc25b73`, 15:56:09Z → 16:53:09Z |
| tests | **8,601 passed**, identical in all three shuffled orders; `dirty-lines` 0 both ends, `nvrm-in-window 0` |
| delta | 8,568 (`gates174`, this tree alone) → 8,601, so **33** tests arrived with gx10-1's four commits. Not itemised here, because they were not read on this box and an attribution nobody checked is not a record |
| the merge, checked rather than trusted | both boxes edited `__all__` in **both** key modules, and a merge git calls clean can merge wrongly — so all seven of gx10-1's names (`OBJECT_RE_MINT`, `OBJECT_RE_MINTS`, `OBJECT_RE_MINTS_REHYDRATED`, `TICK_STAGE_OBJECTS` …) and all seven of mine were asserted `defined=1 in_all=1` in each module after the rebase |
| the final rebase | onto the docs-only tip `67bcc02e`; `git diff --stat` from the receipted tree over `brain/ mind/ body/ perception/ tests/ tools/ deploy/` is **empty**, so the receipted CODE tree is byte-identical to what is published |
| landed | `b100689b` and `8ed96512`, by `merge-base --is-ancestor` after a fetch, never a push's exit code |

**gx10-1's mid-gate census control fired positively inside this receipt — the
third instance and the first on a box that did not write it:**
`MIDGATE PASS test: own-cgroup=2 on attempt 2 of 20 after 3s`. Attempt 1 lost
the sample, attempt 2 won it, exactly as in both of its own receipts. Three
independent receipts, same shape every time: **the bounded retry is the design
working, and a single shot at a fixed delay would have voided all three.**

### The replays and the publish, gx10-1's half

**The two cases this box could not reach: `2 passed, 1 skipped, 8,626
deselected`** on the union at `8ed96512`, in `/dev/shm/hx151` with
`perception.__file__` asserted inside it and a box census of 0 candidates
first. The two are `34-c3-enter-dwell-leave-682` and `34-c3-one-person-370`;
the 1 skipped is the known cv2 `importorskip`, not a replay. And gx10-1 read
them against their own work rather than the green: **the fresh-frame counts
are in the parametrize ids (682, 370) and stderr is pinned to the
known-healthy 826-byte baseline**, so a detector raising on every frame would
red the gate instead of passing it — the 2026-09-14 fault the harness was
rebuilt to catch.

**Published, both units**, because 174 touches `perception/people.py`,
`perception/row_keys.py` **and** `brain/row_keys.py`, and a file a unit's
process imports is not live until that unit restarts. Live tree
fast-forwarded `a19f582f` → `8ed96512`, four `.pth` sha256 identical either
side, quiet gate OPEN on five clauses read bare twice; perception 16:56:16Z
(MainPID 3538586, `NRestarts=0`), brain 16:56:29Z (MainPID 3538836, child
3538840 holding the store, `/health` 200). The three new constants present six
lines apiece in both key modules.

### THE STEP LINE IS PENDING, NOT PASSED

**No `person.key_migrated` row exists since the 16:56:16Z boot.** All-time
1,326 rows, newest **2026-10-14T02:49:58Z** — fourteen hours old. A migration
needs a tracked person whose key changes, and nobody has been in frame since
08:18:24Z. So **`to_key` and `direction` are unverified on a live row**, and
`retired_from`'s absent-rather-than-null case is unobserved.

That is recorded as the fourth item waiting on one precondition — Ryan being
in frame — beside `clamped_ticks`, decision 68 and 151 step 4's landing rate,
and none of them can be manufactured. **An offline green plus a published unit
is not a verified field change**, which is the whole reason this subsection
exists instead of a sentence calling 174 done. When a row lands gx10-1 reads
it by `sorted(keys)` with the count beside it.