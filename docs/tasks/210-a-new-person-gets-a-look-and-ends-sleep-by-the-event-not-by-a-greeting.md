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

1. **The arrival wake fires on the DETECTION, named or not.** Both branches of
   `_maybe_enter` (enter and reappear) call `_maybe_arrival_wake`, and the
   `if entity.identity:` guard goes: design 67 says "a new person is detected",
   and a robot that wakes only for a face it has already named is asleep for
   every stranger and for Ryan on the anon rung. The 300 s clause (`prior_seen`)
   stays as the guard against a sighting inside the same tick. Perception code,
   so the receipt is FULL and the replays run on gx10-1 before the push (the
   recordings are there); gx10-2 builds and asks gx10-1 for the replay arm.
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
