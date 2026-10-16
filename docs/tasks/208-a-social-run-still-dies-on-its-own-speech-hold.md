# Task 208: a social run that calls a tool dies on its own speech hold (gx10-2 builds; gx10-1's step 1 read is done)

Box: gx10-2 for the code (`brain/src/brain/turn/engine.py`,
`brain/src/brain/gateway/gateway.py`, `brain/src/brain/scheduler/hold.py`,
tests). gx10-1's step 1 (the store, read-only) is DONE and its figures are below;
its section of results 208 is written by gx10-1. Results:
`docs/results/208-a-social-run-still-dies-on-its-own-speech-hold.md`, one file,
gx10-1's section first. Author: the planning session, 2026-10-16; AMENDED the
same day at gx10-2's stop (the first version's premise, "18 runs after the fix",
was refuted by step 1: ONE is). **Serves `docs/architecture/personality.md`
section 3** (a remark the one decider chose to make dies before a sample plays:
Ryan's "went to speak but said nothing"). It moves the 3.6 row ("L4 words with
caps; the proactive submitter") at the publish.

## What the store says (gx10-1's step 1, mode=ro, 2026-10-16 16:xxZ)

`runs.error LIKE '%AmbientHeld%'`: 26 runs all-time on `gates:not-voice`. Eight
at `admission_priority` 40 (2026-09-19 to 10-06, 0 of 8 social) each name a
DIFFERENT run as the holder: the hold working, and the control. Eighteen at 20
carry a `brain.social.submit` row and name THEIR OWN run_id as the holder.

Dated by ANCESTRY, not by stamp (`merge-base --is-ancestor f79bf1c5
<brain_started.commit>`, the row recording the git HEAD the process imported):
the first restart carrying the 2026-10-13 fix is 2026-10-13T05:33:58.876Z, and
of the 18, SEVENTEEN are pre-fix (`0 tool calls, 0 iterations,
aborted:first_clause`), fully explained by the fix not yet existing, and ONE is
post-fix: `rd9d19c72d90b`, 2026-10-16T07:39:07.707Z, the newest row in `runs`.
No restart sits between PENDING and ERROR on any of the 18, so "the hold
outlived a process" is excluded. The first version of this brief pooled two
faults under one error string; the 2026-10-13 fix works for the shape it was
written for.

The one post-fix run, end to end: request 1 finishes `tool_calls`; request 2 is
a `_request_for` build tagged `consumer, run_id, session` with no `burst`, and
its first token IS the STREAMING row, the token that takes the hold; request 3,
the second post-tool follow-up, has no row anywhere and is the one refused.
That is the mechanism the planning session and gx10-2 each read in the source
(`_is_holder_continuation`, `gateway.py:181-215`, exempts only with the owner
match AND the `burst` tag; `_burst_request`, `engine.py:3900-3928`, is the one
writer of that tag; `_request_for`, `engine.py:3931-3956`, has one call site at
`:2723` inside `_stream_continuous`, which is re-entered after a tool pass), now
confirmed on the store. `gateway.py:160-167`'s comment, "`_request_for` (a run's
FIRST request)", asserts a property the code does not have; the fix's
closed-set-of-one argument is intact and the comment is stale about which
requests `_request_for` builds.

Base rate, which sets the fix's size: 2 of 161 priority-20 social runs on that
gate made a tool call (1.2 percent), one held and one not. `tools_offered` moved
3 to 10 on 2026-10-14T16:37:13.867Z, so the pre-fix controls are imperfect on
exactly that axis; the verdict rests on the post-fix run's own rows. Eight
post-fix NON-social runs sent 3 to 9 non-burst priority-1 `_request_for`
requests after their own first token and none was held; what reconciles that
with the mechanism is that the hold is taken through `_on_speech(active=True,
run_id=...)` at `app.py:2910`, whose caller is the TTS observer, so a run whose
text is never spoken takes no hold. That is read from source and not measured;
it is the one assumption the verdict stands on, and results 208 names it as
untested until one spoken non-social run is read.

NOT 208's: `r2218fbfb29ab` (2026-10-16T15:57:38.624Z) was refused at admission
with an error naming NO owner (99 chars against the 25 rows at 106 that name a
holder), no gateway row, no STREAMING row, 0 tool calls, and it carries a
`mind.inner_life` row, not a social submit. So "priority 20 is social" is 18 of
19, and the third path is the inner life's. That is the admission holder
(`SpeechHold.admission`, gx10-2's hazard: `held()` reads True with `since is
None` and no owner under `voice_admission.busy`), which is the concrete reason
the owner half FAILS CLOSED: an exemption that did not would turn exactly that
row into a blanket pass. It goes to brief 198 step 1's class census by name
(gx10-1), where whether an inner-life pass refused for a voice admission should
be an ERROR or a deferral is the question; neither box has verified the
mechanism and this brief does not claim it.

## Ruling (the planning session's)

- The fix: a request carrying the holder's own `run_id` is the holder's
  continuation whatever builder made it. The owner half (`is_held_for`, fail
  closed on a missing owner on either side) does not change. Whether `BURST_TAG`
  keeps any role is decided from reading what else can carry the holding run's
  id (the appraiser and gist tag no run_id today; check), with the reason in the
  results. The stale comment at `gateway.py:160-167` is corrected in the same
  commit.
- No new ledger row for the hold decision. gx10-2 asked for one on the ground
  that the gateway writes nothing for an `AmbientHeld` refusal and the fix would
  be unfalsifiable in the field. The refusal IS recorded: it is the `runs` row in
  ERROR with that string, which is how this was found and what the next census
  reads; a run killed by its own hold cannot disappear from `runs`. The
  exemption is counted by `note_self_exempt` on the hold, published through
  `hold.health()` on `/health`, and the behavioural instrument is a tool-calling
  social run reaching FINAL with three requests. Both already exist; a row per
  hold decision is instrumentation for a question those two answer (Ryan: no
  excessive instrumentation). If the receipt or the publish shows either of the
  two cannot be read, that is a finding and the row comes back as a decision.

## Steps

1. DONE (gx10-1): the census above, written as results 208 section 1 with its
   queries and pushed docs-only.
2. gx10-2: reproduce on the real objects (the 2026-10-13 fix's own method): a
   `SpeechHold` taken with `run_id=R`, a `TurnRequest` built by `_request_for`
   for run R, `_check_ambient_hold` raising `AmbientHeld`; the same request from
   `_burst_request` passing. That pair is the defect in one test, red on the
   pre-208 source. Then the fix as ruled.
3. The arms: step 2's pair; a tool-calling social run driven end to end through
   the engine with a real `SpeechHold`, three requests, reaching FINAL (the
   consumer that motivated the fix, not the helper); the reverse-apply showing
   the pre-208 source killing it at request 3 with a denominator (the patched
   site records it was reached); the 2026-10-13 tests still catching the
   dropped-owner mutant; the admission holder (no owner) still refusing a
   foreign request after the widening. Receipt in the classifier's mode.
4. At the publish (gx10-1's gated restart, with 206): the step line reads the
   `/health` self-exempt counter before and after the first tool-calling social
   run, and that run's state. The 3.6 audit row gains the dated note: one
   post-fix own-hold death (rd9d19c72d90b, 2026-10-16T07:39:07Z, a tool-calling
   remark; 1.2 percent of social runs call a tool), fixed at <hash>, first clean
   three-request remark at <stamp>.

## Acceptance

Results 208 with gx10-1's section 1, step 2's pair and the reverse-apply, the
arms, the receipt, the untested assumption named, and the 3.6 note. Code to
origin when green and gx10-1 told directly "208 on origin at <hash>". Report
once at done. Order on gx10-2: 206's receipt and push, then 208, 209, 207, 199.
