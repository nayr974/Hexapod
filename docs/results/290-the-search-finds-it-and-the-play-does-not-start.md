# Results 290: the search finds it and the play does not start

Brief: `docs/tasks/290-the-search-finds-it-and-the-play-does-not-start.md`.
Serves `docs/architecture/personality.md` section 9 (the hands: the Roon tools).
Box: gx10-1, steps 1 and 2, 2026-10-26, this box's clock (`Etc/UTC`).

no-row-moved: a read and a record only; no faculty or output of the robot
changed, and section 9's Roon row already reads LIVE for the SEARCH, which is
what 286 landed. The play is a separate claim and no row has ever asserted it.

Provenance: every figure below is MEASURED BY THIS AGENT on gx10-1 unless the
sentence says otherwise. The store was read read-only
(`sqlite3 'file:...hexapod.db?mode=ro'`), `Store.open` was never called, and
every `ledger` query carried an explicit `source=`.

## gx10-1, step 1: his `roon_*` rows since the 05:15:34Z brain start

### 1.0 Two premises corrected at the source, before any measurement

**HE IS NOT ASLEEP, AND THE TURN IS SEVEN MINUTES OLD.** The relayed state
handed to this agent said "Ryan is asleep -- his last speech turn was
01:59:48Z". That is false, and it is the premise the whole task's urgency rests
on, so it is corrected first. His own voice turn is `turns` id **11622, 2026-10-26T05:58:24.742Z,
`source='voice'`**: *"can you try playing some music in the office again"*, with
the gateway's own `turn_cut.partial` (`source='gateway'`, ledger id 3127204,
`reason: final`, 11 words) reading *"Can you try playing some music on in the
office again"*. Two turns before it, 11618 at 05:57:52.375Z, also `voice`:
*"hey robot are you there"*. He was **still talking at 06:05:09Z** (`turns`
11624-11631, `source='overheard'`, eight rows between 06:00:41Z and 06:05:09Z).
Nothing was played and nothing was spoken to him by this task, which was the
constraint either way -- but the constraint was obeyed, not inherited from a
sleeping-user premise that was not true.

**THE BRIEF'S THREE-WAY SPLIT DOES NOT CONTAIN THE ANSWER.** The brief says
"three things can be wrong and the record tells them apart": the stale-key
refusal, "not playable here", or a core that did not answer. **0 of the 8 rows
is `stale_key` and 0 of the 8 is "not playable here"** -- the stale-key gate in
`play_key` did not fire, so the key the model played was the CURRENT search
generation, and the walk never reached the hint test whose message carries
"is not playable here". The answer is a fourth thing the brief does not list,
and section 1.2 has it.

### 1.1 The eight rows, as the store holds them

Population: **8 of 8** `tool_calls` rows written since the brain start, all
eight `roon_*`, all eight in ONE run. Query:

```sql
SELECT id, ts, writer, run_id, name, arguments, result, ms, error
  FROM tool_calls WHERE ts >= '2026-10-26T05:15:34Z' ORDER BY id;
```

`brain_started` is at **2026-10-26T05:15:36.210Z** (ledger id 3117334,
`source='gateway'`; 1 of 1 such row since 05:00Z), which is the child these
rows belong to. All eight carry `writer='brain.turn'`, `run_id='ra18e4b4b30d1'`
and `session_id='reachy'` (read from the paired `ledger` rows,
`source='gateway'`, `$.event='tool_call'`, ids 3127220 to 3127452 -- the
`tool_calls` TABLE holds the arguments and the result, the `ledger` row holds
the session and the sorted argument KEYS, and both were read).

| id | ts (Z) | tool | arguments | ok | reason | ms |
| --- | --- | --- | --- | --- | --- | --- |
| 1028 | 05:58:28.715 | `roon_zones` | `{}` | **true** | | 71 |
| 1029 | 05:58:35.518 | `roon_search` | `{"zone":"Office","query":"ninajirachi","type":"artist"}` | false | `no_results` | 2600 |
| 1030 | 05:58:45.182 | `roon_search` | `{"limit":5,"query":"Ninajirachi","type":"artist","zone":"Office"}` | false | `timeout` | 5022 |
| 1031 | 05:58:54.644 | `roon_search` | `{"limit":5,"query":"Ninajirachi","type":"track","zone":"Office"}` | false | `timeout` | 5043 |
| 1032 | 05:59:00.215 | `roon_search` | `{"limit":5,"query":"Ninajirachi","type":"album","zone":"Office"}` | **true** | | 718 |
| 1033 | 05:59:09.450 | `roon_play` | `{"key":"search:4:29:0","zone":"Office"}` | false | `library` | 5031 |
| 1034 | 05:59:18.693 | `roon_play` | `{"key":"search:4:29:1","zone":"Office"}` | false | `library` | 5021 |
| 1035 | 05:59:28.308 | `roon_play` | `{"zone":"Office","path":["Library","Artists","Ninajirachi"]}` | false | `core_refused` | 5031 |

**The error strings, verbatim, because gx10-2 fixes from these and a summary
will not do:**

- 1029: `NoResultsError: the core's search found nothing under 'Artists'; it offered: Ninajirachi`
- 1030: `BrowseTimeoutError: the core did not answer the search for 'artist'; roonapi returns None after its poll expires`
- 1031: `BrowseTimeoutError: the core did not answer the search for 'track'; roonapi returns None after its poll expires`
- 1033: `LookupError: the core loaded nothing for 'search:4:29:0'`
- 1034: `LookupError: the core loaded nothing for 'search:4:29:1'`
- 1035: `the core did not play ['Library', 'Artists', 'Ninajirachi'] in Office`

Row 1032 is the one that worked, and its five titles are off Ryan's own
shelves: `I Love My Computer`, `girl EDM (disc 1)`, `WannaCry`,
`iPod Touch (Madeon Remix)`, `Perfect Pinterest Garden (Ninajirachi &
underscores Remix)`, keys `search:4:29:0` to `search:4:29:4`. **So his report is
exactly right in both halves**: the search found it and the play did not start.

**AND THE TOOL DESCRIPTIONS DID NOT LEAD THE MODEL WRONG.** The brief's fourth
candidate ("the tool description led the model to call the wrong tool or the
wrong argument, which the row's `arguments` show") is answered by the arguments
above: rows 1033 and 1034 pass `key` -- a key taken from row 1032's own answer,
in the right generation -- to `roon_play`, which is precisely what
`roon_search`'s key is for. Only row 1035 is a wrong-shaped call, and it is a
FALLBACK the model reached for after the key route failed twice, named in its
own reply ("Trying the browse path instead of the key"), which is 286 section
3.8's finding repeating itself: the robot has no read-only browse tool in the
live tree, so it uses the play tool as one. 287 on origin adds `roon_browse`
and is NOT in force.

### 1.2 THE CAUSE: THE BRAIN'S ROON WEBSOCKET WAS FLAPPING THROUGH HIS WHOLE TURN

This is the finding, and it is not in the brief's list.

`~/.local/state/hexapod/log/brain.log` (5,445,489 bytes at the read,
mtime 2026-10-26 06:12:43Z), pattern `roonapi: Session unexpectedly
disconnected!`, one line per cycle, bounded at the brain start:

- **364 cycles** since 2026-10-26T05:15:34Z. First **05:30:00,027**; last at
  the read **06:13:10,972**, i.e. **still running**. Unbounded control on the
  same file: 4,797. (No cycle between the 05:15:34Z start and 05:30:00Z: the
  flapping begins 14 min 26 s into the child's life.)
- The rate GROWS: 3 per minute at 05:30, 6 at 05:40, 9 at 05:56, 11 at 05:59,
  **18 at 06:10** (`uniq -c` over the minute field).
- **14 cycles inside his turn**, `[05:58:24, 05:59:42]`.
- Each cycle is `on_error Connection to remote host was lost.` /
  `WARNING Session unexpectedly disconnected!` /
  `WARNING Socket connection lost! Will try to reconnect in 20s`.

**AND THE EIGHT `ERROR` LINES LAND ON THE FAILED CALLS TO THE MILLISECOND.**
There are exactly **8 `ERROR roonapi: Connection is not (yet) ready!` lines
since the brain start, and 8 of 8 are inside his turn.** A call's start is
`ts - ms`, and `roonapi` 0.1.6 makes two requests per page (a browse and a
load), each polling 50 x 0.05 s:

| row | reason | start (ts - ms) | `Connection is not (yet) ready!` | offset |
| --- | --- | --- | --- | --- |
| 1030 | `timeout` | 05:58:40.160 | 05:58:40,161 | +1 ms |
| | | | 05:58:42,667 | +2.507 s |
| 1031 | `timeout` | 05:58:49.601 | 05:58:49,601 | 0 ms |
| | | | 05:58:52,135 | +2.534 s |
| 1033 | `library` | 05:59:04.419 | 05:59:04,418 | -1 ms |
| | | | 05:59:06,935 | +2.516 s |
| 1034 | `library` | 05:59:13.672 | 05:59:13,673 | +1 ms |
| | | | 05:59:16,181 | +2.508 s |

Two per call, at the call's first instant and at 2.5 s into it: **the browse was
refused by `roonapi` because its socket was not connected, the poll expired,
and the load after it was refused the same way.** That is the 5,02x-5,04x ms in
four of the five failures, and it is NOT a slow core -- the core was never
asked.

Row 1035 (`core_refused`, start 05:59:23.277) has no not-ready line and a
different signature: two socket losses INSIDE its window (05:59:22,735 and
05:59:26,492) and `ERROR roonapi: Exception trying to play media` at
**05:59:28,306**, two milliseconds before the row was written at 05:59:28.308.
`play_media` swallowed that internally and returned falsy, which
`RoonAdapter.play_path` reports as `core_refused` -- so "the core refused it"
is this box's own disconnected socket, not a refusal by Ryan's core.

**THE TWO ROWS THAT WORKED ARE THE CONTROL, AND THEY ARE INTERLEAVED WITH THE
FAILURES RATHER THAN BEFORE THEM.** Row 1032 (`album`, `ok`, 718 ms, window
05:58:59.497 to 05:59:00.215) has NO roonapi line inside its window; the
nearest losses bracket it at 05:58:57,729 and 05:59:01,489. Row 1028
(`roon_zones`, 71 ms) reads a cache and cannot time out (`docs/CURRENT.md`).
So the socket cycles down and up every ~3.5 s, **a call that lands in an up
window is answered in under a second and a call that lands in a down window
burns two 2.5 s polls and returns nothing.** Five of his eight calls landed
down. That is the whole of what he saw.

**THIS IS A KNOWN FAULT, RECURRING.** `docs/CURRENT.md` records it under
gx10-1's queue item 4: "Observed, cleared by the restart: roonapi reconnect
flapping every 3.3 s, 383 cycles 03:31Z to 03:52Z, brain.log.1 rotated at
186 MB; 0 flaps in the first 7 minutes after." Tonight's cadence at 06:10 is
18 per minute, which is one every 3.33 s -- the same number. It was cleared by
a restart then; it came back 14 min 26 s after the 05:15:34Z restart and has
been running 43 minutes at the read. **No restart was taken by this task** (the
brief is a read and a record), and the lever is not this agent's to pull
without the planning session, because a restart is also the instrument that
would destroy the evidence.

The brain builds ONE client and caches it (`RoonAdapter.connect`, by symbol,
`brain/src/brain/integrations/roon.py`, live blob `d7901426`: `if self._api is
None: ... self._api = RoonApi(...)`), so the growing rate is not new clients
from our side. Whether it is `roonapi`'s own reconnect loop accumulating
sockets, the keepalive fix of task 222 regressing, or the core dropping us, is
NOT measured here and is a brief of its own. What IS measured is that the
socket is down about as often as it is up, and that every one of Ryan's
failures is one of those down windows.

### 1.3 `library` AND `no_results` ARE THE WRONG NAMES, AT A SITE 256 NEVER REACHED

`RoonAdapter.play_key` (by symbol, live blob `d7901426`; byte-identical in
`origin/main`'s blob `2b4812c0`, so 287 does not change it) does this:

```
api.browse_browse(opts)                      # return value never read
items = self._load(api, zid, hierarchy=..., item_key=item_key, session=...)
first = items[0] if items else None
if first is None:
    raise LookupError(f"the core loaded nothing for {key!r}")
```

Two holes, and both produce row 1033's and 1034's exact string:

1. **The browse's return value is discarded.** A `None` from `browse_browse` is
   an ABANDONED answer, not an answer (286 sections 1.4 and 1.8), and nothing
   here can tell the difference.
2. **`_load` throws away the flag that would tell.** `RoonAdapter._load_page`
   returns `(items, answered)` and exists precisely to separate "the core said
   nothing" from "the core said nothing was there" -- 256 step 3b built it for
   that -- and `_load` ends `return cls._load_page(api, opts)[0]`, dropping
   `answered` on the floor. Every `play_key` load goes through `_load`.

So a dead socket is reported to Ryan as **`reason: library`, "the core loaded
nothing"** -- our word for "something in the Roon layer went wrong", which
reads as his library being empty. 256 step 3b split that slug three ways on the
SEARCH path and 256 step 3c caught the same shape in `play_path`; **`play_key`
is the third site of one fault family and was never covered.** 287 (on origin,
not in force) puts `read_twice` inside `_load_page`, so `play_key`'s LOADS gain
one retry there -- its own docstring says so, "`play_key`'s loads among them" --
but the BROWSE at `play_key` is still unchecked and unretried, and a retry is
not a classification: a second abandoned poll still raises the same
`LookupError` with the same `library` slug.

**ROW 1029's `no_results` IS THE SAME FAMILY ON THE SEARCH PATH, and this
attribution is weaker, so it is labelled.** `RoonAdapter.search` also does a
bare `api.browse_browse(opts)` and then loads. Row 1029 cost 2,600 ms, which is
one abandoned 2,509 ms poll plus a ~90 ms load, and its error names ONE offered
title: `it offered: Ninajirachi`. **No page measured anywhere carries that
shape** -- 286 section 1.6's `input` page is six items (`Ninajirachi`,
`Artists`, `Albums`, `Composers`, `Tracks`, `Works`), and `search`'s own comment
says an answered page with no headings at all "is a shape nothing has
explained". A single promoted-artist item with no headings is what a
`browse_load` reads off a STALE level after an abandoned browse. 286 row 1006
was 2,628 ms with the byte-identical error string. **Attributed from the
latency and the offered list, not from a page this agent read**: the
discriminator is `_load_page`'s `answered` flag reaching the refusal, which is
step 3's to build. There were no roonapi lines inside row 1029's own window
(05:58:32.918 to 05:58:35.518; the next loss is 962 ms after the row), so this
one is the 2.5 s poll proper and not the flap.

### 1.4 ALL-TIME: `roon_play` HAS NEVER ONCE PLAYED

```sql
SELECT name, COUNT(*) AS n, SUM(CASE WHEN json_extract(result,'$.ok')=1
  THEN 1 ELSE 0 END) AS ok FROM tool_calls WHERE name LIKE 'roon_%' GROUP BY name;
```

| tool | rows | `ok: 1` |
| --- | --- | --- |
| `roon_play` | 10 | **0** |
| `roon_search` | 29 | 4 |
| `roon_zones` | 10 | 10 |
| `roon_now_playing` | 1 | 1 |
| `roon_transport` | 1 | 0 |

**0 of 10 `roon_play` rows all-time has ever returned `ok: 1`**, and the
reasons, in order: four rows on 2026-10-18 with an EMPTY reason (ids 664, 666,
680, 681, all ~2,510 ms, pre-256), then `library` (756, 834), `core_refused`
(1013, 286's replicate), and tonight's `library`, `library`, `core_refused`.
`roon_search` is 4 of 29 since 286 landed `input` (3 in 286's validation, 1
tonight); it was 0 of 19 before. **The search is fixed and the play has never
worked.**

### 1.5 THE REPLY PROMISED ONE MORE TRY AND THE CAP WAS ALREADY SPENT

`ledger` id 3127492, `source='gateway'`, `$.event='tool_loop'`, run
`ra18e4b4b30d1`: `iterations: 8`, `max_iterations: 8`, `calls: 8`,
**`cap_hit: true`**, `final_no_tools: true`, `ms: 28537`, `tool_deltas_seen: 9`,
`tool_deltas_dropped: 1`, `request1_finish_reason: "aborted:first_clause"`.
The turn's `runs` FINAL row: `total_ms: 77671`, `ttft_ms: 1051`,
`completion_tokens: 78`, `prompt_tokens: 19567`. `speech_outcome_set`:
`outcome: spoken`, `spoken_ms: 31300`, 14 chunks, `why: audio.end`.

The robot's own reply (`turns` id 11623, 05:59:42.413Z), verbatim and complete:

> [EMOTION:thinking] Checking whether the music's answering now.
> [EMOTION:focused] The office zone is up this time. Trying that artist again.
> [EMOTION:thinking] It offered a spelling back. Trying that one.
> Give me a sec, one more angle.
> [EMOTION:thinking] One more, album this time.
> [EMOTION:excited] Found them. Starting it.
> [EMOTION:thinking] That key went cold. Trying another one.
> [EMOTION:focused] Trying the browse path instead of the key.
> [EMOTION:thinking] It won't take the browse path either. One more.

**IT ENDS ON A PROMISE IT COULD NOT KEEP.** "One more" was the ninth call and
the cap is eight, so the loop stopped there and `final_no_tools` ended the
turn. **He was never told it had failed**: the last thing he heard was the
robot about to try again. "Found them. Starting it." is also false in the room
-- nothing started. Step 3 can fix the walk; whether a spent cap should say so
out loud is a separate design point and it is recorded here for the planning
session, not decided.

### 1.6 NOTHING PLAYED, AND THE FIRST CONTROL I REACHED FOR WAS BLIND

- `roon_now_playing`'s last row is still **id 757, 2026-10-19T20:19:36.110Z**,
  `{"state":"stopped"}` in `Office`. No row since.
- `roon_transport`'s only row all-time is id 835; none tonight.
- Row 1028's own answer at 05:58:28.715Z, from the core: `Office` **stopped**,
  `Bedroom` paused, `Living Room` paused, `HD800` stopped.
- No `roon_*` row of any kind after 1035, read at 06:05:32Z and again at
  06:13:14Z.

**CORRECTION OF MY OWN:** my first "nothing played" control was
`SELECT COUNT(*) FROM ledger WHERE source='body' AND ... $.event='body.speaker'`,
which returned 0. **That zero was BLIND, not a reading**: `source='body'` has
**0 rows of ANY event** since 05:15:34Z, and `body.speaker` is written under
`source='gateway'` (4 rows in the window, the last 05:59:33.791Z -- the robot's
own speech, which is not music). A source census would have caught it before
the sentence, and the rule that names this exact shape -- a blind control means
ABSENT, not zero -- is in my own instructions. The sentence above is built from
`roon_now_playing`, `roon_transport` and the core's own zone states instead.

## gx10-1, step 2: the read-only walk

**UNBLOCKED 2026-10-26 06:43Z AND THE WALK HAS RUN THREE TIMES.** Sections 2.1
to 2.5 below are kept exactly as they were measured and pushed at 06:22:29Z
(commit `4b5b99ea`), because the 06:12Z run's refusal is itself a reading and a
record is not rewritten when a later landing moves past it. Ryan enabled
"Hexapod probe" himself at about 06:43:25Z; **sections 2.6 to 2.10 hold the
walk, the level shape, and the verdict on `play_key`'s expectation, and they
are what step 3 builds from.** The heading's old word, BLOCKED, was true of the
06:12Z attempt and of nothing after it.

### 2.1 The walk, committed, and driven offline before it was pointed at a core

`bench/290/gx10-1/probe_play_walk.py`. It registers its own extension
(`ca.ctrlaltdelight.hexapod-probe`, "Hexapod probe"), no token, never the
brain's identity and no brain-token fallback at all -- 286 needed one inside an
announced outage and this task takes no outage. The core's address is read by
the brain's own non-executing parser and redacted from every line the script
emits, exception text included; no `item_key` VALUE reaches the record; every
zone's `state`/`title`/`artist` is snapshotted before and after as the control
that nothing played.

**It was driven once offline against a hand-built `roonapi` stand-in before it
was pointed at the core** (`.../scratchpad/290/dryrun_290_probe_play_walk.py`,
this agent's own scratch directory, marker line inside it; a script published
unrun is a claim). The dry run is **OK, 0 failures**, over two scenarios, and
it asserts:

1. **No browse is ever issued for an item whose hint is `action`.** The
   stand-in puts an `action` item first under `Tracks`, so the guard must FIRE
   and be SEEN to fire. It did: `track_2_first_item: REFUSED, not browsed --
   'London Song', hint 'action': browsing an action item IS the play`. The
   browse ledger, printed: `['<search:input>', 'k_albums', 'k_album_0',
   'k_album_0_actions', '<search:input>', 'k_tracks']` -- six browses, and
   none of the five action keys is among them.
2. **An unknown hint is refused too** (scenario b, hint `something_new`):
   refused unresolved, not browsed hopefully.
3. The album walk reaches the actions through an `action_list` and stops:
   titles `['Play Now', 'Add Next', 'Queue', 'Start Radio']`, hints
   `['action'] * 4`, `stopped_before: "any item with hint 'action'"`.
4. No stand-in `item_key` value appears in the written record (and
   `browse_opts_keys` does name `item_key` as an opts NAME, which is the shape
   of the request, asserted separately so the narrowing is explicit).
5. Neither the configured `ROON_CORE` nor its host appears in the written file.
   The assertion ran against a 9-character value; the value was never printed.

### 2.2 The hard line is mechanical, not careful

`_browse_guard(item)` returns `(allowed, reason)` and **fails closed**: hint
`action` is refused, any hint outside `{"", "list", "action_list"}` is refused,
and an item whose hint cannot be read at all is refused. Every refusal is
appended to `browses_refused` with the item's title, subtitle, hint and the
reason, and the record carries `browses_issued` beside it, because a guard that
never fired is not evidence that it works. `action_items_browsed` is written as
an explicit `0`.

### 2.3 THE PROBE EXTENSION IS NOT ENABLED, AND THAT IS WHERE THIS STEP STOPS

Run detached in its own cgroup
(`systemd-run --user --unit=hexapod-290-probe --collect`, absolute paths,
`--property=WorkingDirectory=`), armed 2026-10-26T06:12:15Z, log
`~/bench-archive/290/probe_play_walk_gx10-1.log`, `--wait-seconds 420`.
`brain` asserted imported from `/home/ryan/b290/wt/brain/src/brain/__init__.py`
inside the script, which is the instrument for the worktree, not the export.

The core answered the registration with `roonapi -- The application should be
approved within Roon's settings.` and **`api.ready` stayed false for the whole
wait** (progress printed every 30 s). Ryan enabled "Hexapod probe" for 286 and
286's DONE told him he could turn it off again in Roon Settings -> Extensions;
it is off.

The record the run wrote anyway, `bench/290/gx10-1/probe_play_walk.json` (561
bytes, sha256 `4be7ede9...`, copy at `~/bench-archive/290/`), is the reading:

```
"registered": false, "enabled_wait_s": 420.172,
"utc_started": "2026-10-26T06:12:16Z", "utc_finished": "2026-10-26T06:19:19Z",
"browses_issued": 0, "browses_refused": [], "calls": [], "walks": []
```

Exit **3**, and the log's last two lines are
`NOT ENABLED after 420 s: the probe extension is the boundary and nothing is
routed around it` / `browses issued 0, refused 0`
(`bench/290/gx10-1/probe_play_walk_gx10-1.log`, 955 bytes, sha256
`ad947b09...`). **`browses_issued` is 0, so the walk touched nothing at all** --
`action_list` titles, action titles and hints are ABSENT from this record, not
zero and not empty. That distinction is the whole point of the field being
there.

**AND THERE IS NO SECOND READING TO TAKE.** 286 section 1.9 measured this and
the limit stands: **Roon exposes no extension list to an extension.** In the
installed `roonapi`, `com.roonlabs.registry:1` appears at exactly three sites
-- the constant, the import, and one `send_request(SERVICE_REGISTRY +
"/register", appinfo)` call -- and there is no listing call of any kind, so
from this box an extension can ask the registry about itself by registering and
nothing else. `registered: false` after the full wait **is** the core's own view
of "Hexapod probe" as this box can read it. Which extensions a core shows,
enabled or not, is Roon's Settings UI on Ryan's screen.

**Not routed around.** The brain's own token was not borrowed: a token is bound
to the `extension_id` that minted it, one socket per extension id against one
core, and the live robot holds that socket -- and tonight it is holding it
badly (section 1.2), which is the worst possible moment to race it. No outage
was taken. No tool was driven on the robot's live session.

### 2.4 What step 2 owes, and the one line that completes it

OWED, and nothing in it is unmeasurable: the titles, subtitles and hints under
the first album and the first track for `Ninajirachi`, and the `action_list`'s
action titles. **Ryan enables "Hexapod probe" in Roon Settings -> Extensions**
(one click; no outage, no brain token, nothing plays), and the walk is one
command, already committed and already driven offline:

```
systemd-run --user --unit=hexapod-290-probe --collect \
  --property=WorkingDirectory=/home/ryan/b290/wt \
  --setenv=UV_PROJECT_ENVIRONMENT=/home/ryan/Repos/Hexapod/.venv \
  --setenv=UV_NO_SYNC=1 \
  --setenv=PYTHONPATH=/home/ryan/b290/wt/brain/src:/home/ryan/b290/wt/perception/src:/home/ryan/b290/wt/mind/src:/home/ryan/b290/wt/body/src \
  /home/ryan/Repos/Hexapod/.venv/bin/python \
    /home/ryan/b290/wt/bench/290/gx10-1/probe_play_walk.py \
    --out /home/ryan/bench-archive/290 --query Ninajirachi --wait-seconds 420
```

**WHAT STEP 3 CAN BUILD WITHOUT IT, AND WHAT IT CANNOT.** Step 1 settles the
cause of Ryan's failure without the walk: sections 1.2 and 1.3 are a dead
socket and two sites that cannot say so. Those are buildable now, and they are
the fix that answers his report. What the walk would add is the LEVEL SHAPE --
whether the first item under an album is an `action_list`, an `action`, or a
list the walk must descend further -- and that is what decides whether
`play_key`'s expectation is right once the socket is healthy. **`play_key` has
never been observed to reach that test at all**: 0 of 10 `roon_play` rows
all-time got past the browse. So the walk is still owed before anyone claims
the expectation is correct, and step 3 should treat the hint test as UNVERIFIED
rather than as the thing to fix.

### 2.5 Gates, mode, route and push

`tools/receipt_mode.py --paths bench/290/gx10-1/probe_play_walk.py
bench/290/gx10-1/probe_play_walk.json
bench/290/gx10-1/probe_play_walk_gx10-1.log
docs/results/290-the-search-finds-it-and-the-play-does-not-start.md` printed,
verbatim:

```
mode: LIGHT
reason: LIGHT: no perception path, no replay-marked test, no shared test infrastructure, and nothing collected only by test-overlay
span: 4 path(s) (given on the command line)
```

**AND THE COMMIT IS DOCS-ONLY BY ITS PATHS** -- all four are under `bench/` or
`docs/` -- so CLAUDE.md's docs-only route governs and supersedes the test gate:
`make lint` on the union plus `tools/union_check.py` exiting zero, which
`tools/push_gate.sh --push-docs` runs and chains the push on. **No code, no
`tools/`, no `tests/`, no shared infrastructure is in the span**, so gx10-2 can
absorb this move of origin with `--push-docs-union` inside their open receipt
window rather than re-arming.

`make lint` is 3 of 3 clean from the worktree, run after the commit so the
new files were in the tracked population: `ruff check .` all passed;
shadow-lint 681 tracked files clean, 2 lines carrying an ignore;
record-check clean over 115 briefs and 106 results files numbered 176+, 50
audit rows.

**AND `make lint`'S SUBJECT DOES NOT INCLUDE THE PROBE, SO IT WAS LINTED BY
NAME.** `bench/` is in `[tool.ruff].extend-exclude` ("other tasks' scripts
frozen as they ran") and `tools/shadow_lint.py` reads ruff's exclude from
`pyproject.toml` rather than copying it, so **0 of shadow-lint's 681 paths are
under `bench/`** and its count did not move when this commit added a `.py`
there. `ruff check bench/290/gx10-1/probe_play_walk.py`, which overrides the
exclude by naming the path, printed `All checks passed!`. The real gate on that
file is the dry run in section 2.1.

### 2.6 THE WALK RAN THREE TIMES, AND ONE RUN'S FILE WAS DESTROYED BY THE NEXT

**PROVENANCE, AND IT MATTERS HERE MORE THAN USUAL: the three runs were started
by the gx10-1 worker session (this agent's caller), not by this agent.** This
agent wrote the script, drove the dry run, and read every artefact below; it did
not launch these units. Each ran the exact `systemd-run` line from section 2.4
with `--wait-seconds 420` and the committed `bench/290/gx10-1/probe_play_walk.py`
(`brain` asserted imported from `/home/ryan/b290/wt/...` in all three journals).

| run | unit | started | registered | browses | artefact |
| --- | --- | --- | --- | --- | --- |
| 0 | `hexapod-290-probe` | 06:12:16Z | **never** (420.172 s, exit 3) | 0 | `bench/290/gx10-1/probe_play_walk.json`, 561 B |
| 1 | `hexapod-290-probe` | 06:40:48Z | 157.1 s | **8** (one retry) | **JSON DESTROYED**; journal only |
| 2 | `hexapod-290-probe2` | 06:43:40Z | 54.0 s | 7 | `probe_play_walk_run2.json`, 47,895 B |
| 3 | `hexapod-290-probe3` | 06:45:14Z | 45.0 s | 7 | **`probe_play_walk_run3_clean.json`, 47,894 B** |

**RUN 1's JSON IS GONE AND THE CAUSE IS A SHARED GENERIC FILENAME.** All of runs
1-3 were given the same `--out /home/ryan/bench-archive/290`, so each wrote
`probe_play_walk.json` at that one path: run 1 wrote 48,006 bytes at 06:43:33Z
and **run 2 overwrote it with 47,895 bytes at 06:44:39Z**. Run 1's per-level
lines survive in `journalctl --user -u hexapod-290-probe` and nothing of its
MEASUREMENT is lost -- every heading, item, hint and timing is in those lines,
and they are preserved here in
`bench/290/gx10-1/probe_play_walk_runs1-3_journal.log` (16,527 bytes, all three
units, read at 06:47Z). What is lost is the file. The three surviving artefacts
are committed under three distinct names and **run 0's 561-byte record is NOT
overwritten** -- it is still `probe_play_walk.json` at `4b5b99ea`.

**THREE RELAYED FIGURES WERE WRONG AND ARE CORRECTED FROM THE ARTEFACTS**, named
because a record settles against what it read and not against what it was told:

1. "Browses issued 8 ... Output: `probe_play_walk.json`, 48,006 bytes" -- the 8
   belongs to run 1, whose file no longer exists. **The file at that path is run
   2's: 47,895 bytes, `browses_issued: 7`.** The 8 must not be attributed to it.
2. "a second probe ... never became ready and issued no browses". **Run 2
   registered after 54.0 s and issued 7 browses**, and it is its file on disk.
   No `Stopping`/`Stopped`/`Killed` entry exists in its journal: it ran to
   completion and exited on its own at 06:44:39Z.
3. "`hexapod-290-probe3` ... printed 'not enabled yet, 30 s elapsed' ... I
   stopped it ... `clean-run/` is empty". **Run 3 registered 15 s after that
   line, walked all seven calls, and wrote 47,894 bytes to
   `/home/ryan/bench-archive/290/clean-run/probe_play_walk.json` at 06:46:03Z**
   (sha256 `d3c7c6a4...`). The directory is not empty, and run 3 is the clean
   single-run artefact the relay believed did not exist. **It is the primary
   source for everything in 2.7 and 2.8**, with runs 1 and 2 as replicates.
4. And the premise under 3 is refuted too: "Roon does not carry the approval to
   a new process". **It does.** Ryan clicked once, for run 1; runs 2 and 3
   registered with **no further click**, in 54.0 s and 45.0 s, both
   `token_source: "pairing (no token)"`. The 45-157 s is the core's own
   handshake latency, not a click. **No further click is needed while the
   extension stays enabled in Roon Settings.**

Run 3's own figures, verified by this agent from the bytes: `registered: true`,
`enabled_wait_s: 45.02`, 06:45:14Z to 06:46:00Z, **7 calls, 0 retries,
`browse_answered` and `load_answered` true on 7 of 7, `browses_refused: []`,
`action_items_browsed: 0`**, zone wanted `Office` resolved `Office` out of the
four the core offered.

**NOTHING PLAYED, AND THIS TIME THE CONTROL IS THE CORE'S OWN.**
`zones_before == zones_after` in all three records, read from the core's zone
feed at both ends of each walk: `Office` **stopped**, `Claire De Lune`;
`Bedroom` paused; `Living Room` paused; `HD800` stopped. **0 items with hint
`action` were browsed in 22 browses across the three runs** (8 + 7 + 7), and 0
refusals -- the guard never had to fire, because the walk never arrived at an
`action` item by the route it takes.

### 2.7 THE LEVEL SHAPE, WHICH IS WHAT STEP 2 OWED

Verified by this agent from `probe_play_walk_run3_clean.json` and corroborated
line for line by runs 1 and 2 in the journal. All three agree item for item.

**The search page** (`input: "Ninajirachi"`, `pop_all`), level 0, count 6, **6
of 6 items hint `list`**: `Ninajirachi`, `Artists`, `Albums`, `Composers`,
`Tracks`, `Works`. (286 section 1.6 read the same six titles and did not record
their hints; it does now.)

**The `Albums` heading** -- title `Albums`, subtitle `43 Results`, hint `list`
-- entered, level 1, count 43, **43 of 43 items hint `list`**, first three
`I Love My Computer` / `girl EDM (disc 1)` / `WannaCry`.

**The first album item**, `I Love My Computer` (subtitle `Ninajirachi`, hint
`list`), browsed, **level 2, `list.title` = `I Love My Computer`, `count` 1,
`list.hint` empty, and the ONE item is the album again**:
`{title: "I Love My Computer", subtitle: "Ninajirachi", hint: "list"}`.
**There are no actions at that level.** The walk stopped there by design: a
`list` is read-only navigation and the brief's walk descends only an
`action_list`.

**The `Tracks` heading** -- title `Tracks`, subtitle `43 Results`, hint `list`
-- entered, level 1, count 43, **43 of 43 items hint `action_list`**, first
three `London Song` / `Delete` / `iPod Touch`.

**The first track item**, `London Song` (subtitle `Ninajirachi`, hint
`action_list`), browsed, **level 2, count 1, and the ONE item is the track
again** with hint `action_list`. That item browsed in turn gives **level 3,
`list.hint` = `action_list`, count 4, and 4 of 4 items hint `action`**:

| # | title | hint | subtitle |
| --- | --- | --- | --- |
| 0 | **`Play Now`** | `action` | null |
| 1 | `Add Next` | `action` | null |
| 2 | `Queue` | `action` | null |
| 3 | `Start Radio` | `action` | null |

**None of those four was browsed.** They are the record of what the core offers,
and taking any of them is the play.

**TWO SHAPES, AND THE HINT IS A PROPERTY OF THE CATEGORY, NOT THE ITEM.** 43 of
43 under `Albums` are `list` and 43 of 43 under `Tracks` are `action_list`, in
all three runs. **And entering a search result costs ONE EXTRA LEVEL that no
design read predicted**: the level-2 page repeats the item you just entered
rather than showing its contents, so the actions live at level 3 for a track,
and an album is still a `list` when the walk has already descended twice.

### 2.8 THE VERDICT: `play_key`'S EXPECTATION MATCHES THE TRACK SHAPE AND NOT THE ALBUM SHAPE

Section 2.4 said the hint test could not be judged until the shape was known.
It is known. Reading `RoonAdapter.play_key` (by symbol,
`brain/src/brain/integrations/roon.py`, live blob `d7901426`, byte-identical in
`origin/main`'s `2b4812c0`) against the three runs, level by level:

**A TRACK KEY: THE EXPECTATION IS CORRECT, AND IT WOULD PLAY.** `play_key`
browses the key, loads, and takes `first` = the repeated track item, hint
`action_list`. Its `action_list` branch then browses that item and loads, and
`first` is `Play Now` with hint `action`, so the final
`api.browse_browse({**opts, "item_key": first["item_key"]})` lands exactly on
`Play Now`. The extra level 2.7 found is absorbed by that branch without a
change. **UNVERIFIED IN PRODUCTION, and the denominator says why: 0 of 10
`roon_play` rows all-time (section 1.4) ever reached the hint test at all.** The
claim here is "the levels line up", read off three recorded pages -- not "it
plays", which only a real `roon_play` on a track key can say.

**AN ALBUM KEY: THE EXPECTATION DOES NOT MATCH, AND THIS IS RYAN'S CASE.**
`first` is the repeated album item with hint **`list`**, which is neither
`action_list` nor `action`, so `play_key` falls to its last guard and raises

```
LookupError: 'search:4:29:0' is not playable here: the core offered
             'I Love My Computer' with hint 'list'
```

**That is the brief's second candidate, "not playable here", and his two key
calls were album keys** -- rows 1033 and 1034, `search:4:29:0` and
`search:4:29:1`, off row 1032's `type: "album"` answer (section 1.1). **So on a
healthy socket he would still have got no music tonight**, with a different and
much more legible refusal. The socket fault (section 1.2) masked the album
fault by failing one level earlier, and **both are load-bearing**: fixing only
the socket leaves album keys unplayable, and fixing only the walk leaves every
call in a down window answering `library`.

**AND THE REFUSAL IS CORRECT BEHAVIOUR, WHICH IS WHY THE FIX IS NOT TO RELAX
IT.** `play_key`'s own comment says an unexpected hint is "a LIST, and browsing
it would silently navigate instead of playing". It is right: browsing
`I Love My Computer` navigates, as 2.7 measured. What is missing is not a
looser hint test but **one more descent for the album shape**, and that level
is ABSENT from this record (2.10).

For step 3's "actions chosen by TITLE, `Play Now` first": the titles are
`Play Now`, `Add Next`, `Queue`, `Start Radio`, and `Play Now` is at index 0 in
all three runs -- so the position would work today and the title is still the
thing to match, because a position that happens to be right is the fault 221
removed from the zone pick.

### 2.9 THE PROBE IS NOW A REAL CONTROL, AND THE FLAP IS THE BRAIN'S OWN CLIENT

The walk gives the control section 1.2 could not have. Same box, same core, same
minutes, same `roonapi` 0.1.6 under the same `install_keepalive_fix` patched
socket class, two different long-lived clients:

- **The brain**, 06:40:48Z to 06:44:39Z: **91 `Session unexpectedly
  disconnected!` cycles** (~23.6/min).
- **The probes**, same window, runs 1 and 2 inside it: **0 flap or not-ready
  lines out of 38 journal lines** (21 + 17), and `browse_answered` /
  `load_answered` true on every call of runs 2 and 3.

A subject provably alive beside a zero: the probes were doing real browses on
the same core at 50 ms a page while the brain's socket was dropping every ~2.5 s.
**So the flap is not Ryan's core and not the network; it is the brain's
long-lived client.** The brain's count re-read at 06:46:44Z is **1,002 cycles
since the 05:15:34Z start**, up from 364 at 06:13:14Z -- **638 more in 33.5
minutes, ~19/min, still accelerating.** That is a live and worsening fault on
the robot's music link, it is 33.5 minutes worse than when section 1.2 was
written, and no restart was taken by this task.

### 2.10 WHAT IS STILL ABSENT, AND EXACTLY WHAT A FURTHER READ MUST CAPTURE

**ABSENT, not zero and not empty: everything below an album's level-2 `list`.**
The walk descends only an `action_list`, so when `album_2_first_item` came back
`hint: "list"` it stopped, in all three runs, by design and by the hard line.
`action_titles` and `action_hints` are therefore `null` on the album walk -- the
core was never asked.

**The two sources the relay offered are SUFFICIENT for the verdict in 2.8 and a
fourth run is not needed for it**: three independent registrations agree item
for item, one of them (run 3) is a clean single run with 0 retries and every
browse and load answered. Nothing about the album-versus-track verdict rests on
the destroyed file.

**What a further read must capture, if the planning session wants albums
playable** -- one click is already spent and the extension stays enabled (2.6),
so this is cheap:

1. Browse the album's level-2 repeated item (`I Love My Computer`, hint `list`)
   and load **level 3**: every item's title, subtitle and hint. The question is
   whether level 3 holds the album's tracks, an `action_list`, or both.
2. If an `action_list` appears at level 3, browse it and load **level 4**: the
   action titles and hints. **Stop there.** Same hard line, same
   `_browse_guard`: no item with hint `action` is browsed.
3. If level 3 is tracks only, record the first track's hint, because an album
   may be playable only through a track, which is a design answer and not a
   walk fix.

That is a two-line change to `do_walk` in the committed probe (descend a `list`
once more under the album arm) and it is a read, not a build.

### 2.11 Gates, mode and route for the walk's own commit

`tools/receipt_mode.py` over this commit's four paths printed, verbatim:

```
mode: LIGHT
reason: LIGHT: no perception path, no replay-marked test, no shared test infrastructure, and nothing collected only by test-overlay
span: 4 path(s) (given on the command line)
```

**DOCS-ONLY AGAIN, BY THE COMMIT'S PATHS**: one file under `docs/results/` and
three under `bench/290/gx10-1/`. No code, no `tools/`, no `tests/`, no shared
infrastructure, and `bench/290/gx10-1/probe_play_walk.py` is UNCHANGED from
`4b5b99ea` -- the fix named in fault 4 is deliberately not in this span. So
gx10-2 can absorb this move of origin with `--push-docs-union` inside their
open `gates247` window rather than re-arming.

`make lint` 3 of 3 clean from the worktree after staging; the three new
`bench/` artefacts are outside both lints' population for the reason given in
section 2.5, and they are data rather than code.

### 2.12 CORRECTION, 07:37Z: THE BRAIN RESTARTED AT 06:44:57Z AND THE FLAP RAMP RESET

Appended after `4673c33a` landed, because the correction is to a window I
published rather than to a value.

**THERE ARE TWO `brain_started` ROWS TODAY, NOT ONE**, and section 1.2's census
named only the first: ledger ids 3117334 at **05:15:36.210Z** and 3134429 at
**06:44:57.126Z** (`source='gateway'`, `$.event='brain_started'`, 2 of 2 since
05:00Z). I read "1 of 1 such row since 05:00Z" at 06:05Z and did not re-read it
before quoting a window that had since grown a second child. Not caused by this
task: no restart was taken here, and who took it is not measured.

So **section 2.9's "1,002 cycles since the 05:15:34Z start", re-read at
06:46:44Z, spans a restart.** Split at the boundary:

| child | window | cycles | first flap | cadence |
| --- | --- | --- | --- | --- |
| A | 05:15:36Z to 06:44:57Z (89 min) | **1,002** | 05:30:00.027 (14 m 26 s in) | 3/min ramping to ~24/min; last 06:44:52.278, 5 s before the restart |
| B | 06:44:57Z to 07:37:14Z (52 min) | **83** | **07:07:31.729 (22 m 35 s in)** | flat **3/min** for the last 12 minutes |

**THE VALUE 1,002 SURVIVES AND IS ENTIRELY CHILD A's**, which is luck rather
than care and is said so here: child B's FIRST flap is 07:07:31.729Z, so there
were zero in child B before the 06:46:44Z read. Section 2.9's figure is right
about the number and was wrong about its subject being one child; the 91-vs-0
probe control in 2.9 is unaffected, because its window (06:40:48Z to 06:44:39Z)
closed 18 s before the restart.

**AND THE RESTART IS THE MITIGATION, WHICH THE RECORD ALREADY SAID.** A fresh
child flaps not at all for 14 to 22 minutes, then settles at 3 per minute --
one per `roonapi`'s own "reconnect in 20s" -- and then accumulates, reaching
~24/min after 89 minutes. `docs/CURRENT.md` records the same shape on
2026-10-24: flapping at 3.3 s intervals, "0 flaps in the first 7 minutes after"
the restart. **So this is a leak that a restart empties and that refills**, and
the growth is sockets accumulating rather than a worsening core. Child B at
3/min is the base rate, not health: 3 reconnects a minute still means a browse
landing in a down window costs two abandoned 2.5 s polls, which is section
1.2's mechanism at a lower duty cycle.

**WHAT THIS CHANGES FOR STEP 3:** nothing in the verdict of 2.8, and one thing
in the framing. "Still accelerating" was true of child A and is NOT true of
child B as measured. The fault is recurrent and restart-cleared, so the walk fix
must be correct on a socket that drops every 20 seconds -- which is the
`_load_page`/`answered` repair of section 1.3, not a hope that the socket is up.

## 3. Faults of my own, in these two steps

1. **A blind control reported as a zero.** Section 1.6: `source='body'` holds
   no rows at all and I queried `body.speaker` there, getting a 0 that meant
   ABSENT. Caught by censusing `source` before quoting the figure, which is
   what should have come first. The published sentence does not rest on it.
2. **I began by trusting a relayed premise about Ryan.** The task as handed to
   me asserted he was asleep with a 01:59:48Z last turn. He had spoken four
   minutes before I started. Nothing I did depended on it -- the hard line
   holds whether he is awake or not -- but a premise about a person is checked
   against the store before it frames a reading, and section 1.0 is where that
   check should always have been.
3. **The attribution in section 1.3 for row 1029 is from latency and an
   offered list, not from a page I read**, and it is labelled as such in the
   sentence rather than in a footnote. The row that proves it is one with
   `_load_page`'s `answered` flag reaching the refusal, and that row does not
   exist yet.
4. **MY PROBE WRITES A CONSTANT FILENAME INSIDE `--out`, AND THAT IS WHAT
   DESTROYED RUN 1's RECORD** (section 2.6). The script takes an output
   DIRECTORY and then writes `probe_play_walk.json` into it unconditionally, so
   three runs pointed at one directory left one file, and the 48,006-byte
   artefact of the only 8-browse run is gone. The relay pointed all three at the
   same directory, but **the destroying line is mine**: a bench writer that
   cannot be run twice without losing the first answer is the shared-generic-
   filename fault with a clock on it, and the rule against it is one I carry.
   The cure is in the writer, not in the operator's care: the basename should
   carry the run's own stamp or pid, or the write should refuse an existing path
   -- `open(..., "x")` -- so a second run fails loudly instead of succeeding
   quietly over the first. **Not changed in this commit**, because the span is
   docs-only by instruction and `bench/290/gx10-1/probe_play_walk.py` is already
   on origin as the file that produced these three runs; it is named here so the
   next probe inherits the fix rather than the fault.
5. **MY BOUNDED WAITER ON THE PUSH HOLD READ A RENAME AS AN ABSENCE, WHICH IS
   RESULTS 287's FAULT 5 REPEATED ON THIS BOX WITHIN A DAY.** It polled
   `refs/push-take/receipt-gx10-2-` and printed **`TAKE CLEARED at
   2026-10-26T07:33:29Z`** -- but gx10-2's receipt had come back green and
   RENAMED its ref to `refs/push-take/receipt-done-gx10-2-1793001216`, which
   that pattern does not match. **The hold was still on**, for 1,172 s more to
   07:53:36Z, and `tools/push_gate.sh --push-docs` refused with exit 14 and the
   real state printed: "the other box's receipt came back GREEN and holds origin
   for its push". **The gate caught it; the instrument should have.** Results
   287 section 8.1 fault 5 is the identical fault with the box names reversed --
   gx10-2's waiter matched `receipt-gx10-1-*` and missed `receipt-done-gx10-1-`
   on 2026-10-26 at 05:07Z -- and that entry already names the cure, "an exit
   that does not depend on a name". **My first waiter had the cure available in
   the record and did not use it**, which is worse than inventing the fault. The
   re-armed one matches `refs/push-take/` and requires the count to be ZERO, so
   no rename under that namespace can satisfy it. And the decision after the
   refusal was to WAIT rather than cross: a docs push can be retaken for
   nothing and a green receipt cannot, which is the gate's own printed reason,
   and the earlier crossing (section 2.5) was against an ARMED receipt under
   gx10-2's own unblocks-held-work clause, not against a green one holding for
   its push.
6. **I QUOTED A WINDOW WHOSE BOUNDARY HAD MOVED SINCE I CENSUSED IT** (section
   2.12). At 06:05Z I read "1 of 1 `brain_started` row since 05:00Z" and then,
   41 minutes later, published "1,002 cycles since the 05:15:34Z start" -- by
   which time a second `brain_started` existed at 06:44:57Z and the window
   spanned two children. The value happened to be child A's entire total,
   because child B's first flap came at 07:07:31Z, so the number was right by
   luck and the sentence was wrong about its subject. **A count's window is
   re-derived at the moment of quoting it, not when it was first bounded** --
   and a per-boot question is bounded on BOTH sides, which this one was not.
   Caught by re-reading `brain_started` before putting the figure in a hand-back.
7. **I kept a heading that had become false rather than correcting it in
   place**, and said so in the first line under it (the UNBLOCKED note at the
   step 2 heading). That is the convention for a record a later landing moves
   past, and it is recorded as a choice rather than left for a reader to notice:
   sections 2.1 to 2.5 describe a refusal that was real at 06:12Z and is no
   longer the state of the world.
