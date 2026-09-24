# Task 89: the mind consumers' quality bar, run once against the current Tier B (gx10-2)

Box: **gx10-2**. Written 2026-09-24 by the planning session from
`docs/tasks/drafts/gist-and-mind-quality-bar.md` sections 3, 4, 5.2 to
5.4 (every file:line the bar rests on is cited there; read those sections
first, they are the brief's other half).

## Why

Tier B (`deploy/gx10-2/tier-b-vllm.service`, Qwen/Qwen3.5-4B BF16) serves
two consumers whose output the robot can end up saying: `mind.intent`
(a PENDING-INTENT line in the appraiser brief for 20 minutes, or a
standing "Holding an intent" line in every prompt's Self block until the
nightly) and `mind.preoccupation` (an armed curiosity the robot may ask
Ryan about). No quality bar exists for either, so no quantised or smaller
checkpoint can be judged, and today's model has no baseline score. The
gist's part of the bar (5.1) waits on Ryan's 24 frames and task 88's new
prompt; the two mind sets need neither and are run now, against the
CURRENT model, so the bar's first number is the baseline.

## Part A: the sets

A.1. 40 synthetic utterances for `mind.intent` in the six shapes of draft
5.2 (8 plain intentions, 4 with a deferred-time cue `route.has_deferred_cue`
recognises, 8 questions to the robot, 8 instructions to the robot, 6
observations or small talk, 6 tricky: negated, conditional, third-person,
past tense), each at least 12 characters and not a backchannel
(`residents.py:81-89`, `:260-263`), each with its card: expected
`intent` empty or the verb and object stems it must contain, and for the
four cue lines the cue the deterministic side must detect (control, not
model). Written by you, invented, never drawn from the store or from any
transcript of Ryan's; nothing that could be mistaken for his words.

A.2. 12 synthetic beat bundles for `mind.preoccupation` in the fixture
shape `tests/rules/test_mind_preoccupation.py:47-57` uses (6 with one
clear unresolved thread across two or more non-reflective beats, 3 the
same thread plus a later resolving beat, 2 inner-voice-only, 1 noise),
3 to 16 beats each, timestamps over three days, with cards: the
designated ids a concern must cite, or "empty or rejected".

A.3. Both sets and their cards under `bench/89/gx10-2/sets/` (they are
synthetic and carry nobody's words; say so in a header).

## Part B: the stand-in and the driver

B.1. A stand-in vLLM on its own loopback port, the same venv, model repo
and revision as the live unit (read from `models.lock` and the unit's
`ExecStart`, argv diffed and the diff recorded), never the live :8004. Its
load is the 12 s GPU spike that cost Ryan +145 ms a clause
(`docs/rules/turn-latency-invariants.md`, the contention entry), so it
loads inside this window; the requests themselves are cheap. Ryan is
away; the window is open on this brief.

B.2. The driver builds `brain.gateway.ModelGateway` pointed at the
stand-in and sends the SAME `JsonRequest` the consumers send
(`residents.py:297-311` for intent; `reflective.py:303-318` for
preoccupation), `response_format` strict schema included, temperature 0,
one sample each. A request that differs from production in shape
measures a different call; the driver imports the consumers' own
constants and builders rather than copying strings. For preoccupation,
the `apply` step (`mind/src/mind/preoccupation.py:233-296`) runs against
an in-memory or throwaway `Store`, never `hexapod.db`, so the grounding
gate's accept/reject is part of the measurement.

B.3. Scoring is deterministic and in the script (draft 5.2 and 5.3
tables): intent false positives on the 28 non-intention lines (hard: 0),
recall on the 12, stem presence, `BadJson` count, `fulfilling`
plausibility, latency p50; preoccupation: unresolved bundles cited and
non-empty (>= 5/6), resolved bundles never about the resolved thread
(hard: 3/3), inner-voice and noise empty or rejected (3/3), 20 words,
ids from the given set, watch terms surviving `terms_of`.

B.4. First failure before trust: each hard criterion driven once against
an answer built to fail it (an intent on a question; a concern on a
resolved bundle citing the resolving beat), the failure in the results
beside the pass.

B.5. Base rates from the store beside the fixture scores, without text:
`mind.route` rows for how often an intent was extracted per admitted
utterance over the last 7 days; `reflective_pass` rows by rejection
reason (query, n, window). If gx10-2 cannot read the brain's store, the
queries are written into the results as owed to gx10-1, and named so.

## Part C: the record

`docs/results/89-mind-quality-bar-baseline.md`: per set and per fixture
the scores, the raw pass/fail table, tokens, call ms, the model repo and
revision, engine version, stand-in argv and its diff from the live unit,
the 1 Hz record beside the run, time. The draft's 5.2 and 5.3 pass lines
are the bar; where the CURRENT model fails one, that is the finding, not
a reason to move the line. A plain statement at the end: does today's
Tier B meet its own bar for the two mind consumers, and which criterion
is nearest the line.

## Hazards

Stand-in only; the live Tier B, its unit and its port untouched; the
stand-in binds to loopback, never `0.0.0.0`; stopped by PID and removed
at the close, GPU back to the live processes, the 1 Hz record beside
every arm. Nothing of Ryan's: the sets are invented, the store is read
for counts only with keys selected by name, and no ledger `json` is
printed. `bench/89/` under 5 MB.
