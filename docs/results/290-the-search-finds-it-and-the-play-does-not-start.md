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

## gx10-1, step 2: the read-only walk -- BLOCKED AT THE PROBE EXTENSION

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
