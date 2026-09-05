# Task 03 results: the layout and prefix levers

Brief: `docs/tasks/03-layout-and-prefix-levers.md`.
Box: `gx10-1` (DGX OS / Ubuntu 24.04.4 LTS arm64, NVIDIA GB10).
Date: 2026-09-04.
Raw output, scripts and logs: `bench/03/`.

## Preconditions

Done 2026-09-04 22:58:37–23:05:05 UTC (the box's clock is UTC). Raw record with
every command, its output and its timestamp: **`bench/03/logs/preconditions.md`**,
which cites the eight verbatim capture files beside it — `versions.txt`,
`box-before.txt`, `tier-a-dryrun-step7.txt`, `tier-a-restart.txt`,
`vllm-a-step7.log`, `tier-b-check.txt`, `warmup.txt`, `tokenize-check.txt`,
`box-after.txt`. Nothing needed `sudo`; the system Python was never used; the
only process signalled was Tier A's, by PID.

### Versions

`bench/03/logs/versions.txt`, 22:58:50.

| | |
|---|---|
| OS / kernel | Ubuntu 24.04.4 LTS arm64 / `6.17.0-1032-nvidia` |
| driver / GPU / compute cap | `580.173.02` / NVIDIA GB10 / `12.1` |
| CUDA (nvcc) | release 13.0, V13.0.88 |
| venv Python | 3.12.14 (`/home/ryan/venvs/vllm`) |
| torch | `2.13.0+cu130` |
| vLLM | `0.28.0` (fingerprints `vllm-0.28.0-8ae357cc` on Tier A, `vllm-0.28.0-5352e545` on Tier B) |
| Tier A model | `unsloth/Qwen3.8-27B-NVFP4` @ `57926baca9a82b4d6906b43f2750d55315f5b10f` |
| Tier B model | `Qwen/Qwen3.5-4B` @ `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` |

### Box state before, and the `gnome-shell` question

`bench/03/logs/box-before.txt`, 22:58:37, both task-02 servers still up.

```
$ uptime
 22:58:37 up 17:27,  3 users,  load average: 0.19, 1.98, 3.52
$ free -h
               total        used        free      shared  buff/cache   available
Mem:           121Gi        96Gi       7.1Gi       357Mi        19Gi        25Gi
Swap:           15Gi       1.4Gi        14Gi
$ nvidia-smi   # GB10, 41C, P0, 9W, 0% util
  40974      G  /usr/lib/xorg/Xorg                       163MiB
  41064      G  /usr/bin/gnome-shell                      18MiB
  42621    C+G  gnome-remote-desktop-daemon              449MiB
1175411      C  VLLM::EngineCore                       60509MiB   # Tier A
1177096      C  VLLM::EngineCore                       19676MiB   # Tier B
$ loginctl list-sessions
      2 1000 ryan -     -    active no   -
      6 1000 ryan -     -    active no   -
     c2  126 gdm  seat0 tty1 active yes  17h ago
```

**`gnome-shell` (PID 42271) is idle. It is not above 100 percent instantaneous
CPU, and the load average has dropped.** Ryan's logout holds.

`ps aux --sort=-%cpu | head -5` still puts `gnome-shell` first at **333 %**, but
that number is a lifetime average over the 17 h 25 m the process has lived: it
is task 02's contamination, still being amortised, and it will keep showing
until the process restarts. The instantaneous figure is what this task needs,
and two instruments agree it is zero:

- `top -bn2 -d 1 -p 42271` (second sample, a real 1 s delta): **0.0 %**.
- `top -bn1 | head -15`: `gnome-shell` is not in the top fifteen processes by
  CPU at all — the only non-zero row is Tier A's engine at 9.1 %, and the box
  is **97.7 % idle**.

Load average is **0.19 / 1.98 / 3.52** (1/5/15 min) against the 4–6 that ran
through task 02 Part D — the shape of a load that has just gone away, the
15-minute figure still remembering task 02's own runs and restarts.

What the logout did *not* do is tear down the desktop processes: `loginctl`
still lists two seatless `ryan` sessions, and Xorg, `gnome-shell` and
`gnome-remote-desktop-daemon` remain resident holding 163 / 18 / 449 MiB of GPU
memory. The work stopped, the processes did not. No desktop session was started
by this session to verify anything.

### Tier A restarted on `STEP=7` (MTP n=3)

The command was checked with `DRY_RUN=1` before the running server was touched
(`bench/03/logs/tier-a-dryrun-step7.txt`, 22:59:25), confirming step 4 emits
`--speculative-config {"method":"mtp","num_speculative_tokens":3}` and that
`STEP=8`'s DFlash2 swap does not fire.

```
22:59:31  $ kill 1175190          # SIGTERM, by PID; no pkill, no pattern
22:59:37  PID gone, :8000 free    # <= 6 s; SIGTERM was enough, no SIGKILL
22:59:45  $ free -h  ->  available 25Gi -> 91Gi, and nvidia-smi shows only Tier B's
                          engine left on the GPU: the 60,509 MiB was fully released
22:59:52  $ export PATH=/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH
          $ GPU_MEM_UTIL=0.50 STEP=7 DETACH=1 LOG=bench/03/logs/vllm-a-step7.log \
              bench/01/vllm/serve.sh
          detached: pgid 1224364 -> bench/03/logs/vllm-a-step7.log
23:03:35  /health 200
```

*(The wait loops in `tier-a-restart.txt` print `+0 s` because their `t0` was
taken in a later shell invocation, at 22:59:37, after the process had already
gone. The honest bound is the one above: SIGTERM 22:59:31, gone by 22:59:37.)*

**Time to ready: 223 s**, against the 228 s task 02 Part E measured for an MTP
start on this box — the same number.

The exact command line, read back from the kernel (`tr '\0' ' ' <
/proc/1224364/cmdline`) rather than from the script, so it is what is actually
running:

```
/home/ryan/venvs/vllm/bin/python /home/ryan/venvs/vllm/bin/vllm serve unsloth/Qwen3.8-27B-NVFP4
  --host 127.0.0.1 --port 8000 --served-model-name tier-a
  --revision 57926baca9a82b4d6906b43f2750d55315f5b10f --tensor-parallel-size 1
  --enable-prompt-tokens-details --gpu-memory-utilization 0.50 --reasoning-parser qwen3
  --max-model-len 65536 --max-num-seqs 8 --enable-prefix-caching --scheduling-policy priority
  --speculative-config {"method":"mtp","num_speculative_tokens":3} --kv-cache-dtype fp8
  --enable-auto-tool-choice --tool-call-parser qwen3_coder --limit-mm-per-prompt {"image":4}
```

Byte for byte the dry run's line. From `bench/03/logs/vllm-a-step7.log`:

| | |
|---|---|
| **`(APIServer pid=1224364)`** | the new Tier A PID (EngineCore `1224552`) |
| Available KV cache memory | **32.84 GiB** |
| GPU KV cache size | **739,620 tokens** |
| Maximum concurrency | **11.29x** for 65,536 tokens per request |
| init engine (profile, kv cache, warmup) | 20.85 s (compilation 8.76 s) |
| free memory on device at startup | 88.42 / 121.63 GiB; desired 0.5 = 60.81 GiB; actual 25.38 GiB weights + non-torch, 2.59 GiB peak activation, 0.26 GiB CUDAGraph |
| errors / tracebacks / OOMs in the log | **0** |

Two warnings, both expected and both recorded because later parts use them:
`kv_cache_utils.py:1227` "Add 3 padding layers, may waste at most 6.25% KV cache
memory", and — twice, lines 37 and 66 — the one Part C exists to test:

```
WARNING vllm.py:1862  max_num_scheduled_tokens is set to 2048 based on the speculative
  decoding settings. This may lead to suboptimal performance. Consider increasing
  max_num_batched_tokens to accommodate the additional draft token slots, or decrease
  num_speculative_tokens.
```

Tier A now holds **58,548 MiB** of GPU memory, 1,961 MiB less than it did on
DFlash2 — the 3.6 GB draft head is no longer resident.

### Tier B: checked, healthy, not restarted

`bench/03/logs/tier-b-check.txt`, 23:04:04. The brief restarts Tier B only if
`/health` fails or its log shows errors. Both were checked and neither is true:

```
$ curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8004/health      200
$ grep -ciE 'error|traceback|critical|out of memory|exception|failed' \
      bench/02/logs/vllm-b-restored.log                                    0     (of 144 lines)
```

(`bench/02/logs/vllm-b-restored.log` is Tier B's *live* log — it is fd 1 and
fd 2 of PID 1176880.) Its tail is ordinary `/health` 200s and idle
`Avg prompt throughput: 0.0 tokens/s` logger lines.

**Two task 02 files grow during this task, and both grow by themselves.** They
show as modified in `git status` and that is expected, not damage:

- `bench/02/logs/vllm-b-restored.log`, **+2,382 lines, 0 removed.** Tier B was
  never restarted, so this file is still the open fd of the running process and
  every task 03 request Tier B served is appended to it. It is also the file
  each run's `server-log-watch.txt` greps by line range, so those ten records
  only verify against the grown file.
- `bench/02/logs/vllm-a-restored.log`, **+24 lines, 0 removed.** The task 02
  Tier A process wrote its own SIGTERM shutdown sequence into it when this task
  killed it at 22:59:31 (`launcher.py [shutdown]` through
  `Application shutdown complete`), which is the other half of the kill record
  in `bench/03/logs/tier-a-restart.txt`.

Neither was edited by hand; both diffs are pure appends written by vLLM. They
are committed as they stand rather than reverted, because reverting the Tier B
log would both discard the evidence the ten `server-log-watch.txt` files cite
and detach the running server from its own log file.

**Verdict: no restart.** Tier B keeps PID **1176880** (EngineCore `1177096`),
`bench/02/vllm-b/serve.sh` **STEP=7** at `--gpu-memory-utilization 0.20`,
started 22:00:35, GPU KV cache **263,868 tokens**, maximum concurrency
**16.11x** for 16,384 tokens per request, 9.86 GiB of KV cache in use, engine
init 66.97 s. `bench/03/logs/vllm-b.log` was therefore never created, and the
sequential-start rule did not come into play: exactly one server was started
here, and it was Tier A.

### Warm-up

`bench/03/logs/warmup.txt`. `bench/01/warmup.py` against each server in turn,
Tier A first, with the env overrides task 02 Part A added to it.

```
$ VLLM_BASE=http://127.0.0.1:8000 SERVED=tier-a /home/ryan/venvs/vllm/bin/python bench/01/warmup.py
warmup interactive16k status=200   9.54s prompt_tokens=15353 completion_tokens=32
warmup small          status=200   0.51s prompt_tokens=18    completion_tokens=8
warmup scene_image    status=200   1.48s prompt_tokens=1041  completion_tokens=24
exit=0   23:04:09 -> 23:04:21

$ VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b /home/ryan/venvs/vllm/bin/python bench/01/warmup.py
warmup interactive16k status=200   1.86s prompt_tokens=15353 completion_tokens=26
warmup small          status=200   0.44s prompt_tokens=18    completion_tokens=8
warmup scene_image    status=200   1.24s prompt_tokens=1041  completion_tokens=24
exit=0   23:04:25 -> 23:04:29
```

Six requests, six 200s, both exit 0. The 9.54 s on Tier A's first request is the
cold Triton/FlashInfer JIT spike the warm-up exists to absorb, not a
measurement.

```
23:04:39  /health   :8000 -> 200    :8004 -> 200
$ free -h
               total        used        free      shared  buff/cache   available
Mem:           121Gi        93Gi       1.4Gi       350Mi        27Gi        27Gi
Swap:           15Gi       1.5Gi        14Gi
```

One 8-token completion on each, both `finish_reason: "stop"` (both models
finished the sentence in 3 tokens rather than running to the cap), content
`"Hello!"`:

```
$ curl -s http://127.0.0.1:8000/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model":"tier-a","messages":[{"role":"user","content":"Say hello in one short sentence."}],
       "max_tokens":8,"temperature":0,"chat_template_kwargs":{"enable_thinking":false}}'
```

| | Tier A (`:8000`) | Tier B (`:8004`) |
|---|---|---|
| `usage.prompt_tokens` | 19 | 19 |
| `usage.completion_tokens` | 3 | 3 |
| `usage.total_tokens` | 22 | 22 |
| `prompt_tokens_details.cached_tokens` | 0 | 0 |
| `prompt_tokens_details.created_cache_tokens` | 0 | 0 |
| `completion_tokens_details.reasoning_tokens` | 0 | 0 |

`prompt_tokens_details` is populated rather than `null` on both, which is
`--enable-prompt-tokens-details` doing its job — that field is what Part A's new
`uncached_tokens` column is computed from.

### `/tokenize` on Tier A, for `--align-prefix`

`bench/03/logs/tokenize-check.txt`, 23:04:55. **The prompt form works and was
not rejected**, so no fallback was needed; the messages form was tested anyway
and also returns 200.

```
$ curl -s -w '\n<< HTTP %{http_code}\n' http://127.0.0.1:8000/tokenize \
    -H "Content-Type: application/json" -d '{"model":"tier-a","prompt":"hello world"}'
{"count":2,"max_model_len":65536,"tokens":[14556,1814],"token_strs":null}
<< HTTP 200

$ ... -d '{"model":"tier-a","messages":[{"role":"user","content":"hello world"}]}'
{"count":54,"max_model_len":65536,"tokens":[248045,8678,198,24342,286,4879,369,716,310,830,
 11553,13,5044,1683,15060,1472,279,3274,11,9307,1328,30800,11,2814,47675,25605,11,321,60445,
 55404,11,27224,11,321,30246,303,279,1534,4087,13,248046,198,248045,846,198,14556,1814,248046,
 198,248045,74455,198,248068,198],"token_strs":null}
<< HTTP 200

$ ... -d '{"model":"tier-a","prompt":"hello world","add_special_tokens":false}'
{"count":2,"max_model_len":65536,"tokens":[14556,1814],"token_strs":null}          << HTTP 200

$ ... -d '{"model":"tier-a","prompt":"hello world","return_token_strs":true}'
{"count":2,"max_model_len":65536,"tokens":[14556,1814],"token_strs":["hello","Ġworld"]}
                                                                                   << HTTP 200

$ ... http://127.0.0.1:8004/tokenize -d '{"model":"tier-b","prompt":"hello world"}'
{"count":2,"max_model_len":16384,"tokens":[14556,1814],"token_strs":null}          << HTTP 200
```

Three things `--align-prefix` has to respect, all measured above rather than
assumed:

1. The field to read is **`count`**. `tokens` is the id list; `token_strs` is
   `null` unless `return_token_strs: true` is passed.
2. `add_special_tokens` changes nothing on this tokenizer in the prompt form
   (2 tokens either way — Qwen3 adds no BOS), so the prompt form's `count` is
   the plain token count of the string.
3. **The two forms count different things.** The prompt form counts the string;
   the messages form applies the chat template, which prepends a default system
   block and the role/turn markers — 54 tokens for the same two words. Whichever
   form the load generator uses to *build* the request is the form it must use
   to *count*, or the padding will be off by the template.

### Box state after

`bench/03/logs/box-after.txt`, 23:05:03, new Tier A and unchanged Tier B both up
and both warm.

| | before, 22:58:37 | after, 23:05:03 |
|---|---|---|
| load average (1 / 5 / 15 min) | 0.19 / 1.98 / 3.52 | 0.62 / 1.16 / 2.61 |
| CPU idle, instantaneous (`top -bn1`) | 97.7 % | 98.2 % |
| `gnome-shell` instantaneous (`top -bn2 -p 42271`) | **0.0 %** | **1.0 %** |
| `gnome-shell` `ps` lifetime average (not instantaneous) | 333 % | 331 % |
| `free -h` available | 25 Gi | 27 Gi |
| Tier A GPU memory | 60,509 MiB (PID 1175411, DFlash2) | 58,548 MiB (PID 1224552, MTP n=3) |
| Tier B GPU memory | 19,676 MiB (PID 1177096) | 19,676 MiB (PID 1177096) |
| GPU temp / power / util | 41 C / 9 W / 0 % | 43 C / 10 W / 0 % |
| `loginctl` sessions | 2, 6 (ryan, seatless), c2 (gdm, idle 17h) | unchanged |

The 1-minute load rose 0.19 → 0.62 only because a 27 B model was loaded and
warmed inside that minute; the 5- and 15-minute figures both fell. The box is
idle at both ends, and `gnome-shell` is 0.0 % before and 1.0 % after — far below
the 100 percent the brief set as the contamination threshold. **The absolute
numbers in this task are therefore not contaminated the way task 02's were.**

### The state this task's runs start from

| | Tier A | Tier B |
|---|---|---|
| PID | **1224364** (EngineCore 1224552) | **1176880** (EngineCore 1177096) |
| endpoint / served name | `http://127.0.0.1:8000` / `tier-a` | `http://127.0.0.1:8004` / `tier-b` |
| launcher | `bench/01/vllm/serve.sh` **STEP=7** | `bench/02/vllm-b/serve.sh` **STEP=7** |
| speculator | MTP n=3 | none |
| `--gpu-memory-utilization` | 0.50 | 0.20 |
| `--max-model-len` / `--max-num-seqs` | 65536 / 8 | 16384 / 8 |
| KV pool | 739,620 tokens, 32.84 GiB, 11.29x | 263,868 tokens, 9.86 GiB, 16.11x |
| started | 22:59:52, ready 23:03:35 | 22:00:35 |
| log | `bench/03/logs/vllm-a-step7.log` | `bench/02/logs/vllm-b-restored.log` |
| `/health` | 200 | 200 |
| warm | yes, 23:04:21 | yes, 23:04:29 |

Task 02 left Tier A on `STEP=8` (DFlash2 n=7) as PID 1175190; that PID is stale
from 22:59:31 and DFlash2 is out of this task, exactly as the brief's
preconditions require, because every Part D number this task compares against
was taken on MTP n=3 and DFlash2's output quality is still unmeasured.


## Part A: load generator

Done 2026-09-04, 23:01–23:20 UTC, on the box but **against no server**: every
check below is either a `--dry-run` or the offline stub harness. Nothing in
this part contacted Tier A or Tier B, started or stopped anything, or wrote
under `bench/03/runs/`.

### The three files

| file | lines | what it is |
|---|---|---|
| `bench/03/loadgen.py` | 2,221 | copy of `bench/02/loadgen.py` (1,889) plus the seven Part A additions |
| `bench/03/compare_runs.py` | 467 | copy of `bench/02/compare_runs.py` (297) plus the four Part A columns |
| `bench/03/stub_check.py` | 355 | new: the offline check of the new runtime paths (stub `httpx`, no socket) |
| `bench/03/loadgen.diff` | 684 | `diff -u bench/02/loadgen.py bench/03/loadgen.py` — **+388 / −56**, 27 hunks |
| `bench/03/compare_runs.diff` | 282 | `diff -u bench/02/compare_runs.py bench/03/compare_runs.py` — **+187 / −17**, 9 hunks |

(The four line counts and the two `+/−` figures above are the **post-fix** ones,
i.e. they describe the files as committed, after Part D's two cosmetic fixes.
The fixes add +11 / −1 to `loadgen.diff` and +11 / −2 to `compare_runs.diff`;
both `.diff` files were regenerated and each reproduces `diff -u` against its
task 02 original exactly.)

The two diffs are **not reproduced inline** here — together they are ~970 lines,
which would double this file. The verbatim unified diffs are the two committed
`.diff` files; what follows in this Part is every change they contain, by
feature and by the function it lives in. As an index between the two, the hunk
map, each hunk labelled by its first changed line:

```
bench/03/loadgen.diff — 27 hunks
 @@ -1,7     +1,23    module docstring: task 02 Part D -> task 03 Part B
 @@ -83,8    +99,10   routing comment: interactive always Tier A
 @@ -95,15   +113,16  MAXTOK_AMBIENT / MAXTOK_SCENE become options
 @@ -499,6   +518,46  align_filler(): deterministic padding block
 @@ -661,11  +720,14  build_interactive_messages() takes the tail size
 @@ -992,36  +1054,85 build_routes() / parse_route_flags(), metrics_url
 @@ -1038,6  +1149,13 LoadGen.__init__ stores stream_plan(args)
 @@ -1055,15 +1173,17 build_request() reads the per-stream max_tokens
 @@ -1118,6  +1238,7  record gains "uncached_tokens": None
 @@ -1146,6  +1267,10 _finish_rec(): uncached = prompt - cached
 @@ -1273,6  +1398,105 LoadGen.align_prefix(): the /tokenize search
 @@ -1315,28 +1539,36 run(): align before t0, then set the prefix
 @@ -1410,6  +1642,8  summarise(): collect uncached per stream
 @@ -1428,6  +1662,7  per_stream gains uncached_tokens_p50
 @@ -1468,9  +1703,27 config: tier_b_model (Part D's fix) + route_flags
 @@ -1489,13 +1742,12 config.cadence_s from the options, not constants
 @@ -1573,7  +1825,8  prompt_size_table() takes the tail size
 @@ -1586,8  +1839,9  interactive rows use the requested tail
 @@ -1609,7  +1863,7  dry-run table caller
 @@ -1650,14 +1904,32 dry run prints periods, caps, tail, align note
 @@ -1670,7  +1942,8  dry run: tail estimate line
 @@ -1696,7  +1969,7  summary header string, task 02 -> task 03
 @@ -1715,6  +1988,14 summary.txt: periods / caps / tail / align lines
 @@ -1741,7  +2022,7  summary.txt per-stream header gains uncachedP50
 @@ -1750,7  +2031,8  summary.txt per-stream row gains uncachedP50
 @@ -1817,6  +2099,40 --route / --*-period / --*-max-tokens / --tail / --align
 @@ -1868,7  +2184,23 argument validation, exit 2 with a message

bench/03/compare_runs.diff — 9 hunks
 @@ -1,6    +1,22   module docstring and usage
 @@ -17,18  +33,19  usage example -> bench/03 paths
 @@ -95,9   +112,8  floor_records()
 @@ -105,14 +121,101 uncached_p50(), tier_b_in_flight() (union method), opts()
 @@ -126,9  +229,19 load(): snapshot-min30/29/9 (Part D's fix), _recs
 @@ -160,10 +273,17 row(): the option values, n/a on a task 02 summary
 @@ -189,6  +309,9  uncached tokens p50 into the per-metric table
 @@ -214,6  +337,47 WIDE: the one-row-per-run table definition
 @@ -283,6  +447,12 main(): print the one-row table in front of task 02's
```

`bench/03/README.md` has the option reference, the r0–r7 command lines and the
`compare_runs.py` usage. Task 01's and task 02's files are untouched: the two
scripts are copies, and `bench/02/gpu_sample.sh`, `bench/02/run_part_d.sh`,
`bench/02/contention_probe.py` and `bench/01/warmup.py` are reused as they are.

### What changed in `loadgen.py`

All seven additions, and nothing else. The removed lines are only the places
where a constant became an option, plus the summary header string.

| # | addition | where |
|---|---|---|
| 1 | `--route STREAM=TARGET`, repeatable, `a`/`b`, for `ambient`, `scene`, `floor`; `interactive=a` accepted and ignored, `interactive=b` refused, `…=b` without `--tier-b-base-url` refused. Default unchanged from task 02: all three to `b` when `--tier-b-base-url` is given, all four to `a` otherwise. | `parse_route_flags()`, `build_routes()` |
| 2 | `--ambient-period` / `--scene-period` / `--floor-period` (10 / 20 / 30 s). The interactive period stays 30 s and the floor offset stays **+2 s**; neither is an option. | `stream_plan()`, `LoadGen.run()` |
| 3 | `--ambient-max-tokens` / `--scene-max-tokens` (60 / 80). | `stream_plan()`, `LoadGen.build_request()` |
| 4 | `--interactive-tail-tokens N` (1500). `build_interactive_messages()` takes the tail size as a parameter, so the room / self / recall / user blocks keep their 0.36 / 0.20 / 0.40 / 0.06 shares and the whole tail scales proportionally. | `build_interactive_messages()`, `prompt_size_table()` |
| 5 | `--align-prefix N`: at startup, before `t0`, POST the stable prefix to Tier A's `/tokenize` and pad it with deterministic filler until `count % N == 0`. | `LoadGen.align_prefix()`, `align_filler()`, `set_interactive_prefix()` |
| 6 | `uncached_tokens` = `prompt_tokens` − `cached_tokens` on every record (null when the server reported neither), plus `uncached_tokens_p50` per stream in `summary.json` and a column in `summary.txt`. | `LoadGen._finish_rec()`, `summarise()` |
| 7 | every new option under `config` in `summary.json`: `route_flags`, `cadence_s` (the periods actually used, `floor_offset` kept), `max_tokens`, `interactive_tail_tokens`, `align_prefix`, `prefix_tokens_before`, `prefix_tokens_after`, `align_prefix_note`, `align_prefix_method`. | `summarise()` |

Task 02's `--tier-b-base-url` / `--tier-b-model`, `--floor-deadline` and
`--priority-mode` behave exactly as before: with no new flag on the command
line, the only difference between the two scripts on the wire is the
`uncached_tokens` field in `requests.jsonl` and the new `config` keys.

### The `/tokenize` call `--align-prefix` makes

Schema read from the installed engine,
`/home/ryan/venvs/vllm/lib/python3.12/site-packages/vllm/entrypoints/serve/tokenize/`
(vLLM 0.28.0): `api_router.py` mounts `POST /tokenize` on the **root** app
with no prefix, so the URL is the base URL minus `/v1` — `http://127.0.0.1:8000/tokenize`.
`protocol.py` accepts either

- `TokenizeCompletionRequest`: `{"model", "prompt", "add_special_tokens" (default true), "return_token_strs"}`, or
- `TokenizeChatRequest`: `{"model", "messages", "add_generation_prompt" (default true), "add_special_tokens" (default false), "chat_template", "chat_template_kwargs", "tools", …}`,

and answers `TokenizeResponse`: `{"count", "max_model_len", "tokens", "token_strs"}`.

The load generator sends the **messages** form, and reads `count`:

```json
POST http://127.0.0.1:8000/tokenize
{"model": "tier-a",
 "messages": [{"role": "system", "content": "<the stable prefix>"}],
 "add_generation_prompt": false,
 "add_special_tokens": false,
 "chat_template_kwargs": {"enable_thinking": false}}
```

That is the prefix counted exactly as the run sends it — chat template
applied, the same `chat_template_kwargs` the interactive turn sends, no
generation prompt appended — so `count` is the number of tokens that actually
precede the volatile tail. The Preconditions check above measured why this
matters: the prompt form counts the bare string and the messages form applies
the template, and for the same two words they answer 2 and 54. Padding
computed from the prompt form would be off by the template's role markers. A
server that rejects the messages form is retried once with the prompt form,
and `config.align_prefix_method` records which was used; on this box both
forms answer 200, so the fallback should never fire.

Padding is a labelled block of short, common (one-token) words appended to the
system message, generated from the fixed prompt seed, so the padded prefix is
byte-identical across runs and processes. The search re-tokenises after each
attempt, at most 10 times; an overshoot moves the target to the next multiple
of N rather than failing.

### `--dry-run`, no server, no httpx

Task 02's invocation still works unchanged
(`/home/ryan/venvs/vllm/bin/python bench/03/loadgen.py --dry-run --model x`):
the prompt-size table is byte-for-byte task 02's, the routing table now
carries period / offset / max-tokens columns, and three new lines report the
periods, the caps and the tail. The full-flag invocation Part A calls for:

```
$ /home/ryan/venvs/vllm/bin/python bench/03/loadgen.py --dry-run --model x \
    --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b \
    --route ambient=a --route scene=a --route floor=b \
    --ambient-period 30 --scene-period 60 \
    --ambient-max-tokens 24 --scene-max-tokens 40 \
    --interactive-tail-tokens 500 --align-prefix 1600

  block                           bytes   words  ~tokens  nominal
  ---------------------------------------------------------------
  interactive_system_prefix       63296   12000    16000    16000
  interactive_volatile_tail        2231     375      500      500
  ambient_system_prefix           16042    3000     4000     4000
  ambient_volatile_brief           4265     742      989     1000
  scene_system                      766     112      149        -
  scene_text                       1970     375      500      500
  floor_system                      613     109      145        -
  floor_prompt                     1316     225      300      300
  ...
  requests per hour: {'interactive': 120, 'ambient': 120, 'scene': 60, 'floor': 120} (total 420)
  floor deadline: 1 s

  periods and reply caps (task 03 options):
    interactive period    30 s  offset   0 s  max_tokens  150
    ambient     period    30 s  offset   0 s  max_tokens   24
    scene       period    60 s  offset   0 s  max_tokens   40
    floor       period    30 s  offset   2 s  max_tokens   24
  interactive tail: 500 tok requested, ~500 tok estimated (375 words, 2231 B), scaled proportionally across the room / self / recall / user blocks
  --align-prefix 1600: align skipped in dry-run -- no server is contacted. A real run POSTs the 16000-token (estimated) stable prefix to http://127.0.0.1:8000/tokenize and pads it with filler until the count is a multiple of 1600.

  routing (2 servers):
      stream      target     period  offset  maxtok  model             endpoint
      interactive tier-a        30s      0s     150  x                 http://127.0.0.1:8000/v1/chat/completions
      ambient     tier-a        30s      0s      24  x                 http://127.0.0.1:8000/v1/chat/completions
      scene       tier-a        60s      0s      40  x                 http://127.0.0.1:8000/v1/chat/completions
      floor       tier-b        30s      2s      24  tier-b            http://127.0.0.1:8004/v1/chat/completions
      /metrics    tier-a                                               http://127.0.0.1:8000/metrics
      /metrics    tier-b                                               http://127.0.0.1:8004/metrics
```

The tail scaled: 1,500 → 500 nominal tokens is 6,261 → 2,231 bytes of tail,
1,125 → 375 words, and the interactive per-request total drops 17,500 → 16,500
estimated tokens. Ambient at 30 s and scene at 60 s cut the hourly request
count from 780 to 420.

### The offline runtime check

`bench/03/stub_check.py` — `/home/ryan/venvs/vllm/bin/python bench/03/stub_check.py`,
**all checks passed**. It replaces `sys.modules["httpx"]` with a stub that
records every request body and answers from a table, so the runtime path runs
end to end with no socket and no server; run directories go to a temp dir.

| group | what was asserted |
|---|---|
| routing | with `--route ambient=a --route scene=a --route floor=b`, every ambient / scene / interactive record carries `target: tier-a` and every floor record `tier-b`, and the floor bodies really went to `http://127.0.0.1:8004/...`. With `--tier-b-base-url` and no `--route`, all three background streams default to `tier-b` (task 02's behaviour). Both servers are scraped for `/metrics` either way. |
| periods | in a 12 s run at 2 / 3 / 5 s: 6 ambient, 4 scene, 2 floor, 1 interactive fire. Ambient fired at 0.001, 2.003, 4.002, 6.004, 8.003, 10.002 s — the fixed schedule, not "after the last one finished". Floor kept the +2 s offset: 2.003 and 7.003 s. |
| reply caps | the bodies on the wire carried `max_tokens` 150 (interactive), 24 (ambient and floor), 40 (scene). |
| tail | `--interactive-tail-tokens 500` gives a ~500-token tail, nominal 500 in `prompt_sizes`. |
| `uncached_tokens` | present and equal to `prompt_tokens − cached_tokens` on every record; `per_stream.interactive.uncached_tokens_p50` present in `summary.json`. |
| `config` | `route_flags`, `cadence_s`, `max_tokens`, `interactive_tail_tokens`, `align_prefix` all recorded with the values given on the command line. |
| `--align-prefix`, aligned | against a fake `/tokenize`: the URL is the root `/tokenize`, not `/v1`; the messages form goes first, with `chat_template_kwargs`; `prefix_tokens_after` is a multiple of 1600; the padded prefix is what the chat bodies then carried; the filler is deterministic; 5 of the allowed 11 calls were used, including one overshoot that correctly moved to the next multiple. |
| `--align-prefix`, fallback | a fake server that 400s the messages form is retried with the prompt form, aligns, and records `align_prefix_method: "prompt"`. |
| `--align-prefix`, failure | a fake tokenizer whose count can never be a multiple of N: the run stops after 1 probe + 10 attempts, exits 3, writes no `summary.json` and sends **no load**. Same for `/tokenize` raising a connection error. |
| argument validation | `--route interactive=b`, `--route floor=c`, `--route gossip=a`, `--route floor=b` without `--tier-b-base-url`, and a non-positive period each exit 2 with a message. |

### What changed in `compare_runs.py`

Four additions, one behaviour change to its output (a table added in front of
task 02's, which is unchanged):

1. a leading **one row per run** table, the shape `docs/results/03` needs:
   routing (`A/B/B/B`), periods, reply caps, tail, align, interactive TTFT
   p50 and p95, interactive decode p50, uncached tokens p50, floor TTFT p95,
   floor misses at 1.0 s, ambient and scene TTFT p50 with target, Tier B
   in-flight fraction, GPU power mean / p90, `MemAvailable` min;
2. **uncached tokens p50**, from the record's `uncached_tokens` when the run
   wrote one and recomputed as `prompt − cached` when it did not, so task 02's
   runs fold in;
3. **Tier B's in-flight fraction**: the union of `[ts, ts+total_s)` over the
   `target: tier-b` records, clipped to `[started, started + duration_s)` —
   the method of `bench/02/part_d_addendum.py` section 1(a);
4. the **option values** read from `config`; a task 02 summary, which has none
   of the new keys, reads `n/a` rather than failing.

Cross-checked against task 02's own runs, which is also the "tolerates a task
02 summary" test:

```
$ /home/ryan/venvs/vllm/bin/python bench/03/compare_runs.py \
      bench/02/runs/all-on-a-30m bench/02/runs/split-30m --final bench/02/runs/split-60m

| run | routing | periods a/s/f | caps a/s | tail | align | inter TTFT p50 | uncached p50 | floor TTFT p95 | Tier B in flight |
| all-on-a-30m | A/A/A/A | 10 / 20 / 30 | n/a | n/a | n/a | 3.271 | 4124 | 2.740 | n/a |
| split-30m    | A/B/B/B | 10 / 20 / 30 | n/a | n/a | n/a | 4.904 | 4124 | 0.607 | 47.1 |
| split-60m    | A/B/B/B | 10 / 20 / 30 | n/a | n/a | n/a | 4.874 | 4126 | 0.621 | 46.9 |
```

(abridged to the new columns). The two recomputed numbers reproduce task 02's
independently derived ones exactly: Tier B in flight **46.9 %** on `split-60m`
matches `bench/02/runs/part-d-addendum.md` section 1(a), and uncached tokens
p50 **4,124 / 4,126** matches the ~4,100 the brief quotes.

### Judgement calls

Five, each recorded because the brief did not settle it:

1. **The messages form, not the prompt form, for `/tokenize`.** The brief
   allowed either. The two count different things (2 vs 54 tokens for the same
   two words, measured in Preconditions), and only the messages form counts
   what actually precedes the tail, so the prompt form is the fallback rather
   than the default. The same `chat_template_kwargs {"enable_thinking": false}`
   the run sends is sent on the tokenize call, so the two renderings cannot
   diverge.
2. **A failed alignment stops the run.** If `/tokenize` is unreachable, or 10
   attempts do not reach a multiple of N, `loadgen.py` prints why, exits 3 and
   sends no load. The alternative — running unpadded with a note in
   `summary.json` — risks 30 minutes of load recorded under a label it does not
   have. The failure is loud and cheap to retry.
3. **Tier B is scraped for `/metrics` whenever `--tier-b-base-url` is given**,
   even when `--route` leaves nothing on it. r1 routes only the floor stream
   there, and its idle-side counters are worth having; this also keeps the
   `vllm_metrics.servers` shape identical to task 02's.
4. **`uncached_tokens_p50` was added to `per_stream` in `summary.json`** (and a
   column to `summary.txt`). The brief only asked for the per-request field,
   but the per-run percentile belongs next to `prompt_tokens_p50` and
   `cached_tokens_p50` rather than only in the comparison script.
5. **`compare_runs.py` prints the new one-row-per-run table in front of task
   02's every-metric table** rather than replacing it. Part B asks for one row
   per run; the per-metric table is still the readable form for two or three
   runs side by side, and keeping it means the task 02 comparison file can be
   regenerated with this script.

Not done here, by design: no run, no server call, and nothing written under
`bench/03/runs/` or `bench/03/logs/`.

## Part B: the runs

Seven runs, `r0-control` through `r6-combined`, done 2026-09-04T23:19Z to
2026-09-05T02:24Z on the two servers Preconditions left running. **No server
was restarted at any point in Part B** — Tier A stayed PID **1224364** and
Tier B PID **1176880** from before `r0-control` to after `r6-combined`
(`ps -o pid,lstart -p 1224364 1176880` after the last run: Tier A started
`Fri Sep  4 22:59:52 2026`, Tier B `Fri Sep  4 22:00:35 2026`, both the
Preconditions PIDs). No OOM, no client error and no timeout in any run.

### Method

| | |
|---|---|
| Servers | Tier A PID **1224364**, `http://127.0.0.1:8000`, model `tier-a`, `unsloth/Qwen3.8-27B-NVFP4` @ `57926baca9…`, `STEP=7` (MTP n=3) at `--gpu-memory-utilization 0.50`, log `bench/03/logs/vllm-a-step7.log`. Tier B PID **1176880**, `http://127.0.0.1:8004`, model `tier-b`, `Qwen/Qwen3.5-4B` @ `851bf6e806…`, `STEP=7` at 0.20, log `bench/02/logs/vllm-b-restored.log`. Both commands are in Preconditions above. vLLM 0.28.0 in `/home/ryan/venvs/vllm`, driver 580.173.02 / CUDA 13.0. |
| Driver | `bench/03/run_part_b.sh NAME DURATION SNAP_AFTER_S [loadgen args…]` — new here, a copy of `bench/02/run_part_d.sh` with five changes, all listed in its header: bench/03 paths, an opt-in warm-up (`WARM=1`), box state into `<outdir>/box-before.txt` and `<outdir>/box-after.txt`, the snapshot file named `snapshot-min<SNAP/60>.txt`, and — added for Part C — `LOGA`/`LOGB` made env-overridable so the after-the-fact server-log grep can follow Tier A onto a new log file; unset, they default to Part B's two logs, so every Part B invocation is unchanged. It health-gates both ports, starts the 1 Hz sampler detached for `DURATION+60` s, starts `bench/03/loadgen.py` detached under `nohup` into `<outdir>/loadgen.log`, writes `<outdir>/run-meta.txt` with both PIDs and the ISO start, takes the snapshot, waits for both, and greps both server logs over the lines the run added. |
| Warm-up | `bench/01/warmup.py` against **each** server once, immediately before `r0-control` (`WARM=1`), replies in `bench/03/runs/r0-control/warmup-a.txt` and `warmup-b.txt`, both `rc=0`. No restart followed, so no run after r0 was re-warmed; every run inherits a server warm since 23:18:58Z. |
| GPU sampling | `bash bench/02/gpu_sample.sh <duration+60> bench/03/runs/<run>/gpu.csv`, started detached one second before the load generator. 1 Hz confirmed after every run: 1,860 data rows for each 1,800 s run and 660 for each 600 s run, median sample interval 1.00 s (`bench/03/runs/COMPARISON.md`, row "gpu.csv rows / median sample interval"). |
| Snapshot | at minute 29 of each 30-minute run and minute 9 of each 10-minute one: `date -Is`, `free -h`, `nvidia-smi`, and both servers' `/metrics` filtered to `prefix_cache\|spec_decode\|preempt\|num_requests`, into `<run>/snapshot-min29.txt` or `<run>/snapshot-min9.txt`. |
| Load generator | `bench/03/loadgen.py`, `--priority-mode send`, thinking off on all four streams (the loadgen default), 60 s warm-up excluded from every statistic. |
| Aggregation | `bench/03/compare_runs.py` over all seven run directories → `bench/03/runs/COMPARISON.md`. Every number in this Part is copied from that file or from the run directory it names. |

The exact command line of every run, as `run-meta.txt` recorded it (the
sequencers that chained them are kept as `bench/03/runs/block1.sh`,
`block2.sh` and `block3.sh`, with their stdout in `block1.log`, `block2.log`
and `block3.log`):

```bash
TB="--tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b"

WARM=1 bash bench/03/run_part_b.sh r0-control          1800 1740 --floor-deadline 30
       bash bench/03/run_part_b.sh r1-floor-only-b     1800 1740 --floor-deadline 30 $TB \
            --route ambient=a --route scene=a
       bash bench/03/run_part_b.sh r2-decimated        1800 1740 --floor-deadline 30 $TB \
            --ambient-period 30 --scene-period 60
       bash bench/03/run_part_b.sh r3-short-replies    1800 1740 --floor-deadline 30 $TB \
            --ambient-max-tokens 24 --scene-max-tokens 40
       bash bench/03/run_part_b.sh r4-aligned           600  540 --floor-deadline 30 $TB \
            --align-prefix 1600
       bash bench/03/run_part_b.sh r5-aligned-tail-500  600  540 --floor-deadline 30 $TB \
            --align-prefix 1600 --interactive-tail-tokens 500
       bash bench/03/run_part_b.sh r6-combined         1800 1740 --floor-deadline 30 $TB \
            --route ambient=a --route scene=a --align-prefix 1600 --interactive-tail-tokens 500
```

### The `--floor-deadline 30` convention, on every run

**Every run in this Part used `--floor-deadline 30`, task 02's `all-on-a-30m`
convention, and none used the 1.0 s default.** Part B needs floor TTFT **p95**
per run, and a 1.0 s client deadline truncates the distribution: the client
aborts every fire that has not produced a first content token by 1.0 s and
records `ttft_s: null`, which is exactly what made the question
unanswerable in task 01. With the deadline moved out of the way every fire
completes, and `bench/03/compare_runs.py` recomputes the **misses at 1.0 s**
from `requests.jsonl` (a fire misses 1.0 s if `ttft_s` is null or above 1.0),
so nothing is lost — at the run's own deadline the recomputation reproduces
`summary.json`'s `floor_timeout_rate` exactly.

The convention costs something only where the floor stream is slow enough to
be truncated. On Tier A (`r0-control`) it costs the run a few extra decode
tokens per fire, as it did in task 02, which makes the control very slightly
heavier and biases the comparison **against** r0 — and r0 still wins on
interactive TTFT p50 against r1 to r4. On Tier B, where the floor stream's
worst p95 across the six runs that put it there is **0.576 s**
(`r3-short-replies`) and no fire
ever came near 1.0 s, it makes no difference to the load at all: a 1.0 s
deadline would have aborted nothing.

### One deliberate change of run length, mid-Part

The planning session amended the run length on 2026-09-05 while `r3` was in
flight: **r0 through r5 are 10 minutes (`--duration 600`), not 30**, r6 stays
at 30, and any run already started keeps the length it started with rather
than being rerun. At that moment r0, r1 and r2 had finished at 1,800 s and r3
was at second ~1,200 of 1,800, so **r0 to r3 are 1,800 s and r4 and r5 are
600 s**; the `bench/03/runs/block2.sh` sequencer was stopped with a single
`kill 1442349` (SIGTERM to the sequencer only, by PID) so that it would not
launch r4 at the old length. That kill has no capture file of its own — it was
a single interactive command — but its effect is visible in the two logs that
are in the repo: `bench/03/runs/block2.log` runs r3 to
`done r3-short-replies rc=0` at 01:29:22Z and then stops without block2.sh's
own `r3-short-replies rc=` echo and without starting r4, i.e. the driver,
sampler and load generator (all children of the sequencer) ran to completion
untouched while the sequencer itself did not survive to its next line; and
`bench/03/runs/block3.log` starts at 01:30:59Z. r4 and r5 were then run from
`bench/03/runs/block3.sh` at 600 s.

The consequence is in the counts, and it is recorded as a column in the table
below: a 1,800 s run gives 60 interactive fires of which **58** are scored
(the 60 s warm-up excludes the first two), a 600 s run gives 20 of which
**18** are scored. Eighteen turns is enough for a p50 — r4's and r5's
interactive TTFT p95 sit 0.03 s and 0.04 s above their p50, i.e. the
distribution is tight — but a p95 over 18 samples is the 17th-largest of 18
and should be read as "the largest few", not as a tail estimate. The floor
counts fall the same way, 58 fires to 18. The brief's table will be amended
to match.

### Box state, before and after each run

`uptime`, `ps aux --sort=-%cpu | head -5` and `top -bn1 | head -12` were
captured into `<run>/box-before.txt` and `<run>/box-after.txt` for **all seven
runs**, fourteen files. Two additions were made to the driver's box block
after r1, when no driver was executing the file: `top -bn2 -d 1` over **every**
`gnome-shell` PID rather than the first one `pgrep` returns, and a `/proc`
`utime+stime` delta over a 1 s window. Those two appear in r2 through r6's
twelve box files and not in r0's and r1's four; in all twelve they read
**0.0 percent of one core** for both `gnome-shell` processes.

Covering the gap, and the runs continuously, a watcher written for this Part —
`bench/03/gnome_watch.sh` — sampled every `gnome-shell` process once a minute
into `bench/03/runs/gnome-shell-watch.txt`: **156 samples of each** of the two
processes (Ryan's PID 42271 and gdm's PID 41064) from 2026-09-04T23:56:35Z,
minute 7 of r1, to 2026-09-05T02:31:46Z, seven minutes after r6's driver
finished — so r1 through r6 are covered end to end and r0 is covered by its own
two box files.

**`gnome-shell` never exceeded 100 percent instantaneous at any point in Part
B.** Its maximum over all 312 watcher samples is **2.0 percent of one core**,
reached four times; the other 308 read 1.0 percent (32 samples) or 0.0 percent
(276). The `ps aux` rows in the box files show PID 42271 at 315-326 percent,
but that column is a **lifetime** average carried over from the desktop session
task 02 ran under, not a current reading — which is why both the watcher and
the driver's added block measure `utime+stime` over a 1 s window instead. The
whole-box view agrees, and it covers r0 too: `top -bn1`'s instantaneous CPU
idle is **94.4 to 99.5 percent** across all fourteen box files, and the
1-minute load average never exceeds 0.97. Unlike task 02's Part D, **the
absolute numbers in this Part are not contaminated by desktop CPU load.**

`MemAvailable` minimum is 27.2-27.9 GiB across the seven runs (`gpu.csv`), and
`free -h` at every snapshot reads 93 GiB used / 27 GiB available. Both servers
answered `/health` 200 at the start of every run and at every one of the ~60
polls taken while the runs were in flight.

### One row per run

Generated by

```bash
/home/ryan/venvs/vllm/bin/python bench/03/compare_runs.py \
    bench/03/runs/r0-control bench/03/runs/r1-floor-only-b \
    bench/03/runs/r2-decimated bench/03/runs/r3-short-replies \
    bench/03/runs/r4-aligned bench/03/runs/r5-aligned-tail-500 \
    bench/03/runs/r6-combined \
    --floor-dist bench/03/runs/r0-control \
    > bench/03/runs/COMPARISON.md
```

The `dur` and `turns` columns are added here from each run's
`summary.json → config.duration_s` and its `requests.jsonl`; every other
column is copied from the "One row per run" table of
`bench/03/runs/COMPARISON.md`, which is itself copied from `summary.json`,
`gpu.csv` and `requests.jsonl` in each run directory.

| run | dur (s) | turns scored | routing i/a/s/f | periods a/s | caps a/s | tail | align | inter TTFT p50 (s) | inter TTFT p95 (s) | inter decode p50 (tok/s) | uncached p50 (tok) | floor TTFT p95 (s) | floor misses at 1.0 s | ambient TTFT p50 (s) | scene TTFT p50 (s) | Tier B in flight (%) | GPU power mean / p90 (W) | MemAvail min (GiB) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `r0-control` | 1800 | 58 | A/A/A/A | 10 / 20 | 60 / 80 | 1500 | off | **3.104** | 4.322 | 13.57 | 4125 | 2.480 | 58 / 58 (100.0 %) | 1.694 [A] | 1.917 [A] | n/a | 30.1 / 67.9 | 27.2 |
| `r1-floor-only-b` | 1800 | 58 | A/A/A/B | 10 / 20 | 60 / 80 | 1500 | off | 3.523 | 4.576 | 15.15 | 4125 | **0.377** | 0 / 58 (0.0 %) | 1.700 [A] | 1.919 [A] | 2.0 | 30.0 / 66.8 | 27.6 |
| `r2-decimated` | 1800 | 58 | A/B/B/B | 30 / 60 | 60 / 80 | 1500 | off | 4.694 | 4.914 | 12.22 | 4125 | 0.437 | 0 / 58 (0.0 %) | 0.672 [B] | 0.718 [B] | 23.1 | 18.6 / 45.7 | 27.5 |
| `r3-short-replies` | 1800 | 58 | A/B/B/B | 10 / 20 | 24 / 40 | 1500 | off | 4.404 | 4.938 | 17.83 | 4124 | 0.576 | 0 / 58 (0.0 %) | 0.346 [B] | 0.353 [B] | 25.6 | 20.7 / 46.1 | 27.7 |
| `r4-aligned` | 600 | 18 | A/B/B/B | 10 / 20 | 60 / 80 | 1500 | 1600 (13630 → 14400) | 3.764 | 3.790 | 10.81 | 3288 | 0.572 | 0 / 18 (0.0 %) | 0.347 [B] | 0.351 [B] | 43.5 | 21.6 / 46.0 | 27.8 |
| `r5-aligned-tail-500` | 600 | 18 | A/B/B/B | 10 / 20 | 60 / 80 | 500 | 1600 (13630 → 14400) | 2.575 | 2.616 | 9.15 | 2210 | 0.548 | 0 / 18 (0.0 %) | 0.344 [B] | 0.357 [B] | 41.3 | 20.1 / 36.8 | 27.9 |
| `r6-combined` | 1800 | 58 | A/A/A/B | 10 / 20 | 60 / 80 | 500 | 1600 (13630 → 14400) | **2.214** | 3.530 | 12.26 | 2214 | **0.377** | 0 / 58 (0.0 %) | 1.702 [A] | 1.922 [A] | 2.0 | 27.4 / 59.0 | 27.8 |

Targets: `[A]` = Tier A, `[B]` = Tier B. The floor stream's target is Tier A in
`r0-control` and Tier B in every other run. Interactive is Tier A everywhere.
The floor TTFT p50 by target, not in the table above but in
`bench/03/runs/COMPARISON.md`, is 2.220 s on Tier A in r0 and 0.234-0.432 s on
Tier B in r1 to r6.

Start and end of each run, from `summary.json → config.started / config.ended`
(box clock = UTC):

| run | started → ended |
|---|---|
| `r0-control` | 2026-09-04T23:19:01.181 → 23:49:01.194 |
| `r1-floor-only-b` | 2026-09-04T23:50:03.228 → 2026-09-05T00:20:03.245 |
| `r2-decimated` | 2026-09-05T00:27:15.199 → 00:57:15.235 |
| `r3-short-replies` | 2026-09-05T00:58:21.308 → 01:28:21.329 |
| `r4-aligned` | 2026-09-05T01:31:04.124 → 01:41:04.147 |
| `r5-aligned-tail-500` | 2026-09-05T01:42:10.228 → 01:52:10.252 |
| `r6-combined` | 2026-09-05T01:53:16.380 → 02:23:16.397 |

Errors, timeouts, preemptions, restarts and OOM are **zero in all seven runs**:
`summary.json → totals` reads `errors 0, timeouts 0` for each, the
`preemptions (Tier A / Tier B)` row of `COMPARISON.md` is `0 / 0` throughout,
and each run's `server-log-watch.txt` — the grep for
`error|traceback|out of memory|oom|cuda error|abort|exception|restart|preempt`
over exactly the lines that run added to both server logs — reports
`(no matches)` for both tiers in all seven.

### The `/tokenize` prefix count, before and after alignment (r4, r5, r6)

From `summary.json → config` in each of the three aligned runs, identical in
all three because the stable prefix is byte-identical across runs and
processes:

| run | `prefix_tokens_before` | `prefix_tokens_after` | filler | `/tokenize` calls | method |
|---|---|---|---|---|---|
| `r4-aligned` | 13,630 | **14,400** (= 9 × 1600) | 736 words | 4 | `messages` |
| `r5-aligned-tail-500` | 13,630 | **14,400** | 736 words | 4 | `messages` |
| `r6-combined` | 13,630 | **14,400** | 736 words | 4 | `messages` |

Padding the prefix by 770 tokens **reduced** the uncached tokens per turn,
which is the point of the lever: `interactive cached_tokens p50` rises from
**11,200** in r0-r3 to **12,800** in r4-r6 (`COMPARISON.md`), i.e. one more
1,600-token attention block of the prompt becomes cacheable, and uncached p50
falls 4,125 → 3,288 at the same 1,500-token tail (r0/r3 → r4). Tier A's own
prefix cache hit rate agrees: 0.5039 in r0 and 0.7310 in r3 against 0.7906 in
r4 and 0.8528 in r5.

### The r6 selection, with the numbers

r6 is defined as the best of r1 to r3 by interactive TTFT p50, among those
whose floor TTFT p95 is at or under 1.0 s, with that run's routing, periods
and caps plus `--interactive-tail-tokens 500 --align-prefix 1600`. All three
candidates pass the floor gate, so the choice is on interactive TTFT p50
alone:

| candidate | floor TTFT p95 | ≤ 1.0 s? | interactive TTFT p50 | rank |
|---|---|---|---|---|
| `r1-floor-only-b` | 0.377 s | yes | **3.523 s** | **1st — selected** |
| `r3-short-replies` | 0.576 s | yes | 4.404 s | 2nd |
| `r2-decimated` | 0.437 s | yes | 4.694 s | 3rd |

**r1 wins by 0.881 s over r3 and 1.171 s over r2**, which is far outside any
run-to-run spread seen here, so `r6-combined` took r1's routing
(`--route ambient=a --route scene=a`: interactive, ambient and scene on Tier A,
floor alone on Tier B), r1's periods (10 / 20 s) and r1's reply caps
(60 / 80 tokens), plus the two prompt levers. The stated numbers were in hand
before r6 was launched: r1 finished 00:20:03Z, r2 00:57:15Z, r3 01:28:21Z, and
`bench/03/runs/block3.sh`, which carries the selection and its justification in
its header comment, was written and launched at 01:30:59Z.

The reading behind the ranking is task 02's, confirmed here: what costs Tier A
its TTFT is Tier B's process doing anything at all, so the lever that works is
the one that makes Tier B's in-flight fraction small. r1 leaves it at **2.0
percent**; decimating the cadence (r2) only gets it to 23.1 percent and
shortening the replies (r3) to 25.6 percent, because both keep ambient and
scene on Tier B. r3 is in any case a contract change and is measured, not
adopted.

### The contention probe

`bench/03/contention_probe.py`, a copy of `bench/02/contention_probe.py` with
one behaviour change: **phase B starts only the `floor` background stream on
Tier B** (every 30 s at a +2 s offset, 24-token cap — r1's layout), instead of
task 02's ambient + scene + floor. A `--bg split` option keeps task 02's
three-stream phase B available from the same script, and the default is
`floor`. It imports `bench/03/loadgen.py`, so the prompt builders are task
03's; their defaults are byte-identical to task 02's. Tier A carries **only**
the interactive stream in both phases, so the difference between the medians is
what a second resident CUDA context costs at that duty cycle. The full diff
against task 02's file (`bench/03/contention_probe.diff`) is 4 hunks carrying
five changes: the docstring; the `specs` list that builds the background tasks
together with the phase-B banner, which are adjacent and fall in one hunk; the
report line; and the new `--bg` argument.

Run **between r1 and r2**, at 2026-09-05T00:22-00:26Z, ~5 minutes after r1's
sampler finished and ~1 minute before r2 started, on the same two warm servers
with no restart in between:

```bash
/home/ryan/venvs/vllm/bin/python bench/03/contention_probe.py \
    --n 5 --period 30 --settle 60 --bg floor \
    --out bench/03/runs/contention-probe.txt
```

`bench/03/runs/contention-probe.txt`, verbatim:

```
contention probe, 2026-09-05T00:26:12+0000, n=5 interactive fires per phase, 30 s apart, phase-B settle 60 s, bg=floor (floor only, every 30 s at +2 s, 24-token cap)
  phase A (Tier B idle)   TTFT: [2.242, 2.236, 2.233, 2.235, 2.235]
  phase B (Tier B floor) TTFT: [2.426, 2.438, 2.426, 2.448, 2.477]
  median A 2.235 s   median B 2.438 s   delta +0.202 s (+9.1 %)
```

Against task 02's probe, which used the same script, the same `--n 5 --period
30 --settle 60`, and the same prompt shape, but the full three-stream
background (`docs/results/02-tier-b-and-floor-deadline.md`, "Why interactive
TTFT got worse, measured"):

| Tier A carries | Tier B carries | interactive TTFT p50 | source |
|---|---|---|---|
| interactive only | idle | 2.344 s | task 02 probe, phase A |
| interactive only | idle | **2.235 s** | this probe, phase A |
| interactive only | **floor only** | **2.438 s** | this probe, phase B |
| interactive only | ambient + scene + floor | 4.788 s | task 02 probe, phase B |

**The mechanism r1 relies on is confirmed.** Task 02's full split cost Tier A
**+2.444 s (+104 %)** on an idle-Tier-B baseline of 2.344 s; carrying only the
floor classifier costs **+0.202 s (+9.1 %)** on an idle baseline of 2.235 s —
about one twelfth of the price, for the whole of the deadline benefit. The two
idle baselines, 2.344 s in task 02 and 2.235 s here, differ by 0.109 s
(-4.6 %); Part B's Tier A is a fresh `STEP=7` process and the box no longer
carries task 02's desktop CPU load, so the -0.109 s is the same shift that
takes r0's 3.104 s below task 02's `all-on-a-30m` 3.271 s (-5.1 %). Both
phases of this probe were taken on the same process within four minutes of each
other, so the +0.202 s delta does not depend on that shift.

The probe's phase-B figure also predicts the run: r1 measures 3.523 s against
r0's 3.104 s, +0.419 s, on a run where Tier A additionally carries ambient and
scene; the probe measures +0.202 s for the same Tier B duty cycle with Tier A
otherwise idle. Both say the same thing — Tier B at a 2 percent duty cycle is
a small tax, not the 1.6 s one task 02 paid.

### For each of r1 through r5, the change in interactive TTFT p50 against r0, and whether floor p95 stayed at or under 1.0 s

All five sentences are against `r0-control`'s interactive TTFT p50 of
**3.104 s** (`bench/03/runs/r0-control/summary.json → headline`), and every
floor p95 is the run's own, recomputed by `bench/03/compare_runs.py` from its
`requests.jsonl`.

- **r1-floor-only-b** raised interactive TTFT p50 from 3.104 s to **3.523 s**,
  **+0.419 s (+13.5 percent)**, and its floor TTFT p95 was **0.377 s**, which
  is at or under 1.0 s (0 of 58 fires missed).
- **r2-decimated** raised interactive TTFT p50 from 3.104 s to **4.694 s**,
  **+1.591 s (+51.2 percent)**, and its floor TTFT p95 was **0.437 s**, which
  is at or under 1.0 s (0 of 58 fires missed).
- **r3-short-replies** raised interactive TTFT p50 from 3.104 s to **4.404 s**,
  **+1.301 s (+41.9 percent)**, and its floor TTFT p95 was **0.576 s**, which
  is at or under 1.0 s (0 of 58 fires missed).
- **r4-aligned** raised interactive TTFT p50 from 3.104 s to **3.764 s**,
  **+0.660 s (+21.3 percent)**, and its floor TTFT p95 was **0.572 s**, which
  is at or under 1.0 s (0 of 18 fires missed).
- **r5-aligned-tail-500** *lowered* interactive TTFT p50 from 3.104 s to
  **2.575 s**, **−0.528 s (−17.0 percent)**, and its floor TTFT p95 was
  **0.548 s**, which is at or under 1.0 s (0 of 18 fires missed).

Two of those five are not clean single-lever comparisons against r0 and should
not be read as one: r4 and r5 also move ambient and scene to Tier B, which r0
does not, so each of their deltas is the prompt lever **minus** the Tier B
contention tax r2 and r3 measure at about +1.3 to +1.6 s. Against
`r3-short-replies`, the nearest run with the same A/B/B/B layout and the same
1,500-token tail, alignment alone (r4) is **−0.640 s** and alignment plus the
500-token tail (r5) is **−1.829 s**. r0 is the brief's requested reference and
is what the sentences above use.

### Whether r6 meets both budgets, with its interactive TTFT p50 and floor p95

**r6-combined meets both budgets: its floor TTFT p95 is 0.377 s, at or under
the 1.0 s budget with 0.62 s of headroom and 0 of 58 fires missing 1.0 s, and
its interactive TTFT p50 is 2.214 s, at or under task 02's all-on-A control of
3.271 s with 1.057 s of headroom** (`bench/03/runs/r6-combined/summary.json`,
via `bench/03/runs/COMPARISON.md`). Against this task's own same-day control it
is −0.890 s (−28.7 percent) on r0's 3.104 s.

How close it gets to the interactive-only floor: **r6's 2.214 s is 0.130 s
below task 02's 2.344 s figure, and 0.021 s below this task's own
re-measurement of the same quantity, the 2.235 s of the probe's phase A** — so
r6 has effectively reached that floor, and slightly passed it. That is not
contention vanishing; it is r6 doing less work. The 2.344 s and 2.235 s floors
were both measured on task 02's prompt shape, an unaligned prefix with a
1,500-token tail and ~4,124 uncached tokens per turn, whereas r6 carries an
aligned prefix and a 500-token tail and only **2,214** uncached tokens. r6 pays
the +0.202 s Tier B tax the probe measured and still lands below the floor,
because the prompt levers give back more than the tax costs. The honest reading
is that the "interactive-only floor" is a floor for a *given prompt*, and this
task moved the prompt.

r6's p95 is 3.530 s, above its p50 by 1.316 s, which is a wider spread than
r5's 0.041 s. The difference is the layout, not the prompt: r6 keeps ambient
and scene on Tier A, so an interactive prefill sometimes queues behind or
batches with one of them, exactly as r0 (p50 3.104 s, p95 4.322 s) and r1
(3.523 / 4.576 s) do. r6's p95 is nonetheless the second-lowest of the seven
(only r5's 2.616 s is lower; r4's is 3.790 s), and it is 0.79 s below r0's.

### How many uncached tokens r5 and r6 carry per turn, and what one uncached token costs on this box in milliseconds of TTFT, from the r0 and r5 pairs

**r5-aligned-tail-500 carries 2,210 uncached tokens per interactive turn and
r6-combined carries 2,214** (`interactive uncached_tokens p50` in
`bench/03/runs/COMPARISON.md`, which is `prompt_tokens − cached_tokens` per
record taken to p50; r5 is 15,010 − 12,800 and r6 is 15,014 − 12,800), against
**4,125** in r0, r1 and r2 and 4,124 in r3 — the prompt levers removed about
**1,915 uncached tokens per turn**, 46 percent of the prefill.

**From the r0 and r5 pair, one uncached token costs 0.276 ms of TTFT.** The
arithmetic:

```
r0-control           uncached p50 = 4,125 tok   interactive TTFT p50 = 3.1036 s
r5-aligned-tail-500  uncached p50 = 2,210.5 tok interactive TTFT p50 = 2.5752 s
                     Δ uncached   = 1,914.5 tok Δ TTFT              = 0.5285 s
                     0.5285 s / 1,914.5 tok = 0.276 ms per uncached token
                                            = an implied 3,623 tok/s of prefill
```

(2,210.5 rather than 2,210 is the unrounded p50 from `summary.json`; using the
rounded 2,210 gives 0.276 ms as well.)

**The assumptions, and why this number is a lower bound on the true cost.**
The arithmetic assumes (i) that TTFT is linear in uncached tokens with a
run-independent intercept, (ii) that nothing else differs between r0 and r5,
and (iii) that both p50s can be divided as if they were the same turn.
Assumption (ii) is false in a way that matters: **r0 runs everything on Tier A
with Tier B idle, and r5 runs ambient and scene on Tier B**, so the 0.5285 s
saved is the prompt saving *minus* the Tier B contention tax, which r2 and r3
measure at +1.3 to +1.6 s over r0 and the probe at +0.202 s at r1's duty cycle.
The pair therefore charges the tax to the tokens and comes out low. Assumption
(i) also flatters it: TTFT contains a fixed cost — sampling, the first decode
step, HTTP — that does not scale with tokens, so a difference of p50s divided
by a difference of token counts is only the marginal cost if that fixed cost is
identical in both runs.

The same arithmetic on pairs that hold the layout fixed at A/B/B/B, which is
the cleaner estimate and is quoted here as the contrast:

| pair | Δ uncached (tok) | Δ TTFT p50 (s) | ms per uncached token |
|---|---|---|---|
| r0 → r5 (the brief's pair; layout **differs**) | 1,914.5 | 0.529 | **0.276** |
| r3 → r4 (alignment only, layout fixed) | 836.0 | 0.640 | 0.766 |
| r3 → r5 (both levers, layout fixed) | 1,913.5 | 1.829 | **0.956** |
| r4 → r5 (tail only, layout fixed) | 1,077.5 | 1.189 | 1.103 |

**So one uncached token costs 0.276 ms by the r0/r5 pair the brief asks for,
and 0.77 to 1.10 ms — call it about 1 ms, an implied ~1,050 tok/s of prefill —
by the three pairs that do not change the layout.** The 1,050 tok/s figure sits
between task 02's addendum measurements of 1,259 tok/s with Tier B idle and
846 tok/s with Tier B carrying the full split, which is where a run with Tier B
at 41-44 percent duty should sit, so the layout-fixed pairs are the ones to
quote for planning. The r0/r5 number is a lower bound.

### Defects found while running Part B

- **`summary.json → config.tier_b_model` is wrong when no stream is routed to
  Tier B's default set.** `bench/03/loadgen.py` line 1706 derives it from
  `self.routes["ambient"]["model"]`, so in `r1-floor-only-b` and
  `r6-combined`, where ambient is routed back to Tier A, it records `tier-a`
  even though `--tier-b-model tier-b` was given and the floor stream did go to
  Tier B on the `tier-b` model. It is cosmetic and affects only that one config
  field and the "client" column `bench/03/compare_runs.py` builds from it:
  `requests.jsonl` records `target: tier-b` for all 60 floor fires of each run,
  the routing table printed at startup shows `floor → tier-b`, and the floor
  TTFT p50 of 0.234 s is Tier B's, not Tier A's 2.220 s. Nothing was changed —
  editing the load generator between runs would have broken the comparison —
  and it is left for Part A's author to fix.
- `bench/03/compare_runs.py` line 234 looks for `snapshot-min30.txt`, which
  neither task 03 driver writes (they write `snapshot-min29.txt` /
  `snapshot-min9.txt`). The value is stored as `_snapshot` and never read
  again, so nothing in the output depends on it; `free -h` at the snapshot is
  quoted above straight from the snapshot files.

## Part C: prefill chunking, and two more engine A/Bs

Done 2026-09-05 02:36:13–03:54:27 UTC. The brief's Part C is one A/B
(`--max-num-batched-tokens 8192`, `r7-batched-8192`); the planning session added
two more on 2026-09-05 while r7 was in flight, both on the same r6 load and both
600 s: `r8-no-spec` (no speculative decoding at all) and `r9-dflash2`
(serve.sh `STEP=8`, task 02 Part E's DFlash2 drafter). All three hold the load
generator command line **byte for byte identical to r6** and change only Tier A's
engine.

**Tier B was never restarted and never touched in this Part**: PID **1176880**,
up since 2026-09-04T22:00:35Z, `/health` 200 immediately before and after every
one of the four Tier A restarts. Tier A was restarted four times, each one alone
and each one by PID; every restart is recorded in
`bench/03/logs/tier-a-restart-<label>.txt` with the kill, the wait for `:8000`,
`free -h` on both sides of the gap, the launch line, the time to ready, the new
PID, `/proc/<pid>/cmdline`, the KV-pool lines and the
`max_num_scheduled_tokens` warning.

### The two `serve.sh` knobs, and the proof they change nothing when unset

| knob | added for | what it emits | default |
|---|---|---|---|
| `MAX_NUM_BATCHED_TOKENS` | r7 | `--max-num-batched-tokens N`, appended to **every** step, native and docker, before the `DROP_FLAGS` filter | unset |
| `NO_SPEC` | r8 | drops step 4's `--speculative-config` **entirely** | `0` |

`NO_SPEC` exists because `SPEC_CONFIG` cannot express "no speculator": vLLM
0.28.0 has no `"method":"none"` and an empty value is a parse error. It also
suppresses step 8's DFlash2 swap, since step 8's whole effect is that swap, so
`NO_SPEC=1 STEP=8` prints the same line as `NO_SPEC=1 STEP=7` — verified.

`bench/03/logs/serve-dryrun-nospec/step1.txt` … `step8.txt`, taken with both
knobs unset, are **byte-identical to `bench/03/logs/serve-dryrun-after/`** for
all eight steps (`diff` empty ×8), so `STEP` 1–8 still reproduce task 01's
ladder exactly. `step7-nospec.txt` and `step8-nospec.txt` are the step-7 line
**minus only the `--speculative-config` argument** and nothing else, and are
identical to each other.

### The four Tier A restarts

| # | label | launched with | old PID → new PID | ready | KV pool | `max_num_scheduled_tokens … 2048` |
|---|---|---|---|---|---|---|
| 1 | `batched8192` (r7) | `MAX_NUM_BATCHED_TOKENS=8192 GPU_MEM_UTIL=0.50 STEP=7` | 1224364 → **1882112** | **384 s** | 31.62 GiB / **712,704** tok / **10.88x** | **gone** |
| 2 | `nospec` (r8) | `NO_SPEC=1 GPU_MEM_UTIL=0.50 STEP=7` | 1882112 → **1974155** | 290 s | 33.14 GiB / **944,810** tok / **14.42x** | gone (no speculative config to clamp) |
| 3 | `dflash2` (r9) | `GPU_MEM_UTIL=0.50 STEP=8` | 1974155 → **2043553** | 235 s | 30.93 GiB / **505,526** tok / **7.71x** | present |
| 4 | `final-step7` (restore) | `GPU_MEM_UTIL=0.50 STEP=7` | 2043553 → **2076966** | 261 s | 32.78 GiB / **738,450** tok / **11.27x** | present |

All four killed by `kill <PID>`; in each case the process left the table in
**2 s** and `:8000` was free in **2 s**. Reference point, from
`bench/03/logs/preconditions.md`: the Part B server (`STEP=7`, no override) had
**32.84 GiB / 739,620 tok / 11.29x**. Restart 4 reproduces that to within
0.06 GiB and 1,170 tokens on a box that had been running for another five hours,
which is the run-to-run spread of a profile-time measurement on a unified-memory
part, so nothing here is a systematic drift.

### 1. `--max-num-batched-tokens 8192` (r7) — the KV pool change

`bench/03/logs/tier-a-restart-batched8192.txt`, engine log
`bench/03/logs/vllm-a-step7-batched8192.log`.

| | `STEP=7`, no flag (r0–r6) | `STEP=7` + 8192 (r7) | change |
|---|---|---|---|
| Available KV cache memory | 32.84 GiB | **31.62 GiB** | −1.22 GiB (−3.7 %) |
| GPU KV cache size | 739,620 tok | **712,704 tok** | −26,916 tok (−3.6 %) |
| Max concurrency at 65,536 tok/req | 11.29x | **10.88x** | −0.41x |
| time to ready | 223 s (Preconditions) | 384 s | +161 s |

**The warning the brief targets is gone.** Every speculative run in tasks 01 and
02, and every Part B run here, logged

```
WARNING vllm.py:1862  max_num_scheduled_tokens is set to 2048 based on the speculative
decoding settings. This may lead to suboptimal performance. Consider increasing
max_num_batched_tokens to accommodate the additional draft token slots, or decrease
num_speculative_tokens.
```

`vllm-a-step7-batched8192.log` contains **no `max_num_scheduled_tokens` line at
all**; in its place, at line 35,

```
INFO scheduler.py:242  Chunked prefill is enabled with max_num_batched_tokens=8192.
```

The engine accepted the flag (`non-default args: … 'max_num_batched_tokens': 8192`)
and started clean: no error, traceback, OOM or CUDA error anywhere in the log.
`free -h` read 93 GiB used / 28 GiB available before the kill, 29 GiB used /
91 GiB available in the gap, and 91 GiB used / 30 GiB available once ready.
Tier B answered 200 on both sides. Both servers were then warmed with
`bench/01/warmup.py` (`runs/r7-batched-8192/warmup-a.txt`, `warmup-b.txt`,
rc=0 both; Tier A's 16k warm-up turn took 13.02 s, Tier B's 3.96 s).

### r7 versus r6: the interactive TTFT delta

`bench/03/runs/block4.sh` ran the r6 line verbatim
(`--floor-deadline 30 --tier-b-base-url … --tier-b-model tier-b --route ambient=a
--route scene=a --align-prefix 1600 --interactive-tail-tokens 500`), 1800 s,
02:44:20 → 03:14:20Z, snapshot at minute 29, 1,860 gpu.csv rows at a 1.00 s
median interval, **390 requests, 0 errors, 0 timeouts, 0 preemptions**, and
`server-log-watch.txt` reports `(no matches)` on both tiers. The prefix aligned
to exactly the same numbers as r6: 13,630 → 14,400 tokens, 736 filler words, 4
`/tokenize` calls.

| | `r6-combined` (no flag) | `r7-batched-8192` | change |
|---|---|---|---|
| interactive TTFT **p50** | **2.214 s** | **3.053 s** | **+0.839 s (+37.9 %)** |
| interactive TTFT p95 | 3.530 s | 3.662 s | +0.132 s |
| interactive decode p50 | 12.26 tok/s | **13.59 tok/s** | +1.33 (+10.8 %) |
| interactive total p50 | 5.041 s | 5.401 s | +0.360 s |
| uncached tokens p50 | 2,214 | **2,214** | **0** |
| cached tokens p50 | 12,800 | 12,800 | 0 |
| floor TTFT p95 (Tier B) | 0.377 s | **0.241 s** | −0.136 s |
| ambient / scene TTFT p50 | 1.702 / 1.922 s [A] | 1.853 / 2.097 s [A] | +0.151 / +0.175 s |
| Tier B in-flight fraction | 2.0 % | 1.8 % | −0.2 pt |
| GPU power mean / p90 | 27.4 / 59.0 W | 27.2 / 55.4 W | −0.2 / −3.6 W |
| `MemAvailable` min | 27.8 GiB | 26.8 GiB | −1.0 GiB |
| turns scored | 58 | 58 | — |

**8192 made the interactive turn worse and the decode better.** The uncached
token count is identical to the token, so this is not a prompt effect: the same
2,214 tokens took 0.839 s longer to prefill. The likely mechanism is the one the
flag names — with a 2,048-token scheduler budget the prefill is chopped into
chunks that interleave with the ambient and scene decodes r6 also runs on Tier A,
and the interactive turn's *first* token comes out of the first chunks; with an
8,192-token budget a single ambient or scene step can occupy a much larger slice
of one scheduler pass, and the interactive prefill waits behind it. Decode
improves for the same reason in reverse (+1.33 tok/s, and the speculator's
acceptance rate over r7's own process is 11,277/15,045 = **75.0 %** at the
minute-29 snapshot; `COMPARISON.md`'s run-window delta, which is the figure the
tables use, is 11,600/15,492 = 74.9 %), and the
floor stream on Tier B gets faster because Tier A's process is asking the GPU for
fewer, larger things. On a robot whose budget is TTFT, that is the wrong trade.

### 2. `r8-no-spec` — no speculative decoding at all

`bench/03/runs/block5.sh 1882112`, restart 2 above, both servers warmed (rc=0),
600 s, 03:21:22 → 03:31:22Z, snapshot at minute 9, 660 gpu.csv rows at 1.00 s,
130 requests, **0 errors, 0 timeouts, 0 preemptions**, `(no matches)` on both
server logs. 18 interactive turns scored. Same prefix alignment, 13,630 →
14,400.

The minute-9 snapshot's `/metrics` scrape carries **no `spec_decode` series at
all** (`bench/03/runs/r8-no-spec/snapshot-min9.txt`: the only two lines matching
`spec_decode` are the two section headers of the filter itself), which
is the direct confirmation that the speculator is off rather than merely idle.

### 3. `r9-dflash2` — the DFlash2 drafter

`bench/03/runs/block6.sh 1974155`, restart 3 above (`STEP=8`, DFlash2 revision
`50307d4c…`, 7 draft tokens; the draft repo was already in the HF cache, so the
start was 235 s rather than task 02 Part E's 527 s first-time compile), both
servers warmed (rc=0), 600 s, 03:37:52 → 03:47:52Z, snapshot at minute 9, 660
gpu.csv rows at 1.00 s, 130 requests, **0 errors, 0 timeouts, 0 preemptions**,
`(no matches)` on both logs, 18 turns scored, same alignment.

### The four engine points, side by side

Everything except Tier A's engine is identical across these four rows — same
load generator command line, same prompt, same A/A/A/B layout, same Tier B
process. From `bench/03/runs/COMPARISON.md`.

| run | Tier A engine | dur (s) | turns | KV pool (tok / concurrency) | uncached p50 (tok) | cached p50 (tok) | inter TTFT p50 (s) | inter TTFT p95 (s) | decode p50 (tok/s) | floor p95 (s) | power mean / p90 (W) | MemAvail min (GiB) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `r8-no-spec` | none | 600 | 18 | 944,810 / 14.42x | **898** | **14,112** | **1.013** | 1.570 | 9.24 | 0.229 | 25.2 / 51.4 | 28.8 |
| `r6-combined` | MTP n=3 | 1800 | 58 | 739,620 / 11.29x | 2,214 | 12,800 | 2.214 | 3.530 | 12.26 | 0.377 | 27.4 / 59.0 | 27.8 |
| `r7-batched-8192` | MTP n=3 + 8192 | 1800 | 58 | 712,704 / 10.88x | 2,214 | 12,800 | 3.053 | 3.662 | 13.59 | 0.241 | 27.2 / 55.4 | 26.8 |
| `r9-dflash2` | DFlash2 n=7 | 600 | 18 | 505,526 / 7.71x | **3,474** | 11,536 | **3.425** | 4.259 | **14.88** | 0.230 | 26.3 / 60.9 | 26.6 |

Tier A's own prefix-cache hit rate over each run agrees with the uncached
column: 0.7545 in r8, 0.5694 in r6, 0.5668 in r7, 0.5313 in r9.

### The one-row-per-run table, extended to all ten runs

Part B's table with r7, r8 and r9 added, plus a column naming Tier A's engine,
so the whole task reads as one table. Regenerated by `bench/03/compare_runs.py`
over all ten run directories into `bench/03/runs/COMPARISON.md`; `dur` and
`turns scored` are added here from each run's `summary.json → config.duration_s`
and its `requests.jsonl`, and every other column is copied from that file.

| run | Tier A engine | dur (s) | turns scored | routing i/a/s/f | periods a/s/f | caps a/s | tail | align | inter TTFT p50 (s) | inter TTFT p95 (s) | inter decode p50 (tok/s) | uncached p50 (tok) | floor TTFT p95 (s) | floor misses at 1.0 s | ambient TTFT p50 (s) | scene TTFT p50 (s) | Tier B in flight (%) | GPU power mean / p90 (W) | MemAvail min (GiB) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `r0-control` | MTP n=3 | 1800 | 58 | A/A/A/A | 10 / 20 / 30 | 60 / 80 | 1500 | off | 3.104 | 4.322 | 13.57 | 4125 | 2.480 | 58 / 58 (100.0 %) | 1.694 [tier-a] | 1.917 [tier-a] | n/a | 30.1 / 67.9 | 27.2 |
| `r1-floor-only-b` | MTP n=3 | 1800 | 58 | A/A/A/B | 10 / 20 / 30 | 60 / 80 | 1500 | off | 3.523 | 4.576 | 15.15 | 4125 | 0.377 | 0 / 58 (0.0 %) | 1.700 [tier-a] | 1.919 [tier-a] | 2.0 | 30.0 / 66.8 | 27.6 |
| `r2-decimated` | MTP n=3 | 1800 | 58 | A/B/B/B | 30 / 60 / 30 | 60 / 80 | 1500 | off | 4.694 | 4.914 | 12.22 | 4125 | 0.437 | 0 / 58 (0.0 %) | 0.672 [tier-b] | 0.718 [tier-b] | 23.1 | 18.6 / 45.7 | 27.5 |
| `r3-short-replies` | MTP n=3 | 1800 | 58 | A/B/B/B | 10 / 20 / 30 | 24 / 40 | 1500 | off | 4.404 | 4.938 | 17.83 | 4124 | 0.576 | 0 / 58 (0.0 %) | 0.346 [tier-b] | 0.353 [tier-b] | 25.6 | 20.7 / 46.1 | 27.7 |
| `r4-aligned` | MTP n=3 | 600 | 18 | A/B/B/B | 10 / 20 / 30 | 60 / 80 | 1500 | 1600 (13630 -> 14400 tok) | 3.764 | 3.790 | 10.81 | 3288 | 0.572 | 0 / 18 (0.0 %) | 0.347 [tier-b] | 0.351 [tier-b] | 43.5 | 21.6 / 46.0 | 27.8 |
| `r5-aligned-tail-500` | MTP n=3 | 600 | 18 | A/B/B/B | 10 / 20 / 30 | 60 / 80 | 500 | 1600 (13630 -> 14400 tok) | 2.575 | 2.616 | 9.15 | 2210 | 0.548 | 0 / 18 (0.0 %) | 0.344 [tier-b] | 0.357 [tier-b] | 41.3 | 20.1 / 36.8 | 27.9 |
| `r6-combined` | MTP n=3 | 1800 | 58 | A/A/A/B | 10 / 20 / 30 | 60 / 80 | 500 | 1600 (13630 -> 14400 tok) | 2.214 | 3.530 | 12.26 | 2214 | 0.377 | 0 / 58 (0.0 %) | 1.702 [tier-a] | 1.922 [tier-a] | 2.0 | 27.4 / 59.0 | 27.8 |
| `r7-batched-8192` | MTP n=3 + 8192 | 1800 | 58 | A/A/A/B | 10 / 20 / 30 | 60 / 80 | 500 | 1600 (13630 -> 14400 tok) | 3.053 | 3.662 | 13.59 | 2214 | 0.241 | 0 / 58 (0.0 %) | 1.853 [tier-a] | 2.097 [tier-a] | 1.8 | 27.2 / 55.4 | 26.8 |
| `r8-no-spec` | none | 600 | 18 | A/A/A/B | 10 / 20 / 30 | 60 / 80 | 500 | 1600 (13630 -> 14400 tok) | 1.013 | 1.570 | 9.24 | 898 | 0.229 | 0 / 18 (0.0 %) | 1.346 [tier-a] | 1.396 [tier-a] | 1.6 | 25.2 / 51.4 | 28.8 |
| `r9-dflash2` | DFlash2 n=7 | 600 | 18 | A/A/A/B | 10 / 20 / 30 | 60 / 80 | 500 | 1600 (13630 -> 14400 tok) | 3.425 | 4.259 | 14.88 | 3474 | 0.230 | 0 / 18 (0.0 %) | 2.107 [tier-a] | 2.240 [tier-a] | 1.4 | 26.3 / 60.9 | 26.6 |

```bash
/home/ryan/venvs/vllm/bin/python bench/03/compare_runs.py \
    bench/03/runs/r0-control bench/03/runs/r1-floor-only-b \
    bench/03/runs/r2-decimated bench/03/runs/r3-short-replies \
    bench/03/runs/r4-aligned bench/03/runs/r5-aligned-tail-500 \
    bench/03/runs/r6-combined bench/03/runs/r7-batched-8192 \
    bench/03/runs/r8-no-spec bench/03/runs/r9-dflash2 \
    --floor-dist bench/03/runs/r0-control \
    > bench/03/runs/COMPARISON.md
```

**One column of `bench/03/runs/COMPARISON.md` is wrong, and it is not in the
table above.** COMPARISON's leading "client" column prints
`--tier-b-model tier-a` for `r1`, `r6`, `r7`, `r8` and `r9`, because those runs
route ambient back to Tier A and the pre-fix `loadgen.py` derived
`config.tier_b_model` from the ambient route (Part B, "Defects found while
running Part B"; fixed in Part D). The runs did use `tier-b` on Tier B for the
floor stream: `requests.jsonl` records `target: tier-b` on every floor fire and
each `loadgen.log`'s startup routing table shows `floor → tier-b`. No number in
either table above comes from that field.

Read the 600 s rows the way Part B says to read r4 and r5: 18 scored turns is
enough for a p50, and a p95 over 18 samples is the 17th-largest of 18, so it is
"the largest few" rather than a tail estimate.

### Speculator versus prefix cache

Task 01 measured that with MTP the last complete 1,600-token attention block of
the prompt is never served from the prefix cache, and r8 confirms it and prices
it: **turning the speculator off raises the interactive turn's cached tokens
from 12,800 to 14,112 and drops its uncached tokens from 2,214 to 898 — 1,316
tokens, close to the predicted ~1,600 block — and interactive TTFT p50 falls
from 2.214 s to 1.013 s (−1.201 s, −54 %) while decode p50 falls from 12.26 to
9.24 tok/s, so on this box MTP n=3 is buying 3.02 tok/s of decode for 1.20 s of
TTFT, and DFlash2 at 7 draft tokens buys 5.64 tok/s for 2.41 s and 2,576 extra
uncached tokens (3,474 against 898), while `--max-num-batched-tokens 8192` on top
of MTP buys a further 1.33 tok/s for another 0.84 s at no change in tokens at
all.**

Two things follow, and both are for the next brief rather than this one:

- The cost per uncached token implied by these three pairs is
  1.201 s / 1,316 tok = **0.913 ms** (r8→r6) and 2.412 s / 2,576 tok =
  **0.936 ms** (r8→r9), which lands on top of Part B's layout-fixed estimate of
  0.77–1.10 ms without sharing a single run with it. The r7 pair is the
  exception that proves the rule: same tokens, +0.839 s, so that one is
  scheduling, not prefill.
- On a 500-token reply the arithmetic is decisive — r8's turn is
  1.013 + 500/9.24 = 55.1 s to the last token against r6's 2.214 + 500/12.26 =
  43.0 s — so for long replies the drafter still wins overall, and for the
  robot's short, latency-visible turns it does not. The crossover is at a reply
  of about **(2.214 − 1.013) / (1/9.24 − 1/12.26) ≈ 45 tokens**: below ~45
  output tokens no speculator is faster end to end, above it the speculator is.
  Which side of 45 tokens Hexapod's interactive turns fall on is a product
  question, and DFlash2's and MTP's output quality is still unmeasured, so
  nothing here is a recommendation to drop the speculator — it is a measurement
  that the choice is a real trade with a number on it.

### The decision, with the numbers

**r6 wins on interactive TTFT p50 — 2.214 s against r7's 3.053 s, +0.839 s
(+37.9 %) — so `--max-num-batched-tokens 8192` was NOT adopted, and Tier A was
restarted without it.** The brief's rule is r6-versus-r7 on interactive TTFT
p50 alone; r8's 1.013 s and r9's 3.425 s do not enter it, since r8 and r9 change
the speculator, which is task 02 Part E's decision and whose output quality is
unmeasured (`docs/tasks/03-layout-and-prefix-levers.md`, "Out of scope").

Restart 4, `bench/03/logs/tier-a-restart-final-step7.txt`:

```bash
export PATH=/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH
GPU_MEM_UTIL=0.50 STEP=7 DETACH=1 \
    LOG=bench/03/logs/vllm-a-step7-final.log bench/01/vllm/serve.sh
```

no `MAX_NUM_BATCHED_TOKENS`, no `NO_SPEC`, no `SPEC_CONFIG` — MTP n=3, exactly
the engine r0 through r6 ran on. PID **2076966**, ready in 261 s at
2026-09-05T03:54:27Z, KV pool 32.78 GiB / 738,450 tok / 11.27x, and both servers
warmed afterwards (`bench/03/logs/partD-warmup.txt`, rc=0 both).

### Box state through Part C

`bench/03/logs/partC-box-before.txt` (02:36:13Z, before the first restart): both
task-02-era servers up and healthy, load average 0.01 / 0.15 / 0.40, 93 GiB used
/ 27 GiB available (`free -h`; `top`'s `avail Mem` on the same capture reads
28.0 GiB), GPU 38 °C at 9 W and 0 % util. Each run's own
`box-before.txt` / `box-after.txt` is in its run directory, six more files.
`bench/03/gnome_watch.sh` covered the whole of Part C into
`bench/03/runs/gnome-shell-watch-partC.txt`: **72 samples of each** of the two
`gnome-shell` processes, 144 rows in all, from 02:44:14Z to 03:55:18Z, maximum
**2.0 percent of one core** (once), 1.0 percent nineteen times, 0.0 percent the
other 124 —
i.e. the desktop was quiet through r7, r8 and r9 exactly as it was through
Part B. `top -bn1` instantaneous CPU idle in the six run box files is 98.1 to
99.5 percent. `MemAvailable` minimum across the three runs is 26.6–28.8 GiB.

## Part D: box state

Full capture, with every command and its output:
**`bench/03/logs/partD-box-final.txt`**, taken 2026-09-05T03:55:09Z, after the
Part C restore restart and after both servers were warmed.

### Both servers up, started sequentially, Tier A first

| | Tier A | Tier B |
|---|---|---|
| PID | **2076966** (engine core 2077193) | **1176880** (engine core 1177096) |
| started | 2026-09-05 03:50:06Z, `/health` 200 at **03:54:27Z** (261 s) | 2026-09-04 22:00:35Z |
| endpoint / model | `http://127.0.0.1:8000`, `tier-a` = `unsloth/Qwen3.8-27B-NVFP4` @ `57926baca9…` | `http://127.0.0.1:8004`, `tier-b` = `Qwen/Qwen3.5-4B` @ `851bf6e806…` |
| configuration | serve.sh `STEP=7` (MTP n=3) at `--gpu-memory-utilization 0.50` | serve.sh `STEP=7` at 0.20 |
| KV pool | 32.78 GiB / 738,450 tok / 11.27x | 9.86 GiB / 263,868 tok / 16.11x (Preconditions) |
| engine log | `bench/03/logs/vllm-a-step7-final.log` | `bench/02/logs/vllm-b-restored.log` |
| `/health` | 200 | 200 |

**They were started sequentially, Tier A first.** Tier B has been up since
2026-09-04T22:00:35Z and was never restarted in this task; Tier A was restarted
four times in Part C, each time **alone**, each time with Tier B already up and
answering `/health` 200 immediately before and after (each
`bench/03/logs/tier-a-restart-*.txt` records both checks). No Tier B process was
ever started while a Tier A process was loading, which is the ordering task 02
Part B's `simultaneous-start.txt` failure requires. Kills were always
`kill <PID>` on the Tier A PID; nothing was killed by name, and nothing needed
`sudo`.

### Exact launch command lines

Tier A, from `/proc/2076966/cmdline` (and identical to the `COMMAND:` line in
`bench/03/logs/vllm-a-step7-final.log`):

```
/home/ryan/venvs/vllm/bin/python /home/ryan/venvs/vllm/bin/vllm serve \
  unsloth/Qwen3.8-27B-NVFP4 --host 127.0.0.1 --port 8000 \
  --served-model-name tier-a \
  --revision 57926baca9a82b4d6906b43f2750d55315f5b10f \
  --tensor-parallel-size 1 --enable-prompt-tokens-details \
  --gpu-memory-utilization 0.50 --reasoning-parser qwen3 \
  --max-model-len 65536 --max-num-seqs 8 --enable-prefix-caching \
  --scheduling-policy priority \
  --speculative-config {"method":"mtp","num_speculative_tokens":3} \
  --kv-cache-dtype fp8 --enable-auto-tool-choice \
  --tool-call-parser qwen3_coder --limit-mm-per-prompt {"image":4}
```

produced by

```bash
export PATH=/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH
GPU_MEM_UTIL=0.50 STEP=7 DETACH=1 \
    LOG=bench/03/logs/vllm-a-step7-final.log bench/01/vllm/serve.sh
```

There is **no `--max-num-batched-tokens`** on that line: Part C measured 8192 and
did not adopt it. Tier B, from `/proc/1176880/cmdline`, is task 02's, untouched:

```
/home/ryan/venvs/vllm/bin/python /home/ryan/venvs/vllm/bin/vllm serve \
  Qwen/Qwen3.5-4B --host 127.0.0.1 --port 8004 --served-model-name tier-b \
  --revision 851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a \
  --tensor-parallel-size 1 --enable-prompt-tokens-details \
  --gpu-memory-utilization 0.20 --reasoning-parser qwen3 \
  --max-model-len 16384 --max-num-seqs 8 --enable-prefix-caching \
  --scheduling-policy priority --limit-mm-per-prompt {"image":4} \
  --enable-auto-tool-choice --tool-call-parser qwen3_coder
```

### Memory, GPU and load at the end

```
$ free -h
               total        used        free      shared  buff/cache   available
Mem:           121Gi        92Gi       2.4Gi       354Mi        27Gi        28Gi
Swap:           15Gi       2.3Gi        13Gi
$ uptime
 03:55:09 up 22:24,  3 users,  load average: 0.79, 0.88, 0.85
$ top -bn1        # %Cpu(s): 99.5 id, nothing above 10 % but top itself
$ nvidia-smi      # GB10, 45 C, P0, 11 W, 0 % util
  1177096  C  VLLM::EngineCore   19678MiB     <- Tier B
  2077193  C  VLLM::EngineCore   58480MiB     <- Tier A
  40974 G Xorg 163MiB, 41064 G gnome-shell 18MiB, 42621 C+G gnome-remote-desktop 449MiB
```

`gnome-shell` at the end: 0.0 % and 1.0 % of one core over a 1 s `/proc` window
for the two processes. Ryan's GNOME session is still logged out as it was for
Part B; the remote-desktop daemon is the same one that was resident throughout.

### `deploy/tier-a-vllm.service`

**No directive was changed.** The batched-tokens flag was not adopted, so, as the
brief prescribes for that case, a header block was added
(`# ============ TASK 03 PART C: MEASURED, NOT ADOPTED =============`) recording
what was measured and rejected, with the numbers: 8192 removes the
`max_num_scheduled_tokens … 2048` warning and costs only 1.22 GiB of KV pool
(31.62 GiB / 712,704 tok / 10.88x against 32.84 GiB / 739,620 tok / 11.29x) but
raises interactive TTFT p50 from 2.214 s to 3.053 s, and the speculator table
from r8/r6/r7/r9. That block also flags, for whoever enables the unit, that this
unit's `ExecStart` is still task 02 Part E's **DFlash2** configuration — the
`r9-dflash2` row (TTFT p50 3.425 s, decode 14.88 tok/s, 3,474 uncached tokens,
KV pool 505,526 tokens) is the first measurement of that configuration under
this task's workload. Changing it is out of this brief's scope and is noted as a
follow-up. `deploy/tier-b-vllm.service` was not touched at all. **Both units
remain drafts; neither was installed and `systemctl` was never run.**

### The two cosmetic defects Part B found, now fixed

Both were left alone until `r9-dflash2` had finished, so that no script changed
underneath a comparison, and both are recorded in `bench/03/README.md` under
"The two cosmetic fixes, applied after the last run".

1. **`bench/03/loadgen.py` `config.tier_b_model`** now reads
   `self.servers[1]["model"]` instead of `self.routes["ambient"]["model"]`, so it
   reports the model `--tier-b-model` named even when `--route ambient=a` pulls
   ambient back to Tier A. It changes **no recorded number**: every
   `summary.json` under `bench/03/runs/` was written by the pre-fix code, so r1,
   r6, r7, r8 and r9 still record `tier-a` in that one field and the "client"
   column of `COMPARISON.md` still prints `--tier-b-model tier-a` for them. What
   those runs actually did is in each run's `loadgen.log` routing table
   (`floor → tier-b`) and in `requests.jsonl` (`target: tier-b` on every floor
   fire). Re-verified after the edit: `bench/03/stub_check.py` prints
   `ALL STUB CHECKS PASSED`, and `--dry-run` still runs with no server.
   `bench/03/loadgen.diff` regenerated (27 hunks).
2. **`bench/03/compare_runs.py`** now takes the first of `snapshot-min30.txt`,
   `snapshot-min29.txt`, `snapshot-min9.txt` that exists, so it finds the
   snapshot both task 03 drivers write as well as task 02's. The value is stored
   as `_snapshot` and never read, so the output cannot depend on it — and that
   was confirmed rather than assumed: `COMPARISON.md` was generated over all ten
   runs before the fix, generated again after it, and

   ```
   $ diff -u COMPARISON-before-fix.md COMPARISON-after-fix.md
   (no output)
   ```

   **the two files are byte-identical.** The version now in
   `bench/03/runs/COMPARISON.md` is the post-fix one.
   `bench/03/compare_runs.diff` regenerated (9 hunks).

One further cosmetic defect was observed and **not** fixed, because it is
outside the two the brief named and because changing `gnome_watch.sh` now would
make the Part C watcher file inconsistent with the Part B one: the watcher's
fifth column (whole-box CPU idle) is empty in both
`runs/gnome-shell-watch.txt` and `runs/gnome-shell-watch-partC.txt` — the
`read … <<<"$(idle_pair)"` pair does not survive into the printing loop. The
per-process percentage, which is the number both Parts quote, is correct, and
whole-box idle is in the fourteen Part B and six Part C `box-*.txt` files
anyway.

### `bench/03/README.md`

Every row `r0` through `r9` and the contention probe is reproducible from it:
the design command lines, the "Part B as it was actually run" block with the
mid-task duration change (r0–r3 at 1,800 s, r4–r5 at 600 s, r6 at 1,800 s), the
new "Part C as it was actually run" section with the two `serve.sh` knobs and
their dry-run proof, the four `restart_tier_a.sh` invocations and the
`serve.sh` lines they expand to, the three block scripts, the `gnome_watch.sh`
invocations for both Parts, the contention probe, the ten-run `compare_runs.py`
line, and the offline `stub_check.py`.

## Acceptance

The brief's five bullets, each with its verdict and the files that carry the
evidence.

| # | criterion | verdict | evidence |
|---|---|---|---|
| 1 | Part A's two scripts exist, their diffs against task 02's are in the results file, and `--dry-run` runs with no server | **PASS, with one deviation** | `bench/03/loadgen.py` and `bench/03/compare_runs.py`. The diffs are in this file as the **hunk map plus the change-by-change tables** in Part A above, not as ~970 lines of inline unified diff; the verbatim diffs are committed as `bench/03/loadgen.diff` (27 hunks, +388/−56) and `bench/03/compare_runs.diff` (9 hunks, +187/−17), both regenerated after Part D's two cosmetic fixes and both reproducing `diff -u` against their task 02 originals exactly. If the planning session wants the literal diff text in the results file, say so and it will be pasted in. The `--dry-run` transcript is in Part A and was re-run after the fixes. `bench/03/stub_check.py` — the offline check with a stub `httpx`, no socket and no server — prints `ALL STUB CHECKS PASSED` on the post-fix scripts. |
| 2 | r0 through r6 are recorded with the one-row-per-run table, and the three sets of sentences in Part B are in the results file | **PASS** | Part B above: the "One row per run" table for r0–r6 (Part C repeats it extended to all ten runs), the five per-run sentences for r1–r5 against r0, the r6 both-budgets paragraph, and the uncached-token-cost section with its four pairs. Source of every number: `bench/03/runs/COMPARISON.md` and the ten run directories under `bench/03/runs/`. |
| 3 | r7 is recorded, or the reason it was not reached | **PASS** | Part C above. `r7-batched-8192`, 1800 s, 2026-09-05T02:44:20→03:14:20Z, `bench/03/runs/r7-batched-8192/`. The planning session's two added runs are recorded there too: `r8-no-spec` (600 s, 03:21:22→03:31:22Z) and `r9-dflash2` (600 s, 03:37:52→03:47:52Z), each with its KV pool, its restart record and its row in the same table. |
| 4 | No restart, OOM or client error inside any 30-minute run; a run that fails is recorded and rerun once | **PASS** | Ten runs, zero failures, nothing rerun. `summary.json → totals` reads `errors 0, timeouts 0` in all ten; `preemptions (Tier A / Tier B)` is `0 / 0` in all ten (`COMPARISON.md`); each run's `server-log-watch.txt` — the grep for `error\|traceback\|out of memory\|oom\|cuda error\|abort\|exception\|restart\|preempt` over exactly the lines that run added to both engine logs — reports `(no matches)` for both tiers in all ten. No server restarted **inside** any run: Tier A held one PID for the whole of each run (1224364 for r0–r6, 1882112 for r7, 1974155 for r8, 2043553 for r9) and Tier B held 1176880 throughout; the four Tier A restarts all happened between runs, in Part C, by design. |
| 5 | The box state in Part D is recorded | **PASS** | Part D above and `bench/03/logs/partD-box-final.txt`: both servers up, PIDs 2076966 and 1176880, both `/health` 200, both `/proc/<pid>/cmdline` lines verbatim, the `serve.sh` invocation that produced Tier A's, `free -h`, `nvidia-smi`, `uptime`, `top`, `gnome-shell` at 1 s, the final KV pool and the post-restart warm-up. Sequential start, Tier A first, stated explicitly and evidenced by the four `bench/03/logs/tier-a-restart-*.txt` records. |

Two more of the brief's requirements, outside the five bullets, for
completeness: **Part C's "leave Tier A on whichever of r6 and r7 had the lower
interactive TTFT p50, and record which"** is done — r6, 2.214 s against 3.053 s,
Tier A restarted onto plain `STEP=7` at 03:54:27Z — and **`bench/03/README.md`
says how to reproduce every row**, r0 through r9 plus the contention probe.

### Ryan's parts

- **Wall-meter readings: deferred, as the brief directs.** Ryan has no meter
  available, and there is **no wall-watts row anywhere in this results file**.
  Every power figure quoted here is the GPU's own, from `nvidia-smi` at 1 Hz in
  each run's `gpu.csv`, and is labelled "GPU power".
- **The 28 V adapter test: still open.** Not attempted; it is a physical step and
  this session does not do those.
- **The QSFP port check: still open.** Not attempted, same reason.

Neither open item blocked anything in this task.

### Follow-ups for the next brief

1. **`r6-combined` is the candidate layout**: interactive, ambient and scene on
   Tier A, the floor classifier alone on Tier B, periods 10 / 20 s, caps
   60 / 80 tokens, a 500-token volatile tail and a 1,600-aligned prefix. It meets
   both budgets with margin (floor TTFT p95 0.377 s against 1.0 s; interactive
   TTFT p50 2.214 s against task 02's 3.271 s control) and the mechanism behind
   it is confirmed twice, by the run table and by the contention probe.
2. **The tail and the alignment are product levers, not engine levers.** Between
   them they removed 1,915 uncached tokens per turn — 46 percent of the prefill —
   and they are the largest single win in the task. Whoever owns the prompt needs
   to decide what a 500-token volatile tail can actually carry (room, self,
   recall, wall clock, user text) and whether the stable prefix can be held
   byte-stable across turns in the real system, because both assumptions are
   baked into every number here.
3. **One uncached token costs about 1 ms of TTFT on this box.** Part B's
   layout-fixed pairs give 0.77–1.10 ms and Part C's speculator pairs give
   0.913 and 0.936 ms, from runs that share nothing. Use ~1 ms/token for
   planning; the r0/r5 pair's 0.276 ms is a lower bound and should not be quoted.
4. **r3's contract change is Ryan's decision.** Shortening the appraiser and gist
   replies to 24 / 40 tokens was measured (interactive TTFT p50 4.404 s, floor
   p95 0.576 s, Tier B in-flight 25.6 percent) and deliberately not adopted; it
   is a change to the contracts in `REWRITE-PLAN.md` section 5. On these numbers
   it is also not needed: r1's layout beats it by 0.881 s without touching a
   contract.
5. **DFlash2 quality evaluation, its own brief.** `deploy/tier-a-vllm.service`
   still carries DFlash2 as its `ExecStart` from task 02 Part E, whose output
   quality is unmeasured, and `r9-dflash2` now shows what it costs under this
   workload: interactive TTFT p50 3.425 s against MTP n=3's 2.214 s and no
   speculator's 1.013 s, 3,474 uncached tokens per turn against 2,214 and 898,
   and a KV pool of 505,526 tokens against 739,620 and 944,810 — in exchange for
   the fastest decode of the four, 14.88 tok/s. That brief should decide the
   speculator on quality *and* on which side of the ~45-output-token crossover
   Hexapod's interactive turns fall.
6. **What r7 showed, and what to do with it.** `--max-num-batched-tokens 8192`
   does remove the `max_num_scheduled_tokens is set to 2048` warning that tasks
   01 and 02 kept logging, and it costs only 1.22 GiB of KV pool — but it is the
   wrong trade for this workload: +0.839 s of interactive TTFT p50 for
   +1.33 tok/s of decode, at an identical 2,214 uncached tokens, so the cost is
   scheduling and not prefill. Two things are worth a later look: a value
   between 2,048 and 8,192, and the same A/B on a layout where Tier A carries
   **only** the interactive stream, since the whole effect here plausibly comes
   from interactive prefill chunks interleaving with the ambient and scene
   decodes r6 keeps on Tier A. The knob is in `bench/01/vllm/serve.sh` as
   `MAX_NUM_BATCHED_TOKENS`, unset by default.
7. **The speculator is now a knob too.** `NO_SPEC=1` was added to
   `bench/01/vllm/serve.sh` for `r8-no-spec`, unset by default and proven inert
   (`bench/03/logs/serve-dryrun-nospec/`); a no-speculator Tier A is one
   environment variable away for whoever needs to re-measure it.
8. **The speculator-versus-prefix-cache trade is a plan decision, and it now
   has a number.** On identical load, prompt and layout: **MTP off gives
   interactive TTFT p50 1.01 s and decode 9.2 tok/s; MTP n=3 gives 2.21 s and
   12.3 tok/s.** The speculator keeps the last complete 1,600-token attention
   block of the prompt out of the prefix cache, so it costs 1,316 uncached
   tokens per turn and buys 3.0 tok/s of decode. **The crossover is a reply of
   about 45 output tokens**: below it the no-speculator turn finishes sooner end
   to end, above it the speculator does. This is not an engine tuning question —
   it is a question about how long Hexapod's interactive replies are, which
   `REWRITE-PLAN.md` section 5 has not fixed, so the next brief should settle
   the reply-length distribution first and read the speculator off it. Note the
   interaction with follow-up 2: shortening the volatile tail moves TTFT but not
   this crossover, because the crossover depends only on the TTFT gap and the
   two decode rates.
9. **Still open, and not blocked by anything here.** Task 01 Part C (the 28 V
   adapter test) and the QSFP port check are Ryan's physical steps and remain
   unattempted; wall-meter readings remain deferred because Ryan has no meter,
   so every power figure in tasks 01-03 is the GPU's own `nvidia-smi` reading
   and the board-level draw is still unmeasured. All three carry over to the
   next brief unchanged.
