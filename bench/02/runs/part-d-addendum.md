# Part D addendum — Tier B busy fraction, per-stream cost, uncached prompt tokens

Analysis only, over data already written by Part D. No server was touched and no load was generated. Everything below is produced by

```bash
/home/ryan/venvs/vllm/bin/python bench/02/part_d_addendum.py \
    > bench/02/runs/part-d-addendum.md
```

Window: `split-60m`, `summary.json → config.started` **2026-09-04T18:37:00.571+00:00**, `duration_s` 3600 s. Engine-log lines are matched inside that window from `bench/02/logs/vllm-b-final.log` and `bench/02/logs/vllm-a-simul.log` (both servers ran throughout; neither was restarted).

## 1. Busy fraction over `split-60m`

**(a) From the client's own records** — union of `[ts, ts+total_s)` over `requests.jsonl`, clipped to the 3,600 s window. `ts` is the moment the request was handed to `httpx`, so this is the client-observed in-flight interval (queue + prefill + decode + HTTP).

| interval set | busy seconds | fraction of the 3,600 s window |
|---|---|---|
| Tier B (ambient + scene + floor), any in flight | 1,689.0 | **46.9 %** |
| Tier A (interactive only) in flight | 1,034.8 | **28.7 %** |
| both in flight at once (overlap) | 896.8 | **24.9 %** |
| either in flight (union of the two) | 1,827.1 | 50.8 % |
| neither (both engines idle) | 1,772.9 | 49.2 % |

Of Tier B's busy time, 53.1 % is spent alongside an interactive turn; of Tier A's, 86.7 % is spent alongside Tier B work.

**(b) From the engine logs and `/metrics`.** vLLM logs one `Running: N reqs, Waiting: M reqs` line every 10 s, so this is a 10 s-cadence instantaneous sample, not a duty cycle: a request shorter than the gap can fall between two samples. The `Avg … throughput` fields on the same line are averaged over the 10 s interval, so "any throughput" is the better interval-coverage estimate of the two.

| | Tier B (`vllm-b-final.log`) | Tier A (`vllm-a-simul.log`) |
|---|---|---|
| log samples in window | 360 | 331 |
| `Running ≥ 1` | 360 = **100.0 %** | 91 = **27.5 %** |
| `Running ≥ 2` | 180 = 50.0 % | 0 = 0.0 % |
| max `Running` / max `Waiting` | 2 / 0 | 1 / 0 |
| non-zero prompt or generation throughput in the 10 s interval | 360 = **100.0 %** | 211 = **63.7 %** |
| max GPU KV cache usage | 3.9 % | 3.2 % |

**The Tier B column of that table is an aliasing artifact and should not be read as a duty cycle.** vLLM's stat logger fires every 10 s, and over this window every one of its Tier B lines lands at second 1 or 2 of each 10 s decade — the same 10 s grid the `ambient` stream fires on, about 0.4 s after each ambient request is sent. Ambient's p50 duration is 2.46 s, so an ambient fire is in flight at *every* sampling instant, and `scene` (every 20 s) is in flight at exactly every other one: hence 100.0 % at `Running ≥ 1` and exactly 50.0 % at `Running ≥ 2` (180 samples at `Running: 2` and 180 at `Running: 1`, and not one at `Running: 0`). Tier A is not phase-locked in the same way (interactive every 30 s against a 10 s logger) and its 27.5 % agrees with the client-side 28.7 %. **The client-side union in (a) is the unbiased number for Tier B.**

A third, engine-independent view: of the 3,600 1 Hz `nvidia-smi` rows in `gpu.csv` inside the window, 3,599 = **100.0 %** report non-zero SM utilisation and 1,811 = 50.3 % report ≥ 50 %. That is the whole GPU, both engines together, against the 50.8 % "either in flight" figure from the client records.

```bash
grep -oE 'Running: [0-9]+ reqs, Waiting: [0-9]+ reqs' \
    bench/02/logs/vllm-b-final.log   # over the split-60m line window
```

`/metrics` deltas over the same window (first and last `# ==== loadgen sample target=… ====` block inside it, 30 s scrape period, from `bench/02/runs/split-60m/metrics.prom.gz`). `request_inference_time_seconds_sum` is vLLM's own per-request server-side inference time (prefill + decode, queue excluded), summed over completed requests, so it is an *occupancy* figure: it can exceed wall time when requests run concurrently. `iteration_tokens_total_count` counts scheduler steps that carried tokens, i.e. steps in which the engine had work.

| `/metrics` delta over the window | Tier B | Tier A |
|---|---|---|
| samples used / span | 121 / 3600 s | 121 / 3600 s |
| requests completed (`request_inference_time_seconds_count`) | 660 | 120 |
| inference time sum (s) | 2,308.4 = **64.1 %** of wall | 1,029.5 = **28.6 %** of wall |
|   of which prefill (s) | 299.2 | 580.2 |
|   of which decode (s) | 2,009.2 | 449.3 |
| queue time sum (s) | 0.011 | 0.005 |
| engine steps with tokens (`iteration_tokens_total_count`) | 21,707 (6.03/s) | 2,060 (0.57/s) |
| tokens through those steps (`iteration_tokens_total_sum`) | 759,234 | 499,471 |
| prompt / generation tokens | 1,965,259 / 29,495 | 1,838,788 / 4,683 |

Tier A's server-side inference sum, 1,029.5 s over 120 completed requests, agrees with the client-side union of 1,034.8 s to within 0.51 % — Tier A never ran two requests at once, so occupancy and wall time coincide there. Its mean prefill time, 4.84 s per interactive turn, is the bulk of the 4.874 s TTFT p50. On Tier B the two diverge — 2,308.4 s of occupancy against 1,689.0 s of wall time — because it runs up to two requests concurrently, and its cost is decode (2,009 s), not prefill (299 s).

```bash
zgrep -n '^# ==== loadgen sample' bench/02/runs/split-60m/metrics.prom.gz | head
# the deltas themselves are taken by bench/02/part_d_addendum.py
```

## 2. Per Tier B stream, `split-60m`

All fires in the window (60 minutes) for the count and the rate; the 60 s warm-up is excluded from the percentiles, as everywhere else in Part D. "GPU-busy s/min" is `sum(total_s) / 60` over **all** fires — the per-request sum, so concurrent fires of the same stream are counted twice; the union column is the same stream's wall-clock footprint with overlap removed.

| stream | fires | fires/min | duration p50 | duration p95 | TTFT p50 | busy s/min (sum) | union s (frac of window) |
|---|---|---|---|---|---|---|---|
| `ambient` | 360 (354 scored) | 6.00 | 2.458 s | 5.747 s | 0.378 s | 19.92 s | 1,195 s (33.2 %) |
| `scene` | 180 (177 scored) | 3.00 | 4.131 s | 9.414 s | 0.379 s | 17.39 s | 1,044 s (29.0 %) |
| `floor` | 120 (118 scored) | 2.00 | 0.772 s | 0.940 s | 0.462 s | 1.58 s | 95 s (2.6 %) |
| **all three** | 660 | 11.00 | — | — | — | 38.90 s | 1,689 s (46.9 %) |

## 3. Uncached prompt tokens per interactive turn

`prompt_tokens − cached_tokens` per record. Both fields are present in every scored interactive record of all three runs (`cached_tokens` comes from the server's `usage.prompt_tokens_details.cached_tokens`; `loadgen.py` line 1189-1194), so nothing here is derived from `/metrics`. Prefill rate is `(prompt_tokens − cached_tokens) / ttft_s` computed per request, then the p50 of those — not a ratio of p50s, and it charges the whole TTFT (queue, contention and the first decode step included) to the prefill, so it is a lower bound on the engine's prefill throughput.

| run | turns | prompt p50 | cached p50 | **uncached p50** | **uncached p95** | uncached min-max | TTFT p50 | prefill rate p50 | prefill rate p95 |
|---|---|---|---|---|---|---|---|---|---|
| `all-on-a-30m` | 58 | 15,324 | 11,200 | **4,124** | **4,162** | 4,080-4,168 | 3.271 s | 1259 tok/s | 1486 tok/s |
| `split-30m` | 58 | 15,324 | 11,200 | **4,124** | **4,162** | 4,080-4,168 | 4.904 s | 842 tok/s | 857 tok/s |
| `split-60m` | 118 | 15,326 | 11,200 | **4,126** | **4,158** | 4,080-4,168 | 4.874 s | 846 tok/s | 861 tok/s |

(0 scored interactive records across the three runs were missing `prompt_tokens` or `cached_tokens`.)

Cross-check against Tier A's `/metrics` over each run — `prompt_tokens_total` is every prompt token the engine was handed on that server (all four streams in `all-on-a-30m`, interactive only in the split runs) and `prompt_tokens_cached_total` the part served from the prefix cache:

| run | Tier A prompt tokens | cached | uncached | uncached share |
|---|---|---|---|---|
| `all-on-a-30m` | 1,901,793 | 960,000 | 941,793 | 49.5 % |
| `split-30m` | 919,275 | 673,600 | 245,675 | 26.7 % |
| `split-60m` | 1,838,788 | 1,344,000 | 494,788 | 26.9 % |

## 4. Which Tier B fire each interactive turn ran into

| interactive turns in `split-60m` (post-warm-up, scored) | n | share |
|---|---|---|
| total | 118 | 100 % |
| overlapped at least one `ambient` fire | 118 | 100.0 % |
| overlapped at least one `scene` fire | 59 | 50.0 % |
| overlapped at least one `floor` fire | 118 | 100.0 % |
| overlapped any Tier B fire | 118 | 100.0 % |
| overlapped nothing on Tier B | 0 | 0.0 % |

Interactive TTFT p50 split by what the turn ran into (whole turn `[ts, ts+total_s)` against each Tier B stream's merged in-flight intervals):

| bucket | n | TTFT p50 | TTFT p95 |
|---|---|---|---|
| overlapped a `scene` fire | 59 | 4.857 s | 5.019 s |
| overlapped only `ambient` and/or `floor` | 59 | 4.899 s | 5.062 s |
| no Tier B overlap | 0 | — | — |

Restricting the overlap test to the pre-first-token part of the turn `[ts, ts+ttft_s)` — the only window that can move TTFT — gives the **identical** three buckets and the identical percentiles, because the 4.87 s TTFT already spans an ambient and a floor fire on its own.

Asked continuously instead of yes/no: **the fraction of each interactive turn's TTFT window during which something was in flight on Tier B is 99.9 % at its minimum over all 118 turns** (p50 100.0 %). Tier B was never idle for any part of any interactive prefill, which is why the yes/no cut has no control group. The `scene` share of that same window has a real spread — p05 0.0 %, p50 50.0 %, p95 100.0 % — so that is the cut with signal in it:

| `scene` share of the TTFT window | n | TTFT p50 | TTFT p95 |
|---|---|---|---|
| at or below the median (50.0 %) | 59 | 4.899 s | 5.062 s |
| above the median | 59 | 4.857 s | 5.019 s |

