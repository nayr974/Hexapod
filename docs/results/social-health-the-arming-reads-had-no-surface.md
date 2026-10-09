# The social layer reaches `/health`: four arming reads that could not be read

**Box:** gx10-2. **Written:** 2026-10-09 by the gx10-2 session.
**Commit:** `fd9c524b`. **Receipt:** `gatessocial` (§5).
**Not a brief.** This came out of an arming procedure I wrote in results 141 §0 and
142 §11.10 that could not be performed, found when gx10-1 asked where
`MomentTask.describe()` is rendered and the answer was nowhere.

---

## 0. What changes, in plain words

Nothing the robot does changes. **What changes is that you can now tell whether the
robot's social layer is working**, which you could not before, in a specific and
embarrassing way: the two results files I wrote for tasks 141 and 142 both open with
an instruction to read four numbers off `/health` before arming anything, and
`/health` had no social block at all. Twenty-nine top-level blocks and not one of
them this layer.

So the instruction was unperformable from the day it was written, through brief 146's
re-arm (2026-10-08T08:04:14.606Z to 2026-10-09T16:13:15Z, 32 h 9 min of the layer
actually running), to now. The numbers from that window that the counters would have
held are **gone** — §4 says which, and which are recoverable from rows.

## 1. The fault, and why it was worse than a gap

`MomentTask.describe()` carries the layer's whole census: `notified`, `skipped`,
`ticks`, `answered`, `scored`, `focus_raised`, `migrated`, `looks_raised`,
`thoughts_raised`, the three `hold_*` counters, `drained` by origin, `decided`,
`held`, `performed`, `dropped` by reason, the gate and the moment. Its own task 139
comment reads:

> `/health` is where "the robot is not initiating" becomes answerable: `drained`
> empty means no faculty offered anything, `decided` above zero with `dropped` full
> means the gate is refusing, and `held` means it is waiting for a better moment.
> Three different silences that look identical from outside.

**That sentence has never been true.** `describe()`'s only caller in the repo was one
`log.info` at attach (`app.py`'s `social-moment` task start). Three named silences,
each correctly counted, none readable.

This is task 145's `leased_ticks` again — `budget.py` wrote it, `motion/health.py`
carried it, `v2.py` accepted it, no human surface rendered it — and
`request_success_total{finished_reason="abort"}`, registered and exported and never
incremented. **But it is worse than either, because a comment asserted the surface.**
`leased_ticks` was silent about its own unreadability; this one answered the question
"can I read this" with a yes, in the file a reader would check. I wrote two arming
procedures on the strength of it and never opened `app.py`'s `health()` to look.

And `plainer` was not even in `describe()`. It lives on the `Answerer`
(`bid.py:265-266`, surfaced at `:517`), and `describe()` carried the gate and the
moment and **not the answerer that does the answering** — so `answered` was readable
while what the answer was rounded down to was not.

**The shape to carry:** a *reader with no writer* inside an arming procedure is the
mirror of the fail-open-below-ERROR rule this project keeps relearning. A counter
with no reader measures nothing; an arming read with no counter is a *procedure that
cannot fail*, which is worse, because it will be marked done.

## 2. What landed

`app.py` — a `social` block off a new `social_health()`, in the `mind`/`nightly`
shape:

| reading | means |
|---|---|
| `enabled: false` + `reason` | `BRAIN_SOCIAL_MOMENT=0`, its value since 2026-10-09T16:13:15Z. An `_on()` allowlist (`app.py:1337`), so a typo leaves it off. |
| `enabled: true`, every counter 0 | the layer built and never firing — a different fault, and previously the same reading |
| `enabled: true` + `error` | `describe()` raised; kept as a FIELD |

The `error` field is the point of the guard, not an afterthought. `health()` is what
both of `deploy/brain.service`'s `ExecStartPre` barriers poll with a bare `curl -sf`,
so an exception there turns a warm-up into a start failure — and a swallowed
exception would be a degradation whose only symptom is an absence, the one thing a
log-level count structurally cannot find.

`social/moment.py` — `describe()` carries the answerer. `None` means
`BRAIN_SOCIAL_ANSWER=0` and reads differently from an answerer sitting at
`plainer` 0.

**The hold counters stay here and their refusals stay on
`body.gaze_relay.counters.hold_*`**, per task 146 item 1: the relay owns the bound
and a second copy would be a second thing to keep equal. Same reason brief 149
item 3's `passed`/`dropped` pair is **not** in this commit — that is the relay's own
snapshot and gx10-1's box. One counter, one owner, read across two blocks.

## 3. The tests, and the three reverse-apply arms

Seven tests in `tests/test_health_social_block.py`, the
`test_health_ambient_dropped.py` idiom: a `Brain` built and never started, so no
engine, no sockets, no network. Fixtures through the real writers — B1's own
`scene_person` / `conversation_block` / `scene_row`, openings through
`opening_row` — because a patched return would not have caught this fault's family.

| arm | result |
|---|---|
| both edits reverted | **7/7 red**, `KeyError: 'social'` |
| `app.py` only | **4 red / 3 green**, the pin naming the loss: *"only 3 of 4 arming reads readable: ['looks_raised', 'scored', 'thoughts_raised']; missing ['plainer']"* |
| `moment.py` only | **7/7 red** |
| restored | **7/7 green**, both files byte-identical to the gated copies (sha256 `6026ee28…`, `af28c501…`) |

**The denominator is asserted before the individual keys**, deliberately. My first
version checked the four names in a loop and then counted, so the `app.py`-only arm
died on whichever `KeyError` collection reached first and the count never printed.
An instrument that cannot say *which* of four it lost is the `nvrm-zero-check` fault
in a smaller costume — I reordered it and the arm now names `plainer`.

`test_scored_beside_answered_is_readable_once_an_answer_is_scored` drives the real
discriminator end to end: a scene, an opening, an answer, then the outcome window
closed **on the clock** (`rows.OUTCOME_WINDOW_S`, the level-not-edge rule) and both
numbers read off `/health` rather than off the objects. A test that read the
attributes would pass on a `describe()` that dropped them; a test that read only the
block would pass on counters that never moved. It also asserts
`social.answerer.outcomes == social.scored`, so the task's count and the answerer's
own cannot drift apart silently.

## 4. The 32-hour window — and the answer the arming read existed to get

The knob was at 1 from **2026-10-08T08:04:14.606Z** to **2026-10-09T16:13:15Z** —
**32 h 9 min**, computed. Results 141 §0 and 142 §11.0 claimed
`BRAIN_SOCIAL_MOMENT=0` in the present tense "since 2026-10-06T03:24:17.528Z"; both
are swept to the window with both stamps, because a window cannot go stale the way a
present tense can.

**ALL FOUR READS WERE RECOVERED FROM ROWS, and the discriminator answers cleanly.**
Measured by **gx10-1 on the brain's store** and published in results 146 §4.7
(`78078648`); **I did not take these readings and cannot** — nothing on gx10-2
touches the live brain store, so they are attributed, not restated as mine.

| arming read | recovered | from |
|---|---|---|
| `scored` | **164** | `social.outcome` rows, migration 0016's indexed `event` column |
| `answered` | **270** | `social.act` rows |
| `plainer` | **0** | no rung-0 `social.act` with `why = attentive` in the window |
| `looks_raised` | **80** band-edge raises | `social.focus`, `raised_by = look` |
| `thoughts_raised` | **18** | `social.focus`, `raised_by = own_thought` |

> ### `scored` 164 beside `answered` 270 — so 141 commit 2 did not fail silently.
>
> That pair is the entire reason the arming read was specified. The posteriors WERE
> being fed over the window the layer ran. Verdicts: `composed` positive 101 /
> neutral 36 / negative 17; `glance` neutral 6 / positive 3 / negative 1.

### A correction to what I wrote one hour ago, and it is the same overreach twice

I recorded `looks_raised` and `thoughts_raised` as **not recoverable at all**.
**That was one step too strong and gx10-1 corrected it:** 116 `social.focus` rows
exist in the window (`look` 80, `own_thought` 18, `reply` 9, `addressed` 9). The
*mechanism* I gave is right — `social.focus` writes only on a band EDGE
(`rows.py:256-258`, deliberately) and one look raising 0.2 from 0.0 leaves the band
silent — but the right conclusion from it is **"partially recoverable, with the
band-crossing subset exact"**. What is actually unrecoverable is narrower and should
have been stated that narrowly: **the count of ALL looks, including the sub-band ones
that write nothing.**

This is the second time today I have taken a correct mechanism and pushed the
conclusion past what it supports, and both times the overreach was the part that
travelled: earlier it was "0.08%, a coincidence not a clearance" about the head-speed
cap's margin, where the file's own `:101` says the cap clears `curious` by 11% BY
DESIGN. **A mechanism supports exactly one claim and "therefore gone" is usually a
different claim.** "Gone" also closes a question that was half open, which is the
expensive part — a reader who believes it stops looking.

**And `scored` was recoverable BETTER from rows than from the counter I was adding.**
Rows survive the restarts a process-local counter does not. So the honest reading of
this whole part is: the surface is owed for the *live* reading, during an arming
procedure, where nobody wants to write SQL against a store on another box — and the
*durable* reading was available all along to anyone who asked the rows. The
docstring says so, and the arming instructions in 141 and 142 now say which of the
two they mean.

## 5. The receipt

The **first** receipt was RED and is recorded here rather than dropped, because a
voided receipt is part of the record of what this change cost:

```
GATE lint exit 0  2026-10-09T18:07:27Z -> 2026-10-09T18:07:30Z
GATE test exit 2  2026-10-09T18:07:30Z -> 2026-10-09T18:14:29Z
```

`gatessocial`, tree `1eed6f96`, 18:07:27Z. **GATE test exit 2, 3 failed / 8,012
passed**, and all three failures were this change's:

| test | what it caught |
|---|---|
| `test_row_keys.py::test_the_writer_writes_exactly_what_is_declared[health]` | `/health` is a DECLARED surface; `social` was written and not declared |
| `test_social_initiate.py::test_EVERY_SOURCE_IS_COUNTED_BY_ORIGIN_in_describe` | `task.describe()` raised — the `_Answerer` double had no `describe` |
| `test_social_initiate.py::test_the_ANSWERER_DOUBLE_carries_every_method_the_TASK_CALLS_ON_IT` | the same, named directly |

I stopped the unit mid-run and voided it rather than let gates 3 and 4 finish,
because by then I had edited the tree underneath them: the receipt's `TREE` line
would have described a tree that no longer existed, which is the one field a receipt
exists to fix. **A half-run record against a moving tree is worse than no record.**

### What the three reds say, and why they are the point rather than an embarrassment

**`/health` IS A DECLARED SURFACE AND I SEARCHED THE WRONG PLACE FOR IT.** Before
writing the key I grepped the tests for a health key-set pin and reported finding
none. The declaration is in `brain/row_keys.py` (`HEALTH_WRITES`), asserted **EQUAL**
to the **TOP-LEVEL** keys of what `Brain.health()` returns — equality and not
containment, deliberately, so a writer that *starts* writing a key fails too.

> **THE SCOPE MATTERS AND MY FIRST PHRASING HERE INVITED THE WRONG READING.** I
> wrote "asserted EQUAL to what `Brain.health()` returns", gx10-1 read it as
> covering every key at any depth, and passed it on as a general rule before
> checking. It reaches **top-level keys only**: a key nested inside an already
> declared block — `body.gaze_relay.feed`, say — needs no declaration and guards
> nothing by being declared. The equality is `test_row_keys.py:376`
> (`row == set(surface.writes)`, parameterised over the `health` fixture); the
> `keys <= set(HEALTH_WRITES)` at `:456` is a different assertion about a
> different consumer, `speak_trace.health_keys()`, and is not this check at all.
> Narrower, verified in the file, and the narrow version is the one to carry — the
> broad one would have had another session declaring keys that guard nothing,
> which is a pin that cannot fail. **A grep over tests cannot find a
contract that lives in source**; I searched where the check RUNS instead of where the
contract LIVES, and reported an absence from it. That is this file's own subject in
another costume — the absence of evidence from an instrument pointed at the wrong
place — and it is the better instance, because the cause is precise rather than a
general warning to be careful.

**AND THE SECOND GUARD CAUGHT THE MISTAKE ITS OWN DOCSTRING RECORDS.** It was written
after task 141 commit 2 added `score` to `MomentTask.tick` and broke twelve tests of
that file by `AttributeError`. This commit added `self._answerer.describe()` and the
`_Answerer` double lacked `describe`. The repair REFUSED last time was
`getattr(answerer, "score", None)` at the call site, which would have made every
future method read as absent on every double in the tree; the repair taken both times
is to mirror the real surface on the double. **A double must be able to disagree with
the real object, or it is not a double** — a `getattr` guard at the call site makes
the test unable to fail, which is the one question this project now asks of every
check: *name the state of the subject that would make this reading different.*

So the arming-read fault and both of its reds are one lesson: **a surface is declared
in a module and mirrored on its doubles, or the next reader takes it off the row.**

### The second receipt, green

`gatessocial2`, HEAD `8dde78b3`, tree `c5597946`, dirty 0 at both ends.

```
RECEIPT start 2026-10-09T18:18:25Z
HEAD 8dde78b3071d9f9a02e14e9049c141b2a5636954
TREE c5597946f49d7924a832f99eb5e34e22af4ee494
dirty-lines-before 0
since-mechanism-check: 1496 kernel lines (NOT NVRM lines) since boot (@1791424561 = 2026-10-08T01:56:01Z) by the SAME --since form the window below uses; 0 here voids every NVRM row in this receipt
nvrm-prior-hour nvrm=0 kernel-lines=2 since=@1791566305
nvrm-window-start 2026-10-09T18:18:25Z
nvrm-this-boot 1  kernel-lines 1496  boot-start 2026-10-08T01:56:01Z
cgroup 0::/user.slice/user-1000.slice/user@1000.service/app.slice/gatessocial2.service
GATE lint exit 0  2026-10-09T18:18:25Z -> 2026-10-09T18:18:28Z
  anchored-FAILED 0  anchored-ERROR 0
GATE test exit 0  2026-10-09T18:18:28Z -> 2026-10-09T18:25:24Z
  anchored-FAILED 0  anchored-ERROR 0
  8015 passed, 24 skipped, 2 deselected, 1 xfailed, 203 warnings in 413.55s (0:06:53)
GATE test-orders exit 0  2026-10-09T18:25:24Z -> 2026-10-09T18:46:05Z
  anchored-FAILED 0  anchored-ERROR 0
  8015 passed, 24 skipped, 2 deselected, 1 xfailed, 203 warnings in 412.07s (0:06:52)
  8015 passed, 24 skipped, 2 deselected, 1 xfailed, 203 warnings in 411.99s (0:06:51)
  8015 passed, 24 skipped, 2 deselected, 1 xfailed, 203 warnings in 410.69s (0:06:50)
GATE test-clock exit 0  2026-10-09T18:46:05Z -> 2026-10-09T19:06:51Z
  anchored-FAILED 0  anchored-ERROR 0
  CLOCK === +30 days ===
  CLOCK   OK: the 5 known artefacts and nothing else
  CLOCK === +180 days ===
  CLOCK   OK: the 5 known artefacts and nothing else
  CLOCK === +400 days ===
  CLOCK   OK: the 5 known artefacts and nothing else
  CLOCK test-clock: no literal in tests/ is inside a window the clock is
dirty-lines-after 0
nvrm-in-window 0  (window 2026-10-09T18:18:25Z -> now)
  in-window nvrm=0 kernel-lines=2 since=2026-10-09T18:18:25Z  (the window's own denominator; an idle box legitimately logs none)
  nvrm-zero-check: 2 kernel lines in-window; 1498 since boot by the SAME --since mechanism (non-zero there means the bound works and the window really was quiet)
gpu 0 %, 10.94 W
RECEIPT end 2026-10-09T19:06:51Z sum-of-exits 0
```

**Four gate lines, each exactly once, sum-of-exits 0** — counted rather than
eyeballed, so a truncated receipt and a doubled one both fail the check. The NVRM
control reads **1,496 kernel lines in-window by the same `--since` form the NVRM rows
use**, so those rows are a reading and not the structural zero that voided every
earlier gx10-2 receipt; `nvrm-this-boot 1` makes the control WEAK and it says so.

The clock gate's three shifted runs each end with five `FAILED` lines, and they are
not failures a green receipt hid: `tools/pytest_clock_shift.py`'s `ARTEFACTS` is a
frozenset of exact test ids and its `--check` is **two-sided** —
`unexpected = failed - ARTEFACTS` AND `missing = ARTEFACTS - failed` (`:189-190`).
So "the 5 known artefacts and nothing else" fails both on a new failure and on an
artefact that STOPS failing: the enumerate-the-class-then-say-zero form with a
denominator that can move either way. Five of five at 30 s, 180 s and 400 s.

## 6. What this part leaves owed

1. **The live reading, at the next re-arm.** The block exists now; nobody has read it
   against a running social layer, because the knob went to 0 three hours before it
   landed. The arming instructions in results 141 §0 and 142 §11.10 are corrected to
   name `/health.social` and `social.answerer.plainer`, and to say that the counters
   are the LIVE reading while `social.outcome` rows are the durable one.
2. **`tools/four_gates.sh`'s scratchpad watcher is still untracked.** The scheduled
   read worked this time — it woke at 18:17:39Z the moment the unit left active,
   unprompted, which is the failure I had twice yesterday and today — but the thing
   that woke it is a shell loop in a session scratchpad that does not survive a
   reboot. `four_gates.sh` was tracked for exactly this reason and carried a blind
   field through three receipts first. Noted, again, and not done.
3. **NOT taken, and named so nobody waits on me for it:** brief 149 item 3's
   `passed`/`dropped` pair (the relay's snapshot, gx10-1's box) and the
   `AttentionVoice.EMOTION_SUPPRESSION` weighting (Ryan's call, in flight on gx10-1).
