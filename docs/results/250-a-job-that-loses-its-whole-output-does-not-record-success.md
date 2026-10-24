# 250: a job that loses its whole output does not record success

Box gx10-2 (`brain/integrations/briefing.py`, the scheduler's status write);
gx10-1 publishes. Serves `docs/architecture/personality.md` section 9.

## 0. Step 0: the premises, re-read

### 0.1 The cause is one line, and it is not in the briefing

`Scheduler._run_capped` returned `SUCCESS, "", None` on BOTH of its
non-raising paths — the synchronous one and the awaited one — so **the
handler's return value was discarded**. Every outcome short of an exception
was recorded green.

The briefing's summarise leg was never silent about the failure. It writes
its own ledger row, and has since it was written:

```python
_record({"job": "briefing_summarize", "status": "unavailable",
         "reason": why or "empty reply", "items": len(rows), "stories": 0})
```

What it could not do was stop the scheduler writing `success` over the
`jobs` row 2.2 ms later. So the fault is not "the leg lied"; it is "the leg
was overruled by a caller that was not listening".

`reflective.py:304` records the same complaint from the other side:
"`Scheduler._run_capped` discards the handler's return value and writes
`success` with `detail=""` for all six outcomes". Two faculties had
independently written down this defect and neither could reach it.

### 0.2 The status vocabulary already extends, and `unavailable` behaves as `error` for catch-up

`last_status` is free `TEXT` in `schema.sql:219` with no CHECK, and the
vocabulary in `ledger.py` is already six — `running`, `success`, `error`,
`skipped`, `misfire`, `held` — the last two added by later tasks. A seventh
is an established pattern rather than a new one.

**Checked against the one reader whose behaviour could change.**
`should_catch_up` takes the killed-mid-run branch when `last_start` moved
and `last_success_at` is None. A job recording `unavailable` lands there —
and so does one recording `error` today, identically. So the catch-up
behaviour of a failed summarise leg is unchanged by this task, which is
worth stating because "a new status" sounds like it should change it.
`skipped` and `held` avoid that branch by not moving `last_start`;
`unavailable` moves it, which is correct — the job RAN.

### 0.3 No job's success is conditioned on its output

Asked by the brief, and the answer is none. The only output-shaped
conditions in the scheduler are the exception and the wall-clock cap.

## 1. Step 1: a handler may ASK for its terminal status

`HANDLER_STATUSES = {skipped, held, misfire, unavailable}` and
`HANDLER_STATUS_KEY = "job_status"`. A handler returning a mapping that
carries a known value gets it; anything else is a success.

Three deliberate narrowings, each with its reason in the code:

* **`error` is not askable.** A handler that wants `error` raises. One
  quietly asking to be recorded broken, instead of raising, loses the
  traceback that makes the row worth reading.
* **`running` is not askable** — it is the only non-terminal status.
* **An unknown value is IGNORED**, not stored. A typo must not put a word
  into `last_status` that the vocabulary does not have.

The key is namespaced because **the briefing's handler returns the same dict
it writes to `state`**, so a bare `status` would collide with a payload's
own field. `test_250_E` pins that.

### 1.1 The three legs

| leg | before | after |
|---|---|---|
| `briefing_summarize`, no gateway / failed call / empty reply | `success` | `unavailable` with the reason and `items` / `stories` on its own row |
| `briefing_fetch` | `success` | unchanged — its output exists |
| `prefix_rewarm`, call did not reach | `success`, 119.3 ms, no reason | `unavailable` with the error as the reason |

`prefix_rewarm` is the one that needed a return value at all:
`rewarm_handler.run()` returned `None` **unconditionally**, and
`rebuild_prelude_and_rewarm` swallows both of its own exceptions into
`PreludeRewarm.error` (`prelude.py:413`, `:430`), which this handler logged
and discarded. That is the brief's "a reading that cannot tell a lost call
from a made one", and it is why a window's cost could not count it.

### 1.2 What was deliberately NOT swept in

The summarise leg's `NO_NEWS` path records `no cache`, `no items` or
`stale`. Those are facts about the FETCH leg's output rather than a call
that failed, and the brief asks for the leg whose model call failed, so they
still record `success`.

**`stale` is arguably the same family** — a summary built from yesterday's
cache is an output nobody wanted — and it is left alone rather than swept in
on this box's own judgement. Recorded here as considered and excluded, not
as unnoticed.

## 2. Step 2: the arms

Nine in `tests/rules/test_job_status_follows_its_output.py`, driving
`Scheduler._outcome` and both legs' handlers.

`test_250_B` is the one that matters most: every shape a handler returns
today — `None`, `""`, `0`, `[]`, `{}`, a payload, an object, and a dict with
a bare `status` — still reads `success`. A status change's likeliest harm is
turning a healthy job amber, and that arm is the control for it.

`test_250_I` is the reverse-apply. It cannot be a worktree run, because the
pre-fix behaviour is a literal: `_run_capped` returned `SUCCESS, "", None`.
So it states that literal beside the gates241 payload and asserts the two
disagree — the defect as a behaviour rather than as a diff.

## 3. The measured scale, and the source it had to be read from (gx10-1)

### 3.1 Nine against nought

gx10-1, before this landed, origin `1a45345f`:

```
jobs.last_status, whole table:   success 936   timeout 1   error 1
'unavailable':                   ABSENT, 0 rows
briefing_summarize's own rows:   summarised 61   unavailable 9
   reasons: (none) 61   TierUnavailable: ... ConnectError(...) 8   held 1
```

**The leg wrote `unavailable` on its own row NINE times while `jobs` carried
no `unavailable` at all.** The brief had one instance; this is the
denominator. Nine occasions on which the row knew and the status could not
say so.

The `jobs` census is also the pre-landing BASELINE, taken deliberately
before the change: a new status value is an arriving instrument, and after
the landing the first `unavailable` would have been indistinguishable from
one that had always been there. Denominator 938. gx10-1's call, and not one
this box would have thought to make.

### 3.2 `stale` is checked and clear, with its population

Section 1.2 left `stale` excluded and named it as a trigger worth watching.
Measured: **0 rows**, over 70 with three named reasons and `stale` absent
from all of them. Not a blind zero.

### 3.3 One source, FOUR writers, THREE discriminator keys

Getting that query run took four wrong guesses and then a shape census, and
the census is the finding. `source='integration'`, 1,338 rows:

| key | value | rows | writer |
|---|---|---|---|
| `$.integration` | `briefing` / `roon` / `home_assistant` | **840** | `base.py:566-578`, one row per reachability TRANSITION |
| `$.job` | `briefing_fetch` | 329 | `briefing.py`, the scheduler legs |
| `$.job` | `briefing_summarize` | 70 | `briefing.py`, the leg this task changes |
| `$.event` | `briefing_summary` | 44 | **`mind/briefing.py:693`, a different faculty** |
| `$.event` | `music_nightly` | 44 | `mind/music.py:362` |
| `$.job` | `mind_music_scrobble` | 6 | |
| `$.event` | `scrobble` | 5 | |

Coverage: `$.event` finds 93 of 1,338, `$.job` 405, `$.integration` 840.
**The word `briefing` appears under all three keys as four different row
families**, the largest being a reachability prober with nothing to do with
either briefing faculty. So "what does `integration` record about briefing"
has four true and incompatible answers depending on which key is asked.

The 840 carry 5,919 probes summed (min 1, max 377), so counting those rows
answers a different question from counting attempts by a factor of seven.

**Both of us failed on it, differently.** gx10-1 censused `$.event`, got a
NULL bucket of 1,239 and four empty queries that each read as "it never
happened". This box named `$.job` — correctly — in a table described as
*the writers of that source*, **with `base.py:577` printed in its own grep
output and unread**. Searching and coming up empty is recoverable; looking
at the answer and not reading it is not caught by care.

The rule gx10-1 wrote from it, which is an extension of CLAUDE.md's "the
FIRST move on an unfamiliar surface is its key list" rather than a new rule:
**the first move on a SHARED source is a shape census bucketing rows by
which discriminator key they carry, with `ELSE 'neither'`, continued while
any bucket is unnamed.** The 840 were in the `neither` bucket for both
keys either of us reached for first.

## 4. The first receipt came back RED, and the cause was mine

gates250, tree `8878d630`: `GATE lint exit 2` in zero seconds,
`sum-of-exits 2`. B023 in the new test file — a closure over a loop
variable in `test_250_H`, in a one-element loop that had no reason to be a
loop.

**It was green on my own check and I did not read that.** I ran
`ruff check .`, saw `1 fixable`, ran `--fix` (which cleared an unrelated
I001), and then chained the re-check and the whole-tree suite into ONE
backgrounded command whose tail I read. The tail was the suite's. The lint
verdict scrolled past exactly as `base.py:577` did an hour earlier, and for
the same reason: **output I produced and did not read.**

This is the third instance tonight of that shape on this box and the second
inside an hour. Recorded rather than fixed quietly, because the fix is not
care: a gate's verdict is read on its own line, which is a rule this repo
already has for exits through a pipe and which I broke by backgrounding the
pipe instead.

240 (b)'s RED branch behaved correctly on the way out: `WINDOW RELEASED`,
not `WINDOW HELD TO ITS CEILING`. A red receipt lets its window go.
