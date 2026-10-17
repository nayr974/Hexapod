# Task 212: the needs grow slower while the house sleeps (gx10-1)

Box: gx10-1 (`mind/src/mind/drives.py`, the one owner of the night curve, tests;
publish in a gated restart; receipt LIGHT under 193 unless the classifier says
otherwise). Results: `docs/results/212-the-needs-grow-slower-while-the-house-sleeps.md`.
Author: the planning session, 2026-10-17. **Serves `docs/architecture/personality.md`
sections 5.2 and 5.4** (a need is a quantity shaped by the robot's energy, and
night is energy, not a gate; the one night curve the rest scalar already has is
the energy). Ruled by Ryan, RYAN-DECISIONS 86, 2026-10-17 00:52Z, verbatim: "86. I think we should slow them at night." This is
the optional lever gx10-1 proposed in 86 and the planning session recommended
against for now; Ryan took it. The recommendation is withdrawn; the design below
is the lever as a gradient.

LANDED 97b20075 at 2026-10-17T07:10:36Z (gx10-1; results 212; LIGHT receipt green);
PUBLISHED at the 07:22:19Z restart; the first-night read taken 09:00:00.113Z at
the 4x plateau and in the record at results 212 section 13 (d8a748b2): the need
read 0.0 where it would have read 0.19 undamped, the multiplier on the row.

## The design

- The stimulation need (and connection, which has the same shape; growth is
  days-scaled and is left alone, the worker says why in one line) GROWS SLOWER at
  night, by the SAME curve the rest scalar's circadian energy uses
  (`brain/src/brain/turn/gates.py:204` `REST_CIRCADIAN_CURVE`: 1x by day, 2x at
  23:00, 4x flat 01:00 to 05:00, back to 1x by 08:00, on the robot's LOCAL hour).
  The need's ramp is divided by the curve's multiplier at each instant, so a need
  anchored at 23:00 with nobody around never reaches the inner life's floor by
  08:00 while one disengaged since dinner does (gx10-1's own framing in 86). A
  gradient, not a switch; no new clock window, no second curve (83: "No hard
  counters or timers, only triggers and pressure").
- ONE OWNER. The curve lives in one module both the rest scalar and the drives
  import; today it sits in `brain/turn/gates.py`, which `mind/` must not import.
  The worker moves the constant to the module that both can import (its choice,
  recorded with the reason), with the rest scalar's reader unchanged in
  behaviour (its tests green untouched) and the two definition SITES found by
  AST and asserted to be one (the 183 rule).
- THE KNOB. The rest scalar's curve is behind `BRAIN_REST_CIRCADIAN` (an
  ALLOWLIST knob, default OFF, `gates.py:442-443`). The needs follow the same knob
  state, read from the live child's environ at the restart and printed in the
  step line: off, the curve is 1x and the needs grow as today; on, both slow
  together. If the knob is OFF on gx10-1 at the publish, 86's night read
  measures nothing of this lever and the results say so; turning it on is
  operational and is taken at the step line (nothing is held for Ryan's word),
  READ 2026-10-17 01:55Z (gx10-1, at the 01:44Z restart, from the brain child's environ by
  the one name): `BRAIN_REST_CIRCADIAN=1`, ALLOWLIST parser, so the knob is ON
  and this step needs no flip and names no passenger; the step line still prints
  the live value. The curve is 1x from 08:00 to 21:00 PDT, so a `tau_s` read by
  day cannot tell it from the default; it is proved only in its band (below).
  with the rest scalar's own change in behaviour named beside it as the
  passenger it is.
- THE NEED'S ROW carries the multiplier it grew under, so a night's figure can
  be read from rows and not re-derived (the counter-that-cannot-be-read rule,
  results 208 14.1).

## Tests, red first

1. The night arm: an anchor at 23:00 local with no exchange, the clock driven to
   08:00, the need below the inner life's floor throughout; the same anchor under
   a flattened curve (the mutant) crosses the floor at about 01:36 (201's own
   arithmetic), so the arm is red before the change and the mutant is caught.
2. The dinner arm: an anchor at 18:00 local reaches the floor before 08:00, so
   the lever slows and does not switch off.
3. The day arm: between 08:00 and 21:00 the growth is byte-identical to today's
   on the existing fixtures (a mutant that slows the day goes red).
4. The knob arm: with the knob off the curve is 1x and arms 1 to 3 reduce to
   today's behaviour; with it on they hold; the fixture sets the knob the way the
   robot runs (the pipeline-default rule).
5. The one-owner pin by AST; the row's multiplier field asserted written.
The fixtures drive the clock in the robot's zone through the production path
(the circadian read on LOCAL hour), never by assigning a multiplier.

## Arms 1 and 2 re-shaped on the measured curve (2026-10-17 05:17Z, gx10-1's stop before building; ruled)

gx10-1 computed the real crossing with the real `circadian_mult` and constants
(floor `RUNG_COST[RUNG_MULL] / VALUE_PER_RESTLESS`, `ramp(75, 210)`): a 23:00
anchor crosses at 07:40 local under the curve and at 01:48 flat (not 01:36; the
brief's figure implied a floor of 0.60), and an 18:00 anchor crosses at 20:48
either way because the curve is 1x until 21:00. So the brief's 'never reaches the
floor by 08:00' is STRUCK as the planning session's arithmetic error, and: arm 1
asserts the DELAY (the crossing moving from the flat instant to the curved one
under the same anchor), both endpoints DERIVED from the constants, no literal
times; arm 2's anchor is derived so the floor falls inside the slowed band; the
ramp divides inside the time integral (`effective_minutes = integral dt /
mult(t)`), never `elapsed / mult(now)` (CORRECTED 2026-10-17 05:58Z, gx10-1's measurement
after its own arm went red: the curve rises linearly 1.0 to 2.0 from 21:00 to
23:00 so there is no cliff at 23:00; the pointwise form is NON-MONOTONE, a need
anchored at 17:00 and ignored reading 1.0 at 21:00, 0.33 at 01:00 and 1.0 again
at 06:00, because a growing divisor re-rates time already lived; the integral
never falls). The brief's 01:36 was the RETIRED `QUIET_FLOOR` 0.60's arithmetic;
the live floor gives 01:47:48. The quiet-hours zeroing of the connection need is
replaced by the gradient on the knob's ON path and kept verbatim OFF ('off, the
needs grow as today'; gx10-1's ruling as owner, accepted). The night's figure is
read from `mood_history` rows (append-only, already carrying the levels since 192,
the multiplier taken through the drives row, None when unmeasured), not from a
need's row, which does not exist as an append-only artefact;
the one owner is `mind/common.py` with `brain/turn/gates.py` importing it;
`drives.py:213-215`'s 'sits with Ryan unruled' is corrected in the same push.
Whether the needs should hold until morning is a CURVE change touching sleep
depth: RYAN-DECISIONS 90, nothing here waits on it.

## The first night's read (86's, owed to the record, not to Ryan's yes)

ARMED FOR THE PLATEAU (2026-10-17 01:55Z): the curve's 4x band is 01:00 to 05:00 PDT, which
is 08:00Z to 12:00Z on this box; 2x at 06:00Z, about 1.5x at 05:00Z, 1x by day.
The night read is scheduled inside 08:00Z to 12:00Z, never at 04:00Z or 05:00Z by
analogy with the day-boundary read, where it would measure almost nothing. The
05:04Z day reader carries a `tau_s` witness at about 1.5x as a free second reading.
STRUCK 2026-10-17 03:07Z (gx10-1's correction): the reader as armed carries NO `tau_s`
witness; it reads the five day surfaces and the three `boundary_0400` fire stamps
only. `tau_s` is this brief's quantity, read in its band, never at 05:00Z where
the curve and the default nearly agree.

After the first full night live: the need's level per hour from its rows with
the multiplier beside it, the head's moves per hour by rest depth (86's read),
and the inner life's decisions by hour, against the previous night's rows. The
figure goes to RYAN-DECISIONS 86 as a dated paragraph in plain words.

## Done means

The curve with one owner; the needs dividing by it; the row field; the five arms
with their red-first evidence; a LIGHT receipt; the publish step line printing the
knob's live state; the first night's read armed as a scheduled read, not an
intention. Not done: a second night window typed into drives.py.
