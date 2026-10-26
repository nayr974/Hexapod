# 290: the search finds it and the play does not start

**Serves `docs/architecture/personality.md` section 9 (the hands: the Roon tools).** Boxes: **gx10-1** reads (steps 1-2; the store and the probe pairing are on this box), **gx10-2** fixes (step 3), gx10-1 publishes (step 4). Results: `docs/results/290-the-search-finds-it-and-the-play-does-not-start.md` (each box appends its section). Receipt by the classifier, mode as it falls, the reason line quoted in results. Author: the planning session, 2026-10-26 06:02Z, on Ryan's report (verbatim: "the robot was able to get a search result this time but not able to actually play, either the play function doesn't work or the skill is misleading"). His ask goes AHEAD of queued work: gx10-1 before 288; gx10-2 before 247. Third person.

## Why

286 made the search return his library (results 286's 3.6 part); Ryan's own ask after the 05:15Z restart (which put 284 and 285 in force; 287 is on origin and NOT in force) got a result and no music. `roon_play` by key (`RoonAdapter.play_key`, `brain/src/brain/integrations/roon.py`) has never been seen to play: every `roon_play` row in the record before tonight was a path call that the core refused or that timed out (results 256's 3 part, 286's 3.8 part). The walk it makes is a design read of Roon's browse API, never checked against the core: browse the search item, load, expect the first item to be an `action_list` or an `action`, browse into it, browse the action. Three things can be wrong and the record tells them apart: the stale-key refusal (`StaleKeyError`, a search generation moved between the search and the play), "not playable here" (the core offered a title and hint the walk did not expect, both in the error string), or a core that did not answer (`timeout`, roonapi's abandoned poll). Or the tool description led the model to call the wrong tool or the wrong argument, which the row's `arguments` show.

## Step 1 (gx10-1): his rows

Every `tool_call` row with `name IN ('roon_search','roon_play','roon_browse','roon_zones')` since the 05:15:34Z brain start, in order, with `ok`, `reason`, the error string, `arguments` (zone, key or path), latency and `session_id` (his turns are `source IN ('voice','web')`; the query attached). Beside them the turn's `turn_cut`/reply text that told him it could not play, by key name. The reading names which of the four failures it was, from the row, not from the code.

## Step 2 (gx10-1): the walk, read-only, against the core

With the probe extension `Hexapod probe` (enabled by Ryan on 2026-10-26; if it is no longer enabled he is asked for one more click, no outage, no brain token): `bench/290/gx10-1/probe_play_walk.py` searches the artist `Ninajirachi` in his zone (results 286's 1.6 part is the page shape), enters the `Albums` heading, loads, then browses the FIRST album item and loads: every item's `title`, `subtitle`, `hint` recorded. If the first item is an `action_list`, browse into it and load: titles and hints of the actions. STOP THERE: no item with hint `action` is browsed (that is the play). The same for a track under `Tracks`. The record now holds what the core offers at each level the walk takes, and `play_key`'s expectation is compared with it line for line.

## Step 3 (gx10-2): the fix, from the reading

Whatever steps 1 and 2 show: the walk corrected to the levels the core offers (hints read, never positions; an `action_list`'s actions chosen by TITLE, `Play Now` first, the chosen title on the row), or the key's generation handling if it was stale (a search's result must stay playable through the robot's own next sentence), or the tool descriptions if the model was led wrong (`roon_search` says what to do with a key; `roon_play` says a key plays NOW). Tests built from step 2's recorded pages: the double answers the levels the core answered, and the walk reaches the action; the stale case, the unexpected-hint case and the timeout each refuse with their own reason. 287's retry stays off the action browse.

## Step 4 (gx10-1): publish, then Ryan plays

The gated restart (one unit unless `perception/` moved) carries 287 and 290. Nobody but Ryan plays music: the step line reads the child's first rows and `roon_*` is not driven from a bench. Ryan is asked in plain words to ask the robot to play something; the read is his `roon_play` row (`ok`, the chosen action title, latency) and `roon_now_playing` after it, with his word.

Constraints: the token and the core's address never printed; no `0.0.0.0`; `-m "not live"` on gx10-1; the robot's live session is never a bench; report once at DONE in the fixed shape.
