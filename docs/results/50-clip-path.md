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
**[corrected 2026-09-20T10:50Z: this instrument measures POST → the engine core's first output batch, i.e. front end *plus* vision tower *plus* prefill — not the front end. See "CORRECTION 2026-09-20T10:50Z" in Part C (3).]**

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

  > **CORRECTION 2026-09-20T09:00Z — the flag IS in the argv now, so the
  > "blocked" half of this bullet is out of date.** `--enable-mm-embeds` was
  > added to the live engine at **07:40:49Z** in the same announced recreate
  > that bound `:18300` to loopback (`fdfda2b`), after it was verified from the
  > live image to load nothing, allocate nothing and enter no configuration
  > hash. `'enable_mm_embeds': True` is in the engine's own non-default args.
  > **What is NOT out of date is the rest**: there is still **no `video_embeds`
  > part in the grammar**, so a clip still cannot go as a video embeds input
  > without a change to `chat_utils.py` (scoped in results 52 A.5.1 at nine
  > sites, ~90–120 lines, estimated), and the N-image route still costs 1.94×
  > the tokens and still destroys `video_grid_thw` and `timestamps`.
  > **The model itself was always willing** — `qwen3_vl.py:2231-2237` accepts a
  > video embeds input (results 52 A.1).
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
`/metrics` sample with `vllm:num_requests_running >= 1`.** **[corrected 2026-09-20T10:50Z: this instrument measures POST → the engine core's first output batch, i.e. front end *plus* vision tower *plus* prefill — not the front end. See "CORRECTION 2026-09-20T10:50Z" in Part C (3).]** Engine-direct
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

---

# Part C — nothing measured meets Ryan's one-second bound in the worst case

**Ryan's standard**: *"A voice turn should absolutely interrupt or even cancel a
SEV detection or video decode event if that is needed to avoid a second or longer
delay and the loss of an event is acceptable."* **So the bound is a worst case,
not a median.**

## (1) The yield gate reads the STORE, and it is 2.6 s late

`sev.py:1793-1798` → `_speech_busy` → `gist.SpeechProbe`, built from
`store.query`. **It is not the gateway and not VAD.** `busy()`
(`gist.py:293-330`) queries `runs` over a 900 s lookback and refuses while a
run's newest row is PENDING/STREAMING, then refuses on an assistant `turns` row
younger than 120 s with a null `speech_outcome`.

> **The earliest signal it can see is a `runs` PENDING row — which requires the
> utterance to have ENDED.**

**Measured end to end, first voiced frame → PENDING: n=29, p50 2,638 ms, min
1,123 ms, p95 7,148 ms.** Component medians compose to 2,019 ms; **the
composition is not the measurement, and the measurement is 2,638 ms.**

**And it only gates new clips.** `sev.py:1791-1792` says so: *"A call already in
flight is not cancelled."* Rate: `skipped_speech` **58 of 566** assembled clips =
**10.2 %**.

## (2) Cancelling in flight — confirmed, with its limit

Detection is `@with_cancellation` on the route, racing `listen_for_disconnect`
against the handler task, and the handler is created **before** rendering — so
**cancellation is deliverable during preprocessing.**

**But the worker finishes.** Submission is `make_async(..., executor=self._mm_executor)`
→ `loop.run_in_executor`; cancelling the asyncio future calls
`concurrent.futures.Future.cancel()`, which **returns False once RUNNING**, so
`mm_processor.apply()` runs to completion. **Grep across `multimodal/processing/`
for cancel/abort/Event: zero hits — no cooperative abort, no chunking.**

> **So the residual is the remaining `apply()`, not the whole clip — confirmed,
> as posited.** Not-yet-started jobs drop cleanly. It never reaches the engine,
> and **there is no abort metric at all.**

## (3) The bench

**Tokens and admission at 960×540**, production `build_clip`, n=16 per arm,
interleaved:

| frames | clip | tokens | admission p50 |
|---|---|---|---|
| 5 | 2.5 s | **1,778** | **1,367 ms** |
| 7 | 3.5 s | 2,296 | 1,574 ms |
| 9 | 4.5 s | 2,814 | 1,899 ms |
| 10 | 5.0 s | 2,814 | 1,849 ms |

**[corrected 2026-09-20T10:50Z: this instrument measures POST → the engine core's first output batch, i.e. front end *plus* vision tower *plus* prefill — not the front end. See "CORRECTION 2026-09-20T10:50Z" in Part C (3).]**

**The token formula, which reproduces every shape we have seen**:
`ceil(F/2) × (W/32 × smart_resize(H)/32 + 8) + 224` — verified here against all
four production shapes (3,776 / 4,664 / 2,296 / 2,814) **and n=431 `sev_event`
rows today.**

**This resolves the eight-token discrepancy recorded earlier as unexplained**:
the text constant is not 256-or-264, it is **224 plus 8 per temporal group.**
**And 9 frames costs exactly what 10 does — the lever moves in steps of two.**

**A correction to Part B's fit**: **admission ≈ 835 ms fixed + 108 ms/frame at
960** (INFERRED, 4 points). **Part B's "≈370 ms fixed" was a cross-SIZE fit and
must not be reused across clip LENGTHS** — the floor is **~0.83 s**, so halving
the clip buys only ~0.48 s. **[corrected 2026-09-20T10:50Z: this fit is prefill,
not the front end — see the correction immediately below.]**

### CORRECTION 2026-09-20T10:50Z — `835 + 108 × frames` is a PREFILL fit, not the front end

**The fit above is a prefill/TTFT fit carrying the label "admission", and its
108 ms per frame is GPU work in the engine core, not front-end work in the
API-server process.** Task 53 C.4 measured Tier A's pixel front end directly on
gx10-1 today and found a **median 91.3 ms, full range 88.4–134.3 ms**, over six
cold, distinct 960×540 eight-frame clips — against the **1,699 ms** this fit
gives at eight frames. **The original measurement is not withdrawn and nothing
has regressed.** It was measured correctly, it still reproduces on today's
engine, and it was carrying the wrong name.

**What the instrument actually samples.** Part A's definition, inherited
unchanged by Parts B, C and D, is *the wall from the POST to the first
`/metrics` sample with `vllm:num_requests_running >= 1`*.
**`vllm:num_requests_running` does not rise until the engine core emits its
first output batch — that is, until prefill has ended.** So the wall it returns
contains the pixel front end, the vision tower and the prefill, and stops about
one output batch short of the first token. **Every figure in this file labelled
"admission" is that quantity**, because every one of them came from this
instrument.

**Both instruments were run on the same six requests**, six further cold
distinct clips of the same shape (`bench/53/gx10-1/C4/C4-dual.json`):

| instrument, on those same six requests | median | full range |
|---|---|---|
| `client_total − (queue Δ + inference Δ)`, from `vllm:request_queue_time_seconds_sum` and `vllm:request_inference_time_seconds_sum` | **128.2 ms** | 109.7–203.9 ms |
| this file's definition, re-implemented: POST → first `num_requests_running ≥ 1` | **1,507.1 ms** | 1,489.5–1,618.9 ms |

**So the 12× gap is definitional — not the box, not the build.** Part C's own
instrument still reads ~1.5 s on today's engine, reproducing what this part
recorded. And the poller's reading lands **174–190 ms before the first token
reaches the client, on every one of the six samples**, while the poller's own
gap is only **~15 ms at p50**: sampling granularity cannot account for it. The
reading is early because the gauge is late.

*(On cadence: this part's prose calls the poller 25 Hz, but `partC/framesC.py`'s
`Poller.run` waits **0.01 s** between scrapes, so its real gap is the ~15 ms
measured above. A coarser poll would land the reading later, not earlier, so the
direction of the error is not in doubt.)*

> **`835 + 108 × frames` still describes what a clip occupies the engine for
> before its first token, which is what Parts E and F's window needs. It is not
> what a concurrent turn waits on in the API-server process, and it must not be
> quoted as "what the front end costs".**

**This file's own Part A already places the vision tower in the GPU worker**
(`_execute_mm_encoder` inside `execute_model`), so a per-frame term of that size
belonging to the engine core rather than to `mm_processor.apply()` is what Part
A's finding predicts.

**Two things anyone re-running this must carry.**

* **Repeating one clip measures the multimodal cache, not the front end.** Six
  sends of a single clip give a tight, confident median of **18.49 ms**
  (16.56–19.78) — `vllm:mm_cache_hits` rises by 1 from the second sample and
  `cached_tokens` comes back **1600**, so both the pixel front end and most of
  the prefix prefill are skipped. **Only the first send of a clip measures
  anything.** The kept six were **distinct** clips of identical shape, every one
  with an `mm_cache_hits` delta of 0 and `cached_tokens` 0.
* **The cost scales with patches, not frames.** Same box, same hour:
  **6.5 ms** text-only with no pixels at all, **40.7 ms** at 1,920 patches
  (`max_edge` 480), **123.0 ms** at 8,160 patches (`max_edge` 960) — a working
  figure of **about 0.057 ms per merged patch above a ~6.5 ms floor**, and
  roughly rather than exactly linear (4.25× the patches for 3.40× the cost).
  **A per-FRAME constant is therefore not transferable between clip
  resolutions**, which is the same hazard the Part B correction above records on
  the other axis.

**The cross-box comparison holds once the label is fixed.** gx10-2's Tier B
front-end figure (**~20 ms, 18–130**) was taken on **the same shape** —
960×540 source, 8 frames, grid `[[4, 34, 60]]`, 2,040 merged patches — confirmed
here from the engine's own `multimodal_tokens.video = 2072`. **Tier A's pixel
front end is the same order as Tier B's, about 4–5× its median and inside its
upper range** — not the ~1.7 s this fit appeared to give.

**Evidence**: `bench/53/gx10-1/C4/` — `SUMMARY.txt`, `README-instruments.txt`,
`C4-dual.json`, `C4-raw.json`, `C4-controls.json`, `clips.json`. Measured
2026-09-20T10:45–10:50Z, engine-direct, container `qwen38-flash`, image
`qwen38-flash-dgx:video-embeds-2`, `/version 0.1.dev20073+g8e685d198` — **not
the build Part C measured**, which is exactly why both instruments were run on
the same requests rather than compared across runs. **Nothing but `video_url`
plus a base64 mp4 was sent; no `*_embeds` content part was built.** The 91.3 ms
headline is from the poller-free runs: running this file's poller alongside
costs the client process enough CPU to inflate the subtraction by about 35 ms
(128.2 ms with it, 91.3 ms without, on equivalent clips).

### The abort arm — worst case, which is the bound

| arm | n | probe p50 | **worst** | delay p50 | **delay worst** |
|---|---|---|---|---|---|
| voice alone | 12 | 0.553 s | 0.599 s | — | — |
| 10 frames, no abort | 12 | 2.478 s | 4.243 s | +1.92 s | **+3.69 s** |
| 10 frames, abort | 12 | 1.975 s | 4.602 s | +1.42 s | **+4.05 s** |
| 5 frames, no abort | 12 | 1.771 s | 3.059 s | +1.20 s | **+2.48 s** |
| **5 frames, abort** | 12 | 1.427 s | 2.788 s | **+0.85 s** | **+2.21 s** |

Witness that the abort took: **all 24 abort rows returned no usage and produced
no engine TTFT.**

## (4) The design, and the honest answer

**Nothing measured meets "under one second" in the worst case.**

The best shape is **960×540 at 5 frames with the describe aborted at voice
onset: +0.85 s at p50 — inside the bound — and +2.21 s at worst.**

**Two things keep it above the bound, and neither is clip length.**

**First, the abort has no trigger.** The only onset signal perception can see is
**2.6 s late**, by which time the front end is over. **An abort policy needs a
new direct gateway→perception onset signal before it can fire at all.**

**Second, ~0.83 s of the 960 front end is a fixed floor no shortening touches**,
and the worst cases are set by **the shared engine**, not by clip length.
**[corrected 2026-09-20T10:50Z: the ~0.83 s floor is a floor on prefill-inclusive
admission, not on the front end — see "CORRECTION 2026-09-20T10:50Z" in (3). The
front end's own floor is ~6.5 ms plus ~0.057 ms per merged patch. The sentence's
second clause — that the worst cases are set by the shared engine rather than by
clip length — is strengthened by the relabelling, not weakened.]**

**The abort is nearly free in events**: a voice onset lands inside a describe's
front end with probability **≈0.1–0.5 % of describes — well under one lost
describe per hour, against the 58 (10.2 %) the existing gate already drops.**
**So aborting costs essentially nothing and does not buy the bound.**

**Unchosen, and both engine-side**: a second API-server process (INFERRED, needs
a restart), or taking the clip off this engine for the duration of a turn.

## Corrections carried forward

* **Part A's vLLM path** `entrypoints/renderers/base.py` is **`renderers/base.py`**
  (top-level). Line numbers `:90`, `:763` are exact.
* **Part B's ≈370 ms fixed cost is cross-size and must not be reused across clip
  lengths**, where it measures **≈835 ms**. **[corrected 2026-09-20T10:50Z: both
  figures are prefill-inclusive admission, not front-end cost — see
  "CORRECTION 2026-09-20T10:50Z" in (3) above.]**

## What must not be quoted from Part C

* **"+0.85 s meets the bound."** That is the median. **The worst case is
  +2.21 s** and the bound is about the bad case.
* **"Abort the describe and we are done."** There is no onset signal fast enough
  to fire it.
* **The 0.1–0.5 % event loss as the cost of the design.** It is the cost of the
  abort alone.
* **`835 + 108 × frames` as "what the front end costs".** It is a prefill/TTFT
  fit. The pixel front end at 960×540 / 8 frames measures **91.3 ms**
  (88.4–134.3) — see "CORRECTION 2026-09-20T10:50Z" in (3).

---

# Part D — the clip on Tier B, and what a turn pays

**Box:** gx10-1. **Raw:** `bench/50/gx10-1/partD/`. **Run** 2026-09-19 20:25–21:31Z
(this box's `date -u`). **Nothing was changed by this part.** Ryan was served
throughout; every arm ran behind a gate on the store, and the one arm a turn
interrupted was stopped where it stood and is reported as such.

## Tier B, from the brain's own config

`gist.py:467-470` reads `PERCEPTION_GIST_URL/KEY/MODEL`, falling back to
`BRAIN_TIER_B_*`. Live values: **`http://192.168.200.2:8004`, model `tier-b`,
keyed** (grepped for presence; the key was never read aloud).
`deploy/gx10-2/tier-b-vllm.service:183` serves `Qwen/Qwen3.5-4B` under that
alias — **but the endpoint answered a `video_url` clip at exactly 2,296 prompt
tokens, Tier A's own count for this shape.** Which weights are actually loaded
is not knowable from gx10-1 inside the boundary. **Flagged, not assumed.**

## (1) Ten clips, 960×540, 8 frames — the two tiers side by side

Production `sev.build_clip`, SEV's own transport and prompt, sequential, one
clip at a time. Span 20:25:26–20:26:25Z.

| | n | p50 | worst | prompt tokens |
|---|---|---|---|---|
| **Tier B** send→first delta — *no admission is observable off-box; this is the nearest equivalent* | 10 | **618 ms** | 700 ms | **2,296** (span 0) |
| **Tier B `call_ms`** | 10 | **1,844 ms** | **2,585 ms** | — |
| **Tier A admission**, Part B/C keep rule, **7/10 kept** | 7 | **1,625 ms** | 1,754 ms | **2,296** (span 0) |
| **Tier A `call_ms`** kept / all ten | 7 / 10 | 3,149 / 3,437 ms | 4,480 / **5,306 ms** | — |

**[corrected 2026-09-20T10:50Z: "Tier A admission" here is Part A's poller — POST
→ the engine core's first output batch, i.e. front end *plus* vision tower *plus*
prefill. Tier A's pixel front end, measured on this same clip shape — 960×540,
8 frames, grid `[[4, 34, 60]]` — is **91.3 ms** (88.4–134.3). See
"CORRECTION 2026-09-20T10:50Z" in Part C (3).]**

**The texts are not equivalent.** Tier B is terser and **loses person detail**
("A man with headphones sits at a desk" against Tier A's "sitting shirtless at
a desk, using a computer mouse"). **It invented "laptop" in 2 of 10** — Part B's
forbidden-noun failure, at a size Part B called safe. On the one EVENT window
both fired and **disagreed**: Tier A "turns head to look directly at the camera"
SIG 0.3; Tier B "camera pans away from the man" SIG 0.5. Tier B also scored a
camera pan 0.5 against Tier A's 0.1. **SEV's salience thresholds do not travel
to Tier B** — the same shape as the rule that detection floors do not travel
between boxes. Full texts: `partD/p1_clips.json`.

## (2) What a concurrent turn pays on Tier A — zero, shown rather than asserted

Probe is task 46 arm 1's shape, priority 0, send → first delta, Tier A idle
verified before each, arms interleaved.

| arm | n | p50 | worst |
|---|---|---|---|
| clear air | 10 | **0.552 s** | 1.350 s |
| a clip in flight **on Tier B** | 8 kept | **0.547 s** | 0.779 s |

Two dropped: one with two engine TTFTs (contention, not the arm) and one with
no content delta. **p50 delta −0.005 s, and the loaded arm's worst is below
clear air's. The cost is zero, by construction and by measurement.**

## (5) The TTS — clips do move it, by at least 2.51×

One fixed sentence, `POST /v1/audio/speech` pcm, **5.92 s of audio on every call
(span 0)**. **RTF = `produce_wall_s / audio_seconds`; BELOW 1 IS FASTER THAN
REAL TIME.** Source: **this bench client's own records** — the gateway is not in
this path, so no `tts_trace` row exists for any of these calls.

**READ THE TTFB COLUMN WITH ITS INSTRUMENT.** It is **not** time to first byte.
Every arm stamps it when the first `read(n)` *returns*, and a blocking
`http.client` read returns when it has *n* bytes — so the column measures **time
to the first `n` bytes of PCM**. The bench's read buffer changed between arm (6)
and arm (7), in our own source: `p5b_arm.py:72` and `p6_abort.py:125` read
**65,536 B = 1,365 ms of audio**; `p7_abort_mid.py:146` and `p8_control.py:161`
read **4,096 B = 85 ms of audio**. **So TTFB figures are comparable WITHIN an arm
and WITHIN an instrument generation, never across the rebuild.** Clear, load and
arm (6) are the 64 KB generation; arms (7) and (8) are the 4 KB generation.

| arm | n | RTF k2–k9 min / p50 / max | TTFB k2–k9 p50 *(64 KB reader)* |
|---|---|---|---|
| **clear** (20:55Z) | 8 | **0.7380 / 0.7391 / 0.7429** | 1,548.8 ms |
| **clips in flight** (21:05Z) | 8 | **1.7727 / 1.8523 / 1.8827** | 4,948.9 ms |

**2.506× on RTF and on wall. The bands are disjoint**, and across
all twenty rows the **worst clear (1.1387) is below the best loaded (1.7727)** —
two populations, no row of either inside the other's range. Coverage held:
**4–6 clips in flight per request, 99.9–100 % of every request's wall time**, 51
clip calls, zero errors, every one `prompt_tokens` 2296.

**The "3.20× on TTFB" that stood here is flagged, not quoted bare.** Both sides
are 64 KB-generation, so the doc's own rule is satisfied — **but the 65,536-byte
drain term is 2.5× larger in the loaded numerator than in the clear
denominator**, because the drain is paid at each arm's own rate: clear
64,941 B/s drains 65,536 B in **1.009 s of its 1.549 s**; loaded 25,913 B/s
drains it in **2.529 s of its 4.949 s**. **So 3.20× is a ratio of two
differently-inflated quantities, not of first-audio delays**, and it happens to
**understate** them — netting the drain off both sides gives 2.420/0.540 ≈
**4.5×, INFERRED**, and not safely, since under load the rate used to estimate
the drain is itself the quantity under test. **The 2.506× on RTF beside it is
clean.**

**The decision rule was fixed in writing before this arm ran, and the arm
falsified the expectation it was written against.**

**Why a null was expected, and what was wrong with the reasoning.** Two pieces
of evidence pointed at "no effect": clear air had already produced excursions as
large as the withdrawn arm's, and gx10-2 could not distinguish
synthesis-with-clips from synthesis-alone. **The second was a ceiling, not an
agreement.** Its GPU gauge saturates at synthesis alone — util median 96 %,
100 % of samples above 50, 35.0 W against an 11.4 W floor — against 35.8–37.0 W
with clips. **It had no headroom left to register them, and silence from a
saturated instrument was read as sameness.**

**2.51× is a FLOOR on the cold penalty, not the penalty.** That arm's clips were
partly cache-served too.

## The withdrawn comparison, and what happened to it

An earlier version of this section carried a TTS table headed clear-air against
load. **It was withdrawn and is not restored.** It alternated the two arms
inside one two-minute window, so both sat inside the same Tier B run on gx10-2.
Computing the overlap of every clear-arm request against every Tier B call from
the stamps gives **zero seconds on all ten** — the clear requests fell in the
3–8 s gaps between clips, because the loaded arm joined its clip thread before
the next clear request began. **The two arms shared a window but never an
in-flight clip, so the headings did not describe the arms.** Its "loaded" worst
of 1.826 lands inside the real loaded band, which is **right place, wrong
reason** and rescues nothing. The arms were re-run separated in time, on
announced minutes, and those are the rows above.

## (6) The 0.30 s abort — MOOT, and why that is worth recording

At a 0.30 s lead the aborts landed where there was nothing to cut. gx10-2 put
the whole clip on the wire within **~80 ms** and had the engine already
responding at **−0.083 to −0.264 s** relative to the abort. Prefix hit rate ran
36.5–38.9 % and MM 8.2–9.1 across the arm, having climbed through the load arm —
**the same ten clips were reused all evening and were largely cache-served by
then.** Its +1.73 % residual measured almost nothing.

**Arm (6) supports exactly one thing: the abort was DELIVERED** — status 200,
the read raising 0.2–0.5 ms after the shutdown, the clip demonstrably incomplete
against a 2,369 ms natural call. **Delivery is not honouring.**

**Its socket evidence is withdrawn.** `bytes_before_abort` read 0 on every row
beside `IncompleteRead(2085 bytes read)`: bytes consumed by a read that *raises*
ride on `IncompleteRead.partial`, and the loop counted only reads that returned.
**So the convenient `bytes after abort = 0` comes out with it.**

## (7) Mid-decode, on cache-cold clips — the abort IS honoured

Lead **1.0 s**, chosen against **arm 1's cold figures** — the first-ever send of
those clips, `call_ms` p50 1,843.5 ms, min 1,496.3, first-delta p50 617 ms — and
**not** against the load arm's 2,368.9 ms p50, which is cache-warmed and whose
chain does not even warm monotonically (2,494 / 2,404 / 2,638 ms). So the abort
lands ~54 % through a cold call, ~380 ms into decode, and below the fastest cold
call observed.

Ten **byte-novel** clips at golden-sequence offsets 2–74 s, disjoint from the
0–72 s set every earlier arm reused, one per request, never repeated.
**The novelty check was exercised against a clip that IS in the sent set and
watched it refuse** — a check that has only ever passed over a list it never
matched is not a check.

**In-flight gate: 8 of 8 of k2–k9 qualified, so the arm is conclusive.** Every
clip ended *at* the abort (elapsed 1,000.5–1,001.2 ms against a 1,000.2–1,000.8 ms
send-to-abort); none finished early. Fewer than six would have made it
inconclusive.

**k2–k9, in-flight rows only, n=8: TTFB 613.4 / 624.0 / 635.6 ms (4 KB reader);
RTF 0.7498 / 0.7518 / 1.1927** — the max is one streaming excursion at a normal
625.2 ms first-4 KB time; the other seven span 0.7498–0.7562. Against the three
reference bands: **arm (6)'s 0.7501–0.7545 — it lands here**; clear
0.7380–0.7429 — just above, not overlapping; loaded 1.7727–1.8827 — nowhere
near. **Residual, first-4 KB time, and the statistic matters: +89.8 ms against
the FASTEST of its three baseline rows, +65.1 ms against their p50** (558.9 /
3,254.6 / 534.2 ms — the fastest is 534.2, the p50 is 558.9). **Produce residual
+100.9 ms.** The +89.8 ms quoted elsewhere rests on the fastest row; **+65.1 ms
against the p50 is the fairer figure and both are reported.** And **that baseline
has n=1** settled in both quantities. Of its three leading rows (558.9 ms / 5.2376 s,
3,254.6 ms / 7.184 s, 534.2 ms / 4.3497 s) only the third is settled in *both*
quantities; the first is settled in TTFB and elevated in produce, and the second
is a stall. **n=1 is n=1**, and it is why arm (8) was given six.

**Coldness is attested per clip by gx10-2, not by this box** — clip send to
first response byte at 5 Hz, under ~300 ms meaning served rather than computed,
against ~617 ms as the cold figure from arm 1. **Suggestive from here and no
more:** all ten raised `IncompleteRead` at 1,000 ms holding **3,450–3,466 bytes
and still incomplete**, where arm (6)'s *complete* responses were 886–2,276
bytes — consistent with real generation and inconsistent with the arm (6)
pattern, **but description length varies, so it is an indication, not a
certificate.**

## (8) The unaborted control — the abort does about seven-eighths of the work

Identical to (7) — ten cache-cold clips (offsets 6–78 s, refused against **both**
the 0–72 s and 2–74 s sets, the refusal exercised against a known repeat from
each), one per request, each started **1.0 s before** its synthesis — **except
the clip is left to complete.** Six leading baseline rows, **first two
discarded**, same 4 KB reader.

**The discard is visible, not assumed.** Baseline produce ran **5.3988, 7.1521,
4.3669, 4.3970, 4.3708, 4.4091 s**: row 0 the cold start (+1.00 s over settled),
row 1 a stall (7.1521 s absolute), **rows 2–5 settled inside a 0.042 s span**
with TTFB 555.7 / 557.7 / 534.7 / 561.7 ms. Three rows would have kept exactly
the cold start and the stall — **and would have made the clipped trials look
cheap.**

**The baselines agree, so this is not drift**: arm (8) settled TTFB 534.7–561.7 ms
(n=4, p50 556.7) against arm (7)'s single settled row at 534.2 ms, same reader.

| | trials k2–k9 (n=8) | its own settled baseline (n=4) | residual |
|---|---|---|---|
| **TTFB** *(4 KB reader)* | **1,256.2 ms** | 556.7 ms | **+699.6 ms** |
| **produce** | **5.1598 s** | 4.3839 s | **+0.776 s** |
| **RTF** | **0.8716** | 0.7405 | +0.1311 |

**Against arm (7)'s +89.8 ms and +100.9 ms from the same instrument generation:
the abort removes about seven-eighths of the cost.** The rule was fixed in
writing before the arm ran — *in arm (7)'s band means one clip is simply light;
well above means the abort did the work* — and it landed **well above**.

**THE RESIDUALS SURVIVE THE INSTRUMENT CHANGE, AND THAT WAS VERIFIED RATHER
THAN ASSUMED.** Recomputing each arm's residual on a **true first byte** — the
4 KB stamp with the 4,096-byte fill backed out at each row's own steady rate —
against the residual on the raw 4 KB stamp: **arm (7) +65.1 ms against +75.5 ms;
arm (8) +699.5 ms against +698.4 ms**, agreeing to **10.4 ms and 1.1 ms**. The
opening burst is ~28,672 B arriving together at ~72–74 kB/s, which is why the
fill term is small. **The conclusion does not depend on the reader.**

**The load arm's 4,948.9 ms is UNCONVERTIBLE and is not converted.**
`p5b_load.json` carries **no chunk list**, so the burst cadence under load is
unknown and the ~1.0 s drain constant cannot safely be applied there. **Keeping
the chunk list would have cost nothing** — the third instrument lesson of the
night, beside the clip first-byte stamp that was reconstructed instead of
stamped on arrival, and the CPU that was never recorded.

**This box certified its own coldness for the first time tonight.**
`clip_first_byte_s`, stamped **on arrival** rather than reconstructed, is
**1.0836–1.1136 s, p50 1.0952 (k2–k9)** — against the **<300 ms** that means
served from cache. **Ten of ten.** That is the gap arm (7) had to leave to
gx10-2, closed from this side. It also yields a **second cold-call set**:
`clip_call_ms` **p50 1,673.4 ms (k2–k9)**, beside arm 1's 1,843.5 ms, so the
cold figure this file has been borrowing all evening is now independently
measured.

**And the overlap is only 12.5 %** — `clip_overlap_frac` p50 **0.1254**, range
0.089–0.206, less than the 19 % estimated in advance, with
`clip_finished_before_send` **False on all ten** (the inverted trap never fired).
**A clip present for an eighth of the synthesis costs +700 ms.** That is closer
to the production shape than the loaded arm's 99.9–100 % ever was.

**k5 is anomalous and stays flagged:** produce **9.1902 s** against a settled
5.16 — **+4.03 s, above the stall's +2.36 to +2.73 s band.** **Unexplained.** Not
a clip cost, not a stall as characterised. It joins attempt 1's 1.7158 and arm
(7)'s k8 on the list of rows this bench cannot account for.

## The design question — clips on Tier B, aborted at the first token

**The held question is closed, and the answer is that neither of our readers is
what Ryan hears — but the 4 KB arm is the right proxy and errs the safe way.**
The production path has **no read-buffer defect**: `gateway_voice/tts.py:1328`
iterates `response.aiter_bytes()` with **no `chunk_size`**, which in httpx 0.28.1
(`_decoders.py:237-239`) is a pure pass-through of every raw network read. Live
`tts_trace.t_engine_first_byte_ms` reads **543–625 ms**, never ~1,550, and
chunk 0 is **30,720 B on one row and 14,474 B on the next** — variable, which a
fixed-size read cannot produce. The first audio leaves the brain **0.23–0.38 ms**
after it arrives. **So the 64 KB reader is a proxy for nothing, and the 4 KB
reader is ~65 ms LATE rather than early**, since production stamps true first
byte plus ~20 ms for the hop while the bench must still fill 4,096 bytes.
*(This supersedes the earlier held note; the 21:52Z instrument correction later
in this file is the same finding from the other side.)*

**The design.** Clips run on Tier B under the brain's **existing** speech hold —
first token to audio end — and are **aborted at the first token**.

**What the voice pays: +65 to +90 ms of first audio** — **+65.1 ms against arm
(7)'s baseline p50, +89.8 ms against its fastest row**, produce +100.9 ms —
against **+699.6 ms of first-4 KB time and +0.776 s of produce if the clip is
left to run** (arm (8), against a four-row settled baseline). **At only 12.5 %
overlap.** The abort does about seven-eighths of the work, and the rule saying so
was fixed in writing before the arm ran.

**Against the Tier A alternative**, which is Part E's **8.9–25.3 % of turns
colliding at about 1.6 s.** Two orders of magnitude apart, and that is the whole
case for the move.

**What is unmeasured, and it is not rounded to safe:**

* **The server-side stop is bounded only to ~200 ms.** That is gx10-2's 5 Hz
  sampling floor; it **cannot separate "stopped at the abort" from "stopped
  150 ms after it."** Whether Tier B abandons the decode is still not
  established from either box.
* **The device tail is unmeasured by any instrument on either box.** Brain
  `first_audio` → shell `first_heard` is 64–111 ms on tonight's rows, and
  `PREFILL_MS = 80.0` is usually not paid after filler (`filler_ahead_ms: 0.0`
  on every `body_stamp` row) — **but everything after `samples_out` is
  unspanned: PortAudio's ring plus the 256 ms ALSA dmix buffer.** A 256 ms
  device buffer is a quarter of Ryan's bound and nothing here measures it.
  **The 256 ms is now confirmed from the robot's live configuration rather
  than from the patch script** — `docs/rules/body-audio.md:578` required that
  and recorded it as not done. Read read-only on the Pi at 2026-09-19T22:02Z:
  there is no `/etc/asound.conf`, the live file is `~/.asoundrc`, and
  `pcm.reachymini_audio_sink` is `period_size 1024` / `buffer_size 4096` at
  16 kHz — **64 ms / 256 ms**, so `patch_asoundrc.py:54-55` is in effect and
  has not been overwritten by the SDK (`body-audio.md:120`'s hazard, checked
  rather than assumed). **And the shell really does open that device**
  (`body/src/body/shell/audio.py:2070`), which mattered: `pcm.!default` on the
  Pi is plain `hw:0,0` with no dmix at all, so had the shell taken the default
  the 256 ms would not be in the path.
  **This bounds the tail; it does not measure it.** 256 ms is the ring's
  capacity, not a fixed latency — what is actually paid is how much sits ahead
  of the first speech sample when it is written, which nothing observes. So the
  span is **bounded 64–256 ms from the device's own configuration** and remains
  unmeasured. It also gives `body-audio.md:138`'s objection its arithmetic: the
  app's fixed `_SPEAKER_PIPELINE_LATENCY_S = 0.050` is low by between 1.3× and
  5×. **The aborted clip's +65 to +90 ms is smaller than the uncertainty in
  Ryan's own speaker buffer** — which argues for the design, but is not the
  same argument as "tens of milliseconds, therefore safe".
* **The description quality is worse and that cost is real.** Tier B **invented
  a noun in 2 of 10** clips, its **salience does not travel** — it scored a
  camera pan 0.5 against Tier A's 0.1 — and **results 42's thresholds would need
  re-deriving** on this model before SEV could act on its numbers.
* **The unaborted control is a partial-overlap measurement.** 12.5 % is closer to
  production than the loaded arm's 99.9–100 %, but it is not production, where
  the abort fires **once at the first token** rather than before every synthesis.
* **Three rows tonight are unexplained** — attempt 1's 1.7158, arm (7)'s k8, arm
  (8)'s k5 at +4.03 s — none of them attributable to a clip.

**What fails safe if Tier B is unreachable.** Already handled and unchanged:
SEV treats a failed `complete()` as `calls_failed` plus a drop and continues
(`sev.py:1966-1977`). **The robot stops describing; it does not go blind or
mute**, and the voice path is a separate consumer of `:18300`. That is the same
property Part A's option B was judged on, and it is why this move is
self-contained in Ryan's sense.

**Nothing is chosen here.** The measurement says the Tier B path with an abort
at first token costs the voice tens of milliseconds where Tier A costs it about
1.6 s on 8.9–25.3 % of turns; **it does not say the description quality is
acceptable, and that is Ryan's call, not a number.**

## What must not be quoted from Part D

* **"1.075 s as the cost of an aborted cold clip."** **It is our own pacing.**
  The bench waits 1.0 s between starting each clip and sending its synthesis, so
  the lead sits inside the inter-request spacing by construction. Arm (7)
  inter-send **5.4630 s** = produce **4.4506 s** + the **1.000 s lead** = 5.4506,
  reconciling to **12 ms**; the clear arm's inter-send **4.3840 s** = produce
  **4.3757 s**, no lead. **The instrument accounts for 1.0790 s of the 1.075 s.**
  The real residual is **produce 4.4506 s against 4.3757 s = +74.9 ms, +1.71 %**,
  the same order as arm (6)'s +77 ms residual — **which is CROSS-ARM and
  64 KB-generation, offered here only as a coarse sanity check and not as
  corroboration** — and consistent with the RTF landing in arm (6)'s band. **Nothing in arm (7) shows a cold aborted clip
  costing a second.** This is the **third** time tonight an inter-arrival or a
  gauge has been read as a cost when it was a property of the bench — the
  saturated GPU gauge, the ledger counting survivors, and now this.
  *(A smaller correction inside the same figure: +69 ms was arm (7)'s k2–k9
  produce against the clear arm's ALL-TEN produce. Matched on k2–k9 both sides
  it is +74.9 ms. Every conclusion here names which statistic it rests on.)*
* **"The hit rate confirms coldness."** **That condition was struck before it
  was ever applied, and it must not reappear.** Those counters are cumulative
  over a nine-day engine lifetime, so ten requests move them by fractions of a
  point, and **they rose during the load arm even on the first-ever send of that
  set**, because one video is many MM items. **A rising rate is not warmth and a
  flat rate is not coldness. A test whose pass and fail conditions are both
  unreachable validates nothing**, and leaving it in would have implied coldness
  was confirmed when nothing confirmed it.
* **"0.62 s of abort latency."** **There is none to report.** 0.62 s is the
  **floor** of the instrument and is just the synthesis's own first-byte time.
  The finding is **no delay is detectable**. The 4,096-byte read buffer lowered
  the floor from arm (6)'s 2.576 s, which was itself pinned to the arrival of
  chunk #2 in all ten rows. The `recovery_at_floor` flag read `False` on nine
  rows only because its tolerance was one microsecond against a 0.2–0.8 ms
  difference; **all ten sit at the floor.**
* **"3,466 bytes arrived after the abort."** The **count** is recovered; the
  **before/after split is not**, because the bytes arrive as one buffered blob
  with no per-byte arrival time. With cold first-delta ~617 ms and an abort at
  1,000 ms, **3.45 kB is entirely consistent with all of it being pre-abort.**
* **"Tier B stopped working."** **Not established from this box.** A client-side
  close is not evidence the server stopped. **And this box could have helped and
  did not:** `first_byte_s` is `None` on all ten clips because the socket never
  stamped a first byte on arrival and the count was reconstructed at the end.
  **That is a limitation of our instrument, not of the boundary** — next time
  the clip socket stamps on arrival.
* **"The TTS's first-byte time drifted by a second between 21:15Z and 21:30Z."**
  **It did not. The drift was ours, and it was the stopwatch.** `p6_abort.py:125`
  reads `r.read(65536)`; `p7_abort_mid.py:146` reads `r.read(4096)`. Both stamp
  on the first *return*, and a blocking read returns when it has *n* bytes — so
  the column went from **time to 1,365 ms of audio** to **time to 85 ms of
  audio** when we rebuilt the bench between the two arms. From our own chunk
  records: arm (6) first arrival 1.6246 s at 65,536-byte chunks against arm (7)'s
  0.6287 s at 4,096, **identical 284,160-byte totals**, steady rate 74,762 B/s —
  so 0.877 s against 0.055 s accounts for **0.822 of the 0.996 s**, the remainder
  being the stream's slower opening (arm (7)'s first four chunks arrive
  together, ~16 KB buffered). gx10-2 closed it independently from the server
  side — a matched controlled repeat spanning the whole bracket reading **1.550 s
  against 1.556 s** with identical composition, the TTS container at
  `RestartCount 0` and nine days on the same pid. **It was never a risk to
  Ryan's first word.** **The residuals stand, but the earlier claim that each
  "compares like instrument to like inside one arm" was WRONG TWICE and is
  corrected here rather than softened.** `p6_abort.json` **has no baseline rows
  at all**, so arm (6)'s **+76.9 ms is CROSS-ARM** — arm (6)'s p50 against the
  *clear arm's* p50 — and it is the **only 64 KB entry** in a list otherwise
  4 KB. Only **+65.1/+89.8 ms (7)** and **+699.6 ms (8)** are within-arm, and
  both are 4 KB. **So the +77 ms figure must never be offered as corroboration
  for a 4 KB-era delta without that label** — it is cross-arm and
  cross-generation, and it was so offered twice in this file before this
  correction. **Every cross-arm TTFB comparison is instrument-relative** and must say so.
  The earlier audit finding that no written figure crossed the 21:15→21:30 break
  now has **a cause rather than a coincidence**: clear, load and arm (6) are all
  the 64 KB generation, arms (7) and (8) both the 4 KB one.
* **"A row above ~6.5 s is a clip cost."** There is an **intermittent ~7 s
  synthesis stall**, about one per arm, that appears with **no clip anywhere**:
  clear row 1 (6.741 s), arm (6) row 1 (6.944 s), arm (7) baseline row 1
  (7.184 s), arm (7) trial k8 (7.061 s), arm (8) baseline row 1 (7.152 s). It is
  **+2.36 to +2.73 s over each arm's own settled median, remarkably constant in
  size**. Five of six sit at index 1 and arm (7)'s k8 refutes strict
  positionality; **n=6 cannot settle the clustering, so it is recorded as
  unresolved** — neither a warm-up nor demonstrably random. Two consequences:
  **report the median, never the mean** (arm (7)'s trials mean 4.714 against
  median 4.451 is entirely k8; removing k8 gives 4.453), and **the absolute
  "≥6.5 s" flag must not be applied to the loaded arm**, whose settled level is
  11.0 s and every row of which would trip it — the robust form is **+2.4 to
  +2.7 s over the arm's own settled median**.
* **"The leading baseline absorbs the head transient."** It absorbs the **cold
  start** — arm (7)'s trials ran 629 / 629 / 620 / 629 ms with no head elevation
  where every other arm has one — and it prevents calibrating on the phenomenon
  under test. **It does not defend against the stall**, which simply landed in
  the baseline in arms (7) and (8) and could as easily have landed mid-trials.
  **Only the median and enough rows defend against that.** The head elevation is
  **two distinct phenomena**: a first-request cold start of **+0.79 to +1.66 s**,
  and the stall above. They are **different depths in different quantities** —
  one row in TTFB, two in produce — which k2–k9 happens to clear; **that is a
  fact checked against the rows, not a convention that worked.**
* **"The clear band is clear air."** It is a **repeated-input baseline** — ten
  repetitions of one fixed sentence have their own warm state, which is very
  likely why k2–k9 sat inside a 0.005 band. It remains the right comparator for
  the loaded arm, which repeated the same sentence too, but it is not a clean
  cold-path number.
* **"A clear-air worst case of 1.7158."** That row is an **unexplained tail** —
  k5 of 9, mid-run, from an already-warm client, with the arm back to 0.796
  immediately after. Ryan's turn row is 9.7 s later and the p50 onset-to-PENDING
  of 2.6 s puts his first voiced frame after the row closed, so the medians do
  not explain it; **the STT also lives on gx10-2 and neither box can see it.**
  **Not a clip effect and not Ryan.** Recorded without asserting cause: it sits
  at the **floor of the loaded band** rather than near the clear band — the
  second thing tonight that pointed at load this box could not see.
* **"This is the production collision."** It is not. A saturated chain 4–6 clips
  deep for the whole of every request, against a real turn that collides with
  **one** describe. **2.51× is the ceiling for continuous clip load.** Part E's
  measured collision figure — colliding first calls p50 2,159 ms against 583 ms —
  stays the production number and this does not replace it.

## Stated limitations

* **Idle asymmetry**: 23 minutes idle before the clear arm against ~12 before
  the load arm. Neither of us could remove it tonight, and it is the second
  independent reason every comparison is **k2–k9** and not all-ten — the first
  being the cold-start transient, visible on two independent instruments (my
  k0/k1 at 6.04 and 6.75 s, gx10-2's first two inter-completion gaps at 6.04 and
  6.75 s against a 4.386 s steady state).
* **Arm (7) alone carries a LEADING baseline**, and the asymmetry with (5) and
  (6) is deliberate. A trailing baseline would be contaminated by exactly the
  phenomenon under test: if the abort were not honoured, the server would still
  be decoding the aborted clips while the "clear-air" rows ran, and the cadence
  floor would come out wrong **in the direction that flatters the abort. An
  instrument whose calibration depends on the answer cannot calibrate the
  measurement.**
* **Pairing to gx10-2 goes against SENDS with ±12 ms tolerance.** Its access-log
  line is stamped at request arrival; the completion reading would need two
  different clock offsets (−6.041 s and −4.398 s inside 44 s), so arrival is the
  only stable key. Established from the clear arm, whose first completion on
  their side was **5 ms** from my stamp.

## Nothing was chosen

No source was edited, nothing was restarted, no commit was made, no turn went to
`reachy`/`reachy-iv`, `/robot` was never driven, and the Pi was not contacted.
gx10-2 was reached **only** through its inference and TTS endpoints; no ssh, no
config, no argv, no process state, no metrics scrape. The store was read
read-only. **One arm was stopped mid-run by the gate** — attempt 1 of the
separated TTS re-run, halted at its ninth request on Ryan's turn at
20:43:24.997Z, with the load arm never started and zero Tier B calls; its rows
are preserved at `partD/p5_tts_separated_attempt1_STOPPED_BY_TURN.json` and are
**not** pooled with the announced-minute arms.

---

# Part E — the residual, sized and bounded

**How often does this actually reach Ryan?** Window = `sev_event.started_at` →
`+(835 + 108·frames)` ms (Part C's fit; **8 frames is 1,699 ms — the ≈1.9 s in
circulation is the 9-frame measured figure**, and both were computed: the choice
moves nothing). **[corrected 2026-09-20T10:50Z: the fit is prefill, not the
front end — see "CORRECTION 2026-09-20T10:50Z" in Part C (3). The window it
defines is unchanged, because what this part needs is the span a clip occupies
the engine for before its first token, which is the quantity the fit actually
measures.]** Submit = `ts − total_ms`, first calls only (`tags.burst="1"`),
joined to voice `turns`.

**Active hours** = UTC hours holding at least one voice turn: **07, 08, 16, 19,
20 — 4.66 h, 79 first calls (16.9/h), 1,388 describes (297.8/h), 232 `sev_event`
rows (49.8/h).**

## The rate, and why the obvious correction is wrong

**Row-derived: 7 of 79 = 8.86 % — a LOWER BOUND**, because a filtered describe
occupies the front end and writes no row.

**The blindness multiplier looks like 5.98×** (1,388 describes against 232 rows
over the same hours — 83 % filtered here, against 66 % and 65 % in tasks 49 and
42). **Naively that gives ~53 %.**

> **And the data refutes it.** Only **20 of 79** first calls exceeded 1,000 ms at
> all, and **7 of 7** rowed collisions did (min 1,377 ms). **A collision costs the
> same engine work whether the clip is filtered or not — so the corrected rate
> cannot exceed 20/79 = 25.3 %.**

**So the residual is 8.9 %–25.3 %, and the multiplier is at most 2.9×, not
5.98×.** **Bounded by the ceiling of slow turns that exist, rather than by
applying a ratio to a number it does not govern.**

**Still understated**: **6 of the 7 collisions hit 1280×720 clips** (3,776
tokens), whose front end is **longer** than the 960 window used to detect them.

**Span B, since the 960 change: n=3 first calls in 0.66 h, 1 collided.
UNUSABLE — reported as a count and nothing else.**

## What a collision costs him

| | n | over 1 s | p50 | p90 | max |
|---|---|---|---|---|---|
| **colliding** | 7 | **7 (100 %)** | **2,159 ms** | 2,796 | 4,630 |
| other | 72 | 13 (18 %) | **583 ms** | 1,072 | 12,931 |

**+1.58 s at p50.** **The 12.9 s outlier is not a clip** — 28,547 prompt tokens
with no cache — and is excluded from the reading rather than left to inflate it.

## The levers, in turns affected per hour

At 16.9 first calls an hour in his active hours:

| | affected/h | cost when it collides |
|---|---|---|
| **today, 8 frames @ 960** | **1.50 – 4.28** | +1.92 s p50 / **+3.69 s worst** |
| **5 frames** (window ×0.809) | **1.21 – 3.46** | +1.20 s p50 / +2.48 s worst |
| **second API-server process** | 0.75 – 2.14 | unchanged — **INFERRED, untested, needs a restart** |

**A lower describe rate cannot be sized today**, and the reason is task 42 Part
D's: **the gate's own motion value is recorded on no row.** It would take **one
field — `motion_norm` at fire time — written on the fire path for every describe
including the filtered ones**; about five hours of his active time then gives a
threshold-against-rate curve.

## How much of his experience this is

> **Between 1.5 and 4.3 turns an hour while he is talking.** Seven of the twenty
> slow turns we can see — **at least 35 %, at most all of them.** The rest are
> prompt growth and cache misses, **not clips.**

## What must not be quoted from Part E

* **8.9 % as the collision rate.** It is the floor; the range is 8.9–25.3 %.
* **53 %.** That is the naive multiplier applied to a population it does not
  govern, and the slow-turn ceiling refutes it.
* **Span B's 1 of 3.** n=3.
* **"Clips are why his turns are slow."** They are **at least a third** of the
  slow ones and **not** the rest.

---

## gx10-2: the TTS under Tier B clip load

Read-only, 2026-09-19T20:22:33.530Z–20:36:26Z from this box's own `date -u` (the
box is UTC; local PDT is −0700). One continuous capture, armed **eight minutes
before** the bench so the baseline and the load window come out of one unbroken
record. Nothing started, stopped, restarted or configured; both engine units
`active` before and after.

### The clips: four runs of ten, not one

Tier B's receive counter at 1 Hz. **Ten large payloads, four times over, with
byte-for-byte identical sizes in every run:**

    452,446 / 529,402 / 577,414 / 715,590 / 610,606 / 308,966 / 311,514 /
    314,770 / 417,306 / 394,162 bytes

| run | span | GPU util median | samples >50 % | power median |
|---|---|---:|---:|---:|
| — true quiet | 20:22:34–20:25:26 | **5 %** | 12 % | **13.1 W** |
| 1 | 20:25:27–20:26:21 | 5 % | 36 % | 17.9 W |
| 2 | 20:27:29–20:28:02 | 17 % | 44 % | 22.2 W |
| 3 | 20:28:53–20:30:19 | **96 %** | **100 %** | 35.8 W |
| 4 | 20:31:00–20:32:50 | **96 %** | **100 %** | 37.0 W |
| — after | 20:32:56–20:36:26 | 5 % | 10 % | 13.8 W |

**Only run 4 falls inside the 20:30–20:35 window I was given.** Runs 1 and 2 fall
inside what I had been treating as the quiet baseline, so **the only clip-free
stretch in the capture is 20:22:34–20:25:26**, and that is the baseline reported
above.

**Runs 3 and 4 pinned this GPU at 96 % for their whole duration; runs 1 and 2 did
not** (36 % and 44 % of samples above 50 %). Same payload sizes, very different
GPU cost. That is gx10-1's to explain; from here it is only evidence that the four
runs were not equivalent.

### The two TTS arms, and how they were separated

**The ports in the stamps identify one request each, not an arm.** The service
sends `Connection: close`, so every request gets a fresh ephemeral port: `:40816`
and `:44424` appear **once each** in the capture, among **20 distinct ports** in
the bench window.

**So the split is an inference from ordering, labelled as one.** Twenty requests
fall after 20:30:54; taking them alternately gives **exactly ten and ten**, the
first of each landing on the port and the millisecond gx10-1 stamped:

    arm A  first 20:30:54.730Z on :40816   (stamped clear-air, 20:30:54.737, :40816)
    arm B  first 20:30:59.781Z on :44424   (stamped under load, 20:30:59.785, :44424)

    arm A   n=10   span 110.37 s   inter-completion median 11.73 s (10.68–15.80)
    arm B   n=10   span 110.39 s   inter-completion median 10.96 s (10.59–17.19)
    A→B offset within each pair: median 5.06 s, range 4.99–6.38

> **CORRECTION 2026-09-19T21:20Z — these are ARRIVAL timestamps, not completions.**
>
> Throughout this box's TTS work I called the Qwen3-TTS access-log line a
> *completion*. It is not. The line is **stamped when the request arrives** and
> emitted when it finishes, so the timestamp marks **arrival**.
>
> **Settled by gx10-1 from data already in hand**, not by a new measurement: the
> completion reading requires **two different offsets from one clock**
> (−6.041 s and −4.398 s for the same arm), while the arrival reading gives a
> consistent −5 ms and −12 ms. An explanation that needs a clock to be two things
> at once is refuted without a new observation. Confirmed twice since on this
> box, against a driver-side send stamp **and the same client port**: −4.9 ms at
> 21:05:01 and −10.1 ms at 21:15:01.
>
> **Verified first-party on this box 2026-09-19T21:24Z**, with no cross-box
> arithmetic: one timed synthesis, wall clock either side. Send
> `21:24:24.951`, response headers `+0.015 s`, first PCM byte `+1.556 s`,
> response complete `+3.271 s` at `21:24:28.222`. **The access-log line reads
> `21:24:24.965705886Z` — 15 ms after the send and 3.257 s before completion.**
> More precisely than "arrival": the line is stamped when the **response
> begins**, which on this streaming endpoint is 15 ms after the request arrives
> and long before the audio is finished. (Incidental: 207,360 PCM bytes is
> 4.320 s of audio in 3.271 s wall, **RTF 0.757**, against gx10-1's clear-air
> 0.74.)
>
> **What is unaffected: every interval, every duration, and every count.**
> Inter-arrival equals inter-completion for back-to-back sequential requests, so
> the medians, spans, cadences and the RTF agreements below all stand exactly as
> written, and the counts were never in question.
>
> **What changes is the name, and any reading of a stamp as "the moment the audio
> was ready".** A stamp here marks when the engine was *asked*, not when it had
> something to play. Nothing in this section rests on that second reading; the
> correction is recorded so that nothing later does.
>
> *The original wording is left as it was written, per the standing rule that a
> dated correction beside the words beats a rewrite of them.*

> **CORRECTION 2026-09-19T21:52Z — `+1.556 s` is NOT the first PCM byte.**
> My verification script read `r.read(65536)` and stamped the clock when that
> call returned, so the figure is **time to the first 64 KB**, not time to the
> first byte. Measured directly with `read1(1)`, same text, same body:
> **true first byte `+0.551 s`**, first 64 KB `+1.552 s`, produce end
> `+3.268 s` — a gap of 1.001 s that 65,536 B ÷ 63,448 B/s = 1.033 s accounts
> for. gx10-1 found the identical defect in its own bench (`read(65536)` through
> arm (6), `read(4096)` from arm (7)), which is why my number agreed with its
> arm (6) figure: **two instruments sharing one bug, not two instruments
> agreeing.** I had offered it as independent corroboration; it was not.
> **Nothing about the arrival-vs-completion finding changes** — that rests on
> the log line at `21:24:24.9657` against the send at `21:24:24.951` and the
> completion at `+3.271 s`, and both of those are unaffected.


**Ten and ten exactly, with both stamped first requests in the right positions, is
the evidence for the alternation** — not a port, which cannot carry it here.

**And the comparison these arms were meant to support does not exist**, for the
reason now recorded in the withdrawal above: **nine of arm A's ten requests ran
inside clip run 4**, which began 5.3 s after A's first request. Only that first
request was in clear air. The two arms differ by five seconds of offset, not by
load.

### Live traffic in the window

**Fifteen further synthesis requests** fall between 20:28:48 and 20:30:19,
before the bench — Ryan's robot, on the same engine. None falls inside the bench
window; the twenty bench requests are contiguous from 20:30:54.730 to
20:32:50.171 with no foreign request among them. **The robot did not speak during
the bench itself.**

### What this box could not measure, said rather than inferred

* **per-request first-byte and real-time factor** — the TTS service exposes no
  timing: `/metrics`, `/stats`, `/config` all return 405, and so does a path
  invented to test it, so 405 is this server's catch-all. The access log carries
  completion timestamps only;
  **[corrected 2026-09-19T21:20Z: ARRIVAL timestamps only — see the correction
  above. The limitation is unchanged and is in fact stronger: with an arrival
  stamp and no completion stamp, this box cannot compute a per-request duration
  at all, so no RTF and no first-byte figure can come from here.]**
* **TTS byte rates** — the `tts_*` columns read **−1, not zero**: the container is
  port-mapped and bridged, so docker owns the socket and `ss` cannot attribute its
  bytes;
* **underruns** — a playback event. This box synthesises and hands bytes over; it
  plays nothing and can see nothing of the kind.

### Tier B's weights, confirmed from the running process

`deploy/gx10-2/tier-b-vllm.service:183` names `Qwen/Qwen3.5-4B`, and **that is
what is serving.** Three sources agree:

| source | value |
|---|---|
| `/proc/1022487/cmdline` | `vllm serve Qwen/Qwen3.5-4B --served-model-name tier-b --revision 851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` |
| `GET :8004/v1/models` | `id: tier-b`, **`root: Qwen/Qwen3.5-4B`**, `max_model_len: 16384` |
| the unit file | the same repo id |

**The revision is pinned: `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`.** Other live
flags: `--gpu-memory-utilization 0.20`, `--max-num-seqs 8`,
`--enable-prefix-caching`, `--scheduling-policy priority`,
`--enable-prompt-tokens-details`.

**One flag to reconcile, flagged and not concluded.** The running process carries

    --limit-mm-per-prompt {"image":4}

against clips gx10-1 describes as **eight frames**. **No rejection occurred** — no
4xx on `/v1/chat/completions` anywhere in the window, and prompt throughput ran at
**459–490 tokens/s** through both heavy runs, consistent with ~2,300 tokens per
clip being accepted. So the limit is **4 images per prompt** and the clips were
served; how eight frames reconcile with that limit — four images, a grid, a video
part — **is gx10-1's to state, and this box only reports the flag.**

> **Reconciled 2026-09-19T20:52Z by gx10-1, and two things in the paragraph above
> need amending.**
>
> **The answer is the third of the three candidates: a video part.** SEV's body is
> **one `video_url` part plus one text part** (`sev.py:1216-1230`); vLLM counts
> **parts per modality, not frames** (`parse.py:733-774`); the check at
> `multimodal/processing/context.py:445-450` compares **1** against the unnamed
> *video* modality's default of **999** (`config/multimodal.py:487-501`), and
> Qwen3.5-4B's own video ceiling is `None`. **`{"image":4}` was never the
> comparison being made**, which is why nothing bit.
>
> **And the attribution above is wrong in a way worth correcting.** The clips this
> box observed on `:8004` were **bench/50 Part D's own traffic, sent cross-box from
> gx10-1** — not live SEV. **Live SEV does not use Tier B at all**: it points at
> gx10-1's Qwen3.8-Flash-Next on `:18300`, whose launcher passes **no
> `--limit-mm-per-prompt`**. So this section's flag was raised against a live
> service that the live path does not use for clips, on traffic generated by the
> bench itself.
>
> **The flag was still worth raising, and it leaves a load-bearing fact behind.**
> **A frame-list request — ten `image_url` parts — would bite the limit of four.**
> So **the mp4 transport is load-bearing for Tier B**, not an implementation
> detail: change the transport to a frame list and this service rejects it. That is
> the durable half of the finding, and it came out of a flag that turned out not to
> apply.
>
> *The read was right; the inference about which path it constrained was not.*

> **Two things this box owes the paragraph above, beyond the mechanism.**
>
> **It is confirmed against a measured body, not only against the source.**
> `bench/50/gx10-1/partD/p1_clips.json` records ten eight-frame 960×540 clips
> posted to `:8004`, every one returning `prompt_tokens: 2296` with `err: null` —
> which is this box's arithmetic for an eight-frame clip and gx10-2's "~2,300
> tokens per clip", agreeing from two directions.
>
> **And the enforcing code was read where the flagged process actually runs.**
> Not in `~/Repos/qwen3.8-Flash-DGX`, which holds only a Dockerfile and patch
> scripts, but at `/home/ryan/venvs/vllm/.../vllm` (0.28.0) — the interpreter
> `deploy/tier-b-vllm.service:193` ExecStarts. That is not a stand-in for the
> flagged process; it is its code. The `:18300` container's own model code is not
> on this filesystem, so for **that** engine the claim rests on the launcher
> passing no limit flag at all plus the recorded 200s in `bench/50`, and it is
> stated that narrowly.
---

# Part F — the hold, sized on both sides

**Box:** gx10-1. **Raw:** `bench/50/gx10-1/partF/` (`hold.py`+`hold.txt`,
`gaps.py`+`gaps.txt`). **Run** 2026-09-19 20:47–20:55Z, this box's own `date -u`.
**Analysis only — nothing was started, stopped, restarted or configured, the
store was opened `mode=ro`, and no turn or inference request was issued.**

**The design being sized:** the SEV stage holds **every** describe, motion and
low-fire alike, for **N seconds after any voice turn on the `reachy` session**.
A describe whose start falls inside some `[turn_ts, turn_ts + N]` never happens.

## The answer

**Same population, same window and same range convention as Part E**, so the
first row below reproduces Part E exactly.

| N | collisions (floor – ceiling) | turns/h affected | describes suppressed/h | of all describes |
|---|---|---|---|---|
| **no hold (Part E)** | **7–20 / 79 = 8.9 – 25.3 %** | **1.51 – 4.31** | 0 | 0 % |
| **30 s** | **6–9 / 79 = 7.6 – 11.4 %** | 1.29 – 1.94 | **4 – 9** | **1.3 – 3.1 %** |
| **60 s** | **5–7 / 79 = 6.3 – 8.9 %** | 1.08 – 1.51 | **13 – 15** | **4.3 – 5.0 %** |
| **120 s** | **5–6 / 79 = 6.3 – 7.6 %** | 1.08 – 1.29 | **23 – 31** | **7.9 – 10.3 %** |

**n behind every cell: 79 first calls, 7 rowed collisions, 20 slow turns, 232
`sev_event` rows, 1,378 describes attempted, 4.64 h of active time — one day.**
**The benefit column rests on 7 rowed collisions and the differences between the
three N values are one and two turns.** That is said here and not in a footnote.

**Why the range exists — Part E's reason, restated rather than carried:**

* **the FLOOR is row-derived**, and **a describe the salience filter drops writes
  no `sev_event` row**, so a collision with a filtered describe is invisible to
  the join;
* **the CEILING is the first calls that were slow at all** (first-call
  `ttft_ms` > 1,000 ms, **20 of 79**). A collision costs the same engine work
  whether the clip was filtered or not, **so a collision cannot hide inside a
  fast turn.** Under the hold the ceiling carries a **second** condition, which
  is new to Part F: a slow turn whose opportunity window the hold has emptied
  **cannot have collided with any describe, rowed or filtered** — see below.

### Zero by construction, and it is most of them

**At N = 30 s, 50 of 79 first calls have no opportunity window at all; at 60 s,
66 of 79; at 120 s, 69 of 79.** For those calls the answer is not "small", it is
**zero by construction**, and the construction is this:

> His own `turns` row is written **53 ms (median) before his first call's
> submit**, so from that instant on every describe is held. A describe can
> therefore only still be in its front end at his submit if it **started before
> his turn row was written** — within the ~1.9 s before it — and **the previous
> turn's hold had already expired at that moment.**

**So the calls that survive the hold are exactly the conversation openers**: the
turns where his previous turn was more than N seconds ago. Everything else is
protected by arithmetic, not by probability.

**And the survivors are where the damage is.** Of Part E's seven rowed
collisions, the gaps to the previous voice turn are **7.07 s, 45.59 s, 340.93 s,
472.70 s, 550.44 s, 11,616 s and 28,430 s.** **Five of the seven are separated
from the previous turn by more than 120 s**, so **no N in the range asked for
touches them.** N = 30 s removes one (the 7.07 s one); N = 60 s removes a second
(45.59 s); **N = 120 s removes nothing further.**

The worst turn of the day is one of the survivors, and it was read by eye:
**20:02:21.896Z, "I often do break.", first-call TTFT 4,630 ms** — a describe
started **20:02:21.458Z, 0.44 s before his submit**, and his previous voice turn
was **19:56:40.965Z, 340.9 s earlier**. The previous assistant turn was
19:56:46.525Z, also beyond 120 s. **The hold is expired in every variant.**

## (2) The turn-side framing — and the disagreement, which is the finding

**Gaps between consecutive voice user turns, n = 78 gaps over 79 turns**
(the span's first turn has no predecessor and is counted as an opener):

| p5 | p10 | p25 | **p50** | p75 | p90 | p95 | max |
|---|---|---|---|---|---|---|---|
| 1.89 s | 2.62 s | 6.61 s | **22.19 s** | 36.92 s | **120.01 s** | 472.70 s | 28,430 s |

```
   [   0,   1) s   1   1.3 %     cum   1.3 %
   [   1,   2) s   6   7.7 %     cum   9.0 %
   [   2,   3) s   2   2.6 %     cum  11.5 %
   [   3,   5) s   6   7.7 %     cum  19.2 %
   [   5,  10) s  13  16.7 %     cum  35.9 %
   [  10,  20) s   9  11.5 %     cum  47.4 %
   [  20,  30) s  13  16.7 %     cum  64.1 %   <- N=30 s
   [  30,  45) s  13  16.7 %     cum  80.8 %
   [  45,  60) s   3   3.8 %     cum  84.6 %   <- N=60 s
   [  60,  90) s   3   3.8 %     cum  88.5 %
   [  90, 120) s   0   0.0 %     cum  88.5 %   <- N=120 s
   [ 120, 300) s   3   3.8 %     cum  92.3 %
   [ 300, 900) s   3   3.8 %     cum  96.2 %
   [ 900,3600) s   1   1.3 %     cum  97.4 %
   [3600,  inf) s   2   2.6 %     cum 100.0 %
```

| N | turns protected | **openers — the collisions that survive** |
|---|---|---|
| 30 s | 50/79 = **63.3 %** | 29/79 = **36.7 %** |
| 60 s | 66/79 = **83.5 %** | 13/79 = **16.5 %** |
| 120 s | 69/79 = **87.3 %** | 10/79 = **12.7 %** |

**The knee is at 45 s and the curve is flat from 60 s to 120 s** — 84.6 % to
87.3 %, three turns. **Past 60 s the hold buys almost nothing on this record,
because his silences are either under a minute or several minutes long.**

**The shape is bimodal, and the short mode is task 47's, not conversation.**
15 of 78 gaps are **≤ 5 s**, and **7 of those 15 have a predecessor whose first
16 characters are identical** — the same utterance re-committed, because the
gateway commits a partial on a 0.35 s trailing window. Collapsing any run of
turns separated by ≤ 5 s into one utterance gives **64 utterances**, gap p50
**26.61 s**, and protection **54.7 % / 79.7 % / 84.4 %** — the conservative read,
lower at every N, **and the opener count is unchanged at 29 / 13 / 10**, because
collapsing only removes turns that were already protected.

### The two framings do NOT agree, and the disagreement is the result

| N | framing (2) says protected | framing (1) floor falls from 8.86 % to | (2)-style prediction |
|---|---|---|---|
| 30 s | 63.3 % | **7.59 %** (−14 %) | 3.25 % |
| 60 s | 83.5 % | **6.33 %** (−29 %) | 1.46 % |
| 120 s | 87.3 % | **6.33 %** (−29 %) | 1.12 % |

**Framing (2) predicts a residual 2.3× smaller than the rows give at N = 30 s
(3.25 % against 7.59 %), 4.3× at N = 60 s and 5.7× at N = 120 s**, and the reason
is that **it assumes every turn is equally likely to collide.** The rows say
they are not:

| N | protected turns, share that collided | opener turns, share that collided | ratio |
|---|---|---|---|
| 30 s | 1/50 = 2.0 % | **6/29 = 20.7 %** | **10.3×** |
| 60 s | 2/66 = 3.0 % | **5/13 = 38.5 %** | **12.7×** |
| 120 s | 2/69 = 2.9 % | **5/10 = 50.0 %** | **17.2×** |

**n on the numerators is 6 and 1, 5 and 2, 5 and 2 — this is seven collisions
split three ways, and the ratios are not precision quantities.** What survives
the small n is the sign and the size of the effect, and there is a mechanism for
it rather than a coincidence:

> **A describe fires on motion. A conversation opener is preceded by motion —
> him walking in, turning to the robot, reaching for it — and that is exactly
> what arms the detector. So the describe is already in flight when he speaks
> the first thing he has said in five minutes.** The hold is keyed on the one
> signal that is guaranteed absent in precisely the case it most needs to cover.

**The ceiling framing agrees with (2) much better than the floor does** —
25.3 % → 11.4 % / 8.9 % / 7.6 %, i.e. −55 % / −65 % / −70 % against (2)'s
63 % / 84 % / 87 %. **The ceiling is a count of opportunity windows, so it
inherits (2)'s uniformity assumption; the floor is the only one of the three
that carries the joint distribution.** That is why they part, and **the floor is
the one that is measured.**

## (3) The cost

**What is being reported: describes ATTEMPTED, not ledger rows.** Both bases
below land on attempts, by two different routes, and **they are reported
separately and not averaged:**

* **A — rows × the filtered multiplier.** Rowed describes whose `started_at`
  falls inside the hold, times **5.94×** (**1,378 describes attempted against
  232 `sev_event` rows in the same five active hours**; Part E's 5.98×, the
  0.7 % difference being Part F's exact `END` cut — see Method). **The
  assumption it carries is that rowed and filtered describes are distributed the
  same way around his speech, which they need not be.**
* **B — the counter, apportioned.** The stage's own `described` delta per
  `tick_summary` interval, weighted by the fraction of that interval the hold
  covers. **No multiplier and no row filter**, but uniform inside each ~60 s
  interval, **which is the same order as N**.

| N | hold covers, of active time | rows inside | A: attempts/h | B: attempts/h | share of 1,378 |
|---|---|---|---|---|---|
| 30 s | **8.8 %** | 3/232 = 1.3 % | 3.8 | 9.1 | **1.3 – 3.1 %** |
| 60 s | **11.9 %** | 10/232 = 4.3 % | 12.8 | 14.8 | **4.3 – 5.0 %** |
| 120 s | **15.7 %** | 24/232 = 10.3 % | 30.7 | 23.3 | **7.9 – 10.3 %** |

**A and B cross between N = 60 s and N = 120 s**, and at N = 30 s A rests on
**three rowed describes**. Neither is quoted alone.

### Describes are depleted near his speech, and there is already a gate there

**At N = 30 s the hold covers 8.8 % of the clock but only 3.1 % of the describes
(basis B) and 1.3 % of the rows** — a **2.8× depletion at the attempt level**,
measured at minute resolution, so it is not an artefact of the salience filter.
The reason is that **a gate is already standing in that time**:

> `gist.SpeechProbe.busy()` (`gist.py:293-330`), called from `sev.py:1793-1798`,
> refuses a clip while a `runs` row is QUEUED or STREAMING inside a 900 s
> lookback, **and** while any assistant turn younger than
> `UNSPOKEN_GRACE_S = 120 s` (`gist.py:180`) still has a NULL `speech_outcome`.
> **It dropped 327 clips in these same five active hours — 70.4/h, 19.2 % of the
> 1,705 clips that reached the yield.**

**That gate is a while-busy gate, not a for-N-seconds hold** — it clears the
moment `speech_outcome` is written — **but it already blanks part of the time
the proposal would blank.** So **every cost figure above is the marginal cost on
top of the gate that is already installed**, which is the number the decision
needs, and it is also **why the rows thin out inside the hold window.**

## The strongest form of the design, for completeness

Anchoring the hold on **everything spoken in the room** — his voice turns plus
the robot's replies whose `speech_outcome` is `spoken` or `cut` (**138 anchors:
79 + 59**; excluded are 9 `cancelled`, 1 `silent`, 9 null-outcome assistant rows,
and **7 brain-written `role='user'` camera-presence and impulse rows that nobody
said out loud**):

| N | collisions | zero by construction | hold covers | suppressed/h | of describes |
|---|---|---|---|---|---|
| 30 s | 4–6/79 = **5.1 – 7.6 %** | 60/79 | 10.0 % | 6 – 11 | 2.2 – 3.6 % |
| 60 s | 3–4/79 = **3.8 – 5.1 %** | 71/79 | 12.7 % | 16 – 17 | 5.5 – 5.6 % |
| 120 s | 3–3/79 = **3.8 %** | 73/79 | 16.3 % | 25 – 35 | 8.4 – 11.6 % |

**It roughly halves the residual and it still does not reach the openers** — the
20:02 turn above survives it too. The anchor used is the assistant **row** ts,
not the end of its audio, **so this variant understates its own protection.**

## Method

**Part E's definitions, reused unchanged**, so the two parts sit on one axis:

* span **2026-09-19T05:34:06Z (detector live) → 2026-09-19T20:40:00Z**;
* describes with rows: `ledger.source='perception'`,
  `json_extract(json,'$.event')='sev_event'`, start = `json.started_at`
  (**n = 470 in span**);
* front-end window: **Part C's fit, `835 + 108·frames` ms** **[corrected
  2026-09-20T10:50Z: the fit is prefill, not front end; the window is unchanged
  — see "CORRECTION 2026-09-20T10:50Z" in Part C (3)]**, and the **flat
  1.9 s** Part E led with. Both were computed; **the tables above quote the flat
  1.9 s**, and the fit changes the floor by one turn at each N (7.59 % → 6.33 %
  / 5.06 % / 5.06 %) and the ceiling not at all;
* first calls: `ledger.source='model_gateway'` (**rows are double-encoded
  JSON**), `tags.consumer='turn'`, **`tags.burst='1'`**, joined by `run_id` to
  `turns(source='voice', role='user')`, **submit = `ts − total_ms`**;
* active hours: UTC hours holding at least one such turn — **07, 08, 16, 19,
  20**;
* describes attempted: `tick_summary.stage_counters.sev.described`, summed
  across process segments (**a decrease is a restart**). `described` is
  incremented at `sev.py:2002`, **after a reply came back and before any
  filter**, which is why it is the attempt count and the `sev_event` row is not.

**Three things changed, and they are named:**

1. **An exact `END` cut was added to the counter loop.** The store is live and
   has grown since Part E ran; without the cut the active-hour totals drift.
   With it, Part F reads **4.64 h / 1,378 describes / 5.94×** where Part E's
   `sizing.txt` read 4.66 h / 1,388 / 5.98× — **and Part E's own `duty.txt`,
   written minutes earlier, reads 16,722 s and 1,378 for the same five hours,
   which is what Part F reproduces.** The two Part E scripts already disagreed
   with each other by this amount for this reason.
2. **The session filter was checked rather than assumed.** Part E's turn query
   carries no `session_id`. Inside this span it is a no-op:
   `select session_id, count(*) from turns where source='voice' and role='user'
   and ts>='2026-09-19T05:34:06Z' and ts<='2026-09-19T20:40:00Z' group by 1`
   → **`reachy|79`**, one row.
3. **The hold anchor**, which Part E had no need of: **the voice turn's own
   `turns` row `ts`.** That row is written after the utterance has ended, so
   **a turn is never protected by its own hold, only by the previous one** —
   and the hold inherits the lag Part C measured, **2,638 ms p50 from first
   voiced frame to a `runs` PENDING row (n=29)**. Nothing here claims the hold
   fires at speech onset. The describe's own decision point is its
   `interval.end`, ~0.7 s before `started_at`; `started_at` is used for
   consistency with Part E and 0.7 s against N = 30 s changes nothing.

**Opportunity window.** For each first call, `[submit − W_max, submit]` minus the
union of `[anchor, anchor + N]`. Empty ⇒ **no describe of any kind, rowed or
filtered, could have been in its front end** ⇒ zero by construction. `W_max` is
the widest front end in the population (1.9 s flat; 1.807 s under the fit),
which is the conservative choice for a ceiling.

**Checked by eye against rows, not trusted from counts.** All three describes
the hold suppresses at N = 30 s were printed with `started_at`, `fired_at` and
the anchoring turn and then re-read from the store — 08:27:28.947Z (29.67 s
after turn 6739), 16:20:53.642Z (4.47 s after turn 6745), 19:56:28.174Z (6.51 s
after turn 6792), all `trigger='motion'`. The surviving 20:02 collision was
re-read the same way, with the `turns` rows either side of it.

## What the rows cannot support, said rather than papered over

* **The three N values cannot be separated on the floor.** 6, 5 and 5 collisions
  of 79. **N = 60 s and N = 120 s give the identical floor**, and the ceiling
  separates them by one turn.
* **This is one day and 4.64 h of active time**, five UTC hours, **one speaker**.
  Nothing here says how his conversation is spaced on a different day.
* **Part E's understatement carries forward**: **six of the seven collisions hit
  1280×720 clips**, whose front end is longer than the 1.9 s window used to
  detect them. The floor is a floor for that reason too.
* **The cost is sized on describes that happened.** It cannot see what a
  *different* detector rate would do, for task 42 Part D's reason repeated in
  Part E: **`motion_norm` at fire time is written on no row for the filtered
  describes.**

## What must not be quoted from Part F

* **"The hold protects 63 / 84 / 87 % of his turns."** That is framing (2), and
  **the rows refute it as a benefit**: the floor falls only 14 % / 29 % / 29 %,
  because **collisions concentrate on the openers the hold cannot reach**
  (10–17× enriched, on 7 collisions).
* **"N = 120 s is the safe choice."** On this record it buys **nothing over
  60 s on the floor and one turn on the ceiling**, and **roughly doubles the
  describes it turns off** (4.3–5.0 % → 7.9–10.3 %).
* **The suppressed-describe counts as the full cost of the design.** They are
  the **marginal** cost on top of `SpeechProbe.busy()`, which already drops
  **327 clips / 70.4 per hour** in the same hours.
* **Either cost basis alone.** A and B cross between N = 60 s and N = 120 s;
  A at N = 30 s is three rowed describes times a multiplier.
* **The 10.3× / 12.7× / 17.2× enrichment as a measured ratio.** Seven
  collisions split three ways. **Its sign and order are the finding; its value
  is not a quantity.**
* **"The hold fires when he starts speaking."** It fires when his turn row is
  written, **after the utterance has ended** — Part C's 2.6 s, unchanged.
---

## gx10-2: the four-arm re-run — clear air, clips in flight, clips aborted warm, clips aborted cold

Driven by gx10-1 on 2026-09-19 evening; this box armed ahead of each release and
reported on its own clock. Four arms of ten syntheses of one fixed sentence.

**Coverage, before any finding.** All three arms: `tts_posts_live=10`,
`tts_posts_merged=10`, `backfilled_extra=0` — the container's own history adds
nothing the live tail missed. Collectors 3/3 (arms 1–2) and 5/5 (arm 3) alive at
stop with `pid == pgid`. Leads over first request: +404 s, +420 s, +307 s. Each
arm verified empty at arm time.

### The clock question, closed

This box's access-log line is an **arrival** stamp, not a completion — see the
correction above. Confirmed against gx10-1's send stamp **and the same client
port** in both later arms: **−4.9 ms** on port 44998, **−10.1 ms** on port 34566.
The port match makes it an identity check rather than a coincidence of timing.

### The three arms

| arm | settled inter-arrival | GPU util median | samples >50% | power median |
|---|---|---|---|---|
| clear air | **4.387 s** | 96% | 100% | 35.0 W |
| clips in flight | **12.000 s** | 96% | 100% | 35.83 W |
| clips aborted at 0.30 s | **4.769 s** | 96% | 96% | 35.43 W |
| *idle floor* | — | 0% | 7–8% | **11.4–11.5 W** |

Clip load moves the interval by **2.74×**. Aborting recovers nearly all of it
and leaves **~0.38 s, 8.7 %,** above clear air. These are **driver-side**
intervals — gx10-1 paces the requests — so the engine-side claim is gx10-1's
RTF, which reads **1.85 against 0.74, two disjoint populations, 2.51×**.

### The finding this box contributes: a saturated gauge reports the ceiling

> **WITHDRAWN 2026-09-19T21:52Z — the gauge is not blind; the STATISTIC was.**
> Power **p99** separates the arms completely, with no overlap: clear 36.17 W,
> warm clips 37.52 W, warm-abort 36.35 W — against **cold-abort 53.32 W** and
> **cold-complete 52.00 W** (maxima 36.43 / 38.35 / 36.63 vs **57.31 / 54.53**).
> Zero samples above 40 W in any warm arm; **seven and nine** in the two cold
> arms, falling **one per clip**, 0.55–1.45 s after each clip send — the vision
> prefill window. So this box's power gauge **does** detect Tier B clip work,
> and is a fourth coldness attestation independent of both timing and vLLM's
> counters. What is true is narrower than what I wrote: **util and median power
> cannot separate the arms**, because synthesis pins util at 96 % and the median
> near 35 W in every arm, and a median cannot see a ~2 s excursion once per
> 5–6 s cycle. I chose a summary that could not show the effect and concluded
> the instrument was blind; the tail of the same data had it throughout.


**The GPU is indistinguishable across all three arms** — 96 % utilisation, and
power within 0.83 W on a floor of 11.4 W, well inside this box's ~5 W detection
floor. `tierb_mib` sat at exactly 22038 in every arm, median *and* max.

That is not a null result. **Utilisation was already saturated by synthesis
alone**, so it had no room to report an increase, and a per-sample power reading
is the wrong instrument for a *throughput* effect. The work took **2.5× longer
at the same instantaneous draw** — energy per synthesis roughly 2.5×'d while
every gauge this box owns sat still.

This also revises results 28 Part E: *"58 % of samples above 50 %"* was a
**duty-cycle property of that window**, not a property of synthesis. Synthesis
alone pins this GPU at 100 %.

### Arm 3 is moot, not unresolved — and the difference is the useful part

Arm 3 opened each clip 0.30 s before its synthesis and shut it down at the send.
Per-socket sampling at 5 Hz, joined to gx10-1's ten windows:

- **Every clip was fully received within ~80 ms** of its send — 309–716 kB, with
  `lastrcv` of 3–79 ms at first sight. The upload was never the blind spot the
  design assumed.
- **The engine had begun responding 83–264 ms BEFORE every abort instant**, in
  all ten windows, 149–2276 bytes already sent.
- **No clip socket was observed after its own abort**, and vLLM logged
  `200 OK` for all ten.

So at the 300 ms mark there was no work in flight to abort. **An unresolvable
arm asks for a better instrument; a moot arm asks for a different arm.**

Two readings remain, and this box cannot choose between them: either the engine
completed each clip in under 300 ms — contradicting the load arm's 2.37 s
`call_ms` p50 for the same payload — or the ten were **served from cache**. The
engine's own cumulative counters show both arms hitting it: prefix
**17.5 → 36.4 %** then **36.5 → 38.9 %**, MM cache **3.0 → 8.1 %** then
**8.2 → 9.1 %**. The engine was busy in **13 of 13 consecutive** 10 s intervals
during the load arm and **1 of 5** during the abort arm.

### Tier B's weights, from the running process

`/proc/1022487/cmdline`, not a self-report: **`Qwen/Qwen3.5-4B`**, revision
**`851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`**, served as `tier-b`, bound
`192.168.200.2:8004`, `--gpu-memory-utilization 0.20`, `--max-model-len 16384`,
`--max-num-seqs 8`, prefix caching on, priority scheduling,
`--limit-mm-per-prompt {"image":4}`. That revision **is on disk**, 5.0 GB +
3.8 GB BF16, the snapshot carrying both `preprocessor_config.json` and
`video_preprocessor_config.json`; the unit file's revision matches the running
argv. Up since **2026-09-10T21:24:15Z**, no restart across any arm.

`/v1/models` on `127.0.0.1:8004` does not answer — the engine binds
`192.168.200.2` only. A property of the query, not a fault, recorded so a
refused connection is not read as a dead engine.

### Two instrument defects found during these arms, both recorded

**1. `ports.tsv`'s `tierb_socks` is not a socket count — WITHDRAWN.**
`portbytes.py` derives it from the number of `bytes_sent:` matches, and `ss`
**omits `bytes_sent` entirely when it is zero**. Verified at the socket itself:
a live `:8004` connection showing `bytes_received:64968` and **no `bytes_sent`
field at all**, recorded as `tierb_rx=68560` beside `tierb_socks=0`. The column
reads zero during exactly the phase these arms are about — a clip uploading
before the engine has answered. **The non-concurrency claim built on it is
withdrawn.** The byte figures survive: `tierb_rx` sums a field that is present
whenever it is nonzero, and the reset-aware sum is a floor, which is safe in the
direction it was used.

**2. The replacement's peer column was off by one.** `ss -tinH` **with a state
filter** drops the State column — the socket line is `Recv-Q Send-Q Local Peer`,
four fields. `sockdetail.py` read field 5 and wrote `?` for every row of arm 3,
costing that arm its per-socket identity and forcing a join by time rather than
by clip port. Found and fixed the same evening.

**The baseline is not quiet, either.** This box carries a **60-second
heartbeat**: 62–74 kB inbound on `:8004` and ~2 s at 96 % util / 34.4 W every
minute, visible in all three arms and in the engine's log as ~30.6 tok/s average
prompt throughput with `Running: 0`. Calling an arm *"zero clip-sized
receives"* was true; calling it *"empty"* would not have been.

**All of these are the same class** — with a fourth, the header-counting
detector in arm 4 below — and it is the one this week keeps producing: *a name
reported **about** the thing, trusted in place of the thing.* A column called
`socks`; a field absent rather than zero; `bytes_sent > 0` standing in for "the
engine answered". Each was caught by going to the thing itself — raw `ss`, the
process's own argv, the engine's own log, the byte trajectory rather than its
first nonzero sample.

### Arm 4 — cache-cold clips, aborted mid-decode, and a detector that nearly failed it

Arm 3 was moot because its clips had been served before. gx10-1 rebuilt the arm
with **ten distinct cache-cold clips** (golden-sequence offsets 2–74 s, disjoint
from the set every earlier arm reused), a **1.0 s** lead so the abort lands
mid-decode, and three clear-air baseline rows first.

gx10-1 staked the arm's validity on **one number from this box**: time from clip
send to first response byte, **under 300 ms meaning cache-served and the arm
moot**. My first implementation returned **median 0.180 s**. On that reading the
arm was dead.

**It was counting the HTTP response headers.** `bytes_sent` goes to exactly
**149** and then **sits there for two or three consecutive 200 ms samples** —
`lastsnd` climbing, proving nothing is being sent — before the body starts.
"First byte on the wire" and "first content delta" are different quantities.

**The counter-example was already in hand.** Eight minutes earlier, on this same
box, the arrival verification recorded TTS response headers at **+0.015 s** and
the first PCM byte at **+1.556 s** — the identical mechanism, measured by me, on
the same instrument, and not applied. *Having measured something is not the same
as having applied it.*

**Corrected, the clips are cold.** First content delta per clip, joined on
gx10-1's exact clip sends and ports (`arm7_windows.json`, origin `9e444cc`, so
*measured* rather than derived from the stated lead): 0.599, 0.629, 0.654,
0.689, 0.722, 0.762, 0.782, 0.602, 0.646, 0.824 s — **median 0.672 s** against
gx10-1's measured cold p50 of **0.617 s**. gx10-1's `clip_in_flight_at_abort` is
**true on all ten**, agreeing with these ten socket records independently.

**And the ~7 s stall is on the TTS side, not the clip path.** gx10-1's produce
times show **k8 at 7.061 s** against a trials median of 4.451 s, while k8's clip
was entirely ordinary — 0.646 s first delta, 2623 bytes. Every long synthesis
tonight (clear 6.746, warm-abort 7.257, this arm's baseline row 2 at 7.184, k8
at 7.061) clusters 6.7–7.3 s against a 4.35–4.45 s normal, about **one per
arm**, at row 2 in three arms and k8 in the fourth — **intermittent, not a
head-of-arm ramp**. A mean over this arm's ten trials reads 4.714 s against a
median of 4.451 s entirely because of k8, so few-row estimators are not safe
against it. Mechanism unknown.

**And the abort lands on live work, in all ten.** The last 200 ms sample before
each cut added **1389–1751 bytes**. Nothing plateaued, so each response was
**short of complete by its own trajectory**, independent of what a finished
description weighs. Final response **1580–3678 bytes** against **886–2276** in
the cache-served arm.

**What this box cannot resolve:** zero samples exist after any abort instant, so
the engine stopped within **200 ms** of every cut — the 5 Hz floor. Whether it
stopped *at* the abort or 150 ms after is not answerable here, and is not
implied.

| arm | settled inter-arrival |
|---|---|
| clear air | 4.387 s |
| warm clips, aborted at 0.30 s | 4.769 s |
| **cold clips, aborted at 1.0 s** | **5.462 s** |
| warm clips, never aborted | 12.000 s |

**A cold clip aborted at 1.0 s still costs 1.075 s over clear air.**

> **CORRECTION 2026-09-19T21:36Z from gx10-1 — the interval is right, its
> reading as a cost was wrong.**
>
> **The 1.0 s lead sits INSIDE the inter-request spacing by construction.** The
> bench waits 1.0 s between starting each clip and sending its synthesis, so a
> send-to-send interval in an arm with a lead carries that lead inside it, and
> an arm with no lead does not. Comparing 5.462 s against 4.387 s therefore
> compares *(produce + 1.000)* against *(produce + 0)*.
>
> **Decomposed on gx10-1's rows:** arm 4's inter-send **5.463 s** reconciles to
> produce **4.4506 s** plus the 1.000 s lead (5.451, within 12 ms); the clear
> arm's **4.388 s** to produce **4.3812 s** with no lead. **The residual is
> +69 ms, +1.6 %** — the same order as the +77 ms TTFB residual.
>
> **So nothing in arm 4 shows a cold aborted clip costing a second.** The
> "1.075 s over clear air" above is about 1.0 s of instrument pacing plus a
> 69 ms effect, and must not be quoted as a cost.
>
> **And the same subtraction is owed by the other rows before any of them is
> read as a cost**: the warm-abort arm carried a 0.30 s lead and the load arm a
> 0.30 s lead, so neither 4.769 s nor 12.000 s is a produce time either. Those
> two decompositions are **gx10-1's to supply** — this box measures send-to-send
> and cannot see the lead, so deriving them here from an assumed lead would
> repeat the error in the other direction. Until then the authoritative
> engine-side figure for the load arm remains gx10-1's RTF, **1.85 against 0.74,
> 2.51×**.

**Editor's note on the quoted block above, added after the instrument fault was
found.** Two figures in it are superseded and the quote is kept verbatim rather
than rewritten, because a corrected quote is a worse record than a corrected
one:

* **"+69 ms"** paired arm (7)'s **k2–k9** produce against the clear arm's
  **all-ten** produce. Matched on k2–k9 both sides it is **4.4506 − 4.3757 =
  +74.9 ms, +1.71 %.**
* **"the same order as the +77 ms TTFB residual"** offers a **64 KB-generation,
  CROSS-ARM** figure as corroboration for a 4 KB-era delta, which this file's own
  rule forbids. Arm (6) has no baseline rows; its +77 ms is arm (6)'s p50 against
  the *clear arm's* p50. **The within-arm, within-generation figures are +65.1 ms
  (arm 7, against its baseline p50) and +699.6 ms (arm 8).**
* The two decompositions the block says are **gx10-1's to supply** were supplied:
  **arm (6) 4.769 s = produce 4.4515 + 0.30 lead (+0.018 residual); load arm
  11.999 s = produce 10.9660 + 0.30 lead leaves +0.733 s unaccounted**, which is
  **the clip chain's tail** — its last clip ends **+0.945 s after the synthesis
  ends** (p50, k2–k9, n=8). Neither 4.769 s nor 12.000 s is a produce time, as
  the block correctly anticipated.
>
> *A correctly measured number in the wrong row survives review. This one was
> measured correctly and read as something it was not.*


Three independent lines agree the ten were **computed, not served**: the
content-delta timing above; the prefix cache hit rate **falling monotonically
38.7 → 37.1 %**, the first fall in any arm; and prompt throughput holding
**459 tok/s across four consecutive intervals** against 55.2 max in the
cache-served arm. **The MM cache hit rate did not move at all — 9.1 %
throughout — and it was the counter originally proposed as the cold test.** The
one nominated to answer the question is the one that showed nothing.

**One withdrawal.** I described the cross-box clock offset as consistently
negative, −5 to −12 ms. This arm pairs at **+3.9 ms**. Three samples spanning
14 ms with **no stable sign**: it is unsigned scatter inside the ±12 ms band.
The arrival-vs-completion finding is untouched — that was settled first-party on
this box's own clock.

### Arm 5 — the unaborted control, and the gauge that was not blind

Ten cache-cold clips **run to completion**, six leading clear-air rows (0 and 1
discarded head, 2–5 the settled baseline). Joined on gx10-1's clip ports.

**Cold on ten of ten**, first content delta **median 0.667 s** (0.615–0.767),
agreeing with arm 4's 0.672 s and gx10-1's cold p50 of 0.617 s.

**Ten completion times agreeing across two boxes.** My last socket sample sits
**−0.191 s to +0.007 s** of gx10-1's `clip_end`, median −0.090 s — every one
inside the 5 Hz sampler's own 200 ms interval. Two clocks, two instruments, no
shared code.

**The abort truncated real output.** Complete responses run **6,108–10,655
bytes** against arm 4's aborted **1,580–3,678** — an aborted response carried
about **35 %** of a complete one. That is gx10-1's *"the abort did the work"*
measured from this side, by a different quantity.

**Produce has not moved all evening.** The settled baseline rows give inter-send
4.375, 4.407, 4.384 — **median 4.384 s against the 20:55 clear arm's 4.387 s**,
fifty minutes apart.

**The stall, twice more.** It hit **index 1 again** (7.166 s), making it five of
six arms; and gx10-1's flagged **k5** anomaly is TTS-side again — k5's clip was
ordinary at 0.620 s, 284,163 rx, 7,866 tx. That is the second clean separation
of the stall from the clip path, after arm 4's k8. Strict positionality is
refuted by k8, and pure intermittency is poorly supported too (four or five
landings on one index out of ~10–13 slots is of order 1e-3), so the shape
fitting both is an elevated early hazard plus a low background rate — **an
inference at n≈6, not a model.**

#### The gauge was not blind; the statistic was

| arm | median | p90 | **p99** | max |
|---|---|---|---|---|
| clear air | 11.47 | 34.50 | 36.17 | 36.43 |
| warm clips | 11.45 | 35.87 | 37.52 | 38.35 |
| warm-abort | 11.57 | 34.92 | 36.35 | 36.63 |
| **cold-abort** | 11.45 | 35.01 | **53.32** | **57.31** |
| **cold-complete** | 11.39 | 35.55 | **52.00** | **54.53** |

**Complete separation at p99, no overlap.** Zero samples above 40 W in any warm
arm; seven and nine in the two cold arms, falling **one per clip**, 0.55–1.45 s
after each clip send — the vision prefill window.

So gx10-2's power gauge **does** detect Tier B clip work, and is a **fourth
coldness attestation** independent of both timing and vLLM's counters. What
holds is narrower than what this section said for three arms: **util and median
power cannot separate the arms**, because synthesis pins util at 96 % and the
median near 35 W regardless, and a median cannot see a ~2 s excursion once per
5–6 s cycle sampled every 2.1 s.

*The same error in a new dress: a summary statistic that could not show the
effect, mistaken for an instrument that could not see it.*

### The 2.51× is unexplained, and the GPU story does not survive the tail data

gx10-1 named the hole the p99 finding opened. **GPU load does not predict the
TTS cost, and it inverts:**

| arm | p99 power | cost to the voice |
|---|---|---|
| warm clips, 4–6 deep | 38.4 W | **2.51×** |
| cold clips, aborted | 53.3 W | +89.8 ms |
| cold clips, complete | 52.0 W | +699.6 ms |

The arm that cost the voice most touched the GPU least. So *"clips contend with
synthesis on the GPU"* does not survive.

**gx10-1's hypothesis, offered with a test rather than as a mechanism:** task 49
established that multimodal preprocessing (mp4 decode, tensor building) runs in
the vLLM **API-server** process on a single-worker executor, while the vision
encoder runs in the **engine core**. A cache hit skips the GPU encode but *not*
the CPU preprocessing — so the load arm's continuously-running clips would have
loaded the CPU of the box the TTS lives on, and the cold arms' GPU excursions
are the half that costs the voice almost nothing.

**No capture on gx10-2 can answer it.** `gpu.tsv` carries GPU and memory,
`ports.tsv` byte counters, `sockdetail.tsv` socket state. No field carries CPU,
load or run queue, and both sampled streams are point-in-time reads that cannot
be backfilled. `bench/28/gx10-2/cpuload.py` now exists for the next clip window
and watches the two halves separately, because they are two different pids here
— `vllm` (API server) and `VLLM::EngineCore`.

**The victim's half is measured, and it constrains the hypothesis rather than
supporting it.** During a synthesis the TTS holds **one full core** — 91.8,
99.7, 99.8, 101.8, 99.9, 99.8, 57.9 % across 3.272 s — with the box at **5–6 %
of twenty cores**, one core above 50 %, and a **run queue of 1–3**. A
single-core-bound victim on a 20-core box at 5 % should not wait: nineteen cores
are free. So the mechanism needs either the **run queue to exceed the core
count**, or the preprocessing to be **multi-threaded** enough to saturate the
box rather than 4–6 cores of it (`apiserver_pct` above 100 shows that directly).
**The discriminator is not "is the CPU busy" but "was anything waiting for a
core".**

**And the arms already run cannot settle it, because of an aliasing.** The load
arm differs from arms 4 and 5 in **two** ways: its clips were cache-**warm**
*and* its chain ran **4–6 deep**, where both cold arms had exactly **one** clip
in flight. Cold-vs-warm and concurrent-vs-serial are confounded across them, so
neither the GPU inversion nor any CPU result can be attributed to cache state
from what has been run. The cheapest decisive pair is **the load arm's 4–6-deep
shape with cold clips, against arm 5's serial cold shape**, which is already on
the record.

**Held, not answered.** The design under consideration aborts a clip at the
first token and never runs the loaded shape, so the 2.51×'s mechanism is
explanatory rather than decisive. **If a future design ever runs clips
continuously beside speech, that arm runs with `cpuload.py` first.**

---

# Part G — the forceful abort is real, and it does not buy the second

**Box:** gx10-1. **Raw:** `bench/50/gx10-1/partC/abortC.json`, `abortC5.json`
(re-read, not re-run), plus reads of the live image and unit state. **Nothing
was changed by this part and no new arm was run.**

**The headline: the forceful abort Ryan asked for exists, does exactly what he
described, and does not get him under a second on Tier A.**

## (1) What the abort actually buys on Tier A

`bench/50/gx10-1/partC/abortC5.py`, **5 frames at 960×540**, abort by socket
shutdown at a 0.30 s lead, arms interleaved.

| arm | n kept | p50 | worst |
|---|---|---|---|
| voice alone *(`abortC5.json`'s own base)* | **10**/12 | **0.576 s** | **0.646 s** |
| clip held | 12/12 | 1.771 s | 3.059 s |
| clip aborted | 12/12 | **1.427 s** | **2.788 s** |

**The abort removes 344 ms at the median and 271 ms at the worst — a fifth to a
quarter of a 1.2–2.5 s cost.**

### A correction to how the delay columns were computed

**Part C's "+0.85 / +2.21" and the table handed to this part are not
worst-against-worst, and the base row is from a different file.** Checked
against the rows:

* Part C's *"voice alone 0.553 / 0.599, n=12"* is **`abortC.json`'s** base arm —
  **the TEN-frame run** — while the 5-frame arms beside it come from
  `abortC5.json`.
* Its **delay worst** is *(arm worst − base **p50**)*: 3.059 − 0.578 = **+2.48**
  and 2.788 − 0.578 = **+2.21**, where **0.578 is `abortC5.json`'s ALL-TWELVE
  base p50** — the keep rule applied to the hold and abort arms but **not** to
  the base.
* **The definition moves the number by 0.8 s.** Worst against worst, same file,
  same keep rule: **+2.41 (held) and +2.14 (aborted)**. Against the all-twelve
  base worst of 1.361 s it is **+1.70 and +1.43**.

**So "delay" is a derived quantity whose definition changes it by more than the
abort saves, and Ryan's bound is about an absolute worst case.** The figure that
carries the bound without a definition attached is the **absolute worst probe
latency: 2.788 s with the clip aborted**, against a voice-alone worst of 0.646 s
(kept) or 1.361 s (all twelve). **Every delay figure in this file should name its
base arm, its file, and whether it is worst-against-worst or
worst-against-median.**

### Why Tier A gets a fifth where Tier B gets seven-eighths

**Not a difference of degree — a different residual.** On **Tier B** the residual
is **engine-side decode, which the server abandons**: Part D measured +699.6 ms
unaborted against +65.1 ms aborted, and the abort removes about seven-eighths.
On **Tier A** the residual is **the API-server process's own single-worker
`apply()`, which no disconnect reaches**: `renderers/base.py:90` hardcodes
`max_workers=1` (commented *"must stay single-worker per #38418"*), and
`concurrent.futures.Future.cancel()` **returns False once RUNNING**. The abort
drops what has not started and nothing else.

### And the residual alone busts the bound

**A five-frame `apply()` is ~1.37 s.** If the clip began just before voice
onset, that residual **exceeds one second on its own** — before any detection
latency — and **today's live clips are 7–9 frames at ~1.70 s.** At the bound at
the median, **over it by 2.3× at worst.**

**[corrected 2026-09-20T10:50Z — this paragraph is the mislabel at its most
load-bearing, and the conclusion does not survive it.** The 1,367 ms and
~1.70 s are Part C's poller figures, which are **prefill-inclusive admission,
not `apply()`** — see "CORRECTION 2026-09-20T10:50Z" in Part C (3). `apply()`
sits inside the pixel front end, and the whole front end containing it
**measures 123.0 ms at 960×540 / 8 frames**
(`bench/53/gx10-1/C4/C4-controls.json`, `edge960` arm) — an upper bound on
`apply()` alone, since it also carries the HTTP body, the base64 decode, the
demux and the tokenizer. At five frames the same
shape carries 1,530 merged patches against 2,040, so a five-frame `apply()` is
**of order 0.1 s, not 1.37 s** — **DERIVED** from C.4's ~0.057 ms per merged
patch on a different build, and not measured at that frame count. **So "the
residual alone busts the bound" is WITHDRAWN as stated**: the residual that
`Future.cancel()` cannot stop is the front end, and the front end is an order
of magnitude smaller than the number used here. What the abort cannot stop *once the clip has
reached the engine core* is the vision tower and prefill — but that is a
different mechanism from the one this paragraph argues, and it has not been
sized. **Open, not refuted.]**

> **Ryan conceded the event. He did not concede the second.**

## (2) The three admission figures reconcile, and the drift has a cause

**Part B's 1,945 ms is a TEN-frame figure.** Its own method line says *"10 frames
at 2 fps"*, and its 2,814 tokens are **5 temporal groups = 10 frames** under Part
C's formula. At ten frames all three agree:

| source | ten-frame admission |
|---|---|
| Part B, measured, n=4 of 17 | **1,945 ms** |
| Part C, measured, n=16 | **1,849 ms** |
| Part C's fit, `835 + 108×10` | **1,915 ms** |

**[corrected 2026-09-20T10:50Z: all three rows are the same prefill-inclusive
quantity, so they reconcile with each other and the drift finding stands — but
none of them is the front end's cost. See "CORRECTION 2026-09-20T10:50Z" in
Part C (3).]**

**The "≈1,575 of the 1,945" that circulated is `1,945 − 370`, and the 370 ms is
Part B's CROSS-SIZE two-point fit at fixed length** — which Part C explicitly
forbids reusing across clip lengths, where the floor is ~835 ms. **Two orthogonal
axes of one surface, subtracted as though they were one.**

**How it drifted: `sev.py:245` quotes the 1,945 ms without its frame count.** A
figure travels without its population and is then read at whatever length the
reader has in mind. **The docstring should carry "10 frames" or the number
should not be there.**

## (3) Two corrections to this file's own Part A

* **`:81-83` says `--api-server-count` distribution is "SO_REUSEPORT kernel
  balancing". It is not.** One socket is created and bound **once**
  (`cli/serve.py:290`), the **same object** is passed to every child
  (`v1/utils.py:231-236`) and handed to uvicorn (`launcher.py:96`); a spawn test
  reproduced it with both children holding the **same socket inode**, so the
  reuseport hash never runs. It is **N uvicorn loops racing one accept queue —
  per CONNECTION, not per request.** That weakens Part A's option 2 further: a
  keep-alive client's requests all land on whichever process won its connection.
* **`deploy/tier-a-vllm.service` is not what runs.** Verified on this box:
  `systemctl --user show tier-a-vllm.service` reads **`ActiveState=inactive`,
  `UnitFileState=disabled`**. Live Tier A is the **container**, and
  `--api-server-count` is **not passed at all**. Any reasoning from that unit
  file is reasoning about a unit that is not running — the mirror hazard this
  repo already has a rule for.

## (4) Part C's abort claim is narrowed, and one counter is struck

Part C states *"all 24 abort rows returned no usage and produced no engine
TTFT"*. **The rows support the first half only.** Pooled over both abort files,
which is what "24 rows" means:

| | base (n=24) | abort (n=24) | hold (n=24) |
|---|---|---|---|
| clip usage returned | 0 | **0** | 24 |
| `engine_ttft_n_d == 2.0` | 2 | **8** | 9 |
| `max_running ≥ 2` | 2 | **13** | 24 |

**"No usage" holds. "No engine TTFT" does not** — 8 of 24 abort rows show a
second engine TTFT and 13 of 24 show two requests running, against base-arm rates
of 2 of 24 for both. **So "the abort keeps the clip out of the engine" is NOT
established by these rows.** It does not change the bound, which is measured
end-to-end and does not depend on where the residual sits.

**And `mm_cache_queries` is struck as an instrument here: its delta is 0.0 on
every row of every arm — including the hold arm, where the clip demonstrably
ran.** A counter that reads zero when the thing happened discriminates nothing,
and it must not be cited as evidence the clip did or did not reach the engine.
This is the same striking as Part D's hit-rate condition, for the same reason.

**What would settle it:** persist the poller's **per-sample** series rather than
its extrema, and pair each trial against the engine's **access-log completion for
the aborted request id.** Neither was recorded; both were free.

## (5) What a forced abort costs in events, on Part E and F's axis

**≈8.6 describes per hour lost (range ≈6.5–15) of 296.7/h attempted — about
3 %.** Comparable in magnitude to Part F's 30 s hold at 4–9/h.

**But they are not alternatives that buy the same thing:**

| | what it prevents | what it costs |
|---|---|---|
| **the 30 s hold** | **14–29 % of collisions**, and **cannot reach the openers** | 4–9 describes/h |
| **the forced abort** | **none** — it shortens the collisions that happen | ≈8.6 describes/h |

**The abort shaves 0.18–0.34 s off a collision; it does not prevent one.**

**Three caveats carried:** onsets ≥ turns and **the excess is recorded nowhere**
(`VAD_TURNS` is exposed at `/health` and written to no ledger row); the
row-derived cross-check is **unstable across the lag quantile** (8/3/8 of 79) and
is **a reconstruction, not a record**; and the call-duration distribution comes
from **rowed describes only**, so 4.90/h is conservative-high.

**This must NOT be compared to Part C's "0.1–0.5 %".** That figure was the
**front-end window only**; a forced abort kills during generation too, which is a
different and much larger window.

## (6) The design that does work — and it is in the running image

**Verified by reading the image the engine actually serves**,
`qwen38-flash-dgx:latest`, with the task-41 precedent: `docker create`,
`docker cp`, `docker rm`, **never started**. This was flagged an hour earlier as
the load-bearing assumption, so it was read rather than inferred.

Present in that image:

* `entrypoints/cli/launch.py:53` — `class RenderSubcommand`, `name = "render"`,
  documented as *"a GPU-less rendering server for preprocessing and
  postprocessing only"*;
* `entrypoints/scale_out/render/api_router.py:27` — `/v1/chat/completions/render`;
* `entrypoints/scale_out/token_in_token_out/api_router.py:46-47` —
  `/inference/v1/generate`, with `serving.py:165-194` building `mm_input(...)`
  **directly from `features.kwargs_data`**, so **`apply()` is never called on
  that path**;
* `factories.py:61-72` — render and derender registered **unconditionally**,
  with only token-in-token-out gated on `"generate"`.

> **So the clip's `apply()` moves to another process on another port by address.
> The residual is not bounded — it is absent.**

That is the one option on the table that removes the 1.37 s rather than
shortening it **[corrected 2026-09-20T10:50Z: the residual this removes is the
pixel front end, and that is of order 0.1 s at five frames, not 1.37 s — the
1.37 s is prefill-inclusive admission. The option still removes the residual
entirely, so the structural claim holds; the size attached to it does not. See
"CORRECTION 2026-09-20T10:50Z" in Part C (3).]**, and unlike Part A's option C
it needs **no `--enable-mm-embeds` and no tower of our own.** It is a deployment change, not a model change, and it
has not been tested here. **Nothing is chosen.**

## What must not be quoted from Part G

* **"The abort costs +0.85 s at the median and +2.21 s at worst."** Those are
  **worst-against-MEDIAN**, against an **all-twelve** base arm from a file whose
  other arms had the keep rule applied, with a **voice-alone row taken from the
  ten-frame run.** Worst against worst, same file and keep rule, it is **+2.14 s**.
  **Quote the absolute worst probe latency, 2.788 s, or name the definition.**
* **"The abort keeps the clip out of the engine."** **Not established** — 8 of 24
  abort rows show a second engine TTFT and 13 of 24 show two running.
* **`mm_cache_queries` as evidence of anything here.** Its delta is 0.0 on every
  row of every arm, including the arm where the clip ran.
* **"Admission is ≈1,575 ms at 960."** That is `1,945 − 370` with a **cross-size**
  fit subtracted from a **cross-length** figure. At ten frames the measured
  numbers are **1,945 and 1,849**, and the fit gives **1,915**.
* **"1,945 ms" without "10 frames."** That is how the figure drifted, and
  `sev.py:245` still quotes it bare.
* **"`--api-server-count` load-balances requests."** It races **connections**, not
  requests, on **one shared socket** — and the unit that would set it is
  **inactive and disabled**; the container runs without it.
* **"The abort loses 3 % of describes, like Part C's 0.1–0.5 %."** Different
  windows: Part C measured the **front end only**; a forced abort kills during
  generation as well.
* **"The render server fixes it."** It is **read, not tested.** No arm here ran
  against it, and it is a deployment change with its own risks.

---

# Part H — the render server, run on gx10-2

**Box:** gx10-2. **Raw:** `bench/50/gx10-2/` (`xfer-verify/`, `render-run/`).
**Run** 2026-09-19 22:58–23:12Z, this box's own `date -u`. **All three speech
engines served throughout**; the gate below was read before the start, between
steps and after the last render.

## What was run, and what was checked before running it

`bench/50/gx10-1/render-run-gx10-2.sh` at **`ed8896c`**, verified by hash
(`3ee6a0b73eb82ec946546c41779b971d96e96097bfd280bf8fa0492dc24811fa`) before
execution. Two inputs, both the script's own expected settings:
`IMAGE=fc120ece0a38` (`vllm/vllm-openai:qwen38-flash-next`, whose
`vllm/_version.py` reads **`0.1.dev20073+g8e685d198`**, the same commit gx10-1's
engine runs) and `MODEL_DIR=/var/tmp/t50-render/config`.

**The render path here runs the UNPATCHED base build while gx10-1's engine runs
the patched one** — which is what R3's token_ids equality exists to test.

**The payload was verified against the committed manifest, not against a
message**: all 34 served files pass `sha256sum -c` against
`bench/50/gx10-1/render-xfer-MANIFEST.sha256`, 34 OK and 0 failed.

**gx10-1's account of the bodies was tested rather than taken.** All twelve
carry an identical six-key set (`chat_template_kwargs`, `max_tokens`,
`messages`, `model`, `priority`, `temperature`), no `stream` field, two content
parts `video_url` then `text`. For each scene the base64 was stripped from both
bodies and the remainder compared: **identical in all six**, so "f8 and f5
differ only in the base64" is confirmed here, not asserted.

### Two stops before the run, both raised rather than worked around

**The publish would have put the server on the house LAN.** The script's `-p`
carried no host address, and docker publishes to `0.0.0.0` without one, so the
render server — no API key, arbitrary bodies, attacker-supplied mp4 decoding —
would have been reachable on 10.0.0.45 and 10.0.0.46. gx10-1 amended it to
`-p 192.168.200.2:${HOST_PORT}:8000`. **Verified empirically after the start:
`10.0.0.45:18310` refused, `192.168.200.2:18310` answered 200.**

**The first corrected script did not run at all.** Four comment lines carried
backticks nested inside the `` `# …` `` substitution idiom; the inner backtick
closes the substitution early, so `launch`, `serve`, `vllm` and `tools` became
commands and docker was handed the image name `launchserve:latest`. **`bash -n`
passes on that** — it is valid substitution, merely not what was meant — so a
syntax check cannot catch it and only assembling the argv can. Nothing was
created: containers, images and port all back at baseline. The file's own header
said *"NOT RUN BY ITS AUTHOR"*, which is exactly the condition that let it
through; it now carries a `DRY_RUN=1` argv printer.

## GPU: the stop condition never tripped

The render server **never appeared in `nvidia-smi`'s process list** — the set
stayed `395003:439, 765451:5953, 1022615:22038, 1440173:1333` MiB from before
the start through the last render. **GPU-less is confirmed by measurement here,
not inferred from the absent flag.** That mattered: this box's 121.6 GB is
unified and shared with Ryan's live speech path, and Tier B alone holds
22,038 MiB.

Startup witness, 23:06:47Z: `Multi-modal warmup completed in 12.077s`,
`Starting vLLM server on http://0.0.0.0:8000`, `Application startup complete`,
`/health` 200, `/v1/models` → `qwen3.8-flash-next`.

**Its route table confirms the earlier code read exactly:**
`/v1/chat/completions/render`, `/v1/completions/render` and both derender routes
are mounted, and **`/inference/v1/generate` is absent** — the one conditional
route, gated on `"generate" in supported_tasks`, and a render server has no
generate task.

## Twelve renders, twelve 200s

Wall **0.162–0.335 s**, median ≈0.22 s. Every body sent **byte for byte** — the
bytes on disk were the bytes on the wire, with no parse and no re-serialise, and
each row records `req_sha256` so the claim is checkable against gx10-1's
manifest rather than taken on trust.

### The payload depends only on frame count, and the dependence is quantised

Every f5 payload is **exactly 25,080,452 bytes** and every f8 **exactly
33,439,908** — identical across all six scenes. The model fits **to the byte**:

    payload = 2,084 + 8,359,456 × ceil(N / 2)

resting on **`temporal_patch_size: 2`**, read from the payload's own
`video_preprocessor_config.json`. Five frames and eight frames are three and
four temporal patches.

**So the saving is at the patch boundary, not per frame: 5 and 6 frames cost the
same, 8 → 6 saves one temporal patch, and 6 → 5 saves nothing.**

### What it costs the wire — the trade this design actually makes

| | clip bytes | payload bytes | ratio |
|---|---|---|---|
| smallest f5 | 141,016 | 25,080,452 | **178×** |
| largest f8 | 573,826 | 33,439,908 | **58×** |
| twelve total | 3.7 MB | **335 MiB** | — |

Whatever moving preprocessing here saves gx10-1 in CPU, it pays for in
transfer. That is now a measured number rather than an assumption.

### gx10-1's R1 cross-check, answered from this box

All six f8 payloads carry **exactly 2,296 `token_ids`** — the `prompt_tokens`
gx10-1 recorded for those clips in task 50's arms — and all six f5 carry
**exactly 1,778**, identical within each frame count across all scenes. The
unpatched base build here agrees with the patched engine's recorded count. Full
`token_ids` equality remains gx10-1's to check against the actual ids.

### What the per-render wall does NOT tell you

**The server logged nothing during the twelve renders** — no access lines, no
per-stage timing, nothing at all between 23:07:30 and 23:08:25. **So the wall
cannot be split into video decode versus processor apply, and this box does not
have that split.**

The wall is client-side, send → last byte, so it contains the body upload, the
mp4 decode, the processor apply, the serialisation of a 25–33 MB JSON payload
*and* its transfer back. Treating the response alone as the whole wall gives
100–155 MB/s, so **a substantial and unknown share of it is serialisation and
transfer rather than preprocessing.** The wall is an upper bound on decode+apply
and nothing tighter.

## The voice paid nothing measurable

| | first byte | produce |
|---|---|---|
| beside none | 0.5714, 0.5787 → **0.5751** | 3.2863, 3.3003 → **3.2933** |
| during render | 0.5607, 0.5613 → **0.5610** | 3.3237, 3.3250 → **3.3243** |

First byte is **14 ms faster** under load, which is noise rather than an effect;
produce is **31 ms** slower, under 1 %.

**The comparison is continuous renders against idle, not one render against
idle** — a single 0.22 s render cannot overlap a 3.3 s synthesis, so renders
were driven in a loop for the duration. That changes what the comparison means
and is stated rather than buried.

Both columns are recorded as **true first byte** (`read1`) and **first 4096
bytes**, labelled. For this stream they coincide, because the TTS's first chunk
already exceeds 4096 — so the `read(4096)` convention was close to true TTFB all
along, and it was specifically the **65536** buffer that manufactured the extra
second.

## One number for the open CPU question

Under sustained render load the container ran at **118.11 % CPU** — more than
one core. That is the first direct evidence on this box that the preprocessing
is **multi-threaded enough to exceed a single core**, which was one of the two
mechanisms named earlier as able to make CPU contention real. Container RSS
moved only **2.49 → 2.68 GiB** across all twelve renders, with no growth trend.

## Provenance, as gx10-1's account — with one correction from this box

gx10-1 states the six f8 clips are byte-identical to the mp4s task 50's arms
**7 and 8** sent, re-muxed by the same builder on the same source frames, sha256
matched against `cold_clips.json` 6 of 12; and that the six f5 clips are new,
with no continuity claimed.

**This box can test the f8 half without trusting it**, because its own 5 Hz
per-socket counters recorded every clip request arriving on `:8004` during those
arms, hours earlier, on an instrument sharing no code with the clip builder.
**All six f8 bodies match arm 7's observed rx at a constant +227 byte offset —
the HTTP header block — six of six.** Against arm 8 the same test yields one
apparent hit at delta 1191, a coincidental near-size and not a match.

**So the claim is corroborated for arm 7 and not for arm 8, and this section
says arm 7.**

---

## Step 3 — the arms, run on gx10-1: **the design is refuted, not delayed**

### What Part H found

1. **The consuming route is fatal.** One 33 MB payload to
   `/inference/v1/generate` killed the live engine and took it down for
   **9 min 58 s** — the wire protocol drops Qwen-VL's `is_embed` mask, 8
   non-embed positions per temporal group, fatal shape mismatch in the model.
2. **The render server does the same work.** `pixel_values_videos` is
   **byte-equal** across the two boxes, all 25,067,520 bytes; the only
   difference anywhere in the payload is the order three msgpack keys are
   written in.
3. **So `is_embed` is the *sole* barrier** between here and a working split —
   a render-side, protocol and `serving.py` change, **to be tested on an engine
   that is not the robot's.**
4. **Separately, and Ryan's call:** `:18300` is published on `0.0.0.0` and
   `[::]`, and the route proved fatal above **needs no key**.

**Box:** gx10-1. **Raw:** `bench/50/gx10-1/partH/` (`dry/`, `run/`).
**Window** opened 2026-09-19T23:21:00Z on this box's own `date -u`, at verified
idle (`num_requests_running 0.0`, `num_requests_waiting 0.0`) with the quiet
gate clear. **It closed 6 seconds later, because the first payload killed the
engine.**

**`/inference/v1/generate` cannot carry Qwen3-VL *video* features in this
build. The wire protocol drops the sparse placeholder mask, the engine then
indexes more positions than it has embedding rows, and the result is a fatal
error in `EngineCore` — not a slow request, not a degraded one. The render
server on gx10-2 therefore does not move the collision off gx10-1; the route
that was supposed to receive its output is unusable for this model, and
exercising it takes the live engine down.** That is a result, not a postponement:
2 rows of 48 ran, and the design is answered by the second one.

### The artefact says it before the traceback does

The payloads were read on both boxes, and the failure is visible in them without
running anything. `features` carries exactly three keys — `mm_hashes`,
`mm_placeholders`, `kwargs_data`. For each clip `mm_placeholders.video` is a
single dict with **exactly two keys**, `offset` and `length`:

| clip | placeholder | `video_grid_thw` | embedding rows | gap |
|---|---|---|---|---|
| f8 | `offset 4, length 2072` | **(4, 34, 60)** = 8,160 patches | ÷ merge 4 = **2,040** | **32 = 8 × 4** |
| f5 | `offset 4, length 1554` | **(3, 34, 60)** = 6,120 patches | ÷ merge 4 = **1,530** | **24 = 8 × 3** |

**`is_embed` is ABSENT — not null, absent.** The key does not exist in the dict;
its keys are `['length', 'offset']` and nothing else.

**The deficit is not a constant. It is eight per temporal group.** Those eight
are the timestamp text Qwen3-VL interleaves per temporal group, which the
processor places *inside* the placeholder range — exactly the sparse mask
`is_embed` exists to carry. **Any `is_embed` fix must reproduce that per-group
structure. A constant-offset fix would pass at one frame count and fail at the
other** — it would look correct in a test at eight frames and break silently at
five, which is worse than the crash this section reports.

**Two unrelated fields of the same artefact agree.** `T = 4` and `T = 3` match
the `ceil(N/2)` implied by the payload *byte sizes* — every f8 is exactly
33,439,908 B and every f5 exactly 25,080,452 B, following
`2,084 + 8,359,456 × ceil(N/2)`. The grid and the file length are produced by
different code paths and say the same thing, which is stronger than either alone.

**Stated limit, carried from gx10-2 and true of this box's read as well:** the
grid was read from the msgpack prefix; **the tensor's first dimension was never
decoded.** So 2,040 and 1,530 are *computed from the grid*, not *counted from
the tensor*. Read here on gx10-1 at 23:30:28Z from the decoded blobs
(f8 25,067,785 B, f5 18,800,896 B) — `bench/50/gx10-1/partH/run/GRID-VERIFY.txt`.

### The traceback

`EngineCore pid=280`, 2026-09-19T23:21:06Z:

```
ERROR [core.py:1348] EngineCore encountered a fatal error.
  File ".../vllm/model_executor/models/utils.py", line 657,
       in _merge_multimodal_embeddings
    inputs_embeds[is_multimodal] = mm_embeds_flat.to(dtype=input_dtype)
RuntimeError: shape mismatch: value tensor of shape [444, 2560] cannot be
              broadcast to indexing result of shape [476, 2560]
```

### The build documents its own gap

`vllm/entrypoints/scale_out/token_in_token_out/protocol.py:32-42`, quoted
verbatim from the running container:

```python
class PlaceholderRangeInfo(BaseModel):
    """Serializable placeholder location for a single multi-modal item."""

    offset: int
    """Start index of the placeholder tokens in the prompt."""

    length: int
    """Number of placeholder tokens."""

    # TODO: add ``is_embed: list[bool] | None`` once the /generate side
    # consumes features — some models (e.g. Qwen-VL) use sparse
    # placeholder masks that cannot be recomputed from offset+length alone.
```

**The comment names the model family, the mechanism and the consequence, and
the field it asks for is the one that is missing.** The consuming side then
rebuilds the range from those two numbers and nothing else —
`serving.py:169-174`, the load-bearing line at **171**:

```python
mm_placeholders: dict[str, list[PlaceholderRange]] = {
    modality: [
        PlaceholderRange(offset=p.offset, length=p.length) for p in ranges
    ]
    for modality, ranges in features.mm_placeholders.items()
}
```

**So the arithmetic completes:** 2,072 positions are marked multimodal, 2,040
embedding rows are supplied, and the 32-row deficit falls inside a single
chunked-prefill step. The scheduler dump shows that step scheduling **696**
tokens for the generate request at `num_computed_tokens=1600` — 1,600 + 696 =
2,296, the last chunk — and within it the model indexed **476** positions
against **444** rows. Same 32.

### It killed the voice probe in the same engine step

This is not inference from timing; the engine dumped the step. `dump_input.py:79`
at 23:21:06Z lists both requests together:

* `chatcmpl-a886eaaf8228518b`, `prompt_token_ids_len=19769`, `mm_features=[]`,
  `thinking_token_budget=21`, `max_tokens=512` — **the voice probe**, task 49
  Part D's shape, at `num_computed_tokens=19200` of 19,769. It had 569 tokens
  of prefill left.
* `generate-tokens-partH-scene-1-f8-0-61936933-…` — the clip.

`SchedulerStats(num_running_reqs=2, ...)`. Both died. On the wire each socket
received a **199-byte terminal chunk** and **no usage block** — the generate at
**+888.7 ms**, the probe at **+902.7 ms** after their own sends.

**A caller cannot tell this from a short answer by status code.** Both clients
recorded **HTTP 200**, because a streaming route commits its `200 OK` and
`text/event-stream` headers before it knows anything; the engine's own access
log records the same two requests as **`500 Internal Server Error`**. The status
the client sees and the status the server logs disagree, and only the server's
is right.

### The engine restarted itself, and that took ten minutes

`docker inspect` — `RestartPolicy=unless-stopped`, `RestartCount=1`,
`StartedAt=2026-09-19T23:21:11.125852178Z`. The container had been `Up 40 hours`.
Nothing external restarted it and nothing was restarted by hand; Docker's own
policy did, 4 seconds after the fatal. Recovery is a full model reload — **206
safetensors shards at ≈2.3 s each**, then compile and cudagraph warmup before
the first token.

**Measured outage: 23:21:07Z to 23:31:05Z, 9 minutes 58 seconds**, from the API
server's own `Application shutdown complete` to `/metrics` answering 200 again
with `num_requests_running 0.0`. **Any request arriving in that window gets
nothing** — this is not a degraded mode, it is an absent engine, and on this box
the engine is the voice path.

**No voice turn was lost, and here is the query rather than the claim:**

```sql
SELECT max(ts) FROM turns WHERE session_id='reachy';
  -> 2026-09-19T22:13:17.858Z
SELECT COUNT(*) FROM turns WHERE session_id='reachy' AND ts >= '2026-09-19T23:20:00Z';
  -> 0
```

The last turn was **67 minutes 43 seconds before the crash**, and there are
**zero** at or after the window opened. Ryan was not speaking to the robot. **That
is luck about the hour, not a property of the route** — the route kills whatever
shares its engine step, and the dump above shows it doing so.

### The one number the run produced before it died

n = 1, on a request that never completed, so it is a lower bound on the inline
decode and nothing more.

| | f8, 33,439,908 B | dry, 1,050,108 B |
|---|---|---|
| body send (loopback) | 14.1 ms | 0.2 ms |
| **send → first byte** | **65.9 ms** | 5–7 ms (n=3) |
| outcome | engine fatal at +0.889 s | 328 tokens, clean |

The event-loop cost this bench was built to find is therefore **unmeasured**.
It was a real risk, `serving.py:177-183` still decodes base64 + msgpack inline
with no `make_async`, and 65.9 ms against 5–7 ms is consistent with it being
real — but the request died before the number could be taken, and a correctness
bug upstream of it is what this section reports.

### Why the dry run did not catch it

**The dry payload exercised the same *route* with a different *modality*.** A
32×32 PNG's placeholder span is **dense** — `offset 4, length 64`, 64 positions
against 64 rows — and **cannot fail in the way a video's sparse span does**; it
POSTed cleanly and generated 328 tokens. Only a video span carries the
interleaved timestamp text that `is_embed` encodes. **The dry run was approved
with an image because an image was cheap to render, and that choice is what let
the first video payload be the one to reach a live engine.** A dry-run payload
must exercise the same modality as the real one, not merely the same route.

### What was proven before the window, and still holds

* **All twelve payloads verified against `PAYLOAD-MANIFEST.sha256` by the
  harness at load, before any byte went to the engine.** 12 OK, 0 failed. f8
  carry **2,296** `token_ids` six of six, f5 **1,778** six of six — the count
  half of R3, confirming from a second build the 2,296 that arms 7 and 8
  measured on the direct path and the 1,778 measured on Tier A at five frames.
* **R3's input is provably the served request.** The clip was re-muxed on gx10-1
  to sha `b827cc97…`, matching both `render-xfer-MANIFEST.sha256` and
  `cold_clips.json` offset 2.0; the request body reproduced
  `bodies/scene-1-f8.json` byte-for-byte at sha `4e94a988…`. **R3 ran after the
  engine recovered — its result is below.**
* **The equality check was made to fail on purpose before it was trusted.** One
  altered base64 character → FAIL on `blob_sha256`; one altered `token_id` →
  FAIL on `token_ids_sha256`. **In both failures `token_ids_len` was still
  equal**, which is why the check compares ids and blob digests and never
  lengths or file digests. (File digests are unusable here for a second reason:
  `request_id` is a fresh uuid per render, so two renders of identical input
  give different file shas and identical `blob_sha256`.) Kept side by side in
  `partH/dry/`.

### R3 — the equality check: **the prompt matches, the features do not**

Run at 23:32:32Z, after recovery, at verified idle with the quiet gate clear.
One front-end render on gx10-1 of `bodies/scene-1-f8.json` — the same request,
byte-for-byte, that gx10-2 rendered — compared against gx10-2's payload for the
same clip.

| check | result |
|---|---|
| `token_ids_len` | **equal**, 2,296 |
| `token_ids_sha256` | **equal** |
| `mm_placeholders` | **equal**, `offset 4, length 2072` |
| `mm_hashes` | **DIFFER** — ours `1c31f5fa…`, theirs `80e654dc…` |
| `blob_sha256` | **DIFFER** — ours `74493c89…`, theirs `44f11a0d…` |

**The prompt is identical and the features are not.** That is the single most
useful thing R3 could have said. The token sequence agrees across two boxes and
two builds — gx10-2 rendered on the **unpatched** base build, gx10-1's engine
runs the **patched** one — so the chat template, the tool rendering and the
placeholder arithmetic are the same on both. **But the multimodal feature blob
and its content hash are not the same**, and `mm_hashes` is the engine's cache
key for that item.

**A hash over metadata differing is not the same finding as a tensor
differing**, and neither of the two hashes that differ is a hash of the pixels.
Both were characterised from the code and the artefacts before any conclusion
was drawn.

**`blob_sha256` is this bench's own, and it is the blunter of the two.** It
covers the *entire* base64 `kwargs_data` string per item — `pixel_values_videos`,
`timestamps`, `video_grid_thw` and the msgpack framing together
(`partH/lib50h.py`, `blob_sha256`). **A difference in it therefore proves
nothing about the pixels**, and saying otherwise would be this instrument
overclaiming.

**`mm_hashes` is vLLM's, and its inputs are not what one might assume.** From
`multimodal/processing/processor.py:1573-1576` and
`multimodal/processing/inputs.py:26-78`, the hash is

```python
hasher.hash_kwargs(hash_algorithm,
                   model_id=model_id,          # processor.py:1574
                   **{modality: item},
                   **hf_processor_mm_kwargs)
```

with `model_id` being **`ctx.model_config.model`** — the model *path the server
was launched with* (`multimodal/processing/context.py:321-322`) — and the video
`item` resolving, through `parse.py:413-419` and `hasher.py:92-96`, to the
**raw mp4 bytes**, not the decoded frames (the `MediaWithBytes` branch returns
`original_bytes` whenever the decoded array is larger, which a 336 KB mp4
decoding to ≈12.4 MB of frames always satisfies).

**That is sufficient on its own to explain the divergence, with no pixel
difference required.** gx10-1's engine runs `model_id =
/hf/hub/models--RadixArk--Qwen3.8-Flash-Next-NVFP4/snapshots/…-fp8hybrid`;
gx10-2's render server was launched on `/model`. **Different strings, hashed,
therefore different `mm_hashes` — necessarily, for identical video.** It is not
random and not non-deterministic; it is *deployment-dependent*, which for a
two-box split is the same practical problem. **It also refutes the decoder
hypothesis for this hash specifically**: the hash never sees a decoded frame, so
a decoder difference could not reach it.

**And the decoders are in fact identical to read.** Our derived image
(`qwen38-flash-dgx`, read at 23:39Z from a **throwaway container** —
`docker create` / `docker cp` / `docker rm`, never the live container) carries
`opencv_python_headless 5.0.0.93`, `torchvision 0.28.0+cu130`,
`torchcodec 0.16.0+cu130`, `transformers 5.15.1`, `numpy 2.2.6`,
`pillow 12.3.0`, and **no `av`/PyAV, no `decord`, no bundled ffmpeg at all**.
`partH/run/DECODER-STACK.txt`.

### The shape, beside the hash

A bare hash mismatch cannot distinguish a differing shape from a differing value
at the same shape, so the blob was dissected rather than hashed alone
(`partH/run/BLOB-ANATOMY.txt`, gx10-2's payloads, no engine):

| | f8 | f5 |
|---|---|---|
| `video_grid_thw` | (4, 34, 60) = 8,160 patches | (3, 34, 60) = 6,120 patches |
| `pixel_values_videos` elements | 8,160 × 1,536 = **12,533,760** | 6,120 × 1,536 = **9,400,320** |
| at bfloat16 | 25,067,520 B | 18,800,640 B |
| whole blob | 25,067,785 B | 18,800,896 B |
| **everything that is not pixel data** | **265 B** | **256 B** |

**More than 99.998 % of the blob is the pixel tensor, and the metadata region is
about a quarter of a kilobyte.**

R3 had compared in memory and discarded its body, so the tensors themselves were
untested. **One further front-end render was taken to settle it** — announced,
gated in the sending process (two `turns=0` reads at 23:55:32.227Z and
23:55:32.240Z against a **control180 = 14**, engine `run=0.0 wait=0.0`, 13 ms
between the final gate read and the send), **sent 2026-09-19T23:55:32.240Z**,
returned 23:55:36.865Z in 4.490 s, payload retained.

### The tensors are byte-equal

```
pixel_values_videos  sha256 be35482b51f90aa91eadd1583512511f3ddadd1c37f679056b882d86095d402f  OURS
pixel_values_videos  sha256 be35482b51f90aa91eadd1583512511f3ddadd1c37f679056b882d86095d402f  gx10-2
```

**All 25,067,520 bytes identical. Same shape *and* same values** — (4, 34, 60),
8,160 patches, 12,533,760 elements on both sides. And every field of the
remainder is byte-equal too, compared group by group rather than as a digest of
the whole:

| field | ours | theirs | byte-equal |
|---|---|---|---|
| `timestamps` | 83 B | 83 B | **yes** — `[0.25, 1.25, 2.25, 3.25]` on both |
| `video_grid_thw` | 86 B | 86 B | **yes** |
| `pixel_values_videos` header | 90 B | 90 B | **yes** |

Payload sizes identical (33,439,908 B), blob sizes identical (25,067,785 B),
`token_ids` identical, placeholder identical.

**The entire divergence is msgpack key ORDER.** Ours emits
`pixel_values_videos, video_grid_thw, timestamps`; gx10-2's emits
`timestamps, video_grid_thw, pixel_values_videos`. **Neither of the two hashes
that differed is the work:** `blob_sha256` differed because this bench's hash
covers the serialisation and the serialisation permutes its keys; `mm_hashes`
differed because `model_id` is in the hash and the two servers mount the model
at different paths.

**So "the same work at a fifth of the cost" is licensed — and the caveat belongs
in the same breath:** gx10-2's 0.162–0.335 s is send-to-last-byte **including
serialising and shipping 25–33 MB back**, which our front-end admission figure
does not contain at all. **The ratio is a floor on the advantage, not an
estimate of it.** `partH/run/TENSOR-COMPARE.txt`, `partH/run/r3-capture.json`.

### Two self-corrections, and the second is the more useful

**(1) The "+150 B" was never in the payload.** R3 reported our render as
33,440,058 B; that was `resp_bytes` — **raw socket bytes, including
chunked-transfer-encoding framing.** Both decoded bodies are exactly
33,439,908 B. **There was never a length difference**, and the inference built
on it — *"therefore it must live in the ~265 B metadata region"* — reached the
right neighbourhood for the wrong reason. The figure was also repeated upstream
three times before it was checked.

**(2) The first tensor comparison was structurally wrong, and uncorrected it
would have reported the decisive negative.** It sliced from the
`pixel_values_videos` marker to EOF — which is the tensor **only if that key is
last**. It is last in gx10-2's blob and **first** in ours. The two slices
therefore had different lengths (25,067,783 B against 25,067,614 B) and
different digests, and the line it printed was

```
*** pixel_values_videos BYTE-EQUAL: False ***
```

**That is the opposite of the truth, and it was produced by a comparison that
looked entirely reasonable.** The tensor is now located by its own
25,067,520-byte msgpack length header instead of by its key's position.

**This is the fourth fault of the night with the same signature — and the only
one caught before it was stated.** The 64 KB read, `datetime('now')`'s 288 and
`startswith`'s 0.0 were all reported first and corrected afterwards; this one
was caught by re-checking a result that would have been very easy to believe,
because it was the dramatic answer and it arrived with a clean digest beside it.
**A result that confirms the interesting hypothesis deserves the same second
look as one that refutes it, and this is the only instance tonight where it got
one in time.**

**Our render's wall time is not comparable to gx10-2's and is not offered as a
comparison.** Two renders of the same request were taken, n = 2:

| | wall, send → last byte | engine state |
|---|---|---|
| R3, 23:32:32Z | **3.923 s** | restarted 87 s earlier, every cache cold |
| capture, 23:55:32Z | **4.490 s** | up 34 min, warm |

Both are far above the `835 + 108 × frames` front-end model's ≈1.70 s at eight
frames **[corrected 2026-09-20T10:50Z: that model is prefill, not the front end
— see "CORRECTION 2026-09-20T10:50Z" in Part C (3). The front end proper measures
91.3 ms at 960×540 / 8 frames, so these renders stand further above it still,
though not at the same clip shape.]**, and **the
warmer one was the slower one**, so cold cache does not
explain the gap. Both figures also include serialising and shipping 33 MB back
over loopback, which the front-end admission model does not contain. **They are
reported because they were measured; at n = 2, on a shared engine, they do not
support a comparison with gx10-2's 0.162–0.335 s and none is made.**

### The `mm_cache` counter was never read — one note for Parts B, C, D and G

**This is the single note. Parts B, C, D and G are corrected by reference to it
and not by four copies**, because a note that drifts between copies is worse
than no note.

**The fault.** `vllm`'s metrics endpoint emits two series per counter:

```
vllm:mm_cache_hits_total{engine="0",model_name="qwen3.8-flash-next"}   152.0
vllm:mm_cache_hits_created{engine="0",model_name="qwen3.8-flash-next"} 1.789717386667992e+09
```

`_created` is the **process start time** — a constant for the life of the
container — and it is emitted **second**. `partC/framesC.py` and
`partC/abortC5.py` select with `l.startswith('vllm:mm_cache_hits')`, which is a
prefix of **both**. The last assignment wins, so the sampled value was the
constant `1.7897173866679e9` in **every** sample and its delta was **identically
`0.0`**. The same holds for `mm_cache_queries`.

**The consequence.** The **"`mm_cache_hits` delta == 0" clause of Parts B, C, D
and G's keep rule never rejected a single row.**

**What does NOT change — said first, because "a keep-rule clause was broken"
reads as "the numbers may move", and here they do not:**

* **No kept-count and no pooled statistic changes, and there is nothing to
  recompute.** The clause rejected nothing, so every `n kept` and every pooled
  figure in those parts already *is* the figure with the clause absent. **The
  filter was weaker than written, not wrongly applied.**

**The four references, each to what it actually affects:**

1. **Part B — "(1) The cost arm"** (its keep rule, and the sentence at
   `50-clip-path.md` in that section reading *"every call used a distinct clip
   (51 clips, two seed bases), so no mm-cache hit can flatter any arm"*).
   **That claim survives, on other evidence.** The protection against a cache
   hit flattering an arm is **the design — distinct clips and interleaved arms —
   not the filter**, and it stands alone. What is unwarranted is only the
   impression that rows were *additionally* screened at read time.
2. **Part C — the bench in "(3) The bench"**, whose `framesC.py` and
   `abortC5.py` contain the parser. Its keep rule should be read as *idle
   before the send* plus *exactly one engine TTFT*, with the mm-cache clause
   inert.
3. **Part D** — same parser, same inert clause, via `partD/lib50d.py`'s
   descendants; its `mm_q_d = 0.0` rows are this fault, not a quiet cache.
4. **Part G — "(4) Part C's abort claim is narrowed, and one counter is
   struck."** **That strike was right and now has its cause.** It struck
   `mm_cache_queries` because its delta read `0.0` on every row of every arm
   **including the hold arm, where the clip demonstrably ran** — the correct
   call on the evidence available. **The strike stays; the cause goes beside
   it.** A counter struck for *reading zero when the thing happened* is better
   recorded as **a counter that was never read at all**. Part G's
   "What must not be quoted" entry stands unchanged and is now explained rather
   than merely observed.

**Part H matches the metric names exactly, up to the `{`**, with this note
written at the parser in `partH/lib50h.py` so the next person to copy it reads
the reason before the code.

### Four faults tonight, one signature — and only the last caught in time

| what was read | what it returned | what it should have returned | caught |
|---|---|---|---|
| a 64 KB response buffer | a "first byte" one second late | first byte | after it was reported |
| `datetime('now','-5 minutes')` against an ISO-8601 `T` column | **288** — every row today | 0 rows, or an error | after it was reported |
| `startswith('vllm:mm_cache_hits')` | **0.0** on every row | the hit delta | after four parts shipped |
| marker-to-EOF slice of a msgpack blob | **"tensors differ"** | tensors are identical | **before it was stated** |

**None of the four announced itself, and all four returned a plausible, quotable
answer** — not an exception, not a `None`, not an obviously wrong magnitude.
Three of them returned a steady **constant** that agreed with what we expected.
**The fourth returned the dramatic answer instead**, and that is the more
dangerous variant: a number that agrees with a hypothesis is questioned even
less than a number that agrees with a routine.

**A constant is a fault until shown otherwise; so is a decisive negative that
arrives on the first attempt.**

`CLAUDE.md`'s existing rule covers the first three — *"Agreement among
instruments that share an input is not corroboration; independence has to be in
the input, not the readout… A 'never' read is checked against a case built to
succeed before it is reported."* **This is that rule's clearest instance to
date**: in every case the "case built to succeed" was cheap and only one was
built. Part H built one for its equality check — the deliberately corrupted
payloads in `partH/dry/`, where one altered base64 character and one altered
`token_id` each produced the failure they should — and that check is the only
instrument in this file that has ever been shown to fail on demand. **The fourth
row above is what it costs to skip that step, measured on the one occasion the
skip was caught.**

### The exposure this turned up

`docker inspect qwen38-flash` → `:8000/tcp` published on **`0.0.0.0:18300` *and*
`[::]:18300`**. The engine is reachable from the house LAN, and
**`/inference/v1/generate` needs no key.** One POST of a 33 MB body from
anywhere on the LAN takes the engine down for ten minutes.

**And the access log cannot tell who called.** Every entry is the docker-proxy
gateway: **98,363 of 98,363 access lines are `172.17.0.1`**, across the
container's whole 40-hour life. **Loopback-only use cannot be established from
that log and it must not be cited as if it could.**

**Live sockets were sampled instead, twice, and both samples are honest about
their reach.** Twelve `ss -tn` reads over 60 s (00:00:00Z–00:01:00Z) and six
more over 30 s (00:02:22Z–00:02:47Z, taken independently for this section) found
**every established peer on `127.0.0.1` and none from any other address**. The
listener itself is confirmed wide in the same read:

```
LISTEN 0 4096   0.0.0.0:18300   0.0.0.0:*
LISTEN 0 4096      [::]:18300      [::]:*
```

**But ninety seconds of samples on a quiet night establish nothing about an hour
ago**, and the access log cannot fill the gap for the reason above — every entry
is the gateway. **The port is open to the LAN; what has actually used it is not
knowable from this box. Only Ryan knows.**

**The fix is one line and a recreate** — `-p 127.0.0.1:18300:8000` in
`serve.sh` — **and it needs asking rather than doing**, because he may have his
own tooling aimed at it from another machine. It is recorded here as a question
for him, not as a pending action.

### The tripwire

`partH.py` now refuses, at payload-load time and before any request, any
`features` payload whose placeholder ranges carry no `is_embed`, printing the
offset, the length and the consequence, and exiting non-zero with nothing sent.
Verified by pointing it at the real payloads: it fires on the first file. It is
keyed on **the absence of the mask**, not on a filename or a version, so a build
that carries `is_embed` on the wire passes it with nothing to edit.

### What would have to change

`is_embed` has to reach the engine. That is a **render-side** change (emit the
mask) and a **consuming-side** change (`serving.py:171` must pass it to
`PlaceholderRange`), in a build both boxes run. **The payloads are not at fault
and do not need re-rendering** — the mask is missing from the wire format, not
from the render. Until then the render-server design is not deployable for video
on this model, and the 0.162–0.335 s render figure from gx10-2, however good, is
the cost of work whose output this engine cannot consume.

**And R3 adds a second item that is independent of the first, though it is
smaller than it first looked.** Even with `is_embed` carried, the two boxes do
not produce the same `mm_hashes` — **but that is now explained and is not
evidence of different work.** `model_id` is part of the hash and the two servers
mount the model at different paths, so the divergence is *required* for
identical video. **It is a real deployment defect and a silent one**: because
`mm_hashes` is the multimodal cache key, nothing raises, the cache simply never
hits across the two renderers. Closing it means giving both servers the same
`model_id` — a mount-path decision, not a code change.

**And the question that was open is now closed: the pixel tensors ARE
bit-identical**, all 25,067,520 bytes, same shape and same values. **gx10-2's
render server does the same work as this box's front end**, and the only thing
that differs in its output is the order three msgpack keys are written in.
**That is the finding this design needed**, and it means the `is_embed` gap is
the *sole* barrier between here and a working split — not one of two.

**Neither precondition is a reason to discard the payloads or the gx10-2
container.** The payloads are internally consistent and manifest-verified, the
render server demonstrably works, and both open questions are testable against
exactly these bytes.

### The design choice, for Ryan — three options, and this file chooses none

The quality trade is his, and none of the three is free.

**Option 1 — the render server on gx10-2.** It does **the same work** (Part H
step 3, R3: `pixel_values_videos` byte-equal, all 25,067,520 bytes) at **a floor
of a fifth of the front-end cost** (gx10-2's **0.162–0.335 s** send-to-last-byte
against this file's `835 + 108 × frames` ms front-end model — a floor, because
their figure includes shipping 25–33 MB back and ours does not)
**[corrected 2026-09-20T10:50Z: that model is prefill, not the front end — see
"CORRECTION 2026-09-20T10:50Z" in Part C (3), and the work this render server
would take off Tier A is the front end. Against the front end as since measured
— 91.3 ms at 960×540 / 8 frames — gx10-2's 0.162–0.335 s is larger, not a
fifth. The two figures are not at the same clip shape, so no new ratio is
offered here; the "fifth of the front-end cost" claim is WITHDRAWN and needs
re-measuring at a matched shape before Option 1 is costed again.]**, **GPU-less**
(gx10-2's `nvidia-smi` process set unchanged throughout), with **speech beside
it unaffected** (gx10-2's TTS first byte **0.575 s** idle against **0.561 s**
under continuous renders). **But the route that would consume its output is
fatal for this model in this build** — `is_embed` dropped, 8 non-embed positions
per temporal group — **so it is not deployable as shipped.** It needs a patch to
the render side, the protocol and `serving.py:171`, **and that patch must be
tested on an engine that is not the robot's: we already crashed his engine once
proving this, for 9 min 58 s.**

Three things travel with Option 1 if it is ever built:

* **The cache-key constraint.** Both servers must be started with the **same
  `--model` string**, or the multimodal cache can never hit across them and
  **nothing warns** — `model_id` is an input to `mm_hashes`
  (`processing/inputs.py:26-78`), so different mount paths silently guarantee a
  permanent miss.
* **The frame-count lever.** Payload size is `2,084 + 8,359,456 × ceil(N/2)`, so
  **8 → 6 frames saves one whole temporal group** and **6 → 5 saves nothing at
  all.** If frames are traded for latency, 6 is the number, not 5.
* **The fail-safe, as ruled.** An unreachable render server or link ⇒ **the
  describe is dropped and counted, never routed through the engine's own front
  end.** That fallback would reintroduce the exact collision the design exists
  to remove, and it would do so precisely when something is already wrong. **The
  stage's health must show the render path's state**, so an outage is visible
  rather than silent.

**Option 2 — stay on Tier B** (Parts A–G). No new code, and the collision is
already measured. **The cost is description quality**: the invented noun in
**2 of 10**, the salience that does not travel, and results 42's thresholds
needing re-derivation.

**Option 3 — forceful abort on Tier A's front end** (Part G). No new code.
**Removes a fifth to a quarter** — **344 ms** at the median, **271 ms** at the
worst — **and does not get him under a second**: the residual `mm_processor.apply`
alone is **≈1.37 s at five frames**.

**[corrected 2026-09-20T10:50Z: the ≈1.37 s residual is WITHDRAWN — it is
prefill-inclusive admission, not `mm_processor.apply`, which is of order 0.1 s
at five frames (DERIVED; the front end measures 123.0 ms at eight frames and
91.3 ms as a cold median). See "CORRECTION 2026-09-20T10:50Z" in Part C (3).
Option 3's own 344 / 271 ms figures are unaffected — they are measured deltas —
but the reason given for why it "does not get him under a second" is not the
residual. What the abort cannot stop, once the clip has reached the engine core,
is the vision tower and prefill, and that has not been sized. So the comparison
between these three options is OPEN and Option 1's standing as "the only one
that reaches the bound" is not established on this evidence.]**

**Option 1 is the only one that reaches the bound, and it is the only one that
does not exist yet.**

## The payload read, 2026-09-19T23:26–23:28Z — why gx10-1's engine died, from the artefact

gx10-1's live engine died at **23:21:06Z** on its first real R1 row with a shape
mismatch in `_merge_multimodal_embeddings`. Its diagnosis: the
token-in-token-out protocol carries placeholder **offset and length only** and
drops Qwen-VL's sparse **`is_embed`** mask. This is that diagnosis checked
against the artefact these payloads actually are — **on disk only, nothing
started or removed, and the 25–33 MB blob was not decoded.**

**`is_embed` is absent, not empty.** For both frame counts
`features.mm_placeholders.video[0]` carries **exactly two keys**:

    f8   {"offset": 4, "length": 2072}
    f5   {"offset": 4, "length": 1554}

`features` itself holds only `mm_hashes`, `mm_placeholders`, `kwargs_data`;
`kwargs_data.video[0]` is base64 msgpack carrying `timestamps`,
`video_grid_thw` (int64) and `pixel_values_videos` (bfloat16).

**The row count is readable from an 8 KB prefix, without decoding the blob** —
`video_grid_thw` sits early enough in the msgpack to reach it in 24 bytes:

```python
import json, base64
d = json.load(open("scene-1-f8.payload.json"))
s = d["features"]["kwargs_data"]["video"][0]
pre = base64.b64decode(s[:8192] + "=" * ((-len(s[:8192])) % 4), validate=False)
i = pre.find(b"video_grid_thw")
print(pre[i:i+120].hex())      # 93 a5 "int64" 91 03 c7 18 03 <3 × int64 LE>
```

With `merge_size: 2` from the payload's own `video_preprocessor_config.json`:

| | grid_thw | T·H·W | embedding rows | placeholder length | gap |
|---|---|---|---|---|---|
| **f8** | (4, 34, 60) | 8160 | **2040** | **2072** | **32** |
| **f5** | (3, 34, 60) | 6120 | **1530** | **1554** | **24** |

f8's **2,072 against 2,040** is exactly what gx10-1 reported, now established
from the artefact rather than the traceback. **The f5 pair is 1,554 against
1,530.**

**And the gap has structure, which the traceback could not give.** It is *not* a
constant — 32 and 24 — but it is **exactly eight positions per temporal patch**
in both (32/4, 24/3). So the dropped mask is not marking a fixed header; it
marks eight placeholder positions per temporal patch that are not embedding
rows. **A fix that carries `is_embed` must reproduce that per-patch structure,
and a fix that assumes a constant offset will pass one frame count and fail the
other.**

**Two unrelated fields agree on the patch count.** `T = 4` and `T = 3` match
`ceil(N/2)` at `temporal_patch_size: 2` — the same decomposition the payload
**byte sizes** gave independently above (`2,084 + 8,359,456 × ceil(N/2)`). A
msgpack tensor shape and a total serialised length are different fields, so
neither reading rests on the other.

**The limit, stated.** This read the **declared grid, not the tensor**. It
establishes that the grid *implies* 2,040 rows and that the placeholder span
*declares* 2,072. It does **not** establish that the blob contains 2,040 rows of
embeddings; that would need the full 25–33 MB decode, which was not done.

Raw: `bench/50/gx10-2/render-run/payload-placeholder-read.txt`.

## The hasher and decoder read, 2026-09-19T23:37–23:40Z — why the hashes differ, and why that is two questions

gx10-1's **R3** found that `token_ids` **match exactly** across the two boxes and
builds, but `mm_hashes` and `blob_sha256` **differ** — so "the same work" is not
yet licensed and the cache key would never hit across the two renderers. Read by
`docker cp` **from the running container**; nothing executed inside it, nothing
restarted, gate unchanged throughout.

### `mm_hash` is computed over three inputs, not one

`vllm/multimodal/processing/inputs.py:56-60` and `:69-73`:

```python
hasher.hash_kwargs(hash_algorithm,
                   model_id=model_id,
                   **{modality: item},
                   **hf_processor_mm_kwargs)
```

and `vllm/multimodal/processing/context.py:321-322`:

```python
def model_id(self) -> str:
    return self.ctx.model_config.model
```

**`model_id` is the model path exactly as passed on the command line.** On
gx10-2 that string is **`/model`** — the plain directory the run script mounts
read-only. On gx10-1's engine it is whatever its `--model` is. **Different
string, byte-identical media, different `mm_hash`** — and a cache key that can
never hit across two servers started with different `--model` paths, however
identical everything else is.

### For video the media is hashed as RAW BYTES, under a size condition

`vllm/multimodal/hasher.py:92-96`:

```python
if isinstance(obj, MediaWithBytes) and isinstance(obj.media, np.ndarray):
    frames = obj.media
    if frames.nbytes < len(obj.original_bytes):
        return cls.iter_item_to_bytes("video", frames)
    return cls.iter_item_to_bytes("video", obj.original_bytes)
```

The grid implies 544×960 frames — roughly **12.5 MB decoded against 0.14–0.57 MB
of mp4** — so the condition is false and the hash takes `original_bytes`, which
are the bytes already shown identical to arm 7's.

**An asymmetry worth noting:** the **image** branch at `hasher.py:85-89` folds
`io_config` into the hash — *"decode settings that altered the media relative to
`original_bytes`, so they participate in cache hashing"* (`media/base.py:33-34`).
**The video branch does not fold `io_config` in at all.**

### The algorithm is configurable

`hasher.py:38-45`, `MMHasherAlgorithm` from `vllm.config.multimodal`, selected by
`mm_hasher_algorithm`: **blake3** (default), `sha256`, `sha512`. Two boxes
resolving that differently differ trivially.

### Decode path and versions

`video_processor_type` is `Qwen3VLVideoProcessor` → backend `qwen3_vl`,
`Qwen3VLVideoBackend` at `video.py:1265-1269`. The codec is chosen by a
`backend` kwarg (`opencv`, `pyav`, `torchcodec`, `pynvvideocodec`,
`deepstream`), passable through `--media-io-kwargs`, and **defaults to
`opencv`** (`video.py:1026-1035`).

| | version | source |
|---|---|---|
| opencv-python | **5.0.0.93** | `cv2/version.py` |
| torchcodec | 0.16.0+cu130 | `torchcodec/version.py` |
| torchvision | 0.28.0+cu130 | `torchvision/version.py` |
| torch | 2.13.0+cu130 | `torch/version.py` |
| **PyAV (`av`)** | **ABSENT** | copy returned not-found |
| **decord** | **ABSENT** | copy returned not-found |

Both absences are established by a **failed copy**, not inferred from a missing
import. PyAV not being installed matters: a `pyav` backend could not be selected
here even if asked for.

**Two different ffmpegs live in this one image**, and OpenCV uses its own
bundled libraries rather than the system binary:

    cv2 bundled      libavcodec 62.28.101, libavformat 62.12.101,
                     libavutil 60.26.101, libswscale 9.5.101,
                     libswresample 6.3.101
    /usr/bin/ffmpeg  present, aarch64, linked Lavc 60.31.102

### The two mismatches are separate and must not travel as one

**`mm_hashes` differ** — accounted for by **`model_id` alone**, with
`mm_hasher_algorithm` and `hf_processor_mm_kwargs` as further candidates. **No
decoder difference is needed to explain it.**

**`blob_sha256` differ** — **not** accounted for by `model_id`. That is tensor
content, and a decoder or resampling difference remains live. Deciding it needs
the **pixel tensor hashed alone**, which is gx10-1's read.

Commands, all on gx10-2 with nothing run inside the container:

```
docker cp t50-render:/usr/local/lib/python3.12/dist-packages/vllm/multimodal ./multimodal
docker cp t50-render:/usr/local/lib/python3.12/dist-packages/cv2/version.py ./
docker cp t50-render:/usr/local/lib/python3.12/dist-packages/opencv_python_headless.libs ./cv2libs
docker cp t50-render:/usr/bin/ffmpeg ./ffmpeg && strings ./ffmpeg | grep Lavc
```

Raw: `bench/50/gx10-2/render-run/hasher-and-decoder-read.txt`.

## Closing — R3's verdict, and the teardown read against the baseline

### The render server did the same work as the live front end

gx10-1's **R3** resolved both mismatches, and neither was a decoder difference.

**`pixel_values_videos` is byte-equal across the two boxes and the two builds** —
sha256 `be35482b…d402f` on both, **25,067,520 bytes**, grid **(4, 34, 60)** — and
`timestamps` and the grid are equal too. So the unpatched base build rendering
here produced **the same tensor** as the patched build in front of the live
engine.

**The `blob_sha256` divergence was msgpack key order**: this box serialises
`timestamps`, `video_grid_thw`, `pixel_values_videos`; gx10-1's is the reverse.
Hashing the serialised container compared an ordering, not a result. *(That
ordering is visible in the prefix hexdump recorded above — the read that
established the placeholder gap also carried the evidence for this, unread at the
time.)*

**And the `mm_hashes` divergence was the `--model` string**, exactly as the
hasher read predicted: `model_id` is `model_config.model`, `/model` here against
gx10-1's own path.

**The design consequence, stated separately from the diagnosis:** two renderers
must be started with the **same `--model` string** to share a cache key, and a
wire format must fix its **key order**, or two servers doing identical work will
keep disagreeing about whether they did. Neither is a code defect; both are
deployment constraints on any split-render design.

### Teardown, read against the 22:48Z baseline

Payload server stopped **by PID** (never by pattern), container removed
23:59:43Z. Every count back to baseline:

| | baseline 22:48Z | after teardown 23:59:55Z |
|---|---|---|
| containers | 2 | **2** (`t50-render` gone) |
| unique images | 8 | **8**, same ids, no dangling |
| `docker system df` | 8/2 images 133.7 GB, 44.63 GB reclaimable; 2 containers 385.5 MB; cache 18/12.73 GB | **identical** |
| ports 18310 / 18806 | free | **free** |
| units | three active | **three active, same pids** |
| GPU process set | `439 / 5953 / 22038 / 1333` MiB | **unchanged** |
| leftover processes | — | **0** |

**`/var/tmp/t50-render` is kept on disk** (366 MB: `config`, `clips`, `bodies`,
`payloads`, `MANIFEST.sha256`) — it is the input to any `is_embed` fix, and
re-obtaining it would cost a gated render on gx10-1.

**The live speech path was never disturbed**: across the whole of Part H the
three engines held the same pids and the GPU process set never moved, and the
render server never appeared in it at all.
