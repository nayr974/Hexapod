# Task 04 preconditions: raw record

Box: `gx10-1` (DGX OS / Ubuntu 24.04.4 LTS arm64, NVIDIA GB10).
Date: 2026-09-05. All timestamps are the box's clock, which is UTC
(`date -Is` and `date -u -Is` agree).

Everything below was done in the order it appears, between 05:53:51 and
05:58:40 UTC. Nothing needed `sudo`; the system Python was never used; the
only process signalled was the old Tier A's, by PID (`kill 2076966`). Tier B
(PID 1176880) was not touched and did not need to be.

Raw files, each the verbatim capture of the commands quoted in it:

| file | what |
|---|---|
| `bench/04/logs/versions.txt` | step 0, kernel, driver, CUDA, python, torch, vLLM |
| `bench/04/logs/box-before.txt` | step 1, box state BEFORE |
| `bench/04/logs/tier-a-dryrun-step7-nospec.txt` | step 2, the `DRY_RUN=1` command line, taken before the running server was touched |
| `bench/04/logs/restart_tier_a.sh` | step 3, the restart driver (one-line derivation of `bench/03/restart_tier_a.sh`, see below) |
| `bench/04/logs/tier-a-restart-step7-nospec.txt` | step 3, the Tier A kill/relaunch with timings |
| `bench/04/logs/vllm-a-step7-nospec.log` | step 3, the new Tier A server log |
| `bench/04/logs/warmup.txt` | step 4, both warm-ups and `/health` on both sides of them |
| `bench/04/logs/completions.txt` | step 5, the two 8-token completions with `usage` |
| `bench/04/logs/box-after.txt` | step 6, box state AFTER |

## 0. Versions

`bench/04/logs/versions.txt`, captured 2026-09-05T05:53:51+00:00. Unchanged
from task 03.

```
$ uname -r                                              6.17.0-1032-nvidia
$ lsb_release -ds                                       Ubuntu 24.04.4 LTS
$ nvidia-smi --query-gpu=driver_version,name,compute_cap --format=csv,noheader
                                                        580.173.02, NVIDIA GB10, 12.1
$ /usr/local/cuda/bin/nvcc --version | tail -2          release 13.0, V13.0.88
$ /home/ryan/venvs/vllm/bin/python -V                   Python 3.12.14
$ .../python -c 'import torch;print(torch.__version__)' 2.13.0+cu130
$ .../python -c 'import vllm;print(vllm.__version__)'   0.28.0
$ which python          (after the PATH export below)   /home/ryan/venvs/vllm/bin/python
```

Every command in this record ran from a shell with

```
export PATH=/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH
```

so `python` is the venv's, and `ninja`/`nvcc` resolve for the FlashInfer JIT.

`vllm serve`'s own `system_fingerprint`, from the step-5 completions:
Tier A `vllm-0.28.0-91639efa` (new process), Tier B `vllm-0.28.0-5352e545`
(unchanged, same process as task 03).

Models, both revision-pinned and unchanged from tasks 02 and 03:

- Tier A `unsloth/Qwen3.8-27B-NVFP4` @ `57926baca9a82b4d6906b43f2750d55315f5b10f`
- Tier B `Qwen/Qwen3.5-4B` @ `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`

## 1. Box state BEFORE

`bench/04/logs/box-before.txt`, captured 2026-09-05T05:54:03+00:00, with the
old Tier A (PID 2076966, `STEP=7`, MTP `n=3`, `--gpu-memory-utilization 0.50`,
started 03:50:05, up 2 h 04 m) and Tier B (PID 1176880, 0.20, started
2026-09-04 22:00:35, up 7 h 53 m) both serving.

```
$ uptime
 05:54:03 up 1 day, 23 min,  3 users,  load average: 0.15, 0.17, 0.17

$ top -bn1 | head -12
top - 05:54:03 up 1 day, 23 min,  3 users,  load average: 0.15, 0.17, 0.17
Tasks: 505 total,   1 running, 504 sleeping,   0 stopped,   0 zombie
%Cpu(s):  2.3 us,  1.8 sy,  0.0 ni, 94.9 id,  0.9 wa,  0.0 hi,  0.0 si,  0.0 st
MiB Mem : 124545.9 total,   6757.3 free,  95029.5 used,  24041.2 buff/cache
MiB Swap:  16384.0 total,  13994.9 free,   2389.1 used.  29516.4 avail Mem
    PID USER      PR  NI    VIRT    RES    SHR S  %CPU  %MEM     TIME+ COMMAND
  45105 ryan      20   0 6088036 575016  75912 S   9.1   0.5  47:07.96 claude
2077193 ryan      20   0   87.0g   2.9g 658072 S   9.1   2.4   7:15.83 VLLM::E+   # old Tier A engine
2167511 ryan      20   0   25424   5124   3032 R   9.1   0.0   0:00.01 top
      1 root      20   0   23696  12284   7716 S   0.0   0.0   0:06.36 systemd
      2 root      20   0       0      0      0 S   0.0   0.0   0:00.28 kthreadd
  ... the box is otherwise idle; %CPU 9.1 is one tick of a 1-shot top sample

$ free -h
               total        used        free      shared  buff/cache   available
Mem:           121Gi        92Gi       6.6Gi       353Mi        23Gi        28Gi
Swap:           15Gi       2.3Gi        13Gi

$ nvidia-smi     (full capture in the file)
NVIDIA-SMI 580.173.02   Driver 580.173.02   CUDA 13.0   GB10, 38C, P0, 9W, 0% util
Processes:  40974 Xorg 163MiB | 41064 gnome-shell 18MiB | 42621 gnome-remote-desktop 449MiB
            1177096 VLLM::EngineCore 19678MiB   (Tier B)
            2077193 VLLM::EngineCore 58480MiB   (old Tier A)

$ ss -ltnp | grep -E '8000|8004'
LISTEN 127.0.0.1:8004  users:(("vllm",pid=1176880,fd=43))
LISTEN 127.0.0.1:8000  users:(("vllm",pid=2076966,fd=43))

$ curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/health   200
$ curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8004/health   200
```

The old Tier A's `/proc/2076966/cmdline` carried
`--speculative-config {"method":"mtp","num_speculative_tokens":3}`; that is the
flag this task removes.

## 2. The dry run, before anything was killed

`bench/04/logs/tier-a-dryrun-step7-nospec.txt`, 05:54:10.

```
$ NO_SPEC=1 GPU_MEM_UTIL=0.50 STEP=7 DRY_RUN=1 LOG=/dev/null bash bench/01/vllm/serve.sh
COMMAND: /home/ryan/venvs/vllm/bin/vllm serve unsloth/Qwen3.8-27B-NVFP4 --host 127.0.0.1 \
  --port 8000 --served-model-name tier-a \
  --revision 57926baca9a82b4d6906b43f2750d55315f5b10f --tensor-parallel-size 1 \
  --enable-prompt-tokens-details --gpu-memory-utilization 0.50 --reasoning-parser qwen3 \
  --max-model-len 65536 --max-num-seqs 8 --enable-prefix-caching \
  --scheduling-policy priority --kv-cache-dtype fp8 --enable-auto-tool-choice \
  --tool-call-parser qwen3_coder --limit-mm-per-prompt '{"image":4}'

$ grep -c 'speculative-config' bench/04/logs/tier-a-dryrun-step7-nospec.txt
0
```

`NO_SPEC=1` drops step 4's `--speculative-config` entirely (serve.sh, the
`NO_SPEC` block); every other step-7 flag is unchanged from tasks 01–03.

## 3. The restart

`bench/03/restart_tier_a.sh` does exactly what this precondition needs — kill by
PID only, wait for the process to leave the table and for `:8000` to be free,
`free -h` on both sides of the gap, detached launch of `bench/01/vllm/serve.sh`,
1 Hz `/health` poll, then the new PID, the KV-pool lines, the
`max_num_scheduled_tokens` check and Tier B's `/health` before and after — but
it hardcodes its transcript to `bench/03/logs/`, which task 04 must not write
to. It was therefore reused as a one-line derivation, and the derivation itself
is the record:

```
$ sed 's|bench/03/logs/tier-a-restart-|bench/04/logs/tier-a-restart-|' \
      bench/03/restart_tier_a.sh > bench/04/logs/restart_tier_a.sh
$ diff bench/03/restart_tier_a.sh bench/04/logs/restart_tier_a.sh
16c16
< # bench/03/logs/tier-a-restart-<LABEL>.txt.  Tier B's /health is checked before
---
> # bench/04/logs/tier-a-restart-<LABEL>.txt.  Tier B's /health is checked before
22c22
< OUT="$R/bench/03/logs/tier-a-restart-$LABEL.txt"
---
> OUT="$R/bench/04/logs/tier-a-restart-$LABEL.txt"
```

The output path is the only functional difference. Task 03's script and logs
were not modified.

```
$ export PATH=/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH
$ export GPU_MEM_UTIL=0.50 STEP=7
$ bash bench/04/logs/restart_tier_a.sh 2076966 step7-nospec \
       bench/04/logs/vllm-a-step7-nospec.log NO_SPEC=1
```

which is the launch the brief asks for:

```
NO_SPEC=1 GPU_MEM_UTIL=0.50 STEP=7 DETACH=1 \
  LOG=bench/04/logs/vllm-a-step7-nospec.log bench/01/vllm/serve.sh
```

Full transcript: `bench/04/logs/tier-a-restart-step7-nospec.txt`. Timeline:

| when (UTC) | t+ | event |
|---|---|---|
| 05:54:28 | — | Tier B `/health` **200** before the kill |
| 05:54:28 | 0 s | `kill 2076966` |
| 05:54:30 | 2 s | PID 2076966 gone |
| 05:54:30 | 2 s | `:8000` free (only `:8004`/Tier B still listening) |
| 05:54:30 | — | detached launch, pgid 2167803 |
| 05:57:12 | 162 s | model loading took 21.34 GiB and 133.86 s |
| 05:57:22 | 172 s | AOT compile cache hit; `torch.compile took 8.61 s in total` |
| 05:57:25 | 175 s | KV pool sized (below) |
| 05:57:32 | 182 s | CUDA graph capture finished in 2 s, 0.19 GiB |
| 05:57:33 | 183 s | `init engine (profile, create kv cache, warmup model) took 21.21 s` |
| 05:57:51 | **201 s** | `/health` **200**; Tier B `/health` **200** |

`free -h` across the gap:

```
before kill   121Gi total   92Gi used   6.5Gi free   23Gi buff/cache   28Gi available
after kill    121Gi total   29Gi used    69Gi free   23Gi buff/cache   92Gi available
after ready   121Gi total   89Gi used   3.2Gi free   30Gi buff/cache   32Gi available
```

### New Tier A

```
NEW_TIER_A_PID=2167803          (API server; engine core is PID 2168105)
TIME_TO_READY_S=201             launched 2026-09-05T05:54:30+00:00, /health 200 at 05:57:51
started Sat Sep  5 05:54:30 2026
```

`/proc/2167803/cmdline`, verbatim:

```
/home/ryan/venvs/vllm/bin/python /home/ryan/venvs/vllm/bin/vllm serve unsloth/Qwen3.8-27B-NVFP4 \
 --host 127.0.0.1 --port 8000 --served-model-name tier-a \
 --revision 57926baca9a82b4d6906b43f2750d55315f5b10f --tensor-parallel-size 1 \
 --enable-prompt-tokens-details --gpu-memory-utilization 0.50 --reasoning-parser qwen3 \
 --max-model-len 65536 --max-num-seqs 8 --enable-prefix-caching --scheduling-policy priority \
 --kv-cache-dtype fp8 --enable-auto-tool-choice --tool-call-parser qwen3_coder \
 --limit-mm-per-prompt {"image":4}
```

Both checks the brief asks for:

```
$ tr '\0' '\n' < /proc/2167803/cmdline | grep -c 'speculative-config'
0                          # no --speculative-config on the running process

$ grep -c 'max_num_scheduled_tokens is set to 2048' bench/04/logs/vllm-a-step7-nospec.log
0                          # and no max_num_scheduled_tokens line of any kind in the log
```

The 2048 clamp line that every speculative run in tasks 01–02 logged is gone,
as expected: it was emitted by the speculative config, and there is no
speculative config. `--max-num-batched-tokens` was **not** passed (task 03 r7
measured it worse on this workload).

### KV pool

From `bench/04/logs/vllm-a-step7-nospec.log`:

```
[gpu_worker.py:578]     Available KV cache memory: 33.37 GiB
[kv_cache_utils.py:1869] GPU KV cache size: 951,637 tokens,
                         Maximum concurrency for 65,536 tokens per request: 14.52x
[gpu_worker.py:804]     Free memory on device (89.31/121.63 GiB) on startup. Desired GPU
                        memory utilization is (0.5, 60.81 GiB). Actual usage is 25.16 GiB for
                        consumed memory (weights + non-torch), 2.29 GiB for peak activation,
                        and 0.19 GiB for CUDAGraph memory. ... Current kv cache memory in use
                        is 33.37 GiB.
```

| | this run | task 03 r8 (same configuration) |
|---|---|---|
| KV pool | **33.37 GiB** | 33.14 GiB |
| KV pool | **951,637 tokens** | 944,810 tokens |
| max concurrency @ 65,536 tok | **14.52x** | 14.42x |
| time to ready | **201 s** | — |

Within 0.7 % of task 03 r8 on every line; on a unified-memory part the pool is
sized against whatever the box holds at profile time, so small drift between
runs of an identical command is expected. `grep -inE 'error|traceback|out of
memory|cuda error'` over the server log returned nothing.

## 4. Warm-up, both tiers

`bench/04/logs/warmup.txt`, 05:58:06–05:58:23. `/health` was 200 on both tiers
before and after.

```
$ python bench/01/warmup.py                                       # Tier A, defaults
warmup interactive16k status=200   9.80s prompt_tokens=15352 completion_tokens=32
warmup small          status=200   0.74s prompt_tokens=18    completion_tokens=8
warmup scene_image    status=200   2.84s prompt_tokens=1041  completion_tokens=24
exit=0

$ VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b python bench/01/warmup.py   # Tier B
warmup interactive16k status=200   2.17s prompt_tokens=15352 completion_tokens=32
warmup small          status=200   0.41s prompt_tokens=18    completion_tokens=8
warmup scene_image    status=200   1.26s prompt_tokens=1041  completion_tokens=24
exit=0
```

Tier B was already warm from task 03 and stayed up throughout; its warm-up is
recorded for completeness, not because it needed one.

## 5. One 8-token completion per tier, with `usage`

`bench/04/logs/completions.txt`, 05:58:31. Same body on both, `max_tokens: 8`,
`temperature: 0.0`, `enable_thinking: false`.

| tier | port | model | content | `usage` | `system_fingerprint` | wall |
|---|---|---|---|---|---|---|
| A | 8000 | `tier-a` | `Hello!` | prompt 19, completion 3, total 22, `cached_tokens` 0 | `vllm-0.28.0-91639efa` | 0.304 s |
| B | 8004 | `tier-b` | `Hello!` | prompt 19, completion 3, total 22, `cached_tokens` 0 | `vllm-0.28.0-5352e545` | 0.244 s |

Both stopped on `finish_reason: "stop"` at 3 tokens, below the 8-token cap.

## 6. Box state AFTER

`bench/04/logs/box-after.txt`, captured 2026-09-05T05:58:40+00:00, with the new
Tier A (PID 2167803) and the untouched Tier B (PID 1176880) both warmed and
healthy.

```
$ uptime
 05:58:40 up 1 day, 27 min,  3 users,  load average: 1.04, 0.94, 0.52

$ top -bn1 | head -12
Tasks: 501 total,   1 running, 500 sleeping,   0 stopped,   0 zombie
%Cpu(s):  0.0 us,  0.5 sy,  0.0 ni, 99.5 id,  0.0 wa,  0.0 hi,  0.0 si,  0.0 st
MiB Mem : 124545.9 total,   2075.8 free,  92003.8 used,  31753.8 buff/cache
MiB Swap:  16384.0 total,  11890.8 free,   4493.2 used.  32542.1 avail Mem
    1177096 VLLM::EngineCore  1.5g RES  16:26.39   (Tier B engine)
    ... the box is otherwise idle

$ free -h
               total        used        free      shared  buff/cache   available
Mem:           121Gi        89Gi       2.0Gi       313Mi        31Gi        31Gi
Swap:           15Gi       4.4Gi        11Gi

$ nvidia-smi     (full capture in the file)
GB10, 44C, P0, 10W, 0% util
Processes:  40974 Xorg 163MiB | 41064 gnome-shell 18MiB | 42621 gnome-remote-desktop 449MiB
            1177096 VLLM::EngineCore 19678MiB   (Tier B)
            2168105 VLLM::EngineCore 57865MiB   (new Tier A engine core)

$ ss -ltnp | grep -E '8000|8004'
LISTEN 127.0.0.1:8004  users:(("vllm",pid=1176880,fd=43))
LISTEN 127.0.0.1:8000  users:(("vllm",pid=2167803,fd=43))

$ curl /health  ->  8000: 200   8004: 200
```

### What the STT engines get

**About 31 GiB of host memory is available with both engines up and warm**
(`free -h`: 121 GiB total, 89 GiB used, 31 GiB available; `top` agrees at
32,542 MiB = 31.8 GiB avail Mem). That is the budget every task 04 candidate
has to fit into, and it is close to the ~27 GiB task 03 Part D recorded under
the DFlash2/MTP Tier A — the no-speculator engine gives a few GiB back.

Two things to carry forward:

- **Swap grew from 2.3 GiB to 4.4 GiB** across the restart (and free RAM is
  down to 2.0 GiB, with 31 GiB in buff/cache). The 31 GiB "available" figure
  therefore includes reclaimable page cache, not 31 GiB of idle RAM. An engine
  that allocates aggressively will push more into swap before it hits an
  allocation failure; record swap in `free -h` alongside every load
  measurement.
- Tier A's engine core holds 57,865 MiB and Tier B's 19,678 MiB by
  `nvidia-smi`, i.e. 77,543 MiB = 75.7 GiB of the 121.63 GiB unified pool is already
  committed to the two vLLM processes before any STT engine starts.

## 7. `deploy/tier-a-vllm.service`

Updated in this step, still a **draft** — `systemctl` was not run against it,
this session has no sudo, and installing it would take `:8000` from the server
the rest of task 04 measures against. Changes:

- `ExecStart` is now `bench/01/vllm/serve.sh` with `NO_SPEC=1 GPU_MEM_UTIL=0.50
  STEP=7`, i.e. the command line the dry run in section 2 printed and the
  running PID 2167803 carries: `--speculative-config` is gone, everything else
  is unchanged.
- The `SPECULATIVE DECODING: DFlash2` header block, which described an
  `ExecStart` that no longer exists, is marked superseded and kept only as the
  history of how the decision was reached.
- A header note cites `REWRITE-PLAN.md` decision 16 and `docs/tasks/04-stt-bakeoff.md`
  as the reason, and the KV-pool comment near `OOMScoreAdjust` is updated to
  this run's 33.37 GiB / 951,637 tokens / 14.52x.
