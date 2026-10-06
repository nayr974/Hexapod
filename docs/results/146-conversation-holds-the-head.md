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
