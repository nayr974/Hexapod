# Task 06: two bounded TTS experiments

Task 05 (`docs/results/05-tts-bakeoff.md`) left the TTS decision with one
gap on each side. Ryan ranked Fish s2-pro first for voice quality, and
Fish runs at about half real time on this box in vLLM-Omni's default
recipe, compute-bound, with a vendor recipe that turns on an fp16 codec,
tensor codes and a batched decoder left untested. Ryan ranked Qwen3-TTS
second and heard its voice drift; the same weights on faster-qwen3-tts
render byte-identically per seed, but the published image has no emotion
control and ships a 960 ms first chunk, both of which the packaging repo
fixed after that image was pushed.

This task runs exactly those two experiments, each a documented
configuration of an engine already built, with the task 05 harness and
instruments unchanged. About two hours of box time. Nothing else.

Results go to `docs/results/06-tts-two-experiments.md`. Raw output under
`bench/06/`. Task 05 files stay as they are; import or copy.

## Preconditions

- Tier A at 0.45 without speculator and Tier B at 0.20, as task 05 left
  them. Confirm `/health`, record PIDs. No TTS engine running.
- One TTS engine resident at a time, as task 05 measured. Stop each before
  starting the next and record `MemFree` before each start.
- Task 04's context rule and task 05's page-cache lever
  (`posix_fadvise` on the checkpoints) may be used exactly as task 05 used
  them; record when.

## Part A: Fish s2-pro on the vendor's fp16-codec recipe

Serve Fish with the `extra:` block from vLLM-Omni's
`fish_qwen3_omni_high_concurrency_single_gpu.yaml` applied to the memory
fractions task 05 used (0.145, `MAX_MODEL_LEN=4096`), nothing else changed:
`fish_speech_dac_dtype: fp16`, `fish_speech_tensor_codes: true`,
`fish_speech_single_initial_chunk: true`,
`fish_speech_backlog_codec_chunk_frames: 50`,
`fish_speech_dac_max_padded_frames: 256`, `fish_speech_dac_max_batch: 0`,
`connector_get_sleep_s: 0.001`. Record the merged YAML verbatim and the
log lines that confirm each key was read.

1. The task 05 utilisation probe on item 06: RTF and GPU utilisation at 1 Hz
   and 200 ms, against task 05's 2.1 and 95 %.
2. If RTF is under about 1.2: the full paced 40-item pass with the task 05
   harness into `bench/06/listen/fish_fp16/`, the fidelity and
   intelligibility instruments, and the per-engine row. If RTF is still
   above that, stop after step 1 and record it; the listening pass would
   only show what task 05 already showed.
3. One sentence: what the recipe did to RTF and first audio, and whether
   Fish can speak live on this box.

## Part B: faster-qwen3-tts built with instruct and a short chunk

Build the image locally from the packaging repo's current checkout
(`mARTin-B78/dgx-spark-faster-qwen3-tts`, record the commit), so the
per-request `instruct` field the repo added in v6.9 is present, and set
`chunk_size` to the value the repo's own changelog once used, 4 codec
frames, in the voice definition. Both are documented settings of the
runtime, not tuning. Confirm the served request model from
`GET /openapi.json`, as task 05 learned to do.

1. The paced 40-item pass, cloning from `bench/05/ref/voice.wav`, with the
   15 emotive items sent as `instruct` mapped from their tags, into
   `bench/06/listen/qwen3_tts_fq2/`, the two instruments, and the row.
2. Item 31 three times at one seed and once at another, with the fidelity
   similarity between renders, as task 05 did.
3. One sentence each: first-audio latency against task 05's 0.79 s and
   0.19 s; whether emotion direction is now rendered (the neutral-to-emotive
   level spread task 05 measured for Fish is the comparison); whether
   determinism held with instruct on.

## Part C: the turn, for whichever of A and B changed

For each experiment that produced a listening folder, the task 05 Part D
turn: ten turns with the r6 load and ten idle, end of prompt to first
audio, Tier A decode cost, and the tail after the last token.

## Acceptance

- Part A step 1 recorded with the merged YAML and the utilisation numbers;
  step 2 done or the reason recorded.
- Part B's image built with the commit recorded, or the build failure
  verbatim; the pass, the seeded renders and the three sentences.
- Part C for each folder produced.
- New listening folders under `bench/06/listen/` with the task 05 file
  names, for Ryan.
- `bench/06/README.md` says how to reproduce.

## Ryan's parts

- Listen to whatever folders appear and say whether the ranking changes.
- Then choose the engine. Nothing goes into `deploy/` until that.

## Out of scope

Any third engine, any change to the tiers beyond what task 05 already
made, `--kv-cache-memory` sizing, the SGLang allowlist, the Tier A 0.50
retest, and anything not named above. If something blocks a step, record
it and continue.
