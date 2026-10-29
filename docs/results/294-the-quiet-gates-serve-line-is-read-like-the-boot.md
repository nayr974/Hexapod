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

## 6. The gates, and what they ran

Filled in at the receipt; see section 6.1.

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
