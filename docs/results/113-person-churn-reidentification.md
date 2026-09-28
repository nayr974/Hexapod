# Section 0: the state of the question (written 2026-09-27, task 112 C.15)

*This file is 2,400 lines written by two boxes across five parts and three days.
This section is for a reader arriving cold. Every number here comes from a
section below and points at it; nothing was re-measured to write it.*

## What the churn is

The robot gives every face it sees a key. Sometimes **one person gets several
keys inside a single visit** — they turn away, the light changes, a frame is
dropped, and the next look mints a new identity instead of recognising the old
one. That is the churn. 486 such pairs are in the record.

Three things cause it, and they are not the three the brief expected:

1. **THE MATCHING SURFACE MOSTLY DOES NOT EXIST.** Before two keys can be
   compared, the first one needs a durable face vector — a *bank*. **360 of the
   384 pids in the table (93.8 %) have none**, so there is nothing to compare
   against; for **441 of 486 pairs (90.7 %) there is no cosine to take at all**.
   A pid only gets a bank after 20 s of *attentive* dwell, and the only other
   surface (`Person.evidence`) is thrown away 10 s after the visit ends and never
   saved. **A visit shorter than that is unmatchable by anything, for ever, by
   design.** (§0, §7)

2. **PHANTOMS.** Ryan's own reading of the false ids was *"either my face in
   different lighting or a hallucination of background detail or a picture on the
   wall. Only a few were genuinely another person."* The store agrees with him:
   **448 of 517 pids (86.7 %) were seen essentially once**, and **57 bearing
   sites hold 311 pids** — one fixed thing minted many times, clustered at the
   outer edge of the lens, **0 of them ever resolved to a name**. A picture on a
   wall is **minted 1.0 s after it appears** and banks a durable prototype at
   50 s, because the motion guard is wired to one status transition and not to
   the mint. (A.2 §0, A.5.0)

3. **DRIFT, and the bar is not where it looks.** Two boxes far apart are two
   tracks and still one pid; **a second pid appears only when the embedder
   disagrees**, below a measured **0.43**. That 0.43 is not `ANON_THETA` 0.48 —
   it is the hysteresis bar, `theta − 0.05`, and it applies only within
   **1.5 s**. A face returning later is judged at the full 0.48. (A.2's fork and
   drift sections)

## What is live on the robot

These change **what is recorded**, not what the robot does. None of them is a
policy choice.

| | what it added | where |
|---|---|---|
| B.0 | the merge record survives a restart — the reader was destroying it | §B.0 |
| B.0.1 | the ledger's two counters reach `tick_summary` instead of going stale at one of two paths | §A.3.2's correction |
| B.0.2 | `person.minted`: **the cosine a refused match scored, which was retained nowhere at all** | §B.0.2 |
| B.1 | the sub-threshold pose residual is carried instead of dropped, closing a blind band | §B.1 |
| B.1.1 | `held` and `bumps_from_residual`, so B.1's fix has a witness of its own | §B.1.1 |
| B.2 | the four pose columns on PERSON rows; object rows had them and person rows had neither half | §B.2 |
| C.1 | `tools/churn_metric.py`, and a **pre-decision baseline filed before Ryan rules** | §C.1, §16 |
| C.2 | the person page answers "why is this a new pid" | §C.2 |

Riding gx10-1's next perception publish: **C.12** (the loader reports the banks
its 14-day TTL dropped — it reported 0 whether none or all had gone) and
**C.13** (a resolution carries its evidence: the vote window and the matcher's
score and its gap to the next identity). Both are in results 112.

## What is unexercised until a face appears

Recorded as untested rather than as working, because a rule that cannot run yet
is not a rule that works:

- **`person.minted`'s cosine** needs a mint, so it says nothing until the next
  stranger. Its fixtures call the writer; the live distribution is empty.
- **B.2's pose columns** need a person row with a bbox and a head pose in the
  same tick.
- **C.13's evidence** needs a *resolution* — a face the gallery names — and the
  426 historical rows cannot be back-filled.
- **B.1.1 is the exception**, and deliberately: `held` moves on head motion
  alone, so the blind-band fix can be seen working **without waiting for a
  face**.

## What waits on Ryan

Three choices, each with a measured price and none of them taken:

| the choice | what it buys | what it costs |
|---|---|---|
| **the mint guard** ("mint only at `unknown_stable` or `known`") | **a picture on the wall is never minted** | a real person's identity is **2.571 s late** (0.571 → 3.143 s). **Presence does not move**: both enter the room at 0.571 s (A.2's guard section) |
| **the pair of constants**, `PROV_TTL_S` **and** `ANON_HYSTERESIS_WINDOW_S` | rejoining after a gap at all, *and* how far the face may have drifted. Today a face away >1.5 s and >10 s **cannot rejoin at any cosine**; the hold alone restores rejoining but only at 0.485; the pair gives 0.43 at every distance | a longer hold keeps more in memory. **Changing one is half a change** (A.2's "Option 2 priced as a PAIR") |
| **the bank floor** (`ANON_WAKE_DWELL_S` 20 s) | **very little**: 5 s banks the predecessor on **17 more pairs of 486 (3.5 %)**; the dwell distribution is bimodal, p50 3.46 s and p75 223.2 s, so there is almost nothing between 5 and 20 s to catch | **it is not a re-identification knob with a privacy cost, it is one with a PHANTOM cost** — lowering it banks phantoms sooner and in greater number (A.3.4, A.2 §2) |

And the finding that outranks all three: on **225 of the 343 measurable pairs
(65.6 %)** the old face was *still live and matchable* when a new key was made
anyway. **Neither option's mechanism was the binding constraint on those** —
which is why B.0.2's cosine had to exist before any of this is decided. (A.3.0
line 3, A.3.6)

Two ceilings to read the above against: a surface that exists still has to clear
`ANON_THETA` 0.48, and **33 of the 34 both-banked pairs sit below 0.38 today**;
and `CONSOLIDATE_MIN_PAIRS` counts prototype **pairs**, so **only 38 of 486
pairs** could ever satisfy it — the most-agreeing pair in the whole table
(0.7256) is one that cannot. **Consolidate's 0.6 floor was never the binding
constraint; the pair count was.** (§0, A.3.0 line 4)

---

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
reproduces results 111 section 7.2 exactly (section 7 lives in
`docs/results/111-phase-5-carried-items.md`; file named 2026-09-27, C.16). The bound filters; there is simply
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
- `bench/113/gx10-1/` totals **796 KB** across nine files (three each from
  Part A, A.3 and A.5), all far under 5 MB, so nothing went to
  `~/bench-archive/113/`. A.5 READS `~/bench-archive/perception/mints/` (8.3 MB,
  130 `mint.json` files) and writes nothing there; the `face.jpg` and
  `frame.jpg` beside them are never opened.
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

> **The harness moved on 2026-09-27** (task 112 C.14). It is
> `tests/rules/churn_sequences.py`, imported normally by
> `tests/rules/test_person_churn_sequences.py`; it was
> `bench/113/gx10-2/sequences.py`, loaded by path, which made a `bench/` file a
> live dependency of the suite. The run's tables -- `sweeps.log` and
> `phantom.log` -- stay in `bench/113/gx10-2/` with a note pointing at the code,
> and every number below was produced by that file at that path. Re-run it as
> `.venv/bin/python -m tests.rules.churn_sequences --sweep <name>`.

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

---

## The sweeps A.3 made central

## The fork: geometry alone does not mint

A.3's largest class is "the ledger held a face LIVE and minted another pid
anyway". A spatial fork does **not** do it:

    separation   same face          different face
        60 px    1 track,  1 pid    1 track,  1 pid
       140 px    2 tracks, 1 pid    2 tracks, 2 pids
       400 px    2 tracks, 1 pid    2 tracks, 2 pids

Two boxes far enough apart are two TRACKS, and the ledger still matches the
second against the live pid and keeps one. **Two pids appear only when the
embedder disagrees** — which points that class at the drift rather than at the
geometry.

## The drift: the split is at 0.43, not at `ANON_THETA`

    cos 0.45  1 pid      cos 0.425  2 pids
    cos 0.44  1 pid      cos 0.42   2 pids
    cos 0.43  1 pid      cos 0.41   2 pids

**The measured boundary is between 0.43 and 0.425, and `ANON_THETA` is 0.48.**

**CORRECTION, from gx10-1's placement of this number (and my first reading of it
was wrong).** I wrote that the visit's `evidence` carries the face below theta.
The 0.43 is not that: it is rules 5's **hysteresis bar**, `theta -
ANON_HYSTERESIS_OFFSET if recent else theta` (`persons.py:793`), and
0.48 − 0.05 = 0.43 exactly. `recent` is **`ANON_HYSTERESIS_WINDOW_S` 1.5 s**,
not `PROV_TTL_S` 10 s.

My sweep drifts a face that is in frame on every tick, so `recent` is always
true and the bar is always the lowered one — which is why 0.43 is what it
measured. **A face returning after more than 1.5 s is judged at 0.48**, and the
evidence being alive does not change the bar it is judged against.

What that means for the option: **extending the hold alone moves the bar not at
all.** `PROV_TTL_S` decides whether there is still something to match against;
`ANON_HYSTERESIS_WINDOW_S` decides which bar it is matched at. They are a pair,
and a change to one of them is half a change.

## Option 2 priced as a PAIR, not a constant

The cosine at which a face returning after `away` rejoins its own pid. Both
constants are read from the module and put back, and every row says which
values it ran at:

    away     today (10 s, 1.5 s)   hold only (300 s, 1.5 s)   the PAIR (300, 300)
     3 s          0.485                    0.485                    0.43
    30 s          NEVER                    0.485                    0.43
   120 s          NEVER                    0.485                    0.43

(The search steps down in 0.005, so 0.485 is the last passing value and the
boundary lies in [0.480, 0.485) — `ANON_THETA` exactly.)

**Three readings, and the middle one is the correction.**

* **Today**, a face away for more than the 1.5 s hysteresis window and more
  than the 10 s hold cannot rejoin at ANY cosine. Its evidence is gone and
  there is nothing to match against.
* **The hold alone is not useless, and it does not move the bar.** It turns
  "never" into "at theta" — the face can rejoin again at 30 s and at 120 s —
  but it rejoins at **0.485**, because `recent` is false after 1.5 s and the
  bar is the full one. gx10-1's "extending the hold alone moves the bar not at
  all" is exactly right about the BAR, and the measurement adds that the
  possibility of rejoining at all is restored.
* **The pair** gives 0.43 at every distance: the hold keeps something to match
  against, the window lowers what it is matched at.

So the two constants buy different things and Ryan should be asked for both
together: `PROV_TTL_S` buys **whether** a returning face can rejoin,
`ANON_HYSTERESIS_WINDOW_S` buys **how far it may have drifted** when it does.

## The mint guard's price

"Mint only at `unknown_stable` or `known`", measured with none of it built: the
two moments the rule would sit between are the mint today and the track first
reaching a status the rule admits.

    a picture on the wall        minted today 0.571 s   under the guard: NEVER
    a real person, moving slowly minted today 0.571 s   under the guard: 3.143 s

**The picture is never minted. A real person's identity is 2.571 s late.** And
**presence does not move**: both enter the room at 0.571 s either way, because
admission is counted over detections and has nothing to do with the mint. A
person the robot cannot yet name is still a person in the room.

That is the whole cost, and it is Ryan's to weigh: a couple of seconds before a
stranger becomes an id, against a wall picture never becoming one at all.

---

# Part A.3: numbers on Ryan's two options (2026-09-26, gx10-1, read-only)

Ruled after Part A was accepted (`7b87f853`): Part B is a decision about WHEN a
face is banked, it has a privacy dimension, and it is Ryan's. It reaches him as
two options — **bank sooner** (more faces kept on disk) or **hold the transient
evidence in memory longer** (persists nothing), or both. This puts numbers on
both, over the SAME 486 pairs, with the same visit construction (imported from
`churn_pairs`, not re-written).

- script: `bench/113/gx10-1/bank_floors.py`
  (sha256 `feb7b917ec3945c419ca14bee7c61885d39e8d086a86d53f5f7b6bd18c794fbe`)
- log: `bench/113/gx10-1/bank_floors.log`, 16,760 B
  (sha256 `07554210a5393a2e7243efccec811d2453271661063c02eb9a486684b95f004c`)
- table: `bench/113/gx10-1/bank_floors.tsv`, 486 rows x 35 columns, 225,041 B
  (sha256 `e86e6c25071e5544abc697997a9041f2322e48454eec5ee34d679b6ae2cce5e6`)
- run stamped by the script off this box's clock: **2026-09-26T17:42:59.005Z**,
  exit 0, `mode=ro`, no restart, no publish. `docs/rules/perception.md` was NOT
  touched (the coordinator is in that file).

## A.3.0 The answer in four lines

1. **Bank sooner barely moves the churn.** Dropping the dwell floor from 20 s to
   **5 s** makes the predecessor bankable on **17 more pairs of 486 (3.5 %)**; to
   10 s, **4 pairs**; to 15 s, **2**. The dwell distribution is bimodal — p50
   **3.46 s**, p75 **223.2 s** — so there is almost nothing between 5 and 20 s to
   catch.
2. **Holding the evidence longer buys about five times as much**, and persists
   nothing: over the current `PROV_TTL_S` 10 s, a **30 s** hold newly covers
   **24** pairs, **60 s** covers **62**, **120 s** covers **84**, **300 s**
   covers **100 (20.6 % of 486)**.
3. **The two options do not cover the same pairs, and the biggest class is
   neither of them.** On **164 pairs (33.7 %)** the predecessor was *still being
   seen* when the successor appeared, and on **61 more (12.6 %)** its evidence
   was still alive under today's 10 s rule. So **225 of the 343 measurable pairs
   (65.6 %)** had a live, matchable face in the ledger and a new key was made
   anyway. Neither option's mechanism was the binding constraint on those.
4. **Both figures are ceilings, not cures.** A surface that exists still has to
   clear `ANON_THETA` 0.48, and Part A measured 33 of the 34 both-banked pairs
   below 0.38 today. Whether the live comparison would have cleared it is Part
   A's named limit and is not in the record.

## A.3.1 The gate, read from source — both clauses, and where "attentive" is decided

`bank_is_open(person, *, attentive, now)` is declared at **`persons.py:186`** and
its whole body is one line at **`persons.py:214`**:

    return bool(attentive) and person.dwell_s(now) >= ANON_WAKE_DWELL_S

a **conjunction**, so both halves are read:

| clause | value | source |
|---|---|---|
| `ANON_WAKE_DWELL_S` | 20.0 | `persons.py:175` |
| dwell is **continuous**; `DWELL_CONTINUOUS_GAP_S` restarts it | 5.0 | `persons.py:163`, restarted in `Person.touch` at `:396`; `Person.dwell_s` at `:382` is `now - visit_start` |
| `attentive` is decided by | `Track._update_attention` | **`track.py:779-789`**: the **median** yaw ratio over `ATTENTION_WINDOW_S` 1.5 s (`track.py:157`) against `ATTENTION_YAW_MAX` 0.35 (`:145`), plus `ATTENTION_YAW_HYST` 0.12 (`:150`) while already attentive, needing `ATTENTION_MIN_SAMPLES` 2 (`:162`) |
| it reaches the ledger as | `Observation.attentive` (`persons.py:289`), filled from `track.attentive` at **`people.py:1132`**, read in `bank_is_open` and nowhere else (`persons.py:689`) |
| `PROV_TTL_S`, the evidence horizon | 10.0 | `persons.py:143`, applied in `_expire_evidence` at `:921-931` |

The gate's docstring gives `ANON_WAKE_DWELL_S` its second job in its own words —
"rules 5's `ANON_WAKE_DWELL_S` already says how long a stranger must be there
before the robot is allowed to care about them; this asks the same question about
the bank, with the same number, plus rules 3's attention" — so the 20 s is one
constant doing two jobs, and the attention clause is deliberate, not incidental.

**The gate was driven through all four corners of its conjunction** in the
self-check, so it is seen to fail before it is trusted:

    attentive=True  dwell= 21.0 -> True
    attentive=True  dwell= 19.0 -> False
    attentive=False dwell= 21.0 -> False
    attentive=False dwell= 19.0 -> False

## A.3.2 The attentive clause is NOT recoverable from this store, and that is a coverage number

Census, with the queries, before any count of it:

    SELECT COUNT(*) FROM ledger WHERE json LIKE '%attentive%'   -> 57
      of which: 56 are source='perception' event='tick_started'
                 1 is  source='gateway'   event='speaker_unbound'
    and the one perception hit sits at $.stages.feed.face_fields[4] == "attentive"
      -- a FIELD-NAME LIST on the boot row, not a value.
    SELECT COUNT(*) FROM ledger WHERE json LIKE '%yaw_ratio%'   -> 56  (same rows)
    control, the per-event key census over the presence rows (Part A section 1):
      no `attentive` key on person.enter / .leave / .reappear / .identity_resolved
    json_type(json,'$.attentive') over those rows -> [(None, 3720)]

The field itself is published to **`faces.json`**, a `RuntimeDirectory` file
rewritten every tick with no history. **So attentiveness at the moment of a
predecessor's last sighting is known on 0 of 486 pairs.** The table below
therefore carries the "with attentive" column as **UNMEASURABLE**, and the
per-pair column reads `UNKNOWN (not recorded)` — **never "not attentive"**. The
gate's own truth table is why that distinction is load-bearing: `False` and
unknown produce the same output, so treating unknown as `False` would look
identical to a measurement and be one.

### The two counters that would have answered this directly have no durable sink

`AnonLedger.absorbs` (`persons.py:572`, incremented `:690`) and
`AnonLedger.bank_withheld` (`:577`, incremented `:693`) are exactly "the bank
gate said yes" and "the bank gate said no". They are in
`AnonLedger.describe()` (`persons.py:1238-1239`) and:

***CITATIONS CORRECTED 2026-09-26, and the zero is now closed.*** *The `:572` and
`:577` above are the INITIALISERS; the increments are `:691` and `:694` at the HEAD
this was written against, one line from the `:690`/`:693` recorded here. And
`:1238-1239` is stale in both path and line: task 113 **B.0.1** (on origin as
`a35c9e69`) moved both counters INTO the `counters` dict inside `describe()` — now
`persons.py:1374` and `:1383` — and out of its top level, where a key left behind
would have gone stale at one of two paths. `tick.PerceptionTick.stage_counters`
collects any dict named `counters` by the path it was found at, so they now arrive
at `tick_summary.stage_counters["persons.ledger"]` beside the five that were
already there. **The two LIKE zeros below therefore describe the world before
B.0.1 and will not reproduce after the next perception restart** — which is the
instrument arriving, not a change in the ledger's behaviour. The first valid row is
the first one written by the new child's own pid, never the row in the restart's
second (task 111's boundary-second trap).*

*The control below is a monotone row count and was read four times in one evening:
**17,701** here, 17,706 at ~17:5xZ, 17,768 at 18:47Z and 17,770 at 18:49:40Z. Each
is right for its moment, which is what the rule about quoting a count with the time
it ran is for; none of them contradicts another.*

    SELECT COUNT(*) FROM ledger WHERE json LIKE '%absorbs%'        -> 0
    SELECT COUNT(*) FROM ledger WHERE json LIKE '%bank_withheld%'  -> 0
    control, a name that IS published:
    SELECT COUNT(*) FROM ledger WHERE json LIKE '%wakes_withheld_labelled%' -> 17701

That is the in-memory-counter family of
`111-phase-5-carried-items.md` section 7.4 (file named 2026-09-27, C.16) in a new place,
and it is why everything below is reconstructed from the presence timeline.
**Publishing these two into `tick_summary.stage_counters['persons.ledger']` would
answer option 1 directly from the next day forward**, at the cost of two keys.

## A.3.3 The reconstruction, and why it is trustworthy

Neither "last sighting" nor "dwell" is recorded. `person.leave.present_s` is, and
Part A established the leave's lag. The arithmetic is:

    last_sighting = leave_ts - 42.0
    first_seen    = leave_ts - present_s
    dwell_upper   = present_s - 42.0

with 42.0 = `PERSON_TTL_S` 30.0 (`persistence.py:179`) + `PERSON_LEAVE_HOLD_S`
12.0 (`people.py:141`), both required by `_maybe_leave` (`people.py:785-806`).
The 42 is exact rather than a range because `persistence` is **set** to 1.0 on
each sighting (`persistence.sight_person`) and decays **linearly** by `dt/ttl`
(`persistence.decay`), so it crosses `PERSON_FORGET_TH` 0.05 at age 28.5 s and
the `age > 30` clause is the binding one for every entity.

**Three confirmations, two of them independent of the source reading:**

1. `MIN(present_s)` over **all 933** `person.leave` rows is **42.001**, and
   `present_s < 42.0` on **0 of 933**. An entity sighted exactly once has
   `first_seen == last_sighting`, so its `present_s` IS the lag.

       SELECT typeof(...), COUNT(*), MIN(...), MAX(...) FROM ledger WHERE
         source='perception' AND json_extract(json,'$.event')='person.leave'
         -> [('real', 933, 42.001, 10728.605)]
       json_type control -> [('real', 933)]
       IS NULL / = '' control -> (0, 0, 933)

2. The **fixture**, built by calling the writer (`Track.observe` →
   `PeopleModel.tick` → `RoomStage._ledger_event`), on a track detected 0.0 to
   12.0 s:

       writer's leave at 54.125 s, present_s 54.125
       reconstructed last sighting 12.125  (true 12.000, error +0.125 s)
       reconstructed first seen     0.000  (true  0.000, error +0.000 s)
       reconstructed dwell         12.125  (true 12.000, error +0.125 s)
       the lag the writer produced: 42.125 s against the 42 s source predicts

3. The two routes to the overlap class agree in the direction the mechanism
   predicts — see A.3.6.

**`dwell_upper` is an UPPER BOUND on the ledger's continuous dwell**, not the
dwell: `Person.dwell_s` restarts on any gap over `DWELL_CONTINUOUS_GAP_S` 5.0,
while the room-model entity survives misses up to `PERSON_TTL_S` 30 s without
leaving, and nothing records intra-episode misses. The bound is the optimistic
direction for option 1, which is the honest way round — a floor the bound says
would not have helped certainly would not have.

### Which stamp each pair used

    dwell / last sighting recoverable:  343 of 486 (70.6 %)
    UNKNOWN:                            143, every one because the predecessor's
      last event in the visit is not a person.leave: {person.enter: 119,
      person.reappear: 24}  (an unclosed episode has no present_s to read)

    the successor's first-sighting stamp:
      365  b's first leave at/after its enter, minus present_s   (exact)
       94  UPPER BOUND: b's enter (b never left in the record)
       27  UPPER BOUND: b's enter (its next leave reconstructs to AFTER the
             enter, so it belongs to a later episode)  <- see A.3.7 correction 1

    the interval's stamp, per pair:
      266  sighting to sighting (exact)
       77  sighting to ENTER (upper bound on the interval)
      143  UNKNOWN: a's last sighting is not recoverable

## A.3.4 OPTION 1, bank sooner

    dwell_upper_s over the 343 recoverable pairs:
      min 0.00  p25 0.22  p50 3.46  p75 223.23  p90 1588.36  max 9852.21

**The distribution is bimodal and the floors sit in the empty middle.** Half the
predecessors were in view for under 3.5 s; a quarter for over 3.7 minutes.

| dwell floor | pairs >= floor | % of 486 | % of the 343 recoverable | with the attentive clause |
|---|---|---|---|---|
| 5 s | 166 | 34.2 % | 48.4 % | **UNMEASURABLE** |
| 10 s | 153 | 31.5 % | 44.6 % | UNMEASURABLE |
| 15 s | 151 | 31.1 % | 44.0 % | UNMEASURABLE |
| 20 s (today) | 149 | 30.7 % | 43.4 % | UNMEASURABLE |

Per **pid**, because a bank is durable — a pid that banks in one visit still
holds it in the next, which is the view that maps onto Part A's "360 of 384 pids
hold nothing":

| dwell floor | pids >= floor | % of 384 |
|---|---|---|
| 5 s | 83 | 21.6 % |
| 10 s | 75 | 19.5 % |
| 15 s | 74 | 19.3 % |
| 20 s (today) | 72 | 18.8 % |

**What a lower floor BUYS — the band between the new floor and today's 20 s:**

    floor  5 s -> 17 pairs newly bankable   (3.5 % of 486)
    floor 10 s ->  4 pairs                  (0.8 %)
    floor 15 s ->  2 pairs                  (0.4 %)

### The current-world anchor, which the ruling required to reproduce

    20 s WITHOUT the attentive clause, per pid:  72 of 384
    pids actually holding a bank today:          24 of 384   (Part A: 360 hold nothing)

**CONSISTENT**, and it is the only relation a conjunction with an unmeasured
second clause can have: the upper bound (72) is >= the observed count (24). The
48-pid gap is the attentive clause **plus** the 14-day TTL, retirement and the
0.6 absorb bar, and this measurement cannot separate them. Had the bound come out
**below** 24 the script would have printed a DISAGREEMENT block and this section
would say so instead of reconciling it; the branch is in the source and was not
taken.

## A.3.5 OPTION 2, hold the evidence longer

The quantity is the interval from the predecessor's **last sighting** to the
successor's **first sighting** — not to its `person.leave`, which Part A showed
is 42 s late by construction and would have understated every band by that much.
The current horizon is `PROV_TTL_S` **10 s**, added to the ruling's four bands as
the baseline, because without it the table says what a hold would *cover* and not
what it would *buy*.

| band | pairs | % of 486 | cumulative % of the 343 recoverable |
|---|---|---|---|
| <= 0 (still in sight) | 164 | 33.7 % | 47.8 % |
| <= 10 s (**today's horizon**) | 61 | 12.6 % | 65.6 % |
| <= 30 s | 24 | 4.9 % | 72.6 % |
| <= 60 s | 38 | 7.8 % | 83.7 % |
| <= 120 s | 22 | 4.5 % | 90.1 % |
| <= 300 s | 16 | 3.3 % | 94.8 % |
| > 300 s | 18 | 3.7 % | 100.0 % |
| UNKNOWN | 143 | 29.4 % | — |

**What a longer hold BUYS — the band above today's 10 s and at or below the new
horizon:**

    hold  30 s ->  24 pairs newly covered  ( 4.9 % of 486,  7.0 % of the recoverable)
    hold  60 s ->  62 pairs               (12.8 %, 18.1 %)
    hold 120 s ->  84 pairs               (17.3 %, 24.5 %)
    hold 300 s -> 100 pairs               (20.6 %, 29.2 %)

So at comparable settings **the hold buys about five times what the floor does**
(62 pairs at a 60 s hold against 17 at a 5 s floor) and it persists nothing.

## A.3.6 The two options cover DIFFERENT pairs, and the largest class is neither

`_expire_evidence` (`persons.py:921-931`) drops a pid's evidence only once
`(now - person.last_seen) > PROV_TTL_S`, and `Person.touch` (`persons.py:388-405`) stamps
`last_seen` on every assignment. So the classes below are the **mechanism's**,
not a choice of bins:

| class | pairs | % of 486 | what it means |
|---|---|---|---|
| **A: the surface was LIVE** (the predecessor was still being seen) | **164** | 33.7 % | neither option's mechanism binds |
| **B: alive under today's 10 s** | **61** | 12.6 % | already covered; neither option needed |
| **C: a longer hold would reach it** | **100** | 20.6 % | option 2's entire reach |
| **D: past 300 s** | **18** | 3.7 % | only a durable bank reaches it |
| UNKNOWN | 143 | 29.4 % | no last-sighting stamp |

**225 of the 343 measurable pairs (65.6 %) are class A or B: the ledger had a
live, matchable face and a new key was made anyway.** Split by the successor's
prefix, which names the mechanism that failed while the surface was live:

    120  anon:  a NEW PID was minted beside a live one -- so the match failed, or
                rules 4's concurrent-detection exclusion refused the join
                ("a merge candidate must NOT be another currently-detected
                track ... Two faces detected in the same frame are two distinct
                people by construction", presence.py:1597-1602)
     22  tr:    no pid was minted at all -- the track never cleared the mint
                floor or never carried an embedding. A different mechanism
                again: the MINT, not the match.
     22  id:    the key became a NAME -- a rekey, not a churn failure

**CAVEAT, with its number:** 52 of the 164 class-A pairs have b's reconstructed
first sighting **before the visit started**, because `PersonEntity.first_seen` is
the TRACK's and a rekey or a merge inherits the older one. For those the stamp is
the entity's history rather than a fresh appearance; the class-A reading holds *a
fortiori* (the surface was live) but the **interval** is not a re-sighting delay.
No tighter durable stamp exists.

**And the pairs only a durable bank reaches:** class D is 18 pairs, of which
**1** has a predecessor that would be bankable even at a 5 s floor. So option 1's
unique contribution over a 300 s hold is a single pair in this population.

### A second route to class A

A decisive number that agrees with a hypothesis is re-derived before it leaves
the box. Part A computed the overlap class from a **different** successor stamp
(b's *enter*, corrected by the 42 s leave lag) and read 126 of 486. This run uses
b's leave-derived **first sighting**, which is earlier than its enter, so it must
find **more** overlaps. On the 266 pairs where both stamps exist:

    overlapping by b's ENTER (Part A's route):        60
    overlapping by b's FIRST SIGHTING (this route):  132

and the lag that accounts for the difference is measured, not asserted: b's enter
minus b's first sighting, n 266, min 0.49 **p50 3.12** p75 49.47 p90 456.75 max
8390.01 s. The p50 of 3.12 s is rules 5's **3.0 s unknown-enter hold**; the long
tail is the inherited `first_seen` of the caveat above.

### Cross-tabulation, dwell floor x re-sighting band

|  | <=0 | <=10s | <=30s | <=60s | <=120s | <=300s | >300s | UNKNOWN |
|---|---|---|---|---|---|---|---|---|
| dwell >= 5 s | 119 | 22 | 5 | 13 | 4 | 2 | 1 | 0 |
| >= 10 s | 110 | 21 | 5 | 11 | 4 | 2 | 0 | 0 |
| >= 15 s | 108 | 21 | 5 | 11 | 4 | 2 | 0 | 0 |
| >= 20 s | 106 | 21 | 5 | 11 | 4 | 2 | 0 | 0 |
| dwell < 5 s | 45 | 39 | 19 | 25 | 18 | 14 | 17 | 0 |
| dwell UNKNOWN | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 143 |

**The ceiling caveat, on both columns.** These are **necessary-condition counts,
not cure counts**. A surface that exists still has to clear `ANON_THETA` 0.48,
and Part A measured 33 of the 34 both-banked pairs below 0.38 today. Whether the
live comparison would have cleared it cannot be established from the record
(Part A's named limit: `evidence` is not retained), so every figure here is an
**upper bound** on what its option could fix.

### Control, in the same call

    all-time   pairs  486 | bankable >=10s  153 | resight <=60s  274
    last 7 d   pairs  122 | bankable >=10s   56 | resight <=60s   68
    last 14 d  pairs  486 | bankable >=10s  153 | resight <=60s  274

14 d equals all-time for the reason Part A section 2 established (the store holds
13.70 d of presence rows); the 7-day row is what shows the bound discriminates.

## A.3.7 Fixtures, and two corrections to my own instrument

**Every band has a fixture built by calling the writer**, and the band is read off
the *reconstructed* quantity, never off the input:

    dwell bands (a track detected for N seconds, the reconstruction checked):
      2.0 s -> 2.12  clears none      7.0 s -> 7.12  clears [5]
     12.0 s -> 12.12 clears [5,10]   17.0 s -> 17.12 clears [5,10,15]
     25.0 s -> 25.12 clears [5,10,15,20]
    re-sighting bands (b's start offset relative to a's last detection):
      -5 s -> -5.12 '<=0 (still in sight)'    +5 s ->   4.88 '<=30s'
     +20 s -> 19.88 '<=30s'                  +50 s ->  49.88 '<=60s'
    +100 s -> 99.88 '<=120s'                +250 s -> 249.88 '<=300s'
    +400 s -> 399.88 '>300s'
    bands NOT reached by a fixture: none
    MUST-FAIL control: presence rows carrying a `dwell_s` or `attentive` key:
      0 of 2 -- a reader that took either from a presence row would find
      nothing for ever, which is why this part reconstructs instead.

**Correction 1, found by an out-of-range value.** The successor's first-sighting
stamp took "b's first `person.leave` at or after b's enter" without checking that
the leave belonged to the episode that enter opened. On one pair the
reconstruction landed **83,618 s after** the enter — 23 hours the wrong way —
because the leave was a later episode's and its `present_s` is measured from a
later `first_seen`. An entity's `first_seen` always precedes its own enter, so
that ordering is now a **guard**: a stamp that fails it is refused (27 pairs) and
falls back to the enter as a labelled upper bound, rather than adjusted. Class A
moved 160 → 164, class C 93 → 100, class D 32 → 18. The out-of-range value is the
only thing that found it; the bands had looked entirely plausible.

**Correction 2, a table that would have manufactured an answer.** The first cut
of the re-sighting table used the ruling's four bands alone. With no band at
today's `PROV_TTL_S` 10 s it reported what a hold would **cover** as though it
were what a hold would **buy**: on the final figures the `<=30s` band is 85 pairs
(61 + 24) and the truthful buy for a 30 s hold is **24**, because 61 of the 85 are
already covered today. The current horizon is now the leading band and every
"buys" line is computed as the open interval above it.

## A.3.8 What A.3 could not establish

1. **The attentive clause, historically.** Not recorded (A.3.2). **Settled
   forward** by publishing `absorbs` and `bank_withheld` into
   `tick_summary.stage_counters['persons.ledger']` — two keys — or backward not
   at all.
2. **The ledger's true continuous dwell.** `dwell_upper` is the entity's sighted
   span; intra-episode misses over `DWELL_CONTINUOUS_GAP_S` 5.0 leave no record.
   Every option-1 figure is therefore optimistic by an unknown amount.
3. **143 pairs (29.4 %) have no last-sighting stamp at all**, because their
   predecessor's episode never closed with a `person.leave`. They are absent from
   both tables and are counted as UNKNOWN, never as a zero.
4. **Whether the cosine would have cleared theta** on any pair either option
   made comparable — Part A's named limit, unchanged.
5. **Whether a class-A pair is one person or two.** Same limit as Part A section
   11: the presence timeline is the only occupancy record. The replay
   (`perception-tick --record` / `--replay`) is the route.

---

# Part A.5: the phantom census (2026-09-26, gx10-1, read-only)

Ryan's own words reframe the task: *"Most of the face ids have been false
positives unfortunately"*, and asked which way: *"Either my face in different
lighting or a hallucination of background detail or a picture on the wall. Only a
few were genuinely another person."* So the pids are not all one person's churn.

- script: `bench/113/gx10-1/phantom_census.py`
  (sha256 `649871ee039de746a6a420555ac5b4b3c26656459fee5edb13e53544c119b5fd`)
- log: `bench/113/gx10-1/phantom_census.log`, 20,965 B
  (sha256 `f7a032964580d26605e5a84afe59b706fabcf0d9208b413f3a29a9af0d3fde87`)
- table: `bench/113/gx10-1/phantom_pids.tsv`, 810 rows x 46 columns, 194,372 B
  (sha256 `b25ce000c6238bd82d56099da613c69cbb6ecd9d49a46c1da56621d67582e94f`)
- run stamped off this box's clock **2026-09-26T18:03:33.748Z**, exit 0,
  `mode=ro`, no restart, no publish. `docs/rules/perception.md` untouched.
  Part A's visit construction imported from `churn_pairs`, not re-written.
  The mint archive's `face.jpg` and `frame.jpg` were **never opened**; only
  `mint.json`. `EXCLUSIONS = ()`: no pid and no pair dropped by any predicate.

## A.5.0 The four findings

1. **448 of the 517 pids with a presence record (86.7 %) were seen essentially
   once** — one visit of at most one leave-lag. `presence_span_s` histogram:
   `{0 s: 210, 39 s: 152, 42 s: 54, 40 s: 12, 45 s: 11, 43 s: 11}`. This is the
   store's own corroboration of his sentence, and it is the largest number in
   A.5.
2. **57 bearing SITES hold 311 pids.** A site is >= 3 pids whose bearings lie
   within 3x the writer's own `MIN_BBOX_MOTION_PX` bar — one fixed thing minted
   many times, which is exactly what "a picture on the wall" predicts. The
   largest tight sites sit at **−48.3°, −44.9°, −44.0°, +45.6°, +39.7°,
   +38.5°** — the outer edge of a lens whose half-width is 48.44° — with
   **0 resolved** pids among them and a median life of 39.0 s.
3. **`motion_validated` is not persisted, but it is RECOVERABLE BY IMPLICATION**
   for the pids that have a mint, through the writer's own guard. 78 of 130
   mints prove the bbox moved; 45 of those are post-compensation and so prove
   the *thing* moved.
4. **The direction of error is the opposite of the ruling's term 1**, and this is
   the most important sentence here. With the flag absent as a column, the only
   per-pid motion evidence is TWO bearing samples, and two samples can only
   UNDER-state motion — so STATIC built on them is an **upper** bound on
   phantoms, not the lower bound "never motion_validated" would have given.
   Nothing in the record yields a lower bound by that route.

## A.5.1 The ruling's term 3: is `motion_validated` persisted? No — established from the writer

From the **writer's source** first, because a "no writer" claim is established
from the writer and not from a row census:

    track.py:882     "motion_validated": self.motion_validated   -- in Track.as_dict
    track.py:1236    TrackManager.snapshot returns [t.as_dict(now) ...]
    people.py:1451   PersonsStage.snapshot puts that under "tracks"
    room.py:593      RoomStage reads that snapshot ...
    room.py:1010-1047 ... and the person entity row it builds carries
                     kind / last_seen / confidence / source / frame / label / yaw
                     AND NO TRACK LIST

Row census agrees, and its control:

    ledger LIKE '%motion_validated%' -> 0 ;  state LIKE '%motion_validated%' -> 0
    ledger LIKE '%tracks%'           -> 22 (none of them perception's)
    control, a name that IS published: LIKE '%motion%' -> 2049 ledger rows

**And the fixture proves it from the writer's end too**: the STATIC fixture's
`RoomStage` produced **393 real entity-row writes**, and their key union is
`['confidence', 'frame', 'kind', 'last_seen', 'source', 'yaw']` — no
`motion_validated`, and no `bearing_deg` either (the column is `yaw`, in
**radians**, so a reader asking for degrees by that name would find nothing).
The count is asserted non-zero **before** the key is looked for: the first cut of
this control ran over an empty list and passed vacuously, which is task 35's
R2/R4 fault, and it was fixed rather than reported.

### But the flag is recoverable by implication, for the 130 pids with a mint

`track.py:835`, the only gate that reads it:

    if status == STATUS_UNKNOWN_STABLE and not self.motion_validated:
        status, label = STATUS_IDENTIFYING, None

so a track whose status **is** `unknown_stable` necessarily had the flag True.
`known` **bypasses** the guard (`:830-834`, "`known` is never demoted") so it
implies nothing, and `identifying` implies nothing either — fewer than
`MIN_BBOX_MOTION_SAMPLES` 4 centres, or 4 that have not yet spread
`MIN_BBOX_MOTION_PX`. `mint.json` carries `status`:

    mint status census: {identifying: 51, known: 1, unknown_stable: 78}
    -> motion_validated was TRUE at the mint on 78 pids,
       and UNKNOWN (never False) on 52.

**The era qualifies the implication — the ruling's term 1 with a concrete
carrier.** Before `2026-09-15T00:11:42.222Z` the compensation was dead on every
tick (`track.py:460-465`), so a head *pan* moved a static object's bbox and set
the flag. `unknown_stable` proves the **bbox** moved; it proves the **thing**
moved only after the boundary:

| mint status | pre | post | spans | unknown |
|---|---|---|---|---|
| identifying | 5 | 39 | 1 | 6 |
| known | 0 | 0 | 0 | 1 |
| unknown_stable | 15 | 45 | 0 | 18 |

**45 pids' mints prove the thing moved**; the 15 pre-era ones prove only that the
bbox did.

### And attentiveness at the mint does not discriminate

A.3 established that attentiveness at an arbitrary moment is unrecoverable and
that limit stands. `mint.json` carries `attentive` at the **instant of the mint**
for 130 pids, which is a surface the limit did not cover, so it is reported
rather than ignored: **104 of 130 mints were `attentive=True`**. A picture facing
the lens reads attentive. The gate's second clause would not have stopped these
mints.

## A.5.2 The ruling's term 4, corrected: the head-yaw correction is unavailable for EVERY person row

| column | object rows / non-null | person rows / non-null |
|---|---|---|
| `body_yaw_deg` | 30,128 / **67** | 871 / **0** |
| `head_yaw_deg` | 30,128 / 67 | 871 / 0 |
| `yaw_frame` | 30,128 / 67 | 871 / 0 |
| `pose_age_s` | 30,128 / 67 | 871 / 0 |

The ruling said D.1's four columns "exist on 66 rows only". They exist on **67**,
and — the part that matters — **all 67 are OBJECT rows and none is a person
row**. So the correction is unavailable for the whole person population, not only
the historical part, and **every bearing in this part is the uncorrected
camera-frame bearing** `room.py:1046` writes.

## A.5.3 Where the per-pid geometry actually lives

- **The mint metadata is not in the store.** `ledger LIKE '%mint%'` → 84 rows, of
  which 45 are `perception`/`tick_started` (the boot row's constants) and the
  rest belong to unrelated sources. It lives in
  `~/bench-archive/perception/mints/<pid>/mint.json` (task 35 Part D).
- **Read by its DECLARED keys** (`mint_crops.py:434-441` plus the caller's meta
  at `people.py:1290-1300`), and the declared set and the present set match
  exactly — `declared-but-absent: none; present-but-undeclared: none` — across
  all 130 files: `at, attentive, bbox, bearing_deg, bytes, crop_box,
  detections_in_window, eye_roll_deg, frame_wh, label, pid, quality, score,
  sightings, status, track_id, yaw_ratio`. `label` is reduced to a 0/1 **inside
  the loader** and the string never leaves it (non-null on 1 of 130).
- **130 files is a LIVING SET, not a total.** The archive is a ring —
  `MAX_MINTS` 256 or `MAX_TOTAL_BYTES` 64 MB (`mint_crops.py:154-155`) — and
  neither bound binds today (130 < 256; the tree is 8.3 MB < 64 MB), but
  `mint_crops.drop` deletes on resolve and on expiry, so **absence of a
  `mint.json` is not absence of a mint**. A count equal to a cap would have been
  a cap; this one is not, and it is still not a total.
- **A person row carries no bearing history.** The presence events have no
  bearing key at all (Part A's field census), `json_type(json,'$.bearing_deg')`
  is NULL on every presence row, and `bearing_rad` appears on `object.enter`
  only (30,160 rows). **So the bearing series per pid is two samples at most**:
  the mint's `bearing_deg` and the entity row's `yaw`. Both come from the same
  writer function — `room.bearing_rad` on the bbox centre, `room.py:1046` and
  `people.py:1281-1289` — so they are the same quantity in the same frame and
  are comparable.

### The populations, each with its query

    distinct non-null $.pid over ANY source='perception' row     521
    distinct non-null $.pid over the PRESENCE rows               517
    entities rows keyed anon:                                    781
    face_prototypes person_keys                                   24
    mint.json files                                              130
    pids that ever appeared on person.identity_resolved             5
    the per-pid table's population (the union)                    810

`entities.yaw`: `typeof` census `[('null', 20), ('real', 851)]`, with the
`IS NULL` / `= ''` control in the same query; range −0.8454 to +0.8410 rad
(±48.44°).

## A.5.4 The classes, and why UNDECIDABLE dominates

STATIC := both bearing samples exist **and** |displacement| <= the writer's own
`MIN_BBOX_MOTION_PX` bar **at that bearing** **and** life >= `ANON_WAKE_DWELL_S`
20 s. The bar is derived, not chosen: `MIN_BBOX_MOTION_PX` is **4.1667** px
(upstream's 5.0 rescaled by 1920/2304 — the ruling quoted upstream's 5.0), and
through `room.bearing_rad` that is **0.286°** on the optical axis and **0.143°**
at 45°, because the pinhole compresses degrees per pixel towards the edge. The
bar is therefore computed per pid and never once.

| class | pids | % of 810 |
|---|---|---|
| UNDECIDABLE (one bearing sample or none) | **705** | 87.0 % |
| SHORT LIFE (under 20 s) | 50 | 6.2 % |
| MOVING | 48 | 5.9 % |
| **STATIC** | **7** | 0.9 % |

UNDECIDABLE by which sample is missing: **673** have the entity bearing and no
mint bearing (the ring dropped it), 25 have a mint and no entity row, 7 have
neither. **The 2-point class is decidable on 105 pids only.**

Era split — a life that crosses the boundary is its **own** group, never assigned
to a side:

| class | pre | post | spans | unknown |
|---|---|---|---|---|
| MOVING | 9 | 38 | 1 | 0 |
| SHORT LIFE | 7 | 43 | 0 | 0 |
| STATIC | 4 | 3 | 0 | 0 |
| UNDECIDABLE | 467 | 211 | 1 | 26 |

Sensitivity, because the bar is derived: STATIC at a 1° bar is 16 pids, at 2° it
is 21; at a 300 s life bar it is 0 at the derived bar and 1 at 2°.

## A.5.5 The bearing-cluster census — the measurement his words actually predict

The 2-point class covers 105 pids. The sample nearly every pid **has** is its
entity row's single bearing (778 of 810), and the signature his words predict
needs only that one: **one fixed thing re-minted many times is many pids at one
bearing.** So the population is clustered rather than paired.

Cluster rule, stated so it can be re-run: single-linkage over the bearing line,
joining two pids when they are within the local `MIN_BBOX_MOTION_PX` bar.
Nothing cleaned by value; every pid with a bearing is in exactly one cluster.
**132 clusters**, size histogram
`{1:39, 2:24, 3:17, 4:7, 5:8, 6:9, 7:7, 8:5, 9:3, 10:2, 11:2, 13:2, 14:3, 15:3, 247:1}`.

**Size alone is not a site.** The largest cluster holds 247 pids across a width
of **14.56°** — fifty times the joining tolerance, a single-linkage chain through
the dense centre, not one thing. A **SITE** is a cluster of >= 3 pids whose
**width** is within 3x the local bar: **57 sites holding 311 pids.**

| bearing | pids | width | life p50 | resolved | nearest_turn p50 | pre/post/spans |
|---|---|---|---|---|---|---|
| −3.31° | 247 | **14.564°** (a chain, not a site) | 0.3 s | 3 | 449.9 s | 146/100/1 |
| −44.90° | 15 | 0.808° | 39.0 s | **0** | 884.5 s | 12/3/0 |
| −44.03° | 15 | 0.905° | 39.0 s | **0** | 604.5 s | 12/3/0 |
| −17.04° | 15 | 1.616° | 39.0 s | 0 | 1053.6 s | 10/5/0 |
| −14.31° | 14 | 1.232° | 0.3 s | 0 | 373.9 s | 8/6/0 |
| +38.46° | 14 | 0.900° | 39.2 s | **0** | 541.6 s | 7/7/0 |
| +45.59° | 14 | 0.894° | 39.0 s | **0** | 164.0 s | 5/9/0 |
| −48.25° | 13 | **0.367°** | 39.0 s | **0** | 150.0 s | 12/1/0 |
| +39.69° | 13 | 0.911° | 19.4 s | **0** | 549.4 s | 7/6/0 |
| −15.45° | 11 | 0.728° | 39.1 s | 0 | 2221.7 s | 5/6/0 |

By distance from the optical axis (the frame's half-width is 48.44°):

| band | pids | resolved | nearest_turn p50 | quiet (>420 s) |
|---|---|---|---|---|
| within 10° of the axis | 262 | **4** | 370.1 s | 60 |
| 10 to 30° | 226 | 0 | 498.4 s | 84 |
| 30 to 40° | 125 | 1 | 476.5 s | 53 |
| beyond 40° (the outer edge) | 165 | 0 | 318.6 s | 60 |

**Every one of the 5 resolved pids sits within 40° of the axis, and 4 of them
within 10°** — consistent with a person in front of the robot and with the outer
bands being something else.

**Caveat, the same shape as the one above.** A cluster is not proof of a phantom:
a person who habitually sits in one place makes one too, and the bearing is
uncorrected for head pose (A.5.2), so a pid seen while the head was turned lands
at a bearing that is not where the thing is in the room. What makes a cluster
evidence is the **conjunction** with the columns beside it — at the frame edge,
short lives, never resolved, no conversation within 420 s — and the table carries
each so a reader of one row can weigh it.

### Why `life p50` reads 39.0 s on site after site — chased, not filed

A reading constant across groups is a broken reader until the mechanism is named.
It is not a reader fault; it is the dominant population. `presence_span_s` is the
first presence event to the last, and for a pid **seen once** that is exactly
enter-to-leave: the leave fires 42 s after the last sighting and the enter about
3 s after the first (rules 5's unknown-enter hold), so the span is ~39 s by
construction. `{0 s: 210, 39 s: 152, 42 s: 54, 40 s: 12, 45 s: 11, 43 s: 11}` —
**448 of 517 pids were seen essentially once.**

**And `entity_life_s` is not usable**: `entities.ts` equals `entities.last_seen`
on **459 of 778** person rows, so the entity row's own lifetime reads ~0 for most
pids and would have called every one of them short-lived. The life used
throughout is the presence span; the entity figure is its own column and this is
its named limit.

## A.5.6 The 486 pairs, split by EACH SIDE's class

| predecessor \ successor | STATIC | MOVING | SHORT | UNDEC | NO PID | total |
|---|---|---|---|---|---|---|
| STATIC | 0 | 1 | 0 | 0 | 0 | 1 |
| MOVING | 0 | 9 | 2 | 30 | 0 | 41 |
| SHORT | 0 | 2 | 6 | 6 | 1 | 15 |
| UNDEC | 2 | 24 | 12 | 300 | 43 | 381 |
| NO PID | 0 | 0 | 2 | 24 | 22 | 48 |
| **total** | **2** | **36** | **22** | **360** | **66** | **486** |

**A pair with either side STATIC: 3 of 486 (0.6 %).** So the 2-point STATIC class
does **not** explain the within-visit churn Part A measured — 381 of 486 pairs
have an UNDECIDABLE predecessor, which is the ring's doing, not a finding about
the pairs. The phantom population and the churn population **overlap far less
than the pair table can resolve**, and the honest reading is that the pair census
cannot be split by phantom class at this coverage.

## A.5.7 The control population, and it cannot discriminate

| pid | resolutions | life_s | span_deg | bar_deg | era | class | nearest_turn_s |
|---|---|---|---|---|---|---|---|
| 450ed9 | 407 | 1,158,208.9 | — | 0.2853 | spans | UNDEC | 83.1 |
| 7e02e9 | 16 | 93,235.0 | — | 0.2776 | pre | UNDEC | 32.4 |
| 016727 | 1 | 44.1 | — | 0.1984 | pre | UNDEC | 7.4 |
| **bc079e** | 1 | 23,180.6 | — | 0.2857 | pre | UNDEC | **5902.1** |
| d7c99f | 1 | 4,490.0 | — | 0.2847 | pre | UNDEC | 37.5 |

**n = 5, and the control cannot discriminate at that size.** With 5 pids, 0
static and 1 static are not distinguishable, so **"the guard is nearly free at
admission" is NOT established by this population**. It is reported as the whole
of what the store holds, not as a rate. Era split: 4 pre, 1 spans. Every one is
UNDECIDABLE because the mint ring dropped their crops — `mint_crops.drop` deletes
on **resolution**, so the resolved population is *systematically* the one without
a mint bearing. That is a structural blind spot, not a coincidence.

## A.5.8 The third class: a candidate PICTURE OF HIM

Ruled from his own word: a wall picture **of him** resolves to his id, so
`resolved AND static over a long life` is neither a still person nor an anonymous
phantom. By bearing and life: **0 of 5**, because all five are UNDECIDABLE for
the reason above. So the class is decided by the **second** discriminator
instead, and it fires:

- **`bc079e`: resolved to his identity exactly once, over a 23,181 s (6.4 h)
  life, with the nearest turn of his 5,902 s (1 h 38 m) away.** It is the only
  resolved pid whose every presence stamp is more than 420 s from any turn of
  his. results 35 had already recorded `bc079e` and `d7c99f` as having "resolved
  to Ryan while clearing nothing at the 0.6 absorb bar" — a ghost match. A
  resolution to his face while he had not spoken for an hour and a half either
  side, sustained over six hours, is the signature his own words describe.
- The first co-presence route is also computed: **1 pair in Part A's 486 has a
  resolved pid on both sides** (`7e02e9` → `016727`, visit 173, gap 4.467 s) —
  two pids both resolving to the one identity within five seconds of each other,
  which is one person or one person and a picture of them.
- The quiet discriminator over the whole population: **261 of the 517 pids with a
  reading have every presence stamp more than 420 s from any turn of his**, by
  class `{MOVING: 17, SHORT LIFE: 23, STATIC: 4, UNDECIDABLE: 217}`. The bar is
  the room model's own 42 s departure belief x10, not a round number. Note he
  spoke on **every day** of the presence history (09-12 to 09-25), so the
  day-granularity version of this discriminator can never fire and the gap to the
  nearest turn is the only usable form — the ruling's "present across days with
  no conversation at all" is not reachable in this store, and the reason is in
  the per-day turn table in the log.

## A.5.9 The guard's cost at admission

`motion_validated` needs `MIN_BBOX_MOTION_SAMPLES` 4 centres and a
`MIN_BBOX_MOTION_PX` range; admission fires at 8 detections in 5 s, and
`people.py:475-481` states the cost of refusing — *"no row, no sighting, no
presence."* Task 35 Part C **removed** a mint-based floor from admission for that
reason.

- It **cannot** be priced from the resolved population (n = 5).
- What the census **can** say: of the pids with a decidable class, STATIC is
  **7 of 55 (12.7 %)**, so a guard at admission would have refused at most that
  share of rows — and **the same figure is the phantom ceiling**. That is the
  whole tension in one number, and it is an upper bound on both sides at once.
- The recommendation the numbers support is the one already ruled: the guard
  belongs at the **mint**, not at admission. At the mint the `status` field
  already carries the implication (A.5.1), so a mint could require
  `unknown_stable` — i.e. `motion_validated` — **without adding a field**, and
  that would have refused 52 of 130 mints while refusing no row, no sighting and
  no presence.

## A.5.10 Fixtures — every class reached by a scripted track through the writers

`Track.observe` → `PeopleModel.tick` → `RoomStage.entity_rows` /
`_write_entities`, with the bearing read **out of the entity row the writer
built**, so the arithmetic under test is `room.bearing_rad` as `room.py:1046`
calls it:

    bar in degrees at the axis 0.2861; at +40 deg 0.1675 (why it is per-pid)
    STATIC  fixture: bbox never moves, 393 ticks, life 50.0 s,
                     bearing 1.0313 -> 1.0313, span 0.0 vs bar 0.2860 -> STATIC
    MOVING  fixture: 1 px per tick, bearing 1.5126 -> 26.3847,
                     span 24.8721 vs bar 0.2291 -> MOVING
    AT THE BAR:      4.16667 px over the whole run -> span 0.2807 vs bar 0.2859
                     -> STATIC   (the boundary is driven, not assumed)
    SHORT-LIFE fixture: life 5.0 s -> SHORT LIFE
    UNDECIDABLE fixture: one bearing sample -> UNDECIDABLE
    bank_is_open driven through all four corners of its conjunction
    MUST-FAIL control: 393 entity-row writes asserted non-empty FIRST, then
      their key union ['confidence','frame','kind','last_seen','source','yaw']
      shown to lack motion_validated and bearing_deg

## A.5.11 Where the ruling was wrong or incomplete

1. **`MIN_BBOX_MOTION_PX` is 4.1667, not 5.0.** 5.0 is upstream's; ours is that
   rescaled by 1920/2304, and the ruling's own sentence says the rescale applies.
   The bar in degrees follows from the live value.
2. **D.1's four columns are on 67 rows, not 66 — and all 67 are OBJECT rows.**
   The head-yaw correction is unavailable for the entire person population, not
   only the historical part.
3. **`motion_validated` is not merely absent: it is implied.** The ruling said to
   make it a named limit if it is not persisted. It is not persisted, and the
   limit is named — but `track.py:835` makes `mint.json`'s `status` a carrier for
   it on 130 pids, which the ruling did not anticipate and which is the closest
   thing to the lower-bound discriminator it wanted.
4. **STATIC is an UPPER bound here, not a lower one.** The ruling's term 1 assumed
   the lower-bound direction from "never motion_validated". With that column
   gone, the available discriminator errs the other way.
5. **"Present across days with no conversation at all" cannot fire**: he spoke on
   every day of the presence history. The gap to the nearest turn is the usable
   form, and the per-day table is in the log.
6. **Attentiveness is recorded at the mint** for 130 pids. A.3's limit is about an
   arbitrary moment and stands; this surface was outside it, and it is reported
   rather than skipped — 104 of 130 attentive, so the clause does not
   discriminate phantoms.
7. **The resolved population is structurally the one without a mint bearing**,
   because `mint_crops.drop` deletes on resolution. Any future control over
   resolved pids has the same blind spot unless the drop is changed or the
   bearing is persisted elsewhere.

## A.5.12 What A.5 could not establish

1. **A lower bound on phantoms.** The quantity that would give one is not
   persisted; the implication in A.5.1 covers 130 of 810 pids and, pre-era, only
   proves the bbox moved.
2. **A bearing series per pid.** Two samples at most, and 673 pids have one.
   Settled forward by writing the bearing onto the presence rows, or by keeping
   a per-pid bearing range in the ledger row — either is one field.
3. **Whether a tight site is a picture, a person's habitual seat, or a
   head-pose artefact.** The bearing is uncorrected and there is no second
   viewpoint. Settled by Part C's replay, or by filling D.1's four columns for
   person rows.
4. **The guard's cost at admission**, for want of a control (n = 5).
5. **Which of his three causes each pid is** — "my face in different lighting",
   "a hallucination of background detail", "a picture on the wall". The store
   holds no brightness per pid except for the 24 banked ones
   (`face_prototypes.bucket`'s first field, `BRIGHTNESS_EDGES` (0.30, 0.65)), so
   the lighting hypothesis is not separable here. That is the one of his three
   this census cannot address at all.

## 14. Two notes from gx10-2's A.2, checked here (2026-09-26)

Both arrived from the other box as claims and are recorded with what this box
read, because a correction is checked like the claim it corrects.

### 14a. A.3's population note: an occlusion splits a pid at 10 s, not at the tracker's miss limit

gx10-2's A.2 reports that an occlusion splits a pid at `PROV_TTL_S` **10 s** rather
than at the tracker's miss limit — 8 s of no detection is one pid, 12 s is two, on a
track **the tracker itself never lost** — and that the resulting pair is joined only
by task 111's `was_key` edge.

**The consequence for Part A's population, which is why it belongs here.** The 486
pairs were counted on a store that **could not record that join**: `person.key_migrated`
has 0 rows over the whole window, because its writer landed on 2026-09-26 and
perception's running child predates the file (§1 and §11). So a sequence that today
would leave an edge behind appears in Part A as an unexplained key change. This does
not move any number in Parts A, A.3 or A.5 — no pair was excluded for lacking an edge,
and `edge_joined` is a column rather than a filter — but a re-run over a window that
includes the live writer will show some of these pairs joined, and **that is the
instrument arriving, not the churn falling.**

### 14b. The implied-flag guard cannot rest on the motion check alone: a slow pan hides in the apply gate

gx10-2 reports that under a head pan the blind band is exact. Checked here, from
source and by computation:

    VIEWPOINT_SHIFT_PX  = rescale_px(1.0) = 0.8333 px   (persistence.py:364, :372)
    the apply gate      track.py:955  `if abs(dx) + abs(dy) >= VIEWPOINT_SHIFT_PX: translate(...)`
    MIN_BBOX_MOTION_PX  = rescale_px(5.0) = 4.1667 px   (pixel_scale.py)

**And the sub-threshold residual is LOST, not accumulated.** `HeadPoseMotion.shift`
(`body_pose.py:536-572`) advances its reference **unconditionally** —
`previous, self._last = self._last, pose` — so the delta is consumed whether or not it
is applied, and the next tick measures from the new pose. A shift below the gate is
discarded at `track.py:955` and never comes back.

Computed through the writer's own `pose_shift_px` on the 1920x1080 decode:

    the apply gate is a per-tick yaw of      0.05721 deg
    at PERCEPTION_PULL_HZ 14 that is a pan of 0.8010 deg/s
      -> ANY PAN SLOWER THAN 0.80 deg/s IS NEVER COMPENSATED
    the motion bar is exactly                5.0 sub-threshold ticks
      -> a STATIC object crosses MIN_BBOX_MOTION_PX after 0.357 s of such a pan

So a picture on a wall is validated as a moving person by a head pan slow enough that
no single tick clears the gate, in under four tenths of a second. This is not a
marginal band: 0.8 deg/s is a deliberate slow scan or a drifting hold, not a fast
look, and the guard is blind in exactly the regime a robot looking around slowly
occupies.

**What it does to A.5's classes.** It is a second reason `motion_validated` over-states
motion, and it compounds the one already recorded: A.5's STATIC is an **upper** bound on
phantoms because two bearing samples can only under-state motion, and this says the
flag itself can be set by the camera rather than the subject even in the
post-compensation era. The 45 mints described in A.5 as "post-compensation and so prove
the thing moved" are **weakened by exactly this**: they prove the bbox moved while a
pose was being applied, not that every tick of their life was compensated. The honest
reading is that `unknown_stable` proves motion **of the bbox**, and the attribution of
that motion to the subject holds only above 0.8 deg/s of head rate.

**Therefore the mint guard cannot rest on the motion check alone**, and B.1 — carrying
the sub-threshold residual across ticks so a slow pan is compensated in aggregate — is
a prerequisite for the guard rather than an improvement beside it. A guard built on a
flag that a slow pan can set would refuse real people and admit pictures, which is the
wrong error in both directions at once.

---

# Part B (gx10-2): the instruments, and the two defects they exposed

Four items, in the order they were built. Two are INSTRUMENTS -- they change
what is recorded and nothing about what the robot does -- and two are defect
fixes with no behaviour trade. None of the policy choices is here: the mint
guard, the in-memory hold and the bank floor are Ryan's, and this part is what
puts a number beside each.

| | what it is | what it changes |
|---|---|---|
| B.0 | the merge record survives a restart | a row that was being overwritten |
| B.0.2 | `person.minted`, with the cosine the match was refused at | a number that existed nowhere |
| B.1 | the sub-threshold pose residual is carried | a measured delta that was discarded |
| B.2 | the four pose columns on PERSON rows | a row that had half the geometry |

## B.0: the merge record was destroyed by the READER

`persons_store.save` strips only `at` and has always kept the rest. **`load`
read the stored map for `into` alone** and seeded `ledger.merged` with a
three-field stub, so the first save after a restart wrote the stub back over
the full record and `by`, `had`, `absorbed`, `refused` and `rekeyed` were gone
for ever. **Consolidate has no other sink**: nothing else records how many
prototypes a merge absorbed or refused, so once they were overwritten there was
nowhere left to ask. All 48 of 48 live records had lost them.

A fix aimed at `save` would have changed nothing. `load` carries the whole
stored record through now, and the comment claiming the map was "restored onto
the ledger as well as applied" is corrected: it was true of `into`.

**`at` stays absent, and that is not the same bug.** It is `time.monotonic()`,
the box's uptime; a stamp that survived a reboot as a SMALLER number than it was
would be worse than no stamp.

Beside it: `merge_into`'s records name who made them (`by`), which consolidate's
own have carried since task 35 -- two merges that mean different things must not
read the same afterwards -- and `CONSOLIDATE_MIN_PAIRS` now documents that it
counts PAIRS over the cross product, so `m * n >= 3` is a precondition before
the cosine floor is consulted. No behaviour change in either.

Four mutants, 0 holes. **Mutant one is today's code**, and the test drives the
whole cycle -- merge, save, reload, SAVE AGAIN, reload -- because one save and
one load would have passed on the old code for the fields the stub happened to
carry.

## B.0.2: `person.minted`, and the number that existed nowhere

`_assign_one` `continue`s past every pid under its bar, so **the cosine a
refused match scored was retained nowhere at all** -- not in a row, not in
memory. Of A.3's 164 pairs where the ledger held a face LIVE and minted another
pid anyway, the store cannot say whether the match failed narrowly or not at
all, and it could not have.

One row per mint: `best_cos`, `best_pid`, `best_was_live`, `live_pids`,
`theta`, `reason`, and the TRACK's `status` and `motion_validated`. Counts and
flags; no embedding, asserted.

**Assembled in `PersonsStage`, because neither half can write it alone**: the
ledger knows the cosine it refused and how many pids were live, the tracker
knows the status and whether the bbox ever moved. Those last two are what price
the mint guard.

**`reason` has two values and not three.** The mint path cannot refuse for
concurrency -- `_live_tokens` is consulted only in the merge and consolidate
paths, never between the match search and the mint -- so `concurrent` would be
a value with no writer, which is the fault this task exists to fix.
`best_was_live` carries the fact instead. **Not** in `ROOM_EVENT_TYPES`: an
instrument, and ROOM.md does not need a line saying a stranger was minted.

Nine mutants, 0 holes; mutant one is today's code and two turn a recorder into a
gate. Two earlier tests were made PRECISE rather than deleted: they asserted
`motion_validated` and `_live_tokens` do not OCCUR in those modules, and B.0.2
legitimately reads both to record them. **The claim that matters is that nothing
outside the tracker DECIDES on them**, so both parse the source and check the
identifier never reaches a conditional.

## B.1: the sub-threshold residual is carried, not dropped

**The defect.** `HeadPoseMotion.shift` advances its pose reference
unconditionally, so a delta is CONSUMED whether or not anything uses it, and
`track.py:955` applies the shift only at or above `VIEWPOINT_SHIFT_PX`. A delta
under the gate was measured, reported, discarded, and then unrecoverable.

**What it cost.** The gate is a PER-TICK threshold, so the angular rate it hides
depends on the pull rate — 0.4577 deg/s at 8 Hz and **0.8009 deg/s at the
deployed 14 Hz**. *The blind band widens as the robot looks faster.* Under it
nothing is compensated at all, while `MIN_BBOX_MOTION_PX` 4.1667 px is about
five sub-threshold ticks, so a picture on the wall drifts across the frame and
is validated as a moving person in half a second under a slow scan.

gx10-1 computed 0.80 deg/s from the store side; this reaches 0.8009 from the
code side through the writer's own `pose_shift_px`. **Two derivations agreeing,
not one fitted to the other** — and finding the agreement needed a correction of
mine: my first pricing swept 0.5–10 deg/s and showed the picture never
validating, because at the harness's 8 Hz those rates are all *above* the gate.
The harness takes the rate as a parameter now and reports it on every row.

**The fix is arithmetic, not policy.** A measured delta is held until it is big
enough to apply, then applied in full. The total rotation over any span is
unchanged; it arrives in fewer, larger pieces. The threshold is imported from
`persistence`, not retyped, so the hold moves if the gate does. A pose gap drops
the residual with the reference, for the same reason the reference is dropped:
a held residual whose other end no longer exists would deliver the gap.

**Priced before it was built, then re-measured against the real module** at
14 Hz:

    deg/s   today: picture      B.1: picture   today: person   B.1: person
     0.20   validated 1.571s       never          0.500 s        0.571 s
     0.40   validated 0.857s       never          0.429 s        0.571 s
     0.79   validated 0.500s       never          0.286 s        0.571 s
     0.81   never                  never          0.571 s        0.571 s
     2.00   never                  never          0.571 s        0.571 s

**It is not a trade.** The phantom path closes entirely and a real person pays
0.285 s at worst. The held/applied counts show the carry doing what it says: 80
applied and 320 held at 0.2 deg/s, about one tick in five.

Six mutants, 0 holes — **mutant one is today's code**, and two gaps were real:
the sequence-level test exercised only the harness's stand-in, so reverting the
real module left it passing; and nothing checked `last_shift` on a held tick,
where my own comment was wrong (it reports what was APPLIED, which is zero).

One conservation check was wrong before it was right: I asserted `emitted ==
went in` and was short by exactly the pending residual. The invariant is
**`emitted + pending == went in`**, which is the difference between "carried"
and "dropped" written as a number.

## B.1.1: the fix carries its own witness

`HeadPoseMotion.counters` published `shifts`, `skipped_no_pose` and `bumps`,
and **a bump from one large shift is the same number as a bump from an
accumulated creep**. So B.1 had no witness on the tick row at all: the fix for
a blind band was itself invisible.

`held` (ticks the shift was held) and `bumps_from_residual` (applied shifts
that existed only because the residual was carried) are in the counters now. A
reader can tell "the head moved a lot" from "the head crept and we finally
applied it", and can see the fix working without waiting for a face to appear.

**The counter read zero on a creep it was watching, before it was right.** The
first version asked "was something held on THIS tick", and the holding happens
on the ticks BEFORE the one that finally crosses -- on that tick `held` does not
move at all. It asks whether anything was PENDING coming into the tick now.

Five mutants, 0 holes; mutant one is today's code, and one of them makes a big
movement look like a creep. A sixth was withdrawn as **behaviourally
equivalent**: it moved the pending read one line down, between the fold-in and
the clear, where `_residual` still holds the same value. It scored a hole that
was not one, and the read that actually breaks -- one after the CLEAR -- is the
mutant in its place.

## B.2: the four pose columns on a PERSON row

Task 111 D.1 put `body_yaw_deg`, `yaw_frame`, `head_yaw_deg` and `pose_age_s`
on OBJECT rows; the roster has carried them since task 38 E.2; **person rows
had neither half.** A person row and an object row are read by one function
(`_bearing_of`), so one carrying the compensated angle and the other not is how
a reader ends up compensating one and not the other.

**No migration.** 0017's columns are on `entities` and are not kind-gated, and
`acl.PERCEPTION` already admits them -- checked rather than assumed.

Written at `room.entity_rows`, by the same arithmetic as the object path and
with the pose taken ONCE per tick for the reason `objects.py` takes it once:
`PoseReader.latest` is where the staleness judgement is made, and asking it per
person would let two people in one frame disagree about whether there was a
pose.

**They are written WITH `yaw` and never without it.** `Store.set` writes only
the columns it is given, so a column not named is a column not cleared -- and a
`body_yaw_deg` left behind from a tick that had a bbox, beside a `yaw` from the
same tick, is at least internally consistent. Splitting them would leave two
angles from two different moments on one row. Asserted through the AST, not by
splitting the source at the `if`: a textual "appears after the branch" cannot
tell a statement inside it from one dedented out, and a mutant that moved the
block out passed the first version of that test for exactly that reason.

**Why it matters beyond tidiness**: the mint guard's fallback signal is an
angle that is stable in the WORLD, and a camera pan cannot fake one. The
image-frame bearing can be moved by the robot's own head; `body_yaw_deg`
cannot. It is also the person bearing A.5 could not correct.

The console reads them as the object page does, on `/api/perception/person` and
on the SPA's person page -- the same four in the same words, and the same note
when the frame is the camera's. The route falls back to the roster entry, so a
person in frame right now is answered from the live tick and one who is not is
answered from their row; `yaw_frame` defaults to the CAMERA and never to
nothing, because **a missing frame is not a body frame**.

Seven mutants, 0 holes; mutant one is today's code, and the sweep is at head yaw
0, +30 and -30 -- 0 because the two frames agree there and it catches the defect
only through `yaw_frame`, both signs because a mirrored axis passes every test
that looks one way.

**Two of those mutants were wrong before they were right, and one of them
matters.** The mirrored-axis mutant anchored on the bare expression
`head.yaw_deg - math.degrees(bearing)` -- which `room._person` carries too, and
earlier in the file, so a `replace(..., 1)` mutated the ROSTER and left the
entity row alone. The mutant was aimed at a copy of the line it named. And the
audit then reported a hole that **did not reproduce**: applying the corrected
mutant by hand caught it, and a clean re-run agreed at 7 of 7. A hole that does
not reproduce is its own warning -- it means the harness's state at that moment
was not what I believed it to be -- and it is recorded rather than smoothed
over.

**One test outside this task went red, and it was right to.**
`test_the_room_writer_no_longer_erases_a_name_it_did_not_write` drives
`entity_rows` through a deliberately minimal `SimpleNamespace` stand-in for
`RoomStage`, and B.2 gave the method a dependency the stand-in did not answer
for. The stand-in grew a `_head_pose` returning `(None, None)` -- the no-pose
path, which is most runs -- rather than the method growing a guard: a fake that
cannot answer for what the real class needs is a fake that has stopped standing
in for it. The test's own subject, the `label` column, is untouched and must not
start depending on a head pose to say what it says.

## B.3: the mint guard, built on Ryan's word — and what 53 fixtures said

**Ryan, 2026-09-28: "Yes."** A pid is minted only for a track at
`unknown_stable` or `known` — seen to move, or recognised.

`Observation.may_mint` carries the fact across the module boundary, set in
`PeopleModel.tick` through `people.may_mint_for(status)`. Section 5's rule lets
only a vector and a little metadata cross, and motion is a property of the bbox
over time, which is the tracker's; so the fact travels as a boolean, the same
shape and for the same reason as task 36 H.2's `identity_pid`. The ledger never
reads `motion_validated`, and the rule test that forbids it still passes.

**The field is keyword-only with NO default.** A default would decide the
robot's behaviour for every caller that forgot it: `True` silently restores the
phantom mint, `False` silently stops all minting and *reads as the guard
working*. "A default that selects a pipeline is a fixture, not a default." A site
that does not state it is a `TypeError`, and fourteen of them were.

**The guard refuses the MINT, not the clustering.** The cluster keeps
accumulating, so the tick a track first moves mints off evidence already
gathered — which is what keeps the cost 2.571 s and not 2.571 s plus five more
frames.

**`mint_withheld`** publishes inside `describe()`'s counters beside B.0.1's: a
real person appears there for a tick or two, a picture on the wall for its whole
life. A guard nobody can see firing is a guard nobody can price afterwards.

### The price Ryan was quoted, now measured on the built guard

A.2 priced the rule with none of it written, by measuring the two moments it
would sit between. The guard now measures itself:

| | predicted (A.2) | measured (B.3) |
| --- | --- | --- |
| a picture on the wall | never minted | **never minted** |
| a person moving slowly, minted at | 3.143 s | **3.142 s** |
| the delay that costs | 2.571 s | **2.57 s** |
| either case, enters the room at | 0.571 s | **0.571 s** |

**Presence does not move**, and the test that says so had to be inverted to keep
saying it: it required `entered_at == minted_at`, which held only because both
were 0.571 s before the guard existed. It now requires entry to be the SAME
number across a photograph and a person while the mint differs completely, which
is the stronger form of "presence does not depend on the ledger".

### Every person fixture in the tree stood like a photograph

53 tests failed on the first run of the guard. **14** were the `TypeError` above.
The other **39 all meant "a person" and held one bbox for a whole visit** —
because nothing before this cared whether a face moved. That is the finding, not
the breakage, and it is exactly the cost Ryan's own entry accepted: "a person who
never moves four pixels over a whole visit would be counted present but never get
an id."

Each rig now has two helpers named for what they produce — `moving_face` (a few
px a tick, past `MIN_BBOX_MOTION_PX` inside the mint window) and `still_face` —
so a reader sees which a test has without knowing a default, and the drivers take
a per-tick factory instead of re-showing one `Face` object. `tests/rules/
churn_sequences.py`'s `_dwell` moves too, and the **A.2 sweep boundaries survived
it**: the occlusion split, the 0.43 drift bar and the pan blind band all read
exactly as before, so those measurements never depended on the face being still.

Four tests had their truth change, and each now asserts the new one with the old
named as history: eight frames of a wall picture no longer mint; a mint row can
never read `status: identifying` again (the field that priced the guard now
proves it); `person.enter` is keyed `tr:` for a face not yet minted; and a
motionless face is admitted, present, and never identified.

### Three consequences worth knowing before the publish

**1. A provisional token was becoming a pid.** `track.pid = token` was
unconditional, and `assign_tick` answers with the cluster's provisional id when
it does not mint. Before the guard, admission and the mint coincided, so anything
reading `track.pid` saw a real pid; the guard broke that invariant and
`entity_key` published `anon:<provisional_id>` — a phantom wearing an anonymous
person's key with no ledger row behind it. Caught by the first fixture to run.
`track.pid` is now set only when the ledger has one, which also keeps every
event's `pid` field honest.

**2. The `tr:` rung is now universal.** Every person enters as `tr:<track>` and
is rekeyed to `anon:<pid>` on moving — the third rung of rules 5's ladder, which
Part A measured as rare (86 episodes). So a visit's RAW key count rises by one
almost everywhere.

**3. Which changes how Ryan's acceptance metric must be read.**
`tools/churn_metric.py` reports raw keys per visit AND residual components after
joining `was_key` edges (`:139-140`), and `person.key_migrated` carries that edge
— checked. **So the residual column is comparable with the pre-decision baseline
in section 16 and the raw column is not.** A reader comparing raw keys after this
publish against the baseline filed before it would see a churn explosion that is
entirely the new rung.

## B.4: the hold, on Ryan's word — and the window he was right to worry about

**Ryan, 2026-09-28: "Yes, hold face evidence longer, but there is a tension with
responsive action when somebody who was not present approaches the robot."**

The ruling landed as **two** constants, because the entry he answered had bundled
them and his sentence is precisely the seam:

| constant | was | now | why |
| --- | --- | --- | --- |
| `PROV_TTL_S` | 10.0 | **300.0** | the hold. A face's evidence outlives a five-minute absence. |
| `ANON_HYSTERESIS_WINDOW_S` | 1.5 | **1.5 (unchanged)** | the lenient bar's exposure. Lengthening it is what he was worried about, and the table below prices it. |

### The look-alike table, which SET the window rather than checking it

`churn_sequences.stranger_joined` / `stranger_table` drive a departure and then a
*different* face at cos 0.43 to 0.47 — inside the lenient band, below `ANON_THETA`
0.48 — arriving `away_s` later. JOIN means the stranger inherited the departed
person's pid: not minted, not greeted, no arrival wake. That is the
responsiveness in Ryan's tension, measured.

```
win\away    0.5    1.0    5.0   30.0  120.0  290.0
   1.5     JOIN   JOIN      .      .      .      .
  10.0     JOIN   JOIN   JOIN      .      .      .
  30.0     JOIN   JOIN   JOIN      .      .      .
  60.0     JOIN   JOIN   JOIN   JOIN      .      .
 300.0     JOIN   JOIN   JOIN   JOIN   JOIN   JOIN
```

Three readings, and the third is the one that decided it:

1. **The window is exactly its own exposure.** A stranger joins iff they arrive
   inside it. Nothing about the hold changes that, which is why the two constants
   could be ruled on separately at all.
2. **At a 300 s window a look-alike arriving 290 s later inherits his pid.** That
   is what "hold face evidence longer" costs if the hold is spent on the lenient
   bar, and it is Ryan's tension made into a number.
3. **The hold alone joins nobody, at any distance.** Outside the window the bar
   is the full 0.48, and 0.43 to 0.47 is below it — driven at all three cosines at
   away 290 s with the hold at 300 s: 2 pids every time. So the half of his
   ruling that buys the return of a real face is **free**, and the half that
   would buy drift tolerance is the half that buys strangers. They are one
   quantity: a symmetric cosine bar cannot tell "my face drifted" from "a
   different face at the same cosine."

**Stated honestly, because the grid says so:** *no* window in the grid is free of
joins once the look-alike can arrive sooner than the window is long — 1.5 s
included (it joins at 0.5 s and 1.0 s). 1.5 s is not clean; it is the **shortest
exposure on offer**, and the only candidate with no join anywhere past its own
length. `longest_clean_window_s` returns 1.5 only for a grid whose arrivals all
exceed it, and `None` for the grid above. A recommendation is reported with the
population it was derived over, like any other.

### What the tests now record

Five tests in `tests/rules/test_person_churn_sequences.py`, both sides of the
boundary driven in each:

- both constants read from the module, so editing either fails a test whose
  docstring carries this reasoning;
- a stranger at 1.0 s joined, at 2.0 s a new person — a test that drove only the
  safe side would pass on a window of any length;
- the 290 s join at a 300 s window: the cost Ryan was offered;
- the hold alone joining nobody at 0.43, 0.45 and 0.47;
- the recommendation read through the deriving function, not typed.

Three existing tests changed meaning under the new "today" and were re-pointed at
what still holds:
`test_eleven_phantoms_two_minutes_apart_produce_no_rows_and_no_banks` (its reason
is `MINT_WINDOW_S` now, not the TTL — eleven phantoms two minutes apart no longer
expire between visits, and still mint nothing);
`test_the_hold_alone_restores_the_rejoin_but_not_the_lowered_bar` (today is the
middle row; `prov_ttl_s=10.0` keeps the old behaviour on the record);
`test_a_longer_evidence_lifetime_holds_a_twenty_second_gap_together` (300 s gives
1 pid across a 20 s gap; 10.0 s swept explicitly for the old 2-pid split).

`tests/rules/` is green: 0 anchored `FAILED`/`ERROR` lines.

## B.5: the durable tombstone the departure wrote, and the two instruments B.3 moved

B.3 went **red on gx10-1** and green here, on rules rather than on code, and the
sequence is worth the section because the second red was hiding behind the first.

### Why my receipt could not see it

`tests/replay/test_perception_gate.py` **skips on gx10-2**: the recordings live in
gx10-1's `~/bench-archive/31` under CLAUDE.md's 5 MB rule. My 6,736 passed / 0
failed and gx10-1's 6,738 passed / 2 failed reconcile exactly — its two tzinfo
tests plus the two replays. **A gate whose population is DATA on one box goes
green on the other by not running**, and unlike task 112 C.7.1's shadow lint
(whose population the repository could define with `git ls-files`) there was
nothing in the repo I could have read. Now a CLAUDE.md rule, and my step lines
carry the skip list by name.

### R2: the rule moved, so the name moved

Both sequences failed R2 on rows born `{'key': 'tr:6c1d52', 'pid': None}`. Task 35
B.1 made the mint the admission floor; **B.3 took admission back off it**. R2 now
reads *a person reaches `entities` on the tracker's evidence and a PID on the
ledger's mint evidence*. Clause (a) split into two refusals rather than being
relaxed, and clause (b) excludes the rung from the birth check — the migration is
accounted one rekey later, which the existing gone/appeared arithmetic already
read. Seen red first; the must-fails kept: pid-less **off** the rung fails, a `tr:`
key **carrying** a pid fails, born-unminted fails. gx10-1 then ran both
recordings: **R2 passes on the real data**, and the both-keys-on-one-tick shape I
warned about did not arise.

### R5: a key can stop being sighted by REKEY, which is not absence

With R2 passing, `34-c3-enter-dwell-leave` failed R5:

    absent longer than 42.0 s and never forgotten: [('tr:83ec56', 122.126)]

while R4 passed with one dwell wake for pid `139e06`. **The same human, both of
their keys, one accused of never going home.** R5 asks whether every key that
stopped being sighted emitted a `person.leave`; a rung key stops being sighted
because it was *migrated*. Reproduced here from constructed rows — `[('tr:t1',
49.0)]`, the same shape — and carved out as narrowly as the fact: **only a `tr:`
key, and only on a tick where another key appeared to take its place.** A rung key
that vanishes with nothing replacing it is still the forget fault, and B.3 makes
*that* the common case, so "ignore `tr:` keys" would delete the assertion exactly
where it now matters most. Both halves are driven.

### And R5 was right about something else, which is the real finding

gx10-1 read the live table at 2026-09-28T06:58:21Z, **pre-B.3, so this is the
BEFORE number**:

| | |
| --- | --- |
| rows `WHERE key LIKE 'tr:%'` | **90**, all live |
| ever given a pid / named / merged / retired | **0 / 0 / 0 / 0** |
| span | 2026-09-12 to 2026-09-28T04:49:24.900Z, ~1–2 a day |

`room.py:1012-1017` refuses to persist such a row and says why: "`entities` is the
durable WHO table; a track id is not a who… it is a tombstone the minute it is
written, and `entities` cannot delete one." **Zero of ninety were ever matched,
merged, named or retired — the comment is not a caution, it is a measured property
of every such row this store has ever held.**

**So how do 90 exist?** `_write_entities` merges `entity_rows()` — guarded — with
`_departed_rows()` — **not guarded**. `_departed_rows` builds one row per
`person.leave` from `self._entity_rows.get(event.key) or fallback`, and for a rung
key there is no entry *because the guard skipped it*, so the fallback mints the
very row the guard exists to prevent. **One guard on the live path, none on the
departure — and the departure is the one that lasts.** The guard held for every
live tick of a visit and gave way on the last one.

**Pre-existing, and B.3 multiplies rather than causes it.** The mint guard refuses
a face that has not moved, and a picture on a wall or a face in profile is exactly
the track that now lives and dies on the rung.

The fix applies the live guard to the departure: a departure with no durable row,
no identity and no pid is dropped, counted as `rung_departures_dropped` so B.3's
effect on it can be priced the way `mint_withheld` is. A rung row that **already**
exists is still closed at `ABSENT_CONFIDENCE` — nothing here can unwrite the 90,
and leaving them at their last live confidence would say "present" for ever.
**The 90 existing rows are not deleted**: not this task's call, and not data this
session created.

Three tests, the first seen red (`a departure minted the durable 'tr:' row the
live path refuses: ['tr:6c1d52']`); the other two are guards that passed on
arrival and are named as guards, not as reds — a departure carrying a pid or a
name still closes its row, and an existing rung row still closes.

`make lint` clean; `make test` **6747 passed**, 25 skipped, 1 xfailed.

## B.6: `swallowed_exception`, perception's half — and the 28 handlers nobody can see

The counterpart of gx10-1's gateway row (`brain/app.py`'s `_record_swallow`,
2d62f8f2). **One design, two processes**: same event name, same seven-key arity,
`source` telling them apart, so one predicate finds every swallowed exception in
the robot.

### The census, built from the AST because grep cannot see a `raise`

"Every `except Exception` that swallows" is a claim about what a handler *does*.
A text match cannot tell a handler that swallows from one that re-raises three
lines down, so the census parses each handler and classifies it by its body.

| | |
| --- | --- |
| `except Exception` handlers in `perception/` | **79** |
| re-raise — nothing swallowed | 5 |
| **swallow** | **74** |
| …silent (no log call at all) | **25** |
| …debug (which the deployed unit does not emit) | 3 |
| …warning | 36 |
| …exception | 10 |

**28 of 74 swallow with nothing reaching the deployed log.** That is the tzinfo
shape: a failure invisible until somebody reconstructs it from the absence of a
row.

### The criterion, stated before the pick

A handler gets a row when it (a) swallows, (b) protects a tick or a stage rather
than a tool or a probe, and (c) is invisible in the deployed log. The load-bearing
clause is the one that is easy to skip: **it must DECIDE**, not return a value the
caller can see.

### The seven instrumented, and what each decides

| site | it decides |
| --- | --- |
| `gist.busy.runs` | BUSY on an unreadable `runs` — the gist stage stops, and from outside that is a quiet room |
| `gist.busy.state` | BUSY on an unreadable `state` — separate site, because the two reads are different facts |
| `gist.speech_busy` | BUSY on a raising probe — the stage yields |
| `gist.room_active` | `True` on a raising snapshot — keep running, the safe direction, silently |
| `ingest_head.idle.runs` | "not assumed idle" — a store raising for an hour looks like a robot busy for an hour |
| `ingest_head.idle.turns` | the same, one table along |
| `ingest_head.fetch` | drops the frame and returns ERROR — the counter says a fetch failed, not what with |

**It was eight until the criterion was applied strictly.** `room.frame_luma` met
(a) and (c) and failed (b): its own docstring says "lighting is a class, never a
gate", and it returns `None`, a value the caller sees. Dropped rather than kept to
make the set a round eight.

### The 21 not chosen, ranked, so the next pass does not re-census

**Above the cut on merit, and excluded only by this pass's size:**

- **`sev._speech_busy` (sev.py:3080)** — returns `(True, 'probe_error', …)`,
  silent, and *decides*. The exact twin of `gist.speech_busy`, which is
  instrumented. **This is the first site of the next pass**, and it is not here
  because it failed the criterion but because seven was the size of this change.

**Returns a named verdict the caller propagates** — `gist.speaking_verdict`
(`SPEAKING_SCHEMA_UNKNOWN`), `sev._verdict` (`PAUSE_UNPARSEABLE`),
`sev._presence` ×2 (`PRESENCE_UNREADABLE`), `sev._actor` (`source: unreadable`),
`speech_onset._verdict` (`NOT_BUSY_UNPARSEABLE`).

> **CORRECTED IN B.7, and the correction is the interesting part.** Traced, what
> those verdicts really do is feed a **published counter** — `PAUSE_UNPARSEABLE`
> into `read_errors` (`sev.py:867`) and `c.pause_errors` (`:2721`),
> `NOT_BUSY_UNPARSEABLE` into `read_errors`, published by `describe()`
> (`speech_onset.py:304`). **That was never a reason to exclude them, because the
> sites B.6 instrumented have counters too**: `gist.busy` increments
> `read_errors` and `gist.speech_busy` increments `c.yield_errors`. So one
> property excluded two handlers while two others were instrumented with it.
>
> The distinction actually being relied on — and the one gx10-1's gateway row
> rests on — is that **a counter says A READ FAILED and the row says WHICH
> exception, with what identity, how long after start**. A counter cannot tell a
> store socket that vanished from a schema that changed. `sev._verdict` and
> `speech_onset._verdict` are instrumented in B.7 on that reading; the rest of
> this group stays out on the clause below.

**Returns a value the caller can see:** `faces_stage.tile_sharpness`,
`faces_stage._tile`, `frame_snapshot.__call__`, `mint_crops.face_box`,
`people.face_brightness`, `sev._pose_px`, `room.frame_luma`.

**Already has its own instrument:** `body_pose.poll` (sets `errors` and
`last_error`, both published by `describe()`), `gaze._send` (`ok=False` to its
caller).

**Protects a tool, a probe or a build, not a tick or a stage:**
`ingest_head.probe_decoders`, `onnx_runtimes.build_runner`, `ingest_head._drop`
(`pass`, housekeeping), `gaze_roundtrip` (module-level, a bench helper),
`tick._store_snapshot`.

### The design, and the two places it differs from the gateway's

**The recorder is injected, never a module singleton.** Four of the seven
handlers live in objects holding no store (`gist.SpeechProbe` has a query
callable and nothing else), so it arrives as a constructor argument defaulting to
a no-op. A process-wide recorder would have been fewer lines and needed a fixture
in every test file that touches perception — the singleton fault
`test_playback_gates.py` already paid for.

**The event name is one name in two files, by contract.** `perception` may not
import `brain`. So it is written twice, with `tests/rules/test_row_keys.py`'s
automatic mirror holding the copies equal — and that mirror is what *found* the
seam: adding perception's half turned **14 names red**, of which the five that
stayed green (`SWALLOWED_EXCEPTION_EVENT`, `SWALLOWED_SITE`, `SWALLOWED_EXC_TYPE`,
`SWALLOWED_EXC_SHA8`, `SWALLOWED_SINCE_START_S`) are exactly the ones that must be
shared. The 14 are excused by name with the reason each diverges, and a new test
asserts the five are *not* excused, so the exclusion cannot quietly grow to cover
the event name and leave the halves unfindable by one query.

`stage` sits where the gateway has `session_id`: same arity, one field whose
meaning is per-process, because a tick has stages where a turn has sessions.

### Seen to fail, rather than assumed

The instrumentation was written before the tests, so the tests were **driven
against a mutant** rather than claimed red: removing the single
`self._swallowed(SWALLOWED_SITE_GIST_RUNS_BUSY, exc)` line gives

    assert [] == ['gist.busy.runs']

and **only that test fails** — so each test is pinned to its own site and does not
pass on a neighbour's row. The `.pyc` was dropped and the mtime pushed forward
before the run, per task 112 C.6.

Two floors are driven rather than argued: the recorder called with a sink that
raises **does not raise into the handler it guards** (it is called from inside an
`except` whose contract is that the caller never sees the failure) and logs at
ERROR, the level the publish step line's first-minute count reads; and a store
that refuses every insert **costs exactly one extra attempt**, counted, because
the recorder's own handler logs and does nothing else.

### Receipt

`make lint` clean (482 tracked files); `make test` **6787 passed**, 25 skipped,
1 xfailed. Staged for the next perception restart, not a restart of its own.

## B.7: the three B.6 left out, and why two of them should not have been

### `sev.speech_busy` — named above the cut, and now in

B.6's ranked list said it was excluded by that change's **size** and not by the
criterion: it returns `(True, 'probe_error', …)`, is silent, and decides — SEV
yields. It is the exact twin of `gist.speech_busy`, which B.6 instrumented.

### `sev.pause_verdict` and `speech_onset.verdict` — the reason that did not survive

Both were excluded in B.6 for "returning a named verdict the caller propagates".
On a re-read that is not what disqualifies them, and nothing does: they feed
published counters, and **so do the handlers B.6 instrumented**. The correction is
recorded in B.6's list above rather than quietly fixed here.

Both **decide in the direction that keeps work happening** — a torn pause file
reads NOT PAUSED so SEV keeps running, a torn onset file reads NOT BUSY so the
consumer proceeds. That is the direction nobody notices, which is exactly the
tzinfo shape: the robot carries on, and the only sign is a counter that says a
read failed without saying what failed or when.

### Still out, on the criterion's real clause

`sev._presence` ×2, `sev._actor` and `sev._pose_px` hand the **caller** a value —
`(None, PRESENCE_UNREADABLE)`, a dict saying `source: unreadable`, `None` — and
let it decide. They do not decide themselves. Checked rather than carried over.

### The census counts its own instrument

Re-run after B.6 landed: **80 handlers, 75 swallow**, up one from 79/74, with a
new entry at log level `error` — `SwallowRecorder.__call__`'s own guard. That is
correct and worth stating: the recorder's handler *is* an `except Exception` that
swallows, deliberately, because it is called from inside handlers whose contract
is that the caller never sees a failure. It logs at ERROR, the level the publish
step line's first-minute count reads, which is why it is the only entry at that
level. The silent count is unchanged at 25 — the instrumented handlers were
already silent and still are, because a row is not a log line.

### Seen to fail

All three driven against mutants, each caught by its own site and nothing else:

    assert [] == ['sev.speech_busy']
    assert [] == ['sev.pause_verdict']
    assert [] == ['speech_onset.verdict']

`.pyc` dropped and mtimes pushed forward first (task 112 C.6), files restored and
re-run green afterwards.

Ten sites now, all declared as constants — a slug exists as a constant or not at
all, because the row's whole value is that a reader can group by `site`, and a
literal at a call site is how two spellings of one handler reach a census.

## B.8: the replay gate asserts its stderr is the known-healthy string

The instrument came out of gx10-1's SIGSEGV diagnosis rather than out of anyone
designing it, which is the kind that gets used once and forgotten.

### What it replaces

The gate's failure message was `run.stderr[-3000:]` — a truncated tail that
**looks identical on healthy and unhealthy runs**, because the healthy stderr of
this replay is 826 bytes of nvjpeg2k/nvtiff loader noise and the tail shows
exactly that. On 2026-09-28 the real line sat outside the window; the exit code
(139, neither the rule failure's 1 nor the overlay guard's 2) was the only
discriminator, and establishing that cost an hour.

### Why a length and a sha beat a pattern list

gx10-1's full-stderr captures from **passing** replays — six of them, two
sequences on three occasions — were **byte-for-byte identical at 826 bytes**. So the healthy
stderr is a *fixed string*, and anything else is novel **by construction**: no
pattern to maintain, and no new failure mode hiding because nobody thought to
grep for it. It also catches a line that **stops** appearing, which no grep for
known-bad ever would.

The sha is not decoration. Length alone would pass a substituted line of equal
length — driven, and the mutant that drops the sha is caught by exactly the test
written for it and nothing else.

### The baseline carries its provenance

    HEALTHY_STDERR_BYTES = 826
    HEALTHY_STDERR_SHA16 = "763a40a4588f6103"
      nvidia-nvimgcodec-cu13==0.9.0.20   opencv-python-headless==5.0.0.93
      tensorrt==11.3.0.99                cuda-python==13.4.1
      driver 580.173.02                  kernel 6.17.0-1032-nvidia
      measured on gx10-1, 2026-09-28

Without those lines it is a magic number that costs somebody an hour on the day a
version bump legitimately changes it. **The failure message says so at the moment
it fires** — "if the decoder or driver changed this is a deliberate re-baseline,
not a fault" — because a gate that always fails trains the push past it.

### Two honest limits

**The baseline's CONTENT is not committed**, and the reason it is being deferred
is worth more than the file. gx10-1 committed it locally at `61e022b1` and is not
pushing it, because **on that box THE PULL IS THE PUBLISH**: both units run
`uv run` from the working tree under `Restart=on-failure`, and origin now carries
B.7's perception code — so the moment it rebases, an unattended crash would
republish code its box has not receipted, and it would sit that way overnight.
Planning ruled it holds at `cfcf9ca1` for exactly that reason.

So the gate prints the observed stderr **whole** rather than diffing — at this
size the same information — and the diff path is built and tested against a
fixture, turning on when those bytes ride the next pull-receipt-restart. Nothing
is lost by waiting, and the sequencing is the point: **the gate is confirmed
correct now; the diff is an improvement that costs nothing to defer.**

**This gate cannot run on gx10-2**, which is why the logic is tested separately
with a baseline of its own: no recordings, and `nvidia.nvimgcodec` is not
installed. A green here says the verdict function is right and says **nothing**
about the constant. This is the fourth appearance today of a gate whose
population lives on one box.

> **DISCHARGED the same evening. The constant is measured, not transcribed.**
> gx10-1 drove it on the box that can produce the string:
>
> | | |
> | --- | --- |
> | healthy captures checked | **6** — both sequences, three occasions, including the standalone re-run of the sequence that SIGSEGV'd |
> | agreement | **6 of 6 on length AND hash**: 826 bytes, sha16 `763a40a4588f6103` |
> | healthy drive | verdict EMPTY, passes |
> | planted drive | caught — `826 -> 885 bytes, sha16 763a40a4588f6103 -> bf6bf503ba4b1123`, with the re-baseline sentence and the whole stderr printed |
>
> It was five captures when the baseline was quoted to me and six when counted;
> the extra one was forgotten from the B.3 diagnosis and only strengthens it.
>
> **And it drove my code without pulling it** — `git show origin/main:...` into
> its scratchpad, the function exec'd there — so the drive was against real bytes
> and cost its live tree nothing. That is the right shape for testing another
> box's code on a box that must not publish it yet.

### Seven tests, and the one that matters most

The planted line goes at the **front** of the string, where a tail would never
have shown it — which is exactly where the real one sat. Also driven: a removed
line, a same-length substitution, the observed capture written to a file for
whoever looks afterwards, the diff path under a fixture baseline, and the
re-baseline sentence in the message.

`make lint` clean (484 tracked files); `make test` **6798 passed**, 25 skipped,
1 xfailed.

## E.8: "Last seen" — and a premise refuted by a test that predates it

**Ryan, 2026-09-28, asked what `[LOOK:]` should mean: "Last seen."**

### The brief's premise had no measurement behind it

E.8 was written as "the look tool aims at where the object was last seen
**instead of failing when it has not been seen in 60 s**". It does not fail, and
never has. Three lines of the route say so:

| | |
| --- | --- |
| `perception_views.py:1595` | `matches = fresh or matches` — a class whose every instance has decayed still answers |
| `_located_objects` callers | **zero** pass `forget_th`, so the 0.10 threshold filters nothing on this path |
| `perception_views.py:1361-1369` | `bearing_conf` is the **undecayed** confidence, deliberately, "so the Pi's 0.25 floor does not refuse every memory answer" |

And the behaviour is not merely implied by the code, it is **asserted by a
passing test that predates the report claiming it was broken**:

> `tests/contract/test_console_perception_views.py::`
> `test_when_every_instance_has_decayed_the_durable_row_still_answers`

which has held since task 36 C.2 and reads, in its own docstring, "a class whose
every instance the model would have forgotten still answers from the table --
what a `[LOOK:desk]` an hour later has to work from -- with `located` false
saying, in the document, that this is memory and not sight". It pins
`bearing_conf` at 0.775, the stored number. Run on 2026-09-28: 1 passed.

**The ~54 s figure was a worker report relayed into the handoff and then read as
a measurement.** The planning session confirms no query underlies it: "the 60 s
premise came from a worker report relayed into the handoff, not from a query I
hold". This is C.16's stale-claim family arriving through the channel treated as
authoritative — the same shape as the `person.arrive` census fault, except the
refutation was sitting in the test suite the whole time. **The check is the one
the repo already has: before a brief says a path fails, the test named after
that path is run.**

Two more things the read found, both of which shrink E.8:

- **`last_bearing_age_s` is already served on every answer** the route can give,
  so "the age in the tool's reply" needed no change.
- **There is no LLM-facing look tool at all.** `tools/registry.py` has none, and
  `tools/camera.py`'s "look" is the *describe* ("look closely at this"), not an
  aim. The aiming path is the `[LOOK:<ref>]` tag in the reply text, resolved by
  `brain/body/look.py`. So "the tool's reply" has no referent, and the one
  surface actually missing the age was the log line.

### What E.8 therefore is: the age said, and the age capped

**`LOOK_MAX_AGE_S = 3600.0`, in `look.py`, not in `object_bearing`.** The route
is a *second consumer's* surface — the Pi's parser reads it and task 111 D.1/D.6
say its `yaw_deg` frame is not ours to move — and it already reports both the
age and `located`. Capping there would change the Pi's behaviour to fix the
brain's. The aim is the brain's decision, so the cap is where the aim is.

**The number is the repository's, not a chosen one.** Task 34's decision, quoted
in the route and asserted by the test above, is *"what a `[LOOK:desk]` an hour
later has to work from"*. That is the only age this repo has ever written down as
one a look must still satisfy, so it bounds the cap **from below**: any cap under
an hour silently reverses a decision a green test holds. An hour is the smallest
cap that breaks no promise already made — which is why it is the number, rather
than a round figure that felt right. The constant's own comment records that it
is **not measured** against Ryan's room (nothing here has read how long his
furniture stays put, and this box does not read the live store) and that he can
move it.

**The refusal is loud.** It does not fall through to "resolved to nothing",
because that line is indistinguishable from a ref the route cannot answer at
all, and "your desk is too old" and "I have never seen a desk" are different
sentences. The log carries the age and the cap:

```
look_at: 'desk' resolved at 32.7 deg in head_camera but it was last seen
7200.0 s ago, past the 3600.0 s cap; no frame sent
```

and the success line now carries the age and `located` beside the frame:

```
look_at: 'desk' -> 32.7 deg in head_camera (last seen 600.0 s ago,
located False, head None, pose age None)
```

A row with **no** stamp cannot be aged and keeps the benefit of the doubt, which
is the rule `_persistence_now` already applies to an unstamped row
(`perception_views.py:1315-1316`); a second spelling of that judgement here is
the thing that would be worth arguing with.

### Seven tests, five of them seen red for their own reason

Run with the constant and the `now` seam in but the cap NOT implemented, so each
red is a statement about behaviour rather than a collection error:

| test | the red it was seen to give |
| --- | --- |
| a ten-minute-old object still aims, age on the line | `the age is not on the LOOK line: look_at: 'desk' -> 32.7 deg in head_camera (head None, pose age None)` |
| an object 2 h old is not aimed at | `assert {'type': 'look_at', ...} is None` — **the premise inverted: it aimed** |
| the refusal says the age and the cap | the line said neither |
| both sides of the boundary | `one second past, it does not` |
| a fresh object's age is on the line | `assert '0.0' in "look_at: 'shelf' -> 37.8 deg in head_camera (...)"` |

Two could not be driven red and are named as weaker rather than counted:
`test_the_cap_is_an_hour_because_task_34_wrote_an_hour` is a regression guard on
the constant's value and task 34's promise, both of which hold trivially before
the cap exists; and the 200-row test below passed on the first run, which is the
finding rather than a gap.

### The 200-row candidate cap: a bound proved to exist, not claimed to bite

`_located_objects` reads `entities` with `order="last_seen desc"` and
`limit=OBJECT_CAP` (200), so an object leaves the candidate list once 200
**distinct** objects have been seen more recently — whatever its age and whatever
`LOOK_MAX_AGE_S` says. This was the leading candidate for the 60 s story, and
driving it deterministically (201 fresher objects, the desk aimed at before and
`None` after) shows the bound is real in code.

**I CALLED IT "WEAKER THAN IT LOOKS" AND THE LIVE TABLE REFUTES ME.** I reasoned
that perception *updates* `last_seen` on an existing row rather than inserting one
per sighting, so a room with a handful of objects would never fill 200 slots. That
was a guess about a writer I had not read, offered in the same section that
criticises a relayed guess — and gx10-1's read-only query (2026-09-28T06:07:04Z,
its own `date -u`) says otherwise:

    n 200, min age 0.0 s, max age 4,966.6 s, mean 3,270.4 s
    p25 2,881.6  median 3,254.9  p75 4,800.3  p95 4,929.3   (seconds)
    oldest last_seen 2026-09-28T04:44:17.625Z, newest 06:07:04.257Z
    distinct labels among those 200: 18
    the whole table: 30,619 object rows against 881 person rows

**The newest 200 object rows span 82.8 minutes, and they are EIGHTEEN distinct
labels.** The same small set of objects takes new entity rows over and over, at
roughly 2.4 rows a minute. So the bound is not academic: it bites, today, at about
83 minutes.

**Which makes the two bounds neighbours, and that is the finding.** The age cap is
3,600 s; the row cap's horizon is ~4,970 s. The cap fires first, so it is the
binding constraint and `LOOK_MAX_AGE_S` means what it says — **but only by 38 %,
and the row cap is not a constant.** Its horizon is 200 ÷ (rows per minute):

| object rows per minute | the row cap's horizon | which bound decides |
| --- | --- | --- |
| 2.4 (measured today) | ~83 min | the age cap, at 60 min |
| 3.3 | ~60 min | **they cross** |
| 5.0 | ~40 min | **the row cap, silently, under the stated hour** |

So task 34's hour — the whole reason `LOOK_MAX_AGE_S` is 3,600 s — is honoured
only while the detector's row-churn stays under about 3.3 rows a minute. Past
that, `[LOOK:desk]` starts failing at a horizon nobody chose and no constant
records, and it would look exactly like the 60 s story this section opened by
refuting. **`OBJECT_CAP` is a cap on ROWS standing in for a cap on TIME**, which
is the "prose qualifier is not a check" family: the hour is asserted in a constant
and enforced by an unrelated row count.

Not fixed here, and named rather than quietly carried: the repair is for
`_located_objects` to bound by AGE (a `last_seen >=` cutoff) as well as by rows,
so the row limit stops being a time horizon. That touches the route the Pi reads,
so it is a decision with a second consumer and not an E.8 edit.

Two caveats gx10-1 attached, kept because they bound the reading: the query ran on
a box whose perception unit is **still on pre-B.3 code**, so this is the old
behaviour's churn; and retired and merged rows were filtered out, which is a
choice — "newest 200 rows" reads differently if a retired row can be one of them,
and `_located_objects` does skip merged rows, *after* the limit, so the effective
candidate count is smaller than 200 rather than larger.

Why 30,619 rows exist for 18 labels is not answered here and nobody has looked.

### What the cap does NOT do, named

A cap refusal lands in `LookAtTap.unresolved` beside a `bearing_conf` floor
refusal. The **log** distinguishes them; the **counters** do not. Separating them
would mean `look_at_for` returning a reason rather than `None | frame`, which is
a wider change than this item, and the floor has lived without one since task 38.
Recorded as a known limit rather than built unasked — if the cap's rate ever
needs pricing the way B.3's `mint_withheld` is priced, that is the change to make.

### The fixture that armed, which is C.10's trap firing for real

The moment the cap read an age, **eight tests with nothing to do with ages went
red at once**. `tests/rules/test_body_look_at.py` carried
`NOW = "2026-09-12T21:22:48.784Z"` — the stamp those rows really had when they
were transcribed off a read-only copy — and it was harmless for sixteen days
because nothing in the file read an age. The cap is the reader that armed it.

This is exactly task 112 C.10's rule paying out, from the other direction: there,
a hard-coded stamp crossed a TTL on the calendar; here, a *new reader* turned a
dormant literal into a sixteen-day-old row. `NOW` is now derived —
`NOW_T = time.time()`, `NOW = pv._iso(NOW_T)` — with the interval stated (zero:
these are the rows the robot is looking at now) and `_restamp(store, key,
age_s=..., now=...)` for a test that wants a row older. **A stamp an expiry, a
window or a cap reads is derived from `now` minus a stated interval**, and the
instrument that finds the rest of them is `make test-clock`, not a grep.

### Receipt

`make lint` clean (481 tracked files). `make test` **6743 passed**, 25 skipped,
1 xfailed — 6736 before E.8, so the seven new tests are the whole difference and
nothing else moved.

## E.9: the look horizon is ONE constant, and the fixture trap fired a third time

Planning ruled this after I routed the finding rather than taking it: the horizon
must be one named constant, "never the emergent property of two numbers in two
files".

### What it was

| | |
| --- | --- |
| `look.py`'s age cap | 3,600 s — stated, brain-side only |
| `OBJECT_CAP` 200 rows | a horizon **only when divided by row churn** |
| gx10-1's live measurement | newest 200 object rows span **82.8 min**, 18 labels, ~2.4 rows/min, 30,619 object rows |

So the row cap's horizon was ~4,970 s against a 3,600 s age cap: the age cap
decided, **by 38 %**, and only for the brain. The Pi, which reads the same route,
had a horizon of ~83 minutes that drifted with the detector's churn and that no
constant recorded. At 3.3 rows/min they cross.

### What it is

`OBJECT_MAX_AGE_S = 3600.0` in `perception_views.py`, **the single definition**.
`look.py` no longer carries its own copy — `LOOK_MAX_AGE_S` is gone and
`max_age_s=None` means "the route's constant", read through the lazy import that
module already uses, so a second spelling cannot drift from it.

**The bound is a SQL predicate, before `LIMIT`.** `store.query`'s `where` takes a
one-entry operator dict (`store.py:361`), so the age filter is in the statement.
This is the whole reason it works: **a filter applied in Python after the row
limit would fix nothing, because the truncation is what loses the row.** Anyone
who simplifies it into a comprehension re-opens the defect, and the code says so.

`OBJECT_BEARING_ROW_CAP = 2000` replaces the 200 for the bearing query — a
**safety bound, no longer a horizon**: an hour holds ~144 rows at the measured
2.4/min, so the row count cannot bind unless churn passes ~33 rows a minute,
twelve times today's. Kept separate from `OBJECT_CAP`, which is the *display* cap
the room and roster pages take off the top; raising that would change what those
pages show to fix what the look aims at.

### Stated as a REMOVAL, because it is one

Objects between the hour and ~83 minutes **stop being answered**, to the Pi as
well as the brain — on gx10-1's table, roughly the top quartile of the candidate
list (p75 4,800 s, p95 4,929 s). Planning's first ruling said this "only ADDS
answers"; I corrected the sign before building, and it confirmed the removal as
intended and is telling Ryan the robot will stop turning toward things it last saw
over an hour ago. **Nothing about this is additive at today's churn**; the benefit
appears only once the row cap would otherwise have decided.

One consequence named rather than discovered later: an object row with **no**
`last_seen` is now excluded by `>=`, where it previously rode on the benefit of
the doubt `_persistence_now` gives an unstamped row. Every writer of an object row
stamps it, so this should be the empty set — and a row that cannot be aged cannot
be held to an age.

### Two tests seen red, and one that had to be inverted

Red first, each for its own reason: **250 fresher objects pushed a desk seen 50
minutes ago out of the candidate list** (the row count deciding the horizon), and
**the route still answered a 75-minute-old object** (the Pi's horizon).

And `test_the_two_hundred_row_candidate_cap_is_a_bound_on_what_can_be_aimed_at`,
written for E.8 three hours earlier, **asserted the defect**. Its premise is now
repaired, so it is kept *inverted* rather than deleted — the same drive, the
opposite answer — so the change of meaning sits where the old claim was.

### The E.8 diagnostic the fix nearly took away

With the bound at the route, `object_bearing` refused before `look.py` could see
the age, so E.8's loud refusal silently became "resolved to nothing" — exactly the
"your desk is too old" vs "I have never seen a desk" distinction E.8 exists to
make. Caught by E.8's own test going red. `look.py` now asks the route **not** to
apply the bound (`max_age_s=None`) and applies the route's constant itself, so it
can still say the age and the cap. One constant, both diagnostics.

### The fixture trap, a third time in one session

The moment the route read an age, **seven contract tests with nothing to do with
ages went red**: they drive the route over HTTP, which takes the real clock, and
`tests/contract/test_console_perception_views.py` was anchored on the literal
`SEED_TS = "2026-09-12T21:22:48.784Z"` — sixteen days old.

That is C.10's rule paying out for the third time today, after the mood series and
`test_body_look_at.py`'s `NOW`, and each time the mechanism was the same: **a new
reader turns a dormant literal into a stale row.** The anchor is now
`SEED_EPOCH = time.time() - 600.0`, with `_OFFSETS` naming each stamp's distance
from it, so the **transcription is preserved where it carries meaning** — the
field shapes and the intervals between stamps are exactly as read off the live
store; only the anchor moves, so the rows are "the same visit, ending a few
minutes ago" instead of "the same visit, in September".

**A near miss inside this one**, worth more than the fix: my own REMOVAL test
passed on the first run, and for a moment it could have passed because the query
returned *nothing at all* rather than because the bound worked — a convincing
zero. It is discriminating only because the crossing test beside it requires a
NON-empty result from the same query. I checked the `where` clause directly
against a seeded row before believing either.

`make lint` clean; `make test` **6750 passed**, 25 skipped, 1 xfailed.

## 15. gx10-2's two A.3 lines, and the mechanism behind the 0.43 (2026-09-26)

Both arrived from gx10-2's A.2 harness against the real module. Recorded with
what this box read, and the second one is sharper than it came.

### 15a. A spatial fork does not mint, so class A's 164 are the DRIFT path

gx10-2's harness: **two tracks on one person produce one pid**, not two, unless the
embedder disagrees about the faces. So a spatial fork is not the mechanism behind
class A — the 164 pairs where the ledger's surface was still live when a new key
appeared (§A.3) are the **drift** path: the same face, assigned away from its own
pid because the cosine moved.

That narrows Part B's target. It also means rules 4's concurrent-detection exclusion
(`presence.py:1597-1602`), which §A.3 named as one of two possible causes of class
A's 120 `anon:` successors, is **not** the cause for the ones the harness reproduces;
the match failing is.

### 15b. The drift splits at 0.43, and that is a NAMED CONSTANT, not a sweep artefact

gx10-2 reports the drift splitting at cosine **0.43** rather than at `ANON_THETA`
**0.48**. Read here, that number is in the source with a stated purpose:

    ANON_THETA                 = 0.48                    (persons.py:110)
    ANON_HYSTERESIS_WINDOW_S   = 1.5                     (:127)
    ANON_HYSTERESIS_OFFSET     = 0.05                    (:128)
    the effective bar          persons.py:793
      bar = self.theta - ANON_HYSTERESIS_OFFSET if recent else self.theta
                               = 0.43 when recent, 0.48 when not

`recent` is rules 5's "Hysteresis", carried as an offset, whose reason is quoted in
the file: *"a person matched within `1.5 s` is preferred at `theta - 0.05`, so a
boundary face doesn't flap between assign & mint."*

**AND THE WINDOW IS 1.5 s, NOT THE EVIDENCE'S 10 s. That is the whole of why the
hold and the constant are one lever, and it is more specific than "one lever".**
`PROV_TTL_S` 10.0 is how long the visit's evidence *exists*; `ANON_HYSTERESIS_WINDOW_S`
1.5 is how long the *preferential bar* applies. So a face returning after, say, 3 s
has its evidence alive and still must clear **0.48**, because it is no longer
`recent`. The two numbers govern different things and only the shorter one governs
the bar the drift actually fails.

**The consequence for Ryan's option 2.** §A.3 priced "hold the transient evidence
longer" at 24 / 62 / 84 / 100 pairs for 30 / 60 / 120 / 300 s. Those are
**necessary-condition** counts — the surface existing — and this says the sufficient
condition has a second gate: past 1.5 s the returning face is judged at 0.48, the
bar §A.3 measured 33 of 34 both-banked pairs falling below. **So extending the hold
alone moves the bar not at all**; it makes a face available to a comparison it will
mostly still fail. Either the hysteresis window travels with the hold, or the hold
buys much less than its pair count suggests.

That is a correction to how §A.3's option-2 table should be read, not to its
numbers: the counts stand as ceilings and this names the gate that stands between
the ceiling and the effect. It is also why the honest form of the recommendation is
a **pair** of constants — the hold and the hysteresis window — rather than one, and
why neither is a policy choice about privacy: no additional face is kept on disk by
either.

# Part C (gx10-2): the instruments a decision needs

Neither changes what the robot does. C.1 is how the decision is
judged afterwards; C.2 is how a reader of one person's page is told
why that pid exists. Both are console-and-tools work, so no
perception publish rides on them.

## C.1: the acceptance instrument as a repo tool

`tools/churn_metric.py`, promoted from `bench/111/gx10-1/churn_per_visit.py`,
whose headline was "at GAP_S 30, 201 of 1,187 visits all-time (16.9 %) carry
more than one person key". The arithmetic is that script's; what is new is what
makes a number quotable afterwards.

**Four rules, each one a mistake this project has already made.** The window is
`--days`, **required with no default** -- a default window is a number nobody
chose, and an acceptance read whose span was picked by the tool is not an
acceptance read. The all-time control runs **in the same invocation**, because
a window that moved and a rate that moved look identical if the control was
taken on another day by another command. The store opens `mode=ro`. And **no
name is ever printed**: identities reduce to `id:<n>` and keys to prefix
tallies. `--base-rate` is required for the window's reason, and the report
prints n, both rates and a 95 % interval beside the p, because a p-value with
no n behind it is the kind of number this project keeps finding.

An empty window returns **no value and not a rate of zero** -- the task's own
fault, guarded in the instrument that judges it.

### Two defects the fixtures found

**The tool was ordering by the wrong stamp.** It inherited `ts` -- when the ROW
LANDED -- from the bench script. `at` is when the thing HAPPENED. They agree to
milliseconds in service and do not agree at all under a replay or a backfill,
where every row lands at once, so reading `ts` collapses a replayed day into
one visit. It reads the event's own `at`, with `ts` only as a fallback.

**My fixture built a track the model never admitted.** It set `sightings=20`
and never fed `seen_at` -- and `PeopleModel.admitted` counts DETECTIONS in
`seen_at` (task 35 Part C's presence floor), so the store came back with no
presence rows at all and the tool correctly said "nothing to measure". The
fixture drives the model and writes the events it emits, so a row with the
wrong field names is a row the tool cannot read.

The empty-window case needed a REAL shape rather than a contrived one: the
window is anchored on the newest event, so it is only empty when that event
starts no episode -- and `person.identity_resolved` is exactly that, because
episode-building skips it. A name landing after the person left.

### Three of my own process faults, in one slice

1. **I edited the tree during a running receipt**, writing the tool while the
   union gate ran, and then read that gate's collection failure as being
   caused by it.
2. **That diagnosis was wrong.** The failure was `from tools import
   churn_metric`: `tools/` is not an importable package under `uv run pytest`.
3. **I verified with a different command than the gate uses.** My "collection
   is clean" check ran `.venv/bin/python -m pytest`, which puts the working
   directory on `sys.path` and is the one way that cannot see the fault. The
   point of the check was to predict the gate.

And the repo already had the answer: `tests/test_quiet_gate.py` loads
`tools/quiet_gate.py` **by path** with `importlib`, for exactly this reason. I
invented an import instead of reading the one existing test of a `tools/`
script. It loads by path now, which also loads the file that ships rather than
a copy of it.


## C.2: the person page's mint story

`GET /api/perception/person` answered **nothing** for a minted pid -- `events`
empty and no `minted` key -- because `person.minted` is deliberately out of
`ROOM_EVENT_TYPES` and out of the console's `ROOM_EVENTS`. Checking the route
before writing any rendering is what found that, and the route half was built
first.

**The route.** A `minted` key: `at`, `age_s`, `best_cos`, `best_pid`,
`best_was_live`, `live_pids`, `reason`, `theta`, `status`, `motion_validated`.
Not folded into `story` -- the story is about presence and this is an
instrument. The NEWEST row wins, because a re-mint after a drift writes another
row under the same pid and the newest is the one that explains the pid on
screen. No row gives `null` and a reason in `missing`, in that list's own shape
(strings, not dicts: one dict in a list of names is a second shape to learn).

**The page.** A "Why this pid" card: the refused cosine **beside the bar it was
refused against**, because a score with no bar is not a reading; the gap spelled
out; `none_live` told apart from a near miss in words, since a first arrival
refused nothing; and where the shape matches, the warning *"minted from a track
that never moved and never left `identifying` -- the shape a picture on a wall
has"*, which is Ryan's own case named where a reader is already asking.

Rendered three ways, the third being the discriminating one: an empty store (no
person, so no card), a person who EXISTS with no mint row (the card, zero tiles,
and the route's own sentence about the instrument landing in B.0.2), and a
person with a row (nine tiles and the warning). Zero error divs in all three.

### The shadowing bug, and what a lint can and cannot hold

I wrote `for row in rows:` inside `person()` -- whose own subject is already
`row`, the person's `entities` row, which **every field below it reads**. The
loop rebound it to the last ledger row, so the page would have served a person
whose name, bearing, confidence and source all came from an event.
`test_the_person_page_on_the_fixture_store` went red with `name == None`.

**A filtered diff hid it.** Shadowing is not an added or a removed line; it is
an added line whose NAME collides, and a diff read for "what did I change"
shows nothing wrong. It was found by bisecting source against test with `git
stash`, not by reading.

**And the obvious lint does not catch it.** `PLW2901` (`redefined-loop-name`)
means "the loop variable is overwritten INSIDE the body" -- `line =
line.strip()` -- which is a different fault. Probed directly, with both shapes
in one file, `PLW2901` flags the second and not the first; `PLR1704`, `B020` and
`A001` flag neither. Enabling it is worth doing on its own merits, and it finds
**15 sites** across `brain`, `perception`, `body` and `tests`, but it would
leave this hole open while making the gate look as though it held it.

What holds this shape is a bespoke check, and the repo has the precedent:
`tools/row_keys_lint.py`, run by `make test`. An AST pass for "a `for` target
that rebinds a name already bound in the enclosing function scope" catches
exactly this and nothing else.

---

## 16. C.1's PRE-DECISION BASELINE, run 2026-09-27T00:49:11Z (gx10-1)

`tools/churn_metric.py` (gx10-2's C.1, `e12244d0`), read-only against the live
store, window and base rate both stated as the tool requires. This is the pair for
the seven-days-after read, filed **before** Ryan rules so the after-read cannot be
compared against a number chosen once the answer was known.

    store      /home/ryan/.local/share/hexapod/hexapod.db (read-only)
    rows       3720 presence rows, 2485 episodes
    prefixes   {anon: 810, id: 1589, tr: 86}    identities  id:<1>  (counted, never named)
    window     2026-09-18T18:23:33.256Z .. 2026-09-25T18:23:33.256Z  (7 days, STATED)
    base rate  0.1940 (STATED)

    GAP_S      arm   visits  multi    rate   1 ident  resid  mean  max
      10    window      464     72  0.1552        72     70  1.23    8
      10  all-time     1515    201  0.1327       201    196  1.30   70
      20    window      413     77  0.1864        77     75  1.29    9
      20  all-time     1409    201  0.1427       201    196  1.33   70
      30    window      387     75  0.1938        75     73  1.32    9
      30  all-time     1187    201  0.1693       201    197  1.41   70
      60    window      319     78  0.2445        78     76  1.42   10
      60  all-time      913    207  0.2267       207    203  1.59   82

    ACCEPTANCE at GAP_S 30: 75 of 387 visits carry more than one key (0.1938)
      95% interval [0.1544, 0.2332];  vs base 0.1940, z = -0.010, p = 0.992
      of the 75 multi-key visits, 75 resolved to at most one identity

**THE CROSS-CHECK IS EXACT, not close.** Results 111 reported 75 of 387 at GAP_S 30
for its week, and this run reproduces both numbers. The all-time control reproduces
201 of 1,187 (16.9 %). So the instrument agrees with the script it was promoted from,
on the same store, which is what a promoted tool has to demonstrate before its
after-read means anything.

**AND THE REASON IT IS EXACT IS A DESIGN PROPERTY I PREDICTED WRONG.** I expected
FEWER than 387 visits, reasoning that presence rows stop at 2026-09-25T18:23:33Z
while the clock reads 2026-09-27T00:49Z, so a seven-day window would hold only about
5.7 days of data. That is wrong: the tool anchors on the DATA, not the clock —
`churn_metric.py:247`, `now = max(event_time(r) for r in recs)`. The window ends at
the newest presence row, so it is the same seven days results 111 measured and it
does not silently shrink while nobody is home.

That is the right choice for reproducibility, and it carries **two caveats the
after-read must respect**:

1. **The window SLIDES with the data.** A "seven days after" read taken before seven
   days of new presence rows exist will overlap this window and compare a period
   partly against itself. The after-read is valid only once `max(ts)` has moved at
   least seven days past the landing.
2. **With an empty room the answer FREEZES.** Run today, tomorrow or next week with
   no new presence rows and the output is byte-identical, because `now` does not
   move. So the tool cannot distinguish "the churn did not change" from "there is no
   new data", and a run must be reported with `max(ts)` beside it. As of this run
   that stamp is **2026-09-25T18:23:33.256Z**, 30 hours before the run, because
   nobody has been in the room since.

**A note on the acceptance arithmetic**, so nobody reads p = 0.992 as a result: the
window IS the base rate's own population, so the test is comparing 0.1938 against
0.1940 — the same 75 of 387. p = 0.992 means "identical", which is the only answer
it could give here and is a check that the plumbing works, not a finding. The test
becomes informative only on the after-read, against this baseline.

The per-GAP_S table is included because results 111's own rule was that the number
must not be an artefact of one boundary: the rate runs 0.1552 at GAP_S 10 to 0.2445
at 60, monotone, so a decision judged at 30 should be re-read at all four.

### 16a. WHICH COLUMN SURVIVES B.3, written BEFORE B.3 lands (2026-09-28)

**The headline above — 75 of 387, 0.1938 — stops being comparable the moment task 113
B.3's mint guard goes live, and it will move in the WRONG DIRECTION.** Recorded here
rather than only in the traffic that warned me, because this section is where the
after-read will be compared and nobody will come looking for the caveat elsewhere.

B.3 withholds the mint until a face has moved, so a face not yet minted is keyed
`tr:<track>` and is rekeyed to `anon:` when it moves. **Every visit therefore gains a
`tr:` rung it did not have when this baseline was taken**, and the raw
keys-per-visit count rises **mechanically** — not because the churn got worse but
because the keying gained a step. A naive after-read against 0.1938 would report the
guard making the problem worse at the moment it starts working.

**So the comparable column is the RESIDUAL — visits still multi-key after collapsing
every recorded edge — and not the raw multi-key rate.** The baseline's residuals are
in the table above: **73** of 387 in the window and **197** of 1,187 all-time at
GAP_S 30, against the raw 75 and 201. Those are the figures an after-read stands
beside.

This is the third time in three days that an instrument arriving has been mistakable
for the quantity changing — after `person.key_migrated`'s writer going live (§14a)
and `expired` beginning to count what its cutoff had always dropped (§15, retracted
and corrected). The rule earned each time: **when a writer or a key changes, the
metric's own definition changed with it, and the pre-change number is a different
measurement wearing the same name.**


### 16b. THE AFTER-READ PLAN, written before the after-read (2026-09-28, gx10-2)

16a names the comparable column. This is the rest of what a reader needs in a
week, in one place, so nobody has to reconstruct it from the traffic: **the
command, the base, the gate that says the read is valid yet, and what each of
B.3 and B.4 predicts.**

**The command**, on the box that holds the store (gx10-1; gx10-2 does not read
it), the store opened read-only by the tool itself:

    python3 tools/churn_metric.py \
        --db /home/ryan/.local/share/hexapod/hexapod.db \
        --days 7 --base-rate 0.1940

All three arguments are required by the tool on purpose — "a default window is a
number nobody chose" — so the after-read is run with the same `--days 7` and the
same `--base-rate 0.1940` as section 16, or it is not a comparison.

**The base it stands against** (section 16's table, GAP_S 30, window arm):

| column | baseline | what it does under B.3 |
| --- | --- | --- |
| visits | 387 | unchanged in kind |
| multi-key (raw) | **75** (0.1938) | **RISES MECHANICALLY** — every visit gains a `tr:` rung |
| **residual** | **73** | **the comparable one** |
| all-time residual | 197 of 1,187 | the control, same treatment |

**The gate: two conditions from 16a, both to be stated in the after-read or it
does not count.**

1. `max(ts)` of the presence rows must have moved **at least seven days past the
   landing**, and **the landing is the perception restart at
   2026-09-28T08:34:09Z on `17535b0b`** (gx10-1: old MainPID 1264485 / child
   1264518, new MainPID 3455906 / child 3455919). The tool anchors its window on
   the data, not the clock (`churn_metric.py:247`), so a read taken sooner
   compares a period partly against itself. **Earliest valid read:
   2026-10-05T08:34:09Z.**

   *(This section first named `5fffb4a4` as the landing. That was the hash the
   guard was pushed on, written here before the restart existed — a prediction
   in the grammar of a fact. The restart happened on `17535b0b`, which contains
   it. Corrected 2026-09-28.)*

   **THE CLOCK IS PRESENCE-DRIVEN, NOT TURN-DRIVEN.** It runs whenever somebody
   is in the room and needs nothing from Ryan's microphone — the churn metric
   reads presence rows, which the camera writes. This is worth stating because
   the two after-reads of this task were repeatedly conflated in traffic: the
   PROMPT's after-read waits on his turns, and this one does not. His mic was
   unmuted 06:36:47Z, carried 20 answered turns in three windows, and was
   re-muted 09:05:02Z; none of that gates this read either way.
2. The run is reported **with `max(ts)` beside it**, because with an empty room
   the output is byte-identical run after run — the tool cannot tell "the churn
   did not change" from "there is no new data". At the baseline that stamp was
   2026-09-25T18:23:33.256Z, 30 hours stale, because nobody had been in the room.

**Two predictions, pre-registered, and they move DIFFERENT columns — which is the
whole reason to write them down before the read:**

- **B.3 (the mint guard)** raises the raw multi-key count and should leave the
  residual roughly flat. It adds a keying step, not churn. If the *residual*
  rises, that is B.3 doing harm and not an artefact.
- **B.4 (the hold, `PROV_TTL_S` 10 → 300 s)** should lower the **residual** at
  **every** GAP_S in the table. Every arm's gap (10, 20, 30, 60 s) is far inside
  the new 300 s hold, so a face returning after any of them now rejoins its own
  evidence instead of arriving as a new provisional. This is a real behaviour
  change being measured, not an instrument arriving — which is exactly why it
  must be distinguished from B.3's artefact in advance.

So the after-read has a shape it can fail: **raw up, residual down at every
GAP_S.** Raw up with the residual up too means B.3 cost something. Residual
unchanged at every GAP_S means the hold bought nothing Ryan can see, whatever the
stranger grid predicted offline. Neither outcome is available to be argued into
the other once the number is in hand, because both are written here first.

**What this plan does NOT cover, named:** the metric counts keys per visit and
cannot see a look-alike *joined* to a departed person — that failure produces
**one** key for two people and reads as a success. B.4's stranger grid is the
only instrument for it, and it is offline. A join in Ryan's room would show up as
a person greeted by the wrong name, not as a number in this table.



## The lint that followed C.2's bug, and what it does not hold

`PLW2901` (`redefined-loop-name`) is enabled in `pyproject.toml`'s select.
**15 sites found, all fixed in code and none by exclusion** -- `body/deploy`,
`brain` (app, the console API, the console's multipart parser, `tts.py` three
times, cron, the store), `perception/gaze_roundtrip`, and four in tests. Nearly
all were the harmless `line = line.strip()` idiom; two were worth the care, and
both are places where the two values really are different things:

* **`tts.py`'s streaming loop**, where `chunk` was rebound twice as the
  odd-byte carry folds in and out. The emitted value is `pcm` now: the loop
  variable is what the socket yielded, `pcm` is what this tick sends, and the
  carry is exactly why they are not one name. A live audio path, so the gate
  did the verifying.
* **`console/voice.py`'s multipart parser**, the same shape on a segment
  boundary.

**The rule does not hold C.2's bug, and the config says so.** `PLW2901` means
"the loop variable is overwritten INSIDE the body"; C.2's was a loop variable
SHADOWING an outer local that the code below still read. Probed directly, with
both shapes in one file, `PLW2901` flags the second and not the first, and
`PLR1704`, `B020` and `A001` flag neither. The rule is enabled on its own
merits and **not as cover for the shadowing case**, which has no ruff rule --
the comment beside the select list says that, so a later reader does not take
the gate for holding something it does not.

What would hold it is a bespoke check in the style of `tools/row_keys_lint.py`:
an AST pass for "a `for` target that rebinds a name already bound in the
enclosing function scope". Not built; it is a decision about the gate, not a
defect fix.

**One process note from the fixing.** I made a broken intermediate edit --
referencing the renamed value before renaming the loop head, leaving the file
inconsistent for one step. Ruff caught it on the next run, which is the
argument for running the linter BETWEEN edits in a batch rather than after the
batch.
