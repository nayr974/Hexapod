# 284: an object the robot saw before its restart is not new

Box: gx10-2. Brief: `docs/tasks/284-an-object-the-robot-saw-before-its-restart-is-not-new.md`.
Architecture of record: `docs/architecture/personality.md`, sections **6.2** and
**11**; **both audit rows were moved by this landing** (section 8 below says
exactly what each clause claims). Code is IN THE TREE and NOT LIVE: gx10-1
publishes at its next gated restart.

All times UTC. gx10-2's own clock is `America/Vancouver` and every stamp this
file quotes from the robot is gx10-1's, carried in the brief.

---

## 1. The premises, re-read against origin before anything was built

The brief's facts come from gx10-1's read-only census of 2026-10-25 18:54Z,
whose file is **not on origin**: `grep -rln "view.object" docs/results/ bench/`
at `ebebcd59` returns exactly one file,
`docs/results/277-an-object-earns-a-curiosity-only-when-it-is-new.md`. So the
census's own figures could not be re-read here and are carried on the brief's
word; what COULD be checked was checked, and this is the list.

| premise | checked against | verdict |
|---|---|---|
| `_label_last_seen` is process memory, reseeded empty by every restart | `Moment.__init__` in `brain/src/brain/social/moment.py`, the attribute and the `_labels_seeded` flag beside it | TRUE |
| 277 seeds it from the first room payload only | `Moment._interesting_view`, the `not self._labels_seeded` branch | TRUE, and this is the whole gap: the branch folds `seen_labels(room)`, so a label not in that payload is not seeded |
| a label the map does not hold arms through `last is None` | `interesting_view`'s inner `new_to_the_room` | TRUE (`if last is None: return True`) |
| `VIEW_NEW_AFTER_S` is 10,578.2 s | the constant, and its pin in `tests/rules/test_277_*` | TRUE |
| perception cures this for PEOPLE via `identity_seed` from `entities.last_seen` | `perception/src/perception/tick.py` (the `seed_record` block) and `people.seed_identity_last_seen` | TRUE, and it is the model this landing copies, including the skip counters |
| the object path has no equivalent | searched `seed` and `last_seen` across `brain/src/brain/social/` | TRUE: nothing read a stored sighting |
| `new_to_the_room` runs only inside the object loop, so the 7 `view.activity` rows never meet it | `interesting_view`'s activity branch, which returned on the change alone | TRUE |
| `curiosity_items` sorts on `updated_at` and the 300 s decay bumps it | `brain/src/brain/console/domain_views.py` `curiosity_items`, and `mind/src/mind/curiosity.py` `decay_curiosities`, which sets `last_decay_ts` and calls `_write_row` on every live row | TRUE in both halves |
| the console carries no kind marker for a view arm | `_bucket_of` against `CURIOSITY_BUCKETS`: a `view.object.<label>` body matches no prefix and fell to `plain` | TRUE |

**The one premise the brief states that this box CANNOT re-read** is the census
itself: the 25 `view.object` rows, their creation stamps, the `mouse` and
`lamp_base` arm times. gx10-2 has no store and must never have one. Section 7
says what is available instead and names the query gx10-1 would run.

### 1.1 The stamp the brief did not name, named

The brief says "the writer of the object rows names the stamp; the brief does
not: gx10-2 finds it and names it in results". It is:

- **Writer:** `perception.objects.ObjectsStage._write_entities`, which calls
  `store.set("entities", key, row, writer=...)` for each row built by
  `ObjectsStage.entity_rows()`.
- **Table and kind:** `entities`, `kind = ENTITY_KIND = "object"`. One row per
  tracker KEY, not per label, which is why the seed folds a **max per label**.
- **Column:** `last_seen`, written as
  `_iso(wall - (now - entity.last_seen))` — an ISO wall stamp of **that
  entity's last SIGHTING**, not of the write. This matters: the heartbeat
  rewrites a row every `ENTITY_HEARTBEAT_S` while it is located, and each
  rewrite carries the same sighting instant, so the column does not drift
  forward with the writes.
- **The reading side already in the tree:** `_rehydrate_once` reads the same
  rows with `query("entities", {"kind": ENTITY_KIND}, "last_seen desc", ...)`,
  which is the shape the seed copies.

**Every object row counts, merged and retired included.** `_rehydrate_once`
refuses rows carrying `merged_into` or `retired_reason`, because re-adopting a
retired ENTITY would undo the consolidation that retired it. The seed asks a
different question — "when was something of this label last in the room" — and
a merged key's sighting was a sighting. The direction is also the safe one: a
seeded label can only SUPPRESS an arm, never create one.

---

## 2. Step 1: the object path is seeded at boot

`brain/src/brain/social/moment.py`, new module function
`seed_label_last_seen(store, *, wall_now, scan=VIEW_SEED_SCAN)` →
`(map, record)`, called once from `Moment._interesting_view` on the first tick.

What it does, and why each clause is there:

- **Reads once, on the first TICK, not the first payload.** 277's seed hangs
  off `state.room_now` being readable; this one does not need a payload, and a
  brain that boots before perception writes that row would otherwise run
  unseeded until the row appeared — and then seed from the payload, which is
  277's behaviour and the fault. Separate flag (`_store_seeded`) for that
  reason, asserted in
  `test_the_seed_is_taken_once_and_on_the_first_tick_payload_or_not`.
- **Before the first-payload branch**, so a label standing in the room right
  now is stamped `now` by that branch and a label that is NOT keeps its stored
  sighting. That ordering is the `mouse` case.
- **A max per label**, not "first row wins". The `last_seen desc` order makes
  them the same answer; the fold is the assertion that does not depend on the
  store keeping its promise
  (`test_the_newest_sighting_of_a_label_wins_whatever_order_arrives`).
- **`_stamp()`, a parser that fails CLOSED.** `moment._epoch` answers `0.0`
  for an unreadable stamp, which every one of its existing callers wants — an
  undatable row decays to nothing. Here `0.0` would seed the label at the
  epoch, i.e. 56 years of absence, i.e. NEW: the fault inverted and invisible.
  `_epoch` is now written in terms of `_stamp` so there is one parser.
- **A future stamp is skipped**, the lesson `people.seed_identity_last_seen`
  already carries (this box had an NTP jump of 5 h 21 m on 2026-09-13).
- **Every skip is counted** (`unparseable`, `in_the_future`, `no_label`) and
  the record carries `scanned`, `capped` and `error`, so **a zero can be told
  from a read that never happened**. That is the lesson inherited from last
  night's red receipt, applied at the site: this seed's whole output is a
  count, and the instrument proves it saw something before the number means
  anything.
- **`VIEW_SEED_SCAN = 1000`**, above gx10-1's measured 662 object rows over 26
  labels, with `capped` on the record when it bites.
- **No store, no `query`, a raising `query`: seeds nothing and says which.**
  The robot behaves exactly as it did before this function existed.

**The boot line** is `log.info` in `_interesting_view`:
`moment: the view memory seeded %d object labels from entities (scanned %d,
capped %s, skipped %s, error %s)`. The record is also kept on the object as
`Moment.view_seed`, which is what the tests read; `perception/tick.py`'s
`identity_seed` record is the shape it copies.

### 2.1 The before/after on the `mouse` fixture (step 5)

`tests/rules/test_284_an_object_the_robot_saw_before_its_restart_is_not_new.py::
test_THE_MOUSE_ARM_A_LABEL_SEEN_BEFORE_THE_RESTART_DOES_NOT_ARM`, driven
through `Moment._interesting_view` against a real `brain.store.Store` whose
`entities` rows were written by a real `perception.objects.ObjectsStage`:

| | pre-fix (the store seed disabled in the worktree, restored after) | post-fix |
|---|---|---|
| boot tick, room holds `lamp` | `(False, None, None)` | `(False, None, None)` |
| +8.46 s, `mouse` back in view | **`(True, 'object', 'mouse')`** | `(False, None, None)` |

The pre-fix column is a run, not an argument: the fix was reverted in place
(`if False and not self._store_seeded`), the arm was seen to fail with that
exact tuple, and the file was restored from a copy and re-run green. The
assertion ORDER was corrected first — see section 9, fault (a).

The other half of that evening survives:
`test_the_lamp_base_arm_survives_the_seed` gives `lamp_base` a stored sighting
20,216 s before the boot and asserts `(True, 'object', 'lamp_base')`. A fix
that suppressed this would be a mute, not a repair.

---

## 3. Step 2: the activity meets the same predicate

It should, and it does. `interesting_view` now takes `activity_last_seen` and
the activity branch requires a change AND `new_to_the_room` against that map.
`Moment` keeps `_activity_last_seen` beside `_label_last_seen`, stamped from
the same payload by one new private method `_stamp_seen` — three sites
stamping two maps by hand is how one of them ends up a tick behind the other.

**Two maps, not one namespace**, because the vocabularies are different
populations: `seen_labels` reads object labels and nothing else, and one map
holding both would let an object called `idle` answer the gist's question.
Pinned by `test_the_two_memories_do_not_share_a_vocabulary`.

**The fixture the brief asked for** — an activity re-keyed within the gap — is
`test_an_activity_the_room_held_inside_the_bound_arms_nothing`: `desk` →
`eating` (arms) → `desk` 20 s later (does not). Pre-fix it returned
`(True, 'activity', 'desk')`, seen.

**The missing-map fallback is REFUSE**, symmetric with the object path, for
the object path's reason: an unbuilt memory must not re-open the thing it was
built to close.

**No store seed for the activity, and the reason is the absence of a writer.**
There is no per-activity last-sighting row: the gist publishes ONE current
`activity` on `state.room_now` with no history, and nothing writes a
per-activity `entities` row. So the activity memory is seeded from the first
payload only, exactly as 277 seeded the objects — which means the first
activity change after a restart can still arm once. That is a known and
stated residual, not an oversight; curing it would need a writer that does not
exist, and inventing one was not this brief.

---

## 4. Step 3: the console marks the kind and orders by the arm

`brain/src/brain/console/domain_views.py`.

**The kind.** `CURIOSITY_BUCKETS` gains `view.object` and `view.activity`, and
every spec gains a `kind` label (`plain` → `free-text`). `_spec_of` is the one
classifier; `_bucket_of` and the new `_kind_of` both read it, so the list and
the census beside it cannot disagree. The two new buckets were established
**from the arm site in source**, which is that table's own rule:
`brain/social/moment.py`'s `_note_view` builds `arm_id = f"view.{why}.{slug}"`
and calls `residents.arm_curiosity` with `faculty = WRITER`
(`"brain.social.moment"`) and `origin = VIEW_ORIGIN`.
`residents.ARM_PREFIXES` is the MIND's list and still holds three — the glance
families are the brain's social layer, which is why they were never in it.

The key bodies are the only ones in the family carrying a DOT:
`residents.curiosity_key` slugifies through `common.slug`, which maps every
non-alphanumeric to a space and joins on hyphens, so no question Ryan asks can
produce a `view.object.`-prefixed key.

**The order.** It was the state row's `updated_at`, defended in the docstring
on the ground that the store stamps it on every write and no writer can
backdate it — true, and the wrong property.
`mind.curiosity.decay_curiosities` rewrites EVERY open row every 300 s, so
that column dates the decay. The list now sorts on the ARM's own stamp:

| field | written by | not written by |
|---|---|---|
| `last_touched_ts` (float) | `residents.arm_curiosity`; `curiosity.py`'s note, spike and two status writes | the decay pass, which READS it to judge staleness and writes `last_decay_ts` |
| `last_seen` (ISO) | the arms | — |
| `created_at` (ISO) | a free-text curiosity's first note | — |
| `first_seen` (ISO) | an arm's first arming | — |
| the row column | the fallback, labelled `row.updated_at` | — |

Each item now carries `kind`, `arm_age_s` and `arm_stamp_from`; `row_age_s` is
KEPT, because "when was this row last written" is a real question and is
simply not the one the list is about. The response's `order` sentence was
rewritten with the code rather than left to contradict it, and so was the
function's docstring.

**The page**, `console/index.html`: `itemsList` takes `kind`, `ageField` and
`ageName`, and the curiosity card passes
`{ kind: true, ageField: "arm_age_s", ageName: "armed" }`. The note under the
card said "Ages are the row's last write"; it now says what the column is.
**Status and kind FILTERS are NOT added**: 262's ruling stands and he sees
everything.

**The rendered arm with a decayed row** is
`test_THE_LIST_ORDERS_ON_THE_ARM_AND_NOT_ON_THE_DECAYED_ROW`. Its fixture arms
three kinds an hour apart through their own writers and then runs the real
`decay_curiosities`, so all three rows carry one pass's `updated_at`. The key
order is deliberately the REVERSE of the arm order
(`loom-apple` < `view.object.mouse` < `why-does-the-kettle…`), because the
pre-fix sort is stable and a write-clock tie would otherwise have returned the
right answer for the wrong reason — the flake 262 already paid for. Pre-fix it
returned `['loom-apple', 'why-does…', 'view.object.mouse']`, seen.

---

## 5. What was built, file by file

| path | change |
|---|---|
| `brain/src/brain/social/moment.py` | `_stamp` (and `_epoch` rewritten through it), `VIEW_SEED_KIND`, `VIEW_SEED_SCAN`, `seed_label_last_seen`; `interesting_view` takes `activity_last_seen` and its predicate is one function for both vocabularies; `Moment` gains `_activity_last_seen`, `_store_seeded`, `view_seed` and `_stamp_seen`; `_interesting_view` takes the boot seed and logs it |
| `brain/src/brain/console/domain_views.py` | two view buckets and a `kind` on every spec; `_spec_of`/`_kind_of`; `ARM_STAMP_FIELDS`, `ARM_STAMP_FALLBACK`, `_arm_stamp`; the item carries `kind`, `arm_age_s`, `arm_stamp_from`; the sort key and the `order` sentence |
| `console/index.html` | `itemsList` gains the kind column and a caller-chosen age field; the curiosity card asks for the arm age; the note corrected |
| `tests/rules/test_284_…py` | new, 21 arms: the seed off perception's writer, the skip paths, the query's shape, the `mouse` and `lamp_base` cases, the activity predicate |
| `tests/contract/test_284_…py` | new, 9 arms: the kind on every item, the two glance families kept apart, the order against a decayed fixture, the stamp's provenance, the census buckets, the route through the client |
| `tests/rules/test_277_…py` | the activity arm AMENDED (both directions kept at the site); the rig gains the three new attributes |
| `tests/rules/test_social_explore_restlessness.py` | the `interesting_view` signature pin argued and widened; the two activity arms pass an explicit empty map; the dwell arm's second half rewritten — see below |
| `tests/contract/test_console_spa.py` | the age/kind pins on the curiosity card |
| `tests/contract/test_console_curiosity_items.py` | two order arms renamed/annotated: they drive the FALLBACK branch now |
| `docs/architecture/personality.md` | audit rows 6.2 and 11 moved |

### 5.1 What the building found that the brief did not predict

**A third activity arm was wrong in the same way and nobody had noticed.**
`tests/rules/test_social_explore_restlessness.py::
test_the_dwell_window_CLOSES_on_its_own_bound_and_frees_the_next_note` carried
the comment *"Two further changes here (cooking -> desk, desk -> cooking), so
two further notes … the return to `desk` is itself a change"* — a test
asserting, in its own words, the behaviour that produced `idle` 451 and `desk`
332 on the live robot. It is amended with the reason written at the site, and
a new third leg asserts that past the bound the same change IS notable again,
so the amendment is not a mute.

**`residents.ARM_PREFIXES` does not hold `view.`, and that is load-bearing
somewhere this brief did not go.** `curiosity.is_arm(key)` is
`body.startswith(ARM_PREFIXES)`, and `decay_curiosities` uses it to put a row
in the **reflective** budget or the **durable** one. So the 25 `view.object`
rows and the 7 `view.activity` rows are counted against the DURABLE cap
beside the questions Ryan asks. Nothing here changes that; it is recorded as a
finding for the planning session, because moving a row between caps is a
behaviour change and not a console fix.

---

## 6. The gates

Receipt by the classifier, mode as it falls. `tools/receipt_mode.py`'s reason
line is quoted verbatim in section 6.1 with the receipt's figures.

The span touches no path under `perception/`, adds no replay-marked test and
no uncollectable module, and changes none of the shared infrastructure files
(`tests/conftest.py`, `tools/pytest_clock_shift*`, `pyproject.toml`,
`Makefile`, `tools/four_gates.sh`, `tools/window_receipt.sh`) — so LIGHT is
the expected classification and the classifier's own output is the record.

**The replay invocation on gx10-2 is SKIPPED, not run.**
`tests/replay/test_perception_gate.py` pins an archive under
`~/bench-archive/31` that exists only on gx10-1 and its docstring says the
gate skips elsewhere. The skip count travels with one uncollected module, per
the 248 correction (`fdce8cf2`).

### 6.1 The receipt

`gates284a`, armed by
`tools/arm_watcher.sh --task 284 --unit gates284 --ceiling derive --workdir
/home/ryan/build/wt-269 -- tools/window_receipt.sh /home/ryan/build/wt-269
~/bench-archive/284/gates284a 90`. Archive
`~/bench-archive/284/gates284a/gates/` (receipt.txt, lint.log, test.log,
midgate-census.txt); the watcher's own log is
`~/bench-archive/284/gates284.log`.

```
mode: LIGHT
reason: LIGHT: no perception path, no replay-marked test, no shared test
        infrastructure, and nothing collected only by test-overlay
span: 11 path(s) (origin/main..HEAD)
RECEIPT start 2026-10-26T03:07:16Z
HEAD dfe9c0094d5f5e0ee69d27c6db00e257936b1e50
TREE 5748a713323f8b3e95069547f53575742b3c8a02
RECEIPT end   2026-10-26T03:18:30Z sum-of-exits 0 over 2 gates: lint 0 test 0
```

- **Counts:** `10535 passed, 15 skipped, 17 deselected, 1 xfailed` in 658.07 s.
  The replay invocation, alone, after the suite: **7 skipped, 10561
  deselected** — correct on this box and NOT a finding; the archive it pins
  lives under `~/bench-archive/31` on gx10-1.
- `dirty-lines-before 0`, `dirty-lines-after 0`; `import-site: 4 of 4 resolved
  inside /home/ryan/build/wt-269`; `census before/after` each gate
  `foreign=0 matched=0`.
- **The mid-gate census SAW this receipt's own pytest**
  (`MIDGATE PASS test: own-cgroup=2 on attempt 2 of 20 after 3s`), which is
  what makes the bracketing zeros readings rather than arithmetic — the
  lesson this landing was told to inherit, here supplied by the instrument
  itself.
- **Per-file, after the suite**, the six files in the span:
  `test_284_the_console_marks_a_glance_and_orders_by_arm_age.py` 9 passed;
  `test_console_curiosity_items.py` 14; `test_console_spa.py` 81;
  `test_277_an_object_earns_a_curiosity_only_when_it_is_new.py` 17;
  `test_284_an_object_the_robot_saw_before_its_restart_is_not_new.py` 21;
  `test_social_explore_restlessness.py` 20.
- `nvrm-in-window 0` against 2 kernel lines in-window and 2,270 since boot by
  the same `--since` mechanism, so the zero has a working denominator.
- **A pre-check ran every gate the receipt runs**, before the commit and on
  the same tree's content: `10535 passed, 15 skipped, 17 deselected, 1
  xfailed in 654.02s`, `ruff` clean, `shadow_lint` 681 files clean,
  `record_check` clean.

**The landing.** The first arm at 03:06:47Z was REFUSED by the wrapper —
`origin/main is NOT an ancestor of HEAD`, 1 commit behind (`b271ebba`, two
docs paths) — and nothing was armed, stopped or created. Rebased, re-armed at
03:07:07Z, and the receipt above is the one that ran. Pushed with
`tools/push_gate.sh --push 5748a713323f8b3e95069547f53575742b3c8a02`, the
tree id read from the receipt's own TREE line: **ON ORIGIN
`dfe9c0094d5f5e0ee69d27c6db00e257936b1e50` at 2026-10-26T03:19:05Z**,
confirmed afterwards by `git merge-base --is-ancestor` against a fresh fetch.

The receipt was announced to both other sessions by bridge id before the
window opened, one line each, naming the tree, the due time
(2026-10-26T04:46:48Z) and what this box serves; the window's take ref on
origin was `refs/push-take/receipt-gx10-2-1792990128`, released by the push.
No hold from the other box was live (`--hold-show`: NO HOLD).

**This section lands in a docs-only follow-up commit**, because a receipt's
own figures cannot be inside the tree it certifies. The code commit above is
the receipted one.

---

## 7. Step 4: nothing is deleted, and what the backlog is

**Nothing was deleted and nothing was rewritten.** Whether the 25 existing
`view.object` rows are cleared is Ryan's (decision 113).

gx10-2 has no store, so this box cannot list them with their creation stamps.
The nearest thing on origin is **results 277 section 0.1.1**, which lists all
25 by key with `topic`, `times`, `status` and their room-interval columns at a
2026-10-24T19:59:09Z snapshot: `glasses` 1,931 arming events, `headphones`
601, `toy_airplane` 428, `bottle` 409, `shelf` 396, `figurine` 253,
`microphone_stand` 221, `armchair` 194, `poster` 147, `desk` 75, `screen` 71,
`book` 56, `keyboard` 50, `mouse` 49, `lamp` 34, `lamp_head` 31, `lamp_base`
20, `action_figure` 17, `lamp_arm` 13, `vinyl_record` 10, `pen` 4,
`microphone` 4, `helmet` 2, `lamp_shade` 2, `closet` 2 — 18 archived, 5
resolved, 2 open. The same section lists the 7 `view.activity` rows, all
archived: `idle` 451, `desk` 332, `unknown` 114, `eating` 28, `talking` 3,
`resting` 2, `moving` 1.

**The creation stamps are not in any file on origin.** The query that answers
it, for whoever runs it on gx10-1's store, read-only:

```sql
SELECT key, updated_at, json_extract(json,'$.first_seen') AS first_seen,
       json_extract(json,'$.last_seen')  AS last_seen,
       json_extract(json,'$.times')      AS times,
       json_extract(json,'$.status')     AS status
  FROM state WHERE key LIKE 'curiosity.view.object.%'
 ORDER BY first_seen;
```

`first_seen` is the arm's own creation stamp (`residents.arm_curiosity` writes
`existing.get("first_seen") or iso(now)`), and it is the field this landing's
console order falls back to; `updated_at` is NOT the creation stamp, for the
reason section 4 gives.

---

## 8. The audit rows moved

Both rows named by the brief were moved, by the worker, appending to the
existing cells; the prose and the `Dated` preamble are the planning session's.

- **6.2 Curiosity**: a clause marked **IN THE TREE, NOT YET LIVE (gx10-2,
  2026-10-26)** naming the seed, the stamp and its writer, the `mouse` and
  `lamp_base` measurements, the skip rules, the activity's new predicate with
  the census figures it was derived against, and the explicit statement that
  the 25 + 7 existing rows are untouched.
- **11 the console's per-faculty views**: a clause marked **IN THE TREE, NOT
  YET LIVE (gx10-2, 2026-10-26)** naming the kind marker and where it was
  established from, the two new census buckets, the arm-stamp order with the
  decay pass as the reason, the kept `row_age_s`, the refusal to add filters
  (262's ruling), and the shape of the order arm's fixture.

No other row changed.

---

## 9. My own faults

**(a) The arm that proved the defect did not reach the defect.** The first
version of `test_THE_MOUSE_ARM_…` asserted `view_seed["seeded"] == 1` BEFORE
the tick that returns the verdict. Run against the reverted code it failed
with `TypeError: 'NoneType' object is not subscriptable` — the instrument's
own absence, not the fault. A test that fails before it reaches its subject
has reproduced nothing, and this one would have been filed as "red pre-fix"
on that evidence. The defect assertion now comes first, with the reason at the
site, and the true red is the tuple in section 2.1. Same correction applied to
`test_an_empty_store_arms_exactly_as_it_did_before_this_landing`.

**(b) A pinned phrase written across a string boundary.** The console note was
first written as `"… (284), not " + "the row's last write: …"`, and the SPA
contract test greps the source for a literal. That file's own comment warns
about exactly this ("a phrase spanning a boundary is absent from the source
and present on the page, which would fail for the wrong reason"). Caught
before the run by re-reading the warning; the phrase is inside one literal
now.

**(c) Two date literals written into a test and removed.** The first draft of
the skip-path arms used `"2026-10-25T18:16:32.000Z"` as fixture stamps. They
would not have been compared against `now`, so they would not have burnt —
but the rule is that a date literal in a test is a fuse, and a stamp that does
not burn today is still one nobody re-derives. They are built by `_iso_at()`
from the file's own wall constants now, and
`test_the_two_gaps_this_file_is_built_on_sit_either_side_of_the_bound`
asserts the fixture's two gaps straddle `VIEW_NEW_AFTER_S` so a drift in the
constant reds rather than quietly collapsing the two arms into one.

**(d) A premise I could not check, carried rather than assumed.** gx10-1's
18:54Z census is not on origin. Section 1 says which premises were re-read in
the tree and which are the brief's word; the arm times and the 25 rows'
creation stamps are the brief's and are labelled as such wherever this file
uses them.

---

## 10. What is owed

- **gx10-1 appends the seeded count at the first live boot** (step 5's second
  half). The line to grep after the publish's brain restart, bounded to that
  child's first minute: `moment: the view memory seeded`. A count of 0 beside
  a non-zero `scanned` is a real reading; a count of 0 beside `scanned 0` and
  a non-null `error` is the instrument saying it never looked.
- **The first live read of the console card**: the kind column drawn, and the
  "armed" ages no longer all equal to the last decay pass.
- **A planning decision on the glance budget** (section 5.1): view arms are
  counted against the DURABLE cap because `ARM_PREFIXES` does not know them.
- **Ryan's decision 113** on whether the 25 + 7 existing rows are cleared.
