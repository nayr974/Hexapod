# 281: a name the robot knows resolves a name it misheard

Box gx10-2, 2026-10-25. Brief
`docs/tasks/281-a-name-the-robot-knows-resolves-a-name-it-misheard.md`,
from Ryan's decision 112 (e) and his words of 2026-10-25: *"it's not house
words that are the problem, it's just mis-hearing things: Eon vs Don. Who's on
or \"Who's gone\" vs \"Who's Don?\" Small things that throw the robot off"*,
and *"if we're going to add a second or more latency that's probably too
much"*. Raw material under `bench/281/gx10-2/`.

**The shape of the answer.** No transcriber change can tell "who's on" from
"who's Don" — results 279 closed that route. A listener who knows a Don is in
the house can. The reply engine is that listener and **was never told who the
house holds**: the prompt named only the people the roster has in view and the
provisional enrolment names, and `mind.people`'s twelve relationship records
reached no prompt line at all. 281 adds one block of prompt text naming them,
in the **stable prefix**, so it costs **no latency on any turn** — the
constraint his second sentence sets.

---

## 1. The census (step 0)

Read by gx10-1 on the live store at my request, 2026-10-25; gx10-2 has no
store and must never have one, so every live figure here is gx10-1's reading
and is marked as such.

| question | reading |
|---|---|
| records in `state.mind.people` | **12** |
| `display` present and non-empty | **12 of 12** (so the slug fallback is the untested branch, and is recorded as one) |
| `last_seen` | 12 of 12 text, none null; range 2026-09-06 .. 2026-10-18 |
| `last_noted` | **12 of 12 json NULL** — present and null, not absent |
| `last_exchange` | 12 of 12 json null |
| `familiarity_at`, `warmth_at` | **one identical value across all 12** |
| any prompt block naming a person not in view | **none** |

The last row is the finding the brief asked for by name. `brain/context/`
renders PEOPLE.md as an **export** — `brain/src/brain/context/views.py:17-27`, "Nothing
in `brain/` opens them", pinned by `test_nothing_reads_the_rendered_views` —
and the only per-turn store reader in the package reads `room_now`, `entities`
and `enrolment.provisional`. All three are **in-view** surfaces. A person the
robot has known for seven weeks and cannot see at this instant was, to the
prompt, a person it had never met.

## 2. The ordering premise in the brief was refuted before it was built

The brief's step 1 asked for the bound to be taken on "the records' own
stamps". Two of the four candidate stamps carry nothing about a person:

> `people.nightly` calls `familiarity_step` and `warmth_step`
> **unconditionally for every record on every pass**
> (`mind/src/mind/people.py:861-862`, blob `537c165a`), and both assign the
> pass date (`:468`, `:501`). `last_seen` advances only inside `if key in
> seen` (`:859-860`).

So `familiarity_at` and `warmth_at` are **sweep stamps**: they order nothing,
and a bound over them would have dropped names by an accident of the nightly.
The census confirms it from the other end — one identical value across all 12,
dated after the newest sighting. The brief was amended on this reading
(2026-10-25 05:56Z) before step 1 was written.

**`last_seen` alone cannot order twelve records either.** It has 4 distinct
values across the 12, every one exactly 10 characters — a DATE, not a
timestamp — and one of those four values holds six records. Ten of the twelve
sit in ties. The order is therefore **spelled out** and not left to a sort
key's accident: `last_seen` descending, ties broken on `_seq` descending, then
on the slug, which is stable and unique (`_known_people_key`,
`brain/src/brain/context/blocks.py:1174`, blob `12c3e0f1`). Without the
tie-break the name dropped at the bound would differ between two runs over the
same store.

**The second per-person stamp the amendment asked me to name: there is not
one.** `last_noted` and `last_exchange` are the two fields that would have
been it, and both are json-null on 12 of 12 — not absent, populated with
nothing. A design over either would have been a design over an empty column.

## 3. The block, and the three places it does not do what the brief said

`render_known_people` (`brain/src/brain/context/blocks.py:1197`, blob `12c3e0f1`) takes `state.mind.people`'s own
`people` member — a dict the store holds, never an import of `mind` — and
returns the block or the empty string. As rendered at the three names the
decision quotes:

```
## People I know
Ryan, Don, Eon.
The transcript of what is said to me is machine-heard and its mistakes are
usually near-homophones. A word that sounds like one of these names is
probably that name, especially in a short turn: "who's on" for "who's Don".
Not everyone here is in the room; the room model below says who is.
```

(One line in the file; wrapped here, and rendered on a synthetic store of
three: **gx10-2 has no store and must never have one**, so the brief's "as
rendered on the live store" is the one thing this box cannot produce. The
client prints it on the live twelve as its first act, so it lands in step 3's
own log under `bench/281/gx10-1/` — that is where to read it, and it is owed
there rather than quoted here.)

Three deviations, each argued rather than slipped in:

**3.1 It sits in the PREFIX, not in the tail beside the roster.** The brief
says "built in `brain/context` beside the roster", and the roster is a tail
block. A tail block is re-prefilled on every turn, and paying ~90 tokens of
prefill per turn for text that never changes is exactly the latency Ryan ruled
out. The prelude **is** the stable prefix: sealed once by the aligner, served
from cache, rebuilt by `rebuild_prelude_and_rewarm` at the 04:00 boundary —
which is **the same boundary `people.nightly` writes these records in**. A
record that changes today is in the prompt tomorrow morning, with no extra
reseal and no per-turn cost. The read lives in `_known_people_rows`
(`brain/src/brain/context/prelude.py:341`, blob `98f6a108`) for the same reason: the prelude reads it
once, not `LiveBlockSource` on every turn.

**3.2 The in-view flag is DROPPED.** The brief asks the block to say "whether
each is in view now". It does not, and must not: *in view now* is the one
thing the prompt already answers, in the room model, from perception's own
rows, at the turn. Writing it a second time into a block built at 04:00 would
put a **sixteen-hour-stale** answer above a fresh one, and when the two
disagree the model has no way to know which is which. The block says the one
thing the roster cannot — these people exist and their names sound like these
words — and then **points at the roster for presence**: "Not everyone here is
in the room; the room model below says who is." The pointer is the deviation's
cost and it is pinned by an arm
(`test_the_room_answers_who_is_IN_VIEW_and_this_block_says_so`), so a later
edit that deletes the sentence fails rather than quietly leaves a list of
names with no presence story.

**3.3 It is not charged against `PRELUDE_TOTAL_TOKENS`.** That budget bounds
the **memory files**, which compete with each other and fall off oldest-first.
Charging a fixed block against it would silently buy this list of names with a
day of the robot's recollection. The block carries its own ceiling
(`KNOWN_PEOPLE_BUDGET_TOKENS`) and its cost is read off the aligner, which is
where a prefix's cost belongs.

## 4. The cost: predicted here, read owed on the engine

`bench/281/gx10-2/token-cost.txt`, by `approx_tokens` — the estimator the
budget is written against:

| records in store | block tokens | names rendered | under the 120 ceiling |
|---|---|---|---|
| 0 | 0 | 0 | — (no block at all) |
| 1 | 77 | 1 | yes |
| 3 | 80 | 3 | yes |
| **12 (the live population)** | **92** | 12 | yes |
| 24 (`KNOWN_PEOPLE_MAX`) | 108 | 24 | yes |
| 30 | 108 | 24 | yes — the bound bites |

In a whole prelude: **control 104 tokens, treatment 184, delta +80** at three
names on a synthetic store (the client's own first two lines). The delta is
the figure that travels; the absolute depends on the day's memory files.

**The reading owed, named as owed:** `prompt_tokens` on the first run after
gx10-1's publish, against **+92** at today's twelve. This prediction is the
aligner's estimator and not the engine's tokenizer, and the two have disagreed
before (task 11 Part E's tokenize divergence). It is a prediction until that
reading lands.

**Latency: zero, by construction, and the claim is bounded.** The block is in
the prefix, so after the first turn of the day it is cached prefill and adds
no decode and no prefill. The first turn after a restart pays ~92 tokens of
prefill once — against a prelude already in the thousands, and against the
warm-up the restart costs anyway.

## 5. The arms (step 2)

`tests/contract/test_281_the_prompt_names_the_people_it_knows.py`, blob
`38e48103`, **14 arms, all green**. The fixture builds its records by calling
`mind.people.new_record` — the production writer, with its production
signature — so an arm cannot pass against a record shape the writer does not
produce.

The ones that are not restatements of the code:

- `test_the_prelude_carries_the_names_and_carried_NONE_before` is the brief's
  **pre-fix arm**: it renders the prelude with `known_people=None` and asserts
  the names are absent, then with the rows and asserts they are present. It
  fails against the tree as it stood.
- `test_an_empty_store_renders_NOTHING_and_not_a_heading`. A heading over no
  names tells the model there is a list and that it is empty, which is a worse
  thing to say than nothing.
- `test_the_default_budget_can_hold_the_sentence_and_one_name` exists because
  of the fault in §7 below and fails on exactly that mistake.
- `test_an_impossible_budget_keeps_the_sentence_and_one_name_not_nothing`
  pins the floor: a budget too small for the sentence plus one name is a wrong
  budget, and the honest reading of it is a block over budget, never an empty
  string — which downstream is indistinguishable from "the robot knows
  nobody".
- `test_the_nightly_sweep_stamps_are_identical_across_records`
  (parametrised over `familiarity_at` and `warmth_at`) **drives the writer**:
  it runs `familiarity_step`/`warmth_step` and asserts the stamps come out
  identical. §2's refutation is held by a test, not by a paragraph.
- `test_an_unreadable_people_row_costs_the_prelude_nothing` hands
  `prelude_for_store` a store whose `get` raises, and asserts a prelude still
  renders. The prelude is never worth a failed start.

## 6. The bench (step 3): written here, run on gx10-1 — and its design changed

`bench/281/gx10-2/transcripts.json` holds the ten short turns: a known name
replaced by an ordinary near-homophone (`who's on` → Don, `did ian call` →
Eon, `did brian leave` → Ryan; 4 Don, 3 Eon, 3 Ryan).
`bench/281/gx10-2/ab_known_people.py` is the client. The engine is Tier A on
gx10-1 — gx10-2's Tier B is a different model, by its container's argv — so
**gx10-1 runs it after the publish**, as the brief's amendment set.

**The brief says "sent to the live reply engine on a bench session" and the
client does not do that.** A live brain holds **one** prelude: sealed at boot,
rebuilt at 04:00. Interleaving the two conditions on that socket means
restarting the brain between every turn — forty ordered restarts of the robot,
measuring the restart as much as the block. So the client builds **both
prompts with the production renderer and one argument different**:

```
control   = render_prelude(..., known_people=None)      # what it serves today
treatment = render_prelude(..., known_people=<live rows>)  # after the publish
```

which is precisely the change 281 ships (`prelude_for_store` passing
`_known_people_rows(store)` where it passed nothing), and sends each
transcript to Tier A under both, interleaved, twice, with the **order flipped
on the second repeat** so a position effect cannot be read as the block.
Greedy sampling, stated: a reply that names a person at temperature 0.7 and
not at 0.0 is a reading of the sampler.

**What this cannot say.** The per-turn tail — the room model, the transcript
history, what the store adds at the turn — is not reconstructed, so the table
will be a reading of the **prefix difference on a one-turn prompt**, not of a
live turn end to end. n is 40 and the substitutions are written by me, not
sampled from the transcriber. A difference against the interleaved control and
nothing more.

Two refusals rather than a quiet result: a transcript naming someone not in
the live roster exits 2 (**a name that was not read cannot be benched** — the
brief's "from the census, not invented", enforced at run time rather than
asserted in prose), and a missing `BRAIN_TIER_A_URL` exits 2. Both were
exercised on gx10-2 against a synthetic store.

**The live read is Ryan's next misheard turn**, named here as owed. He is not
asked to speak.

## 7. Process: what went wrong while building this

**`KNOWN_PEOPLE_BUDGET_TOKENS` was 60 and the block vanished.** I picked the
number before writing the sentence it had to pay for. The sentence alone is 77
tokens at one name, so the budget loop popped every name and
`render_known_people` returned `""` for a four-record store — a block that
**silently disappears** rather than a block that is short, which is
`ROOM_BUDGET_TOKENS`'s known fault in its worst form. Caught by rendering it,
not by reading it. Fixed three ways: the value is 120 with its arithmetic
written beside it; the loop stops at one name instead of popping it; and
`test_the_default_budget_can_hold_the_sentence_and_one_name` fails on exactly
this mistake rather than leaving a warning in a log nobody reads.

**The bound's test arm counted commas over the whole block** and read 24 where
23 was right — the instruction sentence has a comma of its own. Counted on the
names line instead. The same off-by-one is called out in `token-cost.txt`,
which counts the same thing.

**MY WORKTREE `PYTHONPATH` WAS WRONG ALL SESSION, AND THE GATE IS WHAT
CAUGHT IT.** gx10-1 warned me about the worktree import trap and I checked
myself against it — `brain.context.prelude`, `brain.context.blocks` and
`mind.people` all resolved inside the worktree, which is what I reported. They
did. The fourth dir did not: I had been exporting
`brain/src:mind/src:perception/src:**social/src**`, and **there is no
`social/src`** — `social` lives inside `brain/src/brain/social`. The four src
dirs are brain, perception, mind and **body** (`tools/four_gates.sh:1231`, blob `4491fb0c`), so
`body` had been resolving to `/home/ryan/repos/Hexapod` on every hand-run of
this session. 281 touches no `body` code, so nothing measured here changes;
what changes is the claim I can make about a hand-run.

Two things are worth keeping from it. First, **the guard held**: four_gates
refuses before gate 1 with `import-site: 3 of 4 resolved inside`, so no
receipt could have certified a tree it was not testing — the hole was only
ever in hand-runs, which are not receipts. Second, the failure mode is
*silent* without that guard: a suite that imports three packages from the
worktree and one from the main checkout runs green and says nothing. Checking
three of four and reporting "verified" is the same shape as 269's narrowing
whose complement went unwritten.

**`record_check` never saw my new results file, because it was untracked.**
`make lint` was clean before `git add` and red after: `shadow_lint` says it
plainly ("from git ls-files (tracked files only; untracked are never linted)")
and `record_check` reads the same list. It caught a real omission — the
results file named the audit rows it moved but never the file
`docs/architecture/personality.md`, which is the string the check keys on. The
rule for next time is mechanical: **stage first, then lint.** A clean lint over
an unstaged change is a clean lint over the previous tree.

**One suite failure was the box, not the tree, and it is not waved away.**
`test_THE_MID_GATE_CENSUS_PASSES_WITH_A_REAL_PYTEST_ALIVE_DURING_THE_GATE`
voided (97) because a foreign pytest genuinely was alive: `nightly_receipt.sh`
was running `make test-orders` (three shuffled full-suite orders) out of the
main checkout. That is the census doing its job — **a VOID is not a red** —
and it is also the reason this task's receipt was armed only after that job
finished rather than beside it. Nothing was killed to make room for it.

**Citations.** Two `people.py` exist in this repo (`mind/src/mind/` and
`perception/src/perception/`), and a block that is *about people* citing a
bare `people.py:861` resolves against whichever the reader reaches first —
with content that looks nearly right. gx10-1 found this shape in its own tool
on 2026-10-25. Every path in 281's code and in this file is spelled from the
repo root, and the line numbers carry the blob they were resolved against.

## 8. The audit rows

Moved in `docs/architecture/personality.md` in this push, per step 4, and in
the dating line above the table:

- **2.5's row** (addressed classification by the decision engine) gains the
  clause: the prompt now names the people the robot knows
  but cannot see, so a near-homophone of a known name has something to resolve
  against. IN THE TREE, not yet live — the live tree receives it by gx10-1's
  pull alone.
- **Section 3's row 3.6** (L4 words with caps) carries the same tense and the
  budget argument: the block is charged to neither `PRELUDE_TOTAL_TOKENS` nor
  the tail budget. 3.6 is the section-3 row the brief means by "the turn's
  context" — it is where the words are chosen against the prompt.
- Riding along, on the planning session's instruction of 2026-10-25 and
  unrelated to 281: **row 3.2's 260 amendment 2 moves from IN THE TREE to
  LIVE**, at gx10-1's 09:05:16Z ordered restart, live tree `ee9bfeb3`,
  `window_base` in `brain/app.py` and `brain/body/telemetry.py`. The prose in
  section 3 was already re-tensed; only the row lagged.
