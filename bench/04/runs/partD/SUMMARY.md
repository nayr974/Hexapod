# Task 04 Part D — the contention measurement

What a streaming STT session costs the interactive turn, measured on `gx10-1`
on 2026-09-05 between 13:28 and 14:37 UTC (the box's clock is UTC). Neither
vLLM tier was restarted or reconfigured: **Tier A PID 2167803** (`:8000`,
`tier-a`, no speculator, `gmu 0.50`, up 7 h 33 m at the first run) and
**Tier B PID 1176880** (`:8004`, `tier-b`) served `/health` 200 before every
arm and were both still up at the end. No `sudo`, no system Python, and no
file under `bench/04/adapters/` or `bench/04/engines/` was touched.

## Method

Both tiers were warmed once before the first run with task 01's warm-up
(`bench/04/runs/partD/warmup-{a,b}.txt`):

```
/home/ryan/venvs/vllm/bin/python bench/01/warmup.py
VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b /home/ryan/venvs/vllm/bin/python bench/01/warmup.py
```

Then, per engine, `bench/04/runs/partD/run_part_d.sh <engine> [label]`:

1. **`with-stt`** — box state to `box-before.txt`, `bench/04/gpu_sample.sh` at
   1 Hz to `gpu.csv`, then the STT harness looping the manifest:

   ```
   python3 bench/04/stream_feed.py --engine <e> \
       --manifest bench/04/corpus/manifest.tsv --gap 1.0 \
       --out bench/04/runs/partD/<label>/with-stt/stt
   ```

   After its **first 5 utterances**, the task 03 r6 load for 600 s:

   ```
   /home/ryan/venvs/vllm/bin/python bench/03/loadgen.py --model tier-a \
       --route ambient=a --route scene=a --route floor=b \
       --interactive-tail-tokens 500 --align-prefix 1600 --priority-mode send \
       --duration 600 --floor-deadline 30 \
       --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b \
       --out bench/04/runs/partD/<label>/with-stt/load
   ```

   The STT loop is stopped when the load finishes; box state to `box-after.txt`.
2. **60 s idle.**
3. **`no-stt`** — the identical 600 s load with no STT process alive, sampler
   on, box state either side.

`bench/04/runs/partD/analyze.py` derives every number below from the raw
`load/summary.json`, `gpu.csv` and `stt/utterances.jsonl`, using the same
linear-interpolated `pct()` as `loadgen.py` and `stream_feed.py`, so these
percentiles are the same statistic as task 02's, task 03's and Part C's.
GPU and STT figures are computed **over the load window only** (the ISO
interval in each arm's `times.txt`), so the two arms cover equal work.
The STT engine's own latency is over the utterances whose feed started inside
that window. Raw JSON: `analysis.json`.

## Runs

| label | engine | with-stt load window (UTC) | no-stt load window (UTC) |
|---|---|---|---|
| `parakeet_stream-run1` | `parakeet_stream` | 13:29:18 → 13:39:18 | 13:40:24 → 13:50:25 |
| `nemo_speech_stream` | `nemo_speech_stream` | 13:52:33 → 14:02:33 | 14:03:39 → 14:13:40 |
| `parakeet_stream` | `parakeet_stream` | 14:16:14 → 14:26:14 | 14:27:20 → 14:37:21 |

**Why `parakeet_stream` was run twice.** The first run of the session
(`-run1`) was the only arm in which Tier A's **ambient** prefix was still
cold: its `with-stt` arm reports prefix hit rate **0.7545** and ambient
`cachedP50` 3136 / `uncachedP50` 1628, while its own `no-stt` control and
every later arm report **0.9145** and 4704 / 60. That is 1568 extra uncached
ambient tokens per fire, 54 fires, in the with-STT arm only — a real extra
prefill load that is not the STT engine. `-run1` is kept in full and is the
closest reproduction of task 03 r8's server state, but the **headline
`parakeet_stream` row is the rerun**, whose two arms match on every prompt
column (`interactive` 15010/14112/898, `ambient` 4764/4704/60, `scene`
1043/0/1043, `floor` 527/0/502) and on hit rate. The `nemo_speech_stream`
pair was already matched and was not rerun.

## The table

Latencies in seconds. GPU power in watts, MemAvailable in GiB, both over the
load window. `stt final` is the STT engine's own final-transcript latency
under the LLM load.

| engine | arm | interactive TTFT p50 | interactive TTFT p95 | floor TTFT p50 | floor TTFT p95 | interactive decode p50 tok/s | GPU power mean / p90 | GPU util mean % | MemAvailable min | errors / timeouts |
|---|---|---|---|---|---|---|---|---|---|---|
| **`parakeet_stream`** | with-stt | **0.810** | 1.002 | 0.226 | **0.245** | 8.24 | 23.5 / 29.1 | 66.2 | 35.8 | 0 / 0 |
| | no-stt | **0.742** | 0.894 | 0.220 | **0.233** | 9.25 | 21.9 / 29.8 | 59.8 | 38.2 | 0 / 0 |
| | **delta** | **+0.068 (+9.2 %)** | +0.108 (+12.1 %) | +0.006 | **+0.012 (+5.1 %)** | −1.01 | +1.6 / −0.7 | +6.4 | −2.3 | — |
| **`nemo_speech_stream`** | with-stt | **0.774** | 1.108 | 0.226 | **0.250** | 9.08 | 23.1 / 30.1 | 62.4 | 37.1 | 0 / 0 |
| | no-stt | **0.740** | 0.910 | 0.221 | **0.233** | 9.15 | 22.0 / 28.9 | 58.5 | 38.3 | 0 / 0 |
| | **delta** | **+0.034 (+4.6 %)** | +0.198 (+21.8 %) | +0.005 | **+0.017 (+7.3 %)** | −0.07 | +1.1 / +1.2 | +3.9 | −1.2 | — |
| `parakeet_stream-run1` | with-stt *(ambient prefix cold)* | 0.997 | 1.328 | 0.208 | 0.254 | 7.61 | 27.6 / 48.4 | 72.6 | 35.8 | 0 / 0 |
| | no-stt | 0.752 | 1.023 | 0.225 | 0.238 | 9.47 | 22.0 / 29.8 | 60.3 | 38.3 | 0 / 0 |

Every arm: 18 interactive turns, 54 ambient, 27 scene, 18 floor, 130 requests
(117 scored), **0 errors, 0 timeouts, 0 floor deadline misses** out of 18
against the 30 s deadline, and 0 vLLM preemptions on either tier.

### The STT engine's own latency, with the LLM load and without

`stt-alone` is Part C's full-manifest pass, cited from
`bench/04/runs/<engine>/summary.json` and **not rerun**.

| engine | final p50 / p95 **with** the LLM load | final p50 / p95 **alone** (Part C) | ratio p50 | utterances in window / fed | errors |
|---|---|---|---|---|---|
| `parakeet_stream` | **0.230 / 0.413** s (max 0.550) | 0.016 / 0.029 s (n=200) | **14.0×** | 61 / 66 | 0 |
| `nemo_speech_stream` | **0.033 / 0.049** s (max 0.089) | 0.013 / 0.015 s (n=200) | **2.5×** | 63 / 68 | 0 |

`parakeet_stream-run1` measured 0.231 / 0.429 s over 60 utterances — within
1 ms of the rerun at p50, so this number is reproducible and is **not** the
part affected by the prefix-cache confound.

Neither pass reached the end of the 200-utterance manifest inside the 600 s
load, so no restart-from-the-top was needed; the loop ran exactly one pass in
each with-STT arm.

**Real-time feed pacing degrades too**, and by much more for parakeet.cpp.
The harness feeds 80 ms chunks at wall-clock pace; `feed_overrun_s` is its own
pacing error:

| engine | feed overrun p95 under load | per-utterance chunk-late p95, 95th of | partial latency p50 / p95 |
|---|---|---|---|
| `parakeet_stream` | 0.208 s | 0.302 s | −0.000 / −0.000 s |
| `nemo_speech_stream` | 0.017 s | 0.108 s | −0.000 / −0.000 s |

Both adapters are synchronous C ABIs, so a partial's latency is compute only
and stays at the Part C value (negative by tens of microseconds — the model's
lookahead, as Part C's table notes). The cost lands instead on the **final**
and on the feed's ability to keep real time: parakeet.cpp's f16 model makes
the single-threaded feed loop run 0.21 s behind a 10 s utterance under load,
where NeMo-Speech.cpp's q8_0 stays within 17 ms.

## Comparison with task 03 r8

Task 03's `bench/03/runs/r8-no-spec/summary.txt` — the same r6 load on the
same no-speculator Tier A — reported **interactive TTFT p50 1.013 s, p95
1.570 s, floor p95 0.229 s**.

Both no-STT controls here are ~0.27 s *faster* than r8 (0.742 and 0.740 s),
and the reason is in the metrics, not in the STT: r8 ran with Tier A's ambient
prefix cold — prefix hit rate **0.7545**, ambient `uncachedP50` **1628** —
exactly the state `parakeet_stream-run1`'s with-STT arm reproduced, and that
arm measured **0.997 s**, within 16 ms of r8's 1.013 s. Every arm from
13:40 UTC onward ran at hit rate 0.9145 with ambient `uncachedP50` 60, a
warmer steady state that Tier A reached during this session and held for the
five consecutive load runs that followed. So:

- **r8's 1.013 s is reproduced** (0.997 s) when the server is in r8's cache state.
- **The correct with/without-STT contrast is the matched pair inside each
  engine's own two arms**, not either arm against r8.
- Floor p95 is unchanged against r8 in every arm (0.233–0.254 s vs 0.229 s);
  Tier B is not where the STT contention lands.

## Failures

**None.** No `cudaSetDevice` / `ggml_cuda_init` out-of-memory was seen in any
of the three STT process starts (one per `with-stt` arm), so the retry-once path in
`run_part_d.sh` never fired and there is no verbatim error to record. This is
the failure mode `bench/04/engines/parakeet_cpp/BUILD.md` §5.4 saw six times
during the smoke tests and that `bench/04/engines/nemo_speech/BUILD.md` §3 did
not reproduce; here, with only one extra CUDA context open at a time and no
other candidate session holding the device, it did not occur. Recorded as
"not seen in this window", not as "cannot happen".

parakeet.cpp's teardown abort (`BUILD.md` §5.3) is invisible here as designed:
the adapter's `atexit` hook calls `os._exit(0)` after the JSONL is flushed, and
in any case the loop's `stream_feed.py` is signalled at the end of the load
rather than exiting on its own.

## Files

```
bench/04/runs/partD/
  run_part_d.sh              the driver (both arms, sampler, box state, STT loop, retry)
  analyze.py                 derives every number in this file from the raw output
  analysis.json              its output
  warmup-a.txt warmup-b.txt  the one-time warm-up of both tiers
  <label>/<arm>/box-before.txt box-after.txt times.txt gpu.csv
  <label>/<arm>/load/         loadgen.py's requests.jsonl, metrics.prom.gz, summary.{json,txt}
  <label>/with-stt/stt/       stream_feed.py's utterances.jsonl, hyps.tsv, stream_feed.log
  <label>/with-stt/stt_loop.sh stt_loop.log
  <label>.drive.log
```

Reproduce one engine with
`bash bench/04/runs/partD/run_part_d.sh <engine> [label]` (about 23 minutes),
having warmed both tiers first.
