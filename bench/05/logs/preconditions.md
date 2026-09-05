# Task 05 preconditions: raw record

Box: `gx10-1` (DGX OS / Ubuntu 24.04.4 LTS arm64, NVIDIA GB10, sm_121).
Date: 2026-09-05. Timestamps are the box's clock, which is UTC.

Captured in one pass at **2026-09-05T17:27:33+00:00 → 17:27:34+00:00**. Verbatim
capture of every command and its output: **`bench/05/logs/preconditions-raw.txt`**.
Nothing needed `sudo`. No process was signalled, started or stopped: both vLLM
servers were left exactly as task 04 finished them, and neither tier was
restarted for this task. The system Python was never used.

## 0. Versions

```
$ uname -r                                              6.17.0-1032-nvidia
$ lsb_release -ds                                       Ubuntu 24.04.4 LTS
$ nvidia-smi                                            NVIDIA-SMI 580.173.02, Driver 580.173.02,
                                                        CUDA Version 13.0, NVIDIA GB10
$ /usr/local/cuda/bin/nvcc --version | tail -2          release 13.0, V13.0.88
$ which uv; uv --version                                /home/ryan/.local/bin/uv
                                                        uv 0.12.9 (aarch64-unknown-linux-gnu)
$ which espeak-ng                                       (no output — NOT on PATH)
$ which espeak                                          (no output — NOT on PATH)
```

`espeak-ng` is **not installed on this box** and installing it would need `sudo`.
It was not needed: see `bench/05/engines/kokoro/BUILD.md` §3.

## 1. Box state

```
$ uptime
 17:27:33 up 1 day, 11:56,  4 users,  load average: 0.08, 0.17, 0.17

$ top -bn1 | head -12
top - 17:27:33 up 1 day, 11:56,  4 users,  load average: 0.08, 0.17, 0.17
Tasks: 505 total,   2 running, 503 sleeping,   0 stopped,   0 zombie
%Cpu(s):  0.9 us,  0.9 sy,  0.0 ni, 98.3 id,  0.0 wa,  0.0 hi,  0.0 si,  0.0 st
MiB Mem : 124545.9 total,  19890.3 free,  85172.3 used,  20706.7 buff/cache
MiB Swap:  16384.0 total,   4977.6 free,  11406.4 used.  39373.6 avail Mem
    PID USER      PR  NI    VIRT    RES    SHR S  %CPU  %MEM     TIME+ COMMAND
  45105 ryan      20   0 6088036 670116  72336 S  72.7   0.5  82:01.66 claude
  44596 ryan      20   0 2837364 201544  77868 S   9.1   0.2  51:03.47 Isolate+
      1 root      20   0   23696  12224   7524 S   0.0   0.0   0:07.93 systemd
      2 root      20   0       0      0      0 S   0.0   0.0   0:00.41 kthreadd
      3 root      20   0       0      0      0 S   0.0   0.0   0:00.00 pool_wo+
   ... the box is otherwise idle; neither vLLM engine appears in the top 5 by
   %CPU because both were idle at the sample.

$ free -h
               total        used        free      shared  buff/cache   available
Mem:           121Gi        83Gi        19Gi       296Mi        20Gi        38Gi
Swap:           15Gi        11Gi       4.9Gi

$ grep -E 'MemFree|MemAvailable|Cached|SwapFree' /proc/meminfo
MemFree:        20378464 kB      (19.4 GiB)
MemAvailable:   40329628 kB      (38.5 GiB)
Cached:         20365728 kB      (19.4 GiB)
SwapCached:        81144 kB
SwapFree:        5097056 kB      (4.9 GiB of 15 GiB)
```

`MemFree` is recorded separately from `MemAvailable` because task 04 established
that **CUDA's free figure tracks `MemFree`, not `MemAvailable`** — page cache is
not reclaimed on CUDA's behalf (`bench/04/engines/onnx/BUILD.md` §1). 19.4 GiB
`MemFree` at the start of this task is the number that matters for a third CUDA
context, and it was enough.

Carried forward from task 04, and worse: **swap is 11.1 GiB used of 16 GiB**
(task 04 ended at 4.4 GiB). The box has been up 1 day 11:56 with both engines
resident the whole time.

## 2. GPU

```
$ nvidia-smi
Sat Sep  5 17:27:34 2026
NVIDIA-SMI 580.173.02   Driver Version: 580.173.02   CUDA Version: 13.0
GPU 0  NVIDIA GB10  On | 0000000F:01:00.0 Off | N/A
N/A  38C  P0  9W / N/A | Memory-Usage: Not Supported | 0% util | Default

Processes:
    40974      G   /usr/lib/xorg/Xorg                        163MiB
    41064      G   /usr/bin/gnome-shell                       18MiB
    42621    C+G   .../gnome-remote-desktop-daemon            449MiB
  1177096      C   VLLM::EngineCore                        19678MiB   (Tier B)
  2168105      C   VLLM::EngineCore                        57935MiB   (Tier A engine core)
```

The GB10's aggregate `Memory-Usage` column reads **`Not Supported`** on this
part; only the per-process figures are reported. 19,678 + 57,935 = **77,613 MiB
= 75.8 GiB** of the 121.63 GiB unified pool is committed to the two vLLM
processes before any TTS engine starts — the same 75.7 GiB task 04 recorded.
**Per-engine GPU memory in this task is therefore measured as a `free -h` /
`/proc/meminfo` delta, not from `nvidia-smi`.**

## 3. The two servers

```
$ ss -ltnp | grep -E '8000|8004'
LISTEN 0 2048 127.0.0.1:8004 0.0.0.0:*  users:(("vllm",pid=1176880,fd=43))
LISTEN 0 2048 127.0.0.1:8000 0.0.0.0:*  users:(("vllm",pid=2167803,fd=43))

$ curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/health   200
$ curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8004/health   200

$ ps -o pid,lstart,etime -p 2167803,1176880
    PID                  STARTED     ELAPSED   RSS
1176880 Fri Sep  4 22:00:35 2026    19:26:57   237404 kB   (Tier B)
2167803 Sat Sep  5 05:54:30 2026    11:33:03   304972 kB   (Tier A)
```

| tier | port | PID | `/health` | up since | uptime at capture | started by |
|---|---|---|---|---|---|---|
| A | 8000 | **2167803** | **200** | 2026-09-05 05:54:30 | 11 h 33 m | task 04 step 3, the no-speculator restart |
| B | 8004 | **1176880** | **200** | 2026-09-04 22:00:35 | 19 h 27 m | task 03, untouched since |

Both are the same processes task 04 left running. Neither was restarted.

### `/proc/2167803/cmdline` (Tier A), verbatim

```
/home/ryan/venvs/vllm/bin/python /home/ryan/venvs/vllm/bin/vllm serve unsloth/Qwen3.8-27B-NVFP4 \
 --host 127.0.0.1 --port 8000 --served-model-name tier-a \
 --revision 57926baca9a82b4d6906b43f2750d55315f5b10f --tensor-parallel-size 1 \
 --enable-prompt-tokens-details --gpu-memory-utilization 0.50 --reasoning-parser qwen3 \
 --max-model-len 65536 --max-num-seqs 8 --enable-prefix-caching --scheduling-policy priority \
 --kv-cache-dtype fp8 --enable-auto-tool-choice --tool-call-parser qwen3_coder \
 --limit-mm-per-prompt {"image":4}

$ tr '\0' '\n' < /proc/2167803/cmdline | grep -c 'speculative-config'
0
```

**Confirmed: no `--speculative-config` on Tier A**, and
`--gpu-memory-utilization 0.50`, exactly as the brief requires.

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

`--gpu-memory-utilization 0.20`, as task 04 left it.

## 4. Tier A's memory fraction

**Tier A stays at `--gpu-memory-utilization 0.50`.** The brief allows lowering it
to 0.45 only if an engine cannot fit; nothing in this record required that, and
Kokoro did not (§5). If a later engine in this task cannot fit, the engine that
asked, the memory it asked for and the `MemFree` at the time go here, 0.45 is
tried once, and both are recorded.

## 5. The Kokoro engine against these preconditions

Kokoro was the first engine measured. Against the layout above:

- The CUDA primary context was created on a one-node graph **before** the
  325 MB Kokoro graph was loaded, per task 04's finding
  (`bench/04/engines/onnx/BUILD.md` §1, `bench/04/engines/nemo/BUILD.md` §3).
  It succeeded in 0.36 s at `MemFree` ≈ 31.2 GiB.
- **No `cudaSetDevice` / `CUDA_ERROR_OUT_OF_MEMORY` failure occurred** in any
  run of this task's Kokoro work. Had one occurred it would be quoted verbatim
  here with `free -h` and `MemFree` beside it; there is nothing to quote.
- Kokoro's whole process footprint is ~3.0 GiB of a 38 GiB `MemAvailable`
  budget, so Tier A's 0.50 was never in question.

Full build record, with the one failure that did occur (a cuDNN `dlopen`, not a
memory one) quoted verbatim: `bench/05/engines/kokoro/BUILD.md`.
