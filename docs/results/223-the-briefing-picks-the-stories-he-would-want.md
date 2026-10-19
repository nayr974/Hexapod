# 223: the briefing picks the stories he would want

Box: gx10-2. Brief: `docs/tasks/223-the-briefing-picks-the-stories-he-would-want.md`.
Serves `docs/architecture/personality.md` section 9 (the briefing) and section
7.1 (the stable identity tier). Audit row moved: 9.

Ryan, RYAN-DECISIONS 91, verbatim: "5 stories is a good guide, but the robot
should be directed to base the choices by things it thinks I would like or be
interested in based on what it's learned of my personality or recent
conversations."

## 1. Step 0: the premises against the tree

Read 2026-10-19T03:3xZ on origin f77061bc. Every reader named below was opened
in this hour.

| surface | reader used | where |
|---|---|---|
| the people record | `people.load(store)` → `["people"]["ryan"]` | `people.py:204-208`, `PRIMARY = "ryan"` at `:80` |
| the nightly digest | `digest.Digest.of(store, None, target_date)` | `digest.py`, `BECOMING_STATE = "mind.becoming"` at `:55` |
| the episodic story | `read_state(store, "mind.episodic")`, threads filtered `open`/`developing` | the shape `becoming.py:740-750`'s `_corpus_story` reads |
| open curiosity arms | `residents.live_arms(store, prefix, now)` | `residents.py:402`, `CURIOSITY_PREFIX` at `:313` |

**Each is the surface's OWN reader, never a second spelling of a key.** Four
seams in one function is four chances to invent a shape, and the fixture rule
cuts both ways: a reader that re-spelled one of these would agree with a
hand-written test and with nothing the writers produce.

**THE OWED ENGINE IS REAL AND IS NOT INVENTED HERE.** `mind.interests` has no
writer — the interests integrator is one of the four of eleven with no engine
(`becoming.py:31-34`; the absent row is results 218's). `becoming.py:1507-1509`
already reads it defensively (`_strong_interest_words` returns an empty set
when the row is absent), which is the shape 223 copies: the frame is built
from what exists and **writes no `mind.interests` row**, pinned by
`test_THE_OWED_INTERESTS_ENGINE_IS_NAMED_AND_NOT_INVENTED`. The design's own
home for this block is that engine; this brief is the frame, not the engine.

**Step 0's store census is gx10-1's and arrived after the landing; it is section 7.** The store
is on its box; the request went at 03:2xZ for counts and lengths only (the
people record's `summary` length and `facts` count, the latest digest's date
and its `themes`/`questions` counts, `mind.episodic`'s `lately` length and
open-thread count, and the open curiosity rows **counted by prefix, never
listed**, because those keys embed his subjects). The census decides only
which branch is live on day one — a store with nothing in it renders the
honest one-liner, and that path is tested either way — so the build did not
wait on it. **The figures arrived at 04:5xZ and are section 7**, with one row of
them censused twice because the first pass read the wrong table.

## 2. Step 1: one owner renders what the robot knows of him

`mind/briefing.py`'s `interest_frame(store, *, now, target_date)` returns
`(lines, provenance)`.

**THE TWO HALVES ARE SEPARATED ON PURPOSE.** The LINES carry his subjects and
the robot's notes about him, and go only into the prompt, which is rendered on
the local engine his own turns already go to. The PROVENANCE is counts and
surface names — never text — and is the only half that reaches a row, a log or
this file. Asserted, not intended:
`test_THE_ROW_CARRIES_PROVENANCE_AND_NEVER_THE_FRAMES_TEXT` seeds a sentence
into the record, proves the fixture by finding it in the lines, and then
requires it absent from `json.dumps(provenance)`; the end-to-end arm does the
same against the written `state` row.

### 2.1 The bounds, and why they are these

* `FRAME_LINE_CHARS = 160` — one line is a phrase. A fact or a thread title
  longer than that is a paragraph that has wandered into a list.
* `FRAME_MAX_LINES = 14` — the block must not come to outweigh the headlines
  it selects FROM. The summary's list is eighteen feeds deep; a frame longer
  than it would make the model write about him instead of about the day.

### 2.2 The order, which is the priority when the block is full

Most durable first: **people record → digest → episodic → curiosity arms.**
The arms are LAST deliberately — they are the robot's own open questions
rather than anything he said, and they are what a thin store would otherwise
fill the block with. Pinned by
`test_THE_ORDER_IS_THE_PRIORITY_WHEN_THE_BLOCK_IS_FULL`, which over-fills the
record and requires the arm's line absent.

### 2.3 A defect in my own provenance, found by the ordering arm

The first cut recorded a surface in `provenance["surfaces"]` as soon as that
surface produced any line, **before** the block's bound was applied. A surface
whose every line was then dropped for want of room still appeared in the row:
provenance claiming content reached the prompt when none of it had, and a
reader of the row would have seen four surfaces behind a block carrying two.
Found by the ordering arm going red, not by reading the line. `take()` now
counts what it actually appended and records the surface only if that is
non-zero.

## 3. Step 2: the prompt chooses for him, and the floor is gone

The selection sentence was "Pick the 5 to 7 stories that matter most ACROSS
those headings, and take AT LEAST ONE from every heading that has a headline
under it, even when its day is quiet". It is now "Pick about 5 stories from
across those headings — fewer when the list is thin — judged by what HE would
most want to hear, given what you have learned of him below. A heading with
nothing he would care about is left out; there is no obligation to cover every
heading."

**COVERAGE AND HIS INTEREST CANNOT BOTH BE THE RULE.** A floor that guarantees
every heading a story is a floor that spends his five on headings he does not
care about, which is the opposite of what he asked for. The grouping by
heading stays as context for the model; only the obligation goes. The range
phrasing went with it: "5 to 7" reads as a quota to fill, and his word was
"about five". `STORIES_MIN` is now the guide the sentence quotes and
`STORIES_MAX` remains the ceiling the anti-padding clause refuses to reach
for.

The frame goes in the **system** position beside the persona, not the user
turn: it is standing knowledge about the listener, and a model handed it in
the user turn reads it as something to summarise. Pinned both ways — the
frame's text present in `system` and absent from `user`.

`prompt()` is unchanged for any caller that passes no frame
(`test_THE_FRAME_IS_ABSENT_FROM_THE_PROMPT_WHEN_NOT_PASSED`), and the one read
of his surfaces happens at `nightly`'s call site beside the row that records
its provenance — a second read inside `_summarise` would be a second chance
for the prompt and the row to disagree about what the model saw.

## 4. Step 3: the tests

`tests/rules/test_briefing_interest_frame.py`, 14 arms. **Every fixture is
built by calling the writer** — `people.new_record` and `people.add_fact`,
`Digest.to_state`, `residents.arm_curiosity` — never a dict shaped like a row.

Two existing arms were FLIPPED rather than deleted, each with its docstring
rewritten to say what changed and why: `test_THE_PROMPT_NAMES_THE_KINDS_...`
pinned "AT LEAST ONE from every heading" since 216 and now pins its ABSENCE,
and `test_the_prompt_asks_for_five_to_seven_stories_...` now pins "about 5".
A re-added floor reds the first; a restored range reds the second.

The fail-open path is driven, not assumed: `test_A_BROKEN_SURFACE_COSTS_THE_
BRIEFING_NOTHING` makes `people.load` raise and requires the honest one-liner,
because a handler is only worth having if it is seen to catch something.

## 5. Reverse-apply

`bench/223/reverse_apply.py`, the TENTH hand copy. Against `origin/main`:

```
CONTROL  the briefing arms 223 does not touch   16 passed
PROBE    pre-223 carries the floor              True
         pre-223 asks what HE would want        False
         pre-223 `prompt` accepts a `frame`     False
sanity   grep -c interest_frame                 post 3 -> pre 0
the frame's own arms      REPRODUCED   13 failed, 1 passed
the two arms 223 FLIPPED  REPRODUCED   2 failed
the controls on the PRE tree          still green  69 passed
restored bytes-equal True  diff-identical-to-before True
```

3 checks, 3 reproduced, 0 scoring failures. The probe reads the two claims
straight off the pre-223 prompt string rather than inferring them from a red
suite. The one arm that passes on the pre tree is
`test_THE_FRAME_IS_ABSENT_FROM_THE_PROMPT_WHEN_NOT_PASSED`, which is correct:
it asserts the unchanged path, and the unchanged path is what the pre tree is.

## 6. What is owed, and to whom

* **gx10-1's step 0 census** (section 1), counts and lengths only.
* **The publish read is gx10-1's** (step 4): the first `briefing_summarize`
  row after the restart with the frame's provenance — line count above 0 if
  its census found content, the honest one-liner otherwise — stories between
  3 and 7, `status summarised`, and the headings represented against the
  headings offered so the record shows the floor is gone.
* **The `interests` engine** stays owed and named; 223 built the frame, not
  the engine.
* Whether the briefing feels chosen for him is Ryan's to say after a morning
  or two, and goes to RYAN-DECISIONS 91 when he says it.

## 7. Step 0's census, arriving after the landing (gx10-1's read)

Received 2026-10-19 04:5xZ, after 223 landed at `6e261f29`. Counts and
lengths only; the `curiosity.*` keys were counted by prefix and never listed.
Recorded here because the census decides which branch is live on his store,
and the answer changes one sentence of section 2's account.

| surface | reading | reaches the block? |
|---|---|---|
| people record | `summary` 100 chars, `facts` 42, `notes` 0 | yes, and it alone offers 43 candidate lines |
| nightly digest (`mind.becoming`) | row EXISTS, `date` **2026-10-16**, `digest` sub-object present, `themes` 4 · `events` 6 · `people` 1 · `reactions` 4 · `questions` 3 · `intentions` 4 · `day_summary` 887 chars | **no** — see 7.2 |
| episodic | `lately` 140 chars, `threads` 7 (upper bound; only `open`/`developing` are taken), row `updated_at` 2026-10-17T08:46:45.263Z | yes |
| curiosity | 312 rows by prefix: model-authored 99, who-is 83, preoccupation 37, loom 36, view 30, reverie 27 | reached only through `live_arms`, and cut first when the block is full |

**So the honest one-liner path is NOT this store's path.** `FRAME_EMPTY_LINE`
is reachable and tested, and tonight the people record alone overflows the
14-line block. That makes **the ordering arm the one doing production work**:
`test_THE_ORDER_IS_THE_PRIORITY_WHEN_THE_BLOCK_IS_FULL` is not a synthetic
over-full fixture, it is tonight.

### 7.1 The first census read the wrong row, and the wrong row looked like a refutation

gx10-1's first pass censused **`mind.daily_digest`** (fields `date, line,
quiet, rows`) and reported that four of the five digest fields step 0 names
do not exist. They exist. `Digest.of` reads `BECOMING_STATE = "mind.becoming"`
(`digest.py:55,242`) and `from_payload` unwraps the nested `digest`
sub-object; `themes`, `people`, `questions`, `reactions` and `day_summary`
are all `Digest` dataclass fields. `mind.daily_digest` is a different row that
this path never reads.

This is the **census-over-the-wrong-table** shape CLAUDE.md records against
the eleven `TierUnavailable` rows: a clean absence from the wrong row reads
exactly like a refutation, and it would have entered this file as "the digest
surface is inert". Withdrawn by its author on the re-read.

Kept from that pass as findings in their own right, neither about 223:
`mind.daily_digest` carries only those four fields; and **`mind.briefing`'s
`sources` and `items` are ints, not lists**, so `json_array_length` returns 0
on both and reads identically to an empty briefing — a live trap for the next
reader who counts them.

### 7.2 The digest is rejected tonight, and TWO things are true at once

The row's `date` is 2026-10-16 against the robot's local today 2026-10-18, so
`digest.py:243` falls through to an empty `Digest` and the surface contributes
nothing. **The guard is working and there is a defect behind it**, and the
record says both rather than letting the first explain away the second.

The defect is gx10-1's to carry and is named here because it decides what my
block shows: the `nightly:becoming@2026-10-17` leg has status `'error'`.
Twenty of the twenty-one `nightly:*` legs for 10-17 succeeded; `becoming`
alone failed, inside the 7-second span 21:19:32→21:19:37 on 10-18, which is
the brain's own boot — the whole nightly ran as a catch-up at boot, not at its
scheduled 08:45Z. The gateway row in that second reads `tier a is not
answering: ConnectError`, `total_ms` **1.899**, against an engine container
started 21:14:57 and still loading weights. `becoming` is the one leg that
needs a model call, so it was the only leg that *could* fail, and it failed in
under 2 ms with no retry.

**It is a dated one-shot with status `'error'`, so it will never fire again.**
The becoming digest for 2026-10-17 is lost, not deferred. That is the
`last_status success is not can-run` family with its polarity reversed:
twenty greens masking one error, and the error unrecoverable rather than
pending.

**AMENDED 04:5xZ, and the amendment matters because the obvious fix closes
only half of it.** The boot catch-up above is the trigger of ONE of the two
errors, not the mechanism. gx10-1's population read: 785 `nightly:*` rows,
**every one a dated one-shot**, 21 legs over 39 nights, `last_status` 782
success / 1 timeout / 2 error — and **`becoming` owns both errors while the
other twenty legs have never errored once**. The single model-dependent leg
carries the entire error history of the nightly.

The two errors have *different* triggers:

| row | fired at | context |
|---|---|---|
| `nightly:becoming@2026-10-17` | 2026-10-18T21:19:33.868Z, dur 0.546 s | boot catch-up, 4.6 min into the engine's weight load |
| `nightly:becoming@2026-09-28` | 2026-09-29T08:45:00.404Z, dur 0.369 s | **the scheduled grid, not a boot**; Tier A failing anyway (32 `model_gateway` rows 08:44–08:47Z, 4 carrying an error field) |

So it is not "the catch-up runs too early". It is that **the one leg needing a
model has no readiness condition and no retry**, and it dies in under 0.6 s to
whatever is wrong with the engine at the instant it fires — early boot, or an
ordinary bad minute at the scheduled hour. Two triggers, one missing guard.
A repair aimed at the catch-up ordering would have left 2026-09-28's case
exactly where it is, which is why the record carries the population and not
just the instance I happened to meet.

`nightly:people@2026-09-12` is a third and different mode, kept separate so
nobody folds it in: **timeout**, 904.6 s against a 900 s cap — too slow, not
too early, and the one of the three where a retry is arguably wrong.

### 7.3 A gap of my own, of the family 224 fixed

**The provenance cannot tell "there was no digest" from "there was one and it
was two days old".** Both leave `digest` absent from `surfaces`, so a reader
of the row sees one blank for two causes — which is exactly the fault 224
closed in `build_target` by writing `who` unconditionally rather than
`if who is not None`, and exactly the fault CLAUDE.md records against the
gaze policy's conditional `who` key. I wrote the correct form on one task and
the collapsing form on the other in the same window.

Tonight it is load-bearing rather than theoretical: the digest is absent for a
reason (a stale row behind a failed leg) that the row cannot express, so the
morning's record will say the briefing had no digest when the truth is that it
had one and refused it.

Not fixed here: 223 is landed and receipted, and this is a field addition
rather than a correction to what was certified. Named as the follow-up it is,
with the shape already decided — the provenance carries the surface's own
state (`absent` / `stale` with the row's date / `present`), not a membership
list that collapses them.

**The design question behind it is Ryan's, not mine, and is not assumed here.**
A two-day-old digest full of content sits one guard away from the block.
`Digest.of`'s date comparison is right for *integration* (s4.4's re-run guard:
do not integrate an old digest as today's) and is not obviously right for
*interest*, where "what he has been talking about lately" survives being two
days old. Whether the frame should reach back, and how far before "lately"
becomes false, goes to him rather than into a constant I choose.
