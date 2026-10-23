# 258: the inner life takes its time: memory search and web search to flesh out its curiosities

Box: **gx10-2** (`brain/src/brain/mind_loop/inner_life.py`, its prompt frame; `brain/tools/memory.py` after 254); **gx10-1** publishes and reads. Author: the planning session, 2026-10-23 01:40Z, on Ryan's ask (verbatim: "once we add the memory search tool, we should also nudge the model to use memory search / web search during it's inner life when fast response time is less critical, it can take the time to flesh out and refine its curiosities or thoughts with detail"). Serves **`docs/architecture/personality.md` section 4.2** (research on its own) and **section 4.1** (mulling), and section 14's rule. Third person. Order on gx10-2: after 254 and 257 (254 provides `recall_memory`).

## What exists (read in the tree 2026-10-23 01:40Z; re-read in step 0)

The inner-life pass (`inner_life.py`) already offers EVERY tool (decision 70) and its frame already says "USE YOUR TOOLS before you conclude anything: search your memory, look if it is about what you are seeing, and search or fetch the web". So the nudge exists in words; what bounds it is the budget and what is missing is the write-back. `MAX_TOOL_CALLS = 4` is a ceiling the frame states, chosen as half the engine's `max_tool_iterations` (8) "short of a research session on an engine that serves his voice"; `PASS_TIMEOUT_S = 120.0`. The research measurement (the 4.2 audit row, results 189 Part II, 2026-10-16): 74 passes, tool calls in 23 of them (31.1%), `RESOLVE` 0 of 74 and `REMEMBER` 0 of 74, so an answer with a source has never been kept and a curiosity has never been refined by the pass; the effects it writes are NOTE, FEEL, REFLECT, WONDER, two IDEAs. `curiosity.<slug>` rows are written by `note_curiosity` and read by `residents.py`; `RESOLVE <curiosity> | <source>` is the only grammar that touches one, and it closes it rather than adding to it. Today 'search your memory' means the automatic recall block; after 254 there is a `recall_memory` tool.

## Design

Ryan's point is the TIME: the inner life is the one place latency does not matter, so it should get the budget the voice turn cannot have, and use it to add detail to what it is curious about rather than only to open or close questions. Two changes, both small, plus the measurement that says whether the model takes them.

## Steps

0. **Re-read the premises** (the frame's wording and `MAX_TOOL_CALLS`; whether `RESOLVE` or `REMEMBER` has been written since 2026-10-16, by the pass's own ledger rows, with the query; what an inner-life pass costs the engine beside a voice turn today, from `tool_loop` rows' durations; whether a pass can overlap his turn and what the gate does then, since a longer pass must still yield to his voice). Record what does not reproduce.

1. **The budget follows the clock, not the voice turn.** When nobody is in conversation (the pass's own trigger state and the room), the pass gets a research budget: `MAX_TOOL_CALLS_RESEARCH` (the planning session proposes 10, with the figure set from step 0's cost read) and `PASS_TIMEOUT_RESEARCH_S` (proposed 300 s), both env knobs in the allowlist form, both read into the frame's text so the model is told the real ceiling; the voice-adjacent figures (4, 120 s) stay for a pass that runs while a conversation is live or a turn is pending. A pass yields to his voice as it does today (step 0 says how), and a yielded pass writes what it has.

2. **A new effect line: `DETAIL <curiosity> | <text> | <source>`**, which ADDS to an open `curiosity.<slug>` row (a `details` list of `{text, source, ts}`, bounded, newest kept) rather than closing it; a `DETAIL` without a source is discarded like a sourceless `RESOLVE`, and `recall_memory` counts as a source (`memory`). The frame's research paragraph is reworded to Ryan's intent: when nobody is waiting, take the time: search memory (`recall_memory`) for what is already known about a curiosity, search and fetch the web for what is not, and write what was found as DETAIL lines, with RESOLVE kept for a question answered outright. The residents' rendering of a curiosity (where the mind reads it back, `residents.py`) carries its details so the next pass and the next conversation see them.

3. **Tests**: the budget selected by conversation state, both arms, the frame carrying the live figure; `DETAIL` parsed, sourceless discarded, appended to the row by calling the writer, bounded; a fixture pass built from the real frame with a stubbed gateway returning `DETAIL` lines; the voice-yield path driven with a turn arriving mid-pass.

4. **The read (gx10-1, after the publish; a week):** per pass, tool calls (memory against web), `DETAIL` and `RESOLVE` counts, pass duration, against the 189 baseline (31.1% of passes with calls, 0 RESOLVE), and the engine cost beside his turns' latency in the same windows, so the budget's figure can be set from the measurement. Nothing in a pass reaches speech except through IDEA, as today.

## Acceptance

Results 258; receipt by the classifier, mode as it falls, the reason line quoted in results, announced to all three sessions. The 4.1 and 4.2 rows annotated; the planning session's prose at the landing.
