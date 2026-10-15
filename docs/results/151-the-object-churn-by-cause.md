# Results 151 — the object churn, by cause

Brief: `docs/tasks/151-the-object-churn-by-cause.md`. Box: gx10-1.

This file is opened by the **measurement section below**, which is a READ: no
source edit, no restart, no deploy, no pytest. The brief's other items are not
answered here.

---

## Section M — bearing staleness under real head motion (2026-10-09, gx10-1)

**Measured 2026-10-09 22:35Z–22:45Z**, store clock read in the same calls as
the numbers. Store opened **read-only**
(`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`, `PRAGMA
query_only=1`). Artefacts: `~/bench-archive/task151-measure-20261009/`
(`measure.py`, `timetostale.py`, `denominator.py` and their `-out.txt`,
`sha256sums.txt`). No bearing, yaw, box or landmark VALUE appears here; only
distributions, quartiles and counts.

### M.0 The answer in one line

**A remembered object bearing does not survive 60 seconds. With the head
following a face it goes stale, by the matcher's own 1.236° tolerance, at a
median of 2.54 s (p25 0.98 s, p75 7.49 s, n = 338; 94.1% of all stores are
stale inside 60 s and 90.2% inside the 22.8 s forget horizon). `OBJECT_TTL_S`
is therefore not the lever: the TTL is 24x longer than the quantity it is
supposed to bound.**

### M.1 The premise that made this task — now dated in both halves

`perception/persistence.py:227-262` (read 22:3xZ) says the alternative "cannot
be measured on this slice: there is no base, no body pose feed and no object
detector". Both of the two that matter now exist:

| | | |
|---|---|---|
| object detector | `entities` `kind='object'` | **78,969** rows, 30 labels (read 22:31Z; the brief's 78,967 at 22:2xZ — it moves) |
| body pose feed | `ledger` `source='gateway'`, `event='body.pose'` | **689,176** rows all-time |

`OBJECT_TTL_S = 60.0` is at **`persistence.py:263`**, not :262.

**The pose feed's shape is the instrument's main limit and it is stated here
rather than only in the script.** `brain/body/telemetry.py:36-43` (read 22:4xZ):
a `body.pose` ledger row is written **once per CHANGE of `moving`**, never once
per frame. So the head-yaw record is a **step function sampled at motion
edges**:

* `yaw_at(t)` is **exact** whenever the last edge at or before `t` was a STOP
  edge (the head is held there) and is the **pre-move** yaw while a move is in
  flight. Every distribution below is reported twice where it matters: over all
  samples, and over the subset with **both endpoints held**, which is exact.
* the **excursion** summed over edges is a **LOWER BOUND** on the path the head
  actually took: a sweep away and back inside one `moving=true` segment leaves
  no edge.

`state.body_pose` is replaced on every frame and keeps no history, so the edge
rows are the only record that exists.

### M.2 The regimes, bounded and named

Every bound is an **ISO-`T` string**. Rates are per hour of the window.

| | window (UTC) | body.pose edges | edges/h | head in motion | object.enter | enters/h |
|---|---|---|---|---|---|---|
| **R2 the head follows him** | `16:13:15Z`–`18:00:00Z` 2026-10-09 | 10,678 | 6,002 | **16.3%** of 6,405 s | 338 | **190.0** |
| **R1 named-Follow dropping every frame** | `00:00:00Z`–`16:13:15Z` 2026-10-09 | 10,083 | 622 | 7.6% of 58,395 s | 1,799 | 110.9 |
| **R3 head still** | `18:00:00Z`–`23:00:00Z` 2026-10-09 | **2** | 0.4 | **0.0%** | 92 | 18.4 |
| **R4 the brief's day** | all of 2026-10-06 | 31,647 | 1,319 | 9.0% of 86,400 s | 3,784 | 157.7 |

R2's boundary is read from the store, not from memory: the last
`social.gaze_policy` row of the day is **16:12:41Z** and there is none after
it, which is what both gaze knobs at 0 looks like — the policy module off,
`Follow(None)`, every face frame passing. **The brief's phrase "`gaze_relay`
policy was `follow` … from ~16:13Z" is wrong in its mechanism**: `follow`
policy rows ran all day (64 of them, 00:33:45Z–16:12:41Z) while frames were
being DROPPED; the regime in which the head actually tracks him is the one with
NO policy row.

R2 ends at 18:00Z because the head stopped: 1 edge in hour 18, 0 in 19, 1 in
20, 0 in 21 and 22. **There is no window in this store in which the head
tracked a face for longer than R2's 1 h 47 m.** That is the whole of the live
tracking regime and it is bounded here as such.

### M.3 Item 1 — the gap side (quartiles, not just the median)

Two different quantities, both reported, because the brief's figure and this
task's question are not the same interval:

* **gap enter→enter** — consecutive `object.enter` rows of one label. The
  brief's definition.
* **gap last-sighting→enter** — `entities.last_seen` of the previous key to the
  `object.enter` `at` of the next. **This task's definition**: the elapsed time
  between the last sighting of the old key and the first of the new.

| regime | defn | n | p25 | **p50** | p75 | p90 | max |
|---|---|---|---|---|---|---|---|
| **R4 2026-10-06** | enter→enter | **3,757** | 20.64 | **57.59** | 148.35 | 432.93 | 70,813 |
| R4 | last-seen→enter | 2,718 | 15.64 | 51.22 | 132.02 | 448.17 | 70,813 |
| **R2 head follows him** | enter→enter | 322 | 41.85 | **101.11** | 214.89 | 391.33 | 3,286 |
| R2 | last-seen→enter | 223 | 32.83 | 71.37 | 166.13 | 321.47 | 3,286 |
| R1 explore | enter→enter | 1,776 | 25.60 | 64.81 | 150.79 | 385.86 | 51,710 |
| R1 | last-seen→enter | 1,262 | 20.21 | 58.53 | 130.62 | 409.44 | 51,682 |
| R3 head still | enter→enter | 78 | 107.18 | 504.44 | 2,304 | 6,353 | 14,102 |
| R3 | last-seen→enter | 20 | 344.87 | 897.54 | 2,513 | 8,036 | 14,102 |

**The brief's 57.59 s at n = 3,757 is VERIFIED exactly** (same day, same
definition). Its p90 of 434.27 s reads **432.93** here, 0.3% apart — an
interpolation or `ts`-vs-`$.at` difference, not a disagreement. Key collisions
in every window: **0** (`obj:<label>:<n>` keys did not repeat), so the
`entities.last_seen` join is sound; pairs dropped for a missing or later
`last_seen` are counted in the script's output (R4: 1,039 of 3,757).

**The forget horizon, 22.8 s, is VERIFIED from the rows rather than assumed.**
`object.enter` carries `persistence` at admission: p50 **0.4810** across all
four regimes (R4 n = 3,784, R2 n = 338), so `(0.4810 − OBJECT_FORGET_TH 0.10) ×
OBJECT_TTL_S 60` = **22.9 s** (p25 20.8 s). `OBJECT_FORGET_TH` is at
`persistence.py:215`.

### M.4 Item 2 — the head side over those same intervals

Net displacement and total excursion are reported separately, because a head
that sweeps away and back has a small net and a large excursion.

| regime | n | quantity | p25 | p50 | p75 | p90 | max | > 1.236° |
|---|---|---|---|---|---|---|---|---|
| **R2** | 223 | net \|Δyaw\| | 1.74 | **3.89** | 8.56 | 15.98 | 48.80 | **81.6%** |
| R2 | 223 | edge excursion | 20.70 | **53.02** | 113.47 | 277.10 | 2,685 | 96.0% |
| R1 | 1,262 | net \|Δyaw\| | 0.34 | 8.21 | 44.16 | 91.51 | 92.39 | 65.5% |
| R1 | 1,262 | edge excursion | 48.90 | 115.99 | 275.69 | 700.62 | 38,715 | 89.6% |
| R4 | 2,717 | net \|Δyaw\| | 1.16 | 7.60 | 18.88 | 48.40 | 92.41 | 74.6% |
| R4 | 2,717 | edge excursion | 23.84 | 92.11 | 214.29 | 582.46 | 44,858 | 91.2% |
| **R3 head still** | 20 | both | 0.00 | 0.00 | 0.00 | 0.00 | **0.00** | **0.0%** |

Degrees. Both endpoints held (yaw exact) on 108 of 223 in R2, 1,264 of 2,717 in
R4, **20 of 20** in R3. The **net/excursion split is the measurement's own
point**: in R2 the median gap carries 3.89° of net displacement and **53.02° of
travel** — the head goes away and comes back, which is what tracking a face in
front of the robot looks like, and it is why a remembered direction is still
roughly right while a remembered MATCH KEY is long gone.

### M.5 Item 3 — the join, at 60 s and at 300 s

Sampled at **every `object.enter` instant** in the regime: the instants at which
a bearing is actually written. A uniform 5 s grid is run as the control and is
in `measure-out.txt`; it is strictly SMALLER (R2 60 s grid p50 2.37° against the
enter-weighted 3.60°), i.e. the enter-weighted sample is not an artefact of
weighting and the stores land on the busier part of the record.

Thresholds, all read this hour: **1.236°** is `OBJECT_MATCH_BEARING_DEG`
(`persistence.py:341`), the matcher's own bearing tolerance, used at
`objects.py:408` as `delta <= OBJECT_MATCH_BEARING_RAD and self._same_size(...)`.
**49°** is half the documented 98° HFOV (`objects.py:66-70`): past it the object
has left the frame, which is when a DIRECTION PHRASE is wrong. **10°** is a
labelled PROXY for the IoU clause (`objects.py:410`, `iou >= 0.25`) on a wide
object — `_match`'s own docstring at `:391-396` says a 39°-wide shelf survives
"several degrees" and a 2°-wide bottle does not — it is not a constant in the
source and is not quoted as one.

**Net |Δyaw| accumulated over the horizon, per 1,000 stores:**

| regime | horizon | n | p25 | p50 | p75 | p90 | max | >1.236° | >10° | >49° |
|---|---|---|---|---|---|---|---|---|---|---|
| **R2** | 60 s | 332 | 1.26 | **3.60** | 8.39 | 15.65 | 33.77 | **75.0%** | 19.9% | **0.0%** |
| **R2** | 60 s, both held (exact) | 199 | 0.97 | 2.98 | 7.32 | 13.35 | 32.74 | 68.8% | 17.6% | 0.0% |
| **R2** | 300 s | 332 | 2.08 | **4.78** | 9.19 | 14.69 | 36.10 | **84.0%** | 22.9% | **0.0%** |
| **R2** | 300 s, both held | 205 | 2.17 | 4.63 | 9.00 | 13.83 | 30.62 | 83.9% | 21.5% | 0.0% |
| R1 | 60 s | 1,762 | 0.24 | 6.65 | 47.46 | 91.46 | 92.98 | 62.1% | 46.6% | **24.2%** |
| R1 | 300 s | 1,762 | 1.81 | 19.92 | 59.45 | 91.38 | 92.39 | 75.8% | 57.8% | **27.4%** |
| R4 | 60 s | 3,655 | 1.43 | 7.79 | 24.13 | 72.53 | 92.35 | 76.3% | 43.5% | 14.9% |
| R4 | 300 s | 3,655 | 2.60 | 9.78 | 28.29 | 68.87 | 92.45 | 81.7% | 49.5% | 13.8% |
| **R3 head still** | 60 s and 300 s | 85 | 0.00 | 0.00 | 0.00 | 0.00 | **0.00** | **0.0%** | 0.0% | 0.0% |

**And the headline quantity, TIME UNTIL STALE** — for each store, the first
instant at which the accumulated |Δyaw| exceeds the threshold. Censored samples
(the window ends first) are counted and never folded into a percentile:

| regime | threshold | crossed | p25 | **p50** | p75 | p90 | ≤22.8 s | ≤60 s |
|---|---|---|---|---|---|---|---|---|
| **R2 head follows him** | **1.236°** | 334/338 (98.8%) | 0.98 | **2.54 s** | 7.49 | 19.41 | **90.2%** | **94.1%** |
| R2 | 10° (proxy) | 330/338 | 16.00 | 65.12 | 255.04 | 538.27 | 28.4% | 46.2% |
| R2 | 49° | 15/338 (4.4%) | 918 | 985 | 1,067 | 1,117 | 0.0% | 0.9% |
| R4 2026-10-06 | **1.236°** | 3,766/3,783 | 1.28 | **3.65 s** | 16.57 | 33.40 | 81.9% | 93.4% |
| R4 | 10° | 3,750/3,783 | 5.29 | 17.88 | 50.50 | 171.62 | 56.6% | 76.8% |
| R4 | 49° | 3,649/3,783 | 27.20 | 801.79 | 7,527 | 12,074 | 21.7% | 35.3% |
| R1 explore | **1.236°** | 1,798/1,799 | 2.02 | **14.73 s** | 29.92 | 57.60 | 63.8% | 90.3% |
| R1 | 49° | 1,593/1,799 | 8.85 | 25.05 | 91.59 | 993 | 41.0% | **63.1%** |
| **R3 head still** | all three | **0/85** | — | — | — | — | 0.0% | 0.0% |

### M.6 The control that makes it causal — and the denominator

The low churn under a still head is not "the detector stopped". The denominator
is `tick_summary.stage_counters.objects.detections`, which is **CUMULATIVE
SINCE PROCESS START** (runs 6,555 → 6,779 over four consecutive one-minute
rows), so the window's value is a reset-aware **DELTA**, never a `SUM()`:

| regime | detections (delta) | detections/s | object.enter | **new keys per 1,000 detections** |
|---|---|---|---|---|
| **R2 head follows him** | 27,391 | **4.28** | 338 | **12.34** |
| R4 2026-10-06 | 238,797 | 2.76 | 3,784 | 15.85 |
| R1 explore today | 95,865 | 1.64 | 1,799 | 18.77 |
| **R3a head still, pre-restart** | 38,710 | **4.14** | 63 | **1.63** |

R3a is `18:00:00Z`–`20:36:00Z`, cut short of the `objects.rehydrated` row at
`20:36:14Z` so no counter reset falls inside it. **R2 and R3a run the same code
against the same room at essentially the same detection rate (4.28 against 4.14
detections/s) and differ by a factor of 7.6 in re-minting per detection. The
only thing that differs is whether the head moved.** `admitted` is a cumulative
counter too and its reset-free delta is an independent witness for the enter
count: R2 513−175 = **338** against 338 rows, R3a 61 against 63, R4 3,771
against 3,784.

**R3's 983 `object.leave` rows are not churn and are not quoted as a rate**:
all 983 land in the single 20:30 bucket, immediately after the
`objects.rehydrated` at `20:36:14Z` — a boot rehydrated the 1,000-row cap and
983 of them decayed away at once. That is also where the all-time surplus comes
from (114,034 leaves against 79,001 enters).

### M.7 The verdict the ruling needs

1. **A remembered bearing does not survive 60 s, and does not survive 22.8 s
   either.** Under the one regime in which the head tracks him, the median
   bearing is falsified by the matcher's own tolerance in **2.54 s**.
2. **`OBJECT_TTL_S` is not the lever.** 60 s and 300 s are, for the matcher,
   the same answer: 75.0% of stores are past 1.236° at 60 s and 84.0% at
   300 s, and 90.2% were already past it before the 22.8 s forget horizon
   arrived. Raising the TTL to 300 s would keep rows alive whose bearing stops
   matching in ~2.5 s, which buys more rows and no more matches.
3. **The frame is the fault, but not the one the brief names.** `_match`
   (`objects.py:402-419`) compares `entity.bearing`, which is radians in
   `IDENTITY_TF`, i.e. the CAMERA's own frame
   (`ObjectEntity.bearing`, `:254`), and rehydration reads it back from the
   camera-frame `yaw` column (`:641`). The frame-invariant angle
   **`body_yaw_deg` is computed, written to the row (`:809`, `:821`) and never
   read back by perception at all.** That is the lever: a matcher on an angle
   that does not move when the head moves.
4. **The note's seam is honoured by that, exactly as written.** The note says
   300 s becomes honest again "for entities that carry" a frame-true position.
   `body_yaw_deg` is such a position for 48,910 of 78,969 rows today, and the
   measurement says what the longer memory would be worth: in R2 the net
   |Δyaw| at 300 s is p50 4.78° and **0 of 332 stores exceed 49°**, so a
   remembered DIRECTION survives five minutes under face-tracking. Under
   synthetic explore it does not (R1: 24.2% past 49° at 60 s, 27.4% at 300 s),
   so a 300 s memory is honest only on the body-frame angle and only while the
   head is doing the tracking, never on the camera-frame `yaw`.

### M.8 What the data cannot answer

* **The excursion figures are lower bounds**, by the one-row-per-`moving`-edge
  shape of the feed. Motion inside a single moving segment is invisible, so
  "53.02° of travel in the median R2 gap" is a floor on the travel, not the
  travel.
* **Nothing here measures a BASE translation**, which is what the note's
  derivation was actually about. There is still no base pose feed; the hexapod
  has not walked in this store's history. The note's reasoning about a moving
  base is neither confirmed nor refuted — it is simply a different question,
  and the head turns out to falsify the bearing long before a base could.
* **The face-tracking regime is 1 h 47 m long and happened today.** n = 338
  stores. It is not a week of behaviour and is not quoted as one. R4 is a full
  day at n = 3,784 but under synthetic explore, which is a different regime and
  is reported as one.
* **R3 (head still) is a distribution over a motionless head and is therefore
  not evidence about head motion.** It is reported only as the control for the
  causal claim in M.6, and its 0.0% figures are a property of the window, not a
  finding about bearings.
* **The IoU half of `_match` is not measured.** Its falsification threshold is
  the object's angular width, which lives in the bbox, and the ACL admits no
  box column (`objects.py:241-246`), so no stored row can be replayed through
  it. The 10° column is a labelled proxy and nothing is concluded from it alone.
* **The 1.236° threshold is a MATCH criterion, not a perceptual one.** It says
  the matcher will not recognise the row, which is the churn. It does not say
  the robot would point in the wrong direction; that is the 49° column.

### M.9 Corrections to the brief and to brief 151's trap list

* **`docs/results/151-the-object-churn-by-cause.md` did not exist on origin.**
  `git cat-file -t origin/main:docs/results/151-the-object-churn-by-cause.md`
  → *"path … does not exist in 'origin/main'"* (22:4xZ). This file is new.
* **Trap 8 ("`yaw_frame` is wrong on 48,906 of 78,967 rows", brief
  `151:556-566`) does not hold as stated.** The census reproduces (`body`
  **48,910**, `''` 29,971, `head_camera` 88, of 78,969 — the brief's figures one
  read earlier), but the row carries **two angle columns and two frame
  columns**, and the contract assigns each label to its own angle in so many
  words: `brain/row_keys.py:1000-1001` (read 22:4xZ) — *"`frame` beside it stays
  `head_camera` for ever and describes `bearing_rad`"*. `entities.frame` reads
  `head_camera` on **78,969 of 78,969** rows, and `yaw_frame` describes
  `body_yaw_deg`. The one live consumer reads them that way:
  `brain/body/look.py:235-239` takes `body_yaw_deg` when `yaw_frame == 'body'`
  and `yaw_deg` otherwise. The flag is not lying; the real frame fault is M.7
  item 3, that the MATCHER never consults the body-frame angle.
* **`OBJECT_TTL_S` is `persistence.py:263`**, not `:262`.
* The brief's p90 gap of 434.27 s reads **432.93** by this script; its 57.59 s
  p50 and n = 3,757 reproduce exactly.
* "`body.pose` rows, 117 in 90 s while the head tracks a face" is the right
  order of magnitude and under the mean: R2 runs 10,678 edges in 6,405 s =
  **150 per 90 s on average**, and the **busiest 90 s window holds 402** (415 on
  2026-10-06).
* **The SQLite bound trap was driven both ways on this store, as the brief
  requires.** `ts >= datetime('now','-15 minutes')` returned **20,763**
  `body.pose` rows with `min(ts)` = `2026-10-09T00:00:02.631Z` — everything
  since midnight — against **0** for
  `ts >= strftime('%Y-%m-%dT%H:%M:%SZ','now','-15 minutes')`, with an all-time
  control of 689,176. The two literals printed side by side:
  `2026-10-09 22:17:19` against `2026-10-09T22:17:19Z`. Every bound in every
  script here is the ISO-`T` form.

---

## THE LANDING RATE, READ — AND IT DOES NOT ESTABLISH THE FIX, IN EITHER DIRECTION

Read 2026-10-10 01:58Z on the boot the fix landed on (`tick_started`
**00:28:43.944Z**), from `tick_summary.stage_counters.objects`, which is cumulative
per process and therefore bounded by that boot. The priors are section M's:
**12.34** new keys per 1,000 detections with the head tracking, **1.63** with it
still.

| regime | window | enters | detections | per 1,000 | its prior |
|---|---|---|---|---|---|
| empty room | 00:28:43 → ~01:42 | **0** | 9,087 | **0.00** | floor **1.63** |
| presence | ~01:42 → 01:58 | **72** | 4,082 | **17.64** | baseline **12.34** |
| (mixed, for scale) | whole boot | 72 | 13,169 | 5.47 | — |

The regimes separate cleanly and were not chosen to: **every one of the 72 enters
falls after 01:42:28**, the first `person.enter` of the boot, and the 74 minutes
before it produced **zero** against 9,087 detections. The presence window is real
motion, not a label: **536 `body.pose` edges with 268 at `moving=1`**, and the gaze
relay reads `passed 2399, dropped 0, synthetic 0` — the head was tracking a face
throughout.

### Why this is not evidence, and I am not going to quote either half of it

**The two numbers move in OPPOSITE directions against their priors.** The empty-room
regime is **below** its floor (0.00 against 1.63) and the presence regime is **above**
its baseline (17.64 against 12.34). An effect does not do that. **A confound does**,
and the confound is identifiable: the priors were measured on a different day, in a
different scene, with a different set of objects in view. What churns is *which
objects are visible*, and neither window controls for it.

Two further reasons the presence figure in particular cannot carry a verdict:

1. **n = 72 enters over 15 minutes**, against section M's baseline of n = 338 over
   1 h 47 m. 
2. **The activity is not the same kind.** This window holds **7 `person.enter` and 6
   `person.leave` in fourteen minutes** — people arriving and leaving, so the scene
   itself is changing and genuinely-new objects are entering view. A new object is a
   correct mint. The fault the fix removes is a *re-mint of an object already known*,
   and nothing in these counters separates the two.

**If the fix were inert, the empty-room regime should read ≈1.63 and it reads 0.00** —
which says the scene differs from the baseline's, not that the fix works. The same
difference is free to be carrying the presence figure the other way.

### What would actually measure it

**The same scene, with and without the fix** — the only comparison the confound does
not reach. Three routes, in order of what they cost:

1. **A replay with objects in it.** Unavailable: both committed sequences are
   2026-09-13, `replay.py:615-620` puts the object rules in the explicitly
   unassertable list, and the artefacts read `object.leave` 0 on both. Noted in this
   file's §5 already.
2. **A/B on one physical scene**: hold the room constant, run a window on the fix,
   revert the one comparison and run another. That is two gated perception restarts
   and a scene nobody walks through, which is Ryan's room and therefore his to lend.
3. **Separate re-mints from true first sightings in the counters.** `object.enter`
   latches once per key (`objects.py:457-463`), so an enter *is* a fresh key — but
   nothing records whether that key names a thing already in the room under another
   key. **That is the instrument this measurement actually needs, and it does not
   exist.** A `re_mint` counter incremented where a key is minted for a label the
   model already holds would make every future version of this question answerable
   in one read. Recommended, not built, and not in this task's ruling.

**So: the fix is landed and proven frame-true** (`bearing_frame: 'body'`, derived from
whether the stage holds a pose, `objects.py:1122`), **its reverse-apply red
demonstrates it changes the behaviour it was built to change** — two real shelves 20°
apart in the room were merged into one row before it and are refused after — **and its
effect on the live churn rate is unmeasured.** Those are three different claims and
only the first two are supported tonight.

---

## STEPS 4 AND 3 — BUILT 2026-10-14 (gx10-1)

**Provenance:** figures marked **[M]** were measured by this session on the live
box; **[A]** by the agent that built the change, in `/dev/shm/hx151` against a
real `Store.open` temp database. Nothing here is relayed from the other box.

### 4.0 THE BRIEF'S OWN §4 IS DEAD BY RULING, AND THIS SECTION DOES NOT IMPLEMENT IT

Task 151 §4 is headed "THE SMALLEST CHANGE" and recommends `OBJECT_TTL_S`
60.0 -> 300.0 as one constant in one file. **It is not implemented and the
constant is untouched** (`persistence.py:263` still `60.0`; `git diff` on that
file 0 lines **[M]**). Three records refute it and the planning session ruled on
them: §M.7 above ("`OBJECT_TTL_S` is not the lever"; 75.0 % of stores are past
the matcher's own 1.236 deg tolerance at 60 s and 84.0 % at 300 s, so the two
values are the same answer); CLAUDE.md's correction dated 2026-10-09 23:30Z;
and the ruling of 2026-10-10 02:01Z, "the TTL is not ruled on it". The live
items are the two below, step 4 before step 3 by that ruling's order.

### 4.1 STEP 4 — the `re_mint` counter, and the reading the ruling left open

Ruled: *"a `re_mint` counter and row, incremented where a key is minted for a
label the model already holds under another key (the fault, as distinct from a
first sighting)"*.

Names, declared in BOTH `row_keys` modules (held equal by
`test_the_two_keys_modules_agree`): event `object.re_mint`, counters `re_mints`
and `re_mints_rehydrated`, stage path `objects` (asserted dot-free, because a
dotted stage key is unreachable by `json_extract('$.stage_counters.a.b.c')`
for ever).

**THE JUDGEMENT CALL, AND ITS EVIDENCE.** "A label the model already holds" is
read over the model's own per-label key ledger, **not** over `self.entities`.
The reason is the dominant cause itself: `tick()` deletes the entity BEFORE
minting, so a test of `self.entities` reads ZERO on exactly the fault the
counter was ruled to measure. This is demonstrated, not argued — reverse-apply
arm **4c** restores the `self.entities` reading and the ruled drive goes RED at
`assert 0 == 1` **[A]**. A plausible reading of the ruling would have shipped a
counter that reports nothing.

**TWO AXES, BECAUSE ONE OF THEM DOES NOT SEPARATE WHAT I SAID IT DID.** I
asked whether the first minute after a restart (re-mints over freshly adopted
rows) was separable from sighting-driven re-mints and said `held` would do it.
**It does not, and that is my error.** `held` is live-vs-forgotten: a row
adopted by `_rehydrate_once` IS live in `self.entities`, so `held` reads TRUE
for a rehydration re-mint and TRUE for a matcher refusal of a row this process
watched. The second axis is `prior_sighted` — whether any PRIOR key for the
label was ever SIGHTED by this process, set in `sight()` after the mint and
deliberately not by `adopt()`, because a rehydrated row is a key the model
holds and not a thing it has looked at. So:

* `prior_sighted False` + `prior_keys >= 1` -> every prior key came from the
  store -> **rehydration-driven**;
* `prior_sighted True` -> this process saw a prior key itself -> sighting-driven,
  which `held` then splits into the matcher refusal (§M's arm) and the
  forget-then-redetect (§1.3's arm).

`re_mints_rehydrated` carries that subset on `tick_summary` and `/api/health`;
`re_mints` keeps its meaning as the TOTAL. Driven by
`test_held_does_not_separate_a_rehydration_re_mint_and_prior_sighted_does`,
which asserts `held` equal and true on both arms and the counters `(1,1)`
against `(1,0)` **[A]**.

**The first-sighting arm is the one a naive counter fails.** Three labels seen
six times each gives 3 keys, 18 sightings and `re_mints == 0`; a counter on
every mint reads 3 there, which is the number of classes the detector saw and
not a fault at all **[A]**.

### 4.2 STEP 3 — the object row's two angles from one moment

Ruled: *"the object row's two angles come from ONE moment, the sighting's pose
carried with the bearing (as the person row does)"*.

`ObjectsStage.entity_rows()` read the CURRENT pose and paired it with the
bearing of the entity's LAST SIGHTING, so a heartbeat write after a head turn
put today's head yaw beside a bearing taken at another one and called the
difference `body_yaw_deg`; `_rehydrate_once` then read that row back as "the
pose that applied when this bearing was taken", so the rehydrated arm inherited
it. `entity_rows()` now reads no pose at all and takes all three values off the
entity; `ObjectEntity` carries `head_pose_age_s` beside `head_yaw_deg`.

`room.py:_objects()` was carried too, slightly beyond the ruling's literal
text, because that method's own comment IS the invariant ("the pose half moves
with the entity row, or this fold and that row would be two readings of one
object in two frames") — leaving it would have CREATED the disagreement step 3
closes.

**THE COLUMN SET IS BYTE-IDENTICAL** — `git diff` over `store/acl.py`,
`schema.sql`, `store/migrations` and `persistence.py` is 0 lines **[M]**. Nine
keys, same order; only which pose goes into three of their values changed. A
before/after read of the live rows is therefore readable across the restart.

Two intended consequences, both tested: `body_yaw_deg` no longer changes on a
pan, so the heartbeat writes fewer DISTINCT rows; and an object last seen while
the body was not reporting keeps all four pose columns NULL with
`yaw_frame: head_camera` even after the body starts reporting, because a pose
that arrived afterwards is not the pose that bearing was taken at.

### 4.3 THE HEALTH READ WAS A 3.8-SECOND SCAN, AND NO VALUE TEST COULD SEE IT

The counter reaches `/api/health` through `_perception_health` (nested, so
`HEALTH_WRITES` is untouched). Its first form read perception's newest
`tick_summary` with `json LIKE '%"event": "tick_summary"%'`. Measured by me on
the live store, 1,621,678 ledger rows, **both forms returning the same id [M]**:

| predicate | time | plan |
|---|---|---|
| `json LIKE '%"event": "tick_summary"%'` | **3838.61 ms** | `SEARCH ledger USING INDEX ledger_source_event_id (source=?)` + `USE TEMP B-TREE FOR ORDER BY` |
| `json_extract(json,'$.event') = ?` | **0.24 ms** | `SEARCH ledger USING INDEX ledger_source_event_id (source=? AND <expr>=?)` |

16,000x. `ledger_source_event_id` is an EXPRESSION index on
`(source, json_extract(json,'$.event'), id DESC)`, which a `LIKE` over the json
TEXT cannot use, so the query filtered on `source` alone and sorted a temp
B-tree over every perception row in the store. A 30 s cache hid it in testing:
one poll in thirty cost 3.8 s rather than every poll, which is a 3.8 s
`/api/health` either way. The cache is kept on CADENCE grounds only
(`tick_summary` is written once a minute) and its comment now says outright that
it is not what makes the read cheap.

**THE STORE ALREADY EXPRESSED THIS AND THE FIX IS ONE KEY.**
`store.py:92-94`'s `_EXPR_COLUMNS` maps `("ledger","event")` to
`json_extract(json, '$.event')`, and the comment four lines above it warns that
a caller-supplied path "would lose the index silently" **[M]**. So the tool
existed, documented the exact hazard, and the first form reinvented the
predicate wrongly — the "a check a tracked tool can already answer is not
retyped" rule, from the inside.

**THE PIN IS ON THE PLAN, NOT THE VALUE**, because the answer was right the
whole time: with the `LIKE` restored, the value test and the `/api/health`
contract test both stay GREEN and only the plan test reds **[A]**. It wraps the
store's own connection for the duration of the real `_object_counters()` call,
EXPLAINs the statement the reader actually issued (never a retyped copy, which
would be a second spelling free to drift), asserts the index present in
`sqlite_master` first so the plan is not read on a store with nothing to use,
plants a DECOY perception row with a higher id so the event half is doing work,
and EXPLAINs the rejected `LIKE` form on the same connection as a control — so
the two plan assertions are shown to tell an indexed plan from an unindexed one
rather than passing on everything. No wall-clock arm: on a one-row temp store
both forms answer in microseconds, and that absence is written into the test's
docstring so it is not read as an oversight.

### 4.4 REVERSE-APPLY: SEVEN ARMS, NONE EXITED 0 [A]

Step 4: **4a** increment and record removed -> 5 RED; **4b** `adopt()` no
longer registers the label -> 1 RED (the 78,967-durable-row arm); **4c** "holds"
read off `self.entities` -> 1 RED, the false zero on the dominant cause;
**4d** `adopt()` also marks the label sighted -> 2 RED (`assert True is False`,
the two axes collapsed); **4e** the rehydrated subset never increments -> 2 RED.
Step 3: `entity_rows` reverted to the current pose -> 2 RED (`assert 20.0 ==
0.0`, "two angles from two moments on one row"); `room.py:_objects` reverted ->
1 RED ("two readings of one object in two frames").

### 4.5 WHAT THIS DOES NOT ESTABLISH

The landing rate. Step 4's own ruling says the read "rides the same
face-tracking window as step 2's rate", and a Follow window needs a face
present: at the time of writing `social.moment` reads `policy='explore'`,
`best_who=None` and 42 focus entries all 0.0, with the robot asleep at depth
1.0 **[M]**. So the counter is live and unexercised by Ryan's own room until he
is in it — the same precondition as decision 68 and the `clamped_ticks` window.
Three queue items, one precondition, and it is not one this session can
manufacture. The first `tick_summary` after the restart will carry re-mints over
freshly adopted rows; `prior_sighted=0` is that arm and is the one to read
first, not noise to discount.

## THE LANDING RATE, READ AGAIN 2026-10-15 — AND IT IS INDISTINGUISHABLE FROM PRE-FIX

The 2026-10-10 read could not carry the question because its two regimes were
16 minutes and 74 minutes long. This one has **14.5 hours and 213,410
detections** on one perception process (`tick_started
2026-10-14T16:56:18.067Z`), with Ryan in frame for all of it.

| window | detections | `object.enter` | per 1,000 |
|---|---|---|---|
| 16:56:18Z → 20:59:34Z | 61,392 | 1,221 | **19.89** |
| 20:59:34Z → 07:26:12Z | 152,018 | 2,414 | **15.88** |
| whole process | 213,410 | 3,635 | **17.03** |

**Against section M's priors, the same quantity measured the same way:**

    R3a head still        1.63        R2 head follows him   12.34
    R4 2026-10-06        15.85        R1 explore today      18.77
    today                15.88 .. 19.89

**Today falls between R4 and R1 — the two long mixed-presence windows — and is
not distinguishable from either.** R2's 12.34 is a short specific regime, and
R3a's 1.63 floor has **no comparable window here at all**, for the reason in
the next paragraph. So the read still does not establish the fix; but unlike
2026-10-10 the reason is no longer a weakness in the measurement. **The
quantity has not moved.**

### The counter is sound, and I checked it rather than assuming it

`counters.admitted` increments once per emitted `object.enter` event
(`objects.py:1322-1328`), which is exactly what section M counted. Over
20:59:34Z → 07:26:12Z the counter's delta is **2,414** and the `object.enter`
rows in the ledger over the same window number **2,414** — exact agreement, so
the figures above are comparable to the priors and not to a different stage.

### A LABEL I GOT WRONG, CAUGHT BEFORE PUBLISHING

I first called 16:56Z → 21:00Z the **empty-room** regime, to compare it against
the 1.63 floor — by inference from "he arrives about 21:00Z" and nothing else.
It is not empty. Queried:

    person.enter, 16:56:18Z → 21:00:00Z : 18 rows
      by hour: 16 -> 1, 17 -> 2, 18 -> 4, 19 -> 5, 20 -> 6
    his voice/web turns in the window   : 8, 19:22:56Z .. 19:37:30Z
    body.pose rows 18,368, moving=1 on 9,183

**Somebody was present in every hour and the head was tracking throughout, so
this process has no empty-room regime and the 1.63 floor cannot be tested
against it.** That is the same unmeasured premise that produced six hours of
"nobody in frame" reports on 2026-10-14, caught this time by running the query
before writing the sentence rather than after being contradicted.

### `re_mints` is NOT comparable to `admitted`, and the ratio is why

    re_mints 13,665 over the process -> 64.03 per 1,000 detections
    admitted  3,635                  -> 17.03 per 1,000 detections

`re_mints` exceeds `admitted` by 3.8x, which is impossible if both counted
mints. They count at different stages: `re_mints` increments in the MODEL on
every mint for an already-held label (`objects.py:552-557`, `if prior:`), while
`admitted` increments in the PUBLISHER, per emitted row, downstream of a
cadence gate that discarded **575,766** ticks (`skipped_cadence`) against
48,491 runs. **A rate built from the two together would be two denominators
wearing one name**, so only `admitted/detections` is compared with the priors
above, and `re_mints` is reported as its own quantity.

That quantity is the one step 4's ruling asked for, and it is substantial:
**13,665 re-mints in 14.5 hours**, with `re_mints_rehydrated` 17 and
`rehydrated` 1,000. The fault the counter was built to measure is firing
constantly, which is consistent with a landing rate that has not moved.
