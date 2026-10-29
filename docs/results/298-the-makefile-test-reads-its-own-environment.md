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

