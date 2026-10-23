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
