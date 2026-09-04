# Task 02 Part E — run log

Every command, timestamp and version for the Part E battery runs. Results prose
lives in `docs/results/02-tier-b-and-floor-deadline.md`, Part E; this file is the
raw record. JSON and tee'd stdout stay in this directory.

Time box: **3 hours from 2026-09-04T19:52:52Z** (session start) → ends ~22:53Z.

## Versions (constant across every run below)

| | |
|---|---|
| host | gx10-1, DGX OS / Ubuntu 24.04 arm64, kernel `6.17.0-1032-nvidia` |
| GPU | NVIDIA GB10, compute cap 12.1 (sm_121), driver `580.173.02` |
| CUDA toolkit | `nvcc` 13.0, V13.0.88 |
| vLLM | **0.28.0** (`/home/ryan/venvs/vllm`, python 3.12.14) |
| torch | 2.13.0+cu130 |
| Tier A model | `unsloth/Qwen3.8-27B-NVFP4` @ `57926baca9a82b4d6906b43f2750d55315f5b10f` |
| battery | `bench-matrix.sh`, `hasso5703/dgx-spark-qwen38` @ `47d382973ad76e826afe4eb9741100fa0968f5e2`, run with system `/usr/bin/python3` 3.12.3 (stdlib only) |
| Tier B | PID 605850, `:8004`, `tier-b` — **left running and untouched for the whole of Part E** |

## Standing box-load confound (recorded before anything was run)

At 19:53Z, with no load generator and both servers idle, `uptime` reported
**load average 5.88 / 5.57 / 5.39**. The source is not vLLM:

```
$ top -bn2 -d 2      # 2026-09-04T19:53Z
  42271 ryan  ... 425.9 %CPU  gnome-shell        <-- 4+ of the 20 cores, for 14 h
  42621 ryan  ...  11.4 %CPU  gnome-remote-desktop
  43558 ryan  ...   6.5 %CPU  firefox
 606020 ryan  ...   2.0 %CPU  VLLM::EngineCore (tier-b)
 604751 ryan  ...   1.5 %CPU  VLLM::EngineCore (tier-a)
```

Ryan's desktop session (`gnome-shell` + `gnome-remote-desktop` + firefox) has been
burning >4 cores since boot 14 h ago. It is **not** this session's to kill, so it
was left alone and recorded instead. `tuned-recipes.md` §6.2 item 3 puts box load
at 8–30 % of decode rate, so every absolute number in Part E is depressed by an
unknown amount inside that band. The A/B between configurations is still sound
because the confound is present, and roughly constant, in all of them — the
per-run `loadavg` lines in `snap-*.txt` are the evidence for "roughly constant".

## Helper written for this part

`bench/02/battery/snap.sh <label> <pre|post>` — box state (`date`, `uptime`,
`/proc/loadavg`, Tier A pid + start time + elapsed, `free -h`, top-6 CPU,
`nvidia-smi` power/temp/clock/util) plus the Tier A `/metrics` counters that
matter here (`spec_decode_num_{drafts,draft_tokens,accepted_tokens}_total`,
`..._per_pos_total`, `prefix_cache_{queries,hits}_total`, generation/prompt
token totals). Writes `snap-<label>-<pre|post>.txt`. Read-only against the
server; no state is changed.

## Change made to `bench/01/vllm/serve.sh`

Step 4 hardcoded `--speculative-config '{"method":"mtp","num_speculative_tokens":3}'`
and there was **no** env override, so the A/B needed one. Added `SPEC_CONFIG`
(default identical to what task 01 ran, so an unset environment reproduces the
ladder byte-for-byte), used only by step 4, documented in the script header.

**A bug in the first version of that edit, caught by `DRY_RUN=1` before any
server was restarted**, is worth recording because it is silent:

```bash
SPEC_CONFIG="${SPEC_CONFIG:-{\"method\":\"mtp\",\"num_speculative_tokens\":3}}"
```

Bash ends the parameter expansion at the **first** unescaped `}`, which is the
one closing the JSON — so the final `}` is appended as literal text. Unset, the
two halves happen to re-form valid JSON; **set**, they do not:

```
SPEC_CONFIG unset  ->  --speculative-config {"method":"mtp","num_speculative_tokens":3}    OK
SPEC_CONFIG=...:5} ->  --speculative-config {"method":"mtp","num_speculative_tokens":5}}   BROKEN
```

Fixed by holding the default in its own variable
(`SPEC_CONFIG_DEFAULT='{"method":"mtp","num_speculative_tokens":3}'`, then
`SPEC_CONFIG="${SPEC_CONFIG:-$SPEC_CONFIG_DEFAULT}"`). Verified by `DRY_RUN=1` for
all three shapes needed here (unset, mtp n=5, dflash) before the first restart.

## Prose vs code split of the 8 probes

Read off the `PROBES` list in `bench-matrix.sh` (lines 36–45). The brief's
winner is decided on **prose**, so the grouping is stated up front:

| # | Probe | Group |
|---|---|---|
| 1 | `math (EN, eval-style)` | other (math) |
| 2 | `code (EN)` | **code** |
| 3 | `code (DE)` | **code** |
| 4 | `technical explain (FR)` | other (technical prose) |
| 5 | `reasoning (FR)` | other (reasoning) |
| 6 | `free prose (EN)` | **prose** |
| 7 | `free prose (FR)` | **prose** |
| 8 | `free prose (DE)` | **prose** |

`prose mean` below = mean of probes 6–8. `code mean` = mean of probes 2–3.
`overall mean` = mean of all 8. This matches the way `tuned-recipes.md` §5.9
quotes post #51 (prose EN 16.0, code EN 22.8, average ~21.4).

---

## Run 1 — `mtp3`, the baseline (no restart)

No restart: this row is Tier A exactly as Part D left it.

| | |
|---|---|
| Tier A PID | **604376**, started `Fri Sep 4 17:12:46 2026 UTC`, log `bench/02/logs/vllm-a-simul.log` |
| time since server start, at battery start | **02:42:28** (2 h 42 m), warm since 17:18 |
| speculative config | `{"method":"mtp","num_speculative_tokens":3}` (unmodified step 4) |
| box, pre | `19:55:15 up 14:24, 3 users, load average: 3.42, 4.91, 5.18`; 100Gi used / 20Gi avail; GPU 12.36 W, 48 °C, 2411 MHz, 5 % util |
| box, post | `load average: 4.19, 4.02, 4.66` |

```
$ ./bench/02/battery/snap.sh mtp3 pre
$ cd /home/ryan/Repos/Hexapod/bench/02/battery && \
    BASE_URL=http://127.0.0.1:8000 MODEL=tier-a API_KEY= LABEL=mtp3 \
    ./bench-matrix.sh 2>&1 | tee bench-matrix-mtp3.txt
  START 2026-09-04T19:55:19+00:00
  END   2026-09-04T20:00:02+00:00          # 4 min 43 s, not the 8-12 min REVIEW.md 8.4 estimated
$ ./bench/02/battery/snap.sh mtp3 post
```

```
  math (EN, eval-style)   : unreliable sample (Δtok=51, Δt=1.83s: short answer, cold start or cache artifact), skipped
  code (EN)               :  22.9 tok/s
  code (DE)               :  20.0 tok/s
  technical explain (FR)  :  19.0 tok/s
  reasoning (FR)          :  25.2 tok/s
  free prose (EN)         :  17.1 tok/s
  free prose (FR)         :  17.0 tok/s
  free prose (DE)         :  16.2 tok/s
```

**prose mean 16.77 · code mean 21.45 · overall mean 19.63** (7 of 8 probes; math
refused by the script's own `d2 - d1 < 2.0 s` guard, `Δtok=51 Δt=1.83 s`, i.e.
the model answered the Natalia problem in well under 680 tokens both times.
The refusal is the script working as designed, not a failure; it recurs in
one further run below (`mtp4`, `Δtok=50 Δt=1.58 s`) and in no other — those two
are the only `"tok_s": null` math cells in the eleven JSONs. `overall7` is
nevertheless used for every row so that the column is comparable across all of
them, so the overall mean quoted here is a 7-probe mean throughout and is
therefore **still comparable across our own rows**, but is not directly
comparable to post #51's 8-probe "~21.4 average".)

`/metrics` deltas across the battery window (19:55:15 → 20:00:15):

| Counter | Delta |
|---|---|
| `spec_decode_num_drafts_total` | 2,115 |
| `spec_decode_num_draft_tokens_total` | 6,345 (= 2,115 x 3) |
| `spec_decode_num_accepted_tokens_total` | 3,445 |
| `..._per_pos_total{position="0"}` | 1,565 |
| `..._per_pos_total{position="1"}` | 1,104 |
| `..._per_pos_total{position="2"}` | 776 |
| `generation_tokens_total` | 5,554 |
| `prompt_tokens_total` | 1,489 |
| `prefix_cache_queries_total` | 1,489 |
| `prefix_cache_hits_total` | **0** |

- **acceptance = 3,445 / 6,345 = 0.543** (task 01 step 4 measured 0.494 on a
  different workload; prose/code continuations accept better than that probe's mix)
- per position: pos0 1,565/2,115 = **0.740**, pos1 1,104/2,115 = **0.522**,
  pos2 776/2,115 = **0.367** — the same falling curve ladder.md recorded
- accepted per draft = 3,445/2,115 = 1.629, so **2.63 tokens emitted per target
  forward** (`1 + accepted/drafts`, the way ladder.md derived 2.48)

### Correction to `REVIEW.md` section 8, caveat 3 ("prefix caching will hit")

It does not. `prefix_cache_hits_total` did **not advance by a single token** over
the whole battery, while `prefix_cache_queries_total` advanced by exactly the
1,489 tokens of `prompt_tokens_total`. Checked directly rather than inferred
(`prefix-cache-check.txt`, two identical back-to-back calls with the prose EN
prompt, `--enable-prompt-tokens-details` on):

```
metrics before: queries=5063873.0 hits=3257600.0
call 0 max_tokens=16: prompt_tokens=84 cached_tokens=0 completion_tokens=16
  metrics after: queries=5063957.0 hits=3257600.0
call 1 max_tokens=16: prompt_tokens=84 cached_tokens=0 completion_tokens=16
  metrics after: queries=5064041.0 hits=3257600.0
```

The reason is in the Tier A start-up log, and it is a property of this model:

```
(EngineCore pid=604751) INFO 09-04 17:16:03 [interface.py:911] Setting attention
  block size to 1600 tokens to ensure that attention page size is >= mamba page size.
```

Qwen3.8 is a hybrid attention/mamba model, so vLLM raises the **KV block size to
1,600 tokens**. Prefix caching reuses whole blocks only, and every battery prompt
is 24–64 tokens of user content; the chat template adds ~52, so served prompts
run ~76–116 tokens (the battery's 1,489 `prompt_tokens_total` over 17 calls
averages 87.6, and the 84 measured in `prefix-cache-check.txt` is the prose EN
probe specifically) — more than an order of magnitude below one block. **Nothing in this battery is cacheable.** The historic 3.26 M hits on this
server all came from task 01/02's 16 k-token loadgen prompts.

This is good news for the instrument: both calls of each pair pay the **full**
prefill, so the two-call delta cancels prefill exactly as the method claims,
with no cache asymmetry between the 80-token and 680-token call. It also means
the battery cannot inflate a prefix-cache hit rate scraped over the same window,
contrary to the second half of that caveat.

---

## Run 2 — `mtp2` (`num_speculative_tokens` 2)

```
$ ./bench/02/battery/restart-a.sh mtp2 '{"method":"mtp","num_speculative_tokens":2}'   # restart-mtp2.txt
  [2026-09-04T20:01:55+00:00] tier-a pid=604376  tier-b pid=605850
  [2026-09-04T20:01:57+00:00] tier-a exited
  [2026-09-04T20:01:57+00:00] port 8000 free
  [2026-09-04T20:01:57+00:00] tier-b still up: 200
  detached: pgid 1069164 -> bench/02/logs/vllm-a-mtp2.log
  [2026-09-04T20:07:20+00:00] /health 200, time to ready 323 s
  [2026-09-04T20:07:20+00:00] new tier-a pid=1069164
  warmup interactive16k status=200  10.52s prompt_tokens=15352 completion_tokens=32
  warmup small        status=200   0.61s prompt_tokens=18 completion_tokens=8
  warmup scene_image  status=200   1.68s prompt_tokens=1041 completion_tokens=24
  [2026-09-04T20:07:33+00:00] warm; tier-b health 200
```

The restart used `kill 604376` (never `pkill` on the venv path — **both** servers
run `/home/ryan/venvs/vllm/bin/vllm`, so `pkill -f` on it would take Tier B down
too). Tier B answered `/health` 200 immediately before the relaunch and again
after warm-up; it was not restarted at any point in Part E.

Config confirmed from the server's own parse, not from the launcher:

```
non-default args: {... 'speculative_config': {'method': 'mtp', 'num_speculative_tokens': 2} ...}
GPU KV cache size: 803,743 tokens, Maximum concurrency for 65,536 tokens per request: 12.26x
```

**Time to ready 323 s**, against 231 s for the same server in Part D. The
difference is this session's doing, and is recorded rather than hidden: the
3.6 GB DFlash2 download for step 4 was deliberately run **concurrently with this
restart** (20:01:51 → 20:02:22) so it would land in an unmeasured window rather
than during a battery. It competed with model load for disk. No later restart
overlapped a download.

| | |
|---|---|
| Tier A PID | **1069164**, started 20:01:57Z, log `bench/02/logs/vllm-a-mtp2.log` |
| time since server start, at battery start | **5 min 48 s** (warm) |
| box, pre | `load average: 3.39, 4.37, 4.60` |
| box, post | `load average: 5.76, 4.77, 4.68` |

```
$ BASE_URL=http://127.0.0.1:8000 MODEL=tier-a API_KEY= LABEL=mtp2 ./bench-matrix.sh 2>&1 | tee bench-matrix-mtp2.txt
  START 2026-09-04T20:07:46+00:00   END 2026-09-04T20:12:42+00:00    # 4 min 56 s

  math (EN, eval-style)   :  23.6 tok/s
  code (EN)               :  20.9 tok/s
  code (DE)               :  20.0 tok/s
  technical explain (FR)  :  18.1 tok/s
  reasoning (FR)          :  22.0 tok/s
  free prose (EN)         :  17.8 tok/s
  free prose (FR)         :  16.9 tok/s
  free prose (DE)         :  16.0 tok/s
```

**prose mean 16.90 · code mean 20.45 · overall(8) 19.41 · overall excl. math 18.81**

The math probe survived the guard here and was refused in run 1, so an
"overall" mean is not comparable run to run. Every table below therefore also
carries **overall7** = the mean of the seven probes that survived in *every*
run (all but math). `analyze.py` computes both.

`/metrics` deltas (20:07:45 → 20:12:42):

| Counter | Delta |
|---|---|
| `spec_decode_num_drafts_total` | 2,423 |
| `spec_decode_num_draft_tokens_total` | 4,846 (= 2,423 x 2) |
| `spec_decode_num_accepted_tokens_total` | 3,164 |
| `..._per_pos_total{position="0"}` | 1,848 |
| `..._per_pos_total{position="1"}` | 1,316 |
| `generation_tokens_total` | 5,592 |
| `prompt_tokens_total` / `prefix_cache_queries_total` | 1,489 / 1,489 |
| `prefix_cache_hits_total` | **0** (as run 1; block size 1600) |

- **acceptance = 3,164 / 4,846 = 0.653** — higher than n=3's 0.543, as expected:
  the drafter is asked for fewer, easier positions
- per position: pos0 **0.763**, pos1 **0.543**
- **2.31 tokens per target forward** (`1 + 3164/2423`), against n=3's 2.63

So n=2 buys a higher acceptance *rate* but fewer emitted tokens per forward, and
the two nearly cancel: prose 16.90 vs 16.77, inside run-to-run noise.

---

## Run 3 — `mtp4` (`num_speculative_tokens` 4)

```
$ ./bench/02/battery/restart-a.sh mtp4 '{"method":"mtp","num_speculative_tokens":4}'   # restart-mtp4.txt
  [2026-09-04T20:12:53+00:00] tier-a pid=1069164  tier-b pid=605850
  [2026-09-04T20:12:55+00:00] tier-a exited / port 8000 free / tier-b still up: 200
  detached: pgid 1072426 -> bench/02/logs/vllm-a-mtp4.log
  [2026-09-04T20:18:32+00:00] /health 200, time to ready 337 s
  warmup interactive16k 200 16.60s | small 200 0.59s | scene_image 200 1.68s
  [2026-09-04T20:18:51+00:00] warm; tier-b health 200
```

```
'speculative_config': {'method': 'mtp', 'num_speculative_tokens': 4}
GPU KV cache size: 706,455 tokens, Maximum concurrency for 65,536 tokens per request: 10.78x
```

The KV pool shrinks with the MTP width (803,743 tok at n=2, 815,689 at n=3 in
Part D, 706,455 at n=4) because vLLM reserves draft-model KV alongside it. Still
far above what 8 x 65,536 needs; not a constraint at any width tried.

| | |
|---|---|
| Tier A PID | **1072426**, started 20:12:55Z, log `bench/02/logs/vllm-a-mtp4.log` |
| time since server start, at battery start | **6 min 03 s** (warm) |
| box, pre | `load average: 5.89, 4.69, 4.57` |
| box, post | `load average: 4.18, 4.62, 4.59` |

```
  START 2026-09-04T20:18:59+00:00   END 2026-09-04T20:23:48+00:00    # 4 min 49 s

  math (EN, eval-style)   : unreliable sample (Δtok=50, Δt=1.58s), skipped
  code (EN)               :  27.0 tok/s
  code (DE)               :  19.0 tok/s
  technical explain (FR)  :  17.5 tok/s
  reasoning (FR)          :  24.9 tok/s
  free prose (EN)         :  15.4 tok/s
  free prose (FR)         :  16.3 tok/s
  free prose (DE)         :  15.1 tok/s
```

**prose mean 15.60 · code mean 23.00 · overall7 19.31**

Recording an operator slip, because it touches the numbers: the `snap.sh mtp4 post`
call was written with a repo-relative path after a `cd` into `bench/02/battery`,
so it failed with `No such file or directory` and the post snapshot was taken
**6 s later than intended**, at 20:23:54 rather than 20:23:48. The server was
idle in between (`num_requests_running` 0, no client connected), so the counter
deltas below are unaffected. The invocation was fixed for run 4.

`/metrics` deltas (20:18:59 → 20:23:54):

| Counter | Delta |
|---|---|
| `spec_decode_num_drafts_total` | 1,990 |
| `spec_decode_num_draft_tokens_total` | 7,960 (= 1,990 x 4) |
| `spec_decode_num_accepted_tokens_total` | 3,561 |
| `..._per_pos_total{position="0..3"}` | 1,499 / 978 / 623 / 461 |
| `generation_tokens_total` | 5,545 |
| `prefix_cache_hits_total` / `queries` | **0** / 1,489 |

- **acceptance = 3,561 / 7,960 = 0.447**
- per position: pos0 **0.753**, pos1 **0.491**, pos2 **0.313**, pos3 **0.232**
- **2.79 tokens per target forward** — the best of the MTP widths so far

And yet prose is the **worst** of the three. That is the whole finding of this
part: past n=3 the extra draft positions are accepted often enough to raise
tokens-per-forward, but each forward now runs the MTP layer four times, and on
prose — where pos2/pos3 acceptance collapses to 0.31/0.23 — the extra draft
passes cost more than the extra emitted tokens earn. Code, whose continuations
are far more predictable, still wins (27.0 on code EN, the best cell in the
whole matrix). The split the thread predicted is visible in our own numbers.

---

## Run 4 — `mtp5` (`num_speculative_tokens` 5)

```
$ ./bench/02/battery/restart-a.sh mtp5 '{"method":"mtp","num_speculative_tokens":5}'   # restart-mtp5.txt
  [2026-09-04T20:24:00+00:00] tier-a pid=1072426  tier-b pid=605850
  [2026-09-04T20:24:02+00:00] tier-a exited / port 8000 free / tier-b still up: 200
  detached: pgid 1075937 -> bench/02/logs/vllm-a-mtp5.log
  [2026-09-04T20:29:36+00:00] /health 200, time to ready 334 s
  warmup interactive16k 200 13.06s | small 200 0.62s | scene_image 200 1.65s
  [2026-09-04T20:29:51+00:00] warm; tier-b health 200
```

```
'speculative_config': {'method': 'mtp', 'num_speculative_tokens': 5}
GPU KV cache size: 649,017 tokens, Maximum concurrency for 65,536 tokens per request: 9.90x
```

| | |
|---|---|
| Tier A PID | **1075937**, started 20:24:02Z, log `bench/02/logs/vllm-a-mtp5.log` |
| time since server start, at battery start | **6 min 00 s** (warm) |
| box, pre | `load average: 6.48, 5.71, 5.08` |
| box, post | `load average: 3.33, 5.15, 5.10` |

```
  START 2026-09-04T20:30:03+00:00   END 2026-09-04T20:35:08+00:00    # 5 min 05 s

  math (EN, eval-style)   :  26.4 tok/s
  code (EN)               :  19.2 tok/s
  code (DE)               :  18.3 tok/s
  technical explain (FR)  :  22.0 tok/s
  reasoning (FR)          :  26.4 tok/s
  free prose (EN)         :  14.8 tok/s
  free prose (FR)         :  14.6 tok/s
  free prose (DE)         :  14.5 tok/s
```

**prose mean 14.63 · code mean 18.75 · overall(8) 19.52 · overall7 18.54**

`/metrics` deltas (20:30:03 → 20:35:08):

| Counter | Delta |
|---|---|
| `spec_decode_num_drafts_total` | 1,956 |
| `spec_decode_num_draft_tokens_total` | 9,780 (= 1,956 x 5) |
| `spec_decode_num_accepted_tokens_total` | 3,787 |
| `..._per_pos_total{position="0..4"}` | 1,442 / 965 / 619 / 436 / 325 |
| `generation_tokens_total` | 5,738 |
| `prefix_cache_hits_total` / `queries` | **0** / 1,489 |

- **acceptance = 3,787 / 9,780 = 0.387** — the lowest of the four widths
- per position: pos0 **0.737**, pos1 **0.493**, pos2 **0.316**, pos3 **0.223**,
  pos4 **0.166**
- **2.94 tokens per target forward** — the highest of the four widths

n=5 has the best tokens-per-forward and the **worst** prose in the matrix. Note
pos0 is essentially constant across every width (n=2 0.763, n=3 0.740, n=4 0.753,
n=5 0.737),
which is the recipe's headline 0.788 for this checkpoint, reproduced. Everything
that changes with width happens at pos1 and beyond.

---

## Run 5 — `dflash2` (step 4 of the brief: DFlash2 under native vLLM)

### The download

```
$ export PATH=/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH
$ hf download z-lab/Qwen3.8-27B-DFlash2 --revision 50307d4c4cde6860d4eee73e2547cd786fe8e8a4
  DOWNLOAD START 2026-09-04T20:01:51+00:00
  Warning: You are sending unauthenticated requests to the HF Hub. ...
  path=/home/ryan/.cache/huggingface/hub/models--z-lab--Qwen3.8-27B-DFlash2/snapshots/50307d4c4cde6860d4eee73e2547cd786fe8e8a4
  DOWNLOAD END 2026-09-04T20:02:22+00:00      # 31 s
```

The revision is the one `tuned-recipes.md` §7.2 item 4 names, taken literally and
**not** resolved to `main`: **`50307d4c4cde6860d4eee73e2547cd786fe8e8a4`**.
3.6 GB on disk (`du -sh`), `config.json` + one `model.safetensors` + `README.md`
+ `assets`, ungated, no HF token. Disk after: 773 G free, not a constraint.

### The load — **it works**

`tuned-recipes.md` §7.2 flagged "Not verified: that it loads against an NVFP4
target on sm_121. A failure is a result." **It is not a failure.** DFlash2 loads
and serves against `unsloth/Qwen3.8-27B-NVFP4` on this GB10 under native vLLM
0.28.0, with no patch, no Docker and no env var.

```
$ ./bench/02/battery/restart-a.sh dflash2 \
    '{"method":"dflash","model":"z-lab/Qwen3.8-27B-DFlash2","revision":"50307d4c4cde6860d4eee73e2547cd786fe8e8a4","num_speculative_tokens":7}'
  [2026-09-04T20:35:25+00:00] tier-a pid=1075937  tier-b pid=605850
  [2026-09-04T20:35:27+00:00] tier-a exited / port 8000 free / tier-b still up: 200
  detached: pgid 1114905 -> bench/02/logs/vllm-a-dflash2.log
  [2026-09-04T20:44:14+00:00] /health 200, time to ready 527 s
  [2026-09-04T20:44:29+00:00] warm; tier-b health 200
```

§7.2's config was extended with one field: `"revision"`, pinned to the same sha
as the download. `SpeculativeConfig` accepts it (`config/speculative.py:132`) and
passes it to the draft `ModelConfig` (l.911), so the draft head is pinned the way
the target already is, instead of floating on `main`.

What the server said about it:

```
INFO  [model.py:672]        Resolved architecture: DFlash2DraftModel
INFO  [speculative.py:1220] Overriding draft model max model len from 262144 to 65536
WARN  [vllm.py:1862]        max_num_scheduled_tokens is set to 2048 based on the speculative
                            decoding settings. ... Consider increasing max_num_batched_tokens
WARN  [speculator.py:182]   Draft model DFlash2Qwen3ForCausalLM does not support external
                            multimodal embeddings. Embeddings from the target model will not
                            be passed to the drafter; using text-only draft inputs instead.
INFO  [backends.py:1094]    Using cache directory: .../rank_0_0/dflash_head for vLLM's torch.compile
```

The `speculator.py:182` warning is the one that matters beyond this battery:
**with DFlash2 the drafter is text-only**, so Tier A's image path (`scene_image`,
`--limit-mm-per-prompt {"image":4}`) still works — the warm-up's image request
returned 200 in 1.50 s — but gets no speculation benefit. The battery contains no
image probe, so nothing here measures that.

**Time to ready 527 s**, against 323–337 s for the MTP widths: the extra 3 min is
loading the 3.6 GB draft head and `torch.compile`-ing it separately (`dflash_head`
cache dir). This is a cold-start cost paid once per restart, and it is the single
biggest operational argument against DFlash2 for a robot that may need to come
back fast.

| | |
|---|---|
| Tier A PID | **1114905**, started 20:35:27Z, log `bench/02/logs/vllm-a-dflash2.log` |
| time since server start, at battery start | **9 min 15 s** (warm) |
| box, pre | `load average: 4.26, 5.63, 5.58` |
| box, post | `load average: 4.55, 5.47, 5.55` |

```
  START 2026-09-04T20:44:43+00:00   END 2026-09-04T20:48:35+00:00    # 3 min 52 s, the fastest battery

  math (EN, eval-style)   :  43.6 tok/s
  code (EN)               :  39.9 tok/s
  code (DE)               :  23.4 tok/s
  technical explain (FR)  :  23.9 tok/s
  reasoning (FR)          :  43.1 tok/s
  free prose (EN)         :  18.5 tok/s
  free prose (FR)         :  16.8 tok/s
  free prose (DE)         :  15.3 tok/s
```

**prose mean 16.87 · code mean 31.65 · overall(8) 28.06 · overall7 25.84**

`/metrics` deltas (20:44:43 → 20:48:35):

| Counter | Delta |
|---|---|
| `spec_decode_num_drafts_total` | 1,773 |
| `spec_decode_num_draft_tokens_total` | 12,411 (= 1,773 x 7) |
| `spec_decode_num_accepted_tokens_total` | 3,985 |
| `..._per_pos_total{position="0..6"}` | 1,273 / 844 / 597 / 424 / 338 / 278 / 231 |
| `generation_tokens_total` | 5,743 |
| `prefix_cache_hits_total` / `queries` | **0** / 1,489 |

- **acceptance = 3,985 / 12,411 = 0.321** (lowest of everything tried, because it
  is asked for 7 positions)
- per position: **0.718 / 0.476 / 0.337 / 0.239 / 0.191 / 0.157 / 0.130** — note
  the tail decays much more slowly than MTP's: at pos2 DFlash2 is 0.337 against
  MTP n=5's 0.316, and it still has four more positions after that
- **3.25 tokens per target forward**, the highest of any configuration here

## Run 5b — `dflash2b`, the same server, battery repeated with no restart

Run to measure the instrument's own noise before deciding a winner on
differences of 0.1 tok/s.

```
  START 2026-09-04T20:48:55+00:00   END 2026-09-04T20:52:47+00:00

  math 43.6 | code EN 40.2 | code DE 23.5 | tech FR 23.9 | reasoning FR 43.2
  prose EN 18.4 | prose FR 16.9 | prose DE 15.4
```

**prose mean 16.90 · code mean 31.85 · overall7 25.93**

| probe | run 5 | run 5b | delta |
|---|---:|---:|---:|
| math | 43.6 | 43.6 | 0.0 |
| code EN | 39.9 | 40.2 | +0.3 |
| code DE | 23.4 | 23.5 | +0.1 |
| tech FR | 23.9 | 23.9 | 0.0 |
| reasoning FR | 43.1 | 43.2 | +0.1 |
| prose EN | 18.5 | 18.4 | −0.1 |
| prose FR | 16.8 | 16.9 | +0.1 |
| prose DE | 15.3 | 15.4 | +0.1 |
| **prose mean** | **16.87** | **16.90** | **+0.03** |

**Repeatability is ±0.3 tok/s per probe and ±0.03 on the prose mean**, on a box
carrying a 4-core background load. Better still, the two runs' `/metrics` deltas
are **identical to the token** (drafts 1,773; draft tokens 12,411; accepted 3,985;
every per-position count the same). At `temperature 0` the battery is fully
deterministic in what it generates, so the only thing that varies between runs is
wall-clock timing — which is exactly why the tok/s figures repeat this tightly.

That noise floor is what makes the next section necessary: the top three prose
means (16.90, 16.87, 16.77) are separated by less than the spread between two
runs of the *same* configuration, so the A/B as run so far does **not** resolve
them. Runs 6 and 7 repeat the two MTP contenders.

---

## Run 6 — `mtp2b`, `num_speculative_tokens` 2 repeated on a fresh server

A full restart, not just a battery repeat, so this measures **restart-to-restart**
reproducibility rather than only timing noise.

```
$ ./bench/02/battery/restart-a.sh mtp2b '{"method":"mtp","num_speculative_tokens":2}'
  [2026-09-04T20:53:04+00:00] tier-a pid=1114905  tier-b pid=605850
  [2026-09-04T20:53:07+00:00] tier-a exited / port 8000 free / tier-b still up: 200
  detached: pgid 1121023 -> bench/02/logs/vllm-a-mtp2b.log
  [2026-09-04T20:56:55+00:00] /health 200, time to ready 228 s
  [2026-09-04T20:57:07+00:00] warm; tier-b health 200
```

Time to ready **228 s**, the fastest of the whole part and identical to Part A's
228 s — the torch.compile / FlashInfer caches are warm by now and no download was
competing, which confirms the 323–337 s figures earlier were cold-cache and
download contention, not a regression.

| | |
|---|---|
| Tier A PID | **1121023**, started 20:53:07Z, log `bench/02/logs/vllm-a-mtp2b.log` |
| time since server start, at battery start | **4 min 07 s** (warm) |
| box, pre | `load average: 9.74, 7.11, 6.19` — **the highest of any run** |
| box, post | `load average: 5.69, 5.88, 5.89` |

```
  START 2026-09-04T20:57:14+00:00   END 2026-09-04T21:02:13+00:00

  math 23.3 | code EN 20.7 | code DE 19.8 | tech FR 17.9 | reasoning FR 21.8
  prose EN 17.7 | prose FR 16.8 | prose DE 15.8
```

**prose mean 16.77 · code mean 20.25 · overall(8) 19.23 · overall7 18.64**

| probe | run 2 (`mtp2`) | run 6 (`mtp2b`) | delta |
|---|---:|---:|---:|
| math | 23.6 | 23.3 | −0.3 |
| code EN | 20.9 | 20.7 | −0.2 |
| code DE | 20.0 | 19.8 | −0.2 |
| tech FR | 18.1 | 17.9 | −0.2 |
| reasoning FR | 22.0 | 21.8 | −0.2 |
| prose EN | 17.8 | 17.7 | −0.1 |
| prose FR | 16.9 | 16.8 | −0.1 |
| prose DE | 16.0 | 15.8 | −0.2 |
| **prose mean** | **16.90** | **16.77** | **−0.13** |

Every cell moved down by 0.1–0.3, and the pre-run load average was 9.74 against
3.39 — the whole shift is box load, uniformly applied, exactly the effect
`tuned-recipes.md` §6.2 item 3 warns about. The `/metrics` deltas are again
**identical to the token** across the two runs (drafts 2,423; draft tokens 4,846;
accepted 3,164; pos0 1,848; pos1 1,316), so the engine did the same work both
times and only the clock differed.

**This is the result that decides the A/B.** A restart-to-restart repeat of the
*same* configuration moved the prose mean by 0.13, which is exactly the gap that
separated `mtp2` (16.90) from `mtp3` (16.77) in the first pass. The MTP n=2 vs
n=3 difference is therefore **not resolvable by this instrument on this box** —
it is smaller than the box-load noise.

---

## Run 7 — `mtp3b`, `num_speculative_tokens` 3 repeated on a fresh server

```
$ ./bench/02/battery/restart-a.sh mtp3b '{"method":"mtp","num_speculative_tokens":3}'
  [2026-09-04T21:02:24+00:00] new tier-a pid=1123637, time to ready 332 s
  [2026-09-04T21:08:09+00:00] warm; tier-b health 200

  START 2026-09-04T21:08:20+00:00   END 2026-09-04T21:13:05+00:00
  box, pre  load average: 4.06, 5.44, 5.76      post 3.39, 3.82, 4.95

  math 27.4 | code EN 22.9 | code DE 21.5 | tech FR 17.8 | reasoning FR 25.0
  prose EN 17.3 | prose FR 16.2 | prose DE 15.9
```

**prose mean 16.47 · code mean 22.20 · overall(8) 20.50 · overall7 19.51**

Counters: drafts 2,113, draft tokens 6,339, accepted 3,480 → **acceptance 0.549**,
**2.65 tokens per forward**, per position 0.753 / 0.518 / 0.376. Note these are
*not* identical to run 1's (2,115 / 6,345 / 3,445): run 1's server had been up
2 h 42 m and had served task 02 Part D's traffic, so its scheduler state differed
slightly. Every same-server repeat (5/5b, and 2/6 across a restart) matched to
the token; this pair differs by 0.1 %.

## Run 8 — `final-step8`, the configuration Tier A was left on

Restarted **through the ladder** (`STEP=8`), not through `restart-a.sh`, so the
edit to `serve.sh` is what got validated:

```
$ export PATH=/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH
$ kill 1123637   # wait for exit, port 8000 free, tier-b health 200 confirmed
$ GPU_MEM_UTIL=0.50 STEP=8 DETACH=1 LOG=bench/02/logs/vllm-a-final-step8.log bench/01/vllm/serve.sh
  [2026-09-04T21:14:29+00:00] tier-a exited; port free; tier-b health 200
  [2026-09-04T21:18:18+00:00] /health 200, time to ready 229 s
  [2026-09-04T21:18:18+00:00] tier-a pid=1127408  tier-b pid=605850 health 200
  warmup interactive16k 200 11.85s | small 200 0.41s | scene_image 200 1.04s
```

```
'speculative_config': {'method': 'dflash', 'model': 'z-lab/Qwen3.8-27B-DFlash2',
                       'revision': '50307d4c4cde6860d4eee73e2547cd786fe8e8a4',
                       'num_speculative_tokens': 7}
GPU KV cache size: 507,839 tokens, Maximum concurrency for 65,536 tokens per request: 7.75x
```

```
  START 2026-09-04T21:18:46+00:00   END 2026-09-04T21:22:41+00:00
  box, pre  load average: 3.50, 5.10, 5.27      post 4.28, 4.73, 5.06

  math 43.1 | code EN 39.9 | code DE 23.2 | tech FR 23.6 | reasoning FR 42.6
  prose EN 18.2 | prose FR 16.7 | prose DE 15.2
```

**prose mean 16.70 · code mean 31.55 · overall(8) 27.81 · overall7 25.63**

Counters identical to runs 5 and 5b to the token. **Time to ready 229 s**, against
527 s for the first DFlash2 start — the difference was the one-time
`torch.compile` of the draft head into
`~/.cache/vllm/torch_compile_cache/807acd72f1/rank_0_0/dflash_head`. Warm, DFlash2
starts in the same time as MTP (228 s). The comment in `serve.sh` was corrected to
say so; the "3 minutes slower to start" objection does not survive the second start.

---

## The whole matrix

Nine batteries, five configurations. `overall7` excludes the math probe, which the
script's own guard refused in two runs (`mtp3`, `mtp4`); it is the only cross-run-comparable
"overall". Repeats are separate rows, never averaged away.

| config | math | code EN | code DE | tech FR | reason FR | prose EN | prose FR | prose DE | **prose** | code | overall(8) | **overall7** | acceptance | tok/fwd | ready |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `mtp2` | 23.6 | 20.9 | 20.0 | 18.1 | 22.0 | 17.8 | 16.9 | 16.0 | **16.90** | 20.45 | 19.41 | 18.81 | 0.653 | 2.31 | 323 s |
| `mtp2b` | 23.3 | 20.7 | 19.8 | 17.9 | 21.8 | 17.7 | 16.8 | 15.8 | **16.77** | 20.25 | 19.23 | 18.64 | 0.653 | 2.31 | 228 s |
| `mtp3` | — | 22.9 | 20.0 | 19.0 | 25.2 | 17.1 | 17.0 | 16.2 | **16.77** | 21.45 | 19.63 | 19.63 | 0.543 | 2.63 | (Part D) |
| `mtp3b` | 27.4 | 22.9 | 21.5 | 17.8 | 25.0 | 17.3 | 16.2 | 15.9 | **16.47** | 22.20 | 20.50 | 19.51 | 0.549 | 2.65 | 332 s |
| `mtp4` | — | 27.0 | 19.0 | 17.5 | 24.9 | 15.4 | 16.3 | 15.1 | **15.60** | 23.00 | 19.31 | 19.31 | 0.447 | 2.79 | 337 s |
| `mtp5` | 26.4 | 19.2 | 18.3 | 22.0 | 26.4 | 14.8 | 14.6 | 14.5 | **14.63** | 18.75 | 19.52 | 18.54 | 0.387 | 2.94 | 334 s |
| `dflash2` | 43.6 | 39.9 | 23.4 | 23.9 | 43.1 | 18.5 | 16.8 | 15.3 | **16.87** | 31.65 | 28.06 | 25.84 | 0.321 | 3.25 | 527 s |
| `dflash2b` | 43.6 | 40.2 | 23.5 | 23.9 | 43.2 | 18.4 | 16.9 | 15.4 | **16.90** | 31.85 | 28.14 | 25.93 | 0.321 | 3.25 | (repeat) |
| `final-step8` | 43.1 | 39.9 | 23.2 | 23.6 | 42.6 | 18.2 | 16.7 | 15.2 | **16.70** | 31.55 | 27.81 | 25.63 | 0.321 | 3.25 | 229 s |

Per configuration, prose mean averaged over its runs:

| config | prose mean | prose EN | n runs |
|---|---:|---:|---:|
| **DFlash2** | **16.82** | **18.37** | 3 |
| **MTP n=2** | **16.83** | 17.75 | 2 |
| MTP n=3 (the incumbent) | 16.62 | 17.20 | 2 |
| MTP n=4 | 15.60 | 15.40 | 1 |
| MTP n=5 | 14.63 | 14.80 | 1 |

## The decision

**Prose does not discriminate between DFlash2 and MTP n=2.** 16.822 vs 16.833 is
a gap of 0.011 tok/s, against a measured restart-to-restart spread of 0.13 on the
same configuration. (Means here are over the unrounded per-probe values;
averaging the rounded matrix cells would give 16.84 for n=2.) Both beat the incumbent n=3 by ~0.2, which is itself only
marginally outside noise. The brief's rule — decide on prose — returns a tie
between the top two and a weak preference against n=3.

Where the prose rows *do* discriminate is inside the mean, and the two effects
cancel almost exactly:

| prose probe | DFlash2 (3 runs) | MTP n=2 (2 runs) | delta |
|---|---:|---:|---:|
| prose **EN** | 18.37 | 17.75 | **+0.62** |
| prose FR | 16.80 | 16.85 | −0.05 |
| prose **DE** | 15.30 | 15.90 | **−0.60** |

Both deltas are 4x the within-configuration noise, so both are real: **DFlash2
buys English prose and sells German prose, one for one.**

Tier A was left on **DFlash2** (`serve.sh` STEP=8). The reasoning, in order:

1. On the brief's stated rule (the prose mean) DFlash2 is first, by a margin too
   small to claim — so the rule permits it but does not compel it.
2. The tie is broken by prose **EN**, where DFlash2 wins by 0.62 tok/s, well
   outside noise. Nothing in `REWRITE-PLAN.md` states the robot's language
   explicitly, but the whole speech stack around it (parakeet/nemotron STT,
   Kokoro as the TTS floor) and this repo are English. **If Hexapod's turns turn
   out to be German, MTP n=2 is the correct choice and this decision should be
   reversed** — that is `STEP=7` plus `SPEC_CONFIG='{"method":"mtp","num_speculative_tokens":2}'`.
3. Nothing else is close. DFlash2 costs nothing on prose and returns 1.7-1.9x on
   code EN, reasoning FR and math — content types the agent loop will generate
   (tool arguments are code-shaped, and Tier A runs a `qwen3_coder` tool parser).

### What that decision does *not* rest on, and the risks carried

- **Quality is unmeasured.** Part E measured speed only. `tuned-recipes.md` §5.10
  records two thread users reverting from DFlash2/DSpark to MTP specifically on
  instruction-following and output-format grounds (Ama5u #49, sword_fish #64), and
  post #59 measuring both drafters diverging from the autoregressive ground truth
  on 10/10 prompts at temperature 0. **This is the largest open risk in Part E**
  and the natural next task: GSM8K/IFEval or tool-eval-bench, DFlash2 vs MTP n=3,
  on this box. Until then the speed win is banked and the quality is assumed.
- **KV pool shrinks to 507,839 tokens (7.75x)** from 815,689 (12.45x) at MTP n=3,
  because the 3.6 GB draft head takes budget at `--gpu-memory-utilization 0.50`.
  7.75x is **below** `--max-num-seqs 8`: eight simultaneous requests at the full
  65,536-token context no longer fit, where under MTP n=3 they did. Task 02's
  measured traffic is nowhere near that shape, and vLLM preempts rather than
  fails, but it is a real narrowing and is recorded in the unit file too.
- **The drafter is text-only.** Image requests serve fine (warm-up `scene_image`
  200 in 1.04 s) but get no speculation. No probe here measures that.
- **DFlash2 adds a 3.6 GB download** to any rebuild of this box, and the systemd
  unit will fail at start-up if it is absent.

## Files written by this part

In `bench/02/battery/`: `bench-matrix-{mtp2,mtp2b,mtp3,mtp3b,mtp4,mtp5,dflash2,dflash2b,final-step8}.{json,txt}`,
`snap-<label>-{pre,post}.txt` for each, `restart-{mtp2,mtp4,mtp5,dflash2,mtp2b,mtp3b}.txt`,
`restart-final-step8.txt`, `prefix-cache-check.txt`, and the three helpers
`snap.sh` / `restart-a.sh` / `analyze.py`. Server logs in `bench/02/logs/vllm-a-*.log`.
Nothing outside `bench/02/battery/`, `bench/02/logs/`, `bench/01/vllm/serve.sh`,
`deploy/tier-a-vllm.service` and `docs/results/02-tier-b-and-floor-deadline.md`
was created, modified or deleted.
