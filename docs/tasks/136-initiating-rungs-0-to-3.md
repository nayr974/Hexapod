# Task 136: D1 candidates and the held queue, D2 the moment's gate, D3 rungs 2 and 3 (code, tests and the simulated-hour bench on gx10-2; landed by gx10-1)

**Box:** gx10-2 builds; gx10-1 lands. **Written:** 2026-10-02T14:4xZ by the
planning session. **Results:** `docs/results/136-initiating.md`; raw under
`bench/136/`. **Packages:** plan D1, D2, D3
(`docs/architecture/social-autonomy-plan.md`), design 3.5, 3.6.

## Build to the plan's text, with these fixed points

- **D1** (`mind/candidates.py`, `curiosity.py` and `rhythm.py`'s
  `candidates(now, scene)`, the held queue on the moment row that 135 already
  carries: cap 5, TTL 900 s, flushed at the next opening with the gates
  re-checked; pressure with a 300 s half-life). Fixtures from the drives' own
  tick; the clock-shifted pressure test; obligations bypass the queue.
- **D2** (`moment.py`; the formula, dampers and hard gates MOVE from
  `mind/route.py` with their tests, `match_intent`, `fire_intent`,
  `record_bind`, `TOLD_SILENT_RE` and `DURABLE_STATE` staying; `APPRAISE_JOB`
  and `ROUTE_JOB` unregistered when `BRAIN_SOCIAL_MOMENT=1`, PRESENCE and
  RESIDENTS untouched; `tests/rules/test_mind_loop.py:779-781` updated for the
  knob). The rules as the plan lists them, plus the rulings since: the gain
  clamps to <= 0 while rest depth > 0 (RYAN-DECISIONS 26.2 and 33: night
  reaches the gate through A6 and the rest damper, and a resting robot
  initiates nothing); mute is a state with the 1800 s post-unmute damper,
  and mute means stop LISTENING only (RYAN-DECISIONS 27), so a muted robot
  may still initiate at rungs 0 to 3 (the plan's "mute blocks rungs 4-5"
  stands; rung 4 and 5 are speech and not in this task); strangers on the
  shared prior at every rung (26.3 answered: strangers may start
  conversations); no daily cap (26.5). The level a persisted number carries
  is aged by the row's own wall stamp, every remainder has the restart gap
  subtracted, and change is compared on the discrete band (135's three
  restart faults, not to be re-made).
- **D3** (`bid.py` rungs 2 and 3): rung 2 = `Glance` + `emotion curious 0.4`
  + `sfx face_lock` with the tick labelled a stand-in in the row; rung 3 as
  the plan writes it, its `sfx` gated on `beeps`; the mute cue's identity
  test (0.16 against the ack bank) is the precedent for any new cue.
- **The simulated-hour bench** (CPU only, this box): an hour of simulated
  scene rows at the prior, reporting bids per hour by rung, idle and
  focused, against the pre-registered bands the design's HRI review asked
  for (design 7); the bands are written into results 136 BEFORE the bench
  runs, with the test or interval that puts a result in each band; the bench
  is interleaved idle/focused, never two blocks; n chosen so the bands can
  be told apart, with the power line beside it.

Knob: `BRAIN_SOCIAL_MOMENT` (the pipeline knob 135 already declared; every
helper reads the live value, off). Lands with 135 in one gated brain
restart on gx10-1, after 130's measures and the scene's arming; untested on
the robot until then, and the results say so.

## Rulings taken while building (2026-10-02 14:44Z)

- D1 and D3 are one commit; D2 is its OWN commit and receipt (about 400
  lines move across a package boundary and two live-loop jobs are
  unregistered under the knob; a refactor mixed with features defeats a
  bisect). D1 reuses `mind/route.py`'s pressure (`decay_pressure`,
  `add_pressure`; the live loop's caller) and asserts the identity rather
  than re-implementing it; the brief's wording that read as a second
  pressure is corrected by this.
- **The bands are written NOW, from the design's text, before D2 exists:**
  design section 7 and the HRI review's pre-registered reading are a
  prediction about BEHAVIOUR, not about code, so writing them before the
  gate is built is the meaningful pre-registration and writing them after
  is not. They go into results 136 as their own commit (bids per hour by
  rung, idle and focused, with the test or interval per band and the power
  line beside the n), then D2 lands, then the bench runs against them.
- A curiosity candidate carries a TARGET only when exactly one person is
  present (with two, picking the first roster key is the invented join);
  what an untargeted curiosity is worth at the gate is D2's question.

- **D2's destination corrected (2026-10-02 16:35Z, gx10-2's read, ruled):** `mind/`
  imports nothing from `brain/` and `brain/` imports `mind`, so the formula,
  dampers and gates cannot live in `brain/social/moment.py` and still serve
  `mind/route.py`, which must keep working for every box with the knob off.
  The pure math moves out of `route.py` into `mind/src/mind/gate.py` with its
  tests, and BOTH consumers import it: `route.py` for the knob-off path,
  behaviour unchanged, and `moment.py` for the knob-on gate; one spelling of
  the drive formula, the five dampers, the gains and the hard gates. The
  bookkeeping (`tick`, `load`, `cold_start`, the intent store, `add_durable`,
  `match_intent`, `fire_intent`, `record_bind`, `TOLD_SILENT_RE`,
  `DURABLE_STATE`) stays in `route.py`. The discriminator that the move is a
  move and not a rewrite: the moved tests pass UNCHANGED against the new
  module; a single edited assertion is declared. The results list what moved
  and what stayed. The literal alternative (delete `route.resolve` and the
  knob-off path) is rejected as a one-way knob.

## Tests (the plan's list, under the repo's rules)

The damper invariant seen to fail on a gain-first mutant; one draw per
episode caught by a rate test over the simulated hour; epsilon at the floor;
the refusal fixture of sentences that must NOT match (text in a test fixture
is ours, never his); mute scores nothing at rungs 4-5; a restart reloads
cooldowns; the sequence "opening, rung 0, positive, rung 1, none, cool
down"; fixtures by calling the writers; the audit on a green baseline with
anchor uniqueness checked first; both row_keys modules in one commit; the
four gates on a still tree, the receipt retaken on the union, the skipped
replays named.

## Not in scope

Rungs 4 and 5 (speech: E2, E3), the agenda (E1), F and G, the Pi.
