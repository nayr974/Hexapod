# Results 170: the daily briefing exists

Box: gx10-2. Brief: `docs/tasks/170-the-daily-briefing-exists.md` (steps 2b and
the probe ruling added 2026-10-14 ~09:0xZ). Ryan's ask, 2026-10-14 05:0xZ: "can
we also queue a fix or the implementation of the daily briefing? the robot
complains that it doesn't exist".

Built on gx10-2, local until its receipt; the publishing restart is gx10-1's.

## 1. What was wrong, and what the three halves are

The fetch half existed (task 12 D.3) over an EMPTY source list, so the probe
answered `no sources configured`, nothing ever filled `state.briefing.cache`,
the tool family was stubbed to nothing, and the Self block printed the absence
on every turn. That sentence is what the robot repeats when asked for the news.

Three halves land here:

1. **the summarise job** (`briefing_summarize`), which turns the cache into
   `state.briefing.summary`;
2. **the family**, one read-only tool registered only while that row is fresh;
3. **the weather**, ported from the old robot's `update-cache.py`.

## 2. THE USER-AGENT IS LOAD-BEARING, AND THE PORT DROPPED IT

gx10-1 root-caused this from the live probe (`probes 2, failures 2, last_error
"ReadTimeout:"`, re-probing every 20 s against seventeen feeds that answer) and
sent the measurement. **Reproduced independently on gx10-2 before the fix
landed**, same URL, same stack, `httpx 0.28.1`:

```
$ uv run --no-sync python -  # httpx.get(..., timeout=10.0, follow_redirects=True)
httpx default UA               -> ReadTimeout after 10.107s
Reachy/1.0 (briefing cache)    -> HTTP 200  0.094s  bytes=23215
```

gx10-1's own four readings, same byte count (23,215), on the other box:

```
httpx default UA (none set)   -> ReadTimeout after 10.091s
"Reachy/1.0 (briefing cache)" -> HTTP 200  0.164s  bytes=23215
"curl/8.5.0"                  -> HTTP 200  0.081s  bytes=23215
EMPTY User-Agent              -> HTTP 200  0.090s  bytes=23215
```

**An empty agent works and `curl` works; only httpx's own default string is
refused.** It is not a timeout that is too short -- gx10-1 reproduced the
`ReadTimeout` at 2 s, 5 s and 10 s alike while `curl` fetched the same URL in
71 ms. The old script's `USER_AGENT = "Reachy/1.0 (briefing cache)"` lived in
its `fetch()` helper and the port kept it for the WEATHER calls only, where it
was written per request; the shared `httpx.AsyncClient` was built with no
`headers=` at all.

Fixed by putting it on the CLIENT, so the probe and every feed fetch carry it
(`briefing.py`, `USER_AGENT`, `BriefingProbe._open`). The arm is
`test_EVERY_REQUEST_THE_INTEGRATION_MAKES_CARRIES_OUR_OWN_USER_AGENT` in
`tests/rules/test_integrations_briefing_music.py`: it captures the agent off
every request the production handler makes -- the probe's one and both sources'
-- and asserts none of them starts with `python-httpx`.

**Driven on the pre-fix code by reverse-applying the one line:**

```
--- REVERSE-APPLIED (the client's header removed) ---
E  AssertionError: assert {'python-httpx/0.28.1'} == {'Reachy/1.0 (briefing cache)'}
FAILED ...::test_EVERY_REQUEST_THE_INTEGRATION_MAKES_CARRIES_OUR_OWN_USER_AGENT
--- RESTORED ---
bytes equal the snapshot: YES
git diff byte-identical to before the arm: YES
```

So the arm reproduces the live defect, with the exact string `cbc.ca` refuses,
rather than only killing a mutant of the fix.

## 3. The probe reads ONE source, and the row now says so

Ruled by this box as the owner, with gx10-1's design point adopted: the probe
GETs `sources[0]` and nothing else. That is a cheap liveness answer to "can
this box reach the news at all" and it is **not** a check that the other
sixteen resolve; the FETCH is that check, and it records `ok` and `failed` per
source per run.

What changed is the wording, in both directions, so a reader of `/health`
cannot take either row for the other:

```
reachable:   https://www.cbc.ca answered HTTP 200 (1 of 17 source(s) probed; the fetch reads them all)
unreachable: https://www.cbc.ca is unreachable (1 of 17 source(s) probed; the fetch reads them all)
```

A green row over sixteen dead feeds and a red row over sixteen live ones are
both reachable states of this design, and the sentence is what keeps that
readable. `tests/rules/test_integrations.py` asserts the `1 of 2` form beside
the fetch's `ok == 2`.

## 4. The family keys on the SUMMARY, never on the probe

`IntegrationRunner` registers every family in an integration's `families` dict
on the probe's first success and withdraws it on the first failure. That is
right for Home Assistant and Roon and wrong here: `cbc.ca` answering says the
box can reach the news, not that there is a briefing to read. So the briefing's
`families` dict **stays empty on purpose** (`build`'s docstring now says so,
and an arm would go red if somebody filled it), and the family is applied by
`apply_family` from the two jobs.

One predicate, `summary_state`, is the single reader of
`state.briefing.summary` for all three consumers -- the tool, the registration
and the Self block's sentence. Three readers of one quantity is the fault
brief 171 exists for (`bid.py:316` reads resting as `rest_factor() <= 0.0`,
`submit.py:139-140` as `< 1.0`), so the predicate is written once:
`fresh = present and not no_news and stories and age <= FRESH_S`. A `no_news`
row is a row that SAYS there is no briefing, and registering a tool over it
would be the 2026-06-21 failure with a new name.

**The two edges, and the window between them.** The ARRIVING edge is
`briefing_summarize`'s, applied the moment the row is written, so the tool
exists for the turn after the summary lands rather than at the next probe. The
LEAVING edge is `briefing_fetch`'s, because the fetch has a cron of its own
(`17 */3`) and the summarise job does not -- it is armed by the fetch's
`triggers`. So a summary that goes stale is withdrawn **within one
`FETCH_CRON` period (3 h here) of going stale**, against a 6 h freshness
window, and in that window the tool can still be called. It answers with
`stale: true` and `age_hours` rather than reading yesterday's news as today's:
an affordance that lingers is a smaller fault than a stale answer that does
not say it is stale. Both are driven
(`test_THE_TOOL_SAYS_IT_IS_STALE_RATHER_THAN_READING_YESTERDAY_AS_TODAY`).

The application runs in a `finally`, so a fetch that RAISES still re-evaluates:
a stale summary must not keep its tool because the feeds went down
(`test_a_fetch_that_raises_still_re_evaluates_the_family`).

## 5. The Self block's sentence per state

Four states, not three, and the fourth is why there is no double line:

| state | the line |
|---|---|
| no summary row | nothing here -- today's "no sources configured" is the INTEGRATION's line, written by the probe and rendered by `integration_lines` only when `reachable is False` |
| fresh | `Briefing: the news briefing was fetched at 16:17: 3 stories, ask me for them.` |
| `no_news` | `Briefing: no news today: no items.` |
| stale | `Briefing: no news today: stale.` |

Driven at `tests/rules/test_briefing_weather_and_family.py` section 5. The time
is rendered in the robot's own zone (23:17Z reads `16:17`), which is the zone
the model is told the time in. The key joins `SELF_LINES` -- the Self block's
read set is exactly that tuple -- and the line sits last, before the
integration lines, so `_cap_lines` (which drops from the end) gives it up
before any of section 6's. `tests/rules/test_self_block.py`'s order pin carries
the new kind, and asserts the line renders NOTHING without its row, which is
why section 6's eight lines are unchanged by its arrival.

## 6. The weather, ported, with one bug fixed

`parse_weather` and `fetch_weather` are `update-cache.py`'s, with three things
the brief's citation (`:50-112`) would have lost -- the forecast loop and the
`return` sit below that range (gx10-1's correction, taken before the port).

**The one deliberate change is a bug fix, not a port decision:**

```python
feels = cc.find("windChill") or cc.find("humidex")     # the original
```

An `Element` with no children is FALSEY, so a childless `<windChill>` -- which
is what EC publishes when there is a wind chill and no nested elements -- falls
through to `humidex` and reports the wrong quantity under the right name. On
the test's EC-shaped XML the original says **"feels like 31C" on an 8.3C windy
evening**. It gives the answer you want most of the year in Victoria, which is
why it survived. Python also now raises a `DeprecationWarning` for that truth
test, so a future version flips it to always-windChill: a DIFFERENT wrong
answer, which is why it could not be left as a comment.

The port is `is not None`, and the row carries `feels_like_kind` (the
element's own tag) so a reader never has to infer which quantity it is. The arm
runs the ORIGINAL line against the same bytes
(`test_THE_PORTED_TRUTHINESS_BUG_REPORTS_THE_HUMIDEX_ON_A_COLD_DAY`), so the
number this fix is worth is in the record:

```
original line -> <humidex> 31.0   on a day whose temperature is 8.3
ported        -> feels_like_c 2.0, feels_like_kind 'windChill'
```

**The filename is discovered, not constructed.** The EC path carries a
timestamp, so the hour directory is listed and the newest matching file taken,
with a one-hour fallback. Driven with an empty current hour and two files in
the previous one, including one for another site code, which the regex must not
take.

**The old script's one hard failure is deliberately not carried.** It raised
`RuntimeError` when no file matched and the whole cache update died with it.
Here `fetch_weather` raises `LookupError` and the CALLER records a skip, so a
briefing with seventeen working feeds and a quiet datamart still has a
briefing. The fetch row counts `weather_sources` and `weather_ok` separately,
so "the weather failed" is distinguishable from "no weather is configured" --
the same zero in `items` otherwise.

**The source scheme.** `weather:s0000775` is partitioned out of
`BRIEFING_SOURCES` BEFORE the probe sees it: a probe handed that string would
GET it, fail, and report the briefing unreachable while seventeen feeds worked.
An entry that is neither a URL nor a known scheme is counted, never dropped
silently, and `unknown_sources` returns **the scheme only** -- a misconfigured
line could carry a private calendar URL and this number goes into a ledger row.

## 7. The summarise job: why it is async and what it does not write

**It calls the gateway itself.** `mind/briefing.py`'s `call_text` is
SYNCHRONOUS and expects `ctx.gateway.complete(messages, deadline_s=,
consumer=)` -- the shape of `mind/nightly.py`'s `GatewayProxy`, an RPC stub for
a faculty running in a spawned child. The brain's real `ModelGateway.complete`
is `async` and takes a `CompletionRequest`. Reusing `call_text` would have
meant either the wrong object or a synchronous HTTP call on the event loop,
which is invariant 16 and task 166's whole subject. The PURE halves are reused
unchanged: `cache`, `items`, `fresh`, `prompt`, `FRESH_S`, `NO_NEWS`,
`HIGHLIGHTS`.

**It does not write `state.mind.briefing`.** That row is the nightly faculty's:
s20's block and the digest's News row read it, and a job firing after every
fetch would move when those are written. This writes
`state.briefing.summary`, asserted by
`test_IT_DOES_NOT_WRITE_THE_NIGHTLYS_OWN_ROW`.

**The priority is the AMBIENT one, and that is a change of meaning.**
`docs/contracts/model-gateway.md` numbers the priorities "0 interactive, 1
ambient, 2 nightly", so REWRITE-PLAN 6.4's literal "priority 2" is today's
NIGHTLY priority. The brief re-reads it as ambient deliberately, so the summary
runs sooner than a nightly faculty would while staying behind the gateway's
speech hold (`_check_ambient_hold` refuses tier A at priority >= 1 while the
robot speaks) and abortable for his voice. Recorded because a reader comparing
this to REWRITE-PLAN sees "2" and assumes nothing changed.

**No cron, and that is the point.** `briefing_summarize` is armed by
`triggers=("briefing_summarize",)` on `briefing_fetch`'s own spec
(`jobs.yaml:48`'s `boundary_0400 triggers: [prefix_rewarm]` is the precedent,
`scheduler.py:381` fires them on success) and guarded by
`after=("briefing_fetch",)`, both resolved through the scheduler's ledger by
name. **The brief's cron would have been a number to get wrong**: it asked for
`1 6,9,12,15,18,21`, carried from the old robot's `0 6,9,...` fetch, and THIS
tree fetches at `17 */3`, so the summary would have run 16 minutes BEFORE each
fetch -- reading the previous one's cache, still inside `FRESH_S`, so it would
have looked like it worked, and finding nothing at all on the first run after
the sources are placed. It is registered at runtime rather than in `jobs.yaml`
because `after` there is validated against the FILE (`jobs.py:170-173`) and
`briefing_fetch` is a runtime job -- a declared dependency would raise
`JobsError` and the brain would refuse to load its registry at boot. Read back
off the live registry:

```
briefing_fetch       cron='17 */3 * * *'  after=() triggers=('briefing_summarize',) misfire=skip
briefing_summarize   cron=None            after=('briefing_fetch',) triggers=() misfire=coalesce
                     fires on its own: False   handler is coroutine fn: True
```

Every outcome is a written reason rather than a failed job: `no cache`, `no
items`, `stale`, `no gateway`, `held` (the speech hold refusing it, which is
the design working), `empty reply`. A reply that never produced the
`## Highlights` marker records ZERO stories rather than inventing a split, so
the count is visibly wrong in the row, which is what a reader needs. The ledger
rows carry counts and the sha, never the text: `ledger` is never pruned, and
eight summaries a day would put the news cycle in it twice over.

## 8. Four corrections to the brief, each checked at the file

1. **`unregister_family` does not exist.** The registry's two calls are
   `register_family` and **`withdraw_family`** (`tools/registry.py:336`,
   `:373`). Used as named.
2. **`reserved_names.py` is not about tool names.** It is the list of names
   `enrol_face` will not take from one hearing (`anon`, the robot's own names);
   nothing there touches tools. Tool-name uniqueness is enforced by
   `register_family` itself, which raises when another family owns the name, so
   nothing was needed.
3. **`CORE_FAMILIES` is the knob-selected core set** (`camera`, `deep_think`,
   `enrolment`, `memory`, `web`), chosen by `BRAIN_TOOL_FAMILIES`. `rest` is
   not in it either; an integration family does not belong there and was not
   added.
4. **`:50-112` is not the whole of the old `fetch_weather`** (gx10-1's
   correction, adopted before the port): the forecast loop and the `return` are
   below it.

## 9. The arms

`tests/rules/test_briefing_weather_and_family.py`, 22 tests:

| section | what is driven |
|---|---|
| 1 | the truthiness bug against the original line; the six forecast periods; a partial file; the discovered filename with its one-hour fallback; the quiet datamart as a `LookupError` |
| 2 | the weather entry partitioned out before the probe; an unknown entry counted by SCHEME with no URL echoed |
| 3 | `summary_state` as one reader: absent, fresh, `no_news`, past `FRESH_S` |
| 4 | a reachable briefing with no summary registering NOTHING; the family arriving with the summary and leaving at the next fetch; a raising fetch still re-evaluating; the tool through `registry.execute`; the stale answer |
| 5 | the Self block's four states; `1 story` not pluralised |
| 6 | the summarise job: the row and the family; not the nightly's row; a stale cache; `no cache` / `no items` / `no gateway`; a held call; counts-not-text in the ledger; a reply with no marker |

Plus the user-agent arm and the `1 of N` probe wording in the two files that
already covered this integration. No network: `httpx.MockTransport`, a stub
gateway, or a pure function over bytes.

Two tests the change made red, both carried rather than relaxed:
`test_the_scrobble_job_is_not_in_the_integration_supervisors_list` and
`test_attach_registers_one_probe_job_per_integration` pin the armed job list,
which now ends `"briefing_fetch", "briefing_summarize"`; and
`test_the_order_is_section_sixes_order` pins the Self block's line kinds. Each
is the whole tree catching an addition, which is what they are for.

## 10. Decision 66: the feeds ARE placed; only the weather entry is open

**CORRECTED 2026-10-14 ~09:3xZ on gx10-1's read, and the first version of this
section was wrong in the direction that matters.** It said the sources were
waiting on Ryan. They are not: gx10-1 created
`~/.config/hexapod/integrations.env` at **05:36:56Z** with the seventeen feed
URLs parsed out of `feeds.txt` by a script and never retyped (one assignment
line, 1,749 bytes, 0600), and the running brain confirmed it --
`integrations.credentials: exists true, mode "600",
keys.BRIEFING_SOURCES true`, the other three keys false by design. So every
figure above is still from the arms rather than a live fetch, but the reason is
the User-Agent of section 2 and the un-landed code, NOT a missing env file.

What is outstanding is **only `weather:s0000775`**, deliberately, with the
condition stated when the file was written: it goes in once the fetch half
accepts a non-URL scheme, because an entry nothing can parse is a source that
silently fetches nothing. gx10-1 will append it from its own read of the
parser once this lands, and not on the strength of a message -- the same
discipline that had it decline to add it on the strength of the brief.

That condition was load-bearing on a comment this task has now fixed:
`briefing.py`'s `SOURCES_KEY` note read "a comma-separated list of URLs. Empty
this slice." until 170, and BOTH halves had outlived their truth -- empty since
05:36:56Z, URLs-only since `partition_sources`. A stale comment that another
box correctly refused to act against is the stale-claim rule seen from the
reader's side.

So the one remaining entry is `weather:s0000775`, placed only after this code
lands because the parser recognises the scheme from here. **The brief's
expectation that the create would be refused as a Secret-Store write did not
hold** -- gx10-1 wrote the file itself at 05:36:56Z -- so nothing here is
waiting on Ryan to type a line, and the append is gx10-1's at its next
publish.

**THE CALENDARS ARE OUT, by his word** (2026-10-14 ~08:5xZ, verbatim: "ah,
leave the calendars out for now"). So the briefing is the seventeen feeds plus
the Victoria weather, and no calendar reader was built -- the partition
recognises `http(s)://` and `weather:`, and a `webcal:` entry would be counted
as an unrecognised SCHEME rather than read, which is the arm
`test_an_unrecognised_entry_is_counted_by_SCHEME_and_never_echoed` already
drives (with a private-looking calendar URL, asserting no part of it is
echoed).

The after-instrument needs no code: `/health.integrations.credentials` prints
`exists` and a four-key boolean map, `/health.tools.families` lists what is
registered at this instant, and the probe's `no sources configured` ending is
the transition. gx10-1 read the first half of this live already: `exists false
-> true`, `BRIEFING_SOURCES false -> true`, and
`integrations[briefing].detail` moving from `no sources configured` to
`https://www.cbc.ca is unreachable` -- the transition firing and the fill
failing, which is section 2's finding.

## 11. What is not done here

- **Live** (step 5): the first fetch, the first summary, the family's
  registration read from `/health`, and the Self block's live sentence. The
  publishing restart is gx10-1's and the sources are Ryan's; this file gains
  the step line when both have happened.
- The receipt is TAKEN and 170 is on origin: `gates171b`, the UNION receipt
  over 170 and 171 together (gx10-2, tree `13264c05`, HEAD `e8a7e280`,
  09:42:32Z to 10:38:21Z), `sum-of-exits 0 over 5 gates: lint 0 test 0
  test-overlay 0 test-orders 0 test-clock 0`, whole tree 8,543 passed, 24
  skipped, exit 0; landed as `a2633e1a` (tree `83c5d49a`) at 10:40:32Z by
  `merge-base --is-ancestor` after a fetch, never the push's exit. 170's own
  commits are `3c8c9c75` and, for the `BRIEFING_SOURCES` comment and section
  10, `88d11819`. The full verdict, and how the receipt survived two incoming
  docs commits by the docs-only union route rather than a re-run, is in
  results 171 section 11.

---

## 12. THE FIRST REAL FILL, MEASURED (gx10-1, 2026-10-14)

**13:17:03Z and it worked.** The chain this brief exists to build closed on its
first run that could reach it, three hours after the publish.

| instrument | reading |
|---|---|
| `briefing_fetch` | `running` -> `fetched` -> `success`, 13:17:03.270Z |
| `state.briefing.cache` | 14,753 B, **18 sources, 14 ok**, 100 items |
| `briefing_summarize` | `running` -> `summarised` -> `success`, 13:17:17.761Z |
| `state.briefing.summary` | 3,267 B, `text_chars` 1,602, keys `[at, fetched_at, for_date, items, sha, sources, stories, text, text_chars]` |
| `/health.tools.families` | `briefing` PRESENT — six families became seven |
| the probe | reachable, 1,008 probes, **0 failures** |

**THE 259 SKIPS BEFORE IT, AND WHY EACH WAS SKIPPED.** `briefing_fetch` had run
**259 times since 2026-09-06 and skipped every one**: 258 with
`reason='no sources configured'` through 07:17Z that day, then exactly ONE with
`reason='unreachable'` at 10:17:00Z — the first run that had the seventeen
sources and met the User-Agent stall instead. Note the two layers: the
SCHEDULER recorded `status=success` for all 259 while the HANDLER recorded
`skipped` for all 259, 0.4 ms apiece. Only the handler's status is about work.

**THE WEATHER ENTRY PARSED AND FETCHED.** One `weather` source, `s0000775`,
1 item, against seventeen feeds — the entry appended to
`~/.config/hexapod/integrations.env` at 10:43:30Z, 28 s before the brain's boot,
after reading `WEATHER_PREFIX` (`:108`), `partition_sources` (`:171`) and
`:364-365` handing `BriefingProbe` the URLs only. Proven end to end, not just by
the parser.

### 12.1 PER-SOURCE, and the four failures state their own cause

Hosts and counts only; no headlines. **14 ok:** `www.cbc.ca` 18 and 20,
`dailyhive.com` 20, `pitchfork.com` 20/20/20, `www.reddit.com` 20,
`www.saanichnews.com` 10, `www.timescolonist.com` 20, `feeds.bbci.co.uk` 20,
`cheknews.ca` 10, `stereogum.com` 20, `feeds.arstechnica.com` 20,
`weather:s0000775` 1.

**THE FOUR THAT FAILED, AND THE THREE 429s ARE OURS:**

```
   7 www.reddit.com        status=200  ok=True   items=20
   8 www.reddit.com        status=429  ok=False  items=0   bytes=0
   9 www.reddit.com        status=429  ok=False  items=0   bytes=0
  10 www.reddit.com        status=429  ok=False  items=0   bytes=0
  13 www.victoriabuzz.com  status=403  ok=False  items=0   bytes=7355
```

Positions 7 to 10 are four reddit feeds fetched in sequence: the first got 200
with 20 items and the next three were rate-limited. **So the fetch walks
seventeen feeds with no per-host pacing, and a host holding four of them serves
one and throttles three — every three hours, permanently, not a transient.**
3 of 18 sources lost to our own request rate. The remedy is pacing or
de-duplicating per host and it is a brief, not a comment.

`www.victoriabuzz.com` is a **403 WITH A BODY** — 7,355 bytes returned, 0 items
parsed — so a block page answered rather than a refusal at the connection. Same
family as the `cbc.ca` User-Agent stall this brief fixed, different remedy, and
distinguishable ONLY because `bytes` is on the row. A 403 at 0 bytes and a 403
at 7,355 bytes are different problems.

### 12.2 A CORRECTION OF MY OWN, AND IT IS THE READ-ONE-ELEMENT FAULT

I reported to the planning session that the cache row "cannot say why a source
failed", its per-source keys being "exactly `[items, kind, ok, source]`". **That
was wrong and it was my reader, not the row.** I printed
`sorted(srcs[0].keys())` — entry 0, which is the WEATHER entry — and generalised
one element's shape to all eighteen, after which my `.get()` defaults
manufactured `items: 0` for entries whose keys I had never looked at. Read per
entry there are TWO shapes: **1** entry `[items, kind, ok, source]` and **17**
entries `[bytes, items, ok, source, status, truncated]`. The row has carried
`status` since `223029d9` (2026-09-06) and `error` on the exception branch since
`3c8c9c75` (10:39Z that day). The planning session caught it at the WRITER,
which is the no-writer rule pointed at a missing-field claim: a missing-field
claim is established at the writer's source, never from a null on one surface.
The same reader also reported `kinds={'weather': 1, 'feed': 17}` — the 17 was my
sampler's own default, since `kind` is written only on the weather entry.

### 12.3 THE 94-SECOND NEAR MISS

The fetch ran 13:17:03Z, the summarise finished 13:17:17Z, and a four-gate
receipt of mine stopped Tier A at **13:18:51Z** — 94 seconds later.
`briefing_summarize` is a model call at AMBIENT priority, so two minutes earlier
and the fetch would have succeeded while the summary died on a dead engine: the
first real fill in 259 attempts would have read as a half-failure caused by the
operator. That margin was not planned; it exists because a peer's diagnosis
delayed the receipt by twenty minutes. **A cron and an announced outage on the
same box are not independent, and nothing in the receipt consults the job
grid** — `FETCH_CRON` is `17 */3 * * *` on `jobs.timezone` (UTC-7), so the UTC
grid is 07/10/13/16/19/22/01/04 at :17 and a receipt started in the ten minutes
before one of those loses that fill.

### 12.4 AND THE FAMILY IS ABSENT AGAIN AFTER A RESTART, CORRECTLY

`/health.tools.families` carried `briefing` at 13:25Z and does NOT carry it
after the 15:50:16Z brain restart. That is the designed behaviour, not a
regression: the family is applied by `apply_family` from the two JOBS and keyed
on `state.briefing.summary`'s freshness, never registered at boot and never by
the probe. So it is legitimately absent from any restart until the next
`briefing_summarize`, and the Self block's sentence is the state to read in that
gap. It self-heals at the next grid fire.

### 12.5 A CORRECTION TO 12.1: THE 429s COST RYAN NOTHING, BECAUSE ELEVEN OF EIGHTEEN SOURCES NEVER REACHED HIM

§12.1 says "3 of 18 sources lost to our own request rate". That is true and it
is the weaker half of the truth, so the stronger sentence belongs here:
**`MAX_ITEMS = 100` truncates in FETCH ORDER, and the cap is spent by position
seven.** Measured on the 16:17:03.736Z row, cumulative arithmetic exact:

| pos | host | yielded | cumulative | kept |
|---|---|---|---|---|
| 1 | `weather:s0000775` | 1 | 1 | 1 |
| 2 | `www.cbc.ca` | 18 | 19 | 18 |
| 3 | `www.cbc.ca` | 20 | 39 | 20 |
| 4 | `dailyhive.com` | 20 | 59 | 20 |
| 5 | `pitchfork.com` | 20 | 79 | 20 |
| 6 | `pitchfork.com` | 20 | 99 | 20 |
| 7 | `pitchfork.com` | 20 | 119 | **1 of 20** |
| 8 | `www.reddit.com` (200) | 20 | 139 | **0** |
| 9-11 | `www.reddit.com` (429 x3) | 0 | 139 | 0 |
| 12 | `www.saanichnews.com` | 10 | 149 | **0** |
| 13 | `www.timescolonist.com` | 20 | 169 | **0** |
| 14 | `www.victoriabuzz.com` | 20 | 189 | **0** |
| 15 | `feeds.bbci.co.uk` | 20 | 209 | **0** |
| 16 | `cheknews.ca` | 10 | 219 | **0** |
| 17 | `stereogum.com` | 20 | 239 | **0** |
| 18 | `feeds.arstechnica.com` | 20 | 259 | **0** |

**259 fetched, 100 kept, 159 discarded.** Eight sources' content thrown away
whole; position 7 lost 19 of its 20. So the briefing Ryan hears is `cbc` +
`dailyhive` + `pitchfork` + the weather and nothing else, **ever** — both local
Victoria papers, victoriabuzz, cheknews, the BBC, Ars Technica, stereogum and
every reddit feed sit below the cut.

**So the reddit 429s are a correctness-and-politeness fault, not a content
one.** The reddit feed that answers 200 with 20 items contributes 0 of 100 just
as the three throttled ones do. §12.1's figure stands as written; what it does
not say, and this does, is that **11 of 18 sources are lost to the cap
regardless of the rate limit**.

**And the order that decides it is an accident.** I wrote `BRIEFING_SOURCES` at
2026-10-14T05:36:56Z as the URL halves of `feeds.txt` in that file's own order.
I did not choose it as a priority ranking and it is functioning as one — which
made "which sources is the briefing made of" a question nobody had asked, and
Ryan's to answer rather than ours.

**RESOLVED THE SAME DAY by decision 72 and one constant**, recorded here so a
reader of this table does not act on it: `ITEMS_PER_SOURCE` already existed at
20 as `parse_items`' own limit with a single caller taking the default, so his
"top 5 from each source" is `= 5` and nothing else. Against these same yields
that gives 1 + 5x14 = **71** items (86 with all four reddit answering), under
`MAX_ITEMS` 100, so **the fetch-order truncation can no longer bind and every
answering source reaches the summary**. The table above is therefore the
PRE-FIX RECORD of 2026-10-14T16:17Z and is not edited to match the present.

### 12.6 Three fires decomposed, and the 19:17Z fill with `ITEMS_PER_SOURCE = 5`

Every figure here was read on gx10-1 from `state.briefing.cache`. **That cache
is the only place the per-source detail of a fetch exists, and the next fire
overwrites it in place** — see §12.7 — so the FAILURES column of the table
below cannot be re-read from any store. The `sources` / `ok` / `items`
aggregates can be: they are in the ledger's 263 `briefing_fetch` rows, keyed
`$.job`, as §12.7 records after correcting this section's first account of it.

| fire | `fetched_at` | sources | ok | items | failures |
|---|---|---|---|---|---|
| 13:17Z | 13:17:03.270Z | 18 | **14** | 100 | `www.reddit.com` 429 x3, `www.victoriabuzz.com` 403 (7,355 bytes returned) |
| 16:17Z | 16:17:03.736Z | 18 | **15** | 100 | `www.reddit.com` 429 x3 |
| 19:17Z | 19:20:04.753Z | 18 | **18** | **86** | none |

175 went to the robot at 18:23:44Z, between the second and third rows.

**The 429s were ours, and the fix proves it.** The source list carries four
`www.reddit.com` feeds at positions 7-10; un-paced, the first call spent the
bucket and the next three came back 429, three times out of four, at both the
13:17Z and 16:17Z fires. In the 19:17Z fill all four answer 200, and three of
them carry `waited_s` of 61.0, 60.0 and 59.0 with `ratelimit_remaining 0.0` and
`ratelimit_reset` 58 / 57 / 56. Same host, same count of affected calls, read
before and after: `ok` 15 -> 18 is arithmetic over two measurements rather than
a plausible mechanism. `www.victoriabuzz.com`'s 403 recovered on its own between
13:17Z and 16:17Z and has not returned.

**The 19:17Z fill in detail.** Ten samples 90 s apart from 19:17:20Z. Samples 1
(19:17:20Z) and 2 (19:18:50Z) still carried the stale 16:17:03.736Z summary, so
the fetch was in flight across both; the fresh summary appeared at sample 3
(19:20:20Z) and was identical across the remaining eight samples to 19:30:51Z.
Fire to `fetched_at` is ~184 s, inside `FETCH_WALL_CAP_S = 300.0` (`briefing.py:138`) with 116 s to
spare. `retried` 0, `skipped` 0, no non-200, no `retry_after`. Every one of the
17 feeds reads `items=5`; none reads 20. `sorted(keys)` of a feed entry is
`['bytes', 'items', 'ok', 'source', 'status', 'truncated']` — the six-key feed
shape of §12.1, with the weather entry still the other shape.

**The wall is pacing, and almost nothing else.** The three waits sum to **180 s
inside a 184 s fetch**, serially, for one host. `RETRY_WAIT_CAP_S = 70.0` (`briefing.py:168`) was
never approached. `skipped: wall_cap` — pre-registered as a finding and not a
flake — did not occur, and the non-event is recorded here because a
pre-registration only pays if it is.

**The cap can no longer bind.** The old sum was 1 + 18 + 20 + 20 + 20 + 20 = 99
against `MAX_ITEMS = 100` (`briefing.py:103`), which is the arithmetic of §12.5: position 7 kept 1
item of its 20 and positions 8-18 kept none. The new sum is 1 + 17x5 = **86, and
86 is the ceiling rather than the day's luck** — it is what every source
contributing its full share adds up to, leaving 14 items of headroom. Decision
72 did not re-order the truncation, it removed the possibility of it: no fetch
order can starve a tail while the ceiling sits under the cap.

**One limit on the `items=5` reading, and it is the reason the reading is
trustworthy.** It is the live writer's own per-source value, taken with **no
monkeypatch** — deliberately, because `parse_items`' `limit` default binds at
definition time (`briefing.py:456-457`, `limit: int = ITEMS_PER_SOURCE`,
with the constant at `:102`), so patching `ITEMS_PER_SOURCE` and re-calling returns the old
number whether or not the constant reaches the live path. The falsifier
pre-registered for this section was "if any source still reads 20, the constant
is not reaching `parse_items`' caller and the whole truncation fix is inert" —
and the probe that suggests itself for checking it manufactures exactly that
finding. It did not fire on any of the 17 feeds.

### 12.7 What a fetch leaves in the record: the AGGREGATES survive, the ATTRIBUTION does not

**CORRECTED 2026-10-14T23:0xZ, by the planning session, against the writer.**
The first version of this section said "there is no per-source fetch row in the
ledger" and listed the only `integration` events as `briefing_summary` and
`music_nightly`. **That was wrong, and it was wrong because of how it was
measured.** `briefing.py`'s `_record({...})` appends a row on every successful
fetch keyed **`$.job`**, not `$.event`, so a census of
`json_extract(json, '$.event')` reads all of them as NULL:

| census key, over `source='integration'` | what it returns |
|---|---|
| `$.event` | `briefing_summary` 35, `music_nightly` 35, `scrobble_skipped` 1, **`NULL` 938** |
| `$.job` | **`briefing_fetch` 263**, `briefing_summarize` 4, `mind_music_scrobble` 1, `NULL` 741 |

**263 `briefing_fetch` rows exist, from 2026-09-06T16:17Z to 2026-10-14T22:20Z**,
and the 16:17Z fill this file said was unrecoverable was re-readable the whole
time — `id=1635320`, `{ok: 15, sources: 18, items: 100, weather_sources: 1,
weather_ok: 1, unrecognised_sources: 0}`.

**The fault was in the output, unread.** The census that produced the first
version printed `(None, 130)` beside the two events it reported, and the section
was written saying "nothing else". A census whose largest bucket is NULL has
classified nothing; the denominator was on the screen. Two naming conventions
coexist in one `source`, so **one key's census is not a census** — group by each
candidate key and put the other beside it as the control.

**AND "263 ROWS EXIST" INVITES THE WRONG INFERENCE, SO HERE IS THE
DECOMPOSITION.** By `tuple(sorted(keys))`, the 263 are **258 skip rows**
(`['job','reason','status']`, 2026-09-06T16:17Z to 2026-10-14T07:17Z), **one
`unreachable`** (`['detail','job','reason','status']`, 10:17Z) and **four
fills** carrying the aggregates. 259 skips and four fills — which is §12's own
figure, reached from a different table and tying out exactly. So every
*successful* fetch has always left its aggregates; there have only ever been
four. Census by key SHAPE rather than by a field named in advance: grouping on
"does it have `ok`" would have given two buckets and hidden that the 10:17Z row
carries a `detail` key the other 258 do not.

**WHAT STANDS, AND IT IS NARROWER THAN WHAT WAS PUBLISHED.** `$.sources` on
those rows is a COUNT (18), not an array: **0 of 263 carry a per-source list**.
So the aggregates are durable and re-readable, while *which host failed with
which status* existed only in `state.briefing.cache` — keyed by name, with an
`updated_at` and **no history**, overwritten in place by each fire. The question
"which feed failed at 16:17Z" still has no answer in the record. **The destroyed
thing is the ATTRIBUTION, not the measurement**, and decision 72 and 175's
pacing were tuned on attribution the record could not have supplied.

The §12.6 rows survive only because they were read while they existed and then
pasted into a peer message, which the peer pasted back. The ordinary rule — a
result that exists only in chat does not exist — holds, with a sharper edge:
**our own measurements are the citations most likely to go missing, not the ones
most likely to sound settled.** And one correction to the edge as first written:
before offering to re-take a reading, ask which store it came from. An
append-log (`ledger`, `runs`) can be re-read at leisure; a table keyed by name
(`state`) cannot be re-read at all. The first version of this section got the
conclusion right about a dig for the attribution and gave a false mechanism for
it — and the mechanism is the half another reader builds on. Task 182 adds the
per-source list to the row — landed on the robot at 2026-10-15T00:37:09Z, and the 01:17Z fill is the first row in the record that carries one (results 182, its section 6).

### 12.8 The 22:17Z fire reproduces it, and 86 was predicted before either fill

The next fire reads the same, every column:

    briefing_fetch      last_start 22:17:00.000Z  last_end 22:20:05.409Z   (185 s)
    briefing_summarize  last_start 22:20:05.409Z  last_end 22:20:21.644Z   (16.2 s)
    18 of 18 ok, 86 items, 5 on every feed, waits 61.0 / 60.0 / 59.0,
    retried 0, skipped 0, failures none

So 175 has **two independent fills** behind it rather than one, and the second
was read on a fire nobody had planned to read.

**86 is a prediction, not a postdiction.** §12.5's closing paragraph — written
before either fill — put decision 72 at `1 + 5x14 = 71` items with the four
reddit sources failing, and **86 with all four answering**, both branches named
in advance. The fills landed on the second branch twice. That is the shape a
prediction should have: the falsifiable term stated, both outcomes enumerated,
and neither one able to absorb a surprise after the fact.

**And the summarize's measured span is 16.2 s against a 180 s cap**, which is
worth recording because the cap is what a receipt guard must use. 180 is the
right conservative bound for refusing a window; 16 s is what the job actually
costs. The two numbers are both correct and are not interchangeable — the first
bounds the risk, the second describes the day.
