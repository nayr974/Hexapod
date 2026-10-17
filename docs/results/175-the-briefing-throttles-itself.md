# Task 175: the briefing fetch throttles itself

Box: **gx10-2** builds (`brain/src/brain/integrations/briefing.py`; no live
unit on gx10-2 imports it, so the worktree rule is scoped off here — task 111
OBJECT_CAP's ruling, as in results 174 §1). **gx10-1 publishes** at its next
gated brain restart. Brief:
`docs/tasks/175-the-briefing-throttles-itself.md` (the planning session,
2026-10-14, from gx10-1's results 170 §12).

## 0. The answer in five lines, and two of them change what the task is

1. **The limit is ONE REQUEST PER 60-SECOND WINDOW, PER HOST** — measured, not
   inferred, and not per endpoint. `x-ratelimit-remaining` reads **0.0 after a
   single request**. That is the entire production failure: position 7 spends
   the only allowance and positions 8, 9 and 10 arrive with nothing left.
2. **`Retry-After` IS NEVER SENT.** `ABSENT` on all four readings including
   the 429. The brief's step 2 retries only on a 429 "carrying `Retry-After`",
   so **as written it could never fire on this host** — green, inert, and
   indistinguishable from a working retry. The pacing keys on
   `x-ratelimit-reset`.
3. **The mechanism was summoned, not reasoned about.** A second request 0.7 s
   after the first, to a *different path on the same host*, is the production
   429 reproduced on demand.
4. **Correct pacing costs more wall time than the job is allowed**: four feeds
   at a 60 s per-host gap is 180 s of waiting against
   `FETCH_WALL_CAP_S = 120.0` (briefing.py:101).
5. **AND THE FEEDS BEING THROTTLED CONTRIBUTE NOTHING TO THE BRIEFING TODAY**
   — 0 of 100 kept items are reddit's, including the one that returns 200
   (gx10-1's cap arithmetic, § 3). So the 429s cost Ryan nothing he would
   otherwise have heard, and 175's real decision is not about reddit.

## 1. Arm 0, and why the brief's three arms were not run

The brief's step 1 asks for four back-to-back requests, then four paced, then
four with a descriptive agent. **Those three arms contend for one host's rate
budget**, so run in one pass they are one arm with three labels: the
back-to-back arm spends the budget the paced arm then measures. Separating
them needs a recovery window — and **that window had never been measured by
anything**, because `briefing.py`'s per-source row carries
`ok, status, bytes, truncated, items` and **no header at all**. gx10-1's two
observed fires establish that the failure reproduces and are silent on the
reset interval; no query over its rows could have recovered it.

So arm 0 established the window with the cheapest possible probe — **a single
GET**, which cannot contaminate the window it is measuring where a
four-request probe would. The client is production's, not a stand-in:
`BriefingProbe._open` (briefing.py:235-241) with
`follow_redirects=True`, `headers={"User-Agent": USER_AGENT}` and
`timeout=FETCH_TIMEOUT_S` per request. Script:
`bench/175/gx10-2/arm0_single.py`, and the mechanism arm
`bench/175/gx10-2/arm0b_mechanism.py`.

**The four URLs are gx10-1's own `BRIEFING_SOURCES` entries**, read by it from
that one key with a parser and never `source`d — positions 7-10, genuinely
consecutive with no other host between (5-6 `pitchfork.com`, 11
`www.saanichnews.com`):

| position | url | live result, both fires |
|---|---|---|
| 7 | `https://www.reddit.com/r/canucks/.rss` | **200** |
| 8 | `https://www.reddit.com/r/Music/.rss` | 429 |
| 9 | `https://www.reddit.com/r/technology/.rss` | 429 |
| 10 | `https://www.reddit.com/r/VictoriaBC/.rss` | 429 |

**And why using gx10-1's four rather than four of my own matters is NARROWER
than I first argued.** I claimed four feeds of mine would be a different
population. gx10-1 corrected that: for a limiter keyed on IP-and-host, any
four paths on `www.reddit.com` spend the same budget. **Measured below, it was
right** — the limiter has no per-endpoint component. So what the real paths
buy is **reproducing the observed failure**, not the rate. Recorded as "the
host is the same and the paths are the real ones", not as "the population
differed".

## 2. The readings

Production's client, one process, 48 s, bounded well clear of the 19:17Z fire.
Headers and statuses only; the byte COUNT only, never bodies.

| at (UTC) | path | status | remaining | used | reset | `retry-after` |
|---|---|---|---|---|---|---|
| 17:02:36.273Z | `/r/Music/.rss` | 200 | **0.0** | 1 | 43 | **ABSENT** |
| 17:03:16.733Z | `/r/Music/.rss` | 200 | **0.0** | 1 | 43 | **ABSENT** |
| 17:03:17.454Z | `/r/technology/.rss` | **429** | 0.0 | 1 | 42 | **ABSENT** |
| 17:04:04.564Z | `/r/technology/.rss` | 200 | 0.0 | 1 | 55 | **ABSENT** |

**ONE REQUEST EXHAUSTS THE BUDGET.** `remaining 0.0` / `used 1` on the very
first reading, 45 minutes after a production fire — so this is not a burst
being too large and **no plausible small gap fixes it**.

**THE LIMIT IS PER HOST, NOT PER ENDPOINT.** Reading 3 is a *different path*
from reading 2, 0.7 s later, and it is 429. That closes the granularity
question gx10-1 flagged as unanswerable from the store.

**THE WINDOW IS 60.0 s AND BOUNDARY-ALIGNED, derived from the readings rather
than assumed.** Reading `x-ratelimit-reset` as seconds until the window ends:

```
17:03:16.733Z  reset 43  ->  boundary 17:03:59.733
17:03:17.454Z  reset 42  ->  boundary 17:03:59.454    <- the SAME boundary, to 0.279 s,
17:04:04.564Z  reset 55  ->  boundary 17:04:59.564       counting down in real time
                                                       <- the NEXT boundary, 60.110 s later
```

Two boundaries 60.0 s apart, from three readings, with the second confirming
the first to a quarter of a second. **The 429 body is 0 bytes.**

**AND THE MECHANISM WAS SUMMONED.** Reading 3 is the production failure on
demand: spend the allowance, request again inside the window, get the 429.
A race you can summon is one you must summon rather than reason about (task
112 C.9), and this one is summonable in under a second.

## 3. THE FINDING THAT CHANGES THE TASK: the throttled feeds are below the cap anyway

gx10-1's arithmetic, over the 16:17:03.736Z fire. `MAX_ITEMS = 100` truncates
in **fetch order**:

```
pos  host                   yielded  cumulative  kept
  1  weather s0000775             1         1      1
  2  www.cbc.ca                  18        19     18
  3  www.cbc.ca                  20        39     20
  4  dailyhive.com               20        59     20
  5  pitchfork.com               20        79     20
  6  pitchfork.com               20        99     20
  7  pitchfork.com               20       119      1   <- the cap falls HERE
  8  www.reddit.com (200)        20       139      0
 9-11 www.reddit.com (429 x3)     0       139      0
 12  www.saanichnews.com         10       149      0
 13  www.timescolonist.com       20       169      0
 14  www.victoriabuzz.com        20       189      0
 15  feeds.bbci.co.uk            20       209      0
 16  cheknews.ca                 10       219      0
 17  stereogum.com               20       239      0
 18  feeds.arstechnica.com       20       259      0
```

1 + 18 + 20 + 20 + 20 + 20 = 99, so position 7 keeps exactly **1 of its 20**
and everything after it keeps **0**. **259 fetched, 100 kept, 159 discarded.
Eight sources' content is thrown away in full**: both local Victoria papers,
victoriabuzz, cheknews, the BBC, Ars Technica, stereogum and every reddit
feed.

**So pacing all four reddit feeds would spend 180 s — over the wall cap — to
fetch items the cap then discards.** Whichever way the pacing goes, reddit
stays below the cut unless the ORDER or the CAP changes.

**AND IT WEAKENS gx10-1's OWN HEADLINE, which it is correcting in results 170
§12 rather than leaving standing.** "3 of 18 sources lost to our own request
rate" becomes **"3 of 18 lost to our own request rate, and 11 of 18 lost to
the cap regardless"** — the 429s cost Ryan nothing he would otherwise have
heard. That makes the 429s a **correctness-and-politeness** problem, not a
content one.

## 4. The decision that is NOT a worker's, stated and not taken

**Which six sources the briefing actually contains is currently decided by
position in an env var nobody chose as a priority ranking.** gx10-1 wrote the
seventeen feeds from the old robot's `feeds.txt` in alphabetical-ish source
order at 2026-10-14T05:36:56Z and says plainly it did not choose it as a
ranking; it is functioning as one.

So the real question Ryan or planning faces is not "how many subreddits" but
**"which sources does the briefing contain, and in what order"** — and the
pacing options all inherit that answer:

| option | wall cost for 4 reddit feeds | changes what Ryan hears? |
|---|---|---|
| raise `FETCH_WALL_CAP_S` | 180 s | no, but the job gets 3x longer for discarded items |
| rotate one subreddit per fire | 0 s extra | yes — each feed refreshed every 12 h |
| fetch two per fire | 60 s | yes |
| drop to one reddit feed | 0 s extra | yes |
| **reorder or raise `MAX_ITEMS`** | unchanged | **yes, and this is the actual lever** |

**Nothing is built for this and nothing is chosen here.** The pacing lands so
that whichever way it goes is a **constant**, not a rewrite.

## 7. What landed (steps 2, 2b, 3 and 4)

### Decision 72 made step 2b a ONE-CONSTANT change, because the tree already had the mechanism

Ryan, 2026-10-14T17:14Z, verbatim: **"the top 5 from each source would be
fine. Keep reddit feeds."**

**`ITEMS_PER_SOURCE` already existed at 20** and is `parse_items`' own limit,
with exactly one caller taking the default. So his ruling is
`ITEMS_PER_SOURCE = 5` and nothing else: eighteen sources yield at most **90**
against `MAX_ITEMS` 100, the fetch-order truncation can no longer bind, and
every source that answers reaches the summary.

> **CORRECTED 2026-10-17 (task 216, gx10-2): it reaches the CACHE, not the
> summary.** The sentence above is true of the FETCH and false of the thing it
> names. `mind/briefing.items` then cut the cache to the first `ITEM_LIMIT`
> (30) **in source order**, and source order is the env var's order, so the
> model only ever saw the feeds at its head. Measured through the real writers
> on the pre-216 tree with the live eighteen-feed list: **30 headlines from 4
> of 12 distinct sources**. The music reviews, the hockey subreddit, Ars
> Technica and both local papers reached the cache every three hours and never
> reached a prompt — which is what Ryan reported on 2026-10-17 06:18Z. Results
> 170 found this truncation at the fetch and decision 72 moved it one stage
> downstream, where this sentence did not look. The cap is removed in 216
> (RYAN-DECISIONS 91); after it, 90 headlines from 12 sources under 7 headings.

**A round-robin interleaver was written and then thrown away.** Planning's
first amendment asked for one, and it would have been a second per-source
limiter built alongside the one the module already had — "does the tree
already answer this?" from the wrong side, caught because his ruling landed
before it was committed. The `collected[:MAX_ITEMS]` line stays as a safety
bound with a comment saying it becomes a content decision again past twenty
sources.

### Step 2: paced by the host's own number, never a blanket gap

| constant | value | why that value |
|---|---|---|
| `HOST_GAP_MARGIN_S` | 3.0 | the reset counts down in whole seconds to a boundary; waking exactly on it races the boundary |
| `RETRY_WAIT_CAP_S` | 70.0 | a hostile or mistaken header cannot hold the job |
| `MAX_RETRIES_PER_SOURCE` | 1 | a second cannot help a per-window allowance |
| `WALL_CAP_MARGIN_S` | 20.0 | reserved so the record always lands |
| `FETCH_WALL_CAP_S` | **120.0 → 300.0** | below |

**There is no blanket per-host gap, deliberately.** Seventeen of eighteen
sources never throttle us; a fixed gap would cost minutes for nothing. The
loop waits only for a host that has *said* it is out of allowance, by that
host's own number — and **the signal usually arrives on a 200, not a 429**:
position 7 answered 200 carrying `remaining 0.0, reset 43`, so positions 8-10
are paced *before* they are sent. Waiting only on a 429 would spend a failed
request to learn what the successful one already said.

**`Retry-After` is honoured first where it exists and `x-ratelimit-reset` is
the fallback that actually fires here.** The HTTP-date form is treated as
absent — parsing it would age the host's clock against ours, which is 139.3's
told_silent damper in a new costume.

**THE WALL CAP ROSE BECAUSE THE SCHEDULER CANCELS, NOT BECAUSE 180 > 120.**
`scheduler.py:389` cancels the handler at `wall_cap_s` (`supervisor.py:301`
passes `FETCH_WALL_CAP_S`), so a wait crossing the cap does not truncate the
row — **the job is cancelled, nothing is written, and `state.briefing.cache`
keeps the previous fetch**. At 120 s the paced path would have lost the whole
briefing every three hours, which is strictly worse than the 429s it fixes.
The arithmetic is in the constant's comment:

```
18 requests at ~0.7 s each (measured)           12.6 s
3 paced same-host gaps, 60 s window + 3 margin 189.0 s
                                      expected 201.6 s
cap 300.0 less WALL_CAP_MARGIN_S 20.0       -> 280.0 s deadline, 78.4 s spare
4 unexpected retries would add 252 s        -> a recorded `skipped: wall_cap`
300 s against the 3-hourly interval            2.78 %
```

**The recorded skip is load-bearing, not decoration**: it is what keeps an
over-budget fetch from becoming a cancellation.

### The writer-side item, which is why arm 0 had to exist at all

The per-source row now carries `retry_after`, `ratelimit_remaining` and
`ratelimit_reset` **when present** — recorded only when present, so an absent
header and an unrecorded one are not the same blank. Headers and statuses
only, never bodies. Before this, the quantity every pacing decision turns on
was published nowhere a reader could bound to an instant, which is
`rest_factor`'s missing column and 153 B's missing row in a third costume.

**No `row_keys` change is needed, and the brief asked me to check**: neither
`row_keys` module nor `tests/rules/test_row_keys.py` mentions `briefing` at
all (0 occurrences), so no declared key set covers this row. The conditional
in the acceptance resolves negative — recorded so a later reader does not
read it as skipped.

### Step 4: the fixtures, and no test waits on a real second

Nine tests in `tests/rules/test_integrations_briefing_music.py`, through the
`httpx.MockTransport` seam. `fetch_handler` takes `monotonic` and `sleep`
**separately from `clock`** — `clock` is a wall clock for the record's
stamps, pacing measures elapsed, and a quantity aged across two clock domains
is silently inert. `FakeDurations.sleep` advances the fake clock instead of
waiting, so the handler's own `elapsed()` reads the wait back and the
wall-cap branch is reachable offline.

| test | what it pins |
|---|---|
| `…a_200_SAYING_THE_ALLOWANCE_IS_SPENT_PACES_THE_NEXT_REQUEST` | the fix needing no 429; the 43+3 wait; the headers on the row; `retry_after` **absent, not blank** |
| `…a_429_IS_RETRIED_ONCE_and_the_row_says_so` | one retry, `retried: true`, the wait from `x-ratelimit-reset` |
| `…a_host_that_429s_FOR_EVER_is_retried_once_and_then_recorded` | **one** retry, not a loop |
| `…a_WAIT_THAT_WOULD_CROSS_THE_WALL_CAP_IS_A_RECORDED_SKIP` | the skip, and that the row still lands |
| `…FIVE_PER_SOURCE_MEANS_EVERY_SOURCE_REACHES_THE_SUMMARY` | decision 72 end to end, shares differing by at most one |
| `…an_UNPACED_HOST_IS_NEVER_WAITED_FOR` | the absence of a blanket gap |
| `…an_HTTP_DATE_RETRY_AFTER_IS_TREATED_AS_ABSENT` | the fallthrough to `x-ratelimit-reset`, with the date still recorded |
| `…the_SECONDS_PARSERS_refuse_what_they_cannot_use` | every parser shown an input it must reject |
| `test_headlines_are_capped_per_source_and_truncated` | repinned to **his number**, not to the constant alone |

**THREE FIXTURE FAULTS, FOUND BY THE FIXTURES FAILING HONESTLY**, each worth
more than the test it fixed:

1. **Every fixture asserted against a record with no `sources` key.**
   `fetch_handler` *consults reachability first* — an unprobed integration
   returns the "skipped, unreachable" record and none of the pacing runs. The
   production order is probe-then-fetch and the helper `drive_paced` now does
   that, clearing the recorder because the probe's request is the consult's
   and not the loop's.
2. **The always-429 host failed the PROBE**, so the retry branch never ran and
   the test read `0 == 2`. That is the consult working; the handler now
   answers the probe 200 and 429s thereafter.
3. **A single enormous `reset` does not reach the wall-cap branch** —
   `RETRY_WAIT_CAP_S` caps any one wait at 70 s, which always fits the 280 s
   deadline. The branch is about the budget *accumulating*, so it takes six
   same-host sources. The failure proved the hostile-header cap works before
   it proved the budget does.

**And one fault of mine that reached outside its own scope**: a blanket
rename of `seen`/`calls` in my patch script rewrote one assert in a
**pre-existing** test (`…CARRIES_OUR_OWN_USER_AGENT`), which went red and was
reverted. A string replace across a shared file is the harness-that-unwrites
family; the single line is named here rather than quietly fixed.

### The reverse-apply, two arms (`bench/175/gx10-2/reverse_apply.py`)

```
BASELINE, the tree as it stands: exit 0    31 passed
ARM A  ITEMS_PER_SOURCE 5 -> 20            exit 1   2 failed
         assert 20 == 5 ;  assert (3 * 20) == 15
ARM B  the pacing removed                  exit 1   2 failed, 1 passed
         assert [] == [46.0] ;  no wall_cap skip recorded
   both arms: bytes equal snapshot, git diff byte-identical (16,554 chars,
   dirty before the arm: True)
```

**Arm B's "1 passed" is `…an_UNPACED_HOST_IS_NEVER_WAITED_FOR`, and it is
supposed to pass there**: it asserts that a silent host is *not* waited for,
which removing the pacing trivially satisfies. It is the negative control and
cannot discriminate — said here so the 1-passed is not read as a hole, the
same note results 174 §4 needed.

## 5. What is still owed

* step 2, the per-host pacing at the writer, keyed on `x-ratelimit-reset`
  with `Retry-After` kept as the fallback for hosts that do send it;
* step 3, the descriptive-agent comparison — now a clean single-variable test
  rather than one contending arm of three. **gx10-1's bound, taken**: at one
  request per window two agents need two windows and cannot share one, so the
  arm is ≥120 s of wall time for two readings and a repeat puts it over; it is
  bounded explicitly so it does not become another measurement of arm order;
* **a writer-side item neither the brief nor 170 names, and it is why arm 0
  had to exist**: the per-source row should carry `Retry-After` and any
  `X-Ratelimit-*` when present — headers and statuses only, never bodies. The
  quantity every pacing decision turns on is published nowhere a reader can
  bound to an instant, which is `rest_factor`'s missing column and 153 B's
  missing row in a third costume;
* the four gates, the receipt announced to gx10-1 directly, and its publish.

## 8. The architecture of record

**Serves `docs/architecture/personality.md` section 9** (the hands: tools and
being useful — the briefing row).

**The audit row moved in this push**, per the convention Ryan set on
2026-10-14: section 14's `| 9 | memory, camera, briefing, deep think,
enrolment tools |` row keeps its **LIVE** status, because the tools are live,
and its note now records the pacing's true state —

> **175 is IN THE TREE at `d8ca672b`, not yet on the robot**

— rather than "175 paces it", which would have claimed a published change.
`LIVE` in that table means *on the robot*, the brain restart is gx10-1's, and
an offline green plus a receipted commit is not a field change. That is the
same distinction results 174 §6 had to make about its own step line, and it
is the distinction the audit exists to keep. The note moves to the fill itself
once a post-restart `briefing_fetch` row is read.

**No other row changed.** 175 touches no faculty's status: the briefing was
already LIVE and stays LIVE; what changed is how politely it fetches and how
its hundred items are chosen.

## 6. Request budget spent, for gx10-1's record

**Five requests to `www.reddit.com` between 17:02:36Z and 17:04:04Z**, all
inside 60 s windows the 3-hourly cron does not use. The 19:17Z fire sees a
budget untouched by this measurement. Before-stamp
`state.briefing.cache.fetched_at = 2026-10-14T16:17:03.736Z` (gx10-1, read on
request — gx10-2 has no store access and asked rather than inferred).
