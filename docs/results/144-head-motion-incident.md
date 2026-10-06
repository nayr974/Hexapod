# Results 144: the head's large fast movements, 2026-10-05/06 — the teleport at `gaze_policy.py:516`, and the readings of mine it took down with it

**Box:** gx10-1. **Written:** 2026-10-06 01:5x-02:0xZ, after the disarm, by
gx10-1's session. **Follow-on brief:**
`docs/tasks/145-head-motion-budget.md`, written beside this file.

**THERE IS NO TASK 144 BRIEF.** `docs/tasks/` holds 140, 141, 142 and now 145.
This file exists because Ryan reported a fault in his robot at 01:1xZ, I
measured it, disarmed it and got several things wrong on the way, and **a
commit is not a record** (CLAUDE.md; task 33 E.1 cost a day proving it). The
number 144 is the next free one.

**PLAIN WORDS FIRST, because this is the paragraph Ryan needs.** The robot's
head was making large fast movements because of a bug that has been in the
gaze policy since it was written, and **the change I landed tonight did not
cause it — it exposed it.** Nothing has been reverted and nothing should be.
One environment line is now 0, the head is quiet, and the fix is being built.
His guess about what was wrong (looking around and emotion animations) was
wrong, and the measurement says so clearly.

## 0. The header

| | |
|---|---|
| Box | gx10-1 (the brain, Tier A, the head link) |
| Brain HEAD at the incident | `6442f590`, tree `4f57e8fc78c9ac6906dcf4810cdad37860a70c7d` |
| The change set that went live | gated brain restart **2026-10-05T22:51:47Z**, `brain_started` row 22:51:48.223Z (results 142 section 0) |
| What that restart carried | 142 Part 0 (`e566a8f2`) plus the voiceset set's four (results 143) plus two companions — seven commits, `4233be90..6442f590` |
| Ryan's complaint | 2026-10-06 **01:1xZ** |
| His question that brief 145 answers | 2026-10-06 **01:3xZ** |
| The disarm | `BRAIN_GAZE_POLICY` 1 -> 0 in `brain.env`, gated brain restart **2026-10-06T01:11:43.452Z** (`brain_started`), new child **577146** |
| Reverted | **nothing** |
| Body version | 0.8.7, untouched tonight |
| Every count below | re-derived 2026-10-06 01:5x-01:58Z from `~/.local/share/hexapod/hexapod.db` (`sqlite3 -readonly`) with **explicit ISO bounds**, for the reason section 9 fault 1 gives |

## 1. The incident, in his words and on the clock

The complaint, 01:1xZ, verbatim:

> "the robot's head has started making large fast movements randomly,
> something is wrong with it's motion in the last update today"

His first guess, 01:1xZ, verbatim, recorded because the record should show he
was told it was wrong:

> "I'm guessing it's related to looking around and emotion animations"

His question, 01:3xZ, verbatim, which is brief 145's whole reason for
existing:

> "why would the head movement and speed not be throttled?"

**"The last update today" is the 22:51:47Z restart**, which is the only brain
publish of the day. It carried seven commits: task 142 Part 0 (a turn raises
focus on a person key, and focus follows a key migration, `e566a8f2`), the
four of the voiceset set (results 143), and two companions. **Nothing was
reverted at any point tonight**, and the disarm is ONE env line — not a code
change, not a rollback, not a redeploy.

**His guess was wrong in both halves, and the evidence is specific.** The
body's own idle refresh glances ship OFF (`body/motion/idle.py:130`,
`IDLE_REFRESH_ENABLED = False`, the default at `:442`), so "looking around" in
the sense of the body's own wandering was not running at all. The emotion path
was live, and it is a real writer of head.yaw across the full clamp
(`body/motion/emotion_specs.py:47` declares its reach as ±1.6 rad, ~92°) — but
the one line that quieted the head is a BRAIN env flag that does not touch the
body's emotion, attention, look or park paths in any way, and after it the
head's peak fell from 91.2 to 32.2 deg/s. Section 7 has that.

## 2. What is actually wrong: the slew is lied to about where the head is

The throttle exists. There is exactly one angular-velocity bound in the whole
head path, `brain/src/brain/body/gaze_policy.py:363` inside `slew()`
(`:353-367`), and `slew()` has exactly two callers, one line apart
(`:699`, `:700`). It is computed from `self.yaw` — the slew's own internal
idea of where the head is — and nothing ever reads `body.pose` back into it.

`_enter` teleports that internal value. On entering `Orient`, `:516`:

```python
self.yaw = self.last_face_yaw if self.last_face_yaw is not None else self.yaw
```

and the same teleport for `Explore`/`Away` at `:503-508`.

**So the slew is not bypassed — it is lied to about its origin.** And it is
worse than the "one slew step of the whole teleport distance" I first put to
the planning session. `_enter` also sets `self._last_step_at = at` (`:519`) and
`self._next_push_at = at` (`:520`), so the next `_step_and_push` has `dt` equal
to one loop interval and the first target PUSHED after the teleport is
`last_face_yaw` plus about 1.1° at the 31 ms tick the ledger shows. **The
teleport itself goes on the wire, essentially undamped.** The 63.1° move in
section 5 is the teleport, not a slew step.

A third thing it escapes: `:517` clamps the GOAL to `±YAW_MAX_DEG` (60°,
`:122`) and `:516` clamps the teleported ORIGIN to nothing. The value pushed is
`self.yaw`, so a target outside ±60° leaves the brain whenever perception
reported a face outside ±60°.

### 2a. IT IS A PRE-EXISTING FAULT THAT 142 PART 0 EXPOSED

This is the paragraph that matters for whether anything gets reverted.

**The teleport is a no-op unless `last_face_yaw` is both FRESH and FAR from
where the head actually is.** Before tonight it almost never was: nothing
raised the per-person focus level at all (task 142 Part 0's whole finding —
`Moment.note()` had no production caller, `social.moment` read `focus=[]` with
Ryan identified and present), so Follow was never rendered, a tracked face was
never continuously in the loop, and `last_face_yaw` was usually stale, absent,
or near the head.

142 Part 0 is the commit that finally keeps a tracked face in the loop. And
`on_frame` refreshes `last_face_yaw` under **every** policy (`:557-561`) —
including while `Explore` is dropping those very frames a few lines later
(`:569-576`) — so a value that is fresh by its stamp and wrong by its bearing
is always sitting there to teleport to.

**Nothing in 142 Part 0 was reverted and nothing should be.** The fix Ryan
asked for exposed an older bug rather than caused one. The repair is the
teleport, not the focus caller.

## 3. THE CORRECTED MEASUREMENT, and my retraction

**I published "each head move is 2.3x larger (mean |dyaw| 5.6 -> 13.09 deg)"
to Ryan, to the planning session and to gx10-2. IT IS A REST-DEPTH CONFOUND
AND IT IS WITHDRAWN.**

My BEFORE window (20:51:48–22:51:48, the two hours before the restart) was
mostly a sleeping robot. Re-derived here with explicit bounds:

* `body.rest` depth first goes non-zero at **2026-10-05T21:06:55.008Z**;
* it reads `depth >= 1.0` from **21:55:36.649Z to 22:50:38.773Z** — **55 of
  that window's 120 minutes**;
* the AFTER window (22:53–01:03) has **26 `body.rest` rows and a maximum depth
  of 0.0** — every row awake.

And at rest the head is deliberately quieted, by design, in code: at `resting`
true, `Explore`/`Away` push nothing and `Orient` is off entirely
(`gaze_policy.py:603-604`); on the ramp down, explore's amplitude is
`coldest * factor` (`:689`) and its slew is `SLEW_DEG_PER_S * factor`
(`:697-698`) with `factor = 1 - depth` (`rest_factor`, `:230`).

**So the low BEFORE mean was a head being deliberately quieted, and I compared
a sleeping robot to an awake one and called the difference a regression.**

## 4. Depth-matched, per-move, and it says something different

Both sides `depth < 0.05`; per-move amplitude with `held_s` taken from the
COMPLETION row, never consecutive-pair deltas (section 9 fault 3).
BEFORE = 20:01:53–21:06:42 (65 min, pre-restart, depth 0).
AFTER = 22:53–01:03 (130 min).

```
                              BEFORE    AFTER
moves/h                        353.4    224.5   -36%
mean amplitude (deg)           49.33    39.59   -20%
max amplitude (deg)             91.9     92.1   =
mean deg/s                     13.63    15.60   +14%
max deg/s                       56.9     86.4   +52%
moves >40 deg, per hour        184.1     91.5   -50%
>40 deg AND >40 deg/s, per h     0.9      7.4   x8
```

**Fewer moves, smaller moves, half as many large moves — and eight times as
many large-AND-fast ones.** Ryan's "large fast movements" is literally
correct. My "2.3x larger" was not. **Only the fast tail grew.** Both of those
sentences belong in the record.

On the max-amplitude row, because it looks like an identity and is not quite
one: ~92° is the magnitude of the body's soft POSITION clamp
(`body/motion/channels.py:130`, `soft_lo=-1.6, soft_hi=1.6` = ±91.67°). The
clamp bounds position, not displacement, so a sweep from one limit to the
other would read 183.3° of amplitude and none does. Read it as the ceiling the
data stops at, not as a cap on amplitude.

## 5. THE ATTRIBUTION, by policy transition and not by proximity

The discriminating instrument is the policy transition a move BEGINS under,
with its lag. Depth 0 both sides, `amp >= 20°`, lag < 5 s:

```
win     transition          n    mean lag  mean amp  mean deg/s  n >35 deg/s
BEFORE  explore -> orient   62     0.07 s    71.2       21.7          5
AFTER   explore -> orient   89     0.14 s    66.7       29.3         23
AFTER   glance  -> follow   62     2.04 s    55.2       23.3          0
AFTER   glance  -> explore  11     0.67 s    44.1       23.9          2
```

**All 23 of the AFTER window's moves over 35 deg/s are `explore -> orient`,
with a mean lag of 0.05 s — the move starts in the same tick as the policy
row — and all 23 went NEGATIVE, away from an always-positive DoA**, landing
near −24°, a face bearing.

By policy in force, depth 0: `follow` ran 109.5 moves/h, mean 33.2°, and
**0 moves over 35 deg/s. It is the calmest policy in the data** — which is
luck, not design, because the follow path is bounded by nothing in the brain
at all (`slew()`'s own docstring, `gaze_policy.py:357-361`: "The face-follow
path does not come through here at all").

Why proximity could not have found this is section 9 fault 4.

## 6. A worked example from the ledger, 00:46:00–00:46:16

Quoted in full because it is the whole fault in six lines.

```
doa readings (1 Hz), head steady at +46.2:  80, 35, 77, 44, 101, 81
00:46:11.050  social.gaze_policy  explore -> orient   (101 and 81 differ by 20 = AGREE_DEG exactly)
00:46:11.081  body.pose  moving=1  yaw=+44.14  held_s=5.621   <- head had been still 5.6 s
00:46:11.812  body.pose  moving=0  yaw=-18.99  held_s=0.731   <- 63.1 deg in 0.731 s = 86.4 deg/s
00:46:11.815  social.gaze_policy  orient -> explore           <- cancelled after 0.765 s of a 3.0 s TTL
```

Read it in order. The sound was to the LEFT (+81). The reflex's target can only
ever be positive of the head's own yaw (`orient.py:111` adds the mean of two
non-negative readings to the head's signed yaw and clamps to ±60, so the goal
was +60). **The head went 63° to the RIGHT, to −19, in 0.73 s** — because
`_enter` teleported the slew's internal yaw to `last_face_yaw`, and that is
what got pushed. The orient was then cancelled 0.765 s into its 3.0 s TTL by a
face frame arriving at that very bearing (`gaze_policy.py:578-581`), which is
the same `last_face_yaw` the head had just been thrown at.

The two readings that fired the reflex, 101 and 81, differ by **exactly 20.0**,
which is `AGREE_DEG` (`orient.py:58`, tested at `:94-95`). Six consecutive 1 Hz
readings of 80, 35, 77, 44, 101, 81 contain no two adjacent values that are a
measurement of the same thing.

## 7. THE INPUT THAT CHANGED: sound, not vision — and a headline I withdraw

**I published "a perception detection storm" to Ryan, to the planning session
and to gx10-2. THE HEADLINE IS WRONG AND I WITHDRAW IT.** It came from the
broken time bound of section 9 fault 1, which admitted about 71 minutes of rows
into a window labelled 15 minutes and inflated every count by roughly 5x.

Re-derived with explicit ISO bounds. The fifteen minutes before the disarm,
`[2026-10-06T00:56:43, 01:11:43)`, with `room_now.n_present = 0`:

```
body.doa                 632   42.1/min
body.pose                337
object.leave             137    9.1/min
object.enter             136    9.1/min
social.gaze_policy        67    4.5/min   (orient 27, explore 22, follow 12, glance 6)
wake_delivered            23    1.5/min   (23 of 23 DECLINES, spoke=0 on every row)
person.attentive_flip     19    1.3/min
scene.lighting_change     13    0.9/min
person.enter               9    0.6/min
person.key_migrated        3    0.2/min
```

The matched baseline, the fifteen minutes before the 22:51:48Z restart,
`[2026-10-05T22:36:48, 22:51:48)`:

```
object.enter              38    2.5/min
body.doa                  18    1.2/min
social.gaze_policy        15    1.0/min
person.attentive_flip     10    0.7/min
person.enter               2    0.1/min
person.key_migrated        0
scene.lighting_change      0
```

**The conclusion changes, and this is the important part.**

* **`body.doa` 1.2 -> 42.1/min. 35x. THIS IS THE BIG CHANGE, AND IT IS SOUND,
  NOT VISION.**
* `object.enter` 2.5 -> 9.1/min, **3.6x**. A rise, and a background condition
  — not the driver.
* `social.gaze_policy` 1.0 -> 4.5/min, 4.5x — the CONSEQUENCE, not a cause.

**So the causal chain reads: the sound-direction input rose about 35-fold; the
orient reflex fired on it 27 times in fifteen minutes; and the teleport at
`gaze_policy.py:516` turned each of those into a 60–90° move at up to 91
deg/s.** The teleport remains the fault. What changed around it was the sound
rate, not a flood of phantom objects.

**And I drop the "phantom `person.enter`" framing too.** It is 9 in fifteen
minutes (0.6/min) against a baseline of 2 — presence churn was MILD — and
`room_now.n_present` read 0, so **the roster was not claiming a person was
there.** Nine enters is not a roster inventing people.

**One more inference of mine that the corrected data does not support, killed
here:** I said the detector was minting phantom objects. Enters per DISTINCT
key is **1.0 in both windows** (136 enters / 136 keys in the loud window, 118 /
118 in the quiet one), the labels are identical in both — `glasses, bottle,
microphone_stand, keyboard, screen, armchair, shelf, book, mouse`, ordinary
furniture — and `mean_sightings` (~2.0) and `mean_persistence` (~0.46) are the
same on both sides. **The per-key behaviour did not change at all; only the
rate did.** Every detection minting a fresh key with about two sightings may
well be an association weakness in the tracker, but it is this system's NORMAL
state, not tonight's anomaly, and it is not the incident's cause. Worth its
own look; not this one's.

### 7a. The camera is NOT stalled, and brief 140's premise does not apply here

Two fetches of the camera route 3 s apart returned **different sha256**
(`9d9bc6c7`, `8d5c8922`), both HTTP 200, 15 ms, 228 KB. So the frames are
genuinely changing and **brief 140's stale-frame-at-200 premise does not apply
to this incident**, and 140's self-heal would not have fired on it.

Twice over, in fact: 140 is not landed. There is no
`docs/results/140-camera-stall-self-heal.md`, and the body is at **0.8.7**
(`body/pyproject.toml:60`) where 140 asks for 0.8.8. **This refutes 140's
premise for THIS incident only and says nothing about 140 in general** — the
2026-10-03 stall it was written for was real and its brief stands.

A noisy detector on genuinely changing frames, plausibly low light near 01:00,
is a different fault needing a different instrument.

## 8. THE DISARM AND ITS CONFIRMATION

**The change.** `BRAIN_GAZE_POLICY=1 -> 0` in `brain.env`, one line, with the
reason and the way back written into the file beside it. Prior file kept at
`~/bench-archive/clause5-20261006/brain.env.before-gaze-disarm`. Verified here
without printing a value: the live file has exactly one `BRAIN_GAZE_POLICY=`
line whose value matches one of `_flag`'s OFF words and the archived copy's
does not; the two files differ by 12 lines and the live file is 10 lines longer
— the knob pair plus the reason and the way back.

**The polarity, read from its parser and not from memory.** `_flag`
(`app.py:812-815`) is a **DENYLIST**:

```python
return value.strip().lower() not in ("0", "false", "off", "no", "")
```

Only those five read OFF, so `BRAIN_GAZE_POLICY=flase` would read ON. The four
`BRAIN_SOCIAL_*` knobs use `_on` (`:823`), the ALLOWLIST, against `_ON_WORDS`
(`:820`). Two polarities in one file, as CLAUDE.md records.

**What the knob actually gates, which is far less than its name suggests.** Two
things only: `boot_policy(cfg.gaze_policy)` at `app.py:2310`, which with the
knob off boots `Follow(None)` instead of `Explore()` (`gaze_policy.py:296-298`);
and `if cfg.gaze_policy:` at `:2316-2323`, the `OrientReflex` construction and
its `on_doa` wiring. **`Explore`, `Follow` and `Glance` keep running through
L3's `set_policy` (`moment.py:782`) and `bid.py:431`, so Follow and 142 Part
0's focus fix are untouched.** A far more surgical knob than its name reads.

**Gated restart 2026-10-06T01:11:43.452Z** (`brain_started`), new child
**577146**, knob confirmed from the running process's environ by name, and
`/health` `body.orient` reading `null` (`app.py:5175`, whose own comment says
`null` is what the knob being off looks like).

**Confirmed quiet, re-derived, `[2026-10-06T01:17:13, 01:32:13)`:**

```
social.gaze_policy    8     glance 3, explore 3, follow 2, orient 0
body.doa            387     25.8/min
object.enter         98      6.5/min
body.pose           122
```

**Head peak 32.2 deg/s** — under the 35.0 declared limit — against 91.2 in the
thrash, with the sound input still arriving 387 times in the window, 21x its
pre-restart baseline of 1.2/min.

### 8a. A correction to my own confound argument, found while writing this

I told the planning session that "the unchanged DOA rate across the disarm,
42.0/min -> 40.1/min, is what breaks that confound". **That does not reproduce
and I withdraw it.** The DoA rate FELL across the disarm. Per 15-minute bucket,
re-derived:

```
00:30-00:45  623   41.5/min
00:45-01:00  648   43.2/min
01:00-01:15  641   42.7/min   <- the disarm is at 01:11:43
01:15-01:30  415   27.7/min
01:30-01:45  147    9.8/min
01:45-02:00  224   14.9/min
```

So "the input is unchanged and only the head changed" is not an argument I
have. The storm easing and the knob are NOT separated by the input rate.

**They do not need to be, because the knob's effect on orients is STRUCTURAL
and I should have led with that.** `Orient(...)` is constructed in exactly ONE
place in the entire brain — `orient.py:112`, inside `OrientReflex.feed` — and
`moment.py` imports only `Away`, `Explore`, `Follow` and `Policy` from
`gaze_policy` (`:60-68`), so it cannot produce one. `OrientReflex` is built
only under `if cfg.gaze_policy:` (`app.py:2316-2322`), with `self.orient`
initialised to `None` (`:1640`). **With the knob at 0 there is no object in the
process that can set an `Orient` policy, so zero orient rows is a CERTAINTY,
not evidence.** What the confirmation window does establish is the thing worth
establishing: with the input still live at 21x its baseline, the head's peak is
32.2 deg/s and no other policy took over the thrash.

## 9. MY OWN INSTRUMENT FAULTS TONIGHT, all of them, written as mine

This section is the most useful part of the file.

**1. The `datetime('now','-15 minutes')` trap, and it did real damage.**
SQLite's `datetime()` returns a SPACE-separated stamp while `ts` is ISO with a
`T`, and `T` (0x54) sorts above a space (0x20), so `ts >= datetime('now','-15
minutes')` admitted **every row since midnight** — about 71 minutes, thrash
included. On the gaze question it reported 315 `social.gaze_policy` rows and
129 `orient` where the correct ISO bound reports **8 and 0**, and **I had
already published "the thrashing has resumed" off it.** On the perception
question it inflated every count by roughly 5x and produced the **"detection
storm"** headline I published to Ryan, to the planning session and to gx10-2,
**which then shaped the causal story in the first draft of brief 145.**

**One bad bound propagated into three sessions and a task brief before a
control caught it.** CLAUDE.md documents this trap in three directions
(T-against-space too many, epoch-against-text everything, trailing-`Z` one
second short) and I walked into the first.

**The control that caught it, which is the lesson:** running both bounds on the
same question in ONE call and seeing 315 against 8. A windowed count is checked
against its all-time or wider-window control in the same call, and
equal-or-implausible is the instrument, not the answer. Every count in this
file was re-derived that way; the all-time control for the five events in
section 7 reads `body.doa` 101,378, `object.enter` 70,650,
`social.gaze_policy` 11,696, `person.enter` 3,981, `person.attentive_flip`
3,654, `scene.lighting_change` 2,661 — none of them equal to a window.

**2. The 2.3x rest-depth confound** of section 3, published three times before
it was withdrawn: a sleeping robot compared to an awake one.

**3. `body.pose` read as a POSITION stream when it is a moving-EDGE stream**,
so every consecutive-pair deg/s figure I quoted was the wrong instrument.
`brain/body/telemetry.py:220-222` returns early unless `moving` changed:

```python
moving = bool(row[POSE_MOVING])
if moving == self._moving:
    return
```

and `pose_out.py:61-71` says the same from the other side, and says why both
edges are sent: "`brain/body/telemetry.py` writes **one ledger row per change
of `moving`**, carrying `held_s`, the duration of the state that just ended...
Reporting both edges is what makes the brain's `held_s` the duration of the
move." Verified: 889 `moving=0` against 890 `moving=1`, strict alternation.
A pair of consecutive rows is a start and a finish, or a finish and the next
start, and only one of those is a move.

**4. A proximity attribution confounded by base rate.** I published "123 of
203 big jumps follow a `body.doa` within 2 s". DoA fires every 2.2 s, so it
wins any nearest-preceding-event test by frequency alone. A conditional lift
puts every gaze kind and `social.act[composed]` BELOW 1.0, and the
`body.pose` sanity row itself scores 5.06. **Proximity lift cannot find this
fault at all: the fault is a STATE TRANSITION, not an event rate.** Section 5
is what replaced it.

**5. A "wake storm" that was DECLINES.** I read `wake_delivered` rising and
called it a wake storm. Re-derived in the correct pre-disarm window: **23 rows,
`spoke = 0` on all 23, every one a decline**, with the reason sitting in the
row's own `why` column — 13 "scene.lighting_change does not wake", 9
"person.enter does not wake", 1 "person.leave does not wake". **Read the `why`
before the count.**

**6. `scene.lighting_change` called new.** It dates to
**2026-09-12T02:28:18.813Z** and has 2,661 rows all-time. 24 days old.

**7. Two bound errors of a different kind.** A window bounded ON the restart
second picked up the DYING process's rows (CLAUDE.md's boundary-second rule),
and a `brain_started` bound at 01:12:00 missed the row at 01:11:43.452Z.

**8. A `union_check` blind spot I alleged and retracted.** I told gx10-2 its
check might miss a path built as `REPO_ROOT / "docs" / "NAME.md"` inside
`read_text()`. `tests/test_union_check.py:44` is exactly that shape and it
sits inside `WRAPPED = '''...'''` (opened at `:37`), a fixture whose own
comment at `:36` reads "THE WRAPPED READ, which is the real shape from
`tests/test_quiet_gate.py`" — sample source fed to the matchers as DATA. **The
tool was right.** A tool that flagged its own fixtures would be the
71-files-naming-CLAUDE.md shape again.

**9. A `.pth` grep so loose it matched tree ids** — any 16-hex string — in a
receipt summary.

**Nine faults, and seven of them are one shape:** an instrument that reported
something other than what I read it as, in a form that looked like data. Two
of the nine (1 and 2) reached Ryan before a control caught them.

## 10. Three naming corrections for the record

* **The gaze-policy row's field is `policy`, not `kind`.** `describe()`
  returns `{"policy": policy.kind}` (`gaze_policy.py:308`). Every query in
  this file groups on `$.policy`.
* **`social.act kind='composed'` is written by `brain.social.bid`**, not
  `brain.social.perform`. `bid.py:321` writes `kind=rows.ACT_COMPOSED` under
  `WRITER = "brain.social.bid"` (`:64`); `perform.py` writes under
  `WRITER = "brain.social.perform"` (`:39`) at `:159` with
  `kind=rows.KIND_FOR_RUNG[rung]`, which for the words rung is
  `ACT_WORDS = "remark"` (`rows.py:479`).
* **`GLANCE_ASIDE_TRAILING_S = (6.0, 12.0)` is at `rows.py:333`, not `:332`.**
  `:332` is `GLANCE_ASIDE_HIGH_S = (15.0, 40.0)`.

## 11. UNTESTED / OPEN, by name

* **The one-line teleport fix is being built in a worktree and is NOT landed.**
* **The DoA sign question gates re-arming A2.** Re-derived at 01:58:19Z:
  `body.doa` has **101,387 rows, 0 negatives, min 0.0, max 180.0**, and
  `doa_confidence` is JSON-null on **101,387 of 101,387 — 100%, by design**
  (the body sends `doa_deg` alone, `body/shell/audio.py:4160`). Both the
  contract (`body-protocol-v2.md:611`) and the writer
  (`audio.py:4150-4156`) declare it SIGNED, "positive left". The conversion at
  `audio.py:4158-4159` is a pure scale with no wrap and no `abs`, so the
  degrees inherit the upstream radians' range exactly, which makes
  truncation on our side unlikely and a half-plane magnitude likely — but it
  does not close it, and `DoAPoller`'s docstring (`audio.py:2325-2356`) records
  that this box cannot establish the array's convention at all. The gate is a
  **known-bearing sound on the Pi, left and right, read against `doa_deg`**.
  `orient.py:34-38` asked for this measurement when it was written and never
  got it. Brief 145 section 5c carries it; no patch is proposed, because the
  fix differs by answer.
* **Why the sound-bearing rate rose 35-fold is uncharacterised.** The biggest
  input change of the night and nobody has a mechanism for it.
* **`glance_aside_period_s` has no production caller.** Defined
  `moment.py:279`, exported `:422`, called only from
  `tests/rules/test_social_moment.py:276-277`. Design 3.1's "a look aside every
  6–12 s" is not wired.
* **The commanded-goal instrument does not exist.** No ledger row and no
  `/health` field carries the orient's `target_yaw` or `last_face_yaw`:
  `describe()` carries the kind and the key by design (`:301-316`), the relay
  snapshot (`:722-734`) carries no bearing, and the reflex snapshot
  (`orient.py:119-121`) carries counts and `last_orient_at`. **Tonight's
  attribution is therefore inference** — strong, 23 of 23 with the arithmetic
  matching the landing to a tick, but not closed.
* **`AGREE_DEG = 20.0` is being satisfied by noise** (section 6). Noted, not
  changed; the right fix depends on the DoA answer.
* **`BRAIN_GAZE_POLICY` stays 0** until the teleport fix lands AND the sound
  rate is understood. Re-arming over a 42-a-minute input resumes the thrash.

## 12. Clause 5's waiver paid for itself, first real use

The disarm restart's gate printed:

```
CLAUSE 5 OPEN — COURTESY WAIVED (0 s) ... his quiet is 567.5 s,
MEASURED and PRINTED and not waited on
```

**Under the old 600 s clause, the restart that fixed his robot would have been
held** — by 32.5 seconds, on a courtesy he has declined four times. The waiver
is `COURTESY_SECONDS = 0` at `tools/quiet_gate.py:469`, with the wording above
at `:705` and `:774` and the way back at `:451`
(`COURTESY_SECONDS_RULED_2026_09_18 = 10 * 60`), landed `e4c18688` after Ryan
said so in this session's terminal ~23:3xZ on 2026-10-05.

**First real use, about 90 minutes after he authorised it.**
