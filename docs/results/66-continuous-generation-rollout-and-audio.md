# Task 66: continuous generation rollout and audio-gap measurement

## GX10-2 closeout: blocked after bounded correction

Status: **BLOCKED_AFTER_BOUNDED_CORRECTION. No live work is qualified.** The
`READY_FOR_PHASE2_WINDOW_REVIEW` claim published in `6d45a8e9` is withdrawn.
That package fed fixed answer text directly to `VoiceSession`, fabricated the
hold by waiting for TTS bytes, never drove `RunEngine`, its model requests or
tool loop, and never sent the fixture history. Its relative-sleep sink also
missed partial-buffer starvation, treated nonzero sample values as availability,
and ran a synthetic delayed-chunk assertion in the live path. The cross-box
supervisor has been removed: GX1 owns live supervision and recovery; GX2 owns
only its TTS service and local telemetry.

The bounded correction replaced the entry with the intended private production
chain:

```text
full fixture HistorySource -> ContextAssembler -> ModelGateway ->
RunEngine/tool loop -> Hub/RunObservers -> VoiceSession/ClauseCutter ->
Qwen3TtsEngine -> AudioService._on_pcm -> LinearResampler ->
SpeakerBuffer -> private absolute-deadline 16 kHz sample clock
```

Only the generation and TTS HTTP peers were mocked. The sample clock now uses
sample availability, counts initial and partial-block deficits, advances on
absolute playback deadlines, and treats queued zero-valued PCM as available
intended silence. The TTS/model dispatch ledger is fsynced before forwarding.
The fixture facts are current locker `23` and owner `Mira`; the complete public
history was present in the generation request.

The one permitted corrected qualification attempt ran at
`2026-09-22T21:41:04Z` under the 512 MiB virtual-memory ceiling and one-thread
BLAS settings:

```text
scratch=/dev/shm/task66-gx2-correction-1790113264
ulimit -v 524288
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
NUMEXPR_NUM_THREADS=1 TASK66_OFFLINE_LIVE=1 \
.venv/bin/python bench/66/gx10-2/live_entry.py \
  --offline --output $scratch/report.json --scratch $scratch/scratch
```

It failed on the first scheduled arm,
`pair-01-pos-1-hold-short`. The production run reached `FINAL`, but the durable
ledger recorded one generation POST instead of the required request 1 plus
continuation. Three TTS POSTs synthesized the head, owner clause, and the
explicit text `Discard this generated tail.` The hold witness assertion failed
with exit code 1. This failure is retained and is not replaced with a success.
The exact receipt is
`bench/66/gx10-2/evidence/exact-offline-report.json`; its pre-dispatch record is
`bench/66/gx10-2/evidence/correction-dispatch-tickets.jsonl`.

The immediate missing seam is the production `speech_progress=PROGRESS.get`
injection on the private `RunEngine`. `RunObservers` owns that progress object,
but the correction did not hand its registry lookup to the engine, so
`first_clause_hold` degraded to the one-request path. Because Ryan set the stop
point at this attempt's outcome, no second repair or retest was made. The tool,
cancellation, timeout and synthetic timing controls were not reached, and the
12-arm comparison did not run.

The attempt made one mocked generation POST, three mocked TTS POSTs, one mocked
TTS health GET and zero tokenizer POSTs. It made no live call, changed no
configuration or service, and restarted nothing. Tmpfs held 428 KiB total;
the 76,800-byte synthetic PCM capture remains outside Git. GX2 closeout readback
found `tts-qwen3-vc.service` active/running at PID 4037697 and
`stt-nemo-speech.service` active/running at PID 3048135, with their pre-existing
start timestamps unchanged.

The exact failed source hashes and the remaining work are frozen in
`bench/66/gx10-2/manifest.json`. The next session must wire the progress seam,
then obtain a complete offline pass with request1/continuation witnesses,
honest fixture tool execution, real generation/TTS/playback cancellation,
whole-request timeout cleanup, truncation/cutoff records, and separate positive
and delayed synthetic instrument controls. GX1 must independently own and dry
run the eventual live supervisor. Until those pass and Windows reviews the new
package, Phase 2 and the reversible rollout remain blocked.
