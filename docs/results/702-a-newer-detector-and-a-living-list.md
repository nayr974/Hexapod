# 702: a newer detector and a living list of names (a measurement)

no-row-moved: a measurement on gx10-1's recorded sequences and a read-only read of its store; nothing live was built, changed or restarted, so no row of personality.md moved.

Brief: `docs/tasks/702-a-newer-detector-and-a-living-list.md` (his words, 2026-11-29: "Could we make use of the most recent Yolo models?"; "I don't like the fixed 40 objects..."). Worker: gx10-2, worktree `w702` from `5d30c869b`, operating gx10-1 over SSH. Run 2026-11-30 14:52Z to 15:23Z.

**Where it ran and with what.** A bench venv of its own on gx10-1, `/home/ryan/build/bench702-venv`: ultralytics 8.4.223, torch 2.14.0+cu130, TensorRT 11.3.0.99 (the live unit's version), cuda-python 13.4.1, opencv-python-headless 5.0.0.93, onnx 1.23.2, numpy 2.5.5, driver 580.173.02 (full freeze: `bench/702/raw/bench-venv-packages.txt`). Weights from ultralytics' assets v8.4.0 (`yoloe-26{n,s,m}-seg.pt`, `yoloe-26s-seg-pf.pt`, `yolo26s-pose.pt`, text encoder `mobileclip2:b`; sha256 in `raw/exports.jsonl`). Every graph: ONNX opset 17, 640x640, FP32 (TensorRT 11.3 is strongly typed, as the live plan is), plan built offline under `nice -n 19`, one at a time (`scripts/export_yoloe.py.txt`, `scripts/build_plans.py.txt`, results `raw/exports.jsonl`, `raw/plans.jsonl`). The live comparison is the live plan itself (`yolo_world_v2s_640.plan`, sha256 `beb76097...`, copied byte-identical into the bench dir and read there). Every long run was a `systemd-run --user --unit=bench702-* --collect -p Nice=19` unit; a guard unit (`scripts/memguard.sh.txt`) logged MemAvailable every 2 s and would have stopped every bench702 unit under 16 GiB. Lowest seen: 22.6 GiB, during the first TensorRT build. It never tripped.

**Frames.** The two recordings tasks 31 and 36 used, `~/bench-archive/31/34-c3-one-person` (47 frames) and `34-c3-enter-dwell-leave` (86 frames). That is every 8th fresh frame, the detector's 1 fps cadence, as `bench/36/gx10-1/object_jitter.py` took them: 133 frames, 1920x1080. Pre-processing is `detect_objects.letterbox`'s rule. Decode is `detect_objects.decode`'s rule for every model, the live one included: argmax class per anchor, class-aware NMS 0.45, score 0.35, `person` dropped after NMS (`scripts/bench_detect.py.txt`). **Check that this is the live detector's behaviour:** on 34-c3-one-person the live plan gives 263 detections on 47 frames and a residual bearing p90 of 1.029 deg. bench/36 measured 263 and 1.026. No frame, crop or image left gx10-1; `bench/702` holds numbers and text only.

**Beside what, for every timed arm.** Always running on gx10-1: the live `perception.service` (1 fps objects, its face stages, ~754 MiB of GPU), the Tier A vLLM engine (`VLLM::Worker`, 85,424 MiB), `hexapod-memwatch`, and 661b-2's gate unit `gates-7462d6d20f` (`window_receipt.sh ... derive --phase engine-free`; its worktree was not touched). The engine's load changed during the run, so timing was taken twice with the SM share sampled once a second (`scripts/timing_v2.py.txt`):
- **ENGINE QUIET**: `raw/timing-idle.json`, 15:21:24 to 15:22:06Z. vLLM at 8 to 26% SM while the live plan and n, s and m ran.
- **ENGINE BUSY**: `raw/timing-run1.json`, 15:18:44 to 15:20:11Z. vLLM at 44 to 62% SM, GPU at 95%.

The first per-arm run (`raw/detect-*.json`, 15:03Z, no SM sampling) matches QUIET for the live plan and n, s and m. Its pose and pf figures fell into the start of the busy spell, so its milliseconds are superseded. Its detections are what (1), (4) and (6) use.

## (1) Like for like: the same 40 names

| graph (TRT FP32, 640) | ms p50 / p90, QUIET | ms p50, BUSY | engine mem MiB | plan MB | GPU drop at load MiB | names found of 40 | dets/frame (one-person / e-d-l) |
|---|---|---|---|---|---|---|---|
| live YOLO-World v2 s | **3.65** / 4.54 | 8.42 | 51.2 | 61.5 | 272 | 14 | 5.60 / 2.24 |
| YOLOE-26 n | 2.36 / 2.71 | 7.01 | 45.7 | 14.3 | 154 | 16 | 5.00 / 1.37 |
| **YOLOE-26 s** | **4.38** / 5.19 | 11.34 | 59.4 | 45.5 | 261 | 18 | 9.55 / 2.59 |
| YOLOE-26 m | 8.73 / 12.00 | 20.99 | 108.6 | 96.2 | 346 | 20 | 9.26 / 3.80 |

- **What "ms" is.** One call = host-to-device copy of a real letterboxed frame, execute, and device-to-host copy of every output: the shape of `TensorRTRunner.run`. Warm means 300 calls back to back. Round-robin, with every plan taking a turn so each starts cold, gives the same figures within 0.15 ms QUIET (live 3.71, s 4.41).
- **Host-side extras** (first run, p50): letterbox 0.43 to 0.51 ms, decode and NMS 0.51 to 0.58 ms, the same for every model.
- **The YOLOE graphs are the seg checkpoints as shipped:** `[1, 4+40+32, 8400]` plus a `[1,32,160,160]` mask prototype, which the timing includes and the decode ignores. These graphs are not NMS-free in this export: `end2end` is False for `YOLOESegment26`.
- **Memory.** "Engine mem" is `engine.device_memory_size_v2`. "GPU drop at load" is the `cudaMemGetInfo` difference across deserialise and buffer allocation. That is unified memory, so it moves with neighbours.

**Steadiness**, by bench/36's method (`scripts/analyze_detect.py.txt` → `analysis/summary-thr0.35.json`):
- *Jitter* is the |residual bearing| after removing the pair's common-mode pan, and the box-width ratio.
- *Kept* is the share of boxes that have a same-label box at IoU >= 0.5 in the next frame, after the pan shift.
- *Flip* is a box whose best IoU >= 0.5 match in the next frame carries another label.

| one-person (e-d-l) | residual deg median / p90 | width ratio p90 | kept | label flips |
|---|---|---|---|---|
| live | 0.120 / 1.03 (0.189 / 1.57) | 1.127 (1.100) | 0.686 (0.450) | 0 (0) |
| n | 0.048 / 0.61 (0.064 / 1.58) | 1.071 (1.110) | 0.809 (0.556) | 0 (0) |
| s | 0.072 / 1.16 (0.075 / 2.59) | 1.090 (1.117) | 0.784 (0.516) | 11 (1) |
| m | 0.061 / 1.24 (0.066 / 1.11) | 1.116 (1.086) | 0.738 (0.552) | 7 (8) |

**Reading the flips.** Ten of s's 12 flips are one object: the long model on the shelf, at x 970 to 1330. s labels it **both** `toy airplane` and `model rocket` in 41 of 47 frames, and the two boxes trade places. Class-aware NMS keeps both, as it does live. The live model has no flips, but its kept share is the lowest of the four.

**Every disagreement, s against live.** The per-box files are in `analysis/disagreements-yoloe26s_40-*.tsv`: frame index, file, kind, both labels, scores and boxes. n and m have files of their own. He can look on the box at `~/bench-archive/31/<seq>/frames/<file>`.
- **34-c3-one-person**: 166 agree. 93 live only (toy airplane 33, poster 22, bottle 10, book 9). 279 candidate only (model rocket 94, toy airplane 54, blinds 47, vinyl record 43, keyboard 14). 4 label disagreements (bottle→model rocket 2, poster→book, microphone stand→lamp arm).
- **34-c3-enter-dwell-leave**: 62 agree. 129 live only (**shelf 82**, toy airplane 11, microphone stand 8, lamp shade 8). 159 candidate only (model rocket 33, toy airplane 28, lamp 28, blinds 18, vinyl record 17). 2 label disagreements.

**What the room's own record says about who is right.** The look accounts of the last seven days name "model rocket" 379 times, "blind" 691, "vinyl record" 169 and "shelf" 151 (`analysis/living-list-report.json`). Nothing here is ground truth, and no frame was looked at.

## (2) How fast the list can change: three routes, timed end to end

**(a) Re-export, rebuild the plan in the background, swap** (`scripts/route_a.py.txt` → `raw/route-a.json`, niced, CPU export). The new list was (3)'s last trailing-24 h list, 184 names. Cumulative times:

| stage | done at |
|---|---|
| imports, weights loaded | 0.81 s |
| text features, **CPU, cold** | 26.59 s |
| ONNX export | 28.30 s |
| TensorRT build | 45.57 s |
| deserialise | 45.63 s |
| first detection | **45.65 s** |

The text step is 25.8 s here because the encoder loaded cold and ran on one CPU thread; on the GPU it is under 1 s (below). So the floor for this route is the ~17 s TensorRT build plus ~2 s of export.

**(b) Class embeddings as a graph INPUT.**
- **The exporter cannot do it.** ultralytics' exporter fuses `model.pe` into the head before tracing (`engine/exporter.py:1037`, `m.fuse(model.pe)`).
- **A wrapper can.** `torch.onnx.export` of `YOLOEModel.predict(images, tpe=text_feats)` on the unfused head gives inputs `images [1,3,640,640]` and `text_feats [1,K,512]`, with reprta and the contrastive head inside the graph (`scripts/torch_bench.py.txt exportb`, 1.4 s). The TensorRT build runs once, about 18 s.
- **Correct:** fed the live 40 names' features, it gives 741 boxes against the fused plan's 740 over the 133 frames, and **739 have the same label within 2 px** (`scripts/bench_tpe.py.txt` → `raw/route-b.json`).
- **Cost per frame:** K=40 is 4.84 ms QUIET and 11.95 BUSY; K=160 is 5.24 and 12.27. The fused s plan is 4.38 and 11.34. So the input costs **+0.46 ms (K=40) and +0.86 ms (K=160)** QUIET, and +0.6 and +0.9 ms BUSY.
- **Unused slots are zero.** The decode reads only the first n class rows, so a padded slot cannot be reported.
- **From a new list to detecting with it: 469 to 522 ms**, with the encoder resident on the GPU. Almost all of it is the encoder's first call at a new batch size. After that the list swap is one host-to-device copy inside the next call.

**(c) The unexported model with cached embeddings** (`torch_bench.py.txt routec` → `raw/route-c.json` and `raw/route-c-run2.json`, with `raw/route-c-run2-gpu-util.txt` showing vLLM at 14 to 76% SM).
- **Swapping the list** is stacking cached features: **0.04 to 0.9 ms**.
- **Detecting is costlier:** FP32 runs 9.3 to 21 ms a frame, FP16 6.4 to 7.1 ms (40 names), and FP16 6.8 to 7.1 ms with 370 names. It holds 530 MB of torch allocations, and it puts torch and ultralytics in the tick's process.

**The text encoder** (`torch_bench.py.txt text` → `raw/text-encoder.json`; mobileclip2:b, a 242 MB TorchScript file):
- **On gx10-1's GPU:** 2.06 ms for one name, 0.78 ms/name in a batch of 40, 0.83 ms/name in a batch of 160. Loading it takes 0.48 s.
- **On the CPU:** 62 to 81 ms/name. That was one torch thread, which is what the niced unit gave it.
- **Where it can run.** It needs names, not frames, so it could run on either box. On gx10-1 it costs a few MB of GPU and microseconds per tick, because names change hourly, not per frame.

## (3) The list from what is already written

**Source rows**, seven days to 2026-11-30T14:58Z, read-only and indexed (`scripts/pull_text.py.txt`):
- 1,392 ok `subconscious.look` accounts.
- 4,535 `sev_event` describe lines (`text` plus `doing`).
- 1,010 of his addressed turns: role user, source voice or web (4,243 overheard turns excluded).
- 818 open curiosities.

**The rule**, verbatim in `scripts/living_list.py.txt`. It calls no model.
1. A noun phrase starts after a determiner, number, possessive or with/of/and, and runs at most four words to a preposition or verb.
2. Its name is the rightmost vocabulary n-gram in that phrase. The vocabulary is the candidate's own 4,585 prompt-free names plus the live 40; the first draft lacked the 40 and missed headphones, desk and globe, and it was fixed before any detector ran.
3. People, body, colour and surface words are stopped.

**What the rule yields:**
- **Overall:** 570 distinct names in seven days, 370 of them named in at least two rows.
- **Per clock hour:** a median of 22 names (p90 62, max 115). From one hour to the next, the Jaccard overlap has a median of only **0.16**.
- **As a trailing 24 h list of names seen at least twice:** a median of **97 names** (p90 144, max 184). Hour to hour, the Jaccard median is **0.99** (p10 0.87). It adds a median of 0 names an hour (p90 7, max 40) and drops 0 (p90 5, max 18).
- **Sources.** The look accounts and describe lines carry the room (desk 2,820, mouse 2,649, glasses 1,334, mug 1,267, book 1,040). His turns mostly carry talk (key 130, worker 24, guard 21, pattern 21).

**Does a rule suffice?** For looks and describe lines, yes. Leaks get through: "sip", "take", "teal", "line", "text", and "shelve" from "shelves". On the sequences those become boxes; see the next table.

**On the 133 frames, YOLOE-26 s, score >= 0.35** (`torch_bench.py.txt lists` → `raw/lists-on-sequences.json`; the torch path was checked against the s plan, 673 boxes against its 672):

| list | names | names found | found on >= 2 boxes | dets/frame |
|---|---|---|---|---|
| fixed 40 | 40 | 18 | 15 | 5.06 |
| trailing 24 h (last) | 184 | 43 | 36 | 8.19 |
| 7-day, named at least twice | 370 | 66 | 54 | 10.18 |

**What the 24 h list adds:** speaker 124 boxes, chair 91, record 72, can 55, bookshelf 54, bowl 31 and cup 16. It also brings words that are not objects: professional 7, music 3, audio 1, news 1, remain 1. And it brings names no account confirms: saw 60, octopus 14.

## (4) Discovery: the prompt-free checkpoint (`yoloe-26s-seg-pf`, 4,585 names)

**Cost** (QUIET):
- **On the GPU:** 10.37 ms per call. That includes the device-to-host copy of the `[1, 4621, 8400]` output, 155 MB per frame.
- **On the host:** the argmax decode over 4,585 classes takes **66 ms p50, with a 2.2 s p99** (first run).
- **Memory:** engine 170.7 MiB, a 479 MiB drop at load.

**What it names** (`scripts/analyze_pf.py.txt` → `analysis/pf-discovery.json`):
- **At 0.35:** 24.0 detections per frame and 263 distinct names. 10 are in the live 40 and 47 in the 7-day list; **213 are in neither**.
- **Judged against the room's accounts.** No look account exists within 15 min of the 2026-09-13 recordings, so the room's seven days of accounts stand in. A name counts as corroborated if some word of it appears in a look account.
- **Only 41 of the 213 are corroborated.** The rest are **172 false names**: guzheng on 63 frames, nutcracker 60, necklace 57, plug hat 52, witch hat 37, dish washer 36, machine gun 35, hornet 31.
- **Corroborated new names:** waste container 92 (the trash can), office window 57, wall clock 40, storage box 23, aircraft model 21.
- **At 0.5:** 14.1 detections per frame, 140 names in neither list, 113 uncorroborated.
- It finds only 10 of the live 40.

## (5) Checking a description

**The look's own frame is not kept**, so the check runs on other frames. The subconscious sends the frame as a data URL and writes only the account (`subconscious.py` `_frame_url`). Two proxies stand in:
- the recorded room;
- the 10 `sev` keyframes present at 15:01Z, copied on gx10-1 and read there.

**Fifty look accounts**, seeded draw (seed 702; `scripts/make_check_inputs.py.txt` → `analysis/check-inputs.json`). Each account's nouns by (3)'s rule were prompted together over the 133 frames (`torch_bench.py.txt check` → `raw/check-descriptions.json`).
- **477 nouns. 276 (58%) were confirmed** (>= 0.35 on at least 2 boxes), and 312 on at least one. The median account had 57% of its nouns confirmed (range 33 to 89%).
- **Never confirmed:** mouse 34, mug 32, window 30, microphone 28, figurine 20 and camera 9. These are small objects at 640 from a 1920 frame, or things not in the September room.

**Same moment** (10 keyframes with their own describe lines). Of 13 describe-line nouns, 3 were confirmed: headphones on 3 of 9 frames that say "with/wearing headphones", with scores of 0 to 0.64. Chair, table and desk were not confirmed.

**700's false sightings**, prompted beside the true objects they would have to beat:
- **"microscope"**: max 0.204 on the 133 frames, never on the keyframes. **Refused.**
- **"red box"** and **"box"**: never above 0.15. **Refused.**
- **"stranger"**: never. But "person" fires on 68 of 133 frames and all 10 keyframes. **The detector cannot refuse "a stranger"**: identity is the face path's.

## (6) Show it, name it: visual prompts

**Setup.** Three boxes came from s's own detections on 34-c3-one-person, frame 5: model rocket (score 0.95), bottle (0.83) and glasses (0.78). Each was turned into a visual prompt (`YOLOEVPSegPredictor`, PyTorch FP32) and searched alone over all 133 frames (`torch_bench.py.txt show` → `raw/show-name.json`, analysed by `scripts/analyze_show.py.txt`).

**Definitions.** *Found again* means the top visual-prompt box is at IoU >= 0.5 with the text run's box of that kind nearest the reference. *Told apart* is measured on frames where the text run has two or more boxes of the kind.

| object | found again / frames the text run saw it | told apart | VP score on the other instance, median / max | VP boxes where the text run saw none |
|---|---|---|---|---|
| model rocket | 64 / 67 | 50 / 52 | 0.00 / 0.85 | 0 |
| bottle | 61 / 66 | 7 / 9 | 0.00 / 0.89 | 0 |
| glasses | 66 / 66 | (no second pair in the room) | n/a | 0 |

**Cost.** Making the prompt embedding took 100 ms; the first one took 1.46 s, including predictor set-up. Searching took 5.9 ms per frame through ultralytics `predict`, in PyTorch, with pre- and post-processing included.

## (7) The family's pose checkpoint, timing only

`yolo26s-pose`, 640, TensorRT FP32. Output `[1, 56, 8400]`: one class and 17 keypoints, not end-to-end in this export. Per call: **3.63 ms p50 (4.28 p90) QUIET**, 8.23 ms BUSY. Engine memory 72.3 MiB, plan 45.0 MB, a 232 MiB drop at load.

## Licence

YOLOE-26, YOLO26 and ultralytics are **AGPL-3.0** (docs.ultralytics.com/models/yoloe). The live YOLO-World graph was already made with ultralytics' exporter (task 31). Shipping the YOLOE weights in a robot that others reach over a network puts the AGPL's source-offer duty on what runs them, unless an Enterprise licence is bought. That is his decision, not this bench's.

## Recommendation

**Swap: yes, to YOLOE-26 s, but for the list, not for the 40.**
- Like for like, it costs +0.73 ms QUIET (+2.9 BUSY) a frame and 8 MiB more engine memory.
- It finds 18 of the 40 against 14, and 1.7x the boxes on the seated sequence. Its extra boxes are the things the room's accounts name (rockets, blinds, records).
- Its boxes hold steadier, with a kept share of 0.78 against 0.69.
- It double-labels one object (airplane/rocket) and loses the live model's shelves.
- n is cheaper than live (2.36 ms) but misses the rocket and the records. m costs 2x for 2 more names, one of them the mouse.
- Neither result alone justifies a swap. What does is that (2b) works on this family with a measured cost. The same graph-input trick should apply to YOLO-World's contrastive head too; that is untested here.

**Route for a changing list: (b), class embeddings as a graph input,** with K=160 fixed slots and the plan built once, offline.
- Cost: +0.86 ms a frame.
- A new list is detecting **within about 0.5 s**, against **45.7 s** for a rebuild (a) and 2x the per-frame cost for torch (c).
- **The list:** (3)'s trailing 24 h list of names seen at least twice, from look accounts and describe lines only (his turns and curiosities add talk, not the room). Rebuild it hourly: it changes by p90 7 names an hour.
- **Prompt-free:** never in the tick (24 boxes a frame, 172 uncorroborated names, 66 ms decode). At most it is an occasional offline proposer whose names enter the list only when a look account also names them.
- **A detector check on a description** can *refuse* an object (the microscope) but must not *refute by absence*: the mouse and mug are missed at 640. It cannot judge "a stranger".

**First build brief (702b, "the object list is a graph input"):**
- The perception unit loads the `yoloe26s_tpe160` plan, built offline from `scripts/torch_bench.py.txt exportb`.
- `ObjectDetector` gets `set_vocabulary(names, feats)`, which writes the `text_feats` buffer between ticks. Aliases and person-ignored are kept.
- An hourly off-tick job reads looks and describe lines by 702's rule plus a stoplist, encodes new names with mobileclip2:b on gx10-1's GPU (cached per name), and writes a `state` row the unit reads.
- **Seen-to-work:** the fixed 40 through the input reproduce today's boxes (739/741); a list change is detecting on the next tick; the two sequences show the rate and steadiness of (1); no engine is built in the tick.

## What stays on gx10-1, and what was removed

**Kept,** so a build brief can start from it: the bench venv `/home/ryan/build/bench702-venv`, and the exports and plans in `/home/ryan/build/bench702/models` (sha256 in `raw/exports.jsonl` and `raw/plans.jsonl`).

**Removed:** the copied keyframes; route (a)'s throwaway plan; the 242 MB encoder copy in `src/`; the ultralytics settings file a first probe created in `~/.config/Ultralytics`; the memory-guard unit.

**Not touched:** nothing of 661b-2's, the live venv, any live unit, the store (read-only), and nothing under `~/models/hexapod/31` (read only).
