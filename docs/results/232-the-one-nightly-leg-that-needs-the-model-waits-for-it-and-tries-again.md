# Results 232: the one nightly leg that needs the model waits for it, and tries again

Box: **gx10-2** (build). Worker: the gx10-2 session, 2026-10-19 09:2xZ to 12:xxZ.
Brief: `docs/tasks/232-the-one-nightly-leg-that-needs-the-model-waits-for-it-and-tries-again.md`.
Serves `docs/architecture/personality.md` **section 7.3**.

**Audit row moved:** 7.3 gains "a failed nightly leg is retried for the same
date", LIVE with **232 IS IN THE TREE, NOT YET LIVE**. The existing 7.3 row's
"18 faculties" is corrected to 23 in the same push, counted from
`nightly.registry()` by import rather than by grep. gx10-1 publishes and takes
step 5.

---

## 0. The finding, ahead of the fix: the brief's scope was wrong three times

Every one of the three was found by reading rather than by a test going red,
and each would have shipped a repair that half-worked.

**The brief said `becoming` is "the one leg that needs a model call".** It is
not. Of 23 registered legs, 13 sit in a module that calls the gateway and
five of those share `becoming.py` (`daily_digest`, `opinions`, `becoming`,
`mood_integrate`, `concepts`). A readiness condition scoped to `becoming`
would have left the rest exposed to the fault 232 exists to fix.

**Step 1 told the worker to read the model dependency "from the faculty's own
declaration and not a name list". No such declaration exists.** `Faculty`'s
fields are `name, run, timeout_s, deps, tier, cadence, priority, order`;
`tier` says WHICH engine ("a"/"b"), not WHETHER one is used, and all 23 legs
carry one including the ten that never call a model.

**And the two recorded failures are two different ERROR CLASSES, not just two
different triggers** (section 2). The brief, and results 223 7.2 before it,
had the triggers right and the classes wrong; a fix built on the trigger
reading would have recovered one of the two lost digests.

The resolution to the first two is the same single fact, and it made the
census stop mattering: **`becoming.call_json` is the one seam every nightly
model call goes through.** Verified rather than taken from its docstring --
`grep` for `complete_json`/`stream_json` across every faculty module returns
`direct-gateway=0` for all of them. A condition placed there covers every
model-calling leg by construction, needs no new field and no name list, and
does not depend on the census being exact.

---

## 1. The defect, in one line of the tree

`brain/scheduler/nightly.py`'s `arm_resume`:

```python
if not (begin <= now < finish):
    return None
```

The stamp already made a failure count as missing (`mind/nightly.py`'s
`stamped` is true only on `STATUS[DONE]`, and `missing_for` reads it), and the
resume already re-armed the window job for the missing legs. But it only ever
runs INSIDE that night's window and only ever targets `self.target_date(at=
begin)` -- the date of the window it is standing in. A leg that fails at the
window's end, or at a boot catch-up outside any window, is never offered its
date again, because the next window targets the next date and the dated
one-shot row `nightly:<leg>@<date>` keeps its `error` for ever.

**So the loss is permanent, not deferred.** Twenty green legs beside one red
is the shape nobody reads.

Every citation in brief 232's step 0 reproduced exactly on the rebased base:
`mind/nightly.py:454-468` (`stamped`), `:517` (`missing_for`), and
`brain/scheduler/nightly.py:477-506`.

---

## 2. The two failures are two error classes (gx10-1's census, not re-derived here)

gx10-2 has no `hexapod.db` and must never have one, so the population below is
gx10-1's reading of its own `jobs` table, recorded as that box's measurement.

806 `nightly:*` rows, every one a dated one-shot; **803 success / 1 timeout /
2 error**. `after_guards` is non-empty on **806 of 806**, so the predicate
could see every row -- a zero would have been a reading rather than a blind
instrument.

| row | class | duration | trigger |
|---|---|---|---|
| `nightly:becoming@2026-10-17` | `ConnectError` ("tier a is not answering") | 546 ms | boot catch-up, 4.6 min into the engine's weight load |
| `nightly:becoming@2026-09-28` | **`held`** (`{"action": "comprehend", "error": "held", "ok": false}`) | 369 ms | the scheduled 08:45Z grid |

`nightly:people@2026-09-12` is the timeout, 904.6 s against a 900 s cap, a
third mode and not this brief's.

**THE HELD ROW IS WHY THIS SECTION EXISTS.** 232's first cut deferred only the
connection class, and recorded the held case in this file as an open question
on the explicit reasoning that it was "a case with no occurrences". It is one
of the two. A `deferred` class covering only connection failures would have
recovered the 10-17 digest and **lost the 09-28 one** -- precisely the
half-a-fix the brief's own two-trigger warning was written to prevent, arriving
by a different route than the brief expected. The class was widened before
anything landed, and `test_BOTH_RECORDED_FAILURES_DEFER_AND_HELD_IS_HALF_OF_THEM`
is driven from both real rows.

Two corrections that came with the census, both gx10-1's own:

* its earlier "the 09-28 leg fired at the scheduled time **with Tier A failing
  anyway**" cited 4 of 32 `model_gateway` rows carrying errors in that minute.
  That was an inference from rows NEAR the leg; the leg's own record says
  `held`, and the gateway errors in that minute may be unrelated. The
  quantity-beside-the-one-you-want fault, caught by reading the leg's row.
* `runs` carries 29 HELD-class ERROR rows all-time, **none** attributable to a
  nightly leg by session. The nightly's evidence lives in
  `jobs.after_guards`, not in `runs`; a census of the wrong table would have
  answered "no" to the question that decided this brief's scope.

And one shape worth a reader's eye: these rows carry **`exit_code 0` beside
`state "failed"`**. The leg exited zero and was recorded failed, which is the
right outcome, but anything keying on the exit code reads success. 232's
classification does not touch `exit_code` and does not depend on it.

---

## 3. What was built

### 3.1 The classification, at the seam

`becoming.call_json` marks a connection-class failure with
`UNREACHABLE_PREFIX`, matched on the exception NAME (`ConnectError`,
`ConnectTimeout`, `ConnectionRefusedError`, `ConnectionError`,
`TierUnavailable`) the way `GatewayHeld` already was. By name because
`mind/pyproject.toml` declares `dependencies = []`: mind can import neither
`brain` nor `httpx`, so the classes are not importable and `isinstance` is
unavailable. The set is closed and an unrecognised name falls through to the
ordinary error path -- the safe direction, since an unclassified failure must
not silently become a retry.

**The seam's vocabulary is not re-spelled.** `call_json` still returns exactly
`"held"`, because `tests/rules/test_mind_briefing.py:233` asserts a faculty's
outcome carries that word. The widening happens in `nightly.deferrable_why`,
which is where the decision belongs anyway.

### 3.2 `deferred`, a state `error` was hiding

`failed_outcome` now returns `DEFERRED` when `ok: false` came with a reason
meaning **no model ever answered** -- either class. `error` keeps its meaning:
the leg reached a model and did not do its job, which is a fact about the
night that a retry will not change. F2's contract is untouched: a leg with no
`ok` key (predict, loom, the reflective nightlies) is still a success, and so
is `ok: True` with a skipped reason.

### 3.3 The retry

`attempts` rides in `after_guards`. **That is a reading of the schema, not a
preference**: `jobs` has a fixed column set and `Store.set` REFUSES an unknown
key rather than dropping it -- the first cut put `attempts` at the top level
and raised `ColumnError`. Pinned as its own arm so the next author does not
repeat it.

`RETRY_MAX_DAYS = 3`, and the reason is the corpus rather than a round number:
a leg's inputs are `ledger` rows for its target date, which do not expire, so
a digest three days late is still THAT DAY'S digest and not a worse one. The
bound exists at all because an unbounded retry of a date nobody will serve is
how a window fills with corpses. Both recorded failures were single bad
minutes that the next night alone would have caught.

`owed_dates` returns `{date: [faculty]}` oldest-first for the bounded window.
**A date with no stamp at all is not a retry** -- a night that did not happen
is not a leg that owes one, and offering every such date would re-run the
registry over the whole history on the first night after a long outage.

The scheduler's `_run_owed` runs **after** tonight's window, never instead of
it, and reuses machinery the pool already had: `only=` limits the re-offer to
the legs owing that date and `resume=True` skips any that reached success
meanwhile, so "fan-out is non-atomic, do not wholesale re-run" holds
unchanged. A failure in the owed pass is caught and logged; a retry must never
cost the window.

### 3.4 Abandonment

`abandon_exhausted` stamps `abandoned` at the bound with the attempt count and
a reason. It runs **before** the owed pass: both read the same `attempts`, and
the other order would spend a fourth attempt on a leg the bound had retired.

`abandoned` is terminal for retries and deliberately still reads as
**not-success** through `stamped`, so the gap stays visible to
`/health.nightly`, to `digest.gaps` and to `missing_for`. A date that silently
stopped being retried would be a row nobody reads, which is the state 232
exists to fix.

---

## 4. Tests

`tests/rules/test_nightly_retry.py`, **23 arms, all passing**. Blast radius
across the nightly, becoming, faculties, scheduler and briefing suites: **384
passed, 1 skipped, 0 failed.**

The reverse-apply, `test_THE_PRE_232_READER_LOSES_THE_DATE_ON_THIS_EXACT_ROW`,
re-implements `arm_resume`'s reach -- the window's own date and nothing else --
and asserts it offers **nothing** for a date whose window has closed, which is
why `nightly:becoming@2026-10-17` is gone rather than late, then asserts 232
recovers that same row.

**The classifier was mutated back to prove the arms discriminate.** With
`failed_outcome` returning `FAILED` for every `ok: false` (the pre-232
behaviour), `test_AN_UNREACHABLE_ENGINE_DEFERS_WHERE_A_BAD_ANSWER_ERRORS` goes
red with `assert 'failed' == 'deferred'`. The module was restored and asserted
**byte-identical** by sha256.

---

## 5. Owed and open

* **Step 5, the publish read -- gx10-1's**, at the first nightly after the
  publish: the 2026-10-17 `becoming` digest produced on a retry, or the leg's
  `deferred`/`abandoned` stamp with its reason; `/health.nightly` for the
  night; counts with queries.
* **Section 7.3's prose line** is the planning session's; the audit row is
  moved here.
* **A live consequence worth stating:** gates225 advanced `mind.becoming` from
  2026-10-16 to **2026-10-18** when all legs succeeded for that date, so the
  staleness behind 223's date guard is resolved and the interest frame has its
  richest surface again. Only the permanently-lost 10-17 day remains, which is
  exactly the day this retry would have saved. Results 232 must not be read as
  though the frame is still missing a surface.
* **`exit_code 0` beside `state "failed"`** (section 2) is untouched by 232 and
  is a trap for any future reader keying on it.
