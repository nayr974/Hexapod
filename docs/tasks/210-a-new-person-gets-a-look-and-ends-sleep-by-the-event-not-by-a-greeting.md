# Task 210: a new person gets a look, and ends sleep, by the EVENT, not by a greeting (gx10-2 builds; gx10-1's step 1 is done and redirects the build)

Box: gx10-2 for the code (`perception/src/perception/people.py`'s
`_maybe_enter` and `_maybe_arrival_wake`, `brain/src/brain/body/gaze_policy.py`,
the pose row's writer, tests). gx10-1 for step 1 (DONE, results 210 section 1 at
568737bf), for the replay gate on the perception half (the recordings live only
there) and for the publish. Results:
`docs/results/210-a-new-person-gets-a-look-and-ends-sleep-by-the-event.md`, one
file, gx10-1's section first. Author: the planning session, 2026-10-16; AMENDED
the same evening on step 1's findings, which refute the first version's awake
mechanism for Ryan and move the asleep fix to perception. **Serves
`docs/architecture/personality.md` sections 3.1 and 3.3** (where the head looks is
a policy, and the person's bids come before the robot's own: an arrival is the
first bid) and the rest paragraph of section 5 ("no initiative ... until a new
person, its name, speech or noise"). It moves the 3.1 row at the publish.

## Ryan, 2026-10-16 18:1xZ, verbatim

"Maybe this is expected, but the robot no longer reacts quickly when I walk in.
Even if we are being conservative with reacting to camera tracks because of the
ghosts, I would still expect a mainly idle robot to at least look at a new track
sooner. Obviously this comes with caveats, not to look away if we're in active
conversation for example."

## What step 1 measured (gx10-1, results 210 section 1, store mode=ro)

- **Arrivals today are 25, not 87**: 62 of the 87 `person.enter`/`reappear` rows
  on his rung fired while he was already present (gated on his own
  `person.leave` rows; closes with no remainder).
- **The robot was `resting` at 2 of 25**, re-derived two ways. The arrival
  nearest his 18:1xZ report found it AWAKE, and was not an arrival at all. The two
  resting arrivals woke in no later than 16,378 ms and 6,458 ms (bounded by the
  rest writer's cadence), both through the GREETING path, a `presence` turn.
- **The awake mechanism the first brief named is refuted for him.** The policy
  named him (`Follow(him)`) at a median of 1,463 ms over 24 arrivals (min 3 ms,
  max 13,954 ms; 22 of 24 under 2.7 s), because `render` returns `Follow(who)`
  FIRST for a resident whose focus is in the trailing band
  (`moment.py:320-326`), and `Explore`'s 30 to 90 s check-in is the
  fall-through nobody in the store is on. So for Ryan the DECISION is fast.
- **The LOOK is unmeasurable from the store.** No row records a gaze target as
  EXECUTED; `body.gaze_drop` carries the right pair (`frame_who`, `policy_who`)
  but only on a dropping edge, an alarm and not a trace. What would record it:
  the `who` and the policy on the pose row the body executes, or a row per gaze
  command the relay sends carrying `who`, policy and `pose_seq`.
- **The asleep half's wake exists and is UNREACHABLE from both branches.**
  `_maybe_arrival_wake` (`people.py:1272`) is called from `_maybe_enter`
  (`:1209`, `:1244`) behind `if entity.identity:`; `person.enter` carries a
  non-NULL `$.identity` on 0 of 98 rows today, because 71 of 98 are redirected
  onto the `id:` rung from `anon:` by rewrite and were unnamed at emission; and
  `person.reappear` (16 rows, identity on all 16) is the branch that never calls
  the wake. The row with the name is in the branch that does not ask. Results
  34's "the arrival wake: IT CAN NEVER FIRE" was fixed once (`prior_seen`); this
  is the same wake unreachable again by a different guard.
- Four instrument readings that would have produced a wrong number are named
  with their controls in section 8.

## Ruling (the planning session's, amended)

1. **The arrival wake fires on the DETECTION, named or not, and the REST wake is
   decoupled from speech** (RULED 2026-10-16 19:5xZ at gx10-2's stop, which drove
   the chain: perception wake row, `presence.parse`, `vocabulary` must return
   text, `Wake.speaks`, a presence TURN, `gates.py:1643`, the ONLY early rest
   wake; `vocabulary` refuses every unnamed arrival spelling by construction
   (`presence.py:288-292`: `arrival:None`, `arrival:`, `arrival:anon:450ed9`,
   `arrival:tr:7` all REFUSED, driven), so the perception half alone would land
   green and change nothing). Shape (c), with (b) load-bearing:
   - Perception: both branches of `_maybe_enter` (enter and reappear) call
     `_maybe_arrival_wake`, the `if entity.identity:` guard goes, and the wake is
     KEYED ON THE ROSTER KEY, not the name (`_maybe_arrival_wake` keys
     everything on `entity.identity or ""`, so an unnamed entity would look up
     `""`, find nothing, and the clauses would pass VACUOUSLY, waking the robot
     for every ghost past the mint floor): the re-greet interval
     (`REGREET_AFTER_SECONDS`) and task 35 A's same-tick fix (`prior_seen`)
     both ask the roster key's own last sighting, and the kind names the key
     when there is no name (the worker's spelling, named in the results); the
     vacuous-pass case is its own arm. Design 67: "a new person is detected".
   - Brain: the mind's presence job, which reads every perception wake row each
     second, calls `rest.wake("presence")` on ANY arrival wake row it parses,
     named or not, before and independent of whether the row speaks, through
     the same three lines the turn gate uses (the frame to the body, the save),
     factored so both callers share them; the unnamed kind is a deliberate
     non-speaking kind in `vocabulary` ("wake only", never logged as unknown).
     A stranger walking in wakes the robot and it looks; it speaks only when the
     dwell wake (`unknown:<pid>:dwell`, 20 s) or a named arrival gives it
     something to say, so results 35 W.4's greet-then-ask-who pair cannot recur
     from this path. `BRAIN_MIND_PRESENCE_WAKES` governs SPEECH only; the rest
     wake on the event does not consult it. A wake, not a stir.
   - ADDED 2026-10-16 21:10Z on the replay arm's RED (gx10-1, 2 of 2): the wake's subject
     is a MINTED person, `anon:<pid>` or `id:`, never a `tr:` track. The
     replays show the keyed wake firing `arrival:tr:<hex>` at ~1.1 s on a track
     whose person mints as a different id 19 s later, two wakes for one
     arrival; design 67 says a new PERSON is detected, and Ryan's own caveat is
     the ghosts. So the wake is gated on the mint (the re-greet and same-tick
     clauses asked against the minted key's own last sighting), a pre-mint
     track is answered by ruling 3's glance when awake and by nothing when
     asleep, and the replays' two-wake shape is the defect the arm caught, not
     the new assertion. The worker records the mint floor it gates on.
     CLARIFIED 2026-10-16 21:12Z (two boxes read the sentence above two ways): 'the
     two-wake shape' means the PRE-MINT pair, `arrival:tr:` plus the dwell.
     The corrected pair STANDS: `arrival:anon:<pid>` at the mint ends sleep
     and says nothing; `unknown:<pid>:dwell` at 20 s is the one speaker an
     unnamed person has and is outside this brief. The pin is the property,
     never the count: AT MOST ONE WAKE PER VISIT MAY SPEAK, read from
     `presence.arrival_key`; 'exactly one wake' would forbid a third
     non-speaking signal. Confirmed on gx10-1's re-run (76e7a494): both
     sequences `arrival:anon:<pid>` at 3.0 s, the dwell at 20 s, same pid.
   - RULED 2026-10-16 21:30Z at gx10-2's second stop (7 reds on gx10-1's full suite, all
     perception, all rules 5 'one wake per person'): (a) the arrival wake is
     latched PER PERSON by the ledger's pid through `AnonLedger`, one per visit
     whichever handle the person arrives under; the reset is rules 5's own
     (perception.md:106, a gap > 3600 s clears it), never invented here. (b) The
     latch is SEPARATE from the dwell speaker's `wake_fired`, merge-sticky as
     persons.py:1175 keeps `wake_fired`; an arrival wake that consumed the
     speaker's latch would mean no stranger is ever asked their name. 'One
     wake per person' reads as one of each KIND per visit; the pin stays 'at
     most one wake per visit speaks'. (c) The reappear branch stays as task 36
     built it: NO wake of either kind inside the 600 s refractory; 'both
     branches' above is WITHDRAWN (a census of rows read as a rule about
     branches, the planning session's fault). Its cost, a return inside ten
     minutes does not end sleep by the event, is a limit to read from the
     store before anyone builds on it. (d) `_rekeyed` keeps the wake at the
     mint and at identification, both through the per-pid latch. (e) Rules 5
     gains a dated row naming the second latch in the same push as results
     210. If a red survives (a) to (d), the test's docstring property wins and
     the worker names which; no fourth guess.
   - RULED 2026-10-16 21:35Z on the five survivors (all `len(wakes) == 1`, written when
     every wake spoke): the property they protect is ONE SPEECH ACT PER PERSON
     PER VISIT; 'one wake of any kind per visit' is WITHDRAWN here. The five
     count SPEAKING wakes (the non-speaking kind told by the shared constant
     both modules import, never a retyped string) and each gains an assertion
     on the arrival wake where its fixture produces one, at most once per pid
     per process; the restart test asserts one speaking wake across both
     processes and an arrival wake at most once per process (a wake, not
     speech, for a person present at reload is correct under (b)). A LIMIT,
     recorded and not mechanised: a per-pid latch cannot see a re-mint at 3 s
     (`consolidate` runs every 60 s on prototypes that accrue after the 20 s
     dwell), so a stranger who re-mints inside the hour can draw a second
     non-speaking wake; gx10-1 reads its rate from the store beside step 4.
   - FIRST EXPOSURE READ 2026-10-17 01:07Z (gx10-1, results 210 step lines; n = 1): the
     arrival at 2026-10-17T00:36:44.435Z found the robot DOZING (depth 0.89, w
     0.1729 against 0.15, `resting` False), so the asleep case is UNTESTED;
     both wake paths fired in one tick; the head reached him within 1122 ms,
     first audio at +2554 ms. Two findings for the build (gx10-2, after 211
     2b): (i) `wake_delivered.why` reads 'unknown wake kind' for the designed
     unnamed arrival, because `arrival_key` is consulted only for the log line
     (`presence.py:680`) and the row's `why` comes from `loop.py:1035`; the row
     carries the kind, a test asserts it on the arrival fixture; (ii) the first
     look is NOT MEASURABLE from rows (`look_at` asks are in-memory counters,
     `look.py:365,382,415`; `gaze_relay.py:150` writes no per-frame row by
     design), so step 4's latency is read from the gaze policy flip and
     `body.gaze_drop`, never from a `look_at` row, and `social.focus` with
     `raised_by: look` is HIS attentive episode, never the robot's look.
   - RYAN 2026-10-17 01:11Z, verbatim: "if the difference is sleeping versus awake then I'm okay with the slower response" So step 4 reads the asleep and awake
     arrivals as two populations: an asleep arrival's slower wake and look is
     ACCEPTED and reported as a figure, never a fault; the awake arrival is
     judged against 87's bar (a glance within about a second). The one he
     reported the bug for was most likely awake (88: asleep on 2 of 25 that
     day, the nearest arrival awake), so the awake figure is the one that
     answers his report.
   - Perception code is in the span, so the receipt is FULL and the replays run
     on gx10-1 before the push (the recordings are there); gx10-2 builds and asks
     gx10-1 for the replay arm.
2. **The look becomes measurable, in the smaller form.** `who` (the roster key or
   `track:`) and the policy kind go on the pose row the body executes, written
   by the relay at command cadence, so arrival-to-first-look is one join. This
   is an instrument for a question Ryan has asked that the store cannot answer
   (gx10-1's section 6.1 names it); a per-command row is the larger form and is
   not built unless the pose row cannot carry it.
3. **The arrival glance for a NEW person stands as design**, narrowed: a `who`
   with no focus history appearing while the policy is `Explore` or `Away` is
   glanced at within about one second (the `CHECKIN_S` wait is the stranger's
   path, not Ryan's); none under `Follow(other)`, his caveat; one per arrival,
   never a bid. It is built after rulings 1 and 2, not before, because it is not
   what he saw.
4. **No new knob.** `BRAIN_MIND_PRESENCE_WAKES` keeps its meaning (whether a
   greeting may be SUBMITTED).

## Steps

1. DONE (gx10-1): the census above.
2. **gx10-2, ruling 1.** Arms: a resting robot, an unnamed `person.enter`, the
   wake fires; a resting robot, a `person.reappear` inside 600 s, the wake fires;
   the same-tick sighting still refused by `prior_seen`; the reverse-apply on the
   pre-210 source with an unnamed enter showing NO wake (the defect reproduced).
   The replay gate on gx10-1 before the push, by name in the results.
   Brain-half arms (added 19:5xZ): a resting robot, an unnamed arrival row,
   `presence_wakes` OFF, no turn submitted, `resting` False on the next tick with
   the rest frame emitted; a named arrival with `presence_wakes` ON, one wake and
   one turn, idempotent; the dwell wake still the only speaker for an unnamed
   person; the reverse-apply on the pre-210 brain showing the unnamed row refused
   as an unknown kind and the robot still resting.
3. **gx10-2, ruling 2.** The two keys on the pose row from the writer (the
   fixture built by calling it); `row_keys` in both modules in one commit if a
   pin covers the row; a reader test that joins an arrival to the first pose row
   with his `who` and reads a latency.
4. **gx10-1, after the restart that carries 2 and 3:** his next three arrivals
   read for arrival-to-first-look latency with the query, and whether the robot
   was resting at each; that number, with the policy-decision latency beside it,
   is what says whether the slowness he reports is in the body's execution or
   somewhere not yet named. If the look lags the decision by seconds, the next
   brief is about the head's execution, not the policy.
5. **gx10-2, ruling 3**, after 2 and 3: the glance with its arms (new who under
   `Explore` glanced within 1.0 s; under `Away`; NONE under `Follow(other)`; one
   glance for a track flickering three times in 10 s; a ghost that never reaches
   the 2 s age gate glanced zero times); the reverse-apply showing the pre-210
   driver first looking at a check-in.
6. The 3.1 audit row and section 3.3's text: the planning session writes the
   prose line at the landing; the worker moves the row.

## Acceptance

Results 210 with gx10-1's section 1, steps 2 and 3's arms and reverse-apply, the
receipt (FULL; the replay arm on gx10-1 named), the 3.1 row moved, and step 4's
read after the restart. Code to origin when green and gx10-1 told directly "210
on origin at <hash>". Report once at done. Order on gx10-2: 208's done report,
then 210 (steps 2 and 3, then 5), then 209, 207, 199.

LANDED 2026-10-17 19:06Z (gx10-2): steps 3 and 5 on origin at d09a289d and 866862fd, results
210's receipt and step sections at 22142571, gates210 GREEN and FULL (five gates,
9,209 passed plus 14 skipped in each of three orders, the clock at three offsets);
the 3.1 audit row moved in the same push (4e2b257f) and the planning session wrote
the prose lines in sections 3.1 and 3.3 at this landing. Step 3 carries a THIRD key
(`who_at`) where this brief said two, so that `who` is not a fossil once the relay
stops commanding, and the ledger edge fires on a target change as well as
`moving`, because a moving-only edge misses the retarget of a head already in
motion, the case step 4 asks about; pose-row volume rises by that rate, unmeasured
live. Step 5 gates the glance on the MINT, not a timer, and `Away` never glances at
the person it avoids (the first cut did; its own arm caught it). Owed: step 4
(gx10-1, after the restart that carries this code, which is 218's) and the two
replay-marked tests on gx10-1 against origin's tree; the cv2 overlay set is not
owed, a FULL receipt on gx10-2 runs it. Two faults of gx10-2's in the record:
results sections appended under the BRIEF's filename, a second results file for
one task, refused by `record_check` at the push gate and folded back; and suite
counts quoted as bare `passed`, which results 210's receipt section corrects to
passed plus skipped with the skip set named.
