# Task 05: TTS bake-off

Phase 1 of `REWRITE-PLAN.md`, the second voice engine. The rule is 6.2:
Fish s2-pro on vLLM-Omni with the cloned voice and inline tags is the
baseline, the best open streaming TTS with voice cloning at the time of the
test is the candidate class, Kokoro is the floor. Nothing is assumed to
build on arm64 until it has, and models are placeholders with pinned
revisions.

Ryan set the criteria on 2026-09-05: voice quality and emotive range come
first and are judged by listening; time to first audio and the objective
proxies sit beside them. So this task's main product is a listening set,
one folder per engine, that Ryan ranks. The numbers are the second column.
Keep the box time short: the measurement itself is minutes per engine;
builds are the only thing allowed to take hours, and each is capped.

Results go to `docs/results/05-tts-bakeoff.md`. Raw output, scripts, logs
and the listening set under `bench/05/`. Task 01 to 04 files stay as they
are.

## Goal

By the end of this task we know, from files in this repo:

1. Which TTS engines build and serve on this box, with source, version,
   model repo and revision, quantisation, build time, memory, and the ones
   that failed with their errors.
2. For each that runs: a listening folder of the same sentences, including
   emotive ones, for Ryan to rank; a capability row for how emotion and
   style are controlled; time to first audio; real-time factor; clone
   similarity; round-trip intelligibility; GPU memory.
3. For the baseline and one candidate, what synthesising speech costs the
   interactive turn while it is decoding, and end of prompt to first audio
   for the whole turn.

## Preconditions

- Tier A on the no-speculator command and Tier B as task 04 left them,
  both up. Confirm `/health`, record PIDs. Tier A stays at 0.50 unless an
  engine cannot fit; then record the memory it asked for and what was free,
  try 0.45 once, record both.
- Task 04's CUDA context finding applies: create the context first, load
  weights after. Record any `cudaSetDevice` failure verbatim with `free -h`
  and `MemFree` beside it.
- Each engine in its own `uv` venv or container; no system Python, no sudo;
  Docker through CDI for image-only engines, digest recorded.
- The task 04 NeMo-Speech.cpp engine and `bench/04/wer.py` are the
  intelligibility instrument. Do not modify `bench/04/`.

## Part A: reference voice, text set, instruments

1. **Reference voice.** Ryan's cloned-voice clip is on the workstation, not
   this box. Ask; if it has not arrived when Part C starts, use one
   LibriSpeech test-clean speaker (one 20 to 30 s clip, id recorded) so
   every engine clones the same voice. Rerun the fidelity column when
   Ryan's clip arrives and keep both.
2. **Text set.** `bench/05/text/manifest.tsv`: 40 items generated once by
   `bench/05/text/make_text.py` with a fixed seed, in the register of the
   robot's spoken replies. 25 neutral (answers, acknowledgements, a
   question back, a two-sentence explanation, 5 to 60 words). 15 emotive,
   each carrying the inline emotion or pause tags the current Fish voice
   uses (joy, sadness, surprise, a whisper, a laugh, a sigh, a pause
   mid-sentence, an excited question) with the tag-stripped form beside it.
   For engines that control emotion another way (a style prompt, a
   reference clip per emotion, a parameter), the adapter maps each tag to
   that engine's nearest control and records the mapping; if an engine has
   no control, the tag is stripped and that is recorded.
3. **Listening set.** `bench/05/listen/<engine>/NN-<slug>.wav`, 24 kHz or
   the engine's native rate, one file per manifest item, identical names
   across engines, plus `bench/05/listen/INDEX.md` listing each item's
   text, tags, and the engine's rendering notes. Committed to the repo;
   about 40 items times 5 engines at a few hundred kilobytes each is
   acceptable. This is what Ryan ranks.
4. **Fidelity instrument.** `bench/05/fidelity.py`: speaker-embedding cosine
   similarity between the reference and each synthesised item, with an
   open speaker-verification model that has an arm64 path (scope and pin).
   Report per-engine p50 and, as the floor, the similarity of the
   reference to a different LibriSpeech speaker.
5. **Intelligibility instrument.** Every item through NeMo-Speech.cpp with
   the task 04 adapter, scored by `bench/04/wer.py` against the tag-stripped
   text. Also report which emotive items came back with the tag spoken
   aloud.

## Part B: the streaming harness

`bench/05/tts_feed.py`, one adapter per engine behind a common interface.
Sends text as the gateway will: the first sentence when complete, later
sentences paced by a simulated LLM decode at 9 tok/s. Records first text
sent, each audio chunk's arrival and duration, last text, last audio.
Derives time to first audio (p50, p95), real-time factor, underruns
against a playback clock started at first chunk plus 100 ms, chunk
granularity, and the assembled WAV that becomes the listening item. One
JSONL record per item, one summary per engine. `bench/02/gpu_sample.sh` at
1 Hz alongside, with task 04's caveat that short bursts may not move it.

## Part C: candidates

Scope each in `bench/05/scoping.md` before building: source, version,
model repos and revisions, licence, streaming granularity, cloning from a
short reference, how emotion or style is controlled, arm64 CUDA path,
expected memory. Build time box: 90 minutes each; record where it stopped.

1. **Kokoro**, the floor. Small, no cloning, no emotion control beyond
   voice choice. Measure it first so there is always one row.
2. **Baseline: Fish s2-pro on vLLM-Omni**, arm64, with the reference voice
   and the tags. Record whether vLLM-Omni installs beside vLLM 0.28.0 or
   needs its own venv, its memory fraction, and how it coexists with the
   two engines already holding 0.70 of the box.
3. **Two current open streaming TTS engines with voice cloning and some
   form of emotion or style control**, chosen by the scoping. Record why
   each was picked and what was passed over.

For each engine that runs: one paced pass over the 40 items, the listening
folder, the instruments. The per-engine table: emotion control (tags,
style prompt, reference per emotion, none), languages, time to first audio
p50 and p95, real-time factor, underruns, chunk granularity, clone
similarity p50 with the floor, round-trip WER, tags spoken aloud, GPU
memory delta, load time. Ryan's ranking column is left blank for him.

## Part D: the turn, end to end, two engines

For the baseline and the candidate with the best time to first audio:
`bench/05/turn.py` sends the task 03 r6 interactive request to Tier A
streaming, splits the reply into sentences, feeds each to the engine as it
completes, and records LLM TTFT, first sentence complete, first audio out,
last token, last audio. Ten turns 30 s apart with the r6 ambient load
running, then the same ten with the engine idle. Report end of prompt to
first audio p50, and what synthesis costs Tier A's TTFT and decode, in
one sentence each. About 15 minutes of box time per engine.

## Part E: what the worker states

One paragraph of facts, no recommendation: which engines built; which meet
250 ms first audio paced; the fidelity and intelligibility numbers; the
emotion-control matrix; the end-to-end number for the two engines in Part
D. The ranking is Ryan's, from the listening set. Nothing goes into
`deploy/`.

## Acceptance

- The manifest, both instruments and the floor measurement exist.
- Every candidate has a scoping entry and a build result, pass or fail
  with the error verbatim; every engine that runs has its listening folder
  complete, its row in the table, and both instrument columns.
- Part D has its sentences for both engines, or for one with the reason.
- Part E is written and `bench/05/README.md` says how to reproduce.

## Ryan's parts

- Listen to `bench/05/listen/` and rank the engines on quality and emotive
  range; the table has a column for it. This decides the engine, together
  with the numbers.
- The cloned-voice reference clip into `bench/05/ref/`, when convenient.
- Rotate the worker's messaging token (handoff, open items).
- The 28 V adapter, the QSFP check, the bare-board weighing and the wall
  meter remain open and are not part of this task.

## Out of scope

STT beyond its use as an instrument, diarization, the head link, any
change to Tier A or Tier B, model choice on either tier, speaker-side
playback on the Reachy, burst-mode passes, more than two candidates, and
any tuning of a TTS engine beyond its documented standard CUDA
configuration. If something outside this list blocks a step, record it and
continue with the next part.
