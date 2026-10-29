# 289: the robot's own glances are arms, not durable questions

Box: **gx10-2** (code only; the publish is gx10-1's next gated restart).
Brief: `docs/tasks/289-the-robots-own-glances-are-arms.md`, planning session,
2026-10-26 03:22Z, from results 284's 5.1 part. Worker: the gx10-2 subagent,
2026-10-28. Serves `docs/architecture/personality.md` sections 6.2 (curiosity)
and 11 (the console's per-faculty views); **both audit rows moved in this
push** — section 7 below says what each now claims.

Code is cited **by symbol**, not by `file:line`: every file this landing
touches is under concurrent edit across the three sessions, and a line number
written before the rebase is a guess (CLAUDE.md, 2026-10-22).

---

## 1. Premises, re-read against origin before anything was built

`git fetch origin && git rebase origin/main` from `/home/ryan/build/wt-269`
(branch `wt/281-names`) at the start of this task. **Origin had moved past
what the brief's hand-off said**: the brief's prompt named `879e101f1` "or
later" and `origin/main` was at **`b326367e6`** ("293 built on gx10-2 … 290
amended"), one commit further on. The rebase was clean, the tree clean at
both ends of the read, and nothing below was read from the pre-rebase tree.

| premise | where it was re-read | verdict |
|---|---|---|
| `residents.ARM_PREFIXES` holds only the three mind prefixes | `mind/src/mind/residents.py`, the assignment | TRUE: `("loom-", "reverie-", "preoccupation-")` |
| `is_arm(key)` is `body.startswith(ARM_PREFIXES)` | `residents.is_arm` | TRUE, with `CURIOSITY_PREFIX` stripped first |
| `decay_curiosities` uses it for the reflective/durable split | `mind/src/mind/curiosity.py`, `decay_curiosities`' `budgets` dict | TRUE, and it reads `is_arm` **twice**, once per budget |
| the glance key is `view.<why>.<subject>` | `brain/src/brain/social/moment.py`, `Moment._note_view` | TRUE: `arm_id = f"view.{why}.{re.sub(...)}"`, written by `residents.arm_curiosity` |
| a glance row is not ephemeral | `residents.arm_curiosity`, which writes `"ephemeral": False` unconditionally | TRUE — so these rows really were in the **durable** budget and not the ephemeral one |
| the caps | `residents.ACTIVE_CAP` 8, `REFLECTIVE_CAP` 10, `EPHEMERAL_CAP` 10 | TRUE, and pinned by `tests/rules/test_mind_curiosity.py` and `test_mind_residents.py` |
| 25 `view.object` and 7 `view.activity` rows live | results 284 / 277 s0.1.1 (gx10-1's count; **not re-measured here**, this box has no store) | carried forward as 284's figure, dated to 284 |

The brief's premise is therefore confirmed in full, and one thing it did not
say is now on the record: the durable cap those 32 rows were competing for is
**8**, so a glance backlog four times the cap was sitting on top of his own
questions.

---

## 2. Step 1: every reader of `is_arm` and `ARM_PREFIXES`, by AST

Sites by AST, values by import. The walk covered all four production source
roots (`brain/src`, `perception/src`, `mind/src`, `body/src`) plus `tests/`
and `tools/`, matching `ast.Name`, `ast.Attribute`, `ast.ImportFrom` and
string constants of either name. **11 occurrences in the repo; 4 of them are
reads in production.** The denominator comes first: the walk reaches the
owner's own read of the tuple, so it is reading something.

| # | site (by symbol) | what it reads | branch it drives | does this landing move it? |
|---|---|---|---|---|
| 1 | `mind.residents.is_arm` | `ARM_PREFIXES` | the membership test itself — the one owner | **yes**, by definition |
| 2 | `mind.curiosity.decay_curiosities`, `budgets["reflective"]` | `is_arm` | keep the top `REFLECTIVE_CAP` (10) by salience, abandon the rest | **yes**: a `view.*` row now enters here |
| 3 | `mind.curiosity.decay_curiosities`, `budgets["durable"]` | `is_arm` | keep the top `ACTIVE_CAP` (8) by salience, abandon the rest | **yes**: a `view.*` row now leaves here |
| 4 | `mind.residents.drop_curiosity` | `is_arm` | the `curiosity.drop` ledger row's `budget` field (`reflective` / `durable` / `ephemeral`) | **yes**: a dropped glance is now recorded as `reflective` |
| — | `mind.residents.__all__` | the two names as strings | the export surface | no |
| 5 | `tests/rules/test_mind_replay.py::test_the_arm_is_banked_and_never_becomes_a_curiosity` | `residents.ARM_PREFIXES` | asserts `"replay-" not in "".join(ARM_PREFIXES)` | no: `view.` contains no `replay-`; **re-run by hand, green** |
| 6 | `tests/rules/test_mind_residents.py::test_the_three_budgets_are_separate` | `residents.is_arm` ×2 | the 8/10/10 shape over `d*`, `loom-*`, `e*` keys | no: it seeds no view key; **re-run by hand, green** |

**No decay RATE reads the arm class.** `curiosity.effective_salience` picks
its half-life from `row["ephemeral"]` alone (`EPHEMERAL_HALFLIFE_S` against
`SALIENCE_HALFLIFE_D`), so a row's decay curve is unchanged by this landing;
only which cap it is sorted against changes. The brief named "any decay rate"
as a site to read and the answer is that there is none.

**No renderer and no console grouping reads it either**, and that is the
subtle half. `brain/console/domain_views.py` classifies with its OWN table,
`CURIOSITY_BUCKETS`, which 284 extended with `view.object.` and
`view.activity.`; `console/index.html` draws from the route's answer and
contains neither the word `reflective` nor `durable`. So the console was
already calling a glance a glance while the mind was calling it a durable
question — two spellings of one fact, which is how this family goes wrong.
Section 3 closes that with a bridge arm instead of leaving it to prose.

**`tools/arm_expiry_repair.py` is not a reader.** Its `specs()` is built from
the faculty `Spec`s that carry a TTL, not from `ARM_PREFIXES`, and
`_note_view` passes no `expires_in_s`, so glance arms have no `expires_at`
and the repair tool neither sees nor sweeps them. Unchanged by this landing.

---

## 3. Step 2: what was built

| path | change |
|---|---|
| `mind/src/mind/residents.py` | `ARM_PREFIXES` gains `"view."`; its comment rewritten — the tuple is now the MEMBERSHIP test, not a list of mind faculties, and it records the dot argument and 289's ruling |
| `mind/src/mind/curiosity.py` | **unchanged**: both budget sites read the owner, which is the whole point of there being one |
| `brain/src/brain/console/domain_views.py` | the `CURIOSITY_BUCKETS` header comment, and the two served `reason` strings for `belief` and `replay`, restated as membership (see below) |
| `mind/src/mind/loom.py` | the module docstring's arm-cap paragraph: the `REFLECTIVE_CAP` of ten is no longer shared by three faculties alone, with the headroom arithmetic and a pointer to the arm that measures it |
| `docs/contracts/console-api.md` | the census bucket list now names 284's two glance families (it never had), and the writer-less buckets' sentence is membership, not a count |
| `tests/rules/test_289_the_robots_own_glances_are_arms.py` | new, **18 arms**: 6 red on the pre-fix code, 12 green as controls |
| `tests/contract/test_console_curiosity_census.py` | `test_a_prefix_with_no_writer_answers_null_and_the_reason`'s docstring amended with the reason at the site |
| `docs/architecture/personality.md` | audit rows **6.2** and **11** moved |

### 3.1 The prose that this landing made false, and how it was closed

Three places said `residents.ARM_PREFIXES` **holds three** — a true sentence
about `belief-` and `replay-` that becomes a false sentence about a third
prefix the instant one is added. Two of them are **served over the API** as
the `reason` a writer-less bucket gives for answering `n: null`:

> `"nothing writes this prefix: `residents.ARM_PREFIXES` holds three and its
> comment says belief never arms a curiosity; `belief.py` calls
> `arm_curiosity` zero times"`

Each now says the tuple **does not hold** `belief-` / `replay-`. The claim
these buckets actually rest on is absence of membership, and the membership
form cannot go stale when a fourth prefix arrives. The same edit was made to
`docs/contracts/console-api.md` and to the census test's docstring, and the
contract's bucket list — which had never been updated for 284 — now names
`view.object.` and `view.activity.` beside the three mind prefixes.

Prose is not the instrument, so the claim is also an assertion now:
`test_every_console_bucket_agrees_with_the_budget_class` drives every row of
`CURIOSITY_BUCKETS` through the imported `residents.is_arm` and asserts a
bucket with an arm site is an arm and a bucket with no writer is not. It is
red on the pre-fix code on both view buckets. That is the "one owner both
import" rule applied across the two grains: the console's buckets are the
display granularity Ryan reads (`view.object.` apart from `view.activity.`),
`ARM_PREFIXES`' `view.` is the budget class both fall into, and the arm holds
them equal in the direction that matters.

Two dated results rows carry the old sentence — `docs/results/112-…md` and
`docs/results/284-…md` 5.1. **Neither is rewritten**: a dated results row a
later landing falsified is the planning session's to annotate with a
SUPERSEDED note, not a worker's to edit.

---

## 4. Step 3: the live rows, and the census that is owed

Nothing was deleted, moved or re-keyed. The decay runs on the existing rows
as it would on any arm from the next 300 s tick after the publish, which is
the brief's instruction and matches decision 113 (284 left the same 32 rows
untouched).

**This box has no store and must never have one**, so the census is gx10-1's
line at publish. It is written here so it is run rather than described, and
it is to be taken **twice, at least `DECAY_EVERY_S` (300 s) apart**, because
`decay_curiosities` rewrites every open row every pass: one sample cannot
tell a stable population from a churning one, which is exactly the fault
results 292 s8.3 records (a socket count read as 430, then 116, then CHURN
once somebody sampled more than once). Read-only, counts by PREFIX only,
never a key:

```sql
-- control FIRST: the accessor is reading objects, not strings
SELECT json_type(json) AS t, COUNT(*) FROM state
 WHERE key >= 'curiosity.' AND key < 'curiosity/' GROUP BY t;

-- the unbounded total beside the windowed one, so a zero has a denominator
SELECT COUNT(*) AS all_curiosity_rows FROM state
 WHERE key >= 'curiosity.' AND key < 'curiosity/';

-- the three budgets, by prefix. `substr(key,11)` is the body
-- (`curiosity.` is ten characters); the range form is the one that uses
-- the unique index on `state.key` (`arm_expiry_repair.key_range`).
SELECT CASE
         WHEN json_extract(json,'$.ephemeral') IN (1,'true') THEN 'ephemeral'
         WHEN substr(key,11) LIKE 'loom-%'
           OR substr(key,11) LIKE 'reverie-%'
           OR substr(key,11) LIKE 'preoccupation-%'
           OR substr(key,11) LIKE 'view.%'          -- 289 adds this line
         THEN 'reflective'
         ELSE 'durable' END                                   AS budget,
       CASE
         WHEN substr(key,11) LIKE 'loom-%'           THEN 'loom-'
         WHEN substr(key,11) LIKE 'reverie-%'        THEN 'reverie-'
         WHEN substr(key,11) LIKE 'preoccupation-%'  THEN 'preoccupation-'
         WHEN substr(key,11) LIKE 'view.object.%'    THEN 'view.object.'
         WHEN substr(key,11) LIKE 'view.activity.%'  THEN 'view.activity.'
         WHEN substr(key,11) LIKE 'view.%'           THEN 'view.<other>'
         ELSE '(plain)' END                                   AS prefix,
       COUNT(*) AS n
  FROM state
 WHERE key >= 'curiosity.' AND key < 'curiosity/'
   AND COALESCE(json_extract(json,'$.status'),'open')
       NOT IN ('archived','abandoned','resolved')
 GROUP BY budget, prefix
 ORDER BY budget, prefix;
```

Drop the `view.%` line from the first `CASE` to get the **before** picture
from the same sample, so the before/after is one read of one population and
not two reads of two. Three states are expected where there are three
budgets; a budget that returns no rows is reported **absent**, not zero,
against the unbounded total above it.

The figure this landing predicts, from 284's count and today's caps: the
durable budget sheds **32** rows to the reflective budget, taking it from a
population competing for 8 slots down to his questions alone, and the
reflective budget goes from at most 9 designed arms to 9 + the open glances
against 10 slots. Section 6 is what that second number means.

---

## 5. The `curiosity.drop` series steps here, and the field is not renamed

`residents.drop_curiosity` writes `"budget": ("ephemeral" if … else
"reflective" if is_arm(key) else "durable")` on every `curiosity.drop` ledger
row. After this landing an overflowing glance is recorded as `reflective`
and its kind as `over_cap:reflective`; before it, the same row read
`durable` / `over_cap:durable` (seen directly — the pre-fix run in section 8
printed `'kind': 'over_cap:durable'` for a glance).

The field is **not** renamed or versioned, and the reason is on the record
rather than assumed: CLAUDE.md's rule is that a counter whose MEANING changes
is renamed, and `budget` still means "which budget this row was in". What
changed is the **membership of a budget**, which is the task. A reader of the
series across this landing sees a step, so the step is dated here and in the
6.2 audit row, and the baseline is 284's 25 + 7 plus the census in section 4.
`tests/rules/test_289_…::test_the_drop_row_calls_a_dropped_glance_reflective`
pins it and is red pre-fix.

---

## 6. What the building found that the brief did not predict

### 6.1 The reflective budget was designed with exactly one spare slot

`REFLECTIVE_CAP` is **10**, set 2026-07-03 after "26 arms went straight to
archived". The three faculties that feed it cap themselves: `loom.ARM_CAP` 4,
`reverie.ARM_CAP` 3, and preoccupation's "cap by construction"
`MAX_ALIVE` 2 — **9**. So the budget this brief moves the glances into has
**one slot of headroom**, and 284 counted 32 open glance rows.

The arithmetic is read, not assumed:
`test_the_reflective_budget_has_one_slot_of_designed_headroom` asserts the
three caps and the difference, then drives `decay_curiosities` with the three
faculties at their caps and three glances above them, and **two faculty arms
are archived**. It is red on the pre-fix code, where the glances go durable
instead and no faculty arm moves.

This is a measurement and not a ruling. The brief authorises `view.` joining
`ARM_PREFIXES`; it does not authorise changing a cap, and a cap literal must
be justified from a measurement rather than chosen because it looked
reasonable. **Routed to the planning session**: whether a budget sized for
nine deliberate arms is the right home for an unbounded stream of glances, or
whether the glances want a fourth budget of their own, is a design question
with Ryan's name on it. The eviction direction is not obviously wrong — a
glance the robot keeps returning to may well deserve the slot more than a
loom arm minted once and never touched — but nobody has decided it, and
before this landing nobody could, because the glances were not in the budget
at all.

### 6.2 A two-word question of his CAN collide with a hyphenated prefix

`tests/contract/test_console_curiosity_census.py` argues that the hyphen is
what keeps `curiosity.looming-deadlines` out of the loom bucket. That holds
for one word. `residents.curiosity_key` slugifies through `common.slug`,
which maps every non-alphanumeric to a space and **joins the words on
hyphens** — so a question whose first word is a faculty name supplies the
hyphen itself:

| he asks | key | `is_arm` |
|---|---|---|
| `loom weaving` | `curiosity.loom-weaving` | **True** |
| `reverie music` | `curiosity.reverie-music` | **True** |
| `preoccupation again` | `curiosity.preoccupation-again` | **True** |

Such a question has read as that faculty's arm — in the reflective budget, in
the console's census bucket and in `live_arms` against the faculty's own
cap — since the prefixes were introduced. **289 did not create this and does
not fix it**; it was found because the collision guard this brief's test file
needed was written as a question about all four prefixes rather than only the
new one, and it failed on the three old ones. It is asserted in
`test_a_two_word_question_CAN_collide_with_a_hyphenated_prefix` so the shape
is known rather than surprising, and **routed to the planning session**.

It is also the argument FOR the shape 289 adds: `view.` carries a DOT, `slug`
cannot produce one, and the glance family is therefore the one arm family
that is unreachable from anything Ryan can say. That half is pinned by
`test_no_question_he_asks_can_slug_into_the_view_family`.

### 6.3 The reader census is now an arm, not a list in a results file

Step 1's census would be stale the first time a fifth reader of the arm class
arrived. `test_the_readers_of_the_arm_class_are_the_three_this_brief_read`
re-runs the AST walk over all four production source roots and asserts the
exact `(file, function, name)` set **and the per-site read count**, because
`decay_curiosities` reads `is_arm` twice and a census that folded the two
budgets into one site would have lost the durable half. It asserts the
owner's own read is found first, so a walk that reached nothing cannot pass
by matching an empty set against an empty set.
`test_no_module_spells_an_arm_prefix_beside_the_owner` refuses a second copy
of the tuple anywhere in production source.

---

## 7. `docs/architecture/personality.md`: the rows that moved

Both rows the brief names were moved in this push; the planning session owns
the prose and a worker moves the rows.

* **Row 6.2 (curiosity)** — appended: 289 in the tree, not yet live; the
  three readers and what each now does; the `curiosity.drop` `budget`
  population step; the dot argument and the hyphen collision of 6.2 above;
  the one-slot headroom measurement with the cap question routed to planning;
  six arms red pre-fix and twelve green; the live rows untouched with the
  census owed from gx10-1.
* **Row 11 (the console's per-faculty views)** — appended: the two
  writer-less census buckets, the contract's bucket list and the census
  test's docstring now state membership rather than "holds three", and the
  bridge arm asserts the table against the imported tuple.

No faculty was dropped and no row's status word changed: both remain LIVE for
what is published, with 289 marked in-tree and not yet live, exactly as 284
sits in the same two rows.

---

## 8. The gates

Nothing else ran against this tree while the receipt window was open. Before
arming, these were hand-run (a hand-run suite is never quoted as a gate; it
is recorded here because a landing touching a test's subject runs that set by
hand):

* `tests/rules/test_289_…` — **18 passed**.
* The pre-fix drive: `ARM_PREFIXES` reverted to the three-prefix tuple by a
  single `sed` on the assignment, nothing else changed, the file restored and
  re-read afterwards. **6 failed, 12 passed** — the six being
  `test_the_writer_spells_a_dot_and_is_arm_now_knows_it`,
  `test_a_glance_no_longer_falls_out_of_the_durable_budget`,
  `test_the_drop_row_calls_a_dropped_glance_reflective`,
  `test_every_console_bucket_agrees_with_the_budget_class`,
  `test_the_reflective_budget_has_one_slot_of_designed_headroom` and
  `test_the_arm_class_and_the_faculty_specs_still_agree`. Every arm whose
  branch section 2 says this landing moves is among them; every control is
  among the twelve.
* The affected suites, together: `test_mind_residents`, `test_mind_curiosity`,
  `test_mind_replay`, `test_mind_loom`, `test_mind_reverie`,
  `test_mind_preoccupation`, `test_console_curiosity_census`,
  `test_console_curiosity_items`, both 284 files, `test_console_api`,
  `test_arm_expiry_repair` — **423 passed**.

The receipt itself is section 8.1. No tool under `tools/` was changed, so no
tool's own test file was owed.

### 8.1 The receipt

`gates289`, armed 2026-10-29T03:15:56Z (this box's clock, UTC; gx10-2 is
America/Vancouver and the local date was 2026-10-28), through the chain the
brief names:

```
tools/arm_watcher.sh --task 289 --unit gates289 --ceiling derive \
  --workdir /home/ryan/build/wt-269 -- \
  /home/ryan/build/wt-269/tools/window_receipt.sh /home/ryan/build/wt-269 \
  /home/ryan/bench-archive/289/gates289a 90
```

* **MODE LIGHT**, the classifier's (`tools/receipt_mode.py`, rc=0), reason
  quoted verbatim as the brief requires: *"LIGHT: no perception path, no
  replay-marked test, no shared test infrastructure, and nothing collected
  only by test-overlay"*, span 8 paths over `origin/main..HEAD`. No mode was
  named before arming. The wrapper and the receipt header agree.
* **HEAD `6321abb9819a19296ae6d15b8f1a4df0f05245ed`, TREE
  `285b7ce184c379765e43e3f2a0f494b9acbec1a8`**, `dirty-lines-before 0`,
  `dirty-lines-after 0`.
* `make precheck` (247) CERTIFIED that tree before the arm — lint 0, 31 files
  selected, 927 collected, pytest 0 — so the wrapper did not refuse at 98.
  It was run once, green first time, and named nothing to fix.
* **sum-of-exits 0 over 2 gates: lint 0, test 0.** `four_gates.sh` exited 0.
* **10,732 passed, 15 skipped, 17 deselected** in 681 s. The 15 skips, by
  name: 6 in `tests/replay/test_perception_gate.py` (the replay gate pins
  `~/bench-archive/31` and runs on gx10-1 — **its skip is correct and is not
  a finding**), 7 in `tests/rules/test_sev_speech_onset.py` and 2 in
  `tests/rules/test_perception_sev.py` / `test_perception_faces.py` for
  perception's `opencv-python-headless` overlay, 1 in
  `tests/test_receipt_mode.py` (no `.venv` in a worktree), 1 in
  `tests/rules/test_align_head_candidate.py` (no snapshot of
  `nvidia/Qwen3.8-Flash-Next-FP4-Local` on this box) and 1 in
  `tests/deploy/test_d9d10_records.py`. The orders gate's own invocation ran
  7 skipped / 10,758 deselected. The previous gx10-2 receipt (`gates290b`)
  read 10,714 passed; **+18 is exactly this landing's new file**, which is
  the reconciliation per file.
* **The census is clean at every sampling**, which is the point of sampling
  it more than once: `foreign=0` before lint, after lint, before test, twice
  DURING test and after test; `own-cgroup` 0, 0, 0, 0, **2**, 0 across those
  six reads. A single read would have shown either a 0 or that 2 and neither
  alone says anything; the series says the two were this receipt's own gate
  and nothing foreign ever ran against the tree.
* **No Tier A outage**: a LIGHT span stops nothing, so the restore guard was
  not armed and the window cost is **NOT ZERO — not measured**, because
  nothing was taken away. `TierA=000` is the pre-state for the whole
  receipt and is what this box reads for an engine it does not serve.
* The hold line sent to both sessions by bridge id, one line each, at arm
  time: *receipt running on tree 285b7ce1…, due 2026-10-29T04:57:25Z
  (released on this box's push, or at 2026-10-29T04:57:25Z if none), OWNS
  gx10-2: the decision service, STT, TTS.* The take ref was
  `refs/push-take/receipt-gx10-2-1793249965` and it was released by this
  box's own push, not by expiry.
* **Pushed `tools/push_gate.sh --push 285b7ce184c379765e43e3f2a0f494b9acbec1a8`**,
  base `b326367e6`: **ON ORIGIN `6321abb9819a19296ae6d15b8f1a4df0f05245ed`,
  tree `285b7ce184c379765e43e3f2a0f494b9acbec1a8`, 2026-10-29T03:28:18Z** —
  byte-identical to the receipted tree, origin unmoved inside the window, and
  `git merge-base --is-ancestor 6321abb98 origin/main` run after a fetch at
  03:28:27Z by the session quoting it. The log is
  `/home/ryan/bench-archive/289/gates289.log`, the gates under
  `/home/ryan/bench-archive/289/gates289a/`, and the copies under
  `bench/289/` with their sha256 against those originals.

**The copies are flat and task-prefixed on purpose.** The first attempt put
them at `bench/289/gates289a/receipt.txt` and the docs-only route REFUSED
(outgoing verdict 4): `tools/push_gate.sh`'s read-dependency scan matched 44
sites in `tests/test_four_gates.py` and 7 non-Python mentions in
`tools/{arm_watcher,four_gates,window_receipt}.sh` that read a file named
`receipt.txt`, `lint.log`, `midgate-census.txt` or `four_gates.stdout`, so a
tracked file with that basename is a path something reads. The refusal is
correct and the names were changed rather than the route overridden — which
is also why 290 wrote `gates290b-lint.log`. Counted as my fifth fault
(section 9).

This section itself lands in a second, docs-only commit: the receipt cannot
name its own commit's tree.

---

## 9. My own faults in this task

1. **I wrote the collision guard as an assertion before I had run it.**
   `test_no_question_he_asks_can_slug_into_an_arm_family` asserted that no
   question of his can reach ANY arm prefix, with `loom-weaving` among its
   cases as a case I expected to pass. It failed, and it was right to: I had
   reasoned about the hyphen from the census test's docstring instead of from
   `slug`'s own behaviour, and the docstring's argument is sound only for a
   single word. The finding in 6.2 exists because the test was run, not
   because I saw it. A prose qualifier is not a check.
2. **I nearly cited the three caps from the loom docstring rather than from
   the constants.** The docstring says "four live `loom-*` arms, three
   `reverie-*`" and says nothing about preoccupation's two, so the headroom
   would have come out as 3 rather than 1. `preoccupation.MAX_ALIVE` was read
   from source and the arm asserts all three against their modules.
3. **The per-site read COUNT was an afterthought.** My first version of the
   AST arm asserted a set of sites, which `decay_curiosities` satisfies with
   one entry although it reads `is_arm` twice — the durable half of the
   change would have been invisible to the census that is supposed to be its
   denominator. The counts are asserted now.
4. **I did not re-measure the 25 and the 7.** They are gx10-1's figures from
   284 and this box has no store; they are quoted with that provenance and
   the census in section 4 is the read that supersedes them. A number
   inherited across a box is not a number this box measured.
5. **I gave the receipt copies the names the tooling reads.** `bench/289/
   gates289a/receipt.txt` and its siblings collided with the basenames
   `tests/test_four_gates.py` and three shell tools open, so the docs-only
   push refused at verdict 4 and the commit had to be rebuilt with flat,
   task-prefixed names. The gate caught it; I did not, and the pattern was
   already on the record in `bench/290/gx10-2/gates290b-lint.log`.

---

## 10. Part 4's census, taken (gx10-1, 2026-10-29)

The census section 4 left as gx10-1's line at publish was **taken on brain child
`3711371`**, the child of the 2026-10-29T14:11:14.330Z batch restart, which is
its subject. Twice, **14:12:08Z and 14:17:21Z, a gap of 313 s** against the
`DECAY_EVERY_S` 300 s the section requires. Read-only, by PREFIX only. The two
samples are **identical**, so this population is stable and not churning — the
distinction the two-sample rule exists to draw.

Control: `json_type` is `object` for all **384** rows in the `curiosity.` range.
Open rows (`status NOT IN ('archived','abandoned','resolved')`), after:
durable (plain) **7**, ephemeral (plain) **6**, reflective loom- **4**,
reverie- **3**, view.object. **1**. Same sample with the `view.%` line dropped
from the first `CASE` — section 4's before picture — durable **8**,
ephemeral **6**, reflective **7**. No budget returned no rows, so none is
absent. Durable **8 → 7**, reflective **7 → 8**.

**Section 4's predicted 32 is refuted as a budget figure and correct about the
population.** There are exactly **32** `curiosity.view.*` rows in the store —
284's 32 — but **26 are archived, 5 resolved and 1 open**, and the budget
census counts open rows only. The durable budget therefore sheds **one** open
row, not 32, and the other 31 were reclassified where no budget reads them.
The reflective budget stands at **8 of 10 slots**, not the "9 designed arms
plus the open glances" section 6 reasoned from, so **section 6.1's one spare
slot is not the live picture today** — there are two.

Raw and the tool: `bench/297/gx10-1/census289.sh`,
`bench/297/gx10-1/census289-sample1.txt`, `census289-sample2.txt`. The publish
that produced the child is results 297 section 11.
