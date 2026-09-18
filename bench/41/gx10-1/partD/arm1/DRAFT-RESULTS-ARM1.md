# DRAFT for `docs/results/41-qad-checkpoint.md` — Part D arm 1

**Not written into the results file. This is the draft the brief asked for.**
Raw under `bench/41/gx10-1/partD/arm1/`; every command is in the row that quotes it.

## Part D arm 1: task 28's measurements re-taken on the running engine

**Measured 2026-09-18 03:03–03:32Z on gx10-1, engine up and serving throughout.
Nothing was restarted, stopped or re-flagged; `docker logs` is a read. The pull
was not started (`/var/tmp/models` 4.0 K, empty, created 01:53Z) and no download
was running.**

**The headline: results 28's 24.9 tok/s does not reproduce. The same script, the
same three workloads, the same engine flags, the same completion-token counts to
the token — and the rate is 21.2 tok/s, 15 % lower. Results 40's 20.83 tok/s is
the number that reproduces.**

### Versions and state, read in the same call as the sentence quoting them (`versions.txt`, 03:30:56Z)

| | |
|---|---|
| kernel | `6.17.0-1032-nvidia`, aarch64, DGX OS |
| driver / GPU | 580.173.02 / NVIDIA GB10 |
| engine | vLLM `v0.1.dev20073+g8e685d198` (from the engine's own log) |
| container | `b382dd599e4a…`, `image=qwen38-flash-dgx`, started **2026-09-11T15:53:54Z**, `RestartCount 0` |
| model | `RadixArk/Qwen3.8-Flash-Next-NVFP4`, `refs/main` = `7b719225242aacd3dbd3f9407468c2ee9a9d2594`, snapshot `…-fp8hybrid` |
| argv | 32 arguments, read from `/proc/1730946/cmdline` 03:06:27Z: MTP off (no `--speculative-config`, no draft flag), `--reasoning-parser qwen3`, ctx 131072, seqs 8, gpu-mem 0.70, prefix caching on |
| disk | `df -h /` → 247 G avail (the GLM tree is gone; C.1) |
| box | `free -g` → 121 total, 101 used, 18 buff/cache, 20 available |

### The gate, read directly, before and after

    sqlite3 "file:$HOME/.local/share/hexapod/hexapod.db?mode=ro" "
      with cut as (select strftime('%Y-%m-%dT%H:%M:%SZ','now','-2 hours') c),
       last as (select run_id, state, ts, row_number() over
                (partition by run_id order by ts desc, id desc) rn
                from runs where ts >= (select c from cut))
      select count(*), sum(state in ('PENDING','STREAMING')) from last where rn=1;"

**03:05:04Z — 8 runs in two hours, 0 non-terminal; last run `ra91af4a0714d` FINAL at
02:02:08.092Z.** **03:30:59Z — 0 runs since 03:03:00Z, last run still 02:02:08Z.**
The arm did not interleave with a turn of his, and nothing arrived while it ran.
ISO cutoffs throughout; no `datetime('now', …)` in a comparison.

---

## 1. Standalone decode tok/s — 21.2, and results 28's 24.9 does not reproduce

**Instrument: task 28's own script**, copied to `decode_bench_arm1.py`, one change
— `"priority": 1` in `build_body` — recorded in the file and below. Same three
workloads, same prompts, same caps, same contamination rule (`strict`), same
"single stream with an idle brain resident, not a bare engine" qualifier: the
brain was live on this engine and is not stoppable.

    python3 decode_bench_arm1.py --runs 3 --out-dir . --arm mtp-off
    # 2026-09-18 03:13:31Z .. 03:18:11Z, 9 clean runs of 9 attempts, 0 discarded

| workload | task 28, 2026-09-11 | **arm 1, 2026-09-18** | min–max today | completion tokens | change |
|---|---:|---:|---|---|---:|
| count to 100 | 24.941 | **21.159** | 21.158 – 21.410 | 292, 292, 292 | **−15.2 %** |
| code | 24.882 | **21.237** | 21.093 – 21.438 | 241, 241, 241 | **−14.6 %** |
| prose | 24.660 | **21.303** | 20.941 – 21.306 | 187, 187, 187 | **−13.6 %** |

**n = 3 clean runs per workload (0 discarded, 0 truncated, 3 attempts each), plus
one discarded warm-up per workload.** Spread across all nine runs today is
20.94–21.44, **2.3 %**, against task 28's 1.4 % across its nine — decode rate is
still essentially independent of what is being decoded.

**The completion-token counts are identical to task 28's, workload for workload
(292 / 241 / 187), a week and one container instance later.** That is what makes
this a like-for-like comparison rather than two samples: the same prompt produced
the same reply, token for token, and it took 15 % longer.

TTFT from the separate streaming pass (never derived from the runs above):
**count 0.141 s, code 0.184 s, prose 0.185 s**, against task 28's 0.130 / 0.159 /
0.157.

### Reconciliation with results 40's 20.83 tok/s — it holds, and the conditioning theory does not

The brief asked which conditions differ. **They were measured rather than
argued**: a 2×2 of thinking off/on × short (30-token) / 12,035-token prompt, each
run streamed once and both rate formulas computed from the same run
(`arm1_probes.py matrix`, `matrix.json`, 03:19:46–03:26:44Z, 19 runs, all clean):

| cell | n | results-28 formula (completion / total wall) | results-40 formula ((completion−1)/(total−ttft)) | TTFT p50 |
|---|---:|---|---|---:|
| short, thinking off | 3 | **21.291** (20.990–21.391) | **21.417** (21.149–21.561) | 0.152 s |
| short, thinking on | 3 | 21.153 (21.124–23.036) | 24.900 (24.758–27.011) | 2.381 s |
| 12 k prompt, thinking off | 3 | **21.158** (21.039–21.234) | **21.376** (21.253–21.442) | 0.187 s |
| 12 k prompt, thinking on | 6 | 21.061 (20.991–21.234) | 26.095 (26.045–26.235) | 3.324 s |

**Three things follow.**

* **Neither conditioning axis moves the decode rate.** A 30-token prompt and a
  12,035-token prompt decode at the same 21.1–21.4 tok/s; thinking on does not
  change the wall-clock rate either (21.06 against 21.29). **So the 24.9/20.83
  gap is not prompt length, not thinking, and not the formula** — on
  thinking-off runs the two formulas differ by 0.6 %.
* **Results 40's 20.83 p50 (range 20.72–21.18) reproduces**: arm 1 reads
  21.0–21.6 on the same formula, 1–3 % above it, which is the difference between
  a quiet box at 03:20Z and "that night's load".
* **The results-40 formula inflates a *thinking* run by ~24 %**, and this is a
  caveat that belongs on its 20.83 rather than a correction to it: **this engine
  does not stream reasoning deltas** — with `enable_thinking: true` nothing
  arrives until the reasoning block closes, so "ttft" on such a run is time to
  first *content*, already containing the reasoning decode, while the numerator
  still counts the reasoning tokens. Measured: 46 reasoning tokens at
  2.209 − 0.127 = 2.08 s → **45 ms per reasoning token**; 63 tokens at
  3.339 − 0.187 = 3.15 s → **50 ms per token**. **That independently
  corroborates results 40's 48–57 ms-per-reasoning-token wall-clock slope** from
  a different probe on a different night.

### So what does the 15 % *not* reproduce mean — and the one candidate this arm can name

**It is not the flags.** The two containers' banners agree flag for flag
(`bench/28/gx10-1/C1-serve.log` and `C1-serve-mtp0-return.log`): `mode=hybrid,
ctx 131072, yarn=0, mtp=0, seqs=8, prefix_cache=1, det_topk=1, exact_topk=0,
pad_m4=0, draft_vocab=1, madvise=random`. **It is not the same container**,
though: task 28's C.3 ran at ~06:31Z on `d2f6b61d…`, and the engine running now
is `b382dd59…`, the MTP-0 *return* launch of 15:53:54Z that same day — which is
also where results 28's 517.6 s weight load and results 40's 71.67 GiB come from.

**It is not the n-gram path**: the loader's own gather cost this hour is
0.10–1.20 ms per token (section 5), at most ~1.2 ms of the 7.2 ms per token that
separates 40.1 ms (24.94 tok/s) from 47.3 ms (21.16 tok/s).

**The candidate, named and NOT proved: the GPU is no longer idle when the engine
is idle.** Twelve consecutive `nvidia-smi --query-gpu=utilization.gpu,power.draw,clocks.sm`
samples at 03:31:40Z, with no engine traffic and the robot asleep, read
**12 % utilization, 18.6–19.1 W, 2418 MHz** — flat, not a spike.
`nvidia-smi --query-compute-apps` shows **`perception-tick` (pid 2859856) holding
754 MiB and 29 % of a core**, and perception did not exist on this box on
2026-09-11: it was enabled in task 33 on 2026-09-13. **Deciding it would mean
stopping perception, which is the robot's eyes and out of scope for arm 1.**
Recorded as the leading candidate with the read that suggests it, and as
unproved.

**What this does to Part D**: the brief already ruled that the baseline of record
is the rate arm 1 reads, not results 28's. **That rate is 21.2 tok/s** (task-28
shape) / **21.4 tok/s** (decode-only formula). Arm 2 is compared against those,
and both arms will carry whatever is costing today's engine 15 %, which is the
right property for a comparison run in one session.

---

## 2. TTFT on the ten-turn arm from results 26 — reproduced in part, and the part that could not be is named

**The arm as defined cannot be reproduced tonight, and nothing was quietly
substituted.** Results 26's ten-turn arm is
`bench/26/gx10-1/partD/tenturns-task26/`: ten turns **spoken into the Pi's driven
socket**, anchored on `speech_end` from the **Pi's journal**, with `eos → first
TTS request` and `eos → first audio` spans that exist only because the Pi played
them. Tonight the robot is asleep and muted, the Pi is untouchable under the
brief, and the arm's brain was **the DeepSeek pair**, not this engine. **Four of
its five spans are therefore unavailable, and `send → first delta` is the one
that is not.**

**What was run instead**, `arm1_probes.py tenturn` (`tenturn.json`,
03:26:47–03:29:43Z): **ten streaming requests straight at the engine**, one per
input, using **the arm's own ten texts** from `bench/10/inputs.tsv` (the file
results 26's arm read), at **the arm's own prompt size** — a fixed filler system
block sized through `/tokenize` so each prompt lands at **13,178–13,198 tokens
against the arm's 13,200 p50** — temperature 0, thinking off, `priority: 1`, one
discarded warm-up first so the prefix is sealed in the engine's cache.

| span | n | p50 | p90 | p95 | min | max |
|---|---:|---:|---:|---:|---:|---:|
| **send → first delta (TTFT)** | **10 / 10 clean** | **0.441 s** | 0.472 | 0.472 | 0.414 | 0.472 |
| prompt tokens | 10 | 13,186 | — | — | 13,178 | 13,198 |

**Against the figures in the results files:**

| arm | brain | TTFT p50 |
|---|---|---:|
| results 26 ten-turn harness arm | DeepSeek pair | 0.792 s |
| results 28 E.1, unaligned prefix | Qwen, this engine | 0.789 s |
| results 28 E.3, aligned prefix | Qwen, this engine | 0.424 s |
| results 28 E.4, Ryan's own turns | Qwen, this engine | 0.413 s |
| **arm 1, engine-side, 13.2 k prompt, warm prefix** | Qwen, this engine | **0.441 s** |

**TTFT reproduces.** 0.441 s sits between E.3's 0.424 and E.4's 0.413 with a
2–7 % gap, on a prompt of the ten-turn arm's size — **and it does so on an engine
whose decode rate is 15 % down.** First token and steady-state decode moved
differently, which is worth carrying into arm 2: **a checkpoint can be judged on
TTFT and on tok/s and reach opposite verdicts.**

**What arm 1's number is NOT**, said plainly rather than in a footnote:

* It is **engine-side only**. Results 26's and 28's `send → first delta` is
  measured by the gateway around its own call, so the two are the same span —
  but everything the brain does *before* the send (recall, the gates, assembly;
  results 28 E.1 logged 14–42 ms of recall alone) is outside both, and the
  brain's own scheduling is outside mine.
* **The prompt is fixed filler, not his history.** Its *size* is the arm's;
  its content is a deterministic paragraph repeated. Prefix-cache behaviour is
  therefore better than real: the ten turns share one prefix exactly.
  The warm-up run shows what the cold side costs — **0.976 s against 0.414–0.472
  warm** on the same prompt.
* **Six of the ten hit the 200-token cap** (`finish_reason: length`). TTFT is
  unaffected; no rate is quoted from those runs.
* **`cached_tokens` is null on every run**, so the cache hit could not be read
  from usage and is inferred from the TTFT drop. **That is not a property of my
  probe — see the flag finding below: it is null for the brain too, on all 1,144
  Tier A runs since 2026-09-11.** An absent field, not a zero.

---

## 3. The prefix warm and its alignment — **settled: the aligner uses 800, from the environment**

**Results 40 left "which of the two the aligner is actually using, and why they
disagree" as NOT ESTABLISHED. It is established now, and it is not a conflict at
all.**

    curl -s http://127.0.0.1:18792/health          # 03:09:06Z, live, 13,758 bytes
      prefix_tokens = 12000
      prefix_tools  = 8
      prefix_block  = {"tokens": 800, "source": "env", "detail": "BRAIN_PREFIX_BLOCK"}
      realign       = null

    tr '\0' '\n' < /proc/728287/environ | grep BRAIN_PREFIX   # the running brain, 03:09:13Z
      BRAIN_PREFIX_BLOCK=800

    systemctl --user show brain.service -p EnvironmentFiles
      EnvironmentFiles=/home/ryan/.config/hexapod/brain.env

**`align.py:61 DEFAULT_BLOCK_TOKENS = 1568` is a fallback, not the value in
force.** `align.py`'s resolver takes an explicit override first
(`BlockSize(forced, "env", "BRAIN_PREFIX_BLOCK")`), then `/metrics`, then the
Tier A log, and only then warns and returns 1,568. **The override is set, so
1,568 is never reached on this box** — and `/health` has been reporting which
branch won all along, in `prefix_block.source`.

**So 12,000 = 800 × 15 is the aligner doing exactly what it is configured to do**,
and the live surface agreed with itself the whole time. The fold in the same
`/health` read is on the same grid: `prefix_tokens_before 12000 →
prefix_tokens_after 13600`, and 13,600 = 800 × 17.

**The residue, which is a different question from the one results 40 asked**:
*why* 800 rather than the engine's real attention block. `align.py`'s own
docstring calls 1,568 "the measured value on gx10-1", and results 28 records
`/metrics` being wrong on this engine ("the block-size trap, third incarnation").
**Which of 800 and 1,568 is right for this engine is not settled here** — only
that 800 is what is in force and why. It is one env line to change and one
`/health` read to confirm.

**One methodology note that nearly cost this row.** The first `/health` I parsed
was a file left in this session's scratchpad by a session on 2026-09-17 09:27.
It happened to carry the same numbers. **It was caught by `ls -la` on the file,
not by the numbers looking wrong**, and every figure above is from the 03:09Z
live read.

---

## 4. Memory resident and mapped — reproduced, with one figure of results 40's that does not

**The engine's own figures.** These are read from the log of the container that
is still running, so they are **carried forward, not re-measured**: the engine
has not restarted since 2026-09-11T15:53:54Z and would have to restart to produce
them again.

| figure | engine's line | value |
|---|---|---|
| weights, resident | `model_runner.py:407` `Model loading took 71.67 GiB memory and 517.593058 seconds` | **71.67 GiB** |
| KV cache | `gpu_worker.py:693` `Available KV cache memory` | **8.28 GiB** (331,847 tokens, max concurrency 2.53× at 131,072) |
| CUDA graphs | `model_runner.py:953` `Graph capturing finished in 7 secs, took 0.13 GiB` | **0.13 GiB** |
| weights + non-torch / peak activation | `gpu_worker.py:919` | 75.01 GiB / 1.84 GiB |
| pool | same line | 121.63 GiB, 111.0 free at startup, target 0.70 = 85.14 GiB |
| PLE table | `vllm_ple_mmap.py:570` `layer 1, 128 shards, 320001536 rows x 160 B (47.7 GiB on disk), dtype F8_E4M3, 32 workers` | **47.68 GiB mapped** |

**Live, this hour:**

    nvidia-smi --query-compute-apps=pid,used_memory --format=csv   # 03:09:50Z
      1731331 (EngineCore)  86386 MiB  = 84.36 GiB      <- results 40's figure, exactly
       399108 (gnome-shell)   462 MiB
      2859856 (perception-tick) 754 MiB

    ls -L -la …/snapshots/…-fp8hybrid/model-plefp8-*.safetensors
      10 files, 47.68 GiB                                <- the mapped table, on disk

**So results 40's three numbers reproduce: 71.67 GiB resident, 47.68 GiB mapped,
84.36 GiB in use.** The third is a live read and is the same to two decimals; the
first two are the same log lines and the same files.

**And one that does not.** Results 40 read "21 GiB free, 20 of it page cache
holding hot PLE pages". **Directly measured, the page cache holds 2.91 GiB of the
47.68 GiB table — 6.1 %** (`ple_page_cache.py`, `mincore(2)` over all ten files,
03:10:53Z; 3.02 GiB / 6.3 % after the arm's load at 03:30:04Z). `free -g` does
read 18 GiB of buff/cache — **but only about a sixth of it is the n-gram table.**
`mmap`+`mincore` reports residency without faulting a page in; nothing was read.

Corroborated from the other side: the engine process's own
`/proc/1731331/status` reads **`RssFile: 3363532 kB` = 3.21 GiB**, which is every
file page it has mapped in, the table included.

**This matters for arm 2 rather than for arm 1.** The proposed checkpoint's table
is 26.82 GiB against 47.68 — but if only ~3 GiB is ever resident, the argument
"the packed table will cache better" is about a cache that is holding 6 % of
either one, and the gather cost in section 5 is the thing to watch, not the
ratio of the two table sizes.

**Not measurable without `sudo`, and therefore not reported**: the per-mapping
breakdown. `/proc/1731331/smaps_rollup` and `/proc/1731331/maps` are both
`Permission denied` (the container runs as uid 0), so RSS could not be split into
weights / KV / table by mapping. `status` gives the totals only.

---

## 5. THE NEW ROW — the loader's `PLE mmap stats … ms/op`, recorded for the first time

**It is in the log. 1,665 stats windows since the container started, and no
results file has ever carried one.** The line is emitted unconditionally every
`VLLM_PLE_MMAP_STATS_SEC` (default 30, not set by `serve.sh`, so 30) whenever a
lookup happens; **no extra verbosity was needed and the container did not have to
be started differently.** That is the first thing to say, because it was the one
that could have ended Part D's comparison before arm 2.

    docker logs qwen38-flash 2>&1 | grep -i "PLE mmap stats"      # a read; 1,665 lines
    python3 ple_stats_rate.py ple-stats-lifetime.txt

### What the line's fields mean, read out of the loader rather than assumed

From `~/Repos/qwen3.8-Flash-DGX/src/vllm_ple_mmap.py` (`_stats_log` at :399,
`_lookup_impl` at :420, `MmapPleTable.gather` at :164):

* **an "op" is one `ple_mmap_lookup` call** — one PLE lookup for one model
  forward step, over every token in that step. It is **not** one token.
* **"rows" is the count of ids handed to `gather`, after `np.unique`** — unique
  rows, not 16 × tokens.
* **`gather_ms` is the mmap read alone.** It is the quantity B.2's prototype
  measured.
* **`op_ms` is not a CPU cost and must not be quoted as one.** The op timer opens
  before `ids.detach().to("cpu", non_blocking=False)`, a **synchronising** D2H
  copy, so it absorbs the wait for whatever GPU work was queued ahead of it. It
  reads **35.6 ms/op lifetime** and **35.9–36.4 ms/op during arm 1's own decode
  runs**, against a 47.3 ms token — i.e. it is mostly the step, not the lookup.

### The conversion into B.2's unit, said plainly

B.2's unit is **microseconds per token at 16 rows per token**. The log gives
gather milliseconds per *op* and rows per *op*, so:

    us/token@16  =  (gather_ms/op x 1000) / (rows/op)  x  16
                 =  (gather us per row) x 16

i.e. **the log's per-row cost, rescaled to sixteen rows.** Nothing else is
assumed. **The rescaling is the honest weakness of the comparison**: per-row cost
is *not* flat in the number of rows gathered — at 223 rows/op the same engine
reads 3.29 µs/row and at 18.7 rows/op it reads 19.52 µs/row, because the
per-shard numpy dispatch and the thread pool amortise differently and because a
prefill's rows are gathered 32 threads wide. **So the rows-per-op of the window
is quoted beside every number below.**

**Production decode ops really do gather 16 rows per token**, which is what makes
the unit legitimate at all: during arm 1's decode-only bench the windows read
**16.8–21.4 rows/op** (the excess over 16 is the occasional prefill step inside
the window), and the lifetime minimum across 1,665 windows is exactly **16.0**.

### The numbers

| window | n windows | ops | rows/op | gather | **µs/token @16** | op ms/op |
|---|---:|---:|---:|---|---:|---:|
| **arm 1's decode bench** (03:13:32–03:17:44Z, single stream, count/code/prose) | 8 decode-shaped | 3,239 | 18.7 | 1,180 ms | **p50 111.8**, min 90.3, max 750.0 | 35.86 |
| **arm 1's probe window** (03:19:46–03:29:14Z, matrix + ten-turn) | 12 decode-shaped | 5,648 | 18.7 | 659 ms | **p50 99.3**, min 85.7, max 747.3 | 35.68 |
| **container lifetime** (09-11 16:04:33 – 09-18 03:29:14Z, all traffic) | 1,665 | 373,043 | 197.9 | 303,284 ms | **65.7** aggregate, p50 57.3 | 35.64 |
| **lifetime, decode-shaped only** (rows/op ≤ 24) | 30 | 15,882 | 18.9 | 7,580 ms | **403.1** aggregate, p50 111.8, max 1,446 | 33.43 |
| **B.2's prototype, fp8 gather, warm** | — | — | 16.0 | — | **45.7 – 52.9** | — |

**Against B.2's 45.7 µs the production fp8 gather reads about 2.2× at its typical
decode window (p50 ~100–112 µs/token) and 14–16× at its worst (750–1,450 µs), and
the prototype is only beaten on the lifetime aggregate (65.7 µs) because that is
dominated by prefill, where hundreds of rows are gathered at once.**

**The mechanism is visible inside arm 1's own windows and it is the page cache,
not numpy.** Windows where the probe repeated one identical prompt (temperature 0,
the same reply token for token, so the same n-gram rows) read **0.10–0.21 ms/op
≈ 88–121 µs/token**; windows where the ten-turn probe walked ten *different*
prompts read **0.67–1.20 ms/op ≈ 670–750 µs/token** in the same minutes on the
same engine. **That is the difference between rows already in the page cache and
rows faulted from NVMe**, and it matches B.2's own cold reading of ~47 µs per
fault (16 faults ≈ 750 µs) almost exactly. Section 4's 6.1 % residency is why the
cold case is the common one.

**What this does to B.2's conclusion, stated conservatively.** B.2 measured the
*ratio* of a packed-NVFP4 dequanting gather to the fp8 gather (1.94× like-for-
like, 1.66× fused), both warm, and its stop rule was about that ratio. **Nothing
here overturns the ratio.** What it does is put the base under it: on the real
engine the fp8 gather is **not** 45.7 µs of a 48 ms token, it is 0.1–1.2 ms of a
47.3 ms token — still 0.2–2.5 % of a token, still small, **but the cold case is
ten to twenty times the prototype's warm case, and cold is where this box
normally is.** B.2's own list of what it could not capture said page-cache
behaviour at real size was the gap; **this is the reading of that gap**, and it
cuts toward the packed table (26.82 GiB caching better than 47.68) rather than
away from it — which is the direction B.2 already flagged as running in the
packed path's favour.

**Arm 2 now has a baseline to be compared against**: same command, same
conversion, same rows-per-op caveat, on the checkpoint's packed table.

---

## What could not be measured, and is not filled in

1. **The ten-turn arm's four other spans** — `eos → final`, `eos → first TTS
   request`, `eos → first audio`, underruns. They need the Pi, the driven socket
   and TTS on gx10-2. Not run, not estimated.
2. **The brain-side half of TTFT.** Arm 1's 0.441 s is the engine's span only.
3. **Memory by mapping.** `smaps_rollup` and `maps` need `sudo`.
4. **`cached_tokens`.** The engine returns no `prompt_tokens_details`, because
   the flag that would make it is not on the live argv (below).
5. **Why the engine is 15 % slower than on 2026-09-11.** A candidate is named
   (12 % GPU utilization at idle, `perception-tick` resident, perception enabled
   after task 28) and not proved; proving it means stopping perception.
6. **Whether 800 or 1,568 is the right prefix block for this engine.** Arm 1
   settled which is *in force* and why, not which is *correct*.
7. **A second witness for the decode regression from the ledger.** Tried, and it
   is too noisy to serve: the brain's own runs carry holds, two requests per turn
   and tool calls, and the fastest-turn-per-day proxy reads 21.52 (09-11), 18.96
   (09-12), 19.08 (09-15) — suggestive, not evidence. Query in the report.

## Rules exercised, and one near miss

* **A stale file read as a live one.** A `/health` JSON left in this session's
  scratchpad by a session seventeen hours earlier parsed cleanly and carried
  plausible numbers. It was caught by `ls -la`, not by the content. **Nothing in
  this section comes from a file this arm did not create or a command it did not
  run in the same call.**
* **TWO FLAGS OUR OWN CODE DOCUMENTS AS PRESENT ARE ABSENT FROM THE LIVE
  ENGINE, and one of them has been quietly emptying a column for a week.**
  `brain/src/brain/gateway/gateway.py:11-15` describes the wire shape as
  `priority` as a top-level field "(both units run `--scheduling-policy
  priority`)" and `cached_tokens` read from `usage.prompt_tokens_details`
  "(both units run `--enable-prompt-tokens-details`)". **Neither flag is in the
  live Tier A argv** — 32 arguments from `/proc/1730946/cmdline`, `grep -c` for
  both strings returns **0**. So:
  * **`priority` is accepted and inert.** vLLM is on the default fcfs policy.
    Arm 1 sent `priority: 1` anyway, as the brief asked, and it is the right
    field if the policy is ever turned on — but **every "ambient" priority the
    brain sets on Tier A today is decoration**, including the `AMBIENT_PRIORITY`
    the ambient-abort path keys on.
  * **`cached_tokens` can never be filled**, and has not been:

            sqlite3 "file:$HOME/.local/share/hexapod/hexapod.db?mode=ro" "
              select count(*), sum(cached_tokens is null), sum(cached_tokens is not null)
              from runs where state='FINAL' and ts >= '2026-09-11T00:00:00Z';"
            -- 1144 | 1144 | 0        (read 03:35:39Z)

    **1,144 of 1,144 Tier A FINAL runs since 2026-09-11 have `cached_tokens`
    null.** It is the same shape as results 28's E.1 table, whose `cached tok`
    and `uncached tok` columns are `-` on all ten turns — that was not a gap in
    the write-up, it was the engine never sending the block. **A reader with no
    writer, asserted in a docstring, and the fix is one flag on the next engine
    start** — which arm 2 is, so arm 2 can have the column if planning wants it
    (recorded as a deviation if added).
* No process was matched by a pattern its own command contained: the engine was
  addressed by pid from `docker inspect` / `/proc`, and the process table was
  written to a file in one call and grepped in the next.
