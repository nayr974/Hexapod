# Task 160: the two gates whose coverage is invisible (gx10-2)

Box: gx10-2. Needs neither Ryan nor gx10-1. One brief, one receipt.
Results: `docs/results/160-gates-whose-coverage-is-invisible.md`; raw under
`bench/160/`. Proposed by gx10-2 on 2026-10-13 15:0xZ from its own
measurement; the planning session added the record check in Part A.0 and
the clause ruling in A.2.

## Why

Two tests change what a green receipt covers without any gate, log or
commit saying so. Both were found on 2026-10-13 and written into
CLAUDE.md ("A WHOLE-TREE GREEN IS BLIND TO 34 TESTS ON BOTH BOXES" and
"A PARAMETRIZE OVER A FILESYSTEM GLOB MAKES THE GATE'S COVERAGE A FUNCTION
OF DISK STATE") without a repair. The differing-skip-sets rule has wanted
the same thing since 2026-09-28: a receipt whose collected count a reader
of the OTHER box's receipt can reconcile.

## Part A: `tests/rules/test_perception_sev.py` (34 tests behind a module-level importorskip)

`tests/rules/test_perception_sev.py:81-82` is a column-0
`cv2 = pytest.importorskip("cv2", reason="the detector's overlay: uv run
--with opencv-python-headless==5.0.0.93")`. A module-level importorskip does
not COLLECT, so the file counts as ONE skip in a `-rs` listing (results
114:211 lists it as "`test_perception_sev.py` 1") and its 34 test functions
(`grep -c "^def test_\|^    def test_"` = 34 on 2026-10-13) are in no
box's `make test` total. `cv2` imports in neither box's live venv
(gx10-2 re-measured 15:03:13Z: `ModuleNotFoundError`).

**A.0 Check the record before the sentence "never run anywhere".** It is
not quite true, and the results file must carry the true form.
`Makefile:56-58` has had `make test-overlay` since task 42 Part B, which is
exactly `uv run --with opencv-python-headless==5.0.0.93 pytest
tests/rules/test_perception_sev.py`, and the Makefile comment at :43-50
says `make test` SKIPS this file and names that target as the command "when
perception changes". Results 106:1576-1590 records a run of the whole tree
under the overlay on 2026-09-25. So the true statement is: the 34 have a
target, the target is in NO gate (`tools/four_gates.sh:244` runs `lint test
test-orders test-clock`), and nothing records when it last ran or whether
it is green today. Write that; grep `docs/results/` for `test-overlay` and
list every dated run you find (the planning session found 106:1582 and
114:211; 97:342 mentions the help entry only).

**A.1 Run it once, as a measurement, before any edit.** `make test-overlay`
on the clean tree at a named commit; record collected, passed, failed,
skipped, the anchored `^FAILED ` and `^ERROR ` lines, and the overlay
command's resolved cv2 version (`python -c "import cv2; print(cv2.__version__,
cv2.__file__)"` under the same `uv run --with`). A red here is a FINDING,
recorded with its assertion, not a reason to stop: the file has not been
in a gate for eighteen days and may have rotted. Do not fix a red in this
brief unless it is a one-line fixture rot of a kind CLAUDE.md already
names (a literal stamp, a renamed key); anything else is recorded and
becomes its own item.

**A.2 Clause ruling: make the skip LOUD now; make the file RUN in the
receipt only if A.1 is green.** gx10-2 leaned to loud first, run second,
and that is ruled, with the second half conditional:

- LOUD: the module-level skip stays (the overlay rule says the overlay goes
  to the tool that needs it, not the suite), but the receipt must SEE it.
  `tools/four_gates.sh`'s verdict block gains a line per gate log counting
  module-level skips by their `SKIPPED [1] tests/rules/<file>.py:NN` form
  and naming the file and its test-function count, so a receipt reads
  "test: 8,2xx passed, 24 skipped, 1 module skipped (test_perception_sev.py,
  34 tests uncollected: needs make test-overlay)". The count of test
  functions comes from a cheap static count of the file (`def test_`),
  printed as "uncollected", never as "skipped", because pytest's skipped
  column does not contain them. Drive it: a receipt log with the line and
  one without, the count asserted, in `tests/test_four_gates.py`'s
  existing harness (make STUBBED on PATH, the shape ruled 2026-10-06).
- RUN: if A.1 is green on the clean tree, add `test-overlay` as a FIFTH
  step inside the `test` gate of `tools/four_gates.sh` (after the replay
  arm, its own invocation, its own log), NOT inside `make test` (the
  Makefile's own comment at :43-50 is the reason: `make test` is the
  bare-venv mode and must stay so). The overlay's `--with` resolves from
  the uv cache; record whether it needed a download (it must not during
  a receipt on gx10-1, whose NVMe is the engine's; if the cubin is not
  cached there, the step is gx10-2-only and says so in the receipt, the
  per-box skip-set rule). If A.1 is red, the RUN half is not taken; the
  loud line is the deliverable and the red is the next item.

**A.3 The class, enumerated, not grepped loosely.** CLAUDE.md names the
pattern `^[A-Za-z_][A-Za-z0-9_]* *= *pytest\.importorskip` and the three
files (`test_perception_sev.py` cv2 FAILS; `test_perception_frame_snapshot.py`
numpy and `test_shell_wsclient.py` websockets.sync.server both import).
Re-run the enumeration on this tree, plus `allow_module_level=True`, and
pin it: a test under `tests/rules/` that asserts the set of module-level
importorskip files EQUALS a declared list with, per file, the module it
needs and the target that supplies it, so the next such file fails the
whole-tree gate until it is declared. The two that import today need no
overlay line; declare them as "imports in the live venv on both boxes
(2026-10-13)".

## Part B: `tests/rules/test_align_head_candidate.py` (a parametrize over a filesystem glob)

`tests/rules/test_align_head_candidate.py:26-27`:
`TOKENIZERS = sorted(glob.glob("/home/ryan/.cache/huggingface/hub/models--*Qwen*/snapshots/*/tokenizer.json"))`,
parametrized at :37 with ids from the repo name, under a
`skipif(not TOKENIZERS, ...)` at :36. Its case count is whatever Qwen repos
shipping a `tokenizer.json` are on the box: 4 on gx10-2 against 1 on gx10-1
at the same commit on 2026-10-13, the whole of the 3-test difference that
cost nine dead hypotheses; it moved under the decision-57 cache sweep with
no record.

**B.1 The declared set.** Replace the bare glob with a declared table of
the repos the assertion is ABOUT, each with the reason it matters (Tier A's
family, Tier B's family), and keep the glob as DISCOVERY: for each declared
repo, resolve its snapshot `tokenizer.json` by glob; a declared repo with no
file on this box becomes a SKIP whose reason names the repo ("declared
Qwen/Qwen3.8-...: no snapshot on this box"); a file the glob finds for an
UNDECLARED Qwen repo is not silently added: it is reported by a second,
non-parametrized test that prints the undeclared set and PASSES (a hint,
not a red; a new checkpoint arriving on one box must not red the other).
The declared set's contents are gx10-2's engineering choice, written with
their reasons; the planning session's only requirement is that the two
boxes' CASE COUNT becomes `declared - skipped-by-name`, so a reader of the
other box's receipt can reconcile it from the skip lines alone.

**B.2 The population printed.** The test's output states its own case
count and the declared count (`-rs` shows the by-name skips; the count line
is a `print` in a session-scoped fixture or the module's collection hook so
it reaches the receipt log under `-q`). Drive it: delete one declared
repo's snapshot from a `tmp_path` copy of the hub layout (the glob root
becomes a parameter with the real path as default, the pipeline-default
rule) and assert the skip names it; add an undeclared repo and assert it is
reported and nothing fails.

**B.3 The record.** Results 160 carries, per box, the declared set, the
resolved set on 2026-10-13, and the reconciliation of both boxes' collected
totals at one commit; gx10-1's half of the table is read from its next
receipt (ask it for nothing; its receipt log already prints `-rs`-style
skips if B.2 lands).

## Riders

Two comment corrections ride this commit, as gx10-2 queued them (neither
is worth a receipt alone): `mind/src/mind/agenda.py`'s `Item.as_row`
docstring ("Slugs, numbers and stamps; never words" sits on the line that
stores `slug(subject)[:48]`, which IS words; say what it stores and why
that is acceptable in the mind's own store), and `tools/four_gates.sh:296`'s
comment that CLAUDE.md "carries the interim rule" about the exit code, false
since 9f4c279e landed the exit fix (committed 2026-10-13T00:53:35Z; gx10-2
quoted its author stamp 2026-10-12T21:46:38Z) and gx10-2's f1da1901
corrected CLAUDE.md at 2026-10-13T15:01:45Z.

## Acceptance

- Results 160 exists with A.0's dated list of past overlay runs, A.1's
  measurement (green or red, with lines), the clause taken in A.2 and why,
  A.3's pinned enumeration, B.1's declared set with reasons, B.2's two
  driven arms, B.3's per-box table.
- One four-gate receipt on the union tree, green, its `test` log showing the
  new "uncollected" line and the by-name tokenizer skips; the receipt's
  collected count reconciled against the previous receipt's by the lines
  this brief adds (the delta explained by name, not by subtraction).
- The receipt announced to gx10-1 directly before it starts (the standing
  message-based hold); gx10-1's own receipt (tree f9d50ebc, due ~15:50Z,
  guard 16:13Z) finishes first.
- Report once at done.
