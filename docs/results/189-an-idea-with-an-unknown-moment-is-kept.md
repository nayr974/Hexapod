# Results 189: an IDEA with an unknown moment is kept, and the budget's query is honest

Box: gx10-2. Brief: `docs/tasks/189-an-idea-with-an-unknown-moment-is-kept.md`
(planning session, 2026-10-15). **Serves `docs/architecture/personality.md`
sections 4.1 and 6.3.** Worker: gx10-2. Started 2026-10-15T18:0xZ on origin at
`945218dd`; rebased onto 188 (`3f718173`) before the receipt.

**Audit rows moved: 4.1.** Its status word does not change (LIVE) and the
reasons inside it do: the faculty's four triggers become three, and the IDEA
outcome it recorded as "no IDEA" plus "three written, three refused" becomes
"kept under the default and counted". 6.3 is **unchanged and deliberately so**:
the intentions row says the scanner and firing have no caller, and 189 touches
what the agenda RECEIVES, not what raises it. An idea now reaches the agenda
that previously did not; whether anything raises it is 6.3's own open item and
this task did not close it. Saying that plainly is the point -- a brief that
names two sections and moves one row should say why the other stayed.

## 0. What this file claims, and what it does not

Everything below was measured on gx10-2. **Nothing here is a reading of the
live robot**: this box has no `hexapod.db` and must never have one, so every
store in this file is a fixture built by calling the writer, and the one read
that needs the live store (step 3) is a script handed to gx10-1 with its
self-test, not a result. The first-hour re-read is gx10-1's after it publishes.

---

## 1. Step 0: the scene trigger is disabled

RYAN-DECISIONS 75, 2026-10-15: *"yes disable it"*.

`scene_change` leaves `TRIGGERS`; the name stays, because the rows already
written carry the spelling and a census of past passes needs it. The arming row
is kept as a dated comment rather than deleted, and the firing branch in
`choose_trigger` is gone.

**The reason, which is not "it was noisy".** The trigger armed on
`r.newest_object_id` against a cursor -- a new object ID meant something new was
in the room. Task 151 measured what an object ID is on this robot: 78,967
durable `obj:` rows for 30 labels, because the tracker forgets an object after
22.8 s while the median re-detection is 57.59 s, so a fresh key is minted on
more than half of re-detections. The trigger was reading MINTING as NOVELTY. On
gx10-1's first live hour it was 9 of 13 rows, the dominant trigger, and every
one of them a mint rather than an arrival.

**The return path is Ryan's own and is not "fix the object IDs"** (Ryan,
2026-10-15: *"the old design relied on a novelty score from SEV events"*). When
it comes back it is armed by SEV novelty above a floor and never by
`object.enter`, so it does not depend on object identity being stable at all.
The specific question that must be answered first is written into the code
beside the disabled name: **which SEV field carries novelty today, and what is
its distribution on a quiet hour** -- because a floor chosen without that is the
`effective_salience` fault again, a value compared against a scale nobody
measured.

### 1a. A correction to my own report

**I reported step 0 "built and green" before it was either.** The claim rested
on a run of `tests/test_four_gates.py` and `tests/test_job_grid.py` -- 121
passed -- which are the two files step 0 does not touch.
`tests/rules/test_inner_life.py::test_A_NEW_OBJECT_IS_A_TRIGGER_and_only_once`
was red the whole time, and the brief's own step-0 deliverable ("a test asserts
the trigger set equals the three") did not exist. Found on resuming, by running
the suite that owns the file.

It is the publish-is-preceded-by-the-whole-tree rule in its smallest form: I
ran the tests of the files I had edited in the last hour rather than the tests
of the file I had edited first. Three arms now cover step 0:

| arm | what it drives |
|---|---|
| `test_A_NEW_OBJECT_IS_NO_LONGER_A_TRIGGER` | twenty arrivals under twenty distinct keys (151's measured shape) arm nothing, and no `object_id` cursor is written |
| `test_THE_TRIGGER_SET_IS_THE_THREE_and_scene_change_is_not_in_it` | `TRIGGERS` EQUALS the three, in priority order; the name still exists and is not in the set |
| `test_A_STALE_ARMED_SCENE_KEY_DOES_NOT_FIRE` | a cursor from before the disabling still carrying `armed[scene_change]` fires nothing, and the key survives unread |

The third exists because the code comment cited it before it was written. The
key is deliberately not swept -- sweeping would lose the record of what the
faculty was doing in the hour before 189 -- so `choose_trigger` is the thing
that has to refuse it, and the worst available failure is a disabled faculty
acting once on a stamp from before it was disabled.

---

## 2. Step 0b: the grid prints and never holds

RYAN-DECISIONS 77, 2026-10-15, unprompted: *"Why are we waiting for clean
windows? I've said over and over again times that taking down the robot or
making it offline is not a concern? unless this is timing windows between the
two boxes?"*

`four_gates.sh` no longer exits 95 for a grid clash. `job_grid.py` keeps its
own exit 95: that is the TOOL reporting a clash, which the ruling does not
touch.

### 2.0 A DEVIATION FROM THE BRIEF, WITH AN EXPIRY

The brief says `--force-window` goes *"with it (a flag that forces nothing
teaches the next reader that windows are held)"*. **It is still accepted here,
ignored, with a printed note** -- a deviation, recorded as one, and its reason
is cross-box sequencing rather than disagreement:

> `note: --force-window is accepted and IGNORED since RYAN-DECISIONS 77; the
> grid prints and never holds, so there is nothing to force`

gx10-1 **passed `--force-window` on gates188 at 18:25Z**, with Ryan's standing
word as the reason. If 189 lands with the flag removed, their next receipt
dies at argument parsing with `exit 2` before gate 1, and because the unit is
`--collect` it is reaped immediately, so `is-active` reads `inactive` over an
empty output directory -- indistinguishable from "still starting". That is the
157 failure exactly, on the box that stops the robot's engine.

**CORRECTED BY gx10-1 BEFORE THE RECEIPT STARTED, and the correction makes the
caution stronger rather than weaker.** I wrote above, and told them, that
their `window_receipt.sh` *passes* the flag. **It does not.** That file's line
33 is `GRID_ARGS=("$@")`, pure forwarding with no default and no hardcoded
flag; the only occurrence of the string in it is a comment at line 30. The
flag was typed by hand on the gates188 command line.

I asserted a fact about another box's file without reading it, and the premise
was checkable the whole time -- the stale-citation rule pointed at a peer's
tree instead of my own. The conclusion survives, which is luck and not method,
and it survives for a sharper reason than the one I gave: **a flag that lives
in an operator's typed command and not in any file is one nobody can grep
for.** A removal would be gated by a habit, not by a line anybody could find,
so there is no edit that could be made first to make the removal safe. The
middle step costs gx10-1 one word in their next invocation.

The brief's reason is right and this does not dispute it, which is why the
note's own wording says windows are never held. The sequence, **agreed with
gx10-1 before this receipt started**: 189 lands accepting-and-ignoring; they
stop passing the flag on their next receipt and strike the line-30 comment in
the same hand; the argument goes out entirely in whichever brief touches the
gate next. Their reading of why the note beats the removal is the better one
-- a reader who passes the flag gets told why it is pointless instead of
getting a parse error.

The verdict line carries what the window costs:

```
grid: verdict PROCEEDING (grid exit 95, outage tier-a) -- THE WINDOW KILLS:
  nightly_window in flight from 2026-10-15T08:45:00Z (model call to
  2026-10-15T11:55:00Z); recovers at its next fire 2026-10-16T08:45:00Z
```

**The recovery clause is the part that makes the ruling legible.** A cost with
no recovery beside it reads as permanent, which is the reading that made the
hold look reasonable. Measured on a 190-minute window from inside the nightly,
the grid names THREE casualties with three different recoveries:

| job | killed | recovers |
|---|---|---|
| `nightly_window` | in flight from 08:45:00Z | 2026-10-16T08:45:00Z (tomorrow) |
| `briefing_fetch` | fires at 10:17:00Z | 2026-10-15T13:17:00Z (three hours) |
| `boundary_0400` | fires at 11:00:00Z | 2026-10-16T11:00:00Z (tomorrow) |

I drafted that arm expecting TWO and the grid named three; `boundary_0400` is
the one I had not thought to look for, and it is the whole argument for one
line per casualty rather than one line for the first one found.

### 2a. The convincing zero inside the verdict line

An **unreadable** grid and an **empty** one both produce no `KILLED` line. The
first draft of the verdict collapsed them and would have printed "nothing the
grid could name" over a grid nobody read -- a convincing zero in the verdict
line of the instrument built to stop convincing zeros. 180 had made an
unreadable grid a refusal, so the distinction had been carried by the exit
code; removing the refusal moved it into the words:

```
grid: verdict PROCEEDING (...) -- THE GRID COULD NOT BE READ, so this receipt
  makes NO claim about what its window kills
```

### 2b. gx10-1's finding, which is the larger half of this step

`window_receipt.sh:78` called `four_gates.sh "$OUT/gates"` with **no grid
arguments**, so since 180 landed no receipt on gx10-1 had ever carried a grid
line in its header -- the verdict existed only in messages between the boxes.
gx10-1 added the forwarding (`shift 3` / `GRID_ARGS`) and gates188 is the first
receipt anywhere whose header carries one.

This matters for reading 189 honestly: **the thing step 0b removes (the HOLD)
had never fired in a receipt, and the thing it keeps (the PRINT) had never
produced anything.** Without gx10-1's fix, step 0b is a no-op dressed as a
ruling. 180's flags were exercised end to end for the first time on 2026-10-15.

### 2c. The crossing

Removing `exit 95` turned `test_THE_GRID_REFUSES_AND_NO_GATE_RUNS` into a real
receipt. That arm drove the real script against the real repo with no stubbed
`make`, and the only thing that had ever kept it away from `make test` was the
exit 95 it asserted. A full `uv run pytest -m "not replay"` ran against the
live tree for about 100 s before I killed it by PID; the cgroup was checked, no
survivors, tree clean, nothing published.

**Recorded as a crossing**, and it is the 2026-10-14 crossing by a route the
rule written after it does not cover. That rule says a test of a script whose
SUCCESS PATH starts real work must stub the work. This arm was never driving a
success path when it was written: **its safety was a property of the code under
test, not of the test.** Changing the code under test revoked it.

The repair is structural, not another stubbed arm.
`test_NO_ARM_IN_THIS_FILE_CAN_REACH_THE_REAL_GATES` walks this file's own
source for every `subprocess.run` that hands the receipt an output directory
and asserts each passes `env=`, printing its denominator. **It found a third
gap on its first run** -- a parametrized usage arm that is safe today only
because every one of its argument sets happens to be malformed.

### 2d. Four of my own errors inside the flip

Each caught by the next assertion, listed because the pattern is one pattern:

1. `"exit 95" not in text` -- wrong. The PROCEEDING line legitimately says
   `grid exit 95`, the tool's exit, which the ruling keeps.
2. `text.count("GATE ") == 5` read 6. A substring count; the file's older arm
   already named each gate, and the fix is `text.count(f"GATE {gate} exit ")
   == 1` per gate.
3. Orphaned assertions left inside the new structural guard by a partial
   replacement. Removed, with the one worth keeping rehomed.
4. The unreadable-against-empty collapse in 2a above.

And a fifth, in the query-plan pin of step 2 (section 4b), which is the same
shape as 2: **a check that matches the name of the thing instead of the thing.**

---

## 2e. Step 0c: the push gate certifies `console/`

Added to the brief by the planning session at 20:0xZ, from gx10-1's own
finding on 188's docs-union push: `--push-docs-union` asserted **eleven**
subtrees byte-identical to the receipted tree and never compared the one
directory 188's 115 lines lived in. Found because a subagent's stat disagreed
with the step line, not by the gate.

`console/` is **live-served, not a static asset**: `console/__init__.py:63`
resolves `DEFAULT_CONSOLE_DIR` to that directory and `:175` mounts it as
`StaticFiles` in the running brain, so a change there is published by the same
restart as a change under `brain/` -- the pull-is-the-publish rule, with no
`.py` in it.

It was not an open hole at the time, because `union_check.py`'s
`DOCS_PREFIXES` is `("bench/", "docs/")` and a `console/` path on the INCOMING
side already exited 3. But those are two checks answering two questions, and
the blind one is the **receipt-validity** half: is the tree I am pushing the
tree I receipted.

**A twelfth entry repairs one instance and leaves the shape**, so the list is
now asserted against the tree it claims to cover.
`test_EVERY_TOP_LEVEL_PATH_IS_CERTIFIED_OR_DECLARED_DOCS` requires every
top-level entry of `git ls-files` to be in `CODE_SUBTREES` or in a declared
`NOT_CERTIFIED` set **with its reason**, and plants a new top-level name as
the control so the assertion is known to be able to fail. The next `console/`
reds on the day it lands, in a file its author is not editing.

The declared set, written out because two of its entries are admissions
rather than dismissals:

| entry | why it is not certified |
|---|---|
| `bench/`, `docs/` | the docs-only route's own prefixes |
| the five top-level `.md` files | prose, named by the docs-only rule |
| `base/` | five files, four of them `.gitkeep`; no unit serves it |
| `.gitattributes`, `.gitignore` | **UNCOVERED, not docs.** `.gitignore` decides what `git ls-files` returns and therefore what every lint population IS; it is not a subtree a receipt can compare by tree hash, and the honest statement is that the receipt does not cover it |

The population is read from `git ls-files` and not a directory walk, because
the gate's population is the tracked tree -- the 2026-09-27 shadow-lint
finding, where a walk linted two untracked build artefacts on one box and not
the other, and a commit was green on the box that wrote the tool.

---

## 3. Step 1: an IDEA with an unknown moment is kept

### 3a. The frame was already naming the set, and it did not work

The brief's repair has two halves: tell the model the closed set, and keep an
idea whose moment is outside it. **The first half was already landed when the
three refusals happened.** `_moments()` renders `mind.agenda.MOMENTS` into the
frame and has done since 181, `8adced2e`, committed 2026-10-15T01:38:42Z
(verified by reading that blob, not the log's default author date). The three
refused IDEAs were in gx10-1's 06:06-07:00Z hour -- four and a half hours
later.

So the frame half changes nothing and the keep half is load-bearing. The
sentence worth carrying out of this task: **a closed set in a prompt is a
request, not a constraint.**

### 3b. What changed

| line | before 189 | after |
|---|---|---|
| `IDEA say hello \| arrival` | kept, moment `arrival` | unchanged |
| `IDEA say hello \| whenever he is free` | **DROPPED** (`idea_unknown_moment`) | kept, moment `any`, `idea_default_moment` 1 |
| `IDEA say hello` (no pipe) | **MALFORMED at the shape parser** | kept, moment `any`, counted |
| `IDEA say hello \|` (empty moment) | **MALFORMED** | kept, moment `any`, counted |
| `IDEA \| arrival` (no subject) | malformed | unchanged: malformed |

Two files, because the old refusal lived in two places. `deliver._effect` made
the pipe required; `apply_effects` checked the vocabulary. Both moved.

### 3c. Which default, and why not the literal one

The brief asked for *"the agenda's 'when he is back and not busy' or its
nearest named equivalent; say which and why"*.

**`MOMENT_ANY`, which is the agenda's own default** (`Item.best_moment` is
`MOMENT_ANY` at `agenda.py:166`) and not a sixth name invented here.

`arrival` is the literal reading of that phrase and it is the wrong answer: it
would ASSERT A SPECIFIC OCCASION the model never claimed, and an item routed
there is raised when he walks in and at no other opening. The model failed to
name a moment, so the honest record is "no particular moment", which is what
`any` means and how `moment_matches` reads it (`agenda.py:447-456`).

The failure a wrong choice produces is **silent** -- the item sits in the
agenda, correctly stored, and is simply never raised -- so it is driven rather
than reasoned about. Measured against the five real openings:

| `best_moment` | openings it matches |
|---|---|
| `any` | 5 of 5 |
| `arrival` | 1 of 5 (`arrival`) |

**The vocabulary is not widened**: `MOMENTS` has six names before 189 and six
after, asserted.

### 3d. `idea_default_moment` is a sibling of `IDEA`, not a drop

It counts a KEPT idea, so counting it under `drops` would say the opposite of
what happened; leaving it uncounted would make a model that never names a
moment indistinguishable from one that always does, and that census is what
decides whether the frame's vocabulary line is worth keeping.

**The order of the three checks is load-bearing** and is commented as such:
validity (a subject) first, capacity (the budget) second, routing (the moment)
last. My first cut defaulted the moment before the budget check, so an idea
refused for budget would still have incremented `idea_default_moment` -- the
number whose job is to measure the frame, inflated by a cap that has nothing to
do with it.

186's drops-by-reason arm is left pointed at the same four lines on purpose and
now reads **two** drops where it read three, with `idea_unknown_moment` absent
from the dict rather than zero (a reason that was never counted also reads as
zero).

### 3e. The one remaining refusal is unreachable from the wire

`idea_no_subject` in `apply_effects` **cannot be reached in production**:
`deliver._effect` refuses a subjectless IDEA at the shape, so the line is
counted by `malformed_effects` and never becomes an effect.

It stays, and it is recorded as **untested-by-production rather than as
implemented**, because the alternative is not a drop but a crash:
`Item.__post_init__` raises `ValueError` on an empty subject, nothing between
`apply_effects` and `asyncio.to_thread` catches it, and it would lose every
other effect in the same pass AND the row that would have said why. The test
drives the guard directly with `store=None` (proving it returns before any
store call) and asserts the `ValueError` it stands in front of.

**For the census: a non-zero `idea_no_subject` is a defect in the shape parser,
not a model that wrote a bad line.**

---

## 4. Step 2: the window and the predicate move into the WHERE

### 4a. The defect and the number that shows it

`_rows_since` took the 500 newest rows of this faculty and applied the window
bound and 186's `run_id` predicate in **Python afterwards**, so the LIMIT cut
the population before either filter could see it.

This is not a margin error. Post-186 the faculty writes a `capped` row on every
refused tick, so the triggering condition ("a per-tick row type exists") is now
permanently true.

Driven: six real passes, then 600 refusal rows newer than them, all inside the
window.

| | `passes_this_hour` |
|---|---|
| before 189 | **0** -- the cap reads empty while it is fully spent |
| after 189 | 6 |
| control (the six passes deleted, the 600 refusals left) | 0 |

600 and not 501 so the arm fails on the mechanism rather than an off-by-one,
and the refusals are the NEWER rows because `ORDER BY id DESC` is what makes
the limit bite on exactly the wrong end.

### 4b. The SQL is a pre-filter; the Python is the authority

Both filters still run in Python. They are not redundant with the SQL, they are
its check.

* **The window is exact in SQL**, through `CAST(json_extract(json,'$.at') AS
  REAL) >= ?`. Not a bare comparison: `json_extract` returns whatever type the
  payload carries and **in SQLite any text compares greater than any integer**,
  so a string `at` would pass a numeric bound and be admitted for ever. `CAST`
  matches `_float` on every shape, driven across six:

  | `at` | admitted |
  |---|---|
  | float, inside the window | yes |
  | float, outside | no |
  | numeric string, outside -- **the trap** | no |
  | numeric string, inside | yes |
  | `"whenever"` | no |
  | absent | no |

  No writer produces a string `at` today; this is the guard for the day one
  does, driven rather than asserted in a comment.

* **The predicate is conservative in SQL and exact in Python.** `IS NOT NULL`
  excludes only an absent or null `run_id`, which `bool()` also excludes; `""`
  and `0` are left to Python. The asymmetry is deliberate and in the safe
  direction, because a SQL predicate that is too narrow silently DROPS rows the
  cap must count, which is the failure this step exists to remove.

### 4c. The query plan, pinned -- and the pin's own first version was wrong

Migration 0016 indexes `(source, json_extract(json,'$.event'), id DESC)`, and
189 adds two clauses to this WHERE. A plan pin and not a timing, because the
2026-10-14 `json LIKE` finding returned the right VALUE the whole time.

The SQL is built by `_rows_since_sql` so the test plans **the application's own
statement with bound parameters**, not a shorter stand-in.

```
used:    SEARCH ledger USING INDEX ledger_source_event_id (source=? AND <expr>=?)
control: SEARCH ledger USING INDEX ledger_source_event_id (source=?)
         USE TEMP B-TREE FOR ORDER BY
```

My first version asserted `"event" in plan`, **which the control satisfies**:
the index is NAMED `ledger_source_event_id` whether or not the expression is
being searched on. Both plans mention it; only one uses it. The pin is now
`AND <expr>=?` present and `TEMP B-TREE` absent, with the degraded control
asserted to degrade -- a control that does not fall over proves nothing about
the assertion above it.

### 4d. A finding named and NOT fixed

`last_pass_at` passes no predicate, so post-186 it answers with the newest row
of any kind, **including the `capped` row a refused tick writes**. A refused
tick is not a run, so during and just after a cap episode it reports a last
pass that never happened and `QUIET_MIN_GAP_S` is measured from the refusal.

It is the same shape as the bug 186 fixed one caller along, and the fix is one
keyword (`needs_run_id=True`). Left alone: 189's step 2 is the LIMIT/WHERE
order, and 186 ruled this function's siblings explicitly without touching it,
which may be deliberate. **Routed to the planning session**; named in the
docstring so the next reader does not find it twice.

---

## 5. Step 3: the admission-refusal correlation read

**RUN BY gx10-1 AGAINST THE LIVE STORE, 2026-10-15. THE ANSWER IS THAT THE
CORRELATION IS NOT MEASURABLE FROM THESE ROWS -- which is NOT "there is no
correlation".** The script ran clean, read-only, exit 0, and reported
`rho = undefined (no spread)` on both pairs at n = 8. It did NOT hit
`--min-hours`, so the refusal clause is not the result; the undefined rho is.

Three independent structural causes, none of them an absent population. All
three are repaired in the script, and the first two change what the next run
MEASURES, not merely how it reports.

### 5a. `$.admission` does not exist on these rows: 0 of 167

It exists elsewhere in the store -- perception 310, social 142, console 1 --
which is exactly why censusing the wrong source would have reassured. On
`mind.inner_life` rows the refusal-bearing key is **`$.capped`**, present on
precisely the 119 rows with no `run_id` (`'passes'` 101, `'cleared'` 18). The
full key census of the 167 rows: `event`/`at`/`trigger`/`why`/`effects` 167
each, `capped` 119, `used` 101, `run_id`/`state`/`ms` 48, `malformed` 36,
`ticks`/`for_s` 18.

So version 1 computed `refused/(refused+passes)` as **0.0 on all eight hours**
and correlated a constant. The script now censuses `$.capped` and
`$.admission` separately, because a census of the key you already believe in
cannot tell you the key is wrong.

### 5b. An hourly refusal COUNT is not recoverable at all, and the writer says so

`inner_life.py`'s `self._row(...)` sits inside `if self._capped_since is
None` -- **one row per EPISODE, not per tick**, in the writer's own capitals.
101 episode-starts and 18 closes therefore describe an unknown number of
refused ticks. The counts live in `ticks` on the 18 `cleared` rows (observed
1, 3, 4, 27, 34, 42, 47, 49) and the duration in `for_s` (60.0 s to 2941.1 s).

A per-hour count over an edge-driven writer measures **churn**, which is the
"a per-hour rate of an event a detector loop produces is a rate of the loop"
family. **The instrument is DWELL**: how many seconds of the hour the faculty
spent refused, summed from `for_s`. The table now carries `ticks`, `passes`,
`edges` and `refused_s` as four separate columns rather than one ratio, and
the correlation is taken on the dwell fraction.

### 5c. `errors` is structurally zero on this store and always will be

tier-a `finish_reason` has exactly four values -- `length` 15,945, `stop`
9,932, NULL 4,968, `tool_calls` 701 -- and **all four are in
`HEALTHY_FINISH`**. No tier-a row can ever be counted as an error, so
`rho_bad` is undefined by construction on any window whatsoever. The column is
kept (a new value arriving is worth seeing) and the verdict now says the
column could not discriminate, rather than letting a zero read as a quiet
engine.

### 5d. The liveness column: `$.periodic`, not `$.method`

gx10-1's agent first concluded that no `model_gateway` method ticks
independently of conversation. Right about `method`, wrong in conclusion:
**every warm pass is `method=stream_turn` and is distinguishable only by
`$.periodic`.** Measured tier-a by hour: 30 periodic rows in hours with ZERO
conversation (09Z, 12Z, 14Z), which is the full 2-minute rate, against 18-20
in busy hours.

That is the liveness series the premise wanted and the tier-a superset cannot
be, since the superset is 96 percent conversational turns in those hours. It
is good and not clean, and the script names all three caveats at the site:

* **Suppressed under load** (30 quiet, 18-20 busy), so it is liveness MINUS
  busyness and is *anti*-correlated with conversation. The inner life's own
  commonest trigger is a conversation ENDING (96 of 167), so a negative rho
  here carries a confound that must be named before it is believed. It is the
  opposite bias to the superset's -- the read must say which one it bought.
* **Not on every row**: absent on 253 of 1,182 tier-a rows; `complete_json`
  (3,805) and `complete` (226) never carry it.
* **First written 2026-09-19T01:47:05.147Z**, so any all-time rate over it is
  cut at that date or it measures when we began looking.

`--periodic-only` selects it; the default stays the superset.

### 5e. Five defects in version 1, and a self-test that never reached its subject

| # | defect | repair |
|---|---|---|
| 1 | the header said it never selects `json` whole; `rows()` was `SELECT ts, json`, pulling 27.9 MB of `model_gateway` and 2.8 MB of `route` into Python | a NAMED-KEY projection, `json_extract(json_extract(json,'$'), '$.k')`, which resolves both shapes (verified offline, both ways) |
| 2 | `--since` was DEAD CODE: `read()` called `rows(..., None)` and filtered in Python, so the careful `Z`-trap bound never executed and the printed `query:` line never showed it | the bound executes; a comment explaining a clause that does not run is worse than no comment |
| 3 | the TOTAL row summed `warm`/`bad` over EVERY hour while the rows above were inner-life hours only -- live it printed `warm 31547` over a column summing to **614**, a 51x discrepancy inside one table | TOTAL sums the table's own hours, with the all-window figure printed separately and labelled a different population |
| 4 | `hours = sorted(set(refused) \| set(passes))` dropped an hour with ticks but neither -- live **07Z: 15 ticks, 0 passes, the day's lowest liveness**, the most informative hour in the window | the table is keyed on every hour with a TICK |
| 5 | `reasons[h][str(payload["admission"])]` printed verbatim, and `admission` is not a declared closed vocabulary; it was absent live so nothing could print, which is luck, not a guard | values are matched against a declared set and anything else prints as `<unprintable: N chars>` |

And the self-test: it called `read(..., min_hours=2)` on a **two-hour**
fixture, so `spearman` returned None for n < 3 and both rho printed
`undefined` with rc 0. **It asserted the table arithmetic and never once
exercised the correlation**, which is the part the script exists for -- a test
that cannot reach its subject passing for the wrong reason. The fixture now
has a third hour (ticks only, no pass and no edge: live 07Z in miniature), the
correlation computes (`rho = -0.500` on the fixture), and `rc == 0` is
asserted.

### 5f. Two of gx10-1's readings that correct this file's own prose

**The double-encoding figure was dated.** This file and the script said "about
5.2 percent of `model_gateway` rows". `model_gateway` is now **100 percent
double-encoded: 53,298 of 53,298**, `json_type(json)='text'` on every row.
Results 72's 28,041 was 5.2 percent *of the ledger* when it was measured, not
of this source, and every row written since is this shape -- a constant quoted
from a results file three weeks after it was taken. The handling was right and
stronger than claimed; the number was wrong. Unwrapped method census:
`stream_turn` 27,515, `complete_json` 13,545, `embed` 11,846, `complete` 392,
no NULL bucket.

**`$.why` and `$.effects` are OURS, and may be censused by value.** gx10-1
withheld them under the privacy rule pending this decision, which was the
right default. Read at the writer by AST rather than by grep, every `Trigger`
in `inner_life.py` takes a `why` that is a literal of ours -- `'the
conversation ended'`, `'the briefing filled'`, `'the cap cleared'`, and
`f'restless {r.restless:.2f} and quiet'`, whose only variable part is a float.
No path puts Ryan's words there, and `effects` keys are `INNER_LIFE_KINDS`
names with integer values. **Decision: census both by value.**

One thing does not add up and is recorded rather than smoothed: the four
observed `why` lengths are 22/28/15/19, and 22, 19 and 15 match three literals
exactly, but **today's quiet `why` is 23 characters** (`restless 0.60 and
quiet`), not 28. The 28-character value with n = 51 matches no literal in the
current tree, so the rows carry an older spelling of that string. Anything
grouping by `why` across this window is grouping two spellings of one trigger,
and the census must be by VALUE, which is what will show it.

### 5f-bis. CORRECTION: the 28-character `why`, and my prediction for step 0

I guessed the unmatched 28-character string was an older spelling of the quiet
trigger's `why`. **Wrong.** gx10-1 censused by value: it is
`'something new is in the room'`, n = 51, trigger `scene_change` -- the
trigger step 0 of this very task disabled. I could not find it among the
current literals because I had removed it from the tree an hour earlier.

The reasoning survives the wrong answer and is worth keeping for it: a census
by VALUE shows this and a census by LENGTH hides it, and reading the current
literals and stopping hides it too. **A literal deleted from the tree is still
in the store, and the deletion is exactly what makes it unfindable by
reading.** My error was attributing an unmatched string to the nearest
surviving candidate instead of saying "this matches nothing, census it".

The full census, denominator 167, `source='route'`,
`$.event='mind.inner_life'`:

| n | why | trigger | first .. last |
|---|---|---|---|
| 96 | `the conversation ended` | `conversation_ended` | 06:01:04.877Z .. 19:13:49.808Z |
| 51 | `something new is in the room` | `scene_change` | 15:12:27.695Z .. 21:25:04.882Z |
| 18 | `the cap cleared` | `quiet_pressure` | 16:13:45.109Z .. 21:22:04.767Z |
| 2 | `the briefing filled` | `briefing` | 18:23:01.715Z .. 20:17:19.729Z |

**AND THIS CORRECTS THIS FILE'S OWN PREDICTION FOR STEP 0.** Section 1
recorded that `scene_change` was 9 of 13 rows in the first live hour and that
the faculty might go near-silent without it. Over the full 167 rows
`scene_change` is **51, or 30.5 percent**: step 0 removes about a third of the
faculty's firings, not its voice. The 9-of-13 was a true reading of a 13-row
window taken before the faculty had run a day, quoted forward as if it were
the population -- the base-rate rule pointed at my own prediction. The
outcome is milder than predicted and in the same direction.

**AND THE RESTLESS-AND-QUIET TRIGGER HAS NEVER FIRED: ZERO ROWS of
`restless {x} and quiet` in the faculty's whole life.** The 18
`quiet_pressure` rows all carry `'the cap cleared'`, which is `_cap_cleared`
passing a pending trigger through -- so `quiet_pressure 18` in the trigger
column is the cap closing an episode under that label, NOT the restless path
working. Anyone reading that column as the quiet trigger firing would be
reading the cap.

So post-189 the faculty's live triggers are `conversation_ended` (96) and
`briefing` (2), with the quiet path unexercised. That is a sharper statement
than step 0 set out to make and it belongs here rather than in a message.

### 5g. What the read is still owed

The question of 186 section 9b is **open, not answered**. The next run is
`--periodic-only` over a window with enough hours, reading the dwell fraction
against periodic liveness, with the conversation confound named. That is a
measurement, not a repair, and it is **routed to the planning session** rather
than numbered here.

## 6. The reverse-applies

`bench/189/reverse_apply.py`, log at `bench/189/reverse-apply.log`. The brief
asked for three; there are **six**, because step 0b and step 1 each span two
files and a shared restore has to be split by test set to say which claim it is
reproducing.

| step | file restored to pre-189 | sanity line (must differ) | result |
|---|---|---|---|
| 0 | `inner_life.py` | `armed[TRIGGER_SCENE] = ...` 2 -> 1 | 3 failed, REPRODUCED |
| 0b | `four_gates.sh` | `^      exit 95$` 0 -> 1 | 6 failed, REPRODUCED |
| 0b | `job_grid.py` | `grid: KILLED -- ` 1 -> 0 | 2 failed, REPRODUCED |
| 1 | `inner_life.py` | `idea_default_moment` 2 -> 0 | 6 failed, REPRODUCED |
| 1 | `deliver.py` | `if not subject.strip():` 1 -> 0 | 3 failed, REPRODUCED |
| 2 | `inner_life.py` | `_rows_since_sql` 2 -> 0 | 2 failed, REPRODUCED |
| 0c | `push_gate.sh` | `^CODE_SUBTREES=.*console` 1 -> 0 | 2 failed, REPRODUCED |

**7 of 7 reproduced; 0 still green.**

Four clauses of the harness earn their place, each from a named fault:

* **A precondition that the base blob DIFFERS from the working file**, so
  running it after 189 lands fails loudly instead of measuring one tree twice.
  **It fired on the harness itself**: the first version read the pre-189
  source from `HEAD`, which is right only while 189 is uncommitted, and the
  moment steps 0-2 were committed it refused with "HEAD and the working tree
  are identical ... this harness would measure one tree twice". That is 178's
  fault caught by the clause written to catch 178's fault, on the instrument
  rather than on the subject. The base is now `--base <ref>` and the run is
  `--base origin/main`. (And the flag's first version did not CONSUME its
  value, so `origin/main` was read as the repo path -- "not a repo root:
  .../origin/main". A flag whose value is not consumed is a positional
  argument wearing a flag's clothes.)
* **A sanity line either side that must differ.** 178's harness ran
  `git stash push ... || git checkout HEAD~1 -- ...`, the stash succeeded, the
  fallback never ran, and both halves measured the same tree -- an honest count
  of the wrong tree, printed as a tidy +0.
* **A post-condition that names its comparison state.** 189's subjects are
  uncommitted, so `git diff --quiet` would report "it did not come back clean"
  on a perfectly restored tree (164's fault). It asserts the bytes equal the
  snapshot AND that `git diff` on the path is byte-identical to what it was
  before the arm, printing which it saw -- every arm here reports a **DIRTY**
  baseline, correctly.
* **No `-q`.** `pyproject.toml:55` already carries one and a second makes
  `-qq`, which suppresses the summary line.

One arm **passed on the pre-189 source and is recorded as such**:
`test_THE_WINDOW_BOUND_IS_IN_THE_SQL_and_a_string_at_cannot_pass_it`. Correct
-- the Python `_float` path already handled every shape. It is a guard for the
new SQL, not a reproduction of a defect, and calling it a reproduction would be
the same overstatement this section exists to avoid.

---

## 7. The 4.1 note

The prose edit in section 4.1 is the one the brief asked for and nothing
further; the planning session owns that file's prose and the rest of the change
here is the audit row. The 4.1 row keeps **LIVE** and records: three triggers
not four, with 75's return path; an IDEA with an unknown moment kept under
`any` and counted `idea_default_moment`; the subject as the only refusal; and
the budget query's window and predicate ahead of its limit.

## 8. What is owed after this

* gx10-1 publishes by a gated restart (the grid consulted and PRINTED, never
  held) and re-reads the first hour: IDEAs by outcome (kept known, kept
  default, refused no subject), the agenda rows with origin `inner_life`
  counted, the budget series.
* gx10-1 runs `bench/189/admission_correlation.py` and writes section 5's
  verdict sentence with its n.
* **Routed to the planning session, not numbered here:** `last_pass_at`'s
  missing predicate (section 4d); a launcher default so a watcher captures its
  output by construction (gx10-1's third instance of blinding its own
  instrument); and a reconciliation helper that refuses to report a delta it
  did not measure on two demonstrably different trees (my own, section 6's
  second clause). All three are repairs at the layer that makes the mistake
  unreachable, which is why they are not CLAUDE.md lines.

## 9. The receipt, and what landed

`gates189`, a transient `--user` unit with an absolute path and
`WorkingDirectory=/home/ryan/repos/Hexapod`, taken on a clean tree
(`dirty-lines-before 0`, `dirty-lines-after 0`):

```
RECEIPT start 2026-10-15T20:06:46Z
HEAD  e771ff120b1e9611e8687115f5a1bc5b60d54cbe
TREE  7ed25f1ce28451ddcf94032cfb3dc7ee4b80b4d0
RECEIPT end   2026-10-15T21:06:45Z
sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0
```

Read from the receipt log's own anchored lines, never from `systemctl show`
on a `--collect` unit, which returns defaults once the unit is reaped.

Four readings inside it that are worth more than the verdict:

* **The grid's first appearance in an artefact on this box**, and it PRINTS:
  `grid: verdict CLEAR (declared outage: none)`, with the next model fire
  (`briefing_fetch`, 22:17:00Z, in flight to 22:25:00Z) **outside** the
  20:06:46Z -> 21:31:46Z window. Under decision 77 a non-clear verdict would
  have named its casualties and the receipt would have run anyway.
* **`MIDGATE PASS test: own-cgroup=2 on attempt 2 of 20 after 3s`.** The
  census saw this receipt's own pytest (`uv run pytest` at argv[0..2], and the
  inner `.venv/bin/python .venv/bin/pytest`), so the ten bracketing zeros are
  readings and not arithmetic over an empty candidate set -- the
  structurally-zero denominator named in CLAUDE.md, shown non-zero in the real
  window rather than only under test.
* **The NVRM window has a non-zero denominator**: `nvrm-in-window 0` beside
  `kernel-lines 2` in-window and `1620 since boot by the SAME --since
  mechanism`. A zero from a bound that works.
* **The module-skip census**: 34 tests uncollected by `make test`
  (`test_perception_sev.py`, cv2), all 34 run by the fifth gate `test-overlay`
  and counted there. 8803 passed, 24 skipped, 2 deselected, 1 xfailed.

**On origin** after `tools/push_gate.sh --push-docs-union
7ed25f1ce28451ddcf94032cfb3dc7ee4b80b4d0`:

| pre-rebase | landed | commit |
|---|---|---|
| `eaa3d95f` | **`d5a40877`** | steps 0-2 |
| `e771ff12` | **`9b45d0d0`** | step 0c |

Both confirmed by `git merge-base --is-ancestor <hash> origin/main` after a
fetch, which is what "landed" means; the pre-rebase hashes are cited as what
they are.

**Origin moved under the receipt** (`4048b444`, the planning session's
rulings), which is exactly the one case the docs-union route exists for: the
incoming span was three paths (`CLAUDE.md`, the handoff, brief 192), 0 read
dependencies, and all **twelve** code subtrees -- `console/` among them, for
the first time, by this task's own step 0c -- compared byte-identical by tree
hash to the receipted tree. The union lint ran under both uv guards and wrote
no venv into the tree.

### 9a. The planning session's four rulings, as built

1. **The `--force-window` deviation accepted** with the agreed sequence
   (section 2.0): gx10-1 stops passing the flag and strikes its line-30
   comment, after which the argument is removed outright by whichever brief
   touches the gate next. Here it is already accepted-and-ignored with a
   printed note.
2. **`last_pass_at`'s missing predicate (section 4d) is 192 step 0**, not
   scope widened into this task. Consequence for 192: it now serves
   personality.md 4.1, so its brief and results need the section line and an
   audit-row move, or `record_check.py` reds both boxes' next receipt from the
   prose side.
3. **The "a closed set in a prompt is a request, not a constraint" finding and
   `MOMENT_ANY` as the default both accepted as built** (sections 3a and 3c).
   The keep is the load-bearing half; the frame's line is the cheap half that
   had already been there 4.5 hours before the three refusals.
4. **6.3 stays unmoved** for the reason given in section 7: nothing this task
   changed alters what the agenda does with an idea once it holds one.
