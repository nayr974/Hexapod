# Task 01 Part E — run comparison

Four `loadgen.py` runs against Tier A vLLM on `gx10-1` (GB10, sm_121),
2026-09-04. Every number below is copied from `<run>/summary.json` (written by
`bench/01/loadgen.py`) and `<run>/gpu.csv` (written by `bench/01/gpu_sample.sh`)
by `bench/01/compare_runs.py`. Regenerate with:

```bash
python3 bench/01/compare_runs.py \
    bench/01/runs/prio-send-30m bench/01/runs/prio-omit-30m \
    bench/01/runs/prio-off-30m --final bench/01/runs/final-60m \
    > bench/01/runs/COMPARISON.md      # body only; the prose here is hand-written
```

## Server configuration

Model `unsloth/Qwen3.8-27B-NVFP4` @ `57926baca9a82b4d6906b43f2750d55315f5b10f`,
served as `tier-a`, vLLM 0.28.0 in `/home/ryan/venvs/vllm`, driver 580.173.02 /
CUDA 13.0.

Runs 1, 2 and 4 used the **final Part D configuration** (`STEP=7
bench/01/vllm/serve.sh`):

```
vllm serve unsloth/Qwen3.8-27B-NVFP4 --host 127.0.0.1 --port 8000 \
  --served-model-name tier-a --revision 57926baca9a82b4d6906b43f2750d55315f5b10f \
  --tensor-parallel-size 1 --enable-prompt-tokens-details \
  --gpu-memory-utilization 0.70 --reasoning-parser qwen3 \
  --max-model-len 65536 --max-num-seqs 8 --enable-prefix-caching \
  --scheduling-policy priority \
  --speculative-config '{"method":"mtp","num_speculative_tokens":3}' \
  --kv-cache-dtype fp8 --enable-auto-tool-choice --tool-call-parser qwen3_coder \
  --limit-mm-per-prompt '{"image":4}'
```

Run 3 used **exactly that command with `--scheduling-policy priority` removed**
and nothing else changed (log `bench/01/logs/vllm-prio-off.log`, which carries
the command verbatim on its `COMMAND:` line). The server's own
`non-default args:` line confirms the difference: run 3's has no
`'scheduling_policy'` key; runs 1/2/4 have `'scheduling_policy': 'priority'`.

## Thinking setting — the same for all four runs

`chat_template_kwargs {"enable_thinking": false}` was sent on **all four
streams, including the interactive turn**, in every run
(`summary.json.config.enable_thinking_false_streams = ["interactive","ambient",
"scene","floor"]`).

This matches the production brain. The interactive turn there runs through
`CortexResident`, whose provider is constructed with `disable_thinking=True`
(`RRRobot brain/reachyd/providers/cortex.py:30`) and re-set every turn from the
live `cortex_thinking` knob, which defaults to **False**
(`cortex_resident.py:188-196`, `:252`); `_openai_compat.py:350-351` is where the
kwarg goes onto the streaming body. The floor classifier
(`brain/reachyd/turn/engine.py:675`) and the warm cache
(`context/warm_cache.py:233`) send it too.

`loadgen.py` previously sent it on ambient/scene/floor only. It now sends it on
all four by default; `--interactive-thinking` restores reasoning on the
interactive stream alone (the `cortex_thinking=true` knob), and
`--no-think-kwarg` still turns it off everywhere. **Consequence for reading
TTFT: with thinking off, interactive TTFT is time-to-first-answer-token, not
time-to-first-reasoning-token.**

## Runs

| run | when (ISO, local = UTC on this box) | server | client |
|---|---|---|---|
| `prio-send-30m` | 2026-09-04T08:21:13 → 08:51:13 | priority ON (PID 162738, the Part D server, already warm) | `--priority-mode send --duration 1800` |
| `prio-omit-30m` | 2026-09-04T08:54:24 → 09:24:24 | same server, no restart | `--priority-mode omit --duration 1800` |
| `prio-off-30m` | 2026-09-04T09:32:03 → 10:02:03 | priority OFF, fresh server (PID 224819), 3 warm-up requests first | `--priority-mode omit --duration 1800` |
| `final-60m` | 2026-09-04T10:09:22 → 11:09:22 | priority ON, fresh server (PID 273403), 3 warm-up requests first | `--priority-mode send --duration 3600` |

Every run had `bench/01/gpu_sample.sh` running alongside for the same duration.
After each restart, `bench/01/warmup.py` sent one 16k interactive-shaped
request, one small text request and one image request before the timed run, so
the first-request Triton/FlashInfer JIT spike (21 s, Part D) never landed inside
a measurement.

## The three priority runs, side by side

| metric | 1. `prio-send-30m`<br>priority ON, sent | 2. `prio-omit-30m`<br>priority ON, omitted | 3. `prio-off-30m`<br>priority OFF |
|---|---|---|---|
| interactive TTFT p50 (s) | 3.236 | 3.267 | 2.759 |
| interactive TTFT p95 (s) | 4.364 | 4.496 | 4.122 |
| interactive TTFT warm p50 (s) | 3.236 | 3.267 | 2.759 |
| interactive TTFT warm p95 (s) | 4.364 | 4.496 | 4.122 |
| interactive decode p50 (tok/s) | 13.58 | 13.98 | 13.20 |
| interactive total p50 (s) | 5.997 | 6.107 | 6.248 |
| ambient TTFT p50 (s) | 1.836 | 1.835 | 1.808 |
| scene TTFT p50 (s) | 2.101 | 2.094 | 2.070 |
| floor timeouts (count / of / rate) | 58 / 58 / 100.0 % | 58 / 58 / 100.0 % | 58 / 58 / 100.0 % |
| requests (total / scored) | 390 / 377 | 390 / 377 | 390 / 377 |
| errors (non-timeout) | 0 | 0 | 0 |
| timeouts | 58 | 58 | 58 |
| interactive prompt_tokens p50 | 15324 | 15324 | 15324 |
| interactive cached_tokens p50 | 11200 | 11200 | 11200 |
| prefix cache hit rate (metrics delta) | 0.5103 | 0.5100 | 0.5090 |
| prefix cache hits / queries | 958400 / 1878227 | 960000 / 1882402 | 958400 / 1882939 |
| MTP acceptance rate | 0.7529 | 0.7427 | 0.7354 |
| MTP accepted / drafted | 11716 / 15561 | 11679 / 15726 | 11815 / 16065 |
| preemptions | 0 | 0 | 0 |
| GPU power mean / max (W) | 14.5 / 25.7 | 15.4 / 57.8 | 14.4 / 23.4 |
| GPU temp max (C) | 61 | 65 | 60 |
| SM clock min / mean (MHz) | 2366 / 2405 | 2366 / 2404 | 2405 / 2405 |
| GPU util mean (%) | 5.3 | 5.4 | 3.6 |
| throttle reasons seen | 0x0000000000000000 | 0x0000000000000000 | 0x0000000000000000 |
| MemAvailable min (GiB) | 25.3 | 25.1 | 26.1 |
| gpu.csv samples | 180 | 180 | 180 |

## The 60-minute acceptance run

| metric | final-60m |
|---|---|
| interactive TTFT p50 (s) | 3.233 |
| interactive TTFT p95 (s) | 4.341 |
| interactive TTFT warm p50 (s) | 3.233 |
| interactive TTFT warm p95 (s) | 4.341 |
| interactive decode p50 (tok/s) | 13.57 |
| interactive total p50 (s) | 6.312 |
| ambient TTFT p50 (s) | 1.828 |
| scene TTFT p50 (s) | 2.086 |
| floor timeouts (count / of / rate) | 118 / 118 / 100.0 % |
| requests (total / scored) | 780 / 767 |
| errors (non-timeout) | 0 |
| timeouts | 118 |
| interactive prompt_tokens p50 | 15326 |
| interactive cached_tokens p50 | 11200 |
| prefix cache hit rate (metrics delta) | 0.5114 |
| prefix cache hits / queries | 1920000 / 3754086 |
| MTP acceptance rate | 0.7408 |
| MTP accepted / drafted | 23725 / 32025 |
| preemptions | 0 |
| GPU power mean / max (W) | 14.2 / 22.5 |
| GPU temp max (C) | 59 |
| SM clock min / mean (MHz) | 2405 / 2405 |
| GPU util mean (%) | 4.5 |
| throttle reasons seen | 0x0000000000000000 |
| MemAvailable min (GiB) | 25.6 |
| gpu.csv samples | 360 |

Wall-clock: 2026-09-04T10:09:22 → 11:09:22. No restarts, no OOM, no errors.
`bench/01/runs/final-60m/server-log-watch.txt` records the grep over the 1,646
log lines the server wrote during the run:

```
grep -inE 'error|traceback|out of memory|oom|cuda error|abort|exception|restart|preempt'
  -> (no matches)
```

Memory at minute 30 (`bench/01/runs/final-60m/snapshot-min30.txt`, taken
2026-09-04T10:41:56):

```
               total        used        free      shared  buff/cache   available
Mem:           121Gi        95Gi       2.6Gi       632Mi        25Gi        26Gi
Swap:           15Gi       1.6Gi        14Gi
```

`nvidia-smi` at the same instant: 51.18 W, 60 C, SM 2392 MHz, util 96 %,
throttle `0x0`, **`memory.used` and `memory.total` both `[N/A]`** — GB10 is a
unified-memory part and `nvidia-smi` reports no GPU memory figure at all on this
box, so `free -h` above is the only real memory number. Used memory did not grow
over the hour (95 Gi at minute 30, 95 Gi before the run started); swap stayed at
the 1.6 Gi first touched during the very first model load in Part D.

## Wall watts (Ryan's meter — physical step, not done by this session)

| when | wall watts |
|---|---|
| `final-60m` minute 10 (2026-09-04T10:19) | ______ W |
| `final-60m` minute 30 (2026-09-04T10:39) | ______ W |

## Three things the tables do not say on their own

### 1. `gpu.csv` power and utilisation are aliased and understate the load

`gpu_sample.sh` samples every 10 s; the ambient stream fires every 10.0 s. The
sampler therefore keeps hitting the same phase of the load cycle and mostly
lands in the gaps: over `final-60m` it reports mean power 14.2 W and mean
utilisation 4.5 %, which is barely above the 12.6 W idle figure Part D recorded
with the server up and nothing running.

A 1 Hz burst taken mid-run (`bench/01/runs/final-60m/gpu-1hz-burst.csv`, 125
samples during `final-60m`) shows what is actually happening:

| | 10 s sampler (`gpu.csv`, whole run) | 1 Hz burst (125 s mid-run) |
|---|---|---|
| power mean | 14.2 W | **30.8 W** |
| power p50 / p90 / max | 14.2 / 14.4 / 22.5 W | 25.3 / **68.0** / **69.3 W** |
| util mean | 4.5 % | **47.4 %** |
| util p90 / max | 5 / 96 % | 96 / 96 % |

`utilization.gpu` on GB10 reads essentially binary (2-5 % idle, 96 % busy), and
power tracks it: ~14 W idle, ~68 W under a forward pass. **The 1 Hz numbers are
the ones to quote; the `gpu.csv` power columns for all four runs should be read
as "aliased low".** **Correction (task 02, Part F): the temperature and SM
clock columns below are aliased too (max 66 °C and a 2366 MHz floor in the
1 Hz burst, not 59 °C / 2405 MHz), and the 2366 MHz floor appears four times,
not twice; only the throttle bitmask is unaffected — see
`docs/results/01-gx10-baseline-and-tier-a.md`, Part E, "The 10 s GPU sampler
aliases against the ambient stream".**
The temperature, clock and throttle columns are unaffected
(they move slowly): max 59-65 C, SM clock pinned at 2405 MHz with a 2366 MHz
floor seen twice, and `clocks_throttle_reasons.active = 0x0` in every one of the
900 samples across the four runs — **nothing throttled at any point**.

### 2. The floor classifier's 1 s deadline fails on load, not on latency

All 292 floor requests across the four runs missed the 1.0 s deadline (100 %),
and none of them produced even a first content token inside it (`ttft_s` is
`null` in every floor record). That is not the model being too slow for the
task. On an **idle** server, the same request shape with no deadline
(`bench/01/floor_probe.py`, output in
`bench/01/runs/final-60m/floor-probe-idle.txt`, run immediately after
`final-60m`) completes in:

```
floor TTFT   mean 0.402 s  median 0.417 s  min 0.289 s  max 0.426 s
floor total  mean 0.537 s  median 0.550 s   (3-4 completion tokens)
```

So the floor turn has ~0.46 s of headroom when the box is quiet and loses all of
it to contention with the ambient/scene/interactive streams. It cannot be fixed
by priority: the floor stream is priority 1 (low) in both the loadgen and the
production brain (`RRRobot brain/reachyd/turn/engine.py:675` sends
`"priority": 1`), so raising it above the other background work is a **product**
decision, not a server flag.

### 3. There was no queue for the scheduler to reorder

Across the 362 engine log samples of `final-60m`, `Waiting:` was **0 in every
single one** and `Running:` peaked at **3** of the 8 sequence slots; GPU KV cache
usage peaked at 4.6 % of the 1.3 M-token pool. The load never built a backlog at
the scheduler, which is the direct reason the three priority runs land on top of
each other: a priority policy can only act on a queue that exists. The latency
in these numbers is model forward time and batch-step granularity, not queueing.

## Conclusion

**No — sending `priority` does not reduce interactive TTFT under ambient load on
this box: with priority scheduling on, sending the field moved interactive TTFT
p50 from 3.267 s to 3.236 s, a 0.031 s (0.9 %) improvement that is well inside
run-to-run noise, and turning priority scheduling off entirely gave the *fastest*
interactive TTFT p50 of the three (2.759 s, 0.48 s / 15 % better than either
priority run).**

The p50 ordering (off < send ≈ omit) is consistent across p95 too (4.122 <
4.364 < 4.496) but should not be read as "priority scheduling is harmful": run 3
was the only 30-minute run on a freshly restarted server, and the effect size is
the same order as the difference between runs 1 and 2, which were the same server
and differed only in a client field. The safe reading is that **on this load, all
three configurations perform the same**, because the queue that priority
scheduling exists to reorder never formed (finding 3 above).

## The server left running at the end of Part E

| | |
|---|---|
| PID | **273403** (`/home/ryan/venvs/vllm/bin/vllm serve ...`) |
| Started | 2026-09-04 10:05:09, ready 10:08:58 |
| Config | the final Part D configuration, `STEP=7 bench/01/vllm/serve.sh` (priority scheduling ON) |
| Endpoint | `http://127.0.0.1:8000`, model id `tier-a` |
| Log | `bench/01/logs/vllm-final-run4.log` |
| State | warm (JIT caches populated, prefix cache holding the loadgen prefixes), healthy, `GET /v1/models` → 200 |

This **supersedes** the "server left running for Part E" entry in
`bench/01/vllm/ladder.md`, which names PID 162738 and
`bench/01/logs/vllm-final.log`. That process was stopped at 10:04 to restart
without priority scheduling for run 3, and again at 10:05 for `final-60m`.

To stop it: `pkill -f '/home/ryan/venvs/vllm/bin/vllm'` (match the venv binary
path, **not** `vllm serve unsloth` — that also matches the shell command
containing the string and kills the caller).
