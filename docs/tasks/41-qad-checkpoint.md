# Task 41: the QAD NVFP4 checkpoint of Qwen3.8-Flash-Next, probed then benched

**Box:** gx10-1 (Tier A lives there; the robot's brain is the process being
measured against). **Depends on:** Phase 5 closed (2026-09-18); results 40's
read of the checkpoint ("Read for task 41", 40f3ffd). **Results:**
`docs/results/41-qad-checkpoint.md`, raw under `bench/41/gx10-1/`. Written
2026-09-18 00:28Z on Ryan's word of 2026-09-17: "let's defer until after
phase 5. None of these seem like blockers or large concerns to me."

## Goal

Ryan proposed `local-inference-lab/Qwen3.8-Flash-Next-NVFP4` in place of the
running `RadixArk/Qwen3.8-Flash-Next-NVFP4` (`-fp8hybrid` snapshot at
7b719225), on the card's claim of a quantization-aware distillation of the
same base (routed experts and n-gram tables NVFP4, shared experts and
attention MXFP8, about 98 GiB, GPQA Diamond 89.9, 9 percent fewer tokens
than NVFP4 PTQ, licence qwen-community-1.0). Results 40 established that it
would fit (its non-n-gram portion 71.80 GiB against today's 71.67 resident)
and that four things stand between it and the robot. This task settles
each in the cheapest order, measures the checkpoint the way task 28
measured the current one, and switches only if it is no worse on latency
and Ryan prefers it. Latency is his gate: on 2026-09-17 he deferred a
21-token reasoning budget for about one second of added silence.

## Facts from results 40 the brief rests on

- The running recipe: `~/Repos/qwen3.8-Flash-DGX`, container `qwen38-flash`
  on :18300, MTP off, `--reasoning-parser qwen3`, the n-gram tables fp8
  e4m3 memory-mapped from NVMe through the page cache (`VLLM_PLE_MMAP=1`,
  128 shards, 47.68 GiB), 71.67 GiB resident, 84.36 GiB in use by the
  engine; one 121.62 GiB unified pool, 21 GiB free of which 20 is page
  cache holding hot n-gram pages. No second engine fits: every arm is
  15 to 25 minutes without a brain and the same to restore (results 28's
  517.6 s weight load, about 11 min to startup-complete).
- The blockers: `vllm_ple_mmap.py:542` aborts on shard dtypes outside
  `{F8_E4M3, F8_E5M2, BF16, F16}` and the proposed n-gram shards are `U8`
  (NVFP4 packed) with 128 per-shard `[n,10]` F8_E4M3 block-scale tensors
  where `_find_shards` expects one scalar `ngram_embedding.weight_scale`;
  `quant_algo` is `MIXED_PRECISION`, a new dispatch string; MXFP8 appears
  in none of the image's ten patches (vLLM `0.1.dev20073`), so its
  support is unknown and probably absent. Corrected 2026-09-18 00:45Z by results
   41 Part A: MXFP8 and MIXED_PRECISION are first-class in the installed
   engine (the registry carries modelopt_mxfp8 and modelopt_mixed, the
   CUTLASS MX GEMM is compiled under the spelling mxf8, and the
   checkpoint's own hf_quant_config resolves 544 of 544 layers with a
   negative control); the patches are a delta on an upstream that
   already had it, and a grep over what we wrote said nothing about
   what we started from. The n-gram loader, the disk and the outage
   stand.
- Disk: 59.79 GiB free against 98.62 needed, short by 38.83; the GLM
  leftover is 187 GiB across three paths, never used, its deletion
  authorised in results 28 and re-asked of Ryan now rather than assumed.
- The card's quality numbers are unverifiable from metadata; the proposed
  repo ships only an `export-manifest.json` where the current one ships
  `gsm8k_metrics.json`, `aime26_metrics.json` and a scale-validation
  report.

## Part A: the MXFP8 probe, first, no weights pulled

1. Establish whether this vLLM build can serve MXFP8 at all: the
   quantization registry and the kernels in the image (grep the installed
   vllm for `mxfp8`, `MXFP8`, `mx_fp8`, the `quant_algo` dispatch, and
   `MIXED_PRECISION`), the CUDA and cuBLAS versions against what MXFP8
   needs on GB10, and upstream vLLM's first release carrying it. Read
   the image, not the running container (corrected 2026-09-18 00:31Z): a throwaway
   container created from the image and never started, the installed
   vllm read out of it, then destroyed, so the live engine spends
   nothing; a ten-line synthetic MXFP8 tensor is loaded in that same
   throwaway only if the registry has the symbols. If the registry does
   not have it, the answer is no and the checkpoint needs an engine
   upgrade before anything else in this brief.
2. If no: record the engine version that would carry it, what else that
   upgrade would move (the ten patches, the n-gram mmap module, the
   reasoning parser, the prefix aligner's assumptions), and stop; the task
   closes as "blocked on the engine" with the upgrade as its own item.
   Ryan decides whether the upgrade is worth it.
3. If yes: continue.

## Part B: the n-gram loader

The order and the place, ruled 2026-09-18 00:47Z: B.2's measurement runs first as
two self-contained prototypes under `bench/41/gx10-1/partB/` (a packed
NVFP4 gather with block scales against an fp8 gather of the same
shape, the dequant asserted against a reference), since a rate over
twice the current path ends the part before any edit; and the edit,
if it comes, is not made in `~/Repos/qwen3.8-Flash-DGX`, which is a
third-party clone we have never committed to, but lives in this repo
as a patch under `deploy/` applied at image build, the image rebuilt
into a new tag with the old tag kept as the way back and the live
engine untouched until arm 2. Ruled 2026-09-18 01:12Z: for the bench the new tag
is an overlay, FROM the current tag plus the patched file as one
layer, since the loader's COPY sits at Dockerfile line 30 of 150 and
a source rebuild would redo the CUDA kernel compile at line 117 and
most of a 20.7 GB image on the box serving the brain, against 60 GB
free with 98.62 needed for the checkpoint; the full rebuild from
sources belongs to adoption, if it comes, with the disk and the quiet
to do it. The patch file is the same either way.

1. `vllm_ple_mmap.py` learns the packed NVFP4 shard: U8 rows of 80 bytes
   plus the per-shard `[n,10]` block scales, dequantised on the gather
   path; the dtype check admits `U8` only when the block-scale tensor is
   present and the count matches; the scalar-scale path unchanged. A test
   with a two-row synthetic shard seen to fail against the current loader
   (the abort at :542) and passing after; the dequant asserted against a
   reference NVFP4 dequant on the same bytes.
2. The cost of the gather with the dequant on the CPU hot path, measured
   on gx10-1 in isolation (rows per second against the current fp8 path)
   before any engine start, since the n-gram lookup sits on every token.
   If it is more than twice the current path, say so and stop before Part
   C; the number decides.

## Part C: disk, then the pull

1. Ryan's answer on the GLM leftover (187 GiB, three paths named in
   results 40) is asked through the planning session; on yes, delete by
   path with the paths and sizes recorded before and after, never by
   pattern. On no, stop and record the shortfall.
2. Pull the checkpoint into the same HF cache layout the recipe reads,
   its revision and sha256 manifest recorded, licence file read.

## Part D: the bench, outage-shaped

Each arm is announced and quiet-gated (the direct read: no non-terminal
run; the robot is not deaf in a window, only brainless, so the shell
stays up and the gateway reports the outage as it does today).

1. Arm 1, the current model: the task-28 measurements re-taken on the
   running engine as the baseline of the same hour (standalone decode
   tok/s, TTFT on the ten-turn arm from results 26, the prefix warm and
   its alignment, memory resident and mapped), so the comparison is
   within one session. The baseline of record is not results 28's 24.9
   tok/s but the rate arm 1 reads that hour; results 40's probe read
   20.83 tok/s p50 over six runs (range 20.72 to 21.18) under that
   night's load, so arm 1 reconciles with that and says why they differ
   (corrected 2026-09-18 00:31Z).
2. Arm 2, the proposed checkpoint: the engine restarted on it with the
   same flags (the reasoning parser, MTP off, the mmap), the same
   measurements, plus startup time to serving and the n-gram gather rate
   from Part B under load. Any flag the checkpoint's own serving example
   adds is recorded as a deviation with its reason. The first read after
   the engine starts on the checkpoint, before any measurement is
   trusted (added 2026-09-18 00:45Z from results 41 Part A): that FlashInfer's
   cutlass MXFP8 GEMM builds and runs on sm_121, since Part A proved the
   code path exists without touching a GPU and that is a support
   question, not a benchmark.
3. Quality, cheaply: the same twelve bench prompts task 28 used, through
   a bench session, never the live one; the replies kept side by side for
   Ryan; tokens per reply compared (the card's "9 percent fewer" claim
   gets a number).
4. Restore: the current model back, confirmed serving, the brain's health
   ok, one bench turn, before the results are written. The way back is
   results 28's launch line verbatim, never `serve.sh` as it stands
   (corrected 2026-09-18 00:31Z: the script's defaults are the base snapshot, MTP 2,
   CTX 262144, GPU_MEM 0.80 and the wrong HF cache, a different engine):

       cd ~/Repos/qwen3.8-Flash-DGX &&        HF_CACHE=/var/tmp/hf-qwen28 MODE=hybrid CTX=131072 YARN=0 MTP=0 SEQS=8 GPU_MEM=0.70        PREFIX_CACHE=1 DET_TOPK=1 EXACT_TOPK=0 PAD_M4=0 DRAFT_VOCAB=1 MADVISE=random          ./scripts/serve.sh

   Arm 2's start carries the same variables explicitly with only the
   model changed, and any further deviation named. Corrected 2026-09-18 03:54Z on
   Ryan's word ("we don't need to restore the current model if the
   other works, let's decide based on the measurements but not assume
   we will only to switch back"): the restore is not automatic. If the
   checkpoint boots, the MXFP8 GEMM runs on sm_121, the twelve prompts
   read coherent, and TTFT and tok/s are within arm 1's spread, the
   QAD model stays up as the brain's engine and the two flags are
   added to its launch line then; the current model's line and image
   stay on disk as the way back, taken only if a read fails or Ryan's
   sitting says so. If any read fails, restore as written above. The
   decision is the measurement's, reported with the numbers.

## Part E: Ryan's judgement and the decision

1. Ryan hears the robot on whatever is serving after Part D (the
   checkpoint if it passed its reads, the current model if not) for a
   sitting of his choosing, the way back announced, and gives his
   judgement in his words once.
2. The switch stays only if TTFT and tok/s are no worse than arm 1's
   within their measured spread and he prefers it. Otherwise the current
   model stays and the results record why.

## Out of scope

The engine upgrade itself if Part A finds MXFP8 absent (its own item);
any change to the brain's prompt or alignment beyond what the checkpoint
forces; the reasoning budget (deferred, results 40); other models.

## Rules

CLAUDE.md's, all. The robot's live session is never a bench; every arm's
outage is announced with the clock and the way back; the count carries
its query; a number for this box comes from `docs/results/`; each part
pushed at its close with one line to the planning session; the Pi is
not touched.
