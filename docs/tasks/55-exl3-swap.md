# Task 55: swap the voice engine to the sm12x-exl3 recipe's EXL3 K4.25 profile for Ryan to test

**Boxes:** gx10-2 (Part A, the fetches) and gx10-1 (Parts B and C, the
swap and its verification). **Depends on:** task 54 Part D done (the
onset publish and its reads). **Results:**
`docs/results/55-exl3-swap.md`, raw under `bench/55/<box>/`. Written
2026-09-20 21:12Z on Ryan's words: "I'd like an analysis on if we could use this
recipe https://github.com/tpurtell/sm12x-exl3-qwen3.8-flash-next/"
and "if yes, after 54 I'd like a swap done for me to test. That is the
full docket for today, after that stand down."

## What the recipe is (read by the planning session 2026-09-20 21:12Z)

A vLLM serving recipe for Qwen 3.8 Flash-Next on RTX PRO 6000 and DGX
Spark GB10, Apache-2.0, three profiles: `exl3`
(`wrldsuksgo2mars/Qwen3.8-Flash-Next-EXL3-K4.25-v1` @73a050c27b8c488c65acd6d1c74e45ff02be5fab,
BF16 PLE table, the default), `exl3-ple8` (…-PLE-FP8-v1
@888306bd), `nvfp4` (`nvidia/Qwen3.8-Flash-Next-NVFP4` @2061e0b0).
[Correction 2026-09-20 21:31Z: the "about 95 / 48 / 48 GiB" this brief first
carried were the README's PLE TABLE sizes ("95/48 GiB are table sizes,
not whole-server memory", README:111), not download sizes; the
repositories are exl3 167.20 GiB (37 files, 22 shards), exl3-ple8
119.52 GiB, nvfp4 123.62 GiB, read from the HF API per revision by
gx10-2, and 167.20 − 119.52 = 47.68 GiB is the README's own "save
about 47.7 GiB" for ple8. The same class of fault as "admission": a
figure right about what it measured, wrong about what it was taken to
mean. Disk arithmetic in Parts A and B follows the corrected sizes.] Its Dockerfile builds FROM
`vllm/vllm-openai@sha256:fc120ece0a388cc0aa1caad4a9f1cd92113484ab7ec2fd0efadd62585be05bf8`,
our own base (results 50 Part H), with an EXL3 layer from
`ghcr.io/tpurtell/glm-5.3-flash-exl3-4bpw-2x-rtx`, the B12x kernel
from `tpurtell/sparkinfer-glmrt` @c76a40ee, eight patches (PLE mmap
backport of vLLM PR #54129 at 50a061f7, MTP mapping, FP8 PLE storage,
structured output, termination and reasoning-end guards). The Spark
release image is
`ghcr.io/tpurtell/spark-exl3-qwen3.8-flash-next@sha256:67f7b104711451878e5af188195c7ac675e79246aab65ff36bb9919bcdffeb33`
(CUTE_DSL_ARCH sm_121a); Spark defaults MTP_TOKENS 2, B12X_VOCAB 1,
GPU_MEMORY_UTILIZATION 0.7, PLE_MMAP 1, MAX_MODEL_LEN 262144, 16
scheduler slots. Its README's Spark figures (exl3, thinking off): C1
decode 27.13 tok/s, C16 101.00, prefill 1,719 tok/s at 2,048 tokens
with TTFT 1.191 s, draft acceptance 52 to 64 percent, vision checks
passing at 1, 4 and 16 images, structured output passing, and an
"orchid repetition" exact-100-word check at 3 of 5. Its env names
(HF_CACHE, MAX_MODEL_LEN, GPU_MEMORY_UTILIZATION, MTP_TOKENS,
PLE_MMAP_*, QUANT) resemble our serve.sh's; gx10-1's comparison
(bench/54/gx10-1/upstream-compare/FINDINGS.md, 2026-09-20 21:18Z) found NO
connection beyond the shared base digest: our clone
(blazux/qwen3.8-Flash-DGX) credits "MiaAI-Lab's recipe (independent
reimplementation)", cites no vLLM PR for its PLE mmap (motivated as
"what llama.cpp does with GGUF mmap"), has no B12x (results 41: not
installed) and stock structured output; our -fp8hybrid converts only
dense side layers (no PLE, expert or vision tensor) and our PLE is
already FP8 in the checkpoint at 47.68 GiB; --max-num-seqs 8 is
serve.sh's own default, so the recipe's 16 is the outlier. What is NOT
in this brief: any of its numbers as ours; they are the recipe's own
until measured here.

## Part A (gx10-2): the fetches, off the engine's box

A.1 Free space on the NVMe. A.2 `docker pull` of the Spark release
image by digest; if it needs registry authentication it fails cleanly
and the failure is the finding (Ryan's item; no credentials tried);
its id, size and RepoDigests. A.3 The exl3 checkpoint (167.20 GiB) downloaded at its
pinned revision into a directory that can be served over the link, as
a detached container, the step line written after the first bytes
land, the byte count polled from the file system, sha256 of every
file into a manifest. A.4 The recipe cloned read-only under ~/Repos
and the exact Spark argv `start.sh` would assemble quoted line by line
(model path, max-model-len, max-num-seqs, max-num-batched-tokens, MTP,
B12x, PLE mmap settings, port, bind, served-model-name, the parsers).
A.5 When gx10-1 opens the swap window: serve the checkpoint and, if
pulled, `docker save` of the image, link address only, manifest
committed, closed on hash confirmation.

## Part B (gx10-1): the swap, as one announced outage

After task 54 Part D's reads are in and on the planning session's go.
B.1 Disk: 167 GiB plus the image tar and its loaded layers against the free space, stated (gx10-1 reads 276 GiB free). B.2
The sequence, every step line after the thing exists: stop the engine
container (the outage begins; SEV drops are counted); receive the
checkpoint and the image over the link (the bulk write on this NVMe
happens only while the engine is down, CLAUDE.md); verify every hash;
`docker load`; the recreate on the recipe's Spark argv from A.4 with
exactly two changes, our loopback publish `-p 127.0.0.1:18300:8000`
and the served-model-name the brain expects (`qwen3.8-flash-next`), MTP
2 as shipped, dry-run argv printed and diffed against A.4 before the
run; [added 2026-09-20 21:18Z: the first boot runs with `--restart no`, not
`unless-stopped`, and is watched for a restart loop, because our own
MTP=2 arm did not boot at these settings (4.05 GiB of KV needed and
unavailable with the drafter resident) and then looped silently for
twelve minutes under `unless-stopped` (results 28:1919-1930); a boot
that fails by looping looks identical to a boot that is slow, so the
watch is the container's RestartCount and the engine's own start line
against a stated ceiling (twenty minutes), and on a loop the fallback
is MTP off for a second boot, said as such, before the way back]; the engine's own start line; `/v1/models` 200; the brain's first
warm; SEV's next pixel describe succeeding; the run field read for an
orphan; the bind from the wire. B.3 The way back as one command kept
beside it: the current image `qwen38-flash-dgx:video-embeds-2` and the
RadixArk snapshot stay on disk, and `deploy/qwen38-flash-recreate.sh`
restores them; stated and dry-run before the swap. B.4 What the swap
changes for the robot, listed from the argv diff: the video_embeds
grammar (parked, absent), --enable-log-requests (absent unless
re-added), max-model-len, max-num-seqs, MTP on, the n-gram/PLE
settings; the brain's `BRAIN_TIER_A_URL` unchanged.

## Part C (gx10-1): the read for Ryan

C.1 The first ten minutes: memory (the engine's GPU allocation, RSS,
buff/cache, MemAvailable), the loader's lines, any warning chased. C.2
On Ryan's turns: the results 46 chain per turn against the last hour
on the old engine (eos→first heard, TTFT, tokens per second in decode,
n, p50, p95), grouped by session; MTP's acceptance from the engine's
own counters. C.3 Ryan's judgement, asked once in his words: does it
answer well, and does it feel faster or slower. No recommendation.

C.4 (added 2026-09-20 23:34Z on Ryan's words "We previously disabled MTP for TTFT
latency, so that should be a test as well"): the MTP arm. With MTP 2 as
shipped, a bench session direct to the engine (never the robot's
session) runs results 49's probe shape for TTFT and one fixed
long-answer prompt for decode tokens per second, n=6 each, cold and
warm prefix stated, MTP acceptance from the engine's own counters;
then a recreate with MTP_TOKENS=0 and nothing else changed (the fifth
named deviation, the argv diffed to that one line, `--restart no` and
the watch again), and the same arms repeated; then Ryan's turns read on
whichever engine is up when he speaks, the two engines' rows kept
apart by the argv in force at each turn's stamp. The record answers
what MTP costs TTFT and buys in decode on this recipe.

Also recorded: the first boot at the recipe's 262,144 context failed
(KV 2.99 GiB available against 4.19 needed) and the second runs at
131,072, the value our own engine has run at (the fourth named
deviation); options 0.8 utilisation and MTP off were not tried as
fixes.

## Part E (gx10-1, added 2026-09-21 04:26Z on Ryan's words "Let's try 1 then 2"): close the withheld block

E.1 The mechanism from the image's own code by the throwaway pattern
(single file, /dev/shm, never the live container): the mamba
manager's longest-cache-hit and any drop of the last matched block
for align mode; the speculative-decoding trim of computed tokens in
the KV manager or scheduler; lines quoted. E.2 If the trim is
conditional on speculative decoding: boot 8 = boot 7 with
MTP_TOKENS=0, one variable, the detached policy job, the brain's pin
unchanged, and the read is the warm's uncached against 16,000
(falling to the partial tail alone says the drafter was the cause),
with the KV line and decode tok/s beside it as C.4's cost. E.3 If
unconditional: no boot; the patch's shape written into results 55
(file, lines, what the old vendor class did instead, expected effect,
risk) for a morning brief, the build on gx10-2. E.4 Ryan's turns on
whichever engine serves, with cached_tokens, tail and the implied
prefill rate, against the old engine's 514 to 605 ms.

## Part F (gx10-2 then gx10-1, added 2026-09-21 04:26Z): the recipe's nvfp4 profile

F.1 (gx10-2, tonight) nvidia/Qwen3.8-Flash-Next-NVFP4 @2061e0b0
(123.62 GiB) fetched in A.3's shape: df before and after, the working
set stated, the worker count for the disk, a detached container with
a scheduled read, the step line after the first bytes, sha256
manifest under bench/55/gx10-2/; nothing deleted, and a disk that
does not fit is a stop, not a deletion. [Correction 2026-09-21 04:31Z: this part
first said "the EXL3 checkpoint stays" on gx10-2; it was deleted there
at 23:01Z on 2026-09-20 on the planning session's word after gx10-1's
handshake, and the 200.44 GiB free gx10-2 read before starting is the
post-deletion figure. Also recorded by gx10-2: the recipe has not
qualified nvfp4 on Spark (its profile row gives GPU fraction 0.94 with
PLE resident; Spark is capped at 0.7 with PLE mmap by start.sh, and no
benchmark directory pairs nvfp4 with Spark), so Part F runs nvfp4 at
our 0.8 with mmap, a combination the recipe never measured; Part F
measures, it does not confirm.] F.2 (gx10-2) the exact argv
start.sh assembles under QUANT=nvfp4 on Spark, and its diff against
the exl3 profile's. F.3 (gx10-1, after Part E closes) the serve over
the link, the swap as one announced outage with the bulk write while
the engine is down, boot on the nvfp4 argv with the same named
deviations (loopback, served-model-name, log requests, prompt-token
details, utilisation, context, batched tokens, kv dtype as the
profile sets it), the block line, the KV line, the brain's pin
following the printed block, the warm's uncached and Ryan's turns
against 514 to 605. What Part F prices: the prefill rate of native
FP4 on this stack against EXL3's dequantised prefill, with the
withheld block held constant by the same allocator. [Amended 2026-09-21 06:06Z
on Ryan's words "agree with 0.75" and "ok let's do it": F.3 boots on boot
8's argv (MTP off, since Part E found the withheld block to be vLLM's
speculative-decoding trim and not the checkpoint's; kv dtype auto) with
only the model path and served-model-name changed plus utilisation 0.75
(deviation 14, env and flag), because the 0.8 loads left about 4 GiB
for the rest of the box and the desktop stack starved during boot 8's
load (04:39 to 04:50Z). Expectation stated before the boot: block 1,600
again; KV near boot 7's, since NVFP4's 50 GiB PLE table is mmapped and
its resident weights are smaller than EXL3's 80.84 GiB; the engine's
lines decide. Order: results 55 with boot 8's rows first, read 3 (the
turn-request fields against the warm's), then the swap. The way back is
boot 8; the EXL3 checkpoint stays on gx10-1.]

## Rules

CLAUDE.md's, all: the bulk write only with the engine down; the
scratchpad and /dev/shm rules; the argv from a dry run, never from a
script's defaults; a step line after the thing exists; the quiet gate
is a quiet-session gate; one line per push. After Part C's first read,
both boxes stand down for the day.
