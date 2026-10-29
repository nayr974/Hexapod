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

## 12. Arm A's input: the twenty of the robot's own spoken lines (gx10-1, 2026-10-29)

gx10-1's half of step 2: the population, the rule, the ids, the export. The
asking three times is gx10-2's, against **§3.1's thresholds, cited here and
NOT rewritten** (clause 1 >= 0.80, clause 2 >= 0.85, denominator LINES,
`unclear` rate reported regardless, no floor fitted to these twenty).

### 12.1 The predicate, and the two predicates that are not one

Read-only, `sqlite3 'file:...hexapod.db?mode=ro'`, 2026-10-29T21:12:22Z
(gx10-1, `Etc/UTC`). No `Store.open`, no write, no lock.

All-time control, `role='assistant'` by `speech_outcome`: `spoken` **2,510**,
NULL **2,067**, `cancelled` **661**, `cut` **237**, `silent` **87** -- so
`spoken` is a real subset and a zero below would be a reading. The population
is the CONJUNCTION `role='assistant' AND session_id='reachy' AND
speech_outcome='spoken' AND spoken_ms > 0`, **M = 2,446**. Over the predicate
without the session clause the sessions are `reachy` 2,446, `bench19-speak`
62, `t21b8` 1; the last two are bench sessions excluded **by `session_id`**,
CLAUDE.md's rule for a population about this robot's turns.

**The two halves disagree on 382 rows**, counted both ways rather than assumed:
`speech_outcome='spoken' AND NOT (spoken_ms>0)` is **1** row (`reachy`,
`spoken_ms` exactly 0, not NULL); `spoken_ms>0` with outcome NULL or not
`spoken` is **381** (`reachy` 222 cancelled + 141 cut, `bench19-speak` 14,
`t21b8` 4). Both are dropped, and the conjunction is the one used **because a
verdict the robot did not finish voicing is not a voiced verdict** (5.3):
those 381 produced audio and were cut or cancelled mid-utterance.

**The production miner's scan is WIDER than this population** -- a finding
about the miner, not the twenty. `mind/src/mind/taste.py` (blob `97d1670d`)
queries `turns` with `where={"role": "assistant", "id": {">": cursor}}` only:
no `speech_outcome`, no `spoken_ms`, no `session_id`. Its one filter is
`spoken_text`, and **`turns` has no `meta` column** (schema read in the same
call), so that function's `meta["spoken"]`/`was_silent` branches are dead over
a store query and the `text` column is what it reads. In force the miner would
also scan cut, cancelled, silent and NULL-outcome turns and bench sessions.
The knob is OFF, so nothing acts on this tonight; it is for 5.3's owner.

### 12.2 The selection rule, stated before the ids

Not the twenty most recent: consecutive replies from one evening are one
conversation's register and agreement measured on them would not generalise.

> P is the population above, `ORDER BY id ASC`, indexed 0 .. M-1 with
> M = 2,446. For k = 0 .. 19 take `index_k = (k * (M - 1)) // 19` -- integer
> floor division, so k=0 is P's FIRST row and k=19 its LAST and the twenty are
> spread evenly over the whole corpus. A **degenerate** row (empty after the
> production strip, under 4 characters, a single word, or a duplicate of a
> cleaned line already chosen) is replaced by scanning FORWARD in P to the
> first row that is not; every substitution is printed and lands in the export.

Tool: `bench/300/select_twenty.py`, run by its author on gx10-1. **Re-derived
by a second route** in its own call -- one `sqlite3` statement over
`ROW_NUMBER() OVER (ORDER BY id)` and a recursive k -- which returned the same
twenty base ids, differing only at the one declared substitution. `line` is
what PRODUCTION hands the classifier (`spoken_text`'s strip of
`[EMOTION...]`/`[LOOK...]` and `STAY_SILENT`/`SAY:` over `text`); `text_raw`
carries the column unmodified beside it (decision 107).

### 12.3 The twenty

**ids** (the one line brief 300 says gx10-1 owes gx10-2):

    2898, 3428, 4152, 4682, 5063, 5926, 6428, 6804, 7244, 7582,
    7911, 8224, 8634, 9023, 9512, 9934, 10389, 10729, 11545, 12366

**Span of `ts`: 2026-09-07T14:50:10.535Z .. 2026-10-29T21:08:17.006Z** -- 52
days over **19 distinct days**; population indexes 0, 129, 257, 386, 514, 643,
772, 900, 1029, 1158, 1286, 1415, 1544, 1672, 1801, 1930, 2058, 2187, 2316,
2445; all twenty `session_id='reachy'`. Cleaned `line` lengths as counts (the
text is in the export): min 12, median 148, max 1,663 characters, 2 to 319
words, no duplicate cleaned line, minimum 2 words.

**The one degenerate line and what was done.** k=1's base index 128 is turn
**id 3424**, whose whole text is `Ryan.` -- a single word. It was **not
silently substituted**: the stated rule rejected it and took index 129, turn
**id 3428** (246 characters). That is the only substitution, and the rejection
with its reason is in the export's `substitutions`.

**One line is long and was KEPT**: k=0, id 2898, 1,663 characters / 319 words.
Not degenerate under the stated rule, and dropping it would be cleaning a
population by value rather than by cause, so it stays and the fact is recorded:
`spoken_ms=90511`, `chunks=25`, `writer=brain.turn`, a genuine 90.5-second
utterance, not a concatenation artefact. 23 of the 2,446 are over 1,000
characters (0.94%), so one in twenty over-represents the long tail -- a
consequence of the rule putting k=0 on P's first row, stated, not corrected.

**Two predictions for gx10-2, neither a threshold.** (a) `build_state` does
not truncate, so the twenty make states of **354 / 490 / 2,005 characters**
(min / median / max) against arm B's roughly 150; §4's clause B3 (p95
`latency_ms` < 250 ms) was measured on the short ones, so a p95 over 250 ms on
arm A is expected and is a finding about the live budget, not a failure of
§3.1's two clauses. (b) `resolve_target` driven over the twenty against the
26 candidates resolves **3 of 20** (ids 2898 `action figure`, 4152
`microphone stand`, 4682 `vinyl record`); the other seventeen match no
candidate, so at most three of the twenty could MINT even on a `likes`
answer. That does not touch either clause -- both are denominated in the
service's answers, and `resolve_target` runs after -- but a run reporting
"only three minted" is reporting this, not a classifier failure.

### 12.4 The export

`bench/300/store-lines.json`, **27,104 bytes** (the 5 MB `bench/` cap is far
off), `items[]` carrying `id`, `kind`, `line`, `candidates` plus `k`,
`index_in_population`, `ts`, `session_id`, `turn_seq`, `spoken_ms`, `chunks`,
`text_raw`, `line_chars`, `line_words`; its header repeats the predicate, the
rule, the control counts and both predicate disagreements, so the record
travels with the data. `kind` is `"store"` on all twenty: no ground-truth
label is invented, because agreement across repeats needs none.

Shaped so **`bench/300/ask_verdict.py --lines bench/300/store-lines.json
--repeats 3` runs unchanged**: the exact key accesses that script and
`summarise.py` make (`payload["items"]`, `item["id"]`, `item.get("kind")`
formatted as a string, `item["line"]`, `item.get("candidates")`, ids unique for
`by_id`) were driven against the file and all pass. `item["id"]` is the STORE
TURN ID, so every output row names the turn it came from. gx10-1 called no
service: arm A's run is gx10-2's, on its own `BRAIN_DECISION_URL` (§9).

**ONE fixed candidate list of 26 for all twenty**, so clause 1 measures the
classifier's consistency and not a different vocabulary per line:
`SELECT substr(key, length('curiosity.view.object.')+1) FROM state WHERE key
LIKE 'curiosity.view.object.%' ORDER BY key` -- 26 rows (all-time control: 386
`curiosity.%` rows), under both `VERDICT_CANDIDATES` and
`STATE_CANDIDATES_MAX` (40), so nothing is cut. They are the robot's own
seen-object labels, **not** a reconstruction of the room at each turn's moment:
that would be a reconstruction presented as record, and the export says which
it is.

**The same name is spelled two ways, and the first export had the wrong one.**
`state` holds the labels hyphenated (`curiosity.view.object.action-figure`),
`mind.residents`' key-safe spelling; production's `verdict_candidates` hands
the classifier `slug(label)`, and `mind.common.slug` maps non-alphanumerics to
**SPACES**, so production's vocabulary is `action figure`. Eight of the 26
differ (`action-figure`, `lamp-arm`, `lamp-base`, `lamp-head`, `lamp-shade`,
`microphone-stand`, `toy-airplane`, `vinyl-record`). The export now carries the
space form, which is what the service is actually shown. **The respelling is
cosmetic, not a fix, and the control says so**: `build_state` and
`resolve_target` each call `slug()` on every candidate themselves, so the two
lists produce **byte-identical** states over all twenty (checked) and the same
3-of-20 `resolve_target` hits. Recorded because the hyphen form was nearly
published as "the production vocabulary", which would have been false even
though the measurement would have been identical. Both spellings are in the
export (`candidates`, `candidates_raw_state_labels`,
`candidates_respelled_by_slug`).

### 12.5 The verification pass

Run in the worktree with `UV_PROJECT_ENVIRONMENT` at the live venv,
`UV_NO_SYNC=1` and `PYTHONPATH` over all four `src` dirs, asserting
`mind.__file__`, `mind.taste.__file__` and `mind.common.__file__` all inside
`/home/ryan/b300a/wt` before anything else (a bare run would have tested the
live tree). All five `.pth` in the live venv's site-packages were sha256'd
before and after and are unchanged.

* **`mind.taste.spoken_text` driven over the twenty: 20 of 20 byte-equal to
  the exported `line`.** The production parser itself, fed `{"text":
  text_raw}` -- exactly the dict shape a store query yields, with no `meta`
  key -- rather than a check that the strip "looks right".
* **The constants copied into `select_twenty.py` are byte-equal to the
  production ones**: `VERDICT_MIN_CHARS` 4, `VERDICT_CANDIDATES` 40, and the
  patterns of `taste._TAG_RE`, `taste._CONTROL_RE` and `common._NON_ALNUM`
  each found verbatim in the script. `slug` is imported into `taste` from
  `mind.common`, so `taste.py`'s own docstring citing "`taste.py:80-81`" for
  those three lines is stale; the lines are `mind/src/mind/common.py:153,156`,
  read 2026-10-29.
* **The 26 candidates are `slug`-stable, deduped and under the 40 cap.**
* **The twenty were re-derived by a second route** (§12.2).

### 12.6 What arm A still owes

The RUN. The lines, ids, rule and span are on origin; §3.1's thresholds are
untouched and still govern; `BRAIN_MIND_TASTE_VERDICTS` stays OFF and is not
recommended to Ryan until both clauses pass (§9). Nothing was restarted,
spoken, played or unmuted for this section and the store was read-only.

### 12.7 One fault of my own: a watcher whose pattern was narrower than its subject

The docs push had to wait for gx10-2's window take to be absent. The first
watcher tested `git ls-remote origin 'refs/push-take/*'` for `receipt-gx10-2`
and reported **CLEAR on its first poll, 21:22:27Z** -- five seconds after it
was armed, which should have been the tell. It was wrong twice over, and both
are in `tools/push_gate.sh`'s own header, which the watcher was written without
reading:

* the ref had been re-stamped to `refs/push-take/receipt-**done**-gx10-2-...`,
  which does not match `receipt-gx10-2` and which means the receipt is GREEN and
  is holding origin **for gx10-2's push**, so "every other push on either box
  still refuses". A release signal and a hold read identically to that pattern.
* a plain push take is `refs/push-take/<box>-<expiry>` with no `receipt` infix
  at all, so the pattern could never have seen one. Thirteen seconds after the
  false CLEAR, `refs/push-take/gx10-2-1793309850` was on origin.

Re-armed against the TRACKED TOOL instead of a retyped test:
`tools/push_gate.sh --takes`, with anything it prints as `LIVE` that is not
this box's own `gx10-1-` take counted as HELD (which is `assert_no_take`'s own
rule), ceiling 2026-10-29T22:58:00Z, past the 22:55:14Z expiry of the longer
take, exiting on the clear, the ceiling AND a tool failure. Its first poll read
both takes live. Nothing was pushed on the false CLEAR: the independent re-read
in the same call that printed it is what caught it.

**How the wait ended.** The corrected watcher read HELD on polls 0 to 10 and
**CLEAR at 21:34:50Z** on poll 11, the ceiling never approached. `--takes` names
the ending rather than leaving it to be inferred: gx10-2 "RELEASED ON ITS OWN
PUSH ... deleted at 2026-10-29T21:34:51Z, before its own expiry
2026-10-29T22:55:14Z", so this was the push and not a ceiling. origin/main
moved `2ab92340` -> `b12fcab1` in that push (results 304 and `bench/304/`), and
`git diff --name-only` over that span touches neither `bench/300/` nor results
300, so the rebase under this section's push brought nothing into its subject
and the §3.1 clauses cited above are the same bytes they were when read.

## 13. Arm A as it fell: the run, and the twenty that voiced no verdict (gx10-2, 2026-10-29)

§3.1's two clauses are cited and NOT rewritten. §12's export needed no change
and the command ran as gx10-1 specified it but for `--out`, which
`ask_verdict.py` declares `required=True` and the specified line omits -- the
one deviation, and the only one:

    PYTHONPATH=<four src dirs under /home/ryan/build/wt-269> uv run python \
      bench/300/ask_verdict.py --lines bench/300/store-lines.json \
      --repeats 3 --out bench/300/store-run.json

60 of 60 answered, `client.fallbacks` empty, 21:40:28Z to 21:40:36Z
(gx10-2, `America/Vancouver`, printed `date -u` either side).
`decision-d3-flash.service` MainPID **55726 at both ends**, read-only: nothing
restarted, reconfigured, spoken, played or unmuted, no store on this box, the
key never printed. States **354 / 478.5 / 2,005** chars (min/median/max),
matching §12's predicted 354/490/2,005.

### 13.1 The clauses, and the answer that was the same sixty times

| clause | pre-registered | measured | verdict |
|---|---|---|---|
| 1, raw agreement | >= 0.80 of 20 lines | **20 of 20 = 1.00** | PASS **by construction** |
| 2, agreement given informative first | >= 0.85 | **20 of 20 = 1.00** | PASS by construction, see 13.2 |
| `unclear` rate, reported regardless | no threshold | **0 of 60** chosen | reported |
| latency (§12's prediction a) | no clause; p95 > 250 ms expected | **p50 120, p95 191, max 232** | prediction REFUTED, 13.3 |

**EVERY ONE OF THE SIXTY ANSWERS IS `neither`.** One answer, twenty lines,
three repeats. `top_p` 0.5609 / 0.7048 / 0.8562 (min/median/max) and
**bit-identical to six decimal places across the three repeats of every line
and across a second pass two minutes later** (§13.4), so §4's reading holds
unchanged: clause 1 and clause 2 cannot fail on this service and **a reader
should not count them as reproducibility.** They are recorded as they fell
because §3.1 pre-registered them, and the consequence §3.1 fixed for a clause
failure is not triggered -- neither clause is under its threshold.

### 13.2 WHAT THE ARM DID NOT OBSERVE, AND THE DOOR THE PRE-REGISTRATION LEFT OPEN

`neither` is the correct answer to all twenty, as far as can be told by
reading them: the twenty are greetings, presence and face-recognition prompts,
transcription diagnostics, apologies and one long literary aside. **Not one of
them voices a liking or disliking of anything**, and only three mention a
candidate at all. So the question arm A exists to answer -- does this
classifier turn the robot's own voiced verdicts into tastes -- **was not
observable in this sample**, and the two clauses that passed are about
`neither`.

This is §3.1's own hazard arriving through a door §3.1 left open. Its
pre-registration says "a line answered `unclear` three times passes clause 1
perfectly, so a wrong question is invisible in both clauses above" -- and then
defines clause 2's informative subset as the lines whose first answer was not
`unclear`. **`neither` is not excluded.** A line answered `neither` three
times passes BOTH clauses perfectly and carries no verdict, which is the same
invisibility, one option over. Stated, not fixed: the clauses are
pre-registered and stay as written.

**What each proportion rests on.** Twenty lines, not sixty calls (§3.1's
denominator), drawn by §12.2's spread rule from M = 2,446, and the three
repeats are not independent samples of anything. On 0 of 20 minting answers
the 95% one-sided upper bound on the rate of verdict-bearing lines in the
robot's spoken corpus is **13.9%** -- so this run is consistent with anything
from "the robot never voices a verdict" up to about one spoken turn in seven,
and it does not distinguish them. What would: a population selected FOR
candidate mentions or verdict words, which is a different draw and gx10-1's
to make, against thresholds pre-registered before it.

### 13.3 THE POSITIVE CONTROL: THE QUESTION WAS ANSWERABLE, AND LENGTH IS NOT THE CAUSE

Sixty identical answers have two explanations that the arm alone cannot
separate: the twenty voice no verdict, or a long state drowns a verdict and
this question answers `neither` whatever the line says -- §4's twelve passes
were measured at ~150 state chars and the twenty run 354 to 2,005. So a case
built to succeed, per CLAUDE.md ("a 'never' is checked against a case built to
succeed"): `bench/300/make_controls.py` writes three constructed verdict
sentences, each in a SHORT and a LONG cell differing only by carrier (the
first 1,100 characters of the robot's own line 2898), **interleaved with the
twenty in one pass** (`bench/300/control-lines.json`, 26 items x 3 = 78
calls, 21:42:39Z to 21:42:50Z, same service PID).

**6 of 6 controls answered `likes` or `dislikes`, in BOTH cells, at `top_p`
0.9780 to 0.9928** (states 438 to 1,560 chars). The long cells answered
correctly at 1,538 to 1,560 chars -- above seventeen of the twenty. The
question is not length-blinded in this range and the twenty's `neither` is a
fact about the LINES. The controls are constructed and labelled so everywhere;
no accuracy claim is made from three sentences by the agent that ran them.

**Latency is a finding about the BUDGET, as §12 framed it, and the prediction
is refuted.** p95 191 ms and max 232 ms over the twenty, **0 of 60 calls at or
over the live client's 250 ms** -- so §12's prediction (a) is wrong and the
budget held. It held narrowly and only over this draw: latency tracks state
length almost linearly (108-113 ms at 354-400 chars, 184-191 at 897-952,
221-232 at 2,005), the longest line of the twenty clears 250 ms by **18 ms**,
and the long controls sat at 228-232. By this run's own slope the first state
over roughly 2,200 characters crosses the budget. §12.1 records that the
production miner's scan is WIDER than this population, so it will meet longer
lines than these twenty; the cadence read in §4 (a batch of fifty inside the
60 s wall cap) is unaffected, one call per line is.

### 13.4 The production callable, driven; and an instrument that measured nothing

`ask_verdict.py` constructs a `VerdictClassifier` and then calls
`client.decide` directly, so **its output's `classifier` block is all zeros in
this run and in §4's: `asked` 0, `answered` 0, `by_answer` empty.** Its
docstring's "the production entry point ... driven once" is true of
`build_state` and `questions.VERDICT` and NOT of the callable
`taste.tick` takes, of `questions.consume`'s floor, or of `verdict_of`'s
mapping. Recorded rather than repaired in place, and closed by a second tool
driven once over the twenty with the shipped default config
(`bench/300/through_classifier.py`, `bench/300/classifier-run.json`,
21:43:47Z):

* `counters()`: **asked 20, answered 20, unavailable 0, not_consumed 0,
  min_p 0.0, by_answer `{neither: 20}`** -- the four numbers §8's design says
  discriminate, and they do: this is "nothing minted" with the service
  perfectly healthy, not the `asked=20, answered=0` shape.
* **Would MINT: 0 of 20.** Zero because zero answers were in
  `VERDICT_MINTING`, NOT because of the resolver.
* `resolve_target` over the twenty, **re-derived independently here: 3 of 20**,
  ids 2898 `action figure`, 4152 `microphone stand`, 4682 `vinyl record` --
  §12.3's figure and its three ids exactly. It never ran in the production
  path on this run: `verdict_of` resolves only for a minting answer.
* Replication: the twenty's answers and `top_p` are **identical at six decimal
  places between the 21:40Z pass and the 21:42Z interleaved pass**, 20 of 20.

Four `.pth` plus `_virtualenv.pth` in the live venv's site-packages, sha256
before and after all three runs: **5 of 5 unchanged**. `brain`, `mind`,
`perception`, `body`, `brain.decision`, `brain.mind_loop.taste_verdict` and
`mind.taste` each asserted `__file__` inside `/home/ryan/build/wt-269` before
the first call.

### 13.5 What this changes, and what it does not

* **`BRAIN_MIND_TASTE_VERDICTS` stays OFF.** §3.1 withholds the
  recommendation "until both clauses pass"; both now pass, and that condition
  is met in words only -- the clauses passed by construction on a sample with
  no verdict in it. This section recommends nothing either way and names what
  a recommendation would need (13.2). 5.3's owner and the planning session
  rule.
* **Arm A's RUN is no longer owed** (§12.6): the twenty were asked three times
  each against the live service on the box that owns it, and the numbers are
  above with their raw material.
* Unchanged: the acting set, the shipped floor 0.0 (`not_consumed` 0 of 20
  confirms it cannot fire), `unclear` still **unobserved in production** --
  0 of 158 calls across all three runs (60 + 78 + 20), though it is the runner-up answer on
  12 of the twenty and `not_sincere` on the other 8, so the mass is not absent,
  only never first.
* **This file is 553 lines before this section and CLAUDE.md's limit is 300.**
  Noted for the planning session, not acted on here: §12 is gx10-1's and §§1-11
  are this box's earlier landing, and a worker cutting another box's section to
  meet a line count is how a section goes missing quietly.

Raw: `bench/300/store-run.json`, `control-lines.json`, `control-run.json`,
`classifier-run.json`, `make_controls.py`, `through_classifier.py` (largest
file 33 KB, the 5 MB `bench/` cap far off).

### 13.6 The receipt

**LIGHT, and the classifier's**, not asserted here: `tools/receipt_mode.py`
rc=0, reason quoted as it printed -- *"LIGHT: no perception path, no
replay-marked test, no shared test infrastructure, and nothing collected only
by test-overlay"* -- over a span of 7 paths, 0 code and 7 docs-only by
`union_check.is_docs_only`. The wrapper and the receipt header agree on the
mode. `make precheck` certified the tree first (exit 0; its gate 2 verdict is
EMPTY/NOT APPLICABLE, the span publishing no code), which is what let the arm
through 247's exit-98 refusal.

    tools/arm_watcher.sh --task 300 --unit gates300b --ceiling derive \
      --workdir /home/ryan/build/wt-269 \
      -- /home/ryan/build/wt-269/tools/window_receipt.sh \
         /home/ryan/build/wt-269 /home/ryan/bench-archive/300/gates300b 90

* **GREEN: `sum-of-exits 0 over 2 gates: lint 0 test 0`**, 21:48:24Z to
  22:00:09Z, ceiling DERIVED 6177 s from the longest of three past FULL
  receipts (4,943 s). HEAD `9f3a080b2`, **tree
  `0657e674f9dd8975322ce2c07e1805e6d6e60fdf`**, `dirty-lines` **0 at both
  ends**. Zero `^FAILED ` and zero `^ERROR ` lines in the unit's own log,
  which is where the verdict was read -- not from `systemctl show` and not
  from a background notice.
* **10,902 passed, 15 skipped**, 17 deselected, 1 xfailed, 695.52 s. The skip
  set, named: **13 perception/SEV cases needing the `opencv-python-headless`
  uv overlay this box does not carry**, 1 `test_align_head_candidate` arm with
  no local snapshot of `nvidia/Qwen3.8-Flash-Next-FP4-Local`, 1
  `test_receipt_mode` arm needing a `.venv` interpreter absent from a
  worktree, and 1 `test_d9d10_records` case that is per-box by name. No
  `live`-marked test ran and none was expected to.
* **`box_census.sh`: `foreign=0` before lint, after lint, before test, during
  test (twice) and after test**, and the midgate matcher SAW this receipt's
  own pytest (`own-cgroup=2 on attempt 2 of 20`), so the zeros are readings
  and not arithmetic. No other pytest ran against this tree.
* **NO OUTAGE TAKEN** -- a LIGHT receipt has no stop and no serve line, so the
  window cost is not measured rather than zero. Tier A served throughout, and
  none of this box's live units was stopped, signalled or reconfigured at any
  point in this section.
* The window took `refs/push-take/receipt-gx10-2-1793316795` on origin before
  the unit existed, re-stamped to `receipt-done-gx10-2-1793316795` on green,
  and the hold line (tree, mode LIGHT, due 2026-10-29T23:31:15Z, OWNS gx10-2:
  the decision service, STT, TTS) went to both other sessions by bridge id
  AFTER arming, so it carried the classifier's mode.
* **Pushed on green, before anything else**: tree
  `0657e674f9dd8975322ce2c07e1805e6d6e60fdf` **on origin as
  `9f3a080b26929f7da9db7908f06b60d636f72d11`** at 22:01:09Z, verified by
  `merge-base --is-ancestor` after a fetch, and both take refs released and
  confirmed gone by `push_gate.sh --takes`, which names the ending itself:
  "gx10-2: RELEASED ON ITS OWN PUSH ... deleted at 2026-10-29T22:01:22Z".
  origin/main moved `5ed8290cd -> 948bbc9e7` between the run and the arm (the
  planning session's CURRENT, handoff and brief 306; no `bench/300/` or
  results 300 path among them), so the tree was rebased and re-armed on
  948bbc9e7 BEFORE the receipt, not after it.

This subsection is a docs-only addendum committed after that push; it adds no
code and the receipt above certifies the tree the measurements were taken on.
