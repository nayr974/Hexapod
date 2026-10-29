# 300: the robot's voiced verdicts become its tastes and its opinions

Box **gx10-2**, 2026-10-29. Brief `docs/tasks/300-voiced-verdicts-become-tastes-and-opinions.md`.
Serves `docs/architecture/personality.md` **5.3**. Raw material under `bench/300/`.
Third person.

## 1. What landed

The verdict miner has a producer. `mind/taste.py`'s `tick` has taken a
`classify` callable since task 14 and never had one, nothing scheduled it
behind its own knob, and `becoming.opinion_add` had no caller outside
`tests/`; results 263 read that as "the opinions nightly has run 44 of 44
nights and produced nothing". All three are closed in this landing.

| site | what changed |
|---|---|
| `brain/decision/questions.py` | `VERDICT`, the fifth question: one closed vocabulary of five, acting set `VERDICT_MINTING` as data, floor 0.0 (section 4) |
| `brain/row_keys.py`, `perception/row_keys.py` | `DECISION_KIND_VERDICT`, mirrored (this is what makes the receipt FULL; 253's precedent) |
| `brain/mind_loop/taste_verdict.py` | NEW. `VerdictClassifier`, the constrained target resolver, `build_state`, `objects_in_room` |
| `brain/mind_loop/loop.py` | `_verdict_classifier` (the constructor the knob gates), `_taste_tick`, `mind_taste` moved `JOB_SPECS` -> `knob_jobs`, wall cap 120 -> 60 s |
| `brain/app.py` | `decision_client=lambda: self._decision_client` into `MindLoop` |
| `mind/taste.py` | `Verdict.answer`, `OPINION_SUMMARY_CHARS`, `_turn_date`, the opinion minted in the same tick |
| `mind/becoming.py` | `opinions_load` / `opinions_save`; `nightly_opinions` routed through them |
| `tools/job_grid.py` | the `mind_taste` row rewritten (section 6) |
| `tests/rules/test_taste_verdicts.py` | NEW, 23 arms |

Nothing is spoken, played or unmuted. No store was touched: gx10-2 has none,
and the tests use a `tmp_path` DB named `taste300.db`.

## 2. The classifier, and the one thing the service cannot answer

253's shape, followed: the question is declared ONCE in `questions.py`, its
acting set is data and not an `if` at the call site, and `consume` is the only
place an answer becomes an action.

`verdict` has five options -- `likes`, `dislikes`, `neither`, `not_sincere`,
`unclear` -- which carries the polarity AND the sincerity `taste.Verdict`
wants in one call per line.

**THE TARGET IS NOT A QUESTION ON THE SERVICE, AND THAT IS STRUCTURAL.**
`client.Question.__post_init__` admits 2 to 6 options -- the engine's own
shape -- and rule 123's candidate list is up to FORTY
(`taste.VERDICT_CANDIDATES`). A forty-option closed vocabulary does not exist
on this service, so `taste_verdict.resolve_target` resolves the target here,
constrained to the candidate list the miner built, by the containment rule
`taste.matches` already uses; `accept_verdict` re-checks it either way, so a
resolver fault cannot mint something off the list.

What that costs, stated rather than discovered: a line that praises one thing
and damns another in one breath resolves to ONE target (the longest match,
ties to the earlier candidate, which is the room's objects first). The brief's
"`target` one of the candidates or none" is met; "by the service" is not, and
cannot be until the service takes a larger vocabulary.

## 3. PRE-REGISTRATION -- written before any call was made

Both arms below were written into this file before a single request left the
box. Where a run disagrees with a clause, the disagreement is the finding and
is recorded as it fell.

### 3.1 Arm A: brief 300 step 2, the robot's own twenty. **OWED TO gx10-1.**

gx10-2 has no store and no export of the robot's spoken lines (`bench/` holds
turn metrics -- `bench/299/turns.csv` is 30 rows of lengths and latencies, no
text). The decision service IS live on this box
(`decision-d3-flash.service`, active, `192.168.88.3:8020`), so the blocker is
the LINES and not the service -- which is a different blocker from 253's, and
the direction matters: 253 could not run at all, this one can run the moment
the twenty arrive. The twenty by id are asked of gx10-1 in the DONE line.

Pre-registered, for twenty of the robot's own spoken lines, each asked THREE
times (`--repeats 3`), thresholds fixed here:

* **Clause 1, raw agreement.** All three answers identical, over the twenty.
  **Accepted at >= 0.80** (16 of 20).
* **Clause 2, agreement given an informative first answer.** The same, over
  the subset whose FIRST answer was not `unclear`. **Accepted at >= 0.85.**
* **The denominator is LINES, not calls** -- 253's own correction, whose
  clauses were denominated in calls where the unit is pairs.
* **The `unclear` rate is reported whatever happens**, as its own number: a
  line answered `unclear` three times passes clause 1 perfectly, so a wrong
  question is invisible in both clauses above.
* **What counts as a failure to reproduce:** either clause under its
  threshold. The consequence is fixed here and not after the numbers: the
  acting set stays as it is, the knob stays OFF, and the question is recorded
  as telemetry rather than a producer -- `BRAIN_MIND_TASTE_VERDICTS` is not
  recommended to Ryan until both clauses pass.
* **No floor is set from these twenty either way** (fitting to the test set;
  255's rule and 253's own fault).

### 3.2 Arm B: the shape run, on this box, this hour

A DIFFERENT POPULATION and labelled as one everywhere: twelve CONSTRUCTED
sentences in the robot's voice (`bench/300/shape-lines.json`, written before
the first call), three repeats, 36 calls. Its question is not "is the
classifier right about Ryan's robot" -- it cannot be, these are not the
robot's lines -- but the two things that can be answered without a store:

* **B1, the shape.** The production entry point reaches the live service and
  gets a vector this client accepts (CLAUDE.md: "the production entry point
  runs once against the target's shape"). **Accepted at 36 of 36 answered.**
* **B2, self-consistency.** All three answers identical, per line.
  **Accepted at >= 0.80** (10 of 12). Same clause as A1, on a set whose
  labels are the author's own, so it measures the SERVICE's stability and
  not its accuracy.
* **B3, latency against the live budget.** The live client's budget is 250 ms
  total. **Accepted if p95 `latency_ms` < 250.** A failure here is a finding
  about the miner's cadence, not about the question.
* Intent agreement (does `verdict_pos` get `likes`) is REPORTED and
  **pre-registered as having NO threshold**: twelve sentences written by the
  same agent that wrote the question's instructions is not a held-out set, so
  a number off it would read as an accuracy claim. Printed only so the twenty
  have something to be compared against.

## 4. Arm B as it fell, and the clause that passed for the wrong reason

`bench/300/shape-run.json` (36 calls, `decision-d3-flash.service` on
192.168.88.3:8020, 2026-10-29), read by `bench/300/summarise.py`:

| clause | pre-registered | measured | verdict |
|---|---|---|---|
| B1 shape | 36 of 36 answered | **36 of 36**, `fallbacks` empty | PASS |
| B2 self-consistency | >= 0.80 of 12 | **12 of 12 = 1.00** | PASS, see below |
| B3 latency | p95 < 250 ms | **p50 115, p95 131, max 137** | PASS |
| intent agreement | no threshold, reported | 12 of 12 matched the author's label | reported |

**B2 PASSED BY CONSTRUCTION AND IS THEREFORE NOT EVIDENCE, WHICH THE
PRE-REGISTRATION DID NOT SAY AND 253 ALREADY KNEW.** `top_p` is identical to
six decimal places across all three repeats of every one of the twelve lines.
Nothing is sampled: the service returns a probability map over a closed
vocabulary in one forward pass, so there is no run-to-run variation for a
repeat to find. Results 253's step 3 recorded exactly this ("clause 1 passing
by construction"), and `brain/decision/__init__.py`'s own header has said it
since task 158 -- results 157: "twenty identical requests returned twenty
BIT-IDENTICAL probability vectors". The premise was in the tree, in the
package this landing edits, and section 3 restated the clause anyway.
That is the disagreement with the pre-registration and it is recorded as it
fell: **clause A1 and clause B2 cannot fail on this service, and a reader
should not count them.** What a repeat CAN still catch is a non-deterministic
deploy -- a sampled or batched server -- so the clause is kept as a tripwire
and demoted from evidence. Arm A's informative weight is its `unclear` rate
and its intent agreement, not its agreement across repeats.

**THE THIRD STATE WAS NEVER PRODUCED, AND THAT IS NOT EVIDENCE IT CANNOT BE.**
`unclear` is 0 of 36. The twelve lines were written to be answerable, so this
set contains no case built to make the question hedge: the `unclear` path is
pinned by test (`test_AN_ANSWER_THAT_DECLINES_ADVANCES_THE_CURSOR`,
`test_THE_THREE_DECLINING_ANSWERS_ARE_DISTINGUISHABLE_IN_THE_ROWS`) and is
**unobserved in production**. Listed untested, per CLAUDE.md.

**A FLOOR COPIED FROM `dismissal` WOULD HAVE EATEN A CORRECT ANSWER.** `top_p`
ranges 0.4520 to 0.9957, median 0.9602. The minimum is line 10, a correct
`not_sincere` on "you always say you love that mug, which I find very funny"
-- below `dismissal`'s 0.55 and far below the 0.8/0.9 every pre-253 floor
used. On this set a 0.55 floor would reject 1 of 12 and a 0.9 floor 2 of 12.
That is one more measurement against setting a floor by analogy (255's rule),
and it is still NOT a basis for choosing one: twelve author-written sentences
are not a held-out set. The shipped value stays 0.0 and the acting set is the
whole mechanism (271's shape for `dismissal`).

Latency: 115 ms p50 at 150-181 state chars, inside the live 250 ms budget with
~2x headroom, and in line with results 157's 109/114. Fifty lines in a batch is
therefore about 6 s of service time against the job's 60 s wall cap.

## 5. Three states, four, and what the rows can tell apart

The measurement caution this landing was most exposed to is the one where a
classifier that cannot answer is read as a classifier answering no. Four
states are kept apart, each with its own arm:

| state | what the engine said | cursor | the row says |
|---|---|---|---|
| mints | `likes` / `dislikes` | advances | `answer`, `minted: true` |
| declines | `neither` | advances | `answer: neither`, `polarity: 0` |
| declines | `not_sincere` | advances | `answer: not_sincere`, `sincere: false` |
| CANNOT TELL | `unclear` | advances | `answer: unclear`, `sincere: TRUE` |
| NO ANSWER | nothing (down, 401, malformed) | **does not advance** | no shadow row; one `verdict_classifier` row with `unavailable` |

`Verdict.answer` is the new field that makes this readable: before it, three
different answers all arrived as `target=None, polarity=0` and a census on
polarity could not separate them. `unclear` is `sincere: True` deliberately --
unknown is not insincere, and the two decline for different reasons.

The fourth state is the only one that stops the scan (rule 125). It is a
`VerdictUnavailable` raised by the classifier, caught by `tick`, and never
reaching the loop; the tick still writes its one countable row, including the
case the brief did not name -- **knob ON with no client configured**, which
otherwise looks exactly like a tick that found nothing (`client: false`).

## 6. The job, the knob, and the grid

`mind_taste` was in `JOB_SPECS` unconditionally and fired `*/15 6-22` with
`classify=None` on every box: 68 dry runs a day, a healthy `last_status`, and
nothing read. It now lives in `knob_jobs()` behind `BRAIN_MIND_TASTE_VERDICTS`
(allowlist, default off), so with the knob off there is no job and
`/health.mind.jobs.registered` says so. Wall cap 120 -> 60 s per the brief; the
worst case is 50 lines x 250 ms = 12.5 s plus two state writes.

The knob's liveness is `MindLoop._verdict_classifier`, named in the child's
log at INFO with the question, its options, its floor and its acting set. Knob
on with no `BRAIN_DECISION_URL` logs a WARNING and counts.

**THE GRID ROW STAYS `no model`, FOR A NEW REASON, AND THE ROW IS REWRITTEN
RATHER THAN FLIPPED.** `tools/job_grid.py`'s question is literally "is it safe
to stop the engine" -- Tier A, the vLLM container whose weights take about nine
minutes to load. The classifier calls the DECISION SERVICE on gx10-2, which no
receipt stops. Answering `model=True` would be true of the word and false of
the question, and the cost is exact: this cron fires every 15 min from 06:00 to
22:00 local, so **no daytime receipt could ever start on either box**. The row
now says that, names the unit, and says the day a taste path calls Tier A it
flips. Span 120 -> 60 s to match the cap.

## 7. Rules exercised, and the two that are not

* **`primed` has no production source.** Rule 124's self-prime guard takes
  "a target the self already said out loud THIS TICK", and the miner is a
  batch over historical turns, so the phrase has no referent at the call
  site; the loop passes nothing. The guard is driven by test
  (`test_THE_PRIMED_SET_DROPS_A_VERDICT`) and is **untested in production**.
  It is not dead code: a later live-tick caller has it.
* **`unclear` unobserved in production** (section 4).
* `objects` comes from `state.room_now.objects` through
  `turn/gates.read_room`, the one reader CLAUDE.md names -- no second
  spelling of the row.
* The opinion is written through `becoming.opinions_load/save`, so
  `state.mind.opinions` keeps `writer = mind.becoming` and the taste row keeps
  `writer = mind.taste`; asserted by test against the `writer` column.
* The opinion's date is the TURN's (`turns.ts`, which the store writes), never
  `date.today()`; no date literal is in the new tests, each reads the row it
  seeded.
* `nightly_opinions` is driven once over two minted opinions and promotes both
  (`test_NIGHTLY_OPINIONS_PROMOTES_TWO_MINTED_OPINIONS`), which is the first
  time that nightly has had anything to promote in 44 nights.

## 8. The blocking primitive, allowlisted rather than evaded

`tests/rules/test_decision_off_the_loop.py` pinned that NO production path
calls `DecisionClient.decide` (the blocking one). `taste_verdict.py` does, and
the pin now carries a one-entry allowlist by path with its reason rather than
the attribute being renamed out of the AST check's way.

The reason: `MindLoop.tick_taste` runs the whole miner inside
`asyncio.to_thread`, so there is no event loop under the call -- which is the
carve-out `client.decide`'s own docstring already states. `decide_nowait`
would be wrong here rather than slower: it defers and answers None, and a None
at this seam is rule 125's "stop the scan, do not advance the cursor", so
every first pass over a batch would read as a dead service and the cursor
would never move.

## 9. What is NOT live, and what has to happen next

* `brain/` and `mind/` come into force at the RESTART, not at the pull. The
  publishing restart is gx10-1's or Ryan's. `tools/` (the grid row) and tests
  take effect at the PULL.
* `BRAIN_MIND_TASTE_VERDICTS` is OFF everywhere and is **not recommended to
  Ryan until arm A passes** (section 3.1). The one `brain.env` line is his.
* **Arm A is owed to gx10-1**: twenty of the robot's own spoken lines by id,
  each asked three times with `bench/300/ask_verdict.py --repeats 3`. The
  script runs unchanged on gx10-1 if `HEXAPOD_BIND_ADDR` is replaced by that
  box's `BRAIN_DECISION_URL`; its pre-registration is section 3.1 and must
  not be rewritten after the numbers.
* 5.3's audit row moves to BUILT-OFF with "verdicts BUILT, knob off until
  Ryan's line". 5.3's prose is the planning session's and is untouched.
## 10. The receipt

**gates300a, FULL, GREEN.** `~/bench-archive/300/gates300a/`, tree
`4d1f25bbeff2cf2ab4726a139be443c8a4ec0a76`, HEAD `95575928`, on origin
2026-10-29T18:50:04Z.

The mode is the classifier's and the reason line is quoted as it printed:

> `mode: FULL`
> `reason: FULL: perception/src/perception/row_keys.py is under perception/ (the replay arm's subject)`
> `span: 19 path(s) (origin/main..HEAD)`

253's precedent exactly: a new decision kind must be mirrored into
`perception/row_keys.py` (`tests/rules/test_row_keys.py` holds the two equal),
and a `perception/` path is FULL by prefix.

```
RECEIPT end 2026-10-29T18:49:44Z sum-of-exits 0 over 5 gates:
  lint 0  test 0  test-overlay 0  test-orders 0  test-clock 0
test          10,857 passed, 15 skipped, 17 deselected, 1 xfailed  (11:27)
test-overlay  34 passed
test-orders   3 orders, 10,857 passed each (11:25 / 11:49 / 11:36)
test-clock    +30, +180, +400 all OK: the 5 known artefacts, nothing else
dirty-lines-after 0; census foreign=0 at every gate boundary
new file      tests/rules/test_taste_verdicts.py: 23 passed
```

**NO OUTAGE WAS TAKEN AND THE RECEIPT SAYS SO:** `TierA=000 -- 000 HERE MEANS
ABSENT: nothing was stopped and this receipt took NO outage` (no
`qwen38-flash` container on this box). gx10-2's live units -- STT, the second
pass, TTS, Tier B, the decision service -- ran untouched; the shape run in
section 4 is the only traffic this landing sent any of them. `engine=3` in
the DONE line is that same absence at the restore end, not a failure.

Pre-registration honoured: section 3 was written to this file before section
4's numbers were taken, and the one disagreement with it (clause B2 passing by
construction) is recorded in section 4 as it fell.

## 11. gx10-1's publish line (2026-10-29)

Published at the **one gated restart carrying 300 and 303 at
2026-10-29T20:39:53.636Z**, gx10-1's clock; the full step line, the in-force
instruments and the pid resolution are in results 303 §"gx10-1, step 4", which
is the same restart. Span `ef19b9d99..0be721b14`, 23 code paths, brain child
**3966080 → 4168949**, perception **3966262 → 4169137** (perception confirmed
by its own `tick_started` at 20:40:05.246Z). `mind/becoming.py` and
`mind/taste.py` are **in force** in pid 4168949: their `__pycache__` mtime
(20:19:15Z) predates the child, so the **source mtime and size embedded in each
`.pyc` header** were read instead and match each source exactly
(`1793300008`/`72193`, `1793300008`/`26699`).

**`BRAIN_MIND_TASTE_VERDICTS` IS OFF AND THE FIRST LIVE TICK WROTE NOTHING,
BECAUSE THERE WAS NO FIRST LIVE TICK.** Read from the running child, not from a
default: the name has **0 assignments in `brain.env`'s 460 lines** and is
**absent from pid 4168949's environ**; `loop.py:384`'s `flag()` is the
allowlist form over a `False` default. The knob's liveness is the constructor
it gates, and the positive instrument is
**`/health.mind.jobs.registered`: 20 jobs, `mind_taste` not among them** (nor
among the 3 `superseded`), exactly as `loop.py`'s own comment predicted.
Counts, all **0 since `brain_started` 20:40:00.339Z**: `mind_taste` ledger rows
0 (all-time control 0), `opinions` rows 0 (control 50, last written
08:45:00.270Z by the nightly), `state` keys matching `mind.taste*` **1** — the
miner's cursor, unmoved.

**The stale `jobs` row is the trap this landing creates, and it is recorded.**
`jobs.mind_taste` still reads `last_start=2026-10-29T20:30:00.060Z`,
`last_status=success`, `wall_cap_s=120.0` — the pre-300 **unconditional**
registration, written by the child that died at this restart. Step 3 sets the
cap to **60**, so `120.0` is itself proof the new child never re-registered it.
A reader asking "is the verdict miner armed?" of that row gets `success` and is
wrong; `/health` is the surface that answers. Tested as a prediction rather
than asserted: `TASTE_CRON` is `*/15 6-22 * * *`, so an armed job fires at
**20:45:00Z** — across all 24 watcher samples from 20:43:32Z to 20:57:02Z,
which straddle that instant, the row never moved off
`20:30:00.060Z | success | 120.0` (`bench/303/publish-watch-first-rows.txt`).

**Arm A is still owed** (§9): the twenty-line reproducibility run on this box's
`BRAIN_DECISION_URL`, pre-registered in §3.1, was not part of this publish and
must precede any recommendation of the `brain.env` line to Ryan.
