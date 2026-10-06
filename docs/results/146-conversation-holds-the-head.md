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

**The `/health` surface for the budget's counters, in a worktree, mid-gates when
the stand-down came.** Its hash and gate exits are in section 1 if it finished;
if section 1 says it did not, **it is unpushed and the next session's first job is
to receipt and land it.** Nothing else of this box's is unpushed.

### 0.4 WHAT THE NEXT SESSION DOES FIRST, in order

1. **Land the `/health` surface** (or re-take it): the budget's counters must be
   readable by a human before the wheel goes to the Pi. **The lease is a hole in
   the cap whose entire justification is that it is COUNTED, and the count is
   written, carried, parsed and read by NOBODY** — brain `/health` body block 12
   keys with `motion_detail` absent, **0** consumers in `brain/src` outside the
   parser, **0** renderers in the console, measured with those denominators at
   ~05:2xZ. Deploying first installs the blind spot the design exists to avoid.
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

## 1. The `/health` surface commit

*(Filled by the stand-down's last act; if this section is empty the commit did
not finish and 0.3 applies.)*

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
