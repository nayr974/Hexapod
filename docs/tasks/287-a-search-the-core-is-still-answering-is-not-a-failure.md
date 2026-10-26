# 287: a search that the core is still answering is not a failure, and the robot can read the library without playing it

**Serves `docs/architecture/personality.md` section 9 (the hands: the Roon tools).** Box: **gx10-2** (code; gx10-1 publishes at its next gated restart and appends the publish line). Results: `docs/results/287-a-search-the-core-is-still-answering-is-not-a-failure.md`. Receipt by the classifier, mode as it falls, the reason line quoted in results. Author: the planning session, 2026-10-26 02:16Z, from results 286's 1.8 and 3.8 parts (gx10-1). Order on gx10-2: after 285, before 284. Third person.

## Why

286 fixed the field and the search returns his library (results 286's 3.6 part: album ok/5, track ok/5). Two things it measured remain:

1. **The poll.** `roonapi` 0.1.6's `_request` polls 50 x 0.05 s = 2.5 s and returns `None` (`roonapi/roonapi.py:968-1001`, package blob `d2a280c0`; not configurable from the call site). A real search costs the core work where a search for nothing cost none: 286 measured a first `input` browse at 2,509 ms (abandoned), 1,459 ms, and 352 ms once warm; the validation's artist search answered `no_results` at 2,628 ms then ok at 1,711 ms, and 3 of 25 all-time rows are `timeout` at ~5,030 ms. So a `None` is an abandoned answer, not an empty page, and today it turns into `timeout` or a wrong `no_results` for Ryan. The ceiling is the planning session's choice: **one retry on `None`, the same browse re-issued once** (the probe's own recovery in 286's 1.8 part; the second attempt finds the search warm), total ceiling 5 s per browse, no new sleep. A run that still returns `None` is `timeout` as today.
2. **The read tool that does not exist.** When the artist search timed out twice, the robot reached for `roon_play` with a library path as the only tool that walks one; the core refused it and nothing played (286's 3.8 part, row 1013, `core_refused`). A failed search must not put a play call on the wire with nothing but the core's refusal between it and his speakers.

## Steps

1. `brain/src/brain/integrations/roon.py` `search` and every `browse_browse`/`browse_load` it issues through `_load_page`: a `None` from the library re-issues that one call once, the row carrying `browse_retried: true` and both durations; a second `None` is `BrowseTimeoutError` as today. The marks row and the `tool_call` result carry the retry so a census can count how often the ceiling is reached. Tests: the double returns `None` then a page and the search succeeds with the flag; `None` twice is `timeout`; the retry never changes `multi_session_key` or `item_key` (the walk stays where it was).
2. A **read-only** tool `roon_browse`: `path` (a browse path from the root, the same shape `roon_play` accepts) and `zone`; returns the titles and subtitles at that level and the count, `read_only=True`, declared beside the others in `build_transport`'s tool list; `play_key`'s hierarchy rule applies (a key it returns is `browse:<gen>:<item_key>` and `roon_play` accepts it). Its description tells the model this is how to look without playing. Tests: the walk, the empty level, a path the core lacks (`heading_missing` naming what it offered), a timeout.
3. `roon_play`'s path branch stays (it is the play; 221 ruled its shape), but its description says to look first with `roon_browse`. Nothing else about play changes.
4. Results: the retry census from the bench session's rows after the publish is gx10-1's line; the read tool's first use is Ryan's.

Constraints: no `0.0.0.0`; the token and the core's address never printed; nobody plays music to prove the tool; report once at DONE in the fixed shape.
