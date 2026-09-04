# bench/02 — Tier B as a second process, and the floor-classifier deadline

Scripts for `docs/tasks/02-tier-b-and-floor-deadline.md`. Task 01's raw
output (`bench/01/logs/`, `bench/01/runs/*/`, `bench/01/idle/`) is untouched;
the two scripts here are copies with the changes Part C asks for.
`bench/01/floor_probe.py` and `bench/01/compare_runs.py` are reused as they
are. Five files under `bench/01/` *were* edited by this task, each recorded in
`docs/results/02-tier-b-and-floor-deadline.md`: `vllm/serve.sh` (Part E's
`SPEC_CONFIG` override and step 8, Part G's `RUNTIME=docker` fixes and
`DROP_FLAGS`), `warmup.py` (`VLLM_BASE` / `SERVED` env overrides, Part B),
and the three Part F one-line corrections in `README.md`, `vllm/ladder.md` and
`runs/COMPARISON.md`.

| file | part | what it is |
|---|---|---|
| `gpu_sample.sh` | C/D | task 01's sampler at **1 s** instead of 10 s. Same columns, same schema. |
| `loadgen.py` | C/D | task 01's load generator plus Tier B routing and `--floor-deadline`. |
| `loadgen.diff` | C | `diff -u bench/01/loadgen.py bench/02/loadgen.py` — the whole change, for review. |
| `vllm-b/serve.sh` | B | Tier B's launch ladder and final launcher (`STEP=1…7`, same shape as `bench/01/vllm/serve.sh`). |
| `vllm-b/ladder.md`, `vllm-b/scoping.md` | B | per-step evidence, every failure, and the model choice made before anything was downloaded. Per-step raw output is `vllm-b/step*.txt`. |
| `vllm-b/probe_b.py` | B | the Tier B step probes (smoke, prefix cache, vision, JSON verdict, floor-classifier latency, tools, reasoning parser). |
| `run_part_d.sh` | D | the run driver: health → warm both → 1 Hz sampler → loadgen → mid-run snapshot → server-log grep. |
| `compare_runs.py` | D | folds the run directories into `runs/COMPARISON.md` (per-stream targets, Tier B TTFT, power percentiles, floor miss rate at any deadline). |
| `contention_probe.py` | D | the controlled two-phase probe that attributes the interactive TTFT regression to Tier B's *process*, not to Tier A's load. |
| `part_d_addendum.py` | D | analysis-only pass over what Part D already wrote: Tier B busy fraction, uncached prompt tokens, interactive/Tier-B overlap. Touches no server. |
| `battery/` | E, G | the forum's frozen battery and everything Part E and Part G ran with it — see below. |
| `docker/` | G | the container cross-check — see below. |

## The sampler

```bash
bash bench/02/gpu_sample.sh 1800 bench/02/runs/<run>/gpu.csv   # $1 seconds, $2 csv
```

One row per second, sleeping to the next absolute tick so a slow `nvidia-smi`
does not become drift. Header row, then
`iso_timestamp,gpu_power_w,gpu_temp_c,gpu_sm_mhz,gpu_mem_mhz,gpu_util_pct,gpu_mem_used_mib,throttle_reasons,load1,mem_available_kb`
— every task 01 column kept, including the throttle bitmask, `load1` and
`MemAvailable`. `gpu_mem_mhz` and `gpu_mem_used_mib` are `NA` on GB10
(unified memory), as in task 01.

Why 1 Hz: task 01's 10 s cadence aliased against the ambient stream's 10.0 s
period and read power, utilisation, temperature **and** SM clock low
(`docs/results/01-gx10-baseline-and-tier-a.md`, Part E). Every `gpu.csv` under
`bench/02/` is 1 Hz.

Size: ~81 bytes a row, so **~285 KiB for a 60-minute run** (3,600 rows plus a
130-byte header, measured at idle; a loaded run is within a few percent).

## The three Part D runs

Start the sampler in one shell and the load generator in another, both for the
same duration. Run `bench/01/warmup.py` after **every** server restart, before
either.

```bash
# control: everything on Tier A, no tier-b flags — behaves exactly as task 01's.
# --floor-deadline 30 is what actually ran: it moves the client deadline out of
# the way so the floor fires complete and the full TTFT distribution is
# recorded. The 1.0 s miss rate is then recomputed from requests.jsonl by
# compare_runs.py. Drop the flag to reproduce task 01's truncated behaviour.
bash bench/02/gpu_sample.sh 1800 bench/02/runs/all-on-a-30m/gpu.csv &
/home/ryan/venvs/vllm/bin/python bench/02/loadgen.py \
    --model tier-a --priority-mode send --duration 1800 --floor-deadline 30 \
    --out bench/02/runs/all-on-a-30m

# the measurement: interactive on A; ambient, scene and floor on B
bash bench/02/gpu_sample.sh 1800 bench/02/runs/split-30m/gpu.csv &
/home/ryan/venvs/vllm/bin/python bench/02/loadgen.py \
    --model tier-a --tier-b-base-url http://127.0.0.1:8004/v1 \
    --tier-b-model tier-b --priority-mode send --duration 1800 \
    --out bench/02/runs/split-30m

# the acceptance run: same layout, 60 minutes
bash bench/02/gpu_sample.sh 3600 bench/02/runs/split-60m/gpu.csv &
/home/ryan/venvs/vllm/bin/python bench/02/loadgen.py \
    --model tier-a --tier-b-base-url http://127.0.0.1:8004/v1 \
    --tier-b-model tier-b --priority-mode send --duration 3600 \
    --out bench/02/runs/split-60m
```

`--priority-mode send` puts `"priority": N` in the body on **both** servers
(interactive 0, the three background streams 1), so both need
`--scheduling-policy priority`. Thinking is off on all four streams by default,
as in task 01. Add `--floor-deadline 1.5` (etc.) to move the deadline; the
default stays 1.0 s, so the acceptance run needs no flag.

Sizes only, no server, no httpx needed:

```bash
/home/ryan/venvs/vllm/bin/python bench/02/loadgen.py --dry-run --model tier-a \
    --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b
```

It prints the prompt-size table, then the routing table it would use.

## What the two new flags do

- `--tier-b-base-url URL` (and `--tier-b-model NAME`, default `--model`).
  Ambient, scene and floor go to Tier B; interactive stays on Tier A. Omit
  both and every stream goes to Tier A, byte for byte task 01's behaviour.
- `--floor-deadline SECONDS`, default `1.0`. The hard client deadline on the
  floor stream; a fire with no first content token by then is a timeout. It
  was a constant in task 01.

## What is new in the output

`requests.jsonl` — every record gains three fields:

| field | meaning |
|---|---|
| `target` | `tier-a` or `tier-b` |
| `target_base_url` | the base URL the request went to |
| `target_model` | the model name sent in the body |

`summary.json` / `summary.txt`:

| field | meaning |
|---|---|
| `config.routing` | stream → target for all four streams |
| `config.tier_b_base_url`, `config.tier_b_model` | `null` on an all-on-A run |
| `config.floor_deadline_s` | the deadline actually used |
| `headline.background_ttft_p50_by_target` | ambient / scene / floor TTFT p50, grouped by the server they went to |
| `headline.floor_target`, `headline.floor_deadline_s` | which server ran the floor stream, at what deadline |
| `per_stream.<stream>.target`, `.target_base_url` | per-stream target |
| `vllm_metrics.servers.<target>` | prefix-cache and spec-decode deltas **per server**, each with its own `/metrics` URL, sample count and window |
| `vllm_metrics.<key>` (top level) | still Tier A's numbers, in task 01's shape, so `bench/01/compare_runs.py` keeps working |
| `vllm_metrics.servers.<target>.spec_decode_available` | `false` on a server with no speculator (Tier B is expected to be one); the acceptance fields are then `null` and the summary says so instead of printing zeros |

`metrics.prom` now interleaves both servers; each sample block's comment line
carries `target=` and `url=`. The copies committed under `runs/` are gzipped to
**`metrics.prom.gz`** (`gzip metrics.prom`, ~10x on this data); read them with
`zcat`/`zgrep`, and note that `loadgen.py` still writes the plain file on a
fresh run. `part_d_addendum.py` accepts either name.

## Part E and Part G: the forum battery (`battery/`)

`bench-matrix.sh` is **not ours** — it is `hasso5703/dgx-spark-qwen38` @
`47d382973ad76e826afe4eb9741100fa0968f5e2`, fetched verbatim so that our rows are
comparable with the forum thread's. `SOURCE.md` has the provenance and blob
hashes; `REVIEW.md` is the line-by-line review and the PASS against the brief's
run rule; `RUNS.md` is the raw record of every run, with commands, timestamps and
`/metrics` counters.

```bash
# one battery row against a warm server
cd bench/02/battery
BASE_URL=http://127.0.0.1:8000 MODEL=tier-a API_KEY= LABEL=<label> \
    ./bench-matrix.sh 2>&1 | tee bench-matrix-<label>.txt
```

`BASE_URL` must **not** carry a `/v1` suffix; the script appends it. `API_KEY=`
(set-but-empty, not unset) is required — it suppresses the script's one `$HOME`
read. `LABEL` must be distinct per configuration or each run overwrites the last.
Roughly 5 minutes per row on Tier A.

| helper | what it is |
|---|---|
| `snap.sh <label> <pre\|post>` | box state + Tier A `/metrics` snapshot, written to `snap-<label>-<phase>.txt`. Run it either side of every battery: the spec-decode acceptance and prefix-cache numbers are deltas across that window. |
| `restart-a.sh <label> '<spec-config-json>'` | restart **Tier A only** with a given `--speculative-config`, wait for `/health`, warm it, and confirm Tier B is untouched. This is how the `num_speculative_tokens` A/B was run. |
| `analyze.py <label> [<label> …]` | folds runs into rows: prose/code/overall means, acceptance, tokens per forward, prefix-cache hit rate. Prints the comparison table used in the results file. Stdlib only, contacts nothing. |

Tier A is restarted **only** by `kill <pid>` on a PID resolved from the full `ps`
command line. Never `pkill -f /home/ryan/venvs/vllm/bin/vllm` — both servers run
the same interpreter and it would take Tier B down too.

## Part G: the container cross-check (`docker/`)

| file | what it is |
|---|---|
| `gpu-check.txt` | step 1: does a container see the GPU on this box. Answer: yes, natively — Docker 29.2.1 reads `/var/run/cdi/nvidia.yaml` with no `daemon.json`, no `nvidia-ctk runtime configure` and no sudo. |
| `pull.txt` | the `docker pull` transcript for `nvcr.io/nvidia/vllm:26.08-py3`, with `/usr/bin/time -v`. |
| `cross-check.md` | steps 2-4: the container serving Tier A's step 7, the battery against it, the comparison with the native rows, and the restore. Every command, timestamp, version and verbatim log line. |

Reproducing it needs no new script — the container path is the `RUNTIME=docker`
branch of `bench/01/vllm/serve.sh`:

```bash
# a shell that predates `usermod -aG docker ryan` must wrap docker in `sg docker -c`
sg docker -c "docker pull nvcr.io/nvidia/vllm:26.08-py3"
sg docker -c "RUNTIME=docker STEP=7 GPU_MEM_UTIL=0.50 DETACH=1 \
    LOG=bench/02/logs/vllm-a-docker.log bench/01/vllm/serve.sh"
# ... battery as above with LABEL=docker-mtp3 ...
sg docker -c "docker stop vllm-a-step7"
```

`DROP_FLAGS='--flag-a --flag-b'` removes options (and their values) from the
assembled command line, for engines older than the ladder. It is empty by default
and provably inert on the native path. In the event the 0.27.1 container rejected
**nothing**, so it was never used for a real run.

## Restoring the two servers

Sequentially, Tier A first — a simultaneous start of both engines fails
(`docs/results/02-tier-b-and-floor-deadline.md`, Part B).

```bash
export PATH=/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH
GPU_MEM_UTIL=0.50 STEP=8 DETACH=1 LOG=bench/02/logs/vllm-a-restored.log bench/01/vllm/serve.sh
# wait for http://127.0.0.1:8000/health to answer 200, then
GPU_MEM_UTIL=0.20 STEP=7 DETACH=1 LOG=bench/02/logs/vllm-b-restored.log bench/02/vllm-b/serve.sh
# wait for http://127.0.0.1:8004/health, then warm both
VLLM_BASE=http://127.0.0.1:8000 SERVED=tier-a /home/ryan/venvs/vllm/bin/python bench/01/warmup.py
VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b /home/ryan/venvs/vllm/bin/python bench/01/warmup.py
```

## Checking every `gpu.csv` under `bench/02/` is 1 Hz

```bash
for f in $(find bench/02 -name '*.csv' | sort); do
  echo -n "$f  rows=$(grep -vc '^#' "$f") "
  grep -v '^#' "$f" | tail -n +2 | cut -d, -f1 | date -f - +%s \
    | awk 'NR>1{d[$1-p]++} {p=$1} END{n=0; for(k in d){printf "dt=%ss x%d  ", k, d[k]; n++}; print (n==1?"-> uniform":"-> NOT uniform")}'
done
```
