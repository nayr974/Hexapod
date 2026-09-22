# Task 63: qualify the private admission benchmark adapter

Box: gx10-2. Use Sol. This is offline authoring for Task61 C, coordinated by
planning; GX1 alone executes any later real-engine measurement. Results belong
in `docs/results/63-private-admission-benchmark-adapter.md`, code and bounded
offline evidence in `bench/63/gx10-2/`.

## Goal

Provide an author-run adapter exercising the real Brain, ModelGateway,
RunEngine, VoiceAdmission and MindLoop lifecycle. Task61's initial C prototype
bypassed foreground admission and merely labelled a hold toggle as a drain;
it was rejected before live execution. Use the proven private setup from
`bench/60/gx10-1/isolated.py` and fix its acceptance instrumentation, rather
than building a replacement foreground path.

## Required sequence

- Use a private tmpfs Store, OnsetWriter, runtime directory and synthetic
  session, with full public Task60 bootstrap/history. Never start Brain's
  lifespan. Preserve production context settings and record any fixture-only
  deviation; do not collapse the full transcript into one clipped turn.
- Wrap the real gateway transport and forward unchanged HTTP bodies. In
  offline mode use a controlled mock streaming transport, with separate
  witnesses for send, HTTP headers, server-acceptance simulation, first
  content and cancellation. Simulated acceptance is not engine evidence.
- Run the background through `Brain.warm_prefix` and the foreground through
  `RunEngine.submit`. Disable only VoiceAdmission in the comparison arm;
  preserve RunEngine's existing foreground-time `abort_ambient` in both arms.
- Fire onset after the acceptance witness but before first content; use the
  same fixed 100 ms onset-to-foreground delay in both arms. Record event stamps,
  actual abort/cancellation, foreground terminal store state and correct output.
- Wire the real MindLoop admission/ambient hold callbacks. Invoke actual due
  appraisal while held and after release; verify its successful counter/output,
  not merely `held()` changing. A foreground-dropped obsolete warm is recorded
  as dropped; require a replacement post-turn warm to complete. Separately
  exercise onset expiry without a foreground and original warm resuming once.
- Close all gateway/engine resources, tasks, store and onset writer in finally,
  including failures and timeouts. Restore the previous global writer binding.
- Exercise deliberately failing controls: false acceptance before send,
  foreground ERROR/incomplete output, quality mismatch, missing deferred work,
  and onset before the intended acceptance boundary. The successful path and
  negative assertions must share the same checker.

## Handoff design

Make the lifecycle reusable by a GX1 runner that supplies real transport,
acceptance observations, metrics and safety guards. Do not claim a real
accepted-prefill cancellation from offline events. For eventual real runs,
HTTP200 plus a running-counter transition while otherwise idle is bounded
acceptance evidence; record whether first content already arrived. Preserve
partial evidence on cancellation, when terminal usage may legitimately be absent.
Count every actual POST at dispatch, including failed/cancelled/background and
replacement calls. The proposed GX1 schedule remains six balanced pairs,
at most one background plus one foreground, at most60 generation POSTs,
20 tokenizer POSTs and10 measured minutes within Task61's aggregate ceilings.
Print a dry-run schedule and exact worst-case request accounting; if these
bounds cannot accommodate the real sequence, report that before any handoff.

## Limits and publication

GX2 own checkout only: no network model calls, services, engine boots, Pi/audio,
external tools, cross-box commands, dependency installs, system/security/power
changes, secret reads/output or third-party clone edits. Use the existing venv
with a 512 MiB memory ceiling and bounded command wall time, sizeable scratch
on tmpfs, only small public fixtures/receipts in Git. No broad test suite.
This is benchmark code only; no production source edits. Run the adapter's
offline mode and dry run as author, record exact commands, source/fixture
hashes, UTC, versions, failures and successful evidence. No artifact over5MiB.
Report readiness to planning for review and serialize publication; standing
Hexapod commit/push authorization applies to reviewed intended files.

## Prospective request-allocation correction, 2026-09-22

The author-run lifecycle showed that replacement warming takes multiple POSTs.
The initial four-per-arm schedule was wrong. Budget initial warm plus foreground
plus up to three replacement-warm passes plus appraisal: six per arm,73 across
six pairs and one expiry case. Planning reallocates C to at most90 generation
POSTs within Task61's unchanged200 aggregate ceiling, before any live C request.
The20-tokenizer and10-minute limits remain. Record the old60-subcap refusal and
the new allocation explicitly; do not remove useful warm passes to make the
old accounting pass. The dry run must derive its worst case from the configured
warm-pass cap and include all other possible dispatches, not just the observed
mock path.

## Prospective live onset timing, before first C generation

Expose the onset-to-foreground-submission delay as a parameter and qualify
3.0 seconds offline for the eventual live comparison. Keep the100 ms functional
control, but the live arms both use3.0 seconds as a fixed simulated utterance;
otherwise both cancellations may occur within the same long prefill chunk.
Check actual submission timing against the selected delay and record subsequent
HTTP-dispatch delay separately. The request and10-minute ceilings do not change.
Provide a narrow optional prefix nonce seam before the first cache block,
preserving the entire frozen bootstrap/history in the assembled request, so
GX1 can create matched cold-prefix stress arms without modifying HTTP bodies
after assembly. Record this fixture-only prefix addition explicitly.
