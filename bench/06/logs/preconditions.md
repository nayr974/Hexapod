# Task 06 preconditions: raw record

Box: `gx10-1` (DGX OS / Ubuntu 24.04.4 LTS arm64, NVIDIA GB10, sm_121).
Date: 2026-09-05. Timestamps are the box's clock, which is UTC.

Captured in one pass at **2026-09-05T21:53:48+00:00**. Verbatim capture of every
command and its output: **`bench/06/logs/preconditions-raw.txt`**. Nothing needed
`sudo`. **No process was signalled, started or stopped by this capture**: both
vLLM tiers were left exactly as task 05 finished them, and neither was
restarted for this task. The system Python was never used.

## 0. Versions

```
$ uname -r                        6.17.0-1032-nvidia
$ lsb_release -ds                 Ubuntu 24.04.4 LTS
$ nvidia-smi --query-gpu=driver_version,name,compute_cap --format=csv,noheader
                                  580.173.02, NVIDIA GB10, 12.1
$ nvidia-smi                      NVIDIA-SMI 580.173.02, Driver 580.173.02, CUDA Version 13.0
```

Engine versions for Part A are task 05's, unchanged: `vllm-omni 0.28.0` +
`vllm 0.28.0` + `torch 2.13.0+cu130` in `/home/ryan/venvs/vllm-omni`, serving
`fishaudio/s2-pro` @ `1de9996b6be38b745688de084d87a5633f714e4e`.

## 1. Box state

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

`MemFree` is recorded separately from `MemAvailable` because task 04 established
that **CUDA's free figure on GB10 follows `MemFree`, not `MemAvailable`**, and
task 05 found that the number which decides whether vLLM-Omni's stage 1 can
create its CUDA context is `MemFree` at the instant it forks
(`bench/05/engines/fish_omni/BUILD.md` §6).

**Not a quiet box.** A second agent is building a Docker image on this node
(`docker build … faster-qwen3-tts-dgx-spark:local`, PID 486244 at capture) —
CPU and network, no GPU and no CUDA context. It is visible in the process list
in the raw capture. Swap is 12 GiB used of 15 GiB, carried forward from task 05.

## 2. GPU

```
$ nvidia-smi
GPU 0  NVIDIA GB10  On | 0000000F:01:00.0 Off | N/A
N/A  40C  P0  9W / N/A | Memory-Usage: Not Supported | 0% util | Default

Processes:
    40974      G   /usr/lib/xorg/Xorg                        163MiB
    41064      G   /usr/bin/gnome-shell                       18MiB
    42621    C+G   .../gnome-remote-desktop-daemon            449MiB
  1177096      C   VLLM::EngineCore                        19678MiB   (Tier B)
  4087293      C   VLLM::EngineCore                        51741MiB   (Tier A engine core)
```

The GB10's aggregate `Memory-Usage` column reads **`Not Supported`**; only the
per-process figures are reported, so **per-engine GPU memory in this task is
measured per process from `nvidia-smi --query-compute-apps` and as a `free -h` /
`/proc/meminfo` delta**, exactly as task 05 did.

19 678 + 51 741 = **71 419 MiB = 69.7 GiB** committed to the two tiers before
any TTS engine starts. (Task 05's preconditions recorded 75.8 GiB with Tier A at
0.50; Tier A has been at 0.45 since 17:48:31 that day.)

## 3. The two servers

```
$ ss -ltnp | grep -E '8000|8004'
LISTEN 0 2048 127.0.0.1:8004 0.0.0.0:*  users:(("vllm",pid=1176880,fd=43))
LISTEN 0 2048 127.0.0.1:8000 0.0.0.0:*  users:(("vllm",pid=4086353,fd=43))

$ curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/health   200
$ curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8004/health   200

$ ps -o pid,lstart,etime,rss -p 4086353,1176880
    PID                  STARTED     ELAPSED     RSS
1176880 Fri Sep  4 22:00:35 2026    23:53:12   57868 kB   (Tier B)
4086353 Sat Sep  5 17:48:44 2026    04:05:03  148088 kB   (Tier A)
```

| tier | port | PID | `/health` | up since | uptime at capture | `--gpu-memory-utilization` | `--speculative-config` |
|---|---|---|---|---|---|---|---|
| A | 8000 | **4086353** | **200** | 2026-09-05 17:48:44 | 4 h 05 m | **0.45** | **absent** (`grep -c` → 0) |
| B | 8004 | **1176880** | **200** | 2026-09-04 22:00:35 | 23 h 53 m | **0.20** | absent (`grep -c` → 0) |

These are the PIDs the brief names, and they are the processes task 05 left
running. Neither was restarted, signalled or otherwise touched in task 06.

### `/proc/4086353/cmdline` (Tier A), verbatim

```
/home/ryan/venvs/vllm/bin/python /home/ryan/venvs/vllm/bin/vllm serve unsloth/Qwen3.8-27B-NVFP4 \
 --host 127.0.0.1 --port 8000 --served-model-name tier-a \
 --revision 57926baca9a82b4d6906b43f2750d55315f5b10f --tensor-parallel-size 1 \
 --enable-prompt-tokens-details --gpu-memory-utilization 0.45 --reasoning-parser qwen3 \
 --max-model-len 65536 --max-num-seqs 8 --enable-prefix-caching --scheduling-policy priority \
 --kv-cache-dtype fp8 --enable-auto-tool-choice --tool-call-parser qwen3_coder \
 --limit-mm-per-prompt {"image":4}

$ tr '\0' '\n' < /proc/4086353/cmdline | grep -c 'speculative-config'
0
```

**Confirmed: no `--speculative-config` on Tier A, and
`--gpu-memory-utilization 0.45`**, as the brief requires.

### `/proc/1176880/cmdline` (Tier B), verbatim

```
/home/ryan/venvs/vllm/bin/python /home/ryan/venvs/vllm/bin/vllm serve Qwen/Qwen3.5-4B \
 --host 127.0.0.1 --port 8004 --served-model-name tier-b \
 --revision 851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a --tensor-parallel-size 1 \
 --enable-prompt-tokens-details --gpu-memory-utilization 0.20 --reasoning-parser qwen3 \
 --max-model-len 16384 --max-num-seqs 8 --enable-prefix-caching --scheduling-policy priority \
 --limit-mm-per-prompt {"image":4} --enable-auto-tool-choice --tool-call-parser qwen3_coder

$ tr '\0' '\n' < /proc/1176880/cmdline | grep -c 'speculative-config'
0
```

`--gpu-memory-utilization 0.20`, as task 05 left it. **Tier B was never touched.**

## 4. No TTS engine running

```
$ ss -ltnp | grep -E '801[0-3]'          (no output)

port 8010: 000  no listener
port 8011: 000  no listener
port 8012: 000  no listener
port 8013: 000  no listener
```

`000` is curl's "could not connect". Nothing was listening on **8010, 8011, 8012
or 8013** at the start of this task, and `nvidia-smi` shows no third CUDA context
(§2). The only other engine-shaped activity on the box is the other agent's
`docker build`, which holds no GPU memory.

## 5. Tier A's memory fraction

**Tier A stays at `--gpu-memory-utilization 0.45`.** It was lowered from 0.50 by
the task 05 Fish build agent at 17:48:31 that day, under task 05's authorised
fallback, and left there; task 06's brief says the tiers stay "as task 05 left
them", so nothing was changed. Part A's engine fitted beside it without any
further change.

## 6. The levers this task used, and when

Task 05's page-cache lever was used **once**, before the Part A serve, and is
recorded with its before/after in `bench/06/logs/fish-fp16-start.txt`:

```
2026-09-05T21:55:09  python3 bench/06/engines/fish_fp16/drop_pagecache.py
  fadvise DONTNEED on 25 files, 66.3 GiB of file
  MemFree  16.0 -> 30.6 GiB
  Cached   29.5 -> 14.9 GiB
```

`drop_pagecache.py` is a byte-for-byte copy of
`bench/05/engines/fish_omni/drop_pagecache.py` (`posix_fadvise(POSIX_FADV_DONTNEED)`
on the HF hub blobs; no `sudo`, nothing deleted). It was run because `MemFree`
had fallen to **16.0 GiB** by launch time — task 05's successful Fish start had
**40.5 GiB** of `MemFree` at its banner and task 05 recorded stage-1 CUDA-context
OOMs at 3.2 and 8.5 GiB. `keep_memfree.sh` (the repeating reaper) was **not**
used; one pass was enough. Task 04's context rule needed nothing further: no
`cudaSetDevice` / `CUDA_ERROR_OUT_OF_MEMORY` failure occurred in this task, so
there is nothing to quote.

**One engine at a time.** Only one TTS engine was ever resident: Fish on `:8010`,
started 21:55:23 and stopped by PID at 22:05:30 (`bench/06/logs/fish-fp16-stop.txt`).
`MemFree` before that start: **30.6 GiB** (16.0 GiB before the page-cache drop).
