# Results 192: instruments that cannot be blinded at the keyboard (gx10-2)

Brief: `docs/tasks/192-instruments-that-cannot-be-blinded-at-the-keyboard.md`
(the planning session, 2026-10-15). Box: gx10-2. No publish.

**Serves `docs/architecture/personality.md` sections 4.1 and 5.2** for steps 0
and 0a; the tools in steps 1-3 serve no section. **The 4.1 audit row MOVED**
(the inner life's mulling turn, still LIVE) to record `last_pass_at`'s
predicate and why the repair is larger than the brief's one keyword. **The 5.2
row's note is gx10-1's to move at the publish**, per the ruling, carrying the
first non-empty `$.drives` row's key count -- a count this box cannot take,
because the row does not exist until the builder runs on a live store. A second, smaller
correction went with it: the knob table's `BRAIN_MIND_INNER_LIFE` row said
"its four triggers" and 189 made them three, which is a stale claim in the
audit and is now dated.

## 0. What this file claims, and what it does not

It claims three things built and driven on this box: a predicate, a launcher
and a reconciler. It claims the two faults in the brief's "Why" are now
unreachable **through these tools**, not that they are unreachable everywhere
-- a receipt armed by hand still can be blinded, which is why step 3 is a
wiring line with a test and not a sentence.

It claims nothing about the live store. This box has no `hexapod.db` and must
never have one; every reading below is offline.

## 1. Step 0: `last_pass_at` counts passes, not refusals

### 1a. The fault, and its direction

189 found it and routed it rather than widening its own scope. Before this,
`last_pass_at` ran `_rows_since(store, now - IDEA_WINDOW_S, limit=1)` with no
predicate, so post-186 -- when every refused tick writes a `capped` row -- it
answered with **the newest row of any kind**.

The direction is what makes it worth fixing. A refusal is written while the
faculty is *idle*, and `QUIET_MIN_GAP_S` is measured from whatever this
returns, so the stale stamp **suppresses the quiet trigger exactly when the
robot has been doing nothing**. It is 186's fault mirrored: that one made a
capped hour cap itself harder the more it was asked; this one stops the
faculty getting started.

### 1b. It is NOT the one keyword the brief asked for, and that is the finding

`needs_run_id=True` alone, left beside the old `limit=1`, **swaps a mild fault
for a worse one.**

`_rows_since`' division of labour (189 step 2, its own docstring) is that the
SQL predicate is deliberately CONSERVATIVE -- `json_extract(json,'$.run_id')
IS NOT NULL` -- while the Python filter is EXACT, `bool(row.get("run_id"))`.
They agree on every row today and disagree on a `run_id` of `""` or `0`. Under
`limit=1` the single row SQL returns is then discarded by Python and the
function returns `None` -- and `None` does not mean "no recent pass", it means
**never**:

```python
last = r.last_pass_at
if last is None or (now - last) >= QUIET_MIN_GAP_S:   # inner_life.py:367-368
```

So one degenerate row would un-gate the trigger completely. The repair drops
`limit=1` back to the default and takes the first SURVIVOR, keeping both
filters: the Python one because it is the authority, the SQL one because it is
what stops 500 window rows being eaten by `capped` rows, which was 189 step
2's whole finding.

No writer produces such a row today -- `_row` omits `run_id` on a refusal and
`inner_life.py:1003` is the only site that sets it, read at the writer rather
than assumed -- so this half is a guard against the writer changing, and the
test says so in its own name and docstring rather than implying a bug was
fixed.

### 1c. The three arms, and the reverse-apply

`tests/rules/test_inner_life.py`, 55 -> 58:

| arm | what it pins |
|---|---|
| `test_A_REFUSAL_AFTER_A_PASS_DOES_NOT_MOVE_THE_LAST_PASS_STAMP` | a pass 900 s old, a refusal 60 s old, the answer is 900 -- with a CONTROL deleting the pass so the 900 cannot be a number produced by accident |
| `test_THE_QUIET_TRIGGER_IS_GATED_FROM_THE_PASS_and_not_from_the_refusal` | the CONSUMER, through `take_readings` and `choose_trigger`: the trigger is due and fires |
| `test_A_FALSY_RUN_ID_DOES_NOT_ERASE_THE_LAST_PASS` | `""` and `0`, the clause-disagreement above |

The second exists because a unit test written beside a fix agrees with the
fix; `QUIET_MIN_GAP_S` is the only thing `last_pass_at` exists for, so the arm
that can disagree is the one that drives the trigger.

`bench/192/reverse_apply.py --base HEAD`, with the pre-192 source restored:

```
sanity `grep -c needs_run_id=True,`  post-192 2  ->  pre-192 1
REPRODUCED  3 failed, 3 warnings in 0.72s
1 arm(s), 1 reproduced, 0 still green
```

All three fail on the pre-192 source and the file comes back byte-identical
with its `git diff` unchanged (baseline DIRTY, correctly reported as such).

**The harness is the third copy of this shape** (152/164's, 189's, this).
That is the signal it should become `tools/reverse_apply.py` with the arms as
data -- a harness retyped per task is where a clause gets quietly dropped.
**Routed to the planning session, not built here**, for the same reason 189
routed `last_pass_at` instead of fixing it in flight.

### 1d. THE POPULATION THIS FIX IS ABOUT: the quiet trigger has NEVER FIRED

Measured by gx10-1 after step 0 was built, censused by value over all 167
`mind.inner_life` rows: **`restless {x} and quiet` has ZERO rows.** The
restless-and-quiet trigger has not fired once in the faculty's whole life.
The 18 `quiet_pressure` rows all carry `'the cap cleared'` -- `_cap_cleared`
passing a pending trigger through -- so that column is the cap closing an
episode, not the quiet path working.

`last_pass_at` exists for exactly one caller, the gap clause of that trigger.
So **step 0 repairs a path with no live firings**, and section 1a's sentence
("suppressing the trigger exactly while the faculty is idle") is a statement
about the MECHANISM that has never yet been exercised in production. That
distinction is 178's lesson aimed at this brief: a rule written about a
population is not yet a reading of which population is in the store today,
and the honest claim is the mechanism, not an outcome.

**AND THERE IS A HYPOTHESIS HERE THAT MUST NOT BE STATED AS A FINDING.** The
trigger needs BOTH clauses:

```python
if r.restless >= QUIET_FLOOR:            # 0.6
    last = r.last_pass_at
    if last is None or (now - last) >= QUIET_MIN_GAP_S:   # 1800 s
```

The bug fixed here could be *why* it has never fired: with 119 cap rows
written across the day, the unpredicated `last_pass_at` returned a refusal's
stamp that was usually well under 1800 s old, so the second clause would have
refused almost continuously. If that is the cause, this fix is not a latent
repair at all -- it is what lets the quiet trigger fire for the first time,
and gx10-1's next publish should be watched for a `quiet` row that has never
appeared before.

**It could equally be the first clause**, if `restless` never reaches 0.6.
Nothing in these rows distinguishes the two, because a trigger that does not
fire writes nothing.

**AND THE DISCRIMINATING READ DOES NOT EXIST -- NOT LIVE, NOT ANYWHERE.** I
named the `restless` level series in `mind.drives` as the cheap discriminator
and said it only exists live. It does not exist at all. gx10-1 censused it:
**`$.drives` is an object with ZERO KEYS on all 3,103 `mood_history` rows**,
2026-09-06T22:50:27Z to 2026-10-15T21:54:03Z, the entire life of the table,
with four sibling keys (`$.v`, `$.a`, `$.label`, `$.bored`) populated
3,103 of 3,103 as the control -- a field that exists and was never filled,
not a reader looking in the wrong place. The only reading anywhere is the
`state.mind.drives` row, which is keyed by name and has no history: one
instantaneous sample, `restless: 0.0`, against a floor of 0.6.

One sample of a decaying quantity cannot say whether it ever crosses, so the
floor is NOT thereby established as the answer; calling it one would be this
file's own 9-of-13 fault with n reduced to 1.

**So the hypothesis above is UNFALSIFIABLE FROM THE RECORD, and that is a
finding about the instrument, not about the drive.** After gx10-1's publish,
a `quiet` row appearing says the conjunction fired; a `quiet` row NOT
appearing says nothing about which clause refused. This fix is load-bearing
or latent and **the record looks identical either way** -- which is precisely
the shape of the `last_pass_at` bug itself: a wrong value no reading could
expose.

**THE REPAIR, WITH ITS MECHANISM CORRECTED.** gx10-1 proposed a one-line
change to the `mood_history` writer. Read at the writer, that is wrong and
the conclusion still right: `mood.py:1272` ALREADY writes
`"drives": dict(state.get("drives") or {})`. The empty object comes from
`mood.py:595`, which initialises `"drives": {}`, and `:1208-1209`, which
fills it only `if inputs.drives is not None` -- and the builder at
`mood.py:1062` constructs `MoodInputs(...)` **without `drives=`**, so it
takes the field's `None` default on every tick. `MoodInputs.drives`
(`:825`) is a declared field with NO PRODUCER: the `Gate.decide`-has-no-caller
family, in a dataclass default.

The fix is therefore at the BUILDER -- read `state.mind.drives`' `levels` and
pass them -- not at the row writer, and it needs a test that drives the
caller rather than the helper. Thirty-nine days are lost and unrecoverable;
the fortieth need not be.

**NOT TAKEN INTO 192 HERE.** It is not among this brief's steps, it changes a
live writer on the box that publishes, and it serves a personality.md section
that would need its own audit row. A peer's view that it belongs in this
brief is a view about scope, and scope is the planning session's -- the same
reason 189 ROUTED `last_pass_at` instead of fixing it in flight, which is why
this brief has a step 0 at all. Routed with the mechanism above and the note
that the cheap moment to include it is before `gates192` starts.

This is the same shape as 189's `REFLECTIVE_EXPIRED` finding: a thing that
could not fire while something upstream was full, where freeing the upstream
is what makes it reachable.

## 1e. Step 0a: the mood row gets its drives

Ruled into this brief at 22:0xZ rather than deferred, so it costs one receipt
instead of two. The finding is gx10-1's and section 1d above carries the
census; this section is what was built.

**The repair is one argument, and it is not where it was first proposed.**
gx10-1's first shape was a one-line change to the `mood_history` writer. Read
at the writer, that would have changed nothing: `mood.py:1272` already writes
`"drives": dict(state.get("drives") or {})`. The chain is

* `:595` initialises `state["drives"] = {}`,
* `:1208-1209` fills it only `if inputs.drives is not None`,
* and the builder at `:1062` constructed `MoodInputs(...)` **with no
  `drives=` argument**, so the field took its `None` default on every tick
  ever run.

`MoodInputs.drives` (`:825`) was a declared field with **no producer** --
`Gate.decide`-has-no-caller, hiding in a dataclass default, where nothing
raises and nothing is logged. The builder now reads `state.mind.drives` (where
`residents.drives_tick` writes `{"ts", "levels", "chronic"}`, read at that
writer rather than assumed) and passes the levels.

Three details that are decisions, not incidentals:

* **The row is named `"mind.drives"` in full** even though `state_key` would
  prefix a bare `"drives"` identically. The bare spelling is exactly what made
  `read_state(store, "room_now")` read `state.mind.room_now`, a row nothing
  writes, in task 142.
* **An empty `levels` dict is passed as `None`, not as `{}`.** `{}` means the
  drives engine wrote nothing; passing it through would overwrite a real
  reading with an absence and let `drives.chronic` average it, which relocates
  the fault rather than ending it. An arm pins this.
* **It fails open**, like every other source in that builder, so with no
  drives row the behaviour is byte-for-byte the pre-192 one. That is what
  makes it safe on a box whose unit restarts into the working tree.

**A SECOND CONSUMER WAS READING THE EMPTINESS ALL ALONG**, and it is worth
recording because nothing about it looked broken: `drives.chronic`
(`drives.py:191`) takes a time-weighted mean over `row.get("drives") or {}`
across seven days of `mood_history`. For 39 days it has been averaging empty
dicts and returning a number. The zero-that-means-absent family, in a
statistic.

**The test drives the caller, as the ruling required**, and it has to: a test
against `history_row` would have agreed with the fix and could never have
found the fault, because `history_row` was always correct. The arm calls
`mood.tick(store, AT)` with **no `inputs=`** -- the production path, the only
one that exercises the builder -- and reads the row back out of the ledger
rather than trusting a helper's return value, asserting the four siblings are
still present so it cannot pass by the row changing shape.

Reverse-apply, `bench/192/reverse_apply.py --base origin/main`:

```
step 0a the mood builder never passes drives, so $.drives is {} for ever
  sanity `grep -c read_state(store, "mind.drives")`  post-192 1  ->  pre-192 0
  REPRODUCED  1 failed in 0.22s
    FAILED tests/rules/test_mind_mood.py::test_THE_TICK_WRITES_A_NON_EMPTY_DRIVES_OBJECT
2 arm(s), 2 reproduced, 0 still green
```

Only the `tick` arm is listed for this step, deliberately: the two
failing-open arms pass on BOTH trees by design, because an absent drives row
gives `{}` either way. An arm whose every test reddened here would mean the
fail-open guarantee had been broken by the fix.

**Thirty-nine days are lost and unrecoverable.** What this buys is the
fortieth, and with it the discriminator section 1d says does not exist: once
the series is written, `restless >= 0.6` becomes a count with a denominator
and step 0's hypothesis becomes a query instead of an argument.

### 1f. ANSWERED 2026-10-16: it is the floor, so step 0's fix is LATENT

Section 1d said the hypothesis was unfalsifiable from the record because no
`restless` series existed. Step 0a built one, it went live with gx10-1's
02:11:48Z restart, and the series began at 02:26:50Z. gx10-1's first read:
**`$.drives.restless` peaks at 0.2058 against a `QUIET_FLOOR` of 0.6.**

So of the two candidate suppressors, it is the **first clause**, not the gap
clause: the trigger could not have fired whatever `last_pass_at` returned.
**192 step 0 is a latent repair**, not the thing that lets the quiet trigger
fire, and section 1d's "load-bearing or latent" is now decided against
load-bearing. The fix is still right -- a reader that answers "never" when it
means "no recent pass" would un-gate the trigger the day the floor is
reached -- but it buys nothing today and this file should not imply otherwise.

**CORRECTED 2026-10-16 by task 200's read: the floor is REACHABLE, and
"latent" was right about that window and wrong as a property.**
`restless_level` ramps over `RESTLESS_AFTER_MIN` 75 to `RESTLESS_FULL_MIN` 210
minutes, so 0.6 needs **156 minutes** of disengagement outside quiet hours;
gx10-1's 0.2058 peak is **102.8 minutes**. The honest statement is *not yet
reached*, not *cannot be reached* -- about two and a half hours of a waking
day with nobody engaging would clear it. (And at night the question does not
arise at all: `restless_level` returns 0.0 outright in quiet hours, which 200
names as the one gate that destroys the quantity rather than opposing it.)

**The reading is young and I am not calling the floor unreachable.** It is one
short window on a quiet night in an empty house, and `restless_level` is a
function of `last_engaged_at`, so the population that matters is a day with
him in it. What changed is not the answer but the ability to have one: the
question is a count with a denominator from here on, which is exactly what
step 0a was for.

## 2. Step 1: `tools/arm_watcher.sh`

### 2a. What is made unreachable, and how

| clause | the form it kills | the mechanism |
|---|---|---|
| 1 | `> /dev/null 2>&1` | `StandardOutput=`/`StandardError=` are UNIT properties, both the same file |
| 2 | any redirection or `&` in the command | the command is exec'd, **never** `sh -c`'d, so those are ordinary argv words |
| 3 | a `sleep` loop that dies with its shell | `RuntimeMaxSec=`, the manager's ceiling, required |
| 4 | a killed watcher reading like a quiet one | the unit's own `ExecStopPost` writes `DONE` or `LOST MEASUREMENT` |
| 5 | a live writer's file in the worktree | the log must resolve under `~/bench-archive/`, refused otherwise |
| 6 | gates157's exit 127 | absolute program path plus an explicit `WorkingDirectory` |
| 7 | "it started" from `systemd-run`'s exit | the FIRST LOG LINE is read before the launcher returns |

Clause 2 is the load-bearing one. Clause 1 alone is a rule about where the
streams point; clause 2 is what makes it impossible to argue with.

### 2b. Driven, three ways

**Completes** (`aw-completes2`):

```
ARM_WATCHER START unit=aw-completes2 at=2026-10-15T21:18:45Z ceiling=60s workdir=/home/ryan/repos/Hexapod
ARM_WATCHER ARGV /home/ryan/repos/Hexapod/.venv/bin/python -c ...
the unit woke and wrote this
and then finished
ARM_WATCHER DONE unit=aw-completes2 result=success exit=exited status=0 at=2026-10-15T21:18:47Z
```

**Dies at the ceiling** (`aw-dies`, ceiling 2 s against a 300 s sleep):

```
I am going to be killed by the ceiling
ARM_WATCHER LOST MEASUREMENT unit=aw-dies result=timeout exit=killed status=TERM at=2026-10-15T21:18:59Z
```

`--status` reads them back as exit 0 and exit 1. The two are distinguishable
in the morning without the journal, which is the whole point.

**The blinding form, as the command** (`aw-blind`), with the launcher's own
stdout sent to `/dev/null` for good measure:

```
ARM_WATCHER ARGV ... \> /dev/null 2\>\&1 \&
THIS LINE SURVIVED the redirection attempt
argv the program was handed: ['>', '/dev/null', '2>&1', '&']
ARM_WATCHER DONE unit=aw-blind result=success exit=exited status=0
```

The redirection arrived as four argv words and the output still landed in the
log. That is gates188's fault attempted deliberately and failing.

### 2c. Two faults the DRIVES found that reading did not

**The terminal line never ran, and a success read as LOST MEASUREMENT.** The
first version passed `--property=ExecStopPost="/bin/sh -c ${FRAGMENT@Q}"`.
Bash's `@Q` emits `$'...'` quoting; systemd does not speak it. The unit logged
`/bin/sh: 0: -c requires an argument`, no terminal line was written, and
`--status` then reported a perfectly successful run as **LOST MEASUREMENT** --
a false negative in the one instrument whose entire job is telling a dead
watcher from a quiet one. Repaired by not quoting a program into a string at
all: systemd execs this same file with `--end --unit X --log Y`, three plain
arguments, and `$SERVICE_RESULT` comes from systemd's own environment.
Whitespace in the log path is now refused rather than quoted, because a
quoting scheme that must be right in two parsers at once is exactly what
failed.

**A program name that is also a shell builtin resolved to a path that does not
exist.** `command -v echo` answers `echo`, because it reports the BUILTIN, and
the resolver then produced `$WORKDIR/echo`. Every such name -- `echo`, `test`,
`true`, `kill`, `printf` -- would have died as exit 127 inside a `--collect`
unit, which is gates157's reading exactly. `type -P` asks the question
actually being asked: a file on PATH, because systemd execs a file and has no
shell to find a builtin in. Found by a test arm.

A third, smaller: the first resolver left `.venv/bin/python` RELATIVE, because
`command -v` returns a name containing a slash unchanged. It ran only because
the caller's cwd happened to equal the unit's `WorkingDirectory` -- clause 6
defeated by the check written to enforce it, visible in the log's `ARM_WATCHER
ARGV` line and nowhere else.

### 2d. The tests stub `systemd-run`

`tests/test_arm_watcher.py`, 22 arms, **every one with the launcher stubbed**.
Brief 180's first end-to-end arm pointed the real gate script at the real tree
and launched the whole suite from inside the suite, twice; a test of a script
whose success path starts real work stubs the work and asserts the stub was
CALLED. The three real drives above were taken by hand and are recorded here
rather than in the suite, because arming a transient unit from inside a test
would put a process in the box census during the other box's receipt.

## 3. Step 2: `tools/reconcile_collection.py`

### 3a. The two refusals

```
$ python3 tools/reconcile_collection.py HEAD HEAD
REFUSING: the two refs name the SAME TREE OBJECT.                        exit 3

$ python3 tools/reconcile_collection.py <a> <b> --sanity brain/.../inner_life.py
sanity brain/src/brain/mind_loop/inner_life.py   same  (51635e01 -> 51635e01)
REFUSING: a sanity path reads IDENTICALLY on both sides                  exit 4
```

The first is 178's fault made unreachable: a tree against itself is 0 by
construction, and that 0 is indistinguishable from a switch that did not
happen. The refusal is on the TREE and not the ref spelling, so an empty
commit -- a different commit, an identical tree -- is caught too.

**The second refusal caught the operator on its first real use.** Reconciling
189's own landing I passed `origin/main~2 origin/main~1`, which is the
push-gate commit and not the one that added the tests; the sanity paths read
identical and the tool refused. Then it refused again, because origin had
moved under me when gx10-1 landed 190 and the relative refs now named
different commits. The lesson is the tool's: **a `~N` ref is not a stable
name while origin moves**, and the run that worked named explicit hashes.

### 3b. The positive arm, over 189's own landing

```
$ python3 tools/reconcile_collection.py 4048b444 d5a40877 \
      --sanity tests/rules/test_inner_life.py --sanity brain/.../inner_life.py
sanity tests/rules/test_inner_life.py            DIFFERS  (aa0566e6 -> db4ec55a)
sanity brain/src/brain/mind_loop/inner_life.py   DIFFERS  (0c1536a3 -> 51635e01)

base 4048b444: 8812 collected over 313 file(s)
  imports from  /dev/shm/reconcile-.../base/brain/src/brain/__init__.py | .../mind/...
head d5a40877: 8827 collected over 313 file(s)
  imports from  /dev/shm/reconcile-.../head/brain/src/brain/__init__.py | .../mind/...

PER-FILE DELTA (only files that moved):
    +12  tests/rules/test_inner_life.py  (43 -> 55)
     +2  tests/test_job_grid.py  (47 -> 49)
     +1  tests/test_four_gates.py  (73 -> 74)

NET +15  (8812 -> 8827)
  the per-file deltas above sum to exactly this; nothing is unexplained
```

24.7 s. Three design points earn their place in that output:

* **Both refs are `git archive`d side by side**, never checked out and never
  stashed. There is no switch that can fail to happen, which is 178's
  mechanism removed rather than guarded.
* **`-o addopts=` clears the ini flags and they are re-passed by hand.**
  `pyproject.toml:55` carries `-q`, so a tool adding its own runs at `-qq` and
  loses the summary -- the doubling that read ZERO on both sides of a 187
  reconciliation and reconciled to a tidy +0. The total is asserted non-zero
  before any delta prints.
* **It says where it imported from**, and both sides resolve inside their own
  extraction. A run that resolves the live tree through the venv's `.pth`
  files passes for the wrong reason.

The per-file read is the point and the net is a consequence: 183/185's
8,748-against-8,750 was explained by one plausible story and was really -12,
+6 and +4 across three files. The tool refuses to let the two disagree -- if
the per-file deltas do not sum to the net it exits 5 and says so.

### 3c. The tests

`tests/test_reconcile_collection.py`, 9 arms over a throwaway git repo built
in `tmp_path` with real commits. Its `pyproject.toml` carries `addopts = "-q"`
**on purpose**, so the flag-doubling repair is really exercised. The head
commit adds one test and removes one, so **the net is zero while two files
moved** -- the case a net-only reader calls "nothing changed".

### 3d. Both tools used on this brief's own pre-check

The whole-tree pre-check was ARMED BY THE LAUNCHER, which is the only honest
way to claim it works:

```
$ tools/arm_watcher.sh --task 192 --unit pre192 --ceiling 1800 -- make test
first    /home/ryan/.local/bin/uv run python tools/row_keys_lint.py
ARM_WATCHER DONE unit=pre192 result=success exit=exited status=0 at=2026-10-15T21:39:29Z
8837 passed, 24 skipped, 2 deselected, 1 xfailed, 264 warnings in 514.00s
0 anchored FAILED / ERROR
```

And the reconciler was then pointed at this brief's own commit, which is where
it earned its keep twice over:

```
    +22  tests/test_arm_watcher.py  (0 -> 22)
     +9  tests/test_reconcile_collection.py  (0 -> 9)
     +3  tests/rules/test_inner_life.py  (55 -> 58)
NET +34  (8829 -> 8863)
```

**The net alone would have been a trap here.** 189's receipt test gate read
8803 and this pre-check reads 8837, a difference of +34 -- and this commit's
own additions also total exactly 34. Two unrelated 34s. A net reader would
have matched them to each other and been right by luck; the per-file read
shows the three files that moved and no fourth, which is the only form of
that answer worth anything. That is 183/185's 8,748-against-8,750 in
miniature, caught by the tool written for it on the same day.

## 4. Step 3: the wiring

`tools/four_gates.sh` now carries the gx10-2 launch line in its header, with
`tests/test_arm_watcher.py::test_FOUR_GATES_NAMES_THE_LAUNCHER_IN_ITS_OWN_HEADER`
asserting it is there **and** that every flag it spells is one the launcher
actually parses:

```
tools/arm_watcher.sh --task <NNN> --unit gates<NNN> --ceiling 5100 \
    -- tools/four_gates.sh --window-minutes 70 ~/bench-archive/<NNN>/gates<NNN>
```

The test checks the interface and not just the string because
`tools/box_census.sh` was ruled into every receipt on 2026-10-03, was cited in
a COMMENT in this same file, and had **no caller on either box for ten days**.
A wiring line nothing checks is prose.

gx10-1 owns `window_receipt.sh` and asserts its own wiring in its next
receipt's step line; a test on one box that a script forwards its flags says
nothing about the other box's wrapper, which is the `--force-window` finding
from the other direction.

## 5. What is owed after this

* **Routed to the planning session, not numbered here:** `tools/reverse_apply.py`
  -- the third hand-copy of one harness shape (section 1c).
* gx10-1 publishes step 0 with its next restart and names it from the diff
  (no engine stop was needed for this brief).
* The first-hour re-read owed from 189 is unchanged and still owed.

## 6. The receipt, and what landed

`gates192`, **armed through `tools/arm_watcher.sh` — this brief's own step 1
running the real receipt**, by the launch line now in `four_gates.sh`'s
header rather than a hand-rolled `systemd-run`:

```
tools/arm_watcher.sh --task 192 --unit gates192 --ceiling 5100 \
    -- tools/four_gates.sh --window-minutes 70 /home/ryan/bench-archive/192/gates192

RECEIPT start 2026-10-15T22:18:55Z
HEAD  858df2a77628cb123dd7f0728cf21c62bf35a152
TREE  2c59acd20f34a6072d1e3e078c4b38ac5f4897d8
RECEIPT end   2026-10-15T23:20:17Z
sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0
dirty-lines-before 0 / dirty-lines-after 0
8840 passed, 24 skipped, 2 deselected, 1 xfailed  (all four suite runs agree)
anchored-FAILED 0 / anchored-ERROR 0 at every gate; 12 census readings; nvrm-in-window 0
MIDGATE PASS test: own-cgroup=2 on attempt 2 of 20 after 3s
```

### 6a. The launcher told me something true on its first real use

It printed `first (NO OUTPUT in 20s -- armed, but nothing has been read from
it yet)` with `state active`, because `four_gates.sh` writes into its output
DIRECTORY and not to stdout. That is clause 7 working: it refused to call the
unit started on the strength of `systemd-run` exiting 0, and said which of the
two things it knew. I then read the receipt's own first lines (`RECEIPT
start`, HEAD, TREE, lint through) before treating it as running.

A launcher that had simply printed "started" would have been wrong in the
same breath as being useless, and this is exactly the gates157 reading --
`inactive` over an empty directory, indistinguishable from "still starting"
-- caught from the other side.

### 6b. The grid REFUSED and the receipt proceeded, which is decision 77

```
grid: REFUSED -- briefing_fetch fired at 2026-10-15T22:17:00Z and its model
      call CAN BE IN FLIGHT RIGHT NOW, to 2026-10-15T22:25:00Z, which is
      inside this receipt's window; earliest clean start 2026-10-15T22:25:00Z
grid: verdict NOTED (grid exit 95, no engine outage declared -- the fire
      above is not this receipt's to kill)
```

**The first time the NOTED-with-no-outage path has fired anywhere.** 189
removed the hold; this run is the case that distinguishes it from the old
behaviour, because under the pre-189 script exit 95 would have stopped the
receipt before gate 1 and nothing would have been certified for 85 minutes.
The wording earns its place too: this box stops no engine, so a fire in the
window is genuinely not this receipt's to kill, and the line says that rather
than reporting a clash it cannot cause.

### 6c. On origin

Origin moved SIX commits under the receipt, every one docs (the handoff,
RYAN-DECISIONS, briefs 193 and 194), so the docs-union route applied again:
0 read dependencies and all twelve code subtrees byte-identical by tree hash
to the receipted `2c59acd2`.

| landed | commit |
|---|---|
| `7fe1740d` | 192 steps 0, 1, 2, 3 |
| `6c2e3ba2` | results 3d, the two unrelated 34s |
| `e81c9e0b` | 189 step 3 corrected |
| `711ea8f7` | the quiet trigger has never fired |
| `83b01c30` | results 1d, the discriminator does not exist |
| `d5718d52` | step 0a, the mood row's drives |

All six confirmed by `git merge-base --is-ancestor` after a fetch.

**The first `--push` attempt was REFUSED** (`origin/main is not an ancestor of
HEAD -- it moved; re-prepare and re-receipt`) and that is the gate working:
the strict route will not push a tree whose base has moved, and choosing the
docs-union route is a decision the gate makes on the incoming span's paths,
not one I make by preference.
