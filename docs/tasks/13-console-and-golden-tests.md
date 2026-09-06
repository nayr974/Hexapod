# Task 13: the minimal console, and the golden tests

Phase 2's deliverable in `REWRITE-PLAN.md` section 7 is the brain core with
the voice gateway and a minimal console, gated by the golden tests, the
rules tests, the contract tests and the desk TTFT. Slices 1 to 3 built the
core and the gateway; the rules and contract suites exist. This task closes
the phase: the console API and a minimal SPA over it, so Ryan can see what
the robot is doing and tune it without reading logs, and the model-free
golden tests ported from RRRobot, which Phase 0 listed and nothing has done.

Specification: `docs/contracts/console-api.md` (the routes, the event
stream, the rules), `docs/contracts/store.md` (`knobs` is the only tuning
write path), `REWRITE-PLAN.md` 6.5 (the console's scope, carried from
`web2`), and RRRobot's `brain/tests/` for the golden suites.

Results go to `docs/results/13-console-and-golden-tests.md`. Logs and
measurements under `bench/13/`.

## Part A: the console API

`brain/console/`: every route in `docs/contracts/console-api.md` on the
brain's HTTP listener, the bearer token from the env file, the SSE stream
with its 1,000-event ring and `Last-Event-ID` replay, the knobs write path
with validation against `type`, `min`, `max`, `choices`, the robot actions
mapped to body-protocol frames or systemd, the perception proxies returning
the contract's "unavailable" shape until Phase 4, and the `health` object
covering the brain, the four engine units, the store, the integrations and
the prefix state. Every write is a `ledger` row with `source='console'`.

The OpenAPI document generated from the app is checked against the
contract's route list in a test, both directions. The one design decision
left open: the voice-clone route writes into the TTS unit's voices
directory; record the path it uses and the restart the unit needs.

Tests: `tests/contract/test_console_api.py` per the contract's list, on a
seeded store with the gateway stubbed.

## Part B: the minimal SPA

`console/`: one static bundle served by the brain at `/console/`, built
with whatever the worker records as the smallest sensible toolchain (a
single-file app with no build step is acceptable; if a bundler is used, its
lockfile is committed and the build is a `make` target). Views, in the
order `REWRITE-PLAN.md` 6.5 lists them, minimal versions only:

1. Overview: health, the five units, integrations, the current session,
   the last run's state and timings.
2. Live transcript and run stream from the SSE feed, with the gate trace
   and the timings per run.
3. Runs and jobs ledgers, filterable, with the after-guard state.
4. Knobs editor with types and bounds, writing through the API.
5. Health, with the engines' `/health` bodies.

Galleries, enrollment, voice clone management, STT substitutions, robot
control beyond start, stop, volume and mute, and the perception views are
Phase 7 and are not built here; the routes exist and the views show
"not yet".

Record the bundle size, the load time over the LAN from this Windows box
(Ryan opens it in a browser), and a screenshot of each view into
`bench/13/`.

## Part C: the golden tests

RRRobot's `brain/tests/` holds the model-free golden suites the plan
counts. Port every test that exercises a rule or contract the new brain
carries: the run state machine, the gates, compaction, the floor score,
rest, the scheduler, the body-protocol frame shapes, the substitution
table, the turn-end paths. For each RRRobot test file record: carried
(ported with the assertion intact), re-derived (the rule changed by a
decision in the plan or the rules docs, with the decision named), or
dropped (the code it tests is gone, with the reason). Ported tests live
under `tests/golden/` with a header citing the RRRobot file and commit.
Report the counts, and any carried test that fails against the new brain,
which is either a defect or an undocumented behaviour change and gets a
line in the results either way.

## Part D: the Phase 2 gate

State each gate item from `REWRITE-PLAN.md` section 7, Phase 2, with its
evidence: golden tests pass; rules tests pass; contract tests pass on both
sides against the existing Pi app (the deployed play-only Pi counts as
the other side; cite task 09 and 10's connect records and this task's
console test of the body frames); TTFT at the desk at or under 1.5 s (cite
the most recent harness-fed table, and if Ryan is at the robot, ten spoken
turns with the console open, screenshot included); Roon and Home Assistant
tools present when reachable and gone when not (cite task 12 Part D and,
if Ryan has supplied credentials, one live toggle). Where an item does not
hold, say so and what would close it.

## Part E: session history (added 2026-09-06)

Part C found the prompt carries no conversation history at all, which
Phase 2 cannot pass without. Append-only session history goes between the
prelude and the live blocks, in the stable region, reseeded when the
appended history crosses one engine block (`REWRITE-PLAN.md` 6.1, the
rule from task 01's cache granularity) so `cached_tokens` grows in whole
blocks; the tail stays under 500 tokens. Ten harness turns showing
`cached_tokens` stepping up by one block as the history grows, and a
transcript proving the robot answers a follow-up that depends on the
previous turn. The five carried-failing golden tests are ruled on in the
results: preempt implemented, the bind guard and the sync-handler guard
fixed, the SAY: case fold documented as a change, the decline sentinel
recorded as a rule the wake split brings.

## Acceptance

- Part A's routes all exist and the OpenAPI-versus-contract test passes.
- Part B's five views work from a browser on the LAN with the token, with
  screenshots in `bench/13/`.
- Part C's counts and the carried-failing list are in the results file.
- Part D's gate statement is written, item by item.
- Part E's ten-turn table and follow-up transcript are in the results.
- `make test` and `make lint` clean.

## Ryan's parts, none blocking

- Open the console from this box when it exists; the worker posts the URL
  and the token's location. Say what is missing that you would use daily.
- Home Assistant and Roon credentials, and the persona files, still open.

## Out of scope

The mind, perception, body protocol v2, Phase 7's console views, and any
engine or model change. If something blocks a step, record it and
continue.
