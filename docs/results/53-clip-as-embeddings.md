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
