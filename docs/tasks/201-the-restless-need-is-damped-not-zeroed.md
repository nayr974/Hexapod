# Task 201: the restless need is damped at night, not zeroed (gx10-1, after 191's receipt; code to origin when green; PUBLISHED IN ONE GATED RESTART WITH 202, after gx10-2's message that 202 is on origin)

Box: gx10-1 (`mind/src/mind/drives.py`, its readers in `brain/src/brain/mind_loop/`,
tests; publish by ONE gated restart carrying 201 and 202 together, after gx10-2's
message that 202 is on origin; the receipt LIGHT under 193 unless the classifier
says otherwise). AMENDED 2026-10-16 09:28Z from gx10-1's census (its 09:3xZ report): step 2
replaced, citations corrected, the acceptance widened; the earlier text is in
git. Results: `docs/results/201-the-restless-need-is-damped-not-zeroed.md`.
Author: the planning session, 2026-10-16. **Serves `docs/architecture/personality.md`
sections 5.2 and 4.1** (a need is a quantity, never a switch; the inner life
reads a real need); it moves the 5.2 row's note and the 4.1 row's note at the
publish. Ruled by Ryan, RYAN-DECISIONS 83, verbatim: "No hard counters or
timers, only triggers and pressure up or down on needs."

## Why (results 200, gx10-2)

`drives.restless_level` (`drives.py:146-150`) returns 0.0 outright in quiet
hours (23:00-08:00 America/Vancouver) and when there is no anchor. That is the
one gate in the mind that DESTROYS the quantity rather than opposing it: the
social gate already carries quiet hours as a damper (`W_QUIET` 22.0 against an
act bid of 16.0, `gate.py:326-336`), so the night is met there without a
door, and a sufficiently starved need could in principle still win, which is
the gradient Ryan asked for. (The quiet damper is assigned at `gate.py:156`
inside `dampers()`; `:326-336` is `drive_net`, the formula.)

THE NIGHT IS NOT THE DAY'S PEAK (gx10-1's arithmetic, verified at the writer):
the 0.2058 daytime peak is small because `last_engaged_at` keeps being reset
while he is around (`mood.py:1206,1208`); at night nothing resets it, so from a
23:00 anchor the ramp crosses 0.6 at 01:36 and sits at 1.0 from 02:30 to 08:00
(384 of 540 night minutes above the floor, 330 at full). The floor is crossed
EVERY night once the need is real, which is why 201 publishes only with 202. Every later step of the inner-life redesign (202)
reads a real need only after this one lands, which is why it is first and on
its own.

## Steps

1. `restless_level` ramps on time since engagement whatever the hour (the
   `RESTLESS_AFTER_MIN` 75 to `RESTLESS_FULL_MIN` 210 ramp unchanged); quiet
   hours stop being a condition inside the need. The no-anchor case stays 0.0
   (no engagement ever recorded is a different fact from night).
2. **No damper goes on the need.** A need is a quantity (5.2) and the night
   lives in the gate (3.5, W_QUIET and rest depth), which 202 puts the inner
   life under. The earlier step 2 ("a reader that would fire at night gets
   W_QUIET's equivalent in this landing") is WITHDRAWN on gx10-1's arithmetic:
   `restless_level` is clamped to [0, 1], so a subtraction d on the level moves
   the floor to 0.6 + d, which is a cliff whose location is d (fires at 02:03 at
   0.20, at 02:30 for ever at 0.40) and a hard door at d >= 0.41; a subtraction
   on a saturating quantity is not a gradient. A slower night ramp (the time
   axis) is NOT taken either without Ryan's word (RYAN-DECISIONS 86): it puts the
   night into the need as well as the gate, two places for one damper. The
   census (28 production reader sites in 14 files, one call chain
   `restless_level` -> `levels` -> `tick` -> `state.mind.drives` every 600 s,
   zero readers in perception/ or body/) goes into results 201 with each reader's
   night behaviour after the change, by name:
   - the quiet trigger (`inner_life.py:379-387`, floor `:165`, gap `:166`):
     REMOVED by 202 before this is live, so it never fires at night;
   - the explore cadence (`moment.py:1119-1139` -> `:1294-1296` ->
     `explore_period_s` `:374-423`): the night band goes from (40, 100) s to
     (6.4, 16) s in an empty room while dozing (rest depth stretches it, full
     sleep stops it at `render` `:313`). ACCEPTED as the design (a restless robot
     looks around; rest damps it; sleep stops it); the first night's read is the
     head-move rate per hour by rest-depth band against the previous night's,
     with the query, and the figure goes to Ryan under 86;
   - becoming's chronic floor (`becoming.py:772-782`, `CHRONIC_FLOOR` 0.45
     `:161`): structurally unreachable today (0.2058 x 15/24 = 0.129), reachable
     on any quiet day after; ACCEPTED (a robot alone nine hours a night is
     chronically understimulated, and the identity corpus saying so is 7.3
     working); the first corpus that lists it is read in the record;
   - the route gate (`route_effects.py:270-276` -> `gate.need_gain` ->
     `gate.clamp_gains` `:259-275`): already scales a positive gain to 0.0 in
     quiet hours; nothing to do;
   - `brief.py:318-331`'s WANTING line and `self_block.py:235-256`'s Needs line
     start naming the need at night; no gate, no action; named in results 201 so
     a 3 a.m. transcript is no surprise.
   Any reader the census finds beyond these is listed the same way.
3. Tests by calling the writer: the level at 03:00 Vancouver after 156 minutes
   of disengagement reads 0.6 (today 0.0), the no-anchor case still 0.0; the
   reverse-apply shows the night zero; a test drives the mood row's
   `$.drives.restless` through a night tick and asserts it non-zero;
   `tests/rules/test_mind_drives.py:159`'s `(400, 2, 0.0)` case, the one
   assertion pinning the night zero, flips to the ramp's value.
4. The restart's step line names the span and the mode, prints the first mood
   row's drives after the boot, reads the first `mull` decisions of the night
   by outcome (performed, held by which damper, refused by cost; counts), and
   prints TWO live facts without which the first night is unreadable: whether
   `last_engaged_at` holds still between 23:00 and 08:00 (`mood.py:1205-1208`
   resets it on any presence-set change; a flapping anchor sawtooths the whole
   table above), and whether `rest.resting` is true through the night
   (`turn/gates.py:832`; `moment.py:871-879`'s docstring is stale).

## Acceptance

Results 201 with the reader census as above, the two drives, the restart's
step line, the 5.2 and 4.1 notes moved, AND the prose that pins the night zero
moved in the same push: `docs/rules/mind-affect.md:221` (rule 102's row, "0 if
no last_engaged_at or quiet"; no test parses it), `drives.py:147`'s docstring,
`test_rearm_sequence.py:977-987`'s comment (its assertion keeps passing while
its reason becomes false). Report once at done.
