# Results 286: every music search returns nothing, and the request never carried the query

Brief: `docs/tasks/286-every-music-search-returns-nothing.md`.
Serves `docs/architecture/personality.md` section 9 (the hands: the Roon tools).

Each box appends its own section. gx10-1 owns step 1 (this section) and steps
3 and 4; gx10-2 owns step 2.

---

## gx10-1, step 1: one observed search page, with the core's own headings

Worker: gx10-1's fresh session for 286 (Ryan's ask, 2026-10-25 23:43Z), box
`gx10-1`, clock `Etc/UTC`. Base `origin/main` `a62a173c`, worktree
`/home/ryan/b286/wt`, live venv
(`UV_PROJECT_ENVIRONMENT=/home/ryan/Repos/Hexapod/.venv`, `UV_NO_SYNC=1`),
`brain.__file__` asserted inside the worktree by the probe itself before any
Roon call. Every figure below is **measured here** unless it says otherwise.

### 1.0 Two brief premises corrected at the source, before any measurement

Neither changes the step; both are recorded because a later reader would
follow them.

1. **`ROON_CORE` does not live in `brain.env`.** The brief says the address is
   "read from `~/.config/hexapod/brain.env` by the brain's own non-executing
   parser, `brain/integrations/secrets.py`". The parser is right; the file is
   not. `brain/src/brain/integrations/secrets.py`'s
   `DEFAULT_INTEGRATIONS_ENV` is `~/.config/hexapod/integrations.env`, and a
   names-only read of both files through that parser (`brain.app.load_env_file`,
   key NAMES printed, no value read into any line) puts `ROON_CORE` and
   `ROON_TOKEN_FILE` in `integrations.env` (mode 0600, 5 keys) and neither of
   them in `brain.env` (mode 0600, 69 keys). The probe reads
   `integrations.env`.
2. **`MUSIC_ZONE` is absent from that file, so the zone the brain uses is the
   default.** `roon.py`'s `MUSIC_ZONE_KEY` falls back to `ZONE_DEFAULT`
   (`"Office"`), and the names-only read above shows no `MUSIC_ZONE` key. The
   probe therefore resolves `Office` through the production
   `resolve_zone` (exact, then substring, ambiguity refused) against the
   core's own zone list, which is the brief's "the zone the brain uses, read
   from the brain's config, not the first in the listing".

### 1.1 The record first: 19 searches, 0 successes, and tonight is the proof it is total

Prefer the re-read to a fresh measurement: the live store already answers
"every search from every attempt has returned nothing". Read-only
(`sqlite3 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'`),
`tool_calls` (a table, not a ledger source):

```sql
SELECT COALESCE(json_extract(result,'$.reason'),'(no reason field)') AS reason,
       COUNT(*) n, MIN(ts) first, MAX(ts) last
  FROM tool_calls WHERE name='roon_search' GROUP BY 1 ORDER BY n DESC;
SELECT COUNT(*) FROM tool_calls WHERE name='roon_search';
SELECT COUNT(*) FROM tool_calls WHERE name='roon_search'
   AND json_extract(result,'$.ok')=1;
```

| reason | n | first | last |
| --- | --- | --- | --- |
| `no_results` | 8 | 2026-10-25T19:06:06.738Z | 2026-10-25T23:33:44.328Z |
| `library` | 6 | 2026-10-19T20:19:16.378Z | 2026-10-21T20:52:18.883Z |
| `timeout` | 3 | 2026-10-25T19:06:16.440Z | 2026-10-25T23:33:53.328Z |
| no reason field | 2 | 2026-10-18T00:12:15.137Z | 2026-10-18T00:23:07.311Z |

**19 `roon_search` rows all-time and 0 of the 19 carry `ok: 1`.** The
denominator is inside the sentence: nineteen. The two reasonless rows are
pre-221 (`AttributeError: 'RoonApi' object has no attribute 'search_media'`,
`writer=brain.turn`), which results 221 already names; the other seventeen are
the post-221 adapter.

Tonight's seven calls (23:32:40Z to 23:33:53Z, the window Ryan's report
covers) are the sharpest reading in the table, because one of them is a
CONTROL I did not have to build:

| ts | tool | ms | ok | reason | type | query |
| --- | --- | --- | --- | --- | --- | --- |
| 23:32:40.080Z | `roon_zones` | 52 | **1** | | | |
| 23:32:45.537Z | `roon_search` | 854 | 0 | `no_results` | album | heavensouls today is my favorite |
| 23:32:50.047Z | `roon_search` | 103 | 0 | `no_results` | artist | heavensouls |
| 23:32:54.440Z | `roon_search` | 102 | 0 | `no_results` | album | today is my favorite |
| 23:32:58.780Z | `roon_search` | 101 | 0 | `no_results` | album | heavensouls |
| 23:33:40.422Z | `roon_search` | 103 | 0 | `no_results` | artist | Nina Hagen |
| 23:33:44.328Z | `roon_search` | 101 | 0 | `no_results` | album | Nina Hagen |
| 23:33:53.328Z | `roon_search` | 5217 | 0 | `timeout` | artist | Jirachi |

`roon_zones` answered `ok: 1` in 52 ms in the same session, seconds before the
first search. **So the core is up, the extension is enabled, the socket is
registered and the brain is talking to it** -- the failure is not pairing,
reachability or the library's connection. Seven searches over five distinct
queries -- six `no_results` and one `timeout` -- one of them (`Jirachi`) part
of the artist name Ryan names as present in his library, and not one of the
seven returned a single row. The ~101 ms answers are the
core replying promptly, which is the shape of a search for an empty string.

### 1.2 The probe, and the two choices inside it that were mine

`bench/286/gx10-1/probe_search.py`. Run from the live venv, detached in its own
cgroup (`systemd-run --user --unit=hexapod-286-probe --collect`, absolute paths
and `--property=WorkingDirectory=`), log
`~/bench-archive/286/probe_search_gx10-1.log`, record
`~/bench-archive/286/probe_search.json` with a copy under `bench/286/gx10-1/`.

**It is driven once offline before it is pointed at the core.** A script
published unrun is a claim, so the four calls were exercised against a
hand-built `roonapi` stand-in that answers `input` with four headings and
`search_input` with the search root
(`/tmp/claude-1000/.../scratchpad/286/dryrun_gx10-1_286.py`, this session's own
scratch directory, marker line inside it). The exercise asserts the four calls
in order, that call 2 carries `input` and no `search_input` and call 3 the
reverse, that no `item_key` reaches the record, and **that neither the
configured address nor its host appears anywhere in the written file**. That
last assertion is the instrument for the secret, not the intention.

**Choice 1: the fallback registers as the BRAIN's extension, not the probe's.**
The brief's fallback is "the brain's own token from the file `ROON_TOKEN_FILE`
names, inside a brain outage". A Roon token is minted by, and bound to, the
`extension_id` that registered it, so the brain's token cannot be presented
under `ca.ctrlaltdelight.hexapod-probe` -- it would be a fresh registration
needing the same Enable click the fallback exists to avoid. The fallback
therefore uses `roon.py`'s own `EXTENSION_INFO`, and that is precisely why the
brief puts it inside an outage: one socket per extension id against one core,
and two is a race with the live robot. The probe records which identity it
used.

**Choice 2: no path and no token on a command line.** The fallback flag is
`--use-brain-token` and takes no argument: the probe resolves the path itself
through the production `token_path(env)` and reads it with the production
`read_token`. A path inside a 0600 secrets file is not a secret, but putting it
in argv puts it in a process listing and in this transcript for no gain.

Nothing is played. There is no transport, volume or play call anywhere in the
file; the only writes are to the two record paths.

### 1.3 Run 1: the four pages, as the core answered them

**Read with section 1.6.** Run 1 settled the cause and lost one page to the
library's poll; run 3 (section 1.6) is the complete measurement and is the
one to quote for the headings. This section is kept as it was measured, not
rewritten, because the page it lost is itself a finding (1.4).

Probe run 1, `~/bench-archive/286/probe_search_run1.json` (copy under
`bench/286/gx10-1/`), log `probe_search_gx10-1.log`. Registered as
`ca.ctrlaltdelight.hexapod-probe` / **"Hexapod probe"**, no token.
**Ryan clicked Enable 245.6 s into the wait** (00:15:46Z to 00:19:52Z), so the
fallback's precondition never arose for this run and no brain outage was taken
for it. Zone wanted `Office`, resolved `Office` out of four the core offered
(`Bedroom`, `HD800`, `Living Room`, `Office`) -- so the positional pick 221
removed would have had a 1-in-4 chance of being right.

| call | browse opts (keys) | browse ms | load ms | `list.title` | `list.count` | items |
| --- | --- | --- | --- | --- | --- | --- |
| 1 root, no input | `pop_all count hierarchy multi_session_key zone_or_output_id` | 50.2 | 50.2 | `Search` | 1 | **`No Results`** |
| 2 `input` | + `input` | **2509.1 (LOST)** | 50.4 | `Search` | 1 | `No Results` |
| 3 `search_input` | + `search_input` | 601.6 | 50.4 | `Search` | 1 | **`No Results`** |
| 4 the `Artists` heading, entered | `hierarchy item_key multi_session_key zone_or_output_id` | 50.4 | 50.3 | **`Artists`** | 1 | **`Ninajirachi`**, subtitle `2 Albums` |

Three readings, in the order they settle the question.

1. **THE CONTROL REPRODUCES THE LIVE FAILURE EXACTLY.** Call 3 is the request
   the live adapter sends today (`roon.py`'s `search`,
   `"search_input": query`). The core accepted it without error, answered in
   601.6 ms, and returned a one-item page whose only title is `No Results` --
   byte-identical in shape to call 1, **the root browsed with no input at
   all**. The core did not refuse an unknown field; it ignored it and searched
   for nothing. That is the ~101 ms `no_results` in the live record, and it is
   `brain/src/brain/integrations/roon.py`'s `search` sending a field Roon's
   browse request does not have. **The timings corroborate it to the
   millisecond**: call 1, the root browsed with NO input, cost 50.2 ms browse
   plus 50.2 ms load = 100.4 ms, and the live record's `no_results` rows cost
   101, 101, 102, 103 and 103 ms. Ryan's searches have been costing exactly
   what a request carrying no query costs.
2. **THE LIBRARY HAS THE ARTIST, AND THE HEADING IS SPELLED AS WE GUESSED.**
   Call 4 entered the heading the core titled **`Artists`** -- which is exactly
   `SEARCH_CATEGORY["artist"]`, so that one of the four titles 256 left
   unobserved is now CONFIRMED against the core's own word -- and its first
   page holds one item, titled `Ninajirachi`, subtitle `2 Albums`. Ryan's
   library has the artist. Nothing was played.
3. **AND THE ROOT CARRIES NO `input_prompt`, WHICH REFUTES HALF A BRIEF
   PREMISE.** The brief asks "whether its item carries `input_prompt`",
   reading Roon's `input` as the field "used wherever an item carries
   `input_prompt`". The root's one item carries `input_prompt: null` and
   `hint: null`, and it is titled `No Results` rather than `Search`. So a
   browse of hierarchy `search` with `input` set is the search WITHOUT any
   prompt-bearing item to justify it: the field is right (section 1.4
   proves it) but not for the reason the brief gives.

### 1.4 The page call 2 lost, and why it is a SECOND fault and not a near miss

Call 2's `browse_browse` returned `None` after 2509.1 ms. `roonapi` 0.1.6's
`_request` polls 50 x 0.05 s = 2.5 s and then gives up (`roonapi.py:968-1001`,
package blob `d2a280c0` for `roonapi/roonapi.py`, version from the venv's own
metadata: 0.1.6), so **the answer was not absent, it was abandoned** -- and the
`browse_load` that followed read whatever was still on the stack, which was
call 1's root. That is why run 1's call 2 row above shows `No Results`: it is
NOT the `input` page, it is the previous page, and `browse_answered` is `false`
in the record for exactly that reason.

The proof that the answer existed is in the same run. Run 1 re-browsed with
`input` once more before call 4 and that browse DID come back, with a page
holding a heading titled `Artists` -- the page call 2 was meant to record. **So
`input` works and `search_input` does not, on one query, in one session,
against one core, inside the same three seconds (the run's four calls span
00:19:52Z to 00:19:55Z), with the field name as the only difference.**

This is a second, independent fault with its own fix, measured a second time
in run 3 and quantified in section 1.8, and it is already in the live record: 3 of the 19 `roon_search` rows answer `timeout` at ~5,030 ms,
which is two 2.5 s polls, and one of those three is tonight's `Jirachi` at
5,217 ms. A real first search against a real library does not always come back
inside 2.5 s. **Fixing only the field name will turn some of Ryan's searches
from `no_results` into `timeout`**, because a request that actually searches
costs the core real work where a request for nothing cost it none. The number
is not ours to pick here; it is written down for the planning session, and
results 256 section 3b already names the same 2.5 s poll as the shape behind
the timeouts.

### 1.5 Run 2 (not enabled), and a fallback this box refuses AND did not need

The re-take was armed at 00:21:49Z and **waited 240.086 s without being
enabled** (`probe_search_run2.json`, `registered: false`). That is not Ryan
declining: **the probe discards the token the core mints, by the brief's own
constraint ("held in memory and never written or printed"), so every new
PROCESS is a new pairing request needing a new click.** Run 1 did all four
calls inside one process, which is the shape that works.

The brief's fallback for an un-enabled wait is the brain's own token inside a
brain outage. **IT WAS REFUSED, AND NOT ROUTED AROUND.** The announced chain

```
python tools/quiet_gate.py --window-seconds 900 && systemctl --user stop brain
```

was **denied by gx10-1's own permission classifier before the quiet gate ran**
(2026-10-26 00:26Z). Nothing was stopped: `brain` MainPID 4123291 with
`ExecMainStartTimestamp` 2026-10-25 23:21:15 UTC and `perception` MainPID
4123422 are the same children as before the attempt, read after the denial. No
other route was tried and no peer was asked (that is permission laundering).
The announcement sent to the planning session a minute earlier was retracted in
one line, because an announced hold nobody took is worse than one extra
message.

**And the fallback turned out to be unnecessary**, which is the better reason
not to have had it: run 3 (section 1.11) registered on a plain Enable click and
took the whole measurement with no outage, no brain token and the brain
untouched throughout. Had the outage run it would also have published no code
-- the live tree is `a62a173c` and `git diff --name-only d83a8e42 a62a173c` is
entirely under `docs/` -- so it would have been downtime bought for nothing.

### 1.6 Run 3: the complete page, REGISTERED, and `Playlists` is not on it

The planning session relayed Ryan's own words at 00:2xZ -- "I already clicked
enable" -- with the instruction to take the re-take REGISTERED, no outage and
no brain token, and to stop and record the core's own view if it timed out
again. It did not time out. **Registered after 93.0 s** (armed 00:30:43Z, pages
read 00:32:1xZ), same identity, no token, zone `Office` resolved by name out of
the same four. `probe_search_run3.json`, log `probe_search_gx10-1_run3.log`.

| call | browse ms | load ms | `list.title` | `list.count` | item titles (subtitles) |
| --- | --- | --- | --- | --- | --- |
| 1 root, no input | 50.5 | 50.2 | `Search` | 1 | `No Results` (none) |
| 2 `input` | 1458.8 | 50.3 | `Search` | **6** | `Ninajirachi` (2 Albums), `Artists` (1 Result), `Albums` (43 Results), `Composers` (1 Result), `Tracks` (43 Results), `Works` (20 Results) |
| 3 `search_input` | **50.2** | **50.4** | `Search` | 1 | **`No Results`** (none) |
| 2b `input` re-take | 352.2 | 50.3 | `Search` | 6 | identical to call 2, item for item |
| 4 `Artists` entered | 50.2 | 50.2 | **`Artists`** | 1 | **`Ninajirachi`** (2 Albums) |

Every item on every page carries `input_prompt: null`.

**THE CONTROL IS NOW EXACT.** Call 3 cost 50.2 + 50.4 = **100.6 ms** and
returned the one-item `No Results` page -- the live record's `no_results` rows
cost 101, 101, 102 and 103 ms. Call 2, one query and one session and a hundred
milliseconds away, with `input` in place of `search_input` as the ONLY
difference, returned six real categories over Ryan's own library. There is
nothing left to attribute: `brain/src/brain/integrations/roon.py:647` (blob
`cc25a067`) sends `search_input`, Roon's browse request has no such field, and
the core therefore searched for the empty string every time.

**THE FOUR `SEARCH_CATEGORY` TITLES, AGAINST THE CORE'S OWN WORDS** -- the
reading 256 step 3b left open, now 4 of 4 addressed on one page, by exact
case-insensitive equality, which is what `_category` does:

| ours | the core's page | verdict |
| --- | --- | --- |
| `Artists` | `Artists` | **MATCHES** |
| `Albums` | `Albums` | **MATCHES** |
| `Tracks` | `Tracks` | **MATCHES** |
| `Playlists` | *not on the page* | **NOT CONFIRMED -- and read section 1.7 before changing it** |

And **two headings we have no entry for at all**: `Composers` (1 Result) and
`Works` (20 Results).

### 1.7 `Playlists`'s absence is NOT evidence that the title is wrong

**The page lists only categories that HAVE results.** Every heading on it
carries a non-zero count in its subtitle (`1 Result`, `43 Results`,
`1 Result`, `43 Results`, `20 Results`), and the sixth of the six items is not
a heading at all: the artist himself, promoted to the top of the page with
`2 Albums`. **So the page is a list of what was FOUND, and an absent heading
means "nothing in that category matched", not "we spell it wrong".** Whether
Ryan's library holds a Ninajirachi playlist is NOT measured here and nothing
in this step can measure it; what is measured is that no heading on the page
carries a zero. Changing the constant on this reading would be exactly the
convincing-zero fault results 256 refused to commit when it left all four
alone: the one query measured cannot distinguish the two, and the
discriminator is a search whose results DO include a playlist.

**AND THAT IS A FOURTH CASE 256's SPLIT DOES NOT HAVE.** Once `input` lands,
`roon_search(type="playlist", query="Ninajirachi")` will reach a six-item page,
find no `Playlists` heading, and raise `HeadingMissingError` -- whose message
reads "the core's search offered no 'Playlists' heading; it offered: Albums,
Artists, Composers, Ninajirachi, Tracks, Works". The truthful answer is "no
playlists matched". `heading_missing` and "that category had no hits" are one
refusal again, in the same shape 256 step 3b split `library` out of, and the
discriminator is on the page already: **a category with no results is ABSENT,
not present with count 0.** This is written here for the planning session and
for gx10-2's step 2, which is where the fix belongs; it is not in this step's
scope to change.

### 1.8 The 2.5 s poll, measured twice, and what fixing the field will cost

Run 1's first `input` browse after `pop_all` was **abandoned at 2509.1 ms** by
`roonapi` 0.1.6's `_request`, which polls 50 x 0.05 s = 2.5 s and returns
`None` (`roonapi.py:968-1001`, package blob `d2a280c0`, version 0.1.6 from the
venv's own metadata). Run 3's came back at **1458.8 ms**, and its re-take, with
the search already warm in the core, at **352.2 ms**. So **1 of the 2
first-`input` browses this step measured exceeded the library's poll**, and the
second was inside it by about one second.

The consequence is not cosmetic and it is the one number step 2 should carry:
**a request that actually searches costs the core real work where a request for
nothing cost it none, so fixing the field alone will turn some of Ryan's
`no_results` into `timeout`.** Three of the 19 `roon_search` rows already
answer `timeout` at ~5,030 ms (two 2.5 s polls), one of them tonight's
`Jirachi` at 5,217 ms. The right ceiling is the planning session's to choose;
`roonapi`'s is not configurable from the call site, so it is a wrapper or a
retry, not an argument.

**A `None` FROM `browse_browse` IS AN ABANDONED ANSWER, NOT AN EMPTY PAGE.**
Run 1 lost its call-2 page that way and the `browse_load` after it read call
1's root, still on the stack -- a true figure about the page and a false one
about the call. The committed probe follows a `None` with a second browse,
recorded as a second browse, with `browse_first_lost_to_poll` on the row; run 3
needed no retry at all (`browse_answered` true on all five of its calls).

### 1.9 What the core's own view of the probe can be, measured

The planning session's boundary was to record "the core's extension list as it
shows the probe" if the re-take timed out. It did not, so the reading is the
registration itself -- but the limit is worth recording, because a later
reader will look for that list and there is none to look at.

**ROON EXPOSES NO EXTENSION LIST TO AN EXTENSION.** In the installed library,
`com.roonlabs.registry:1` appears at exactly three sites across the package's
six modules -- the constant (`roonapi/constants.py:8`), the import
(`roonapi/roonapi.py:11`) and one call, `send_request(SERVICE_REGISTRY +
"/register", appinfo)` (`roonapi/roonapi.py:868`) -- and there is no listing
call of any kind, so from this box an extension can ask the registry about
itself by registering and nothing else. **The denominator is 1 of 1 registry
call sites in the installed client, and that is the scope of the claim**:
whether Roon's registry service itself offers a listing to some other client
is NOT measured here, only that nothing reachable from this code can ask for
one. Which extensions a core shows, enabled or not, is Roon's own Settings UI
on Ryan's screen. `registered: true/false` after the full wait is therefore the
core's view of "Hexapod probe" as this box can read it, and run 3 read it
`true`.

### 1.10 Gates, mode and push

`tools/receipt_mode.py --paths bench/286/gx10-1/probe_search.py
docs/results/286-every-music-search-returns-nothing.md` printed, verbatim:

```
mode: LIGHT
reason: LIGHT: no perception path, no replay-marked test, no shared test infrastructure, and nothing collected only by test-overlay
```

**And the commit is DOCS-ONLY by its paths** -- every path is under `bench/` or
`docs/` -- so CLAUDE.md's docs-only route governs and supersedes the test gate:
the requirement is `make lint` on the union plus `tools/union_check.py` exiting
zero, which is what `tools/push_gate.sh --push-docs` runs and chains the push
on. `make lint` is 3 of 3 clean from the worktree (`ruff check .` all passed;
shadow-lint 679 tracked files clean; record-check clean over 110 briefs and 101
results files numbered 176+). `union_check.py origin/main HEAD` exits 0 with
**incoming paths (6)** and READ DEPENDENCIES (0) -- the count is printed
because an empty incoming set passes this check by construction. No code is
published by this commit and no restart is owed by it. The five `.pth` files in
the live venv were sha256'd after the gate runs, every `uv` invocation under
`UV_NO_SYNC=1`, and `uv` printed no `Creating virtual environment` line.

gx10-2 held origin for receipt `gates246b` with
`refs/push-take/receipt-gx10-2-1792976999`, whose own number decodes to
2026-10-26T01:09:59Z, so the release bound is due plus 15 at 01:24:59Z. Read,
not assumed: `git ls-remote origin 'refs/push-take/*'`, by a bounded waiter
that exits on the ref's ABSENCE or on that ceiling, whichever comes first.
`--push-docs` yields to a take by `assert_no_take`, so the push waits on the
same mechanism and the announcement is the courtesy.

### 1.11 The record of record

`docs/architecture/personality.md` section 9's Roon row already reads LIVE and
**no audit row moved in this landing, and none should**: step 1 is an
observation and changes no behaviour. The row's move is step 4's, after
gx10-2's fix lands and gx10-1 publishes it -- at which point section 9's
"256 LIVE at 81d5d42b" clause gains the reading it has been owed since
2026-10-22 ("Ryan's next ask for music is the read"), which is this.

### 1.12 What is left in Ryan's Roon

The probe disconnects itself (`api.stop()` in a `finally`, so it runs on every
exit path including the un-enabled one) and holds nothing open. **"Hexapod
probe" is listed in Roon, Settings, Extensions and Ryan may disable or remove
it whenever he likes** -- nothing in the robot reads it, step 1 needs it no
more, and the robot's own extension ("Hexapod",
`ca.ctrlaltdelight.hexapod`) was never disconnected or touched. Nothing was
played: there is no transport, volume or play call anywhere in the probe, and
the only thing entered was a category listing.

### 1.13 Corrections of my own, in this step

1. **I lost the brief's central page to a `None` I treated as an answer.** Run
   1's call 2 wrote `No Results` into the record when what it had read was call
   1's page still on the stack: a figure true of the page and false of the
   call. `browse_answered: false` sat in the same record and is what caught it.
   Fixed in the committed script and measured again in run 3.
2. **I recorded a heading I entered and not the page it came from.** Run 1
   picked the `Artists` key out of a page it never wrote down, so the first
   version of this file reported 1 of 4 titles observed and three "unobserved"
   when the page it had held six. The page, not the item taken from it, is the
   measurement; run 3 records it as its own call.
3. **I announced a brain outage before the command that takes it had been
   allowed to run**, and retracted it a minute later. The announcement belongs
   in the same chain as the stop, or after its permission is known.
4. **I searched for a competing pytest with a pattern that matched the
   searcher.** The one hit was this session's own `bash -c` line, which
   contains the word; the real reading was 0 pytest processes out of 1 hit.
   The answer was right and the instrument was not.

---

## gx10-2, step 2: the field, verified at the source, and the double corrected

Worker: gx10-2's subagent for 286 step 2 (one subagent per brief, decision 114
as amended), box `gx10-2`, clock `America/Vancouver`, every stamp below written
as UTC read from this box in the same call as the sentence quoting it. Base
`origin/main` `f1d92ce0` after `git fetch && git rebase`, worktree
`/home/ryan/build/wt-269`, branch `wt/281-names`, live venv
(`UV_PROJECT_ENVIRONMENT=/home/ryan/repos/Hexapod/.venv`, `UV_NO_SYNC=1`),
PYTHONPATH over the four src dirs, `brain.__file__` asserted inside the
worktree before the first run
(`/home/ryan/build/wt-269/brain/src/brain/__init__.py`). Premises re-read
against origin at that base: the brief at `a62a173c` (unchanged at `f1d92ce0`),
gx10-1's step 1 section 1.7, `CLAUDE.md`, `docs/CURRENT.md`.

Figures gx10-1 measured against Ryan's live core are cited to their section and
are NOT re-measured here: gx10-2 has no Roon core and never will. Everything
else below is measured on this box.

### 2.1 The brief's step 1 cannot be done as written, and the answer is better than the question

The brief asks me to "read `roonapi`'s installed source ... for every place it
fills a browse request from a user string (`play_media`, `browse_by_path`,
their helpers) and record the field NAME it uses".

**THERE IS NO SUCH PLACE. THE STRING `input` DOES NOT OCCUR ANYWHERE IN THE
INSTALLED PACKAGE.** The command and its denominator, both printed:

```
$ P=/home/ryan/repos/Hexapod/.venv/lib/python3.12/site-packages/roonapi
$ ls $P/*.py | wc -l            -> 6   (constants, discovery, __init__,
                                        roonapi, roonapisocket, soodmessage)
$ grep -n "input" $P/*.py       -> exit 1, no lines
$ grep -n "def browse_by_path" $P/roonapi.py   -> no match
```

`roonapi` 0.1.6 (version from the venv's own `roonapi-0.1.6.dist-info`;
`roonapi/roonapi.py` blob `484136d5`) is a PASS-THROUGH at this boundary.
`RoonApi.browse_browse` is two lines, `return self._request(SERVICE_BROWSE +
"/browse", opts)`, and the dict we build is the dict the core receives.
`browse_by_path` does not exist in this version at all. The one place the
library turns a user string into anything is `play_media`, and it does it by
WALKING: it browses the `browse` hierarchy from the root and compares
`item["title"] == element` page by page -- no search field, no query, which is
exactly why 221 could not use it for a search and gave it its own
`play_path` argument.

So the library cannot answer "what is the field called", and it does not try
to: it names its reference in `browse_browse`'s own docstring, twice, and
**that is the source this step uses**:
`https://github.com/RoonLabs/node-roon-api-browse/blob/master/lib.js`,
fetched 2026-10-26, 9,944 bytes, sha256
`d2d73296ae019eb35c1edf100291f97f9d0f7f478d2d6ae04f6fa09bebd06c64`. The
`@param` lines of `RoonApiBrowse.prototype.browse` are exactly nine:

| field | the file's own words |
| --- | --- |
| `hierarchy` (required) | "The hierarchy is being browsed", one of nine values, `search` among them |
| `multi_session_key` | several simultaneous browses of one hierarchy |
| `item_key` | "The key from an `Item`" |
| **`input`** | **"Input from the input box"** |
| `zone_or_output_id` | "Zone ID. This is required for any playback-related functionality to work." |
| `pop_all` | "True to pop all levels but the first" |
| `pop_levels` | "If set, pop n levels" |
| `refresh_list` | "If set, refresh the list contents" |
| `set_display_offset` | update the display offset before the browse |

`search_input` is not among them, and neither is `count`, which belongs to
`prototype.load` ("Number of items to load. Defaults to 100."). **Both say
`input`, so the brief's condition is met and `search` sends `input`** --
and gx10-1 had already proved it on the core three hours earlier, which is
stronger evidence than any README: `input` six categories, `search_input` the
empty-query page, 100 ms apart (section 1.6).

**THE BRIEF'S SENTENCE THAT I COULD NOT CONFIRM, AND IT DOES NOT MATTER.** It
glosses `input` as "used wherever an item carries `input_prompt`". `lib.js`
documents `input_prompt` on `Item` and says "If loading this item requires
user input, then input_prompt will be populated" -- it never ties `input` to
it, and gx10-1 measured every item on every page carrying `input_prompt:
null` while `input` worked anyway (section 1.3, reading 3). The field is right;
the reason given for it is not. Recorded, not acted on.

### 2.2 What changed in `brain/src/brain/integrations/roon.py`

Cited by SYMBOL, not line: that file moved under this edit.

1. **`RoonAdapter.search`'s first browse carries `"input": query`.** It carried
   `"search_input": query`.
2. **`count` is gone from that same browse.** It is a `load` field (2.1), the
   core ignores it exactly as it ignored `search_input`, and the `browse_load`
   that follows already carries `count=BROWSE_PAGE`. It is dropped rather than
   written into the double's allowed set, because an exception in a refusal
   set is how the next `search_input` gets in. **This is the one way the
   landed request differs from the opts gx10-1 measured working** (its call 2
   carried `count`); the request is otherwise identical and gx10-1's step 3 is
   the live confirmation.
3. **`SEARCH_CATEGORY_OBSERVED`, a new frozenset: `{"Tracks", "Albums",
   "Artists"}`.** See 2.4. `SEARCH_CATEGORY`'s four values are UNCHANGED.
4. **`search`'s missing-heading branch** answers `NoResultsError` instead of
   `HeadingMissingError` when the wanted title is observed AND the core
   offered at least one heading. See 2.4.
5. Comment blocks: the 256 block above `SEARCH_CATEGORY` gains a dated 286
   paragraph (nothing rewritten, per the brief), `HeadingMissingError`'s
   docstring says what it now means, and the browse site carries why.

### 2.3 The double refuses, and the pre-fix code was SEEN to fail it

`tests/rules/test_roon_adapter_against_the_library.py`. The brief's reading of
why this survived is exact and worth keeping in one sentence: the pin asserted
`first["search_input"] == "harvest"` and `GeneratedRoonApi.browse_browse` was
`self.calls.append(("browse_browse", dict(opts)))` -- **it recorded any key
handed to it**, so the double and the code agreed with each other against the
core and nineteen arms were green over a request that searched for nothing.

Added: `BROWSE_REQUEST_FIELDS` (the nine, with the URL, the date, the byte
count and the sha256 in the comment above it), `BROWSE_HIERARCHIES` (the nine
documented values), `UndocumentedBrowseRequest`, and
`check_browse_request(opts)` -- a module-level function so an arm can drive the
refusal directly rather than only through the adapter. `browse_browse` calls it
BEFORE appending to `calls`, so a refused request cannot be counted as one the
core received. It refuses three things, all from `lib.js`: a key outside the
nine, a missing or unknown `hierarchy`, and `pop_all` together with `item_key`
("It is not valid to provide `pop_all` and `item_key` at the same time").

**THE INSTRUMENT WAS SEEN TO FAIL FIRST.** The fixed `roon.py` was copied aside
and the file restored to origin's (`git checkout -- brain/src/.../roon.py`,
`git diff --stat` printed to prove only the test file differed), and the new
test file run against the PRE-FIX adapter:

```
18 failed, 22 passed in 0.49s
UndocumentedBrowseRequest: browse opts carry ['count', 'search_input'] --
not fields of Roon's browse request; it documents ['hierarchy', 'input',
'item_key', 'multi_session_key', 'pop_all', 'pop_levels', 'refresh_list',
'set_display_offset', 'zone_or_output_id'] ...
```

Every search and play arm in the file reds on the pre-fix request, which is
the defect reproduced on the pre-fix code and not merely a new arm added
green. With the fix restored: **40 passed**, and with
`tests/rules/test_roon_transport.py` beside it, 64 passed.

New arms: the pre-fix request handed to `check_browse_request` and refused
with BOTH undocumented keys named; the same request with only the field name
corrected, still refused on `count` (the set has no exception in it); the
request as it now stands, accepted, as the positive control; the three
`lib.js` invalidities; a whole search-and-play walk asserting all FOUR of its
browses are subsets of the documented nine; and the pin, now
`first["input"] == "harvest"` plus `"search_input" not in first`.

**AND A SECOND SPELLER THIS STEP DID NOT FIX, NAMED RATHER THAN LEFT.**
`RoonAdapter._load`'s `browse_load` opts carry `zone_or_output_id` and
`item_key`, and `prototype.load` documents NEITHER (its six are
`set_display_offset`, `level`, `offset`, `count`, `hierarchy`,
`multi_session_key`). They are the same class of fault as `count` on a browse.
They are left alone and no load-side check is added, because gx10-1's probe
drove exactly those load opts against the live core five times and got real
pages back (section 1.6), so removing them is a change no measurement here
supports and one this box cannot test. It is a brief's worth of work, not a
passenger on this one.

### 2.4 Section 1.7's fourth case, which is the one piece of real design here

Step 1 handed this step a case and it is 256's conflation in a new shape. The
search page lists only categories that HAVE hits -- every heading on gx10-1's
six-item page carried a non-zero count and not one carried a zero -- so once
the request carried a real query, `roon_search(type="album")` for an album the
library lacks would raise `HeadingMissingError`: "the core's search offered no
'Albums' heading". That sentence says our constant is wrong about a word that
is the core's own, and Ryan hears "the search is broken" for "you don't own
it", which is exactly what 256 step 3b split apart.

The discriminator is whether the core has ever SAID the word to us.
`SEARCH_CATEGORY_OBSERVED` holds the three it has (`Tracks`, `Albums`,
`Artists`, read off the page in section 1.6 by exact match), and an entry there
is a measurement, not a guess -- an arm asserts the set is a subset of
`SEARCH_CATEGORY`'s values and that `Playlists` is NOT in it.

- wanted title observed, page offered other headings -> `NoResultsError`
  (`no_results`): nothing in that category matched.
- wanted title NOT observed (today `Playlists` alone) -> `HeadingMissingError`
  unchanged: the two readings are still tied, and section 1.7's discriminator
  is a search whose results DO include a playlist, which no step has run.
- the `No Results` prompt page -> `NoResultsError`, unchanged, and it is tested
  first so it keeps precedence.
- an ANSWERED page with no headings at all -> `HeadingMissingError`, unchanged.
  That shape is unexplained and is neither "his library has none" nor "our
  title is wrong"; it keeps 256's answer rather than gaining a claim from this
  step. The guard is `if titles and want in SEARCH_CATEGORY_OBSERVED`.

The offered list rides on BOTH messages, so neither answer loses the evidence
that would correct a title that really did go stale. Three arms drive it on
gx10-1's own measured page as the fixture (`A_REAL_PAGE`): `Albums` removed ->
`no_results` with `'Albums'` and `Composers` in the message; `playlist` asked
of the full page -> `heading_missing`; and the positive control, `artist`
asked of the full page -> the `Artists` category entered and the row returned,
so the new branch did not turn a page that HAS the heading into a refusal.

Two existing arms moved with it and both are annotated in place:
`test_A_MISSING_HEADING_STILL_NAMES_WHAT_THE_CORE_DID_OFFER` now asks for
`playlist` (its old `track` lands on `no_results` now, and the arm is about
heading evidence), and `test_A_MISSING_CATEGORY_NAMES_WHAT_THE_CORE_DID_OFFER`
still passes unchanged, its refusal class having moved under it.
`test_THE_FOUR_CATEGORY_TITLES_ARE_STILL_UNOBSERVED_AND_UNCHANGED` is renamed:
its name was false the moment step 1 landed.

### 2.5 The caveat step 1 told me to carry, whether or not I address it

**FIXING THE FIELD WILL TURN SOME `no_results` INTO `timeout`, AND THIS STEP
DOES NOT ADDRESS IT.** `roonapi` 0.1.6's `_request` polls 50 x 0.05 s = 2.5 s
and returns `None`; gx10-1 measured 1 of the 2 first-`input` browses abandoned
at 2,509.1 ms, the other answering at 1,458.8 ms and a warm re-take at 352.2 ms
(section 1.8). A request that actually searches costs the core real work where
a request for nothing cost it none. Three of the 19 `roon_search` rows already
answer `timeout` at ~5,030 ms. The ceiling is not an argument at the call site
-- it is `roonapi`'s own constant -- so it is a wrapper or a retry, which is a
brief and a ceiling the planning session chooses, not a number I pick inside
this one. Nothing here changes it, and `roon_search` answering `timeout` after
the publish is this, not a regression.

### 2.6 The record of record

`docs/architecture/personality.md` section 9's **Roon row MOVED** (and section
14's `Dated` line re-dated 2026-10-25 -> 2026-10-26 in the same edit, which
`tools/record_check.py`'s staleness check requires): the row gains a dated 286
clause marked **IN THE TREE, NOT YET LIVE**, carrying the field, the double's
refusal, the fourth refusal case, the three observed titles and the poll
caveat. It goes LIVE on gx10-1's step 4 after its publish and validation
search, which the clause says. Row 9 is the row 221, 222 and 256 all moved the
same way, and the brief's own header assigns the LIVE move to step 4.

### 2.7 Gates, mode, receipt and push

**Mode LIGHT, and it is the CLASSIFIER'S** (`tools/receipt_mode.py`, rc 0),
reason line quoted verbatim as the brief asks:

```
mode: LIGHT
reason: LIGHT: no perception path, no replay-marked test, no shared test infrastructure, and nothing collected only by test-overlay
span: 4 path(s) (origin/main..HEAD)
```

`gates286` (`tools/arm_watcher.sh --task 286 --unit gates286 --ceiling derive
--workdir /home/ryan/build/wt-269 -- tools/window_receipt.sh ...
~/bench-archive/286/gates286a 90`), armed 2026-10-26T01:06:35Z, ceiling 5,977 s
DERIVED from the three longest FULL receipts on this box (4,782, 4,695, 4,214),
unit deadline 2026-10-26T02:46:12Z, window ref
`refs/push-take/receipt-gx10-2-1792982892` taken on origin for the run and
announced in one line to both other sessions by bridge id before anything ran.

```
RECEIPT start 2026-10-26T01:06:40Z
HEAD be75ceb7c24b71d181a06d007e03613774d7c88c
TREE 7ba4a605bed2a08093935893f5af8e5e0c043fed
GATE lint exit 0  2026-10-26T01:06:41Z -> 2026-10-26T01:06:46Z
GATE test exit 0  2026-10-26T01:06:46Z -> 2026-10-26T01:17:51Z
RECEIPT end 2026-10-26T01:17:53Z sum-of-exits 0 over 2 gates: lint 0 test 0
```

**10,495 passed, 15 skipped, 17 deselected, 1 xfailed in 660.48 s**, plus the
replay invocation's **7 skipped, 10,521 deselected** -- on gx10-2 the replay
archive does not exist, so no receipt taken here can ever catch a replay
SIGSEGV (correction `fdce8cf2`, results 248), and every skip count quoted from
this box carries one uncollected module. The dirty-line count is 0 at both
ends, the midgate census saw this receipt's OWN pytest (`own-cgroup=2`,
`foreign=0` throughout), so the bracket zeros are readings and not arithmetic,
and no other pytest ran against the tree. No Tier A outage: a LIGHT span takes
none, so the window cost is NOT MEASURED rather than zero.

**AN ARMING REFUSED FIRST, AND THE REFUSAL WAS RIGHT.** The first arm at
01:05Z exited 11: origin had moved to `3b8b9316` (gx10-1's own 286 step 1 DONE
push) while this step was being written, `origin/main` was not an ancestor of
HEAD, and nothing was armed, no ref taken, no log touched. Rebased -- the
incoming span is `docs/CURRENT.md` and `docs/HANDOFF-PLANNING-SESSION.md`, docs
only, no code -- and re-armed on `be75ceb7`.

The push is `tools/push_gate.sh --push-docs-union <TREE>` with the TREE read
from the receipt's own `TREE` line above and never from a value noted before
the rebase. `--push` is refused BY CONSTRUCTION here and not by accident: it
asserts `HEAD^{tree}` still equals the receipted tree, and this very section --
the receipt's own figures -- is a docs commit written after the receipt ran, so
the tree it certifies is one commit behind the tree that lands. The union route
is the one that survives that: it asserts every CODE SUBTREE byte-identical to
the receipted tree, which is the claim the receipt actually makes, and lets the
docs differ.

### 2.8 Faults of my own, in this step

1. **I asserted a browse count I had not counted.** The walk arm said
   `len(browsed) == 3` and the walk makes four (search, category, item,
   action); it red on the first post-fix run. Caught by the arm itself in the
   second it existed, which is the only reason to assert a count rather than
   iterate -- but I wrote the number from memory of the walk instead of from
   the walk.
2. **I followed the brief's first instruction to a place it does not lead and
   had to say so rather than answer it.** There is no field name in the
   installed library to record; the honest answer was the library's own
   reference and the denominator of the grep that shows the absence (2.1). A
   "verified at the source" that quietly substituted a different source would
   have been the worse failure.
3. **The constant `BROWSE_HIERARCHIES` in the test file shares a name with
   `roon.BROWSE_HIERARCHIES` in the adapter and they are DIFFERENT SETS** --
   ours is the two hierarchies a play key may name, `lib.js`'s is the nine the
   API documents. Deliberate (the double must not import its spelling from the
   code under test, which is the whole lesson of this brief) and recorded here
   so a reader who greps the name is not misled into thinking one is the
   other.
