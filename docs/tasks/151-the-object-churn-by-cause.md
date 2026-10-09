# Task 151: the object churn, by cause — a standing rate, not a storm

**Box: gx10-1's.** **Written:** 2026-10-09 22:0x–22:3xZ by the gx10-1 session,
under the planning session's ruling of 2026-10-09, which asked for
characterisation by cause before any fix.
**Results:** `docs/results/151-the-object-churn-by-cause.md`.

**Method.** Ledger reads, file reads and arithmetic only. No repo code was
executed and no `pytest` ran: another agent held a four-gates receipt on this
box for the whole window. The store was opened read-only
(`sqlite3 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'`). Every
bound below is an ISO-`T` string literal; the one `datetime()` bound that
appears is there deliberately, as a control. Measurement artefacts:
`~/bench-archive/task151-20261009/queries.sql` and `measurements.txt`.
Every `file:line` below was read in the hour this was written.

---

## 0. THE RULING'S PREMISE IS WRONG, AND IT WAS ALREADY WITHDRAWN THREE DAYS AGO

**There was no detection storm.** All five of the figures the ruling carries are
the output of one broken SQLite bound, and `docs/results/144-head-motion-incident.md`
**§7 and §9 fault 1 already retracted them, by name, on 2026-10-06.** §7's heading
is "THE INPUT THAT CHANGED: sound, not vision — and a headline I withdraw", and
its text reads: *"I published 'a perception detection storm' to Ryan, to the
planning session and to gx10-2. THE HEADLINE IS WRONG AND I WITHDRAW IT."*

§9 fault 1 names the mechanism: `ts >= datetime('now','-15 minutes')` returns a
**space**-separated stamp while `ts` is ISO-`T`, and `T` (0x54) sorts above a
space (0x20), so the predicate admitted **every row since midnight** — about 71
minutes — into a window labelled fifteen.

I reproduced it exactly. Over the broken bound's real window,
`[2026-10-06T00:00:00, 01:11:43)`:

| quantity | the ruling says | broken bound `[00:00:00, 01:11:43)` | correct 15 min `[00:56:43, 01:11:43)` |
|---|---|---|---|
| `object.enter` | 897 | **909** | **136** |
| `person.enter` | 18 phantom | **18** | **9** |
| `person.key_migrated` | 11 | **11** | **3** |

`person.enter` and `person.key_migrated` reproduce **to the row**. And 897 is
not approximate either: the 897th `object.enter` of that window is at
**`2026-10-06T01:09:48.085Z`**, so the broken query ran at 01:09:48Z, two
minutes before the disarm. 909 is the same query at 01:11:43Z.

**897 in fifteen minutes has never happened on this box.** The largest
15-minute `object.enter` bucket in the whole ledger is **364**
(`2026-10-02T19:15`); the largest on 2026-10-06 is **218** (`00:00`). The
ruling's "about 60/min" would be 900 in fifteen minutes, which is 2.5x the
all-time peak.

The trap is still live, and the control costs one call:

```
broken_space_bound  correct_iso_t_bound
------------------  -------------------
2224                1
```

(2026-10-09 22:1xZ: the broken form returns the whole day, a **2,224x**
inflation; `measurements.txt` Q6.)

### 0.1 "In an EMPTY room" is wrong too, and his own voice refutes it

The ruling calls the 11 `key_migrated` rows "in an EMPTY room". Inside
`[2026-10-06T00:00:00, 01:11:43)` the `turns` table holds **8 `role='user'` and
8 `role='assistant'` rows, all in session `reachy`**, from
`00:39:50.102Z` to `01:02:26.204Z`. **Ryan spoke eight times inside the
window.** CLAUDE.md's own cheap corroborant — "a turn inside the window refutes
an empty-room label outright" — applies, and `room_now.n_present` reading 0 is
the under-reporting already recorded as a finding of 133 A.2, not evidence of an
empty room.

### 0.2 What this brief is about instead

Results 144 §7 also named the thing that *is* real and parked it:

> *"Every detection minting a fresh key with about two sightings may well be an
> association weakness in the tracker, but it is this system's NORMAL state,
> not tonight's anomaly, and it is not the incident's cause. Worth its own
> look; not this one's."*

**That is this brief.** The subject is a **standing rate**, present on every
day the camera serves frames, and the characterisation below must not be
written as an event. Framing it as a storm is what produced the ruling.

---

## 1. THE CHARACTERISATION, BY CAUSE

### 1.1 The structural fact that makes "enters" readable at all

`object.enter` is written once per key, at the instant persistence first
crosses the admit threshold, and the flag latches
(`perception/src/perception/objects.py:457-463`):

```python
if not entity.admitted and entity.persistence >= OBJECT_ADMIT_TH:
    entity.admitted = True
    self.enters.append({"event": OBJECT_ENTER, "key": entity.key, ...})
```

So a second enter for the same key is impossible, and **`object.enter` rows ARE
freshly-minted keys, one for one.** The ledger agrees in every window:

| window (ISO-`T`) | rows | distinct keys | enters/key | labels | mean sightings | mean persistence |
|---|---|---|---|---|---|---|
| `[2026-10-06T00:56:43, 01:11:43)` the "storm" | 136 | 136 | **1.000** | 16 | 2.081 | 0.4597 |
| `[2026-10-05T22:36:48, 22:51:48)` 144's baseline | 38 | 38 | **1.000** | 11 | 2.053 | 0.4710 |
| `[2026-10-06T01:17:13, 01:32:13)` post-disarm | 98 | 98 | **1.000** | 14 | 2.000 | 0.4703 |
| `[2026-10-06T00:00:00, 10-07T00:00:00)` whole day | 3,784 | 3,784 | **1.000** | 27 | 2.051 | 0.4601 |
| `[2026-10-09T00:00:00, 10-10T00:00:00)` today | 2,224 | 2,224 | **1.000** | 24 | 2.033 | 0.4615 |
| all-time control | 78,996 | 78,956 | **1.001** | 30 | 2.048 | 0.4611 |

**The per-key behaviour does not move. Only the rate moves.** On 2026-10-06,
3,688 of 3,784 enters (**97.5%**) carry `sightings` exactly 2, and
`persistence` across all 78,996 rows spans only **0.35 to 0.4833** — it never
climbs. This is the designed output of the ladder, not a symptom:
`OBJECT_SIGHTING_BOOST = 0.25` (`persistence.py:204`) and
`OBJECT_ADMIT_TH = 0.35` (`persistence.py:209`), whose own docstring records the
reason as *"~2 sightings to admit (after boost)"*. An object admits at
0.25 + 0.25 ≈ 0.48 and is **never seen a third time**.

**Note for the record:** `persistence` is a ramp score in [0.35, 0.4833], not
seconds. Results 144's "`mean_persistence` (~0.46)" is that score; nothing in
the ledger says a track lived 0.46 s.

### 1.2 The dominant quantity, with its denominator

The honest denominator is **detector frames**, from the objects stage's own
counters on the last `tick_summary` of each boot (each boot bounded on both
sides by `tick_started`, per CLAUDE.md):

| boot (`tick_started`) | detector frames | detections | admitted | dets/frame | **admits/frame** |
|---|---|---|---|---|---|
| `2026-10-05T01:52:32` | 153,514 | 493,524 | 11,933 | 3.21 | **0.0777** |
| `2026-10-08T03:41:50` | 120,764 | 289,711 | 5,055 | 2.40 | **0.0419** |
| `2026-10-09T15:34:24` | 16,836 | 75,821 | 576 | 4.50 | **0.0342** |
| `2026-10-09T20:36:13` (live, quiet) | 5,717 | 23,349 | 27 | 4.08 | **0.0047** |

**Base rate, the two long boots pooled: 16,988 admissions / 274,278 detector
frames = 0.062 admissions per detector frame.** At `OBJECT_FPS = 1.0`
(`objects.py:130`) that is ~223 admissions an hour, which reconciles
with the 167–457/h read directly from the rows in §1.4.

Equivalent statements of the same quantity:

* **`object.enter` rows per day: mean 2,926** (78,996 rows over 27 days with
  rows; range 74 to 9,752).
* **Durable rows in `entities`: 78,967 `obj:` rows for 30 distinct labels**
  = 2,632 rows per label (read 22:2xZ; it moves). `glasses` holds **11,373**
  rows and `bottle` 11,356. The room contains one pair of glasses.
* The two grow in **1:1 lockstep**: new `obj:` entity rows per day match
  `object.enter` per day within 1–4 rows on every day measured
  (2026-10-06: 3,784 / 3,784; 2026-10-09: 2,225 / 2,224).
* **73,158 of 78,967 (92.6%) have `last_seen` older than two days**, and
  49,847 older than seven. Nothing retires them.

### 1.3 Cause 3 — the tracker's re-admission. **SUPPORTED, AND DOMINANT.**

The mechanism is an arithmetic mismatch between how fast a remembered object is
forgotten and how often it is next detected, and both halves are measured.

**How long an admitted object survives without a sighting.** Decay is
`persistence - dt/ttl` (`persistence.py` `decay`), with `OBJECT_TTL_S = 60.0`
(`persistence.py:263`), and an admitted object becomes deletable below
`OBJECT_FORGET_TH = 0.10` (`persistence.py:215`). From the measured admission
value ≈0.48 that is **0.38 × 60 = 22.8 seconds**.

**How long until it is next detected.** Measured from the rows — the gap
between consecutive `object.enter` rows of the same label, 2026-10-06,
denominator **3,757** (the enters that have a prior same-label enter that day,
of 3,784 total):

| | p50 | p90 | <5 s | <15 s | <30 s | <60 s | <120 s | <300 s |
|---|---|---|---|---|---|---|---|---|
| gap | **57.59 s** | 434.27 s | 246 (6.5%) | 741 (19.7%) | 1,189 (31.6%) | 1,925 (51.2%) | 2,629 (70.0%) | 3,253 (86.6%) |

**The object is forgotten in 22.8 s and next detected after a median 57.59 s.**
The forget time is 2.5x shorter than the median re-detection interval, so on
more than half of all re-detections the remembered row is already gone and a
fresh key is minted. That is the churn, and the numbers are the whole of it.

The cycle completes because deletion also emits the only `object.leave`
(`objects.py:512-517`, guarded by `object_should_leave` at
`persistence.py:486-493`), which is why `object.leave` tracks `object.enter`
day for day (2026-10-06: 3,786 against 3,784).

**Two sub-mechanisms I tested and REFUTED, so nobody spends a day on them:**

1. **It is not bearing drift.** The whole population of 11,373 `glasses` rows
   occupies only **77 distinct bearing bins** of width
   `OBJECT_MATCH_BEARING_RAD = 0.021572` rad (1.236°, `persistence.py:341-342`)
   — **147.7 rows per bin.** The same object is re-minted ~148 times *at the
   same bearing*, within the match tolerance. Bearing is not the discriminator.
   (Counts only; no bearing value is printed anywhere in this brief.)
2. **Raising `OBJECT_REHYDRATE_LIMIT` is NOT the fix.** Inside the current
   1,000-row cap, `glasses` already gets **181 candidate rows across 47 bearing
   bins** (3.85 per bin) and still re-minted **499** times on 2026-10-06; the
   cap covers 22 of 30 labels. The matcher fails with the candidates in hand.

### 1.4 Cause 1 — lighting. **CANNOT BE SEPARATED. The sign flips.**

The darkness instrument first, because the ruling is half right about it and
wrong about why (§1.7). The usable lighting signal is `scene.lighting_change`,
whose key set is `event, at, key, identity, pid, was, now, mean` — a band
transition plus a normalised mean luma. All-time: `normal -> dim` **1,798**,
`dim -> normal` **1,236**, `normal -> bright` **2**.

Carrying the band forward over `[2026-10-01T00:00:00, 10-10T00:00:00)`, with
**seconds spent in each band as the denominator**:

| band | `object.enter` rows | band hours | enters/hour |
|---|---|---|---|
| `dim` | 30,316 | 140.20 | **216.2** |
| `normal` | 11,012 | 66.03 | **166.8** |

Pooled, that is 1.30x — and it does not survive the per-day read. Restricted
to the four days with normal camera operation (2026-10-04 carries 7,744
`camera_fault` rows and 2026-10-07 carries 8,604 with zero `object.enter`):

| day | `dim` enters/h | `normal` enters/h | ratio |
|---|---|---|---|
| 2026-10-05 | 457.7 (13.09 h) | 394.3 (5.88 h) | 1.16x dim |
| **2026-10-06 (the ruling's day)** | **197.6 (12.45 h)** | **424.1 (2.92 h)** | **2.15x NORMAL** |
| 2026-10-08 | 278.9 (10.77 h) | 46.3 (11.99 h) | 6.02x dim |
| 2026-10-09 | 318.2 (1.84 h) | 115.5 (14.15 h) | 2.76x dim |

**On the storm day itself the rate in normal light is more than twice the rate
in dim light** — the opposite sign to the pooled effect and to the other three
days. Lighting is confounded with presence and activity, which I cannot
separate from the rows available: the band is a property of the room over
hours, and the enter rate is a property of what the robot was doing in them.
**A lighting fix has no quantity I can promise it would move.**

Reconciliation, stated because it is 1.0% of the population: 30,316 + 11,012 =
41,328 of 41,729 enters in that window; **401 rows precede the first band
marker** and are excluded by the join.

Two further limits on this instrument, both from the writer: the band needs
`LIGHT_STABLE_TICKS = 2` to change (`room.py:224`) and events are throttled to
one per `LIGHTING_EVENT_EVERY_S = 45.0` (`room.py:225`), so **counting rows
undercounts lighting instability**; and the luma is sampled only on ticks where
the face stage left a host frame.

### 1.5 Cause 2 — the detector's confidence floor. **NOT MEASURABLE FROM THE LEDGER.**

`object.enter`'s key set, read before anything was named, is exactly:

```
event, key, label, sightings, persistence, bearing_rad, at
```

**There is no score, no confidence and no bbox on the row**
(`objects.py:459-463` plus `at` at `objects.py:894-895`).
`persistence` is the admission ramp, not the detector's score. The floor is
`SCORE_THRESHOLD = 0.35` (`perception/src/perception/detect_objects.py:62`),
and there is **no env knob for it** — changing it needs a source edit.

So hypothesis (2) cannot be confirmed or refuted from the ledger at all, and
this brief does not. The one proxy that carries a denominator is
**detections per detector frame: 3.21 and 2.40 on the two long boots**
(493,524/153,514 and 289,711/120,764) against **27 distinct labels seen in a
day**. Four detections a frame out of roughly two dozen objects in view is
consistent with intermittent recall at a 0.35 floor, and §1.3 shows the object
is detected exactly twice and then missed — but *consistent with* is not
*measured*, and the measurement that would decide it (a per-detection score
histogram) does not exist on any surface today. **Naming that instrument is a
candidate item, not a finding.**

### 1.6 Cause 4 — the mint guard's rungs. **WORKING, AND NOT THIS FAULT.**

The rung ladder is a **person** mechanism, not an object one: `id:<name>` then
`anon:<pid>` then `tr:<track_id>`, and the refusal to persist a rung key as a
durable entity is at `room.py:1025` — `if entity.identity is None and not entity.pid: continue`,
read verbatim this hour (the ruling says `:1017`, which is inside the comment
block above it). The guard is holding, with a denominator:

* `tr:` `person.enter` **ledger** rows since `2026-10-09`'s predecessor bound
  `2026-09-28T00:00:00`: **223**.
* `tr:` **person entity** rows created since that bound: **1**.
* All 90 `tr:` person rows in `entities` have `updated_at` no later than
  `2026-09-28T04:49:24.900Z` — none since.

222 of 223 rung enters were refused a durable row. **Cause 4 is not a cause of
the object churn**, and no item should be written against it.

What *is* real beside it, bounded, is the **person** re-admission loop — a
different quantity from the object one and the thing the ruling's "re-admission
loop on the open list" was reaching for:

| day | `person.enter` | with `retired_from` | % | distinct keys | enters/key |
|---|---|---|---|---|---|
| 2026-10-02 | 606 | 557 | 91.9 | 40 | 15.15 |
| 2026-10-03 | 388 | 357 | 92.0 | 22 | 17.64 |
| 2026-10-05 | 361 | 318 | 88.1 | 42 | 8.60 |
| 2026-10-06 | 115 | 100 | 87.0 | 16 | 7.19 |
| 2026-10-08 | 105 | 75 | 71.4 | 29 | 3.62 |
| 2026-10-09 | 62 | 47 | 75.8 | 15 | 4.13 |

Base rate: **9.3 `person.enter` per perception-live hour** (1,774 rows over 190
hours carrying a `tick_summary`, since `2026-10-02T00:00:00`); peak clock-hour
all-time **122** (`2026-10-02T22`, 13 keys, 110 re-admissions). Unlike objects,
person keys **are** re-found — 4 to 18 enters per key — so this is a genuine
re-admission loop and not a minting loop. **It needs its own brief; it is not
item-shaped here, because the fix for objects does not touch it.**

### 1.7 `camera_dark_s` — the ruling's instrument claim, corrected

The ruling says `camera_dark_s` reading 0 in the dark "is itself a broken
instrument". **It is not broken. It is not a light meter.**

`result.kind = DARK` is assigned in exactly one place
(`perception/src/perception/ingest_head.py:695-697`):

```python
if resp.status == 503:
    # "no camera frame available" -- the app is up, the pipeline is not.
    result.kind = DARK
```

and `dark_s` is seconds since that began (`ingest_head.py:916-918`), cleared on
FRESH, on ERROR and on UNCHANGED (`ingest_head.py:950-972`). **There is no
pixel input anywhere in it.** It measures continuous HTTP 503 from the frame
daemon.

It passes the one question — a state exists that makes it different — and the
ledger shows that state: **10 of 38,446 `tick_summary` rows carry a positive
`camera_dark_s`**, to a maximum of **180.127 s**, and all 10 also carry
`camera_ok = 0` and `camera = 'dark'`, the deepest with `frames_in = 0`. Nine
of the ten are 2026-09-12 to 09-17.

**So 0 in a dark room is the correct reading of a camera that is serving
frames, and the instrument is simply not the one the question wanted.** The
lighting instrument is `frame_luma` (`room.py:393`) published as
`state.room_now.lighting`, with bands `LIGHT_DIM_MAX = 0.30` and
`LIGHT_NORMAL_MAX = 0.65` (`room.py:222-223`), surfacing in the ledger as
`scene.lighting_change`. §1.4 uses that one.

---

## 2. WHAT THE LEDGER DOES NOT SUPPORT

* **A storm, an event, or any 2026-10-06 anomaly in the object path.** The
  per-key figures are identical on the storm window, its baseline, the whole
  day and all time (§1.1). 2026-10-06 is not even a high day: 3,784 enters
  against 9,752 on 10-02 and 9,570 on 10-03.
* **The detector's confidence floor as a cause** (§1.5). No row carries a
  score. Unmeasurable, not refuted.
* **Lighting as a separable cause** (§1.4). The sign flips across days and runs
  backwards on the ruling's own day.
* **Bearing drift / head pan as the minting mechanism.** Refuted by 147.7 rows
  per bearing bin (§1.3). I had expected to confirm it —
  `objects.py:46-49` names it explicitly as what "still cannot be done here" —
  and the rows do not support it as the *dominant* term.
* **A frame mismatch between the stored bearing and the matcher.** I chased
  this (it is brief 149's shape) and it is **not** there: `objects.py:817`
  stores `entity.bearing_rad`, which is `float(self.bearing)`
  (`objects.py:279-280`), the camera frame; the rehydration reads the same
  column back (`objects.py:641`) and the matcher compares in the same frame
  (`objects.py:407`). Consistent. **But see §6 item 8 — the `yaw_frame` label
  on those rows is wrong, which is a trap for the next consumer and not this
  fault.**
* **Any claim that the detector's recall is the cause rather than a
  contributor.** §1.3 measures the forget side and the gap side; it does not
  measure *why* the gap is 57.59 s. That is cause 2's question and it is
  unmeasurable today.
* **A self-heal, a restart, or brief 140.** Not proposed, per the ruling, and
  results 144 §7a already refuted 140's premise for this phenomenon with two
  different sha256 from the camera route 3 s apart.

---

## 3. THE QUANTITY EACH CANDIDATE FIX WOULD MOVE, WITH ITS BASE RATE

| cause | status | quantity a fix moves | base rate (with denominator) |
|---|---|---|---|
| **3. tracker re-admission** | **supported, dominant** | admissions per detector frame | **0.062** (16,988 / 274,278 detector frames, boots 10-05 + 10-08) |
| | | `object.enter` rows/day | **2,926 mean** (78,996 over 27 days) |
| | | durable `obj:` rows in `entities` | **78,967 for 30 labels** (2,632/label), +2,926/day, 92.6% stale >2 d |
| | | fraction of re-detections arriving after the row was forgotten | **48.8%** at a 60 s gap, **68.4%** at 120 s (1 − CDF, n = 3,757) |
| 1. lighting | **cannot separate** | `object.enter`/h by band | dim **216.2/h** (140.2 h) vs normal **166.8/h** (66.0 h) pooled — **sign flips per day**, so no promise |
| 2. confidence floor | **unmeasurable from the ledger** | detections per detector frame (proxy only) | **3.21** and **2.40** on the two long boots, against 27 labels/day |
| 4. mint guard rungs | **working, not a cause** | durable `tr:` person rows | **1** created since 2026-09-28 against **223** rung enters refused |
| (adjacent) person re-admission | real, separate brief | `person.enter` per live hour | **9.3** (1,774 / 190 live hours since 10-02), peak hour 122 |

---

## 4. THE SMALLEST CHANGE

**`OBJECT_TTL_S` 60.0 → 300.0, in `perception/src/perception/persistence.py:263`.
One constant, one file.**

The arithmetic is §1.3's, run forwards. An object admits at ≈0.48 and is
deletable below 0.10, so it survives `0.38 × OBJECT_TTL_S` seconds without a
sighting:

* at 60 s → **22.8 s** of memory against a median 57.59 s re-detection gap;
* at 300 s → **114 s** of memory, which covers **68.4%** of measured gaps
  (2,629 of 3,757 are under 120 s).

**Predicted effect, falsifiable:** admissions per detector frame **0.062 →
~0.020**, `object.enter` rows/day **~2,926 → ~930**, and durable `obj:` growth
**+2,926/day → ~+930/day**. Read on Ryan's own live rows after the landing, not
from a bench.

**Why this constant and not another.** `persistence.py:236-263` is a long
docstring recording that the value **was 300 and was reverted to 60**, and it
states its own reason and its own blocker:

> *"SO THE VALUE REVERTS TO THE ONE THE RAISE REPLACED: 60 s. ... **It cannot be
> measured on this slice: there is no base, no body pose feed and no object
> detector, so there is nothing to measure a displacement against.**"*

**That blocker is dated, and this brief is the measurement it asked for.**
There is now an object detector (YOLO-World-v2, 274,278 detector frames across
two boots) and there is a body pose feed (`head_yaw_deg` is non-NULL on 48,906
`obj:` entity rows). Two of the three stated reasons it could not be measured
no longer hold.

**The hazard the revert guards against is base translation** — the docstring's
"once the base moves, a 300 s memory is not a long honest memory, it is five
minutes of confidently wrong directions", and it names the seam where 300
becomes honest again (an entity carrying a **map-frame** position). **That seam
has not landed, so this raise is a deliberate deviation from the constant's own
stated condition and must be taken as one, with the reason in the results
file**: the remembered quantity is a robot-relative bearing, and on this
platform the base does not translate between two sightings 57 s apart. If
planning or Ryan judges that call differently, the fallback item is §5's
retirement sweep, which moves the durable-row quantity without touching the
memory's honesty.

**What this change does NOT fix**, said plainly so the results file does not
over-claim: it does not improve detector recall (cause 2, unmeasurable), it
does not retire the 73,158 already-stale rows, and it does not touch the person
re-admission loop of §1.6.

### 4.1 The two companion items, in order

* **Item B — retire stale `obj:` entity rows.** 92.6% of 78,967 rows have
  `last_seen` older than two days and nothing removes them; the rehydration's
  own comment (`objects.py:312-317`) says the 1,000 cap is *"the whole table,
  in practice -- gx10-1 held 662 object rows"*, a premise now **119x** dated,
  and `rehydrated` reads exactly **1000** on all four boots measured, so the
  cap is hit every time. This is a durable-table fix, not a rate fix, and §1.3
  refuted raising the cap as a rate fix.
* **Item C — put a per-detection score where a reader can find it**, so cause 2
  stops being unmeasurable. The score already exists on the entity
  (`ObjectEntity.score`) and reaches only an in-memory `as_dict`. A counter or
  a histogram, not a per-row field — the row rate is already 2,926/day.

---

## 5. THE REPLAY-RULE TEST: **NO RECORDING ON THIS BOX COVERS THE PHENOMENON**

Stated plainly, because the ruling asked for the actual artefacts and the
honest answer is a negative. **A replay-rule test over the footage gx10-1 holds
would be an instrument that cannot fail, and must not be written as coverage.**

**The gate and its artefacts.** `make test` runs the replay alone
(`Makefile:52-54`: `pytest -m "not replay"`, then `pytest -m replay`), and the
marker selects exactly one parametrised test,
`tests/replay/test_perception_gate.py`, over two sequences named at `:50-53`
and rooted at `ARCHIVE = ~/bench-archive/31` (`:55`):

| sequence | frames | window, from its own `meta.json` | span |
|---|---|---|---|
| `34-c3-one-person` | 370 | `2026-09-13T07:09:20.847Z` → `07:10:32.405Z` | 69.86 s |
| `34-c3-enter-dwell-leave` | 682 | `2026-09-13T07:10:53.102Z` → `07:12:59.638Z` | 124.87 s |

**Four independent reasons the phenomenon is not in there.**

1. **Date.** Both recordings are 2026-09-13. The phenomenon's measured window
   is 2026-10-02 onward. Everything this box holds predates it by two to three
   weeks.
2. **Length.** 69.86 + 124.87 = **194.7 seconds** of footage in total, against
   a churn cycle whose median period is **57.59 s** and whose forget leg alone
   is 22.8 s. Two or three cycles at best, in the best case.
3. **No rule asserts anything about objects.** `perception/src/perception/replay.py:615-620`
   puts the object rules in the explicitly-unassertable list:
   *"the object rules: ramp +0.25, admit 0.35, forget < 0.10 ... NOTHING DETECTS
   AN OBJECT THIS SLICE (Part D) ... no recorded frame sequence exercises them,
   and a person sequence must not be used to."* `assert_rules` emits R1, R2,
   R3, R3b, R4, R5 and the cannot-assert rows. **Object churn of any magnitude
   produces no `fail`.**
4. **The cycle is structurally unreachable in a replay.** `object_should_leave`
   (`persistence.py:486-493`) needs `head_positions_since_seen >= 2`, which
   needs a body-pose delta the replay has no source for; the committed replay
   artefacts show it — `object.enter` **10** (`one-person`) and **19** (`enter-dwell-leave`) with
   **`object.leave` 0 on both** (`bench/35/gx10-1/35b-replay-*.log`, counted this hour). Forget-and-re-admit
   cannot fire, so the quantity under test is identically zero.

**So the test for this fix is not a replay test.** The ruling asked for a
replay rule; the recordings cannot carry one, and saying so is the answer.
What the fix's test must be instead, in the order CLAUDE.md requires (the test
reproduces the defect on the **pre-fix** code, reverse-applied, verbatim in the
results):

* **A unit test on the arithmetic, in the clock domain its subject reads.**
  Admit an object at the ladder's own value (`OBJECT_SIGHTING_BOOST` twice),
  advance an injected clock by the **measured median gap, 57.59 s**, and assert
  the entity is still matchable — i.e. `persistence >= OBJECT_FORGET_TH`.
  Reverse-apply `OBJECT_TTL_S = 60.0` and that assertion must go red, because
  0.48 − 57.59/60 = 0.0 < 0.10. **The fixture's 57.59 s comes from the rows
  (`measurements.txt` Q2), not from a round number**, and the test carries the
  figure and its denominator (n = 3,757) in its own text so nobody
  "modernises" it.
* **A live read after the landing**, which is the only instrument that can see
  the dominant quantity: `admitted` and `runs` from the objects stage counters
  on the new boot's own `tick_summary` rows, bounded by its `tick_started`,
  against the 0.062 baseline in §3. One gated restart of the **perception**
  unit publishes it; the step line names the unit whose child pid changed.
* **A new recording is a separate, named item** if a replay rule for objects is
  wanted at all. It needs a body-pose source in the replay before any object
  rule can be asserted, which is item 4 above and is larger than this fix.

---

## 6. WHAT IS WRONG IN THE RULING, IN MY OWN FIGURES, AND IN THE FILES

1. **`object.enter` 897 in 15 minutes / ~60 per minute — does not exist.**
   Reproduced exactly as the broken `datetime()` bound over
   `[2026-10-06T00:00:00, 01:09:48)`; the 897th row is at
   `2026-10-06T01:09:48.085Z`. All-time peak 15-minute bucket is **364**; the
   peak on 2026-10-06 is **218**. The correct 15-minute window reads **136**
   (9.1/min).
2. **18 phantom `person.enter` — the broken bound's count, to the row**
   (correct: 9), and results 144 §7 had already dropped the word "phantom":
   `room_now.n_present` read 0, so the roster was not claiming anyone, and
   9 against a baseline of 2 is mild churn.
3. **11 `key_migrated` in an empty room — the 11 is the broken bound** (correct
   15-minute count: **3**; the 00:00–01:00Z hour alone holds 11), **and the room
   was not empty**: 8 user turns and 8 assistant turns in session `reachy`
   inside the window (§0.1).
4. **"about 62 enters/h since task 133 A.2" — does not reproduce.** The mean is
   **9.3 `person.enter` per perception-live hour** (1,774 / 190 hours since
   2026-10-02); the peak clock-hour in the whole ledger is 122; today's rate is
   3.9/h. **62 is today's whole-DAY count** (62 when first read at 22:0xZ, 63
   at 22:2xZ) — a per-day figure read as per-hour.
5. **"`camera_dark_s` reading 0 in the dark is a broken instrument" — half
   right, wrong diagnosis.** It is a continuous-HTTP-503 counter with no pixel
   input (`ingest_head.py:695-697`), it has moved 10 times in 38,446 rows to a
   max of 180.127 s, and every positive row also reads `camera_ok = 0`. It is a
   working instrument of camera outage pointed at the wrong question (§1.7).
6. **The framing itself.** "Characterise the perception detection storm" presumes
   an event. There is no event; there is a standing rate whose per-key
   behaviour is identical across every window in the ledger. Results 144 §7 and
   §9 fault 1 withdrew the headline on 2026-10-06, and the ruling reinstated the
   withdrawn figures three days later — which is the stale-reading rule
   (a count quoted without re-running it) at three sessions' distance.
7. **`objects.py:312-317`'s rehydration comment is 119x dated.** It says the
   1,000-row cap is "the whole table, in practice -- gx10-1 held 662 object rows
   before the consolidation and expects some hundreds after it". The table holds
   **78,967**, and `rehydrated` reads exactly 1000 on all four boots measured.
8. **`yaw_frame` is wrong on 48,906 of 78,967 `obj:` entity rows.**
   `objects.py:817` writes `"yaw": round(entity.bearing_rad, 4)` — the
   **camera-frame** bearing (`bearing_rad` is `float(self.bearing)`,
   `objects.py:279-280`) — while `objects.py:822` sets
   `"yaw_frame": IDENTITY_TF if body_yaw is None else BODY_FRAME`, so the flag
   reads `body` whenever a pose was available. The body-frame value is in the
   separate `body_yaw_deg` column (`:821`). The comment at `:818-820` says a
   consumer reads the flag *"to know which angle it has, never the presence of a
   number"* — **and the flag lies on 62% of the rows.** Census:
   `body` 48,906, `''` 29,971, `head_camera` 88. Not this fault's cause (§2),
   and a live trap for the next reader.
9. **The replay gate's own premise is stale and its guard is now blind.**
   `tests/replay/test_perception_gate.py:180-182` states *"Both sequences carry
   NO `faces-replay.json` today (they were moved aside and left absent), so a
   run that recreates one inside the recording is a visible regression"*. **Both
   carry one**, dated `2026-10-02 17:41` (303 B and 75 B, mode 0600). Since the
   file is already in `listing_before` and is not one of the two watched
   sha256s (`manifest.jsonl`, `meta.json`), a run that rewrites it in place
   changes nothing the gate compares. **The regression the guard was built to
   catch has already happened and the guard passes over it.** An instrument
   defect, not a red gate.
10. **My own near-miss, recorded as one.** I had the "raise
    `OBJECT_REHYDRATE_LIMIT`" fix written down before measuring what the cap
    covers; `glasses` gets 181 candidate rows in 47 bearing bins inside the
    current cap and still re-mints 499 times in a day, which refutes it. And I
    chased a bearing-frame mismatch (brief 149's shape) for three reads before
    `objects.py:279-280` closed it. Both would have shipped as mechanisms with
    no row behind them.
11. **A reading method worth carrying.** `json_type(j.value)` over
    `json_each` raises `malformed JSON` on any bare-string value, because it
    tries to parse `keyboard` as JSON; the key list comes from `json_each`'s own
    `type` column. My first eight key-list queries all failed that way, which is
    the cheap version of the fault — a key list that errors is better than one
    that silently returns nothing.

---

## 7. Out of scope

The person re-admission loop of §1.6 (its own brief: 9.3/live-hour, 71–92%
`retired_from`, enters/key 4 to 18); the `yaw_frame` mislabel of §6 item 8; the
replay gate's blind `faces-replay.json` guard of §6 item 9; detector recall and
the 0.35 score floor (§1.5, unmeasurable until item C lands); and the
`object.leave`-exceeds-`object.enter` asymmetry of September (all 2,208
`object.leave` keys on 2026-10-09 have an `object.enter` row, so it is not a
phantom-leave fault; the September excess is unexplained and costs nothing
today).

---

## TRAP 8 IS REFUTED, AND THE REAL FAULT IS ONE LEVEL IN

Added 2026-10-09 ~22:4xZ after section M's measurement, and it corrects **my own**
claim in this brief. **The `yaw_frame` flag is not lying.**

The row carries **two angle columns and two frame columns**, and the contract assigns
each label to its own angle in so many words — `brain/row_keys.py:1000-1001`, read
this hour: *"`frame` beside it stays `head_camera` for ever and describes
`bearing_rad`."* So `entities.frame` reading `head_camera` on **78,969 of 78,969**
rows is correct by construction, and `yaw_frame` describes `body_yaw_deg`, not
`bearing_rad`. The one live consumer reads them exactly that way —
`brain/src/brain/body/look.py:235-239` takes `body_yaw_deg` **iff**
`yaw_frame == "body"`, else `yaw_deg`. My "wrong on 48,906 of 78,967 rows" counted a
correct flag as a lie.

**THE REAL FAULT: the matcher compares the CAMERA-frame angle while the frame-true
angle already exists beside it.** `objects.py:407` is `delta = abs(entity.bearing -
bearing)`, and `entity.bearing` is radians in `IDENTITY_TF` (`:254`); rehydration
reads it back from the camera-frame `yaw` column (`:641`). Meanwhile `body_yaw_deg`
— the head-compensated, frame-invariant angle — is computed at `:809` and written at
`:821`.

**One correction to the measurement's own phrasing, checked here:** it says
`body_yaw_deg` is "never read back by perception". `perception/src/perception/room.py`
references it **3 times**, so perception does read it — **it is the MATCHER that does
not**, and that is the precise and sufficient statement. A claim of "never" that a
grep refutes would have been the next citation nobody re-read.

**So the fix is not a relabelling; it is making `_match` compare a frame-true angle**,
and section M's numbers say what it buys: under face-tracking the camera-frame bearing
exceeds the matcher's own 1.236° tolerance in a **median 2.54 s**, while the
body-frame net displacement at 300 s is a median **4.78°** with **0 of 332 stores past
the 49° out-of-frame bound**. The remembered *direction* survives five minutes; the
remembered *match key* is gone in under three seconds.
