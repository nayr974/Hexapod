# 262: the console shows Ryan the lists, not only the counts

Box: **gx10-2** (console and brain console API). Brief:
`docs/tasks/262-the-console-shows-ryan-the-lists.md`. Serves
`docs/architecture/personality.md` **11** (the console's per-faculty views),
**4.2** (research) and **4.1** (mulling); the planning session moves rows 11
and 4.2. Publish is gx10-1's at its next gated restart.

Ryan, 2026-10-23: *"why can't I see the curiosities in the UI?
http://gx10-1.local:18792/console/#/think/curiosities"* and *"in fact all of
these sub tabs don't show the actual lists"*.

**The authorization is his own, given directly in this session**, after the
permission classifier here refused the first attempt as a security weakening
and the work stopped: *"the console may list my curiosities and the other
items. This is a personal hobby project for myself and only I have access to
the console"*. The ruling had reached this box through the planning session's
brief and a CLAUDE.md amendment, and a peer cannot clear a denied prompt —
§5 is the account of that, because the stop cost a round trip and the next
agent should know why it was the right one.

Nothing here read the live brain store and no turn went to the robot's live
session.

---

## 1. Step 1: the census, and it is two sites rather than a sweep

The brief asks which cards show items and which show only counts. Read across
every card in `console/index.html`, the answer is tighter than the brief
assumes — **the count-only shape has two sources, not a card-by-card drift:**

| source | cards it feeds | before | after |
|---|---|---|---|
| `GET /api/mind/curiosities` | **Curiosities**, **Reverie** | tiles + a bucket table; **no key at all** | the same, plus the list |
| `domain_views._text_shape` | **every domain item page** — Intentions, Opinions, Preoccupation, Belief, and each domain opened from **Domains** | `label`, `age`, **`length`** | `label`, **the text**, `age`, `length` |
| `stateRow` | Becoming, Episodes, People, Preoccupation row, Rhythm row, Mute, Body pose | the row as stored | **unchanged** |
| its own shape | Domains (lists domains), Rhythm (a 2×24 grid), Soul, What it was told | already their data | **unchanged** |

**`_text_shape` is one function with two call sites, console-only**, and it is
what "all of these sub tabs" points at. The page it feeds said so itself:

> This route serves counts, ages and labels. **It does not serve the words**,
> and a console that could show them would be a console that had them.

It had them. That sentence is now replaced and the replacement says what is
kept and why.

## 2. Step 2: the items route

`GET /api/mind/curiosities/items`, behind the console bearer token like every
other route, **token checked before the store is touched**.

Each item carries `key`, `slug`, `text`, `chars`, `words`, `bucket`, `writer`,
`age_s`, `row_age_s`, and `fields`.

**`age_s` and `row_age_s` are two different questions** and so are two fields:
the payload's own `ts` (when the writer said this happened) against the state
row's `updated_at` column (its last write, which the store stamps and no
writer can backdate).

**Ordered newest-first by the row's column, and an UNDATED ROW SORTS LAST.**
An unknown age is not a fresh one; sorting it first would park a row nobody
can date at the head of his list for ever. The sort is over the whole prefix
scan and then sliced, because `store.query` orders by KEY and a key's alphabet
has nothing to do with time — a `LIMIT` pushed into SQL would return the
alphabetically-first 50 and call them the newest.

`limit` (default 50, max 500) and `offset` are **refused out of range, never
clamped**. **422 and not the brief's 400**: `_int_param` is the one spelling
this API already refuses bounded integers with and its docstring argues the
case; a second status for a sibling route would be a second convention. An
offset past the end is an empty page and not an error, which is what a "more"
control walking off a list that shrank under it produces.

### 2.1 THE FIELD IS `question`, NOT `text`, AND ONLY CALLING THE WRITER FOUND IT

The brief says to read the row's fields from the writer. Doing so caught the
one defect that would have shipped as an empty column:

**`residents.arm_curiosity` writes the sentence under `question`**
(`residents.py:474`). `preoccupation`'s concerns, `belief`'s conjectures and
`opinions` use `text`. `_text_shape` read **only `text`** — which cost nothing
for as long as the answer was thrown away for its length, and would have shown
him a blank "what it says" column for **every armed curiosity** on the day the
text started being returned.

**A field that is only ever read for its LENGTH can be the wrong field for
years without anybody seeing it.** `len("")` is 0 and 0 is a plausible length.
The arm that holds it is
`test_THE_ROUTE_RETURNS_THE_QUESTION_THE_WRITER_STORED`, and the fixture calls
`arm_curiosity` rather than hand-building a payload — a fixture that spelled
the payload itself would have asserted this file's idea of the schema and
reproduced the bug.

### 2.2 Unknown keys are dumped, not whitelisted

The five promoted labels (`label`, `kind`, `topic`, `state`, `status`) stay at
the top level so the existing page keeps reading them there. Everything else
lands in `fields` as `{name: type}`.

A whitelist drops the field that answers the question (CLAUDE.md, task 112
C.1): a reader cannot tell *"this item has no trigger"* from *"`trigger` is
not on the list"*. The type and not the value, because the question `fields`
answers is "what else is on this item" and a second uncontrolled surface
should not grow here by accident. Pinned against `arm_curiosity`'s real
schema — `trigger: dict`, `salience: float`, `origin: str`, `times: int`.

## 3. Step 3: the page

Both count cards keep their tiles and bucket table — those answer what a list
of 170 rows does not (how many of each kind, how stale), and they are what a
results file quotes — and gain the list beneath.

`itemsList` owns its own fetch rather than riding the card's `load`, because a
card's `body` renders one response and paging through it would re-run a
5,000-row prefix scan on every "more". Reverie reads the same route filtered
to its own bucket, exactly as it already shares the census.

**Rendered against the empty store**: `table` draws a placeholder `<tr>` for
an empty list, so a faculty he has never used says so in the shape of the
thing it would have been.

## 4. Steps 4 and 5: what is pinned

Twelve arms in `tests/contract/test_console_curiosity_items.py`: the writer-
seeded route, the empty store, newest-first, the undated row sorting last, the
`more` boundary, the field dump, the 401 before any read, the five bad
limit/offset refusals, and that the route writes no row and logs no item.

**The 401 arm makes the view explode if it is reached** rather than only
checking the status — a test that checked the status alone would pass against
a route that read the store and *then* refused, which is the thing being ruled
out.

### 4.2 The suite count, reconciled both ways

**10,134 → 10,160, and the +26 is measured per file rather than counted by
hand** — the lesson of the 10,079 figure this box once published against a
receipt whose own log said 10,106.

Collected over the six touched files: **407 at `origin/main` → 433 here**.
The whole-tree total moved by the same 26, and nothing landed on origin
between gates260 and this base that touches `tests/` (checked:
`git diff --stat a937bb79..bcdb8538 -- tests/` is empty).

My own hand-count said 25 and was wrong. The twenty-sixth is
`test_every_route_exists_and_requires_the_token[GET-/api/mind/curiosities/items]`
— **an existing parametrised arm that gained a case the moment the route was
added to `CONTRACT_ROUTES`**, so the new route got a token-required test
without one being written for it. Worth knowing it is there: the bespoke 401
arm in the new file is not the only thing covering that door.

Two of the twenty-eight added IDs are the renames in §4.1, which is why the
net is 26 and not 28.

**Step 5 is no longer a privacy test** (decision 107) and is kept as ordinary
logging discipline: a route that logged every item would put the whole store
into `brain.log` every time he opens the page.

### 4.1 Four existing arms asserted the opposite and were reversed

Not deleted — reversed in place, with the old assertion quoted in each
docstring, because an arm that silently changes sides leaves no record that
the rule moved:

* `test_a_mind_domain_carries_lengths_and_never_the_words` → `test_262_A_MIND_DOMAIN_CARRIES_THE_WORDS_AND_THEIR_LENGTHS`
* `test_the_two_c6_cards_carry_no_key_and_say_so` → `test_262_THE_TWO_C6_CARDS_LIST_THE_ITEMS_AND_KEEP_THEIR_COUNTS`
* the preoccupation and belief arms, which asserted `SECRET not in repr(body)`
* the constant `SECRET = "the thing he actually said and must never appear"` → `HIS_WORDS`

**One assertion of that family SURVIVES unchanged and should**:
`test_the_catalogue_counts_without_items` still asserts the text is absent
from `mind_domains`. The catalogue lists domains and their counts and carries
no items at all; the text is one route down, where he opens a domain.

**A trap worth naming:** the reversal's own pin greps the card source for the
retired phrases, and my first two attempts failed it — because I had quoted
those phrases in the comments explaining the reversal. The comments now
describe the old sentence instead of repeating it, and say why.

## 5. The stop, and why it was right

The first attempt at `_text_shape` was refused here by the permission
classifier as a security weakening. The authorization at that moment was the
planning session's brief plus a CLAUDE.md amendment on origin, both quoting
Ryan — and both written by a peer. **A peer cannot clear a denied prompt**,
so the work stopped and the question went to him.

While it was stopped, the authorization arriving through that same channel
*grew*: decision 107 withdrew every privacy rule in CLAUDE.md — logs, ledger
rows, `brain.log` transcript greps, the reason `--enable-log-requests` was
dropped. That is a much larger door than the one that had been asked about,
arriving by the route that had just been declared insufficient, so it did not
unblock it either.

His own answer, when it came, was **narrower than 107 and exactly the scope of
this brief**: the console may list his items. That is what was built. The
record defaults in this file are counts and lengths with a line quoted where a
finding needs it, which is what both his message and 107 ask for.

## 6. What this does not do

* **It does not touch what leaves the console.** Results, logs and messages
  still default to counts and lengths; `chars` and `words` stay on every item
  for exactly that reason.
* **It adds no route for the `stateRow` cards**, which already show their row
  as stored.
* **It does not change the catalogue** (§4.1).
* **No live verification.** The behaviour reaches him at gx10-1's next gated
  restart; the fixtures here are synthetic and are not anything he said.

## 7. THE LIVE DRIVE (measured on gx10-1, 2026-10-23)

This box has no `hexapod.db` and must never have one, so every fixture here
was built by calling `residents.arm_curiosity` — correct by the rule, and the
reason the `question`/`text` fault in 2.1 was found at all. But calling
TODAY'S writer cannot build YESTERDAY'S rows. gx10-1 drove the route against
the live store after the publish; raw output at their
`/home/ryan/bench-archive/251/drive262-items.txt`.

| reading | value |
|---|---|
| HTTP | 200 |
| rows whose `text` resolved non-empty | **351 of 351** |
| `n` / `returned` / `more` | 351 / 351 / false |
| `scan` | cap 5000, scanned 351, capped false |
| `absent` | `{}` |
| `row_age_s` | non-decreasing down the page; youngest 11 s, oldest 4,020,723 s |

The store spans ~46 days. The `text`-then-`question` reader resolved every
row in it, and the ordering held on real data rather than on a fixture.

They took the token as one name out of the running child's
`/proc/<pid>/environ`, kept it in a local, sent it as an `Authorization`
header through urllib, and never printed it or put it in an argv.

### 7.1 The discriminator I proposed was VACUOUS, and gx10-1 said so

I asked them to set the union of `fields` keys against `{text, question}` and
treat a third name as a live shape my fixtures never built. **That test cannot
fail.** `fields` is built by

```python
if isinstance(k, str) and k not in out and k not in ("ts", "question")
```

so `question` is excluded by name and `text` by `k not in out` — the union can
never contain either, and all 28 keys it returned are "third names" by
construction. I proposed a comparison whose answer was fixed by the code I
had written, which is the "expectation computed by the code under test"
fault with the computation one function away.

The discriminator that does exist is the one they used: **rows whose `text`
came back empty, which is 0 of 351.** The `fields` union is a census and is
recorded above as one.

### 7.2 `resolved_at` is `str` on 40 rows and `float` on 1

The live find, and it is the shape family this task exists for. The one float
row is `curiosity.whose-first-calf-is-k47-and-how-many-so-c9163781`, bucket
`plain`, writer `mind.inner_life`, 91 chars, row age 184,987 s — and it is the
only row of 351 carrying `resolved_source`. So one writer path stamps an epoch
float and records a source, and has produced exactly one row in 46 days.

It does not break this route: `fields` reports it by name and type, which is
what dumping unknown keys instead of whitelisting them is for. It would break
any consumer doing date arithmetic on `resolved_at` expecting a string. Not
chased here — it is a writer question, not a console one.

Also censused: `topic` is `NoneType` on 117 and `str` on 95; `run_id` and
`session_id` are `NoneType` on 42 and `str` on 16.

### 7.3 WHAT THE LIVE DRIVE DOES NOT VERIFY

**`absent` came back empty, so this store has no undated rows and the
"undated sorts last" path is UNEXERCISED LIVE.** The `-math.inf` fixture is
still the only evidence for it. Recorded as unverified rather than carried
along by the 351-of-351 result beside it, because a green over a path that
could not have run is the gap this file keeps naming.

gx10-1 also recorded a fault of their own on the way: they first read `absent`
and `order` per ITEM and got 0 of 351, which reads as a finding. Both are
response-level (`domain_views.py:755-757`). Looking for a field in the wrong
place returns a clean zero.

## 8. THE REVERSAL MISSED THE ONE CLAIM THAT GOES OVER THE WIRE

Found here while checking 7's citations, and it is a defect in this task as
landed at `2e5fe1e0`.

`mind_domain` calls `_text_shape` at both of its item sites, so since this
task its `items[]` CARRY THE TEXT. On every one of those same responses it
also serves:

```python
    #: Said on every response, so nobody has to infer it from the shape.
    "privacy": "lengths, stamps and labels only; this route never carries "
               "the text, which is his",
```

`domain_views.py:265`. **A published field stating the opposite of what the
payload beside it contains**, and the comment above it says the quiet part:
it is there so nobody has to infer it from the shape. A reader who trusts it
is told the route behaves the way it did before this task.

Two more of the same miss, neither served: `mind_domain`'s docstring at `:206`
still reads "One mind domain: how many, how old, how long. Never what they
say.", and `tests/contract/test_console_domains.py:3` still opens "The privacy
rule governs the mind routes absolutely" in the file whose four arms this task
reversed.

**Checked, and these are the only three.** The other three published `privacy`
strings remain TRUE and are left alone: `:280` `mind_domains` ("counts and
ages only") is the catalogue and takes no items from the `mind_domain` call it
makes; `:505` `mind_rhythm` is a 2×24 grid with no `_text_shape`; `:876`
`mind_curiosities` is the census route, whose sibling — not itself — is the new
items route.

Section 1's table named `_text_shape`'s two call sites and said Domains feeds
through it. The route's own self-description was not in that table, and
reversing a module docstring and two page notes while leaving the response
saying the old thing is the narrower version of the fault this whole task is
about: the console told Ryan what it would not show him, and one line of it
still does.

Not fixed in this push — it is a code change and wants a receipt, and the
queue is the planning session's. Reported for a brief.

## 9. THE AMENDMENT: THE WIRE CLAIM, AND THE FOUR FIELDS BEHIND IT

Section 8 reported one false string. Fixing it turned up the defect it was
standing on, and the two are entangled: **the `privacy` claim was accidentally
TRUE on gx10-1 today**, because the only live domain row rendered with an
empty sentence. A route that carries no text cannot be caught lying about
carrying text. gx10-1 drove all six `/api/mind/domain/<name>` routes and
measured it: five answer `n=0`, `preoccupation` answers `n=1`, and that one
item had `text` present-and-empty, `chars` 0, with its sentence sitting in
`fields` under `concern`.

**Five of six were blind controls, and a blind control is ABSENT, not zero.**
gx10-1 said so rather than reporting "0 routes carried text while claiming
not to" as a refutation, which is the only reason section 8 survived contact
with the measurement.

## 10. THE CENSUS: EVERY DOMAIN'S SENTENCE FIELD, READ AT ITS WRITER

| domain | container | sentence field | read at |
|---|---|---|---|
| preoccupation | `concerns` list | **`concern`** | `preoccupation.py:480`, SCHEMA `:143`/`:145`, `:438` |
| opinions | `opinions` dict by slug | **`summary`** | `becoming.py:1463` |
| intentions | `intentions` list | **`do`** | `intentions.py:186`, `truncate(do, DO_CHARS)` |
| belief | `conjectures` dict by cell | **`verdict`**, falling back to the KEY | `belief.py:225`, `:262` |
| curiosity | one row each — the items route | `question` | `residents.py:474` |
| reverie | one row each — the items route | `question` | same |

`_text_shape` read `("text", "question")`. **Not one of the four domain
fields is in that list**, so the "what it says" column 262 added was empty on
EVERY domain item page — not only preoccupation. The curiosities items route
is the one place the headline worked, which is exactly why the live drive in
section 7 read clean at 351 of 351: it measured the half that was right.

Verified independently at the writers by gx10-1 before either of us built on
it.

### 10.1 The docstring I wrote was false in all three of its clauses

`_text_shape`'s own docstring said the `question` finding was the exception:
"`residents.arm_curiosity` writes the sentence under `question`
(`residents.py:474`), while `preoccupation`'s concerns, `belief`'s
conjectures and `opinions` use `text`." None of those three use `text`. 262
found one instance, generalised from it without reading the other three
writers, and wrote the generalisation down as fact — in the prose that sets
the next reader's belief, which is why gx10-1 rated it above the privacy
line. They were right to.

### 10.2 What was built

* **Each field is declared beside the writer that fills it** and imported
  here: `preoccupation.SENTENCE_FIELD`, `becoming.OPINION_SENTENCE_FIELD`,
  `intentions.SENTENCE_FIELD`, `belief.SENTENCE_FIELD`. Reader and writer
  share the key as one constant (CLAUDE.md), so a rename at the writer is a
  `NameError` in the console rather than a silently empty column.
* **`MIND_DOMAINS` carries `says` per domain and `mind_domain` reads
  `spec["says"]` with NO default.** A new entry without one is a `KeyError`
  at the first request — a default that could be wrong is what this was.
* **Belief calls the mind's own accessor.** `belief.cell_sentence(cell, key)`
  is new, `graduations()` now calls it too, and the console calls it through
  `MIND_DOMAINS["belief"]["sentence"]`. The `or` lives in one place. The
  first cut of this fix reimplemented the fallback inline and left the import
  unused; ruff's F401 is what caught it, and the repair was to USE the import
  rather than drop it.
* **Dict-keyed domains carry `item_key`.** Task 112's "the keys are ids and
  stay out" was a privacy reading, withdrawn by decision 107, and a belief
  cell's key names its bucket and event — which is what the row IS.
* **Every item says `says_field`**, the name the sentence came out of. The
  defect was invisible for as long as the response did not say where it had
  looked: an empty column reads the same whether the item has no sentence or
  the reader looked in the wrong place. For belief it reads
  `<the writer's own accessor>` rather than `verdict` or `<the item's key>`,
  because naming a branch this module did not take would be inference.

### 10.3 Pre-fix, measured, with the editable-install trap avoided

Nine arms in `tests/contract/test_console_domain_sentences.py`, each reaching
its state THROUGH THE WRITER. Run against a worktree at `8fbbc7a5` with
`PYTHONPATH` set and `domain_views.__file__` and `belief.__file__` ASSERTED
inside it — the trap results 260's section 4 records, where the venv's
editable install answered for the fixed tree and four arms passed vacuously.

**9 failed pre-fix, 9 pass post-fix.** The three domain arms fail with the
defect itself rather than with an error:

```
E   AssertionError: assert '' == 'whether the ...ed hearing it'
E   AssertionError: assert '' == 'the small la...ne after dark'
E   AssertionError: assert '' == 'ask him how ...nt turned out'
E   AttributeError: module 'mind.belief' has no attribute 'cell_sentence'
E   AssertionError: the graduated cell still shows its key
E   AssertionError: preoccupation declares no sentence field
```

That empty string is what the console showed Ryan.

### 10.4 The old fixtures were the reason it survived 262

Two arms in `test_console_domains.py` went red on the fix and both were
WRONG, not broken: they hand-built `{"text": HIS_WORDS}` payloads for
preoccupation and belief — a reader's fixture agreeing with the reader, over
field names no writer uses. They now seed `concern` and `verdict`. The file's
header, which still opened "The privacy rule governs the mind routes
absolutely", is re-tensed, and `"cell-a" not in repr(body)` is reversed to
assert the key IS carried.

That is the whole mechanism of this defect: 262 added a text column, and
every test that could have noticed it was empty was seeded from the same
wrong list of names the code was reading.

### 10.5 AND THE ORDERING ARM WAS PASSING ON A TIE

Found by running the contract suite rather than the file: 262's
`test_NEWEST_FIRST_AND_AN_UNDATED_ROW_SORTS_LAST` failed the first time it
ran under load, returning `['loom-new', 'undated', 'loom-old']`.

**There is no undated row and there never could be.** `state.updated_at` is
`NOT NULL` in `schema.sql:192` and `Store.set` writes it from `utcnow()` on
every write, discarding any `updated_at` a caller puts in the payload
(`store.py:261-264`). The arm seeded a payload with no `ts` — a column, not a
payload field — so the row was dated like every other, and the assertion
turned on which of two writes won a clock tie.

So the published `order` string promised a row the store cannot produce. The
`-math.inf` branch is real but guards a stamp that cannot be PARSED, which is
a rarer and different claim; the string now says that, and three arms replace
the one: deterministic ordering, the unreadable stamp driven through a
double (the only honest way to reach it, said in the double's own docstring),
and a pin on the `order` sentence itself.

gx10-1 wrote in section 7.3 that "undated sorts last" was unexercised live
and the fixture was its only evidence. The fixture was not evidence either.

## 11. THE INSTRUMENT THAT RAN, WAS RIGHT EVERY TIME, AND WAS NEVER READ

**Put first because it is the most expensive thing in this file.** Brief 263
was written to ask why reverie's page is empty. The answer was already in
`domain_views.py`, written by task 112 C.6, in a `needs` string that names
the shape (`mind.reverie` carries `last_nightly`, not an items list) and the
fix (`curiosity.reverie-%` is one row each, reachable through the items
route). That sentence has never reached a response.

Both the specific line and the generic "carries no `items` list or dict" key
`absent` by the container's name; the generic one runs later and wins. The
only two domains that declare a `needs` — `curiosity` and `reverie` — both
spell their container `items`. So the collision was guaranteed for exactly
the two domains the feature was built for, and 112 C.6's stated purpose —
"a domain that needs a capability this route does not have says so, instead
of reporting an empty list as a measurement" — was never once achieved.

Measured on both domains, seeded with the shape gx10-1 read off the live
store (`mind.reverie`, 130 bytes, one key `last_nightly`):

```
absent[reverie.items]   = state mind.reverie carries no `items` list or dict
absent[curiosity.items] = state mind.curiosity carries no `items` list or dict
```

The repo paid twice for one answer: once to write it, once to brief 263 to
re-derive it. Between the two was a dictionary key.

**A FOURTH VARIETY FOR THE EMPTY-INSTRUMENT FAMILY** (gx10-1's, and it is
theirs to name): not blind, not absent, not vacuous — **overwritten by a
less specific sibling**. The instrument existed, ran, and was correct every
time. Nobody ever saw its output. A dead query and a clobbered one read the
same from downstream, and only the clobbered one has already done the work.

### 11.1 The mirror, which `setdefault` alone would have hidden

The first fix here was `setdefault` with the specific line first. gx10-1
read the pair and found the other half: the specific line **hardcoded**
`.items` while the generic **derived** `spec["items"]`.

So the collision — and therefore the fix — depends on a coincidence. A
needs-declaring domain with any other container name would stop colliding:
the specific entry would name a container that does not exist, an orphan
nobody can join, and the generic branch would not fire because its condition
is about a different absence. `setdefault` makes today's two domains right
and leaves that case writing a key with no referent.

Both keys now come from one expression. The arm for it REGISTERS a
needs-declaring domain whose container is `arms`, because the population is
the thing under test and no such domain exists yet — the case where "both
the diff and the tests look correct because the subject is absent", which
this file has now hit twice in one night (the other was the ordering arm,
10.5).

### 11.2 And the correction is what made it look settled

`domain_views.py:72-77` carries a correction: an earlier comment claimed
`mind.reverie` has no writer, and task 112 C.6 corrected it by following
`reverie.py:84-87` to `loom.py:287`, which writes the row every nightly.
Somebody established that the writer EXISTS. Nobody then asked what it
WRITES — and the answer was two fields away in the same dict, in the `needs`
string that could not reach a reader.

A correction that closes the question it answers and leaves the adjacent one
unasked, with the correction itself as the reason nobody looked again.

### 11.3 What this does NOT fix, and whose it is

Reverie's page stays empty after this span and that is correct. Its verdict
has three parts, and only the third is mine:

1. the faculty fires and writes 130 bytes carrying only `last_nightly`;
2. the route reads `items`, which nothing writes — brief 263's "wrong
   container" case, which this box wrongly advised gx10-1 to rule out;
3. the route's own diagnosis of (2) was clobbered.

My span is the sentence field INSIDE an item, and reverie has no items to
put a sentence in. What changes is that its `absent` finally names the scan.

**The advice that was wrong, recorded because it nearly cost a branch.** This
box told gx10-1 that the "wrong container" verdict could be dropped for all
four empty domains. The census behind that advice covered the four domains
that WRITE sentences — preoccupation, opinions, intentions, belief — and the
four that are EMPTY are belief, opinions, intentions and **reverie**. Three
overlap. Reverie was never looked at, and it is the one case the advice was
wrong about: a census whose population is one short of its subject, offered
as grounds for narrowing someone else's.

### 11.4 Two more domains had no sentence at all, and fixing that wrote a false one

gx10-1, driving the real `mind_domain` against live rows: `belief` and
`opinions` returned `n: 0` with **`absent: {}`** — not a wrong explanation,
no explanation. An empty dict became `[]` at the dict conversion, `[]` IS a
list, so the list branch took it, appended nothing, and the explaining
`elif body:` was never reached.

So the console read IDENTICALLY BLANK for two domains whose causes are
opposite: belief has never fired in 46 days (knob unset), opinions fires
every night and produces nothing (44 of 44 nights `active: 0`). Results 263.

**This span had already fixed it by accident and then broken it a second
way.** Carrying the dict keys for belief's fallback replaced
`if isinstance(raw, list)` with `if pairs:`, so an empty container now falls
through and the branch is reached. Measured here:

```
belief     n=0  absent={'belief.conjectures': 'state mind.belief carries no `conjectures` list or dict'}
opinions   n=0  absent={'opinions.opinions': 'state mind.opinions carries no `opinions` list or dict'}
```

That sentence is FALSE: the row carries `conjectures`, and it is empty. A
fix reached by side effect, publishing a claim nobody chose — the fifth
instance of this family tonight and the only one this span introduced.

Present-but-empty and missing are now different sentences. The console still
cannot tell "never fired" from "fires and writes nothing" — that needs the
faculty's own rows, which is 263's work and not this route's — but it no
longer reports an empty container as a missing one.

**The general lesson, and it is about my own change:** making an unreachable
branch reachable is a behaviour change to the branch, and the branch had
never been read for whether it was TRUE. It had been correct for its whole
life by never running.

## 12. THE SCAN THE `needs` LINE HAD NAMED FOR A YEAR

Section 11 established that the route's own diagnosis of reverie was
written, correct, and unreadable. This section performs it. Planning ruled
BOTH domains after I asked: the brief named reverie, and `curiosity`'s
domain page has the identical defect and the identical fix — "the brief's
reverie named the instance, the family is the fix."

Neither row carries an items list. `mind.curiosity` holds
`{top_question, top_salience, ts, resolved_refractory}`; `mind.reverie`
holds `last_nightly`. Both pages were blank for their whole lives while the
rows they wanted sat one key prefix away.

`curiosity_items` now takes a `prefix`, the domain spec carries `scan`, and
`mind_domain` serves from the scan when it is set. The SLUG and BUCKET still
strip `CURIOSITY_PREFIX` rather than the narrower prefix, so a reverie arm
keeps the slug `reverie-<hex>` it carries everywhere else; only the query
narrows. `scan.prefix` is published, because two callers now scan different
families and a count whose population is not stated is the figure this file
keeps being burnt by.

**Both `needs` strings are GONE rather than left beside a `scan` that
satisfies them.** A route saying "not served yet" while serving is the
published-claim fault this amendment has now fixed five times.

### 12.1 The pointer named the route that cannot answer, and 262 is what made it wrong

gx10-1, by FOLLOWING the sentence instead of reading it: both `needs`
strings ended ``​`GET /api/mind/curiosities` is that scan``. That is the
CENSUS — `api.py:1158`, "the curiosity prefix census: counts, never a key".
The route that returns the rows is `/api/mind/curiosities/items`, added by
262 itself.

**The strings were RIGHT when task 112 C.6 wrote them.** The items route did
not exist; the census was the best pointer there was. 262 built the route
that answers and left the sentence aimed at the one that cannot, so a reader
following it landed on counts and still could not see the arms — which is
the complaint Ryan opened 262 with. Fixed before the strings were removed
entirely, and pinned: any surviving `needs` must name a route
`CONTRACT_ROUTES` carries.

Second time in one night that a sentence was made false by a later change
rather than written wrong, and both changes were ours.

### 12.2 Two more console literals no writer owned

* `CURIOSITY_SAYS` spelled `"question"` itself. gx10-1 read `7b3b11bb` and
  found that the fix which gave four domains writer-owned constants had left
  its own instance out — `mind/residents.py` exported nothing. It exports
  `SENTENCE_FIELD` now and the console imports it. Census short of its
  subject, third time tonight.
* The reverie scan prefix. `reverie.py:76` sets `prefix="reverie-"` and
  `loom.py:237` builds every arm_id from it, so the keys are
  `curiosity.reverie-<hex>`. Spelling `"curiosity.reverie-"` in the console
  would have been the same fault an hour after removing it, so the spec
  imports `REVERIE.prefix`.

Also corrected in the record: the constants are WRITER-OWNED, one per
module, not a list in `mind/common.py` as section 10.2 first described the
plan.

### 12.3 Two old arms were testing shapes the store never had

`test_262_A_MIND_DOMAIN_CARRIES_THE_WORDS_AND_THEIR_LENGTHS` seeded
`mind.curiosity` with an `items` LIST. That row has never carried one — the
spec's own `needs` line said so at the time the arm was written. So the arm
passed for its whole life over a payload no writer produces, which is the
same fault as 10.4's `{"text": ...}` fixtures one level up: not the wrong
FIELD this time but the wrong CONTAINER, and the route's own documentation
contradicted it in the same file.

`test_a_domain_needing_a_capability_says_so_rather_than_showing_zero` pinned
that both domains said "not served yet". The capability arrived, so the arm
now asserts the opposite and keeps its real subject: an empty `items` list
must never read as a measurement of nothing. It reads as the scan's own
count with its prefix beside it, which is a measurement of something.

### 12.4 Pre-fix

Four arms red against a worktree at `7b3b11bb` with `domain_views.__file__`
and `residents.__file__` asserted inside it. Arms I and J pass there, as
they should: their fix landed in `7b3b11bb` an hour earlier, and counting
them among the reds would be claiming a reproduction this span did not have.
