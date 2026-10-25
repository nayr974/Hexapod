# 286: every music search returns nothing, and the request never carried the query

**Serves `docs/architecture/personality.md` section 9 (the hands: the Roon tools)**; the audit row for 256/221 moves with the landing. Boxes: **gx10-1** observes (step 1) and publishes and reads (steps 3, 4); **gx10-2** builds the fix (step 2). Results: `docs/results/286-every-music-search-returns-nothing.md` (each box appends its section). Receipt by the classifier, mode as it falls, the reason line quoted in results. Author: the planning session, 2026-10-25 23:43Z, on Ryan's report (verbatim: "every search from every attempt has returned nothing, not just one artist. An artist that does exist in my library for validation is \"Ninajirachi\""). His ask goes AHEAD of queued work on both boxes: gx10-1's fresh session takes 286 before 280; gx10-2's fresh session takes 286 step 2 before 285. Third person.

## Why

Results 256 (gx10-1 2026-10-22, gx10-2 step 3b) found no successful search page anywhere in the record: in 6 of 6 post-221 calls the adapter never reached a category list; 3 answered `No Results` in about 101 ms, 3 timed out. 256 split the reporting three ways and left the four `SEARCH_CATEGORY` titles unobserved. Ryan's report tonight says the failure is total, not per-artist, which points at the REQUEST, not the library.

The planning session's reading of `brain/src/brain/integrations/roon.py` (blob `cc25a067`, `search`, the first `browse_browse` call): the query travels as `"search_input": query`. Roon's Browse API has no such field. Its `browse` request takes `input` ("the text the user typed", used wherever an item carries `input_prompt`), and a browse of hierarchy `search` with `input` set IS the search. A core handed an unknown field and no `input` has nothing to search for, which produces exactly the record: a prompt `No Results` for an empty query, never a `Tracks`/`Albums` heading, and no title ever observed. The test that pins the request (`tests/rules/test_roon_adapter_against_the_library.py`, `assert first["search_input"] == "harvest"`) pins the SAME misspelling through the `GeneratedRoonApi` double: a test double is a second speller (CLAUDE.md), and this one agreed with the code against the core. This is a reading, not a measurement; step 2 verifies it against the installed library's own source and step 1 against the core.

## Step 1 (gx10-1): one observed search page, with the core's own headings

The direct observation 256 lacked. `bench/286/gx10-1/probe_search.py`, run from the live venv (`UV_PROJECT_ENVIRONMENT`, `UV_NO_SYNC=1`), against the core at `ROON_CORE` (read from `~/.config/hexapod/brain.env` by the brain's own non-executing parser, `brain/integrations/secrets.py`, the value never printed).

Pairing, the route that touches nothing live: the probe registers as its OWN extension (`extension_id` `ca.ctrlaltdelight.hexapod-probe`, display name `Hexapod probe`), with NO token, and waits up to 10 minutes for Ryan to click Enable under Roon Settings -> Extensions; the token it receives is held in memory and never written or printed. The brain's token and extension id are not used: two sockets under one id against one core is a race with the live robot. Fallback only if he does not enable it within the wait: the brain's own token from the file `ROON_TOKEN_FILE` names, inside a brain outage (quiet gate chained to `systemctl --user stop brain`; afterwards `tools/restart_ordered.py`; the step line names both), the token read by the parser and never printed.

The probe, in order, each response's `list.title`, `list.count` and every item's `title`, `subtitle`, `hint`, `input_prompt` written to `~/bench-archive/286/` and a copy under `bench/286/gx10-1/` (titles only; no item_key, no token, no address):
1. `browse` hierarchy `search`, `pop_all`, zone resolved BY NAME (the zone the brain uses, read from the brain's config, not the first in the listing), NO input: what the root of the search hierarchy looks like, and whether its item carries `input_prompt`.
2. `browse` hierarchy `search`, `input: "Ninajirachi"`: the category page. The heading titles are the measurement; `Artists` present or absent is written as the core spelled it.
3. The same with `search_input: "Ninajirachi"` and no `input`: the control that reproduces the live failure if the reading is right (`No Results` or an unchanged root).
4. Enter the artists heading from (2) and `load` the first page: the count and the titles; Ninajirachi present or absent.
Timings per call. The 2.5 s poll (`roonapi` `_request`, 256's 5.0 s shape) is noted if any call runs into it. Nothing is played; no transport call; the probe disconnects and Ryan may disable the probe extension afterwards (results say so).

## Step 2 (gx10-2): the field, verified at the source, and the double corrected

1. Read `roonapi`'s installed source (version from the venv's metadata) for every place it fills a browse request from a user string (`play_media`, `browse_by_path`, their helpers) and record the field NAME it uses, file:line with the package version. Read Roon's Browse API description (node-roon-api-browse's README is the reference; the URL and the sentence quoted) for the `browse` request's fields. If both say `input`, `search` sends `input`; if either says otherwise, stop and write it down.
2. `tests/rules/test_roon_adapter_against_the_library.py`: the pin asserts the field the LIBRARY spells, and a new arm asserts the request carries NO `search_input` key. The double gains nothing that lets a misspelled field pass: `GeneratedRoonApi.browse_browse` refuses (raises) any key outside Roon's documented `browse` field set, the set written once as a constant with its source. The pre-fix code is seen to fail the new arm first.
3. `SEARCH_CATEGORY`: set from step 1's observed titles if results 286 step 1 is on origin when this step runs; otherwise left as it is, `heading_missing` remaining the signal, and the results say which. The 256 comment block above the constant gets a dated line naming this brief; nothing rewritten.
4. Receipt by the classifier; push; DONE in the fixed shape.

## Step 3 (gx10-1): publish and the validation search

After step 2 lands: ff the live tree, quiet gate chained to the restart (brain only, one unit), step line with span and `.pth` sha256s. Then ONE search from a bench session (never the robot's live session): the request the tool receives for artist `Ninajirachi`, through the robot's own tool path (a web-source turn on a bench `session_id`, asking it to search for the artist and NOT to play anything; `roon_play` is not called; nobody plays music). The read is the `tool_call` row: `ok`, `reason`, the result's count and titles; latency. If the core is reachable and the row still says nothing, step 1's page is compared field for field with the request the tool sent.

## Step 4 (gx10-1): the record

Results: step 1's four pages (titles), the request diff before and after, the validation row with its query, and whether `SEARCH_CATEGORY` matched the core's titles. The 256 audit row moves (LIVE or READ OWED with the reason). Ryan's own next ask is the read that matters, and he is told in plain words what changed.

Constraints: no `0.0.0.0`; the token and the core's address never printed, logged or put in a message; `environ` reads one name only; a brain stop, if taken, is announced to the planning session in one line first and uses the quiet gate chained to the stop; `-m "not live"` on gx10-1; a worker's finding that contradicts this brief's reading goes in results, not a message, unless it stops the work; report once at DONE in the fixed shape.
