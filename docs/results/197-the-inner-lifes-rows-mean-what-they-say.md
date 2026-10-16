# Results 197: the inner life's rows mean what they say (gx10-2)

Brief: `docs/tasks/197-the-inner-lifes-rows-mean-what-they-say.md` (the
planning session, 2026-10-16), from gx10-1's first-hour re-read of 189. Box:
gx10-2; no publish — gx10-1 publishes with its next gated restart.

**Serves `docs/architecture/personality.md` sections 4.1 and 3.4.** The 4.1
note and the agenda's lifecycle rows in the 3.4 note are **gx10-1's to move at
the publish**, carrying the rows' first live appearance; this box has no store
and cannot take that reading.

## 1. The cap-clear row stops wearing the quiet trigger's name

`_cap_cleared` filed its row as `Trigger(TRIGGER_QUIET, "the cap cleared")`.
The consequence, measured by gx10-1 over the whole population: the
trigger-by-why cross-tab is **1:1 over all 33 rows** — `quiet_pressure` ↔
`'the cap cleared'` — while the **real** quiet why (`restless %.2f and quiet`)
has **zero** rows.

So the trigger that has never fired in the faculty's life looked like the
second busiest one, and every count that read those 33 as the quiet trigger
was counting cap bookkeeping. It is the `$.why`-names-the-trigger fault from
the other side: there the label was right and the column wrong; here the
column was right and the label borrowed.

`TRIGGER_CAP_CLEARED = "cap_cleared"` now, at both call sites (it is one
writer, so both are covered by the one change). **It is deliberately NOT in
`TRIGGERS`**, and a test asserts that: this is not something that can fire, it
is the record of an episode ending, and a name in the trigger table would be
the same confusion one layer up.

**THE CUT DATE, so a reader of the series knows where the name changed
meaning: 2026-10-16.** The 33 historical rows are left exactly as they are.
Before that date `quiet_pressure` in the trigger column means *the cap
cleared*; after it, `quiet_pressure` means the quiet trigger and `cap_cleared`
means the cap. A series spanning the cut must be split there, and the brief
was right to ask for the date rather than a migration.

## 2. A blocked firing leaves a row

`_blocked()` wrote nothing, so the ledger could not tell **"the trigger never
fired"** from **"it fired and was blocked"** — the trigger's true history was
unrecoverable, and an absence read as the faculty being idle when it was being
held.

It writes one row per blocked firing now, carrying the trigger and the reason
**as a kind**. The folding matters: one of `_blocked`'s return values is
`f"{since:.0f}s since his last turn"`, which **embeds a number**, so a row
carrying the reason verbatim would make the elapsed seconds part of the series
key and split one reason into as many rows as there are values. That is 195's
`over the ephemeral budget (10)` fault in a different writer, and
`block_kind()` folds it to `recent_turn`, with the four fixed reasons mapped
and anything unmapped going to `other` rather than travelling.

Kinds: `no_engine`, `resting`, `in_flight`, `held`, `recent_turn`, `other`. A
test drives all six, and the arm that drives the real block asserts the reason
STRING appears nowhere in the row.

## 3. The agenda's lifecycle rows

An item lived only in `state.mind.agenda`, which `collect` overwrites every
ten minutes. After it expired, **nothing recorded that it had existed, been
raised, or been dropped** — so 189's keep could be shown to have fired and
never shown to have *mattered*. That is 195's fault at the agenda, and the
repair is the same: the state row stays the "what is it now" surface, and the
ledger gets the history.

`agenda.created` / `agenda.raised` / `agenda.expired`, carrying `origin`,
`best_moment`, `shelf_life_s` and an `agenda_ref`.

### 3a. The ref, not the id — and the same speller

**`Item.ident()` is `origin:target:slug(subject)[:48]`: readable English that
IS the subject**, by its own docstring ("not a hash and not a counter"). So
the rows carry `ref_for(ident)` — `REF_CHARS` (16) hex characters of its
sha256.

That helper is **imported from `candidates`, not re-spelled**. It is the same
construct the social row's `agenda_ref` has carried since 2026-10-13, so these
rows join to that one; two hashes of one id is how a join silently stops
matching.

The must-fail asserts the subject appears in **no value at any key** — not a
list of forbidden field names — because the first way this leaks is not a
field called `subject`. It also asserts the ref parses as hex, which is a
cheap proof that it carries no words.

### 3b. Where the rows are written, and why not in `add`/`sweep`

`add`, `sweep` and `mark_raised` are **pure state functions** and stay that
way — that is what makes them testable without a store. The rows are written
where the store already is:

* **created and expired** in `collect`, which holds both the store and the
  before/after sets;
* **raised** at `decide.py`'s `mark_raised` call site, and **only after the
  save returns true**, so a raise that failed to persist leaves no row
  claiming it happened.

**`created` means created, not re-offered.** `add` is a keyed upsert, so a
faculty that offers the same want on every tick would otherwise write a
creation row every ten minutes. `collect` takes the ident set *before* the
sweep and only logs idents that were not already there. A test drives exactly
that: offer, re-offer, and assert still one `agenda.created`.

## 4. The `$.effects` census shape (brief step 4)

The pass's counters live **inside** `$.effects` — `_row` collapses `counts`
into that key — so a top-level census of `$.idea_default_moment` reads **0**
on a row that carries one. gx10-1 relayed that zero as evidence before
catching it. Documented here and in the test that reads the rows: a census of
an inner-life counter must go through `$.effects`, and a zero taken at the top
level is a reading of the wrong path, not of the faculty.

## 5. Two faults of mine in the building

* **I shadowed an existing test helper.** I appended a `_Writer` class to
  `test_mind_agenda.py`, where that name was already taken by the helper the
  collect-contract tests use. Two of those went red on a `TypeError` — for a
  collision, not for anything about the agenda. Renamed `_OneItem`, with the
  reason in its docstring. A test file's own helpers are a namespace like any
  other, and appending to a long file is where that is easiest to forget.
* **A field name taken from memory.** I wrote `shelf=` on `agenda.Item`; the
  field is `shelf_life_s` and `shelf` is a derived property. Caught by the
  first run, which is what the first run is for.

## 6. Out of scope, held deliberately

What triggers fire is RYAN-DECISIONS 81's design question and belongs to 202,
not here; the ERROR rate is 198's. This landing changes **what the rows say
about what happened**, and nothing about what happens.
