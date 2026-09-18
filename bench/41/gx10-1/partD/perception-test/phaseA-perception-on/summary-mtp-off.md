# Task 28 Part C.3 -- standalone decode, arm `mtp-off`

- generated: 2026-09-18T03:52:41.874Z
- engine: `http://127.0.0.1:18300` model `qwen3.8-flash-next`, temperature 0, thinking OFF (`chat_template_kwargs.enable_thinking=false`)
- arm asserted by the operator: `mtp-off` -- source: task 41 Part D perception test: same running container as arm 1 (b382dd599e4a, qwen38-flash, started 2026-09-11T15:53:54Z, restarts=0), engine not restarted or re-flagged
- **what this measures: single stream with an idle brain resident, NOT a bare engine.** The brain (live, serving) shares this engine; runs that overlapped its traffic are discarded, but its warm prefix cache and KV pool remain.
- warm-up: one discarded run per workload before the measured runs (the brief's "warm"); warm-ups are recorded and never averaged
- single stream, strictly sequential; never concurrent
- tokens/sec = `usage.completion_tokens` / total wall of a NON-streaming call
- contamination rule: `strict` (A first-token lines OR B overlapping turn spans OR C brain requests to the engine, all inside the window)
- statistics are computed over CLEAN runs only (clean = no contamination rows in the run's window, and the run is valid: no missing fields, no thinking leak, finish_reason != "length"); discarded runs are recorded in full and never averaged

| workload | clean runs | tok/s p50 | tok/s min | tok/s max | completion tokens (clean) | discarded | truncated | attempts |
|---|---|---|---|---|---|---|---|---|
| count | 3 | 23.233 | 23.084 | 23.239 | 292, 292, 292 | 0 | 0 | 3 |
| code | 3 | 23.087 | 23.075 | 23.191 | 241, 241, 241 | 0 | 0 | 3 |
| prose | 3 | 20.957 | 20.842 | 21.082 | 187, 187, 187 | 1 | 0 | 4 |

## streaming pass -- time to first token only

TTFT is measured on a separate streaming call. It is never derived from the non-streaming runs, and tokens/sec is never taken from these.

| workload | TTFT s | chunks | stream finish_reason | usage in stream | clean |
|---|---|---|---|---|---|
| count | 0.135 | 294 | stop | yes | True |
| code | 0.19 | 243 | stop | yes | True |
| prose | 0.157 | 189 | stop | yes | True |

## discarded runs

| workload | attempt | reason(s) | window | contamination rows |
|---|---|---|---|---|
| prose | 1 | log_verdict_contaminated | 2026-09-18T03:51:14.752Z .. 2026-09-18T03:51:25.275Z | A=0 B=0 C=1 (rows in the JSON) |

Full contamination rows, with run ids and timestamps, are in the per-run JSON files -- a count is not the evidence, the rows are.

