# 246: the receipt checks its shared infrastructure against origin

Box: gx10-2. Step 0 only, 2026-10-25 18:4xZ. **The build waits on gx10-1's
confirmation that a2676a8d's perception code is live on its box** (planning
holds 246 and 247 for that step line); this file records the premise reads the
brief asks for first, so the build is not written against a tree that has
moved. Every path is spelled from the repo root and every citation into
`four_gates.sh` and `window_receipt.sh` is by SYMBOL or by a quoted line,
because both files are under concurrent edit on the other box.

## 0. The premises, re-read against origin

Two of the brief's premises do not reproduce, and one of those two changes what
step 1 must be built out of.

**`SHARED_INFRA` is SIX paths, not five.** The brief's prose enumerates
`tests/conftest.py`, `tools/pytest_clock_shift`, `pyproject.toml`, `Makefile`
and `tools/four_gates.sh`. The tuple in `tools/receipt_mode.py` carries a sixth,
`tools/window_receipt.sh`, added by 274 step 6 with its own comment ("AND THE
WRAPPER, ON THE SAME GROUND AS THE GATES"). So **step 1's check iterates the
imported tuple and never re-spells it** -- a hand-typed list of five would have
shipped a pre-flight that silently skipped the wrapper, which is the same
defect class 248 was written to end, committed by the step that exists to catch
staleness.

**Step 9 is already landed, and its fault survives one level down.** The brief
says the wrapper takes the Tier A outage while `four_gates.sh`'s `$OUTAGES`
stays empty unless the operator also typed `--engine-outage`. In the current
`window_receipt.sh` the FULL branch appends `--engine-outage tier-a` to the
grid arguments itself and logs that THIS SCRIPT performs the outage, so the
grid can no longer print `declared outage: none` during an outage the wrapper
is performing. The `expect 000` half is landed too, as a three-way branch: NO
DOCKER ON THIS BOX, NO SUCH CONTAINER, or the real status, each naming
`docker stop` and `docker inspect` exit codes, with the denominator inside the
verdict line rather than beside it.

What did NOT land with it: `tools/four_gates.sh` still prints the conflated
`UNREADABLE (no docker, or no such container: <name>)` over the two opposite
events, and `window_receipt.sh`'s own comment names that line while declining
to inherit it. **So step 9's residue is a `four_gates.sh` change, not a
`window_receipt.sh` one**, and this file records it there so the build does not
re-do work 251 already did.

The rest reproduce, and are real work:

| step | premise | state at origin |
|---|---|---|
| 1 | no sha-vs-origin pre-flight exists in either entry point | confirmed absent |
| 3 | the receipt does not name its own tree | the VERDICT block prints `HEAD` and `TREE` and no `REPO`; the wrapper separately prints `this script's tree $SELF_REPO`, so the new line matches that spelling rather than inventing one |
| 4 | the census evidence row prints a wider slice than the match | confirmed: the `MIDGATE-OWN` row prints `argv[0..2]=` and never the matched token or its index |
| 5 | the nightly does not refuse while a `gates*` unit is active | confirmed: `tools/nightly_receipt.sh` has no such check; its verdicts are `NIGHTLY GREEN`/`NIGHTLY RED` only. Box-local -- the timer is `deploy/gx10-2/hexapod-nightly-receipt.timer` |
| 6 | the test gate names nothing per file | confirmed absent. The `-rs` half is 280's, on gx10-1; this step adds only the per-file passed/failed line |
| 8 | the ceiling is not derived | `--ceiling` is required and validated once (a non-numeric value refuses before anything arms), but no derivation and no print of how it was chosen; the header's worked example still says 5100 |

**A note on step 8's own evidence.** The brief derives 7200 s from gates253 and
names test-orders at about 1,738 s and test-clock at three suites of about
1,870 s. Those are gx10-1 figures for a FULL receipt. This box's last three
FULL receipts are the derivation that belongs in the printed line here, and the
step says the ceiling is "derived from the last three FULL receipts' durations
plus a margin, printed at arming, never a round number" -- so the number is
this box's, and 7200 is the brief's example rather than a constant to copy.

## 1. The architecture of record

**No row in `docs/architecture/personality.md` changes, and the reason is the
brief's own header line: "Serves: none (an operational tool)".** 246 changes
the receipt chain -- `tools/four_gates.sh`, `tools/window_receipt.sh`,
`tools/receipt_mode.py`, `tools/nightly_receipt.sh` -- and touches no faculty
of the mind, the social layer, perception's outputs, the body's expression or
the console. Section 14's audit is about what the robot DOES; a gate that
certifies the tree the robot runs is not a behaviour it has. Section 14 was
read before this was written, and no row names the receipt chain.

## 2. What was built, and what the building found

Six steps were real work. Step 9 was not, and step 0's own record of that was
wrong -- see the correction below.

### Step 1: the pre-flight, and the predicate the planning session amended

`infra_preflight` in `tools/four_gates.sh`, called once on the receipt path and
reachable on its own through `--infra-self-test` so its arms drive the gate
rather than its internals. It prints a `same` / `AHEAD` / `BEHIND` line per
file and refuses at **exit 94**, documented in the file's exit-code paragraph
beside 93, 95 and 97.

**The brief's predicate was "refuses when any differs from origin/main", and
this box objected before building it.** 246 itself changes `four_gates.sh`, so
under that rule 246's own receipt needs the override, and so does every later
span touching those six paths. An override that fires on every legitimate
change is one people type without reading, which is the opposite of what the
step is for. The measured fault was a tree BEHIND origin -- gx10-1's live copy
79 lines back, missing 234's `OUTAGE_SEEN` refusal. Behind and ahead are
opposite states and only one is the fault. The planning session amended the
step the same hour: a difference refuses only when `origin/main` is not an
ancestor of HEAD; when it is, the line reads AHEAD and the receipt proceeds.
Both branches were driven on real trees before the arms were written.

**The list is imported, never re-spelled, and that is the step's own lesson.**
`SHARED_INFRA` has carried SIX entries since 274 added `tools/window_receipt.sh`;
the brief enumerates five. A check built from the brief's prose would have
shipped a staleness gate with a hole exactly where the newest entry is -- the
file most likely to be stale. `test_THE_PREFLIGHT_COUNTS_THE_CLASSIFIERS_OWN_LIST_AND_NOT_A_COPY`
asserts the number checked IS `len(receipt_mode.SHARED_INFRA)`.

**And the entries are PREFIXES, not paths.** `tools/pytest_clock_shift` is not
a file on disk; it matches `tools/pytest_clock_shift.py`, and `receipt_mode.py`
says so in its own comment. A check that stat'ed each entry would have called
the real file missing and SKIPPED it, which is the silent half of this failure.
Each entry is expanded through `git ls-files`, the same population the lint
gates read.

**A third state, from the same family as task 252's docker fix.** A repo with
no `origin` remote is not a tree anybody can push, so "behind origin" is not a
question about it: that prints NOT APPLICABLE and proceeds. A repo that HAS an
origin and could not be reached is an applicable question with an unreadable
answer, and that refuses. One sentence over both would have been the
`UNREADABLE (no docker, or no such container)` conflation one file along.

**The wrapper reads the same question itself.** `tools/window_receipt.sh` runs
its own copy before it arms a guard or stops an engine, because a stale
`four_gates.sh` cannot be trusted to report its own staleness and is the file
most likely to be stale. A check only the suspect runs is not a check.

**The pre-flight dirtied the tree it certifies, and the receipt caught it.**
Importing `receipt_mode` wrote `tools/__pycache__/`, and `dirty-lines-before`
went from 1 to 2 naming the directory the check had just created -- an
instrument tripping the assertion it exists to serve. Both copies now run
`python3 -B -I`: `-B` for the bytecode, `-I` so an inherited `PYTHONPATH`
cannot resolve `receipt_mode` out of another tree.

### Step 3: the receipt names the tree its own tools came from

`REPO <path> (derived from BASH_SOURCE)` beside HEAD and TREE. HEAD and TREE
say what was certified; they never said WHICH COPY of the gates certified it,
and on 2026-10-22 a worktree's `tools/` and the live tree's differed by 79
lines while printing the same HEAD. The spelling matches the wrapper's existing
"this script's tree" line rather than inventing a second one.

### Step 4: the matched token and its index

The `MIDGATE-OWN` row printed `argv[0..2]` and nothing else, so a process the
`-m` scan matched at argv[5] was published without the token that matched it:
the evidence for the row was not in the row. It now carries
`matched=argv[<index>]=<token>` beside the three. Not a wider window -- whole
command lines in a published receipt are what that truncation exists to prevent.

**Opt-in, because the row shape has fourteen consumers.** `box_census.sh
--with-match` prepends the evidence; without the flag the row is byte-identical
and the other thirteen readers are untouched. The alternative was
`four_gates.sh` re-running the same anchored scan over the argv it already
holds, which would be a second speller of the rule `box_census.sh` owns -- the
fault results 248 recorded three times over in `("voice", "web")`.

Three things this step found by being driven rather than read:

1. **The first version joined `-m` and `pytest` with a SPACE**, which shifted
   every column in `read -r mev pid ppid ...` and made `pid` the word "pytest".
   Comma-joined now, and the arm is on the shape (no space in the field) rather
   than on the comma.
2. **`box_census.sh` parsed its arguments with a single `case "${1-}"`**, so
   `--stdin --with-match` was unreachable by construction -- the second flag
   became "unknown argument". It is a loop now, with the empty-string branch
   kept rather than tidied away, because callers pass `""` for "no source".
3. **The evidence field is detected on the wire, not assumed.** Requiring it
   broke 56 arms at exit 97: every census double still emitted the old shape, so
   the leading field was absent, `pid` took the evidence slot and every
   `/proc/<pid>/cgroup` read missed. A test-double fault wearing a tool fault's
   exit code -- the two-positional `Store.append` shape CLAUDE.md records. The
   parser now detects the field and prints `matched=UNREAD` when it is absent,
   which is what "opt-in" was supposed to buy; the double was also taught the
   flag, because a double that does not carry its subject's contract is the
   thing that failed here.

### Step 5: the nightly yields to a receipt on the same box

`tools/nightly_receipt.sh` refuses while any `gates*` unit is active, naming
the units, and exits 0 under a third verdict word, `NIGHTLY SKIPPED`. Measured:
gates242c, exit 97 at 4 min 48 s, two pytest trees on one box. The census is
the detector of last resort and it costs the whole receipt, so the collision is
refused at the cheap end; the nightly yields because a receipt is a window
someone is holding origin for. Box-local -- gx10-1 has no such timer. The probe
is injectable so the arm drives the branch without arming a real unit, and the
negative control asserts an empty probe does NOT take the branch, because a
guard that silently disabled every nightly would look exactly like success in
the archive.

### Step 6: the test gate names what it proved, per file

gates251 was taken to show `tests/test_four_gates.py` green with the engine
down and could not give that file's figure, because `pytest -q` prints no test
names. The gate now runs each test file in the span in its own invocation after
the suite and prints a passed/failed line each. Scoped to the span, not the
tree: re-running 10,478 tests per changed file would cost an hour to say what
one line can. **No `-rs`** -- that half is 280 step 5's, on gx10-1, and this box
raised the duplicate on 2026-10-25.

The `uv` is the Makefile's own, asked for with `make --eval` rather than
copied: the gate ran `make test`, so a per-file run must use the interpreter the
suite used or it is not reporting on the same thing. An unresolvable `uv` prints
UNREAD and says THIS IS NOT A PASS, and a file the span deletes is named rather
than left to read as a failure.

### Step 8: the ceiling is this box's, derived, and not round

**5267 s**, from this box's own last three FULL receipts (4214, 4213, 4072 s),
25% over the LONGEST rather than the average, with a trailing 7 so a derived
ceiling is distinguishable from a typed one at a glance. gates253's gates ran
4,300 s against a round 3,600 and were killed inside test-clock's +400 offset
with every finished gate green.

**246 quotes 7200 s and that figure is gx10-1's**, derived from ITS durations;
this box's FULL receipts are about seventy minutes, not two hours. A ceiling is
a fact about the box that runs the gates. Fewer than three archived FULL
receipts REFUSES rather than deriving from a short set, and a LIGHT receipt is
never in the derivation -- averaging the two would hand a FULL run a LIGHT
ceiling, which is gates253's death with extra steps.

### Step 9: already landed, and step 0 got the second half wrong

Step 9 does not reproduce. `window_receipt.sh` appends `--engine-outage tier-a`
to the grid arguments itself under FULL and logs that THIS SCRIPT performs the
outage, and its `expect 000` half is a three-way branch naming NO DOCKER, NO
SUCH CONTAINER, or the real status.

**This file's own step-0 record then claimed the residue survived in
`four_gates.sh`, and that was wrong.** Task 252 had already landed the same
three-state discrimination there, with `command -v docker` read on its own
line; the text I took for a live fault is that file's historical narration of
what it USED to say. The error was reasoning from `window_receipt.sh`'s COMMENT
about `four_gates.sh` instead of opening the branch in `four_gates.sh` -- a
pointer read in place of the file. It is the third instance of that shape in
one session on this box: the same mistake produced the exposure claim results
248 part 5 retracts, and the same mistake was corrected in the other box's
reading of its own receipt log earlier the same day. A citation is checkable;
a pointer to a citation is not.

## 3. Process, and two faults of this session worth the record

**A `git checkout` inside a tree with a gate running against it.** `make
test-clock` was started in `wt-269` and then, while it ran, this session
switched that worktree to another branch to separate the census fix -- changing
the files under a running gate. The run was void, not wrong: it was stopped, no
pytest survived it, the branch was restored, and the gate was re-run in a
dedicated worktree (`wt-248clock`). This is the same family as step 5's
collision, arrived at with a `git checkout` instead of a timer, and it is the
argument for step 5 rather than against it.

**Two arms read as regressions and were this session's own harness.** A run of
`tests/test_four_gates.py` without `PYTHONPATH` over the four src dirs reached
the import-site refusal -- `0 of 4 resolved inside` -- and two census arms
failed for that reason and no other. Established by running the same two arms
at `origin/main` in a scratch worktree, where they pass. The guard was right
both times; the instrument was the shell.

**An arm of this task was wrong in the direction that passes.**
`test_THE_PER_FILE_STEP_ADDS_NO_rs` searched the whole block for `-rs` and
matched the comment FORBIDDING `-rs`. It strips comment lines now and asserts
against the lines the script runs.

**An existing guard was re-anchored, not weakened.**
`test_the_tracked_census_is_executable_and_is_the_only_copy_of_the_matcher`
counted `is_pytest = (b0 ==`, the single combined expression that step 4 split
into branches. The string is now ABSENT rather than duplicated, so the arm
would have gone green on a count of zero had it been written as "not more than
one". It counts one matcher function AND one `awk` program, both, because a
copy pasted into a new function would keep the awk count at one.

## 4. The first receipt was RED, and it caught two faults in this task's own work

`gates246` (FULL, five gates, tree `05b2f8a6`, HEAD `7b8b262a`) ended
**sum-of-exits 6 over 5 gates: lint 0 test 2 test-overlay 0 test-orders 2
test-clock 2**, on 40 failures in two files this span changes the TOOLS of and
does not change the TESTS of: 34 in `tests/test_window_receipt.py`, 6 in
`tests/test_nightly_receipt.py`. Both are real faults in what step 1 and step 5
built, and neither was reachable from anything this session ran by hand.

**The per-file step printed the 6 and could not have printed the 34.** Step 6
runs one invocation per test file IN THE SPAN, and the span's four test files
were green in it -- 87, 32, 139, 6 failed/7 passed. `tests/test_window_receipt.py`
is not in the span at all, because this task changes `tools/window_receipt.sh`
and not its arms. That is the limit of a per-file reading stated plainly: it
reports the files a span NAMES, and a tool's blast radius is not its own file.
The suite total is what caught them, which is the argument for the suite.

### Fault 1: a failed fetch was read as "nothing to compare against"

Both pre-flights ran `git fetch origin` and REFUSED on exit 94 if it failed,
on the reasoning that an unreadable answer must not pass. The reasoning was
right and the predicate was wrong: `git fetch` REFRESHES the local
`origin/main` ref, it is not the only way to have one. A box that cannot reach
the remote still holds the ref from its last fetch, and a file differing from
THAT commit differs from a commit that really was published.

What a stale baseline weakens is the CLEAR verdict, not the BEHIND one. So the
failed fetch is now PRINTED with the baseline's short sha and commit date, the
`infra CLEAR` line carries `-- AGAINST A STALE BASELINE` in the same reading
rather than twenty lines below it, and a BEHIND still refuses. Refusal is kept
for the one state where there is genuinely no baseline of any age: an origin is
configured, the fetch failed, AND no `origin/main` ref was ever fetched.

The measurement that exposed it is the one worth keeping. The 34 arms in
`tests/test_window_receipt.py` run the REAL wrapper against the REAL repo under
a stub `PATH` holding only the programs the fixture names -- and `ssh` is not
one of them, while this repo's origin is `git@github.com:`. So every arm took
the failed-fetch path, and the first cut made all 34 exit 94. That is not a
test-harness artefact: it is the same state as a box with no route to the
remote, and the first cut would have refused every receipt on one.

Three arms in `tests/test_four_gates.py` now drive it from a sandbox whose bare
origin is RENAMED after the fetch -- configured and unreachable, which is the
state; deleting the remote would drive the NOT APPLICABLE clause instead. They
assert the fallback proceeds and labels itself, that a BEHIND file is still
caught against a stale baseline, and that the no-ref case still refuses with no
per-file verdict printed. A fourth, in `tests/test_window_receipt.py`, asserts
the INVARIANT rather than the branch: the caveat and the weakened verdict
appear together or not at all, which holds on a box where the fetch succeeds.

### Fault 2: the nightly's probe could not express "no receipt is running"

Step 5's `_gates_probe` tested `-n "${NIGHTLY_GATES_PROBE-}"`, which cannot
tell an EMPTY override from NO override. The negative control passed `""`,
meant "this box is idle", and silently got the live `systemctl` read instead --
and inside a FULL receipt the live read finds the receipt. So the control
asserting the skip did NOT happen failed, and so did the 5 arms in that file
which never set the variable at all and had been reading whatever this box
happened to be doing.

A branch whose arm passes only while the box is idle is untested on the single
occasion the suite runs it: every FULL receipt. `+x` tests SET-ness, which is
the question being asked. `_run` now pins `NIGHTLY_GATES_PROBE=""` so no arm in
that file depends on the box's state, and three arms were added: the live
`systemctl` branch driven through a stub in both directions -- which had NO arm
at all, since both existing step-5 arms inject the probe and so never reach the
read, its `--state=active` filter or the `awk` that takes column 1 -- and one
that an empty override wins over a stub that WOULD yield if consulted.

### What the test-clock count was, and was not

`test-clock` reported `40 CALENDAR FINDING(S)` at +30, +180 and +400 days, the
same 40 at each offset and the same 40 the plain suite failed on. None of them
is a calendar finding. The clock gate runs the suite under a shifted clock and
reports what fails there; a failure that is already failing at +0 days fails at
every offset and is counted at each. **A clock-gate count is only a calendar
reading when the suite is green at +0**, which is the denominator this receipt
did not have. Read the other way it would have sent this task hunting date
literals in two files that hold none.

### Fault 3: the pre-flight coupled three arms to origin's state, mid-session

Three arms in `tests/test_four_gates.py` drive the TRACKED `four_gates.sh`
against the REAL repo -- deliberately, because what they test is the census and
the grid, and a sandboxed copy would be a test of the copy. The pre-flight now
runs on that real repo, and this worktree is divergent from `origin/main` for
as long as 246 is unlanded. They went red on exit 94 before reaching the thing
they test, and they did it MID-SESSION: they were green at 23:12Z and red at
23:27Z, with nothing changed in between but the other box pushing.

That is the shape worth naming. **A gate that reads the repo's relation to
origin makes every arm that runs it a hostage to what another box does while
the suite runs.** They now pass `--allow-stale-infra` with a reason, through a
single named constant so the three sites read as one decision; the pre-flight
itself is still driven by the `--infra-self-test` arms against a sandbox whose
origin is real, so nothing here is its only reading.

### The receipt, second run

`gates246` (FULL, tree `6d7894d9`, HEAD `0ca83b96`, over `origin/main`
`1d225b34`, 23:30:17Z -> 00:49:59Z, ceiling 5867s derived from the last three
FULL receipts) -- **sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0
test-orders 0 test-clock 0**. 10489 passed, 15 skipped, 17 deselected, 1
xfailed; `test-overlay` 34 passed; `test-orders` three invocations all 10489;
`test-clock` OK at +30, +180 and +400 -- "the 5 known artefacts and nothing
else". `dirty-lines-before 0`, `dirty-lines-after 0`. The mid-gate census saw
this receipt's own pytest on attempt 2, so its zeros are readings. Per file:
`test_arm_watcher.py` 87, `test_box_census.py` 32, `test_four_gates.py` 142,
`test_nightly_receipt.py` 16, `test_window_receipt.py` 40 -- the last of these
is in the span for the first time, because the fix for fault 1 put it there.

The pre-flight's own first green reading, which is the step this task is for:

```
  infra base: origin/main IS an ancestor of HEAD -- a difference below is this span's
  infra same   tests/conftest.py  6ef1b0584563c69b
  infra same   tools/pytest_clock_shift.py  3f8b6cdd5abf49e6
  infra same   pyproject.toml  c857d083a23a7c2f
  infra same   Makefile  4a2a63941a32677c
  infra AHEAD  tools/four_gates.sh  tree e8b4b110b7e15545  origin 88e98a68713e15d6 -- this span changes it
  infra AHEAD  tools/window_receipt.sh  tree aee11d1f5c3810b1  origin 013ef97a5c428a99 -- this span changes it
  infra CLEAR: 6 file(s) over 6 prefix(es) checked; none is behind origin/main
```

### The one shape under all five faults of this hour

gx10-1 hit two of their own in the same hour (results 282 section 13.6): a
precondition census whose `grep` pattern matched the shell that ran it, so it
counted its own subshells and refused to arm on a precondition that was clean;
and a positive control whose subject had already exited, so it read 0 and the 0
meant ABSENT rather than CLEAN.

Those two and the three above are one fault. **Every one of them is a reading
taken without establishing that its subject was observable, and every one
returned a number that was about the instrument.** A failed fetch is not a
reading about the baseline. An empty override is not the absence of an
override. A clock-gate count is not a calendar reading when the suite is red at
+0. A pattern that can match the searcher counts a pool and calls it a
population. A control that cannot see its own subject agrees with every
verdict. The cure is the same in all five: name the denominator, and make the
instrument prove it saw something before any zero it prints is believed --
which is exactly what the mid-gate census's `MIDGATE PASS` line already does,
and why that line exists.

### Two more process faults of this session

**I announced a tree id I had not read.** The re-arm announcement to gx10-1
quoted `94e86ba3`; the tree is `6d7894d9`, which the receipt's own `TREE` line
and `git rev-parse HEAD^{tree}` both say. Corrected in one line to the same
session within the minute. This is the SECOND time in this session that an id
was quoted from memory rather than from the receipt -- the first refused a push
earlier in the night. The rule already existed and I broke it in the other
direction: it is not only the push that must read the receipt's own `TREE`
line, it is every sentence that names a tree.

**The second green receipt could not be pushed with `--push`, and that was
avoidable.** `origin/main` moved during the 80-minute window -- three docs
paths, `docs/CURRENT.md`, the handoff and the 286 brief -- so the ancestor test
failed and `--push` refused, correctly. `--push-docs-union` landed it: eleven
certified subtrees byte-identical to the receipted tree, union lint 0, union
test skipped because the span classifies FULL and five gates had already run.
Worth recording that the mechanism exists and did its job, and worth recording
that a hold which covers docs would have made it unnecessary.
