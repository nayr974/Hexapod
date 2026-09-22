# Task 66: continuous generation rollout and audio-gap measurement

## Exact Phase 2 harness qualification, GX10-2

Status: **READY_FOR_PHASE2_WINDOW_REVIEW.** The single exact entry now connects
the production `VoiceSession` and `ClauseCutter` to `Qwen3TtsEngine`, forwards
its binary PCM through the production body `AudioService` parser and resampler,
and drains the real `SpeakerBuffer` with a private 16 kHz sample clock. It does
not open a robot speaker or microphone. All PCM capture stays in tmpfs; Git
contains only hashes, counts, timings and public synthetic evidence.

The frozen schedule has six balanced pairs and twelve arms: two pairs each for
short, multi-clause and mocked-tool-result profiles. Each profile uses current
locker `23` and owner `Mira` from the complete public fixture, temperature zero,
the unchanged model/precision/voice settings, and no retry. Every TTS request
body and aggregate ticket is fsynced before forwarding. The actual offline entry
made 24 mock-HTTP TTS POSTs, within the frozen live ceiling of 80; generation
and tokenizer calls were zero on GX10-2 because GX10-1 owns those dispatches.

All twelve ordinary arms traversed the complete path with one `audio.end`, no
quality mismatch, no orphan harness task and zero classified buffer-starvation
gap. The positive continuity control also measured zero gap. An injected 280 ms
second-chunk delay produced a **189.606 ms** buffer-starvation gap, proving the
instrument distinguishes queue starvation from network arrival intervals.
Queued zero-valued PCM is classified as intended silence; only an empty queue
while the gateway still owes audio counts as a gap.

The entry refuses the offline environment in live mode, caps each request at 60
seconds, and preserves the 120 generation / 32 tokenizer / 80 TTS / 15 minute
aggregate limits. The reviewed supervisor verifies exact HEAD and runner hash,
requires a clean published tree, records per-second local memory/load and TTS
unit identity, terminates only its recorded child PID, and repeats restoration
through independent `ExecStopPost`. It changes and restarts no GX10-2 service.
The exact GX10-1 repo argv is in `bench/66/gx10-2/manifest.json`.

The exact qualification command was:

```text
ulimit -v 524288
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 \
TASK66_OFFLINE_LIVE=1 .venv/bin/python bench/66/gx10-2/live_entry.py \
  --offline \
  --output bench/66/gx10-2/evidence/exact-offline-report.json \
  --scratch /dev/shm/task66-gx2-offline
```

The tmpfs closeout was 656 KiB. This qualification establishes path fidelity
and the gap detector. It makes no claim about live TTS speed, audible prosody or
physical speaker acoustics. Actual TTS calls remain gated on the coordinated
Windows-reviewed window.

## GX10-2 Phase 1 offline qualification

Status: **READY_FOR_WINDOWS_REVIEW.** This is offline preparation only. It made
no live model or TTS call, changed no service or production configuration, and
did not restart any process. The canonical starting point is `46c57a26`; the
unpublished Task65 Room Blue work remains unrelated and untouched.

One bounded entry exercised the production `RunEngine`, tool loop,
`VoiceSession`, `ClauseCutter`, TTS framing, and software playback parser through
15 focused synthetic-session controls. Coverage includes short and multi-clause
ordered delivery, cancellation during generation and TTS, barge cancellation
at software playback, final delivery, tool preamble/result ordering, tool
watchdog cleanup, PCM framing, and resampler carry. The production
`Qwen3TtsEngine` separately issued its exact speech request through
`httpx.MockTransport`; the response traversed its PCM16 carry logic without a
network call.

The fixture oracle uses Cedar's current locker `23` and owner `Mira`. It does
not use the invalid badge-color oracle. An independent sequence oracle accepted
an ordered positive trace and rejected deliberate duplicate text, PCM before
`audio.start`, audio after cancellation, and multiple terminal states.

The qualification ran under a 512 MiB virtual-memory ceiling with BLAS thread
pools set to one. Both focused correction cycles are consumed. The complete
receipt is `bench/66/gx10-2/evidence/offline-report.json`; the future supervised
window argv is rendered without execution in
`bench/66/gx10-2/evidence/supervisor-dry-run.json`.

This phase establishes isolated wiring and cleanup behavior. Mock HTTP and
synthetic PCM do not establish live TTS latency, audio continuity, physical
speaker acoustics, or a rollout result. Actual PCM sample-clock gap measurement
and any reversible pacing configuration change remain gated on Windows review
and a concrete Phase 2 window.
