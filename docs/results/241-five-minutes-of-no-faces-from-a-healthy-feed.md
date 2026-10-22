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
