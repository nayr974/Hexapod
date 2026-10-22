# 256: the robot's music search returns nothing, and the zones query works

Box: **gx10-1** (steps 0, 1 and 2, the reads; the store and the brain's log are
on this box). Brief:
`docs/tasks/256-the-robot-s-music-search-returns-nothing-and-the-zones-query-works.md`.
Serves `docs/architecture/personality.md` **section 9** (the Roon tools).

**THE FAULT IS NOT THE ONE THE BRIEF EXPECTED, AND STEP 3 CANNOT BE BUILT AS
WRITTEN.** In 6 of 6 post-221 `roon_search` calls the adapter never saw the
core's category headings at all, so `SEARCH_CATEGORY`'s four titles are
**neither confirmed nor refuted by any observation**: there is no sample of a
successful search page anywhere in the record. Two of the brief's premises do
not reproduce, one of them being the instrument the census was to be taken
with.

**No audit row is moved by this push.** Nothing is fixed yet; the 9 row is
annotated when step 3 lands.

---

## 1. The two premises that do not reproduce

### 1.1 "Every tool call writes one `tool_call` row" — NOT ONE HAS EVER BEEN WRITTEN

`tool_call` rows in the ledger: **0 of 0, every source, all time.** Not "none
in the window" — `SELECT source, COUNT(*) ... WHERE
json_extract(json,'$.event')='tool_call' GROUP BY source` returns **no rows at
all**, while `source='gateway'` holds 1,621,828 rows across 47 distinct
`$.event` values and `tool_call` is not one of them.

**The cause is a signature mismatch, verified at source twice over:**
`brain/src/brain/tools/registry.py:201` calls `store.append("ledger", {...})`
and the call closes at `:215` **with no `writer=`**, while
`brain/src/brain/store/store.py:277` is
`def append(self, table: str, value: dict, *, writer: str) -> int` —
keyword-only and required. So the write raises `TypeError: Store.append()
missing 1 required keyword-only argument: 'writer'` on **every tool call of
every kind**, and `registry.py:217` swallows it. The log carries **30 of 30**
machine-written `the tool_call row for <tool> was not written` warnings on
2026-10-22 with that exact exception, across eleven tools (`web_search` 9,
`briefing_read` 5, `web_fetch` 4, `mark_moment` 3, `camera` 2, `remember_fact`
2, `note_curiosity` 2, `enrol_face` 1, `deep_think` 1, `ha_list_entities` 1,
`roon_*` the rest).

**The pin for this row cannot catch it, and that is the sharper half.**
`tests/rules/test_tool_call_row.py:33` is `def append(self, table, row):` — a
hand-written stub taking two positional arguments where the production store
takes a keyword-only third. Its 19 arms pass, including the one asserting the
row's key set equals `TOOL_CALL_WRITES`, **against a store the production store
is not**. This is the identical fault results 221 diagnosed one level up (every
test faked the adapter's class and nothing ever faked `RoonApi` — "the stub one
level too high"), repeated one level *down*, inside 221's own new test file.
See `a-green-that-means-nothing` and 221 §12.

**Control that the absence is the instrument and not an absence of tool calls:**
523 of 5,367 `tool_loop` ledger rows carry `calls > 0`, the most recent at
2026-10-22T22:24:47Z with `calls=1, offered=20`. Tools run; only their rows do
not.

### 1.2 "results 221 names the pairing stamp" — it does not

Results 221's census query carries the literal placeholder `'<the restart's ISO
stamp, no trailing Z>'`, and the only stamps it names are the **pre-221** window
2026-10-18T00:09–00:23Z (its §12). Rather than invent a stamp, the census below
is **all-time** and uses the error class as the pre/post-221 discriminator
(`AttributeError` = pre-221, `LookupError` = post-221), which is strictly wider
than any window would have been.

### 1.3 The premises that DO hold

`roon_search` is `RoonAdapter.search` (`brain/src/brain/integrations/roon.py:614-645`),
browsing `search` with `pop_all`, loading page 1 and looking for
`SEARCH_CATEGORY[kind]` at `:632`; `SEARCH_CATEGORY` reads
`{'track': 'Tracks', 'album': 'Albums', 'artist': 'Artists', 'playlist': 'Playlists'}`
(`:261-262`); the absent heading raises the `LookupError` at `:636-640` and
`_refusal` (`:883-889`) turns it into `{ok: false, reason: 'library', error:
...}`; `roonapi` is **0.1.6**, read from the live venv's own metadata and not
from the brief. The running brain holds the 221 code: live tree `dfce33ae`,
`roon.py` and `registry.py` byte-identical to `origin/main`, both mtime
2026-10-19 06:10, child 1429476 up since 17:34:02Z.

**And the zones premise holds with a sharper reason than "a method that
exists":** `RoonAdapter.zones` (`roon.py:571-582`) reads `api.zones`, the
transport **subscription's cached dict**, and issues **no `_request` at all**,
so it cannot time out. `search` makes two `_request` round-trips. That is the
structural difference behind his report, not a coincidence of luck.

## 2. The census (`tool_calls`, the pre-221 table, 882 rows all-time)

With the ledger instrument dead, the census runs on the older `tool_calls`
table. `json_type` controls: `result` is `'object'` on every roon row (not
double-encoded) and `typeof(error)` is `'null'` on **all 22** roon rows — that
column is blind, exactly as 221 §12 says. `arguments` values were never
selected; only `json_each(...).key` names.

| tool | ok | reason | n | ms (each) | window |
|---|---|---|---|---|---|
| `roon_search` | false | NULL | 2 | 1, 0 | 2026-10-18T00:12:15Z … 00:23:07Z (pre-221) |
| `roon_search` | false | `library` | **6** | 101, 102, 5038, 5024, 5084, 101 | 2026-10-19T20:19:16Z … 2026-10-21T20:52:18Z |
| `roon_zones` | **true** | NULL | 6 | 0, 1, 51, 52, 100, 116 | 2026-10-18T00:09:10Z … 2026-10-21T20:51:55Z |
| `roon_now_playing` | true | NULL | 1 | 0 | 2026-10-19T20:19:36Z |
| `roon_play` | false | NULL | 4 | 2548, 2510, 2510, 2511 | 2026-10-18 (pre-221) |
| `roon_play` | false | `library` | 2 | 2517, 2683 | 2026-10-19T20:19:30Z, 2026-10-21T20:52:25Z |
| `roon_transport` | false | `core_refused` | 1 | 2511 | 2026-10-21T20:52:30Z |

**`roon_search`: 0 of 8 ok all-time, 0 of 6 post-221. `roon_zones`: 6 of 6 ok,
every one under 120 ms.** His 2026-10-21 turn holds the pairing in one place:
`roon_zones` answered in **52 ms at 20:51:55**, then `roon_search` took **5,024
ms at 20:52:05** — ten seconds apart, same client, one working and one not.

Every `roon_search` row joins to `turns.role='user'`, `turns.source='voice'`,
`session_id='reachy'` — **his own live voice turns**, in three runs on 10-18,
10-19 and 10-21. `arg_keys` (key NAMES only): `roon_search` → `type` 8,
`query` 8, `limit` 7, `zone` 6; `roon_play`'s two post-221 rows carry
`zone`/`path`, so they went down `play_media` and not `play_key`.

**There is no roon call of any kind on 2026-10-22.** The newest roon row in the
store is 2026-10-21T20:52:30Z, so his complaint is about a turn more than a day
old and there is nothing from today to read.

## 3. The error strings, by key alone — and the offered list is not a heading

`tool_calls.error` is NULL on 22 of 22 roon rows because `_refusal` returns a
body rather than raising. The string lives at `json_extract(result,'$.error')`,
present on 8 of 8 `roon_search` rows. **Writer enumeration, followed from
`ToolRegistry.execute` rather than grepped:** `registry.py:561` → `:174`
`_record_tool_call` → `:201` (the ledger row, dead per §1.1, and it records the
error CLASS and reason SLUG, never the message); `engine.py:4637`
`_record_tool_call`, called at `:2655`, → `:4654` `store.append("tool_calls",
..., writer=self.writer)` — **the only place the refusal body and therefore the
`error` string is persisted**; `engine.py:2349-2366` the enrolment wake's own
path (`enrol_face` only, never a roon tool); `engine.py:4541` `_execute_tool`
writes nothing; `engine.py:4671` `_record_tool_loop` writes counts only.

| n | reason | ms | `$.error` verbatim |
|---|---|---|---|
| 2 | NULL | 1, 0 | `AttributeError: 'RoonApi' object has no attribute 'search_media'` |
| 1 | `library` | 101 | `LookupError: the core's search offered no 'Albums' heading; it offered: No Results` |
| 1 | `library` | 102 | `LookupError: the core's search offered no 'Artists' heading; it offered: No Results` |
| 1 | `library` | 101 | `LookupError: the core's search offered no 'Tracks' heading; it offered: No Results` |
| 1 | `library` | 5038 | `LookupError: the core's search offered no 'Playlists' heading; it offered: (nothing)` |
| 1 | `library` | 5024 | `LookupError: the core's search offered no 'Albums' heading; it offered: (nothing)` |
| 1 | `library` | 5084 | `LookupError: the core's search offered no 'Artists' heading; it offered: (nothing)` |

**The offered list, verbatim, is all step 3 has: `No Results` (3 of 6, one item,
capital N capital R, no trailing count) and `(nothing)` (3 of 6).** And
`(nothing)` is **our own literal** (`roon.py:638`, `... or "(nothing)"`),
meaning the page held zero titled items — **not a heading the core named.** No
error string contained anything resembling his query, and none was truncated
(`length($.error)` 64 to 84 against the ~1,000-char `ERROR_CHARS` cap).

**Why the two shapes, from the installed library's source, read and not run:**
`roonapi/roonapi.py:968-1001` `_request` polls `self._roonsocket.results`
**50 times at 0.05 s = 2.5 s** and then returns `None`. `search` makes two
`_request` calls before the heading lookup, so two timed-out requests = **5.0 s**,
`browse_load` returns `None`, `roon.py:757`'s
`((api.browse_load(opts) or {}).get("items")) or []` yields `[]`, and `offered`
becomes `(nothing)`. That accounts for 5,024 / 5,038 / 5,084 ms to within 84 ms.
The 101/102 ms calls both ANSWERED, and the core's first search page then held
exactly one item titled `No Results` — **Roon's own "nothing matched" heading,
which is a statement about the query and not about our heading spellings.**

**Secondary finding, same reading: `roon_play` is broken independently.** Both
post-221 calls (`zone`+`path`) raise `TypeError: 'NoneType' object is not
subscriptable` at about 2.5 s — one timed-out `_request` — from
`roonapi/roonapi.py:597`, `total_count = self.browse_browse(opts)["list"]["count"]`,
which subscripts `_request`'s `None`. All four pre-221 rows carry the same
string.

## 4. The suite

The four files that pin the adapter and the row —
`tests/rules/test_roon_adapter_against_the_library.py`, `test_roon_transport.py`,
`test_tool_call_row.py`, `test_roon_keepalive.py` — checked for a network arm
first (the adapter file drives a `GeneratedRoonApi` fake; the keepalive file
builds its websocket through an `_instance()` helper that deliberately skips
`__init__` because "`__init__` would dial out", with no `run_forever`), so all
four were run. **79 passed + 0 skipped, skip set EMPTY**, 0.41 s: adapter 22,
transport 24, tool_call_row 19, keepalive 14, matching 221 §5's declared counts.
The console's `tokenizers: 5 declared, 2 resolved, 3 skipped by name on this
box` line is a conftest notice, not a pytest skip. And 19 of those 79 are the
arms §1.1 shows cannot fail.

## 5. What step 3 has, what it lacks, and the one fix this reading supports

**Has:** the two offered-list strings verbatim; that `No Results` is a real core
heading title and `(nothing)` is ours; the 2.5 s × 2 `_request` poll with its
file:line in the installed library; `roon_zones`' structural immunity; the
`roon_play` `None` subscript; and the fact that the `LookupError` reaches the
model exactly as designed.

**Lacks, and this is the blocker:** **not one observation of a successful search
page**, so the core's actual category heading titles remain unknown and
`SEARCH_CATEGORY` cannot be corrected from this reading. A fixture built from
`No Results` reproduces the live refusal faithfully but pins a **no-matches**
case, not a **wrong-title** case, so the brief's "`SEARCH_CATEGORY` becomes the
titles the core offered" has no input. Three sub-questions a fix must choose
between, none settled here:

* **(a)** is `No Results` a query problem (the model's `query` string) rather
  than ours;
* **(b)** is the 5.0 s shape a socket or keepalive problem, continuous with task
  222's churn;
* **(c)** should `search` distinguish "the core said `No Results`" — a true
  empty answer the model should relay as *nothing found* — from "we asked for a
  heading it does not have"? Today both land as `LookupError` with
  `reason: library`, **which is why the robot told him searching is not working
  when at least 3 of 6 times the core simply had nothing to give.**

**(c) is the one fix this reading fully supports**, and it is also the one that
changes what he hears. Also unsettled: whether 0.1.6's 2.5 s poll is simply too
short for this core, which cannot be judged without a successful-search latency
to compare against.

## 6. Owed

1. **The `tool_call` writer's `writer=` argument** (§1.1) and a pin that fakes
   the production signature. Every tool's census instrument is dead until then,
   not only Roon's, and brief 256's own step 1 was written against it.
2. **Step 3's input does not exist yet.** Either (c) above — which needs no
   heading titles — or one successful search page, which needs a query that
   matches his library and a `_request` that answers.
3. **`roon_play`'s `None` subscript** (§3), which is a separate defect from the
   search fault and was not in the brief.
4. **Step 4's read**, his next ask for music, against §2's pre-fix census.
   Nobody plays music in his house to prove the tool.

---

## 7. Step 3a: the census was never written, and its pin could not say so

Box: **gx10-2**, in the 228 step 1b span on the planning session's ruling
(`228cd137`). gx10-1 found it while reading §2's census for this brief;
confirmed at source here before anything was changed.

### 7.1 One missing keyword, eleven blind tools

`brain/src/brain/tools/registry.py` built the `tool_call` row correctly and
called `store.append("ledger", {...})` **with no `writer=`**.
`brain/src/brain/store/store.py` declares
`def append(self, table: str, value: dict, *, writer: str) -> int` --
keyword-only and required. So the call raised `TypeError` on every tool call
ever made, the registry's own `except Exception` swallowed it, and `tool_call`
rows read **0 of 0, every source, all time, across eleven tools**.

Brief 256 step 1 was written against that instrument, which is how it was
found at all: a census that returns nothing is indistinguishable from a robot
whose tools are never called, and only a reader who expected rows went looking
for why there were none.

The fix is the keyword. The writer is `brain.tools.registry`, the module that
decided, which is how every other call site in the tree spells it.

### 7.2 THE ABSENCE WAS LOGGED, AT WARNING, 30 TIMES OUT OF 30

This is the finding, not the missing keyword.

`test_tool_call_row.py`'s own docstring states why the row exists: it is the
cure for CLAUDE.md's fail-open family, "a degradation whose only symptom is an
absence", and it names the cure that family always gets -- "the path writes a
row or a counter a census can read". The instrument built to replace a log line
was itself backed by nothing but a log line: `the tool_call row for <tool> was
not written`, thirty times out of thirty, for as long as it has existed, read
by nobody.

A swallowing handler is the right policy here and does not change -- an
instrument must never cost the turn. What this shows is that the policy needs
the same treatment the policy was invented for: the swallow needs a count a
census can read, not a warning in a log. That is recorded as owed rather than
built, because a counter surface is its own slice and this one is two lines.

### 7.3 The pin could not have caught it, and that is the repeat

`tests/rules/test_tool_call_row.py`'s store double declared
`def append(self, table, row)` -- two positional parameters, against a
production store whose third is keyword-only and required. The registry's
writer-less call is well-formed against that double and a `TypeError` against
the store, so **nineteen arms passed throughout, including the
`TOOL_CALL_WRITES` key-set assertion**, all of them evidence about a store that
does not exist.

That is results 221's own "the stub one level too high", repeated one level
down, inside the test file task 221 added in order to cure it.

Two changes, and the pair is the point:

1. **The double now carries the production signature**, which makes it the
   reverse-apply: restore the two-positional version and the arms fail exactly
   as production failed. Verified by doing it -- with the pre-fix registry
   code, **18 of 21 arms fail**, and `registry.py` was restored
   byte-identical (`e7311a8e`) afterwards.
2. **A pin asserts the double is callable as the real store is**, so it cannot
   drift again. A double corrected by hand once is a double that rots twice.

### 7.4 The pin's own first version was too wide, and it is the evening's fourth

The signature pin first compared `inspect.signature(...).parameters` outright.
That compares ANNOTATIONS as well, and it went red on nothing worse than the
double omitting `: dict` -- which would have taught the next reader to paste
type hints into a stub to keep a test quiet, and would have made a real
divergence indistinguishable from a cosmetic one.

What makes a double evidence is that it can be CALLED exactly as the real
thing. So the comparison is each parameter's name, kind and whether it is
required, and the annotations are deliberately out of it. A pin whose subject
is wider than its name is the same family as one whose subject is narrower;
this is the fourth instance recorded in one evening, after results 255 §1.3's
floor, §3's literal-string scan, and that scan's `AnnAssign` omission.

### 7.5 Owed from this step

* **A counter for the swallowed instrument** (§7.2). The handler is right; its
  silence is not.
* **The census itself is still empty.** This fix makes rows start being
  written; it recovers nothing. §2's 882 pre-221 rows remain the only tool
  data in the store, and step 3b's reason slugs will be the first thing the
  repaired instrument records.

---

## 8. Steps 3b and 3c: three refusals out of one, and the collapse that made it necessary

Box: **gx10-2**, on the planning session's rewrite of step 3 (`460c84ce`),
after step 3a landed in the 228 step 1b span.

### 8.1 The fix is not where the brief looked, and §3's reading is why

The brief's original step 3 named `SEARCH_CATEGORY`'s headings as the likely
site. gx10-1's §3 reading took that off the table before a line was written:
in 6 of 6 post-221 `roon_search` calls the adapter never reached a category
list at all, so **there is no successful search page anywhere in the record**
and the core has never once said what it calls those headings.

`SEARCH_CATEGORY` is therefore left exactly as task 221 wrote it, and pinned
unchanged with the reason IN the pin. Changing four titles nothing has ever
observed would be guessing in the direction of whichever guess felt better,
and it would have destroyed the only evidence that could later correct them.

What is fixed is the REPORTING. All six calls reported `reason: library` --
"something in the Roon layer went wrong" -- and three different things were
wearing it, one of which is not a failure at all. That is why Ryan heard that
searching was not working at a moment when at least half the time it was
working correctly and his library simply had nothing.

### 8.2 THE COLLAPSE IN `_load`, which is the actual defect

No amount of work at the reporting layer could have fixed this, and that is
the finding.

`_load` ended in `list(((api.browse_load(opts) or {}).get("items")) or [])`.
A `None` from a timed-out `roonapi` `_request` and a genuine empty page both
became `[]`. So by the time any caller saw the result, "the core said
nothing" and "the core said nothing was there" were **one value**, and the
discriminator the brief asks for could not be written at all from above.

gx10-1's §3 named `(nothing)` as the symptom and identified the expression;
what it could not see from its side is that the same line made the timeout
UNREADABLE downstream rather than merely mislabelled.

`_load_page` now returns the items **and** whether the core answered.
`answered` asks whether `browse_load` returned a MAPPING -- deliberately not
whether the mapping had items, because an answered empty page is a real and
different third reading, and folding it back in would undo the split one line
after making it. `_load` keeps its signature and delegates, so no other
caller moved.

This is the repository's recurring fault in its smallest possible form: an
absence read as a value, in one `or []`.

### 8.3 The three slugs, and why the dispatch order is the whole step

* **`no_results`** -- the core answered, promptly, that it has nothing.
  **NOT A FAULT.** `No Results` is a HEADING the core offers, not an error it
  raises, which is exactly why it was invisible: it arrived as "a category
  list with no `Tracks` heading in it". 3 of 6 calls, ~101 ms. It is the one
  core title the record does contain, which is why it can be matched by name
  where `SEARCH_CATEGORY`'s four cannot.
* **`timeout`** -- the core did not answer. `roonapi` 0.1.6's `_request`
  polls 50 x 0.05 s and returns `None`; a search makes two, which is the
  ~5,030 ms in the other 3 of 6.
* **`heading_missing`** -- the core answered with headings and none was the
  one asked for. **This is the only one of the three that is evidence about
  `SEARCH_CATEGORY`**, its message carries what the core DID offer, and no
  call in the record has ever produced it because none got that far.

All four new exception classes subclass `LookupError`, so `_refusal`
dispatches **by specificity**: a dispatch written against the base would
swallow every one of them straight back into `library`, which is the single
condition this step exists to split. The bare-`LookupError` fallthrough has
its own arm so the default is still proved.

All thirteen slugs match `row_keys.TOOL_CALL_REASON_RE`, so the census
repaired in §7 can group by them. That pairing is the point of doing 3a and
3b in the same evening: a reason vocabulary nothing records is as blind as
the single slug it replaced.

### 8.4 Step 3c: the library subscripts its own timeout

`roonapi/roonapi.py:597` is `self.browse_browse(opts)["list"]["count"]`, and
`browse_browse` returns `None` when its poll expires, so a core that did not
answer reaches us as `TypeError: 'NoneType' object is not subscriptable`. All
six `roon_play` calls in the record carry it -- both post-221 and all four
before.

Reported as `library` it reads like our bug. It is the core not answering,
which is the same condition 3b names on the search path and gets the same
slug.

**The catch is as narrow as it can be made**: `TypeError` only, around the
one library call, and the original is CHAINED. A genuine type error in our
own arguments must stay readable in the traceback rather than be relabelled
out of existence -- a broad catch here would convert our own future bugs into
"the core was slow", which is the failure this whole file keeps paying for.

### 8.5 The two passengers, and why raw rather than escaped

`console/perception_views.py` and `context/blocks.py` each held a
`[LOOK:(\w+)]` in a NON-RAW docstring: harmless at runtime, a `SyntaxWarning`
on Python 3.12, a `SyntaxError` on a later one. Found by the AST scan in 228
step 1b's producer pin, which compiles files the interpreter would otherwise
serve from cache.

Both docstrings are now RAW. Escaping the backslash was the other option and
is wrong here: it changes the text a reader sees, and the text is a regex
somebody is meant to be able to copy. A pin asserts `brain/src` carries no
escape-sequence warning at all, so the next one reds rather than waiting for
a Python upgrade to turn it into a failure.

### 8.6 Owed from this step

* **The titles are still unobserved.** `heading_missing` is now the signal
  that would correct them, and nothing has ever emitted it. The first live
  search that reaches a category list is the measurement.
* **`no_results` is still `ok: false`.** The tool body reports the reason, so
  a census can exclude it from fault counts, but the row's `TOOL_CALL_OK`
  reads False for a search that worked perfectly. Changing that changes the
  tool contract and the census shape, so it is named here rather than done.
* **§7.2's counter for the swallowed instrument** remains owed.
