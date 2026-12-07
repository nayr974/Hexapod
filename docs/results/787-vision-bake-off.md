# 787: the vision bake-off on his yardstick (Parts 2 and 3)

A MEASUREMENT (decisions 348, 351; `docs/architecture/personality.md` 2.2). It scores
each arm's closed answers against Ryan's own labels. It chooses no model and changes
nothing the robot runs. Raw rows are under `bench/787/raw/` (ids and text only; no
frame, crop or image). Times are UTC from each box's clock, written by the scripts.

## The yardstick (read once, `mode=ro`)

Frozen 2026-12-05T22:24:01.341Z, version 2: 120 items (66 clips, 54 gists), labelled
120/120, none skipped. The read is `tools/bakeoff.py`'s `SAMPLE_SQL` and `LABELS_SQL` (newest
row per clip), streamed from gx10-1 by `ssh ryan@192.168.88.1 python3 -` into a mode-600 dump.
Label counts:

| question | his labels |
|---|---|
| people | 0: 59, 1: 61, 2+: 0 |
| doing | other 62, desk 50, eating 3, idle 3, moving 1, talking 1, resting 0 |
| interruptible | free 82, occupied 31, partly 7 |
| description (clips) | right 53, partly 10, wrong 3 |

## How the arms ran

The current readers are copied from `perception/gist.py` and `perception/sev.py`.
- **Tier B gist:** `GIST_SYSTEM` + `QUESTION`, one JPEG at 640 px q85, 81 tokens, thinking off, sampling 0.2/0.8/20.
- **Tier A scene describe:** `sev.PROMPT` over `sev.build_clip`'s mp4 (2 Hz, 960 px), 256 tokens.

Every request went straight to the engine at priority 10. No request passed through the brain and none used session `reachy`.

Mappings were fixed before any arm ran (`bench/787/arms787.py` docstring):
- gist `interruptible` 0..1 maps to free (>= 0.67), occupied (<= 0.33), otherwise partly;
- `people_in_frame` maps to 0, 1 or 2+;
- `activity` is kept as the model said it (`unknown` is scored wrong).

For a clip, the closed answers come from a gist read on its middle frame. The current path has no other closed reading of a clip.

| arm | what | where |
|---|---|---|
| recorded | what the reader answered at the time (sample's candidate; gists only: a clip's candidate has no closed answers) | none |
| A0 | the current path: gist on Tier B; clips also Tier A's describe on the mp4 | harness on gx10-1 (Tier A is loopback-only there; gx10-1's sshd refuses forwarding), Tier B over the LAN |
| A1 | sharper input: wide frame + native-res crop (20 % pad, edge <= 768) round each person box; Tier B takes ONE image, so one composite (wide at 640 on top, crops below); Tier A gets the crops beside the mp4 | gx10-1 |
| A2 | grounded: the detectors' facts first (person boxes, named faces from the item's room row, objects in view) | gx10-1 |
| A3 | scene items only: what-changed prompt over the first and last frame (960 px), Tier A, its four lines parsed | gx10-1 |
| A4off / A4low | Qwen4-35B-A3B (MTP 1) on the gist's read: thinking off; `reasoning_effort: low` (decision 351, ceiling raised to 2048 so thinking cannot eat the lines: max used 1430) | gx10-2 bench engine 127.0.0.1:18404, Tier B window |
| P3a | Part 3: Qwen3-VL-2B-Instruct, the gist's read, closed questions only | gx10-2 beside the live units, 127.0.0.1:18420 |
| P3b | Part 3: LFM2.5-VL-1.6B, same | gx10-2 beside the live units |

Detector facts (`bench/787/raw/facts.jsonl`, `python -I bench/787/detect_facts.py …`) come from perception's
`ObjectDetector` on the legacy baked-vocabulary YOLO-World graph, on CPU with `person` kept.
The live YOLOE-26s graph takes its vocabulary as a tensor input, so it was not rebuilt here.
On the 120 frames, 60 have one person box and 60 have none.

**Bench guard.** Every live arm ran under `tools/benchguard.py`, with its start check and onset watch.
His last voice turn stood at 23:01:39.178Z throughout. Ages at each arm's start were 1,123 s (A0) to 4,731 s (P3b).
No onset came and no arm was stopped. No arm hit planning's 30-minute bound, so none is marked "run beside his turns".
Records: `bench/787/raw/windows_gx10-1.jsonl` and `windows.jsonl`.

| arm | window (UTC) |
|---|---|
| A0 | 23:20:22-23:25:12Z |
| A1 | 23:27:48-23:33:00Z |
| A2 | 23:33:00-23:36:39Z |
| A3 | 23:36:39-23:39:08Z |
| A4off | 23:42:13-23:44:04Z |
| A4low | 23:44:05-23:54:39Z |
| P3a | 00:02:12-00:03:11Z |
| P3b | 00:20:29-00:21:28Z |

Commands:
- gx10-1: `BENCH_WATCH=local BENCH787_SCRATCH=~/bench787 ~/bench787/venv/bin/python -I bench/787/arms787.py run A0|A1|A2` and `run A3 clip`.
- gx10-2: `python -I bench/787/window_a4.py` (A4) and `sh bench/787/part3.sh P3a|P3b <model dir>`.
- Every table below: `python3 -I bench/787/report787.py <dump>` (`bench/787/raw/score787.json`).

## The Tier B window (A4)

Log: `bench/787/raw/window_a4.txt`. The steps followed 783:
1. The start check passed at 23:40:04.293Z (his last turn 2,305 s old).
2. The restore timer was armed **first**: `bench787-restore`, +5,400 s, `systemctl --user start tier-b-qwen36-a3b.service`.
3. memguard was started (stops the bench below 20 GiB).
4. Tier B was stopped with `--job-mode=ignore-dependencies`. TTS and STT stayed active.
5. The bench engine was `bench/783/run_bench.sh` + MTP 1 + an image limit of 6. It was ready at 23:42:12.843Z.

**Tier B window:**
- down 2026-12-05T23:40:06.777Z to 23:58:45.539Z (18 min 39 s);
- back active with `/v1/models` answering and NRestarts 0, watchdog active;
- `/health` 200 on 192.168.88.3:8004 on a later read;
- timer and memguard stopped.

MemAvailable low was 46.7 GiB (`memguard.log`), against a 16 GiB floor.

## Results: right/n per labelled answer (n = his labels with that answer)

Fewer than 5 labelled items gets no score. people=2+ (n=0), and doing=idle, eating, talking, moving and
resting (n=3, 3, 1, 1, 0), are "too few to score" for every arm, so those columns are not repeated.
A3 answers clips only (66) and recorded gists only (54), so their n is in each cell, not the header.

| arm | people=0 (59) | people=1 (61) | doing=desk (50) | doing, all non-other (58) | free (82) | partly (7) | occupied (31) |
|---|---|---|---|---|---|---|---|
| recorded | 40/40 (100%) | 14/14 (100%) | 10/11 (91%) | 11/14 (79%) | 0/47 (0%) | too few to score (n=1) | 0/6 (0%) |
| A0 | 58/59 (98%) | 58/61 (95%) | 47/50 (94%) | 50/58 (86%) | 60/82 (73%) | 3/7 (43%) | 23/31 (74%) |
| A1 | 58/59 (98%) | 59/61 (97%) | 47/50 (94%) | 49/58 (84%) | 60/82 (73%) | 1/7 (14%) | 30/31 (97%) |
| A2 | 58/59 (98%) | 59/61 (97%) | 44/50 (88%) | 46/58 (79%) | 61/82 (74%) | 1/7 (14%) | 25/31 (81%) |
| A3 | 18/19 (95%) | 45/47 (96%) | 17/39 (44%) | 22/44 (50%) | 26/35 (74%) | 2/6 (33%) | 10/25 (40%) |
| A4off | 55/59 (93%) | 59/61 (97%) | 41/50 (82%) | 43/58 (74%) | 71/82 (87%) | 3/7 (43%) | 4/31 (13%) |
| A4low | 58/59 (98%) | 59/61 (97%) | 44/50 (88%) | 46/58 (79%) | 51/82 (62%) | 6/7 (86%) | 9/31 (29%) |
| P3a | 57/59 (97%) | 59/61 (97%) | 0/50 (0%) | 6/58 (10%) | 80/82 (98%) | 0/7 (0%) | 1/31 (3%) |
| P3b | 26/59 (44%) | 60/61 (98%) | 0/50 (0%) | 1/58 (2%) | 0/82 (0%) | 0/7 (0%) | 31/31 (100%) |

Totals (right/n): people, then interruptible.
- A0: 116/120, 86/120
- A1: 117/120, 91/120
- A2: 117/120, 87/120
- A3: 63/66, 38/66
- A4off: 114/120, 78/120
- A4low: 117/120, 66/120
- P3a: 116/120, 81/120
- P3b: 86/120, 31/120

No arm left a row in error. A0 gave one gist with no `people_in_frame` line.

The recorded arm's interruptible is a number, not one of the page's three. The landed harness leaves it
unanswered, so it reads 0/n.

By kind (people + interruptible + non-other doing): A0 clip 141/176 (80%), gist 111/122 (91%); A1
146/176 (83%), 111/122 (91%); A2 138/176 (78%), 112/122 (92%); A4off 129/176 (73%), 106/122 (87%);
A4low 128/176 (73%), 101/122 (83%).

## What each arm calls his `other` (62 items, a distribution, not scored)

| arm | answers on the items he labelled `other` |
|---|---|
| recorded (gists, 40) | unknown 30, idle 10 |
| A0 | idle 61, desk 1 |
| A1 | idle 61, desk 1 |
| A2 | idle 52, unknown 9, desk 1 |
| A3 (clips, 22) | idle 18, desk 4 |
| A4off | unknown 56, desk 5, idle 1 |
| A4low | unknown 60, desk 2 |
| P3a | unknown 42, idle 19, talking 1 |
| P3b | unknown 50, talking 7, 5 unparsed (the enum echoed back) |

## Time and tokens (wall from frames in hand to answer; median / p90)

| arm | gist items (s) | clip items (s) | tokens in / out (median) | device |
|---|---|---|---|---|
| A0 | 0.54 / 0.92 | 3.70 / 5.02 (describe + gist) | 2,205 / 41 | Tier A gx10-1 GPU + Tier B gx10-2 GPU |
| A1 | 0.51 / 0.98 | 4.08 / 5.52 | 2,751 / 41 | same |
| A2 | 0.52 / 0.81 | 2.79 / 3.30 | 2,412 / 41 | same |
| A3 | - | 2.29 / 2.56 | 1,167 / 33 | Tier A |
| A4off | 0.89 / 1.10 | 1.00 / 1.12 (gist read only) | 421 / 38.5 | gx10-2 GPU, MTP 1 |
| A4low | 4.57 / 10.98 | 4.30 / 6.86 | 420 / 212 | same |
| P3a | 0.44 / 0.48 | 0.44 / 0.47 | 404 / 17 | gx10-2 GPU, 0.08 share, 4.24 GiB weights |
| P3b | 0.30 / 0.34 | 0.31 / 0.34 | 407 / 18 | gx10-2 GPU, 0.08 share, 3.0 GiB weights |

A gist read costs about 410 prompt tokens on every model (A0 gist items: median 410). A0-A2's higher medians are the clip items' mp4 on Tier A.

## Part 3: the two small models (speed, closed questions only)

The candidates were LFM2.5-VL, a small Qwen3-VL, FastVLM and SmolVLM2. Each card and file list was read before its first run (`bench/787/raw/models.txt`):
- pinned revision;
- sha256 of every file, equal to its LFS id;
- no `.py` and no `auto_map`;
- public download with no token.

FastVLM was not tried: its card's licence is `apple-amlr` (Apple's ML research licence).
- **Qwen3-VL-2B-Instruct** (Apache-2.0). Loaded beside the live units in 2 min 54 s. MemAvailable low 35.6 GiB (P3b: 36.3 GiB; `memguard_P3*.log`).
- **SmolVLM2-2.2B-Instruct** (Apache-2.0). **Did not load**: its processor imports `num2words`, which the v0.28.0 image lacks (`startlines_smolvlm2_failed.log`). Installing into the image was not done.
- **LFM2.5-VL-1.6B** (LFM Open License v1.0; free below 10 M USD revenue). Ran in its place.

Both small models are fast: 0.3-0.45 s per frame, against 0.54 s for the live gist read. Both count people near the live path.
Neither answers `doing`: 0/50 on `desk`. Each pins `interruptible` to one value: P3a says free 98 % of the time and P3b says occupied always.
On these answers neither replaces the gist read without its own prompt. That would be a new arm, not run.

## The blind pair list (descriptions; not scored)

`python3 -I bench/787/report787.py` calls `bakeoff.blind_pairs` over the arms that describe clips, with current A0 and a seeded shuffle.
- The harness's closed-question rank picks the best two: **A1 and A2**.
- The output is `bench/787/raw/pairs.jsonl`: 132 pairs on 66 clips, with no arm name in the file.
- The key is held separately in `bench/787/raw/pairs_key.json`.
- 81 of the 132 pairs show the same text on both sides, because a crop or the facts did not change the describe's three lines.

The page on which he picks is not built.

## Read (no verdict; his choice)

- **people.** Every arm but P3b is at 93-98 % on both answers. The current path (A0) is already 116/120.
- **doing.** The current path is best on what he labelled `desk` (47/50). Grounding (A2) and Qwen4 do not beat it.
  On his `other` items A0 says `idle` 61 of 62 times. Qwen4 says `unknown`.
- **interruptible.** A0 is 86/120. A1 (crops) is 91/120, and the gain is on `occupied` (30/31 against 23/31).
  Qwen4 is worse at both thinking settings: occupied 4/31 with thinking off, and 9/31 at low.
- **Qwen4 (decision 351).** Thinking off is slower per gist than A0's Tier B read (0.89 s against 0.54 s on the same ~410-token prompt) and gets fewer right.
  Low thinking costs 4.6 s median and does not improve the totals.

## Left open

- The `partly` answer has n=7: it is scored, but every arm's figure rests on 7 items.
- people=2+ has no labelled item, so no arm can be scored on it.
- The A1 composite and the A2 facts used the legacy detector graph, not the live one.
- Gists in the sample were read live by Tier A or Tier B (`perception.gist.tier_for`). A0 reads all of them on Tier B.

## Blind pairs: his judgement (2026-12-07)

He answered on the console's blind-pairs card, 02:20:44-02:33:38Z on 12-07.
- **Pairs judged:** all 51 served. These are the pairs whose two descriptions differ; 81 of the 132 are identical and were not shown. There are 52 rows, one of them a re-answer; the newest row counts.
- **Answers:** no `both wrong`, no notes, no skip.
- **Arm names:** each was resolved on gx10-1 from the key (`brain/console/blind_pairs.py`) and read from his ledger rows. The key never left the box.
- **Command:** `bench/787/raw/blind_tally.sql`, read-only. Its output is `bench/787/raw/blind_tally.txt`.

| pair | A0 (current) better | other better | same | n |
|---|---|---|---|---|
| A0 v A1 (sharper crops) | 12 | 6 | 6 | 24 |
| A0 v A2 (grounding facts) | 11 | 8 | 8 | 27 |
| all | 23 | 14 | 14 | 51 |

Split by his label for the clip (A0 better / other better / same):

| his `interruptible` | A0 v A1 | A0 v A2 |
|---|---|---|
| occupied | 7 / 3 / 3 | 5 / 6 / 5 |
| free | 2 / 3 / 3 | 4 / 2 / 2 |
| partly | 3 / 0 / 0 | 2 / 0 / 1 |

By `doing`, `desk` holds most pairs: A0 v A1 10 / 5 / 5 (n 20), and A0 v A2 9 / 7 / 7 (n 23).

**Against the label scores above.**
- A1 scored best on `interruptible` (occupied 30/31 against 23/31). His pairs do not favour A1's DESCRIPTIONS: he preferred A0's in 12 of 24, A1's in 6, and judged 6 the same.
- On clips he labelled `occupied`, A0's description won 7 to 3.
- The two measures ask different things. The label score is the read's one-word answer; the pairs are the three describe lines.
- So A1's crops help the occupied call and not the description he reads. Adopting A1 for the description is not supported.
- A2 is nearer even, 11 to 8 overall, and leads 6 to 5 on `occupied`; n is small.
