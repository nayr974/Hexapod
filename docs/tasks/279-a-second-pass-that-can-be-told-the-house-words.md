# 279: a second pass that can be told the house words

**Serves `docs/architecture/personality.md` section 2** (2.5 Hearing; row 2.5
moves only if a later brief swaps the live unit; this one is a stand-in trial
and moves no row). Box: gx10-2 (its stand-in port; the live STT and
second-pass units are NOT touched). Results:
`docs/results/279-a-second-pass-that-can-be-told-the-house-words.md`; raw
under `bench/279/gx10-2/`. Receipt by the classifier, mode as it falls (expected
no code path: a results-only landing needs the docs route). After 277, before
269 resumes: Ryan's ask ("what improvements can we make to the transcriber?
It still mishears things frequently", 2026-10-24).

## Why this model

`docs/research/stt-second-pass-options-2026-10-24.md` (the planning session's
web agent; vendor and leaderboard figures, none measured here): the live
second pass (parakeet-tdt-0.6b-v3) already beats most larger models on the
Open ASR leaderboard; only the LLM-decoder models beat it, and of those IBM
Granite Speech 4.1 2B (Apache 2.0) leads, has the lowest far-field (AMI)
figure, serves through `vllm serve` on the OpenAI transcription route the
gateway already POSTs to (`gateway_voice/config.py` ~161, a 250 ms deadline
that fails open), and takes a KEYWORD LIST in its prompt, which is the lever
results 103 found inert on the streaming model. Nobody has reported it on a
GB10; that is this brief's first question. Ryan withdrew the audio-keeping set
(278), so the measure is the results 103 fallback set with its references
(`bench/103/gx10-2/`), not his turns.

## Steps

1. **Stand it up on a stand-in port.** A vLLM container or venv on gx10-2
   serving `ibm-granite/granite-speech-4.1-2b` at a pinned revision, bound to
   the consumer's one address (never `0.0.0.0`), keyed like the live units
   (a keyed service with no key fails closed; the barrier asserts 401 before
   the keyed call), under a PID watchdog at a stated floor, the 1 Hz record
   running. The venv rule: `flashinfer-cubin` and `flashinfer-jit-cache`
   asked of the interpreter first. A failed build is a result; stop there and
   record it (the leaderboard paper and the HF card are then the whole
   evidence, and the next candidate in the table is Cohere Transcribe).
2. **Latency and memory.** Every clip of the results 103 fallback set, each
   POSTed as production's exact shape (16 kHz mono PCM16 WAV, the gateway's
   fields), per-request stamps, GPU memory from the 1 Hz record before and
   after load (the LOADER's need, never the weight size); p50/p95 against the
   250 ms deadline. The live parakeet second pass is run on the same clips
   from the same client as the interleaved control.
3. **Accuracy on the set.** WER of both against the set's references, with the
   thresholds written BEFORE the run (what difference would make a swap worth
   it); then the keyword arm: the house-word list from results 103 B.4
   (Sortformer, Nemotron, coxa, tripod gait, and the robot's and Ryan's names)
   in the prompt, the four known misrecognitions checked one by one, each
   arm run twice for reproducibility before any number is quoted.
4. **The deadline question.** If p95 exceeds 250 ms the brain's
   `second_pass_mod.DEADLINE_MS` would need raising; that is a brain change
   (gx10-2 builds, gx10-1 publishes) and is NAMED in results with the number,
   not made here.
5. Results: build verdict and versions (vLLM, CUDA, driver, model revision),
   the two latency tables, the WER table with thresholds, the keyword arm
   per word, memory, and ONE recommendation line: swap, keep, or try the next
   candidate. The swap itself is a follow-on brief (the unit serving
   `:18804` replaced behind the same key file, no `brain.env` edit).
   Stand-in stopped by PID at close; `du` read.

Constraints: no live unit touched; no `pkill` (results 103's own incident:
`pkill -x nemo-speech` killed the live STT); stop by PID from the thing
started; secrets never in argv or messages; a download runs detached with
`df` before and after; counts by default; report once at DONE in the fixed
shape.
