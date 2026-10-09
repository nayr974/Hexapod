# Results 146: a conversation holds the head — THE PAUSE STATE

**Box:** gx10-1. **Written:** 2026-10-06 ~07:4xZ by gx10-1's session.
**Brief:** `docs/tasks/146-conversation-holds-the-head.md` (795 lines).

> **Ryan, 2026-10-06 07:0xZ, verbatim:** *"after the current tasks are complete
> let's shut down for now"*. Both boxes stood down. gx10-2's pause state is at
> the top of results 142; this is gx10-1's.

---

## 0. THE PAUSE STATE — read this first

### 0.1 What is LIVE on the robot right now

The brain's child is on **`fb5ea164`**'s tree as published by the restart at
**2026-10-06T03:24:17.528Z** (child 903742, `NRestarts 0`). Later commits are on
origin but **NOT running**: no restart was taken after 03:24:17Z, deliberately,
because nothing landed since then changes the brain's behaviour and a restart is
a publish.

**Three knobs are OFF, each for its own measured reason, each with that reason
and its way back written into `brain.env` beside the line:**

| knob | since | why, measured |
|---|---|---|
| `BRAIN_GAZE_POLICY=0` | 01:11:43Z | the orient teleport: 91.2 deg/s against a declared 35 (`gaze_policy.py:516` teleported the slew's origin to `last_face_yaw`). **The teleport itself is now FIXED and on origin** (`fb5ea164`); the knob stays 0 because item 5's DoA sign gate is unresolved. |
| `BRAIN_SOCIAL_MOMENT=0` | 03:24:17Z | the animations' competing head pulls. Takes `social_answer` and `social_speech` with it (nested, `app.py:2363`/`:2393`) **and 142 Part 0's focus-follow** (`_raise_focus`, `moment.py:1470`). |
| the sound reflex's return | — | blocked on a physical measurement nobody has taken: `doa_deg` has **0 negatives in 101,387 rows**, so the array returns a half-plane magnitude. |

**`BRAIN_LOOK_AT_PERSONS=1` is what is tracking him** (`look.py:153`) — the
pre-autonomy behaviour, and the state Ryan asked for: *"the robot should track me
and do nothing else whenever there is active conversation"*.

**Confirmed after the disarm, per-move** (amplitude from the completion row,
duration from its `held_s`, never consecutive-pair deltas): 300 moves, mean
amplitude 2.52 deg, max 46.2 deg, **max 15.3 deg/s, 0 over the 17.5 deg/s explore
slew, 0 over 35, 0 big-and-fast** — against the thrash's 94.8 moves/min at 91.2
deg/s. A later 20-minute window **containing his speech and an emotion row** read
max 12.4 deg/s.

### 0.2 What is BUILT and on origin but INERT

* **145's head-speed budget** (`9859feed`): enforced in `body/`, and **the Pi is
  still on body 0.8.7**. Nothing in it has bounded a real head movement.
  **The wheel is HELD** — see 0.4.
* **142 Part 2** (gx10-2's, `c484c832`) and **141 commit 2**: inert until
  `BRAIN_SOCIAL_MOMENT` goes back to 1.
* **`tools/four_gates.sh`** (gx10-2's, `36a904c2`): tracked and usable.
  `--nvrm-self-test` verified on this box at ~07:0xZ from two cwds —
  `unbounded=810, bounded-since-boot=810`, which also agrees with the 810 CLAUDE.md
  records for this boot.

### 0.3 What is BUILT and NOT on origin

**NOTHING. Corrected at 08:5xZ: the `/health` surface LANDED as `642d766b`
before the stand-down closed — see section 1.** Nothing of this box's is
unpushed; `git status` is clean and `git rev-list --count origin/main..HEAD` is 0.

### 0.4 WHAT THE NEXT SESSION DOES FIRST, in order

1. ~~Land the `/health` surface~~ — **DONE, `642d766b`, four gates green (see
   section 1).** The reason it had to come first, for the record: the lease is a
   hole in the cap whose entire justification is that it is COUNTED, and the
   count was written, carried, parsed and **read by nobody** — the brain's
   `/health` body block had 12 keys with `motion_detail` absent and **0**
   consumers in `brain/src` outside the parser (the console turned out to render
   it after all, via the Raw card — section 1.1). Deploying first would have
   installed the blind spot the design exists to avoid. **So the next session
   starts at step 2.**
2. **Then the wheel**, by `~/bench-archive/body088-20261006/deploy.sh` — dry-run
   clean, app name `body` **read from the daemon** (`/api/apps/current-app-status`)
   rather than guessed, root derived with a refusal (exit 90 outside a checkout),
   and **step 6 reads the counters off the running robot** with `moving_ticks`
   named as the denominator and `leased_ticks` named as the hole.
3. **Then 146's items in their written order.** Items 4 and 5 are GATES.
4. **Not before 1–3:** any re-arm of `BRAIN_GAZE_POLICY` or `BRAIN_SOCIAL_MOMENT`.

### 0.5 RULES THAT CANNOT BE EXERCISED YET — the next session is the FIRST to exercise them

Recorded by name because the arrival-wake fault was an hour's find instead of a
week's for exactly this reason.

* **The cap has never bounded a real movement** (0.2). Every number in results 145
  is a rig figure until the deploy's step line reads otherwise.
* **The re-arm flip arms FOUR things at once** — 141's two consumers and 142 Part
  2's two inputs — and gx10-2 wrote what each zero MEANS, which is the part that
  turns a reading into a finding: **`scored` 0 beside a non-zero `answered` is the
  posteriors unfed** (the `Bid.score` no-caller fault in a new costume);
  **`plainer` non-zero in the first hour is the 30-row threshold or the roster-key
  resolver wrong, not the robot having learned something**; **`looks_raised` 0 with
  people attentive is the edge detector broken, not a quiet room.**
* **HANDED OVER UNAUDITED BY NAME** (gx10-2, 07:3xZ): whether the agenda's origins
  — becoming, loom, reverie — store a roster key or a bare NAME in
  `Candidate.target`. `_raise_for_thoughts` is a membership test against
  `present`, so **a bare name is a silently MISSED raise and never a wrong-person
  raise**, and `thoughts_raised` is the counter that would show it. Unchecked by
  either box. This is the third key-space disagreement in this subsystem after
  `turns.speaker` and `identity_states`, and it fails in the direction that looks
  like nothing happening.
* **The contract's `..._intact_or_is_absent` arm cannot fail when the writer
  stops** — the split (version as discriminator: absent is honest for an older
  body, absent WHILE 0.8.8 is a fault) rides with the `/health` surface.

### 0.6 The robot was left as it is

No restart at stand-down: the tree the brain runs is `fb5ea164`'s and that is
intentional, so the next session inherits a process whose code it can name.
`git status` clean, nothing uncommitted under `brain/`, `tests/` or `body/`.
Watchers: **0** ceiling-less pollers (nine were swept tonight, one alive 11.95
days). Transient units: none running; every receipt log is in
`~/bench-archive/<task>/receipt.log` where another session can read it.
Worktree diffs preserved at `~/bench-archive/standdown-20261006/` with a README
naming the one hazard (`hexapod-mute-cue` modifies `body/pyproject.toml`, which
collides with tonight's 0.8.7 -> 0.8.8).

---

## 1. The `/health` surface commit — LANDED, and it lifts the wheel's hold

**On origin as `642d766b`** (pre-cherry-pick `845486b3`, identical patch-id
`49f0a353`), five files, +791/−7: `brain/app.py`, `brain/body/server.py`,
`brain/body/telemetry.py` and two test files. **Four gates GREEN** on the
author's tree `4d2d48db`: lint 0, test 0 (**7,937 passed**, replay 2 passed),
test-orders 0 (7,937 x3), test-clock 0 (three `OK: the 5 known artefacts and
nothing else`), `sum-of-exits 0`, dirty 0 both ends, `.pth` unchanged. Landed
under the docs-only narrowing: the span between its receipted parent `d935a797`
and the push was **4 files, 0 non-docs**, its five files verified byte-identical
to the receipted tree, `make lint` green on the union.

**So `BRAIN_SOCIAL_MOMENT`/`GAZE_POLICY` aside, item 1 of 0.4 IS DONE: the wheel's
hold is lifted and the next session's first job is the deploy, not this.**

**The reader is `motion_detail` as a 13th key on `BrainApp.health()`'s body block
(`app.py:5152`)**, fed by `BodyTelemetry.motion_detail()` off the status branch of
`dispatch` — one `v2.parse` per 5 s, no store row (720 rows an hour saying nothing
changed is the `moving`-edge argument again). Absent, not zeroed, at BOTH levels:
`motion_detail` null when no status frame arrived, `head_speed` absent inside it
when the body sends none. **`moving_ticks` is ENFORCED as the denominator** — an
object without a readable one is refused whole and counted on
`head_speed_refused` with `last_refusal` naming it, rather than published as a
clamp rate nobody can compute. Counters selected BY NAME, `last_reason` bounded
at 200 chars, and a reader-side twin test puts `last_face_yaw`, `doa_deg` and
`who` on the frame and proves none reaches `/health`.

**THE DEAD ARM IS SPLIT, with the version as the discriminator**, and the floor
matters: `HEAD_SPEED_SINCE = "0.8.8"` is a **floor, not an equality** (0.8.9,
0.9.0 and 1.0.0 all still owe the counters — an `==` would hand every future body
the honest-absence arm and put the dead disjunction straight back), pinned
against `body.__version__`, and an unparseable `app_version` reads `None` and
**never `False`**, because "could not be read" is not "older than the budget".
**The dead arm was demonstrated, not asserted:** the pre-split assertion, typed as
it stood, PASSES against a 0.8.8 body sending no `head_speed` — exactly the state
`budget.py:305` dropping `leased_ticks` would leave.

### 1.1 Three corrections to brief 146 and to my own brief, from the files

1. **THE CONSOLE DOES RENDER IT, and my "0 renderers" was the overstatement.**
   True of named renderers (0 hits in 4,957 lines for `motion_detail`,
   `head_speed`, and also for `rest_watch`, `gaze_relay`, `sfx`, `telemetry`) and
   **false of the page**: `GET /api/health` embeds `BrainApp.health()` WHOLE under
   `brain` (`brain/console/health.py:340`) and the Health page prints it in its
   **Raw** card (`index.html:4771`). **So this commit put the counters in the
   console with no console change — three readers with the deploy's step 6.** No
   tile was added, deliberately: a tile means building a body-health panel from
   scratch, not adding a row to one.
2. **My `health.py:158/360` citations were BODY-side** (`body/motion/health.py`).
   The brain's `/health` is `BrainApp.health()` at `app.py:5084`;
   `brain/console/health.py` is a different endpoint that reshapes it.
3. **The body block already HAD a staleness convention** — `gaze_relay`'s
   `last_push_age_s` — so the brief's "if none exists, say so" branch did not
   apply. It was followed, and split into TWO ages because one cannot separate
   *no frame arrived* from *the body is talking and the budget is not in what it
   says*: `last_status_age_s` (any frame) and `head_speed_age_s` (absent when no
   counters are held), both clamped at zero against a wall clock stepping back.

### 1.2 An instrument fault inherited, named and NOT fixed

**`tools/four_gates.sh` copies `/tmp/test-clock.$d.log` with no mtime check**, so
a receipt taken while another session's logs sit at that fixed shared path would
archive theirs as its own. This commit's author verified its three by hand
(each log's mtime crossed its own run start) and **found that before its first
run the three logs were somebody else's, stamped 05:47/05:54/06:01Z**. The
script is gx10-2's this session and the fault is left named rather than patched
at a stand-down. **Anyone reading an archived clock log from a receipt before
this is fixed checks its mtime against that receipt's start.**

---

## 2. The incident this brief came out of

Ryan, within forty minutes: *"the robot's head has started making large fast
movements randomly"* / *"I think It does it after emotion animations complete"* /
*"it was looking back and forth between me and another object Now, it is just
staring away from me"*. **One cause, three symptoms**, and the brief has the
reading: the policy rows carry **one distinct `who` across all fifteen rows and it
is his own key**, zero `person.key_migrated`, so the brain was following him
correctly the whole time — and the emotion specs are **competing weighted pulls
on the same channel** (`bus.py:109-120`), not an offset, with `happy`'s head pull
carrying **weight 2.0 and the comment "to dominate gaze tracking"**, `thinking`'s
two static pulls commented **"eyes lowered (+pitch = down)"** and **"look
off-axis"**, and `curious`'s **48.7 deg at 0.2 Hz**. His console observation
agreed independently and was a valid census — the console renders the roster per
person, so a phantom would have shown.

**He guessed it first** (*"I'm guessing it's related to looking around and emotion
animations"*) **and I told him it was refuted**, on an agent's conditional-lift
read over a window in which he had barely spoken — no replies, no emotions, no
sway. **A null result from a window in which the suspected trigger never occurred
is not evidence of innocence.** That is the night's most expensive instrument
fault and it is 146's "every acceptance window must CONTAIN the trigger" rule.

---

## 3. ITEMS 1 AND 2 BUILT — the conversation hold

**Box:** gx10-1. **Written:** 2026-10-08 ~07:xxZ by gx10-1's session.
**Commit:** `d2a750eb` (tree `0db71fa2`), three files, +1104/−1.
**Slice boundary:** brief 146 **items 1 and 2 only**, which the brief itself names
as "one commit and the minimum that lets `BRAIN_SOCIAL_MOMENT` go back to 1".

### 3.0 What the brief asked, against what was built

| brief item | state | why |
|---|---|---|
| **1. ONE reading: "a conversation is active, and its person is X"** | **BUILT** | composed in `MomentTask.tick` from the two halves that existed, pushed down onto `GazeRelay` as a hold, consulted in `set_policy` |
| **2. The exception budget: at most one brief glance** | **BUILT** | `HOLD_GLANCE_BUDGET = 1`, per episode, keyed so an untargeted offer cannot walk past it |
| **3. The animation hand-back** | **NOT BUILT, and not startable** | the brief's own ordering: "NO HAND-BACK FIX BEFORE THE INSTRUMENT" (145 §5a's commanded-goal instrument, which does not exist). See 3.7 |
| **4. GATE: 145's body cap, items 1–4** | **CLOSED by 145** | body 0.8.8 on the robot since 06:26:55Z; `cap_deg_per_s` 61.25, `head_speed_expected` True — **and `moving_ticks` 0, so every other budget counter is still meaningless.** See 3.6 |
| **5. GATE: the DoA sign, measured** | **OPEN — needs Ryan at the robot** | no agent can close it. But there is a live route for it nobody had named: see 3.8 |

### 3.1 The reading, and where it lives

```
WHETHER  conversation.state != CONVERSATION_IDLE   scene.conversation_block
WHOM     best_focus(present)                       the same call Moment.tick makes
                                                   one line later to target Follow
```

Composed in `MomentTask.tick` — the one place that already reads the scene and
holds the `Moment` — and **pushed down onto the relay as a hold the social layer
sets each tick.** No new reading, no new source of truth, no new knob
(RYAN-DECISIONS 41). No new rows: counters only, which is brief 146's own
constraint.

**WHY AT `set_policy` AND NOT IN THE THREE ASKERS.** It is 145's shape
deliberately. `set_policy` is the single entry for every brain-side policy
writer — the orient reflex (`orient.py:112`), the answerer's glance
(`bid.py:492`) and the moment (`moment.py:801`) — so a conversation check written
into `orient.py` and again into `bid.py` is two callers to get right and a third
one next month. One hold at `set_policy` is one.

**WHY `body/` HOLDS IT AND `social/` SETS IT.** `body/` must not import
`social/`; `social/` already imports `body/` the other way. So the social layer
pushes the DECISION down — who, and until when — and nothing of the focus bands,
the scene or the conversation vocabulary appears in `body/`.

### 3.2 The vocabulary is CLOSED, by policy kind

| kind | the hold | reason |
|---|---|---|
| `follow`, `away` | **KEEPS** | the moment's own two renderings of the openness table. `withdrawn` outranks `engaged` by design 3.3 ("a person's focus must not cancel it"), so a hold that refused the moment's own `Away` would overrule the design from underneath |
| `glance` | **BUDGETED** | item 2's exception, one per episode |
| `explore`, `orient` | **REFUSED** | both take the head off the person by definition, and neither can see a conversation |
| anything else | **REFUSED**, not passed | the hold exists to stop writers nobody enumerated |

`HOLD_KEEPS | HOLD_BUDGETED | HOLD_REFUSES` is asserted **EQUAL** to the set of
`gaze_policy.Policy`'s five `kind`s, and the three asserted **disjoint**. A sixth
policy kind goes RED here rather than falling into whichever default the code
happens to have — `FOCUS_RAISED_REASONS`'s arrangement, for its reason.

### 3.3 The idle period is 814 s, DERIVED, and the expiry is what carries it

`moment.hold_window_s(f)` is `decay`'s inverse:

```
hold_window_s(f) = FOCUS_HALF_LIFE_S * log2(f / FOCUS_TRAILING_F)

measured in the live venv against the module:
  FOCUS_HALF_LIFE_S   = 407.0746346570172   (derived at rows.py:323 from the
                                             300 s crossing, never typed)
  hold_window_s(1.0)  = 814.1492693140344
  band(decay(1.0, 300.0))                   -> high      (F = 0.600000)
  band(decay(1.0, 814.1492693140344))       -> trailing   (F = 0.250000)
  band(decay(1.0, 814.1592693140344))       -> silent
  hold_window_s(FOCUS_TRAILING_F)           -> 0.0        (never negative)
```

**300 s is the wrong threshold for what the sequence asserts, and brief 142
Part 2 and brief 146's first draft both made that slip.** At 300 s the level
leaves the HIGH band, so the openness stops being `engaged` — and `render`'s
trailing arm **still returns Follow** ("follow, with a look aside every 6-12 s",
design 3.1). Looking around resumes only when `F` crosses `FOCUS_TRAILING_F`, at
814 s. The two differ by eight and a half minutes.
`test_AT_FIVE_MINUTES_OF_SILENCE_THE_HEAD_IS_STILL_HIS` pins that explicitly.

**AND NOTHING TYPES THE NUMBER.** `test_THE_IDLE_PERIOD_IS_DERIVED_FROM_THE_BANDS_and_never_typed`
walks the **AST** of `hold_window_s` and `MomentTask._hold_head` and asserts no
numeric literal equals `FOCUS_HALF_LIFE_S`, `FOCUS_FOLLOW_CROSS_S`,
`FOCUS_FOLLOW_F`, `FOCUS_TRAILING_F` or `hold_window_s(1.0)`, and that the only
literals those two functions carry are `{0.0, 1.0}`. A first version scanned the
TEXT and went red on the word "814" in a docstring that is there on purpose —
a text scan cannot tell prose that explains a derivation from code that
short-circuits it, and the AST can.

**PUSHING THE EXPIRY RATHER THAN A TTL IS WHY THERE IS NO NUMBER TO GUESS.**
`MomentTask` is **hook-driven** (`moment.py:1142`'s registration fires only when
`social.scene` CHANGES), so there is no tick period to size a TTL against — and a
hold with no expiry at all is exactly the stuck state brief 146 names as the price
of its option (A). The relay holds an expiry it did not compute and compares it to
its clock, so a ticker that dies releases the head at the instant the person's
level would have decayed out of the trailing band, rather than holding it for ever
or dropping it early.

The hold's three clauses:

* **ARM** — an active conversation and a person to hold onto. Never armed without
  a conversation: a person merely present, or one who has looked twice, is not
  somebody the robot is talking with, and Ryan's sentence is about conversation.
* **SUSTAIN** — already in force on the same person, and their level has not
  fallen out of the trailing band. **This is what carries the hold through the
  idle period**, which is why there is no second mechanism.
* **RELEASE** — nobody present to hold onto, or the level has gone silent.
  Explicit as well as timed, because the social layer can know the hold is over
  before the clock does: a person who left the roster has no level to wait out,
  and holding the head on an empty chair for 814 s is not what he asked for.
  `test_THE_HOLD_IS_RELEASED_WHEN_HE_LEAVES_rather_than_held_on_an_empty_chair`.

### 3.4 Item 2's amount, and its reason

**`HOLD_GLANCE_BUDGET = 1`, per conversation episode**, with an episode being the
hold's own continuous span — a new one on arming from released, and a new one on
arming for a DIFFERENT person, because a conversation with somebody else is a
different conversation and gets its own glance.

The reason, recorded as the brief requires: the census of the staring window
measured **five `follow -> glance -> follow` round trips at 1.05 s in fifteen
minutes**, about one per three minutes, and the budget's job is to keep it there
when the openings are denser. **The honest consequence, stated rather than
smoothed: for an episode longer than about three minutes this is TIGHTER than
what was already live**, and for the 814 s the hold can last it is about 4.5x
tighter. Raising it is the one integer, and the trade is Ryan's on sight.

The keying is **142 Part 4's**: the subject is "the person when there is one and
the faculty's origin when there is not", so an untargeted glance spends the same
budget under `HOLD_UNTARGETED` rather than walking past an `isinstance(who, str)`
guard — which is 142 Part 4's own fault, where fourteen untargeted curiosities in
one tick were fourteen acts.

### 3.5 THE TESTS, and the trigger beside every refusal

`tests/rules/test_social_conversation_hold.py`, **14 cases, A SEQUENCE AND NOT A
PREDICATE.** Driven through the production entry points, with a **real
`GazeRelay`** and a real `Hub` — the `_Relay` stub three other test files use
correctly for questions about the moment cannot see this bound at all and would
pass whatever `set_policy` did.

| arm | driven through | trigger PROVED by |
|---|---|---|
| the turn | a `runs` row in `RunEngine._append_run_row`'s shape | `conversation.state == to_robot`, `F == 1.0` on the KEY |
| explore | `set_policy` at the chokepoint | see the finding in 3.5a |
| orient | `OrientReflex.feed`, two paired samples at `MIN_OFF_DEG * 1.5` | the reflex's OWN counters: `samples 2, near 0, unpaired 1, face_on_slot 0, busy 0, refractory 0, orients 0` — the reading passed every gate the reflex owns, so the refusal is the hold's |
| glance | `Answerer.initiate(rung=RUNG_COMPOSED)` | the act row is written and `hold_glanced` moves |

**EVERY ACCEPTANCE WINDOW CONTAINS ITS TRIGGER** (brief 146's build requirement,
out of the night's most expensive instrument fault). `hold_offers` is the
denominator and exists for that reason, and the sequence test asserts
`hold_offers == hold_kept + hold_refused` and `hold_offers > hold_refused`
**before** any verdict. A refusal count with no trigger count is not a reading.

#### 3.5a TWO FINDINGS FROM WRITING THE ARMS

1. **No production writer offers `Explore` during an engaged conversation
   today.** `render` cannot produce one while the band is high, and `Explore`'s
   own cadence (`gaze_policy.py:753`, `self._next_goal_at = at + ...`) picks
   GOALS without passing through `set_policy` at all. So that arm is driven at
   the chokepoint, and the hold exists so that a writer which *does* offer one
   cannot move the head. Said here rather than left as a test that looks like a
   shortcut.
2. **The ANSWER path's glance can never reach the relay while the policy is
   `follow`**, because `rung_for` already declines rung 0 there (`bid.py:118`,
   `:123-124`: "a glance at someone the head is already following is a no-op the
   person cannot see"). The glance offers that DO reach the relay during a
   conversation come from the **INITIATE** path at rung 2 (`Answerer.initiate`
   -> `compose(2)` -> `_glance`), reached from `perform.perform`. An upstream
   narrowing, not a second bound — and it means the budget's live trigger is
   rung-2 initiations, of which there are **none today** because
   `BRAIN_SOCIAL_MOMENT=0` gates the whole block.

#### 3.5b THE REVERSE-APPLY RED — the defect reproduced, not a mutant caught

Two forms, and only the second is worth anything.

**(a) Both source files back to the parent** — 1 collection ERROR,
`ImportError: cannot import name 'HOLD_BUDGETED'`. A red, and a red about the
test file's imports rather than about the robot.

**(b) The surgical reverse-apply: the one call line deleted, so the hold exists
and nothing arms it — which is exactly the pre-change world.** Anchor count
asserted 1 before the mutation, the `.pyc` dropped and the source mtime pushed
forward (the same-second bytecode trap). **10 of 14 red**, and the sequence
test's FIRST failure is the behaviour:

```
>       assert rig.relay.set_policy(Explore(), now=rig.clock.at) is False
E       AssertionError: assert True is False
E        +  where True = set_policy(Explore(period_s=(16.0, 40.0), checkin_s=(30.0, 90.0),
                                            checkin_dwell_s=1.5, kind='explore'), now=1000.0)
```

The commanded goal leaves his face mid-conversation, in one line, in the units he
complained in. **An earlier draft of the sequence asserted `hold.in_force` at
that point and went red with "the hold is not armed"** — true, and a statement
about the fix's own bookkeeping rather than about the robot. The arms were
reordered so the first red names the behaviour. The four that stay green on the
mutant are the pure pins (the derivation, the vocabulary, the refusal map, the
way back), which do not depend on the wiring; that is the correct split and not a
gap.

### 3.6 ONE DEFECT OF MINE, caught by `make lint` and by nothing else

The first version named the task's counter **`self.held`** — and `self.held`
**already exists** as task 139's gate counter ("candidates it is holding for a
better moment", `moment.py:1084`, incremented at `:1434`, read into the
`social.initiate` row at `:1364`). So:

* `__init__` rebound 139's attribute to 0 on construction — harmless by luck,
  since both start at 0;
* `describe()` ended with **two `"held"` keys in one dict literal**, where the
  later wins — so `/health` would have reported *this* hold under 139's name with
  **139's reading gone**, and the `social.initiate` row's `held` field would have
  carried a mixture of two counters.

**Nothing else in the stack could have seen it.** Both are ints, both only climb,
neither has a test asserting its value against a known scenario, and the whole
suite is green either way. `ruff`'s **F601** (*Dictionary key literal `"held"`
repeated*) is the only instrument that fired. Renamed `hold_ticks` /
`hold_releases` / `hold_episodes`, with the collision written into the constant's
own comment so the next reader does not re-make it. **This is "a counter whose
MEANING changes under the same name is the instrument arriving in disguise",
caught at the only moment it was cheap.**

### 3.6a The denominator for item 4, printed before any verdict

Read from `curl -s http://127.0.0.1:18792/health` -> `body.motion_detail` at
2026-10-08T06:30Z, with body 0.8.8 live on the robot:

```
app_version 0.8.8   head_speed_expected True   head_speed_missing False
head_speed_frames 44   head_speed_refused 0   last_refusal None   statuses 163
head_speed: cap_deg_per_s 61.25  headroom 1.75
            moving_ticks 0  clamped_ticks 0  clamped_moves 0  leased_ticks 0
```

**`moving_ticks` IS 0, SO EVERY OTHER BUDGET COUNTER IS MEANINGLESS.** The cap is
armed and has not yet bounded a real head movement, because nothing is moving the
head: `BRAIN_GAZE_POLICY=0` and `BRAIN_SOCIAL_MOMENT=0`. A line claiming anything
about `clamped_moves` before `moving_ticks > 0` is a false reading, and the
re-arm is what will produce the first real denominator — **which is the sense in
which this slice is what makes 145 measurable.**

### 3.6b CORRECTION TO 3.6a, 2026-10-08T07:52Z: `moving_ticks` IS NO LONGER 0, AND 145'S CAP HAS FIRED

3.6a above is a reading taken at **06:30Z** and it is stale. **It is left standing
as what was true then, with this beside it** — the instrument did not break, the
quantity moved.

Two reads of `body.motion_detail.head_speed`, twenty seconds apart, off the same
brain child (432341, up since 06:17:00Z) and the same body (`app_version 0.8.8`,
`head_speed_expected True`, `head_speed_refused 0`):

```
07:51:48Z   frames 1012   moving_ticks 213783  clamped_ticks 16  clamped_moves 2
07:52:08Z   frames 1016   moving_ticks 214728  clamped_ticks 16  clamped_moves 2
            cap_deg_per_s 61.25   headroom 1.75   leased_ticks 0
            peak_refused_deg_per_s 78.5
            last_reason "head.yaw 62.5 deg/s over the 61.25 deg/s cap"

delta over 20.03 s: moving_ticks +945 = 47.2/s -- the integrator's own rate, so
the head is moving essentially CONTINUOUSLY, not in bursts.
```

**THE DENOMINATOR EXISTS NOW, SO THE OTHER COUNTERS MEAN SOMETHING FOR THE FIRST
TIME:**

* **145's cap has bounded two real head movements** — `clamped_moves 2`,
  `clamped_ticks 16`, with `last_reason` naming the quantity and both sides of
  the comparison. Every figure in results 145 was a rig figure until this read.
* **`leased_ticks` is 0**, so neither of the two leased gestures (`LookVoice`
  125.75 deg/s, `ConfusedShakeVoice` 335.43 deg/s) was involved. **The hole in
  the cap has not been used at all**, which is the one thing its "it is counted"
  justification needed somebody to actually read.
* **`peak_refused_deg_per_s` is 78.5**, well over the 61.25 cap and well under
  the incident's 91.2 (ledger) / 144.37 (instantaneous). It is a **high-water
  mark**, not a distribution, and 2 clamped moves against 214,728 moving ticks
  is a rate of essentially nothing — **this is not a thrash.**

**AND I CANNOT ATTRIBUTE THE 78.5 TO A WRITER FROM THIS SURFACE, so I do not.**
What is armed right now is `BRAIN_LOOK_AT_PERSONS=1` (plain tracking,
`look.py:153`) with `BRAIN_GAZE_POLICY=0` and `BRAIN_SOCIAL_MOMENT=0`, so the
relay runs `Follow(None)` and there is no `OrientReflex` in the process at all
(`app.py:2316`). `leased_ticks 0` rules out the two leased gestures. That leaves
**two candidates and the row cannot separate them**: the plain face-tracking path,
and the **emotion tap, which is behind no knob** (`app.py:2170`, constructed
unconditionally — the brief's own most important correction). Naming one would be
the "reasoning from the quantity beside the one wanted" fault.

**What this does say plainly:** results 146 §0.1 recorded the post-disarm plain
tracking at *"max 15.3 deg/s, 0 over the 17.5 deg/s explore slew"*. Something on
that path has since reached **78.5 deg/s**, five times that figure and over the
cap, with the social gaze still off — **so the writer that produced the 78.5 is
one 146 does not touch, and 145's cap is what caught it.** Which writer it is, and
over what window, is a measurement for the re-arm's step line (the arm that
CONTAINS the trigger), not a guess for this section.

### 3.7 ITEM 3 IS NOT STARTABLE, and the reason is the brief's own ordering

The emotion specs' head pulls are what actually moved the head on 2026-10-06, and
**they do not pass through `set_policy` at all** — they are applied on the Pi,
below the brain, through `motion/bus.pull` as competing WEIGHTED pulls on the same
channel. So the hold this slice builds does not touch them, the policy row goes on
truthfully reading `follow id:Ryan` while an animation has the head somewhere else,
and **that is stated in `_hold_head`'s own docstring rather than left for a reader
to discover.**

The brief gates item 3 on 145 §5a's commanded-goal instrument in those words:
**"NO HAND-BACK FIX BEFORE THE INSTRUMENT"**, because without it `commanded`
cannot be told from the blended equilibrium in the record. That instrument does not
exist. **Item 3 was not started, and the architectural choice (A)/(B)/(C) was not
made**, because making it is a change to how the robot *expresses* and the brief
says in terms that it is Ryan's to overrule on sight — recorded here as owed, with
the brief's own recommendation ((B) now, (C) underneath, (A) not taken) unchanged
and unexecuted.

### 3.8 ITEM 5: a live route for the measurement that nobody had named

Item 5 needs Ryan at the robot and no agent can close it. But the Pi daemon's own
`openapi.json` (98 routes, read 2026-10-08 ~07:0xZ) carries
**`GET /api/state/doa`**, which reads the DoA directly rather than through the
`body.doa` ledger rows — so the left/right measurement can be taken as a live
read loop while he makes a sound on each side, instead of after the fact.

Read three times, one second apart, with the room quiet:

```
GET http://192.168.88.2:8000/api/state/doa   code=200 bytes=4   body: null
```

**And that null is NOT evidence about the sign.** It is a null from a window in
which the trigger never occurred — nobody made a sound — which is the exact fault
this brief was written around. It establishes only that the route exists and
answers. The gate stands.

Beside it, `GET /api/state/present_head_pose` answers 200 with the head's
**actual** pose (`yaw 0.0443 rad` at the read) — which is the measured pose and
**not** the commanded goal, so it is not 145 §5a's instrument either. Named here
so the next reader does not mistake it for one.

### 3.9 WHAT THE BRIEF AND THE RE-ARM PROMPT GOT WRONG AGAINST THE FILES

Checked by reading every cited line out of `ba4c9e51` in one call.

**Right, exactly:** `app.py:2363` / `:2393` (the nesting, to the line),
`app.py:2170` (the unconditional emotion tap), `orient.py:112`,
`gaze_relay.py:636`, `gaze_policy.py:136`/`:143`/`:170`/`:301-316`/`:508`/`:621`/
`:721`/`:753`, `rows.py:363` (`FOCUS_LOOK_REACHES`), `look.py:153`.

**Drifted — every one of them in `social/`:**

| the brief says | it is actually at | what it is |
|---|---|---|
| `MomentTask._tick` at `moment.py:1095` | `MomentTask.tick` at **`:1129`** | **and there is no `_tick`**; `:751` is `Moment.tick`, a different method on a different class |
| `_raise_focus` at `moment.py:1470`, called at `:1107` | **`:1586`**, called at **`:1142`** | |
| the moment's `set_policy` at `moment.py:787-788` | **`:801`** | |
| `band()` at `moment.py:101` | **`:102`** | off by one |
| `best_focus` defined `:520`, called `:748` | **`:533`** | |
| `render` at `moment.py:250` | **`:263`** | |
| `glance_aside_period_s` defined `:279`, exported `:428` | **`:292`**, exported **`:441`** | the brief already corrected 145's `:422` to `:428`; it has moved again |
| `Moment.migrate` at `moment.py:545` | **`:558`** | |
| `Answerer._glance` at `bid.py:426-436`, `set_policy` at `:431`, dwell at `:429` | **`:487`**, `set_policy` at **`:492`**, dwell at **`:491`** | |
| `FOCUS_FOLLOW_F` at `rows.py:266`, `FOCUS_TRAILING_F` at `:267` | **`:269`**, **`:270`** | |
| `FOCUS_FOLLOW_CROSS_S` at `rows.py:319`, half-life at `:320` | **`:322`**, **`:323`** | |
| `GLANCE_ASIDE_DWELL_S` at `rows.py:332`, `HIGH_S` `:333`, `TRAILING_S` `:334` | **`:401`**, **`:402`**, **`:403`** | a 69-line drift; the brief had already moved these one line off 145's citation |

None changes a conclusion — every constant and every mechanism the brief
describes is in the file it names, with the value it names. The citations are
simply a day stale, which is what the rule predicts.

**The re-arm prompt, verified claim by claim:**

1. **body 0.8.8 on the robot — TRUE.** `app_version 0.8.8`, `cap_deg_per_s`
   61.25, `head_speed_expected True`. And **`/api/status` on the Pi daemon is
   indeed not a route**: 404, 22 bytes, and absent from the daemon's own
   `openapi.json` (98 routes listed, `/api/status` not among them).
   `/api/apps/current-app-status` answers 200 with `{"state":"running"}` for app
   `body`. The daemon is at **192.168.88.2:8000**, not on the 10.0.0.x LAN.
2. **`moving_ticks` is 0 — TRUE.** See 3.6a.
3. **The restart and the knobs — TRUE, read from the CHILD and not the wrapper.**
   The brain unit's `MainPID` is 432332 (the `uv run` wrapper, 0 fds on the
   store); the brain is **432341**, found by a `/proc` walk and confirmed by 3 fds
   on `hexapod.db`, started `2026-10-08 06:17:00 UTC`. Its environ, parsed one
   name at a time: `BRAIN_GAZE_POLICY=0`, `BRAIN_SOCIAL_MOMENT=0`,
   `BRAIN_SOCIAL_ANSWER=1`, `BRAIN_SOCIAL_SCENE=1`, `BRAIN_LOOK_AT_PERSONS=1`.
   **And `BRAIN_SOCIAL_ANSWER=1` is inert exactly as the brief says**, verified
   against the file: `if cfg.social_answer:` at `app.py:2393` sits inside
   `if cfg.social_moment:` at `:2363`.
   *One fault of mine inside that read, recorded:* my first attempt read
   `/proc/$MAIN/task/$MAIN/children` with `ls` instead of `cat`, got the path
   back instead of its contents, and printed `BRAIN_GAZE_POLICY=(absent)` for all
   five names over a `/proc//environ: No such file or directory` — five confident
   "(absent)" readings from a file that was never opened. Discarded and re-read
   rather than reported.
4. **The dead fabric — TRUE in the code that runs.** `192.168.200.x` survives in
   the tracked tree only as **dated comments** (`gateway_voice/config.py:148`,
   `answering.py:55`), in `deploy/` docs and scripts, and in `bench/` records. No
   live default. 375 files match overall, all history.
5. **`origin/main` was `ad89e9bf` — ALREADY STALE when I read it.** It was
   `411151c5` by 06:38Z and `ba4c9e51` by the time the receipt started; both
   spans are docs-only (`git diff --name-only`: `docs/` and `CLAUDE.md` alone, 0
   code paths), so the union question does not arise. This commit is based on
   **`ba4c9e51`** and is a single commit on top of it.

### 3.10 THE TWO PINS I WAS WARNED ABOUT — neither was touched

* **`FOCUS_RAISED_REASONS` asserted EQUAL at five names** (gx10-2, 142 Part 2).
  **Untouched.** Item 1 adds no reason `F` rises for: the hold reads
  `best_focus` and the conversation state and raises nothing. The pin stands at
  five names and `test_THE_SOUND_INPUT_IS_ABSENT_AND_THAT_IS_RECORDED_not_forgotten`
  is green on this tree.
* **`FOCUS_LOOK`'s deliberate 8-float-step epsilon and the strict
  `FOCUS_LOOK * FOCUS_LOOK_REACHES > FOCUS_FOLLOW_F`.** **Untouched**, comment
  and all. `FOCUS_FOLLOW_F` is not moved by this commit, so neither the epsilon
  nor the margin re-derives. `social/rows.py` is **not in this commit's diff**.

The brief's own float note points at the rule that DOES apply here, and it is
satisfied: `hold_window_s` reaches its threshold by **multiplication and a
logarithm**, not by repeated addition, so it needs no epsilon argument. The one
place a float step could matter is the expiry's edge, and the test asserts the
pair across it (`trailing` at the window, `silent` just past it) rather than
asserting a single side.

### 3.11 What a restart or a knob flip is still needed for

**Nothing in this commit is live, and nothing in it can be made live by this
session.** The brain's unit runs `uv run brain` from the live working tree, so
the hold reaches the robot only when (a) the commit is on origin and pulled into
the live tree and (b) the brain is restarted behind the quiet gate — and even then
it does nothing until `BRAIN_SOCIAL_MOMENT=1`, because `MomentTask` is not
constructed at 0 and `_hold_head` has no caller. **A knob declared and read is not
a knob consulted.**

The brief's re-arm order is unchanged by this commit and is **two separate gated
restarts, not one**:

1. `BRAIN_SOCIAL_MOMENT=1` first — which arms the answerer with it (`:2393`
   nested in `:2363`), and therefore arms 141's two consumers and 142 Part 2's
   two inputs on the same flip. Measured over a window that **CONTAINS replies**.
   The step line owes, beyond the knobs and the first rows:
   * `MomentTask.describe()`'s `scored` beside `answered` — `scored` 0 with
     `answered` above zero is the posteriors unfed;
   * `Answerer.describe()`'s `plainer`, which **must be 0 for a long time** —
     non-zero in the first hour is the threshold or the resolver wrong, not the
     robot having learned something;
   * `looks_raised` 0 with people attentive is the edge detector broken;
   * **and now `hold_ticks` / `hold_releases` / `hold_episodes` on the same
     surface, with `body.gaze_relay.counters.hold_offers` as the denominator of
     every `hold_refused_*`.** `hold_ticks` 0 with `focus_raised` above zero is
     this item broken. `hold_refused_*` all 0 with `hold_offers` 0 is an idle
     window and says nothing.
2. `BRAIN_GAZE_POLICY=1` only after item 5's answer. **Note that until that
   second flip, the hold's refusals cannot fire for `explore` or `orient` either:
   with the gaze policy off the relay runs `Follow(None)`, the orient reflex is
   off, and the only writer is the moment's own `Follow`.** So the first flip
   exercises the hold's KEEP arm and its glance budget, and nothing else — which
   is worth saying before somebody reads four zeros as the hold working.

### 3.12 What I deliberately did not do

* **Item 3** — gated by the brief on an instrument that does not exist (3.7).
* **The (A)/(B)/(C) architectural choice** — it is a change to how the robot
  expresses, which the brief says is Ryan's to overrule on sight, and making it
  inside the item that is blocked anyway would be deciding it in the dark.
* **Wiring `glance_aside_period_s`** — the brief leaves it unwired and says why;
  what 146 owns is the budget any future glance-aside spends from, which is built.
* **Any patch to the DoA sign** — the brief says "propose no patch in this brief",
  and if item 5 comes back "the array genuinely has no sign" the honest shape is
  that the input is RETIRED, not pending.
* **Any edit to `social/rows.py`, `test_social_focus_inputs.py`,
  `emotion_specs.py` or `shell/audio.py`** — 3.10.
* **`tools/four_gates.sh`'s `nvrm-zero-check`**, which still carries the
  literal-quote `date -u -d \"$(uptime -s)\"` form inside its `--since`, a
  different form from the fixed reader three lines above it. It is gx10-2's file
  and its fault is named rather than patched mid-receipt — see the caveat in the
  gates table.
* **No push, no restart, no deploy, no knob flip** — the brief for this session
  reserves all four.

### 3.13 A SUBSTANTIVE CORRECTION TO BRIEF 146: (C) DOES NOT BOUND THE SWAY

**Brief 146 item 4 says, in terms:** *"145 item 2's angular-speed cap would have
refused `curious`'s 61.2 deg/s target rate as readily as the orient step, because
it bounds speed whatever the writer."* **That is false, and in both readings of
the quantity.**

```
145's cap            = max(17.5, 35.0) * 1.75              = 61.25  deg/s
                       (budget.py:194; /health reads 61.25)
curious TARGET rate  = 2*pi*0.2*0.85 rad/s                 = 61.200 deg/s
                       (brief 146's own arithmetic, correct)
curious REALISED     = peak |head.yaw v| over 200 ticks of
                       the real integrator at 47 Hz        = 55.10  deg/s
                       (budget.py:80, measured on this box 2026-10-06)

cap / target   = 1.00082   -> the cap PASSES it, by 0.050 deg/s (0.08%)
cap / realised = 1.1116    -> the cap PASSES it by 11.2%
```

**And the near-miss against the target rate is not a coincidence.** The brief's
own figure for the sway is "1.75x" the orient slew — and 1.75 **is the
headroom**, so `cap = 35 * 1.75` and `target = 1.75 * 35` are the same number to
three figures. The cap could not have refused the sway without refusing the
constant it is derived from.

**More than that: the sway is what SIZED the cap.** `budget.py:76-80` names
`H >= 1.574` as *"the bound that chose 1.75"*, derived from `curious`'s measured
55.10 deg/s, with its own sentence: *"A cap below that slows a shipped
emotion."* **145 deliberately sized the headroom to PERMIT the sway.** The cap
was built to refuse the orient teleport (91.2 deg/s by the ledger, 144.37
instantaneous), and the sway sits comfortably inside it by construction.

**What this changes.** Brief 146 recommends "(B) now, (C) underneath it, (A) not
taken", where (C) is 145's cap bounding the sway's speed. **(C) is not underneath
(B) for the sway at all** — it bounds the teleport and the lease-less fast
writers, and it passes `curious` by 11% on purpose. So for symptom 3 ("looking
back and forth between me and another object") **(B) is not belt-and-braces; it
is the only one of the three options that would do anything**, and the brief's
layering argument is the one part of its mechanism reading that does not hold.
The brief is right that (C) does not fix the STATIC pulls; it is also wrong that
(C) bounds the oscillating one.

Recorded rather than acted on: item 3 is gated and the (A)/(B)/(C) choice is
Ryan's. But whoever makes it should make it knowing that (C) is not a floor under
(B) here.

**AND IT IS NOT MY ARITHMETIC AGAINST THE BRIEF — A LANDED TEST ASSERTS THE
OPPOSITE OF THE BRIEF'S CLAIM, AND IT IS GREEN ON THIS TREE.**
`tests/body/motion/test_head_speed_budget.py:193`,
`test_bound_two_the_headroom_clears_the_fastest_continuous_path`, drives the real
`EmotionVoice('curious')` at `MAX_INTENSITY` through 200 ticks of the real
integrator twice — once bare, once with `HeadSpeedBudget()` in the path — and
ends:

```python
    assert capped == pytest.approx(peak, abs=0.01), "the cap changed `curious`"
```

So the tree carries an explicit, passing assertion that **the cap does not change
`curious`**, written by this box on 2026-10-06, three days before brief 146 said
the cap "would have refused" it. The brief and the test cannot both be right, and
the test is the one that drives the code.

It also re-runs the 55.10 figure rather than quoting it — "because a quoted
measurement is a comment" — which is why this correction was cheap to establish:
the measurement was already executable.

### 3.14 TWO MORE THINGS THE RE-ARM NEEDS, read from `app.py` rather than remembered

**(1) THE TWO KNOBS HAVE OPPOSITE PARSER POLARITIES, AND THE RISKIER ONE FAILS
OPEN.** Read from the file:

```
app.py:1337   social_moment=_on(get("BRAIN_SOCIAL_MOMENT")),      ALLOWLIST
app.py:1331   gaze_policy=_flag(get("BRAIN_GAZE_POLICY"), False),  DENYLIST
```

`_on` (`app.py:823`) accepts only `1/true/yes/on`, so **a typo in
`BRAIN_SOCIAL_MOMENT`'s VALUE leaves it OFF** — fails safe. `_flag`
(`app.py:812`) returns False only for `0/false/off/no/''`, so **a typo in
`BRAIN_GAZE_POLICY`'s VALUE turns it ON** — `BRAIN_GAZE_POLICY=00` reads ON.
All four social knobs use the allowlist; `BRAIN_GAZE_POLICY` and
`BRAIN_LOOK_AT_PERSONS` use the denylist.

**That is backwards from the risk ordering this brief wants.** The knob that
fails open is the one gated on item 5's **unmeasured** DoA sign, whose reflex can
only ever aim positive of where the head already is. Worth one extra read of the
value's exact bytes when that line is edited — which is the main session's edit,
not this one's.

**(2) WITH `BRAIN_GAZE_POLICY=0` THE HOLD'S `explore` AND `orient` ARMS CANNOT
FIRE AT ALL.** `app.py:2310` builds the relay with `boot_policy(cfg.gaze_policy)`,
which is `Follow(None)` at 0, and `app.py:2316`'s `if cfg.gaze_policy:` is what
constructs `OrientReflex` at `:2322` — so with the gaze policy off there is no
orient writer in the process and no explore policy to render.

So the FIRST re-arm flip (`BRAIN_SOCIAL_MOMENT=1`) exercises **the hold's KEEP arm
and its glance budget, and nothing else.** `hold_refused_explore` and
`hold_refused_orient` will read **0 against a real `hold_offers`**, and that zero
is the knob being off, not the hold working. Said here so nobody reads four zeros
as a passing acceptance window — which is this brief's own rule about every
window containing its trigger, applied to the re-arm's own step line.

### 3.15 TWO PROPERTIES WORTH RECORDING, and ONE RESIDUAL RISK of my own

**(a) The expiry is a FIXED POINT under refresh.** Because the window is
`decay`'s inverse, refreshing it from a level that has itself decayed lands on the
same instant:

```
refreshed at t0+   0.0: level 1.000000 -> until t0+814.1493
refreshed at t0+   1.0: level 0.998299 -> until t0+814.1493
refreshed at t0+ 100.0: level 0.843433 -> until t0+814.1493
refreshed at t0+ 500.0: level 0.426827 -> until t0+814.1493
refreshed at t0+ 800.0: level 0.256096 -> until t0+814.1493
```

So **the release instant does not depend on the refresh cadence**, which is what
makes a hook-driven ticker safe here and is the property a TTL would not have had.

**(b) A RESIDUAL RISK OF MINE, named rather than left for somebody to find.**
`_hold_head` begins `if relay is None or not hasattr(relay, "hold_head")`, and
the `hasattr` arm is a **silent skip**. Production is covered either way — `app.py`
builds exactly one `GazeRelay`, and with `BRAIN_GAZE_RELAY` off the relay is
`None` and the first clause catches it. But **five test files carry a `_Relay`
stub** (`test_social_moment.py:47`, `test_social_focus_raise.py:162`,
`test_social_gate.py`, `test_social_answer.py`, `test_receptivity.py`), two of
which build a real `MomentTask` on it, so in those files the hold is silently
inert. That is correct for their subject and it is also the shape of a guard
that cannot be seen to fire: **a future test that meant to exercise the hold
through such a stub would pass vacuously.**

It is not covered by luck — `tests/rules/test_social_conversation_hold.py` uses a
**real** `GazeRelay` precisely for this reason, and says so in its `Rig`
docstring. **The fix I would take next is to make that arm COUNT or RAISE rather
than return quietly**, so a stub cannot disable the item in silence. It is not in
this commit because changing a line after the gates have run voids the receipt,
and the honest order is to land it with its own.

### 3.16 THE FOUR GATES — green, with the clock-log mtime column

`tools/four_gates.sh`, run as a transient `--user` unit (`receipt-146hold.service`,
its cgroup compared against the shell's and confirmed DIFFERENT, so the harness
reaper had no claim). Output at `~/bench-archive/task146-20261008/gates/`, whole
logs kept.

```
HEAD d2a750eb84e5f160f74afd5e75380d457c8425fa
TREE 0db71fa27fe1942b7ac1d684a79feb51247120e7
dirty-lines-before 0            dirty-lines-after 0
RECEIPT start 2026-10-08T06:56:02Z   end 2026-10-08T07:45:47Z   sum-of-exits 0
```

| gate | exit | window | anchored ^FAILED / ^ERROR | counts | clock-log mtime (source) |
|---|---|---|---|---|---|
| lint | **0** | 06:56:02 → 06:56:05 | 0 / 0 | ruff clean; shadow-lint 559 files from `git ls-files` | — |
| test | **0** | 06:56:05 → 07:03:45 | 0 / 0 | **7968 passed**, 22 skipped, 2 deselected, 1 xfailed; replay arm 2 passed 1 skipped | — |
| test-orders | **0** | 07:03:45 → 07:25:07 | 0 / 0 | **7968 × 3** (418.73 s, 416.19 s, 414.63 s); replay arm 2 passed 1 skipped | — |
| test-clock | **0** | 07:25:07 → 07:45:47 | 0 / 0 | `+30`, `+180`, `+400` each **"OK: the 5 known artefacts and nothing else"** | +30 **07:32:00Z**, +180 **07:38:55Z**, +400 **07:45:46Z** |

**THE CLOCK GATE'S VERDICT IS THE PER-OFFSET `--check` LINE**, three of them, five
artefacts expected — never an anchored `^FAILED` count, which reads **15** here
(5 per offset) and is the EXPECTED state. The five are the same known set
(`test_console_perception_views.py` ×3, `test_perception_frame_snapshot.py`,
`test_perception_part_d_sev.py`), printed in full in the archive rather than
counted.

**THE MTIME COLUMN, and why it has two readings.** `four_gates.sh` copies
`/tmp/test-clock.<offset>.log` with **no mtime check**, at a path every worktree
on this box shares (the fault results 146 §1.2 named and left unpatched). The
copies' own mtimes are all `07:45:47Z` because `cp -f` carries no `-p`, so **the
column that discriminates is the SOURCE's mtime**, and all three sit inside this
run's window `[06:55:50Z, 07:45:47Z]`. For completeness, the three logs sitting
at that shared path **when this run started were somebody else's** — stamped
05:55:38Z, 06:02:28Z and 06:09:19Z, all before 06:55:50Z — and are recorded in
`clock-log-mtimes.txt`. Anyone reading an archived clock log from a receipt taken
before that fault is fixed makes this comparison.

**THE RECEIPT IS READ BY COUNT, NOT BY PRESENCE** (gx10-2's form): each
`GATE <name> exit ` line appears **exactly once** (lint 1, test 1, test-orders 1,
test-clock 1), as do `RECEIPT start` and `RECEIPT end` — so a truncated receipt
and a doubled one both red.

**THE NVRM ROWS, with the caveat carried explicitly.**

```
--nvrm-self-test       : boot-epoch 1791424563 (2026-10-08T01:56:03Z)
                         kernel-lines since boot 1438; nvrm unbounded=1 bounded=1
                         OK: the bound is live and agrees with the unbounded count
since-mechanism-check  : 1437 kernel lines since boot by the window's own --since form
nvrm-prior-hour        : nvrm=0 kernel-lines=2
nvrm-in-window         : 0   (in-window kernel-lines 2)
nvrm-zero-check        : 2 kernel lines in-window; 1439 since boot by the same mechanism
nvrm-this-boot         : 1   kernel-lines 1437
gpu                    : 3 %, 12.96 W
```

Three things a reader needs beside those zeros:

1. **THE CONTROL IS WEAK ON THIS BOOT.** `nvrm-this-boot` is **1** line against
   1,437 kernel lines, and this boot began only at 01:56:03Z. A zero against a
   detector that has fired once in six hours carries very little, and the
   since-mechanism figure counts **kernel** lines, not NVRM lines.
2. **`nvrm-zero-check` STILL CARRIES THE LITERAL-QUOTE FORM** that gx10-2 found
   tonight: it reads the since-boot span through `date -u -d \"$(uptime -s)\"`,
   a *different* `journalctl` call from the fixed reader three lines above it.
   **On this run it did resolve** — it returned 1439, non-zero and within two
   lines of the fixed reader's 1437/1438 — so this receipt's in-window 0 is a
   real zero and not an absence. **But every `nvrm-in-window 0` reported before
   that fault was found reads ABSENT, not zero**, and the differing form is left
   named rather than patched: it is gx10-2's file and patching it mid-receipt
   would have voided this one.
3. These rows are the **replay arm's detector** under the re-run rule, not
   evidence about an engine. No re-run was needed: the replay arm passed in all
   four invocations (`make test` once, `make test-orders` once) and no gate was
   re-run for any reason.

**THE PYTEST CENSUS was 0 before the receipt and before every later run**, by a
`/proc` walk that excludes self by pid, prints every match with its ppid, and
matches `argv[0]`, `argv[1]` **and `argv[2]`** — and it was **driven against a
live `python -m pytest` and seen to return 1** before any of its zeros was
believed. A first control attempt returned 0 against a probe that had already
exited; that 0 was discarded rather than reported, and the control re-run against
a long-lived child.

**THE FOUR `.pth` SHA256s ARE UNCHANGED**, read before, mid-receipt and after:

```
ecf7a632328ca39b  _editable_impl_body.pth
74a52cf07e20ad19  _editable_impl_brain.pth
30109e33ee9b1501  _editable_impl_mind.pth
52d413a589a5e3b7  _editable_impl_perception.pth
```

**THE COLLECTED COUNT RECONCILES, and that check was owed.** A grep of
`test.log` for `test_social_conversation_hold` returned **0**, and that is a
BLIND check, not evidence: `-q` names only failures, so a test's name absent from
the log is the absence of a failure and never of a run. The reconciliation is the
count, taken after the receipt released the tree:

```
base ba4c9e51 : 7978 tests across 283 files   (new file ABSENT -- the control)
mine d2a750eb : 7992 tests across 284 files   (tests/rules/.../hold.py: 14)
delta         : 14   == the new file's own 14 cases
pytest's own figure on my tree: "7992 tests collected"
under make test's own selection: 7990/7992 (2 deselected)
```

And the **one-off between 7990 selected and the summary's 7991 outcomes is
accounted for, not smoothed**: `tests/rules/test_perception_sev.py:81` is a
**module-level** `pytest.importorskip("cv2")`, which the run summary counts as
one `skipped` and `--collect-only` does not count at all. It shows in the replay
arm the same way (2 passed + 1 skipped against 2 selected), it is invariant to
this change, and it is why 7968 + 22 + 1 = 7991 sits one above 7990.

---

## 4. RE-ARMED: `BRAIN_SOCIAL_MOMENT=1`, gated restart 08:04:14.606Z

Under Ryan's standing instruction not to hold work for his word. Items 1 and 2 are
the brief's own stated minimum for this flip; item 3 is not startable (its
instrument does not exist), item 4 is closed by 145, item 5 is open and needs him
at the robot.

### 4.1 The edit, and the polarity trap it sits beside

`BRAIN_SOCIAL_MOMENT=0` → `=1`, line 382, **exactly 1 assignment of 413 lines**,
asserted as `0` before the write and backed up first. The value's bytes were read
(`30`, len 1) rather than its rendering, because **the two re-arm knobs have
opposite parser polarities**:

| knob | parser | a typo in the value |
|---|---|---|
| `BRAIN_SOCIAL_MOMENT` | `_on(...)`, `app.py:1337` — **allowlist** | leaves it **OFF** (safe) |
| `BRAIN_GAZE_POLICY` | `_flag(..., False)`, `app.py:1331` — **denylist** | `00` reads **ON** (fails open) |

The one that fails open is the one gated on item 5's *unmeasured* DoA sign. **I did
not touch it**; it is still `0`, confirmed from the child's environ.

### 4.2 The step line

Gate OPEN on all five clauses first, exit 0. pid 582338 → 582987, `/health` 200 in
~4 s. Log: 224 lines in 08:04 and 35 in 08:05, **0 ERROR / 0 WARNING / 0 CRITICAL**.

**The positive reading — the process's own statement, with a clean control:**

```
social moment: built (answerer=True, gate=yes)
  in the 08:04 restart (MOMENT=1): 1 occurrence
  in the 08:00 restart (MOMENT=0): 0 occurrences
```

The 08:00 restart is the control, and it is a real one: the same brain, the same
tree, the knob the only difference. `answerer=True` confirms the brief's "one flip
for two writers" — `cfg.social_answer`'s block is nested inside `cfg.social_moment`
(`app.py:2393` in `:2391`), so arming the moment armed the answerer with it.

`moment` at attach: `openness 'engaged'`, `policy 'follow'`, `loaded True`,
`rest_factor 1.0`, focus carrying three identities including `id:Ryan`.

### 4.3 THE STEP LINE'S INSTRUMENT IS A LOG LINE, NOT `/health`

Worth correcting before anyone looks in the wrong place: `MomentTask.describe()`'s
counters — `hold_ticks`, `hold_releases`, `hold_episodes` — are **not published to
`/health`**. `app.py:2755-2756` passes `describe()` into
`log.info("social moment: attached (%s)")`, once, at attach. `/health` carries only
the **relay** side under `body.gaze_relay`: the eight `hold_*` counters and the
`hold` dict (`in_force`, `episodes`, `glances`, `budget`, `left_s`,
`subject_untargeted`). So the denominator (`hold_offers`) is live-readable and the
three task-side counters are a one-shot log line that will not update.

At attach, every one of them is **0**, and `hold_offers` is **0**.

### 4.4 WHAT THESE ZEROS DO AND DO NOT MEAN — read this before calling it working

1. **Every counter is 0 because nothing has happened yet.** `MomentTask` is
   **hook-driven** — it fires on a `social.scene` change, not on a timer. Until Ryan
   next converses there is nothing to hold. `hold_ticks` at 0 **with `focus_raised`
   also 0** is the inert state; `hold_ticks` 0 with `focus_raised` above zero would
   be this item broken, and that is the comparison to make, not the bare zero.
2. **`hold_refused_explore` and `hold_refused_orient` CANNOT fire at all right now.**
   With `BRAIN_GAZE_POLICY=0` no orient writer is constructed in the process
   (`app.py:2316`) and no explore policy renders. Those two zeros are **the knob being
   off, not the hold working.** This flip exercises the **KEEP arm and the glance
   budget, and nothing else.**
3. So the first meaningful reading needs **a window containing replies**, and the
   honest denominator for every `hold_refused_*` is `hold_offers`.

### 4.5 Still owed, and whose

- **`BRAIN_GAZE_POLICY=1`** — gated on item 5, which needs Ryan at the robot: the
  DoA left/right sign. `GET /api/state/doa` answers 200 but returned **`null`, 4
  bytes**, three times a second apart in a quiet room — *a null from a window in
  which nobody made a sound*, which establishes only that the route answers. If the
  array turns out to have no usable sign, the honest outcome is **RETIRED, not
  pending**, and he is owed that plainly.
- **Item 3** and the (A)/(B)/(C) choice — gated, and §3's finding changes the case
  for it.
- **One residual risk named by the builder and not fixed**, because changing a line
  after the gates ran would void the receipt: `_hold_head` opens with
  `if relay is None or not hasattr(relay, "hold_head")`, and the `hasattr` arm is a
  **silent skip**. Production is covered (one `GazeRelay`; `relay=None` takes the
  first clause), but five test files carry a `_Relay` stub and two build a real
  `MomentTask` on one — so a future test meaning to exercise the hold *through a
  stub* would pass vacuously. The fix is to make that arm count or raise.

### 4.6 THE FIRST REAL READING — and §4.4's "every counter is 0" was WRONG

§4.4 said every counter was 0 and called it the inert state. **That was the
attach-time snapshot, not the state**, and the rows say otherwise. Corrected here
rather than edited, because the mistake is the instructive part: `describe()` is
read **once**, at attach, before anything has happened, so it reports zeros by
construction and cannot distinguish a quiet room from a busy one.

gx10-2's finding, verified from the source: `app.py:2755-2756` passes
`MomentTask.describe()` into **one `log.info` at attach** and **nothing** publishes
it to `/health`. So `hold_ticks`/`hold_releases`/`hold_episodes` are not the only
unreadable ones — `scored`, `plainer`, `looks_raised`, `thoughts_raised`,
`focus_raised`, `drained` and `decided` are all in that same one-shot line. The
arming instructions in results 141 §0 and 142 §11.10 therefore ask the next session
to read quantities with no surface. **A `/health` surface for `describe()` is a code
change, and gx10-2 has taken it as its own item ahead of 142 Part 3.**

**The readable form is the rows, and this is what they say.**

| event | all-time | since the 08:04 re-arm | newest |
|---|---|---|---|
| `social.outcome` | 10 | **10** | 08:06:13 |
| `social.act` | 3,724 | **10** | 08:06:08 |
| `social.initiate` | 558 | **8** | 08:06:08 |
| `social.focus` | 39 | 0 | 2026-10-06 |

`social.focus` at 0 is correct and not a gap: `rows.py:256-258` writes it **only on a
band edge**, deliberately — "a row per tick would make the ledger a sampler of a
continuous variable" — so a look raising 0.2 from 0.0 writes nothing. Band-crossing
raises only, which makes `looks_raised`/`thoughts_raised` **not recoverable** from
rows, only partially inferable.

**What actually happened at the re-arm: a backlog drained in a burst, then it
settled.** Five seconds after the restart the moment decided 7 queued `curiosity`
occasions and delivered **10 acts in 9 s** — 2 `glance` at rung 0 and 8 `composed`
at rung 2, each `delivered: 1`, `clients: 1`, `openness: available`. One more at
08:06:08. **Nothing since: 08:04 nine acts, 08:06 one act, and five minutes quiet to
08:11.** All ten were scored — `verdict: neutral`, `posterior: 0.0`, `window_s: 4.0`
— which answers gx10-2's starvation discriminator from rows: the posteriors **are**
being fed, they simply have no evidence yet.

**Nothing reached the room.** `turns` since the re-arm **0**, `tts_trace` **0**,
`state.mute` still **1**. The burst was internal and delivered to one connected
client.

**And the hold is still unexercised, which is the honest state of this item:**
`hold_offers` **0**, `hold_kept` 0, `hold_glanced` 0,
`hold = {in_force: false, episodes: 0, glances: 0, budget: 1, left_s: null}`. There
has been no conversation since the flip, so nothing has offered the relay a policy
to hold. **Item 1 is live and unproven**, and it stays that way until a reply
happens.

**One number I will not claim.** `drained_total.curiosity` reads **11** at 08:04:19
and **286** at 08:06:08 — a jump of 275 with exactly **one** act row between them.
275 occasions were therefore *not* acted on; the counter is cumulative over internal
queue handling that writes no row per item. Stated as an unexplained counter
movement rather than converted into an event count, because a counter that moves 275
with one row is the phantom-census shape and the rows are the only witness I have.

**The head did not move for any of it:** `clamped_moves` still 2 and
`peak_refused_deg_per_s` still 78.5 across the burst, so the 78.5 remains attributed
to the pre-existing writer of §3.6b and not to this re-arm.

### 4.7 THE ARMING READS, RECOVERED FROM ROWS for the knob's whole live window

The window is `2026-10-08T08:04:14.606Z → 2026-10-09T16:13:15Z`, **32 h 9 min** — from
§4's re-arm to the mitigation that put the head back on Ryan's face. gx10-2 found
that the four arming reads specified in results 141 §0 and 142 §11.10 **could not be
performed for any of it**, because the `/health` surface they name does not exist:
`MomentTask.describe()` goes into a single `log.info` at attach (`app.py:2755-2756`)
and nothing publishes it. Recovered from rows instead.

| read | status | value over the 32 h |
|---|---|---|
| `scored` | **fully recoverable** (`social.outcome`) | **164** |
| `answered` | recoverable (`social.act`) | **270** |
| `plainer` | partial (rung-0 `social.act`, `why=attentive`) | **0** |
| `looks_raised` | **partially recoverable** — see correction below | **80** band-edge raises by `look` |
| `thoughts_raised` | partial, same mechanism | **18** by `own_thought` |

**The discriminator gx10-2 wanted answers cleanly: `scored` 164 beside `answered`
270 means the posteriors WERE being fed. 141 commit 2 did not fail silently.**
Verdicts: `composed` positive 101 / neutral 36 / negative 17, `glance` neutral 6 /
positive 3 / negative 1.

#### A correction to gx10-2's recovery assessment

It recorded `looks_raised` and `thoughts_raised` as **not recoverable at all**, on
the ground that `social.focus` writes only on a band edge (`rows.py:256-258`) and a
single look raising 0.2 from 0.0 leaves the band silent. The mechanism is right and
the conclusion is too strong: **116 `social.focus` rows exist in the window** —
`raised_by` = `look` 80, `own_thought` 18, `reply` 9, `addressed` 9. So the
**band-crossing** raises are counted and readable; what is unrecoverable is the count
of *all* looks, including the sub-band ones that write nothing. "Partially
recoverable, with the band-crossing subset exact" rather than gone.

#### TWO FAULTS OF MINE IN THIS READ

1. **`posterior` is a STRING, not a number.** Its distinct values over the window are
   `answered` and `initiated`. My first pass ran `avg(json_extract(json,'$.posterior'))`
   and printed **`avg_post 0.0` on all 164 rows**, which reads exactly like "the
   posteriors never move" — a false finding manufactured by SQLite coercing text to
   zero. The key list was one query away and I did not read it first. (`level` is a
   bool, also not the number it looks like.)
2. **I printed "no row exists" directly above a count of 116.** The label asserted a
   condition the output beneath it contradicted — the family this file already
   records four times.

#### RETRACTED: "the robot talked to nobody" — I MISREAD A DOCUMENTED SENTINEL

`social.act` rows of kind `remark` over the window: **106 composed, and `clients` is
0 on every single one.**

| rung | delivered | clients | n |
|---|---|---|---|
| 4 | 0 | 0 | **82** |
| 4 | 1 | 0 | 24 |

So 82 remarks were composed and not delivered, and the 24 that *were* marked
delivered went to **zero clients**. For comparison the same window's `composed`
rung-2 acts are 154 of 154 delivered, and at the 08:04 re-arm I measured `social.act`
rows carrying `clients: 1` — so the field does move, and for remarks it did not.
**Over 32 hours the remark path produced 106 utterances that reached nobody**, with
no ERROR line anywhere: the fail-open-below-ERROR class again (results 147 §1.1),
now in its sixth instance and the first on an output path rather than an input one.
Recorded, not chased — it is not this task's and it wants its own brief.


#### 4.7.1 THE §4.7 "TALKED TO NOBODY" FINDING IS WITHDRAWN IN FULL

Added 2026-10-09 ~18:2xZ, before anything was built on it. **The remark path was
working. There is no fault here, and the one I reported was my own misreading of a
field whose own comment predicted exactly that misreading.**

`brain/src/brain/social/perform.py:162-167`, verbatim, at the site that sets the
value I read:

```
#: CLIENTS IS 0 AND MEANS NOTHING HERE. For rungs 0 to 3 it is
#: `broadcast_robot`'s queued count -- how many body clients took the frame.
#: A remark is not a frame: it is a turn on Ryan's session, and its delivery
#: is the run's terminal. 0 rather than a borrowed number, with the reason
#: said here so nobody reads it as "nobody heard".
clients=0,
```

**"so nobody reads it as 'nobody heard'" — and I read it as "nobody heard".** The
warning was one line above the value, at the only site that writes it.

There are **two different `delivered` semantics under one field name**, and the
remark path uses the one I did not check. `submit.py:216-224` states it in capitals:
*"`delivered` IS ABOUT ADMISSION, NOT ABOUT SPEECH… A `delivered: true` row whose
run went SILENT is the robot deciding not to speak after all, which is a different
fact and gets a different row."* Against that, `bid.py:302`/`:376` set
`delivered=queued > 0, clients=queued` — the broadcast reading, for rungs 0 to 3.
So for a `composed` act `clients` is a real count, and for a `remark` it is a
deliberate sentinel.

**What the window actually contains:**

| reading | value |
|---|---|
| `social.submit` rows (one per attempt to speak first) | **25, every one `delivered: 1`, no refusal reason** |
| remark acts carrying a `run_id` in `parts` | **25**, of which **24** `delivered: 1` |
| assistant turns | **52** — `spoken` **40**, `cancelled` 11, `silent` 1 |
| `tts_trace` rows | **51** |

So the robot spoke **40 times** in the window. And the 82 remark acts with
`delivered: 0` carry **no run_id at all**, so they never reached `submit` — they were
refused upstream, which is the initiation gate performing its only job. 82 refusals
beside 24 admissions is a gate working, not an output path failing.

**What was actually wrong, in order:**

1. I read `clients` as a delivery count on a path where it is documented as
   meaningless, past a comment written to stop that exact read.
2. I did not read the **key list or the writer** before interpreting the field —
   the rule this file already records breaking four times today.
3. I called it "the sixth instance of the fail-open-below-ERROR class". It is not an
   instance of anything: **there was no failure to be open about.** Attaching a real
   pattern's name to a non-finding is worse than the misreading alone, because the
   pattern's credibility carried it — planning numbered a brief on it within minutes.
4. The honest cross-check was available and cheap and I ran it only after being
   asked to write the brief: *did the robot speak in that window?* 40 spoken turns.

**Planning has been told the premise is false and brief 150 should not be built on
it.** The fail-open-below-ERROR population stands at **five**, not six.
