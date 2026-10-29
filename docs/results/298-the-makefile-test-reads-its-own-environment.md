# 298: 283's Makefile test read the default it was run under

Brief: `docs/tasks/298-the-makefile-test-reads-its-own-environment.md` (the
planning session, 2026-10-29 13:04Z, from gx10-1's RED on gates294b). Box:
**gx10-1**. Worker: gx10-1's 298 subagent, 2026-10-29.

**Serves `docs/architecture/personality.md` section 13** (conventions: the
receipt is the instrument every landing is read by). The change is inside one
test file; no faculty, no output of the robot and no console surface changes.

no-row-moved: a test of a repo tool's knob is not a faculty; nothing section
14 audits changes state here.

Worktree `/home/ryan/b294/wt` (294's, handed to this task for the union).
`UV_PROJECT_ENVIRONMENT=/home/ryan/Repos/Hexapod/.venv`, `UV_NO_SYNC=1`,
`PYTHONPATH` over all four `src` dirs, `-m "not live"`. Nothing deleted, no
restart, the live tree untouched.

## 1. The mechanism, re-derived here before the fix

The brief hands a cause: GNU make exports a command-line override into the
recipe's environment, so pytest's nested `make test` keeps `REPLAY_GATE=0`
instead of the Makefile's `?=` default. That is **true and incomplete**: the
override travels by **two** channels, and either one alone is sufficient.

Driven on gx10-1 2026-10-29 under **GNU Make 4.3**, on a two-file stand-in so
the question is make's and not this repo's
(`bench/298/the-override-travels-by-two-channels.txt`):

| nested call's environment | inner recipe sees |
|---|---|
| as inherited (`REPLAY_GATE=0`, `MAKEFLAGS=" --no-print-directory -- REPLAY_GATE=0"`) | **0** |
| minus `REPLAY_GATE` only, `MAKEFLAGS` kept | **0** |
| minus `MAKEFLAGS` only, `REPLAY_GATE` kept | **0** |
| minus both (`MFLAGS`, `MAKELEVEL` kept) | **1** |
| control: outer run with no override at all | 1 (0 `REPLAY_GATE` entries in the child's env) |

* **Channel 1, the environment.** `make test REPLAY_GATE=0` puts
  `REPLAY_GATE=0` in the recipe's environ (`env | grep -c '^REPLAY_GATE='`
  prints 1 under the override and 0 without it), and an environment variable
  *defines* the variable, so `REPLAY_GATE ?= 1` keeps 0.
* **Channel 2, MAKEFLAGS.** make also records the assignment in `MAKEFLAGS`
  (` --no-print-directory -- REPLAY_GATE=0`). A make reading that back from
  its environment treats it as a command-line override, which outranks every
  assignment in the file -- not just `?=`.
* `MFLAGS` carries only the flags (`--no-print-directory`), never the
  assignment, and make does not read it back: the fourth row above keeps
  `MFLAGS` and `MAKELEVEL` and still reads 1.
* The nested call is **not a sub-make**: `subprocess.run` from pytest is an
  ordinary child, so the first row's inheritance is the environment's doing,
  not `MAKELEVEL` recursion. Row 1 was driven with `MAKEFLAGS`/`MFLAGS`/
  `MAKELEVEL` stripped as well and still read 0 -- that is the separation that
  makes channel 1 a channel in its own right.

**Why this matters for the fix:** the brief's step 2 as written (an `env` from
`os.environ` minus the name) would have left channel 2 intact and the arm
would have stayed red under every LIGHT receipt. The shape the ruling binds --
the fix is in the TEST, the Makefile untouched -- is unchanged; the scrub is
two names, not one. Decided as the owner of the brief, recorded here.

## 2. Step 1: seen to fail first, in the receipt's own shape

`bench/298/the-arm-driven-both-ways.txt`, pre-fix file sha256
`64ebbc468d0eafe2…` (`tests/test_four_gates.py` at `HEAD~1`, restored after
the two runs; `git status --porcelain` empty afterwards).

* **Under the LIGHT shape** (`REPLAY_GATE=0` and `MAKEFLAGS` carrying the
  override, which is what `tools/four_gates.sh`'s LIGHT branch leaves in
  pytest's environ): **1 failed**, pytest exit 1, at the assertion

      assert default[1].endswith("-m replay"), default
      E  AssertionError: ['run pytest -q -rs -m not replay and not live',
                          'run pytest -q -m replay --collect-only']

  -- the "default" call recorded the LIGHT shape, which is the one assertion
  gates294b reported (1 failed of 10,802).
* **With the name unset**: **1 passed**, pytest exit 0.

Both runs printed `IMPORT-SITE brain /home/ryan/b294/wt/brain/src/brain/
__init__.py`, so both ran against the worktree and not the live tree.

## 3. Step 2 and 3: the fix, and the Makefile untouched

`tests/test_four_gates.py`, inside
`test_THE_MAKEFILE_IS_WHAT_DROPS_THE_SECOND_INVOCATION_and_only_the_second`:

* `DROP = ("REPLAY_GATE", "MAKEFLAGS")` and the nested `subprocess.run` now
  takes `env={k: v for k, v in src.items() if k not in DROP}`, so the default
  call asserts **the Makefile's** default rather than its caller's override.
* The LIGHT arm still passes `REPLAY_GATE=0` **on the command line**, where
  the receipt puts it, so the two arms differ by the ARGUMENT and nothing
  else.
* A comment block at the site names this brief, both channels, the make
  version they were measured under, and that `MFLAGS` is not read back.
* `calls()` grew one keyword-only parameter, `environ`, defaulting to
  `os.environ` -- that is what lets part 4's arm drive the scrub.

`git diff --stat HEAD~1..HEAD`: **`tests/test_four_gates.py | 33 +++-`, one
file**. `git diff --stat origin/main..HEAD -- '*.py' Makefile` over the whole
union names three files and **no Makefile**.

Post-fix, the same two runs from part 2: **1 passed** under the LIGHT shape
(pytest exit 0) and **1 passed** with the name unset.

## 4. The fix is PINNED, and for every mode

A fix proven only by the arm that failed is pinned to the caller that happened
to export the override: a FULL receipt passes no override, and a bare `make
test` by hand reads identically with the scrub removed. So the arm drives it
explicitly --

    forced, out_forced = calls(environ={**os.environ, "REPLAY_GATE": "0",
                                        "MAKEFLAGS": " --no-print-directory -- REPLAY_GATE=0"})
    assert forced == default, (forced, default)

-- a simulated caller that exported both channels, with the real caller
exporting nothing. `bench/298/the-fix-is-pinned-both-mutants.txt`, each mutant
written after asserting the anchor count is 1, `.pyc` dropped, mtime pushed,
file restored (`git status --porcelain` empty, sha256 back to
`05f16e8d27cb9b4c…`):

| mutant | result |
|---|---|
| `DROP = ("REPLAY_GATE",)` | **1 failed** on `forced == default` |
| `DROP = ("MAKEFLAGS",)` | **1 failed** on `forced == default` |

**Equivalent mutant left alive, named:** adding `MFLAGS` or `MAKELEVEL` to
`DROP` changes no reading (part 1, row 4), so neither is in `DROP` and no arm
asserts their absence.

## 5. The class: every nested `make` in `tests/`

Two call sites invoke the real `make` (the rest write a stub `make` onto PATH,
which reads no Makefile variable):

* `tests/test_four_gates.py`'s
  `test_THE_MAKEFILE_IS_WHAT_DROPS_THE_SECOND_INVOCATION_and_only_the_second`
  -- the subject, fixed here.
* `test_THE_PER_FILE_READER_ASKS_THE_MAKEFILE_FOR_ITS_OWN_UV` asks for
  `$(UV)` through `--eval`. `UV` is not under a `?=` the caller sets and no
  receipt passes `UV=` on the command line, so it reads the same under either
  mode; left alone.
* `tests/deploy/test_unit_barriers.py` runs `make -n speech-remote` with its
  own overrides -- a different target, no `REPLAY_GATE`.

## 6. The receipt: gates298, GREEN, read from its own verdict file

`tools/arm_watcher.sh --task 298 --unit gates298 --ceiling 1700 --log
/home/ryan/bench-archive/298/gates298.log -- tools/window_receipt.sh
/home/ryan/b294/wt /home/ryan/bench-archive/298 90`, armed 13:16:42Z after
`make precheck` GREEN at 13:15:44Z (lint 0; 5 files selected, 350 collected,
pytest 0) and `tools/push_gate.sh --prepare` in its own call (exit 0). Read
from `/home/ryan/bench-archive/298/gates/receipt.txt` -- **6,483 bytes, and
the SMALLEST file in that directory that carries a verdict** (`test.log` is
140,285 bytes). Copy at `bench/298/gates298-receipt.txt`.

```
mode: LIGHT      span: 18 path(s) (origin/main..HEAD)
reason: LIGHT: no perception path, no replay-marked test, no shared test
        infrastructure, and nothing collected only by test-overlay
TREE ac776e07fecb156e6f05750ebe218b42ba4669f8  HEAD 8b3fd4347411e62e1dcda58c9da4d60496ad5d18
dirty-lines-before 0                           dirty-lines-after 0
infra CLEAR: 6 file(s) over 6 prefix(es) checked; none is behind origin/main
import-site: 4 of 4 resolved inside /home/ryan/b294/wt, 4 expected
GATE lint exit 0  2026-10-29T13:16:48Z -> 2026-10-29T13:16:54Z
GATE test exit 0  2026-10-29T13:16:54Z -> 2026-10-29T13:28:19Z
  10802 passed, 16 skipped, 17 deselected, 1 xfailed, 253 warnings in 682.02s
  per-file tests/test_four_gates.py: 156 passed in 59.76s
  per-file tests/test_quiet_gate.py: 118 passed in 7.95s
RECEIPT end 2026-10-29T13:29:28Z sum-of-exits 0 over 2 gates: lint 0 test 0
```

**GREEN, sum-of-exits 0.** **The gate list it ACTUALLY ran is two: `lint` and
`test`** -- that is the receipt's own `sum-of-exits 0 over 2 gates: lint 0
test 0`, not the five of a FULL receipt. `test-orders`, `test-clock` and
`test-overlay` did not run, and the record says so here rather than leaving a
reader to infer it from the mode word.

**283 step 5 confirmed from this receipt's own output, not from 283's record:**

* `replay-set OUT OF SCOPE: 6/10835 tests collected, COLLECTED AND NOT RUN
  (REPLAY_GATE=0, 283 step 5)` -- the receipt line.
* `--- the replay gate OMITTED: REPLAY_GATE=0 (283 step 5).` at
  `bench/298/gates298-test.log:1224`, the Makefile recipe's own else branch,
  followed by `6/10835 tests collected (10829 deselected) in 1.34s`.
* So LIGHT ran **no replay arm**, and the one gate that ran pytest ran it with
  the override in its environment -- which is exactly the condition the fixed
  arm had to survive. `per-file tests/test_four_gates.py: 156 passed` is that
  arm green under it.

Skip set, named: **16 skipped** plus the `module-skips` line's **34 tests
UNCOLLECTED** in `tests/rules/test_perception_sev.py` (column-0
`importorskip("cv2")`, run by `make test-overlay`, which LIGHT does not run);
`17 deselected` is the live set PLUS the replay-marked tests on the first
pytest, not the live set alone. No gate was skipped.

Controls on the receipt's own instruments: `MIDGATE PASS test: own-cgroup=2 on
attempt 2 of 20` (the tracked matcher SAW this receipt's own pytest, so the
bracket zeros are readings), `foreign=0` at every census, `nvrm-in-window 0`
over an in-window denominator of **2 kernel lines** against 1,740 since boot
by the same `--since` form.

**Is it in force?** Yes, and it is spent: the window `refs/push-take/
receipt-gx10-1-1793281622` was taken at arm time, re-stamped to
`receipt-done-gx10-1-1793281622` on the green DONE, crossed by this box's own
push at 13:30:09Z and RELEASED at 13:30:15Z. `git ls-remote origin
'refs/push-take/*'` read empty at 13:30:2xZ.

**On origin** (`git merge-base --is-ancestor <h> origin/main` after a fetch,
run here at 13:30:2xZ, all six commits): origin/main is
`8b3fd4347411e62e1dcda58c9da4d60496ad5d18`, tree
`ac776e07fecb156e6f05750ebe218b42ba4669f8`. 294's four commits (`a6a2b1094`,
`17f7b6ffb`, `510e16251`, `5341f9915`, the rebase of `c2189fef`'s span onto
`99386acb`) and 298's two (`5190a9d4f` code, `8b3fd4347` records) all landed
in that one push.

## 7. Findings, and what is owed

1. **The brief's cause was right and incomplete, and the incomplete half
   would have shipped a red.** Part 1. An `env` minus `REPLAY_GATE` alone
   leaves MAKEFLAGS carrying the override; the arm would have stayed red on
   every LIGHT receipt and the next reader would have had the same mechanism
   to find twice. The two channels are now measured, named at the site and
   each mutated.
2. **The arm that was red could not have pinned its own fix.** Part 4. Before
   this landing the only caller that drove the broken branch was a LIGHT
   receipt; a FULL receipt and a hand `make test` both read green either way.
   The explicit `forced` arm is what makes the fix pinned rather than merely
   present.
3. **OWED to the planning session, a citation this landing moved.** Results
   294 part 8.4 cites `tests/test_four_gates.py:5404` for the failing
   assertion. That is right at `c2189fef`/`5341f9915`; this landing moves the
   same assertion to **`:5422`** and the file is `05f16e8d27cb9b4c…` now. Per
   the record rule a worker does not rewrite a dated results row, so the
   re-resolution is filed here and the SUPERSEDED note on 294's line is
   planning's to append.
4. **Concurrency on this box, recorded rather than left unstated.** Another
   agent of gx10-1 is measuring the brain child's threads at +1/+3/+6 h for
   292 step 4, and its subject is the **03:23:03Z** child, pid `1461805`
   (read at 13:17:40Z, 71 threads). This receipt is LIGHT: `######## NO TIER
   A OUTAGE -- this span classifies LIGHT`, `pre-state: running TierA=200`,
   nothing stopped, no restart, so that child was never at risk. What it DID
   change on the box is load: the test gate held one pytest and its child
   (`MIDGATE-OWN pid=3567937`, `pid=3567940`) from 13:16:54Z to 13:28:19Z,
   `gpu 3 %, 12.58 W` at the close. A 292 thread sample inside that span sees
   this receipt's CPU beside its subject.
5. **Nothing was deleted, no restart, the live tree untouched**; `docs/
   results/292-*` was not read or written.
