# Results 133: a self-started turn confirms the person before it speaks

**Box:** gx10-1. **Brief:** `docs/tasks/133-phantom-confirmation-before-speech.md`.
Started 2026-10-02T06:5xZ on Ryan's report. Part A is read-only; no restart.

## Ryan's words (verbatim, 2026-10-02 06:4xZ)

"the robot occassionally sees phantoms and asks for names. Typically it takes a
camera read, then determines nobody is actually in frame but asks for a name
anyways or for the phantom to move closer. Instead of the active speech turns
handling this, maybe the inner voice should run this same style of confirmation
before actioning a speaking turn"

## A.1 The census first, each name against its writer

| name | writer |
|---|---|
| `wake` | `brain/row_keys.py:459`; the mind loop's presence wake, `mind_loop/loop.py:140-183` behind `BRAIN_MIND_PRESENCE_WAKES` |
| `camera` (tool) | `brain/tools/camera.py:677` |
| `tool_calls` columns | `id, ts, writer, run_id, name, arguments, result, ms, error` |
| `turn_admitted.trigger` | `'presence'` for a wake, `'voice'` for him |

## A.2 THE DOMINANT MECHANISM IS THE BRIEF'S THIRD: THE READ IS NEVER MADE

    SELECT json_extract(json,'$.session_id'), COUNT(*) FROM ledger
     WHERE json_extract(json,'$.event')='turn_admitted'
       AND json_extract(json,'$.trigger')='presence' AND ts>='2026-09-28T00:00:00Z'
     GROUP BY 1
    -> session 'reachy': 72        (the only session with presence wakes in the window)

Per-run, joining `tool_calls` on `run_id` for `name='camera'` and `turns` for the
assistant outcome:

| since the 09-28 B.3-B.6 landing | | the week before, 09-21 to 09-28 | |
|---|---|---|---|
| presence runs (session `reachy`) | **72** | | **51** |
| made a camera read | **2** | | **2** |
| spoke (`spoken`/`cut` and `spoken_ms`>0) | **66** | | **45** |
| read AND spoke | **1** | | **2** |

**So 70 of 72 presence wakes spoke without reading the camera at all.**

**And the reads are not merely unattributable — that was checked first:**

    SELECT COUNT(*) FROM tool_calls WHERE name='camera' AND ts>='2026-09-28T00:00:00Z'
    -> 12,  of which 0 have a null run_id
    their runs' triggers: ('voice','reachy') 10 runs, ('presence','reachy') 2 runs

**Every camera call in the window is attributable, so the 2 is real and not an
artefact of the join.**

**What this does to his sentence, stated without resolving it by assumption.** He
said the robot *"occasionally sees phantoms"* and then *"typically it takes a
camera read"* — so his "typically" may be scoped to *when it sees a phantom*, and
phantom wakes may simply be 2 in 72. **The mechanism to fix is the same either
way, and it is the brief's third candidate rather than its first.**

## A.3 On BOTH of the two that did read, the read landed after STREAMING began

    r7ddb76c0d7d9   admit 09:04:19.726   STREAMING 09:04:21.355
                    camera read 09:04:37.471  ok=true, 8,691 ms, description 816 chars
                    FINAL 09:04:44.191   -> spoken, 26,170 ms
    r4dd7b8d5f8f0   admit 00:15:43.862   STREAMING 00:15:50.047
                    camera read 00:16:02.728  ok=true, 12,680 ms, description 1,339 chars
                    FINAL 00:16:09.570   -> cancelled, 0 ms

**The read began 16.1 s and 12.7 s AFTER the run was already STREAMING.** So the
brief's second candidate is confirmed too, on the whole of its population: the
turn had committed to speaking before the read was requested.

## A.4 THE FINDING THAT RESHAPES PART B: the camera tool has no verdict

Key-name census over **all 189** camera results, not one row:

    ok 189 (bool)   description 177 (str)   frame 177 (str)   tier 171 (str)
    error 12 (str)  aborted_for_voice 5     look_ms 5         onset 5 (dict)

    keys matching person|people|present|nobody|count|face|empty|roster:  NONE

`description` is prose: n=177, min 61, median 98, max 1,908 chars.

**So the brief's step 2 — "how many of those reads found no person, by its key" —
cannot be answered as written, because there is no such key.** "Nobody is in
frame" exists only inside the model's own paragraph.

**And that reframes the cause.** The model is not ignoring a verdict; **there is
no verdict for anything to ignore.** It writes a description, reaches a conclusion
in prose, and then acts on its own recollection inside a turn already committed to
speech.

**Part B accordingly (ruled by the planning session, recorded here):** the
confirmation **cannot read the roster alone, because the roster IS the phantom** —
the detector tracked a false face, so `n_present` says 1. **The camera's
description is the independent modality**, so it becomes structured: the describe
call gains a closed second question, **`people_in_frame: <int>`**, parsed into a
sibling key of `description` and stripped from the prose (task 132's two-line
technique; unparseable → null), added to the result's documented key list and its
test. **The wake path FAILS CLOSED:** the inner voice reads before any speaking
turn, and only `people_in_frame >= 1` actions one; null or 0 writes the
confirmation row and ends. The prompt line's **parse rate is measured on a Tier B
stand-in first** (40 frames, with and without a person, interleaved) before it
lands on Tier A's camera prompt. The cost to a real greeting — wake to first
speech, before and after — is a number to be reported, not assumed small.

## A.5 Not established

- Whether the 2 reads are the phantom instances he means, or whether phantom
  wakes and camera reads are independently rare. Separating them needs a phantom
  marker on the wake, which does not exist.
- The spoken shape (name-asks, come-closer asks) is **not counted here.** With a
  population of 2 read-and-spoke turns, a classifier over the robot's words would
  be describing two sentences, and the brief's purpose for that count — sizing the
  residue — is already answered by 70-of-72.

---

# Part C (2026-10-03): the TRUE empty-room half, and what it refutes

**Box:** gx10-1, read-only. No worktree (nothing under `brain/`, `perception/`,
`body/`, `mind/`, `tests/` was edited). No restart, no test run, no container
touched. Written by the Opus sub-agent of the gx10-1 worker session.

## C.0 The window, and the post-hoc contamination check

**Closed measurement window: `[2026-10-02T23:14:27.968Z, 2026-10-03T01:21:03.256Z)`
— 2 h 06 m 35 s (7595.3 s).** Opened by the last `person.leave`, closed by the
next `person.enter`. Both bounds from one query, re-run AFTER the capture:

    select ts, json_extract(json,'$.event') from ledger
     where json_extract(json,'$.event') in ('person.enter','person.leave')
       and ts >= '2026-10-02T23:14:00' order by ts;
    -> 2026-10-02T23:14:27.968Z  person.leave     <- window opens
       2026-10-03T01:21:03.256Z  person.enter     <- HE CAME BACK, mid-capture
       2026-10-03T01:23:07.332Z  person.enter
       2026-10-03T01:23:27.781Z  person.enter

**The stricter emptiness test — not one `person.*` row of ANY kind inside it:**

    select json_extract(json,'$.event') ev, count(*) from ledger
     where ts > '2026-10-02T23:14:27.968Z' and ts < '2026-10-03T01:21:03.256Z'
       and json_extract(json,'$.event') like 'person.%' group by 1;
    -> (no rows)

    select count(*) from turns
     where ts > '2026-10-02T23:14:27.968Z' and ts < '2026-10-03T01:21:03.256Z';
    -> 0
    select count(*) from ledger where <same window>
       and json_extract(json,'$.event') in ('turn_request','turn_cut','run_aborted','tts_trace');
    -> 0

So `person.enter`/`leave`, `reappear`, `key_migrated`, `identity_resolved` and
`attentive_flip` are **all zero** in the window; the first of any of them is
`person.enter` at 01:21:03.256Z. Emptiness is corroborated by two sources that
do not depend on the presence detector (zero turns, zero speech).

**THE CAPTURE WAS PARTIALLY VOIDED BY HIS RETURN, AND THAT IS RECORDED AS VOID,
NOT AS A NEGATIVE.** The 20-frame capture ran 01:13:42.335Z - 01:23:13.141Z.
`person.enter` landed at 01:21:03.256Z, inside it. Frames 16-20 (mtimes
01:21:12.875Z - 01:23:13.141Z) are therefore **void as empty-room frames** and
were relabelled `arrival_16..20`; they are a valid SAME-ENCODER present sample
and are kept as one. **Frames 01-15 (01:13:42.335Z - 01:20:43.170Z) are all
strictly before the enter and stand.** The empty half is **15 frames, not 20**.
A 20-frame empty half needs his next absence.

## C.1 REFUTED: the void pair's procedure can NEVER produce an empty half

The 2026-10-02 07:09Z note above says the keyframe store is "a 30-minute rolling
window pruned by mtime (`KEYFRAME_KEEP_S`, sev.py:2096-2102)" and that its
"43 files at the read" were "all from an empty room". **Every clause of that is
wrong, and the first one structurally so.**

`write_keyframe` has **exactly one call site** in the tree:

    $ grep -rn "write_keyframe(" --include=*.py perception/ brain/ mind/ body/ | grep -v "def "
    perception/src/perception/sev.py:3606

and it sits inside `if scored["emitted"]:` (`sev.py:3602-3607`). Its own
docstring's first line is `"""The MID frame of an **emitted event**`. **A frame
exists only where SEV emitted an event.** In 2 h 06 m of corroborated-empty
room SEV emitted **zero**:

    select ifnull(json_extract(json,'$.emitted'),'NULL'), count(*) from ledger
     where json_extract(json,'$.event')='sev_call' and <window>  group by 1;
    -> NULL 622        (no row with emitted=0 or emitted=1 at all)

    select json_extract(json,'$.result_class'), count(*) from ledger
     where json_extract(json,'$.event')='sev_call' and <window>  group by 1;
    -> filtered_absent 464      (the E.9 presence gate declined before the model ran)
       non_event       158      (the model WAS called and answered "none")

**So an empty room produces no keyframes, and the harvest the brief ordered was
impossible before it was attempted.** The frames it did harvest at 07:09:02Z
(mtimes 06:43:55Z - 06:54:32Z) could only have come from a period that emitted
events — i.e. from his presence. And it did:

    select ts, json_extract(json,'$.event') from ledger where ... and ts >= '2026-10-02T05:42:00';
    -> 2026-10-02T05:42:54.698Z person.leave
       2026-10-02T06:43:40.760Z person.enter     <- 25 min before the "empty" harvest
       (then 6 more enters by 06:45:26Z)

The manifest's stated method — "his last `person.leave` was 05:42:54.698Z and
**no `person.enter` followed**" — was false when it was written. The *present*
half's own manifest, written two minutes later, cites that very enter.

Two further corrections to that note:
- `KEYFRAME_KEEP_S = 1800.0` is at **`sev.py:409`**, and the prune loop is at
  **`sev.py:2128-2134`**. The cited `sev.py:2096-2102` is the docstring.
- **It is not a wall-clock rolling window.** The prune runs *only* inside
  `write_keyframe`, so no emit means no prune. Observed directly: at
  2026-10-03T01:09Z the store held **44 files, newest 2026-10-02T23:12:57.461Z**
  — every one of them past `KEYFRAME_KEEP_S`, the oldest 2 h 26 m old. The
  retention window is "30 minutes before the last EMITTED event", and it freezes
  outright when emits stop. Anything that reasons about this store's contents by
  wall clock is wrong.

## C.2 REFUTED: the "19 of 20 byte-identical" was a copy, not a camera

The figure reproduces exactly, and means the opposite of what it was read as:

    $ cd ~/bench-archive/133/frames
    $ for f in present_sev_*.jpg; do b=${f#present_}; [ -f "$b" ] && \
        { [ "$(sha256sum $f|cut -d' ' -f1)" = "$(sha256sum $b|cut -d' ' -f1)" ] \
          && echo SAME || echo DIFF; }; done | sort | uniq -c
    -> 19 SAME,  0 DIFF,  1 present-only (present_sev_1256dcb017d8.jpg),
                         1 empty-only   (sev_c7b5a03a68fa.jpg)
    $ sha256sum present_sev_*.jpg sev_*.jpg | cut -d' ' -f1 | sort -u | wc -l
    -> 21          (40 files, 21 distinct hashes)

**The identity is ACROSS the two halves: the same 19 files were copied twice,
once under each label.** Both manifests cover the same mtime span
(06:45:02Z - 06:54:32Z). WITHIN each half every frame was always distinct —
20 of 20 distinct `sha256` in the "empty" half and 20 of 20 in the "present"
half. There was never a frozen-camera finding here. The pair is void because it
is **one sample labelled two ways**, not because the camera repeated itself.

## C.3 THE FRAME VERDICT: the frames differ, decisively

Same-encoder comparison (`frame.jpg`, perception's console snapshot,
`frame_snapshot.py`, 640x360 q85, written **only on a fresh frame with
`camera == CAMERA_OK`** — `frame_snapshot.py:196`, which is why its mtime
advancing is itself a camera receipt). Pixel figures are mean absolute
difference in grey levels (0-255) on the native 640x360 grid.

| set | n | distinct sha256 | byte-identical pairs | pixel-identical pairs | consecutive MAD min/med/max |
|---|---|---|---|---|---|
| **EMPTY** 01:13:42-01:20:43Z | 15 | **15 of 15** | **0** | 0 of 105 | 8.35 / **12.50** / 21.08 |
| **PRESENT** (same writer) 01:21:12-01:23:13Z | 5 | 5 of 5 | 0 | 0 of 10 | 43.61 / **56.05** / 60.81 |
| PRESENT, SEV keyframes 22:43-23:12Z (1920x1080 -> 640x360) | 22 | 22 of 22 | 0 | 0 of 231 | 41.12 / **60.42** / 69.10 |
| void pair's "empty" half, within itself | 20 | 20 of 20 | 0 | 0 of 190 | 14.99 / 22.06 / 29.09 |
| void pair's "present" half, within itself | 20 | 20 of 20 | 0 | 0 of 190 | 12.62 / 19.65 / 27.02 |

**Across the empty and present halves, same encoder, exact: 15 x 5 = 75 pairs,
`0` byte-identical, `0` pixel-identical, MAD min 9.26 / median 52.08 / max 62.93.**

**Answer to 133's question: YES. The frames differ between a genuinely empty
room and an occupied one, and not one pair out of 75 is identical in bytes or in
pixels.** How many are identical now: **zero**, where before it was 19 of 20 —
and the 19 were a filesystem artefact, not a camera one.

The quantity that separates the halves is not identity but **variance**: an empty
room's frames move ~12.5 grey levels between 30-second samples (sensor noise,
auto-exposure, ambient light), while a room with him in it moves ~56. Stated
honestly, this does not give a clean single-frame threshold — the cross-half
minimum (9.26) sits *below* the empty half's own maximum (21.08), so one frame
pair cannot be classified by MAD alone. It is a strong *distributional*
separation, not a per-frame test.

**The camera was never frozen, over 101,340 frames:**

    select count(*) rows, sum(json_extract(json,'$.frames_in')), sum(json_extract(json,'$.frames_fresh')),
           sum(json_extract(json,'$.frames_unchanged')), min(json_extract(json,'$.camera_ok')),
           max(json_extract(json,'$.camera_frozen_s')), max(json_extract(json,'$.camera_dark_s'))
      from ledger where json_extract(json,'$.event')='tick_summary' and <window>;
    -> 126 rows | 101340 in | 78599 fresh | 22741 unchanged | camera_ok min 1
       | max camera_frozen_s 0.139 | max camera_dark_s 0.0

22.4 % of frames arrive byte-unchanged in the empty window. The control: the same
figure over the 22:43:00Z-23:14:27.968Z **present** window is 5435 / 24709 =
**22.0 %**. The unchanged fraction is the camera's, not the room's. And the
capture's own receipt: **20 of 20 polls at 30 s found a newer `frame.jpg` mtime,
zero `SKIP_UNCHANGED_MTIME`.**

## C.4 THE DETECTOR VERDICT (kept separate from the frames)

### C.4.1 In an empty room the presence detector is RIGHT, on every instrument

- `room_now.n_present` = **0**, on **11 of 11** samples over 01:15:42Z-01:20:42Z
  (`~/bench-archive/133/room_now_samples-20261003.tsv`), with `updated_at`
  advancing on every sample — the liveness control that stops a flat reading
  being a dead writer:

      select key, ts, updated_at, writer, json_extract(json,'$.n_present') from state where key='room_now';

- the live face detector reports **0 faces**: `len(faces["faces"]) == 0` in
  `$XDG_RUNTIME_DIR/hexapod/faces.json`, re-read with its `ts` advancing.
- **0** `person.*` ledger rows (C.0).
- **0** SEV events in **622** `sev_call`s (C.1), of which **158 were real model
  calls that answered "none"** (`non_event` / `model_none`) — so the zero was
  *measured*, not merely unobserved.
- **0** presence wakes. All 42 `wake_delivered` rows carry a different cause:

      select json_extract(json,'$.wake_event'), sum(json_extract(json,'$.spoke')), count(*)
        from ledger where json_extract(json,'$.event')='wake_delivered' and <window> group by 1;
      -> scene.lighting_change | 0 | 41
         person.leave          | 0 |  1

  41 of 42 wakes are lighting-change wakes, one is the leave itself, and
  **`spoke` is 0 on all 42**.

**Liveness controls for every zero above**, over the same window: `gist_call`
**126 of 126 with `ok=1`** (so the Tier B VL path was alive throughout);
`tick_summary` 126 rows, one a minute, through to the window's close.

**This is the opposite of the phantom the task was written about.** Over 2 h 06 m
the detector claimed a person **zero** times.

### C.4.2 While he WAS there, it read 0 — and this reproduces the void pair's claim

The brief's suspicion that `n_present` "read 0 while Ryan was present AND
speaking" could not be checked against 06:45:54Z (the `state` table is one
overwritten row with no history). **It has now been reproduced live.** Of the 9
roster samples taken after `person.enter` at 01:21:03.256Z:

    01:21:12.484Z  1      01:22:42.519Z  1      01:24:12.543Z  1
    01:21:42.473Z  1      01:23:12.525Z  1      01:24:42.549Z  0   <-- FALSE ZERO
    01:22:12.510Z  0 <-- FALSE ZERO      01:23:42.533Z  1      01:25:12.559Z  1

**2 of 9 (22 %) read 0 with him demonstrably present** — corroborated not by the
detector but by `turns`:

    select ts, speech_outcome, spoken_ms, chunks from turns where ts >= '2026-10-03T01:13:42.335Z';
    -> 01:21:22.994Z | (null) | | |      01:23:33.020Z | (null) | | |
       01:21:25.367Z | spoken | 2480 | 1    01:23:37.428Z | spoken | 7820 | 3

It tracked his return within **9.2 s** and then dropped him twice in four
minutes. **The roster's fault in this record is the FALSE ZERO, not the false
one.** This is the A.2 flap, now timed.

**This bears directly on Part B's ruled design.** Part B says the wake path
"FAILS CLOSED: ... only `people_in_frame >= 1` actions one; null or 0 writes the
confirmation row and ends." The failure mode measured here — a present person
read as absent at a 22 % rate — means a fail-closed gate would **suppress real
greetings**, which is the complaint from the other side. Part B should be
re-read against this before it is built; I do not rule on it.

### C.4.3 The object churn: real, ~9/min, and NOT people — it is HEAD MOTION

Your figures reproduce, on my own closed window:

    select json_extract(json,'$.event'), count(*) from ledger where <window>
      and json_extract(json,'$.event') in ('object.enter','object.leave','sev_call') group by 1;
    -> object.enter 1168 | object.leave 1177 | sev_call 622

(You had 1167 / 1177 / 621 on a window ending earlier; the +1 / +1 are rows that
landed between the two readings.) Over 126.59 min that is **9.23 enter/min and
9.30 leave/min**, so "~10/min of churn with nobody there" is right.

**But none of it is a person:**

    select json_extract(json,'$.label'), count(*) from ledger
     where json_extract(json,'$.event')='object.enter' and <window> group by 1 order by 2 desc;
    -> bottle 192, keyboard 161, armchair 140, microphone_stand 129, headphones 107,
       poster 105, toy_airplane 93, screen 52, desk 38, shelf 33, lamp 33,
       lamp_head 17, action_figure 16, lamp_base 14, globe 13, lamp_arm 12,
       book 11, lamp_shade 1, figurine 1          (19 labels, same shape on object.leave)

    select count(*) from ledger where <window>
      and json_extract(json,'$.event') in ('object.enter','object.leave')
      and json_extract(json,'$.label')='person';
    -> 0

**Zero `person` labels. The object churn is not the phantom mechanism and must
not be counted as it.** It is immovable furniture — a desk, a shelf, a poster,
a microphone stand — entering and leaving 2345 times in two hours.

**It is a fault, and its cause is the robot's own head.** The hypothesis "the
camera pans, so fixed furniture crosses the frame edge" predicts that the churn
stops when the head stops. The robot reached `resting=1, depth=1.0` at
**2026-10-03T00:45:01.684Z** (`body.rest`, ramping `depth` 0.0 -> 1.0 from
23:56Z). Split the window there:

    select case when ts < '2026-10-03T00:45:01.684Z' then 'A head moving' else 'B at rest' end,
           json_extract(json,'$.event'), count(*) from ledger where <window>
     and json_extract(json,'$.event') in ('object.enter','object.leave','body.pose','sev_call') group by 1,2;

| segment | minutes | `body.pose` | `object.enter` | `object.leave` | enter/min | `sev_call` |
|---|---|---|---|---|---|---|
| A, head moving 23:14:28-00:45:02 | 90.56 | 1654 | 1160 | 1176 | **12.81** | 620 |
| B, at rest 00:45:02-01:21:03 | 36.02 | **0** | **8** | **1** | **0.22** | 2 |

**A 58-fold collapse in churn the moment head motion stopped**, in the same empty
room, same camera, `camera_ok=1` and `camera_dark_s=0.0` throughout both
segments, and `tick_summary`/`gist_call` still writing once a minute in segment B
as the liveness control. The last `body.pose` is 00:42:25.768Z; the last
`object.leave` 00:45:33.107Z.

For completeness, the competing cause is weaker: of 1168 enters, **480** fall
within ±30 s of one of the 41 `scene.lighting_change` rows, which cover ~32 % of
the window — enrichment, but 688 enters (59 %) are nowhere near one, and all 41
lighting changes are inside segment A anyway.

**Verdict: ~9/min of object churn in an empty room is a real fault of the object
tracker's hysteresis — it re-admits a static object as a new arrival when the
camera's view shifts — but it is a DIFFERENT fault from the phantom person, and
133 should not spend its budget on it.** `sev_call`'s 622 is also explained and
is not churn: 464 are `filtered_absent` presence-gate declines and 158 are
honest `model_none` answers.

## C.5 Two instrument traps found while reading, worth fixing

1. **`state.ts` is not the row's asof.** `room_now` carries
   `ts = 2026-09-06T13:03:52.999Z` — **27 days stale** — while `updated_at`
   tracks to the second. 151 of 289 `state` rows have `ts` more than a day
   behind `updated_at`. Anything that reads `state.ts` as freshness is reading a
   month-old number. (Counted by prefix, no keys listed.)
2. **A low-fire decline leaves no row, while a motion decline does.**
   `sev.py:2661-2667` writes a `result_class='filtered_absent'` row for the
   motion trigger under a comment that says "THE DECLINE IS A ROW, not only a
   counter ... an outcome with no row is an outcome no reader can find."
   `sev.py:2673-2684` takes the same decision for the low-fire trigger and
   **returns without a row**. Observed consequence: `sev_call` stops dead at
   00:45:02.038Z and there are **no SEV rows at all for the last 36 minutes** of
   the window, though SEV is running and deciding. The principle the comment
   states is applied to one of the two triggers.

(Not a fault: `sev_silent` fired 4 times at `silent_s ~75.07`, `threshold_s 75.0`,
each recovered within 20 s, `lowfire_gated=1`; its `describes`/`emits` counters
are flat at 6600/983 across all four, consistent with C.1.)

## C.6 Artefacts, outside the repo

    ~/bench-archive/133/frames-manifest-20261003.txt            (window, method, caveats)
    ~/bench-archive/133/empty-frames-20261003/empty_01..15.jpg  15 EMPTY, 640x360, 1.1 MB total
    ~/bench-archive/133/empty-frames-20261003/arrival_16..20.jpg 5 void-as-empty / valid PRESENT
    ~/bench-archive/133/empty-frames-20261003/{capture.log,SHA256SUMS}
    ~/bench-archive/133/present-keyframes-20261002T2243/        22 SEV keyframes, 4.0 MB
    ~/bench-archive/133/room_now_samples-20261003.tsv           20 roster samples

13 MB total under `~/bench-archive/133`. **No image was written under the repo on
either box** (`find /home/ryan/Repos/Hexapod -name '*.jpg' -newermt '2026-10-03'`
returns nothing) and nothing was written under `bench/`. Removal to be recorded
when 133's bench ends.

## C.7 Not established

- Whether the detector produces phantom PEOPLE at all in conditions this window
  did not contain. It produced none in 2 h 06 m, but results 113's causes (his
  face under lighting, a wall picture) are conditions of *his* presence or of
  particular light, and this window had him absent and `camera_dark_s = 0.0`
  throughout. **A zero here does not retire the phantom.**
- The empty half is **15 frames, not the 20** the bench wants. The missing 5 need
  his next absence; the procedure is in `frames-manifest-20261003.txt` and takes
  ten minutes.
- The false-zero rate is **2 of 9 samples over four minutes**. That is enough to
  establish the failure exists and reproduces; it is not a rate.
- The 640x360 empty half and the 1920x1080 SEV keyframe present half are **not
  byte-comparable** (different encoders). Only the 15-vs-5 same-writer comparison
  in C.3 is exact; the keyframe row of that table is within-set only.
