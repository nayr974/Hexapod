# Task 61: measure remaining overhead without reducing intelligence

Box: gx10-1. Results: `docs/results/61-overhead-and-admission-benchmarks.md`.
Small scripts, frozen manifests and evidence: `bench/61/gx10-1/`.
Ryan requested continued benchmarking on 2026-09-22. Use Sol for this task.
Task 62 on GX2 supplies an offline-qualified tokenizer transport experiment.
Planning coordinates publication and windows. This is benchmark work, not a
production source/environment change or a model/engine swap.

## Reconcile before starting

Task 60 is complete at main705ab6ac. Its GX1 author hit model capacity after
restoration and before publication; planning published exact copied artifacts.
Preserve unrelated files. Compare pending task-authored files with incoming
blobs, archive exact overlapping author copies to tmpfs, then safely fast-forward.
Do not include untracked private qualification receipts or the old A-read3 file.
Production engine7908ecbe is batch8192/seq8, StartedAt08:49:14.56790595Z and
SERVE08:57:55.615063068Z in the last receipt; discover current state afresh.

## A: tokenizer and assembly overhead

Use Task62's author-run prototype. Compare fresh HTTP client per tokenize POST
against scoped client reuse with otherwise identical requests and existing
calibration/fallback behavior. Frozen coherent Task60 contexts, tools/thinking
variants and boundary-sensitive text; verify every returned token count and
request body. Establish equal output before considering time. Measure cold setup
and steady calls separately, wall/CPU time and actual number of HTTP calls.
Profile the real isolated brain assembly/reseal path to locate where that cost
is paid: ordinary turn assembly versus off-event-loop alignment. Do not claim
turn latency savings from off-path tokenization microbenchmarks. Preserve full
bootstrap/history/tool semantics. No local tokenizer installation in this task.

## B: corrected prospective thinking-budget protocol

Task60 excluded budget pairs because the final two preparatory warms differed.
Do not reinterpret those old pairs. Freeze v2 before generation: one identical
reference prompt per ordinary/fixed-continuation profile; establish stable
request-local cached counts with a bounded warm cap (up to10 passes/profile).
Then alternate budget21 present versus absent, thinking off, six paired repeats
per profile. Both arms use the identical warmed prompt; equality of measured
prompt/cached counts and uncontaminated load is required. If cache grows again,
exclude that pair; do not retry. Count all preparations against the ceiling.
Use explicit deterministic decoding and terminal completion validation, keep
the Task60 quality oracle and outputs. A null result is a useful result.

## C: controlled private onset/admission

Compare protection enabled/disabled in separate private Brain/RunEngine/MindLoop
instances with their own store/onset/runtime directory. Start with offline
sequence controls for onset during an accepted stream, foreground arrival while
warm/appraiser are due, and deferred work draining afterward. For real-engine
integration, at most one background request and one foreground at once; no flood.
Use known text-only production body shapes and a fixed onset schedule. Record
HTTP send, server acceptance evidence when available, local cancellation, real
engine running/waiting counters and foreground completion. If accepted prefill
cancellation cannot be established, label exactly what was tested and why.
Never infer it from an event set before the HTTP send. Freeze six balanced pairs
with total request/timeout bounds before execution; retain interrupted/failing
cases and deferred-work outcomes. Do not starve or discard useful background
work merely to improve the foreground number.

Prospective allocation correction, 2026-09-22, before any C live request:
Task63's offline lifecycle exposed replacement warming omitted from its first
schedule. A full arm can use six generation POSTs: initial warm, foreground,
up to three replacement-warm passes, and appraisal. Six pairs plus one expiry
case therefore plan at most73. Allocate C at most90 generation POSTs from the
existing200 aggregate ceiling, retaining20 tokenizer POSTs and10 measured
minutes. A/B's generation allocation80 plus C90 remains within200; no global
limit increases. Preserve the original understated schedule as a failed control.
Do not drop warming or deferred work to recover the old60 suballocation.

Before first C generation, freeze the real onset-to-foreground-submission delay
at3.0 seconds in both arms, representing a fixed simulated utterance without
audio. The initial100 ms offline sequence establishes cancellation ordering
but may place both aborts inside the same long prefill chunk. Qualify the3-second
sequence offline as well. Record submission jitter and HTTP-dispatch delay
separately; neither is first-content latency. Use fresh matched cold prefixes
while retaining the entire public bootstrap/history, and label these results
as controlled cold-prefix competition rather than ordinary conversation medians.

## Optional within the same declared ceiling: continuation architecture

After A-C, if the actual production first-clause-hold path can be exercised in
isolation without audio services, compare it with continuous generation using
fixed reference cases and the same deterministic simulated playback delay.
Use the production cutter/continuation logic, not a replacement regex. Measure
first clause, terminal time, repeated prefill and discarded generation; validate
short answers, tool boundary, cancellation and terminal-state delivery offline.
These are text-path measurements with a simulated hold, not speaker latency or
prosody evidence. If this needs new architecture rather than a benchmark adapter,
record a concrete next brief instead of modifying production opportunistically.

## Bounds, isolation and window

Freeze the actual schedule and an aggregate ceiling before any live request:
at most250 tokenize POSTs and200 generation POSTs across all Task61 parts,
including calibration, warm, probes, failures, cancellations and deferred work;
at most35 minutes of measured work, plus bounded restoration. No automatic
retry-to-success. Per-request wall deadline60s. Existing API text/tool modalities
only, no malformed real-engine or multimodal shapes. Tokenize error/fallback
cases are offline first. Stop on production onset/activity, boot changes, engine
errors, or Task60's margin: available<4GiB OR (free<2.5GiB AND available<11GiB).
Keep per-second free/available/PSI traces and exact metric-name matching.

Prepare one concrete producer-hold window with Task60's reviewed restoration
pattern if ambient load would prevent comparisons. Planning announces it before
execution. No engine boot or watchdog threshold change. Same-call current
three-clause gate, expected tested HEAD, clean brain/tests including untracked,
stopped writers, unit-install/no-op and effective unit readback. Run critical
work in an independent systemd user SERVICE/cgroup, direct existing interpreter,
logs, memory/time ceilings, child termination/reaping and independent ExecStopPost
restoration. Attempt all original producer restorations even if one fails.
Read progress at least once/minute. No broad offline suite beside the serving
engine: production source is unchanged, so the prior full result applies; run
only bounded new harness checks with explicit memory ceiling and failing controls.

Own GX1 only. No Pi speech/motion, robot session, production onset/store writes,
STT/TTS calls, real external tool actions, docker exec, bulk NVMe writes,
third-party clone edits, dependency installs, model/cache deletion, secret output
or system/security/power changes. Tmpfs for sizable scratch; small text in bench
with final du. Servers loopback only. Units through units, processes identified
by their own PID, never patterns. No uncommitted source deployment or hidden
quality/context reduction. Git commit/push of reviewed intended work authorized;
serialize with planning/GX2, preserve private/unrelated files.

## Record and acceptance

Deliver actual runs, not just a harness or proposal. Record source/fixture/body
hashes, command, UTC, engine/model/revision/boot, software versions, load, token
counts, every exclusion and the query for counts. Report paired deltas separately
per scenario/profile; do not pool unrelated paths or infer a stable p95 from a
small sample. For C distinguish functional admission from latency under accepted
prefill. For A distinguish isolated HTTP setup from end-to-end turn savings.
Preserve quality assertions and saved outputs; use the same blinded rubric if
answers change. Report nulls, failures, remaining limits and final serving state.
Publish results and reusable scripts; no production optimization is selected
until its measured benefit and correctness have been reviewed.
