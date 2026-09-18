#!/usr/bin/env bash
# Task 41 Part D arm 2: launch the QAD checkpoint.
#
# Results 28:1800's line VERBATIM except THREE named changes:
#   MODEL  RadixArk/... -> local-inference-lab/...   (the checkpoint under test)
#   IMAGE  qwen38-flash-dgx -> :nvfp4-ple            (the PLE mmap overlay)
#   MODE   hybrid -> nvfp4                           (see below)
#
# Why MODE changes, quoted from scripts/prepare-hybrid.sh's own header:
#   "NVFP4 experts as published, plus the dense side layers (GDN in/out
#    projections, QSA q/k/v/o, shared experts - ~15 GiB of bf16) rewritten as
#    blockwise fp8-e4m3 ... Those layers are read in full on every decoded
#    token, so halving them is what buys the +20% decode"
# The QAD checkpoint ALREADY ships those layers quantised: its config.json
# declares group_mxfp8_attention and group_mxfp8_shared_experts beside
# group_nvfp4_routed_experts. hybrid mode was the OLD checkpoint's route to
# MXFP8 dense layers; this one arrives with them. Same destination, shorter
# road -- and serve.sh:86-94 would EXIT anyway, since no -fp8hybrid sibling
# snapshot is prepared for this repo.
set -euo pipefail
cd ~/Repos/qwen3.8-Flash-DGX
exec env \
  HF_CACHE=/var/tmp/hf-qwen28 \
  MODEL=local-inference-lab/Qwen3.8-Flash-Next-NVFP4 \
  IMAGE=qwen38-flash-dgx:nvfp4-ple \
  MODE=nvfp4 \
  CTX=131072 YARN=0 MTP=0 SEQS=8 GPU_MEM=0.70 \
  PREFIX_CACHE=1 DET_TOPK=1 EXACT_TOPK=0 PAD_M4=0 DRAFT_VOCAB=1 MADVISE=random \
  ./scripts/serve.sh
