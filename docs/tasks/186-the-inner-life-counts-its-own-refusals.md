# Task 186: the inner life counts its own refusals, and fires on a level (gx10-2, before 178)

Box: gx10-2 builds (`brain/mind_loop/inner_life.py`, its tests); gx10-1
publishes by a gated restart and re-reads the passes. Results:
`docs/results/186-the-inner-life-counts-its-own-refusals.md`. Author: the
planning session, 2026-10-15. **Serves `docs/architecture/personality.md`
section 4.1**; it moves the 4.1 and 4.2 rows' notes on gx10-1's re-read.

## Why (results 181's first live read, gx10-1, 2026-10-15 07:0xZ)

Six passes ran 06:01 to 06:06Z after the 05:59:50Z restart, then 50
consecutive ticks were refused and the counter ran away: `used` 6, 7, 8 ...
55, one per minute to 07:00:53Z, every row `capped='passes'`. At source:
`inner_life.py:654` refuses when `used >= PASSES_PER_HOUR` (6) and `:655`
WRITES a row for the refusal; `passes_this_hour` (`:450`) counts every
`mind.inner_life` row in the window (`:419-423`, no predicate on `run_id` or
`capped`), so each refusal is counted as a pass and the cap never clears
while the trigger holds. An instrument that counts itself, the fourth of
that shape on one box in a day. Two smaller things the same six rows show:
all six passes fired on `conversation_ended` inside five minutes of ONE
conversation ending, so the trigger fires on the standing LEVEL of the
`ended` flag rather than on its transition, and the hour's whole budget
went on one event; and no pass produced an `IDEA`, the half of decision 71
Ryan named last.

## Steps

1. **The cap counts passes.** `_rows_since` takes a predicate; the cap counts
   rows that carry a `run_id` (a pass that reached the model), never
   `capped` rows. Test: six passes then sixty refused ticks leave `used` at 6
   and the seventh pass runs when the window clears; reverse-apply shows the
   climb. The fail-closed branch at `:444-447` stays.
2. **A refusal is one row per episode, not one per tick.** The first refused
   tick writes the `capped` row with the count it saw; later refused ticks
   increment a counter on the task and write nothing until the cap clears
   (then one row with the episode's length). Sixty rows an hour of the same
   refusal is noise a census must subtract.
3. **Triggers fire on the transition.** `conversation_ended` arms one pass
   per flip of `ended` from false to true (the scene's flag at `scene.py:173,
   365`), remembered across ticks; the same for the activity change and the
   briefing fill (one per new `fetched_at`). The quiet-stretch trigger is
   the only level trigger and keeps its own spacing. Test: a flag held true
   across twenty ticks arms one pass; a second flip arms a second.
4. **Why no IDEA.** Read the frame the model is given against the grammar:
   whether the closed moment set is named in the prompt as something to
   produce, whether the six passes' outputs carried an `IDEA` line the parser
   dropped (the `dropped 1` on the sixth row is the first place to look; the
   drop reason, never the text), and record the finding. A fix to the frame is
   in scope if it is a wording change; a grammar change is a finding for the
   planning session.
5. **Receipt** announced per run to gx10-1 with tree and due time; gx10-1
   publishes by a gated restart (grid consulted, span from the previous
   restart's tree) and re-reads: passes by trigger over the first hour, the
   `used` series flat at or below 6, the cost on his voice turns where a pass
   overlaps one, ABSENT otherwise; the 4.1 and 4.2 notes updated.

## Constraints

Worktree rule by box scope (gx10-2's live tree is allowed for `brain/` only
if no unit there imports it; say which); `-m "not live"`; rows carry kinds and
counts, never text; the usual refusals.

## Acceptance

Results 186 with the three tests' reverse-apply, the IDEA finding, and
gx10-1's re-read. Report once at done.
