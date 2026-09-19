# Task 50: can the clip path move off the turn's path?

**Box:** gx10-1. **Raw:** `bench/50/gx10-1/`. **Opened** 2026-09-19 19:1xZ.
**A read and a bench — nothing is changed by this task.**

## The question

Ryan, verbatim:

> *"Moving it to the perception service or it's own standalone API makes some
> sense to me, if it's self contained"*

Task 49 Part D measured why it matters: **a clip's latency is 93 % front end**
(admitted to the scheduler at 2.75 s, first token 0.18 s later), and **a
priority-0 voice turn arriving during that preprocessing pays +2.40 s.**

---

# Part A — where the work actually is, and what that permits

## The vision encoder runs in the ENGINE CORE

Served architecture `Qwen4ExpForConditionalGeneration` → `registry.py:609` →
`qwen3_8_flash_next/nvidia/model.py:820`, tower at `:871`. **The forward pass is
`self.visual(pixel_values_videos, …)` at `model_executor/models/qwen3_vl.py:2279`,
reached from `gpu_model_runner.py:3959` `_execute_mm_encoder` inside
`execute_model` — in the GPU worker.**

> **So only demux/decode and the processor's geometry can move. That bounds every
> option below, and it is the fact the design turns on.**

## And decode is not the expensive part

`chat_utils.py:1076` `parse_video` → `media/connector.py:403` on
**`global_thread_pool`, 8 workers** → `multimodal/video.py:1265-1302`, opencv.
**Demux and decode are eight-way, not single-worker** — a refinement of task 49
Part B.

**The single-worker step is the next one**: `renderers/base.py:90`
`_mm_executor = ThreadPoolExecutor(max_workers=1)` — **hardcoded, commented
"must stay single-worker per #38418", no knob** — running **`base.py:763`
`mm_processor.apply()`**: resize, normalise, patchify, serial. Text rendering is
a separate pool, also 1. `v1/engine/core.py:977-980` is a cache lookup only,
**confirming Part B.**

**Measured off-engine, our own cv2**: **mp4 decode 11.7 ms p50 (n=8) — ≤0.4 % of
the 3,011 ms admission.** SEV's JPEG→mp4 mux is 27.4 ms.

## The measurement

Engine-direct, priority 1, 20 distinct clips, 10 frames at 2 fps, 1280×720,
SEV's own prompt. Instrument: Part D's send → `num_requests_running ≥ 1`.

| arm | n | admission p50 | prompt tokens |
|---|---|---|---|
| **`video_url` mp4 (what SEV sends today)** | 4 | **3,011 ms** | **4,664** |
| 10 × `image_url` JPEG 1280×720 | 1 | **5,634 ms** | **9,042** |
| 10 × `image_url` JPEG 1280×**704** (the processor's own target) | 2 | 5,837 ms | 9,042 |

**Frame lists are worse on both axes: ≈ +2.6 s of frontend and 1.94× the
tokens.** **And pre-resizing to the processor's target changes nothing** — 9,042
either way, because 1280×720 already sits inside the preprocessor's pixel bounds
and `smart_resize` only rounds to the 32-px grid.

**A correction to how results 42 A.1's "3.9×" is used**: it decomposes as **2×
temporal-patch merge × 2× fps decimation**, so **at matched sampled frames the
multiplier is 1.94×.** The original number is right; quoting it as the cost of
sending frames is not.

**An incidental floor, not a lever**: six byte-identical repeat clips returned in
**0.456–0.485 s** — the frontend's mm cache erases preprocessing entirely. **SEV
never repeats a clip.**

## What the API will and will not accept

* **Frame list** — skips 12 ms of decode, **keeps `apply()`. Measured worse.**
* **`image_embeds`** — exists (`chat_utils.py:150-156, 994-1018`) but **refused
  without `--enable-mm-embeds`**, which is not in the argv. **And there is no
  `video_embeds` part at all** — the absence is in the grammar (`ModalityStr`,
  `:408-416`). So a clip could only go as N image_embeds, at 1.94× tokens.
* **`--api-server-count`** — supported, default 1; each process gets its own
  renderer and its own 1-worker executor, but **distribution is SO_REUSEPORT
  kernel balancing, not content-aware.**

## "Self-contained", per option — Ryan's actual criterion

**A. Perception owns decode and resize.** Crosses: JPEGs instead of an mp4. State:
none — SEV already holds the 2 Hz JPEGs and pays 27 ms to re-encode them. **But
`apply()` re-does the geometry regardless, so it moves nothing and costs more.**

**B. A standalone service in front of the engine.** Crosses: clip in, text out.
State: none. **Failure mode is already handled**: SEV treats a failed
`complete()` as `calls_failed` plus a drop and continues (`sev.py:1966-1977`) —
**the robot stops describing; it does not go blind or mute, and the voice path is
a separate consumer of `:18300`.** But **the 2.75 s lives inside vLLM's frontend,
not ours** — such a service's only real content would be admission control.

**C. The encoder outside the engine.** Needs `--enable-mm-embeds` with
image_embeds (1.94× tokens), or EC-transfer disaggregation. **The only option the
code permits to move the 2.75 s** — and it moves the tower onto our side.
INFERRED.

## The candidates, with numbers — none chosen

| | tokens | clip's frontend | what a concurrent turn pays |
|---|---|---|---|
| 1. **Gate submissions**, transport unchanged | 0 | unchanged | 0 **when it fires** |
| 2. **`--api-server-count 2`** | 0 | 3.0 s | ≈1.2 s expected, not 2.40 — **INFERRED**, restart |
| 3. **Frame list** | +94 % | **5.6 s** | **worse** — measured |
| 4. **image_embeds + external encoder** | ×1.94 | ≈ upload only | ≈0 — **INFERRED**, needs a flag and a restart |
| 5. **Shorter clips** | 444 × frames + 63 | scales | **NOT MEASURED here** |

## The honest answer to the question as asked

**Moving decode to perception does not help**, because the expensive step is
vLLM's own processor geometry, which runs whatever it is sent — **and the encoder
is in the engine core, where we cannot reach it without `--enable-mm-embeds` and
a tower of our own.**

**"Self-contained" is satisfiable** — option B fails safely today — **but a
service that owns the clip path end to end would not own the 2.75 s.** The only
levers that touch that number are **a second API-server process** (probabilistic,
free, untested) and **moving the tower out** (large, and INFERRED).

## What must not be quoted from Part A

* **"3.9× tokens for frames."** At matched sampled frames it is **1.94×**.
* **The 0.456 s repeat-clip figure as a lever.** SEV never repeats a clip.
* **Option 2's 1.2 s as measured.** It is arithmetic from SO_REUSEPORT balancing.
* **"Decode is the cost."** Decode is **11.7 ms of 3,011 ms.**

---

# Part B — a smaller clip: what it costs and what it costs you

**Box:** gx10-1. **Raw:** `bench/50/gx10-1/partB/`. **Run** 2026-09-19 19:16–19:32Z
(this box's `date -u`). **Nothing was changed by this part.** The live brain was
serving Ryan throughout and shares this engine.

## (1) The cost arm

Part A's instrument verbatim (`bench/50/gx10-1/partB/frontendB.py`, a copy of
Part A's `frontend.py`): **admission = wall from the POST to the first 25 Hz
`/metrics` sample with `vllm:num_requests_running >= 1`.** Engine-direct
`127.0.0.1:18300`, priority 1, `enable_thinking` off, SEV's own `PROMPT`,
10 frames at 2 fps, one `video_url` mp4v — **SEV's transport, unchanged.**

The three sizes are the **same rendered frames**, downscaled by
**perception's own rule** (`build_clip`'s `INTER_AREA` fit to `max_edge`,
`sev.py:1163-1168`) before its mux — i.e. this is the `CLIP_MAX_EDGE` knob
(`sev.py:239`, **1280 today**) and nothing else. **The three arms were
INTERLEAVED round-robin** so engine drift could not land on one arm, and
**every call used a distinct clip** (51 clips, two seed bases), so no mm-cache
hit can flatter any arm.

**Keep rule = Part A's, unchanged:** idle before the send (`running==0` and
`waiting==0`), `mm_cache_hits` delta 0, and **exactly one engine TTFT over the
whole call.**

| arm | pixels | n kept | admission p50 | span | prompt tokens | span |
|---|---|---|---|---|---|---|
| **1280×720** (today) | 1.0000× | **2**/17 | **2,904 ms** | 2,897–2,910 | **4,664** | 4,664 (all) |
| **960×540** | 0.5625× | **4**/17 | **1,945 ms** | 1,866–1,976 | **2,814** | 2,814 (all) |
| **640×360** | 0.2500× | **3**/17 | **1,002 ms** | 997–1,089 | **1,364** | 1,364 (all) |
| *Part A, same arm, 19:1xZ* | 1.0000× | *4* | *3,011 ms* | — | *4,664* | — |

**Population:** 51 pooled rows, 17 per arm, span 19:16:13–19:23:58Z;
`bench/50/gx10-1/partB/frontendB.json` + `frontendB_r2.json`, pooled by
`analyseB.py`. **n is small because Ryan was using the robot**: 42 of 51 rows
were dropped for contention, not for their numbers. The 720p arm's two
survivors bracket Part A's independent 3,011 ms, and **`prompt_tokens` was a
constant inside every arm** (span zero, 17/17 rows each), so the token column
does not depend on the keep rule at all.

### They do NOT fall together, and they must not be averaged

* **Tokens fall with pixel count, essentially exactly.** Visual tokens are
  **5 temporal groups × (W/32) × (smart_resize(H)/32)**, plus **264** for the
  text prompt — this predicts all three arms to the token:
  720p `5×40×22+264 = 4,664`; 540p `5×30×17+264 = 2,814`;
  360p `5×20×11+264 = 1,364`. Visual-token ratios **1.000 / 0.580 / 0.250**
  against pixel ratios **1.000 / 0.5625 / 0.250** — the 540p excess is
  540→544 rounding up onto the 32-px grid, nothing else.
* **Admission does NOT.** **1.00 / 0.67 / 0.35** against pixels
  **1.00 / 0.5625 / 0.25.** A line through the 720p and 360p points gives
  **≈370 ms fixed + ≈2,536 ms proportional** — i.e. **a floor of roughly a
  third of a second that no downscale removes.** INFERRED (a two-point fit;
  540p sits ~150 ms above it).

**So the saving is two different numbers paid by two different parties, and
this result deliberately does not average them:**

| | tokens (the engine's budget) | admission (what a concurrent turn pays) |
|---|---|---|
| 960×540 | **−39.7 %** (4,664 → 2,814) | **−959 ms** (−33 %) |
| 640×360 | **−70.8 %** (4,664 → 1,364) | **−1,902 ms** (−65 %) |

**What a concurrent voice turn would pay is NOT measured here.** Part D
measured **+2.40 s** at 1280×720. Scaling it by the admission ratio gives
≈1.6 s at 540p and ≈0.84 s at 360p — **arithmetic, INFERRED, and in the same
class as Part A's option-2 "1.2 s", which Part A forbade quoting as measured.**

## (2) The quality arm — and the set it actually used

### The night's ten CANNOT be re-described, and age is not the reason

**The clip is never persisted at all.** `build_clip` writes its mp4 to tmpfs
and **unlinks it in a `finally`** (`sev.py:1176-1195`). What survives an event
is **one mid frame as a JPEG** (`write_keyframe`, `sev.py:1283`), pruned at
`KEYFRAME_KEEP_S = 1800 s`. **So no clip exists for a SEV event at any age —
not the night's ten, not one from a minute ago.**

The single keyframes are gone for most of them too. Query
(`~/.local/share/hexapod/hexapod.db`, read-only):

```sql
select ts, json_extract(json,'$.id'), json_extract(json,'$.salience'),
       json_extract(json,'$.keyframe')
from ledger where source='perception'
  and json_extract(json,'$.event')='sev_event' and ts >= '2026-09-19T00:00:00Z'
order by json_extract(json,'$.salience') desc limit 10;
```

**n = 379 `sev_event` rows, span 05:34:23Z–19:11:18Z.** Of the top ten by
salience (0.7663 down to 0.6963): **4 keyframes still on disk, 6 gone.** The
keyframe directory held **35 JPEGs spanning 18:46:22Z–19:11:18Z** — 25 minutes,
consistent with the 1,800 s window. **And a keyframe is one frame, so even the
four survivors cannot make a clip.**

### What was used instead — a LABELLED SUBSTITUTE

**`~/bench-archive/31/34-c3-enter-dwell-leave`** — a recorded golden sequence,
**real head-camera frames**, 682 fresh frames of 1920×1080 pulled at 8 Hz,
recorded **2026-09-13T07:10:53Z–07:12:59Z**, note: *"Ryan out of frame at the
start, walks in, dwells past 20 s, leaves."*

**THIS IS NOT THE NIGHT'S TEN EVENTS.** It is a six-day-old recording of one
scene, chosen because it is the only real multi-frame camera footage that still
exists on this box. **n = 5 windows**, at t = 4, 28, 52, 76 and 100 s,
decimated to `SAMPLE_HZ = 2.0` exactly as `ClipBuffer.push_jpeg` does, 10 frames
each. **Only one of the five (t=4 s) contains a person-event**; the rest are
pans of an empty room. **That is a thin quality read and it is not a
substitute for ten salient events.**

**The three texts per window come from the same underlying frames**, built
three times through the production `sev.build_clip` at `max_edge` 1280/960/640
and sent through the production `sev.clip_messages`. Full texts:
`bench/50/gx10-1/partB/qualityB.json`.

| window | 1280×720 (4,664 tok) | 960×540 (2,814 tok) | 640×360 (1,364 tok) |
|---|---|---|---|
| **t=4 s** *(the only person-event)* | DOING: sitting **shirtless** at a desk wearing headphones and using a **computer mouse** / EVENT: **turns head from the left to face the camera** / SIG 0.5 | DOING: sitting at a desk wearing headphones and using a **computer mouse** / EVENT: **turns head to face the camera** / SIG 0.5 | DOING: using a mouse on **a laptop** / EVENT: **turns head to look at camera** / SIG 0.6 |
| **t=28 s** | camera panning across a room with a record collection and a fan / NONE / 0.1 | panning across a room with shelves and records / NONE / 0.1 | camera pans across a room filled with **vinyl records and framed posters** / NONE / 0.1 |
| **t=52 s** | standing still in a room facing an open doorway / NONE / 0.0 | standing in a room facing an open door **leading to a kitchen** / NONE / 0.0 | standing in a room facing an open door / NONE / 0.1 |
| **t=76 s** | **DOING: NONE** / NONE / 0.0 | **DOING: NONE** / NONE / 0.0 | camera panning across a room with a large fan and framed pictures / **EVENT: camera pans right to left** / 0.1 |
| **t=100 s** | camera pans across a room with a bookshelf and speaker / NONE / 0.1 | camera pans across a room with a bookshelf and **a view into a kitchen** / NONE / 0.0 | **DOING: NONE** / NONE / 0.0 |

### Do the texts hold at the smaller sizes?

**960×540 tracked 1280×720 in all five windows** — same subject, same EVENT,
SIGNIFICANCE within 0.1 everywhere. On this set there is **no visible
degradation at 540p.**

**640×360 is not a clean pass.** The one thing that matters most held — **the
EVENT line at t=4 s survived all three sizes** ("turns head to face the
camera"), which is what SEV's salience is built on. But:

* **the specific noun degraded**: "using a **computer mouse**" at 720p and 540p
  became "a mouse on **a laptop**" at 360p — a detail the prompt explicitly
  forbids inventing;
* **t=76 s**: 720p and 540p both answered `DOING: NONE`; **360p produced a
  description and an EVENT** where the larger clips saw nothing;
* **t=100 s**: the inverse — 720p and 540p described the room, **360p answered
  `DOING: NONE`.**

Degradation is **not monotone** — at t=28 s the 360p text was the *most*
specific of the three ("vinyl records and framed posters"). **With n=5 windows
and one person-event, this arm cannot separate resolution from ordinary
sampling variance at temperature 0.2**, and no repeat runs were done. **It is
enough to say 540p looks safe and 360p visibly disagrees with the larger sizes
in 2 of 5 windows; it is not enough to license 360p.**

## Nothing was chosen

No source was edited, nothing was restarted, no turn went to `reachy` or
`/robot`, gx10-2 and the Pi were not touched, and the store was read read-only.
Scratch clips were dropped with `posix_fadvise(DONTNEED)` and deleted.

## What must not be quoted from Part B

* **"A smaller clip saves X %."** There is no single X: **tokens −70.8 % and
  admission −65 % at 360p are different costs paid by different parties.**
* **"Admission scales with pixels."** It does not — **≈370 ms of it is a floor**
  (INFERRED, two-point fit).
* **"The concurrent turn pays 0.84 s at 360p."** **Not measured.** It is Part D's
  2.40 s times an admission ratio.
* **"The night's ten were re-described."** They were not, and they **cannot** be:
  **SEV never persists a clip.** The quality arm used a six-day-old golden
  sequence, n=5 windows, one person-event.
