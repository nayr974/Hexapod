# Task 218: a reader with no writer is blind, and a swallow with no row is silent (gx10-1)

Box: gx10-1 (`brain/src/brain/app.py`, `brain/src/brain/scheduler/jobs.yaml`,
`brain/row_keys.py`, `mind/src/mind/*.py`, `brain/src/brain/mind_loop/brief.py`,
tests). Worktree, never the live tree; LIGHT receipt per 193 unless the span's
paths say otherwise; the publish is this box's gated restart, with the step line
193 and 198 require. Every command that could POST names `-m "not live"`.
Results: `docs/results/218-a-reader-with-no-writer-is-blind-and-a-swallow-with-no-row-is-silent.md`.
Author: the planning session, 2026-10-17. **Serves `docs/architecture/personality.md`
section 4** (the inner life reads the room it is in: mood, rhythm, prediction and
vitals take the room row as an input, and three of their five readers have been
handed None on every tick), **section 9** (the scrobbler's source is wired under a
silence that cannot tell a failed wiring from a core that is off) and section 14's
rule that a faculty is never dropped without its row saying so.

## What is known before the brief is sent (the writers were read in the hour; the citations are to f1f564de's tree and the worker re-reads each before acting)

- **The scrobbler's source is assigned under `contextlib.suppress(Exception)`**
  at `app.py:3942-3946` (gx10-1's own report, results 215 section 8; the live
  checkout numbers that line 3921). `briefing_music.py:129` reads it back as
  `getattr(mind, "roon_now_playing", None)`, and the default when the attribute
  was never set is `roon.stub_now_playing` (`roon.py:136-146`), which returns
  None and whose caller records `skipped, no transport`. So a wiring that raises
  leaves no line, no row and no `SWALLOWED_SITES` entry, and the symptom is a
  `skipped` row that reads like waiting for the core. It is the fault 211 step
  2c repaired at `app.py:3170` and `:3187` (the two attaches, now
  `self._record_swallow(SWALLOWED_SITE_…, exc)` with the sites declared in
  `row_keys.py:2560-2575`), 770 lines down the same file. The evidence that the
  live wiring succeeded is INDIRECT: gx10-1 read `state.mind.music.last_check`
  skipping `unreachable` with the core's own sentence (errno 113), which the
  stub cannot produce. "Probably" is the finding; the repair makes it a row.
- **`jobs.yaml:34-38` says `briefing_fetch` shares the integration probes'
  backoff.** It does not: `briefing.py:125` is `FETCH_CRON = "17 */3 * * *"` and
  `supervisor.py:296-299` registers the job with that cron, in the scheduler's
  zone (`timezone: America/Vancouver` in the same file), so the observed fires
  are 07:17, 10:17, 13:17, 16:17, 19:17, 22:17, 01:17 and 04:17 UTC and the
  fill lands about three minutes after each. The comment joins the registration
  ROUTE and the INTERVAL with one "and" and then says the fetch "is added the
  same way"; only the route travels. It misled gx10-1 into withdrawing a true
  claim (results 216 section 8c, withdrawn, 8g carries the derivation). It is
  the circular-citation defect 211 step 2b repaired six lines above it.
- **Nine `state` rows are read with no writer anywhere** under `brain/`,
  `mind/`, `perception/` or `body/` (gx10-2's census, results 217's writerless-rows table,
  by AST over sites; the planning session re-read the five `room_now` lines):
  `mind.room_now` (5 readers), `mind.engagement` (2), `mind.becoming` (1),
  `mind.goals` (1), `mind.interests` (1), `mind.lived` (1), `mind.robot_intent`
  (2), `body_pose` (1), `day_boundary` (2); and `route_effects.last_appraisal`
  (`route_effects.py:626`) has no caller.
- **The `room_now` five are not one fault but two.** `mind/common.py:446-447`'s
  `state_key` prefixes every name with the mind's prefix, so
  `read_state(store, "room_now")` asks for `state.mind.room_now`, a row nothing
  writes; perception writes the bare `room_now` (`perception/row_keys.py:832`
  `ROOM_STATE_KEY`, `room.py:RoomStage.payload`), and the brain's own seam for
  it is `turn/gates.read_room` (`gates.py:526-531`). Of the five readers, TWO
  fall through to the bare row on the None (`brief.py:157` via `_bare` at
  `:189`; `mood.py:1094` via `_room_row` at `:1155`, whose docstring calls the
  bare key "the gates' fixture", which is wrong: it is perception's live row),
  so they pay a dead read every tick and then get the room; THREE do not
  (`predict.py:257`, `rhythm.py:608`, `vitals.py:385`) and have read None on
  every tick since they were written. [CORRECTED 2026-10-17 17:24Z, gx10-1 against the blob
  at f0e01cd9: ONE is blind, not three. `predict.py:255-263` falls through to the
  bare key on None; `vitals.py:376-385` reads the bare key FIRST and `read_state`
  last; `rhythm.py:608` alone has no fallback. The planning session read the
  cited line and not the three lines after it, and gx10-1's step 0 repeated the
  read; both are the read-the-consumer rule broken at the line that quotes it.
  The live footprint of the one blind faculty, all time: `state.mind.rhythm_now`
  written every tick with `observed.present` None and 0 deviations, 0 ledger rows
  with `source='rhythm'`, beside `mind.mood` and `mind.soma` writing the same
  minute. AND THE SEAM ALONE WOULD MAKE RHYTHM WRONG: `tick_rhythm`
  (`loop.py:577-581`) calls `tick()` with no `inputs`, `RhythmInputs.identities_present`
  defaults to 0, so a sighted room with nobody counted emits `absence_unexpected`
  with somebody standing there (measured on the live row: blind -> present None,
  no deviations; seam only -> present False, `absence_unexpected`; seam plus the
  derivation -> present True, none); the worker derives `identities_present`
  through one copy (`rhythm.identities_in`), the right call.] CLAUDE.md records this row with one
  reader; the census says five. `read_state`'s docstring (`common.py:451-457`)
  says a read that fails proceeds without it, which is why no ERROR ever said
  so: the fail-open class, in the mind's own words.
- **`briefing_read` leaves the robot at every restart and cannot return for up
  to one fetch period** (gx10-1's measurement after the 16:39:07Z restart: `/health.tools`
  14 tools in 8 families before, 13 in 7 after, no `briefing` family, while
  `summary_state` read fresh, 7 stories, age 1,611.6 s against `FRESH_S` 21,600;
  its first two readings said `fresh False` from a store stub returning the
  payload where `briefing.py:1177` (not :1176; corrected on gx10-1's step 0) does `(row or {}).get("json")`, and the third,
  with the real Row shape, is the one quoted). `apply_family`
  (`briefing.py:1255`, 'register `briefing` iff the summary is fresh; withdraw
  it otherwise') has exactly two callers, `:915` in `briefing_fetch`'s `finally`
  and `:1363` at the end of `briefing_summarize`, and NO boot call; registration
  is process memory, both writers are job edges, so a restart is a third edge
  nobody wired and the robot holds a good briefing it has no tool to read until
  `FETCH_CRON` next fires (19:17Z today). There is no sanctioned run-now
  (`/api/jobs` is read-only, `api.py:1261`). The same family in a third guise:
  state only an edge rebuilds, destroyed by its owner's lifecycle.
- The remaining eight rows and the uncalled function are NOT diagnosed here.
  Each is either a reader whose faculty is live and whose row never had a
  writer (a defect, or a writer owed), or a reader left behind by a retired
  faculty (removed, with its row in section 14 saying so). Which it is comes
  from the writer's history (`git log -S '<key>'`), not from the name.

## Steps

0. **The premises, re-read in the hour.** Before anything is edited, the worker
   re-reads every `file:line` above in its worktree's tree and writes the tree id
   beside the table in results section 1; a line that moved is named, a claim
   that does not reproduce is a stop for that step and not a substitution.

1. **The scrobbler's wiring becomes a site.** `app.py:3942`'s
   `contextlib.suppress(Exception)` is replaced by the shape 2c built: catch,
   `self._record_swallow(SWALLOWED_SITE_SCROBBLER_SOURCE, exc)`, with the
   constant declared in `row_keys.py` beside `SWALLOWED_SITE_MIND_ATTACH` and
   added to `SWALLOWED_SITES` (the exact-set pins edited as declarations, the
   way 212 and 2c did). A test drives the wiring to raise (the import or
   `load_integration_env` patched to throw) and asserts one
   `swallowed_exception` row with that site; by reverse-apply the pre-fix tree
   produces no row on the same fixture, and both results go in the test's own
   text. The scrobbler's behaviour on a failed wiring is unchanged (the stub,
   `skipped`); only the silence goes. The worker also records, from the live
   row, which reader the scrobbler holds today: the `last_check` reason's KIND
   (the transport's or the stub's), never its text.

1b. **The briefing tool is applied at boot.** One `apply_family(registry, store,
   clock=...)` call on the lifespan after the registry exists and the store is
   open, the same shape as 2c's attaches and under a named swallow site if it is
   caught at all. A test drives a boot with a fresh summary row in the store
   (built by calling `briefing_summarize`'s writer, never a hand dict) and asserts
   the `briefing` family is registered before the first job fires; a second arm
   drives a stale summary and asserts it is not; by reverse-apply the pre-fix tree
   registers nothing at boot on the fresh fixture. The publish step line reads
   `/health.tools`' family count before and after the restart and the
   `briefing` family's presence at the new child's first `/health`, which is the
   first restart since 2026-10-14's ruling that does not lose the tool.

2. **The comment says what the code does.** `jobs.yaml:34-38` is rewritten to
   state the route (registered at runtime through `add_job`, because which
   integrations exist is read from `integrations.env`) and the intervals
   separately: the probes on their backoff (`FIRST_PROBE_S`, `MIN_INTERVAL_S`,
   `MAX_INTERVAL_S`), `briefing_fetch` on `FETCH_CRON` at `briefing.py:125`, in
   this file's zone, with the observed UTC fire set as the dated witness. The
   worker checks that `tests/golden/test_scheduler.py` and
   `tests/rules/test_boundary_one_zone.py` (both read `jobs.yaml`) assert
   nothing a comment change moves, and that the file still parses, before the
   commit; results 216 section 8g is cited, not repeated.

3. **The room reaches the mind by one seam.** The five `room_now` readers take
   the bare row through ONE function the mind owns (`mind/common.py`, since
   `mind` imports neither `brain` nor `perception`; the worker names it and its
   reason), spelled with one constant for the key; `_bare` in `brief.py` and
   `_room_row` in `mood.py` go, and `_room_row`'s docstring with them. A test
   seeds the bare `room_now` row BY CALLING perception's writer (the
   fixture-from-the-writer rule; `RoomStage.payload`, or the smallest real
   builder of that row) and asserts each of the five consumers sees it; on the
   pre-fix tree, by reverse-apply, `predict`, `rhythm` and `vitals` see None on
   the same fixture, and that red is in the test's text. [CORRECTED 2026-10-17 17:24Z: the
   red is `rhythm` alone seeing None; `predict` and `vitals` already fall through.
   The honest form is one blind faculty plus a per-reader before/after table with
   a no-room control, and the publish's discriminator is the first `rhythm`
   ledger row or non-null `observed.present` there has ever been.] The results record,
   per reader, what the faculty does differently with a room than without one
   (from its code, one line each), because that is the behaviour that has been
   missing. 3.1 of section 14 and the 4.x rows are the worker's to move if a
   row's status changes; the prose is the planning session's.

4. **The other eight rows and the uncalled function, decided one at a time.**
   [RE-SCOPED 2026-10-17 16:57Z, RULED (a) on gx10-1's step 0: FOUR of the nine have LIVE
   writers the AST census could not see, read from the `state` table's own
   `writer` column: `body_pose` (`brain.body`, `telemetry.py:365` through
   `self._set("state", KEY, row)`, every frame), bare `room_now`
   (`perception.room`, step 3's subject), `day_boundary` (`brain.scheduler`,
   the dedicated method `Store.day_boundary` at `store.py:421`, called from
   `handlers.py:66` and `api.py:1809`) and `mind.becoming` (`mind.becoming`,
   written today 08:46Z). They are recorded as census errors with the column
   and stamp beside each, nothing built. The step decides the FIVE that are
   ABSENT from the store: `mind.engagement` (already recorded as invented,
   `overview_views.py:46`, `moment.py:2506-2507`), `mind.lived` (its reader's
   docstring at `intentions.py:448` declares the wait), `mind.goals`
   (`becoming.py:761`), `mind.interests` (`becoming.py:1509`),
   `mind.robot_intent` (`soma.py:29` says the console writes it and nothing
   ever has), plus `route_effects.last_appraisal`'s caller search. The
   planning session's fault: the nine were carried from results 217's table
   without the cheapest cross-check, one SELECT on `writer`.]
   For each of `mind.engagement`, `mind.becoming`, `mind.goals`,
   `mind.interests`, `mind.lived`, `mind.robot_intent`, `body_pose`,
   `day_boundary` and `route_effects.last_appraisal`: the readers (from results
   217's census, re-read), whether a writer EVER existed (`git log -S` over the
   key, with the commit that removed it if one did), whether the reader's
   faculty is live or retired by `/health.mind.jobs` and section 14, and the
   decision: a reader removed (with the retired faculty's row saying so), a
   writer owed (named in results section 8 as owed, never built here), or a
   misspelling repaired like step 3. The decision and its reason per row is the
   deliverable; a row the worker cannot decide is recorded as undecided with
   what would decide it. Nothing is built for a row whose faculty is retired.

5. **Receipt, publish, step line.** LIGHT unless the classifier says otherwise;
   the publish is the gated restart with the span `<previous restart's tree>..`
   and its passengers from the diff; the step line reads the new child's first
   rows, the `swallowed_exception` count by site in the first minute (0 at the
   new site, beside the 21 registered jobs as the control that the wiring
   ran), and the first tick's room read on one of the three formerly blind
   consumers (a row or a count the worker names in results, with its writer).
   The window's cost line per 193 step 7.

## Measurements

- Section 1: the premise table with the tree id.
- Section 2: the new site's row on the raising fixture; the pre-fix silence by
  reverse-apply; the live reader's kind.
- Section 3: the comment before and after; what the two jobs.yaml tests assert.
- Section 4: the five consumers before and after; the one red (`rhythm`) on the
  pre-fix tree (corrected from three, 2026-10-17 17:24Z); per faculty, the one line of
  behaviour a room changes; the `absence_unexpected` hazard and its derivation.
- Section 8 names, not built: `residents.py:126`'s bare `"room_now"` literal where
  `ROOM_STATE_KEY` exists; `vitals.py:210`'s 'absent until Phase 4' docstring;
  `app.py:3156`'s bare `contextlib.suppress` on `self.integrations.attach(self.scheduler)`,
  a fourth member of 2c's family directly above the new block; `supervisor.py:325`
  citing `jobs.py:170-173` for a loop at 171-175.
- Section 5: the nine-row decision table.
- Section 6: the receipt and the publish step line.
- Section 7: which audit rows moved, or that none did and why.
- Section 8: owed, by name.

## Acceptance

- `swallowed_exception` can carry the scrobbler's wiring, proven red-then-green.
- A restart with a fresh summary in the store keeps `briefing_read`, proven on a
  writer-built fixture and read on the publish.
- No reader in the tree asks for `state.mind.room_now`; the five take perception's
  row through one seam, proven on a writer-built fixture.
- The comment in `jobs.yaml` names the fetch's cron and the probes' backoff as
  two things.
- Every one of the five absent rows has a decision or an explicit undecided with its
  discriminator, and the four with live writers carry the column that refutes
  the census.
- (superseded wording:) Every one of the nine rows has a decision or an explicit undecided with its
  discriminator.
- The results file says which audit row moved.

LANDED 2026-10-17 19:56Z (gx10-1): code 78bb1beb, ada9da1a, 9f588628; results 1110a5c2 and 9621603a;
receipt gates218d LIGHT green (9,227 passed plus 16 skipped, tree 4ec5894f); live tree
56ac9fb3 to 7a36eacf, brain and perception restarted 19:26:41Z with 210's four files as
passengers. All five pre-written expectations met (`tools.count` 14, `families` 8,
`prefix_tools` 14, `core_families` 6, 0 rows at both new swallow sites beside
`mind.jobs.registered` 21, `mind.rhythm_now.observed.present` True). Results 218's
section 8 moved no audit row and left section 4's to the planning session; rows 2.4
and 9 annotated in this commit. Two of the brief's premises were wrong and are
corrected above (one blind reader, not three; four of nine writerless rows had live
writers). The restart command raced the brain's RuntimeDirectory teardown and left
perception without its store socket for 12.5 minutes, the cause of the spurious
19:39Z greeting, now 219 step 4. Six owed items in results 218's owed list.
