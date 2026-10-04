# Task 68: what grows in the engine's memory

Brief: `docs/tasks/68-engine-memory-growth.md`. Box: gx10-1, every arm. Raw
under `bench/68/gx10-1/`; the sample files on the box under
`~/bench-archive/68/` with their sha256. Written 2026-09-23 03:12Z
(`date -u +%Y-%m-%dT%H:%M:%SZ`, this box) over measurements already taken; no
request was sent to the engine and nothing was restarted while this file was
written.

**Parts A, B and D were run. Part C was not run, and the reason is that Part B's
own control had already answered it** — see "Part C, skipped" below.

The goal was to name the process and the mechanism. Both are named, with source
lines hash-checked against the running image. The change the reads pointed to
was taken as deviation **D9**, and this file's headline is the same measurement
on the engine with it and the engine without it.

---

## The engines

Two engines appear below. Every number says which one it came from.

**The old engine** — the one that grew.

    container     qwen38-flash-retained-654c40bdb5f6
    container id  654c40bdb5f6dd08c98ee9ccc7ea47a26829d29e91898c0de1d67a84eadfb176
    started       2026-09-22T22:04:02.164773609Z
    finished      2026-09-23T01:42:00.849844097Z
    EngineCore    pid 4159982    API server pid 4159740    Worker pid 4160118

**The engine as it serves now** — the same image, one flag different.

    container     qwen38-flash
    container id  ee687353b1c15b6de6a53393279300dbedabf3179b60e518fb083701b80e6f31
    image         vllm/vllm-openai:qwen38-flash-next
    image id      sha256:d464f3b466fa9c45ddbff8a812e80564503b6879a9fd95c1a47514f3f0df5a4a
    vLLM          0.1.dev20073+g8e685d198
    checkpoint    local-inference-lab/Qwen3.8-Flash-Next-NVFP4
    runtime       MiaAI-Lab, via deploy/qwen38-mia-recreate.sh, deviations D1-D9
    started       2026-09-23T01:43:07.271874021Z
    SERVE line    2026-09-23T01:53:06.025521514Z   RestartCount 0   unless-stopped
    block         1,600 tokens (interface.py:915)
    KV            14.1 GiB / 1,097,065 tokens, 4.18x at 262,144
    endpoint      http://127.0.0.1:18300           model id  qwen3.8-flash-next

Read back with:

    docker inspect qwen38-flash --format '{{.Id}} {{.Image}} started={{.State.StartedAt}} restarts={{.RestartCount}}'
    docker inspect qwen38-flash --format '{{json .Args}}'
    docker logs -t qwen38-flash 2>&1 | grep -m1 'Application startup complete'
    docker logs qwen38-flash 2>&1 | grep -E 'interface.py:915|GPU KV cache size|version 0\.'

The live argv carries `--mm-processor-cache-gb 0` and is otherwise the task 58
boot 3 argv: `--max-num-seqs 4`, `--max-num-batched-tokens 2048`,
`cudagraph_capture_sizes [1,2,3,4]`, `--gpu-memory-utilization 0.753`,
`--scheduling-policy priority`, `--enable-log-requests`,
`--enable-prompt-tokens-details`, `--distributed-executor-backend mp`.

> **Dated correction, 2026-10-03 (planning session, on Ryan's word, RYAN-DECISIONS 39):**
> the lines above describe the engine as it ran until 2026-10-02. Since
> 2026-10-02T20:54:57Z the live engine runs at `--gpu-memory-utilization
> 0.700` (the cutover recorded in results 130 s5.3 and s5.4, taken through
> `deploy/model-performance-d9d10/live_plan.py`; the old container is kept as
> `qwen38-flash-rollback-ee687353b1c1`). Every memory figure in this file is a
> reading at the old 0.753 setting and is not re-measured here.

---

## Part A: the instrument

### A.1 the sampler

`bench/68/gx10-1/sampler.py`, run as a transient `--user` service
`hexapod-t68-sampler` in its own cgroup (`systemd-run --user --unit=… --collect`,
`RuntimeMaxSec=7800`, `MemoryMax=256M`), one row a minute to
`~/bench-archive/68/20260922T222257Z/samples.csv`, `sampler.log` beside it. It
reads the container's cgroup on the host from the container id, `/proc/<pid>/status`
per host-visible engine process, `/proc/meminfo`, `/proc/pressure/memory`, the
driver's used memory, and the engine's `/metrics`. It writes nothing else and
reads nothing from the model. `docker exec` was not used anywhere in this task.

    sha256  41f86c2ff70cd6c7c071e12238da8c6cc426f0b2b7b33721f4678870a162d847
            /home/ryan/bench-archive/68/20260922T222257Z/samples.csv
    (bench/68/gx10-1/B-samples.sha256; re-verified 2026-09-23 03:0xZ with
     `sha256sum samples.csv`, unchanged)

**A per-process field the sampler does not carry:** `PROC_FIELDS` is
`("RssAnon", "RssFile", "RssShmem", "VmSwap")` (`sampler.py:21`). There is no
`Threads` column in `samples.csv`, so no statement about thread count over the
two hours can be made from it — see the thread note in Part D.

### A.2 the sampler driven twice before it was trusted

`bench/68/gx10-1/A2-drives.txt`, 2026-09-22T22:24:13Z. Drive 1 against a row it
must produce: all fields present. Drive 2 against a missing process (pid 999999):
`procs_json = [{"pid":999999,"missing":true}]`, reported as missing rather than
dropped.

**The first drive failed and that is why the drive exists.** The KV column came
back empty because the metric name was wrong: this build exports
`vllm:kv_cache_usage_perc`, not `vllm:gpu_cache_usage_perc`. The name was
corrected and the drive re-run. Recorded as a failure, not smoothed over.

### A.3 the watchdog's own log at both stops

`bench/68/gx10-1/A3-watchdog-stops.txt`, both stops quoted with the ten minutes
before each.

    Stop 1  2026-09-22 09:22:25Z   (bench/61/gx10-1/recovery/memwatch-through-stop.log)
      below MemFree floor 5/5: MemFree=1154 MiB MemAvailable=10225 MiB
      MemFree under 2 GiB for 5 samples -> stopping qwen38-flash
      stopped (NV_ERR_NO_MEMORY seen since watchdog start: 0)
      the ten minutes before: container 14,538 -> 15,354 MiB, anon 12,777 -> 13,789 MiB

    Stop 2  2026-09-22 20:05:17Z   (/dev/shm/task64-recovery-20260922T1632Z/memwatch.log)
      below MemFree floor 5/5: MemFree=2011 MiB MemAvailable=10107 MiB
      stopped (NV_ERR_NO_MEMORY seen since watchdog start: 15)
      the ten minutes before: container 15,026 -> 14,906 MiB, anon 14,256 -> 14,190 MiB

**A correction inside A.3, recorded there and repeated here.** The second stop
was at 20:05:17-19Z, not at ~21:42Z as the journal first suggested. Docker
agrees: `finished=2026-09-22T20:05:19.769239848Z exit=0 oom=false`. The
21:42-21:46Z journal entries are a test run and a failed recovery launch, not a
stop.

**The two stops do not share an immediate cause.** Stop 1's last ten minutes
show anon climbing 1,012 MiB; stop 2's show anon flat and `MemFree` simply
sitting on the floor. Part B's rate makes stop 1's climb about the right order
for a busy ten minutes of describes; stop 2 it does not explain, and this file
does not claim to.

---

## Part B: two hours under production traffic

`~/bench-archive/68/20260922T222257Z/samples.csv`, 122 rows, one a minute,
window **2026-09-22T22:22:57Z → 2026-09-23T00:23:15Z** (2.00 h) on the **old**
engine. Read in `bench/68/gx10-1/B-two-hours.txt`; every figure below was
recomputed from the CSV while this file was written.

`vllm:request_success_total` 33.0 → 160.0, **+127 requests**.

### B.2 the read

**The cgroup** (from the container id, read on the host):

| line | start | end | delta |
|---|---|---|---|
| `anon` | 8,038.8 MiB | 9,677.3 MiB | **+1,638.5** |
| `file` | 2,598.9 MiB | 1,924.0 MiB | −674.9 (page cache reclaimed) |
| `shmem` | 153.3 MiB | 153.8 MiB | +0.5 |
| `kernel` | 356.0 MiB | 359.9 MiB | +3.9 |
| `sock` | 0.0 MiB | 0.0 MiB | +0.0 |
| `memory.current` | 10,999.9 MiB | 11,964.3 MiB | +964.4 |

Driver memory 91.627 → 91.590 GiB, **flat** (−0.04).

**Per process, `RssAnon`. One process carries all of it.**

| pid | cmd | start MiB | end MiB | delta | /h | /request |
|---|---|---|---|---|---|---|
| 4159982 | `VLLM::EngineCore` | 2,029.1 | 3,685.5 | **+1,656.3** | +826.2 | +13.04 |
| 4160118 | `VLLM::Worker` | 2,480.0 | 2,485.7 | +5.7 | +2.9 | +0.04 |
| 4159740 | `vllm serve` (API server) | 2,495.0 | 2,471.7 | **−23.4** | −11.7 | −0.18 |
| 4160333 | `multiprocessing.spawn` child | 972.0 | 971.8 | −0.2 | | |
| 4159981 | `resource_tracker` | 5.5 | 5.5 | +0.0 | | |
| 4169393 | `torch_shm_manager` | 57.1 | 57.1 | +0.0 | | |

No pid appeared or disappeared in the window. In exact kB, EngineCore went
**2,077,836 → 3,773,932 kB, +1,696,096 kB**.

### time or requests: requests, and the separation is clean

Per-minute `RssAnon` deltas for the EngineCore pid against the per-minute delta
of `vllm:request_success_total`, over **every** minute of the window, not a
chosen stretch:

    minutes with ZERO requests:  n=49   EngineCore  +0.0 MiB   (uncached tokens 0)
    minutes with requests:       n=72   127 reqs    +1,656.3 MiB
    minutes that fell by >1 MiB: n=0

**It is not time** (49 zero-request minutes moved 0.0 MiB). **It is not the
mmapped PLE table** (that is file-backed; the boot line reads
`mmap table attached (320001536 rows x 90 B = 26.82 GiB) [MADV_RANDOM]`, and
cgroup `file` *fell* 674.9 MiB). **It is not the driver or KV** (flat).
**It is not shmem, kernel or socket memory** (all flat). It is
`VLLM::EngineCore`'s own anonymous memory, and it is never given back.

### the growth is bursty, and "13.04 MiB/request" is an average over a shape that is not uniform

    last minute with growth   2026-09-22T22:49:15Z   EngineCore 3,685.4 MiB
    window end                2026-09-23T00:23:15Z   EngineCore 3,685.5 MiB

    minutes with growth > 1 MiB:  n=23   78 reqs   174,477 uncached tokens   +1,656.0 MiB
    minutes without:              n=98   49 reqs    71,197 uncached tokens      +0.4 MiB

98 of 121 minutes moved nothing at all, **including minutes that prefilled
71,197 uncached tokens and served 49 requests**. 23 minutes carried all of it.
Neither the request count nor the uncached-token count explains *which* minutes
grow.

**And the plateau was a pause, not saturation.** A spot sample at 01:05:24Z, 42
minutes after the window closed: EngineCore 3,685.5 → **4,414.7 MiB** (+729.2)
over 51 further requests. The long-run average over 22:22Z → 01:05Z is
**~13.4 MiB/request, ~877 MiB/h**.

### the population the average is over — and the number that actually matters

The +127 requests are **not one population**, and this is what made the
per-request average misleading. The engine's own request log separates them
exactly, and its total agrees with the metric to the request:

    docker logs qwen38-flash-retained-654c40bdb5f6 \
      --since 2026-09-22T22:22:57Z --until 2026-09-23T00:23:15Z 2>&1 \
      | grep 'Received request' | grep -o 'max_tokens=[0-9]*' | sort | uniq -c
        67 max_tokens=256      <- perception SEV clip describes
        60 max_tokens=8        <- the brain's warm loop
    67 + 60 = 127 = the vllm:request_success_total delta.  (run 2026-09-23 03:0xZ)

So the rate is **+1,656.3 MiB over 67 describes = 24.72 MiB per describe**, and
the 60 warm requests cost nothing measurable. The "13.04 MiB/request" figure in
`B-two-hours.txt` is the same growth divided by a denominator that includes 60
requests which do not cause it; it is kept here because it was published, and
**24.72 MiB per describe is the figure that should be quoted.**

---

## Part C, skipped, and why

**Part C was not run.** Part B's own control had already answered the question
Part C exists to ask, and running it would have been an announced outage of the
robot's producers to re-measure something already measured.

Part C's decision rule is: "If the growth continues at the same rate with zero
requests, it is time … if it stops, it is per request." Part B contains 49
minutes with zero requests, spread through the two hours rather than gathered
into one block, and EngineCore's anonymous memory moved **+0.0 MiB** across all
49. That is the same comparison Part C would have made, on rows already taken,
without stopping perception or telling Ryan the robot is deaf for an hour.

**And it was answered a second time, harder, for free.** The task 69 baseline
run held `brain.service` and `perception.service` through their units for its
own reasons on 2026-09-23 02:25:44Z-02:31:56Z. Task 68's watch was running
across it. That gave the controlled hour Part C asked for, as a by-product, with
150 requests served into the engine and **not one of them carrying a clip**:

    docker logs qwen38-flash --since 2026-09-23T02:25:44Z --until 2026-09-23T02:31:56Z 2>&1 \
      | grep 'Received request' | grep -o 'max_tokens=[0-9]*' | sort | uniq -c
       100 max_tokens=1        48 max_tokens=384        1 max_tokens=90        1 max_tokens=96
       (zero max_tokens=256 — no describe reached the engine in the hold)

EngineCore across that hold, 13 samples 02:25:46Z → 02:31:46Z:
**1,411,012 → 1,411,420 kB, +408 kB (0.398 MiB), 0 steps.** 150 requests, about
half a megabyte, no step. Part C's "it stops when requests stop" is therefore
established twice, and the second time with *requests still flowing* — which is
stronger than Part C's own design, because it separates requests from **image**
requests, which Part C could not have done.

This is recorded as a skipped part with its reason, not as a completed one.

---

## Part D: the arm the reads point to

### D.1 the mechanism, from the image's own source

Source was read out of the running image with the throwaway-container pattern —
`docker create` a container that is never started, `docker cp` one named file,
`docker rm` — landing on `/dev/shm/hexsrc/`, never on the engine's NVMe. Each
file was hash-checked against the image's own `RECORD`. Example, run while this
file was written:

    C=$(docker create --name hexsrc-t68-writeup sha256:d464f3b466fa… /bin/true)
    docker cp "$C":/usr/local/lib/python3.12/dist-packages/vllm/v1/serial_utils.py /dev/shm/hexsrc/v1_serial_utils.py
    docker rm "$C"
    # sha256 urlsafe-b64 of the copy: 11wXoJgjGyOYy9t9pvmYPluSKcC6E4sodJNNRfr9Hyg
    # RECORD line 4673: vllm/v1/serial_utils.py,sha256=11wXoJgjGyOYy9t9pvmYPluSKcC6E4sodJNNRfr9Hyg,24093
    # identical.

`vllm/envs.py` was hash-checked the same way against `RECORD` line 484
(`-3Aeky_yY2EtUgwUR9_b2ILaMobIicTgFzXIRWw9tQg`, 110,912 bytes); it is on the box
at `/dev/shm/probe_envs.py` under a name that does not say what it is.

Line numbers below are this image's, verified by reading them, not remembered.

**1. EngineCore holds a multimodal processor cache.** It is constructed in the
engine core process at `vllm/v1/engine/core.py:179-181`:

    mm_registry = MULTIMODAL_REGISTRY
    self.mm_receiver_cache = mm_registry.engine_receiver_cache_from_config(vllm_config)

and every image-bearing request is put into it at `core.py:977-979`:

    if self.mm_receiver_cache is not None and request.mm_features:
        request.mm_features = self.mm_receiver_cache.get_and_update_features(...)

**2. It is a byte-capacity LRU of `mm_processor_cache_gb` GiB, default 4.**
`vllm/config/multimodal.py:152`:

    mm_processor_cache_gb: float = Field(default=4, ge=0)

built at `vllm/multimodal/cache.py:692-694`:

    self._cache = MultiModalCache.get_lru_cache(
        mm_config.mm_processor_cache_gb,
        MultiModalKwargsItem,
    )

and keyed by `mm_hash` — looked up at `cache.py:703`
(`if (cached_item := self._cache.get(mm_hash)) is not None:`) and stored at
`cache.py:712` (`self._cache[mm_hash] = mm_item`). `mm_hash` is a **content
hash** of the media (`vllm/multimodal/hasher.py`, blake3 by default,
`hash_kwargs` → `hasher.hexdigest()`).

*(The facts handed to this file cite `cache.py:700` for the key; :700 is the
`mm_item` parameter of the signature, the lookup is :703 and the store is :712.
Both point at the same function; the exact lines are given here.)*

**3. Because it is content-keyed and camera clips never repeat, it can never
hit.** This is not an inference. The old container logged its hit rate 4,095
times over its whole life and it was 0.0% every one of them:

    docker logs qwen38-flash-retained-654c40bdb5f6 2>&1 \
      | grep -o 'MM cache hit rate: [0-9.]*%' | sort | uniq -c
      4095 MM cache hit rate: 0.0%
    (run 2026-09-23 03:0xZ.  An earlier read of the same query during the task
     returned 4,085; the container was still serving then and logged ten more
     stats lines before it stopped at 01:42:00.849Z.  4,085 of 4,085 and 4,095
     of 4,095 are the same finding: never one hit.)

After D9 the line appears **0** times in the new container
(`docker logs qwen38-flash 2>&1 | grep -c 'MM cache'` → `0`), because with the
cache disabled it is never constructed.

**4. What it retains is not tensors — it is whole ZeroMQ receive frames.** This
is the part that makes 4 GiB of accounted capacity cost much more than 4 GiB of
host memory.

- `MsgpackDecoder` defaults `share_mem=True` (`vllm/v1/serial_utils.py:326`,
  inside the `__init__` at `:323-328`).
- EngineCore's decoders do not override it (`core.py:1661-1663`).
- Frames arrive zero-copy: `type_frame, *data_frames = input_socket.recv_multipart(copy=False)`
  (`core.py:1711`), decoded at `core.py:1722` and handed straight to
  `preprocess_add_request` at `:1724`.
- Any mm tensor at or over `VLLM_MSGPACK_ZERO_COPY_THRESHOLD` bytes becomes its
  own ZeroMQ frame rather than being inlined (`serial_utils.py:262`, the aux
  buffer appended at `:270-271`). That threshold is **256** in this build:
  `envs.py:220` `VLLM_MSGPACK_ZERO_COPY_THRESHOLD: int = 256`, and
  `envs.py:1647-1648` reads it from the environment with `"256"` as the default.
- `_decode_tensor` (`serial_utils.py:399-425`) returns a **view** into that
  frame. `arr = torch.frombuffer(buffer, dtype=torch.uint8)` at `:416`, then
  `if not is_aux:` at `:420` (false for an aux-buffer tensor, so no clone) and
  `elif not self.share_mem:` at `:422` (false, so no pin and no clone). The
  return at `:425` is `arr.view(torch_dtype).view(shape)` — a view.

The source states the assumption it is relying on, two lines above the
equivalent ndarray path, at **`serial_utils.py:391-392`**:

    # zero-copy decode. We assume the ndarray will not be kept around,
    # as it now locks the whole received message buffer in memory.

*(the facts handed to this file cite `:390-391`; the comment is at `:391-392`.)*

The cache keeps it. `core.py:1722-1723` → `preprocess_add_request` →
`core.py:977-979` → `cache.py:712`. **The assumption is violated by the line
that stores the value.**

**5. The LRU's own bound is enforced on under-counted bytes.** The charge is the
view's extent, not the frame it pins — `cache.py:137-138`:

    if isinstance(leaf, torch.Tensor):
        return leaf.nbytes

so a 4 GiB cache can hold far more than 4 GiB of pinned receive buffers, and RSS
can overshoot the configured bound without the cache believing it is full.

### what was ruled out, with citations

- **The encoder cache is on the GPU**, and its host-side structures live in the
  **Worker** process, not EngineCore. `vllm/v1/worker/gpu/mm/encoder_cache.py:13`
  is `self.encoder_outputs: dict[str, torch.Tensor] = {}`, freed at `:42-43`
  (`def free_encoder_cache` / `self.encoder_outputs.pop(mm_hash, None)`).
  `vllm/v1/core/encoder_cache_manager.py:19` is the manager class and `:212-218`
  is its slot accounting. The engine runs
  `--distributed-executor-backend mp`; the Worker pid (4160118) is distinct from
  the EngineCore pid (4159982), and `/proc/<pid>/status` `NSpid` confirmed which
  host pid is EngineCore. The Worker moved **+5.7 MiB** over the two hours.
- **`encoder_runner.py:120`'s logged 16384-token budget sizes no allocation.**
  It is a `logger.info_once`; the budget itself is
  `return min(self.encoder_compute_budget, self.encoder_cache_size)`
  (`vllm/multimodal/encoder_budget.py:195-196`), a pure `min`.
- **A retained per-request recurrent state is arithmetically excluded.** A whole
  state is **56.11 MiB** at bfloat16 (SSM 48×128×128 per layer × 36
  linear-attention layers = 54.00 MiB, plus 2.11 MiB of conv window), or 112.22
  MiB at the config's float32 — 2.3× and 4.5× the measured 24.72 MiB per
  describe.

### the steps are exactly quantised

The unit is **1,530 pages = 6,266,880 bytes = 6,120 kB**, page-aligned, plus
exactly one page per request. Every step observed:

| step (kB) | pages | = units × 1,530 + pages | requests in the step |
|---|---|---|---|
| 24,484 | 6,121 | 4 × 1530 + 1 | one |
| 30,604 | 7,651 | 5 × 1530 + 1 | one |
| 48,968 | 12,242 | 8 × 1530 + 2 | two |
| 85,692 | 21,423 | 14 × 1530 + 3 | three (4+5+5) |

**The plateau watch's six steps close exactly.**
`~/bench-archive/68/plateau-20260923T012613Z/plateau.csv`, 32 samples every 30 s,
`/proc` only, no `/metrics` scrape so the instrument cannot be the cause:

    01:30:13Z +24,484   01:30:43Z +24,484   01:31:13Z +48,968
    01:31:43Z +24,484   01:32:13Z +48,968   01:32:43Z +85,692
    4 + 4 + 8 + 4 + 8 + 14 = 42 units;  1 + 1 + 2 + 1 + 2 + 3 = 10 pages
    42 × 6,120 kB + 10 × 4 kB = 257,080 kB
    plateau.csv end minus start: 5,267,536 -> 5,524,616 kB = 257,080 kB.  Exact.

**What the unit is, as arithmetic and nothing more.** 6,266,880 = 960 × 544 × 3
× 4, which is one RGB float32 frame at the clip's own long edge — perception
downscales to `CLIP_MAX_EDGE = 960` (`perception/src/perception/sev.py:262`)
with the short edge of a 1920×1080 frame landing at 540 and rounding to 544.
That the arithmetic fits is recorded because it fits three ways at once (page
alignment, the 960 edge, and the 4-and-5-unit step sizes against a clip's
`billed_frames = max(4, int(duration_s * 2.0))`, `sev.py:1226-1230`). **It is
not established** that the retained object is that tensor; nothing in the
retained evidence identifies the tensor, and a decomposition that fits is not a
decomposition that happened.

**The quantisation does not close over the two-hour window**, and that is
recorded rather than hidden. 1,696,096 kB ÷ 6,120 = 277.14 units; solving
`424,024 = 1530·F + N` gives F = 277 units and N = 214 pages against 67
describes, so the "one page per request" term is a property of the individual
steps, not of the aggregate. The one-minute sampler cannot see sub-minute steps
combining and `RssAnon` carries other drift. **277 units over 67 describes is
4.13 units per describe**, which is consistent with the 4- and 5-unit steps
observed, and that is as far as it goes.

**Threads.** `burst.csv` carries a `Threads` column and it reads **74 on all 27
samples** of 2026-09-23T01:08:10Z-01:10:20Z, across eight steps — so the steps
are not per-thread arena growth. `samples.csv` has no `Threads` column
(`sampler.py:21`), so **no claim is made about thread count over the two hours**;
the constancy is established over 2 min 10 s, not over 2 h.

### D.1 the flag

    --mm-processor-cache-gb 0

- Registered at `vllm/engine/arg_utils.py:1312`, inside `EngineArgs.add_cli_args`,
  and inherited by `AsyncEngineArgs` (`arg_utils.py:2849`,
  `class AsyncEngineArgs(EngineArgs):`), so it reaches `vllm serve`.
- 0 is legal (`Field(default=4, ge=0)`) and disabling:
  `vllm/multimodal/registry.py:285-286`

      if mm_config.mm_processor_cache_gb <= 0:
          return None

- Upstream's own docstring at `vllm/config/multimodal.py:160` says: *"Set to `0`
  to disable this cache completely (not recommended)."* The parenthetical is
  quoted because it is there; the measured cost of the cache on this workload is
  below, and the hit rate it buys is 0.0% in 4,095 of 4,095.
- **No env var exists in this build.** The only `VLLM_MM_*` name in
  `vllm/envs.py` is `VLLM_MM_HASHER_ALGORITHM`
  (`grep -o 'VLLM_MM_[A-Z_]*' /dev/shm/probe_envs.py | sort -u`).

Implemented as deviation **D9** in `deploy/qwen38-mia-recreate.sh` (line 293
onward; applied at `:682`, checked at `:789`, announced at `:1139`). That file's
deviations run D1-D8, so this is its D9; planning's **"D11"** is the EXL3
recipe's numbering, and the cross-reference is written into the script at
`:1139` so the two numberings cannot drift apart silently.

### D.2 the result — the same measurement on both engines

**The old engine**, `plateau.csv`, 32 samples, 01:26:13Z → 01:41:44Z (15 min 31 s):

    EngineCore RssAnon  5,267,536 -> 5,524,616 kB   = +257,080 kB (+251.05 MiB)
    6 steps, all inside 01:30:13Z-01:32:43Z
    describes over the same span (engine's own request log):  13
      12 of them in one burst 01:30:12Z-01:32:52Z, one at 01:41:36Z

**The D9 engine**, `~/bench-archive/68/d9-20260923T015415Z/d9.csv`, 43 samples,
02:32:46Z → 02:53:46Z (21 min 0 s), same instrument, `/proc` only:

    EngineCore RssAnon  1,517,412 -> 1,517,420 kB   = +8 kB (0.008 MiB)
    0 steps.  The only two non-zero samples in the whole stretch are +4 kB each,
    at 02:33:16Z and 02:40:46Z.
    describes over the same span (engine's own request log):  65

| | old engine | D9 engine |
|---|---|---|
| window | 01:26:13-01:41:44Z (15 m 31 s) | 02:32:46-02:53:46Z (21 m 0 s) |
| describes served | **13** | **65** |
| EngineCore RssAnon | **+251.05 MiB** | **+8 kB** |
| steps | **6** | **0** |
| per describe | 19.3 MiB | 0.00012 MiB |

The windows are **not** the same length; the watches were what they were, and
the describe counts rather than the durations are the thing being compared. Five
times the describes, and four and a half orders of magnitude less memory.

**The whole D9 boot says it again over a longer arm.** From the SERVE line to
the last sample, 01:53:06Z → 03:04:47Z (1 h 11 m), the live engine served **174**
describe-shaped requests:

    docker logs qwen38-flash --since 2026-09-23T01:53:06Z --until 2026-09-23T03:04:47Z 2>&1 \
      | grep 'Received request' | grep -o 'max_tokens=[0-9]*' | sort | uniq -c
       100 max_tokens=1     174 max_tokens=256     48 max_tokens=384
        36 max_tokens=8       2 max_tokens=90       1 max_tokens=96

and `EngineCore` rose **+168,016 kB (+164.08 MiB)** over 141 samples, all of it
in four samples. At the old engine's 24.72 MiB per describe, 174 describes would
have been **+4,301 MiB**.

### how a describe is identified, and why that identification is sound

This matters, because the describe count is the denominator of every rate above.

**Describes are perception's SEV clips**, sent by
`perception/src/perception/sev.py` — a `video_url` mp4 data URI plus a text
prompt (`clip_messages`, `sev.py:1311-1325`), posted with raw `http.client`
straight to `PERCEPTION_SEV_URL` (`sev.py:1355-1359`, `:1459`), **bypassing the
model gateway entirely**. Its constants are `MAX_TOKENS = 256` (`sev.py:340`),
`TEMPERATURE = 0.2` (`sev.py:341`), `PRIORITY = 1` (`sev.py:349`), tier a
(`sev.py:365`). It sends no `top_p` and no `top_k`; those appear in the engine's
log because the checkpoint's `generation_config.json` supplies them, so they
discriminate nothing.

Three independent checks that `max_tokens=256, temperature=0.2` is the describe
population and the whole of it:

1. **Grep over the repo.** `MAX_TOKENS = 256` with `TEMPERATURE = 0.2` occurs in
   exactly one place, `sev.py:340-341`. The only other Tier A caller with 256 is
   the history summariser (`brain/src/brain/context/history.py:361`), which sends
   **no** temperature at all and so inherits the engine default, not 0.2.
2. **The counts close against the metric.** Over the Part B window the request
   log holds 67 + 60 = 127 requests and `vllm:request_success_total` moved by
   exactly 127.
3. **The ledger accounts for the rest.** In the D9 comparison window the only
   ledgered Tier A traffic is 10 `warm` rows, matching the 10 `max_tokens=8`
   lines exactly; the other ledgered consumers in that window
   (`mind.predict` 4, `mind.preoccupation` 1) are **tier b** and never reach this
   engine:

       SELECT json_extract(json_extract(json,'$'),'$.tags.consumer'),
              json_extract(json_extract(json,'$'),'$.tier'), count(*)
         FROM ledger WHERE source='model_gateway' AND ts>='2026-09-23T01:00:00Z'
        GROUP BY 1,2;
       appraiser|a|1   mind.predict|b|7   mind.preoccupation|b|4   warm|a|64

**A SEV describe writes no ledger row of its own.** A describe that succeeds but
produces no EVENT line returns without writing (`sev.py:2565-2570`), which is the
common case in a quiet room; there is no `sev_call` row to match the gist
stage's `gist_call`. The only durable per-call record is the engine's own
request log, and the only durable count is the cumulative `described` counter
folded onto perception's `tick_summary` row every 60 s
(`sev.py:2840` → `tick.py:693` → `tick.py:838`). That counter corroborates the
D9 window independently:

    SELECT ts, json_extract(json_extract(json,'$'),'$.stage_counters.sev.described')
      FROM ledger WHERE source='perception'
       AND json_extract(json_extract(json,'$'),'$.event')='tick_summary'
       AND ts>='2026-09-23T02:32:00Z' AND ts<'2026-09-23T02:55:00Z' ORDER BY ts;
    -- 02:32:58Z -> 3 ... 02:53:59Z -> 68, counting from perception's restart at
    -- 02:31:58Z.  65 of those fall inside 02:32:46Z-02:53:46Z: the engine log's
    -- figure, from the other end of the wire.

**No such corroboration exists for the old-engine arm**, because perception
wrote no `tick_summary` row at all between 19:08:08Z and 02:32:58Z — see the
wedge below. For that arm the engine's request log is the only witness, and it
is used as such.

### the D9 hour, three segments

`~/bench-archive/68/d9-20260923T015415Z/d9.csv`, `d9-watch.sh`, EngineCore
`RssAnon` from `/proc` every 30 s, no `/metrics` scrape. The script's stated
expectation was one it could fail: *"Expectation to FALSIFY: flat. A step of
~24,484 kB would refute the fix."*

| segment | samples | span | delta | steps |
|---|---|---|---|---|
| pre-hold, describes running | 63 | 01:54:15Z → 02:25:16Z | **+61,608 kB (+60.16 MiB)** | **3** |
| the producer hold, 150 requests, all text | 13 | 02:25:46Z → 02:31:46Z | **+408 kB (+0.398 MiB)** | **0** |
| post-restore, 65 describes | 43 | 02:32:46Z → 02:53:46Z | **+8 kB** | **0** |
| the whole hour | 120 | 01:54:15Z → 02:53:46Z | +168,016 kB (+164.08 MiB) | 4 |
| the watch to its end | 180 | 01:54:15Z → 03:23:47Z | +168,016 kB (+164.08 MiB) | 4 |

The last row is the useful one, and it was written before the watch finished;
the completed figure is below.

**The watch ran to its own ceiling and closed at 03:24:17Z, 180 samples.** From
the 02:32:16Z step's value of 1,517,412 kB to the final read of 1,517,420 kB:
**+8 kB over 51 minutes 31 seconds, 102 samples, zero steps**, with describes
flowing throughout and both producers up. Four steps in the whole hour and a
half, none after 02:32:16Z. The watch's own last two lines:

    2026-09-23T02:32:16Z STEP +105992 kB -> 1517412 kB (1481 MiB); api 2466 MiB
    2026-09-23T03:24:17Z ceiling; final 1517420 kB

The three pre-hold steps are at 01:56:15Z (+24,428), 01:56:45Z (+24,484) and
02:06:15Z (+12,260). Four describes reached the engine in 01:54:15Z-01:56:45Z
and eight in 01:56:45Z-02:06:15Z, so describes were flowing when they happened.
They are not explained — see below.

*(Results 69 §"The memory witness" reads the same file over the hold as 12
samples 02:25:46Z-02:31:16Z, +400 kB. The 13th sample at 02:31:46Z, +8 kB, is
still inside the hold — the integration pass began at 02:31:47.074Z. Both
readings are of the same rows with different right edges, and neither is wrong.)*

### D.2 the verdict, said exactly

**The steady per-describe retention is gone.** On the old engine every describe
cost 19-25 MiB and it was never returned; on the D9 engine 65 consecutive
describes cost 8 kB and 174 across the boot cost 164 MiB, all of it in four
samples, none of it recurring.

**"Fixed" is not the word, and it is not used.** 164 MiB of residue on this boot
is unexplained (below), it is not zero, and a boot is 71 minutes of evidence
against a fault that took hours to reach a watchdog floor. The accurate
statement is the one above: the per-describe retention is gone and the residue
did not recur across 65 describes and the 32 minutes after them.

**The engine is left on the configuration that grows less**, which is the D9
one, with the watchdog unchanged at 6/2/10 GiB.

---

## Unexplained, and not explained away

**1. The three early steps on the D9 boot.** 24,484 kB is 4 × 1530 + 1 exactly
and 12,260 kB is 2 × 1530 + 5, both of which fit the frame model — but
**24,428 kB = 6,107 pages does not divide by 1,530 at all** (6,107 = 4 × 1530 −
13). Whatever produced it is not the cache the flag disabled, because the flag
means the cache is never constructed, and it is not the frame unit either. Not
established.

**2. The +105,992 kB (103.51 MiB) sample ending 02:32:16Z**, the largest single
step of the whole watch and 13,000 times the post-restore total. That one 30 s
sample contains **both** the task 69 integration pass (six requests,
02:31:47.074Z-02:31:54.991Z) **and** the producer restore (`brain_started` at
02:31:56.320Z). At 30 s cadence the witness cannot separate them, so **it is not
established** which of the two it was, or whether it was either.

It did not repeat: over the following ten minutes, 02:32:46Z-02:42:16Z, with
both producers back, `rss_anon_kB` moved **8 kB in total, two samples of +4 kB**
(02:33:16Z and 02:40:46Z). 26,498 pages is 17.32 × 1530, so it does not fit the
frame model either.

*(Results 69 records this same step and reads the following ten minutes as "4 kB
in total (one sample of +4, the rest 0)". Re-derived from `d9.csv` here, it is
two samples of +4 kB and **8 kB** over 02:32:46Z-02:42:16Z. The conclusion —
that it did not recur — is unchanged.)*

**3. Which minutes grow, on the old engine.** 98 of 121 minutes moved nothing
while serving 49 requests and 71,197 uncached tokens. Concurrency is the obvious
candidate — an allocator high-water mark grows with simultaneous buffers, not
cumulative work — but the `running` gauge is sampled once a minute at the row's
instant and read 0 during the largest growth minute of the window. **That is an
instrument limit, not evidence against concurrency.** Not established, and the
D9 arm removed the need to establish it.

**4. Three of the plateau burst's describes are unaccounted.** The step
arithmetic's page term accounts for 10 requests; 12 describes arrived in the
burst and 13 in the span. The describe at 01:32:52Z is after the last step
sample (01:32:43Z) and the next sample read −36 kB; the describe at 01:41:36Z is
8 s before the watch's last sample. That leaves one inside the burst that added
no page. Stated, not resolved.

---

## Instrument corrections

These matter as much as the result.

**1. Tonight's greedy-regex parser fault.** Prompt throughput was extracted with
`.*throughput: ([0-9.]+) tokens` against a line that carries **two**
throughputs — `Avg prompt throughput: 229.6 tokens/s, Avg generation throughput:
4.0 tokens/s` — and `.*` is greedy, so it captured the **generation** figure
every time. It produced two false conclusions, *"the old container has no
windows above 2,000 tokens"* and *"no describes are reaching the engine since
the restore"*, both sent and both retracted. The fix is anchoring on the field
name (`awk` matching `$i=="prompt" && $(i+1)=="throughput:"`), **not a more
careful regex** — CLAUDE.md's rule that the fix for a pattern fault is a
different tool. What caught it was CLAUDE.md's other rule: a reading constant
across arms in which the measured thing demonstrably changed is a broken reader,
not agreement.

**2. `LIKE '%error%'` matched the KEY.** 45 perception rows counted as errors
were rows containing `"error": null`. There were no errors.

**3. The API server's characterisation, corrected.** It was first reported as
freeing "to the kilobyte", with "net +0.0 MiB over the whole watch". It **did**
return to its exact starting kilobyte once — 2,425,760 kB at 01:31:43Z, from
2,425,760 at 01:26:13Z, having peaked at 2,564,968 in between — and that one
coincidence was generalised. Over the whole watch it netted **+141.5 MiB and
ended at its maximum** (min 2,368.9, max 2,510.4 MiB). The correct
characterisation, which is the one that pointed at EngineCore and which holds:
**the API server oscillates within a band of roughly 140 MiB and does not
accumulate over hours (−23.4 MiB across the two-hour window), while EngineCore's
only ever rises.** The asymmetry is the finding; the stronger phrasing is not
supported.

**4. An orphan-run count taken over a transition log.** Counting `runs` rows in
state `PENDING`/`STREAMING` returned 3,741 and then 3,590, which looks alarming.
`runs` holds one row per state **transition**, so every completed run leaves
those rows behind permanently. Asked correctly — latest state per `run_id` — the
answer was none.

**5. Two from earlier in the task.** `vllm:gpu_cache_usage_perc` is not exported
by this build (it is `vllm:kv_cache_usage_perc`), caught by A.2's mandated drive
of the instrument. And **a credential was printed into a transcript** by a loose
`grep -nE '^BRAIN_VOICE_TTS_URL=|^BRAIN_VOICE_STT'`, which matched
`BRAIN_VOICE_STT_KEY`; the correction is an exact anchor,
`grep -m1 '^KEY_NAME=' <file>`. Ryan's standing ruling was **no rotation**.
Recorded here as a crossing, per CLAUDE.md, not absorbed into a result. No key
value appears in this file.

**6. An unread detached job.** The two-hour sampler was launched with no
scheduled read and was read only when planning asked for it — the exact rule
this session had itself cited twice in the same window. Detaching the work is
half the rule; the timer that reads it is the other half.

**7. The describe denominator, corrected while this file was written.** The
comparison was first framed as "42 describes" on the old engine against "53
describes" on the D9 engine. Re-derived from the engine's own request log, the
old arm's 21-minute window 01:20:00-01:41:00Z holds **12** describe-shaped
requests, the plateau watch's own span holds **13**, and the D9 window holds
**65**. **42 is not a describe count at all — it is the number of 1,530-page
units in the six steps** (4+4+8+4+8+14), which is why it looked like a
population. The comparison is unaffected in direction and is stronger in
magnitude; the denominators above are the measured ones, each with the command
that produced it.

---

## A finding of its own: perception's periodic stages were wedged for 7 h 24 m

While the memory question was being answered, the ledger showed that
perception's periodic writers had stopped and nobody had noticed.

    SELECT json_extract(json_extract(json,'$'),'$.event'), count(*), min(ts), max(ts)
      FROM ledger WHERE source='perception'
       AND ts>='2026-09-22T19:00:00Z' AND ts<'2026-09-23T02:32:00Z' GROUP BY 1;

    gist_call     8   19:00:24.145Z -> 2026-09-22T19:08:12.696Z
    tick_summary  8   19:00:20.538Z -> 2026-09-22T19:08:08.194Z
    sev_event    20   19:00:14.281Z -> 2026-09-22T19:08:31.503Z
    object.enter 38   19:00:04.944Z -> 2026-09-22T19:09:06.327Z
    object.leave 2019 19:00:46.127Z -> 2026-09-23T02:31:59.059Z

The ledgered tier-B gist call (306-token prompts, `every_s` 60.0) last ran
**2026-09-22T19:08:12.696Z** and next ran **2026-09-23T02:32:01.434Z** — a gap
of **7 h 23 m 48.7 s**, resuming at the exact second the producer hold's restore
restarted the unit (`tick_started` at 02:31:58.226Z).

Two stage rows are periodic and cannot legitimately be absent: `gist_call` every
60 s and `tick_summary` every 60 s. Both stopped together and both resumed
together. `object.leave` kept flowing throughout (2,019 rows), so the process was
alive; and the engine's 2,296-token describe traffic continued through the whole
seven hours (67 describes in the Part B window alone), so SEV kept calling. It
was wedged, not idle, and it had been since before this session began.

**Nothing was published to cause it.** `~/.config/hexapod/perception.env` has
not been modified since **2026-09-19 05:33:32.952Z**
(`stat -c '%y %n' ~/.config/hexapod/perception.env`).

Since the restart, read at **2026-09-23T03:08:27Z**:

    SELECT count(*) FROM ledger WHERE source='perception'
      AND json_extract(json_extract(json,'$'),'$.event')='<event>'
      AND ts>='2026-09-23T02:32:01Z';
    gist_call 36   sev_event 26   object.enter 113   wake_delivered 3
    gist_call rows with ok <> true: 0

(An earlier read during the task returned 23 / 14 / 77 / 3; these counts rise
while the stage is alive, which is the point — both readings are quoted with the
time they were taken.)

**The consequence, recorded as a next-slice item.** Perception's health should
carry a **per-stage last-call age** and warn past a threshold, so a wedged stage
is seen the hour it wedges rather than after seven. `sev_silent` already exists
as a liveness fault for one stage (`sev.py:2357`); the gist stage and the tick
summariser have no equivalent, and a stage whose only symptom is *rows that stop
arriving* is invisible to every check that reads the rows it writes.

**And it confounds the headline comparison, so the comparison is not presented
as a clean table of like against like.** The old engine's describe population
came from a **degraded** perception: in 01:20:00-01:41:00Z its describes arrived
as a single three-minute burst (twelve requests, 01:30:12Z-01:32:52Z) with the
rest of the window carrying nothing but the warm loop at one request per two
minutes. The D9 engine's population came from a perception that had just been
restarted and was running normally, at about three describes a minute, evenly.
Both populations are real image describes on the same code path with the same
constants, and the direction of the result does not depend on the difference —
the D9 arm served five times the describes and grew four and a half orders of
magnitude less. But they are **not** the same population, and this file says so
rather than presenting the two windows as matched arms.

---

## A second next-slice item: report the upstream defect to vLLM

Two defects and one nuisance, all in this build
(`0.1.dev20073+g8e685d198`), all verified against the image's own `RECORD`:

1. **Zero-copy msgpack decode combined with a cache that retains the decoded
   view indefinitely.** `serial_utils.py:391-392` states the assumption ("we
   assume the ndarray will not be kept around, as it now locks the whole
   received message buffer in memory"); `_decode_tensor` at `:399-425` returns a
   view with both the clone (`:420`) and pin (`:422`) branches skipped; and
   `core.py:977-979` → `cache.py:712` keeps it. **Each cached image pins a whole
   ZeroMQ receive frame.**
2. **The LRU bound is enforced on under-counted bytes.** `cache.py:137-138`
   charges `tensor.nbytes` — the view's extent, not the frame it pins — so the
   configured `mm_processor_cache_gb` is not the memory the cache costs.
3. **`vllm/v1/engine/tensor_ipc.py:151-153`** has a `logger.warning` with two
   format placeholders and one argument:

       logger.warning(
           "Discarding %d stale tensors from sender %s",
           sender_id,
       )

   which raises inside logging whenever it fires. It does not affect us —
   `mm_tensor_ipc` is `direct_rpc` on this engine — and it is worth reporting
   anyway.

---

## Also recorded

**The stale container removed to free the name ran a different engine shape.**
Identity captured before the `docker rm` at
`bench/68/gx10-1/D9-removed-stale-qwen38-flash-20260923T014257Z.txt`
(container `7908ecbe0d0a…`, exited 2026-09-22T20:05:19.769239848Z). Its argv
carries `--max-num-seqs 8`, `--max-num-batched-tokens 8192` and
`cudagraph_capture_sizes [1..8]`, against the live engine's **4 / 2048 / [1..4]**.
**A "rollback" by starting that container would have been a different engine**,
not the previous one, and the record exists so nobody discovers that during an
outage.

**`mm_probe.py` was written and held, never run.**
`bench/68/gx10-1/mm_probe.py` is a three-arm probe (IMG-DISTINCT / IMG-SAME /
TEXT, all matched to ~2,300 uncached prompt tokens) designed to separate "the
image path retains" from "any sufficiently uncached prefill retains". It was not
run, and the reason is written into the file: its same-image arm opens every
request with a fresh nonce, because an identical image with identical text rides
the prefix cache, prefill is skipped, and the arm would report zero growth *for
a reason that has nothing to do with the hypothesis* — it would have "confirmed"
the cache story whichever story was true. The natural experiments made it
unnecessary: the producer hold (150 text requests, zero clips, +408 kB) is the
TEXT arm, and the two-engine comparison is the rest.

**Extraction artefacts left on tmpfs.** `/dev/shm/hexsrc/` (1.4 MB, 25 files
plus the image's `RECORD`) and `/dev/shm/probe_envs.py` (`vllm/envs.py`, under a
name that does not say so). Both are on tmpfs, not on the engine's NVMe, and
both give their pages back when removed.

**A quantity that was not kept.** `vllm/v1/serial_utils.py` — the file carrying
the mechanism's central citations — was read during the task but not retained
with the other extracted sources; it had to be re-extracted while this file was
written in order to verify the line numbers, and two of them were off by one
(`:390-391` for the comment, which is at `:391-392`). The file is now in
`/dev/shm/hexsrc/v1_serial_utils.py` with its `RECORD` hash checked. A source
line quoted in a result is kept beside the result's other evidence.

---

## Established / not established

**Established.**

- The growth is `VLLM::EngineCore`'s anonymous memory, and only that process's:
  +1,656.3 MiB against the Worker's +5.7 and the API server's −23.4 over the same
  two hours.
- It moves only when image requests are served: 49 zero-request minutes moved
  +0.0 MiB, and 150 text requests under the producer hold moved +408 kB.
- It is not the mmapped PLE table (file-backed; cgroup `file` fell 674.9 MiB),
  not driver memory (flat at 91.6 GiB), not shmem, kernel or socket memory, not
  per-thread arena growth (74 threads across eight steps), and not a retained
  recurrent state (56.11 MiB at bf16 against 24.72 measured).
- It is never freed: zero minutes in the two-hour window fell by more than 1 MiB.
- The mechanism is the EngineCore multimodal processor cache — content-keyed, so
  it can never hit on camera clips (0.0% in 4,095 of 4,095 log lines), retaining
  zero-copy views that pin whole ZeroMQ receive frames, under a byte bound
  computed on the view's extent rather than the frame's.
- The steps are exactly quantised at 1,530 pages plus one page per request, and
  the plateau watch's six steps reconstruct its total to the kilobyte.
- With `--mm-processor-cache-gb 0` (D9), 65 consecutive describes moved 8 kB and
  produced no step; the following 32 minutes moved 0 kB.

**Not established.**

- Which tensor the 6,266,880-byte unit is. The arithmetic fits a 960×544 RGB
  float32 frame three ways; nothing in the retained evidence identifies it.
- What produced the three early steps on the D9 boot, one of which (24,428 kB)
  does not fit the frame model at all.
- What produced the +105,992 kB sample ending 02:32:16Z. Two candidates fall
  inside one 30 s sample and the witness cannot separate them.
- Whether the old engine's burstiness was concurrency-shaped. The `running`
  gauge read 0 during the largest growth minute and is sampled once a minute;
  that is an instrument limit, not evidence.
- Whether the 164 MiB of residue on the D9 boot will recur over a longer watch.
  71 minutes is what there is.
- What caused perception's periodic stages to wedge at 19:08Z. Only that they
  did, for 7 h 23 m 48.7 s, and that nothing was published to cause it.
