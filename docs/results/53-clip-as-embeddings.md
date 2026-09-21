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

---


## C.1 — the 0.28.0 patch pair, applied; and a shape error that kills the engine

**Patches** `deploy/tier-b-0.28.0-video-embeds-{chat-utils,qwen2-vl}.patch`,
committed at `84d0796` before being applied. Twelve hunks and one, the same
shape as gx10-1's dev-build pair: the content part reusing
`MediaConnector.fetch_image_embedding` (`media/connector.py:589-598` here)
rather than a twin in a third file, plus the `timestamps: "metadata"` line.
**Every site was located by content in 0.28.0, not by gx10-1's line numbers** —
drift up to **71 lines** (async parser `:1167` here against its `:1238`).

Applied to Tier B's venv 09:40:38Z after a clean `--dry-run` and a hashed backup
of both originals. **Announced outage 09:40:38.601 → 09:42:33.760Z, 115.2 s**,
argv unchanged from B.1's state.

### The grammar works. The path past it has four gates, and I found them by walking into each.

| attempt | result | what it proved |
|---|---|---|
| 2-D BF16, bare | `Got unsupported ScalarType BFloat16` | **not a dtype limit** — see below |
| 2-D fp16 / fp32 | `Video metadata is required but not found` | same wrong branch, different dtype |
| **3-D** BF16, bare | `Modality 'video' not found` | rank, not dtype, was the gate |
| 3-D + grid `(1,3)` + timestamps | `size_per_item should be a 1-D tensor, but found shape: [1, 1]` | the grid is **batched**, so it must go in 1-D |
| 3-D + grid `(3,)` + timestamps | **EngineCore died** | see below |

**The BF16 error was a symptom of the wrong rank, not a dtype limitation**, and
that correction matters because it would otherwise have gone into the matrix as
"V cannot carry BF16, cast to fp16 or pay 2× in fp32". `is_embeddings`
(`parse.py:626-627`) is a **rank test** — `data.ndim == 3` for a bare tensor —
so a 2-D tensor never takes the embeds branch at all. It falls through to the
raw-video path, which calls `video.numpy()` at `parse.py:662`, and *numpy* is
what rejects BF16. Passing fp16 only moved the failure one line.

### The contradiction that kills it, and it is not in my patch

    parse.py:626-627                  a bare tensor is embeddings iff ndim == 3
    qwen2_5_vl.py:262+                video_embeds must be TensorShape("nf","hs") — ndim == 2

**A bare tensor cannot satisfy both.** Rank 3 passes the parser and dies in the
schema; rank 2 never reaches it. The way through is the *other* branch of
`is_embeddings` (`:628-629`): **a list of 2-D tensors**, which the base64
transport has no way to express as a single tensor. That is a finding about the
transport, not about my patch — the patch delivers the part correctly and the
disagreement is upstream of it, between the parser's gate and the model's
schema.

### THE PART THAT MATTERS FOR THE DESIGN: it took the engine down

The rank-3 request did not return a 400. It reached **EngineCore**, raised
`ValueError: video_embeds has rank 3 but expected 2` inside
`utils/tensor_schema.py`, and the engine **died** — `EngineDeadError`, unit
`inactive`, `MainPID 0`, `/health` refusing connections.

**Unplanned outage 09:45:57 → 09:48:14Z, 137 s**, on top of the announced one.
`Restart=on-failure` did not bring it back (`NRestarts=0`); it needed a manual
`reset-failed` and `start`.

**So a malformed embeds request is not a rejected request — it is an engine
outage.** On Tier B that cost a fallback and the gist heartbeat. On the robot's
engine the same shape error would be a voice outage of the same ~2 minutes, and
it would be caused by the *sender*, across a link, with no validation between
them. **Part F's fail-safe has to assume the transport can kill the receiver**,
and whatever validates embeds shape must do it before the request is sent, or on
the engine's boundary ahead of the schema.



### C.1 resolved — the shape is built rather than detected, and the gate moved to the API server

Planning's ruling: hand the mm item a one-element **list** of 2-D tensors so
`parse.py:628-629`'s list branch is taken, and validate at the API server before
anything reaches EngineCore. Both are in, at `cb494bb`. What the ruling did not
know, and what the code says, changes one detail — recorded here because the same
detail is D.2's on gx10-1.

**The list branch is not the branch this model takes, and it does not need to be.**
`Qwen2VLMultiModalDataParser._parse_video_data` (`qwen2_vl.py:837`) checks
`isinstance(data, dict)` *first* and returns `DictEmbeddingItems`; `is_embeddings`
is never called on a dict. Qwen3.5 needs the dict — it needs `video_grid_thw` and
`timestamps` — so the dict is the live path, and `flat_from_sizes` already slices
it to 2-D per item, which is exactly what `("nf","hs")` wants. The list branch is
still implemented, for the bare-tensor form and for models with no grid, and it is
one 2-D element per content part as ruled.

**The real fault was that the shape was *detected*.** `_get_embeds_data` reaches
`_merge_embeds`, which guesses the field with `_detect_field` and then corrects the
guess from the model's field config **inside a `try/except` that logs and falls
back**. For a single 2-D video embedding the guess is `MultiModalBatchedField`,
whose reduce **stacks it to rank 3**. When the correction throws, the rank-3 tensor
goes to the engine. That is the crash at 09:45:57Z, and it is a fallback that
*reports* success while producing the wrong shape — the same pattern as everything
else in this task. `_get_video_embeds_data` builds the known shape instead: `cat`
along dim 0 for the embeddings, `(N, 3)` for the grids, one timestamp sequence per
item for the batched field. No detection, no except clause.

**Eight conditions, each seen to fail once** — `bench/53/gx10-2/C1-validator-arms.jsonl`,
all nine arms, re-run 10:11Z against the amended dict-only grammar:

| arm | status | server's reason |
|---|---|---|
| `pass` | **200** | — |
| `ndim` | 400 | `must be 2-D …, got 3-D with shape (1, 8, 2560)` |
| `hidden_size` | 400 | `hidden size is 1024, but this model expects 2560` |
| `rows_vs_grid` | 400 | `has 999 rows, but video_grid_thw [[2, 4, 4]] … implies 8` |
| `dtype` | 400 | `dtype is torch.float32, expected one of ('torch.bfloat16', 'torch.float16')` |
| `timestamps_missing` | 400 | `requires 'timestamps' alongside the embeddings` |
| `timestamps_length` | 400 | `'timestamps' has length 3, but … has T = 2` |
| `grid_missing` | 400 | `requires 'video_grid_thw' alongside the embeddings` |
| `bare_string` | 400 | `must be an object with the keys … the bare base64 string form is not accepted` |

Every 400 carries `param=video_embeds`; the mapping is
`serve/exception_handling/error_response.py:39`, `VLLMValidationError` →
`HTTPStatus.BAD_REQUEST`. **The engine never moved**: `MainPID 2640473` and
`NRestarts=0` before the first arm and after the ninth. The rank-3 arm is the exact
payload that killed it an hour earlier; it now costs 0.01 s and a message.

The ninth arm is the one that matters, because a validator that rejects everything
looks identical to one that works. **`pass` returned 200 in 0.40 s** with

```
prompt_tokens 43   multimodal_tokens {'video': 24}   (text-only baseline: 17)
reasoning: "The user has provided a video or a"
```

So a `video_embeds` part reaches the model as video, sizes its own placeholder
range, and the engine survives it. That is the grammar working end to end on
0.28.0 — the first time in this task.

**Two conditions the ruling named are checked against sources that cannot drift.**
`shape[1]` uses `model_config.get_inputs_embeds_size()`, the same accessor
`_detect_field` uses. `shape[0]` uses `prod(grid) // spatial_merge_size**2`, which
is the expression `_create_qwen2vl_field_factory` slices the flat field by. And the
timestamps length is `grid_thw[0]` because `qwen3_vl.py:1507-1509` asserts exactly
that — re-read, not recalled.

**The bare base64 string form is removed from the grammar, not guarded.** It
passes ndim, hidden size and dtype, carries neither grid nor timestamps, and dies
during prompt update; it is also the shape a careless sender reaches for first, and
unguarded it is the one that kills the engine — a 2-D tensor fails
`parse.py:626-627`'s `ndim == 3`, falls through to the raw-video path and dies at
`video.numpy()`, while a 3-D one is taken as embeddings and raises in
`tensor_schema.py`. So both parsers now take a dict or `None` and nothing else, the
five TypedDict annotations are narrowed to `dict[str, str] | None`, and
`_get_video_embeds_data` is dict-only. A removed path needs no guard.

**Where the validator gets its two constants** — the question gx10-1 could not
find a home for without threading a new parameter. It needs none: both parsers
already hold the `ModelConfig`. `MultiModalContentParser` (`chat_utils.py:1181`)
and `AsyncMultiModalContentParser` (`chat_utils.py:1365`) each expose a
`model_config` property (`chat_utils.py:1204`, `chat_utils.py:1388`) returning the
config the tracker was built with (`chat_utils.py:763`), and `parse_video_embeds`
already uses it one line earlier for the `--enable-mm-embeds` check
(`chat_utils.py:1266` sync, `chat_utils.py:1474` async). So the call sites at
`chat_utils.py:1280` and `chat_utils.py:1503` add no plumbing.

* `spatial_merge_size` — `model_config.hf_config.vision_config.spatial_merge_size`,
  read at `chat_utils.py:624-627` through `getattr`, so a non-vision model gets a
  clean 400 rather than an `AttributeError`.
* hidden size — **not** `get_inputs_embeds_size()`. `chat_utils.py:595-602`
  computes `out_hidden_size * (1 + len(deepstack_visual_indexes))`, because the
  tower returns `cat([merger output] + deepstack features, dim=1)`
  (`qwen3_vl.py:883-886`) and the receiver splits what it is handed by
  `[visual_dim, multiscale_dim]` along the last dim (`qwen3_vl.py:2873-2879`).
  Qwen3.5-4B's `deepstack_visual_indexes` is `[]`, so here the width is 2560 and
  equals the text hidden size and nothing changes. **On a shard with deepstack
  levels the plain-hidden-size check would have rejected every valid request** —
  which is gx10-1's case to check, not mine to assume.

**A fix the brief did not ask for.** The unit now has `Restart=always` with
`RestartSec=5s`. `on-failure` did not treat the EngineCore death as a failure —
inactive, `MainPID 0`, `NRestarts=0`, manual `reset-failed` to recover. The reason
is in the commit.

**Outages:** two announced restarts, both planned, both counted — 09:58:24.080 →
`/health` 200 at 10:00:14.022Z (**109.9 s**) for the first patch, and
10:08:44.611 → 10:10:34.639Z (**110.0 s**) for the dict-only amendment. No
unplanned outage since 09:48:14Z.

**For D.2 on gx10-1:** the consolidated spec is dict-only — `video_embeds` plus
`video_grid_thw` plus `timestamps`, the built shape, and the eight-condition
validator. `is_embeddings` is never reached on a Qwen VL model, and the hidden
size there is the shard's own, computed from its deepstack level count, not 2560.


## C.2 — the encoder-only tower, as a program of ours

`tools/video_tower_server.py`, on `127.0.0.1:8010`, its own process, no engine.
It instantiates **vLLM's own `Qwen3_VisionTransformer`** with the same four
arguments `qwen3_5.py:495-500` passes it, `quant_config=None`, loads only the
**297 `model.visual.*` tensors** (all in shard 2 of 2), and serves `/encode`.
Ready in **9.2 s**; `FLASH_ATTN` for ViT attention; bf16.

On `scene-1-f8.mp4` at 8 frames:

```
shape [2040, 2560]  bfloat16   grid_thw [[4, 34, 60]]   timestamps 4
frames 8 of 8, opencv, source fps 2.0     encode 0.64 s cold / 0.128 s warm
```

Those three agree with each other — `4·34·60 // 2² = 2040`, `len(timestamps) ==
grid T`, width `== out_hidden_size·(1+0)` — which is to say **the tower's own
output passes the C.1 validator**. That is the cheapest possible check that the
two halves of this task were built to the same spec, and it is the reason the
validator was written first.

### Two things the tower had to be told, both caught by a disagreement

**The HF processor must be called the way the engine calls it.** Passing
`videos=[list(frames)]` and nothing else is not the same program.
`qwen3_vl.py:1345-1360` passes `videos=[[array]]`, `video_metadata=[[VideoMetadata]]`
and `do_sample_frames` taken from the loader. Without the metadata transformers
says so in a warning, **assumes fps=24**, and re-samples the 8 frames the loader
already chose down to 4: the grid comes back `[[2, 34, 60]]` and **1020 rows**,
and the tower silently encodes half the clip. Nothing looks wrong — 1020 is
exactly `2·34·60 // 4`, internally consistent, and it would have passed a rows
check. It was caught because the timestamps came out length 4 against a grid T
of 2, i.e. because **two independently computed things disagreed**.

**Timestamps are not recomputed here.**
`Qwen3VLProcessingInfo._get_video_second_idx` and `_calculate_timestamps` are
bound to a two-line shim exposing `get_video_processor()` — the only thing they
touch on `self` — so the engine's own code runs verbatim. The first version of
this file reimplemented the four lines of arithmetic, and it **agreed with the
engine about the wrong frame count**: a copy that is faithful to the formula and
blind to the input is worth less than no copy at all.

Decoding is vLLM's `VideoMediaIO`, the class the engine itself calls, so the
sampled indices and fps come from the same loader on both sides of C.3.

### The one stale-process trap, recorded because it nearly published a wrong number

The first corrected run still returned `T=2`. The old tower process had not
died, still held `:8010`, the new one logged `address already in use` and
exited — and **`/health` returned 200 the whole time**, answered by the stale
server. The readiness check did not gate on the thing it was supposed to prove.
The launch now records the PID of the python process itself and then checks that
*that* PID is the one holding the port, rather than that something is listening.

## C.3 — the same clip both ways: identical accounting, byte-identical text

`bench/53/gx10-2/C3-both-ways.jsonl`. One clip, `scene-1-f8.mp4`, same prompt,
`temperature 0`, `seed 0`, `max_tokens 96`. Way A sends the mp4 and the engine
runs its own tower; way B sends our tower's tensor. Both see all 8 frames,
because the clip has 8 and vLLM's loader returns them all either way.

| | way A — pixels | way B — embeddings |
|---|---|---|
| status | 200 | 200 |
| `prompt_tokens` | **2094** | **2094** |
| `multimodal_tokens` | **{'video': 2072}** | **{'video': 2072}** |
| completion | 96 | 96 |
| answer | — | **byte-identical to A** |
| request on the wire | 449,002 B | **13,933,011 B** |
| receiver latency | 5.189 s | 4.991 s |
| sender tower | — | 0.254 s |

**The two answers are the same 96 tokens, character for character.** Token
accounting is identical on both paths. Whatever V ends up sending, the receiver
cannot tell the difference — which is the thing Part F needed to know and the
thing that could not be asserted from reading.

### That the texts match is only evidence if the tensor is actually read

A model that ignored the embeddings entirely would also produce two identical
answers. So the same tensor was sent twice more, perturbed:

* **all zeros** → the answer changes (it describes "a close-up of a person's
  face" instead of the man at the desk);
* **rows shuffled** (seeded permutation, same values) → the answer changes.

Both still return 200. So the engine consumes the tensor we send, and the
agreement in the table is agreement, not indifference.

### The timestamps trap, on the real clip, through the validator

The third request is the tower's own tensor — correct shape, correct width,
correct grid — with **one timestamp removed**. It returns

```
400  'timestamps' has length 3, but video_grid_thw [[4, 34, 60]] has T = 4;
     they must match.  (parameter=video_embeds)
```

in **0.04 s**, from the API server. It did not reach the engine.
`MainPID 2649654`, `NRestarts=0`, unchanged across all of C.3. Before C.1 this
same request shape was a two-minute outage.

### THE TRADE — measured properly in C.4, and the n=1 figure here was wrong

This section first reported that the receiver **saves 0.198 s, 3.8 %**, from the
single pair above. **That number does not survive repetition and its sign is
wrong.** C.4 runs the same two arms six times each, strictly alternating, and the
embeds path is consistently the *more* expensive one. The 0.198 s was one sample
of a difference smaller than the run-to-run spread at `max_tokens 96`. It is
retracted here and replaced by C.4; what stands from this section is the
equivalence — identical tokens, identical text — not the timing.

What is not in doubt is the wire cost: the embeds request is **31.0× the bytes**
of the mp4, 13.93 MB against 449 KB, **+13.48 MB per clip**.

## C.4 — the admission cost, which is the number Part F actually needs

C.3 measured the clip's own end-to-end. That is the wrong quantity: a voice turn
does not care how long a describe takes, it cares how long the API server's front
end is busy and not serving it. So C.4 measures **admission** — and the
definition was written down before the run:

```
admission = client_total - (request_queue_time + request_inference_time)
```

both engine terms read as a delta on Tier B's own Prometheus counters across one
request with nothing else in flight. What is left is what the API server did on
its own thread: for pixels, video decode plus the whole HF multimodal processor;
for embeds, base64 decode plus `torch.load`; plus chat templating and response
serialisation on both. `bench/53/gx10-2/c4_admission.py`,
`bench/53/gx10-2/C4-admission.jsonl`, n=6 each, **strictly alternating** so drift
hits both arms equally and neither owns the warm-up.

Both arms return 200 and both report **`prompt_tokens` 2094** — the same clip,
the same prompt, the same work asked of the model.

**The clip, stated because the number is not portable without it.**
`scene-1-f8.mp4` is **540×960, 8 frames, 449 KB**, and lands on grid
`[[4, 34, 60]]` — **2040 merged patches**. results 50's `835 + 108 × frames` ms
is linear in frame *count*, but the front end's real driver is patches, and
patches scale with resolution as well. So a 20 ms front end *here* does not
predict a 20 ms front end on a box measuring a different resolution, and the
figures below should be compared to another box's only alongside its grid. The
honest scope of this result is **"V does not pay at f8 on 540×960"**, not "V does
not pay".

| | pixels | embeds |
|---|---|---|
| admission, median | **0.020 s** | **0.080 s** |
| admission, worst | 0.130 s | 0.092 s |
| admission, min | 0.018 s | 0.071 s |
| client total, median | 0.921 s | 0.982 s |

> **C.4 IS SUPERSEDED BY C.5 BELOW. ITS PIXELS ARM WAS MEASURING A CACHE HIT.**
> C.4 sent the same clip six times to each arm. The multimodal processor cache
> is on by default and caches a *pixel* input while an embeds input bypasses the
> lookup entirely, so repeats 2–6 of the pixels arm skipped the HF processor and
> the vision tower. The comparison below is a warm cache against no cache. The
> figures are left in place because the mistake is the point; the conclusion
> drawn from them is withdrawn in C.5.

### THE RESULT IS NEGATIVE, AND IT IS THE POINT OF THE MEASUREMENT — *and it was an artefact*

**On Tier B the embeds path costs +0.058 s MORE admission than sending the mp4,
not less.** Dropping each arm's first iteration as warm-up changes it to
+0.058 s; keeping all six gives +0.060 s. The sign does not depend on that
choice, and the two arms' ranges do not overlap: every embeds sample (0.071 –
0.092 s) is worse than every steady-state pixels sample (0.018 – 0.024 s).

The reason is arithmetic, and B already measured half of it. Tier B's pixel front
end for **8 frames of a 449 KB clip** is only about 20 ms. Decoding 13.9 MB of
base64 and running `torch.load` on it is about 76 ms — B's R1 number, +0.073 s at
13.93 MB, arrived at independently. The embeds path replaces 20 ms of vision
preprocessing with 76 ms of deserialisation.

**So V's premise does not hold on Tier B.** The 835 + 108 × frames ms front end
that motivates V was measured on **Tier A** — a bigger tower over bigger frames —
and nothing here contradicts that. What this shows is that the saving is a
property of *the receiver's front end being expensive*, not of embeddings being
cheap. Where the front end is 20 ms, moving the tower to the sender is a straight
loss: +0.058 s on the receiver and +13.5 MB on the link.

**For Part F:** V is worth doing against the big engine, if it is worth doing at
all. Pointing it at Tier B — the fallback — would make the fallback slower than
the thing it falls back from. If F wants one sentence: *the embeds path buys
latency only where the pixel front end costs more than deserialising the tensor,
which at this resolution and frame count on this box it does not.*

And the corollary, which this measurement cannot settle either way: **V may be
refuted at f8 on 540×960 and still hold at the resolution the robot actually
runs.** The tensor cost grows with patches and so does the pixel front end, so
which one wins at a larger frame is an open question, not an extrapolation from
here.



## C.5 — C.4's pixels arm was a cache hit, and the corrected answer reverses it

C.4 concluded that V's front-end premise fails on Tier B. **That conclusion is
withdrawn.** The measurement had a bias I had already documented myself and then
failed to apply to my own harness.

**The bias.** C.4 sent **the same clip six times to each arm**.
`mm_processor_cache_gb` defaults to **4** (`config/multimodal.py:152`) and Tier B
passes no flag, so the multimodal processor cache is on. A **pixel** input is
keyed by `mm_hash` and cached; an **embeds** input is not cached at all, because
the bypass happens before the lookup — that is this document's own A1 addendum.
So C.4 compared a **warm cache against no cache** and reported the difference as
a property of the input format.

It is not an inference. `vllm:mm_cache_hits_total`, read as a per-request delta:
the repeat arm hits **6 of 6**, the distinct-clip arm **0 of 6**.

### The corrected comparison

`bench/53/gx10-2/c5_cache_bias.py`, `bench/53/gx10-2/C5-cache-bias.jsonl`. Three
arms: six *different* f8 clips through pixels, the same clip six times through
pixels (reproducing C.4), and six different clips through embeds. Rows counted
are **cold only** — no mm cache hit and no prefix cache hit — n=5 each.

| | admission | inference (prefill + decode) | client total |
|---|---|---|---|
| `pixels-distinct` | 0.087 s | **1.168 s** | 1.254 s |
| `embeds-distinct` | 0.080 s | **1.039 s** | 1.116 s |
| **embeds saves** | **+7 ms** | **+129 ms** | **+138 ms** |
| `pixels-repeat` (C.4's arm) | *0.018 s* | *0.817 s* | — |

**Admission was never where the saving lives.** 7 ms is noise. C.4's 0.018 s and
0.817 s were both cache artefacts, and the 4.8× swing between 0.087 s cold and
0.018 s cached came entirely from repeating one clip.

### THE 129 ms IS THE VISION TOWER, AND TWO INDEPENDENT ROUTES AGREE ON IT

C.2 measured this box's standalone tower forward on the same clip, warm, at
**0.128 s**. C.5 measures the engine's `request_inference_time` falling by
**0.129 s** when the tower is skipped. Those are different processes, different
clocks and different definitions, and they agree to **1 ms**. That is exactly the
work V moves off the receiver.

So the correct statement of the result, replacing C.4's:

**V's saving on Tier B is 129 ms of prefill per f8 clip, 138 ms end to end.** It
is not an admission saving, and looking for it in admission is what produced two
wrong answers in a row — first results 50's `835 + 108 × frames` fit, which was
a prefill/TTFT curve mislabelled as admission, and then C.4, which looked in the
same wrong place with a cache-biased harness.

### What this cost, and the shape of it

This is the third figure withdrawn in this task. The other two were single
samples reported as numbers. This one was worse: **a methodology that produced a
clean, repeatable, internally consistent, wrong answer** — six samples per arm,
non-overlapping ranges, a stable sign, and a plausible mechanism I wrote out in
full. Nothing inside the measurement could have caught it.

What caught it came from outside, as it always does here: gx10-1's re-read saying
results 50's figure was a *prefill* fit, which raised the question of why C.4's
two arms had **identical `inference_time`** when one of them should have been
running a vision tower and the other not. The `inference_time` column was in
C.4's own output, sitting there equal in both arms, and I had not asked why.

**For anyone reusing this harness:** `c5_cache_bias.py` reads
`vllm:mm_cache_hits_total` and `vllm:prompt_tokens_cached_total` per request and
prints hits/n beside every row, so this specific mistake cannot be made silently
with it. Any admission or prefill figure from a multimodal engine should carry
its cache-hit count, or it is not a figure.

The harness now also reads `vllm:request_prefill_time_seconds` and reports
**prefill and decode separately** rather than leaving prefill inferred from
`inference_time`. The table above attributes the whole 129 ms inference delta to
the vision tower on the argument that decode must be equal — same
`prompt_tokens`, same `max_tokens`, greedy — which is sound but is an argument,
and "should be equal" is how C.4 went wrong. The counter costs nothing to read.

### AND THE RE-RUN TO COLLECT IT WAS ITSELF CONTAMINATED — BY ITS OWN PREDECESSOR

Re-running the harness on the same six clips to pick up the new column produced
`mm_cache_hits` **6 of 6** on the distinct-clip arm, where the first run had **0
of 6**. The engine was not restarted between them — same `MainPID 2653739`,
`NRestarts=0` — so **the multimodal cache persisted across runs and the second
execution was warm from the first**. The counters say it plainly: 60 queries, 24
hits cumulative. One row of that re-run is also visibly corrupt (admission
−3.307 s, decode 3.818 s), which is what a per-request metrics delta does when
anything else is in flight.

So the numbers in the table are **the first run's**, restored from the commit,
and the re-run is not published. The operational rule this produces, which
matters to anyone repeating this on another box:

> **A cold pixel-path measurement needs clips the engine has never processed, or
> a restart. The second run of the same benchmark is a different experiment.**

### Which counter proves cold, per arm — they are not the same counter

The per-request columns say something sharper than "hits 0", and it matters for
whoever reads these rows next:

| arm | `mm_cache_queries` | `mm_cache_hits` | warmth detected by |
|---|---|---|---|
| pixels | **1 every row** | 1 if warm | either counter |
| embeds | **0 every row** | 0 always | **`prompt_tokens_cached` only** |

**On the embeds path the multimodal cache is not merely missing — it is never
queried.** Queries are 0, not query-and-miss, which is the bypass visible in a
counter rather than argued from source. That makes `mm_cache_queries` the right
positive control for a pixel row (a 0 there means the request carried no video
at all) and makes `hits == 0` **meaningless as evidence of cold on an embeds
row**, because it is 0 whether the engine is warm or not.

So on the embeds arm the only warmth detector is `prompt_tokens_cached` — and it
caught a real case here. Row 0 of both distinct arms shows **1584 cached prompt
tokens**, because scene-1 had been sent earlier in C.4; on the pixels row two
counters agreed, but on the embeds row `prompt_tokens_cached` was the **only**
thing that knew. Had the cold filter keyed on `mm_cache_hits` alone, that embeds
row would have passed as cold.

One thing that is *not* a risk, checked rather than assumed: the prefix cache
does **not** hit across different clips. Rows 1–5 of `pixels-distinct` report
`prompt_tokens_cached` 0 despite identical prompt text and an identical count of
video placeholder tokens, so vLLM is folding `mm_hash` into the block hash as
intended. Different clips really are different prefixes.

That is the same mistake as C.4 wearing different clothes — C.4 repeated a clip
*within* a run, this repeated all six clips *across* runs — and it was caught the
same way, by a counter that was printed because the previous mistake had made me
print it.

### The reserve, and why its coldness cannot be checked

gx10-1's remedy for this is a **reserve set of clips held before it is needed**,
and on that box it costs one build call because it owns the frame archive
(`~/bench-archive/31/34-c3-enter-dwell-leave`). **This box cannot build clips at
all** — the archive is not here, and the twelve task-50 mp4s were muxed on gx10-1
and transferred. So gx10-2's reserve has to be asked for, not made, and it has
been.

What is already here and untouched: **the six `f5` clips**. Every request in B,
C.1, C.3, C.4 and C.5 used `f8`, and task 50's renders went to the render
container rather than to Tier B, so the `f5` six have never been through this
engine. They are a different shape, so they are not comparable to any `f8`
figure — but they are a valid cold set for a self-consistent `f5` comparison.

**And that claim cannot be verified, only argued.** There is no per-clip cache
query; the only way to find out whether a clip is cold is to send it, which makes
it warm. **Checking coldness consumes it.** So the statement above rests on the
record of what was sent, not on a measurement — which is the same shape as
gx10-1's observation that *the counter proving a run was cold is proof about the
run that made it warm*. The general form: **a cache-warmth check is destructive,
so warmth has to be tracked forward from what you did, never probed backward.**



## C.6 — the prefill delta measured directly, on clips no engine had seen

C.5's 129 ms was an **inference** delta — prefill plus decode. gx10-1's Tier A
figure is a **prefill** delta. Those are not the same measurement, and the two
boxes were about to publish a ratio between them. On Tier A the distinction was
worth 2.2×: its inference delta was 443 ms against a real 200 ms of prefill,
because at `temperature 0.2` the pixel arm simply emitted more tokens.

So: six clips **no engine has ever processed** — gx10-1's build at offsets 4, 12,
20, 28, 36, 44, the 4-mod-8 residue class, checked against 56 recorded digests
and 123 reconstructed windows for byte novelty — through the harness with
`request_prefill_time_seconds` read directly. `bench/53/gx10-2/C5-prefill-cold.jsonl`.

**Every row is clean**: `_count` deltas exactly 1/1/1 on queue, inference and
prefill; pixels `mm_cache_hits` **0 of 6** with `prompt_tokens_cached` 0; embeds
`mm_cache_queries` 0 of 6; `completion_tokens` **16 on every row, both arms**;
`prompt_tokens` **2094 on every row, both arms**.

| median, n=6 | pixels | embeds | embeds saves |
|---|---|---|---|
| admission | 0.0871 s | 0.0950 s | **−7.9 ms** |
| **prefill** | **0.4361 s** | **0.3093 s** | **+126.8 ms** |
| decode | 0.7316 s | 0.7293 s | +2.3 ms |
| inference | 1.1684 s | 1.0383 s | +130.1 ms |
| client total | 1.2542 s | 1.1332 s | +121.0 ms |

Paired by position the prefill delta is **127.2 ms, range 126.0 – 128.8** — a
2.8 ms spread across six clips.

### C.5's 129 ms stands, and now it can be shown rather than argued

C.5 attributed its whole inference delta to the tower on the argument that decode
*must* be equal. **That argument was right**: decode differs by **2.3 ms** with
`completion_tokens` pinned at 16 on both arms, because `max_tokens 16` at
temperature 0 leaves nothing for content to vary. But it was an argument, and
gx10-1 was right to refuse it as evidence — on its box the same argument would
have been wrong by 2.2×, because SEV's production shape is `max_tokens 256` at
temperature 0.2 and completion length there varies with what is in the clip.

**The two runs replicate on completely different clips**: pixels inference
1.168 s in both, embeds 1.0383 against 1.039. One millisecond, six new clips, a
different residue class.

### The third independent route to the same number

| | |
|---|---|
| C.6 prefill delta, engine counters | **126.8 ms** |
| C.2 tower forward, our own process, warm | **128.0 ms** |
| C.5 inference delta, different clips | 129 ms |

**1.2 ms apart, 0.9 %**, from an engine's Prometheus histogram and from a
`time.monotonic()` around a `torch` forward in a different process. And the ratio
to gx10-1's box survives the correction: Tier A's prefill saving **199.9 ms**
against this box's **126.8 ms** is **1.58×**, beside a tower-forward ratio of
**1.52×**. Bigger tower, proportionally bigger saving, on four independent
measurements across two boxes.

### One figure this corrects in the other direction

C.5 reported the embeds arm's **admission** as 7 ms *cheaper* than pixels. It is
**7.9 ms more expensive** — 0.0950 against 0.0871 s. The earlier number was taken
before the harness waited for the `_sum` counters to settle, and on this engine
those only move when a request finishes, so a delta read immediately after the
response can land partly in the next row's window. **The admission figures in C.5
are superseded by these; its prefill conclusion is not.**

That cuts against V rather than for it, which is why it is worth stating plainly:
**the embeds path costs slightly more at the front end and saves 127 ms at
prefill.** The saving is the tower and only the tower.

### The floor under all of it, which neither box has cleared

Tier B serves **~1 multimodal request per minute that this session did not send**
— measured over 120 s idle: `request_inference_time_seconds_count` +2,
`prompt_tokens_total` +612 (~306 a request), `generation_tokens_total` +168, and
**`mm_cache_queries_total` +2**. Every one of them carries media and queries the
multimodal cache.

**They are perception's gist stage**, and the attribution is gx10-1's (results 52
E.4: `gist.py:489`, `GIST_EVERY_S 60.0`, 1,389 calls in 24 h). Re-derived here
rather than taken on trust, and it matches on three counts independently:
`GIST_EVERY_S = 60.0` at `perception/src/perception/gist.py:130` gives exactly
the 1-per-minute cadence measured; the request body carries an
`{"type": "image_url", ...}` part at `gist.py:452`, which is why
`mm_cache_queries` moves and why ~306 prompt tokens is the right size for one
room frame; and it posts to `BRAIN_TIER_B_URL` — this box's `:8004` —
at `gist.py:467` and `:489`. So the neighbour is **production perception on
gx10-1 describing the room every 60 s through this box's fallback**, which is
also why B.2 saw the same cadence without naming it.

They are invisible in the journal — no access lines, no established connections
when looked for. The `_count` rule now drops any row one of them lands in, and
none of the 18 rows above was dropped. But **an eviction by one of those requests
would look exactly like a cold row, and nothing in this harness can tell the
difference.** Every figure taken on this box today, B's R0–R3 included, sat on
that floor without knowing it.

## E — the big model's tower, running on this box

`video-tower-e.service`, `192.168.200.2:8011`, the same
`tools/video_tower_server.py` as C.2 pointed at gx10-1's transferred shard. It
loads **333 `model.visual.*` tensors** from `model-bf16-00001.safetensors` and is
ready in **12.1 s**. 333 is gx10-1's own count of the visual tensors in that
shard, reached here by reading the shard rather than by being told.

**The payload was verified before it was used.** Twelve files from gx10-1's D.4
serve, `sha256sum -c` against `bench/53/gx10-1/tower-xfer-MANIFEST.sha256`, all
OK; the 1,147,969,496-byte shard re-hashed by a second reader (a `hashlib` loop
counting the bytes off the file) because the whole 1.18 GB arrived inside one
second, which is the shape of an instrument fault. It was not one.

### The one call-site difference, and it would have passed unnoticed

`norm_eps`. The full model reads `getattr(config, "rms_norm_eps", 1e-6)`
(`qwen3_5.py:497`) — a flat lookup. **This checkpoint has no top-level
`rms_norm_eps` at all**; it carries `1e-06` under `text_config`. So the flat read
returns the *default*, not the config's value. Here the two are equal, so nothing
would have gone wrong and nothing would have shown — the program reads
`text_config.rms_norm_eps` anyway, and logs it (`norm_eps=1e-06`), because
landing on the right number by luck is not the same as reading it.

Everything else is read by attribute name off `vision_config` and matched: hidden
1152, depth 27, heads 16, `num_position_embeddings` 2304, patch 16, merge 2,
temporal patch 2, `in_channels` 3, `out_hidden_size` 2560, and
`deepstack_visual_indexes` **`[]`** — a fourth independent derivation of the
empty deepstack. `quant_config=None`; the 54 `attn.qkv.*` tensors (27 × 2) are
already stacked and there are **0** `attn.q.*`, so the weight mapper is a no-op
on this shard as it is on Tier B's.

### One f8 clip through it

`bench/53/gx10-2/E-tower-encodes.jsonl`, `scene-1-f8.mp4`, 8 frames:

```
shape       [2040, 2560]        dtype torch.bfloat16
grid_thw    [[4, 34, 60]]       timestamps [0.25, 1.25, 2.25, 3.25]
sha256      6910f67cc15ac713b20769f0a3f5ad73f476f87f1ea45c1f57970b06d736b511
raw bytes   10,444,800   ->  base64 13.93 MB
encode      6.683 s cold   0.1937 / 0.1944 / 0.1931 s warm
```

The three internal checks agree: `4·34·60 // 2² = 2040`, `len(timestamps) ==
grid T`, width `== out_hidden_size·(1+0)`. **The 10,444,800 raw bytes reproduce
A2's independent 13.93 MB derivation** from this box's config arithmetic, and
gx10-1's A.5 figure before it — three routes to one number.

The three warm runs return **the identical sha256**, so the tower is
deterministic run to run.

### Same shape is not same tensor — which is why the hash is recorded

C.2's tower (Tier B's Qwen3.5-4B weights) on the **same clip** returns

```
shape [2040, 2560]  torch.bfloat16  10,444,800 B
sha256 8fbe7c338d5c57fd63d3ffad1c17db787db2a5b97f9caab93ba70ab30922c17e
```

**Identical shape, identical dtype, identical byte count, different numbers.**
Both models happen to have `out_hidden_size` 2560 and the same patch grid, so
every structural check a receiver can run passes on either tensor. **A receiver
cannot tell from the shape which tower produced what it was given** — C.1's
validator would admit both. If F needs that distinction it has to be carried, not
inferred.

### Memory, against B.5's estimate

`nvidia-smi --query-gpu=memory.used` returns **N/A** on this box — GB10 is
unified memory — so the allocator is asked from inside the process, and RSS is
reported beside it because on GB10 the GPU allocation is **additive to RSS**, not
counted inside it. Reading either one alone understates the tower.

| | E (Flash-Next) | C.2 (Qwen3.5-4B) |
|---|---|---|
| weights in the shard (B.5) | 856.27 MiB | 636.13 MiB |
| CUDA allocated, at load | **867.75 MiB** (+11.48, +1.3 %) | — |
| CUDA allocated, after encodes | 899.75 MiB (+43.48, +5.1 %) | 668.63 MiB (+32.50, +5.1 %) |
| CUDA peak during an f8 encode | **1140.87 MiB** (+284.60, +33.2 %) | 885.62 MiB |
| CUDA reserved | 1298 MiB | 1052 MiB |
| process RSS / peak | 1613.25 / 1906.8 MiB | 1312.64 / 1613.7 MiB |

**B.5's estimate holds to 1.3 % at load.** The steady figure after encoding is
+5.1 % over the weights on *both* towers — the same ~32 MiB of persistent
buffers, which is what one expects of a fixed working set rather than a leak. The
number Part F should budget is **not** the weights but the **peak: 1.14 GiB of
GPU plus 1.6 GiB of RSS**, additive, for one f8 clip at a time.

#### "One f8 clip at a time" is load-bearing, and the service does not enforce it

`/encode` is a sync `def`, so FastAPI runs it in a threadpool and **concurrent
requests are served concurrently** through one `nn.Module` on one GPU. Tested
with four clips at once against the same four run serially:

| | serial | 4 concurrent |
|---|---|---|
| embeddings sha256 | reference | **all four identical to serial** |
| `encode_seconds` | 0.193 – 0.198 s | **0.548 – 0.689 s** |
| CUDA peak | 1140.87 MiB | **1913.37 MiB** (+772 MiB, 1.68×) |

**Correctness is safe** — four concurrent encodes return byte-identical tensors
to the serial run, so nothing is shared through the forward pass and a caller may
parallelise without corrupting results. **The two figures published above are
not.** `encode_seconds` times the GPU work from inside the request, so under
concurrency it measures contention and not the clip: the 0.193 s warm figure is a
*serial* figure and means nothing about a parallel caller. And the 1.14 GiB peak
is **per concurrent encode**, not per tower — four at once cost 1.91 GiB.

So the budget sentence for Part F needs its qualifier: **1.14 GiB of GPU plus
1.6 GiB of RSS holds only if the sender serialises its encodes.** If F wants
parallel encoding it must either bound the concurrency and re-measure the peak at
that bound, or the service needs a semaphore it currently does not have. Recorded
rather than fixed, because which of those is right is F's decision and not
mine.

### The interface defect a second box found immediately

E's tower served `/encode` with one input: **a path on this box's filesystem**.
That is not a service, it is a local script with a socket — and it was built that
way because C.2 and C.3 were both local, so the question of what a second caller
would need was never asked. gx10-1 hit it on its first attempt to use the tower
for Part F, and its brief correctly told it to **stop rather than improvise a
transfer** across this box.

`/encode` now takes **exactly one of `path` or `video_b64`**, the clip's bytes
inline, and the response records `source_sha256` — the hash of the bytes the
server actually decoded — so a caller can confirm what was received rather than
trust the wire. That matters here specifically: every f8 clip has the same shape,
so a mis-sent clip produces a perfectly plausible wrong answer. Verified rather
than assumed: the same clip through both routes gives the identical embeddings
sha256 `6dd4a76e…d61c`.

`path` survives for local use and is now confined to `--allow-path-prefix`
(default `/var/tmp/t50-render/clips`), with `realpath()` applied **before** the
prefix test so `..` and symlinks resolve first rather than being compared as
text. Clips directory 200s; `/etc/hostname` 403s;
`/var/tmp/t50-render/clips/../../../etc/hostname` 403s. **The service has no
authentication**, so before this any caller on the overlay could name any file
this user can read and have it decoded — a file-reading oracle rather than a clip
encoder. It is still unauthenticated and still must not outlive the task; narrow
is the least it can be while it exists.

### PARKED — stopped 2026-09-20T18:58:45Z

Ryan parked V and is pursuing the no-describe-in-flight approach on gx10-1, so
`video-tower-e.service` was **stopped at 2026-09-20T18:58:45.221Z** (was
`MainPID 2702965`). Removal read rather than assumed: unit `inactive`,
`Result=success`, **0** `video_tower_server.py` processes, `192.168.200.2:8011`
refusing and not listening, and the GPU process set back to what it was before
this part — `nemo-speech`, `VLLM::EngineCore` and the TTS `python3`, plus
`gnome-remote-desktop-daemon`, which is not a Hexapod service and has been up
245 h, far longer than any of this work.

**Stopped via the unit, not by signalling the PID.** The overlay gained
`Restart=always` earlier in this task (C.1, after an EngineCore death left it
inactive with `NRestarts=0`), and the same flag applies here: `kill` on the
MainPID would have been followed by a restart five seconds later. The fix that
made Tier B recover on its own is also what makes "stop it by its PID" the wrong
instruction for a unit that has it.

The unit file and `/var/tmp/t53-tower` are left on disk as parked artefacts. The
directory is under `/var/tmp` and will not survive a reboot; the unit was never
enabled, so nothing will try to start it against a missing model.

### WHAT THIS DOES NOT SHOW

**E's output has not been checked against the big engine, and cannot be until
F.** The tower here is built from vLLM's `Qwen3_VisionTransformer` in this box's
0.28.0 venv, driven with this checkpoint's weights; the engine that would consume
the tensor runs on gx10-1 in the dev build. C.3 established that a tower of ours
and the engine's own tower agree **for Tier B's model, on this box** — byte for
byte. Nothing here extends that to Flash-Next. What E shows is that the program
loads, runs, is deterministic, produces a tensor of the right shape and metadata,
and costs what B.5 said it would. Whether those numbers are the numbers the big
engine would have computed is F's question, and the sha256 above is recorded
precisely so F can answer it rather than assume it.


## The one finding from this task that is not about video

Six faults in this task were the same fault. Listing them together is the only
way the shape is visible, because each looked like a different kind of mistake
at the time:

| | what was wrong | why nothing caught it |
|---|---|---|
| the fps=24 resample (C.2) | the tower encoded 4 frames believing 8 | `1020 == 2·34·60 // 4` — the wrong answer was **arithmetically consistent** |
| the cache bias (C.4) | pixels arm served from the mm cache | six samples, non-overlapping ranges, a stable sign, a plausible mechanism |
| the cross-run warmth (C.5) | all six clips warm from the previous run | the counter proving run 1 was cold is proof about the run that warmed them |
| a clip swap (not hit; guarded) | one clip's cost attributed to another | every f8 clip has the same shape, so **every check passes** |
| `835 + 108 × frames` (results 50) | a prefill/TTFT fit labelled "admission" | the arithmetic and provenance were checkable; **the noun was not** |
| "for one f8 clip at a time" (E) | a budget that scales 1.68× with concurrency | true, load-bearing, and written as prose rather than enforced |

Each produced a **clean, repeatable, internally consistent, wrong** result.
Nothing *inside* any of the measurements could have caught it, because in every
case the measurement was correctly computing something — just not the thing its
label claimed. Every one was caught from **outside**: two independently derived
quantities disagreeing, or the other box asking a question this box had not.

### The repair, and it is not "be careful"

The instinct after each was to add a check. That is the wrong lesson: five of the
six had every available check passing. What actually works is narrower:

> **Emit the measurement's validity condition as part of the measurement.**

Not in a docstring, not in a results file, not in a brief — **in the row**. A
prose qualifier is not a check, and it will be read as a description of how the
number happened to be taken rather than as the condition under which it is true.
That is exactly what happened to "for one f8 clip at a time": it was accurate,
prominent and ignored, by a careful reader, for the reason that prose about a
number does not travel with the number.

What this looked like in practice, all of it done after the fault rather than
before:

* `c5_cache_bias.py` prints `mm_cache_hits/queries` and `prompt_tokens_cached`
  on **every row**, so a warm row cannot be mistaken for a cold one.
* `c4_admission.py` — **the harness that produced the wrong answer** — now prints
  the same counters. It is kept rather than deleted because the mistake is part
  of the record, and it now shows `[mm_hits 1/1]` on the pixels row beside
  `[mm_hits 0/0]` on the embeds row: **the asymmetry that caused the error is
  now visible in the output that causes it.**
* `/encode` returns `concurrent_encodes` beside `encode_seconds`, so a timing is
  self-describing: it is a per-clip cost only when that field reads 1.
* `/encode` returns `source_sha256`, and the code now says **which failure it is
  the sole witness to** — because a checksum nobody knows is load-bearing gets
  dropped in the next refactor.

### The second-order point, which is about two boxes and not about caches

**Neither box caught its own.** gx10-2's cache bias was caught by gx10-1 saying
results 50's figure was a prefill fit, which raised the question of why C.4's two
arms had identical `inference_time` when one should have been running a vision
tower — a column sitting in C.4's own output, unexamined. gx10-1's spend count
was caught by an instruction to read `C4-dual.json` rather than to recall it,
which found six more spent clips than were being held in mind. gx10-2's `f5`
coldness claim was caught by writing down that it rested on memory rather than
on the request log.

None of those was a person being careful. Each was **a procedure that reads the
artefact instead of the memory**, or **a second party with a different vantage**.
That is an argument for the structure of this task — two boxes, one record, and
the requirement that a result be written where the other can read it — rather
than for either session's diligence.


## The STT key: out of argv, and rotated after I leaked it

Not task 53 work. Recorded here because it happened in this session and because
the failure is the same one the task spent the day on.

### The move

The key was a plain `--api-key <64 hex>` argument, readable from
`/proc/<pid>/cmdline` by any local process — and the unit binds
`${HEXAPOD_BIND_ADDR}`, the **LAN overlay, not loopback**, so it is load-bearing.
The run-line comment claimed *"loopback, and no `--api-key`, because there is
nothing to protect a loopback socket from"*: a comment describing something the
file no longer did, which is the fault that also produced the phantom Tier A
barrier in C.1.

`nemo-speech` has no environment variable for the key. It has
`--config FILE  Apply YAML configuration`, and the listener setting is
`api-key` — established against the binary's own validator, which rejects
`http.api_key`, `http.apikey`, `http.key`, `http.auth_key` and
`http.api-key-file` as unknown and accepts `http.api-key`. The key now lives in
`/home/ryan/.config/hexapod/stt-api-key.yaml`, mode 600, outside the repo.

`ExecStartPre 5` **fails closed**: a missing or empty config is not an error to
`serve`, so without the check the engine would start with **no key at all, on the
LAN**. That is the one failure mode of this change worse than the problem it
fixes. Verified: fires on a missing file, passes on the real one.

Announced restart 19:09:05.428 → `/health` 19:09:26.962Z, **21.5 s**. After it:
`--api-key` in argv 0, 64-hex in argv 0, any 16+-hex in argv 0; `/v1/models`
200 with the key, 401 without, 401 with a wrong key; capabilities unchanged.

### THE LEAK, WHICH IS MINE

Extracting the key to write that file, I **sourced the env file from bash and
printed the key into this session's transcript**. The file holds

```
STT_API_KEY_ARG=--api-key <64 hex>      # unquoted
```

systemd splits that on whitespace correctly, which is why it worked for months.
**bash reads it as an assignment followed by a COMMAND**, and the hex went to
stderr as `command not found`. The value is on disk in a transcript.

It is the day's pattern one more time: **a file that behaves differently under
two readers, where the reader everyone tested is the one that works.** Nothing
about the env file was wrong for systemd. It was only wrong for me.

### The rotation, first attempt — WITHDRAWN, and the objection is the point

The first scheme derived the new key on each box independently, so that nothing
crossed the wire:

```
new = sha256((old + "hexapod-stt-rotate-2026-09-20").encode("utf-8")).hexdigest()
```

I computed it, wrote it to `stt-api-key.yaml` and to the three `speech-box.env`
variables, and reported the fingerprint **`a6593857`**. **gx10-1 objected and was
right: the salt is a literal string sitting in the same session transcripts as
the leaked key.** Anyone holding the leaked bytes holds the salt too, so the
"new" key is one `sha256` away from material already compromised. A derivation
keeps the secret off the wire and does nothing about the secret being *known* —
and the whole reason this rotation exists is that the old value became known.

Everything derived was undone: both files restored from their `.pre-rotate`
copies, every fingerprint back to `d01fb8d4`, the derived value present nowhere,
and **STT was never restarted on it** — the sequence deliberately wrote the value
before restarting, which is what made the withdrawal cost nothing.

**This is the day's fault in a security costume.** The derivation was sound
against the threat I was thinking about (a secret crossing a bridge) and empty
against the one that mattered (a secret already read). Correct arithmetic,
wrong model — a clean, repeatable, internally consistent answer to the wrong
question, exactly like C.4.

### The rotation that happened

**32 random bytes generated on gx10-1**, served as a two-file directory on the
link and fetched by python to mode-600 files with nothing printed. The key file
is exactly **64 bytes with no trailing newline**, so the file's bytes *are* the
key and `sha256(file) == sha256(key)` — which is what lets one published digest
verify both. Checked on arrival: 64 bytes, no newline, all lowercase hex,
`sha256` equal to the published value, and `sha256sum -c` reporting `OK`. Read
whole: no `strip`, no `splitlines`.

Written to `stt-api-key.yaml` (mode 600) and to `STT_API_KEY`,
`STT_API_KEY_ARG` and `BRAIN_VOICE_STT_KEY`, all quoted; the other four keys in
the file untouched, confirmed by fingerprint. Fingerprint, first 8 hex of
`sha256(key)`: **`d01fb8d4` → `87381fa3`**.

Announced restart **19:19:26.073 → `/health` 200 at 19:19:30.800Z, 4.7 s**.

| check | new key | old key | no key |
|---|---|---|---|
| `GET /v1/models` | **200** | **401** | **401** |
| `ws /v1/realtime` handshake | **accepted** | **401** | **401** |

`argv`: `--api-key` 0, tokens of 16+ hex 0, `--config` 1.

**The old key is dead.** The value that leaked into this session's transcript no
longer authenticates anything — which is the whole point, and the reason the
first attempt was not good enough.

#### The rollback copies, and when they go

`stt-api-key.yaml.pre-rotate` and `speech-box.env.pre-rotate` are kept at mode
600. **They hold the retired key**, and they are the only place it exists on this
box outside a session transcript. They are the way back if the new key turns out
to break something no check here covered.

**They are deleted once Ryan's first real voice turn succeeds on the new key** —
read from the rows on gx10-1 and relayed — and that deletion is noted here when
it happens. Until then the retired value is deliberately still on disk, at mode
600, on a box where the thing it protected is already refusing it. That is a
small live exposure accepted on purpose against a rollback path, and it should
not be left lying around after the reason for it expires.

**DELETED 2026-09-20T23:59Z**, the condition having been met: Ryan's four voice
turns at 23:45Z succeeded on the new key, with STT flat at ~400 ms, read by
gx10-1 from the ledger.

```
rm /home/ryan/.config/hexapod/stt-api-key.yaml.pre-rotate
rm /home/ryan/.config/hexapod/speech-box.env.pre-rotate
```

Both were confirmed to hold fingerprint `d01fb8d4` — the retired key — before
removal, and the live `stt-api-key.yaml` confirmed to hold `87381fa3`, so the
deletion could not have taken the wrong pair. `ls` of
`~/.config/hexapod/` afterwards shows three files: `hf.env`, `speech-box.env`,
`stt-api-key.yaml`. No `.pre-rotate` remains.

**The retired key now exists on this box nowhere but in this session's
transcript, where it authenticates nothing.** That was the point of the
rotation, and the deletion is what closes it. The self-flagging line that stood
here — *"if this line is still here and the voice turn has happened, the deletion
was missed"* — did its job: it was a cleanup conditional on an event nobody was
watching for, and it is the reason this paragraph exists rather than a stale
file.

### The sweep for other copies, and what it turned up

Every file under `~/.config/hexapod` and `~/repos` holding a high-entropy value
assigned to a key-shaped name, reported by fingerprint only.

**Deleted — one, attributable and closed.**
`~/.config/hexapod/speech-box.env.pending`, mode 600, 2026-09-07, 960 B. It was
**task 22's staging file**: `bench/22/key-transfer.md` describes it as holding
the live values while the unit-read file kept its shape with everything
commented out, and `bench/22/partD/cutover.log` step 0 copies it into place. The
cutover completed on 2026-09-07 and results 22 is committed. It held
`51211847` (Tier B, **live**), `762cca99` (TTS, **live**) and `d01fb8d4` (STT,
**retired**) — so as a rollback it was already worse than useless: restoring it
would have broken STT. Nothing loads it; no unit names it. Shredded.

**Kept — live, or ruled to stay.** `speech-box.env`, `stt-api-key.yaml`, the two
`.pre-rotate` copies, and `hf.env` (mode 600, one `HF_TOKEN`, fingerprint
`c61556dc`, live).

**Named and NOT touched — and it is worse than anything this sweep was aimed at.**

`~/repos/RRRobot/robot/.env.cleanup-bak` — **mode 0664, world-readable**,
2026-09-06, 15,984 B, holding four genuine third-party credentials:

| name | fingerprint | length |
|---|---|---|
| `ELEVENLABS_API_KEY` | `bd9041e9` | 51 |
| `CORTEX_AUTH_TOKEN` | `e07dfb94` | 43 |
| `FACE_WIDE_SERVICE_TOKEN` | `b20e0f06` | 48 |
| `VOICE_ID_SERVICE_TOKEN` | `b20e0f06` | 48 |

**It is tracked by git and present in HEAD** of `github.com/nayr974/RRRobot`.
There is no live `robot/.env` beside it, so it is not a stale duplicate of
something current — it is the only copy. The same repo's history also shows
`brain/deploy/reachyd.env` committed at `7215701` and `3e9fa9a` and then
*untracked* at `c6dcbca` ("untrack reachyd.env (secrets) + ignore *.env") —
**untracking does not remove a file from history.**

Not deleted, deliberately, on three grounds: `CLAUDE.md:196` makes third-party
clones under `~/Repos` read-only; it predates every Hexapod task (2026-09-06,
the day the box was set up); and it is attributable to no task of ours, which is
exactly the case the sweep's rule says to name rather than remove. Deleting the
working-tree copy would also achieve nothing — the credentials are in the
repository.

**This needs Ryan, and it needs rotation rather than deletion.** A committed
credential is disclosed from the moment it is pushed; removing the file changes
what a future reader sees and not what a past one already has. Repository
visibility could not be determined from this box (`gh` unavailable here), which
decides only how urgent it is, not whether it matters.

### One thing kept from the withdrawn attempt

The **quoting** is not part of the rotation and was re-applied on its own. All
seven values in `speech-box.env` are now written quoted, values byte-unchanged
and confirmed identical by fingerprint before and after, so a shell read cannot
execute any of them. That closes the mechanism that caused the leak,
independently of which key is in the file and of when the real one arrives.

The fingerprint definition needed fixing before use. "The sha256 of the new key's
first 8 hex characters" also parses as `sha256(new_key[:8])` — a **32-bit
preimage, brute-forceable in milliseconds**, which would have published the key's
first 8 characters to anything reading the session bridge. `sha256(new_key)[:8]`
is what both boxes now use.

`speech-box.env`'s `STT_API_KEY`, `STT_API_KEY_ARG` and `BRAIN_VOICE_STT_KEY`
all hold the same value byte-identically, so all three rotate together whenever
the real key lands. Pre-rotation copies of both files are kept at mode 600.

**`bench/22/check_engine.py` reads `BRAIN_VOICE_STT_KEY`** (lines 621, 989,
1070), as does `brain/src/brain/gateway_voice/config.py:152` on gx10-1. Anything
holding the old value will now fail auth, which is the intended effect and not a
fault to chase.

**The transcript on disk still holds the old key. It is now worthless**, which
is the only outcome that closes this: a leaked secret cannot be unread, only
retired. The withdrawn derivation would not have retired it — that is what made
it the wrong answer rather than merely an inelegant one.

### Two things found on the way, neither caused by the rotation

**The STT binary does not always exit on `SIGTERM`.** The first restart timed
out: *"State 'stop-sigterm' timed out. Killing. … Killing process 1440173
(nemo-speech) with signal SIGKILL"*, `TimeoutStopSec` 10 s, and the 21.5 s
window I reported was mostly that timeout. The second restart went down promptly
and took **4.7 s**. So it is **intermittent, not deterministic** — worth saying,
because "does not exit on SIGTERM" would send someone after a reproducer that
only fires sometimes. What distinguishes the two cases is not established here.

**The "listening beyond loopback" warning is not key-aware.** The engine prints
*"HTTP is listening beyond loopback; configure --api-key and TLS"* on every
non-loopback bind — including on the previous session, which had `--api-key` on
its command line. It does not indicate a missing key and should not be read as
one; the 200/401 pair is what says whether a key is in force.

# gx10-1

**Box:** gx10-1. Clocks are this box's `date -u`.

## A1 — how the live image's Qwen4Exp class builds its visual module

**Read 2026-09-20T09:01–09:17Z, read-only**, from the live image
`qwen38-flash-dgx:latest` by the file-named, size-checked `/dev/shm` pattern.
**No engine, unit or container started; nothing sent to `:18300`; no
`docker exec`; no `docker cp` of a directory.** Live engine `qwen38-flash` read
`Up 2 hours` before and after. Two throwaway containers created and both
`docker rm -f`'d; every `/dev/shm` copy removed (400 K at the high-water mark);
nothing written to the scratchpad or to the engine's NVMe.

Image vLLM version, re-derived rather than carried:
`/usr/local/lib/python3.12/dist-packages/vllm/_version.py` →
`__version__ = '0.1.dev20073+g8e685d198'`.

### The verdict: E's program IS C.2's program

**The tower code is not equivalent between the two builds — it is byte-identical.**

`Qwen3_VisionTransformer` spans **`qwen3_vl.py:554–890`** in the dev build (the
next top-level class, `Qwen3VLProcessingInfo`, begins at `:891`). Results 52
B.4 established that the whole file differs between the dev build and Tier B's
0.28.0 by **one hunk at `qwen3_vl.py:910`** — which is **outside that span**,
and is a one-for-one line swap that shifts no line number below it. So the
class, its constructor, its weight mapper, its forward and the split after it
are the same bytes in both builds.

The dev build's full-file sha256 is
`e041cc630f3a68ad2e058291799da81cb9355ff31a542abad326d77494f1f4e4`, which
**re-derives results 52 B.4's `e041cc630f3a68ad…` independently this pass.** For
gx10-2 to compare rather than take the span claim on trust, the sha256 of
`sed -n '554,890p' qwen3_vl.py` in this image is:

```
2adbff52114dd55c6518f5ad5681a898f32aec098aa9ba8456f788abdc460536
```

**So one program serves both boxes.** What differs is its inputs.

| input | C.2 (Qwen3.5-4B, gx10-2) | E (Flash-Next, gx10-1) | call site |
|---|---|---|---|
| `vision_config` | Tier B's `config.json` | `depth 27`, `hidden_size 1152`, `num_heads 16`, `num_position_embeddings 2304`, `patch_size 16`, `spatial_merge_size 2`, `temporal_patch_size 2`, `intermediate_size 4304`, `in_channels 3`, `hidden_act "gelu_pytorch_tanh"`, `out_hidden_size 2560`, `deepstack_visual_indexes []` | `qwen3_5.py:496` / `model.py:872` |
| **`norm_eps`** | `getattr(config, "rms_norm_eps", 1e-6)` — **top-level** | `config.text_config.rms_norm_eps` = **1e-06** — **nested** | **`qwen3_5.py:497` vs `model.py:873`** |
| `quant_config` | Tier B's | **`None`** (see below) | `model.py:874` |
| `prefix` | `maybe_prefix(prefix, "visual")` | same | `model.py:875` |
| weights | Tier B shard 00002, 297 tensors, 636.13 MiB | **`model-bf16-00001.safetensors`, 333 tensors, 856.27 MiB** | — |

**`norm_eps` is the one genuine call-site difference**, and it is a lookup, not
a value: this checkpoint nests `rms_norm_eps` under `text_config` and Tier B's
does not. Everything else the tower reads it reads by attribute name off
`vision_config`, so the two configs are duck-compatible.

### 1. Which class is instantiated for `visual`

**`Qwen3_VisionTransformer` itself — not a subclass, not a Flash-Next variant.**

* `registry.py:609`: `"Qwen4ExpForConditionalGeneration": ("vllm.models.qwen3_8_flash_next", "Qwen3_8FlashNextForConditionalGeneration")`
* **A path correction for the brief and for results 50:24**: the module is
  **`vllm/models/qwen3_8_flash_next/nvidia/model.py`** — a *top-level*
  `vllm/models/` package, **not** under `vllm/model_executor/models/`. The
  package `__init__.py` dispatches nvidia vs amd on `current_platform`.
* `model.py:820` defines
  `Qwen3_8FlashNextForConditionalGeneration(Qwen3_5ForConditionalGeneration, HasInnerState, Qwen3_8FlashNextMixtureOfExperts)`;
  `model.py:49-50` imports `Qwen3_VisionTransformer` from
  `vllm.model_executor.models.qwen3_vl`.
* `model.py:870-876`:

```python
with self._mark_tower_model(vllm_config, {"image", "video"}):
    self.visual = Qwen3_VisionTransformer(
        config.vision_config,
        norm_eps=config.text_config.rms_norm_eps,
        quant_config=quant_config,
        prefix=maybe_prefix(prefix, "visual"),
    )
```

* `nn.Module.__init__(self)` at `model.py:844`, as results 52 A.1 recorded —
  confirmed, and it does **not** reach the tower. It matters only to the
  wrapper's `use_deepstack`, which this class spells with `bool()`
  (`model.py:878-881`) where `qwen3_5.py:487` spells it with `hasattr`. **The
  tower is insensitive to that difference**: `qwen3_vl.py:579-581` uses
  `hasattr` and then `len(...)`, and `len([]) == 0`, so `deepstack_merger_list`
  is empty and `out_hidden_size = 2560 * (1 + 0)` (`qwen3_vl.py:592-594`) under
  either spelling.
* The only other assignment to `self.visual` is
  `StageMissingLayer("vision_tower")` at `model.py:863`, and that is the
  `language_model_only` branch — the opposite of what E wants.

### 2. The constructor signature — the same four arguments

`qwen3_vl.py:563-569`:

```python
def __init__(self, vision_config: Qwen3VLVisionConfig, norm_eps: float = 1e-6,
             quant_config: QuantizationConfig | None = None, prefix: str = "") -> None:
```

A plain `nn.Module` (`super().__init__()` at `:570`): no `VllmConfig`, no
engine, no loader — as A2 read in 0.28.0, and here the same bytes.

**The forward, which A2 did not record**: `qwen3_vl.py:843-849` →
`forward(self, x, grid_thw, *, encoder_metadata=None)`. With
`encoder_metadata=None` the tower computes it itself (`:853-858` →
`prepare_encoder_metadata`, `:747`), so the standalone call is exactly
`tower(pixel_values_videos, grid_thw=grid_thw)` as at `:2279`. `dtype` and
`device` are read off `patch_embed.proj.weight` (`qwen3_vl.py:667-673`), so
loading BF16 weights is what makes the tower BF16.

### 3. Quantization does not apply to `visual.*` — traced, and the weights re-derived

**(a) The config excludes it.** Both plain files under
`/var/tmp/hf-qwen28/hub/models--RadixArk--Qwen3.8-Flash-Next-NVFP4/snapshots/7b719225242aacd3dbd3f9407468c2ee9a9d2594-fp8hybrid/`
carry the same 13-entry list, and **`model.visual.*` is entry 11 in both**:

* `hf_quant_config.json` → `quantization.exclude_modules[10] = "model.visual.*"`,
  `quant_algo "NVFP4"`, `group_size 16`, producer modelopt 0.46.0
* `config.json` → `quantization_config.ignore[10] = "model.visual.*"`,
  `quant_method "modelopt"`

**(b) The code honours it, traced through the rewrite rather than assumed.**

* `model_loader/utils.py:274-281` `configure_quant_config` calls
  `quant_config.apply_vllm_mapper(hf_to_vllm_mapper.get_unstacked_mapper())` —
  the `not issubclass(model_class, SupportsQuant)` branch. **`SupportsQuant`
  appears in none of `model.py`, `qwen3_5.py`, `qwen3_vl.py`** (grep, zero
  hits), so this is the branch taken.
* `modelopt.py:228-236`: `model.visual.*` ends in `*` preceded by `.`, so the
  split-in-two workaround does **not** fire; the pattern passes through
  `apply_list` unchanged in shape.
* The mapper is `Qwen3VLForConditionalGeneration.hf_to_vllm_mapper`
  (`qwen3_vl.py:1763-1769`), `orig_to_new_prefix = {"model.visual.": "visual.", …}`
  → the pattern becomes **`visual.*`**.
* `initialize_model` passes `prefix=""` (`model_loader/utils.py:37-41, 58`), so
  `maybe_prefix("", "visual")` is `"visual"` and every tower layer's prefix is
  `visual.…`.
* `modelopt.py:170-172`, `fnmatch(prefix, "visual.*")` → **True for all six
  layer types**: `visual.merger.linear_fc1`, `visual.merger.linear_fc2`,
  `visual.blocks.N.attn.qkv`, `visual.blocks.N.attn.proj`,
  `visual.blocks.N.mlp.linear_fc{1,2}`, `visual.patch_embed.proj`. No other
  pattern in the mapped list matches any of them.
* `modelopt.py:181-185`: an excluded `LinearBase` gets
  **`UnquantizedLinearMethod()`**.

**(c) The weights are BF16, re-derived from the shard header rather than
inherited from results 52 A.5.4.** `model-bf16-00001.safetensors`
(1,147,969,496 B), header 45,816 B, 397 tensors:

| | |
|---|---|
| `model.visual.*` tensors in the shard | **333**, dtype `Counter({'BF16': 333})` |
| their size | **897,862,112 B = 856.27 MiB** |
| the other 64 tensors in that shard | `BF16 39 / F32 12 / F8_E4M3 12 / I64 1` |

**The fp8-hybrid conversion touched no visual tensor**: `fp8_convert.log` records
300 tensors across 4 shards, 12 of them in shard 00001 — and the 12 `F8_E4M3`
tensors in the header are all non-visual. `model.safetensors.index.json` holds
296,775 tensors, **333 visual, all in shard 00001**, and
`grep deepstack` over it returns **0 keys** — a third independent derivation of
the empty deepstack, after results 52 A.1's two.

So **E's program instantiates with `quant_config=None` and is faithful to what
the engine does**, because the engine reaches `UnquantizedLinearMethod` for
every one of those layers anyway.

### 4. The weight mapper is the same — and for this shard it is a no-op

**This is a correction to A2's scoping, not a confirmation of it.**

The mapper is `Qwen3_VisionTransformer.hf_to_vllm_mapper` at
**`qwen3_vl.py:555-561`**, `orig_to_new_stacked={"attn.q.": ("attn.qkv.","q"), "attn.k.": …, "attn.v.": …}`,
applied in the tower's own `load_weights` at `qwen3_vl.py:886-888`. Identical
text to 0.28.0's, being inside the byte-identical span. The *outer* mapper that
delivers the subtree is `qwen3_vl.py:1763-1769`, `"model.visual." → "visual."`,
with no stacking; the Flash-Next class defines no `hf_to_vllm_mapper` of its
own for this path (`model.py` defines them only at `:389` and `:604`, for the
Model and the CausalLM), so it inherits that one.

**But this checkpoint is already in vLLM's stacked layout, so the mapper never
fires.** Re-derived from the index:

* **0** keys matching `.attn.q.` / `.attn.k.` / `.attn.v.`
* **54** keys matching `.attn.qkv.` — weight and bias across 27 blocks
* header shape `model.visual.blocks.0.attn.qkv.weight BF16 [3456, 1152]`,
  i.e. **3 × 1152**

and `qwen3_vl.py:1756` names the case in its own comment:
`"qkv": ["qkv"],  # For vision tower's already-packed QKV`. The attention module
is `Qwen2_5_VisionAttention`, constructed at `qwen3_vl.py:463-469` with
`prefix=f"{prefix}.attn"`, so `attn.qkv.weight` lands by name.

> **A2's "one wrinkle" — "weights must be mapped on load, not copied verbatim" —
> does not apply to E's shard.** It may still apply to C.2's; **gx10-2 should
> check its own index for `.attn.q.` keys** rather than inherit either answer.
> **The same code handles both cases**, which is why this is a shard difference
> and not a program difference.

Full tower key census, 333 = 27 × 12 + 6 + 3: per block
`attn.{proj,qkv}.{weight,bias}`, `mlp.linear_fc{1,2}.{weight,bias}`,
`norm{1,2}.{weight,bias}`; plus `merger.{linear_fc1,linear_fc2,norm}.{weight,bias}`,
`patch_embed.proj.{weight,bias}` and `pos_embed.weight`.

**The merger's shapes settle the output width** (from the header):
`merger.linear_fc1 [4608, 4608]` → `linear_fc2 [2560, 4608]`. Four merged
patches × 1152 = 4608 → 2560, the LM hidden size. A2 read 4096 → 2560 for Tier
B's 1024-wide tower: **the widths differ, the structure does not.**

### 5. The split after the tower call is the same, and it is not deepstack-guarded

`qwen3_vl.py:2261-2284`, inherited unmodified — neither `model.py` nor
`qwen3_5.py` overrides `_process_video_input`:

```python
if video_input["type"] == "video_embeds":
    video_embeds = video_input["video_embeds"].type(self.visual.dtype)      # :2267-2268
else:
    pixel_values_videos = video_input["pixel_values_videos"].type(self.visual.dtype)
    if self.use_data_parallel: ...                                          # :2273-2277
    else:
        video_embeds = self.visual(pixel_values_videos, grid_thw=grid_thw)  # :2279
# Split concatenated embeddings for each video item.
merge_size = self.visual.spatial_merge_size                                 # :2282
sizes = (grid_thw.prod(-1) // merge_size // merge_size).tolist()            # :2283
return video_embeds.split(sizes)                                           # :2284
```

**Same lines as 0.28.0's `:2282-2284`, and the empty deepstack does not remove
the split.** The brief allowed that there might be no split at all; there is.
Where deepstack *would* have shown is inside the tower, at
`qwen3_vl.py:880-882`, `torch.cat([hidden_states] + deepstack_feature_lists, dim=1)`
— with `deepstack_visual_indexes == []` that list is empty and **the cat is an
identity**. So the tower returns `[rows, 2560]` and the split runs exactly as on
any other checkpoint.

The `use_data_parallel` branch at `:2273` is not taken: `mm_encoder_tp_mode`
defaults to `"weights"` (`config/multimodal.py:180`) and `model.py:866` sets
`use_data_parallel = (mm_encoder_tp_mode == "data")`.

**Arithmetic on this box's own config**: f8 grid `(4,34,60)` → `prod = 8160`,
`// 2 // 2 = 2040` rows × `out_hidden_size 2560` × 2 B = **10,444,800 B →
base64 13,926,400 B = 13.93 MB**, reproducing results 52 A.5's figure from
gx10-1's own `config.json` and matching A2's independent reproduction from Tier
B's.

### What this read does not settle

* **`get_fp8_padded_hidden_size`** (`qwen3_vl.py:156, 612, 838`). The tower
  region is byte-identical, but the helper lives in another module which was
  not hashed against 0.28.0. It is fed `(num_heads, head_dim)` and used only in
  `prepare_encoder_metadata`; on a BF16 unquantized tower it should be inert.
  **What would settle it**: gx10-2 hashing its own source of that symbol
  against the dev build's.
* **Tier B's own `rms_norm_eps` value**, which decides whether the `norm_eps`
  call-site difference is cosmetic or real. **gx10-2 reads its own
  `config.json`.**

## A1 addendum — the mm processor cache, and why `--mm-processor-cache-gb 0` is NOT going into D.3

Read in the same pass, same container discipline, same image.

> **The ruling (planning, 2026-09-20):** `--mm-processor-cache-gb 0` does **not**
> go into D.3 or any recreate under task 53. **Embeds never reach the cache**, so
> the flag cannot touch V's cost, and it cannot explain gx10-2's +2.28 GiB
> either. The only thing it would change is a bench replaying a pixel clip.
> **A change with no effect on the path being built is drift.**

### An embeds input is not cached at all — the bypass is before the lookup

`multimodal/processing/processor.py:1601-1606`:

```python
cache = self.cache
_, passthrough_data = self._get_hf_mm_data(inputs.mm_data_items)
if cache is None or passthrough_data:
    return self._apply_hf_processor(inputs, timing_ctx)
```

`_get_hf_mm_data` (`processor.py:1231-1243`) unions `get_passthrough_data()`
over the items, and the asymmetry is total:

| item class | `get_processor_data()` | `get_passthrough_data()` |
|---|---|---|
| `ProcessorBatchItems` (pixels, `parse.py:132-136`) | `{f"{modality}s": …}` | **`{}`** |
| `EmbeddingItems` (`parse.py:240-244`) | `{}` | **`{f"{modality}_embeds": self.data}`** |
| `DictEmbeddingItems` (`parse.py:331-335`) | `{}` | **`self.data`** |

So **any** embeds item makes `passthrough_data` truthy and the method returns at
`:1606` — **before `get_mm_hashes` (`:1609`), before `_get_cache_missing_items`
(`:1614`), and before `_merge_mm_kwargs` (`:1651`), which is the only writer.**
No hash is taken, no size is accounted, nothing is stored. Results 52 A.5.2's
`get_processor_data() == {}` is one half of this; **the non-empty passthrough is
the half that does the bypassing**, and it puts the cache on the far side of the
work embeds skip.

### The size accounting, and which side of the sender/receiver split this is

Two different P0 caches exist, differing on exactly this point:

* **`MultiModalProcessorOnlyCache`** (`cache.py:356-406`) stores
  `MultiModalProcessorCacheItem` (`cache.py:65-82`) — **the tensors**;
  `get_leaf_size` recurses to `leaf.nbytes` (`cache.py:124-136`).
* **`MultiModalProcessorSenderCache`** (`cache.py:409-471`) stores
  `MultiModalProcessorCacheItemMetadata` (`cache.py:85-107`) — **an
  `int item_size` and the prompt updates, no tensor**; `get_leaf_size` returns
  `leaf.item_size` (`cache.py:126-127`). Its docstring: *"By only storing the
  metadata, we avoid keeping the data itself in memory inside P0."*

**Both charge the full tensor bytes against the 4 GiB budget; only the first
retains the bytes.** Which one runs is decided at `multimodal/registry.py:288-296`:

```python
is_ipc_supported = parallel_config._api_process_count == 1 and (
    parallel_config.data_parallel_size == 1 or parallel_config.data_parallel_external_lb)
if not is_ipc_supported:
    return "processor_only"
return mm_config.mm_processor_cache_type          # default "lru"
```

`_api_process_count` defaults to **1** (`config/parallel.py:382`),
`mm_processor_cache_type` to **`"lru"`** (`config/multimodal.py:163`) →
**`MultiModalProcessorSenderCache`, metadata only on the API server**, with the
tensors in the engine-core process's `MultiModalReceiverCache`
(`registry.py:333-337`, `cache.py:676-726`). The default cap is
`mm_processor_cache_gb = 4` (`config/multimodal.py:152`), per process
(`:156-158`).

### The hypothesis could have survived two ways; the coordinator checked both on this box and neither holds

1. **`--api-server-count > 1`** (or DP > 1 without external LB) would flip the
   type to `"processor_only"` and put full tensors on P0. **`--api-server-count`
   is not passed.**
2. **API server and engine core in one OS process** would put the receiver
   cache's tensors inside the measured RSS. **`ps` shows `vllm` 3695153 as
   parent of `VLLM::EngineCore` 3695673 — two processes.**

**So a metadata-only LRU cannot produce +2.28 GiB, and the processor-cache
hypothesis is refuted for gx10-2's API server.** The named candidate that
remains is **allocator retention**: `apply()` runs on the API server
(results 50 Part A, `renderers/base.py:763`), so the decoded frames, the
processed `pixel_values_videos` and the request bodies all pass through that
process transiently, and CPython does not return freed arenas to the OS.

> **This is an OPEN ITEM for a later brief, not a solved one.** What would
> distinguish it: `sum(nbytes)` over the 36 distinct `mm_hash`es — the same
> quantity `MultiModalCache.get_item_size` computes — against 2.28 GiB; whether
> RSS plateaus near an accounted 4 GiB or climbs past it with more distinct
> payloads; and `make_stats` (`cache.py:463-465`), which reports the LRU's own
> size and beats any inference from RSS.

### What `--mm-processor-cache-gb 0` would actually disable

**All of it, both sides, no lookup and no allocation.** `registry.py:284-286`
returns `None` when `mm_processor_cache_gb <= 0`, and that `None` propagates
through all three factories — `processor_cache_from_config` (`:306-308`),
`processor_only_cache_from_config` (`:320-323`), `engine_receiver_cache_from_config`
(`:333-335`). The processor then holds `self.cache = None` (`processor.py:1138`)
and `_cached_apply_hf_processor` short-circuits at `:1605-1606`. No cache
object, no LRU, no shm buffer — the `mm_processor_cache_gb * GiB_bytes` data
buffer at `cache.py:492` / `:749` belongs to `mm_processor_cache_type == "shm"`,
not the default, and is unreachable once the type resolves to `None`.

It also **does not enter the computation-graph hash**: `mm_processor_cache_gb`
is absent from `MultiModalConfig.compute_hash`'s factors
(`config/multimodal.py:475-483`, which lists only `mm_encoder_attn_backend`,
`mm_encoder_tp_mode`, `mm_encoder_attn_dtype`, `mm_encoder_fp8_scale_path`,
`mm_device_do_normalize`) — the same property that cleared `--enable-mm-embeds`
for the 07:40Z recreate. Its only other readers in the tree are the five cache
constructors named above.

### The voice path, verified rather than reasoned

**A text-only turn never reaches the cache, because it never reaches the
multimodal processor at all.** `inputs/preprocess.py:143-151` (tokens) and
`:168-181` (text) both read:

```python
if multi_modal_data := parsed_content.get("multi_modal_data"):
    inputs = self._process_multimodal(...)
else:
    inputs = tokens_input(prompt_token_ids)
```

`_process_multimodal` (`preprocess.py:90-107`) is the only route into
`BaseMultiModalProcessor.apply()` (`processor.py:1827`), which is the only
caller of `_cached_apply_hf_processor` (`:1848`). A turn with no
`multi_modal_data` takes the `else` and the cache is not touched, hit or miss.
**So the flag would cost a text turn nothing — that is read from the branch, not
inferred from the absence of multimodal items.**

**The caveat that keeps it out of D.3 anyway**: safe for voice is not free on
the clip path today. The pixel `video_url` path *does* hit that cache, and
results 50 Part A measured six byte-identical repeat clips returning in
0.456–0.485 s because of it. SEV never repeats a clip, so the production hit
rate is zero — but **a future bench that replays one clip will get slower**, and
that is the only behaviour the flag would change under task 53.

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


## D.2 — the two patches

**Written 2026-09-20T09:33–10:26Z**, on gx10-1, committed at `77a652e` (the
pair), `45e80ba` (the tenth-site reasoning moved to the call sites) and
`44b8230` (the amendment). **D.2 writes files only**: nothing was built, nothing
was started, and no request was sent to `:18300`. The build and the recreate are
D.3.

What is committed is three files in `deploy/` —
`qwen38-flash-video-embeds-chat-utils.patch`,
`qwen38-flash-video-embeds-qwen2-vl.patch`,
`qwen38-flash-video-embeds.Dockerfile` — plus the `deploy/README.md` entry.
**Those files carry the derivations, site by site, and are the thing to read;
this section records the rulings and the measurements and points at them.**

### The shape: two files, two sha256 guards, a COPY-only overlay

| | `chat_utils.py` | `qwen2_vl.py` |
|---|---|---|
| path under `${SP}` | `vllm/entrypoints/` | `vllm/model_executor/models/` |
| bytes | **74,945** | **61,853** |
| sha256 | `e77285d290ec…` | `a69fc5b564f3…` |
| lines | 2,057 | 1,758 |
| change | the `video_embeds` content part | one dict key |

Both files live only inside the image — `~/Repos/qwen3.8-Flash-DGX` carries no
vLLM sources at all, vLLM arrives prebuilt at
`/usr/local/lib/python3.12/dist-packages` — so the change lives in this repo as
a patch applied at image build, which is also what keeps the read-only clone
read-only.

**Both guards are re-checked in the same `RUN`, both before either patch is
applied, and either mismatch fails the build.** That ordering is the point: a
build that applied one patch to a matching file and the other to a moved one
would produce an image that imports and mis-serves. The `RUN` is
`sha256sum` twice, then `patch -p1` twice, then an in-build `ast.parse` of both
files; the Dockerfile is otherwise COPY-only, with no apt, no pip and no
network. `-p1` and not the PLE overlay's `-p2`, because these diffs' paths start
`vllm/` and `${SP}` is the directory that contains it.

The second patch is one key — `"timestamps": "metadata"` in
`Qwen2VLMultiModalDataParser.embedding_fields["video"]`, twelve inserted lines
and one deleted — and it is a hard requirement rather than a nicety:
`qwen3_vl.py:1507-1511` indexes `timestamps` unconditionally and asserts its
length against `grid_thw[0]`, and for an embeds input the block that would have
computed them is skipped. Without the key the request dies with a `KeyError`
deep inside prompt-update; with it, `embedding_field_sets` makes the field
required and `DictEmbeddingItems.__init__` refuses the body at the boundary.
It goes in the qwen2 file for a qwen3 model because
`Qwen3VLProcessingInfo.get_data_parser` returns `Qwen2VLMultiModalDataParser`.

**One count in the committed prose is stale and the diff body is the
authority.** The chat_utils patch's header, `44b8230`'s message and the
`deploy/README.md` entry all say **331 insertions**; `git apply --numstat` on
the committed file reads **362 insertions, 0 deletions** across thirteen hunks,
and the hunk headers agree (old 78 lines, new 440). The earlier figures — 114 at
`77a652e`, 129 at `45e80ba`, 331 at `44b8230` — are each a revision behind their
own diff. Nothing else in the header depends on the number.

### The tenth site, and the ruling that it is not taken

`MediaConnector` has `fetch_image_embedding` / `_async` and
`fetch_audio_embedding` / `_async` and **no video twin**
(`media/connector.py:589-637`), so a literal transcription of the existing
shape needs a **third file**. Both implementations call
`fetch_image_embedding[_async]` instead, and the reasoning sits at both call
sites rather than only in the header:

* it is `ImageEmbeddingMediaIO().load_base64("", data)` and nothing else — a
  base64 → tensor decoder with **no image semantics** (its own docstring is
  already wrong about the "URL");
* that IO takes a `torch.save` payload **or** a raw `.npy`
  (`media/image.py:134-151`), a strict **superset** of `AudioEmbeddingMediaIO`
  (`media/audio.py:316-340`), which is torch-only;
* it lives on the **base** `MediaConnector`, which is registry-loaded and
  pluggable (`MEDIA_CONNECTOR_REGISTRY.load(envs.VLLM_MEDIA_CONNECTOR, …)`), so
  a replacement connector still carries it where a method added to the stock
  class would not.

**The deciding argument was cost: a third sha256 guard for eight lines.** The
header records the alternative in full, so taking it later is a lookup and not a
re-derivation — `media/connector.py`, sha256
`b368a50c80d8fe01…`, 637 lines, the addition copied from `:589-612`.

**This is a local economy and not a claim about upstream.** The guard cost that
decides it is an artefact of patching a prebuilt image we do not control. Sent
upstream, **the literal shape is the right one**: a pull request should add
`fetch_video_embedding` / `_async` beside its image and audio twins, where there
is no guard to pay for, and rewrite these two call sites onto it. The same
header records a second upstream-correct choice not taken here — the chokepoint
every embeds input passes is `DictEmbeddingItems.__init__`, not `chat_utils`.

### The amendment, which is the substance

The first three revisions were a transcription of the image-embeds part. gx10-2
then applied the 0.28.0 twin and a malformed request **took EngineCore down for
137 s** (C.1). `44b8230` is the answer to that, and it is three changes.

**The grammar is dict-only.** `video_embeds` + `video_grid_thw` + `timestamps`,
each a base64'd `torch.save` tensor, one content part per video. **The bare
base64 string form that `image_embeds` and `audio_embeds` accept was REMOVED,
not guarded**, because it is the shape a careless sender reaches for and it is
the one that kills the engine: a 2-D tensor fails `parse.py:626-627`'s `ndim ==
3` test, falls through to the raw-video path and dies at `video.numpy()` on
BF16, while a 3-D one is taken as embeddings and raises in
`tensor_schema.py`. **Fewer paths beats a guarded path.** What remains where the
branch was is a boundary rejection — a non-dict raises `VLLMValidationError` at
the parser, before the connector is called and before anything is added to the
tracker — which is a check that *can* fail, since a caller sending
`"video_embeds": "<base64>"` takes it.

**The shape is BUILT, not detected.** `_get_video_embeds_data` cats along dim 0,
makes an `(N, 3)` grid and one timestamp sequence per item, with no detection and
no `except` clause. It replaces the route through `_merge_embeds` →
`_detect_field`, which **guesses** the field from the tensors: for a single 2-D
video embedding the `ndim == 3` test fails, the all-same-shape test passes, and
the guess is `MultiModalBatchedField`, **whose reduce stacks the tensor to rank
3**. `_merge_embeds` then corrects that guess inside a `try/except Exception`
that **logs and falls back**, so **a failing correction sends rank 3 to
EngineCore**, where a `ValueError` is not a 400 but a dead engine. A fallback
that reports success while producing the wrong shape is worse than one that
raises, and the header says so where a future reader will meet `_detect_field`
and wonder why video goes around it. `_get_embeds_data` and `_merge_embeds`
themselves are **left untouched** — image and audio bare-string parts still
reach them, checked by reading rather than assumed.

**And there is a validator at the API boundary.**
`_validate_video_embeds_item` runs in the API-server process, before the request
is admitted, and every failure is a `VLLMValidationError` → **HTTP 400** naming
`video_embeds`. It exists because a malformed embeds request is otherwise not a
rejected request but an engine outage, and on this box the engine is the robot's
brain.

### Seven of eight conditions survive, and the eighth is dropped as unreachable

gx10-2 saw eight conditions each fail once as a 400, and a ninth arm pass.
**Seven are kept here:** `ndim == 2`; the hidden width; `dtype` in
(`bfloat16`, `float16`); `video_grid_thw` present; rows ==
`prod(grid) // merge_size**2`; `timestamps` present; `len(timestamps)` == grid
`T`.

**The eighth — refusing a bare base64 tensor — is dropped**, because with the
string form gone a bare tensor cannot be constructed through this content part
at all: the only value the connector is ever called on is a dict's. **Writing it
would be a check that cannot fail, which reads as coverage.** The protection it
gave is now structural. (gx10-2 kept theirs and labelled it unreachable instead;
both boxes record the choice rather than letting a count stand unexplained.)

**Three further checks are labelled reachable-in-principle rather than
seen-to-fail**, which is a different claim from the seven:

* the decoded item lacks a `video_embeds` key — a caller error, since the caller
  chooses those keys;
* the decoded value is not a tensor, and the grid is not a tensor — **the stock
  `ImageEmbeddingMediaIO` returns a tensor or raises**, so with the stock
  connector neither can trip. They are reachable only because `MediaConnector`
  is registry-pluggable — **the same property that justified reusing
  `fetch_image_embedding` above.**

One more is kept though it is unreachable *for this engine's model*: the
`spatial_merge_size is None` refusal. This checkpoint reads **2** (A1), so it is
never None here, but `chat_utils.py` is model-generic and condition 5 cannot be
computed without it. It is recorded as what it is rather than counted among the
seven.

### The width, and why it is not `get_inputs_embeds_size()`

The accepted width is

```
out_hidden_size × (1 + len(deepstack_visual_indexes))
```

read off `model_config.hf_config.vision_config` in the code path, with
`get_inputs_embeds_size()` left only as the fallback when a config has no
`out_hidden_size`. Revisions 4 and 5 used the accessor on the argument that it
is what `_detect_field` calls, so validator and detection could not drift apart.
**The argument was turned around: this amendment removes `_detect_field` from
the video path, so the anchor is gone.** What defines a valid width is the
receiver's own split by `[visual_dim, multiscale_dim]` (`qwen3_vl.py:2872-2879`,
the two dims at `:1820-1821`), whose sum is exactly that product — the same
product the tower sets on itself at `:594-596` and returns at `:880-884`, under
a comment reading `# [seq_len, hidden_size * (1 + depth_of_deepstack)]`. The
accessor would reject every valid request on any model with deepstack levels.

For this checkpoint, read from the config the **live container** is pointed at
(the path taken from `docker inspect`, not from A1 and not from gx10-2):
`out_hidden_size` **2560**, `deepstack_visual_indexes` **`[]`**,
`spatial_merge_size` **2**, `text_config.hidden_size` **2560**, no
`projection_dim` or `projection_size` at either level. Product 2560; accessor
2560. **The two agree here only because the list is empty** — that is what makes
`1 + len(…)` equal 1 — and the code now takes the side that stays right when it
is not. That is D11.

### D1–D11 — the divergences from gx10-2's pair, and where they stand

Every site was located in **our** image's file by content, never by their line
numbers. The hunk headers drifted, and the drift is worth keeping because it is
what the line numbers in either header mean:

| site | 0.28.0 | dev build | drift |
|---|---|---|---|
| TypedDict insert point | `:162` | `:178` | +16 |
| content-part union | `:323` | `:324` | +1 |
| `ModalityStr` literal | `:414` | `:415` | +1 |
| after `_merge_embeds` | `:509` | `:509` | 0 |
| mixing guard | `:755` | `:755` | 0 |
| `mm_data` / `mm_uuids` | `:772` | `:786` | +14 |
| abstract parser | `:910` | `:934` | +24 |
| sync parser | `:1019` | `:1045` | +26 |
| async parser | `:1201` | `:1238` | +37 |
| `_VideoEmbedsParser` | `:1474` | `:1475` | +1 |
| `MM_PARSER_MAP` | `:1500` | `:1501` | +1 |
| uuid / missing-type path | `:1592` | `:1599` | +7 |
| content-part branch | `:1770` | `:1774` | +4 |

The behavioural divergences matter more, and the patch re-diffs them against
gx10-2's **newest** pair at the time of writing, `8056ce8`, rather than the
`0a851f8` this was first ported from:

| | what it is | at `8056ce8` |
|---|---|---|
| D1 | a doubled `@abstractmethod` before their `parse_video_embeds` | still stands |
| D2 | sync parser was three bare `if`s, leaving `placeholder` unbound | **fixed there** |
| D3 | their non-dict raises at materialisation; ours raises eagerly, before the tracker add | **narrowed to timing** |
| D4 | a list-of-tensors branch nothing on our path can enter | **fixed there** |
| D5 | `_get_video_embeds_data` takes `mm_processor` and never uses it | still stands |
| D6 | validator body is dict-only but its signature still annotates the tensor-or-dict union | **partly fixed** |
| D7 | `grid_2d.ndim != 2 or grid_2d.shape != (1, 3)` — the first disjunct can never decide, `torch.Size` being a tuple subclass | still stands |
| D8 | the five annotations narrowed, but the TypedDict **docstring** still offers "a single base64 string" | **partly fixed** |
| D9 | they place every video site **before** its audio twin; we place ours after | still stands |
| D10 | their `media/connector.py` comment cites the sync range only | still stands |
| D11 | the hidden width | **converged** |

**Two of those statuses have since moved, and the committed record says where.**
`2fa3f1b4` ("the encoder-only tower runs, and four findings from gx10-1 are
fixed") closes **D1, D3 and D7** — and the docstring half of D8 — with an
announced Tier B restart at 10:20:55.564Z; `9dfaeb01` closes **D5**, the
signature half of **D6**, and **D10**, whose comment now cites `:589-599` and
`:600-613` for the two methods. Re-read against this repo's current tree,
**D9 alone still stands**: their `MM_PARSER_MAP` entry and content-part branch
are still ahead of `audio_embeds`, which is cosmetic and was listed as such.
Their own commit also records the mirror of our eighth-condition ruling: they
keep the non-dict entry guard and **label it unreachable**, on the ground that
keeping a check that cannot fail without saying so is how a count becomes wrong.

> **One correction to the brief this was written from**, which named `63a5b4b`
> for those four fixes. No such commit exists in this repo; the commit that
> carries them is **`2fa3f1b4`**, and it is the one quoted above.

Separately, the parser line numbers the D.2 brief quoted — tracker `:763`, sync
parser `:1181`/`:1204`, async `:1365`/`:1388` — **match nothing in our base
file**; at those lines we have a bare `)`, a `partial(…)` argument, a `def
parse_audio_embeds(`, an `except OSError` and a blank line. Ours are the tracker
assignment at `:548`, the sync class at `:945` and the async at `:1100`. The
brief's substance was right and is what the patch already did: no new parameter
is needed, because `self.model_config` is on both parsers and
`parse_video_embeds` uses it one line earlier for the `--enable-mm-embeds`
check.

### The verification, and the limit it stops at

Applied to a **copy on `/dev/shm`**, never to the image and never to a clone:
`patch -p1` dry-run and real apply both clean, **no `.orig` and no `.rej`**, the
patched file `diff`-identical to the intended one, and `ast.parse` clean.
`_get_embeds_data`, `_merge_embeds` and `_detect_field` were confirmed
byte-identical after patching, **compared by content rather than by line range**
— a fixed-offset comparison across this file reports a false difference, because
the patch shifts everything below `:509`.

**The Dockerfile's two guards were seen to fail all three ways** — chat_utils
moved, qwen2_vl moved, both moved — and they were exercised by **extracting the
`RUN` body from the Dockerfile itself** and joining it the way docker joins
continuations, rather than by retyping the commands into a shell, so what was
tested is the text that ships.

**The honest limit, recorded in the patch header before D.3 ran:** `ast.parse`
is a syntax check, not a behaviour one, and nothing here had been imported by a
Python that has torch. **The conditions were seen to fail as 400s on gx10-2's
0.28.0 build, not on ours** — this file's validator is a port, not that code.
That limit is closed in one direction by **F.0**, which executed the client-side
copies of all eight conditions under a Python with torch on this box; it is
still true that no *failing* request has been sent to this engine.

### The control-flow test, and it was seen to fail first

`bench/53/gx10-1/D2-parser-controlflow-test.py` extracts both
`parse_video_embeds` bodies and `_video_embeds_with_uuid_async` from the patched
file with `ast` and executes them against stubs — no torch, no vLLM, no engine —
together with the **real** `_validate_video_embeds_item`, under a stub `torch`
whose `Tensor` type nothing matches. Eight inputs each: `None`, a well-formed
dict, a `str` (the removed bare form), `int`, `list`, `bytes`, `{}`, and a dict
missing `video_embeds`.

**Both parsers behave identically: only `None` and a well-formed dict reach the
tracker; every other type raises `VLLMValidationError` with
`param='video_embeds'`; no unbound name and no 500.** The `str` case takes the
message naming the object form, which is the condition planning attached to
dropping the eighth check.

**The harness was seen to fail before it was trusted.** With our sync `else:
raise` deleted — which is exactly gx10-2's `0a851f8` shape, D2 — it reports
`*** UNBOUND NAME ***` for `str`, `int`, `list` and `bytes` and exits 1, against
exit 0 for the real file. Two harness faults were found the same way and fixed:
an unbound coroutine attribute, and passing `self` twice to an already-bound
method. **Both were the instrument, not the code.**

### The vendor package is a blind spot, and there is no third guard

This engine's model class is **not** under `model_executor/models/`:
`registry.py:609-612` maps `Qwen4ExpForConditionalGeneration` to
`vllm/models/qwen3_8_flash_next/nvidia/model.py:820`, a top-level
`vllm/models/` package, which inherits `qwen3_5.py:460` → `qwen3_vl.py:1734`
(A1). **Neither sha256 guard looks at that package**, so an image whose vendor
package moved would still build.

It is recorded as a known gap rather than closed, and **the dependency was
checked rather than left on trust**: the validator's model-dependent lookups are
`model_config.hf_config.vision_config` (the checkpoint's own `config.json`) and,
as a fallback only, `model_config.get_inputs_embeds_size()` in
`config/model.py`; the data parser it feeds is `Qwen2VLMultiModalDataParser` in
`model_executor/models/qwen2_vl.py`, **which is guarded**. Nothing in the
amendment reads the vendor package. A reader can check that for themselves,
which is the point of writing it down.

## D.3 — the build and the recreate

**Done 2026-09-20T09:38–09:57Z**, on gx10-1, clocks this box's own `date -u`.
The image was built, verified by reversing it, and the live engine container
`qwen38-flash` was recreated onto it. **Nothing was sent to `:18300` by this
part**; every figure below comes from `docker image inspect`, `docker inspect`,
`docker history`, `docker logs` and the ledger at
`~/.local/share/hexapod/hexapod.db`.

**What is verified here is that the patched image serves the OLD path exactly
as the unpatched one did.** The new `video_embeds` grammar is **not** exercised
on this box and D.3 does not claim it works; the reason is in the last
subsection, and it is a good one.

### The `patch` binary, re-probed before the build was trusted

D.2's header cites the PLE overlay's probe from nine days ago. That is accurate
about provenance, which is exactly why it needed re-checking against the image
the build would actually use. Read today out of `qwen38-flash-dgx:latest` by a
throwaway container that was **created and never started**, with the files
listed **out of the `docker cp` tar stream** so nothing landed on disk at all,
and the container removed:

| | |
|---|---|
| `/usr/bin/patch` | present, **198,936 B**, dated 2024-04-08 |
| `/bin/patch` | the same, an inode-sized twin |
| `/usr/bin/sha256sum` | present, **67,896 B** |
| `/usr/bin/python3` | a symlink to `/etc/alternatives/python3` |

So the Dockerfile's three tools — `sha256sum` for the guards, `patch` for the
hunks, `python3` for the `ast.parse` — are all in the base, and the build needed
to install nothing.

### The build

```
docker build --pull=false -f deploy/qwen38-flash-video-embeds.Dockerfile \
             -t qwen38-flash-dgx:video-embeds deploy/
```

Started and finished **09:38:54Z**, wall time **0.431 s real**, build context
transferred **29.14 kB**. Both sha256 guards passed against the live base; both
patches applied (`patching file vllm/entrypoints/chat_utils.py`, `patching file
vllm/model_executor/models/qwen2_vl.py`); the in-build `ast.parse` printed
`video_embeds patch: both files parse OK`. The result is
`sha256:e7849da200dea415c5acc67e7b10f0db02377335a95a9ae0ac34a45b2269e377`, and
`docker image inspect --format '{{.Created}}'` re-reads **09:38:54.820Z**.

### The measured layer size — the number planning asked for

The new image has **61 layers to the base's 58**, and the **58-layer prefix is
byte-identical**, compared by `RootFS.Layers` rather than by size:

```python
la == lb[:len(la)]   # True
```

The three added layers, from `docker history --no-trunc`:

| layer | size |
|---|---|
| `COPY …-chat-utils.patch` | **22.5 kB** |
| `COPY …-qwen2-vl.patch` | **6.5 kB** |
| the `RUN` that guards, patches and parses | **144 kB** |

`docker image inspect .Size`: base **20,695,524,038 B**, new
**20,695,696,570 B**, **delta 172,532 B**.

**`docker images` prints `20.7GB` for both, because it rounds**, and that is the
figure a reader will see. It hides the whole point of the overlay shape: the
23 GB of weights and runtime are one set of shared layers on disk, and this
build added **168 KiB** on top of them.

### The image was verified by REVERSING it, not by trusting the build log

Both patched files were read back out of `qwen38-flash-dgx:video-embeds` by the
same throwaway-container pattern onto `/dev/shm` — `chat_utils.py` **81,059 B**,
`qwen2_vl.py` **62,475 B** — and `patch -R -p1` applied with the two committed
patch files. They land **exactly** on the base hashes

```
e77285d290ec7ad0fd8aaff8bcccfa9be3e77ff7fd355a1fb4b77bae0e8686e1   chat_utils.py
a69fc5b564f3670547f690ee3201465b053a8cf81313b2a87c6a6306237ba925   qwen2_vl.py
```

with **no `.orig` and no `.rej`** beside them. So the image contains exactly the
committed patches applied to exactly the verified base — established from the
artefact, not from the log line that claims it. `Shmem:` read **420,936 kB**
before and **420,936 kB** after; the copies were removed.

### The gate

Read in the same tool call as the action, with a non-zero control beside it.
**190 `runs` rows in 24 h** is the control; over the six hours to the recreate
the newest row per `run_id` was:

```sql
WITH n AS (SELECT run_id, state, ts,
                  ROW_NUMBER() OVER (PARTITION BY run_id ORDER BY ts DESC) rn
           FROM runs
           WHERE ts >= '2026-09-20T03:41:23Z' AND ts < '2026-09-20T09:41:23Z')
SELECT state, count(*) FROM n WHERE rn = 1 GROUP BY state;
-- FINAL|7   ERROR|2
```

**7 FINAL and 2 ERROR, no PENDING and no STREAMING.** The last turn of Ryan's
was **08:16:23.101Z**, **85 minutes** before the recreate. The tree was clean at
`1c06503` and pushed (`origin/main` reads the same commit).

**The two ERROR rows are not new and are not ours to explain twice.** They are
`07:29:09.477Z` and `07:33:50.720Z`, both
`TierUnavailable: tier a dropped the connection: ReadError('')`, and both fall
inside the **07:29:08Z loopback recreate's own reload** — that outage's cost,
already recorded, not this one's.

### The recreate, and why the dry run reading IDENTICAL is the correct answer

`deploy/qwen38-flash-recreate.sh` was run with
`IMAGE=qwen38-flash-dgx:video-embeds` and
`IMAGE_ID_EXPECTED=sha256:e7849da200de…`. It began **09:41:23.253Z**, the
container started **09:41:26.456Z**, and the script returned **09:41:34.736Z** —
**11.5 s**, of which **8 s** is the script's own `sleep 8` before it checks the
container is alive.

**The dry run diffed to IDENTICAL**: engine args identical, run-supplied env
identical, published port identical. That is right rather than alarming. The
loopback recreate at 07:29Z had **already** moved the port to `127.0.0.1` and
appended `--enable-mm-embeds`, so **this is an image-only recreate and the
check cannot see the tag** — the tag is not in the argv. The script's closing
expectation text had been written for the loopback recreate and would now have
read as drift; it was rewritten at `1c06503` to name both cases before the
script was run.

### What `docker inspect` says after

| field | reading |
|---|---|
| `Args` | **identical, 34 entries** |
| `Config.Env` | **identical, 37 entries** |
| `Binds` | identical, `/var/tmp/hf-qwen28:/hf` |
| `Config.Image` | `qwen38-flash-dgx` → **`qwen38-flash-dgx:video-embeds`** |
| `.Image` | `sha256:92f31d96618b…` → **`sha256:e7849da200de…`** |

**Those last two are the only fields that moved.**

**The loopback bind held through the recreate.** `PortBindings` reads
`{"8000/tcp":[{"HostIp":"127.0.0.1","HostPort":"18300"}]}`, and `ss -ltn` shows
exactly

```
LISTEN 0      4096       127.0.0.1:18300      0.0.0.0:*
```

with **no `0.0.0.0:18300` and no `[::]:18300`**.

> **A stated uncertainty is retired.** `HostConfig.SecurityOpt` came back as
> `["label=disable"]` **without the script passing it**. The script predicted
> this and explicitly marked it NOT CONFIRMED BY EXPERIMENT; it is now confirmed
> by experiment. The daemon re-derives the option from the GPU device request,
> so a recreate that does not pass it still gets it, and the field is not drift.

### The engine's own start line

From `docker logs -t qwen38-flash`, this container's whole life beginning
09:41:34.827Z:

| | |
|---|---|
| version | **`0.1.dev20073+g8e685d198`** — the same build A1 read out of the base image |
| `enable_mm_embeds` | **`True`**, present in the logged `non-default args` dict |
| weights | 206 safetensors shards |
| encoder cache | *"Encoder cache will be initialized with a budget of **16384** tokens"* at 09:51:00 |
| init engine | *"(profile, create kv cache, warmup model) took **112.02 s** (compilation: 33.12 s)"* at 09:52:47 |
| multimodal warmup | *"completed in **13.501 s**"* at 09:53:01, and a readonly warmup in 0.729 s at 09:53:02 |
| ready | `Application startup complete.` at **09:53:02.682Z** |

**The 16384 encoder-cache budget is the same figure this box logged before**, so
the patch did not move it — with the caveat that a recreated container takes its
predecessor's logs with it, so the comparison is against this box's **own
earlier records** (`bench/03/logs/vllm-a-step8.log`,
`bench/05/logs/vllm-a-step7-nospec-045.log`, both `16384`), not against the
container that was replaced.

> **A correction to the figure this section was briefed with.** The coordinator's
> notes give `Application startup complete` as **09:53:16Z**; docker's own
> timestamp on that line reads **09:53:02.682Z**. 09:53:16.835Z is the first
> `jit_monitor.py:141` Triton JIT warning from EngineCore, a different line
> fourteen seconds later. Every interval below is computed from 09:53:02.682Z.

### The brain's first warm succeeded

The gateway's Tier A `stream_turn` probe fires about every two minutes, and the
ledger's `model_gateway` rows are **double-JSON-encoded** — a plain
`json_extract(json,'$.tier')` returns NULL on every row and reads exactly like
"no rows matched". The working decode, with a non-zero control beside it:

```sql
SELECT json_extract(json_extract(json,'$'),'$.tier') AS t, count(*)
FROM ledger WHERE source='model_gateway'
  AND ts >= '2026-09-20T07:41:23Z' AND ts < '2026-09-20T09:41:23Z'
GROUP BY t;
-- a|115   b|29   embed|9     (the two hours BEFORE the recreate: the control)
```

Over the recreate window that same decode gives:

| ts | tier | total_ms | error |
|---|---|---|---|
| 09:42:58.118Z | a | 1.948 | `TierUnavailable` |
| 09:44:58.159Z | a | 1.340 | `TierUnavailable` |
| 09:46:58.235Z | a | 5.703 | `TierUnavailable` |
| 09:48:58.280Z | a | 1.343 | `TierUnavailable` |
| 09:50:59.535Z | a | 2.115 | `TierUnavailable` |
| 09:52:59.564Z | a | 1.307 | `TierUnavailable` |
| **09:55:14.584Z** | **a** | **14,934.237** | **none** |

The six failures run **1.3–5.7 ms**, which is a connection refused at once, not
a timeout — the shape you want while a container has no listener. **The first
probe after startup, 09:55:14.584Z, came back with no error and total_ms
14,934.237: a real generation through the patched image.** The next one,
09:57:15.990Z, returned in 1,272.638 ms.

### SEV's describe on the old pixel path still works

During the reload SEV logged **60 `sev_dropped`**, every one with
`reason: call_failed`, from 09:41:48.091Z to 09:52:57.658Z, and **11
`sev_silent`** — the last at 09:52:33.739Z reporting **675.394 s** silent
against a **75.0 s** threshold, `last_error`
`ConnectionResetError: [Errno 104] Connection reset by peer`.

Then `sev_recovered` at **09:53:22.604Z**, **19.9 s after startup complete**,
with `silent_s 0.0`, `describes 3728`, `emits 753`.

And at **09:53:50.065Z** a real `sev_event`, id `sev_fd8e80db1fdc`: a **3.99 s**
motion-triggered clip (onset 09:53:42.168Z, end 09:53:46.158Z, 8 frames at
2.0 fps, 282,642 B), text *"Lifts right hand to touch his glasses."*, `doing`
*"Sitting shirtless at a desk, looking at a computer monitor."*, actor **Ryan**
at confidence **0.8078** from `room_now`, `tier a`, `call_ms 3554.82`.

**That is a multimodal describe going through the patched image and coming back
with a correct description of the room.** It is the old `video_url` pixel path,
which is precisely what D.3 set out to show unharmed.

### Orphan check: 0

```sql
WITH n AS (SELECT run_id, state, ts,
                  ROW_NUMBER() OVER (PARTITION BY run_id ORDER BY ts DESC) rn
           FROM runs
           WHERE ts >= strftime('%Y-%m-%dT%H:%M:%SZ','now','-12 hours'))
SELECT state, count(*) FROM n WHERE rn = 1 GROUP BY state;
-- FINAL|21   ERROR|3
```

**Zero newest-per-`run_id` rows in `PENDING` or `STREAMING`**, against a
**control of 24** such rows in the window — so the zero is an answer and not an
empty filter. `runs` rows written since 09:41:23Z: **0**. No voice turn was
attempted during the window, so **no turn was lost**; the cost was paid entirely
in the 60 dropped describes.

### The window to write down is the twelve minutes, not the eleven seconds

**09:41:23.253Z to 09:53:02.682Z is 11 m 39 s.** The container itself was down
for seconds. What the robot felt was the engine paging a **123.20 GiB**
checkpoint across **206 shards** and re-warming, and the loader says so in its
own words:

> *Auto-prefetch is disabled because the filesystem (EXT4) is not a recognized
> network FS (NFS/Lustre) and the checkpoint size (123.20 GiB) exceeds 90% of
> available RAM (35.25 GiB).*

**No latency claim attaches to this recreate.** `VLLM_PLE_MMAP_PREWARM=0` and
the n-gram table is file-backed, so a restart neither warms it nor evicts it;
any speed-up or slow-down read after this window belongs to something else.

### One note on the measurement environment

Two background readiness-waiters armed for this window were **killed by the
Claude Code harness for system memory pressure** while the checkpoint paged in
(`MemAvailable` fell to about 23 GB, `Buffers` to 20,652 kB). This is the known
harness behaviour on this box — page-cache growth reads to it as memory
pressure. **The container was `running` with `OOMKilled=false` throughout**, and
the kills were the harness's, not the engine's. A later reader should not read
"killed" here as an engine event.

### The new grammar has NOT been exercised on this box, deliberately

**D.3 does not claim the `video_embeds` part works.** No request carrying
`video_embeds` was sent to `:18300`, not even a malformed probe, and the reason
is a measurement the other box made while this recreate was in flight.

gx10-2 ran the equivalent patch on vLLM 0.28.0 (their `6db2e9e`) and sent one
`video_embeds` request carrying a **bare 2-D tensor**. **The patch itself
worked** — the part parsed, base64-decoded and `torch.load`ed. **Then the engine
died**: a `ValueError` in `utils/tensor_schema.py`, *"video_embeds has rank 3 but
expected 2"*, raised inside **EngineCore**, `EngineDeadError`, the unit
inactive, a **137 s unplanned outage on Tier B at 09:45:57Z**, and
`Restart=on-failure` did **not** recover it (`NRestarts` 0; a manual
`reset-failed` was needed).

Their diagnosis is a contradiction between two files: `parse.py:626-627` treats
a bare tensor as embeddings **iff `ndim == 3`**, while the model's schema
declares `video_embeds` as `TensorShape("nf","hs")`, **ndim 2**. A bare tensor
cannot satisfy both, so only the list branch at `parse.py:628-629` — **a list of
2-D tensors** — can get through.

> **Planning's instruction, recorded here as the reason for the boundary:** hold
> D.3's verification to the **old path only** — argv, bind, start line, brain
> warm, SEV's pixel describe, orphan — and send no `video_embeds` request to
> `:18300`.

A separate read of **this** build's own `parse.py` rank test and schema is under
way, and the shape fix will arrive as a **D.2 amendment**: wrap the decoded 2-D
tensor in a one-element list at the grammar, and validate rank, hidden width,
row count against the grid, and dtype **at the API server**, so a bad payload is
a 400 and never an outage. **That fix is not done, and nothing in this section
should be read as though it were.**

### What D.3 established, and what it did not

**Established:** the Dockerfile builds against the live base in 0.431 s and adds
**172,532 bytes** in three layers over a byte-identical 58-layer prefix; the
image reverses cleanly onto the two verified base hashes with no `.orig` and no
`.rej`, so it contains exactly the committed patches on exactly that base; the
live engine was recreated onto it at a clean gate with **`Args` and
`Config.Env` identical to the byte**, the loopback bind intact, and
`enable_mm_embeds: True` in its start line; `SecurityOpt` is re-derived by the
daemon, which retires an uncertainty the script had marked untested; and the old
pixel path came back whole — the brain's first Tier A warm generated, and SEV
produced a correct multimodal description of the room thirty-three minutes
before this was written. The cost was **11 m 39 s** of reload, **60 dropped
describes**, and **zero turns**.

**Not established:** that the `video_embeds` grammar works. It has not been
sent a single request on this box. gx10-2's equivalent patch parsed a bare 2-D
tensor correctly and then killed their engine on a rank check downstream, and
until that shape question is settled in a D.2 amendment, the only claim D.3
supports is that **the patched image serves the old path exactly as the
unpatched one did**.

## D.4 — serving the tower payload to gx10-2

**Done 2026-09-20, around 10:09–10:15Z**, on gx10-1. The manifest is
`bench/53/gx10-1/tower-xfer-MANIFEST.sha256`, committed at `fc3b93b`; the
receiver's side is Part E. **`bench/53/clip-ledger.md` has nothing to do with
this transfer** — it tracks which engine has burned which clip, and no clip was
sent here.

### What was served, and why one shard is the whole tower

**The vision tower is not spread across the checkpoint.** Of the **296,775**
tensors in `model.safetensors.index.json`, all **333** whose names begin
`model.visual.` live in **one** shard, `model-bf16-00001.safetensors`,
**1,147,969,496 B**. That shard carries **397** tensors in total: the 333 visual
ones plus **64 language-model tensors** — 61 under
`model.language_model.layers`, 3 under
`model.language_model.hyper_connection_mixer` — **which come along because the
shard is a byte range of the original checkpoint and not a tower export.**

**Nothing was re-packed.** The file served is the checkpoint's own shard, byte
for byte, so its sha256 stays checkable against this box's snapshot at any later
date. Extracting 333 tensors into a smaller file would have been a new artefact
with a hash that means nothing outside this transfer.

**The index was served whole** — **34,290,809 B** — so the receiver could see
for itself which shard holds a tensor rather than taking this box's header on
trust. It names shards that were **not** served (00010, 00011, 00012); that is
expected, since they hold no `model.visual.` tensor, and it is visible in the
file rather than asserted here.

With it went **ten config files**, `cp -L` dereferenced out of the snapshot, no
weights, no `*.safetensors*`, no `.bf16.bak`, no symlinks in the copy — **the
same ten Part H served**. Twelve files in all.

### The cross-check that fell out of reusing Part H's set

**All ten config hashes are byte-identical to
`bench/50/gx10-1/render-xfer-MANIFEST.sha256`**, committed 2026-09-19 for Part
H. That is not decoration and it was not free to fake: it is an independent
check that **neither this box's `sha256sum` nor the snapshot moved between the
two transfers**. If a config hash here had differed from Part H's, the snapshot
would have changed and the tower question with it.

**The shard's hash was taken twice, by two different readers** — `sha256sum` and
a Python `hashlib` loop that counted all 1,147,969,496 bytes off the file —
because **1.2 GB hashing in one second reads as an instrument fault** until you
notice the page cache was warm. It was not a fault; the second read measured
**2,192 MB/s**. Part E then re-hashed the arrived shard with a second reader of
its own, for the same reason and independently.

### The serve: link address only, and the binding was verified by measurement

The server was bound to the fabric and nothing else, and **that was checked by
trying the other addresses rather than by reading the bind argument**:
`10.0.0.44`, `192.168.88.1`, `192.168.201.1` and `127.0.0.1` **all refused**;
only **`192.168.200.1`** answered. `sha256sum -c` passed on the staged tree
**before the URL was given out**, so what gx10-2 was pointed at was already
known good. gx10-2 reported **12 OK**. The server was then **closed by PID**.

**Two corrections I made to my own claims about it**, both after telling gx10-2
something weaker than the truth:

* it is a **`ThreadingHTTPServer`**, not the single-threaded server I described,
  so a second fetch would not have queued behind the first;
* it **ignores `Range`**, so a partial download could not have been resumed —
  an interrupted fetch had to start again from zero, which is worth knowing
  before starting a 1.1 GiB transfer and not after.

### The `fadvise` drop, attempted, measured and refuted

This is the section's real finding, and it is a negative one.

The standing practice after a serve is to drop the read from this box's page
cache. `/proc/meminfo` gave what looks like a clean answer: **`Cached` −1.10
GiB** and **`MemFree` +1.10 GiB**, against **1,182,260,305 B = 1.101 GiB** of
shard plus index actually served. **It is not evidence of anything.**

**`mincore` on the shard reports 280,266 of 280,266 pages resident BEFORE the
drop and 280,266 of 280,266 AFTER it.** (280,266 × 4 KiB is the shard, to the
page.) Not one page left the cache.

Both instruments were then controlled, because a null result is only worth
reporting if the instrument could have shown the opposite:

| control | before | after `fadvise` | after re-read |
|---|---|---|---|
| a 64 MB file **we own** | 16,384 / 16,384 | **0 / 16,384** | 16,384 / 16,384 |
| two 1.27 GB files not read since Sep 10 | **0 %** | — | — |
| a root-owned shard the engine loaded | **100 %** | 100 % | — |

**So both instruments work.** `fadvise` empties a file this session owns and
`mincore` shows it emptying; `mincore` reads 0 % on cold files and 100 % on hot
ones, so it is not stuck at either end. **The drop genuinely failed**, and the
1.10 GiB that moved in `meminfo` was **ordinary kernel reclaim happening
anyway** — a quantity with no control window on it, measured across a system
that was also paging a 123 GiB checkpoint's leftovers.

**The believed mechanism is that the live engine holds the file mmapped and
`invalidate_mapping_pages` skips mapped pages. It is believed and NOT
established**: confirming it means reading another process's
`/proc/<pid>/maps`, which needs a privilege this session does not have and did
not take. What is established is the pair of `mincore` readings and the
controls; the explanation for them is a hypothesis.

### The practice's scope, corrected — and D.4 released nothing

*"The 1.07 GiB read is `fadvise`-dropped after"* has been standing instruction
since Part H (task 53's own brief repeats it, `docs/tasks/53-clip-as-embeddings.md`
D.4). **It is a no-op on any file the live engine has mapped.** It does work as
advertised on files we own — that is the 64 MB control — so the practice is not
wrong, its scope was.

**And D.4 released nothing, because there was nothing of ours to release.** The
shard was **already 100 % resident before the serve**, paged in by the engine's
own **09:41–09:53Z** reload in D.3, not by our read of it. That is also why 1.2
GB hashed in about half a second at 2,192 MB/s: the serve never touched the
disk. Reading a file the engine has already cached costs the engine nothing and
frees it nothing.

**Every earlier report of "`fadvise`-dropped after" on a checkpoint file claimed
an effect this instrument would have refuted.** The rule that came out of it is
in `CLAUDE.md`: **a drop is reported with its `mincore` before and after, never
with `meminfo`** — `meminfo` across a live box is a delta of everything, and on
this box everything includes an engine.

## F.0 — the first `video_embeds` request this engine has ever received

**Sent 2026-09-20T11:03:47.457Z**, one request, engine-direct on
`127.0.0.1:18300`. Raw: `bench/53/gx10-1/F0/`. Everything but the content part is
C.4's request unchanged — same model, priority, `chat_template_kwargs`,
`max_tokens`, temperature, stream options and SEV's own `PROMPT` imported from
the same module — so the two transports are comparable. The clip is
`scene-1-f8`, the same clip C.4 measured through the pixel front end.

**It returned HTTP 200.**

| | |
|---|---|
| wall, POST to last byte | **2.502 s** |
| TTFT | **1,468.5 ms** |
| `prompt_tokens` | **2,296** |
| `multimodal_tokens.video` | **2,072** |
| `cached_tokens` | **0** |
| `completion_tokens` | 25 |
| request body | 13,933,901 B |
| admission, C.4's definition | 104.3 ms |
| `mm_cache_queries` delta | **0** |

The text is

    DOING: Using a computer mouse while wearing headphones.
    EVENT: NONE
    SIGNIFICANCE: 0.1

and it is **character-identical** to what C.4's pixel arm got from the same clip
(`C4-raw.json`, `A_cold_distinct/0`, `text_head`) — compared as strings, not read
side by side. The engine is unharmed: container `qwen38-flash`, **PID 3856876**,
**`StartedAt` 2026-09-20T10:27:25Z**, **`RestartCount` 0**, still `running` on
`qwen38-flash-dgx:video-embeds-2` — one start, before C.4, holding through F.3.
The `/v1/models` listing is identical before and after.

### The checks ran under a Python with torch, which is the part that is new

D.2's parser check was an `ast` parse of control flow. **F.0's eight conditions
were executed** — `bench/53/gx10-1/F0/checks.py` decodes the three base64 values
with the same decoder the API server uses (`torch.load(weights_only=True)` over
`pybase64.b64decode(..., validate=True)`) and asserts each condition the patched
`_validate_video_embeds_item` enforces. They are recorded as nine PASS rows in
`B-checks.json`; the extra row is the decode itself, logged as check 0.

| condition | saw |
|---|---|
| `ndim == 2` | 2-D **(2040, 2560)** |
| hidden width | **2560**, against `out_hidden_size 2560 × (1 + 0 deepstack)` |
| rows against the grid | **2040** = `prod([[4,34,60]]) // 2²` |
| dtype | `torch.bfloat16` |
| `video_grid_thw` | Tensor **(1, 3)**, int64 |
| timestamps | present, `[0.25, 1.25, 2.25, 3.25]` |
| `len(timestamps)` == grid T | **4** against 4 |
| the content part | a dict of exactly `timestamps`, `video_embeds`, `video_grid_thw` |

**The width and merge size came from the engine's own checkpoint config** — the
snapshot named in the running container's argv,
`.../7b719225242aacd3dbd3f9407468c2ee9a9d2594-fp8hybrid/config.json` — never from
the tower's `/health` and never as a constant. That is what makes check 2 a test
rather than a restatement.

### The tensor is the big model's tower output, and the hash says so

The sha256 recomputed inside the check,
`6910f67cc15ac713b20769f0a3f5ad73f476f87f1ea45c1f57970b06d736b511`, **reproduces
Part E's recorded hash for this clip and is not C.2's Tier-B tower hash**
(`matches_partE_big_model_record: true`, `is_tier_b_tower_tensor: false`). It is
10,444,800 raw bytes, finite, non-constant, mean 0.0019, std 0.0449. So the rows
the engine consumed are the ones Part E's program produced from the big model's
own visual weights, not the 4B tower's.

**A 200 proves the grammar, not V.** This section establishes that the patched
content part parses, validates, reaches the model and produces the same words as
the pixel path. It says nothing about whether V is worth doing; that is F.2 and
F.3.

## F.2 — how much of Tier A's prefill is the vision encode

**Window 2026-09-20T11:17:55 → 11:18:29Z**, twelve requests, six clips through
both transports in strict P,E alternation with clips 1,3,5 pixels-first and
2,4,6 embeds-first. Raw: `bench/53/gx10-1/F2/`. `prefill` is the delta of
`vllm:request_prefill_time_seconds_sum`, read directly rather than inferred;
`decode` is inference minus prefill.

| median, kept rows | pixels (n=5) | embeds (n=6) | delta |
|---|---|---|---|
| **prefill** | **1,547.2 ms** | **1,347.3 ms** | **+199.9 ms** |
| decode | 1,360.6 | 1,102.7 | +257.9 |
| inference | 2,893.9 | 2,450.9 | +443.0 |
| TTFT | 1,703.7 | 1,408.3 | +295.4 |
| admission | 146.7 | 57.7 | +89.0 |
| client total | 3,015.6 | 2,511.0 | +504.5 |
| completion tokens | 32.0 | 26.5 | +5.5 |

**Paired by clip the prefill delta is 201.8 ms, range 161.1–208.8 (n=5 pairs)** —
a figure that does not depend on the median at all.

**And it is corroborated off the engine entirely.** The Tier A tower — Part E's
program, on gx10-2's GPU — encoded these same six clips serially while they were
being built: **median 194.6 ms, range 194.0–195.7**. Against the paired
201.8 ms that is an **agreement of 7.1 ms, 3.6 %**, from a Prometheus histogram
inside the engine and a `time.monotonic()` around a `torch` forward in another
process on another box.

Beside Tier B's own prefill delta of **126.8 ms** (C.6, recomputed here from
`C5-prefill-cold.jsonl`: 436.1 − 309.3) and its **128.0 ms** tower forward (C.2),
**Tier A's saving is 1.58× Tier B's, against a tower-forward ratio of 1.52×.**
Bigger tower, proportionally bigger saving.

### The decode column is the point of the section

The decode medians differ by **257.9 ms**, which read alone would look like a
second saving. **Per token it is 42.00 ms against 41.51 ms — a difference of
1.2 %.** The pixels arm simply emitted more tokens: a median of 32 against 26.5,
under SEV's production shape (`max_tokens` 256, temperature 0.2), where
completion length varies with what is in the clip. Sorting the rows by
`completion_tokens` shows the two arms interleaved at every count.

**So the inference delta of 443.0 ms is 2.2× the real saving**, and the inference
delta is what the older harness reports. C.5 attributed its whole inference delta
to the tower on the argument that decode must be equal; on Tier B at `max_tokens`
16 and temperature 0 that argument happened to be right. On this box, at SEV's
own shape, it would have been wrong by 2.2×.

### One row dropped, on three independent grounds

Row 4 (pixels, `f2-5-f8`) failed every detector at once: **admission −900.9 ms**,
**`_count` deltas 2.0** on queue, inference and prefill, and
**`prompt_tokens_cached` +14,400 against that request's own usage of 0**. Three
signatures of the same event — somebody else's request finished inside the
window. Its partner is excluded from the paired figure, which is why the pairs
are n=5.

### Two instrument faults caught before they were results

**A nearest-to-target frame rule builds correct-shaped clips from the wrong
frames, and nothing downstream catches it.** Selecting, for each of 8 slots, the
archive frame nearest `offset + k × 0.5 s` produces eight frames at 960×540 that
encode to a valid 8-frame clip at grid `[[4,34,60]]` and 2,296 prompt tokens —
indistinguishable from a correct clip in every field the harness records. It is
not the production rule. `selection-rule-control.py` runs three candidate rules
against C.4's six committed digests:

    nearest-to-target    0/6
    walk-from-offset     6/6
    push_jpeg-from-0     2/6

**Only the forward-walk decimation — `ClipBuffer.push_jpeg`'s
`ts - last < sample_iv` rule, `perception/src/perception/sev.py:617` — reproduces
all six byte for byte**, and that control ran before any clip was built for F.2.

**The `_sum` counters only move when a request finishes.** Reading `/metrics`
immediately after a response returns the previous request's totals. Every row
therefore polls until the queue, inference and prefill `_count` deltas have all
reached 1 before subtracting, and a parser self-test asserts each series name
matched exactly once and that no `_sum` read is secretly a `_created` value.

### V's whole worth, on an uncollided describe

**About 295 ms of the clip's TTFT** — measured **295.4 ms**, made of
**199.9 ms** of prefill and **89.0 ms** of admission. Those two sum to 288.9 ms,
6.5 ms short of the measured TTFT delta; the residue is not accounted for here
and is smaller than the paired prefill delta's own spread.

## F.3 — the collision arm: what a voice turn arriving mid-prefill pays

**Window 2026-09-20T11:31:55Z onward**, six clips, twelve collision trials plus
six clear-air baselines. Raw: `bench/53/gx10-1/F3/`. The load is SEV's production
describe at priority 1; the probe is **task 49 Part D's probe verbatim in shape**
— task 46 arm 1's 17,608-token stable prefix, a random tag before a rotating
tail, the nine real tool specs, **priority 0**, thinking off — and the delay
measured is the probe's send to its first content delta, which is the voice
turn's first token and the quantity Ryan's bound is on.

| | pixels | embeds | P − E |
|---|---|---|---|
| **worst probe delay** | **2,539.8 ms** | **1,849.9 ms** | **+689.9** |
| median | 1,767.0 | 1,466.2 | +300.8 |
| best | 1,677.6 | 1,444.1 | +233.5 |
| n kept | 6 | 6 | |

Clear air, the probe alone: **median 511.5 ms**, n=5 after one drop.

### Against the one-second bound, both arms fail

**Pixels' worst is 1,539.8 ms over. Embeds' worst is 849.9 ms over. Six of six
rows in each arm exceed 1,000 ms, and embeds' best row is still 444 ms over.**
V narrows the miss; it does not close it.

### The prediction was registered before the arm ran

`collide.py`'s own docstring, written before the run: **the worst-case probe
delay should be larger in the PIXEL arm, by of the order of 200 ms**, with a
worst case landing in the embeds arm named in advance as evidence against the
mechanism and `renderers/base.py:90`'s single-worker thread pool named as the
first place to look. (Planning had stated the direction the other way round and
was corrected here before the arm was built.)

**It held in direction and was exceeded 3.45× in magnitude** — +689.9 ms against
a registered ~200 ms. The reason is the mechanism below: a colliding turn
inherits the **front end as well as the tower**, and F.2 measured those as
89.0 ms and 199.9 ms respectively on the uncollided describe.

### The mechanism, which is the finding to keep

**The probe's first token lands in the same output batch as the describe's first
token on 11 of 12 rows, within 0.3 ms.** Row 6 is the exception at +365.4 ms, one
extra scheduler step.

    0 pixels  probe 2.8408 s   describe 2.8410 s    -0.2 ms
    1 embeds  probe 1.7800 s   describe 1.7802 s    -0.2 ms
    ...
    6 pixels  probe 2.5181 s   describe 2.1527 s  +365.4 ms
    ...
   11 embeds  probe 1.7510 s   describe 1.7512 s    -0.2 ms

**The priority-0 turn is not co-scheduled with the describe's prefill.** It waits
for that prefill to end and is prefilled in the step that emits the describe's
first token. So `probe_delay = describe_TTFT − 0.30 s` identically, and the two
arms differ by exactly the amount their describe TTFTs differ. That is why the
arm's median gap, **300.8 ms**, and F.2's uncollided TTFT delta, **295.4 ms**,
agree to **5.4 ms** — two independent routes to the same number.

### Why the probe fires at a fixed lead rather than on a gauge

Results 49's probe was gated reactively on `num_requests_running >= 1`. **That
gauge is now known to fire only after prefill ends** (C.4's dual-instrument run:
it lands 174–190 ms *before* the load's first token, i.e. after the prefill it
was supposed to mark). Gating on it would have put the probe in the describe's
**decode** and re-measured 49's mid-decode arm under a new name. A fixed
**0.30 s** lead also makes the probe's arrival identical in the two arms — sends
landed at 0.301–0.302 s on all twelve rows — and two witnesses are recorded per
trial: the probe's send preceded the load's own first token, and preceded the
poller's first `running >= 1` sample. **All twelve rows pass both.**

Clear air reproduces 49's probe: prompt tokens **19,767–19,771** against 49's
19,766–19,771, cached **19,200** on every row, and a p50 of **511.5 ms** against
49's **521 ms** — **9.5 ms apart**.

### Row 0 is kept and unexplained

The pixel arm's worst row, 2,539.8 ms, is **the first collision trial of the
run**. The arm's other five sit at 1,678–2,217. Every detector reads clean on it:
`_count` deltas exactly 2 on queue, inference, prefill and TTFT;
`prompt_tokens_cached` equal to the probe's own usage with zero excess;
`mm_cache_queries` 1 and hits 0 on the pixel row; the load's own `cached_tokens`
0; no intruding turn. There is no ground to drop it, so it is kept.

**The sensitivity, recorded so the verdict does not rest on it:** dropping each
arm's first trial gives **2,217.2 vs 1,849.9, gap +367.3 ms** — **same direction,
same verdict**, and still both arms over the bound.

And the limit of the detectors, plainly: **they only catch requests that *finish*
inside the window.** A background request that starts before the row and ends
after it moves no `_count` and leaves no excess in `prompt_tokens_cached`. Row 0
is consistent with that and with nothing else this harness can see.

**Zero collision rows dropped, zero witness failures.** One baseline row dropped
on the background-traffic signature: `_count` deltas 2.0 and
`prompt_tokens_cached` 33,600 against its own usage's 19,200.

Payloads, for the record: the pixel load's body is a median **436,276 B**, the
embeds load's **13,933,901 B** — **31.9×** — and that 31.9× still comes out
ahead on this arm.

## The frame arithmetic — what fewer frames would buy, by counting tokens only

**This section contains no measurement.** It is arithmetic over two committed
reads, and the caveat at the end is the whole of it.

Results 50's token formula, `ceil(F/2) × (W/32 × smart_resize(H)/32 + 8) + 224`,
at production 960×540 reduces to **224 + 518 × ceil(frames/2)**:

| temporal groups | frames | prompt tokens | **first chunk** |
|---:|---:|---:|---:|
| 1 | 1–2 | 742 | **742** |
| 2 | 3–4 | 1,260 | **800** |
| 3 | 5–6 | 1,778 | **1,600** |
| 4 | 7–8 | 2,296 | **1,600** |

The first-chunk column is the scheduler's, not arithmetic on the token count. The
prefill is split by `_mamba_block_aligned_split` at
`last_cache_position = N − N % block_size` with **block size 800**, so a
2,296-token clip prefills as **1,600 + 696**, and the step a voice turn waits
behind carries the first chunk **plus the clip's entire vision encode**, which is
scheduled whole and never split (`F3-chunk/READ-chunk-bound.md`, sections 3–4).
The encode scales with frames; the chunk does not, in the same way.

**So 4 frames halves the token count of the step Ryan waits behind — 800 against
1,600 — and 5 through 8 frames do not differ at all.**

**The caveat, in its own sentence: tokens are not milliseconds.** Nothing here
prices the halving. The measurement that would is **a 4-frame pixel collision arm
in F.3's shape** — same probe, same fixed lead, same witnesses — read against
F.3's 8-frame pixel rows.

### The 800 was checked by a second reader who went looking for how it could be false

`READ-chunk-bound.md` inferred 800 through three steps and left the runtime
`kv_cache_groups` unenumerated, flagging that an LCM of 3,200 would make the clip
a single 2,296-token chunk and change the table above.
**`F3-chunk/VERIFY-block-size-800.md` closes that, and the enumeration turned out
to be unnecessary — which is the better outcome.**

* **The group count is irrelevant.** `Qwen3_8FlashNextDecoderLayer` builds exactly
  three kinds of cache owner: QSA → `FullAttentionSpec(cache_config.block_size)`,
  and GDN and PLE **both** through `MambaBase.get_kv_cache_spec` →
  `MambaSpec(mamba_block_size)`. Align mode sets
  `mamba_block_size = block_size`. One group gives 800; many give
  `lcm(800, …) = 800`. The two alternate dispatch paths need spec types this
  model never constructs.
* **The specific falsifier was found and closed.**
  `unify_kv_cache_spec_page_size` multiplies an attention layer's block size by a
  ratio, and **ratio 4 is exactly 3,200**. It returns early when all page sizes
  are equal — and they are: the attention page is 800 × 2048 = **1,638,400 B**,
  and every `MambaSpec` carries `page_size_padded` set to that same value, which
  is what the logged *"Padding mamba page size by 0.25 %"* line records
  happening.
* **An independent numeric check pins it.** From the HF config the GDN mamba page
  is **1,634,304 B**, and that one number reproduces **both** logged figures:
  `16 × cdiv(1,634,304 / 32,768) = 800`, and
  `100 × 4,096 / 1,634,304 = 0.2506 %` — the logged 0.25 %. A block size of 3,200
  would need four times the state and would print a different percentage.
* **The live log does not settle it, and that is worth a sentence**: 4,965
  startup lines contain no group enumeration at all. Two *absences* carry the
  weight instead — no hidden-state-cache block-size line, no padding-layers line,
  both unconditional on paths that would change a block size. The log was the
  obvious route and it was the one that could not answer.
* **One figure is reported rather than bent.** The logged
  *"GPU KV cache size: 331,847 tokens, Maximum concurrency 2.53x"* does not
  reconcile with a derived 2.71×, and the read records it unreconciled. **It
  discriminates nothing here** — 3,200 fails to reproduce it just as badly — and
  it bears on memory accounting, not on chunk length. Open item.

### The alternatives, with their costs, and no recommendation

* **`--max-num-batched-tokens 800`** is the budget-side equivalent of the frame
  cut: at today's 8,192 the budget is not what chooses 1,600, and any value
  between 1,600 and 8,192 changes nothing. Two hazards from the read. The budget
  is a **compile-cache hash factor** (`config/scheduler.py:207-216`), and the
  live log pins `compile_ranges_endpoints: [8192]` with *"Compiling a graph for
  compile range (1, 8192) takes 16.60 s"* — so **changing it forces a
  recompile**. And below the mamba block size the alignment logic changes
  behaviour rather than merely shortening the chunk: `scheduler.py:615-619` names
  *"Insufficient budget for a block-aligned chunk in hybrid models with mamba
  cache mode align"* as a reason **a request gets zero tokens in a step**. 800 is
  the boundary value, not below it.
* **Aborting the describe at the step boundary saves chunk 2 and never chunk 1.**
  The turn is already waiting on the step in flight; only the 696-token tail is
  still recoverable.
* **A describe not in flight when he speaks** — stage 1's onset signal plus an
  abort — is **the only thing on this list that removes the wait entirely**.
* **The two-model layout is the only measured arrangement that meets the bound
  today.** F.3 measures both transports on one engine and both miss.

## Two facts about the room these numbers were taken in

**The background traffic is confirmed from its own rows.** The brain's prefix
warm fires every **120 s** while a voice session is open
(`brain/src/brain/context/warm_loop.py:109`, `PREFIX_WARM_PERIOD_S = 120.0`) as a
Tier A `stream_turn`. In `brain.log` it reads `prompt 21617 / cached 21600` up to
10:59:43Z, then `prompt 14417 / cached 14400` from 11:00:03Z, when the 04:00
boundary re-sealed the prefix (`prefix_rewarm ... triggered by boundary_0400`,
3,298 ms for that one warm, 413–527 ms before and 281–455 ms after), with 4–8
completion tokens a call. **It is text-only, so it cannot touch the multimodal
cache** — and our own counters say so rather than the code alone:
`vllm:mm_cache_queries_total` read **24.0** at F.0's gate (11:03:47Z) and **24.0**
again at F.2's (11:17:55Z), across seven of these warms.

**gx10-2 measured theirs and found it multimodal** — `mm_cache_queries_total` +2
over 120 s idle, which C.6 attributes to perception's own 60 s gist stage. **Tier
B's floor is dirtier than ours.** The caller on this box that *can* evict is
**SEV**, and a bench row with a describe inside its window is the one to
distrust.

**SEV fired zero times between 10:27Z and the end of F.3.** The last `sev_event`
in `perception.log` is at **10:23:37Z**, two minutes before the engine's
`StartedAt`, and there is none through 11:40Z. Every row in F.2 and F.3 was taken
in an unusually quiet room. **That is luck, not method** — the room had gone dark
and SEV's gate simply did not fire. Nothing in the harness arranged it, and a
re-run at a normal hour should not expect it.


# Closing — planning session, 2026-09-20 12:00Z

Written from the sections above only; every sentence names the section
it rests on. No worker wrote a recommendation and none is written
here.

## What task 53 established

- **The grammar.** A `video_embeds` content part (dict form only:
  `video_embeds`, `video_grid_thw`, `timestamps`) parses, is validated
  at the API server's boundary, and is served identically to the mp4
  path by both engines: Tier B (C.1, C.3: prompt_tokens 2094 both
  ways, the same 96 tokens character for character, the trap a 400 in
  0.04 s) and the robot's engine (F.0: prompt_tokens 2296, video 2072,
  the text character-identical to the pixel arm). The shape is built,
  never detected (C.1's finding); the bare-string form is removed
  (D.2); the validator's conditions were each seen to fail as a 400 on
  Tier B and executed under torch on gx10-1 (F.0). The patches live
  under `deploy/` for both builds (C.1, D.2) with sha256 guards; the
  robot's engine runs them (D.3, image `video-embeds-2`).
- **The tower.** `tools/video_tower_server.py` runs both models'
  vision encoders as a program of ours on vLLM's own byte-identical
  class (A1, A2, C.2, E): Tier B's in 9.2 s, the big model's from one
  1.07 GiB shard in 12.1 s, deterministic, 1.14 GiB GPU peak plus 1.6
  GiB RSS for one f8 clip (E), and no HTTP route in either vLLM build
  returns encoder output (A1, A2), which is why it is a program.
- **What V saves.** The vision encode, and only that: about 200 ms of
  the robot's engine's clip prefill (F.2: 199.9 ms median, corroborated
  by the tower's own 194.6 ms forward on the same clips) and 127 ms on
  Tier B (C.6, three routes within 0.9 percent); admission is 91 ms on
  the robot's engine (C.4 on gx10-1) and about 87 ms on Tier B (C.6),
  and embeds cost a few milliseconds more there, not less. The
  13.93 MB payload's parse is 73 ms worst on an idle API server (B).
- **What V does not buy: Ryan's bound.** A voice turn arriving 0.30 s
  into a describe waits, worst case, 2,539.8 ms in the pixel arm and
  1,849.9 ms in the embeds arm against 511.5 ms clear air (F.3); six of
  six rows in each arm exceed one second; embeds' best row is 444 ms
  over. The registered prediction (larger delay in the pixel arm) held
  and was exceeded because the colliding turn inherits the front end
  as well as the tower.
- **The mechanism.** The colliding turn's first token lands in the
  describe's first output batch on 11 of 12 rows (F.3): the priority-0
  turn is not co-scheduled with the describe's prefill; it is prefilled
  in the step that emits the describe's first token, so whatever
  shortens the describe's TTFT shortens the wait by exactly that and
  nothing else does. Results 50's "835 + 108 × frames ms front end" was
  a prefill/TTFT fit mislabelled as admission (C.4 on gx10-1; corrected
  in results 50 Part C and 49 Part D), and results 49's "+2.40 s while
  the gauge read 0.0" was the same artefact.
- **The bound on the wait is the scheduler's chunk, and the chunk is
  set by the mamba block, not the token budget.** A 2,296-token clip
  prefill runs as 1,600 + 696 under the 800-block alignment, the whole
  encode in the first step; `--max-num-batched-tokens` between 1,600
  and 8,192 changes nothing (F3-chunk, VERIFY-block-size-800). By
  frame count the first step is 742, 800, 1,600, 1,600 tokens at 2, 4,
  6, 8 frames: four frames halve the token count of the step waited
  behind, five to eight do not differ; tokens are not milliseconds and
  a four-frame collision arm would price it (the frame arithmetic).

## What it did not establish, and what stays open

The malformed-request arms against the robot's engine (step 4) were
deferred: nothing sends that route a request while V is not adopted,
and each arm is a possible engine death if the dev-build validator has
a hole the torch run of F.0 did not exercise. The 13.93 MB payload was
never carried over the fabric link, only loopback. E's tower output was
checked against the robot's engine only by F.0's identical text, not by
a C.3-style controlled equality. Open items in the file: the 331,847
tokens / 2.53× figure unreconciled; F.3's pixel row 0; F.2's 6.5 ms
TTFT residue; the +2.28 GiB API-server RSS rise of B with allocator
retention the named candidate. The room was quiet throughout F.2 and
F.3 (SEV fired zero times), which is luck, recorded as such.

## The levers that are not V, for Ryan's choice

1. No describe in flight when he speaks: the onset signal (results 52
   Part D stage 1: a writer in the brain at speech start and a reader
   in SEV, existing nowhere today) plus an abort of any describe already
   running (which saves the second chunk and never the first). The only
   lever that removes the wait rather than shortening it.
2. Four-frame clips: the first chunk 800 tokens instead of 1,600, plus
   half the encode; unpriced in milliseconds; the same effect as
   `--max-num-batched-tokens 800` without a recompile or the zero-token
   hazard the budget flag carries (F3-chunk).
3. The two-model layout, describes on Tier B: the only arrangement
   measured this weekend that meets the bound today (results 50 Parts A
   to G), at the 4B model's description quality; under Ryan's one-model
   layout it needs a home on gx10-1.

## Standing state at the close

The robot's engine runs `qwen38-flash-dgx:video-embeds-2` on
127.0.0.1:18300 with `--enable-mm-embeds`; SEV's transport is
unchanged (pixels); no production path sends `video_embeds`. Tier B
runs the 0.28.0 patch pair with `Restart=always`. `video-tower-e.service`
is up on 192.168.200.2:8011 behind the link, not enabled at boot, no
authentication, to be stopped when Ryan decides V's fate. Both workers
stood down with clean trees. Ryan's decisions: shelve V or keep it; the
onset-signal brief; which lever to measure first.
