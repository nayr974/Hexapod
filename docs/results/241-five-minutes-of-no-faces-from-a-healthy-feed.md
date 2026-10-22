# 241: five minutes of no faces from a healthy feed

Box: **gx10-1**. Steps 0, 1 and 2 by a read-only agent (`read241`), 2026-10-22
08:2x-08:5xZ (`date -u` read in the same calls as the sentences below). Steps
3-5 are a separate build agent's. Serves `docs/architecture/personality.md`
section 2.1 (the room model's honesty about absence).

**This is a read, so no audit row moved and none should.** No row of
`personality.md` moved: nothing was built, deployed or restarted, and the
robot's behaviour is unchanged by these three steps. The 2.1 row's annotation
belongs to the landing that ships step 3's two instruments, not to this read.
What this read changes is the *premise* 2.1's next annotation stands on, and
two of brief 241's own premises are corrected below.

Store read-only throughout:
`sqlite3 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'`. Code read
from the live tree `/home/ryan/Repos/Hexapod`; records from `origin/main`
(`cf31e52a`). Box rebooted 2026-10-22T08:16:32Z, perception `tick_started`
08:21:07.124Z, so every "now" figure is bounded on both sides by that boot's
markers.

**PROVENANCE OF THE PREMISE THIS READ REFUTES.** Brief 241's sentence that a
frozen-frame stall of the 2026-10-12 kind "looks exactly like this from the
store" is **this box's own**, written in its 2026-10-20 01:52Z report and
carried into the brief by the planning session. It was wrong, and wrong in the
direction that mattered: it told the next reader the store could not settle the
camera question, so that question would have been deferred to a future live
read it never needed. Section 3.2 settles it from rows that were being written
the whole time. Recorded here rather than silently corrected, because a premise
of ours that reaches a brief is a claim like any other.

## 1. The four things to read first

1. **The fault reproduces exactly**, and the 2026-10-20 instance is **four
   times longer** than the amendment says.
2. **No camera freeze, and the store CAN say so.** Brief 241's premise that a
   frozen-frame stall "looks exactly like this from the store" is **refuted**:
   `tick_summary.frames_fresh` / `frames_unchanged` are per-window counters,
   they were recorded throughout, and they read healthy.
3. **Task 140's watcher cannot answer step 1, and never could.** It writes
   **no row per observation** -- by construction, not by configuration -- and
   has written **0 rows of either of its two types, all-time**.
4. **For a zero-face tick on a fresh frame the faces stage writes nothing at
   all**, because `FaceStage`'s six counters reach **no ledger row ever**:
   `FaceStage.describe()` publishes no dict named `counters`, which is the one
   thing `tick.stage_counters`' walk collects. **N = 56 frames** at a measured
   9.41 fresh frames/s (p50, live feed) = **5.95 s**.

## 2. Step 0: the premises, re-read against the tree

### 2.1 What makes the published list empty while the frame is live -- THREE mechanisms, not one

The feed publishes `self.persons.tracker.detected()`
(`perception/src/perception/faces_feed.py:334`), and `detected()` is
`[t for t in self.tracks.values() if t.misses == 0]`
(`perception/src/perception/track.py:1856-1859`) -- tracks that took a
detection **on this tick**. So an empty published list means zero detections
matched on that tick. Three distinct upstream causes produce it, and **the
store cannot tell them apart**:

| # | Mechanism | Site | Counted? |
|---|---|---|---|
| 1 | the detector's network returned no box | `detect_faces.py:372-377` | `faces_seen` += 0 (unreadable, see 4.1) |
| 2 | every box found was **below the pixel floor**, so `detect()` drops it | `detect_faces.py:355-357`, `:377` | **nothing, and the `reasons` are discarded** |
| 3 | boxes admitted but **not `identifiable`** (roll/yaw), so they keep a track and cast no vote | `faces_stage.py:325-327` | **nothing** |

Mechanism 2 is the one with no trace whatever. `FaceDetector.detect` ends
`return found if keep_rejected else [d for d in found if d.admitted]`
(`detect_faces.py:377`), and the live caller passes no `keep_rejected`, so
every rejected box **and the `reasons` list that says why it was rejected**
(`"short side 103.4 px < 116.7"`) is built at `:357` and thrown away in the
same expression. The floor is `MIN_FACE_PIXELS = rescale_px(140.0)` =
**116.67 px** at the decoded 1920x1080 (`pixel_scale.py:187`, derived at
`:183-186`), whose own stated derivation is a face about 0.16 m wide at
**1.14 m**. So a face beyond roughly 1.14 m leaves the pipeline entirely with
`errors 0`, `write_failures 0` and no counter -- which is a live candidate
mechanism for an exchange in which he leans back or stands up, and it is
indistinguishable in the record from mechanism 1.

Mechanism 3 is the brief's "milder form" and matches the 01:26 instance's two
pid-less `tr:` tracks: `identifiable` is set at `detect_faces.py:358-364` from
`MAX_EYE_ROLL_DEG = 45.0` and `MAX_YAW_RATIO = 0.7` (`align.py:68`, `:74`), the
detection keeps its track, and `identify_stage` skips it, so the list is
**non-empty** and `votes` does not advance.

### 2.2 The inline-embed failure path increments NOTHING -- confirmed at the line

The brief quotes `track.py`'s "inline embed failure, no vote at all". The exact
string does not exist; the comment is at **`perception/src/perception/track.py:1715`** and reads:

```
        # else: rules 2, "Inline embed failure" -- no vote at all, not a None.
```

It is a **comment-only `else`** -- there is no `else:` statement under it. The
whole vote census (`votes_seen`, `votes_cleared`, `votes_lost`,
`votes_lost_bands`, `votes_lost_no_candidate`) sits inside
`if det.embedding is not None:` at `track.py:1676-1714`. **So a detection that
arrives at the tracker with no embedding increments nothing, anywhere.** The
sibling comment is `faces_stage.py:325-327`, in `identify_stage`, where the
`continue` for a non-identifiable face likewise increments nothing.

Confirmed from the row side as well as the writer: the walked stage-counter key
list for `persons.tracker` (2.4 and 4.2 below) holds no counter for a detection
without an embedding. The two numbers that WOULD discriminate it --
`faces_seen` against `faces_embedded` -- exist in the process and reach no row
(4.1).

### 2.3 `person.leave`'s 42 s gate -- verified, with a citation correction

`PERSON_TTL_S + PERSON_LEAVE_HOLD_S = 42.0 s` is correct:
`PERSON_TTL_S = 30.0` at **`perception/src/perception/persistence.py:179`** and
`PERSON_LEAVE_HOLD_S = 12.0` at **`perception/src/perception/people.py:179`**.
The brief's citation `people.py:133` is a **comment** that asserts the sum
(`people.py:131-134`), not the code that implements it, and neither constant is
assigned on that line. Cite the two assignments.

### 2.4 What `tick_summary` really carries for faces -- the names are not the brief's

Walked, never guessed. The stage keys under `$.stage_counters` across all
49,363-51,247 `tick_summary` rows all-time:

```sql
SELECT j1.key, COUNT(*) FROM ledger, json_each(json_extract(ledger.json,'$.stage_counters')) AS j1
WHERE ledger.source='perception' AND json_extract(ledger.json,'$.event')='tick_summary'
GROUP BY j1.key ORDER BY j1.key;
```

`faces_feed` (49,363), `gaze` (47,894), `gaze.sink_detail` (47,894),
`gaze.sink_detail.inner` (36), `gist` (49,363), `objects` (49,363), `persons`
(11,703), `persons.ledger` (49,363), `persons.tracker` (49,363),
`persons.tracker.camera_motion` (47,894), `pose` (47,894), `room` (49,363),
`sev` (41,787), `sev.buffer` / `sev.confirm` / `sev.novelty` (41,787 each).
Denominator: 51,247 `tick_summary` rows all-time.

**There is no `faces` key.** Correcting the four names the brief and the
orchestrating session attribute to the faces stage:

| Named as the faces stage's | Where it actually lives | Note |
|---|---|---|
| `bytes_last` | `faces_feed.bytes_last` | the **feed's** last write size, not a detection count |
| `votes` | `persons.tracker.votes` | the tracker's, and only for EMBEDDED detections |
| `targets_built` | `gaze.targets_built` | the gaze stage's |
| `ticks_stale` | `gaze.ticks_stale` | the faces stage's own is `stale_ticks`, and it is on no row |

## 3. Step 1: the window's camera

### 3.1 The watcher writes no row per observation, and has written none ever

The watcher is `brain/src/brain/body/camera_heal.py`, writer
`brain.body.camera_heal`, two declared events (`brain/src/brain/row_keys.py:2778-2779`):
`body.camera_heal_decided` and `body.camera_heal_outcome`.

**Read at the writer:** `observe_step()` (`camera_heal.py:752-771`) ends

```
        if not obs.frozen or self.consecutive < self.consecutive_required:
            return None
        return obs
```

and `tick()` at `:777-785` returns `None` without reaching `decide_step`, which
is the only path to `_decided_row`. So a row is written **only** when an
observation is frozen **and** has been frozen for `CONSECUTIVE_REQUIRED = 3`
(`:269`) consecutive observations. A healthy observation, a blind one, and a
frozen one short of three all write **nothing**. The per-observation readings
-- the frame age, the seq, the sha16 -- exist only as `last_probe` on the
in-memory snapshot (`snapshot()` at `:1328`, keys `last_frame_age_ms`,
`last_frame_seq`, `last_frame_sha16`), which is the **latest** probe and is
served on `/health.body.camera_heal`: one instant, no history.

**Confirmed from the rows:**

```sql
SELECT COUNT(*) FROM ledger WHERE json LIKE '%camera_heal%';                       -- 0
SELECT COUNT(*) FROM ledger WHERE writer='brain.body.camera_heal';                 -- 0
SELECT COUNT(*) FROM ledger WHERE json_extract(json,'$.event')='body.camera_heal_decided';  -- 0
SELECT COUNT(*) FROM ledger WHERE json_extract(json,'$.event')='body.camera_heal_outcome';  -- 0
-- positive control, same query shape:
SELECT COUNT(*) FROM ledger WHERE json_extract(json,'$.event')='body.pose';        -- 1,115,514
-- the window's denominator, proving the bound selects:
SELECT COUNT(*), MIN(ts), MAX(ts) FROM ledger
 WHERE ts >= '2026-10-19T23:05' AND ts < '2026-10-19T23:12';
-- 920 rows, 2026-10-19T23:05:00.642Z .. 2026-10-19T23:11:59.571Z
```

Zero all-time and zero in the window, against 1,115,514 for the control, over
920 rows the bound does select.

The watcher is **built and disarmed**: `BRAIN_CAMERA_HEAL = '1'` in
`~/.config/hexapod/brain.env` (parsed, one key printed, not sourced) and `_on`
is an **allowlist** (`app.py:868-882`), so it is on; `BRAIN_CAMERA_HEAL_ARM` is
**absent**, so `arm` is False. Disarmed does **not** explain the zero: the arm
is checked **last** in `_decide` (`:787-792`'s docstring, "the arm last and
deliberately, so a disarmed box still writes the dated row"), so a disarmed
watcher still writes `decided`. The zero means **no three-consecutive-frozen
episode has ever been observed**, which is consistent with 3.2 below.

Also worth the build agent's attention: at `WATCH_PERIOD_S = 30.0` (`:336`),
`PAIR_GAP_S = 1.0` (`:259`), `FROZEN_BOUND_S = 120.0` (`:250`) and
`CONSECUTIVE_REQUIRED = 3`, the watcher's own detection latency is ~120 s of
frame age plus ~90 s of hysteresis. It is sized for a multi-hour stall, not for
a 300 s event, and could not have resolved either instance even if it wrote
every observation.

### 3.2 THE GAP, NAMED -- and the brief's premise corrected

**The gap:** nothing records a per-observation camera reading. The one
instrument with the frame's age, seq and sha is the task 140 watcher, and it
writes a row only on a decided heal; its readings reach only an instantaneous
`/health` key. So for 2026-10-19T23:05Z-23:12Z there are **no frame ages and
no shas to report**. This is step 3's justification, and it is step 3's second
justification too: step 5's publish read needs a row the watcher does not
write.

**But the brief overstates it.** Brief 241 says a frozen-frame stall of the
2026-10-12 kind "looks exactly like this from the store". It does not.
`FrameSlot.fresh` is **ETag-based** -- `ingest_head.py:1255`, "a new ETag
arrived and was decoded THIS tick" -- perception sends `If-None-Match`
(`:1056-1057`) and a repeat ETag is counted `unchanged` (`:1125-1129`). A
camera re-serving one JPEG returns one ETag, so it lands in
`frames_unchanged`, not `frames_fresh`. Those are **per-window** counters on
`tick_summary` (not the instantaneous `camera_ok` / `camera_dark_s` /
`camera_frozen_s` / `frame_age_s` state reads the brief rightly excludes), and
they were written every 60 s throughout:

| sample (23:xx) | frames_in | frames_fresh | frames_unchanged | fresh_hz | faults.dark | faults.errors |
|---|---|---|---|---|---|---|
| 04:25.775 | 671 | 529 | 142 | 8.813 | 0 | 0 |
| 05:25.848 | 678 | 528 | 150 | 8.790 | 0 | 0 |
| 06:25.856 | 692 | 551 | 141 | 9.183 | 0 | 0 |
| 07:25.937 | 710 | 563 | 147 | 9.372 | 0 | 0 |
| 08:26.085 | 700 | 562 | 138 | 9.345 | 0 | 0 |
| 09:26.118 | 710 | 577 | 133 | 9.613 | 0 | 0 |
| 10:26.162 | 708 | 569 | 139 | 9.477 | 0 | 0 |
| 11:26.229 | 721 | 555 | 166 | 9.240 | 0 | 0 |
| 12:26.346 | 693 | 534 | 159 | 8.896 | 0 | 0 |

New ETags arrived and decoded at **8.79-9.61/s** right through the event, with
the unchanged share flat against the 23:04 pre-event baseline. **A
2026-10-12-kind stall is refuted for this window from the store.**

The residual the ETag cannot close, stated rather than smoothed: a fresh ETag
proves a **new frame identity and a successful decode**, not new image
*content*. A sensor delivering a visually blank or static scene with an
incrementing seq would still read fresh. That residual is exactly what step 3's
row closes, and it is a much narrower claim than "the store cannot say why".

## 4. Step 2: the detector's own account

### 4.1 There is none -- FaceStage's counters reach no row, ever

`FaceStage.counters()` (`faces_stage.py:447-455`) returns six numbers:
`frames_detected`, `detect_errors`, `faces_seen`, `faces_embedded`,
`stale_ticks`, `gallery_reloads`.

`tick.stage_counters()` collects, by its own documented contract
(`tick.py:1312-1365`), **every dict named `counters`** found by walking each
stage owner's `describe()`: "The one thing a stage must do to be visible here
is put its counters **in a dict called `counters`**. That is the whole
contract."

`FaceStage.describe()` (`faces_stage.py:437-445`) returns exactly four keys --
`detector`, `embedder`, `gallery`, `re_derived` -- and **no dict named
`counters`**. So the walk never reaches `FaceStage.counters()`, and the faces
stage is the **fourth instance** of the precise fault that method's docstring
was written to end. `tick.py:1895-1901` already records the adjacent half of
this ("`stage_counters` collects dicts named `counters` and
`FaceStage.counters()` holds none of it") about the gallery provenance, without
drawing the conclusion about the counters themselves.

Measured, with controls of the same query shape:

```sql
SELECT 'faces_embedded', COUNT(*) FROM ledger WHERE source='perception' AND json LIKE '%faces_embedded%'
UNION ALL SELECT 'faces_seen',      COUNT(*) FROM ledger WHERE source='perception' AND json LIKE '%faces_seen%'
UNION ALL SELECT 'frames_detected', COUNT(*) FROM ledger WHERE source='perception' AND json LIKE '%frames_detected%'
UNION ALL SELECT 'stale_ticks',     COUNT(*) FROM ledger WHERE source='perception' AND json LIKE '%stale_ticks%'
UNION ALL SELECT 'detect_errors',   COUNT(*) FROM ledger WHERE source='perception' AND json LIKE '%detect_errors%'
UNION ALL SELECT 'gallery_reloads', COUNT(*) FROM ledger WHERE source='perception' AND json LIKE '%gallery_reloads%';
```

| name | rows carrying it |
|---|---|
| `faces_embedded` | **0** |
| `faces_seen` | **0** |
| `frames_detected` | **0** |
| `stale_ticks` | **0** |
| `detect_errors` | **0** |
| `gallery_reloads` | **0** |
| control `bytes_last` | 49,453 |
| control `targets_built` | 47,962 |

Denominator: **857,606** rows at `source='perception'`. The zeros are not a
query artefact -- the identical `LIKE` shape returns 49,453 and 47,962 on the
same rows, and `source='perception'` is not the double-encoded writer.

`FaceStage.counters()` has exactly **one** consumer in the tree:
`tick.py:2543`, the replay guard that refuses a replay whose detector never
ran. **It is not an instrument about the live robot at all.**

### 4.2 So for a zero-face tick on a fresh frame, this is what is written

Nothing that distinguishes it. Walked from the 23:07:25.937Z row:

- `faces_feed.rebuilds` increments on **every** fresh tick
  (`faces_feed.py:334`) whether the list holds 0 faces or 2 -- 68,091 at
  23:07, climbing 528-577 per window right through the event.
- `faces_feed.bytes_last` is the **last write's byte count**, overwritten every
  tick, sampled once a minute. It is the only signal of the list's *content*
  and it is a weak one: during the healthy stretch at 22:57 and 22:58 it read
  **75** (an empty list at the sampled tick) while `votes` advanced by 278 and
  300. An empty last tick is ordinary.
- `faces_feed` otherwise carries only `errors`, `holds`, `max_faces`, `ticks`,
  `write_failures`, `writes`. `holds + rebuilds = ticks` exactly
  (17,447 + 68,091 = 85,538), so `holds` is the stale-tick count and nothing
  here counts faces.
- `persons.tracker` carries `votes`, `votes_cleared`, `votes_lost`,
  `votes_lost_lt_020` / `_020_030` / `_030_040`, `votes_lost_no_candidate`,
  `identity_let_go`, `identity_lingering_live` / `_dead`. **Every one of these
  is downstream of an embedding.** Nothing counts a detection that was never
  embedded, which is 2.2's gap on the row side.

**The finding, stated as step 3's justification:** the record cannot
distinguish *"the detector returned zero boxes"* from *"the detector returned
boxes and every one was below the pixel floor"* from *"boxes were admitted and
none was embeddable"*. The two counters that separate them, `faces_seen` and
`faces_embedded`, are computed every tick and reach no row.

### 4.3 The fault, re-measured -- and the 2026-10-20 instance is four times longer

The 2026-10-19 event reproduces exactly:

| sample (23:xx) | `persons.tracker.votes` | `gaze.targets_built` | `faces_feed.bytes_last` | `faces_feed.rebuilds` | fresh_hz |
|---|---|---|---|---|---|
| 03:25.748 | 28,374 | 28,452 | 290 | 65,920 | 8.923 |
| 04:25.775 | 28,891 | 28,965 | 291 | 66,449 | 8.813 |
| 05:25.848 | 29,380 | 29,451 | 292 | 66,977 | 8.790 |
| **06:25.856** | **29,560** | **29,624** | **74** | 67,528 | 9.183 |
| 07:25.937 | 29,560 | 29,624 | 75 | 68,091 | 9.372 |
| 08:26.085 | 29,560 | 29,624 | 81 | 68,652 | 9.345 |
| 09:26.118 | 29,560 | 29,624 | 81 | 69,229 | 9.613 |
| 10:26.162 | 29,560 | 29,624 | 75 | 69,799 | 9.477 |
| **11:26.229** | **29,560** | **29,624** | 75 | 70,354 | 9.240 |
| 12:26.346 | 29,668 | 29,723 | 75 | 70,888 | 8.896 |

`votes` frozen at 29,560 and `targets_built` at 29,624 across **five
consecutive intervals** (23:06:25.856Z to 23:11:26.229Z, 300.4 s), `bytes_last`
74-81, errors 0, write failures 0, while the feed rebuilt **~2,800 empty face
lists** from ~2,800 freshly decoded frames. As the brief has it.

**The 22:59 instance** (80 s Explore): `votes` frozen at 27,656 across
22:59:25.375Z to 23:00:25.490Z, one interval, resuming by 23:01. Note
`bytes_last` read 75 at 22:57 and 22:58 as well, with votes advancing -- the
weak-instrument point of 4.2.

**The 2026-10-20 instance is NOT one 60 s interval.** The amendment bounds it
to `[15:38:33.173Z, 15:39:33.215Z]`. `targets_built` is frozen at **148,654**
across **four** consecutive intervals:

| sample (15:xx) | votes | targets_built | fresh_hz |
|---|---|---|---|
| 37:33.152 | 147,210 | 148,362 | 8.979 |
| **38:33.173** | 147,517 | **148,654** | 8.514 |
| 39:33.215 | 147,518 | **148,654** | 9.278 |
| 40:33.233 | 147,518 | **148,654** | 9.565 |
| 41:33.275 | 147,518 | **148,654** | 9.577 |
| **42:33.356** | 147,518 | **148,654** | 9.854 |
| 43:33.453 | 147,849 | 148,970 | 9.436 |

So the episode spans at least **15:38:33.173Z to 15:42:33.356Z = 240.2 s**,
resuming by 15:43:33.453Z -- the same order of magnitude as the 2026-10-19
event, not a milder 60 s one. His two turns (15:38:35.320Z, 15:38:43.400Z) fall
in the first of the four intervals, so "two turns inside one frozen interval"
is right about the turns and wrong about the episode. **Two further freezes sit
in the same afternoon**: `targets_built` at 150,196 across 15:48:33.846Z to
15:51:34.030Z, and at 150,199 across 15:52:34.104Z to 15:54:34.146Z. The fault
is recurrent and bursty.

**The amendment's rate reproduces.** Re-derived on the amendment's own method
(frozen interval = adjacent `tick_summary` pair with no `gaze.targets_built`
advance; his turns = `role='user' AND source IN ('voice','web')`), since
2026-10-20:

- his voice/web turns: **83** (denominator)
- frozen intervals: **1,850** of **3,401** (54.4%) -- *not* a fault rate; an
  empty room builds no face targets
- his turns inside a frozen interval: **2 of 83** -- the discriminating
  population, frozen-while-he-is-present

### 4.4 N: the number of consecutive zero-face fresh frames

**Recommendation: N = 56 frames**, at a measured **9.41 fresh frames/s**, which
is **5.95 s**.

The rate is `fresh_hz` -- the rate of frames `detect_stage` actually runs on,
since it returns at `faces_stage.py:288-295` on any tick where
`not slot.fresh`. Conditioned on a live feed (`fresh_hz > 4.0`), 60 s samples
since 2026-10-19, n = **3,947**: min 5.198, **p1 8.214**, **p50 9.406**, mean
9.336, max 10.355. In the event window itself the mean was 9.192. On the
current boot (n = 29): min 8.683, mean 9.479, max 9.998.

The 739 samples below 4.0 Hz all read `frames_in = 0` with
`faults.dark = 0` -- the Pi delivering nothing at all, not a dark frame. **This
is itself an argument for counting FRAMES rather than seconds**: with no fresh
frames the counter cannot advance, so a dark or absent feed structurally cannot
fire this row. That path is perception's dark path, as task 140's decision 1
already rules, and a seconds-based threshold would have fired on it.

What N is derived against:

| bound | figure | N = 56 gives |
|---|---|---|
| the room model's own tolerance -- `in_view` is `age_s <= 4.0` since the last detection, so gaps under 4 s mislead nobody | 4.0 s = 41.4 frames at the max 10.355 Hz | **5.41 s at max rate, 1.35x above it** |
| the 10-20 instance, which the 60 s grid bounds only between 8.1 s and 60 s | must fire under 8.1 s | **6.82 s at p1 8.214 Hz** |
| the 42 s `person.leave` gate, so the row lands BEFORE the roster expires and names the cause | < 42 s | fires **~35 s before it** |
| the 22:59 event, 80.0 s | well under | **11.7x under** |
| the 23:06 event, 302.7 s | well under | **44x under** |

Seconds N = 56 implies across the observed range: 5.41 s (max 10.355 Hz),
5.95 s (p50 9.406), 6.09 s (the event window's 9.192), 6.82 s (p1 8.214),
10.77 s (the rare 5.198 Hz floor). The principle behind the number is **fire
just above the room model's own tolerance**: below 4.0 s the roster still holds
him in view and there is nothing to explain; 56 frames is ~1.5x that at the
median rate, and still clears the 8.1 s bound at p1.

**Two notes the build agent needs, both measured:**

1. **The row must be LATCHED per episode.** An unlatched row every N frames
   would write `9.41 / 56 = 0.168` rows/s in an empty room = **~14,500
   rows/day**. Latched -- one row at the N-th consecutive zero-face fresh
   frame, then silent until a face returns -- the episode count since
   2026-10-20 is **84 episode starts over 2.371 days = ~35/day** at 60 s
   granularity, so order tens per day at 6 s granularity. A closing row (or the
   final consecutive count on a close row) is what resolves the duration finer
   than the sampler grid, which is the amendment's actual requirement.
2. **Perception has no frame sha, but it does have the bytes.** Step 3 asks for
   "the frame's age and sha". `FrameSlot` (`ingest_head.py:1244-1270`) carries
   `frame_age_ms` (the Pi's own `X-Frame-Age-Ms`, `None` against an app that
   serves no such header), `age_s`, `camera`, `camera_ok`, `dark_s`,
   `frozen_s`; `Frame` (`:1191-1211`) carries `etag`, `seq`, `salt`,
   `bytes_len`. There is **no sha anywhere in `ingest_head.py`**. But
   `Frame.payload: bytes | None` (`:1227`) retains "the JPEG exactly as the
   shell served it" since task 42 B, so a `sha16` is computable **at the row
   site, once per row** rather than per tick. Note `Frame.as_dict()` (`:1229`)
   deliberately omits `payload`. The age-plus-identity pair the brief wants is
   available today as `frame_age_ms` + `etag`/`seq`, which is already the basis
   of `fresh`; the sha is an addition, not a substitute.

## 5. What did not reproduce

1. **"A frozen-frame stall looks exactly like this from the store."** Refuted
   (3.2). `tick_summary.frames_fresh` / `frames_unchanged` / `fresh_hz` are
   per-window, were written throughout, and read healthy and flat against the
   pre-event baseline. The brief is right about the four *instantaneous* state
   reads and wrong that no store instrument answers.
2. **The 2026-10-20 instance's extent.** 240.2 s across four intervals, not
   60.04 s across one (4.3), with two further freezes the same afternoon.
3. **`track.py`'s comment text.** The quoted "inline embed failure, no vote at
   all" is two fragments of `track.py:1715`'s `rules 2, "Inline embed failure"
   -- no vote at all, not a None.` The substance is exact; the string is not
   greppable as quoted.
4. **`people.py:133`** is a comment asserting the 42 s sum, not the code; the
   constants are `persistence.py:179` and `people.py:179` (2.3).
5. **The faces stage's counter names.** `ticks_stale` is `gaze`'s; the faces
   stage's own is `stale_ticks`, and `bytes_last`, `votes` and `targets_built`
   belong to three other stages (2.4).

Everything else in the brief reproduced: the 300.4 s freeze, the 74-81 byte
empty list, errors 0, write failures 0, rebuilds ~9.3/s, the five consecutive
samples, the 54.4% no-advance share and the 2-of-83 discriminating population.

## 6. Method notes

- Every count above carries its query and its denominator. Every zero carries a
  non-zero positive control of the same query shape (3.1, 4.1).
- Stage counters were read with `json_each(json_extract(json,'$.stage_counters'))
  AS j1 WHERE j1.key='<name>'` then `json_each(j1.value)`. The dotted keys
  (`persons.tracker`, `gaze.sink_detail`) return NULL for ever through
  `json_extract` and were never addressed that way.
- Timestamp bounds are ISO text prefixes with no trailing `Z`
  (`ts >= '2026-10-19T23:05' AND ts < '2026-10-19T23:12'`), never
  `datetime('now',...)` and never an epoch integer. Each windowed count was
  checked against its all-time control in the same call.
- No absence claim rests on a row census: 2.2, 3.1 and 4.1 are each established
  at the **writer's source** first and confirmed by rows second.
- One correction of my own, made before this was written: the first `grep` for
  the `track.py` comment was piped through `head`, so the `exit=0` it printed
  was `head`'s and the "not found" read as a clean answer. Re-run bare, it
  found `track.py:1715` and `faces_stage.py:325`. The pipe-exit rule, paid
  again.
- Read-only throughout: no write under `/home/ryan/Repos/Hexapod`, no git
  write, no `systemctl`, no restart, no docker, no sudo, no `pkill`/`pgrep -f`,
  no POST and no camera-body fetch. The two env keys in 3.1 were read with a
  stdlib parser from outside the repo and printed alone; nothing else in
  `brain.env` was read, echoed or grepped.

## 7. Steps 3 and 4: the two instruments, built

Steps 3 and 4 by a build agent (`build241`), 2026-10-22, in the tmpfs worktree
`/dev/shm/hexapod-241-build` on branch `task-241-build` off `origin/main`
`432e0b72`. Commit **`bedc210b`**, tree **`836bd8d6`**. Nothing was pushed,
nothing was restarted, nothing was written under `/home/ryan/Repos/Hexapod`
(its `git status --porcelain` was empty before and after), and the live venv's
four editable `.pth` shas were `ecf7a632` body / `74a52cf0` brain /
`30109e33` mind / `52d413a5` perception before every gate and the same four
after.

**No behaviour change.** No detector threshold is read or written, no frame can
be refused, and both new writes are wrapped so that a row never costs a tick --
the rule `perception/gist.py` and `perception/room.py` already write their edge
rows under. The one thing the change can do to the robot is append rows, and
both rows are latched, so the rate is bounded by episodes and not by the frame
rate.

### 7.1 N, and the four bounds it is placed between

`perception/src/perception/faces_instruments.py`:

```python
N_ZERO_FACE_FRAMES = 56
```

with section 4.4's whole derivation in the constant's comment and pinned by two
tests: `test_n_is_fifty_six_consecutive_zero_face_frames` on the value, and
`test_the_four_bounds_n_was_derived_against_still_hold`, parametrized over the
five measured rates, which re-derives the seconds rather than restating them:

| rate (fresh_hz) | provenance | 56 frames |
|---|---|---|
| 10.355 | max observed | 5.408 s |
| 9.406 | **p50, n = 3,947** | 5.954 s |
| 9.192 | the 2026-10-19 event window's own mean | 6.092 s |
| 8.214 | p1 | **6.818 s** |
| 5.198 | the rare floor | 10.773 s |

Each row asserts `> 4.0 s` (the room model's own `in_view` tolerance, so
nothing fires while the roster still legitimately holds him) and `< 42.0 s`
(the `person.leave` gate, so the row lands **before** the roster expires and
names the cause); at p1 and above it asserts `< 8.1 s`, which is the floor the
60 s sampler leaves on the 2026-10-20 instance and therefore the resolution the
brief's amendment asks for. **One arithmetic correction to section 4.4:**
56 / 8.214 is 6.818 s, not 6.817.

**Frames and not seconds is a correctness property, and it is tested as one.**
`test_a_frame_counter_cannot_fire_on_a_feed_that_delivers_nothing` drives 10,000
stale ticks and asserts no row and a streak of zero. Section 4.4's 739 samples
below 4.0 Hz all read `frames_in = 0`; a seconds threshold would have fired on
every one of them, and that path is perception's dark path and task 140's
subject, not this row's.

### 7.2 `faces.zero_face`: latched per episode, with a closing row

One row at the N-th consecutive zero-face fresh frame, silence until faces
return, then a closing row carrying the episode's final consecutive count and
its duration. Unlatched this is `9.41 / 56 = 0.168` rows a second, **~14,500
rows a day** in an empty room; latched it is order tens, and the closing row is
what resolves the duration finer than the 60 s grid.

Both rows carry thirteen keys, declared as `FACES_ZERO_WRITES` in both key
modules and asserted **equal** to a row the real writer appended:

`event`, `edge` (`open` | `close`), `frames`, `threshold`, `episode_s`,
`stale_ticks`, `detect_errors`, `frame_age_ms`, `age_s`, `etag`, `seq`,
`sha16`, `bytes`.

Three decisions worth the record, each measured rather than assumed:

1. **What advances the counter.** Only a fresh frame the detector ran on and
   returned an empty list for. A stale tick and a failed or imageless detect
   advance nothing **and reset nothing** -- neither is an observation of zero
   faces on a live frame, and if either reset it a 300 s stall with one hiccup
   in it would read as two short ones. Both are counted on the row instead, so
   a reader can tell a stall under a 9.4 Hz feed from one where the feed went
   away in the middle, which is the question section 3.2 had to answer from a
   different instrument.
2. **`frame_age_ms` is null and never 0** against an app serving no
   `X-Frame-Age-Ms`. 0 ms would read as a frame captured this instant, which is
   the opposite of the fault the row is for.
3. **The sha is computed at the row site**, from `Frame.payload`, once per row
   and never per tick -- the same `hashlib.sha256(body).hexdigest()[:16]`
   spelling and width `brain/body/camera_heal.py:526` uses, so a row from here
   and a `/health.body.camera_heal` reading of the same frame compare without a
   conversion. `Frame.as_dict()` still omits the payload. A frame with no bytes
   to hash publishes `sha16: null`, not `e3b0c442...`.

### 7.3 The `counters` key, and the second instrument

`FaceStage.describe()` now publishes a dict named `counters`, which is the one
thing `tick.stage_counters()`' walk collects. The six counters section 4.1
measured at **0 of 857,606** rows all-time therefore reach `tick_summary` at
`$.stage_counters.faces.<name>` from the next start. The six are neither
renamed nor re-scoped; seven more join them -- `zero_face_streak` (the live
gauge the 60 s grid could not see), `zero_face_episodes`, `zero_face_frames`,
`embed_divergences`, `faces_unembedded`, `instrument_rows` and
`instrument_rows_lost`. The last exists because `instrument_rows` with nothing
beside it reads identically whether the sink is healthy or refusing every
append, and a test drives a sink that raises on every call.

**The path has no dot in it**, which is deliberate: `_stage_path` turns
`FaceStage` into `faces`, and a dotted stage path is unreachable by
`json_extract('$.stage_counters.faces.x')` for ever -- the trap
`persons.tracker` already pays and task 151 recorded. `FACES_STAGE_PATH` is
declared in both modules and the test asserts the absence of the dot.

`faces.embed_divergence` is the per-transition row: one row when this tick's
detections exceed this tick's embeddings, silence while it persists, one row
when it resolves. Twelve keys (`FACES_DIV_WRITES`), including a closed
four-word `why` -- `not_identifiable`, `no_frame`, `embed_error`,
`no_embedder` -- which is the first record there has ever been of which way it
failed: section 2.2 established that `track.py:1715`'s `else` for a detection
with no embedding is a comment with no statement under it, so downstream of
`identify_stage` the fact is simply gone. The cumulative pair on the row is
spelled `faces_seen` / `faces_embedded`, the same names as the two counters, so
a reader joining the row to the minute sampler compares one quantity and not
two near relatives.

**The divergence state is re-read only on a tick that detected a face.** A tick
with zero detections is not evidence either way about embedding; without that
rule an empty room would flap the latch at the frame rate, which is the
14,500-rows-a-day failure in its second form.

### 7.4 Privacy

No bbox, no landmark, no pose, no bearing, no yaw, no frame bytes, no name, no
pid and no per-person cosine on either row. What is published is a count, a
duration, the frame's age, the frame's identity (`etag`/`seq`, already the
basis of `FrameSlot.fresh`) and a sha16 that identifies the bytes without
carrying them. `test_no_coordinate_and_no_name_reaches_either_row` asserts it
as a **closed set** -- the row's keys are exactly the declared set, no key is
one of twenty-six plausible coordinate spellings, and no value is `bytes`.

### 7.5 Both `row_keys` halves, in one commit

Thirty-four mirrored names in `perception/src/perception/row_keys.py` and
`brain/src/brain/row_keys.py`, inserted into both files **from one source
text**, so the two halves could not be typed apart; `diff` of the two blocks is
empty. Both event names are in `PERCEPTION_EVENTS` and so in `LINTED_EVENTS`,
which forbids the bare string in a registered file, and
`perception/faces_instruments.py` is registered in `tools/row_keys_lint.py`
(24 registered files clean).

The cost of the mirror is visible in the collection count, which is how it is
known to bite: `test_row_keys.py::test_the_two_keys_modules_agree` is
parametrized over every uppercase name in perception's module, so the tree
collected **9,766** items against the control's 9,700 -- 32 new tests plus
**34** new mirror parameters. A key added to one module alone would be 34
anchored `FAILED` in a file the change never touched.

### 7.6 Step 4: the reverse-apply, driven

Brief 241 step 4 asks for "a reverse-apply showing the pre-fix stage writes
nothing across a zero-face stretch (the live absence)". A mutant-against-tests
audit would show that a regression *would* be caught and never that the fault
was reproduced, so the pre-fix code itself was run: `faces_stage.py` checked
out at `432e0b72`, `faces_instruments.py` moved aside, every `__pycache__`
removed first (a same-size revert inside one mtime second serves a stale
`.pyc`), and one driver script run against the tree before and after.

**The pre-fix run, verbatim:**

```
  perception.__file__ = /dev/shm/hexapod-241-build/perception/src/perception/__init__.py
  faces_instruments   = ABSENT (No module named 'perception.faces_instruments')
  constructor: store= REFUSED by the constructor (FaceStage.__init__() got an
               unexpected keyword argument 'store')
  zero-face fresh frames driven: 300, then one with a face
  detector.calls               : 301
  counters()['frames_detected']: 301
  counters()['faces_seen']     : 1
  describe() keys              : ['detector', 'embedder', 'gallery', 're_derived']
  describe() has 'counters'    : False
  tick.stage_counters() keys   : []
  ... ['faces'] present        : False
  ROWS APPENDED TO THE SINK    : 0
  VERDICT: the stage left NOTHING behind across the zero-face stretch
```

**The same driver on the committed tree:**

```
  constructor: store= ACCEPTED
  describe() keys              : ['counters', 'detector', 'embedder', 'gallery', 're_derived']
  tick.stage_counters() keys   : ['faces']
  ROWS APPENDED TO THE SINK    : 2
      writer=perception.faces event=faces.zero_face edge=open  frames=56
        etag="salt-56"  seq=56  sha16=d5a9ea86d91da685 bytes=235000
        frame_age_ms=48.0 stale_ticks=0 detect_errors=0
      writer=perception.faces event=faces.zero_face edge=close frames=300
        etag="salt-301" seq=301 sha16=d5a9ea86d91da685 bytes=235000
```

**What it proves, exactly.** The pre-fix stage ran the detector on all 301
frames and counted them internally, and the record of the 300-frame zero-face
stretch was *empty at three independent surfaces*: no row, no `counters` key on
`describe()`, and an **empty** `tick.stage_counters()` -- which is section
4.1's 0-of-857,606 reproduced from the writer's side rather than from a row
census. The constructor could not even take a sink. (The driver's `episode_s`
reads ~0 because it uses the real monotonic clock and 301 stub frames cost
about a millisecond; the duration is pinned in the tests, against a clock the
test advances.)

**A second arm, because an import error is a weak red.** With
`faces_instruments.py` restored and only the pre-fix *stage* armed, the new
test file collects and **22 of its 32 tests fail**, the first on
`TypeError: FaceStage.__init__() got an unexpected keyword argument 'store'`.
The 10 that pass are exactly those whose subject is the new module alone (N's
value, the five bounds, `dominant_why`, the latch's `ValueError`, the mirror,
the gallery guard) -- so the file is seen to fail for the right reason and not
merely to be green under its own subject.

**The post-condition, against the snapshot and not against an expectation.**
After disarming: `sha256sum` of both files `diff`-equal to the file written
before the arm; `git diff` on those two paths byte-identical to what it was
before (both the empty diff -- `e3b0c442...` is sha256 of nothing, and the
emptiness is corroborated by a clean `git status --porcelain`, not inferred
from the sha); the tree id back to the committed one; and the file green again
at 32 passed, which is what distinguishes a restored tree from a byte-identical
red.

### 7.7 The pytest verdicts

All runs from the worktree with `UV_PROJECT_ENVIRONMENT` and `UV_NO_SYNC=1`
exported, `PYTHONPATH` set in its own statement over all four `src` dirs, and
`perception.__file__` asserted to resolve inside the worktree before any
verdict was believed.

| run | tree | verdict |
|---|---|---|
| the new file | `836bd8d6` | **32 passed, 0 skipped** |
| the files touched and their neighbours (9 files) | `836bd8d6` | **710 passed, 1 skipped** (`test_perception_faces.py:618`, the cv2 overlay) |
| whole tree, `-m "not live and not replay"` | `836bd8d6` | **9,724 passed, 16 skipped, 17 deselected, 1 xfailed, 9 failed** |
| **control: whole tree on `origin/main` `432e0b72`** | `6092f4f7` | **9,657 passed, 16 skipped, 17 deselected, 1 xfailed, 10 failed** |

The arithmetic closes: 9,657 + 66 new collected + 1 = 9,724.

**The 9 failures are not this change's, and the control is how that is known
rather than asserted.** All nine are in `tests/test_four_gates.py`, all nine
fail identically on a pristine `origin/main` worktree run back-to-back in the
same minute, and every one of them is the same live-world refusal:

```
REFUSING: --engine-outage tier-a was declared, and qwen38-flash IS RUNNING.
  docker inspect: true 2026-10-22T08:15:27.83705638Z
```

The engine is serving Ryan, so a test that shells out to `four_gates.sh` with
`--engine-outage tier-a` declared is refused before it reaches its subject.
No file either run touched is in the change.

**And the tenth failure goes the other way, which is worth its own line.**
`test_A_DECLARED_OUTAGE_REFUSES_WHEN_THE_CONTAINER_IS_RUNNING` **fails on
`origin/main` and passes here**, because `four_gates.sh` classifies the span
`origin/main..HEAD`: in a worktree at `origin/main` that span is 0 paths and
the script refuses with *"this span classifies LIGHT"* before it ever reaches
the container gate, so the string `IS RUNNING` the test asserts is absent. The
test is green only when HEAD carries a FULL-classifying span. That is a check
whose soundness depends on where it runs, invisible in its own verdict -- the
named family -- and it is recorded here because a future worktree run on
`origin/main` will see it red for a reason that has nothing to do with the
change under test.

The 16 skips, named: nine `test_sev_speech_onset.py` and one
`test_perception_sev.py` on perception's cv2 overlay
(`uv run --with opencv-python-headless==5.0.0.93`), one
`test_perception_faces.py:618` for the same reason, three
`test_align_head_candidate.py` for model snapshots absent on this box, and one
`test_receipt_mode.py:449` which needs a real `.venv` inside the tree it runs
from -- a worktree artefact, not a tree fault. 17 deselected = 11 `live` + 6
`replay`, counted by collecting each marker alone.

### 7.8 What did not reproduce, in the orchestrating session's own premises

1. **`pyproject.toml:55` does not set `-q`.** The line reads
   `addopts = "-p no:cacheprovider --import-mode=importlib"`. The comment three
   lines above it *mentions* `-q` ("`-q`: the recorded output stays readable"),
   so the premise is a true reading of the comment and a false reading of the
   value; a second `-q` on the command line would therefore have made it `-q`,
   not `-qq`. The instruction's effect was right anyway -- no bare `-q` was
   passed in any reported run -- but the next agent told this would omit `-q`
   believing the config supplies it, and get full verbose output.
2. **The "8 anchored FAILED" figure for a one-sided key addition** is specific
   to a smaller block. Here the mirror parametrization grew by exactly 34, so a
   key block added to one module alone is **34** anchored `FAILED`.
3. Everything else reproduced at the line: the `stage_counters` contract
   sentence at `tick.py`, `Frame.payload` retaining the JPEG with `as_dict()`
   omitting it, `FrameSlot.frame_age_ms` being `None` against the old app,
   `FaceStage.describe()`'s four keys with no `counters` among them, and
   `test_row_keys.py::test_the_two_keys_modules_agree` parametrizing over every
   uppercase name in perception's module.

## 8. The receipt, and what the window cost

**Two receipts, and only the second certifies anything.** Section 8 by a
publishing agent (`pub241`, amended by `amend241`), 2026-10-22, from a third
tmpfs worktree `/dev/shm/hexapod-241-pub`. The work was receipted twice.
**gates241** (10:04Z -> 11:24Z) was green, and is **void**: gx10-2 landed task
242 on `origin/main` while it ran, and the clean rebase that followed moved the
code subtrees off the tree it certified. **gates241b** (11:51Z -> 13:10Z) ran
on `HEAD 96a796bfecba319426e36aa1c8bc6f5fe2e75fa5` /
`TREE a9fe35d4a33eb7a408b5a9adce73fad1e8f39f1b`, which is the tree this file is
committed on top of and the tree that will land. Both are reported. A receipt
overtaken by events is part of this record, and its figures are not retracted
by being superseded -- they are figures about a tree nobody will push.

Every figure below was **measured on gx10-1 today**, and each carries where it
was read: *receipt* for `gates/receipt.txt` under
`/home/ryan/bench-archive/241/gates241/` or `.../gates241b/`, *journal* for the
`gates241` / `gates241b` units' journals, *cost file* for the matching
`window_cost.txt`, *store* for a read-only
`sqlite3 'file:...hexapod.db?mode=ro'` query, *measured here* for a git or
module read taken in this worktree while writing the section. A figure that
came from the orchestrating session and could not be reconciled against a file
here is marked *relayed*. No gate was re-run for this section.

### 8.1 The first receipt, gates241 -- green, and then void

The tree it certified was `HEAD bedc210b302de97d122bfd29b10f5c40e0ba3eaf` /
`TREE 836bd8d61338489a7692beed68b31368b1da572b`, and everything in this
subsection is a true report about that tree.

**Launched 10:04:42.537Z** (journal) as a transient `--user` unit `gates241`,
`--collect`, running `tools/window_receipt.sh` from the build worktree
`/dev/shm/hexapod-241-build` with that same tree as its first argument:

```
/dev/shm/hexapod-241-build /home/ryan/bench-archive/241/gates241 90
  --window-minutes 70 --engine-outage tier-a
```

**Mode.** `MODE FULL (classifier rc=1, tool tools/receipt_mode.py)` (journal,
10:04:44.348Z); `mode: FULL` in the receipt's first line. The classifier gave
four reasons, one per path, and all four read *"is under `perception/` (the
replay arm's subject)"* -- `faces_instruments.py`, `faces_stage.py`,
`row_keys.py`, `tick.py`. The span it classified is **7 paths** over
`origin/main..HEAD` (receipt), so 4 of the 7 are what forced FULL.

**Tree identity, printed twice.** `HEAD bedc210b302de97d122bfd29b10f5c40e0ba3eaf`,
`TREE 836bd8d61338489a7692beed68b31368b1da572b`, `dirty-lines-before 0` and
`dirty-lines-after 0` (receipt; the journal prints the same tree and HEAD at
10:04:44.387Z). The tree the gates ran on is the tree this file is committed
on top of.

**The import site, which is the pairing that matters.**
`import-site: 4 of 4 resolved inside /dev/shm/hexapod-241-build, 4 expected`,
with `IMPORT-SITE interpreter /home/ryan/Repos/Hexapod/.venv/bin/python`
(receipt). The worktree's tests ran against the worktree's code, in the live
venv. A receipt in which those two come apart certifies the wrong pair, and
both halves are printed rather than assumed.

**Five gates, every one exit 0** (receipt):

```
RECEIPT end 2026-10-22T11:15:02Z sum-of-exits 0 over 5 gates:
  lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0
```

| gate | window (receipt) |
|---|---|
| lint | 10:04:48Z -> 10:04:52Z |
| test | 10:04:52Z -> 10:15:44Z |
| test-overlay | 10:15:44Z -> 10:16:11Z |
| test-orders | 10:16:11Z -> 10:46:10Z |
| test-clock | 10:46:10Z -> 11:15:02Z |

**The counts, as passed+skipped with the skip set named.** The `test` gate's
suite arm: `9733 passed, 16 skipped, 17 deselected, 1 xfailed, 281 warnings in
574.70s`; its replay arm, a second pytest invocation on the same gate:
`5 passed, 2 skipped, 9760 deselected, 2 warnings in 74.72s`. `test-overlay`:
`34 passed in 26.37s`. `test-orders` ran the suite three more times in three
different module orders at **9733 passed** each (574.67s, 574.36s, 571.74s) plus the
replay arm again (71.85s). `test-clock` reported `OK: the 5 known artefacts and
nothing else` at +30, +180 and +400 days, and
`no literal in tests/ is inside a window the clock is`. All receipt.

**The skip set is named by the receipt itself**, and its two figures meet:

```
module-skips 1 of 3 declared file(s) stop collection here:
  34 test(s) uncollected, 17 collected, of 352 test_*.py scanned
```

`body/test_shell_wsclient.py:29` needs `websockets.sync.server` and imports
here, so its 6 tests are **inside** the 9733; `rules/test_perception_frame_snapshot.py:20`
needs numpy and imports here, so its 11 are **inside** it;
`rules/test_perception_sev.py:81` needs cv2 and its **34** tests are
UNCOLLECTED by `make test`. Those 34 are exactly the 34 `test-overlay` passed.
The cv2 set is covered, in a different gate, and the two numbers are the same
34.

**The midgate census is why the bracket zeros are readings and not
arithmetic.** `MIDGATE PASS test: own-cgroup=2 on attempt 2 of 20 after 3s`
(receipt), having matched its own two processes by name:
`uv run pytest` (pid 221814) and
`.venv/bin/python .venv/bin/pytest -q` (pid 221817). The matcher that reports
`foreign=0` was therefore demonstrated to be able to see a pytest at all, in
this run, before its zeros were believed. Foreign count was **0 at every
bracket** -- ten bracket lines (before and after each of the five gates) plus
two mid-gate samples, twelve `census` lines in all, every one `foreign=0`.

**NVRM, with its denominator.** `nvrm-in-window 0`, and on the same line's
note `in-window nvrm=0 kernel-lines=2`; the mechanism check reads
`1426 since boot by the SAME --since mechanism` at the window's close (receipt;
the same check printed 1424 at the window's open, 70 minutes earlier). A
non-zero there is what makes the in-window zero a reading rather than a
`--since` form that matches nothing. `gpu 0 %, 12.12 W`.

**The guard.** `GUARD ARMED, fires Thu 2026-10-22 11:34:44 UTC regardless of
what happens to this script` (journal, 10:04:44.409Z), and
`guard disarmed (clean finish)` at 11:24:12.109Z. The watcher read the unit's
`ActiveState` field and never `is-active`'s exit status, with a vanished unit
treated as terminal and a 95-minute ceiling.

**Tier A.** `TIER A OUTAGE START` 10:04:44.410Z, with the stop confirmed by
state rather than by the stop command's exit:
`stop at 2026-10-22T10:04:44; state exited TierA=000 (expect 000)`
(journal, 10:04:45.929Z). `TIER A OUTAGE END (start_engine rc=0)` 11:24:12.103Z.
`rc=0` is a report about an attempt, so the end was verified three further
ways, all after the fact: `docker inspect qwen38-flash` read
`status=running startedAt=2026-10-22T11:15:02.833905462Z`; the container log's
last `Application startup complete` is stamped
`2026-10-22T11:24:05.675121311Z`, which the journal independently records as
the serve line it compared against the start
(`serve line is NEWER than this start -- up`); and
`GET http://127.0.0.1:18300/v1/models` returned **200** at 11:25:34Z.

One correction of the orchestrating session's own, recorded because the wrong
instrument read clean: an earlier check aimed `systemctl --user is-active` at a
unit name that **does not exist**. The engine is a docker container, not a
`--user` unit, so `inactive`/`dead` was a true answer about nothing at all. The
three readings above are what settled it, and each of them has the container as
its subject.

**The grid.** Verdict `PROCEEDING (grid exit 95, outage tier-a)` (receipt).
The wrapper **refuses** `--force-window` outright, before anything is armed or
stopped (`tools/window_receipt.sh:302`). This receipt proceeded because the
outage was declared **and taken** -- `four_gates.sh` verified the container
stopped before it would run -- not because a hold was overridden.

**And then it was void.** Nothing above is withdrawn; what changed is the world
around it. While this receipt ran, gx10-2 landed task 242 and `origin/main`
moved from `432e0b72` to `49d9b2e0` -- two commits, `b8b10f89` and `49d9b2e0`
(measured here from the worktree's own refs). `tools/push_gate.sh --prepare`
read that and refused on its own premises. The incoming span is **12 paths, 10
of them code** (measured here, `git diff --name-only 432e0b72 49d9b2e0`; the
two non-code paths are `docs/architecture/personality.md` and 242's own results
file), and `tools/union_check.py` returned **verdict 3**, whose gloss the gate
prints beside the number:

```
incoming verdict 3 (0 docs-only, 3 CODE ARRIVED -> receipt AFTER this rebase,
  4 a read dependency, 2 population)
```

(`tools/push_gate.sh:647`).

**The route refuses twice over, and both refusals are structural.** Reading
`do_push_docs_union` in order (`tools/push_gate.sh:684-710`): it takes the
union verdict on the incoming span first and exits **5** on anything non-zero
(`REFUSING: the incoming span is not docs-only; retake the receipt`, line 701),
which is where `--push-docs-union 836bd8d6` would have stopped at that moment.
Past that it rebases, and only then asserts the code subtrees against the
receipted tree -- and the rebase is exactly what makes that assertion fail,
because it rewrote the code subtrees off `836bd8d6`, so the next check exits
**6** (`REFUSING: <n> code subtree(s) moved since the receipt`, line 128) by
construction. There is no ordering of those two steps in which this receipt
survives.

**The gate refused on its own premises, not on anyone's judgement.** No
operator decided the receipt was no longer good enough. The route's own
precondition -- every code subtree unchanged since the receipt -- stopped being
true while the receipt was running, and the tool that checks it said so. The
two properties are independent: gates241 is a **correct** receipt and a
**void** one, and neither reading corrects the other.

The rebase that followed was onto 242's two commits and onto four later
docs-only commits from the planning session (`bdbc2884`, `6c9a1d07`,
`c41faa03`, `22fdf664`; measured here, `git diff --name-only 49d9b2e0
22fdf664` is 13 paths, all `CLAUDE.md` or under `docs/`). It was textually
clean. A clean rebase is not a reason to trust the old receipt -- it is the
mechanism that voided it.

### 8.2 The receipt that certifies this tree: gates241b

**Launched 11:51:40.481Z** (journal) as a transient `--user` unit `gates241b`,
`--collect`, running `tools/window_receipt.sh` from the tree under receipt:

```
/dev/shm/hexapod-241-pub /home/ryan/bench-archive/241/gates241b 90
  --window-minutes 70 --engine-outage tier-a
```

This time the tree under receipt and the tree the script is tracked in are the
same directory, and the wrapper's own path check says so:
`######## paths (235): this script's tree /dev/shm/hexapod-241-pub`, then
`worktree under receipt /dev/shm/hexapod-241-pub -- the same tree this script
is tracked in` (journal, 11:51:40.491Z and .492Z). A receipt run from a
different checkout of the same commit is a different pairing, so the check is
printed rather than assumed.

**Mode.** `######## MODE FULL  (classifier rc=1, tool
/dev/shm/hexapod-241-pub/tools/receipt_mode.py)` (journal, 11:51:42.251Z);
`mode: FULL` in the receipt's first line, on the same four `perception/`
reasons as gates241. The span is **8 paths** over `origin/main..HEAD`
(receipt) -- one more than gates241's 7, and the extra path is this results
file.

**Tree identity, printed twice.** `HEAD 96a796bfecba319426e36aa1c8bc6f5fe2e75fa5`,
`TREE a9fe35d4a33eb7a408b5a9adce73fad1e8f39f1b`, `dirty-lines-before 0`,
`dirty-lines-after 0` (receipt; the journal prints the same HEAD and tree at
11:51:42.293Z).

**The import site.**
`import-site: 4 of 4 resolved inside /dev/shm/hexapod-241-pub, 4 expected`,
with `IMPORT-SITE interpreter /home/ryan/Repos/Hexapod/.venv/bin/python`
(receipt). The worktree's tests ran against the worktree's code, in the live
venv.

**Five gates, every one exit 0** (receipt):

```
RECEIPT end 2026-10-22T13:01:38Z sum-of-exits 0 over 5 gates:
  lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0
```

| gate | window (receipt) |
|---|---|
| lint | 11:51:46Z -> 11:51:50Z |
| test | 11:51:50Z -> 12:02:35Z |
| test-overlay | 12:02:36Z -> 12:03:03Z |
| test-orders | 12:03:03Z -> 12:32:54Z |
| test-clock | 12:32:54Z -> 13:01:38Z |

**The counts, as passed+skipped with the skip set named.** The `test` gate's
suite arm: `9766 passed, 16 skipped, 17 deselected, 1 xfailed, 281 warnings in
570.62s`; its replay arm, a second pytest invocation on the same gate:
`5 passed, 2 skipped, 9793 deselected, 2 warnings in 72.38s`. `test-overlay`:
`34 passed in 26.76s`. `test-orders` ran the suite three more times in three
different module orders at **9766 passed** each (571.14s, 571.71s, 569.02s)
plus the replay arm again (73.00s). `test-clock` reported `OK: the 5 known
artefacts and nothing else` at +30, +180 and +400 days, and `no literal in
tests/ is inside a window the clock is`. All receipt.

The skip set is the same three declared files, and the scan grew by one:

```
module-skips 1 of 3 declared file(s) stop collection here:
  34 test(s) uncollected, 17 collected, of 353 test_*.py scanned
```

**353**, where gates241 read **352** -- 242 added one test file,
`tests/rules/test_social_one_focus.py` (measured here,
`git diff --name-only 432e0b72 49d9b2e0`). The 34 cv2 tests are again
UNCOLLECTED by `make test` and are again exactly the 34 `test-overlay` passed.

**The comparison that matters: 9733 -> 9766, a difference of +33.** gates241
ran 9733 on `836bd8d6`; gates241b ran **9766** on `a9fe35d4`. The only code to
arrive between those two trees is 242's two commits -- the four later commits
on `origin/main` are docs-only, measured here -- so the **+33 is the tests 242
added**. One tree now certifies both tasks' suites. That is what the collision
gave back, and it is the whole of what it gave back.

**The midgate census is again why the bracket zeros are readings and not
arithmetic.** `MIDGATE PASS test: own-cgroup=2 on attempt 2 of 20 after 4s`
(receipt), having matched its own two processes by name:
`uv run pytest` (pid 529678) and
`.venv/bin/python .venv/bin/pytest -q` (pid 529681). Every bracket and
mid-gate `census` line in the receipt reads `foreign=0`.

**NVRM, with its denominator.** `nvrm-in-window 0`, and on the same check
`nvrm-zero-check: 2 kernel lines in-window; 1430 since boot by the SAME --since
mechanism` (receipt). Two in-window kernel lines against 1430 since boot is
what makes the in-window zero a reading rather than a `--since` form that
matches nothing. `gpu 3 %, 11.71 W`.

**The guard.** `GUARD ARMED, fires Thu 2026-10-22 13:21:42 UTC regardless of
what happens to this script` (journal, 11:51:42.319Z), and
`guard disarmed (clean finish)` at 13:10:36.370Z.

**Tier A.** Stopped at 11:51:42, confirmed by state and not by the stop
command's exit: `stop at 2026-10-22T11:51:42; state exited TierA=000 (expect
000)` (journal, 11:51:43.982Z). Brought back by `docker start qwen38-flash` at
13:01:38.919Z, with the container's own `startedAt`
`2026-10-22T13:01:38.944413979Z`. The return was verified in two stages inside
one check (`tools/window_receipt.sh:362-377`): the poll on
`http://127.0.0.1:18300/v1/models` reached **200** after ~540 s, and only then
was the container log's last `Application startup complete` read -- stamped
`2026-10-22T13:10:31.157735801Z` -- and compared against the start:
`serve line is NEWER than this start -- up` (journal, 13:10:36.357Z and
.361Z). The 200 comes first and the serve-line comparison after it; a 200 alone
would not distinguish this start's engine from a stale one.
`######## TIER A OUTAGE END (start_engine rc=0)` at 13:10:36.362Z, and
`######## DONE (mode=FULL four_gates=0 engine=0)` at 13:10:36.548Z. The unit
`Consumed 36min 22.781s CPU time, 4.9G memory peak` (journal).

**The grid, and the wrapper's gloss on the exit that matters.** Verdict
`PROCEEDING (grid exit 95, outage tier-a)` (receipt), as before, with the
outage declared and taken. `four_gates.sh exited 0`, and the wrapper prints
what that number excludes rather than leaving a bare 0 to be read:

```
four_gates.sh exited 0  (0 green, 1 a red gate, 97 a census VOID; the per-gate
  record is the sum-of-exits line)
```

(journal, 13:01:38.917Z). A reader who did not know 97 was a possible exit
would not know what this 0 ruled out, and the per-gate record is the
sum-of-exits line above, not this one.

### 8.3 The cost of the first window, measured

The receipt printed three `KILLED --` lines. Those are the grid's **prediction**
from declared cron spans, not a measurement. What the window actually ate,
read from the `ledger` and `jobs` in the live store:

**`briefing_fetch` -- a kill, and proven rather than scheduled.** It fired
10:17:00.105Z and ran **185517.3 ms** with `status=success` (store, scheduler
row). The fetch half worked: the `integration` row at 10:20:05.621Z reads
`status=fetched` with `sources=18`, `ok=18`, `items=86`,
`unrecognised_sources=0`. `briefing_summarize` then fired 10:20:05.623Z and
wrote, at 10:20:05.625Z:

```
{"job": "briefing_summarize", "status": "unavailable",
 "reason": "TierUnavailable: tier a is not answering:
            ConnectError('All connection attempts failed')",
 "items": 78, "stories": 0}
```

In the same millisecond the scheduler wrote its own row for that job:
`status=success, ms=2.2` -- two milliseconds after the fire. `jobs.last_status`
for `briefing_fetch` is `success` and for `briefing_summarize` is `success`
(store). So **78 items reached the summariser, produced 0 stories**, and the
only surface that records the loss is one `integration` ledger row whose status
word is `unavailable` -- not an error word, and not a word any scheduler
surface repeats.

**`boundary_0400` -- a fire inside the outage that the record cannot
adjudicate.** Its cron is `0 4 * * *` (store, `jobs.schedule`;
`brain/src/brain/scheduler/jobs.yaml:89`) on `America/Vancouver`
(`jobs.yaml:74`), which is **11:00Z** -- inside the window. It fired
11:00:00.027Z, `success` in 0.2 ms, and triggered `prefix_rewarm`
(`jobs.yaml:93`) at 11:00:00.027Z, `success` in **119.3 ms** (store). There is
no `unavailable` row, no `reason` field and no error on either. A
`prefix_rewarm` that is declared to be one Tier A `/tokenize` plus an
eight-token generation (`jobs.yaml:111-113`), completing in 119.3 ms while
Tier A was refusing every connection, is a reading that **cannot distinguish**
"skipped the call" from "made it and swallowed the failure". That is the
finding. Neither is claimed here.

**`nightly_window` -- the claim refused.** Its `KILLED` line asserts a model
call can be in flight to 11:55:00Z, derived from the 11400 s `window_spec`
(receipt grid lines). Measured: it ran 08:45:00.000Z -> 08:46:08.088Z,
**68.1 s** (`ms=68088.1`, store), over **21 legs for 2026-10-21**, all
`last_status=success`, the legs themselves bounded 08:45:00.001Z ->
08:46:08.037Z (store, the 21 `jobs` keys matching `nightly:%@2026-10-21`). It
finished **1 h 18 min before the window opened**. The completion stamp refuses
the span.

**The prediction was short by one, and the receipt was not.** The
orchestrating session predicted ONE real kill beside one claim refused. The
window ate **TWO** fires. The omission was `boundary_0400`, and the cause was
failing to convert `0 4 * * *` on `America/Vancouver` to 11:00Z -- the same
UTC-7 grid conversion already written down as a root cause on 2026-10-17. The
receipt's three `KILLED` lines were right; the session's reading of them was
not. Recorded here the way this file records the session's other errors.

**And the window's cost to him, with its controls** (cost file, window
`[2026-10-22T10:04:44, 2026-10-22T11:24:05]`): **0** of his turns
(`role='user'` and `source IN ('voice','web')`; the bare `role='user'` count in
the same window is also 0 and is explicitly *not* his count), and **0** faculty
passes eaten at gate `gates:not-voice`. Both zeros carry a positive control of
the same query shape: **148** all-time ERROR runs at that gate, over **16059**
`runs` rows all time. So they are readings, not dead queries.

### 8.4 The second window's cost, and why it was cheaper

**The cost line** (cost file, window
`[2026-10-22T11:51:42, 2026-10-22T13:10:31]`): **0** of his turns (`role='user'`
and `source IN ('voice','web')`; the bare `role='user'` count in the same
window is also 0, and the file marks it as *not* his count), and **0** faculty
passes eaten at gate `gates:not-voice`. The controls are the same shape and the
same figures as the first window's: **148** all-time ERROR runs at that gate,
over **16059** `runs` rows all time. So both zeros are readings and not dead
queries.

**One `KILLED` line this time, and it is the false one.** The grid printed
exactly **one** `KILLED --` line, `nightly_window`, asserting a model call can
be in flight to 11:55:00Z (receipt grid lines) -- the same claim section 8.3
refuses from the completion row. Re-read here at 13:15Z: the job ran
08:45:00.000Z -> 08:46:08.088Z, `last_status=success` (store), finishing **3 h
5 min before this window opened**. Nothing is new about that refusal. What is
new is that it is now the window's entire predicted cost.

**And no model job fired inside the window.** Measured here (store,
read-only, 13:15Z) over the grid's five cron jobs: the two that fired inside
`[11:51:42, 13:10:31]` are `mind_taste` (13:00:00.037Z, two scheduler ledger
rows) and `mind_music_scrobble` (`jobs.last_start` 13:10:00.102Z), which are
the grid's two `[no model]` rows. `boundary_0400` fired 11:00:00.002Z,
**51 minutes before** this window opened -- it is the first window's casualty,
not this one's. `briefing_fetch` is due **13:17:00Z** (receipt:
`next model fire briefing_fetch at 2026-10-22T13:17:00Z`, model call in flight
to 13:25:00Z, outside the window), which is after the engine was back at
13:10:31Z; its `last_start` is still 10:17:00.105Z, the fire the first window
ate. The control for those zeros: the same scheduler-source query returns
**54** ledger rows inside the window against **652** for the day, so it reaches
rows.

**So gates241b cost one claim refused and zero real kills**, against gates241's
two real fires and one claim refused.

**The conclusion, and its bound.** The second window was cheaper **because of
when it fell relative to the cron grid**, and for no other reason.
10:04Z -> 11:24Z straddles `briefing_fetch`'s 10:17Z fire and
`boundary_0400`'s 11:00Z; 11:51Z -> 13:10Z falls in the gap between 11:00Z and
13:17Z. Nothing the operator did differently bought that, no part of the retake
was better planned than the first run, and the grid was published in the
receipt both times. A void receipt followed by a cheap retake is not a trade
anyone chose, and reading the second window as a saving would be reading luck
as method.

**What this pair happens to demonstrate about the cost measure itself.** The
window's end stamp is not when the gates finished. `four_gates.sh` exited at
13:01:38Z; the window closes at **13:10:31Z**, the serve line, and the wrapper
labels the choice: `end is the serve line (fresh, newer than this start) --
the robot-facing end` (journal, 13:10:36.403Z). The **8 min 53 s** between
those two stamps is the engine loading, and it is inside the cost because it is
inside the robot's silence. The window's cost is measured to the moment the
robot could answer again, not to the moment the gates were done -- and on this
pair that difference is more than a tenth of the whole outage.

### 8.5 Nine tests that are a function of the engine, not of the tree

Earlier today, with Tier A up, `make test` on this box showed **nine** failures
in `tests/test_four_gates.py` (section 7.7 records them, with a pristine
`origin/main` control that failed the same nine). Inside **gates241**, with
Tier A stopped, that file contributed **105 passes** to the 9733 and **zero**
failures. (Every figure in this subsection is about gates241's tree
`836bd8d6`; section 8.6 carries the one figure that 242 moved.) That 105 is
derived rather than read off the receipt, which prints
`-q` totals and no per-file counts: the standalone run below collects 105 from
this one file, and section 7.7's whole-tree `9,724 passed ... 9 failed` plus
exactly these nine failures is the receipt's 9733.

The attribution, measured here at 11:26Z with the engine back up -- the file
run alone against the same worktree, the same venv, the import site asserted
inside `/dev/shm/hexapod-241-build`:

```
9 failed, 96 passed in 41.40s
```

Nine plus 96 is the same 105. Every failure is `assert 2 == 0` on a subprocess
exit, and the subprocess is `four_gates.sh` invoked with a declared outage. Its
refusal text, printed by the tool itself, names the cause
(`tools/four_gates.sh:753-762`, ending `exit 2` at line 762):

```
REFUSING: --engine-outage tier-a was declared, and qwen38-flash IS RUNNING.
  docker inspect: true <stamp>
  This script contains no docker line and never stops anything -- the stop is
  the caller's. A receipt that prints a declared outage while the container
  runs is a figure about the world that nothing verified
```

The stamp in that line is the container's **`FinishedAt`**, not its start:
`four_gates.sh:746` formats `'{{.State.Running}} {{.State.FinishedAt}}'`, so a
running container prints `true` beside the time it last stopped. The nine are:

- `test_THE_GRID_DOES_NOT_HOLD_AND_THE_GATES_RUN`
- `test_THE_WINDOW_IS_THE_CALLERS_CEILING_end_to_end`
- `test_FORCE_WINDOW_IS_ACCEPTED_AND_IGNORED_AND_SAYS_SO`
- `test_A_CLEAR_WINDOW_SAYS_CLEAR_AND_RUNS`
- `test_A_CALLER_SUPPLIED_STAMP_IS_LABELLED_AS_ONE`
- `test_AN_UNREADABLE_GRID_IS_NOT_AN_EMPTY_ONE_in_the_verdict`
- `test_THE_VERDICT_LINE_NAMES_THE_IN_FLIGHT_JOB_IT_KILLS`
- `test_A_COMING_FIRE_IS_NAMED_WITHOUT_THE_IN_FLIGHT_WORDING`
- `test_THE_RECEIPT_PROCEEDS_INSIDE_A_RUNNING_CALL_and_names_what_it_kills`

Two conclusions follow, and no others.

**First: their verdict is about the box, not about the tree.** These nine read
the live container's state through a temporary-directory copy of the repo's own
tool, so what they assert depends on the moment they run. They are green only
while Tier A is **down**, which means a FULL receipt that takes the outage is
the only configuration in which they can pass, and any ordinary `make test`
with the engine up reads red on them. None of this is a defect in the 241
build, and the receipt above is not green *despite* them -- it is green because
it is the one arrangement in which they have a subject.

**Second: a filed gap is withdrawn.** `four_gates.sh`'s refusal of a
declared-but-not-taken outage **exists and fires correctly** -- that is what
the nine failures are. So the gap the orchestrating session had filed as
"`four_gates.sh` is missing its `OUTAGE_SEEN` refusal" is withdrawn. What
remains owed is a different thing: nothing isolates these nine tests from the
live container, so the suite's verdict on that one file is a function of
whether the robot's engine happens to be serving.

### 8.6 What the collision cost, and what it proved

**What it cost.** The retake cost one further Tier A outage of **78 min 49 s**
(11:51:42Z -> 13:10:31Z, the robot-facing bounds above). This morning's
briefing was already lost to the first outage -- 78 items reached the
summariser and produced 0 stories at 10:20:05.625Z (section 8.3) -- so the
second window did not lose it again, and nothing recovered it either. The
briefing is lost once, by the first receipt, and the collision's price is those
78 min 49 s.

**What it proved.** The two collisions 242 created were both **checked**, not
assumed. A clean textual merge was the reason to check and not a reason to
relax: the merge is a statement about lines, and both of these are statements
about values.

*The `row_keys` mirror holds.* `MIRRORED` is derived from perception's module
by `vars(pk)` at `tests/rules/test_row_keys.py:499`, and parametrizes the
per-name assertions at `:524-533` -- `hasattr(bk, name)` at `:532`, value
equality at `:533`. Re-derived here against both modules in this worktree, it
is **353** names, every one present in `brain.row_keys` and every one equal,
with all **34** `FACES_*` names present and equal. 242 added **13** names
(`BODY_GAZE_ASIDES_EVENT`, ten `GAZE_ASIDES_*`, `GAZE_ASIDES_FIELDS` /
`GAZE_ASIDES_WRITES` among them, and `KEY_RUNG_PREFIXES`; measured here from
its diff), so the intersection with 241's 34 is **zero** -- and 242 touched no
file under `perception/` at all, so the parametrization's source was not in its
diff. In `brain/src/brain/row_keys.py`, the one file both tasks edit, 242's
hunks are at `:186`, `:299`, `:763` and `:2945` against 241's `:574`, `:1336`
and `:1555`: disjoint.

*Brief 251's nine engine-coupled tests stand unchanged.* With the engine up,
`tests/test_four_gates.py` reads `9 failed, 97 passed`, and the nine failures
are the same nine names section 8.5 lists (*relayed* from the orchestrating
session; not re-run for this section). The one figure that moved is the passes,
96 -> 97, which is consistent with 242 adding 166 lines to that file (measured
here). So the nine are still a function of the box and not of the tree, and 242
did not change which nine.

### 8.7 What is still owed on 241

**Step 5 is owed.** The next zero-face stretch with Ryan in the room, read
after the two instruments are live, has not been taken -- and the instruments
are not live. They are in a receipted tree and nothing more until the gated
restart that follows this publish, so there is no date for step 5 here and
inventing one would be the thing this file spends its length avoiding. The
`personality.md` 2.1 annotation belongs to that restart too, for the same
reason: the row describes the robot's behaviour, and the robot's behaviour does
not change until the restart does it.
