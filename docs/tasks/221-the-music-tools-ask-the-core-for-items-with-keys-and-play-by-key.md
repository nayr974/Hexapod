# 221: the music tools ask the core for items with keys, and play by key

Box: **gx10-2** (brain code; it built 215; the live venv on gx10-1 holds the same
`roonapi==0.1.6`, `uv.lock:842`). Author: the planning session, 2026-10-18 00:5xZ,
on Ryan's report ("the robot says that the zone command is working but search and
play is not", 00:3xZ) and gx10-1's read of the installed package. Serves
**`docs/architecture/personality.md` section 9** (the Roon tools, LIVE since the
pairing at 23:59Z) and **section 4.4** (music as one of the robot's own
activities), and section 14's rule. Third person throughout.

## What happened

Roon paired at 23:56Z (RYAN-DECISIONS 89) and the six tools were offered. Ryan
asked the robot for music. `roon_zones` answered; `roon_search` and `roon_play`
refused every time, and the robot told him so. Tonight was the first time either
had ever run against a real core: results 215's tests fake the adapter, which is
right for our side and is exactly why the library side was never exercised.

## The mechanism, read in the installed package (gx10-1, live venv, 00:4xZ)

`roonapi` 0.1.6 at `.venv/lib/python3.12/site-packages/roonapi/__init__.py`:
`RoonApi` has 41 public methods and **`search_media` is not one of them**;
**`play_media(zone_or_output_id, path, action=None, report_error=True)`** takes
`path`, "a list allowing roon to find the media, eg `['Library', 'Artists', 'Neil
Young', 'Harvest']` or `['My Live Radio', 'BBC Radio 4']`", a browse path from the
root; the browse entry points are **`browse_browse(opts)`** and **`browse_load(opts)`**
only (`browse_by_path` absent); and **`play_id(zone_or_output_id, media_id)`** plays
"based on the media_id from the browse api". Our adapter (`roon.py:436-444`):

```python
def search(self, query, kind, limit):
    found = api.search_media(self._first_zone_id(api), kind, query) or []   # no such method
    return [{"title": str(x)} for x in found[:limit]]
def play(self, zone, query, kind):
    return bool(api.play_media(self._zone_id(api, zone), [kind, query]))    # not a path
```

So `roon_search` raises `AttributeError` on every call and `_refusal` (`:530`)
turns it into `{"ok": false}`; `roon_play` hands the browser a two-element path
whose first element is a kind, which the root does not hold. The four tools that
work (`zones`, `now_playing`, `transport`, `volume`) call methods that exist. And
the pair is broken one level up as well: `search` returns titles only and `play`
takes a title, so no item identity can travel from one call to the other; the
library's primitive for that is `play_id` with a `media_id` from the browse API,
and nothing in `brain/src` or `mind/src` calls `browse_browse`, `browse_load`,
`play_id` or `list_media` (grep, zero hits). `_first_zone_id` in `search` is wrong
independently: it searches in whichever zone is first while `play` resolves the
zone by name.

Two more findings from the same read, carried as steps 3 and 4: **no per-call tool
row exists anywhere** (the ledger's `tool_loop` carries `calls` as a count with no
tool names, no ok or error, no per-call duration; `tool_not_offered` 24 all time,
none roon), so Ryan's question could not be answered from the store at all and was
settled by inspecting a package; and the library logged **31 socket losses and 31
unexpected disconnections in about fourteen minutes** against a client built once
and cached (`connect()`, `:404-411`), with 31 "Error while parsing message" lines
beside them, cause not established (a bad `play_media` path provoking it, or the
library against this core); `search`'s `AttributeError` never reaches the socket.

## Steps

0. **Re-read the premises against the installed package and the tree**: the
   method list and the signatures above from the venv (never memory), the Roon
   browse protocol as the library exposes it (a browse session per
   `multi_session_key`, `browse_browse` with `hierarchy: "search"` and an `input`
   for the query, `browse_load` for the items, each item's `item_key` and the
   `hint` that says whether it is a list or an action), `roon.py:385-474` and
   `:536-676`, and 215's tests to see which of them must change. Record any line
   that does not reproduce.

1. **Search returns items with keys, in the zone that will play.** `RoonAdapter.
   search(zone, query, kind, limit)` opens a browse session against the zone
   resolved BY NAME (the same `_zone_id` play uses; `_first_zone_id` is removed),
   drives the core's own search (`hierarchy "search"`, the query as the input),
   loads the items under the requested kind where the core offers kinds
   (albums, artists, tracks, playlists, stations), and returns for each a
   stable `key` beside `title` and `subtitle` (artist or album), bounded by
   `limit`. The key is the browse item's key within that session, so the adapter
   keeps the session for the zone until a play consumes it or it expires; the
   worker names the lifetime and what a stale key returns (a counted refusal,
   never a different item). The tool schema stays closed; `type` keeps its enum.

2. **Play takes a key, and a path only for a real root path.** `roon_play` takes
   `zone` and `key` (from the last search in that zone) and plays through the
   browse item's action (`browse_browse` on the item then its "Play Now" action,
   or `play_id` with the item's `media_id`, whichever the installed library
   actually supports for the item hint; the worker reads both and records which
   worked against the live core, by gx10-1's hand). A caller that passes a
   title and no key is refused with a counted reason naming the search tool,
   never guessed into a path. `play_media` stays for one case only: a genuine
   root path such as `["My Live Radio", "<station>"]`, behind its own tool
   argument, so a kind is never the first element of a path again. The
   description text of both tools says the sequence (search, then play by key)
   in one sentence, because the model is the caller. Tests: the adapter faked
   at the library boundary as 215 did, PLUS one test per tool against a fake
   `RoonApi` whose public surface is generated from the INSTALLED class
   (`inspect.getmembers`, asserted to contain every name the adapter calls and
   to lack `search_media`), so a method that does not exist cannot be called
   green again; by reverse-apply the pre-fix adapter raises `AttributeError` on
   search and hands `["album", "x"]` to `play_media`.

3. **One row per tool call.** Beside `tool_loop`, a per-call ledger row written
   by the tool loop at the site that runs a tool (`engine.py:2556`'s loop, the
   worker reads where the handler is awaited): tool name, `ok`, the error's
   CLASS and our own refusal reason when there is one, elapsed ms, and the
   argument KEYS (never values: a search query is his words), declared in
   `row_keys` with the writer and read by one census query in the results. A
   test asserts the row's keys equal the declaration and that no argument value
   appears in the row for a search with a distinctive query. The owed line from
   220 stands beside it: a question that needs a row that does not exist is
   answered by writing the row, not by inspecting a package next time.

4. **The socket churn is measured, not fixed here.** gx10-1 reads, before and
   after this landing's restart, the per-hour count of the library's "Socket
   connection lost", "Session unexpectedly disconnected" and "Error while parsing
   message" lines in `brain.log` (counts, the handler duplication halved as
   gx10-1 found), beside the tool calls made in the hour. If the churn stops
   with the bad path gone, the mechanism is named; if it continues with no calls
   made, it is the library against this core and becomes its own brief.

5. **The publish step line** (gx10-1 takes the restart): the first `roon_search`
   row after the restart `ok` with its item count; the first `roon_play` row
   `ok` with the zone named, which is Ryan's to ask for at an hour of his
   choosing (gx10-1 never plays music in his house to prove a tool; it may drive
   `roon_search` once with a bench query [WITHDRAWN 2026-10-19 06:49Z: this brief named an
   instrument that does not exist; `ToolRegistry.execute` is in-process and the
   console exposes no tool route, so the only way to drive it is a second `RoonApi`
   connection to his live core, which gx10-1 rightly refused; the three-row table
   is read off the rows of his FIRST ASK after the landing instead, the two pre-221
   searches its control, and `roon_search` is driven by nobody]); the socket counts from step 4; results
   215's "zero of six offered" line corrected, which gx10-1 writes from the code
   (AMENDED 2026-10-19 01:05Z: the first wording here, '1 of 6 before the pairing', was
   loose; `roon_status` is not one of the six. `build()` at `roon.py:717-775` has
   three states on the TOKEN FILE: no `ROON_CORE`, zero tools; core set and no
   token, `roon_status` ALONE; token present, the six with `roon_status` removed;
   `_family()` runs on every probe, so the swap needs no restart. Results 215
   section 8 carried three errors: the denominator, 'no `roon_status` in the tree'
   written 8 h after its own code commit added it, and a refutation of a correct
   brief on the authority of the adapter's class docstring at `:395-396`).

## Amendment ruled 2026-10-18 01:07Z, on gx10-2's step 0 (the installed package read, not
## remembered)

Step 2's "`play_id` with the item's media_id, or the item's Play Now action,
whichever the installed library supports" is corrected: `play_id` hardcodes
`"hierarchy": "browse"` in its own opts (source read), while a search browses under
`"hierarchy": "search"`, and an `item_key` is scoped to the hierarchy and session it
was issued in, so a search key handed to `play_id` is a cross-hierarchy key that
sometimes resolves and otherwise fails exactly like a stale one. So `play` walks the
action itself in the hierarchy the key came from (browse the key, load, the
`action_list` or `action` item, browse the Play Now action, the same walk `play_id`
and the tail of `play_media` do, in the right hierarchy), and the key `search` hands
back NAMES its hierarchy, self-describing rather than opaque. `play_media` stays
behind its own argument for a genuine root path. Step 0's extra finding stands in
the record: no test in the tree named `search_media`, `_first_zone_id` or
`play_media`; every fake imitated our adapter and never `RoonApi`, which is why the
generated-surface test is the repair and not a nicety. What gx10-2 cannot settle
(no core reachable from its box): whether the `search` hierarchy answers as
documented; every arm asserts the CALL SHAPE against the generated fake, and one
bench `roon_search` by gx10-1's hand at the publish is the owed live read, marked
owed in results 221 rather than implied by a green suite.

## Step 6 WITHDRAWN 2026-10-18 02:44Z: it is BRIEF 222, as step 4's second branch ruled in
## advance; gx10-2 declined it for 221 with reasons the planning session accepts (a
## pin moves `uv.lock`, both boxes' venv; a wrapper needs its version range written
## beside it; the decision wants a brief that names it). The text below stands as
## the measurement that produced 222. ONE CORRECTION inside it: "gx10-2's probe got
## real browse keys from the core" was gx10-1's sentence and is WITHDRAWN; the probe
## ran against a generated fake and proves the call shape, not a round trip.

## Step 6 (withdrawn), added 2026-10-18 02:42Z on gx10-1's measurement of the socket churn (step 4 is answered)

The churn has a root cause and it is the library's: `roonapi/roonapisocket.py:122-126`
carries a shim written for `websocket-client` 0.49 (`if not message: message =
w_socket`) and the live venv holds `websocket-client` 1.9.2, so a frame with a FALSY
payload (the keepalives) substitutes the `WebSocketApp` object for the message and
`.decode` raises `AttributeError: 'WebSocketApp' object has no attribute 'decode'`,
6,240 of 6,240 occurrences identical and zero of the `'str'` variant; the exception
tears the socket down, the client reconnects, the next keepalive repeats it. Measured
by line position in `brain.log` with a before-control: 00:09:10Z to 02:28:54Z,
31,618 roon-tagged lines, 3,120 exceptions and 3,187 socket losses (about 22 and 23 a
minute); since the 02:28:57Z restart 1 and 1 in 11.3 minutes, a 250x drop whose
cause is NOT established and is not claimed. So the integration works between
keepalives (gx10-2's probe got real browse keys from the core) and its transport is
destroyed by every empty frame; both faults are real, and gx10-1's earlier account
stated the API misuse as if it were the only one. STEP 6: the fix at OUR boundary,
never an edit to the installed package: either a corrected socket class handed to
`RoonApi` (a falsy payload dropped, not substituted) or a pin on `websocket-client`
to a version the shim is correct for, the worker reading the library's constructor to
see which it allows and recording the choice with the shim's lines quoted; a test
drives an empty frame through our socket wrapper and asserts no exception and no
teardown, and by reverse-apply the installed shim raises on it. The publish read:
exceptions and losses per minute in `brain.log` before and after, counted by line
position with the before-control non-zero. Whether it rides gates221 or follows as a
second 221 commit with its own LIGHT receipt is gx10-2's call; one landing is
preferred because the tools are in use tonight.

## Acceptance

Results 221 with step 0's package reading quoted (version, `__file__`, the two
signatures), steps 1 to 3 landed with their reverse-apply reds and the
generated-surface test, step 4's counts with their queries (gx10-1's, with
provenance), the publish line, and the section 9 and 4.4 audit rows moved in the
same push as the code (4.4 reads "Roon play transport NOT BUILT" and the transport
is live). One receipt (LIGHT unless the span says FULL), announced to gx10-1 with
its tree and due time. Report once at done. Order on gx10-2: 221 ahead of 209's
remainder (Ryan is using the tools tonight), then 209, 207, 199, results 205's
open section.

LANDED ON ORIGIN 2026-10-18 23:43Z (gx10-2): b6be38a8 (code, tests, bench, results 221, the 9 and 4.4 audit rows in the same push), in one span with 209 (7e15d0b3, its clock-domain fix b5986ff4) and the `four_gates.sh` import-site guard (a85b8602); gates221d FULL green on tree aa319691 (9,385 passed plus 14 skipped, three orders, the clock at three offsets, overlay 34; nvrm 0 in window with its denominator). NOT YET LIVE: the brain restart is gx10-1's. OWED, named: one bench `roon_search` by gx10-1's hand at the publish, with the transport frames in its window counted first (results 221's owed section), since every arm here asserted the call shape against a fake generated from the installed `RoonApi` and no core is reachable from gx10-2. Three pre-rebase hashes quoted earlier by gx10-2 exist on no ref and are cited as such.
