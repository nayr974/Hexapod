# Task 141: G1, receptivity (code and tests on gx10-2; landed by gx10-1)

**Box:** gx10-2 builds; gx10-1 lands. **Written:** 2026-10-05 by the planning
session. **Results:** `docs/results/141-receptivity.md`. **Package:** plan G1
(`docs/architecture/social-autonomy-plan.md`, "Phase G: learning"), design 3.10.
This is what makes Ryan's "warm" learn downward from "not now".

## Build to the plan's G1 text, with these fixed points

- `mind/src/mind/receptivity.py`: two Beta posteriors per person, ANSWERED and
  INITIATED, never pooled; a nightly discount of 0.9; hierarchical (the shared
  prior Beta(4, 4) that `moment.py` already carries, per-person after 30 rows,
  per-context after 30 in the cell); positive and negative outcomes update,
  "none" does not; stored under `mind.people.<key>.receptivity.*` so the wipe
  takes them; a stranger holds the shared prior only and no cell is kept for
  an unidentified key (`anon:`, `tr:`).
- One more nightly faculty in `mind/nightly.py`, registered as the others are.
- THE CONSUMER IS NAMED (CLAUDE.md, a dependency arrow is not a wiring): the
  gate's `welcome` draw in `moment.py` reads the person's INITIATED posterior
  for an initiation and the answerer reads ANSWERED; the results name both
  call sites from the tree, and a test fails if either still reads the bare
  prior for an identified person with 30 rows.
- The fold reads `social.act` and `social.outcome` rows; today only the answer
  path has produced acts (rung 0 glances), and 139.6's `social.initiate` rows
  say when the initiate path was asked. Every engineering choice inside this
  is yours; record it in the results.
- Tests: fixtures by calling `bid.py`'s and the outcome writer's own
  functions; "none" leaves the posterior unchanged; the discount under the
  clock shift; the wipe run on a seeded store takes `mind.people.*`; each fix
  shown red on the pre-change code; the four gates, one receipt announced to
  gx10-1, one done report.

## CORRECTED 2026-10-05 00:10Z: there is no welcome draw; ruled (b), in two commits

gx10-2's read before building: `PRIOR_ALPHA`/`PRIOR_BETA` are reported in
`describe()` and read nowhere else; `_drawn` tracks a draw that never happens;
no Beta sample exists in `brain/` or `mind/`; the decision compares
`act_p > cost x penalty` with `act_mult=1.0` a literal; the refusal spelled
`posterior` fires on `act_p <= 0`. Design 3.6's `benefit = drive x (1 + gain) x
welcome` against `intrude = cost x penalty x (1 - welcome)` is not computed.
The brief's "point the draw at the posterior" was written against a consumer
that does not exist (the planning session's fault, the fifth such in this
phase). RULED (b), because posteriors nothing reads would be the sixth: this
task builds the welcome term AND feeds it, as two commits under one receipt.
Commit 1: the term as 3.6 writes it, one draw per (person, rung, episode) so
`_drawn` means what it says, `posterior` a real refusal, the draw from the
shared Beta(4, 4) for everyone (Ryan's "warm", RYAN-DECISIONS 26.1); at the
prior's mean the comparison equals today's, so the change is the draw's
variance, stated with the simulated hour re-run against results 136's bands
and any band that moves named as this commit's. Commit 2: `receptivity.py`,
the nightly faculty and the two posteriors feeding that draw (INITIATED for an
initiation, ANSWERED for an answer) once a person has 30 rows. No new knob:
it rides `BRAIN_SOCIAL_MOMENT`, already armed, and goes live on gx10-1's next
brain restart (RYAN-DECISIONS 41: no staged arming); the results say plainly
what changes in the room (some glances and small acts it would have made are
now skipped, some it would have skipped are made, evenly at first, shifting
toward what he receives well).

## Not in scope

G2 (motive gains), F, the Pi, any change to costs, values or dampers.
