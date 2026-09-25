# Task 105: the lint debt (gx10-2, repo-only work)

Box: **gx10-2** (no engine, no store; repo files only; a good fit while
its box carries the new Tier B under watch). Written 2026-09-25 by the
planning session from gx10-1's note in task 97 Part E: `ruff check .`
reports 300 pre-existing errors at HEAD, 37 under `tests/`.

## Part A: the read

A.1. `ruff check . --statistics` at HEAD by rule code and by top-level
directory; which rules are style-only (import order, quotes, line
length) and which are correctness-adjacent (unused variables, undefined
names, bare excepts, mutable defaults); whether `make lint` exists and
what it is meant to gate; the ruff version and config in use.

## Part B: the fix, in commits that cannot collide with live work

B.1. Order: `tests/` first (37), then `bench/` scripts, then `deploy/`
and `perception/`, then `mind/`, then `brain/` LAST and only in files
no other task holds (task 104 holds `brain/tools/` and the tool loop;
task 100 holds `mind_loop/reflective.py` and `turn/gates.py`; task 96
holds `context/`; ask before touching any of those). One commit per
directory, mechanical fixes only (`ruff --fix` where safe, hand fixes
for the rest), no behaviour change: a fix that changes a runtime line's
meaning is not a lint fix and is refused. The whole tree's tests after
each commit (`make test-orders` for the final one).

B.2. Correctness-adjacent findings in runtime code (an undefined name, a
bare except swallowing a real error, a mutable default) are NOT fixed
here; they are listed in the results with file:line for their owning
task, because each is a behaviour question.

B.3. When the count is zero, `make lint` gates the push in CLAUDE.md's
commit rule (a dated addition, proposed to the planning session, not
written by the worker).

## Part A answered, Part B re-ordered (2026-09-25 02:27Z)

`make lint` gates `uv run ruff check .` (select E, F, I, UP, B; line 100;
py312); 300 errors: deploy 251 (164 of them in `deploy/tts-standin/
model_orig.py`, `model_patched.py` and `sampling_orig.py`, a vendored
pair whose value is their 40-line diff), tests 37, brain 5, tools 4,
perception 2, body 1, mind 0. `bench/` is already excluded in pyproject
(7,114 errors if checked, every file the record of a run): DROPPED from
the order, never touched. RULED: (1) tests/ (37); (2) tools/, perception/,
body/ in one commit; (3) deploy/'s remainder (87: model-performance-d9d10/*
and tts-standin/run_server.py); (4) brain/ last, its five in unheld files
except `brain/tools/rest.py`, which waits for task 104's owner to say
yes; (5) an `extend-exclude` entry for the three vendored files WITH the
reasoning, on the motion lift's and run_server.py's precedent (a
pyproject edit, ruled here). Correctness-adjacent, LISTED not fixed:
`perception/src/perception/gist.py:1408` F841, local `flight` assigned
and never used, for gist.py's owner (gx10-1) to read as dead or as a
dropped result.

B.4. (Ruled 2026-09-25 02:29Z.) NO BLANKET F841 SWEEP: an assigned-and-unused local
is either a leftover name or a dropped result, opposite findings with
the same lint code; each F841 gets a trace of the value's consumers
before any edit, and a dropped result is a finding for its owner, not a
lint fix. `gist.py:1408` is a leftover name on a LOAD-BEARING line (the
chained `self._flight = flight = {...}` publishes the in-flight call for
the voice-onset watcher, task 75 B.1; the watcher and the abort path read
`self._flight` under the lock); the fix is to delete the middle name only,
and the commit message says the line is load-bearing so the next pass does
not delete it. `brain/tools/rest.py` may be fixed now as its own one-line
commit (gx10-1: nothing holds it; task 104 has not started).

B.5. (Ruled 2026-09-25 02:45Z.) The 12 E501s in tests/ that are a docstring table
and verbatim transcripts are not re-wrapped: a `per-file-ignores` entry
for E501 on those files in pyproject, with the reason beside it, so the
table and the transcripts stay legible and the rule still gates every
other file.

## B.6 to B.8: the residue and the push gate (ruled 2026-09-25 03:32Z, gx10-2's report)

`make lint` reads 0 on the whole tree (300 to 0; hashes b01370c6, 3fbac403,
4e107417, 5c5865e7, 2ae092f5, 47079894, 4a3e7d24). `make test` and `make
test-orders` each read 1 failed / 6,134 passed, the SAME test in both orders,
pre-existing at HEAD with gx10-2's edits stashed:
`tests/contract/test_console_api.py:332` builds its day from `date.today()`
(LOCAL) while the seeded rows carry UTC stamps, so it fails whenever the two
dates differ, 17:00 PDT to midnight every day, on the clock and not on a
change.

B.6. RULED: `make lint` gates the push from today (the CLAUDE.md line written
by the planning session). `make test` does NOT gate until B.7 lands, because a
gate that fails seven hours a day on a clock trains everyone to push past it.

B.7. RULED: gx10-2 fixes the date test as its own one-line commit (nothing
holds that file): the day comes from the same clock the seeded rows are
stamped with (UTC, or better, derived from the row the test itself seeds,
so the two cannot drift), and the test is driven once with the local and UTC
dates FORCED to differ before it is trusted, the failing run in the results
beside the pass. Then `make test` joins the gate.

B.8. Three findings for the results, one each: (a) a `# noqa` placed on a
line inside a triple-quoted payload string is PAYLOAD, not a comment; five of
make_patch.py's six long lines were such lines, the diff read as correct, and
only comparing the module's string constants before and after showed two
shell payloads altered (reverted; per-file suppression instead); a lint fix
in a file that writes files is checked by the bytes it writes, not by its
diff. (b) A pattern that matches a word inside a test NAME reads a
collected-test list as a failure list (`Error` matching `_error`, twice);
pytest's own lines are anchored (`^FAILED `). (c) A `>` inside a command
created an empty file `20.00,` in the repo root; removed; a stray file is
found by `git status` before every commit, which is the existing rule.

## B.7 and B.8 done; the count corrected (ruled 2026-09-25 03:55Z, gx10-2's report)

B.7 landed at 384bab36: the day comes off the stamp the seeded row itself
carries (`seeded.query("turns", order="id desc", limit=1)[0]["ts"][:10]`),
no clock consulted, which closes the seven-hour skew AND the midnight
seam a second UTC clock would have left. Driven at 00:13Z across four
zones: the old code failed only in America/Vancouver (local 09-24, UTC
09-25, the skew window) and passed in the other three; the new code
passed in all four. Limit stated: only the behind-UTC direction of skew
was reachable at that hour; the ahead direction was not driven. RULED: no
libfaketime drive; the fix consults no clock, so direction cannot enter,
and the positive control (the old code failing exactly where the
timezone puts it) is the evidence the rule asks for.

THE COUNT CORRECTED: "300 to 0" is true and the least informative
reading. Measured in a detached worktree at 6f9695a7: base tree + base
config 300; base tree + FINAL config 115; final tree + final config 0. So
115 errors were fixed in code and 185 (62 percent) were removed by the
two B.5 config decisions (164 the vendored TTS trio, 21 the per-file E501
ignores). UP006 (48), UP045 (46) and UP007 (24), 118 errors, were fixed
ZERO times: all inside the excluded vendored files; that modernisation
has not happened and returns if those files are un-vendored. CLAUDE.md's
gate line rewritten with the split. Not its own task now: it conflicts
with the reason for the exclusion (the 40-line diff's legibility), and
nothing runs those files but the stand-in.

Gate: `make test` 6,135 passed / 0 failed (343.60 s; the count moved
6,134 to 6,135 because the failing test now passes, nothing added or
skipped); `make lint` clean. `make test-orders` still running; its earlier
failures on seeds 790858152 and 1280967365 are expected to be the date
test and are NOT yet confirmed. RULED: the `make test` gate line is
written when test-orders is green, not before. Results 105 at 5e1abbfc;
384bab36 and 5e1abbfc local only, the push on Ryan's word in gx10-2's
terminal.

B.9. Two more instrument faults from the 03:40Z stack check, gx10-2's own
catch, into results 105 beside B.8's three: `is-active stt-parakeet.service`
answered "inactive" for a unit that does not exist (LoadState not-found;
the real name is stt-nemo-speech; the LoadState-first rule, again); and
a probe of :8004 on 127.0.0.1 read 000 because the listener is
192.168.200.2 only, as the bind rule requires, so 000 from loopback is a
healthy engine. The stack was healthy throughout (Tier B 401 on the p2p
address, watchdog, STT, TTS, 1 Hz and contention timer active, 56 GiB,
pressure 0.00, Tier B up 4 h).

B.10. `bench/55/gx10-2/F-serve-nvfp4-access.log` (4.8 KB, untracked,
mtime 09-20/21, task 55's) is committed by gx10-2 as it lies, no edit,
with its line count and GET count against the committed task-58 copy in
the message; results 58 records that the committed log was staged
mid-write and read 19 GETs against gx10-1's 50, so a later copy of that
file is the record that incident lacked, if it is that file. Nothing
deleted.

## CLOSED (2026-09-25 04:17Z): gate green on both halves; B.10's premise corrected

`make test-orders`: three fresh shuffles and the two failing seeds
REPLAYED BY NAME (790858152, 1280967365) all exit 0, 6,160 collected in
209 files (= 6,135 passed + 25 skipped). `make lint` clean, `make test`
6,135 / 0. CLAUDE.md's gate line now names all three. B.9 in results 105
as findings 4 and 5 (4e2e2c34).

B.10 CORRECTED: the planning session's premise was wrong and gx10-2 did
not write it into the commit. `bench/55/gx10-2/F-serve-nvfp4-access.log`
is NOT a later copy of the task-58 log: it serves `/var/tmp/t55-nvfp4`
(header 2026-09-21T06:20:28Z, 61 lines, 31 GETs = 2 directory + 29 file,
25 distinct paths, all 200) and the task-58 log is
`bench/58/gx10-2/D-serve-access.log` (`/var/tmp/t58-lil`, header 17:41:04Z,
145 lines, 23 GETs = 4 + 19), eleven hours apart, already committed, and
it IS the file whose 19 file GETs results 58 cites; the task-58 receipt gap
stays open and is not chased (the replaced inode had no directory entry;
nothing recoverable). What the file does complete: its 25 distinct fetched
paths are exactly `F-nvfp4-MANIFEST.sha256`'s 25 entries, so it is the
serve-side record of task 55's F- checkpoint transfer, committed
byte-for-byte at 1659952f (sha256 b5f52835...e335c0887). Two gaps stated,
not explained: never tracked and never deleted (no history touches the
path); mtime 2026-09-24 01:19Z against content from 09-20/21, with no
account of what rewrote it.

Local on gx10-2, unpushed, on Ryan's word: 384bab36, 5e1abbfc, 1659952f,
4e2e2c34, 77858a6a. Next for gx10-2: 101 A.2's tracker read.

## Hazards

Repo files only; nothing on either box's runtime; no `uv sync`
variants; the live venvs untouched. A commit into a file another task
holds is the orchestrator-in-the-agent's-scope fault; the hold list
above is read before every commit.

## Record

`docs/results/105-lint-debt.md`: the before/after counts by rule and
directory, the correctness-adjacent list, the commits.
