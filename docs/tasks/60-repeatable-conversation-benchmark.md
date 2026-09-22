# Task 60: repeatable conversation performance and quality

Box: gx10-1. Planning reviews and coordinates. Results:
`docs/results/60-repeatable-conversation-benchmark.md`; small sanitized evidence
and executable harness under `bench/60/gx10-1/`.

Ryan explicitly requested on 2026-09-22: run a consistent set of test
conversations against the model changes; normal conversation and his interaction
are not the test harness. This supersedes the natural-turn-only measurement
restrictions in Tasks 57/59 and the draft performance plan for this task.
Standing Hexapod commit/push permission applies. No quality or context cuts.

## Deliverable and sequence

1. Build and execute a versioned fixed suite, independent of the live robot
   session, with synthetic public fixtures, explicit expected facts/behaviors,
   stable scenario IDs and fixture hashes. Reuse the production request builder,
   system/personality and tool schemas where practical; record every deviation.
   Cover multi-turn remembered facts, corrected facts, reference resolution,
   constrained reasoning, supplied-document synthesis, an unanswerable question,
   and a tool selection plus a supplied tool result. No real tool side effects.
   Include useful coherent history at ordinary production length (roughly
   16-20k tokens), and a longer history case, with facts spread through it;
   filler-only context is not a quality test. Do not truncate to earn speed.
2. Freeze inputs before timing. For paired performance comparisons replay exact
   reference transcripts so differing generated answers cannot change the next
   prompt. Separately run a generated-history conversation track for coherence.
   Explicit deterministic decoding settings, output caps adequate for the task,
   and truncation classified as failure/incomplete. Save outputs and rubrics.
3. Validate offline: wrong fact, missing answer, empty stream, malformed tool
   arguments, truncated completion and deliberately bad timing/cache rows must
   fail their checkers. Avoid synonym-fragile quality claims: report exact
   objective assertions separately from a blinded rubric review of outputs.
   Model grading is optional and never the sole correctness oracle.
4. Execute on the current engine: balanced/interleaved paired thinking-budget
   present/absent arms, one versus up-to-three warm passes with fresh unique
   prefix namespaces per pair, and warm/reseal cases. Match prompt tokens and
   starting cache state; log request-local cached tokens, not only metrics.
   Use at least six paired repeats of the fixed performance cases, bounded
   by an explicit total request/time ceiling written before execution.
   Unknown usage and load-contaminated rows stay visible and out of matched
   estimates. Do not retry until a preferred result appears.
5. Exercise actual brain admission/warm behavior through an isolated in-process
   production harness with its own store, runtime directory and synthetic onset
   source. No writes to production onset, session, health or ledger. Schedule
   reproducible warm/appraiser-versus-turn sequences; verify held/aborted work
   resumes. Start with offline real-component sequence coverage, then bounded
   text-only real-engine integration if isolation is demonstrated. Direct HTTP
   emulation alone cannot establish that the brain's protection works.
6. For the combined batch2048/seq4 versus batch8192/seq8 comparison, prepare an
   exact repeat of the same frozen suite on the retained baseline and current
   engine. Use Task 59's reviewed supervised swap/rollback protocol, no rebuild.
   Send planning the concrete tested run manifest and outage/restore sequence
   before swapping so planning can announce it. Restore the current candidate
   and all original producers after measurement, including on failure. Do not
   claim this engine comparison from budget-field toggles on one engine.

## Isolation and bounds

No Pi speech, physical motion, robot-session requests or replay into Ryan's
history. No STT/TTS calls or work on gx10-2 in this scope. Ordinary text/tools
only; no new multimodal payload or malformed real-engine request. Mock external
tools locally. Own GX1 only; no docker exec, third-party clone edits, dependency
installs, model/cache deletion, bulk NVMe writes or system/security/power changes.
Tmpfs for sizable temporary files; small text in scratch with final du.
Secrets parsed without execution or output. Servers loopback only.

Before running, record exact request ceiling, timeouts and load exclusion rule.
Use one foreground generation at a time except the specifically bounded
collision scenario (at most one background plus one foreground). Check actual
live run state and engine health before admission; if user activity starts,
cancel benchmark requests and record interruption. If ambient producers prevent
matched testing, prepare a bounded announced service hold window with automatic
restoration rather than requiring Ryan to converse or silently retrying forever.
All service holds/swaps require Task 59's clean revision, stopped writers,
unit-install/no-op, effective unit readback and same-call three-clause gate.
Supervised units are stopped through units; never pattern kill. Critical run,
restoration, watchdog and policy handling live in an independent systemd user
SERVICE/cgroup, with log, memory/time ceiling and scheduled progress reads.

## Report and acceptance

Report request-1 and continuation separately where the production two-request
path is exercised; a single direct completion is explicitly labeled as such.
Record first content token, first releasable clause, completion, output tokens,
decode rate, prompt/cache counts, warm cost, overlaps, deferred-work completion
and errors. No text timing is called first heard audio or acoustic continuity.
Save commands, UTC, source/fixture/model/image/revision/boot identities, actual
argv/block/KV, load trace, all outputs, exclusions and query used for every count.
Summarize paired absolute/delta timings with uncertainty; no stable p95 claim
from a small sample. Keep quality scores per scenario and paired failures.

The deliverable is measured results, not just a test plan or offline pass.
Inconclusive improvements remain inconclusive. If an arm cannot run, finish
all runnable arms and record the precise blocker; do not substitute natural
conversation. Publish the reusable suite and results, preserving unrelated files.
