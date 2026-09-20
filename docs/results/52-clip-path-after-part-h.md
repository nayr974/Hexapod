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

**The link** is measured: `192.168.200.1` ↔ `192.168.200.2`, RTT **0.42 ms**,
0 % loss (results 50 Part H), against loopback today.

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
loss (results 50 Part H). A second /30 exists on `enP2p1s0f0np0`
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
