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

## Not in scope

G2 (motive gains), F, the Pi, any change to costs, values or dampers.
