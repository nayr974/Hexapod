# Results 160: the two gates whose coverage is invisible (gx10-2)

Box: gx10-2. Brief: `docs/tasks/160-gates-whose-coverage-is-invisible.md`
(planning session, on this box's proposal of 2026-10-13 15:0xZ). Raw under
`bench/160/`.

**In plain words.** Two tests decided what a green receipt covered, and neither
said so. One file's 34 tests were outside every total either box has ever
quoted, because a module-level `pytest.importorskip` raises before pytest
discovers them; it had a target the whole time and that target was in no gate.
The other's case count was however many Qwen checkpoints happened to be cached
on the box — 4 here, 1 on gx10-1 — which was the whole of a 3-test difference
that cost two sessions nine dead hypotheses, and it moved under a cache sweep
with nothing recording that the coverage had changed. After this task the
receipt prints what it did not collect, then runs it; and the tokenizer gate's
population is declared, so the two boxes collect the same count and the
difference is in skip lines that name the missing repo.

---

## 1. What changed, in one list

| Thing | Before | After |
|---|---|---|
| `tests/rules/test_perception_sev.py`'s 34 tests | in no `make test` total; one entry in a `-rs` listing nobody ran | counted in the receipt as **uncollected**, then **run** by a fifth gate step |
| the receipt's view of collection stops | none | `module-skips …` line per receipt, from the tree and the venv |
| who may stop collection | anyone, silently | `tools/module_level_skips.py`'s `DECLARED`, pinned by equality |
| `test_align_head_candidate.py` cases | `glob.glob(...)`, 4 here / 1 on gx10-1 | 4 declared repos on both boxes, misses **skipped by name** |
| the tokenizer population | nowhere | one line per pytest run, under `-q` |
| `sum-of-exits` | four gates | **five** (the overlay step is in the sum) |

Two riders landed with it, as queued: `Item.as_row`'s docstring and
`four_gates.sh:296`'s comment (§7).

---

## 2. Part A.0 — the record, before the sentence

The brief was right to ask, and my proposal's wording was wrong.
**"34 tests have never run anywhere" is not true.** What is true is narrower
and worse in a different way: they have a target, the target is in no gate, and
no results file records a run of it.

`make test-overlay` has existed since task 42 Part B (`Makefile:56-58`) and is
exactly `uv run --with opencv-python-headless==5.0.0.93 pytest
tests/rules/test_perception_sev.py`. The Makefile's own comment at `:43-50`
says `make test` SKIPS that file and names the target as the command to run
"when perception changes".

**Every dated mention in `docs/`, read 2026-10-13 15:0xZ:**

| Where | Date | What it records |
|---|---|---|
| `docs/results/42-sev-port.md:996` | task 42 (the target's birth) | "Whole tree: `5694 passed, 10 skipped, 1 xfailed` with the unit's cv2 overlay" — a whole-tree run UNDER the overlay, not a run of the target |
| `docs/results/106-…:1576-1590` | 2026-09-25 | another whole-tree run under the overlay, **recorded by its own author as a FAULT**: cv2 was on both sides of a whole-tree diff, so the comparison "agreed with itself about the wrong environment", and two tests were green in a worktree and red in the live tree |
| `docs/results/114-…:211` | task 114 (a non-GX10 box) | a `-rs` skip table: "perception's cv2 overlay (`test_sev_speech_onset.py` 10, `test_perception_sev.py` **1**)" — the module-level stop counted as ONE |
| `docs/results/97-…:342` | — | the `make help` entry only |

**So: no results file records a run of `make test-overlay` itself, ever.** Both
dated overlay runs are whole-tree runs and the later one is filed as an
instrument fault. That is the true form of the finding, and 114:211 is also the
measurement that shows the shape: a file whose 34 tests vanish reads as `1`.

A fifth mention sits in `bench/111/stale-worktrees/`, in an untracked test
preserved from a dead worktree; it is history, not a record of a run.

---

## 3. Part A.1 — the measurement, before any edit

Clean tree, `git status --porcelain` 0 lines, at **`e48295b8`**, tree
`d8f1a327`.

```
2026-10-13T15:08:40Z   make test-overlay
34 passed in 26.67s
exit 0   anchored ^FAILED 0   anchored ^ERROR 0
```

- **cv2 under the same overlay**: `5.0.0`, from
  `~/.cache/uv/archive-v0/bjSFEDh-aJpDTK4R/…/cv2/__init__.py`.
- **No download**: `uv` reported "Installed 2 packages in 9ms" from its cache.
  This matters for the brief's gx10-1 clause — the step does not need the
  network, so it is not gx10-2-only on that ground. Whether gx10-1's uv cache
  holds the same wheel is gx10-1's read, and its receipt will say.
- **`uv run` in the live tree is a small publish**, so the four `.pth` sha256s
  were read before and after: **byte-identical**
  (`_editable_impl_{body,brain,mind,perception}.pth`). Nothing was repointed.
- `make test-overlay` is green, so **the brief's RUN half is taken** (§4).

**The file had not rotted.** Eighteen days outside every gate and 34 of 34
pass — which is luck, not evidence of anything, and is exactly why the step is
now in the receipt rather than in a sentence.

---

## 4. Part A.2 — the clause taken, and one correction to the brief's mechanism

Both halves, since A.1 was green: the skip is **LOUD** and the file now
**RUNS** inside the receipt.

### 4a. The loud half, and why it does not read the log

**The brief's mechanism could not have worked, and would have failed in the
direction it was built to prevent.** A.2 said to count module-level skips "by
their `SKIPPED [1] tests/rules/<file>.py:NN` form" in the gate log. That form
is **not in any gate log**: the suite runs under `-q` with no `-rs`
(`pyproject.toml:55` addopts), and

```
grep -c '^SKIPPED' ~/bench-archive/158/receipt-1227Z/test.log   ->  0
```

on every receipt this box has taken. A parser for it would have read 0 for
ever and printed "no module skipped" over a run that collected none of the 34 —
a blind instrument inside the instrument built to end a blindness, one layer up.

So the census comes from **the tree**, through a tracked tool:
`tools/module_level_skips.py`, AST-based, printing its scanned denominator
before its verdict. `tools/four_gates.sh` calls it inside the `test` gate and
the receipt now reads:

```
GATE test exit 0  …
  anchored-FAILED 0  anchored-ERROR 0
  8288 passed, 24 skipped, …
  module-skips 1 of 3 declared file(s) stop collection here: 34 test(s) uncollected,
      17 collected, of 297 test_*.py scanned [/home/ryan/repos/Hexapod/.venv/bin/python]
    body/test_shell_wsclient.py:29 needs websockets.sync.server: IMPORTS here, so its 6 test(s) are IN this total — make test …
    rules/test_perception_frame_snapshot.py:20 needs numpy: IMPORTS here, so its 11 test(s) are IN this total — make test …
    rules/test_perception_sev.py:81 needs cv2: 34 test(s) UNCOLLECTED by make test — make test-overlay …
GATE test-overlay exit 0  …
```

**MY FIRST VERSION OF THAT TOOL PRINTED "51 test(s) uncollected" AND IT WAS
WRONG BY 17.** It reported every declared file's test count as uncollected,
which is a POTENTIAL, not an actual: `numpy` and `websockets.sync.server`
import in the live venv, so their `importorskip` returns the module, collection
proceeds, and their 17 tests are in every total. Only `cv2` is missing. A
census that reports a potential as an actual is one more confident wrong
number — the thing it exists to stop — and it was wrong by exactly the two
files whose declaration says they are fine. Fixed by asking
`importlib.util.find_spec` **in the interpreter that runs the gate**, and the
tool now prints `sys.executable` beside its numbers, because the answer differs
by venv and both answers are correct about their own:

| interpreter | reads |
|---|---|
| `.venv/bin/python` (the gate's) | 1 of 3 stop collection: **34 uncollected, 17 collected** |
| `/usr/bin/python3` (a bare box) | 3 of 3 stop collection: **51 uncollected, 0 collected** |

### 4b. The run half

`make test-overlay` is a **fifth step inside the `test` gate** of
`tools/four_gates.sh`: its own invocation, its own log
(`$DIR/test-overlay.log`), its own `GATE test-overlay exit N` line, **and its
exit added to `$rcs`**. A step whose exit does not reach the sum is a step
nothing chains on, and adding one outside the sum would have reopened the
2026-10-12 hole for the one gate that had never been in a receipt at all.

It is **not** added to `make test`, by the brief's ruling and the Makefile's own
reason (`:43-50`): `make test` is the bare-venv mode, and results 106:1576-1590
is the measured cost of an overlay applied wider than the tool that needs it.
The receipt takes both modes; the bare mode stays bare.
`test_THE_OVERLAY_STAYS_OUT_OF_make_test_SO_THE_BARE_MODE_STAYS_BARE` pins both
halves of that.

**`sum-of-exits` now sums FIVE exits under the same name.** A counter whose
meaning changes under its own name is renamed or its results section carries
the version at which the meaning turned (CLAUDE.md); this is that record. The
`GATE test-overlay exit N` line is what makes the new term legible, and the
receipt in §8 is the first with the new meaning.

**AND IT WAS NOT COMPARABLE ACROSS THE BOXES, WHICH IS NOW FIXED IN THE LINE
ITSELF.** gx10-1 raised it (2026-10-13): its receipts sum four and mine five,
two quantities wearing one name that a cross-box reader would have put side by
side as one series. The planning session ruled the verdict line carry the term
count and every gate's exit by name, and it does:

```
RECEIPT end 2026-10-13T16:08:25Z sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0
RECEIPT end 2026-10-13T16:08:26Z sum-of-exits 2 over 5 gates: lint 0 test 0 test-overlay 0 test-orders 2 test-clock 0
```

Three properties, each driven: **the `sum-of-exits N` token is unchanged**, so
every existing reader and both boxes' notes still read it; **the term count is
stated**, so the other box compares `over K gates` before it compares sums; and
**a red gate is named by its own non-zero**, so the line says WHICH failed,
which a sum structurally cannot. The order is EXECUTION order, so
`test-overlay` sits after `test` rather than last as the ruling's example wrote
it — a reader reconciling this line against the `GATE <g> exit N` lines above
reads them in the order they ran, and two orders for one sequence is a trap for
no gain. The names are the ruling's; the sequence is this file's, recorded here
because it is a deviation.

Driven over **all five** gates rather than once, because a single arm passes on
an implementation that records the last gate's exit against every name — the
shape a `$rc` read after the loop would have, which is the fault the exit
itself had until 2026-10-12. **Reverse-applied:** `gate_exits` rewritten to
smear one `$rc` across all four names → **6 anchored FAILED**, restored
byte-identical by sha256.

### 4c. Driven, in both directions

`tests/test_four_gates.py` (+4 arms, the existing stubbed-`make` harness):

| Arm | Drives |
|---|---|
| `…PRINTS_WHAT_IT_DID_NOT_COLLECT` | the census line present, its counts asserted against the tool's own reading in the same call (never a literal 34, which would rot the day cv2 arrives in the venv — the `test_console_api.py` 503 fault), and its position between the two GATE lines |
| `…READS_NONE_ON_A_TREE_WITH_NO_SUCH_FILE` | `MODULE_SKIP_ROOT` at an empty tree: "0 of 0 declared file(s) stop collection here", "of 1 test_*.py scanned" |
| `…IS_A_FIFTH_GATE_AND_ITS_RED_REDS_THE_RECEIPT` | stub `make` exits 2 for `test-overlay`: script exit non-zero, `GATE test-overlay exit 2`, `sum-of-exits 2`, the log file present |
| `…STAYS_OUT_OF_make_test…` | the Makefile recipe and the receipt script, both sides |

**Reverse-applied, both ways, each restored byte-identical (sha256 compared):**

| Mutant | Result |
|---|---|
| `rcs=$(( rcs + rc5 ))` → a no-op | `FAILED …IS_A_FIFTH_GATE_AND_ITS_RED_REDS_THE_RECEIPT` (1 failed, 23 deselected) |
| the census call → a no-op | `FAILED …PRINTS_WHAT_IT_DID_NOT_COLLECT` and `FAILED …READS_NONE_ON_A_TREE_WITH_NO_SUCH_FILE` |

---

## 5. Part A.3 — the class, enumerated and pinned

Enumerated by AST over `tests/`, not by grep: **296 `test_*.py` scanned before
my own file, 3 files stop collection, 0 use
`pytest.skip(allow_module_level=True)`.** This reproduces CLAUDE.md's three
exactly.

| File | Line | Needs | Test fns | Stops collection here? |
|---|---|---|---|---|
| `tests/rules/test_perception_sev.py` | 81 | `cv2` | 34 | **yes** |
| `tests/rules/test_perception_frame_snapshot.py` | 20 | `numpy` | 11 | no (numpy 2.5.2 imports) |
| `tests/body/test_shell_wsclient.py` | 29 | `websockets.sync.server` | 6 | no (imports) |

The pin is `tests/rules/test_module_level_skips.py` (10 tests): the discovered
set asserted **EQUAL** to `DECLARED`, each declaration required to name the
module **and a real `make` target** (read from the Makefile's `.PHONY` line, not
by grepping `^name:`, which a recipe line would match), and the classification
asserted to agree with `find_spec`.

**What it deliberately does not assert: that cv2 is missing.** That is the
box's state, and a contract test whose verdict depends on it is the
`test_console_api.py` 503 fault — green only while no thumbnail file existed,
red the day a producer was enabled. The assertion is the implication, true on a
GX10, a bare checkout and a laptop alike.

The matcher's discriminators are driven on built trees rather than left as
untested branches, because this tree has no instance of three of them: a
`pytest.skip(allow_module_level=True)` file (reported), a module-level
`pytestmark` skipif (**not** reported — it collects and then skips, so it moves
the skipped column and hides nothing), and an `importorskip` inside a function
body (**not** reported — it skips one test, which the skipped column shows).
Those last two are the two wrong numbers the greps printed the night this was
found.

**Driven red:** a planted `tests/rules/test_zz_planted_probe.py` with an
undeclared collection stop →
`AssertionError: undeclared: ['rules/test_zz_planted_probe.py']` (1 failed, 9
passed); removed, green again, `git status` clean.

---

## 6. Part B — the tokenizer gate's population, declared

### 6.1 The declared set, with reasons (`tools/declared_tokenizers.py`)

The question is `ALIGN_HEAD`'s token length under the tokenizers that will
actually tokenize it — the header sits inside every filler run, so its length
is what the filler makes up for. That is a question about the engines serving
the brain's prompts, not about every Qwen checkpoint that happens to be cached.

| Declared repo | Why it is in the set |
|---|---|
| `local-inference-lab/Qwen3.8-Flash-Next-NVFP4` | **Tier A**, the engine that tokenizes every prompt `ALIGN_HEAD` sits in (`qwen3.8-flash-next` on gx10-1). The primary case. |
| `unsloth/Qwen3.6-35B-A3B-NVFP4` | **Tier B** as served since 2026-09-25 (the 35B-A3B container on gx10-2); the inner voice's and the appraiser's prompts carry the same header. |
| `Qwen/Qwen3.5-4B` | Tier B's documented **way back** (task 102). A way back whose tokenizer is unmeasured is a way back nobody has priced. |
| `unsloth/Qwen3.8-27B-NVFP4` | the task 99 **stand-in**, the engine a load-shape bench reaches for on this box. A skip naming it on gx10-1 is the honest state there. |

The glob stays as **discovery** — a snapshot directory is a content hash, so it
cannot be declared, only found — and `resolve()` takes `sorted()[-1]` so a repo
with two snapshots answers deterministically.

**Not declared, deliberately:** `Qwen/Qwen3-TTS-12Hz-1.7B-Base` and
`Qwen/Qwen3-TTS-Tokenizer-12Hz`, both present on this box and both shipping no
`tokenizer.json` at all (0 snapshots with one). Declaring them would produce a
permanent by-name skip for a reason that is not "missing on this box", which
would teach a reader the wrong thing. They are also why the undeclared
reporter reads 0 here rather than 2.

### 6.2 One departure from the brief, and it gives a better number

B.1 asked for the case count to become `declared - skipped-by-name`. The skip
is instead **inside the test**, so both boxes **collect `len(DECLARED)` = 4**
and the entire difference lands in named skip lines. The 3-test collected delta
that cost nine dead hypotheses becomes **0**, and the reconciliation needs no
subtraction:

```
@pytest.mark.parametrize("repo", TOKENIZERS, ids=lambda r: r.split("/")[-1])
def test_the_candidate_header_holds_its_token_length(repo):
    resolved = dt.resolve(repo)
    if resolved is None:
        pytest.skip(f"declared {repo}: no snapshot on this box")
```

Same information, one fewer arithmetic step, and a `-rs` line that names the
repo instead of a count.

### 6.3 The population printed — and the only channel that reaches the record

Measured 2026-10-13, because the brief offered two options and one of them is
silent:

| Channel | Under `-q` (what addopts pins and every receipt runs) |
|---|---|
| `pytest_report_header` | **prints nothing** (driven on a scratch conftest) |
| by-name skip reasons | **not printed** without `-rs`; `grep -c '^SKIPPED'` is 0 on every receipt |
| `pytest_terminal_summary` | **prints** — `tokenizers: 4 declared, 4 resolved, 0 skipped by name on this box` |

So the line goes in `pytest_terminal_summary`, **added to the hook
`tests/conftest.py` already has** rather than as a second function of that
name: a module cannot hold two, and the later binding would have silently
replaced the socket audit. It also sits **above** that hook's `_AUDIT` early
return, or it would print only in the mode nobody runs.

It is wrapped in `try/except` and **says so when it fails**, which earned its
place immediately: the first run printed

```
tokenizers: population line unavailable: NameError("name 'sys' is not defined")
```

because `sys` was not imported in `conftest.py`. A line that silently stopped
printing would have been indistinguishable from a population that stopped
differing — the fail-open rule, caught by obeying it.

The line appears **twice** per `make test`, once per pytest invocation (the
main suite, then the replay arm), which is honest rather than a defect.

### 6.4 Driven, both ways, on a `tmp_path` hub

The hub root is a **parameter with the real path as its default** (the
pipeline-default rule): a resolver only ever pointed at a complete hub has
never had its miss read, and the miss is the case the two boxes differ on.

| Arm | Drives |
|---|---|
| `…A_DECLARED_REPO_WITH_NO_SNAPSHOT_SKIPS_BY_NAME` | the same declared repo present then absent on a built hub: `resolve` → path, then `None`; the population line reads `0 resolved` and names the repo |
| `…AN_UNDECLARED_REPO_ON_A_TMP_HUB_IS_FOUND_AND_NAMED` | a planted `models--someone--Qwen9-Imaginary`: `undeclared()` returns it, the line reads `1 undeclared present` |
| `…IS_REPORTED_AND_DOES_NOT_RED_THE_GATE` | the asymmetry: an undeclared find is a hint, never a failure, so a new checkpoint on one box cannot red the other |
| `…THE_POPULATION_LINE_NAMES_DECLARED_RESOLVED_AND_SKIPPED` | the three numbers a reader reconciles from |
| `…IS_NOT_THE_GLOBS_ANSWER_AND_THAT_IS_DELIBERATE` | the pin against a well-meant "modernisation" back to the glob |

### 6.5 Part B.3 — the per-box table

| | gx10-2 (measured 2026-10-13) | gx10-1 |
|---|---|---|
| Qwen repos in the hub | 6 | — |
| …shipping a `tokenizer.json` | 4 | 1 at the same commit on 2026-10-13 (CLAUDE.md) |
| declared | 4 | 4 |
| resolved | 4 | **its receipt's population line will say** |
| skipped by name | 0 | expected 3, named |
| **collected** | **4** | **4** |

gx10-1's half is read from its next receipt's population line and its `-rs`
skips; **nothing is asked of it.** Before this change the two boxes' collected
totals differed by 3 for this file alone; after it they do not differ at all,
and the difference is legible in skip lines either box's reader can check.

---

## 7. The two riders

- **`mind/src/mind/agenda.py`'s `Item.as_row`** said "Slugs, numbers and
  stamps; never words" directly above the line that stores
  `slug(subject)[:48]`, which IS words (`slug()` leaves "the dripping kitchen
  tap he mentioned" unchanged). Replaced with what it stores and why that is
  acceptable **here** — the mind's own store already holds `curiosity.<slug>`
  rows keyed by his subjects, and an agenda item the robot cannot read is one
  it cannot act on — and with what the old wording nearly licensed: the
  2026-10-13 ruling that `agenda_id` was "an opaque id, ours not his", which
  would have copied his phrasing into a `social.*` row whose rule is kinds,
  times and counts (results 158 §3.1).
- **`tools/four_gates.sh:296`** said CLAUDE.md "carries the interim rule that
  the verdict is the `sum-of-exits` line and nothing chains on the exit", false
  since `9f4c279e`. The replacement does **not** say the verdict is now the
  exit, which is gx10-1's correction and is right: the line is printed from
  `$rcs` and the status is computed from `$rcs`, so they are **one instrument
  with two spellings** and go clean together — chaining on the exit guards
  against a chainer that forgets to parse, and against a miscounted `$rcs` it
  guards nothing. That is the shared-input rule. The line stays the record
  because it NAMES THE GATE.

`CLAUDE.md`'s own entry (pushed at `f1da1901`, 15:01:45Z) took both of
gx10-1's corrections in the same commit as this task: the stamp I quoted was
`9f4c279e`'s **author** date, and the landing is its **commit** stamp
2026-10-13T00:53:35Z (3 h 07 m later; origin later still), and the
second-witness framing above.

---

## 8. The receipt

**ONE ATTEMPT WAS VOIDED BY ME, DELIBERATELY, AND IT IS KEPT AS THE RECORD.**
`gates160` started 16:05:23Z on tree `b0eb7efe` (HEAD `ae08c502`, the union
with gx10-1's `d5ebce58`), its first log line read before it was called
started, `dirty-lines-before 0`, the since-boot control non-zero at 1,507
kernel lines. The planning session's addendum arrived 2m28s in, with `lint`
the only finished gate, and it rules the new verdict line **printed from 160's
first receipt** and 160's `four_gates.sh` edits landed **as one commit**. Both
clauses point the same way: stop, fold it in, restart. Stopping cost 2m28s of
box time against the ~50m a second receipt would have cost, and the alternative
— landing 160 and then amending the script again — would have put two commits
through the gate loop that gx10-1's brief 161 has to rebase onto.

Stopped **through its unit** (`systemctl --user stop gates160`), then
**verified by effect, not by the instrument**: the `gates160.service` cgroup
directory gone, and a pytest census by `argv[0]`/`argv[1]` excluding this
shell's own pid finding nothing anywhere on the box. The partial receipt is
kept at `~/bench-archive/160/receipt-1606Z/` as the record of the attempt, and
the watcher armed on it reported the right thing for the right reason:
`UNIT GONE WITH NO VERDICT LINE … LOST MEASUREMENT`, which is exactly what a
killed receipt must not be able to look like a quiet one.

**THE GREEN RECEIPT: `gates160b`, tree `053c2182`, HEAD `b29d86e1`, 16:10:37Z ->
17:03:39Z (53m02s).**

```
dirty-lines-before 0                    dirty-lines-after 0
GATE lint         exit 0  16:10:37Z -> 16:10:40Z
GATE test         exit 0  16:10:40Z -> 16:18:14Z
  8334 passed, 24 skipped, 2 deselected, 1 xfailed, 203 warnings in 451.76s
  module-skips 1 of 3 declared file(s) stop collection here: 34 test(s) uncollected,
      17 collected, of 298 test_*.py scanned [/home/ryan/repos/Hexapod/.venv/bin/python]
GATE test-overlay exit 0  16:18:15Z -> 16:18:42Z        <- the 34, in a receipt, for the first time
  34 passed in 26.43s
GATE test-orders  exit 0  16:18:42Z -> 16:41:10Z
  8334 passed x3 (446.48s / 448.21s / 446.88s)
GATE test-clock   exit 0  16:41:10Z -> 17:03:39Z
  OK: the 5 known artefacts and nothing else   (+30, +180, +400)
nvrm-in-window 0; nvrm-zero-check 2 kernel lines in-window, 1509 since boot by the
  SAME --since mechanism (so the bound works and the window really was quiet)
RECEIPT end 17:03:39Z sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0
```

Anchored `^FAILED ` 0 and `^ERROR ` 0 on every gate, and the clock gate read from
**its own `--check` verdict line** rather than an anchored count, whose expected
state there is five artefacts per offset.

**The count reconciled BY NAME against the pre-check, never by subtraction.**
Pre-check at 15:22Z read 8,288 on a tree that predated both gx10-1's 140 and this
task's addendum; the receipt read 8,334. Each term measured with
`--collect-only` on this tree:

| Source | collected | Δ |
|---|---|---|
| pre-check, 15:22:22Z | 8,288 | — |
| this task's addendum arms in `tests/test_four_gates.py` (1 + 5 parametrized + 1) | 31 in that file | **+7** |
| gx10-1's `d5ebce58`, `tests/rules/test_camera_heal.py` | **39 tests collected** | **+39** |
| | | **8,334** |

8,288 + 7 + 39 = **8,334**, measured. Skipped unchanged at 24 across all four runs,
which is the check that Part B moved nothing into the skip column on the box where
all four declared repos resolve. `tests/rules/test_module_level_skips.py` collects
10 and `tests/rules/test_align_head_candidate.py` 14, both already inside the
pre-check's 8,288.

**The push, and the union it went up on.** The receipted tree is `053c2182`; three
DOCS-ONLY commits arrived under the receipt (`f0e72622`, `9233f517`, `4b845905` —
CLAUDE.md, the handoff, and brief 152's amendment), so the pushed tree is that
union, taken by the docs-only route: incoming paths computed against
`merge-base HEAD origin/main` were exactly those three, `make lint` 0 on the union,
pushed as **`d4da41bb`** at 17:05:02Z and confirmed by
`git merge-base --is-ancestor HEAD origin/main` after a fetch.

**A slip of mine inside that check, caught in the same call it was made.** My first
incoming check used `HEAD` as the base and printed eight of MY OWN unpushed files
under "CODE:" — which, read as written, said code had arrived and my receipt was
void. CLAUDE.md names this exactly ("an incoming check's base is
`merge-base HEAD origin/main`, never HEAD: the same session read its own unpushed
app.py as CODE ARRIVED for the third time"), and it is now a fourth instance, from
this box. Re-run with the merge-base it read three docs paths and nothing else.

**The pre-check**, `make test` alone on the union-to-be at 15:22:22Z →
15:29:27Z:

```
8288 passed, 24 skipped, 2 deselected, 1 xfailed, 203 warnings in 422.67s
exit 0   anchored ^FAILED 0   anchored ^ERROR 0
tokenizers: 4 declared, 4 resolved, 0 skipped by name on this box   (x2, one per invocation)
```

**The count reconciled at the base, by name, never by subtraction.** The last
receipt on this box (`~/bench-archive/158/receipt-1227Z`, tree `77c2cbb3`) read
**8269 passed, 24 skipped**:

| Source | Δ |
|---|---|
| `tests/rules/test_module_level_skips.py` (new) | +10 |
| `tests/test_four_gates.py` (+4 arms) | +4 |
| `tests/rules/test_align_head_candidate.py` (+5 arms) | +5 |
| Part B's parametrize (4 declared, 4 resolved here; was 4 globbed) | **0** |
| **total** | **+19** |

8269 + 19 = **8288**, measured. Skipped unchanged at 24, which is the check
that Part B moved nothing into the skip column **on this box** — the box where
all four resolve.

`make lint` 0 (`ruff` clean, `shadow_lint` 575 tracked files clean).
**`shadow_lint`'s population is `git ls-files`, so it was blind to the three
new untracked files**; they were linted explicitly (3 files clean) with a
positive control first — a planted `for pathlib in …` rebind, which the tool
reported — so the instrument is known to have teeth on that invocation form.

---

## 9. Found on the way, not 160's own

1. **`tools/box_census.sh` HAS NO CALLER.** It is tracked and tested
   (`tests/test_box_census.py`), and the rule it exists for — "a census runs
   before EVERY gate including test-clock", ruled 2026-10-03 after a ten-test
   file ran undetected inside a receipt window — is implemented by nothing:
   `tools/four_gates.sh` mentions it only in a comment at `:61` saying the
   tracking rule "is this file's rule too". Every reference in the tree is its
   own usage text, its test, or prose. So every receipt either box has taken
   since 2026-10-03 ran with no census of other pytest processes against its
   tree, and a receipt voided by an overlapping run would look exactly like a
   green one. **This is the `Gate.decide`-has-no-production-caller shape in the
   receipt's own toolbox**, and it is not in this brief: recorded here, named
   in the done report, and it wants its own item because the fix is a
   behaviour change to the script both boxes gate on. **AND THE CAUSE IS SHARPER
   THAN "NEVER WIRED", AND IT IS THIS BOX'S:** gx10-1's 161 read (2026-10-13)
   found the census HAD **17 call sites**, one in each of the bench-archive
   receipt scripts that `tools/four_gates.sh` replaced, and that the tracking
   commit — `36a904c2`, gx10-2's, 2026-10-06, "the receipt instrument tracked and
   tested" — carried none of them across. It is 393 insertions and 0 deletions,
   so nothing was deleted and no diff shows a loss: the calls simply did not
   come forward into the new file, and the old wiring had printed NOTED, NOT VOID
   and carried on, so the 2026-10-03 rule was never enforced by anything even
   then. **A replacement is checked against the replaced scripts' CALL LIST, not
   their prose** — gx10-1's wording, and the fault is mine, in the commit whose
   whole purpose was that the receipt stop carrying a blind field. Corroborated
   from this side: this box's own `~/bench-archive` has **0** callers in any
   `.sh`, so the 17 were gx10-1's scripts and the replacement I wrote never had
   the call to lose. **CONFIRMED
   INDEPENDENTLY on gx10-1** (2026-10-13), which found the same reference
   sites and nothing invoking it, and added the reason its test does not
   catch it: `tests/test_box_census.py` drives the matcher through `--stdin`,
   so it is a tested instrument with no subject. It takes the item after its
   push. It also ran the census BY HAND at 15:16Z during its own receipt and
   found one pytest tree whose cgroup is byte-identical to the `cgroup` line
   that receipt wrote — one real observation of no overlap and, in its own
   words, **a point sample and not a window**: an overlap at 15:05Z or
   15:40Z would not appear in it, and that gap is what the missing census
   was for.
2. **A results-file claim worth correcting:** nothing records a run of
   `make test-overlay`; both dated overlay runs are whole-tree runs (§2). My
   own proposal's "never run anywhere" was the looser form of the same
   mistake, in the other direction.
3. **THE REPLAY ARM'S VERDICT HAS NEVER REACHED A RECEIPT ON THIS BOX.** The
   receipt's per-gate summary line is
   `grep -E '^[0-9]+ (passed|failed)|passed,|=== .* (passed|failed)' | tail -4`,
   and `make test` runs TWO pytest invocations (the suite, then the replay gate
   alone, `Makefile:50`). The replay arm's summary here is
   `3 skipped, 8312 deselected, 2 warnings in 1.03s` — **0 matches against that
   pattern**, measured — because it carries no "passed". So on gx10-2, where the
   replays skip for want of gx10-1's recordings, the arm is invisible in every
   receipt this box has written: it reads exactly as if the arm did not exist.
   On gx10-1, where they run, the summary carries "passed" and does appear —
   **so the only box that can see the arm is the only box whose receipts show
   it**, which is the differing-skip-sets rule meeting the receipt's own grep.
   The sharper case is the one neither box has had: a replay arm on gx10-1
   whose recordings were swept would skip, print no "passed", and vanish from
   the receipt in silence. Found by checking gx10-1's `tail -6` near-miss of
   2026-10-13 against my own change — it read `2 passed, 1 skipped, 8329
   deselected` as the whole run for a minute, because the last summary of a
   multi-invocation gate is structurally the least representative one.

   **CORRECTED 2026-10-13 20:0xZ (gx10-1's read, driven against six real
   summary strings).** The predicate above is wrong as I wrote it: the grep does
   NOT require the word "passed" — two of its three alternatives accept
   `failed` as well, so `1 failed, 3 skipped` matches. The true statement is
   **"neither *passed* nor *failed*"**, and the mechanism is wider than the word
   I named: `3 skipped, 8312 deselected … in 1.03s` gives 0 matches (my measured
   case, which stands) and so does **`no tests ran in 0.5s`**, which is the more
   dangerous shape because an EMPTY SELECTOR reaches it — a gate that selected
   nothing looks identical to a gate whose summary the grep cannot parse. The
   consequence in this item is unchanged: the replay arm's verdict has never
   reached a receipt on this box. Also from the same read: **`tail -4` is
   already AT its boundary** — 161's receipt printed exactly four summaries for
   `test-orders`, so `make test-orders ORDERS=4` (documented at
   `Makefile:115`) silently drops one. gx10-1's 162 replaces the shape test with
   a COUNT (`summaries matched=<m> expected=<e>`) and deliberately does not void
   on a mismatch: a reading fault in our own instrument is not evidence about
   the tree.
   **NOT CHANGED HERE:** widening the pattern alters the receipt's printed shape
   on both boxes, which is not this brief's, and it belongs beside §9.1 as its
   own item. My own `GATE test-overlay` line is `tail -2` over a SINGLE
   invocation, so it does not inherit the fault.
4. **My scratch script named `enum.py` shadowed the stdlib `enum`** and died in
   a circular-import traceback inside `ast`. Python puts the script's own
   directory first on `sys.path`, which is the planted-`json.py` hazard from
   this session's own instructions, self-inflicted by a filename. Renamed. It
   cost one minute and is recorded because the failure mode is a traceback
   about a stdlib module that looks like anything but a naming collision.

## 10. Owed

- **gx10-1's half of §6.5**, from its next receipt's population line. Nothing
  is asked of it.
- **The census with no caller** (§9.1) — its own item.
- ~~Whether gx10-1's uv cache holds `opencv-python-headless==5.0.0.93`.~~
  **ANSWERED by gx10-1's own measurement, 2026-10-13:** its LIVE perception
  service is running as `uv run --with nvidia-nvimgcodec-cu13==0.9.0.20 --with
  opencv-python-headless==5.0.0.93 --with tensorrt==11.3.0.99 …` out of
  `~/.cache/uv/builds-v0/`, 3.1 h old — exactly this pin, held in that box's
  cache by a continuously running process. So the overlay step needs no
  download there and does not become gx10-2-only. It will still read the
  `GATE test-overlay` elapsed on its first receipt carrying 160, because a
  cache entry is not a guarantee of a cache hit. This box needed no download
  either (9 ms from cache).
- **The 34 are green today and were unrun for eighteen days.** That is one
  observation, not a rate; the first red there will be a finding about
  perception, not about this plumbing.
