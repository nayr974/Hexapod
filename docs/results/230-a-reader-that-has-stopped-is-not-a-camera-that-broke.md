# Results 230: a reader that has stopped is not a camera that broke

Box: **gx10-2** (build). Worker: the gx10-2 session, 2026-10-19 06:1xZ to 07:0xZ.
Brief: `docs/tasks/230-a-reader-that-has-stopped-is-not-a-camera-that-broke.md`.
Serves `docs/architecture/personality.md` **section 2.1**.

**Audit row moved:** section 2.1 gains the row "the blind room block names WHICH
blindness", status LIVE with the note carrying **230 IS IN THE TREE, NOT YET
LIVE** — the convention 2.3's row already uses for a change that lands on one
box and publishes at the other's next gated restart. gx10-1 publishes and takes
step 5; that read is OWED.

**Receipt mode:** LIGHT, by `tools/receipt_mode.py` on the span — "no perception
path, no replay-marked test, no shared test infrastructure, and nothing
collected only by test-overlay".

---

## 0. The finding, ahead of the fix: a green suite that could not have caught this

The ordering bug is the easy half. The half worth carrying is that **the suite
was green over it and structurally could not have been otherwise.**

Two arms pin the camera wording — `test_context.py:947` and
`test_perception_room.py:385` — and **both build a FRESH row** with
`camera_ok=False` (`room_row(camera_ok=False)` at default age; `rig.payload`
rendered at `rig.wall[0]`). A fresh dark row takes the camera branch under
flag-first and under age-first alike. So neither arm could distinguish the two
orderings, and no arm anywhere held the row that does: **stale AND dark
together**.

This is the project's "a green that means nothing", with a denominator
attached. The existing suites ran **288 passed / 0 failed** across this change
(section 5.2), which reads as reassurance and is not: the zero was predicted in
step 0 *before* the suites were run, from reading the two fixtures. A suite
cannot refute a defect its fixtures cannot reach, and the tidiest fixture is
usually the one that cannot reach it — the discriminating row here is the
untidy one, which is the 2026-09-26 "a fixture is chosen where the OLD reader
and the NEW one disagree" rule arriving again in a new costume.

**What 230 adds is that fixture.** The ordering change is three lines; the arm
that would have caught it in 2026-06 is the deliverable. Stated here at the
front on gx10-1's reading, which put it better than the original draft did:
this is the more general finding, and it belongs ahead of the fix itself.

---

## 1. The chain, as gx10-1 measured it (not re-derived here)

Quoted with provenance from gx10-1's 2026-10-19 03:3xZ reading, carried in brief
230's own "The fault, measured" section. **gx10-2 did not re-run these queries**
— they are reads of gx10-1's live store, which this box does not have (and must
not: gx10-2 has no `hexapod.db` and never will). They are recorded here as that
box's measurement, and results 230's queries are gx10-1's to carry at the
publish.

* perception stopped 00:56:03Z to 03:18:49Z (the ruled stop while the Pi was off)
* its last `tick_summary` before the stop: `camera 'error'`, `camera_ok` False,
  `camera_frozen_s` 183.9 — and `room_now` froze on that row
* restarted 03:18:49.704Z; first `tick_started` 03:19:03.614Z (**13.9 s** of
  decoder warm-up, TensorRT plans, gallery load)
* Ryan spoke at 03:18:50.565Z, **0.9 s into that gap**
* the reply rendered 03:18:55.645Z with `room_now` **2 h 22 m stale AND
  `camera_ok` False**, so the block said "Blind: the camera is not ok"
* the camera was healthy throughout: `camera_fault` rows **0**, `camera_dark`
  rows **0 ever**, 7 of 7 `tick_summary` rows since 03:19Z read ok at ~600
  `frames_in`/min
* 25 assistant turns followed that exchange; the block is a pure function of the
  row and had been rendering the roster since 03:19:06Z, so the robot was
  repeating its own earlier sentence as current

Ryan's words: *"it keeps saying the camera is dark so it's seeing that as an
error somewhere."* The record never says "dark" — "dark" is the model's
paraphrase of the block's blind line, which is itself the finding: the block's
wording is what reaches him.

---

## 2. Step 0: the premises, re-read against the landed tree

Read at `ac728b55` (brief 230 was written against an earlier origin; 227/229
landed at `45ca4ab8` in between). `blocks.py`, `mind_loop/residents.py` and
`turn/gates.py` were **untouched** by both landings (`git diff --name-only`
empty over `45ca4ab8..ac728b55` and `f7fbc3d5..45ca4ab8` for those paths), so
every citation below is checked against the tree 230 was built on.

### 2.1 Citations: all four reproduce

| brief's citation | on `ac728b55` | verdict |
|---|---|---|
| `blocks.py:279-335` `render_room` | `def render_room` at `:281` | range contains it, **reproduces** |
| `blocks.py:324-326` the camera clause | test at `:324`, return `:325-326` | **reproduces exactly** |
| `mind_loop/residents.py:141` | `return Presence(False, "camera dark")` | **reproduces exactly** |
| `turn/gates.py:738` | `return True, "camera-dark"` | **reproduces exactly** |

One ambiguity worth recording, since it cost a read: **there are two
`residents.py`** — `mind/src/mind/residents.py` and
`brain/src/brain/mind_loop/residents.py`. Line 141 in the mind copy is a ledger
read inside `substrate`, unrelated to the room. The brief's line is right for
the brain copy only, and a reader who opens the wrong one finds a plausible,
irrelevant line rather than an obvious miss.

### 2.2 The census the brief asked for: FIVE readers, read to the end of each function

| reader | what it does | order | 230 |
|---|---|---|---|
| `context/blocks.py` `render_room` | **speaks to the model** | **flag first — the defect** | fixed (step 1) |
| `turn/gates.py` `presence_decision` | decides (fail open), records a reason | age first | ordering shared; **reasons unchanged**, see 4.1 |
| `mind_loop/residents.py` `present_now` | decides, records a reason | age first | ordering shared; stale reason reworded (step 3) |
| `context/views.py:174` | a debug view for a human | an `and` | **no change needed** |
| `console/overview_views.py:259-283` | the console's world card | neither | **no change needed** |

The last two are the interesting negatives, and both were read to the end of
their functions per the brief rather than to the end of the matching line:

* `views.py` collapses the pair into one `fresh` bool — but it **prints
  `observed`, its age, and `camera_ok` as three separate lines beside it**, so a
  human reading that view can tell the two causes apart. The collapse is in the
  summary, not in the evidence.
* `overview_views.py` publishes `camera_ok` **and** `room_age_s` as independent
  fields, plus `camera_ok_from` naming which source answered. The information
  needed to tell a stale flag from a live one is all present; the join is the
  card reader's. Honest-but-unjoined, not wrong.

So exactly one of the five destroyed the distinction, and it was the one that
talks to Ryan.

### 2.3 Two premises the brief did not state, found by the re-read

**`render_room` bypassed `room_age`.** Task 219 step 4(b) made
`gates.room_age` "THE ONE PLACE `state.room_now`'s AGE IS COMPUTED IN THE
BRAIN" and swept the gates and presence; the context block was not in that
sweep and computed its own `now - seen` inline. So the "one place" had a
fourth site the whole time. 230 does not merge them — it cannot, see 4.2 — and
instead asserts them equal (section 5).

**`ROOM_FRESH_S = 360.0` existed in THREE places**: `context/blocks.py:56`,
`mind_loop/residents.py:108`, `mind_loop/brief.py:127`. The first two now import
it from the new leaf. **`brief.py` still carries its own and was deliberately
not changed**: 230 does not otherwise touch that file, and moving a constant out
from under a reader without moving that reader's test in the same commit is how
the next one of these starts. Recorded here rather than fixed.

---

## 3. What was built

### 3.1 `brain/src/brain/room_sight.py` — a new leaf, and the one owner of the ordering

Four states, tested **age before flag**:

| state | meaning |
|---|---|
| `NO_ROW` | nothing has ever been written here |
| `UNWATCHED` | stale, or no readable `ts` — the reader stopped or has not published. **Says nothing about the camera.** |
| `CAMERA_FAULT` | a FRESH row with `camera_ok` false — a live reader's statement about now |
| `SEEING` | render the roster |

It owns **only** the ordering. Not the epoch parsing (`blocks.as_epoch` and
`gates._epoch` keep theirs; a third would be the two-spellings fault) and not
the age arithmetic or `ROOM_MAX_AGE_S`'s derivation. It takes an age that has
already been read and answers "and therefore what may be said".

### 3.2 The three sentences

```
no row    Blind: no room model has been written yet.
unwatched Blind: nothing is watching the room right now -- the room model is
          stale (2 h ago, the freshness window is 360 s), so it says nothing
          about the camera. The roster is withheld.
fault     Blind: the camera is not ok. The roster is withheld (last
          observation 1 s ago).
```

The stale clause keeps the words "stale" and the window in seconds, because
`test_context.py:948` pins both and they are the right thing to keep; what is
added is the lead clause naming the reader and the explicit disclaimer about the
camera. All three remain **two lines** with the roster withheld — rules section
8's 06-10 ghost roster stays gone, asserted as its own arm.

### 3.3 The transition clause (step 2)

`(Seeing again, after 10 min blind; anything said earlier about not being able
to see is out of date.)`

The one-shot lives in `assembly.LiveBlockSource._blind_since`, not in
`render_room`, for two reasons recorded at the site: the block is a pure
function of its row by design, and the assembler is per-process so the clause
fires once per transition rather than once per reader. It is **not persisted** —
after a brain restart there is no conversation history carrying the stale blind
sentence, so there is nothing to correct and the clause would be noise.

A store read that fails open to `room is None` counts as blind, so a store
hiccup mid-conversation is also corrected once when it clears.

### 3.4 `blocks.lasting()`

The clause states a SPAN, and `ago()` would have rendered "after 10 min **ago**
blind". `lasting` holds `ago`'s bucket table and `ago` is now
`f"{lasting(s)} ago"`, so the coarseness cannot move for one and not the other;
asserted across four magnitudes.

---

## 4. Deviations from the brief, with reasons

### 4.1 `gates.py`'s reason strings were NOT renamed

Step 3 offered "split the same way **or** renamed `blind` with the cause beside
it". `presence_decision` already returns `daemon-stale` and `camera-dark` as two
distinct reasons in the age-first order, so on substance it already does what
step 3 asks. Renaming would have:

* churned four pinned assertions (`tests/golden/test_gates_presence.py:158,164`,
  `tests/rules/test_gates.py:196-198`,
  `tests/rules/test_perception_room.py:327`, `tests/rules/test_gates_room_age.py:370`), and
* changed the value of a reason **written into rows and read back out**, which
  is the counter-changing-meaning-under-one-name hazard pointed at a string.

So `gates.py` is unchanged in what it says and shares the ordering by reading
`room_sight`. `residents.py`'s stale reason **was** reworded, because the greps
show its strings are pinned nowhere (`presence.name_ask_allowed` owns the
similar-looking `room row <n>s old` that `test_gates_room_age.py:327,399`
assert, which is a different function).

### 4.2 `room_age` was NOT merged into the new leaf

`brain.context` cannot import `brain.turn`: `turn/__init__.py:36` imports
`engine`, which imports `..context.assembly` and `..context.blocks`, so the
import is a cycle. **That cycle is why the ordering had been copied rather than
shared in the first place** — it is a structural cause, not an oversight by
219. The leaf therefore takes an already-read age, and section 5's arm holds the
two freshness verdicts equal.

### 4.3 One thing left alone

`blocks.py:763` emits `SyntaxWarning: invalid escape sequence '\w'` on every
import of the module (a `[LOOK:(\w+)]` token inside a plain docstring). It
predates 230, it is one character, and it is in a file this span touches — but
fixing it would put an unrelated change inside 230's diff. Recorded, not fixed.

---

## 5. Tests

`tests/rules/test_room_sight.py`, **19 arms, all passing**. Every room row is
built by calling `RoomStage.payload`, the writer perception uses — a hand dict
would have let the fixture and the reader share an invented spelling of
`camera_ok`, which is the one field this whole file is about.

The file carries its own `room_payload` helper rather than importing
`test_gates_room_age`'s, because that one **hard-codes `camera_ok=True` in its
`FrameSlot`**: a helper that cannot produce a false flag cannot build the
fixture that discriminates.

Arms worth naming:

* `test_A_STALE_ROW_WITH_A_FALSE_FLAG_IS_UNWATCHED_AND_NOT_A_CAMERA_FAULT` — the
  defect, at the ordering.
* `test_A_FRESH_ROW_WITH_A_FALSE_FLAG_IS_STILL_A_CAMERA_FAULT` — **the fixture
  where the old reader and the new one must agree**, kept as its own arm because
  the overcorrection (never saying the camera is broken again) would pass every
  other arm in the file. gx10-1 independently flagged this as the right fixture.
* `test_ROOM_SIGHTS_FRESHNESS_IS_GATES_ROOM_AGES_FRESHNESS` — **the copy
  bargain**, parametrized over six ages including both sides of the 360 s
  boundary. This is the only reason the second age read is allowed, exactly as
  `gates.PERCEPTION_ROOM_HEARTBEAT_S` is allowed to copy perception's cadence:
  it goes red the minute the two drift.
* `test_PRESENT_NOWS_REASONS_CARRY_NUMBERS_AND_FIXED_PHRASES_ONLY` — the privacy
  shape, since a `why` is written to a row and read back.

### 5.1 The reverse-apply

`test_THE_PRE_FIX_READER_PRODUCES_THE_LIVE_DEFECT_ON_THIS_FIXTURE` re-implements
the exact pre-230 branch order and asserts it returns "Blind: the camera is not
ok." on 230's own fixture — so the arm is known to reproduce the sentence Ryan
read, not merely to pass.

**And the ordering was mutated in the real module to prove the arms
discriminate.** With `room_sight` reverted to flag-before-age:

```
7 failed, 12 passed
  test_A_STALE_ROW_WITH_A_FALSE_FLAG_IS_UNWATCHED_AND_NOT_A_CAMERA_FAULT
  test_A_ROW_WITH_NO_READABLE_TS_IS_UNWATCHED_NOT_A_CAMERA_FAULT
  test_THE_BLOCK_ON_THE_0318_ROW_SAYS_NOTHING_IS_WATCHING
  test_THE_PRE_FIX_READER_PRODUCES_THE_LIVE_DEFECT_ON_THIS_FIXTURE
  test_THE_TRANSITION_CLAUSE_FIRES_ONCE_AND_NOT_ON_THE_NEXT_BLOCK
  test_PRESENT_NOW_NAMES_THE_READER_AND_THE_CAMERA_SEPARATELY
  test_PRESENT_NOWS_REASONS_CARRY_NUMBERS_AND_FIXED_PHRASES_ONLY
```

The agreement fixture stayed **green** under the mutant, which is what it is for.
The module was restored and asserted **byte-identical** by sha256
(`fe738c48f0a623b740ec34661090a34708a146eb7e7f6bac010d918bb1620ab4` before and
after), per the restore-harness rule.

### 5.2 Blast radius on the existing suites

`test_context.py`, `test_perception_room.py`, `test_gates_room_age.py`,
`test_gates.py`, `tests/golden/test_gates_presence.py`: **288 passed, 5 skipped,
0 failed.**

Zero reds was **predicted in step 0 and is the finding, not a relief**: both
arms that pin the camera wording (`test_context.py:947`,
`test_perception_room.py:385`) build a **fresh** row with `camera_ok=False` —
`room_row(camera_ok=False)` at default age, and `rig.payload` rendered at
`rig.wall[0]`. Under age-first both still take the camera branch. Which means
**neither arm covered the discriminating row**, and the suite could not have
caught this defect; the untidy fixture (stale *and* dark together) is what 230
adds.

---

## 6. Owed

* **Step 5, the publish read — gx10-1's.** At its next gated brain restart: the
  block on any turn inside the next perception warm-up gap (13.9 s on 2026-10-19)
  reads the stale clause and never the camera clause; counts of turns by which
  clause rendered since the publish, with queries. OWED until that restart.
* The planning session writes section 2.1's prose line at the landing (the audit
  row is moved here; the prose is theirs).
* `mind_loop/brief.py:127`'s third copy of `ROOM_FRESH_S` (section 2.3).
* `blocks.py:763`'s `SyntaxWarning` (section 4.3).
