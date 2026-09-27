# Results 111 (gx10-2's build records for the Phase 5 closure)

**TWO FILES ARE CALLED "results 111", and the task brief names neither.** The
other one is `docs/results/111-phase-5-carried-items.md`, the long one: gx10-1's
work, with §0 the state of the whole question for a reader arriving cold, §1-§5
the carried lists, §6 Part A's summary, §7 Part D's closes, then B.3, the empty
final, D.6's read, D.7 and D.4's request id -- and
`docs/tasks/111-phase-5-closure.md:160` says Part D's draft "lands as results 111
section 7" without saying which file, which is what cost the confusion. This file
holds three build records only: D.1 built, D.6 built, and the `tr:` -> `anon:`
edge.

## D.1 built: the body-frame bearing on an object row (2026-09-26, gx10-2)

The write-side fill. `[LOOK:<object>]` aims wrong by exactly the current head
yaw because the bearing it is given is camera-relative and the body's reader
treats it as absolute; D.6 is look.py reading a compensated angle, and this is
the angle for it to read.

**Why it is write-side and not arithmetic at the brain's call site.** The brain
has today's head yaw at best, and the bearing it would be compensating may have
been taken at another head yaw entirely: an object answer with `located: false`
is an answer from MEMORY, and all 29,861 object rows are in that state. Adding
today's yaw to a bearing recorded during another pan swaps one silent frame
error for another. At the tick, both numbers are in hand. And `state.body_pose`
is one replaced row with no history, so nothing can ask afterwards what the head
was doing when a bearing was taken -- which is why the pose used is written down
beside the angle rather than looked up.

**The four columns** (migration 0017), mirroring `room.py`'s roster entry so one
geometry has one spelling: `body_yaw_deg` (the bearing through the head pose,
positive LEFT), `yaw_frame` (`body` with a pose, `head_camera` without -- what a
consumer READS to know which angle it has), `head_yaw_deg` (the pose used) and
`pose_age_s` (how old it was). `yaw` and `frame` keep their meaning and their
values for ever, so no existing reader moves on the day a pose first arrives --
including the Pi's parser, whose 60-degree envelope is read against the
camera-relative `yaw_deg` this repo does not own.

**`_mark_of` stays on the camera frame, deliberately.** The compensated angle
moves whenever the head moves, so keying the change test on it would rewrite
every admitted object on every pan. Driven rather than inspected: the head sweeps
40 degrees over a stationary lamp and the write count does not move.

### The migration's dry run

0017 rebuilds `entities` (0015's reason: a fresh database is built from
`schema.sql`, so `ADD COLUMN` would fail on it for want of `IF NOT EXISTS`).

**Correctness**, on a populated pre-0017 table -- 19 columns, `applied_version`
16, one object row with a bearing and one retired person row with both
retirement columns set:

    before  19 columns, applied_version 16
    after   23 columns, schema_version 17
            obj:shelf   yaw 0.4321  frame head_camera   -> all four NULL
            anon:dead   merged_into id:Ryan, retired_reason phantom_bank_2026-09-13
            indices     entities_kind, entities_face_person, sqlite_autoindex_entities_1
            CHECK       'body' accepted, 'head_camera' accepted, 'map' REFUSED

Every value carried, the tombstone intact, both indices recreated.

**The first run of that check proved nothing and said it had passed.** I rolled
the table back to 19 columns and set `state.schema_version` to 16, and the
runner correctly did nothing -- `applied_version` reads `schema_migrations`, not
`state.schema_version`, and the database had been CREATED at 17 so 0017 was
already recorded as applied. The reported version came back 17 with the table
still at 19 columns. The rollback now deletes the row from `schema_migrations`
as well, which is what made the run above a test.

**Cost**, on a synthetic table the size of the live one (29,861 object rows and
500 person rows, on a temp store -- gx10-1 owns the live database and nothing
here touched it):

    before  30,361 rows, 5.9 MiB
    0017 + open   58 ms      version 17, 11.9 MiB
    rows carried  30,361 (all of them), four columns NULL on all 30,361

58 ms, once, at the first open after the pull. The file roughly doubles because
a table rebuild writes a second copy before dropping the first; that is the
rebuild's working set and not permanent growth.

### Seen to fail first

Three mutants of the implementation, against the five new tests:

    the pre-D.1 row (no compensation)  -> 4 tests red, at head yaw 0, +30 AND -30
    the axis mirrored (+ for -)        -> 3 tests red, at all three angles
    yaw_frame always says `body`       -> 4 tests red, including the no-pose case

**Head yaw 0 is not a sufficient case on its own and is tested anyway**: it is
the one angle at which a missing compensation and a correct one agree on the
number, so it is the case that catches a mirrored axis only through
`yaw_frame`. +30 and -30 are the ones that catch the arithmetic, and both signs
are tested because a mirrored axis passes every test that only ever looks one
way.

### Mutation audit

Twelve mutants, **0 holes, 0 broken**: no compensation; the axis mirrored; the
head yaw dropped from the sum; `yaw_frame` always `body`; `yaw_frame` always the
camera; the pose not recorded; the camera bearing overwritten by the compensated
one; the change test fed the compensated angle; the room fold left in the camera
frame; the brain RECOMPUTING instead of reading the row; the brain inventing a
frame the row does not claim; the ACL not admitting the new columns.

The eighth scored a false hole on its first run: the mutant appended a
module-level constant and so keyed the mark on a number that never moved -- a
mutant that does not do the thing it is named for reports a gap that is not
there. Rewritten to mutate the CALL SITE, which is where the real mistake would
live, and caught.

**Two tests of mine were wrong before they were right**, and both would have
passed while testing nothing:

* `_admitted_row` built a `PoseReader` and never ticked it. `PoseReader` is a
  stage; `latest()` returns what it last READ, and `tick.py` has it in the stage
  list ahead of everything that asks it. The test was exercising the no-pose
  path while believing it exercised the other one.
* the pan test counted entity writes across a 40-degree sweep and saw two --
  which were the **5 s heartbeat**, a correct rewrite, not a pan-driven one.
  `heartbeat_s` is now put out of reach for that test: what is under test is
  whether the head moving writes a row, and nothing else may be able to write
  one while it is asked.

### The answer grew by four, and a frozen set caught it

`test_with_the_flag_off_an_object_answer_is_task_34s_document_exactly` holds the
object answer's key set frozen, under the rule that **no field may come and go**
with the persons flag. It went red on the four new keys, which is the test doing
its job.

Task 36 C.2's `located` is the precedent for widening it: served in BOTH states,
added to the frozen set, written into the contract. The four follow it -- and
that surfaced the thing that mattered more. They were on the OBJECT answer only,
and the person answer would have carried a different shape for the same
question, which is how one of them ends up compensated and the other not. The
person branch now serves them too, off the roster, which has carried
`yaw_deg`/`yaw_frame`/`head_yaw_deg`/`pose_age_s` since task 38 E.2. **`look.py`
reads one shape for a person and for an object**, which is exactly what D.6
needs from this.

`row_keys_lint` then caught the next layer: three of those names are the
roster's own keys and `brain/row_keys.py` already declares them. They are used
under their constants now. `body_yaw_deg` deliberately is NOT `ROSTER_YAW_DEG`:
this answer already has a `yaw_deg`, the camera-relative command angle, so the
compensated one needs a name of its own here and it says which frame it is in.

### Six contract-keepers went red, and every one of them was right

The targeted runs were green and the whole-tree gate was not. Six tests hold
declarations against the code that is supposed to match them, and adding four
columns moved the code under all six:

1. `test_with_the_flag_off_an_object_answer_is_task_34s_document_exactly` and
   its `on` twin -- the object answer's key set is FROZEN, under the rule that
   no field comes and goes with the persons flag. Task 36 C.2's `located` is the
   precedent for widening it, and this followed it. **The more important finding
   came out of fixing it**, above: the four were on the object answer only.
2. `test_migration_0011_a_fresh_database_and_a_migrated_one_are_the_same_shape`
   and its row-preserving twin. `_v10_schema()` reconstructs version 10 by
   patching today's `schema.sql`, and it cut from 0011's comment to the end of
   `retired_reason TEXT\n` -- which is no longer the last column, and no longer
   has that spelling, because 0017's four follow it and it now ends in a comma.
   The patch's own assertions are what caught it; the block is one contiguous
   run from 0011 to 0017 and the slice says so now.
3. `test_the_writer_writes_exactly_what_is_declared[room_objects]` --
   `brain/row_keys.py` declares what each writer writes and asserts EQUALITY,
   not containment, "because containment catches the writer that stops writing
   a key and misses the writer that starts writing one". It caught five,
   including `frame`, which the object fold had not been writing at all and
   needs now that the row carries two angles.
4. `test_the_two_keys_modules_agree` -- there are two `row_keys.py`, the brain's
   and perception's, and they are asserted identical. Declaring in one is
   declaring in neither.
5. `test_the_rule_table_is_the_one_the_contract_names` -- the ACL's column
   ceiling, transcribed into the test so that widening it is a decision rather
   than a diff.

None of these is a defect in D.1. All six are the repo refusing to let four
columns arrive without being written down in the five places that are supposed
to know about them, which is what they are for.

### What gx10-1 has to do

A pull, then **a brain restart** (0017 applies at the first open; `state
.schema_version` should read 17 and `schema_migrations` carry a row for it) and
**a perception restart** (the writer). Order does not matter: a brain on 17 with
old perception writes rows with four NULLs and `yaw_frame` reading `head_camera`,
which is the truth about them, and a perception writing the four into a brain
still on 16 is refused by the column check, not accepted silently. Nothing on the
robot changes behaviour from this landing: `look.py` is untouched, and it is D.6
that reads the new angle.

## D.6 built: the look aimed in the frame the row names (2026-09-26, gx10-2)

`look.py` reads the compensated angle when `yaw_frame` says `body`, and falls
through to exactly today's behaviour when it says `head_camera`. **`yaw_frame`
is what decides, not the presence of a number**: reading `body_yaw_deg` because
it happens to be non-null would be the same defect with a different number in
it. No arithmetic at the call site -- the one subtraction stays in `room.py`,
where the bearing and the pose are in hand at the same instant.

**Falling through rather than refusing** is planning's ruling and the right one:
every object row in the store reads `head_camera` until perception has run
against a body reporting a pose, so refusing would turn the one look that
resolves every eleven days (gx10-1: 384 `look_at:` lines, 383 resolved to
nothing, 1 frame emitted) into none.

**The frame is on the log line** -- `look_at: 'shelf' -> 2.2 deg in body (head
30.0, pose age 0.04)` -- so the first `[LOOK:` turns after a pose arrives are
readable from the log alone, without going to the store to find out which branch
answered.

### Seen to fail first, and one thing behaviour cannot see

Five mutants, **0 holes, 0 broken**:

    pre-D.6: the camera angle sent as absolute (today's defect)  -> 4 red
    the NUMBER decides instead of the frame                      -> 1 red
    head_camera REFUSES instead of falling through               -> 10 red
    arithmetic at the call site                                  -> 1 red
    the frame left off the log line                              -> 1 red

Head yaw 0 is tested and is **not sufficient on its own**: it is the one angle
at which the camera frame and the body frame agree on the number, so it catches
the defect only through `yaw_frame`. +30 and -30 are the ones that catch the
angle, and both signs are tested because a mirrored axis passes every test that
only ever looks one way.

**The fourth mutant scored a hole on the first run, and it was not a gap in the
tests.** A re-derivation at the call site from the answer's OWN `head_yaw_deg`
and `azimuth_rad` produces exactly the number the row already carries -- they
were written from one instant -- so it is not a behavioural difference at all
and no driven test can see it. What is wrong with it is the SECOND SPELLING:
two copies of one geometry is how an axis ends up mirrored in one place and not
the other, which is the fault D.6 exists to fix. It is asserted over the source
instead (`look_at_for` parses to no `math.`, no `degrees`/`radians`/`atan2`, and
no reach for `azimuth_rad`), and the test says in its own docstring that this is
a weaker guarantee than a driven one.

The byte-for-byte fall-through is asserted by rebuilding the frame with
`v2.build_look_at` from the route's own `yaw_deg` and comparing whole frames,
not fields.

### D.6's premise CORRECTED by gx10-1's landing (2026-09-26 14:04Z)

I wrote, in D.6's commit message and in the section above, that "every object
row in the store reads `head_camera` until perception has run against a body
reporting a pose". **That is refuted.** gx10-1's read after the D.1 landing: the
first `entities` rows the new perception child wrote carry `yaw_frame body` with
all four columns filled and `pose_age_s` 66 to 171 ms, and `state.body_pose` is
rewritten continuously (`pose_seq` 954). The Pi publishes pose. **The no-pose
path is the fallback, not the state.**

What that changes, and what it does not:

* **The code is right either way**, because the frame decides and not the
  presence of a number. That is the whole reason it was built to read
  `yaw_frame` rather than to test for a null.
* **D.6 is a live behaviour change on landing, not a latent one.** Every look
  that resolves will be aimed in the body frame from the moment it lands, where
  before it was aimed in the camera frame and called absolute. That is the fix,
  and it is worth saying plainly that it takes effect immediately rather than
  waiting for a pose that has been arriving all along.
* **It will not be VISIBLE yet**, which is gx10-1's own honest limit: the head
  sits at about zero (`head_yaw_deg` −0.04), the one attitude at which the two
  frames agree, so the correction is currently near-nil. A non-trivial
  correction needs a row written while the head is panned, and the head is not
  to be moved to manufacture one.
* **The log line is now the thing to read.** It carries the frame precisely so
  the first `[LOOK:` turns after this lands say which branch answered without a
  trip to the store -- and with the pose live, the expected reading is `in body`.

My claim came from gx10-1's own earlier figure -- all 29,861 object rows at
`located 0` and `frame head_camera` -- which is true of rows written BEFORE 0017
and says nothing about what perception writes after it. A statement about the
rows in the store is not a statement about the writer, which is this task's own
recurring lesson arriving one more time.

## The `tr:` -> `anon:` edge recorded (2026-09-26, gx10-2)

rules 5 keys a person `id:<name>` else `anon:<pid>` else `tr:<track_id>`, and a
row MIGRATES up that ladder rather than being reborn. Only the top rung left a
trace: `was_key` on `person.identity_resolved`, 426 rows on gx10-1. The rung
below it left none, so **86 `tr:` episodes could not be joined to the `anon:`
rows they became**, and 136 `tr:` rows sit with a NULL pid that did in fact
resolve.

One field, `was_key`, in the same spelling as the rung above, emitted at
`people.py`'s migration -- the only moment both keys exist, because the old key
is popped from the model in the next statement.

**It is its own event and not `person.identity_resolved`, and that is the whole
of the design decision.** Two reasons, the second the deciding one:

1. No identity was resolved. The person is still a stranger; what changed is
   that the stranger now has a pid.
2. `person.identity_resolved` is one of `people.ROOM_EVENT_TYPES` -- the four
   the room renderer puts in ROOM.md. Reusing it would have put "identity
   resolved" lines in ROOM.md about strangers, **changing what the robot is
   told about its own room as a side effect of adding an audit field.** That is
   a behaviour change smuggled in under a bookkeeping one, and it is the
   failure mode this task keeps finding in other places.

So `person.key_migrated` is declared in both `row_keys` modules, is **not** in
`ROOM_EVENT_TYPES`, and **is** in the console's `ROOM_EVENTS` -- because the
person page's story joins on `key` OR `was_key` and needs to see across the
rung, while ROOM.md does not need a line saying a stranger's track id became a
stranger's pid.

### Seen to fail first

Five mutants against the four tests, **0 holes, 0 broken**:

    the rung records nothing (the state before this)      -> 1 red
    `was_key` carries the NEW key, not the one it came from -> 1 red
    the edge reuses `person.identity_resolved`            -> 2 red
    the edge is put in ROOM_EVENT_TYPES and reaches ROOM.md -> 2 red
    the edge fires on the `anon:` -> `id:` rung as well    -> 1 red

and, on the console side, dropping `PERSON_KEY_MIGRATED` from `ROOM_EVENTS`
turns the join test red -- which is the assertion that this is worth writing
down at all, rather than a row nobody reads.

The fourth mutant is the one I care about: a test that only checked "the edge
is recorded" would have passed it, and the robot's own room text would have
changed.
