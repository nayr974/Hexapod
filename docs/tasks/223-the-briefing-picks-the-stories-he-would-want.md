# 223: the briefing picks the stories he would want

Box: **gx10-2** (mind code; `mind/briefing.py` is the summary's owner). Author:
the planning session, 2026-10-18 21:5xZ, on Ryan's ruling of RYAN-DECISIONS 91
(verbatim: "5 stories is a good guide, but the robot should be directed to base
the choices by things it thinks I would like or be interested in based on what
it's learned of my personality or recent conversations"). Serves
**`docs/architecture/personality.md` section 9** (the briefing: "news and weather
fetched every three hours and summarised once ... served read-only to every
turn"; serving and becoming are the same loop) and **section 7.1** (the stable
identity tier carries "the standing interests"; what the robot knows of him is
one of the three tiers of context), and section 14's rule. Third person
throughout; his word arrives only as quoted above.

## What the summary does today, read in the tree (origin 3fee7678)

`mind/briefing.py:355-395` builds the summary prompt: the headlines grouped
under headings, "Pick the `STORIES_MIN` to `STORIES_MAX` stories that matter
most ACROSS those headings, and take AT LEAST ONE from every heading that has a
headline under it" (`STORIES_MIN = 5`, `STORIES_MAX = 7`, `:242-243`), with the
persona note appended when becoming has one (`_persona`, `:547-554`; the
persona files are placeholders). Nothing about HIM is in the prompt: the model
chooses by its own idea of importance over his eighteen feeds. The call is
`call_text(digest, prompt(...))` (`:522`) through the mind's digest engine at
`SUMMARY_PRIORITY`, the same local engine his turns go to; the row written
afterwards carries `status`, `items`, `age_s`, `chars`, `why`, `gaps`
(`:500-506`), counts and never text.

## What the robot has learned of him that exists today, and what does not

The surfaces that exist, each with its writer (the worker confirms every one in
step 0 before reading it):

- `mind.people`'s record for `ryan` (`people.py:181-200`, `new_record`, written
  through the people integrator): `summary`, `facts`, `notes`, `last_exchange`,
  `warmth`, `familiarity`.
- The nightly digest (`becoming.py:250-270`'s schema): `themes`, `questions`,
  `people[].note`, `reactions`, `day_summary`, for the latest date that has
  one (the worker names where the latest digest row lives and how it is read).
- The episodic story (`_corpus_story`, `becoming.py:740-750`): `mind.episodic`'s
  `lately` line and up to six open or developing thread titles.
- Open curiosity rows (`residents.arm_curiosity`, `residents.py:466-480`):
  `topic` and `question`, counted by prefix; the model's own open questions,
  many of them about his subjects.
- The memory tool's facts about him and how he likes things done, where they
  are stored (the worker reads `brain/tools/memory.py`'s writer and the kinds
  the design names in section 9).

What does NOT exist: the `interests` integrator (one of the four of eleven with
no engine, `becoming.py:31-34`; `mind.interests` is an ABSENT state row, results
218), `lived` and `goals` likewise. The design's own word for this frame is the
interests engine, and it is not built; this brief builds the frame from what is
there and names the engine as the owed thing, never invents a row for it.

## Steps

0. **Re-read the premises against the tree and the store's census** (the store is
   on gx10-1; gx10-2 asks gx10-1 for one read, by message, of which of the
   surfaces above hold content for `ryan` today: the people record's `summary`
   length and `facts` count, the latest digest's date and its `themes` and
   `questions` counts, `mind.episodic`'s `lately` length and open thread count,
   open `curiosity.` rows by count; counts and lengths only, no text). Record
   any line that does not reproduce.

1. **One owner renders what the robot knows of him.** A function in `mind/`
   (`interest_frame`, the worker names it) that reads the surfaces above through
   their own readers (never a second spelling of a key) and returns a bounded
   block of first-person lines in the robot's voice: what he cares about, what
   has come up lately, what it has been wondering about him, how he likes things
   done; each line bounded, the block bounded (the worker names both bounds and
   the order the surfaces are taken in when the block is full), and a one-line
   honest form when nothing is known yet ("I do not know his interests yet"),
   never an invented one. Privacy: the block may carry his subjects and the
   robot's notes about him, because it is rendered into a prompt on the local
   engine, the same place his own turns go; it is never written to a row, a log
   or a results file; the row gains the block's provenance only (which surfaces
   had content, line count, chars).

2. **The prompt chooses for him.** `prompt()` takes the frame in its system
   position beside the persona and the selection sentence becomes: pick about
   five stories (`STORIES_MIN` and `STORIES_MAX` re-read as the guide he gave,
   about five, fewer when the list is thin, never padded), judged by what he
   would most want to hear given what the robot knows of him below; a heading
   with nothing he would care about is left out. **The one-per-heading floor is
   REMOVED**, because his ruling replaces coverage with his interest as the rule
   (the planning session's reading of his word; recorded in RYAN-DECISIONS 91
   for him to correct). The grouping by heading stays as context for the model.
   When a story is chosen for a reason that is not obvious from the headline,
   the paragraph says in a clause why it is for him.

3. **Tests.** The frame built from fixtures made BY CALLING THE WRITERS
   (`people.new_record` and the people integrator's update, the digest's own
   writer with a row in its schema, `arm_curiosity`), never hand dicts; the
   rendered prompt contains the frame's lines and the new selection sentence and
   not the floor sentence; the empty-store arm renders the honest one-liner and
   the prompt still asks for about five; the bounds hold on an over-full store
   (a people record with forty facts); by reverse-apply the pre-fix prompt
   carries the floor and no frame. The summary row's provenance keys declared
   where the row's keys are declared.

4. **The publish read** (gx10-1 takes the restart; the next summary fires at the
   first `17 */3` after it): the first `briefing_summarize` row after the restart
   with the frame's provenance (line count greater than 0 if gx10-1's step 0 read
   found content; the honest one-liner otherwise), stories between 3 and 7,
   `status summarised`; and gx10-1 reads the headings represented against the
   headings offered, so the record shows the floor is gone. Whether the briefing
   feels chosen for him is Ryan's to say after a morning or two, optional, and
   goes to RYAN-DECISIONS 91 when he says it.

## Acceptance

Results 223 with step 0's census (provenance gx10-1), steps 1 to 3 landed with
the reverse-apply red, the bounds named with their reasons, the publish read,
the owed `interests` engine named as the design's own home for this frame, and
the section 9 audit row moved in the same push as the code (the planning session
writes 9's prose line at the landing). One receipt (LIGHT unless the span says
FULL), announced to gx10-1 with its tree and due time. Report once at done.
Order on gx10-2: after 222, before 207; then 207, 199, results 205's open
section.

LANDED AND DONE 2026-10-19 06:09Z (gx10-2): the task at 6e261f29 (gates223 LIGHT green, 9,419 passed plus 14 skipped), results section 7 at d85ac294 and 7.2 amended at f7fbc3d5 after gx10-1's population read refuted the first catch-up mechanism (two triggers, one missing guard: the one model-dependent nightly leg has no readiness condition and no retry across its window; brief 232). Shaped and unbuilt: 7.3, each surface's provenance carrying its own state (absent, stale with its date, present) instead of a membership list. The interest frame's digest reach-back is RYAN-DECISIONS 96.
