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
