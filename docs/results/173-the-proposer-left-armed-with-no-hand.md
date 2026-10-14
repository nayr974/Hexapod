# Results 173: the proposer was left registered with its only arming hand gone

Box: gx10-2 (the code); the finding and every live figure are gx10-1's.
Brief: `docs/tasks/173-the-proposer-left-armed-with-no-hand.md`. Landed with
172 and its riders in one receipt.

**Provenance**: `(gx10-1, measured there)` is a reading off the store or the
running brain on the box that has them; `(measured here)` is this box's own
source read or test run. gx10-2 has no store and never will.

## 1. The fault, in one sentence and three dates

`mind_propose` has `schedule=None` -- an ARMED job -- and the only thing that
can arm it is an `act` verdict inside `tick_appraise`. `superseded_jobs()`
removes `mind_appraise` when `BRAIN_SOCIAL_MOMENT=1`. So the job stayed
registered, armed, `last_status='success'`, and could never fire again.

Three layers, each with its own date (gx10-1, measured there):

| | when | what |
|---|---|---|
| 1 | 2026-10-06T15:00:38.716Z | the last `act` verdict of all time; the proposer's PENDING row is 15:00:38.726Z, **ten milliseconds later** -- the arming link caught in the act |
| 2 | 2026-10-10T06:57:55Z | the appraiser goes silent: `route=hold, why="appraiser unreachable"` |
| 3 | 2026-10-12T22:39:50Z | **the hand was deregistered by a knob**; `jobs.updated_at` for `mind_appraise` and `mind_route` freezes there while eight siblings carry the 2026-10-14T10:43:59Z brain start |

`quiet=True` means no ledger row and no error row, and job registration was
published on no `/health` key (gx10-1 walked all 36 top-level keys). The only
detector was `jobs.updated_at` for `mind_appraise` being older than the
current brain start. **On any box with the knob on, the inner voice retires in
silence.**

## 2. What landed

**A job whose every arming hand is superseded is superseded with it.**
`MindLoop.ARMED_BY` is the DECLARED arming graph -- for each `schedule=None`
job, every job that can arm it -- and `superseded_jobs()` now returns the
fixed point: `{mind_route, mind_appraise, mind_propose}` under the knob,
`frozenset()` without it (measured here). A fixed point and not one pass,
because an armed job could be another armed job's hand and one pass would
leave a second-order orphan registered.

**Published.** `/health.mind.jobs` carries `registered` and `superseded`, by
name, read off what `attach` actually did. Two lists rather than one, because
a job that RAISED inside `add_job` belongs to neither -- `attach` logs that at
WARNING -- and a single list could not tell "withheld deliberately" from "did
not register".

**Said once at boot.** For each superseded job that is an armed consumer,
`attach` logs one WARNING naming the job and its hands. These jobs leave no
row anywhere, so the boot log is where a reader will be.

**The stale sentence is gone.** `superseded_jobs()`'s docstring said "EMPTY
WHEN THE KNOB IS OFF, which is every box today"; the knob is on on gx10-1 and
has been since 2026-10-12, which is how this went eight days unnoticed. The
docstring now says what was true, when, and that it is not any more.

## 3. ONE CORRECTION TO THE BRIEF, from the source

Brief 173 step 1 asks that `superseded_jobs()` return "`PROPOSE_JOB`,
`DELIVER_JOB`" alongside the two. **`mind_deliver` is NOT orphaned and
superseding it would take a hand that still exists** (measured here, by
reading the `_arm(` call sites): `_arm(DELIVER_JOB)` has two sites,
`tick_residents` (`loop.py:546`, on its own `due` path) and `run_deliver`
itself -- and `superseded_jobs` leaves `mind_residents` registered BY DESIGN,
"the residents' bookkeeping is nobody's duplicate". What is true of
`mind_deliver` under the knob is that its spool goes empty once nothing
proposes, which is a consequence, not an orphan.

The first draft of `ARMED_BY` here had `mind_propose` arming `mind_deliver`,
which the source also refutes. **The test caught it**, which is the whole
reason the test reads the source rather than agreeing with the map.

## 4. The tests, and what each would catch

| test | what breaks it |
|---|---|
| `test_the_knob_ON_supersedes_THE_PROPOSER_WITH_ITS_HAND_and_says_so` | the orphan returning; also asserts `mind_deliver` STAYS, and that the WARNING names both job and hand |
| `test_the_arming_graph_matches_the_SOURCE` | a new `_arm(` site, or a new armed job, or a hand removed -- read out of `loop.py` with `ast` and compared against the declared map, self-arms subtracted |
| `test_NO_REGISTERED_ARMED_JOB_IS_ORPHANED_under_either_knob` | ANY future knob that removes an arming job without removing what it arms; the invariant over the job table, driven on both arms |
| `test_health_publishes_WHAT_WAS_REGISTERED_AND_WHAT_WAS_WITHHELD` | the lists overlapping, or the two together not accounting for the job table |

**SELF-ARMS ARE NOT HANDS** and the graph test subtracts them: `run_propose`
re-arms `mind_propose` on its held path and `run_deliver` re-arms
`mind_deliver`, but a job that only ever re-arms itself can never START, so a
self-arm cannot keep a job alive once its real hands are gone.

**All four arms were driven RED on the pre-fix `superseded_jobs()`** by
reverse-applying the three lines, with the file restored byte-identically
afterwards and `git diff` on that path asserted equal to what it was before
the arm (a post-condition that names what it compares to, since this tree's
work was uncommitted at the time).

## 5. Decision 71 is Ryan's, and nothing was built for it

Whether the inner voice's proposals come back through the moment's gate is
his. What a re-arming would need, named rather than built:

* **a hand**: the moment's gate arming `PROPOSE_JOB` on its own `act`-shaped
  decision, since `tick_appraise` is the thing the knob replaced. The graph
  above is where that hand would be declared, and
  `test_NO_REGISTERED_ARMED_JOB_IS_ORPHANED` is what would then stop holding
  `mind_propose` superseded.
* **the sleep door**: the proposer's `read_only` run reading the rest scalar,
  which landed in this same commit as task 171's follow-up (`MindLoop.asleep`,
  the producer-side door in `run_propose` and `run_deliver`). A re-armed
  proposer therefore already refuses while the robot sleeps.
* **layer 2 first**: re-arming alone would change nothing while the appraiser
  is unreachable (2026-10-10T06:57:55Z onward). That read is gx10-1's -- Tier
  A's own health at that instant, the appraiser's client, or the knob's
  earlier arming -- and it governs the proposer whether or not it is re-armed.

## 6. What this does NOT do

* **It does not re-arm anything.** With the knob on, the inner voice is now
  OFF by declaration instead of off by accident, and `/health.mind.jobs`
  says which.
* **It does not fix layer 2.** The appraiser's silence predates the knob flip
  by two days and is named for gx10-1 above.
* **It does not touch `knob_jobs()`**, whose own docstring carries the same
  "every box today" phrasing about a DIFFERENT knob (`BRAIN_SOCIAL_SPEECH`).
  That one is still off on both boxes, so the sentence is true today; it is
  the same shape of claim and will go stale the same way, and is named here
  rather than edited in a commit about something else.
## 7. The receipt, and the red gate that was NOT this task's

**Two receipts, because the first was red for a reason that had nothing to do
with 173.**

| receipt | HEAD / TREE | window | verdict |
|---|---|---|---|
| `gates173` | `6fed68f3` / `94744d5a` | 2026-10-14T12:00:35Z → 12:56:31Z | **`sum-of-exits 2 over 5 gates`** — lint 0, test 0, test-overlay 0, **test-orders 2**, test-clock 0 |
| `gates173b` | `79a5ce89` / `fed7bc05` | 2026-10-14T13:21:13Z → 14:16:53Z | **`sum-of-exits 0 over 5 gates`** — every gate 0, `dirty-lines` 0 at both ends, `nvrm-in-window 0` |

`gates173`'s one anchored FAILED was
`tests/test_voice_admission.py::test_onset_between_passes_defers_then_resumes`
in **order 1 of 3 (seed 1620215752)**, orders 2 and 3 green — a **test-side
wait race** in a file this task does not touch: the poll exited on
`len(requests) >= 3` while the quantity the next assertion reads
(`pass_state`) is published one step later. Diagnosed to its mechanism, fixed
with a conjunction wait plus a positive control that holds the window open
deliberately, and recorded with its denominator in
**`docs/results/130-phase-a-arming.md`**'s new order-dependent tally (which is
deliberately NOT the replay-gate tally in the same file: different question,
same units).

**A red gate is a red gate**: nothing published on `gates173`, the re-run rule
covers only the replay gate's stderr-guard shape and not an order-dependent
assertion, and the commit that landed says so. 173's own tests were green in
both receipts.

**The cross-box push hold**, for the record, because the first version of my
own reasoning about it was wrong: gx10-1 and gx10-2 are **different machines**,
so a receipt's `census` cannot see the other box's pytest and the two receipts
ran concurrently without either voiding the other. The hold is about **pushes
only**. It ran from gx10-1's announcement to its guard at 14:28:51Z, expired
unanswered, and `79a5ce89` went to origin at 14:29:2xZ with `origin/main` still
at the merge-base `c8653773` — so the receipted tree *was* the union tree and
no rebase intervened between the gates and the push.

---

## 8. STEP 4 — WHY THE APPRAISER READ "unreachable", AND IT WAS NEVER A LIVE BLOCKER (gx10-1, 2026-10-14)

The brief named three candidates for layer 2: (a) Tier A, (b) the appraiser's
own client, (c) the knob's earlier arming. **It is (a), it was OUR OWN
DELIBERATE ENGINE STOP, and it had self-healed two days before layer 3
landed.**

### 8.1 The writer, and the class is the discriminator

`brain/src/brain/mind_loop/loop.py:644` inside `tick_appraise`'s
`if appraisal is None:` branch at `:628`; the string is also
`appraise.py:215`'s default argument for the synthetic hold verdict.
`appraise()` returns `(None, telemetry)` on two paths and `loop.py:633-636`
splits on exactly that: `error == "contract"` goes to `contract_failures`,
anything else to `counters.unreachable`. So **the error CLASS in the row is the
cause**, written verbatim by `route_effects.record_appraisal`.

The row behind `/health` is **ledger id 1470380, 2026-10-10T06:57:55.496Z**,
class **`TierUnavailable`**, `latency_ms: 1`. That class has exactly two raise
sites in the brain, both in `_map_transport` (`gateway/gateway.py:1388` and
`:1396`) — a connect failure or a dropped transport, nothing else constructs
one — and `gateway.py:5` records "no router, no fallback chain, no breaker", so
there is no cached-unavailable short circuit that could fake a 1 ms refusal
without a syscall. The matching `model_gateway` row (id 1470379, consumer
`appraiser`, `total_ms` 1.409) carries the inner exception
`ConnectError('All connection attempts failed')`. **A TCP connect refusal at
loopback — not a timeout, not a key, not an HTTP status.**

### 8.2 It was ours, and the commit says so

`e47b2621`, committed **2026-10-09T23:55:06-07:00 = 2026-10-10T06:55:06Z**:

> "the greeting bound built (bound plus one sentence; the merge-reachable gate
> closed); **Tier A down 06:55Z for its receipt**; two rules; handoff"

**Thirty seconds before the first measured refusal at 06:55:36.680Z**, with the
last success at 06:53:36.605Z. A worker session on this box stopped the engine
to take task 153's receipt. Siblings from the same session say the same thing
("153 green with the engine stopped"; "ruled: engine stopped for the whole
receipt").

### 8.3 (b) and (c) are killed by three independent discriminators

1. **Three unrelated consumers failed identically on the same port** within
   2 min 18 s: `warm` (06:55:36.680), `appraiser` (06:57:35.492), `turn`
   (06:57:36.931), all `TierUnavailable`/`ConnectError` at 1-3 ms. An
   appraiser-client fault cannot take the turn path down with it.
2. **Tiers `b` and `embed` kept succeeding on the same client stack in the same
   seconds** — `mind.predict` on tier b at **06:57:39.632Z**, four seconds
   after the appraiser's first failure, and `recall`/`recall.write` on embed at
   06:57:36.7. So httpx, the loop, the sockets and DNS were all fine.
3. **No process boundary.** `brain_started` jumps 2026-10-09T23:22:36.441Z (pid
   2553401) to 2026-10-12T20:29:52.967Z (pid 39900) with nothing between, so
   ONE process both succeeded and failed with the same in-memory config. An
   address, port, default, key or env knob cannot change inside a live process
   that never reloaded — (b) needs a config change and there was none; (c)
   needs a path change and the same code took the same path to a working engine
   four minutes earlier.

Supporting: no migration on 10-10 (version 20 on 10-03, 21 on 10-14), nothing
written to `knobs` between 2026-09-06 and 2026-10-13, and the only `gateway`
debris in 06:40-07:40 is 30 `swallowed_exception` rows at two sites
(`history.reseal`, `context.warm_outer`) — downstream of the dead tier, not a
cause.

### 8.4 AND IT IS ONE OBSERVATION, NOT A CONTINUING STATE — "NOT CALLED"

Measured on the instrument that counts the ATTEMPT rather than the result
(`source='model_gateway'`, `tags.consumer == "appraiser"`): **exactly two
appraiser calls in 10-10T06:00 -> 10-13T06:00, both at 06:57:35 and 06:57:55,
and none since.** From the appraiser's own side: 3,306 rows all-time, the last
at 06:57:55.496Z, **0 after**. Daily counts 10-06: 119, 10-08: 35, 10-09: 48,
10-10: 17, then **zero on 10-11, 10-12, 10-13 and 10-14**.

So "called and failed" is ruled out and **"not called"** is established.
`mind_appraise` kept firing every 10 s and returning `success` for 2 d 15.7 h
after the last appraisal, each fire taking `loop.py:580-587`'s
`if not presence.present` skip, which never reaches the model.
`/health.mind.last_tick` is `{"at": "2026-10-12T22:39:50.492Z", "state":
"absent"}` — the same millisecond as `mind_appraise.last_start`. The house was
empty: `turns` has **no rows at all on 10-11**, and perception logged 283 rows
in 61 hours with one `person.enter`.

**THE SENTENCE THAT CLOSES LAYER 2.** Tier A came back **2026-10-12T21:36:05.948Z**
and the job stayed registered until **22:39:50.492Z** — a **63.7-minute window
in which a working engine and a registered arming hand coexisted** — and the
appraiser made **zero** calls in it, because presence was absent. Layer 2 had
already self-healed before layer 3 landed. It is a transient that froze a
`state` row and made `/health` look like the cause; the live blockers are layer
3 and Ryan's absence.

### 8.5 Two instrument findings worth more than the answer

**`engine_boot_verified` IS NOT THE INSTRUMENT FOR "WAS THE ENGINE UP".** It is
a BRAIN-start row, 1:1 with `brain_started`, and across the longest Tier A
outage in the record — **2 d 14 h 40 min, 2026-10-10T06:55:36Z to
2026-10-12T21:36:05Z**, established from 522 classified `tier:"a"` calls — it
emitted **zero** rows, because nothing restarted the brain. The instrument that
IS downstream of the engine's liveness is the **2-minute `warm` pass** in
`source='model_gateway'` with `tier:"a"`: it ticks whether or not anyone is
present and bounds the outage to +-2 min. There is no ledger event anywhere
that records the engine stopping or starting; the outage is reconstructable
only from consumer failures.

**And `docker inspect` cannot bound a past outage at all** — it keeps only the
most recent stop/start pair, and the container has been stopped and started
since, so its state is a record of today. Reading it as an absence of a 10-10
restart would be the blind-instrument fault.

**`/health.mind.last_appraisal` is a frozen `state` row, not a reading.** It has
published `"appraiser unreachable"` for **4.42 days** for a condition fixed on
10-12, and `appraise.py:217-219`'s own docstring anticipates exactly this: *"The
IV_ALIVE heartbeat keeps ticking, which masks a frozen status."* Anyone reading
`/health` for layer 2's cause reads a stale sample of a resolved transient; the
live state is `last_tick.state == "absent"` plus `jobs.superseded`.
