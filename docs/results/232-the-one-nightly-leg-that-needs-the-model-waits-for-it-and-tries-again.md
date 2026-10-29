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

---

## 6. The publish on gx10-1 (gx10-1's section; the code is gx10-2's)

*Measured here*, 2026-10-19. 232 was published on gx10-1 as the **ordinary
publish of gx10-2's code**, not as a restart staged to produce a reading — and
by arithmetic rather than by intent that keeps **2026-10-17 inside
`RETRY_MAX_DAYS = 3`** for the 2026-10-20 08:45Z nightly, where waiting a day
would have been *choosing* the `abandoned` stamp.

**THE SPAN** (the 185 rule: the previous restart's tree to this one, with what
went live read from `git diff --name-only`, never from a sentence):

* previous boot `8d8be5d3`, tree **`1b76336b`**, 2026-10-19T09:21:35.746Z
* this boot `2156a901`, tree **`10853be0`**, 2026-10-19T12:05:34.500Z
* **19 paths, 6 of them code**: `brain/src/brain/scheduler/nightly.py`,
  `mind/src/mind/becoming.py`, `mind/src/mind/nightly.py`,
  `tests/rules/test_nightly_retry.py`, `tests/test_push_gate.py`,
  `tools/push_gate.sh`
* **passengers named rather than inferred**: 232 (this task) and **233** (the
  push gate's ANNOUNCE span). Nothing else; the other 13 paths are records.

**THE MODE AND THE RECEIPT.** `tools/receipt_mode.py` classified the span
**LIGHT** — no perception path, no replay-marked test, no shared test
infrastructure, nothing collected only by `test-overlay` — so **no engine stop
and no outage declared**, and `four_gates.sh` would have refused an
`--engine-outage` under LIGHT anyway. Receipt **gates232pub GREEN**, `sum-of-exits
0 over 2 gates: lint 0 test 0`, 11:53:16Z → 12:03:51Z, worktree `/dev/shm/hx232pub`
at tree `10853be0`:

* **9,547 passed / 16 skipped**; replay set **5 passed / 2 skipped**
* `dirty-lines` 0 before and after; `import-site: 4 of 4 resolved inside
  /dev/shm/hx232pub`; `MIDGATE PASS own-cgroup=2`, so the bracket zeros are
  readings and not arithmetic
* **cross-box reconciliation is exact**: gx10-1 9,547+16 and gx10-2's gates233
  9,549+14 are both **9,563**. The difference is the skip set, which is why a
  bare `passed` is never compared across boxes.

**THE GATE AND THE ORDER.** Quiet gate **OPEN on all five clauses**, re-read in
the same call as the restart and chained on `$?` in a variable, never through a
pipe. Clause 5 printed his quiet as **29,759.8 s** and did not wait on it
(courtesy waived by standing word). `tools/restart_ordered.py` exit 0: brain,
then **the store socket ANSWERED after 1.056 s on probe 2** (connect plus a
`get`), then perception — never two unit names on one line, because that races
the brain's `RuntimeDirectory` teardown and cost 12.5 blind minutes on
2026-10-17.

**THE LIVE TREE SITS AT THE RECEIPTED COMMIT, NOT ORIGIN'S TIP.** Origin had
moved to `91048251` by the restart, and the incoming span `2156a901..origin/main`
was **0 code paths** (CLAUDE.md, four briefs, two results files), so the tree was
fast-forwarded to **`2156a901`** — the commit the receipt certifies. All four
`.pth` shas unchanged across the merge (`ecf7a632`, `74a52cf0`, `30109e33`,
`52d413a5`), tree clean at 0 porcelain lines.

**THE DONE LINE READS THE NEW CHILDREN'S OWN FIRST ROWS**, not `systemctl`'s exit:

* brain wrapper 1576894 → **child 1576897**, holding **3 fds** on `hexapod.db`
  (the wrapper holds 0; a step line names the pid that holds the store)
* perception wrapper 1576968 → **child 1576979**
* `brain_started` id 2202143 at 12:05:34.500Z, **`commit=2156a901`**, matching the
  tree the units run from
* **perception's new-child `tick_started` at 12:05:37.962Z — 2.98 s** after
  `systemctl` returned. A perception restart is not done until that row exists:
  at 03:18Z the gap was **13.9 s** and Ryan spoke 0.9 s into it, and the room
  block said "the camera is not ok" about a camera serving 30 ms frames. The gap
  is short here *because the camera is absent*, so there is no decoder warm-up —
  a shorter gap is not a better restart.
* first minute: **0 ERROR, 7 WARNING**, every one chased and every one the
  Pi-is-off shape — 6 `brain.body.gaze_relay` "gaze feed: stale, the document is
  not being rewritten" and 1 "gaze relay: stale (757 ms against a 400 ms
  horizon)". Counts and module names only; this log carries transcripts.
* one `swallowed_exception`, site **`ingest_head.fetch`** — 229's own subject
  with the Pi off, and 229's backoff is what kept it to one row. Read live in
  results 229 section 14.
* `history_reseed` **absent**, with **no swallow row at any `context.*` or
  `history.*` site** in the window: the fourth of that clause's four states
  (nothing was unsealed), not a fault. The mic is unmuted (`state.mute` false),
  so this is recorded as the honest quiet-boot shape rather than inferred.
* knobs the new child runs with, read from its own environ: `BRAIN_SOCIAL_MOMENT=1`,
  `SOCIAL_ANSWER=1`, `SOCIAL_SCENE=1`, `SOCIAL_SPEECH=1`, `SOCIAL_INTERPRET=1`,
  `BRAIN_GAZE_POLICY=0`, `BRAIN_REST_CIRCADIAN=1`, `BRAIN_PRESENCE_CONFIRM=1`,
  `BRAIN_FIRST_CLAUSE_RELEASE=event`, `BRAIN_FIRST_CLAUSE_MIN_S=2.0`,
  `BRAIN_CLAUSE_TRIM_HEAD=0`.

**THE WINDOW'S COST: none, and the clause is a measurement rather than an
assumption.** LIGHT stops no engine, so there was no outage to cost anything, and
the restart's own mute is bounded by the two stamps above. Re-read at 13:48:12Z,
1 h 42 m after the publish: **0 turns of his** (`source IN ('voice','web')`) and
**0 `role='user'` rows of any source** since 12:05:34Z, **0 `person.enter` /
`reappear` / `leave`** rows, the Pi still answering `000` (curl exit 7, which does
not distinguish powered-off from an app not listening), both units `active` with
**NRestarts 0**. The scheduler is firing normally through it (`mind_soma`,
`mind_drives`, `mind_agenda` ×20 each by 13:45Z; `briefing_summarize` twice, which
is a model call, so Tier A is serving).

### 6.1 Step 5, DISCHARGED 2026-10-22 08:2xZ (gx10-1): the retry ran, and this
file's own prediction was wrong

Serves `docs/architecture/personality.md` section 7.3 (the nightly's retry
clause); **no audit row moves** -- 7.3's row was moved by the landing at
b136ea96 and a read that confirms it changes no status word.

The prediction this section carried until today was: "`RETRY_MAX_DAYS` 3 puts
2026-10-17 at the edge of the window today and out of it tomorrow, so a publish
after 2026-10-20 reads `abandoned` for that day, not the retry." **It reads
neither. The retry ran on the 2026-10-20 nightly and succeeded.**

```sql
SELECT key, last_status, updated_at FROM jobs WHERE key='nightly:becoming@2026-10-17';
-- nightly:becoming@2026-10-17 | success | 2026-10-20T08:47:34.676Z
SELECT after_guards FROM jobs WHERE key='nightly:becoming@2026-10-17';
-- outcome.ok true, action "comprehend", date "2026-10-17", ms 65581.5,
-- tier "a", exit_code 0, attempts 1, target_date "2026-10-17", cadence "nightly"
```

The stamp is the 10-20 nightly's own: `nightly_window` ran 08:45:00.001Z and
stamped `success` at 08:47:34.847Z, 171 ms after the leg. So the 2026-10-17
`becoming` digest was produced on the retry, 65.6 s of model work on tier a, on
the first nightly after gx10-1's 2026-10-19T12:05:34Z publish.

The three nightlies since, each `running` -> `success`, with the retry night the
long one (`source='scheduler'`, `$.job='nightly_window'`):

| fire | success | span |
|---|---|---|
| 2026-10-19T08:45:00.002Z | 08:46:18.143Z | 78.1 s |
| 2026-10-20T08:45:00.001Z | 08:47:34.847Z | **154.8 s** |
| 2026-10-21T08:45:00.003Z | 08:46:38.622Z | 98.6 s |

`boundary_0400` fired `success` at 11:00:00 on all three days. `mind.becoming`'s
state row carries `date 2026-10-20`, `updated_at 2026-10-21T08:46:38.483Z`, so
the newest digest is current and nothing downstream stands on a stale one.

**`/health.nightly` for that night is NOT readable and is not reported.**
`/health` is an instant; the night in question is two days past. The `jobs` rows
above are the record that survives, which is the whole reason the stamp exists.

**THE TWO NEW STATUSES HAVE NEVER BEEN WRITTEN**, and this is an instrument
arriving, not a measurement of the robot:

```sql
SELECT last_status, COUNT(*) FROM jobs WHERE key LIKE 'nightly:%' GROUP BY 1;
-- success 846 | timeout 1 | error 1          (848 legs, the denominator)
SELECT key, last_status, updated_at FROM jobs
 WHERE key LIKE 'nightly:%' AND last_status IN ('deferred','abandoned');
-- 0 rows
```

The only two non-success legs are `nightly:becoming@2026-09-28` (`error`,
stamped 2026-09-29T08:45:00.773Z -- the one section 2 records as lost) and
`nightly:people@2026-09-12` (`timeout`, 904,617 ms). Neither can be reached by
the abandon pass; see 6.2.

### 6.2 OPEN, FOR gx10-2 (232's author): the abandon path's reachability

Put here rather than in a message, on the planning session's routing of
2026-10-22. gx10-1 read the edge question it had recorded as unread, at the
lines, and the answer raises a design question that is not gx10-1's to settle.

* The retry predicate is **strict**: `attempts_of(row) < max_days`
  (`mind/nightly.py:664`), so three attempts exhausts it.
* `abandon_exhausted` looks back **four** days: `for back in range(max_days + 1,
  0, -1)` (`mind/nightly.py:689`), against that three-attempt predicate.
* `attempts_of` returns **0 when the key is absent** (`mind/nightly.py:625-647`,
  `int(guards.get("attempts") or 0)`), and the key is absent on **39 of 42**
  `nightly:becoming@*` legs -- 3 carry `attempts: 1`, written by 232's own path.

So `abandoned` is reachable only for a leg that fails inside the last four days
AND accumulates three attempts in `after_guards`. Every leg predating 232 reads
0 attempts for ever, and the two historical failures (2026-09-28, 2026-09-12)
sit permanently outside the four-day lookback, which is why the 0-row census
above is structural. **The question for gx10-2: is that the intended terminal
behaviour** -- i.e. is `abandoned` meant only for failures 232 itself witnessed,
with the pre-232 gaps left as `error` for ever -- **or should the lookback and
the predicate use the same bound?** gx10-1 is not changing either; the reading
is recorded so the choice is made by whoever owns the design.

## SUPERSEDED NOTE on 6.2, 2026-10-29 20:33Z (the planning session; the landing is 249, 4295235d0, and gx10-2's answer in its session)

6.2's question has two halves and both are closed. The "same bound" half has no subject: 249 made `ABANDON_LOOKBACK_DAYS` a DERIVED `RETRY_LOOKBACK_DAYS + 1`, by design, and the bound never excluded the pre-232 legs; the absent `attempts` key did (`attempts_of` returns 0 for an absent key, so those legs can never satisfy the three-attempt predicate however far back the walk reaches; a wider lookback is inert). The intended-behaviour half, answered by 232's author: `abandoned` as defined at `abandon_exhausted` means a leg that used its last offer. The two pre-232 legs were nevertheless written `abandoned` by 249's repair at 2026-10-29T20:30:28Z on the planning session's first ruling, each with an `abandoned_reason` naming the repair and its reading, before the amendment to a separate word reached gx10-1; they stay as written (a second repair on two rows buys nothing the reason field does not already say), and brief 305 widens the state's definition in the code so the rows are true by it: terminal, not success, exhausted by attempts OR retired by a one-off repair that names its reason. Figures above carried with their date: "39 of 42" is 39 of 50 as of 2026-10-29; `RETRY_MAX_DAYS` is gone from the tree after 249's split; only becoming@2026-09-28 was at `error`, people@2026-09-12 at `timeout` off a real 904.6 s run, and `failed_outcome` promotes only on `state == DONE`, so neither could be re-classified from itself (results 249's 5.1 and 5.2 parts).
