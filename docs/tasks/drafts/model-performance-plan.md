# Model performance plan: preserve intelligence, remove avoidable waiting

Planning document, 2026-09-21. No worker dispatch or deployment is implied by
this file. Existing task 57 remains the implementation brief; reconcile this
plan with its recorded completion and any newer worker results before execution.

## Rollout status, 2026-09-22

Testing correction, 2026-09-22: Ryan has replaced reliance on natural turns
with Task 60's fixed, isolated conversation benchmark. That brief authorizes
bounded automated conversations and controlled comparisons without Ryan's
interaction or Pi speech. Its requirements replace the former natural-turn-only
measurement approach. The passive one-hour follow-up has been paused.
Quality is assessed with predefined assertions and output review; Ryan's
subjective feedback supplements testing and is not a prerequisite to it.

The first rollout is live on gx10-1: inactive thinking budgets are omitted;
the engine uses batch8192/seqs8; speech-onset admission protection is enabled;
startup/reseal warms repeat within a three-pass cap; block/model boot verification
is enabled. Task 59 contains the engine qualification and serving identities;
Task 57 records the separately published brain stages. Full configured context,
history limits and the chosen model/precision remain unchanged. At the initial
rollout, the KV pool decreased from 14.24 to 13.15 GiB; this does not change the
configured per-request
context limit, and eight slots do not imply eight simultaneous full-context turns.

The final offline suite and row-key lint passed, the stopped candidate and live
engine checks passed, and the bounded text sanity shapes succeeded. The final
repeat reached stable cache readings on matching prompts. Task 60 subsequently
ran a frozen text suite on both retained configurations. Fixed quality checks
passed on both; blinded conversation review found no difference on its small
sample. Repeated warming improved next-turn latency, at additional preparation
cost. The larger batch/sequence configuration was slower after one warm and
similar after three, with greater preparation cost. This does not establish a
general performance gain or a sequence-slot benefit. The thinking-budget
comparison remains inconclusive under its predeclared stability rule. Acoustic
continuity and accepted-prefill cancellation remain unmeasured. See Task 60's
results for exact timings, paired exclusions, boot identities and test limits.
Stages 2-4 remain contingent on the measured bottleneck and quality evidence.

Task 61 A/B follow-up, 2026-09-22: the corrected prospective budget protocol
reached the full eligible cache target before measuring either arm. It found
no material first-response latency benefit from omitting the budget; all measured
answers passed the fixed correctness oracle. Ordinary completion lengths varied
with JSON whitespace, so their total durations do not isolate decode speed.
Scoped tokenizer-client reuse preserved request bodies and counts and saved a
median paired 8.17 ms on the initial count. For steady counts, the median paired
saving across case means was 2.14 ms. The real assembly profile located these
HTTP calls in alignment/reseal preparation; ordinary assembly issued none.
This is a small preparation improvement, not an established turn-latency win.
No new production optimization was selected from these results.

Task 61 C, 2026-09-22: the qualified Task 63 private lifecycle reached the real
engine. Onset cancelled an accepted background stream about 23.76 ms later,
before any background content and before foreground submission. Deferred-work
replacement and appraisal completed. The foreground recalled the correct locker
number, but prefixed the required JSON with prose, failing the frozen strict
format oracle. The window stopped on that first arm; no matched pair completed,
so it establishes functional cancellation only, not a comparative latency gain.
The failed response and partial timings remain in results 61. Both producers
were restored, the engine boot/configuration was unchanged, and no optimization
was selected. Investigate the output-format failure and the production turn
wrapper's request shape before any subsequent comparison; freeze any revised
protocol prospectively, without relaxing this run's oracle or retrying it into
a pass. The onset lead was real elapsed time; private
expiry used a simulated clock and the appraisal hold used a callback seam,
without Pi audio. Acoustic continuity remains unmeasured.

During this effort the unchanged watchdog stopped the engine before live
benchmark admission. Container anonymous memory had grown while driver memory
was roughly flat; the owner of that growth remains unproven. An unchanged
recovery restored serving and watchdog protection. Results 61 preserves the
failure, recovery and successful isolated A/B run. Monitor serving headroom
during preparation as well as measurement; an active producer unit alone does
not establish that its model endpoint is available.

## Objective and constraints

Improve end-of-speech to first heard audio, continuation smoothness, and
worst-case conversational delays while preserving the chosen model's quality,
useful history, recall, personality, perception, and tool behavior.

Keep local-inference-lab/Qwen3.8-Flash-Next-NVFP4 @7c4f1bc1 as the baseline
checkpoint. Do not shorten context, disable useful faculties, or substitute a
smaller model merely to improve latency. Context reordering is an experiment
with semantic risks, not automatically a behavior-preserving optimization.

Sources: results 58 (latest recorded deployment), results 56 (older engine
comparison, not a benchmark of this runtime), results 54 (speech-onset holds
and aborts), results 51 (clause release), task 57 (brain work), and the planning
handoff's 2026-09-21 19:50Z instruction. Proposed benefits below are hypotheses.

## Ownership and initial reconciliation

- Windows: plan, review results, coordinate the two workers.
- gx10-1: its own live configuration, brain changes and production observations.
- gx10-2: its own isolated engine builds and stand-in tests; account for its
  live STT/TTS/Tier B before scheduling a test engine. No assumption that it
  has spare memory or that stopping Tier B leaves TTS running.
- Neither worker changes the other box. Do not start duplicate task-57 work.

First read both workers' current results and working-tree state. Record the
actual serving image, checkpoint/revision, argv, engine serve timestamp,
prefix block, brain pin, context/history settings, KV pool, restart policy,
watchdog state, and listeners. Task 58 boot 3 is only the last local record.
Reconcile the model lock and expose block/revision disagreement (57 D) before
using an engine identity as an experimental baseline.

## Measurement and acceptance

For subsequent changes, use Task 60's versioned synthetic conversations as the
repeatable baseline. Freeze fixture, request shape, decoding, cache preparation,
load exclusions and quality rubric before each comparison. Run independent
sessions without robot speech or user participation. Keep objective fact/tool
checks separate from blinded conversational review; retain failed and excluded
rows. Natural conversations may supply additional observations, but are never
a prerequisite to evaluating or completing a change. Revise inadequate protocols
prospectively, with a new version, rather than changing keep rules after results.

Task 60 exposed a deployment constraint during testing: the existing watchdog
can stop the engine on its combined free/available-memory trigger while no OOM
occurs. Do not repeat the broad offline suite beside the serving engine in this
effort. Use its completed unchanged-source result, and run bounded benchmark
checks with the recorded margin and memory trace. Preserve watchdog thresholds;
any redesign of its policy requires its own evidence and change review.

Use task 46's current instrumentation, checking its later corrections. Keep
one row per run with request 1 and continuation separately identified. Capture:

- End of speech to transcript final, engine request, first token, first clause,
  first audio sent, and first heard; never call a text-only run end-of-speech.
- Assembly/tokenization/recall time; prompt, cached and uncached tokens; queue,
  prefill and decode; per-token or inter-chunk timing when available.
- Warm pass/reseal identity, overlapping background requests, onset/abort
  stamps, completion status, audio gaps/underruns, engine and brain identities.
- MemAvailable, memory pressure, page-cache residency where relevant, and the
  engine's own counter deltas. Read load from the box actually doing the work.

Exercise fixed ordinary warm turns, first turns after reseal/fold, tool cases
and controlled private admission sequences. Task 60 supplies the current
authorized benchmark and window protocol. Never inject a benchmark into Ryan's
live session. Broader collision or replay experiments require a concrete brief
with their own bounds and restoration, rather than waiting for natural traffic.

Report absolute medians, worst observed values and sample sizes with the
queries and windows. Do not treat a small sample's p95 as a stable tail estimate,
pool request types, sum median segments, or add expected savings together.
An observation with differing load/context is not an isolated causal result.

Keep a change when its targeted mechanism is demonstrated and it improves the
targeted latency without a repeatable regression in speech continuity or
conversation quality. Review remembered facts, reference resolution, personality,
tool correctness, and visual grounding on comparable conversations. Ryan's
feedback supplements the repeatable quality checks; his participation is not
required to complete validation. Inconclusive means unmeasured, not a win.

## Stage 1: complete the existing inexpensive changes

1. **Thinking-budget field (57 A).** Omit it when thinking is off, retaining it
   when on. Test both directions and all construction sites; demonstrate the
   old failure. Use the brief's matched direct-engine request shape before and
   after on fixed independent test turns. The earlier recipe-stack saving is not a forecast
   for MiaAI. A brain publish is still needed; no engine boot is needed.
2. **Prefill budget and slots (D9/D10).** Retain the already ordered combined
   boot: 2,048 to 8,192 batched tokens, 4 to 8 sequences. Diff against LIVE argv,
   retaining other settings. Read block, KV and listeners again. Measure warm
   progress, voice queuing and decode gaps, not only throughput. Treat this as
   a combined configuration result; separate the knobs in later arms only if
   attribution is needed. A larger batch can worsen a collision, and eight
   slots do not reserve any for voice. Alignment may prevent the nominal
   fourfold budget increase from producing fourfold fewer passes.
3. **Reseal warming (57 B).** Repeat until cached tokens stop growing, with
   the existing three-pass cap and pass rows. Target the reusable full-block
   prefix, not the uncached partial tail. Reaching the cap while still growing
   is incomplete warming, not success. Do not promise that a second pass fills
   every prefix. Respect existing speech gates and keep the loop bounded.
4. **Voice admission protection (57 C).** Hold the warm, appraiser and
   proactive speech on onset and active voice runs; abort an in-flight warm.
   Test onset during a warm, voice between warm passes, fresh sockets with no
   bytes, and pending background work resuming after the turn. Record holds,
   aborts and deferred-work age so better voice latency does not conceal
   starving personality or perception. This is required before escalating
   warm volume. If Stage 1.2/1.3 worsens collisions, stop and take this protection
   before retaining the offending configuration.

Each brain part has its own validation and publish. Retain individual off
switches and the preceding known-good configuration.

## Stage 2: remove overhead without removing information

5. **Local or reusable tokenization (57 E).** Instrument assembly first.
   If tokenization is material, compare local token IDs and chat-template
   rendering against the serving engine for actual message/tool shapes.
   Include a deliberately wrong tokenizer/template as a failing control.
   Key caches by tokenizer/template revision and exact input; retain the
   engine path as fallback. Measure saved wall time and local CPU cost.
6. **Prefix stability audit.** Locate the first differing token between
   successive prompts. Identify unnecessary serialization/order churn and
   redundant recomputation. Preserve all useful information and its freshness.
   Any reordering of context gets a separate quality comparison and rollback;
   do not shrink history or remove recall as part of this step.

## Stage 3: optimize the first audible response

7. **First-clause release.** Read live cutter settings and the current TTS
   path first. Test one modest first-clause threshold change at a time.
   Compare time heard, pronunciation/prosody, and the gap to the next clause.
   Tool preambles must remain truthful and must not wait for tool completion
   when already safe to speak. Reject earlier sound bought with broken phrases
   or longer subsequent silence. Prompting for shorter openings is a separate
   behavior experiment, not bundled with the cutter change.
8. **Continuous generation versus first-clause hold.** Re-test the original
   contention premise now that TTS is on the second box. Preserve clause
   streaming while comparing one continuous generation with the current abort,
   hold, continuation path. First validate tool calls, cancellation/barge-in,
   terminal-state delivery, short replies and sustained playback in isolation.
   The expected target is continuation cost and smoothness; first-audio benefit
   is unproven. Keep the existing mode as the switch back.

## Stage 4: engine code only if decode remains limiting

9. **MTP with correct reusable-prefix behavior.** Read the exact runtime's
   cache-manager invariants before proposing a patch. A withheld block may be
   a correctness safeguard; deleting a guard is not an accepted optimization.
   gx10-2 builds a pinned patch under deploy/ and tests cache hit/miss, reseals,
   branching continuations, tool boundaries and accepted/rejected speculative
   tokens. Establish correctness against a non-speculative reference using
   appropriate deterministic/logit checks with tolerances stated. Then measure
   acceptance rate, first-token and decode latency, memory and cache behavior.
   Only a qualified build reaches gx10-1. This is research, not assumed small.

## Execution rules and deliverables

Every worker brief repeats the applicable repo constraints: own box only;
no live-session probes; no docker exec on the live engine; exact-file image
reads sized first and landed on /dev/shm; no bulk NVMe writes beside gx10-1's
serving engine; tmpfs for large temporary work; secrets parsed without execution
or printing; explicit listener addresses; no pattern-based process control;
supervised units stopped through their units; detached work in its own systemd
service/cgroup with logs, ceiling and scheduled read; no third-party-clone edits.
New engine input shapes are validated on a stand-in before production.

Before a publish run the required whole-tree checks, stop writers, announce
the exact step, and take the three-clause live gate in the same call as the
publish. Confirm units, process argv, health, reconnect and restart policy
afterwards. A dirty brain/test tree blocks publishing, not offline planning.
Ryan granted standing permission on 2026-09-22 to commit and push to the
Hexapod repository. Commit reviewed work and push normally, using exact paths
and excluding private captures or unrelated changes. Serialize pushes among
the sessions and reconcile their differing starting revisions. This permission
does not waive clean-tree, test, quiet-gate, outage or rollback requirements,
and does not authorize force pushes or unrelated branch/history changes.

Results for existing task 57 go in its prescribed results file with raw small
artifacts under bench/57/gx10-1/. New stages receive numbered briefs and results
paths before execution; do not overwrite earlier measurements. Each result
records commands, versions, time, failed controls, before/after, quality read,
rollback, unmeasured claims and final serving state. Large artifacts stay on
the owning box with path and hash; no file over 5 MB enters bench/.

Stop after each stage to review evidence. Do not spend an engine rebuild on a
decode optimization when the remaining delay is clause collection or speech
synthesis. The deliverable is a better conversation with a defensible latency
record, not a faster synthetic throughput number.
