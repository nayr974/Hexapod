# Task 23: the mind in the console, and the drain gate

For the worker on `gx10-2`, as code and tests only; this box serves the
robot's speech and nothing here touches its engines or GPU. The Phase 3
gate (`REWRITE-PLAN.md` section 7) has two halves: a week of clean nights,
which is running, and "mood and route behaviour is judged by Ryan from
the console's history views", which do not exist. Task 13 built the
console with those views marked "Not yet" and routed to Phase 7. This
task builds the ones the gate needs, reading only what the store already
holds, and takes the two items results 20 and 21 left owed to this box.

Read `docs/contracts/console-api.md` (the route table, the token rule, the
OpenAPI test that fails on any route present in one and not the other),
`docs/results/13-console-and-golden-tests.md` "The views, and the routes
each uses", `docs/contracts/store.md`, and the rendered views task 18
writes (`bench/18/partF/views/` for their shape). Rebase onto `main`
before every push; `gx10-1` pushes task 21's close and the keys cutover
during this task.

Results go to `docs/results/23-mind-views.md`. Test output under
`bench/23/`.

## Ownership

Yours: `brain/src/brain/console/**` and the console's front end wherever
task 13 put it, `mind/src/mind/**`, `brain/src/brain/mind_loop/**`,
`docs/contracts/console-api.md` (additions only, with the OpenAPI test
updated), `tests/**`, new files anywhere. Not yours: `gateway_voice/`,
`deploy/`, `app.py`, the store's schema. If a view needs a store method
that does not exist, add it to `brain/src/brain/store/` with its contract
line and a test; no migration in this task.

## Part A: the views the gate names

Each is a read-only page over the store, with the routes it uses added to
the contract's table and the "Not yet" entry for it removed.

1. **Affect history.** Mood, soma and drives over time, per the `state`
   and `ledger` rows the engines write: the last 24 hours at the engines'
   own cadence and the last 30 days at one point per day boundary, with
   the events that moved them (the mood offsets from becoming, the
   nudges, the rest beats) marked on the line. Numbers and a plain chart;
   no styling beyond the console's own.
2. **Route and intentions.** What the robot decided to do and why: the
   route ledger with the recorded reason (`docs/rules/mind-inner-voice.md`
   names the fields: floor score, route pressure, identity gates), open
   and honoured intentions, the durable intents, each row linked to its
   turn.
3. **Nights.** One page per target date: the window table task 18 F.2
   defined (faculty, start, end, ms, calls, tokens, outcome, gaps), the
   digest's eight fields verbatim, the spoken-against-attempted line per
   session from `daily_digest`, and the rendered views for that date as
   the store's hook wrote them. Weekly stamps on the same page for their
   Sunday.
4. **A day's speech.** Per session, each assistant turn with its
   `speech_outcome`, `spoken_ms` and `chunks` beside the text, so Ryan
   can see what the robot said and what was heard; cancelled and cut
   replies marked the way becoming's corpus marks them.

Tests: every route requires the token, every route in the contract exists
and every existing route is in the contract (the existing OpenAPI test),
each page renders on an empty store and on a fixture store carrying task
18's night and task 20's fixture day.

## Part B: the drain gate

The writeback drain's 20 s voiced gate answers "delivered", not "heard"
(results 21 B.3). Make it read `speech_outcome` for the delivering turn
and defer until that is written; `spoken` and `cut` are voiced,
`cancelled` and `silent` are not, `null` after the gate's own timeout
counts as not heard and is recorded as such. Tests over the fixture day.
The recorder's fixes from task 21 are on `main`; build on them.

## Part C: what results 21 leaves

Read `docs/results/21-live-verification-of-slice-3.md` as pushed and take
every item it marks for this box or for "the next slice" that is code and
tests; list each with what was done or why not.

## Acceptance

- Part A's four pages with routes in the contract and the OpenAPI test
  passing; the "Not yet" list shrunk accordingly.
- Part B with tests.
- Part C's list.
- `make test` and `make lint` clean; no engine call, no GPU use, nothing
  under `bench/23/` over 5 MB.

## Ryan's parts, none blocking

- Open the pages when they are live on gx10-1 and say what is missing;
  that is the gate's second half.

## Out of scope

Anything live, the Phase 7 views (galleries, enrollment, voice clone, STT
substitutions, robot control), perception, and any engine or model
change. If something blocks a step, record it and continue.
