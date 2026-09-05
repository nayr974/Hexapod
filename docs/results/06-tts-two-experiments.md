# Task 06 results: two bounded TTS experiments

Brief: `docs/tasks/06-tts-two-experiments.md`.
Box: `gx10-1` (DGX OS / Ubuntu 24.04.4 LTS arm64, NVIDIA GB10, sm_121).
Date: 2026-09-05.
Raw output, scripts, logs and any listening sets: `bench/06/`.

## Preconditions

Captured 2026-09-05T21:53:48+00:00 in a single pass, before any TTS work. Raw
record with every command and its output: **`bench/06/logs/preconditions.md`**,
citing the verbatim capture `bench/06/logs/preconditions-raw.txt`. Nothing
needed `sudo`; the system Python was never used; **no process was signalled,
started or stopped by the capture** — both tiers were left exactly as task 05
finished them.

### The two tiers, as task 05 left them

| tier | port | PID | `/health` | up since | uptime at capture | `--gpu-memory-utilization` | `--speculative-config` |
|---|---|---|---|---|---|---|---|
| A | 8000 | **4086353** | **200** | 2026-09-05 17:48:44 | 4 h 05 m | **0.45** | **absent** (`grep -c` → 0) |
| B | 8004 | **1176880** | **200** | 2026-09-04 22:00:35 | 23 h 53 m | **0.20** | absent (`grep -c` → 0) |

Both `/proc/<pid>/cmdline` are quoted in full in `bench/06/logs/preconditions.md`
§3; `ss -ltnp` confirms each PID owns its port. These are the PIDs the brief
names. **Neither tier was restarted, signalled or otherwise touched at any point
in this task**, and both were still `/health` 200 on the same PIDs after Part A
finished (`bench/06/logs/fish-fp16-stop.txt`).

### No TTS engine running

```
$ ss -ltnp | grep -E '801[0-3]'          (no output)
port 8010: 000   port 8011: 000   port 8012: 000   port 8013: 000
```

`000` is curl's "could not connect": **nothing on 8010–8013**, and `nvidia-smi`
showed no third CUDA context. Only Tier A (51 741 MiB) and Tier B (19 678 MiB)
held GPU memory, 69.7 GiB of the 121.63 GiB unified pool.

### Box state

```
$ uptime
 21:53:48 up 1 day, 16:23,  6 users,  load average: 0.39, 0.31, 0.28

$ free -h
               total        used        free      shared  buff/cache   available
Mem:           121Gi        76Gi        18Gi       244Mi        28Gi        45Gi
Swap:           15Gi        12Gi       3.4Gi

$ grep -E 'MemFree|MemAvailable|^Cached|SwapFree' /proc/meminfo
MemFree:        19255824 kB      (18.4 GiB)
MemAvailable:   47565344 kB      (45.4 GiB)
Cached:         28690544 kB      (27.4 GiB)
SwapFree:        3603792 kB      (3.4 GiB of 15 GiB)
```

`MemFree` is recorded apart from `MemAvailable` because task 04 established that
CUDA's free figure on GB10 follows `MemFree`, and task 05 found the number that
decides whether vLLM-Omni's stage 1 can create its CUDA context is `MemFree` at
the instant it forks.

**This was not a quiet box.** A second agent was building a Docker image on the
same node throughout Part A (`docker build … faster-qwen3-tts-dgx-spark:local`)
— CPU and network only, no GPU and no CUDA context, but it competes for page
cache and for `MemFree`. Swap was 12 GiB used of 15 GiB, carried forward from
task 05.

### The levers, and when they were used

| lever | used | record |
|---|---|---|
| task 05's page-cache drop (`posix_fadvise(POSIX_FADV_DONTNEED)` on the checkpoints) | **once**, 21:55:09, immediately before the Part A serve. `MemFree` 16.0 → **30.6 GiB**, `Cached` 29.5 → 14.9 GiB, 25 files / 66.3 GiB touched | `bench/06/logs/fish-fp16-start.txt` |
| `keep_memfree.sh`, the repeating reaper | **not used** — one pass was enough | — |
| task 04's context rule | nothing further needed: **no `cudaSetDevice` / `CUDA_ERROR_OUT_OF_MEMORY` occurred in this task**, so there is nothing to quote | — |
| Tier A's fraction | **unchanged at 0.45** | — |
| one TTS engine at a time | held: Fish on `:8010` was the only one, up 21:55:23 → 22:05:30 | `bench/06/logs/fish-fp16-stop.txt` |

The drop was run because `MemFree` had fallen to **16.0 GiB** by launch time,
against the **40.5 GiB** task 05's successful Fish start had at its banner, and
task 05's two stage-1 CUDA-context OOMs at 3.2 and 8.5 GiB.
`bench/06/engines/fish_fp16/drop_pagecache.py` is a byte-for-byte copy of task
05's; it needs no `sudo` and deletes nothing.

## Part A: Fish s2-pro on the vendor's fp16-codec recipe

Done 2026-09-05 21:53–22:07 UTC. Everything below is what this box did, with the
command that did it. **Raw:** `bench/06/engines/fish_fp16/` (the recipe, a copy
of task 05's `serve.sh` and its page-cache scripts), `bench/06/logs/` (the serve
log, the rendered deploy config, the `MemFree` sampler, the start/stop records)
and `bench/06/runs/partA/` (the probe, both samplers, the harness run).

**Answer first.** The vendor's `extra:` block runs, the codec really does load in
fp16, and it changes **nothing that matters**: RTF 2.09 against task 05's 2.14,
first audio 0.489 s against 0.496 s, GPU pinned at 95 % either way. Step 2 was
therefore **not run** — the brief's own gate.

### The merged YAML, verbatim

Source file: **`bench/06/engines/fish_fp16/fish_qwen3_omni.gx10-fp16.yaml`**,
which is `bench/05/engines/fish_omni/fish_qwen3_omni.gx10.yaml` with the brief's
seven `extra:` keys and **nothing else** changed. `serve.sh` renders it with
`GPU_MEM_UTIL=0.145` (split 11:4 → 0.1063 / 0.0387) and `MAX_MODEL_LEN=4096`
over both stages, exactly as task 05's `serve.sh` does, into
**`bench/06/logs/fish-fp16-deploy-gmu0.145-ctx4096.yaml`**
(sha256 `97ddbe9eddf5247142d786755bada85e0592efbe47b2147e9c72ab56462fc080`).
That rendered file — the config the engine actually read — is this, comments
stripped:

```yaml
async_chunk: true
enable_chunked_prefill: false

connectors:
  connector_of_shared_memory:
    name: SharedMemoryConnector
    extra:
      codec_streaming: true
      connector_get_sleep_s: 0.001          # task 05: 0.01  -- task 06 Part A
      connector_get_max_wait_first_chunk: 3000
      connector_get_max_wait: 300
      # ~21 Hz codec; 25 frames ~= 1.16s of audio.
      codec_chunk_frames: 25
      codec_left_context_frames: 25
      initial_codec_chunk_frames: 4
      # --- task 06 Part A: the vendor fp16-codec block, six added keys ---
      fish_speech_tensor_codes: true
      fish_speech_single_initial_chunk: true
      fish_speech_backlog_codec_chunk_frames: 50
      fish_speech_dac_dtype: fp16
      fish_speech_dac_max_padded_frames: 256
      fish_speech_dac_max_batch: 0

stages:
  - stage_id: 0
    max_num_seqs: 4
    gpu_memory_utilization: 0.1063        # rendered by serve.sh
    enforce_eager: false
    trust_remote_code: true
    enable_prefix_caching: false
    async_scheduling: false
    max_num_batched_tokens: 4096
    max_model_len: 4096
    devices: "0"
    output_connectors:
      to_stage_1: connector_of_shared_memory
    default_sampling_params:
      temperature: 0.8
      top_k: 30
      top_p: 0.9
      max_tokens: 2048
      seed: 42
      repetition_penalty: 1.0

  - stage_id: 1
    max_num_seqs: 1
    gpu_memory_utilization: 0.0387        # rendered by serve.sh
    enforce_eager: true
    trust_remote_code: true
    enable_prefix_caching: false
    async_scheduling: false
    max_num_batched_tokens: 4096
    max_model_len: 4096
    devices: "0"
    input_connectors:
      from_stage_0: connector_of_shared_memory
    default_sampling_params:
      temperature: 0.0
      top_p: 1.0
      top_k: -1
      max_tokens: 65536
      seed: 42
      repetition_penalty: 1.0
```

### The diff against task 05's

`diff -u` of the two **rendered** configs (task 05's
`bench/05/logs/fish-deploy-gmu0.145-ctx4096.yaml`, sha256 `525e5917…`, against
task 06's `97ddbe9e…`), comments stripped from both:

```diff
@@ -6,13 +6,20 @@
     name: SharedMemoryConnector
     extra:
       codec_streaming: true
-      connector_get_sleep_s: 0.01
+      connector_get_sleep_s: 0.001          # task 05: 0.01  -- task 06 Part A
       connector_get_max_wait_first_chunk: 3000
       connector_get_max_wait: 300
       # ~21 Hz codec; 25 frames ~= 1.16s of audio.
       codec_chunk_frames: 25
       codec_left_context_frames: 25
       initial_codec_chunk_frames: 4
+      # --- task 06 Part A: the vendor fp16-codec block, six added keys ---
+      fish_speech_tensor_codes: true
+      fish_speech_single_initial_chunk: true
+      fish_speech_backlog_codec_chunk_frames: 50
+      fish_speech_dac_dtype: fp16
+      fish_speech_dac_max_padded_frames: 256
+      fish_speech_dac_max_batch: 0
 
 stages:
   - stage_id: 0
```

**That is the whole diff.** The two memory fractions, both contexts, both
`max_num_seqs`, `enforce_eager`, the sampling params, `codec_chunk_frames`,
`codec_left_context_frames` and `initial_codec_chunk_frames` are identical to
task 05's.

### The vendor block this came from, quoted verbatim

`/home/ryan/venvs/vllm-omni/lib/python3.12/site-packages/vllm_omni/deploy/fish_qwen3_omni_high_concurrency_single_gpu.yaml`
(sha256 `74af7323ebb7ad95ce7004e16bb55376ab96517376042fc244e02ff70e15b6ab`),
whose own header says it "keeps the optimized Fish runtime path explicit instead
of changing the default `fish_qwen3_omni.yaml` deployment". Its `extra:` block:

```yaml
connectors:
  connector_of_shared_memory:
    name: SharedMemoryConnector
    extra:
      codec_streaming: true
      connector_get_sleep_s: 0.001
      connector_get_max_wait_first_chunk: 3000
      connector_get_max_wait: 300
      fish_speech_tensor_codes: true
      fish_speech_single_initial_chunk: true
      fish_speech_backlog_codec_chunk_frames: 50
      fish_speech_backlog_load_threshold: 0.75
      codec_chunk_frames: 25
      codec_left_context_frames: 25
      initial_codec_chunk_frames: 4
      fish_speech_dac_dtype: fp16
      fish_speech_dac_max_padded_frames: 256
      fish_speech_dac_max_batch: 0
```

**One key of that block is not in the brief's list and was not applied**:
`fish_speech_backlog_load_threshold: 0.75`. It is left absent, and the code's
own default for it is `0.75` (`stage_input_processors/fish_speech.py:73`), so
the running configuration is the vendor's on that key too. The vendor recipe's
`gpu_memory_utilization` 0.72 + 0.18 = 0.90 of the device and its
`max_num_seqs: 64` / `64` are **not** taken: the brief says the `extra:` block
applied to task 05's memory fractions, and 0.90 cannot start beside Tier A and
Tier B in any case.

### Serving it

```bash
# 21:55:09 -- the page-cache drop, because MemFree had fallen to 16.0 GiB
python3 bench/06/engines/fish_fp16/drop_pagecache.py
#   fadvise DONTNEED on 25 files, 66.3 GiB of file
#   MemFree  16.0 -> 30.6 GiB ;  Cached 29.5 -> 14.9 GiB

# 21:55:23 -- the serve, task 05's command against the new recipe
GPU_MEM_UTIL=0.145 MAX_MODEL_LEN=4096 DETACH=1 \
  LOG=bench/06/logs/fish-fp16-gmu0.145-ctx4096.log \
  bash bench/06/engines/fish_fp16/serve.sh
# -> /home/ryan/venvs/vllm-omni/bin/vllm-omni serve fishaudio/s2-pro --omni \
#      --revision 1de9996b6be38b745688de084d87a5633f714e4e \
#      --host 127.0.0.1 --port 8010 \
#      --deploy-config bench/06/logs/fish-fp16-deploy-gmu0.145-ctx4096.yaml \
#      --trust-remote-code
```

| | task 06, fp16 recipe | task 05, same fractions |
|---|---|---|
| `MemFree` before the start | **16.0 GiB**, → **30.6 GiB** after the page-cache drop | 40.5 GiB at the banner (after its own drop) |
| launched | 21:55:23 | 18:04:12 |
| `/health` 200 | **21:57:39** | 18:06:28 |
| **time to ready** | **136 s** | **136 s** |
| `MemFree` when stage 1 forked | **4.08 GiB** — and it started anyway, in 4.7 s | 18.0 GiB |
| PIDs | api **492870**, stage 0 493250, stage 1 494843 | api 4145281 |

**A note worth carrying forward.** Task 05 recorded stage-1 CUDA-context OOM at
`MemFree` 3.2 and 8.5 GiB and success at 18.0, and read that as the constraint.
This start succeeded with **4.08 GiB** of `MemFree` at the fork. So `MemFree` at
the fork is *a* pressure, not a threshold; task 05's failures at 8.5 GiB had a
fourth engine loading beside them, and this one did not. Nothing was changed to
achieve it and no `CUDA error: out of memory` appeared in this task at all.

### The log lines that confirm each key was read

`bench/06/logs/fish-fp16-gmu0.145-ctx4096.log`. **One key of the seven produces
a log line, and it is the important one.** Verbatim (ANSI colour stripped):

```
(StageEngineCoreProc_stage1_replica0 pid=494843) INFO 09-05 21:57:29
  [fish_speech_dac_decoder.py:230] Fish Speech DAC codec loaded from
  /home/ryan/.cache/huggingface/hub/models--fishaudio--s2-pro/snapshots/1de9996b6be38b745688de084d87a5633f714e4e/codec.pth
  (device=cuda, dtype=torch.float16, sample_rate=44100)
```

Task 05's line at the same `fish_speech_dac_decoder.py:230` read
`dtype=torch.float32` (`bench/05/runs/fish-util/README.md` §2). **`fish_speech_dac_dtype: fp16` is
confirmed read and applied.**

A second line, emitted once on the first decode, confirms the initial-chunk
path — `frames=4` is `initial_codec_chunk_frames: 4` and `batch=1` is the
decode-group size the two `dac_max_*` keys bound:

```
(StageEngineCoreProc_stage1_replica0 pid=494843) INFO 09-05 22:00:57
  [fish_speech_dac_decoder.py:378] DAC decoder: frames=4 q=10 uniq=40
  range=[44,2688] batch=1
```

The other five keys **produce no log line at all** in vllm-omni 0.28.0. Where
each is read, found by `grep -rn <key> --include='*.py'` over
`/home/ryan/venvs/vllm-omni/lib/python3.12/site-packages/vllm_omni/`:

| key | read at (file:line) | what the code does with it | log line? |
|---|---|---|---|
| `fish_speech_dac_dtype: fp16` | `model_executor/models/fish_speech/fish_speech_dac_decoder.py:61` (`_get_dac_dtype`, default `"float32"`), applied at `:225` `codec = codec.to(device=device, dtype=self._dac_dtype)` | loads the DAC decoder's weights in fp16 | **yes**, `:230`, quoted above |
| `fish_speech_tensor_codes: true` | `model_executor/stage_input_processors/fish_speech.py:23` (`_use_tensor_code_payload`, default `False`) | stage 0 → stage 1 payload carries codes as a tensor instead of a list | no |
| `fish_speech_single_initial_chunk: true` | `model_executor/stage_input_processors/fish_speech.py:179` (`_cfg_bool`, default `False`) | **only the first** emitted chunk uses `initial_codec_chunk_frames`; every later chunk is the steady size. Measured below — it is the one key with a visible effect on delivery | no (but see the `frames=4 … batch=1` line, and §"chunk granularity") |
| `fish_speech_backlog_codec_chunk_frames: 50` | `model_executor/stage_input_processors/fish_speech.py:62` (`_select_backlog_chunk_size`) | grows the chunk to 50 frames **only when** `active_requests / max_num_seqs ≥ fish_speech_backlog_load_threshold` (0.75). Stage 0 runs `max_num_seqs: 4` here and this task sends one request at a time, so `load_factor = 0.25` and the branch **never fires** — the key is read and then declines to act | no |
| `fish_speech_dac_max_padded_frames: 256` | `model_executor/models/fish_speech/fish_speech_dac_decoder.py:103` | bounds a *batched* decode group by padded frames (`_iter_bounded_groups`, `:392`) | no |
| `fish_speech_dac_max_batch: 0` | `model_executor/models/fish_speech/fish_speech_dac_decoder.py:109` | bounds a batched decode group by count; `0` means unbounded, i.e. **the same as the default**, and `:395` short-circuits when both bounds are ≤ 0 | no |
| `connector_get_sleep_s: 0.001` | **nowhere.** `grep -rn 'connector_get_sleep_s' --include='*.py'` over the whole of `vllm_omni/` and `vllm/` returns **no hits**; the string appears only in the shipped `vllm_omni/deploy/*.yaml` files. `SharedMemoryConnector.__init__` (`distributed/omni_connectors/connectors/shm_connector.py:27`) stores `config` and reads only `stage_id`; there is no generic `extra` fan-out | **no, and it cannot** |

Two of these matter for reading the result:

- **`connector_get_sleep_s` is a dead key in 0.28.0.** Task 05's addendum
  (`bench/05/runs/fish-util/README.md` §3) listed it as "read at: connector".
  It is not, in this version. Neither the 0.01 task 05 ran nor the 0.001 this
  task ran can have changed anything, and no 10 ms connector poll was ever in
  the loop.
- **`fish_speech_backlog_codec_chunk_frames` is inert at concurrency 1.** It is
  a high-concurrency key in a high-concurrency recipe, and this box's TTS load
  is one utterance at a time. Same for the two `dac_max_*` bounds, which only
  shape *batched* decode groups; the decoder logged `batch=1`.

So of the seven, exactly **one** (`fish_speech_dac_dtype`) and arguably a second
(`fish_speech_single_initial_chunk`) can act on a single-stream request on this
box. That is the whole reason the numbers below barely move.

### Step 1 — the task 05 utilisation probe on item 06

Same command shape as `bench/05/runs/fish-util/README.md`: **one synthesis of
manifest item 06** (45 words, the longest neutral item), through
`bench/05/adapters/fish_omni.py` **unmodified**, streamed, with an `nvidia-smi`
sampler beside it. The probe is `bench/06/runs/partA/probe.py` (it imports task
05's adapter; nothing in `bench/05/` was modified), the sampler is
`bench/06/runs/partA/sample_util.sh`:

```bash
nvidia-smi --query-gpu=utilization.gpu,power.draw,clocks.sm \
    --format=csv,noheader,nounits -l 1          # -> runs/partA/util-1hz.csv
nvidia-smi --query-gpu=utilization.gpu,power.draw,clocks.sm \
    --format=csv,noheader,nounits --loop-ms 200 # -> runs/partA/util-200ms.csv
/home/ryan/venvs/vllm-omni/bin/python bench/06/runs/partA/probe.py \
    --label 1Hz  --out bench/06/runs/partA/synth-1hz.jsonl
/home/ryan/venvs/vllm-omni/bin/python bench/06/runs/partA/probe.py \
    --label 200ms --out bench/06/runs/partA/synth-200ms.jsonl
```

RTF is computed exactly as task 05's probe computed it —
`rtf_gen = (last_audio − ttfa) / audio_s`, `rtf_total = last_audio / audio_s`.

| run | chunks | audio | TTFA | last audio | `rtf_gen` | `rtf_total` |
|---|---|---|---|---|---|---|
| **task 06** with the 1 Hz sampler | 41 | 15.047 s | **0.507 s** | 31.557 s | **2.064** | 2.097 |
| **task 06** with the 200 ms sampler | 41 | 15.186 s | **0.488 s** | 31.562 s | **2.046** | 2.078 |
| *task 05* with the 1 Hz sampler | 50 | 15.325 s | 0.511 s | 32.766 s | *2.105* | 2.138 |
| *task 05* with the 200 ms sampler | 50 | 15.232 s | 0.508 s | 33.037 s | *2.136* | 2.169 |

And through the harness itself, one item, so the number is comparable with task
05's Part C table row:

```bash
python3 bench/05/tts_feed.py --engine fish_omni \
  --manifest bench/05/text/manifest.tsv \
  --limit-ids bench/06/runs/partA/limit-ids-06.txt \
  --out bench/06/runs/partA/harness-06
```

| | **task 06, fp16 recipe** | **task 05**, item 06 of the 40-item pass | task 05, 40-item p50 |
|---|---|---|---|
| RTF (`last audio − first text` / audio) | **2.092** | 2.118 | 2.142 |
| RTF generation-only (`rtf_gen`) | **2.059** | 2.085 | 2.020 |
| TTFA | **0.489 s** | 0.496 s | 0.496 s |
| native rate | **44 100 Hz**, mono PCM16, read from the engine's own WAV header in `load()` | 44 100 Hz | 44 100 Hz |
| socket chunks for the item | 42 | 58 | — |
| harness `granularity_ms` p50 | **325.2** (min 92.8, max 743.0) | 92.9 (min 92.8, max 743.0) | 92.9 |
| underruns (events / gap) | 13 / 16.625 s (engine 12 / 14.508 s) | 21 / 16.865 s (engine 15 / 13.574 s) | 331 events / 229.2 s over 40 items |

**GPU utilisation over the synthesis window** (`bench/06/runs/partA/analyse_util.py`,
window = the probe JSONL's `sent` → `done`; `util-summary.txt` beside it):

| sampler | samples in window | GPU util | power | SM clock |
|---|---|---|---|---|
| **task 06**, 1 Hz | 33 | **mean 93.2 %**, p50 95, p90 96, max 96 (one boundary sample at 33) | mean 27.12 W, p90 27.91, max 28.06 | 2411 MHz (one 2405) |
| **task 06**, 200 ms | 160 | **mean 94.5 %**, p50 95, p90 95, min 83, max 95 | mean 27.99 W, p90 28.52, max 28.63 | **2411 MHz flat** |
| *task 05*, 1 Hz | 34 | *mean 95.3 %*, p50 95, p90 96, min 94, max 96 | mean 28.23 W | 2411 MHz flat |
| *task 05*, 200 ms | 133 | *mean 95.2 %*, p50 95, p90 96, min 94, max 96 | mean 28.71 W | 2411 MHz (one 2405) |

Idle before the request, same files: util p50 **0 %**, power p50 9.77 / 10.43 W.
As in task 05, the 200 ms poll resolves the same distribution as the 1 Hz one,
the SM clock sits at its 2411 MHz ceiling throughout, and 27–29 W is nowhere
near the GB10 envelope. **It is still compute-bound at 95 % for the whole 31 s
while emitting 15 s of audio, and the fp16 codec did not change that.**

#### Chunk granularity: the one thing that did change, and it got worse

The harness's `granularity_ms` p50 moved 92.9 → 325.2 ms, but that column counts
*socket reads*, so the real comparison is the burst structure of item 06 — the
same item, the same adapter, the same `read_size`, from the two `items.jsonl`
files:

| | task 05 | task 06, fp16 recipe |
|---|---|---|
| first burst | 16 384 B = **185.8 ms** at 0.496 s | 16 384 B = **185.8 ms** at 0.489 s |
| next five bursts | **185.8 ms each**, spaced 0.391 / 0.408 / 0.402 / 0.408 / 0.429 s | *(none — straight to the steady size)* |
| steady bursts | 102 400 B = **1 161 ms**, spaced ≈ 2.43 s | 102 400 B = **1 161 ms**, spaced ≈ 2.40 s |
| bursts over the item | 24 | 15 |

`initial_codec_chunk_frames: 4` is 4 codec frames = 185.8 ms of 44.1 kHz audio;
`codec_chunk_frames: 25` is 1 161 ms. Task 05, with
`fish_speech_single_initial_chunk` **absent** (i.e. `False`), emitted the 4-frame
chunk repeatedly for the first ~2.5 s of each sentence before switching to
25-frame chunks. With the key **on**, only the very first chunk is small and
every one after it is a 1.16 s block. **First audio is unchanged; the ramp-in
after it is five times coarser.** For a robot that has to keep a speaker fed,
that is the wrong direction, and it is the only behavioural change the recipe
produced.

### Step 2 — not run, and why

The brief's gate: *"If RTF is under about 1.2: the full paced 40-item pass … If
it is still above that, stop after step 1 and record it; the listening pass
would only show what task 05 already showed."*

**RTF is 2.09 (harness), 2.05–2.06 `rtf_gen` (probe).** That is 1.7× the gate and
within 2 % of task 05's 2.14 / 2.02. Step 2 was therefore **not run**: no 40-item
pass, no `bench/06/listen/fish_fp16/` folder, no fidelity or intelligibility
column, no `bench/06/runs/TABLE.md` row for Fish. Part C for Fish does not apply
either, since it is defined on "whichever of A and B produced a listening
folder". Nothing about voice quality, cloning or tag handling was re-measured;
task 05's Fish column stands unchanged.

### Footprint

`nvidia-smi`'s aggregate `Memory-Usage` reads `Not Supported` on GB10, so these
are per process (`bench/06/logs/fish-fp16-footprint-after-start.txt`,
`…-after-probe.txt`).

| | task 06, fp16 recipe | task 05 |
|---|---|---|
| stage 0 GPU | 13 494 MiB at ready → **14 360 MiB** after the first requests | 14 360 MiB |
| stage 1 GPU | 594 MiB at ready → **815 MiB** after | **1 583 MiB** |
| **total GPU held** | **14 360 + 815 = 14.82 GiB** | 15.57 GiB |
| peak RSS `VmHWM` (api / stage 0 / stage 1) | 1.85 / 8.39 / **5.15 GiB** | 1.72 / 8.55 / 5.38 GiB |
| `free -h` with the server up | `MemFree` 5.5 GiB, `MemAvailable` 23 GiB, swap 12 Gi used | — |
| `free -h` released on stop | **5.5 → 28.0 GiB (+22.5)** | 21.0 → 40.9 GiB (+19.9) |

**The fp16 codec is worth 0.75 GiB.** Stage 1's GPU footprint halves — 1 583 →
815 MiB — because the DAC decoder's weights load in fp16. That is the one
unambiguous, if small, win, and stage 0 is untouched at 14 360 MiB.

### Stopped

```
22:05:30  kill 492870          # the vllm-omni API server; both stage engine
                               # cores are its children and went with it
22:06:53  ps -eo pid,cmd | grep -c '[v]llm-omni serve fishaudio'   -> 0
          ps -eo pid,comm | grep -c '[S]tageEngi'                  -> 0
          ss -ltnp | grep -E '801[0-3]'                            -> (nothing)
          curl :8010/health                                        -> 000
          nvidia-smi --query-compute-apps                          -> only
              42621 (gnome-remote-desktop), 1177096 (Tier B), 4087293 (Tier A)
          free -h: MemFree 29 333 820 kB = 28.0 GiB (was 5.5 with Fish up)
          :8000 /health 200  PID 4086353   :8004 /health 200  PID 1176880
```

Record: `bench/06/logs/fish-fp16-stop.txt`. **`:8010` is free and no TTS engine
is resident.** Both tiers are the same PIDs on the same command lines they had
at the preconditions capture.

### The sentence

**Fish s2-pro cannot speak live on this box in any shipped vLLM-Omni recipe:
RTF 2.14 on the default recipe (task 05) and 2.09 on the vendor fp16-codec
recipe, with first audio 0.496 s and 0.489 s and the GPU pinned at 95 % for the
whole synthesis either way — the fp16 codec halves the DAC decoder's GPU weights
(1 583 → 815 MiB) and `fish_speech_single_initial_chunk` makes the ramp-in after
first audio five times coarser, and neither moves the gap: it still needs about
two seconds of GB10 for every second of speech.**

## Part B: faster-qwen3-tts with instruct and a short chunk

Run 2026-09-05 21:53–22:19 UTC by the Part B agent. **The build (CPU and
network only) ran first, from 21:53; nothing was served until Part A's Fish had
released `:8010`.** `bench/06/logs/gate.log` polled `:8010`–`:8013` and any
`vllm_omni` / `serve.sh` process every 60 s from 21:58:48Z and passed at
**22:07:48Z** after three consecutive clean polls; the container started at
22:08:07Z. Tier A (`:8000`, PID 4086353, `gmu 0.45`) and Tier B (`:8004`, PID
1176880) were `/health` 200 before and after and were never signalled.

Build and serve record: **`bench/06/engines/qwen3_tts_fq2/BUILD.md`**. Row:
**`bench/06/runs/TABLE.md`**. Raw: `bench/06/runs/qwen3_tts_fq2/`. Listening
folder for Ryan: **`bench/06/listen/qwen3_tts_fq2/`** (40 WAV, task 05 file
names). Seeded renders: `bench/06/runs/drift/qwen3_tts_fq2/`.

### The commit, and the build

| | |
|---|---|
| packaging repo | `mARTin-B78/dgx-spark-faster-qwen3-tts`, cloned to `/home/ryan/build/dgx-spark-faster-qwen3-tts` |
| **commit** | **`4eafdc338bc4b5f9115d87edddc79060862bf5ef`**, 2026-08-26T13:33:35+02:00, *"docs: add agent instructions (CLAUDE.md)"* |
| changelog version it corresponds to | **v6.10 — 2026-08-18** (≥ v6.9, which is what per-request `instruct` needs) |
| licence | MIT |

The Dockerfile does **not** pin upstream — `ARG FASTER_QWEN3_TTS_REF=main` then
`git clone --depth 1 --branch ${FASTER_QWEN3_TTS_REF} …/faster-qwen3-tts.git`
— so the upstream commit in any image is whatever `main` was that day and is
recorded nowhere in the repo. It was read back out of each image.

**Two builds, because the repo's defaults do not currently produce a working
image.**

| | build 1, the defaults | **build 2, the measured image** |
|---|---|---|
| command | `docker build -t faster-qwen3-tts-dgx-spark:local .` | `docker build --build-arg FASTER_QWEN3_TTS_REF=0.2.6 -t faster-qwen3-tts-dgx-spark:local-u026 .` |
| wall | **207 s**, rc 0 | **131 s**, rc 0 |
| image id | `sha256:a3bb090c7d54828a67c8d470123838a4ff73b27048a3acd64372397072d11456` | **`sha256:55acc9bebf7e09b2e60f5893ae324a6937686408e3cdc397dda8ff22a47a44eb`** |
| size | 8 433 016 129 B = 7.85 GiB, arm64 | 8 325 377 311 B = **7.75 GiB**, arm64 |
| upstream landed on | `e2a215f61984c0e72a242f8dd72333338e7672f4` = **release 0.4.0**, 2026-08-25 | **`5ae964a39fadec39141db779f5c5e4768ddd2b22`** = tag **0.2.6**, 2026-04-17 |
| boots? | **no** | **yes**, `/health` 200 in 34 s |

What the build fetched, all unpinned by the Dockerfile: base image
`nvidia/cuda:13.0.2-base-ubuntu24.04` @ `sha256:2ab6381d970b…` (already local),
417 Ubuntu `noble` packages (308 MB), the PyTorch `cu130` wheel index,
`faster-qwen3-tts` `main` plus its `[demo]` extras, and `pydub soundfile uvicorn
fastapi qwen-asr` from PyPI. **Nothing was fetched from Hugging Face** — the
weights are the snapshot already on disk, `Qwen/Qwen3-TTS-12Hz-1.7B-Base` @
`fd4b254389122332181a7c3db7f27e918eec64e3`, bound in read-only with
`HF_HUB_OFFLINE=1`.

**Build 1 succeeded and the server died four seconds into boot.** The
Dockerfile's *last* pip line installs `qwen-asr`, which downgrades
`transformers` from 5.16.1 to 4.57.6 — pip said so at build time, verbatim:

```
ERROR: pip's dependency resolver does not currently take into account all the packages that are installed. This behaviour is the source of the following dependency conflicts.
qwen-tts-hf 0.1.1.post1 requires transformers<6,>=5.15.1, but you have transformers 4.57.6 which is incompatible.
faster-qwen3-tts 0.4.0 requires huggingface-hub<2.0,>=1.5.0, but you have huggingface-hub 0.36.2 which is incompatible.
faster-qwen3-tts 0.4.0 requires transformers<6,>=5.15.1, but you have transformers 4.57.6 which is incompatible.
```

and at run time it arrived as, verbatim (tail; full traceback in
`bench/06/engines/qwen3_tts_fq2/logs/server-boot-fail-upstream0.4.0.log`):

```
  File "/opt/venv/lib/python3.12/site-packages/qwen_tts/core/models/configuration_qwen3_tts.py", line 247, in __init__
    self.standardize_rope_params()
  File "/opt/venv/lib/python3.12/site-packages/transformers/configuration_utils.py", line 207, in __getattribute__
    return super().__getattribute__(key)
AttributeError: 'Qwen3TTSTalkerCodePredictorConfig' object has no attribute 'standardize_rope_params'
```

`standardize_rope_params()` is a **transformers 5.x** API that upstream 0.4.0's
`qwen-tts-hf` calls unconditionally. The Dockerfile's install order and its
unpinned `main` clone are incompatible with each other today. **That is a
finding about the repository, not about this box, and it is the headline
caveat on this whole part.**

**The fix used no file edit — only the Dockerfile's own documented build arg**,
pinning upstream to the tag whose runtime this box has already proved. Two
things make that the right call rather than a workaround:

1. **`/app/examples/openai_server.py` is byte-identical in both images** —
   sha256 `92f9208138d47950578a6435a8edd4c97f1586c763bb23122e1b12b68cf9a8ae`,
   622 lines. The packaging patch rewrites the whole served surface, so pinning
   upstream costs nothing on the feature under test.
2. It **removes a confound**. Task 05's published image also ran upstream
   0.2.6. Against that row, exactly two things moved here: the packaging patch
   (v6.7-era → v6.10, which is where `instruct` lives) and `chunk_size` 12 → 4.

Build 1's image is kept in the local Docker store, unused, as the record of
what the repo's defaults produce. Nothing was pushed; nothing went into
`deploy/`.

### Configuration

`bench/06/engines/qwen3_tts_fq2/config/voices.json`, the whole clone
configuration, cloning from `bench/05/ref/voice.wav` + `voice.txt` — the same
clip and the same transcript all six rows on this box have used (the adapter
asserts it and records `ref_text_matches_bench05_ref: true`):

```json
{
  "ref_voice": {
    "ref_audio": "/voices/voice.wav",
    "ref_text": "Hello there. I'm your robot assistant, and I'm glad to be here with you today. Let me know what you'd like to do, and I'll do my best to help.",
    "language": "English",
    "chunk_size": 4,
    "speaker_embeddings": "/config/speakers/ref_voice.pt"
  }
}
```

**`chunk_size: 4` is the repo's own v2 changelog value**, quoted verbatim from
`README.md` §Changelog:

> ### v2 — earlier
> - Reduce latency: CUDA warmup, chunk_size=4, max-seq-len 2048.

At the 12.5 Hz codec that is **320 ms** of audio decoded before the first byte
leaves, against the patched server's default of 12 frames = **960 ms**.

**Sampling defaults unchanged, and unset**, exactly as task 05 left them — no
`temperature` / `top_k` / `top_p` key in the voice, so the patched server's own
`voice_cfg.get(...)` defaults apply: **temperature 0.8, top_k 50, top_p 0.9**.
**`repetition_penalty` is not a key this server reads at all** — grepping
`patches/openai_server.patch` finds only those three reaching
`generate_voice_clone_streaming`. The 1.05 in the brief is the vLLM-Omni deploy
YAML's value; it is recorded for the comparison and there is nothing here to
apply it to. `--max-seq-len 4096` is the author's own streaming value, and no
`seed` key was set for the pass, so the effective seed was the server's
`md5("ref_voice") mod 2**31 = 780975343` — the same as task 05's pass.

`serve.sh` is task 05's with the local image, host port **8013**, the HF cache
bound read-only at `/hf`, `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1`, GPU
over CDI, and nothing else changed.

### `instruct` is served — the `GET /openapi.json` confirmation

`MemFree` **29.34 GiB** immediately before the start; **34 s** `docker run` to
`/health` 200, cold, CUDA graphs captured on sm_121 with no error and no
fallback. Then, `bench/06/engines/qwen3_tts_fq2/logs/openapi-confirm.txt`:

```
paths: ['/health', '/seed-sample/{voice_name}/{seed}', '/seed-samples/{voice_name}',
        '/speakers', '/v1/audio/models', '/v1/audio/speech', '/v1/audio/voices',
        '/v1/models', '/voice-seed', '/{path}']
schemas: ['HTTPValidationError', 'SpeechRequest', 'ValidationError']

SpeechRequest.properties = ['input', 'instruct', 'model', 'response_format', 'speed', 'voice']
```

and the field itself, verbatim from the served schema:

```json
    "speed": {
      "type": "number",
      "title": "Speed",
      "default": 1.0
    },
    "instruct": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "title": "Instruct"
    }
```

**Task 05's published image served `['input', 'model', 'response_format',
'speed', 'voice']` and nothing else.** `instruct` is the whole difference and it
is the v6.9 feature. `bench/06/adapters/qwen3_tts_fq2.py` detected it at
`load()` — same code path as task 05's adapter, which is why that row could
report `emotion_control = "none"` honestly — and set `emotion_control =
"style_prompt"`; the harness banner says `emotion=style_prompt`. 14 of the 15
emotive items carried an instruct string (item 38's only tag is `long pause`,
which is adapter-side silence and never becomes an instruction), and 0 of 40
items had a tag spoken aloud.

Footprint: **5.47 GiB** of GPU before the first request, **6.00 GiB** after the
pass (per-process; `nvidia-smi`'s aggregate is `Not Supported` on GB10);
`VmHWM` 4.57 GiB, `docker stats` 3.38 → 3.78 GiB; `MemFree` 29.34 → 12.19 GiB
on start and **10.45 → 19.42 GiB (+8.97)** on stop. All within noise of task
05's figures for the published image.

### The row

Full table with the task 05 reference columns: **`bench/06/runs/TABLE.md`**.
The comparison in short — `qwen3_tts_fq2` is this part; `qwen3_tts_fq` and
`qwen3_tts` are task 05's, quoted, not re-run:

| | **qwen3_tts_fq2** | *task 05 `qwen3_tts_fq`* | *task 05 `qwen3_tts`* |
|---|---|---|---|
| emotion control | **style_prompt (`instruct`)** | none | style_prompt |
| chunk_size | **4 frames = 320 ms** | 12 frames = 960 ms | n/a (1 frame = 80 ms first) |
| **TTFA p50 / p95** | **0.348 s / 0.362 s** | 0.792 / 0.800 s | 0.190 / 0.197 s |
| RTF p50 / generation-only | **0.864 / 0.790** | 0.764 / 0.601 | 0.456 / 0.413 |
| underruns, engine-charged | **1 item / 1 event / 0.222 s** | 2 / 2 / 0.657 s | 31 / 31 / 18.82 s |
| granularity p50 (socket reads) | **160.0 ms** | 220 ms | 317 ms |
| clone similarity p50 (floor +0.118) | **0.8597** | 0.8590 | 0.855 |
| round-trip WER (neutral / emotive) | **1.00 %** (0.81 / 1.45) | 0.86 % (0.81 / 0.97) | 0.86 % (0.81 / 0.97) |
| tags spoken aloud | **0 of 40** | 0 of 40 | 0 of 40 |
| rms p50 / neutral → emotive median | **−25.55 / −25.37 → −25.61 dBFS** | −24.74 / −24.74 → −24.81 | −24.77 / −24.42 → −24.94 |
| GPU held / ready | **6.00 GiB / 34 s** | 5.89 GiB / 33 s | 15.32 GiB / 93 s |

40 ok, 0 errors, 0 timeouts, 1 500 chunks, 238.8 s of audio in 223.8 s of wall,
`send_late_s` max 0.000568 s so the pacing is the harness's. 1 Hz sampler over
the pass: GPU util mean 84.6 % / p90 96.0 %, power mean 27.5 W / max 31.6 W.

**How the harness reached a task 06 adapter without touching task 05.**
`tts_feed.py` inserts its own directory at the front of `sys.path` and imports
`adapters.<name>`; there is no `--adapters-dir`. So `bench/06/tts_feed.py` is a
**byte-identical copy** (sha256 `06ddf2d42abe9ee3f83f3351249fa5c8a8ffec606e008068494e544b3bc2409d`)
and `bench/06/adapters/__init__.py` extends its package `__path__` with
`bench/05/adapters`, so `base.py`, `qwen3_tts.py` and the rest are read, not
duplicated — `TAG_INSTRUCTIONS` is literally the vLLM-Omni adapter's table.
`bench/06/run_pass.sh` is `bench/05/run_pass.sh` with four lines changed. The
manifest, `gpu_sample.sh`, `fidelity.py` and `intelligibility.py` are bench/05's,
unmodified, and `PYTHONDONTWRITEBYTECODE=1` keeps even a `__pycache__` out of
`bench/05/adapters/`.

### Determinism: item 31, three times at one seed and once at another

`bench/06/runs/drift/qwen3_tts_fq2/README.md`. Manifest item 31 is
`kind = emotive`, tag `very affectionate`, so per the brief **`instruct` was on
for all four renders**: `"speak warmly and affectionately, gentle and close"`,
the string `TAG_INSTRUCTIONS["very affectionate"]` gives. The seed is per
*voice*, not per request, so seed A was set with `POST /voice-seed`
`{"voice":"ref_voice","seed":1234}`, three renders taken with the file
unchanged, then seed B = 4321, then the key removed again.

| render | seed | audio | PCM sha256 |
|---|---|---|---|
| `seedA-1.wav` | 1234 | **7.200 s** | `f5e15747a2175962…` |
| `seedA-2.wav` | 1234 | **7.200 s** | `f5e15747a2175962…` |
| `seedA-3.wav` | 1234 | **7.200 s** | `f5e15747a2175962…` |
| `seedB-1.wav` | 4321 | **6.000 s** | `01f38285ac7a5187…` |

**The three same-seed renders are byte-identical with `instruct` on** — the
whole HTTP response body is the same 345 644 bytes all three times, not merely
the PCM. A different seed gives a genuinely different render: 6.000 s against
7.200 s, a 20 % duration difference on identical text, reference and instruct.

Pairwise speaker-embedding cosine (`bench/05/fidelity.py`, TitaNet-L, the task
05 instrument, unmodified):

| comparison | cosine | *task 05, same test without instruct* |
|---|---|---|
| `seedA-1` / `seedA-2` | **1.0000** | 1.0000 |
| `seedA-1` / `seedA-3` | **1.0000** | 1.0000 |
| `seedA-2` / `seedA-3` | **1.0000** | — |
| `seedA-1` / `seedB-1` | **0.8691** | 0.8981 |
| each render vs `ref/voice.wav` | 0.8993 ×3, 0.8543 | 0.8866 ×3, 0.8692 |
| floor (a different speaker) | +0.1181 | +0.1181 |

The `1.0000` rows are what byte-identical audio must give and are a check on
the instrument. With one render per seed, nothing is concluded from the
different-seed pair moving 0.898 → 0.869.

### The three sentences

1. **First audio.** `chunk_size: 4` cut first audio from task 05's **0.792 s**
   to **0.348 s** p50 (p95 0.362 s), which is 2.3× better and still 1.8× the
   vLLM-Omni path's **0.190 s** — the remaining gap is the 320 ms chunk against
   a single 80 ms codec frame.

2. **Emotion direction.** With `instruct` served and used, the direction is
   *partly* rendered and level is the wrong instrument to settle it: the
   neutral→emotive median moves only −0.24 dB (Fish s2-pro's moved +1.42 dB
   inside its **8.1 dB** spread; this folder's full spread is 7.47 dB, but so
   was the no-instruct row's 8.03 dB, so spread alone proves nothing), yet the
   *per-tag* level ordering now tracks Fish's four times as well as the
   no-instruct row (ρ **+0.357** vs +0.093), with `super happy,laughing`
   +3.12 dB and `thoughtful,long pause` −2.88 dB going the right way and
   **`whisper` +1.89 dB going the wrong way**.

3. **Determinism.** It held with `instruct` on: three renders of item 31 at one
   seed came back byte-identical, all 345 644 bytes of each HTTP response, and
   a different seed gave a 20 %-longer render — so turning per-request emotion
   control on cost nothing in reproducibility on this runtime.

### What is left open

- **Ryan's ear decides whether the emotion is actually there.**
  `bench/06/listen/qwen3_tts_fq2/` has the forty items under the task 05 file
  names; `bench/06/listen/INDEX.md` names the six worth playing against
  `bench/05/listen/qwen3_tts_fq/` (same engine, same weights, no instruct):
  26, 28, 29, 35, 39, 40.
- **The repo cannot build a working image on its defaults today**
  (`--branch main` + the `qwen-asr` transformers downgrade). Anyone reproducing
  this must pass `--build-arg FASTER_QWEN3_TTS_REF=0.2.6`, or fix the install
  order.
- Emotive round-trip WER rose 0.97 % → 1.45 % while neutral stayed at 0.81 %.
  Small, and the expected cost of asking the model to perform, but it is the
  one number that got worse for a reason other than chunking.
- Worst-item RTF is **1.015**, so `chunk_size` 2 has no headroom on this box.
  It was not tried; the brief names 4.
- **Part C inverts this part's verdict on `chunk_size: 4`, and Part C is the
  one that counts for the robot.** Everything above is the engine standing
  alone, where 4 frames is the best faster-qwen3-tts row measured: TTFA 0.348 s,
  `rtf_gen` 0.790, one underrun event in forty items. Inside a turn with Tier A
  decoding the rest of the same reply (§ Part C) the same setting leaves the
  server at **0.518 s per 320 ms chunk, RTF 1.62**, with **9 of 10 turns
  underrunning** and a **15.2 s** tail. The standalone pass and the turn
  disagreed in sign; read this part's row with § Part C beside it.
- Seed stability across a server restart, across `--max-seq-len`, or under
  concurrent load was not tested.

## Part C: the turn

Run 2026-09-05 22:29–22:49 UTC. **Raw:** `bench/06/runs/partC/` (the three arms,
plus `SUMMARY.md` beside the one `run_part_d.sh` generated) and
`bench/06/logs/partC/` (MemFree before / after / at stop, the serve and warm
records, the `/openapi.json` confirmation, the driver log).

**One engine, and why.** The brief runs Part C "for whichever of A and B
changed" — for each experiment that produced a listening folder. **Part A
produced no folder**: it stopped at step 1 on the brief's own RTF gate (2.09
against about 1.2), there is no `bench/06/listen/fish_fp16/`, and **no Fish turn
was run**. Part C is Part B's `qwen3_tts_fq2` alone.

**Answer first.** The configuration that won the standalone pass loses the turn.
`chunk_size: 4` gave Part B the best first audio of any faster-qwen3-tts row
(0.348 s) at `rtf_gen` 0.790 — but inside a turn, with Tier A decoding the rest
of the same reply, the server needs **0.518 s to produce each 320 ms chunk under
load (RTF 1.62)**, so first audio is **5.678 s**, the tail is **15.206 s**, and
**9 of 10 turns underrun**. Task 05's Qwen3-TTS on vLLM-Omni, measured on the
same harness three hours earlier, was 2.939 s and 5.001 s with 1.10 s of
engine-charged gap.

### Method

Part B's container, unchanged — same image
`faster-qwen3-tts-dgx-spark:local-u026` (`sha256:55acc9bebf7e…`), same
`voices.json` with `chunk_size: 4`, same `--max-seq-len 4096`, host `:8013`,
started and stopped by this part. Nothing was tuned for Part C.

| | |
|---|---|
| `MemFree` before the start | **20 430 872 kB = 19.48 GiB** (`MemAvailable` 45.13 GiB, swap 12 GiB used). `:8010`–`:8013` free, `docker ps -a` empty — `bench/06/logs/partC/mem-before.txt` |
| container | `qwen3-tts-fq2`, id `dae724c1f4e4`, started 22:29:07, **`/health` 200 after 33 s** |
| `instruct` on the served schema | re-confirmed: `GET /openapi.json` → `SpeechRequest` properties `['input', 'instruct', 'model', 'response_format', 'speed', 'voice']` — `bench/06/logs/partC/openapi-confirm.txt` |
| warm, one sentence | adapter `load()` 3.7 s, **TTFA 0.343 s**, 40 chunks, 6.32 s of audio in 5.23 s of wall — `bench/06/logs/partC/warm.log` |
| `MemFree` with it up and warm | 11 088 640 kB = 10.58 GiB |
| stopped | 22:48:40, `docker stop` + `rm`; `MemFree` back to 18.78 GiB, `:8010`–`:8013` free, both tiers 200 — `mem-stop.txt` |

```bash
TURNS=10 PERIOD=30 SLACK=420 \
  bash bench/06/run_part_d.sh qwen3_tts_fq2 bench/06/runs/partC/qwen3_tts_fq2
```

Three arms back to back: **`with-load`** 22:31:32–22:37:12, **`idle`**
22:38:14–22:42:55, **`no-tts-with-load`** 22:42:56–22:48:13, all `rc=0`.
**30 turns, 0 errors, 0 timed-out waits for `done`.** Each turn is the task 03
r6 interactive request to Tier A, streamed (`priority: 0`, thinking off,
`max_tokens 150`, 16k stable prefix aligned to 1600 → 13 630 → 14 400 tokens,
500-token volatile tail), the clock zeroed when the request is sent. Prompt
15 023 / cached 14 112 tokens p50 in every arm, as in task 05.

`SLACK=420`, not the default 90: task 05 Part D learned that ten 30 s turns can
outrun a 90 s slack window and leave the last turns running with the load
already finished. The arms came in at 340 / 281 / 317 s, so it was never needed
— but it was set before the run, not after.

`bench/05/gpu_sample.sh` ran at 1 Hz across all three arms (944 samples).
`box-before.txt`, `box-after.txt` and `times.txt` exist for every arm, and
**both tier PIDs — Tier A 4086353 and Tier B 1176880 — and both `/health` 200
lines appear in all six box records** plus `box-start.txt`. Neither tier was
signalled, restarted or reconfigured.

**How the task 05 harness reached a task 06 adapter, again.** `turn.py` puts its
*own* directory at the front of `sys.path` and does `import tts_feed`, and
`tts_feed` imports `adapters.<name>`; neither takes an `--adapters-dir`. So
`bench/06/turn.py` is a **byte-identical copy** of `bench/05/turn.py` (sha256
`5f51cf8145fda93f9d7eb900254e1bc33a912c8b6e9bd66589366d920be5c3d0`, `cmp`
clean), which makes it pick up `bench/06/tts_feed.py` and hence
`bench/06/adapters/`. `bench/06/run_part_d.sh` is `bench/05/run_part_d.sh` with
**three functional lines changed** — the adapter-resolution `sys.path` and the
`turn.py` path point at `bench/06/`, and `PYTHONDONTWRITEBYTECODE=1` is exported
— plus five label strings that say task 06. `bench/05/gpu_sample.sh` and
`bench/03/loadgen.py` are used as is. The `box()` Tier A PID was already the
`${TIER_A_PID:-4086353}` form task 05 Part D fixed it to, so no edit was needed.
Nothing under `bench/05/` was written: the newest `.pyc` in
`bench/05/adapters/__pycache__` is 20:29, from task 05.

**The load caveat, unchanged.** `bench/03/loadgen.py` has no option to turn its
own interactive stream off (`--route` takes `ambient|scene|floor` only; the
interactive period is a constant, not a flag), so it was run **as is** on the r6
flags and every loaded arm carries r6's own 30 s interactive fire — priority 0,
150 tokens, Tier A — on top of ambient, scene and floor. Both loaded arms carry
it identically, so the with-TTS / without-TTS pair is like for like; the
`with-load` / `idle` pair is against a slightly heavier load than "ambient only".
`with-load` 75 load requests (12 interactive), `no-tts-with-load` 70 (11
interactive), **0 errors in both**.

**One thing the brief did not expect: the turn's sentences *do* carry tags.**
The brief said they do not, so `instruct` would not be exercised. Tier A opened
its reply with an emotion tag in **30 of 30 turns** —
`[EMOTION:confused] I'm not sure I follow, Tomas. …`. The adapter strips the tag
out of `input` (nothing is read aloud) and, `instruct` being served, turns it
into a style string; but Tier A's vocabulary is not the manifest's Fish
vocabulary, so `emotion:confused` is not a `TAG_INSTRUCTIONS` key and every one
fell to the adapter's *derived* branch. The first sentence of all 20 TTS turns
was sent with **`instruct: "sound emotion:<x>"`** — `confused` ×13, `curious`
×5, `thinking` ×1, `happy` ×1. Reconstructed offline from the recorded reply
text, no server involved: `bench/06/logs/partC/instruct-in-turn.txt`. So
`instruct` **was** exercised here, but only ever with a derived nonsense string;
Part B remains the measurement of what `instruct` does with real tags.

### The table

p50 / p95 unless stated, ten scored turns per cell. **The task 05 columns are
quoted from `bench/05/runs/partD/qwen3_tts/SUMMARY.md`; nothing in `bench/05/`
was re-run, re-measured or edited.**

| | **`fq2`** with load | **`fq2`** idle | **`fq2`** no-TTS, with load | *t05 `qwen3_tts`* with load | *t05* idle | *t05* no-TTS, with load |
|---|---|---|---|---|---|---|
| **LLM TTFT** | 0.543 s / 0.673 s | 0.527 s / 0.544 s | 0.703 s / 0.896 s | 0.695 / 0.717 s | 0.506 / 0.517 s | 0.697 / 0.884 s |
| **end of prompt → first sentence complete** (p50) | 2.708 s | 2.345 s | 2.797 s | 2.563 s | 2.283 s | 2.445 s |
| **end of prompt → first audio** | **5.678 s / 6.251 s** | **3.882 s / 5.316 s** | — | **2.939 / 3.755 s** | **2.657 / 3.249 s** | — |
| **decode tok/s** (to SSE close) | 8.359 / 10.323 | 10.515 / 10.765 | **10.222 / 11.064** | 7.180 / 8.335 | 8.205 / 9.126 | **10.199 / 11.718** |
| **decode tok/s, content window** | 8.640 / 10.847 | 10.959 / 11.449 | 10.489 / 11.744 | 7.440 / 8.996 | 8.654 / 9.708 | 10.493 / 13.158 |
| **last token → last audio (tail)** (p50) | **15.206 s** | **6.166 s** | — | **5.001 s** | **2.540 s** | — |
| **engine TTFA within the turn** (first audio − sentence 1 fed) | **3.001 s / 3.018 s** | **1.508 s / 2.877 s** | — | 0.368 / 0.378 s | 0.370 / 0.374 s | — |
| **`rtf_gen`** (p50 / p95 / max) | **1.719 / 2.451 / 2.458** | **0.843 / 0.895 / 0.905** | — | — | — | — |
| **server chunk cadence** (p50 per 320 ms chunk) | **0.518 s → RTF 1.62** | **0.299 s → RTF 0.93** | — | — | — | — |
| **chunk granularity** (p50, socket reads) | 160.0 ms | 157.4 ms | — | 183.9 ms | 223.9 ms | — |
| **audio per turn** (p50) | 6.48 s | 6.64 s | — | 8.28 s | 6.40 s | — |
| **underruns** (turns / events / gap; engine-charged) | **9/10, 116 ev, 53.76 s (engine 113 / 52.93 s)** | **0/10, 0 ev, 0.00 s** | 0/10 | 10/10, 18 ev, 18.24 s (engine 6 / 1.10 s) | 10/10, 13 ev, 16.41 s (engine 1 / 0.13 s) | 0/10 |
| **GPU power** (mean / p90 / max W) | 26.47 / 35.30 / 57.85 | 17.53 / 29.07 / 45.93 | 23.25 / 35.60 / 51.57 | 26.63 / 36.39 / — | 15.88 / 27.98 / — | 23.40 / 36.52 / — |
| **GPU util p50 / p90** | 96 % / 96 % | **0 %** / 96 % | 96 % / 96 % | 96 % | **0 %** | 96 % |
| **MemAvailable min** | 36.62 GiB | 36.47 GiB | 36.42 GiB | 25.95 GiB | 25.93 GiB | 25.88 GiB |
| **turns scored / errors / no `done`** | 10 / **0** / 0 | 10 / **0** / 0 | 10 / **0** / 0 | 10 / 0 / 0 | 10 / 0 / 0 | 10 / 0 / 0 |
| turns that produced audio | **9 of 10** | 10 of 10 | n/a | 10 of 10 | 10 of 10 | n/a |
| prompt / cached tokens (p50) | 15 023 / 14 112 | 15 023 / 14 112 | 15 023 / 14 112 | 15 022 / 14 112 | 15 022 / 14 112 | 15 022 / 14 112 |

`throttle_reasons` was `0x0000000000000000` on **all 944** samples of all three
`gpu.csv` files; the SM clock sat at 2372–2411 MHz. Nothing throttled.

**Server chunk cadence, as computed.** The row above is the median non-zero
wall gap between consecutive chunk arrivals in `turns.jsonl`, pooled over the
arm's turns (the adapter reads each 320 ms server chunk as two socket reads
stamped at the same wall clock, so zero-gaps are the second read of a pair):
**0.5178 s** with load over 208 gaps and **0.2989 s** idle over 209, i.e.
0.518 / 0.32 = RTF **1.62** and 0.299 / 0.32 = RTF **0.93**.

**The one turn with no audio is Tier A's, not the engine's.** `with-load`
turn 5: Tier A's whole reply was the string `[EMOTION:curious]` — 8 completion
tokens, HTTP 200, `done` stamped normally. The adapter strips the tag, leaving
`sent_text: ""`, so there was nothing to synthesise and no request was made
(`error: null`, `timed_out: false`). It is a scored turn with `audio_s 0.0` and
is excluded from the audio-side percentiles, which is why those are n = 9.

### The three sentences the brief asks for

1. **End of prompt to first audio.** p50 **5.678 s** with the r6 ambient load
   and **3.882 s** with the box idle (p95 6.251 s and 5.316 s; nine and ten
   turns with audio, no errors) — **1.9× and 1.5× worse than task 05's Qwen3-TTS
   on vLLM-Omni** (2.939 s and 2.657 s), even though this engine's standalone
   TTFA is 0.348 s against that engine's 0.190 s.

2. **What synthesis costs Tier A.** Under the identical r6 load, TTFT p50 is
   **0.543 s** with synthesis against **0.703 s** without — **−0.159 s,
   −22.7 %**, i.e. no cost at all, the arm *with* synthesis was the faster one
   and this is variation, not a benefit — while decode falls from **10.222
   tok/s** to **8.359 tok/s**, **−1.863 tok/s, −18.2 %** (task 05's Qwen3-TTS:
   −0.4 % TTFT, −29.6 % decode).

3. **The tail after the last token.** p50 **15.206 s** under load and
   **6.166 s** idle (p95 19.470 s and 9.529 s) — **3.0× and 2.4× task 05's
   Qwen3-TTS** (5.001 s and 2.540 s) — because under load the server returns one
   320 ms chunk every 0.518 s (RTF 1.62) and cannot keep up with its own output.

### What the numbers say that the sentences do not

**`chunk_size: 4` is a standalone win that becomes a turn-time loss.** Idle, the
server returns a 320 ms chunk every 0.299 s — RTF 0.93, 7 % of headroom. Under
the r6 load the same chunk takes 0.518 s, RTF 1.62, `rtf_gen` p50 1.719 and max
2.458, and the engine falls behind on nearly every turn: **113 engine-charged
underrun events, 52.9 s of gap**, against task 05's Qwen3-TTS at 6 events and
1.10 s over the same ten turns. A 320 ms chunk has 320 ms of slack to absorb a
scheduling hiccup; a 2 s chunk has 2 s. Small chunks buy first audio and spend
robustness, and this box has no headroom to spend. The lever is real and it
points the other way inside a turn.

**Engine TTFA inside the turn is 8.6× what the engine does alone** — 3.001 s
under load, 1.508 s idle, against 0.348 s in Part B's standalone pass. Task 05
saw the same effect at a factor of about 2 (0.190 → 0.368 s). The loaded value
is also strikingly *constant* — 2.987, 2.998, 3.001, 3.001, 3.001, 3.005, 3.016
and 3.019 s, eight of the nine turns inside a 32 ms band, the ninth at 2.230 s —
which reads as a saturated pipeline reaching a steady state rather than random
contention. It was not chased: the
container was already stopped when the pattern was noticed and `docker rm` took
its logs with it, so the next step needs a re-run with the server log kept.

**First audio is still mostly the LLM, but no longer only.** Of the 5.678 s
under load, 2.708 s is Tier A finishing sentence 1 and 3.001 s is the engine;
idle it is 2.345 s and 1.508 s. In task 05 the engine was 0.37 s of a 2.9 s
total. Nothing here gets first audio near the brief's 250 ms — a sentence of
Tier A's reply does not exist until about 2.3 s after the prompt ends — but this
is the first configuration measured on this box in which the *engine* is the
larger half.

**The `idle` arm's GPU util p50 is 0 %** (p90 96 %): the engine finishes each
turn's audio and the box goes quiet until the next turn 30 s later. Power never
exceeded 57.9 W and `MemAvailable` never fell below 36.4 GiB in any arm.

**Part A produced no listening folder, so no Fish turn was run** — the Fish
half of Part C does not exist, by the brief's own gate, and no Fish number in
this section is new.

### Addendum: chunk_size 8 and 12 under the r6 load

Run 2026-09-05 23:16–23:31 UTC, after the Part C section above was written.
**Raw:** `bench/06/runs/partC-chunk/` (`SUMMARY.md` plus `chunk8/` and
`chunk12/`) and `bench/06/logs/partC-chunk/`. Nothing under
`bench/06/runs/partC/` was modified.

**The question.** Part C found that `chunk_size: 4` — the setting that won Part
B's standalone pass — cannot keep up inside a turn under load: 0.518 s to
produce each 320 ms chunk (RTF 1.62), first audio 5.678 s, 9 of 10 turns
underrunning. Does a bigger chunk fix it?

**Method.** Two config directories, `config-chunk8/` and `config-chunk12/`, each
a `cp -a` of Part C's `config/` with **one line of `voices.json` changed**
(`"chunk_size": 4` → `8` / `12`) and nothing else: `run_server.py` byte-identical
(`sha256 16a6c710481a…`), `speakers/ref_voice.pt` byte-identical
(`sha256 00fa8b552d54…`), same image `faster-qwen3-tts-dgx-spark:local-u026`,
same `--max-seq-len 4096`, same read-only `bench/05/ref` clip. **No `seed` key in
any of the three**, so the server's derived default **780975343**
(`md5("ref_voice") mod 2**31`) applies in all three, confirmed in each arm's
`warm.log`; `sampling_set_in_voices_json` is `{}` in all three, so the same
`temperature 0.8 / top_k 50 / top_p 0.9` defaults apply. `serve.sh` gained a
`CONFIG_DIR` knob (default `config`, so every earlier invocation is unchanged)
and `run_part_d.sh` an `ARMS` knob (default all three arms). **Only the
`with-load` arm was rerun**, at Part C's own `TURNS=10 PERIOD=30 SLACK=420`; the
no-TTS baseline below is Part C's `no-tts-with-load` arm (decode 10.222 tok/s,
TTFT 0.703 s), **not re-measured**. All three `with-load` arms drew the identical
load — 75 requests, 34 ambient / 17 scene / 12 floor / 12 interactive, 0 errors —
and the same 15 023 / 14 112 prompt / cached tokens. 20 new turns, 0 errors, both
tiers `/health` 200 before and after both arms, both tier PIDs never signalled.
`chunk_size` was confirmed on the wire, not just in the file: a raw-socket probe
before each run measured the **first server chunk at exactly `chunk_size` × 80 ms**
of PCM — 640 ms for 8, 960 ms for 12, against Part C's 320 ms for 4.

p50 / p95 unless stated. The chunk-4 column is Part C's `with-load` arm
recomputed from its `turns.jsonl` by the same script, and it reproduces every
published Part C number exactly.

| | **chunk 4** (Part C) | **chunk 8** | **chunk 12** |
|---|---|---|---|
| server chunk | 320 ms | 640 ms | 960 ms |
| **end of prompt → first audio** | **5.678 s / 6.251 s** | **6.159 s / 6.541 s** | **6.393 s / 6.893 s** |
| end of prompt → first sentence complete (p50) | 2.708 s | 2.691 s | 2.425 s |
| **engine TTFA in-turn** (first audio − sentence 1 fed) | **3.001 s / 3.019 s** | **3.478 s / 3.589 s** | **3.968 s / 4.013 s** |
| **in-turn `rtf_gen`** (p50 / max) | **1.719 / 2.458** | **1.371 / 2.211** | **1.376 / 2.210** |
| **server chunk cadence** (median inter-chunk gap → RTF) | **0.517 s → RTF 1.62** | **0.558 s → RTF 0.87** | **1.140 s → RTF 1.19** |
| **tail after last token** (p50 / p95) | **15.206 s / 19.470 s** | **12.226 s / 15.893 s** | **13.260 s / 18.647 s** |
| **underrun turns** | **9 / 10** | **9 / 10** | **9 / 10** |
| underrun events / total gap | 116 ev / 53.76 s | 48 ev / 34.06 s | 39 ev / 42.51 s |
| **engine-charged** (events / seconds) | **113 / 52.93 s** | **48 / 34.06 s** | **39 / 42.51 s** |
| audio per turn (p50) | 6.48 s | 7.48 s | 6.84 s |
| **Tier A decode tok/s with TTS** | **8.359 / 10.323** | **9.094 / 10.096** | **8.198 / 10.302** |
| *vs Part C no-TTS 10.222 tok/s* | **−1.863, −18.2 %** | **−1.128, −11.0 %** | **−2.024, −19.8 %** |
| **Tier A TTFT** | **0.543 s / 0.673 s** | **0.511 s / 0.593 s** | **0.517 s / 0.586 s** |
| *vs Part C no-TTS 0.703 s* | −0.159 s, −22.7 % | −0.192 s, −27.3 % | −0.186 s, −26.4 % |
| **GPU util, whole arm** (mean / p90) | **78.6 % / 96 %** | **81.7 % / 96 %** | **80.2 % / 96 %** |
| GPU util in Tier A's decode windows (mean / p90) | 80.8 % / 96 % | 95.9 % / 96 % | 93.6 % / 96 % |
| GPU power (mean / p90 W) | 26.47 / 35.31 | 26.57 / 37.14 | 26.88 / 35.94 |
| turns scored / errors / no `done` | 10 / 0 / 0 | 10 / 0 / 0 | 10 / 0 / 0 |
| turns that produced audio | 9 of 10 † | 10 of 10 | 10 of 10 |

† Part C's turn 5, whose whole Tier A reply was the bare string
`[EMOTION:curious]`; excluded from the audio-side percentiles (n = 9 there).
Both new arms had a full reply in all ten turns.

**The headroom Tier A's decode leaves, from Part C's `no-tts-with-load`
`gpu.csv` — no new run.** Over each turn's decode window in that arm (first
token wall to last token wall, from `turns.jsonl`), 1 Hz `utilization.gpu`:
**mean 96.0 %, p50 96 %, p90 96 %, min 96 %, all 49 samples at the ceiling**;
whole arm mean 65.0 %, p50 96 %, p90 96 %. `utilization.gpu` is "any kernel
resident", not SM occupancy, so it bounds *scheduling* headroom — which is what
an interleaved TTS decode needs.

> **No `chunk_size` keeps up under the r6 load — all three underrun 9 of 10
> turns — but `chunk_size: 8` is the only one whose per-chunk cadence beats real
> time (0.558 s per 640 ms chunk, RTF 0.87, against 4's RTF 1.62 and 12's 1.19),
> and it cuts engine-charged underrun from 52.93 s to 34.06 s, the tail from
> 15.206 s to 12.226 s and Tier A's decode cost from −18.2 % to −11.0 % — at a
> cost of 0.48 s of first audio (5.678 s → 6.159 s, all of it engine TTFA:
> 3.001 s → 3.478 s), while `chunk_size: 12` is worse than 8 on every axis and
> worse than 4 on decode cost.**

> **This is a shared-GPU problem, not a chunk problem: with no TTS engine on the
> box at all, the r6 load plus Tier A already hold the GPU at 96 % through every
> one of the 49 one-second samples inside a decode window, so there is no
> resolvable headroom for synthesis to run in, and `chunk_size` can only
> redistribute the resulting deficit — fewer, longer stalls at 12 (39 events,
> 42.51 s) against more, shorter ones at 4 (113 events, 52.93 s) — never remove
> it.**

## Acceptance

The brief's five criteria, in its order.

| # | criterion | verdict | evidence |
|---|---|---|---|
| 1 | Part A step 1 recorded with the merged YAML and the utilisation numbers; step 2 done or the reason recorded | **PASS** | Merged YAML verbatim and the rendered file it came from (sha256 `97ddbe9e…`): § Part A. Utilisation: RTF 2.09, GPU 95 % at 1 Hz and 200 ms. Step 2 **not run**, reason recorded: the brief gates it at RTF ≈ 1.2. `bench/06/engines/fish_fp16/`, `bench/06/logs/`, `bench/06/runs/partA/` |
| 2 | Part B's image built with the commit recorded, or the build failure verbatim; the pass, the seeded renders and the three sentences | **PASS** | Packaging commit `4eafdc338bc4…`, upstream `5ae964a39fad…`, **and** the failing default build recorded verbatim (`--branch main` → upstream 0.4.0, `transformers` 4.57.6, boot traceback): `bench/06/engines/qwen3_tts_fq2/BUILD.md`, `logs/server-boot-fail-upstream0.4.0.log`. Pass: `bench/06/runs/qwen3_tts_fq2/`, row in `bench/06/runs/TABLE.md`. Seeded renders: `bench/06/runs/drift/qwen3_tts_fq2/`. Three sentences: § Part B |
| 3 | Part C for each folder produced | **PASS** | One folder was produced (`bench/06/listen/qwen3_tts_fq2/`) and one Part C was run: `bench/06/runs/partC/`. Fish: **n/a** — Part A produced no folder, so there was nothing to run |
| 4 | New listening folders under `bench/06/listen/` with the task 05 file names, for Ryan | **PASS** | `bench/06/listen/qwen3_tts_fq2/` — 40 WAV, task 05 file names (`01-got-it-im-on.wav` … `40-…`), plus `INDEX.md`, `levels.tsv`. No `fish_fp16/` folder, by criterion 1 |
| 5 | `bench/06/README.md` says how to reproduce | **PASS** | Preconditions, Part A, Part B (both builds, including the `--build-arg` the repo needs), the drift renders, and Part C, each as the commands that were actually run, plus the layout |

Nothing in the brief was skipped or substituted. The one deviation from the
brief's own text is a factual correction, recorded in § Part C: the turn's
sentences **do** carry `[EMOTION:…]` tags, so `instruct` was exercised — with
derived strings, never a table entry.

### Ryan's parts, not done here

**All three were open when Parts A, B and C finished, and all three are now
answered in § Ryan's decision below** — Ryan listened, chose `qwen3_tts_fq2`,
and the deployment draft followed. They are left in their original form here
because they are what this task handed over, with the reconciliation stated on
each.

- **Listen to `bench/06/listen/qwen3_tts_fq2/`** and say whether the ranking
  changes. `bench/06/listen/INDEX.md` names the six items worth playing against
  `bench/05/listen/qwen3_tts_fq/` (same weights, same image lineage, **no**
  instruct): **26, 28, 29, 35, 39, 40**. Part B's level instrument says the
  emotion direction is only *partly* rendered and that level is the wrong
  instrument to settle it; the ear is the instrument.
- **Then choose the engine.** Part C changes what the choice is between: on the
  standalone pass `qwen3_tts_fq2` is the best faster-qwen3-tts row measured, but
  in the turn it is worse than task 05's vLLM-Omni Qwen3-TTS on first audio
  (5.678 s vs 2.939 s), tail (15.2 s vs 5.0 s) and underruns (52.9 s vs 1.10 s
  of engine-charged gap). If voice quality is a tie, the turn numbers are not.
- **Nothing goes into `deploy/` until that choice — and nothing did.**
  `deploy/models.md`, `deploy/tts-qwen3-vc.service` and `deploy/tts-qwen3-vc/`
  carry mtimes **22:43–22:48Z**, inside this task's window and while Part C's
  arms were still running, and Parts A, B and C wrote none of them. The Part C
  agent flagged them as a possible breach because from inside Part C the choice
  was not visible; it had already been made. **Ryan chose `qwen3_tts_fq2`
  earlier on 2026-09-05** — "this sounds great, I think that's the winner",
  § Ryan's decision — **and the planning session then ordered the deployment
  draft**, so those three paths were written *after* the gate the brief sets,
  by the agent that drafted them, and they satisfy "nothing goes into `deploy/`
  until that" rather than breaching it. All three are drafts; the unit's own
  header says `DRAFT — UNTESTED … has NEVER been started`, and nothing was
  installed, enabled or started.

### Findings for other briefs

- **`connector_get_sleep_s` is a dead key in vLLM-Omni 0.28.0.** `grep -rn` over
  all of `vllm_omni/` and `vllm/` finds it in no Python file — only in the
  shipped `deploy/*.yaml`. `SharedMemoryConnector.__init__` reads `stage_id` and
  nothing else from `extra`. Task 05's addendum listed it as "read at:
  connector"; it is not. Neither task 05's 0.01 nor task 06's 0.001 changed
  anything, and no 10 ms connector poll was ever in the loop. Any brief that
  proposes tuning it should propose something else instead. (§ Part A)
- **`mARTin-B78/dgx-spark-faster-qwen3-tts` cannot build a working image on its
  defaults today, and the fix is one build arg.** The Dockerfile's unpinned
  `--branch main` lands on upstream 0.4.0, and its *last* pip line installs
  `qwen-asr`, which downgrades `transformers` to 4.57.6; the container then dies
  4 s into boot on `standardize_rope_params`, a transformers 5.x API. Building
  with `--build-arg FASTER_QWEN3_TTS_REF=0.2.6` produces an image that boots in
  34 s, and `openai_server.py` is byte-identical either way. Anyone reproducing
  or packaging this engine needs that flag. (§ Part B, `BUILD.md` §3.2)
- **`chunk_size` is a real latency lever with a cost that only the turn reveals.**
  4 codec frames (320 ms) against the shipped 12 (960 ms) cut standalone first
  audio 2.3×, 0.792 → 0.348 s. In the turn the same setting leaves the engine at
  RTF 1.62 under load, 9 of 10 turns underrunning and a 15.2 s tail. **A TTS
  engine must be measured inside the turn, not only standing alone**; the two
  measurements disagreed in sign here. Worst-item RTF was already 1.015 in
  Part B, so `chunk_size: 2` has no headroom on this box and was not tried.
- **`MemFree` at the fork is a pressure, not a threshold.** Task 05 read
  stage-1 CUDA-context OOM at `MemFree` 3.2 and 8.5 GiB, and success at 18.0, as
  a floor. Part A's Fish start succeeded with **4.08 GiB** at the fork and was
  ready in 136 s, the same as task 05's. Task 05's failure at 8.5 GiB had a
  fourth engine loading beside it; this one did not. No `CUDA error: out of
  memory` occurred anywhere in task 06. Briefs should stop treating 18 GiB as a
  requirement, and should record what else was loading. (§ Part A)
- **The task 05 harness has no `--adapters-dir`.** `tts_feed.py` and `turn.py`
  each put their own directory at the front of `sys.path` and import
  `adapters.<name>`, so a new task's adapter is unreachable without editing a
  previous task's file. Task 06's answer — byte-identical copies of `tts_feed.py`
  and `turn.py` under `bench/06/`, and an `adapters/__init__.py` that extends its
  package `__path__` with `bench/05/adapters` — works and duplicates no adapter,
  but it is a copy per task. If a task 07 adds another engine, add the flag once
  instead. (§ Part B, § Part C)

### Follow-ups

- **The constant 3.001 s engine TTFA under load is unexplained.** Seven of nine
  loaded turns are within 32 ms of 3.00 s, which does not look like contention.
  The container was already stopped and removed when the pattern was noticed, so
  its own log is gone. One re-run of the `with-load` arm with `docker logs` kept
  would settle whether it is a server-side wait, a scheduling artefact, or the
  steady state of a saturated pipeline.
- **`chunk_size` 8 was never measured.** 4 is too fast to keep up under load and
  12 costs 960 ms of first audio; the value that keeps `rtf_gen` under 1 inside a
  turn is somewhere between and is one 20-minute pass to find. The brief named 4,
  so 4 is what was run.
- **Tier A emits `[EMOTION:…]` tags the TTS tag table does not know.** All 30
  turns carried one and every one fell to the adapter's derived branch as
  `"sound emotion:confused"`. Either the Tier A prompt should emit the manifest's
  vocabulary or `TAG_INSTRUCTIONS` should learn Tier A's; today the tag survives
  the strip but carries no useful direction, and in one turn (`with-load` 5) the
  tag *was* the whole reply, so nothing was spoken at all.
- **The whole-reply-is-a-tag case needs a rule.** 1 turn in 30 produced a reply
  with no speakable text. Downstream that is silence with no error; the on-device
  code should decide what the robot does then.
- **Fish s2-pro is unmeasured in the turn on the fp16 recipe** and will stay so
  while its RTF is 2.09; task 05 Part D's Fish turn (first audio 3.099 s, tail
  21.6 s) remains the only Fish turn on this box.

## Ryan's decision

**2026-09-05, after listening to `bench/06/listen/qwen3_tts_fq2/`:**

> this sounds great, I think that's the winner

That is the choice the Acceptance section's "Ryan's parts, not done here" was
waiting on, and it answers the third bullet there as well: the engine is
chosen, so `deploy/` is no longer waiting on it. Recorded here by the agent
that drafted the deployment files, from Ryan's own words; nothing about it was
measured.

### What was chosen

| | |
|---|---|
| engine | **faster-qwen3-tts**, the locally built container — task 06 Part B's `qwen3_tts_fq2` |
| image | `faster-qwen3-tts-dgx-spark:local-u026`, id **`sha256:55acc9bebf7e09b2e60f5893ae324a6937686408e3cdc397dda8ff22a47a44eb`**, 7.75 GiB, `linux/arm64`. **Local only — no RepoDigest, not pullable** |
| packaging build | `mARTin-B78/dgx-spark-faster-qwen3-tts` @ **`4eafdc338bc4b5f9115d87edddc79060862bf5ef`** (MIT), built with **`--build-arg FASTER_QWEN3_TTS_REF=0.2.6`** — the pin is mandatory, see Part B §3.2 |
| upstream | `andimarafioti/faster-qwen3-tts` **0.2.6** = `5ae964a39fadec39141db779f5c5e4768ddd2b22` |
| weights | `Qwen/Qwen3-TTS-12Hz-1.7B-Base` @ **`fd4b254389122332181a7c3db7f27e918eec64e3`**, `model.safetensors` sha256 `38fc7fc51c5e776e840414b6fd443962e9411b9654888fd7913e4da643cb857c`, apache-2.0 |
| voice | `bench/05/ref/voice.wav`, sha256 `3833d22d5f5ca8f6ad76bb467a94ebe42ece341973a0eba47a1f5a3b964c04ab` — the clip every engine in tasks 05 and 06 cloned from |
| settings | `chunk_size: 4` (320 ms), `--max-seq-len 4096`, sampling defaults left **unset** (server's own temperature 0.8 / top_k 50 / top_p 0.9), `instruct` per request, seed **1234** pinned per voice in `voices.json`, host `:8013` loopback, GPU over CDI, HF cache read-only with `HF_HUB_OFFLINE=1` |
| footprint | **6.0 GiB** GPU after a pass, ready in **34 s** cold |

### The deploy drafts

Written for this decision, all **drafts, none installed, none started**:

- **`deploy/tts-qwen3-vc.service`** — user unit, `DRAFT — UNTESTED` header in
  the style of the two tier units. `docker run` in the foreground with the
  image id pinned by an `ExecStartPre` guard, `After=`/`Requires=` on
  `tier-b-vllm.service` plus an `ExecStartPre` that polls
  `http://127.0.0.1:8004/health` — the same barrier mechanism
  `tier-b-vllm.service` uses to wait for tier-a. `TimeoutStartSec=780`
  (600 s barrier + 180 s for a 34 s engine). `ExecStop=docker stop -t 30`.
  The header carries the rebuild commands, the memory numbers and the
  one-TTS-engine-at-a-time rule.
- **`deploy/tts-qwen3-vc/`** — `voices.json` (Part B's file plus `seed: 1234`),
  `voice.wav` (copied from `bench/05/ref/`, sha256 verified against
  `bench/05/ref/PROVENANCE.md`), `run_server.py` (the packaging repo's file,
  sha256 `16a6c710481ab1bd4daefe2f194fcaee0ee839b72ea6740fed98e87f2c497610`,
  not baked into the image), and an empty `speakers/` for the cached embedding.
  Mounted at `/config` and `/voices` **instead of** `bench/06/`'s config
  directory, because the server writes to `/config` and `bench/06/` is a
  measurement record.
- **`deploy/models.md`** — the manifest: Tier A, Tier B and this engine, with
  repo, revision, hashes where a task recorded them, licence, runtime/image,
  port, memory and the source file for every value. Tier A's and Tier B's
  weight hashes and licences are marked **not recorded (task 01 / task 02)**;
  none was computed or inferred.

**Nothing was started.** No container was run, no `systemctl` was invoked, no
server was signalled, and no file under `bench/05/` or `bench/06/` was
modified. The three `deploy/` paths the Acceptance section flags as having
appeared at 22:43–22:48Z are these, written by this agent while Part C was
running.

### What the decision does not settle

Ryan chose on the **voice**, from the listening set. Part C's turn numbers are
not overturned by that and are the open item that follows the choice:

- In the turn, this configuration needs **0.518 s per 320 ms chunk under load
  (RTF 1.62)** — first audio **5.678 s**, tail **15.206 s**, **9 of 10 turns
  underrun** — against task 05's Qwen3-TTS on vLLM-Omni at 2.939 s / 5.001 s /
  1.10 s of engine-charged gap on the same harness.
- Part C's own reading is that `chunk_size` is the lever: 4 wins standing alone
  and loses under load, 12 costs 960 ms of first audio, and **8 has never been
  measured** — one 20-minute pass. The deploy draft carries **4**, the measured
  value, and that is the first thing to revisit before anything is enabled.
- So the engine is settled and the chunk size is not. Changing it is one key in
  `deploy/tts-qwen3-vc/voices.json`; changing it without a measurement is not.
