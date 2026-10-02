# Task 132: B2, the structured gist (parser and bench on gx10-2; prompt landing by gx10-1)

**Box:** gx10-2 builds and benches; gx10-1 lands. **Written:**
2026-10-02T05:39Z by the planning session. **Results:**
`docs/results/132-structured-gist.md`; raw under `bench/132/`. **Package:**
plan B2; RYAN-DECISIONS 26.9 ("yes, with the wipe covering it"). Start after
task 131's push, or interleave if 131 is blocked.

## Build (gx10-2; no unit there imports perception/)

- `perception/src/perception/gist.py`: `GIST_SYSTEM` (`:363`) gains the two
  lines `activity: <enum>` and `interruptible: <0-1>`; the fold (the
  `last_good` return at `:1522`) parses them into sibling keys of `text` and
  strips them from `text`; the enum is closed (idle, desk, eating, talking,
  moving, resting, unknown); an unparseable answer keeps the sentence and sets
  `activity: unknown`; a change of `activity` is believed only when two
  consecutive gists agree. `GIST_MAX_TOKENS` (`:212`, 60 today, task 88's
  ceiling) is raised by the MEASURED cost of the two lines, not guessed.
  Citations re-read before use.
- The prompt text itself is held as a patch file under `bench/132/` until the
  landing (the prompt rule: repair, green, commit; apply, green, commit;
  never applied to a live tree before the whole tree is green).
- Tests: the parser on the writer's own output shapes (a sentence with and
  without the lines, the lines in either order, a cut-off answer at the
  ceiling); the two-gist confirm as a sequence; the console's Scene line
  (`_gist_line`; `blocks.py:367-429`'s `_clamp`) renders no `activity:` text;
  the renderer shown the empty store and the seeded one; the row-keys census
  gains the two keys.

## Bench (gx10-2, Tier B on :8004, the stand-in path)

40 calls each with the old and the new prompt on the same frames, INTERLEAVED
old/new (never two blocks: a control is interleaved with its arm), recording
per call `completion_tokens`, `finish_reason`, latency, and the engine's own
`_count` deltas (queue, prefill, inference; a row kept only where each is
exactly 1); a `/metrics` scrape before the first call and after the last.
The ceiling is set from the new prompt's p95 `completion_tokens` plus a stated
margin, and the `finish_reason='length'` count at that ceiling is the number
reported. The robot's engine on gx10-1 is not used for this. Tier B's API key
is forwarded by the unit, never read, echoed or placed in a command line.

## Built (2026-10-02 08:34Z record; gx10-2, on test-clock, unpushed)

`parse_structured`, the closed enum, `ActivityConfirm` (two consecutive gists),
the parse at the production call site, the two fold keys as siblings of
`text`, the enum and the number on the `gist_call` row, the GIST_* census in
BOTH row_keys modules, `GIST_MAX_TOKENS` 60 -> 81, 48 tests, results 132,
bench/132/ with the held prompt patch. Measured on Tier B, 40 interleaved
pairs, 40 of 40 rows clean by the engine's `_count` deltas, the two /metrics
scrapes differing by exactly 80: paired completion p50 +10, p95 +11, max +21,
prompt +64; parse 40 of 40 in the enum; the ceiling takes the max (60 + 21),
no invented margin; the sentence's paired length delta 0 at the median (a
first n = 1 read of a 105 -> 18 collapse was the old arm's own outlier). The
dry run had omitted `enable_thinking: False` (CLAUDE.md). OPEN until the
with-person frames (task 133's): (1) `interruptible` answered 0.0 or 1.0 on
40 of 40 empty-room frames, a bit wearing a scale; if the with-person frames
read the same, the question is re-asked as a closed three-level word (low,
medium, high) and the key renamed to say so, never thresholded at 0.5 as if
continuous; (2) the enum discriminates nothing yet (every answer `idle` on an
empty room). One run on gx10-1's 40 frames answers both briefs. Mutation 15/0/0
after a first read of one hole that was two fixture faults (an equivalent
mutant named alive; a fixture that could not discriminate replaced).

## Landing (gx10-1)

A perception change: not landed until gx10-1 has run the golden replays; the
prompt applied as its own commit after the tree is green; gated perception
restart in its own announced step; step line reads the new child's
`tick_started` and the first gist row carrying `activity` bounded by it.
Measure: `finish_reason='length'` per day before and after (task 88's
instrument); the enum's census after a day (>= 90 percent of rows
populated); the Scene line unchanged in shape. Rows carry the enum and the
number, never words beyond what the gist already writes.
