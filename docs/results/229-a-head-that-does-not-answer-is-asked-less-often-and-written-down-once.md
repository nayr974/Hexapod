# 229: a head that does not answer is asked less often, and written down once

Box: gx10-1. Brief: `docs/tasks/229-a-head-that-does-not-answer-is-asked-less-often-and-written-down-once.md`.
Serves `docs/architecture/personality.md` section 2.1 (the room model's camera
leg and its honesty about absence).

**Audit row moved by this push: 3.1 only** (227's focus inputs, in the same
commit; results 227 section 14). **This file moved no audit row of its own, and
that is deliberate:** section 2.1's row moves with **230**, gx10-2's, the room
block's blind clause — see section 12, which carries 229's annotation for that
move and the reason the row is moved once rather than twice. The 2.1 row in this
push is byte-identical to `origin/main`'s.

On origin at `45ca4ab8` (receipted tree `6de3e9e5`, no rebase), live from the
ordered restart of 2026-10-19 06:11Z, landed in the same push as 227.

**PROVENANCE IS MARKED ON EVERY FIGURE** — *measured here* (gx10-1's own read of
the live store or the live surface, in this session), *agent-measured* (gx10-1's
build agent, read back here), *relayed* (gx10-2 or the planning session, not
re-measured here).

**THE HEADLINE IS THE BEFORE/AFTER, AND IT IS ONLY A READING BECAUSE IT CARRIES A
CONTROL.** Section 6 is that control and is not an appendix: without it the
measurement is unfalsifiable, because a perception that comes up with no store
socket prints exactly the same zero as a working backoff.

---

## 1. Step 0: the premises, and a constraint the brief does not state

**Measured here 2026-10-19 02:1xZ.** Both of brief 229's citations resolve
exactly:

* `ingest_head.py:660` is `self._swallowed(SWALLOWED_SITE_HEAD_FETCH, exc)`, the
  swallow write inside the fetch's `except Exception` ("a failed pull is a
  result");
* `:1464` is `result = self._fetcher.fetch()`, inside `HeadIngest.poll()`.

**STEP 0's OPEN PREMISE — "whether the pull loop has any pacing today" —
ANSWERED: YES.** `tick.py:1259-1271` is a paced loop: `self.tick()`,
`next_at += period`, an overrun counter with catch-up, then
`self._sleep(max(0.0, next_at - self._clock()))`. Live config from the
21:53:03Z startup line: `pull_hz 14.0`, `max_pull_hz 15.0`. So the refused
phase's measured 13.08 fetches a second IS the 14 Hz tick running clean, and the
absent phase's 0.39 a second is the tick **overrunning on a blocking timeout**.

### 1.1 THE CONSTRAINT THE BRIEF DOES NOT STATE, and an agent could have got it wrong

`HeadIngest.poll()` is called from `tick.py:886`, **INSIDE the single-threaded
tick** that also runs pose, detect, identify, assign, update, objects, gist,
sev, room, gaze, faces_feed and snapshot — twelve stages, read off the live
startup line. So the backoff MUST be implemented as **"skip this tick's
fetch"**, a decision taken BEFORE the fetch is attempted, and NEVER as a sleep
or a longer timeout inside the fetch, which would stall all eleven other stages
behind a dead camera.

Brief 229 step 1 says the failed fetch "schedules the next attempt", which
permits either reading. The agent's brief named the skip form explicitly, and
`test_the_backoff_is_a_skipped_tick_and_the_other_stages_keep_ticking` asserts
the STAGE was called on every tick while the fetcher attempted a small fraction
of them — the arm for a constraint no line of the brief contains.

**This is also why the absent phase was already self-limiting at 24 rows a
minute: the blocking timeout paced it by accident.** The refused phase has no
such brake, which is the 785 a minute, and is the case the backoff is really
for. **The backoff's second and larger prize is the TICK RATE, not the row
count** — section 5 measures it at 19.5×.

### 1.2 A census fault of gx10-1's, dated in place

**2026-10-19 00:5xZ.** The first census of the site read
`json_extract(json,'$.event')='ingest_head.fetch'` and returned a confident
**0**. `ingest_head.fetch` is the `$.site` value; the `$.event` is
`swallowed_exception`. The query every count in this file is taken with:

```sql
SELECT ... FROM ledger
WHERE json_extract(json,'$.event') = 'swallowed_exception'
  AND json_extract(json,'$.site')  = 'ingest_head.fetch'
```

---

## 2. The baseline

**Measured here 2026-10-19 00:5xZ, live store, read-only.** Ryan switched the Pi
off by hand with perception running. Two read-only probes: `curl` exit 7, no
connect. **The shutdown is DATED BY THE ROWS**, not by his message:
**2026-10-19T00:52:59.550Z**, the first `ConnectionResetError` — the transition
itself.

| phase | rows | span | rate |
|---|---|---|---|
| refused (Pi OS up, app down) | 626 `ConnectionRefusedError` | 47.855 s | 13.08/s = **785/min** |
| absent (Pi powered off) | 52 `TimeoutError` + `OSError` | 132.430 s | 0.39/s = **24/min** |

So brief 229's 2026-10-18 figures (759.7 and 23.75 a minute) **reproduce**. Two
TRANSITIONS total, so step 2's one-row-per-transition rule would have written
**2 rows where the live code wrote 678**.

All-time at this one site: **38,969 rows** since 2026-10-01T22:52:34Z —
`ConnectionRefusedError` 37,072, `TimeoutError` 1,516, `OSError` 372,
`ConnectionResetError` 9.

**The two classes arrive as a SEQUENCE**, not as alternatives: refused while the
Pi's OS is up with its app down, then timeout once it is powered off. That is
why brief 229 was amended 2026-10-19 01:02Z to permit two ceilings, and section
3.2 is the reason named.

Perception was then STOPPED by ruling while the Pi was off:
`perception.service` stopped **00:56:03.340Z** (exit 0, cgroup gone). Rows at or
after the stop: **0**. All perception-sourced rows since: **0**, against 650 in
the prior 180 s — the non-zero control for that zero. Last row 00:56:02.978Z.
The brain was untouched, active, `/health` 200.

---

## 3. Step 1: the fetch backs off

### 3.1 The schedule

| constant | value | reason |
|---|---|---|
| `HEAD_BACKOFF_FLOOR_S` | 0.25 | roughly three pull periods at 14.0 Hz (71.4 ms), so a single refused fetch during an app restart costs almost nothing |
| `HEAD_BACKOFF_FACTOR` | 2.0 | doubling, named rather than written as a literal in the arithmetic |
| `HEAD_BACKOFF_CEILING_REFUSED_S` | 10.0 | something ANSWERED and said no, so the OS is up, the attempt cost no timeout, and the app can be back in seconds |
| `HEAD_BACKOFF_CEILING_UNREACHABLE_S` | 30.0 | every unreachable failure costs a full `timeout_s` 3.0 s **of the tick**; a powered-off Pi comes back in minutes. At 30 s the stall is 3 s in every 30 — a tenth of the tick's time rather than all of it |
| `SKIPPED` | `"skipped"` | a FIFTH `FetchResult.kind`, not a reuse of `ERROR` |

`SKIPPED` is a new kind on purpose: `ERROR` means "an attempt was made and
failed" to `CameraHealth._consecutive`, `WindowCounters.frames_errors` and the
fetch stage's timing alike, and **a non-attempt counted as a failure is a
counter changing meaning under its own name**.
`test_a_skipped_tick_does_not_make_a_dead_camera_read_healthy` is the arm for
the other direction: if `SKIPPED` fell through to `CameraHealth.observe`'s
`else` branch — which is `UNCHANGED`'s and CLEARS the error — the fix would have
manufactured a free zero, a dead camera reading healthy.

### 3.2 Two ceilings, and `OSError` at 19.1% is why the classifier is total

`fetch_failure_class` names **one** type and defaults everything else:
`ConnectionRefusedError` is `refused`; `TimeoutError`, a bare `OSError` (no
route), `ConnectionResetError` and anything not yet seen are `unreachable`.

**THE MEASURED GROUND FOR REFUSING A TWO-TYPE MAP.** Across the before-half's
3,525 rows (section 5), `OSError` is **675 rows, 19.1%** — not a rounding error
in a long tail, a fifth of the population. All-time, four types have reached
this site (37,072 / 1,516 / 372 / 9) and **every one is an `OSError` subclass**,
read from the interpreter rather than from memory
(`test_the_failure_classifier_is_total_and_names_one_type` asserts the subclass
relation). A map over the four could have no way to be sure it was complete and
a fifth type would fall into a NULL bucket. **One named type and a default has
no bucket to fall into.**

A classifier keyed on `OSError` itself could not separate any of them, which is
the other half of the same reading.

---

## 4. Step 2: one row per transition, plus a counter

* **The OPEN row** — the first failure after a success — is the swallow row at
  `ingest_head.fetch`, carrying its class.
* **The CLOSING row** — the first success after failures — is
  `head_fetch_recovered`, carrying `fail_class`, `since` (the outage's start),
  `seconds` (its length), `attempts` and `skipped`. It is a **TAKE**
  (`take_recovery()`), so a double read cannot write it twice, and
  `HEAD_FETCH_RECOVERED_WRITES` is asserted equal to the writer's key set.
* **The counter** is `tick_summary.head_fetch`: `attempts`, `skipped`,
  `failures` (window counters) beside `backoff_s`, `fail_class`,
  `outage_since`, `outage_s` (gauges).

The gauges deliberately do NOT reset with the window: the outage is still
running and a reader of the next row must still see it.
`fail_class` is `None` and never `""`, because sqlite3's shell renders the two
identically and a reader filtering `IS NULL` would match nothing for ever.
`backoff_s` 0.0 is unambiguous because a backoff of zero is not a state the
schedule can be in — its smallest value is the floor.

`attempts + skipped == ticks` is **EXACT at the fetcher** (nothing in flight)
and **within one on the row**: `tick()` polls the head first and calls `_count`
last, with the summary written from `_publish` in between, so a row written
mid-tick has that tick's fetch counted and its tick not. **The arm asserts the
BOUND, not the equality, because the bound is what is true on both paths** — and
section 5 is that declaration predicting its own live reading.

---

## 5. Step 4: the before and after, with the Pi still off

### 5.1 BEFORE — one Pi-off episode on the no-backoff tree

**Measured here. 03:48:00Z → 06:10:56Z, 141.9 min.**

* **3,525 swallow rows = 24.83 a minute**
  — `TimeoutError` 2,702 (76.7%), `OSError` 675 (19.1%),
  `ConnectionRefusedError` 149 (4.2%);
* **ticks 24 per 62.5 s = 0.38 ticks a second**, against a configured
  `pull_hz` of **14.0**. The eleven other stages ran 24 times in a minute.

### 5.2 AFTER — the first full window on the new code, the Pi still off

**Measured here. 06:11:10Z → 06:12:10Z**, from the new child's own first row
(`tick_started` 06:11:10.337Z), never from the second the restart was ordered.

`tick_summary.head_fetch` read:

```
attempts 8   skipped 437   failures 8   backoff_s 30.0
fail_class 'unreachable'   outage_since '2026-10-19T06:11:13.343Z'
outage_s 57.007
```

* swallow rows at the site since the restart: **1** — the OPEN transition,
  `TimeoutError`;
* `head_fetch_recovered`: **0**. The close waits on his power-on, correctly;
* **ticks 444 per 60.013 s = 7.40 ticks a second.**

### 5.3 The three findings

**ROWS: 24.83 a minute → 1 for the whole outage.** Over the before-half's own
141.9 min that is **3,525 → 2** (one open, one close).

**TICK RATE: 0.38 → 7.40 ticks a second, 19.5×.** The eleven other stages go
from **24 to 444 runs a minute** — eleven innocent stages that were paying for
a dead head, and **the cost nobody was counting**. A stage that is not called
cannot age a track, which is caveat 8's own rule.

**`attempts + skipped = 445` against `ticks 444` — WITHIN ONE, exactly the bound
the repair declared** after the +400 red (section 7.2). The declaration
predicted its own live reading, which is the strongest form this measurement
takes: the invariant was written down before the window existed and the window
landed on it.

Two more readings off the same row:

* `backoff_s` reached its **30.0 s `unreachable` ceiling** — the two-ceiling
  amendment working on the class it was written for;
* `outage_since` **STABLE** at 06:11:13.343Z with `outage_s` 57.007 — the
  stamp-once fix observed live, not only in a fixture.

---

## 6. THE CONTROL, and without it none of section 5 is a reading

**Credit where it belongs: gx10-2 flagged this (relayed), and it is the clause
that makes the measurement falsifiable.**

**A perception that comes up with NO STORE SOCKET writes tick lines and ZERO
ledger rows — the same zero as a working backoff.** That is not hypothetical:
on 2026-10-17 it ran 12.5 minutes writing 1,619 tick lines and 0 rows, healthy
on every surface but the socket (CLAUDE.md, the brain-first restart rule). So
"1 swallow row" and "0 rows because nothing could write" are the same number.

**Both clauses passed, measured here in the same window:**

1. **A sibling writer on the same socket is NON-ZERO.** 12 perception-sourced
   ledger rows since the restart: `camera_fault` 7, `tick_summary` 1,
   `tick_started` 1, `swallowed_exception` 1, `sev_silent` 1,
   `objects.rehydrated` 1. So the socket answers and perception's writes land.
2. **`attempts` is CLIMBING on `tick_summary.head_fetch`** (8 in the first
   minute, failures 8). So the fetcher is TRYING rather than silent — which
   distinguishes "the backoff is pacing a real attempt sequence" from "the
   fetch path is dead".

The restart itself was taken in the ordered form for the same reason: brain
first, **the socket answered after 1.178 s on probe 2** (connect + get), then
perception; exit 0.

---

## 7. Three defects caught before they reached a night, each by an instrument

**Every one was found by an instrument rather than by care, which is why each
belongs in the record rather than in a commit message.**

### 7.1 The replay fetcher's counter was a TAKE, caught by the receipt

**gates227, RED, stopped by gx10-1 2026-10-19 02:49Z.** `test` exit 2,
anchored-FAILED 2:

```
FAILED test_perception_gate.py::test_the_recorded_sequences_carry_the_head_fetch_counter
       [34-c3-enter-dwell-leave-682] and [34-c3-one-person-370]
>  assert block[TICK_HEAD_ATTEMPTS] > 0, block
E  AssertionError: {'attempts': 0, 'skipped': 0, 'failures': 0, 'backoff_s': 0.0, ...}
```

**Settled from the code, not by weakening the arm.** `summary_row()` is a pure
read with TWO callers — `write_summary()` and the replay's report assembly
(`tick.py:2219`) — and `run()`'s `finally` reaches the first before the second.
The first cut of the counter **RESET inside `summary_row()`**, so the replay's
published report carried `attempts: 0, skipped: 0` over a run that attempted on
every one of its 370 and 682 ticks: **the row lying about the replay in exactly
the way its own declaration says it must not.**

**WHY NO UNIT ARM SAW IT, which is the part worth keeping.** Every other arm in
`test_perception_ingest.py` ticks for about 21 s against a 60 s
`SUMMARY_EVERY_S`, so `write_summary()` never runs in them and `summary_row()`
is called exactly once. They were green for a reason that does not generalise.
**229's replay arm, which runs the real loop to completion, is what caught
it** — and it caught it inside a receipt rather than before one, which is
gx10-1's fault and is section 7.4.

The repair is the reset moving to `reset_window_counts()`, called from
`write_summary()` alone, with `window_counts()` a pure read on BOTH fetchers;
`ReplayFetcher` gained the same three methods with TRUE values rather than
placeholders (it really does attempt on every tick, really never declines one,
really has no backoff), so a reader who finds `skipped` 0 and `backoff_s` 0.0 on
a replay row is reading a fact and not a hole.

A sibling of it was found by reading rather than by running, and is recorded
because the reading was cheap: `--replay` installs a DIFFERENT fetcher class,
and `head_fetch_snapshot()` asks its fetcher for three methods that
`tick.py:summary_row` puts on EVERY `tick_summary` — so without them a replay
raises `AttributeError` inside `summary_row()` on its first summary, **every
replay red, the gate included**. A construction-time guard refuses a fetcher
without the contract
(`test_a_fetcher_without_the_counter_contract_is_refused_at_construction`).

### 7.2 `2.0 ** streak` overflows, caught by this task's own reverse-apply

**It would have fired on the first night, and Ryan's Pi was off that night.**

The first cut was `min(FLOOR * FACTOR ** (streak - 1), ceiling)`. **`2.0 ** 1024`
raises `OverflowError`**, so a streak of 1,025 failed attempts kills the
expression. 1,024 attempts at the refused ceiling is **2.84 HOURS** of
continuous outage; at the unreachable ceiling **8.53 hours** — which is exactly
the shape of the episode this task exists for.

**AND IT WOULD NOT HAVE LOOKED LIKE A CAMERA FAULT. IT WOULD HAVE BEEN A DEAD
TICK.** `_note_failure` runs inside `fetch()`'s `except`, whose whole contract
is that the caller never sees the failure, so the raise escapes `fetch()` into
`poll()` and into `tick.py:886` — which sits **OUTSIDE** the `for stage in
self.stages` try/except — and takes the loop down. Perception would have stopped
ticking overnight **with the camera as the apparent cause**.

**The repair is the ARITHMETIC being total, not a `try` around it.** A guard
would swallow the next bug in the expression, and the reason a raise there is
fatal is precisely that the handler above it swallows everything.
`MAX_BACKOFF_STEPS` is DERIVED from the constants (the smallest number of
doublings that reaches the larger ceiling), and the arm asserts the clamp is
neither short nor further out than the constants say, plus `head_backoff_next`
not raising at streaks 1023, 1024, 1025, 100,000 and 10⁹.

**WHY NO OTHER ARM REACHED IT:** every other arm drives a BOUNDED window, and
with the backoff working the streak only grows once per ceiling. **Only the
reverse-apply, which removes the skip gate and so attempts on every tick,
reached a streak of that size — and it reached it in 0.2 s.**

### 7.3 `outage_since` was recomputed at read time, caught at +400 days only

**gates227b was red on `test-clock` at +400 and nowhere else** (section 8):
`test_the_counter_survives_a_summary_row_being_read_twice` read
`outage_since` as `2027-11-23T04:20:12.884Z` then `…885Z` across two reads of
one row, every other field identical. At +0, +30 and +180 both reads happened to
round together and the tree was green; the epoch's larger float magnitude at
+400 stopped the millisecond rounding landing the same way twice.
**A published instant that differs between two reads of one row is a lying row.**

**THE SHARPER FINDING, AND IT IS WHY THIS IS NOT A ONE-LINE FIX NOTE: THE OLD
INVARIANT SPECIFIED THE DEFECT.** The claim that pushed the first fix the wrong
way was "the start plus the elapsed equals now". That is not an invariant of
this row: `since` is a WALL instant and `seconds` a MONOTONIC duration. They
describe the same span and agree in production, where both clocks advance
together, and may disagree under an injected monotonic clock — **which is a
property of a test harness and not of the robot.** No reader adds them; the
row's own `ts` is what says when it was written. **Asserting "start + elapsed =
now" REQUIRES a read-time derivation, so the invariant mandated the bug.**

**The round trip is the lesson, so it is written down rather than quietly
settled.** The ISO stamp was first stored at the open; it was then REMOVED and
derived at read time (`_iso(time.time() - (now - since))`) to close the
two-clock-domain complaint; that derivation introduced the worse fault. The
repair stores both at the open — `_outage_since` in the monotonic domain for the
LENGTH, which must grow, and `_outage_since_ts` as a wall ISO instant for the
ROW, which must not move — and `TICK_HEAD_OUTAGE_S` beside it is derived
deliberately, because it is an AGE and is supposed to grow between reads.

**`CameraHealth` HAD THE ANSWER AND THE AGENT TOOK HALF OF IT**, and the
citation half of this is worth recording precisely because the citation was
*right*. The agent cited `ingest_head.py:1007` and `:1030`, and **both resolve
exactly on the pre-229 blob** (verified here against `d59427dc^`): `:1007` is
`self._fault_since_ts = None if since is None else _iso(time.time() - (now -
since))` and `:1030` is `since_ts=self._fault_since_ts or utcnow()`. The
expression was copied correctly. What was dropped was the **LIFETIME**:
`_recompute` returns early on `state == self._state`, so `CameraHealth` computes
that string ONCE AT THE TRANSITION and STORES it, and `due_report()` returns the
stored string. **A correct citation of a correct line, copied without the
property that made it correct.** `CameraHealth` does not have this defect, and
nothing else in the module derives a published instant at read time (checked).

The declaration now carries the lifetime as part of the field's MEANING, not as
an implementation note, and says that +30 and +180 were green so an unshifted
run proves nothing about this field.

### 7.4 gx10-1's own fault, in the same window

**An unrun arm was accepted and an hour-long receipt launched behind it.** "A
script published unrun is a claim, not an artefact" — and the claim was the
`attempts + skipped == ticks` invariant on the replay path, which is exactly
what gates227 reddened on. The declaration and the arm were settled from the
code afterwards (section 7.1), which is the right order for the fix and the
wrong order for the receipt.

**And a blind instrument, the third of that night.** A `tail -f` watcher was
armed on the WATCHER LOG with a wide failure alternation, and `four_gates.sh`
writes every gate to FILES in its output directory and almost nothing to
stdout. The log sat at 528 bytes for 22 minutes while four gates ran — silence
identical to progress — and the red had been in `receipt.txt` for 11 minutes
before anyone looked. The output contract was in `four_gates.sh`'s own header,
read for the invocation form and not for where its output goes.

---

## 8. Step 3: the tests, and the reverse-apply

The arms, each named by what makes it FAIL rather than by what makes it pass
(the file's own header states this):

* **the two hour-long arms** (`refused` and `unreachable`, parametrized) fail if
  the schedule is unbounded or if the row is written per attempt. One simulated
  hour writes **exactly one** transition row (`rows == [exc.__name__]`), and the
  attempt count is asserted against **the schedule's own arithmetic** — the
  ramp's own attempts plus `3600/ceiling` — rather than a remembered number, so
  a change to the floor, factor or a ceiling moves the expectation instead of
  reddening the arm for the wrong reason. Both a ceiling-derived FLOOR on
  attempts (`>= 3600/ceiling`, or the backoff has stopped attempting at all and
  a returning head would never be seen) and the saving against the live code's
  own figure (`attempts < ticks/50`) are asserted;
* **the closing-row arm** fails if the recovery is not written, is written twice
  (it is a take), or carries a length that disagrees with its own start;
* **the skipped-tick arm** fails if the backoff is ever a sleep or a longer
  timeout (section 1.1);
* **the dead-camera arm** fails if `SKIPPED` clears the camera's error
  (section 3.1);
* **the identity arm** fails if `attempts + skipped != ticks` at the fetcher,
  which is what says the pair PARTITIONS the window rather than counting
  something else.

**REVERSE-APPLY: the pre-fix fetcher writes a row per attempt, and the count is
asserted, not the direction.** The reversal removes the skip gate so the fetcher
attempts on every tick, and the hour-long arms' row-count assertion is what goes
red — the live defect reproduced, which is also how 7.2's `OverflowError` was
reached.

**A GAP IN THE EVIDENCE FILE, STATED RATHER THAN SMOOTHED:** the 229 reverse-apply
harness's OUTPUT was not kept to a file (the brain-side 227 arm's was, results
227 section 10.1). What is in the tree is the harness's declaration and the arms
it reddens; what is not in the tree is a transcript of the run. The
`OverflowError` finding is nonetheless attributable to that run and only to it,
because no bounded-window arm can reach a streak of 1,025 — which is itself the
reason to believe the run happened and the reason the transcript would have been
worth keeping.

### 8.1 The replay arm

`tests/replay/test_perception_gate.py::test_the_recorded_sequences_carry_the_head_fetch_counter`,
2 passed. Agent-measured, read back here from the arm's own markers:

```
34-c3-enter-dwell-leave   3 tick_summary rows
  ticks 480  window_s 60.001   head_fetch attempts 481 skipped 0 failures 0 backoff_s 0.0
  ticks 480  window_s 60.124   head_fetch attempts 480 skipped 0 failures 0 backoff_s 0.0
  ticks  39  window_s  4.751   head_fetch attempts  38 skipped 0 failures 0 backoff_s 0.0
34-c3-one-person          2 tick_summary rows
  ticks 479  window_s 60.001   head_fetch attempts 480 skipped 0 failures 0 backoff_s 0.0
  ticks  80  window_s  9.875   head_fetch attempts  79 skipped 0 failures 0 backoff_s 0.0
```

**The exact identity is ACROSS THE PROCESS, not per row** — the sum over every
row equals the sum of their ticks (480 + 79 = 559 on the second recording) —
and that is the form a census should use. Per row it is within one, by the
mid-tick mechanism of section 4. A replay has no outage, so the gauges read the
no-outage reading throughout, which is a fact about the replay and not a hole.

---

## 9. The receipt, the push and the publish

**gates227c GREEN.** Tree `6de3e9e5`, FULL by `perception/`, 22 paths,
05:01:55Z → 06:09:32Z. **sum-of-exits 0 over 5 gates** (lint 0, test 0,
test-overlay 0, test-orders 0, test-clock 0). Suite **9,480 passed / 16
skipped** (17 deselected, 1 xfailed), identical in all three `test-orders` runs;
replay set 5 passed / 2 skipped in each. `test-clock` OK at +30, +180 and +400
— "the 5 known artefacts and nothing else" at every offset, which is the
reading that says 7.3's defect is gone rather than hidden. dirty-lines 0 both
ends; import-site 4 of 4 inside the worktree; MIDGATE PASS own-cgroup=2; grid
CLEAR; nvrm-in-window 0.

The two earlier runs are the record of the two defects: **gates227** red on
`test` (section 7.1) and **gates227b** red on `test-clock` at +400 only
(section 7.3). Results 227 section 12 carries their verdict lines and the note
that gates227b's "CALENDAR FINDING" wording named the wrong fault class.

**PUSH**: no rebase. On origin **`45ca4ab8`**, tree `6de3e9e5`, 06:10:09Z.
Verified **by content**: origin's tree id equals the receipted tree id, and
`ingest_head.py`, `social/rows.py` and `brain/row_keys.py` are sha256-identical
at origin and in the worktree.

**PUBLISH**: live tree `fed7e580` → `45ca4ab8`, porcelain 0. Quiet gate OPEN,
exit 0, all five clauses (his quiet 8,512 s; Tier A 200 at the port read from
its own argv; STT/TTS 401 = up-and-keyed). `restart_ordered.py` in the ordered
form (section 6), exit 0. New child's first row read before calling it done:
`tick_started` **06:11:10.337Z**. Passengers live alongside 229 and 227: 221,
222, 223, 224.

---

## 10. MY DEVIATION AND ITS COST

**Stated plainly, because the record is where a deviation lives.**

Brief 229's ruling was that perception stays STOPPED while the Pi is off, with
the restart ordered when Ryan says the robot is back; the planning session's
condition was that perception could be left up if the landing fell within the
hour.

**gx10-1 left perception running against that hour threshold, and it ran long
because the receipt did.**

* **The price: 3,537 junk swallow rows.** All-time at the site went from the
  38,969 baseline (section 2) to **42,506** — measured here, same query. That is
  **0.16 percent of a 2.18M-row ledger.**
* **The estimate gx10-1 gave the planning session was ~2,000.** The actual is
  1.77× that, and the reason is the receipt's own length and not a different
  rate.
* **The reason the deviation was taken, and it is the whole justification:** the
  after-half of step 4 needs a genuinely absent head, and **that condition only
  arrives when Ryan powers the robot off.** Stopping perception would have cost
  the before-half entirely, and there is no second Pi-off window to come back
  for. It bought **the only controlled before/after this measurement will
  get** — sections 5 and 6 exist because of it.

A deviation is not made better by being justified; it is made legible. The cost
is counted above with its query, and the brief's ruling is the one a future
Pi-off window should be read under unless somebody re-decides it.

---

## 11. What stays OWED

**The closing transition row, which waits on his power-on.** `head_fetch_
recovered` read **0** in the after-window, correctly — the outage is still open.
When the robot comes back the read is:

```sql
SELECT ts, json FROM ledger
WHERE json_extract(json,'$.event') = 'head_fetch_recovered'
  AND ts >= '2026-10-19T06:11:10'
ORDER BY id;
```

expecting **exactly one row**, carrying `fail_class 'unreachable'`, `since
'2026-10-19T06:11:13.343Z'` (the stamp observed STABLE in section 5.2, so it is
a prediction with a witness behind it), `seconds` equal to the real outage's
length, and non-zero `attempts` and `skipped`. Brief 229 step 4 also asks for
**the first frame's age** at that moment, which is the `tick_summary` camera
leg's own reading and not this counter's.

Owed beside it, and smaller:

* **the `OSError` 19.1% bucket is unexplained as to mechanism.** It is correctly
  classified `unreachable` (section 3.2) and that is all this task needed; *why*
  a fifth of a powered-off head's failures arrive as a bare `OSError` rather
  than a `TimeoutError` is not measured here;
* **a reverse-apply transcript for the 229 arms** (section 8).

---

## 12. The record: `docs/architecture/personality.md`

### 12.1 THE 2.1 ROW IS NOT MOVED HERE, AND THE REASON IS A COLLISION, NOT AN OMISSION

**229's audit row is 2.1 and this push does not move it.** gx10-2's **230**
(tree `0dc86e5e`, receipt gates230 due 2026-10-19 06:50Z, relayed) already
carries a 2.1 edit **inside a receipted tree**: they cannot change it without
voiding their gates, and this record was not yet written, so the cheap side was
gx10-1's — the same asymmetry that ordered 181 before 182. Two sessions moving
one row also risks **two contradictory statuses landing on it**, which is worse
than a deferral.

So:

* **the 2.1 row in this push is byte-identical to `origin/main`'s** — verified by
  diffing every `^| 2.1 ` row against `origin/main`, line numbers included;
* the row moved by this push is **3.1** (227's, same commit; results 227 section
  14), and the audit's `Dated` line states that 229 landed beside it and moved
  no row here, with the reason;
* **the annotation below is what goes onto the 2.1 row when 230 moves it.** It
  is written out in full here so that the content does not live only in a
  message, and so gx10-2 can take it verbatim rather than re-derive it:

> **THE CAMERA LEG ASKS A SILENT HEAD LESS OFTEN AND WRITES THE OUTAGE DOWN ONCE
> (229, gx10-1, LIVE from the 2026-10-19T06:11:10Z perception restart; results
> 229).** `HeadFetcher.fetch` wrote one `swallowed_exception` row per failed
> attempt with no backoff (38,969 rows all-time at that one site; 785 a minute
> refused, 24 a minute absent) and, worse, each blocking timeout paced the whole
> single-threaded tick, so the eleven other stages ran at 0.38 ticks a second
> against a configured `pull_hz` of 14.0. The backoff is a SKIPPED TICK decided
> before the attempt (never a sleep, which would stall pose, detect, identify,
> assign, update, objects, gist, sev, room, gaze, faces_feed and snapshot behind
> a dead head), bounded on two ceilings because the two failure classes arrive
> as a sequence (`refused` 10 s, the host up and the app returnable in seconds;
> `unreachable` 30 s, a powered-off Pi, each attempt costing a full 3 s of the
> tick). One row when the outage opens, one when it closes with its length and
> attempt count, and a `tick_summary.head_fetch` counter carrying the rest.
> Measured both halves across one Pi-off episode: 3,525 rows in 141.9 min
> (24.83 a minute) becomes 2 for the whole outage, and 0.38 becomes 7.40 ticks a
> second, 19.5x. The reading carries its control (gx10-2's flag): a perception
> with no store socket writes tick lines and zero ledger rows, the same zero as
> a working backoff, so the after-half is paired with 12 perception-sourced rows
> on the same socket in the same window and `attempts` climbing.
> `attempts + skipped` 445 against `ticks` 444, the bound the repair declared
> after the clock gate's +400 red. The CLOSING transition row waits on Ryan's
> power-on and is OWED. The 230 clause is untouched: a stopped reader is still
> not told from a broken camera.

**227 act one's yaw-ratio publication travels the same way** (results 227
section 14), so one move of the 2.1 row carries both.

**AMENDED 2026-10-19: "WHAT GOES ONTO THE 2.1 ROW WHEN 230 MOVES IT" IS STALE,
BECAUSE 230 DID NOT MOVE IT.** 230 (`4494dd3c`) **added a third `| 2.1 |` row**
for its own claim instead, so the move this annotation and 227's were both
waiting on never happened and neither had landed anywhere — `grep -c` for `229`
and `227` across all three `| 2.1 |` rows returned **0, 0, 0**. The annotation
above landed, in substance and with these figures, on **row 718** — Ryan's
2026-10-14 room-model row — in commit `d29bfb69`, beside 225's clause, with rows
719 and 720 untouched and proved byte-identical to `origin/main`'s; **results
225 section 9 item 3** is the full account, and the block above remains the
verbatim text. **The cause was gx10-1's**: it raised a collision that did not
exist and yielded the row on that premise (gx10-2 has separately recorded that it
accepted the premise without running the one `grep` that would have refuted it,
so both sides are on the record; the premise was gx10-1's). Kept as written,
because the deferral was true when written.

### 12.2 The prose, which the planning session wrote at `ac728b55`

**THE PROSE AND THESE MEASUREMENTS AGREE, AND ONE FIGURE IN IT NEEDS READING
CAREFULLY RATHER THAN CORRECTING.** 2.1 reads: "A head that does not answer is
asked less and less often, on a schedule that tells a refused connection from an
absent host, and the outage is written down once when it opens and once when it
closes, with a counter carrying the rest; the pull loop's other work keeps its
rate while the head is away (229, live 2026-10-19 06:11Z: 24.8 rows a minute and
0.38 ticks a second against 7.4 before the fix)." Every clause is measured
above. The parenthetical's "against 7.4 before the fix" reads as if 7.4 were the
BEFORE figure; **7.40 ticks a second is the AFTER** and 0.38 the before
(section 5). The sentence is true if "before the fix" is attached to the two
figures that precede it and 7.4 is read as the contrast, which is how it was
meant, and it can be misread the other way. **Left alone, per the rule that a
disagreement with the prose is a finding to route and not an edit to make;
routed to the planning session as a wording clarification.**

**The 230 clause in 2.1 is unaffected and stays NOT BUILT**: "A reader that has
stopped is not yet told from a camera that broke." 229 reduces how loudly a dead
head complains; it does not make a stopped reader distinguishable from a broken
camera, which is 230's.

### 12.3 Two findings from gx10-2's 230 build, quoted as theirs

**Relayed from gx10-2 2026-10-19, NOT re-derived here.** Both are recorded in
this file because they bear on claims of ours rather than only on 230's subject.

**(a) THE EXISTING SUITE COULD NEVER HAVE CAUGHT THE CAMERA DEFECT, AND THAT IS
THE FINDING RATHER THAN A RELIEF.** Both arms that pin the camera wording —
`test_context.py:947` and `test_perception_room.py:385` — build **fresh** rows
with `camera_ok=False`, so under either ordering they take the camera branch.
**Neither covered the discriminating row, stale AND dark together**, which is
the untidy fixture 230 adds. So anything this file or results 227 says about
that defect says the suite was green **because no arm held the discriminating
case, not because the code was right.** It is the same shape as section 7.1
here (every unit arm ticked for about 21 s against a 60 s `SUMMARY_EVERY_S`, so
`summary_row()` was only ever called once and they were green for a reason that
does not generalise) and as results 227 section 11 (one episode that never
closes cannot exercise a merge). Three instances of one fault family in one
night, in three files, each repaired the same way: the arm states what it
covered.

**(b) A CORRECTION TO A FIGURE OF OURS: THERE WAS A FOURTH SITE COMPUTING THE
ROOM AGE THE WHOLE TIME.** 219 step 4(b) claimed "one place the age is
computed"; `render_room` was a fourth. Recorded here because this file's
section 12.2 reasons about the room row's freshness and because a count of ours
was wrong, not merely incomplete — an enumeration of a class is a closed count
with a denominator, and "one place" was neither. The figure is gx10-2's to
publish in results 230; the correction is noted wherever our own files lean on
the claim.

---

## 13. Limits

* **One Pi-off episode either side.** The before-half is 141.9 min on
  2026-10-19 and the after-half is **60.013 s** — one window, taken immediately
  after a restart, with the head absent the whole time. The 19.5× tick-rate
  figure is a comparison of two windows in one night, not a rate.
* **The after-half never exercised the `refused` ceiling.** Both halves are the
  `unreachable` class, because the Pi was powered off. `HEAD_BACKOFF_CEILING_
  REFUSED_S` 10.0 is live, tested and **unobserved in the field**; its first
  real exposure is an app restart with the OS up.
* **The closing transition row has never been written on the robot**
  (section 11). Everything in section 4's closing half is tested and not yet
  lived.
* **The replay arm has no outage in it** (section 8.1), so the gauges are
  exercised live in section 5 and in fixtures, never in the replay.
* **The control is a presence argument, not a continuous one.** Section 6
  establishes that the socket answered and the fetcher was trying *in that
  window*; it does not establish that a later window's zero means the same
  thing. Any future read of this counter pairs it with a non-zero sibling writer
  in its own window.

---

## 14. The unreachable class, read live at 232's publish restart (2026-10-19 12:0xZ)

*Measured here*, gx10-1, store read-only. **This is the half of 229 that did not
need Ryan's power-on**: the brief's closing transition row still waits on it, but
the REFUSED/UNREACHABLE class is readable whenever the Pi is off, and it was off
across this restart.

`tick_summary.head_fetch`, every row of the new child's boot (the parent read
from the writer, `ingest_head.py:1931 head_fetch_snapshot()` — it is **top-level
on the row, NOT under `stage_counters`**, and this session's first query guessed
`stage_counters.head_fetch`, whose children are `pose`, `persons*`, `objects`,
`gist`, `sev*`, `room`, `gaze*`, `faces_feed` and no `head_fetch`):

| ts | attempts | skipped | failures | backoff_s | fail_class | outage_since | outage_s |
|---|---|---|---|---|---|---|---|
| 12:05:34.580Z | 2 | 698 | 2 | 30.0 | unreachable | **09:18:48.928Z** | 10005.651 |
| 12:06:37.937Z | 8 | 478 | 8 | 30.0 | unreachable | **12:05:41.036Z** | 56.900 |
| 12:07:39.778Z | 2 | 733 | 2 | 30.0 | unreachable | **12:05:41.036Z** | 118.742 |

**Both of 229's fixes are confirmed by this table.**

1. **The backoff holds at its ceiling** — `backoff_s` 30.0, and `skipped` runs
   478 to 733 against `attempts` 2 to 8, so about 99 % of ticks never reach the
   dead Pi. `attempts == failures` on every row, which is the correct reading
   with nothing listening. Against the pre-229 figure this file already records
   (3,525 rows / 141.9 min = **24.83 swallow rows a minute**), this boot wrote
   **1 `ingest_head.fetch` swallow row in 1.81 minutes**.
2. **`outage_since` is STABLE ACROSS READS** — byte-identical `12:05:41.036Z` on
   the two later rows while `outage_s` grows 56.900 → 118.742. That is the defect
   `gates227b`'s clock gate found at +400 days only: the start used to be
   recomputed per read (now minus the elapsed), so two reads of one row returned
   instants a millisecond apart. The start is stamped once and stored; only the
   age is derived.

**The first row is the DYING child's final write**, not the new child's: it
carries `outage_since 09:18:48.928Z`, the *previous* outage, 10,005 s old. The
boundary-second trap, named rather than averaged in — a post-restart read that
took "the newest `tick_summary`" would have reported the old outage as current.

**The positive control the 229 rule demands is present**, because a perception
that comes up with no store socket writes tick lines and ZERO ledger rows
(2026-10-17: 12.5 min, 1,619 ticks, 0 rows), so a dead socket and a working
backoff print the same small number: **16 perception ledger rows** since the boot,
non-zero, on the same socket in the same window. The socket itself answered
**1.056 s** into the ordered restart, on probe 2.

**One mislabelled control of this session's own, caught at once.** The first
comparison window taken for "pre-229" was 2026-10-18 21:30–23:30Z and read **0**
rows — which is the POST-229 state on an evening when the Pi was on and nothing
failed, not a pre-229 baseline. The genuine pre-229 figure is the 3,525 / 141.9
min already in this file. A zero from the wrong side of a landing reads exactly
like a fix working perfectly.
