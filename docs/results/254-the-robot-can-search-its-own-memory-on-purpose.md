# 254: the robot can search its own memory on purpose

Box: **gx10-2** (`brain/tools/memory.py`); gx10-1 publishes and reads step 4.
Brief: `docs/tasks/254-the-robot-can-search-its-own-memory-on-purpose.md`.
Ryan's ask, verbatim: *"Can we give the robot the ability to search it's own
memories?"*

**No audit row moves on this push.** It serves
`docs/architecture/personality.md` **7.2** (recall arrives on its own, and
from this brief also on request) and **9** (the memory tool gains a read);
the rows are annotated when gx10-1 publishes, because until then nothing the
robot does has changed.

---

## 1. Step 0: three premises, and two of them do not hold

### 1.1 Moments are LEDGER rows, not `state` rows

The brief's step 1 says the tool reads, "for `fact` and `moment`, the `state`
rows by the existing key grammar". Facts and curiosities are keyed state rows
(`fact.<who>.<kind>.<slug>`, `curiosity.<slug>`). **`mark_moment` appends a
LEDGER row** — `event: mark_moment`, `family: memory`, carrying `moment`,
`significance` and `at` — and writes no state row and no key at all. The
moment leg reads the ledger.

### 1.2 The conversation leg cannot reach a previous conversation, BY RULE

`recall()` **refuses `session_id=None`** since task 185 step 1 and has no
escape hatch, because the firewall used to be switched off by an argument
being *absent*: a caller that merely forgot it got the whole store, the inner
life's hidden `reachy-iv` session included. `docs/rules/brain-core.md` §8 is
"recall scope: this session only".

So the three legs do not have the same reach, and the brief's own motivating
example is the case that exposes it: *"when did Ryan last mention the kitchen
tap?"* is answered by the FACT leg if he was recorded saying it, and **not by
the conversation leg**, which cannot see last week. Facts and moments are
cross-session; of what was merely *said*, only this session is reachable.

That is the rule working as written rather than a gap to close here. It is
stated in the tool's own answer (§2.2) rather than only in a docstring,
because the reader who would otherwise draw the wrong conclusion from an
empty result is a model.

**AND THE SCOPING IS SYMMETRIC, WHICH IS WORTH KNOWING BEFORE IT SURPRISES
SOMEBODY.** `config.memory_sessions` is `('reachy', 'reachy-iv')`, so the
INNER LIFE may call this tool too — and when it does, the conversation leg
scopes to `reachy-iv` and searches the inner life's own turns. The firewall
holds in both directions: the conversation cannot read the inner life's
text, and the inner life cannot read the conversation's. Each gets its own
turns plus the shared facts and moments, which are not a session's to begin
with. Nothing here widens either side.

### 1.3 The three writers refuse a foreign session, and a read needs that more

All three take `_mine(ctx)` (task 77 Part C). The brief says the
robot-started-turn forbidden set is unchanged because "a read is not an act",
which is true and is a **different question** from whose session this is. The
read takes the same guard: a foreign *write* adds a row somebody can delete;
a foreign *read* hands that session Ryan's facts.

## 2. Step 1: `recall_memory`

### 2.1 `curiosity` is not a kind, and the absence is the point

The enum is `fact`, `moment`, `conversation`, `any`. `note_curiosity` stores
the robot's open questions under `curiosity.<slug>` where **the slug is built
from the question's own words, which are about him**. CLAUDE.md's rule for
those rows is that they are counted by prefix and never listed, so a tool
that walked the keyed table would have been the one surface that reads them
out. A closed enum is how that is enforced rather than remembered.

### 2.2 The answer carries its own scope

`{"ok": true, "found": n, "memories": [...], "scope": "facts and moments are
searched across all time; conversation is this session only"}`. A model
reading `found: 0` would otherwise conclude nothing was ever said, when the
truth may be that it was said in another conversation.

### 2.3 The row keeps lengths and counts

`query_chars`, `kind`, `hits`, `by_kind`, and BOOLEANS for `since` and
`about` — never the query (the model's words about Ryan's life) and never the
`about` value (a roster key is a person). Step 4's read needs the length, the
kind and the hit count, and nothing it needs is the text. A test scans the
row for the query's own words.

## 3. THE FLOOR THAT WOULD HAVE MADE THE LEG SILENT

**`recall()`'s `min_chars` default is 24, and a deliberate search term is
almost never 24 characters.**

That floor's subject is *is this UTTERANCE worth a recall* — it exists so
"yeah" and "ok" do not spend a vector leg on the turn's critical path. This
caller's subject is *a term the model chose to look up*: "hall light" is ten
characters, "his sister" is ten, "tap" is three. Left at the default, the
conversation leg answers `reason: short` and returns nothing for most
purposeful searches, and the model reads `found: 0` as "nothing was said".

**Found by driving the leg, not by reading it**: the first version passed no
`min_chars` and its test came back with an empty string. The tool passes 3 —
not 0, because an empty or one-letter query is a mistake rather than a search
and the lexical legs would match everything.

It is the night's family once more: a parameter correct about its own
subject, consulted by a caller whose subject is a different question.

## 4. THE FAMILY'S OWN LEDGER ROWS CAME BACK AS CONVERSATION

Driven against a store whose only row was a `note_curiosity`, the leg
returned one line:

    ledger/memory · note_curiosity

**His words were NOT in it** — the renderer shows the event name — so this is
not a leak. It is two other faults:

1. **A hit with no content is worse than no hit.** It spends one of the ten
   and tells the model nothing.
2. **The tool's own row is indexed too.** Every `recall_memory` call writes a
   `source=memory` ledger row, so without this the family would slowly fill
   its own answers with its own bookkeeping — a search matching its past
   searches.

The conversation leg now drops `source=memory` ledger hits. That is not
hiding a memory: the fact and moment legs read those same rows properly, by
their own grammar, and render what is *in* them. This declines to return the
filing card instead of the memory.

## 5. What this does not do

* **Nothing new is indexed.** The vector leg is not run at all: an embedder
  belongs to the gateway, and a read the model chooses should not cost more
  than the recall it already gets free on every turn. The legs here are
  lexical.
* **Nothing is written but the call's own row.**
* **It does not widen recall's scope**, and §1.2 is the reason. If the robot
  should be able to search previous conversations, that is a change to rule
  8 with its own brief, and it is the one thing a reader of this file might
  expect to find here.

## 6. Owed

* **Step 4, gx10-1**: the first week's `recall_memory` calls — count, hit
  counts, which kinds — beside the automatic recall's hit rate, so Ryan can
  see whether the robot uses it and whether it finds anything.
* **The 7.2 and 9 rows** are annotated at the publish, not here.
