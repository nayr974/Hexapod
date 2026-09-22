# Task 59: qualify the larger prefill and sequence budgets

Box: gx10-1. Planning coordinates; gx10-2 has authored the reviewed helper.
Results: docs/results/59-prefill-and-sequence-budget.md. Small evidence under
bench/59/gx10-1. The earlier preparation record remains
docs/results/model-performance-d9d10-gx10-1.md.

## Authorized scope

Ryan approved execution of the optimization plan and, on 2026-09-22, granted
standing permission to commit and push Hexapod work. This brief qualifies the
already prepared stopped candidate in one announced engine outage. No model,
precision, context/history, recall, personality or perception reduction.
No MTP patch, new build, extraction, model download or fresh runtime staging.

Preserve the current live engine as the rollback container. Change only
max-num-seqs 4 to 8, max-num-batched-tokens 2048 to 8192, and capture sizes
1..4 to 1..8. Immutable image reference and initial restart=no are the recorded
qualification controls. Use the reviewed OomKillDisable null/false comparison;
do not normalize any additional drift. Re-read the actual boot block afterward.

## Prerequisites and sequence

1. Commit/push the reviewed helpers, Task 57 changes and required evidence.
   Verify tested source identities and clean brain/tests with all writers
   stopped. Row-key lint and final integrated offline suite must pass. Record
   live/slow test exclusions explicitly; do not claim hardware coverage.
2. Publish Task 57 A and passive D first, with voice admission disabled and
   warm max passes set to 1. Preserve all other live env values with a parser,
   never source or print the secret-bearing file. Record the exact revision,
   unit-install/no-op decision, effective unit state, quiet gate and health.
   This deliberately stages the combined source using independent rollback
   controls. No production speed improvement is inferred from deployment.
3. Before the announced engine outage, verify the retained candidate and
   original private plan/receipt through check-stopped. Recheck source and
   mounted-file identity. Read no nonterminal run, no engine-side ERROR since
   the current SERVE line, and /v1/models 200 together with the clean-tree and
   writer checks immediately before the stop. Stop the brain through its unit
   to avoid requests during the engine replacement; record other local
   producers and hold them only if needed, preserving restoration state.
4. Follow deploy/model-performance-d9d10/OPERATIONAL.md using the actual
   qualified receipt paths. Retain and rename the old container, give the
   candidate its canonical name, and launch the reviewed boot actor in its
   independent systemd user SERVICE. No operational step may live only in a
   harness watcher. The actor owns watchdog launch, readiness, restart-policy
   application/readback and failure-stop. Read its log at most a minute after
   dispatch and at least once per minute until completion, within its ceiling.
5. Before restoring brain traffic, verify actual block/KV pool, effective argv,
   image/model/revision, memory and pressure, loopback listeners, watchdog,
   restart policy and clean post-SERVE engine state. Preserve the brain's block
   pin only if it matches; resolve it explicitly otherwise. No history shrink.
   Use bounded known text-only independent-session correctness checks: simple
   arithmetic, factual response, and summary of a supplied short paragraph.
   At most one request per shape, no robot session or Pi speech. These are
   sanity checks, not proof of conversation quality or latency improvement.
6. Restore stopped producers and the brain through their units. Enable Task
   57 C in its own announced brain restart first, verify health and admission
   diagnostics, then enable B's max-passes=3 in its own restart after the same
   publish gates. Keep engine identity and context pins explicit at each step.
   Record startup/reseal warm pass rows, cached/uncached tokens and unknown or
   cap-limited outcomes honestly. Never force a conversation into Ryan's session.

## Acceptance and rollback

Keep the candidate only if it serves the known shapes without errors, preserves
the intended settings and available useful context, passes memory/watchdog/
listener checks, and restores brain readiness. A failed boot, correctness check,
unexpected setting, or repeatable latency regression triggers the retained
baseline rollback through the documented separate rollback SERVICE. That actor
owns start, watcher and policy handling together. Restore brain env/pin and
producer states to their recorded baseline. No force-push, destructive git
reset, pattern kill or deletion of existing models/caches.

Record measurements with command, time, software identities and exclusions.
Observe naturally occurring ordinary turns separately by session/request and
report matched context/load limitations. No broad benchmark, controlled collision
or live robot replay is authorized by this brief. If there are no new user turns,
state that conversational latency, speech continuity and quality remain unmeasured;
do not hold the robot offline while waiting for them. The next-hour observational
review is a follow-up, not a prerequisite to restoring service.

Sweep existing results for current-argv claims and add dated corrections beside
claims invalidated by this change. Keep historical observations intact. Commit
and push the final results, measured identities, gate/rollback outcome and serving
state. Private captures/receipts remain local; publish only paths/hashes and
sanitized evidence. No individual evidence file over 5 MB.

## Constraints carried into execution

Own box only. No docker exec on the live engine, no bulk NVMe writes while it
serves, no third-party clone changes. Tmpfs for sizeable temporary work; small
text only in scratch, with final du. Exact image files only, size-first to tmpfs
if an unexpected read is needed. Secrets parsed without execution or printing.
Servers bind the explicit consumer address. Stop supervised work through units;
identify unsupervised processes by their own PID, never a pattern. Detached jobs
use a separate systemd user SERVICE/cgroup, bounded log/time and scheduled reads.
Never uv sync --all-extras, install dependencies or change system/security/power
settings. Do not inject tests into the robot's live conversation.
