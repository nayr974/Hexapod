# 295: a glance has its own budget, and a question is never mistaken for an arm

Box: **gx10-2** (code only; the publish is gx10-1's next gated restart).
Brief: `docs/tasks/295-a-glance-has-its-own-budget.md`, planning session,
2026-10-29 03:34Z, from results 289's 6.1 part. Worker: the gx10-2 subagent,
2026-10-29. Serves `docs/architecture/personality.md` sections **6.2**
(curiosity) and **11** (the console's per-faculty views); **both audit rows
moved in this push** — section 8 below says what each now claims.

**THIS FILE COVERS STEP 1 ONLY.** Step 2 (`GLANCE_CAP`, sized from gx10-1's
per-budget census) waits on results 289 part 4 and was not started; section 9
records what step 1 leaves ready for it and what it deliberately did not do.

Code is cited **by symbol**, not by `file:line`: every file this landing
touches is under concurrent edit across the three sessions, and a line number
written before the rebase is a guess (CLAUDE.md, 2026-10-22).

---

## 1. Premises, re-read against origin before anything was built

`git fetch origin && git rebase origin/main` from `/home/ryan/build/wt-269`
(branch `wt/281-names`) at the start of this task. **`origin/main` was at
`e95b5c43`**, exactly what the brief's hand-off named; the rebase was clean
and the branch came out equal to origin. The tree was clean at both ends of
the read and nothing below was read from the pre-rebase tree.

| premise | where it was re-read | verdict |
|---|---|---|
| `is_arm(key)` is a prefix test on a slugified key | `mind/residents.is_arm` | TRUE: `body.startswith(ARM_PREFIXES)`, `CURIOSITY_PREFIX` stripped first |
| `ARM_PREFIXES` holds four, `view.` since 289 | the assignment in `mind/residents.py` | TRUE: `("loom-", "reverie-", "preoccupation-", "view.")` |
| `decay_curiosities` reads `is_arm` twice, once per budget | `mind/curiosity.decay_curiosities`' `budgets` dict | TRUE |
| `drop_curiosity` reads it for the ledger `budget` field | `mind/residents.drop_curiosity` | TRUE |
| the console classifies with its own prefix table | `brain/console/domain_views.CURIOSITY_BUCKETS`, `_spec_of` | TRUE, and it never read `is_arm` |
| `REFLECTIVE_CAP` 10 against loom 4 + reverie 3 + preoccupation 2 | the three modules' constants | TRUE: one slot of headroom (289 s6.1) |
| `loom weaving` keys `curiosity.loom-weaving` and reads as a loom arm | `residents.curiosity_key` through `common.slug` | TRUE — the three collision cases are reproduced in section 4 |
| 32 open glance rows | results 284 / 277 s0.1.1 (gx10-1's count; **not re-measured here**, this box has no store) | carried forward with that provenance |

**One premise of the brief turned out to be narrower than the code.** The
brief names *"every row the faculties write"* and *"Ryan's questions"* as two
populations with one writer each. There are **six** writers of a
`curiosity.<slug>` state row, not two, and three of them build a FRESH
payload rather than read-modify-write — see section 3.

---

## 2. Step 1's shape: what `kind` is, and the three states

`kind` is a field on the row, set by the writer, from a **closed vocabulary**
owned once in `mind/residents.py`:

| kind | writer | arm? |
|---|---|---|
| `loom` | `mind.loom.apply` with the `LOOM` spec | yes |
| `reverie` | `mind.loom.apply` with the `REVERIE` spec | yes |
| `preoccupation` | `mind.preoccupation.apply` | yes |
| `view.object` | `brain.social.moment.Moment._note_view`, `why="object"` | yes |
| `view.activity` | the same, `why="activity"` | yes |
| `question` | `mind.curiosity.add`, `brain.tools.memory`'s `note_curiosity` tool, `brain.mind_loop.route_effects.note_curiosity` | **no** |

**The glance kinds are kept at the console's grain, not the budget's.** The
brief's list says `view`; the table above splits it, because step 3 of the
same brief asks the console to show *"the kind it already shows (284)"* from
*the same field*, and 284's kinds are `view.object` and `view.activity`. One
field at the finer grain serves both readers; a coarse `view` field plus a
console-side prefix split would have been the second speller this whole
surface keeps being burnt by. `residents.ARM_KINDS` is the budget-class
membership test over that vocabulary, so nothing downstream spells a kind.

`residents.curiosity_kind(row)` returns **`(kind, source)` with three
sources**, and they are deliberately not folded into two:

* `field` — the row carries a `kind` in `CURIOSITY_KINDS`.
* `absent` — no `kind` key at all: a row written before 295.
* `unreadable` — a `kind` key holding something no reader owns (a non-string,
  an empty string, a word outside the vocabulary).

`absent` is expected to fall to zero and is what retires the fallback;
`unreadable` is never expected at all, and one count for both would have
hidden the second inside the first for as long as the first was non-zero.
That is results 292 s8.3's lesson applied before it costs anything: the cure
for the socket count was never better reasoning about the number, it was
giving three states where there are three.

### 2.1 `is_arm` takes the row, and the row is REQUIRED

`is_arm(key, row)`. `row` may be an explicit `None`, which means "this caller
has no row" and selects the fallback — **fail-open is for an explicit
`None`** (CLAUDE.md). A default of `None` would have let a caller inherit the
pre-295 spelling test by forgetting an argument, which is the defect wearing
a smaller hat. All three production callers had the row in hand already.

### 2.2 The dated fallback is dated in PROSE and structural in CODE

A pre-295 row is identified by **what it lacks** — no `kind` key — and never
by being older than a calendar date. There is no date literal anywhere in
this landing's code or tests, and `curiosity_kind` and `is_arm` read no clock
at all, so there is nothing for `tools/pytest_clock_shift.py` to shift:
`test_the_fallback_is_structural_and_no_clock_can_move_it` states that
directly and `test_a_decayed_row_keeps_the_kind_its_writer_gave_it` drives the
decay at `NOW + 400*3` days to show the answer does not move.

**What retires the fallback is a COUNT, not a date.** `decay_curiosities` now
writes `kind_source` on its `curiosity.decay` ledger row — the three states
over the pass's own `open_before` denominator — so the later brief that
removes the fallback takes the decision from `absent` reaching and holding
zero on the live store. A later brief needs no new instrument and gx10-1 can
read it from the ledger without a key ever leaving the store.

---

## 3. Every writer, found by following the calls

The brief's premise was two writers. The AST walk over the four production
source roots found **three call sites of `arm_curiosity`** and, following
`curiosity_key` and `CURIOSITY_PREFIX` by hand from there, **three more
writers of the same rows** that do not go through it:

| writer | shape | what 295 does |
|---|---|---|
| `mind.loom.apply` | `arm_curiosity(kind=spec.name)` | the faculty's own name IS its kind; no second table |
| `mind.preoccupation.apply` | `arm_curiosity(kind=residents.KIND_PREOCCUPATION)` | from the one vocabulary |
| `brain.social.moment.Moment._note_view` | `arm_curiosity(kind=residents.VIEW_KINDS[why])` | the `why`→kind map is owned in `residents`, so the brain spells no kind |
| `mind.curiosity.add` | builds its own row | writes `kind: "question"` |
| `brain.tools.memory`'s `note_curiosity` tool | **fresh payload** through `_upsert_state` | writes `kind: "question"` |
| `brain.mind_loop.route_effects.note_curiosity` | **fresh payload** | writes `kind: "question"` |

**The three fresh-payload writers are why the field could not simply be
carried.** Task 258's `CURIOSITY_CARRIED` exists because those two brain
writers rebuild the row from scratch on every note, dropping every field they
do not name; a `kind` set by one writer and re-asked through another would
have silently become an `absent` row. They write the field themselves
instead, which is also the truer statement — each of them really is writing a
question.

`brain.mind_loop.inner_life`'s `_resolve_curiosity` and `_detail_curiosity`
were read and are **not** writers of a fresh payload: both do
`payload = dict(row)` and the field survives. So does the decay pass, and
`test_a_decayed_row_keeps_the_kind_its_writer_gave_it` pins it, because a
read-modify-write that dropped the field would have turned every live row
into a fallback row one pass after the publish.

---

## 4. 289's three collision cases, pinned

| he asks | key (unchanged) | pre-295 | after 295 |
|---|---|---|---|
| `loom weaving` | `curiosity.loom-weaving` | a **loom** arm: reflective budget, loom's cap, the loom bucket on his card | a **question**: durable budget, no faculty cap, the `plain` bucket |
| `reverie music` | `curiosity.reverie-music` | a **reverie** arm | a **question** |
| `preoccupation again` | `curiosity.preoccupation-again` | a **preoccupation** arm | a **question** |

The keys still collide — that is a fact about `slug` and 295 does not change
it. What changed is that nothing reads the key to answer the question any
more. Three arms carry the cases one each
(`test_a_collision_case_is_a_question_on_its_own_row`), and two more carry
the consequences: under a full reflective budget all three of his questions
live where before 295 two of them were abandoned by a budget that is not
theirs, and a dropped collision is recorded on the `curiosity.drop` ledger
row as `durable` / `over_cap:durable` rather than `reflective`.

289's own `test_a_two_word_question_CAN_collide_with_a_hyphenated_prefix` is
**kept and narrowed** rather than deleted: it now states the collision about
the FALLBACK, which is still true and is still the reading every pre-295 row
in the store gets. A dated results row a later landing falsified is not
rewritten by a worker, and the same courtesy is owed to a dated arm.

---

## 5. The caller set, by AST, and what the walk could not resolve

`tests/rules/test_295_a_glance_has_its_own_budget.py::
test_the_caller_set_is_complete_and_nothing_was_left_unresolved` is the
census, as an assertion, over all four production source roots.

**It is not 289's walk with more names.** The brief named three shapes a grep
misses and the walker handles each, with the one it cannot resolve reported
by name rather than counted as nothing:

| shape | how | caught |
|---|---|---|
| aliased import (`from mind.residents import is_arm as _armed`) | `ImportFrom.asname` tracked into an alias map, resolved at each `Name` load | yes |
| attribute read (`residents.is_arm`) | `Attribute.attr` against the watched set | yes |
| `getattr(mod, "is_arm")` | a `getattr` call whose second argument is a constant in the set — **whatever the object is**, because the string is the signal and a module handed in as a parameter is exactly the shape a bare-name search misses | yes |
| a bare string spelling a watched name | every `Constant`, minus the `__all__` export list, which is accounted for explicitly | reported as UNRESOLVED |
| `getattr(residents, name)` with a computed name | flagged only when the object is a local name bound to the owner's module in that file | reported as UNRESOLVED |
| `getattr(anything_else, name)` with a computed name | counted in `dynamic` and ruled out | ruled out, **with its count** |

Both unresolved lists are empty on this tree, and the assertion prints the
`dynamic` denominator beside the empty list because an empty unresolved list
means nothing unless the walk says how many calls it was taken from — the
walk is also asserted to have ruled out at least one.

`test_the_walk_catches_the_three_shapes_a_grep_would_miss` drives the walker
over a probe source known to contain one of each, so the checker's verdict is
worth something before it is trusted: a checker whose count has never agreed
with what is known to be there is this project's recurring fault.

**Two improvements on 289's walk, both of which were silent holes.** 289
recorded a read only when the function stack was non-empty, so a
module-level read would have been invisible to the census that is supposed to
be its denominator; `<module>` is now a scope like any other. And 289's
denominator was a read INSIDE the owner, which cannot distinguish "the walk
reached the owner" from "the owner happens to read the tuple"; a watched
name's `def` is now recorded as `<def>` and both owners' definitions are the
denominator.

The resulting site set, with the branch each drives:

| site (by symbol) | reads | branch |
|---|---|---|
| `mind.residents.curiosity_kind` (`<def>`) | — | the owner of the field: the three-state read |
| `mind.residents.is_arm` (`<def>`) | — | the owner of the class |
| `mind.residents.is_arm` | `curiosity_kind` ×1 | the field first |
| `mind.residents.is_arm` | `ARM_PREFIXES` ×1 | the dated fallback |
| `mind.residents.drop_curiosity` | `is_arm` ×1 | the `curiosity.drop` ledger row's `budget` |
| `mind.curiosity.decay_curiosities` | `curiosity_kind` ×1 | the pass row's `kind_source` |
| `mind.curiosity.decay_curiosities` | `is_arm` ×2 | the reflective budget and the durable one |
| `brain.console.domain_views._spec_of` | `curiosity_kind` ×1 | the census bucket and the item kind |

Per-site COUNTS are asserted, not just the set: `decay_curiosities` reads
`is_arm` twice and a census that folded them would lose the durable half
(results 289 s9's third fault, not repeated here).

**An import is not counted, either way round**, and the reason is on the
record: a plain `from … import is_arm` binds the name and an aliased one
binds another, and neither drives a branch. What the census counts is the
USE, which is what the alias map is for.

A second AST arm, `test_the_writers_are_a_closed_set_and_every_one_passes_a_kind`,
asserts the three `arm_curiosity` call sites by file and that each passes a
`kind` — so a fourth arm site cannot arrive without choosing one.

---

## 6. The console

`_spec_of` asks `residents.curiosity_kind(payload)` first and falls back to
its own prefix table, so `_bucket_of` and `_kind_of` — one classifier, two
grains, as 284 built them — move together. Both production callers now pass
the payload: `curiosity_items` for the list Ryan reads and `mind_curiosities`
for the census beside it.

**The `plain` bucket's kind changed from `free-text` to `question`**, and
that is a visible change to the card. `free-text` was a label this file
invented while the kind was computed from a key; the writer of a plain row
sets `question`, and a display label the row itself does not carry is exactly
the second speller 284's kind column was built to end.
`tests/contract/test_284_…::test_EACH_ITEM_CARRIES_ITS_KIND` is amended with
the reason at the site. The two glance kinds are unchanged because those were
already the writer's words.

`CURIOSITY_SPEC_BY_KIND` is built from `CURIOSITY_BUCKETS` rather than
written beside it, and the new bridge arm asserts the set of kinds on buckets
WITH a writer is exactly `residents.CURIOSITY_KINDS`, the two writer-less
buckets' kinds are outside it, and no kind appears twice. 289's bridge arm at
the prefix grain is kept and is explicitly driven through the fallback.

The two writer-less `reason` strings served over the API, the bucket table's
header comment, `docs/contracts/console-api.md` and the census test's
docstrings now state the claim at BOTH grains: no writer sets a `kind` of
`belief` or `replay`, **and** the dated prefix tuple holds neither.

---

## 7. What the building found that the brief did not predict

### 7.1 There are six writers of a curiosity row, not two

Section 3. The brief's step 1 reads as though `arm_curiosity` and the live
path were the whole population; three fresh-payload writers in `brain` write
the same rows and would each have produced a silently fallback row. They were
found by following `curiosity_key` and `CURIOSITY_PREFIX` out of the AST
census rather than by grepping for `arm_curiosity`, which is the only reason
they were found at all.

### 7.2 `kind` was already a promoted label in `_text_shape`, on every domain

`domain_views._text_shape` promotes a short scalar `kind` off any payload to
the top level of the item. Before 295 no curiosity row carried one, so the
curiosity card's `kind` came only from `_kind_of`; after it, the promoted
value and the computed one are the same string by construction. This was
read before the field was named rather than discovered by a failing arm, but
it is recorded because a field name colliding with a generic promoter is the
sort of thing that reads as working until the two disagree.

### 7.3 `brain.tools.memory`'s `remember` tool already has a `kind` argument

It is the FACT grammar's (`fact.<who>.<kind>.<slug>`), a different key space
and a different surface, and the model supplies it. The curiosity row's
`kind` is ours and no tool parameter reaches it. Named here because the two
words will sit a few hundred lines apart in one file for ever.

### 7.4 `origin` is not the kind and was deliberately not merged with it

277 put `origin: "view"` on a glance so `brief.top_curiosity` could skip it,
and the obvious economy is to read the new `kind` there instead. It was not
done: `origin` answers *how the question was born* and defaults to the
faculty for every other writer, `kind` answers *what class of thing this row
is*, and one of them is already read by a consumer whose behaviour this brief
does not authorise changing. Noted for a later brief; nothing here depends on
them agreeing.

---

## 8. `docs/architecture/personality.md`: the rows that moved

Both rows the brief names were moved in this push; the planning session owns
the prose and a worker moves the rows.

* **Row 6.2 (curiosity)** — appended: 295 step 1 in the tree, not yet live;
  the field, the closed vocabulary and the three states; the six writers;
  289's three collision cases before and after; `is_arm`'s required row; the
  `kind_source` count as the instrument that retires the dated fallback; the
  caller census and the three shapes a grep misses; step 2 named as waiting
  on 289 part 4.
* **Row 11 (the console's per-faculty views)** — appended: the census and the
  items card bucket by the field and fall back to the prefix; `plain`'s kind
  is now `question`; the bridge arm at the vocabulary's grain; the contract
  and the two served `reason` strings restated at both grains.

No faculty was dropped and no row's status word changed: both remain LIVE for
what is published, with 295 marked in-tree and not yet live, exactly as 284
and 289 sit in the same two rows.

---

## 9. What step 2 would have done, and was not done

Step 2 (`GLANCE_CAP`) waits on gx10-1's per-budget census in results 289 part
4, which has not landed. Nothing here sizes a cap, moves a cap, or changes
which budget a glance falls in: a glance is still reflective, exactly as 289
left it, and `REFLECTIVE_CAP` is still 10 against nine designed arms. 289's
`test_the_reflective_budget_has_one_slot_of_designed_headroom` is untouched
and still passes, so the measurement step 2 will re-aim is still on the
record as it was.

What step 1 leaves ready for it: `residents.VIEW_KINDS`'s values are the
glance kinds as a set, so step 2's membership test needs no new table, and
`curiosity_kind` gives it a budget selector that cannot be fooled by a key's
spelling — which matters more for a glance cap than for anything else here,
since the glance family is the one Ryan can never reach by asking.

### 9.1 What happens to the per-prefix census when the field lands

The brief asks this directly. **The census in results 289 s4 counts by
PREFIX, and after this landing that is no longer what the budget does.** Its
three `CASE` arms will keep agreeing with the budget for every row written
before 295 — which, at the moment of the publish, is every row in the store —
and will begin to disagree exactly where 295 repairs the reading: a
`curiosity.loom-weaving` row rewritten by any writer after the publish gains
`kind: "question"`, moves to the durable budget, and the prefix census still
counts it under `loom-`. So:

* The census is still correct **as a before-picture** and should be taken at
  the publish as 289 s4 wrote it, unchanged.
* From the publish onward the budget question is answered by
  `json_extract(json,'$.kind')`, with `json_type(json,'$.kind')` as the
  control in the same query, and the prefix stays in the SELECT beside it so
  the two can be read against each other rather than one replacing the other.
  A row whose `$.kind` is NULL is **absent**, not wrong, and a row whose kind
  is outside the vocabulary is a third bucket; three states where there are
  three, and `typeof()` for the NULL claim (CLAUDE.md).
* The same three numbers arrive on the `curiosity.decay` ledger row every
  300 s as `kind_source`, so the trend does not need a store query at all.

This is a statement about what the census means, not a new census: taking one
needs a store, and **this box has no `hexapod.db` and must never have one**.

---

## 10. The gates

Nothing else ran against this tree while the receipt window was open. Before
arming, these were hand-run (a hand-run suite is never quoted as a gate; it
is recorded here because a landing touching a test's subject runs that set by
hand):

* `tests/rules/test_295_a_glance_has_its_own_budget.py` — **32 passed**.
* The affected suites together: `test_mind_residents`, `test_mind_curiosity`,
  `test_mind_loom`, `test_mind_reverie`, `test_mind_preoccupation`,
  `test_289_…`, `test_console_curiosity_census`,
  `test_console_curiosity_items`, both 284 files and `test_arm_expiry_repair`
  — green after the 25 fixture call sites gained their `kind`.
* `tests/test_shadow_lint.py` and `tests/test_record_check.py` by hand.

**No tool under `tools/` was changed**, so no tool's own test file was owed —
checked against `git show --stat`, not assumed.

### 10.1 The pre-fix drive: two mutations, because there are two halves

The landing's shape is structural, so reverting the production files whole
would have made the new test file fail on `ImportError` and said nothing.
Instead the two halves of the defect were reproduced one at a time, each by a
single change, the unmutated file run first, each restored and verified
**byte-identical by `sha256sum -c`** with `__pycache__` dropped either side
and the file re-run green afterwards:

| mutation | what it restores | red |
|---|---|---|
| **M1** — `curiosity_kind` returns `(None, KIND_ABSENT)` unconditionally | the pre-295 READING: arm-ness decided by the key's spelling, every row on the fallback | **17 of 32** |
| **M2** — the `kind` write removed from `arm_curiosity` and from `mind.curiosity.add` | the pre-295 WRITERS: no row carries a kind | **16 of 32** |

**18 distinct arms are red on at least one pre-fix shape and 14 are green on
both as controls** — the seven fallback cases, the three AST census arms,
`arm_curiosity`'s required `kind`, the faculty specs' own names, the console
bridge arm and the console's own prefix fallback. Both of 289's three
collision cases and all six writer arms are in the red set; so are the census
and items arms, which is the console half of the brief.

M1 and M2 disagree about two arms, and the disagreement is the point:
`test_the_kind_has_three_states_and_absent_is_not_wrong` is red only under M1
(the reader), `test_a_decayed_row_keeps_the_kind_its_writer_gave_it` only
under M2 (the writer), and `test_the_two_brain_writers_of_his_questions_say_question`
only under M1 because M2 did not touch `route_effects`. A single mutation
would have called one of them a control.

### 10.2 The receipt

`gates295`, armed 2026-10-29T04:05:26Z (this box's clock, UTC; gx10-2 is
America/Vancouver and the local date was 2026-10-28), through the chain the
brief names:

```
tools/arm_watcher.sh --task 295 --unit gates295 --ceiling derive \
  --workdir /home/ryan/build/wt-269 -- \
  /home/ryan/build/wt-269/tools/window_receipt.sh /home/ryan/build/wt-269 \
  /home/ryan/bench-archive/295/gates295a 90
```

* **MODE LIGHT**, the classifier's (`tools/receipt_mode.py`, rc=0), reason
  quoted verbatim as the brief requires: *"LIGHT: no perception path, no
  replay-marked test, no shared test infrastructure, and nothing collected
  only by test-overlay"*, span 28 paths over `origin/main..HEAD`. No mode was
  named before arming; the announcement named none.
* **HEAD `04fcfcc44ee79a0925cf9ac87ca4eeaa3027fd7a`, TREE
  `757d2c88f84a3d43185665c9913d646d294e5b51`**, `dirty-lines-before 0`,
  `dirty-lines-after 0`.
* `make precheck` (247) certified that tree before the arm, so the wrapper
  did not refuse at 98. **It was RED the first time** — three lint errors
  from the mechanical `kind=` insertion (section 11 fault 5) — and they were
  fixed rather than overridden; `--no-precheck` was not used.
* **sum-of-exits 0 over 2 gates: lint 0, test 0.** `four_gates.sh` exited 0,
  `Result=success`, `ExecMainStatus=0`.
* **10,764 passed, 15 skipped, 17 deselected, 1 xfailed** in 683 s. The 15
  skips, by name: 6 in `tests/replay/test_perception_gate.py` (the replay
  gate pins `~/bench-archive/31` and runs on gx10-1 — **its skip is correct
  and is not a finding**), 9 in `tests/rules/test_sev_speech_onset.py` and 2
  in `tests/rules/test_perception_sev.py` /
  `tests/rules/test_perception_faces.py` for perception's
  `opencv-python-headless` overlay, 1 in `tests/test_receipt_mode.py` (no
  `.venv` in a worktree), 1 in `tests/rules/test_align_head_candidate.py` (no
  snapshot of `nvidia/Qwen3.8-Flash-Next-FP4-Local` on this box) and 1 in
  `tests/deploy/test_d9d10_records.py`. The orders gate's own invocation ran
  7 skipped / 10,790 deselected. **The previous gx10-2 receipt (`gates289a`)
  read 10,732 passed; +32 is exactly this landing's new file**, which is the
  reconciliation per file: no existing arm was deleted and none stopped
  collecting, although 25 of them changed a fixture call.
* **The census is clean at every sampling**, which is the point of sampling
  it more than once: `foreign=0` before lint, after lint, before test, twice
  DURING test and after test; `own-cgroup` 0, 0, 0, 0, **2**, 0 across those
  six reads, `unreadable=0` throughout. A single read would have shown either
  a 0 or that 2 and neither alone says anything; the series says the two were
  this receipt's own gate and nothing foreign ever ran against the tree.
* **No Tier A outage**: a LIGHT span stops nothing, so the restore guard was
  not armed and the window cost is **NOT ZERO — not measured**, because
  nothing was taken away. `TierA=000` is the pre-state for the whole receipt
  and is what this box reads for an engine it does not serve.
* The hold line went to both sessions by bridge id, one line each, at arm
  time: *receipt running on tree 757d2c88…, due 2026-10-29T05:46:53Z
  (released on this box's push, or at 2026-10-29T05:46:53Z if none), OWNS
  gx10-2: the decision service, STT, TTS.* The take ref was
  `refs/push-take/receipt-gx10-2-1793252933` and it was released by this
  box's own push, not by expiry.
* **ORIGIN MOVED BEFORE THE ARM, NOT INSIDE THE WINDOW.** The premises in
  section 1 were re-read against `e95b5c43`, the hash the brief named; by
  precheck time `origin/main` was `be4d88bd` (two commits: 290 step 4
  published, and Ryan's five — docs, `bench/`, `CLAUDE.md`, no code path).
  The branch was rebased onto it and `CLAUDE.md`'s own diff read before
  arming — decision 115, restarts, in the planning section, binding nothing
  in this span — and no file this landing touches had moved, which was
  checked with `git diff --name-only` rather than assumed. Origin did **not**
  move inside the window, so the docs-union route was not needed.
* **Pushed `tools/push_gate.sh --push 757d2c88f84a3d43185665c9913d646d294e5b51`**,
  base `be4d88bd`: **ON ORIGIN `04fcfcc44ee79a0925cf9ac87ca4eeaa3027fd7a`,
  tree `757d2c88f84a3d43185665c9913d646d294e5b51`, 2026-10-29T04:18:18Z** —
  byte-identical to the receipted tree, and
  `git merge-base --is-ancestor 04fcfcc44 origin/main` run after a fetch at
  **04:18:28Z by the session quoting it**. The log is
  `/home/ryan/bench-archive/295/gates295.log`, the gates under
  `/home/ryan/bench-archive/295/gates295a/`, and the copies under
  `bench/295/gx10-2/` with their sha256:

```
9594c59eef67087ed13a661ce616d3638bc951ffc8fb733b96116fdd1b956f45  gates295a-four_gates.stdout
cef9cea363f499ca3e67ad993618ad0be279078ed2d09bef10100712573f8217  gates295a-lint.log
2078c23c4352920da59d500fb3f87990dff124810ca3e945e2a583591098b968  gates295a-midgate-census.txt
a6c0341b2da33099452a5708e36db2272dc4e1c580f78d1f8db3e7cd0cee834b  gates295a-receipt.txt
0b5d69954525642c346ab8566e518ebc73b2e34dd2fc5693bfaca8cf16fdd0c7  gates295-arm_watcher.log
aa847ea96857e829db5fda3793880511fb445db9bdf6a872766828891a69cae4  gates295a-test.log
```

**The copies are flat and task-prefixed on purpose**, following results 289
s8.1: `tools/push_gate.sh`'s read-dependency scan refuses a tracked file
whose basename is one the tooling opens (`receipt.txt`, `lint.log`,
`midgate-census.txt`, `four_gates.stdout`).

This section itself lands in a second, docs-only commit: the receipt cannot
name its own commit's tree.

---

## 11. My own faults in this task

1. **I wrote a rebinding into `_spec_of` and the lint gate found it, not me.**
   My first version assigned `spec` from `CURIOSITY_SPEC_BY_KIND` and then
   reused `spec` as the `for` target of the prefix fallback below it — so
   every later read in that function would have got the loop's value.
   `tools/shadow_lint.py` is exactly the check task 112 C.7 built for this and
   it was the whole tree's one red. The fix was a second name
   (`by_kind`); the lesson is that I introduced the fault in the same edit
   where I was writing about one owner for one value.
2. **My first caller census had 289's denominator, and 289's denominator
   cannot fail the way it claims to.** It asserted a read INSIDE the owner,
   which cannot distinguish "the walk reached the owner" from "the owner
   happens to read the tuple" — and it failed on the first run, because a
   `def is_arm` is not a `Name` load at all. Recording a watched name's
   `<def>` is the repair, and it also closed a hole I had inherited without
   noticing: 289's walk required a non-empty function stack, so a
   module-level read of the arm class would have been invisible to the census
   that is supposed to be its denominator.
3. **My first `getattr` clause flagged every dynamic attribute read in
   production source.** It reported over a hundred sites in `brain/app.py`
   alone, which is a checker that can never pass and therefore says nothing —
   the "a verdict is worth nothing until its count agrees with what is known
   to be there" fault, committed while writing the test that is supposed to
   prevent it. It is narrowed to a `getattr` on a name bound to the owner's
   module, a constant name is caught whatever the object is, and the count of
   reads RULED OUT is printed beside the empty list so the zero has a
   denominator.
4. **I nearly took the brief's "two writers" at its word.** Three of the six
   writers of a `curiosity.<slug>` row do not call `arm_curiosity`, and two of
   those build a FRESH payload, so a `kind` set anywhere else would have been
   dropped the first time Ryan re-asked a question. They were found by
   following `curiosity_key` and `CURIOSITY_PREFIX` out of the AST walk; a
   grep for the arm site would have found three of six and the landing would
   have shipped a silent fallback population.
5. **The mechanical patch across 25 test call sites left three lint errors.**
   I inserted `kind=` by AST byte offset, which cannot re-wrap a line, and
   two calls went over 100 columns while one import block lost its order.
   `make precheck` (247) named all three before any arm and they were fixed
   rather than worked around, which is what that gate is for.
6. **Origin moved under me between the premise re-read and the arm.** I
   re-read every premise against `e95b5c43`, the hash the brief named, and by
   precheck time `origin/main` was `be4d88bd` — two commits of docs, bench and
   CLAUDE.md with no code path. I rebased and read CLAUDE.md's own diff before
   arming (decision 115, restarts, in the planning section: it binds nothing
   in this span). The premises did not need re-reading because no file this
   landing touches moved, and that was checked rather than assumed.
7. **I ran three pytest invocations against this tree while a full-suite run
   of my own was still going.** No receipt was armed, so nothing was voided —
   but overlapping pytest against one tree is precisely the shape that voids
   one, and I only noticed because the census line in the receipt's own
   preflight made me look. The receipt below was taken with the box census
   clean at every sampling and with nothing else running.

---

# STEP 2: THE GLANCE BUDGET (gx10-2, 2026-10-29)

Step 1 landed at `04fcfcc4`. Step 2 was unblocked by gx10-1's census arriving
in results 289 section 10 and is everything below. Worker: the gx10-2
subagent. Code is cited **by symbol**, not by `file:line`.

**ON THIS FILE'S LENGTH.** The under-300-line rule (CLAUDE.md, 2026-10-29)
arrived after step 1 was written and landed; sections 1-11 are the record of
a commit already on origin and are not mine to rewrite. Step 2's addition is
the only part I control and is 284 of the 849 lines, the receipt and the
fault list included. The file as a whole is
over the bound and this sentence is the declaration, not an oversight.

## 12. The cap: which number sized it, and why the predicted one did not

Two figures were available for the live glance load and they disagree by a
factor of 32.

| figure | where it comes from | what it is |
|---|---|---|
| **32** | brief 289's own text, from 284's count of 32 `curiosity.view.*` rows | a **prediction**, and a count of the whole POPULATION |
| **1** | gx10-1's census, taken at 289's publish (results 289 s10) | the **measurement**, and the number a budget actually counts |

**The measured number sized the cap.** The census was taken on brain child
`3711371` -- the child of the 14:11:14.330Z batch restart -- twice, at
14:12:08Z and 14:17:21Z, **313 s apart against the `DECAY_EVERY_S` of 300 s**,
and the two samples are **identical below the stamp** (checked here by
`diff` over `bench/297/gx10-1/census289-sample1.txt` and `-sample2.txt`, not
taken on trust from the prose). The two readings agree about everything this
landing depends on, so there is no disagreement to report as a finding; the
agreement is itself the evidence that this population is stable and not
churning, which is the distinction the two-sample rule exists to draw.

The one census row the cap is sized against:

```
reflective | view.object. | 1
```

and **`view.activity.` is ABSENT from that table** -- 0 open rows, where 284
counted 7. The census found all 32 `view.*` rows the prediction named and
then found that **26 are archived, 5 resolved and 1 open**. A budget counts
open rows, so 32 was never a load; it was a population, 31/32 of which sits
where no budget reads it. A `GLANCE_CAP` of 32 or more would have been a
number nobody measured, sitting above everything the robot has ever had open
at once -- precisely the shape brief 255's inert floors took.

**The headroom above that 1 is derived, not chosen.** A glance can only be
re-armed for a label once that label has been out of the room longer than
`brain.social.moment.VIEW_NEW_AFTER_S` (10,578.2 s, itself the all-time p90
of the room leave-to-return gap, n 1,037 over 42 days, results 277 s0.3.3).
So a day of looking at one label produces

```
86,400 / 10,578.2 = 8.168  ->  8 whole gaps  ->  8 + 1 = 9 arms
```

**and the arms are the gaps PLUS ONE**: the first arm costs no gap. `8` is
the fencepost error, and `test_the_glance_cap_is_sized_from_the_census_that_
was_taken` recomputes the whole derivation from the live `VIEW_NEW_AFTER_S`
rather than pinning `9`, so a change to that constant that left `GLANCE_CAP`
behind is red.

**`GLANCE_CAP = 9` IS INERT TODAY AND SAYS SO.** Against 1 open glance it
archives nothing. It is a bound that exists so the glance family can never
again be paid for by a faculty arm or by a question of Ryan's -- not a trim
of a live backlog, which decision 113 forbids anyway. An inert floor
announces itself, so `decay_curiosities` now writes **`open_by_budget`** (the
four budgets' open counts after the overflow, counts only, never a key) onto
every `curiosity.decay` ledger row: the pass at which this cap first bites is
a read of that series rather than a surprise. `test_the_glance_cap_is_inert_
on_the_measured_population_and_says_so` drives both halves.

## 13. What the code does now

* **A fourth budget.** `residents.BUDGET_CAPS` names all four once --
  `ephemeral` 10, `glance` 9, `reflective` 10, `durable` 8 -- and
  `residents.curiosity_budget(key, row)` is the **ONE owner** of which budget
  a row is in. `curiosity.decay_curiosities` classifies each open row ONCE
  into a dict with no default (an unknown name is a `KeyError`, not a
  silently unbudgeted row) and `residents.drop_curiosity` reads the same
  function for its ledger row, so the enforcer and the record cannot say
  different words. Before this there were two spellings and they agreed only
  as long as nobody added a budget.
* **`REFLECTIVE_CAP` stays 10** and is again loom 4 + reverie 3 +
  preoccupation 2 with one spare, asserted in two files.
* **`is_glance`** mirrors `is_arm`: the writer's `kind` first (`GLANCE_KINDS`,
  a subset of `ARM_KINDS`), the key prefix (`GLANCE_PREFIXES`, a subset of
  `ARM_PREFIXES`) only as the same dated fallback. Both subset relations are
  asserted, so every glance is an arm and the reflective budget is the arms
  that are not glances. The 26 archived, 5 resolved and 1 open `view.*` rows
  on the live store need no rewriting to be budgeted right.
* **A glance is shed by AGE, not by salience.** `curiosity_keep_rank` returns
  salience for three budgets and the row's `first_seen` for the glance
  budget: a glance is about novelty, so the one open longest has most stopped
  being news. The stamp is `first_seen` and never `updated_at` or
  `last_decay_ts`, both of which every 300 s pass bumps on every open row --
  284's third finding, asserted directly by
  `test_the_rank_never_reads_a_stamp_the_decay_pass_itself_bumps`.
* **The `curiosity.drop` ledger `budget` field steps a second time.** 289
  moved a glance's drop from `durable` to `reflective`; this moves it to
  `glance`. The field's meaning is unchanged and its POPULATION steps here,
  exactly as 289 s5 recorded the first cut.
* **289's `test_the_reflective_budget_has_one_slot_of_designed_headroom` is
  re-aimed** rather than deleted: the same fixture that used to lose two
  faculty arms to three glances now loses none, and the arithmetic it
  measured is still asserted in it.

### 13.1 Found on the way: a fourth budget's drops read `other`

`residents.drop_kind` folds an overflow sentence (`over the glance budget
(9)`) to a series name, and it did so off a **hand-written tuple of three
budget names** beside `BUDGET_CAPS`. The fourth budget fell straight through
it to `"other"`. A cap whose overflow is recorded as `other` is a cap nobody
can see being reached, which is the 2026-10-15 fault task 190 exists for. It
now iterates `BUDGET_CAPS`. **It was found by the re-aimed 289 arm, which
asserted the `kind` and not only the `budget` field -- not by reading the
function**; a re-aim that had only updated the one word it came for would
have shipped the gap.

## 14. The arms, and the pre-fix drive

11 new arms in `tests/rules/test_295_a_glance_has_its_own_budget.py` (32 to
43) and three re-aimed in `tests/rules/test_289_*`; 61 arms across the two
files. Three mutations, each a single change, the unmutated file run first,
each restored and verified **byte-identical by sha256** with `__pycache__`
dropped either side. The tool is `bench/295/gx10-2/step2-mutate.py` and its
output `bench/295/gx10-2/step2-mutations.txt`.

| mutation | what it restores | red |
|---|---|---|
| **M3** -- the glance branch removed from `curiosity_budget` | the pre-step-2 BUDGET READING: a glance is reflective | **10 of 61** |
| **M4** -- `curiosity_keep_rank` returns salience for every budget | the pre-step-2 OVERFLOW ORDER: salience, not age | **4 of 61** |
| **M5** -- `drop_kind`'s hand-written three-name tuple | 13.1's defect | **2 of 61** |

**12 distinct arms are red on at least one pre-step-2 shape and 49 are green
on all three as controls.** The three mutations disagree, which is the point:
`test_the_rank_never_reads_a_stamp_the_decay_pass_itself_bumps` is red only
under M4, `test_every_budget_overflow_folds_to_its_own_drop_kind` only under
M5, and the seven budget-reading arms only under M3. A single mutation would
have called two of them controls.

### 14.1 The console did not move, and that is a decision

Step 2 changes nothing on the console. The census still buckets
`view.object.` and `view.activity.` apart (284, what Ryan asked for) and the
card still shows the kind off the row's own field. A budget NAME is not a
thing the console shows at all -- it surfaces only on the `curiosity.drop`
ledger row, which is a record and not a view -- so a landing that had added a
fifth bucket would have been a second speller for a distinction he never
asked to see. The bridge arm holding the display table and the membership
test equal is unchanged and green. Audit rows **6.2 and 11 both moved in this
push**; 11's says exactly this.

## 15. The receipt, the push, and my own faults

`gates295b`, armed detached at 2026-10-29T15:08:17Z (this box's clock, UTC;
gx10-2 is America/Vancouver and the local time was 08:08 PDT), through the
chain the brief names, with a per-run archive directory so `four_gates.sh`
could not exit 93 on a non-empty one:

```
tools/arm_watcher.sh --task 295 --unit gates295b --ceiling derive \
  --workdir /home/ryan/build/wt-269 -- \
  /home/ryan/build/wt-269/tools/window_receipt.sh /home/ryan/build/wt-269 \
  /home/ryan/bench-archive/295/gates295b 90
```

* **MODE LIGHT, the classifier's** (`tools/receipt_mode.py`, rc=0), reason
  quoted verbatim: *"LIGHT: no perception path, no replay-marked test, no
  shared test infrastructure, and nothing collected only by test-overlay"*,
  span **8 paths** over `origin/main..HEAD`. No mode was named before arming;
  the announcement carried the classifier's once the unit was up.
* **HEAD `c1a6e41357ed32091087675c36e7433699b5295c`, TREE
  `1ae94b4c4698cd0e11a983062f9b76987667fa76`**, `dirty-lines-before 0`,
  `dirty-lines-after 0`, `import-site: 4 of 4 resolved inside` the worktree.
* `make precheck` certified that tree first and was **green on the first
  run**; `--no-precheck` was not used. Ceiling **DERIVED 6087 s** from three
  FULL receipts (longest 4868).
* **sum-of-exits 0 over 2 gates: lint 0, test 0.** `ActiveState=inactive`,
  `SubState=dead`, after 680 s.
* **10,833 passed, 15 skipped, 17 deselected, 1 xfailed** in 682 s.
  **RECONCILED AGAINST THE RIGHT RECEIPT:** step 1's `gates295a` read 10,764,
  but its base predates 283, 293, 294, 296 and 297, so that difference is not
  this landing's. The receipt immediately before mine on this box's line is
  **`gates293b` at `ed154ca2`, 10,822 passed**, and **10,833 - 10,822 = +11 is
  exactly this landing's new arms** -- no existing arm was deleted and none
  stopped collecting, although three changed what they assert. Per file, from
  the gate's own per-file invocations: `test_289_*` **18 passed** (unchanged in
  count, three re-aimed), `test_295_*` **43 passed** (32 to 43). The
  15 skips are the same set step 1 recorded in s10 and are unchanged; the
  replay set (6 of 10,865) is **collected and not run** because LIGHT stops
  nothing, which the receipt prints with its reason.
* **The census is clean at every sampling**: `foreign=0` before lint, after
  lint, before test, twice DURING test and after test; `own-cgroup` 0, 0, 0,
  0, **2**, 0 across those six reads, with **MIDGATE PASS** naming this
  receipt's own two pytest pids -- so the bracket zeros are readings and not
  arithmetic. `unreadable=0` throughout.
* **No Tier A outage**: a LIGHT span stops nothing, so the window cost is
  **NOT ZERO -- not measured**, because nothing was taken away. `nvrm-in-window
  0` against 2,455 kernel lines since boot by the same `--since` mechanism.
* The hold line went to BOTH sessions by bridge id, one line each, **after**
  the unit was armed and the take ref was on origin: tree
  `1ae94b4c…`, MODE LIGHT, due 2026-10-29T16:49:44Z, OWNS gx10-2's decision
  service, STT and TTS. The take ref was
  `refs/push-take/receipt-gx10-2-1793292704` and it was released by this box's
  own push, not by expiry.
* **ORIGIN MOVED BEFORE THE ARM, NOT INSIDE THE WINDOW.** The brief handed
  `ed154ca2`; by commit time `origin/main` was **`9483c1ef`** (one commit, the
  planning session's, `docs/CURRENT.md` and the handoff -- **no code path**,
  read from `git diff --name-only` rather than assumed). The branch was
  rebased onto it and the new CURRENT's gx10-2 queue re-read: 295 step 2 is
  now item 1 and the scope is unchanged. Origin did not move inside the
  window, so the docs-union route was not needed.
* **Pushed as soon as the receipt was green, before this section was written**
  (`tools/push_gate.sh --push 1ae94b4c…`), base `9483c1ef`: **ON ORIGIN
  `c1a6e41357ed32091087675c36e7433699b5295c`, tree
  `1ae94b4c4698cd0e11a983062f9b76987667fa76`, 2026-10-29T15:20:32Z** --
  byte-identical to the receipted tree. `git merge-base --is-ancestor
  c1a6e413 origin/main` run after a fetch at **15:20:46Z by the session
  quoting it**, and `git ls-remote origin 'refs/push-take/*'` empty in the
  same call.
* **I did not trust the unit's `Result=success`.** At 15:11Z `systemctl show`
  read `Result=success ExecMainStatus=0` while `SubState=running` -- the
  default on a unit that has not exited, exactly CLAUDE.md's warning. The
  verdict was taken from `receipt.txt`'s own `sum-of-exits` line and from
  `ActiveState=inactive`, and the waiter had a 2,400 s ceiling and exited on
  every non-active state.

Copies under `bench/295/gx10-2/`, flat and task-prefixed on purpose (289
s8.1: `push_gate.sh`'s read-dependency scan refuses a tracked file whose
basename is one the tooling opens):

```
29c81e306923edfd016ab168b6dee70f92f0289147a6610f5637f8eb4db02211  gates295b-receipt.txt
9e7f41d12f2a34909bc8992fae19d2580cefc55595a3e1099dee2b6d3a2adce2  gates295b-lint.log
b6571e45f1998c98c091f128db6e6614ef65dd62bcdb7f5f931ebed5615551a3  gates295b-test.log
26893d3a9ee7ba8c065d904fa76b74c22fcfdde63f67e5acbaa3ad140e444148  gates295b-midgate-census.txt
3d5f17cf87f3b65a5a6f039a7aeecc32a46b5dafbf5c40907a882910b535bb8f  gates295b-arm_watcher.log
```

### 15.1 My own faults in step 2

1. **My first `curiosity_keep_rank` was a precedence trap I had to re-read to
   be sure of.** `return epoch(...) or 0.0 if row is not None else 0.0` parses
   as `(epoch(...) or 0.0) if row is not None else 0.0`, which is what I
   meant -- but I could not tell that from the line, which means no later
   reader could either. Rewritten as two statements with an explicit `None`
   check.
2. **I broke `__all__`'s sort order inserting ten names and ruff caught it,
   not me.** The list is ASCII-sorted and I appended a block after
   `ARM_KINDS`; the fix was to re-sort the whole list in one pass. Same shape
   as step 1's fault 5: a mechanical insertion that cannot see the
   constraint the file is under.
3. **I nearly shipped `drop_kind` with a hand-written tuple of three budget
   names.** It was not in the brief, not in the diff I set out to write, and
   the fourth budget's drops read `other` -- a cap nobody can see being
   reached. It was found by the 289 arm I re-aimed asserting the `kind` and
   not only the `budget` field. A re-aim that had updated the one word it came
   for would have shipped the gap, and the general lesson is that a re-aimed
   arm should be made to assert MORE than the clause that forced the re-aim.
4. **I added dates in prose to the 295 test file's docstrings, under a module
   docstring that claims there is no date literal in the file.** They were
   docstring text and no clock could reach them, but the claim at the top of
   the file is absolute and a reader would have had to check. Both removed and
   replaced by the incident reference; `grep -c '20[0-9][0-9]-[0-9]'` on that
   file is 0.
5. **A non-finding, recorded because its absence is evidence.** The brief said
   that if the two census readings 313 s apart disagreed about anything I
   depend on, the disagreement was the finding. They do not: `diff` over the
   two sample files below their stamps is empty, which I checked rather than
   taking from the prose. The agreement is what licenses sizing a cap from a
   single number.

### 15.2 Owed, and not done here

* The glance cap is **inert at today's load** and nothing in this landing can
  say when it stops being. `open_by_budget` on the `curiosity.decay` ledger
  row is the instrument; **the first read of that field is gx10-1's**, after
  the restart that puts this code in force, and it is owed as a rider.
* A change here is in force by the **RESTART** (this is `brain/` and `mind/`
  code, not `tools/` or the Makefile), so nothing above is live yet.

## 16. STEP 2 IS IN FORCE (gx10-1, 2026-10-29 17:24:00.822Z), and the first read of `open_by_budget` is here

Author: gx10-1's session. The restart's own facts — the span, the quiet gate,
the `.pyc` readings, the `.pth` census, the pids and the boot's first rows —
are in **results 293 section 23**, because ONE restart published this and
293's album leg together. This section owns step 2's own first row.

### 16.1 The rider section 15 left owed, paid

Section 15's last bullet: "`open_by_budget` on the `curiosity.decay` ledger
row is the instrument; **the first read of that field is gx10-1's**, after the
restart that puts this code in force". Here it is.

The brain child **3952667** started 17:23:58 UTC, `brain_started`
17:23:59.493Z. `mind_curiosity_decay` is a 300 s job
(`brain/mind_loop/reflective.py`, `DECAY_JOB`), and its first pass on the new
child landed at **2026-10-29T17:28:59.748Z** — 5 m 0 s after the child's first
row, exactly one cadence:

```
source='memory'  $.event='curiosity.decay'  writer='mind.curiosity'
ts              2026-10-29T17:28:59.748Z
open_by_budget  {"ephemeral":7,"glance":1,"reflective":7,"durable":7}
open_before 22   open_after 22   over_cap 0   archived {}
kind_source     {"field":1,"absent":21,"unreadable":0}
```

### 16.2 Why this row, and not the `.pyc`, is what proves the cap live

A fresh `.pyc` proves the module was re-imported; it does not prove a constant
reached the quantity it governs. This row does, three ways, and each is a
BEFORE/AFTER pair rather than a reading on its own:

1. **The fourth budget EXISTS in the output.** `open_by_budget` has a
   `glance` key. Only step 2's `BUDGET_CAPS` has four entries, so a row
   carrying `glance` could not have been written by the previous child.
2. **The field ARRIVED at this restart, and the control says so.** All-time
   count of `curiosity.decay` rows with a non-null `$.open_by_budget`:
   **1** — this one. The last row before the restart,
   **2026-10-29T17:21:22.982Z**, has `json_type(json,'$.open_by_budget')`
   **NULL** against the same `open_before` of 22. Same population, same pass
   shape, field absent then and present now: an instrument ARRIVING, filed as
   such, not a quantity that moved.
3. **The partition holds on live data.** 7 + 1 + 7 + 7 = **22** = `open_before`
   = `open_after`. The "a partition, not four filters" property section 13
   asserts in the test file is now asserted on the robot's own 22 open rows.

### 16.3 The cap is LIVE and INERT, and that is the predicted reading

`GLANCE_CAP = 9` (`mind/src/mind/residents.py:340`; `BUDGET_CAPS` reads
`{'ephemeral': 10, 'glance': 9, 'reflective': 10, 'durable': 8}`). The live
glance population is **1**. So `over_cap` is 0 and `archived` is `{}`: the cap
**archived nothing on its first pass**, which is what results 289 part 4's
census (32 `curiosity.view.*` rows, 26 archived, 5 resolved, **1 OPEN**)
predicted and what section 12 sized the cap from. An inert bound announcing
itself every 300 s is the whole point of task 190's lesson: the pass at which
the glance budget first bites is now a read of this series and not a surprise.

**What would change this number**: more than 9 glances open at once, which at
284's `VIEW_NEW_AFTER_S` needs a day of looking with few resolutions. Nothing
in this landing can say when.

### 16.4 A rider this row hands the brief that removes the fallback

`kind_source` reads **`{"field":1,"absent":21,"unreadable":0}`**: of the 22
open curiosity rows, **21 have no `kind` key at all** and are being carried by
step 1's dated prefix fallback; **1** has the field. `unreadable` is 0, so no
writer is emitting a word nobody owns. Step 1's own words — the fallback goes
"once the census says no such row is live" — now have a number to watch, and
it is 21, not 0. The fallback cannot go yet.

### 16.5 A premise in my own brief that I had to correct on the record

My instructions called `GLANCE_CAP` **"a perception-side cap"** and asked that
perception's new child be confirmed by its own `tick_started` for that reason.
The confirmation was done and it holds (`tick_started`
**2026-10-29T17:24:04.230Z**, child **3952853**) — a perception restart is
done when its new child's own row exists, and the brain's restart is never
evidence about it. But **the cap is BRAIN-side, not perception-side**:

* `GLANCE_CAP` lives in `mind/src/mind/residents.py` and is read in
  `mind/src/mind/curiosity.py`.
* **No module under `perception/src/` imports `mind`** — the only hits for the
  word are prose in docstrings (`persons_store.py`, `gist.py`, `persons.py`,
  `room.py`), and `perception/pyproject.toml` declares `dependencies = []`.
* The **only** production caller of `decay_curiosities` is
  `brain/src/brain/mind_loop/reflective.py` (`DECAY_JOB`,
  `mind_curiosity_decay`, 300 s). Every other hit is `tests/`, `bench/`,
  `tools/arm_expiry_repair.py` or a docstring.
* Section 15's own last bullet already said it: "this is `brain/` and `mind/`
  code". The row that proves the cap live was written by the BRAIN child
  3952667, and perception could not have written it.

Had I confirmed the cap off perception's `tick_started` and stopped there, I
would have published a true sentence about a subject nobody asked about.
