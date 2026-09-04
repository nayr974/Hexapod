# bench/01 — task 01 scripts

Part A `collect_sysinfo.sh` · Part B `idle/` · Part E `loadgen.py` +
`gpu_sample.sh`. This file covers Part E only.

## loadgen.py

Robot-shaped load against an OpenAI-compatible vLLM server. Four independent
asyncio streams on fixed schedules (fire *k* is due at `start + k*period`, not
after the previous request finished; each request is its own task, so a slow
one never delays the next fire):

| stream | every | priority | prompt | reply | client deadline |
|---|---|---|---|---|---|
| interactive | 30 s | 0 | 16k stable prefix + 1.5k volatile tail | 150 tok, streamed | `--timeout` (120 s) |
| ambient | 10 s | 1 | 4k stable prefix + 1k volatile brief | 60 tok JSON | `--timeout` |
| scene | 20 s | 1 | one 640×480 PNG + ~500 tok | 80 tok | `--timeout` |
| floor | 30 s, +2 s offset | 1 | ~300 tok | 24 tok | **1.0 s** |

Requirements: Python 3.12 and `httpx`, in a `uv` venv or a container — never
system Python. `--dry-run` needs neither a server nor httpx (the import is
lazy).

The prompts are synthetic but shaped like the real brain's: a bootstrap-file
system prefix, markdown `## Now` / `## Room model (live)` / `## Self (live)`
blocks, a guarded recall block, the inner-voice JSON verdict contract, the
scene-gist JSON contract, and the RESPOND/ACKNOWLEDGE/SILENT floor classifier.
The stable prefixes are generated from a fixed seed and are **byte-identical
across runs, processes and machines**, so prefix caching has something real to
hit. The image is a deterministic PNG built in-process from zlib+struct.

Sizes are hit by word budget (`words = tokens * 0.75`, ~1.33 tok/word), not by
a tokenizer — the script has no model tokenizer and takes no dependency to get
one. The server's real `prompt_tokens` is recorded per request and reported in
the summary, so the intended and actual sizes always sit side by side.

### Check the prompts without a server

```bash
python3 bench/01/loadgen.py --dry-run --model x
python3 bench/01/loadgen.py --dry-run --model x --dump-prompts /tmp/p   # + scene.png
```

### The three Part E runs

Runs 1 and 2 are against a server started with `--scheduling-policy priority`;
run 3 is against the same server started without it (a server-side change —
the client cannot switch it).

```bash
M=<the exact model name the server reports>

# 1. priority scheduling on, priority sent on every request
python3 bench/01/loadgen.py --model $M --priority-mode send \
    --duration 1800 --out bench/01/runs/prio-send-30m

# 2. priority scheduling on, priority field omitted (what Cortex does today)
python3 bench/01/loadgen.py --model $M --priority-mode omit \
    --duration 1800 --out bench/01/runs/prio-omit-30m

# 3. priority scheduling off at the server; client omits the field
python3 bench/01/loadgen.py --model $M --priority-mode omit \
    --duration 1800 --out bench/01/runs/prio-off-30m

# final configuration, 60 minutes
python3 bench/01/loadgen.py --model $M --priority-mode send \
    --duration 3600 --out bench/01/runs/final-60m
```

Other flags: `--base-url` (default `http://127.0.0.1:8000/v1`), `--api-key`,
`--warmup` (seconds excluded from stats, default 60), `--ignore-eos` (force
every reply to exactly `max_tokens`, for a steadier decode rate),
`--no-think-kwarg` (stop sending `chat_template_kwargs
{enable_thinking:false}` on **any** stream — it is sent on all four by default,
as the production brain does, so replies do not spend their budget on a
reasoning preamble), `--interactive-thinking` (leave reasoning enabled on the
interactive stream only; this is RRRobot's `cortex_thinking=true` knob, which
defaults to false, so it is off here too — with thinking on, TTFT-to-first-
content includes the whole reasoning phase).

Ctrl-C is graceful: it stops the schedulers and still writes the summaries.

### Sampling the GPU alongside

Start the sampler first, in its own shell, for the same duration:

```bash
bash bench/01/gpu_sample.sh 1800 bench/01/runs/prio-send-30m/gpu.csv &
python3 bench/01/loadgen.py --model $M --priority-mode send \
    --duration 1800 --out bench/01/runs/prio-send-30m
```

One row every 10 s: `iso_timestamp, gpu_power_w, gpu_temp_c, gpu_sm_mhz,
gpu_mem_mhz, gpu_util_pct, gpu_mem_used_mib, throttle_reasons, load1,
mem_available_kb`. On GB10 `gpu_mem_used_mib` and `gpu_mem_mhz` come back
`[N/A]` (unified memory) and are recorded as `NA`; `throttle_reasons` is the
raw `clocks_throttle_reasons.active` bitmask, `0x0` meaning no throttle.

## Output files

Written into `--out DIR`:

- `requests.jsonl` — one record per request, flushed as it completes:
  `stream, seq, ts, t_rel_s, warmup, priority, priority_mode, ttft_s, total_s,
  completion_tokens, decode_tok_s, prompt_tokens, cached_tokens, http_status,
  timeout, error`.
- `metrics.prom.gz` — the raw (gzipped for the repo; `zcat` it) `/metrics` scrape every 30 s, each preceded by a
  `# ==== loadgen sample ts=... ====` line.
- `summary.json` — config, prompt sizes, headline, per-stream, metric deltas.
- `summary.txt` — the same, human readable.

## Summary fields

- **TTFT** — request send to the first streamed chunk carrying non-empty
  content. Role-only and empty deltas do not count.
- **interactive TTFT p50 / p95** — over post-warmup interactive turns.
- **interactive TTFT warm p50 / p95** — over interactive turns with `seq >= 2`,
  i.e. every turn after the first two of the run, once the 16k prefix has been
  seen. With the default 60 s warmup and a 30 s period the two sets coincide;
  both are reported so the choice stays visible.
- **decode tok/s** — `completion_tokens / (total_s - ttft_s)` per request,
  reported as a p50. `completion_tokens` comes from the usage payload on the
  final chunk (`stream_options: {include_usage: true}`); if the server sends no
  usage, the count of content chunks is used instead.
- **ambient / scene TTFT p50** — post-warmup, same definition.
- **floor timeouts** — floor requests that missed the 1.0 s deadline, as a
  count and a rate. Acceptance for the task is ≤ 5 %.
- **errors** — per stream, non-timeout failures (connection, non-200, parse).
  Non-200 responses also carry their status and body prefix in the record.
- **prompt_tokens / cached_tokens p50** — as the server reports them;
  `cached_tokens` only appears when the usage payload has
  `prompt_tokens_details.cached_tokens`. `cached_token_ratio` in
  `summary.json` is their sum over the sum of prompt tokens.
- **vLLM /metrics deltas** — last scrape minus first, over the run:
  `vllm:prefix_cache_hits_total` / `_queries_total` and their ratio,
  `vllm:spec_decode_num_accepted_tokens_total` /
  `vllm:spec_decode_num_draft_tokens_total` and the acceptance rate,
  per-position accepted counts if the build exposes them, and
  `vllm:num_preemptions_total`. Missing metrics are reported as `n/a`, never
  as an error.

## The other Part E scripts

| script | what it does |
|---|---|
| `warmup.py` | three requests (16k interactive-shaped, small text, image) against a freshly restarted server, so the first-request Triton/FlashInfer JIT spike (21 s, see `vllm/ladder.md`) never lands inside a timed run. Reuses loadgen's own prompt builders, so the warm-up seeds the same 16k prefix the run will hit. Run it after **every** server restart. |
| `floor_probe.py` | ten floor-shaped requests with **no** 1 s deadline against an otherwise idle server, to separate "the model is too slow for a 1 s floor turn" from "the floor turn loses its budget to contention". |
| `compare_runs.py` | folds a set of run directories (`summary.json` + `gpu.csv`) into the markdown tables in `runs/COMPARISON.md`. |

```bash
/home/ryan/venvs/vllm/bin/python bench/01/warmup.py       # after every restart
/home/ryan/venvs/vllm/bin/python bench/01/floor_probe.py  # idle server only
python3 bench/01/compare_runs.py bench/01/runs/prio-send-30m \
    bench/01/runs/prio-omit-30m bench/01/runs/prio-off-30m \
    --final bench/01/runs/final-60m
```

### Sampling caveat found in Part E

`gpu_sample.sh`'s 10 s cadence **aliases against the ambient stream's 10.0 s
period**: it keeps landing in the same phase of the load cycle and reports mean
power ~14 W and mean utilisation ~5 %, against 30.8 W mean / 68 W p90 and 47 %
mean utilisation from a 1 Hz burst taken during the same run. Read the `gpu.csv`
power and utilisation columns as aliased low; temperature, SM clock and the
throttle bitmask are unaffected. **Correction (task 02, Part F): temperature
and SM clock are aliased too — only the throttle bitmask is unaffected; see
`docs/results/01-gx10-baseline-and-tier-a.md`, Part E, "The 10 s GPU sampler
aliases against the ambient stream".** For a real power figure use

```bash
nvidia-smi --query-gpu=timestamp,power.draw,temperature.gpu,clocks.sm,utilization.gpu \
    --format=csv,noheader,nounits --loop-ms=1000
```

(see `runs/final-60m/gpu-1hz-burst.csv`).
