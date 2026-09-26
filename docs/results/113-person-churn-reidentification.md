# Results 113 Part A: the within-visit key-pair census. What the rows say, and where the brief is wrong

gx10-1, 2026-09-26, read-only against the live store (`mode=ro`), no restart, no
publish, nothing written to `brain/`, `perception/`, `body/`, `tests/`, `tools/`
or `console/`. Tree at `5b4db3a0`. Run stamped by the script from this box's own
clock: **2026-09-26T17:15:08.688Z**.

- script: `bench/113/gx10-1/churn_pairs.py`
  (sha256 `3dad2642b5bf93f4c50fb73e66fc4a955439b525804438da707d2be77f52c38a`)
- full run log: `bench/113/gx10-1/churn_pairs.log`, 22,238 B
  (sha256 `2b3c64aa55b3d31cecaf1645efb62e8cf0359ac5f345a8da326b1eaf6c3f9e5a`)
- the per-pair table: `bench/113/gx10-1/pairs.tsv`, 486 rows x 50 columns,
  144,098 B (sha256 `2560f151145bfa7c68043646a6a36a615ad3c8667e78a9b134af3ed4ae5b9d40`).
  Under 5 MB, so it lives under `bench/` and nothing went to `~/bench-archive/`.
- command:
  `/home/ryan/Repos/Hexapod/.venv/bin/python bench/113/gx10-1/churn_pairs.py`
  (exit 0; the fixture self-check runs in the same invocation and also stands
  alone as `--selfcheck`).

**Part A only.** Part B and Part C were not started.

---

## 0. The headline, and it refutes the brief's expected shape on every clause

The brief's stated expectation, written so it could be refuted:

> most pairs land in the 4 to 30 s gap band with agreeing prototypes and a `tr:`
> successor

**Pairs satisfying all three clauses at once: 0 of 486.** Each clause
separately, over the same 486 pairs:

| the brief's clause | the rows |
|---|---|
| 4-30 s gap band | 104 of 486 (21.4 %) — not most |
| prototypes agreeing at >= `ANON_THETA` 0.48 | **1** of 486 (0.2 %) |
| a `tr:` successor | 66 of 486 (13.6 %), of which 11 are in the 4-30 band |
| all three together | **0** |

And the alternative the brief offers ("If instead most pairs are `anon:`
successors with agreeing prototypes, the ledger is minting duplicates and
consolidate's 0.6 floor is the lever") is half right and half wrong: **most
successors ARE `anon:` (364 of 486, 74.9 %)**, and the prototypes do **not**
agree — because for 441 of 486 pairs (90.7 %) **there is no cosine to take at
all.**

**What the cross-tabulation actually names is not (a), (b) or (c). It is (d):**

> **The churn is not a matching failure. It is a matching-surface failure.** 360
> of the 384 pids in the pair table (93.8 %) hold **no durable prototype**, so
> the ledger's cosine cannot be asked about them; 66 more pairs have a `tr:`
> successor, which by rules 5's keying ladder carries **no pid at all** and so
> can never be asked about either. The bar that decides whether a pid ever gets
> a bank is task 35 B.2's `bank_is_open` gate — present past
> `ANON_WAKE_DWELL_S` **20.0 s** (`persons.py:175`) **and** attentive — and the
> only other matching surface, `Person.evidence`, is dropped `PROV_TTL_S`
> **10.0 s** (`persons.py:143`) after the visit ends and is never persisted. A
> pid that churns inside a visit shorter than 20 s of attentive dwell is
> unmatchable by anything, for ever, by design.

The second finding, narrower and sharper, is about the merge that was supposed to
clean up afterwards:

> **`CONSOLIDATE_MIN_PAIRS` is 3 prototype PAIRS, not 3 prototypes, so two banks
> of size m and n can reach it only when `m*n >= 3`.** The bank-size histogram
> over the pair table's pids is `{0: 360, 1: 12, 2: 5, 4: 1, 5: 1, 6: 1, 10: 1,
> 12: 3}`. Only **38 of 486 pairs** have two banks that could satisfy the pair
> count at all. **The single most-agreeing pair in the entire table is one of the
> ones that cannot**: `anon:0ae227` -> `anon:5bdbe6`, banks agreeing at
> **0.7256** today, one prototype each, `m*n = 1 < 3`, joined by no recorded
> edge. Consolidate's **0.6 floor was never the binding constraint on it**; the
> pair count was.

---

## 1. The census of event names, against the brief's list

`SELECT DISTINCT json_extract(json,'$.event')` over the source and the window,
before anything was counted. Every name the brief lists was asked for on its
own, and the wider net (`ev LIKE '%person%' OR '%arrive%' OR '%migrat%' OR
'%ident%'`) was run as the control for a name the brief omits.

| name | brief lists it | rows, any source | rows, `source='perception'` |
|---|---|---|---|
| `person.enter` | yes | 2009 | 2009 |
| `person.leave` | yes | 933 | 933 |
| `person.reappear` | yes | 352 | 352 |
| `person.identity_resolved` | yes | 426 | 426 |
| **`person.key_migrated`** | **yes** | **0** | **0** |
| `person.arrive` | no (named as never having existed) | 0 | 0 |

**The brief is wrong about one of its five names, and not in the way the
`person.arrive` rule would predict.** `person.key_migrated` has **zero rows**,
and the zero is **not** "no writer": the writer exists at
`perception/src/perception/people.py:670`, landed by gx10-2 in commit
`92f9bd72` (authored 2026-09-26 07:51:02 -0700 = 14:51Z), and `92f9bd72` is an
ancestor of this box's HEAD. The zero is **"the writer is not live"**:

    perception.service   ExecMainStartTimestamp  Sat 2026-09-26 14:01:46 UTC
                         MainPID 2695132, its child 2695169 started 14:01:46
    perception/src/perception/people.py   mtime  2026-09-26 15:18:40.822 UTC

The file that carries the writer reached this tree **1 h 17 m after the process
that would run it started**, and Python does not reload a module. So the count
of `person.key_migrated` is an untested rule, not a measurement: nothing has
had the chance to write one. Re-read at 17:10:51Z: still 0. *(This is the
converse of the "no writer" rule — a field younger than the rows reads 0 the
same way — with the extra step that liveness is read from the process, not from
the tree.)*

Nothing the census found is missing from the brief's list: the wider net returns
exactly those four names and nothing else, under `source='perception'` only.

### The field names, checked the same way

`json_each` over each event, names only, never a value, with
`SUM(je.type='null')` so an absent key is told from a present-but-null one:

| event | keys present on every row | keys on some rows |
|---|---|---|
| `person.enter` (2009) | `event`, `at`, `key`, `pid` (null on 86), `identity` (null on 1991) | `retired_from` 1293 |
| `person.leave` (933) | `event`, `at`, `key`, `pid` (null on 50), `identity` (null on 610), `present_s` | `retired_from` 26 |
| `person.reappear` (352) | `event`, `at`, `key`, `pid` (null on 1), `identity` (null on 114), `away_s` | `retired_from` 21 |
| `person.identity_resolved` (426) | `event`, `at`, `key`, `pid`, `identity`, `was_key` | — |

Two things the brief and results 111 leave out: `retired_from` is on **leave and
reappear as well as enter** (26 + 21 + 1293 = 1340, which is the edge count
`churn_per_visit.py` reports); and `$.detail` does **not** exist as a key —
`json_type(json,'$.detail')` is NULL on all 3,720 rows, because
`room.RoomStage._ledger_event` (`room.py:1211-1213`) flattens the `Event`
dataclass's `detail` dict into the row. A reader asking for `$.detail.was_key`
would get NULL on every row for ever.

### `ts`, before any bound was built

    SELECT typeof(ts), length(ts), COUNT(*) ... source='perception'
      -> [('text', 24, 146103)]
    MIN(ts), MAX(ts) -> ('2026-09-11T23:56:34.817Z', '2026-09-26T16:49:56.738Z')

ISO text, 24 characters, ms precision, trailing `Z`. The script therefore does
**no** string comparison on `ts` at all: every stamp is parsed to an epoch float
and the windows are float arithmetic, so none of the four `ts` traps (T against
space, epoch against text, the trailing `Z`, the empty bound) can reach the
result.

---

## 2. The population, and its control

Visit construction is `bench/111/gx10-1/churn_per_visit.py`'s, reused unchanged:
episodes per key from `person.enter`/`person.reappear` to the next
`person.leave` for that key, an unclosed episode closed at its last event +
`GRACE_S` 4.0 (rules 1's in-view grace), a visit a maximal union of episodes
separated by less than `GAP_S` 30 of nobody-present. Defined by **cause** (the
presence timeline). `PAIR_EXCLUSIONS` is the empty tuple and is printed in the
log header: **no pair is excluded by any predicate**, and nothing is cleaned by
value.

    presence rows read: 3720   episodes built: 2485
    migration edges collapsed: {'was_key': 426, 'retired_from': 1340}
    episode key prefixes: {'anon': 810, 'id': 1589, 'tr': 86}

| window | visits | >1 key | >1 RESIDUAL key |
|---|---|---|---|
| all-time (CONTROL) | 1187 | 201 (16.9 %) | 197 (16.6 %) |
| last 14 d (POPULATION) | 1187 | 201 (16.9 %) | 197 (16.6 %) |
| last 7 d (the bound's discriminating control) | 387 | 75 (19.4 %) | 73 (18.9 %) |

**The population and the all-time control are identical — 1187 = 1187 — and that
equality is the answer, not the instrument.** The store's presence rows span
`2026-09-12T01:34:40Z` to `2026-09-25T18:23:33Z`, **13.70 days**, so a 14-day
window starting at `2026-09-11T18:23:33Z` begins before the first row and admits
every visit. CLAUDE.md's rule is that a windowed count equal to its all-time
control is the instrument until proven otherwise; the **7-day** row is that
proof — the same bound, seven days, returns 387 visits and 75 multi-key, which
reproduces results 111 section 7.2 exactly. The bound filters; there is simply
nothing older than the window to filter out.

All three windows reproduce results 111's keys/visit histogram and its worst
visit (`2026-09-13T05:25:54Z`, 70 keys). The discriminator is reproduced too:
**201 multi-key visits, `{0 id: keys: 57, 1 id: key: 144}` — no visit contains
two `id:` keys**, and the whole presence timeline holds exactly **one** distinct
`id:` key, which the tables below print as `id:1` and never as a label.

### The pairs

**486 consecutive key pairs** inside the 201 multi-key visits, all-time and in
the 14-day window alike (the same rows, for the reason above). Keys ordered by
their **first enter inside the visit**; `gap_s` = k_{i+1}'s first enter minus
k_i's last event, both taken from the presence rows themselves.

Per-pair schema (`pairs.tsv`, tab-separated, 50 columns, header row):

    visit_id  in_window  visit_start  visit_dur_s  visit_keys  visit_id_keys
    pair_i  key_a  key_b  prefix_a  prefix_b
    gap_s  gap_band  gap_sighting_s  gap_sighting_band
    a_last_event_kind  a_last_event  b_first_enter
    edge_joined  edge_why  pid_a  pid_b  protos_a  protos_b  evidence_a
    evidence_b  cos_ab  cos_ba  cos_band
    a_retired_into  b_retired_into  a_merge_by  b_merge_by
    pose_rows  yaw_start  yaw_start_age_s  yaw_end  yaw_end_age_s
    yaw_span_deg  yaw_endpoint_delta_deg  moving_frac  motion_known
    motion_gt_10deg
    camera_fault_rows  fault_states  tick_rows_covering  frames_fresh
    frames_unchanged  camera_not_ok_rows  bumps_delta  fault_in_gap  fault_known

`key_a`/`key_b` carry `anon:<pid>` and `tr:<track_id>` verbatim (opaque hex) and
`id:<n>` for a labelled person. No label, no embedding, no `SELECT json`, no
`SELECT *`: every column in every query is named.

---

## 3. A correction to the brief's own definition of `gap_s`

The brief reads a negative `gap_s` as "two tracks alive at once on one person".
**It is not that, and the difference is 42 seconds wide.**

`person.leave` is not emitted when a person stops being seen.
`PeopleModel._maybe_leave` (`people.py:788-806`) requires
`person_should_leave(age, persistence)` — `age > PERSON_TTL_S` **30.0**
(`persistence.py:179`) **and** `persistence < PERSON_FORGET_TH` **0.05**
(`persistence.py:186`) — and then holds the departure a further
`PERSON_LEAVE_HOLD_S` **12.0** (`people.py:141`). So a key's last event is a
**floor of 42 s after its last sighting**, and on 343 of 486 pairs (70.6 %)
k_i's last event **is** its `person.leave`.

So the table carries both columns:

| band | `gap_s` (the brief's definition) | `gap_s` with the 42 s leave-lag floor removed |
|---|---|---|
| overlap (<0) | **260 (53.5 %)** | 126 (25.9 %) |
| 0-4 | 34 (7.0 %) | 63 (13.0 %) |
| 4-10 | 36 (7.4 %) | 49 (10.1 %) |
| 10-30 | 68 (14.0 %) | 82 (16.9 %) |
| 30-120 | 50 (10.3 %) | 124 (25.5 %) |
| >120 | 38 (7.8 %) | 42 (8.6 %) |

percentiles: `gap_s` p05 −1117.9, p25 −41.3, **p50 −10.0**, p75 19.2, p95 245.5
(min −5520.4, max 2214.0); corrected p50 **+10.8**, p25 −1.1, p75 45.2.

Read the two columns as what they are. A negative `gap_s` means **two entity
rows were present in the room model at once** — which is what `state.room_now`,
`ROOM.md` and the voice gate's `n_present` all see, so it is a real and
consumer-visible class. The corrected column is a **lower bound** on "b's enter
minus a's last sighting" (the leave's true lag is >= 42 s, so subtracting 42
under-corrects; b's own enter also lags its first detection by >= `MINT_FRAMES`
8 detections inside `MINT_WINDOW_S` 5.0 s, about 0.9 s at 8 Hz, so the corrected
figure over-states the detection gap by that much). By that bound **126 pairs
(25.9 %) are still overlapping**, i.e. the successor key was admitted while the
predecessor was still being detected. That is a fork with both halves alive, and
rules 4's embedding merge **refuses** to join it by design — "a merge candidate
must NOT be another currently-detected track ... Two faces detected in the same
frame are two distinct people by construction" (`presence.py:1597-1602`, quoted
in `docs/rules/perception.md` section 4).

### A structural fact about the >30 bands, established by fixture

At `GAP_S` 30 a pair's `gap_s` can only exceed 30 s when a **third key's episode
bridges the visit**, because the visit boundary is 30 s of nobody-present
measured from the *latest* episode end. The `30-120` and `>120` fixture cases
(section 6) each needed three keys for exactly this reason. So the 88 pairs in
those two bands are not "a person came back after two minutes"; they are "a
person's key changed while **another** key held the room open". Consistent with
that: of the 88, **50 are `anon:` successors in the 30-120 band and 0 are `id:`**.

---

## 4. The ledger's answer, read through the ledger's own loader

Both prototype loads go through `perception.persons_store.LedgerStore.load`, the
same function the running perception calls. The store handle is a proxy over
`brain.store.Store`'s own decode path whose `set` **raises**; the log records
`write attempts through the proxy: 0` on both loads. `Store` was constructed
directly and `_reflect()` called (reads `sqlite_master`), never `Store.open`,
which would migrate and create views — i.e. write.

| | live load | all-banks load |
|---|---|---|
| `persons` | 6 | 24 |
| `prototypes` | 29 | 83 |
| `rows` returned by its own `face_prototypes` query | 83 | 83 |
| `retired_banks_skipped` | **18** | 0 |
| `expired` (past the 14-day TTL) | **0** | 0 |
| `cutoff` | `2026-09-12T17:03:22.991Z` | same |
| `evidence` loaded, summed over pids | **0** | **0** |

The **all-banks** load is the same loader shown a state row with **one key
removed** (`merged`), because `load` deliberately refuses to rebuild a retired
pid's bank (task 35 C.1, "nothing keeps a merge merged"). That is an intervention
on the loader's **input**, declared in the script's `StateWithoutMerged`
docstring and here; the prototype rows still come from the loader's own query and
are parsed by its own code. The TTL is **not binding today** (`expired: 0`, all
83 rows admitted), so the two loads differ only by the 18 retired banks.

`face_prototypes` itself: **83 rows, 24 distinct `person_key`, all of them
`anon:`-prefixed**, `last_seen` from `2026-09-13T05:25:55.059Z` to
`2026-09-25T18:22:54.888Z`, `typeof(last_seen)` text on all 83. All 83 embedding
blobs are distinct (`COUNT(*) = COUNT(DISTINCT embedding) = 83`) and no blob is
shared between two `person_key`s.

### The pairwise cosine is COMPOSED, and the composition is stated

**There is no pairwise `best_cos` in the ledger.** `best_cos` exists twice in
`perception/src/perception/persons.py`, both as methods over one cluster taking
one embedding:

- `Person.best_cos(embedding)` at **`persons.py:401`** — `max` over
  `self.prototypes` **and** `self.evidence`, reaching `track.cosine`.
- `Provisional.best_cos(embedding)` at **`persons.py:516`** — `max` over the
  provisional cluster's vectors.

So "the best cosine between two pids' prototype sets" is composed here as
**`max over B's prototypes of A.best_cos(that prototype)`**, using the ledger's
own method and therefore the ledger's own cosine. No cosine was re-implemented.
Both directions are computed: **34 pairs have a cosine in both directions and
`max |cos_ab - cos_ba| = 0.0`** — verified, not assumed, and expected only
because `evidence` loaded empty (see the named limit below); were `evidence`
non-empty the two directions would part and both numbers would be needed.

### The figure's honest name, and a named limit that is a hard one

Every cosine in this file means: **the two pids' durable prototypes agree at X
today.** It does **not** mean "the ledger saw them agree at X". `Person.best_cos`
maxes over the bank **plus the visit's transient `evidence`**, and `evidence` is
dropped `PROV_TTL_S` 10.0 s after the visit ends and is never persisted
(`persons.py`'s `Person` docstring: "the *matching surface* is gone, which is the
harm the brief names").

**NAMED LIMIT (checked, not assumed): `evidence` loaded 0 on every pid in both
loads.** So:

> **A face carried in a visit's transient `evidence` and never durably banked
> would have let the ledger match at the time, while today's bank-only cosine
> reads as disagreement. That mechanism cannot be distinguished from "the two
> faces genuinely disagree" by this measurement, because the quantity that would
> separate them — `Person.evidence` — is not retained.** It is one of the
> candidate causes of this churn and not a remote one, given that 93.8 % of the
> pids never earned a bank at all. Part B must test for it **directly**, on live
> or replayed frames, and cannot read it from the record. Recorded here as an
> untested rule, in the same terms.

### The prototype-agreement census

| band | pairs | % of 486 |
|---|---|---|
| same pid (one bank, two keys) | 11 | 2.3 % |
| **no pid on one or both sides** | **92** | **18.9 %** |
| **no prototypes on one or both sides** | **349** | **71.8 %** |
| >= 0.48 (`ANON_THETA`) | **1** | 0.2 % |
| [0.38, 0.48) | **0** | 0.0 % |
| < 0.38 | 33 | 6.8 % |

`same pid (one bank)` is its own class because there is one bank and no cosine
to take: the **key** changed and the pid did not. A `tr:` successor is **always**
in the "no pid" class — 66 of the 92 — because rules 5's keying ladder emits
`tr:<track_id>` precisely when there is no pid, so **the ledger can never be
asked about a `tr:` successor at all.**

Of the 34 pairs with a bank on both sides, **33 read below 0.38**, and low:
`0.024, 0.026, 0.026, 0.029, 0.029, 0.038, 0.057, 0.057, 0.061, 0.070, 0.070,
0.071, 0.071, 0.074, 0.074, 0.074, 0.084, 0.090, 0.090, 0.095, 0.168 (x8),
0.218, 0.218, 0.292, 0.327, 0.327`, and one at **0.726**.

### The pids, and the merges that touched them

    PIDS in the pair table: 384 distinct
      with a durable bank (all-banks load):                24
      with a bank the LIVE loader would read:                6
      with no bank at all:                                 360  (93.8 %)
      retired into another pid (LIVE ledger.merged):         32
      bank-size histogram (prototypes -> pids):
          {0: 360, 1: 12, 2: 5, 4: 1, 5: 1, 6: 1, 10: 1, 12: 3}

The merge map is read from the **live** load: `allb.merged` is empty *by
construction* because the shim withheld that very key, and reading retirement off
it would have reported "nothing was ever merged" for ever. Banks from the
all-banks load, merges from the live one.

**NAMED UNKNOWN: which route merged a pid is not recoverable from this store.**
`persons_store.load` seeds `ledger.merged` with a three-field stub
(`pid`, `into`, `restored_from_store`) at `:499-500`, and `save` republishes
`ledger.merged` verbatim at `:680` — so the **first save after any restart**
overwrites the original record's `by`, `had`, `absorbed`, `refused` and
`rekeyed`. Read live from `state.perception.persons`: **48 of 48 merged records
carry only those three field names**, `by` absent on all 48, and `had`,
`absorbed` and `refused` sum to 0 because they are gone rather than zero. So
"`merge_into` merged it" cannot be told from "`consolidate` merged it" for any
historical pid, and the script prints `<route not recorded>` rather than
defaulting to either. **This also means the brief's request for "the consolidate
ledger" cannot be answered: there is no consolidate ledger row — `consolidate`
records its merges only into this same map (`persons.py:1011-1014`), which the
next restart's save flattens.**

---

## 5. Motion and faults across the gap, with each instrument's own coverage

`state.body_pose` is one replaced row with no history, so the history is the
**`body.pose` ledger rows — written by `source='gateway'`, not perception**:
421,471 rows, `2026-09-15T00:11:42.222Z` .. `2026-09-26T15:27:58.496Z`, carrying
`yaw_deg`, `pitch_deg`, `pose_seq`, `moving`, `held_s`, `session_id` and their
own `ts` **key** beside the column. `yaw_deg` spans −91.67 to +91.67; `moving` is
true on 210,706 of 421,471.

- **head motion > 10 deg in the gap: 127 of the 142 pairs that have a pose
  reading (89.4 %).**
- **motion UNKNOWN on 344 of 486 pairs** — 314 of them because the pair predates
  `body.pose`'s first row (the feed began 2026-09-15, two and a half days into a
  13.7-day presence history), and 30 because no pose row falls within
  `POSE_MAX_AGE_S` 5.0 s of either endpoint (the feed's own gaps). **UNKNOWN is
  reported as UNKNOWN and never as "the head did not move"**: the reader refuses
  an endpoint whose nearest pose row is more than 5 s old, and a positive control
  proves it (below).
- second, **independent** motion instrument, perception's own pose-derived
  viewpoint bumps
  (`stage_counters."persons.tracker.camera_motion".bumps`, `body_pose.py:594`,
  threshold `VIEWPOINT_SHIFT_PX`): delta readable across 283 of 486 pairs,
  non-zero on 86. Independence is in the input only partly — both instruments
  ultimately read the Pi's head pose — so it corroborates the *reading* of the
  yaw rows, not the pose itself.
- **ingest fault in the gap: 1 of 486 pairs (0.2 %).** `camera_fault` has 2,049
  rows, `source='perception'`, `2026-09-12T18:30:02Z` .. `2026-09-24T00:40:50Z`,
  states `{error: 1994, dark: 55}`; `tick_summary` covers **every** pair
  (`tick_rows_covering` is 0 on none of the 486) and `frames_fresh` is 0 on
  **none** of them. So camera motion is common across these gaps and ingest
  faults are essentially absent from them — the brief's cause **(c)** is
  half-supported (motion yes, faults no), and motion alone cannot be the whole
  story since it is present across 89 % of the readable gaps whether the pair
  agrees or not.

### The two readers that can return a convincing zero, shown windows they must find rows in

A reader that returns zero is not believed until it is shown a case built to make
it non-zero. Both are in the run, in the same invocation as the counts:

    faults_across over a 60 s window around a KNOWN camera_fault row
      (2026-09-13T11:23:18.204Z): camera_fault_rows 5, states 'error',
      fault_in_gap True                                    -- asserted non-zero
    motion_across over a 20 s window from a KNOWN moving=true pose row
      (2026-09-16T03:10:51.837Z): pose_rows 44, yaw_span_deg 11.454,
      moving_frac 0.5, motion_known True                   -- asserted non-zero
    motion_across over a window BEFORE body.pose's first row:
      pose_rows 0, motion_known False, motion_gt_10deg None
                                     -- asserted UNKNOWN, never False

---

## 6. Every zero band has a fixture in it, built by calling the writer

`bench/113/gx10-1/churn_pairs.py --selfcheck` (also run inside the full
invocation). Seven cases; each builds real `track.Track` objects, drives
`Track.observe` on a 0.125 s grid, lets **`people.PeopleModel.tick`** decide the
events, and shapes the rows through **`room.RoomStage._ledger_event`**, so every
row carries the writers' own spelling. The sink is a list; nothing touches the
live store.

    fixture row KEYS (the writer's own spelling):
      ['at', 'event', 'identity', 'key', 'pid', 'present_s']
    case 'overlap: b enters while a is still held present'
        anon:fixa1 -> anon:fixb1   gap_s    -34.25 [overlap(<0)]  corrected 7.75
    case "0-4 s: b's enter lands just after a's leave"
        anon:fixa2 -> anon:fixb2   gap_s      0.25 [0-4]
    case '4-10 s'
        anon:fixa3 -> anon:fixb3   gap_s      5.75 [4-10]
    case '10-30 s'
        anon:fixa4 -> anon:fixb4   gap_s     15.75 [10-30]
    case '30-120 s: needs a third, long-lived key to bridge the visit'
        anon:fixa5 -> anon:fixb5   gap_s     70.75 [30-120]
    case '>120 s: same shape, a longer bridge'
        anon:fixa6 -> anon:fixb6   gap_s    190.75 [>120]
    case 'a tr: successor: a track with no pid at all'
        anon:fixa7 -> tr:ccc7      gap_s      5.75 [4-10]
    bands the fixtures landed in:
      ['0-4', '10-30', '30-120', '4-10', '>120', 'overlap(<0)']
    bands NOT reachable by any fixture: none
    MUST-FAIL control: rows carrying the key 'type' (the Event dataclass's
      field, not the row's): 0 of 2 -- a reader that asked for '$.type' would
      count 0 for ever
    entity_key, from the writer: no pid -> tr:, pid -> anon:
    SELFCHECK PASS

So the one band that reads **0** in the live table — `[0.38, 0.48)`, the
cosine bracket — is a zero in the *cosine* dimension, and the cosine reader is
exercised by the 34 live pairs that do return one (values from 0.024 to 0.726
spanning three of the five cosine classes, including the >= 0.48 class with
n = 1). The gap bands all read non-zero in the live table and all have a fixture
besides.

---

## 7. The cross-tabulation, and the lever it names

`gap_s` band x prototype agreement today (n 486; the 14-day population and the
all-time control are the same rows, section 2):

| band | same pid | no pid | no prototypes | >= 0.48 | [0.38,0.48) | < 0.38 | total |
|---|---|---|---|---|---|---|---|
| overlap (<0) | 7 | 48 | **182** | 1 | 0 | 22 | 260 |
| 0-4 | 3 | 8 | 23 | 0 | 0 | 0 | 34 |
| 4-10 | 1 | 8 | 24 | 0 | 0 | 3 | 36 |
| 10-30 | 0 | 9 | 53 | 0 | 0 | 6 | 68 |
| 30-120 | 0 | 5 | 43 | 0 | 0 | 2 | 50 |
| >120 | 0 | 14 | 24 | 0 | 0 | 0 | 38 |

with the 42 s leave lag removed:

| band | same pid | no pid | no prototypes | >= 0.48 | [0.38,0.48) | < 0.38 | total |
|---|---|---|---|---|---|---|---|
| overlap (<0) | 7 | 22 | 78 | 0 | 0 | 19 | 126 |
| 0-4 | 3 | 23 | 37 | 0 | 0 | 0 | 63 |
| 4-10 | 1 | 12 | 29 | 1 | 0 | 6 | 49 |
| 10-30 | 0 | 8 | 69 | 0 | 0 | 5 | 82 |
| 30-120 | 0 | 13 | 108 | 0 | 0 | 3 | 124 |
| >120 | 0 | 14 | 28 | 0 | 0 | 0 | 42 |

`gap_s` band x successor prefix (`tr:` = resurrection failed, `anon:` = the
ledger minted):

| band | anon | id | tr | total |
|---|---|---|---|---|
| overlap (<0) | 192 | 27 | 41 | 260 |
| 0-4 | 24 | 7 | 3 | 34 |
| 4-10 | 26 | 3 | 7 | 36 |
| 10-30 | 45 | 19 | 4 | 68 |
| 30-120 | 49 | 0 | 1 | 50 |
| >120 | 28 | 0 | 10 | 38 |

successor prefix x prototype agreement, which is the table that settles it:

| successor | same pid | no pid | no prototypes | >= 0.48 | < 0.38 |
|---|---|---|---|---|---|
| `anon:` (364) | 7 | 24 | **314** | 1 | 18 |
| `id:` (56) | 4 | 2 | 35 | 0 | 15 |
| `tr:` (66) | 0 | **66** | 0 | 0 | 0 |

**The reading.** Only **2.9 %** of pairs (14 of 486) are joined by any recorded
edge, so the churn is between keys nothing joins, as results 111 found. The
brief's decision rule — "short gaps with agreeing prototypes are (a) or (b)
depending on the successor's prefix; long gaps with agreeing prototypes are (b)
at the consolidate step; motion or faults in the gap are (c)" — **cannot be
applied, because the branch it keys on is empty**: exactly **one** pair in 486
has agreeing prototypes. The lever the table names is upstream of all three:

1. **The dominant cause is that there is no face to compare (d).** 314 of the 364
   `anon:` successors, and all 66 `tr:` ones, sit in classes where the ledger
   holds no comparable prototype. That is `bank_is_open`'s 20 s attentive dwell
   plus `evidence`'s 10 s horizon, working exactly as task 35 B.2 designed them —
   and the design's own stated cost ("a pid that never earned a bank is then
   unmatchable by anything, for ever") **is this churn number**. Part B's rule
   must give a short visit a durable, matchable surface, or nothing downstream
   can join these keys at any threshold.
2. **The second cause is concurrency, not absence.** 126 pairs (25.9 %) overlap
   even after the leave lag is removed: the successor was admitted while the
   predecessor was still being detected. rules 4's embedding merge refuses
   concurrent detections by design, so no threshold change reaches these; they
   need Phase 3's NMS or the concurrent-detection exclusion re-examined.
3. **Consolidate's lever is `CONSOLIDATE_MIN_PAIRS`, not its 0.6 floor.** 3
   prototype *pairs* at >= 0.6 is unreachable for two banks with `m*n < 3`, and
   the single most-agreeing pair in the table (0.7256, one prototype each) is one
   of those. 38 of 486 pairs could satisfy the pair count at all.
4. **Resurrection (a) is the smallest of the named causes.** 66 `tr:` successors
   (13.6 %), of which only **11** land in the 4-30 s band where resurrection's
   30 s window and 0.2 IoU would have applied. Camera motion is present across
   89.4 % of the readable gaps, which makes `RESURRECT_IOU` 0.2 a plausible
   contributor for those 11 and not for the other 475.

---

## 8. Everything the brief gets wrong, stated with the rows

1. **`person.key_migrated` has 0 rows** and the brief lists it as an event this
   store has. The writer is real (`people.py:670`, `92f9bd72`, an ancestor of
   HEAD) but reached the tree at 15:18:40Z while the perception process has run
   since 14:01:46Z, so **the zero means "not live", not "never happened"**, and
   it is not a count of anything yet.
2. **A negative `gap_s` is not "two tracks alive at once".** `person.leave` lags
   the last sighting by a floor of 42 s (`PERSON_TTL_S` 30 +
   `PERSON_LEAVE_HOLD_S` 12), and 70.6 % of predecessors' last event is a leave.
   134 of the 260 overlaps are that lag alone. The remaining 126 are two
   *entities* concurrently present, which is a different and still real class.
3. **The expected shape is refuted: 0 of 486 pairs satisfy it.** 4-30 s band is
   21.4 % not "most"; agreeing prototypes is 1 pair not a mode; `tr:` successors
   are 13.6 %.
4. **"Consolidate's 0.6 floor is the lever" is wrong as stated.**
   `CONSOLIDATE_MIN_PAIRS` 3 (`persons.py:149`) counts prototype *pairs*, so it
   is unreachable for banks whose sizes multiply below 3 — which is where the
   best-agreeing pair in the table sits.
5. **"the consolidate ledger" does not exist.** `consolidate` records a merge
   only into `ledger.merged` (`persons.py:1011-1014`), the same map
   `merge_into` uses, and the loader/save cycle flattens every historical record
   to three fields, so the route is unrecoverable for all 48.
6. **`was_key` is not only on `identity_resolved`, and `retired_from` is not only
   on `enter`.** `retired_from` appears on `leave` (26) and `reappear` (21) too.
7. **`$.detail` is not a path in these rows.** The writer flattens it;
   `json_type(json,'$.detail')` is NULL on all 3,720.
8. **`body.pose` is written by `source='gateway'`, not perception**, and its
   history begins 2026-09-15, 2.5 days after the presence history does — so the
   brief's motion instrument cannot cover 314 of the 486 pairs, and those read
   UNKNOWN.
9. **The 14-day population equals the all-time control** because the store holds
   13.70 days of presence rows. The brief's "last 14 days as the population, the
   all-time count as the control" gives one number twice; the 7-day control is
   what shows the bound works.

## 9. Corrections I made to my own instrument before publishing

Recorded because each would have been a published wrong number.

1. **`fault_in_gap` read 486 of 486 (100 %).** A positional index on the
   `tick_summary` rows compared `frames_in` (an integer) against the string
   `"true"`. A reading constant across a population where the measured thing
   demonstrably changes is a broken reader, not agreement — the constant is what
   found it. Rows are now dicts keyed by name; the figure is 1 of 486, and
   `camera_ok` is read through `json_type`, never a truthiness test.
2. **Two pairs printed a cosine of exactly 1.0**, the most striking number in
   the first run. Re-derived: `pid_a` had been taken as
   `sorted(all_pids_ever_seen_on_that_key)[-1]`, which handed key `anon:8577cb`
   the pid `cb0cbd` and then compared **that bank with itself**. The pid now
   comes from the row that supplies the stamp — the pid the ledger held at that
   moment — and the `>= 0.38` count fell from 4 to 1. A first-attempt number
   that agrees with the hypothesis gets questioned less than one that agrees with
   the routine; this is that rule paying out.
3. **I nearly published "merge_into merged 32 of them".** `_merge_routes` had a
   `rec.get("by", "merge_into")` default, and `by` is absent on every restored
   record. The default was manufacturing an answer the store does not hold. It
   now reads `<route not recorded>`, and section 4 records the mechanism.
4. **`allb.merged` was read for retirement** and reported 0 retired pids while
   the live loader was skipping 18 retired banks — because the all-banks shim
   withholds that exact key. Banks now come from one load and merges from the
   other, with the reason in a comment at the line.
5. **The pose endpoint had no staleness bound**, so `at_or_before` would have
   returned a yaw from days earlier and reported "the head did not move". Past
   `POSE_MAX_AGE_S` 5.0 s the endpoint is refused and the pair reads UNKNOWN; a
   positive control over a window before the feed existed asserts
   `motion_known False, motion_gt_10deg None`.

## 10. Constants read from source, with file:line

| constant | value | source |
|---|---|---|
| `TRACK_TTL_S` | 4.0 | `perception/src/perception/track.py:313` |
| `RESURRECT_WINDOW_S` | 30.0 | `track.py:295` |
| `RESURRECT_IOU` | 0.2 | `track.py:290` (deliberately **not** `IOU_MATCH`) |
| `RESURRECT_MIN_COS` | 0.40 | `track.py:300` |
| `IOU_MATCH` | **0.5** (RRRobot's 0.2 at `:234`) | `track.py:274` |
| `NEW_TRACK_NMS_IOU` | 0.4 | `track.py:306` |
| `IDENTITY_MERGE_WINDOW_S` | 300.0 | `track.py:318` |
| `GRAVEYARD_PURGE_S` | `max(30, 300)` = 300.0 | `track.py:319` |
| `EMBEDDING_MERGE_THRESHOLD` | 0.5 | `track.py:324` |
| `EMBEDDING_MERGE_GRAVEYARD_S` | 120.0 | `track.py:325` |
| `IDENTITY_LINGER_S` | 600.0 | `track.py:135`; the linger test is `Track.in_identity_linger`, `track.py:587` (the brief's citation is correct) |
| `ANON_THETA` | 0.48 | `perception/src/perception/persons.py:110` |
| `ANON_THETA_BRACKET` | (0.38, 0.5) | `persons.py:115` |
| `ANON_THETA_PRE` | 0.40 (`= 0.48 - 0.08`) | `persons.py:121-122` |
| `ABSORB_MIN_COS` | 0.6 | `persons.py:134` |
| `K_PROTOTYPES` | 12 | `persons.py:135` |
| `MINT_FRAMES` / `MINT_WINDOW_S` | 8 / 5.0 | `persons.py:141-142` |
| `PROV_TTL_S` | 10.0 | `persons.py:143` |
| `CONSOLIDATE_EVERY_S` | 60.0 | `persons.py:148` |
| `CONSOLIDATE_MIN_PAIRS` | **3 prototype PAIRS** | `persons.py:149` |
| `CONSOLIDATE_MIN_COS` | 0.6 | `persons.py:150` |
| `TTL_DAYS` | 14 | `persons.py:151` |
| `ANON_WAKE_DWELL_S` | 20.0 (the bank-open gate) | `persons.py:175` |
| `PERSON_TTL_S` | 30.0 (RRRobot's 60 at `:129`) | `perception/src/perception/persistence.py:179` |
| `PERSON_FORGET_TH` | 0.05 | `persistence.py:186` |
| `IN_VIEW_GRACE_S` | 4.0 | `persistence.py:191` |
| `PERSON_LEAVE_HOLD_S` | 12.0 | `perception/src/perception/people.py:141` |
| `PERSON_ENTER_REFRACTORY_S` | 600.0 | `people.py:147` |
| `PROTOTYPE_LIMIT` | 500 x 12 = 6000 | `perception/src/perception/persons_store.py:140` |
| `PERSONS_STATE_KEY` | `perception.persons` | `persons_store.py:110` |

All match `docs/rules/perception.md` sections 4 to 6 except where that file
records the re-derivation itself (`IOU_MATCH` 0.2 -> 0.5, `PERSON_TTL_S` 60 ->
30), which the source comments carry in full.

## 11. What I could not establish, and what would settle it

1. **Whether a "disagreeing" pair is one person or two.** The presence timeline
   is the only occupancy record (`state.room_now` is a replaced row with no
   history), so "one person, N keys" rests on results 111's identity
   discriminator — reproduced here, no visit holds two `id:` keys — plus the
   cosine where one exists. For the 126 concurrent pairs and the 33 pairs
   agreeing below 0.38 it cannot be corroborated from the store. **Settled by**
   Part C's recorder/replay (`perception-tick --record` / `--replay`): labelled
   frames make the ground truth, and the same pair census run over the replay
   answers it directly.
2. **Whether the ledger could have matched at the time.** Section 4's named
   limit: `evidence` is not retained, so the bank-only cosine cannot be
   distinguished from the surface the ledger actually had. **Settled by**
   instrumenting `best_cos`'s inputs live, or by the replay.
3. **Which route merged each of the 48 retired pids.** Not retained (section 4).
   **Settled by** a two-line change: stop `load` from overwriting the record's
   fields, or have `consolidate` write its own ledger row. Worth doing before
   Part B, because Part B's acceptance will want to see consolidate fire.
4. **Head motion on 314 of 486 pairs.** `body.pose` did not exist before
   2026-09-15. Not recoverable; forward-looking only.
5. **Whether `person.key_migrated` changes the residual-edge count.** Its writer
   is not live (section 1). One perception restart makes it measurable; that is
   a publish and not Part A's.

## 12. Housekeeping

- Nothing was restarted, stopped or reloaded. No unit touched. `docker` not used.
  gx10-2 and the Pi not touched. Session `reachy` not touched. No commit, no
  push — the files are handed back.
- Every store read was `mode=ro`; the `LedgerStore` proxy's `set` raises and its
  attempt counter read 0 on both loads.
- `bench/113/gx10-1/` totals **236 KB** across three files, all far under 5 MB,
  so nothing went to `~/bench-archive/113/`.
- Scratchpad
  (`/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad`)
  reads **86 M** by `du -sh` at the close, of which **244 KB** is this task's
  (six probe scripts and five run captures); the remainder is earlier tasks' in
  the same session.

## 13. Three amendments `docs/rules/perception.md` has earned, PROPOSED and NOT applied

The brief says "a perception rule finding amends `docs/rules/perception.md` with
its source line and the Part A number". My write scope for this task was named as
`bench/113/gx10-1/` and this results file only, and `docs/rules/perception.md` is
a shared rules file with other readers. The two instructions cannot both be
honoured, so the findings are recorded here for the rules edit to be made
deliberately rather than by a measuring agent's hand. Each is stated as it would
go into the table.

1. **Section 5, "Consolidate and decay" — the pair count is a structural
   precondition, not a threshold.** The row reads "merge persons with `>= 3`
   prototype pairs at cos `>= 0.6`". `>= 3` counts **pairs** (`persons.py:971-973`
   — `sum(1 for p in a.prototypes for q in b.prototypes if cosine >= 0.6)`), so
   two banks of size m and n can reach it only when `m*n >= 3`, and consolidate
   is **structurally incapable** of merging two pids that each hold one or two
   prototypes however well they agree. Part A: the bank-size histogram over the
   pids in 486 within-visit key pairs is `{0: 360, 1: 12, 2: 5, 4: 1, 5: 1, 6: 1,
   10: 1, 12: 3}`; only **38 of 486** pairs have two banks that could satisfy the
   count, and the single most-agreeing pair in the table (**0.7256**, one
   prototype each) is one of the ones that cannot.
2. **Section 5, "Enter/leave hysteresis" — the leave's lag is a floor of 42 s,
   and it belongs in the row.** `PeopleModel._maybe_leave` (`people.py:788-806`)
   fires only after `age > PERSON_TTL_S` **30.0** (`persistence.py:179`) **and**
   `persistence < PERSON_FORGET_TH` **0.05** (`persistence.py:186`), then holds a
   further `PERSON_LEAVE_HOLD_S` **12.0** (`people.py:141`). Part A: 343 of 486
   pairs (70.6 %) take their predecessor's stamp from a `person.leave`, and
   reading that stamp as the moment the person stopped being seen moves the
   overlap class from **126** pairs to **260**. Any consumer measuring an
   interval off `person.leave` is 42 s late by construction.
3. **Section 5, "One bank per person" — the merge's own record does not survive a
   restart.** `persons_store.load` seeds `ledger.merged` with a three-field stub
   (`:499-500`) and `save` republishes `ledger.merged` verbatim (`:680`), so the
   first save after any restart overwrites `by`, `had`, `absorbed`, `refused` and
   `rekeyed`. Part A: **48 of 48** records in `state.perception.persons.merged`
   carry only `pid`, `into` and `restored_from_store`, so no historical merge can
   be attributed to `merge_into` rather than `consolidate`, and
   `consolidate`'s merges have no other sink (`persons.py:1011-1014`). Worth
   fixing before Part B, whose acceptance will want to see consolidate fire.

---

# Part A.2 (gx10-2): the synthetic sequences, and a phantom that is minted in one second

Part A asked the live store what happened. This asks the code what it DOES:
`track.TrackManager`, `persons.AnonLedger` and `people.PeopleModel`, driven
through `people.PersonsStage` -- the object `tick.build_stages` builds -- on
scripted detections and embeddings, under the live constants, with the stage's
own `clock=` seam and nothing else stubbed. The detector, the embedder and the
camera are ours; everything that decides is theirs.

The census could not say WHICH mechanism let a second key open, because the
store keeps no row for the frames in between. Here every tick is ours, so "at
what value of which constant does the second key appear" is a sweep.

**Every sweep's first row is a control that must produce exactly one person**,
and the runner refuses to report the rest of a sweep whose control splits.

## 0. The phantom, which is Ryan's own case

> "either my face in different lighting or a hallucination of background detail
> or a picture on the wall. Only a few were genuinely another person."

A picture on a wall is a face at one fixed bbox with one stable embedding. Run
for 400 ticks (50 s) at the live constants:

    minted at tick   8   (1.000 s)
    admitted at tick 8
    person.enter at  8
    motion_validated False    status identifying
    after 50 s: 1 pid, 1 DURABLE PROTOTYPE banked, 152 observations withheld

**The motion guard works exactly where it is wired, and it is wired to one
transition.** `Track.motion_validated` is set from bbox centres
(`track.py:765-777`) and gates the `unknown_stable` status and nothing else
(`:835`) -- asserted here over the source: the string does not occur in
`people.py` or `persons.py` at all. So `PeopleModel.admitted` (eight detections
in five seconds) and the ledger's mint (eight embeddings above
`ANON_THETA_PRE` in five seconds) both admit and mint a face that has never
moved, **in one second**, and the 20 s dwell floor does not save it: at 50 s the
phantom has a durable prototype, which is the surface every future stranger is
matched against.

`track.py:444-446` says of a wall picture that it "still votes `None` forever
and never becomes a person". That is true of the STATUS and not of the identity:
the sequence above shows it becoming `anon:<pid>`, entering the room, and
banking. The comment is about the half that is guarded.

## 1. The same picture under a head pan, and the blind band

The question this decides: can a phantom guard rest on the existing motion
check? **It cannot.**

    px/tick  tracker told?   motion_validated   status
       0.0       no/yes           False         identifying
       0.4       yes              TRUE          unknown_stable
       0.8       yes              TRUE          unknown_stable
      0.83       yes              TRUE          unknown_stable
      0.84       yes              False         identifying
       2.0       no               TRUE          unknown_stable
       2.0       yes              False         identifying
       8.0       no               TRUE          unknown_stable

**The boundary is `VIEWPOINT_SHIFT_PX` 0.8333 px exactly.** That is the gate
below which a reported camera shift is NOT applied; `MIN_BBOX_MOTION_PX` is
4.1667 px, the spread at which the tracker calls a bbox moving. **They are
different scales, and the gap between them is a blind band**: a pan too slow to
be compensated still accumulates past the motion threshold, so the robot's own
head validates a picture on the wall as a moving person, and no compensation
can help because the shift is never applied.

A guard therefore needs an angle that is stable in the WORLD rather than in the
image -- which is what task 111 D.1's `body_yaw_deg` and its `yaw_frame` now
provide on every object row, and what `room.py` already computes for the roster.

## 2. The two levers, with a measured effect beside each

**The bank floor** (`ANON_WAKE_DWELL_S`, read at `persons.bank_is_open`):

    dwell   attentive   banked   withheld
     19.0     yes          0       144
     20.0     yes          0       152
     21.0     yes          1       152      <- the floor
     21.0     no           0       160
     40.0     no           0       312

The attentive clause is load-bearing and separable: past the floor, a face
looking away banks nothing however long it stays.

**Read this lever knowing what else it banks.** Section 0's phantom banks a
prototype at today's floor; lowering the floor banks phantoms sooner and in
greater number. It is not a re-identification knob with a privacy cost, it is a
re-identification knob with a PHANTOM cost.

**The evidence lifetime** (`PROV_TTL_S`), over a 20 s gap:

    ttl_s   today?   pids   keys   people   joined by
     10.0    yes       2      2       1     the was_key edge
     30.0    no        1      1       1     the tracker never let go
     60.0    no        1      1       1
    300.0    no        1      1       1

At today's 10 s a 20 s gap costs a second pid; **at 30 s and beyond the same
sequence is one pid and one key**. This is the only place the harness moves a
live constant, it puts it back, and every swept row says which value it ran at.

## 3. The mechanism the occlusion sweep names

An occlusion splits the pid at **`PROV_TTL_S`, not at the tracker's miss
limit**: 8 s of no detection is one pid, 12 s is two, on a track the tracker
itself never lost. `Person.evidence` expired, the ledger minted a second pid
under the SAME live track, and the room model migrated the entity
`anon:x -> anon:y`.

**That pair is joined only by the `was_key` edge task 111 added.** Before that
edge landed it was an unjoined pair of exactly the kind Part A's census counts,
which is worth knowing when reading the 486: the population was measured on a
store that could not record this join.

## 4. What the harness got wrong before it was right

**Counting keys instead of people.** A known identity legitimately migrates
`tr:` -> `anon:` -> `id:` -- one person, three keys -- and the first metric
called that a split. **Every known-identity control failed**, which is what a
control is for: the rig was right and the measurement was wrong. It counts
connected components of keys under the recorded edges now, which is the
census's own arithmetic.

**A phase error that produced a finding.** The pan sweep reported the camera
shift one tick BEFORE the bbox moved, leaving a tick of uncompensated residual,
which made a 0.5 px/tick pan validate even when the tracker was told. Fixing
the phase kept the result at 0.5 and removed it at 1.0 -- so the blind band in
section 1 is real, and it took a correct harness to say where its edge is.
A harness whose two halves disagree about when `now` is measures its own seam.
