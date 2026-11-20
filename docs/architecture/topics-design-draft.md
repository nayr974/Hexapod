# Topics: one page per subject the robot knows about (DRAFT)

Draft of 2026-11-17T21:56Z, last revised 2026-11-17T22:20Z, for Ryan's request: "What about
grouping topics? ... It can remember facts, but it can't tag or catalogue or aggregate
them in the future." Design only; nothing here is built. Section 1 was read from the
code; an inference is marked as one. His four rulings are in section 6.

A WORD FIRST. "Topic" is already taken in the code: `mind/topics.py` (brief 369) calls a
curiosity that has been worked on a topic, the interest entry's name field is `topic`,
and `cooling.topic_key` is a third use. The code's word for "what a text is about" is
SUBJECT (`mind/subject.py`). So the thing Ryan asked for is here a **topic page** (in
code: a page, module `mind/pages.py`, state `mind.page.<id>`).

## 1. What exists today

| Thing | Where it lives | Filed under | How it comes back | Read in |
|---|---|---|---|---|
| A fact | `state` row + one `ledger` row (source `memory`) | `fact.<who>.<kind>.<slug>`; `who` is whoever the model named | `recall_memory` kind `fact` (word match on the fact's text, `about` = the `who` prefix); automatic recall through the ledger row | `brain/tools/memory.py` `fact_key`, `_recall_facts` |
| A moment | `ledger` row only, `event: mark_moment` | nothing: no key, no subject | `recall_memory` kind `moment` (substring over the newest 500 `memory` rows); automatic recall | `memory.py` `_recall_moments` |
| A person record | one `state` row `mind.people` (`people{name: {summary, facts[], notes[]...}}`), archive in `mind.people_archive` | the person's slug | the prelude's "People I know", the briefing; the nightly curator writes a 24-word summary | `mind/people.py` `new_record`, `nightly`, `adopt_tool_facts`, `forget` |
| A goal | one `state` row `mind.goals` (`goals[]`, `archived[]` keeps 100) | `id` from its title; optional `subject`, `interest`, `cites`/`from`, `asked_by` | the focus goal's line in "On my mind"; agenda items | `mind/goals.py` `mint`, `goal_subject`, `pick_focus` |
| A goal's steps and findings | on the goal: `log` (4), `heard` (8), `findings` (newest 4, `FINDINGS_KEEP`), `steps_done`; a `becoming` ledger row per lookup | `mind.goals.finding:<goal id>#<n>` | one agenda item per untold finding (`finding_note`); then it scrolls off the goal | `goals.py` `record_lookup`, `finding_key` |
| A curiosity question | `state` row | `curiosity.<slug of the question>`; optional `about`, `topic` | "On my mind"; the agenda; **never** by `recall_memory` (deliberate, `memory.py` line 1334) | `mind/curiosity.py` `add`, `resolve`; `mind/residents.py` |
| A worked curiosity ("topic") | four extra fields on the same curiosity row: `work`, `rederived`, `joined`, `merged_into` | the curiosity key | raised once worked twice (`topics.agenda_items`) | `mind/topics.py` |
| An interest | one `state` row `mind.interests`: up to 16 active `{topic, charge, last, evidence[12]}` plus faded ones, never deleted | the entry's `topic` text | the Self line "Interests: a, b, c"; a risen interest can start a goal (`goals.risen_interest`) | `mind/interests.py` `touch`, `feed`, `merge_duplicates` |
| An intention, task, timer | one `state` row `mind.intentions` | its own id; trigger and act, no subject | "On my mind"; fires through the agenda | `mind/intentions.py` |
| A day digest | `state` `mind.daily_digest` / `mind.becoming`; carries `subjects` (short noun phrases for the day) | the date | feeds the nightly faculties | `mind/digest.py` |
| The autobiography | `state` `mind.episodic` (days, threads, week chapters), archive beside it | date, week, thread key (model-named slug) | `recall_memory` kinds `day`, `week` only on request | `mind/episodic.py` `recall`, `apply_curation` |

**Automatic recall** (`brain/context/recall.py` `recall`): one vector leg (top 3 over
`embeddings`), two word legs (this session's turns; ledger rows from four sources),
0.4 s, a 160-token block in the tail. It ranks single rows and knows no subjects.

**Where "same subject" is decided today.** `mind/subject.py` `match` is the one
matcher (brief 504): the same words; two shared content words; one shared word
distinctive in this store; a merged name; initials ("MTG"). `turn_on` is its mode for
a long text against a short subject. Pure, no model, reading a small `Lexicon` built
from the goals and interests rows.

**What already groups things, and why none of it is the catalogue:**

- **Interests** are the closest: one entry per subject, merged by the one matcher
  with the loser kept as an alias, faded in place and revived on touch. But an entry
  holds only a strength and twelve row ids: no content, nothing to read back, and
  facts, moments, questions and his turns never reach it.
- **People records** are a real page per person with a working "forget", but only for
  someone the camera has identified by face (`people.enrolled`). Allison has none, and
  `fact.allison.*` rows are adopted only once a record exists.
- **`subject.match`** answers "one subject or two" when asked. It stores nothing.
- **Threads and eras** group days of the robot's own account, not facts or findings;
  eras are off by default (`eras.py`: `eras_enabled` False).
- **A goal's `subject`, `interest`, `asked_by`** tie a goal to one interest and to
  sibling goals. Nothing follows the tie the other way.

## 2. The gap

**Allison.** The robot asked "Who's Allison?" and he said "She's my partner." It now
holds the turn, a curiosity row, a goal with its own short log, and a fact only if the
model called `remember_fact`, under whichever name it picked. Tomorrow:

- "What do you know about Allison?" `recall_memory(about="allison")` reads only
  `fact.allison.*`: a fact filed under Ryan, the answered question, the goal and what
  it found are invisible to it.
- The goal's next step is written from the goal's own log alone, so it can ask again
  what is already held elsewhere.
- A month on the goal is archived, its findings have scrolled off and the interest
  has faded. Nothing says "Allison: this is what I know."

**His workday.** The evidence is scattered by kind: what he says about work, what the
camera sees (the seen-activity fold, rhythm), his calendar, overheard calls, the goal's
findings, the robot's own notes. Each night's goal step starts from the goal's
four-line log. There is no growing account ("stand-up most mornings; calls after
lunch; he builds X") and no list of what is still unknown, so the goal cannot tell a
new observation from a repeat or aim its next step at a gap.

## 3. The design

### 3.1 What a topic page is

**A topic page is an interest entry given a body.** Not a new ledger. The interest row
is already the store's one list of named subjects, with the one matcher's merge,
aliases, fade-and-revive and never-delete. A second list of subjects beside it would
mean a second merge, a second set of names and a second answer to "one subject or
two", which briefs 498, 499, 504 and 519 exist to prevent.

So every interest entry (active or faded) gets a stable `id` and a page, a separate
`state` row `mind.page.<id>`. The interest row stays the index and keeps the strength
(`charge`). The page holds the content. What changes for interests:

- An entry may be created by a row being filed, not only by the five charge sources. A
  fact he tells it about a subject with no entry mints one at the existing weak
  increment (the `theme` increment, 0.15, which fades in about a week unless it
  returns). `interests.minted_refusal` still applies: never a task or a goal's title.
- An entry gains `kind`: `person` or `subject`. A person page's `id` is the person's
  slug, the slug `mind.people` and `fact.<who>` use, so the three join by key.
- A person page may exist for someone the robot has only heard about (ruling 1):
  from what he tells it and what it sees, never from overheard speech.
- Ryan himself gets no page. His name is not a content word in the matcher, and a page
  about him would swallow everything. His life is its subjects.

### 3.2 How a row comes to belong to a page

Filing is the system's own work (ruling 3): nobody files, unfiles, merges or splits
by voice or by hand. Three routes, strongest first. A row may sit on several pages.
**No raw row is touched**: belonging is an appended ledger row `{event: "page.filed", page, ref, kind,
via, words, standing}` under source `becoming` (the source goals and interests already
use; a new `ledger.source` value is a table rebuild). The ledger series is the truth;
the page row is a view rebuilt from it.

1. **By key (certain).** `fact.<who>.*` goes to the person page `<who>`; a goal goes
   to the page of its `subject` or `interest`; a finding goes where its goal goes; a
   curiosity with `about` or `topic: person:<name>` goes there; a people record joins
   the page of the same slug.
2. **By the writer, when it writes.** The memory tools' handlers call `pages.file` on
   the worker thread they already use, right after their own write, so a fact is on
   its page the same minute. No new tool arguments at first (tool text is in the
   sealed prefix); `note_curiosity` already has `topic`.
3. **By the one matcher (a candidate).** For rows with words and no key to that page:
   his turns of the day (`source IN ('voice','web')`), marked moments, the day's
   episode beats, the robot's own notes, and facts filed under another name (a
   `fact.ryan.*` row that names Allison). `subject.turn_on(text, page name and
   aliases, lexicon)`; the match words go on the filing row. A matched row is a
   **candidate**: listed on the page, but it counts toward what the page says is known
   only after the nightly card writer has kept it (3.3). This is the guard against
   one-word subjects ("work" also matches "work out the answer").

Each filed row carries a **standing**, computed in code from its origin, never by a
model:

| Standing | Meaning | From |
|---|---|---|
| `told` | he said it to the robot | a turn with source voice or web; a fact with provenance `stated` |
| `found` | looked up, with its source | a goal finding or curiosity detail with a URL |
| `seen` | the camera | perception-sourced rows, the seen-activity fold |
| `heard` | the microphone overheard it | overheard rows; never shown as his words, never mints a page, never a "known" line on its own |
| `thought` | the robot's own inner life | loom, reverie, inner-life notes; listed apart, never "known" (the reflective firewall) |

A line about a person from a single source is shown "not confirmed" until a second
independent row agrees (a second turn on another day, or told plus seen).

When: at write time for routes 1 and 2; nightly for route 3 and a catch-up of the rest
(leg `pages`, ORDER 45, between `interests` 44 and `goals` 46).

### 3.3 The card

Each night, for each page that gained a row that day (and each page due a revision,
3.9), one model call writes the card, in the shape of `people.curate`
(`becoming.call_json`, a schema, about 500 tokens out). It is shown the page's rows by
kind with their refs and standings, and returns:

- `summary`: up to about 40 words, first person;
- `known`: up to about eight lines, **each citing the refs it rests on**; a line that
  cites no row it was shown is refused and counted (`goals.cited`'s rule);
- `missing`: up to three plain lines of what is not known yet;
- `unsure`: rows that disagree, as one line citing both (3.9);
- `not_about`: refs that are not about this subject, each with a reason and, where
  the writer can say, the subject it does belong to (unfiled with a `page.unfiled`
  row carrying the reason, never offered to this page again; 3.5);
- `names`: other words this subject goes by (aliases, 3.5);
- `links`: each proposed link kept with a reason, or refused (3.4).

Code then stamps each known line with its standing and "not confirmed" from the refs,
and adds what needs no model: `open` (open questions and goal steps on the page, by
ref), `doing` (live goals), counts by kind, `last_touched`.

Between nights, a withdrawn or replaced fact strikes the lines that cite it at once,
in code, as `people.withdraw_fact` does today.

**Levels of detail: one ladder, built at night, pulled by need.** A page is kept at
five named levels. All are made at the nightly rebuild; none is composed on a turn.

| Level | Holds | Size | Kept | Read by |
|---|---|---|---|---|
| `gist` | one line: what this is ("Allison: his partner") | about 15 tokens | page row; in memory from the prelude; in the index (3.7) | every turn, in the prefix |
| `short` | the summary, up to four known lines, one missing line | at most about 120 tokens | page row; in memory from the prelude | a turn on the subject, in the tail |
| `card` | everything in the schema above with standings, unsure, open, doing, links | about 300 to 400 tokens | page row | `recall_memory(about=)`, goal and inner-life prompts |
| `history` | the dated digests, the `earlier` lines, the change lists (3.9) | up to about 3,000 tokens | page row and `page.revised` rows | `depth: "history"` |
| `rows` | the member rows themselves, by kind, each with its source and standing | under the existing 6,000 / 2,500 token budgets; `kind` and `since` narrow it | the rows and the `page.filed` series | `depth: "rows"` |

**A shallower level never contradicts a deeper one, because each is derived from the
one below and cites it.** Rows are the ground. A digest line cites rows. A card line
cites rows or digest lines. The `short` form is cut from the card BY CODE, the card's
own lines verbatim, never rewritten. The gist and the summary are written by the card
call and must name the known lines they rest on (`gist_from`, `summary_from`); one
that names none is refused. When code strikes a known line, a gist or summary resting
on it is marked stale and the gist falls back to the first surviving known line until
the next rewrite. So any line of the gist can be followed down to card lines, digests
and rows, and the console shows that path.

### 3.4 How pages relate

No tree: a tree forces one parent, and Allison, his work and Magic all overlap.

**A person page and its people record** are one thing joined by the slug. The record
keeps what is about meeting someone (familiarity, warmth, when seen, the face); the
page reads the record's facts rather than copying them and adds the questions, goals,
findings and moments. When Allison is first identified by face, the record is created
by the existing gate and the page already there gains it.

**Links** between pages come from two sources:

1. **Shared rows.** Two pages that hold the same filed row are linked, and the reason
   is the row. Certain, no model.
2. **Nearness of meaning (vectors).** Each rebuilt card gets one embedding of its
   summary and known lines in the existing `embeddings` table (384 floats, bge-small,
   cosine), through `recall.write_embeddings_for(store, "state", <the page row's id>,
   text)` after the page row exists: store contract rule 6 as written. The nightly
   pass runs in a `mind` child that does not import `brain`, so the embed is a small
   brain-side job after the pass, for each page whose card is newer than its vector.
   The table is append-only, so the page row records its current vector's id. A pair
   of pages at or above the recall leg's own floor (0.35), not already linked or
   refused, becomes a **proposed** link (`page.link_proposed`).

A proposal is nothing until the nightly writer rules on it. At the page's next write
it is shown the other page's summary and either **keeps** the link, with the reason in
one short clause cited to rows where it can ("his partner; they are planning the
trip"), or **refuses** it. A refused pair is recorded and vectors never offer it
again (a shared row may still link the two). A proposal adds to the page's want to be
revised (3.9), so it is ruled on within a night or two.

**Vectors only ever propose a link.** They never file a row to a page and never merge
two pages: a filing or a merge must be able to say on what words it joined.

**FOUND IN THE CODE, and part of the same landing.** The turn's own vector leg
(`recall._vector_leg`) takes its nearest three with no filter, and
`_scope_to_session` then drops, with a WARNING, any hit not from `turns` or `ledger`.
Page vectors would take some of those three places and be thrown away. The landing
either makes that leg ask only for `turns` and `ledger` rows or, if the store cannot
filter a vector search, keeps the vector on the page row and compares in plain code
(tens to hundreds of pages need no index). Test either way: automatic recall returns
the same hits with and without page vectors present.

**Ageing, the card, the cost.** A kept link has a strength: set when kept, raised
when a row is filed to both pages or the writer keeps it again, halving over thirty
days. No count; a faded link stays as quiet and returns on the next shared row. The
card shows up to three, strongest first, as "name: reason". One embed per rebuilt
card (about 3 ms in process, `recall.py`'s figure) and one nearest read, off the turn.

### 3.5 Merge, split, going quiet, coming back, forgetting

- **Merge** is the interest merge that exists (`interests.merge_duplicates`): the
  weaker entry fades with `merged_into`. Its page row gets the same pointer; readers
  follow it (as `topics.follow` and `entities.merged_into` do); the next rebuild reads
  both pages' filings. Nothing is rewritten.
- **Aliases**: the nightly `names` and merged names feed the matcher's existing alias
  rule (`Lexicon.names`), so "the stand-up" can file to "his work". One speller.
- **Unfiling and splitting** are the nightly writer's, through `not_about`. A row it
  rules out is unfiled with its reason. Where it names the subject the row belongs
  to, the row is filed there as a candidate, and if no such page exists one is minted
  under the usual refusal rule, so a page holding two subjects comes apart over a
  night or two. The two pages are then recorded as `apart`, and the merge does not
  join an `apart` pair again. That is the one way a wrong merge is undone.
- **What corrects a wrong filing, with no hand:** a candidate never counts as known
  until kept; `not_about` at the next write of the page; revision (3.9) for a page
  nobody touched; and a withdrawn row leaves every page at once. **What remains:** a
  wrong row that came in by key (a fact told about the wrong person) stands until it
  is withdrawn, and a wrong candidate sits listed, uncounted, until the page is next
  written. The review page (3.8) shows both, and why each row is there.
- **Going quiet** is the interest fade: the entry is `faded`, the page is kept whole,
  it stops steering goals and curiosity and leaves the Self line. It is still handed
  to a turn that is on it, and that touch revives it. No timer, no count.
- **Forgetting a person** is `people.forget`, extended to cover a page with no record:
  the name goes on the existing `forgotten` list, the page row becomes a tombstone,
  filing to it is refused, its card is never rendered. Forgetting one fact is
  `forget_fact` as today; the page drops it at once.

### 3.6 Steering goals and curiosity

The page changes what the existing passes are shown. It adds no new actor, and the
inner voice gains no new effect.

- **A goal's step is written with the page in view.** `goals.prepare_step`,
  `prepare_propose` and `prepare_next_from_finding` carry the card of the goal's
  subject. A step that asks what a known line already answers is refused and counted
  (`subject.same_question` against the known lines; `goals.same_ask` is the precedent).
- **The nightly goals pass** lists interests as sources a goal may cite. Each line
  gains the page's summary and missing lines, so a new goal aims at a gap.
- **A missing or unsure line becomes a question** through
  `curiosity.add(origin="page")`, armed by the gap's own key; a page question is kept
  out of the near-duplicate check, because the "About <name>:" frame makes every gap of
  one page look like the first (545). No count archives a page's question (568): all stay armed and the gate prices the eight with the most want each tick. Lookups come first (6.1's rule); what only he knows may be
  asked of him (ruling 2), under brief 500's pressure. An answer is filed to the page
  and becomes a known line at the next rebuild, so the missing line goes.
- **The inner life mulling on a subject** (`InnerLife.mull(topic=)`) is shown the
  card. Its outputs stay what they are; its notes file as `thought`.
- **Speech is unchanged**: the agenda and the one decider.

So the Allison goal's next step reads "known: his partner (he told me, not yet
confirmed). Missing: what she does; when she is around" and looks or asks for one of
those, once. The workday goal's step reads a week of filed observations and asks about
the part nobody has told it, instead of noting "he is at his desk" again.

### 3.7 Recall

- **On the turn.** The existing recall leg is not changed. The tail gains at most one
  section, "## What I know about <name>", when his turn is on a page: the prelude
  (built off the turn) hands the assembler each page's name, aliases, `short` form
  and gist, and the turn runs `subject.turn_on` over that in-memory list, the seam
  `render_on_my_mind_on_turn` uses (`assembly.py` near line 1524). On the critical
  path: no store read, no model call, no embed; at most about 120 tokens of tail
  (about 20 ms at `memory.py`'s prefill figure, 10,000 tokens in about 1.7 s).
- **The budget rule.** The tail is 500 tokens (`TAIL_BUDGET_TOKENS`) and `fit_tail`
  cuts from the front when over, the room first. So the page section is sized BEFORE
  `fit_tail`, into the room left: measured is `count_tokens` of every slot already in
  the tail against the budget. Into what is left go, each only if it fits whole and
  in this order: the summary, the known lines one at a time, the missing line, then
  related lines. They yield in reverse. Nothing already in the tail is cut for any of
  it; with no room, nothing is added. Tested: for fixture tails at each fill level,
  every other slot's fitted text is byte-equal with pages on and off; a long turn of
  his gets no page section.
- **Related information, when there is room.** After the page's own lines the section
  may carry one line each from its two strongest kept links: "Related, their plans:
  <that page's gist>" (already in memory, so no read, call or embed on the turn). A
  linked page whose subject the robot has lately been raising (brief 500's pressure,
  read when the prelude is built) is skipped, so this cannot feed a fixation. Tested:
  related lines appear only when their whole size fits, never without the page's own
  lines, never in place of a recall line. **They ship one landing after links**: a
  wrong link on the review page costs nothing, a wrong link in a reply steers it
  (decision 189's sleeves came from background lines in the prompt).
- **The index, so the robot knows what it could ask for.** One PREFIX section, "##
  What I keep pages on", beside "People I know": each active page's name and gist,
  ordered by page id (a stable key, never a strength: brief 412's rule), then one
  line counting the quiet ones, under a ceiling of about 300 tokens. It is built only
  when the prelude is built anyway (boot, the 04:00 boundary, after the nightly pass)
  and is NOT re-sealed during the day, so it moves the seal once a day at a moment the
  prefix is rebuilt regardless. A page born at noon is missing until morning and still
  reaches a turn on it through the tail. (In the tail, fifty names with gists would
  not fit and would be re-prefilled every turn.)
- **Asking for more: `depth` on `recall_memory(about=)`.** When `about` names a page
  the answer is the card, then "Related:" as a named list (name, reason, gist). One
  new argument `depth`, an enum `card` (default), `history`, `rows`, checked at the
  tool boundary: an unknown value, or `depth` without `about`, is a refusal the model
  can read (the tool's `_enum` path). With `since` it answers "what changed about
  Allison". It is a read (`recall_memory` is registered `read_only=True`), so it works
  on a reply, in a goal step and in an inner-life pass, where brief 512 refuses
  writes. Prefix cost: the argument's schema and one clause in `about`'s description,
  once, at a restart.
- **Why deeper levels are pulled, not pushed.** One escalation inside a reply is a
  tool round: a second request that waits for its first token again, with the answer
  as extra prefill (a card about 60 ms; `rows` at 6,000 tokens about a second). So a
  turn is PUSHED only the gist (prefix) and the `short` form (tail). Between turns
  nobody waits: goal steps and inner-life passes are handed the card and pull deeper.
- **Tests for the ladder.** `short` is byte-for-byte lines of the card; a gist or
  summary citing no known line is refused; striking a known line marks the gist stale
  and the fallback is a surviving line; a gist resolves through card and digest to
  row refs; each `depth` returns its level inside its budget; a bad `depth` and
  `depth` without `about` are refusals; a read-only turn may call every depth and a
  write is still refused; the index is ordered by id, holds its ceiling, and the
  prefix is byte-equal across a day in which pages changed; the turn path makes no
  model call and no store read for pages.

### 3.8 The console: a read-only review page

For debugging, and nothing on it changes anything (ruling 4): no control files,
unfiles, merges, splits, renames or rules on a link. It shows:

- **The list**: every page with its kind, strength, state (active, quiet, merged
  into, forgotten), rows by kind, last rewrite, want against bar.
- **One page, at every level**: gist, short, card, history, rows, with each line's
  path down to the rows it rests on, its standing, and "not confirmed" or "as of".
- **Why each row is there**: by key, by the writer, or by the matcher with the words
  matched; candidate or kept; and every `page.unfiled` with its reason.
- **Links** kept and refused, with reasons and strengths; pages held `apart`.
- **Versions** and their change lists.
- **The last nightly run, per page**: calls made, lines refused for citing nothing,
  rows unfiled, deferrals, and pages the leg did not reach.

It reads the page rows and the `page.*` ledger series through the console's existing
read routes; a test asserts the view registers no write route.

### 3.9 Revising over time

**What 3.3 covers and does not.** A card is rewritten on a night its page gained a
row. That keeps a busy page current. It does not cover a page with more rows than one
call can be shown, a page nobody touched, rows that disagree, a line not seen since
October, or reading back how a card changed. This section is the rest.

**(a) More rows than one call can hold: digests in layers.** The writer's input has a
bound (about 3,000 tokens of rows). Past it, the oldest span is distilled once into a
dated digest on the page (`digests[{from, to, lines[{text, refs}]}]`): one call shown
that span's rows, every line citing its rows, uncited lines refused. From then on the
writer is shown the digests, the rows newer than the last digest, and the rows its
current known lines cite. When the digests pass the bound, the oldest are distilled
into one of a longer span the same way. **No row is dropped at any layer.** A digest
whose cited row is later withdrawn is marked stale in code and rewritten at the next
revision.

**(b) Pages nobody touched: pressure, not a calendar.** Each page has a want to be
revised and a bar to clear. The want grows steadily with the time since its last
rewrite, faster for a stronger page (its interest strength, open questions, live
goals), and jumps on an event: a cited row withdrawn or replaced, a `valid_until`
passing, a proposed link, a goal on it closing, a linked page rewritten. A rewrite
raises the bar, the raise halving over a week for an active page and eight weeks for a
quiet one. Each night the pages whose want clears their bar are revised, strongest
first, inside the leg's deadline; the rest wait and keep growing. No count per night
and no weekly job: the nightly pool already gives a deadline and a retry.

**(c) What a revision does.**

- **Retires** a known line whose rows were all withdrawn or superseded, and unfiles
  candidates that are not about the subject (`not_about`, 3.5).
- **Surfaces a contradiction, never chooses.** Rows that disagree become one `unsure`
  line citing both; it counts as missing, so it can become one question for him.
- **Leaves single-source lines "not confirmed".** Only a second independent row
  confirms.
- **Lowers what has not been seen again.** A line carries its newest row's date. Past
  the half-life its kind of fact already has (`people.FACT_HALFLIFE_D`: a passing
  state 21 days, a preference 180, a life fact ten years) it reads "as of <date>"; at
  twice that it moves from `known` to `earlier`: kept, read on request, out of the
  `short` form. Seen again, it comes back. Nothing is deleted.
- **Keeps the previous version.** A rewrite that changes a card appends a
  `page.revised` ledger row holding the card as it was, whole, and a change list
  computed in code. A rewrite that changes no line writes no version.

**(d) Where it sits in the night, and the cost.** Two legs, so no model call stands in
front of goals. `pages`, ORDER 45, no model: filing, standings, the code-only strikes,
each page's want; goals (46) reads last night's card plus the rows filed since.
`page_cards`, ORDER 62 (after `self_intentions` 60, before the nightly note at 70),
depending on `pages`, `people` and `episodic`: card writes, digests, link rulings and
revisions, one call each, under its own deadline; pages it does not reach keep their
want and go first the next night. If no model answered it is stamped deferred and
offered its date again for up to three days (7.3's rule); filing and versions are
idempotent, so a retry repeats nothing. Cost per night, an estimate and not a
measurement: one call per page touched that day (a handful), plus the untouched pages
that cleared their bar (usually none to three), plus a digest call on a night a page
crosses the bound; at about 25 tokens a second (`turn-latency-invariants.md`'s
baseline) a 500-token call is about 20 s, so ten pages is three to four minutes.

**The "warm cache" of 7.2.** personality.md 7.2 describes a cache between turns that
distils relevant memories into first-person lines, injected with decay. I could not
find it in the code. This design is separate and replaces half of it: the `short`
form IS first-person lines distilled off the turn for a turn on the subject. It does
not pick memories whatever their subject, nor stop a line resurfacing. Recommendation:
do not build the warm cache as written; reword 7.2 once landing 4 is live.

## 4. Storage

No new table, no migration, no new ledger source.

| What | Where | Shape |
|---|---|---|
| The index | `state` `mind.interests` (exists) | each entry gains `id`, `kind`, `person`, `names[]` |
| A page | `state` `mind.page.<id>` (new key prefix; the mind writes `state.mind.*` in process, no ACL change) | `{id, name, kind, gist, gist_from, short, summary, summary_from, known[{text, refs[], standing, confirmed, as_of}], missing[], unsure[], earlier[], open[], doing[], links[{to, why, refs, strength}], digests[], counts{}, rev, want, bar, vector_id, merged_into, forgotten}` |
| Membership | `ledger`, source `becoming`, events `page.filed`, `page.unfiled` (with its reason), `page.apart` (append only) | `{page, ref, kind, via: key or writer or matched, words[], standing}`; read by the existing `(source, event, id)` index |
| Links | `ledger`, source `becoming`: `page.link_proposed`, `page.link_kept` (reason, refs), `page.link_refused` | append only; kept ones also on both page rows |
| A page's vector | `embeddings`, `source_table: "state"`, `source_id`: the page row's id | append only; older vectors ignored |
| Versions | `ledger`, source `becoming`, `page.revised`: the previous card whole and the change list | append only |
| A ref | the row's own existing name | a `state` key (`fact...`, `curiosity...`), `t<turns.id>`, `l<ledger.id>` for a moment, `mind.goals.finding:<id>#<n>`, a goal id, `day:<date>` |

Existing rows get a page by a one-time catch-up run of the same nightly leg over the
keyed rows (facts, curiosities, goals and their findings, people records, interest
evidence). Nothing is rewritten or deleted; a re-run files nothing twice (a ref already
on the page is `seen`, as `interests.touch` does). His past turns are not swept.

## 5. Build order

The review page (3.8) is not a landing of its own. He wants it for debugging and the
first thing to debug is filing, so its first form ships with landing 1 and each later
landing adds the view of what it built; a landing is not done until the page shows
it. Every landing's tests include: the view registers no write route.

1. **Pages by key, read back on request.** `mind/pages.py`; `id` and `kind` on
   interest entries; leg `pages` at ORDER 45 files by key and writes the `page.filed`
   rows and a page row with members and counts; `recall_memory(about=)` answers with
   the `rows` level, each member rendered by its own existing line (`fact_line`,
   `residents.note_for_key`, `goals.finding_note`). Review page: the list, and each
   page's rows with why each is there. Useful alone: "what do you know about Allison"
   returns her facts, the questions about her, the goal and what it found. Tests: each
   kind files to the right page; a second run files nothing; a retracted fact is not
   listed; a merged entry's page is followed; a forgotten person is refused; a person
   only heard about gets a page; every raw row is byte-equal before and after.
2. **Filing as rows are written, and by the matcher**, with standings. Review page:
   candidates and the words matched. Tests: a fact is on its page before the tool
   returns; a `fact.ryan.*` row naming Allison is a candidate on her page; "work out
   the answer" is a candidate on "his work" and not counted as known; an overheard
   row is `heard`, mints no page and makes no known line; an inner-life note is
   `thought`.
3. **The card, its levels and its versions.** Leg `page_cards` at ORDER 62; `gist`,
   `short` and `card`; `depth` (`card`, `rows`); `not_about` with its reason, the
   re-filing it names, `apart`. Review page: every level with each line's path,
   unfilings with reasons, versions, the nightly run per page. Tests: the ladder's
   (3.7); a known line citing no shown ref is refused and counted; a single-source
   person line renders "not confirmed" and a second independent row confirms it;
   `not_about` unfiles with a reason and the row is not offered to that page again; a
   row ruled to belong elsewhere becomes a candidate there, minting a page when none
   exists; an `apart` pair is not merged; a withdrawn fact strikes its line without a
   model call; a changed card's previous version is on the ledger and `since=` reads
   it back; a deferred leg's retry files nothing twice.
4. **The index and the card on a turn.** Tests: the index's and the budget rule's
   (3.7); the sealed prefix is byte-equal with and without a page section in the
   tail; a turn on Allison carries her `short` form and a turn on the weather carries
   none; an inner-life pass on a subject is shown the card.
5. **Steering.** Tests: a step that asks a known thing is refused and counted; a
   missing line arms one question and a second night re-arms it; a lookup is tried
   before a question to him; an answer filed to the page removes the missing line.
6. **Revision of untouched pages**, with `depth: "history"`. Review page: want
   against bar, unsure and earlier lines. Tests: a page is revised when its want
   clears its bar and not before; two disagreeing rows yield one unsure line citing
   both; a line past its kind's half-life reads "as of", past twice it is in
   `earlier`, and a new row brings it back; a revision alone confirms nothing; a wrong
   candidate on an untouched page is unfiled at its revision.
7. **Digests.** Tests: every digest line cites rows; the ledger's row count is
   unchanged by a digest; a withdrawn row marks its digest stale.
8. **Links**, with the recall vector-leg fix. Review page: links kept and refused,
   with reasons. Tests: automatic recall's hits are identical with and without page
   vectors in the table; a vector never files a row or merges a page; a refused pair
   is not proposed again; a link's strength halves and a shared row raises it.
9. **Related lines on a turn**, after 8 has been read on the review page for a
   while. Tests in 3.7.
10. **People join and aliases from `names`.** A face enrolment joins an existing
    page; `people.forget` covers a page with no record.

## 6. Decisions (none open)

Ryan ruled on all four questions on 2026-11-17. His words, and what each fixes:

1. **A page on someone only heard about.** "Yes. Agree, never overheard." From what
   he tells the robot and what it sees; overheard speech never mints a page and never
   makes a known line; "forget" clears it (3.1, 3.2, 3.5).
2. **Asking him to fill a gap.** "Sure, it can ask me for more information." Lookups
   first, through the existing question route and its pressure (3.6).
3. **Who files.** "Filing is not my or the console task. It should be autonomous to
   the nightly job or whatever system drives this system." No filing, unfiling,
   merging or splitting by voice or by hand anywhere (3.2, 3.5).
4. **The export.** "No, no export. But I would be interested in a console page where
   I could review what's there for debugging." No files are written; the console page
   is read-only and grows with each landing (3.8, section 5).

## 7. Risks

- One-word and common-word subjects over-match, and nobody corrects by hand. Held by
  the candidate rule, `not_about` and revision; a wrong candidate is listed but
  uncounted until its page is next written. Aliases arrive last for this reason.
- A wrong merge is undone only when the writer rules rows out to another subject
  (`apart`); until then one page holds two subjects.
- The card and the digests are model-written and could state what no row says. Held
  by the cite rule at every layer, standings computed in code, rows never dropped.
- Filing a fact mints a weak interest, so the Self line's "Interests" may name a
  person. If that reads wrong, person pages are left out of that one line.
- Page vectors in the shared `embeddings` table would crowd the turn's own vector
  search unless that leg is filtered (3.4); the landing carries the fix and its test.
- A wrong link or a gist in front of every reply could steer it. Held by links being
  ruled on with a reason and reaching a turn a landing late, and by gists saying what
  a thing is, never an open question.
- The nightly pass grows by one call per touched or due page.

## 8. Draft code notes

Branch `draft/topic-pages`, ten commits, one per landing. Written on a box with no
pytest: every test is WRITTEN and compiled, none has been run. The mind side was
smoke-run once on a dict store. Where the code differs from the text above, and why:

- **Ids.** A person page's id is `fact.<who>`'s hyphen slug (`pages.person_id`);
  `mind.people` keys use spaces, so a record joins through that function, not by an
  equal string. A subject entry that already sits under a person's slug (a finding
  can mint "Allison" first) is promoted to a person page; a person and a subject are
  never merged.
- **`page.kept`.** A fifth membership event, not in section 4: without it "the
  writer kept this candidate" could not be rebuilt from the series.
- **Snapshots.** A `page.filed` row for a finding, a goal or a question's answer
  carries `text`: a goal keeps only its newest four findings. No raw row is touched.
- **Standings.** A marked moment is `thought` (the table has no word for "it
  happened"), so a moment never backs a known line. A resolved question's answer is
  its own member, `<key>#answer`, with the standing of how it was answered.
- **Vectors (3.4).** Not in `embeddings`: each page's vector is its own state row,
  `mind.page_vector.<id>`, compared in plain code. The design's second option, chosen
  because a filtered vec0 search could not be run here. So no `vector_id` on the page
  row, and automatic recall is unchanged by construction.
- **Links** are kept on the page rows and as ledger rows, but are NOT rebuilt from
  the ledger if a page row is lost (members are).
- **The index** is rendered fresh at boot and at the 04:00 rebuild only; there is no
  prelude rebuild "after the nightly pass", so a card written after 04:00 reaches the
  index a day late. It sits above "On my mind", which re-seals during the day.
- **The card call** cites rows by per-call tokens (`r1`, `d1.2`, `l1`), not by ref.
  A night with no gateway is `ok` and leaves pages due; only "no model answered and
  nothing written" is deferred.
- **Steering.** "Asks a known thing" is the one matcher's turn mode with the
  subject's own name left out (else every step about Allison matches every line about
  her). It is applied where a step is written (`do_before_ask`), not to a nightly
  `new` goal. "A lookup first" is: search route; `asked` only once the lookup was
  tried and the line is still missing. Gaps are re-armed every night for every active
  carded page.
- **Revision** constants (`WANT_PER_DAY`, `BAR_RAISE`, the half-lives) are working
  values. A linked page's rewrite nudges by a quarter of an event, once.
- **Digests.** One digest call per page per night, a span of half the bound;
  candidates are never digested; a superseded digest is kept, marked `merged_into`.
- **Aliases** must be grounded: every content word of a name is in a knowable row
  the call was shown, and no other page goes by it. (550) Each write's grounded names
  are the page's names, each resting on its rows (`names_from`) and struck with them
  at once, as a known line is; a merged entry's names go to the page it was merged into.
- **Forgetting** fades the interest entry and marks it, so no later touch revives it.
  (544) The assembler's in-memory list drops the page at the forget. (550) The route
  is `forget_person`, on his own asking turn only, built and NOT offered to the model
  (planning's ruling (b) on 550); it retracts the person's facts
  and `people.forget` tombstones the page and, at once, drops every other page's tie
  to it, clears its vector, archives its open questions and takes its names out of the
  matcher. Nothing is deleted outright but the record's entry in `mind.people`.
- **Not built:** a knob for any of it; `/health` keys; reviving a quiet page on a
  turn (that would be a write on the turn path); write-time filing of a marked
  moment (the nightly matcher files it). The day's episode (`DRAFT-UNVERIFIED` in
  the draft) was read and fixed by 542: `episodic.episode_text` of the day before's
  and the day's `episodes[]` entry, since `pages` (45) runs before `episodic` (56).
- **Will move on landing:** the tool inventory and sealed-prefix pins (`recall_memory`
  gains `depth` and one clause on `about`), every test that compares an interest
  entry whole (entries gain `id` and `kind`), and `tests/test_import_smoke.py` if it
  lists modules.
