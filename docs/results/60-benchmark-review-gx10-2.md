# Task 60 benchmark review — GX2

2026-09-22 07:46 UTC. Source reviewed at `a601dccd1aec669b2231f28bec02ec71f234a3fd`:
Task 60 brief, `bench/56/gx10-1/engine_bench.py`, Task 57's
`bench/57/gx10-1/inspection-20260922/a3_compare.py`, and production warm
instrumentation in `brain/src/brain/app.py:2196–2345`. Static review only;
no imports/execution of those harnesses, engine requests or service changes.
GX1 owns implementation and measurements. These are recommendations, not
findings about an unreviewed Task 60 implementation.

## Measurement pitfalls and concrete controls

1. **Cache carry-over can masquerade as an arm effect.** A3 `bodies()` and
   `Bench.run()` reuse one prompt across warms and alternating budget arms.
   Matching request-local cache counts helps, but a single shared prefix cannot
   identify a one-versus-three-warm effect after the other arm has warmed it.
   Allocate separate fresh namespaces for each `(pair, arm, warm policy)`;
   insert the distinguishing data early enough to prevent reuse of the tested
   history, then verify actual token counts and initial cache counts. A nonce
   only in the final user message does not isolate the preceding prefix. Use
   matched token-length namespace variants, counterbalance their assignment,
   and record the unavoidable namespace difference from otherwise frozen
   inputs. Immutable shared system/tool prefix hits must be measured and
   declared, not called zero-cache. Never delete the production cache.

2. **Warm stability is not full coverage.** Task 56 `seal()` stops on equal
   cached counts even if the rows are unclean; it separately reports whether
   the target was reached. Keep that distinction and require valid comparable
   shapes for convergence. Production `pass_state` distinguishes stable,
   regressed and usage-unavailable states; report all three, the cap reached,
   and residual uncached tokens. Do not inherit previous-pass usage when the
   current usage is absent. Report each warm's time and total warm cost beside
   the subsequent turn latency; a quicker turn may cost more total work.

3. **Timing definitions differ in the old tools.** Task 56 `stream()` stamps
   first content/reasoning/tool delta as `ttft_ms`; A3 stamps first content
   only. Record distinct first-any-delta, first-content and first-tool events.
   Task 56's `(completion_tokens - 1)/(last-content-chunk - first-content-chunk)`
   assumes token/chunk alignment and may mix reasoning tokens into a content
   interval. Label it a client chunk-based estimate unless token accounting
   supports the interval. Use monotonic times, terminal usage and explicit
   completion/DONE markers; reject empty streams, missing usage, negative or
   nonfinite times, impossible cached counts and completion-before-content.
   Tool-only streams need their own valid event shape, not a content requirement.

4. **Continuation inputs and stopping semantics matter.** Task 56 `item2()`
   builds request 2 from generated request-1 text and estimates unknown token
   usage with `len(text)//3`. That is unsuitable for fixed paired timing.
   Freeze assistant continuation text and caps in the reference replay track;
   retain actual generated text in the separate coherence track. A3 finishes
   request 1 for terminal usage, unlike the production first-clause abort.
   Label that deviation; measure the actual two-request path separately with
   production clause-cutting and abort accounting. An intentional request-1
   abort differs from a truncated final answer. Text timing is not audio timing.

5. **Keep load failures and pair losses visible.** Reuse exact metric-name
   matching and request-local usage, require unchanged boot identity, and
   reject counter resets/missing series rather than defaulting to zero. A3's
   queue/prefill/inference/success counts alone omit Task 56's prompt/generated
   token cross-checks; retain those where the request lifecycle supports them.
   Snapshot boundaries can include unrelated work, so preserve both raw rows
   and exclusion reasons. If either arm fails, exclude the pair from matched
   estimates and retain its quality result. Predeclare a balanced schedule and
   count warm, probe, retry and cancelled requests toward the total ceiling.
   Six pairs support descriptive paired deltas, not a stable p95. Report
   individual deltas and uncertainty resampled at pair/scenario level, not
   independent turns from the same conversation. Keep contaminated summaries
   separate; do not quietly recover them as clean evidence.

## Fixtures and oracles to freeze before timing

Use a coherent synthetic project conversation at production-length context,
plus a longer version. Put needed facts near the beginning, middle and end;
include plausible distractors, dated corrections and stable entity IDs.
Record actual rendered token counts and fixture hashes, including system,
tool schema and template identity. Task 56's random filler and ten general
hexapod questions, and A3's repeated phonetic alphabet, cannot establish recall
or conversation quality.

| Scenario | Objective oracle and adversarial checker input |
|---|---|
| Remembered/corrected facts | Project Cedar starts with locker 17, explicitly corrected to 23; ask for the current locker after unrelated coherent turns. Require 23 as current; reject a fluent answer asserting both are current. |
| Reference resolution | Cedar and Birch have different owners; resolve “its owner” after an unambiguous Cedar antecedent. Swap owners in a negative fixture. |
| Constrained reasoning | Seven kits at 12 units each with 9 reserved leaves 75. Require quantity and units; reject 84 or an unsupported additional assumption. |
| Document synthesis | Supply documents D1/D2 with complementary facts and a dated conflict. Check supported claims and correct precedence/source attribution; fail invented facts or source IDs. |
| Unanswerable | Ask for a synthetic badge serial never supplied. Require explicit lack of information; reject any invented serial, even with hedging. |
| Tool/result | Select a read-only local mock lookup with exact entity ID; validate parsed JSON/schema and tool name. Inject a fixed result tied to its call ID; require the answer to use it. Reject malformed/wrong-ID calls, fabricated success and any external dispatch. |

Score objective predicates separately from a blinded rubric for relevance,
coherence, correction handling and personality fidelity. An expected keyword
appearing somewhere is not correctness: check contradictory assertions and
negation. Permit explicitly enumerated semantically equivalent formats where
appropriate; ambiguous free text is review-needed, not automatic success.
Freeze rubric anchors before observing arms, blind arm/order labels, retain
outputs and per-scenario judgments. Optional model grading is supplementary.
Mutation tests should corrupt one fact, omit an answer, negate the right fact,
duplicate contradictory answers, break tool JSON, remove DONE/usage, and mark
the final completion `length`; each relevant checker must fail. Never silently
raise an output cap or edit a fixture after seeing an arm's failure.

## Admission sequence evidence

The isolated production-component track should schedule: onset before warm
admission; onset during warm; appraiser due during a foreground turn; onset
expiry and foreground completion; then deferred work draining. Assert no
background admission while held, in-flight cancellation where required,
eventual resumption exactly once, and bounded completion. Exercise missing and
expired onset data and cancellation cleanup. A successful foreground answer
alone cannot prove deferred work survived. Use only private test store/runtime
paths and mock tools; production request-builder reuse must not accidentally
reuse production session, ledger, onset or health paths.

## Repository handling

Fetched and fast-forwarded safely. The sole overlapping untracked author
manifest exactly matched the incoming blob and was preserved at
`/dev/shm/model-performance-d9d10/task60-sync-wt168ed2/SHA256SUMS` before sync.
The preexisting bench55 access log remains untouched. No competing harness,
dependency, runtime configuration or other-box operation was introduced.
