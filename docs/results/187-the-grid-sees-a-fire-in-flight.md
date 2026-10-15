# Results 187: the job grid sees a fire already in flight

Box: gx10-2. Brief: `docs/tasks/187-the-grid-sees-a-fire-in-flight.md`
(planning session, 2026-10-15, **Serves: none**). Worker: gx10-2.
Started 2026-10-15T15:4xZ on origin at `1582c84c`.

**No row of `personality.md` moved and none should.** This is the receipt and
publish procedure, not the robot's behaviour: `tools/job_grid.py` is an
operational tool that no unit imports and no faculty consults, and the brief
says `Serves: none` for that reason. The document is named here because
results 176+ must address it, and the honest answer is that the robot behaves
identically before and after this change. What changes is whether a receipt is
allowed to take an outage on top of a model call that is already running.

## 1. The defect, in one sentence

`job_grid.py` answered "is a fire COMING" and was read as "is it safe to stop
the engine", and those two answers differ for exactly as long as a long span is
running. `next_fire` is the first fire strictly after `now` (`:431-432` as the
brief cites it) and each span's end was computed from that next fire alone, so
a span that had already begun was in no list at all.

## 2. The before table, measured in this hour

Re-derived rather than quoted from results 186 section 7b, by reverse-applying
`model_fires` to its pre-187 body and driving the real CLI against the real
`jobs.yaml`. The harness asserted the file's bytes AND `git diff` on the path
came back identical to the dirty baseline it started from (187 is uncommitted
work, so a `git diff --quiet` post-condition would have reported "it did not
come back clean" on a tree that was perfectly restored -- CLAUDE.md, the
post-condition-names-its-comparison-state rule).

The nightly fires at 08:45:00Z and its span ends at 11:55:00Z. `--window-minutes 2`:

| `--at` | BEFORE rc | BEFORE verdict | AFTER rc | AFTER verdict |
|---|---|---|---|---|
| 08:30:00Z | 95 | REFUSED, the nightly *fires* at 08:45Z | 95 | unchanged (the coming-fire half always worked) |
| 08:45:00Z | 95 | REFUSED, by the 60 s grace and nothing else | 95 | REFUSED, `IN FLIGHT`, named |
| 08:50:00Z | **0** | **CLEAR** | 95 | REFUSED, `IN FLIGHT`, named |
| 11:50:00Z | **0** | **CLEAR** (five minutes before the nightly ENDS) | 95 | REFUSED, `IN FLIGHT`, named |
| 11:54:59Z | **0** | **CLEAR** (one second before it ends) | 95 | REFUSED, `IN FLIGHT`, named |
| 12:00:00Z | 0 | CLEAR | 0 | CLEAR, and no `IN FLIGHT` line at all |

**The 08:50Z arm is shown red first**, as the brief asks: that reading is the
whole subject, and a results file that led with the repair would be describing
a tool nobody had a reason to change.

### 2a. The interval, exactly: 3 h 09 m, and the record has been saying 3 h 10 m

Driven minute by minute over the 195 minutes from the fire, against the
pre-187 code:

```
BEFORE 187, inside the nightly's 08:45Z-11:55Z span, a 2-min window read CLEAR at
  160 of 195 sampled minutes
  first  2026-10-15T08:46:00Z
  last   2026-10-15T11:59:00Z
  the blind interval is [08:46Z, 11:55Z) = 189 minutes = 3 h 9 m
  and the 60 s grace covered 60 s of it
```

Two corrections to what I and CLAUDE.md have both been writing:

* **The hole was 189 minutes, not 190.** `model_fires(after=now - 1 minute)`
  bought exactly 60 seconds of it -- the first minute of the span and no more,
  because `next_fire` truncates `after` to the wall minute before stepping.
  That grace was a constant guessed against spans of up to 11,400 s, and it
  closed 0.5 percent of the interval it was next to. It is gone: `prev_fire`'s
  at-or-before is the honest form of the same intent, and the 08:45:00Z row
  above is the one reading the grace and the fix agree on.
* **35 of the 195 minutes refused anyway, and not for the nightly.** The
  briefing's 10:17Z fire and the 04:00 boundary's 11:00Z fire each pull a
  17-minute window of refusals around themselves. So the tool was not silent
  for three hours; it was silent about the one job whose span was long enough
  to matter, while refusing correctly for two whose spans were minutes. That is
  worse than plain silence, because a reader watching it refuse at 10:20Z had
  every reason to believe it was watching.

### 2b. The decomposition: across the 189 minutes, the nightly is never named

gx10-1 drove the same 195 samples against its own live pre-187 copy and asked
the question I had not: **which job does each refusal NAME?** Re-derived here
on gx10-2 against a scratchpad copy of the pre-187 body (not by reverse-
applying the tree's own file, which was under a live receipt asserting
`dirty-lines-before 0`), and it reproduces figure for figure:

```
195 samples from 2026-10-15T08:45:00Z: 160 CLEAR, 35 REFUSED
the refusals, by the job each one NAMES:
  briefing_fetch   17
  boundary_0400    17
  nightly_window    1      <- 08:45:00Z, the one minute the grace bought
inside the span proper [08:46Z, 11:55Z), 189 minutes:
  155 CLEAR, 34 REFUSED, and the nightly is named 0 times
  by job: {'briefing_fetch': 17, 'boundary_0400': 17}
```

**Across the whole interval the nightly is actually running, the grid never
once names it.** It refuses 34 times, always for a different job, and reads
CLEAR for the other 155. Section 2a called that worse than plain silence; this
is why the judgement is unnecessary -- the refusals are not merely
uninformative, they are positively misleading about which job is being
watched. A reader who saw `REFUSED -- briefing_fetch` at 10:20Z would conclude
the tool was tracking work in flight, and the one job in flight was the only
one it could not see.

gx10-1's reading of how it survived review, adopted: **the behaviour looks
correct from any single observation.** Refuse, refuse, clear, refuse reads as a
tool making distinctions. No sampled stamp can tell a grid that watches
everything from one blind to the longest span in it; only a question about an
INTERVAL can. That is the argument for
`test_THE_WHOLE_BLIND_INTERVAL_IS_CLOSED_minute_by_minute` being 190 readings
and not three, and it is a better argument than the one I wrote beside the arm.

And the cliff is confirmed from both boxes to the minute: `--at 08:45:00Z` rc
95, `--at 08:46:00Z` rc 0. Nobody sampling at five- or ten-minute spacing finds
that edge.

## 3. The fix

`tools/job_grid.py`:

* **`prev_fire(cron, at_or_before, zone)`** -- `next_fire`'s mirror. The last
  fire AT OR BEFORE the instant, walking back a minute at a time in the
  scheduler's zone, returning `None` when nothing is found inside `SEARCH_DAYS`.
* **`Fire.in_flight: bool`** -- true when `at <= now < until`.
* **`model_fires(jobs, *, now, zone)`** -- the argument is `now`, not the old
  `after`. Up to two entries per job: the previous fire when its span has not
  ended, and the next one. A previous fire whose span is over is **not** listed:
  it cannot clash with any window starting at `now`, and a line that always
  appears teaches a reader to skip it.
* **`earliest_clean_start`** -- unchanged in shape, but its walk now sees
  in-flight spans, so the instant it offers is the span's end (brief step 1).
  At a candidate equal to that end, `until > candidate` is false and the fire
  has stopped clashing, so the walk terminates instead of proposing the same
  instant for ever.
* **the refusal** -- past tense for a fire that has started, present for one
  that has not, because the two ask different things of the caller (wait for
  this to finish; do not start now). The in-flight one leads when both exist.

`tools/four_gates.sh`: the `--force-window` header line carries the in-flight
job (brief step 3). The coming fire was already legible in the grid's own
REFUSED line; an in-flight one had no line until this task, so it is lifted
onto the forced line too, by `sed -n 's/^grid: IN FLIGHT -- //p'` over the
captured grid output. Nothing reads an exit through that pipe.

### 3a. Two decisions that were mine as the owner

**`prev_fire` considers only the LAST fire.** No job in this grid fires again
inside its own span (the briefing is 480 s every 3 h, the nightly 11,400 s a
day), so an earlier fire cannot still be running when a later one has started,
and a list would be a generality nothing exercises. Written into the
docstring, with the note that a self-overlapping job would need one and that
the runtime table's test is what reds the day somebody adds it.

**The asymmetry between the two silences is deliberate.** An absent PREVIOUS
fire answers `None` and the caller reads it as "nothing is running"; an absent
NEXT fire raises `UnreadableGrid` and refuses. They are not inconsistent: a
previous fire that does not exist genuinely means no span can be in flight,
while a next fire that cannot be found means the tool could not see far enough,
which is the convincing-zero direction and so is a refusal. Pinned by
`test_PREV_FIRE_RETURNS_NONE_rather_than_inventing_one`, which drives both
directions in one arm so the asymmetry is written down where it lives.

## 4. The tests

**Eleven** new arms in `tests/test_job_grid.py` (47 in the file, was 36) and
three in `tests/test_four_gates.py`: **fourteen**, reconciled per file against
the receipt's totals in section 6. The first draft of this paragraph said
"twelve" and "15", and both were wrong -- see section 6a.

The three the brief names, plus the two edges it does not:

* `test_FIVE_MINUTES_INTO_THE_NIGHTLY_IS_REFUSED_AND_WAS_CLEAR_BEFORE_187`
* `test_FIVE_MINUTES_BEFORE_THE_NIGHTLY_ENDS_IS_REFUSED_TOO`
* `test_THE_0830Z_ARM_IS_REFUSED_BY_THE_COMING_FIRE_and_says_so` -- the control,
  asserting the ABSENCE of an in-flight line, because both stamps refuse and
  only the wording tells a reader which thing to wait for
* `test_1200Z_IS_CLEAR_WITH_NO_IN_FLIGHT_LINE_at_all`
* `test_NOW_EXACTLY_AT_A_FIRE_IS_COUNTED_ONCE_AND_BY_THE_IN_FLIGHT_HALF` --
  08:44:59Z, 08:45:00Z and 08:45:01Z. The interesting failure at that boundary
  is not a wrong verdict but a double count or a one-minute gap, so the arm
  counts the nightly's listing lines: one before the fire, exactly two at and
  after it (today in flight, tomorrow to come).
* `test_A_SPAN_THAT_CROSSES_MIDNIGHT_IN_THE_ZONE_IS_STILL_IN_FLIGHT` -- driven
  against a planted `50 23 * * *` job with a 3600 s span, because no job in the
  real grid crosses local midnight and the alternative was not driving it.

And four that are about the instrument rather than the grid:

* `test_THE_SPANS_END_IS_THE_FIRST_CLEAN_INSTANT_to_the_second` -- 11:54:59Z
  refuses and 11:55:00Z clears. An off-by-one here would make the tool's own
  advice refuse when taken.
* `test_PREV_FIRE_SKIPS_A_NONEXISTENT_WALL_MINUTE_WALKING_BACKWARDS` -- the
  2026-03-08 gap, with an ordinary day as the control so the arm is a skip and
  not a tool that always walks back a day.
* `test_THE_IN_FLIGHT_LINE_IS_MACHINE_READABLE_for_the_receipts_force_header`
  -- the prefix is a contract between two files, pinned at the writer as well
  as the reader, because a prefix pinned only at the reader is pinned nowhere.
* `test_THE_WHOLE_BLIND_INTERVAL_IS_CLOSED_minute_by_minute` -- 190 readings,
  not three. The defect was an interval, and three stamps pass on a fix that
  closes only the ends.

In `tests/test_four_gates.py`: the forced header names the in-flight job; a
force with nothing in flight adds no dangling empty clause (`${IN_FLIGHT:+...}`
and not a bare interpolation, because a header that prints an empty list reads
as an empty answer); and the end-to-end refusal, where `make` is stubbed and
asserted **not called** on the stub's own record. That last assertion is there
because of 180's crossing: a receipt test whose success path can start real
work launched the whole suite from inside the suite, twice.

### 4a. Both halves driven to fail

Per CLAUDE.md -- a fix's test reproduces the defect on the pre-fix code, not
only kills a mutant of the fix.

**Reverse-applying `model_fires` to its pre-187 body:** 9 of the 14 new arms go
red.

```
  RED test_A_FORCED_WINDOW_NAMES_THE_IN_FLIGHT_JOB_IT_IS_ABOUT_TO_KILL
  RED test_A_SPAN_THAT_CROSSES_MIDNIGHT_IN_THE_ZONE_IS_STILL_IN_FLIGHT
  RED test_FIVE_MINUTES_BEFORE_THE_NIGHTLY_ENDS_IS_REFUSED_TOO
  RED test_FIVE_MINUTES_INTO_THE_NIGHTLY_IS_REFUSED_AND_WAS_CLEAR_BEFORE_187
  RED test_NOW_EXACTLY_AT_A_FIRE_IS_COUNTED_ONCE_AND_BY_THE_IN_FLIGHT_HALF
  RED test_THE_IN_FLIGHT_LINE_IS_MACHINE_READABLE_for_the_receipts_force_header
  RED test_THE_RECEIPT_REFUSES_INSIDE_A_RUNNING_CALL_before_any_gate_runs
  RED test_THE_SPANS_END_IS_THE_FIRST_CLEAN_INSTANT_to_the_second
  RED test_THE_WHOLE_BLIND_INTERVAL_IS_CLOSED_minute_by_minute
```

The five that stay green are the controls, and that is the right answer for
each of them: the 08:30Z coming-fire arm and the 12:00Z clear arm describe behaviour
187 did not change, the forced-header-with-nothing-in-flight arm likewise, and
the two `prev_fire` unit arms test a function the reversion left in place.

**So the `prev_fire` arms got their own mutant**, and the anchor's count was
asserted 1 before it was written (the line appears in BOTH guards, so a blind
replace would have mutated `next_fire` and scored a hole that is another
function's -- task 134's rule). Dropping prev_fire's UTC round trip, which is
precisely the fault 180 found in `next_fire`:

```
  RED test_PREV_FIRE_SKIPS_A_NONEXISTENT_WALL_MINUTE_WALKING_BACKWARDS
```

A guard that is correct forwards is not thereby correct backwards, and nothing
but driving it at the transition settles it.

## 5. One test of mine was wrong in a way worth recording

`test_NOW_EXACTLY_AT_A_FIRE...` counts the nightly's listing lines, and the
first version filtered them with `"nightly_window" in row and ("IN FLIGHT" in
row or "model fire" in row)`. That also matches the REFUSED line, whose wording
carries both -- and it matched on two of the three stamps and not the third, so
the counts came out 1, 3, 3 and the arm read as a double count that was not
there. A test that counts lines states the shape of the line it counts; the
filter is now the two listing prefixes exactly, and the reason is in the test's
own comment so nobody loosens it back.

## 6. The receipt

`gates187`, a transient `systemd-run --user` unit with an absolute path and
`WorkingDirectory`, its first log line read before it was called started, and
its cgroup (`app.slice/gates187.service`) compared with the launching shell's
(a `vte-spawn` scope) rather than inferred from a parent pid.

```
RECEIPT start 2026-10-15T15:51:18Z
HEAD 0c95395ca7c8c6d4bc73f76cd4953f340455de93
TREE 9e78c79199bb51ce95e734a71f249e03080130eb
dirty-lines-before 0
grid: REFUSED -- briefing_fetch fires at 2026-10-15T16:17:00Z and its model call
  can be in flight to 2026-10-15T16:25:00Z, inside this receipt's window;
  earliest clean start 2026-10-15T16:25:00Z
grid: verdict NOTED (grid exit 95, no engine outage declared -- the fire above
  is not this receipt's to kill)
GATE lint          exit 0  15:51:18Z -> 15:51:22Z
GATE test          exit 0  15:51:22Z -> 15:59:47Z   8769 passed, 24 skipped, 2 deselected, 1 xfailed
GATE test-overlay  exit 0  15:59:47Z -> 16:00:15Z
GATE test-orders   exit 0  16:00:15Z -> 16:25:32Z   8769 passed x 3 orders
GATE test-clock    exit 0  16:25:32Z -> 16:50:52Z   the 5 known artefacts and nothing else, at +30/+180/+400
dirty-lines-after 0
nvrm-in-window 0  (2 kernel lines in-window, 1612 since boot by the same --since
  mechanism, so the bound works and the window really was quiet)
RECEIPT end 2026-10-15T16:50:52Z sum-of-exits 0 over 5 gates:
  lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0
```

Twelve census lines, one before and one after each gate, none with `foreign`
non-zero. Five `anchored-FAILED 0 anchored-ERROR 0` verdicts, which is the
instrument for `test` and `test-orders`; the clock gate's instrument is its own
`--check` line, not an anchored count, because its expected state is five
failures and not zero.

**The grid read NOTED and not CLEAR, and that is this tool working on its own
receipt.** The briefing fires at 16:17Z inside the 85-minute window; gx10-2
declares no engine outage, so that fire is not this receipt's to kill, and the
clash is recorded rather than acted on. Note that the receipt ran straight
through 16:17Z-16:25Z, which is correct here and would not be on gx10-1.

### 6a. The count, reconciled per file -- which caught two wrong numbers of mine

8,755 at `gates186` to 8,769 here is +14. A net that matches is not a
reconciliation (CLAUDE.md: a net is the shape that hides two errors), so the
two changed files were collected at this commit and at its parent, with the old
versions checked in place and asserted byte-identical afterwards:

```
tests/test_job_grid.py    36 -> 47   (+11)
tests/test_four_gates.py  70 -> 73   (+3)
sum of per-file deltas:   +14        receipt totals: 8755 -> 8769  (+14)
```

The net was right and **two numbers in section 4 were wrong**: this file said
"twelve new arms" where eleven landed, and "9 of the 15" where the total is
fourteen and the controls are five, not six. Both followed from counting what I
meant to write rather than what the collector found, and the per-file read is
the only thing that could have caught them, since the total agreed either way.

The counting instrument was itself wrong first: `pytest --collect-only -q`
reads **zero** here, because `pyproject.toml:55` already sets `-q` in `addopts`
and a second one makes it `-qq`, which suppresses the summary line. That is
gx10-2's own fault from 2026-10-14 arriving again by the same route -- the
flags the operator chose removing the evidence the operator then read -- and it
printed `0` for both the before and the after, a zero denominator on both sides
that would have reconciled to a tidy `+0`.

## 7. What is not in scope

No publish: `job_grid.py` and `four_gates.sh` are tools, no unit imports them,
and nothing restarts. The receipt is announced to gx10-1 per run with its tree
and due time, which is the rule written against myself after `gates183b`.
