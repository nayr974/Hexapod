# Task 11: brain slice 2, the gates, recall, the live blocks, the prelude

Slice 1 gave the brain a text turn and slice 1.5 (task 10) put the robot's
speech on the GX10. This slice gives the brain the rules that decide
whether to answer at all and what it knows when it does: the three gates in
order, structural silence, rest as a scalar, recall against the store, the
live blocks in the volatile tail, the daily prelude in the stable prefix,
and the scheduler skeleton with the 04:00 boundary. Everything here is
specified by `docs/rules/brain-core.md` with its port notes, and by
`REWRITE-PLAN.md` 6.1 as corrected. No mind, no tools beyond the read-only
recall the gates need, no perception; the presence gate runs on the store's
state and is fed by hand in tests.

Part A first, because it is the latency item the last task exposed and it
is bounded: with decode held, the TTS engine's first chunk for a driven
clause took 2.1 s against 0.56 s measured standalone. Find the 1.5 s.

Results go to `docs/results/11-brain-slice-2.md`. Logs and measurements
under `bench/11/`.

## Part A: the driven first chunk, 30 minutes

Same container, same clause text, four measurements with the 1 Hz sampler
and timestamps at every hop, Tier A idle:

1. The task 05 harness against the container directly, chunk 8, the same
   ten first clauses task 10 used: time to first chunk.
2. The gateway's TTS adapter alone, same clauses, same container: time from
   adapter call to first chunk received.
3. The full driven path with a stub run engine that emits one clause and
   stops: time from clause cut to first chunk sent to the Pi.
4. Same as 3 with Tier A decoding an unrelated request in the background.

Report the four p50s side by side and name the hop that holds the missing
time. Candidates the results file must rule in or out: the `instruct`
field's effect on the container's first chunk, the speaker-embedding path,
HTTP connection setup per request, the adapter's read buffering, and the
gateway's own scheduling on the brain's event loop. If the hop is in our
code, fix it in this task and re-measure arm 3; if it is the container,
record the number and the knob that would move it, and stop.

## Part B: the gates, in order

`brain/turn/gates.py` and its callers, per `brain-core.md`:

1. **Voice-presence gate.** Drop a voice turn when the room state is fresh,
   the camera is reported ok, and the room is empty. Room freshness and
   occupancy come from `state` rows perception will write in Phase 4; this
   task defines the row shapes in `docs/contracts/store.md` (a short
   addition) and a test fixture writes them. Mode knob: off, shadow,
   enforce; default shadow (log the decision, admit the turn) until
   perception exists.
2. **Rest name-gate.** Rest is a continuous scalar with hysteresis; when
   resting, a turn that carries the wake name wakes, anything else stirs.
   The wake name and its aliases are a knob seeded from RRRobot's
   substitution table (`Reggie`, `Reachy`) and the rest constants from the
   rules doc, port notes respected.
3. **Floor gate.** Name or solo bypass; otherwise the Tier B classifier's
   verdict under a 1.0 s deadline through the model gateway, with the
   deterministic `floor_score` margin deciding only when the classifier is
   unavailable, late, unparseable, or the robot is mid-reply (the code's
   precedence, D3). The classifier prompt is the RRRobot one, carried, with
   its source cited. Floor engagement decay and the busyness bar with their
   constants.
4. **Structural silence.** The `STAY_SILENT` head-hold classify with the
   512-char fail-open, producing the `silent` terminal.

Each gate records its decision on the `runs` row (`gate` column) and
emits the ack and terminal shapes the body contract requires for a dropped
turn. Tests: `tests/rules/test_gates.py`, table-driven from the rules doc's
constants, plus the classifier deadline with a slow stub.

## Part C: recall

`brain/context/recall.py`: bge-small through the gateway's `embed` path (a
small addition to the model gateway contract: an in-process embedder, not
an engine call, since the model is 30 MB and CPU is fine), sqlite-vec plus
FTS5 over `turns` and `ledger` text, one call, 0.4 s voice deadline through
the store, results rendered as the recall block. Embeddings are written by
this module after the source row exists (store rule 6). Measure recall
latency over the store as it is plus 50,000 synthetic rows.

## Part D: the live blocks and the prelude

1. `Now` (already), `Room model` and `Self` blocks rendered from `state` and
   `entities` rows in the rules doc's formats, sized to the 500-token tail
   together with recall and the user text; truncation order recorded.
2. The daily prelude: rendered once per session into the stable prefix
   after the bootstrap files (REWRITE-PLAN 6.1, the task 08 decision), with
   the prefix re-padded to the 1,600 boundary and re-warmed at the 04:00
   boundary. Test that a prelude change moves `cached_tokens` by exactly
   one block's worth on the next turn.
3. The rendered markdown views (`SELF.md`, `ROOM.md`) written by the store's
   view hook from the same rows, never read back.

## Part E: the scheduler skeleton

`brain/scheduler/`: jobs from a `jobs.yaml` in the RRRobot shape, per-job
misfire policy, after-guards, boot catch-up that skips jobs killed mid-run
and runs the missed 04:00 boundary (D9), one instance per job, wall-clock
caps, all recorded on the `jobs` table. Only two jobs in this slice: the
04:00 boundary and the prefix re-warm it triggers. Tests: table-driven with
a fake clock over the rules doc's scheduler section.

## Part F: on the robot

Deploy nothing new to the Pi. Restart the brain unit with the slice, warm,
and run ten harness-fed turns through the driven path as task 10 did, with
the gates in shadow mode, recall live, and the live blocks populated by a
fixture. Report the same table as task 10's addendum continuous arm, plus
uncached tokens per turn (the tail is now full) and recall latency per
turn. If Ryan is at the robot, ten spoken turns as well, and one where he
says the wake name while the robot is resting.

## Acceptance

- Part A's four numbers and the named hop, with the fix if it was ours.
- Gates, recall, blocks, prelude and scheduler each with their table-driven
  tests passing; `make test` and `make lint` clean.
- Part F's table with uncached tokens at or under the 500-token tail plus
  the recall block, and recall under 0.4 s.
- The store contract's additions recorded.

## Ryan's parts, none blocking

- The persona files (`SOUL.md`, `IDENTITY.md`, `USER.md`) from the Mac's
  reachyd workspace, still open; the gates work without them but the robot
  will answer in the placeholder persona until they arrive.
- Spoken turns if at the robot.

## Out of scope

Tools and the tool loop, the mind and its engines, perception, the
console API, body protocol v2, integrations, and any engine or model
change. If something blocks a step, record it and continue.
