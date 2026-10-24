# 271: a hedge on "be quiet" is "be quiet", and an OPEN conversation closes by silence

Brief `docs/tasks/271-a-hedge-on-be-quiet-is-be-quiet-and-an-open-conversation-closes-by-silence.md`.
Box: gx10-2. Rulings: RYAN-DECISIONS **106 (a)**, **104 (b)**, **105 (a)**,
all answered in his own session 2026-10-24 04:47Z.
`docs/architecture/personality.md` row **3.3** moves with this landing; row
3.2 does not (see §6).

## 0. The answer, first

Both of his rulings are built. Step 1 (the acting set and the floor), step 3
(the dismissal is still answered) and step 4 (the reason census) are done;
**step 2 is done too**, and the brief's dependency on 260's second amendment
turned out not to be a real one — see §2.1.

- **106 (a):** the acting set is `{dismissal, unclear}` and the floor no
  longer gates the question. Five branches withdraw where one did, each
  named in one new row key.
- **104 (b):** a twelfth transition reason, `unanswered`, closes an OPEN
  conversation `REPLY_WINDOW_S` after the robot's last speech with no reply.
- **105 (a):** `admit` is untouched and now has its own arm.

**17 arms are red on the pre-271 code and green after** (§4), driven by
reverting only the CODE and keeping the new constants, so the reds are
assertions about behaviour rather than `AttributeError`s about names.

## 1. Step 1: only `not_dismissal` saves

His ruling, verbatim: a hedge on a candidate phrase now acts as a dismissal;
only `not_dismissal` saves.

### 1.1 Two changes, not one, and the second is the one that bites

**The acting set** (`decision/questions.py`) goes from
`frozenset({DISMISSAL_YES})` to `frozenset({DISMISSAL_YES, DISMISSAL_UNCLEAR})`.

**The floor stops gating the question**, which the acting set alone does not
accomplish: 261's two live rows are `unclear` at p **0.4668** and **0.5125**,
both under the 0.55 floor, so widening the set without touching the floor
would have left both of Ryan's real dismissals inert and the change would
have read as done. `consume` gains `gated: bool = True` and the dismissal
call site passes `gated=False`.

### 1.2 Why the floor is still computed after it stops deciding

The obvious implementation — stop calling `consume` for this question — is
wrong twice, and both reasons are recorded at the function:

1. The acting set would move to the call site, which `consume`'s own
   docstring forbids ("the rule is testable in one place and cannot be
   half-applied by a second consumer later").
2. **255 step 4's inert-floor watch is fed from inside `consume` and nowhere
   else.** `observe_consume` sits above the gating branch; removing the call
   would silently stop `/health.social.decision` reporting this question at
   all, which is precisely the failure 255 exists to detect.

So `gated=False` keeps `decision.clears(min_p)` being computed and reported
at its real value and drops only its veto. **What "inert" now means for this
question** (the brief asks for this sentence): `social.floor_inert` and the
health surface go on saying how many decisions have passed since 0.55 last
cleared, and that sentence remains true — it has simply stopped being a
statement about what the robot did. A reader who wants "did a dismissal act"
reads `withdrew` on the `social.dismissal` row, not the floor.

### 1.3 Five branches, and the one the gate had to decide positively

`consume` returns `None` for two **opposite** situations: the engine said
`not_dismissal` (the one answer that saves) and the engine gave no answer at
all (a withdrawal). Reading `chosen is None` as "do not withdraw" would have
reinstated 253's direction for every failure mode while the widened acting
set made the change look complete. So the gate asserts the save positively,
against the one verdict that earns it, and the branch word falls out:

| branch | reached when | row's `fallback` |
| --- | --- | --- |
| `confirmed` | the engine chose `dismissal` | null |
| `hedge` | the engine chose `unclear`, **or any option not among the three declared** | null |
| `no_answer` | asked, answered nothing | `no_answer` |
| `unreachable` | the ask raised (timeout, refused, malformed) | the exception type |
| `unconfigured` | no asker bound, or the asker said `not_configured` | `not_bound` / `not_configured` |

`not_dismissal` is the only path that does not withdraw, and its row carries
`branch: null`.

**An option outside the declared three withdraws.** "Only `not_dismissal`
saves" is implemented as exactly that and not as "everything in a list acts",
so an engine that invents a fourth word cannot fall into the saving path by
its own unfamiliarity.

### 1.4 The one branch that still does not withdraw, and why it is not in the list

A candidate read that **raised** returns False and writes no row. "Could not
tell whether this sentence is a candidate" is not a candidate, so there is no
question to answer; it is deliberately absent from `DISMISSAL_BRANCHES`.

### 1.5 What this costs, from the only measured source either ruling has

255's held-out twenty is the only distribution these floors have ever been
set against, and its figures are kept at the floor rather than deleted:

- Of its **ten false friends, nine** were rejected by the acting set alone
  and **exactly one** reached the floor, at top_p 0.4424. That one now acts.
  **On the held-out twenty the whole measured cost of 106 (a) is one item in
  ten.**
- Against it: 261's two live rows, both of Ryan's real dismissals, both
  hedged, both inert under 253, now act.

The 0.55 value stays in `DEFAULT_MIN_P`: `inert` compares against it,
`/health.social.decision` publishes it, and a floor deleted from the map
would read as a question that never had one.

### 1.6 The blast radius, asserted rather than reviewed

`gated` defaults to True, so the other three questions are untouched by
construction — and construction is what a later edit changes without
noticing. `test_271_THE_OTHER_THREE_QUESTIONS_KEEP_THEIR_FLOORS_AND_ACTING_SETS`
iterates **every kind in `DEFAULT_MIN_P`** and drives an answer under each
floor, which is the brief's own wording for this arm.

## 2. Step 2: an OPEN conversation closes by its own silence

Decision 104 (b), his "Yes." to *"close 30 s after its last speech with no
reply, so it stops answering unaddressed speech sooner."*

Before this, an OPEN conversation closed only on gaze decay, a departure, the
mute or a dismissal: say the robot's name once and a silent room kept it
answering unaddressed speech indefinitely.

### 2.1 The brief's dependency on 260's second amendment is not a real one

The brief writes step 2 as needing "260's amended base" and "the base used on
the `turn_marks` row". **It needs neither.** The close reads `spoke_at`
through `inside_window`; it does not care how `spoke_at` came to hold the
value it holds. Re-basing `spoke_at` is 260's amendment 2 and recording which
base was taken is that amendment's row key — both land in that work, and this
close inherits whatever they settle without a line changing here.

This is worth stating because 260's amendment 2 was **blocked on a wrong
carrier** (results 260 §9) and re-ruled by the planning session on 2026-10-24
after this box's objection. Had step 2 really depended on it, 271 would have
been blocked behind that ruling for no reason.

### 2.2 `unanswered`, and why it is not `silence`

A twelfth declared reason, `ADDRESSING_BY_UNANSWERED = "unanswered"`.

`silence` already exists and fires on the same quantity — `REPLY_WINDOW_S`
since `spoke_at` — from the **OPENING** state, because `window_left` answers
only for OPENING. That contract is 228 step 1b's and this change keeps it:
`None` is not `0.0` on the health surface, where `None` means the robot has
not spoken and `0.0` means the window ran out. The new close reads
`inside_window`, which answers in any state, rather than widening
`window_left`.

One word for both closes would make *"how often did a named conversation time
out"* unanswerable from the rows, which is the question decision 104 was
asked to settle.

### 2.3 THE ORDERING IS LOAD-BEARING, and a wrong build passes everything else

`unanswered`'s predicate is **strictly weaker than decay's**: decay is the
same elapsed window plus a gaze figure under the band. Placed above decay in
`step_tick`, it would make `ADDRESSING_BY_DECAY` **unreachable for OPEN — the
only state that can produce it** — deleting a reason from step 6's publish
read while every other arm in this landing stayed green.

So it sits below decay, and `test_271_2_F` is the arm that holds it: the same
state at the same instant, differing only in whether a gaze reading is
present, must produce two different reasons. This is the brief's "gaze
decay's own close is unchanged", turned into something that fails.

### 2.4 "With no reply" is carried by `spoke_at`, not by a second clock

A turn of his inside the window is answered by the robot, and that answer
re-stamps `spoke_at`. So a window that has run out **is** a window nothing
arrived in, and no second predicate is introduced — `inside_window` is reused
exactly as the brief asks.

`spoke_at is None` closes nothing: he spoke and the robot has not finished
replying, so the window never ran. Closing on a window that never started
would silence the robot mid-answer. Decay carries the same guard, and the two
are now two conditions over one field, which is why `test_271_2_E` asserts it
separately.

### 2.5 Two existing tests had their FIXTURES moved and their subjects left alone

Both are recorded because each was a green test that started failing for a
reason that had nothing to do with what it was named for:

- `test_260c_E_A_GAP_THAT_CLEARS_LEAVES_NO_ROW_AND_NO_FIGURE` — its helper
  `_open_state` elapses the reply window *"so the clock-driven closes are
  reachable at all"*. Under 104 (b) an elapsed window on an OPEN state is
  itself a close, so the present tick began closing by `unanswered` and the
  arm would have been asserting 104 (b) by accident. A second helper,
  `_open_state_inside_window`, leaves the window running.
- `test_260e_A_DETECTION_GAP_IS_NOT_A_DEPARTURE_AND_A_REAL_ABSENCE_IS` — the
  same shape on its return leg. `spoke_at` is moved to T0 + 100 for that leg,
  which is the ordinary case anyway: speaking is what re-stamps the window.
  The absent legs are untouched, because that branch returns before the new
  close.

**Neither test's assertions were weakened**; in both the state was changed to
one in which the sentence the test's name makes is still the thing under
test.

## 3. Step 3: decision 105 (a), the robot still answers the dismissal

His "Yes." to keeping the one-word acknowledgement. This is a test and not a
change: `admit=True` already stands at the dismissal close, with 228's reason
beside it (the dismissal is his turn and belongs in his transcript; what the
close buys is the withdrawal, not a deletion).

It is pinned because **271 widens what counts as a dismissal fivefold** and
all five paths run through that same `_close`. If `admit` were ever flipped it
would be flipped for all five at once, and this arm is the only thing that
would say so.

## 4. The reds, driven rather than asserted

CLAUDE.md: a fix's test reproduces the defect on the pre-fix code, and "the
new file caused it" is tested by reverting only the CODE.

**Step 2** — `brain/social/addressing.py` with the new close removed and the
new constants kept. Three arms red:

```
FAILED test_271_2_B_NO_REPLY_BY_30_S_CLOSES_IT_WITH_THE_NEW_REASON
FAILED test_271_2_F_DECAY_KEEPS_ITS_OWN_REASON_AND_IS_STILL_REACHABLE
FAILED test_271_2_H_A_CLOSED_STATE_IS_STILL_A_NO_OP
```

2_B's exact red, which is what its docstring quotes:

```
>       assert step.transition is not None
E       AssertionError: assert None is not None
```

**Step 1** — `decision/questions.py` and `turn/gates.py` restored to HEAD
(253 behaviour) with `social/rows.py`'s new constants kept. **14 further arms
red**, including every inverted 253 arm:

```
test_271_UNGATED_CONSUME_TAKES_EVERYTHING_BUT_not_dismissal   (5 cases)
test_271_A_HEDGE_NOW_ACTS_AND_THE_ROW_SAYS_hedge
test_271_AN_ANSWER_UNDER_THE_FLOOR_ACTS_BECAUSE_THE_FLOOR_IS_OFF  (2 cases)
test_NO_SERVICE_CONFIGURED_IS_A_NAMED_ROW_AND_NOT_A_SILENT_PASS
test_AN_ASKER_THAT_RAISES_WITHDRAWS_NOTHING_AND_COUNTS_UNDER_ITS_OWN_SITE
test_NO_DECISION_SERVICE_READS_AS_NOT_CONFIGURED_AND_NOT_AS_NO_ANSWER
test_AN_ASKER_THAT_ANSWERS_NOTHING_IS_NO_ANSWER_AND_NOT_A_DENIAL
test_not_dismissal_IS_THE_ONE_ANSWER_THAT_STILL_SAVES
test_THE_ROW_CARRIES_A_LENGTH_AND_NEVER_THE_SENTENCE
```

**17 red pre-fix, all green after.** Note the two that are red for a *row
shape* reason rather than a behaviour one — `test_not_dismissal_...` (reads
`branch` on the row) and `test_THE_ROW_CARRIES_A_LENGTH_...` (an equality over
`DISMISSAL_ROW_KEYS`). They are counted here as red-pre-fix, which they are,
but they are not evidence about the direction of the change; the other
fifteen are.

## 5. Step 4: the reason census

Results 228's 8.5 part asserts every declared transition reason is reachable
from a production step, and that the declared set minus the produced set is
exactly `{addressed}` (opener 4's, which step 3 wires).

**Declared:** `ADDRESSING_REASONS` is now twelve.
**Emission site named:** `step_tick`, the branch directly below decay. The
census arm drives it with the **same state as the decay arm above it and no
gaze reading** — `best_f is None` closes nothing by decay ("an absent reading
is not a low one"), so what closes is the window alone. The two lines sit
together in the file for that reason.
**Eleven of twelve reachable**, and the leftover is still exactly
`{addressed}`.

### 5.1 "Fired never, zero not absent" is NOT established here, and cannot be

The brief asks for the live half: the new reason fired **zero** times, not
absent, until the robot speaks to him again. **gx10-2 does not read the live
store** (the brief's own constraints, and CLAUDE.md), and this box has no
`hexapod.db`. So:

- The **declared** and **emission site** halves are done above.
- The **live count** is gx10-1's to take after the publish, and until it is
  taken this landing claims nothing about it. Recording it as "zero" from
  here would be a claim about a store this box cannot open.

## 6. What is NOT in this change

- **`window_left` is not widened** and the `None`-is-not-`0.0` contract on
  `/health` is untouched (§2.2).
- **Gaze decay's close is unchanged**, including its reason (§2.3).
- **`admit` is unchanged** (§3).
- **The other three questions' floors and acting sets are unchanged**, over
  every kind in `DEFAULT_MIN_P` (§1.6).
- **No migration.** `branch` is a new key on a row type with two instances
  all-time (results 266), both pre-271 and both `not_dismissal`-shaped in the
  sense that neither withdrew; a reader that wants the key on them gets
  `None`, which is the same answer the key gives for a save. Per decision 14
  the robot's memory is cleared at Phase 5 closure, so stray rows are listed,
  not deleted.
- **Row 3.2 of `personality.md` does not move.** 3.2 is openness as a
  rendered variable and its ENGAGED pattern; nothing here changes what the
  variable is or how it renders. **Row 3.3 does move** — it is the row that
  carried "the prose above still describes the pre-271 behaviour until the
  publish", and that sentence is what this landing discharges.
- **This box does not publish.** The change is in the tree and not live;
  gx10-1's next gated restart publishes it, and the first live `unanswered`
  and the first post-271 `social.dismissal` row are read there.

## 7. The receipt

`gates271`, armed 2026-10-24T07:53:54Z, DONE 08:04:34Z.

```
tools/arm_watcher.sh --task 271 --unit gates271 --ceiling 3600 \
  --workdir /home/ryan/repos/Hexapod -- \
  /home/ryan/repos/Hexapod/tools/window_receipt.sh \
  /home/ryan/repos/Hexapod /home/ryan/bench-archive/271/gates271 90
```

**The mode is the classifier's and its reason line is quoted**, as the brief
asks and without a mode being named in the announcement:

```
mode: LIGHT
reason: LIGHT: no perception path, no replay-marked test, no shared test
        infrastructure, and nothing collected only by test-overlay
```

```
tree cf28373cd06e6cad74ca000eb4e2d6b9f023f30f  HEAD 5cee929a  dirty 0
GATE lint exit 0  07:54:09Z -> 07:54:14Z
GATE test exit 0  07:54:14Z -> 08:04:33Z
dirty-lines-after 0
RECEIPT end 08:04:34Z  sum-of-exits 0 over 2 gates: lint 0 test 0
DONE (mode=LIGHT four_gates=0 engine=na)
```

Whole tree: **10,246 passed, 14 skipped, 17 deselected, 1 xfailed** in
615.69 s. The previous whole-tree figure was 10,227 passed / 31 skipped
(results 260's amendment); the skip set is the same size — 14 + 17
deselected = 31 — and the move is the selector's, not a test going quiet.
**Skip set out of scope by count**, per the receipt's own rule; the `live`
set does not run on this box.

**No outage, and the log says why it is not a zero:** *"a LIGHT receipt has
no stop and no serve line, so there is no window to cost. NOT ZERO — not
measured, because nothing was taken away. Tier A served throughout."*

The timer grid was **CLEAR at the 3600 s ceiling** — 0 of 1 in-scope timers,
21 enumerated — so the run sat well clear of the 09:30Z nightly. The window
take is `refs/push-take/receipt-gx10-2-1792832034`; being green it was held
to its ceiling rather than shortened (240 (b)). **That ref's expiry is 11 s
short of the unit's own deadline, which gx10-1 caught while reading the hold:
results 240 §10, repair placed as brief 273.**

## 8. Not live

In the tree and not live. gx10-1's next gated restart publishes it, and the
two live reads this landing cannot take are theirs: the first post-271
`social.dismissal` row (which branch, and whether a hedge acted), and
`unanswered`'s first firing — zero, not absent, until the robot speaks to
him again (§5.1).
