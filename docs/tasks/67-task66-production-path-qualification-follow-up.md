# Task 67: finish Task66 production-path qualification

Resume Task66 from the blocked GX10-2 receipt at
`bench/66/gx10-2/evidence/exact-offline-report.json`. Preserve all unrelated
Task55/Task65 work and the canonical Task65 result at `46c57a26`. MTP remains
out of scope.

On GX10-2, first wire the private `RunEngine` with the same
`speech_progress=PROGRESS.get` lookup used by production after `RunObservers`
has acquired the session. Run one focused offline entry under 512 MiB and
single-thread BLAS. Require every hold arm to show request 1 and a continuation,
with the discardable mock tail absent from stored/spoken text. Keep the fixed
six-pair schedule, complete public locker-23/owner-Mira history, temperature
zero, and all dispatch ceilings.

The same entry must reach and retain: an honest read-only fixture tool call and
result; cancellation during generation, TTS and buffered playback; no PCM after
cancel and an explicit cutoff; a whole-request timeout enclosing setup,
generation, TTS and drain; final-after-last-audio ordering; no orphan tasks;
and separate offline-only positive continuity and injected-delay timing
controls. The absolute-deadline sink must measure sample availability, including
initial and partial-block starvation, while queued zero PCM remains intended
silence. Failures stay failures and every attempted generation, tokenizer and
TTS dispatch is fsynced before forwarding.

Do not run live calls or modify services until Windows reviews a complete new
offline receipt and announces a window. GX1 owns the live systemd supervisor,
restoration, model calls and post-change verification. GX2 publishes only the
reviewed payload interface plus local TTS identity/load telemetry. Remove no
newer result, make no cross-box change, and publish only intended task paths.
