# Task 53: V — the clip as embeddings

---

# gx10-2

**Box:** gx10-2. **Raw:** `bench/53/gx10-2/`. Clocks are this box's `date -u`.

> **B's number leads this section once it exists.** A2 is below it because A2
> gates C.2 and E and was run first; B.1's restart is an announced outage of a
> fallback engine and the gist stage, and has not been taken at the time of this
> push.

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
