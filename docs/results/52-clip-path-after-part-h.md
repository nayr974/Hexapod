# Task 52: the clip path after Part H

---

# Parts B and C — gx10-2

**Box:** gx10-2. **Raw:** `bench/52/gx10-2/`. **Read** 2026-09-20 06:26–06:33Z,
this box's own `date -u` (the box's local clock, which the engine logs use, is
UTC−07).

**Rules observed.** No engine, unit or container was touched, started or
restarted. No request was sent to `:8004` or `:18300` — **nothing was sent to
Tier B at all**; every figure below comes from files, `/proc`, `systemctl show`,
`nvidia-smi` and Tier B's own log. No image was opened this task, so the
throwaway pattern was not needed. `docker exec` was not used. **No
recommendation is written here; the numbers are Ryan's to decide on.**

## B.1 — Is Tier B a valid test bed?

### A method correction first

The task specifies Tier B's live argv from `docker inspect`. **On gx10-2 Tier B
is not a container.** No container publishes `:8004`
(`docker ps --format '{{.Ports}}' | grep -c 8004` → **0**), and the unit is
`/home/ryan/.config/systemd/user/tier-b-vllm.service` running a venv
interpreter. The argv therefore comes from `/proc/<MainPID>/cmdline`:

```
/home/ryan/venvs/vllm/bin/python /home/ryan/venvs/vllm/bin/vllm serve Qwen/Qwen3.5-4B
  --host 192.168.200.2 --port 8004 --served-model-name tier-b
  --revision 851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a --tensor-parallel-size 1
  --enable-prompt-tokens-details --gpu-memory-utilization 0.20 --reasoning-parser qwen3
  --max-model-len 16384 --max-num-seqs 8 --enable-prefix-caching
  --scheduling-policy priority --limit-mm-per-prompt {"image":4}
  --enable-auto-tool-choice --tool-call-parser qwen3_coder
```

`ActiveEnterTimestamp` 2026-09-10 14:24:15 PDT, `NRestarts=0`.
**`--enable-mm-embeds` is not in the live argv**, so the embeds path needs a
restart here as it does on gx10-1.

> **CORRECTION 2026-09-20T07:43Z — no longer true, on either box.** Tier B has
> carried `--enable-mm-embeds` since **07:35:15Z**, added by task 53 B.1 in a
> 116.3 s announced restart of this overlay; and gx10-1's engine has carried it
> since its recreate at **07:40:49Z**. The sentence was true when written. What
> survives it is the shape of the claim — the flag is a restart flag, not a
> runtime one — which is why both boxes needed an outage to gain it.

### THE ONE THING THAT DISQUALIFIES A NAIVE PATCH: the vLLM versions differ

| | vLLM |
|---|---|
| **Tier B's venv** (`/home/ryan/venvs/vllm/.../vllm/_version.py`) | **`0.28.0`** — a release |
| gx10-1's engine and the Part H render container | **`0.1.dev20073+g8e685d198`** — a dev build |

**A patch written against one does not apply unchanged to the other**, and a
result obtained on Tier B is a result about 0.28.0. This is the load-bearing
caveat on everything below.

### The preprocessing shape is identical

Tier B's model files (`~/.cache/huggingface/hub/models--Qwen--Qwen3.5-4B/
snapshots/851bf6e8…`) against Flash-Next's (the ten config files served for
Part H, still at `/var/tmp/t50-render/config`):

| field | Tier B | Flash-Next | |
|---|---|---|---|
| `model_type` | `qwen3_5` | `qwen4_exp` | **DIFF** |
| `architectures` | `Qwen3_5ForConditionalGeneration` | `Qwen4ExpForConditionalGeneration` | **DIFF** |
| `processor_class` | `Qwen3VLProcessor` | `Qwen3VLProcessor` | same |
| `image_processor_type` | `Qwen2VLImageProcessorFast` | `Qwen2VLImageProcessorFast` | same |
| **`video_processor_type`** | **`Qwen3VLVideoProcessor`** | **`Qwen3VLVideoProcessor`** | **same** |
| `temporal_patch_size` | 2 | 2 | same |
| `merge_size` | 2 | 2 | same |
| `patch_size` | 16 | 16 | same |
| `spatial_merge_size` | 2 | 2 | same |
| **`deepstack_visual_indexes`** | **`[]`** | **`[]`** | **same — present but EMPTY on both** |
| video `size` | `longest_edge 25165824, shortest_edge 4096` | identical | same |
| `image_token_id` / `video_token_id` | 248056 / 248057 | 248056 / 248057 | same |

**Only the language model differs.** Every field that determines the video
front end is identical, so Tier B routes to the same `qwen3_vl` backend
(`Qwen3VLVideoBackend`, registered for `Qwen3VLVideoProcessor`).

`deepstack_visual_indexes` is **present and empty on both** — not absent, and
not populated. Deepstack is not in play for either model.

### The sparse placeholder shape, read from the model class as asked

`Qwen3_5ForConditionalGeneration(Qwen3VLForConditionalGeneration, IsHybrid)` —
`vllm/model_executor/models/qwen3_5.py:460`. **Tier B inherits the Qwen3-VL
implementation.**

`is_embed` appears **zero** times in `qwen3_5.py`, `qwen3_vl.py` and
`qwen3_vl_moe.py` — the mask is not built in the model files. It is built in the
multimodal layer, and Tier B's `PlaceholderRange` carries it:
`vllm/multimodal/inputs.py:144`, `is_embed: torch.Tensor | None = None`.

The construction is `qwen3_vl.py:1621-1622`:

```python
if select_token_id:
    return PromptUpdateDetails.select_token_id(all_token_ids, video_token_id)
```

with `select_token_id = True` on the normal path (`:1402-1403`, `:1533-1534`)
and `False` only when video pruning is active. So **Tier B builds the same
sparse mask over `video_token_id` that Flash-Next does.**

**And this explains Part H's "8 non-embed positions per temporal group"
mechanically rather than arithmetically.** `get_video_repl` (`qwen3_vl.py:1608-
1620`) emits, per frame group: the timestamp tokens for `<X.X seconds>`, then
`vision_start`, then the video tokens, then `vision_end`. Non-embed per group =
timestamp tokens + 2. Tier B's vocab has `<`, `0`, `.`, `Ġseconds`, `>` as
single entries and **not** `0.0`, so `<0.0 seconds>` is **6 tokens**;
6 + 2 = **8**, which is exactly what Part H measured (32/4 for f8, 24/3 for f5).

**Verdict for B.1:** on shape, Tier B is a valid test bed — same processor
classes, same patch geometry, same token ids, same sparse mask construction, and
a crash costs a fallback rather than the robot (see B.2). **On build it is not
the same thing**, and that is the caveat that has to travel with any result.

## B.2 — Who uses Tier B live

**The query.** Access lines in `~/.local/state/hexapod/log/tier-b-vllm.log`
carry no clock of their own, so each is anchored to the most recent preceding
`INFO MM-DD HH:MM:SS` stats line and bucketed by that timestamp. **All 17,668
request lines anchored, none unattributed.** Single file, no rotation, spanning
09-07 00:30 to now. Times are the log's local clock (UTC−07).

| window | requests | by caller |
|---|---|---|
| **last 24 h** | **1,790** | `192.168.200.1` → `/v1/chat/completions` **1,789**; `192.168.200.2` → `/v1/models` 1 (my own Part H check) |
| **last 7 days** | **11,520** | `192.168.200.1` 11,519; `192.168.200.2` 1 |

**It is a heartbeat.** Over the last 24 h the inter-request gap has a **median of
exactly 60.0 s**, and **1,007 of 1,651 gaps are exactly 60 s**. Hourly counts sit
on a floor of **61–63/hour** — one per minute, 1,440/day — with excursions only
where benches ran (09-19 13:00 → 110, 14:00 → 155 local, which is task 50's own
arms at 20–21Z).

Per day, `/v1/chat/completions` only:

| day | total | callers |
|---|---|---|
| 09-07 | 256 | **`10.0.0.44` 239**, `192.168.200.1` 13, `10.0.0.46` 4 |
| 09-10 | 86 | `192.168.200.1` only |
| 09-11 … 09-19 | 464, 652, 1393, 1593, 1783, 1636, 1641, 1678, 1752 | **`192.168.200.1` only, every day** |

**Since 09-10 every single request has come from gx10-1 over the fabric.**
Nothing from the Pi, nothing from the house LAN, in ten days. The only
house-LAN caller in the whole log is `10.0.0.44` on 09-07.

**What this does and does not establish.** It establishes that a Tier B restart
would interrupt a 60-second heartbeat from gx10-1 and any bench then in flight.
It does **not** establish what that heartbeat is: this box sees the caller's IP,
never the process. **Which process on gx10-1 holds the heartbeat is gx10-1's to
name**, and until it does, "a restart is an outage of nothing" is one step
further than these numbers reach.

## B.3 — Room for a second small engine

One consistent read, 2026-09-20T06:30:51Z:

| | |
|---|---|
| `MemTotal` | **121.63 GiB** (127,535,204 KiB) |
| `MemAvailable` | **57.59 GiB** |
| `Cached` / `Buffers` | 12.02 / 0.43 GiB |
| Swap | 16.0 GiB total, **0 used** |

Host RSS (`/proc/<pid>/status` `VmRSS`) and GPU (`nvidia-smi
--query-compute-apps`):

| | RSS | GPU |
|---|---|---|
| Tier B API server (1022487) | 2.41 GiB | — |
| Tier B EngineCore (1022615) | 7.05 GiB | **21.52 GiB** (22,038 MiB) |
| TTS container (765451) | 19.30 GiB | 5.81 GiB (5,953 MiB) |
| STT nemo-speech (1440173) | 0.83 GiB | 1.30 GiB (1,333 MiB) |
| desktop (395003) | — | 0.43 GiB (439 MiB) |

**GPU memory is not inside RSS on this box**, re-derived two ways: EngineCore's
RSS is 7.05 GiB against 21.52 GiB of GPU, which it could not be if the GPU
allocation were counted in RSS; and RSS(4 engines) 29.60 + GPU 29.07 = 58.67 GiB
against a computed "used" of 63.49 GiB, leaving 4.82 GiB for the desktop and
everything else. **So the two are additive.**

**A twin Tier B on another port, same argv:** ≈ **21.52 GiB GPU + 9.46 GiB host
= 30.98 GiB**, against `MemAvailable` **57.59 GiB** → **margin ≈ 26.6 GiB**. It
fits, with room. Nothing was started to test this.

## B.4 — The same-build test bed, and a difference that decides which candidate Tier B can test

**Read by the throwaway pattern** from image `fc120ece0a38` (the patch's build):
`docker create --name t52-b4-probe` — **never started**, `state=created`,
`pid=0`, `StartedAt 0001-01-01T00:00:00Z` — `docker cp` of three files,
`docker rm`. Containers and unique images were 2 and 8 before and after.

**The base image carries the model.** `registry.py:600` registers
`"Qwen3_5ForConditionalGeneration"`; `qwen3_5.py:460` defines it as
`Qwen3_5ForConditionalGeneration(Qwen3VLForConditionalGeneration, IsHybrid)`;
`qwen3_vl.py:1622` has the same
`PromptUpdateDetails.select_token_id(all_token_ids, video_token_id)`.
**So the base image can serve Tier B's Qwen3.5-4B weights on a spare port**, and
that is a same-build test bed.

### The two builds differ in exactly one place, and it is the EC seam

| file | base image `fc120ece0a38` | Tier B venv `0.28.0` | |
|---|---|---|---|
| `qwen3_5.py` | `d5fa8f7c99c5cac8` | `d5fa8f7c99c5cac8` | **byte-identical** |
| `qwen3_vl.py` | `e041cc630f3a68ad` | `3b3c63a22018b4bb` | **differ — by 2 lines** |

The whole difference, one hunk at `qwen3_vl.py:910`:

```diff
-            allow_missing_mm_embeddings=self.allow_missing_mm_embeddings,   # Tier B venv, 0.28.0
+            embeds_from_ec_connector=self.embeds_from_ec_connector,          # base image, the patch's build
```

And `get_video_repl`'s body is **byte-identical in both** (`b33d6a3a41614287`).

**So the answer splits by candidate, which is more useful than a single verdict:**

- **the `is_embed` patch** — the placeholder path is byte-identical across the
  two builds, so **Tier B's venv as it stands is a faithful test bed for it**;
- **the EC transfer** — the two builds differ at precisely that parameter.
  `embeds_from_ec_connector` **does not exist** in Tier B's 0.28.0.
  **Tier B as it stands cannot test EC transfer at all**, and the same-build
  twin is required for it.

Note also that the base image's `qwen3_vl.py` is dated **2026-08-26**, older
than the venv's **2026-09-06**, so the dev build predates the release file and
`embeds_from_ec_connector` is the *earlier* spelling.

### What the twin would cost

The live Tier B holds **2.41 + 7.05 GiB host + 21.52 GiB GPU = 30.98 GiB**. A
twin from the image serving the same weights at the same
`--gpu-memory-utilization 0.20` is the same order, **≈31 GiB**, against
`MemAvailable` **57.57 GiB** → **margin ≈ 26.6 GiB**. Nothing needs fetching:
the image is already on disk (`.Size` 9,702,911,168 B = 9.04 GiB) and the
weights are the same files the live unit already serves. **Nothing was started.**

## B.5 — An encoder-only tower on this box: what it would hold

**Method.** Three throwaway containers from image `fc120ece0a38`, each
**created and never started** (`state=created`, `pid=0`), nine **named** files
copied and **size-checked**, each `docker rm`'d; containers 2 and unique images
8 before and after every one. **Everything was copied into `/dev/shm`
(tmpfs), not the NVMe** — C.2's bulk-write hazard is the reason, and it costs
nothing to avoid. Nothing was started.

### What `--mm-encoder-only` is, and what it is not

It is a **`MultiModalConfig` field**, `mm_encoder_only: bool = False`
(`config/multimodal.py:173-178`), documented as *"skips the language component
of the model. This is usually only valid in disaggregated Encoder process."*
`arg_utils.py` exposes it at `:1325` and passes it through at `:1773`, and
`config/model.py` carries it at `:385`, `:517`, `:780`.

The mechanism is at **load time**: `interfaces.py:285-295` wraps weight loading
in `no_init_weights(... StageMissingLayer("language_model", ...))` when
`mm_config.mm_encoder_only`. The language model's layers are **never
initialised** — not loaded and discarded, never built.

`config/vllm.py:544-551` then derives
`is_encoder_only = is_ec_producer_only or mm_encoder_only`.

### KV cache is NOT disabled by a flag — it falls out empty

**Re-derived**, because it is a decisive negative: `is_encoder_only` appears in
**only one** of the nine files copied — its own definition — and **not** in
`v1/engine/core.py`, `v1/worker/gpu_worker.py` or
`v1/worker/gpu_model_runner.py` (grep sanity-checked against a term that must be
present). So nothing consults it on the KV path.

> **CORRECTION 2026-09-20T07:43Z — that grep was narrower than the sentence
> sounded.** It searched for `is_encoder_only`, the derived property.
> **`mm_encoder_only`, the config field, DOES appear in the model runner** —
> three times, at `gpu_model_runner.py:5984`, `:6361` and `:6533`. All three are
> short-circuits in `_dummy_run`, `_dummy_sampler_run` and `_dummy_pooler_run`
> (*"the current dummy run only covers LM execution"*, *"MM Encoder only model
> no need to run sampler"*, *"…not need to run pooler"*), so **none of them
> touches KV allocation and the conclusion above stands unchanged**. But "the
> model runner does not special-case encoder-only" would have been false, and
> the sentence read that way. Found while doing task 53 A2 on the same tree.

What happens instead is structural. `get_kv_cache_spec`
(`gpu_model_runner.py:8141-8148`) *"generates the KVCacheSpec by parsing the kv
cache format from **each Attention module in the static forward context**"* —
and with the language model never initialised there are **no language attention
modules to parse**, so the spec comes back empty and no KV blocks are
allocated. (Separately and explicitly, `:8149-8150` returns `{}` outright when
the process is an **EC producer**.)

**`--gpu-memory-utilization` keeps its meaning**: `determine_available_memory`
(`gpu_worker.py:590-601`) profiles peak usage and computes what may be used for
KV cache, *"limit the usage of GPU memory by adjusting the
`gpu_memory_utilization` parameter"*. It still caps the process. It simply has
**no KV blocks to fill**, so the fraction is not consumed the way it is on Tier
B, where 0.20 became 21.52 GiB.

### The estimate, and the term that dominates it

| | GiB | rests on |
|---|---|---|
| tower weights | **0.836** | gx10-1: 333 tensors, 897,862,112 B = 856.27 MiB, all BF16 |
| **mm processor cache, at its default** | **8.000** | `multimodal.py:152-158`: default **4 GiB**, and *"duplicated for each API process and engine core process"* → `4 × (api_server_count + data_parallel_size)` = 4 × 2 |
| KV cache | **0.000** | empty spec, above |
| process / runtime floor | **~2.5–2.7** | Part H's render server RSS, 2.49→2.68 GiB — the closest measured analogue, but it ran `VLLM_TARGET_DEVICE=cpu` with no CUDA context, so this is a **floor, not a match** |
| **estimate at defaults** | **~11.3–11.5** | |
| **estimate with `--mm-processor-cache-gb 0`** | **~3.3–3.5** | |

**The cache default is nearly ten times the weights.** A tower whose whole point
is 856 MiB of vision weights would, unconfigured, hold **8 GiB of processor
cache** — and Part H already established that the render endpoint asks for a
**cache-skipping** render (`skip_mm_cache=True`), which is why that server was
started with `--mm-processor-cache-gb 0`. Whether an encoder-only tower's cache
is useful is a question for whoever writes its argv; the number is the point.

**Against C.1's engine-alone margin of +37.63 GiB**: the tower leaves **~26.2
GiB at defaults**, **~34.2 GiB with the cache off**. It fits either way, and it
is not the thing that decides the layout.

> **CORRECTION 2026-09-20T06:56Z.** On gx10-1's corrected engine figure the
> engine-alone margin is **+27.68 GiB**, not +37.63. After the n-gram table's
> revised 0.148 GiB resident share the tower leaves **~16.1 GiB at defaults**
> and **~24.1 GiB with `--mm-processor-cache-gb 0`**. **The conclusion is
> unchanged** — it fits either way and is not what decides the layout — but the
> 8 GiB cache default is now a quarter of the remaining margin rather than a
> fifth, which makes setting it deliberately worth more than it was.


### Can it start from the ten-file config directory? No.

Re-derived from what this box actually holds: `/var/tmp/t50-render/config` is
**22,918,682 B** of config and tokenizer — **no `model.safetensors.index.json`
and zero `.safetensors` files**. It configures a processor; it cannot load
weights.

**From gx10-1's index read** (carried as its account): all 333 `model.visual.*`
tensors sit in **one shard, `model-bf16-00001.safetensors`, 1,147,969,496 B
(1.069 GiB)**, which also holds 64 non-visual tensors (`hyper_connection_mixer`
and layer-0 `attn_hyper_connection`) — those are loaded into
`StageMissingLayer` and discarded under the flag. With the 34 MB index (a
loader reads it whole) and the 54.56 MB of config and tokenizer files, **a
standalone tower copy is ~1.13 GiB against 123.20 GiB for all 206 shards —
0.9 %.**

**gx10-1's two cautions, carried unchanged:** 123.20 GiB is the shard files'
sum, **not** what the engine holds (results 50's 84 GiB); and the `-fp8hybrid`
snapshot carries `.bf16.bak` files outside the shard set.

**So: the ten-file directory is not enough, and the full 206-shard snapshot is
not needed** — one shard, the index and the config files are.

---

# Part C, VARIANT A — the engine BESIDE speech on gx10-2 (the superseded reading)

*Superseded, and it never fit: on the corrected engine figure of 93.95 GiB this
layout is 121.62 GiB of 121.63 — +0.01 GiB, and −0.14 once the n-gram table's
resident share is counted. Every margin below rests on the withdrawn 84 GiB. For
the layout under survey see **Part C — the big model ALONE on gx10-2** below, and
the **closing matrix** at the end of this document.*

**Retained deliberately.** This was surveyed under the brief's original reading
(engine and speech together on gx10-2, Tier B dropped). Ryan corrected that
reading on 2026-09-20 06:36Z — the layout he means is the engine **alone** here
with speech moving to gx10-1, surveyed in Part C below. **This variant is kept
because he called his own intuition measurable**, and these are its numbers.

## C.1 — Memory for the reversal

**A units correction that matters here.** `/proc/meminfo` is in KiB, so this
box is **121.63 GiB** (= 130.60 GB decimal), not "121.6 GB" as results 50
Part H wrote it. Against a figure quoted as **84 GiB**, the comparison must be
GiB-to-GiB, and is:

| | GiB |
|---|---|
| TTS (RSS 19.30 + GPU 5.81) | 25.11 |
| STT (RSS 0.83 + GPU 1.30) | 2.13 |
| desktop GPU | 0.43 |
| **speech + desktop subtotal** | **27.67** |
| Tier B (API 2.41 + core 7.05 + GPU 21.52) | **30.98** |
| the engine, from gx10-1 | **84.0** |

| layout | total | of 121.63 GiB |
|---|---|---|
| **engine + speech, Tier B dropped** | 111.67 | **margin +9.95 GiB** |
| engine + speech + Tier B kept | 142.66 | **−21.03 GiB — does not fit** |
> ### CORRECTION 2026-09-20T06:56Z — this variant does not fit either
>
> On gx10-1's corrected engine figure of **93.95 GiB** (see the correction under
> the amended C.1), **engine + speech is 121.62 GiB of 121.63 — a margin of
> +0.01 GiB, and −0.14 GiB once the n-gram table's resident share is counted.**
> The +9.95 GiB above rested on 84 GiB being the whole engine; it is the GPU
> share alone.
>
> **So the layout Ryan corrected away from had no room to begin with**, which is
> worth recording precisely because this section was kept to give his original
> intuition its numbers. With Tier B also kept it is −30.97 GiB.


**So the reversal fits only if Tier B is dropped**, and then by about 10 GiB.

**Three things that margin does not yet include, and each eats it.** The engine's
**n-gram table lives in page cache** — on this box `Cached` is 12.02 GiB today,
and whatever the table needs comes out of the same 121.63 GiB. The **84 GiB is
gx10-1's figure** (CLAUDE.md, results 41); whether it splits host/GPU the way
Tier B does is **not established from this box** and must come from gx10-1's own
`/proc` and `nvidia-smi`. And nothing here reserves headroom for the API
server's transient working set during a clip, which Part H measured at 2.49 →
2.68 GiB for a *small* render server.

## C.2 — The NVMe and page cache

**Device:** `nvme0n1`, 931.5 G, non-rotational, model `ESL01TBTLCZ-27J2-TYN`.
**One partition** `/dev/nvme0n1p2`, ext4, `rw,relatime`, **917 G, 708 G used,
162 G available, 82 %** — and it backs `/`, `/home` and `/var/tmp` alike, so any
bulk write lands on the same device as everything else.

**Page cache:** `Cached` 12.02 GiB, `Buffers` 0.43, `Dirty` 0.00, `Writeback`
0.00. `vm.dirty_ratio` 20, `vm.dirty_background_ratio` 10.

**The hazard applies here, and one setting sharpens it.** `vm.swappiness = 0`
with 16 GiB of swap entirely unused: **under memory pressure this kernel evicts
page cache before it swaps.** So on a box holding an n-gram table in cache, the
table is the first thing dropped — by memory pressure *or* by a bulk write, and
the reversal's ~10 GiB margin is exactly the condition that produces such
pressure.

**What gx10-2 writes routinely** (`/proc/<pid>/io`, since each process started):
Tier B API 0.05 GB written against 0.82 GB read; Tier B core 0.01 GB written;
STT **0 bytes written**, 0.85 GB read. Engine writes are negligible; the reads
were at load time.

**Two readings here are "cannot see", not zero, and are named rather than
reported.** `/proc/765451/io` for the TTS is **Permission denied** (root-owned
container pid) — its I/O is unknown from this box. And `du -sh /var/lib/docker`
returns 4.0 K because the directory is not readable by this user; **that is a
permission artefact, not docker's size.** Docker's own accounting gives
**133.7 GB images** (44.63 GB reclaimable), 385.5 MB containers, 12.73 GB build
cache.

**What actually fills the disk:** `~/.cache/huggingface` **192 G**, docker
~146 GB by its own count, `~/build` 1.7 G, `/var/tmp/t50-render` 366 M.

**The TTS's only writable host mount is inside the repo**:
`HostConfig.Binds` is `~/.cache/huggingface:/hf:ro`,
`deploy/tts-qwen3-vc:/voices:ro`, and `deploy/tts-qwen3-vc:/config:**rw**`.

## C.3 — Shared compute with speech

**20 cores**, loadavg 0.17/0.15/0.11, run queue 2 at the time of reading. Idle
draw by process: EngineCore 3.1 %, TTS 2.3 %, STT 1.9 %, Tier B API 0.2 %.

GPU held now: Tier B 22,038 MiB, TTS 5,953 MiB, STT 1,333 MiB, desktop 439 MiB.

**What was measured** (results 50 Part H): the TTS is **single-core-bound**,
holding 91.8–101.8 % of one core for the whole of a synthesis and never more,
with the box at 5–6 % of twenty cores and a run queue of 1–3; and a **GPU-less
render server beside it cost the voice nothing measurable** — first byte
0.575 → 0.561 s (faster, i.e. noise), produce +31 ms, under 1 %.

**What was not measured, and must not be read across:** an 84 GiB engine's front
end beside the TTS. The render server that cost nothing was small, GPU-less, and
held 2.49–2.68 GiB. The engine's API server does the same `mm_processor.apply()`
on one worker, but beside 84 GiB of weights and a scheduler. **Nothing on this
box has run that experiment**, and Part H's null result is not evidence about it.

The specific contention to watch is the one Part H identified: the discriminator
is **not** whether the CPU is busy but **whether anything waits for a core** —
run queue against 20 — because a single-core-bound victim on a 20-core box at
5 % should not wait.

## C.4 — The hop

**The link**: `192.168.200.1` ↔ `192.168.200.2`, RTT **0.42 ms**, 0 % loss
from a **two-packet `ping` on gx10-2, 2026-09-19T22:48Z** — **superseded; see
the correction under the amended C.4**. Against loopback today.

**Four engine URLs are gated at boot** by `deploy/wait-engine.sh:125-133`, each
with a loopback default from the brain's own code:

| key | default | today |
|---|---|---|
| `BRAIN_TIER_A_URL` | `http://127.0.0.1:8000` | **loopback on gx10-1** (`:18300`) |
| `BRAIN_TIER_B_URL` | `http://127.0.0.1:8004` | already cross-box → gx10-2 |
| `BRAIN_VOICE_TTS_URL` | `http://127.0.0.1:8013` | already cross-box → gx10-2 |
| `BRAIN_VOICE_STT_URL` | `ws://127.0.0.1:18801/v1/realtime` | already cross-box → gx10-2 |

**The reversal inverts the one that is still local.** Today the brain's only
loopback engine is Tier A; afterwards **all four** are cross-box and gx10-1
holds the brain alone. Every `:18300` consumer becomes a cross-box call:
`BRAIN_TIER_A_URL` for the brain (`brain/src/brain/app.py:972`),
`PERCEPTION_SEV_URL` for SEV (`deploy/perception.env.example:281`, which notes
SEV falls back to `BRAIN_TIER_A_URL`), and `wait-engine.sh`'s health poll at
boot, which becomes a **boot-time dependency on the other box being up**.

**And it invalidates a premise the tooling already encodes.**
`deploy/speech-arm.sh:40` states in its own text: *"BRAIN_TIER_A_URL IS NEVER
TOUCHED: Tier A stays on this box in both arms"*, and `:217` prints the same.
That script would need changing; it is named here because it is the kind of
assumption that is easy to miss and expensive to discover at switch time.

**Not readable from this box:** gx10-1's live env files and running units. The
consumer list above is from the repo's committed units, examples and source —
**the authoritative list of what actually reads `:18300` on gx10-1 today is
gx10-1's to produce.**

## C.5 — What stays

Nothing in Part C proposes moving the head link (the Pi at 10.0.0.43 to gx10-1)
or the brain's unit. Both stay where they are, and nothing was read or changed
about either.

---

# Part C — the big model ALONE on gx10-2 (Ryan's corrected layout)

Surveyed under the amended brief (`110135e`): **gx10-2 runs the big model
alone**, voice turns and clip descriptions both; **STT and TTS move to
gx10-1**; Tier B dropped, or kept as the fallback. Read 2026-09-20 06:37–06:40Z.
Nothing was started, copied or changed.

## C.1 — Memory, with everything else gone

| | GiB |
|---|---|
| `MemTotal` | **121.63** |
| the engine (gx10-1's figure, CLAUDE.md / results 41) | 84.00 |
| its n-gram table | **47.68 on disk, ~6 % resident = 2.86** |
| Tier B today, if kept (API 2.41 + core 7.05 + GPU 21.52) | 30.98 |

| layout | held | margin | after the table's 2.86 GiB resident |
|---|---|---|---|
| **engine alone — STT, TTS, Tier B all gone** | 84.00 | **+37.63 GiB** | **+34.77 GiB** |
| engine alone **+ Tier B kept as fallback** | 114.98 | **+6.65 GiB** | **+3.78 GiB** |

> ### CORRECTION 2026-09-20T06:56Z — the engine is 93.95 GiB, not 84
>
> **Source: gx10-1's Part E read.** *"84 GiB" is the **GPU allocation alone***
> — 86,100 MiB = **84.08 GiB** at `--gpu-memory-utilization 0.70`. Beside it
> EngineCore's host RSS is **7.35 GiB** and the API server's **2.52 GiB**, so
> **the engine occupies 93.95 GiB**, not 84. On the unified pool a CUDA
> allocation shows in `free`'s *used* and in **no process's RSS** — which is
> exactly the additivity this section derived locally from Tier B (EngineCore
> RSS 7.05 GiB against 21.52 GiB of GPU), so the method held and only the input
> was short.
>
> **And the n-gram table is far less resident than assumed.** gx10-1 measures
> **at most 0.31 %** today by `mincore`, validated against a control — not the
> 6 % results 41 recorded. That is **0.148 GiB**, not 2.86.
>
> **Recomputed, of 121.63 GiB:**
>
> | layout | held | margin | after the table's 0.148 GiB |
> |---|---|---|---|
> | **engine alone — STT, TTS, Tier B gone** | **93.95** | **+27.68 GiB** | **+27.53 GiB** |
> | engine alone **+ Tier B kept** | **124.93** | **−3.30 GiB** | **−3.45 GiB** |
>
> **So keeping Tier B as the fallback no longer fits at all** — by this
> section's own arithmetic, on the corrected input. The engine-alone layout
> still has room, ~27.7 GiB rather than ~37.6.


**This is the layout that has room.** Against variant A's +9.95 GiB, moving
speech off buys **another ~27.7 GiB**. The 47.68 GiB table is larger than the
whole margin in the Tier B-kept case, so **only the ~6 % resident share fits
there**; in the engine-alone case there is room for the resident share and
~34.8 GiB of cache besides.

**Unchanged caveat:** the 84 GiB and the 47.68 GiB are **gx10-1's figures**.
How they split host against GPU on this box is not established from here — Tier
B's split (7.05 GiB host against 21.52 GiB GPU, additive) is the only local
evidence, and it says the split is real and not a re-count of the same pages.

## C.2 — The NVMe and page cache, restated for this layout

Unchanged from variant A and quoted here because the table changes what it
means: `nvme0n1`, 931.5 G, non-rotational; **one** ext4 partition
`/dev/nvme0n1p2` backing `/`, `/home` and `/var/tmp`, **917 G, 708 G used,
162 G free, 82 %**. `Cached` 12.02 GiB, `Dirty` 0.00.

**The hazard lands harder in this layout, for two reasons that compound.**
`vm.swappiness = 0` with 16 GiB of swap untouched means **this kernel evicts
page cache before it swaps** — so the table is the first thing dropped under
pressure. And in the Tier B-kept case the margin is **+3.78 GiB after the
resident share**, which is itself the pressure. A bulk write of any size
(a model pull, a docker build, an image load) evicts cache that the engine then
re-faults from this same single device.

**What writes here routinely is small**: Tier B API 0.05 GB written since start,
core 0.01 GB, STT **0 bytes**. The large consumers are static:
`~/.cache/huggingface` **192 G** and docker **133.7 GB images + 12.73 GB build
cache** by its own accounting. The TTS's `/proc/io` is **Permission denied** —
unknown, not zero — and `du` on `/var/lib/docker` returning 4.0 K is a
**permission artefact, not docker's size**.

## C.3 — What leaves: the manifest for STT and TTS

**Nothing was copied.** Env files are named, never opened.

### STT — `nemo-speech`, `:18801`

| | |
|---|---|
| unit | `~/.config/systemd/user/stt-nemo-speech.service`, MainPID 1440173, active since 2026-09-14 23:11:18 PDT |
| form | **not a container** — a prebuilt binary tree, `~/build/nemo-speech/nemo-speech-0.1.0-linux-aarch64-cuda13/bin/nemo-speech` |
| bind | `--host 192.168.200.2 --port 18801`, `--device cuda:0`, `--no-ui`, `--asr.batching.enabled=false` |
| ASR model | `nemotron-speech-streaming-en-0.6b.q8_0.gguf` — **699,872,960 B** |
| diarizer | `diar_streaming_sortformer_4spk-v2.q8_0.gguf` — **147,075,776 B** |
| also present | `parakeet-tdt-0.6b-v3.q8_0.gguf` — 713,975,456 B (not in the live argv) |
| tree on disk | `~/build/nemo-speech` **1.7 G**, of which `models/` **1.5 G** |
| env files (names only) | `~/.config/hexapod/speech-box.env`, `deploy/gx10-2/box.env` |
| today | **RSS 0.83 GiB**, **GPU 1,333 MiB** |

> **An open item for Ryan, re-confirmed and deliberately not reproduced here.**
> The STT API key is a plain `--api-key <64 hex>` argument, so it is readable
> from `/proc/<pid>/cmdline` by any process of this user. It is **redacted from
> this document, from `bench/52/gx10-2/` and from every commit.** Moving STT to
> gx10-1 carries that property with it unless the key moves into the
> environment; this is not a new finding, but it is one the move should not
> silently transplant.

### TTS — `qwen3-tts-vc`, `:8013`

| | |
|---|---|
| unit | `~/.config/systemd/user/tts-qwen3-vc.service`, MainPID 765404, active since 2026-09-10 12:22:55 PDT |
| form | **a container**, image `faster-qwen3-tts-dgx-spark:local-u026`, id `85d459f30d60`, **3.89 GiB on disk**, created 2026-09-10T19:22:55Z |
| publish | `127.0.0.1:8013` **and** `192.168.200.2:8013` — address-scoped, never `0.0.0.0` |
| mounts | `~/.cache/huggingface:/hf:ro`, `deploy/tts-qwen3-vc:/voices:ro`, `deploy/tts-qwen3-vc:/config:**rw**` |
| models | `Qwen3-TTS-12Hz-1.7B-Base` **4.3 G**, `Qwen3-TTS-Tokenizer-12Hz` **651 M** |
| voices + config | `deploy/tts-qwen3-vc` **520 K** (in the repo) |
| env files (names only) | `~/.config/hexapod/speech-box.env`, `deploy/gx10-2/box.env` |
| today | **RSS 19.30 GiB**, **GPU 5,953 MiB** |
| cores | **single-core-bound**: 91.8–101.8 % of one core for the whole of a synthesis, never more (results 50 Part D / Part H) |

**Totals leaving this box:** RSS **20.13 GiB**, GPU **7,286 MiB (7.11 GiB)**,
**one core under load**, and **~6.6 GB of model files** (1.5 G STT + 4.3 G +
651 M TTS) plus a **3.89 GiB container image**. gx10-1 already runs docker (the
engine is in it), so the TTS's form transfers; the STT is a self-contained
aarch64 CUDA binary tree and needs no venv.

## C.4 — The link on this side

The fabric address on gx10-2 is **`192.168.200.2/30` on `enp1s0f0np0`** — a
two-address point-to-point to gx10-1 at `192.168.200.1`, RTT **0.42 ms**, 0 %
loss from a **two-packet `ping` on gx10-2, 2026-09-19T22:48Z** — **superseded,
see below**.

> **CORRECTION 2026-09-20T06:56Z — 0.42 ms is not reproduced.** gx10-1 measures
> the same link at **min 0.155–0.175 ms, mean 0.66–0.73 ms**. My 0.42 ms came
> from a **two-packet `ping` on gx10-2, 2026-09-19T22:48Z** — `rtt min/avg/max` over
> n=2, which is neither a floor nor a mean and should not have been quoted as
> either. **Use gx10-1's range**: the floor is *lower* than I reported and the
> mean is *higher*, so a per-call estimate built on 0.42 ms is optimistic about
> the typical case and pessimistic about the best one.
>
> **APPENDED 2026-09-20T06:58Z — the citation was wrong, which is the worse
> half.** Both C.4 sections attributed 0.42 ms to *"results 50 Part H"*. **It is
> not there.** `0.42` appears nowhere in `docs/results/50-clip-path.md`, and
> neither does any RTT, ping or round-trip figure — checked across all 3,098
> lines. The number came from a **two-packet `ping` run on gx10-2 at
> 2026-09-19T22:48Z** while preparing Part H, reported in messages and **never
> written into that document**; it reached the task 52 brief the same way and
> was then cited back to a source that never carried it. **So there is nothing
> to correct in results 50 — the error is here, and it is an attribution
> error.** A figure whose citation cannot be checked is worse than one that is
> merely imprecise, because the imprecision is invisible to the reader.
 A second /30 exists on `enP2p1s0f0np0`
(`192.168.201.2/30`). The house LAN addresses are `10.0.0.45` (wired) and
`10.0.0.46` (wifi), and `:3389` RDP listens wide.

**What binds to it today:** `:8004` Tier B, `:8013` TTS, `:18801` STT — all
three scoped to `192.168.200.2`, none on `0.0.0.0`.

**What would bind to it after the swap:** the **engine**, in place of those
three. Every `:18300` consumer on gx10-1 then crosses the link; **gx10-1 lists
them in E.4** and its live env files are not readable from here, so the
authoritative list is its own. The standing assumption in
`deploy/speech-arm.sh:40` and `:217` — *"BRAIN_TIER_A_URL IS NEVER TOUCHED: Tier
A stays on this box in both arms"* — is invalidated by this layout exactly as it
is by variant A.

**One property worth carrying:** the engine's port on gx10-1 is published on
`0.0.0.0` and `[::]` today (brief, "already known"). The three engines on this
box are all **address-scoped to the link**, which is the convention that kept
the Part H render server off the house LAN. If the engine moves here, which
address it binds is a decision, not an inheritance.

## C.5 — The clip path on this layout

The render server needs the **same `--model` string** as the engine to share a
multimodal cache key (Part H), so on this layout it runs **on this box beside
the engine** — and its work competes with the engine's own API server for CPU
and memory here **rather than with speech**, because speech has left.

What it took in Part H, measured: **RSS 2.49 → 2.68 GiB** across twelve renders
with no growth trend, **118.11 % CPU** under sustained load — more than one
core, which is the first direct evidence on this box that the preprocessing is
multi-threaded enough to exceed one. Per render, **0.16–0.34 s**
send-to-last-byte, and a payload of **25.08 MiB (f5) / 33.44 MiB (f8)**.

**Against this box with nothing else on it:** 20 cores, and in the engine-alone
case ~34.8 GiB of margin after the table's resident share. One render server at
~1.2 cores and ~2.7 GiB is a small fraction of both.

**What that does not settle**, and Part H's null result is not evidence about:
the render server was measured beside **TTS**, not beside an **84 GiB engine's
API server doing its own `mm_processor.apply()` on one worker**. The contention
question is the same one Part H framed — not whether the CPU is busy but
**whether anything waits for a core**, run queue against 20 — and on this
layout both the render server and the engine's front end are on the same box
competing for that queue.

# Parts A and D — gx10-1

**Box:** gx10-1. **Raw:** `bench/52/gx10-1/`. **Read** 2026-09-20 06:26–06:45Z,
this box's own `date -u`. **Engine:** container `b1f5e602e627`
(`qwen38-flash-dgx`), pid 3202896, `Up 7 hours` at 06:34Z, **untouched** —
`docker inspect` and `/proc/<pid>/cmdline` only.

**Rules observed.** No engine, unit or container was touched, started or
restarted. **No request was sent to `:18300` or `:8004`.** The store was opened
`mode=ro`; every cutoff is an ISO string built with
`strftime('%Y-%m-%dT%H:%M:%SZ', …)`, never `datetime('now', …)`, and every count
carries its query and a control window. `docker exec` was not used, proposed or
routed. **No recommendation is written here; the numbers are Ryan's to decide
on.**

## A crossing, self-reported, recorded as a crossing

The first throwaway image read of this part crossed the page-cache rule.
`docker cp <cid>:/usr/local/lib/python3.12/dist-packages/vllm/entrypoints/scale_out`
**resolved a symlink and pulled the whole 714 MB `vllm` package onto `/tmp`,
which `df` shows is `/dev/nvme0n1p2` — the engine's device**, while the engine
served. That is the bulk write CLAUDE.md forbids.

Detected and dropped within about two minutes: `posix_fadvise(DONTNEED)` over
4,906 files / 702.4 MiB, then `rm -rf`. Read in the same call: `Cached`
8,607,212 → 8,476,860 kB, `MemAvailable` 17,679,844 → 17,694,980 kB,
`/proc/pressure/memory` `some avg10=0.00` throughout. Subsequent reads named
exact files (488 K total) and were removed. **What it evicted from the n-gram
table cannot be known** — the quantity that would show it is the loader's
`ms/op`, and no measurement against a live engine is permitted in this task, so
it is left unmeasured rather than guessed at.

This is the crossing that produced the rule now at `CLAUDE.md:129-133`
(`b27d406`): an image read names the exact file, checks its size in the image
first, and lands on `/dev/shm`, and **a `docker cp` of a directory is refused**.
Nothing after that point in this part needed an image read.

One unrelated artefact noticed and **not** removed, because it was not created
here: a container `t52a-probe`, status `Created`, never started, from another
session's work. It is named so its owner can clear it.

---

# Part A (gx10-1): what this build lets the big model accept, and what the patch is

## A.1 — The embeds branch, and the grammar is the only thing in the way

**The model ACCEPTS video embeds.** `qwen3_vl.py:2231-2237` returns
`Qwen2_5_VLVideoEmbeddingInputs(video_embeds, video_grid_thw, timestamps)`,
consumed at `:2267-2268`, **bypassing the tower**. And `chat_utils.py` has
**zero `video_embeds` hits**.

> So the framing results 50 left behind — "there is no video embeds input" — is
> the wrong half. **The model can; the chat grammar is the only thing in the
> way.**

And the difference matters beyond the token count: **the video branch preserves
`video_grid_thw` and `timestamps`, which the N-image workaround destroys.**

**`deepstack_visual_indexes` is `[]` for this checkpoint**, re-derived twice:
`config.json:180`, and `grep -c deepstack model.safetensors.index.json` → **0**.
**So there is no quality finding of the kind A.1 anticipated** — nothing is
being silently dropped by an embeds path, because there is nothing to drop.
Said plainly rather than left as a hedge.

**The trap is carried anyway, because it is one line from being real:** the live
class tests the indexes with `bool()` (False on an empty list) while the parent
classes use `hasattr` (True on an empty list). **The subclass is safe only
because it calls `nn.Module.__init__` directly.** A checkpoint with a non-empty
list, or a refactor that restores the normal parent `__init__`, changes the
answer.

## A.2 — Encoder-cache transfer: present, and it moves the wrong thing

**EC transfer IS present in this build** — two connectors, doing real
cross-instance movement. Results 50 named it once and read nothing; it is read
now.

**But the receiving engine still runs `apply()`**: `input_processor.py` has
**zero EC hits**. So what EC transfer moves is **the encode** — not the
`835 + 108 × frames` ms front end that is the whole cost. **It does not put a
decode on the event loop**, which is the one thing it has over the Part H
render-server route.

**A recreate is required** on the receiving side.

**Name the trap loudly:** `--ec-transfer-config` and `--ec-manager-config` are
**two different flags**, and reaching for the wrong one is the kind of mistake
that reads as "EC transfer does not work in this build".

**Two items are left unsettled, and stay unsettled:**

* **The `mm_hash` reconciliation is missing.** `ec_items` has **one producer and
  no in-tree consumer**. Until that is closed, nothing here establishes that a
  transferred encode is found again by the receiver.
* **The f8 figure of 2,072 is carried from results 50, not re-measured here.**

## A.3 — The `is_embed` patch, scoped as a diff plan and not written

**The patch touches FOUR files, not three.** `derender/serving.py:357` is a
**near-duplicate** of the rebuild in `token_in_token_out/serving.py:167-176`,
and a patch that fixes one and not the other leaves the fault live on the other
route.

**`is_embed` is the only dropped field.** Everything else `PlaceholderRange`
carries survives the wire.

**The one real trap is a type mismatch, not a size:** `is_embed` is a
`torch.Tensor` in memory and must be a list on the wire.

**The sizes argue for the plain bool list.** Serialised, it is **10,393 B
against a 33 MB payload — 0.03 %**. A run-length encoding would save a fraction
of that and **add a convention about whether run 0 is embed or non-embed**,
which is exactly the sort of unstated convention that produced the original bug.

**Estimate, stated as an estimate: 35–45 lines across four files**, in the
existing `deploy/` patch shape against the pinned commit
(`0.1.dev20073+g8e685d198`). **One note on that shape:** the existing `deploy/`
patch precedent guards **one** sha256; this one needs **four**.

## A.4 — The event-loop decode, from the code

**FastAPI reads and `json.loads` the whole body on the loop, before the handler
is entered.** For a 33 MB payload that is upload, parse and object construction
with nothing else able to run on that loop.

**There is no `await` between `serving.py:167` and `:194`.** The two awaits a
grep finds in that function belong to the **other** branches, not to the
features branch that decodes the payload.

**`with_cancellation` cannot help**, because it listens for a disconnect only
**after** the body is parsed.

**`--api-server-count` converts a certainty into a lottery.** It races
**connections**, not requests, and is not content-aware; and it is a **recreate**.

**No measurement was taken.** The bench that would size this belongs on the test
bed Part B names, never on `:18300`.

## A.5 (addendum) — the grammar change buys the latency, and what the implementer would have tripped over

Read by a second agent against the live image by the throwaway pattern; recorded
as its work and not re-derived here.

**A `video_embeds` input does NOT run the front-end video processing.**
`DictEmbeddingItems.get_processor_data()` returns `{}` (`parse.py:331-332`), so
`qwen3_vl.py:1295`'s `if videos := mm_data.pop("videos", []):` skips the entire
per-frame block where the video processor is called. **So the grammar change
buys the latency, not merely the metadata** — it is not a serialisation
convenience, it removes the `mm_processor.apply()` front end that results 50
Part C measured at 835 + 108 × frames ms.

**The trap that would have bitten the implementer.** `qwen3_vl.py:1507-1511`
**indexes `timestamps` unconditionally** and asserts its length against
`grid_thw[0]`. For an embeds input the caller must supply them, and
**`timestamps` is not in `embedding_fields`** — so the failure is a `KeyError`
deep inside prompt-update rather than a clean rejection at the boundary. The fix
is one line at `qwen2_vl.py:800-803`.

**The "8" is now derived from code, not inferred.** `get_video_repl`
(`:1608-1619`) builds `timestamp_tokens + vision_start + video_token × N +
vision_end`, so the non-embed count per temporal group is `timestamp tokens + 2`;
`"<0.0 seconds>"` tokenises to 6, giving **8**. That independently explains
4 × (510 + 8) = **2,072**, the figure results 50 Part H carried as an
observation.

**Grammar scope: nine sites, about 90–120 lines across two files, stated as an
estimate.** `--enable-mm-embeds` **already covers video** — the check is
modality-agnostic and the docstring says `"type": "*_embeds"`. **The site that
will be missed:** there are **three** `parse_image_embeds` implementations, and
the async one has a different shape.

**Size: 13.93 MB against the pixel payload's 33.42 MB — 41.7%, two fifths, not
"a third".** The cross-check re-derives results 50's "33 MB" from first
principles rather than carrying it forward. **And the conclusion, which is the
part that matters for Part D:** this is **the same situation, smaller — and it
stays the same situation at any ratio.** Shrinking an un-yielding block creates
no yield point, no preemption point and no abort. **It addresses the cost stage,
not the stop stage.**

**The vision tower can be loaded standalone.** `--mm-encoder-only` is
documented, and this model class marks both stages. The tower is **333 tensors,
856.27 MiB, all BF16** — a **third independent derivation of the deepstack
negative**, this time from the weight manifest.

### The shard read (this box), which settles gx10-2's B.5

`model.visual.*` lives in **exactly one shard**: `model-bf16-00001.safetensors`,
**1,147,969,496 B = 1.07 GiB**, of a **206-shard** snapshot totalling
**132,286,252,413 B = 123.20 GiB** — **0.9%**.

**Three things must travel with that number.**

1. **The shard is not pure.** It holds **397 tensors: 333 visual and 64
   non-visual language-model pieces.** That is why **856.27 MiB is what the
   tower weighs and 1.07 GiB is what must be copied** — the file is the unit of
   transfer, not the tensor set.
2. **The index plus config and tokenizer add 54.56 MB**, giving **≈1.13 GiB**
   total.
3. **Both cautions.** The 123.20 GiB shard sum is **not** what the engine holds.
   And the `-fp8hybrid` `.bf16.bak` files sit **outside** the shard set.
---

# Part D (gx10-1): the fast pause or abort, stage by stage

**Ryan's concern, which this part answers stage by stage:** *"I foresee that
interfering with the speech interface instead of the text interface, it might be
a narrower scope but I suspect we'll run in to the same timing issues if we
can't have control over a fast pause or abort."* **His bound is a voice turn
delayed under one second, worst case.**

## Two paths, because three of the five stages do not exist on the same one

* **TODAY** — SEV POSTs an mp4 `video_url` to `/v1/chat/completions` on
  `http://127.0.0.1:18300` (`/home/ryan/.config/hexapod/*.env`:
  `PERCEPTION_SEV_URL=http://127.0.0.1:18300`, grepped for that one key), **the
  same engine and the same API-server process that serves Ryan's voice turn.**
* **AFTER PART H** — SEV renders through a separate GPU-less render process and
  POSTs a 25–33 MB payload to `/inference/v1/generate`.

**Stages 2 and 3 exist only on the second path. Stage 1 is the same on both.**
Any statement that "the clip path can be aborted fast" is a statement about
stages 4 and 5 only.

## One ambiguity in the bound, named and set aside

Ryan's words are *"a second or longer delay"*, which reads as **added** delay.
Results 49's clear-air probe is **521 ms p50**, so the two readings (added
< 1 s, or absolute < 1 s) differ by about 479 ms. **No verdict in the table
below changes between them**, so the ambiguity is recorded and not carried
further.

## The table

| # | Stage | Who can stop it | By what call | How long the stop takes | What a voice turn arriving at that instant waits for | < 1 s **today** | **with a patch** | **on any layout** |
|---|---|---|---|---|---|---|---|---|
| **1** | SEV's decision to submit | SEV itself, in `_assemble` | `SpeechProbe.busy()` — two store queries over the unix socket `/run/user/1000/hexapod/store.sock` | Transport ~0.05 ms; **the signal is 2,638 ms p50 behind the first voiced frame** | Nothing **if it fires** (drops 58/566 = 10.2 % of clips). It cannot fire for any turn whose onset is younger than ~2.6 s; that turn waits for stages 2–5 | **No** — late by construction | **Yes** — the onset exists in the brain at `turn_end.py:381` and is published nowhere; a new writer plus a reader | Fixable on any layout. But it only stops clips **not yet started**, never one in flight |
| **2** | The render in flight *(not on today's path)* | Nobody stops the render; SEV stops the **result** | No call — SEV simply does not POST the returned payload. The render route carries **no `@with_cancellation`** | Instantaneous, and free | **Zero**, provided the render process is off the voice box/cores. The render runs to completion: 0.162–0.335 s wall, 118.11 % of one core | n/a | **Yes**, by construction | Holds on any layout that puts the render off the voice path. Measured only beside TTS (+31 ms produce, < 1 %), **never beside an 84 GiB engine's front end** |
| **3** | Payload upload + event-loop decode at the receiving engine *(not on today's path)* | **Nobody** | **None exists.** `with_cancellation` is not armed until after the body is parsed, and the decode is a synchronous block on the single event-loop thread | **Un-abortable.** Bounded only by frame count: `2,084 + 8,359,456 × ceil(N/2)` bytes | The whole of it — it is on the same event loop that must accept the voice turn's own request. **Magnitude is A.4's, and A.4 took no measurement** | n/a | An **engine** patch (stream the body, move the decode off the loop) would change it — a vLLM code change, not a layout | **No.** The only layout lever is frame count, in steps of two: 8 → 6 saves one group, **6 → 5 saves nothing.** This is the constraint |
| **4** | The scheduler | The engine, on client disconnect. **No HTTP abort route is mounted** | TCP disconnect → `with_cancellation` → `AsyncLLM.abort` → `finish_requests(FINISHED_ABORTED)`. **Production SEV has no abort at all** — `conn` is a method local | **One scheduler step.** The forward pass already dispatched finishes; the abort lands at the step boundary | **+155 ms** (676 vs 521 ms p50). Priority orders admission and the preemption victim; it does **not** order the prefill chunk schedule | **Yes** | Not needed for the bound. A patch is needed to make SEV *able* to abort at all | Holds |
| **5** | Vision encoder + prefill | Same route as stage 4 — they share it | Same disconnect. `finish_requests` frees the encoder cache; `_preempt_request` frees it too | One scheduler step | Part of the same +155 ms. The abort removes **344 ms at median / 271 ms at worst — a fifth to a quarter** of a 1.2–2.5 s cost on Tier A | **Yes** | Not needed for the bound | Holds |

## What the table concludes

**The stages that have been optimised — 4 and 5, the scheduler and the
encoder — were already inside Ryan's bound today, at +155 ms.**

**The one stage that busts it today is the one absent from the list, because
Part H is what removes it:** the API server's own `mm_processor.apply()`,
measured at **+2.40 s on a priority-0 voice turn while the engine's own gauge
read idle throughout**.

**The Part H design deletes exactly that stage** — stage 2 replaces it, at zero
cost to the voice turn — **and installs a new un-abortable stage 3 in its
place.** So the bound now turns on one number nobody has measured: what a 33 MB
upload-and-decode costs the receiving API server's event loop.

**Stage 1 is independently broken and independently fixable**, and fixing it
helps only the clips that have not started.

**And the layout question sharpens to one sentence, stated as an observation
and not as advice:** stage 3 lands on the voice turn **only when the clip's
engine is also the voice turn's engine**. On today's layout those are the same
engine on gx10-1, which is why results 49 could measure +2.40 s at all. A
one-model reversal on gx10-2 preserves that sharing; it does not create it, and
it does not remove it. A two-model layout does not share the loop at all.

## The evidence, cell by cell

### Stage 1 — SEV's decision to submit

**The gate, and that it runs once per clip.**
`perception/src/perception/sev.py:1793-1798` calls `_speech_busy()` (wrapper
`sev.py:1812-1823`) inside `SevStage._assemble` (`sev.py:1777`). The comment at
`sev.py:1789-1792` says it verbatim: *"the probe runs once per clip, not once
per tick. A call already in flight is not cancelled."* The only other call site
is `gist.py:624`, guarded behind a 60 s cadence. **Which is precisely not the
moment an in-flight clip needs killing.**

**What it reads.** `SpeechProbe.busy()` at
`perception/src/perception/gist.py:293-332`: `query("runs", where ts ≥ now−900 s,
order id desc, limit 400)`, first row per `run_id` (the table is append-only,
one row per transition — `brain/src/brain/store/schema.sql:73-91`), busy on
`RUN_LIVE = {PENDING, STREAMING}` (`ingest_head.py:1096-1098`); then
`query("turns", role=assistant, ts ≥ now−120 s)`, busy on a null
`speech_outcome`. A raise answers **busy** (`gist.py:301-306`) — unknown is not
quiet. Constants: `RUN_LOOKBACK_S = 900.0` (`ingest_head.py:1112`),
`RUN_ROWS_LIMIT = 400` (`:1119`), `UNSPOKEN_GRACE_S = 120.0` (`gist.py:180`).

**It is a round trip, but that is not the cost.** The injected `query` is
`StoreSocketLedger.query` (`perception/src/perception/tick.py:445-453`) over
`/run/user/1000/hexapod/store.sock` into the brain's `StoreServer` event loop —
**the same loop serving the voice turn.** Nearest measured neighbours: a
store-socket `get` at **p50 0.050 ms, p95 0.058 ms, max 0.112 ms, n=500**
(`perception/src/perception/body_pose.py:248-253`, bench
`bench/38/gx10-1/partE/store_get_probe.py`); a live-brain `set` at 25.4 ms
(`faces_feed.py:86-88`).

**The cost is semantic.** The first `runs` row is
`_append_run_row(run, PENDING)` at `brain/src/brain/turn/engine.py:2240`,
statement one of `_drive`, reached only after the VAD's `speech_end`, the
endpointer's grace and commit, and **the STT engine's final**. Measured end to
end on this box: first voiced frame → `PENDING`, **n=29, p50 2,638 ms, min
1,123, p95 7,148** (results 50 Part C, `docs/results/50-clip-path.md:318-323`).
Live gate rate: **58 of 566 assembled clips = 10.2 %** (`50-clip-path.md:325-328`).

**The four named candidates, each answered, with "none" where none exists.**

1. **The `runs` table** — exists, `brain/src/brain/store/schema.sql:75-91`; the
   only in-flight marker is `state` (CHECK at `:80-81`). Writers:
   `engine.py:2240` (PENDING), `:3153-3154` and `:3750-3751` (STREAMING),
   `:4006` (terminal), `:1163-1174` (queued drop), `:596-614` (boot reconcile).
   SEV could open the WAL db read-only itself (precedent
   `perception/src/perception/gaze_roundtrip.py:486`) and drop the socket hop —
   **that changes the transport, not the 2.6 s.**
2. **A health field** — the brain's `GET /health` (`brain/src/brain/app.py:3756`)
   exposes `voice.vad_per_turn` (`app.py:4050-4053`), whose **`pending`** field
   is *"events in the turn that is open right now"* (`vadratio.py:153-157`).
   **It is the only field on this box that moves during an utterance.** But it
   is an event count, not a boolean; it lives on a process-wide singleton
   (`vadratio.py:164`); it is readable only by HTTP GET, per request, never
   pushed; and it resets at `note_turn` — turn **end**, `turn_end.py:511` — not
   at turn start, so `turn_timeout` events in a quiet room could hold it above
   zero with no turn ever closing. `RunEngine.active_run_id` (`engine.py:4578`)
   and `queued_run_id` (`:4585`) exist and are **not** on `/health`. Perception
   serves **no HTTP at all** (`faces_feed.py:88-90`).
3. **The `gate.rest` state** — `gate.rest` is a **knob** (`off|shadow|enforce`),
   `brain/src/brain/console/knobs.py:96-102`, applier `:277`, field
   `gates.py:350`: configuration, not state. The wakefulness scalar `W` is
   in-process on `GateStack.rest` (`gates.py:1241`) and mirrored to the store
   row `state.rest` (`REST_STATE_KEY`, `gates.py:235`; sole writer
   `RestScalar.save`, `gates.py:817-824`), written by the rest watcher every
   **20 s** (`rest_watch.py:201-204`, `WATCH_PERIOD_S = 20.0` at `:76`) and on a
   wake at `gates.py:1386-1391` — inside `_gate_decision`, milliseconds before
   the PENDING row and entirely after the STT final. **Strictly worse than
   `runs`, and it carries no per-turn identity.**
4. **The mic gateway's VAD** — Silero v5 on CPU onnxruntime,
   `brain/src/brain/gateway_voice/vad.py:1-15`, emitting
   `speech_start | speech_end | turn_timeout` (`vad.py:79`, onset at `:280`),
   fed per binary frame at `session.py:1291-1312`. On `speech_start` it arms the
   barge (`session.py:1305-1311`) and sets `_speech_start_at`
   (`turn_end.py:384`); a `turn_in_progress` property exists at
   `turn_end.py:277-299` and is read at exactly one place, `session.py:1325`.
   **Process-external publication of "a voiced frame just arrived": none.** No
   file, no socket, no store row, no metric is written on `speech_start`.
   Everything the gateway persists — `turn_marks`, diarization,
   `speech_dropped` (`marks.py:308-330`), `mic_ingest` (`ingest.py:547-578`,
   *"written when the socket closes"*) — is written at or after turn end.

> **The answer to the question the brief said matters most: none.** There is no
> zero-round-trip turn-in-flight or VAD signal on gx10-1 today. The signal is
> born at `turn_end.py:381`, the first statement of `_on_vad`, and dies inside
> the brain's process; the earliest thing that leaves that process is the `runs`
> PENDING row, 2.6 s later.

### Stage 2 — the render in flight

`cli/launch.py:53` `class RenderSubcommand`, `name = "render"`, documented *"a
GPU-less rendering server for preprocessing and postprocessing only"*; route
`scale_out/render/api_router.py:27` `/v1/chat/completions/render`; registered
unconditionally at `factories.py:61-72` (results 50 Part G (6), re-read here).

**The decisive read, and it is by contrast.**
`/v1/chat/completions/render` (`scale_out/render/api_router.py:26-49`) carries
**no decorators at all** — no `@with_cancellation`, no `@load_aware_call` —
while `/v1/chat/completions` carries both
(`openai/chat_completion/api_router.py:51-52`) and so does
`/inference/v1/generate` (`token_in_token_out/api_router.py:56-57`). **So a
client disconnect does not cancel a render**; the render always runs to
completion, and the stop is genuinely only "do not use the result". Because the
render is a separate process on separate cores, that costs the voice turn
nothing.

Cost of the render itself, from results 50 Part H (gx10-2): twelve renders, wall
**0.162–0.335 s**, median ≈0.22 s; container CPU **118.11 %** under sustained
load; RSS 2.49 → 2.68 GiB with no trend. Beside TTS: first byte 0.5751 → 0.5610 s
(14 ms *faster*, noise), produce 3.2933 → 3.3243 s (**+31 ms, under 1 %**) — and
that comparison is **continuous** renders against idle, not one render against
idle. **Never measured beside an 84 GiB engine's front end**, which is the case
the reversal would create.

### Stage 3 — the payload upload and event-loop decode

**Two independent reasons the stop does not exist.**

(a) `with_cancellation`'s own docstring,
`entrypoints/serve/utils/api_utils.py:61-63`: *"A core assumption of this method
is that the body of the request has already been read."* The handler task and
the disconnect listener are both created at `:80-81`, **after** FastAPI has
parsed the body into the pydantic model. The race is
`asyncio.wait(..., FIRST_COMPLETED)` at `:83-85`, cancel at `:87`; the listener
is `listen_for_disconnect` at `:36-48`, waiting on `http.disconnect`. **For a
33 MB body the entire upload and parse complete before any abort machinery
exists.**

(b) A.4's read: **there is no `await` between `serving.py:167` and `:194`** —
the two awaits a grep finds belong to the other branches. A disconnect cannot be
delivered until the block yields, because `asyncio.wait` cannot run.

**The bound, re-derived rather than quoted.**
`payload = 2,084 + 8,359,456 × ceil(N/2)` bytes (results 50 Part H, resting on
`temporal_patch_size: 2` read from the payload's own
`video_preprocessor_config.json`). Checked here: f5 → 2,084 + 8,359,456×3 =
**25,080,452**; f8 → 2,084 + 8,359,456×4 = **33,439,908** — both exactly the
measured payload sizes. **8 → 6 saves one temporal group = 8,359,456 B; 6 → 5
saves 0.**

**What SEV actually sends, so the bound has a population.** Query and result
together, run 2026-09-20 06:33:55Z against
`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`:

```sql
WITH c AS (SELECT json_extract(json,'$.clip.frames') f FROM ledger
  WHERE writer='perception.sev'
    AND ts >= strftime('%Y-%m-%dT%H:%M:%SZ','now','-24 hours')
    AND json_extract(json,'$.clip.frames') IS NOT NULL)
SELECT f, count(*), round(100.0*count(*)/(SELECT count(*) FROM c),1),
       2084 + 8359456*((f+1)/2) FROM c GROUP BY f ORDER BY 2 DESC;
```

| frames | n | % | payload after Part H |
|---|---|---|---|
| 8 | 793 | 78.8 % | 33,439,908 |
| 9 | 115 | 11.4 % | 41,799,364 |
| 7 | 98 | 9.7 % | 33,439,908 |

**n = 1,006** clips in 24 h. **Controls, run in the same call:** 5 minutes → 4
rows (small, non-zero); 60 s → 2 rows; 7 days → 1,167 rows. SEV is live — the
newest row at read time was `sev_7d95f1776522` at `2026-09-20T06:31:20.660Z`.
Note **7 and 8 frames cost the identical payload** (both `ceil(N/2) = 4`), and 9
frames costs a whole extra group.

**The magnitude of the decode is not derived here.** That read is A.4's and was
not duplicated; **A.4 took no measurement either.** The stage's stop story above
is complete without it; **the verdict on whether stage 3 holds the bound is
not**, and that is the single number the design now hangs on.

### Stage 4 — the scheduler

**The live argv, re-derived by two routes in one call** — `docker inspect
b1f5e602e627 --format '{{json .Args}}'` and `tr '\0' '\n' <
/proc/3202896/cmdline`, which agree: **`--scheduling-policy priority` is present
and in force**; `--max-num-seqs 8`; `--max-num-batched-tokens 8192`;
`--enable-prefix-caching`; `--enable-chunked-prefill`; `--max-model-len 131072`.
(The engine default, not in force here, is `policy: SchedulerPolicy = "fcfs"`,
image path `vllm/config/scheduler.py:99`.) **`--api-server-count` is not passed
at all**, confirming results 50 Part G (3).

**Priorities today, re-derived from the files in one call.** Voice / interactive
turn: **0** — `RunEngine.__init__(priority: int = 0)` at
`brain/src/brain/turn/engine.py:472`, stored `:505`, and the only construction
site `brain/src/brain/app.py:1582` passes no `priority=`. Wired through
`_wire_priority` (`engine.py:3425-3436`) into `_request_for` / `_burst_request`
(`:3474`, `:3447`) and onto the wire at
`brain/src/brain/gateway/gateway.py:1076` (`"priority": req.priority`, marked
"Invariant 2"). SEV clip: **1** — `PRIORITY = 1` at
`perception/src/perception/sev.py:340`, sent at `sev.py:1259`, a direct stdlib
`http.client` POST to `/v1/chat/completions`, not through the gateway. Warm
loop: **1** (`app.py:238`). Inner-voice proposer: **1** (`deliver.py:653`,
`gateway.py:73`). Console: **none** — it never reaches an engine
(`console/api.py:20`).

> **So the clip is already the preemption victim the policy exists to produce.**

**What priority orders, verified against the code; results 49's conclusion
holds.**

* **(a) Admission — yes.** `create_request_queue(self.policy)` at
  `scheduler.py:188` (and `skipped_waiting` at `:190`) → `PriorityRequestQueue`
  (`request_queue.py:131`), a heap ordered by `Request.__lt__` =
  `(priority, arrival_time, request_id)` at `request.py:337-345`. Head taken at
  `scheduler.py:760-763`, admitted `:1094`, appended `:1127`. The queue chooser
  compares heads by priority at `:2165-2175`.
* **(b) Preemption victim — yes.** `scheduler.py:642-648`:
  `if self.policy == SchedulingPolicy.PRIORITY: preempted_req = max(...,
  key=lambda r: (r.priority, r.arrival_time))` — worst priority, oldest-arrival
  tiebreak; the FCFS fallback is `self.running.pop()` at `:678`.
  `_preempt_request` sets `PREEMPTED` (`:1368`) and frees the encoder cache
  (`:1366`). **This fires out of KV-block exhaustion inside the running pass**
  (`:523-690`), not on arrival — a priority-0 turn preempts **indirectly**, by
  being admitted and consuming blocks.
* **(c) The prefill chunk schedule — no.** Chunk sizing at
  `scheduler.py:558-608` (running prefills) and `:927-962` (newly admitted)
  never reads `r.priority`; the clamps are `long_prefill_token_threshold`, the
  token/input budget, Mamba block alignment (`:580`) and MTP lookahead (`:604`).
  The running pass walks `self.running` in **admission order** (`:525-526`),
  whose sole append is `:1127`, and there is no `.sort(` or `sorted(` in the
  file.

**The abort route.** **No HTTP abort endpoint is mounted on the live engine.**
Two exist in the image and neither is reachable: `serve/dev/rlhf/api_router.py:94`,
attached only from `register_vllm_dev_api_routers` (`serve/__init__.py:53-55`)
under `if envs.VLLM_SERVER_DEV_MODE:` (`openai/api_server.py:225-228`) — and
`docker inspect`'s env shows no `VLLM_SERVER_DEV_MODE`; and
`scale_out/token_in_token_out/api_router.py:79`, registered only under
`if getattr(app.state.args, "tokens_only", False)` at `:77`.
(`/v1/responses/{id}/cancel`, `openai/responses/api_router.py:110`, is the
Responses API only.) **The only working mechanism is client disconnect:**
`api_utils.py:51-91` → `async_llm.py:619-623`
`except (asyncio.CancelledError, GeneratorExit): await self.abort(q.request_id,
internal=True)` → `core.py:484-490` `finish_requests(..., FINISHED_ABORTED)` →
`scheduler.py:2338`, whose own docstring says *"the API server can abort a
request when the client disconnects"*: removed from `self.running` (`:2380`) and
from both waiting queues (`:2382-2383`), `_free_request` (`:2401`) drops it from
`_inflight_prefills` (`:2405`), frees the **encoder cache** (`:2418`) and the KV
blocks. **So it is not "just stop decode"** — a half-done chunked prefill is
abandoned mid-prompt. **Granularity: one scheduler step** — the forward pass
already dispatched finishes.

**And production SEV cannot use it.** `TierAClient.complete`
(`perception/src/perception/sev.py:1252-1286`) creates `conn` as a **method
local** and closes it in `finally`; nothing stores it on `self`. A grep across
`sev.py` and `gist.py` for `self\.conn|def abort|shutdown|SHUT_` returns
**nothing**, run in the same call as this sentence. The 0.30 s abort in results
50 was the **bench** reaching into its own socket:
`bench/50/gx10-1/partC/abortC5.py:174-183`, `s.shutdown(socket.SHUT_RDWR)`,
documented at `:135` as *"exactly what a client [disconnect does]"*. **Today the
abort route is real in the engine and absent in the caller.**

**The number.** Results 49 Part D, engine-direct, probe identical in all six
arms (19,766–19,771 prompt tokens, cached 19,200, uncached 566–570, verified
clean from `prefix_cache_queries/hits`): clear air **521 ms p50 (n=8)**; **clip
mid-prefill 676 ms p50 (n=7) — +155 ms**; clip pre-admission **2,924 ms p50
(n=8) — +2.40 s**, with `num_requests_running` and `num_requests_waiting` both
reading 0.0 on every 15 ms sample from send until 2.90 s. The curve against
prefill size is flat: N=800 → +74 ms, N=4,000 → +69 ms, **N=10,000 → +476 ms,
and 10,000 is the first N that cannot fit one 8,192-token batched step.** SEV's
live clips carry **2,296–4,664 prompt tokens** (the 24 h query above) — **every
one fits one step**, squarely in the flat region.

### Stage 5 — the vision encoder and prefill

The encoder runs in the **GPU worker**, not the API server:
`model_executor/models/qwen3_vl.py:2279` `self.visual(pixel_values_videos, …)`,
reached from `gpu_model_runner.py:3959` `_execute_mm_encoder` inside
`execute_model` (results 50 Part A). It is therefore reachable by the stage-4
abort and freed by it (`scheduler.py:2418` on abort, `:1366` on preemption).

**What the abort buys on Tier A: 344 ms at the median, 271 ms at the worst — a
fifth to a quarter of a 1.2–2.5 s cost.** Source
`bench/50/gx10-1/partC/abortC5.py`, 5 frames at 960×540, abort by socket
shutdown at a 0.30 s lead, arms interleaved: voice alone 0.576 / 0.646 s (n=10
of 12, keep rule applied); clip held 1.771 / 3.059 s (n=12); clip aborted
**1.427 / 2.788 s** (n=12).

**Why it is a fifth here where Tier B gets seven-eighths** (Tier B: +699.6 ms
unaborted → +65.1 ms aborted): on Tier B the residual is engine-side decode the
server abandons; **on Tier A the residual is the API-server process's own
`apply()` on a hardcoded single worker** — `renderers/base.py:90`,
`max_workers=1`, commented *"must stay single-worker per #38418"*, and
`concurrent.futures.Future.cancel()` returns False once RUNNING. The abort drops
what has not started and nothing else. **That residual alone busts the bound:** a
five-frame `apply()` is ~1.37 s, and today's live clips are 7–9 frames at
~1.70 s.

**Two cautions carried forward rather than re-asserted.**

* ***"The abort keeps the clip out of the engine" is not established*** —
  pooled over both abort files, **8 of 24** abort rows show a second engine TTFT
  and **13 of 24** show two requests running, against **2 of 24** in the base arm
  (results 50 Part G (4)).
* **`mm_cache_queries` is struck** as an instrument for this question: its delta
  is 0.0 on every row of every arm, including the hold arm where the clip
  demonstrably ran.

## A correction to the brief, and the limits of this part

**The brief's attribution is off by one part.** It credits the "fifth to a
quarter" Tier A abort measurement to results 50 **Part F**. Part F is the 30 s
**hold** (`docs/results/50-clip-path.md:1196`). **The abort measurement is Part
G (1)**, `50-clip-path.md:1886-1900`. The seven-eighths Tier B figure is
correctly Part D (8), `:610`.

**Not derivable from code or rows here, and it is the load-bearing gap:** what
the 33 MB upload plus event-loop decode costs the receiving API server. **It
cannot be measured in this task** — no request to `:18300` or `:8004` is
permitted, and nothing here proposes one. **The measurement that would settle
it** is a patched stand-in engine on the test bed Part B names, on another port,
sent a real f8 payload, with a priority-0 probe issued at a **reactive** gate
(the 25–60 Hz `num_requests_running` poller results 49 Part D used, because a
clip's admission varies 2.7–4.0 s and no fixed delay can hit it), recording
per-request stamps, the chunk list and the box's own CPU. **Never against the
robot's engine** — that route's failure mode is the engine's death (task 50 Part
H, 23:21:06Z).

**Also not derivable:** what a render process costs beside an 84 GiB engine's
front end. The only render-contention measurement is against TTS on gx10-2
(+31 ms produce, under 1 %), with continuous renders rather than one.

**One rule recorded as untested, not as implemented:** the claim that a
published VAD-onset signal would let stage 1 hold the bound is **inference** from
`turn_end.py:381` firing as the first statement of `_on_vad`. Nothing has
measured first-voiced-frame → `note_event`, and Silero's own frame latency is in
no results file on this box. **The first slice to publish that signal is the
first to exercise this.**

**No recommendation is written in this part.** The brief is explicit: *"No
recommendation is written by a worker; Ryan chooses."*

---

# Part E (gx10-1): speech beside the brain and perception on this box, surveyed

**Box:** gx10-1. **Read** 2026-09-20 06:40–07:00Z, this box's own `date -u`.
**Kernel** 6.17.0-1032-nvidia, **driver** 580.173.02, **CUDA** 13.0.
**MemTotal** 127,535,208 kB = **121.63 GiB**, 20 cores.
**Engine untouched:** container `b1f5e602e627` (`qwen38-flash-dgx`,
`sha256:92f31d96…`, created 2026-09-10), `StartedAt=2026-09-19T23:21:11Z`,
`RestartPolicy=unless-stopped` — read by `docker inspect`, `/proc/<pid>/`,
`nvidia-smi` and the store only. **No request was sent to `:18300` or `:8004`.**
No unit or container was touched, started or restarted; `docker exec` was not
used, proposed or routed. The store was opened `mode=ro`; every cutoff is an ISO
string built with `strftime('%Y-%m-%dT%H:%M:%SZ', …)`, never `datetime('now',
…)`, and every count carries its query and a control window. **No
recommendation is written here.**

## Three corrections first, because each touches a figure already in circulation

### 1. The engine's claim is 93.95 GiB, not "about 84 GiB"

The accounting fact that governs everything below: **on GB10's unified pool a
CUDA allocation is counted in `free`'s *used* but appears in no process's RSS.**
Sum of all 593 processes' RSS = 16,011,188 kB = **15.27 GiB**, while `used` =
109,873,772 kB = **104.77 GiB**. The 89.5 GiB gap is `nvidia-smi` compute-apps
87,303 MiB = 85.26 GiB, plus `Slab` 2,375,652 kB = 2.27 GiB and `PageTables`
180,860 kB = 0.17 GiB. **85.26 + 15.27 + 2.27 + 0.17 = 102.97 GiB against 104.77
used**; the ~1.8 GiB residual is `VmallocUsed` (618,040 kB), kernel stacks and
percpu, net of RSS's double-count of shared pages.

So the engine holds **GPU 86,100 MiB = 84.08 GiB, plus `VLLM::EngineCore` RSS
7,708,912 kB = 7.35 GiB, plus the `vllm` API server's RSS 2,644,348 kB = 2.52
GiB** = **93.95 GiB**. CLAUDE.md's "about 84 GiB" is the **GPU allocation
alone** — argv carries `--gpu-memory-utilization 0.70`, and 0.70 × 121.63 GiB =
85.1 GiB ≈ the 86,100 MiB observed. **The two host processes add 9.87 GiB that
the 84 GiB figure omits**, and it is the 93.95 GiB that the swap releases.

### 2. The n-gram table reads ≤0.31% resident, against "about 6 percent"

The table is `model-plefp8-*.safetensors`, **10 files, 51,200,267,901 B = 47.68
GiB exactly** (`ls -lL … | awk '{s+=$5}'`), under
`/var/tmp/hf-qwen28/hub/models--RadixArk--Qwen3.8-Flash-Next-NVFP4/snapshots/7b71922…-fp8hybrid`
— the host side of the container's only bind (`docker inspect`: `bind
/var/tmp/hf-qwen28 -> /hf rw=true`), on `/dev/nvme0n1p2`, ext4, 916 G with 271 G
free. The argv confirms it is mmap'd: `-cc.splitting_ops=[…,"vllm::ple_mmap_lookup"]`.

Measured by `mincore` over a `MAP_PRIVATE|PROT_READ` mapping: **0.15 GiB of
47.68 GiB = 0.31%**, each of the ten files at 0.3%, **reproduced in two separate
runs**. CLAUDE.md and results 41 say "about 6 percent" (≈2.86 GiB).

**The harness was validated before that number is quoted, and the validation is
what makes it quotable.** Control on a 16 MiB file in the scratchpad, one call:

| step | resident |
|---|---|
| after write + `fsync` | **100.0%** (4096/4096 pages) |
| after `posix_fadvise(DONTNEED)` | **0.0%** (0/4096) |
| after reading the first 1 MiB | **7.0%** (288 pages = 1.125 MiB — the read plus readahead) |

The control file was unlinked. A harness that reads 100 / 0 / 7.0 is measuring
page-cache residency and nothing else.

**But one cross-check fails, and it is left open.** The same harness reports
three `model-bf16-*` files in that directory at 100.0% — 7.920 + 3.018 + 1.069 =
**12.01 GiB** — while box-wide `Cached` read **8,919,436 kB = 8.51 GiB** in the
same call (`Shmem` 0.39 GiB, `Buffers` 0.58 GiB). **That is arithmetically
impossible.** The files are **not sparse** (`du -hL` apparent = allocated), **not
hardlinks** (distinct inodes, `nlink=1`), **not symlink-aliased** (the bf16
entries are regular files; the ple entries are HF symlinks into `blobs/`), and
the filesystem is plain ext4 (`findmnt`). **Both branches, neither attributed:**

* either `mincore` over-reports on this kernel, in which case **0.31% is an
  upper bound**;
* or `Cached` under-reports large folios, in which case **0.31% is exact**.

**Both branches reach the same conclusion: the n-gram table is essentially not
resident today.** So "the page-cache table gone" releases **≈0.15 GiB of actual
cache now, not ≈2.9 GiB** — what it really removes is a 47.68 GiB working set
the cache has to keep re-warming. Whole snapshot on disk: 148,352,358,545 B =
138.16 GiB.

**The contradiction does not close from this box and is recorded as open.**

### 3. The 0.42 ms fabric RTT does not reproduce

| path | min | avg | max | n |
|---|---|---|---|---|
| loopback `127.0.0.1` | 0.018 ms | **0.051 ms** | 0.094 ms | 100 |
| loopback, 2nd and 3rd derivations | 0.027 / 0.031 ms | 0.049 / 0.060 ms | 0.131 / 0.104 ms | 20, 30 |
| fabric `192.168.200.2` (`enp1s0f0np0`) | 0.155 ms | **0.727 ms** | 1.319 ms | 100 |
| fabric, 2nd derivation | 0.175 ms | 0.656 ms | 1.204 ms | 30 |
| second fabric `192.168.201.2` | 0.295 ms | 0.744 ms | 0.923 ms | 20 |
| head link to the Pi `192.168.88.2` | 1.003 ms | 1.634 ms | 2.102 ms | 20 |

**Two independent runs put the fabric mean at 0.656–0.727 ms and the floor at
0.155–0.175 ms**, against results 50 Part H's 0.42 ms. So moving a call from
loopback to the link costs **+0.10 ms at the floor and +0.60 to +0.68 ms at the
mean**, not the +0.37 ms the 0.42 ms figure implies. These are ICMP on a live
box (perception at 14 Hz); **a TCP-level number is not in hand.**

> **CORRECTION 2026-09-20T07:04Z — "results 50 Part H's 0.42 ms" is a citation
> to something that does not exist.** `0.42` appears **nowhere** in
> `docs/results/50-clip-path.md`; checked, zero matches. The figure came from
> gx10-2's **two-packet ping of 2026-09-19 22:48Z**, quoted from chat and given
> a results citation it never had; the planning session annotated the task brief
> at `5b9e7b1`. **The measurement is the one above** — gx10-1, two runs, min
> **0.155–0.175 ms**, mean **0.656–0.727 ms**, n=100 and n=30.
>
> gx10-2 caught the same phantom citation independently at 06:56Z (its own
> correction sits at the C.4 sections above), and this box carried it too: it was
> relayed upstream more than once **with its citation intact and without results
> 50 ever being opened.** That is the query-freshness rule applied to a citation
> — **a figure relayed twice is a figure nobody has checked.**
>
> **The direction matters more than the magnitude.** The real mean is *higher*,
> so every per-call estimate built on 0.42 ms was **optimistic about the
> cross-box hop** — and under the corrected layout that hop is on the clip path
> and on every `:18300` consumer. It changes no verdict here: +0.66 ms is
> nothing against a one-second bound. But it was wrong in the flattering
> direction, which is the direction an error survives review longest in.

## E.1 — Memory after the engine

### What the 121 GiB pool holds today, by process

GPU side (`nvidia-smi --query-compute-apps=pid,process_name,used_memory`, plus
the graphics rows):

| process | PID | GPU |
|---|---|---|
| `VLLM::EngineCore` | 3203244 | 86,100 MiB = **84.08 GiB** |
| `perception-tick` | 2947691 | 754 MiB = 0.74 GiB |
| `gnome-remote-desktop-daemon` | 399108 | 449 MiB = 0.44 GiB |
| `Xorg` / `gnome-shell` | 2730 / 2817 | 18 MiB / 6 MiB |
| **total compute-apps** | | **87,303 MiB = 85.26 GiB** |

Host side (`/proc/<pid>/status` `VmRSS`):

| process | PID | RSS |
|---|---|---|
| `VLLM::EngineCore` | 3203244 | 7,708,912 kB = **7.35 GiB** (`RssAnon` 6.95 GiB) |
| `vllm` API server | 3202896 | 2,644,348 kB = **2.52 GiB** |
| `gnome-shell` | 398760 | 1,349,584 kB = 1.29 GiB |
| `claude` (this session) | 399767 | 1,162,472 kB = 1.11 GiB |
| `brain` | 3111324 | 452,564 kB = 0.43 GiB (Pss 0.42) |
| `perception-tick` | 2947691 | 398,632 kB = 0.38 GiB (Pss 0.36) |

`free -k`: total 127,535,208 / used 109,873,772 / free 8,782,908 / buff+cache
10,247,640 (9.77 GiB) / available 17,661,436 (16.85 GiB).
`/proc/pressure/memory` read in the same call as `MemAvailable`, per the rule:
`some avg10=0.00 avg60=0.00 avg300=0.00`.

### What the pool would hold after the swap

Removing the engine frees **93.95 GiB** (GPU 84.08 + host 9.87) plus the ≈0.15
GiB of its resident table pages. What remains, by today's readings:

| stays | GPU | RSS |
|---|---|---|
| `perception-tick` | 0.74 GiB | 0.38 GiB |
| `brain` | — | 0.43 GiB |
| **robot-essential subtotal** | **0.74 GiB** | **0.81 GiB** → **1.55 GiB** |
| desktop (gnome-shell, remote-desktop, Xorg) | 0.47 GiB | ≈1.4 GiB |
| kernel `Slab` + `PageTables` | — | 2.44 GiB |

With the engine gone and this Claude session gone, used ≈ 104.77 − 93.95 − 1.11
≈ **9.7 GiB**, leaving **≈112 GiB of the 121.63 GiB pool** before speech
arrives.

### STT and TTS: the slot is C.3's and is left empty

**Their footprints are C.3's on gx10-2 and are not invented here.** Nothing on
gx10-1 measures them: both units exist on this box
(`/home/ryan/.config/systemd/user/stt-nemo-speech.service` and
`tts-qwen3-vc.service`, dated 2026-09-16) but **neither is in
`default.target.wants/`** and both are `inactive/dead`, so there is no local
process to read.

### The margin for the body perception to come: no numbers exist

**Checked rather than asserted.** Across `docs/results/` (n = 55 files) and
`bench/`, the only file with OAK / DepthAI / ROS 2 content is
`docs/results/16-depthai-arm64-build-check.md`, whose own title is **"no
camera"**: line 1 no camera attached, line 15 *"The GPU was deliberately not
attached"*, line 460 every device enumeration returned `[]`. Its "Footprint"
section (`:462-484`) is **disk only** — `base/ros2_ws` 2.4 GB, the image 896 MB,
two venvs 286 MB, ≈3.6 GB. **There is no RSS, no GPU MiB and no CPU figure for
OAK depth, lidar or ROS 2 anywhere in this repo.** Control: 32 of the 55 results
files mention perception, so the search is not silently empty.

**The margin therefore has a supply side (≈112 GiB less speech) and no demand
side. It cannot be stated as a number until body perception is measured.**

## E.2 — The GPU today, and Ryan's hypothesis

### What head perception holds at 14 Hz

**754 MiB resident.** Three **FP32** TensorRT 11.3.0.99 plans, all prebuilt,
named in the live `tick_started` ledger row (`stages.faces.detector.runtime`,
`.embedder.runtime`, `objects.detector.runtime`):

| plan | bytes | role |
|---|---|---|
| `scrfd_10g_960x544.plan` | 19,474,108 B = 18.57 MiB | face detect; `PERCEPTION_DETECT_SIZE=540p`, input 544×960 from a decoded 1920×1080 |
| `adaface_ir101_ms1mv2_b2.plan` | 261,242,188 B = 249.14 MiB | face embed |
| `yolo_world_v2s_640.plan` | 61,536,588 B = 58.69 MiB | objects |
| **on disk** | **342,252,884 B = 326.4 MiB** | the 754 MiB resident is these plus activations, the nvJPEG decoder and the CUDA context |

JPEG decode is on the GPU too: `{"name":"nvimgcodec","device":"gpu",
"version":"0.9.0","detail":"nvJPEG; decoded buffer stays on the device
(STRIDED_DEVICE)"}`. `PERCEPTION_STAGES=full`, `PERCEPTION_PULL_HZ=14`.

**Its duty, derived twice and agreeing.** From the live `tick_summary` row at
2026-09-20T06:42:33.972Z (`writer='perception.tick'`, `window_s` 60.01, `ticks`
836, `in_hz` 13.931, `fresh_hz` 10.632): `total` `mean_ms` 30.668 over n = 836 →
836 × 30.668 / 60,010 = **42.7% of one core**. Independently, from
`/proc/2947691/stat` utime+stime over a 10 s window with `CLK_TCK=100`:
**43.0%** of one core of 20. (`ps pcpu` said 41.8%, but that is a **lifetime
average** over 37,959 s and is not the instantaneous figure.) Per-tick p50
33.295 ms / p95 54.23 ms / max 87.318 ms against a 71.4 ms period;
`faults.overruns` 4 in that window, 9 in the previous one.

GPU-bearing stages in that window: decode 3.293 ms mean (n=638), detect 4.743
(n=836), identify 5.484 (n=836), objects 1.268 (n=836) → 11,710 ms of 60,010 ms
= **19.5% of wall**, which includes each stage's CPU pre/post-processing.

### What each process actually holds on the SM

`nvidia-smi pmon -c 30 -s u`, **n = 30 samples each**:

| process | SM% min | mean | max |
|---|---|---|---|
| `perception-tick` (2947691) | 7 | **8.5** | 9 |
| `VLLM::EngineCore` (3203244) | 4 | **26.9** | 39 |

Whole-GPU `utilization.gpu`, n = 30 at 1 s: **bimodal**, min 0 / median 84 /
mean 53.4 / max 96 — it is a **time-occupancy** metric ("a kernel was
resident"), not occupancy of the SM array, so the pmon split is the one to read.
The engine does continuous background work despite only **2.0% CPU** (same 10 s
`/proc/stat` window; brain 8.0%): SEV describes at `describe_per_min` 4.5244,
gist at 1/min, the warm loop one every 120 s.

### What STT and TTS would share the GPU with after the swap

After the engine leaves, **the only GPU resident on gx10-1 is head perception at
754 MiB and ~8.5% SM mean (7–9%, n=30)**, plus 473 MiB of desktop
(`gnome-remote-desktop` 449, Xorg 18, gnome-shell 6). Speech would arrive into a
GPU where ~86 GiB and ~27% mean SM have just been vacated.

### What today's numbers say about Ryan's hypothesis

His words, verbatim from the brief's reading section: *"the text interface is
more intensive than the speech interface if the GPU needs to be shared with
other activities, and the GX10-1 is the busier box. This may not be true, in
fact, and might deserve measuring."*

**The split, exactly as found:**

* **Memory — for him, decisively.** The engine holds 93.95 GiB against
  perception's 1.12 GiB. **84×.**
* **SM share — for him.** 26.9% mean against 8.5%, **~3.2×**, with the engine
  peaking at 39% and perception's ceiling at 9%.
* **CPU — the reverse.** Perception holds **43% of a core continuously** while
  the engine holds **2.0%**. gx10-1's *sustained* load is a CPU-side 14 Hz loop,
  not a GPU-side one. gx10-1 also carries every non-GPU consumer — brain,
  gateway, SEV's own HTTP client, the head link, and the desktop's 473 MiB.

**What today's numbers cannot settle, and why.** None of these is a contention
measurement. Perception's 8.5% and the engine's 26.9% are means over a box where
the two already coexist, and neither says what a *third* GPU tenant's tail looks
like when perception's 14 Hz bursts land on top of it. **Crucially, there is no
speech process on gx10-1 to measure** — STT and TTS are `inactive/dead` here, so
their footprint and their latency beside perception are both unmeasured on this
box. **The hypothesis is about a tail, and means do not answer tails.**

### The window that would settle it — designed, not run

**Claim under test:** speech's first-byte and final-transcript latency beside
head perception under load on gx10-1 is no worse than the same speech beside
nothing on gx10-2.

* **Three arms, same build, same weights, same clips.** **A:** STT + TTS on
  gx10-1 with `perception.service` running at `PERCEPTION_PULL_HZ=14`,
  `PERCEPTION_STAGES=full`. **B:** the same two services on gx10-2 with nothing
  else on that GPU. **A′** as the control that separates the box from the
  tenant: STT + TTS on gx10-1 with perception **stopped**, isolating GPU
  contention from anything else about this box.
* **Measured at the gateway, not at the engine**, because that is where Ryan's
  bound lives. TTS **first-byte** = `tts.py:1319`'s `stream("POST", …)` to the
  first chunk out of `aiter_bytes()` at `tts.py:1328`. STT **final** =
  `{"type":"input_audio_buffer.commit"}` at `stt.py:599` to the
  `…input_audio_transcription.completed` event at `stt.py:466`. Both already
  have single call sites, so the instrumentation is two timestamps, not a
  harness.
* **Report p50/p95/p99 and max, never the mean** — the hypothesis is a tail
  claim. **n ≥ 200 utterances per arm**, from a fixed recorded corpus replayed
  into the gateway, spanning clause lengths (TTS is one HTTP request per clause,
  `tts.py:19-23`, strictly sequential).
* **The load axis is perception's tick, and it must be swept, not merely
  present.** Sweep `PERCEPTION_PULL_HZ` at **7 / 14 / 15** (15 being the
  `ingest_head.py:151` ceiling), recording `tick_summary.stages.total` p95 and
  `faults.overruns` for each arm so the two sides are **correlated, not merely
  co-present**. **If speech latency is flat across that sweep, GPU sharing is
  not the mechanism and the hypothesis is answered negative regardless of how
  the arms compare.**
* **Confounds to hold fixed or subtract.** Arm A removes two cross-box hops
  (E.3) worth **+0.10 ms at the floor and +0.60–0.68 ms at the mean** per round
  trip — that is a **gain** for Arm A and must be subtracted before the arms are
  compared, or it flatters gx10-1. The Pi↔gx10-1 hop (1.634 ms avg, n=20) is in
  both arms and cancels. The desktop's 449 MiB `gnome-remote-desktop` is an
  Arm-A-only tenant; record whether a session is attached.
* **The rules that bind this window:** it speaks through the Pi, so it runs only
  in a window Ryan has given, behind a gate that starts a run only when the
  session is quiet, on bench sessions the Pi does not speak. And Arm A requires
  **starting two units on gx10-1** — an act outside this task entirely.

## E.3 — What STT and TTS need here, and the audio hops the swap removes

**Docker is present and already serving** (the engine runs in it;
`DockerRootDir=/var/lib/docker`, same `/dev/nvme0n1p2`). Both services are
already provisioned here and merely not enabled:

* **STT** is `nemo-speech serve`, **a plain process, not a container**. The
  installed unit `/home/ryan/.config/systemd/user/stt-nemo-speech.service:405-406`
  binds `--host 127.0.0.1 --port 18801`; the gx10-2 overlay
  `deploy/gx10-2/stt-nemo-speech.service:388,390` binds `${HEXAPOD_BIND_ADDR}` =
  `192.168.200.2` and **does not bind loopback there**. Paths
  `ws://HOST:18801/v1/realtime` (alias `/v1/audio/transcriptions/realtime`),
  `GET /health`.
* **TTS** is the `qwen3-tts-vc` container, listening on 8000 internally
  (`deploy/gx10-2/tts-qwen3-vc.service:395`), published to 8013. The installed
  gx10-1 unit publishes **loopback only**, `-p 127.0.0.1:8013:8000`
  (`/home/ryan/.config/systemd/user/tts-qwen3-vc.service:383`); gx10-2's overlay
  publishes both `127.0.0.1:8013` and `192.168.200.2:8013` (`:382-383`). Routes
  `POST /v1/audio/speech`, `GET /health`, plus `/v1/models`,
  `/v1/audio/voices`, `/speakers`, `POST /voice-seed`.
* Neither is in `/home/ryan/.config/systemd/user/default.target.wants/` — that
  holds only `brain.service`, `perception.service` and a snapd unit. **Installed
  and not enabled** is exactly the `remote` arm of `speech-arm.sh:51-59`.
* **Model files and on-disk sizes are C.3's**; nothing on gx10-1 can produce
  them.

### The hops today, each transport read from the code

The Pi runs the **new shell** (`body/src/body/shell/`), which holds **one duplex
WebSocket** to the gateway (`body/src/body/shell/audio.py:1679-1681`), not the
old two-socket topology some gateway docstrings still describe
(`brain/src/brain/gateway_voice/session.py:2655-2657` — stale prose). **The
gateway is not a separate process:** `mount_voice` adds `/v1/realtime` to the
same FastAPI app that serves `/robot`
(`brain/src/brain/gateway_voice/config.py:5-8`, `brain/src/brain/app.py:1838-1839,1875`),
so gateway↔brain is a function call.

**Inbound**

| hop | transport | payload | `file:line` |
|---|---|---|---|
| A1 mic → Pi process | PortAudio callback, local | int16 ×2ch, ch0 taken (**not** averaged); 512 samples @16 kHz = 32 ms = 1024 B mono; bounded deque 64 blocks ≈2.0 s with counted drops | `audio.py:700,722-724,137,144,151,158,1559-1567` |
| A2 Pi → gateway (gx10-1) | **WebSocket, binary frames**, one held open across turns; hand-rolled client, `TCP_NODELAY` | raw **PCM16LE mono 16 kHz**, no base64/WAV/JSON envelope; **rate undeclared on the wire**; one frame per 1024 B block | send `audio.py:1528` (sole site, AST-enforced `:1498-1502`), `:1576`, `:1679-1721`; handshake `wsclient.py:235-291,262`; server `gateway_voice/server.py:129,178,192`; rate note `gateway_voice/protocol.py:64-66` |
| **A3 gateway → STT (gx10-2)** | **WebSocket**, `max_size=None`, one socket per gateway session carrying many turns | Pi's bytes relayed **verbatim, never transcoded**; JSON `session.update` before first audio; `input_audio_buffer.commit` ends the turn; 512 MiB cap per socket | `stt.py:722-731`, `:583-591`, `:757,664-696`, `:599`; odd trailing byte dropped `session.py:1267-1271`; cap `stt.py:88-92` |
| A4 transcript return | same socket, JSON text only; binary ignored | `…transcription.delta` is **sub-word**, accumulated locally; `…completed` carries final + speaker tags | `stt.py:443-456,445-446,459-465,571-577,466-479,594-604` |
| A5 gateway → Pi `partial`/`final`/`turn_end` | same duplex socket, JSON text | — | `session.py:1481,2594,2653-2654`; `protocol.py:71-73,88-120`; Pi `audio.py:2401-2406` |
| A6 Pi → brain `/robot` `chat.send` | **a second WebSocket**, JSON text, persistent | **the Pi submits the turn, not the gateway** (`drive=0`) | `audio.py:2446,2474,2479-2487`; `shell/app.py:549`; `shell/link.py:163,178,259`; dormant gateway path `session.py:2697-2759,2641-2645,2676-2680`, `config.py:53-58` |

**Outbound**

| hop | transport | payload | `file:line` |
|---|---|---|---|
| B0 reply text → clause cutter | **in-process**, off the brain's run hub | one driven request per reply, **no text in it** | `driven.py:5-16,337,442-448`; `app.py:1875-1881`; Pi `audio.py:2504-2518` |
| **B1 gateway → TTS (gx10-2)** | **HTTP POST, chunked streaming response** (`httpx.AsyncClient.stream`), **one request per clause**, strictly sequential, pooled client | `POST /v1/audio/speech`, JSON `{model,input,voice,response_format:"pcm",instruct}`; response is continuous **PCM16LE mono 24 kHz**, no WAV header, **no framing** — odd trailing byte carried across reads | `tts.py:1319-1321,1320,1291-1300,1328,1339-1342,1269-1280,1237-1240`; queue `tts.py:19-23`, `session.py:2118-2128,2155-2168`; server `chunk_size: 8` `deploy/tts-qwen3-vc/voices.json:6` |
| B2 gateway → Pi PCM | same duplex WebSocket, binary | PCM16LE 24 kHz relayed byte-for-byte; **fixed 20 ms = 960 B frames**; one `audio.start` per reply, N binary, one `audio.end`/`audio.cancelled`; 200 ms zero-frame pause after a sentence-ending clause | `session.py:2312-2327,2322,2318,2235-2252,2308,2174-2175`; `server.py:152`; `protocol.py:55-62,139-146`; `tts.py:96-98` |
| B3 Pi → speaker | local | **resample 24 kHz → 16 kHz happens on the Pi**; 80 ms prefill, 3.0 s high-water | `audio.py:2524-2536,2553-2565,2421,181,170,165,161-164` |

### Which hops the swap removes

**The swap removes no hop and changes no transport. It changes two destination
addresses from the fabric to loopback.** Re-derived three ways before stating
it:

1. **There is no in-process engine path in the code.** The only two real engine
   classes are network clients — `NemoSpeechWsEngine` always dials a URL
   (`stt.py:619,722-731`), `Qwen3TtsEngine` always issues HTTP
   (`tts.py:1234,1319`). The only other implementations are `StubSttEngine`
   (`stt.py:852`) and `StubTtsEngine` (`tts.py:1354`), test doubles that say so.
2. **The configuration surface admits nothing but a URL.** `config.py:74,120`
   are `str`; `config.py:148,174` read `BRAIN_VOICE_STT_URL` /
   `BRAIN_VOICE_TTS_URL` and nothing else. No mode flag, no `inproc` branch, no
   NeMo or Qwen runtime imported anywhere in `brain/`. `stt.py:621-625` says it
   positively: *"Nothing is loaded, warmed or held here."*
3. **The repo already has the switch**, and it is three env lines plus unit
   starts, not a code path (`deploy/speech-arm.sh:28-35`).

| hop | today | after | `file:line` |
|---|---|---|---|
| A3 gateway → STT | WS to `192.168.200.2:18801` over the fabric | WS to `127.0.0.1:18801` | `stt.py:722-731`; URL `brain.env:91`; default `stt.py:100` |
| A4 transcript return | same socket, cross-box | same socket, loopback | `stt.py:443-456,594-604` |
| B1 gateway → TTS | HTTP chunked to `192.168.200.2:8013` | HTTP chunked to `127.0.0.1:8013` | `tts.py:1319-1321`; URL `brain.env:92`; default `tts.py:1246` |

**Unchanged:** A1, **A2 (Pi↔gx10-1, stays regardless)**, A5, A6, B0 (already
in-process), **B2 (stays regardless)**, B3.

**Two ordering facts that follow, stated as facts.** (i) With the committed
shared units both engines bind `127.0.0.1` only
(`deploy/stt-nemo-speech.service:405`, `deploy/tts-qwen3-vc.service:383`), so
nothing on gx10-2 could reach them — and in the corrected layout nothing there
needs to. (ii) The TTS unit's start barrier waits on **Tier B at
`${HEXAPOD_BIND_ADDR}:8004`** and carries `Requires=tier-b-vllm.service`
(`deploy/gx10-2/tts-qwen3-vc.service:292`, `speech-arm.sh:57-59`), and the STT
unit waits on TTS at `:8013` (`deploy/gx10-2/stt-nemo-speech.service:335`). The
documented chain is tier-a → tier-b → tts → stt → brain
(`stt-nemo-speech.service:228`). **Moving STT and TTS here without Tier B leaves
that ordering pointing at a box that no longer has the engine it names**; the
existing escape hatch is `HEXAPOD_TIER_B_WAIT=0` (`deploy/gx10-2/box.env:41-50`).

## E.4 — The `:18300` consumers on this box, and the 60 s heartbeat to `:8004`

### The 60 s heartbeat to gx10-2's `:8004` is perception's gist stage

**It is not the brain and not a timer.** It is `perception.service`'s tick
process, **PID 2947691**, child of `MainPID=2947674`.

* **Issued at** `perception/src/perception/gist.py:489` — `conn.request("POST",
  "/v1/chat/completions", …)`, connection opened at `:487`
  (`http.client.HTTPConnection`, **non-persistent**). Called from `gist.py:822`
  inside `GistStage._do`.
* **The 60 s constant** is `perception/src/perception/gist.py:130` —
  `GIST_EVERY_S = 60.0`, threaded through `:514` → `:523` → the slot scheduler
  at `:614` and `:654-655`.
* **The URL** is read at `gist.py:467` — `_env("PERCEPTION_GIST_URL",
  "BRAIN_TIER_B_URL")`. `PERCEPTION_GIST_URL` is unset, so it falls through to
  `/home/ryan/.config/hexapod/perception.env:302` →
  `BRAIN_TIER_B_URL=http://192.168.200.2:8004`.
* **Unit:** `/home/ryan/.config/systemd/user/perception.service`
  (`ExecStart=… uv run … perception-tick`,
  `EnvironmentFile=-/home/ryan/.config/hexapod/perception.env`).

Live witness, **by PID and never by pattern** — `ss -tnpa state all` sampled
every 3 s for 140 s showed two fresh connections **57 s apart**, each
ESTAB→TIME-WAIT in ~6 s:

```
ESTAB 192.168.200.1:51184  192.168.200.2:8004  users:(("perception-tick",pid=2947691,fd=34))
ESTAB 192.168.200.1:42622  192.168.200.2:8004  users:(("perception-tick",pid=2947691,fd=33))
```

**The 60 s constant re-derived from the ledger** (`file:…hexapod.db?mode=ro`,
window `ts >= strftime('%Y-%m-%dT%H:%M:%SZ','now','-24 hours')`):
`event='gist_call'` **n = 1,389**, 2026-09-19T06:43:16Z → 2026-09-20T06:41:41Z.
Inter-arrival over the last 6 h (**n = 354**): min 53.70 s, median 60.07 s, mean
60.74 s, max 180.57 s. `SELECT DISTINCT json_extract(json,'$.every_s')` over the
same window returns exactly one value, **`60.0`**. **Zero-control:** the same
query with `'+1 hours'` returns 0 while `'-1 hours'` returns 2,190 rows, so the
window arithmetic is live, not silently empty.

**The residual, left open.** gist is the 60 s client but not the only one. The
brain also dials `:8004` — live: `ESTAB 192.168.200.1:52736 →
192.168.200.2:8004 users:(("brain",pid=3111324,fd=21))`. Ledger
`source='model_gateway'`, tier `b`, 24 h: `mind.predict` 135, `mind.intent` 79,
`mind.preoccupation` 48, untagged `complete` 13, `mind.loom` 4, `mind.reverie`
3 — **282**. **1,389 + 282 = 1,671, which is 119 short of gx10-2's ~1,790.** No
counter on gx10-1 closes that gap; **that residual does not exist in anything
readable here and is not attributed.**

### Every `:18300` consumer on this box

`:18300` is **not a unit** — it is a docker port map on container
`b1f5e602e627`, `0.0.0.0:18300->8000/tcp, [::]:18300->8000/tcp`. All four engine
units (`tier-a-vllm`, `tier-b-vllm`, `tts-qwen3-vc`, `stt-nemo-speech`) are
`inactive/dead`.

| # | Consumer | URL read at | Request issued at | Unit |
|---|---|---|---|---|
| 1 | Brain model gateway | `brain/src/brain/app.py:972` (default `app.py:196`); env `brain.env:64` `BRAIN_TIER_A_URL=http://127.0.0.1:18300`, confirmed in `/proc/3111324/environ` | `brain/src/brain/gateway/gateway.py:769` (stream), `:988` (post); health `gateway.py:555` | `brain.service:324` |
| 2 | Warm loop | `brain/src/brain/context/warm_loop.py:431` | via the gateway; period `warm_loop.py:109` `PREFIX_WARM_PERIOD_S = 120.0` — **not** 60 s, and Tier A not Tier B | in-process, `brain.service` |
| 3 | Perception SEV | `perception/src/perception/sev.py:1246`; env `perception.env:313` `PERCEPTION_SEV_URL=http://127.0.0.1:18300` | `perception/src/perception/sev.py:1267` — its **own `http.client`, not through the gateway** | `perception.service` |
| 4 | Brain startup / align probes | `app.py:574` (`/v1/models`), `app.py:1414` → `context/align.py:154,248-261` (`/metrics`), `app.py:2338` (prefix-cache), `app.py:2664` + `context/prelude.py:461-462` → `context/tokenizer.py:95,138-139` (`/tokenize`) | same | `brain.service` |
| 5 | Console — **not** a consumer | `brain/src/brain/console/health.py:83` hard-codes `http://127.0.0.1:8000/health`, no env read | — | **probes a closed port and names a dead unit** |
| 6 | `deploy/wait-engine.sh:125-126` | would resolve `BRAIN_TIER_A_URL` → `http://127.0.0.1:18300/health` | **never invoked with `tier-a`**: `brain.service:280,290` call it only for `tts` and `stt` | — |
| 7 | Bench scripts, not running | `bench/49/gx10-1/bench/contend.py:27` | — | no unit, no timer |

**Volume**, ledger `source='model_gateway'`, tier `a`, 24 h, **n = 1,164**:
`warm/stream_turn` 779, `turn/stream_turn` 212, `appraiser/complete_json` 158,
`history_summary/stream_turn` 9, six singletons. Perception SEV over the same
window: `sev_event` 941, `sev_dropped` 62, `sev_silent` 41, `sev_recovered` 15.

**Nothing else.** `systemctl --user list-timers --all` lists 2 timers, neither
Hexapod's; `crontab -l` → no crontab for ryan.

### Loopback today against the link, as a number

From the table in correction 3: **loopback avg 0.051 ms (n=100), fabric avg
0.727 ms (n=100), fabric floor 0.155 ms.** Each `:18300` consumer above becomes
a cross-box call in the one-model layout, at **+0.10 ms at the floor and +0.60
to +0.68 ms at the mean** per round trip. At the observed tier-`a` rate of 1,164
gateway calls plus 941 SEV events in 24 h, that is **about 2,100 round trips a
day** acquiring that adder — stated as a number, with no verdict attached.

## E.5 — What stays

**Nothing in this part proposes moving any of these.**

* **The head link.** `enP7s7 UP 192.168.88.1/24` is gx10-1's side; the Pi is
  `192.168.88.2` on that /24 and `10.0.0.43` on Wi-Fi —
  `deploy/brain.env.example:610-611` is explicit that these are the same
  endpoint on two networks, and `:625` uses the Wi-Fi address while the live
  `brain.env:129` and `perception.env:34` both use the head link. Camera
  `http://192.168.88.2:8765/camera/latest.jpg`; daemon base
  `http://192.168.88.2:8000` (`perception.env:161`). RTT 1.003 / 1.634 / 2.102
  ms, n=20. **Both Pi↔gx10-1 sockets (A2 and A6) terminate here.**
* **The brain's unit.** `brain.service`, `ActiveState=active`, PID 3111324
  (`MainPID=3111318`), `ExecStart=/home/ryan/.local/bin/uv run brain` from the
  working tree, `EnvironmentFile=-/home/ryan/.config/hexapod/brain.env`. Listens
  `BRAIN_PORT=18792` on `BRAIN_HOST=127.0.0.1,10.0.0.44,192.168.88.1`; **the
  voice gateway is the same process** on `BRAIN_VOICE_PORT=18800`. RSS 0.43 GiB,
  8.0% of one core.
* **Head perception.** `perception.service`, `ActiveState=active`, PID 2947691,
  14 Hz, 754 MiB GPU + 0.38 GiB RSS, 43% of one core, three FP32 TensorRT plans.
  Also, per E.4, **the source of the 60 s `:8004` heartbeat and of the `:18300`
  SEV traffic** — both of which become cross-box calls under the reversal.

**Other interfaces present, for the record:** a second point-to-point
`enP2p1s0f0np0 192.168.201.1/30` (peer reachable, 0.295/0.744/0.923 ms, n=20),
`enp1s0f1np1` and `enP2p1s0f1np1` DOWN, `wlP9s9 10.0.0.44/24`, `docker0
172.17.0.1/16`.

## `deploy/speech-arm.sh:40` and `:217` — the premise the reversal breaks

Both lines encode one premise, stated sharply at `:30-31`: *"remote: stops
stt-nemo-speech, tts-qwen3-vc, tier-b-vllm … so this box's GPU holds Tier A
alone."*

**Line 40** — `# BRAIN_TIER_A_URL IS NEVER TOUCHED: Tier A stays on this box in
both arms` — is the **exclusion clause that closes the script's contract**. The
"WHAT IT EDITS" block at `:28-33` declares exactly three writable keys
(`BRAIN_VOICE_STT_URL`, `BRAIN_VOICE_TTS_URL`, `BRAIN_TIER_B_URL`), and line 40
is what makes that list closed. There is **no `set_key BRAIN_TIER_A_URL`
anywhere in the file and no `--tier-a-host` argument**.

**What breaks.** Under the corrected layout **Tier A is the only thing that
moves and speech is the thing that stays** — the exact inverse. So (a) "Tier A
stays on this box in both arms" is **false**; (b) the closed three-key list is
**wrong**, because `BRAIN_TIER_A_URL` becomes the one key that *must* be
rewritten and is the one key this script is documented never to write. **The
script cannot perform the corrected swap at all**: running either arm leaves
`brain.env:64` at `http://127.0.0.1:18300` pointing at a box that no longer
serves Tier A, and `app.py:972` → `app.py:1353` → `gateway.py:769`/`:988` keeps
dialling a dead local port. The clause at `:44-46` ("the brain's unit reads the
same three keys through `deploy/wait-engine.sh`, so the readiness barriers
follow the edit") inherits the breakage: **no barrier follows Tier A across the
swap**, and `brain.service` has no `wait-engine.sh tier-a` line (`:280`, `:290`
are `tts` and `stt` only) to correct even if it did.

**Line 217** — `say "  (BRAIN_TIER_A_URL untouched: Tier A stays on this box)"`
— is the **runtime half**. It sits **unconditionally** above the `if [ "$arm" =
remote ]` branch at `:222`, after the three `set_key` calls at `:214-216`. It is
a claim about the machine's post-state, not a comment: it is the line the
operator reads to conclude the edit was complete.

**What breaks.**

* **It prints a false statement, in both arms.** After the swap Tier A is on
  gx10-2, not "this box".
* **It is the point where a missing `set_key` becomes invisible.** Lines
  `:214-216` write three keys and each is echoed by `set_key`; `:217` explains
  the absence of a fourth. With Tier A now mobile that absence is a **defect**,
  but `:217` phrases it as a **deliberate safety property**, so an operator
  following the script's own output has no signal that `brain.env:64` is stale.
* **The swap inverts which stanza does the work.** `:216` writes
  `BRAIN_TIER_B_URL "http://${host}:8004"` — the key that drives E.4's 60 s gist
  heartbeat — while the script never touches `perception.env`, which holds its
  own copy of that value at `:302`. Under the corrected layout speech comes
  *back* to `127.0.0.1` while Tier A leaves, so `remote` and `local` no longer
  partition the boxes the way `:214-217` assume.
* **The `remote` arm's stop list at `:224` mis-fires.** It stops
  `stt-nemo-speech tts-qwen3-vc tier-b-vllm` "so this box's GPU holds Tier A
  alone" — after the swap those three are precisely the services that should be
  **running** here, and Tier A is the one that should not be.

**Current state on this box, as a reading and not a recommendation:** the
`remote` arm has evidently been run — `brain.env:65,91,92` all name
`192.168.200.2`, and `tier-b-vllm`, `tts-qwen3-vc` and `stt-nemo-speech` are all
`inactive/dead` locally. `BRAIN_TIER_A_URL` is indeed untouched at
`127.0.0.1:18300`, which today is **correct**, because Tier A is the local
`qwen38-flash` container. **That is the exact state line 217's premise describes,
and the exact state the corrected layout inverts.**

## Engine argv, recorded because the window design and Part A depend on it

```
vllm serve /hf/hub/models--RadixArk--Qwen3.8-Flash-Next-NVFP4/snapshots/7b71922…-fp8hybrid
  --served-model-name qwen3.8-flash-next --host 0.0.0.0 --port 8000
  --load-format safetensors --max-model-len 131072 --max-num-seqs 8
  --gpu-memory-utilization 0.70 --enable-prefix-caching --enable-chunked-prefill
  --max-num-batched-tokens 8192 -cc.cudagraph_mode=PIECEWISE
  -cc.splitting_ops=[…,"vllm::ple_mmap_lookup"] --no-enable-flashinfer-autotune
  --kv-cache-dtype auto --scheduling-policy priority --enable-prompt-tokens-details
  --enable-auto-tool-choice --tool-call-parser qwen3_coder --reasoning-parser qwen3
```

**`--enable-mm-embeds` is not in argv** (confirming results 50) and
**`--api-server-count` is not either**. `ShmSize=17179869184`.

> **CORRECTION 2026-09-20T09:00Z — `--enable-mm-embeds` IS in the argv now.**
> It was added at **07:40:49Z** in the announced recreate that bound `:18300`
> to loopback (`fdfda2b`), verified from the live image first to load nothing,
> allocate nothing and enter no configuration hash — it is an `InitVar`, and
> `get_hash_factors()` iterates `dataclasses.fields()`, which does not return
> InitVars, so the torch-compile cache key did not move. `'enable_mm_embeds':
> True` appears in the engine's own non-default args.
> **`--api-server-count` is still not passed**, and the argv above is otherwise
> unchanged: the recreate's dry run diffed itself against the live container
> and printed exactly two differences, the flag and the `-p` host address.
> The reading this correction does NOT change: results 52 A.5.2 established
> that a `video_embeds` input skips the front-end video processing, but **the
> grammar still has no `video_embeds` part**, so the flag alone does not open
> that path.

## What this part leaves open, and one thing noticed in passing

**Two things that do not close from this box, neither attributed:**

1. **The 119-request residual** between gx10-1's countable `:8004` callers
   (1,389 gist + 282 brain = 1,671) and gx10-2's ~1,790.
2. **The `Cached` contradiction** in the mincore cross-check — 12.01 GiB of
   claimed residency against 8.51 GiB of `Cached`, with the harness itself
   validated at 100 / 0 / 7.0 on a control. Both branches are given in
   correction 2; neither is chosen here.

**Noticed in passing, unrelated to this task and not touched:** a stale
`pytest tests/body/test_shell_audio.py` has been alive as **PID 1435739** for
**139,484 s ≈ 1.6 days**, 85,444 kB RSS. Stopping a process is by PID from its
unit or its own log line, never by pattern — recorded here rather than acted on.

**No recommendation is written in this part.** The brief is explicit: *"No
recommendation is written by a worker; Ryan chooses."*


# Closing matrix — planning session, 2026-09-20 07:03Z

Written from the parts above only; every cell names the part it rests
on. No worker wrote a recommendation and none is written here: the
rows are what each candidate does to the five stages of Part D, what
it costs to build, what it needs restarted, and what it does to
description quality. Ryan chooses. **Navigation:** this file carries
two Part C headings; the one at line 343 ("VARIANT A") is the
superseded reading (the engine beside speech on gx10-2) and **never
fit** on the corrected 93.95 GiB figure (its own correction block);
the one at line 499 is Ryan's corrected layout, and Part E's
references to C.3 point at it.

## The constraint every row meets

Part D: the stages that were optimised (4 the scheduler, 5 the
encoder) were already inside the bound today at +155 ms (676 against
521 ms p50, results 49 Part D). The stage that busts the bound is the
receiving API server's `mm_processor.apply()` (+2.40 s on a priority-0
voice turn, results 49 Part D), which runs on whatever is POSTed as
pixels or an mp4. Every candidate that moves a clip's work off that
server replaces it with **stage 3**, the upload and event-loop decode
of the payload at the receiving engine: un-abortable (A.4: the body is
read and `json.loads`'d on the loop before the handler, no `await`
between `serving.py:167` and `:194`), bounded only by payload size,
**and unmeasured**. Stage 3 lands on a voice turn only when the clip's
engine is also the voice turn's engine (Part D, "What the table
concludes"); a layout does not create or remove that sharing, the
choice of engine does.

## The candidates

| Candidate | Removes `apply()` from the voice engine | Stage 3 on the voice engine | Stage 1 (submission gate) | Build | Restart or recreate | Test bed | Description quality | Fits the one-model layout |
|---|---|---|---|---|---|---|---|---|
| **T. Tier B as is** (two-model; results 50 A–G) | Yes: the clip never reaches the voice engine | None (different engine, different loop) | As today: `SpeechProbe.busy()` 2,638 ms late, drops 10.2 % (Part D stage 1) | None | None | Live today | A 4B model's (results 02; Ryan's word: too weak, memory `model-choice-not-now`) | **Not beside the engine on gx10-2** (C.1 corrected: −3.30 GiB). Fits on gx10-1 after the engine leaves (E.1: the engine releases 93.95 GiB; Tier B holds 21.52 GiB GPU at 0.20, B.3) |
| **P. `is_embed` patch + render server** (pixels; results 50 Part H) | Yes: render is a separate GPU-less process (Part H R3: byte-identical tensor, 0.16–0.34 s wall) | **Yes, 25.08 MB (f5) or 33.44 MB (f8) per clip, unmeasured** (A.4) | Unchanged unless fixed separately | 35–45 lines across four files (A.3: render and derender `serving.py`, `protocol.py`, token-in `serving.py:167-176`), `deploy/` patch with four sha256 guards; a bool list on the wire | **Yes**: the engine's image carries the patch, so a recreate of the voice engine (an outage like 2026-09-19's, planned this time); render server started with the same `--model` string (Part H) | Tier B's venv as it stands: the placeholder path is byte-identical between 0.28.0 and the dev build (B.4) | The big model; same tensor as the front end produces (Part H R3) | Yes: render beside the engine on gx10-2 (C.5: 2.5–2.7 GiB, one core of 20) |
| **V. `video_embeds` grammar patch + standalone tower** (A.5) | Yes: an embeds input never enters the per-frame block (`qwen3_vl.py:1295` guarded by a pop the embeds path never fills, A.5.1) | **Yes, 13.93 MB per f8 clip (41.7 % of P), unmeasured**; "the same situation, smaller" (A.5.4) | Unchanged unless fixed separately | The `video_embeds` content part in `chat_utils.py` (none today, A.1); one line at `qwen2_vl.py:800-803` making `timestamps` metadata (A.5.1, the trap); `--enable-mm-embeds` (results 50); the tower under `--mm-encoder-only` (A.5.3; `arg_utils.py:1325`); SEV's client to send embeds | **Yes**: `--enable-mm-embeds` and the grammar patch are the voice engine's (recreate); the tower is a new process: 856.27 MiB of weights, ~3.3–3.5 GiB with the processor cache at 0 or ~11.3–11.5 GiB at defaults (B.5); starts from one 1.07 GiB shard plus 54.56 MB of index and config (A.5 shard read) | Tier B's venv for the grammar and embeds path (`qwen3_5.py` byte-identical, B.4); the tower needs this model's shard, so its first start is on the engine's box | The big model; no deepstack in this checkpoint, re-derived three ways (A.1, A.5), so nothing is dropped. `video_grid_thw` and `timestamps` preserved (A.1) | Yes: the tower beside the engine alone leaves 16.1 GiB at defaults or 24.1 with the cache off (B.5 corrected). Or on gx10-1 beside perception and speech, the 14 MB crossing the link |
| **E. Encoder-cache transfer** (A.2) | **No**: the receiving engine still runs `apply()` (`input_processor.py` has no EC symbol) | None new (connector-side transport) | Unchanged | Recreate with `--ec-transfer-config` (not `--ec-manager-config`); unsettled whether it works without an out-of-tree proxy (no in-tree consumer of `ec_items`) | Yes, recreate | Only the same-build twin (the parameter is absent in 0.28.0, B.4) | The big model | n/a: it does not remove the stage that busts the bound |
| **F. Forceful abort on Tier A's front end** (results 50 Part G (1), `50-clip-path.md:1886-1900`) | No | n/a | Unchanged | SEV has no abort today (`conn` is a method local, Part D stage 4); a client change | None | Live engine only | The big model | Yes, but removes a fifth to a quarter of a 1.2–2.5 s cost; **does not reach the bound** |

## Two items that apply to every row

- **Stage 1, the submission gate.** No zero-round-trip turn-in-flight
  or VAD signal exists on gx10-1 (Part D stage 1, all four candidates
  ruled out individually); the onset is born at `turn_end.py:381` and
  published nowhere. A new writer and a reader, small, existing
  nowhere; it stops only clips not yet started, on any layout, and is
  the only control that is entirely ours.
- **Stage 3's number.** Unmeasured and un-measurable in this task.
  The measurement Part D names: the Tier B test bed, a real f8 payload
  (P) or a real embeds part (V), a reactive gate at 25–60 Hz because
  admission varies 2.7–4.0 s, never against the robot's engine. An
  engine-side fix (stream the body, decode off the loop) is a vLLM
  change, not a layout.

## The layout, from Parts C (corrected) and E

| | One-model: the engine alone on gx10-2, speech on gx10-1 (Ryan's preference) | Two-model: as today, or Tier B rehomed |
|---|---|---|
| Memory on gx10-2 | 93.95 GiB engine, margin +27.68 (+27.53 after the table's 0.148 GiB resident share); the tower (V) leaves 16.1 / 24.1 GiB (C.1, B.5 corrected) | Tier B cannot stay beside the engine (−3.30 GiB) |
| Memory on gx10-1 | The engine releases 93.95 GiB; STT + TTS arrive at RSS 20.13 GiB, GPU 7,286 MiB, one core, 6.6 GB of models plus a 3.89 GiB image (C.3); body perception has no numbers yet (E.1) | Tier B fits on gx10-1 after the engine leaves (21.52 GiB GPU) |
| GPU sharing on gx10-1 | Speech beside head perception (1.12 GiB, 8.5 % SM, 43 % of one core at 14 Hz, E.2). Ryan's hypothesis splits: memory and SM favour it (engine 84× and 26.9 % against 8.5 %), CPU is the reverse (engine 2.0 %). No speech process exists on gx10-1 to measure; E.2's window: three arms, at the gateway, p50/p95/p99/max, load swept 7/14/15 Hz | Unchanged from today |
| The hop | No hop removed or added; two URLs change from fabric to loopback (E.3) and the voice engine's callers on gx10-1 (brain `BRAIN_TIER_A_URL`, SEV `PERCEPTION_SEV_URL`, the warm loop, E.4) change from loopback to the link: min 0.155–0.175 ms, mean 0.66–0.73 ms (E.4; the brief's 0.42 was a two-packet ping, corrected) | Unchanged |
| Consumers to repoint | Perception's gist stage hits Tier B every 60 s (`gist.py:489`, `GIST_EVERY_S` at `:130`, 1,389 calls in 24 h, E.4): dropping Tier B means repointing `PERCEPTION_GIST_URL` or gating the stage | None |
| Things that break or must be decided | `deploy/speech-arm.sh:217` prints "BRAIN_TIER_A_URL untouched: Tier A stays on this box" unconditionally (E, its section); the engine's bind on gx10-2 is a decision, not an inheritance (C.4: every engine there binds the link, :18300 on gx10-1 binds 0.0.0.0 today); STT takes its api key as a plain argv (C.3), a move is the moment to put it in the environment | The :18300 bind decision stands regardless |
| Stage 3 | Present whenever the clip's engine is the voice engine, which the one-model layout is by definition | Absent for T; present for P and V if the big model describes |

## What is decided by this file and what is not

Decided by the parts: E does not remove the stage that matters; F does
not reach the bound; T meets the bound today at the 4B model's quality
and cannot share gx10-2 with the engine; P and V both remove the
busting stage and both install stage 3, V at 42 percent of P's bytes
and with the tower as a second process on the GPU; the one-model
layout fits with the engine alone and does not by itself change any
stage's verdict. Not decided, and not decidable from reads: stage 3's
cost (the next measurement, on the Tier B test bed); whether speech
beside perception on gx10-1 costs a tail (E.2's window); and the
choice between T's quality and P or V's build, which is Ryan's.
