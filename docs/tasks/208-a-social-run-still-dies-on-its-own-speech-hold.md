# Task 208: a social run still dies on its own speech hold after the 2026-10-13 fix (gx10-2 builds; gx10-1 takes step 1's read)

Box: gx10-2 for the code (`brain/src/brain/turn/engine.py`,
`brain/src/brain/gateway/gateway.py`, `brain/src/brain/scheduler/hold.py`,
tests). gx10-1 for step 1 only (the store, read-only). Results:
`docs/results/208-a-social-run-still-dies-on-its-own-speech-hold.md`, one file,
gx10-1's section first. Author: the planning session, 2026-10-16. **Serves
`docs/architecture/personality.md` section 3** (a remark the one decider chose
to make dies before a sample plays: Ryan's "went to speak but said nothing"). It
moves the 3.6 row ("L4 words with caps; the proactive submitter") at the publish.

## Why (gx10-1's two reads of `runs` and `ledger` at 15:5xZ and 16:1xZ, mode=ro)

`runs.error LIKE '%AmbientHeld%'`: 26 rows all-time, 26 of 26 on
`gate='gates:not-voice'`, 2026-09-19T22:09:08.625Z to 2026-10-16T07:39:07.707Z,
and that last row is the newest row in `runs`: the last turn the robot took ended
this way. They split cleanly on `admission_priority`, and the split is SOCIAL
against NOT-SOCIAL (gx10-1's second read, joining each `run_id` to the ledger's
`brain.social.submit` rows):

- priority 40, 8 rows, 2026-09-19 to 2026-10-06, 0 of 8 carry a social row: each
  names a DIFFERENT run as the holder (one names none). The hold doing its job,
  and the control that refutes "the hold is simply broken".
- priority 20, 18 rows, 2026-10-06T01:20:01.944Z to 2026-10-16T07:39:07.707Z,
  18 of 18 carry a `brain.social.submit` row: every one names ITS OWN run_id as
  the holder (`AmbientHeld: tier a: turn is ambient (priority 1) and the robot is
  speaking (first token of <its own id>)`), its own PENDING row 3.64 to 15.51 s
  earlier (median 4.94 s). The word "ambient" in the message is the gateway's
  classification of the REQUEST (wire priority at or above `AMBIENT_PRIORITY`,
  `submit.py:215`), not the run's kind; gx10-1's first report inherited it and
  gx10-1 corrected itself within the hour.

This is the 2026-10-13 defect (CLAUDE.md, "A HOLD THAT CANNOT NAME ITS OWNER
KILLS ITS OWNER"), and that defect's fix LANDED: f79bf1c5, "the speech hold knows
whose it is", live by results 165 (3 of 3 two-request social runs to FINAL after
it, 0 `AmbientHeld` since as of 2026-10-13 20:35Z). `SpeechHold` carries
`run_id` and `is_held_for` (`hold.py:172-275`), `_is_holder_continuation`
(`gateway.py:181-215`) exempts the holder's own continuation. The CLAUDE.md entry
describes the PRE-FIX state and gx10-1's correction quoted it as the fix still
to make; it is not. gx10-1 counts 17 of the 18 through 2026-10-13 and 18
all-time, so the OPEN defect is the row or rows AFTER the fix's restart, the
newest at 07:39:07.707Z today, and 165's "zero since" stopped holding at some
point gx10-1's step 1 dates. The 2026-10-13 entry's "16 of 16" is a different
population (social runs that sent a second request) from the 18 (runs that
ERRORed `AmbientHeld`); the two are not reconciled and are not reported as one
count.

The candidate mechanism for the post-fix rows, read in the tree by the planning
session this hour and to be PROVED on the real objects before anything is fixed:
`_is_holder_continuation` exempts only when BOTH the owner matches AND the
request's tags carry `BURST_TAG` (`"burst"`). That tag is written at ONE site,
`_burst_request` (`engine.py:3900-3928`, the `first_clause_hold` continuation).
The engine's other builder, `_request_for` (`engine.py:3931-3956`, called at
`:2723`), writes `{"consumer": "turn", "run_id", "session"}` and no burst key,
and every request after a TOOL CALL goes through it. A social run is
`read_only=True` (`submit.py:216`), the shape under which the engine offers every
tool and refuses the world-changing ones, so a remark whose model calls a tool
sends its follow-up through `_request_for`, the second clause fails, and the run
is held by its own first token. Results 165 named this very shape ("a non-burst
ambient call from the holding run") as the state that would change its numbers.
The fix's docstring defends the burst clause as "not merely some ambient call the
holding run also made"; a holding run's own next request, burst or tool
follow-up, IS its continuation, and holding it kills the run either way. If step
1 shows the post-fix row carried no tool call, the mechanism is something else
and step 2 finds it from the row before building.

Hazard carried from gx10-2 (its read, unverified by the others):
`SpeechHold.admission` is a holder that never calls `hold()`, so any widening of
the exemption must still FAIL CLOSED on a missing owner (`is_held_for`'s rules
stand) or it becomes a blanket exemption by accident.

## Steps

1. **gx10-1, read-only, minutes.** The 18 split at the brain restart that carried
   f79bf1c5 (dated from `brain_started` rows, not the commit stamp): how many
   AFTER, by run_id and stamp. For each post-fix run and for the three pre-fix
   runs nearest the restart as control: `decode_pacing`'s `requests`; whether a
   tool call is recorded for the run (the `tool_loop` row or the turn's tool
   record, by name from the census); the gateway's error row for the held request
   with its `consumer`, `priority` and whatever tag keys it carries (keys, not
   values beyond run ids); and whether `brain_started` or a restart sits between
   the run's PENDING and its ERROR (a hold that outlived a process is a different
   fault). Kinds and counts; no text. Written into results 208 section 1 and
   pushed docs-only; gx10-2 is told directly when it is on origin. Also the
   reconciliation of 17/18 against the entry's 16 if one query gives it; if not,
   say so and stop.
2. **gx10-2.** Reproduce on the real objects (the 2026-10-13 fix's own method):
   a `SpeechHold` taken with `run_id=R`, a `TurnRequest` built by `_request_for`
   for run R, `_check_ambient_hold` raising `AmbientHeld`; the same request from
   `_burst_request` passing. That pair is the candidate defect in one test. If
   step 1 confirms a tool call on the post-fix row, the fix: a request carrying
   the holder's own `run_id` is the holder's continuation whatever builder made
   it, the owner half (`is_held_for`, fail closed) unchanged; whether `BURST_TAG`
   keeps any role is decided from reading what else can carry the holding run's
   id (the appraiser and gist tag no run_id today; check), with the reason in the
   results. `note_self_exempt` keeps counting the population that used to die.
   If step 1 refutes the tool call, step 2 reads the row's actual shape and fixes
   THAT, recording the refuted candidate.
3. The arms: step 2's pair; a tool-calling social run driven end to end through
   the engine with a real `SpeechHold` reaching FINAL (the consumer that
   motivated the fix, not the helper); the reverse-apply showing the pre-208
   source killing it; the 2026-10-13 tests still catching the dropped-owner
   mutant. Receipt in the classifier's mode.
4. At the publish (gx10-1's gated restart, with 206): the step line reads the
   first social run with a second request after the restart to FINAL and
   `/health`'s self-exempt counter moving. The 3.6 audit row gains the dated
   note: the own-hold death recurred after f79bf1c5 (<n> rows, newest
   2026-10-16T07:39:07Z), fixed at <hash>, first clean two-request remark at
   <stamp>. Brief 198 step 1's class census takes this class by name from
   results 208 rather than re-deriving it.

## Acceptance

Results 208 with step 1's census and control, step 2's pair and the reverse-apply,
the receipt, and the 3.6 note. Code to origin when green and gx10-1 told directly
"208 on origin at <hash>". Report once at done. Order on gx10-2: 203's behavioural
arm (if started), then 208, then 206, 207, 199. Order on gx10-1: step 1 before
194 stage 4, the rest of its queue unchanged.
