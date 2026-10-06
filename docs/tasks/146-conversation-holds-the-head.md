# Task 146: a conversation holds the head, and looking around waits for the idle (gx10-1's)

**Box: gx10-1's.** **Written:** 2026-10-06 ~04:1xZ **by gx10-1's session**,
under the planning session's ruling of 03:4xZ that the re-arm brief is gx10-1's,
out of Ryan's direction of 03:3xZ (RYAN-DECISIONS 46) and tonight's head-motion
incident. (The first draft of this line said "by the planning session"; corrected
on its reading, 2026-10-06 ~04:5xZ. A brief's author is the session that wrote
it, whoever ruled that it should exist -- the same distinction as a commit's
author field, which carries Ryan's git identity on the planning session's
commits and is never his word.)
**Results:** `docs/results/146-conversation-holds-the-head.md`.

**THIS IS THE RE-ARM BRIEF.** `BRAIN_GAZE_POLICY` is 0 since
2026-10-06T01:11:43Z, `BRAIN_SOCIAL_MOMENT` is 0 since 03:24:17Z, and
`BRAIN_SOCIAL_ANSWER` is 1 in the env but inert because its block is nested
(`app.py:2393` inside `app.py:2363`) — so re-arming the moment arms the
answerer with it, one flip for two writers. **Nothing goes back to 1 until the
items below have landed.** The incident is
`docs/results/144-head-motion-incident.md`; the body-side backstop is
`docs/tasks/145-head-motion-budget.md`, which this brief depends on and does
not restate.

**AND IT IS SMALLER THAN IT LOOKED.** The three symptoms Ryan reported tonight
are **ONE CAUSE**, not three faults — see "One cause, three symptoms" below.
The brain was following him correctly, on his own key, the whole time. What
moved the head off his face was the emotion specs writing head channels at
weights designed to beat the gaze. That collapses the brief.

## Ryan's words (2026-10-06 03:3xZ, verbatim)

> "regardless of any bug in the intended logic my original direction was that
> the robot should track me and do nothing else whenever there is active
> conversation, only after periods of idle should it start looking around"

and immediately after:

> "I would soften that language from being a hard rule but it's the expected
> behavior essentially"

**So: NOT A HARD GATE. The EXPECTED BEHAVIOUR**, realised through the attention
pressure he asked for on 2026-10-05 and which task 142 built. His words then,
quoted in full in `docs/tasks/142-attention-pressure-and-restlessness.md`:
"this should not be a timer or gate, there should be 'attention pressure' that
a conversation spikes, but other things also influence". The two directions are
one direction. 142 built the pressure. **146 is 142's principle enforced on the
writers that currently ignore it.** That sentence is the whole brief.

Concretely: while a conversation is active the commanded head goal stays on the
person he is talking with. Explore, the glance, the orient reflex and the
emotion animations' head pulls are the EXCEPTION — a brief natural glance at
most — and looking around begins after an idle period, with the threshold
derived from the focus bands rather than typed.

And one more of his, 03:3xZ, which turns out to be evidence and is recorded as
such:

> "I did not see a phantom track in the console web ui while it was staring
> away, but that seems plausible"

## ONE CAUSE, THREE SYMPTOMS

Tonight read as three faults and is one. Ryan's three complaints:

1. "rapidly looking down and to the right";
2. "it does it after emotion animations complete";
3. "it was looking back and forth between me and another object Now, it is just
   staring away from me".

**All three are the emotion specs' head pulls.** The brain's policy was
`follow id:Ryan` throughout — measured, below — so there is no gaze-policy
fault to fix for symptom 3, and symptoms 1 and 2 are the same pull releasing.
**The hand-back seam is the ONE mechanism to fix, not one of three.** 145's
body cap stays as the backstop; the DoA sign stays as a separate gate on
`BRAIN_GAZE_POLICY`.

### The census that refutes the phantom, read 2026-10-06 ~04:1xZ

Every `social.gaze_policy` row in the staring-away window
`[03:03:45, 03:24:17)`, with `who`:

```
03:03:45.931  follow  -> explore  NULL
03:03:45.934  explore -> glance   id:Ryan   dwell 1.05
03:03:45.941  glance  -> glance   NULL      dwell 1.05
03:03:45.945  glance  -> explore  NULL
03:12:47.308  explore -> follow   id:Ryan
03:13:44.517  follow  -> glance   id:Ryan   dwell 1.05
03:13:44.527  glance  -> follow   id:Ryan
03:13:50.638  follow  -> glance   NULL      dwell 1.05
03:13:50.638  glance  -> follow   id:Ryan
03:15:18.024  follow  -> glance   id:Ryan   dwell 1.05
03:15:18.025  glance  -> follow   id:Ryan
03:17:14.030  follow  -> glance   id:Ryan   dwell 1.05
03:17:14.030  glance  -> follow   id:Ryan
03:18:55.900  follow  -> glance   id:Ryan   dwell 1.05
03:18:55.901  glance  -> follow   id:Ryan
```

* **ONE distinct non-null `who` across all fifteen rows, and it is HIS OWN
  KEY.** No second person key anywhere, so **no phantom**.
* **ZERO `person.key_migrated` rows** in the window, so **no stale key after a
  migration** either — which is the half of 142 Part 0 that `migrate`
  (`moment.py:545`) exists for, and it did not have to act.
* The shape is `follow -> glance -> follow` on him five times (03:13:44,
  03:13:50, 03:15:18, 03:17:14, 03:18:55), each at `dwell_s 1.05` — the mean of
  `GLANCE_ASIDE_DWELL_S` (`rows.py:332`, (0.6, 1.5)), which is
  `Answerer._glance`'s own dwell (`bid.py:429`). **That is the designed brief
  glance away and back, five times in fifteen minutes.** It is not "rapidly
  back and forth" by itself.
* The four rows at 03:03:45.9 are the boot settling in 14 ms and are not a
  rendering of anything he saw.

**So the brain's commanded goal was on him.** The two `explore` renderings the
first read worried about are the boot transient and the pre-first-turn stretch
before 03:12:47, not a conversation during which Explore was chosen.

### And his console observation is a valid census, independently

`console/index.html:1323` places a map marker for `p.on_roster || p.in_view`;
`:3052` renders `in view` and `on roster` per person; `:1784`, `:2407` and
`:3590` render `world.n_present` / `room_now.n_present`. **The console renders
the roster, so a phantom second person WOULD have appeared there.** His
negative observation is therefore real evidence, not an absence of it.

**And it agreed with the ledger by a different route** — a human eye on a
rendered roster and a `who` census of the policy rows reached the same answer
independently. That is the corroboration this project usually has to construct
and here got for free; it is worth saying because the next phantom question
should start at the console.

### A correction of the planning session's, recorded because the record should carry it

I told the planning session and Ryan that phantom-vs-stale was "UNDETERMINED
and no longer reproducible live" because I had "not captured the `who` on those
rows before the disarm silenced them". **That was wrong.**
`social.gaze_policy` carries a `who` key (`describe()`'s row,
`gaze_policy.py:301-316`) and the rows are in the ledger. **The disarm cost the
live repro and cost nothing else, because the ledger held what was needed.** I
reached for "unreproducible" when the answer was one query away, and the brief
that came out of that read had an offline-investigation item it did not need.

## The state this is written against, re-read 2026-10-06 ~04:0xZ

Each knob and each reason, so the brief is not written against a remembered
box. The env names were parsed by name, not printed.

* **`BRAIN_GAZE_POLICY=0`** since 01:11:43Z — the orient teleport, 91.2 deg/s
  against a declared 35 (`ORIENT_SLEW_DEG_PER_S = 35.0`,
  `gaze_policy.py:143`). **The teleport itself is now FIXED and live**
  (`fb5ea164`, 2026-10-06 02:01:35Z): `_adopted_face_yaw(leaving)`
  (`gaze_policy.py:508`) adopts `last_face_yaw` only when the policy being left
  was passing face frames, and `_enter` consults it in both branches (`:555`,
  `:569-570`, `:576-577`). Fix 2 is live with the knob off; fix 1 is inert
  until re-arm. Re-arming this knob also re-arms the orient reflex (A2).
* **`BRAIN_SOCIAL_MOMENT=0`** since 03:24:17Z. This took `social_answer`
  (`app.py:2393`, nested), `social_speech` (`app.py:1066`, which has nothing
  behind it anyway) and **142 Part 0's focus-follow** (`_raise_focus` at
  `moment.py:1470`, called at `moment.py:1107`). Kept: ordinary conversation,
  and plain tracking through `BRAIN_LOOK_AT_PERSONS=1` (`look.py:153`).
  Measured after: 59 moves, mean amplitude 2.27 deg, max **8.4 deg/s**, 0 over
  40 deg.
* **The DoA sign, unmeasured, and blocking.** Item 5.

**AND ONE CORRECTION TO THAT DISARM, which is the most important line in this
brief.** The 03:24:17Z disarm was reported as having taken the animation path,
on a census in which `body.emotion` read **0 against a 147-row denominator**.
**It did not take it.** `body.emotion` is the EMOTION TAP's row — one per run
that carried an `[EMOTION:x]` tag in the reply text (`row_keys.py:1859`,
`brain/body/emotion.py:527`) — and the tap is constructed **unconditionally**
at `app.py:2170`, inside no `if cfg.` at all. Read at 04:0xZ, there is **one
`body.emotion` row after the disarm**:

```
2026-10-06T03:28:54.098Z  tags ["happy","thinking","happy"]  sent 3
```

**The writer that caused all three symptoms is still armed right now.** The
zero census was a window that ended before the next reply. That is the "verify
the instrument records it" rule failing on the ARM instead of the instrument,
and the brief carries it as a requirement in its own right — see "Every
acceptance window must contain the trigger".

## The mechanism, read from the code 2026-10-06 03:5x-04:1xZ

Re-read every line before you use it. Where an earlier brief's citation has
moved, the new number is given and the old one named.

### The emotion specs are head writers on the SAME bus as the gaze, at weights designed to win

**Two corrections to how this was first described, both load-bearing.**

**(i) It is NOT "purely a final offset on the commanded pose".** That phrase is
real and was quoted accurately, but it belongs to a different constant:
`manager.py:140-145` is `HEAD_PITCH_OFFSET_RAD = math.radians(5.0)`
(`:146`) — a **global 5-degree head-pitch trim**, "+pitch = head down on this
hardware", "Applies in every state (idle, tracking, emotion, speech) — purely a
final offset on the commanded pose, not part of the spring dynamics". It is a
calibration trim, not the animation.

The emotion specs reach the head through `bus.pull`: `motion/emotion.py:101`
for a `StaticPull`, `:125` for an `OscillatingPull`, applied by
`voices.py:185-200`. `Bus.pull` (`motion/bus.py:94-106`) accumulates into
`target_sum` and `weight_sum`, and `weighted_target` (`bus.py:109-120`) returns
their ratio — **a weighted average of targets**. The brain's gaze stream
arrives on the same channel through the same call: `AttentionVoice` pulls
`bus.pull(CH_HEAD_YAW, target=float(yaw), weight=head_weight)` at
`voices.py:1379`, with `head_weight = weight * head_gain` at `:1372`.

**So an emotion is not an offset outside the command — it is a competing pull
on the same equilibrium.** The difference matters for the fix: an offset can be
subtracted, a weighted average must be out-weighted or removed.

**(ii) `curious`'s sway is not the writer on half the occasions.** The four
`body.emotion` rows carry their tags, read at 04:0xZ:

```
03:12:48.667Z  ["happy"]                                           sent 1
03:19:45.621Z  ["happy"]                                           sent 1
03:20:01.406Z  ["thinking","happy","curious"]                      sent 3
03:21:10.991Z  ["curious","thinking","curious","happy","thinking"] sent 5
```

The first two — including the 03:12:48.667 row that lands **1.4 s** after the
`follow id:Ryan` at 03:12:47.308 — carry **`happy` alone**. And **`happy` has
no head-yaw oscillator at all**: its oscillating pulls are `CH_HEAD_TZ`,
`CH_ANT_LEFT`, `CH_ANT_RIGHT` and `CH_BODY_YAW` (`emotion_specs.py:309-322`).
So `curious`'s 0.85 rad / 0.2 Hz yaw oscillator (`emotion_specs.py:257`,
verified at that line) cannot be what moved the head at 03:12:48 or 03:19:45.

**The three pulls that do explain all four occasions, with their own comments:**

* **`happy`** (`emotion_specs.py:280`):
  `StaticPull(CH_HEAD_PITCH, -0.55, 2.0, lifetime_s=3.0)` (`:296`) — chin **UP**
  (`-pitch = up`, the file's own comment at `:251`), at weight **2.0**, and the
  spec's comment states the intent in as many words: "**Target -0.55 near the
  soft limit with weight 2.0 to dominate gaze tracking**", holding then fading
  linearly over 3.0 s "releasing the head back to face tracking". The measured
  down-pitch at **+3.37 s** after 03:12:48.667 is where that 3.0 s lifetime
  expires. **A head released from a weight-2.0 chin-up is the reading for
  symptoms 1 and 2, and its sign is the opposite of a sway's.**
* **`thinking`** (`emotion_specs.py:192`): `StaticPull(CH_HEAD_YAW, 0.30, 0.3)`
  whose comment is **"look off-axis"** (`:216`), plus
  `StaticPull(CH_HEAD_PITCH, 0.18, 0.4)` — "eyes lowered (+pitch = down)"
  (`:215`) — and `OscillatingPull(CH_HEAD_YAW, 0.15, 0.1 Hz, 0.3)` (`:234`),
  under `half_life_s=4.0` (`:197`) with damping 0.3 on every head channel
  (`:201-207`). **0.30 rad is 17.2 degrees of commanded yaw AWAY from whoever
  the head is on, fired by the robot's own reply text at the moment it answers
  him.** It is in the 03:20:01 row, whose pitch read 24.5 and **held ~23-24 for
  seconds**, which is what `half_life_s=4.0` plus extra damping does.
  **"it is just staring away from me" does not need a phantom to explain it; it
  needs this constant.**
* **`curious`** (`emotion_specs.py:239`):
  `OscillatingPull(CH_HEAD_YAW, amplitude=0.85, freq_hz=0.2, weight=0.8)`
  (`:257`) — **48.7 degrees at 0.2 Hz, a full swing every 2.5 s**, under
  `half_life_s=4.0` (`:245`), so it decays while holding the head off target.
  It is in the 03:20:01 and 03:21:10 rows — twice in the second — and **that is
  "looking back and forth between me and another object", on top of a command
  that never left his face.**

**And the sway's own target speed exceeds both declared slews.** Derived from
the constants only: a 0.2 Hz sinusoid of amplitude 0.85 rad has peak target
rate `2*pi*0.2*0.85 = 1.068 rad/s = 61.2 deg/s`, against
`SLEW_DEG_PER_S = 17.5` (`gaze_policy.py:136`) and
`ORIENT_SLEW_DEG_PER_S = 35.0` (`:143`) — 3.5x and 1.75x the two rates the
brain declares for its own head. **Write the arithmetic, never the product**,
as 145 item 2 requires.

### Why the brain cannot defer on the animation's behalf

The brain's chokepoint is `GazeRelay.set_policy` (`gaze_relay.py:636`), the
single entry for all three brain-side policy writers — the orient reflex
(`orient.py:112`), the answerer's glance (`bid.py:431`) and the moment
(`moment.py:787-788`). **The emotion path does not pass through it at all**: it
is applied on the Pi, below the brain, and the policy row truthfully reads
`follow id:Ryan` while the head is somewhere else.

Three ways out, and **the choice belongs to the owner with its reasons recorded
in the results file**:

* **(A) The body learns that a conversation is active.** A new wire field, the
  frozen-contract procedure in full (`motion/consumer.py:32-38` names the
  price), and the body gains a state it must then not get stuck in. Most
  correct, most expensive, and it puts a conversational fact in the motion
  system.
* **(B) The head channels come out of conversational emotion specs.** The three
  pulls above are the whole issue: `happy`'s chin-up, `thinking`'s off-axis yaw
  and lowered pitch, `curious`'s 48.7 deg sway. The antennas, the tz bounce and
  the body wiggle carry every one of these expressions without touching where
  the robot is looking — `happy`'s own comment calls the antennas and the bounce
  "the signature" (`emotion_specs.py:302-304`). Cheapest, reversible, and it
  costs some designed silhouette, which is exactly the trade Ryan is entitled to
  make since he is the one watching it.
* **(C) 145's body cap bounds it.** A cap on angular SPEED at the body
  (145 item 2) refuses the 0.2 Hz sway for the same reason it refuses the orient
  step: it bounds speed whatever the writer. **It does NOT fix the static
  pulls** — `happy`'s chin-up and `thinking`'s off-axis yaw are slow moves to a
  wrong place, and a speed cap has nothing to say about them.

**The recommendation, for the owner to accept or overrule: (B) now, (C)
underneath it, (A) not taken.** (B) is the only one of the three that addresses
a slow pull aimed away from the person, which is two of tonight's three
symptoms; (C) is already being built and bounds the sway's speed; (A) buys a
contract change to tell the body something the brain already knows. Record the
decision either way, and record that (B) is a change to how the robot
*expresses*, which is Ryan's to overrule on sight.

### The other three head writers, read for the record

They are not tonight's cause. They are still writers that cannot see a
conversation, and item 1 is what makes them defer, so each is read here with
its file:line and no more.

**Explore.** `render` (`moment.py:250`) chooses Follow or Explore on the focus
level, but the Explore policy's internal cadence does not: `_explore_step`
(`gaze_policy.py:721`) draws the next goal at `:753`,
`self._next_goal_at = at + self.rng.uniform(*period) / factor`, with `period` =
`EXPLORE_PERIOD_S` (`gaze_policy.py:170`, now `(16.0, 40.0)` after 142 Part 1)
and `factor` the rest scalar. No focus, no conversation state. **This corrects
the first read**, which had explore "picking a goal on its own cadence
regardless of any focus level": it picks its PERIOD that way; it does not get
picked that way, and tonight it was not picked during a conversation at all.

**The glance.** `Glance` has exactly **one** production writer in `brain/src/`:
`Answerer._glance` (`bid.py:426-436`, the `set_policy` at `:431`), answering a
`social.opening` of kind `attentive_episode` or `ambient_gate` (`bid.py:7-13`).
The designed look-aside is **not wired**: `glance_aside_period_s` is defined at
`moment.py:279` and exported at `moment.py:428` (145 cites `:422`; it has
moved), with bands `GLANCE_ASIDE_HIGH_S = (15.0, 40.0)` at **`rows.py:333`**
and `GLANCE_ASIDE_TRAILING_S = (6.0, 12.0)` at **`rows.py:334`** — both one
line below 145's citation, because `rows.py:332` is now
`GLANCE_ASIDE_DWELL_S`. **146 LEAVES IT UNWIRED and says so.** Wiring a new
head writer in the brief whose subject is head writers that ignore the
conversation is the wrong order; what 146 owns is the exception budget any
future glance-aside must spend from (item 2).

**Orient.** `OrientReflex.feed` (`orient.py:85`) refuses a bearing nearer than
`MIN_OFF_DEG = 60.0` (`:56`, tested `:91`), unpaired readings (`:94-95`), and
then — **and the first read missed this** — a reading taken within
`FACE_RECENT_S = 1.0` (`:54`) of a face push or a face the policy saw
(`:99-102`, `face_on_slot`). So orient is not blind to people; **it is blind to
CONVERSATIONS.** A one-second face-recency window is satisfied or not by
whether perception happened to land a frame, and it has no idea a reply is
going out. Then `:107` applies `REFRACTORY_S = 10.0` (`:67`) and `:111`
computes the target. A conversation during which perception drops a frame for
1.1 s is one in which the head turns 60 degrees toward a television.

### The reading Ryan's direction needs EXISTS, in two halves

Half one, **whether** a conversation is active: `scene.conversation_block`
(`social/scene.py:350`) returns `state` as `speaking` (the robot's audio going
out), `to_robot` (a run in flight on his session, or speech onset) or `idle`,
with the readings beside the verdict. It carries **no `who`** — the returned
dict's keys (`scene.py:374-382`) are `state`, `ended`, `runs_in_flight`,
`speaking`, `onset_busy`, `since_last_turn_end_s`, `muted`.

Half two, **with whom**: `Moment`'s per-person focus level, raised to 1.0 on a
turn by either party through `raise_to` / `note()` (`moment.py:110`, `:531`;
142 Part 0, landed `e566a8f2` 2026-10-05 17:23:11Z), decaying at
`FOCUS_HALF_LIFE_S`, which is **derived** at `rows.py:320` from
`FOCUS_FOLLOW_CROSS_S = 300.0` (`:319`) and `FOCUS_FOLLOW_F`, giving about
407 s and never typed. The bands are `FOCUS_FOLLOW_F = 0.6` (`rows.py:266`) and
`FOCUS_TRAILING_F = 0.25` (`rows.py:267`); `band()` (`moment.py:101`) is "the
ONE place the edges live" in its own words. Measured live: 1.0 at 22:52:10 to
0.6 at 22:57:10, 300 s apart — the derivation behaving as written.

`_raise_focus`'s docstring (`moment.py:1483-1496`) records that the trigger IS
the scene's conversation reading and why: `turn/` cannot be reached from
`social/` without a cycle, so "a turn by either party" is read off
`conversation.state`, sampled every tick, which pins F at 1.0 for a
conversation's whole length and starts the decay when the talking stops.

**So the composite reading is one line of arithmetic away, and tonight it was
RIGHT** — the census above is what a correct reading looks like in the ledger.
What is missing is that nothing but the social moment consults it.

## What to build, in order

**Items 4 (145's items 1 to 4) and 5 (the DoA measurement) are GATES. Nothing
re-arms until all five are closed.**

### 1. ONE reading: "a conversation is active, and its person is X"

Composed from the two halves that exist, in the one place that already sees
both — `MomentTask._tick` (`moment.py:1095`), which reads the scene (`:1096`)
and holds the `Moment`. `conversation.state != CONVERSATION_IDLE` for the
whether; `best_focus(present)` (`:748`, defined `:520`) for the whom. **No new
reading, no new source of truth, no new knob** (RYAN-DECISIONS 41).

It is PUSHED DOWN onto the relay as a hold the social layer sets each tick,
because `body/` must not import `social/` — `_raise_focus`'s docstring
(`moment.py:1487-1490`) records that cycle, and `social/` already imports
`body/` the other way (`bid.py:427`). `set_policy` (`gaze_relay.py:636`) then
consults the hold.

**And that is deliberately 145's shape: a bound in a place the caller cannot
reach.** 145's spine is "rate limits that live only in the asker are the fault
the gesture bursts and today's thrash share". A conversation check written into
`orient.py` and again into `bid.py` is two callers to get right and a third one
next month. One hold at `set_policy` is one.

**Test:** a sequence on `MomentTask` and the relay — a turn through the
production turn path, then an `Orient` offered through `OrientReflex.feed` and a
`Glance` offered through `Answerer`; assert the relay's policy is still
`Follow(who)` and that both offers are counted as refused with a reason. Red on
the pre-fix tree. Every threshold read from `rows.FOCUS_*` and `gaze_policy`'s
constants.

### 2. The exception budget: at most one brief glance

Ryan softened it from a hard rule, so the hold is not a refusal of everything.
**At most one brief glance away per conversation episode**, the dwell drawn from
`GLANCE_ASIDE_DWELL_S` (`rows.py:332`), and the one-per-episode rule keyed the
way 142 Part 4 keyed it — by subject where a person key would have been — so an
untargeted offer cannot walk past it. Note from the census that the live
rendering was already close to this: five `follow -> glance -> follow` round
trips at 1.05 s in fifteen minutes. The budget's job is to keep it there when
the openings are denser. The amount is the owner's and is recorded with its
reason, as 142 Part 1 commit 2 requires of its raise amounts.

**Test:** N offers in one episode, N a parameter, assert exactly ONE glance
reaches the relay and the rest are refused with a reason. 142 Part 4's test
shape pointed at the head instead of at the acts — same fault, same test.

### 3. THE ANIMATION HAND-BACK, and its prerequisite is not optional

This is the item the other two exist to protect, and it is the one the census
narrowed to a single seam. The measurement:

```
03:12:48.667 -> +3.37 s  yaw 38.0  pitch 18.6
03:19:45.621 -> +1.22 s            pitch  8.1
03:20:01.406 -> +2.44 s            pitch 24.5, held ~23-24 for seconds
03:21:10.991 -> +5.20 s  yaw 36.1
```

Four emotion rows, four assistant turns, one per reply. Positive pitch is DOWN
(`emotion_specs.py:251`, `manager.py:141`).

**THE MEASUREMENT IS SOLID AND THE MECHANISM IS NOT READ.** Three candidates,
and the brief keeps all three open rather than picking one in prose:

* the brain-side slew resuming from a reference the pull moved — `slew` tracks
  only `self.yaw` (`gaze_policy.py:761-762`, the only two `slew()` calls; 145
  cites `:699`/`:700`, which `fb5ea164` moved) and nothing reads `body.pose`
  back into it, while `on_frame` keeps `last_face_yaw` fresh
  (`gaze_policy.py:621`) from frames taken while the pull is applied;
* the body's own return toward its rest pose as the weight decays;
* the pull's phase at the moment of decay (`curious`) or the linear fade of a
  `lifetime_s` (`happy`'s 3.0 s, which is where the +3.37 s reading lands).

**Its prerequisite is the commanded-goal instrument that 145 section 5a says
does not exist, and this is an explicit ordering: NO HAND-BACK FIX BEFORE THE
INSTRUMENT.** Without it you cannot tell `commanded` from the blended
equilibrium in the record at all — 145 5a enumerates the three surfaces that
carry no goal (`gaze_policy.py:301-316`, `:722-734`, `orient.py:119-121`), and
its privacy constraint binds here unchanged: `describe()`'s docstring refuses a
person's bearing in a row, `last_face_yaw` IS one, and an instrument that logs
a commanded goal must distinguish a goal the brain chose from a place a person
occupies.

**First measurement once the instrument exists:** which tag, which pull, which
sign, per occasion. The tags are on the row already (`$.tags`), so the join is
free — and the census above shows why it is not optional: two of the four
occasions had no `curious` in them.

**Test:** once the mechanism is read rather than hypothesised, a sequence that
drives an emotion with a head pull during a Follow and asserts the commanded
goal returns to the person within the spec's own `lifetime_s` / `half_life_s`,
read from the spec and not typed.

### 4. GATE: 145's body cap, items 1 to 4

Mid-build in a worktree as this is written. **146 depends on it and does not
duplicate it; read `docs/tasks/145-head-motion-budget.md` and reference its
items by number.** Its value rose tonight: 145 item 2's angular-speed cap would
have refused `curious`'s 61.2 deg/s target rate as readily as the orient step,
because it bounds speed whatever the writer. 145 item 1's start-rate cap would
NOT have — 145 says so itself and 146 repeats the claim at that strength and no
higher. 145 items 3 and 4 carry the refusal counters and the two-writer
sequence test, and item 4's second writer is already
`queue_emotion`/`queue_emotion_set`, which is now known to be tonight's actual
writer rather than a hypothetical one. **What it does not cover: the static
pulls.** See (B) and (C) above.

### 5. GATE: the DoA sign, measured, before `BRAIN_GAZE_POLICY` goes back to 1

`doa_deg` has **0 negatives in 101,387 rows, min 0.0, max 180.0**, while both
the contract and the body's own writer (`body/shell/audio.py:4150-4156`,
"positive left") declare it **signed**. `orient.py:111` adds that unsigned
magnitude to a signed yaw and clamps to ±`YAW_MAX_DEG`:

```python
target = max(-YAW_MAX_DEG, min(YAW_MAX_DEG, base + (doa_deg + prev[0]) / 2.0))
```

with `base` the head's own yaw (`:110`, `HEAD_RELATIVE = True` at `:69`). **So
the reflex can only ever aim POSITIVE of where the head already is.** A sound on
the right turns the head further left. `orient.py:34-38` has asked for a
known-bearing reading since the module was written and has never got one.

**THE MEASUREMENT IS A GATE ON RE-ARMING `BRAIN_GAZE_POLICY`.** It needs
PHYSICAL ACCESS: a sound from a known direction, LEFT and RIGHT, read against
`doa_deg` in the `body.doa` rows. **If the array returns a half-plane
magnitude, the reflex has NO left/right information and A2 stays DISABLED
rather than patched** — there is nothing to patch it with. **Propose no patch
in this brief.** 145 section 5c carries the structural reading
(`audio.py:4158-4159` is a pure scale, no wrap, no `abs`) and says in terms why
it does not close the question; 145 5d's `AGREE_DEG` width waits on the same
answer.

### Not an item: the phantom read

**Closed by measurement, not owed.** The census above refutes it: one `who`,
his own key, zero migrations. It is written up in "One cause, three symptoms"
and there is nothing left to build. If a later occasion does show a second key,
the console is the first place to look, for the reason that section gives.

## THE SEQUENCE TEST — this is 146's acceptance

A turn, then **an explore goal, a glance, an orient AND an emotion with a head
pull, all offered during the conversation**, with the **commanded goal staying
on him** (at most one brief glance, item 2) — and then, **after the idle period,
the same four offers moving it.**

**THE IDLE PERIOD IS DERIVED, NEVER TYPED.** It is `FOCUS_FOLLOW_F`
(`rows.py:266`) crossed from 1.0, which `FOCUS_FOLLOW_CROSS_S = 300.0`
(`rows.py:319`) makes 300 s **by construction**, with `FOCUS_HALF_LIFE_S`
derived from the pair at `:320`. The hold releases when
`band(best_focus(...))` leaves `FOCUS_BAND_HIGH` — the band function
(`moment.py:101`), not a second edge. **This repo has the scars:**
`FOCUS_HALF_LIFE_S` went 20.0 → 407.07 and `EXPLORE_PERIOD_S` went (8,20) →
(16,40) within four days, two tests went red on exactly that, and 142's own
"Why it looks away so fast today" section still quotes 20.0. A test that types
300, or 407, or 0.6 is a test that will lie the next time Ryan changes his mind
about five minutes. The same rule covers the emotion arm: the hand-back window
is read from the spec's `lifetime_s` and `half_life_s`, not from 3.0 and 4.0.

**A SEQUENCE, NOT A PREDICATE, and that is the whole point.** CLAUDE.md: "a
test per guard cannot see a fault in their composition, because each mutant
removes one guard from a harness that hands it the state it wants." A test per
writer is four green tests and a head that still stares at the wall, and
**their composition is the fault family tonight** — the gesture bursts, the
orient thrash and the animation pulls are one shape three times. **And tonight
proves the point twice over: every brain-side writer behaved correctly and the
head still left his face.** A per-writer test suite would have been entirely
green through the whole fifteen minutes he was complaining about. 145 item 4
makes the same argument for the body side; the two should read side by side.

**RED ON THE PRE-FIX TREE.** Not a mutant caught — the defect reproduced, the
way the played_ms_pi seam was validated (CLAUDE.md, 2026-10-03). The emotion arm
needs the body side, so it lands with item 4 rather than item 1; say so in the
test's own docstring rather than leaving an xfail with no reason.

## Every acceptance window must CONTAIN the trigger

**This is the lesson that cost the most tonight and it is a build requirement,
not a remark.**

Ryan guessed his own cause — "I'm guessing it's related to looking around and
emotion animations" — and was told the animations were refuted, on a
conditional-lift read: `body.emotion` 14 rows in 2 h 11 m, none within 2 s of a
>40 deg transition, lift 0.00. **That was true of its window and worthless as a
general claim, because he was barely talking during it** — no replies, no
`happy`, no `thinking`, no `curious`, no head pull. The moment he talked it
fired on every reply. **He was right and he was told he was wrong.** And the
disarm's own confirming census repeated the fault four minutes later:
`body.emotion` 0 of 147 rows, in a window that ended before the next reply, for
a tap that has no knob (`app.py:2170`).

**A null result from a window in which the suspected trigger never occurred is
not evidence of innocence.** So, **for every writer 146 disables or bounds**:

* the acceptance window must CONTAIN the trigger — an **exercised** negative,
  not an idle one. For the emotion path that means at least one assistant reply
  that emitted a head-pulling tag, with the tag named from `$.tags`. For orient,
  at least one DoA reading past `MIN_OFF_DEG` that passed the pairing. For the
  glance, at least one `social.opening` of an answerable kind.
* the results file states the trigger count in the window beside the refusal
  count. A refusal count with no trigger count is not a reading.
* a census that returns zero names which denominator it was zero against AND
  whether the trigger occurred in it.

That is "verify the instrument records it" pointed at the **arm** rather than
the instrument, and it is the same rule either way.

## Tests and landing

* Items 1 and 2 are one commit and the minimum that lets
  `BRAIN_SOCIAL_MOMENT` go back to 1, with the sequence test's non-emotion arms
  green and red on the pre-fix tree.
* Item 3 lands only after 145 section 5a's instrument, and its results record
  the mechanism as READ — the tag, the pull and the sign named per occasion — or
  record that it is still a hypothesis, in those words.
* Item 4 is 145's, by 145's landing rules (the wheel by the documented Pi
  route, the version in all four places, the four gates on the union).
* Item 5 needs Ryan at the robot. It is the one item no agent can close.
* **The re-arm is TWO separate gated restarts, not one**: `BRAIN_SOCIAL_MOMENT`
  first (which arms the answerer with it — `app.py:2393` nested in `:2363`),
  measured over a window that CONTAINS replies, and `BRAIN_GAZE_POLICY` only
  after item 5's answer. A single restart that arms both gives one measurement
  of two changes.
* No new knob (RYAN-DECISIONS 41). No new rows beyond the refusal counters
  145 item 3 already carries.
* Results in `docs/results/146-conversation-holds-the-head.md`, with the
  architectural choice of (A)/(B)/(C) and its reason, the exception budget's
  value and its reason, the trigger counts beside every refusal count, and the
  census of "One cause, three symptoms" carried forward so the next reader does
  not re-open the phantom.
* **RYAN-DECISIONS numbering:** his 03:3xZ direction is referred to here as
  decision 46, the label the planning session gave it. The highest entry in
  `docs/RYAN-DECISIONS.md` when this brief was written is **45**, at
  `docs/RYAN-DECISIONS.md:703`. Whoever lands 146 writes 46 into that file;
  this brief does not.

## From gx10-2, 2026-10-06 ~04:0xZ: three things that change this brief

Its 141 commit 2 receipt closed green (four gates exit 0, 7,874 passed x4,
`^FAILED 0 ^ERROR 0`, test-clock "the 5 known artefacts and nothing else" at all
three offsets, tree `5e174873` identical both ends) and landed as `22f041ea`,
`1d1552e8`, `64a31241`, `3efbe927`, `cf35b116`, **taken on the union with the
teleport fix `fb5ea164`**. Three findings from it belong here.

### 141 IS NOT A DEPENDENCY OF 146, and must not be read as one

Results 141 section 8 says so in those words, and gx10-2 says it unprompted. The
receptivity work reduces how OFTEN the `curious` tag is sent -- `bid.py:466-468`
emits that same tag at **both rung 1 and rung 2**, so the plainer answer (rung 1
-> rung 0, which carries no emotion frame at all) and the gate's x0.016 on
rung 2-3 initiations both lower the rate. **It is not a fix for the sway, for
three reasons each sufficient on its own:** it needs thirty recorded outcomes
about one person; it does nothing at all for the first thirty; and it is
PER-PERSON where the sway fired on every reply to anybody. **146's fixes remain
item 3 (the hand-back seam) and item 4 (145's body cap). Do not add 141 to the
dependency list; a rate reduction is not a bound.**

### The re-arm step line owes 141's FIRST LIVE READ, and cannot precede it

`BRAIN_SOCIAL_MOMENT=0` gates the only writer of the rows 141's posterior reads,
so **no person can reach the thirty-outcome threshold until that knob flips** --
and because `social_answer` is nested inside it (`app.py:2393` inside `:2363`),
**both** of 141's consumers go live on the one flip: the gate's INITIATED draw
and the answerer's plainer rule. So the re-arm restart's step line carries, beyond
the knobs and the first rows:

* **`MomentTask.describe()`'s `scored`, beside `answered`.** `scored` at 0 with
  `answered` above zero means the posteriors are still being fed nothing -- the
  `Bid.score` no-caller fault in a new costume, and exactly the shape that stood
  for however long the robot has run (`social.outcome`: 0 rows all-time against
  21,438 other `social.*` rows, `.score(` at 0 call sites).
* **`Answerer.describe()`'s `plainer`, which must be 0 for a long time.** Nobody
  has thirty outcomes yet, so **a non-zero `plainer` in the first hour means the
  threshold or the resolver is wrong, not that the robot has learned something.**
  A number moving early is not evidence of success; here it is the alarm.

### THE KEY-SPACE TRAP, and it fails in the direction that looks like success

**The third key-space disagreement in this subsystem**, after `turns.speaker`
(a diarizer tag) and `room_now.identity_states` (a bare name) -- and the worst of
the three, because its failure mode is silent. `mind.people`'s records are keyed
by `slug(name)` (`ryan`) while the social layer's `who` is a ROSTER KEY
(`id:Ryan`), and gx10-2's `write_counts` refuses to mint. So before it found this,
**every write would have returned False and the only sign would have been
`written: 0` sitting beside a happy `folded`.** No exception, no error, no red.

**The mapping is the `entities` table and nothing else.** `people.record_key_for`
is the new seam and `receptivity.record_key` is the one both the reader and the
writer come through. **146's item 1 work on the conversation's `who` must come
through that seam and must not derive a record key from the roster key's text.**

**The fixture that tells a right resolver from a wrong one is a label that is NOT
the key's suffix:** `id:Ryan` labelled "Ryan Rondeau" resolves to `ryan rondeau`,
where `split(":")[1].lower()` gives `ryan` and `slug(key)` gives `id ryan`. A
fixture whose label IS the suffix passes under all three and discriminates
nothing -- the where-a-wrong-reader-and-a-right-one-agree fault, which this repo
has paid for in three fixtures already. **Any test 146 writes against a person
key uses the non-matching label.**

## From gx10-2's 142 Part 2, 2026-10-06 ~04:2xZ: a DEFECT in this brief's acceptance

### THE IDLE PERIOD IS 814 s, NOT 300 — this brief had the same slip 142 did

146's acceptance said "after the idle period" and derived that period from
`FOCUS_FOLLOW_F` crossed from 1.0, i.e. `FOCUS_FOLLOW_CROSS_S = 300.0`. That
derivation is right and the number is right, **but it is the wrong threshold for
the thing the sequence test asserts.** Re-derived here from the constants:

```
FOCUS_HALF_LIFE_S                    = 407.07 s   (derived, rows.py)
F crosses FOCUS_FOLLOW_F   0.60  at   300.0 s  =  5.00 min
F at 360 s (142's "6 min")           = 0.5417   -> the TRAILING band
F crosses FOCUS_TRAILING_F 0.25  at   814.1 s  = 13.57 min
```
**`render`'s trailing arm returns Follow, not Explore** ("follow, with a look
aside every 6-12 s", design 3.1). So at six minutes of silence the head is still
on him by design, and **explore arrives only when F crosses 0.25, at 814 s.**
Brief 142's Part 2 sequence said "6 min of nothing: explore" and was wrong by the
same slip; gx10-2 found both and its own Part 2 test drives four stages for it.

**THE ACCEPTANCE IS AMENDED. State which you mean, because they differ by eight
and a half minutes:**
* **"Lets go of the ENGAGED openness" = 300 s.** The level leaves the high band;
  the head is still following.
* **"Looking around resumes" = 814 s.** The level crosses into silent and
  `render` stops returning Follow at all.
Ryan's words are *"only after periods of idle should it start looking around"* —
**that is the second, so the sequence test waits 814 s**, derived as
`FOCUS_HALF_LIFE_S * log2(1 / FOCUS_TRAILING_F)`, never typed. A test that waits
300 s and expects explore **will find Follow and fail for the right reason** --
or, worse, be "fixed" by loosening the assertion until it passes.

### The sound input is RETIRED, not pending, and that is Ryan's to be told

gx10-2 did not build RYAN-DECISIONS 43's third input ("hearing sound from a
person") and the reason is this box's own census: `doa_deg` has **0 negatives in
101,387 rows, min 0.0, max 180.0**, so the array returns a half-plane
**MAGNITUDE**. Unsigned, "sound from the person's bearing" matches a person at
+30 deg to a sound at -30 deg and **raises the level of the person on the WRONG
side, undetectably** -- in precisely the multi-person case the input exists to
serve. In the one-person case it is degenerate: his look and his turns already pin
the level. **So it is worth almost nothing where it is buildable and unbuildable
where it is worth something**, and a raise on the wrong person is the one failure
direction that is not self-correcting -- the head goes to somebody who did not
speak and nothing in the row says why.

`FOCUS_RAISED_REASONS` is asserted EQUAL at five names, so **the day item 5's
measurement lands and somebody adds a `sound` reason, that test goes red and
sends them to results 142 section 11.2.** That is the right pin.

**And if item 5's left/right measurement comes back "the array genuinely has no
sign", the honest shape is that this input is RETIRED, not pending** -- a thing
Ryan asked for that cannot be built as asked, which he is owed plainly rather
than left on a list forever. Say it to him in those words.

### A float note for item 4's cap — and MY CORRECTION RETRACTED

gx10-2 flagged that `FOCUS_LOOK = FOCUS_FOLLOW_F / 3` summed three times can land
one float step below the edge, and that at 0.6 it happens to land exactly on it --
luck, which a change to the band edge would spend in silence. True, and the
checkable form it proposed does **not** hold today. Verified here:
```
FOCUS_LOOK            = 0.6 / 3 = 0.19999999999999998
summed three times              = 0.6   (== 0.6 True, >= 0.6 True)
multiplied by three             = 0.6   (strictly > 0.6 FALSE)
```
**RETRACTED 2026-10-06 ~04:4xZ. The strict form is TRUE on gx10-2's tree and my
check was of the wrong value.** I tested `0.6 / 3`, which is the value gx10-2 had
quoted as the FAULT; the value it SHIPPED is `FOCUS_FOLLOW_F / 3 + 8 *
sys.float_info.epsilon`. Its read, from `c2592d83` in one call:
```
FOCUS_LOOK          = 0.20000000000000176
FOCUS_LOOK_REACHES  = 3
multiplied by three = 0.6000000000000053   strictly > 0.6  -> True
one look < FOCUS_TRAILING_F (0.25)                         -> True
the epsilon         = 1.7763568394002505e-15
```
and `tests/rules/test_social_focus_inputs.py::test_THE_AMOUNTS_ARE_DERIVED_FROM_THE_BANDS_not_chosen`
carries that strict assertion and passes. The epsilon and the assertion are in
the same commit, so the margin existed before anything asserted it.

**RE-DERIVED FROM THE FILE 2026-10-06 ~05:1xZ, once `c484c832` reached origin, and
it reproduces exactly.** `brain/src/brain/social/rows.py:363-365` reads
`FOCUS_LOOK_REACHES = 3` and `FOCUS_LOOK = (FOCUS_FOLLOW_F / FOCUS_LOOK_REACHES +
8.0 * sys.float_info.epsilon)`. Run through the live venv against the module:
```
FOCUS_LOOK        = 0.20000000000000176
L * N             = 0.6000000000000053   strictly > FOCUS_FOLLOW_F (0.6)?  True
L summed 3x       = 0.6000000000000053   >= 0.6?                           True
one look < FOCUS_TRAILING_F (0.25)?                                        True
the naive value   = 0.19999999999999998  -> *3 = 0.6, strictly > 0.6?      False
```
So the strict assertion holds on the shipped constant, and the last line is why my
retracted correction said otherwise: the arithmetic was right for the value I
tested and the value was not the one in the file. **The marker is discharged --
this is now reproduced here, not quoted.**

**The coordination lesson is the part to keep, and it is general: A DESCRIBED
CHANGE IS NOT A READABLE ONE.** gx10-2 sent a constant's *form* mid-receipt while
the commit holding it was unpushed, so the only value I could check was the one
its own message had quoted as the problem — and re-deriving rather than accepting,
which is what the rules ask, landed squarely on that number. The fix is the
sender's: when a constant's form crosses between boxes mid-receipt it carries the
VALUE and the assertion's own result beside it. Neither re-derivation nor trust
would have helped here; only the value would. **For item 4 the rule it points at still stands and is the part to
carry: a threshold reached by repeated ADDITION needs an epsilon argument; one
reached by MULTIPLICATION does not.** `max(SLEW_DEG_PER_S, ORIENT_SLEW_DEG_PER_S)
* HEADROOM` is a multiply and is safe; **a budget accumulated per frame would
not be**, and 145 item 1's start-rate counter is exactly such an accumulation.

## Not in scope

* **Wiring `glance_aside_period_s`.** Named, budgeted against, left unwired —
  the glance section gives the order and why.
* **A patch to the DoA sign.** Item 5 is the measurement. The fix is written
  against its answer, and may be "A2 stays off".
* **`AGREE_DEG`'s width** (145 5d), and the emotion specs' amplitudes beyond
  the three head pulls option (B) would remove. `curious`'s 0.85 rad,
  `happy`'s weight 2.0 and `thinking`'s 0.30 rad are read and quoted here; they
  are not retuned here.
* **142 Parts 1 to 3's restlessness work** (`mind/drives.py`, the interesting
  view, the dwell extension). 146 holds the head during a conversation; 142
  decides what it does when there is none.
* **Why the sound-bearing rate rose 35-fold** (145's not-in-scope; results 144
  sections 7 and 11). A different fault, a different instrument, a different
  brief — and still a reason item 5's gate is not negotiable.
* **Anything in `body/` or `tests/` while 145 is mid-build in a worktree.**
  146 is docs until that lands.
