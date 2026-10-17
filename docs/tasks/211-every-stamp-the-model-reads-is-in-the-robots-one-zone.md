# Task 211: every stamp the model reads is in the robot's one zone (gx10-2 builds; gx10-1 publishes)

Box: gx10-2 for the code (`brain/src/brain/context/recall.py` and every other
renderer the census below finds, tests). gx10-1 for the publish and the first
read after it. Results: `docs/results/211-every-stamp-the-model-reads-is-in-the-robots-one-zone.md`.
Author: the planning session, 2026-10-16. **Serves `docs/architecture/personality.md`
sections 7.1 and 7.2** (the three tiers of context are one context, and recall
that arrives on its own arrives as the same character's memory, which means on
the same clock the Now line keeps). Ryan, 2026-10-16 23:11Z, verbatim: "there's some
inconsistancy in the context log's timestamps that I think is throwing the model
off." He pasted the inner life's own reflection: the Now line read Friday 16
October 3:49 PM PDT, the recalled events beside it read around 10 PM, a briefing
row's stamp read wrong, and the pass spent its words on the discrepancy instead
of on anything it was for. (The reflection's text is the robot's and is not
quoted here; those are its facts.)

## What is known before the brief is sent (read 2026-10-16 23:11Z in the tree at origin/main)

- `brain/src/brain/context/blocks.py:165-171`: the Now line renders
  `datetime.fromtimestamp(now, ZoneInfo(tz))` as `%A, %B %-d, %Y · %-I:%M %p %Z`
  in the robot's zone, named. That is the clock the model is told to trust.
- `brain/src/brain/context/recall.py:870-874`, `_short_ts`: a recalled line's
  stamp is the stored `ts` (ISO, UTC, `Z`) with the `T` swapped for a space and
  cut to sixteen characters. No zone conversion and no zone name, under a comment
  reading "minute granularity, like `## Now`". `2026-10-16T22:38:..Z` renders as
  `2026-10-16 22:38` beside a Now line reading `3:49 PM PDT`; 22:38Z IS 3:38 PM
  PDT, which is the exact gap the reflection found. **This is the confirmed
  site.** It is the stale-comment fault in a renderer: the comment claims the
  property the line does not implement.
- `brain/src/brain/context/history.py:768-791` (`line_stamp`, `line_day`,
  `day_label`) take a `tzinfo` and fall back to UTC on `None`; task 110 B.5 made
  `assembly.py:887` pass the robot's zone, so the history region is believed
  right and is CHECKED here, not assumed (step 1).
- `brain/src/brain/context/self_block.py:429` renders `%H:%M` in
  `ZoneInfo(ctx.tz)`; `mind_loop/brief.py:231,429` render through `local_dt(inp.now,
  inp.tz)`; `prelude.py:222` renders a service day. Each is a row in the census.
- `inner_life.py:468-470` carries `scene_ts` and `briefing_at` as raw ISO strings;
  at `:365-384` they ARM triggers by comparison and are not rendered. Whether any
  inner-life prompt text carries a raw stamp is a census question, not a guess:
  the briefing block's renderer (`history.py:2238`, `at=record.get("at")`) is one
  candidate for the "briefing with an incorrect timestamp" the reflection named.
  CORRECTED 2026-10-16 23:28Z (gx10-2's census): `history.py:2238` is `adopt_summary`, the
  summary's ADOPT site and not a renderer; the planning session labelled a line
  from its field name. The briefing's renderer is found by the census, not named
  here. And a second zoneless stamp is already found: `views.py`'s ROOM.md banner
  renders a UTC isoformat and is model-visible by its own docstring; it is a row
  in step 1's table and goes through the one renderer.
- **THE SAME DEFECT ONE LAYER UP, ON A DATE (gx10-1, measured 2026-10-16 23:28Z, in the
  tree):** `store/boundary.py:_local_now` is `.astimezone()` with no argument,
  the BOX's zone, and gx10-1's box is `Etc/UTC` (read from `timedatectl`, not
  assumed) while gx10-2's is `America/Vancouver`. `service_day` applies the
  04:00 boundary in the box's zone and `context/prelude.py:222` renders it as
  `Today is <weekday, month day, year>` beside a `## Now` line in the robot's
  zone. Driven hour by hour through the real function: from 04:00Z (21:00 PDT) to
  11:00Z (04:00 PDT) the prelude's day is one ahead of the Now line's, seven
  hours every night. Latent on gx10-2 by coincidence (its box zone is the
  robot's), so a fix validated there alone shows nothing.

STEP 2c LANDED aa445f40 at 2026-10-17T14:34Z (gx10-2; results 211 section 8; the
second receipt green after gates211c went red on a count in a test's name); NOT
PUBLISHED until gx10-1's next gated restart. Steps 2 and 2b are LIVE (01:44Z and
07:22Z restarts).

## Steps

1. **Census, before any edit.** Every site in `brain/src/brain/` that puts a
   wall-clock stamp into text a model reads (the context blocks, recall, the
   history region, the self block, the prelude, the briefing block, the mind
   loop's brief, the inner life's prompt, the social layer's prompt, the memory
   tool's output in `tools/memory.py`). The population is found by walking the
   call graph out of each prompt assembler, never by one grep for `strftime`
   (the alias rule: a stamp can arrive as a string already formatted by its
   writer). Each row: file:line, what it renders, which zone it renders in and
   where that zone comes from, and whether it names the zone. The row for
   `recall.py:_short_ts` is the defect; any other UTC or zoneless row is a
   defect too. The table is results section 1, written before the fix.
2. **One renderer.** Every row in the table renders through one helper that
   takes the robot's zone as a `tzinfo` (the same zone the Now block resolves,
   `ZoneInfo(DEFAULT_TZ)` through the assembler, not a second constant), and the
   helper's output names the zone or uses the Now line's own convention, so a
   reader of one line cannot mistake its clock. The helper is one function both
   modules import, never a format string retyped per site. The recall line keeps
   its shape (`<stamp> · <label> · <snippet>`) and its token cost is read before
   and after on the existing fixtures: a stamp that grows pushes a line out of
   `BLOCK_TOKENS`, and that is a cost to record, not to hide.
3. **The test reproduces the defect on the pre-fix code.** A hit with a known
   UTC `ts` (one whose local hour differs from its UTC hour) rendered under the
   robot's zone asserts the LOCAL hour; run on the pre-fix `_short_ts` it is red
   with the UTC hour in the message, and that red is in the results beside the
   green. A second arm asserts the recall stamp and the Now line for the same
   instant agree to the minute (the comment's claim, made true and pinned). A
   third, AST-shaped, asserts no renderer under `brain/src/brain/context/` and
   `brain/src/brain/mind_loop/` formats a `ts` string without the helper (the
   `.replace("T", " ")`, slice-to-16 and tz-less `fromtimestamp(...).strftime`
   shapes), driven red by a planted site first. The fixture is built with a
   stamp whose UTC and local DAYS differ too (an evening PDT stamp lands on the
   next UTC date), because that is where a wrong renderer and a right one part.
4. **Privacy.** A recalled hit carries Ryan's words. Tests use fixture text; no
   live hit, snippet or label is printed into a transcript, a log or the results.
   The census reports sites and zones, never rendered lines from the live store.
5. **Receipt and publish.** Brain code only, so LIGHT unless the census reaches
   perception. gx10-2 announces the receipt per run to gx10-1 directly. gx10-1
   publishes in its next gated restart (210's publish is first in its queue;
   this rides the same restart if it has landed by then, named as a passenger
   from the span's diff, never from this sentence). The step line reads, from the
   new child's first recall render, the zone it rendered in: the proof is a row
   or a count the worker names, never a line of recalled text.
6. **The architecture of record.** The planning session adds the sentence to
   7.1; the worker moves no audit row unless the census changes what 7.2 says
   runs, and says so in the results either way.

2b. **The day, not only the stamp (ruled 2026-10-16 23:28Z). LANDED 9841387c at
    2026-10-17T03:38:43Z (gx10-2; results 211 section 7b; LIGHT receipt green);
    NOT PUBLISHED until gx10-1's 05:04Z read of the pre-fix surfaces is in the
    record.** `_local_now` and
   `service_day` take the robot's zone as a `tzinfo` from the owner, the way
   `assembly.py:929` passes `ZoneInfo(self.tz)`, never the ambient default (110
   B.5's rule applied to a function that predates it). The test's fixture is an
   aware UTC instant inside the window (2026-10-17T05:00:00Z, say) with the
   robot's zone passed, asserting the robot-zone day: RED on the pre-fix code on
   a UTC box, and green by coincidence on a Vancouver box, which the results
   state. An AST pin asserts no bare `.astimezone()` remains under
   `brain/src/brain/store/` and `brain/src/brain/context/`. THE BOUNDARY MOVES
   WITH IT AND NO OLD ROW IS REKEYED: `service_day` is the key the store's
   day-scoped rows are written under (`store.py:438`, `boundary.py:62`, the
   prelude's day; five call sites today). The worker names every WRITER and
   READER of a day key from the source, gx10-1 counts the rows under the old
   boundary per writer on the store (counts by key prefix, never a listing),
   and the results record them as a known artefact that Ryan's memory reset at
   the end of development removes (his word, 2026-09-23: stray rows are listed,
   not deleted). The one-night cost is recorded too: on the landing night a
   'today' reader sees two keys for one evening, once. A repair that rekeys is
   NOT ruled; if a reader cannot tolerate the split night, the worker says
   which and stops. gx10-1 reads the exposure tonight before any of this lands:
   at about 05:00Z the rendered `Today is` date beside the `## Now` line's
   date, as two dates and the instant, never recalled text; beside them the last
   three `boundary_0400` fire stamps from the store's own rows.
   ADDED 2026-10-16 23:32Z: the scheduler is NOT on this path and is not changed: `jobs.yaml:29`
   carries `timezone: America/Vancouver` as a field and `scheduler.py:119`
   constructs `ZoneInfo(jobs.timezone)`, so every cron line runs in the robot's
   zone whatever the box's (observed: `boundary_0400` at 11:00:03Z). The prose
   at `jobs.yaml:18-20` ('the timezone is the box's own') is false about the
   premise the field overrides and is corrected in 2b's commit. The census shape
   from gx10-2's source read: `day_boundary()`'s three production callers all
   name a session id, so `default_session_id` (the day key as a session id) is
   a fallback; the prelude reads `state.day_boundary` first and falls back to
   `service_day(now)`; and the boundary job fires at 04:00 Vancouver, an instant
   where both zones' dates agree, so the stored row is right by coincidence.
   The exposure is therefore the fallback path and first boot, which is what
   gx10-1's 05:00Z read measures; the function is fixed either way.
   CORRECTED 2026-10-17 01:03Z (gx10-1, measured): two of the three `day_boundary`
   callers deliberately pass NO session id (`scheduler/handlers.py:46-52`,
   `console/api.py:1799`; only `app.py:2031` names one), so THE DAY KEY IS THE
   SESSION ID NIGHTLY BY DESIGN (`store.py:439`; stored ids read as ISO dates,
   len 10); it is right today only because the job fires at 11:00Z where both
   zones agree. And the 05:00Z read could not catch the defect: `/health`'s
   `prelude.service_day` is a boot constant (`app.py:5358`, one caller at
   `:2208`) and `prelude_for_store` takes the stored `state.day_boundary` day
   when the row exists; the read is RELABELLED (five surfaces, an AGREE
   expected pre-fix, kept as a check that the boundary job wrote the right
   day). READ 2026-10-17 05:06Z (gx10-1, fired 2026-10-17T05:00:00.120602+00:00, pre-fix
   tree ea666053): AGREE on 2026-10-16 across the published prelude, the live
   Now line and the stored boundary row, and `service_day` RECOMPUTED LIVE read
   2026-10-17 while the robot lived 22:00 PDT on the 16th: the band in one live
   instant, corroborating the drive below (results 211 section 7c). THE
   EVIDENCE FOR 2b IS DETERMINISTIC: `service_day` driven at every
   hour of 2026-10-17 returns a date one day ahead of the robot's in 7 of 24
   hours (04:00Z to 10:00Z), and `service_day(utc)` equals
   `service_day(utc.astimezone(Vancouver))` in 24 of 24, so `_local_now`
   DISCARDS the zone it is handed; acceptance is that drive reading 0 of 24
   ahead and the zone honoured. 2b's scope, smaller: `_local_now`,
   `service_day`, `next_boundary` and `boundary_at` (the last two exported and
   imported nowhere, fixed with the line they share), the `Today is` line,
   direct callers outside the 11:00Z instant, and the two CIRCULAR comments
   corrected: `jobs.yaml:18` cites `boundary.py` for 'the box's own' while
   `:29` declares the zone, and `boundary.py:9-11` cites `jobs.yaml:197-202`,
   lines that do not exist in a 69-line file. The memory-file half is latent
   on this box (`~/.local/share/hexapod/memory` absent, `prelude.files: []`,
   no writer under brain/) and is recorded, not built. The day-key count
   becomes: session ids and day rows whose ISO date disagrees with the
   robot-zone date of their own `ts`, counted by gx10-1, expected near zero.
   CORRECTED 2026-10-17 01:07Z, twice. The count's predicate applies `BOUNDARY_HOUR`
   (04:00) in the robot's zone, never the calendar date: every row between
   00:00 and 04:00 PDT belongs to the previous service day by design (about 7
   to 9 percent of each table), so the first wording would have flagged
   innocent rows (gx10-1's measurement). And 'the two circular comments' are
   THREE false clauses, with a fourth candidate TRUE and left alone (gx10-2,
   verified in the tree against gx10-1's objection): (a) `jobs.yaml:18` 'the
   box's own' is false about a MECHANISM, not a value: `jobs.py:35` imports
   `DEFAULT_TZ` from `context/blocks.py:50`, so deleting `:29` leaves the zone
   the robot's and no path reads the box's zone for the scheduler; (b)
   `jobs.yaml:19`'s citation of boundary.py is the loop; (c) `jobs.yaml:20`
   'the brain's config may override it; nothing in this slice does' is TRUE
   (`load_jobs(path, timezone=...)`, `jobs.py:161,177`, one caller defaulting
   None) and is NOT corrected; (d) `boundary.py:9-11`'s citation of lines a
   69-line file lacks AND `:13-14`'s purpose, which names a scheduler caller
   of `next_boundary`/`boundary_at` that was never written. The AST pin's
   population is exactly `boundary.py:29` and `:48`, both 2b's subjects, so it
   reads zero after the fix with no allowlist.
   CORRECTED 2026-10-17 01:09Z (gx10-2, its own sentence; gx10-1 found the two): the
   population over the whole tree is FOUR bare `.astimezone()` calls:
   `boundary.py:29`, `:48`, `scheduler/nightly.py:384` (`run_window`) and
   `:490` (`health`). The two-line figure was a sweep of two directories
   stated as a property of the tree. The nightly's two are the same defect
   (both feed a DATE) and LATENT: each is the `else` of 'no scheduler
   attached', and the live `/health.nightly.target_date` comes from the
   scheduler path. They matter because `app.py:3156-3158` attaches the nightly
   under `contextlib.suppress(Exception)`, so a failed attach silently puts
   the nightly's date on the box's clock for that boot. gx10-2's decision
   under this brief: the pin sweeps ALL of brain/src with the two nightly
   sites a named, dated exception asserted EQUAL; 2b fixes `:29` and `:48`
   through `_local_now` and does not widen.
2c. **The nightly's two, their own item after 2b (gx10-2).** The suppressed
   attach made loud (a WARNING and a counted row, since the bare clock is
   reachable only through it) AND `nightly.py:384,490` taking the robot's zone
   so the fallback computes the right day even when the attach fails; the
   exception list in the pin shrinks to empty in the same commit, and a test
   drives the attach failure to the loud path. A loud failure that still
   computes the wrong day is half a repair, so both halves land together.

## Done means

The census table; the one helper with every site through it; the three test arms
with their red-first evidence; the token-cost read; a LIGHT receipt green on the
tree pushed; results written; gx10-1's publish step line naming the zone the
first recall rendered in. Not done: a fix at `_short_ts` alone with the other
rows unread (the guard-on-one-path rule), or a stamp rendered in the right zone
without the zone being readable from the line.
