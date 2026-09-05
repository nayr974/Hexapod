# Task 03 preconditions: raw record

Box: `gx10-1` (DGX OS / Ubuntu 24.04.4 LTS arm64, NVIDIA GB10).
Date: 2026-09-04. All timestamps are the box's clock, which is UTC
(`date -Is` and `date -u -Is` agree).

Everything below was done in the order it appears. Raw files, each the verbatim
capture of the commands quoted in it:

| file | what |
|---|---|
| `bench/03/logs/versions.txt` | kernel, driver, CUDA, python, torch, vLLM |
| `bench/03/logs/box-before.txt` | step 1, box state BEFORE |
| `bench/03/logs/tier-a-dryrun-step7.txt` | the `DRY_RUN=1` command line, taken before the running server was touched |
| `bench/03/logs/tier-a-restart.txt` | step 2, the Tier A kill/relaunch with timings |
| `bench/03/logs/vllm-a-step7.log` | the new Tier A server log |
| `bench/03/logs/tier-b-check.txt` | step 2, the Tier B restart-or-not decision |
| `bench/03/logs/warmup.txt` | step 3, both warm-ups, `/health`, `free -h`, the two 8-token completions |
| `bench/03/logs/tokenize-check.txt` | step 4, `/tokenize` |
| `bench/03/logs/box-after.txt` | step 5, box state AFTER |

## 0. Versions

`bench/03/logs/versions.txt`, captured 2026-09-04T22:58:50+00:00.

```
$ uname -r                                            6.17.0-1032-nvidia
$ nvidia-smi --query-gpu=driver_version,name,compute_cap --format=csv,noheader
                                                      580.173.02, NVIDIA GB10, 12.1
$ /usr/local/cuda/bin/nvcc --version | tail -2        release 13.0, V13.0.88
$ /home/ryan/venvs/vllm/bin/python -V                 Python 3.12.14
$ .../python -c 'import torch;print(torch.__version__)'   2.13.0+cu130
$ .../python -c 'import vllm;print(vllm.__version__)'     0.28.0
$ lsb_release -ds                                     Ubuntu 24.04.4 LTS
```

`vllm serve`'s own `system_fingerprint` on the two live servers, from the
completions in step 3: Tier A `vllm-0.28.0-8ae357cc`, Tier B `vllm-0.28.0-5352e545`.

Models, both revision-pinned and unchanged from task 02:

- Tier A `unsloth/Qwen3.8-27B-NVFP4` @ `57926baca9a82b4d6906b43f2750d55315f5b10f`
- Tier B `Qwen/Qwen3.5-4B` @ `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`

## 1. Box state BEFORE

`bench/03/logs/box-before.txt`, captured 2026-09-04T22:58:37+00:00, with the
old Tier A (PID 1175190, STEP=8/DFlash2) and Tier B (PID 1176880) both up.

```
$ uptime
 22:58:37 up 17:27,  3 users,  load average: 0.19, 1.98, 3.52

$ ps aux --sort=-%cpu | head -5     # %CPU here is a LIFETIME AVERAGE, not instantaneous
USER         PID %CPU %MEM    VSZ   RSS TTY      STAT START   TIME COMMAND
ryan       42271  333  0.5 8018740 709820 ?      Ssl  05:33 3482:38 /usr/bin/gnome-shell
ryan       42621  9.6  0.1 17031228 170176 ?     Ssl  05:33 101:15 /usr/libexec/gnome-remote-desktop-daemon --handover
ryan     1175411  7.0  2.6 94965988 3398192 ?    Sl   21:56    4:23 VLLM::EngineCore
ryan       43558  5.9  0.3 11930856 396840 ?     Sl   05:33   62:34 /snap/firefox/.../firefox ...

$ top -bn1 | head -15               # instantaneous
top - 22:58:38 up 17:27,  3 users,  load average: 0.19, 1.98, 3.52
Tasks: 501 total,   1 running, 500 sleeping,   0 stopped,   0 zombie
%Cpu(s):  0.5 us,  1.4 sy,  0.0 ni, 97.7 id,  0.5 wa,  0.0 hi,  0.0 si,  0.0 st
MiB Mem : 124545.9 total,   7285.2 free,  98314.2 used,  20235.9 buff/cache
MiB Swap:  16384.0 total,  14942.9 free,   1441.1 used.  26231.7 avail Mem
    PID USER      PR  NI    VIRT    RES    SHR S  %CPU  %MEM     TIME+ COMMAND
1175411 ryan      20   0   90.6g   3.2g 641912 S   9.1   2.7   4:23.28 VLLM::E+
      1 root      20   0   23696  12256   7704 S   0.0   0.0   0:05.48 systemd
      ... every other row 0.0 %CPU; gnome-shell is not in the top 15 at all

$ top -bn2 -d 1 -p 42271 | tail -6  # gnome-shell alone, 2nd sample = real instantaneous
    PID USER      PR  NI    VIRT    RES    SHR S  %CPU  %MEM     TIME+ COMMAND
  42271 ryan      20   0 8018740 709892 146432 S   0.0   0.6     58,02 gnome-s+

$ top -bn2 -d 1 -p 42271,42621,1175190,1175411,1176880,1177096 | tail -10
    PID USER      PR  NI    VIRT    RES    SHR S  %CPU  %MEM     TIME+ COMMAND
1175411 ryan      20   0   90.6g   3.2g 641912 S   3.0   2.7   4:23.54 VLLM::E+   # Tier A engine
1177096 ryan      20   0   47.7g   2.8g 634304 S   2.0   2.3   2:53.31 VLLM::E+   # Tier B engine
  42271 ryan      20   0 8018740 709892 146432 S   0.0   0.6     58,02 gnome-s+
  42621 ryan      20   0   16.2g 170176 124512 S   0.0   0.1 101:15.87 gnome-r+
1175190 ryan      20   0   23.1g   3.4g 325096 S   0.0   2.8   0:34.00 vllm       # Tier A API
1176880 ryan      20   0   23.1g   3.3g 325252 S   0.0   2.7   0:30.74 vllm       # Tier B API

$ loginctl list-sessions
SESSION  UID USER SEAT  TTY  STATE  IDLE SINCE
      2 1000 ryan -     -    active no   -
      6 1000 ryan -     -    active no   -
     c2  126 gdm  seat0 tty1 active yes  17h ago
3 sessions listed.

$ free -h
               total        used        free      shared  buff/cache   available
Mem:           121Gi        96Gi       7.1Gi       357Mi        19Gi        25Gi
Swap:           15Gi       1.4Gi        14Gi

$ nvidia-smi
NVIDIA-SMI 580.173.02   Driver 580.173.02   CUDA 13.0
GPU 0 NVIDIA GB10  On  |  41C  P0  9W  |  Memory-Usage: Not Supported  |  0% util
Processes:
  40974      G  /usr/lib/xorg/Xorg                       163MiB
  41064      G  /usr/bin/gnome-shell                      18MiB
  42621    C+G  gnome-remote-desktop-daemon              449MiB
1175411      C  VLLM::EngineCore                       60509MiB   # Tier A, gmu 0.50
1177096      C  VLLM::EngineCore                       19676MiB   # Tier B, gmu 0.20
```

### The gnome-shell verdict

**gnome-shell (PID 42271) is idle. It is NOT above 100 % instantaneous CPU.**

The 333 % in `ps aux` is the trap the brief's own note warns about: `ps` reports
`TIME/ELAPSED`, a lifetime average over the whole 17 h 25 m the process has
lived, so it is still carrying the contamination task 02 measured and will keep
carrying it until the process is restarted. The instantaneous figure is the one
that matters, and by two independent instruments it is zero:

- `top -bn2 -d 1 -p 42271` (the second sample, which is a real 1 s delta): **0.0 %**.
- `top -bn1 | head -15`: gnome-shell does not appear in the top 15 processes by
  CPU at all; the only non-zero row is Tier A's engine at 9.1 %, and the whole
  box is 97.7 % idle.

**The load average has dropped.** It was 4–6 through task 02 Part D. Now:
1 min **0.19**, 5 min 1.98, 15 min 3.52 — the classic shape of a load that has
just gone away, with the 15-minute figure still remembering task 02's own
benchmark runs and the DFlash2 restarts.

Two `ryan` sessions are still listed by `loginctl` (2 and 6, both seatless, i.e.
remote/`gnome-remote-desktop`), and Xorg, gnome-shell and
`gnome-remote-desktop-daemon` are all still resident and still hold 163/18/449
MiB of GPU memory. So the desktop *processes* were not torn down by the logout;
what stopped is the *work* they were doing. That is exactly Ryan's report, and
no desktop session was started by this session to check it.

## 2. Restarting Tier A on STEP=7

### 2a. The command, checked before anything was killed

`bench/03/logs/tier-a-dryrun-step7.txt`, 2026-09-04T22:59:25+00:00:

```
$ export PATH=/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH
$ DRY_RUN=1 GPU_MEM_UTIL=0.50 STEP=7 LOG=/dev/null bench/01/vllm/serve.sh
COMMAND: /home/ryan/venvs/vllm/bin/vllm serve unsloth/Qwen3.8-27B-NVFP4
  --host 127.0.0.1 --port 8000 --served-model-name tier-a
  --revision 57926baca9a82b4d6906b43f2750d55315f5b10f --tensor-parallel-size 1
  --enable-prompt-tokens-details --gpu-memory-utilization 0.50
  --reasoning-parser qwen3 --max-model-len 65536 --max-num-seqs 8
  --enable-prefix-caching --scheduling-policy priority
  --speculative-config {"method":"mtp","num_speculative_tokens":3}
  --kv-cache-dtype fp8 --enable-auto-tool-choice --tool-call-parser qwen3_coder
  --limit-mm-per-prompt {"image":4}
```

`--speculative-config` is MTP n=3, which is what STEP=7 means and what every
task 02 Part D number was taken on. `SPEC_CONFIG` was not set, so step 4
substituted `SPEC_CONFIG_DEFAULT` unchanged; STEP=8's DFlash2 swap did not fire.

### 2b. Kill, by PID only

`bench/03/logs/tier-a-restart.txt`:

```
-- before kill: 2026-09-04T22:59:31+00:00 --
$ ps -o pid,lstart,etime -p 1175190
1175190 Fri Sep  4 21:56:21 2026    01:03:10
$ ss -ltnp | grep ':8000'
LISTEN 0 2048 127.0.0.1:8000 0.0.0.0:* users:(("vllm",pid=1175190,fd=43))

$ kill 1175190          # SIGTERM, by PID. No pkill, no pattern, no sudo.
kill issued at 2026-09-04T22:59:31+00:00

PID 1175190 gone      at 2026-09-04T22:59:37+00:00
port 8000 free        at 2026-09-04T22:59:37+00:00
$ ss -ltn | grep ':8000'      (no listener)
$ pgrep -a -f 'bin/vllm serve'
1176880 ... vllm serve Qwen/Qwen3.5-4B --port 8004 ...     # Tier B untouched, as intended
```

The wait loops report `+0 s` because `t0` was taken in a later shell invocation,
at 22:59:37, by which time the process had already exited. The honest bound is
**SIGTERM at 22:59:31, process gone and `:8000` free by 22:59:37, so ≤ 6 s.**
Shutdown was clean: SIGTERM only, no SIGKILL was needed.

```
-- free -h with Tier A down, Tier B still up: 2026-09-04T22:59:45+00:00 --
               total        used        free      shared  buff/cache   available
Mem:           121Gi        30Gi        72Gi       254Mi        19Gi        91Gi
Swap:           15Gi       1.4Gi        14Gi
$ nvidia-smi --query-compute-apps=pid,used_memory --format=csv
pid, used_gpu_memory [MiB]
42621, 449 MiB
1177096, 19676 MiB          # only Tier B's engine left on the GPU
```

Available memory went 25 GiB → 91 GiB and the 60,509 MiB Tier A held on the GPU
was fully released, so nothing leaked across the restart.

### 2c. Launch

```
-- launch: 2026-09-04T22:59:52+00:00   (T0 for time-to-ready) --
$ export PATH=/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH
$ GPU_MEM_UTIL=0.50 STEP=7 DETACH=1 LOG=bench/03/logs/vllm-a-step7.log bench/01/vllm/serve.sh
detached: pgid 1224364 -> bench/03/logs/vllm-a-step7.log
```

The exact command line the server is running, read back from the kernel rather
than from the script (`tr '\0' ' ' < /proc/1224364/cmdline`):

```
/home/ryan/venvs/vllm/bin/python /home/ryan/venvs/vllm/bin/vllm serve unsloth/Qwen3.8-27B-NVFP4
  --host 127.0.0.1 --port 8000 --served-model-name tier-a
  --revision 57926baca9a82b4d6906b43f2750d55315f5b10f --tensor-parallel-size 1
  --enable-prompt-tokens-details --gpu-memory-utilization 0.50 --reasoning-parser qwen3
  --max-model-len 65536 --max-num-seqs 8 --enable-prefix-caching --scheduling-policy priority
  --speculative-config {"method":"mtp","num_speculative_tokens":3} --kv-cache-dtype fp8
  --enable-auto-tool-choice --tool-call-parser qwen3_coder --limit-mm-per-prompt {"image":4}
```

Byte-for-byte the dry run's command. Server banner in the log:

```
task 01 part D  step 7  runtime=native
when     : 2026-09-04T22:59:52+00:00
host     : gx10-1  kernel 6.17.0-1032-nvidia
driver   : 580.173.02, NVIDIA GB10, 12.1
model    : unsloth/Qwen3.8-27B-NVFP4 @ 57926baca9a82b4d6906b43f2750d55315f5b10f
endpoint : http://127.0.0.1:8000   served-model-name: tier-a
```

### 2d. Ready

`/health` was polled every 2 s from T0.

```
READY at 2026-09-04T23:03:35+00:00  http=200   time_to_ready = 223 s
$ ss -ltnp | grep ':8000'
LISTEN 0 2048 127.0.0.1:8000 0.0.0.0:* users:(("vllm",pid=1224364,fd=43))
```

**223 s**, against the 228 s task 02 Part E measured for an MTP start on this
box — the same number.

From `bench/03/logs/vllm-a-step7.log`:

```
(APIServer  pid=1224364)        <- the new PID; this is what the results file records
(EngineCore pid=1224552)
line  92: gpu_worker.py:578   Available KV cache memory: 32.84 GiB
line  95: kv_cache_utils.py:1869  GPU KV cache size: 739,620 tokens,
                                  Maximum concurrency for 65,536 tokens per request: 11.29x
line  88/94: kv_cache_utils.py:1227 WARNING Add 3 padding layers, may waste at most
                                  6.25% KV cache memory
line 108: gpu_worker.py:804   Free memory on device (88.42/121.63 GiB) on startup. Desired GPU
          memory utilization is (0.5, 60.81 GiB). Actual usage is 25.38 GiB for consumed memory
          (weights + non-torch), 2.59 GiB for peak activation, and 0.26 GiB for CUDAGraph memory.
          ... Current kv cache memory in use is 32.84 GiB.
line 111: core.py:347   init engine (profile, create kv cache, warmup model) took 20.85 s
                        (compilation: 8.76 s)
line 154: Application startup complete.
```

The `max_num_scheduled_tokens` warning that Part C of the brief targets is
present again, twice (lines 37 and 66):

```
WARNING vllm.py:1862  max_num_scheduled_tokens is set to 2048 based on the speculative decoding
  settings. This may lead to suboptimal performance. Consider increasing max_num_batched_tokens
  to accommodate the additional draft token slots, or decrease num_speculative_tokens.
```

Errors, tracebacks, CRITICALs or OOMs in the whole startup log: **0**.

### 2e. Tier B: no restart needed

`bench/03/logs/tier-b-check.txt`, 2026-09-04T23:04:04+00:00. The brief says
Tier B is restarted only if `/health` fails or its log shows errors. Both were
checked:

```
$ curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8004/health      200
$ grep -ciE 'error|traceback|critical|out of memory|exception|failed' \
      bench/02/logs/vllm-b-restored.log                                    0
$ wc -l < bench/02/logs/vllm-b-restored.log                                144
```

(`bench/02/logs/vllm-b-restored.log` is Tier B's live log: it is fd 1 and fd 2
of PID 1176880.) Its tail is ordinary `/health` 200s and idle
`Avg prompt throughput: 0.0 tokens/s` logger lines. Its own startup facts,
unchanged since 22:02:58:

```
GPU KV cache size: 263,868 tokens, Maximum concurrency for 16,384 tokens per request: 16.11x
Free memory on device (47.46/121.63 GiB) on startup. Desired GPU memory utilization is
  (0.2, 24.33 GiB). ... Current kv cache memory in use is 9.86 GiB.
init engine (profile, create kv cache, warmup model) took 66.97 s (compilation: 18.48 s)
```

**Verdict: no restart.** Tier B keeps PID **1176880** (EngineCore 1177096),
`bench/02/vllm-b/serve.sh` **STEP=7** at `--gpu-memory-utilization 0.20`,
started Fri Sep 4 22:00:35 2026. `bench/03/logs/vllm-b.log` was therefore never
created, and the sequential-start question does not arise: only one server was
started in this step, and it was Tier A.

Tier B's command line, read back from `/proc/1176880/cmdline`:

```
/home/ryan/venvs/vllm/bin/python /home/ryan/venvs/vllm/bin/vllm serve Qwen/Qwen3.5-4B
  --host 127.0.0.1 --port 8004 --served-model-name tier-b
  --revision 851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a --tensor-parallel-size 1
  --enable-prompt-tokens-details --gpu-memory-utilization 0.20 --reasoning-parser qwen3
  --max-model-len 16384 --max-num-seqs 8 --enable-prefix-caching --scheduling-policy priority
  --limit-mm-per-prompt {"image":4} --enable-auto-tool-choice --tool-call-parser qwen3_coder
```

## 3. Warm-up

`bench/03/logs/warmup.txt`. Tier A first, then Tier B, both with
`bench/01/warmup.py`, which sends the 16k interactive-shaped prompt, a small
prompt and an image prompt using loadgen's own builders.

```
$ VLLM_BASE=http://127.0.0.1:8000 SERVED=tier-a /home/ryan/venvs/vllm/bin/python bench/01/warmup.py
warmup interactive16k status=200   9.54s prompt_tokens=15353 completion_tokens=32
warmup small          status=200   0.51s prompt_tokens=18    completion_tokens=8
warmup scene_image    status=200   1.48s prompt_tokens=1041  completion_tokens=24
exit=0  wall=12 s   23:04:09 -> 23:04:21

$ VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b /home/ryan/venvs/vllm/bin/python bench/01/warmup.py
warmup interactive16k status=200   1.86s prompt_tokens=15353 completion_tokens=26
warmup small          status=200   0.44s prompt_tokens=18    completion_tokens=8
warmup scene_image    status=200   1.24s prompt_tokens=1041  completion_tokens=24
exit=0  wall=4 s    23:04:25 -> 23:04:29
```

All six requests 200, both exit 0. The 9.54 s on Tier A's first request is the
cold JIT spike the warm-up exists to absorb; it is not a measurement.

```
-- post-warm-up checks  2026-09-04T23:04:39+00:00 --
$ curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/health     200
$ curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8004/health     200
$ free -h
               total        used        free      shared  buff/cache   available
Mem:           121Gi        93Gi       1.4Gi       350Mi        27Gi        27Gi
Swap:           15Gi       1.5Gi        14Gi
```

### One 8-token completion on each, with its `usage`

Tier A:

```
$ curl -s http://127.0.0.1:8000/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model":"tier-a","messages":[{"role":"user","content":"Say hello in one short sentence."}],
       "max_tokens":8,"temperature":0,"chat_template_kwargs":{"enable_thinking":false}}'
```

```json
{ "id": "chatcmpl-...", "model": "tier-a",
  "choices": [{"message": {"role":"assistant","content":"Hello!","reasoning":null},
               "finish_reason":"stop"}],
  "system_fingerprint": "vllm-0.28.0-8ae357cc",
  "usage": {"prompt_tokens": 19, "total_tokens": 22, "completion_tokens": 3,
            "prompt_tokens_details": {"cached_tokens": 0, "created_cache_tokens": 0,
                                      "multimodal_tokens": null},
            "completion_tokens_details": {"reasoning_tokens": 0}} }
```

Tier B, identical request with `"model":"tier-b"` against `:8004`:

```json
{ "id": "chatcmpl-935876ff2c78fa49", "model": "tier-b",
  "choices": [{"message": {"role":"assistant","content":"Hello!","reasoning":null},
               "finish_reason":"stop"}],
  "system_fingerprint": "vllm-0.28.0-5352e545",
  "usage": {"prompt_tokens": 19, "total_tokens": 22, "completion_tokens": 3,
            "prompt_tokens_details": {"cached_tokens": 0, "created_cache_tokens": 0,
                                      "multimodal_tokens": null},
            "completion_tokens_details": {"reasoning_tokens": 0}} }
```

Both were `max_tokens: 8` requests; both models finished the sentence in 3
tokens and stopped, so `finish_reason` is `stop`, not `length`.
`prompt_tokens_details` is populated rather than `null`, which is the
`--enable-prompt-tokens-details` flag doing its job — the field the load
generator's `uncached_tokens` column depends on.

## 4. `/tokenize` on Tier A

`bench/03/logs/tokenize-check.txt`, 2026-09-04T23:04:55+00:00. Part A's
`--align-prefix` needs this endpoint to report the prefix's token count.

**The prompt form works; it was not rejected.** No fallback was needed, but the
messages form was tested as well and also works.

```
$ curl -s -w '\n<< HTTP %{http_code}\n' http://127.0.0.1:8000/tokenize \
    -H "Content-Type: application/json" -d '{"model":"tier-a","prompt":"hello world"}'
{"count":2,"max_model_len":65536,"tokens":[14556,1814],"token_strs":null}
<< HTTP 200
```

```
$ ... -d '{"model":"tier-a","messages":[{"role":"user","content":"hello world"}]}'
{"count":54,"max_model_len":65536,"tokens":[248045,8678,198,24342,286,4879,369,716,310,830,
 11553,13,5044,1683,15060,1472,279,3274,11,9307,1328,30800,11,2814,47675,25605,11,321,60445,
 55404,11,27224,11,321,30246,303,279,1534,4087,13,248046,198,248045,846,198,14556,1814,248046,
 198,248045,74455,198,248068,198],"token_strs":null}
<< HTTP 200
```

Two further variants, both 200:

```
$ ... -d '{"model":"tier-a","prompt":"hello world","add_special_tokens":false}'
{"count":2,"max_model_len":65536,"tokens":[14556,1814],"token_strs":null}

$ ... -d '{"model":"tier-a","prompt":"hello world","return_token_strs":true}'
{"count":2,"max_model_len":65536,"tokens":[14556,1814],"token_strs":["hello","Ġworld"]}
```

And Tier B answers the same schema on `:8004`:

```
$ ... http://127.0.0.1:8004/tokenize -d '{"model":"tier-b","prompt":"hello world"}'
{"count":2,"max_model_len":16384,"tokens":[14556,1814],"token_strs":null}
```

Notes that matter to `--align-prefix`:

- The response field to read is **`count`**. `tokens` is the id list and
  `token_strs` is `null` unless `return_token_strs: true` is asked for.
- `add_special_tokens` makes no difference on this tokenizer for the prompt
  form (2 tokens either way — Qwen3 adds no BOS), so the prompt form's `count`
  is the raw token count of the string.
- The two forms count different things. The prompt form counts the string. The
  messages form applies the chat template, which on Tier A prepends a 40-token
  default system block and the role/turn markers — hence 54 for the same two
  words. **Whichever form the load generator uses to build the real request is
  the form it must use to count**, or the alignment will be off by the template.

## 5. Box state AFTER

`bench/03/logs/box-after.txt`, captured 2026-09-04T23:05:03+00:00, with the new
Tier A (PID 1224364, STEP=7) and the unchanged Tier B (PID 1176880) both up and
both warm.

```
$ uptime
 23:05:03 up 17:34,  3 users,  load average: 0.62, 1.16, 2.61

$ ps aux --sort=-%cpu | head -5     # again: LIFETIME AVERAGE
ryan       42271  331  0.5 8018740 704876 ?  Ssl  05:33 3482:38 /usr/bin/gnome-shell
ryan     1224552 70.0  2.4 91292884 3065848 ? Sl  23:00    3:27 VLLM::EngineCore
ryan       42621  9.6  0.1 17031228 168700 ?  Ssl  05:33 101:16 gnome-remote-desktop-daemon
ryan     1224364  8.8  2.8 24262548 3577776 ? Ssl 22:59    0:27 .../vllm serve unsloth/Qwen3.8-27B-NVFP4 ...

$ top -bn1 | head -15               # instantaneous
%Cpu(s):  0.9 us,  0.9 sy,  0.0 ni, 98.2 id,  0.0 wa,  0.0 hi,  0.0 si,  0.0 st
MiB Mem : 124545.9 total,   1440.2 free,  95908.1 used,  28522.2 buff/cache
MiB Swap:  16384.0 total,  14811.1 free,   1572.9 used.  28637.8 avail Mem
1224552 ryan  20 0  87.1g 2.9g 658932 S   9.1  2.4  3:27.69 VLLM::E+
1225849 ryan  20 0  25424 5184   3096 R   9.1  0.0  0:00.01 top
      ... every other row 0.0 %CPU

$ top -bn2 -d 1 -p 42271 | tail -6  # gnome-shell alone
  42271 ryan  20 0 8018740 704956 145672 S   1.0  0.6  58,02 gnome-s+

$ loginctl list-sessions            # unchanged: 2, 6 (ryan, seatless), c2 (gdm, idle 17h)
3 sessions listed.

$ free -h
               total        used        free      shared  buff/cache   available
Mem:           121Gi        93Gi       1.4Gi       350Mi        27Gi        27Gi
Swap:           15Gi       1.5Gi        14Gi

$ nvidia-smi
GPU 0 NVIDIA GB10  On  |  43C  P0  10W  |  0% util
Processes:
  40974      G  /usr/lib/xorg/Xorg                       163MiB
  41064      G  /usr/bin/gnome-shell                      18MiB
  42621    C+G  gnome-remote-desktop-daemon              449MiB
1177096      C  VLLM::EngineCore                       19676MiB   # Tier B, unchanged
1224552      C  VLLM::EngineCore                       58548MiB   # Tier A, new
```

Before → after, the four things worth comparing:

| | before (22:58:37) | after (23:05:03) |
|---|---|---|
| load average (1/5/15) | 0.19 / 1.98 / 3.52 | 0.62 / 1.16 / 2.61 |
| CPU idle, instantaneous | 97.7 % | 98.2 % |
| gnome-shell instantaneous | 0.0 % | 1.0 % |
| MemAvailable | 25 GiB | 27 GiB |
| Tier A GPU memory | 60,509 MiB (DFlash2) | 58,548 MiB (MTP n=3) |
| Tier B GPU memory | 19,676 MiB | 19,676 MiB |

The 1-minute load rose 0.19 → 0.62 only because a 27 B model was being loaded
and warmed inside that minute; the 5- and 15-minute figures both fell. The box
is idle at both ends. **gnome-shell is 0.0 % before and 1.0 % after — far below
100 %, so the absolute numbers in this task are not contaminated the way task
02's were.** Tier A's GPU footprint is 1,961 MiB smaller on MTP n=3 than it was
on DFlash2, which is the 3.6 GB draft head not being resident.

## Rules observed

- No `sudo` anywhere.
- The system Python was never used: every Python invocation is an explicit
  `/home/ryan/venvs/vllm/bin/python`.
- Exactly one process was killed, `kill 1175190`, by PID. No `pkill`, no
  pattern match, no signal to any other process. Tier B, gnome-shell and every
  other user process were untouched.
- `export PATH=/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH` was set in the
  shell before each `serve.sh` invocation.
- No desktop session was started.
- `bench/03/loadgen.py` and `bench/03/compare_runs.py` were not created, read or
  touched; another session owns them. This step created only
  `bench/03/logs/`.
- Nothing was committed.
