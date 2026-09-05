# Task 04: STT bake-off

Phase 1 of `REWRITE-PLAN.md`, the first voice engine. The candidates and
the rule are in `REWRITE-PLAN.md` 6.2: today's parakeet.cpp stack is the
baseline to beat, streaming with a learned end-of-utterance hint matters
more than raw WER, and nothing is assumed to build on arm64 until it has.
Tasks 01 to 03 established Tier A and Tier B and the layout they run in;
both stay up throughout this task, because an STT engine is a third CUDA
context on a box where a busy second one costs the interactive turn
seconds (`docs/results/02-tier-b-and-floor-deadline.md`, Part D;
`docs/results/03-layout-and-prefix-levers.md`, contention probe).

The measuring instrument is a public read-speech corpus, and the
confirmation step in Part F uses two public far-field corpora, so nothing
in this task waits on a recording.

Results go to `docs/results/04-stt-bakeoff.md`. Raw output, scripts and
logs under `bench/04/`. Task 01 to 03 files stay as they are.

## Goal

By the end of this task we know, from files in this repo:

1. Which STT engines build and run on this box (arm64, CUDA 13, sm_121),
   with the exact source, commit or wheel, model repo and revision, and
   build time for each, including the ones that failed.
2. For each that runs: streaming partial latency, final latency after end
   of speech, WER on the corpus, GPU memory, GPU power while streaming, and
   whether it produces an end-of-utterance signal of its own.
3. What a streaming STT session costs the interactive turn on Tier A, in
   TTFT, with the task 03 r6 layout running underneath.
4. A recommendation for the voice gateway's STT adapter, stated as
   "baseline stands" or "candidate X beats it on latency and WER", on
   both the read-speech instrument and the far-field sets.

## Preconditions

- First step: restart Tier A with `NO_SPEC=1 GPU_MEM_UTIL=0.50 STEP=7
  bench/01/vllm/serve.sh`, no speculator, which is now the decided
  interactive configuration (`REWRITE-PLAN.md` decision 16, from task 03
  r8). Record the restart, the KV pool and time to ready, and warm up.
  Tier B stays on `bench/02/vllm-b/serve.sh` `STEP=7` at 0.20 and is not
  restarted unless Tier A's restart requires it (task 02: sequential start,
  Tier A first). Confirm `/health` on both and record PIDs. Update
  `deploy/tier-a-vllm.service` to the no-speculator command, header note
  included; it remains a draft.
- About 27 GiB of host memory is available with both up (task 03 Part D).
  Every STT engine here fits in a fraction of that; if one does not,
  record it and move on.
- Each engine gets its own `uv` venv under `/home/ryan/venvs/` or its own
  build directory under `/home/ryan/build/`. Nothing into system Python.
  No sudo. If a build needs a system package, record the package and the
  error and try the next candidate.
- Docker works through CDI without sudo (task 02 Part G). A candidate
  that only ships as a container may be run that way; record the image
  digest.

## Part A: the corpus

Use LibriSpeech `test-clean` (CC BY 4.0, 16 kHz mono FLAC, with reference
transcripts). Download it once to `~/corpora/librispeech/test-clean`
outside the repo and record the archive's SHA-256, the download command,
and the time. Select a fixed subset and commit the manifest:

- `bench/04/corpus/manifest.tsv`: 200 utterances chosen by a seeded random
  draw across speakers, columns `id`, `path`, `duration_s`, `reference`.
  Record the seed and the selection script.
- Total duration between 20 and 30 minutes. Note the duration
  distribution; the robot's utterances are 1 to 8 s, so also mark the
  subset of manifest rows under 8 s and report every metric on both the
  full set and that subset.
- Convert to 16 kHz PCM16 mono WAV into `~/corpora/librispeech/wav/` with
  one recorded command (`ffmpeg` or `sox`, whichever is installed; if
  neither, a Python stdlib converter in `bench/04/`). Record checksums of
  the converted files in the manifest.

WER is computed by one script, `bench/04/wer.py`, stdlib only: normalise
both sides (lower case, strip punctuation, collapse whitespace, spell out
nothing), Levenshtein on words, report substitutions, insertions,
deletions, WER, and per-utterance rows to a CSV. Every engine's WER goes
through this one script so the numbers compare.

## Part B: the streaming harness

`bench/04/stream_feed.py`, Python, stdlib plus whatever client the engine
needs, one adapter per engine behind a common interface:

- Reads a WAV from the manifest and feeds it in real time, 80 ms chunks at
  wall-clock pace, so a 5 s utterance takes 5 s to feed. This is what the
  gateway will do with microphone audio.
- Records, per utterance, with monotonic timestamps: feed start, each
  partial transcript with the audio time it covers and the wall time it
  arrived, the wall time the last audio chunk was sent (this is "end of
  speech"), any end-of-utterance or endpoint event the engine emits with
  its wall time, the final transcript and its wall time.
- Derives: partial latency = wall time of a partial minus the wall time
  at which the audio it covers had been fed (p50, p95 across all
  partials); final latency = final transcript wall time minus end of
  speech (p50, p95); EOU latency = engine EOU event minus end of speech,
  if the engine has one; and the final transcript for WER.
- Writes one JSONL record per utterance and a summary JSON per run.
- Runs the manifest sequentially, one utterance at a time, with a 1 s
  gap, so one pass is about 25 to 35 minutes; a `--limit N` flag runs the
  first N for smoke tests. Use `--limit 20` while bringing an engine up
  and the full manifest once it works.

Engines that are batch-only (no streaming API) get an adapter that sends
the whole utterance at end of speech and reports final latency only; the
partial columns read "n/a". That is a result, not a failure.

`bench/04/gpu_sample.sh` is task 02's 1 Hz sampler, run alongside every
full pass.

## Part C: candidates, in this order

Scope each candidate before building, in `bench/04/scoping.md`, the way
task 01 did: source, version, model repos and revisions, licence,
quantisation, whether an arm64 CUDA path is documented, and the expected
memory. Then build and measure. Record pass or fail and the build time
for every one, including failures, with the error verbatim. Time box two
hours of build effort per candidate; if it is not running by then, record
where it stopped and move on.

1. **Baseline: parakeet.cpp** with the nemotron cache-aware streaming
   0.6B model and the parakeet TDT 0.6B for the offline rescore, built
   from source with the ggml CUDA backend for sm_121. This is the RRRobot
   stack; nothing about how it was built on the workstation is inherited.
   Record the commit, the CMake flags, the build time, and the model file
   hashes. Measure streaming with the cache-aware model, then the TDT
   model batch-only as the rescore path.
2. **NVIDIA's current streaming and Canary-class models through NeMo** on
   arm64, in a venv or in NVIDIA's NeMo container if the venv will not
   resolve. The cache-aware streaming variant is the one to measure
   streaming with; a Canary-class model is batch-only. Record whether NeMo
   installs at all on this box, because `REWRITE-PLAN.md` section 9 lists
   that as a risk for the diarizer too.
3. **The same models through ONNX Runtime CUDA** if NeMo will not install
   or is much slower: export or fetch an ONNX form, and record whether the
   ONNX Runtime CUDA execution provider loads on sm_121. That answer is
   also needed by perception (`REWRITE-PLAN.md` section 9, second row),
   so record it even if STT does not use it. If the CUDA provider fails,
   try the CPU provider once and record the latency; sherpa-onnx is the
   plan's fallback and may be used as the runtime here.
4. **Whisper-class large-turbo through CTranslate2 CUDA**, batch-only, as
   the offline rescore candidate. Record whether CTranslate2's CUDA build
   exists for arm64 or needs a source build, and the time.
5. Anything else the scoping turns up that has a documented arm64 CUDA
   streaming path, at most one, and only after the four above are
   recorded.

For each engine that runs, one full pass over the manifest with the
sampler, and the per-engine table: partial latency p50 and p95, final
latency p50 and p95, EOU latency if any, WER full set and under-8 s
subset, GPU memory from `free -h` delta after load, GPU power mean and p90
while streaming, and time to load.

## Part D: the contention measurement

For the baseline and for the best candidate by final latency, one
10-minute run each of the task 03 r6 load
(`bench/03/loadgen.py --route ambient=a --route scene=a --route floor=b
--interactive-tail-tokens 500 --align-prefix 1600 --priority-mode send
--duration 600 --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model
tier-b --model tier-a`, on the no-speculator Tier A, so the reference is
task 03's r8: interactive TTFT p50 1.0 s) with the streaming harness feeding the manifest
continuously in parallel, then the same load with no STT running, back to
back, sampler on. Report interactive TTFT p50 and floor TTFT p95 with and
without STT streaming, and the STT engine's own final latency with and
without the LLM load. State in one sentence what a streaming STT session
costs the interactive turn on this layout.

## Part E: the recommendation

One paragraph. Either the baseline stands, or a named candidate beats it
on both final latency and WER on the under-8 s subset, with the numbers.
Note the EOU answer separately: which engines emit an end-of-utterance
signal, and how far behind end of speech it lands, because the gateway's
turn-end rules take it as a vote. Do not adopt anything into `deploy/`
yet; that waits for Part F.

## Part F: the far-field confirmation sets

Ryan cannot record a microphone corpus now, so the confirmation step uses
two public far-field corpora that match what the robot hears better than
read speech does. Build a manifest for each in the Part A format under
`bench/04/corpus-far/`, run the distinct recognisers that passed Part C
over both, add the WER columns to the per-engine table, and revise Part E
if the order changes. Both are 16 kHz WAV already.

Part F is a WER measurement, not a latency one; latency is Part C's.
Feed the audio faster than real time, with no pacing, and report WER
only. Endpointer and end-of-utterance variants share a recogniser with
their base row and are not rerun. For the streaming engines, run a
20-file VOiCES subset once at real-time pace and confirm the transcripts
match the unpaced run; if they differ, say so and run that engine paced.
Record the wall time Part F took. The whole part should fit in about an
hour of box time.

1. **VOiCES** (SRI and Lab41, CC BY 4.0, commercial use allowed). LibriSpeech
   clean speech played through a loudspeaker in two real rooms, recorded on
   distant microphones with none, music, television or babble as the
   distractor. Public S3 bucket `s3://lab41openaudiocorpus`, registered on
   the AWS open data registry; fetch with the AWS CLI `--no-sign-request`
   or plain HTTPS, no account. Take from `distant-16k` a seeded draw of
   200 files balanced across the two rooms, the four distractor types, and
   the `clo`, `mid`, `far` and one obstructed microphone position; decode
   the room, distractor, mic and source ids from the file name; take the
   reference transcript from the corpus's `.refs` file via the LibriSpeech
   speaker, chapter and segment ids. Record the bucket listing command,
   the seed, and the SHA-256 of every file drawn. Report WER and final
   latency per distractor type and per mic position as well as overall.
2. **SLURP** (Emotech and Heriot-Watt; text CC BY 4.0, **audio CC BY-NC
   4.0**, so evaluation only, nothing derived from it ships). Single-turn
   requests to a home assistant, 18 domains, recorded on a headset and on
   distant microphones; the far-field files are the ones without the
   `-headset` suffix under `slurp_real`. Audio comes from Zenodo through the
   repo's `scripts/download_audio.sh` (about 6 GB, FLAC). Draw 200
   far-field utterances from the test split with a seed, convert to WAV as
   in Part A, and take the normalised `sentence` field from the annotation
   files as the reference. This is the closest public match to what is
   said to the robot; report it separately and note the licence beside it.

Sources:
https://registry.opendata.aws/lab41-sri-voices/ ,
https://iqtlabs.github.io/voices/Lab41-SRI-VOiCES_README/ ,
https://github.com/pswietojanski/slurp .

## Acceptance

- `bench/04/corpus/manifest.tsv`, `wer.py` and `stream_feed.py` exist and
  `stream_feed.py --dry-run` runs with no engine.
- Every candidate in Part C has a scoping entry and a build result, pass
  or fail with the error, and every one that runs has a full-manifest row
  in the per-engine table.
- Part D has both sentences with numbers, or the reason it was not
  reached.
- Part F has both manifests and the far-field columns for every engine
  that passed Part C, with VOiCES broken out by distractor and mic
  position.
- Part E is written and takes Part F into account.
- `bench/04/README.md` says how to reproduce every row.

## Ryan's parts, not blocking

- No recording is needed; Part F uses public far-field corpora. If a
  Reachy-microphone corpus becomes possible later, it goes under
  `bench/04/corpus-ryan/` in the Part A format and gets the same treatment.
- The 28 V adapter test, the QSFP port check, the bare-board weighing and
  the wall meter remain open and are not part of this task.

## Out of scope

TTS, diarization, VAD, the hallucination filter, the head link, any
change to Tier A or Tier B, model choice on either tier, and any tuning of
an STT engine beyond what its own documentation says is the standard CUDA
build. If something outside this list blocks a step, record it and
continue with the next part.
