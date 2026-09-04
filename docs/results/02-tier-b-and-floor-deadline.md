# Task 02 results: Tier B as a second process, and the floor-classifier deadline

Brief: `docs/tasks/02-tier-b-and-floor-deadline.md`.
Box: `gx10-1` (DGX OS / Ubuntu 24.04 arm64, NVIDIA GB10).
Date: 2026-09-04.
Raw output, scripts and logs: `bench/02/`.

## Part A: make room on Tier A

Done 2026-09-04 16:44:27–16:50:42 UTC. Raw record: `bench/02/logs/partA-notes.txt`
(every `free -h` and the warm-up), server log `bench/02/logs/vllm-a-gmu050.log`.

### The restart

`bench/01/vllm/serve.sh` was checked first and **needed no fix**: it already
reads `GPU_MEM_UTIL` and `DETACH`, and both propagate correctly through the
`DETACH=1` re-exec (the variables are in the process environment, which
`setsid nohup "$0"` inherits). Confirmed before touching the running server:

```
$ DRY_RUN=1 GPU_MEM_UTIL=0.50 STEP=7 LOG=/dev/null bench/01/vllm/serve.sh
COMMAND: /home/ryan/venvs/vllm/bin/vllm serve unsloth/Qwen3.8-27B-NVFP4 --host 127.0.0.1 --port 8000
  --served-model-name tier-a --revision 57926baca9a82b4d6906b43f2750d55315f5b10f
  --tensor-parallel-size 1 --enable-prompt-tokens-details --gpu-memory-utilization 0.50
  --reasoning-parser qwen3 --max-model-len 65536 --max-num-seqs 8 --enable-prefix-caching
  --scheduling-policy priority --speculative-config '{"method":"mtp","num_speculative_tokens":3}'
  --kv-cache-dtype fp8 --enable-auto-tool-choice --tool-call-parser qwen3_coder
  --limit-mm-per-prompt '{"image":4}'
```

The only deviation from the brief's literal command is `LOG=`: the default
would have appended to `bench/01/logs/vllm-step7.log`, and the brief says task
01's files stay as they are, so the restart logs to
`bench/02/logs/vllm-a-gmu050.log` instead.

```
16:44:27  free -h with the task-01 server (PID 273403, 0.70) still up: 95Gi used, 26Gi available
16:44:27  pkill -f '/home/ryan/venvs/vllm/bin/vllm'
16:44:41  free -h, no vllm running: 7.3Gi used, 114Gi available
16:44:41  GPU_MEM_UTIL=0.50 STEP=7 DETACH=1 LOG=bench/02/logs/vllm-a-gmu050.log bench/01/vllm/serve.sh
16:48:29  Application startup complete   ->  time to ready 228 s
```

### KV pool at 0.50

```
INFO 09-04 16:47:55 [gpu_model_runner.py:5515] Model loading took 22.13 GiB memory and 171.767595 seconds
INFO 09-04 16:48:09 [gpu_worker.py:578] Available KV cache memory: 32.69 GiB
INFO 09-04 16:48:09 [kv_cache_utils.py:1869] GPU KV cache size: 737,280 tokens, Maximum concurrency for
  65,536 tokens per request: 11.25x
INFO 09-04 16:48:14 [gpu_worker.py:804] Free memory on device (111.93/121.63 GiB) on startup. Desired GPU
  memory utilization is (0.5, 60.81 GiB). Actual usage is 25.63 GiB for consumed memory (weights +
  non-torch), 2.5 GiB for peak activation, and 0.45 GiB for CUDAGraph memory. Replace
  gpu_memory_utilization config with `--kv-cache-memory=34465297920` (32.1 GiB) to fit into requested
  memory, or `--kv-cache-memory=89354458624` (83.22 GiB) to fully utilize gpu memory. Current kv cache
  memory in use is 32.69 GiB.
INFO 09-04 16:48:15 [core.py:347] init engine (profile, create kv cache, warmup model) took 19.34 s (compilation: 8.91 s)
```

| | task 01, 0.70 | **Part A, 0.50** | brief's expectation from task 01's arithmetic |
|---|---|---|---|
| budget | 85.14 GiB | **60.81 GiB** | |
| KV pool | 57.62 GiB / 1,299,017 tok | **32.69 GiB / 737,280 tok** | ~33 GiB, ~740k tokens |
| max concurrency @65,536 | 19.82x | **11.25x** | 1.4x of `8 x 65536` |
| `free -h` used / available | 95 Gi / 26 Gi | **70 Gi / 50 Gi** | |

The expectation was met almost exactly: 32.69 GiB against "about 33 GiB",
737,280 tokens against "about 740k". The pool is **1.41x** the `8 x 65536 =
524,288` tokens the workload declares, matching the brief's "still 1.4x". It is
well above 524,288, so **the fallback to 0.55 was not needed and was not run.**

### Warm-up and the memory Tier B has

`bench/01/warmup.py`, 16:48:50, immediately after ready:

```
warmup interactive16k status=200   9.43s prompt_tokens=15352 completion_tokens=32
warmup small        status=200   0.42s prompt_tokens=18 completion_tokens=8
warmup scene_image  status=200   1.61s prompt_tokens=1041 completion_tokens=24
```

The 9.43 s on the first request is the Triton JIT spike task 01 documented; the
8-token request behind it is already at 0.42 s.

`free -h` with Tier A up at 0.50, warm and idle — **this is the memory Part B
had to fit Tier B into**:

```
$ free -h                                        # 2026-09-04T16:50:42Z
               total        used        free      shared  buff/cache   available
Mem:           121Gi        70Gi        16Gi       636Mi        35Gi        50Gi
Swap:           15Gi       1.2Gi        14Gi
$ grep -E 'MemTotal|MemAvailable' /proc/meminfo
MemTotal:       127535016 kB
MemAvailable:    53222032 kB
```

**Lowering Tier A from 0.70 to 0.50 freed 24 GiB of `available` (26 -> 50 GiB)
and cost 561,737 tokens of KV pool that the workload was not using.**
`nvidia-smi` still reports `[N/A]` for every memory field on GB10, so `free -h`,
`/proc/meminfo` and vLLM's own lines remain the only memory numbers, as in task
01.

### One hazard, recorded because it bit here

`pkill -f '/home/ryan/venvs/vllm/bin/vllm'` — the stop command task 01's
`ladder.md` recommends — **also kills the shell that runs it**, because that
shell's own `/proc/<pid>/cmdline` contains the pattern. At 16:44:27 the calling
shell died with exit 144 immediately after signalling the server, so the
`free -h` that was supposed to follow on the same line never ran. The server
does stop; the caller just never sees it. Task 01 recorded a near-identical trap
for the pattern `vllm serve unsloth` and then recommended a pattern with the
same flaw.

Once two servers exist `pkill` is the wrong tool anyway, since it takes both.
Use the PID from the `(APIServer pid=N)` log line, and for listing use a pattern
that cannot match itself:

```
kill 604376                              # tier-a only  (PIDs of that moment;
kill 605850                              # tier-b only   resolve your own)
pgrep -af 'venvs/vllm/bin/vll[m]'        # list, without matching this command
```

### One thing that is not reproducible to the token

Recorded here because it is a Part A number that later changed on its own. Tier
A was restarted once more in Part B (the simultaneous-start test), with the
**identical** command, and got a different KV pool:

| Tier A launch | free at startup | consumed (weights + non-torch) | KV pool |
|---|---|---|---|
| 16:44:41 (this section) | 111.93 / 121.63 GiB | 25.63 GiB | 32.69 GiB / **737,280 tok**, 11.25x |
| 17:12:46 (Part B restore) | 108.91 / 121.63 GiB | 22.11 GiB | 36.21 GiB / **815,689 tok**, 12.45x |

3.5 GiB and 78,409 tokens apart, because vLLM sizes the pool as
`fraction x total − whatever the profiler observes as consumed`, and on a
unified-memory part that observation depends on the state of the whole box at
that instant. This is the same phenomenon the RRRobot host hit with Fish TTS
("`--gpu-memory-utilization` on a shared GPU made the KV size depend on boot
order", task 01 `scoping.md` 1.7). If a fixed pool is ever wanted, vLLM prints
the exact `--kv-cache-memory=<bytes>` that pins it on every start. Not changed
here; the brief fixes the flag to a fraction.

## Part B: Tier B bring-up

Done 2026-09-04 16:44–17:19 UTC. Full record with every log line, command and
timestamp: `bench/02/vllm-b/scoping.md` (what was chosen, before anything was
downloaded) and `bench/02/vllm-b/ladder.md` (the ladder and the failure).
Reproduction scripts: `bench/02/vllm-b/serve.sh`, `bench/02/vllm-b/probe_b.py`.
Per-step evidence: `bench/02/vllm-b/step{1..7}-*.txt`.
Server logs: `bench/02/logs/vllm-b-step{1,2,3,4,7}.log`,
`bench/02/logs/vllm-b-step1-gmu020.log`, `bench/02/logs/vllm-b-{simul,final}.log`.

### The model

| | |
|---|---|
| Repo | **`Qwen/Qwen3.5-4B`** |
| Revision | **`851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`**, pinned with `--revision` on every launch |
| Size | **9.32 GB** of weights (9.34 GB total; 8.8 GB as `du` reports the snapshot) |
| Format | **BF16**, no `quantization_config` at all |
| Architecture | `Qwen3_5ForConditionalGeneration` — the **same class as Tier A** |
| Download | `hf download`, 16:49:03–16:50:14 (71 s), ungated, **no HF token** |
| Venv | `/home/ryan/venvs/vllm` reused — same vLLM 0.28.0, same transformers 5.16.1. **No second venv was needed.** |

**Why BF16 and not the NVFP4/FP8 the brief prefers: the preferred artefact does
not exist.** The brief says "prefer an NVFP4 or FP8 checkpoint from the model
authors or `unsloth`". Author-scoped Hub queries (`scoping.md` 1.3) show neither
publishes one at this size:

```
author=Qwen    search=4B         -> Qwen3.5-4B, Qwen3.5-4B-Base (+ Qwen3-era 4B models, which do
                                    include Qwen3-4B-FP8 and Qwen3-4B-AWQ). For Qwen3.5-4B: no FP8, no NVFP4.
author=unsloth search=Qwen3.5-4B -> Qwen3.5-4B-GGUF, Qwen3.5-4B, Qwen3.5-4B-MTP-GGUF, Qwen3.5-4B-Base. GGUF or BF16.
author=nvidia  search=Qwen3.5-4B -> (empty)
```

That is the contrast with Tier A, where `Qwen` does ship `Qwen3.8-27B-FP8` and
`unsloth` ships `Qwen3.8-27B-NVFP4`: the small models simply have not been
quantized by their authors. The brief's own fallback — "BF16 is acceptable at
this size (about 8 GB)" — is therefore what was taken. Third-party quantizations
were scoped and rejected, with the alternates recorded so the choice is
reversible: `RedHatAI/Qwen3.5-4B-FP8-dynamic` @ `397b7ba47a…` (8.03 GB — only
14 % smaller, because its `ignore` list holds 98 vision-tower modules and the
tied 248,320 x 2,560 embedding stays BF16) and `AxionML/Qwen3.5-4B-NVFP4` @
`4521f321dc…` (4.19 GB, but a low-traffic repo whose `ignore` list has a single
vision entry, i.e. the vision tower looks quantized).

**Why the quantization does not matter much here, stated before the measurement
and then confirmed by it.** Tier B's binding test is the floor classifier, which
emits **3–4 tokens**; task 01's 0.537 s total is 0.402 s of TTFT and 0.135 s of
decode. Prefill of a ~300-token prompt is compute-bound and scales with
parameter count, not with bytes per parameter. Step 6 below shows exactly that:
TTFT fell 0.242 s and decode fell 0.001 s.

**Is there a successor in the family?** No. `Qwen3.6` and `Qwen3.8` both start
at 27B; `Qwen3.7-*` returns zero results on the Hub; the `Qwen3.8-4B` hits are
community distills, not first-party. `Qwen3.5-4B` is still the current 4B-class
release. (`scoping.md` 1.1, with the full `author=Qwen` listing.)

**vLLM 0.28.0 support, read from the installed venv, not inferred:**

```
$ grep -n "Qwen3_5" vllm/model_executor/models/registry.py
...                                              # 5 hits; the registry entry is
592:    "Qwen3_5ForConditionalGeneration": ("qwen3_5", "Qwen3_5ForConditionalGeneration"),
$ grep -n "^_MULTIMODAL_MODELS\|^_SPECULATIVE_DECODING_MODELS" vllm/model_executor/models/registry.py
...                                              # 4 hits; the two dict heads are
347:_MULTIMODAL_MODELS = {
618:_SPECULATIVE_DECODING_MODELS = {
```

Line 592 is inside `_MULTIMODAL_MODELS`, so vLLM builds the vision tower. Both
parsers the model card names exist (`vllm/tool_parsers/__init__.py` lines 173
and 177 map `qwen3_coder` and `qwen3_xml` to the same `Qwen3EngineToolParser`;
`vllm/reasoning/__init__.py` line 127 registers `qwen3`).

### The ladder

Flags cumulative. Serving identity throughout: `--host 127.0.0.1 --port 8004
--served-model-name tier-b --tensor-parallel-size 1 --revision <pinned>
--max-model-len 16384 --max-num-seqs 8 --enable-prompt-tokens-details
--reasoning-parser qwen3`. Every `free -h` is a **two-engine** number, with Tier
A up at 0.50. Steps 5 and 6 add no flags — the brief's JSON verdict and floor
latency are verifications of the step-4 server, and `serve.sh` keeps them as
empty cases so `STEP=N` means the same N everywhere.

| Step | Flag added | Result | Time to ready | KV pool | Max conc. @16384 | `free -h` used / avail |
|---|---|---|---|---|---|---|
| 1 | (plain) `--max-model-len 16384 --max-num-seqs 8`, `--gpu-memory-utilization 0.15` | **PASS** | 181 s | 4.78 GiB / **127,622 tok** | **7.79x** | 89 Gi / 31 Gi |
| 1b | same at `--gpu-memory-utilization 0.20` — **adopted** | **PASS** | 98 s | 11.31 GiB / **302,672 tok** | 18.47x | 95 Gi / 25 Gi |
| 2 | `--enable-prefix-caching` | **PASS** | 136 s | 11.53 GiB / **308,277 tok** | 18.82x | 95 Gi / 25 Gi |
| 3 | `--scheduling-policy priority` | **PASS** | 100 s | 11.52 GiB / **307,846 tok** | 18.79x | 95 Gi / 25 Gi |
| 4 | `--limit-mm-per-prompt '{"image":4}'` | **PASS** | 101 s | 11.90 GiB / **318,194 tok** | 19.42x | 95 Gi / 25 Gi |
| 5 | *(no flag)* JSON verdict | **PASS** | — | — | — | — |
| 6 | *(no flag)* floor latency | **PASS** | — | — | — | — |
| 7 | `--enable-auto-tool-choice --tool-call-parser qwen3_coder` | **PASS** | 101 s | 11.59 GiB / **310,002 tok** | 18.92x | 96 Gi / 25 Gi |

The "time to ready" column is `ladder.md`'s, measured from the caller's launch
stamp. Measured instead from each server log's own banner to its
`Available routes are:` line, the four cumulative-flag rows come out 2–4 s
shorter — step 2 **133 s**, step 3 **98 s**, step 4 **97 s**, step 7 **97 s**;
steps 1 (181 s) and 1b (98 s) agree exactly. The gap is the few seconds between
the caller taking its stamp and `serve.sh` exec'ing the engine, and no
conclusion here turns on it.

**Seven for seven, no failures, first attempt.** Tier A needed four attempts;
the three environment problems task 01 recorded were already fixed in the venv
and in the `serve.sh` this one was copied from.

Weight loading is 52.5–56.3 s in every row. The spread in "time to ready" is
entirely `init engine`: 96.99 s on the first launch (cold `torch.compile`),
48.06 s at step 2 (prefix caching flips the mamba cache mode to `align`, a new
compile key), 10.1–10.5 s once warm. **No FlashInfer JIT build happened at
all** — Tier A spends ~160 s on `gen_gemm_sm120_module_cutlass_fp4` because it
is NVFP4; a BF16 checkpoint needs no FP4 GEMM. Cold start 181 s against Tier A's
354 s.

**Step 1, the memory fraction.** The brief's starting 0.15 **works** — no OOM,
no startup guard, no error. It was raised to **0.20** anyway and 0.20 is the
recorded answer, because 0.15's `Maximum concurrency for 16,384 tokens per
request: 7.79x` is below the declared `--max-num-seqs 8`. Nothing in Part D
comes close to that (eight concurrent sequences at the largest Tier B prompt,
~4.8k tokens, want ~38k against a 127k pool), so 0.15 would have served this
task; it was replaced because a config whose KV pool cannot hold its own
declared concurrency is a trap for a later reader. vLLM compares the fraction
against the **total**, as predicted: `Free memory on device (48.25/121.63 GiB)
on startup. Desired GPU memory utilization is (0.15, 18.24 GiB)`. The practical
ceiling for a second engine here is about 0.40, not 0.92.

**Step 2, and the attention block size — the one genuinely new finding.** The
two lines below are quoted from the step-1 server, which prints them first
(`bench/02/logs/vllm-b-step1.log`, 16:55:46); the step-2 server prints them
identically at 17:01:58.

```
INFO 09-04 16:55:46 [interface.py:911] Setting attention block size to 528 tokens to ensure that
  attention page size is >= mamba page size.
INFO 09-04 16:55:46 [interface.py:935] Padding mamba page size by 0.76% to ensure that mamba page size
  and attention page size are exactly equal.
```

Same mechanism as Tier A — 24 of 32 layers are Gated-DeltaNet, so the attention
page must be at least the mamba page — but **528 tokens, not Tier A's
1,568/1,600**, because the block scales with hidden size and Tier B is half as
wide. Verified with two **identical** ambient-appraiser prompts from
`loadgen.build_ambient_messages` (`step2-prefix.txt`):

```
prompt: system=3000 words + user=742 words (ambient appraiser shape)
run 1: 2.560s prompt_tokens=4763 completion_tokens=37 cached_tokens=0
run 2: 1.877s prompt_tokens=4763 completion_tokens=37 cached_tokens=4752
metrics: vllm:prefix_cache_hits_total{engine="0",model_name="tier-b"} 4752.0
```

`4752 = 9 x 528` — **every complete block reused, 99.8 % of the prompt**, and
the request got 27 % faster. On Tier A the same 4k prompt caches 1,600 tokens
at best, and with MTP on the last complete block is held back too. **So moving
the ambient appraiser to Tier B does not only move it to a smaller model, it
moves it to one where its stable prefix actually caches.** The 500-token scene
text and 300-token floor prompt are still below one block and still cache
nothing; that part of task 01's finding is unchanged.

**Step 4, vision** (`step4-vision.txt`), `bench/01/vllm/probe.py vision` against
`VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b`, task 01's stdlib-generated
PNGs. Both cases correct:

```
ONE IMAGE  (truth: red square on white)
  "A red square."                                       multimodal_tokens {"image": 64}
FOUR IMAGES (truth: red square; blue circle; green horizontal stripe; yellow triangle)
  "Here are the descriptions of the images in order:

   - A solid red square.
   - A solid blue circle.
   - A solid green horizontal rectangle.
   - A solid yellow triangle."                          multimodal_tokens {"image": 256}
```

Four for four on colour and shape, in order.

**Step 5, the JSON verdict — no `response_format`, no guided decoding needed.**
The real `build_ambient_messages` prompt, five different volatile briefs,
`max_tokens=60`, `temperature=0`, `enable_thinking: false`, `priority=1` — what
Part D will send. `probe_b.py json --n 5` parses with `json.loads` and then
checks the contract (all five keys, `salience` int 0–10, `drive` in
`{social,curiosity,care,play,restless,calm}`, `suggest` in
`{hold,feel,note,act}`, `addressed` bool). **5/5 OK** (`step5-json.txt`):

```
k=0 {"salience": 1, "drive": "calm", "impulse": "lean into the quiet", "suggest": "hold", "addressed": false}
k=2 {"salience": 4, "drive": "curiosity", "impulse": "Lena's voice cuts through the dim, demanding attention.", "suggest": "note", "addressed": true}
5/5 parsed and matched the contract shape (response_format=False)
```

One JSON object, one line, no prose, no markdown fence, every enum respected.
`probe_b.py json --response-format` exists to re-run the battery with
`{"type": "json_object"}` if that changes; it was not needed. Five samples at
`temperature=0` is evidence the prompt works, not a rate — Part D's
`requests.jsonl` is where a real parse-failure rate would show.

**Step 7, tool calling and the reasoning parser.** `qwen3_coder` is **named by
the model card**, not guessed — its vLLM section carries
`--reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_coder`
verbatim. One `get_weather` definition returns a parsed call
(`step7-tools.txt`):

```
"tool_calls": [{"id": "chatcmpl-tool-9d9a444d208001ff", "type": "function",
  "function": {"name": "get_weather", "arguments": "{\"city\": \"Calgary\", \"unit\": \"celsius\"}"}}],
"finish_reason": "tool_calls"          # content is null
```

**A reasoning parser is needed, as it was for Tier A** (`step7-reasoning-parser.txt`).
Same question twice on the step-7 server:

```
thinking ON  : content '\n\nYes'   completion_tokens 178, of which reasoning_tokens 174
               reasoning: 'Thinking Process:\n\n1.  **Analyze the Request:** ...'
thinking OFF : content 'Yes'       completion_tokens 2,  reasoning_tokens 0
```

174 of 178 tokens are reasoning; without `--reasoning-parser qwen3` all of them
would land in `content` and every JSON consumer in Part D would fail to parse.
Note the field in this vLLM's response is **`reasoning`**, not
`reasoning_content` — worth knowing before writing a client. Task 01's
client-side `chat_template_kwargs {"enable_thinking": false}` still does the
heavier lifting (it removes the tokens rather than relocating them); both are
kept.

### Step 6: the floor classifier beats Tier A on both numbers

`probe_b.py floor --n 20` against Tier B on an otherwise idle box — same
prompts, sampling and streaming-TTFT method as `bench/01/floor_probe.py`, which
was left untouched (`step6-floor.txt`).

| | Tier A (27B NVFP4 + MTP, 10 req, task 01) | **Tier B (4B BF16, 20 req)** | ratio |
|---|---|---|---|
| TTFT mean | 0.402 s | **0.160 s** | **0.40x** |
| TTFT median | 0.417 s | **0.144 s** | 0.35x |
| TTFT min / max | 0.289 / 0.426 s | **0.101 / 0.192 s** | |
| total mean | 0.537 s | **0.294 s** | **0.55x** |
| total median | 0.550 s | **0.288 s** | 0.52x |
| total min / max | — | **0.197 / 0.345 s** | |
| completion_tokens | 3–4 | 3–4 | same |

**Tier B must beat both, and it does: 2.5x on TTFT, 1.8x on total.** On TTFT the
distributions do not overlap at all: Tier B's *worst* of 20 is 0.192 s against
Tier A's *best* of 10 at 0.289 s. Tier B's worst end-to-end total, 0.345 s,
still beats Tier A's worst TTFT of 0.426 s, and 0.345 s against a 1.0 s deadline
is 2.9x of headroom on an idle box. (Task 01 recorded no min/max for Tier A's
total, which is why the table's Tier A total row stops at the median.)

The split is the interesting part. Tier A: 0.537 − 0.402 = **0.135 s of decode**.
Tier B: 0.294 − 0.160 = **0.134 s of decode**. **All of the gain is in prefill
and fixed overhead; decode is identical to within a millisecond.** Tier B emits
the same 3–4 tokens at roughly the rate Tier A manages with MTP. That is the
measured confirmation of the scoping argument for BF16: a smaller *parameter
count* moved the number that mattered, and a smaller *quantization* would have
moved only the 0.134 s that did not.

Verdicts were sane — **15 `SILENT`, 5 `RESPOND`** (`RESPOND` at k=0, 1, 6, 14,
15, which are exactly the five 3-token replies), no malformed output, no
explanation. `ladder.md`'s prose said "13 / 7"; that was a miscount against the
per-request rows quoted directly beneath it in the same file. The rows win, and
`ladder.md` has been corrected. This is an idle-server number; whether it survives the full ambient
load is Part D's question.

### The final configuration

```
/home/ryan/venvs/vllm/bin/vllm serve Qwen/Qwen3.5-4B \
    --host 127.0.0.1 \
    --port 8004 \
    --served-model-name tier-b \
    --revision 851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a \
    --tensor-parallel-size 1 \
    --enable-prompt-tokens-details \
    --gpu-memory-utilization 0.20 \
    --reasoning-parser qwen3 \
    --max-model-len 16384 \
    --max-num-seqs 8 \
    --enable-prefix-caching \
    --scheduling-policy priority \
    --limit-mm-per-prompt '{"image":4}' \
    --enable-auto-tool-choice \
    --tool-call-parser qwen3_coder
```

Equivalently `GPU_MEM_UTIL=0.20 STEP=7 DETACH=1 bench/02/vllm-b/serve.sh`, which
exports the venv `PATH` itself; `HF_HUB_OFFLINE=1` was inherited from the calling
shell (the log confirms it took effect) rather than set by the script.

### The two servers Part D inherits

| | Tier A | Tier B |
|---|---|---|
| PID | **604376** (engine core 604751) | **605850** (engine core 606020) |
| Endpoint | `http://127.0.0.1:8000` | `http://127.0.0.1:8004` |
| Model id | `tier-a` | `tier-b` |
| Repo @ revision | `unsloth/Qwen3.8-27B-NVFP4` @ `57926baca9…` | `Qwen/Qwen3.5-4B` @ `851bf6e806…` |
| `--gpu-memory-utilization` | 0.50 | 0.20 |
| `--max-model-len` / `--max-num-seqs` | 65536 / 8 | 16384 / 8 |
| KV pool | 36.21 GiB / **815,689 tok**, 12.45x | 11.55 GiB / **308,709 tok**, 18.84x |
| Launched / ready | 17:12:46 / 17:16:37 (231 s) | 17:16:42 / 17:18:22 (100 s) |
| Log | `bench/02/logs/vllm-a-simul.log` | `bench/02/logs/vllm-b-final.log` |
| Warm | yes, `bench/01/warmup.py` at 17:18 | yes, `VLLM_BASE=…:8004 SERVED=tier-b bench/01/warmup.py` at 17:18 |

Both logs carry the simultaneous-start test's name because that test is what
last restarted them; the servers themselves are the **sequential** restore.
`bench/01/warmup.py` gained `VLLM_BASE` / `SERVED` env overrides in this task —
a two-line change, defaults identical to task 01's hardcoded values, using the
same variable names `bench/01/vllm/probe.py` already used — so the same warm-up
can target either server. That is the only edit `bench/01/` needed for Part B;
Parts E, F and G edit four more files there, all listed in Part F.

### `free -h` with both servers up

```
$ free -h                                        # 2026-09-04T17:18:51Z, both warm and idle
               total        used        free      shared  buff/cache   available
Mem:           121Gi        99Gi       1.3Gi       709Mi        22Gi        21Gi
Swap:           15Gi       1.3Gi        14Gi
$ grep MemAvailable /proc/meminfo
MemAvailable:   22923516 kB
```

| State | `free -h` used | available |
|---|---|---|
| nothing running | 6.9 Gi | 114 Gi |
| Tier A alone at 0.70 (task 01) | 95 Gi | 26 Gi |
| Tier A alone at 0.50 (Part A) | 70 Gi | 50 Gi |
| **Tier A 0.50 + Tier B 0.20** | **99 Gi** | **21 Gi** |

Part A freed 24 GiB and Tier B took 29 GiB of it, so the box ends 5 GiB tighter
than task 01 left it — with a second model serving. Swap in use went from
1.2 GiB (every Part A reading) to 1.3 GiB with both engines up: 0.1 GiB over the
whole of Part B, i.e. nothing is being paged out to make room.

### Idle GPU power at 1 Hz, both servers up

`bench/02/vllm-b/idle-both-1hz.csv`, 62 samples, 17:10:59–17:12:00, both engines
up, warm, receiving nothing:

```
nvidia-smi --query-gpu=timestamp,power.draw,temperature.gpu,clocks.sm,utilization.gpu --format=csv -l 1
```

| | mean | p50 | p90 | min | max |
|---|---|---|---|---|---|
| power.draw | **10.89 W** | 10.90 | 11.26 | 10.35 | 11.57 |
| temperature.gpu | **44.0 C** | 44 | 45 | 43 | 46 |
| clocks.sm | **2409.6 MHz** | 2411 | 2411 | 2405 | 2411 |
| utilization.gpu | 0.26 % | 0 | 2 | 0 | 2 |

Task 01 measured Tier A **alone** idle at 12.59 W, 50 C, 2411 MHz. **Two idle
engines draw slightly less than task 01's single-engine figure** and run 6 C
cooler, so an idle vLLM engine costs essentially nothing in the GPU domain and
task 01's higher number is the tail of the load that had just finished. The SM
clock is pinned at 2405–2411 MHz throughout — there is no idle downclock to
confuse Part D's throttle analysis.

### Sequential vs simultaneous start: the second engine fails

Full transcript `bench/02/vllm-b/simultaneous-start.txt`; logs
`bench/02/logs/vllm-{a,b}-simul.log`.

`CLAUDE.md` says the RRRobot "sequential engine start" rule is a hypothesis
here, not an inherited fact. **It is confirmed, and the mechanism is not the one
task 01's failure 2 would suggest.**

Both servers were stopped (`free -h`: 6.9 Gi used, 114 Gi available), then both
launched in the same wall-clock second, 17:12:46. Tier A survived and served.
**Tier B died 89 s later:**

```
(EngineCore pid=604712) INFO 09-04 17:14:06 [gpu_model_runner.py:5515] Model loading took 8.61 GiB memory and 59.491797 seconds
(EngineCore pid=604712) INFO 09-04 17:14:15 [gpu_worker.py:578] Available KV cache memory: -21.04 GiB
(EngineCore pid=604712) ERROR 09-04 17:14:15 [core.py:1346]   File ".../vllm/v1/core/kv_cache_utils.py", line 738, in _check_enough_kv_cache_memory
(EngineCore pid=604712) ERROR 09-04 17:14:15 [core.py:1346] ValueError: No available memory for the cache blocks. Try increasing
  `gpu_memory_utilization` when initializing the engine (this flag also controls CPU memory reservation
  on the CPU backend, despite its name). See https://docs.vllm.ai/en/latest/configuration/conserving_memory/ for more details.
(APIServer pid=604417) RuntimeError: Engine core initialization failed. See root cause above. Failed core proc(s): {}
```

**`Available KV cache memory: -21.04 GiB`** is the whole story. It did **not**
fail on vLLM's startup guard (`Free memory on device … is less than desired GPU
memory utilization`) — both processes passed that, because at 17:12:46 neither
had allocated anything and 114 GiB was free. It failed one phase later, in KV
sizing, where vLLM computes

```
pool = gpu_memory_utilization x TOTAL  -  (everything the device reports consumed at profile time)
```

On a unified-memory part "the device" is the whole box, so Tier A's 21.81 GiB of
weights — still streaming in at 17:14:15, since Tier A did not finish loading
until 17:16:03 — were charged against Tier B's 24.33 GiB budget.

Three consequences, all now written into `deploy/`:

1. **Start order is a hard dependency, not a preference.** The second engine
   must not reach its profiling phase until the first has finished loading.
2. **The error message points at the wrong fix.** "Try increasing
   `gpu_memory_utilization`" is backwards: a larger fraction for Tier B while
   Tier A is loading makes the collision worse.
3. **It is a race, so it will not fail every time.** A Tier B that wins could
   size a pool against a half-loaded Tier A and then serve quietly with a KV
   pool it never intended — worse than a crash.

Restore, sequentially, in the same transcript: Tier A healthy 17:16:38 (KV
36.21 GiB / 815,689 tok — the raw carries three stamps for this one event and
they are not reconciled here: the server log's `Available routes are:` line at
**17:16:37**, `ladder.md`'s "Tier A healthy" at **17:16:38**, and
`simultaneous-start.txt`'s at **17:16:42**, which is the poll that noticed. Only
17:16:37 is arithmetically consistent with the 231 s in the table above), Tier B
started 17:16:42, healthy 17:18:22 (KV
11.55 GiB / 308,709 tok), both then warmed. That is the layout above.

### `deploy/`

- **`deploy/tier-b-vllm.service`** — new, a user unit, **draft and never
  started**, marked so in its own header exactly as Tier A's is. It mirrors
  Tier A's: `Type=simple`, `HF_HUB_OFFLINE=1`, the `PATH` that puts the venv's
  `ninja` in reach, `KillMode=control-group`, `OOMScoreAdjust=-100`,
  `Restart=on-failure`, `TimeoutStartSec=900` (measured 181 s cold / ~100 s
  warm). It adds `After=…tier-a-vllm.service`, a commented-out
  `Requires=tier-a-vllm.service` with the trade-off written down, and the real
  barrier — because `After=` alone is not enough, systemd calling a
  `Type=simple` service "started" the moment it forks while Tier A needs another
  ~230 s:

  ```
  ExecStartPre=/bin/sh -c 'for i in $(seq 1 600); do curl -sf -m 2 http://127.0.0.1:8000/health >/dev/null && exit 0; sleep 1; done; echo "tier-a on :8000 did not become healthy in 600 s; refusing to start tier-b (see the start-order comment in this unit)" >&2; exit 1'
  ```

- **`deploy/tier-a-vllm.service`** — gains the same start-order and
  memory-dependency block (the two fractions, the −21.04 GiB failure verbatim,
  the formula, the start/stop order, and the two consequences for `Restart=` and
  `Requires=`), and its `ExecStart` is updated from `--gpu-memory-utilization
  0.70` to **`0.50`** to match what Part A actually runs, with the KV-pool
  comment corrected to the measured 32.7–36.2 GiB / 737k–816k tokens. **Part E
  edits this same unit again**, swapping its `--speculative-config` to DFlash2
  and adding the smaller KV pool that comes with it; the committed unit is the
  Part E version, and Part E's "Changes made" list is the authority on it.

Neither unit has been installed or started: the GX10 session has no sudo, and
enabling either as a user unit would take a port away from the servers Part D
needs.

### Open items from Part B

- `--speculative-config` on Tier B is **untested**. The MTP head is in the
  checkpoint (15 `mtp.*` tensors) and the model card names `qwen3_next_mtp` as
  the method string. It is not in the brief's ladder and was not tried. It is
  the first lever if Tier B's decode ever binds — though step 6 says decode is
  not the term that matters for the floor classifier.
- `--gpu-memory-utilization 0.15` is a known-good fallback with a 127k-token
  pool, if Tier B ever has to shrink for STT/TTS.
- Only the BF16 checkpoint was downloaded. It loaded first try, so neither
  fallback was fetched.

## Part C: fix the sampler and extend the load generator

Done 2026-09-04 16:45–16:52 UTC. No server was contacted: every check below is
`--dry-run`, `ast.parse`, or an offline import of the module. Files written:
`bench/02/gpu_sample.sh`, `bench/02/loadgen.py`, `bench/02/loadgen.diff`,
`bench/02/README.md`.

### C1. `bench/02/gpu_sample.sh` — the 1 Hz sampler

Copy of `bench/01/gpu_sample.sh` with `INTERVAL=1`. Same `$1 DURATION_SECONDS`
/ `$2 OUTPUT_CSV` interface, same header row, and **every column kept**:

```
iso_timestamp,gpu_power_w,gpu_temp_c,gpu_sm_mhz,gpu_mem_mhz,gpu_util_pct,gpu_mem_used_mib,throttle_reasons,load1,mem_available_kb
```

including `clocks_throttle_reasons.active`, `load1` from `/proc/loadavg` and
`MemAvailable` from `/proc/meminfo`. One behaviour change beyond the interval:
task 01's scheduler slept a whole number of seconds to the next tick, which is
fine at 10 s but would drift or drop samples at 1 s, because `nvidia-smi` takes
0.2–0.5 s here. The task 02 copy computes the next absolute tick from a
fractional start time and sleeps the fraction:

```bash
next_f=$(awk -v s="$START_F" -v i="$INTERVAL" -v k="$k" 'BEGIN{printf "%.3f", s + k * i}')
sleep_for=$(awk -v a="$next_f" -v b="$(date +%s.%N)" 'BEGIN{d=a-b; if (d<0) d=0; printf "%.3f", d}')
```

**Verification — 10 s run, 10 rows, no drift.**

```
$ time bash bench/02/gpu_sample.sh 10 /tmp/.../gpu10.csv
gpu_sample.sh: 10s at 1s intervals -> /tmp/.../gpu10.csv
gpu_sample.sh: done, 9s elapsed, output /tmp/.../gpu10.csv
real    0m9.061s
```

11 lines out (1 header + **10 data rows**), timestamps exactly one second apart:

```
iso_timestamp,gpu_power_w,gpu_temp_c,gpu_sm_mhz,gpu_mem_mhz,gpu_util_pct,gpu_mem_used_mib,throttle_reasons,load1,mem_available_kb
2026-09-04T16:45:31+00:00,10.98,42,2405,NA,1,NA,0x0000000000000000,1.67,88827028
2026-09-04T16:45:32+00:00,10.97,42,2405,NA,2,NA,0x0000000000000000,1.67,88732608
2026-09-04T16:45:33+00:00,11.07,42,2405,NA,5,NA,0x0000000000000000,1.67,88609264
2026-09-04T16:45:34+00:00,10.87,42,2405,NA,2,NA,0x0000000000000000,1.67,88390796
2026-09-04T16:45:35+00:00,10.97,42,2405,NA,2,NA,0x0000000000000000,1.62,88130196
2026-09-04T16:45:36+00:00,11.04,42,2405,NA,1,NA,0x0000000000000000,1.62,87870320
2026-09-04T16:45:37+00:00,10.95,42,2405,NA,2,NA,0x0000000000000000,1.62,87815200
2026-09-04T16:45:38+00:00,10.96,42,2405,NA,2,NA,0x0000000000000000,1.62,87715672
2026-09-04T16:45:39+00:00,10.87,42,2405,NA,2,NA,0x0000000000000000,1.62,87653456
2026-09-04T16:45:40+00:00,10.94,42,2405,NA,5,NA,0x0000000000000000,1.65,87472136
```

(Sampled with no load generator running and Tier A not serving requests, so
these are idle-ish numbers, not a measurement: 10.9–11.1 W, 42 °C, SM 2405 MHz,
throttle bitmask `0x0`. `gpu_mem_mhz` and `gpu_mem_used_mib` are `NA` on GB10
because memory is unified, exactly as in task 01.)

**File size for a 60-minute run.** Measured: header 130 B, data 810 B over 10
rows = **81 B/row**. A 60-minute run is 3,600 rows:

```
130 + 3600 x 81 = 291,730 B = 285 KiB (0.29 MB)
```

Loaded rows are within a few bytes of that (the wide fields — `power.draw` at
two decimals, `util` at two digits, `mem_available_kb` at eight — are already
at full width in the sample above), so **~285 KiB, call it under 300 KiB** for
3,600 rows. The `split-60m` file came out at 298,449 B = **291.5 KiB**, because
`run_part_d.sh` runs the sampler for `duration + 60` s and it therefore holds
3,660 rows, not 3,600; the "under 300 KiB" bound survives that. The whole task's
`gpu.csv` set (30 + 30 + 60 min) is 602,023 B, under 1 MB. (`gpu_sample.sh`'s own
header comment still says "~95 bytes a row … ~340 KB"; that estimate predates the
measurement and has been corrected in the script.)

### C2. `bench/02/loadgen.py` — two additions

Copy of `bench/01/loadgen.py`. Diff: **`bench/02/loadgen.diff`** =
`diff -u bench/01/loadgen.py bench/02/loadgen.py`, 433 lines, 23 hunks,
188 lines added and 52 removed. Every hunk is one of:

| what | where |
|---|---|
| module docstring says what the two additions are | top of file |
| `TIER_B_STREAMS = ("ambient", "scene", "floor")` | constants |
| `FLOOR_DEADLINE_S` demoted to "default only" | constants |
| `_server()`, `build_routes()`, `routing_lines()` | new, above `class LoadGen` |
| `LoadGen.__init__` builds `self.servers` / `self.routes` / `self.floor_deadline`; `metrics_samples` becomes a dict keyed by target | `LoadGen.__init__` |
| `build_request` uses `self.floor_deadline` instead of the constant | `build_request` |
| `fire()` picks `route = self.routes[stream]`, sends `route["model"]`, records `target` / `target_base_url` / `target_model`, posts to `route["chat_url"]` | `fire`, `_stream_once` |
| `scrape()` loops over both servers into `scrape_one()`; `metrics.prom.gz` sample headers gain `target=` and `url=` | `scrape` |
| `metric_deltas()` returns Tier A's task-01 shape at the top level **plus** `["servers"][target]`; `spec_decode_available` added | `metric_deltas`, `server_deltas` |
| summary gains `config.routing`, `config.tier_b_*`, `config.floor_deadline_s`, `headline.background_ttft_p50_by_target`, `headline.floor_target`, `per_stream.*.target` | `summarise` |
| `render_summary` prints the routing line, a target column, TTFT by target, and a per-server metrics block that says "no speculator" instead of printing zeros | `render_summary` |
| three new flags | `parse_args` |

No other behaviour changed. Specifically: the prompt builders, the fixed
schedules and offsets, the seeds, `--priority-mode send` semantics (still
`"priority": 0` interactive / `1` background, now sent to **whichever** server
the stream is routed to), the thinking kwargs, the warm-up window, the TTFT
definition and the percentile maths are untouched. With no `--tier-b-*` flag
the routing table is all-Tier-A and the file behaves exactly as task 01's;
`vllm_metrics` keeps task 01's flat Tier A keys at the top level so
`bench/01/compare_runs.py` still reads a task 02 `summary.json`.

New flags:

- `--tier-b-base-url URL` — ambient, scene and floor go to Tier B; interactive
  stays on Tier A.
- `--tier-b-model NAME` — model name for Tier B, default `--model`.
- `--floor-deadline SECONDS` — default `1.0`, replacing the hard-coded value.

### C3. Checks run (no server contacted)

```
$ python3 -c "import ast; ast.parse(open('bench/02/loadgen.py').read()); print('ast.parse OK')"
ast.parse OK
```

`--dry-run` with no server and no Tier B flags (prompt-size table unchanged
from task 01; tail shown):

```
$ /home/ryan/venvs/vllm/bin/python bench/02/loadgen.py --dry-run --model x
...
  per-request text prompt totals (image tokens not included):
    interactive  ~17500 tok
    ambient      ~4989 tok
    scene        ~649 tok
    floor        ~445 tok
  prefix determinism: rebuild identical = True (interactive), True (ambient)
  requests per hour: {'interactive': 120, 'ambient': 360, 'scene': 180, 'floor': 120} (total 780)
  floor deadline: 1 s

  routing (1 server):
      stream      target   model             endpoint
      interactive tier-a   x                 http://127.0.0.1:8000/v1/chat/completions
      ambient     tier-a   x                 http://127.0.0.1:8000/v1/chat/completions
      scene       tier-a   x                 http://127.0.0.1:8000/v1/chat/completions
      floor       tier-a   x                 http://127.0.0.1:8000/v1/chat/completions
      /metrics    tier-a                     http://127.0.0.1:8000/metrics
```

`--dry-run` with the split routing:

```
$ /home/ryan/venvs/vllm/bin/python bench/02/loadgen.py --dry-run --model tier-a \
      --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b
...
  floor deadline: 1 s

  routing (2 servers):
      stream      target   model             endpoint
      interactive tier-a   tier-a            http://127.0.0.1:8000/v1/chat/completions
      ambient     tier-b   tier-b            http://127.0.0.1:8004/v1/chat/completions
      scene       tier-b   tier-b            http://127.0.0.1:8004/v1/chat/completions
      floor       tier-b   tier-b            http://127.0.0.1:8004/v1/chat/completions
      /metrics    tier-a                     http://127.0.0.1:8000/metrics
      /metrics    tier-b                     http://127.0.0.1:8004/metrics
```

That is the routing the brief asks for: interactive on Tier A, the three
background streams on Tier B, both `/metrics` endpoints scraped.

Two further offline checks, importing the module and driving it with a dummy
HTTP client that raises (so no socket is opened) — these confirm the record
fields and the summary renderer, which `--dry-run` does not reach:

```
interactive  -> tier-a  http://127.0.0.1:8000/v1     model=tier-a
ambient      -> tier-b  http://127.0.0.1:8004/v1     model=tier-b
scene        -> tier-b  http://127.0.0.1:8004/v1     model=tier-b
floor        -> tier-b  http://127.0.0.1:8004/v1     model=tier-b
```

and, with synthetic counters where Tier B exports no spec-decode metrics:

```
-- vLLM /metrics deltas over the run ---------------------------
[tier-a]
  2 samples over 60.0 s from http://127.0.0.1:8000/metrics
  prefix cache  hits 900  queries 1000  hit rate 0.9000
  spec decode   accepted 500  draft 1000  acceptance 0.5000
  preemptions   2
[tier-b]
  2 samples over 60.0 s from http://127.0.0.1:8004/metrics
  prefix cache  hits 400  queries 800  hit rate 0.5000
  spec decode   not exported by this server (no speculator)
  preemptions   0
```

`--floor-deadline 1.5` was confirmed to reach `build_request` (returns a
1.5 s deadline) and to appear in `config.floor_deadline_s` and in the summary
header line. **No load was run against any server in Part C.**

### C4. `bench/02/README.md`

Written: the three Part D run commands (`all-on-a-30m` with no tier-b flags,
`split-30m` and `split-60m` with them), the 1 Hz sampler alongside each, the
`--dry-run` invocation, what the two new flags do, and a table of the new
`requests.jsonl` and `summary.json` fields.

## Part D: the split runs

Full tables, the 1 Hz power comparison and the raw numbers:
`bench/02/runs/COMPARISON.md`. Raw output per run under
`bench/02/runs/<name>/` (`requests.jsonl`, `metrics.prom.gz`, `summary.json`,
`summary.txt`, `gpu.csv`, `snapshot-min30.txt`, `warmup-a.txt`,
`warmup-b.txt`, `server-log-watch.txt`, `loadgen.log`, `run-meta.txt`).

### Method

| | |
|---|---|
| Servers | **Not restarted at any point in Part D.** Tier A PID **604376**, `http://127.0.0.1:8000`, model `tier-a`, `unsloth/Qwen3.8-27B-NVFP4` @ `57926baca9…`, `--gpu-memory-utilization 0.50 --max-model-len 65536 --max-num-seqs 8 --enable-prefix-caching --scheduling-policy priority --speculative-config '{"method":"mtp","num_speculative_tokens":3}' --kv-cache-dtype fp8`, log `bench/02/logs/vllm-a-simul.log`. Tier B PID **605850**, `http://127.0.0.1:8004`, model `tier-b`, `Qwen/Qwen3.5-4B` @ `851bf6e806…`, `--gpu-memory-utilization 0.20 --max-model-len 16384 --max-num-seqs 8 --enable-prefix-caching --scheduling-policy priority`, no speculator, log `bench/02/logs/vllm-b-final.log`. Full commands in Parts A and B above. vLLM 0.28.0 in `/home/ryan/venvs/vllm`, driver 580.173.02 / CUDA 13.0. |
| Before every run | both `/health` checked for 200, then `bench/01/warmup.py` against **each** server — `/home/ryan/venvs/vllm/bin/python bench/01/warmup.py` for Tier A and `VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b /home/ryan/venvs/vllm/bin/python bench/01/warmup.py` for Tier B (replies in `<run>/warmup-a.txt`, `<run>/warmup-b.txt`). |
| GPU sampling | `bash bench/02/gpu_sample.sh <duration+60> bench/02/runs/<run>/gpu.csv`, started detached one second before the load generator. **1 Hz confirmed after each run:** 1,860 / 1,860 / 3,660 data rows, median sample interval 1.00 s (the Acceptance section's one-liner counts *lines*, so it reports 1,861 / 1,861 / 3,661 — the same files, plus the header) (`bench/02/compare_runs.py`, row "gpu.csv rows / median sample interval"). |
| At minute 30 of each run | `date -Is`, `free -h`, `nvidia-smi`, and both servers' `/metrics` filtered to `prefix_cache\|spec_decode\|preempt\|num_requests`, into `<run>/snapshot-min30.txt` (minute 29 of the two 30-minute runs, so the load is still running; minute 30 of `split-60m`). |
| Aggregation | `bench/02/compare_runs.py` (new in this task; `bench/01/compare_runs.py` still reads these `summary.json` files but cannot see per-stream target, Tier B's metrics, the 1 Hz power percentiles, or a floor miss rate at any deadline but the one the run used). |
| Load generator | `bench/02/loadgen.py`, `--priority-mode send`, thinking off on all four streams (loadgen default), 60 s warm-up excluded from every statistic, as in task 01. |

The three commands, exactly as run (each launched detached with `nohup`, with
the sampler started one second earlier):

```bash
/home/ryan/venvs/vllm/bin/python bench/02/loadgen.py --model tier-a \
    --priority-mode send --duration 1800 --floor-deadline 30 \
    --out bench/02/runs/all-on-a-30m

/home/ryan/venvs/vllm/bin/python bench/02/loadgen.py --model tier-a \
    --priority-mode send --duration 1800 \
    --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b \
    --out bench/02/runs/split-30m

/home/ryan/venvs/vllm/bin/python bench/02/loadgen.py --model tier-a \
    --priority-mode send --duration 3600 \
    --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b \
    --out bench/02/runs/split-60m
```

Each of the three was driven by `bench/02/run_part_d.sh NAME DURATION
SNAPSHOT_AFTER_S [loadgen args...]`, which is the wrapper that did the health
checks, both warm-ups, the detached sampler, the detached load generator, the
minute-30 snapshot and the after-the-fact server-log grep, and wrote
`<run>/run-meta.txt`:

```bash
bash bench/02/run_part_d.sh all-on-a-30m 1800 1740 --floor-deadline 30
bash bench/02/run_part_d.sh split-30m 1800 1740 \
    --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b
bash bench/02/run_part_d.sh split-60m 3600 1800 \
    --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b
```

| run | started → ended (ISO, box clock = UTC) | layout |
|---|---|---|
| `all-on-a-30m` | 2026-09-04T17:30:36.435 → 18:00:36.447 (1,800 s) | all four streams on Tier A; Tier B up, warm, receiving nothing |
| `split-30m` | 2026-09-04T18:04:16.796 → 18:34:16.819 (1,800 s) | interactive on A; ambient, scene, floor on B |
| `split-60m` | 2026-09-04T18:37:00.571 → 19:37:00.592 (3,600 s) | same, 60 minutes — the acceptance run |

Times are `summary.json → config.started / config.ended` in each run
directory.

### One deliberate difference in the control run, and why

`all-on-a-30m` used **`--floor-deadline 30`**; the two split runs used the
default 1.0 s. The brief asks this run for the full distribution of floor
TTFT and total, and at a 1.0 s deadline the client aborts every floor fire at
1.0 s, leaving `ttft_s` null in every record — which is precisely what task
01 recorded (292 nulls in 292 fires) and why the question "what deadline
*would* Tier A have passed" could not be answered from it. With the deadline
moved out of the way the fires complete and the 1.0 s miss rate is recomputed
from the same records (`bench/02/compare_runs.py`, row "floor misses at
1.0 s"), giving 58 / 58 = 100.0 %, identical to what a 1.0 s deadline would
have recorded. The cost is that Tier A finishes each floor verdict instead of
aborting at 1.0 s, so it generates the verdict's decode tokens — measured over
the 58 fires, **mean 3.6 and max 4 tokens each**, not the 24 of `MAXTOK_FLOOR`,
which is only the ceiling. The control run is therefore very slightly *heavier*
than task 01's, which biases the interactive comparison in the split's favour,
and the split still lost it.

### The three runs, side by side

| metric | `all-on-a-30m` | `split-30m` | `split-60m` |
|---|---|---|---|
| routing (interactive / ambient / scene / floor) | A / A / A / A | A / B / B / B | A / B / B / B |
| client floor deadline | 30 s | 1.0 s | 1.0 s |
| interactive TTFT p50 | **3.271 s** | 4.904 s | **4.874 s** |
| interactive TTFT p95 | 4.545 s | 5.030 s | 5.057 s |
| interactive decode p50 | 13.99 tok/s | 12.04 tok/s | 10.50 tok/s |
| interactive turn total p50 | 6.412 s | 8.074 s | 8.224 s |
| ambient TTFT p50 [target] | 1.838 s [A] | 0.378 s [B] | 0.378 s [B] |
| scene TTFT p50 [target] | 2.099 s [A] | 0.381 s [B] | 0.379 s [B] |
| floor TTFT p50 / p95 [target] | 2.488 / 2.740 s [A] | 0.475 / 0.607 s [B] | 0.462 / 0.621 s [B] |
| **floor misses at 1.0 s** | **58 / 58 = 100.0 %** | **0 / 58 = 0.0 %** | **0 / 118 = 0.0 %** |
| requests (total / scored) | 390 / 377 | 390 / 377 | 780 / 767 |
| errors (non-timeout) / timeouts | 0 / 0 | 0 / 0 | 0 / 0 |
| restarts / OOM | none / none | none / none | **none / none** |
| interactive prompt / cached tokens p50 | 15,324 / 11,200 | 15,324 / 11,200 | 15,326 / 11,200 |
| prefix cache hit rate, Tier A | 0.5048 (960,000 / 1,901,793) | 0.7328 (673,600 / 919,275) | 0.7309 (1,344,000 / 1,838,788) |
| prefix cache hit rate, Tier B | n/a (unused) | 0.6255 (614,592 / 982,518) | 0.6287 (1,235,520 / 1,965,259) |
| MTP acceptance on Tier A | 0.7319 (11,921 / 16,287) | 0.4962 (1,380 / 2,781) | 0.4785 (2,785 / 5,820) |
| preemptions (A / B) | 0 / n/a | 0 / 0 | 0 / 0 |
| GPU power mean / p50 / p90 / max, 1 Hz | 31.9 / 23.4 / 65.6 / 71.0 W | 25.1 / 22.3 / 46.2 / 62.0 W | 25.9 / 23.6 / 47.1 / 56.8 W |
| GPU util mean / p90 | 52.6 / 96 % | 50.5 / 96 % | 49.4 / 96 % |
| GPU temp max | 70 °C | 63 °C | 67 °C |
| SM clock min / mean | 2366 / 2406 MHz | 2379 / 2402 MHz | 2372 / 2404 MHz |
| throttle reasons seen | `0x0` only | `0x0` only | `0x0` only |
| `MemAvailable` min | 20.1 GiB | 20.1 GiB | 20.4 GiB |
| `free -h` at minute 30 (used / available) | 100 Gi / 21 Gi @ 17:59:36 | 101 Gi / 20 Gi @ 18:33:16 | 100 Gi / 20 Gi @ 19:07:00 |
| `gpu.csv` **data** rows / median interval | 1,860 / 1.00 s | 1,860 / 1.00 s | 3,660 / 1.00 s |

Sources: every row above the GPU block is `summary.json` (`headline`,
`per_stream`, `totals`, `vllm_metrics.servers.<target>`); the "floor misses at
1.0 s" row is recomputed from `requests.jsonl`; the GPU block is `gpu.csv`;
`free -h` is `snapshot-min30.txt`; restarts/OOM is `server-log-watch.txt`.
All of it is emitted by
`/home/ryan/venvs/vllm/bin/python bench/02/compare_runs.py bench/02/runs/all-on-a-30m bench/02/runs/split-30m --final bench/02/runs/split-60m --floor-dist bench/02/runs/all-on-a-30m`.

**Box state applies to every absolute number in this table.** The
`gnome-shell` CPU contamination recorded in Part E, "Box state, per run"
(Ryan's desktop session holding >400 % CPU since about 05:50Z) was present
throughout Part D: `gpu.csv`'s own `load1` column reads mean 4.07 / 6.03 / 4.40
and max 9.01 / 10.99 / 8.62 across the three runs, with both engines idle
between fires. The GPU-domain columns (power, temperature, clock, throttle) are
unaffected by it, but the interactive decode tok/s row and the TTFT rows are
depressed by an unknown amount inside the 8-30 % band `tuned-recipes.md` §6.2
gives for box load. The three-way comparison survives it — the confound is the
same in all three runs — and so does the contention probe, which was taken
under the same load.

### Against task 01's `final-60m`

Same load generator, same four streams; Tier A went from
`--gpu-memory-utilization` 0.70 to 0.50 and the sampler from 10 s to 1 Hz. The
outer two columns are 60-minute runs and the middle one is 30 minutes, which is
why its counts are half — the rates and percentiles are what is being compared.

| metric | task 01 `final-60m`<br>all on A, gmu 0.70, 10 s sampler | `all-on-a-30m`<br>all on A, gmu 0.50, 1 Hz | `split-60m`<br>split, 1 Hz |
|---|---|---|---|
| interactive TTFT p50 / p95 | 3.233 / 4.341 s | 3.271 / 4.545 s | 4.874 / 5.057 s |
| interactive decode p50 | 13.57 tok/s | 13.99 tok/s | 10.50 tok/s |
| ambient / scene TTFT p50 | 1.828 / 2.086 s | 1.838 / 2.099 s | 0.378 / 0.379 s |
| floor misses at 1.0 s | 118 / 118 = 100 % | 58 / 58 = 100 % | **0 / 118 = 0 %** |
| prefix cache hit rate, Tier A | 0.5114 | 0.5048 | 0.7309 |
| MTP acceptance on Tier A | 0.7408 | 0.7319 | 0.4785 |
| preemptions | 0 | 0 | 0 |
| GPU power mean | 14.2 W *(aliased low)* | 31.9 W | 25.9 W |
| `MemAvailable` min | 25.6 GiB | 20.1 GiB | 20.4 GiB |
| errors / restarts / OOM | 0 / none / none | 0 / none / none | 0 / none / none |

Task 01's column is copied from `bench/01/runs/COMPARISON.md`. Taking 20 GiB
of Tier A's KV pool and giving it to a second engine cost the all-on-A
configuration nothing measurable: interactive TTFT p50 3.233 → 3.271 s
(+1.2 %, inside the run-to-run spread task 01 recorded) and decode 13.57 →
13.99 tok/s.

### The floor distribution on Tier A alone (`all-on-a-30m`)

58 post-warm-up fires, all of which produced a first content token because
the client deadline was 30 s. From
`bench/02/runs/all-on-a-30m/requests.jsonl` via `bench/02/compare_runs.py
--floor-dist`:

| statistic | floor TTFT (s) | floor total (s) |
|---|---|---|
| min | 2.080 | 2.219 |
| mean | 2.424 | 2.568 |
| p50 | 2.488 | 2.630 |
| p90 | 2.703 | 2.854 |
| p95 | **2.740** | 2.889 |
| p99 | 2.866 | 3.017 |
| max | 2.942 | 3.094 |

| deadline | misses / 58 | miss rate | passes at 95 %? |
|---|---|---|---|
| 1.0 s | 58 | 100.0 % | no |
| 1.5 s | 58 | 100.0 % | no |
| 2.0 s | 58 | 100.0 % | no |
| 2.5 s | 29 | 50.0 % | no |
| 3.0 s | 0 | **0.0 %** | **yes** |

For contrast, on Tier B under the same load the floor stream is p50 0.462 s,
p95 0.621 s, max 0.668 s (`bench/02/runs/split-60m/requests.jsonl`), so 1.0 s
is passed with 0.38 s of headroom at p95.

### Why interactive TTFT got worse, measured

Tier A serves **fewer** streams in the split runs and is slower, which is not
what the layout predicts, so it was isolated rather than argued about.
Neither engine ever queued: over `split-60m`, Tier A logged `Waiting: 0` in
all **331** of its engine samples with `Running:` never above 1, and Tier B
`Waiting: 0` in all **360** with `Running:` never above 2. The counts are the
addendum's, recomputed by `bench/02/part_d_addendum.py` section 1(b) over the
`summary.json` window; `bench/02/runs/COMPARISON.md` gave 370 / 391 for the same
quantity, which was a wider line window and has been corrected there. Nothing in
`server-log-watch.txt` carries these counts — that file records only the line
window and the error-pattern grep — so reproduce them with the addendum script,
not by hand.

`bench/02/contention_probe.py` (new in this task) runs two phases against the
same two warm servers with Tier A carrying **only** the interactive stream in
both, fires 30 s apart as in the runs
(`/home/ryan/venvs/vllm/bin/python bench/02/contention_probe.py --n 5 --period 30 --settle 60 --out bench/02/runs/contention-probe.txt`):

| Tier A carries | Tier B | interactive TTFT p50 |
|---|---|---|
| interactive only | idle | **2.344 s** (probe phase A) |
| all four streams | idle | **3.271 s** (`all-on-a-30m`) |
| interactive only | ambient + scene + floor | **4.788 s** (probe phase B) |
| interactive only | ambient + scene + floor | **4.874 s** (`split-60m`) |

The probe's loaded phase reproduces `split-60m` to within 0.09 s, so the
whole regression is Tier B's *process* sharing the GPU, not anything about
Tier A's own work. There is no MPS and no MIG on this box, so two CUDA
contexts time-slice: Tier B's forward passes interleave with Tier A's
15.3k-token prefill instead of batching into it, and inside one engine that
same background work is cheaper because the scheduler folds it into Tier A's
own steps. The MTP acceptance rate on Tier A falling 0.7319 → 0.4785 is the
same effect from the decode side.

### Wall watts (Ryan's meter — physical step, not done by this session)

`split-60m` started at **2026-09-04T18:37:00.571+00:00** (`summary.json →
config.started`; the sampler's first `gpu.csv` row is 18:36:59), so **minute
10 is 18:47:00** and **minute 30 is 19:07:00** on the box clock, which is
UTC. Any reading is aligned to the 1 Hz sampler by its second:

```bash
grep '^2026-09-04T19:07:0' bench/02/runs/split-60m/gpu.csv
```

| when (ISO, box clock = UTC) | wall watts (meter) | `gpu.csv` GPU-domain W at that second |
|---|---|---|
| minute 10 — 2026-09-04T18:47:00 | ______ W | 14.34 W (the next second, 18:47:01, reads 56.80 W) |
| minute 30 — 2026-09-04T19:07:00 | ______ W | 14.25 W (the next second, 19:07:01, reads 54.26 W) |
| ______ (any other reading) | ______ W | ______ W |
| ______ (any other reading) | ______ W | ______ W |

**A single second is a coin toss on this load.** At 1 Hz the box alternates
between ~14 W between forward passes and 47-57 W during one, so the figure to
put next to a wall reading is the local mean, computed from
`bench/02/runs/split-60m/gpu.csv`: around minute 10, **25.95 W** over ±15 s
and **26.17 W** over ±60 s; around minute 30, **25.02 W** over ±15 s and
**25.84 W** over ±60 s. Idle reference with both servers up and receiving
nothing is 10.89 W (Part B).

### Does Tier B bring floor-classifier deadline misses under 5 percent, and what is the miss rate?

**Yes — with the floor classifier on Tier B the miss rate at the 1.0 s
deadline is 0.0 percent (0 of 118 fires in `split-60m` and 0 of 58 in
`split-30m`, floor TTFT p50 0.462 s and p95 0.621 s), against 100 percent
(58 of 58) with the same load on Tier A alone in `all-on-a-30m`.**

### Does moving the ambient streams off Tier A change interactive TTFT p50, and by how much, against all-on-a-30m?

**Yes, and it makes it worse, not better: interactive TTFT p50 rises from
3.271 s in `all-on-a-30m` to 4.874 s in `split-60m`, +1.603 s (+49.0 percent),
because the second vLLM process time-slices the GPU with Tier A rather than
queueing behind it — `bench/02/contention_probe.py` reproduces 4.788 s on
Tier A with only the interactive stream on it and Tier B carrying the
background load, against 2.344 s with Tier B idle.**

### What is the smallest floor deadline that Tier A alone would have passed at 95 percent, from the all-on-a-30m distribution?

**2.74 s — the p95 of floor TTFT over the 58 fires of `all-on-a-30m`
(p50 2.488 s, max 2.942 s), so of the deadlines the brief asks about only
3.0 s passes (0 of 58 missed) while 2.5 s misses 50 percent and 1.0, 1.5 and
2.0 s miss 100 percent.**

### Acceptance bullets touched by Part D

| bullet | verdict |
|---|---|
| `split-60m` runs with no restart and no OOM on either server, and the floor-classifier deadline miss rate is at or under 5 percent at 1.0 s | **PASS.** No restart (both PIDs unchanged, 604376 and 605850, from before `all-on-a-30m` to after `split-60m`), no OOM and no error in either server's log over the run (`bench/02/runs/split-60m/server-log-watch.txt`, clean grep over 812 Tier A and 1,172 Tier B lines), 0 client errors, and the floor miss rate at 1.0 s is 0.0 % (0 / 118). |
| Interactive TTFT p50 in `split-60m` is no worse than in `all-on-a-30m` by more than 10 percent, **or the results file says why** | **FAIL on the number, explained above.** 4.874 s against 3.271 s is +49.0 %, far outside the 10 % allowance. The cause is measured, not inferred: a second resident vLLM process costs Tier A +2.44 s (+104 %) on interactive TTFT even when Tier A is carrying nothing else (`bench/02/runs/contention-probe.txt`), because GB10 has no MPS or MIG partitioning and the two CUDA contexts time-slice. The split buys the floor classifier its 1 s deadline and cuts ambient and scene TTFT by ~5x; it is paid for by the interactive turn. Whether that trade is right is a product decision, not a server flag, and the numbers for both sides are now on the table. |
| Every `gpu.csv` under `bench/02/` is 1 Hz | **PASS** for Part D's three: 1,860 / 1,860 / 3,660 rows for 1,860 / 1,860 / 3,660 seconds of sampling, median interval 1.00 s. |

### The servers left running at the end of Part D

Tier A PID **604376** (`http://127.0.0.1:8000`, `tier-a`) and Tier B PID
**605850** (`http://127.0.0.1:8004`, `tier-b`), both warm, both `/health`
200, neither restarted at any point in Part D. Part E inherits them.

### Addendum: Tier B busy fraction and uncached prompt tokens

An analysis-only pass over the data Part D already wrote. No server was
touched, no load was generated and no file under `bench/02/runs/` was
modified. The script is `bench/02/part_d_addendum.py` (new here, stdlib
only); its full output, with every table below and the working notes, is
`bench/02/runs/part-d-addendum.md`:

```bash
/home/ryan/venvs/vllm/bin/python bench/02/part_d_addendum.py \
    > bench/02/runs/part-d-addendum.md
```

It reads `bench/02/runs/<run>/requests.jsonl`, `summary.json`,
`metrics.prom.gz` and `gpu.csv`, plus `bench/02/logs/vllm-a-simul.log` and
`bench/02/logs/vllm-b-final.log`. The window is `split-60m` exactly as its
own `summary.json` records it: `config.started`
**2026-09-04T18:37:00.571+00:00**, `duration_s` **3600**.

#### 1. How much of the hour each engine was actually busy

**(a) From the client records.** Union of the in-flight intervals
`[ts, ts+total_s)` in `requests.jsonl`, clipped to the 3,600 s window. `ts`
is the moment `loadgen.py` handed the request to `httpx`, so this is the
client-observed interval: queue + prefill + decode + HTTP.

| interval set | busy seconds | fraction of the 3,600 s window |
|---|---|---|
| Tier B (ambient + scene + floor), any in flight | 1,689.0 | **46.9 %** |
| Tier A (interactive only) in flight | 1,034.8 | **28.7 %** |
| both in flight at once (overlap) | 896.8 | **24.9 %** |
| either in flight (union of the two) | 1,827.1 | 50.8 % |
| neither (both engines idle) | 1,772.9 | 49.2 % |

Of Tier B's busy time, 53.1 % is spent alongside an interactive turn; of
Tier A's, **86.7 %** is spent alongside Tier B work. No record in either set
had a null `total_s`. Source: `bench/02/part_d_addendum.py`, section 1(a),
over `bench/02/runs/split-60m/requests.jsonl`.

**(b) From the engine logs.** vLLM's stat logger emits one
`Running: N reqs, Waiting: M reqs` line every 10 s, so this is an
instantaneous sample at a 10 s cadence, not a duty cycle. The
`Avg … throughput` fields on the same line are averaged over the interval,
so "non-zero throughput" is the better coverage estimate of the two.

| | Tier B (`vllm-b-final.log`) | Tier A (`vllm-a-simul.log`) |
|---|---|---|
| log samples inside the window | 360 | 331 |
| `Running ≥ 1` | 360 = **100.0 %** | 91 = **27.5 %** |
| `Running ≥ 2` | 180 = 50.0 % | 0 = 0.0 % |
| max `Running` / max `Waiting` | 2 / 0 | 1 / 0 |
| non-zero prompt or generation throughput in the 10 s interval | 360 = **100.0 %** | 211 = **63.7 %** |
| max GPU KV cache usage | 3.9 % | 3.2 % |

```bash
grep -oE 'INFO 09-04 [0-9:]+ .*Running: [0-9]+ reqs, Waiting: [0-9]+ reqs' \
    bench/02/logs/vllm-b-final.log     # the addendum script does the windowing
```

**The Tier B column is an aliasing artifact and must not be read as a duty
cycle.** Every one of Tier B's 360 lines in this window lands at second 1 or
2 of each 10 s decade — the same 10 s grid the `ambient` stream fires on,
about 0.4 s after each ambient request is sent. Ambient's duration p50 is
2.458 s, so an ambient fire is in flight at *every* sampling instant, and
`scene` (every 20 s) at exactly every other one: hence 100.0 % at
`Running ≥ 1` and exactly 50.0 % at `Running ≥ 2` — 180 samples at
`Running: 2` and 180 at `Running: 1`, and not one sample of `Running: 0`. Tier A is not phase-locked the same way
(interactive every 30 s against a 10 s logger) and its 27.5 % agrees with
the client-side 28.7 %. **The client-side union in (a) is the unbiased
number for Tier B.** A third, engine-independent view agrees with it: of the
3,600 1 Hz `nvidia-smi` rows in `bench/02/runs/split-60m/gpu.csv` inside the
window, 1,811 = **50.3 %** report SM utilisation ≥ 50 %, against the 50.8 %
"either in flight" figure above (3,599 of 3,600 report *some* non-zero
utilisation, which is why the ≥ 50 % cut is the useful one).

**`/metrics` deltas** over the same window — first and last
`# ==== loadgen sample target=… ====` block inside it, 30 s scrape period,
from `bench/02/runs/split-60m/metrics.prom.gz`.
`request_inference_time_seconds_sum` is vLLM's own server-side inference
time (prefill + decode, queue excluded) summed over completed requests, so
it is *occupancy* and can exceed wall time under concurrency;
`iteration_tokens_total_count` counts scheduler steps that carried tokens,
i.e. steps in which the engine had work.

| `/metrics` delta over the window | Tier B | Tier A |
|---|---|---|
| scrape samples used / span | 121 / 3,600 s | 121 / 3,600 s |
| requests completed (`request_inference_time_seconds_count`) | 660 | 120 |
| inference time sum | 2,308.4 s = **64.1 %** of wall | 1,029.5 s = **28.6 %** of wall |
| of which prefill | 299.2 s | 580.2 s |
| of which decode | 2,009.2 s | 449.3 s |
| queue time sum | 0.011 s | 0.005 s |
| engine steps with tokens (`iteration_tokens_total_count`) | 21,707 (6.03/s) | 2,060 (0.57/s) |
| tokens through those steps (`iteration_tokens_total_sum`) | 759,234 | 499,471 |
| prompt / generation tokens | 1,965,259 / 29,495 | 1,838,788 / 4,683 |

Tier A's inference sum, 1,029.5 s over 120 completed requests, agrees with
the client-side union of 1,034.8 s to within 0.51 % — Tier A never ran two
requests at once, so occupancy and wall time coincide there — and its mean
prefill time, 4.84 s per interactive turn, is essentially the whole 4.874 s
TTFT p50. On Tier B the two diverge, 2,308.4 s of occupancy against 1,689.0 s
of wall time, because it runs up to two requests concurrently; and Tier B's
cost is decode (2,009 s), not prefill (299 s). Source:
`bench/02/part_d_addendum.py`, section 1(b).

#### 2. What each Tier B stream costs, `split-60m`

All fires in the 60-minute window for the count and the rate; the 60 s
warm-up is excluded from the percentiles, as everywhere else in Part D.
"busy s/min" is `sum(total_s) / 60` over all fires — a per-request sum, so
two concurrent fires of the same stream are counted twice; the union column
is the same stream's wall-clock footprint with its own overlap removed.

| stream | fires (scored) | fires/min | duration p50 | duration p95 | TTFT p50 | busy s/min (sum) | union s (frac of window) |
|---|---|---|---|---|---|---|---|
| `ambient` | 360 (354) | 6.00 | 2.458 s | 5.747 s | 0.378 s | 19.92 s | 1,195 s (33.2 %) |
| `scene` | 180 (177) | 3.00 | 4.131 s | 9.414 s | 0.379 s | 17.39 s | 1,044 s (29.0 %) |
| `floor` | 120 (118) | 2.00 | 0.772 s | 0.940 s | 0.462 s | 1.58 s | 95 s (2.6 %) |
| **all three** | 660 (649) | 11.00 | — | — | — | 38.90 s | 1,689 s (46.9 %) |

The floor classifier — the stream the whole split was done for — is 2.6 % of
the window and 1.58 GPU-seconds a minute. Ambient and scene are 96 % of Tier
B's load between them. Source: `bench/02/part_d_addendum.py`, section 2, over
`bench/02/runs/split-60m/requests.jsonl`.

#### 3. Uncached prompt tokens per interactive turn

`prompt_tokens − cached_tokens` per record. **`cached_tokens` is present in
every scored interactive record of all three runs** — `loadgen.py` reads it
from the server's `usage.prompt_tokens_details.cached_tokens` (lines
1189-1194) — so none of this is derived from `/metrics`. The prefill rate is
`(prompt_tokens − cached_tokens) / ttft_s` computed per request and then
taken to p50, not a ratio of p50s; it charges the entire TTFT (queue,
cross-process contention and the first decode step included) to the prefill,
so it is a lower bound on the engine's prefill throughput, not a measurement
of it.

| run | turns | prompt p50 | cached p50 | **uncached p50** | **uncached p95** | uncached min-max | TTFT p50 | prefill rate p50 | prefill rate p95 |
|---|---|---|---|---|---|---|---|---|---|
| `all-on-a-30m` | 58 | 15,324 | 11,200 | **4,124** | **4,162** | 4,080-4,168 | 3.271 s | 1,259 tok/s | 1,486 tok/s |
| `split-30m` | 58 | 15,324 | 11,200 | **4,124** | **4,162** | 4,080-4,168 | 4.904 s | 842 tok/s | 857 tok/s |
| `split-60m` | 118 | 15,326 | 11,200 | **4,126** | **4,158** | 4,080-4,168 | 4.874 s | 846 tok/s | 861 tok/s |

The interactive turn is the same work in all three runs — ~4.1 k uncached
tokens on top of an 11.2 k-token cached prefix, with a spread of 88 tokens
between the smallest and largest turn of the hour. What changes is the rate
at which Tier A gets through them: 1,259 tok/s alone, 846 tok/s with Tier B
resident, a **33 % loss of effective prefill throughput on identical input**.
That is the same regression as the TTFT row of Part D's table, expressed per
token.

Cross-check against Tier A's own `/metrics` over each run
(`prompt_tokens_total` is every prompt token that server was handed — all
four streams in `all-on-a-30m`, interactive only in the split runs — and
`prompt_tokens_cached_total` the part served from the prefix cache):

| run | Tier A prompt tokens | cached | uncached | uncached share |
|---|---|---|---|---|
| `all-on-a-30m` | 1,901,793 | 960,000 | 941,793 | 49.5 % |
| `split-30m` | 919,275 | 673,600 | 245,675 | 26.7 % |
| `split-60m` | 1,838,788 | 1,344,000 | 494,788 | 26.9 % |

494,788 / 118 = 4,193 uncached tokens per turn from the server side against
the client's p50 of 4,126, the difference being the warm-up turns the client
excludes. Source: `bench/02/part_d_addendum.py`, section 3.

#### 4. What each interactive turn ran into

The four cadences are harmonically locked — interactive every 30 s, ambient
every 10 s, scene every 20 s, floor every 30 s at a +2 s offset — and the
interactive turn is long enough (TTFT p50 4.874 s, total p50 8.224 s) that
the overlap question answers itself: **all 118 post-warm-up interactive
turns overlapped at least one `ambient` fire and at least one `floor` fire
(100.0 % each), 59 of 118 (50.0 %) overlapped a `scene` fire, and not one
turn (0 of 118) ran with Tier B idle.** The scene number is exactly half
because 20 s and 30 s beat against each other on a 60 s period. Restricting
the test to the pre-first-token window `[ts, ts+ttft_s)` changes nothing —
the same 118 / 59 / 0 split — and the continuous version is starker still:
the fraction of each turn's TTFT window during which *something* was in
flight on Tier B is **99.9 % at its minimum over all 118 turns**, p50
100.0 %. There is therefore no "no overlap" control group in this run, and
the TTFT split by bucket is a comparison between two flavours of contention,
not between contention and its absence:

| bucket | n | TTFT p50 | TTFT p95 |
|---|---|---|---|
| overlapped a `scene` fire | 59 | 4.857 s | 5.019 s |
| overlapped only `ambient` and/or `floor` | 59 | 4.899 s | 5.062 s |
| no Tier B overlap | **0** | — | — |

Splitting instead on the `scene` share of the TTFT window (p05 0.0 %, p50
50.0 %, p95 100.0 %) gives 4.857 s p50 above the median against 4.899 s at
or below it — a 0.042 s difference on n = 59 per side, which is inside the
noise and in the *wrong* direction for a "scene is the expensive one" story.
The reading is that with GB10's two CUDA contexts time-slicing, what costs
Tier A its 1.6 s is that Tier B's process is doing *anything at all*, not
which stream is doing it; and Tier B is doing something during 100 % of
every interactive prefill. This is consistent with
`bench/02/contention_probe.py`, where Tier B carrying the same three streams
cost 2.44 s on interactive TTFT with Tier A carrying nothing else. It also
means the cheap lever is not moving one stream back but making Tier B's
in-flight fraction smaller — it is 46.9 % of wall time, and 96 % of that is
ambient and scene, neither of which has a 1 s deadline. Source:
`bench/02/part_d_addendum.py`, section 4, over
`bench/02/runs/split-60m/requests.jsonl`.

## Part E: free Tier A speedups, measured with the forum battery

Done 2026-09-04 19:52–21:23 UTC, inside the brief's three-hour box (started
19:52:52Z, last battery ended 21:22:41Z, ~1 h 30 m used). Raw record, with every command, timestamp and
counter: **`bench/02/battery/RUNS.md`**. Per-run JSON and tee'd stdout,
box/metrics snapshots and the three helpers written for this part are in
`bench/02/battery/`; server logs in `bench/02/logs/vllm-a-*.log`.

Tier B (PID 605850, `:8004`) was left running and untouched throughout, and
answered `/health` 200 immediately before and after each of those Tier A
restarts. Tier A was restarted seven times in this part (`mtp2`, `mtp4`, `mtp5`,
`dflash2`, `mtp2b`, `mtp3b`, `final-step8`), only ever by `kill <pid>` on a PID resolved from
the full `ps` command line — never `pkill -f` on the venv path, which both
servers share and which would have taken Tier B down with it.

### Provenance of the instrument

`bench-matrix.sh` from `hasso5703/dgx-spark-qwen38` at commit
**`47d382973ad76e826afe4eb9741100fa0968f5e2`**, fetched and reviewed in step 1
(`bench/02/battery/SOURCE.md`, `REVIEW.md`; blob hashes verified against the
tree at that sha). `REVIEW.md`'s one-line summary, quoted from its opening
paragraph (the leading clause naming the repo and sha is dropped here because
it is already above):

> […] a 96-line bash+python3-stdlib battery that sends 8 fixed single-turn
> prompts (math/code/explain/reasoning/prose across EN, DE, FR) twice each at
> `temperature 0`, non-streaming, concurrency 1, to one OpenAI-compatible
> `/v1/chat/completions` endpoint, and reports decode tok/s per prompt as the
> two-call delta `(completion_tokens@680 − completion_tokens@80) /
> (wall_time@680 − wall_time@80)`, which cancels TTFT and prefill; it writes one
> JSON file, `bench-matrix-<LABEL>.json`, in the current directory and nothing
> else.

**It PASSES the brief's run rule** — "run it only if it does nothing beyond HTTP
calls to the URL you give it and writing files under the current directory".
Every network call goes to `$BASE_URL`; there is no other host, no telemetry, no
result upload, no update check, no download. Exactly one file is written, by a
bare relative name, so it lands in the cwd. No `sudo`, no package manager, no
Docker, no deletion, no `eval`/`exec`/`subprocess`/`pickle`, no listener, no
background process. Its one `$HOME` read (`~/.config/qwen38/api-key`) is
suppressed by passing `API_KEY=` — the expansion is `${API_KEY-…}`, so a
set-but-empty value skips the command substitution entirely. It was run with the
system `/usr/bin/python3` (3.12.3), which is correct and not a CLAUDE.md conflict:
the script imports only `json, os, time, urllib.request` from the stdlib and
installs nothing.

Versions constant across all nine runs: kernel `6.17.0-1032-nvidia`, driver
`580.173.02`, GB10 sm_121, CUDA 13.0, **vLLM 0.28.0**, torch 2.13.0+cu130,
target `unsloth/Qwen3.8-27B-NVFP4` @ `57926baca9a82b4d6906b43f2750d55315f5b10f`.
Provenance, since `snap.sh` records box state and `/metrics` but no versions:
vLLM 0.28.0 and the pinned revision are re-read from the banner of each of the
eight Tier A server logs under `bench/02/logs/`; driver 580.173.02 and sm_121
from `bench/02/docker/gpu-check.txt`; kernel, CUDA and torch are asserted once in
`bench/02/battery/RUNS.md` from the box's own `uname`/`pip` at the start of the
part and were not re-read per run.

### Box state, per run

The box was **not** quiet, and this is the most important caveat on every
absolute number below. With no load generator and both servers idle, `uptime`
read **load average 5.88** at 19:53Z. The source is not vLLM:

```
$ top -bn2 -d 2                                        # 2026-09-04T19:53Z
  42271 ryan  425.9 %CPU  gnome-shell            <-- 4+ of 20 cores, for 14 h
  42621 ryan   11.4 %CPU  gnome-remote-desktop
  43558 ryan    6.5 %CPU  firefox
 606020 ryan    2.0 %CPU  VLLM::EngineCore (tier-b)
 604751 ryan    1.5 %CPU  VLLM::EngineCore (tier-a)
```

Ryan's desktop session has been burning >4 cores since boot. It is not this
session's to kill, so it was recorded rather than removed. `tuned-recipes.md`
§6.2 item 3 puts box load at 8–30 % of decode rate, so **every tok/s in this
part is depressed by an unknown amount inside that band**. The A/B is still
sound: the confound is present in all rows, and the per-run load averages below
show it is roughly constant.

| run | Tier A PID | time to ready | age at battery start | loadavg pre → post |
|---|---|---:|---|---|
| `mtp3` (baseline) | 604376 (Part D's) | (Part D, 231 s) | 2 h 42 m | 3.42 → 4.19 |
| `mtp2` | 1069164 | 323 s | 5 m 48 s | 3.39 → 5.76 |
| `mtp4` | 1072426 | 337 s | 6 m 03 s | 5.89 → 4.18 |
| `mtp5` | 1075937 | 334 s | 6 m 00 s | 6.48 → 3.33 |
| `dflash2` | 1114905 | 527 s | 9 m 15 s | 4.26 → 4.55 |
| `dflash2b` | 1114905 (same) | — | 13 m 27 s | 5.25 → 3.96 |
| `mtp2b` | 1121023 | 228 s | 4 m 07 s | 9.74 → 5.69 |
| `mtp3b` | 1123637 | 332 s | 5 m 56 s | 4.06 → 3.39 |
| `final-step8` | **1127408** | 229 s | 4 m 16 s | 3.50 → 4.28 |

`mtp2`'s 323 s was inflated on purpose: the 3.6 GB DFlash2 download was run
concurrently with that restart so it would land in an unmeasured window rather
than during a battery. No other restart overlapped a download.

### The matrix

Prose = probes 6–8 (`free prose` EN/FR/DE); code = probes 2–3 (`code` EN/DE),
read off the `PROBES` list in the script. `overall7` excludes the math probe,
which the script's own `Δt < 2.0 s` guard refused in **two** runs (`mtp3`,
`Δtok=51 Δt=1.83 s`, and `mtp4`, `Δtok=50 Δt=1.58 s` — the only two
`"tok_s": null` cells in the eleven JSONs) — it is the only cross-run-comparable
"overall". Repeats are shown as their own rows.

| config | math | code EN | code DE | tech FR | reason FR | prose EN | prose FR | prose DE | **prose** | code | overall(8) | **overall7** | acceptance | tok/fwd | ready |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `mtp2` | 23.6 | 20.9 | 20.0 | 18.1 | 22.0 | 17.8 | 16.9 | 16.0 | **16.90** | 20.45 | 19.41 | 18.81 | 0.653 | 2.31 | 323 s |
| `mtp2b` | 23.3 | 20.7 | 19.8 | 17.9 | 21.8 | 17.7 | 16.8 | 15.8 | **16.77** | 20.25 | 19.23 | 18.64 | 0.653 | 2.31 | 228 s |
| `mtp3` | — | 22.9 | 20.0 | 19.0 | 25.2 | 17.1 | 17.0 | 16.2 | **16.77** | 21.45 | 19.63 | 19.63 | 0.543 | 2.63 | — |
| `mtp3b` | 27.4 | 22.9 | 21.5 | 17.8 | 25.0 | 17.3 | 16.2 | 15.9 | **16.47** | 22.20 | 20.50 | 19.51 | 0.549 | 2.65 | 332 s |
| `mtp4` | — | 27.0 | 19.0 | 17.5 | 24.9 | 15.4 | 16.3 | 15.1 | **15.60** | 23.00 | 19.31 | 19.31 | 0.447 | 2.79 | 337 s |
| `mtp5` | 26.4 | 19.2 | 18.3 | 22.0 | 26.4 | 14.8 | 14.6 | 14.5 | **14.63** | 18.75 | 19.52 | 18.54 | 0.387 | 2.94 | 334 s |
| `dflash2` | 43.6 | 39.9 | 23.4 | 23.9 | 43.1 | 18.5 | 16.8 | 15.3 | **16.87** | 31.65 | 28.06 | 25.84 | 0.321 | 3.25 | 527 s |
| `dflash2b` | 43.6 | 40.2 | 23.5 | 23.9 | 43.2 | 18.4 | 16.9 | 15.4 | **16.90** | 31.85 | 28.14 | 25.93 | 0.321 | 3.25 | — |
| **`final-step8`** | 43.1 | 39.9 | 23.2 | 23.6 | 42.6 | 18.2 | 16.7 | 15.2 | **16.70** | 31.55 | 27.81 | 25.63 | 0.321 | 3.25 | 229 s |

Acceptance is `spec_decode_num_accepted_tokens_total / …_draft_tokens_total` over
the battery window, from `/metrics` deltas either side of each run; `tok/fwd` is
`1 + accepted/drafts`, derived the way `ladder.md` derived 2.48 for task 01.
Per-position acceptance for every run is in `RUNS.md`; the shape is the same
everywhere and pos0 is essentially constant across all MTP widths
(n=2 0.763, n=3 0.740, n=4 0.753, n=5 0.737), near the recipe's headline 0.788
for this checkpoint. Everything that changes with width happens at pos1 and beyond.

**The counter-intuitive result of the whole part**: tokens-per-forward rises
monotonically with draft width (2.31 → 2.63 → 2.79 → 2.94 → 3.25) while **prose
tok/s falls** (16.83 → 16.62 → 15.60 → 14.63) for MTP. Past n=3 the extra draft
positions are accepted too rarely to pay for the extra passes through the single
MTP layer: pos3 is 0.232 at n=4 and 0.223 at n=5, and pos4 is 0.166 at n=5.
(Those counters are whole-battery, not prose-only — vLLM does not break
acceptance down by request, so the per-content-type reading comes from the tok/s
rows, not from the counters.) Code, being far more predictable,
keeps improving with width up to n=4. Tokens-per-forward is not the objective.

### Against the forum's row

`tuned-recipes.md` §5.9, post #51 (Ama5u): the same `bench-matrix.sh`, on a GB10,
against **vLLM + `unsloth/Qwen3.8-27B-NVFP4` + MTP** — the closest published
match to our Part D configuration that exists.

| probe | post #51 | our `mtp3` | our `mtp3b` |
|---|---:|---:|---:|
| math | 34.2 | (refused) | 27.4 |
| **code EN** | **22.8** | **22.9** | **22.9** |
| code DE | 21.1 | 20.0 | 21.5 |
| tech FR | 17.0 | 19.0 | 17.8 |
| reasoning FR | 29.3 | 25.2 | 25.0 |
| **prose EN** | **16.0** | **17.1** | **17.3** |
| prose FR | 15.8 | 17.0 | 16.2 |
| prose DE | 14.8 | 16.2 | 15.9 |
| average | ~21.4 (8 probes) | 19.63 (7) | 20.50 (8) |

**We reproduce post #51.** Code EN is 22.9 against their 22.8 — a 0.4 % gap on the
row the thread treats as canonical. English prose is 17.1–17.3 against their
16.0, i.e. we are **7–8 % faster** on prose, and faster on all three prose rows.
Where we lose is math and reasoning FR, which is what drags our average below
theirs. Two notes on the averages: ours is over 7 probes in `mtp3` (the math
probe was refused by the script's own guard), and post #51's ~21.4 is over 8, so
the two averages are not directly comparable — the per-probe rows are.

This settles the question `tuned-recipes.md` §6 was written to answer. Our
16–20 tok/s was never a defect against this recipe: measured with the same
instrument, on the same checkpoint and engine family, **we are at or slightly
above the only published like-for-like row.** The 34–38 tok/s figures in that
document belong to SGLang + DSpark/DFlash2 with a different checkpoint, and
Part E's DFlash2 rows now show where that gap actually came from — the drafter,
not the engine.

### The thinking-on caveat

`REVIEW.md` §8 item 1, restated because it governs every number above: the
battery sends no `chat_template_kwargs`, no `enable_thinking`, no
`reasoning_effort`. Tier A runs `--reasoning-parser qwen3`, and the Qwen3.8 chat
template opens every assistant turn with `<think>`, so **reasoning tokens are
generated and are counted in `usage.completion_tokens`**, and therefore in every
tok/s here. This is *not* the thinking-off condition task 01's and Part D's
load-generator runs used (`bench/01/warmup.py` and `loadgen.py` both send
`enable_thinking: False`), so these figures are not directly comparable to Part
D's interactive decode numbers. It **is** exactly the condition of post #51 and
of every §5.9 row, which is why the comparison above holds. It also explains the
math probe's refusals: with thinking on, the model finishes the Natalia problem
in well under 680 tokens, so `Δt` falls below the script's 2.0 s floor.

### Correction to `REVIEW.md` §8 item 3 — prefix caching does not hit

The review predicted the 680-token call would be served from prefix cache and
would inflate any hit rate scraped over the same window. **It does neither.**
`prefix_cache_hits_total` did not advance by a single token in **any** of the
nine batteries, while `prefix_cache_queries_total` advanced by exactly the 1,489
tokens of `prompt_tokens_total` each time. Checked directly rather than inferred
(`bench/02/battery/prefix-cache-check.txt`, two identical back-to-back calls,
`--enable-prompt-tokens-details` on): `cached_tokens=0` on both.

The reason is in Tier A's own start-up log and is a property of this model:

```
INFO [interface.py:911] Setting attention block size to 1600 tokens to ensure
     that attention page size is >= mamba page size.
```

Qwen3.8 is a hybrid attention/mamba model, so vLLM raises the KV **block size to
1,600 tokens**. Prefix caching reuses whole blocks only, and every battery prompt
is far below one block: the eight user contents measure 24–64 tokens
(`REVIEW.md` §5) and the chat template adds ~52, so the served prompts run
~76–116 tokens against a 1,600-token block. (The "84" quoted elsewhere is the
measured `prompt_tokens` of one probe, prose EN, in `prefix-cache-check.txt`;
the battery's 1,489 `prompt_tokens_total` over its 17 calls averages 87.6.)
Nothing in this battery is cacheable. This is good for the instrument: both calls
of each pair pay the full prefill, so the two-call delta cancels prefill exactly
as the method claims, with no cache asymmetry between them.

### How trustworthy the differences are

The battery was repeated on an unchanged server (`dflash2` → `dflash2b`) and
across a restart of an unchanged configuration (`mtp2` → `mtp2b`):

- same server, no restart: every probe within **0.3 tok/s**, prose mean +0.03
- across a restart: every probe within **0.3 tok/s**, prose mean −0.13, every
  cell moving the same direction, with pre-run load average 9.74 vs 3.39 — the
  whole shift is box load, uniformly applied

Better than that, at `temperature 0` the battery is **deterministic in what it
generates**: `dflash2`, `dflash2b` and `final-step8` produced *identical*
`/metrics` deltas to the token (drafts 1,773; draft tokens 12,411; accepted
3,985; every per-position count equal), as did `mtp2`/`mtp2b`. The engine does
the same work each time; only the clock differs. **So the noise floor on the
prose mean is ±0.13 tok/s**, and any difference smaller than that is not a
result.

### The winner, and what changed

| config | prose mean (all runs) | prose EN | runs |
|---|---:|---:|---:|
| **DFlash2** | **16.82** | **18.37** | 3 |
| **MTP n=2** | **16.83** | 17.75 | 2 |
| MTP n=3 (incumbent) | 16.62 | 17.20 | 2 |
| MTP n=4 | 15.60 | 15.40 | 1 |
| MTP n=5 | 14.63 | 14.80 | 1 |

On the prose mean **DFlash2 and MTP n=2 are tied** — 16.822 against 16.833,
0.011 apart against a 0.13 noise floor — and both beat the incumbent n=3 by ~0.2.
(Every mean in this table is over the unrounded per-probe values; averaging the
already-rounded cells of the matrix above would give 16.84 for n=2 and the same
16.82 for DFlash2.) So the brief's rule
(decide on prose) does not discriminate between the top two. Inside the mean it
does, and the two effects cancel almost exactly: DFlash2 wins **prose EN by
+0.62** and loses **prose DE by −0.60**, both about 4x the noise floor, with
prose FR a tie. **DFlash2 buys English prose and sells German prose.**

**Tier A was left on DFlash2** — `bench/01/vllm/serve.sh` **STEP=8**, PID
**1127408** at the end of Part E, `/health` 200, warm. (That PID is not the one
running now: Part G step 4 stopped both native servers for the container
cross-check and restarted Tier A on this same STEP=8 configuration as PID
**1175190**. The configuration below is what is running; the PID is not.)

```
--speculative-config '{"method":"dflash","model":"z-lab/Qwen3.8-27B-DFlash2",
                       "revision":"50307d4c4cde6860d4eee73e2547cd786fe8e8a4",
                       "num_speculative_tokens":7}'
```

The tie was broken on prose EN, since this repo and the speech stack around it
are English. **If Hexapod's turns are German, MTP n=2 is the right choice and
this should be reversed** (`STEP=7` with
`SPEC_CONFIG='{"method":"mtp","num_speculative_tokens":2}'`). Beyond prose
nothing is close: DFlash2 costs nothing on the prose mean and returns **1.6–1.8x
against the incumbent MTP n=3** — code EN 1.75x, reasoning FR 1.71x, math 1.59x —
or 1.9–2.0x against MTP n=2. Those are content types the agent loop will
generate, given Tier A runs a `qwen3_coder` tool parser.

**DFlash2 loads.** `tuned-recipes.md` §7.2 flagged "Not verified: that it loads
against an NVFP4 target on sm_121. A failure is a result." It is not a failure:
`z-lab/Qwen3.8-27B-DFlash2` at the revision §7.2 names —
**`50307d4c4cde6860d4eee73e2547cd786fe8e8a4`**, taken literally, not resolved to
`main`; 3.6 GB, 31 s to download, ungated, no token — serves against
`unsloth/Qwen3.8-27B-NVFP4` under native vLLM 0.28.0 with no patch, no Docker and
no env var. `Resolved architecture: DFlash2DraftModel`.

Changes made, all of them minimal and reversible:

1. **`bench/01/vllm/serve.sh`** — added a `SPEC_CONFIG` env override (step 4 had
   hardcoded its `--speculative-config`, so the A/B needed one), and a **step 8**
   that swaps the default to the DFlash2 config. Step 4 was left alone and the
   brief's "ladder stays reproducible" requirement was **verified, not asserted**:
   `DRY_RUN=1` output for STEP=1…7 is byte-identical to the pre-edit script.
   Step 8 emits no flag of its own — it changes the default that step 4
   substitutes, so there is exactly one `--speculative-config` on the command
   line rather than two resolved by argparse's last-wins rule. The `STEP` default
   stays **7** (task 01's final configuration); STEP=8 is opt-in and is what Part
   E left running.

   One side effect of that verification is recorded because it had to be undone:
   `DRY_RUN=1` still writes `serve.sh`'s log banner, and with `LOG` unset the
   default is `bench/01/logs/vllm-step<N>.log`, so the STEP=1…8 sweeps here and
   in Part G appended banner and `COMMAND:` lines to seven of task 01's raw
   server logs and created a new `bench/01/logs/vllm-step8.log`. The brief says
   task 01's files stay as they are. All seven were restored with
   `git checkout -- bench/01/logs/vllm-step*.log` and the stray step-8 file
   deleted, before commit; no task 01 raw log is in this task's diff. Pass
   `LOG=/dev/null` on a dry run, as Part A did.
2. **`deploy/tier-a-vllm.service`** — `ExecStart`'s `--speculative-config` updated
   to the DFlash2 blob, with a comment block recording why, the two costs below,
   the required `hf download`, and how to revert. Verified equal to `serve.sh`
   STEP=8's command. The unit remains **a draft that has never been started**, as
   Part B recorded.

A bug in the first version of the `SPEC_CONFIG` edit is recorded because it was
silent and is easy to repeat: in
`SPEC_CONFIG="${SPEC_CONFIG:-{\"method\"…:3}}"`, bash ends the expansion at the
first unescaped `}` — the one closing the JSON — and appends the final `}`
literally. Unset, the halves happen to re-form valid JSON; **set**, they do not
(`…:5}}`). Caught by `DRY_RUN=1` before any server was restarted; fixed by
holding the default in its own variable.

### Costs the DFlash2 choice carries

- **Quality is unmeasured.** Part E measured speed only. `tuned-recipes.md` §5.10
  records two thread users reverting from DFlash2/DSpark to MTP specifically on
  instruction-following and output-format grounds (Ama5u #49, sword_fish #64),
  and post #59 measuring both drafters diverging from the autoregressive ground
  truth on 10/10 prompts at temperature 0. **This is the largest open risk left
  by Part E.**
- **KV pool falls to 507,839 tokens (7.75x concurrency at 65,536 tokens/request)**
  from **733,769 (11.20x)** — Part E's own MTP n=3 restart, `mtp3b`, which is the
  like-for-like comparison — because the draft head takes budget at
  `--gpu-memory-utilization 0.50`. (Part D's MTP n=3 server measured 815,689 /
  12.45x on the same flags. The two are not reconciled and neither is wrong: on a
  unified-memory part the pool is sized against whatever the box holds at profile
  time, exactly as Part A recorded. DFlash2's own starts gave 492,933 / 7.52x
  (`dflash2`), 507,839 / 7.75x (`final-step8`) and 511,437 / 7.80x (Part G's
  restore).) 7.75x is **below `--max-num-seqs 8`**: eight simultaneous
  full-context requests no longer fit, where under MTP n=3 they did.
  Part D's measured traffic is nowhere near that shape and vLLM preempts rather
  than fails, but the envelope is genuinely narrower.
- **The drafter is text-only** — `Draft model DFlash2Qwen3ForCausalLM does not
  support external multimodal embeddings`. Image requests still serve (warm-up
  `scene_image` 200 in 1.04 s) but get no speculation. No probe here measures it.
- **A 3.6 GB download** is now a prerequisite for rebuilding this box, and the
  systemd unit will fail at start-up without it.
- Start-up cost is **not** among these: 527 s the first time (a one-time
  `torch.compile` of the draft head into `…/torch_compile_cache/…/dflash_head`),
  then **229 s**, the same as MTP's 228 s. Measured both ways.

### Not reached inside the time box

Used ~1 h 33 m of the 3 h. Every numbered step of Part E was completed, including
step 4 (DFlash2), which the brief made conditional on time remaining. Not done,
and deliberately out of scope rather than skipped for time:

- **A quality evaluation of DFlash2 vs MTP.** The single most important follow-up,
  per §5.10. Part E has no quality instrument and the brief did not ask for one.
- `tuned-recipes.md` §7.3's **RadixArk checkpoint** (21.9 GB) — §7.1/§7.2 only
  were in scope.
- **Power and temperature under load**, which §7.5 asks for. `snap.sh` recorded
  `nvidia-smi` power/temp/clock at each snapshot boundary, but those are idle
  samples either side of a battery, not a sampled trace during one. Doing it
  properly means running `bench/02/gpu_sample.sh` alongside a battery; that is a
  clean next task and would have perturbed these rows.
- **`--chunked-prefill-size` / `max_num_batched_tokens`.** Every speculative run
  logged `max_num_scheduled_tokens is set to 2048 based on the speculative
  decoding settings. This may lead to suboptimal performance. Consider increasing
  max_num_batched_tokens`. That is vLLM naming a free speedup we did not test,
  and §5.9's pontostroy row (+`--chunked-prefill-size 4096`) is the thread's best
  single-Spark result. It is the obvious next A/B.
- **MTP n=1**, and DFlash2 at widths other than 7. The A/B covered the widths the
  brief named plus §7.2's DFlash2 default.

## Part F: housekeeping from task 01

Three corrections (3-, 4- and 6-line blockquotes), all inside `bench/01/`. They are not the only
`bench/01/` edits this task made: Part B added `VLLM_BASE` / `SERVED` overrides
to `warmup.py`, and Parts E and G changed `vllm/serve.sh` (`SPEC_CONFIG`, step 8,
the `RUNTIME=docker` branch, `DROP_FLAGS`). Five files in total; **no raw output
under `bench/01/` — no log, no `requests.jsonl`, no `idle/*.csv` — was
changed.**

1. **`bench/01/vllm/ladder.md`**, above "The server left running for Part E"
   (the table that names PID 162738): a blockquote saying that PID is stale —
   it served only the first Part E run and was stopped at 10:04 — and that the
   server actually left running is PID 273403, pointing at "The server left
   running at the end of Part E" in `bench/01/runs/COMPARISON.md`, which
   already records the superseding entry.

2. **`bench/01/README.md`**, in "Sampling caveat found in Part E", on the
   sentence "temperature, SM clock and the throttle bitmask are unaffected":
   a correction saying temperature and SM clock are aliased too and only the
   throttle bitmask is unaffected, pointing at
   `docs/results/01-gx10-baseline-and-tier-a.md`, Part E, "The 10 s GPU sampler
   aliases against the ambient stream".

3. **`bench/01/runs/COMPARISON.md`**, on the same claim ("The temperature,
   clock and throttle columns are unaffected"): the same pointer, with the
   numbers the results file recomputed — max 66 °C and a 2366 MHz floor in the
   1 Hz burst against the `gpu.csv` figures the superseded sentence gives
   ("max 59-65 C, SM clock pinned at 2405 MHz"), and the 2366 MHz floor
   appearing four times across the four runs, not twice. The correction is
   inserted **above** the superseded sentence, which is left standing rather
   than rewritten — task 01's prose is not this task's to edit beyond the
   pointer the brief asked for.

The underlying numbers were not re-derived here; all three edits point at the
Part E correction that already has them.

## Part G: container cross-check

Done 2026-09-04, 16:44–16:47 UTC (step 1) and 21:28–22:04 UTC (steps 2–4).
Raw record, with every command, timestamp, version and verbatim log line:
**`bench/02/docker/gpu-check.txt`** (step 1) and
**`bench/02/docker/cross-check.md`** (steps 2–4). The pull transcript is
`bench/02/docker/pull.txt`; the container's own server log is
`bench/02/logs/vllm-a-docker.log`.

### Step 1: does a container see the GPU on this box

**Yes, natively, and nothing is needed from Ryan.** The brief's premise was
right — no `nvidia` OCI runtime is registered, there is no
`/etc/docker/daemon.json` at all, and the default runtime is `runc` — but it
does not matter. Docker **29.2.1** reads CDI specs on its own (enabled by
default since Engine 28.3.0), and `nvidia-container-toolkit` 1.20.0 has already
written one: `/var/run/cdi/nvidia.yaml`, 21,521 bytes, `cdiVersion 0.7.0`,
declaring `nvidia.com/gpu=0`, `nvidia.com/gpu=GPU-369354c8-…` and
`nvidia.com/gpu=all`.

**Both flags work.** On `nvcr.io/nvidia/cuda:13.0.1-base-ubuntu24.04` (arm64,
digest `sha256:f8ef28f579ea…`, 127.0 MiB compressed / 415 MB on disk):

```
$ sg docker -c 'docker run --rm --device nvidia.com/gpu=all nvcr.io/nvidia/cuda:13.0.1-base-ubuntu24.04 nvidia-smi'
| NVIDIA-SMI 580.173.02             Driver Version: 580.173.02     CUDA Version: 13.0     |
|   0  NVIDIA GB10                    On  |   0000000F:01:00.0 Off |                  N/A |
| N/A   42C    P0             11W /  N/A  | Not Supported          |      2%      Default |
```

`--gpus all` gives the same output. `docker create` + `inspect` shows *how* each
one resolves: `--device nvidia.com/gpu=all` becomes a
`DeviceRequest` with `"Driver": "cdi"`, while `--gpus all` becomes the legacy
capability request that Docker 29 then also satisfies from the same CDI spec.
Inside the container: `nvidia-smi -L` sees `NVIDIA GB10`, compute cap **12.1**,
`libcuda.so.1` and `libnvidia-ml.so.1` are injected, `/dev/nvidia0`,
`/dev/nvidiactl`, `/dev/nvidia-uvm{,-tools}`, `/dev/nvidia-modeset`,
`/dev/nvidia-caps/{cap1,cap2}` are present, and `uname -m` is `aarch64`. The two
`/dev/dri` nodes (`card1`, `renderD128`, gids 44 and 993) are what the CDI spec
*declares*; they do not appear in the in-container `/dev` listing, so that pair
is a read of `/var/run/cdi/nvidia.yaml`, not an observation.

**No sudo was used or needed.** In particular
`sudo nvidia-ctk runtime configure --runtime=docker` — which the brief offered as
the fallback — is **not** required and was deliberately not asked for: it
registers the older OCI-runtime mechanism, which is obsolete on Engine ≥ 28.3.0
and would change daemon state for no measured benefit. The only thing Ryan had to
do was `usermod -aG docker ryan`, which was done; sessions older than that change
must wrap every docker command in `sg docker -c "…"`, which this session did
throughout.

`bench/02/` was the only thing touched in step 1; no vLLM server was started or
stopped.

### Step 2: what is in the image, and what it took to serve from it

The pull: `nvcr.io/nvidia/vllm:26.08-py3`, arm64, manifest-list digest
`sha256:4b16878dc624fc3dcef3d9cf13564c148b602698219c846f275012d49cdb3b56`,
image id `sha256:20b5b6d2f470…` (equal to the arm64 config digest recorded in
step 1, so the right architecture was fetched), built 2026-08-24, 43 layers in
`docker image inspect`'s RootFS against 34 `Pull complete` lines (the pull
skips layers already present),
**10.91 GiB compressed, 23.78 GiB (25.5 GB) on disk**, pulled in **4 m 32 s**.
The pull was started at 21:28:49Z while the native servers were still up and
finished at 21:33:21Z; it is network and disk only (peak RSS 26 MB) and no
measurement was taken while it ran. Both native servers were stopped by
`kill <pid>` at 21:31:37Z and were gone 8 s later, ports free, `free -h`
113 Gi available.

| | native | container |
|---|---|---|
| vLLM | **0.28.0** | **0.27.1+93523f72.dev** |
| torch | 2.13.0+cu130 | 2.14.0a0+4fdf77b940.nv26.08 |
| `torch.version.cuda` | 13.0 | **13.4** |
| transformers | (venv) | 5.14.1 |
| build arch list | — | `TORCH_CUDA_ARCH_LIST=8.0 8.6 9.0 10.0 11.0 12.0+PTX` |

The container is built against **CUDA 13.4** and runs here only through **CUDA
forward compatibility** over the 580.173.02 / CUDA 13.0 kernel driver. That is
not free: the compat libraries are put on `LD_LIBRARY_PATH` by
`/opt/nvidia/nvidia_entrypoint.sh`, so **the image's entrypoint must not be
bypassed on this box**. A first attempt at a `--help` probe used
`--entrypoint python3` and died with `No CUDA runtime is found` →
`RuntimeError: Failed to infer device type`, with the GPU correctly attached.
Recorded because it is a five-minute trap. Note also that **sm_121 is not in the
image's arch list**; the GB10 is served by the sm_120-family PTX path, and
FlashInfer's JIT reports `arch=sm121` at runtime.

**Which of the ladder flags the older version rejects: none.** All seventeen
options the step-7 command line carries are present in 0.27.1's
`vllm serve --help=all`, and the server echoed 15 of the 17 back in its
`non-default args` line — `--port` and `--tensor-parallel-size` are missing only
because the values given equal vLLM's own defaults, so they are not
"non-default"; nothing was rejected — `--enable-prompt-tokens-details`, `--reasoning-parser
qwen3`, `--kv-cache-dtype fp8`, `--speculative-config
{"method":"mtp","num_speculative_tokens":3}`, `--scheduling-policy priority`,
`--enable-auto-tool-choice --tool-call-parser qwen3_coder`,
`--limit-mm-per-prompt {"image":4}`, `--enable-prefix-caching`,
`--max-model-len 65536`, `--max-num-seqs 8`. Nothing had to be dropped, so the
brief's drop-one-at-a-time procedure produced no error transcripts. The
mechanism for it was built anyway and is in the script (`DROP_FLAGS`, below),
because the next NGC tag may not be so accommodating.

**The NVFP4 checkpoint loads**, with the same kernel and quantization lines the native
engine prints:

```
Resolved architecture: Qwen3_5ForConditionalGeneration      ... and Qwen3_5MTP for the draft head
quantization=compressed-tensors
Selected CutlassFP8ScaledMMLinearKernel for CompressedTensorsW8A8Fp8
Using FlashInferCutlassNvFp4LinearKernel for NVFP4 GEMM
deep_gemm not found in site-packages, trying vendored vllm.third_party.deep_gemm
DeepGEMM PDL enabled on vllm.third_party.deep_gemm.
DeepGEMM E8M0 enabled on current platform.
Using FLASHINFER attention backend out of potential backends: ['FLASHINFER', 'TRITON_ATTN']
FlashInfer resolved query dtypes: ... arch=sm121
Setting attention block size to 1600 tokens to ensure that attention page size is >= mamba page size.
```

**Time to ready 391 s** (21:36:36Z → 21:43:07Z), of which `init engine` 166.3 s
and `torch.compile` 83.0 s. **KV pool 32.9 GiB / 741,961 tokens / 11.32x**
concurrency at 65,536 tokens per request. `free -h` with the container serving
and nothing else on the box: 70 Gi used, 51 Gi available; `docker stats` at idle
1.45 % CPU, 5.95 GiB RSS, 232 pids.

#### Fixes to the `RUNTIME=docker` branch of `bench/01/vllm/serve.sh`

Task 01 wrote that branch from the scoping note and never ran it; it would not
have worked. Five changes, each forced by something measured here, all documented
in a comment block above `run_docker()` and in `cross-check.md` §2i:

1. **`--device nvidia.com/gpu=all` instead of `--gpus all`** — names the
   mechanism that actually exists on this box (CDI) rather than relying on
   Docker 29's fallback.
2. **`--network host` instead of `-p 8000:8000`** — the server binds `127.0.0.1`,
   which inside a bridge container is the *container's* loopback; a published
   port would map to nothing. Host networking also means the battery, `warmup.py`
   and `/health` address the container byte-for-byte as they address the native
   server, so the instrument cannot tell the runtimes apart.
3. **`-v ~/.cache/huggingface:/hf`, `-e HF_HOME=/hf`, `-e HF_HUB_OFFLINE=1`** —
   the 23.4 GB checkpoint is reused, not re-downloaded, and the hub is not
   contacted at all. Confirmed in the log:
   `HF_HUB_OFFLINE is True, replace model_id [unsloth/Qwen3.8-27B-NVFP4] to
   model_path [/hf/hub/models--unsloth--…/snapshots/57926ba…]`.
4. **`--user "$(id -u):$(id -g "$(id -un)")"` and `-e HOME=/tmp`** — the image
   runs as root, and a root process with the cache mounted read-write would leave
   root-owned files in ryan's `~/.cache/huggingface`. The gid comes from the
   passwd entry, not `id -g`, because under `sg docker -c …` the effective gid is
   `docker` (988). `HOME=/tmp` because vLLM writes its `torch.compile` cache to
   `$HOME/.cache/vllm`; a side effect is that the container does **not** share the
   native run's compile cache, which is what a cross-check wants.
5. **`--ipc=host`, dropping `--shm-size=16g`** — the latter is ignored when the
   former is given.

Plus `DROP_FLAGS`, a subtractive env var that removes named options (and their
values) from the assembled command line, so an older engine can be accommodated
without editing the ladder. It is empty by default and **inert unless set**: its
whole effect is inside `[ -n "$DROP_FLAGS" ]`. The byte-identity check that
backs the "ladder stays reproducible" requirement is the one stated in Part E —
`DRY_RUN=1`, native path, `STEP=1…7`, against the pre-edit script. It cannot
extend to STEP=8 (the pre-edit script rejects it: `STEP must be 1..7`) nor to
the docker path, whose output changed deliberately here — the five flag changes
above, plus a `COMMAND: ` prefix on the printed line that the native branch
already had.

### Step 3: the battery against the container

`bench/01/warmup.py` first (interactive16k 200 in 10.61 s, small 200 in 0.54 s,
scene_image 200 in 1.98 s), then the frozen battery exactly as every native row
was run, `LABEL=docker-mtp3`, with `snap` pre and post. It was then **repeated on
the same container** as `docker-mtp3b`, because Part E's method is never to trust
a single row and because the first row's prose mean landed far outside the native
±0.13 noise floor.

Configuration is identical on all four rows below: Tier A **step 7**, MTP n=3,
`--gpu-memory-utilization 0.50`, `--kv-cache-dtype fp8`, `--max-model-len 65536`,
`--max-num-seqs 8`. **Step 7, not step 8**, precisely so the container row
compares with the native `mtp3`/`mtp3b` rows and not with the DFlash2 winner.
tok/s, decode net of prefill, box otherwise idle apart from the standing
`gnome-shell` load recorded in Part E (load average 2.6–4.2 pre, 4.6–6.8 post,
the same band as the native rows).

| row | runtime | math | code EN | code DE | tech FR | reason FR | prose EN | prose FR | prose DE | **prose** | code | overall7 | acceptance | tok/fwd | ready |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `mtp3` | native 0.28.0 | — | 22.9 | 20.0 | 19.0 | 25.2 | 17.1 | 17.0 | 16.2 | **16.77** | 21.45 | 19.63 | 0.543 | 2.63 | (Part D) |
| `mtp3b` | native 0.28.0 | 27.4 | 22.9 | 21.5 | 17.8 | 25.0 | 17.3 | 16.2 | 15.9 | **16.47** | 22.20 | 19.51 | 0.549 | 2.65 | 332 s |
| `docker-mtp3` | container 0.27.1 | 25.4 | 21.5 | 23.0 | 20.7 | 22.8 | 15.8 | 15.7 | 16.0 | **15.83** | 22.25 | 19.36 | 0.552 | 2.66 | **391 s** |
| `docker-mtp3b` | container 0.27.1 | 25.5 | 21.6 | 23.2 | 20.7 | 22.8 | 15.8 | 15.7 | 15.9 | **15.80** | 22.40 | 19.39 | 0.552 | 2.66 | (repeat) |

Folded by runtime:

| | native 0.28.0 (2 runs) | container 0.27.1 (2 runs) | delta |
|---|---:|---:|---:|
| **prose mean** | **16.62** | **15.82** | **−0.80 (−4.8 %)** |
| prose EN | 17.20 | 15.80 | −1.40 |
| prose FR | 16.60 | 15.70 | −0.90 |
| prose DE | 16.05 | 15.95 | −0.10 |
| code mean | 21.83 | 22.33 | +0.50 |
| code DE | 20.75 | 23.10 | +2.35 |
| technical explain FR | 18.40 | 20.70 | +2.30 |
| reasoning FR | 25.10 | 22.80 | −2.30 |
| **overall7** | **19.57** | **19.37** | **−0.20 (−1.0 %)** |
| acceptance | 0.546 | 0.552 | +0.006 |
| tokens per target forward | 2.64 | 2.66 | +0.02 |
| time to ready | 332 s | 391 s | +59 s (+18 %) |
| KV pool at gmu 0.50 | 733,769 tok, 11.20x | 741,961 tok, 11.32x | +1.1 % |

The two container runs agree to 0.03 tok/s on both the prose mean and `overall7`,
so the container's own noise floor is at least as tight as the native ±0.13 and
the −0.80 prose gap is real.

**The cause is in the decode path, not in speculation or memory.** Acceptance
(0.552 vs 0.546) and tokens per target forward (2.66 vs 2.64) are marginally
*better* in the container, and the KV pools are within 1.1 %. Two lines differ, and
both favour 0.28.0:

```
container 0.27.1 : ... decode_backend=flashinfer-native ...
native  0.28.0   : ... decode_backend=xqa ...

container 0.27.1 : WARNING CUDAGraphMode.FULL_AND_PIECEWISE is not supported with spec-decode for
                   attention backend FlashInferBackend (support: AttentionCGSupport.UNIFORM_SINGLE_TOKEN_DECODE);
                   setting cudagraph_mode=PIECEWISE
native  0.28.0   : (no such line; graph capture takes 0.25 GiB against the container's 0.17 GiB)
```

0.28.0 selects the **`xqa` decode kernel** and keeps **full CUDA graphs** through
the speculative decode step; 0.27.1 falls back to `flashinfer-native` decode and
**piecewise** graphs. The free-prose probes are the most decode-bound of the eight
and lose the most; the prefill-heavier and structured probes are mixed, two of
them favouring the container. That is the shape of a per-decode-step difference,
not a general throughput difference.

The 391 s vs 332 s start is **not** a like-for-like engine comparison: by design
the container starts from an empty `torch.compile` cache (`HOME=/tmp`), so a cold
number is being compared with a warm one.

Everything else the two engines report is the same, including the
`attention block size 1600 tokens` line that makes prefix caching unable to hit on
24–64-token prompts (the `RUNS.md` correction holds on both engines:
`prefix_cache_hits_total` advanced by 0 across all four batteries) and the
`max_num_scheduled_tokens is set to 2048` speculative-decoding warning. The image
warm-up returns `prompt_tokens=1041` on both, so the extra 0.27.1 log line
`treated as multimodal but has no registered multimodal processor; running in
text-only mode` makes no observable difference to `warmup.py`.

### Step 4: the container stopped, the native servers restored

`docker stop vllm-a-step7` returned in 1.9 s; `docker ps -a` is empty (the run
carried `--rm`), the `docker run` wrapper is gone and port 8000 was free. The
pulled image was **kept**, as the task requires. Then, **sequentially** — Part B
recorded that a simultaneous start of both engines fails:

| | Tier A | Tier B |
|---|---|---|
| PID | **1175190** | **1176880** |
| started | 2026-09-04T21:56:21Z | 2026-09-04T22:00:35Z |
| endpoint / model id | `http://127.0.0.1:8000`, `tier-a` | `http://127.0.0.1:8004`, `tier-b` |
| repo @ revision | `unsloth/Qwen3.8-27B-NVFP4` @ `57926ba…` | `Qwen/Qwen3.5-4B` @ `851bf6e…` |
| configuration | `bench/01/vllm/serve.sh` **STEP=8** (DFlash2 n=7, the Part E winner), gmu 0.50 | `bench/02/vllm-b/serve.sh` **STEP=7**, gmu 0.20 |
| time to ready | 235 s | 164 s |
| KV pool | 31.29 GiB, 511,437 tok, 7.80x | 263,868 tok, 16.11x |
| log | `bench/02/logs/vllm-a-restored.log` | `bench/02/logs/vllm-b-restored.log` |
| `/health` | **200** | **200** |
| warm | yes, 22:03Z | yes, 22:03Z |

`free -h` with both up: **97 Gi used, 24 Gi available**, against the 99 Gi / 21 Gi
Part B recorded for the same pair — 3 Gi looser, because Tier A is now on step 8,
whose KV pool is smaller. Two KV
pools moved slightly against the earlier tables and are recorded rather than
explained away: Tier A 511,437 tokens (7.80x) against Part E's 507,839 (7.75x),
and Tier B 263,868 (16.11x) against Part B's 308,709 (18.84x). Both engines
profile *free* memory at start-up on a unified-memory part, so the pool depends on
what the box was holding at that instant; Tier B's is the more visibly different
because it was started while a freshly loaded Tier A was still settling. Both are
far above the traffic Part D measured.

### The plain conclusion

**The NGC 0.27.1 container works completely and changes nothing for the better on
this box.** It sees the GPU with no sudo and no daemon change, loads the NVFP4
checkpoint, accepts every flag in the ladder, runs MTP n=3 with the same
acceptance rate and the same KV pool, and serves the frozen battery to within
1.0 % of the native engine on `overall7`. It is a genuine second path and worth keeping
as a fallback — if the venv is ever broken, `RUNTIME=docker` is now a tested
one-line route back to a serving Tier A.

It is **not** the path to serve Hexapod from. vLLM **0.28.0 in the venv is newer
than 0.27.1 in the container**, is **4.8 % faster on prose decode** (the metric
Part E chose the speculator on), starts sooner from a warm cache, needs no 23.78
GiB image kept in step with the model, and is where the `xqa` decode kernel and
full CUDA graphs under speculative decoding live. Nothing measured in Part G
argues for moving Tier A into a container, and no part of the task 01/02 stack
turns out to have depended on Docker being unavailable.

## Acceptance

**State of the box at the end of the task**, so no reader has to reconstruct it
from the PIDs that appear through Parts A, B, D, E and G: Tier A is PID
**1175190** on `http://127.0.0.1:8000` as `tier-a`, `unsloth/Qwen3.8-27B-NVFP4`
@ `57926ba…`, `bench/01/vllm/serve.sh` **STEP=8** — the Part E winner, DFlash2
n=7, tied with MTP n=2 on the prose mean and tie-broken on prose EN, with the
German-prose reversal condition recorded in Part E, in `serve.sh`'s step-8
comment and in `deploy/tier-a-vllm.service` — at `--gpu-memory-utilization 0.50`; Tier B is PID **1176880** on
`http://127.0.0.1:8004` as `tier-b`, `Qwen/Qwen3.5-4B` @ `851bf6e…`,
`bench/02/vllm-b/serve.sh` **STEP=7** at `--gpu-memory-utilization 0.20`. Both
warm, both `/health` 200, both left running (Part G step 4). Every earlier PID
in this file — 273403, 594361, 604376, 605850, 1069164, 1072426, 1075937,
1114905, 1121023, 1123637, 1127408 — belongs to the section it appears in and
is stale by the end.

Verdicts against the seven bullets of the brief. Every one cites the file and
section that carries the evidence.

| # | bullet | verdict |
|---|---|---|
| 1 | Part B is recorded in files: model, revision, every ladder step, the final launch command, and `deploy/tier-b-vllm.service` | **PASS.** Part B above: model `Qwen/Qwen3.5-4B` @ `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` chosen in `bench/02/vllm-b/scoping.md` before anything was downloaded; all seven ladder steps with per-step raw output in `bench/02/vllm-b/ladder.md` and `bench/02/vllm-b/step*.txt`; the final launch command in "The final configuration" and reproducibly in `bench/02/vllm-b/serve.sh`; the unit in `deploy/tier-b-vllm.service` (a draft, never started — recorded as such in Part B `deploy/`). |
| 2 | `split-60m` runs with no restart and no OOM on either server, and the floor-classifier deadline miss rate is at or under 5 % at 1.0 s | **PASS.** Part D, "Acceptance bullets touched by Part D": both PIDs unchanged across the whole run (604376, 605850), no OOM and no error in 812 Tier A + 1,172 Tier B log lines (`bench/02/runs/split-60m/server-log-watch.txt`), 0 client errors, and the floor miss rate at 1.0 s is **0.0 % (0 of 118)** with floor TTFT p50 0.462 s / p95 0.621 s. |
| 3 | Interactive TTFT p50 in `split-60m` is no worse than in `all-on-a-30m` by more than 10 %, **or the results file says why** | **FAIL on the number, with the reason recorded** — which is what the bullet's own escape clause asks for. Part D: **4.874 s against 3.271 s, +49.0 %**, far outside the 10 % allowance. The cause is measured, not inferred: a second resident vLLM process costs Tier A +2.44 s (+104 %) on interactive TTFT even with Tier A carrying nothing else (`bench/02/runs/contention-probe.txt`, `bench/02/contention_probe.py`), because GB10 has no MPS or MIG and the two CUDA contexts time-slice. The Part D addendum adds the per-token form (effective prefill throughput 1,259 → 846 tok/s on identical input) and shows there is no "no overlap" control group in the run: 118 of 118 interactive turns overlapped Tier B activity, minimum 99.9 % of the TTFT window. The split buys the floor classifier its 1 s deadline and cuts ambient and scene TTFT ~5x; it is paid for by the interactive turn, and both sides of the trade are now on the table. |
| 4 | The three sentences in Part D are in the results file | **PASS.** Part D, the three `###` question headings, each answered in one bolded sentence: the floor miss rate (0.0 %, against 100 % on Tier A alone), the interactive TTFT p50 change (+1.603 s, +49.0 %, with the mechanism), and the smallest deadline Tier A alone would have passed at 95 % (**2.74 s**, the p95 of `all-on-a-30m` floor TTFT). |
| 5 | Every `gpu.csv` under `bench/02/` is 1 Hz | **PASS**, checked mechanically over **all four** CSVs under `bench/02/`, not just Part D's three. `bench/02/README.md`, "Checking every `gpu.csv` under `bench/02/` is 1 Hz", has the one-liner; its output verbatim: <br>`bench/02/runs/all-on-a-30m/gpu.csv  rows=1861 dt=1s x1859  -> uniform`<br>`bench/02/runs/split-30m/gpu.csv  rows=1861 dt=1s x1859  -> uniform`<br>`bench/02/runs/split-60m/gpu.csv  rows=3661 dt=1s x3659  -> uniform`<br>`bench/02/vllm-b/idle-both-1hz.csv  rows=63 dt=1s x61  -> uniform`<br>Every consecutive pair of rows in every file is exactly 1 s apart; there is not one interval of any other length. |
| 6 | Part E has the baseline battery row at minimum; the A/B rows or the reason they were not reached | **PASS, exceeded.** Part E has **nine** battery runs across five configurations (`mtp2`, `mtp2b`, `mtp3`, `mtp3b`, `mtp4`, `mtp5`, `dflash2`, `dflash2b`, `final-step8`), plus Part G's two container rows — eleven in total, each with pre/post box and `/metrics` snapshots. Every numbered step of Part E was completed inside the time box, including the conditional DFlash2 step. Raw record: `bench/02/battery/RUNS.md`. |
| 7 | `bench/02/` has every script needed to reproduce the numbers, and `bench/02/README.md` says how | **PASS.** `bench/02/README.md` was extended in Part G: the file table now covers every part (B: `vllm-b/serve.sh`, `ladder.md`, `scoping.md`, `probe_b.py`, `step*.txt`; C/D: `gpu_sample.sh`, `loadgen.py`, `loadgen.diff`, `run_part_d.sh`, `compare_runs.py`, `contention_probe.py`, `part_d_addendum.py`; E/G: `battery/`, `docker/`), and there are new sections with runnable commands for **Part E** (the battery invocation, `snap.sh`, `restart-a.sh`, `analyze.py`, and the `pkill` hazard), **Part G** (pull, `RUNTIME=docker`, `DROP_FLAGS`, `docker stop`), **restoring the two servers sequentially**, and **the 1 Hz check**. The one instrument that is not ours, `bench-matrix.sh`, is pinned to a commit with provenance in `battery/SOURCE.md` and a line-by-line review in `battery/REVIEW.md`. |

Score: **6 PASS, 1 FAIL-with-reason** (bullet 3, which the bullet's own wording
permits).

### Ryan's parts, not blocking

| item | status |
|---|---|
| `sudo usermod -aG docker ryan` and a new login, before Part G | **DONE.** `getent group docker` → `docker:x:988:ryan`. This session predates the change so it wrapped every docker command in `sg docker -c "…"`; that is a property of this shell, not of the box. Part G ran in full. |
| Wall-meter readings during `split-60m` | **NOT DONE — still open.** Part D, "Wall watts": the box-side numbers are recorded at 1 Hz (`bench/02/runs/split-60m/gpu.csv`) but the meter reading is a physical step and was not taken. It carries forward. |
| The 28 V adapter test (task 01 Part C) | **Still open, and out of scope here** by the brief's own wording. It becomes its own short brief when the adapter arrives. |

### Follow-ups for the next brief

In the order they matter.

1. **A quality evaluation of DFlash2 against MTP n=3 on this box.** The largest
   open risk in the repo. Part E measured **speed only** and left Tier A on a
   drafter whose output quality is unmeasured, while `tuned-recipes.md` §5.10
   records two thread users reverting from DFlash2/DSpark on instruction-following
   and output-format grounds and a third measuring both drafters diverging from
   the autoregressive ground truth on 10/10 prompts at temperature 0. GSM8K /
   IFEval / a tool-eval bench, DFlash2 vs MTP n=3, same box, same battery
   discipline. If DFlash2 loses, the revert is one flag: `STEP=7`.
2. **`max_num_batched_tokens` / chunked-prefill A/B.** Every speculative run on
   both engines logs `max_num_scheduled_tokens is set to 2048 based on the
   speculative decoding settings. This may lead to suboptimal performance.
   Consider increasing max_num_batched_tokens`. That is vLLM naming a free speedup
   we have not tested, and `tuned-recipes.md` §5.9's best single-Spark row adds
   `--chunked-prefill-size 4096`. Cheap, and it is the obvious next A/B.
3. **The Tier B contention lever from the Part D addendum.** The interactive TTFT
   regression is caused by Tier B's process being busy *at all*, not by which
   stream is busy — Tier B is in flight during ≥99.9 % of every interactive
   prefill, and its in-flight fraction is 46.9 % of wall time, of which 96 % is
   ambient and scene, neither of which has a deadline. The lever is therefore to
   make Tier B's in-flight fraction smaller (batch or decimate ambient, drop scene
   cadence, cap Tier B's `--max-num-seqs`), not to move a stream back to Tier A.
   Nothing in task 02 tested it.
4. **The interactive prefill lever: ~4,124 uncached prompt tokens per turn.**
   The Part D addendum, section 3, shows the interactive turn is the same work in
   all three runs — 15,324 prompt tokens of which 11,200 are served from the
   prefix cache, leaving an **uncached p50 of 4,124 tokens** (p95 4,162, spread
   88 tokens over the hour). Tier A's mean prefill time of 4.84 s per turn is
   essentially the whole 4.874 s TTFT p50, so TTFT here *is* the prefill of those
   ~4.1 k tokens, and the split's regression shows up as effective prefill
   throughput falling 1,259 → 846 tok/s on identical input. Two things follow
   that nothing in task 02 tested: whether the uncached 4.1 k can be made
   cacheable (it is the volatile tail of the interactive prompt, sitting behind a
   stable 11.2 k prefix and above Tier A's 1,600-token attention block), and
   whether `max_num_batched_tokens` (follow-up 2) changes how that prefill is
   chunked. This is the other half of follow-up 3: shrink the prefill or shrink
   Tier B's in-flight fraction.
5. **`gnome-shell` CPU contamination.** Ryan's desktop session (`gnome-shell`
   >400 % CPU for 14 h, plus `gnome-remote-desktop` and firefox) held the load
   average near 5 with both servers idle, through every Part D, E and G
   measurement. `tuned-recipes.md` §6.2 puts box load at 8–30 % of decode rate, so
   every absolute tok/s in this file is depressed by an unknown amount inside that
   band. The A/B comparisons survive it; the absolute numbers do not. Either fix
   the desktop session or re-run the headline rows on a quiet box before any of
   these numbers is quoted as "what a GB10 does".
6. **Tier A's KV pool is below `--max-num-seqs 8` on step 8.** DFlash2's 3.6 GB
   draft head cuts the pool to ~511 k tokens = **7.80x** concurrency at the full
   65,536-token context, so eight simultaneous full-context requests no longer fit
   where they did under MTP n=3 (11.20x). vLLM preempts rather than fails and
   Part D's traffic is nowhere near that shape, but the envelope is genuinely
   narrower and nothing has probed the preemption behaviour. Either raise
   `--gpu-memory-utilization` (Part A measured the headroom) or measure what
   preemption costs.
7. **The deploy units need a sequential start, and neither has ever been run.**
   Part B measured that launching both engines in the same second kills the
   second one (`Available KV cache memory: -21.04 GiB`), and it is a race, so it
   will not fail every time — a Tier B that wins can size a KV pool against a
   half-loaded Tier A and then serve quietly with a pool it never intended.
   `deploy/tier-b-vllm.service` carries the barrier (`After=` plus an
   `ExecStartPre` that polls Tier A's `/health` for up to 600 s) and both units
   carry the memory-dependency comment, but **both are drafts that have never
   been installed or started** — no sudo, and enabling either would take a port
   from a running server. The next brief should install them as user units on a
   box where that is affordable and verify: cold boot order, a Tier A restart
   under a live Tier B, and whether `Requires=tier-a-vllm.service` (currently
   commented out) is the coupling wanted.
8. **Ryan's wall-meter readings for `split-60m` are still blank.** Part D, "Wall
   watts", has the table with the GPU-domain figure already computed for the two
   agreed seconds — minute 10 = 2026-09-04T18:47:00 and minute 30 =
   19:07:00, box clock = UTC — and the local means to put beside them (25.95 W
   and 25.02 W over ±15 s). The meter reading is a physical step and was not
   taken, so the GPU-domain to wall-domain ratio for this box is still unknown.
   Either take the readings during the next long run or drop the row.
9. **Task 01 Part C, the 28 V adapter test, is still open.** Out of scope for
   task 02 by the brief's own wording; it becomes its own short brief when the
   adapter arrives. Recorded here so it does not fall off the list.
10. **RadixArk (`tuned-recipes.md` §7.3, 21.9 GB) is out of scope** and stays out
   until something asks for it — recorded here only so the next reader knows it
   was a deliberate omission and not an oversight.
