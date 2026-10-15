# Task 182: the briefing fetch leaves its per-source record

Box gx10-1. Brief `docs/tasks/182-the-briefing-fetch-leaves-its-sources-in-the-record.md`
(the planning session, 2026-10-14). Serves `docs/architecture/personality.md`
section 9 and convention 10's trace rule.

## 1. Step 1: the rows were there, and the first census could not see them

**The planning session was right and results 170 §12.7's first version was
wrong.** The writer keys its ledger row `$.job`; the census that produced
§12.7 grouped by `$.event` and read every one of them as NULL.

| census key, over `source='integration'` | what it returns |
|---|---|
| `$.event` | `briefing_summary` 35, `music_nightly` 35, `scrobble_skipped` 1, **`NULL` 938** |
| `$.job` | **`briefing_fetch` 263**, `briefing_summarize` 4, `mind_music_scrobble` 1, `NULL` 741 |

**The fault was in the output, unread.** The first census printed `(None, 130)`
beside the two events it reported and the section was written saying "nothing
else". A census whose largest bucket is NULL has classified nothing. Two naming
conventions coexist in one `source`, so one key's census is not a census: group
by each candidate key and put the other beside it as the control.

### 1.1 And the 263 decompose into something already in the record

| n | keys | span |
|---|---|---|
| **258** | `['job', 'reason', 'status']` | 2026-09-06T16:17Z .. 2026-10-14T07:17Z |
| **1** | `['detail', 'job', 'reason', 'status']` | 2026-10-14T10:17Z |
| **4** | `['fetched_at','items','job','ok','sources','status','unrecognised_sources','weather_ok','weather_sources']` | 13:17Z, 16:17Z, 19:17Z, 22:20Z |

259 skips and four fills. **That is 170 §12's own figure** — 258 `no sources
configured` then exactly one `unreachable` at 10:17Z — reached from a different
table, and the two tie out exactly. So every *successful* fetch has always left
its aggregates; there have only ever been four. §12.7's corrected sentence
"263 rows exist, the aggregates are durable" is true and invites the wrong
inference, and §12.7 carries this decomposition for that reason.

**What is irrecoverable is the ATTRIBUTION.** `$.sources` is a COUNT on all 263
rows; 0 carry an array. Which host failed with which status lived only in
`state.briefing.cache`, keyed by name with no history. Decision 72 and 175's
pacing were tuned on attribution the record could not have supplied — the
planning session's sentence, and the justification for step 2.

## 2. The declared key set, and why a missing key is OMITTED

    ("host", "kind", "ok", "status", "items", "waited_s", "retried", "elapsed_s")

Always present: `host`, `kind`, `ok`, `items`, `retried`. Conditionally
present: `status`, `waited_s`, `elapsed_s`. **A key that does not apply is
omitted, never written as null** (`briefing.py:726-741`), for three reasons:
`json_extract` returns NULL for a missing path AND for a JSON null, so nulls
destroy the distinction from both sides while omission leaves `k in entry`
decidable; it is already this module's convention (`_header_notes` records a
header only when present); and the reader prints `-` for absent, so the
distinction survives to the glance.

`per_source_list` (`briefing.py:814`) asserts every entry against
`row_keys.BRIEFING_PER_SOURCE_KEYS` **before the row is written**, not only in
a test: a key outside the set is a leak of his news feed, and the cheapest
place to stop one is before it reaches a never-pruned table.

Field notes: `host` is `urlsplit(...).hostname` and nothing else — never a path
or query, which can carry a feed key. For weather it is the existing
`weather:<station>` string verbatim, because `dd.weather.gc.ca` is the same
hostname for every station on earth. `status` is the HTTP status, else the
exception CLASS, else `skipped:wall_cap`; a weather success has no `status` at
all. `retried` is a COUNT, not a flag, because a flag cannot tell one retry
from five. `elapsed_s` is written only where a request was attempted, so a
wall-cap-skipped source has none.

## 3. The size bound, measured and pinned

| | compact JSON |
|---|---|
| longest single entry (17-char hostname) | 105 B |
| the `per_source` list, 18 entries | 1,888 B |
| the whole ledger row | 2,077 B |
| the row it replaces | 175 B |

~2.1 kB per fetch, 8 fetches a day, ~16.6 kB/day on a never-pruned table, and
3.2 % of the store socket's 64 KiB line limit. O(sources), nothing nested, no
feed text; the only variable-length field is a hostname. Asserted by
`test_the_row_SIZE_BOUND_at_eighteen_sources` so the figure cannot go stale.

## 4. A BUG FOUND IN REVIEW, AND THE REPO HAD ALREADY WARNED ABOUT IT

The reader shipped with `DEFAULT_DB = ~/.local/state/hexapod/hexapod.db`. **The
store is `~/.local/share/hexapod/hexapod.db`**; `state` is the log directory and
has never held the database. `tools/rearm_read.py:63` carries this exact
warning already — *"a query against the wrong one finds no file and returns a
zero that reads as a clean answer (CLAUDE.md, 2026-10-13, twice)"* — and
`tools/quiet_gate.py:524` carries the same literal.

It failed LOUDLY only by luck: no file exists at the wrong path, so a bare run
raised `FileNotFoundError` instead of reading an empty store and printing a
clean, wrong, empty table. Corrected, with the three in-tree precedents cited
at the constant so the next reader does not have to rediscover them. Driven
against the live store by the corrected default, it reproduces step 1's census
exactly and prints `per_source=ABSENT` on all 263 existing rows — key presence
reading correctly on rows that predate the change.

## 5. Tests, and the reverse-apply

371 passed over `test_integrations_briefing_music.py` and `test_row_keys.py`
(42 collected in the briefing file: 31 pre-existing, 11 new); 97 passed over
three files the change did not touch. **Every fixture is built by calling the
writer** and reading the row the store appended; not one is hand-written.

Reverse-applying the single `per_source` write line: **7 failed, 35
deselected**; restored, 7 passed. The guard is also seen to fire —
`per_source_list` raises on an entry with an undeclared key, with a clean row
as the control.

**The leak test asserts the plant ARRIVED before asserting it did not travel.**
A title and a `?key=` link are planted on a real `results` row by patching
`_header_notes` as a module attribute; the test first asserts both are present
in `record["sources"][0]`, and only then that the ledger entry's keys are a
subset of the declared set and the string `PLANTED` appears nowhere in the row.
A leak test that never planted anything passes by construction.

## 6. The live table, READ

Published with a gated brain restart at **00:37:09Z** (child 49699,
`NRestarts 0`, `/health` 200, quiet gate OPEN on five clauses run bare, four
`.pth` sha256 identical either side). `tools/job_grid.py --window-minutes 2`
read **CLEAR** (rc 0) for the restart window; the same tool at
`--window-minutes 60` read **REFUSED** (rc 95), naming `briefing_fetch` at
01:17:00Z with its model call in flight to 01:25:00Z and `earliest clean start
2026-10-15T01:25:00Z`. The control matters: a grid that only ever says CLEAR is
not an instrument.

The **01:17Z fire is the first fill in the record with a per-source list**,
ledger id 1696877, `fetched_at 2026-10-15T01:20:05.400Z`, read by
`tools/briefing_fill.py` against the live store on the first sample:

    host                     kind     ok   status  items  waited_s  retried  elapsed_s
    weather:s0000775         weather  yes  -       1      -         0        0.505
    www.cbc.ca               rss      yes  200     5      -         0        0.138
    www.cbc.ca               rss      yes  200     5      -         0        0.041
    dailyhive.com            rss      yes  200     5      -         0        0.081
    pitchfork.com            rss      yes  200     5      -         0        0.207
    pitchfork.com            rss      yes  200     5      -         0        0.019
    pitchfork.com            rss      yes  200     5      -         0        0.019
    www.reddit.com           rss      yes  200     5      -         0        0.690
    www.reddit.com           rss      yes  200     5      61.0      0        0.678
    www.reddit.com           rss      yes  200     5      59.0      0        0.682
    www.reddit.com           rss      yes  200     5      60.0      0        0.743
    www.saanichnews.com      rss      yes  200     5      -         0        0.272
    www.timescolonist.com    rss      yes  200     5      -         0        0.179
    www.victoriabuzz.com     rss      yes  200     5      -         0        0.347
    feeds.bbci.co.uk         rss      yes  200     5      -         0        0.160
    cheknews.ca              rss      yes  200     5      -         0        0.085
    stereogum.com            rss      yes  200     5      -         0        0.109
    feeds.arstechnica.com    rss      yes  200     5      -         0        0.126

    aggregates: status=fetched ok=18 sources=18 items=86
                weather_sources=1 weather_ok=1 unrecognised_sources=0

The declared shape holds on the live path: 18 entries, the key union is exactly
the eight declared names, and **one entry has no `status` at all** — the
weather success, omitted rather than nulled, which is §2's decision visible in
the first real row.

### 6.1 THE ROW RECONCILES AGAINST A TOTAL IT DOES NOT COMPUTE

This is the measurement worth having, because it is a check the new fields
could fail:

| term | value |
|---|---|
| `waited_s`, summed over the 3 paced entries | **180.0 s** (61.0, 59.0, 60.0) |
| `elapsed_s`, summed over all 18 entries | **5.081 s** |
| their sum | **185.081 s** |
| the job row's own wall (`last_start 01:17:00.001Z` -> `last_end 01:20:05.400Z`) | **185.4 s** |
| accounted | **99.8 %** |

The per-source list does not produce the wall and the job row does not produce
the per-source figures, so the agreement is between two independent writers.
0.32 s is unaccounted, which is scheduling overhead and is stated rather than
absorbed.

**And it reframes the pacing finding sharply: the actual network work is 2.7 %
of the fetch.** 170 §12.6 had the waits at "180 s of deliberate wait inside a
184 s fetch" and could not say what the other four seconds were. They are
eighteen HTTP requests totalling 5.081 s, the slowest 0.743 s. The briefing is
not slow; it is **waiting on one host's rate-limit bucket**, and that is now
readable from the record instead of inferred from a cache that rotates.

### 6.2 The size bound, against the real row

Predicted at 18 sources in §3: **2,077 B**. Measured on the live row:
**2,076 B**. One byte, and in the conservative direction.

### 6.3 What is ABSENT, and is not zero

263 of the 264 `briefing_fetch` rows print `per_source=ABSENT` — every row
written before 00:37:09Z. That is the key-presence reading working: a reader
that defaulted a missing list to `[]` would report 263 fills with no sources,
which is exactly the fault 182 exists to stop.
