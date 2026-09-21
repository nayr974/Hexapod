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

## Rules

CLAUDE.md's, all. Both boxes stand down after Part B's push.
