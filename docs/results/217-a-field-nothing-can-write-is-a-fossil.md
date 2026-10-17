# Results 217: a field nothing can write is a fossil

Box: gx10-2 (the code). gx10-1 publishes and reads `/health.mind` before and
after. Brief: `docs/tasks/217-a-field-nothing-can-write-is-a-fossil.md`.
Serves **`docs/architecture/personality.md` section 11** (the console is an
observatory: a surface that asserts something false about right now is worse
than one that is silent) and **section 14**'s rule that a faculty is never
superseded without its row saying so.

Landed on origin as `1f3d56a9` (code and test) and this file. Audit row moved:
**4.1**, which carries the superseded appraise/propose chain; section 14's
`Dated` line re-dated in the same push.

---

## 1. The finding in one line

The brief asked for one fossil and the census found **three**, and the third
is not a stale value at all — it is a permanently empty one that asserts the
same false sentence about now.

| `/health.mind` field | `state` row | writers | the job they run under | verdict |
| --- | --- | --- | --- | --- |
| `last_tick` | `mind.loop` | `_write_loop_state`, 4 sites (`loop.py:649`, `:662`, `:711`, `:748`) | `tick_appraise` = `mind_appraise` | **FOSSIL**, removed |
| `last_appraisal` | `mind.appraisal` | `route_effects.record_appraisal:580`, reached from `loop.py:700` and `:737` | `tick_appraise` = `mind_appraise` | **FOSSIL**, removed |
| `proposals.pending` | the spool (`mind.proposal.<row>`) | `deliver.spool:569` from `loop.py:837`; cleared by `deliver.clear` on live paths | `run_propose` = `mind_propose` (an orphan `superseded_jobs()` removes) | **RETIRED**, see 2.3 |
| `need_lane` | `mind.need_lane` | `residents.need_lane:569` from `tick_residents:560`; `mark_lane_acted:581` from `route_effects.apply:524` ← `tick_appraise:728` | `mind_residents` **and** `mind_appraise` | LIVE (mixed) |
| `presence_wakes.last_id`, `.at` | `mind.presence_wakes` | `presence.save_cursor:864` from `loop.py:976`, `:1039`, `:1135` | `tick_presence` = `mind_presence` | LIVE |
| `reflective.last`, `.last_attempt`, `.error` | `mind.reflective` | 3 sites in `mind/residents.py` | the reflective jobs | LIVE |
| `reflective.unheard` | `mind.writeback` | `record_reflective_fire:739` (loom), `writeback_drain:910` (`mind_writeback`) | the reflective jobs | LIVE |

Everything else `/health.mind` publishes is an in-process counter, a config
field, or `hold.health()` / `jobs` / `counters`, none of which reads a `state`
row. `/health`'s other blocks (`social`, `nightly`, `events`, `integrations`)
contain no `read_state` call on the published path: `MomentTask.describe()` is
in-process, and the only `/health` readers in the tree that touch the `state`
table are `MindLoop.health` and `ReflectiveJobs.health`.

### 1.1 `last_appraisal` is a fossil too, and the brief says it is not

The brief's "what is known" names `last_appraisal` as the contrast case —
"unlike `last_appraisal` (which self-heals when the appraiser runs)". It does
not self-heal on a box with `BRAIN_SOCIAL_MOMENT=1`, because the appraiser
**cannot run**: `record_appraisal` is the row's only writer, both of its call
sites are inside `tick_appraise`, and that job is removed. The field ages
visibly (`age_s` is computed against `now`), which makes it worse than a
frozen stamp: it reads as a live instrument reporting an old event.

CLAUDE.md already carries the live symptom — `/health.mind.last_appraisal`
published `appraiser unreachable` for 4.42 days after the engine returned —
and attributes it to the appraiser's presence skip never reaching the model in
an empty house. That mechanism is real and is one cause. **A deregistered
writer is a second cause, and it is the one that cannot be waited out.** The
entry is left for the planning session to amend, with this file cited.

### 1.2 The rows with no writer — CORRECTED, and four of the nine had live writers

**THE FIRST VERSION OF THIS SECTION WAS WRONG ABOUT FOUR OF ITS NINE ROWS, AND
THE EVIDENCE WAS IN MY OWN OUTPUT.** Corrected 2026-10-17 17:0xZ on the
planning session's flag (its step 0 of brief 218, read against the store's
`state.writer` column on gx10-1), each of the four then verified here at
source. The wrong claim is left named rather than quietly replaced, because the
error is in how it was derived.

Rows with a LIVE writer that this section called writerless:

| row | writer | the site, read at source | why the census missed it |
| --- | --- | --- | --- |
| `body_pose` | `brain.body` | `body/telemetry.py:365` `self._set("state", BODY_POSE_STATE_KEY, row)` -> `_set:687` `self.store.set(table, key, …)` | inside the wrapper the table is the PARAMETER `table`, so the `args[0] == "state"` filter never matched |
| `room_now` (bare) | `perception.room` | `perception/room.py:984` `self.store.set("state", ROOM_STATE_KEY, …)`, every tick | `ROOM_STATE_KEY` is a bare name IMPORTED from `perception/row_keys.py`, and the constant table is per FILE |
| `day_boundary` | `brain.scheduler` | `Store.day_boundary` (`store/store.py:421`), called from `scheduler/handlers.py:66` and `console/api.py:1809` | a write inside a dedicated STORE METHOD, which no `store.set(...)` call shape can see |
| `mind.becoming` | `mind.becoming` | `mind/becoming.py:948`, `:963`, `:973` `write_state(store, STATE, …)` where `STATE = BECOMING_STATE` imported from `.digest` | the key is a name bound to ANOTHER name, so a one-hop constant table stops short |

The five that stand as ABSENT: `mind.engagement` (2 readers), `mind.goals` (1),
`mind.interests` (1), `mind.lived` (1), `mind.robot_intent` (2). gx10-1 is
deciding those under brief 218.

`mind.room_now` — the PREFIXED row, distinct from the bare `room_now` above —
stands too: it is CLAUDE.md's own entry (`read_state` prefixes every name with
`mind.`, so a reader that wants perception's row gets one nothing writes), and
the entry records **one** reader where there are five.

**THE FAULT IS NOT "THE AST IS THE WRONG TOOL", IT IS THAT I READ PAST MY OWN
NULL BUCKET.** `bench/217/sites_all.txt` line 46 says
`<name ROOM_STATE_KEY>  (1 write, 3 read)` — the write was THERE, counted,
under an unresolved key, three lines from the top of the file. The unresolved
buckets sort first and I treated them as noise while reading the resolved rows
as the population. CLAUDE.md states this exactly ("a census whose largest
bucket is NULL has classified nothing; a group-by prints its NULL bucket as the
first line"), and the output was already printing them first.

Three distinct resolution failures, all on the WRITE side while the READ side
resolved — which is the asymmetry that manufactures a false reader-with-no-
writer: a wrapper's parameter, an imported bare name, and a write inside a
store method. A key that does not resolve is **not** a row with no writer, and
the two must be printed as different answers.

**The complementary instrument, which is the right one for this question.** The
store's `state.writer` column is the dataflow answer for every row that has
ever been written, and it is silent for a row that has never been written —
where the AST is the right tool. Neither alone answers "has this row a writer";
together they do, and the table above wants the column beside it. gx10-2 cannot
take that half: **this box has no `hexapod.db` and must never have one**, so the
column read is gx10-1's and is cited as theirs.

**What this does NOT touch: section 1's three fossils.** Their writers resolved
(a literal `"mind.appraisal"`, the in-file `LOOP_STATE`, `deliver.row_key`'s own
prefix), each was then verified by reading the writer's source and grepping its
call sites, and the test asserts the site counts by AST (section 4, arm 2). The
residual risk the correction implies — a write to one of those three through an
unresolved key — is what the before/after live read in 7.3 closes from the other
end: the fields' values never moved on a running robot, and after the publish
they are gone with no third key moving. A `state.writer` and `updated_at` read
on the three rows would confirm it by dataflow, and is asked of gx10-1 in 8.

Also noted: `route_effects.last_appraisal` (`route_effects.py:626`) has **no
caller** in the tree — a reader with no reader.

---

## 2. What changed, and the choices that were mine

### 2.1 The field is published only while its job is

`FIELD_JOB` (`loop.py`) declares whose tick writes each `/health.mind` field
that comes out of a `state` row, and `MindLoop._without_fossils` drops a field
whose job this process superseded, or whose registration `attach` did not take.

**As DATA and not three conditionals**, because the publisher and
`tests/rules/test_health_has_no_fossils.py` have to read one owner: the test
walks the rows `health()` reads, finds each row's writers, and asserts that a
row written only inside the superseded set appears in `FIELD_JOB`. A branch
buried in a ninety-line dict literal is a thing the test would have to go
looking for, and a test that goes looking is a test that can fail to find.

**Build-then-prune**, so the rule sits in one place a reader finds; the cost is
a `state` read whose value is then dropped.

### 2.2 The prune reads the same list the surface shows — the first cut did not

The first cut pruned on `superseded_jobs()` (what the config DECLARES) while
`/health.mind.jobs.superseded` publishes `superseded_names` (what `attach`
WITHHELD). They answer different questions, and on a loop built but never
attached the two disagreed: the field was dropped and `superseded` published
`[]`, so **the absence and its reason contradicted each other on one surface**
— the two-spellings fault inside the fix for a surface that lies. Caught by
the behavioural arm, which asserted that `jobs.superseded` names the job
beside the gap; one spelling now (`superseded_names`), and the arms drive
`attach` with a scheduler double rather than setting the list by hand.

Second clause, from the same reading: `attach` can also fail to register a job,
which logs at WARNING and leaves it in **neither** list. Without that clause a
registration failure would leave exactly the same frozen field with nothing on
the surface to explain it, so `_without_fossils` drops a field whose job is
absent from a non-empty `registered_jobs` too.

`registered_jobs` empty means **not attached yet**, not "nothing is
registered" — declared in the docstring rather than left for a reader to
infer, and pinned by its own arm.

### 2.3 Why `pending` goes, although it can never be stale

The spool is filled only by `run_propose` and cleared by live paths, so under
the knob it drains to `{}` and stays there. An empty dict is not a frozen
value; it is a confident **"the proposer has nothing pending"** where the truth
is **"there is no proposer"**. Same false sentence about now, in the empty
case, which is the harder one to notice — so it goes with its job.

### 2.4 No replacement key, and what was left alone

Nothing is renamed to keep a frozen value on the surface (the ruling), and no
`superseded`-flavoured key is added either: `/health.mind.jobs.superseded` one
block down already names the job, so the absence has its reason on the same
surface. A new key would be a second spelling of a fact the surface carries.

**Left alone deliberately:** the `appraiser` block (`tier`, `priority`,
`timeout_s`, `max_tokens`). It is the superseded job's CONFIG, not a reading
about now — misleading in a milder way, and `BRAIN_MIND_APPRAISER_*` is listed
in personality.md as "kept for the way back". Removing a knob's visibility is a
different task from removing a false reading.

**`state.mind.loop` is left in the store**, as the brief says: the wipe covers
it and a stray row is listed, not deleted.

---

## 3. The instrument that failed first, and why it is in this file

The first census was a call graph over `brain/src/brain` keyed on **simple
function names**, walking up from each writer to a job handler. It reported
that every `/health` entry reached every job, through paths like
`JobLedger.register <- VoiceSession.start <- parse_output <- …` — fifty hops of
names that are not calls. Its output had the shape of data: a row per `state`
key, a job list, a verdict word.

It was **discarded, not reported from**. The denominator gave it away: all six
`/health` entry points came back with the identical twelve rows, and
`events.health` came back with twelve rows while reading none.

Two specific lessons, both now in the test's own text:

- **A NAME LOAD IS AN EDGE.** `tick_appraise` reaches `_write_loop_state`
  through `asyncio.to_thread(_write_loop_state, self.store, …)`, which is a
  `Name` load and not a `Call`. The call-only version of the graph reported
  `mind.loop` as having **no job writer at all** — the exact opposite of the
  finding this task exists for, printed as a clean result.
- **`Store.get(table, key)` TAKES THE TABLE FIRST.** The first pass read
  `args[0]` and reported `jobs`, `knobs` and `entities` as `state` rows; they
  are tables. And `mind.common.state_key` prefixes every name with `mind.`, so
  the row a site touches is the prefixed name and not the constant's text.

The instrument that works enumerates **sites** — every `read_state` /
`write_state` / `store.get("state", …)` / `store.set("state", …)` with its row
key resolved through the file's own imports and its enclosing function named —
and reachability was established by **reading** the functions it named. 265
sites across the four packages (157 read, 108 write). Scripts:
`bench/217/census_sites.py`, with `bench/217/sites_all.txt` as its output.

---

## 4. The test, and the red it was driven to

`tests/rules/test_health_has_no_fossils.py`, 11 arms.

1. **The walk** (the arm the brief asks for): for every `state` row
   `MindLoop.health` reads — read off the function's own source, so a new
   `read_state` joins the walk without anybody remembering — find the row's
   writers by AST across the five named writer modules, follow calls **and name
   loads** to a handler, map the handler to its job, and assert that a row whose
   job set lies entirely inside the superseded set is declared in `FIELD_JOB`.
   It refuses rather than passes when it cannot see: a row with no writer found
   fails ("the module list is incomplete"), a row no job reaches fails ("the
   walk is blind"), and finding **no** fossil at all fails, because
   `state.mind.loop` is one and an instrument that stops finding it has stopped
   measuring.
2. **The three sites**, one arm each, asserting the census's own counts (four
   `mind.loop` writes in `tick_appraise`, `record_appraisal` only in
   `tick_appraise`, `deliver.spool` only in `run_propose`). Arm 1 would still
   pass if a writer MOVED to a live job; these are the sentences results 217
   cites, so these are the ones that red.
3. **`FIELD_JOB` exactly**, so a fourth retirement cannot land without a record.
4. **The handler map this file reads is `handlers()`'s own**, read off its
   source — a retyped mapping is a second speller, and this one decides which
   writers count as live.
5. **The behaviour both ways**: superseded publishes neither field and names
   both jobs in `jobs.superseded`; **knob OFF publishes all three** (asserted,
   not assumed — the twenty-test-files precedent); a job that failed to
   register takes its field with it; an unattached loop still publishes; and
   the prune leaves every other key byte-equal.

**The red fixture is the pre-fix tree.** Emptying `FIELD_JOB` is that tree
exactly — before 217 the publisher had no such map and published all three
fields unconditionally. Reverse-applied at 16:1xZ:

```
snapshot sha256 a0707ab39747d2e9 bytes 91372
--- REVERSE-APPLIED: FIELD_JOB emptied
FAILED test_EVERY_HEALTH_ROW_WHOSE_WRITERS_ARE_ALL_SUPERSEDED_IS_DECLARED
FAILED test_THE_SPOOL_IS_FILLED_ONLY_BY_run_propose_AND_CLEARED_BY_LIVE_PATHS
FAILED test_THE_DECLARED_FIELDS_ARE_THE_THREE_THE_CENSUS_FOUND
FAILED test_A_SUPERSEDED_APPRAISER_PUBLISHES_NEITHER_FIELD
FAILED test_A_JOB_THAT_FAILED_TO_REGISTER_TAKES_ITS_FIELD_WITH_IT
FAILED test_THE_PRUNE_LEAVES_EVERY_OTHER_KEY_ALONE
6 failed, 5 passed in 0.49s
restored: bytes equal snapshot: True | git diff byte-identical to before: True
```

The restore asserts the bytes against the snapshot **and** `git diff` on that
path byte-identical to what it was before the arm, so a reader can tell a clean
baseline from a dirty one instead of inferring it.

One lint find worth keeping: the prune's loop variable was first called
`field`, which shadows `dataclasses.field` imported at `loop.py:57` (ruff
F402). Renamed to `dotted`, which is what it is.

---

## 5. Receipt

Brain code and one test file, no `perception/` path, no replay-marked test, no
shared test infrastructure, so **LIGHT** (`tools/receipt_mode.py --base
origin/main --head HEAD`, exit 0).

Announced per run, not per task, to gx10-1 **directly** at 16:24Z with the tree
(`a3addb0c3158971130eb98359bf37d0fe22138fe`) and the due time (17:05Z), the due
time carrying the 1,800 s ceiling **plus** the union `make test` a LIGHT span's
push re-runs if gx10-1's code lands underneath it.

Armed through `tools/arm_watcher.sh` (`--task 217 --unit gates217 --ceiling
1800`), absolute path and `WorkingDirectory` from the launcher, and its first
log lines read before it was called started:

```
ARM_WATCHER START unit=gates217 at=2026-10-17T16:21:52Z ceiling=1800s workdir=/home/ryan/repos/Hexapod
ARM_WATCHER ARGV /home/ryan/repos/Hexapod/tools/four_gates.sh --window-minutes 30 /home/ryan/bench-archive/217/gates217
```

**gates217 GREEN**: LIGHT, 2026-10-17T16:21:54Z -> 16:31:09Z, `sum-of-exits 0
over 2 gates: lint 0 test 0`, **9,180 passed**, 14 skipped, 13 deselected,
1 xfailed in 545.96 s. `dirty-lines-before 0` and `dirty-lines-after 0`;
`foreign=0` at every census with the midgate matcher SEEN (`own-cgroup=2`, both
pids named in the log), so the bracket zeros are readings and not arithmetic.
`nvrm-in-window 0` against 1,749 kernel lines since boot by the SAME `--since`
form, so the window's zero has a working bound behind it. `ARM_WATCHER DONE
unit=gates217 result=success exit=exited status=0 at=16:31:09Z`. Receipt kept
at `bench/217/gates217-receipt.txt`.

The grid printed `REFUSED` (exit 95, verdict NOTED): `briefing_fetch` fired at
16:17:00Z and its model call could have been in flight to 16:25:00Z, inside the
window. It did not hold and nothing was killed — this receipt stops no engine,
so that fire was not this receipt's to kill (RYAN-DECISIONS 77: the grid prints
and never holds). Recorded because the line is in the receipt and a reader
should not have to work out which of the two it was.

**THE TREE WAS HELD STILL FOR IT.** This file and `bench/217/` were written
while the gates ran and were MOVED OUT of the worktree for the duration, then
restored: a receipt is taken on a still tree, and three untracked files
appearing between `dirty-lines-before` and `dirty-lines-after` would have put a
number in the record that I had created and would then have had to explain.
Neither is collected (`testpaths = ["tests"]`), so the suite's result was never
at stake; the receipt's own bracket was.

---

## 6. The architecture of record

**Audit row 4.1 moved** (the inner life's mulling turn, which carries the
superseded appraise/propose chain's history): it now records that two
`/health.mind` fields went with that chain, names both rows and their writers,
gives the live reading `last_tick` published, and states that the brief's
self-healing premise is false under the knob. Section 14's `Dated` line says
4.1 was noted by 217.

**The brief's citation was off by one row.** It asks for the note "beside the
4.2 row's superseded entry"; 4.2 is *research on its own*, and the superseded
chain lives in **4.1**. Read before writing, noted here rather than followed.

`record-check: clean` (42 briefs, 37 results files numbered 176+, 46 audit
rows, 35 mind/social knobs, 45 sections).

---

## 7. The read from gx10-1

**THE BEFORE READ IS IN** (gx10-1, 2026-10-17T16:30:34.459Z, against live tree
`e3760d1b`; `1f3d56a9` tested NOT an ancestor of it, so it is genuinely
pre-217 code):

`/health.mind` key count **12**: `appraiser`, `counters`, `enabled`, `hold`,
`jobs`, `last_appraisal`, `last_error`, `last_tick`, `need_lane`,
`presence_wakes`, `proposals`, `reflective`.

All three fossils present and reading as the census predicted:

- `last_tick` `{"at": "2026-10-12T22:39:50.492Z", "state": "absent"}`
- `last_appraisal` at `2026-10-10T06:57:55.489Z`, `age_s` **639159.0**, tier
  `a`, route `hold`, why `appraiser unreachable`
- `proposals` 7 keys, `pending` `{}` with len 0
- `jobs.registered` 21, `jobs.superseded`
  `["mind_appraise", "mind_propose", "mind_route"]`

### 7.1 639,159 s is 7.40 days, and CLAUDE.md's 4.42 is not wrong — it is a figure that grows

gx10-1 flagged the gap against CLAUDE.md's "published 'appraiser unreachable'
for 4.42 days after the engine returned". **Both numbers are right at their own
dates**: the entry was written 2026-10-14 and 10-10T06:57:55Z to then is 4.42
days; the same row read at 16:30:34Z on 10-17 is 7.40. The number did not get
corrected, it ACCRUED — which is the fossil's own signature, and the strongest
single reading in this file: `age_s` is a monotonically climbing number on a
row nothing can write, so the surface's one live-looking quantity is the
measure of how long it has been dead. A duration quoted in a rules entry is
read as of its date, and this one is better left to grow than re-dated, with
this section as the pointer. The entry's wording belongs to the planning
session; what 217 adds is the mechanism (section 1.1) and this reading.

### 7.2 The after read, and why it is not here

**Blocked on a permission only Ryan can grant, not on a gate and not on me.**
gx10-1's publish — fast-forwarding its live tree so the `.pth`-imported source
is the new code — was denied twice by that session's own permission classifier
as *Modify Shared Resources* (`git merge --ff-only origin/main`, then `git pull
--ff-only origin main`). It refused to route around the denial and did not ask
this box to do it, which is the laundering boundary held from the inside and
the right call; it is recorded here as a crossing NOT taken. The same block
holds 211 step 2c's publish, which is why `aa445f40` and `7cfc5847` are on
origin and not in the robot.

Everything downstream is ready on that box: the quiet gate read OPEN at
16:07:35Z (five clauses, courtesy waived), the live tree clean at 0 porcelain
lines with `e3760d1b` an ancestor of origin/main, and the four `.pth` sha256
prefixes unchanged (`ecf7a632328ca39b` body, `74a52cf07e20ad19` brain,
`30109e33ee9b1501` mind, `52d413a589a5e3b7` perception).

**The expectation the after read settles**, stated before it is taken so it
cannot be fitted afterwards: `/health.mind` 12 keys -> **10**, losing
`last_tick` and `last_appraisal`; `proposals` 7 keys -> **6**, losing
`pending`; `jobs.superseded` unchanged at the three. **Any other key moving is
a finding, not noise** — one arm asserts exactly that offline.

### 7.3 THE AFTER READ: it matches, and nothing else moved

gx10-1, 2026-10-17T16:39:19.740Z, brain restarted 16:39:07Z into live tree
`56ac9fb3` with `1f3d56a9` confirmed an ancestor of it.

`/health.mind` key count 12 -> **10**: `appraiser`, `counters`, `enabled`,
`hold`, `jobs`, `last_error`, `need_lane`, `presence_wakes`, `proposals`,
`reflective`. `last_tick` present=False, `last_appraisal` present=False.
`proposals` 7 -> **6**, `pending` gone. `jobs.registered` 21 unchanged,
`jobs.superseded` unchanged at the three.

**By set subtraction, which is what the offline arm asserts**:
before-minus-`{last_tick, last_appraisal}` is byte-equal to after, and
proposals-before-minus-`{pending}` is byte-equal to proposals-after. No third
key moved. The prediction in 7.2 was written before the read and is unedited.

That closes the brief's "done means": the census table, the fields gone, the
test red on the pre-fix tree and green after, and the before/after key lists
both in the record.

### 7.4 A TOOLING FINDING FROM THE PUBLISH, verified at source

gx10-1 hit this on its own docs push and sent it; it is checked here rather
than relayed, because a correction from a reader who has been right all
evening is still a claim.

`tools/push_gate.sh:44-45` derives the repo from **the script's own location**
(`HERE=$(dirname "${BASH_SOURCE[0]}")`, `REPO=${PUSH_GATE_REPO:-$HERE/..}`) and
`:58` does `cd "$REPO"`. So invoking the MAIN CHECKOUT's copy by absolute path
from a worktree operates on the main checkout. `verify_at_origin`
(`:118-123`) then prints `ON ORIGIN <HEAD> tree <tree>` **for `$REPO`'s HEAD**
and exits 0 — a true sentence about the wrong HEAD, over a push that was a
no-op, with the caller's commit still unpushed and the verdict green. The
documented override is `PUSH_GATE_REPO=<the worktree>` (`:42-43` says so, "for
a worktree or a test fixture").

**The sharp edge, stated more precisely than the symptom.** `--push` takes the
receipted tree and ASSERTS it (`do_push`: `test "$have" = "$want"`, exit 4),
so that route cannot report on a tree you did not hand it. **`--push-docs`
takes no tree argument at all**, so on the docs route nothing compares what you
meant to push with what was pushed, and `ON ORIGIN` is the only line — which
answers "is `$REPO`'s HEAD on origin", never "did MY commit land".

**NARROWED 2026-10-17 16:5xZ, and the first wording of the remedy was WRONG.**
This section first said the check is `git merge-base --is-ancestor <your hash>
origin/main`. gx10-1 then pushed results 211 §8.6 with `PUSH_GATE_REPO` set
correctly and that check answered **NOT LANDED about a push that had fully
succeeded**: local `305e2477` tree `e809f0d7` landed as `f1f564de` tree
`6c8f6c79`, while the file's sha256 at `origin/main` was byte-identical to the
local copy. Verified here at source, both halves:

- `:391` is `--push-docs) do_push_docs ;;` with **no `shift`**, unlike `--push`
  and `--push-docs-union` either side of it, and `do_push_docs` takes no
  parameter. So a tree handed to this route is never read and nothing says so —
  the hole, exactly where the paragraph above puts it.
- `do_push_docs` runs `git pull --rebase` (`:376`) **before** the push
  (`:383`), so a successful push lands the content under a NEW commit hash and
  a NEW tree id. The rename is the rebase working, not a failure.

So on the docs route **all three id-based checks are unsound**: the printed
tree is not the one handed in, the pre-push commit hash is not the commit any
more, and the tree id moves with it. **What answers is CONTENT** — sha256 of
each changed file at `origin/main` against the local copy — or `--is-ancestor`
on the hash the gate itself reported, which is the rebased one. gx10-1 used the
content check and it is the only reason 215, 216 and 211 §8.6 are known to have
landed.

**Why this file's own pushes read green anyway, which is ordering and not
method.** `git rev-parse HEAD` was read in a SEPARATE call AFTER the gate
returned, so the hash quoted was already the rebased one — the sound thing by
accident of sequence. A hash captured BEFORE the push and compared after is the
unsound one, and the two commands look identical in a transcript. The rule is
therefore about WHEN the hash is read, not whose it is: read it after the gate
returns, or check the bytes.

**This did not touch 217's pushes** and the reason is worth naming rather than
assuming: gx10-2 works in the main checkout (ruled scope — no unit on this box
imports `brain/`, task 111), so `$REPO` was the tree the commits were made in,
and both hashes were verified by `merge-base --is-ancestor` after a fetch at
16:33:52Z. It is recorded because the day this box does use a worktree the same
call shape is waiting.

And the other half of the mechanism, which explains the publish: `--push-docs`
(`:376`) runs `git pull --rebase origin main` inside `$REPO`, so **the push
gate itself fast-forwards the live tree**. That is "the pull is the publish"
(CLAUDE.md) arriving through the sanctioned tool rather than as a separate
step — and it is how 211 step 2c and 217 reached gx10-1's disk at 16:37:10Z
without the bare `git merge` its classifier had denied. gx10-1 reported the
whole sequence to Ryan plainly rather than letting the result stand
unexplained; the record notes it here because a tool whose publish is a side
effect of its push is a fact about every future push on that box, not an
incident.

## 8. Still owed

**One thing, and it is a confirmation rather than a gap:** a `state.writer` and
`updated_at` read of `mind.loop`, `mind.appraisal` and the spool rows, from
gx10-1 (this box has no store and must never have one). It closes section 1.2's
residual risk by dataflow — the writer column says who last wrote each row and
when, which an AST census cannot — and the expected answer is stated here
before it is taken: writer `brain.mind_loop` on `mind.loop` with a stamp of
2026-10-12T22:39:50Z and nothing newer, which is the fossil claim in the
store's own words. A newer stamp or a different writer would be the finding.

The after read landed at 16:39:19.740Z (7.3) and matches the prediction;
section 7.2's block is history, resolved by the publish route in 7.4.

Out of scope and left open, each named so it is not lost: the **five** rows
that are genuinely writerless (1.2, now gx10-1's under brief 218),
`mind.room_now`'s five readers against CLAUDE.md's one (1.2),
`route_effects.last_appraisal`'s absent caller (1.2), and the `appraiser`
config block (2.4).
