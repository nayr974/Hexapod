# Part E: twenty text turns over body protocol v1, under the r6 ambient load

Task 08, `docs/tasks/08-brain-slice-1.md` Part E. Procedure and file meanings:
`bench/08/README.md`. Written into `docs/results/08-brain-slice-1.md`,
`## Part E: the measured turn`.

Run on **gx10-1**, 2026-09-06. Everything below is in this directory.

## What ran, and when

| | |
|---|---|
| brain | `BRAIN_PORT=8090 BRAIN_STORE_PATH=bench/08/runs/partE/brain.sqlite BRAIN_PROMPTS_ROOT=prompts uv run brain`, detached under `nohup`, log `bench/08/logs/partE-brain.log`. PID **946943** (`uv` wrapper 946940). Started **2026-09-06T04:00:55Z**, stopped by `kill -TERM 946943` at **04:18:23Z**. |
| prefix alignment | `context: prefix aligned 13137 -> 14400 tokens (+1263 padding, 9 block(s))`, 4 `/tokenize` calls against Tier A, 1,229 filler words. `/health` then reported `prefix_tokens: 14400`, `schema_version: 1`. |
| warm-up | one turn, `conformance_client.py --turns 1`, 04:01:08→04:01:15Z, run `r58504bfeb64e`, TTFT 0.268 s, total 1.843 s, 17 deltas, one terminal, all assertions PASS. `warmup/`. **Excluded from every statistic below**; its store row is excluded by the `ts >= 04:01:55` bound. |
| the run | `bash bench/08/run_part_e.sh 8090 bench/08/runs/partE`, started **04:01:25Z**, finished **04:16:35Z**. Runner log `bench/08/logs/partE-run.log`. |
| sampler | `bench/02/gpu_sample.sh 900 gpu.csv`, 1 Hz, 900 rows, 04:01:25→04:16:24Z. |
| ambient load | `bench/08/loadgen_ambient.py`, r6 flags plus `--no-interactive`, 04:01:25→04:12:03Z (780 s requested, 637.4 s elapsed — SIGINT'd when the client finished), `load/`. |
| conformance client | 04:01:55.575→04:12:02.759Z (607.2 s), 20 turns × 30 s, abort at turn 7, queued send at turn 13, `conformance/`. Exit **0**. |
| engines | untouched. `tier-a-vllm.service`, `tier-b-vllm.service`, `tts-qwen3-vc.service` all `active` before and after (`box-before.txt`, `box-after.txt` addenda). Tier A is the **no-speculator** unit (`unsloth/Qwen3.8-27B-NVFP4` @ `57926baca9`, `--gpu-memory-utilization 0.50`, no `--speculative-config`) — the same engine r8 measured. Tier B `Qwen/Qwen3.5-4B` @ `851bf6e806`, gmu 0.20. |
| versions | Python 3.12.14 (client), websockets 17.1, jsonschema 4.26.0, httpx 0.28.1, driver 580.173.02 / CUDA 13.0, kernel 6.17.0-1032-nvidia. |

## The table

| | Part E, this brain | r8-no-spec (task 03) |
|---|---:|---:|
| interactive TTFT p50 | **0.567 s** | 1.013 s |
| interactive TTFT p95 | 12.521 s | 1.570 s |
| TTFT p50, turns admitted at once (13 of 19) | 0.565 s | — |
| TTFT p50, turns that waited in the depth-1 queue (6 of 19) | 7.799 s | — |
| gateway-side TTFT p50 / p95 (`runs.ttft_ms`) | 0.558 s / 0.765 s | — |
| total p50 / p95 (send → terminal) | 25.787 s / 49.601 s | — |
| ack latency p50 | 0.002 s | — |
| uncached prompt tokens p50 | **355.5** | 898 |
| cached tokens p50 | 14,112 | 14,112 |
| prompt tokens p50 | 14,467.5 | — |
| completion tokens p50 | 201.5 | — |
| decode p50 | 9.43 tok/s | 9.24 tok/s |
| runs seen | 20 | — |
| terminal frames per run | **1 for every one of the 20** | — |
| terminal states | 18 `final`, 2 `aborted` | — |
| schema failures | **0** of 3,570 frames received | — |
| `x-emitter-required` fields missing | 0 | — |
| frames | 3,570 in, 22 out | — |
| assertions | 14 PASS, 2 SKIP (A15/A16, not exercised), 0 FAIL | — |
| floor TTFT p50 / p95 (Tier B, 1 s budget) | 0.290 s / 0.369 s | — / 0.229 s |
| floor timeouts | 0 of 20 | 0 of 18 |
| ambient / scene TTFT p50 (Tier A) | 1.084 s / 1.036 s | 1.346 s / 1.396 s |
| GPU power mean / max | 24.7 W / 70.7 W | — |
| GPU util mean / max | 58.4 % / 96 % | — |
| GPU temp max, throttle reasons | 65 °C, `0x0` on all 900 rows | — |
| MemAvailable min | 17.9 GiB | — |

TTFT p50/p95 and total p50/p95 are the client's own, over the 18 scored
`normal` turns (`conformance/summary.json → headline`), interpolated with the
same `pct()` as `bench/03/loadgen.py`. The two split rows are over all 19
turns that produced a TTFT (the 18 scored plus the aborted turn 7), split on
whether the ack came back inside 1 s, so their n is 13 + 6. The uncached,
cached, prompt, completion and decode figures come from the `runs` table, 18 rows,
joined to `conformance/turns.jsonl` on `run_id` in `runs-table.txt`.

## The three ack shapes, all seen

`acked-with-run-id` × 19 and `no-ack` × 2. No `acked-while-primary-still-running`.

* **The abort, turn 7.** Sent after 3 deltas at t=181.03 s; the run
  `r59c93398f651` terminated `aborted` / reason `user` 2 ms later, one
  terminal, no late delta. A11 PASS.
* **The queued send, turn 13.** The send arrived while `r40b682a7d742` was
  streaming, waited in the depth-1 queue, and was acked with a run id on
  promotion 8.40 s later (`rfe7e3b96b134`, TTFT 8.704 s, total 59.762 s,
  485 deltas, terminal `final`).
* **The two un-acked sends.** The second queued send (13b) and turn 14 both
  arrived while `rfe7e3b96b134` was streaming. They coalesced into the one
  queue slot, that slot aged out at the 30 s cap, and the brain terminated it
  as run **`r04b8807e8fb0`** with `state: aborted, reason: queue-age-cap` —
  a terminal carrying a run id no ack ever named. This is contract ambiguity 2
  and rule `brain-core.md`'s age cap, observed rather than inferred, and it is
  why the client scores 18 turns from 21 sends and sees 20 runs.

## The load, the box, and the brain's log

Ambient 58 requests, scene 29, floor 20, **0 errors, 0 timeouts** over the
scored window. Tier A prefix-cache hit rate 0.7594 over 613,205 queries,
0 preemptions on either tier. Floor p95 0.369 s is inside the 1 s budget.

`bench/08/logs/partE-brain.log` is 44 lines and holds **no traceback, no
error and no exception**. Its one `WARNING` is the expected
`store socket directory /run/hexapod does not exist; the socket is not
started (perception is a later slice)`. The only line matching "error" is the
benign `boot reconcile: 0 non-terminal run(s) closed as error`.

Teardown was clean: `kill -TERM`, `brain.app: brain stopped`, uvicorn
`Application shutdown complete`, port 8090 free, WAL checkpointed and removed
(`brain.sqlite` 253,952 B, no `-wal`/`-shm` left behind). Nothing was started,
stopped or reconfigured on the tiers or the TTS unit.

## One correction to bench/08/README.md's SQL

The README's uncached-token query says `WHERE started_at >= <the run's start>`.
`runs` has no `started_at`; the column is `ts`, and the table carries one row
per state transition (`PENDING`, `STREAMING`, terminal), so the terminal row
is selected by `prompt_tokens IS NOT NULL`. The query actually run is at the
head of `runs-table.txt`. No code was changed; this is a documentation defect
in the bench README, not in `brain/`.

## Files

```
box-before.txt / box-after.txt   the box either side, plus the operator addenda
gpu.csv                          900 rows, 1 Hz, task 02's schema
brain.sqlite                     the brain's store for this run
runs-table.txt                   the runs-table query, its output and the p50s
warmup/                          the excluded warm-up turn
load/                            loadgen_ambient's four output files
conformance/                     frames.jsonl, turns.jsonl, summary.json/.txt
pass-summary.txt                 written by run_part_e.sh
SUMMARY.md                       this file
```
