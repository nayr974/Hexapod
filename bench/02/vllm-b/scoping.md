# Task 02 Part B: scoping note for Tier B serving

Written on `gx10-1` (DGX Spark, GB10 sm_121, arm64), 2026-09-04 16:44–16:52 UTC,
**before anything was downloaded**. Nothing here is a measurement on this box
except the vLLM-registry and version output quoted in section 3, which is read
from the already-installed venv. Everything else is Hugging Face Hub metadata,
`recipes.vllm.ai` and model-card text read over the network.

Companion files: `serve.sh` (the Part B flag ladder) and `ladder.md` (what
actually happened when it ran).

Style and structure follow task 01's `bench/01/vllm/scoping.md`.

---

## 0. Summary and recommendation

| Question | Answer |
|---|---|
| Model | **`Qwen/Qwen3.5-4B`** @ **`851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`**, 9.32 GB of weights, **BF16** |
| Why not NVFP4/FP8 | **Neither the model authors (`Qwen`) nor `unsloth` publish an NVFP4 or FP8 build of any Qwen3.5-4B**. Verified by author-scoped Hub queries, section 1.3. The brief allows BF16 at this size and that is what was taken. |
| Best FP8 fallback | `RedHatAI/Qwen3.5-4B-FP8-dynamic` @ `397b7ba47a99b3221ebfc0cfc5a279118cb733ad`, 8.03 GB — only **1.3 GB** smaller than BF16, because the vision tower (98 ignored modules) and the tied 248,320 x 2560 embedding stay BF16 |
| Best NVFP4 fallback | `AxionML/Qwen3.5-4B-NVFP4` @ `4521f321dc8c46d255929203ae6d3062e51d52fa`, 4.19 GB, `modelopt` — smallest, but a low-traffic third-party repo whose `ignore` list has **one** vision entry, i.e. the vision tower looks quantized |
| Architecture | `Qwen3_5ForConditionalGeneration` — **identical class to Tier A**, natively multimodal |
| vLLM 0.28.0 support | **Yes, verified in the installed registry** (section 3): the class is in `_MULTIMODAL_MODELS`, not in the text-only table |
| Parsers | `--reasoning-parser qwen3` and `--tool-call-parser qwen3_coder`, both **named by the model card itself** (section 1.6), both present in this vLLM (section 3) |
| Gated / token | ungated, `gated: False`; no HF token on this box (task 01 scoping.md section 4 still holds) |
| Port / name | `127.0.0.1:8004`, `--served-model-name tier-b` (`REWRITE-PLAN.md` section 3) |

**Recommendation.** Serve **`Qwen/Qwen3.5-4B` BF16** as Tier B, in the same
`/home/ryan/venvs/vllm` venv as Tier A (vLLM 0.28.0), pinned with `--revision`.
Five reasons, in order of weight:

1. **The preferred quantizations do not exist from the preferred sources.** The
   brief prefers "an NVFP4 or FP8 checkpoint from the model authors or
   `unsloth`". For Qwen3.5-4B there is no such artefact: `Qwen` ships only
   `Qwen3.5-4B` and `Qwen3.5-4B-Base`, `unsloth` ships only a BF16 mirror and
   GGUFs (section 1.3). The brief's own fallback — "BF16 is acceptable at this
   size (about 8 GB)" — is therefore the operative clause, and 9.32 GB is that
   size.
2. **Quantization buys almost nothing here and costs risk.** Tier B's binding
   measurement is Part B step 6: beat Tier A's **0.402 s TTFT / 0.537 s total**
   on the floor classifier. Task 01's floor probe emitted **3–4 completion
   tokens** per request (`bench/01/runs/final-60m/floor-probe-idle.txt`), so
   0.135 s of that 0.537 s is decode and **0.402 s is prefill plus fixed
   overhead**. Prefill of a ~300-token prompt is compute-bound, not
   bandwidth-bound, and drops with parameter count, not with bytes per
   parameter. Shrinking 9.32 GB to 4.19 GB moves the smaller half of the
   smaller term. It is not worth a quantized vision tower.
3. **Same architecture as Tier A, on a code path already proven on this GPU.**
   `Qwen3_5ForConditionalGeneration` is exactly the class task 01 brought up:
   the FlashInfer `arch=sm121` selection, the Gated-DeltaNet hybrid attention,
   the 1600-token attention block, the `qwen3` reasoning parser and the
   `qwen3_coder` tool parser are all already-measured behaviour here
   (`bench/01/vllm/ladder.md`). A different family would put every one of those
   back in question for no gain.
4. **BF16 keeps the vision tower and the JSON/tool behaviour exactly as the
   authors shipped them.** Part B asks Tier B to do vision (4 images), JSON in
   a contract shape, and tool calling. Those are the three behaviours most
   often damaged by aggressive post-training quantization, and Tier B is the
   model that will run the ambient appraiser, the scene gist and the floor
   classifier — every JSON-shaped consumer in the system.
5. **It fits with room to spare.** Part A left **50 GiB available**
   (`free -h`, 16:50:42 UTC). 9.32 GB of weights inside a
   `--gpu-memory-utilization 0.15` budget (18.24 GiB of the 121.63 GiB total)
   leaves roughly 7–8 GiB of KV pool against the `8 x 16384 = 131,072` tokens
   the brief's `--max-num-seqs 8 --max-model-len 16384` needs.

Reversibility, so this is not a one-way door: all three candidates are the same
architecture, the same parsers and the same `serve.sh`. Swapping is
`MODEL=... REVISION=... bench/02/vllm-b/serve.sh`, plus one download:

| Path | Download | Weights | Notes |
|---|---|---|---|
| `Qwen/Qwen3.5-4B` (chosen) | 9.34 GB | 9.32 GB BF16 | authors, ungated, no quant risk |
| `RedHatAI/Qwen3.5-4B-FP8-dynamic` | 8.05 GB | 8.03 GB | if 1.3 GiB of headroom ever matters |
| `AxionML/Qwen3.5-4B-NVFP4` | 4.21 GB | 4.19 GB | if headroom matters a lot and vision can be re-verified |

---

## 1. Model

### 1.1 Is there a *successor* to Qwen3.5-4B in the same family?

The brief says "a Qwen3.5-4B class vision-language model, **or its current
successor in the same family**". Tier A is Qwen3.8-27B, so the obvious question
is whether Qwen3.6/3.7/3.8 have a 4B-class member. **They do not.**

```
curl -s -G 'https://huggingface.co/api/models' --data 'author=Qwen' \
     --data 'limit=60' --data 'sort=lastModified' --data 'direction=-1'
curl -s -G 'https://huggingface.co/api/models' --data-urlencode 'search=Qwen3.8-4B' --data 'limit=15'
curl -s -G 'https://huggingface.co/api/models' --data-urlencode 'search=Qwen3.6-4B' --data 'limit=15'
curl -s -G 'https://huggingface.co/api/models' --data-urlencode 'search=Qwen3.7-4B' --data 'limit=15'
```

The `author=Qwen` listing, newest first, is (release members only, SAE / ASR /
embedding / reranker rows dropped):

```
2026-09-02  Qwen/Qwen-Drive-1.0-4B
2026-08-31  Qwen/Qwen3.8-Flash-Next-FP8
2026-08-27  Qwen/Qwen3.8-Flash-Next
2026-08-14  Qwen/Qwen3.8-27B            Qwen/Qwen3.8-27B-FP8
2026-08-12  Qwen/Qwen3.8-2.4T-A95B      Qwen/Qwen3.8-2.4T-A95B-FP8
2026-06-25  Qwen/Qwen-AgentWorld-35B-A3B
2026-04-24  Qwen/Qwen3.6-27B  Qwen/Qwen3.6-27B-FP8  Qwen/Qwen3.6-35B-A3B  Qwen/Qwen3.6-35B-A3B-FP8
2026-04-24  Qwen/Qwen3.5-{27B,35B-A3B,122B-A10B,397B-A17B} (+FP8 / GPTQ-Int4)
2026-04-23  Qwen/Qwen3.5-{0.8B,2B,4B,9B,35B-A3B}-Base
2026-03-02  Qwen/Qwen3.5-0.8B  Qwen/Qwen3.5-2B
```

`Qwen3.6` starts at 27B. `Qwen3.8` starts at 27B (the only smaller thing is
`Qwen3.8-Flash-Next`, a routed MoE, not a 4B dense). The `Qwen3.8-4B` and
`Qwen3.8-2B` search hits are **community distills**
(`empero-ai/Qwen3.8-4B-Distill`, `Ma7ee7/Qwen3.8_4B_Distilled_GGUF`), not
first-party releases, and `Qwen3.7-*` returns **zero** results — that version
number does not exist. `Qwen3.5-4B` is therefore still the current 4B-class
release in this family, and it is what the brief names.

The one live alternative worth naming: **`Qwen/Qwen3.5-2B`**, same architecture,
released the same day. It was not chosen because Tier B has ~50 GiB to play
with and nothing about Part A's memory result forces the smaller model. If
Tier B's quality on the JSON verdict turns out to be the problem rather than
its latency, 2B is the wrong direction and `Qwen3.5-9B` is the right one.

### 1.2 The architecture, from the base `config.json`

```
curl -sL https://huggingface.co/Qwen/Qwen3.5-4B/resolve/main/config.json
```

```
architectures        : ["Qwen3_5ForConditionalGeneration"]     # multimodal
model_type           : qwen3_5   /  text_config.model_type: qwen3_5_text
num_hidden_layers    : 32        full_attention_interval: 4   (24 linear + 8 full)
hidden_size          : 2560      intermediate_size: 9216
head_dim             : 256       num_attention_heads: 16, num_key_value_heads: 4
linear_num_key_heads : 16        linear_num_value_heads: 32, linear_*_head_dim 128
max_position_embeddings : 262144
mtp_num_hidden_layers   : 1      <-- native MTP draft head, one layer
tie_word_embeddings     : true   vocab_size: 248320
vision_config        : present (depth 24, hidden 1024, out_hidden_size 2560,
                       patch_size 16, spatial_merge_size 2)
rope_parameters      : mrope_interleaved true, mrope_section [11,11,10]
transformers_version : 4.57.0.dev0
```

This is a scaled-down copy of Tier A's config (Tier A: 64 layers, hidden 5120,
vision depth 27, same `full_attention_interval: 4`, same `mtp_num_hidden_layers: 1`,
same 262,144 context). Three consequences carry over from task 01 unchanged:

- **Vision is native.** No separate VLM, and `--limit-mm-per-prompt` is the only
  vision flag needed (Part B step 4).
- **24 of 32 layers are linear (Gated-DeltaNet) attention**, so vLLM will again
  raise the attention block size to match the mamba page size, and prefix
  caching will again operate at ~1600-token granularity rather than 16. Part B
  step 2 asks specifically about this: **the ambient appraiser's ~4k prompt is
  the only Tier B stream large enough for prefix caching to touch**; the 500-token
  scene text and the 300-token floor prompt will cache nothing. Predicted here,
  measured in `ladder.md`.
- **There is an MTP head** (`mtp.*`, 15 tensors, present in the index — see 1.4),
  so `--speculative-config '{"method":"mtp",...}'` is available. **Part B's
  ladder does not include it** and it is not being added; recorded here as the
  obvious lever if Tier B's decode ever becomes the bottleneck.

### 1.3 Per-checkpoint metadata

Collected with `https://huggingface.co/api/models/<id>?blobs=true` (for `sha`
and per-file `size`) plus `resolve/main/config.json` and
`resolve/main/model.safetensors.index.json`. Script: `meta.py`, reproduced in
section 6.

| Repo id | Revision (sha) | Weights | Total | quant_method | Scheme | dl |
|---|---|---|---|---|---|---|
| **`Qwen/Qwen3.5-4B`** | **`851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`** | **9.32 GB** | 9.34 GB | — | **bf16** | 7.28 M |
| `unsloth/Qwen3.5-4B` | `3764fa359b9082ea5a1e4a5e3ac3aaf6e9671636` | 9.32 GB | 9.35 GB | — | bf16 (mirror) | 177 k |
| `RedHatAI/Qwen3.5-4B-FP8-dynamic` | `397b7ba47a99b3221ebfc0cfc5a279118cb733ad` | 8.03 GB | 8.05 GB | `compressed-tensors` 0.14.1 | `float-quantized`, W8 float channel / A8 dynamic | 88 k |
| `RedHatAI/Qwen3.5-4B-quantized.w8a8` | `c30ff438442b337db924cadb5136847bbf3fb95a` | 6.76 GB | 6.78 GB | `compressed-tensors` 0.14.1 | `int-quantized` W8A8 channel | 8.4 k |
| `RedHatAI/Qwen3.5-4B-quantized.w4a16` | `7a613872f394578b0b52b683ff4ac47516b4bcaf` | 5.52 GB | 5.54 GB | `compressed-tensors` 0.14.1 | `pack-quantized` W4A16 group | 15 k |
| `QuantTrio/Qwen3.5-4B-AWQ` | `32c292e3a73afe1138518180b1b6d2868c980ee2` | 6.07 GB | 6.09 GB | `awq` (gemm) | W4, **`ignore` list empty** | 74 k |
| `cyankiwi/Qwen3.5-4B-AWQ-4bit` | `ef85d23bebaba87b3c4672ba11c449c79dbdb23e` | 4.04 GB | 4.06 GB | `compressed-tensors` | `pack-quantized` W4 group | 735 k |
| `AxionML/Qwen3.5-4B-NVFP4` | `4521f321dc8c46d255929203ae6d3062e51d52fa` | 4.19 GB | 4.21 GB | `modelopt` | NVFP4 W4A4 | 17 k |

All eight report `architectures: ["Qwen3_5ForConditionalGeneration"]`,
`vision_config` present, `mtp_num_hidden_layers: 1`, and `gated: False`.

**`Qwen` publishes no FP8 or NVFP4 at this size.** Author-scoped queries:

```
curl -s -G 'https://huggingface.co/api/models' --data 'author=Qwen'     --data-urlencode 'search=4B'
   -> Qwen3.5-4B, Qwen3.5-4B-Base, plus Qwen3-era 4B models (Qwen3-4B-FP8, Qwen3-4B-AWQ) and
      Qwen-Drive-1.0-4B.  No Qwen3.5-4B-FP8, no Qwen3.5-4B-NVFP4, no Qwen3.5-4B-GPTQ.
curl -s -G 'https://huggingface.co/api/models' --data 'author=unsloth' --data-urlencode 'search=Qwen3.5-4B'
   -> Qwen3.5-4B-GGUF, Qwen3.5-4B, Qwen3.5-4B-MTP-GGUF, Qwen3.5-4B-Base.   All GGUF or BF16.
curl -s -G 'https://huggingface.co/api/models' --data 'author=nvidia'  --data-urlencode 'search=Qwen3.5-4B'
   -> (empty)
```

That is the whole reason BF16 was taken: the preferred artefact does not exist.
Note the contrast with Tier A, where `Qwen` *does* ship `Qwen3.8-27B-FP8` and
`unsloth` ships `Qwen3.8-27B-NVFP4` — the small models simply have not been
quantized by their authors.

**Why the FP8 build saves so little.** `RedHatAI/Qwen3.5-4B-FP8-dynamic` is
8.03 GB against BF16's 9.32 GB, a 14 % saving, not the ~50 % FP8 usually gives,
because its `ignore` list has **220 entries, 98 of them vision-tower modules**,
and `tie_word_embeddings: true` with `vocab_size 248320 x hidden 2560` means
1.27 GB of tied embedding that no `config_groups` target covers. At 4B scale the
non-Linear mass dominates. The same arithmetic explains why the two 4-bit
builds land at 4.0–4.2 GB rather than ~2.4 GB.

### 1.4 MTP head and the task-01 `config.json` patch

Not load-bearing for this task — Part B's ladder has no speculative step — but
recorded because task 01 had to answer it and the same question will be asked
if MTP is ever turned on here.

```
curl -sL https://huggingface.co/Qwen/Qwen3.5-4B/resolve/main/model.safetensors.index.json
  -> 738 tensors, 15 of them mtp.*  (mtp.fc.weight, mtp.layers.0.{self_attn.{q,k,v,o}_proj,
     mlp.{gate,up,down}_proj, ...}), metadata.total_size 9.32 GB
```

BF16 has no `quantization_config` at all, so there is nothing to be inconsistent
with: **the patch cannot be needed on this checkpoint.** For the record, the
quantized alternates all exclude the head — `RedHatAI/*` and
`cyankiwi/*` via `re:^mtp.*` / `mtp.fc`, `AxionML` via `mtp.layers.0*` — except
`QuantTrio/Qwen3.5-4B-AWQ`, whose `ignore` list is **empty** (0 entries: no MTP
exclusion and no vision exclusion). That is the shape of the failure task 01
documented on the RRRobot workstation, and it is why `QuantTrio` is last on the
fallback list.

### 1.5 Why BF16 does not cost latency, on this box

`DESIGN-SUMMARY.md` line 218 gives GB10 memory bandwidth as 273 GB/s. The
bandwidth-bound decode ceiling is roughly `bandwidth / weight bytes`:

| Checkpoint | Weights | Decode ceiling, no MTP |
|---|---|---|
| `Qwen/Qwen3.5-4B` bf16 | 9.32 GB | ~29 tok/s |
| `RedHatAI` FP8-dynamic | 8.03 GB | ~34 tok/s |
| `RedHatAI` w4a16 | 5.52 GB | ~49 tok/s |
| `AxionML` NVFP4 | 4.19 GB | ~65 tok/s |
| *(Tier A, for scale)* `unsloth/Qwen3.8-27B-NVFP4` | 23.4 GB | ~11.7 tok/s |

The trap is reading that column as the answer to Part B step 6. It is not.
Task 01's floor probe (`bench/01/runs/final-60m/floor-probe-idle.txt`) shows the
floor classifier emitting **3 or 4 tokens** — it replies with one word,
`RESPOND` / `ACKNOWLEDGE` / `SILENT` (`FLOOR_SYSTEM` in `bench/01/loadgen.py`
says "Reply with exactly one word ... Do not explain"). Tier A's 0.537 s total
splits as **0.402 s to first token and 0.135 s of decode**. Even a model with an
infinite decode rate could only remove 0.135 s. What Tier B has to beat is the
0.402 s, and that is prefill of ~300 tokens plus scheduler and HTTP overhead —
a *compute* term that scales with the 6.7x parameter drop from 27B to 4B, and is
untouched by the quantization format.

So: BF16 is expected to beat Tier A on both numbers by a wide margin, and the
4-bit builds would beat it by a slightly wider one on the smaller half of the
smaller term. Measured answer in `ladder.md` step 6.

### 1.6 Flags named by the model's own sources

**The model card**, `https://huggingface.co/Qwen/Qwen3.5-4B/resolve/main/README.md`
(77,661 bytes, fetched 2026-09-04). Its vLLM block, verbatim:

```
vllm serve Qwen/Qwen3.5-4B --port 8000 --tensor-parallel-size 1 --max-model-len 262144 --reasoning-parser qwen3
vllm serve Qwen/Qwen3.5-4B ... --reasoning-parser qwen3 --enable-auto-tool-choice --tool-call-parser qwen3_coder
vllm serve Qwen/Qwen3.5-4B ... --reasoning-parser qwen3 --speculative-config '{"method":"qwen3_next_mtp","num_speculative_tokens":2}'
vllm serve Qwen/Qwen3.5-4B ... --reasoning-parser qwen3 --language-model-only
```

This settles Part B step 7's "the parser the model card names": **`qwen3_coder`**,
stated by the authors, with `--enable-auto-tool-choice`. It also settles the
reasoning parser: **`qwen3`** appears on every one of the four lines, and the
card's SGLang block repeats it. Task 01 needed `--reasoning-parser qwen3` for
Tier A because the chat template opens every assistant turn with `<think>`; the
same is true here —

```
curl -sL https://huggingface.co/Qwen/Qwen3.5-4B/resolve/main/chat_template.jinja \
  | grep -oE '<tool_call>|</tool_call>|<think>|</think>|<function=|<parameter=' | sort | uniq -c
      5 <function=      3 <parameter=      4 <think>      5 </think>
      5 <tool_call>     3 </tool_call>
```

`<function=` / `<parameter=` is the XML call shape that `Qwen3EngineToolParser`
handles, which is what both `qwen3_coder` and `qwen3_xml` resolve to in this
vLLM (section 3). Note `--language-model-only` in the card: that is the flag
that would *disable* vision, and it is deliberately **not** used.

Note also the card's MTP method string is **`qwen3_next_mtp`**, not the plain
`mtp` Tier A uses. If MTP is ever enabled on Tier B, try the card's string
first.

**The vLLM recipe**, `curl -sL 'https://recipes.vllm.ai/Qwen/Qwen3.5-4B'`
(page "Updated 2026-04-22", 1,647,558 bytes of HTML):

- "Qwen3.5-4B is the compact dense entry in the Qwen3.5 family — same gated
  delta networks architecture, vision encoder, 262K context, and MTP decoding as
  the larger siblings, sized for 16 GB consumer GPUs."
- Prerequisite: **vLLM >= 0.17.0**. This box has 0.28.0.
- Launch: `vllm serve Qwen/Qwen3.5-4B --max-model-len 262144 --reasoning-parser qwen3`
- MTP: `--speculative-config '{"method": "mtp", "num_speculative_tokens": 1}'`
- Troubleshooting, quoted because it is a plausible failure mode here:
  "**CUDA graph / Mamba cache size error: reduce `--max-cudagraph-capture-size`.**"
- "Disable reasoning: add `--default-chat-template-kwargs '{"enable_thinking": false}'`."
  Task 01 disabled thinking **per request** instead (`chat_template_kwargs` in
  `loadgen.py`), and Part B keeps that so Tier A and Tier B are driven
  identically. Recorded as the server-side alternative.
- The validated hardware is "single 16 GB GPU (RTX 4080 / L4 / A10 / T4-24GB) or
  one Xeon 6 NUMA node or one Intel Arc Pro B60/B70". **No GB10 row and no
  aarch64 row** — the same gap task 01 had for Tier A, where the nearest
  published validation was 2x RTX 5090 on sm_120. Treat everything above as
  unverified on this part until `ladder.md` says otherwise.

### 1.7 What is deliberately not carried over from Tier A

Tier A's step ladder has seven flags; Part B's has a different set and the
differences are intentional:

| Tier A flag | On Tier B? | Why |
|---|---|---|
| `--max-model-len 65536` | **no**, 16384 | the brief fixes 16384; Tier B's largest stream is the ~4k ambient prompt |
| `--speculative-config` MTP | **no** | not in Part B's ladder. The head exists (1.4); it is the first lever if decode ever binds |
| `--kv-cache-dtype fp8` | **no** | not in Part B's ladder, and Tier B has KV to spare at 16k x 8 |
| `--enable-prefix-caching` | yes, step 2 | |
| `--scheduling-policy priority` | yes, step 3 | load-only here; Part D measures it |
| `--enable-auto-tool-choice --tool-call-parser qwen3_coder` | yes, step 7 | named by the model card (1.6) |
| `--limit-mm-per-prompt '{"image":4}'` | yes, step 4 | brief's number, same as Tier A's step 7 |
| `--reasoning-parser qwen3` | yes, base | named by the model card (1.6) |
| `--enable-prompt-tokens-details` | yes, base | same reason as task 01: without it `usage.prompt_tokens_details.cached_tokens` is `null`, and step 2 needs it |
| `VLLM_USE_DEEP_GEMM=0` | **no** | task 01 proved it unnecessary for `qwen3_5_text` on this box |

---

## 2. Runtime

**No new venv.** The brief's precondition allows a second venv only if Tier B's
model needs a different `transformers` or `vllm`. It does not: the architecture
class is the one Tier A already runs, in the same `vllm` 0.28.0 /
`transformers` 5.16.1 that is installed. `/home/ryan/venvs/vllm` is reused, and
`bench/02/vllm-b/serve.sh` defaults `VENV` to it.

The two environment traps task 01 recorded both still apply and are both handled
in `serve.sh`:

1. **`PATH` must include `$VENV/bin`** so FlashInfer's JIT can find `ninja`
   (task 01 failure 3). Carried over verbatim even though a BF16 model should
   not build the NVFP4 CUTLASS GEMM — the cost of keeping it is zero.
2. **`--gpu-memory-utilization` is a fraction of the 121.63 GiB total, not of
   what is free.** vLLM checks `free >= fraction x total` at startup, so with
   Tier A holding ~60.8 GiB the usable ceiling for Tier B is roughly
   `(121.63 - 60.8 - host) / 121.63`, about 0.40. Starting at **0.15**
   (18.24 GiB) as the brief instructs.

`RUNTIME=docker` is **not** carried into `bench/02/vllm-b/serve.sh`. Task 01's
copy is untested documentation, Part G of this brief owns the container
question, and a second untested docker path would be two lies instead of one.

---

## 3. vLLM 0.28.0 support, read from the installed venv

This is the one section that is a measurement on this box. Everything below is
`grep`/`python` against `/home/ryan/venvs/vllm/lib/python3.12/site-packages/vllm`,
2026-09-04 ~16:48 UTC.

```
$ /home/ryan/venvs/vllm/bin/python -c "import vllm,transformers,torch;print(vllm.__version__,transformers.__version__,torch.__version__)"
0.28.0 5.16.1 2.13.0+cu130
```

**The architecture is registered, and registered as multimodal.**

```
$ grep -n "Qwen3_5" vllm/model_executor/models/registry.py
203:    "Qwen3_5ForCausalLM": ("qwen3_5", "Qwen3_5ForCausalLM"),
204:    "Qwen3_5MoeForCausalLM": ("qwen3_5", "Qwen3_5MoeForCausalLM"),
592:    "Qwen3_5ForConditionalGeneration": ("qwen3_5", "Qwen3_5ForConditionalGeneration"),
593:    "Qwen3_5MoeForConditionalGeneration": ("qwen3_5", "Qwen3_5MoeForConditionalGeneration"),
682:    "Qwen3_5MTP": ("qwen3_5_mtp", "Qwen3_5MTP"),

$ grep -n "^_TEXT_GENERATION_MODELS\|^_EMBEDDING_MODELS\|^_MULTIMODAL_MODELS\|^_SPECULATIVE_DECODING_MODELS" \
      vllm/model_executor/models/registry.py
72:_TEXT_GENERATION_MODELS = {
221:_EMBEDDING_MODELS = {
347:_MULTIMODAL_MODELS = {
618:_SPECULATIVE_DECODING_MODELS = {
```

Line 592 falls inside `_MULTIMODAL_MODELS` (347–617), so vLLM will build the
vision tower and accept `image_url` content — the requirement behind Part B
step 4. Line 682 is inside `_SPECULATIVE_DECODING_MODELS`, i.e. the MTP head has
an implementation if it is ever wanted.

**Both parsers the model card names exist.** They are registered by a lazy name
-> (module, class) table rather than a decorator, so importing the module alone
leaves `ToolParserManager.tool_parsers` empty; read the table instead:

```
$ grep -rn "qwen3_coder\|qwen3_xml" vllm --include=*.py
vllm/tool_parsers/__init__.py:173:    "qwen3_coder": (
vllm/tool_parsers/__init__.py:177:    "qwen3_xml": (

$ sed -n '173,180p' vllm/tool_parsers/__init__.py
    "qwen3_coder": (
        "qwen3_engine_tool_parser",
        "Qwen3EngineToolParser",
    ),
    "qwen3_xml": (
        "qwen3_engine_tool_parser",
        "Qwen3EngineToolParser",
    ),

$ grep -n '"qwen3"' vllm/reasoning/__init__.py
15:        name="qwen3",
127:    "qwen3": (
```

`qwen3_coder` and `qwen3_xml` still map to the **same** `Qwen3EngineToolParser`
in 0.28.0, exactly as task 01 recorded for 0.27.1. The model card's choice and
the DGX Spark playbook's choice are therefore the same parser, and step 7 cannot
be sensitive to which name is passed.

---

## 4. HF token

Still absent, as task 01 recorded (`bench/01/vllm/scoping.md` section 4). Not
needed: `Qwen/Qwen3.5-4B` reports `gated: False`, and the 9.34 GB download ran
anonymously in 71 s (`bench/02/logs/hf-download-tier-b.log`) with only the
routine `Warning: You are sending unauthenticated requests to the HF Hub`.

---

## 5. Box facts this note depends on

From Part A, this task, 2026-09-04:

```
$ free -h                     # Tier A up at --gpu-memory-utilization 0.50, idle, post-warmup, 16:50:42Z
               total        used        free      shared  buff/cache   available
Mem:           121Gi        70Gi        16Gi       636Mi        35Gi        50Gi
Swap:           15Gi       1.2Gi        14Gi

vLLM's own accounting for Tier A at 0.50 (bench/02/logs/vllm-a-gmu050.log):
  Model loading took 22.13 GiB memory and 171.767595 seconds
  Available KV cache memory: 32.69 GiB
  GPU KV cache size: 737,280 tokens, Maximum concurrency for 65,536 tokens per request: 11.25x
  Free memory on device (111.93/121.63 GiB) on startup. Desired GPU memory utilization is
  (0.5, 60.81 GiB). Actual usage is 25.63 GiB for consumed memory (weights + non-torch),
  2.5 GiB for peak activation, and 0.45 GiB for CUDAGraph memory.
```

`nvidia-smi` still reports `[N/A]` for every memory field on GB10 (unified
memory), so `free -h`, `/proc/meminfo` and vLLM's own lines remain the only
memory numbers, exactly as in task 01.

**50 GiB available is the budget Tier B is scoped against.** 9.32 GB of weights
is 19 % of it.

---

## 6. Reproducing this note

```
# the candidate table (section 1.3)
python3 meta.py Qwen/Qwen3.5-4B unsloth/Qwen3.5-4B RedHatAI/Qwen3.5-4B-FP8-dynamic \
                AxionML/Qwen3.5-4B-NVFP4 RedHatAI/Qwen3.5-4B-quantized.w4a16 \
                RedHatAI/Qwen3.5-4B-quantized.w8a8 cyankiwi/Qwen3.5-4B-AWQ-4bit \
                QuantTrio/Qwen3.5-4B-AWQ
```

`meta.py` is 25 lines of stdlib: for each repo id it reads
`https://huggingface.co/api/models/<id>?blobs=true` and sums `siblings[].size`
for weights and total, then reads `resolve/main/config.json` and prints
`architectures`, `model_type`, `text_config.{num_hidden_layers,hidden_size,
mtp_num_hidden_layers}`, whether `vision_config` exists, and — if there is a
`quantization_config` — its `quant_method`, `format`, `version`, the length of
`ignore`, the MTP- and vision-matching entries in it, each `config_groups`
weight/activation bit width, and `kv_cache_scheme`. It was written to the
scratchpad and not committed; the eight-row table in 1.3 is its output.

The download that followed:

```
$ /home/ryan/venvs/vllm/bin/hf download Qwen/Qwen3.5-4B \
      --revision 851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a
16:49:03Z -> 16:50:14Z  (71 s)
path=/home/ryan/.cache/huggingface/hub/models--Qwen--Qwen3.5-4B/snapshots/851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a
$ du -sh /home/ryan/.cache/huggingface/hub/models--Qwen--Qwen3.5-4B
8.8G
```

---

## 7. Open questions for `ladder.md`

1. What `--gpu-memory-utilization` actually works for a second engine on a
   unified-memory box where the fraction is of the *total*, not of the free?
   Starting at 0.15 per the brief.
2. Does the BF16 path pick a sensible attention backend on sm_121, and does the
   log show `arch=sm121` as Tier A's did? BF16 needs no NVFP4 CUTLASS GEMM, so
   the FlashInfer JIT step may not happen at all — which would make Tier B's
   cold start much shorter than Tier A's 354 s first load.
3. What attention block size does vLLM choose here? Tier A got 1568 (no MTP) /
   1600 (with MTP) because of the mamba page size. Tier B is a narrower model,
   so the number will differ, and it decides whether the ~4k ambient prompt
   caches 1 block or 2.
4. Does the JSON verdict come back parseable without `response_format` or guided
   decoding at 4B? Tier A managed it on the prompt alone. A 4B model is where
   that stops being free.
5. Does starting both engines at once work, or does the second fail on free
   memory (the RRRobot "sequential engine start" rule, which `CLAUDE.md` says to
   treat as a hypothesis here)?
6. Does Tier B beat Tier A's 0.402 s TTFT / 0.537 s total on the floor
   classifier, and by how much? Section 1.5 predicts yes and predicts that the
   gain is in TTFT, not decode.
