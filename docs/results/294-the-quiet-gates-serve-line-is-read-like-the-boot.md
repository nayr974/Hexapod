# 294: the quiet gate's serve line is read the way 288 reads the boot

Brief: `docs/tasks/294-the-quiet-gates-serve-line-is-read-like-the-boot.md`
(the planning session, 2026-10-29 02:37Z, from results 288's 3.3 part and two
rulings). Box: **gx10-1**. Worker: gx10-1's 294 subagent, 2026-10-29.

**Serves `docs/architecture/personality.md` section 13** (conventions: a gate
reads its bound from the instrument that answers it). The change is inside a
repo tool and its receipts; no faculty, no output of the robot and no console
surface changes.

no-row-moved: the quiet gate is a restart gate, not a faculty; nothing the
robot does, says or shows changes, so no row of `personality.md` moves and the
audit's `Dated 2026-10-29` line stands

Receipt by the classifier, LIGHT. Its reason line, verbatim from
`tools/receipt_mode.py` over this span's three paths:

    mode: LIGHT
    reason: LIGHT: no perception path, no replay-marked test, no shared test
            infrastructure, and nothing collected only by test-overlay

**THE BRIEF EXPECTED FULL AND THE CLASSIFIER IS THE AUTHORITY** ("THE MODE IS
THE CLASSIFIER'S", CLAUDE.md). The expectation came from "the quiet gate is
shared infrastructure", which is true of the gate's job and not of
`tools/receipt_mode.py`'s `SHARED_INFRA` tuple, read here from the writer
rather than inferred from the verdict: `tests/conftest.py`,
`tools/pytest_clock_shift`, `pyproject.toml`, `Makefile`,
`tools/four_gates.sh`, `tools/window_receipt.sh`. Five entries and the
wrapper; `tools/quiet_gate.py` is not among them and no rule says it should
be, so the span is LIGHT and the classifier was asked rather than assumed.

## 1. The input, measured on the live box before anything was written

### 1.1 The pre-fix gate, run bare against the live engine

`python3 tools/quiet_gate.py --window-seconds 900` from this task's worktree
(the PRE-FIX file, which is origin/main's), exit captured, **nothing chained
to it**, read 2026-10-29T02:48:20Z:

```
GATE SHUT   (exit 1)
CLAUSE 2  SHUT    no engine-side ERROR run since the engine last began serving
    serve line: ABSENT (bounded on StartedAt)  [docker logs qwen38-flash]
    bound       2026-10-26T04:57:55.290Z  (StartedAt (serve line ABSENT); ...)
    engine-side ERROR runs since serve: 2  (ERROR rows since serve 6 of 250 all-time)
    breakdown: {'ENGINE-SIDE TierUnavailable (tier a)': 2,
                'not engine-side AmbientHeld': 4}
```

Clauses 1, 3, 4 and 5 OPEN; clause 2 the only shut one. That is results 288
section 3.3's reading reproduced a third time, on a brain that had just been
restarted (02:46:14Z, the planning session's publish of 288 and 292) and is
therefore no longer storming -- the subject of this fault is the ENGINE
container's log and a brain restart does not touch it. The two swept runs are
16872 (2026-10-26T05:05:53.632Z) and 16874 (05:05:54.211Z), both inside
gates280's outage window [2026-10-26T03:34:24, 05:06:56] and both 63 s BEFORE
that boot's own serve line.

### 1.2 THE DECISIVE MEASUREMENT: the ladder, driven rung by rung on the live container

`tools/quiet_gate.py`'s OWN slice reader (`_read_log_slice`, the production
function, loaded by path from this worktree and the path printed) against the
live `qwen38-flash`, 2026-10-29T02:48:45Z. Stamps and counts only; no log line
left the probe. `StartedAt` is `2026-10-26T04:57:55.290192328Z`.

| `--tail n` | entries | span | serve lines | in [StartedAt, now] | before StartedAt |
|---|---|---|---|---|---|
| 4,000 | 4,000 | 2026-10-29T01:20:24Z..now | 0 | 0 | 0 |
| 5,000 | 5,000 | 2026-10-29T00:28:53Z..now | 0 | 0 | 0 |
| 40,000 | 40,000 | 2026-10-28T01:05:54Z..now | 0 | 0 | 0 |
| **120,000** | **120,394** | 2026-10-25T06:57:01Z..now | **6** | **1** | 5 |
| 200,000 | **63,722** | 2026-10-22T17:58:47Z..**2026-10-24T10:00:33.376Z** | 4 | **0** | 4 |

The one in-window serve line is **2026-10-26T05:06:56.590Z** -- the same stamp
results 288 section 1.4 read out of the same log and the same stamp
`four_gates.sh`'s own `--tail 3000` read on 2026-10-26 into
`/home/ryan/bench-archive/280/gates280.log`. Three instruments, three days,
one stamp.

**THREE THINGS THAT TABLE SETTLES, and each one is a design decision rather
than a preference:**

1. **A single deeper number would not do.** The first three rungs find
   nothing; only 120,000 answers.
2. **COVERAGE IS NOT MONOTONE IN THE DEPTH, measured live.** 200,000 returns
   63,722 entries where 120,000 returns 120,394, and ends at
   2026-10-24T10:00:33.376Z -- the last line written before the box lost power
   (288 section 1.3 found the same boundary between `--tail 132000` and
   `--tail 133000`). The DEEPEST read is BLIND here. So the ladder takes the
   first rung that FINDS a serve line, never the deepest and never a pool.
3. **Most serve lines a deep read returns belong to a PREVIOUS container
   run.** 5 of 6 at depth 120,000 and 4 of 4 at depth 200,000 are stamped
   before this container's `StartedAt`, the newest of them
   2026-10-24T03:20:52Z -- 2.03 days too early, and the one results 288
   section 3.3 names as 270's. A reader that pooled every slice's matches and
   took `max()` -- which is what `find_serve_line` did -- returns that stamp
   as "the engine's own serve line" with no ABSENT label and no fallback,
   silently widening clause 2's window by two days. Section 3.3 drives that
   mutation and watches it happen.

Per-rung cost on this container, same call: 0.059 s at 4,000, 0.074 s at
5,000, 0.340 s at 40,000, 1.157 s at 120,000, 0.613 s at 200,000, against the
gate's 15 s `--docker-timeout`. The deep rungs are read only when the cheap
reads found nothing, so the ordinary case pays none of it.

## 2. The fix

### 2.1 `find_serve_line` reads the way `read_boot` does

`tools/quiet_gate.py`. The three slices 273 built stay exactly as they were
and in the same order -- the boot `--since` window, the `--tail` at
`--serve-tail-lines`, and the wide `--since` read when those two leave a hole
-- because they are cheap and they are correct whenever docker's forward
reader is healthy. Three things are added:

* **A TAIL LADDER**, `SERVE_TAIL_DEPTHS`, climbed only while no in-window
  serve line has been found and stopped at the first rung that finds one. A
  rung that ERRORS does not abort the ladder: that is 288 section 2.1's own
  hole, where the primary read's exception disabled the route that existed for
  its failure, and the deep `docker logs` is exactly the call most likely to
  time out.
* **THE WINDOW FILTER, APPLIED HERE**, by each line's own `--timestamps`
  stamp, as `brain/src/brain/engine_boot.py` `window_lines` does for the boot.
  The gate's window is `[StartedAt, now]` rather than the boot's
  `[StartedAt, +30m]`, because clause 2 wants the NEWEST serve line after the
  container started -- an in-container restart's, when there is one. The
  dropped stamps are COUNTED and printed, never swallowed.
* **PROVENANCE ON THE CLAUSE**, `serve_line_route`: `since` when docker's own
  time filter answered, `tail:<n>` when the gate had to tail for it, `None`
  when no read answered at all. 288 put the same field on the brain's boot
  row; the gate prints it on the serve-line line, because a stamp with no
  provenance beside it is precisely the reading that cost three rulings.

A LATER serve line cannot be missed by stopping early, and the reason is
structural rather than hopeful: a later line is NEWER, so a shallow rung sees
it more readily than a deep one. The ladder only ever reaches for an OLD line.

### 2.2 The `StartedAt` fallback is unchanged, and that is deliberate

273's repair stays exactly as it is: serve line absent AND Tier A answering
200 bounds on the container's `StartedAt`, labelled `StartedAt (serve line
ABSENT)`; absent with no 200 is the honest FAILED. **The brief's step 2 reads
"the clause's line then says UNMEASURED and FAILED as today", and "as today"
is the operative phrase** -- 273 argued on the record that `StartedAt` is
EARLIER than any true serve line, so the substituted window is strictly WIDER
and the clause can only shut more readily. Making the absent case FAILED
unconditionally would shut the gate on every box whose engine log cannot be
read, which is the state this box was in for five days. What 294 changes is
not what "absent" DOES but what it MEANS: an absent serve line now means the
LADDER could not find it either, and the note prints the rungs it read so the
word carries its denominator.

### 2.3 THE BRIEF ASKED FOR ONE READER, IMPORTED, AND IT IS NOT IMPORTED

Step 1: "One reader, imported, not a second spelling; if the gate cannot
import the brain's module (it runs from the live venv, so it can), say why in
results." It can, and it does not, and the reason is a standing contract of
the file rather than a capability:

* `tools/quiet_gate.py`'s module docstring: "WHY IT IS NOT A brain IMPORT ... a
  half-applied refactor in the live tree is un-importable for as long as it
  takes to finish ... a gate that cannot run in that minute is a gate that is
  missing when it is most needed. ... THE TESTS IMPORT THE WRITER; THE TOOL
  DOES NOT. Nothing under `brain/` may become an import of this file."
* `tests/test_quiet_gate.py::test_the_gate_imports_nothing_from_brain` ENFORCES
  it by an AST walk. An import would have gone red, not merely against style.

So the arrangement is the one this file already uses for the other name it
shares with the brain -- `probe()`'s rule against the social path's TTS probe,
task 143 item 1, held together by `tests/rules/test_social_tts_probe.py` over
one table of outcomes. `SERVE_TAIL_DEPTHS` is copied verbatim with the file it
came from named, and **`test_294_G` imports `brain.engine_boot` and asserts the
two tuples EQUAL, asserts the serve pattern is the string the brain's parser
requires, and drives both stamp readers over one table of stamps**. There is
one owner of the question and the test is what holds the two spellings to it.

ONE INTENDED DIVERGENCE, named rather than asserted away: the gate works in
the store's MILLISECOND shape (its own timestamp trap 3 -- a bound at a finer
precision than the column drops its own boundary row) and the brain in
microseconds. The two agree exactly at millisecond granularity; below it the
gate's verdict is a SUPERSET of the brain's, keeping a serve line stamped
inside `StartedAt`'s own millisecond. That is trap 3's safe direction -- an
earlier bound is a wider window -- and `test_294_G` asserts the subset
relation with the discriminating case named so the claim is not vacuous.

## 3. The tests, and which mutation reds each one

### 3.1 Eight arms, and the pre-fix red seen before the green was trusted

The eight new arms were run against a worktree at `origin/main` (`9aa3b2808`)
with ONLY the test file copied in, both subjects' paths printed
(`/home/ryan/b294/pre/tools/quiet_gate.py`,
`/home/ryan/b294/pre/brain/src/brain/engine_boot.py`):

```
8 failed, 110 passed in 7.63s
```

**8 failed of 8 new, and all 110 pre-existing arms still pass**, which is the
other half of the claim: the two edits this change makes to existing test code
(section 3.2) do not relax anything the pre-fix file satisfied.

| arm | what it pins | the mutation that reds it |
|---|---|---|
| `test_294_A` | a serve line only a deep tail can see bounds clause 2; the live shape, errors between `StartedAt` and the serve line | no ladder (the pre-fix read): SHUT, `engine_side_since_serve` 3; or M2, which changes the route |
| `test_294_B` | the ladder is EXHAUSTED before the word ABSENT is used; the note prints the rungs read; `serve_line_route is None` | no ladder; or dropping the rungs-read line from the note |
| `test_294_C` | absent at every depth AND no 200 is a REFUSAL WITH A REASON -- FAILED, no window claimed | widening the read so it reaches past the refusal |
| `test_294_D` | a serve line BEFORE `StartedAt` is a previous boot's: dropped, counted, and it does not stop the climb | **M1**, the window filter removed |
| `test_294_E` | the FIRST rung that finds one wins; the rungs past the answer are never asked for | **M2**, the ladder never stops early |
| `test_294_F` | a rung that FAILS does not take the rungs after it down, and is named in the note | **M3**, `break` for `continue` |
| `test_294_G` | the gate's copy of the ladder, the pattern and the window filter agree with the brain's writer | changing either copy alone |
| `test_294_H` | the RENDERED clause line carries the route that answered | dropping the route from `render` |

Both arms of the gate are driven through the entry point (`main(argv)`, argv in
and exit code out, never a clause function): `test_294_A`, `_D`, `_E`, `_F`,
`_H` exit 0 and `test_294_C` exits 1 with the clause FAILED. No arm can start
a restart -- the gate restarts nothing by construction, its whole subprocess
surface is `_docker`, the autouse `_no_live_docker` fixture makes any
unstubbed call an error, and
`test_every_docker_call_a_whole_gate_read_makes_is_a_permitted_read` asserts
every call a whole gate read makes is an `inspect` or a `logs` naming the
container.

### 3.2 TWO EDITS TO EXISTING TEST CODE, both recorded rather than quietly made

* `test_273_the_wide_slice_is_read_ONLY_when_the_windows_do_not_meet` asserted
  the TOTAL number of `logs` calls (2 against 3) as its instrument for "was
  the wide slice read". Neither of its fixtures has a serve line anywhere, so
  the ladder now climbs on both and the totals became 6 and 7 -- a true count
  about a subject the arm is not asking about. The property is unchanged and is
  now asserted DIRECTLY, by the SHAPE of the call: `_wide_calls` picks out the
  `logs` call carrying neither `--until` nor `--tail`. The arm is green on the
  pre-fix file too, so it still pins what it pinned.
* `_logs_stub` gained `tails={depth: rows}`, which answers one RUNG at a time
  and is how a fixture drives a log only a deep read can see. Every existing
  caller passes `tail=` and is unaffected.

### 3.3 The three mutations, applied OUTSIDE the repo and restored

A throwaway worktree (`/home/ryan/b294/mut`, never the repo and never the live
tree) took the fixed tool and the new tests. The harness ran on the UNMUTATED
file first (`8 passed`), asserted an anchor count of 1 before each write,
dropped the `.pyc` and pushed mtime forward, and after each run restored from
the fixed file and diffed it back to IDENTICAL:

```
M1 the in-window filter removed (every serve stamp pooled)
      FAILED test_294_D                                  1 failed, 7 passed
M2 the ladder never stops early (reads every rung)
      FAILED test_294_A, FAILED test_294_E               2 failed, 6 passed
M3 a failing rung aborts the ladder
      FAILED test_294_F                                  1 failed, 7 passed
```

**M1'S DIRECTION, READ RATHER THAN REASONED**, because "it fails" is not the
same claim as "it fails the right way": under M1 the gate returns
`2026-10-27T02:11:16.612Z` -- the fixture's pre-`StartedAt` stamp, 2.03 days
early, the live container's own shape -- as `serve_line`, with
`serve_bound_is` reading "the engine's own serve line". That is the
OPEN-or-SHUT-on-nothing failure the brief warns about, in its exact form: not
a crash, a VALUE, and the value parses.

## 4. Before and after, on the live engine, in the same hour

Both readings are the gate run bare with its exit captured and nothing chained
to it. Same box, same container, same `StartedAt`, ten minutes apart.

| | pre-fix, 2026-10-29T02:48:20Z | post-fix, 2026-10-29T02:58:37Z |
|---|---|---|
| exit | **1, GATE SHUT** | **0, GATE OPEN** |
| clause 2 | SHUT | OPEN |
| serve line | ABSENT | **2026-10-26T05:06:56.590Z, read by `tail:120000`** |
| bound used | `StartedAt` 2026-10-26T04:57:55.290Z | the serve line |
| bound self-test | `clause 2 bound (StartedAt (serve line ABSENT)): PASS` | `clause 2 bound (the engine's own serve line): PASS` |
| engine-side ERROR runs since serve | **2** | **0** |
| breakdown | `ENGINE-SIDE TierUnavailable (tier a): 2`, `not engine-side AmbientHeld: 4` | `not engine-side AmbientHeld: 4` |
| ERROR rows since serve | 6 of 250 all-time | 4 of 250 all-time |
| tail rungs read | 4,000 | 4,000, 5,000, 40,000, 120,000 |

**THE TWO RUNS THAT NO LONGER SHUT IT, NAMED: 16872
(2026-10-26T05:05:53.632Z) and 16874 (05:05:54.211Z).** Both are
`TierUnavailable: tier a`, both sit 63 s before the serve line the gate now
bounds on, both are inside gates280's outage window, and both are now simply
outside clause 2's window -- the arithmetic says so rather than a ruling. The
four rows that remain in the window are `AmbientHeld`, which the gate itself
classifies "not engine-side", so clause 2 is OPEN on its own count and not by
an exception. Clauses 1, 3, 4 and 5 were OPEN in both readings.

The post-fix note still carries 273's whole instrument, which matters because
the fix must not silence the finding: `--since` IS CONTRADICTED on this
container, the HOLE is 243,046 s, the boot and wide slices read 0 entries, and
5 of the 6 serve lines at depth 120,000 were dropped as a previous container
run's, with the count in the sentence.

## 5. THE STATE THAT WOULD CHANGE THESE NUMBERS

Named so it is an instrument and not a reading, and each one is a test arm in
this landing rather than a sentence (CLAUDE.md: "a results sentence 'the state
that would change these numbers' becomes a test arm or scheduled read in the
same landing"):

* **A container recreate** gives a new `StartedAt` whose boot sits in the
  newest log file, docker's forward reader answers again, and the route reads
  `since` instead of `tail:120000`. Driven by
  `test_every_docker_call_a_whole_gate_read_makes_is_a_permitted_read`, whose
  stub answers every slice with the serve line and whose call list is
  therefore `inspect, inspect, logs, logs` -- the healthy box's shape, and the
  arm asserts the ladder does not climb on it.
* **A serve line past 200,000 lines of serving**, or one in the gap between
  two rotated files, makes every rung fail: `test_294_B` is that state
  exactly, and the gate falls back to `StartedAt` with the rungs it read
  printed. With no 200 from Tier A it is `test_294_C`'s FAILED.
* **A deep rung that times out** is `test_294_F`: the rungs after it are still
  read and the failure is named.
* **An in-container restart** puts a newer serve line in the shallow tail and
  the ladder never climbs: `test_the_latest_serve_line_is_taken_so_an_in_container_restart_is_seen`
  is unchanged and still green, and it is the arm that would red if stopping
  early ever cost the gate a newer line.

## 6. The gates: THE RECEIPT IS RED, AND THE RED IS NOT THIS SPAN'S

### 6.1 gates294, read from its own verdict file

`tools/arm_watcher.sh --task 294 --unit gates294 --ceiling 1700 --log
/home/ryan/bench-archive/294/gates294.log -- tools/window_receipt.sh
/home/ryan/b294/wt /home/ryan/bench-archive/294 90`, chained to
`tools/push_gate.sh --prepare` in one statement. Read from
`/home/ryan/bench-archive/294/gates/receipt.txt` -- 5,854 bytes, and the
SMALLEST file in the output directory that carries a verdict -- never the
runner's scrollback.

```
mode: LIGHT
TREE 67595aa5fdc73e4bb1a1a4ebd1063be66f038cc7   HEAD c2189fefcaea8632595d3793cb153879c4a01bc9
dirty-lines-before 0                            dirty-lines-after 0
precheck CERTIFIED tree 67595aa5...  lint 0, 194 tests collected, pytest 0
import-site: 4 of 4 resolved inside /home/ryan/b294/wt, 4 expected
GATE lint exit 0  2026-10-29T03:05:39Z -> 2026-10-29T03:05:44Z
GATE test exit 2  2026-10-29T03:05:44Z -> 2026-10-29T03:19:17Z
  10721 passed, 16 skipped, 17 deselected, 1 xfailed, 253 warnings in 710.82s
  2 failed, 3 passed, 2 skipped, 10748 deselected, 2 warnings in 99.06s
  per-file tests/test_quiet_gate.py: 118 passed in 8.41s
RECEIPT end 2026-10-29T03:19:27Z sum-of-exits 2 over 2 gates: lint 0 test 2
```

**BOTH pytest summaries are above, which is the point of reading both.** The
first is `make test`'s main invocation and it is GREEN over 10,721 passed; the
second is the REPLAY gate, run alone after it, and it is the red. The skip set:
16 skipped in the main invocation plus the `module-skips` line's **34 tests
UNCOLLECTED by `make test`** in `tests/rules/test_perception_sev.py` (a column-0
`importorskip("cv2")`, run by `make test-overlay`), named rather than left to be
inferred. No gate was skipped. The three lint commands are all in `lint.log`:
`ruff check .` clean, `shadow_lint` 686 files clean, `record_check` clean over
118 briefs and 111 results files numbered 176+ -- this file among them.

### 6.2 The two failures, named, and both are GPU

Neither is in this span. The span is three paths -- `tools/quiet_gate.py`,
`tests/test_quiet_gate.py` and this file -- none under `perception/` and none a
replay test, which is also why the classifier said LIGHT.

| arm | how it failed |
|---|---|
| `tests/replay/test_perception_gate.py::test_the_recorded_sequence_replays_clean[34-c3-enter-dwell-leave-682]` | the child `perception-tick --replay` exited **139, SIGSEGV**; its stderr ends `[nvimgcodec] Failed to retain CUDA primary context` |
| `...[34-c3-one-person-370]` | task 113's stderr guard: 826 -> 1,175 bytes, one new line, `[nvjpeg_cuda_decoder] ... nvjpeg error #5 (allocator failure)` |

**THE KERNEL CENSUS SAYS WHY, with its denominator and an interleaved-in-time
control, read unprivileged with `journalctl -k` (`dmesg` refuses under
`dmesg_restrict=1`):**

| window | kernel lines | NVRM lines |
|---|---|---|
| the test gate, 03:05:39Z..03:19:27Z | 20 | **20** |
| the prior hour, 02:05:39Z..03:05:39Z | 3 | **0** |

All twenty are `NV_ERR_NO_MEMORY` -- 5 each from `_memdescAllocInternal`,
`kgrctxAllocMainCtxBuffer`, `kgrctxAllocCtxBuffers` and
`kernel_graphics_context.c:1178`. **The GPU was out of memory**, and the
receipt's own line beside it is `gpu 96 %`. Tier A served throughout, because a
LIGHT receipt takes no outage by design (`######## NO TIER A OUTAGE -- this
span classifies LIGHT`). The receipt's own NVRM instrument agrees and is not
blind: `nvrm-in-window 20` over a printed denominator of 20,
`nvrm-prior-hour nvrm=0 kernel-lines=3`, `nvrm-this-boot 35 kernel-lines 1694`,
and the `since-mechanism-check` line confirms the `--since` form reads 1,694
lines rather than zero.

### 6.3 IT WAS NOT RE-RUN, AND THE RULE IS WHY

THE RE-RUN RULE allows a replay-gate failure to re-run ALONE once per receipt
only if the failing assertion is task 113's stderr guard, **the child exited
0**, the line names CUDA/nvjpeg/nvimagecodec/a primary context, and the receipt
carries the NVRM lines bounded to the child's window -- **and "a SIGSEGV is
never re-run".** The first failure IS a SIGSEGV (139). So the receipt is RED and
stays RED; nothing was re-run and nothing was pushed. The second failure would
have qualified on its own; it does not get to travel on the first one's back.

Explaining a red is exactly how an agent talks itself past one, and this box's
own fault family is acting past a check it had just printed. The green that
matters is recorded and bounded: `per-file tests/test_quiet_gate.py: 118
passed`, inside the 10,721-passed main invocation, on tree 67595aa5 with
`dirty 0` at both ends and all four packages imported from this worktree. That
is a reading about this span. It is not a receipt.

### 6.4 The finding this leaves for the planning session

**A LIGHT RECEIPT ON gx10-1 STILL RUNS THE REPLAY GATE WITH TIER A UP, so any
span at all can red on a GPU collision.** `Makefile:108-111`'s `test` target is
the row-keys lint, then `pytest -m "not replay and not live"`, then `pytest -m
replay` ALONE -- and LIGHT's whole definition is that it stops nothing. The
mode was right about this span (no perception path) and the gate it selected
runs perception's GPU replays anyway. Measured against the immediate control:
results 288 took a LIGHT receipt on this box at 02:01-02:14Z and its replay
invocation read `5 passed, 2 skipped` over the same seven arms; mine, 64
minutes later, read `2 failed, 3 passed, 2 skipped` with 20 NVRM out-of-memory
lines. Same arms, same tree depth, different GPU. The brain restarted at
02:46:14Z between the two.

OWED, and named so it is not lost: **this SIGSEGV is an event for results 130's
tally** (CLAUDE.md, "every event goes to results 130's tally"). It is not
appended here because another task's results file is the planning session's
prose, not a worker's.

**SUPERSEDED 2026-10-29 by brief 283 step 5, landed at `78e89fbb` (record
`a1ab3537`).** 6.4 above is left as it was read; what it asked for exists. The
`Makefile` now carries `REPLAY_GATE ?= 1` and `tools/four_gates.sh` passes
`REPLAY_GATE=0` in the LIGHT branch's `MAKE_VARS`, so a LIGHT receipt omits the
second pytest invocation and prints the omitted set BY COUNT. The citation
`Makefile:108-111` was right at `b326367e6`, the base this file was written on,
and 283's landing edited that file: at `a1ab3537` the `test` target is
`Makefile:129` and the paragraph 6.4 described is `Makefile:108-120`. Re-read
rather than trusted, because a rebase onto the commit that edits a cited file
is this box's fifth stale-citation variety; cited by SYMBOL -- the `test`
target -- from here on.

### 6.5 Receipt announcement and the window

Armed 03:05:31Z, released 03:19:27Z. `WINDOW RELEASED
refs/push-take/receipt-gx10-1-1793244951`. The hold line the tool printed, for
the record:

```
receipt running on tree 67595aa5fdc73e4bb1a1a4ebd1063be66f038cc7,
due 2026-10-29T03:33:51Z (released on this box's push, or at
2026-10-29T03:33:51Z if none), OWNS gx10-1: Tier A, the store, the Pi link
```

**NOT ON ORIGIN.** Two reasons, either sufficient: the receipt is RED, and
gx10-2 holds origin -- `refs/push-take/receipt-gx10-2-1793249965`, read by me
off origin at 03:16:34Z, due 2026-10-29T04:57:25Z. The commit is local on
`/home/ryan/b294/wt`.

### 6.6 What is ON ORIGIN versus IN FORCE on this box

Measured by me, read-only, not relayed:

* **288 and 292 steps 2-3 ARE IN FORCE.** `brain.service`
  `ExecMainStartTimestamp` 2026-10-29 02:46:14 UTC, and all five changed
  modules' `.pyc` are NEWER than their own source and compiled at that start
  (`engine_boot` 02:46:15, `boot_probes`/`app`/`roon`/`supervisor` 02:46:14,
  all sources 02:30:42). `git merge-base --is-ancestor` puts both `5e1a1b08`
  and `9ed5e36f` under the live tree's HEAD.
* **290 step 3 / 293 is ON ORIGIN AND NOT IN FORCE** -- `33c978ec` is not an
  ancestor of the live tree's HEAD (`de317175`), so it is not even on disk
  here. That publish needs a brain restart and the restart is not this task's.
* **294 IS NEITHER.** It is not on origin and not in the live tree. When it
  does land, it needs NO restart: `tools/quiet_gate.py` is a tool no unit
  imports, so the next invocation of the gate after a `git pull` uses it. The
  live tree was deliberately not pulled here -- a pull would also put 290 step
  3 / 293's brain code on disk, where any brain start would publish it, and
  that is another task's held step.

## 7. What Ryan is told, in plain words

* **The restart gate was saying no for a stale reason, and now it does not.**
  Before letting anything restart the brain, the gate checks that the robot's
  language engine has not thrown an error since it last started serving. It
  finds "last started serving" by reading the engine's own log -- and since
  the power cut on 2026-10-24 that read has come back empty, so the gate fell
  back to "since the container started", which is 2.8 days earlier, and swept
  up two errors from the engine's own cold load on 2026-10-26. Those two
  errors are 63 seconds before the engine finished starting. The gate now asks
  for the log a second way, the same way the robot's own boot check learned to
  on Monday, and it finds the line: the gate reads OPEN.
* **Nothing he saw was affected.** This gate gates our restarts, not anything
  the robot does. What it cost was three separate judgement calls in three
  days, each one a person deciding to cross a red light because they could
  explain it -- which is the thing worth removing, not the thing worth getting
  better at.
* **And it cannot now open on nothing.** The careful half of this is that a
  gate which reads the log more cleverly could also start passing when it
  should not. Eight new checks drive it both ways, including one that proves a
  "started serving" line left over from a PREVIOUS run of the engine is thrown
  away rather than believed, and three deliberate sabotages of the new code
  were each caught by a named check.
* **Nothing is owed to him.** No permission was needed and none was refused.

## 8. The re-receipt on 283's union (2026-10-29, gx10-1's 294 re-receipt agent)

Parts 1-7 are left exactly as they were read. Part 6's receipt was VOID the
moment 283 landed -- "a merge or rebase after a receipt that brings code voids
it" -- so this part is a second receipt, not a re-reading of the first.

### 8.1 The rebase, and the span after it

`b294/wt` was based on `b326367e6`; origin/main is `a1ab35371` (283's record,
read off origin with `git ls-remote` in the same call as this sentence). Rebased
with no conflict: `05dfce2a9` (code, was `c2189fefc`) and `03cdd2e34` (this
file, was `aac477be7`). The two code commits are byte-identical in content --
283's span touched `Makefile`, `tools/four_gates.sh`, `tools/push_gate.sh`,
`tools/window_receipt.sh` and 100 other paths, and not one of 294's three.

The classifier re-run on the NEW base, its reason line verbatim:

    mode: LIGHT
    reason: LIGHT: no perception path, no replay-marked test, no shared test
            infrastructure, and nothing collected only by test-overlay
    span: 3 path(s) (a1ab35371..HEAD)

Three paths: `tools/quiet_gate.py`, `tests/test_quiet_gate.py`, this file. The
same verdict as part 1's, on a base where `tools/window_receipt.sh` and
`tools/four_gates.sh` have both changed -- which matters, because both are in
`SHARED_INFRA` and a span that TOUCHED them would be FULL. 294 does not touch
them; it inherits them.

### 8.2 What 283 changed about this receipt, asserted from the receipt's own output

283 step 5 is the fix to part 6.4's finding, so the one thing this receipt has
to establish beyond green is that LIGHT now runs NO REPLAY ARM -- confirmed
below from gates294b's own lines, never from 283's record.

### 8.3 gates294b, read from its own verdict file

`tools/arm_watcher.sh --task 294 --unit gates294b --ceiling 1700 --log
/home/ryan/bench-archive/294/gates294b.log -- tools/window_receipt.sh
/home/ryan/b294/wt /home/ryan/bench-archive/294 90`, armed 12:47:41Z after
`tools/push_gate.sh --prepare` (its own call, exit 0) and after `make precheck`
GREEN at 12:46:17Z (lint 0; 4 files selected, 194 collected, pytest 0). Read
from `/home/ryan/bench-archive/294/gates/receipt.txt`, 5,892 bytes, the
smallest file in the output directory that carries a verdict.

```
mode: LIGHT      span: 3 path(s) (origin/main..HEAD)
TREE 4f5a0a15c10b27668124f7e6a10e46233881be80  HEAD e16671c13dff3839a18e0e0fa3ec757f48e00434
dirty-lines-before 0                           dirty-lines-after 0
infra CLEAR: 6 file(s) over 6 prefix(es); none is behind origin/main
import-site: 4 of 4 resolved inside /home/ryan/b294/wt, 4 expected
GATE lint exit 0  2026-10-29T12:47:48Z -> 2026-10-29T12:47:53Z
GATE test exit 2  2026-10-29T12:47:53Z -> 2026-10-29T12:59:16Z
  1 failed, 10801 passed, 16 skipped, 17 deselected, 1 xfailed in 681.01s
  per-file tests/test_quiet_gate.py: 118 passed in 9.66s
RECEIPT end 2026-10-29T12:59:26Z sum-of-exits 2 over 2 gates: lint 0 test 2
```

**RED. sum-of-exits 2.** Nothing was pushed; the window was RELEASED at
12:59:26Z (`refs/push-take/receipt-gx10-1-1793279881` gone from origin, read at
13:00:46Z) and origin/main is still `a1ab35371`. Skip set: 16 skipped plus the
`module-skips` line's 34 tests UNCOLLECTED in `tests/rules/test_perception_sev.py`
(column-0 `importorskip("cv2")`, run by `make test-overlay`); no gate was
skipped. NVRM: `nvrm-in-window 0` over an in-window denominator of 0 kernel
lines, with the `since-mechanism-check` control reading 1,738 lines since boot
by the same `--since` form -- so the zero is a reading. `gpu 4 %, 12.52 W`, no
outage taken, Tier A served throughout.

### 8.4 THE ONE FAILURE IS 283's OWN TEST OF 283's OWN KNOB, AND THE MECHANISM IS MEASURED

`tests/test_four_gates.py:5404`,
`test_THE_MAKEFILE_IS_WHAT_DROPS_THE_SECOND_INVOCATION_and_only_the_second`.
Not in this span -- the span is `tools/quiet_gate.py`,
`tests/test_quiet_gate.py` and this file, and `tests/test_four_gates.py` and the
`Makefile` both arrived with 283 at `78e89fbb`. Its assertion:

```
>   assert default[1].endswith("-m replay"), default
E   AssertionError: ['run pytest -q -rs -m not replay and not live',
E                    'run pytest -q -m replay --collect-only']
```

The arm runs `make -C REPO test UV=<recording stub>` with **no** `REPLAY_GATE`
and expects the Makefile's `REPLAY_GATE ?= 1` default, i.e. the replay
invocation. It got the collect-only branch. **Cause, driven both ways rather
than reasoned:** `four_gates.sh`'s LIGHT branch runs `make test REPLAY_GATE=0`,
and GNU make puts a command-line override into the RECIPE'S ENVIRONMENT, so
pytest -- a grandchild of that `make` -- carries `REPLAY_GATE=0`, and the nested
`make`'s `?=` therefore never sets 1.

| arm | run | result |
|---|---|---|
| `REPLAY_GATE` absent from the environment | the one test, 13:00Z | **1 passed** |
| `REPLAY_GATE=0` in the environment | the one test, same call | **1 failed**, identically |
| `make -f` 3-line probe, `show REPLAY_GATE=0` | `recipe sees 0; environ carries: 1` | the export is real |
| the same probe with no override | `recipe sees 1; environ carries: 0` | the control |

So the test asserts the Makefile's default and MEASURES ITS CALLER'S
ENVIRONMENT. It passed in 283's own receipt because that receipt was FULL, where
`MAKE_VARS` is empty and nothing exports the knob; **this is the first LIGHT
receipt taken since 283 landed, which is the exact condition 283 created**, and
it reds every LIGHT receipt on this box until it is fixed. The fix is not this
task's: it is one path in another brief's landing (the arm has to clear
`REPLAY_GATE` from the child's environment, or assert the default by reading the
recipe rather than by running it), and this worker does not edit another
landing's test on its own judgement.

### 8.5 DID LIGHT RUN A REPLAY ARM? Read from this receipt's own output, not from 283's record

Three readings, and the third is the decisive one:

* **ONE pytest summary line in the gate log, where the red1 receipt had TWO.**
  `grep -cE ', [0-9]+ warnings in [0-9.]+s'` over `gates/test.log` is 1.
* **`make: *** [Makefile:131: test] Error 1`.** Line 131 is the FIRST pytest
  (`-m "not replay and not live"`); the replay branch is `Makefile:132-142` and
  make aborted before it. So on this run the replay invocation was never
  reached, and the receipt's own `replay-set UNREAD` line -- "THIS IS NOT A ZERO
  AND NOT A CLEAN OMISSION ... the omission is unmeasured" -- is the correct
  reading of that, not a broken instrument.
* **THE RED ITSELF IS THE PROOF THAT `REPLAY_GATE=0` REACHED THE GATE'S `make`.**
  8.4's arms show that test can only fail with the knob in its environment, and
  the only writer of that environment is `four_gates.sh`'s LIGHT branch. A green
  receipt would have had to be read for the omission line; a red one carries the
  stronger evidence by accident.

A clean LIGHT omission line with its count is still OWED: it has never been
printed on this box, because the first LIGHT receipt after 283 did not get that
far.

### 8.6 A SECOND STALE CITATION THIS SPAN CREATES, found by looking for it

`brain/src/brain/row_keys.py:3523` cites `tools/quiet_gate.py:599` for
`RYAN_SOURCES`. That was right at `a1ab35371`; 294 adds 179 lines above it
(2,006 -> 2,185) and `RYAN_SOURCES` is now `tools/quiet_gate.py:642`. Nothing
breaks -- the two spellings are pinned by
`tests/rules/test_inner_life.py::test_his_sources_agree_with_the_quiet_gate`,
which reads the symbol and not the line -- so this is a citation repair, owed
and not taken here: it is a `brain/` path, and adding it would have changed the
span under receipt. The cure CLAUDE.md already names is to cite the SYMBOL.

### 8.7 State at hand-back, and one recorded deviation

Nothing is on origin: origin/main `a1ab3537160fe4125416068514cdca17efd8216e`,
no `refs/push-take/*`, read at 13:00:46Z. The three commits are local on
`/home/ryan/b294/wt` (`05dfce2a9`, `03cdd2e34`, `e16671c13` plus this record).
294 is NOT in force: it needs no restart when it lands -- nothing under
`brain/`, `perception/`, `mind/` or `body/` imports `tools/quiet_gate.py` (the
only importers are `tools/census.py` and three test files; the dependency runs
the other way, the gate importing `brain.gateway_voice.answering`) -- so a
`git pull` in the live tree publishes it, and the live tree is already at
`a1ab35371` with a clean `git status`.

DEVIATION, recorded rather than quietly taken: this file is 496+ lines against
the 300-line budget. Parts 1-7 were written before that budget line and a
worker rewriting another agent's dated record to hit a line count is the worse
fault; part 8 is kept to the figures and the two findings, and the raw material
is under `bench/294/`.

## SUPERSEDED 2026-10-29 13:34Z (planning session): part 8.4's citation `tests/test_four_gates.py:5404` was right at 5341f991; brief 298's landing (5190a9d4, on origin 8b3fd434) moved the same assertion to line 5422 and cured the red it names by scrubbing `REPLAY_GATE` and `MAKEFLAGS` before the nested make (results 298 parts 1 and 7). The symbol is `test_THE_MAKEFILE_IS_WHAT_DROPS_THE_SECOND_INVOCATION_and_only_the_second`.
