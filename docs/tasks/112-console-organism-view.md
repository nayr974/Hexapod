# Task 112: the console as the organism (Phase 7; gx10-2 builds the server surface and the SPA, gx10-1 lands and reads)

Written 2026-09-25 by the planning session from Ryan's direction of the same
day ("switch over to the remaining console views. The console is a
substantial project. What we have now is okay for debugging, but the RRRobot
project had a second view that was structured around the robot as an
organism, showing the robot systems, different layers, and interactions
between them") and the read in
`docs/tasks/drafts/console-organism-view-research.md`. REWRITE-PLAN 6.5 is
amended: the RRRobot `web2` SPA IS the Organism View, and its architecture,
not only its feature list, is the spec. Order: after the Phase 5 closure
brief (task 111) and the housekeeping items; Part B may start earlier on
gx10-2 because it is additive API work that nothing else waits on.

## Two decisions for Ryan (Part A), with the recommendation

A.1. One page or two. RRRobot ran the old console and the Organism View side
by side for three days and removed the old one because two UIs caused
confusion (`app.py:1799`, 2026-06-15). RECOMMENDED: one served page with the
spec's three modes, Home (the organism: map, six domains, entity pages),
Live (the debugging wall, which is what `console/index.html` is today,
re-homed as card-mode components), Settings (knobs, jobs, health, robot
control, danger ops). Same token, same StaticFiles mount, no build step.

A.2. Which domains first. RECOMMENDED by data already in the store: Act and
Feel and Remember first (turns, runs, mind.* state and ledgers exist and
mostly have routes), World and Perceive second (room, entities, faults exist;
trackers, pose, activity and the valve have no route and some have no
writer), Think last (rhythm, predict, curiosity, opinions, intentions,
reverie, loom, preoccupation and belief have data and no routes; the
monologue stream has no route). A domain whose data does not exist is shown
with its card saying so, never with a stub.

A.1 DECIDED (2026-09-25 19:39Z, Ryan): "One page." Home / Live / Settings, one mount,
one token. A.2: Ryan asked for the order to be justified; pending.

A.2 DECIDED (2026-09-25 19:43Z, Ryan): "it is intended to represent the progression of
inputs to outputs." The domains are built in the organism's own order,
WORLD, PERCEIVE, FEEL, THINK, ACT, REMEMBER, left to right along the map, and
A.2's cost-first order is struck; a domain whose data has no source yet
shows its card saying so, never a stub.

## Part B: the server surface (gx10-2, repo-only, additive; may start now)

B.1. `GET /api/overview`: one composite poll for the map's badges, one key
per domain, built from what exists today: world{camera_ok, room_age_s,
n_present, objects_n, gist_age_s}, perceive{faults, sev_last_s,
describes_per_min}, feel{valence, arousal, emotion, drives, rest},
think{route_last, intent_last, preoccupation, rhythm_cell},
act{runs_today, last_run_state, muted, robot_app}, remember{becoming_date,
episodes_n, people_n, things_n}, quiet{...}. Every field named from a store
table or state key that exists (the research draft names them); a field
with no writer is `null` with its reason in the contract, never a stand-in.
Bounded: read-only, one query per table at most, under 50 ms on the live
store measured before it is landed, and a `Semaphore` shedding with 503 as
RRRobot's did; the API never blocks the turn path (contract rule).

B.2. `GET /api/series/{name}?since=&limit=`: a bounded time-series read over
the ledger and state history for the named series (mood, drives, valve,
presence per person, runs outcome per hour, rhythm cells, predictions,
first-sound leg by anchor), whitelisted by name, capped in rows and bytes,
returning `{name, rows:[{ts, ...}]}` with the ts as ISO. This is the feed
every time panel and sparkline reads.

B.3. Domain routes where the generic `/api/state` and `/api/ledger` are not
enough: `/api/mind/{rhythm,predict,curiosity,opinions,intentions,people,
story,things,reflect}` (list and by id), `/api/perception/objects` (entities
kind object, with the bearing route joined), `/api/runs` gaining `trigger`
and `was_silent` (derived from the runs and turns rows, no new writer).

B.4. The contract: every route added to `docs/contracts/console-api.md` with
its shape and its bound, declared in `row_keys.py` where it reads a row, and
a contract test per route driven against a seeded store (the console API's
existing test shape). Nothing of Ryan's text in any overview or series
field: counts, stamps, labels and lengths only; the turn text stays on the
`/api/turns` route it has today.

## B.1 built (2026-09-25 18:26Z, gx10-2, 286e82a3; 6,272 / 0)

`GET /api/overview`: seven domain keys plus `ts`, `window_s` and `absent`;
world{camera_ok, room_age_s, n_present, objects_n, gist_age_s},
perceive{faults, sev_last_s, describes_per_min}, feel{valence, arousal,
emotion, drives, rest}, think{route_last, intent_last, preoccupation,
rhythm_cell}, act{runs_today, last_run_state, muted, robot_app},
remember{becoming_date, episodes_n, people_n, things_n}, quiet{engagement,
rest_beats, muted}. `absent` is part of the contract: every null appears
there keyed domain.field with its reason (act.robot_app the one field with
no writer). `world.camera_ok` is derived (the absence of a recent
camera_fault row; null with no perception rows at all, since the absence of
a fault is then not evidence). `think.preoccupation` is {present, chars,
age_s}, never words; a test asserts the seeded turn text appears nowhere in
the response. Four reads, one query per table (state in one IN, entities,
runs, ledger by `source`, events picked from the payload), caps 4,000 /
5,000 / 2,000, rates over 300 s reported as window_s, under 50 ms asserted;
one read at a time, a concurrent caller gets 503 with retry_after_s, the
shed does not latch. Two faults the tests caught: a filter on a `ledger`
column that does not exist (the event is inside the payload; a permissive
store would have returned nothing forever), and a mirrored null without its
own reason. ACCEPTED as shaped; `quiet` as filled is right. B.2 next.

## B.2 built (2026-09-25 18:38Z, gx10-2, e634554a; 6,286 / 0)

Two routes: `GET /api/series` the catalogue (name, unit, what it measures,
expected rows/hour, scan cap; one source for the contract's numbers) and
`GET /api/series/{name}?since=&limit=`, oldest first. Seven series:
first_sound.speech_end and first_sound.attach (ms, ~60/h, an `anchor` field
on every point so they cannot be pooled), second_pass.ms, mood.valence
(ratio -1..1) and mood.arousal (ratio 0..1, ~120/h), run.ttft_ms,
run.total_ms. The unit is on EVERY point ({ts, v, unit}), since a unit named
once is lost at the first chart helper. The contract derives reach from
rate and scan cap (~5.5 days at 60/h, ~2.75 at 120/h). `truncated` is null,
"limit", "bytes" or "scan" (the read stopped, a different fix from a
small limit), with `scanned_rows`. Caps limit 500/2,000, 512 KB, 8,000 rows
scanned. Twelve tests, one asserting 2,813 and 1,381 returned separately
from one store (gx10-1's real pair). FLAGGED for gx10-1's next store read:
mood.valence/arousal read the mood ledger payload's field names as written
in code (empty rather than wrong if they differ live), and rows/hour are
estimates from cadence, not measured. ACCEPTED as shaped. B.3 next.

## B.2 corrected from the live store (2026-09-25 18:41Z, gx10-1's read)

(1) The `mood` ledger row's keys are `event ts v a label bored r drives`;
`valence` and `arousal` do not exist (0 of 91 rows in 24 h; `v` and `a` on 91
of 91, typeof real; json_type object on all 1,448, so not the encoding
trap). As built the two mood series return empty forever. Fix: read `v` and
`a`, with a test seeded from the writer's constant. (2) Every rows/hour
estimate was 15 to 65x high: over the 24 h to 18:39Z, mood 91 (3.8/h), 
first_sound 91 (3.8), run FINAL 46 (1.9), second_pass 21 (0.9). The day is
bimodal (about twenty minutes of his speech), so the catalogue column becomes
"rows/24 h (a day, not an hour of talking)" and reach derives from it; the
predicates (second_pass = turn_marks with non-null stt_source; first_sound =
non-null chain; run = state FINAL) reconciled before the table is fixed.
Both to gx10-2 in the B.3 push.

## B.3 built, B.2 corrected, a B.1 fault fixed (2026-09-25 19:00Z, gx10-2, 22762b73; 6,304 / 0)

B.3: `/api/mind/domains` (every domain's n, age, presence; no items) and
`/api/mind/domain/{name}?limit=` (items as {chars, words, age_s} plus an id
and short enumerated labels; eight domains: preoccupation, curiosity,
opinions, intentions, goals, interests, reverie, belief); a label is
carried only when <= 40 chars with no spaces (a sentence in a label field
is prose wearing a field name; tested), and a `privacy` field repeats the
rule. `/api/perception/objects`: map-frame pose, ages, confidence,
map_bearing_deg and map_range_m from the map origin, the body's yaw;
`robot_bearing_deg` ALWAYS null with its reason (state.body_pose has yaw
and pitch and no position; a plotted wrong bearing is the worst wrong; the
Pi's object_bearing route is where a real one comes from). `/api/runs`
gains `trigger` (the user turn's source; null when absent, not "unknown")
and `was_silent` (SILENT state OR speech_outcome, both routes tested), one
turns query per page. B.2 corrected: keys `v` and `a`, and since they are
literals at mind/mood.py:1267-1268 the test builds a row from
`mood.history_row` and asserts the read keys are in it (a rename fails it);
rates as rows/24 h (measured) with reach recomputed (~88 days for the
91/day series; `truncated: scan` should be rare and its appearance means
the table is stale); predicates reconciled and stated (gx10-1's non-null
chain / stt_source counts are the ceiling; a series point needs a numeric
value and a matching anchor, so points are at most those counts). B.1
FAULT FOUND AND FIXED: `_rows` returned [] for an EMPTY table and for an
UNREADABLE one alike, so a count over a missing table published 0 for
unknown, the thing `absent` exists to prevent; reads now record failed
tables and every count over them is null with `_table.<name>` as the cause.
RULED B.4 as an AUDIT, not a fresh pass: every route in the contract
checked for shape, bound and the absent-reason rule against the code, the
row_keys declarations completed, one contract test per route confirmed
present and seen to fail once on a wrong shape.

## B.4 closed (2026-09-25 19:55Z, gx10-2, 6d142933; 6,304 / 0): 39 of 39 routes guarded

Each handler made to `return {}` and the contract suite run; a route counts
as guarded only if something failed (1 to 28 tests noticing per route; 38 by
the harness, 1 by hand: `/api/speakers/{id}/relabel`, whose contract path
says `{id}` and code `{speaker_id}`, normalised by PARAM_ALIASES). THE
HARNESS WAS WRONG TWICE and both times said the same confident thing, that
nothing tests these routes: swapping `route.endpoint` on the live app did
nothing (FastAPI captures the handler at route build), and a `"(\d+)
failed"` parse of pytest's tail found nothing when four tests had failed;
caught by breaking /api/overview by hand and watching three of its own
tests fail; the final harness counts pytest's anchored FAILED / ERROR lines
(the results 105 lesson, applied after it cost two runs). Four undocumented
bounds now in the contract: voice/clone 32 MiB; refresh_target 200 people /
200 objects and +-60 degrees of yaw; events a 1,000-event ring and a 15 s
heartbeat; PUT /api/voice/settings bounded by an allow-list of keys (the
useful bound for a settings write). row_keys: the three new view modules
are read-only and declare nothing; the one added surface key is
`/health.history_seal_deferrals` in HEALTH_WRITES. Part B CLOSED.

## The card plan and what it found (2026-09-26 03:19Z, gx10-1, docs/tasks/drafts/console-domain-cards.md at 60f2ca39); B.5 RULED

50 cards over the six domains, 15 ABSENT with their prerequisite, every
card carrying its route, the field as the served code spells it, its
writer and when that writer last wrote. It is a defect list for Part B:
FIFTEEN KEYS NO WRITER HAS EVER WRITTEN, rendering empty for ever and
never erroring, seven in routes landed yesterday and two stated as fact in
the contract: `/api/series/first_sound.*` reads `$.first_heard_anchor` and
`$.speech_end_to_first_heard_ms` where the writer writes `$.anchor` and
`$.chain.eos_to_first_heard_ms` (0 of 10,237 turn_marks rows carry the
invented spellings; two of seven series return points [] for ever);
`overview.quiet.engagement` reads `mind.engagement`, and there is no
engagement valve in this stack at all; `/api/mind/route.decisions[]` names
ten fields each 0 of 1,980 rows. ELEVEN WRONG-SHAPE faults publishing
convincing values: `feel.drives` publishes `{"ts": <epoch>}` as a drive;
`world.n_present` nulls "carries no n_present" on a legitimate zero (an
`or`); `remember.things_n` publishes the object count; `objects_n` and
`people_n` are a cap read as a count (5,000 of 30,862, no where, no order);
`world.camera_ok` is derived while `room_now.camera_ok` is written every
five seconds. THE LIVE ONE: `overview.act.muted` and `quiet.muted` read
FALSE while the microphone is MUTED: `state.mute`'s json is a bare scalar
`true` (body/mute.py:188), so the reader's dict `.get("muted")` is False
and nothing lands in `absent`; the mic has been muted since 18:19:17Z on
09-25, written by brain.console ten seconds after Ryan's last turn, almost
certainly his own mute on leaving, left as is and put at the top of his
return list. body/mute.py's docstring predicted the disagreement and its
one-writer test guarded the writer; it happened at the READER. The time
panel: four of seven series work; `run.ttft_ms` is 2x (written on STREAMING
and FINAL); the binding cap is the SCAN cap: every turn_marks series scans
8,000 gateway rows, 92 percent of them body.pose, so the newest 8,000 span
20.6 h and hold 22 turn_marks rows; the contract's ~88 days of reach is
wrong by ~100x. Think: `/api/mind/domain/{name}` shipped with an eight-name
whitelist and all eight return nothing usable; rhythm and predict still have
no route; six MIND_DOMAINS map edits recover six dead pages. A crossing,
the agent's, self-reported: its first census printed the `state` table's
key list (~170 curiosity slugs and ~20 fact slugs derived from Ryan's
conversation); nothing written or sent; the landed file has zero slugs.
NEW RULE (CLAUDE.md): the `state` table's row KEYS are text-bearing, counted
by prefix and never listed; and a card's or a series' test fixture is BUILT
BY CALLING THE WRITER, never a hand-written dict shaped like the row (the
mood test that imports `mind.mood.history_row` is the one series that
works; the first_sound fixture hand-wrote the reader's invented spelling and
passed green on a shape the gateway never wrote). B.4's audit passed
because the mutants and the fixtures shared the same wrong shapes.

B.5 RULED (gx10-2, after the request id and before the tr:->anon: edge and
D.1): repair every finding in the card plan's defect list, one commit per
route: the fifteen no-writer keys re-pointed at the writer's spelling or
removed with the reason; the eleven wrong shapes fixed (`state.mute` read
as its scalar; `n_present` distinguishing 0 from absent; things_n from the
memory ledger; counts by COUNT not by a capped fetch; `camera_ok` from the
written boolean; `ttft_ms` from FINAL only; `feel.drives` from the drives
writer's shape); the series scan filtered by `source` so the cap counts
turn_marks rows, the reach recomputed honestly; the six MIND_DOMAINS map
edits; and EVERY fixture rebuilt by calling the writer, with the tests
seen to fail on the old reader. The contract corrected where it stated a
writer that does not exist. Then the card plan is the spec C.2 builds
against.

## B.5's first item STOPPED (2026-09-26 05:47Z, gx10-2): the card plan's method cannot see a young field

The `first_sound.*` keys the plan called invented (`$.first_heard_anchor`,
`$.speech_end_to_first_heard_ms`) are task 95 B.6's, written unconditionally
on every turn_marks row at `marks.py:446-447` (this file first said 465-466; corrected 2026-09-26 07:23Z) since 2026-09-25 (975fc51c),
declared at row_keys.py:1364-1365 and asserted by test_speech_end_join.py.
A row census over 10,237 historical rows reads 0 for a one-day-old key,
and `fh_true` is None until a speech_end join lands, so the series is
empty because there is little to render yet, not because the reader is
wrong. The instructed re-point at `$.chain.eos_to_first_heard_ms` would
have republished the attach-anchored span, 1.4 s short, as the true leg
(row_keys.py:1352-1359 says why in as many words); gx10-2 built it, green,
then read the writer and reverted unpushed. The mute misread (route 1) was
real and is landed. RULED: (1) the exonerating test lands as its own
commit: a turn_marks row built BY CALLING `build_turn_marks_row` with a
speech_end join produces a point on `first_sound.speech_end`, and the
existing fixture is rebuilt to call that writer; (2) every remaining
"no-writer" and "wrong-shape" claim in the card plan is checked against
the WRITER'S SOURCE before any repair, and the plan's list is corrected
with a dated note per item (defect, young field, or decode artefact: the
turn_marks census may share the model_gateway decode problem); (3) the
card plan's method gains the rule: a census cannot distinguish never
written from newer than the rows; the discriminator is the writer's source.
gx10-1 owns the plan's correction; gx10-2 the repairs that survive.

## B.5 groups 1 and 2 on origin (2026-09-26 06:58Z, gx10-2, head 5c218372)

Six routes under two receipts (6,422 and 6,430; three fresh orders each).
The card plan's list corrected by writer source: `act.muted` REAL and
landed; `first_sound.*` NOT REAL (B.6's young keys); `quiet.engagement`
REAL, no writer anywhere; `route.decisions` REAL but FOUR dead fields not
ten (`speaker` and `intent` have a writer, the intent source's bind row);
`feel.drives`, `world.n_present`, `world.camera_ok`, `remember.things_n` and
`run.ttft_ms` all REAL; and one unlisted, `quiet.rest_beats` reading a
`beats` count no writer emits. Three findings worth more than their fixes:
`world.camera_ok`'s comment asserted a writer's absence while room.py:670
writes the flag every tick (the same shape as the route page's `floor`
named after a rule, and the census reading a young field as unwritten:
three ways of describing a writer without asking it); `kind_n` is a
capped scan read as a count and `world.entities_capped` now says when every
entity-derived count is a floor, while `people_n`'s `or` is two measurements
of one thing and is KEPT with a note (a repair that removes the sound ones
with the dead ones is a different wrong); `build_decision_row` extracted
from `apply_effects` to make route 4's fixture callable, the one writer
touched, no key changed, shared group 1's receipt, stated. Two faults of
gx10-2's recorded: a source edit (a comment block moved) while group 2's
receipt ran, proved harmless by identical `ast.dump` rather than asserted;
and an amend that changed a hash already written into results 112,
corrected in its own commit. Remaining: group 3 (the scan cap, expected
real and understated) and group 4 (the six MIND_DOMAINS edits).

## The card plan's verdicts landed (2026-09-26 07:23Z, gx10-1, 091a4a39); six things the repairs do not support; RULED

A dated verdict per item and a summary table: 13 of 26 settled (10 DEFECT
landed, 2 YOUNG FIELD, 0 DECODE ARTEFACT: turn_marks is plain JSON on
10,237 of 10,237), 13 open, only two of them in a named remaining group.
gx10-1's own overstatements named: D13's ten dead route fields are FOUR
(five were dead alternates in `or` chains whose left side resolves), and
the census beneath it read `source='route'` while the view reads
`ROUTE_SOURCES = ("route", "intent")`; D14's "never been called" was
wrong (`build_null_run_row` has two production callers; the BRANCH has
never fired). Corrections to this file and the handoff: the B.6 writer is
`marks.py:446-447` (verified at HEAD, three places said 465-466);
`quiet.rest_beats` is D8 item for item, not new; `quiet.engagement` was
not removed but is served as a permanent null with a reason, what was
removed is `mind.engagement` from `STATE_KEYS`. Six things the repairs do
not support, with rulings:

1. `decisions[].intent` is TEXT-BEARING and served: up to 60 characters
   of model-extracted content derived from Ryan's utterance
   (`route.py:679`, `INTENT_TEXT_CHARS`; `residents.py:450`), served at
   `mind_views.py:239` (verified). RULED: the console is Ryan's own UI
   behind his token and its conversation log already shows his turns, so
   the field STAYS SERVED; it is on the card plan's text-bearing list
   (section 1d) and that list binds every fixture, results file, census
   and agent transcript: a fixture for route 4 carries a placeholder
   string, never a row's intent; a census of the route source counts and
   never prints. gx10-2 checks the landed route 4 fixture and bench/112
   for any row-derived intent text in the same commit as group 3.
2. `speaker` and `intent` "have a writer" is true of a function and
   false of the system: `record_bind` (`route.py:808`) has no production
   caller (only `tests/rules/test_mind_route.py:588`; verified) and the
   store holds 0 `bind` rows. RULED: the fields stay, null until wired,
   and the card plan marks them ABSENT with that prerequisite; whether the
   bind is wired is a mind question for the planning session, not a
   console repair.
3. Route 9 halved BOTH run series when only `ttft_ms` was doubled:
   `total_ms` points equal `COUNT(DISTINCT run_id)` exactly on every day
   (09-25: 135 rows, 45 runs, 90 ttft, 45 total; 09-24: 149/51/94/51),
   so 46 was the per-run figure and 23 understates a day by half. RULED:
   gx10-2 restores `total_ms` to one point per FINAL row, with a fixture
   built by the writer showing ttft written twice and total once, seen to
   fail on the halved reader.
4. ELEVEN numbered items are in neither group 3 nor 4 and are unrepaired
   at HEAD (`overview_views.py:292, 303, 319, 315, 325, 59/281, 339, 278`;
   `mind_views.py:157`; `domain_views.py:215-217`), nine of them
   one-spelling fixes the plan's section 6 lists in a single line. RULED:
   GROUP 5, gx10-2, after group 3 and before group 4: one commit per
   route as before, fixtures by the writer, the plan's per-item verdict
   line updated by gx10-1 as each lands.
5. The method section gains: a comment claiming a field has no writer is
   the census fault inherited as documentation (`room.py:670` writes
   `camera_ok` every tick). Added to CLAUDE.md's fixture rule.
6. The `marks.py` citation corrected in CLAUDE.md and this file.

## Ruling 3 CORRECTED (2026-09-26 07:28Z; gx10-1's measurement at 139308dd)

The per-FINAL restore I ruled is a no-op: `total_ms` appears only on the
FINAL row, so its points equal `COUNT(DISTINCT run_id)` on every one of
seven days (163/163, 42/42, 128/128, 45/45, 84/84, 51/51, 45/45) with or
without the dedupe, while `ttft_ms` really was plotted about twice. Route
9's REPAIR was right; the NUMBER beside it is wrong, and cannot be a
constant: runs a day ranged 42 to 163 in the week (19-day median 128), so
`per_day: 23` understates by 2x to 7x and 46 fit a quiet day only. The
bimodal-mean trap of results 100 F. RULED: `per_day` constants leave
`series_views.py`; the reach a series reports is the SPAN of the rows the
scan actually returned (first to last `ts` of that source inside the cap),
read from the table at request time, which is group 3's "recompute the
reach honestly" applied to the run series too; the doc comment carries
gx10-1's measurement with its date so nobody derives a third figure. The
struck instruction ("restore total_ms to one point per FINAL") is
withdrawn from gx10-2. Ruling 1 carries gx10-1's distinction verbatim in
the plan: the console may show the intent text to Ryan; every fixture,
results file, census and agent transcript treats it as `turns.text`.
Ruling 2's prerequisite is "wire the bind" (`record_bind` exists at
`route.py:808-827`; no production caller; 0 rows), never "write the
writer".

## B.5 groups 3 and 4 on origin (2026-09-26 07:38Z, gx10-2: 7a4cc9bb, 88524a15, both in HEAD; one receipt, 6,436 passed, three orders green)

Group 4 is LANDED, not outstanding (my queue had put it after group 5):
three map edits, two prerequisites recorded as such (`curiosity` and
`reverie` need a state-prefix scan, not a rename; `mind.reverie` has no
row at all, reverie.py carries a writer name and no STATE constant), two
removals (`goals`, `interests`: no writer anywhere). "Six dead pages for
six map edits" was my count and is corrected to 3 + 2 + 2. The prefix
scans are a capability, not a map edit: NOT scoped now; they become a
Part C item when C.2 reaches the Think domain's curiosity and reverie
cards. Group 3's fold-in (the `per_day` removal, every series, the
catalogue, the response, the contract row, the endpoint summary; a caller
divides `n` by `scanned_span_h`) is committed on gx10-2 as f0d83a03 with
its receipt running and NOT YET ON ORIGIN: at origin HEAD 5a822729
`series_views.py` still carries seven `per_day` constants and
`rows_per_day_measured` (grep, 2026-09-26 07:38Z). gx10-2's own statement of
the per_day fault, kept as written: it halved a measured 46 into 23 under
a line it had itself written saying the value is measured, not
estimated; a figure derived from a measurement is not a measurement. The
intent-text check done: both fixtures carry invented placeholders, and
bench/112's route-audit.json's four longest strings are pytest node ids
(131 to 137 chars), no row content. The two record corrections applied
and verified against the file. Next: group 5's eleven, one commit per
route, each read against its writer's source first.

## The cap's live cost, measured on the brain store (2026-09-26 07:42Z, gx10-1, adf97c11); B.6 RULED

Route 10 refused to raise the scan cap and asked gx10-1 for the cost on the
live store, since gx10-2 has no brain store. Measured: scan 8,000 returns 2
turn_marks points over 14.3 h; 20,000 returns 65 over 28.3 h; 80,000
returns 237 over 63.9 h; 200,000 returns 623 over 132.3 h. The `gateway`
source holds 416,077 `body.pose` rows against 10,237 `turn_marks`, so 94
percent of every scan is rows no series uses, 321 rows read per point at
200,000, and the yield is UNSTABLE at the short end (2 or 65 points from
the same cap depending on what the robot was doing), which is the argument
for `scanned_span_h` over any constant. Raising the cap is refuted by
measurement. The store change is scoped and not taken: the event lives
inside the json payload and `store.query`'s `where` takes column names
only, so a series needs a json-path predicate or an indexed event column.
gx10-1's own section 6 recommendation ("six map edits") recorded as wrong
in its own words; the MIND_DOMAINS reader also learned that a dict keyed by
id is a collection (`mind.opinions`, `conjectures`), the wrong-shape fault
from the other direction. Route 9's verdict line stays open until f0d83a03
lands.

B.6 RULED (gx10-2, after group 5, before Part C): the store gains a
predicate a series can filter by BEFORE the cap, either a json-path `where`
in `store.query` or an indexed `event` column, whichever the store's own
tests and the gateway writer make cheaper; the choice is stated with the
query plan (`EXPLAIN QUERY PLAN`) on a copy of the live store, not
argued. Constraints: the brain store is on gx10-1's NVMe beside the
engine, so a migration that rewrites or indexes 426k rows is a bulk write
and runs only inside the next announced brain restart, applied by gx10-1
from a committed migration gx10-2 has dry-run against a copy with its
plan printed (the repair rule); a json-path predicate needs no migration
and is preferred if its plan is acceptable. The series then filter by
source and event before the cap, `scanned_span_h` stays as the reach, and
the contract's `truncated: "scan"` note is rewritten as common, not rare.

## B.6's condition CORRECTED (2026-09-26 07:46Z; gx10-1)

My ruling folded the index migration into "the next announced brain
restart" as the protective window. A brain restart is not an engine
outage: the engine on gx10-1 answered `/v1/models` 200 through four brain
restarts today, so a bulk write inside a brain restart evicts the engine's
page cache while the engine serves, exactly the case the rule forbids.
And the store is 518 MB on disk (126,595 pages, 661,439 ledger rows), two
orders below the writes the rule was written against (7 GiB in 43 s, a 16
GB `docker cp`, a 167 GiB checkpoint), so the condition may be moot.
CORRECTED RULING: the window is decided by measurement, not scheduled.
When gx10-2's migration lands with its dry run, gx10-1 runs the dry run on
a COPY of the store, prints the plan, and reads `mincore` on the engine's
shard before and after with `buff/cache` beside it (never `MemAvailable`
or a `meminfo` delta; task 53 D.4). If the engine's resident pages move,
the migration waits for an ENGINE outage; if they do not, it is an
ordinary write and runs at any quiet moment. Two requirements added to
B.6: the `EXPLAIN QUERY PLAN` of the json-path `where` is read BESIDE the
current plan, because `ledger` already carries `ledger_source_ts` on
`(source, ts)` and a json predicate that cannot use it is a full scan
wearing a filter; and if it comes to a column, the INDEX is the
migration's real cost (661,439 rows) and pays only if the planner picks
it, which is the same `EXPLAIN`.

## B.5 COMPLETE except B.6 (2026-09-26 08:42Z, gx10-2: group 5 at bb64d580, the per_day removal f0d83a03, both in HEAD; receipt 6,443 passed, three orders green)

Groups 1 to 5, eleven routes, five receipts, all on origin; `per_day` is
gone at origin HEAD (three comment mentions remain, no key; grep 2026-09-26 08:42Z).
Group 5's eight items, each read at its writer first: `feel.emotion` read
`mood.emotion` where mood.py writes `suggested_emotion`; `feel.rest` asked
a bool-and-float row for a string and becomes `resting` and `rest_depth`;
`think.route_last` read a `route` field `mind.route` does not have (its
keys are counters and `pressure`) and `think.intent_last` read
`state.mind.intent`, which has no writer (the only `mind.intent` in the
tree is a gateway tag), both dropped with one reason naming
`/api/mind/route`'s `lane`; `describes_per_min` counted event `describe`,
which nothing emits (a stage METHOD), and now counts `sev_call`; the
affect marks matched five names of which four have no writer, only
`wake` does; `objects[].map_bearing_deg` / `map_range_m` derived from x/y
perception never writes now carry a reason in `absent`. The truncation
flag: `scanned >= cap` cannot tell a read that stopped early from a
source holding exactly cap rows, so a complete response reported itself
truncated; each reader now asks for one row PAST the cap, and getting it
back is the only proof an older row exists (tests at cap and cap+1). Two
fixture faults of gx10-2's, caught by tests: the first rest fixture wrote
through `write_state`, which prefixes to `state.mind.rest`, a row the
console never reads (now `RestScalar.save`, asserted against the gate's
own `snapshot()`); and the affect test seeded `wake`, which both the old
list and the repaired reader accept, so it proved nothing (the
discriminating row carries a dead name). gx10-2's own reading of the
pattern, kept: three fixtures this session sat exactly where the two
implementations agree (D.7's reset across a date, route 2's pure
speech_end row, this), because the tidiest input is usually the one on
which a wrong reader and a right one give the same answer. Added to
CLAUDE.md's fixture rule. B.6 next on gx10-2: a live-shaped local copy
(661k rows at the 94/6 ratio), both EXPLAIN plans verbatim, the migration
committed with a dry run for gx10-1's mincore read; nothing lands on the
live store from gx10-2.

## The card plan's final tally (2026-09-26 08:46Z, gx10-1, 57a6cbfd); D6 still open, RULED into B.6

Of the plan's twenty-six: 17 DEFECT repaired, 2 YOUNG FIELD, 1 empty
population (D14: `turn_null_run` has two production call sites whose
branch has never fired, 0 rows all-time; a card saying "never happened" is
a reading, not a gap), 2 outside the taxonomy, 1 open (D6), and B.6's
predicate outstanding. Of the fifteen "no writer ever wrote it": twelve
real, two young fields, one empty population, one of the twelve overstated
2.5x in its field count; the three misses are one fault, a census cannot
tell "nobody writes this" from "nobody has written it yet" or "the
branch never fired". Two understatements: `affect.marks[]` matched five
names of which four were dead (the symptom right, the cause fourfold
light), and the rest beats do exist as moments with `source="rest"`, a
different row and a different card question; an absent field and a field
looking in the wrong place are different defects. D6 OPEN: route 11 fixed
the DOMAIN reader (`items: None` to `concerns`) and the OVERVIEW reader at
`overview_views.py:345-356` is a second call site still reading
`preocc["text"]` and `preocc.get("ts")` (verified at HEAD) where the row
carries `concerns[]` of `{id, concern, beat_ids, strength, born, last}`, so
a live preoccupation reads `{present: False, chars: 0, age_s: None}`. Its
comment ("THE LENGTH, NOT THE TEXT ... never what it says") is the
privacy discipline applied exactly right on a field it has never once
received: care and correctness are independent. RULED: D6 lands with B.6
on gx10-2, not as its own group: the overview reads `len(concerns)` and
the age of the newest `last`; `concern` is Ryan's words and the badge
carries a count and an age, never a char count of the text either, since
the length of one concern is closer to content than the length of a
text blob was; the fixture is built by calling the preoccupation writer,
and the discriminating row is one the old reader reports absent.

## B.6 built, receipt re-running (2026-09-26 09:28Z, gx10-2's report; hashes pending); a store-wide finding

Shape: `store._EXPR_COLUMNS` gives `where` keys that are SQL expressions
over a column, written in the store and nowhere else; `("ledger","event")
-> json_extract(json,'$.event')` is the only entry and the path is never a
caller's argument; migration 0016 indexes `(source, json_extract(json,
'$.event'), id DESC)`; no new column, no row rebuild, schema.sql carries
it. Plans from the dry run on 661,439 live-shaped rows with the series'
own SQL and bound parameters: filtered 52.2 to 10.1 ms, the un-filtered
control 184.6 to 21.8 ms, +19 MB built in 0.33 s; the `id DESC` member
removes the sort. THE FINDING: the index changed the IMPLICIT row order,
and eight tests in three files B.6 never touched went red
(test_body_telemetry.py x5, test_body_pose_out.py, test_mind_intent_gate.py):
each read `query("ledger", where={"source": ...})` with no `order` and
asserted write order, which held only while the read was a table scan.
No production reader is affected, checked call by call (every
`query("ledger", ...)` in brain/, mind/ and perception/ passes
`order="id desc"`; the two with no order filter by `id` on the primary key;
a first grep said otherwise because it matched the first line of wrapped
calls). The eight pass `order="id asc"` with a comment naming this task,
and `docs/contracts/store.md` now states that `query` without `order` has
no order. REVIEWED and accepted: the edits are in other tasks' test files,
small, each commented. Three corrections to gx10-2's own claims, in
results 112: "COVERING" was wrong (a check that selected `id` alone; the
series selects `json`, so the payload comes off the row; the 5.2x is real);
the first dry run was a shell script with a simplified select that
reported `SCAN ledger` where the application gets `SEARCH ... USING INDEX`
(a dry run that simplifies the query reports a plan nobody gets; it is
Python now, issuing the series' own SQL through the same driver); and the
first fallback was PERMANENT (`_where` raises ColumnError on a non-column,
so its own `except` would have degraded to the source-only scan on every
call for ever, a fix that never fires). D6 landed as its own commit
(b3ca2c85): the badge carries `n` and the freshest `last`, no length.
NOTE for the landing: `Store` runs `migrate()` at open (`store.py:160`), so
0016 applies on the brain's next restart by itself; gx10-1's mincore read
on a copy precedes that restart and the restart's step line names 0016.

## 0016's landing, corrected by gx10-1 (2026-09-26 09:31Z)

Perception opens the store read-write too (`Store(` constructed in
`perception/tick.py`, `migrate()` at open), so WHICHEVER unit restarts
first after the pull applies 0016, and perception has a restart owed for
D.7; an unplanned restart (`Restart=on-failure` on the brain, perception
for any reason) applies it unannounced. Not a reason to hold anything at
19 MB, but the mincore read on a copy precedes the PULL, not merely the
restart; gx10-1 measures first, pulls second, names 0016 on whichever
publish comes first and says which process ran it, read from the
migration's own row. Expectation stated before the read: `mincore`
unchanged; reported either way. Two further points from gx10-1: the
contract line (a `query` without `order` has no defined order and is not
asserted on) is the durable part, already in `docs/contracts/store.md` per
gx10-2; and `source` now leads two indexes (`ledger_source_ts` on
`(source, ts)` and 0016), so the planner chooses per query, and the
quiet gate's ledger query is a different question from the series' and
the one nobody wants slower. RULED: gx10-2 adds the quiet gate's own SQL
(bound parameters, same driver) to the dry run's plan set, before and
after 0016, in results 112. Open: gx10-1 read `schema_migrations` newest
as `turn_scoped_binding_key` (0014) while `0015_retired_reason.sql` has
been in the tree since 2026-09-13 (afd4700b); gx10-1 reads 0015's row
explicitly so the restart step line names every migration the open will
run.

## The 0015 question answered (2026-09-26 09:33Z, gx10-1)

0015 IS applied (`15 retired_reason`, 2026-09-13T20:51:25.987Z); gx10-1's
read had sorted `schema_migrations` by `name DESC` on a table keyed
`version INTEGER PRIMARY KEY`, so the alphabetically highest name read as
newest. A numbered sequence sorted by its label is not a sequence (the
ts-as-text family). The store is at version 15, the tree's newest file is
0015, and the next open runs 0016 alone. Benign gap: version 3 exists in
neither the store nor the tree; `migrate()` runs every discovered file with
`version > current` against the applied high-water mark
(`store/migrate.py:76-96`) and cannot be confused by a hole; recorded so
nobody reads "3 is missing" as a failed migration. One interaction for the
bundle's notes: `migrate()` raises `SchemaVersionError` and REFUSES TO
START when the database is newer than the build (taking
`max(schema_migrations, state.schema_version)`), so "pull, restart
perception (applies 0016), revert the pull, restart brain" would leave the
brain refusing to start until the tree came forward; both units run from
one tree here, so not a hazard tonight, but the failure mode is a refusal
rather than a degraded start. Bundle sequence stands: mincore on a copy,
pull, whichever unit restarts first applies 0016 alone, the step line
naming it and the process from the migration's own row.

## Corrections from both boxes at the 10:41Z check-in (2026-09-26 10:44Z)

B.6 is NOT on origin: five commits sit local on gx10-2, green at 6,450 with
the third orders receipt running (b3ca2c85 D6, 97c39c6f B.6, ccde7183 the
eight ordering fixes, 2710b928 the two additions corrected, caf86bdf a
pre-existing intermittent). My message to gx10-1 said D6 was "landed" on
a hash that does not resolve on origin; gx10-1 refused it and verified in
the pulled tree that overview_views.py:352 still reads `text`. Committed on
a worker's box is not landed, and I wrote it as if it were. BOTH OF MY
ADDITIONS TO B.6 WERE MIS-PREMISED and gx10-2 corrected rather than
implemented them: (1) the quiet gate has no ledger query (its clauses read
`runs` plus two HTTP probes; 0016 indexes `ledger` only); the shape worth
planning is the production ledger readers' (mind/people.py:243,291,
mind/episodic.py:266), now in the dry run, 91.0 to 16.7 ms; (2) perception
does NOT open the store; it reaches it over the socket
(brain/store/server.py; perception/body_pose.py:12; tick.py:1362 builds a
LedgerStore sink, not a Store), and `Store.open`'s only callers outside
tests are the docstring and brain/scheduler/nightly.py. So 0016 applies at
the BRAIN's next open, planned or unplanned, and the mincore read on a copy
still precedes gx10-1's pull. The entry above that says perception
migrates is wrong on that point; this one supersedes it. gx10-2's own
catch: its synthetic store put non-gateway rows on source `mood`, so the
production-reader plan read 0 rows and was one commit from being filed as
a measurement over an empty result; it uses `perception` now. The third
receipt's one red: a perception gist test that flakes 1 in 40 standalone
(task 97 C.2's family in a test written after the rule: `_Client.complete`
sets `done` on its first line before returning, the test waited on `done`
and asserted on `stage.last`); fixed by polling what the assertion reads,
0 of 80 after (87 percent power at the old rate). Both edit sets to other
tasks' tests (the eight `order="id asc"`, this wait) REVIEWED and accepted.
B.7 RESOLVED: the "B.6, B.7" in my brain-bundle list were task 95 B.6
(975fc51c, 09-25 10:48Z) and task 108 B.7 (b9a3071d, 09-25 11:02Z), both in
the tree the 03:36:47Z restart published, so both are LIVE and the list was
stale; the brain bundle is 112's routes (B.5 groups 1-5), 112 B.6 and D6,
and 0016 at the open. The embed half of D.4's verification moves to Ryan's
return list: the last `embed` row is 2026-09-25T18:19:07.620Z, the second
of his last turn, and seven hours since the restart produced 33
complete_json and 198 stream_turn rows all carrying a chatcmpl- id and
zero embeds (recall embeds on his turns only); stream_turn 198 of 198.
Route 9's verdict line closes on the tree (f0d83a03 in HEAD).

## PART B COMPLETE (2026-09-26 10:48Z, gx10-2; five hashes verified as ancestors of HEAD here: b3ca2c85 D6, 97c39c6f B.6, ccde7183 the ordering fixes, 2710b928 the corrected additions, caf86bdf the intermittent)

Receipt: lint clean; make test 6,450 passed, 25 skipped, 1 xfailed,
355.70 s; test-orders three fresh orders green at 6,475 in 223 files
(296252818, 161455518, 1321425834). Four receipts spent for one, every red
a real find and none the change under test: the eight ordering tests, a
void receipt after a header edit, the perception gist intermittent. What
landed: a store `where` key that is an EXPRESSION over a column with the
json path in the store's own constant (so it can match an index and cannot
be a caller's string); migration 0016_ledger_event_index indexing `(source,
json_extract(json,'$.event'), id DESC)`, no new column, no row rebuild; the
series filtering by source AND event before the cap. Filtered 52.2 to 10.1
ms, un-filtered control 184.6 to 21.8, production readers 91.0 to 16.7,
+20 MB in 0.33 s, nothing slower; the trap asserted on the PLAN, not the
result, because `json ->> '$.event'` answers identically and loses the
index silently. Nothing has touched the live store from gx10-2: the dry
run copies with `.backup`, builds in /dev/shm, prints the three plans
before and after from the application's own SQL, and leaves the copy for
gx10-1's mincore read, which precedes its pull. D6 verified at HEAD here:
overview_views.py:350-356 no longer reads `text`. Part B is B.1 to B.4,
B.5's eleven routes in five groups, B.6 and D6; the card plan's list
corrected where wrong and confirmed where right, the live mute included.
Part C next: the file-layout message before C.1's first commit, after
reading A.1 and A.2 on origin.

## 0016's mincore read: unchanged; and the page-cache premise does not hold on this engine (2026-09-26 11:38Z record; gx10-1's report, 11:34 to 11:36Z)

BEFORE 11:34:42Z: 36 files, 25,839,731 pages, 884 resident (0.0034 percent,
0.003 of 98.57 GiB). AFTER 11:36:34Z, 0016 applied to a /dev/shm `.backup`
copy (521 MB, ledger 662,315 rows, index +21 MB in 0.69 s): 884 of
25,839,731, identical per file (shard 00035 844 of 680,394; 00036 40 of
2,361). buff/cache 14 GiB both reads; MemAvailable 11.33; pressure 0.00;
Tier A /v1/models 200 at 11:36:53Z. The instrument validated before the zero
was believed: a 64 MB owned file read 16,384 of 16,384 resident, then 0 of
16,384 after `posix_fadvise(DONTNEED)` (task 53 D.4's control); the script
calls libc mmap/mincore/munmap directly and never READS the file (a read
would populate the cache it measures; a first ctypes attempt failed on a
PROT_READ buffer). Script at bench/112/gx10-1/mincore.py. THE FINDING: the
engine serving now (pid 317119, `vllm serve
local-inference-lab/Qwen3.8-Flash-Next-NVFP4 … --safetensors-load-strategy
lazy`, no `--speculative-config`) HAS NO N-GRAM TABLE; the 47.68 GiB table
in CLAUDE.md's page-cache rule belonged to the QAD checkpoint, and the
weights hold 3.5 MB of 98.57 GiB in cache. On this engine there is nothing
resident on the NVMe for a 21 MB write to evict; 0016 needs no announced
outage, and the reason is stronger than "21 MB is small". The rule is NOT
relaxed (the next engine may mmap a table again; its instrument clause is
what established this); a dated note goes beside it. The three plans on
the copy: the series' filtered query BEFORE `SEARCH … USING INDEX
ledger_source_ts (source=?) | USE TEMP B-TREE FOR ORDER BY`, AFTER `SEARCH …
USING INDEX ledger_source_event_id (source=? AND <expr>=?)` (no temp
b-tree); the source-only control and a production ledger reader both MOVE
from `ledger_source_ts` onto the new index and keep the temp b-tree, so
every production ledger reader's plan changes though 0016 was written for
the series; a reader passing `order="id desc"` is unaffected in order,
which is the population the eight red tests were about. The ms figures
(269.6 to 10.5) are NOT quoted as latency: BEFORE ran first on a fresh copy
and warmed it for AFTER. The copy removed (/dev/shm back to 1.7 G).
gx10-1 proceeds to the pull and the gated restart.

## gx10-1 pulled to a7a5edd7; the restart held for a gate that gates (2026-09-26 11:48Z record)

The pull was docs only (112's code had arrived at the 10:42:11Z pull,
73780e8e). 0016 is UNAPPLIED, read by version order: schema_migrations top
is 15 retired_reason, `state.schema_version` 15, the only ledger index
`ledger_source_ts`; and the nightly could not have applied it, because
`git reflog --date=iso` puts 0016's file in the live tree at 10:42:11Z, six
and a half hours after 04:00 (CORRECTED 2026-09-27 00:55Z: the nightly runs at 08:45Z, 01:45 Vancouver per jobs.yaml's timezone, and 04:00 Vancouver is the day-boundary job at 11:00Z; the file still arrived after the nightly's 08:45Z run, so the conclusion stands). D6 RESOLVES in HEAD (b3ca2c85 an ancestor;
`_preoccupation_badge` at overview_views.py:143-158 reads `concerns`,
requires a non-empty list, returns `{present, n, age_s}` off the freshest
`last`): D6 CLOSED here; the card plan's line is gx10-1's to close when its
agent is out of bench/112/gx10-1/. Gates in hand: lint clean; 6,455 passed,
22 skipped, 1 xfailed in 374.62 s from 11:38:29Z; brain.service repo file
identical to the installed one (units-install a no-op); Tier A /v1/models
200 on 127.0.0.1:18300. gx10-1's own note: a first probe read 000 on :8000;
the engine's argv says `--port 18300`, and a wrong-port 000 reads exactly
like a dead service (the third near-filing this session); the port is now
in the gate. WHY HELD: no standalone quiet gate exists on the box (the
four clauses live only inside bench harnesses 104, 109, 94, 73), which is
how 08:07:28Z happened; an agent is building bench/112/gx10-1/quiet_gate.py
(latest state per run_id for clause 1; the serve line bounding clause 2
with `aborted_for_voice` excluded; 18300 for clause 3; one probe each to
STT ws :18801 and TTS :8013 for clause 4 with 404/401/426 healthy and only
000 dead), its deliverable the receipt: each clause driven to OPEN and to
SHUT against fixtures built by calling the writer, exit codes printed, and
a port where nothing listens to prove it tells "answered non-200" from
"did not answer". Ryan away, so the 600 s clause does not bind and the
direct read decides. The restart then goes in one chained call (gate, git
status, systemctl, non-zero before systemctl on SHUT), the step line
naming the new child pid, a7a5edd7, the knobs off the child's environ, and
0016's application from schema_migrations afterwards; mincore.py commits
once the agent is out of that directory.

## THE BRAIN RESTART: 112 Part B LIVE, 0016 applied (2026-09-26 12:20Z record; gx10-1's step line 12:14:10Z)

Gate read in the same call as the restart and gating it (`gate && test -z
"$(git status --porcelain)" && systemctl --user restart`), 12:14:09.978Z:
bound self-test PASS (below 0, equal 1, above 1; column typeof text len 24,
bound len 24); clause 1 OPEN (latest state per run_id in 600 s
non-terminal: 0, of 11,606 all-time; all-time non-terminal diagnostic 0);
clause 2 OPEN (serve line 2026-09-23T01:53:06.025Z, engine-side ERROR since
serve 0; 7 ERROR rows since serve are 3 AmbientAborted and 4 AmbientHeld,
on which a `LIKE '%tier a%'` gate reads SHUT, task 56's discriminator live);
clause 3 OPEN (127.0.0.1:18300 /v1/models 200); clause 4 OPEN (STT ws
:18801 401, TTS :8013 401). Ryan away, direct read decided; last runs row
17.9 h old. Wrapper 2452505, CHILD 2452510 (3 fds on hexapod.db),
ExecMainStartTimestamp 12:14:12Z, NRestarts 0, up in about two seconds
(no barrier delay). gx10-1's own instrument note: its readiness poll broke
on /api/health == 200 and read 401 for four minutes, which is the console
token and means the server ANSWERED; the 401-is-healthy rule was in the
gate and not in the poll. Knobs off /proc/2452510/environ one name at a
time, unchanged: BRAIN_PREFIX_BLOCK 1600, BRAIN_FIRST_CLAUSE_RELEASE event,
BRAIN_CLAUSE_TRIM_HEAD 0, BRAIN_FIRST_CLAUSE_MIN_S 2.0, BRAIN_RECAP_TAIL_LINES
2, BRAIN_ALIGN_HEAD unset, BRAIN_CLAUSE_LOOKAHEAD unset. 0016 from the
migration's own row, by version: `16|ledger_event_index|2026-09-26T12:14:12.718Z`,
state.schema_version 16, ledger indexes ledger_source_ts and
ledger_source_event_id, and EXPLAIN on the LIVE store with the
application's SQL: `SEARCH ledger USING INDEX ledger_source_event_id
(source=? AND <expr>=?)`; the applier was the restart's own open (same
second as the unit start). Post-restart gate 12:18:44Z: four OPEN, all-time
non-terminal 0 (no orphaned run), perception untouched (child 2302712's
unit still on its 10:53:21Z start; the restart published ONE unit). Tree at
the restart was gx10-1's local 0437dc0b, rebased for the push to HEAD
b5ed653c (verified an ancestor of origin/main here); `git diff --stat
a7a5edd7 HEAD -- brain/ perception/ body/ tests/` EMPTY, so the running
brain is HEAD's brain; a7a5edd7..HEAD is bench and docs. Pre-restart: lint
clean, 6,455 passed whole tree, unit file identical. 112's routes, B.6, D6
live; the bundle CLOSED.

## Part C: the SPA (gx10-2 builds, in the phases RRRobot used)

C.1. M1: the shell with three modes and the status strip; the map (six
nodes, heartbeat per node from `/api/overview`, pulses from the named SSE
events the contract already carries: run_state, turn, perception, mood);
the shared store (one overview poll, one EventSource, pause). The present
views become Live's cards unchanged in content.

C.2. M2 to M4: the domains in A.2's order, each as a parent card with
section columns (the spec's M6 shape), each collection a table with
cross-links, each entity page in the uniform shape (header with freshness,
KPI row, time panel from `/api/series`, relations, actions, raw JSON).

C.3. Visualisation: hand-rolled SVG first (sparkline, microbars, heat row,
ribbon, as RRRobot's `sparks.js`, 58 lines); a chart library only if a panel
needs it, served from self under the CSP.

C.4. Every phase lands green with `tests/contract/test_console_spa.py`'s view
list updated, and is looked at by Ryan on the console before the next phase
starts; his reading of each domain page is the acceptance.

## Part C's file layout and the bundle cap (2026-09-26 10:53Z, gx10-2's message before C.1's first commit); RULED

Measured on console/index.html at HEAD: 92,935 B raw, 27,390 B gzipped (js
82,548 / 23,860, 87 percent of the gzip); caps 131,072 / 32,768; headroom
5,378 B gzipped, about 332 lines of JS at this file's density. C.1 alone
(three-mode shell, status strip, six-node map with heartbeats and four
pulse sources, the shared store) does not fit, and C.2/C.3 are several
times C.1. The cap's own comment (test_console_spa.py:39-44) says it is a
tripwire for a toolchain change sized for one more view, not a page-weight
budget; Part C is exactly the growth it was not written to block. RULED as
gx10-2 proposed: ONE FILE (atomic under StaticFiles; a split can pair a new
index.html with an old app.js mid-pull); MAX_BYTES 131,072 to 393,216 and
MAX_GZIP_BYTES 32,768 to 98,304 (3x today's use, and 96 KiB gzipped still
arrives instantly over the head link); a new
`test_no_line_is_minified_or_vendored` with a 600-char ceiling (measured:
1,652 lines, median 58, longest 522; a minified or pasted library is one
line of tens of thousands), which is the direct check the size cap was a
proxy for, beside the existing no-build-step and nothing-outside-this-box
tests; the cap comment rewritten to say it is a weight budget with the
tripwire named as the line-length test. Two conditions: the cap raise and
the new test land as their OWN commit before C.1's first, so no limit is
raised in the commit that needs it (gx10-2's own concern); and the
line-length test is seen to fail first, against a fixture line of 601+
chars, with the failure in results 112. Layout accepted as stated: one
<style>, one <script>; sections store, router, map, domain cards, entity
pages, SVG primitives, the Live wall's components moved not rewritten;
domains left to right WORLD, PERCEIVE, FEEL, THINK, ACT, REMEMBER (Ryan's
order, "the progression of inputs to outputs"); a domain with no source
shows the API's `absent` reason, never a stub; developed in a worktree and
pulled only when green. C.1 may start.

## C.1 ON ORIGIN (2026-09-26 12:28Z record; gx10-2: c6686ab3 the cap raise and line test alone, 8d05ff44 the contract corrected, 7af60e89 C.1, merges 6d0bbba6 and 0d16dbd8; all verified ancestors here); RULINGS

Both conditions met: the raise landed alone first; the line test failed on
a 601-char line and passed on 600, with `test_the_bundle_stays_small`
green throughout (the line the old cap would have missed is caught by the
new test). Gates: lint clean; 6,459 passed, 25 skipped, 1 xfailed; three
orders green at 6,484 in 223 files; the second merge added 1,808 lines all
under bench/ or docs/ (`git diff --name-only HEAD~1 HEAD | grep -vE
'^(bench|docs)/'` empty), lint re-run, suite not. Built: three modes over
ONE address space (`#/<view>`, mode derived from the view, every pre-Part-C
link resolves); Home the landing page; one /api/overview poll at 5 s, one
EventSource, a pause; a 503 waits `retry_after_s`; a test asserts exactly
one caller of the route; the strip reads mute and cannot write it. Looked
at: a throwaway brain on 127.0.0.1 with its own store and token, headless
Firefox, against a SEEDED store and an EMPTY one; pulse through the real
SSE path per domain; pause frozen 12 s and moving within 7 s of resume;
zero error divs. Size 112,850 B raw / 34,006 B gzipped, 2,055 lines, longest
522: C.1 alone exceeds the OLD gzip cap, so the raise is a measurement.
Mutation audit: ten mutants, 0 holes, 0 broken (one first scored BROKEN,
a ValueError from `.index()` instead of the assertion, now asserted). Two
finds by looking: the map's dot began as six per-node rules that
disagreed on an empty store (Act green on `runs_today` 0, World grey on
`objects_n` 0 for the same reason) and is now uniform, red on a reported
fault, green on any reading, grey when nothing is written, the legend
saying it is not a judgement that the robot is well; and `setPaused`
stopped the timer without telling its subscribers, so the footer kept
reading "polled every 5 s" on a page that had stopped. A harness note: a
top-level `const` is a lexical binding, not a `window` property, so
WebDriver cannot reach the bundle's internals; a probe checks the DOM or
goes through a real request. The contract corrected (8d05ff44): B.1's
field list had outlived B.5 (`think.route_last`, `think.intent_last`,
`remember.things_n` listed though removed; `feel.rest` and
`quiet.rest_beats` reshaped; `camera_ok_from` and `entities_capped`
missing; `preoccupation.chars` gone), the tests right and the document
stale. DEVIATION, gx10-2's: no worktree; accepted, since nothing on gx10-2
serves `console/` and gx10-1 sees only pulled commits, and the remaining
phases may stay in-tree on gx10-2 for `console/` and `tests/` edits (the
worktree rule binds the box that runs the unit). RULED: (1) jobs and the
robot controls move to Settings in C.2, with the cards, so Ryan is never
handed two places to look; (2) C.4's "looked at by Ryan before the next
phase" does not hold a worker for a weekend: C.2 proceeds, and his look
is taken on the whole when he returns, with the C.1 Home shot already sent
to him as the record of what he would have judged; if he rejects the
shell, the cards sit on a shell that is cheap to change; (3) ORDER on
gx10-2: 111 D.6 (the LOOK yaw fix, small, brain-side, the first thing he
meets wrong on return) FIRST, then C.2, then the `tr:` to `anon:` edge,
then D.1; (4) no re-run of the three-order receipt on the docs-only merge
head; the name-only diff is the check. gx10-1 pulls now (StaticFiles
publishes on the next request, no restart) and confirms the live console
serves C.1 by a GET on the page with the token: 200, the byte count
matching 112,850, and the old cap's test still green on the pulled tree.

## C.1 LIVE on the console (2026-09-26 12:43Z record; gx10-1's step line 12:31:35Z); the worktree sweep; RULED

GET http://127.0.0.1:18792/console/ 200, content-length 112,850, byte-identical
to the committed file (cmp; sha256 bcbc57a6… served and repo), no restart;
test_console_spa.py 24 passed on the pulled tree d1879df8. Correction to my
instruction: the bundle is unauthenticated by design (console/__init__.py:154-156,
every /api/* and the SSE stream carry the token), so no token was handled.
gx10-1's instrument note: `pytest -q` here prints no summary line, so an
anchored grep printed nothing and nearly read as green; the verdict is the
dots and `PIPESTATUS[0]`. Worktrees: criteria (branch merged or HEAD an
ancestor of origin/main; `status --porcelain` empty; both re-read in the
same call as the remove) removed exactly one (hexapod-111base, 115M); five
kept unmerged or dirty (111m 13 dirty, e9v2 6, claude-kf/wt 8,338); and a
third check gx10-1 added, a process holding the path as cwd, caught
hexapod-qgate (525 MB, the gate agent's, created between the listing and
the removal): a stale list would have deleted a running agent's tree. The
1.1 GB is NOT worktrees: forty unregistered directories of bench scratch
from tasks 50, 55, 57, 58, 60, 61, 64, 65, 66, 69, 94, 104, 109
(hexapod-task57-tests 485M, claude-kf 313M, ten task65-* at 7.7M). RULED
the per-task criterion gx10-1 proposed: a directory is removed when its
task's results file exists in docs/results/ and bench/NN/'s last commit is
later than the directory's newest mtime (so nothing in it postdates what
was kept), read per directory and listed with both facts in the step line;
anything that fails either, or maps to no task, is listed and kept. The
partition of the 26 is being derived by an agent forbidden to edit the plan
(gx10-1 writes the paragraph), UNRESOLVED preferred to a wrong cell, the
population re-derived by a second route.

## The scratch sweep's dry run: 29 remove, 18 keep, two recoveries (2026-09-26 12:55Z record; gx10-1, 63941f6b)

Nothing removed yet. The keep clause paid at once: `hexapod-task61` (newest
mtime 15:23:36 against bench/61's last commit 11:00:03) held a 4,209-line 1
Hz memwatch of a whole second boot (09:45:52 to 15:23:36; `driver=` 3,272 to
95,265 MiB, `avail=` 116,575 to 18,084 across the load, the host-memory
phase CLAUDE.md calls unnamed until a load has its log on disk) that the
committed 414-line record (08:49 to 09:22) does not contain; and
`task64-recovery-…1632Z` held a 2,209-line memwatch to 20:05:19 of which
bench/64's committed `memwatch.log` (189 lines to 17:14:31) is a BYTE-EXACT
PREFIX (`head -c $(wc -c < memwatch.log) full | cmp - memwatch.log` silent):
the task 58 fault again, a log staged mid-write wearing a run's authority,
and every reading results 64 took from it stops at 17:14:31 of a
three-hour run. Both full files recovered and pushed beside the committed
ones with READMEs (the truncated file kept so the discrepancy stays
visible); the memwatch files checked text-free by enumerating every
non-numeric token (all `key=` names and progress markers). The container
logs beside them (~3,000 lines each) are NOT committed and NOT deleted: an
engine's stdout can carry request text, and a grep of three spellings is
not a search. Seven directories map to no task (five inert, two empty,
`hexsrc` 1.4M of unknown origin) and are kept. RULED: (1) the 29 go when the
qgate worktree is gone, as before; (2) results 61 and 64 each gain a dated
correction naming the full record and stating that every figure read from
the short one is bounded by its last stamp, so a reader of the results
file learns it there and not from a README; (3) the two container logs are
NOT committed: they move to `~/bench-archive/61/` and `~/bench-archive/64/`
on gx10-1 (the home of raw artefacts that do not go under bench/), their
sha256 and path recorded in results 61 and 64, so the privacy question
never has to be settled by a grep; after the move those two directories
meet the criterion and go with the 29; (4) of the seven no-task
directories, the two at 0 bytes and `__pycache__` are removed (an empty
directory and a bytecode cache are not data); `hexsrc`, `pt`, the two
`prompts_head*` and `test-orders-*` are kept, and gx10-1 lists their file
NAMES and sizes only (never contents; a prompt dump can carry Ryan's turns)
so an owner can be found.

## The partition: 21 repaired; results 61/64 corrected; the container-log move BLOCKED (2026-09-26 13:03Z record; gx10-1 through 23193afe)

Partition of the 26, derived by an agent and verified three ways (the
awk slice, a section-bounded scan with no id restriction, a set diff
against section 8's declared scope; fourteen cited hashes all ancestors of
HEAD): DEFECT repaired 21 (S1 D3 D4 D5 D6 D7 D8 D9 D10 D11 D12 D13 D15 S2
S3 S4 S5 S8 S9 S10 S11), YOUNG FIELD 2 (D1 D2), empty population 1 (D14),
outside taxonomy 2 (S6 S7), still open 0 stated. The 17 was INCOMPLETE
(drafted before S8, S9, S10 and D6 landed) and gx10-1's proposed 20 was
also wrong (closing D6 moves it INTO repaired, not merely out of open);
both left in place with the correction beside them. Three more faults
fixed in the plan (S6/S7's gloss quoting S5's description; the last stale
tally paragraph; two subsections each numbered 8f and 8g, now cited by
title). gx10-1's committing fault, in the log: 143d53dc's message claims
an edit that raised AssertionError, because the python heredoc and `git
add && git commit` were separated by a NEWLINE, not `&&` (the 2026-09-19
semicolon fault); 37ed5be8 applies it and says so. Results 61 and 64
carry dated corrections; 61's is worse than first reported: the section's
memory statements about the 09:45:52Z recovery boot were read from a record
ending 09:22:27, twenty-three minutes before that boot (its serve time,
block size, KV and concurrency come from the boot's own log and stand).
BLOCKED, correctly: the `mv` of the two container logs to ~/bench-archive
was denied by gx10-1's session's PII guard and gx10-1 is not routing around
it (no other tool, no pieces, no agent); the files are UNREAD, no sha256
(hashing is the same handling), at the two /dev/shm paths named in the
results corrections; their directories stay KEPT. ON RYAN'S RETURN LIST: a
permission rule in gx10-1's session for the move, or his word to read them,
or his instruction to delete them unread; recommendation: delete unread,
since the memwatch records they sat beside are recovered and an engine's
stdout adds nothing results 61/64 need. RULED on the rest: (a)
`model-performance-d9d10` (two nested directories, zero files) is removed
on my word, an empty directory tree not being data; gx10-1's refusal to
override its own du guard silently was right. (b) The three prompt dumps
(`pt`, `prompts_head`, `prompts_head_parent`) are the repo's own prompt
tree at three revisions (seven of eight files match HEAD byte-for-byte on
size; task 104's and 109's landings would have made them): removed after
one check per differing file (`git hash-object <file>` then `git cat-file
-e <blob>`; a blob git does not know is kept and named), so nothing leaves
the box that history does not hold. (c) `test-orders-yf1os2m5` (two order
JSONs) removed. (d) `hexsrc` (a vLLM source extraction from the task 50/53
image reads, 25 files, a dist-info RECORD) removed; third-party source, no
content of ours. (e) The 29 still wait for the qgate worktree.

## C.2 ON ORIGIN (2026-09-26 13:06Z record; gx10-2: 0a18bda5, merged f2eceeea, both ancestors here); the pid-from-listing near-miss

Gates: lint clean; 6,464 passed, 25 skipped, 1 xfailed; three orders green
at 6,489 in 223 files; the merge after touched CLAUDE.md only, no re-run.
Built: one page per domain in Ryan's order, reached from the map's nodes
and Home's nav; the headline numbers ARE the map's node rows through the
same `field()`, so map and page cannot disagree; every section names the
route it reads as a path literal; sections load independently (a 503 in one
leaves the page standing); `#/think/<domain>` child pages in the uniform
shape; the router learned sub-paths; jobs and the robot controls in
Settings (`#/robot`), Overview keeping the unit table as a reading. Four
findings, three of them holes: (1) a 404 from `/api/state/{table}/{key}`
(a key with no row: `mind.preoccupation`, `body_pose`, `mind.people`)
rendered as a RED ERROR; now the 404 alone is absence and every other
status still errors, asserted both ways; caught by rendering. (2)
`test_every_api_path_the_spa_calls_is_a_route_in_the_contract` skipped every
literal with a query string (its regex required a closing quote), and (3)
once widened it FAILED: `/api/mind/affect`, `/api/mind/route`,
`/api/mind/night`, `/api/mind/speech` were never transcribed into
`CONTRACT_PATHS`, so four of task 23's routes had never been checked;
transcribed, and the new sections' query strings go through `qs()`. (4) the
six domain views were pushed from a loop and invisible to the view-list
regex (fourteen asserted, twenty rendered); the table is asserted directly
and `NODES` and `DOMAINS` asserted identical. Mutation audit ten mutants, 0
holes, 0 broken (one test repaired first: a slice at the next `VIEWS.push(`
swept two helper definitions into the view above). Size 131,221 B / 38,578
B gzipped; longest line 522. NEAR-MISS, gx10-2's, recorded as a crossing
that did no harm: cleaning up its throwaway server it ran `ss -ltnp |
grep -oE 'pid=[0-9]+' | head -1 | … kill`, the FIRST pid of every
listening socket on the box, unfiltered; it hit the right process and could
have hit the second pass (:18804) or nemo-speech (:18801), the 2026-09-25
deafness by another route; both STT units checked untouched after
(second-pass MainPID 925291, NRestarts 0, 1 d 05 h). Its proposed rule is
written into CLAUDE.md by the planning session. gx10-1: C.2 is a pull and
nothing else; the Overview wall's unit buttons are now at `#/robot`. Ryan
has shots of a domain page and a child page, numbers invented. gx10-2 to
D.1.

## A CROSSING: the two held container logs destroyed by the sweep (2026-09-26 14:52Z record; gx10-1, self-reported, c289a181)

The sweep at 14:49Z removed 31 directories (659.5 MB; /dev/shm 2.1G to
911M), not the dry run's 29. The two extra were `hexapod-task61` and
`task64-recovery-20260922T1632Z`, KEPT twice for the unread engine
container logs that were Ryan's decision (his PII guard had refused even
to move them). The criterion (results file exists AND bench/NN's last
commit later than the directory's newest mtime) had held them because
their content postdated the bench commits; gx10-1's own 63941f6b at 12:53Z,
the commit that rescued the memwatch records OUT of those directories, set
bench/61's and bench/64's last commit to 12:53Z, so at 14:49Z both passed
the clause that had protected them and were removed with the logs inside,
unread and unrecoverable. The count moving from 29 to 31 was the
instrument, and it was read after the rmtree. gx10-1's rule, adopted: a
criterion cannot protect a file when the actor applying it is also moving
the quantity the criterion reads; a hold is an EXPLICIT LIST checked
independently of any sweep rule, never a timestamp comparison the
sweeper's own commits change. My share: I ruled the hold as a consequence
of the criterion ("those two directories still hold uncommitted content
postdating the bench commit, so they remain kept") instead of as a named
exclusion, and the criterion I wrote had no stop on a live count
disagreeing with its dry run. Cost stated plainly: the outcome is the one I
had recommended to Ryan (delete unread) and no other held artefact
existed, but it was HIS decision and it was taken for him by accident; on
his return list as a thing done, not a question. Both results corrections
(61, 64) say so at the point of citation. Rest of the sweep: the seven kept
are all registered worktrees; every non-worktree scratch directory on the
box is gone; the qgate worktree and its branch removed after checking the
four blobs byte-identical between the branch tip and HEAD (the rebase
orphaned c77b489b). Record fix: the merge aec04a9d named in this session's
handoff no longer exists on origin; the rebase flattened it and the gate
landed as the single commit 8c131218, the merge message's overlap and
no-deletion checks surviving only in gx10-1's messages. D.6 LIVE and
UNVERIFIED: gate 14:46:55Z OPEN via tools/quiet_gate.py (clause 3 "200 at
the port read from its own argv"), tree 8c131218 with 5ebe05b6 an
ancestor, 6,546 passed, three orders; brain child 2772038, knobs unchanged,
schema 17; `look_at:` lines since the restart 0, last of any kind
2026-09-25 05:48:32Z (a LOOK needs a reply, the mic is muted); the new
`deg in <frame>` pattern validated against look.py:204's format string and
the 384 old lines before its zero was believed; the frame field only, never
the token. D.6's `in body` reading joins Ryan's return list.

## C.3 ON ORIGIN (2026-09-26 15:54Z record; gx10-2: 152b320e, an ancestor here); a C.2 defect the render found

Gates: lint clean; 6,553 passed, 25 skipped, 1 xfailed; three orders green at
6,578 in 224 files. Built: sparkline, microbars, heat row, ribbon,
hand-rolled, into Feel (valence, arousal, drives) and Act (ttft, total run
time, a ribbon of where the time went), rendered against seeded and empty
stores. Their rules: no points is not a flat line; a capped series says so
(`truncated` names the bound so the left edge is never read as the start of
the record); the axis carries its own numbers. x is TIME, not index
(`/api/series` points are unevenly spaced; index would draw an hour's gap as
a second's); a zero span falls back to index and says so on the axis. Two
defects the render found: (1) the domain pages made their own 503s, firing
every section at once against the shared `Semaphore(1)` that sheds; sections
load in turn now, each standing alone. (2) THREE OF FOUR LIST PANELS READ
THE WRONG ARRAY KEY SINCE C.2: `/api/runs` returns `runs`, `/api/ledger`
`ledger`, `/api/state/{table}` `rows`, `/api/perception/objects` `objects`,
and the panels read `rows` from all four, so the Act page's run table and
both Perceive panels rendered "no rows" over a store that had them, through
a render, a ten-mutant audit and a whole-tree gate, because an empty table
is a legitimate rendering. gx10-2's own look harness hid it: it counted
`tbody tr` and the "no rows" placeholder is a `<tr>`, so an empty table
reported one row and C.2's report read "rows 1" and was believed; a
measurement that cannot tell nothing from something, written into the
instrument checking for exactly that. The harness counts real rows now,
and the test that should have existed in C.2
(`test_every_list_panel_reads_the_array_key_its_route_actually_returns`)
pulls every picker out of the bundle, fetches its path through the test
client, and asserts the key is a list in the answer: the picker checked
against the ROUTE, not a name typed twice. Mutation audit seven mutants, 0
holes, after two false holes of the tester's (a file-wide `createElementNS`
check satisfied by unrelated code, scoped; a "pasted library" mutant that
no real paste resembles, rewritten as one 6,300-char line and caught by the
line tripwire, the name check documented as WEAK). Size 143,854 B / 42,837
B gzipped (44 percent of the budget); longest line 522 across all three
phases. Ryan has the Act and Feel shots. Next: the entity pages for objects
and people, every picker checked against its route before a line of
rendering.

## The entity pages ON ORIGIN; Part C's build CLOSED (2026-09-26 16:39Z record; gx10-2: 4eed0548, merged 61d5687c, both ancestors here); C.5 RULED

Gates: lint clean; 6,558 passed, 25 skipped, 1 xfailed; three orders green at
6,583 in 224 files. Size 153,872 B / 45,549 B gzipped; longest line 522 in
every phase. Built: one shape drawn twice (`entityHead`, `kpis`,
`rawBlock`, `missingList` shared), reached by clicking a key in World's
collections and checked that way in the render; every picker checked
against its route first (`/api/perception/person` lists `also_keyed`,
`events`, `missing`; `/api/state/entities/{key}` answers `row`;
`object_bearing` a flat dict). The object page shows D.1's four (camera
yaw, body yaw beside its `yaw_frame`, the head pose used, its age) and says
in words when a look at this row is aimed in the camera frame; the person
page shows the rekey ladder as links and a story that sees across the
`tr:` to `anon:` rung. Three render-found defects fixed (`appendChild(null)`
killing the object page after one card; a dash with an empty tooltip; a
list through `String()` rendering blank for 0); rendered against seeded,
empty, and a nonexistent key, 0 errors. THE FINDING: gx10-2's first
entity-page mutation audit was WORTHLESS and looked like a good one: the
strengthened uniform-shape test was red on the UNMUTATED file (an inline
Raw card instead of `card("Raw", …)`), so all six mutants scored as caught
with none tested; the whole-tree gate found it and the audit could not by
construction. Both harnesses now run the test on the unmutated file FIRST
and stop if it is red; C.3's audit re-run under the guard stands (7 of 7);
this slice is 7 of 7 with a real baseline, which exposed one real hole
(two raw blocks on the person page; dropping one still satisfied "the
helper is named somewhere"; the test counts now). And the OLDER C.3 harness,
run afterwards, restored `console/index.html` to its own snapshot, silently
reverting the entity pages with the suite still green; caught by a diff
against the expected file. A harness that restores a file can un-write
work; the check is a diff, not a green suite. Both in CLAUDE.md.
RULED next for gx10-2, C.5: (1) the heat row is drawn or deleted: read
`mind/rhythm.py` (state `mind.rhythm_baseline` and `mind.rhythm_now`, the
occurrence ledger) at the WRITER first; if the 7x48 grid has a writer, a
`/api/mind/rhythm` route (guarded, in the contract, fixture by the writer)
and a Think panel drawing the heat row with `cell` marked; if it has none,
the primitive is deleted with the reason, not kept as an unused shape. (2)
Settings' backend and danger ops are NOT built: danger ops are Ryan's to
want (his "leave for now" family), listed as ABSENT with the reason. (3)
results 112 brought to the brief's structure with Part C's receipts,
sizes per phase, the render harness's guard and the snapshot-restore
finding, so the results file is the record and not these messages. Then
gx10-2 holds for the Phase 6 brief, which the planning session writes.

## The entity pages LIVE (2026-09-26 16:45Z record; gx10-1's step line 16:41:42Z)

Pulled to 73ea5fc9, 153,872 bytes byte-identical, 38 spa tests green, no
restart. Census of `entities.yaw_frame`: (NULL) 30,932 (pre-0017), `body`
66 (every row written since 0017, pose columns filled on all), `head_camera`
0. gx10-1's observation, adopted as the instrument: the object page's note
fires for an ABSENT frame and an explicit `head_camera` alike (right for
the reader; the angle is the camera's either way), so the page cannot tell
a pre-0017 row from a post-0017 stale-pose row; the watch for a
`head_camera` row is the census query, not the page. And the first fresh
LOOK Ryan triggers is likelier to resolve an old NULL-framed row (30,932)
than a `body` one (66), so D.6's `in body` reading depends on the looked-at
object having been re-seen since 14:01Z; his return-list item says so.

## C.5 DONE (2026-09-26 17:21Z record; gx10-2: 5573bc89, merged e9983af9, both ancestors here); Part C CLOSED but for Ryan's reading

Gates: lint clean; 6,566 passed, 25 skipped, 1 xfailed; three orders green at
6,591 in 224 files. Size 157,641 B / 46,701 B gzipped (47 percent); longest
line 522 through every phase. (1) The heat row is DRAWN, and the writer
corrected this brief: the rhythm grid is NOT 7x48; `cell_key`
(rhythm.py:116-119) is `wkdy|wknd:<hour>`, two classes by 24 hours, 48
cells (RRRobot's day-by-half-hour shape arrived ahead of the Hexapod
reading, the second time after sparks.js's index axis). `GET /api/mind/rhythm`
in the contract, guarded, bounded by construction (the writer makes exactly
48 cells), two state reads, counts and probabilities only. A cell never
folded is `null`, never 0.0 (a zero probability is a reading, an unfolded
hour is not; `n` is 0 for both), drawn HATCHED not pale. Fixture by calling
`day_cells` then `fold_day`, three weekdays only so the weekend stays
unfolded; its first version was wrong by the timezone offset (`cell_key`
reads the hour in DEFAULT_TZ) and now asks the writer which cells it
folded. (2) Settings names what it lacks: backend has no route; danger ops
deliberately absent, Ryan's to want, asserted including that none was wired
quietly. (3) results 112 is the record: Part C at heading level, a per-phase
size table, and a closing section on what Part C learned about its own
instruments. Two findings: a mutant left the Settings card inside `if (0)`
and passed a text-only test, so the test requires the card appended as a
statement and a whole-bundle test refuses `if (0)`/`if (false)`; and a new
route has THREE transcriptions (the contract table, CONTRACT_PATHS,
CONTRACT_ROUTES), two updated by hand and the third caught by the gate, the
cost of a route being three edits and a gate that notices two.

## C.6 RULED (2026-09-27 03:42Z, gx10-2): the state-prefix scan for the Think domain's curiosity and reverie cards

Route 11 recorded these two cards as needing a capability the route did not
have. C.6 builds it: the writers read first (mind's curiosity writes
`curiosity.<slug>` state rows; reverie.py carries a writer name and no STATE
constant, so what it writes, if anything, is stated); a guarded route in the
contract (all three transcriptions) answering COUNTS by prefix over the
state table, never a slug (the slugs derive from Ryan's conversation;
CLAUDE.md's state-keys rule), with the newest and oldest ages and the
last-day count beside the total; fixture by calling the writer; the two
Think cards drawn from it, with the API's reason where a prefix has no
writer; seeded and empty renders; mutation audit on a green baseline; size
and longest line reported. Brain-side console code, rides the next gated
brain restart.

## C.6 ON ORIGIN (2026-09-27 04:42Z record; gx10-2, 0b260c84); a "no writer" comment of B.5's was wrong

`GET /api/mind/curiosities`: counts and ages by prefix over `state`, never a
key; guarded; one bounded scan (cap 5,000 over a population of about 170)
and two keyed reads; `total` and six `buckets[]` (the plain `curiosity.<slug>`
rows, the loom, reverie and preoccupation arm prefixes, `belief-`, `replay-`)
each with `n`, `newest_age_s`, `oldest_age_s`, `last_day`, `no_stamp`.
`belief-` and `replay-` answer `n: null` with the reason, not 0: `belief.py`
and `replay.py` call `arm_curiosity` zero times (a source reading, since a
prefix nobody has armed yet counts 0 exactly like one nobody can arm), and a
row turning up under either flags `unexpected_rows` rather than being
counted quietly. THE WRITERS, read first: a plain curiosity via
`residents._write` (curiosity.py:228); loom, reverie and preoccupation arms
via `residents.arm_curiosity`; the render row `mind.curiosity`; and
`mind.reverie` HAS A WRITER: reverie.py:87 hands REVERIE to `loom.nightly_for`
and loom.py:287 writes `mind.<spec.name>` every night the faculty runs. B.5's
MIND_DOMAINS comment ("mind.reverie HAS NO STATE ROW") was the census fault
inherited as documentation, `world.camera_ok`'s shape again; the comment,
the test docstring and a four-line reproduction are corrected in this push.
The row carries no `items` list, so the domain page was wrong about reverie
either way, for a different reason than written. And `row_writers` is not
the faculty: every `curiosity.` row is written as `mind.residents`
deliberately (the memory tool's key must not take the mind's prefix), so a
page labelling the faculty from the writer column would be wrong on all
three arms; the faculty is the prefix, and each bucket carries its arm site
in source. Brain-side console code; rides the next gated brain restart with
the mint story and the loop-name fixes.

## C.6 closed; three notes from gx10-2 into CLAUDE.md; C.7 RULED (2026-09-27 04:44Z)

gx10-2 finished C.6 with nothing running (0 unpushed, look servers stopped,
no listener on 18790-18799 at 04:42:37Z) and took the reporting rule: a
step line at the moment it stops working on a part, naming the part, its
commit, the three gate verdicts and whether anything still runs. Three notes
carried into CLAUDE.md: the three no-writer comments of the day all reasoned
from the absence of a name in one file rather than the call graph; the
`writer` column on curiosity rows names `mind.residents` for every faculty,
a trap for any query grouping by writer; and a same-length, same-second
mutant runs the previous compile (`.pyc` validated on mtime seconds and
size), so a harness drops the `.pyc` and bumps the mtime per write. C.7
RULED for gx10-2: the loop-variable shadowing check as its own lint,
`tools/shadow_lint.py` in `tools/row_keys_lint.py`'s style, wired into `make
lint` beside it: a `for`/comprehension/`with`/`except` target that rebinds a
name already bound in the enclosing function scope (PLW2901, PLR1704, B020
and A001 all read zero on the mint-story shape, established); seen to FAIL
first on the mint story's reconstructed shape, then run over the whole
tree with every hit fixed in code or, where the rebind is deliberate and
harmless, marked with an inline comment the lint honours, the count stated;
tests for the lint itself against fixtures that must fail and must pass.

## C.7 ON ORIGIN (2026-09-27 05:25Z record; gx10-2, cb77557d); its first run found a LIVE DEFECT in the brain's voice path; RULINGS

`tools/shadow_lint.py` (486 lines) in `make lint` beside row_keys_lint: a
for/with/except target that rebinds a name already bound in the enclosing
function scope; seen to fail first on the mint story's reconstructed shape,
where `ruff --select PLW2901,PLR1704,B020,A001` passes. Receipt: lint clean
(477 files, 2 lines carry `# shadow-lint: ignore`), 6,701 passed, three
orders at 6,726 in 228 files. Whole tree: 150 findings to 6 through three
measured cuts (85: a previous `except ... as` name is deleted at the
handler's end and cannot be clobbered; 13: a `with ... as` name counts only
while its block is open; 46: a binding dies with the innermost loop
containing it), each cut re-driven against the mint shape. The six: THE
DEFECT, two perception renames (`persons_store.load`'s state `row` bound 24
lines above a loop over `row`, harmless by ordering; `replay.assert_rules`),
two deliberate ignores with reasons. THE DEFECT: `ModelGateway.abort_ambient(*,
tier, reason, consumer=None)` looped `for consumer in stopped:` over the
names it had just aborted, and the next line is `drop_deferred(...) if
consumer is None else []`, so the deferred ambient work was dropped ONLY WHEN
NOTHING HAD BEEN ABORTED, the inverse of task 18's 2026-09-07 ruling, and the
log line reporting the drop could never fire; a voice turn that cut an
in-flight ambient call, the one turn whose prefill should take the deferred
warm's place, is the one case where the warm survived. Every existing test
staged one half of the pair (the deferral test with an empty `stopped`; the
abort test with no deferral): test the sequence, not the predicates. The
new test stages both in one call, watched to fail on the shipped code and
again on the reverted rename; a second asserts a targeted abort leaves
deferrals alone. Two of gx10-2's own faults in results 112: a probe written
into the served `console/` directory (the `_stage()` shape; the tool gained
a `paths` argument and the probe moved to tmp_path), and a zero-argument
callback swallowed by `drop_deferred`'s deliberate suppress, indistinguishable
from the defect (the assertion is on what the callback RECORDED). RULINGS:
(1) gx10-1 takes the gated brain restart NOW, Ryan away, carrying the mint
story (267bac39), the loop-name fixes (d7f4f96e), C.6 (0b260c84) and C.7's
gateway fix (cb77557d), after a pull and a whole-tree receipt on the new
tree; the step line reads, from the new child, the first `abort_ambient`
drop line if a voice turn ever cuts an ambient call (untested until Ryan
speaks, in those words). (2) The comprehension target stays OUT of the
gate: a comprehension has its own scope and the shape cannot cause the
defect (run, not argued); `--comprehensions` remains a readability check
nobody is ordered to pass. (3) The `except`/`with`/loop-lifetime cuts are
the lint's own documented semantics, in its module docstring.

## The restart HELD on a red gate (2026-09-27 05:35Z; gx10-1); C.7.1 RULED

`tools/shadow_lint.py`'s `files()` (:411-419) walks `REPO.rglob("*.py")` minus
ruff's excludes and never consults git, so on gx10-1 it lints two untracked,
gitignored ROS2 install-space helpers under `base/ros2_ws/install/` (that
box's ROS2 build product, third-party generated code) and both `make lint`
and `make test` are red there for one cause while green on gx10-2, whose box
has no such directory; the tracked tree is clean (0 hits among 1,228 tracked
files). gx10-1 held the brain restart rather than act past a red gate, and
refused to patch the tool locally or plant ignore comments in regenerated
files. gx10-1's review of the abort_ambient fix: the loop target shadowed the
method's `consumer` parameter and the deciding line sits after the loop, so
`consumer is None` was False whenever anything had been aborted; PLW2901
could not have caught it (a target overwritten in the body is a different
class from a target shadowing a parameter). RULED: no restart past red;
C.7.1, gx10-2 first: `files()` takes `git ls-files -- '*.py'` as its
population (the walk only outside a git tree, stated), a test that an
untracked file is not linted and a tracked one is, pushed first with a
union receipt; gx10-1 restarts on that hash after its own receipt. The
defect has been live since task 18; an hour more is not a new risk.

## C.7.1 ON ORIGIN (2026-09-27 06:05Z record; gx10-2, 35a38fc0); the gate unblocked

`shadow_lint.files()` takes `git ls-files -- '*.py'` as its population:
tracked-but-modified read, untracked never (gitignored or not, both tested),
ruff's excludes on top, a staged deletion handled by the existence check;
the walk only outside a git tree, and the run names its population on both
verdicts. Eight tests, this repo's own population asserted equal to the git
source so a return to the walk is a failing test on gx10-2 rather than a red
gate on gx10-1. Union receipt: lint clean (477 files), 6,709 passed, three
orders at 6,734 in 228 files. gx10-1 restarts on it with the five-item
manifest. CLAUDE.md gains the population clause.

## THE BRAIN RESTART TAKEN (2026-09-27 06:14Z record; gx10-1's step line 06:12:19Z; tree 35a38fc0; child 418435)

Receipt on 35a38fc0's tree before the restart: lint clean (shadow-lint 477
files from git ls-files, its population named), 6,711 passed, 0 anchored
failures; both earlier reds gone with the one cause. Gate 06:12:18.917Z all
four OPEN; tree clean; brain.service directives identical; all five manifest
hashes verified ancestors in the same call, the chain exiting non-zero on
any miss: 267bac39 (mint story), d7f4f96e (loop-name fixes), 0b260c84 (C.6),
cb77557d (C.7's abort_ambient fix), 35a38fc0 (C.7.1). Child 3870436 to
418435, 3 fds on the store, NRestarts 0, knobs unchanged, schema 17,
perception untouched (one commit, one unit). The two new routes live against
a control: /api/mind/domain/curiosity 200, /api/mind/rhythm 200, /api/runs
200. C.6's privacy property re-checked off the WIRE: a regex for a real
`curiosity.<slug>` over the live response finds nothing; verified twice, in
code and on the wire. The abort_ambient drop line is UNTESTED until a voice
turn cuts an ambient call (its log line has, so far as the code can tell,
never fired), so FIVE live rules now wait on Ryan being in the room:
person.minted, person.key_migrated, a person row's yaw_frame,
bumps_from_residual under a slow pan, and this drop line. The 08:45Z nightly
will be opened by child 418435. test-orders on this tree deferred to a quiet
stretch, stated.

## C.8 and C.9 RULED (2026-09-27 06:16Z; gx10-2's proposals, both approved)

C.8: the abort_ambient drop is not merely untested but UNOBSERVABLE:
/health's ambient block (app.py:4704-4711) carries in_flight, aborts and
exempted and not `dropped`; `gateway.ambient_dropped` (initialised :550,
incremented :716) is exposed nowhere, and the drop's only trace is a
log.info in brain.log, which carries transcripts and is never read raw. The
health block's own comment calls `aborts` the one thing about the yield
rule's second half that cannot be read after the fact; the drop is the other
half and less observable. RULED: one key, `dropped`, on /health's ambient
block, with a contract test that it is present and moves when drop_deferred
runs; brain-side, rides gx10-1's next gated restart, ordered when on origin,
so Ryan's first voice turn over an ambient call proves the fix in one read.
C.9: four of the older 112 mutation audits (mutate3, mutate6, mutate12,
mutate_g5) each carry exactly one same-length mutant and are AT RISK from
the same-second .pyc bug (not proven untested; the second condition may not
have held); five more (mutate4, mutate5, mutate_b5, mutate_g2, mutate_g4)
could not be parsed and are unknown. RULED: re-run the four under the fixed
harness and read the five, each result into results 112 beside the audit it
confirms or corrects.

## A TTL TIME BOMB in the test tree (2026-09-27 06:45Z record; gx10-1's read); C.10 RULED ahead of C.8's push

test-orders on the live tree went red at 06:30:00.000Z: green at 06:12Z
(6,711), green orders 1 and 2, red order 3 (06:27 to 06:34Z), red
deterministically since, two tests in tests/rules/test_task35_repair.py. The
`box` fixture hard-codes a bank stamped 2026-09-13T06:30:00.000Z;
persons_store's 14-day drop is enforced at the read (persons_store.py:54-63;
TTL_S 1,209,600 s); at 06:30:00Z today the bank stopped being retired-and-
skipped and became expired, and `retired_banks_skipped` fell from 2 to 0.
Established by exclusion: `find -newermt` over the repo and both state
directories returned nothing between the green and the red, so the clock
was the only variable; gx10-1 had it wrong twice first (order-dependence,
then B.0's load change). Prediction stated to be checked: the fixture's
2026-09-13T10:29:46.362Z and 10:40Z stamps arm at 10:29:46Z and 10:40Z
today. The tree's push gate is red on every box until fixed; the 06:12:19Z
restart predates the arming and is unaffected; nothing pending needs a
restart. RULED C.10 for gx10-2, ahead of C.8's push: derive every stamp in
the fixture from now minus a stated interval, seen to fail on the old
fixture at today's clock; no skip, no xfail; then sweep tests/ (50 files
carry September stamps) for literal stamps a TTL, linger, window or age
reads against and derive those, count stated. Task 105 B.7's rule in the
mirror, now a CLAUDE.md clause.

## C.10 built; the clock-shift sweep's findings; C.11, C.12 RULED (2026-09-27 07:44Z record; gx10-2's report, push pending the last sweep offset)

C.10: every stamp in test_task35_repair.py's fixture derived from now (no
literal 2026-09 stamp left outside comments), so gx10-1's 10:29:46Z
prediction settles on the mechanism, not a deadline. C.8 was built beside it
(`dropped` on /health from gateway.ambient_dropped; docs/rules/brain-core.md:456
updated; four tests seen to fail with the key removed; counter AND callback
both asserted because drop_deferred suppresses). THE SWEEP was an instrument,
not a grep: `pytest_clock_shift`, one stdlib plugin loaded with -p, the whole
suite run as if 30, 180 and 400 days from now. Found: test_console_mind_views
seeded its mood series at epoch 1788000000 (2026-08-29T10:40Z), 28.8 days
inside a 30-day window, due red on both boxes within about 29 hours, now
derived; test_perception_persist carried eight literal 1_800_000_000.0 wall
bases (2027-01-15, in the FUTURE) while LedgerStore.load takes its TTL cutoff
from the real clock, due red 2027-01-29, four months of warning; and
test_perception_gaze and test_body_gaze_relay (six tests) fail at +180 not
+30 because ingest_head._recompute (:988) and _issue (:1346) read
time.time() directly while every other stage takes the injected clock, a
genuine cross-clock dependence on the robot's gaze path. Three literal
epochs classified SAFE with reasons. The instrument's limit stated: five
failures at every offset are artefacts (tests asserting the age of a file
they created), and one offset probes only windows shorter than itself. A GAP
pinned by a test: persons_store's `record["expired"]` reads 0 for a bank the
query's `last_seen >= cutoff` (:425) dropped, since the counter (:505) sees
only banks refused in memory; six banks vanished this morning and the loader
said nothing had expired. One self-inflicted delay: `rm -f` on a log after
systemd-run had opened it, eighteen minutes written into a deleted inode.
RULED: C.10 and C.8 push together after the last offset; C.11 (gx10-2):
ingest_head's _recompute and _issue take the injected clock, tests at 180 and
400 seen to fail first, a perception change on the next perception publish,
no behaviour change when the injected clock is the real one; C.12 (gx10-2):
the loader's `expired` counts the rows the cutoff excluded, the pinning test
flipped, same publish; pytest_clock_shift stays in tools/ as `make
test-clock` (30/180/400) run before any publish touching a TTL, linger or
window and on quiet stretches, not per push, its docstring naming the
artefact class. C.9 after C.11 and C.12.

## C.11 WITHDRAWN pending diagnosis (2026-09-27 07:45Z; gx10-2's own correction, and mine)

The premise, ingest_head's `_recompute` and `_issue` reading `time.time()`
independently of the injected clock, does not survive the two lines:
:988 is `_iso(time.time() - (now - since))`, wall-now minus an age taken on
the injected clock, and :1346 is `_iso(time.time() + restart_cooldown_s)`, a
future stamp from a duration; both calendar-independent. gx10-2's static
pass flagged any clock call not assigned to `now` and cannot tell a duration
conversion from an absolute comparison. My share: I had read both lines
before ruling C.11 a defect and did not see the shape either. What IS
established is the measurement: six tests in test_perception_gaze.py and
test_body_gaze_relay.py fail at +180 and +400 and pass at +30, the failing
assertion `rig.state.target is None`. Two candidates, neither confirmed: the
rig's own fixture mixes clocks (test_perception_gaze.py:122 sets
`self.wall = [1_800_000_000.0]`, 2027-01-15, and :153 stages a slot with a
literal `ts="2026-09-14T11:00:00.000Z"` against `received_at=self.wall[0]`,
a four-month gap inside one fixture, C.10's own class); or
ingest_head:650,667's `arrived_at=time.time()` on the HTTP fetch path, which
the gaze tests stub. Diagnosis after the +400 sweep finishes, since a second
pytest competes for CPU with a timing-sensitive suite. RULED: C.11 as
written is withdrawn; nothing on the gaze path changes on a refuted
premise; if the cause is the rig's literal `ts`, it is a fixture fix in
C.10's class with no perception publish. C.12 stands (read from code). The
static-pass limit goes into pytest_clock_shift's docstring. CLAUDE.md's
clause corrected in place, dated.

## C.10 and C.8 ON ORIGIN (2026-09-27 08:20Z record; gx10-2, c104738d, three commits); the gate green again

Union receipt after the rebase: lint clean (shadow-lint 478 files from git
ls-files), 6,716 passed, three orders at 6,741 in 229 files, 0 anchored
failures. C.10: the fixture's stamps derived from now plus the two the sweep
caught (the mood series inside its 30-day window; the eight future wall
bases); +400 added nothing over +180, so the residue out to thirteen months
is five mtime artefacts and the six gaze/relay tests. C.8: `dropped` on
/health's ambient block, brain-side, riding gx10-1's next gated restart,
ordered for AFTER the 08:45Z nightly capture so its expected opener (child
418435) is not swapped under it. A third commit, kept un-amended: a
duplicate `from perception.persons import` line from running targeted tests
and not `make lint` before committing. Two instrument faults, one now a
CLAUDE.md clause: `systemctl show -p Result,ExecMainStatus` on a `--collect`
unit returns defaults once the unit is gone (Result=success for a run that
exited 1, read beside four anchored FAILED lines), so a transient unit's
verdict is its log; and `rm -f` on a log systemd-run had opened. Next on
gx10-2: the six gaze/relay tests' diagnosis, C.12, tools/pytest_clock_shift.py
with `make test-clock` and the predicate in its docstring, C.9.

## THE BRAIN RESTART FOR C.8 TAKEN (2026-09-27 09:08Z record; gx10-1's step line 09:05:31Z; child 767360; tree c104738d); `dropped` is a per-consumer map, not a count

Orders first on c104738d (three seeds at 6,740 in 229, no source mtime in
the window), so C.10's fix holds under the shuffle where it went red. Gate
all four OPEN, tree clean, directives identical, c104738d verified an
ancestor in the chain; child 418435 to 767360, 3 fds, NRestarts 0, knobs
unchanged, schema 17, perception untouched. THE READING corrects my
expectation: `.brain.ambient.dropped` (not a top-level `ambient` block) is
`dict[str, int]` keyed by CONSUMER (gateway.py:550, :716; app.py:4729),
currently `{}`, the correct representation of nothing dropped for such a
map; "a count, expected 0" was wrong about its shape, and not cosmetically:
`{}` is falsy but `dropped == 0` is False, so a badge written from my
description would have been wrong the moment it compared. The honest
description: a per-consumer map of drop counts, empty until a voice turn
cuts an ambient call; and the better instrument, since when it fills it
names WHOSE deferred work was dropped among A.3's twelve consumers. Two
repeats of gx10-1's own: a path guessed as top-level `ambient` read blank
(found by walking the response for any key named `dropped`), the third
blank-from-a-guessed-key of the day; and a backtick inside an `echo` ran
`dropped` as a command. C.8 is live and UNEXERCISED; it and abort_ambient's
drop line are exercised by the same event, and if the map fills while the
log is silent, or the reverse, that is a finding. SIX live rules now wait on
Ryan being in the room. C.12 is the only item queued for a perception
publish.

## C.11 DIAGNOSED: the rigs were the second clock-domain crossing; the future literal MASKED it (2026-09-27 09:43Z record; gx10-2, unpushed pending one confirm run)

Not the literal `ts` and not the gaze path: both gaze rigs ticked the BODY's
consumer with `bframes.iso_ms()`, the REAL process clock, while every frame
they had produced carried the rig's injected stamps; `GazeConsumer.tick`'s
docstring names its expected caller (the shell's `Clock.wall_iso()`) and
why (rules 19.3: the motion system has exactly one clock-domain crossing,
and this is not it). Both rigs now pass their own wall. Three measurements
isolate it: consumer on the rig's clock, green today, +180 and +400;
consumer on the real clock with a now-relative base, STILL RED at +400 (so
deriving the base fixed nothing); consumer on the real clock with a base one
day in the PAST, RED TODAY, and with the original 2027-01-15 literal, GREEN.
The three tests passed only because the literal sat in the FUTURE, so every
frame read as not-yet-stale: the SIGN of the gap did the work, not its size,
and nothing on the robot changes. tools/pytest_clock_shift.py and `make
test-clock` land WITH the fix so the closing commit ships the check that
found it. The target's verdict is "did EXACTLY the known artefacts fail"
(five, listed by test id), failing also when an artefact STOPS failing;
eight tests drive it (an extra failure is a CALENDAR FINDING, a missing
artefact STALE, an empty log stale not a pass, a collection ERROR a
failure, every listed name checked to exist). Three self-caught faults:
`-q` piped through a grep for FAILED|passed printed nothing on a clean run
(silence read as success); a first version exited 1 on every run; and the
plugin loaded BY PATH from its own test re-ran the module inside an
already-shifted run, captured the shifted `time.time` as real and DOUBLED
the offset (+30 became +60) for everything collected after, four unrelated
tests failing and reading as different findings (a broken instrument
reading as a discovery); `install()` now takes its modules as parameters
behind a sentinel. C.12 note before building: a second indexed count over
face_prototypes below the cutoff counts ROWS where the field means BANKS,
so it is `count(DISTINCT person_key)`, cost measured on a fixture.

## C.12 and C.9 ON ORIGIN (2026-09-27 11:29Z record; gx10-2: 74f2f2ba, 44a32dd2; queue empty); RULINGS and C.13

Receipts on the union each time: lint clean at 480 files; 6,724 to 6,727
passed; three orders per push at 6,749 then 6,752 in 230 files; `make
test-clock` OK, the five known artefacts and nothing else at all three
offsets. C.12: `expired` counts the drop the TTL performs, as
`count(DISTINCT person_key)` below the cutoff; measured cost: `load()` p50
70.8 ms of which the count is 54.4 ms, and of that 50.1 ms is `store.query`
materialising 10,800 rows (a 2 KB embedding blob decoded per row to read one
TEXT column) against 0.6 ms for the key set and 11.9 ms for the distinct
count in SQLite; affordable once at a brain start that waits minutes on
engines; a projection argument on `query` or a fifth store method would
remove it and `acl.py` refuses a fifth BY DESIGN. C.9: nine audits re-run, no
conclusion wrong, mutate6 structurally immune (HTML). Two findings above the
answer: (1) the obvious control (the unfixed harness's hole reappearing)
caught all 15 mutants, because the bug needs the mutant write in the same
whole second as the restore and cannot be summoned, so a passing harness
proves nothing either way; the MECHANISM was proved deterministically
instead (bench/112/gx10-2/c9_pyc_mechanism.py) and the nine re-run under a
shim that edits none of them. (2) The one surviving mutant (recomputing
body_yaw_deg from the row's own head_yaw_deg and azimuth) is EQUIVALENT, not
a gap: perception writes all three from one tick so a row is self-consistent
by construction; closing it would have needed a fixture row no writer
produces; named and left alive. It did find a FALSE CLAIM in a docstring
(the fixture's body_yaw_deg "is NOT what today's head yaw would give", when
it necessarily is), corrected to say what the test pins and where the
discriminating test belongs (a consumer using the CURRENT pose). RULED: (1)
the store projection is DECLINED for now; 54 ms once at brain start is
affordable, the ACL's refusal of a fifth method is a design worth more than
the milliseconds, and the cost is recorded here to be revisited if a second
caller pays it. (2) The current-pose discriminating test is deferred until
a consumer reads the current pose against a stored bearing; none does
today (look.py reads the row's angle by frame). (3) C.13 for gx10-2, riding
the perception publish with C.12: `person.identity_resolved` rows carry the
resolution's evidence beside the name they already carry (people.py:646
emits identity, pid, was_key only): the track's `confidence` (track.py:863,
the vote mean), its vote count and agreement, and the gallery match's
score and gap to the second-best label where the Match carries them;
declared in both row_keys; counts and scores only. Ryan's word is that most
face ids were false; the resolutions that named him from a picture need a
score beside them before anyone tunes MATCH_THRESHOLD 0.4. The perception
publish (gx10-1) then carries C.12 and C.13 together.

## C.13 ON ORIGIN (2026-09-27 12:32Z record; gx10-2, 0ab3a03c); three things the reading changed; eight stubs; C.14 RULED; the perception publish is due

Receipt on the union: lint clean at 480 files, 6,730 passed, three orders at
6,755 in 230 files. Six fields on `person.identity_resolved`, counts and
scores only, declared in both row_keys. (1) The vote count and agreement did
not exist to be carried (`Track._update_status` kept only `best_mean` as
`confidence`); persisted in the SAME statement group as `confidence` from one
window so a row never pairs a mean from one tick with a share from another
(the `runs`-row fault designed out). (2) The GAP did not exist and the
obvious version would have been wrong twice: `Gallery.match` keeps only the
winner and never scores a runner-up below MATCH_THRESHOLD, so the gap is
taken BEFORE the threshold filter (a close runner-up under 0.4 is exactly
the ambiguous case the field exists to show) and to the best score of a
different LABEL, not a different key (`_labels` maps many keys to one
person; a gap to his own second bank would read as ambiguity where there is
none). (3) `match_gap` is null for a one-label gallery, never 0 (a zero gap
is a dead heat; no second identity is not that). THE FAULT EXPOSED: eight
hand-written `Match` stubs (seven test files, one bench harness) each with
the five fields the tracker happened to read; two broke at once, six were
latent. The repair not taken: `getattr(det.match, "gap", None)` in the
tracker, which would have restored the silent divergence in all eight and
made every future field read as absent. All eight now build from the real
class. The one deviation: bench/113/gx10-2/sequences.py, task 113's frozen
record, was updated because tests/rules/test_person_churn_sequences.py
imports it BY PATH and it is therefore a live dependency of the suite.
RULED: the update stands for today with its reason in the file; C.14
(gx10-2, small): the harness CODE moves under tests/ (a shared helper the
sequence test imports as a module), bench/113/gx10-2/ keeps only the tables
and the run's receipt, so a bench file is never again a live dependency and
stays frozen. The clause: one hand-written stub of a writer's type is a
risk, eight are a guarantee the type and its fixtures disagree eventually
with nothing warning. THE PERCEPTION PUBLISH is due on gx10-1 with C.12 and
C.13 (0ab3a03c): pull, the full four gates on the publishing tree,
perception first, the step line reading the new child's load record
(`expired` with its DISTINCT count) and any identity_resolved row's six
fields from the new child's own pid; no brain restart is needed unless
the brain reads the event's new fields (it does not today).

## C.14 ON ORIGIN (2026-09-27 13:07Z record; gx10-2, 548c57c8); C.15 RULED

The harness is `tests/rules/churn_sequences.py` (git mv, history kept), a
three-line module import replacing a path-load that had to register the
module in sys.modules before executing it because `@dataclass` resolves
annotations through `sys.modules[cls.__module__]` (a discovery someone had
already paid for and commented); bench/113/gx10-2/ keeps the logs and gains
a README; the file is still the sweep driver as a module and pytest does not
collect it. Two claims the move invalidated were corrected in the same push
(the test's docstring; results 113's A.2 header now records the move, the
date, the new command, and that every number below was produced at the OLD
path), the results-sweep rule pointed at a path. Under ruff the 928
never-linted lines had one error, an unsorted import. Receipt: lint clean at
481 files, 6,730 passed, three orders at 6,755. RULED C.15 (gx10-2): a
section 0 at the top of results 113, "the state of the question", written
from the file's own numbers with no new reads: what the churn is (the
surface, the phantoms, the drift), what is live (B.0 to B.2, B.1.1, C.1 and
the instruments), what is unexercised until a face, and what waits on Ryan
(the mint guard, the pair of constants, the bank floor), each with its
section reference; then a cross-check of docs/RYAN-DECISIONS.md's entries 1
to 4 against results 113's numbers, reporting any discrepancy to the
planning session and editing that file never.

## C.15 ON ORIGIN (2026-09-27 13:42Z record; gx10-2, b9355039); the decision log's audit

results 113 gains a section 0, the state of the question, prose from the
file's own numbers, every line pointing at its section. The audit of
docs/RYAN-DECISIONS.md entries 1 to 4 against results 113 (re-read after the
rebase): entry 1 clean in every figure; entry 2's "measured over two weeks"
invited a longer history that does not exist (the 14-day window admits
every row, 1,187 visits in 13.70 days); entry 3's cost was the WRONG cost
(privacy, where results 113 A.2 says in as many words it is a PHANTOM cost:
a lower floor banks phantoms sooner and in greater number, and a yes to 3
partly spends a yes to 1, which neither entry said); entry 4's angle range
was wrong (38.5 to 48.3 degrees, two of the six sites well inside the
48.44-degree half-width, so "the far edge" could have sent Ryan to the
wrong wall). All three corrected in the log by the planning session; the
results 35 citation on the candidate pid confirmed at results 35:251.

## C.16, the stale-claims sweep, ON ORIGIN (2026-09-27 17:26Z record; gx10-2, 6d3715d4); gx10-2 STOOD DOWN

Six claims corrected by dated notes at the point of citation, never a
rewrite. The highest-yield query, not in my list of families, was a grep
for `<file>.py:<line>` citations into persons_store, people, track and
gallery: docs/rules/perception.md row 114 stated a fixed defect as live (the
merge record not surviving a restart, fixed by B.0) with three moved
citations, and row 111's `_maybe_leave` had moved to :834 (the 42 s floor
unchanged); results 112's C.10 paragraph was present-tense about the gap
C.12 closed, with two moved citations; shadow-lint's "477 files clean" is
481 today; CONTRACT_ROUTES is 41 routes, not 39; two "results 111 section
7.x" citations named no file (the merge has since made the pointer say
which). Confirmed clean with the reason: the nightly's hour ("the 04:00 job"
is correct, only a 04:00Z would be stale, and there is none), the counter
names and placement, the console's routes and keys, the harness's path. Two
deliberate non-corrections: perception.md row 58 cites UPSTREAM gallery.py
(a carry), and mind-faculties.md's people.py is mind/people.py. One
self-caught slip: a route-count correction first named the wrong two routes
from memory, fixed by diffing CONTRACT_ROUTES against its table. Stood down
with nothing of its own running, checked by name (ss on its ports, a per-pid
/proc/*/exe walk); a `pgrep -f` had matched its own shell, the self-match
fault in the last command of the last task, not sent. Left running: the two
nemo-speech units, the 1 Hz sampler, task 99's watchdog.

## Hazards

The console API never blocks the turn path; a route's cost is measured on
the live store before it lands. The page is served from the tree by
StaticFiles, so a commit to `console/` is live on the next request without a
restart; a half-written page is therefore published by a pull, and the SPA
is developed in a worktree and pulled only when green. No text of Ryan's in
any new field. The CSP stays `default-src 'self'`.

## Record

`docs/results/112-console-organism-view.md` per phase; the contract file per
route; REWRITE-PLAN 6.5 and Phase 7 updated at each phase's landing.
