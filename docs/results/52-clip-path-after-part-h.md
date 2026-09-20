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
