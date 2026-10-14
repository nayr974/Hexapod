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

---

## 9. DECISION 71 — WHAT OF THE INNER LIFE STILL RUNS (gx10-1, 2026-10-14T17:4xZ)

Ryan has reframed the inner voice as the robot's **inner life** — mood, moments,
memories, prepared ideas, research — not a proposer. So the question is what of
that still runs. **Not one of the five faculties is dead code**, and the two
that are silent are silent for two reasons, **neither of them the moment
knob's deregistration**.

### 9.1 The registrar is `reflective.py`, and these faculties cannot be orphaned

`brain/src/brain/mind_loop/reflective.py:989` registers all five, reached from
`loop.py:1437`. Every fire runs through `_pass` (`:523`) whose **`finally:`
block calls `_rearm`** (`:440`), so an armed faculty puts itself back on the
clock whatever happens — including on the knob-off path. `loop.py:1209`'s
`ARMED_BY` names only `PROPOSE_JOB` and `DELIVER_JOB`, so
`superseded_jobs()` has no hand to take from any of the five. **The orphan
shape of section 8 is confined to the proposer.**

All five bumped `jobs.updated_at` after the 16:56:29Z child start and within
13 minutes of the read, so they are registered AND firing. Cross-checked
against `/health.mind.reflective.outcomes` over the 2,745 s since that start:
predict 9 fires against 9.2 predicted, loom 4 against 3, reverie 3 against 1-2,
preoccupation 2 against 1.5, replay 5 against 4.6, belief 3 against 3.05, all
`errors: None`. Six arithmetics, six matches.

### 9.2 THE FINDING: loom and reverie think four and three times per THIRTY DAYS, for ever

Both fire on schedule and both return `nothing to work on` every time, because
`loom.prepare` checks its **arm cap first**: `live_arms(store, 'loom-', now)`
reads **4 against `ARM_CAP = 4`** (`loom.py:65`), and reverie **3 against 3**
(`reverie.py:38`). Saturated. Their last thought of any kind is
**2026-10-02T22:03:20Z** (loom, 33 passes all-time) and **2026-10-02T21:01:45Z**
(reverie, 21) — **ten days BEFORE the 10-12 boundary**, so the moment knob is
not in it. Substrate is not the blocker either: 17 `mark_moment` rows in three
days against `SUBSTRATE_MIN = 3`.

**And the arms will not clear, by construction rather than by accident.** One
function, three callers, one parameter, compared by AST over every call site:

| call site | `expires_in_s` | `arm_id` | consequence |
|---|---|---|---|
| `preoccupation.py:515` | **PASSED** | fresh | arms expire; the faculty keeps working |
| `loom.py:202` | **OMITTED** (defaults `None`, `residents.py:371`) | fresh per thought | the cap fills and stays full |
| `social/moment.py:1196` | OMITTED | **stable** `view.<why>.<subject>` | re-touches its keys; churns instead of starving |

`loom.py:202-211` passes store, now, faculty, arm_id, question, watch_terms,
refractory_s and beat_ids — **and no expiry**. Reverie has no call site of its
own; its arms are minted by that same line under its own spec prefix. So every
arm either faculty will ever create is durable with `expires_at` absent, and
`curiosity.decay_curiosities` (`mind/curiosity.py:493`) can free it only by
(a) `expires_at` — absent; (b) `ephemeral` + 3 h — these are `ephemeral:
False`; (c) **`DURABLE_ABANDON_S = 30 * 86400` untouched** (`residents.py:304`);
or (d) a `REFLECTIVE_CAP = 10` overflow — and there are 9 live arms, so no
overflow. **Decayed salience does not free an arm**: two of loom's four sit at
salience 0.0 and still hold their slots. Last night's nightly pass reports
`abandoned: 0, over_cap: 0`.

Measured arms (dates, status and numbers only; no keys, no questions):

| faculty | arms | first/last seen | `expires_at` | `times` | salience |
|---|---|---|---|---|---|
| loom | 4 of 4 | 2026-10-02T21:18:18 → 22:03:18 | **none** on all four | 1 each | 0.0, 0.034, 0.094, 0.0 |
| reverie | 3 of 3 | 2026-10-02T01:44:43 → 21:01:43 | **none** on all three | 1 each | 0.168, 0.0, 0.309 |
| preoccupation | 2 of 2 | — | **2026-10-15T22:47:30, 10-16T15:21:29** | 47, 18 | — |

So the earliest release is 30 days after each arm's last touch — **≈2026-11-01**
— whereupon loom arms four more times with no expiry and blocks itself again.
**This is not a 10-day outage; it is a steady state of four thoughts per thirty
days**, and reverie three. The faculty is working exactly as written and what is
written is a ratchet.

### 9.3 Replay and the hypothesis ledger: off by CODE DEFAULT, never once run

Both fire (`{knob off: 5}` and `{knob off: 3}`) and return at
`reflective.py:564`'s first line in 0-1 ms. `ENABLED_DEFAULT = False` in
`replay.py:59` and `belief.py:59`, and **the knobs are absent from the brain
child's environ** — read one name at a time by exact match, never the whole
environ. Of 22 faculty knob names, **four are SET** (`BRAIN_MIND_LOOP`,
`BRAIN_SOCIAL_MOMENT`, `BRAIN_SOCIAL_SPEECH`, `BRAIN_SOCIAL_INTERPRET`, all
`'1'`) and **eighteen are UNSET** — every `BRAIN_MIND_*` faculty knob. So the
entire reflective enabled set is the dataclass default and **nobody has ever
set one of these knobs on this box**; `/health.mind.reflective.enabled` matches
the defaults exactly, which is the independent check that `from_env` read what
I read. Each parser is an ALLOWLIST (`reflective.py:172`), so a typo reads OFF.

**Structural zeros, with controls:** `source='replay'` and `source='belief'`
hold **35 rows each, all-time, every one `reflective_nightly`** — **zero
`reflective_pass` ever**. `state.mind.replay.priors` is 0 entries;
`state.mind.belief` carries `conjectures` 0 and `marginals` 0. The ledger has
never tallied anything. Neither faculty is dead code: each registers a nightly
`Faculty` that is NOT gated by the reflective knob
(`brain/scheduler/nightly.py:292`), and `/health.nightly` for 2026-10-13 shows
both `done` (435.4 ms and 419.6 ms) — a nightly prune of an empty list. **They
are off because no one turned them on, not because anyone turned them off.**

### 9.4 Prepared ideas: nine items, seven of them from 2026-10-02, none ever raised

`loop.py:1303`'s `tick_agenda` (the `mind_agenda` job, every 600 s, fired
17:36:30Z) passes loom and reverie to `agenda.collect` as writers, so they have
a **reader running every ten minutes while they cannot think**.
`state.mind.agenda` holds **9 items — 4 `origin='loom'`, 3 `origin='reverie'`,
2 `origin='ritual'` — every `created_ts` 2026-10-13T20:49:29Z, and `raised` is
0 entries.** The four and three are exactly the 2026-10-02 arms. **The robot's
prepared ideas today are the seven thoughts it had on 2026-10-02, re-collected
every ten minutes, none of which has ever been raised.** (`agenda_id` lengths
only: 33/39/31/21 chars.)

### 9.5 THE ONE REAL CHANGE ACROSS THE BOUNDARY IS CHURN, NOT THINKING

**And the adjacent before-span is structurally dead, which had to be caught
before any delta was read.** The brain was DOWN **2026-10-10T07:22:37Z →
2026-10-12T20:44:53Z (≈61.4 h)**, measured on the 900 s mood heartbeat
(96 rows/day normally; 30 on 10-10, **0 on 10-11**, 13 on 10-12). Of the 42.9 h
span immediately before the boundary, only **1 h 55 m** had a running brain —
so that column means "the brain was off", never "the mind stopped writing", and
the honest comparison is the last equal span of continuous uptime,
`2026-10-08T12:25:54 → 2026-10-10T07:22:37` (LIVE-BEFORE).

Mood 171 → 164 (the heartbeat, unchanged). Moments 12 → 16. Memories 1 → 4
facts and 1 → 2 episodes. **No faculty changed.** The one movement is
`note_curiosity` by `$.origin`:

| origin | LIVE-BEFORE | AFTER | all-time | last ever |
|---|---|---|---|---|
| `preoccupation` | 52 | 65 | 1,126 | 2026-10-14T15:21:31Z |
| **`brain.social.moment`** | **0** | **880** | **880** | 2026-10-14T17:33:40Z |
| `loom` | 0 | 0 | 32 | **2026-10-02T22:03:20Z** |
| `reverie` | 0 | 0 | 21 | **2026-10-02T21:01:45Z** |

`brain.social.moment` is a **new writer** into the mind's curiosity store, its
first row **17 minutes after the boundary** (22:56:51Z), ≈490/day. **But it is
25 distinct keys re-armed, not 880 curiosities** — `moment.py:1186-1204` builds
a deliberately STABLE `arm_id`, so `times` climbs and one key is re-touched on
each return of a thing in the room. A raw count would report "curiosities up
18x"; the honest statement is **25 subjects, re-touched a mean of 35 times**.
Preoccupation is the same shape slower: 65 rows over 2 distinct keys.

Counted by `$.origin` rather than by `writer`, because **all 2,071 curiosity
rows carry `writer = mind.residents`** whatever faculty armed them
(`residents._write` calls `store.set` directly) — CLAUDE.md's rule confirmed on
live data. Curiosity `state` rows by prefix, never listed: loom 32, reverie 21,
preoccupation 34, other 169, total 256, 9 live arms against `REFLECTIVE_CAP` 10.

**A latent hazard found and currently clear:** `read_curiosities` has
`limit=200` with `order="key"` (`residents.py:328`) against **256** curiosity
rows, so 56 are invisible to `live_arms` and to the decay. All 87 arm-prefix
rows fall inside the first 200 keys today and all 56 beyond are `other` — so
the caps are read over a complete set **now**. Because the arm bodies sort at
`l`/`p`/`r`, roughly 56 more keys sorting below `l` would silently push loom's
arms past the limit, the cap would read 0, and loom would start arming again
**for the wrong reason**. Worth a pin; not a present fault.

### 9.6 What this leaves for Ryan

Two choices, neither a measurement. **(i) loom and reverie**: four and three
thoughts per thirty days is the current steady state, and the lever is one
argument at `loom.py:202` — an `expires_in_s` would make the cap a rotation
instead of a ratchet. **(ii) replay and the hypothesis ledger** have never run:
`belief.py`'s own header records it as measured inert ("best in-gate edge
≈0.068 against the 0.25 bar"), so turning that on buys a tally and no sentence,
but **replay has never been given a chance at all and its store is empty rather
than refuted.** Both are one line in `brain.env` plus a gated restart, and
`brain.env` writes are refused on this box, so the line is Ryan's or a hand's.
