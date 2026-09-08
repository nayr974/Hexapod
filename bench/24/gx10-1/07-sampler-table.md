# gx10-1 attempt 1: the 1 Hz samplers, one row per 30 s

Sources, both written by `launch-rank1.sh` at 05:02:19Z and killed by nothing --
they stopped because the box stopped scheduling them:

- `bench/24/gx10-1/rank1-mem.csv` -- `MemFree`, `MemAvailable`, `SwapFree` from
  `/proc/meminfo` at 1 Hz. 869 samples, 05:02:19Z -> 05:36:50Z.
- `bench/24/gx10-1/rank1-gpu.csv` -- `nvidia-smi -l 1` (`power.draw`,
  `power.draw.instant`, `utilization.gpu`, `utilization.memory`,
  `temperature.gpu`, `clocks.current.sm`). 919 samples, 05:02:19Z -> 05:42:35Z.

`memory.used`/`memory.total` are `[N/A]` on GB10 (unified memory), which is why
MemFree from `/proc/meminfo` *is* the GPU memory reading on this box.

Swap: `/swap.img`, 16 GiB, `SwapFree` 16777212 kB at 05:02:19Z and **16777212 kB at the last
sample at 05:36:50Z** -- it never moved by a single page.

## The table

`gap` marks a row whose nearest sample is more than 2 s from the 30 s tick: the
1 Hz loop was not scheduled. `-` means no sample within 45 s of the tick at all.

| UTC | +elapsed | MemFree GiB | MemAvail GiB | swap used GiB | GPU W | GPU util % | phase |
|---|---|---|---|---|---|---|---|
| 05:02:19 | 0:00 | 112.10 | 112.08 | 0.00 | 12.3 | 2 | rank-1 `docker run` returns; container 7b509d097c90 up<br>vLLM resolves Glm5NextForConditionalGeneration, max model len 262144 |
| 05:02:49 | 0:30 | 108.96 | 110.39 | 0.00 | 12.7 | 2 | worker pid 332: world_size=2 rank=1, waiting on 192.168.200.2:29521 |
| 05:03:19 | 1:00 | 108.51 | 109.95 | 0.00 | 12.6 | 2 |  |
| 05:03:49 | 1:30 | 108.56 | 109.98 | 0.00 | 12.6 | 2 |  |
| 05:04:19 | 2:00 | 108.50 | 109.93 | 0.00 | 12.4 | 1 |  |
| 05:04:49 | 2:30 | 108.40 | 109.83 | 0.00 | 12.3 | 0 |  |
| 05:05:19 | 3:00 | 109.08 | 110.53 | 0.00 | 11.9 | 0 |  |
| 05:05:49 | 3:30 | 109.27 | 110.71 | 0.00 | 11.7 | 0 |  |
| 05:06:19 | 4:00 | 109.30 | 110.71 | 0.00 | 11.3 | 0 |  |
| 05:06:49 | 4:30 | 109.32 | 110.74 | 0.00 | 11.3 | 0 | Ryan: `sudo sysctl vm.swappiness=0` (journal, boot -1) |
| 05:07:19 | 5:00 | 108.40 | 109.82 | 0.00 | 11.9 | 2 | rank 0 (gx10-2) joins; TP group forms; SymmMem/MNNVL unavailable, as expected<br>TP1 starts loading weights (184.26 GiB ckpt, 'Available RAM: 14.82 GiB') |
| 05:07:49 | 5:30 | 5.86 | 12.39 | 0.00 | 13.2 | 2 |  |
| 05:08:19 | 6:00 | 2.94 | 8.86 | 0.00 | 13.1 | 2 |  |
| 05:08:49 | 6:30 | 3.52 | 12.12 | 0.00 | 13.3 | 1 |  |
| 05:09:19 | 7:00 | 2.73 | 8.38 | 0.00 | 13.2 | 2 |  |
| 05:09:49 | 7:30 | 3.56 | 11.54 | 0.00 | 13.6 | 2 |  |
| 05:10:19 | 8:00 | 10.48 | 15.44 | 0.00 | 12.2 | 0 | **Loading weights took 183.50 seconds**; marlin FP4 weight-only repack begins |
| 05:10:49 | 8:30 | 6.58 | 8.89 | 0.00 | 15.5 | 13 | RDMA counters still ~0 on both HCAs (03-rdma-counters.txt)<br>drafter loaded (3.15 s); **Model loading took 90.77 GiB and 218.0 s** |
| 05:11:19 | 9:00 | 9.29 | 12.28 | 0.00 | 12.4 | 0 |  |
| 05:11:49 | 9:30 | 10.09 | 13.10 | 0.00 | 11.8 | 0 |  |
| 05:12:19 | 10:00 | 10.09 | 13.10 | 0.00 | 11.7 | 0 |  |
| 05:12:49 | 10:30 | 10.10 | 13.10 | 0.00 | 11.5 | 0 |  |
| 05:13:19 | 11:00 | 10.13 | 13.13 | 0.00 | 11.5 | 0 |  |
| 05:13:49 | 11:30 | 10.15 | 13.15 | 0.00 | 11.3 | 0 | torch threads 20 -> 1<br>encoder cache budget 32242 tokens, profiling 1 video item of max feature size<br>**first NVRM `NV_ERR_NO_MEMORY` in the kernel log** (157 of them to 05:16:28) |
| 05:14:19 | 12:00 | 4.69 | 5.49 | 0.00 | 54.4 | 96 | TileLang compiles `mhc_pre_big_fuse_with_norm_tilelang` (5 s)<br>TileLang compiles `mhc_post_tilelang` (1 s) |
| 05:14:49 | 12:30 | 3.53 | 2.95 | 0.00 | 12.6 | 0 |  |
| 05:15:19 | 13:00 | 3.24 | 2.67 | 0.00 | 12.2 | 0 |  |
| 05:15:49 | 13:30 | 3.37 | 2.90 | 0.00 | 11.9 | 0 |  |
| 05:16:19 | 14:00 | 3.58 | 3.22 | 0.00 | 12.1 | 0 | **Initial free memory 106.56 GiB, reserved 6.0 GiB for KV, skipped memory profiling**<br>last NVRM `NV_ERR_NO_MEMORY`<br>spec-decode rejection sampler warm-up (vocab 154880, num_spec 7)<br>ll_bf16 router GEMM warm-up, shape (4096, 288)<br>**`flashinfer.jit: [Autotuner]: Autotuning process starts ...` -- the last log line ever**<br>RDMA counters read: 2.71e9 / 2.73e9 x4-byte units on the two HCAs |
| 05:16:49 | 14:30 | 1.12 | 0.60 | 0.00 | 12.8 | 3 | last user-space journal line of the boot (a cron PAM session that never closes) |
| 05:17:19 | 15:00 | 0.66 * | 0.04 * | 0.00 | 12.5 * | 0 |  |
| 05:17:49 | 15:30 | 0.66 * | 0.04 * | 0.00 | 12.5 * | 0 | journald starts printing 'Under memory pressure, flushing caches' every 10-17 s |
| 05:18:19 | 16:00 | - | - | - | 12.5 * | 0 |  |
| 05:18:49 | 16:30 | - | - | - | 12.6 * | 0 |  |
| 05:19:19 | 17:00 | - | - | - | 12.6 * | 0 |  |
| 05:19:49 | 17:30 | - | - | - | 12.4 * | 0 |  |
| 05:20:19 | 18:00 | - | - | - | 12.6 * | 0 |  |
| 05:20:49 | 18:30 | - | - | - | 12.6 * | 0 |  |
| 05:21:19 | 19:00 | - | - | - | 12.7 * | 0 |  |
| 05:21:49 | 19:30 | - | - | - | 12.7 * | 0 |  |
| 05:22:19 | 20:00 | - | - | - | 12.4 | 0 |  |
| 05:22:49 | 20:30 | - | - | - | 12.5 * | 0 |  |
| 05:23:19 | 21:00 | - | - | - | 12.5 * | 0 |  |
| 05:23:49 | 21:30 | - | - | - | 12.6 * | 0 |  |
| 05:24:19 | 22:00 | - | - | - | 12.6 * | 0 |  |
| 05:24:49 | 22:30 | - | - | - | 12.6 * | 0 |  |
| 05:25:19 | 23:00 | - | - | - | 12.5 | 0 |  |
| 05:25:49 | 23:30 | - | - | - | 12.5 * | 0 |  |
| 05:26:19 | 24:00 | - | - | - | 12.5 * | 0 |  |
| 05:26:49 | 24:30 | - | - | - | 12.5 * | 0 |  |
| 05:27:19 | 25:00 | - | - | - | 12.6 * | 0 |  |
| 05:27:49 | 25:30 | - | - | - | 12.6 * | 0 |  |
| 05:28:19 | 26:00 | - | - | - | 12.5 * | 0 |  |
| 05:28:49 | 26:30 | - | - | - | 12.5 * | 0 |  |
| 05:29:19 | 27:00 | - | - | - | 12.5 | 0 |  |
| 05:29:49 | 27:30 | - | - | - | 12.6 * | 0 |  |
| 05:30:19 | 28:00 | - | - | - | 12.6 * | 0 |  |
| 05:30:49 | 28:30 | - | - | - | 12.5 * | 0 |  |
| 05:31:19 | 29:00 | - | - | - | 12.5 * | 0 |  |
| 05:31:49 | 29:30 | - | - | - | 12.7 * | 0 |  |
| 05:32:19 | 30:00 | 0.68 * | 0.06 * | 0.00 | 12.7 * | 0 |  |
| 05:32:49 | 30:30 | 0.68 * | 0.06 * | 0.00 | 12.8 * | 0 |  |
| 05:33:19 | 31:00 | 0.68 * | 0.06 * | 0.00 | 12.8 * | 0 |  |
| 05:33:49 | 31:30 | - | - | - | 12.7 * | 0 |  |
| 05:34:19 | 32:00 | - | - | - | 12.8 * | 0 |  |
| 05:34:49 | 32:30 | - | - | - | 12.6 * | 0 |  |
| 05:35:19 | 33:00 | - | - | - | 12.8 * | 0 |  |
| 05:35:49 | 33:30 | - | - | - | 12.7 | 0 |  |
| 05:36:19 | 34:00 | 0.68 * | 0.06 * | 0.00 | 12.9 | 0 |  |
| 05:36:49 | 34:30 | 0.68 | 0.06 | 0.00 | 12.9 * | 0 |  |
| 05:37:19 | 35:00 | 0.68 * | 0.06 * | 0.00 | 12.7 * | 0 |  |
| 05:37:49 | 35:30 | - | - | - | 12.7 * | 0 |  |
| 05:38:19 | 36:00 | - | - | - | 12.9 * | 0 |  |
| 05:38:49 | 36:30 | - | - | - | 12.8 * | 0 |  |
| 05:39:19 | 37:00 | - | - | - | 12.7 * | 0 |  |
| 05:39:49 | 37:30 | - | - | - | 12.7 * | 0 |  |
| 05:40:19 | 38:00 | - | - | - | 12.8 * | 0 |  |
| 05:40:49 | 38:30 | - | - | - | 12.8 * | 0 | mlx5: enP2p1s0f0np0 link down -- gx10-2 hard-powered by Ryan |
| 05:41:19 | 39:00 | - | - | - | 12.7 * | 0 |  |
| 05:41:49 | 39:30 | - | - | - | 12.8 * | 0 | mlx5: rocep1s0f0 port 1 link DOWN |
| 05:42:19 | 40:00 | - | - | - | 12.6 * | 0 | last GPU sample |

`*` = nearest sample more than 2 s off the tick (the sampler was starved).

## Minimum MemAvailable, and when it went

| | value | UTC | elapsed since launch | relative to the last log line (05:16:39Z) |
|---|---|---|---|---|
| first MemAvailable < 5 GiB | **4.84 GiB** (5073444 kB) | 05:14:35Z | 12:16 | 2m 04s before |
| first MemAvailable < 2 GiB | **1.95 GiB** (2040516 kB) | 05:16:10Z | 13:51 | 0m 29s before |
| first MemAvailable < 1 GiB | **0.98 GiB** (1029148 kB) | 05:16:41Z | 14:22 | 0m 02s after |
| minimum MemAvailable | **0.04 GiB** (41200 kB) | 05:17:26Z | 15:07 | 0m 47s after |

MemFree at the same moments: 05:14:35Z -> 5.38 GiB, 05:16:10Z -> 2.39 GiB, 05:16:41Z -> 1.54 GiB, 05:17:26Z -> 0.66 GiB

## The sampler gaps -- the stall, measured

Both loops sleep 1 s. Every gap longer than 2 s is the scheduler failing to run
a `cat /proc/meminfo` or an `nvidia-smi` line. This is the livelock, seen from
inside it.

### rank1-mem.csv (8 gaps > 2 s)

| from | to | gap |
|---|---|---|
| 05:17:26Z | 05:32:38Z | **15 m 12 s** |
| 05:32:38Z | 05:36:50Z | **4 m 12 s** |
| 05:16:49Z | 05:17:26Z | **37 s** |
| 05:03:08Z | 05:03:10Z | **2 s** |
| 05:06:40Z | 05:06:42Z | **2 s** |
| 05:10:06Z | 05:10:08Z | **2 s** |
| 05:13:26Z | 05:13:28Z | **2 s** |
| 05:15:40Z | 05:15:42Z | **2 s** |

### rank1-gpu.csv (48 gaps > 2 s)

| from | to | gap |
|---|---|---|
| 05:26:09Z | 05:27:32Z | **1 m 22 s** |
| 05:30:02Z | 05:31:24Z | **1 m 21 s** |
| 05:23:15Z | 05:24:21Z | **1 m 06 s** |
| 05:19:42Z | 05:20:42Z | **1 m 00 s** |
| 05:20:42Z | 05:21:42Z | **60 s** |
| 05:24:21Z | 05:25:20Z | **59 s** |
| 05:28:22Z | 05:29:20Z | **58 s** |
| 05:22:20Z | 05:23:15Z | **55 s** |
| 05:18:05Z | 05:18:58Z | **53 s** |
| 05:27:32Z | 05:28:22Z | **50 s** |
| 05:25:20Z | 05:26:09Z | **50 s** |
| 05:31:24Z | 05:32:10Z | **46 s** |
| 05:18:58Z | 05:19:42Z | **44 s** |
| 05:29:20Z | 05:30:02Z | **43 s** |
| 05:21:42Z | 05:22:20Z | **38 s** |

Largest mem-sampler gap: **15 m 12 s**, 05:17:26Z -> 05:32:38Z.
Largest GPU-sampler gap: **1 m 22 s**, 05:26:09Z -> 05:27:32Z.

Sampler survival: the mem loop produced 869 of the 2072 seconds between 05:02:19Z
and its last line at 05:36:50Z (41.9 %). The GPU loop produced 919 of 2417 (38.0 %) to 05:42:35Z.

## GPU power and clocks, for the record

- Peak `power.draw`: **54.37 W** at 05:14:19Z (util 96 %, sm 2496 MHz, 62 C).
- Last sample 05:42:35Z: 12.69 W, util 0 %, sm 2411 MHz, 50 C.
- Peak `utilization.gpu`: 96 % at 05:14:09Z.
- After the last log line the GPU sits at idle power for 26 minutes: the box was
  not computing, it was thrashing reclaim.

