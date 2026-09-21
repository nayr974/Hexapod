# Task 58: swap to local-inference-lab/Qwen3.8-Flash-Next-NVFP4, no bench

**Boxes:** gx10-2 (Part A, the fetch), gx10-1 (Part B, the swap).
**Results:** `docs/results/58-lil-nvfp4-swap.md`, raw under
`bench/58/<box>/`. Written 2026-09-21 15:16Z on Ryan's words: "have we tried this
version of the model? https://huggingface.co/local-inference-lab/Qwen3.8-Flash-Next-NVFP4,
if not let's switch to it to give it a try. No benchmarks." Not tried:
the checkpoints run so far are RadixArk NVFP4 with our fp8hybrid
conversion (results 28 onward), wrldsuksgo2mars EXL3 K4.25 (task 55)
and nvidia NVFP4 @2061e0b0 (task 55 Part F, task 56 arms B and D).

## Part A (gx10-2)

A.1 The HF API read before any bytes: the repository's latest commit
hash (the fetch is pinned to it), file list and total size, and
config.json's model_type, architectures and quantization block,
quoted; a token requirement or a gate is the finding and Ryan's
item. A.2 Disk: the nvidia NVFP4 copy at /var/tmp/t55-nvfp4 is a
duplicate of gx10-1's verified copy and is deleted by path first, df
after; then A.3's shape from task 55: two workers, a detached
container with a scheduled read, the step line after the first
bytes, df before and after, the sha256 manifest committed under
bench/58/gx10-2/ before the verify line. A.4 Served over the link on
gx10-1's window, closed on hash confirmation.

## Part B (gx10-1)

The runtime, chosen by the planning session from results 56 unless
Ryan says otherwise: the vendor build, arm B's shape
(`qwen38-flash-dgx:video-embeds-2` on the old engine's live argv with
only the model path changed), the fastest turn path on the table;
if its loader refuses this checkpoint's format (A.1's quantization
block read first; a refusal is a result), the recipe image on arm
D's argv is the fallback, said as such. One announced outage: the
engine down, the receipt over the link with every hash, the boot
with a loop watch (the old script boots under unless-stopped from the
first boot), the block and KV lines quoted, the brain's pin following
the printed block, the restart policy proved by read-back. Disk: the
RadixArk snapshot and the EXL3 checkpoint stay (arms A and C's way
back); if the new checkpoint does not fit beside them and the nvidia
copy, the deletion is named before it is taken. No bench: results 58
carries the identity file, the boot lines, what was not measured, and
Ryan's own turns read from the ledger with the results 46 chain only
if he asks. The way back: arm C's recreate (the engine as it stood).

## Part C (gx10-2 then gx10-1, added 2026-09-21 15:26Z): MiaAI-Lab's runtime

Part B's pre-boot read found both of our runtimes refuse this
checkpoint at load by their own code (the PLE table is NVFP4 inside
the shards, U8 [2,500,012, 80] with per-group F8 scales; the recipe's
ple_mmap.py and the vendor's vllm_ple_mmap.py both width-check
against 160 and accept F8/BF16 only; the vendor's VLLM_PLE_MMAP_DIR
route refuses on the checkpoint's own group scales before the other
table is opened), and A.1's discussion #4 names the runtime that
served this exact revision on an ASUS Ascent GX10 with our vLLM build
0.1.dev20073+g8e685d198: MiaAI-Lab/Qwen3.8-Flash-Next-Single-DGX-Spark
at e74e7af934c19799eca5a2c0dc9f97bc6decd784, at 262,144 context, FP8
KV, MTP 3, max-num-seqs 8 (PR #61). C.1 (gx10-2) the repository
cloned read-only under ~/Repos at that commit; its README, Dockerfile
and launch quoted line by line; its PLE loader read for an NVFP4
group-scaled path (the names shard_N.weight_scale and weight_scale_2,
the dtype U8), quoted. C.2 The image built on gx10-2, detached with a
scheduled read, id and size recorded. C.3 A smoke boot on gx10-2
against the checkpoint already on its disk: tier-b-vllm stopped
through its unit (STT and TTS stay up), the repo's Spark settings
bound to 127.0.0.1 on a free port, --restart no with a boot watch and
a twenty-minute ceiling, MemAvailable and pressure at the start line,
the block and KV lines quoted; three fixed prompts (factual,
arithmetic, a two-sentence summary of a fixed paragraph), replies
saved verbatim; then stopped and Tier B restarted through its unit.
A build or boot that fails is the result with its line. C.4 (gx10-1)
only a build that served and answered comes over: docker save, the
tar and the checkpoint over the link on gx10-1's window, hashes; then
Part B's swap on that image with the repo's Spark launch as the argv
and our named deviations (loopback, served-model-name, log requests,
prompt-token details, priority), the block and KV lines, the pin
following, the policy proved; no bench. Option 3 (RadixArk's FP8
table beside these shards through a patched loader filter) is
recorded as not taken, with its lines and the numerical-provenance
caveat.

## Rules

CLAUDE.md's, all. Both boxes stand down after Part B's push.
