
---

# Steps 3 and 5 (gx10-2, 2026-10-17)

Box: gx10-2. Author: gx10-2, 2026-10-17. Steps 3 (ruling 2) and 5 (ruling 3) of
the amended brief, built together and receipted once. Audit row moved: **3.1**.

## 22. Step 3: the look becomes measurable

§6.1 of this file censused every gaze-shaped row in the store and found that
**no row family records a gaze TARGET as executed**. The arrival-to-first-look
latency Ryan's report is about was therefore not large and not zero:
UNMEASURABLE. Ruling 2 puts the command on the pose row.

### 22.1 What the row carries, and why there are three keys where the brief says two

`who` (the roster key, or a `track:` handle) and `policy` (the gaze policy's
kind) are stamped onto `state.body_pose` and onto the `body.pose` ledger row
from the relay's last command, at command cadence, exactly as ruling 2 asks.

**`who_at`, the command's own instant, is a third key and a deviation from the
brief's word.** The reason is the task next door: `who` ALONE IS A FOSSIL the
moment the relay stops commanding. A pose row written an hour after the last
gaze command would name a target the head is no longer being sent to, and a
reader joining on `who` would read a look that is not happening — which is the
surface task 217 has just finished removing from `/health`. It also separates
two blanks that one key collapses: `who_at is None` is "no command has ever
been sent", while an old `who_at` is "the last command was a while ago". A
published pair carries its stamp.

The three travel together and are written as explicit nulls rather than
omitted, because an absent key and a null key are different answers and only
one of them means "nothing was being commanded".

### 22.2 The ledger edge is now `moving` OR the target, and that is the load-bearing half

The state row is overwritten every frame, so it cannot answer a latency
question at all — one join over append-only rows is what ruling 2 means, and
those are the `body.pose` ledger rows, which fired on a `moving` change alone.

**A moving-only edge misses the case the question is about.** A head ALREADY IN
MOTION when the relay retargets writes no edge, so the first row naming him
would be whenever the head next happened to stop: a latency measuring the end
of an unrelated movement. The edge now fires on either cause and the row says
which in its own `edge` field (`"moving"` or `"who"`), with `was_who` beside
`was_moving`; the two causes have separate counters (`pose_edges`,
`pose_who_edges`). A reader comparing `moving` against `was_moving` to infer
why a row exists is a reader rediscovering an implicit discriminator, which is
how the `persons.tracker` counter was unreadable for its whole first use.

**The cost, stated before anyone censuses it:** pose row volume rises by
however often the relay retargets while the head is already in motion. That is
unmeasured on a live robot. gx10-1 has it in writing so a jump in a pose census
after the publish reads as 210's shape and not as a finding, and so no pose
rate is quoted across the publish boundary without naming which side it came
from.

### 22.3 The dependency is checked at construction, not read through a `getattr`

`BodyTelemetry.set_gaze_target` is a SETTER and the only way in. The telemetry
is built at `app.py:2431` and the relay at `:2499`, so the wiring arrives by
assignment, and a plain `telemetry.gaze_target = x` would walk straight past
the constructor's callable check.

That check is the whole protection against decision 67's shape: `app.py:2575`
handed `Moment` an object with no `depth`, `getattr(self._rest, "depth", 0.0)`
read 0 at every depth for weeks, and the reading that meant BROKEN was
identical to the reading that meant AWAKE. Here a wrong object would mean every
pose row says "nothing was being commanded" — a sentence this row exists to
make trustworthy. A relay that RAISES is counted on `gaze_target_errors` and
published, so three blanks from no relay and three from a broken one are not
one row.

### 22.4 Arms, and the red

13 arms in `tests/rules/test_pose_row_carries_the_look.py`, including:

* the **real `GazeRelay`** driven through `_push`, so the hand-written double
  cannot define the contract (the `Match` stub in seven files is why);
* a **real store join** — a `person.enter` ledger row in perception's own
  spelling, read back out with `query`, joined to the first pose row naming the
  same key, with the latency asserted as a NUMBER. A latency computed from what
  the test passed in would pass against a writer that stored nothing;
* a **dropped frame is still a command**: with no client attached the hub takes
  nothing and the target is recorded anyway, because `who` answers "what was
  the head told", not "what reached the body";
* the guards, each asserting BOTH the refusal and that the refused value was
  not installed.

**The reverse-apply, against the pre-210 moving-only edge:**

```
snapshot sha256 b5ff873c04ba8e6e bytes 40743
--- REVERSE-APPLIED: the moving-only edge (the pre-210 detector)
FAILED test_AN_ARRIVAL_JOINS_TO_THE_FIRST_POSE_ROW_AIMED_AT_HIM_AND_YIELDS_A_LATENCY
FAILED test_A_RETARGET_WHILE_THE_HEAD_IS_ALREADY_MOVING_WRITES_ITS_OWN_ROW
FAILED test_THE_TWO_EDGE_CAUSES_ARE_COUNTED_APART
3 failed, 10 passed in 0.39s
restored: bytes equal: True | git diff byte-identical to before: True
```

The join arm going red there IS §6.1's UNMEASURABLE reproduced: without the
target edge, nothing in the store names him.

## 23. Step 5: a new person gets a look

### 23.1 What a stranger got before this

Under `Explore` a face frame passes only inside a check-in window, and the next
check-in is drawn from `CHECKIN_S` = 30 to 90 s. So a person could walk in, be
detected, be minted, and watch a robot that had plainly seen them not turn its
head for up to a minute and a half. Under `Away` they got nothing at all.

§1 of this file measured RYAN's look and found it fine — the policy named him
at a median 1,463 ms over 24 arrivals — which is exactly why 210 is about the
two cases the census did not cover: the robot asleep (ruling 1, landed) and a
stranger (this).

### 23.2 The gate is the MINT, not a timer

Ruling 3's arms ask that "a ghost that never reaches the 2 s age gate is
glanced zero times". That is implemented as a key-space test and not a clock:
perception mints `anon:<pid>` (or resolves `id:<name>`) once a track has earned
it, so a `track:` handle is a candidate that may be a coat on a chair.
**gx10-1's replay arm caught the arrival WAKE firing on exactly such a handle
19 s before its person minted** — two wakes for one arrival, ruling 1's own
amendment. Reusing that gate here means the ghost case holds by construction
rather than by a 2 s timer somebody has to keep correct, and a track flickering
three times in ten seconds draws ONE glance because the first writes the focus
history the other two read.

### 23.3 `Away` never glances at the person it is avoiding, and the first cut did

`Away(who=X)` means "explore, avoiding X's bearing; never pass X's frames". X
is also the who most likely to have NO focus history on a fresh process —
the robot has been avoiding them, so it has never sent the head to them —
which is precisely the condition the glance fires on. **The first cut glanced
at X**, which is the policy doing the one thing it exists to refuse. Caught by
its own arm, written because the ruling names `Away` beside `Explore` and the
arm asked what `Away`'s own `who` should do; not caught by review.

### 23.4 The decisions inside the arms

* **The focus history is written WHERE THE FACE IS SENT, not where it is
  seen.** Frames dropped under `Follow(other)` must not write a history that
  then suppresses the glance the stranger never got. Its arm would pass every
  other arm in the file, which is why it is there.
* **`GLANCE_HISTORY_S = 600.0` is not a new number**: it is task 36's
  `person.reappear` refractory, kept by ruling 1(c), so a person who steps out
  and returns inside ten minutes is the same visit to the head as to the
  roster. Declared in `gaze_policy.py` rather than imported because `brain`
  must not import `perception`; the two are held together by a comment and by
  the arm that names the precedent.
* **Asleep, the glance is refused and COUNTED.** Every policy stops asleep and
  the head drifts centred (RYAN-DECISIONS 68); a glance is a push like any
  other. The stranger is not ignored — ruling 1's rest wake ends the sleep on
  the arrival EVENT and the glance follows once the eyes are on.
  `glances_refused` exists because a `glances: 0` on a sleeping robot and a
  `glances: 0` on a broken glance are the same number.
* **The check-in path is untouched**: the glance is OR'd in beside it, never
  instead of it, and an arm asserts a check-in still passes faces afterwards.
  A fix that replaced the clause would pass every other arm and quietly retire
  the room-watching policy.

### 23.5 The red

13 arms in `tests/rules/test_social_gaze_arrival_glance.py`; **11 go red on the
pre-210 driver** by reverse-apply (the two that stay green are the
`Follow(other)` refusal and the synthetic-target case, which are unchanged by
design), restored byte-identical.

One EXISTING arm was repaired rather than deleted:
`test_social_gaze_rest.py::test_at_resting_a_checkin_cannot_pass_a_face_either`
used a labelled face, which now draws the arrival glance on its first frame —
nothing to do with its subject, the rest gate. It uses an unlabelled face and
points at the new file. One property, one owner; the alternative, weakening its
first assertion, would have left the rest gate pinned by a test that passed for
a new reason.

## 24. The receipt

**FULL, and the reason is one path**: `perception/src/perception/row_keys.py`
is in the span, because the two row_keys modules are deliberate twins and step
3's three pose keys land in both in one commit. That is what brief 210's
acceptance already expects.

**gates210 GREEN**: 2026-10-17T17:50:58Z → 18:55:54Z, `sum-of-exits 0 over 5
gates: lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0`.

* test: **9,209 passed**, 14 skipped, 13 deselected, 1 xfailed in 547.54 s
* test-overlay: **34 passed** (`test_perception_sev.py` under
  `opencv-python-headless==5.0.0.93`)
* test-orders: 9,209 passed in each of the three orders (551.32 s, 545.87 s,
  547.68 s)
* test-clock: `OK: the 5 known artefacts and nothing else` at +30, +180 and
  +400 days, and no literal in `tests/` inside a window the clock walked past
* `dirty-lines` 0 at both ends; `foreign=0` at every census; `nvrm-in-window 0`
  against 1,755 kernel lines since boot by the same `--since` form
* armed through `tools/arm_watcher.sh` (`--ceiling 5100`), absolute path and
  `WorkingDirectory` from the launcher, first log lines read before it was
  called started; `ARM_WATCHER DONE ... status=0 at=18:55:54Z`

Announced per run to gx10-1 directly with the tree
(`0d041bce4cb55edcb140e8ddd82f1db28ee530ea`) and the due time (19:25Z), the due
time carrying the ceiling plus the union suite.

### 24.1 The skip set, named — and why two boxes' counts are not comparable

**A bare `passed` compares two denominators.** gx10-1 reconciled its own two
runs this hour as 9199+15 and 9198+16, both **9214** on passed+skipped: the same
set of tests, one moved between buckets by the environment. My 9,209+14 =
**9,223** is a different tree and a different box and is not comparable to
either as a raw number.

What this receipt could NOT run, by name:

* **the 2 replay-marked tests** (`tests/replay/test_perception_gate.py`): the
  recordings live only in gx10-1's `~/bench-archive/31` by the 5 MB rule, so
  they skip here and a green on this box is silent about them. This is the
  replay arm brief 210 asks to be named, and it is owed from gx10-1 against
  origin's tree.
* the `live`-marked set, deselected and out of scope as always (162).

**The cv2 overlay set is NOT owed from gx10-1.** A FULL receipt runs it as its
third gate, and those are the same 34 tests gx10-1 ran as a baseline — so that
half is reproduced here on the tree that carries the change, and gx10-1's run
is a second independent reading rather than a gap.

### 24.2 gx10-1's prediction, and its confirmation on this tree

Before this receipt finished, gx10-1 predicted from its own side that three
constants added to `perception/row_keys.py` could not red either replay set,
and that if anything reds it would be `tests/rules/test_row_shapes.py` — "your
gate, not my replay arm". Checked here against the actual tree: that file is in
the main suite, the main suite is green, and the only files naming `POSE_WHO`,
`POSE_POLICY` or `POSE_WHO_AT` are the two row_keys twins and the two new test
files. The prediction was right, and it was derived rather than guessed — but
it is not a substitute for the replay run, which stands as owed.

## 25. The architecture of record

**Audit row 3.1 moved** (the gaze policy, rest scaling, the sleep pose): it now
records that the look is measurable from the pose row and that a new person is
glanced at on arrival, with the mint gate and the `Away` exclusion named, and
marks both IN THE TREE and NOT YET LIVE until gx10-1's next gated restart.
Section 14's `Dated` line says 3.1 was moved by 210 steps 3 and 5.

## 26. Owed after this

1. **The replay arm from gx10-1** against origin's tree, by name (24.1).
2. **Step 4**, gx10-1's: his next three arrivals read for arrival-to-first-look
   latency — which step 3 has just made readable — as two populations, asleep
   and awake, under Ryan's 01:11Z ruling. The query joins `person.enter` to the
   first `body.pose` row whose `who` is his roster key, and reads
   `who_at - arrival` for the command and `received_at - arrival` for the
   body's own answer. Both are in the row now; neither was before.
3. **The first live reading of the glance**: `glances`, `glances_refused` and
   `focus_known` on `/health`, read after the restart that carries this. A zero
   in the first with a zero in the second is an empty house; a zero in the first
   with the second climbing is a glance that is not reaching the head.
