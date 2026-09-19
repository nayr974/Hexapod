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
