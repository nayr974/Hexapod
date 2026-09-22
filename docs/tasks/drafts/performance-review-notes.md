# Planning review notes for the performance work

## Part A review

Reviewed gx10-1's uncommitted diff and test file directly over SSH after the
app's thread reader returned empty execution items. The actual task logs and
results file contain completed work. Treat remote task status alone as neither
proof of execution nor proof of non-execution; read the saved results.

The change adds `req.thinking` to the existing truthy-budget condition in
`gateway._body`. This matches the existing comment and preserves the enabled
case, including None/zero omission. The new test exercises both streaming and
completion request types with thinking on/off and configured nonzero budgets.
No review issue found in this bounded change. Whole-tree validation and live
measurement remain prerequisites; targeted passing tests do not prove speedup.

## Part E investigation: check the premise before implementation

Local source inspection narrows the tokenization hypothesis:

- `context/tokenizer.py:tier_a_counter` performs synchronous HTTP tokenization.
  Its `_post` creates and closes an httpx.Client for each request. Reusing a
  client during one alignment might remove setup overhead without implementing
  a second tokenizer, but its cost has not been measured.
- `app.py:reseal_history` invokes alignment through `asyncio.to_thread` and
  already records `align_ms`. `context/assembly.py` schedules history reseals
  through a callback. These sites do not establish that every ordinary turn
  synchronously waits on `/tokenize`.
- The counter calibrates a system-plus-empty-user fallback and deliberately
  excludes tools from that calibration, while keeping tools in real counts.
  Thinking flags and generation-prompt options also matter. A local tokenizer
  must match those semantics, not just raw token counts on plain text.

For Part E, first establish which awaited call actually holds a real turn.
Compare ordinary turns with reseal/fold turns. If tokenization is off-path,
target reseal overhead separately and do not claim the engine-TTFT residual is
all tokenizer cost. If repeated client construction dominates alignment,
benchmark bounded client reuse before adding a local tokenizer dependency.
Preserve full useful context and exact count semantics in either case.

## Warm-loop review checks

The existing app has release callbacks and per-session deferred warm records.
The new onset valve must compose with them rather than create an independent
queue with different drop/resume behavior. In particular:

- A turn can arrive between admission, tokenization, and each warm pass.
- An onset that never becomes an admitted turn must still release pending work.
- A fallback request changes shape; its cache readings must not be compared
  as another pass over the identical prefix.
- Missing terminal usage after an abort is unknown, not zero or convergence.
- Background work must resume; keeping voice fast by starving the appraiser
  would violate the intelligence-preservation objective.

These are review criteria, not assertions that the new implementation fails.

## Review follow-through, 2026-09-22 06:25 UTC

Direct review found two defects during implementation: coupling onset snapshot
failure to known voice-run admission, and reporting success when a fallback
request was never sent after exhausting the repeat cap. The owner corrected
both and added regressions. Ordinary single-pass fallback remains available;
reseal repetition has a bounded rollback setting independent of warming itself.
Final acceptance remains pending the owner's validation record.

The gx10-2 D9/D10 preparation now has a smaller proposed operational route:
capture the owning engine's configuration, retain its existing module mounts,
and change only sequence/batch/capture arguments. The author's generator checks
found identical module bytes across the two profiles. Reviewed fixture checks
cover complete candidate configuration comparison, unknown-field loss,
unexpected environment overrides, watcher launch/loss, listener exposure,
restart-policy readback and a lost Docker start response. These checks do not
establish a real Docker round trip or successful boot. The earlier launcher
patch's staging path is not needed for this experiment.

Brain offline validation still has failures at this timestamp: a default-bound
reader bypassed a test monkeypatch, and perception timing checks failed. The
owner is correcting isolation and investigating timing without relaxing the
thresholds. No inference comparison or production publish is accepted yet.

Publication requires a concrete reviewed change set and explicit permission
for the necessary commit: current instructions prohibit state-changing git,
while the repository requires a clean named revision for a brain restart.
Do not bypass this conflict with a dirty-tree publish.

### Final brain validation, 06:41 UTC

The owner completed the final integrated offline suite successfully with
isolated runtime/temp paths, the installed perception overlay and one OpenCV
thread. Timing thresholds were unchanged; no source changes followed the
settled review inventory. Exact invocation, results, exclusions and source-hash
verification are recorded in `docs/results/57-brain-side-seconds.md`.

A.3 stopped on ambient engine load; its retained sample is insufficient to
establish any speed gain. No production comparison or deployment is claimed.

The first real stopped-candidate round trip exposed exactly one field:
HostConfig.OomKillDisable was null on the source and false on the candidate.
The unchanged guard rejected/deleted the candidate; source and mounted-file
checks stayed clean. The author is qualifying a field-specific comparison
normalization, with true/missing/other drift still rejected. Raw captured
source fingerprints remain unchanged. Operational qualification is pending.

### Stopped-candidate qualification passed, 06:46 UTC

After the reviewed field-specific correction and author regression checks,
gx10-1 created and verified a stopped candidate against the original captured
plan. Docker readback showed only the intended sequence/batch/capture changes
plus the documented immutable image reference and initial restart policy.
Source identity and mounted-file receipts remained unchanged. Exact commands,
candidate identity and remaining boot gates are in
`docs/results/model-performance-d9d10-gx10-1.md`.

The candidate has never started. Brain changes remain uncommitted and not live.
The next action requires explicit commit permission under the current AGENTS
instructions, followed by the existing publish/window gates. No speed gain is
established by code tests or stopped-container comparison.

### Standing git authorization, 2026-09-22

Ryan explicitly granted ongoing permission to commit and push to Hexapod.
The earlier pending-commit statements above describe historical gates, now
resolved. Publication still requires the tested clean revision, stopped
writers, current quiet gate and the announced rollout. Task 59 records the
engine sequence and rollback; Task 57 remains the brain implementation record.

### Live rollout and follow-up, 2026-09-22 07:26 UTC

Task 59's new engine served at 07:16:06Z. Its intended argv, immutable model and
image, block1600, memory/watchdog, listener and restart-policy checks passed.
The old engine remains stopped for rollback. The small text sanity checks passed
and brain/perception service was restored. C then B were enabled through separate
gated brain restarts. B reached stable cache readings on its matching final
prompts; the uncached partial tail is not reported as cached. See the owner
results and per-request evidence for exact values, timestamps and limitations.

No natural speech has yet demonstrated production collision prevention or a
latency/quality gain. A one-time observational heartbeat, named "Review Hexapod
rollout performance", is scheduled for about one hour after this close-out. It
uses ordinary-turn logs, records sample/coverage limitations, and makes no
runtime changes or injected turns. It pauses itself after that follow-up and
notifies only on meaningful findings. The broad optimization goal is not
declared empirically achieved merely because deployment succeeded.
