# Task 53: V — the clip as embeddings

---

# gx10-2

**Box:** gx10-2. **Raw:** `bench/53/gx10-2/`. Clocks are this box's `date -u`.

## B — the stage-3 number: what a large embeds body costs a concurrent voice turn

**Window 2026-09-20T09:01:19Z → 09:10:20Z**, one window, on Tier B
(vLLM **0.28.0**, Qwen3.5-4B, hidden **2560**) — **never the robot's engine**.
Keep rule committed **before** the window at `bench/53/gx10-2/B-keep-rule.txt`.

### THE NUMBER

| arm | body | probe worst | probe median | n | **added, worst against worst** |
|---|---|---|---|---|---|
| **R0** baseline, probe alone | — | **0.070 s** | 0.058 | 12 | — |
| **R1** f8 embeds size | **13.93 MB** | **0.143 s** | 0.062 | 36 | **+0.073 s** |
| **R2** P's f8 payload size | **33.44 MB** | **0.190 s** | 0.075 | 36 | **+0.120 s** |

**Ryan's bound is under 1.000 s added, worst case. At the f8 embeds size V uses
0.073 s of it — 7.3 %.** At 2.4× the body it uses 12.0 %. **V holds the bound at
8 frames, and does not need 6.**

The cost is **sub-linear in body size**: 2.4× the bytes buys 1.6× the added
latency, so the term that scales is not the one that dominates.

**R3 found no stall.** A true 20.0 Hz `GET /health` stream across each body —
82 and 83 pings, all 200 — shows **no inter-ping gap above 3× the median** (median
0.050 s, worst 0.058 s), and the pings that fell inside the POST's own parse
window returned in **0.9 ms**. *Its limit, stated: the parse window is only
27–54 ms and the ping period is 50 ms, so at most 1–2 pings land inside it. R3
rules out a stall of hundreds of milliseconds; it cannot rule out one shorter
than its own period.*

**The offsets do not rank the same way at the two sizes** — R1's worst is at
**+50 ms**, R2's at **+0 ms**. A single-offset run would have found neither: at
+20 ms it would have reported 0.079 and 0.119, understating R1 by 45 % and R2 by
37 %. This is why the brief asked for three.

### Every request in the window is accounted for

430 requests logged on `:8004` between 09:01:19Z and 09:10:00Z:
**165** `/health` (R3's pings), **141** chat completions at 200, **77** at 400,
**37** at 500 — all mine, across every arm including the failed ones — and
**10** from `192.168.200.1`, which is gx10-1's 60 s gist heartbeat and is
expected, not foreign. **Zero foreign requests**, so the keep rule's second
invalidation condition is satisfied rather than assumed.

Tier B through the window, sampled at 1 Hz (542 samples over 9.0 min): API
server CPU median **1.0 %**, max **23.0 %**; EngineCore median **4.0 %**, max
**24.0 %**. API-server RSS **2.34 → 4.62 GiB**, a **+2.28 GiB** excursion that is
the body being buffered and parsed; EngineCore's RSS moved **0.02 GiB**, so the
cost lands entirely on the front end — which is the process V exists to relieve.

### Four arms were invalid and are reported, not discarded

The keep rule says an invalid arm is re-run and **both** runs reported. All four
failed in ways that produced *plausible numbers*, which is why they are here.

| file | what it looked like | what was wrong |
|---|---|---|
| `R0-invalid-401.jsonl` | 12 clean rows | **all 401** — Tier B is keyed and the harness had no key |
| `R0-a-no-ttft.jsonl` | 12 × 200, good first-byte numbers | **the TTFT column was empty**: deltas carry `reasoning`, and the only `content` in the stream is an empty string in the first chunk |
| `R1-invalid-rawbytes.jsonl` | 36 probes, 36 posts, a tidy **+0.076 s** | **the body was base64'd zeros, not a tensor.** `image_embeds` runs `torch.load` on the decoded bytes; zeros fail the `weights_only` unpickler in ~38 ms, so the arm measured **the base64 decode alone** and stopped before the parse |
| `R3-*-invalid-0.8hz.jsonl` | 4 pings, no gaps | **not 20 Hz.** The stream probe ran a full 24-token completion (~1.2 s each), so it was an 0.8 Hz stream that could not have shown a gap shorter than 1.2 s |

**The raw-bytes run is the one worth dwelling on.** It returned 36/36 probes at
200, 36 consistent posts, and a worst-case delta of +0.076 s — within 3 ms of
the real answer. Nothing about the numbers said they were wrong. What said so
was the **speed**: 35 ms is not long enough to deserialise a 10.4 MB tensor, and
a figure that arrives too fast is the same shape of error as a counter that
returns to zero. With a real `torch.save`'d tensor the request gets past
`torch.load` and is rejected at 41 ms by `--limit-mm-per-prompt {"image":4}` —
a semantic check **downstream of the parse**, which is the "rejected after
parsing, still the measurement" case the brief describes.

### The RSS rise is NOT shown to be the multimodal processor cache

Read 2026-09-20T09:14Z from Tier B's own `/metrics`, names matched exactly
rather than guessed.

**This build emits no size gauge for the mm cache.** It emits exactly four
series — `vllm:mm_cache_queries_total`, `vllm:mm_cache_hits_total` and their
`_created` pairs — described as *"in terms of number of queried/cached items"*.
There is **no** bytes, usage, entries or size metric for it anywhere in the 619
lines; the only `*_usage_perc` is `vllm:kv_cache_usage_perc`, which is the KV
cache. **So the 2.3 GiB cannot be attributed to the mm cache from `/metrics`,
and this section does not attribute it.**

**And what the two series do say points away from the cache:**

    vllm:mm_cache_queries_total   101.0
    vllm:mm_cache_hits_total        0.0

**101 lookups, zero hits.** Every arm sent the *same* payload dozens of times,
and `mm_hash` folds in the media item, so a populated cache should have hit on
the second request of each arm. Zero hits across 101 queries is what you would
see if **nothing was ever stored** — consistent with the requests being rejected
at the `--limit-mm-per-prompt` check *before* the store, which is exactly where
B's posts died (400, downstream of the parse). **If nothing was stored, the
cache is not what is holding 2.3 GiB.** That is an inference from two counters,
labelled as one.

**What is measured:** API-server RSS was **4.64 GiB** at 09:14Z and again at
+5 s and +10 s — it has **plateaued, not fallen**, four minutes after the window
closed and against a window maximum of 4.62 GiB. A plateau that does not release
is as consistent with allocator retention (freed inside the process, not
returned to the OS) as with a populated cache, and `/metrics` cannot separate
them.

> **REFUTED OUTRIGHT 2026-09-20T09:20Z, by gx10-1's code read rather than my
> counters.** `processor.py:1601-1606` returns to `_apply_hf_processor` when
> passthrough data is non-empty — **which every embeds item has** — *before any
> hash or store*. So the mm cache is never consulted on this path at all, and
> B's +2.28 GiB is **not** the cache. My two counters (101 queries, 0 hits) were
> consistent with that and could not establish it; the code does.
>
> **Allocator retention is the better candidate, and the topology supports it.**
> Tier B runs the API server and the engine core as **two OS processes** —
> `2510327` (`vllm`) and `2510542` (`VLLM::EngineCore`), plus a resource-tracker
> helper — with **no `--api-server-count`** in its argv, the same shape gx10-1's
> engine has. The 1 Hz sampler put the entire rise in the **API server**
> (2.34 → 4.62 GiB) while the engine core moved **0.02 GiB**, which is where the
> body is received, base64-decoded and `torch.load`ed. A plateau in that process
> that does not release is what a freed-but-retained arena looks like.

**The bound still holds either way**, and it is the part gx10-1 needs: whatever
the 2.28 GiB is, `mm_processor_cache_gb` defaults to **4 GiB per API-server and
engine-core process** (`config/multimodal.py:152-158`, results 52 B.5), so the
ceiling on this term is 4 GiB in the API server — and `--mm-processor-cache-gb 0`
removes it, as Part H's render server ran it. **Tier B's flags were not changed
for this read.**

### What this number does not claim

It bounds V's stage-3 cost **on Tier B**: vLLM 0.28.0, Qwen3.5-4B, hidden 2560,
one API-server worker, on gx10-2. The robot's engine is a different model on a
different build on a different box. **This is not a measurement of it.**

> **B's number leads, above.** A2 is below it because A2
> gates C.2 and E and was run first; B.1's restart is an announced outage of a
> fallback engine and the gist stage, and was taken at 07:33:18.934Z, 116.3 s.

## A2 — which route returns a video's encoder output, in Tier B's own build

**Read 2026-09-20T07:21–07:24Z, read-only**, from Tier B's own
`/home/ryan/venvs/vllm/lib/python3.12/site-packages/vllm`, `__version__`
**`0.28.0`**. No engine, unit or container touched or started; nothing sent to
`:8004`; no image opened; no `docker exec`.

### The answer is "none exists"

**1. The pooling family exists and cannot mount for this model.**
`entrypoints/pooling/pooling/api_router.py:27-28` declares **`/pooling`**, and
`entrypoints/pooling/{embed,classify,scoring}/api_router.py` declare
`/v1/embeddings` and `/classify`. All are gated at
`entrypoints/pooling/factories.py:46` on
`model_config.get_pooling_task(supported_tasks)`.

`gpu_model_runner.py:3457-3465` derives `get_supported_tasks` **only from
`model_config.runner_type`** — `"generate"` takes the generation branch,
`"pooling"` the pooling one — and `:3450-3455` returns `[]` unless
`is_pooling_model(model)`.

**Re-derived, because it is the decisive step: `mm_encoder_only` does not change
`runner_type`.** `config/model.py` plumbs it only into `MultiModalConfig`
(`:385` InitVar, `:517` parameter, `:780` passed through), and
`config/multimodal.py:173` is its only definition. So
`Qwen3_5ForConditionalGeneration` — a generation model — still reports
`("generate",)` under `--mm-encoder-only`, and **the pooling routes never
mount.**

**2. `scale_out` is present in 0.28.0** with the same routes as the dev build
(`/v1/chat/completions/render`, `/v1/completions/render`, both derender routes,
`/inference/v1/generate`) — **but render returns preprocessed patches, not tower
output.** `scale_out/render/serving.py:142,198` build
`features=self._extract_mm_features(...)` and `:212-247` fills `kwargs_data`
from the processed mm kwargs. That is **P's payload** — the 25.08 MiB (f5) /
33.44 MiB (f8) measured in results 50 Part H — not the vision tower's result.

**3. There is no `video_embeds` content part in the grammar at all.**
`chat_utils.py:150-156` defines `image_embeds` only, `:416` lists it, `:767-774`
parses it. No video equivalent anywhere under `entrypoints/`.

### But the model already accepts embeds — the gap is the grammar, not the model

`qwen3_vl.py:2261-2284`:

```python
if video_input["type"] == "video_embeds":
    video_embeds = video_input["video_embeds"].type(self.visual.dtype)
else:
    video_embeds = self.visual(pixel_values_videos, grid_thw=grid_thw)
merge_size = self.visual.spatial_merge_size
sizes = (grid_thw.prod(-1) // merge_size // merge_size).tolist()
return video_embeds.split(sizes)
```

**The tower call is `self.visual(pixel_values_videos, grid_thw=grid_thw)`**, and
the output is **post-merger rows**, split by `T·H·W / merge_size²` — the same
arithmetic that gave **2,040 rows for f8 and 1,530 for f5** in results 50
Part H. dtype is `self.visual.dtype`, **BF16**.

**What the model requires as input**, `qwen2_5_vl.py:262+`,
`Qwen2_5_VLVideoEmbeddingInputs`:

| field | shape / meaning |
|---|---|
| `type` | `Literal["video_embeds"]` |
| `video_embeds` | `(nf, hs)` — *"hidden_size must match the hidden size of language model backbone"* |
| `video_grid_thw` | `(num_videos, 3)` as `(grid_t, grid_h, grid_w)` |
| `second_per_grid_ts` | the temporal interval per grid |
| `timestamps` | *"one per frame after merging; length equals the temporal dimension after merging"* |

**So grid and timestamps are never returned by anything — the caller must carry
them.** A tower route, had one existed, would have had to return them beside the
rows.

### What the smallest program around the model class would need

| | |
|---|---|
| **class** | `Qwen3_5ForConditionalGeneration` (`registry.py:592` → `qwen3_5.py:460`), inheriting `Qwen3VLForConditionalGeneration`; the tower is its `self.visual` |
| **call** | `self.visual(pixel_values_videos, grid_thw=grid_thw)`, then split by `grid_thw.prod(-1) // merge_size²` (`qwen3_vl.py:2282-2284`) |
| **inputs** | `pixel_values_videos` and `video_grid_thw` — **exactly what the existing render route already returns** |
| **output** | post-merger rows × hidden, BF16, plus the grid and timestamps the caller must carry |

**So the tower is only a vLLM process if something exposes that call over HTTP,
and nothing does today.** The standing alternative is ours: a small program that
loads the class under `mm_encoder_only` semantics and calls `self.visual`
directly, fed by the render route's own output.

### One size cross-check that lands on gx10-1's figure

Tier B's `config.json` gives `text_config.hidden_size` **2560** and
`vision_config.out_hidden_size` **2560**. So
**2,040 × 2,560 × 2 B = 10,444,800 B** raw → **base64 13,926,400 B = 13.93 MB**,
which **independently reproduces gx10-1's A.5 figure of 13.93 MB** for an f8
embeds part, from this box's own model config.

### A2 addendum — scoping the tower as a program of ours (read 07:30–07:31Z)

A2's "no route" means **Tier B's tower cannot be an encoder-only vLLM process**,
so C.2 needs a program of ours. What it would take, read only:

**The class and the call.** `self.visual` is
**`Qwen3_VisionTransformer`** (`qwen3_vl.py:1805`, defined at `:554`), and the
call is `self.visual(pixel_values_videos, grid_thw=grid_thw)` followed by the
split at `:2282-2284`. Output is **post-merger rows × 2560, BF16** — the path
`qwen3_vl.py:2267` expects.

**It can be instantiated standalone, and more cheaply than expected.** Its
constructor is

```python
def __init__(self, vision_config: Qwen3VLVisionConfig, norm_eps: float = 1e-6,
             quant_config: QuantizationConfig | None = None, prefix: str = "")
```

— a plain `nn.Module`. **No `VllmConfig`, no engine, no loader.** Build the
vision config from `config.json`, instantiate with `quant_config=None`, load the
`visual.*` weights, call it. The one wrinkle is its own
`hf_to_vllm_mapper` (`:555-561`), which stacks HF's separate `attn.q/k/v` into
`attn.qkv` — weights must be mapped on load, not copied verbatim.

> **CORRECTION 2026-09-20T09:20Z — the mapper is a no-op on both boxes.** gx10-1
> found Flash-Next's shard already in the stacked layout, and **Tier B's own
> index is too**: `0` keys matching `.attn.q.`, **48** matching `.attn.qkv.`
> (`qwen3_vl.py:1756` names that case). So there is no weight mapping to get
> right here, and the "wrinkle" above does not apply to either model. The
> mapper stays in the path and does nothing.

**The merger is inside the tower, not beside it.** Tier B's index puts
`model.visual.merger.{linear_fc1,linear_fc2,norm}` under `visual.*`, so loading
that subtree gets it. Its shapes settle the output width:
`linear_fc1 [4096,4096]` → `linear_fc2 [2560,4096]`, i.e. 4 merged patches of
1024 → 4096 → **2560, the LM hidden size**.

**Timestamps do not come from the tower at all.** They are built in
`get_video_repl` (`qwen3_vl.py:1608-1620`) from the decoded frame times, and the
embeds schema requires them as a separate field. So the program must carry the
processor's timestamps forward; nothing in the tower produces them.

**Inputs** are `pixel_values_videos` and `video_grid_thw` from the HF video
processor (`Qwen3VLVideoProcessor`), which therefore runs inside that program —
fine there, since the point of V is to move it off the engine.

**Tier B's visual weights, from its own index and the shard's header:**

| | |
|---|---|
| visual tensors | **297**, all **BF16** |
| their size | **667,028,480 B = 636.13 MiB** |
| shard holding them | `model.safetensors-00002-of-00002.safetensors`, **3.72 GiB** |
| non-visual riding along in that shard | 354 tensors, **3.10 GiB** |

(Flash-Next's tower, for contrast, is 333 tensors and 856.27 MiB in *its* shard
00001 — gx10-1's read.)

**The two routes, with the property that distinguishes them, and no
recommendation.** vLLM's `Qwen3_VisionTransformer` gives the *same kernels and
the same weight layout the engine itself uses*, so its output should match what
the `video_url` path produces internally — which is what C.3 compares.
transformers' `Qwen3VLVisionModel`
(`transformers/models/qwen3_vl/modeling_qwen3_vl.py:606`, transformers **2.4**
present in the same venv) is a `PreTrainedModel` loadable straight from the
visual subtree, with no weight mapping to get right — but it is a different
implementation, and whether it is numerically identical is exactly the thing
C.3 would be testing. **Which to build is not decided here.**

> **ONE PROGRAM SERVES BOTH BOXES, confirmed 2026-09-20T09:20Z.**
> `Qwen3_VisionTransformer` at `qwen3_vl.py:554-890` is **byte-identical**
> between Tier B's 0.28.0 and the dev build: the region sha256 of those lines in
> this venv is
> `2adbff52114dd55c6518f5ad5681a898f32aec098aa9ba8456f788abdc460536`, **equal to
> gx10-1's**. (The builds' one-hunk difference is at `:910`, outside the tower.)
>
> So **E's program is C.2's program** with a different shard and config, plus
> one call-site difference gx10-1 named: `norm_eps` is
> `config.text_config.rms_norm_eps` for Flash-Next (`model.py:873`) and
> top-level `getattr(config, "rms_norm_eps", 1e-6)` for Tier B
> (`qwen3_5.py:497`). `quant_config` is `None` for both — `visual.*` is on the
> exclude list in both configs, so every visual layer resolves to
> `UnquantizedLinearMethod` — and the post-tower split is not deepstack-guarded,
> so it runs on both.
