# bench/03 — the layout and prefix levers

Scripts for `docs/tasks/03-layout-and-prefix-levers.md`. Task 01's and task
02's raw output is untouched; the two scripts here are copies of task 02's
with the Part A additions, and `bench/02/gpu_sample.sh`,
`bench/02/run_part_d.sh`, `bench/02/contention_probe.py` and
`bench/01/warmup.py` are reused as they are.

| file | part | what it is |
|---|---|---|
| `loadgen.py` | A | task 02's load generator plus `--route`, the three periods, the two reply caps, `--interactive-tail-tokens`, `--align-prefix` and `uncached_tokens`. |
| `loadgen.diff` | A | `diff -u bench/02/loadgen.py bench/03/loadgen.py` — the whole change, for review. |
| `compare_runs.py` | A/B | task 02's, plus a one-row-per-run table, uncached tokens p50, Tier B's in-flight fraction and the task 03 option values. |
| `compare_runs.diff` | A | `diff -u bench/02/compare_runs.py bench/03/compare_runs.py`. |
| `stub_check.py` | A | the offline check of the new runtime paths: a stub `httpx`, no socket, no server. Routing, period scheduling, reply caps, `uncached_tokens`, and `--align-prefix` against a fake `/tokenize` (including the overshoot, fallback and refusal paths). |
| `run_part_b.sh` | B | the Part B run driver: a copy of `bench/02/run_part_d.sh` with bench/03 paths, an opt-in warm-up (`WARM=1`), box state into `<outdir>/box-before.txt` / `box-after.txt`, and `snapshot-min<SNAP/60>.txt`. |
| `contention_probe.py` | B | a copy of `bench/02/contention_probe.py` whose phase B carries **only** the floor stream on Tier B (`--bg floor`, the default); `--bg split` restores task 02's three-stream phase B. |
| `restart_tier_a.sh` | C | restarts Tier A alone on a new configuration: kills the old PID **by PID**, waits for it to leave the process table and for `:8000` to be free, `free -h` on both sides of the gap, launches `bench/01/vllm/serve.sh` detached, polls `/health`, and records time-to-ready, the new PID, `/proc/<pid>/cmdline`, the KV-pool lines and the `max_num_scheduled_tokens` warning into `logs/tier-a-restart-<label>.txt`. Tier B is checked (never touched) before and after. |
| `gnome_watch.sh` | B | samples every `gnome-shell` process once a minute from `/proc` over a 1 s window, so the number is instantaneous rather than the lifetime average `ps aux` prints. |
| `runs/`, `logs/` | B–D | one directory per run, and the engine logs. |

## What is new in `loadgen.py`

| option | default | what it does |
|---|---|---|
| `--route STREAM=TARGET` | see below | repeatable; `STREAM` is `ambient`, `scene` or `floor`, `TARGET` is `a` or `b`. `interactive=a` is accepted and ignored; `interactive=b` is refused. `…=b` without `--tier-b-base-url` is refused. |
| `--ambient-period S` | `10` | seconds between ambient fires. |
| `--scene-period S` | `20` | seconds between scene fires. |
| `--floor-period S` | `30` | seconds between floor fires. The floor offset stays **+2 s** from the interactive turn, which keeps its fixed 30 s period. |
| `--ambient-max-tokens N` | `60` | reply cap on the ambient stream. |
| `--scene-max-tokens N` | `80` | reply cap on the scene stream. |
| `--interactive-tail-tokens N` | `1500` | the volatile tail's size. The room, self, recall and user blocks keep their 0.36 / 0.20 / 0.40 / 0.06 shares, so the whole tail scales proportionally. |
| `--align-prefix N` | off | at startup, POST the stable interactive prefix to Tier A's `/tokenize` and pad it with deterministic filler until the count is a multiple of `N`. |

Routing default: without `--tier-b-base-url`, all four streams go to Tier A
(task 01's behaviour). With it and no `--route`, ambient, scene and floor go
to Tier B (task 02's behaviour). `--route` overrides one stream at a time.
Tier B, once named, is scraped for `/metrics` whether or not a stream is
routed to it.

### `--align-prefix` in detail

vLLM 0.28.0 serves `POST {root}/tokenize` — on the **root** app, not under
`/v1` (`vllm/entrypoints/serve/tokenize/api_router.py`), so
`http://127.0.0.1:8000/tokenize` — accepting either
`{"model", "prompt", "add_special_tokens"}` or
`{"model", "messages", "add_generation_prompt", "add_special_tokens"}`
(`TokenizeCompletionRequest` / `TokenizeChatRequest`) and answering
`{"count", "max_model_len", "tokens"}`.

`loadgen.py` sends the **messages** form — the prefix as its single system
message, chat template applied, `add_generation_prompt: false`,
`add_special_tokens: false` — so the count is the number of tokens that
actually precede the volatile tail. A server that rejects that form is
retried once with the `prompt` form, and `config.align_prefix_method` in
`summary.json` records which was used.

Filler is one labelled block of short, common (one-token) words appended to
the system message, from the same fixed seed, so the padded prefix stays
byte-identical across runs and processes. The search re-tokenises after each
attempt, at most 10 times; an overshoot simply moves the target to the next
multiple. **If the prefix cannot be aligned — `/tokenize` unreachable, or no
multiple reached in 10 attempts — the run refuses to start (exit 3) and sends
no load**, rather than producing a run labelled "aligned" that is not.

`summary.json` records `config.align_prefix`, `config.prefix_tokens_before`,
`config.prefix_tokens_after`, `config.align_prefix_note` and
`config.align_prefix_method`.

### What else is new in the output

`requests.jsonl` — every record gains `uncached_tokens` = `prompt_tokens` −
`cached_tokens` (null when the server reported neither), which is what the
turn actually had to prefill.

`summary.json` — `config` gains `route_flags`, `max_tokens`,
`interactive_tail_tokens`, `align_prefix`, `prefix_tokens_before`,
`prefix_tokens_after`, `align_prefix_note`, `align_prefix_method`;
`config.cadence_s` now carries the periods actually used; `per_stream.<s>`
gains `uncached_tokens_p50`. Everything task 02 wrote is still written.

`metrics.prom` — `loadgen.py` writes this uncompressed, but the copies
committed under `bench/03/runs/` are **`metrics.prom.gz`** (`gzip -9`, ~10x on
this data, ~46 MB → 4.7 MB across the ten runs), the same convention tasks 01
and 02 used. Read them with `zcat` / `zgrep`. Nothing in `bench/03` parses
them: `compare_runs.py` takes its `/metrics`-derived columns (prefix cache hit
rate, speculator acceptance, preemptions) from `summary.json`, so the
gzipping changes no number in `COMPARISON.md`.

Sizes only, no server, no httpx needed:

```bash
/home/ryan/venvs/vllm/bin/python bench/03/loadgen.py --dry-run --model tier-a \
    --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b \
    --route ambient=a --route scene=a --route floor=b \
    --ambient-period 30 --scene-period 60 \
    --ambient-max-tokens 24 --scene-max-tokens 40 \
    --interactive-tail-tokens 500 --align-prefix 1600
```

It prints the prompt-size table, the periods and reply caps, the tail
estimate, `align skipped in dry-run`, and the routing table it would use.

## The 1 Hz sampler

Task 02's, unchanged — one row per second, sleeping to the next absolute
tick:

```bash
bash bench/02/gpu_sample.sh 1800 bench/03/runs/<run>/gpu.csv   # $1 seconds, $2 csv
```

Same columns as task 01 and 02
(`iso_timestamp,gpu_power_w,gpu_temp_c,gpu_sm_mhz,gpu_mem_mhz,gpu_util_pct,gpu_mem_used_mib,throttle_reasons,load1,mem_available_kb`),
~285 KiB for a 60-minute run. 1 Hz because task 01's 10 s cadence aliased
against the ambient stream's 10 s period.

## The Part B runs

Every run: 30 minutes, `--priority-mode send`, thinking off on all four
streams (the default), `bench/01/warmup.py` against each server after any
restart, the 1 Hz sampler alongside, and the minute-29 snapshot — exactly as
task 02 Part D. Tier A on `STEP=7` at 0.50, Tier B on `STEP=7` at 0.20.

Two conventions used by every command below:

- `--floor-deadline 30` on **every** run, as task 02's `all-on-a-30m` did.
  The task needs floor TTFT **p95** per run, and a 1.0 s client deadline
  truncates the distribution above 1.0 s. `compare_runs.py` recomputes the
  misses at 1.0 s from `requests.jsonl`, so nothing is lost.
- `--duration 1800`, and the sampler started first, for the same 1800 s.

| run | routing i/a/s/f | periods a/s | caps a/s | tail | align | the flags that differ |
|---|---|---|---|---|---|---|
| `r0-control` | A/A/A/A | 10 / 20 | 60 / 80 | 1500 | off | no `--tier-b-*` at all |
| `r1-floor-only-b` | A/A/A/B | 10 / 20 | 60 / 80 | 1500 | off | `--route ambient=a --route scene=a` |
| `r2-decimated` | A/B/B/B | 30 / 60 | 60 / 80 | 1500 | off | `--ambient-period 30 --scene-period 60` |
| `r3-short-replies` | A/B/B/B | 10 / 20 | 24 / 40 | 1500 | off | `--ambient-max-tokens 24 --scene-max-tokens 40` |
| `r4-aligned` | A/B/B/B | 10 / 20 | 60 / 80 | 1500 | 1600 | `--align-prefix 1600` |
| `r5-aligned-tail-500` | A/B/B/B | 10 / 20 | 60 / 80 | 500 | 1600 | `--align-prefix 1600 --interactive-tail-tokens 500` |
| `r6-combined` | best of r1–r3 | as that run | as that run | 500 | 1600 | that run's flags, plus `--align-prefix 1600 --interactive-tail-tokens 500` |
| `r7-batched-8192` | as r6 | as r6 | as r6 | 500 | 1600 | identical to r6; Tier A restarted with `--max-num-batched-tokens 8192` (Part C) |
| `r8-no-spec` | as r6 | as r6 | as r6 | 500 | 1600 | identical to r6; Tier A restarted with **no speculator at all** (`NO_SPEC=1 STEP=7`), 600 s (Part C) |
| `r9-dflash2` | as r6 | as r6 | as r6 | 500 | 1600 | identical to r6; Tier A restarted on **DFlash2** (`STEP=8`, task 02 Part E's config), 600 s (Part C) |

```bash
V=/home/ryan/venvs/vllm/bin/python
B="--model tier-a --priority-mode send --duration 1800 --floor-deadline 30"
TB="--tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b"

# r0-control — everything on Tier A, the same shape as task 02's all-on-a-30m
bash bench/02/gpu_sample.sh 1800 bench/03/runs/r0-control/gpu.csv &
$V bench/03/loadgen.py $B --out bench/03/runs/r0-control

# r1-floor-only-b — the layout lever: only the floor classifier on Tier B
bash bench/02/gpu_sample.sh 1800 bench/03/runs/r1-floor-only-b/gpu.csv &
$V bench/03/loadgen.py $B $TB --route ambient=a --route scene=a \
    --out bench/03/runs/r1-floor-only-b

# r2-decimated — the cadence lever: a third of the fires
bash bench/02/gpu_sample.sh 1800 bench/03/runs/r2-decimated/gpu.csv &
$V bench/03/loadgen.py $B $TB --ambient-period 30 --scene-period 60 \
    --out bench/03/runs/r2-decimated

# r3-short-replies — the reply-length lever (a contract change; measure only)
bash bench/02/gpu_sample.sh 1800 bench/03/runs/r3-short-replies/gpu.csv &
$V bench/03/loadgen.py $B $TB --ambient-max-tokens 24 --scene-max-tokens 40 \
    --out bench/03/runs/r3-short-replies

# r4-aligned — the block-alignment lever alone
bash bench/02/gpu_sample.sh 1800 bench/03/runs/r4-aligned/gpu.csv &
$V bench/03/loadgen.py $B $TB --align-prefix 1600 \
    --out bench/03/runs/r4-aligned

# r5-aligned-tail-500 — alignment plus a short tail
bash bench/02/gpu_sample.sh 1800 bench/03/runs/r5-aligned-tail-500/gpu.csv &
$V bench/03/loadgen.py $B $TB --align-prefix 1600 \
    --interactive-tail-tokens 500 --out bench/03/runs/r5-aligned-tail-500

# r6-combined — the winner of r1..r3 by interactive TTFT p50 (floor p95 <= 1.0 s),
# with its own flags, plus the tail and the alignment. Shown here for r1 as the
# winner; substitute r2's or r3's flags if one of those wins instead.
bash bench/02/gpu_sample.sh 1800 bench/03/runs/r6-combined/gpu.csv &
$V bench/03/loadgen.py $B $TB --route ambient=a --route scene=a \
    --align-prefix 1600 --interactive-tail-tokens 500 \
    --out bench/03/runs/r6-combined

# r7-batched-8192 — Part C: the r6 command line, unchanged, against a Tier A
# restarted with --max-num-batched-tokens 8192
bash bench/02/gpu_sample.sh 1800 bench/03/runs/r7-batched-8192/gpu.csv &
$V bench/03/loadgen.py $B $TB <r6's flags> \
    --out bench/03/runs/r7-batched-8192
```

The contention probe, with Tier B carrying only the floor stream, 5 fires,
confirms r1's mechanism the way task 02 confirmed the split's:

```bash
$V bench/02/contention_probe.py   # see bench/02/README.md for its flags
```

## Folding the runs together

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

It prints, in order: the started/ended table, **one row per run** (routing,
periods, caps, tail, align, interactive TTFT p50/p95, decode p50, uncached
tokens p50, floor TTFT p95, floor misses at 1.0 s, ambient and scene TTFT p50
with target, Tier B's in-flight fraction, GPU power mean/p90, `MemAvailable`
min), then task 02's every-metric table with one run per column, then the
floor distribution for the run named by `--floor-dist`.

Task 02's run directories fold in as well — the columns the older
`summary.json` cannot answer read `n/a`, and uncached tokens and Tier B's
in-flight fraction are recomputed from `requests.jsonl`:

```bash
/home/ryan/venvs/vllm/bin/python bench/03/compare_runs.py \
    bench/02/runs/all-on-a-30m bench/02/runs/split-60m
```

Tier B's in-flight fraction is the union of `[ts, ts+total_s)` over the
`target: tier-b` records, clipped to the run window — the method of
`bench/02/part_d_addendum.py` section 1(a). On `split-60m` it reproduces that
file's **46.9 %** exactly.

## The offline check

```bash
/home/ryan/venvs/vllm/bin/python bench/03/stub_check.py
```

No server and no socket: it replaces `httpx` with a stub that records every
request body. It asserts per-stream routing, the fixed-schedule periods and
the floor's +2 s offset, the reply caps that reach the wire, `uncached_tokens`
in every record and in `summary.json`, the tail size, and the five
`--align-prefix` paths (aligned, messages→prompt fallback, overshoot,
non-convergence, `/tokenize` down). Run directories go to a temp dir.

## Part B as it was actually run

The command lines above are the design. What ran, in order, on 2026-09-04/05
against Tier A PID 1224364 and Tier B PID 1176880 with **no restart at any
point**, is below; the sequencers that chained them are kept as
`runs/block1.sh`, `runs/block2.sh` and `runs/block3.sh` with their stdout in
`runs/block*.log`, and each run's own `run-meta.txt` carries its PIDs and ISO
start. `docs/results/03-layout-and-prefix-levers.md` Part B has the numbers.

**Run lengths.** The planning session shortened r0–r5 to 10 minutes on
2026-09-05 while r3 was in flight, with runs already started keeping the
length they started with. So **r0–r3 are 1,800 s (58 scored interactive
turns each) and r4–r5 are 600 s (18 each)**; r6 is 1,800 s. The snapshot goes
at minute 29 of a 30-minute run and minute 9 of a 10-minute one.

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

`r6-combined` takes r1's flags because r1 is the best of r1–r3 by interactive
TTFT p50 among those with floor TTFT p95 at or under 1.0 s: 3.523 s against
r3's 4.404 s and r2's 4.694 s, all three with floor p95 under 0.6 s.

The `gnome-shell` watcher ran across the whole of Part B alongside the runs
(maximum 2.0 % of one core over 302 samples):

```bash
nohup bash bench/03/gnome_watch.sh 16000 60 bench/03/runs/gnome-shell-watch.txt &
```

The contention probe was run **between r1 and r2**, 00:22–00:26Z:

```bash
/home/ryan/venvs/vllm/bin/python bench/03/contention_probe.py \
    --n 5 --period 30 --settle 60 --bg floor \
    --out bench/03/runs/contention-probe.txt
```

and the seven runs were folded together with the `compare_runs.py` command in
"Folding the runs together" above, minus `--final` (Part C's `r7` had not been
run), into `bench/03/runs/COMPARISON.md`.

## Part C as it was actually run: the three engine A/Bs

Part C holds the r6 load generator command line fixed, **byte for byte**, and
changes only Tier A's engine. Tier B was never restarted and never touched:
PID 1176880, up since 2026-09-04T22:00:35Z, through all of Part B and Part C.
Tier A was restarted four times, each one alone, each one Tier-A-first with
Tier B already up and answering `/health` 200 before and after
(`bench/03/logs/tier-a-restart-*.txt`).

Two environment knobs were added to `bench/01/vllm/serve.sh` for this Part, in
the same style as task 02's `SPEC_CONFIG`, both **unset by default** so
`STEP` 1 to 8 stay byte-identical on a dry run:

| knob | what it does | verified by |
|---|---|---|
| `MAX_NUM_BATCHED_TOKENS=8192` | appends `--max-num-batched-tokens 8192` to **every** step, native and docker, before the `DROP_FLAGS` filter | `logs/serve-dryrun-before/` vs `logs/serve-dryrun-after/`, steps 1–8 identical |
| `NO_SPEC=1` | drops step 4's `--speculative-config` **entirely** — vLLM 0.28.0 has no `"method":"none"`, so `SPEC_CONFIG` cannot express "no speculator". It also suppresses step 8's DFlash2 swap, so `NO_SPEC=1 STEP=8` is the same command line as `NO_SPEC=1 STEP=7`. | `logs/serve-dryrun-nospec/`: `step1..8.txt` are byte-identical to `serve-dryrun-after/`, and `step7-nospec.txt` / `step8-nospec.txt` are the step-7 line minus only the speculative-config argument |

Reproduce the dry-run check:

```bash
export PATH=/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH
for s in 1 2 3 4 5 6 7 8; do
  DRY_RUN=1 STEP=$s GPU_MEM_UTIL=0.50 LOG=/dev/null bash bench/01/vllm/serve.sh \
    | grep '^COMMAND' > bench/03/logs/serve-dryrun-nospec/step$s.txt
  diff bench/03/logs/serve-dryrun-after/step$s.txt bench/03/logs/serve-dryrun-nospec/step$s.txt
done
NO_SPEC=1 DRY_RUN=1 STEP=7 GPU_MEM_UTIL=0.50 LOG=/dev/null bash bench/01/vllm/serve.sh | grep '^COMMAND'
```

Each restart used the Part C helper, which does the kill / wait / launch /
health-poll / KV-pool record in one place:

```bash
# bash bench/03/restart_tier_a.sh OLD_PID LABEL LOGFILE [VAR=VAL ...]
bash bench/03/restart_tier_a.sh 1224364 batched8192 \
     bench/03/logs/vllm-a-step7-batched8192.log MAX_NUM_BATCHED_TOKENS=8192
bash bench/03/restart_tier_a.sh 1882112 nospec \
     bench/03/logs/vllm-a-step7-nospec.log NO_SPEC=1
STEP=8 bash bench/03/restart_tier_a.sh 1974155 dflash2 bench/03/logs/vllm-a-step8.log
bash bench/03/restart_tier_a.sh 2043553 final-step7 bench/03/logs/vllm-a-step7-final.log
```

which is exactly

```bash
MAX_NUM_BATCHED_TOKENS=8192 GPU_MEM_UTIL=0.50 STEP=7 DETACH=1 \
    LOG=bench/03/logs/vllm-a-step7-batched8192.log bench/01/vllm/serve.sh   # r7
NO_SPEC=1 GPU_MEM_UTIL=0.50 STEP=7 DETACH=1 \
    LOG=bench/03/logs/vllm-a-step7-nospec.log      bench/01/vllm/serve.sh   # r8
GPU_MEM_UTIL=0.50 STEP=8 DETACH=1 \
    LOG=bench/03/logs/vllm-a-step8.log             bench/01/vllm/serve.sh   # r9
GPU_MEM_UTIL=0.50 STEP=7 DETACH=1 \
    LOG=bench/03/logs/vllm-a-step7-final.log       bench/01/vllm/serve.sh   # restore
```

After every restart **both** servers are warmed with `bench/01/warmup.py`
(Tier B with `VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b`) before any load,
and the run then goes through the same `run_part_b.sh` as Part B. The driver's
after-the-fact error grep reads Tier A's log path from `$LOGA`, which the block
scripts export because Tier A is on a different log file in each of these runs;
unset, it defaults to Part B's `bench/03/logs/vllm-a-step7.log`, so a Part B
invocation is unchanged.

The three runs, as sequenced (stdout in `runs/block4.log`, `block5.log`,
`block6.log`; each block script carries its own header):

```bash
bash bench/03/runs/block4.sh              # r7-batched-8192, 1800 s, snapshot min 29
bash bench/03/runs/block5.sh 1882112      # restart NO_SPEC=1, warm, r8-no-spec, 600 s, min 9
bash bench/03/runs/block6.sh 1974155      # restart STEP=8,   warm, r9-dflash2, 600 s, min 9
```

Each block script takes the **outgoing** Tier A PID as its argument, so the
sequence is reproducible only in order; `ss -ltnp | grep 8000` gives the current
one. The `gnome-shell` watcher covered Part C into its own file (144 samples,
maximum 2.0 % of one core):

```bash
nohup bash bench/03/gnome_watch.sh 6600 60 bench/03/runs/gnome-shell-watch-partC.txt &
```

Part C's decision — r6 (no flag, interactive TTFT p50 **2.214 s**) beats r7
(8192, **3.053 s**) — is why the last restart above puts Tier A back on plain
`STEP=7`, MTP n=3, no `MAX_NUM_BATCHED_TOKENS`, which is what the box is left
running (PID 2076966; `bench/03/logs/partD-box-final.txt`).

## The two cosmetic fixes, applied after the last run

Both were found during Part B and deliberately left alone until `r9-dflash2`
had finished, so that no script changed underneath a comparison:

- `loadgen.py` `config.tier_b_model` now comes from `self.servers[1]["model"]`
  instead of `self.routes["ambient"]["model"]`, so it reports the model
  `--tier-b-model` named even when `--route ambient=a` pulls ambient back to
  Tier A. Every `summary.json` in `runs/` was written by the **pre-fix** code,
  so r1, r6, r7, r8 and r9 still record `tier-a` there and the "client" column
  of `COMPARISON.md` still prints `--tier-b-model tier-a` for them; the routing
  those runs actually used is in each run's `loadgen.log` routing table and in
  `requests.jsonl` (`target: tier-b` on every floor fire). Re-verified with
  `stub_check.py` (all checks pass) and `--dry-run`.
- `compare_runs.py` now looks for `snapshot-min30.txt`, then
  `snapshot-min29.txt`, then `snapshot-min9.txt`, so it finds the snapshot both
  task 03 drivers actually write as well as task 02's. The value is stored and
  never read, so **`COMPARISON.md` regenerated after the fix is byte-identical
  to the one generated before it** (`diff` empty over all ten runs).

`loadgen.diff` and `compare_runs.diff` were regenerated after both fixes.
