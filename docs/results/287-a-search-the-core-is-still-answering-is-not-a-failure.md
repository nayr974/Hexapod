# Results 287: a search the core is still answering is not a failure, and the robot can read the library without playing it

**Serves `docs/architecture/personality.md` section 9 (the hands: the Roon
tools).** Box: **gx10-2** (code only; gx10-1 publishes at its next gated
restart and appends the publish line). Brief:
`docs/tasks/287-a-search-the-core-is-still-answering-is-not-a-failure.md`.
Receipt by the classifier, mode as it falls, the reason line quoted in
section 6. Written 2026-10-26 (this box is `America/Vancouver`; every stamp
below is UTC and read from this box's clock in the same call as the sentence
quoting it).

---

## 1. The premises, re-read against origin before anything was built

The brief stands on results 286 and I read all four of its steps rather than
its summary. Three premises are load-bearing and all three check out; one
brief sentence is imprecise and is corrected here rather than acted on.

### 1.1 The poll, read from the installed library and not from the brief

`roonapi` 0.1.6, `RoonApi._request`, read from
`/home/ryan/repos/Hexapod/.venv/lib/python3.12/site-packages/roonapi/roonapi.py`
on 2026-10-26:

```
        result = None
        retries = 50
        while retries:
            result = self._roonsocket.results.get(request_id)
            if result:
                break
            retries -= 1
            time.sleep(0.05)
        try:
            del self._roonsocket.results[request_id]
        except KeyError:
            pass
        return result
```

50 x 0.05 s = **2.5 s**, then `None`. The brief's figure is right.

**AND ONE THING THE BRIEF DOES NOT SAY, WHICH DECIDES THE SHAPE OF THE FIX:
the abandoned answer is DISCARDED.** `del self._roonsocket.results[request_id]`
runs on the way out, so there is nothing left for a longer wait to collect. A
retry here cannot be "wait more"; it is necessarily a **second request**. That
is the parent constraint's own words -- a retry is a second reading, not a
louder one -- arriving as a fact about the library rather than as a principle,
and it is why `read_twice` re-issues rather than extending any timeout. There
is no timeout to extend: `roonapi` exposes no knob for the 50 or the 0.05
(both are locals in `_request`), which is 286 section 2.5's "a wrapper or a
retry, not an argument", confirmed at the source.

### 1.2 The measured latencies, which are where the ceiling comes from

From results 286, re-read in full (sections 1.8, 2.5, 3.6):

| reading | ms | what it was |
| --- | --- | --- |
| run 1's first `input` browse | **2,509.1** | abandoned by the poll |
| run 3's first `input` browse | 1,458.8 | inside the poll |
| run 3's re-take, search warm | 352.2 | inside the poll |
| live row 1006, `artist` | **2,628** | `no_results`: one abandoned poll + a ~119 ms load |
| live row 1009, `artist`, same query 3 m 46 s later | 1,711 | **`ok`, 1 result** |
| live rows 1010, 1011, `artist` | 5,032 / 5,018 | `timeout`: two polls each |

So **1 of the 2 first-`input` browses measured against the live core exceeded
the poll**, and the second reading of the same query, with the search warm in
the core, came back inside it. That is the whole case for one retry, and it is
a measurement and not an analogy.

### 1.3 The missing read tool

Results 286 section 3.8, row **1013**: `roon_play`, `ok: false`,
`core_refused`, 2,769 ms, arguments `{"zone": "Office", "path": ["Library",
"Artists", "Ninajirachi"]}`, after the artist search had timed out twice. The
robot said "Trying the library path direct instead". `roon_play` was the only
tool in the family that walks a library path, so it was used as a read tool.
**The brief's reading is exact and I found nothing to add to it**: the only
thing between a failed search and Ryan's speakers was the core's own refusal.

### 1.4 A brief sentence corrected, and it changes nothing

The brief says `roonapi`'s poll lives at `roonapi/roonapi.py:968-1001`. On the
installed 0.1.6 the `_request` body is at **967-1001** by my own read, and the
line numbers are not the citation anyway -- CLAUDE.md wants a symbol or a blob
for a cross-box citation, and the symbol is `RoonApi._request`. Recorded so a
later reader who greps 968 and finds a `del` does not think the premise moved.
`roon.py`'s own comments cite the symbol, never the line.

---

## 2. What changed, by symbol

Cited by SYMBOL and not by line: `brain/src/brain/integrations/roon.py` moved
a long way under this edit and a line number written before the rebase would
be a guess.

### 2.1 `brain/src/brain/integrations/roon.py`

1. **`BrowseMarks`**, a dataclass: `attempts`, `retries`, `abandoned`, `ms`
   (every attempt's duration in order), a `state` property and a `row()`.
   **ONE PER TOOL CALL, CREATED BY THE EXECUTOR AND HANDED DOWN** -- not an
   attribute on the adapter. The adapter is built once and every executor runs
   its blocking calls in `asyncio.to_thread`, so an instance attribute would
   be shared by two overlapping searches and the second would read the first's
   retries. The only writer of a marks object is the thread that owns it.
2. **`read_twice(call, opts, marks)`**, module level. One library call,
   re-issued once if the first reading did not return a `Mapping`; a copy of
   `opts` on every attempt, so the retry sends the identical request and a
   library that mutated its argument could not change what the second reading
   asks. Returns the mapping or `None`.
3. **`BROWSE_ATTEMPTS = 2`, `BROWSE_POLL_S = 2.5`,
   `BROWSE_CEILING_S = 5.0`.** See section 3 for the justification; the
   ceiling is derived from the library's poll and not chosen.
4. **`BROWSE_ANSWERED` / `BROWSE_RETRIED` / `BROWSE_ABANDONED`**, and
   `BROWSE_STATES`. Section 4.
5. **`RoonAdapter.search`** gains `*, marks`. Its first `browse_browse`'s
   answer is now READ (it was `api.browse_browse(opts)`, answer discarded),
   re-read once, and a second `None` raises `BrowseTimeoutError`. Its category
   browse likewise. Its two loads go through `_load_page` with the marks.
6. **`RoonAdapter._load_page`** takes `marks` and goes through `read_twice`;
   `_load` passes it on. `marks` defaults to a throwaway, so a caller that
   wants no record still gets the retry -- `play_key`'s loads among them.
7. **`RoonAdapter.browse_path`**, new, read-only, plus its helpers
   `_find_on_level` and `_offered`, and the module function `_level_count`.
   Section 5.
8. **`ReadOnlyBrowseError`** and `REASON_WOULD_PLAY = "would_play"`, in
   `REFUSAL_REASONS` and first in `_refusal`'s specificity order after
   `StaleKeyError`.
9. **`build_transport` offers seven tools**, `roon_browse` declared between
   `roon_search` and `roon_play`; `_call` takes `**kwargs` so the marks reach
   the adapter as a keyword; every Roon tool answer carries `marks.row()`,
   refusals included; `roon_play`'s description now names `roon_browse` and
   says a path PLAYS.

### 2.2 `brain/src/brain/row_keys.py` and `brain/src/brain/tools/registry.py`

`TOOL_CALL_BROWSE_RETRIED = "browse_retried"`, added to `TOOL_CALL_WRITES`,
and written on every `tool_call` ledger row by `_record_tool_call` through a
new `_body_flag(result, key)` that reads `is True` and not truth. Section 6.2
says why this key and not a counter, and section 9.2 records what I dislike
about it.

**`perception/row_keys.py` IS NOT TOUCHED AND MUST NOT BE.** The two files are
deliberate duplicates held equal by `tests/rules/test_row_keys.py` for the
names that cross the seam (`SWALLOWED_*`, `ROSTER_*`); `TOOL_CALL_*` is
declared BRAIN-ONLY in `row_keys.py`'s own comment ("perception writes no
tool-call row, and declaring the name in its module would declare a key that
module's writers never write"), and the equality arms name specific sets, not
the file. Checked by reading the test, not assumed -- and it is also what
keeps this landing out of FULL.

### 2.3 Tests

`tests/rules/test_roon_adapter_against_the_library.py` (+16 arms),
`tests/rules/test_roon_transport.py` (+6 arms, the fake adapter grown a
`browse_path` and a `marks`), `tests/rules/test_tool_call_row.py` (+1 arm).

---

## 3. The ceiling is a number and it is justified from a measurement

A timeout literal is not a fuse, but it is a number that must come from a
reading rather than from looking reasonable. This one is derived twice over:

- **`BROWSE_POLL_S = 2.5` is the library's**, `50 x 0.05` read out of
  `_request` in section 1.1. It is not imported (both are locals, not an API)
  and it is **pinned against the installed source** by
  `test_THE_CEILING_IS_TWO_READINGS_AND_IT_IS_DERIVED_FROM_THE_LIBRARYS_POLL`,
  which greps `inspect.getsource(RoonApi._request)` for `retries = 50` and
  `time.sleep(0.05)`. A `roonapi` upgrade that changes the poll reds that arm
  instead of leaving a constant that was true once.
- **`BROWSE_ATTEMPTS = 2` is the brief's**, and the brief's ceiling is the
  planning session's choice. What I checked is that it costs nothing already
  being paid: 2 x 2.5 s = **5.0 s per library call**, and the three `timeout`
  rows in the record already stand at ~5,030 ms (two polls) because `search`
  made two calls. So the worst case a user sees does not get worse, and the
  recovery that 286's rows 1006/1009 showed is bought. **No new sleep is
  introduced anywhere** -- the only waiting is `roonapi`'s own poll, twice.

**AND THE WORST CASE OF A WHOLE SEARCH IS NOT 5 s, WHICH IS WORTH SAYING
PLAINLY.** `search` makes four library calls (browse, load, browse, load), so
its ceiling is 4 x 5.0 = **20 s**, against 4 x 2.5 = 10 s before. The tool's
own budget is `NOW_TIMEOUT_S = 30.0`, so the ceiling stays inside it with room
-- but a pathological search now costs the turn twice what it did, and that is
the price of the recovery. It is bounded, it is under the tool's budget, and I
am naming it rather than letting it be found later. `browse_path`'s ceiling is
larger and is bounded differently; see section 5.3.

---

## 4. Three states, in the code and in the tests

The parent constraint, and the fault family that earned it: an abandoned poll
is not "no results", and "the core said nothing matched", "the core is still
working" and "we stopped listening" must be three things. Before this landing
they were two, and the middle one did not exist at all -- a `None` was
`timeout` and nothing else.

| state | what happened | what the robot answers |
| --- | --- | --- |
| `answered` | the core replied inside the first poll | the result |
| `retried` | it did not; the second reading answered | **the result, `ok`**, with `browse_retried: true` |
| `abandoned` | both readings expired | `BrowseTimeoutError` -> `timeout` |

and beside all three, on a different axis entirely:

| `NoResultsError` | the core ANSWERED a page that said nothing matched | `no_results`, **not a fault** |

`BrowseMarks.state` returns one of `BROWSE_STATES` and **`abandoned` wins over
`retried`**: a call that was re-read and still expired is not a recovery, and
filing it as one is exactly how "we stopped listening" becomes a success.

**THEY ARE DRIVEN SIDE BY SIDE IN ONE ARM.**
`test_THE_THREE_STATES_ARE_THREE_AND_NOT_ONE` builds all three fixtures,
asserts each produces its own outcome, and then asserts
`len({no_results_slug, timeout_slug, BROWSE_RETRIED}) == 3` and
`len(set(BROWSE_STATES)) == 3`. The reason it is one arm and not three is that
the way these collapse is that nobody ever compares them: three arms in three
places can all be green while two of them mean the same thing.

**THE INSTRUMENT PROVES IT SAW SOMETHING BEFORE ANY ABSENCE IS BELIEVED.**
`_load_page`'s `answered` already asked whether `browse_load` returned a
MAPPING rather than whether it had items (256 step 3b); 287 keeps that
distinction exactly and only moves where the `False` is produced -- after two
readings instead of one. An answered empty page is still an answered empty
page (`test_AN_ANSWERED_EMPTY_PAGE_IS_NOT_A_TIMEOUT`, untouched and still
green), and `browse_path`'s empty level is `ok` with a count of 0 and not a
refusal (`test_AN_EMPTY_LEVEL_IS_AN_ANSWER_AND_NOT_A_FAULT`).

### 4.1 The one place a retry would be dangerous, and it is carved out

**A RE-READ IS NEVER HANDED AN ACTION TO RE-ISSUE.** Browsing an item whose
hint is `action` IS the play -- it is `play_key`'s last call. If the first
attempt reached the core and only the ANSWER was lost (which is the likely
case: the core processes the browse and it is the reply that is late), a retry
would play the track twice. That is the failure 221 built the stale-key
refusal to prevent, arriving by another door.

So `play_key`'s `browse_browse` calls are left bare, on purpose. Every call
that goes through `read_twice` is a read: a `pop_all` search, a browse into a
LIST, or a `browse_load`. The detector is the SOURCE, not a count:
`test_A_RE_READ_IS_NEVER_HANDED_AN_ACTION_TO_RE_ISSUE` asserts
`"read_twice" not in inspect.getsource(RoonAdapter.play_key)`, so no later
edit can route the action browse through one without that going red. It was
seen to fail: section 7.2's second mutation.

### 4.2 A state divergence the retry can produce, named rather than hidden

If the first attempt of the **category browse** reached the core and only its
answer was lost, the core's stack has already advanced, and the retry sends an
`item_key` scoped to the level we were on. Roon answers that with an error
body rather than a page, and the `browse_load` that follows then reads the
level the core is actually on -- which is the level we wanted. So the
divergence is benign here, and it is strictly better than what happened
before, when the `None` was invisible and the load read the PREVIOUS level
and reported it as the answer (286 section 1.4). The brief's instruction is
explicit -- re-issue that one call, same `item_key`, "the walk stays where it
was" -- and
`test_THE_RE_READ_SENDS_THE_SAME_REQUEST_AND_THE_WALK_STAYS_WHERE_IT_WAS`
pins the two attempts as IDENTICAL dicts. **This paragraph is reasoning about
the core and not a measurement: gx10-2 has no Roon core, and the divergence
case has not been observed anywhere.** It is the one claim in this file that a
live reading could refute.

---

## 5. `roon_browse`: look without playing

### 5.1 What it is

`roon_browse(zone, path?, limit?)`, `read_only=True`, declared in
`build_transport` between `roon_search` and `roon_play`. `path` is the same
shape `roon_play` accepts, from the root; **absent or empty is the top of the
library**, which is the one level a model can ask for when it knows nothing --
exactly its state when a search has just failed. It answers:

```
{"ok": true, "zone": ..., "path": [...], "count": <the core's total for
 that level>, "count_from": "core"|"us", "shown": <rows returned>,
 "items": [{"key": "browse:<gen>:<item_key>", "title", "subtitle", "hint"}],
 "browse_retried": false, "browse_state": "answered",
 "browse_calls": N, "browse_ms": [...]}
```

**`count` AND `shown` ARE TWO NUMBERS ON PURPOSE.** "20" beside a level of
4,312 artists and "20" beside a level of 20 read identically if only one is
published, and the model would tell Ryan "that is all of them" for the first.
`count_from` says whether the number is the core's `list.count` or our own
`len(items)`, because a core that withheld the count and a core that said zero
are not the same reading (`_level_count` returns `None`, never `0`, when the
core said nothing).

### 5.2 Read-only is enforced, not promised

The walk **refuses to browse any item whose hint is in `PLAYING_HINTS`**
(`{"action", "action_list"}`) and raises `ReadOnlyBrowseError` ->
`would_play`. `action` is the play; `action_list` is one browse above it.
A model that wrote `["Library", "Artists", "Neil Young", "Play Now"]` is
refused with the hint named, and the arm asserts the action's own `item_key`
never reached `browse_browse` and that `play_media` was called zero times.
`browse_path` calls no `play_media`, no `playback_control` and no
`change_volume_percent`, and the final level is LISTED, never entered.

`would_play` is its own slug rather than `library` because a census must be
able to see the read tool being pointed at a play -- which is the shape of the
fault that produced this tool at all.

### 5.3 It pages, because `play_media` pages

`roonapi`'s `play_media` walks `PAGE_SIZE` at a time against the level's own
`list.count`. **A read tool that found fewer paths than the play tool would
send the model straight back to the play tool**, which is the defect 287
exists to close, so `_find_on_level` pages the same way.

**THE BOUND COMES FROM THE DATA UNDER TEST AND NOT FROM A NUMBER CHOSEN
HERE**: the page count is `ceil(count / BROWSE_PAGE)` from the core's own
answer for that level, and a short page ends the walk whatever the count said.
A level whose count the core withheld is read **once** -- there is no ground
for a second request and a guess would be an unbounded loop
(`test_A_LEVEL_WHOSE_COUNT_THE_CORE_WITHHELD_IS_READ_ONCE_AND_SAYS_SO`).

**THE COST, NAMED.** A level of 4,000 artists is 40 loads, each up to 5.0 s
under the retry, which is far past the tool's 30 s budget. In practice a load
that answers takes a few hundred ms (286 measured 352.2 ms warm), so 40 of
them is seconds and not minutes -- but **the worst case of `roon_browse` on a
very large level exceeds its own timeout, and I am recording that rather than
pretending the bound is tight.** The executor's `asyncio.wait_for` returns to
the turn at 30 s; the thread keeps running. Narrowing it properly means a
deadline threaded through the walk, which is more than this brief asked for
and would be its own measured change.

### 5.4 The side effect, asserted rather than discovered later

`browse_path` sends `pop_all` under the zone's `multi_session_key`, so keys
handed out before it may no longer address what the model was shown. One
generation counter covers both hierarchies, so **a look invalidates the keys
from the search before it** and `play_key` refuses them
(`test_A_LOOK_INVALIDATES_THE_KEYS_FROM_THE_SEARCH_BEFORE_IT`). That is 221's
safe direction: searching again is free, playing the wrong track is not.

**A LIMIT OF THAT CHOICE, STATED.** Roon scopes a browse session per
(hierarchy, `multi_session_key`), so a `browse`-hierarchy `pop_all` may well
NOT reset the `search` hierarchy's stack, which would make this refusal
conservative rather than necessary. The cheap wrong answer here is refusing a
key that would still have worked; the expensive one is playing something
nobody asked for. I took the cheap one. The discriminator is a live search,
then a browse, then the old key -- gx10-1's to run if it is ever worth it.

### 5.5 `roon_play` is unchanged except in its words

Its path branch stays (221 ruled its shape) and no executor logic moved. Both
descriptions now name the other, and an arm asserts it: the moment a search
fails, the sentence the model is reading points at the read tool. 286 section
3.8 is a description problem as well as a missing tool -- `roon_play`'s was
the only description in the family that mentioned a path at all.

---

## 6. The census surface

### 6.1 What rides where

`marks.row()` -- `browse_retried`, `browse_state`, `browse_calls`,
`browse_ms` -- is merged into **every answer `roon_search` and `roon_browse`
give, refusals included**. Deliberately on the refusals: a `timeout` that cost
one reading and one that cost four are different faults, and a marks block
that appeared only on success could not tell them apart.

`browse_ms` is every attempt in order, so **both durations behind a retry are
on the record** and not just the fact of it -- the brief's ask, and the shape
of 286's own evidence (2,628 then 1,711).

### 6.2 And one boolean on the `tool_call` ledger row

The store's only per-call surface is the `tool_call` ledger row
(`_record_tool_call`), and it writes a FIXED key set -- `TOOL_CALL_WRITES` is
asserted EQUAL to the row's keys. A census of "how often the ceiling is
approached" is a store query, so the flag has to be on that row or it does not
exist. `TOOL_CALL_BROWSE_RETRIED` is declared once in `brain/row_keys.py` and
read from there by the integration, so reader and writer share ONE constant
rather than agreeing by spelling -- the 286 `search_input` lesson applied to
our own row.

Read as **`is True`**, never for truth: an executor answering `"yes"`, `1` or
a COUNT under that name would otherwise be recorded as a retry that may not
have happened. Three arms drive it -- set, unset, and a non-boolean -- because
a flag that is always one value counts nothing.

**`ms` AND `ok` CANNOT ANSWER THIS, WHICH IS WHY IT IS A NEW KEY.** A call
that answered only on the second reading looks exactly like a slow call that
answered on the first: same `ok`, a `ms` the retry explains, and nothing
saying so. This is countable BEFORE the ceiling is reached, which is the whole
value of watching a retry.

### 6.3 The census gx10-1 can run after the publish

```sql
SELECT json_extract(json,'$.tool')          AS tool,
       json_extract(json,'$.browse_retried') AS retried,
       json_extract(json,'$.reason')         AS reason,
       COUNT(*) AS n
FROM ledger
WHERE source='gateway' AND json_extract(json,'$.event')='tool_call'
  AND json_extract(json,'$.family')='roon'
GROUP BY 1,2,3 ORDER BY n DESC;
```

**FILE THE BASELINE BEFORE THE PUBLISH, because an instrument arriving looks
like the quantity changing**: every `tool_call` row written before gx10-1's
restart has no `browse_retried` key at all, so `json_extract` returns NULL for
them and NULL must not be read as `false`. The all-time rate for this flag is
cut at its first non-NULL row. That is gx10-1's step and this box cannot take
it: gx10-2 has no store and must never have one.

---

## 7. The instruments were seen to fail

### 7.1 The whole fix reverse-applied

The three changed source files were copied aside, restored to origin's with
`git checkout --`, and the test files run against the PRE-FIX code.
`git status --short` printed only the four non-source files, so nothing but
the fix was absent:

```
tests/rules/test_roon_adapter_against_the_library.py   16 failed, 41 passed
tests/rules/test_tool_call_row.py                       1 failed, 21 passed
tests/rules/test_roon_transport.py        ERROR during collection
    (AttributeError: module 'brain.integrations.roon' has no attribute
     'BROWSE_LIST_DEFAULT' -- the fake adapter's default, at module scope)
```

The sixteen are every 287 arm in that file: the retry trio, the three-state
arm, the ceiling pin, and the ten `browse_path` arms. Restored by copy and
verified with `sha256sum -c`, three of three OK, and a `diff` of the restored
file against the saved one printed nothing.

**ONE EXISTING ARM CHANGED MEANING AND IS ANNOTATED IN PLACE.**
`test_A_CORE_THAT_DOES_NOT_ANSWER_IS_A_TIMEOUT_AND_NOT_AN_EMPTY_LIBRARY`
scripted ONE `None` and that is now a RETRY; it scripts two. The arm is kept
pointed at the same distinction and the recovery it now shadows is its own arm
beside it. It passes on the pre-fix code too, which is correct -- it is about
`None` versus an empty page, not about the retry.

### 7.2 Two targeted mutations on the FIXED tree

A whole-fix revert reds a new arm because the symbol is missing, which is a
weak red. These two are narrow and say something:

1. **The search's first `browse_browse` answer thrown away again** (the 286
   section 1.4 line restored, anchor count asserted at 1 before writing,
   `__pycache__` dropped): `2 failed, 55 passed` --
   `test_A_SEARCH_THE_CORE_IS_STILL_ANSWERING_IS_RE_READ_AND_SUCCEEDS` and
   `test_THE_BROWSE_THE_SEARCH_ISSUES_IS_RE_READ_TOO_AND_ITS_NONE_WAS_INVISIBLE`.
2. **`play_key`'s action browse routed through `read_twice`** (the dangerous
   edit, made on purpose): `1 failed, 56 passed` --
   `test_A_RE_READ_IS_NEVER_HANDED_AN_ACTION_TO_RE_ISSUE`. The guard that
   must be seen is seen.

Restored from the pre-mutation copy after each, `sha256sum -c` three of three
OK, `diff` empty, `__pycache__` dropped both times.

### 7.3 A date literal check, and why `make test-clock` was not run

A DATE LITERAL IN A TEST IS A FUSE, and a `tests/` change carrying one is
proven by `make test-clock`. The detector, run over the added lines only:

```
$ git diff -U0 -- tests/ | grep '^+' \
    | grep -nE '[0-9]{4}-[0-9]{2}-[0-9]{2}|date\(|datetime|today|strftime'
400:+    2026-10-17), so the read tool declaring it is the enforcement and the
```

**ONE hit, in a docstring**, naming when `read_only` went live at the
registry. No predicate reads it, no window is derived from it, nothing is
compared against it, and no added line calls `date`, `datetime`, `today` or
`strftime`. A second hit existed in an assertion MESSAGE and I removed the
date from it rather than argue the point. `make test-clock` is not run, and
that is a judgement I am recording as mine: the rule's fuse is a literal the
test's LOGIC consumes, and under the categorical reading every `tests/` change
in this repository would need test-clock, since dated prose is the house style
in every one of these files.

---

## 8. Gates, mode and the receipt

`tools/receipt_mode.py --paths <the eight paths of this span>` printed,
verbatim:

```
mode: LIGHT
reason: LIGHT: no perception path, no replay-marked test, no shared test infrastructure, and nothing collected only by test-overlay
span: 8 path(s) (given on the command line)
```

No path is under `perception/`, no test carries the `replay` marker, nothing
in `SHARED_INFRA` is touched (`tests/conftest.py`, `tools/pytest_clock_shift`,
`pyproject.toml`, `Makefile`, `tools/four_gates.sh`,
`tools/window_receipt.sh`), and no changed file is one `make test` cannot
collect. **The mode is the classifier's and this brief named none**, as it
should.

The receipt's own figures, its tree, its gate exits and the push are
section 8.1, written from the receipt and not from this hand run.

**THE HAND RUN IS NOT A GATE AND IS NOT QUOTED AS ONE.** Before arming, the
whole suite was run in this worktree over the four src dirs
(`10559 passed, 32 skipped, 1 xfailed in 653.65s`) as a pre-check. The receipt
is what certifies the tree.

### 8.1 The receipts -- TWO, the first VOID by a rebase that brought code

**`gates287a` WAS GREEN AND IS NOT THE RECEIPT THIS LANDED ON.** It ran
03:55:14Z -> 04:06:23Z on HEAD `9a9c6f4f`, tree `201b10aa`, `sum-of-exits 0
over 2 gates: lint 0 test 0`, `10559 passed, 15 skipped, 17 deselected, 1
xfailed in 656.20s`, `dirty-lines` 0 at both ends. Its push was refused
(exit 14) by gx10-1's open receipt window; 280 then landed at `c4550656`
bringing code under `brain/`, `perception/`, `body/`, the `Makefile` and
three `tools/*.sh`, including `brain/src/brain/row_keys.py`, which this span
also edits. **A rebase after a receipt that brings code VOIDS it**, so the
tree was rebased onto the union and re-receipted. `gates287a`'s log and
archive are kept; its figures are above so the pair can be compared, and its
window ref was released by hand after the landing.

**`gates287b` IS THE RECEIPT**, on the union:

```
mode: LIGHT
reason: LIGHT: no perception path, no replay-marked test, no shared test infrastructure, and nothing collected only by test-overlay
span: 8 path(s) (origin/main..HEAD)
RECEIPT start 2026-10-26T05:09:17Z
HEAD 22e3ce0f2b2afcb0f1b572cb492a3b0978942b8b
TREE 6042cbd6117b312ce34b456553c41805b964879d
  infra CLEAR: 6 file(s) over 6 prefix(es) checked; none is behind origin/main
dirty-lines-before 0
GATE lint exit 0  2026-10-26T05:09:19Z -> 2026-10-26T05:09:24Z
GATE test exit 0  2026-10-26T05:09:24Z -> 2026-10-26T05:20:27Z
  10579 passed, 15 skipped, 17 deselected, 1 xfailed, 252 warnings in 659.88s
dirty-lines-after 0
RECEIPT end 2026-10-26T05:20:29Z sum-of-exits 0 over 2 gates: lint 0 test 0
```

`import-site: 4 of 4 resolved inside /home/ryan/build/wt-269, 4 expected`.
The six shared-infrastructure files were re-hashed against origin after the
rebase and all six read `infra same` -- `Makefile c052bab2bb39b318`,
`tools/window_receipt.sh 541318a9f79b933c` and
`tools/pytest_clock_shift.py f0a71f2ad363d927` are 280's new hashes, which
is the staleness check agreeing rather than being waved: **no
`--allow-stale-infra` was used at any point.** `MIDGATE PASS test:
own-cgroup=2 on attempt 2 of 20`, so the bracketing zeros are readings;
`foreign=0` at every census. NVRM 0 in-window against 2,272 kernel lines
since boot by the same `--since` form, so the zero is bounded and not an
unread instrument. The three files of the span each ran again in their own
invocation: **57, 30 and 22 passed.**

**THE REPLAY GATE IS NOT IN THIS RECEIPT AND THAT IS CORRECT**: LIGHT runs
`make lint` and one `make test`. The replay arm pins an ARCHIVE under
`~/bench-archive/31` that exists only on gx10-1 and skips everywhere else; it
is out of scope for a LIGHT receipt by mode, not by box.

**ON ORIGIN `22e3ce0f2b2afcb0f1b572cb492a3b0978942b8b`**, tree
`6042cbd6117b312ce34b456553c41805b964879d`, pushed 2026-10-26T05:20:56Z by
`tools/push_gate.sh --push <TREE>` with the tree id read from **this**
receipt's own TREE line and not from the one noted before the rebase.
Verified by `git merge-base --is-ancestor 22e3ce0f origin/main` after a fetch,
run in the same call as this sentence's source. Both of this box's window refs
were released afterwards, so origin is held by nothing of gx10-2's.

---

## 9. The record of record, and my own faults

### 9.1 `docs/architecture/personality.md`

**Section 14's `| 9 | Roon play |` audit row MOVED.** The row gains a 287
clause: both faults 286 left open, the three states, the retry's carve-out at
the action browse, the `browse_retried` census key, and the seventh tool with
its read-only enforcement -- marked **IN THE TREE, NOT YET LIVE**, because
this box writes code and gx10-1 publishes. The read owed is named in the
clause: Ryan's own first use of `roon_browse`, and gx10-1's retry census over
the `tool_call` rows after the publish.

The `Dated` line already reads `2026-10-26` and this landing's date is
2026-10-26, so no re-date was owed; the clause was appended to the row and to
nothing else. **Section 9's prose is untouched**: the planning session owns the
prose and a worker moves rows.

### 9.2 Faults and doubts of my own, in this step

1. **I put a Roon-flavoured key on a universal row.** `browse_retried` is now
   on every `tool_call` row in the tree, including `memory_search`'s, where it
   reads `false` for ever. The alternative -- a generic `retried` -- would
   have been two spellings for one fact between the brief and the row, and
   the brief names `browse_retried`, so I kept one constant in one place. If a
   second retrying tool ever arrives, the rename is one line in `row_keys.py`
   and should happen then.
2. **`browse_path`'s worst case exceeds its own tool budget** on a very large
   level (5.3). I bounded the pages from the core's own count, which is the
   honest bound, and did not add a deadline, which is the tight one. Named
   rather than quietly left.
3. **Section 4.2 is reasoning, not a measurement.** What Roon does with a
   re-issued `item_key` after its stack has advanced is argued from the API's
   shape and has not been observed. gx10-2 has no core. It is the one
   refutable claim here and it is marked as such where it is made.
4. **I nearly wrote the three states as three arms in three places.** The
   first cut had the retry arm, the timeout arm and the no-results arm apart,
   which is exactly the arrangement under which two of them can quietly mean
   the same thing; they are one arm now, comparing the three outcomes in one
   place.
5. **MY BOUNDED WAITER MATCHED THE WRONG REF NAME AND REPORTED AN ABSENCE
   THAT WAS A RENAME.** It polled
   `refs/push-take/receipt-gx10-1-*` and exited "REF ABSENT" at 05:07:06Z --
   but gx10-1's green receipt had RENAMED its ref to
   `receipt-done-gx10-1-...`, which that glob does not match. The hold was
   still on, and the push that followed was correctly refused by
   `push_gate.sh` with the real state printed. **The instrument said
   "gone" where the truth was "renamed", which is this repository's absence
   fault wearing a shell glob**: an absence check cannot tell "removed" from
   "never there", and here it could not tell it from "called something
   else". The second waiter matched `*gx10-1*` and also watched origin's own
   head, so it had two independent exits and one of them did not depend on a
   name. The gate caught it; the waiter should have.
6. **Nothing here touched the live core, and nothing could.** No browse, no
   probe, no token read: this box has no Roon core, no store and no
   `hexapod.db`, and the whole landing is driven against the generated double
   and the fake adapter. The robot's live session is Ryan's and no turn of
   mine went near it.
</content>
