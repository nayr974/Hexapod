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

## Done means

The census table; the one helper with every site through it; the three test arms
with their red-first evidence; the token-cost read; a LIGHT receipt green on the
tree pushed; results written; gx10-1's publish step line naming the zone the
first recall rendered in. Not done: a fix at `_short_ts` alone with the other
rows unread (the guard-on-one-path rule), or a stamp rendered in the right zone
without the zone being readable from the line.
