# Task 02 Part D — run comparison

Three `bench/02/loadgen.py` runs against the two vLLM servers on `gx10-1`
(GB10, sm_121), 2026-09-04, back to back, no restart of either server at any
point. Every number below is copied from `<run>/summary.json` (written by
`loadgen.py`) and `<run>/gpu.csv` (written by `bench/02/gpu_sample.sh` at
**1 Hz**), except the two rows marked "recomputed from requests.jsonl".
Regenerate the tables with:

```bash
/home/ryan/venvs/vllm/bin/python bench/02/compare_runs.py \
    bench/02/runs/all-on-a-30m bench/02/runs/split-30m \
    --final bench/02/runs/split-60m \
    --floor-dist bench/02/runs/all-on-a-30m \
    > body.md          # the prose here is hand-written
```

`bench/01/compare_runs.py` still reads these `summary.json` files (Tier A's
metrics stay at the top level in task 01's shape) but cannot see the split:
per-stream target, Tier B's TTFT and prefix cache, the 1 Hz power
percentiles, or a floor miss rate at a deadline other than the one the run
used. `bench/02/compare_runs.py` is that script.

## Server configuration — unchanged across all three runs

| | Tier A | Tier B |
|---|---|---|
| PID | **604376** | **605850** |
| Endpoint / model id | `http://127.0.0.1:8000`, `tier-a` | `http://127.0.0.1:8004`, `tier-b` |
| Repo @ revision | `unsloth/Qwen3.8-27B-NVFP4` @ `57926baca9a82b4d6906b43f2750d55315f5b10f` | `Qwen/Qwen3.5-4B` @ `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` |
| `--gpu-memory-utilization` | 0.50 | 0.20 |
| `--max-model-len` / `--max-num-seqs` | 65536 / 8 | 16384 / 8 |
| Speculator | MTP, `num_speculative_tokens: 3` | none |
| Log | `bench/02/logs/vllm-a-simul.log` | `bench/02/logs/vllm-b-final.log` |

Both launched from `bench/01/vllm/serve.sh` (Tier A, `GPU_MEM_UTIL=0.50
STEP=7`) and `bench/02/vllm-b/serve.sh` (Tier B, `GPU_MEM_UTIL=0.20 STEP=7`);
the full commands are in `docs/results/02-tier-b-and-floor-deadline.md`
Parts A and B. vLLM 0.28.0 in `/home/ryan/venvs/vllm`, driver 580.173.02 /
CUDA 13.0.

Before each run, both `/health` endpoints were checked for 200 and
`bench/01/warmup.py` was run against **each** server
(`VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b` for Tier B); the three
warm-up replies per server are in `<run>/warmup-a.txt` and
`<run>/warmup-b.txt`. `--priority-mode send` and thinking off on all four
streams in every run, as in task 01.

## One deliberate difference in the control run

`all-on-a-30m` was run with **`--floor-deadline 30`**, the other two with the
default 1.0 s. The brief asks this run for "the full distribution of floor
TTFT and total so we know what deadline Tier A alone would pass", and at the
1.0 s deadline the client aborts every floor fire at 1.0 s: `ttft_s` is
`null` in every record and there is no distribution to take (that is exactly
what task 01's four runs recorded — 292 of 292 nulls). With the deadline
moved out of the way the fires complete, and the 1.0 s miss rate is
recomputed from the same records, which is the "floor misses at 1.0 s" row
below. The cost is that Tier A does ~24 extra decode tokens per floor fire
(58 fires in 30 minutes) that the truncated version would have thrown away,
so the control run carries a *slightly heavier* load than task 01's — which
biases the interactive comparison in the split's favour, and the split still
lost it.

## The three runs, side by side

| run | started -> ended (ISO, box clock = UTC) | client |
|---|---|---|
| `all-on-a-30m` | 2026-09-04T17:30:36.435+00:00 -> 2026-09-04T18:00:36.447+00:00 (1800 s) | `--priority-mode send --duration 1800 --floor-deadline 30` (no tier-b flags) |
| `split-30m` | 2026-09-04T18:04:16.796+00:00 -> 2026-09-04T18:34:16.819+00:00 (1800 s) | `--priority-mode send --duration 1800 --floor-deadline 1`, --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b |
| `split-60m` | 2026-09-04T18:37:00.571+00:00 -> 2026-09-04T19:37:00.592+00:00 (3600 s) | `--priority-mode send --duration 3600 --floor-deadline 1`, --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b |

| metric | all-on-a-30m | split-30m | split-60m |
|---|---|---|---|
| routing (interactive / ambient / scene / floor) | tier-a / tier-a / tier-a / tier-a | tier-a / tier-b / tier-b / tier-b | tier-a / tier-b / tier-b / tier-b |
| floor deadline used by the client (s) | 30.0 | 1.0 | 1.0 |
| interactive TTFT p50 (s) | 3.271 | 4.904 | 4.874 |
| interactive TTFT p95 (s) | 4.545 | 5.030 | 5.057 |
| interactive TTFT warm p50 (s) | 3.271 | 4.904 | 4.874 |
| interactive TTFT warm p95 (s) | 4.545 | 5.030 | 5.057 |
| interactive decode p50 (tok/s) | 13.99 | 12.04 | 10.50 |
| interactive total p50 (s) | 6.412 | 8.074 | 8.224 |
| ambient TTFT p50 (s) [target] | 1.838 [tier-a] | 0.378 [tier-b] | 0.378 [tier-b] |
| scene TTFT p50 (s) [target] | 2.099 [tier-a] | 0.381 [tier-b] | 0.379 [tier-b] |
| floor TTFT p50 (s) [target] | 2.488 [tier-a] | 0.475 [tier-b] | 0.462 [tier-b] |
| floor TTFT p95 (s) | 2.740 | 0.607 | 0.621 |
| floor timeouts at the run's own deadline (count / of / rate) | 0 / 58 / 0.0 % | 0 / 58 / 0.0 % | 0 / 118 / 0.0 % |
| floor misses at 1.0 s (recomputed from requests.jsonl) | 58 / 58 / 100.0 % | 0 / 58 / 0.0 % | 0 / 118 / 0.0 % |
| requests (total / scored) | 390 / 377 | 390 / 377 | 780 / 767 |
| errors (non-timeout) | 0 | 0 | 0 |
| timeouts | 0 | 0 | 0 |
| interactive prompt_tokens p50 | 15324 | 15324 | 15326 |
| interactive cached_tokens p50 | 11200 | 11200 | 11200 |
| prefix cache hit rate, Tier A (hits / queries) | 0.5048 (960000 / 1901793) | 0.7328 (673600 / 919275) | 0.7309 (1344000 / 1838788) |
| prefix cache hit rate, Tier B (hits / queries) | n/a | 0.6255 (614592 / 982518) | 0.6287 (1235520 / 1965259) |
| MTP acceptance rate on Tier A | 0.7319 | 0.4962 | 0.4785 |
| MTP accepted / drafted on Tier A | 11921 / 16287 | 1380 / 2781 | 2785 / 5820 |
| preemptions (Tier A / Tier B) | 0 / n/a | 0 / 0 | 0 / 0 |
| GPU power mean / p50 / p90 / max (W), 1 Hz | 31.9 / 23.4 / 65.6 / 71.0 | 25.1 / 22.3 / 46.2 / 62.0 | 25.9 / 23.6 / 47.1 / 56.8 |
| GPU util mean / p90 (%) | 52.6 / 96 | 50.5 / 96 | 49.4 / 96 |
| GPU temp max (C) | 70 | 63 | 67 |
| SM clock min / mean (MHz) | 2366 / 2406 | 2379 / 2402 | 2372 / 2404 |
| throttle reasons seen | 0x0000000000000000 | 0x0000000000000000 | 0x0000000000000000 |
| MemAvailable min (GiB) | 20.1 | 20.1 | 20.4 |
| gpu.csv rows / median sample interval (s) | 1860 / 1.00 | 1860 / 1.00 | 3660 / 1.00 |

### Floor distribution — `all-on-a-30m`

Floor stream, post-warm-up records from `bench/02/runs/all-on-a-30m/requests.jsonl` (58 fires, 58 with a first content token, client deadline 30 s).

| statistic | floor TTFT (s) | floor total (s) |
|---|---|---|
| p50 | 2.488 | 2.630 |
| p90 | 2.703 | 2.854 |
| p95 | 2.740 | 2.889 |
| p99 | 2.866 | 3.017 |
| max | 2.942 | 3.094 |
| min | 2.080 | 2.219 |
| mean | 2.424 | 2.568 |

| deadline (s) | misses | of | miss rate | passes at 95 % |
|---|---|---|---|---|
| 1.0 | 58 | 58 | 100.0 % | no |
| 1.5 | 58 | 58 | 100.0 % | no |
| 2.0 | 58 | 58 | 100.0 % | no |
| 2.5 | 29 | 58 | 50.0 % | no |
| 3.0 | 0 | 58 | 0.0 % | yes |

Smallest deadline this run would have passed at 95 %: **2.740 s** (the p95 of floor TTFT; at that deadline 5 % of fires miss by definition).

## `free -h` at minute 30 of each run

From `<run>/snapshot-min30.txt`, taken by the run driver while the load was
still running (minute 29 of the two 30-minute runs, minute 30 of `split-60m`),
alongside `nvidia-smi` and both servers' `/metrics` filtered to
`prefix_cache|spec_decode|preempt|num_requests`.

| run | snapshot at | used | free | buff/cache | available | swap used |
|---|---|---|---|---|---|---|
| `all-on-a-30m` | 2026-09-04T17:59:36 | 100 Gi | 1.7 Gi | 20 Gi | 21 Gi | 1.3 Gi |
| `split-30m` | 2026-09-04T18:33:16 | 101 Gi | 1.6 Gi | 20 Gi | 20 Gi | 1.3 Gi |
| `split-60m` | 2026-09-04T19:07:00 | 100 Gi | 1.9 Gi | 20 Gi | 20 Gi | 1.3 Gi |

Memory did not grow over the three runs (2 h 6 min of continuous load with
two engines resident) and swap never moved off the 1.3 GiB it held before
they started. `nvidia-smi` still reports `memory.used` as `Not Supported` on
GB10, so `free -h` is the only real memory figure.

## Server logs during `split-60m`

`bench/02/runs/split-60m/server-log-watch.txt`, over the lines each server
wrote during the run (812 lines on Tier A, 1,172 on Tier B):

```
tail -n +1334 bench/02/logs/vllm-a-simul.log | grep -inE 'error|traceback|out of memory|oom|cuda error|abort|exception|restart|preempt'
  -> (no matches)
tail -n +746  bench/02/logs/vllm-b-final.log | grep -inE 'error|traceback|out of memory|oom|cuda error|abort|exception|restart|preempt'
  -> (no matches)
```

The same grep is clean for the other two runs
(`bench/02/runs/<run>/server-log-watch.txt`). No restart, no OOM, no
preemption on either server in any of the three runs.

## The 1 Hz sampler, and what task 01's 10 s cadence hid

Every `gpu.csv` here is 1 Hz: 1,860 / 1,860 / 3,660 data rows for 1,800 /
1,800 / 3,600 seconds of sampling plus the 60 s tail, median sample interval
1.00 s in all three.

| | task 01 `final-60m`, 10 s | task 02 `all-on-a-30m`, 1 Hz | task 02 `split-60m`, 1 Hz |
|---|---|---|---|
| power mean | 14.2 W | **31.9 W** | **25.9 W** |
| power p50 / p90 / max | 14.2 / 14.4 / 22.5 W | 23.4 / 65.6 / 71.0 W | 23.6 / 47.1 / 56.8 W |
| util mean | 4.5 % | **52.6 %** | **49.4 %** |
| temp max | 59 °C | 70 °C | 67 °C |
| SM clock min | 2405 MHz | 2366 MHz | 2372 MHz |

Idle reference with both servers up and receiving nothing: **10.89 W**
(`bench/02/vllm-b/idle-both-1hz.csv`, Part B). `utilization.gpu` on this box
is effectively binary — 2-5 % between forward passes, 96 % during one — so
the mean is a duty cycle, not a load level, and the p90 is the number that
says what a forward pass costs. Nothing throttled: the bitmask is
`0x0000000000000000` in all 7,380 samples.

## What the tables say

### 1. Tier B fixes the floor deadline outright

0 of 118 floor fires missed 1.0 s in `split-60m` and 0 of 58 in `split-30m`,
against 58 of 58 in `all-on-a-30m` (and 292 of 292 across task 01's four
runs). Floor TTFT p50 fell from 2.488 s on Tier A to 0.462 s on Tier B, p95
from 2.740 s to 0.621 s — the deadline now has 0.38 s of headroom at p95
instead of missing by 1.7 s. Ambient and scene improve by the same factor
(1.838 → 0.378 s and 2.099 → 0.379 s).

### 2. It costs the interactive turn 1.6 s, and the cause is the second process

Interactive TTFT p50 went **3.271 s → 4.874 s (+1.603 s, +49 %)** even though
Tier A now serves one stream instead of four, and decode fell 13.99 → 10.50
tok/s. Neither engine ever queued: over `split-60m`, Tier A logged
`Waiting: 0` in all 331 engine samples with `Running:` never above 1, and
Tier B `Waiting: 0` in all 360 with `Running:` never above 2. (An earlier
370 / 391 here counted a wider line window than the run; the counts above are
`bench/02/part_d_addendum.py` section 1(b)'s, taken over the `summary.json`
window.)

`bench/02/contention_probe.py` isolates it. Two phases against the same two
warm servers, Tier A carrying **only** the interactive stream in both, fires
30 s apart as in the runs (`bench/02/runs/contention-probe.txt`):

| phase | Tier B | interactive TTFT at Tier A |
|---|---|---|
| A | idle | 2.344 / 2.345 / 2.329 / 2.349 / 2.335 s — **median 2.344 s** |
| B | carrying the split runs' ambient + scene + floor load | 4.756 / 4.788 / 4.730 / 4.999 / 4.922 s — **median 4.788 s** |

`+2.445 s, +104 %` from Tier B's traffic alone, and phase B reproduces
`split-60m`'s 4.874 s p50 to within 0.09 s. So the ordering on this box is:

| Tier A carries | Tier B | interactive TTFT p50 |
|---|---|---|
| interactive only | idle | 2.344 s (probe phase A) |
| all four streams | idle | 3.271 s (`all-on-a-30m`) |
| interactive only | loaded | 4.874 s (`split-60m`), 4.788 s (probe phase B) |

Two vLLM processes on one GB10 time-slice the GPU: there is no MPS and no
MIG here, so Tier B's forward passes preempt Tier A's 15.3k-token prefill
rather than batching with it. Inside one engine the same work is *cheaper*,
because the scheduler batches the background prompts into Tier A's own steps.
The MTP acceptance rate on Tier A falling 0.7319 → 0.4785 is the same effect
seen from the decode side: with the interactive stream alone in the batch and
the GPU shared, fewer drafted tokens survive verification.

An earlier probe run at a 10 s interactive cadence and only 12 s of Tier B
settle time gave a smaller delta (+0.978 s, median 3.323 s) and is kept in
the same file above the 30 s one; the 30 s numbers are the ones that match
the runs' cadence.

### 3. Prefix caching moved in opposite directions on the two servers

Tier A's hit rate rose 0.5048 → 0.7309 once it served only the 16k
interactive prefix (11,200 of 15,326 prompt tokens cached, p50). Tier B holds
0.6255-0.6287 on the ambient and scene prefixes, and now caches 3,168 of
4,761 ambient prompt tokens and 528 scene tokens that on Tier A were
uncached, which is part of why its TTFT is so much lower.

## Wall watts (Ryan's meter — physical step, not done by this session)

`split-60m` started at **2026-09-04T18:37:00.571+00:00** (loadgen's own
`config.started`; the sampler's first row is 18:36:59). Minute 10 is
**18:47:00** and minute 30 is **19:07:00** on the box clock, which is UTC.
Look any reading up in the 1 Hz sampler with the second it was taken:

```bash
grep '^2026-09-04T19:07:0' bench/02/runs/split-60m/gpu.csv
```

| when (ISO, box clock) | wall watts (meter) | `gpu.csv` GPU-domain W at that second |
|---|---|---|
| minute 10 — 2026-09-04T18:47:00 | ______ W | 14.34 W (18:47:01 → 56.80 W) |
| minute 30 — 2026-09-04T19:07:00 | ______ W | 14.25 W (19:07:01 → 54.26 W) |
| ______ (any other reading) | ______ W | ______ W |
| ______ (any other reading) | ______ W | ______ W |

**Read the GPU-domain column with the duty cycle in mind.** At 1 Hz this load
alternates between ~14 W between forward passes and 47-57 W during one, so a
single second is a coin toss; the honest comparison for a wall reading is the
local mean. Around minute 10: mean **25.95 W** over ±15 s, **26.17 W** over
±60 s. Around minute 30: **25.02 W** over ±15 s, **25.84 W** over ±60 s
(computed from `bench/02/runs/split-60m/gpu.csv`).

## The servers left running at the end of Part D

| | Tier A | Tier B |
|---|---|---|
| PID | **604376** | **605850** |
| Endpoint / model | `http://127.0.0.1:8000`, `tier-a` | `http://127.0.0.1:8004`, `tier-b` |
| State | warm, `/health` 200 | warm, `/health` 200 |

Neither was restarted at any point during Part D. To stop one, kill it **by
PID**; do not `pkill -f '/home/ryan/venvs/vllm/bin/vllm'` from a shell whose
own command line contains that string.
