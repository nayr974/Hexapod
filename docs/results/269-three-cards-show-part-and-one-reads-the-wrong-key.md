# 269: three cards show part of what is there, and one reads the wrong key

**INCOMPLETE — steps 1 and 4 are landed, steps 2, 3, 5 and 6 are not.** The
brief was paused at a clean commit boundary on the planning session's queue
change (277 and 279 ahead of it, 2026-10-24). Nothing is half-applied: both
landed steps are green and pinned, and this file is written so the code does
not reach origin without its record.

Box gx10-2. Receipt by the classifier: **LIGHT**, reason line *"LIGHT: no
perception path, no replay-marked test, no shared test infrastructure, and
nothing collected only by test-overlay"*.

## 1. The route page's intents tables read the writer's key (step 1)

`brain/console/mind_views.py` read `mind.route_intents_durable.rows`. Every
writer of that row spells the member `intents`: `mind/route.py:add_durable`
mints them, `mind/intentions.py:reconcile_durable` expires and resolves
them. So all three tables on the route page rendered empty against a row
holding ten, silently — an empty table and a quiet day look the same.

The member is now one constant exported by the writer,
`mind.route.DURABLE_MEMBER`, used by both writers and by all three readers
(the console, the self block at `context/self_block.py`, the context view at
`context/views.py`). No module carries the literal.

**Why a contract test did not catch it.** `test_console_mind_views.py`
seeded `{"rows": [...]}` with `writer="test"` — hand-written to the READER's
spelling — and asserted the `open` and `resolved` tables against it. It
passed while the live page was blank. That is the fixture rule in CLAUDE.md
("a reader's fixture is BUILT BY CALLING THE WRITER") and the reason it
exists. The fixture now uses the writer's constant, and
`tests/contract/test_269_the_console_reads_the_writers_key.py` builds the
row by calling `add_durable` and moves rows off `open` through
`reconcile_durable`.

**Red first on the pre-fix reader:** 3 failed — `0 == 10` on the expired
table and `0 == 3` across all three — with the empty-store and 401 arms
green on both sides as controls.

## 2. Every list route says `returned` and `total` (step 4)

The ruling: `returned` is the page, `total` the population (`null` when the
route cannot know it, beside the cap that bounds the scan), and `n` survives
only where it already meant the population, as an alias of `total`. Where
`n` meant the page it is REMOVED rather than redefined, because a count
whose meaning changes is renamed (CLAUDE.md, the suite-count rule).

### 2.1 `n` had a THIRD meaning, and it was a live defect

The brief named two readings. There was a third, inside one function:
`domain_views.mind_domain` answered the POPULATION from its scan branch and
the PAGE from its row branch. `/api/mind/domains` asks each domain for ONE
item to keep the catalogue cheap, so **every row-served domain on the
console's domain map reported `n: 1` however many it held.**

Measured on the pre-fix tree:

    PRE-FIX catalogue n for 7 opinions: 1
    PRE-FIX full-page n for the same row: 7

The scan-served domains were right, which is why the map looked plausible.
Fixed and pinned.

### 2.2 Present-but-empty is not absent

A row carrying an empty container answers `total: 0`; a row carrying no
container answers `total: null`. 0 is a reading, and the two facts are
different. The arm named
`test_an_empty_domain_says_why_rather_than_showing_zero` asserted `n == 0`
for a domain with no row at all — the very "showing zero" its name is
against — and now asserts `total is None`.

### 2.3 The pin is derived from `CONTRACT_ROUTES`

`tests/contract/test_269_every_list_route_says_returned_and_total.py` sweeps
the contract's GET routes and discovers list routes by their own payload,
rather than checking a route list typed into the test. That is what found
the list routes the brief did not name: `/api/jobs`, `/api/mind/route`,
`/api/mind/inner_life`, the two prompt routes and the STT table. All now
answer the vocabulary.

Exclusions are a NAMED list with reasons, asserted to be routes that exist:
`/api/events` is SSE and a GET never returns (it hung the sweep for two
minutes before it was named), and four perception routes proxy the Pi. The
catalogue and the census route are exempt from the envelope arm and pinned
by arms of their own — the catalogue because its counts belong on its rows,
the census because **`/api/mind/curiosities` already spends the word
`total` on a dict** and pages nothing. That collision is pinned where a
reader will meet it rather than left to be tripped over.

### 2.4 What cannot know its population says so

`/api/turns`, `/api/runs`, `/api/ledger` and `/api/state/{table}` page a
LIMITed query and the store has no `COUNT`, so they answer `total: null`
with the reason on the envelope. `count` is kept and still means the page,
so no existing reader moves.

Suites at the pause: `tests/contract` 970 passed / 1 skipped, `tests/rules`
7199 passed / 23 skipped.

## 3. Not done

Steps 2 (the Reverie card reads the domain route), 3 (the curiosity page
pages or states its cap), 5 (the empty store rendered, 401 before any read —
partly covered by the arms above) and 6 (the before/after card table, row 11
moved). Row 11 of `personality.md` is NOT moved, because the brief moves it
with the landing and this is not one.

## 4. A process note

Three background suite runs were killed mid-flight during this work and one
reported exit 0 with an EMPTY output file. Every count in this file is from
a foreground run. A green read off a run that did not finish is the shape of
fault this project keeps naming; it is recorded here rather than left as a
habit.
