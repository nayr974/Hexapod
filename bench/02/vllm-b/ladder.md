# Task 02 Part B: Tier B vLLM flag ladder on gx10-1

Companion to `scoping.md` (what was chosen and why, before anything was
downloaded) and `serve.sh` / `probe_b.py` (how to reproduce). Results only;
every failure is recorded as a result.

Same format as task 01's `bench/01/vllm/ladder.md`.
All timestamps UTC, 2026-09-04.

## Versions and identity

| Thing | Value | How obtained |
|---|---|---|
| Host | `gx10-1`, DGX Spark, Ubuntu 24.04 aarch64, kernel 6.17.0-1032-nvidia | `uname -r` |
| GPU | NVIDIA GB10, compute capability **12.1** (sm_121) | `nvidia-smi --query-gpu=name,compute_cap --format=csv` |
| Driver | 580.173.02 | same |
| CUDA toolkit | 13.0, `nvcc` V13.0.88 | `nvcc --version` |
| Unified memory | 121.63 GiB total as vLLM sees it; `free -h` total 121 GiB | vLLM `gpu_worker.py` line, `free -h` |
| vLLM | **0.28.0** — the same venv Tier A runs in, no second venv | `python -c "import vllm;print(vllm.__version__)"` |
| torch | **2.13.0+cu130** | same |
| transformers | **5.16.1** | same |
| Python | 3.12.14, uv-managed | task 01 |
| venv | `/home/ryan/venvs/vllm` (shared with Tier A) | task 01 |
| Model repo | **`Qwen/Qwen3.5-4B`** | `scoping.md` section 0 |
| Revision | **`851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`** (pinned with `--revision` on every launch) | `scoping.md` 1.3 |
| Weights | 9.32 GB BF16, no `quantization_config` | HF `?blobs=true` + `config.json` |
| Model on disk | **8.8 GB**, `~/.cache/huggingface/hub/models--Qwen--Qwen3.5-4B` | `hf download`, 16:49:03–16:50:14, ungated, no token |
| Architecture | `Qwen3_5ForConditionalGeneration` — same class as Tier A | `config.json`, and vLLM's `Resolved architecture:` log line |
| Runtime | **NATIVE venv.** No docker path in this `serve.sh`; Part G owns containers. | `scoping.md` section 2 |
| Endpoint | `http://127.0.0.1:8004`, `--served-model-name tier-b` | `REWRITE-PLAN.md` section 3 |

Serving identity for the whole ladder: `--host 127.0.0.1 --port 8004
--served-model-name tier-b --max-model-len 16384 --max-num-seqs 8
--tensor-parallel-size 1 --revision <pinned> --enable-prompt-tokens-details
--reasoning-parser qwen3`.

## Deviations from the brief's flag list

Two base flags are present that Part B does not list. Both are carried from
task 01 for the same reasons task 01 gives, and both are justified by the
model's own card (`scoping.md` 1.6).

1. **`--reasoning-parser qwen3`** — the Qwen3.5 chat template opens every
   assistant turn with `<think>`, and the model card's four vLLM launch lines
   all carry this flag. Measured proof that it does work here, not just that it
   loads, is in step 7 below (`reasoning_tokens: 174` split out of `content`).
2. **`--enable-prompt-tokens-details`** — frontend-only, default `False` in vLLM
   0.28.0. Without it `usage.prompt_tokens_details.cached_tokens` is `null`, and
   step 2's evidence *is* that field.

One deviation in the ladder's numbering: **steps 5 and 6 add no flags.** The
brief's step 5 (JSON verdict) and step 6 (floor-classifier latency) are
verifications of the step-4 server, not new configuration. `serve.sh` keeps them
as empty cases so `STEP=N` means the same N here, in the brief and in `serve.sh`.

`VLLM_USE_DEEP_GEMM` is **not set**, per task 01's finding.

## No bring-up failures

Unlike Tier A, which needed four attempts, **Tier B loaded on the first try.**
The three environment problems task 01 recorded (`Python.h`, the default
`--gpu-memory-utilization`, `ninja` not on `PATH`) were all already fixed in the
venv and in the `serve.sh` this one was copied from. Nothing new appeared.

The one thing that did fail is not a bring-up failure but a *deployment* one,
and it is the answer to the question the brief asks at the end of Part B:
**starting both engines at once does not work.** Full record in
`simultaneous-start.txt`, summarised at the bottom of this file.

## The ladder

Flags are cumulative: step N runs with the flags of steps 1..N.
Reproduce any step with
`GPU_MEM_UTIL=0.20 STEP=N /home/ryan/Repos/Hexapod/bench/02/vllm-b/serve.sh`.
"Time to ready" is launch wall-clock to the `Available routes are:` line.
`free -h` is read immediately after ready, **with Tier A up at 0.50 as well** —
every number in this table is a two-engine number.

| Step | Flag added | Result | Time to ready | KV pool | Max concurrency @16384 | `free -h` used / available after load |
|---|---|---|---|---|---|---|
| 1 | (plain) `--max-model-len 16384 --max-num-seqs 8`, `--gpu-memory-utilization 0.15` | **PASS** | 181 s | 4.78 GiB / **127,622 tok** | **7.79x** | 89 Gi / 31 Gi |
| 1b | same, `--gpu-memory-utilization 0.20` | **PASS**, adopted | 98 s | 11.31 GiB / **302,672 tok** | 18.47x | 95 Gi / 25 Gi |
| 2 | `--enable-prefix-caching` | **PASS** | 136 s | 11.53 GiB / **308,277 tok** | 18.82x | 95 Gi / 25 Gi |
| 3 | `--scheduling-policy priority` | **PASS** | 100 s | 11.52 GiB / **307,846 tok** | 18.79x | 95 Gi / 25 Gi |
| 4 | `--limit-mm-per-prompt '{"image":4}'` | **PASS** | 101 s | 11.90 GiB / **318,194 tok** | 19.42x | 95 Gi / 25 Gi |
| 5 | *(no flag)* JSON verdict on the step-4 server | **PASS** | — | — | — | — |
| 6 | *(no flag)* floor latency on the step-4 server | **PASS** | — | — | — | — |
| 7 | `--enable-auto-tool-choice --tool-call-parser qwen3_coder` | **PASS** | 101 s | 11.59 GiB / **310,002 tok** | 18.92x | 96 Gi / 25 Gi |

Weight loading is 52–56 s in every row (8.61 GiB, 2 safetensors shards). The
spread in "time to ready" is entirely `init engine`: **96.99 s** on the very
first launch (cold `torch.compile` cache for this model) against **10.1–10.5 s**
once warm. Step 2's 48.06 s is the second compile: `--enable-prefix-caching`
changes the mamba cache mode to `align` and produces a different compile key.
Step 1's 181 s is therefore the honest cold number and ~100 s is the honest warm
one. Compare Tier A: 354 s cold, ~196 s warm.

**No FlashInfer JIT build happened at all.** Tier A's first load spent ~160 s
building `gen_gemm_sm120_module_cutlass_fp4` because it is an NVFP4 checkpoint;
this one is BF16 and needs no FP4 GEMM. `scoping.md` open question 2 is answered:
yes, the cold start is much shorter for that reason.

---

### Step 1 — plain serve. PASS, at 0.15, and again at 0.20

Command (from `logs/vllm-b-step1.log`):

```
/home/ryan/venvs/vllm/bin/vllm serve Qwen/Qwen3.5-4B \
  --host 127.0.0.1 --port 8004 --served-model-name tier-b \
  --revision 851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a \
  --tensor-parallel-size 1 --enable-prompt-tokens-details \
  --gpu-memory-utilization 0.15 --reasoning-parser qwen3 \
  --max-model-len 16384 --max-num-seqs 8
```

Launched 16:54:35, ready 16:57:36. **The brief's starting fraction of 0.15
works** — no OOM, no startup guard, no error of any kind:

```
INFO 09-04 16:55:46 [gpu_model_runner.py:5515] Model loading took 8.61 GiB memory and 52.514326 seconds
INFO 09-04 16:55:46 [interface.py:911] Setting attention block size to 528 tokens to ensure that attention page size is >= mamba page size.
INFO 09-04 16:55:46 [interface.py:935] Padding mamba page size by 0.76% to ensure that mamba page size and attention page size are exactly equal.
INFO 09-04 16:57:20 [gpu_worker.py:578] Available KV cache memory: 4.78 GiB
INFO 09-04 16:57:20 [kv_cache_utils.py:1869] GPU KV cache size: 127,622 tokens, Maximum concurrency for 16,384 tokens per request: 7.79x
INFO 09-04 16:57:23 [gpu_worker.py:804] Free memory on device (48.25/121.63 GiB) on startup. Desired GPU
  memory utilization is (0.15, 18.24 GiB). Actual usage is 11.11 GiB for consumed memory (weights +
  non-torch), 2.36 GiB for peak activation, and 0.14 GiB for CUDAGraph memory. ... Current kv cache
  memory in use is 4.78 GiB.
INFO 09-04 16:57:23 [core.py:347] init engine (profile, create kv cache, warmup model) took 96.99 s (compilation: 16.87 s)
```

Smoke test (`step1-0.15-smoke.txt`): `/health` 200, `/v1/models` returns
`tier-b`, and an 8-token completion returns `'Hello there, friend!'` in
**16.263 s** — the first-request Triton JIT spike task 01 documented, here on a
much smaller model. The second and every later 8-token completion is ~0.41 s.

**Why 0.15 was not kept.** `Maximum concurrency for 16,384 tokens per request:
7.79x` is **below `--max-num-seqs 8`**. Nothing in Part D's workload comes close
(the largest Tier B stream is the ~4.8k ambient prompt, so eight concurrent
sequences want ~38k tokens against a 127k pool), so 0.15 would have served this
task correctly. It was raised anyway because a served config whose KV pool
cannot hold its own declared concurrency is a trap for whoever reads the flags
later, and the memory is there:

```
0.15  ->  18.24 GiB budget,  4.78 GiB KV,  127,622 tok,   7.79x
0.20  ->  24.33 GiB budget, 11.31 GiB KV,  302,672 tok,  18.47x
```

**0.20 is the number recorded as "the number that works"** and every later step
uses it. Launched 16:58:44, ready 17:00:22 (98 s — the compile cache was warm by
then), `logs/vllm-b-step1-gmu020.log`:

```
INFO 09-04 17:00:08 [gpu_worker.py:578] Available KV cache memory: 11.31 GiB
INFO 09-04 17:00:08 [kv_cache_utils.py:1869] GPU KV cache size: 302,672 tokens, Maximum concurrency for 16,384 tokens per request: 18.47x
INFO 09-04 17:00:10 [gpu_worker.py:804] Free memory on device (49.01/121.63 GiB) on startup. Desired GPU
  memory utilization is (0.2, 24.33 GiB). Actual usage is 11.32 GiB for consumed memory (weights +
  non-torch), 1.69 GiB for peak activation, and 0.13 GiB for CUDAGraph memory.
```

Note `Free memory on device (48.25/121.63 GiB)`: vLLM sees only 48 GiB free
because Tier A holds the rest, but it compares the request against the
**total**, exactly as `scoping.md` 2 predicted. 0.20 x 121.63 = 24.33 GiB is
well under 48, so the startup guard never fires. The practical ceiling for a
second engine here is around 0.40, not 0.92.

**Kernel selection.** No FP4 anywhere, as expected for BF16, and no "not
supported" warning of any kind:

```
INFO 09-04 [qwen_gdn_linear_attn.py:158] Using Triton/FLA GDN prefill kernel (requested=auto, head_k_dim=128).
INFO 09-04 [qwen_gdn_linear_attn.py:505] GDN decode kernel: cuda
INFO 09-04 [cuda.py:486] Using FLASH_ATTN attention backend out of potential backends: ['FLASH_ATTN', 'FLASHINFER', 'TRITON_ATTN', 'FLEX_ATTENTION'].
```

---

### Step 2 — `--enable-prefix-caching`. PASS

Launched 17:00:46, ready 17:03:02 (136 s; the extra ~38 s over step 1b is a
second `torch.compile`, see below). KV pool 11.53 GiB / 308,277 tokens, 18.82x.

**The attention block size is 528 tokens**, and that is the headline result of
this step:

```
INFO 09-04 16:55:46 [interface.py:911] Setting attention block size to 528 tokens to ensure that attention page size is >= mamba page size.
INFO 09-04 16:55:46 [interface.py:935] Padding mamba page size by 0.76% to ensure that mamba page size and attention page size are exactly equal.
INFO 09-04 [config.py:605] Mamba cache mode is set to 'align' for Qwen3_5ForConditionalGeneration by default when prefix caching is enabled
```

Same mechanism as Tier A — 24 of 32 layers are Gated-DeltaNet, so the attention
page must be at least as large as the mamba page — but **528 tokens, not Tier
A's 1,568/1,600.** The block scales with the model's hidden size, and Tier B is
half of Tier A's width.

This is good news, and it is the opposite of task 01's conclusion for Tier A.
The brief asks specifically about the ambient appraiser's 4k prefix. Verified
with `probe_b.py prefix` — two **identical** ambient-appraiser prompts built by
`loadgen.build_ambient_messages` (`step2-prefix.txt`):

```
prompt: system=3000 words + user=742 words (ambient appraiser shape)
run 1: 2.560s prompt_tokens=4763 completion_tokens=37 cached_tokens=0
run 2: 1.877s prompt_tokens=4763 completion_tokens=37 cached_tokens=4752
metrics: vllm:prefix_cache_queries_total{engine="0",model_name="tier-b"} 25937.0
metrics: vllm:prefix_cache_hits_total{engine="0",model_name="tier-b"} 4752.0
```

`4752 = 9 x 528` — **every complete block was reused, 99.8 % of the 4,763-token
prompt**, and the request got 27 % faster (2.560 s -> 1.877 s). Compare task 01
Part D step 2 on Tier A, where the same 4k prompt would have cached **1,600 of
~4,000 tokens** at a 1,600-token block, and with MTP on the last complete block
is held back as well.

**So: moving the ambient appraiser to Tier B does not just move it to a smaller
model, it also moves it to a model where its stable prefix actually caches.**
The 500-token scene text and the 300-token floor prompt are still below one
block and still cache nothing — that part of task 01's finding is unchanged.
This is a hybrid model with a large block, and 528 is the number.

---

### Step 3 — `--scheduling-policy priority`. PASS

Launched 17:03:31, ready 17:05:11 (100 s). Loads and serves. `non-default args`
in the log confirms it:

```
INFO 09-04 17:03:34 [api_utils.py:272] non-default args: {'model_tag': 'Qwen/Qwen3.5-4B',
  'enable_prompt_tokens_details': True, 'host': '127.0.0.1', 'port': 8004, 'model': 'Qwen/Qwen3.5-4B',
  'revision': '851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a', 'max_model_len': 16384,
  'served_model_name': ['tier-b'], 'reasoning_parser': 'qwen3', 'gpu_memory_utilization': 0.2,
  'enable_prefix_caching': True, 'max_num_seqs': 8, 'scheduling_policy': 'priority'}
```

KV pool statistically identical to step 2 (11.52 GiB / 307,846 tokens, 18.79x).
8-token completion in **0.410 s** (`step3-smoke.txt`) — no JIT spike this time,
because the Triton kernels were cached by the step-2 run.

Whether priority is actually *honoured* is Part D's job, not this step's. Task
01 Part E found it inert on Tier A for a reason that has nothing to do with the
flag: with one engine the queue never formed. Two engines is precisely the
change that might let it form.

---

### Step 4 — vision. PASS

`--limit-mm-per-prompt '{"image":4}'`. Launched 17:05:29, ready 17:07:10
(101 s). KV pool 11.90 GiB / 318,194 tokens, 19.42x. The encoder budget line:

```
INFO 09-04 17:06:42 [gpu_model_runner.py:6590] Encoder cache will be initialized with a budget of 16384 tokens, and profiled with 1 image items of the maximum feature size.
```

`bench/01/vllm/probe.py vision` against `VLLM_BASE=http://127.0.0.1:8004
SERVED=tier-b`, using the same stdlib-generated PNGs task 01 used
(`step4-vision.txt`). **Both cases describe the shapes correctly.**

One image, ground truth *red square on white*:

```
RESPONSE VERBATIM:
A red square.
usage: {"prompt_tokens": 101, "total_tokens": 106, "completion_tokens": 5,
        "prompt_tokens_details": {..., "multimodal_tokens": {"image": 64}}}
```

Four images, ground truth *red square; blue circle; green horizontal stripe;
yellow triangle*:

```
RESPONSE VERBATIM:
Here are the descriptions of the images in order:

- A solid red square.
- A solid blue circle.
- A solid green horizontal rectangle.
- A solid yellow triangle.
usage: {"prompt_tokens": 299, "total_tokens": 339, "completion_tokens": 40,
        "prompt_tokens_details": {..., "multimodal_tokens": {"image": 256}}}
```

Four for four on colour and shape, in the right order. "Green horizontal
rectangle" for a horizontal stripe is correct, not an error. 64 image tokens
per 640x480 PNG.

---

### Step 5 — the JSON verdict. PASS, with **no** `response_format` and **no** guided decoding

The exact ambient-appraiser prompt from `bench/01/loadgen.py`
(`build_ambient_messages`, whose system half ends in `AMBIENT_SCHEMA`), five
different volatile briefs, `max_tokens=60`, `temperature=0`,
`chat_template_kwargs {"enable_thinking": false}`, `priority=1` — i.e. exactly
what Part D will send. `probe_b.py json --n 5` (`step5-json.txt`) parses the
reply with `json.loads` and then checks the contract: all five keys present,
`salience` an int in 0–10, `drive` in
`{social,curiosity,care,play,restless,calm}`, `suggest` in
`{hold,feel,note,act}`, `addressed` a bool.

```
k=0 2.565s prompt=4763 completion=37 OK
   content: {"salience": 1, "drive": "calm", "impulse": "lean into the quiet", "suggest": "hold", "addressed": false}
k=1 2.348s prompt=4749 completion=42 OK
   content: {"salience": 4, "drive": "curiosity", "impulse": "allison's pause feels like a held question", "suggest": "note", "addressed": true}
k=2 2.485s prompt=4767 completion=44 OK
   content: {"salience": 4, "drive": "curiosity", "impulse": "Lena's voice cuts through the dim, demanding attention.", "suggest": "note", "addressed": true}
k=3 2.191s prompt=4750 completion=39 OK
   content: {"salience": 2, "drive": "curiosity", "impulse": "the track is short do not", "suggest": "note", "addressed": true}
k=4 2.366s prompt=4767 completion=42 OK
   content: {"salience": 1, "drive": "curiosity", "impulse": "devon's voice is dry, not urgent", "suggest": "note", "addressed": false}

5/5 parsed and matched the contract shape (response_format=False)
```

**`response_format` was not needed and was not used**, and neither was xgrammar
or any other guided-decoding path. One JSON object, one line, no prose, no
markdown fence, every enum respected. `scoping.md` open question 4 — "is that
still free at 4B?" — is answered yes for this prompt. `probe_b.py json
--response-format` exists to re-run the same battery with
`{"type": "json_object"}` if a later change makes it necessary; it was not run
as part of this pass because the unguided result was clean.

Caveat worth stating: five samples at `temperature=0` is evidence that the
prompt works, not a rate. Part D drives hundreds of these and its
`requests.jsonl` is where a real parse-failure rate would show up.

---

### Step 6 — floor-classifier idle latency. PASS, and it beats Tier A on both numbers

`probe_b.py floor --n 20` against Tier B on an otherwise idle box (Tier A up but
receiving nothing), streaming, no deadline enforced — the same prompts, sampling
and TTFT method as `bench/01/floor_probe.py`, which is left untouched
(`step6-floor.txt`).

```
http://127.0.0.1:8004  model=tier-b  n=20
IDLE server, no deadline: floor TTFT mean 0.160s median 0.144s min 0.101s max 0.192s
floor total  mean 0.294s median 0.288s min 0.197s max 0.345s
completion_tokens [3, 3, 4, 4, 4, 4, 3, 4, 4, 4, 4, 4, 4, 4, 3, 3, 4, 4, 4, 4]
```

Against task 01's Tier A figures, which the brief names as the bar:

| | Tier A (27B NVFP4 + MTP, 10 req) | **Tier B (4B BF16, 20 req)** | ratio |
|---|---|---|---|
| TTFT mean | 0.402 s | **0.160 s** | **0.40x** |
| TTFT median | 0.417 s | **0.144 s** | 0.35x |
| TTFT min / max | 0.289 / 0.426 s | **0.101 / 0.192 s** | |
| total mean | 0.537 s | **0.294 s** | **0.55x** |
| total median | 0.550 s | **0.288 s** | 0.52x |
| total min / max | — / — | **0.197 / 0.345 s** | |
| completion_tokens | 3–4 | 3–4 | same |

**Tier B beats Tier A on both, by 2.5x on TTFT and 1.8x on total.** The
worst of the 20 Tier B requests (0.345 s) is still faster than the *best* of the
10 Tier A requests (0.426 s), and it is 0.345 s against a 1.0 s deadline —
2.9x of headroom on an idle box.

The split is where `scoping.md` 1.5 predicted. TTFT fell 0.242 s and decode fell
only 0.001 s (Tier A: 0.537 − 0.402 = 0.135 s of decode; Tier B: 0.294 − 0.160 =
0.134 s). **All of the gain is in prefill and fixed overhead, none of it in
decode**, which is exactly why a smaller *parameter count* mattered here and a
smaller *quantization* would not have. Tier B emits the same 3–4 tokens, and it
emits them at roughly the same rate Tier A does with MTP.

The verdicts are also sane — 15 `SILENT`, 5 `RESPOND` (`RESPOND` at k=0, 1, 6,
14, 15, the five 3-token replies; an earlier "13 / 7" here was a miscount
against the rows quoted below), no
malformed output, no
explanation despite `FLOOR_SYSTEM`'s "Do not explain" being the only thing
holding it back:

```
floor k=0 ttft=0.101s total=0.197s completion_tokens=3 verdict='RESPOND'
floor k=3 ttft=0.185s total=0.333s completion_tokens=4 verdict='SILENT'
...
```

This is an idle-server number. Whether it survives the full ambient load is Part
D's question, not this one's.

---

### Step 7 — tool calling. PASS

`--enable-auto-tool-choice --tool-call-parser qwen3_coder`. Launched 17:07:58,
ready 17:09:39 (101 s). KV pool 11.59 GiB / 310,002 tokens, 18.92x.

**Parser choice: `qwen3_coder`, and it is not a guess — the model card names
it.** `https://huggingface.co/Qwen/Qwen3.5-4B/resolve/main/README.md` carries
this line verbatim in its vLLM section:

```
vllm serve Qwen/Qwen3.5-4B --port 8000 --tensor-parallel-size 1 --max-model-len 262144 \
  --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_coder
```

(In vLLM 0.28.0 `qwen3_coder` and `qwen3_xml` both resolve to the same
`Qwen3EngineToolParser` — `vllm/tool_parsers/__init__.py` lines 173 and 177 —
so the name cannot matter here. `scoping.md` section 3.)

One `get_weather` tool definition through `bench/01/vllm/probe.py tools`
(`step7-tools.txt`). **The call is parsed**, not left as text:

```
"tool_calls": [
  {
    "id": "chatcmpl-tool-9d9a444d208001ff",
    "type": "function",
    "function": {
      "name": "get_weather",
      "arguments": "{\"city\": \"Calgary\", \"unit\": \"celsius\"}"
    }
  }
],
"finish_reason": "tool_calls"
"system_fingerprint": "vllm-0.28.0-14e2c910"
```

`content` is `null` and `finish_reason` is `tool_calls`, which is the
distinction that matters: task 01 recorded that on the RRRobot workstation the
`hermes` parser left the call unparsed with `finish_reason=stop`.

**Is a reasoning parser needed, as it was for Tier A? Yes.**
(`step7-reasoning-parser.txt`.) Same question, twice, on the step-7 server:

```
--- thinking ON (no chat_template_kwargs) ---
content : '\n\nYes'
usage   : {"prompt_tokens": 19, "total_tokens": 197, "completion_tokens": 178,
           "completion_tokens_details": {"reasoning_tokens": 174}}
reasoning: 'Thinking Process:\n\n1.  **Analyze the Request:**\n    *   Question: "Is 17 prime?"\n
            *   Constraint: "One word."\n\n2.  **Determine the Fact:** ...'

--- thinking OFF (chat_template_kwargs {"enable_thinking": false}, as loadgen sends) ---
content : 'Yes'
usage   : {"prompt_tokens": 21, "total_tokens": 23, "completion_tokens": 2,
           "completion_tokens_details": {"reasoning_tokens": 0}}
```

With thinking on, **174 of 178 completion tokens are reasoning**, and the parser
puts them in their own field so `content` is the two-character answer. Without
`--reasoning-parser qwen3` all 174 would land in `content` and every JSON
consumer in Part D would fail to parse. Note the field name in this vLLM's
response is **`reasoning`**, not `reasoning_content` — worth knowing before
writing a client against it.

Task 01's client-side suppression (`chat_template_kwargs {"enable_thinking":
false}` on every request) still does the heavier lifting: it removes the 174
tokens rather than relocating them. Both are kept, for the same reason task 01
kept both.

---

## The final configuration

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

Equivalently: `GPU_MEM_UTIL=0.20 STEP=7 DETACH=1 bench/02/vllm-b/serve.sh`,
with `PATH` including `/home/ryan/venvs/vllm/bin` and `HF_HUB_OFFLINE=1`.

### The two servers left running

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
| Warm? | yes, `bench/01/warmup.py` at 17:18 | yes, `VLLM_BASE=…:8004 SERVED=tier-b bench/01/warmup.py` at 17:18 |

Both logs carry the name of the *simultaneous-start test* because that test is
what last restarted them; the servers themselves are the sequential restore, and
their launch commands are the ones above.

### `free -h` with both servers up, warm and idle

```
$ free -h                                        # 2026-09-04T17:18:51Z
               total        used        free      shared  buff/cache   available
Mem:           121Gi        99Gi       1.3Gi       709Mi        22Gi        21Gi
Swap:           15Gi       1.3Gi        14Gi
$ grep MemAvailable /proc/meminfo
MemAvailable:   22923516 kB
```

For the three-way comparison — all `free -h` "used / available", same box, same
day:

| State | used | available |
|---|---|---|
| nothing running | 6.9 Gi | 114 Gi |
| Tier A alone at 0.70 (task 01) | 95 Gi | 26 Gi |
| Tier A alone at 0.50 (Part A) | 70 Gi | 50 Gi |
| **Tier A 0.50 + Tier B 0.20** | **99 Gi** | **21 Gi** |

Lowering Tier A from 0.70 to 0.50 freed 24 GiB; Tier B took 29 GiB of it. The
box ends up 5 GiB tighter than task 01 left it, with a second model serving.

### The KV pool is not reproducible to the token

Worth recording because it will confuse someone: **the same Tier A flags
produced two different KV pools on this box, an hour apart.**

| Tier A launch | free at startup | consumed (weights + non-torch) | KV pool |
|---|---|---|---|
| 16:44:41 (Part A) | 111.93 / 121.63 GiB | 25.63 GiB | 32.69 GiB / **737,280 tok**, 11.25x |
| 17:12:46 (restore) | 108.91 / 121.63 GiB | 22.11 GiB | 36.21 GiB / **815,689 tok**, 12.45x |

Identical command, 3.5 GiB and 78,409 tokens of difference, because the pool is
computed as `fraction x total − whatever the profiler observes as consumed`, and
what it observes depends on the state of a *shared, unified* memory pool at that
instant. Tier B shows the same spread on a smaller scale across its own six
launches: 302,672 / 308,277 / 307,846 / 318,194 / 310,002 / 308,709 tokens for
the same 0.20, a 5 % band.

This is the same phenomenon as the RRRobot host's Fish TTS problem, which task
01's `scoping.md` 1.7 recorded — "`--gpu-memory-utilization` on a shared GPU made
the KV size depend on boot order" — and the same fix applies if determinism ever
matters: vLLM prints the exact `--kv-cache-memory=<bytes>` that would pin it, in
the `Free memory on device` line, on every start.

### Idle GPU power at 1 Hz, both servers up

`bench/02/vllm-b/idle-both-1hz.csv`, 62 samples, 17:10:59–17:12:00, both engines
up, warm and receiving nothing:

```
nvidia-smi --query-gpu=timestamp,power.draw,temperature.gpu,clocks.sm,utilization.gpu --format=csv -l 1
```

| | mean | p50 | p90 | min | max |
|---|---|---|---|---|---|
| power.draw | **10.89 W** | 10.91 | 11.26 | 10.35 | 11.57 |
| temperature.gpu | **44.0 C** | 44 | 45 | 43 | 46 |
| clocks.sm | **2409.7 MHz** | 2411 | 2411 | 2405 | 2411 |
| utilization.gpu | 0.26 % | 0 | 2 | 0 | 2 |

Task 01 measured Tier A **alone** idle at 12.59 W, 50 C, 2411 MHz. **Two idle
engines draw slightly less than task 01's single-engine idle reading** and run
6 C cooler — an idle vLLM engine costs essentially nothing in the GPU domain,
and task 01's higher figure is the tail of the load that had just finished, not
a per-engine cost. The SM clock sits pinned at 2405–2411 MHz throughout, so
there is no idle downclock to confuse a later throttle analysis.

---

## Sequential vs simultaneous start: the second engine fails

Full transcript: `simultaneous-start.txt`. Server logs:
`bench/02/logs/vllm-a-simul.log`, `bench/02/logs/vllm-b-simul.log`.

`CLAUDE.md` says the RRRobot "sequential engine start" rule is a hypothesis on
this box, not an inherited fact. **The hypothesis is confirmed, and the
mechanism is not the one task 01's failure 2 would suggest.**

Both servers were stopped (`free -h`: 6.9 Gi used, 114 Gi available), then both
launched in the same wall-clock second, 17:12:46:

```
GPU_MEM_UTIL=0.50 STEP=7 DETACH=1 LOG=.../vllm-a-simul.log bench/01/vllm/serve.sh
GPU_MEM_UTIL=0.20 STEP=7 DETACH=1 LOG=.../vllm-b-simul.log bench/02/vllm-b/serve.sh
```

Tier A survived and served. **Tier B died**, 89 s later:

```
(EngineCore pid=604712) INFO 09-04 17:14:06 [gpu_model_runner.py:5515] Model loading took 8.61 GiB memory and 59.491797 seconds
(EngineCore pid=604712) INFO 09-04 17:14:15 [gpu_worker.py:578] Available KV cache memory: -21.04 GiB
(EngineCore pid=604712) ERROR 09-04 17:14:15 [core.py:1346]   File ".../vllm/v1/core/kv_cache_utils.py", line 738, in _check_enough_kv_cache_memory
(EngineCore pid=604712) ERROR 09-04 17:14:15 [core.py:1346]     raise ValueError(
(EngineCore pid=604712) ERROR 09-04 17:14:15 [core.py:1346] ValueError: No available memory for the cache blocks. Try increasing
  `gpu_memory_utilization` when initializing the engine (this flag also controls CPU memory reservation
  on the CPU backend, despite its name).
(APIServer pid=604417) RuntimeError: Engine core initialization failed. See root cause above. Failed core proc(s): {}
```

**`Available KV cache memory: -21.04 GiB`** is the whole story.

It did **not** fail on the startup guard task 01 hit
(`Free memory on device ... is less than desired GPU memory utilization`). Both
processes passed that, because at 17:12:46 neither had allocated anything and
114 GiB was free. It failed one phase later, in KV sizing, where vLLM computes

```
pool = gpu_memory_utilization x TOTAL  -  (everything the device reports consumed at profile time)
```

On a unified-memory part "the device" is the whole box, so Tier A's 21.81 GiB of
weights — still streaming in at 17:14:15, since Tier A did not finish loading
until 17:16:03 — were charged against Tier B's 24.33 GiB budget. 24.33 minus
what the profiler saw is −21.04.

Three things follow, and they are why both units in `deploy/` now carry a
start-order comment:

1. **Start order is a hard dependency, not a preference.** The second engine
   must not reach its profiling phase until the first has finished loading.
   Waiting on the first server's `/health` is the cheap correct barrier.
2. **The error message points at the wrong fix.** "Try increasing
   `gpu_memory_utilization`" is exactly backwards here: a larger fraction for
   Tier B while Tier A is loading makes the collision worse.
3. **It is a race, so it is not reliably reproducible.** Tier B lost by ~2
   minutes here. A faster Tier B or a slower Tier A could produce a Tier B that
   starts, sizes a pool against a half-loaded Tier A, and then serves quietly
   with a KV pool it never intended — worse than a crash. Sequence it.

Restore, sequentially, in the transcript:

```
Tier A healthy at 2026-09-04T17:16:38Z   (KV 36.21 GiB / 815,689 tok)
now starting Tier B, T0=2026-09-04T17:16:42Z
Tier B healthy at 2026-09-04T17:18:22Z   (KV 11.55 GiB / 308,709 tok)
```

Both then warmed with `bench/01/warmup.py`. This is the layout Part D inherits.

---

## What is untested

- **`--speculative-config` on Tier B.** The MTP head is in the checkpoint
  (`scoping.md` 1.4) and the model card names `qwen3_next_mtp` as the method
  string. Not in Part B's ladder, not tried.
- **The 0.15 configuration under real load.** It served the smoke test and was
  then replaced. If Tier B ever has to shrink to make room for STT/TTS, 0.15 is
  a known-good starting point with a 127k-token pool.
- **`deploy/tier-b-vllm.service`** is a draft and has **never been started**,
  like Tier A's. It is marked so in its own comments.
- **The docker path.** Deliberately absent from this `serve.sh`; Part G owns it.
- **Only the BF16 checkpoint was tried.** It loaded on the first attempt, so
  neither `RedHatAI/Qwen3.5-4B-FP8-dynamic` nor `AxionML/Qwen3.5-4B-NVFP4` was
  downloaded.

## A hazard worth repeating

`pkill -f '/home/ryan/venvs/vllm/bin/vllm'` — the command task 01's `ladder.md`
recommends — **kills the shell that runs it**, because that shell's own
`/proc/<pid>/cmdline` contains the pattern. It happened here at 16:44:27 (the
calling shell died with exit 144 after the server had already been signalled).
The servers do stop, but the caller never sees it happen and any command after
the `pkill` in the same line never runs.

Once two servers exist, `pkill` is the wrong tool anyway: it takes both. Stop
one by PID —

```
kill 605850                       # tier-b only, PID from the '(APIServer pid=N)' log line
kill 604376                       # tier-a only
```

— and if a pattern really is needed, use one that cannot match itself:

```
pgrep -af 'venvs/vllm/bin/vll[m]'
```

## How to reproduce anything in this file

```
export PATH="/home/ryan/venvs/vllm/bin:$HOME/.local/bin:$PATH"    # ninja for the FlashInfer JIT
export HF_HUB_OFFLINE=1

# the model (once)
hf download Qwen/Qwen3.5-4B --revision 851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a

# any ladder step (flags cumulative, 1..7; 5 and 6 add no flags)
GPU_MEM_UTIL=0.20 STEP=3 bench/02/vllm-b/serve.sh                 # foreground
GPU_MEM_UTIL=0.20 STEP=7 DETACH=1 bench/02/vllm-b/serve.sh        # background, prints the pgid
DRY_RUN=1 STEP=7 bench/02/vllm-b/serve.sh                         # print the command only

# the per-step verifications, in the order the ladder used them
V=/home/ryan/venvs/vllm/bin/python
VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b $V bench/01/vllm/probe.py smoke    # step 1
$V bench/02/vllm-b/probe_b.py prefix                                             # step 2
VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b $V bench/01/vllm/probe.py smoke    # step 3
VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b $V bench/01/vllm/probe.py vision   # step 4
$V bench/02/vllm-b/probe_b.py json  --n 5                                        # step 5
$V bench/02/vllm-b/probe_b.py floor --n 20                                       # step 6
VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b $V bench/01/vllm/probe.py tools    # step 7

# warm either server after a restart (env override added in task 02 Part A)
$V bench/01/warmup.py                                                # tier-a
VLLM_BASE=http://127.0.0.1:8004 SERVED=tier-b $V bench/01/warmup.py  # tier-b

# the Tier A comparison number for step 6, from task 01's own script
$V bench/01/floor_probe.py
```

## Files this part produced

| Path | What |
|---|---|
| `bench/02/vllm-b/scoping.md` | what was chosen and why, before anything was downloaded |
| `bench/02/vllm-b/ladder.md` | this file |
| `bench/02/vllm-b/serve.sh` | the Part B ladder driver and final launcher (`STEP` defaults to 7) |
| `bench/02/vllm-b/probe_b.py` | the prefix / json / floor verifications, stdlib + httpx |
| `bench/02/vllm-b/step1-0.15-smoke.txt` | step 1 at 0.15: health, `/v1/models`, first completion |
| `bench/02/vllm-b/step2-prefix.txt` | step 2: `cached_tokens` on the second identical 4k prompt |
| `bench/02/vllm-b/step3-smoke.txt` | step 3: priority loads and serves |
| `bench/02/vllm-b/step4-vision.txt` | step 4: 1 image and 4 images, verbatim |
| `bench/02/vllm-b/step5-json.txt` | step 5: 5 ambient verdicts, parsed and shape-checked |
| `bench/02/vllm-b/step6-floor.txt` | step 6: 20 floor requests vs task 01's Tier A numbers |
| `bench/02/vllm-b/step7-tools.txt` | step 7: the parsed `get_weather` call |
| `bench/02/vllm-b/step7-reasoning-parser.txt` | step 7: proof the reasoning parser is doing work |
| `bench/02/vllm-b/final-both-up.txt` | both warmed, `free -h`, PIDs |
| `bench/02/vllm-b/idle-both-1hz.csv` | 62 s of 1 Hz idle GPU sampling with both up |
| `bench/02/vllm-b/simultaneous-start.txt` | the simultaneous-start test and the sequential restore |
| `bench/02/logs/vllm-b-step{1,2,3,4,7}.log` | one server log per ladder step |
| `bench/02/logs/vllm-b-step1-gmu020.log` | step 1 re-run at 0.20 |
| `bench/02/logs/vllm-b-simul.log` | **the failure**: Tier B started alongside Tier A |
| `bench/02/logs/vllm-a-simul.log` | Tier A in the same test; also the running Tier A's log |
| `bench/02/logs/vllm-b-final.log` | the Tier B left running for Part D |
| `bench/02/logs/vllm-a-gmu050.log` | Part A: Tier A's 0.50 restart |
| `bench/02/logs/partA-notes.txt` | Part A: `free -h` before/after, warm-up, vLLM accounting |
| `bench/02/logs/hf-download-tier-b.log` | model download |
| `deploy/tier-b-vllm.service` | draft systemd unit, **untested** |
