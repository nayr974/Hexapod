# 802 Part B: which arm reads his gestures (NEAR pass)

**NEAR only, one hold per gesture: every per-gesture number below is ONE sample.**
A second NEAR pass, or the FAR pass, would make a fitted arm scoreable.

A MEASUREMENT (decision 348: a bench arm; no live pose or gesture event is built).
Raw rows are under `bench/802/raw/` (ids, labels, counts and times; no frame, crop
or landmark array). Times are UTC from the box's clock.

## The material

- Session S2 `g-20261205T222055Z`: 1,425 frames at ~8.7 Hz, 1920x1080, from 22:20:55Z to 22:23:38Z.
- 22 `yardstick.gesture` rows (ledger ids 8813606-8814002), one per prompt: 16 gestures and 6 lookalikes labelled `none`.
- All 22 rows are `distance: near` and none is a redo.
- S1 `g-20261205T222032Z` (a false start, 1 row) is excluded.
- FAR was not recorded.

The rows were read `mode=ro` from gx10-1. The frames were copied into mode-700 dirs on gx10-2, with symlinks to the archive on gx10-1, and are removed after.
A hold's frames are those whose `captured_at` lies between the row's `t_start` and `t_end`: 21 to 74 frames per hold.

## The arms

| arm | what | device | input per hold |
|---|---|---|---|
| G0 | the current vision path: Tier A (`qwen3.8-flash-next`) on an mp4 of the hold (`sev.build_clip`, 2 Hz, 960 px), one closed question: which of the 16, or none | gx10-1 GPU (Tier A), run on gx10-1 | 5-14 frames at 2 Hz |
| G1 | Qwen4-35B-A3B (MTP 1), the same question | gx10-2 GPU, in 787's Tier B window | 6 of the hold's 2 Hz frames, evenly spaced, 960 px, as 6 images (the bench engine's image limit was raised to 6; the 5-frame hold repeats one; the row's `frames_sent` is the 2 Hz count) |
| G2 | MediaPipe hand + pose landmarks, UNFITTED: the pretrained gesture head where it has the gesture, fixed rules for the rest | gx10-2 CPU (bench venv) | every frame in the hold |
| FAR | not recorded | - | - |

**G2's rules were committed before any output on his frames was looked at.** The commit is `6d21e2c07`
(`bench/802/g2_rules.py`, `g2_run.py`), pushed to `review/787-802` at 23:14:28Z. G2 ran at 23:14:48Z.
- The head's classes map as: Open_Palm to stop, Thumb_Up to thumbs_up, Thumb_Down to thumbs_down, Victory to peace, Pointing_Up to one_moment.
- The geometric rules cover:
  - finger extension (tip against PIP distance from the wrist);
  - the thumb out;
  - hand at the mouth, ear or chest (in shoulder widths);
  - index direction (up, foreshortened at the camera, or elsewhere);
  - oscillation of the nose and wrist (nod, shake, wave);
  - a swing in the finger count (beckon);
  - a shoulder rise (shrug).
- Every threshold is a round number stated in the file. Nothing was tuned.

No fitted G2 was run, so there is no "upper bound" line.

Commands:
- G0: on gx10-1, `BENCH_WATCH=local BENCH787_SCRATCH=~/bench787 ~/bench787/venv/bin/python -I bench/787/arms787.py gestures G0`.
- G1: inside `python -I bench/787/window_a4.py` on gx10-2.
- G2: `python3 -I bench/787/guarded.py bench/802/raw/windows.jsonl -- strace … venv/bin/python -I bench/802/g2_run.py <dump> <S2 dir> <model dir> bench/802/raw/G2.jsonl`.
- Tables: `python3 -I bench/787/report787.py <dump>` plus the one-liners in `bench/802/raw/notes.txt`.

**Bench guard.** All three arms ran under `tools/benchguard.py`. His last voice turn was 23:01:39.178Z.

| arm | window | age at start | onset |
|---|---|---|---|
| G2 | 23:14:48-23:15:50Z | 790 s | none |
| G0 | 23:39:08-23:39:47Z | 2,249 s | none |
| G1 | 23:54:40-23:55:06Z | 3,181 s | none |

## Per prompt (one hold each)

| prompt | truth | G0 | G1 | G2 | FAR |
|---|---|---|---|---|---|
| stop | stop | none | none | nod | not recorded |
| shh | shh | **shh** | **shh** | nod | not recorded |
| one_moment | one_moment | none | **one_moment** | nod | not recorded |
| phone_to_ear | phone_to_ear | **phone_to_ear** | cupped_ear | nod | not recorded |
| cupped_ear | cupped_ear | **cupped_ear** | **cupped_ear** | beckon | not recorded |
| thumbs_up | thumbs_up | **thumbs_up** | **thumbs_up** | nod | not recorded |
| thumbs_down | thumbs_down | thumbs_up | **thumbs_down** | nod | not recorded |
| nod | nod | none | none | **nod** | not recorded |
| head_shake | head_shake | none | none | nod | not recorded |
| shrug | shrug | none | none | head_shake | not recorded |
| wave | wave | **wave** | **wave** | nod | not recorded |
| beckon | beckon | wave | none | wave | not recorded |
| point_object | point_object | none | point_robot | wave | not recorded |
| point_robot | point_robot | **point_robot** | **point_robot** | beckon | not recorded |
| point_self | point_self | point_robot | **point_self** | beckon | not recorded |
| peace | peace | **peace** | **peace** | nod | not recorded |

| arm | gestures right (n=16) | lookalikes called a gesture (n=6) | which |
|---|---|---|---|
| G0 | 7/16 | **0/6** | - |
| G1 | 9/16 | **2/6** | scratch_head -> cupped_ear, chin_on_hand -> cupped_ear |
| G2 | 1/16 | **6/6** | nod 2, beckon 2, wave 2 |
| FAR | not recorded | not recorded | - |

Neither VLM read nod, head_shake or shrug: G0 and G1 both said `none`. Those three are motion over the hold, not a pose.
G2's nod is right only because its nod rule fired on 12 of the 22 holds.

## Timing: frame to decision

| arm | median | p90 | max | device | what is timed |
|---|---|---|---|---|---|
| G0 | 1.79 s | 2.62 s | 2.85 s | Tier A on gx10-1 GPU | the hold's frames in hand (mux + request) to the answer; 2,218 prompt tokens median |
| G1 | 1.18 s | 1.23 s | 1.25 s | Qwen4 bench engine, gx10-2 GPU | 6 images in hand to the answer; 3,227 prompt tokens median |
| G2 | 61.9 ms | 83.5 ms | - | gx10-2 CPU (Grace), MediaPipe XNNPACK | per frame, decoded RGB to the frame's label (hand + pose landmarks + head + rules), 814 frames; JPEG decode adds 12.9 ms median |

G0 and G1 decide on a hold that has already ended. G2's per-frame time is a decision on one frame. Its temporal rules (wave, beckon, nod, shake, shrug) need the hold.

## G2: hand detected and landmark confidence, per prompt

| prompt | frames with a hand | handedness score (median) | head top score (median) | pose face visibility (median) |
|---|---|---|---|---|
| stop | 35/40 | 0.980 | 0.624 | 1.000 |
| shh | 35/40 | 0.992 | 0.675 | 1.000 |
| one_moment | 34/35 | 0.983 | 0.686 | 1.000 |
| phone_to_ear | 44/51 | 0.986 | 0.935 | 0.999 |
| cupped_ear | 33/36 | 0.954 | 0.710 | 1.000 |
| thumbs_up | 26/29 | 0.981 | 0.689 | 1.000 |
| thumbs_down | 27/30 | 0.980 | 0.723 | 1.000 |
| nod | 31/31 | 0.987 | 0.581 | 0.999 |
| head_shake | 26/26 | 0.985 | 0.610 | 1.000 |
| shrug | 28/28 | 0.978 | 0.592 | 1.000 |
| wave | 27/29 | 0.984 | 0.669 | 1.000 |
| beckon | 29/32 | 0.983 | 0.677 | 1.000 |
| point_object | 74/74 | 0.985 | 0.647 | 1.000 |
| point_robot | 29/33 | 0.988 | 0.685 | 0.999 |
| point_self | 31/31 | 0.990 | 0.772 | 1.000 |
| peace | 25/28 | 0.990 | 0.674 | 1.000 |
| scratch_head (none) | 14/39 | 0.977 | 0.682 | 1.000 |
| stretch (none) | 30/54 | 0.980 | 0.631 | 0.999 |
| drink_mug (none) | 18/43 | 0.989 | 0.803 | 0.999 |
| chin_on_hand (none) | 36/41 | 0.986 | 0.635 | 0.999 |
| reach (none) | 12/21 | 0.943 | 0.693 | 1.000 |
| phone_in_front (none) | 41/43 | 0.971 | 0.707 | 1.000 |

The pose landmarks were found on 785 of 814 frames.

The landmarks are found, so detection is not what failed. The committed rules are what failed:
- The oscillation threshold (0.06 shoulder widths) counts landmark jitter as a nod on most holds.
- The 1.15 extension ratio makes most hands read as an open "stop".

**Diagnostic, not a score (read after the outputs).** Taking each hold's most frequent non-None class from the pretrained head alone:
- It names the gesture on all five holds it has a class for: stop, one_moment, thumbs_up, thumbs_down, peace. That is 5/16.
- It calls 3/6 lookalikes a gesture (chin_on_hand, scratch_head, drink_mug).
- It calls shh `one_moment` (Pointing_Up) and cupped_ear `stop` (Open_Palm).

Changing the rules after this read would be a new commit and a new pass, not this one.

## G2's model, package and what it sent

| item | value |
|---|---|
| package | `mediapipe==1.3.0` and its dependencies, installed by hash (`uv pip --require-hashes`, `bench/802/raw/g2_requirements.txt`) into a bench venv on gx10-2, not the live venv |
| hand model | `gesture_recognizer.task` (float16/1): hand_landmarker + canned gesture head, sha256 `97952348cf6a6a4915c2ea1496b4b37ebabc50cbbf80571435643c455f2b0482` |
| pose model | `pose_landmarker_lite.task` (float16/1), sha256 `59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a` |
| source | public download with no token from `storage.googleapis.com/mediapipe-models/` |
| licence | Apache-2.0 |

**A send was found AFTER the first run, not before it.** The pre-run read covered the package's Python files: no `urllib`, `requests` or `http.client`; URLs only in comments.
That read missed the native library. The run was under `strace`, and it shows `libmediapipe.so`'s C API (fed certifi's CA bundle by `base_options.py`) at process end, after the last frame:
- one DNS lookup;
- one TLS connection to Google (2001:4860:4843:400:: port 443);
- writes of 1,492 bytes (the ClientHello), then 80, 371, 48, 31, 48 and 24 bytes.

That is about 0.6 KB of application data: a usage log. It cannot hold a frame (~160 KB) and holds no landmark output of size.
It is a breach of the brief's "read what they send before the first run", and is reported as one (`bench/802/raw/g2_model.txt`).
G2 was not run again. Any rerun should block egress for the process first.

## Left open

- A fitted G2 cannot be scored until a second NEAR pass or the FAR pass exists. The runner keeps every hold's frames, so it is ready.
- The G2 rules as committed fail. Any revision is a new commit, made before its own pass.
- `docs/architecture/personality.md`: no audit row changed. This is a measurement for the vision yardstick paragraph (780/781/787, 2.2); nothing is built from 802 until he has seen it (decision 358).
