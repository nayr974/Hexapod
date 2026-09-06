# Task 14: mind slice 1, the affect engines and the inner voice

Phase 3 begins. The mind is the personality the plan calls the single most
valuable artefact in the old repository, and it is now extracted: 689 rules
with sources in `docs/rules/mind-affect.md`, `mind-inner-voice.md` and
`mind-faculties.md`, with `REWRITE-PLAN.md` 6.4 corrected from them. This
slice builds the part that runs while the robot is awake: mood, soma,
drives, taste and route as a library; the self block composed from the
store; the inner-voice loop as scheduler jobs with the appraiser on Tier A
at priority 1 and proposals delivered through the run engine. It is also
the first lower-priority work the brain runs, which makes two things real
that have been unreachable: preempt, and the 6.1 rule that ambient
consumers yield while the robot speaks. The nightly window and the
reflective faculties are task 15.

Specification: the three rules documents with their port notes, 6.4 as
corrected, 6.1 for admission priorities and the yield rule,
`docs/contracts/store.md` and `model-gateway.md`. Where a rules document and
this brief differ, the rules document wins and the difference is recorded.
Constants carry verbatim, including the ones with no recorded reason.

Results go to `docs/results/14-mind-slice-1.md`. Logs and measurements
under `bench/14/`. Code in `mind/`, with the brain-side wiring in `brain/`.

## Part A: the library

`mind/` as the plan's section 4 package: one module per engine with
`tick(store, now)` and, where it has one, `nightly(store, digest)` left as a
stub for task 15. State moves from the JSON files in `mind-affect.md`'s
"State shapes" into `state` rows and `ledger` sources (the migration adds
what task 12's widening did not: `taste`, `rhythm`, `intent`), with a
one-line mapping table in the results file.

1. **mood**: core affect with the circadian baseline and three-clock
   offsets, the eleven episodes with per-source half-lives, the boredom
   and frustration ramps, saturating adds, the stance vector, the music
   track change nudge. The association ledger is dropped; the
   dislike-capture episode stays.
2. **soma**: the transition machine verbatim (hysteresis, anesthesia
   reset, refractory with owed re-arm, quiet-hours parking, the intent
   ledger); the five vital readers re-derived for this box (memory from
   `/proc/meminfo` with `MemFree` per the CUDA finding, disk from the
   NVMe, "mind" as a self-probe of the four engine units' health, sight
   and room sense from the store's `room_now` row and the perception
   heartbeat, absent until Phase 4 and failing open).
3. **drives** as pure functions of the ledgers.
4. **taste** with its four live sources and the confidence-gated resolve.
5. **route** with the pressure formula, weights, dampers and hard gates.
6. **rhythm** with the null defined explicitly and written down, so predict
   in task 15 scores against a stated baseline.

Tests: `tests/rules/test_mind_*.py`, table-driven from the rules documents'
constants and formulas, with a fake clock; every numbered rule in the
affect document has a test or a line saying why not.

## Part B: the self block

`brain/context/self_block.py` composed once per turn from `state` rows
(mood label and stance, soma state, drives, the need lane, integration
status lines, rest), in the order and size `mind-inner-voice.md` section 6
gives, replacing the placeholder. It is part of the volatile tail and
counts against the 500 tokens; record its size.

## Part C: the inner-voice loop

Scheduler jobs, per `mind-inner-voice.md` section 1.2's owner assignments:

1. **brief**: the section order, sizes and reorder fence; the brief-key
   dedupe as the normalisation list, not a hash; sources from the store
   (recent utterances mined from `turns`, the room and self blocks, the
   need lane, rhythm).
2. **appraise**: the 10 s job while someone is present (presence from the
   store's room row, failing open to "present" until Phase 4), the
   appraiser prompt carried into `prompts/` from the two files concatenated
   as today, the JSON output contract enforced through `complete_json` on
   Tier A at priority 1 with the rules' timeout.
3. **route and effects**: a verdict becomes mood nudges, moments and
   curiosity writes exactly as the rules say; the feel deltas that were
   computed and ignored stay ignored and are recorded so.
4. **deliver**: proposals through the run engine at admission priority 40
   for the proposal and 15 for delivery, on the proposer's own session so
   it never meets a voice turn, with its reasoning persisted and reseeded,
   the engine-injected grammar frame, and the grounding block; consumed
   only on a committed terminal; reflective proposals survive two silent
   declines, moment proposals die at 45 s. The read-only tool family is
   the registry's `read_only` flag.
5. **the other loop residents**: utterance mining, intent extraction, the
   need lane and the idle proposal push, since the brief needs them; rest
   beats, curiosity decay, the reflective schedulers and the drains are
   owned by task 15 and recorded as such.

Tests: the loop's cadence, dedupe, presence gating and delivery
reconciliation with a fake clock and a stub gateway; the JSON contract
against recorded appraiser outputs from the evals directory if any are
usable.

## Part D: the yield rule and preempt, made real

1. **Yield**: ambient jobs (appraise, and the scene gist when it exists)
   are held from the first streamed token of a spoken reply until the last
   audio chunk is sent, then resume; the floor classifier is exempt. The
   scheduler exposes the hold as a state the console shows.
2. **Preempt**: a voice turn arriving during a delivery run aborts it with
   reason `preempt` and the proposal stays unconsumed, per the reconciliation
   rule; the carried golden test passes on the wire now, not only in the
   unit test.

Measure, ten harness turns each, all three with the appraiser job running
at its real cadence and a presence row saying someone is present:

| arm | what |
|---|---|
| `appraiser-on` | the loop running, no yield |
| `appraiser-yield` | the loop running, yield rule on |
| `appraiser-off` | the loop stopped, the control |

Report first audio, first clause to first audio, underruns, Tier A decode
while TTS runs, and how many appraisals ran and how many were held per arm.
The prediction from task 06 is that the yield arm matches the control; say
whether it does.

## Part E: the history ceiling

The task 13 addendum found first-token time grows with cached prefix size.
Ten harness turns each at history ceilings of two, four, six and eight
blocks, same inputs, after enough turns to fill the region: post-gate
first-token time and cached tokens per arm. Set the default ceiling to the
largest value whose first-token cost is under 0.5 s over the no-history
baseline, and record the curve in the results and in 6.1's history bullet.

## Part F: on the robot

Restart the brain with the slice, warm, and leave the appraiser running
with the yield rule in the winning state. Ten harness turns as task 13's
addendum ran them, plus one hour of the robot idle with the loop running:
appraisals per hour, proposals made and delivered, the mood trajectory
from the ledger, GPU power at 1 Hz, and any turn the loop delayed. If Ryan
is at the robot, ten spoken turns and one unprompted proposal heard.

## Acceptance

- Part A's six engines with their rules tests; every affect rule has a
  test or a reason.
- Part B's self block replacing the placeholder, size recorded.
- Part C's loop running as scheduler jobs with the appraiser on Tier A at
  priority 1, and one proposal delivered through the run engine end to end
  in a test and once live.
- Part D's three-arm table and the yield sentence; preempt exercised on
  the wire.
- Part E's curve and the ceiling set.
- Part F's hour recorded.
- `make test` and `make lint` clean.

## Ryan's parts, none blocking

- The persona files, still open; the self block and the appraiser will
  read placeholders until they arrive.
- Spoken turns and listening for the first unprompted proposal, if at the
  robot.

## Out of scope

The nightly window and the reflective faculties (task 15), perception, the
scene gist until Phase 4, integrations beyond their status lines, the
console beyond showing the hold state, and any engine or model change. If
something blocks a step, record it and continue.
