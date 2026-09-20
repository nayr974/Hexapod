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
