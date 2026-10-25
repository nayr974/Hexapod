# 269: three cards show part of what is there, and one reads the wrong key

**COMPLETE.** Steps 1 and 4 landed first and their record (sections 1 and 2)
was published at `183bad4c` while the brief was paused at a clean commit
boundary on the planning session's queue change (277 and 279 ahead of it,
2026-10-24). Steps 2, 3, 5 and 6 are sections 3 onward and landed in this
push. Nothing was half-applied at either boundary.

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

## 3. The Reverie card was drawing none of its arms (step 2)

The card read `itemsList("/api/mind/curiosities/items", { limit: 50, filter:
it => it.bucket === "reverie" })`: one page of the whole `curiosity.` family,
newest first, filtered in the browser to this faculty's bucket.

Two things were wrong and only the second is obvious. The list showed
whichever reverie arms happened to fall in the first 50 rows of a ~170-row
family — so when the rest of the mind had been busier than reverie, which is
the ordinary case, it showed fewer, and the number it showed had nothing to
do with how many there are. And the count under it was the route's, so a
faculty holding 36 arms was captioned with the family's 186.

**Measured, not argued.** `test_what_the_pre_fix_card_would_have_drawn` is
262's card written in Python against a store seeded through
`residents.arm_curiosity` (the writer `loom.apply` calls at `loom.py:238`) —
36 reverie arms, then 150 newer `loom-` arms:

    PRE-FIX CARD: drew 0 reverie arms of 36, under a denominator of 186

Zero. Not "fewer than it should": the card rendered an empty table for a
faculty with 36 open arms, under the words "showing 0 of 186". The arm is
kept rather than deleted with the card it describes, so the defect stays
reproducible.

36 is not a number chosen to make the point. It is what this row of
`personality.md` records from the live read of 2026-10-24T01:53:59Z ("reverie
page 36 items"), and `ITEM_LIMIT` is 200, so the fixed card brings the whole
population back in one request.

The card now reads `/api/mind/domain/reverie`, whose spec carries
`scan: CURIOSITY_PREFIX + REVERIE.prefix`. Its `items` are the arms and its
`total` is their population. `itemsList`'s `filter` option had one caller and
is gone with it.

### 3.1 The comment that described the defect as a design

`itemsList` carried: *"`filter` picks one faculty out of the shared route:
Reverie and Curiosities read the SAME `/items` and differ only in which
bucket they draw, exactly as they already share the census route."* They do
not differ only in that. Sharing a CENSUS is free — it counts by prefix and
answers both questions at once — and sharing a PAGE is not, because a page is
ordered by something neither card chose. The sentence made the two look like
the same economy. It is quoted in the replacement comment so the reversal is
legible.

## 4. Every card's denominator is `total`, and a page says it is one (step 3)

### 4.1 Step 4 had broken four cards and nothing said so

Step 4 removed `n` from `mind_domain`'s ROW-served branch, where it had meant
the page. Two console readers were still reading it:

- `mindSection`'s glance — `glRows([["items", d.n], …])`
- `mindDomainPage`'s tiles — `tile("items", d.n)`

`glRows` draws an em dash for `undefined`, and `tile` draws `-`. So from the
moment step 4 landed, **preoccupation, intentions, opinions and belief read
"—" for their item count on both the Think page and their own domain pages**,
over rows that held items. The scan-served two (curiosity, reverie) were
unaffected, because `n` survives there as an alias of `total` — which is
exactly why it was not noticed: the two cards anyone was looking at were
right.

This is the same shape as the defect step 4 itself found (the catalogue
reporting `n: 1`), one layer up, and it is the cost of landing a vocabulary
change in two pushes. Recorded here rather than quietly fixed.

Both now read `total`, and both say **"of an unknown total"** where it is
`null` rather than printing the page in its place. `mindDomainPage` gained an
`on this page` tile beside `items`, because the two numbers differ exactly
when the page is showing part of what is there.

### 4.2 The curiosity page states its cap, because it cannot page

The brief gave step 3 a choice: page by `offset` through the items route, or
state the cap. `/api/mind/domain/{name}` takes no `offset` — only `limit`,
capped at `ITEM_LIMIT` — so `mindDomainPage` cannot walk the rest of a
truncated page, and giving it an offset would mean a second paging route for
items the Curiosities card already pages. It states the cap:

- `mind_domain` now answers `cap` on BOTH branches, by name and value:
  `ITEM_LIMIT` (200) when that is the effective bound, `limit` with the
  caller's own number when the caller asked for fewer.
- the page prints "newest N of M" and, when `truncated` is set, "stopped by
  `ITEM_LIMIT` = 200" with a link to the faculty's own card, which pages.

`curiosity` is the domain that reaches it: 353 rows scanned at the live read
of 2026-10-24T01:53Z against a 200-item page.

**The cap is named from the effective bound, not from `limit is None`.** The
first version tested `limit is None`, which is never true on the served path
— `api.py` passes `_int_param(..., ITEM_LIMIT, 1, ITEM_LIMIT)`, so the view
always receives a number — and it called the default page the caller's own.
Caught by the arm asserting the whole `cap` dict rather than its `capped`
flag.

## 5. The route step 4's sweep could not reach (step 5)

`test_269_every_list_route_says_returned_and_total.py` derives its subjects
from `CONTRACT_ROUTES` and discovers list routes by their payload, which
section 2.3 called the reason it found routes the brief had not named. It
missed one, and the miss was in the parameter table, not the discriminator.

`concrete()` resolves `{name}` from a `NAMES` map with a knob default.
`/api/series/{name}` was not in that map, so it was requested as
`/api/series/gate.floor`, answered **404**, and the fixture — which keeps
only 200s — dropped it. The ruling was published as pinned "over
`CONTRACT_ROUTES`" with one of the contract's list routes never asked.

What that route was publishing:

    "points": [...], "n": len(points)

`n` as the PAGE: the one reading the ruling removes rather than redefines.
And `seriesNote` in the console read `r.n` for its "N points" line, so the
reader escaped with the route.

Fixed in three places:

1. `/api/series/{name}` is in `NAMES` with a real series name, and the route
   answers `returned`, `total`, `total_unknown` and `cap`. `total` is the
   window's population when `truncated` is `None` and **`null` otherwise**,
   with the reason: a read stopped by `limit`, `bytes` or `scan` left rows in
   the window unserved and this route cannot say how many.
2. `test_every_contract_route_was_either_reached_or_named` fails on a route
   the sweep cannot bring to a 200 unless it is in a named `NOT_REACHED` list
   with a reason — and fails the other way too, on a name in that list that
   has started answering 200. The fixture's docstring had claimed since step 4
   that an unreachable route "is reported, never silently skipped"; nothing
   asserted it, and a pin with no verifier pins nothing.
3. `seriesNote` reads `returned`.

**Red first, on the pre-fix `series_views.py` with the new arms present:** 3
failed — the named series arm, and step 4's own
`test_every_list_route_answers_returned_and_total` and
`test_where_n_survives_it_is_an_alias_of_total_and_never_the_page`. The two
step-4 arms failing is the evidence that matters: it is the ruling itself
catching the route, which is what it would have done in step 4 had it been
able to reach it.

### 5.1 One owner for the cap shape

Step 4 spelled `{"name": …, "value": …, "scanned": …, "capped": …}` by hand
twice in `api.py` and built it from a private `_scan_cap` in `domain_views`,
and `series_views` published no cap at all. It is now public `scan_cap` with
one owner, imported by all four sites. A set two modules agree on has one
owner both import (CLAUDE.md), and the hole above is what the alternative
costs.

### 5.2 The 262 pin this supersedes, and the 262 prose that was still false

`test_262_THE_TWO_C6_CARDS_LIST_THE_ITEMS_AND_KEEP_THEIR_COUNTS` asserted
`count('itemsList("/api/mind/curiosities/items"') == 2` and the presence of
`it.bucket === "reverie"`. It went red on step 2 as designed. Amended in
both directions — one items-route call, no `it.bucket`, and the domain route
present — with the superseded text quoted in the arm. The 262 reversal the
arm exists for (both cards LIST) is untouched.

Two pieces of prose still said the opposite of their own payload, both from
262's reversal:

- `api.py`'s `/mind/domain/{name}` route docstring: *"**Lengths, stamps and
  labels. Never the words.**"* `domain_views.mind_domain`'s docstring was
  corrected for 262; the route's was not, and the route is where a reader
  meets it.
- `docs/contracts/console-api.md`: the route's table row read "**never the
  words**", and a block quote below it read *"These routes never carry the
  text, and that is the whole design."*

Both fixed, with the old text quoted so the reversal stays legible. The
contract also now carries step 4's vocabulary for the domain and series
routes, which step 4 landed in code without it.

**This is a worker edit to a planning-owned file** (`docs/contracts/`). It is
confined to the shapes this landing changed and the two sentences 262 had
already falsified; the prose judgements are the planning session's to revise.

### 5.3 The arms, and what was red before them

`tests/contract/test_269_the_reverie_card_reads_its_own_domain.py`, 8 arms.
Red on the pre-fix tree (`console/index.html`, `domain_views.py`,
`series_views.py`, `api.py` all at `ad46c881`): **4 failed, 4 passed** — the
four that passed are the measurement and the controls, which must pass on
both sides or they are not controls.

| arm | what it drives |
|---|---|
| `the_domain_route_answers_this_facultys_own_population` | control: 36 vs 186, the two populations differ |
| `what_the_pre_fix_card_would_have_drawn` | the measurement: 0 of 36 under 186 |
| `the_domain_route_discloses_the_bound_that_stopped_its_page` | `cap` on both branches, default and caller-capped |
| `the_empty_store_renders_and_says_nothing_rather_than_zero` | step 5: empty store, `total: 0` and `absent` |
| `the_route_the_card_reads_is_behind_the_token` | step 5: 401 before any read, bare and wrong-token |
| `the_reverie_card_reads_the_domain_route_and_filters_nothing` | step 2 on the page |
| `the_list_helper_takes_its_denominator_from_total` | `total`, "newest N of M", the cap, no `filter` |
| `the_domain_page_says_newest_n_of_m_and_names_its_cap` | step 3 on the page |

**The source arms strip comment lines before asserting.** Every change in
this bundle is explained by a `//:` block that quotes the line it replaced,
so an arm asserting `d.n` is gone fails on the comment saying it is gone.
The first version did exactly that; the subject is the code, so the comments
come out first.

## 6. What was not needed

The brief's step 5 names "the empty store rendered; 401 before any read".
Both are arms above, on the route step 2 moved to. The empty-store rendering
of the LIST is 262's `table()` placeholder `<tr>`, unchanged by this landing
and still pinned by 262's own arms.

## 7. Suites, and the personality row

`personality.md` section 11, audit row 11, is MOVED in this push: steps 2, 3
and 5 are appended to it with the 0-of-36 measurement, the four cards step 4
had left drawing a dash, the series hole and the two stale prose claims. Row
11 was explicitly NOT moved at the steps 1 and 4 boundary, because the brief
moves it with the landing and that was not one; this is.

Counts at the landing are in the receipt line at the head of this file's
commit, not transcribed here (a count is read in the call that quotes it).

## 7a. A pin that was red on one box and green on the other (step 7)

`test_every_contract_route_was_either_reached_or_named` — the arm section 5
added so a route the sweep cannot reach fails loudly — **failed on gx10-1 and
passed here, off the same commit.** gx10-1 measured it on a clean worktree
detached at `origin/main` `b326d2da`, `git status --porcelain` empty, exit 1
in 0.10 s, and it blocked 274's receipt.

`NOT_REACHED` names `/api/perception/faces.json` a 503. The route reads
`default_faces_path()`, `$XDG_RUNTIME_DIR/hexapod/faces.json`, and **the live
perception unit rewrites that file every tick** — 293 bytes, mode 0600, PID
57567 up 12.4 h on gx10-1. So the route answers 200 where perception runs and
503 where it does not, and the anti-dumping-ground half of the arm fired
correctly about an entry that was never stale.

**Nothing was wrong except the fixture, and the file already knew it.** The
`app` fixture has pinned `api.frame_path` inside `tmp_path` since 2026-10-02,
when `PERCEPTION_FRAME_SNAPSHOT=1` made `frame.jpg` exist on gx10-1 and broke
a different contract test the same way. Its comment ends: *"A contract test
must not depend on which producers a box happens to run."* `faces_path` is
the second of this api's two producer-written paths and had no such line. A
rule applied to one of two identical paths is a rule that fires again on the
other.

So the fix is one line beside the one that was already there, and
`NOT_REACHED` is untouched — the entry is correct on every box once the
fixture stops reading the box.

**My own first attempt was worse and is recorded as the wrong cut.** I began
splitting `NOT_REACHED` into a fixture table and a box table, the latter
carrying a predicate read in the same call. It would have worked, and it
describes the box-dependence instead of removing it: the route would still
answer 200 on gx10-1 and still be exempted there. Planning ruled the fixture
parameter (brief step 7, "do not edit `NOT_REACHED` to make one box green")
before I finished, and that ruling is better than what I was building.

**Red first, with gx10-1's condition reproduced on a box where perception
never runs.** With the new fixture line removed and a fresh feed planted at
`default_faces_path()`:

    PRE-FIX, feed absent  (this box as it is):  1 failed, 11 passed
    PRE-FIX, feed planted (gx10-1's condition): 2 failed, 10 passed
        FAILED ...::test_every_contract_route_was_either_reached_or_named
    POST-FIX, feed STILL planted:               12 passed

The middle line is gx10-1's red, reproduced here by the one fact that
differs between the boxes. The last is the proof that matters: the fix makes
the planted file irrelevant rather than making the arm tolerant of it. The
planted file and the `/run/user/1000/hexapod` directory my `mkdir -p`
created were both removed afterwards, by name, with their mtimes read in
the same call as the removal.

`test_the_faces_feed_the_sweep_reads_is_the_FIXTURES_and_never_the_BOXS`
pins it: the path is inside `tmp_path`, is not `default_faces_path()`, is
unwritten, and is the path the route actually reads — asserted by planting a
feed there and seeing the 503 become a 200. Its first version wrote
`ts: 0` and failed, because the route refuses a feed older than
`faces_stale_s` (1.5 s); the arm caught its own driver rather than the code,
which is the only reason that 200 means anything.

## 8. A process note, and a correction to it

Three background suite runs were killed mid-flight during the steps 1 and 4
work and one reported exit 0 with an EMPTY output file. Every count in this
file is from a foreground run.

**AND THIS HALF ADDED A DIFFERENT FAULT, WHICH WAS FIRST WRITTEN DOWN HERE AS
THE SAME ONE.** A backgrounded `pytest tests/contract tests/rules` left a
zero-byte output file, and this section said it had "finished and left" one —
the earlier fault's shape, so that is what it was read as. It had not
finished. It was still running, and it was still running 400 seconds later
when `gates269` was armed over it:

    census before lint: foreign=2 matched=2 own-cgroup=0 ps-lines=493
    VOID: census found 2 other pytest trees before lint
      pid=242419 etimes=401  uv run pytest
      pid=242424 etimes=401  .../pytest tests/contract

`four_gates.sh` exited **97** — a census VOID, which is not a red and not a
green — and the first receipt certified nothing. The run then completed
normally: 8,205 passed / 24 skipped in 426 s.

**The re-arm then VOIDed too, at 93, and its verdict block lied about which
tree it had run.** `gates269b` was given the same flat archive directory,
`~/bench-archive/269`, which by then held `gates269`'s artefacts;
`four_gates.sh:741` refuses rather than overwrite a non-empty output
directory ("results 251 section 13.9(a) is how gates251c's FULL test.log was
lost") and tells the operator to pass a per-run subdirectory. It was my
argument that was wrong, not the refusal — 279 passed
`~/bench-archive/279/gates279b/` and this did not.

**The finding underneath is the instrument's, and it is worth keeping.**
Because the refusal happens before any gate writes, `receipt.txt` was never
replaced, and `window_receipt.sh` printed the LEFTOVER receipt under
`######## VERDICT` — `HEAD 311f167d`, `TREE 725d2148`, and the previous
run's census block with its two pids — while line 15 of the same log read
`tree 4856f332 HEAD df72062f`, the tree actually under test. A reader who
trusts the verdict block reads a receipt for a tree this run never touched.
That is the exact discriminator CLAUDE.md names for an unchanged red ("which
tree ran: the tree id printed beside the verdict"), and on a 93 the tree id
printed beside the verdict is the wrong one.

**gx10-1 read the source and the fault is wider than this file first said.**
It is not one grep. **Line numbers below are in
`tools/window_receipt.sh` blob `7812c77c`** (origin/main after 274 step 0a),
re-resolved 2026-10-25 — see the correction at the end of this section.
`:735` takes `^TREE`, `^HEAD`, `^GATE`,
`sum-of-exits`, `dirty-lines`, `^VOID` and the census lines out of `$R`, and
`:744` reads `RMODE` out of the same `$R` and compares it against THIS run's
`$MODE` — with nothing anywhere asserting that `$R` was written by this run.
So on a 93 the block can print **"mode agrees: this wrapper and the receipt
header both say LIGHT" about two different runs**, or manufacture a
disagreement between them.

That line is the one that can least afford it. `:737-743` argues for it at
length precisely as a WITNESS — "not a restatement of `$MODE`… The header
line is downstream of THEIR decision, so it is a witness; printing `$MODE`
twice would not be" — and it stops being downstream of anything the moment
the file belongs to another run. A witness to a decision nobody made in this
window is worse than printing `$MODE` twice, because it reads as
corroboration.

Not fixed here. Planning has ruled the whole VERDICT block must assert the
receipt's own `^TREE` against this run's tree before quoting a line of it
(recorded `e61777b5`, into 274 step 6), which sits beside gx10-1's 274 step
0a in the same file.

**CORRECTION, 2026-10-25, to this section's own citations.** As first
published at `447b2c89` they read `:609`, `:611-616` and `:617`, and at
origin/main `:609` is a comment about `docker` conflating two states —
they do not resolve. The cause is mine and is worth more than the fix: I
read the file, wrote the line numbers, then **rebased onto 274 step 0a,
which edits that very file**, and pushed without re-resolving them. A
rebase moves every line number in every file it touches, and a citation
written before one is a citation to a tree that no longer exists — the
`file:line` rule's "not read this hour is a guess", with the hour spent
inside my own rebase. The numbers above are re-resolved against the blob
and now travel WITH it, which is the repo's cross-box rule applied to a
same-box citation for the same reason. gx10-1 relayed the pre-fix numbering
and caught it on its own re-check; both of us published it, and only the
blob-hash form would have failed loudly instead of quietly.

Two things are worth keeping from that. **An empty output file does not mean
a lost measurement; it also means a run that has not got there yet**, and the
two are told apart by looking for the process, not by looking at the file —
which is the same "absence cannot tell removed from never there" rule this
repo keeps re-learning, here applied to a result instead of a file. And **the
census caught it exactly as designed**: a receipt whose tree another pytest
runs against is void, the void named both pids with their cgroups and
`etimes`, and nothing false was published. The re-arm is on a clear census
(`tools/box_census.sh`, exit 0, read in the same call as this sentence).
