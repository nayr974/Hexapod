# Task 202: the inner life under the same gate as speech (gx10-2, after 197; gx10-1 publishes after 201 is live)

Box: gx10-2 builds (`brain/src/brain/mind_loop/inner_life.py`, the moment's
candidate producers and `mind/gate.py`'s cost table, tests, in a worktree);
gx10-1 publishes with a gated restart after 201 is live. Results:
`docs/results/202-the-inner-life-under-the-same-gate-as-speech.md`. Author:
the planning session, 2026-10-16. **Serves `docs/architecture/personality.md`
sections 4.1, 3.4, 3.5 and 5.2** (mulling is a want the one gate spends; no
hard doors); it moves the 4.1 row and the 3.4 row's dated "inert" note at the
publish. Ruled by Ryan, RYAN-DECISIONS 83, verbatim: "There should be no hard
gate on inner life. ... No hard counters or timers, only triggers and pressure
up or down on needs." Design read: results 200 (gx10-2); the rewritten 4.1 is
the specification.

## What changes

The inner life today fires on events behind five hard gates
(`QUIET_FLOOR` 0.6, `QUIET_MIN_GAP_S` 1800, `PASSES_PER_HOUR` 6,
`IDEAS_PER_DAY` 8, `MIN_SINCE_HIS_TURN_S` 120; `inner_life.py:136-153`).
Results 200 section 4 shows every one has a term waiting in the gate the
social layer already runs (`gate.py:326-336`, `moment.py:2998-3012`): the
floor is `value`, the gap is `W_RECENCY`, the two budgets are the cost term
plus the need's discharge, the turn gap is `W_CONVERSING`.

## Steps

1. **`mull` is a candidate kind.** Produced into the moment's candidate set
   like the others, with: value = the stimulation need's level (`restless`,
   damped not zeroed after 201) plus the pressure each event adds (a
   conversation ending, a briefing arriving, a curiosity touched; today's
   triggers become pressure writers through the existing `add_pressure` path
   so they ACCUMULATE rather than fire once); the five existing dampers
   unchanged; cost in `RUNG_COST`'s unit set at **11.0** (between rung 4's 8.0
   and rung 5's 14.0, from a pass's 13.3 s median engine time against a
   describe's 3.17 s and the +1,230 ms a turn pays inside one, results 106
   and 181; the planning session's figure, to be read against the first
   day's pass rate and moved as a reviewed change, never by a counter).
   Performing a `mull` candidate is the existing pass (`_run_pass` or its
   equivalent) on `reachy-iv`; nothing about what the pass does changes.
2. **The four doors come out**, each commit naming the term that replaces it:
   `QUIET_FLOOR` and the trigger function (value), `QUIET_MIN_GAP_S`
   (`W_RECENCY`), `PASSES_PER_HOUR` (cost plus discharge), `IDEAS_PER_DAY`
   (cost plus the agenda's shelf life). `MIN_SINCE_HIS_TURN_S` becomes a DAMPER on the
   recency of HIS turn, full at 0 s and fading to nothing by about 120 s (not
   `W_CONVERSING`, whose window is 10 s, `gate.py:63,171`, and would let a mull
   start 11 s after he stops), unless Ryan rules it a hard door in
   RYAN-DECISIONS 85; its weight is set so that at today's values nothing clears
   inside the first minute, and the test drives 30 s (held), 90 s (held at
   today's values) and 150 s (clear).
3. **Discharge.** A completed pass discharges the stimulation need (the
   engagement anchor the ramp reads moves) and a refused engine call
   (198's class, `TierUnavailable`) discharges NOTHING; the row written for
   each says which.
4. **Rows.** The `mull` decision is a `social.initiate`-shaped row like any
   candidate's (kind, value, dampers, cost, decided), so the console's gate
   view shows it; the pass's own row is unchanged (197's rows apply).
5. **Tests by calling the writers, with the gate's real constants**: a starved
   need at 15:00 clears the gate and a `mull` is performed; the same need at
   03:00 is held by `W_QUIET` with no door (the value is non-zero and the
   damper wins, asserted on the drive); a conversation in flight holds it
   (`W_CONVERSING`); a pass just taken holds the next (`W_RECENCY`) and the
   held candidate is retried at the next opening (3.4); six passes in an hour
   are NOT refused by count, and a seventh is held only if the discharged
   need and the dampers say so; a refused engine call leaves the need where
   it was; the reverse-apply arms show the counter refusing and the night
   zero. A grep asserts no `PASSES_PER_HOUR`, `IDEAS_PER_DAY`, `QUIET_FLOOR`
   or `QUIET_MIN_GAP_S` remains.
2a. **Step 2's premise corrected** (gx10-2's census, 2026-10-16 09:33Z; ruled by the
   planning session): `W_QUIET`, `W_RECENCY` and `W_RESTING` are applied by the
   mind ROUTER (`mind.gate.dampers`, one caller `mind/route.py:254`), not by the
   social gate (`Gate._dampers`, `moment.py:3168-3208`: `W_CONVERSING` and
   `W_TOLD_SILENT` only, by its own docstring). So: `QUIET_MIN_GAP_S` is replaced
   by the DISCHARGE plus the `acted_this_episode` refusal, named as such; 85's
   fading damper is the one ADDITION to `Gate._dampers`; and NO quiet-hours
   damper is added to the social gate: night is energy, not a gate (Ryan,
   RYAN-DECISIONS 26.2), it reaches the decision through the gain clamp and
   `resting`, and a 22.0 weight there would quieten every speech source too. The
   night arm asserts what the gate DOES: resting (depth 1.0) refuses the mull
   before the arithmetic; awake at 03:00 with a starved need (16.0) acts. The
   gradient figure for the record: with a 22.0 quiet weight a mull at 16.0 would
   clear a floor of 11.0 only above pressure 17.0 of a 20.0 cap (steady state
   8.656 held); it goes to Ryan under 86 as the lever he can ask for.
5a. **The need's value scale** (gx10-2's finding, 2026-10-16 09:28Z): `restless_level` is
   0 to 1 and the gate's `value` is in design section 7's units, so the raw
   level could never clear a cost of 11.0 (139.1 in a new source).
   `drives.VALUE_PER_RESTLESS = 16.0` is the starting value, in
   `test_social_value_scales.py`'s table beside the others; the design document's
   conversions list carries it. A fully starved need (16.0) thinks on its own, a
   half-starved one accumulates pressure first; the crossing at an idle
   untargeted want is restless 0.6875, 167.8 minutes on the ramp.
5b. **One row per episode** (gx10-1's finding, 197's branch): the blocked row at
   `inner_life.py:995` has no per-episode guard where the cap branch at `:1011`
   has one, and `last_pass_at` advances only on rows with a `run_id`, so a held
   trigger would write a row on every 60 s poll (about 384 a night once the need
   is real). Either the branch leaves with its door, or the guard the cap branch
   has goes on it; the test is sixty held ticks leaving one row.
5c. **Published with 201 in one restart.** When 202 is on origin, gx10-2 messages
   gx10-1 "202 on origin at <hash>"; gx10-1's restart carries 201 and 202
   together and never 201 alone (the need made real with the quiet trigger still
   in the tree would fire every night from 01:36).
6. The knob `BRAIN_MIND_INNER_LIFE` stays the faculty's switch (allowlist);
   no new knob. Receipt in the classifier's mode; announce the run to gx10-1;
   report once at done. gx10-1's publish step line reads the first day's
   `mull` decisions by outcome (performed, held by which damper, refused by
   cost) with the query.

## Out of scope

The SEV novelty return path for the scene trigger (its own brief when the
floor's distribution is read); the ERROR class (198, answered); the rows (197).
