# Results 161: the receipt's process census has no caller (gx10-1)

Box: gx10-1. Brief: `docs/tasks/161-the-receipt-census-has-no-caller.md`.
Worktree `/home/ryan/Repos/hexapod-census`, branch `task-161-receipt-census`,
on `f0e72622`. Built 2026-10-13 16:2xZ to 16:3xZ. **Left dirty on purpose:
gx10-1's main session commits, receipts and pushes.** No receipt was taken here and none is
claimed; what is claimed below is the targeted run of the two test files the
change touches, with the guards, and the red driving of every new arm.

Decisions 1-3 are recorded in section 4 with their reasons rather than
re-litigated. **NONE OF THEM IS RYAN'S AND HE HAS NOT RULED ON 161 AT ALL.**
Decision 1 (the engine restart on a 97 belongs to the caller) is **gx10-1's
own call and it OVERRIDES the brief's step 1**, on the grounds of
`four_gates.sh:18`'s stated contract; it is a worker's engineering choice,
recorded here as one. Decisions 2 and 3 (the exit codes, and excluding the
live perception unit by shape) come from the planning session's brief.
Attributing a worker's narrowing to Ryan is a fault this box committed
earlier today and corrected; it is not repeated here.

**AND IT NEARLY WAS, BY A MECHANISM WORTH NAMING.** The first draft of this
file said "decisions 1-3 were taken by Ryan" and wrote "Ryan" at eight further
places where it meant gx10-1. The cause is that the brief it was built from was
written in the FIRST PERSON by gx10-1, so "I decide" and "tell me" read as
Ryan's voice to a reader who was not told whose voice it was. **A brief that
says "I" hands its author's authority to whoever reads it.** Briefs from this
box now name their author in the third person, because the cost of the
ambiguity is a record claiming Ryan ruled things he has never seen.

---

## 1. The no-caller census, with its population

**The population is the tracked tree**, `git ls-files` (never the disk: a
lint gate's population was a property of the box until 2026-09-27, task 112
C.7.1). **9,579 tracked files scanned.** Both spellings searched, because a
name is searched in every spelling it takes:

```
git ls-files | wc -l                                      -> 9579
git grep -n -I -E 'box_census|box-census' -- . | wc -l    ->   33
git grep -l -I -E 'box_census|box-census' -- . | wc -l    ->    9
```

**33 references in 9 files. Every one read in context. What each one is:**

| file | hits | what they are |
|---|---|---|
| `CLAUDE.md` | 5 | rule prose (`:653`, `:655`, `:685`, `:2863`, `:2865`) |
| `docs/HANDOFF-PLANNING-SESSION.md` | 7 | handoff prose |
| `docs/results/130-phase-a-arming.md` | 2 | results prose |
| `docs/results/141-receptivity.md` | 1 | results prose |
| `docs/tasks/161-...md` | 4 | this brief |
| `tests/test_box_census.py` | 6 | 3 docstring (`:1`, `:4`, `:13`), **1 EXECUTING** (`:42`), 2 `ps`-shaped FIXTURE ARGV strings (`:137`, `:138`) |
| `tests/test_four_gates.py` | 1 | docstring (`:11`) |
| `tools/box_census.sh` | 6 | its own header, usage text and error messages |
| `tools/four_gates.sh` | 1 | **a COMMENT** (`:61`: "is this file's rule too") |

A reference is a CALLER only if it is a line that imports, opens or executes
the path; a grep over tests matches test names and prose comments, and three
such false readings happened in one night on this box on 2026-10-03.

**EXECUTING references, before this change: 1 of 33.**
`tests/test_box_census.py:42` -> `CENSUS = Path(__file__).resolve().parents[1]
/ "tools" / "box_census.sh"`, run as a subprocess with `--stdin` (the matcher's
own test, driving it on `ps`-shaped TEXT).

**RECEIPT or PRODUCTION callers, before this change: 0 of 33.** A tested
instrument with no subject -- the `Gate.decide`-has-no-production-caller shape
inside the thing both boxes gate with. `tools/four_gates.sh:61` cites the rule
in a comment and the file does not implement it.

### 1a. IT HAD CALLERS, AND THE TRACKING LOST THEM

This is sharper than "no caller for ten days" and it changes where the fault
lives. The per-task receipt scripts under `~/bench-archive/` each called the
tracked census; the tracked receipt script that replaced them did not carry
the step over. Read 2026-10-13, outside the repo, and **the figure is not a
sample but a TOTAL: of the 17 `receipt*.sh` / `arm*.sh` scripts under
`~/bench-archive/`, 17 call `tools/box_census.sh` -- every single one.**
Enumerated, not grepped-and-summarised: `135b`, `arming-20261003/arm.sh`,
`arming-20261003`, `budget-20261006`, `checklive-20261003`,
`clause5-20261006`, `confirm-20261004/arm-confirm.sh`, `confirm-20261004`,
`gatetext-20261003`, `gaze-20261006`, `gist132-20261005`,
`playedseam-20261003`, `receipt-template.sh`, `records2-20261003`,
`sevdoc-20261003`, `union-20261003`, `voiceset-20261005`. Six of them in
detail:

| script | line | mtime |
|---|---|---|
| `~/bench-archive/receipt-template.sh` | `:32` `CENSUS=${CENSUS:-$WT/tools/box_census.sh}`, `:46-47` `say "CENSUS BEFORE make $label"` / `"$CENSUS" \| tee "$out"` | 2026-10-03 |
| `~/bench-archive/union-20261003/receipt.sh` | `:32` same pair | 2026-10-03 |
| `~/bench-archive/checklive-20261003/receipt.sh` | `:39` | 2026-10-03 |
| `~/bench-archive/confirm-20261004/receipt.sh` | `:29` | 2026-10-04 |
| `~/bench-archive/budget-20261006/receipt.sh` | `:57`, used at `:64-65` (`VOID` if not executable), `:76-77` | 2026-10-06 |
| `~/bench-archive/confirm-20261004/arm-confirm.sh` | `:19` `echo "census : $(./tools/box_census.sh \| wc -l)"` | 2026-10-04 |

`tools/four_gates.sh` was tracked on 2026-10-06 (36a904c2) to replace exactly
those scripts, and the census step was not among the things carried across.
`~/bench-archive/window_receipt.sh` (mtime 2026-10-12 21:29Z), which is what
drives it today, has **0** references to the census. So the honest statement
is not "it was never wired"; it is **the census was wired in 17 of 17
untracked per-task receipt scripts and was dropped at the moment the receipt
became tracked and testable** -- the one change whose whole purpose was to stop an
instrument carrying a blind field. Every receipt taken through
`four_gates.sh` since 2026-10-06 rested on no census, including 140's green
receipt of 2026-10-13 16:03Z.

Also note the earlier wiring was NOT what the rule asks for: `budget-20261006
/receipt.sh:86` reads `### NOTED, NOT VOID: $n other pytest process(es)` --
it printed the count and carried on for some gates. The VOID is new here.

---

## 2. What was built

Two files, **113 insertions and 0 deletions** in `tools/four_gates.sh`, of
which **4 lines sit inside the gate loop** (3 comment, 1 call) and 1 after the
`GATE` echo. Everything else is a new block appended before the `case` mode
switch, so a rebase onto 160's version of this file should be a "keep both"
and not a hand merge.

### 2a. `tools/four_gates.sh`

* `census()` at `:205-246`, defined between `nvrm_self_test()` and the `case`
  mode switch; the whole new block is `:140-246` and nothing above or below it
  was altered (the diff is 113 insertions, 0 deletions).
* `:356` `census before "$g" || exit 97`, between `:352`'s `for g in ...` and
  `:358`'s `make "$g"`.
* `:362` `census after "$g"`, immediately after `:361`'s `GATE $g exit` line
  and inside the loop (closing `done` at `:369`).

**The matcher is the census's; the own-tree exclusion is the caller's.**
`box_census.sh:98-99` states its own contract -- it exits 0 whatever it found,
because the COUNT is the reading and an exit code there would be mistaken for
a gate's verdict -- and it cannot know whose receipt is running. This caller is
the only thing that knows its own cgroup, so it subtracts its own gates' pytest
from the reading. Same division of labour as the engine (decision 1).

**The filter is the CGROUP, never a pid and never a pattern.** A kill and an
overlap are both cgroup questions (CLAUDE.md, 2026-10-02: a receipt "killed"
three generations deep had a fourth still running, and the check after any kill
is the cgroup). Anything in this receipt's cgroup IS this receipt -- its own
`make test` pytest, and the harness's outer pytest when `tests/test_four_gates
.py` drives this path -- and anything outside it is another session's. **An
UNREADABLE cgroup counts as FOREIGN**: a process that cannot be attributed is
not ours, and a void costs a re-run where a false green costs every receipt's
meaning.

**It prints three denominators, because a bare zero is the fault this whole
file exists to avoid.** The per-gate line is

```
census before lint: foreign=0 matched=0 own-cgroup=0 ps-lines=478
```

`matched` is what the tracked matcher found at all, `own-cgroup` how many of
those were this receipt's, `ps-lines` that the process table was read at all.
So `foreign=0 matched=0 ps-lines=0` is a BROKEN instrument and reads
differently from a quiet box. Measured, three distinguishable readings on this
box today:

| reading | what it was |
|---|---|
| `foreign=0 matched=0 own-cgroup=0 ps-lines=478` | quiet box, stubbed `make`, 16:24:00Z |
| `foreign=0 matched=1 own-cgroup=1 ps-lines=480` | a forged `argv[0]=pytest` (`exec -a pytest sleep 25`, pid 1370780) in this shell's cgroup, 16:24:24Z -- the matcher fired and the filter attributed it correctly |
| `foreign=0 matched=2 own-cgroup=2 ps-lines=482` | the harness's own `uv run pytest` and its python child, read from inside a live pytest, 16:27Z (`/tmp/pytest-of-ryan/pytest-134/test_THE_RECEIPT_PATH_IS_DRIVE0/receipt-out/receipt.txt`) |
| `foreign=1 matched=1 own-cgroup=0 ps-lines=483` | the planted foreign tree (pid 1, `0::/init.scope`) in arm 2 |

**No real pytest was spawned to produce any of those**, which is
`tests/test_box_census.py`'s standing rule: a live `python -m pytest` is
exactly what every census on this box is looking for, so a test that started
one would void whatever receipt was running. The positive control used
`exec -a` on a `sleep`, the forged-argv probe of 2026-10-03.

**`VOID` output shape** (arm 2's receipt, verbatim, argv bounded at [0..2]):

```
census after lint: foreign=1 matched=1 own-cgroup=0 ps-lines=483
  CENSUS-PROC pid=1 ppid=0 etimes=999999 cgroup=0::/init.scope  argv[0..2]=/usr/bin/pytest tests/x.py -q
  (recorded, NOT a void: the pre-gate census of the next gate is the one that enforces)
GATE lint exit 0  ...
census before test: foreign=1 matched=1 own-cgroup=0 ps-lines=483
VOID: census found 1 other pytest trees before test
  CENSUS-PROC pid=1 ppid=0 etimes=999999 cgroup=0::/init.scope  argv[0..2]=/usr/bin/pytest tests/x.py -q
RECEIPT void 2026-10-13T16:29:28Z exit 97 (census before test; no gate ran after it)
```

A `VOID` receipt carries **no `RECEIPT end` and no `sum-of-exits`**, on
purpose: those are the green path's verdict and a void has no verdict to give.

### 2b. `tests/test_four_gates.py`

+240 lines, appended; nothing above altered (asserted on write: the new text
starts with the old byte for byte). Four new arms, listed in section 3.

### 2c. NOT built, and why

* **Step 4's verdict line was deliberately NOT touched.** `RECEIPT end ...
  sum-of-exits $rcs` is unchanged. gx10-2 is printing the new shape from 160's
  first receipt and runs the names in EXECUTION order; re-spelling it here
  would be a second edit in the one region 160 is already rewriting, for no
  behaviour. gx10-1's instruction was to prefer deferring to its line, and it is
  free to defer because nothing in this change reads that line.
* **A census immediately before the replay arm's CHILD is not reachable from
  this file.** `four_gates.sh` has no replay child. The replay arm is a SECOND
  pytest invocation inside the Makefile's gate recipes -- `Makefile:54`
  (`$(UV) run pytest -m replay`, in `test:`) and `Makefile:130` (the same, in
  `test-orders:`) -- so a census between `pytest -m "not replay"` and
  `pytest -m replay` is a Makefile change, not a `four_gates.sh` change. It
  is also not free: `make` collapses any recipe failure to its own exit 2, so
  a census exiting 97 inside a recipe reaches the gate loop as a RED GATE and
  the 97 is lost, unless `four_gates.sh` also greps each gate log for a `VOID`
  line and converts it. What the replay child gets today is the **bracket**:
  `census before test` and `census after test` straddle it (and
  `census before test-orders` / `census after test-orders` straddle the second
  one), which is weaker than a precondition and is stated as such rather than
  claimed as the brief's step. Not built, because the brief's own instruction
  was to keep the diff minimal and localized while 160 lands on this file, and
  because the Makefile's `test:` recipe is one of the things 160 reasons about.
  The two one-line sites are named above if gx10-1 takes it.

---

## 3. The arms, and the red output per arm

Four new arms in `tests/test_four_gates.py`. `tests/test_box_census.py` was
not touched: it stays the matcher's test.

| arm | line | what it pins |
|---|---|---|
| `test_A_CLEAN_CENSUS_LETS_THE_RECEIPT_REACH_ITS_VERDICT` | `:674` | the census runs before AND after every gate, reads clean with all three denominators, receipt reaches `sum-of-exits 0`, exit 0 |
| `test_A_NON_ZERO_CENSUS_IS_A_VOID_EXIT_97_AND_NO_GATE_RUNS_AFTER_IT` | `:707` | the VOID line with pid, cgroup and argv[0..2] and no more argv; exit **97**; exactly one `GATE ` line; no `RECEIPT end`; the end-of-gate census RECORDS without voiding |
| `test_AN_UNRUNNABLE_CENSUS_VOIDS_rather_than_reading_ZERO` | `:761` | an empty instrument exits 0: a census that cannot RUN voids with its own line instead of reading clean |
| `test_THE_CENSUS_CALL_SITS_INSIDE_THE_GATE_LOOP` | `:783` | by line number, the call falls between the `for g in` line and the gate's `make` line, with the loop's shape pinned |

**The four line numbers above were corrected 2026-10-13 18:3xZ.** They were
written before the rebase onto 160 and named `:506`, `:539`, `:593` and `:615`;
at `11191c2a` the four arms are at `:674`, `:707`, `:761` and `:783`. The cause
is the rebase that added 160's blocks above them, which is the same event §8
records three other faults from -- a results file is a claim about a tree and
the tree moved under it. The arms themselves were not touched. (A citation not
read in the hour it is written is a guess; these were re-read against
`11191c2a` before this note was added.)

**The arms test the CALL, not the matcher.** The census is STUBBED at the path
the script derives (`$REPO/tools/box_census.sh`), which is why the arms plant a
real `git init` repo holding a **byte-identical** copy of `SCRIPT.read_text()`
rather than overriding a path by environment: **an env override would be a
second way for a receipt to run with no census, which is the defect being
fixed.** The planted foreign process is pid 1 -- real, readable, and in a real
and definitely different cgroup (`0::/init.scope`) -- so the caller's
foreign/own decision is taken on a live `/proc` read and not on a forged one.

The source arm pins the loop's shape so it cannot silently stop meaning
anything (an absence check cannot tell "moved out of the loop" from "the loop
was renamed"): exactly one `for g in` line matching
`for g in lint test(\s+[a-z][a-z-]*)*; do`, exactly one `make "$g"` line,
exactly one `done` after it, and the gate list pinned at its **first two
names only**, because 160 adds `test-overlay` to this loop and a pin on the
full list would red that landing for no reason.

### 3a. DRIVEN RED. Pristine sha256 `8613a5ca765d8c72...`, 27,456 bytes.

Four mutants, each applied by a script that asserts its anchor is unique
first, each followed by `bash -n`, and each restored from a `cp -p` of the
pristine file. **Byte-identical restore confirmed: sha256 equal and
`diff -u` 0 lines.** The 20 pre-existing arms passed under every mutant
except where noted, so the new arms are the only thing that depends on the
call.

**Mutant 1 -- both loop calls removed (the census implemented by nothing
again). All four arms red:**

```
FAILED tests/test_four_gates.py::test_A_CLEAN_CENSUS_LETS_THE_RECEIPT_REACH_ITS_VERDICT
FAILED tests/test_four_gates.py::test_A_NON_ZERO_CENSUS_IS_A_VOID_EXIT_97_AND_NO_GATE_RUNS_AFTER_IT
FAILED tests/test_four_gates.py::test_AN_UNRUNNABLE_CENSUS_VOIDS_rather_than_reading_ZERO
FAILED tests/test_four_gates.py::test_THE_CENSUS_CALL_SITS_INSIDE_THE_GATE_LOOP
4 failed, 20 passed in 3.46s
```

per arm:

* arm 1, `:525` -- `AssertionError: ('lint', 'RECEIPT start 2026-10-13T16:28:40Z ...` (the `census before lint:` line is absent from the receipt)
* arm 2, `:561` -- `AssertionError: a census that found another pytest tree exited 0, not 97; a VOID is not a red and not a green:` / `assert 0 == 97`
* arm 3, `:561`-equivalent -- `assert 0 == 97` (`.../unrunnable`, returncode=0: the unrunnable census read as clean)
* arm 4, `:603` -- `AssertionError: the pre-gate census call is missing or duplicated -- the census is implemented by nothing again: []` / `assert 0 == 1`

**Mutant 2 -- `census before "$g" || exit 97` becomes `|| rcs=$rcs`: the VOID
is DETECTED and the receipt carries on (the fail-open shape). Arms 2, 3, 4
red:**

```
3 failed, 21 passed in 4.90s
  arm 2/3: assert 0 == 97
  arm 4 (:654): assert None
      where None = re.search('census before "\\$g"\\s*\\|\\|\\s*exit 97',
                             '    census before "$g" || rcs=$rcs')
```

**Mutant 2b -- the VOID is noted and enforced only AFTER the loop
(`|| VOIDED=97` plus `test "${VOIDED:-0}" -eq 0 || exit 97` after `done`).
The exit code is right and every remaining gate has already run; this is what
isolates the "no gate runs after it" clause from the exit code. Arm 2 red on
that clause alone:**

```
>       assert text.count("GATE ") == 1, text
E       AssertionError: RECEIPT start 2026-10-13T16:29:15Z
E           anchored-FAILED 0  anchored-ERROR 0
E           1 passed in 0.01s
E           anchored-FAILED 0  anchored-ERROR 0
E           1 passed in 0.01s
```

**Mutant 3 -- only `census after "$g"` removed (the window loses its second
bracket and becomes four point samples). Arms 1, 2, 4 red:**

```
3 failed, 21 passed in 3.79s
  arm 2 (:569): assert 'census after lint: foreign=1 matched=1 own-cgroup=0 ps-lines=' in 'RECEIPT start ...'
  arm 4 (:658): AssertionError: [] / assert 0 == 1
```

### 3b. Green, after the byte-identical restore

```
restored sha256: 8613a5ca765d8c722a5569be1457b7e4bed068e259f82ac8d3befcc20d2ad56e
diff against pristine: 0 lines
bash -n OK
48 passed in 4.57s          (tests/test_four_gates.py + tests/test_box_census.py)
ruff check tests/test_four_gates.py tools/   -> All checks passed!
tools/shadow_lint.py                         -> 577 files clean
```

Run with both guards in the same statement
(`UV_PROJECT_ENVIRONMENT=/home/ryan/Repos/Hexapod/.venv UV_NO_SYNC=1 uv run
pytest ...`), `PYTHONPATH` built in its own statement over all four src dirs
from a shell variable set once, and the four packages asserted to resolve
inside the worktree before the first verdict:

```
brain.__file__      /home/ryan/Repos/hexapod-census/brain/src/brain/__init__.py
perception.__file__ /home/ryan/Repos/hexapod-census/perception/src/perception/__init__.py
mind.__file__       /home/ryan/Repos/hexapod-census/mind/src/mind/__init__.py
body.__file__       /home/ryan/Repos/hexapod-census/body/src/body/__init__.py
```

The four `.pth` sha256 prefixes, read before and after every run:
`ecf7a632328ca39b` body, `74a52cf07e20ad19` brain, `30109e33ee9b1501` mind,
`52d413a589a5e3b7` perception -- **unchanged**, and `uv` printed no "Creating
virtual environment" line.

**NOT run, and not claimed:** `make lint`, `make test`, `make test-orders`,
`make test-clock`, or any four-gate receipt. The brief forbade them and the
whole-tree consequence of this change is unmeasured here (see section 6).

---

## 4. The exit-code table, and decisions 1-3

### 4a. Exit codes

| code | meaning | emitted by |
|---|---|---|
| **0** | green: every gate exited 0 and no census found a foreign tree | `tools/four_gates.sh:430` `exit 0` |
| **1** | **a RED GATE**: at least one gate exited non-zero. One bit, never `exit $rcs`, because `exit` truncates to its low 8 bits and four gates exiting 64 each sum to exactly 256 and report SUCCESS | `:429` `test "$rcs" -eq 0 \|\| exit 1` |
| **2** | a usage or setup refusal: no output directory, a mode flag with no argument, a derived root git will not name as a repo root | `:84`, `:87`, `:88`, `:89`, `:90`, `:250`, `:253`, `:266` |
| **3**, **4** | `--nvrm-self-test` refusals: the `--since` mechanism returns nothing over the whole boot; the bound truncates | `:131`, `:134` |
| **96** | **the caller's stale-pin refusal.** NOT emitted by `four_gates.sh` -- `grep -n '96'` over the file is empty. It lives in the receipt wrapper (`~/bench-archive/receipt-template.sh:94`, `budget-20261006/receipt.sh:147`) and fires BEFORE gate 1 on a `sha256sum -c` mismatch, naming the test that would red gate 2 seven minutes in | the caller |
| **97** | **a CENSUS VOID.** Another session's pytest tree was on the box before a gate, or the tracked census could not be RUN at all | `:356` `census before "$g" \|\| exit 97` |

**A VOID IS NOT A RED, and that is the whole reason it has its own code.** A
red says the tree under test failed. A 97 says the MEASUREMENT is void: the
box was not still, so the gate's green or red is a reading about no tree at
all. A caller that cannot tell them apart will either publish a void receipt
or file a void as a defect of the code and go looking for a bug that is not
there. `$rcs` is not involved in a 97 and a void receipt prints no
`sum-of-exits`, so nothing can read a void as a verdict either.

An unrunnable census is folded into 97 rather than given a code of its own,
because an instrument that cannot run voids the measurement exactly as an
overlap does -- and "the census was not taken" and "the census found
something" are both "this receipt measures nothing".

### 4b. Decision 1: the engine restart on a 97 is the CALLER's

**gx10-1's own call, and it OVERRIDES the brief's step 1.** Its reason:
`four_gates.sh:18` states the file's own contract -- "This file does not touch
the engine; stopping it is the caller's business" -- and the 62-hour outage of
2026-10-10 is in its header because the guard lived downstream of the thing
most likely to fail. So `four_gates.sh` writes the VOID line and exits 97 and
does nothing else. The engine restart on a 97 belongs to
`~/bench-archive/window_receipt.sh`, which owns the outage, the transient
`--user` guard timer and the serve-line confirmation.

**That is free, because the caller already does it.**
`window_receipt.sh:78-83`: `four_gates.sh` runs, then `start_engine` runs
**unconditionally** on the next statement, and `disarm_guard` only on
`ERC -eq 0`. A 97 therefore already restarts the engine by the fast path with
the guard still armed until the engine is confirmed up. Section 5 is what the
caller must add, and none of it is the restart.

### 4c. Decision 2: the codes

0 / 1 / 96 / 97 as ruled; the full table including 2, 3 and 4 is section 4a,
read off the file rather than remembered.

### 4d. Decision 3: the live perception unit is excluded BY SHAPE -- VERIFIED

gx10-1 asked for this to be checked against the matcher and the live process's
real argv rather than relied on. **It discriminates. Measured 2026-10-13 on
this box with the unit live:**

```
MainPID 1095572
  argv   /home/ryan/.local/bin/uv run --with nvidia-nvimgcodec-cu13==0.9.0.20
         --with opencv-python-headless==5.0.0.93 --with tensorrt==11.3.0.99
         --with cuda-python==13.4.1 perception-tick
  cgroup 0::/user.slice/user-1000.slice/user@1000.service/app.slice/perception.service
child 1095587
  argv   ~/.cache/uv/builds-v0/.tmpgeJBP4/bin/python
         ~/.cache/uv/builds-v0/.tmpgeJBP4/bin/perception-tick
  cgroup (the same)

tools/box_census.sh  ->  0 lines
```

Walked through the matcher (`box_census.sh:117-151`), both processes:

* **MainPID**: `b0` is `uv`, so `is_pytest` needs `$5 == "run" && $6 == "pytest"` -- `$6` is `--with`. The `-m` scan starts at `$6` for a `uv run` and meets `--with`, never `-m` or `-c`, and walks off the end. `is_replay`'s branch IS entered (`b0 == "uv"`) and scans every field for `--replay`: **there is none**, so `is_replay` stays 0.
* **the child**: `b0` is `python`, `b1` is `perception-tick`, neither is `pytest`; the `-m` scan starts at `$5`, which is the `perception-tick` path, and finds no `-m`. `is_replay`'s branch IS entered (`b1 ~ /perception-tick/`) and finds no `--replay`.

So the exclusion is real, and it is by shape: **there is no unit name in the
matcher to go stale**, and a `--replay` tick IS matched
(`tests/test_box_census.py::test_a_replay_perception_tick_is_seen`). The
cgroup filter added here does not touch it either way -- perception's cgroup
differs from a receipt's, so if the shape ever stopped discriminating the unit
would read as FOREIGN and void every receipt loudly rather than silently. The
exclusion fails CLOSED, which is the direction that is wrong noisily.

---

## 5. What `window_receipt.sh` must add for the 97

It lives at `~/bench-archive/window_receipt.sh`, outside the repo, so it was
not edited. Four changes, all in its last third; **none of them is the engine
restart**, which it already does unconditionally at `:81`.

1. **`:78` capture the status into a variable on the same statement.**
   Today `:78-79` is `bash tools/four_gates.sh ...` then
   `log "  four_gates.sh exited $?"`, which READS the status correctly and
   KEEPS it nowhere -- after that `log`, `$?` is the log's. It becomes:
   ```
   bash tools/four_gates.sh "$OUT/gates" > "$OUT/four_gates.stdout" 2>&1; FRC=$?
   log "  four_gates.sh exited $FRC  (0 green, 1 a red gate, 97 a census VOID)"
   ```
2. **`:89` the verdict grep must be able to print a VOID.** Its pattern is
   `'^GATE |sum-of-exits|^TREE|^HEAD|dirty-lines'`, and a void receipt carries
   no `sum-of-exits` and fewer `GATE` lines, so the verdict block would print
   a short list and say nothing about why. Add `|^VOID|^RECEIPT void|^  CENSUS-PROC`.
3. **A branch on 97 that says VOID and not RED.**
   ```
   if [ "${FRC:-1}" -eq 97 ]; then
     log "######## RECEIPT VOID (census, exit 97): another session's pytest tree"
     log "  NOTHING PUBLISHES. Re-run on a still box; the void log is the record"
     log "  of the attempt, not a defect of the tree."
   fi
   ```
   A 97 must not reach a push gate as a red and must not reach it as a green.
4. **`:88`'s 800-byte floor is for a GREEN receipt.** A void receipt is
   shorter (header plus one or two gates); it is comfortably over 800 bytes as
   the block stands today, but the floor is a green-path check and should say
   so, or a smaller void one day reads as "NO RECEIPT FILE".

Nothing else. In particular the guard arming at `:67`, the `docker stop` at
`:69`, the unconditional `start_engine` at `:81` and the
`disarm_guard`-only-on-confirmed-up at `:83` are already correct for a 97 and
should not be touched.

---

## 6. Step 2: the window, and the residue in words

**What the change buys.** The census is taken twice per gate: before it (which
enforces) and at its end (which records). Each gate's run is therefore
BRACKETED, and the box is read 2N times per receipt instead of never. For
every gate but the last, the end-of-gate reading and the next gate's pre-gate
reading are the same instant, and that one enforces.

**THE RESIDUE, stated and not closed. A tree that appears AND finishes inside
a gate's run is seen by neither bracket and by nothing else in this file.**
`make test-orders` is about 22 minutes on this box. A foreign `pytest` that
starts at minute 3 and finishes at minute 17 of that gate is invisible to the
census before it, invisible to the census after it, and the receipt reads
green. That is exactly the shape of the event the 2026-10-03 rule was written
for: a ten-test file ran undetected inside Part B's receipt window. Nothing
here closes it, and no point sample can -- 2N samples over a 48-minute run is
still a sampler with a 10-to-22-minute blind interval, not a watcher. Closing
it needs a continuous reading (a detached 1 Hz census in its own cgroup whose
log the receipt reads at the end), which is stated so the residue's size is
readable and is **not proposed here**, per the brief.

Two smaller residues, named so they are choices and not blind spots:

* **The last gate's end-of-gate census is RECORDED and does not enforce**, so
  an overlap first visible at `test-clock`'s end voids nothing. Considered and
  declined: for every other gate `after N` and `before N+1` are the same
  instant and `before N+1` already enforces, so enforcing `after` would change
  exactly one instant of coverage -- the receipt's last. It is a one-clause
  change (`census after "$g" || exit 97` on `:362`) and it is gx10-1's if it
  wants it; I left it as a record because the brief said record.
* **THE CGROUP FILTER IS ONLY AS GOOD AS THE RECEIPT HAVING ITS OWN CGROUP,
  and this one is load-bearing.** Run under a transient `--user` unit, as
  `window_receipt.sh`'s own header says to (`systemd-run --user`), the receipt's
  cgroup is that unit's and every foreign pytest is outside it. Run BARE from a
  terminal, the receipt's cgroup is the terminal's `vte-spawn-*.scope`, and an
  AGENT's pytest in that same scope reads as own-cgroup and is MISSED -- which
  is precisely the 2026-10-02 crossing (an agent's short `tests/rules/` runs
  overlapping a receipt's replay child) and the reason that receipt had to be
  stopped through its UNIT, the cgroup taking the whole tree. The detachment
  rule and this filter are the same rule from two ends. The receipt prints its
  own `cgroup` row already, so a reader can see which case a given receipt was;
  the precondition is now written at the function.

* **A foreign tree makes `make test` RED rather than VOID, on a real
  receipt.** `make test` runs `tests/test_four_gates.py`, which drives five
  inner receipts through the real script and the real census. A foreign pytest
  during the `test` gate makes those inner receipts exit 97, their
  `assert got.returncode == 0` fail, and the gate go RED. The outer receipt's
  own pre-`test-orders` census will then also void, so the outcome is a 97 with
  a red `test` log inside it -- correct in substance, confusing in the log.
  This is a property of a receipt script whose test drives itself and is
  recorded rather than worked around.

### 6a. The brief's optional extra: a per-gate `pytest --co` count -- **DECLINE**

Recommended: **decline it for this purpose.** gx10-1 decides.

Reason: it does not measure the residue. **Name the state that would change
this number** -- a `pytest --collect-only` count on OUR tree, compared against
the count in the receipt's own gate log, is downstream of our tree's
collection and nothing else. A foreign pytest running in another tree for
fourteen minutes inside our `test-orders` gate changes it by exactly zero. It
would be a blind instrument for the question asked of it, published beside a
real one, which is the fault family this repo has paid for most often.

It is a good instrument for what it DOES measure -- collected-count drift, a
test file silently not collected, two boxes' totals that will not reconcile --
and that is precisely brief 160's Part A and Part B, which gx10-2 is building
now (the module-level `importorskip` line and the declared tokenizer set, so
a receipt's collected count is reconcilable from the skip lines alone). Adding
a third count here would duplicate it in the one file both boxes are editing
this hour. If gx10-1 takes it anyway, it belongs with 160's lines and not with
the census.

---

## 7. What is not established

* **No whole-tree run was taken**, so the effect of these two files on
  `make test`'s collected count and on the other two gates is unmeasured. The
  new arms add 4 collected tests to `tests/test_four_gates.py` (20 -> 24 in
  that file, measured; 48 with `tests/test_box_census.py`'s 24). The receipt's
  own reconciliation is gx10-1's, on the union tree after 160 lands.
* **The 97 path has never run under a real `window_receipt.sh` window**, and
  cannot until section 5's edits land. The arms drive it through the planted
  repo with a stubbed `make` and a stubbed census; that is the script's own
  plumbing and makes no claim about a real window.
* **160's two likely shapes for this loop were SIMULATED against the source
  arm and both pass** -- so this is established rather than hoped. `test-overlay`
  added as a NAME in the gate list
  (`for g in lint test test-overlay test-orders test-clock; do`) passes, because
  the list is pinned at `lint test` plus any further lowercase names; and
  `test-overlay` added as its OWN `make` invocation inside the loop body
  (160's A.2 wording: "a fifth step inside the `test` gate ... its own
  invocation, its own log") also passes, because the `make` assertion is
  anchored on `make "$g" ` with the VARIABLE, so a literal `make test-overlay`
  line is not counted and `len(makes) == 1` holds. Both simulations were
  applied to `tools/four_gates.sh`, driven, and reverted to the pristine
  sha256. What is still NOT established is 160's real diff, which is not on
  origin and which I did not read -- a verdict changed, a renamed loop variable
  or a gate list that no longer starts `lint test` would each need the pin
  adjusted, and the adjustment is in the regexes at `tests/test_four_gates.py:634`, `:639` and
  `:642`.
* **The base rate of real overlaps is unmeasured.** Two are on the record
  (2026-10-02 10:13Z, the four-generations-deep survivor; 2026-10-02 19:5xZ,
  the Part B agent against the receipt), both found by hand after the fact.
  The census is the instrument that would make it a rate; this change is the
  first receipt-side reading of it on this box.

---

## 8. The rebase onto 160, and the three faults it exposed

161 was built on `f0e72622` and rebased onto `ede416e5` (160: `d4da41bb` code,
`ede416e5` docs). `tools/four_gates.sh` **auto-merged with no conflict** and
`tests/test_four_gates.py` conflicted append-against-append, both blocks kept.
A clean text merge of that script was not a correct merge, and the three things
below were all found by looking rather than by a test going red first.

### 8a. THE FIFTH GATE HAD NO CENSUS, AND THE MERGE WAS CLEAN

160 adds `test-overlay` as a fifth gate **inside** the gate loop but in its own
`if [ "$g" = "test" ]` block, after `make "$g"` has already run. It is a gate by
every test this file applies: it has a `GATE test-overlay exit N` line, its
status enters `$rcs`, and it increments `gate_count`, which is what the verdict
prints as `over 5 gates`.

161's `census before "$g"` fires at the top of the iteration -- **before `make
test`, which is seven minutes earlier.** So after the merge the fifth gate was
the one gate with no census immediately before it: the exact hole 161 exists to
close, reintroduced by a merge that git reported as clean and that `bash -n`
accepted. Closed with `census before test-overlay || exit 97` and
`census after test-overlay`.

**And 161's own arms could not see it.** The three source-level clauses match
the literal `"$g"` and assert it appears exactly once -- which a five-gate
script with four censuses satisfies perfectly. So a fourth clause was added
that counts, with **the script's own `gate_count` increments as the
denominator** rather than a literal 5 or the `for g in` list, which does not
name the fifth gate. Driven red by removing the new call:
`1 pre-gate census call(s) for 2 gates ... census=[373] makes=[375, 478]`,
restored byte-identical (`4997287ab55d5ae6` both sides).

### 8b. 160's COLLECTION CENSUS HAS NEVER RUN ON THIS BOX, AND SAID NOTHING

160's `test` gate calls the collection census as
`"$REPO/.venv/bin/python" "$REPO/tools/module_level_skips.py" --receipt`.
**`$REPO/.venv` exists in the main checkout and NOT IN A WORKTREE** -- and every
receipt on gx10-1 is taken from a worktree, 140's included. So on this box that
command could not run, and because it is `2>&1 | sed 's/^/  /'`, the pipe hands
the exit status to `sed` and nothing reaches `$rcs`: **the symptom is a MISSING
LINE in the receipt, not an error.** A reader would see a receipt with no
collection census and no reason given, which is this repo's own
empty-instrument-passes family in another box's code. It surfaced only because
two of 160's arms went red on the rebase.

Fixed by resolving the interpreter -- `MODULE_SKIP_PY`, then
`$REPO/.venv/bin/python`, then `$UV_PROJECT_ENVIRONMENT/bin/python`, then
`python3` -- and by **making the absence loud**: if none resolves, the receipt
prints `module-skips UNREAD: no interpreter found ... THIS IS NOT A ZERO AND NOT
A CLEAN TREE`. A fallback is safe here *only* because the tool prints its own
`sys.executable` beside its numbers: `.venv/bin/python` reads 34 uncollected on
this box and a bare `python3` reads 51, both correct and about different
environments, and the printed interpreter is what stops the two being quoted as
one. 160's arm now pins `MODULE_SKIP_PY` to its own `sys.executable`, so the
count it asserts and the count the script produces are about one interpreter.

This is gx10-2's code and the defect is a LAYOUT assumption, not a logic error:
the author's box runs receipts from a checkout that has `.venv`.

### 8c. UNIQUENESS STANDING IN FOR IDENTITY

161's loop-shape arm asserted `len(dones) == 1` over the whole executable file
to identify the gate loop's closing `done`. That is a claim about the file, not
about the loop. Adding the interpreter resolution above -- a `for _cand in ...;
do ... done` elsewhere in the same function -- made it red with
`AssertionError: ([441, 489], 375)` **while the gate loop was untouched.**

The pin was right to fire and wrong in what it named. The matching `done` of a
`for` is the one at the **same indentation**, which is a structural fact about
the block; "the only `done`" is a global count that any unrelated loop
falsifies. Now matched by the `for g in` line's own leading whitespace. The
general form: **when a pin identifies a thing by its uniqueness, the next
addition anywhere in the file is a false positive, and a false positive in a
shape pin trains the reader to weaken it.**
