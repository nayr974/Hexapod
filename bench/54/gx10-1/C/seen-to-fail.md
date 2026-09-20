# Task 54 Part C: what was broken to see each assertion fail

**Box:** gx10-1. Clocks are this box's `date -u`. Raw: `mutants.txt` (every
mutant, every red test, the failure line, the count), `mutants54.py` (the
mutants), `run-mutants.sh` (the driver), `regimes.txt` (the abort regimes'
numbers), `run-stamps.txt` (every run that loaded this box, start and end).

**Assumption this file exists to discharge.** This project produced six checks
that could not fail in one day. The assumption here was that Part C's were the
seventh, and 25 mutants plus 2 environment mutants were built to refute it.
**Both test files were green on their first run against fresh Part B code,
which is itself a reason for suspicion and not a result.** One assertion was
in fact found unable to fail, by a mutant, and is recorded below.

## The tree these were run against

`f7c56956` for sweeps 1-5 and for the whole-tree run; `fbe1037f` for the
appendix. `git diff --stat f7c56956..fbe1037f` is 14 files, all of them
`bench/54/gx10-1/slow-turns/*` and `docs/HANDOFF-PLANNING-SESSION.md` --
**no `brain/`, no `perception/`, no `tests/`**, so the code under test did not
move under the measurement. Part B is `619c15e8`.

## How the mutants are applied, and why not with an edit

`mutants54.py` is a pytest plugin that patches the **already-imported module
objects** from `pytest_configure`. It never edits a file. The reason is
CLAUDE.md's: the brain's unit runs `uv run brain` from this working tree, so a
mutation sitting in `brain/` or `perception/` for the length of a run is a
window in which a restart would publish it. `git status --porcelain` stayed at
three untracked paths throughout.

    PYTHONPATH=bench/54/gx10-1/C uv run --with opencv-python-headless==5.0.0.93 \
        pytest -p mutants54 --mutant=M4 tests/rules/test_sev_speech_onset.py

## THE ONE ASSERTION THAT COULD NOT FAIL, AND WHAT IT WAS

**`test_the_switch_off_sends_the_clip_a_busy_state_would_have_held` passed
under M11**, the mutant that forces perception's reader enabled. It should
have gone red, and the reason it did not is the fault this file exists to
find:

`SevStage(onset_enabled=False)` builds `OnsetReader(enabled=False)` **with no
path**, so the reader resolves `default_state_path()` -- under
`tests/conftest.py` the run's tmp redirect, **not the file the test had just
written a busy state into**. That stage reads not-busy whether the switch is
on or off, so "the clip was sent with the switch off" was true for a reason
that had nothing to do with the switch. It is the `pcm_sec`/`pcm_seconds`
family with a path instead of a key.

Fixed by giving the stage `onset=OnsetReader(state_path, enabled=False)` so
the only thing off is the switch, with `assert stage.onset.path == state_path`
above it so the premise is asserted rather than assumed; the constructor path
(`onset_enabled=False` -> a disabled reader, no watcher) is now asserted
separately, where "a disabled reader is built" is the whole claim. After the
fix, M11 reddens **all three** switch-off tests. The same weakness was in
`test_the_switch_off_builds_no_watcher_and_reads_nothing` and is fixed the
same way.

## The table

Every row: the mutant, the assertion it was aimed at, and what the run said.
Counts are of the 44 tests in the two files.

| # | what was broken | the assertion it was aimed at | what the failure said |
|---|---|---|---|
| M1 | staleness conjunction -> disjunction (`_pid_alive` always False) | sequence 6's conjunction | `an old file with a LIVE writer is still busy` (2 failed) |
| M2 | PID check inverted | sequence 6, both directions | `assert True is False` + the M1 line (3 failed) |
| M3 | age term removed, PID consulted at any age | a fresh file from a dead PID is busy | `a fresh file is busy whatever the PID says` (1 failed) |
| M4 | abort attribution removed (`abort()` marks nothing) | the abort's three absences | `timed out waiting for the abort` (6 failed) |
| M5 | `sev_held`/`sev_aborted` via `_append_row` | the row path, not the source | ``sev_held` must go through `_queue_row`` (2 failed) |
| M6 | every onset read answers QUIET | sequences 3, 4, 5 | `a held clip must not reach the worker` (10 failed) |
| M7 | end point forced to `first_delta` | sequence 5's end point | `the default end point` (2 failed) |
| M8 | any terminal clears (binding removed) | the binding, 3 ways | `the old run's terminal cleared the state mid-sentence` (5 failed) |
| M9 | ceiling pushed to 1e9 s | the read-side ceiling | `assert True is False` at the deadline (3 failed) |
| M10 | brain's switch ignored | sequence 7, brain half | `the switch off must REMOVE a state a reader would still honour` (2 failed) |
| M11 | perception's switch ignored | sequence 7, SEV half | `the watcher thread is still running` (2 failed; **3 after the fix above**) |
| M12 | `VoiceSession._note_onset` cut | sequence 2's wire | `the onset did not reach the reader` (8 failed) |
| M13 | `on_sent` dropped | the regime is against SEND COMPLETION | `the body went out, so this is not pre_send` (4 failed) |
| M14 | old `SpeechProbe` gate removed at assembly | sequence 7 is a RESTORATION | `the old gate was not consulted` (1 failed) |
| M15 | writer publishes `busy: false` always | everything downstream of busy | `the onset did not reach the reader` (23 failed) |
| M16 | watcher's reads pooled with the tick's | which thread saw the onset | `the watcher is what saw the onset` (1 failed) |
| M17 | a decoy live state file exists (`XDG_RUNTIME_DIR` redirected) | the live-file guard | `the suite published the LIVE speech-onset state at ...` (1 failed) |
| M18 | conftest redirect switched off (`HEXAPOD_TEST_ONSET_LIVE_PATH=1`) | the redirect is in force | `BRAIN_SPEECH_ONSET_PATH is unset: the suite would write the live state` (1 failed) |
| M19 | `OnsetWriter.start()` a no-op | sequence 1's `quiet` vs `no_state` | ``a started writer must read `quiet`, not `no_state``` (3 failed) |
| M20 | a missing file counted as a channel error | a switched-off feature is not a fault | `a missing file is not a channel error` (2 failed) |
| M21 | watch-period floor removed | a zero is a spin loop | `assert 0.0 == 0.005` (1 failed) |
| M22 | `as_row` drops the verdict | a row can say why it was not busy | `KeyError: 'reason'` (1 failed) |
| M23 | every read answers BUSY (the gate that can only hold) | the CONTROLS -- quiet lets a clip through | `a quiet channel must not hold a clip` (14 failed) |
| M24 | `aborts_missed` never counted | a lost race reports itself | `assert (0 == 1)` (1 failed) |
| M25 | every raise attributed as an abort (M4's mirror) | a dead engine is not a cancellation | `assert not True` (3 failed) |

Control with no mutant, run after the appendix: **44 passed in 1.42s**.

## Two things the table does not say on its own

**`aborts_unattributed` can move.** The brief names "an abort counter nothing
increments" as one of the six. With the attribution broken (M4's patch) the
stage read `aborted=0 calls_failed=1 aborts_unattributed=1
last_error='RemoteDisconnected: Remote end closed connection without
response'` and wrote a `sev_dropped/call_failed` row -- so the zero the clean
abort asserts is a zero that had somewhere to go. That case is now a test of
its own (`test_an_unattributable_raise_is_counted_rather_than_reasoned_about`)
rather than only a probe.

**The regimes are labels over numbers, and the numbers are in `regimes.txt`**:
the immediate arm aborted **5.1 and 15.9 ms after send completion** on two
runs, the delayed arm **367.6 and 366.4 ms**, against `ADMISSION_S` = 90.0 ms.
17x and 4x margins, so the two arms are not a timing coin-flip. `pre_send`
(regime 1) is reached only at the client level, by a body larger than the
socket buffers against a server that will not read; the stage-level harness
cannot reach it with a real clip, and the fact that a missing `sent_at`
produces the `pre_send` label is what M13 shows by turning both arms into it.
