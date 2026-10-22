# 256: the robot's music search returns nothing, and the zones query works

Box: **gx10-1** reads (steps 1 and 2; the store and the brain's log are on this box); **gx10-2** builds the fix (step 3) and gx10-1 publishes. Author: the planning session, 2026-10-22 22:47Z, on Ryan's report (verbatim: "For 221 and 222, the robot says that searching is not working and it gets no search results. Querying the zones is working"). This is his first ask for music, the live read 221 and 222 waited on. Serves **`docs/architecture/personality.md` section 9** (the Roon tools) and section 14's rule. Third person.

## What is known from the tree (read 2026-10-22 22:47Z; re-read in step 0)

`roon_search` (`brain/src/brain/integrations/roon.py`, `RoonAdapter.search`) browses the core's `search` hierarchy with `pop_all`, loads the first page, and looks for a CATEGORY HEADING by title from `SEARCH_CATEGORY` (`Tracks`, `Albums`, `Artists`, `Playlists`). Those four titles were written on gx10-2 WITHOUT A CORE TO READ THEM FROM, and results 221 says so ("the first live call is therefore diagnostic"): a heading the core does not offer raises `LookupError("the core's search offered no ... heading; it offered: ...")`, which `_refusal` turns into `{ok: false, reason: 'library', error: 'LookupError: ...'}` for the model, which then tells Ryan the search is not working. Every tool call writes one `tool_call` row (`source='gateway'`, keys `tool`, `ok`, `error_class`, `reason`, `ms`, `arg_keys`; declared `TOOL_CALL_*` in `brain/row_keys.py`); the row carries the error CLASS and the reason SLUG, never the message. The zones tool calls a method that exists and needs no heading, which fits "querying the zones is working".

## Steps

0. **Re-read the premises** above in the live tree on gx10-1 and the installed `roonapi` (0.1.6 at results 221; re-read). Record what does not reproduce.

1. **The census (gx10-1).** Every `tool_call` row with `tool='roon_search'` since the pairing (results 221 names the stamp), grouped by `ok`, `error_class` and `reason`, with the query that produced it and the all-time control beside it; the same for `roon_play` and `roon_zones`. Ryan's query is his words: `arg_keys` only, never argument values, and nothing from `turns` or `model_gateway` is selected whole.

2. **The error's text, by key alone (gx10-1).** The refusal body's `error` string is the diagnostic (it names the headings the core DID offer, which are Roon's words and not his). Find where the gateway persists a tool result (follow `ToolRegistry.execute` to the writer; a one-file grep is not the census), select the `error` field by key for `roon_search` rows only, and record the distinct error strings with counts. If the string is `LookupError: the core's search offered no 'X' heading; it offered: ...`, the offered list IS the fix's input: record it verbatim. If the brain's log carries the line, count it (`brain.log` carries transcripts; counts or the one field, never raw lines). If `ok` is true with zero items, the fault is below the heading (the `_load` page shape or the `list` action); record the rows' `ms` beside the zones tool's.

3. **The fix (gx10-2, from step 2's reading).** If the headings differ: `SEARCH_CATEGORY` becomes the titles the core offered, read from results 256, and the match tolerates case and a trailing count (Roon titles headings like `Tracks` and may append a number); a fixture built from the recorded offered list reproduces the live refusal on the pre-fix code. If the fault is elsewhere, the fix follows the reading, its test driving the live shape. Either way the refusal keeps naming what the core offered. No `roonapi` call is made from gx10-2 (no core there) and no second client is opened against Ryan's live core from anywhere.

4. **The publish and the read (gx10-1).** The restart step line in the shape CLAUDE.md names; then Ryan's next ask for music is the read: the `tool_call` rows for that turn, `ok` and the hit count, beside the pre-fix census. Nobody plays music in his house to prove the tool.

## Acceptance

Results 256 with the census, the distinct error strings, the fix's reproduction on the pre-fix code; receipt by the classifier, mode as it falls, the reason line quoted in results, announced to all three sessions. The 9 row annotated.
