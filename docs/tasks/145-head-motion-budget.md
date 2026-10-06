# Task 145: a global head-motion budget, enforced on the robot side whatever the writer (UNASSIGNED)

**Box: UNASSIGNED.** **Written:** 2026-10-06 ~01:5xZ by gx10-1's session, out
of tonight's incident. **Results:** `docs/results/145-head-motion-budget.md`.
**The incident this comes from:** `docs/results/144-head-motion-incident.md`,
which carries the measurement, the attribution and the disarm.

**WHY UNASSIGNED, said here rather than guessed at.** This brief spans both
boxes' usual halves and I am not the session that allocates. Items 1 to 4 are
BODY changes: they land in `body/src/body/motion/`, they ship as a body wheel,
and they reach the robot only by the documented Pi route (`uv build body
--wheel`, the pip install on the Pi, the daemon's two-call way back), which is
taken by the box that holds the head link — gx10-1. The brain-side teleport
fix that item 5 refers to is in a worktree on gx10-1 as I write. The sequence
test of item 4 is a `tests/` change of the shape gx10-2 has been building all
week. So: the planning session assigns it; if it wants the whole thing on one
box it has to be the box with the head link, and if it splits it, the body half
and the test half need an explicit ordering, because item 4 must be RED on the
pre-fix body and that is a statement about a wheel, not about a commit.

**AND IT IS NOT URGENT IN THE WAY THE INCIDENT WAS.** `BRAIN_GAZE_POLICY` is 0
since 2026-10-06T01:11:43Z and the head is quiet (results 144 section 8). This
brief is what has to exist before that knob goes back to 1.

## Ryan's words (2026-10-06, verbatim)

The complaint, 01:1xZ:

> "the robot's head has started making large fast movements randomly,
> something is wrong with it's motion in the last update today"

His first guess, 01:1xZ, recorded because the record should show he was told
it was wrong:

> "I'm guessing it's related to looking around and emotion animations"

**It was not the emotion animations and it was not the body's own looking
around.** The body's idle refresh glances ship OFF (`body/motion/idle.py:130`,
`IDLE_REFRESH_ENABLED = False`, used as the default at `:442`), and the
emotion path was untouched by the one line that quieted the head. What moved
the head was the BRAIN's gaze stream: every one of the 23 fast large moves in
the measured window began in the same tick as an `explore -> orient` policy
change, and flipping one brain-side env line — which does not reach the body's
idle, emotion, attention or look paths at all — took the head's peak from 91.2
to 32.2 deg/s while the sound input that was supposed to be driving it kept
firing at the same rate. Results 144 sections 5, 7 and 8 carry that.

He was right about the symptom, exactly: large, fast, and random-looking.

And the question this brief exists to answer, 01:3xZ:

> "why would the head movement and speed not be throttled?"

## The answer, which is the spine of this brief

**The throttle exists. It lives entirely in the asker, and the asker can be
lied to about where the head is.** Read 2026-10-06 01:3x-01:5xZ; re-read every
line before you use it.

### There is exactly one angular-velocity bound in the system

`brain/src/brain/body/gaze_policy.py:363`, inside `slew()` (`:353-367`):

```python
step = float(rate) * min(max(0.0, dt_s), SLEW_DT_MAX_S)
```

`slew()` has two callers and both are one line apart in `_step_and_push`
(`:699`, `:700`). That is the whole throttle. It is computed from `self.yaw` —
the slew's OWN INTERNAL idea of where the head is — and never from where the
head actually is. Nothing reads `body.pose` back into it.

### And that internal value is teleported on two policy entries

`gaze_policy.py:516`, in `_enter`, on entering `Orient`:

```python
self.yaw = self.last_face_yaw if self.last_face_yaw is not None else self.yaw
```

and the same teleport for `Explore`/`Away` at `:503-508`.

**So the slew is not bypassed — it is lied to about its origin.** Worse than
"one slew step from a false origin is a step of the whole teleport distance",
which is how I first put it to the planning session: `_enter` also sets
`self._last_step_at = at` (`:519`) and `self._next_push_at = at` (`:520`), so
the next call to `_step_and_push` has `dt` equal to the loop interval alone and
the first target PUSHED after the teleport is `last_face_yaw` plus at most one
tick's worth of slew — about 1.1 deg at the 31 ms tick the ledger shows.
**The teleport itself is what goes on the wire, undamped.** The 63.1 deg move
in results 144's worked example is the teleport, not a slew.

A third thing the teleport escapes, which I did not expect and which matters
for item 2's number: `:517` clamps the GOAL to `±YAW_MAX_DEG` (60 deg,
`:122`), and `:516` clamps the teleported ORIGIN to nothing at all. The value
pushed is `self.yaw`, so a target outside ±60 deg can leave the brain whenever
perception reported a face outside ±60 deg. The only bound that value ever
meets is the body's own soft position clamp.

### A third bypass, by design, undocumented as a risk

`slew()`'s own docstring, `:357-361`:

> "The face-follow path does not come through here at all: `on_frame` returns
> perception's frame untouched, so neither rate has any bearing on how fast the
> robot tracks a face."

Confirmed at `:584-586`: if the frame passes, it is returned as it arrived.
So face-following is bounded by nothing in the brain — in practice by what
perception can report, which is the camera's field of view, and there is no
constant for that in this file. It happens to be the calmest policy in the
data (`follow`, depth 0: 109.5 moves/h, mean 33.2 deg, **0 moves over 35
deg/s**). That is luck, not design, and item 2 has to be chosen knowing the
cap will apply to it.

### Nothing downstream catches any of it

The body's only velocity cap is a per-channel `rate_limit`, declared for
head.yaw at `body/src/body/motion/channels.py:130` (`rate_limit=8.0`, inside
the Channel at `:127-131`) and enforced at `body/src/body/motion/integrator.py:
160-163` as a clamp on `|v|` post-integration — `channels.py:61` calls it
exactly that, "max |v| post-integration". 8.0 rad/s is **458 deg/s**.

**It never binds, and the arithmetic says why.** On a step target the speed is
the spring's, not the limiter's. `channels.py:94-101` records the tuning:
`stiffness_base=36.0` (`:128`), damping recomputed adaptively as 2√(m·k) so the
channel is critically damped at any stiffness, "ω ≈ √(36*1.54) ≈ 7.4 rad/s →
~0.41s settling". A critically damped step of amplitude A peaks at A·ω/e, so
458 deg/s is first reached at about **167 deg of step amplitude**. The body's
own soft position clamp is `soft_lo=-1.6, soft_hi=1.6` (`:130`), ±91.67 deg, so
the largest step it is possible to ask for is 183 deg — and the largest move
either measured window saw was 92. The limiter is reachable only by a swing
from one soft limit to the other, twice the largest move this head has made.

**There is no rate limiter between the brain and the motors.** The measured
peak was **91.2 deg/s** against a declared `ORIENT_SLEW_DEG_PER_S = 35.0`
(`gaze_policy.py:143`) and `SLEW_DEG_PER_S = 17.5` (`:136`) — **2.6x and
5.2x**. A declared slew that the thing it governs exceeds by 2.6x is not a
limit; it is a comment.

### Planning's framing, which this brief adopts

**"Rate limits that live only in the asker are the fault the gesture bursts and
today's thrash share."**

The gesture bursts and tonight's head thrash are two instances of one shape.
`Gate._refuse` applies `acted_this_episode` and `refractory` only `if
isinstance(who, str)` (`brain/src/brain/social/moment.py:2018`, `:2020`), so an
untargeted candidate — a null key — walks past both and 43 unspaced `composed`
acts landed in an hour, 13 in one second (task 142 Part 4; results 142 and 143
carry the queries). Tonight a policy entry handed the slew a false premise and
63 deg went out in 0.73 s. **Every limiter in the head path is in a caller, and
a caller with a null key or a false premise escapes it.** The fix for that
shape is not a better caller. It is a bound somewhere the caller cannot reach.

## What to build: a global head-motion budget on the ROBOT side

Enforced at the body, **regardless of writer** — the brain's gaze stream, the
emotion animations (`emotion_specs.py:47` declares head.yaw's reach as ±1.6
rad, the full clamp, so an emotion is a writer of the same magnitude), the
look and park paths, the attention path, and whatever arrives next.

1. **A cap on commanded MOVE STARTS per minute.**

   Planning said "target changes per minute" and the body cannot see that
   quantity: it receives a stream of slewed targets at `SYNTH_PERIOD_S = 0.18`
   (`gaze_policy.py:148`, 5.5 Hz, perception's own fresh rate) in which almost
   every frame differs from the last. **The quantity the body already has is
   the rising `moving` edge**, which `pose_out.py` detects at
   `manager._CHANNEL_QUIET_ATOL` (`manager.py:132`, 1e-3 rad, "has this channel
   moved enough to be worth sending", quoted in `pose_out.py:40-46`). That is
   also the quantity results 144 measured in moves/h. Cap that, so the cap and
   the measurement are the same number.

   **DERIVE IT, and write the arithmetic, not the answer.** The designed
   cadences are: a new explore goal every `EXPLORE_PERIOD_S` (`gaze_policy.py:
   170`, 16 to 40 s); a look aside every `GLANCE_ASIDE_TRAILING_S`
   (`social/rows.py:333`, 6 to 12 s) or `GLANCE_ASIDE_HIGH_S` (`:332`, 15 to
   40 s); at most one orient per `REFRACTORY_S` (`orient.py:67`, 10.0 s).
   At the fastest end of every band at once that is 60/16 + 60/6 + 60/10 =
   **19.75 move starts a minute**, times a stated headroom for composition.

   **AND SAY THIS OUT LOUD IN THE COMMIT: a cap derived that way would not
   have refused tonight.** The 15 minutes before the disarm ran 290
   `social.gaze_policy` rows, 19.3 a minute — AT the designed ceiling, not
   above it. The depth-0 move rates were 5.9/min before the restart and
   3.7/min after. Item 1 is a backstop against a future storming writer, and
   the honest claim for it is that and no more. **Item 2 is what refuses
   tonight.** A brief that implies otherwise would be selling the wrong item.

2. **A cap on angular SPEED at the body — a real rate limiter.**

   `rate_limit=8.0` rad/s is nominal, for the reason derived above: the spring
   gets there only on a 167 deg step and the head cannot be asked for one. So
   this is a new bound, applied where the command enters the motion system, not
   a retune of the channel.

   **DERIVE IT FROM THE DECLARED SLEWS PLUS A STATED HEADROOM.** The constant
   is written as `max(SLEW_DEG_PER_S, ORIENT_SLEW_DEG_PER_S) * HEADROOM` with
   both quantities named and the headroom's reason beside it. **Never type the
   product.** The two declared slews are 17.5 and 35.0 deg/s
   (`gaze_policy.py:136`, `:143`) and the larger one is the orient's, which is
   the fast motion the design actually wants.

   The headroom has a measured floor and a measured ceiling and the owner
   picks between them and records why:

   * **Below 1.0** it refuses orients the design intends. `ORIENT_TTL_S` is
     3.0 s and the reach is ±60 deg (`gaze_policy.py:138-142` says this in
     prose): at 35 deg/s a 60 deg orient takes 1.71 s and arrives; much slower
     and the head is handed back before it gets there.
   * **At or above 2.61** it passes tonight's 91.2 deg/s untouched and the
     budget does nothing (91.2 / 35.0 = 2.606).
   * **Anywhere strictly inside** it leaves `follow` as observed, because
     `follow` at depth 0 produced 0 moves over 35 deg/s in 109.5 moves/h —
     which is the one thing a global cap could plausibly break and does not.

   The headroom is a judgement inside that interval. The arithmetic that
   bounds it is not.

3. **The budget's REFUSALS are a counter, on a surface someone reads.**

   A storming input must be visible rather than silent — the sound bearing
   tonight, something else next time — and **a refusal that leaves no row is an
   outcome no reader can find** (CLAUDE.md's rule, and `sev.py`'s unrowed
   decline is the standing example).

   Planning said "`/health`". Be precise: the enforcement point is on the Pi,
   so the counter's home is the shell's own `/status` (`body/shell/httpapi.py:
   337`). **But there is already a wire field for exactly this**, with the
   contract procedure already paid: `status.motion_detail`, contract 3.10,
   added 2026-09-14, written by `body/frames.py:580-639` and parsed by the
   brain at `brain/body/v2.py:936` through `_motion_detail` (`:1032-1071`),
   whose optional-key list at `:1065-1070` is where new counters go. Its
   docstring already states the discipline the budget needs: "Malformed reads
   as None, never as zero... the brain must not be able to conclude 'the robot
   is moving' from a frame that did not say so."

   `body/motion/consumer.py:32-38` is the file that decided NOT to put the
   `sfx` counters on the wire, and it gives the test: adding a `status` field
   "means the frozen-contract procedure: schema, prose, conformance tests in
   both directions, a CHANGE-LOG line. That is the right price for a health
   surface that will outlive the slice (`camera_detail`, `motion_detail`); it
   is the wrong price for a counter whose entire purpose is to disappear."
   **A head-motion budget's refusals outlive the slice**, so by that file's own
   rule they are the right price. Carry the four counters a reader will
   actually compare — moves offered, moves refused by the rate cap, moves
   refused by the start-rate cap, and the last refusal's reason in words — and
   whether `motion` goes to `fault` on a sustained refusal is the owner's
   call, recorded, because `motion` is the one field a reader consults.

4. **A SEQUENCE test, two writers, driving 60 goals a minute.**

   Drive **60 goals a minute from TWO writers** into the body's motion system
   and assert the body's OUTPUT stays inside both caps. The two writers are the
   ones that are live: the brain's gaze stream through `motion/gaze.py`, and
   the emotion path through `queue_emotion`/`queue_emotion_set`
   (`manager.py:403`, `:425`), whose specs reach head.yaw across the full
   clamp. Not the body's idle refresh, which ships off (`idle.py:130`).

   **A sequence, not a predicate, and that is the whole point.** CLAUDE.md:
   "a test per guard cannot see a fault in their composition, because each
   mutant removes one guard from a harness that hands it the state it wants."
   A cap tested per writer is two green tests and an unbounded head. The
   composition is the subject.

   **RED ON THE PRE-FIX BODY.** Not "a mutant of the fix is caught" — the
   defect reproduced. Reverse-apply the budget and watch the fixture produce
   speeds above the cap, the way gx10-1 validated the played_ms_pi seam
   (CLAUDE.md, 2026-10-03). Tonight's numbers are the fixture's shape: a step
   of 63 deg arriving 31 ms after a policy change, from a head that had been
   still 5.6 s.

5. **THE BUDGET DOES NOT REPLACE THE BRAIN-SIDE SLEW.**

   Say so in the brief, in the commit and in the results. `slew()` stays. The
   teleport fix stays. The budget is the BACKSTOP THAT MAKES A LYING ASKER
   HARMLESS — a bound in a place no caller can reach, so the next false premise
   costs a refusal and a counter instead of a 63 deg lunge at a person's face.
   Removing the brain-side slew once the budget exists would move the single
   point of failure rather than remove it.

## Also in scope, as named sub-items

### 5a. The missing instrument: the brain's commanded goal is in no record

**The brain's COMMANDED goal is not written down anywhere.** I checked every
surface:

* the ledger row carries the policy KIND and the person key and nothing else,
  by design: `describe()` (`gaze_policy.py:301-316`) returns `{"policy": kind}`
  plus `who`, `dwell_s`, `ttl_s`, and its docstring says why — "No bearing of a
  person goes into the row (the plan's A1 'Rows' line): `room_now` already
  carries where people are, and a second copy in the ledger is a second place
  to wipe";
* the relay's `/health` snapshot (`:722-734`) carries the policy, the rest
  scalar, `since_s`, `checkin`, counts and `last_error` — **no `goal_yaw`, no
  `self.yaw`, no `last_face_yaw`**;
* the reflex's snapshot (`orient.py:119-121`) carries counts and
  `last_orient_at` — **no `target_yaw`**.

**So tonight's attribution is INFERENCE** from the landing yaw, the direction,
the policy transition and the arithmetic. It is strong — 23 of 23 one way, with
the teleport's arithmetic matching the landing to a tick — but it is not
closed, and results 144 says so in those words.

Planning asked for "`body.pose` read against the brain's sent goals". **That
read is impossible today, and that is itself a finding.** The budget's own
enforcement point is the natural place to fix it: it is the one line that sees
the commanded goal, the applied goal and the refusal reason together.

**With one constraint that is not optional.** `describe()`'s rule above is a
privacy rule, not a tidiness rule, and `last_face_yaw` IS a person's bearing.
An instrument that logs the commanded goal must distinguish a goal the brain
chose from a bearing a person occupies, or it reintroduces exactly the second
copy that docstring refuses. The body-side counters of item 3 are magnitudes
and reasons, which is safe; a goal-and-origin pair on the brain side is not,
and the owner states how that is handled before writing it.

### 5b. `body.pose` is a moving-EDGE stream, not a position stream

I got this wrong tonight and every deg/s figure I quoted from consecutive-pair
deltas was the wrong instrument. Written here so the next reader does not.

`brain/body/telemetry.py:220-222` returns early unless `moving` changed:

```python
moving = bool(row[POSE_MOVING])
if moving == self._moving:
    return
```

`pose_out.py:61-71` says the same from the other side, and says why both edges
are sent: "`brain/body/telemetry.py` writes **one ledger row per change of
`moving`**, carrying `held_s`, the duration of the state that just ended...
Reporting both edges is what makes the brain's `held_s` the duration of the
move." Verified in the data: 889 `moving=0` rows against 890 `moving=1`, strict
alternation.

**So any future motion measurement reads per-move amplitude with `held_s` from
the COMPLETION row, never consecutive-pair deltas.** A pair of consecutive rows
is a start and a finish, or a finish and the next start, and only one of those
two is a move.

### 5c. The DoA sign question, open, and BLOCKING A2's return

**`doa_deg` has 0 negatives in 100,818 rows, min 0.0, max 180.0.** Both the
contract (`docs/contracts/body-protocol-v2.md:611`, and the schema at
`body-protocol-v2.schema.json:261`) and the body's own writer
(`body/shell/audio.py:4150-4156`: "`doa_deg` is degrees in the head frame,
positive left") declare it a **SIGNED** bearing.

`orient.py:111` adds that always-positive magnitude to a signed yaw:

```python
target = max(-YAW_MAX_DEG, min(YAW_MAX_DEG, base + (doa_deg + prev[0]) / 2.0))
```

with `base` the head's own yaw (`:110`, `HEAD_RELATIVE = True` at `:69`). **So
the reflex can only ever aim positive of where the head already is.** A sound
on the right turns the head further left.

`orient.py:34-38` already asked for exactly this measurement and never got it:

> "UNTESTED UNTIL A PI READING (the results file lists it): that the body's
> `doa_deg` is non-null at all (contract 3.9 says it is null 'until the array
> is measured to expose one'), and that its zero is the head's forward
> direction rather than the body's."

**THE FIX DIFFERS BY ANSWER, which is why this is a measurement and not a
patch.** If the array returns a half-plane magnitude, the reflex has NO
left/right information at all and **A2 should stay disabled rather than be
patched** — there is nothing to patch it with. If a 0..360 bearing is being
truncated somewhere, it is a consumer bug.

One structural reading to hand the measurer, not a substitute for it: the
conversion at `audio.py:4158-4159` is a pure scale with no wrap and no `abs`
(`round(angle_rad * 180.0 / pi, 1)`), so the degrees inherit the upstream
radians' range exactly. A 0..180 range over 100,818 rows therefore says the
upstream `get_DoA()` never returned more than π, which makes truncation on our
side unlikely and the half-plane reading likely. It does not CLOSE it: the
third possibility is a signed array in a room where every sound for 100,818
readings came from one side, and only a known bearing can tell those apart.
`DoAPoller`'s own docstring (`audio.py:2325-2356`) records that this box cannot
establish the array's convention at all.

**THE MEASUREMENT, which is the gate on re-arming `BRAIN_GAZE_POLICY`:** a
known-bearing sound played on the Pi, LEFT and RIGHT, read against `doa_deg` in
the `body.doa` rows. **Do not propose a patch in this brief.** Record the
reading; the fix is a separate item written against the answer.

### 5d. `AGREE_DEG` is being satisfied by noise

`orient.py:58` sets `AGREE_DEG = 20.0` and `:94-95` is the two-sample agreement
test. Consecutive 1 Hz readings in tonight's worked example ran **80 → 35 → 77
→ 44 → 101 → 81**: a sequence in which no two adjacent values are a measurement
of the same thing, and in which the pair that fired differs by exactly 20.0.
A two-sample agreement at that width is not stability; it is two draws from a
wide distribution occasionally landing near each other.

Note it, do not fix it here — the right fix depends on 5c's answer. And note
why the thing it REPLACED is absent: the confidence floor is intentionally
unreachable, not missing. `orient.py:22-27` records the departure, `:87`
applies the floor only `if confidence is not None`, and `doa_confidence` is
JSON-null in 100% of rows **by design, not for want of a writer** — the body
sends `doa_deg` alone (`audio.py:4160`, `reading = (doa_deg,)`).

### 5e. `glance_aside_period_s` has a reader and no writer

Defined at `brain/src/brain/social/moment.py:279`, exported at `:422`, and the
only other `aside` hits in `brain/src/` are its own docstring (`:262`,
`:272-273`), `rows.py:329`'s constants comment and two unrelated lines
(`cut.py:356`, `residents.py:253`). Its only callers anywhere are
`tests/rules/test_social_moment.py:276-277`.

**So design 3.1's "a look aside every 6-12 s" is not wired.** Not tonight's
bug. A reader-with-no-writer to name, in a subsystem that has already produced
four of them (task 142 Part 0's entry-point gate).

## Tests and landing

* The sequence test of item 4, red on the pre-fix body, with its reversal
  recorded — the defect reproduced, not a mutant caught.
* Both caps' constants read by every test that asserts a bound; no test types
  the product of a slew and a headroom.
* Each cap driven once at a value that must be REFUSED and once at a value that
  must PASS, with the refusal in the results beside the pass (CLAUDE.md: a
  check is seen to fail before it is trusted).
* The `status.motion_detail` addition takes the frozen-contract procedure in
  full: schema, prose, conformance tests in BOTH directions, a CHANGE-LOG line
  (`consumer.py:32-38` names the price; `camera_detail`'s 2026-09-14 addition is
  the worked precedent at `docs/contracts/body-protocol-v2.md:220-229`).
* The body wheel by the documented route, the version bumped in all FOUR
  places (pyproject, the module header, `tests/test_import_smoke.py`'s VERSIONS
  map, `uv.lock`), deployed by the box with the head link, with `pip show body`,
  the app status and the camera's 200 as the checks.
* Four gates on the union before any push; the step line names the wheel
  version and the body pid, not the commit alone.
* Results in `docs/results/145-head-motion-budget.md`, with the headroom's
  value AND its reason, and the item-1 sentence about what the start-rate cap
  does not claim.

## Not in scope

* **The brain-side teleport fix.** It is being built in a worktree as I write
  and is not this brief's.
* **Re-arming `BRAIN_GAZE_POLICY`.** It stays 0 until the teleport fix lands
  AND the 35x rise in the sound-bearing rate is understood (results 144
  sections 7 and 11). Re-arming over a 42-a-minute DoA input resumes the
  thrash whatever the budget refuses.
* **A patch to the DoA sign.** 5c names the measurement; the fix is written
  against its answer.
* **Why the sound-bearing rate rose 35-fold** (`body.doa` 1.2/min in the
  fifteen minutes before the 22:51:48Z restart against 42.1/min in the fifteen
  before the disarm; re-derived here 2026-10-06 01:5xZ with explicit ISO
  bounds). That is tonight's biggest input change and it is a different fault,
  a different instrument and a different brief. The vision side tripled in the
  same comparison (`object.enter` 2.5 -> 9.1/min), which is a background
  condition and not the driver; results 144 section 7 carries both, and
  withdraws the "perception detection storm" headline I had published for it.
* **`glance_aside_period_s`'s wiring**, `AGREE_DEG`'s width, and the emotion
  specs' own amplitudes. Named, not changed.
* Anything that moves `rate_limit` or `stiffness_base` on an existing channel.
  The budget is a new bound at the command's entry, not a retune of a tuned
  spring.
