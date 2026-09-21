# Task 58 A.1 — what the hub says about SERVING this checkpoint

`local-inference-lab/Qwen3.8-Flash-Next-NVFP4` @`7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd`,
read from the HF API on 2026-09-21. Model card copied verbatim beside this file
as `A1-model-card-README.md` (5,068 B).

## The model card says almost nothing about serving — stated plainly

There is **no vLLM version, no fork, no image, no launch command, no flag list,
no KV dtype and no MTP setting anywhere in the card.** Its only runtime guidance
is one generic paragraph and one hardware sentence.

**`README.md`, section `### Requirements`, verbatim:**

> Use a runtime that supports Qwen3.8-Flash-Next and this mixed NVFP4/MXFP8
> ModelOpt layout, including NVFP4 PLE tables. The disk size is not a runtime
> memory estimate: KV cache and runtime buffers require additional memory.
> The tokenizer, chat template and vision assets are preserved from the
> mixed-precision base checkpoint.

**`README.md`, section `## Model Description`, verbatim — the only hardware claim:**

> The checkpoint occupies approximately 98 GiB on disk and is particularly
> suited to run on a single RTX 6000 (with PLE offload), or a DGX Spark (with
> or without PLE offload).

That "with or without PLE offload" is the card's entire statement on PLE
handling for our hardware.

## THE RUNTIME DETAIL IS IN A DISCUSSION, NOT THE CARD

**Discussion #4, "Expand evaluation table with NVIDIA references and independent
results"**, opened by `siertum` 2026-09-20, open, 2 comments. Second comment,
section `### Methodology notes`, **verbatim**:

> - The independent run used checkpoint revision
>   `7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd` with MiaAI-Lab runtime commit
>   `e74e7af934c19799eca5a2c0dc9f97bc6decd784` and vLLM
>   `0.1.dev20073+g8e685d198` on one ASUS Ascent GX10.
> - Serving used the native 262,144-token context, FP8 KV cache, BF16 recurrent
>   state, MTP3, and `MAX_NUM_SEQS=8`.

and its closing line:

> The complete runtime/evaluation report is linked from the
> independent-results row:
> https://github.com/MiaAI-Lab/Qwen3.8-Flash-Next-Single-DGX-Spark/pull/61

**That PR is public and open** (`docs: add independent QAD quality evaluation on
one GB10`, 3 files changed). Its body, verbatim:

> This documents an independent quality evaluation of
> `local-inference-lab/Qwen3.8-Flash-Next-NVFP4` revision
> `7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd`, **served successfully on one ASUS
> Ascent GX10 with this repository's runtime.**

## Why this matters more than a model card usually would

**It is the same revision we are fetching**, and **the vLLM build named is the
one we already run**: `0.1.dev20073+g8e685d198` appears in our own results 28
(the `vllm/vllm-openai:qwen38-flash-next` image, 30.6 GB, index
`sha256:fc120ece…05bf8`) and results 32. **An ASUS Ascent GX10 is a GB10 box of
the same class as ours.** So the one public account of this checkpoint running
is on our hardware class, our vLLM build, and the exact revision on our disk —
which is a far better starting point than the recipe's nvfp4 profile, whose
published numbers are RTX numbers (results 55 Part F).

**Its settings differ from the recipe's Spark defaults on three axes:**

| | recipe (Spark) | the independent GX10 run |
|---|---|---|
| MTP draft tokens | **2** | **MTP3** |
| `MAX_NUM_SEQS` | **16** | **8** |
| KV cache dtype | `fp8` | **FP8 KV cache** (agrees) |
| context | 262,144 | 262,144 (agrees) |
| recurrent state | not stated | **BF16** |
| runtime | the recipe's image | **MiaAI-Lab runtime** @`e74e7af9` |

**It does not use the recipe at all.** It uses a different runtime
(`MiaAI-Lab/Qwen3.8-Flash-Next-Single-DGX-Spark`) on the same vLLM version. So
"confirmed running on a DGX Spark by others" is true, and it is **not** a
confirmation that the *recipe's* image and flags will run it.

## What is still unknown

The discussion gives settings, not a command. **No `docker run`, no argv, no
image tag, no PLE flag values** — whether that run used PLE offload, and how, is
not stated anywhere I can read. The MiaAI-Lab repository is public and would
answer it; reading it is a separate task and is not done here.
