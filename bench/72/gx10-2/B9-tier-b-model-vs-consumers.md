# B.9 — Tier B's model against its consumers (gx10-2, read only)

2026-09-24, asked by the planning session. No window, nothing changed or
restarted. Sources: the unit, `deploy/models.md`, `docs/results/02-tier-b-and-
floor-deadline.md`, `docs/rules/brain-core.md`, the HF cache on this box, and
B.8's measurements.

## What Tier B serves

| | |
|---|---|
| repo | **`Qwen/Qwen3.5-4B`**, revision `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` |
| quantisation | **none — BF16** (`config.json` has no `quantization_config`) |
| weights on disk | **8.8 GB** |
| serving | vLLM 0.28.0, `--gpu-memory-utilization 0.20`, `--max-model-len 16384`, `--max-num-seqs 8`, `--enable-prefix-caching` |
| measured (B.8) | prefill 3,674 tok/s, **decode 20.4 tok/s**, 97.3 % of a gist request is decode |

## Why BF16 was chosen, and why that reasoning no longer covers the gist

`results 02:167-190` chose BF16 because **the preferred artefact does not
exist**: for `Qwen3.5-4B` neither Qwen nor `unsloth` nor `nvidia` publishes an
FP8 or NVFP4 checkpoint. The brief's own fallback — "BF16 is acceptable at this
size (about 8 GB)" — was taken.

It also argued quantisation *would not matter much*, and was right **for the
workload it was judging**:

> "Tier B's binding test is the floor classifier, which emits **3–4 tokens**
> … Prefill of a ~300-token prompt is compute-bound and scales with parameter
> count, not with bytes per parameter. … TTFT fell 0.242 s and decode fell
> 0.001 s."

**That reasoning does not transfer to the gist, and this is the finding.** The
floor classifier emits 3–4 tokens and is prefill-bound. The gist emits **73**
and is **97 % decode** (B.8). Decode at batch 1 is bound by reading the weights
once per token, so for the gist — and *only* for the gist — bytes per parameter
is exactly what matters. The 2026-09-06 decision was correct on its evidence and
is being applied to a workload that did not exist then.

## What is actually on disk here

```
156G  deepseek-ai/DeepSeek-V4-Flash-0731
 99G  local-inference-lab/Qwen3.8-Flash-Next-NVFP4
 22G  unsloth/Qwen3.8-27B-NVFP4
8.8G  Qwen/Qwen3.5-4B            <- Tier B
4.3G  Qwen/Qwen3-TTS-12Hz-1.7B-Base
651M  Qwen/Qwen3-TTS-Tokenizer-12Hz
383M  BAAI/bge-small-en-v1.5
```

**There is no smaller or more heavily quantised LLM on this box.** Every other
checkpoint is larger. The question as posed — "what would a smaller checkpoint
already on disk decode at" — has no candidate: any swap needs a download first.

The two alternates `results 02:184-188` recorded so the choice stays reversible,
neither on disk:

| candidate | size | note from results 02 |
|---|---|---|
| `RedHatAI/Qwen3.5-4B-FP8-dynamic` @ `397b7ba47a…` | **8.03 GB** | "only 14 % smaller, because its `ignore` list holds 98 vision-tower modules and the tied 248,320 × 2,560 embedding stays BF16" |
| `AxionML/Qwen3.5-4B-NVFP4` @ `4521f321dc…` | **4.19 GB** | "a low-traffic repo whose `ignore` list has a single vision entry" |

## What each would buy, as an estimate with its assumption stated

**Assumption:** batch-1 decode is weight-bandwidth-bound, so decode rate scales
inversely with weight bytes. B.8 established the bound for this engine (8.8 GB
× 20.4 tok/s ≈ 180 GB/s); the *scaling* is an inference from it, **not a
measurement**, and no bench on this box has measured a 4B NVFP4 decode rate.

| option | weights | est. decode | est. gist e2e | off the 3.9 s |
|---|---|---|---|---|
| today, BF16 | 8.8 GB | 20.4 tok/s | 3.66 s | — |
| FP8-dynamic | 8.03 GB | ~22.4 | ~3.35 s | **~0.3 s (8 %)** |
| NVFP4 | 4.19 GB | ~42.8 | ~1.79 s | **~1.9 s (51 %)** |

FP8's poor return is not an accident — the tied 248,320 × 2,560 embedding stays
BF16, so most of the bytes do not shrink.

## The consumers, and what they need

The gist is **86 of 89 Tier B requests an hour**; `mind.preoccupation` and
`mind.intent` are the other three. So a change made for the gist is a change
made to ~97 % of Tier B's traffic, and a quality regression lands on the mind
consumers as collateral rather than as the intended trade.

`docs/rules/brain-core.md:636` gives `mind.intent`'s measured profile — **b/1,
p50 ~2.2 s, 44–72 a session**, straddling a third of replies. I did not find a
stated *quality* bar for either mind consumer or for the gist in the rules or
contracts; what is written down is latency and priority. **So the quality side
of this trade is not specified anywhere I can read, and that is itself the
blocker** — no one can say whether NVFP4 is acceptable because no one has
written what "acceptable" is for these calls.

## Options, as a plan for Ryan — not a change

**1. Keep.** Costs nothing. The gist stays ~3.9 s, which B.8 showed is 97 %
decode and not fixable by any Tier B *setting*. Reasonable if the gist's latency
is not hurting anything — and results 86 now shows Tier B overlapping a live
synthesis for 0.15 min in 4.48 h, so the case that it hurts is currently thin.

**2. Swap Tier B's checkpoint to FP8-dynamic.** ~0.3 s off a 3.9 s call for a
download, a restart of the robot's reasoning tier, and a re-validation of three
consumers. **Poor return; I would not.**

**3. Swap Tier B's checkpoint to NVFP4.** The only option with a large number
(~1.9 s). Against it: a low-traffic third-party repo, no first-party NVFP4 at
this size, no measured decode rate for it on this box, and it changes the model
under `mind.intent` and `mind.preoccupation` to buy something only the gist
needs.

**4. Route the gist to a second, smaller engine.** Same speed-up as 3 for the
gist while `mind.*` keeps BF16 — **it isolates the quality risk to the consumer
that wants the speed**, which is the honest reason to prefer it over 3. Costs a
second vLLM process on a device already holding Tier B 21.4 GB, the live TTS
6.0 GB and STT 1.3 GB, plus its own KV and CUDA context. Note B.8 showed
queueing is *not* a problem (58 µs mean, zero capacity waits), so a second
engine buys nothing through parallelism — only through a smaller model's decode
rate.

**And the lever that needs no model change at all:** B.8's finding that output
tokens are 97 % of the time. Halving the gist's answer saves ~1.78 s — the same
order as NVFP4 — with no download, no restart, and no quality risk to `mind.*`.
That is gx10-1's prompt and Ryan's quality call, and on this evidence it should
be tried before any checkpoint is moved.

## What would have to be measured before any of 2–4

A decode rate for the candidate checkpoint on this box, and a quality bar for
the gist and the two mind consumers that someone is willing to write down. The
table above is arithmetic from one measured point, not a bench.
