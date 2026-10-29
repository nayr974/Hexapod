# Results 290: the search finds it and the play does not start

Brief: `docs/tasks/290-the-search-finds-it-and-the-play-does-not-start.md`.
Serves `docs/architecture/personality.md` section 9 (the hands: the Roon tools).
Boxes: gx10-1, steps 1, 2 and 2b, 2026-10-26, that box's clock (`Etc/UTC`);
**gx10-2, step 3, 2026-10-29, section 4 below, this box's clock
(`America/Vancouver`, UTC where a stamp appears).**

**THE `no-row-moved:` FIELD IS WITHDRAWN BY STEP 3, DELIBERATELY AND NOT BY
OVERSIGHT.** It was correct for steps 1, 2 and 2b: a read and a record only,
no faculty changed, section 9's Roon row already reading LIVE for the SEARCH
which is what 286 landed, and the play a separate claim no row had ever
asserted. Step 2b held to it too -- it took a RULED exception on the quiet
gate's clause 2 and restarted the brain, which put 287 in force; no faculty
changed and the flap it was aimed at came back (section 2.12 asks who took
that restart; section 2b.6 answers). **Step 3 is a BUILD and it moves the
row**, so the field is removed rather than left standing over a landing it is
false about: the exemption is a property of the FILE, and a field that was
true when it was written is the shape results 274 was caught by. The row and
what moved are in section 4.8.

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

### 1.2a STEP 2b: THE FLAP'S SHAPE BEFORE THE RESTART, AND THE ROOT CAUSE

The planning session's step 2b (2026-10-26 06:2xZ) asks for the shape FIRST,
because the restart is also the instrument that destroys it. Every figure in
this section is MEASURED BY THIS AGENT on gx10-1, from
`~/.local/state/hexapod/log/brain.log`, **from the LOG and not from the
process**, by `bench/290/gx10-1/flap_shape.py` and
`bench/290/gx10-1/watchers.py` (run from this agent's own scratch dir, marker
line in each; copied into `bench/` unedited, see 2b.5).

**THE DE-DUP SELECTOR, BECAUSE EVERY roonapi LINE IS WRITTEN TWICE.** The
brain's logging emits each roonapi record under two handlers -- a
`WARNING  roonapisocket -- ...` form and a `WARNING roonapi: ... ` form -- so a
naive pattern doubles every count. The three patterns below all select the
`roonapi: ` form, one line per event, and the script prints its own complement:
the ONLY other `roonapi: ` lines in the whole 5,8xx,xxx-byte file are the 8
`Connection is not (yet) ready!` of section 1.2, one `Error while parsing
message`, one `on_error [Errno 104] Connection reset by peer` and one
`Exception trying to play media`. Nothing in the complement is a cycle line.

**THE COUNTS**, read at 06:32:22.034Z (last event in the file; wall
06:32:28.979Z, this box's clock, `Etc/UTC`), bounded at the 05:15:34Z brain
start, with the unbounded control beside each:

| pattern (the `roonapi: ` form) | since 05:15:34Z | all-time in this file |
| --- | --- | --- |
| `on_error Connection to remote host was lost.` | 717 | 5,149 |
| `Session unexpectedly disconnected!` | **717** | 5,150 |
| `Socket connection lost! Will try to reconnect in 20s` | 717 | 5,150 |

All three are equal, which is what one complete cycle per socket death looks
like. Section 1.2 read **364** at 06:13:10.972Z; this read is **717** at
06:32:22.034Z. **+353 cycles in 19.2 minutes, so it is still running and it is
not decaying.** The file opens at 03:31:56.413Z, so the all-time column is the
PREVIOUS child's flap plus this one, not a wider window on this child.

**THE LAST 60 SECONDS OF CYCLE LINES**, window
`[06:31:22.034Z, 06:32:22.034Z]`: **23, 23 and 23** of the three lines -- so
**23 cycles per minute**. The consecutive gaps between `Session unexpectedly
disconnected!` events inside that window, in seconds:

```
3.027 1.999 1.748 0.589 0.773 4.689 6.122 3.615 2.447 3.025 0.005 1.741
0.590 4.775 6.682 2.125 3.618 2.442 1.030 0.001 1.742 4.584
```

**That is not one 3.3 s cadence**, which is how section 1.2 and
`docs/CURRENT.md`'s queue item 4 both read it (18/min, "one every 3.33 s").
Two gaps are under 5 ms and two are over 6.6 s. The series is the
INTERLEAVING of several independent reconnect loops, and the mean gap is an
artefact of how many there are.

**THE RECONNECT INTERVAL IS 21.02 s PER SOCKET, NOT THE 20 s THE MESSAGE
CLAIMS.** Pairing each `Will try to reconnect in 20s` at T with the first
`Session unexpectedly disconnected!` at or after T+20.5 s, over the last 30
pairs: min **21.014 s**, median **21.018 s**, max **21.037 s**. The library's
own loop is `while ... count < 21: count += 1; time.sleep(1)` and only then
`_server_setup` (`roonapi/roonapi.py:1003-1013`, installed roonapi **0.1.6**,
sha256 `d2a280c0...`), so the 21 s IS THE SLEEP and **the socket built after it
lives 14 to 37 ms**: every reconnect attempt dies almost instantly. A 23 ms
spread over 30 pairs is also what says the pairing is self-pairing rather than
a cross-loop coincidence -- with 8 loops at a 2.6 s mean spacing, a random
"next event after T+20.5" would scatter across `[20.5, 23.3]`, not cluster in
a 23 ms band.

**HOW MANY SOCKETS ARE RECONNECTING AT ONCE: EIGHT.** The instrument is exact
rather than a rate, and it is the library's own shape:
`RoonApi._socket_watcher` logs `Will try to reconnect in 20s` **exactly once
per cycle**, so the number of those lines inside ONE 21.0 s period IS the
number of live reconnect loops. Sampled every 300 s from the first cycle
(`bench/290/gx10-1/watchers.py`, n=743 lines since the boot at the 06:33:37Z
read):

```
05:30:00Z 1   05:35:00Z 1   05:40:00Z 2   05:45:00Z 2   05:50:00Z 3
05:55:00Z 2   06:00:00Z 5   06:05:00Z 5   06:10:00Z 6   06:15:00Z 6
06:20:00Z 7   06:25:00Z 7   06:30:00Z 8   last full period 06:33:37.308Z: 8
```

**One at 05:30, eight at 06:33: about one new loop every eight minutes, and
none has ever gone away.** 23 cycles/min divided by (60 / 21.02 s) is 8.1,
which is the same figure by a second route. The maximum over the whole file is
**21 loops at 05:09:43.864Z** -- the PREVIOUS child, 6 minutes before the
05:15:34Z restart, so this is not a new shape: it is the same leak further
along, and the restart of 05:15:34Z reset the count to zero and nothing else.
(A 300 s sample whose 21 s window runs past the end of the file reads LOW; the
`06:30:00Z 8` row is a full window and the "last full period" row is computed
backwards from the last event for that reason.)

**THE ROOT CAUSE, FOUND HERE AND NOT FIXED HERE** (the planning session routed
it to a brief of its own; nothing in the Roon integration was changed by this
step). It is a leak of clients, not a sick socket:

1. `roonapi.RoonApi.__init__` starts **one** `_socket_watcher` thread per
   client (`roonapi/roonapi.py:816-818`, `daemon = True`) and **nothing ever
   stops it**: `_exit` is set only by `RoonApi.stop()`, and no caller under
   `brain/` calls `stop()` (searched by symbol across `brain/src`). A client
   that is dropped on the floor keeps reconnecting for the life of the process.
2. `brain/src/brain/integrations/roon.py` builds a **NEW `RoonAdapter` on every
   call** at both of its construction sites -- `_family()`, the integration's
   family builder, whose own docstring says "the family builder runs on every
   probe", and the scrobbler's `source()` -- each `built = adapter or
   RoonAdapter(host, port, token)`. Cited BY SYMBOL because the file is under
   concurrent edit; the live child is running blob `d7901426`.
   `RoonAdapter.connect()` then builds that adapter's own `RoonApi`.
3. So **the cycle rate is a COUNT of how many `RoonAdapter`s this child has
   ever built.** 1 at 05:30, 8 at 06:33.

**CORRECTION TO SECTION 1.2, WHICH IS MINE TO MAKE AND IS NOT A RE-READING.**
That section says: "The brain builds ONE client and caches it
(`RoonAdapter.connect`, by symbol ...), so the growing rate is not new clients
from our side." **REFUTED.** `connect()` caches per-ADAPTER, and the ADAPTER is
what is rebuilt per call; the sentence read the right line and drew a
conclusion about the wrong scope. The growing rate IS new clients from our
side, and the growth curve above is the evidence the earlier read did not have.

**AND 287 DOES NOT TOUCH IT.** `git diff c4550656 4b5b99ea --
brain/src/brain/integrations/roon.py` is 484 insertions and 23 deletions, and
both construction sites survive it unchanged (`built = adapter or
RoonAdapter(host, port, token)` at `4b5b99ea:...roon.py:1336` and `:1814`).
**Publishing 287 therefore cannot stop this flap**, which is the one thing a
reader of this file would most want to assume.

**ONE THING THIS SECTION DOES NOT RESOLVE, NAMED RATHER THAN SMOOTHED.** Every
reconnect measured here dies in under 40 ms, yet row 1032 was answered by the
core in 718 ms at 05:59:00Z. So at least one socket was genuinely connected
then. Whether a freshly built adapter gets one good connection before it joins
the flap is UNMEASURED here -- `on_open` and `Connection with roon websockets
(re)created.` are both `DEBUG` in the installed library and this box logs at
INFO, so the log cannot answer it. It goes to the root-cause brief.

### 1.2b THE KEEPALIVE FIX'S CLASS **IS** THE INSTALLED ONE, AND IT IS THE WRONG FAULT FAMILY FOR TONIGHT

The planning session asked this as a question about the installed code, so it
is answered from the installed code and the blobs are named.

**THE SEAM IS CORRECT, CHECKED AT THE LIBRARY RATHER THAN AT OUR COMMENT.**
`install_keepalive_fix` (by symbol, `brain/src/brain/integrations/roon.py`,
live blob **`d7901426`** = the code the 05:15:34Z child is running) rebinds the
MODULE attribute `roonapi.roonapi.RoonApiWebSocket`. The installed library binds
that name at `roonapi/roonapi.py:15` (`from .roonapisocket import
RoonApiWebSocket`) and resolves it at CALL time inside `_server_setup`
(`self._roonsocket = RoonApiWebSocket(ws_address)`, `:842`) -- the same
`_server_setup` the reconnect loop calls. So every socket the reconnect path
builds is `KeepaliveSafeRoonSocket`, which is exactly what 222's docstring
claims and what the instance-level fix would not have done. Installed versions
are **roonapi 0.1.6** (sha256 `d2a280c0...` for `roonapi.py`, `d521937b...` for
`roonapisocket.py`) and **websocket-client 1.9.2**, which are the two values
`ROON_API_MEASURED` and `ROON_WS_CLIENT_MEASURED` declare MEASURED in our own
file -- so the version range the fix was derived for is the one on disk. The
0.49 shim the subclass exists to remove is still present at
`roonapi/roonapisocket.py:122-126` (`if not message: message = w_socket`), so
the override still has a line to override.

**AND IT WAS INSTALLED, BY THE ONLY NEGATIVE CONTROL THERE IS.** The installer
emits `roon: no RoonApiWebSocket to wrap; keepalive fix NOT installed` or
`roon: the keepalive fix could not be installed:` on every failure path and
never raises. **0 of 30,500 roonapi-bearing lines** in this file carry either
string. That zero is a reading and not a blind one: the same file holds 5,150
other roonapi lines, so the subject is provably alive in it.

**BUT THE CLASS INSTALLED IS NOT THE CLASS OF FAULT THAT IS FLAPPING.** 222's
fault signature is `AttributeError: 'WebSocketApp' object has no attribute
'decode'` on an empty frame. **0 of 30,500** such lines, all-time in this file.
Tonight's cycle is `on_error Connection to remote host was lost.` --
`run_forever` returning because the REMOTE end closed, which is a different
mechanism at a different layer. **222's fix is in force and irrelevant to this
flap**, and the recurrence in `docs/CURRENT.md`'s queue item 4 is the leak of
section 1.2a, not a regression of 222.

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

## gx10-1, step 2b: the gate refused, the ruling was checked, and the restart was taken

**THIS HEADING WAS CORRECTED RATHER THAN KEPT.** It read "THE GATE IS SHUT
AND NO RESTART WAS TAKEN", true at 06:31:34Z and not the state of the
world: 2b.1 to 2b.4 are that refusal, 2b.6 the ruled exception and the
restart, 2b.7 the after-read. A heading is the first thing a reader
believes, so this one names the whole arc.

### 2b.1 The publish was armed and the gate refused it, in that order

`git diff --name-only HEAD origin/main` over the live tree, by top two path
elements, decided that an ff WAS owed before any restart: `3 brain/src`,
`3 tests/rules`, plus docs and `bench/`. So the live tree was fast-forwarded
first -- **`git pull --ff-only`, `c4550656` -> `4b5b99ea`, 19 files, clean
before and after (`git status --porcelain` 0 lines both times)** -- and the
`.pth` instrument is **5 of 5 identical** before and after
(`_editable_impl_body/brain/mind/perception.pth` and `_virtualenv.pth`; no
`uv run` was issued by this step, so nothing could have moved them, and the
count is printed rather than assumed). `make units-install` is a NO-OP for
this span: no `deploy/` path moved.

**THE SPAN AND THE NAMES, which is what the step line owes.** `c4550656..4b5b99ea`,
**three code paths, all 287's**:

- `brain/src/brain/integrations/roon.py` (+484/-23): `read_twice` inside
  `_load_page` -- one retry on roonapi's abandoned poll, kept OFF `play_key`'s
  action browse -- and `roon_browse`, the seventh tool, read-only.
- `brain/src/brain/row_keys.py` and `brain/src/brain/tools/registry.py`: the
  new tool's row key and its registration.

**THE GATE, AND THE RESTART CHAINED TO IT IN ONE STATEMENT**, run from the
live tree at `4b5b99ea` with `git status` in the same call, as CLAUDE.md
requires whenever an agent is live in the tree
(`bench/290/gx10-1/gate_restart_gx10-1.txt` is the whole output):

```
test -z "$(git status --porcelain)" \
  && .venv/bin/python3 tools/quiet_gate.py --window-seconds 900 \
  && systemctl --user restart brain.service
```

Taken **2026-10-26T06:31:34.144Z**. Chained exit **1**. The gate's own last
line is `GATE SHUT   (exit 1)`, so `systemctl` was never reached: the verdict
and the action are the same statement, and the action did not happen.

**THE SHUT CLAUSE, verbatim in its own words:**

```
CLAUSE 2  SHUT    no engine-side ERROR run since the engine last began serving
            serve line: ABSENT (bounded on StartedAt)  [docker logs qwen38-flash]
            bound       2026-10-26T04:57:55.290Z  (StartedAt (serve line ABSENT); ...)
            engine-side ERROR runs since serve: 2  (ERROR rows since serve 2 of 246 all-time)
            breakdown (class names and counts, never the text): {'ENGINE-SIDE TierUnavailable (tier a)': 2}
```

Clauses 1, 3, 4 and 5 were OPEN: 0 non-terminal runs in the 900 s window (0 of
16,889 `runs` rows all-time fell in it), Tier A answered `/v1/models` **200**
at `127.0.0.1:18300` read from its own argv, STT and TTS both answered **401**
(keyed, which is the pass), and clause 5 printed **COURTESY WAIVED (0 s)** with
his quiet **1,989.4 s** measured beside it -- his standing ruling of
2026-10-03, working exactly as it should: the gate measured his conversation
and did not wait on it.

**NO RESTART WAS TAKEN AND NONE WAS ATTEMPTED BY ANY OTHER ROUTE.** The brain
unit is untouched: `ExecMainStartTimestamp=Mon 2026-10-26 05:15:34 UTC` and
child pid **1002345** are the same before the gate and after it (read at
06:32:14.548Z). The instruction this step was given is explicit -- a SHUT gate
is reported and not restarted past -- and the gate was not re-run with a
different bound to look for a greener answer, which would be shopping for a
verdict rather than reading one.

### 2b.2 What the two ERROR runs are, read because the report is owed a cause

Read-only from the store (`mode=ro`), the clause's own SQL with its own bound:

| id | ts (Z) | run_id | error |
| --- | --- | --- | --- |
| 16872 | 05:05:53.632 | `r0b1f05db9d85` | `TierUnavailable: tier a is not answering: ConnectError('All connection attempts failed')` |
| 16874 | 05:05:54.211 | `re6c3d352e49c` | same |

**Both are 05:05Z, which is 9 m 41 s BEFORE the 05:15:34Z brain start and
85 minutes before the gate.** The container's `StartedAt` is 04:57:55.290Z and
a vLLM load on this box takes minutes, so these two are the engine's own
startup window -- Tier A was not up yet. Clause 3 in the SAME call says the
engine answers 200 now.

**THE CLAUSE IS RIGHT TO BE SHUT ANYWAY, AND THIS IS NOT A WAVE-OFF.** The
clause's bound is `StartedAt` only because the serve line is ABSENT, and the
gate says in its own output why that is not a quiet engine: *"`--since` IS
CONTRADICTED on this container (0 entries over a window the tail read entries
inside), so an ABSENT serve line here is UNMEASURED, not a quiet engine"*. An
UNMEASURED serve line is what widens the bound back past the brain's own boot;
with a serve line the bound would start after the load and these two rows
would fall outside it. **A receipt may wave off its own DIAGNOSTIC and never
an ASSERTION INSIDE A GATE** (CLAUDE.md), so this agent records the reading and
stops. Deciding whether clause 2 should fall back to the brain's own start, or
whether `docker logs --since` on `qwen38-flash` is itself the defect, is the
planning session's and not a worker's -- and either way it is a second brief,
not a line in this one.

### 2b.3 THE LIVE CONDITION AS OF THE 06:31:34Z REFUSAL -- **SUPERSEDED BY 2b.6**

Kept as written because it was true of the 06:31:34Z reading and the
reading happened; the planning session ruled clause 2 an explained
exception at 06:4xZ and the restart WAS then taken, which section 2b.6
records. Every "not in force" and "unreachable" below is answered there.

- **287 is on disk in the live tree and NOT in force.** The in-force
  instrument: `brain/src/brain/integrations/roon.py` source mtime is now
  **2026-10-26 06:31:12.498Z** (the pull) while its
  `__pycache__/roon.cpython-312.pyc` is **01:43:26.525Z** -- the `.pyc` is now
  OLDER than its source, and older than the 05:15:34Z child, so the child is
  running the pre-pull bytes. That those bytes are blob `d7901426` is a fact
  about the tree and not an inference: the live tree was clean at `c4550656`
  in the call before the pull, and the pull is the only thing that has
  rewritten that file since.
- **THE CONSEQUENCE, WHICH IS A HAZARD AND NOT A DETAIL: the next brain start
  by ANY route now carries 287.** `brain.service` is `Restart=always`, and
  THE PULL IS THE PUBLISH (CLAUDE.md) -- the restart is only the trigger. A
  crash, a reboot, or another session's gated restart will put 287 live
  without 287's own publish read. Whoever takes the next brain restart on
  gx10-1 owns 287's step line.
- **The flap is still running and the restart that would have cleared it did
  not happen.** 743 cycles and 8 reconnect loops at 06:33:37Z.
- **Step 3 of step 2b is NOT OWED-BUT-MISSING, it is UNREACHABLE:** the +15
  and +30 minute cycle counts after the restart cannot exist, because there is
  no new boot to count them from. They are ABSENT, not zero. The 05:15Z boot's
  own figures that they were to be printed against are **2 cycles by +15:00**
  (the first was 05:30:00.027Z, +14.43 min, so two fall inside the first
  fifteen minutes -- section 2b.7 corrects the "0" this line first carried),
  60 by +30:00, then 364 by 06:13Z and 717 by 06:32Z.

### 2b.4 What step 2b owed at the refusal -- **SUPERSEDED BY 2b.6 AND 2b.7**

1. **A ruling on clause 2** from the planning session, or an engine restart
   that moves `StartedAt` past 05:05Z, before the brain restart can be taken
   behind a green gate. Nothing else blocks it.
2. **The root-cause brief for the client leak** (section 1.2a): a `RoonApi`
   per family build, never stopped. A restart only resets the counter, which
   is what 05:15:34Z did and why queue item 4 came back.
3. **"Hexapod probe" is still off in Roon Settings -> Extensions**, so step 2's
   walk is still blocked exactly as section 2.3 left it -- one click and the
   command in section 2.4 runs as committed. Nothing in step 2b changed that.

### 2b.5 Gates, mode, route and push

`tools/receipt_mode.py --paths` over this step's four paths
(`bench/290/gx10-1/flap_shape.py`, `bench/290/gx10-1/watchers.py`,
`bench/290/gx10-1/gate_restart_gx10-1.txt`,
`docs/results/290-the-search-finds-it-and-the-play-does-not-start.md`) printed
its reason line verbatim into the commit; **the commit is DOCS-ONLY by its
paths** -- every one is under `bench/` or `docs/` -- so CLAUDE.md's docs-only
route governs: `make lint` on the union plus `tools/union_check.py` exiting
zero, which `tools/push_gate.sh --push-docs` runs and chains the push on. **No
code, no `tools/`, no `tests/` path is in this span**, which matters tonight:
gx10-2 has receipt `gates247` open on tree `af689493` due 07:51:36Z, and a
docs-only move of origin is absorbable by their `--push-docs-union` with no
re-arm.

`make lint` is **3 of 3 clean** from the worktree `/home/ryan/b290b/wt`
(created at `4b5b99ea` for this step), run after the commit so the new files
were in the tracked population and with `UV_PROJECT_ENVIRONMENT` set to the
live venv and `UV_NO_SYNC=1`: `ruff check .` all passed; shadow-lint **681**
tracked files clean, 2 lines carrying an ignore (unchanged by this commit,
which is the expected reading -- see below); record-check clean over 115
briefs and 106 results files numbered 176+, 50 audit rows. Bare exit **0**.
`tools/push_gate.sh --prepare` printed `incoming paths (0)` with origin/main
at `4b5b99ea` and the merge-base equal to it, and the outgoing span is this
one commit.

**THE PUSH: REFUSED TWICE BY THE HOLD, THEN TAKEN WHEN THE HOLD CLEARED.**
The sequence, because a push that waited is a fact about the protocol working:

1. **06:4xZ, exit 14.** `refs/push-take/receipt-gx10-2-1793001216` on tree
   `af689493`, expiring 07:53:36Z. Held, not crossed.
2. **07:34:47Z**, told the hold had released, this agent **re-read the refs at
   origin itself** rather than taking the relay's word: TWO refs present, not
   zero -- `gx10-2-1793000984` and `receipt-done-gx10-2-1793001216` -- against
   a 9-ref control, so an empty list would not have been a broken query.
3. **07:35:0xZ, exit 14 again**, and the gate named a THIRD ref,
   `gx10-2-1793000998`, absent from the read 20 seconds earlier: the take ref
   was MOVING, which is what a live peer push sequence looks like. Still not
   crossed. **A peer's or a coordinator's assertion that a hold has lifted is
   not evidence; the ref at origin is, and the tracked gate reads it.**
4. **07:35:41Z** the take list is EMPTY and `refs/heads/main` has moved
   `4b5b99ea` -> `959d4d1c`: gx10-2 landed 247 and released. `--prepare` then
   rebased this commit onto it, reporting **11 incoming paths, 10 of them
   CODE** (`tools/four_gates.sh`, `tools/window_receipt.sh`, `Makefile`,
   four `tests/`, `tools/precheck.sh`, `tools/span_tests.py`, `.gitignore`).
   That turns off the docs-only route for an INCOMING span under a receipt;
   this step holds no receipt, and `--push-docs` tests the OUTGOING span,
   which is still four paths under `bench/` and `docs/`. Nothing this file
   cites by `file:line` is in the incoming span (the two `roon.py` citations
   are pinned to the `4b5b99ea` blob and `brain/` did not move), so the
   rebase-onto-the-cited-file trap does not fire here -- checked rather than
   assumed.

The landing itself is `git merge-base --is-ancestor HEAD origin/main` after a
fresh fetch, run by the push, and it is reported in this step's DONE line with
the post-rebase hash. **This paragraph does not assert that the push landed**;
a commit cannot witness its own arrival.

**THE SUPERSEDED HOLD NOTE, kept because it was the reading at the time.** `tools/push_gate.sh --push-docs` exited
**14**, `REFUSING: the other box's RECEIPT WINDOW is open`: take
`refs/push-take/receipt-gx10-2-1793001216` on tree `af689493`, expiring
**2026-10-26T07:53:36Z** (4,504 s out at the attempt). The take ref was then
read **at origin** rather than from this box's hold record
(`git ls-remote origin 'refs/push-take/*'` at 06:39:09Z returns that one ref),
so the hold is the other box's live window and not a stale local note. The
gate's own words are that *"a docs push yields to a receipted one, because a
docs push can be retaken for nothing and a receipted one cannot"*, and
CLAUDE.md's receipt hold is ANY push that moves origin and not only a code
push. **`--cross-hold` was NOT used**: its stated case is "the other box said
done by voice and the record was not cleared", which is not this case. So this
step stops at a commit, per CLAUDE.md -- do every part that can be done,
record what was blocked and why, stop. The record is held on branch
**`b290b-step2b-held`** in `/home/ryan/b290b/wt`, so it is a reffed commit and
not an unreffed object with a clock on it; its commit id and receipt tree are
in this step's DONE text, because a commit cannot carry its own hash.
**Nothing in this file is on origin until that push lands**, and whether to
wait for 07:53:36Z or to cross is the planning session's call.

**THE TWO SCRIPTS ARE COMMITTED EXACTLY AS THEY RAN, AND THEY ARE NOT
LINT-CLEAN.** `ruff check bench/290/gx10-1/flap_shape.py
bench/290/gx10-1/watchers.py`, which overrides `bench/`'s
`extend-exclude` by naming the paths, prints **21 errors** (`E401`, `I001`,
`UP017`, `E702`, `E501`). They are not fixed: `bench/` is excluded as "other
tasks' scripts frozen as they ran", `make lint`'s subject therefore does not
include them, and **editing the instrument that produced a published figure to
satisfy a lint the repo never applies is editing the evidence**. The real gate
on these two files is that their output is reproducible from the log, which
the sections above cite line by line; they are linted here to LOOK, and the
21 is recorded rather than quieted.

### 2b.6 THE RULED EXCEPTION, THE PREMISE CHECKED, AND THE RESTART

**THE RULING, relayed by the planning session at 06:4xZ:** clause 2 is an
explained exception -- the two TierUnavailable runs "fell inside 280's
FULL-receipt engine outage (Tier A stopped for the window, back by 05:1xZ) and
are that outage's cost, not a live engine fault". **This agent was told to
verify the premise before acting, and did, because a restart past a red gate
is the one thing this project refuses by default.** Three checks, each one a
stop if it failed:

**(1) THE TWO RUNS ARE INSIDE 280's WINDOW, READ FROM gates280's OWN LOG AND
NOT ASSUMED.** `~/bench-archive/280/gates280.log`, which is the receipt's own
record:

```
2026-10-26T03:34:24.600Z ######## TIER A OUTAGE START
2026-10-26T03:34:26.435Z   stop at 2026-10-26T03:34:24; state exited (... docker stop rc=0 ...); TierA=000 (expect 000)
2026-10-26T04:57:55.266Z docker start qwen38-flash
2026-10-26T05:06:57.356Z   TierA 200 after ~546s; ... last serve line 2026-10-26T05:06:56.590556448Z; this start 2026-10-26T04:57:55.290192328Z
2026-10-26T05:06:57.360Z ######## TIER A OUTAGE END (start_engine rc=0)
2026-10-26T05:06:57.398Z   window [2026-10-26T03:34:24, 2026-10-26T05:06:56]
```

The runs are **05:05:53.632Z** and **05:05:54.211Z**. The window is
`[03:34:24, 05:06:56]`. Both are inside it, **63 seconds before the serve
line**, during the engine's own 546 s load. `docker inspect qwen38-flash`
agrees independently: `FinishedAt=2026-10-26T03:34:26.334Z`,
`StartedAt=2026-10-26T04:57:55.290Z`, `RestartCount=0`.

**AND A SECOND ROUTE SAYS THE SAME THING WITHOUT THE RULING AT ALL**, which is
what makes this an explained exception rather than a waiver. The clause bounds
on the container's `StartedAt` **only because the serve line is UNMEASURED** --
the gate says so in its own output. The serve line EXISTS and gates280 read it
with `--tail 3000`: **05:06:56.590Z**. Bounded there, both rows fall OUTSIDE
and clause 2 is OPEN. So the clause is not reporting an engine fault; it is
reporting the gate's inability to read a line another tool read 100 minutes
earlier. The ruling's premise is correct, and its correction (the ruling said
"back by 05:1xZ"; the serve line is 05:06:56.590Z) does not change the
conclusion.

**(2) CLAUSE 2 IS THE ONLY SHUT CLAUSE**, asserted mechanically in the restart's
own call rather than read by eye: `SHUT=1`, `OPEN=4` over the five clauses,
counted from the gate's verdict lines and with all five printed beside the
count. The one SHUT line is CLAUSE 2.

**(3) NO THIRD TierUnavailable RUN.** `SELECT count(*) FROM runs WHERE
state='ERROR' AND ts > '2026-10-26T06:31:34.144Z'` is **0**, the all-time
control is **246** (unmoved from the 06:31:34Z reading, so the denominator did
not shift either), and the id list is asserted EQUAL to `16872,16874` inside
the chain. The gate's own breakdown string
`{'ENGINE-SIDE TierUnavailable (tier a)': 2}` was asserted character for
character too, so a third run of a different class could not have passed as
these two.

**THE RESTART, AND THE STEP LINE.** The gate was re-run **immediately before**
the restart in one statement, so the verdict quoted is the live one and not the
06:31:34Z one: gate taken **2026-10-26T06:44:54.131Z**, exit **1**, the five
clause lines `OPEN SHUT OPEN OPEN OPEN`. Clause 2's verdict line, verbatim from
that live read:

```
CLAUSE 2  SHUT    no engine-side ERROR run since the engine last began serving
            serve line: ABSENT (bounded on StartedAt)  [docker logs qwen38-flash]
            bound       2026-10-26T04:57:55.290Z  (StartedAt (serve line ABSENT); clause 3 answered 200, so the engine IS serving and a run older than the container cannot be evidence about it)
            engine-side ERROR runs since serve: 2  (ERROR rows since serve 2 of 246 all-time)
            breakdown (class names and counts, never the text): {'ENGINE-SIDE TierUnavailable (tier a)': 2}
```

**THE STEP LINE.** `systemctl --user restart brain.service`, ONE unit (no
`perception/` path moved), issued **2026-10-26T06:44:55.545Z** and returned
**06:44:55.894Z**, on live tree **`4b5b99ea`**, span
**`c4550656..4b5b99ea`**, `git status --porcelain` empty asserted in the same
call, `make units-install` a no-op. **This is a RULED EXCEPTION on CLAUSE 2
ONLY**, on run_ids **`r0b1f05db9d85`** (id 16872) and **`re6c3d352e49c`**
(id 16874), both inside 280's Tier A outage window
**`[2026-10-26T03:34:24, 2026-10-26T05:06:56]`** -- a reasoned crossing, and
the reason is in this file and in the chain's own printed assertions, not only
in a message.

**THE THREE CODE PATHS WENT LIVE, AND 287 IS IN FORCE BY ITS OWN EFFECT, NOT
BY ITS DIFF.**

- New child **1139568** (was 1002345), `ExecMainStartTimestamp=Mon 2026-10-26
  06:44:55 UTC`, `brain_started` ledger id 3134429 at **06:44:57.126Z** (1 of 1
  since the restart).
- The in-force instrument, all three of 287's paths: source mtime
  **06:31:12.498Z** (the pull) and `__pycache__` `.pyc` mtimes
  **06:44:55.948Z** (`row_keys`), **06:44:56.094Z** (`tools/registry`) and
  **06:44:56.178Z** (`integrations/roon`) -- each newer than its SOURCE and
  newer than the child's start, which is the pair the rule asks for.
- **The positive read, from the RUNNING CHILD rather than the tree:**
  `/health` on the brain's own port reports `tools.count` **21** with seven
  `roon_*` names, **`roon_browse` among them** -- 287's new read-only tool,
  which did not exist in the 05:15Z child. `integrations.integrations[roon]`
  reads `reachable: true, registered: true, probes: 1, failures: 0,
  next_probe_s: 600.0, since 2026-10-26T06:44:59.801Z`. (The core's address is
  in that row's `detail` field and is NOT quoted here or anywhere.)
- **AND THAT `next_probe_s: 600.0` IS THE LEAK'S CLOCK, from the child's own
  field:** one integration probe every 600 s, one `_family()` build per probe,
  one `RoonAdapter` and one never-stopped `RoonApi` per build -- which predicts
  a new reconnect loop every 10 minutes against the ~8 minutes section 1.2a
  measured from the log. Independent corroboration of 1.2a's cause, and it is
  brief **292**'s to fix on gx10-2, not this step's.

**THE BOOT'S OWN FIRST ROWS**, bounded by the next `brain_started` (none), the
child's first minute `[06:44:55, 06:45:55)`: **310 stamped lines, 6 WARNING,
0 ERROR, 0 CRITICAL** -- counts, never lines. The six warnings, chased rather
than noted: 2 x `engine verification: engine boot verification unavailable`
and 1 x `boot probes: engine_boot did not land at boot; re-attempting every
120 s` (that is brief **288**, already open and not new), 1 x `mind_propose is
not registered either`, and 2 x the gaze relay stale at **975 ms** against a
400 ms horizon in the first second of the boot, which is perception not having
been restarted (correctly -- one unit).

**A CONFOUND NAMED, AND THEN MEASURED AWAY RATHER THAN ASSUMED.**
`hexapod-290-probe2.service` -- the planning session's step-2 walk, not this
agent's -- was **active and running** as a SECOND Roon client when the restart
was taken: `ExecMainStartTimestamp=Mon 2026-10-26 06:43:40 UTC`, pid 1138870,
`--wait-seconds 420`. **The first thing this agent wrote was that it therefore
overlapped the new child's first 2 to 6 minutes, computed from that
`--wait-seconds` CEILING. That was an inference from a budget, not a reading of
an end, and it was wrong.** Its own record ends it:
`~/bench-archive/290/probe_play_walk.json` mtime **06:44:39.213Z** (47,895
bytes), and the unit read `ActiveState=inactive SubState=dead` at 06:48:38Z.
So probe2 ran **06:43:40Z to 06:44:39Z** and finished **16 seconds BEFORE the
restart at 06:44:55.545Z**: it overlaps **none** of the new child's life, and
the +15 and +30 figures below carry no second-client confound. A ceiling is
what a job may take, never what it took.

**AND THE PROBE IS NOW ENABLED, WHICH WITHDRAWS A LINE THIS FILE ALREADY
PUBLISHED.** Section 2.3 and section 2b.4 both say "Hexapod probe" is off and
that one click unblocks step 2. `~/bench-archive/290/probe_play_walk.json`
(48,006 bytes, mtime 06:43:33Z, against the 561-byte record section 2.3
quotes) reads `registered: true`, `enabled_wait_s: 157.06`,
`utc_started: 2026-10-26T06:40:48Z`, `utc_finished: 2026-10-26T06:43:30Z`,
`browses_issued: 8`, `action_items_browsed: 0`, 2 walks, 7 calls, 0 refusals.
**Ryan clicked Enable and step 2's walk RAN.** Reading that record is the
planning session's step, not this one's; what step 2b owes is only the
withdrawal of its own stale sentence, which this paragraph is.

### 2b.7 THE AFTER-READ: **THE FLAP IS NOT CLEARED. IT CAME BACK AT +22.6 MINUTES**

The watch was bounded, detached and read from its own log, never
`systemctl show`: `systemd-run --user --unit=hexapod-290-flapwatch --collect
--property=WorkingDirectory=/home/ryan`, cgroup asserted
`.../app.slice/hexapod-290-flapwatch.service`, output
`bench/290/gx10-1/flapwatch.sh` writing to this agent's scratch dir and copied
here. It exits on EVERY terminal state -- both marks read, or
`brain.service` leaving `active`, or a hard ceiling at boot+2100 s -- and it
sleeps 20 s between polls rather than spinning. Its terminal line is
`WATCH FINAL (both marks read)`; nothing was redirected to `/dev/null`.

**THE TWO BOOTS SIDE BY SIDE** (`bench/290/gx10-1/baseline_marks.py`, one pass
over `brain.log`, 32,776 roonapi-bearing lines scanned as the control, read at
07:15:23Z; each boot's window closed at the next boot so neither can borrow the
other's lines):

| | +15 min | +30 min | loops at +30 | first cycle |
| --- | --- | --- | --- | --- |
| **05:15:34Z boot** | 2 | **60** | 2 | **+14.43 min** (05:30:00.027Z) |
| **06:44:55Z boot** | **0** | **21** | 1 | **+22.61 min** (07:07:31.729Z) |

**SO THE RESTART DID NOT FIX THE FLAP AND THIS SECTION DOES NOT CLAIM IT DID.**
It reset the counter, which is exactly what the 05:15:34Z restart did and what
section 1.2a predicted it would do. The flap is **running again** at the +30
read, with 1 reconnect loop alive.

**AND IT IS LATER AND SMALLER SO FAR, WHICH IS NOT THE SAME CLAIM AS BETTER.**
0 cycles at +15 against 2, first cycle at +22.61 min against +14.43 min, 21 at
+30 against 60. Those gaps are real and measured, but the 05:15Z boot's own
curve went 1 loop to 8 over its next 78 minutes, so a lower figure 30 minutes
in is a point on the same shape and not a different shape. **Whether this child
ends up where the last one did is a question for a later read, not something
this section is entitled to answer.** What would settle it is the loop count at
+90 min against the previous child's 8.

**A FIGURE CORRECTED AGAINST ITS OWN WINDOW, because two right numbers
disagree.** The watcher's +30 mark, taken at 07:15:08.461Z, prints **22**
cycles since the boot; the table above prints **21**. Both are correct about
different windows: 21 is the count inside `[06:44:55, 07:14:55)`, which is what
"+30 min" means, and 22 is the count at 07:15:08, which is 13 s past the mark
and includes one more cycle. The +30 figure of record is **21**, and the
watcher's own 22 is left in its log rather than quietly reconciled.

**AND THE EARLIER "+30 = 0" THIS AGENT COMPUTED AT 07:00Z WAS NOT A READING.**
The first version of `baseline_marks.py` clamped its window only at the next
boot, so asking it for "+30 min" at 07:00Z -- fourteen minutes before that
window closed -- returned **0** with no mark on it. A window that has not
elapsed reads zero by construction, which is ABSENT and not a quiet subject,
and that zero would have published "the flap is cleared" fifteen minutes before
the flap came back. It was caught before it reached this file; the committed
script now clamps to `NOW` as well and prints
`[NOT YET ELAPSED: X of N min -- ABSENT, not zero]` **in the line**, not beside
it. This is the same fault family as section 1.2a's blind-control rule, one
layer up: the denominator there was rows, here it is TIME.

**THE BASELINE SENTENCE THIS AGENT HAD BEEN REPEATING WAS ALSO WRONG, AND IT
WAS ITS OWN.** Step 2b's own earlier text, and the DONE text of its first leg,
said the 05:15Z boot had "0 cycles in its first 15 minutes". The exact figure
at +15:00 is **2**: section 1.2 says the first cycle is at 05:30:00.027Z, which
is +14.43 min, so two cycles fall inside the first fifteen minutes and 1.2's
own sentence ("no cycle between the 05:15:34Z start and 05:30:00Z") is a
statement about a window ending at 05:30:00Z, not at +15:00. A comparison
figure quoted from memory of a prose sentence is not the figure; this one was
re-derived from the log before the table above was written.

**THE LEAK'S CLOCK, CONFIRMED A SECOND TIME FROM THE RUNNING CHILD.** `/health`
read at 07:15:23Z: the roon integration row is `probes: 4, failures: 0,
next_probe_s: 600.0, since 2026-10-26T06:44:59.801Z`. Four probes in 30.5
minutes is the 600 s cadence, so **four `RoonAdapter`s and four `RoonApi`
clients have been built in this child** and only **one** reconnect loop is
flapping. That is a useful discrimination the previous child's data could not
give: the leak builds a client every probe, and whether a given leaked client
starts flapping is the CORE's doing, not ours. Both halves belong to brief
**292** (gx10-2's), and neither was touched here.

**STATE AT THE CLOSE.** Brain `ExecMainStartTimestamp=Mon 2026-10-26 06:44:55
UTC`, `MainPID=1139542`, child **1139568**, `ActiveState=active` -- the same
child throughout the watch, so no figure above spans a boot. 287 in force
(2b.6). Nothing in the Roon integration was changed by this step.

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
### 3.4 Faults of my own in step 2b

8. **I armed the publish before I knew the gate would open.** The ff was taken
   in the call before the gate, on the reasoning that the diff check decides
   whether an ff is owed BEFORE a restart -- which it does -- but the result is
   a live tree carrying code the running child does not have, and
   `Restart=always` turns any later crash into an unannounced publish of 287
   (section 2b.3). The order that would not have done this is gate first, ff
   second, restart third, all in one chain. The tree was NOT reverted, because
   reaching backwards into the live tree is a worse act than the hazard; the
   hazard is reported instead, which is why it is in the DONE text and not
   only here.
9. **My first instinct on reading the shut clause was that it was stale and
   therefore waivable.** It is stale -- both rows predate the brain's own boot
   by ten minutes (section 2b.2) -- and that is still not a reason to restart,
   because the thing that made the bound wide (an UNMEASURED serve line) is
   exactly the kind of blindness a gate exists to refuse to guess past. The
   rule that caught it is CLAUDE.md's: a receipt may wave off its own
   diagnostic, never an assertion inside a gate.
10. **Section 1.2's "the brain builds ONE client" was read as settled and
   quoted forward before I checked it.** It is refuted in section 1.2a. The
   earlier sentence cited the right symbol (`RoonAdapter.connect`) and reasoned
   about the wrong scope, and a growth curve -- which costs one more pass over
   the same log -- is what tells a cached client from a leaked one. Preferring
   a written line to a fresh measurement is usually right and was wrong here,
   because the written line's own subject had never been counted.

### 3.5 Faults of my own in step 2b after the ruling

11. **I printed the Roon core's address to my own session output.** Chasing
   287's liveness I read `/health`'s `integrations.integrations[roon]` row and
   asked for its `detail` field, which is the core's host and port. The rule is
   that the core's address is never printed, and "never printed" includes an
   agent's own scratch output, because that is where a record's sentences are
   drafted. It reached **no file, no commit and no message** -- section 2b.6
   names the field and withholds the value -- and the cure is the one the
   probe script already applies to itself: ask for the keys you need by name
   and never the whole row.
12. **I computed the probe2 confound's end from its `--wait-seconds` ceiling and
   published the overlap before reading its record.** The first draft of
   section 2b.6 said probe2 overlapped the new child's first 2 to 6 minutes; it
   had in fact finished 16 seconds BEFORE the restart. A budget is not a
   duration, and the thing that settled it -- the artefact's own mtime plus the
   unit's `ActiveState` -- cost one call. Corrected in place with the wrong
   reasoning left visible, because the next agent's temptation is the same one.
13. **My DONE text on the first leg said "Hexapod probe is still off, one click
   unblocks step 2" and by then Ryan had clicked it.** The probe record was
   rewritten at 06:43:33Z with 48,006 bytes against the 561 my section 2.3
   quotes, and I reported the old state because I re-read the sentence I had
   written rather than the artefact it was about. An owed-item line is a claim
   about the present tense and is re-read at the moment it is sent.

### 3.6 Faults of my own in step 2b's after-read

14. **I asked an instrument for a window that had not elapsed and it answered
    `0`.** At 07:00Z `baseline_marks.py` printed "+30 min: cycles=0" for a
    child 16 minutes old, because the clamp was written against the next boot
    and not against `NOW`. Fifteen minutes later the true +30 figure was 21.
    Caught before publication and fixed in the committed script, which now
    prints `[NOT YET ELAPSED: X of N min -- ABSENT, not zero]` inside the
    line. A zero whose window is still open is the time-axis version of the
    blind control in section 1.6, and I wrote the blind-control correction in
    this same file.
15. **I quoted the baseline "0 cycles in its first 15 minutes" three times,
    including in a DONE text, from a prose sentence rather than the log.**
    Section 1.2's sentence bounds at 05:30:00Z, not at +15:00; the figure at
    +15:00 is 2. The comparison the whole after-read turns on was therefore
    carried at the wrong value until it was re-derived. A figure a verdict
    rests on is read from its source in the hour it is used, even -- especially
    -- when the source is my own earlier paragraph.

---

## gx10-2, step 3: the fix, from the reading

2026-10-29, this box (`America/Vancouver`; UTC where a stamp appears).
Carried in one pass with brief 293, whose own record is
`docs/results/293-play-music-in-one-call.md`: 293 is the walk's SHAPE (one
call, the tool surface, the prompt) and this section is its CORRECTNESS (the
four blind sites, the album verdict, the cap). They landed in one commit on
one tree and share one receipt, section 4.6.

### 4.0 Premises re-read against origin before anything was built

Origin `9e8080dbe` at the fetch, plus the coordinator's docs-only
`bfeba902e`. Read in this tree, in this order: CLAUDE.md, `docs/CURRENT.md`,
brief 293, brief 290 with its 06:26Z amendment, this file's sections 1.3,
1.4, 1.5, 2.7, 2.8, 2.9 and 2.10, results 292 (its section 1.2's correction
of where the 600 s clock lives), results 286 and results 287 (its sections
1.1 and 4.1, the carve-out). `RoonAdapter` was read by symbol in the tree
rather than from any of those accounts.

**Every premise step 3 was handed held.** The two the amendment names are
in the source as described (4.1); the level shape in 2.7 is what the code is
now built against (4.2); 2.8's album verdict is confirmed and is the reason
the album still does not play (4.3).

### 4.1 THE TWO BLIND SITES THE AMENDMENT NAMES -- AND THERE WERE FOUR

Amendment item 3 named two holes in `play_key`. Both were there, both are
closed, and fixing them turned up two more of the same family.

| # | site | what it did | now |
| --- | --- | --- | --- |
| 1 | `play_key`'s item browse | `api.browse_browse(opts)`, return DISCARDED | `_browse_checked`: a non-mapping is `BrowseTimeoutError` |
| 2 | `play_key`'s loads | `_load` -> `_load_page(...)[0]`, `answered` dropped | `_load_checked`, which raises on a silent core |
| 3 | `play_key`'s ACTION browse | return discarded, `return True` regardless | `fire_action` reads it; see 4.4 |
| 4 | **`search`'s results load** | `_load`, `answered` dropped, `ok: true, results: []` | `_load_checked` |

**Site 4 is new and it is the same fault one line below the fix that was
built for it.** `search` already checked the CATEGORY page's `answered` --
256 step 3b put that check in deliberately -- and then loaded the results
themselves through the wrapper that threw the flag away. So two abandoned
polls on that last load answered Ryan `ok: true` with an empty result list:
"we stopped listening" reported as "your library has nothing", which is the
exact conflation 256 split three ways, surviving one statement later.

**`_load` IS REMOVED, not left beside `_load_checked`.** All four call sites
wanted the checked one; a second speller of a load that silently eats the
`answered` flag is how this fault lived at three further sites for a month
after 256 named it. `test_THE_INSTRUMENT_IS_SEEN_TO_FAIL_THE_OLD_WAY_FIRST`
asserts `not hasattr(RoonAdapter, "_load")` and drives `_load_page` with a
silent core to show the `([], False)` the old `[0]` expression destroyed.

**And the positive control, because three new timeouts need one.**
`test_AN_ANSWERED_EMPTY_LEVEL_AT_play_key_IS_STILL_NOT_A_TIMEOUT` drives an
ANSWERED empty page through the same code and gets `no_results`. The flag
keeps two readings apart and both have to survive; calling an answered empty
page a timeout would be the same conflation pointing the other way.

**287'S CARVE-OUT IS UNTOUCHED AND UNWEAKENED.** Reading an answer is not
re-reading it. Every browse in `play_key` is still issued exactly once --
`test_A_RE_READ_IS_NEVER_HANDED_AN_ACTION_TO_RE_ISSUE`, 287's own source
assertion over the whole method, is green unmodified, and my own arms assert
the same absence through an AST-based pin.

### 4.2 THE WALK IS NOW BUILT AGAINST THE LEVELS THE CORE OFFERS

Section 2.7's three agreeing runs are transcribed into
`tests/rules/test_roon_music_skill.py` as `SEARCH_PAGE`, `TRACKS_LEVEL_1`,
`TRACK_LEVEL_2`, `TRACK_ACTIONS`, `ALBUMS_LEVEL_1` and `ALBUM_LEVEL_2` --
item for item, hints included. `RoonAdapter.walk_to_actions` descends by the
shape those pages measured (a single item repeating the one just entered, or
a single `action_list`) and never by a position or a depth; the actions are
chosen **by TITLE**, case-insensitively, and the chosen title comes back on
the answer and so onto the `tool_call` row. `Play Now` sat at index 0 in all
three runs, which is exactly why the title and not the index is matched.

### 4.3 THE ALBUM VERDICT IS CONFIRMED, AND IT IS WHY THE HEADLINE CASE
STILL DOES NOT PLAY

Section 2.8 read `play_key` against the three runs and found the track shape
lines up and the album shape does not. That holds against the code as it now
stands, and the one-call path inherits it: **an album's level below its
repeat is ABSENT from the record** (2.10), so the walk refuses there with
`action_missing` naming every title and hint the level did offer, rather than
guessing which item to enter.

2.10's point 3 is why guessing is not an option: if that level is the album's
TRACKS, entering the first one and playing it answers "play the album" with
one song -- music nobody asked for.
`test_A_LEVEL_THAT_IS_NOT_THE_MEASURED_REPEAT_IS_NEVER_ENTERED` drives that
fixture and asserts the walk stops.

**The refusal is the instrument 2.10 asks for.** Its error string carries the
unread page, so the first album ask on the live robot writes that measurement
into its own `tool_call` row -- no probe run, no further click. Said plainly:
**`type="album"` does not play today.** It fails in ONE call instead of nine,
it names what it found and where it stopped, and it records the level that
would fix it. Results 293 part 4 is the full account.

### 4.4 A FIFTH THING, WHICH THE BRIEF DID NOT NAME AND THE RECORD SHOWS

`play_key` ended `api.browse_browse({...}); return True`. The action's answer
was discarded, so `ok: true` meant "a browse was sent", not "the core
played" -- which is section 1.5's robot saying "Found them. Starting it."
into a room where nothing started. `fire_action` reads that answer now:
`confirmed` when the core replied, `unconfirmed` when the poll expired, and
an unconfirmed action is its own refusal (`play_unconfirmed`) that latches
the zone against a blind second attempt. The design, including what the latch
does NOT claim, is results 293 part 3.1; it is named here because the row
that will show it is a `roon_play` row.

### 4.5 THE SPENT CAP NOW SAYS SO (amendment item 3, second half)

Section 1.5: the reply ended "One more", the cap was eight, the ninth call
could not happen, and he was never told. `_tool_loop`'s shape was right --
it issues one more request with no `tools` field rather than stopping
mid-air, which is what RRRobot never did -- but "no `tools` field" is not a
sentence, and a model that cannot see the cap writes a promise it cannot
keep.

`brain/src/brain/turn/engine.py` gains `TOOL_CAP_SPENT`, appended to
`run.tool_messages` at the moment `tool_cap_hit` is set, so it rides on the
final pass's request after that iteration's tool results. It names the
number. Two arms:
`test_THE_CAPPED_FINAL_PASS_IS_TOLD_THE_BUDGET_IS_GONE` (the notice is last,
after a `tool` message, on the request with no tools) and
`test_THE_NOTICE_IS_ABSENT_FROM_EVERY_REQUEST_THAT_STILL_HAS_TOOLS` -- the
control, and the half that could go wrong quietly: a notice appended one lap
early tells a model with calls left that it has none.

### 4.6 Gates, mode, route and the receipt

**The mode is the classifier's and this brief named none.**
`tools/receipt_mode.py` over the span, verbatim:

```
######## MODE LIGHT  (classifier rc=0, tool .../tools/receipt_mode.py)
mode: LIGHT
reason: LIGHT: no perception path, no replay-marked test, no shared test
  infrastructure, and nothing collected only by test-overlay
```

Ten paths in the span: `brain/src/brain/integrations/roon.py`,
`brain/src/brain/turn/engine.py`, `prompts/TOOLS.md`,
`tests/rules/test_roon_music_skill.py`, `tests/rules/test_roon_transport.py`,
`tests/rules/test_tool_loop.py`, `docs/architecture/personality.md`, this
file, `docs/results/293-play-music-in-one-call.md`, and
`docs/results/292-the-roon-socket-flaps-after-the-brain-starts.md` (the
coordinator session's two docs corrections, which could not go out by the
docs route while this code sat on the branch and so ride this push).

**`make precheck` ran first and is the arm's precondition** (247). It refused
once, correctly and usefully: `import-site REFUSED: 0 of 4 resolved inside
/home/ryan/build/wt-269` -- the four packages were resolving to
`/home/ryan/repos/Hexapod`, so a green would have been about another tree.
Re-run with the four-src `PYTHONPATH`: 1,177 passed, 6 deselected, 97 s,
`PRECHECK GREEN tree 7e9eaeb8`.

**gates290b, the receipt.** gates290a was armed at 02:44:12Z and **STOPPED BY
ME before it finished**, deliberately: gx10-1 relayed that neither 292 nor
288 is in force on that box and that the restart is Ryan's, which section 4.7
and results 293 part 7.1 now record, and a record written after a receipt is
a dirty tree at the second edge. Stopping, committing and re-arming cost six
minutes; discovering a void receipt afterwards costs the whole window. Three
further arms before that refused at exit 11 on "origin/main is NOT an
ancestor of HEAD" while origin moved under the rebase -- the refusal is the
arm's own ancestor check and it was right every time.

```
RECEIPT gates290b   mode LIGHT   four_gates 0   engine na (no outage)
HEAD 33c978ece98077527951e676a03556c48ce49cad
TREE 7e9eaeb82b5b91ed476c0d1b910318073235e3bf
dirty-lines-before 0                      dirty-lines-after 0
GATE lint exit 0  02:47:33Z -> 02:47:38Z
GATE test exit 0  02:47:38Z -> 02:59:02Z
sum-of-exits 0 over 2 gates: lint 0 test 0
10714 passed, 15 skipped, 17 deselected, 1 xfailed in 680.66s
census before/during/after: foreign=0 throughout; own-cgroup 2 seen mid-test
MIDGATE PASS: this receipt's own pytest WAS seen by the tracked matcher, so
  the bracket zeros are readings and not arithmetic
ceiling 6087 s derived from the longest of 3 FULL receipts (4868, 4782, 4695)
window  refs/push-take/receipt-gx10-2-1793248253, due 2026-10-29T04:28:53Z
```

**The skip set, named rather than counted** (15): the replay gate's 6 cases,
which pin `~/bench-archive/31` and run on gx10-1 only -- correct here and not
a finding; the perception SEV detector's overlay case; and 8 others unchanged
by this span. `make test` carries `-rs`, so each printed its reason.

**Route.** `tools/push_gate.sh --push 7e9eaeb82b5b91ed476c0d1b910318073235e3bf`,
inside the window, exit 0. **ON ORIGIN `33c978ece98077527951e676a03556c48ce49cad`,
tree `7e9eaeb82b5b91ed476c0d1b910318073235e3bf`, 2026-10-29T02:59:26Z**, base
`9aa3b2808` (merge-base after a fetch in the same call). The window ref was
released by the push. This section and its copy of the receipt under
`bench/290/gx10-2/` land in the docs-only commit after it.

### 4.7 WHAT STEP 3 COULD NOT DO, AND WHO OWNS EACH

- **Prove a play.** No call of any kind went to Ryan's core from gx10-2;
  there is no core on this box, and a play is not a read. The one-call path
  is UNVERIFIED IN PRODUCTION. Owner: gx10-1's publish, then Ryan's own ask.
  The read it settles is listed in results 293 part 7.
- **Capture the album's action level.** The probe, the token and the core are
  gx10-1's. Owner: gx10-1, 2.10's two-line change -- or the live robot, which
  now records it on the first album ask.
- **Per-zone volume defaults** (293 step 3). Absent from every reading:
  `roon_volume` has no row all-time (section 1.4's family census).
  `VOLUME_DEFAULTS_OBSERVED` is `{}` and nothing was invented. Owner: Ryan's
  word, or a reading after he uses it once.
- **The publish and the restart.** It rides with 292 and 288, and as of
  2026-10-29 02:4xZ it is **Ryan's**, not gx10-1's: that box's
  `systemctl --user restart brain` is refused as a production deploy and its
  quiet gate returned exit 1, so neither 292 nor 288 is in force and all five
  changed `brain/src` modules carry a `.pyc` older than their source. The
  restart is therefore NOT a no-op -- it publishes three landings at once.
  **And until it happens the step 3 reads cannot be taken**: the storm is
  still running at about 1,400 reconnect lines a minute, so every Roon call
  in that process fails before it reaches a browse and a `roon_play_music`
  ask would answer `timeout` whatever this landing did. Results 293 part 7.1.

### 4.8 `docs/architecture/personality.md`

Section 9's **Roon play** row is MOVED: the clause appended to it names this
landing (290 step 3 and 293 together, gx10-2, 2026-10-29, IN THE TREE and NOT
YET LIVE), the one-call tool, the four sites `library` was wearing, the
measured level shape, the album's absent level and the latch. No other row
changed and none was dropped: nothing here touches the mind, the social
layer, perception's outputs, the body's expression or the console. The
audit's `Dated` line reads 2026-10-29, this landing's date.

### 4.9 Faults of my own, in step 3

16. **I let 287's pin red me on a docstring and my first instinct was to
    change the pin.** `test_A_RE_READ_IS_NEVER_HANDED_AN_ACTION_TO_RE_ISSUE`
    greps `play_key`'s SOURCE for `read_twice`, and my new docstring
    explained why the re-reader is kept out of it. I reworded my prose and
    left 287's arm alone, which is the right order, but the shape is a real
    defect in the pin and is written up in results 293 part 9.2 rather than
    fixed inside another task's test.
17. **I nearly built the album descent off section 2.8's own sentence.**
    "What is missing is ... one more descent for the album shape" reads as an
    instruction until the next sentence ("that level is ABSENT from this
    record") and 2.10 point 3 are read with it. A results file's diagnosis is
    not a measurement of the thing it diagnoses, and I was one edit from
    treating it as one.
18. **The latch is machinery for a state with no observations.** No
    `roon_play` row in the record is an unconfirmed action, and that is
    because the state was UNREPORTABLE before `fire_action` read the answer,
    not because it never happened. Filed as an instrument ARRIVING: its first
    count means nothing until a window exists in which it could have been
    non-zero.
19. **I ran the whole suite by hand before the receipt and it is not a
    gate.** 10,701 passed, 32 skipped, 1 xfailed in 675 s at 02:2xZ, with the
    four-src `PYTHONPATH` and `UV_PROJECT_ENVIRONMENT` set. It is recorded as
    what it is -- a hand run that caught collateral early -- and the verdict
    this landing rests on is the receipt in 4.6.

## gx10-1, step 4: the publish, and the one read it could not take

2026-10-29, gx10-1, that box's clock (`Etc/UTC`) for every stamp below.
Provenance: every figure in this section is MEASURED BY THIS AGENT ON gx10-1
unless the sentence says otherwise; the two figures relayed to it (the
02:46:14Z boot's +15/+30 storm and thread reads) are marked RELAYED where they
appear and are also on origin in results 292 and brief 292's 03:18Z amendment.
The store was read read-only (`sqlite3 'file:...hexapod.db?mode=ro'`),
`Store.open` was never called, every `ledger` query carried an explicit
`source=`, and no Roon call of any kind was made from the brain by this step:
**nothing was played, no volume moved, and the robot's live session was not
touched.**

### 5.1 The deploy: the live tree moved on purpose

`git pull --ff-only origin main` in `/home/ryan/Repos/Hexapod` at
**03:20:49.491Z**, returned 03:20:50.660Z, `de317175..b326367e`,
**15 files, 2,309 insertions, 73 deletions**, `git status --porcelain` 0 lines
before and after. Asserted in the same call, not by eye:
`git merge-base --is-ancestor 33c978ec HEAD` (gx10-2's code commit) and
`--is-ancestor HEAD origin/main` (no local divergence). This is the publish
step and not a side effect of one: the units `uv run` from this tree.

The span's own path census, which is the whole decision procedure:

```
      2 bench/290        2 brain/src        3 docs/results      3 tests/rules
      1 docs/architecture  1 docs/CURRENT.md  1 docs/HANDOFF-...  1 docs/tasks
      1 prompts/TOOLS.md
```

**TWO code modules and one prompt file**: `brain/src/brain/integrations/
roon.py`, `brain/src/brain/turn/engine.py`, `prompts/TOOLS.md`. **No
`perception/` path, so ONE unit restarts**, and **no `deploy/` path, so
`make units-install` is a no-op** -- named here from the span rather than run,
because nothing in it can have changed a unit file.

**THE `.pth` READING, because a `uv run` in the live tree after a pull is a
small publish.** `sha256sum` over
`find /home/ryan/Repos/Hexapod/.venv/lib/python3.12/site-packages -maxdepth 1
-name '*.pth'`: **5 files before (03:21:02.635Z) and the same 5 after, byte
for byte identical**, `_virtualenv.pth` among them. Five is the count the rule
names for this box.

### 5.2 The before-read of the dying child, so the series is not lost

Taken 03:20:02Z from `/proc`, the child resolved by
`pgrep -P $(systemctl --user show -p MainPID --value brain.service)` and never
from `MainPID`. The discriminator is printed at both ends:

| | pid | Name | Threads | VmRSS | fds | established TCP |
| --- | --- | --- | --- | --- | --- | --- |
| launcher | 1313227 | **uv** | 2 | 26,464 kB | 11 | 0 |
| **the child** | **1313231** | **brain** | **70** | **573,328 kB** | 32 | 8 (max 1 per remote port) |

The launcher is the `uv` wrapper with 11 fds and 2 threads -- exactly the
shape the rule says a wrong resolution would produce, so a before/after pair
resolved differently could not have passed unnoticed here.

Child age at the read: **33.8 min** (`ExecMainStartTimestamp=Thu 2026-10-29
02:46:14 UTC`). **RELAYED** for the same child: 29 threads at +1 min, 49 at
+15, 70 at +30 (427,348 -> 572,372 kB). This read at +33.8 min is **70
threads and 573,328 kB**: the count is UNMOVED from the +30 figure and RSS is
up 956 kB. One flat point is not a plateau, and **this process's steady-state
thread count is UNMEASURED, not fine** -- a slower leak would read exactly
like warm-up over these four points. Brief 292's 03:18Z amendment owns the
+1/+3/+6 h reads, and **its specimen is now the child this step started**
(5.4).

**292's leak fix held on that child to the end.** Storm signature
(`Socket connection lost` / `Session unexpectedly disconnected`, which is the
live signature; `Connection is not (yet) ready` reads 0 throughout and is not
it): **0 lines** in `[02:46:14.535Z, 03:20:23Z]`, against an unbounded control
of **81,938** over the same fixed tail's pre-restart stretch
`[02:19:51, 02:46:14]`. The window was filtered by epoch arithmetic on each
line's own stamp over a fixed 200,000-line tail whose span was printed, never
by a string compare.

**AND MY FIRST FLOOR CAUGHT THE WRONG CHILD'S DEATH RATTLE.** A floor at
`02:46:14` (second resolution) returned **6** storm lines, all stamped
02:46:14.212 to .318 -- the OUTGOING child's last gasps, since the new child's
`/proc` entry is 02:46:14.535. The 6 are not the new boot's and the honest
figure is 0. Second-resolution boundaries straddle a restart; the cure is the
`/proc` start stamp, which carries milliseconds.

### 5.3 The quiet gate, re-read and chained, and the FOURTH ruled crossing of clause 2

The gate was read once bare at **03:21:27.377Z** (exit 1), and then **re-read
inside the restart's own statement at 03:22:56Z** so the verdict quoted is the
live one: `bench/290/gx10-1/step4_gated_restart.sh`, log
`step4_gated_restart.log`, verdict `step4_gate_verdict.txt`. The gate ran
BARE to a file with `$?` captured -- never in a pipeline -- and every
assertion below is a line in that chain, printed, each one a stop if it failed.

```
clause census: OPEN=4 SHUT=1 (of 5)
CLAUSE 1 OPEN   CLAUSE 2 SHUT   CLAUSE 3 OPEN   CLAUSE 4 OPEN   CLAUSE 5 OPEN
```

**CLAUSE 2 IS THE ONLY SHUT CLAUSE**, asserted mechanically (`OPEN + SHUT == 5`
over the gate's own verdict lines, the shut one's NUMBER parsed and compared
to 2) rather than read by eye. Its verdict line, verbatim from the live read:

```
CLAUSE 2  SHUT    no engine-side ERROR run since the engine last began serving
            serve line: ABSENT (bounded on StartedAt)  [docker logs qwen38-flash]
            bound       2026-10-26T04:57:55.290Z  (StartedAt (serve line ABSENT); clause 3 answered 200, so the engine IS serving and a run older than the container cannot be evidence about it)
            engine-side ERROR runs since serve: 2  (ERROR rows since serve 6 of 250 all-time)
            breakdown (class names and counts, never the text): {'ENGINE-SIDE TierUnavailable (tier a)': 2, 'not engine-side AmbientHeld': 4}
```

**IT IS THE SAME TWO RUNS, AND THE SET WAS ASSERTED EQUAL IN THE CHAIN, NOT
RECOGNISED.** `SELECT id || '|' || run_id FROM runs WHERE state='ERROR' AND ts
>= '2026-10-26T04:57:55.290Z' AND error NOT LIKE '%AmbientHeld%' ORDER BY id`
returned exactly `16872|r0b1f05db9d85` and `16874|re6c3d352e49c`
(05:05:53.632Z and 05:05:54.211Z), compared against the ruled pair as a
string. The breakdown string was compared character for character too, so a
third run of another class could not have passed as these two.

**THE PREMISE WAS RE-VERIFIED FROM gates280's OWN LOG IN THIS HOUR**, not
carried from section 2b.6: `~/bench-archive/280/gates280.log` line 44, read at
03:22:10.929Z -- `last serve line 2026-10-26T05:06:56.590556448Z; this start
2026-10-26T04:57:55.290192328Z` -- and line 77, `window [2026-10-26T03:34:24,
2026-10-26T05:06:56]`. **Both rows are inside that window, 63 s before the
serve line.** Bounded at the serve line that exists, clause 2 is OPEN; the
clause is reporting the gate's inability to read a line another tool read, not
an engine fault.

**AND THE GATE NOW SAYS SO IN ITS OWN WORDS, WHICH IS NEW**: "`--since` IS
CONTRADICTED on this container (0 entries over a window the tail read entries
inside), so an ABSENT serve line here is UNMEASURED, not a quiet engine", with
a **244,963 s hole** between the boot window's end and the tail's oldest entry.
That is brief **294**'s subject exactly, and it is unfixed in the gate: 288's
landing cured the BRAIN's engine-boot reader (it tails and filters by each
line's own stamp -- `/health.engine_verification.log_route` reads
`tail:120000` on the new child, 5.5), and the GATE's `--since` fallback is
294's, open and being built in another worktree.

**The other four clauses, for the record:** clause 1 latest-state-per-`run_id`
non-terminal **0**, 3 `runs` rows in the window of 17,205 all-time; clause 3
`http://127.0.0.1:18300/v1/models` **200** on the port read from the live argv
(`--port 18300, --host 127.0.0.1`, 43 argv tokens); clause 4 STT and TTS both
answered 401, which is the keyed services' correct closed answer; clause 5
COURTESY WAIVED at 0 s by standing word, his quiet **39,246.8 s** MEASURED and
printed and not waited on.

**THIS IS A RULED EXCEPTION ON CLAUSE 2 ONLY -- the fourth crossing of the
same pair -- and it is argued here and in the chain's own printed assertions,
not only in a message.** Nothing else was crossed: had a DIFFERENT clause been
shut the chain would have exited 97 without restarting, and had a third
engine-side ERROR row existed it would have exited 99.

### 5.4 The step line

**`systemctl --user restart brain.service`**, ONE unit, issued
**2026-10-29T03:22:58.617Z**, returned **03:23:03.986Z** (rc 0; Ryan's
standing grant, "you can always now and forevermore restart the brain at any
point in time during development of any feature or execution of any brief").
Live tree **`b326367e`**, span **`de317175..b326367e`**, **2 code paths plus
`prompts/TOOLS.md`**; `git status --porcelain` 0 lines asserted inside the same
statement; `make units-install` a no-op (no `deploy/` path in the span).
`33c978ec` passes `--is-ancestor HEAD` on this box.

**The new child, read as the positive control:**

| | pid | Name | Threads | VmRSS | fds |
| --- | --- | --- | --- | --- | --- |
| launcher | 1461800 | **uv** | 3 | 26,972 kB | 11 |
| **the child** | **1461805** | **brain** | **26** (at +7 s) | **412,388 kB** | 30 |

`ExecMainStartTimestamp=Thu 2026-10-29 03:23:03 UTC`, `ActiveState=active
SubState=running`, `LoadState=loaded` read before it. The child pid CHANGED
(1313231 -> 1461805) and the instrument MOVED with it (70 -> 26 threads,
573,328 -> 412,388 kB), which is what makes the after-read a reading rather
than a repetition. A second point at **+11 min (03:34:10Z): 49 threads,
568,664 kB** -- the same shape as the last child's 29/49/70 series, so the
ramp is reproduced and still undiagnosed between warm-up and a slow leak.

**`brain_started`**: ledger id **3498166 at 03:23:05.162Z**, `source='gateway'`,
**1 of 1** since 03:23:03Z (all-time control 207), and no later one, so every
window below is bounded on both sides.

**The boot's own first minute**, `[03:23:03, 03:24:03)`, counts and never
lines: **339 stamped lines, 4 WARNING, 1 ERROR, 0 CRITICAL.** The ERROR is the
OUTGOING child's, at 03:23:03.802 -- "shutdown did not finish inside its 3.0 s
budget; last step 'stop'" (task 36 A.2), the same second-resolution straddle as
5.2; **the new child's own count is 0 ERROR**. The four warnings, chased rather
than noted: `mind_propose is not registered either` (standing, unchanged since
2b.6); the gaze relay stale at 910 ms against a 400 ms horizon, twice, which is
perception NOT having been restarted and is correct for a one-unit publish; and
`boot probes: engine_boot did not land at boot`, which **recovered in the same
second** -- `/health.boot_probes` reads `attempts {engine_boot: 1}`,
`recovered {engine_boot: 1793244185.2}` (03:23:05.2Z), `outstanding []`,
`errors 0`.

**0 storm lines on the new child** in `[03:23:05, 03:34:09]`, 1,940 stamped
lines in the window, against an unbounded control of 47,628 over the same tail.

**LOGROTATE MOVED THE LOG MID-TASK AND EVERY LOG FIGURE ABOVE WAS RE-RESOLVED
AFTER IT.** `brain.log` rotated at about 03:34:5xZ (17,587 bytes now;
`brain.log.1` 676,220,586 bytes). Re-read from `brain.log.1` at 03:36:16Z: the
first minute is **339 stamped lines, 4 WARNING, 1 ERROR, 0 CRITICAL** -- the
same figures -- the two prefix lines of 5.5 verbatim, and **0** storm lines
after 03:23:05 against an unbounded control of **297,468** over that tail. A
later reader wanting these lines must open `brain.log.1`, not `brain.log`.

### 5.5 THE `prompts/` COST ON HIS TURNS: +652 TOKENS OF TEXT AND **ZERO** TOKENS ON THE WIRE

The rule is that a prompt edit is inert until a gated restart and that **its
cost is read on Ryan's own turns**, measured rather than asserted to be small.
Two independent routes, and they agree to the token.

**Route 1, the engine's own tokenizer** (`POST /tokenize` on the live Tier A
engine, model `qwen3.8-flash-next`, 03:26:08Z;
`bench/290/gx10-1/step4_prompts_tokenize.txt`):

| `prompts/TOOLS.md` | bytes | tokens |
| --- | --- | --- |
| at `de317175` (before) | 15,836 | **4,095** |
| at `b326367e` (after) | 18,213 | **4,747** |
| the music procedure adds | +2,377 | **+652** |

**Route 2, the two boots' own alignment lines**, at an IDENTICAL tool count of
11 so the comparison is of `prompts/` and nothing else:

```
02:46:15,095  context: aligning the stable prefix (10616 tokens by word budget, 11 tool(s) on the count)
02:46:15,478  context: prefix aligned 14432 -> 16000 tokens (+1568 padding, 10 block(s) of 1600, ... 11 tool(s) counted)
03:23:04,563  context: aligning the stable prefix (11212 tokens by word budget, 11 tool(s) on the count)
03:23:04,927  context: prefix aligned 15084 -> 17600 tokens (+2516 padding, 11 block(s) of 1600, ... 11 tool(s) counted)
```

**14,432 -> 15,084 is +652**, the same figure the engine rendered. Two routes,
one number.

**AND THE COST ON HIS TURNS IS ZERO, BECAUSE THE PREFIX IS QUANTISED AND THE
SLACK ABSORBED IT.** `BRAIN_PREFIX_BLOCK` is 1,600 tokens (from the env, the
child's own `prefix_block.source`), and the aligner pads to a block boundary.
Each child's REalignment, with its full tool set:

```
02:46:19,706  context: prefix REaligned 15393 -> 17600 tokens (+2207 padding, 11 block(s) of 1600, ... 18 tool(s) counted)
03:23:09,007  context: prefix REaligned 15778 -> 17600 tokens (+1822 padding, 11 block(s) of 1600, ... 15 tool(s) counted)
```

**17,600 tokens before and 17,600 after -- 11 blocks of 1,600, unchanged** --
and `/health.prefix_tokens` on the running child reads **17600**, off the
process and not off the log. What moved is the PADDING: slack 2,207 -> 1,822,
down by exactly 385. So every turn Ryan takes sends the same 17,600-token
stable prefix it sent before this landing: **the music procedure cost him 0
tokens per turn and spent 385 tokens of filler that were being sent anyway.**

**THE HEADROOM, which is the number the next prompt edit has to respect:
1,822 tokens of slack.** An addition larger than that crosses the boundary and
costs a WHOLE 1,600-token block on every turn he takes, not its own size. That
is the figure to read before the next `prompts/` edit, and it is read from the
bootstrap base above, not from a `context:` line's total.

**The prompt went live by the child's own field, not by its diff.**
`/health.bootstrap_files` on child 1461805 lists `TOOLS` at **18,213 bytes,
sha256 `b0456c3b...`, source `tree`** -- the file on disk, byte for byte. (The
same read shows `SOUL` at 3,048 bytes with source **`override`**: Ryan's own
console edit, outside the worktree, which is why the assembled prefix is not a
pure function of the tree.)

### 5.6 The one-call play IS LIVE, read from the running child

- **`/health.tools.count` 23**, families including `roon`, and **8 `roon_*`
  names: `roon_browse`, `roon_now_playing`, `roon_play`, `roon_play_music`,
  `roon_search`, `roon_transport`, `roon_volume`, `roon_zones`.**
  `roon_play_music` **is among them**; the 06:44Z child of 2026-10-26 had 21
  tools and 7 `roon_*` names and no such tool. `/health.prefix_tools` 15.
- **The in-force instrument, both changed modules, `.pyc` mtime against this
  unit's own `ExecMainStartTimestamp` (03:23:03) and against each module's
  source (03:20:50.5, the pull):**

| module | source mtime | `.pyc` mtime | newer than source | newer than unit start |
| --- | --- | --- | --- | --- |
| `brain/src/brain/integrations/roon.py` | 03:20:50.548Z | **03:23:04.278Z** | YES | YES |
| `brain/src/brain/turn/engine.py` | 03:20:50.550Z | **03:23:04.100Z** | YES | YES |

  **2 of 2 changed modules in force.** No third module moved in the span, so
  the denominator is 2.
- `/health.integrations.integrations[roon]`: `reachable true, registered true,
  probes 1, failures 0, next_probe_s 600.0, since 2026-10-29T03:23:07.896Z`.
  The core's address is in that row's `detail` and is not quoted here or
  anywhere. `/health.status` `ok`; `/health.voice.mic_ingest` one mic armed and
  open since 03:23:06.496Z, quiet, 0 bytes -- the robot is listening.
- `/health.engine_verification` `status verified`, `warnings []`,
  `log_route tail:120000` -- **288 in force and doing its job** on this boot.

**WHAT IS STILL UNVERIFIED, AND IT IS THE WHOLE POINT OF THE LANDING.** `0 of
10 roon_play` rows all-time are `ok` (section 1.4), and **no `roon_play_music`
row exists at all**: the tool is live, nothing has called it, and no bench
called it here because **nobody but Ryan plays music.** His own ask is the
read: the row to look at is his `roon_play_music` row (`ok`, the chosen action
title, latency) and `roon_now_playing` after it, with his word beside them.
**A TRACK is what tonight's ask is for** (brief 290's 03:02Z amendment); an
album still refuses `action_missing` by design, for the reason in 5.7.

### 5.7 THE ALBUM'S ACTION LEVEL IS STILL ABSENT, AND THE BOUNDARY IS ONE CLICK OF RYAN'S

The amendment's two-line change was made, driven offline, and run at the core,
and it **stopped at the extension approval**, which is where this step stops
rather than routing around it.

**The change**, `bench/290/gx10-1/probe_play_walk.py`, in `do_walk`: an
`elif _hint(head1) == "list"` arm beside the existing `action_list` one, which
browses the album's level-2 repeat ONCE more and records every item's title,
subtitle and hint as `level3_titles` / `level3_hints` / `level3_first_hint`;
and, only if level 3's first item is an `action_list`, one further descent
recording `action_titles` / `action_hints`. **The hard line is untouched and
still mechanical:** the descent goes through the same `enter()`, which runs
`_browse_guard`, so an item whose hint is `action` is refused, an unknown hint
is refused, and an unreadable hint is refused.

**IT WAS DRIVEN OFFLINE FIRST** (`bench/290/gx10-1/step4_dryrun_album_level.py`,
against a hand-built `roonapi` stand-in; a script published unrun is a claim):
**OK, 0 failures, 3 scenarios.** (a) level 3 holds an `action_list` -> the arm
descends it and records `['Play Now','Add Next','Queue','Start Radio']`, hints
`['action'] * 4`; (b) level 3 holds `action` items FIRST -> their titles and
hints are recorded and **nothing is descended**; (c) level 3 is plain `list`
items -> `level3_first_hint` is `list` and `action_titles` stays absent, which
is 2.10 point 3. In all three the harness asserted that **none of the four
action `item_key`s was ever passed to `browse_browse`** -- the ledger of
browsed keys, not the probe's own counter.

**One honest narrowing of that dry run:** in scenario (b) `browses_refused` is
EMPTY, because the arm's own condition (`== "action_list"`) stops before
`enter()` is ever offered the action, so `_browse_guard` is not what holds the
line there. What holds it is the arm's condition plus `action_items_browsed: 0`
plus the harness's key ledger. Saying "the guard refused it" would have been
false in that scenario.

**THE RUN AT THE CORE: NOT ENABLED.** Detached in its own cgroup
(`systemd-run --user --unit=hexapod-290-s4-probe --collect --wait
--property=WorkingDirectory=/home/ryan/b290s4/wt`, cgroup asserted
`.../app.slice/hexapod-290-s4-probe.service` from the child's own
`/proc/self/cgroup`), absolute paths, `PYTHONPATH` over all four of the
worktree's `src` dirs, `UV_PROJECT_ENVIRONMENT` and `UV_NO_SYNC=1` set, and
`brain` asserted imported from `/home/ryan/b290s4/wt/brain/src/brain/
__init__.py` INSIDE the script. Armed **03:29:28.170Z**, finished
**03:32:31.634Z**, log `step4_probe_not_enabled.log`, record
`step4_probe_not_enabled.json` (561 bytes), out dir
`~/bench-archive/290/step4-album/` -- **a NEW directory, chosen so that
nothing under `~/bench-archive/290/` that an earlier run wrote could be
overwritten** (section 2.6's destroyed file was a shared filename).

```
roonapi -- The application should be approved within Roon's settings.
  not enabled yet, 30 s elapsed ... 180 s elapsed
NOT ENABLED after 180 s: the probe extension is the boundary and nothing is
routed around it
browses issued 0, refused 0        probe rc=3
```

`registered: false`, `enabled_wait_s: 180.071`, `browses_issued: 0`. **So the
record's line that "Roon keeps the probe's approval across processes" does not
hold tonight** -- either the approval did not survive, or "Hexapod probe" was
turned off after 2026-10-26 (286's DONE told him he could). Which of the two is
not measured here; what is measured is that a fresh registration was not
approved in 180 s. **The album's level below its level-2 repeat is therefore
STILL ABSENT from the record -- not empty, not zero: the core was never
asked.**

**AND ONE CLICK WILL NOW LAST, WHICH THE AMENDMENT ASKED FOR AND NOBODY HAD
BUILT.** Amendment item 2 (2026-10-26 06:26Z) said the probe should write its
token to `~/.local/state/hexapod/roon-probe-token` and read it back; the
committed probe still paired with `token=None` on every run, which is why this
run needed a click at all. Built now: `read_probe_token` / `write_probe_token`
and `PROBE_TOKEN_PATH`, the saved token passed to the `RoonApi` factory, and
`RoonApi.token` persisted after registration. Driven offline
(`step4_dryrun_token.py`): **OK, 0 failures** -- run 1 with no file hands the
factory `None`, records `token_source "pairing (no token)"`, writes the file
and `token_written true`, and the file's mode is **0o600**; run 2 hands the
factory the persisted token and records `token_source "file"`; and three
negative controls (a blank file, an empty token, a `None` token) all read
`None` and write nothing. **The token's VALUE never reaches stdout or the
record**, asserted by searching the written JSON for it in the harness. The
path is outside the repo, beside the brain's own `roon/token`.
**UNEXERCISED AGAINST THE CORE**: no real token has been through it, because
the run above never registered. Filed as untested at the boundary rather than
claimed.

**WHO OWNS THE ALBUM LEVEL NOW.** Either (a) Ryan enables "Hexapod probe" once
in Roon Settings -> Extensions and this probe is re-run -- and with the token
above that is the last click it needs -- or (b) his first album ask on the live
robot records the level itself, because gx10-2's `action_missing` refusal
carries the unread page onto its own `tool_call` row (section 4.3). Tonight's
ask is a TRACK, so (b) is not tonight's route.

### 5.8 Gates, mode and route

**Docs-only by the commit's paths**: one file under `docs/results/` and ten
under `bench/290/gx10-1/`. No code, no `tools/`, no `tests/`, no shared
infrastructure. `brain/`, `prompts/` and `tests/` are untouched by this commit
-- what this step published was already on origin and in the tree before it
started.

The classifier's own line over the span and the lint, route and push are
recorded immediately below this section.

### 5.9 Faults of my own, in step 4

20. **My first storm floor caught the dying child's last six lines and I
    nearly published 6 where 0 belonged.** A second-resolution floor at
    `02:46:14` straddles a restart whose `/proc` entry is 02:46:14.535. I
    caught it only because I printed the stamps instead of the count, which is
    the only reason this is a self-correction and not a wrong figure in a
    report. The same straddle then produced the "1 ERROR" in the new child's
    first minute (5.4), where the ERROR is the OLD child's shutdown line.
21. **I labelled characters as bytes in my own tokenize output.** The script
    printed `len(text)` and called it "bytes": 15,692 and 18,049 are
    CHARACTERS, and the byte counts are 15,836 and 18,213 (`wc -c`). The token
    figures are unaffected -- they came from the engine -- and the table in 5.5
    carries the byte counts, not the ones my script printed.
22. **I did not take `prefix_tokens` off the dying child before I ended it.**
    The rule says the aligner's total is read as a PREDICTION before and off
    the process after; I read it off the process after (17,600) and had to
    recover the before from the old boot's own log line. That worked, and it
    worked by luck: the log rotated 11 minutes later, and had it rotated
    before I looked, the before-figure would have been unrecoverable from
    `brain.log` and the comparison in 5.5 could not have been made.
23. **I asserted the album arm's hard line with a claim that was false in one
    of my own three scenarios** and only noticed when I read the empty
    `browses_refused` list: see the narrowing in 5.7. A guard that is not
    OFFERED the item did not refuse it.
24. **`personality.md` section 9's Roon row still says "IN THE TREE and NOT
    YET LIVE" and this landing is what makes it live.** The row's own clause
    says "gx10-1's step 4 publish is the read it is owed", and this section is
    that read; the words are the planning session's prose to move, and a
    worker rewriting a 47 KB audit paragraph is the deletion risk the rules
    name. **Owed to the planning session: move 9's Roon row (292 steps 2-3,
    and 290 step 3 with 293) from "NOT YET LIVE" to live, dated 2026-10-29,
    citing this section.** Recorded here so it cannot be lost in a message.
