# 247: a pre-check runs before any receipt is armed

Box: gx10-2, 2026-10-26. Built on `wt/281-names` in `/home/ryan/build/wt-269`,
rebased onto `origin/main` before the first edit, as the brief's 2026-10-25
amendment requires, and twice more before the arm (section 3.1).

no-row-moved: an operational tool only -- `make precheck` and the gate that
refuses an un-pre-checked tree. No faculty, output, expression or console
surface of the robot moved, so no audit row of `docs/architecture/personality.md`
moves with this landing and none should. Every path is spelled from the repo root; every
citation into `tools/four_gates.sh` and `tools/window_receipt.sh` is by SYMBOL,
because both are under concurrent edit on the other box.

## 0. The premises, re-read against origin

**The brief's central premise reproduces.** `make precheck` does not exist, no
entry point reads any marker, and nothing anywhere enforces CLAUDE.md's "a
pre-check runs EVERY gate the receipt runs": `grep -rn precheck` over the
tracked tree before this landing matched two comment lines in
`deploy/qwen38-exl3-receive.sh` about disk arithmetic and nothing else.

**`make lint` costs 5.0 s on gx10-2** (measured here 2026-10-26, this worktree,
`UV_PROJECT_ENVIRONMENT` at the live venv): ruff, `tools/shadow_lint.py` over
681 files, `tools/record_check.py`. That is the number step 1's "lint first"
rests on, and it is small enough that the pre-check's whole cost is its pytest.

### 0.1 The brief's instrument does not answer the brief's own motivating case

Step 1 says to find the importers "by AST, through `tools/union_check.py`'s
walker or a sibling, since the same AST walk answers 'which tests import the
modules this span touched'". **Measured first, before anything was built:**

    union_check.py_read_hits(tests/test_window_receipt.py,  ["tools/window_receipt.sh"])  -> 0 hits
    union_check.py_read_hits(tests/test_nightly_receipt.py, ["tools/nightly_receipt.sh"]) -> 0 hits
    union_check.py_read_hits(tests/test_four_gates.py,      ["tools/four_gates.sh"])      -> 5 hits

Zero on exactly the pair whose absence cost gates246 a FULL window, and the
third line is the denominator that makes those zeros readings rather than a
broken call. Two independent reasons, and **neither is a defect in
`union_check.py`**:

1. **A shell script is not a module.** `tools/window_receipt.sh` is imported by
   nothing, so no import walk of any kind -- the brief's, mine, or a better one
   -- can connect it to its tests.
2. `union_check.READ_CALLS` matches a path inside a READ CALL's own expression,
   and `tests/test_window_receipt.py` spells its subject as
   `TOOL = REPO / "tools/window_receipt.sh"` at module level: a `BinOp` under no
   call at all. `union_check` is RIGHT to miss it -- its question is "does a gate
   READ this docs file", where a citation is noise and 71 hits were once printed
   above a push.

So the selector built here has **three matchers and not one**, each named
separately in its output because they are three different strengths of
evidence, and the weakest of the three is the only one that answers for the
files the brief was written about. Section 2.1 has the design.

### 0.2 What the amendment settles, and what this landing did with it

The 2026-10-25 amendment rules that 247 **imports** `union_check`'s walker, or
copies it to a sibling and says so, and does not edit `union_check.py` (283 owns
it on gx10-1). Done, and `union_check.py` is byte-identical at this landing:
`tools/span_tests.py` imports `union_check` and uses **`is_docs_only`** -- the
docs-only rule has one owner and this is not a second speller of it -- and
imports `receipt_mode.span_paths` for the merge-base rule and
`receipt_mode.PACKAGES` for the four source roots, for the same reason. The
import walk itself is a sibling in `tools/span_tests.py`, and the module's
docstring carries the measurement above so nobody replaces it with the walker
twice.

### 0.3 Other premises

| premise | state at origin |
|---|---|
| the pre-check rule has no enforcement | confirmed; the rule line in CLAUDE.md is prose |
| `.precheck/` is free as a name | confirmed: no such path, no `.gitignore` entry, no reader |
| 98 is free as an exit code | confirmed over `four_gates.sh`, `window_receipt.sh` and `arm_watcher.sh` (0, 1, 2, 70, 90-97 in use) |
| `tools/union_check.py` is 283's | confirmed unedited here |
| `pyproject.toml`'s `addopts` carries `-q` | **does not reproduce**: `addopts = "-p no:cacheprovider --import-mode=importlib"`. CLAUDE.md's "addopts carries `-q`: a second `-q` suppresses the summary" and the `Makefile`'s own `test-clock` comment ("the `-q` below is the SECOND one") are both describing a state this tree left. The pre-check's collection still clears `addopts` with `-o addopts=` and re-passes what it needs by hand, as `receipt_mode.replay_files` does, because a count read under the project's own addopts is a count read under whatever a later edit puts there. Routed to the planning session, not corrected here: `pyproject.toml` is SHARED INFRA and the two stale sentences are in files 280 and 283 are holding. |

## 1. The architecture of record

**No row in `docs/architecture/personality.md` changes, and the reason is the
brief's own header line: "Serves: none (an operational tool that changes no
behaviour of the robot's); section 14's rule read."** 247 adds `make precheck`,
`tools/precheck.sh` and `tools/span_tests.py` and puts a refusal in
`tools/four_gates.sh` and `tools/window_receipt.sh`. It touches no faculty of
the mind, the social layer, perception's outputs, the body's expression or the
console. Section 14's audit is about what the robot DOES; a gate that decides
whether a tree may be certified is not a behaviour it has. Section 14 was read
before this was written (dated 2026-10-26 at this tree, 50 audit rows) and no
row names the receipt chain. This is the same reading 246 made for the same
reason, and it is stated again rather than cross-referenced because a results
file numbered 176+ has to name the file itself.

## 2. What was built, and what the building found

### 2.1 `tools/span_tests.py`: which tests a span's changes reach

Three matchers, each labelled in the output:

* **`in-span`** -- a `tests/**/test_*.py` path the span itself changed. The
  strongest: the span edited the file.
* **`importer`** -- a tracked test file whose AST `import` / `from ... import`
  names a module the span changed. Exact: an import is a fact about what the
  interpreter will load. `from a.b import c` contributes BOTH `a.b` and `a.b.c`,
  which is the one form in which an imported submodule hides inside the `names`
  list; and importing a PARENT package is not a hit on a changed child, or every
  test importing `brain` would be selected by every change under it.
* **`named`** -- a tracked test file that names a span path in a STRING
  CONSTANT, anywhere in the module. Broader than `union_check.py_read_hits` on
  purpose, for the measured reason in section 0.1. It is the weakest instrument
  and it is the one that puts `tests/test_window_receipt.py` and
  `tests/test_nightly_receipt.py` back in the set.

**Driven on the gates246 span, which is the arm this whole tool is for:**

    $ tools/span_tests.py --paths tools/window_receipt.sh tools/nightly_receipt.sh
    span: 2 path(s); 2 code, 0 docs-only
    changed modules: 0
    changed paths that are NOT modules: 2 -- tools/window_receipt.sh, tools/nightly_receipt.sh
    scanned 378 tracked test file(s) under tests/ -- parsed 378, in-span 0,
      unparseable 0, unreadable 0, unresolved relative imports 14
      select named     tests/test_arm_watcher.py       names tools/window_receipt.sh
      select named     tests/test_four_gates.py        names tools/window_receipt.sh
      select named     tests/test_nightly_receipt.py   names tools/nightly_receipt.sh
      select named     tests/test_push_gate.py         names tools/window_receipt.sh
      select named     tests/test_receipt_mode.py      names tools/window_receipt.sh
      select named     tests/test_window_receipt.py    names tools/window_receipt.sh
    verdict: SET -- 6 test file(s) selected for this span

Both files gates246 spent eighty minutes to find are in the set, and the run
that would have shown their 40 failures costs seconds.

**THREE VERDICTS OVER AN EMPTY SET, because "clean", "unreadable" and "not
applicable" are not one answer.** `SET` (k>0, exit 0); `EMPTY (NOT APPLICABLE)`
when the span publishes no code by `union_check.is_docs_only` -- an inapplicable
question, exit 0, and `make lint` is the whole pre-check for a docs-only span,
which is what CLAUDE.md's docs-only push route already says; and `EMPTY OVER A
CODE SPAN`, **exit 4, a red**, because either the change has no test or the tool
failed to find it and both want a human before eighty minutes are committed.
`UNMEASURED` (exit 2) is a fourth word and never an empty set: it is what a span
`receipt_mode.span_paths` could not read, or a tracked-test population below
`MIN_TRACKED` (50, against 378 today), comes back as.

**What it proves before it prints a zero**, which is results 246 part 4's "one
shape under all five faults" turned into output: the population is printed as a
denominator; every file that could not be PARSED is named and `parsed` is
printed beside the population so the two can be compared; and the count of
relative imports the walk cannot resolve is printed -- 14 in this tree, all of
them test-to-test, so the line is a reading and not a constant.

**STATED LIMIT, ONE HOP.** A test is selected when IT names or imports a changed
module, not when something it imports does. That is what the brief asks for and
the closure's cost is unbounded; section 4 has the measured consequence of the
other direction.

### 2.2 `tools/precheck.sh` and `make precheck`

`make lint`, then ONE pytest over the selection, then the marker. Five exit
codes, each its own event: 0 green, 1 a red gate (lint or the tests), 2 refused
(usage, a handed root that is not the resolved one, an unreadable span, no `uv`,
packages importing from another tree), 4 the empty set over a code span, 5 a
dirty tree. **`make` exits 2 on any failed recipe whatever the recipe returned**,
so `make precheck` tells GREEN from NOT-GREEN and nothing finer; the Makefile
says so and `tests/test_precheck.py` drives the script, never the target.

Four things it does that the brief does not ask for, each with its reason:

1. **A DIRTY TREE REFUSES (exit 5).** The marker names a TREE ID and a dirty
   tree's run did not test the tree that id names -- the span is computed from
   COMMITS, which is why `receipt_mode.py` refuses for the same reason. Paths
   named and not only counted (task 204), bounded at ten.
2. **THE IMPORT SITE IS ASSERTED**, by calling
   `receipt_mode.assert_imports_inside` rather than respelling it: a bare pytest
   from a worktree resolves the four packages through the live venv's editable
   `.pth` files to the MAIN checkout, and a green about another tree is worse
   than no green. A tree with fewer than four `*/src` directories reads NOT
   APPLICABLE with its count, as `four_gates.sh` does.
3. **A SELECTION THAT COLLECTS NOTHING IS UNREADABLE, NOT GREEN.** The collected
   count is taken first, printed before the verdict (the brief's wording), and
   an absent `N tests collected` line refuses -- a selection that collects
   nothing certifies nothing, and a parser that read silence as success is the
   shape the Makefile's clock-sweep comment already records.
4. **RESOLVED BESIDE HANDED** (CLAUDE.md). `make precheck` passes `$(CURDIR)`;
   the script derives its own root from `BASH_SOURCE` and refuses when the two
   differ, so a `make` run from one tree against another tree's tools dies
   rather than certifying a tree id nobody tested.

The marker's NAME is the tree id, so the gate's read is a stat; its FIRST LINE
repeats the tree id, so a marker copied between trees is caught by its contents
and not only by its name. **Keyed on the TREE and not on HEAD**: a message amend
churns the commit hash and changes nothing that was tested, which is why the
receipt prints TREE beside HEAD at all, and a HEAD-keyed marker would send an
operator back through eighty minutes over a byte-identical tree.
`.precheck/` is gitignored, for the reason the infra pre-flight was given `-B`
in 246: an instrument must not trip the assertion it exists to serve.

### 2.3 The refusal, in both entry points

`precheck_gate` in `tools/four_gates.sh`, called once on the receipt path and
reachable alone through `--precheck-self-test`; `_wr_precheck_gate` in
`tools/window_receipt.sh`. **Exit 98**, documented beside 93, 94, 95 and 97.

**FOUR STATES AND NOT TWO**, in both copies, pinned equal by an arm that reads
the `state=` assignments rather than the prose:

* `CERTIFIED` -- a marker for this tree whose own first line agrees.
* `NOT CERTIFIED` -- the directory is READABLE and holds no marker for this
  tree, **with the count it does hold**. "No marker at all" and "markers for
  three other trees" are different stories and only the second means "you
  pre-checked, then committed again".
* `UNREADABLE` -- the tree id, the directory or the marker could not be read.
  Its own sentence, with `ls -ld` in the line, and it deliberately does NOT
  print the "0 marker(s)" denominator: a count nobody could take is the
  convincing zero itself.
* `MISMATCH` -- a marker at this tree's name whose contents name another tree,
  which is what a `cp -a` or an `rsync` of a checkout produces.

`--no-precheck '<reason>'` is the one override, logged with the STATE it
overrode as well as the reason, on `--allow-stale-infra`'s and `--cross-hold`'s
shape. **An EMPTY reason is refused and is not read as an absent one**: this is
results 246 part 4 fault 2 by name, where `-n "${NIGHTLY_GATES_PROBE-}"` could
not tell an injected empty string from an unset variable and the nightly probe
fell through to the live box. The wrapper's env override is tested with `+x`
(SET-ness, which is the question being asked) and an empty `WR_NO_PRECHECK` is
its own refusal.

**THE WRAPPER ASKS FIRST, AND ASKS ABOUT `$W`.** The gates' copy is the right
one for a direct call, but by the time the gates run the wrapper has armed the
restore timer and taken the robot's engine down -- a refusal that arrives there
has cost the outage it exists to save. The wrapper asks before `arm_guard` and
before `docker stop`, and it asks about the tree under receipt, not about the
tree it is tracked in. A forwarded `--no-precheck` is read and deliberately LEFT
IN the argv: a wrapper that consumed it would pass its own gate and be refused
at the gates with the engine already down -- the `--force-window` shape with the
sign flipped.

**LIGHT IS PRE-CHECKED TOO.** gates207, gates242 and gates176 were each re-run
on a red a short run would have caught and nothing about that is a property of
the mode, so the gate sits above the mode branch and an arm pins that it is not
quietly scoped to FULL.

### 2.4 What the building found in its own work

**A pattern that matched the harness running it.** Four arms in
`tests/test_precheck.py` asserted "no pytest ran" as `"pytest" in line` over the
recorded stub calls -- and every recorded line matched, because pytest's own
`tmp_path` is under `/tmp/pytest-of-ryan/pytest-NNN/` and the repo path inside
the `make` lines carries the word. A pattern that can match the searcher counts
a pool and calls it a population: gx10-1's census `grep` matching its own shell
(results 282 section 13.6), reproduced inside a test double written the same day
the lesson was read. Anchored on the recorded PROGRAM NAME now, which is the
discriminator the substring was pretending to be, and the helper carries the
record.

**The arms were written against stdout, and `four_gates.sh` does not print
there.** The header-and-gates block closes with `} > "$DIR/receipt.txt" 2>&1`,
so every `infra` and `precheck` line a reader quotes is in that file and the
process prints three lines. Six arms asserted on `got.stdout` and failed on
output that was correct; an arm written the other way round -- asserting an
ABSENCE on stdout -- would have passed on a script that printed nothing at all.
`_receipt_text` is the one reader now and its docstring says why.

**Two sandboxes, not one, and the second was found by the suite.** The 27 arms
that drive `_plant_census_repo` build their own git root, so teaching
`_sandbox` to write a marker fixed 126 arms and left 27 refusing at 98. Both
fixtures write `.gitignore` AND the marker: ignoring without tracking the
`.gitignore`, or tracking without ignoring, each moves `git status --porcelain`
by one line in a tree whose dirty-lines several arms read.

**Three arms drive the tracked script against the REAL repo, and they are now
hostage to one more thing.** Results 246 part 4 fault 3 named this exactly: a
gate that reads the repo's state makes every arm that runs it a function of the
session. Those three already pass `--allow-stale-infra` through a named
constant; they now pass `--no-precheck` through a SECOND named constant --
two constants, because they are two decisions about two different questions and
a reader who deletes one must not silently lose the other. The gate itself is
driven by sandboxed arms and by `--precheck-self-test`, so nothing here is its
only reading.

## 3. Wall time: what the pre-check costs against what it saves

**THIS SPAN, measured three times on this box** (`make precheck`, gx10-2,
2026-10-26, each run on a differently-rebased tree, same span):

| run | tree | lint | selection | pytest | total |
|---|---|---|---|---|---|
| 1 | `9cf70319` | 5 s | 18 files, 876 collected | 173.95 s | **3 m 02 s** |
| 2 | `c1dd6173` | 5 s | 18 files, 876 collected | 172.80 s | **2 m 54 s** |
| 3 | `af689493` | 5 s | 18 files, 876 collected | 174.20 s | **2 m 54 s** |

Against **gates247's own FULL receipt: 4,628 s** (06:12:04Z -> 07:33:12Z, five
gates). **The pre-check is 3.8% of the receipt it stands in front of**, and
869 of the 876 passed in all three runs with 2 skipped and 5 deselected.

The selection is the thing worth reading. The span changes `Makefile`,
`tools/four_gates.sh`, `tools/window_receipt.sh`, `.gitignore` and two new
tools, and it changes four test files; `tools/span_tests.py` picked **eighteen**
-- the four in the span plus fourteen more, every one of them by the `named`
matcher, `tests/test_arm_watcher.py`, `tests/test_push_gate.py`,
`tests/test_receipt_mode.py`, `tests/test_nightly_receipt.py`,
`tests/test_box_census.py`, `tests/test_job_grid.py`,
`tests/test_clock_shift.py`, `tests/test_shadow_lint.py` and the four
`tests/deploy/` files among them. **That is the gates246 fault, caught in
advance on the landing that fixes it:** fourteen files this span does not name,
run by hand in under three minutes, where gates246 found two of them after
eighty.

**A LIGHT span, measured at this tree.** 287's code span
(`22e3ce0f2^..22e3ce0f2`: `brain/src/brain/integrations/roon.py`,
`brain/src/brain/row_keys.py`, `brain/src/brain/tools/registry.py`, three test
files and two docs paths) selects **73 test files**, collects 2,598 and runs in
**85.7 s**; with `make lint`'s 5.0 s the whole pre-check is **about 91 s**
against a LIGHT receipt's ~700 s suite, and against the ~4,800 s of the FULL
receipt a misclassification would cost.

**And the figure is 73 because of `brain/src/brain/row_keys.py`**, which most of
the tree imports. That is the measured shape of the one-hop limit from the other
side: a span touching a widely-imported module selects a large fraction of the
suite and the pre-check approaches the suite's own cost. It is the right
behaviour -- the alternative is a cheap run that misses the files the change
reaches -- but it means the saving is a function of the span and the figure
above is one span's, not a constant.

## 4. The receipt

### 4.1 The mode, in the classifier's words

Quoted whole from the receipt's own first lines, the classifier's and not this
box's:

    mode: FULL
    reason: FULL: Makefile is shared test infrastructure (Makefile), which
      reaches tests this span does not name
    reason: FULL: tools/four_gates.sh is shared test infrastructure
      (tools/four_gates.sh), which reaches tests this span does not name
    reason: FULL: tools/window_receipt.sh is shared test infrastructure
      (tools/window_receipt.sh), which reaches tests this span does not name

Three triggers, all of them rule 3. No perception path, no replay-marked test,
nothing collected only by `test-overlay`.

### 4.2 The window, and the three rebases it took to open

Armed 2026-10-26T06:11:59Z: `tools/arm_watcher.sh --task 247 --unit gates247
--ceiling derive --workdir /home/ryan/build/wt-269 -- tools/window_receipt.sh
/home/ryan/build/wt-269 /home/ryan/bench-archive/247/gates247a 90`. The ceiling
DERIVED to **5,977 s** from this box's last three FULL receipts (4,782, 4,695,
4,214 s: 25% over the longest, trailing 7). Announced in one line to both
sessions by bridge id: tree `af689493`, due 2026-10-26T07:51:36Z, OWNS gx10-2:
the decision service, STT, TTS.

**`origin/main` MOVED THREE TIMES BETWEEN THE FIRST PRE-CHECK AND THE ARM** --
`6a59269a`, then `8c6c16e5` through two more pushes -- every move docs-only, and
each one cost a rebase AND a re-certification, because the marker is keyed on the
tree and a rebase makes a new tree even when it brings no code. Three pre-checks
for one arm, nine minutes. **That is a real cost of this design and it is stated
rather than smoothed over**: a cheaper marker keyed on the code subtree alone
would have survived all three, and this landing does not build one -- the brief
asks for a tree id, a tree id is what a receipt certifies, and a marker that
certified "the code part of a tree" would be a second definition of what a
receipt covers. What it argues for is the hold, not a different key: after the
one-line ordering message asking both sessions to hold, the third rebase held
long enough to arm. The record already said this (`a receipt was armed and
refused at the gate because origin had moved between the operator's fetch and
the arm`); the pre-check moves that cost from after the eighty minutes to
before them, which is the whole point, but it does not make it zero.

### 4.3 The gates

`gates247a` -- FULL, five gates, **tree `af6894937fa2127a24d3e21c19f95f1287de44e8`**,
HEAD `2844742e`, over `origin/main` `8c6c16e5`, 06:12:04Z -> 07:33:12Z (4,628 s
against the 5,977 s ceiling). **sum-of-exits 0 over 5 gates: lint 0 test 0
test-overlay 0 test-orders 0 test-clock 0.**

* `test` **10,633 passed, 15 skipped, 17 deselected, 1 xfailed** in 670.6 s
* `test-overlay` 34 passed
* `test-orders` three invocations, 10,633 each (675.7, 673.0, 676.2 s)
* `test-clock` OK at +30, +180 and +400: "the 5 known artefacts, each with its
  property re-derived from this run, and nothing else"
* `dirty-lines-before 0`, `dirty-lines-after 0`
* per-file, from 246 step 6: `test_four_gates.py` 153, `test_precheck.py` 15,
  `test_span_tests.py` 20, `test_window_receipt.py` 50
* the replay gate SKIPPED by name, as it does on every receipt here: its
  `ARCHIVE` under `~/bench-archive/31` exists only on gx10-1.

**And the receipt carries this task's own gate, green, in the header it is read
from:**

    precheck CERTIFIED tree af6894937fa2127a24d3e21c19f95f1287de44e8
    precheck marker head 2844742e5da2312abf18c07e394408b9eebeaa2d
    precheck marker stamp 2026-10-26T06:11:37Z
    precheck marker base origin/main 8c6c16e59
    precheck marker lint 0
    precheck marker tests 18 file(s) selected; 876 tests collected; pytest 0 over 876

### 4.4 The push, and the guard

**`--push` REFUSED and was right to**: `origin/main` moved inside the window to
`4b5b99ea`, four paths -- `bench/290/gx10-1/probe_play_walk.{json,py}`, that
probe's log and `docs/results/290-...`. All four are docs-only by
`union_check.is_docs_only` (`bench/` is in `DOCS_PREFIXES`), so
**`--push-docs-union` is the mechanism** and it landed: incoming verdict 0,
twelve certified subtrees byte-identical to the receipted tree, union lint 0,
union test SKIPPED because the span classifies FULL and five gates had already
run. **ON ORIGIN `959d4d1c52f0119cf91b9ffab59ee6b1ae80e205`** at
2026-10-26T07:35:14Z, confirmed by `git merge-base --is-ancestor` after a fetch.
The window take `refs/push-take/receipt-done-gx10-2-1793001216` was released by
the push.

**THE RESTORE GUARD WAS LEFT ARMED, CORRECTLY, AND WAS THEN STOPPED BY NAME.**
`hexapod-tier-a-restore.timer` fires `docker start qwen38-flash`; on this box
that container does not exist, so `start_engine` returned rc 3 and the wrapper
left the timer armed on purpose ("the engine is not confirmed up"), which is the
right rule and the wrong outcome on a box with no engine. It was stopped by UNIT
NAME, never by pattern, and its absence confirmed by a listing in the same call:
`systemctl --user list-timers --all` greps 0, `list-units --all
'hexapod-tier-a-restore*'` empty. `gates247` itself is `inactive` and not
`failed`, reaped by `--collect`.

**A stated limit of the wrapper, not fixed here.** On a box with no Tier A, a
FULL receipt always ends `start_engine rc=3` and always leaves a timer armed for
the operator to clear. That is a real paper cut on gx10-2 and it belongs to
whichever brief next opens `tools/window_receipt.sh`; 247 does not widen its span
for it.

## 5. What this landing did NOT do, and who owns it

**The CLAUDE.md line in the brief's acceptance is NOT in this push.** The
acceptance asks that the pre-check rule line gain "enforced by `make precheck`,
247" in the same push; the constraints this worker runs under say the planning
session owns `CLAUDE.md` and `docs/RYAN-DECISIONS.md` and that a worker does not
edit either. The brief cannot be completed as written on that one point, so it
is recorded rather than substituted (CLAUDE.md's own rule). The exact amendment
for the planning session, in the "Naming a fault family does not inoculate"
paragraph:

> A pre-check runs EVERY gate the receipt runs, **enforced by `make precheck`
> (247): it writes `.precheck/<tree-id>` on green only, and `tools/four_gates.sh`
> and `tools/window_receipt.sh` refuse to arm at exit 98 without one;
> `--no-precheck '<reason>'` is the one override and is logged.**

**`tools/receipt_mode.py` is unchanged, and `SHARED_INFRA` did not gain
`tools/precheck.sh` or `tools/span_tests.py`.** The argument for adding them is
that they are receipt infrastructure; the argument against, which decided it, is
rule 3's own wording -- shared test infrastructure is where "a change reaches
tests the span does not name", and a LIGHT receipt over a change to either file
still runs `make lint` and the whole suite, `tests/test_precheck.py` and
`tests/test_span_tests.py` among them. The pre-check is upstream of the gates and
changes none of them. THE MODE IS THE CLASSIFIER'S, so the question goes to the
planning session rather than being settled by a worker's edit to the classifier.

**`tools/push_gate.sh` is untouched**, so the take-sightings imprecision gx10-1
raised mid-task (results 280 section 2.9: a released window's stamp is when the
reading box first observed the ref's absence, not when it was deleted) is left
exactly where they filed it. 247 does not enter that function and the span was
not widened for it.

**The nightly is untouched.** `tools/nightly_receipt.sh` invokes neither entry
point (`grep -n 'four_gates\|window_receipt\|arm_watcher'` is empty), so it
reaches no pre-check gate and this landing makes no claim about it.
