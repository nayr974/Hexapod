# 241: five minutes of no faces from a healthy feed

Box: **gx10-1** (perception; the store; the Pi's camera headers on the
allowlisted surface). Author: the planning session, 2026-10-20 02:1xZ, on
gx10-1's read of Ryan's report ("it looked away for perhaps a full minute"
during a back-and-forth exchange). **First for gx10-1 in the next session.**
Serves **`docs/architecture/personality.md` section 2.1** (the room model's
honesty about absence) and section 14's rule. Third person.

## The fault, measured (gx10-1, 2026-10-20 01:34Z to 01:52Z; results 241 carries the queries)

The exchange he described is the three turns at 23:00:36Z, 23:08:02Z and
23:09:47Z on 2026-10-19 (there is no voice turn of his between 23:09:47Z and
01:26:21Z, so his 01:1xZ report named an exchange two hours old). In it, at
about 23:06:00Z, perception's face feed went EMPTY while the feed itself was
healthy (`bytes_last` fell from 289-297, a face present, to 74-81, an empty
list, and stayed there to 23:11:26Z; errors 0, write failures 0, rebuilds about
9.3 a second); `votes` and `targets_built` froze for five consecutive
`tick_summary` samples; the 42 s `person.leave` gate then expired his roster row
at 23:06:41.785Z and the gaze policy correctly dropped to Explore 25 ms later;
Explore held 302.7 s with two of his turns inside it, and `body.pose` shows the
head motionless for 99.6, 71.7, 68.7 and 63.1 s stamped `explore`. A face
returned at 23:11:43Z and the gallery named him in 1.49 s. An earlier 80 s
Explore at 22:59:59Z holds his third turn with the same signature. Across the
whole boot these two are the ONLY Explore episodes over 60 s that contain a turn
of his.

Refuted with controls: the asides (565 of 565 all-time between 0.601 and
1.499 s), focus decay (back-decayed f 0.90 at the Explore's start against the
0.25 edge), and the demoted-key family (0 `named_to_lost`, 0 `identity_let_go`,
0 `key_migrated` down in the window, the 5c39abd9 fix live). The drop is
UPSTREAM of the gallery, in detection or embedding, and the store cannot say
why: `camera_ok`, `camera_dark_s`, `camera_frozen_s` and `frame_age_s` are
instantaneous reads, and a frozen-frame stall of the 2026-10-12 kind (200 with
a stale `X-Frame-Ts`) looks exactly like this from the store. A milder form sat
inside the 01:26Z exchange: two pid-less `tr:` tracks on the roster while
`votes` rose by 1 in 60 s against `targets_built` +119, faces DETECTED AND
TRACKED BUT NOT EMBEDDED (`track.py`'s "inline embed failure, no vote at all").

## Steps

0. **Re-read the premises** (the faces stage's publish path and what makes its
   list empty with a live frame; the inline-embed failure path in `track.py`
   and whether it counts; the camera watcher 140 built, whether it writes a
   row per observation or only `/health.body.camera_heal`; what
   `tick_summary` carries per stage for faces: `bytes_last`, `votes`,
   `targets_built`, `ticks_stale`). Record what does not reproduce.

1. **The window's camera, from the only instrument that can answer it.** If the
   watcher wrote observations across 23:05Z to 23:12Z, their frame ages and
   shas; if it did not, say so and name the gap: the next such event is read
   from the Pi's `X-Frame-Age-Ms` and two fetches' shas at the time, which
   needs a row the watcher writes per observation (step 3).

2. **The detector's own account.** The faces stage's counters across the window
   (detections per tick, embeddings per tick, inline-embed failures) from
   whatever it already writes; where it writes nothing for a zero-face tick
   on a fresh frame, that is a finding and step 3's row.

3. **Two instruments, no behaviour change.** A perception row when the faces
   stage yields zero faces for N consecutive fresh frames (the worker names N
   from the window: the 23:06Z event was about 300 s, the 22:59Z one 80 s, so
   the row fires well under either), carrying the frame's age and sha at the
   time; and the inline-embed failure as a counter on `tick_summary` with a
   row per transition (the faces counted and the faces embedded diverging).
   Declared in both `row_keys` in one commit.

4. **Tests** on fixtures built by calling the writer; a reverse-apply showing
   the pre-fix stage writes nothing across a zero-face stretch (the live
   absence).

5. **The publish read**: the next zero-face stretch over N frames with Ryan in
   the room, its row beside the camera's age and sha at the time, so the next
   look-away names its cause from the record and not from a two-hour-late
   reconstruction.

## Acceptance

Results 241; FULL (perception), through `tools/window_receipt.sh`, announced
to gx10-2. The 2.1 row annotated. No fix to the stall itself until step 1 or
step 5 names it.

AMENDED 2026-10-22 08:32Z (the planning session, on gx10-1's item 2 preview): THE FAULT RECURRED AFTER HIS REPORT. Censusing the gaze stage's `targets_built` per `tick_summary` since 2026-10-20 (through `json_each(stage_counters)` at key `gaze`, never a dotted path), of his 83 voice/web turns since 2026-10-20 two fall inside one frozen interval, [2026-10-20T15:38:33.173Z, 15:39:33.215Z], `targets_built` frozen at 148,654 with his turns at 15:38:35.320Z and 15:38:43.400Z, fourteen hours after the exchange he complained of. The raw 54 percent of samples with no advance (1,830 of 3,378) is NOT a fault rate (an empty room builds no face targets; the relay's own `feed.why` says so); the discriminating population is frozen-while-he-is-present, and it reads 2 of 83 turns. The 60 s `tick_summary` grid bounds that instance between 8.1 s and 60 s and cannot resolve it finer, so step 3's row fires on the stage's own tick count of consecutive zero-face fresh frames, not on the sampler's grid, and the results carry this second instance beside the 2026-10-19 one.

DONE 2026-10-22 13:25Z (gx10-1; on origin a17d4342, tree abea09cb, 13:23:37Z; certified by gates241b FULL, five gates sum-of-exits 0, 9,766 passed plus 16 skipped on tree a9fe35d4, the first receipt gates241 void after 242 landed under it). Steps 3 and 4 landed: the latched zero-face episode row (N = 56 consecutive zero-face fresh frames) and the embed-divergence counter on `FaceStage.describe()`'s new `counters` key. Step 5 (the live read) waits on the gated perception restart that makes the instruments live. The window's cost: two fires and this morning's briefing (brief 250).
