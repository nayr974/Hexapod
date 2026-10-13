# Results 152: the re-arm, rehearsed offline before Ryan's window

**Box:** gx10-2. **Brief:** `docs/tasks/152-rearm-rehearsal.md` (planning session,
2026-10-09, amended 2026-10-13 at `4b845905`). **Worked:** 2026-10-13, 17:0xZ to
19:0xZ. **Raw:** `bench/152/`.

Ryan's window is for CONFIRMING, so every path the re-arm enables is driven
offline first, in sequence, through the production constructors. This file is
that rehearsal. **Three of the brief's own premises did not survive the
measurement** and are corrected in §1 before anything is reported against them;
the stages that remain are driven end to end in §2, the three reverse-applies in
§3, the simulated hour in §4, the arming script in §5, and the knob set gx10-1
should use in §6. §7 is what this rehearsal found that the brief did not ask
for, and §8 is what is owed.

Nothing on this box touched the live brain store, no unit was installed, no
engine was stopped, and nothing was deployed. Every store in here is a
`tempfile` built by `Store.open`.

---

## 1. Three premise corrections, each measured before it was used

### 1.1 The 3 deg emotion bound does not exist. It was reverted a day before the brief's amendment.

The brief's stage 2 is *"a `curious` act fires and the commanded head goal stays
within 3 deg of the face (body 0.8.9's bound, exercised through the real emotion
spec)"*. Body **0.8.10** (task 156, 2026-10-12) reverts 0.8.9 entirely, on Ryan's
word: *"it's too flat, but the emotion animations were never an issue before the
social gazes"* and *"Let's revert it back to the full ranges"*. The header
(`body/src/body/__init__.py:5-57`) records what came back: `EMOTION_SUPPRESSION`
0.0 -> 0.5, `BASE_WEIGHT` 1.5, *"the bound and `motion/gazefirst.py` gone
entirely"*, every spec at its full range, and the measured worst facing error
back at **55.04 deg** (`curious` at a 60/15 bearing) — 0.8.9's own BEFORE table
reproduced row for row, *"which is how a revert proves it reverted"*.

So a stage asserting 3 deg would fail on the live robot for the correct reason,
and one asserting 55 deg would be asserting the lurch. **0.8.10's second half is
the subject instead**: the `emotion` frame's optional `facing`, sent `false` by
the brain for an act during a conversation, which the body answers by
withholding that activation's PULLS on `channels.FACING_CHANNELS` (head.pitch and
head.yaw) while keeping the antennas, the eyes, body_yaw, head.roll, the three
translations and every mass/stiffness/damping modulation.

### 1.2 And that fix cannot fire today. Two independent routes, both unwired.

The sharper half, and it is mine: 156(b)'s brain half is at `10c77a2d`, this
box's own commit. It has **no production caller**.

* `MomentTask.tick` is the only site that knows a conversation is in progress
  (`moment.py:1790`, reading `conversation.state` off the scene row), and it
  hands that reading to exactly one consumer — `Answerer.answer`
  (`moment.py:2298`, keywords `in_conversation` and `speaking`). That call
  passes **no `episode_s`**, and `rung_for` needs `episode_s >=
  EPISODE_RUNG1_S` to return an emotion-bearing rung: *"An episode length of
  None is NOT zero — it is 'the opening row did not say' — so it declines
  rather than guessing short"* (`bid.py:113-115`). `episode_s` has exactly one
  assignment in `brain/src` (`l4.py:305`) and it is not on this path.
  `compose(RUNG_GLANCE)` is `[glance]`, so the answer path emits no animation
  at all.
* Worse during a conversation, and only the SEQUENCE shows it: the same tick's
  `_hold_head` has just put the policy at `Follow(id:Ryan)`, and at `follow` the
  `episode_s is None` arm returns None rather than a glance (`bid.py:123-124`:
  a glance at someone the head already follows is a no-op the person cannot
  see). **Measured: the opening is DECLINED, `acts` 0, and no `social.act` row
  is written at all.**
* The two sites that CAN reach `_emotion` — `perform.py:98` and `l4.py:558`,
  both calling `initiate` — pass no `in_conversation`, so both take the
  permissive default `False` and send `facing=not False`. Read by AST, with
  `moment.py`'s `answer` call as the positive control (keywords
  `['in_conversation', 'speaking']` against `['beeps', 'rung', 'speaking',
  'valence', 'who', 'why']` and `['rung', 'valence', 'who', 'why']`).

Neither default is wrong: `bid.py:299-302` argues the permissive one
deliberately — *"a missing reading must not quietly suppress an animation Ryan
has asked to keep"* — and that is right. What is missing is a caller. **So the
robot sends `facing: false` never, and during a reply the `curious` animation
keeps both facing channels.** Driven through both halves on this box, the peak
is **48.70 deg of head yaw** (0.8500 rad) and 12.61 deg of pitch, which is the
49 deg sway the header names.
**CORRECTED 2026-10-13 20:5xZ (gx10-1's citation check, and it is right): THOSE
TWO NUMBERS ARE THE SPEC'S OWN LITERALS, NOT MEASUREMENTS OF THE HEAD.**
`emotion_specs.py:257` is `OscillatingPull(CH_HEAD_YAW, amplitude=0.85,
freq_hz=0.2, weight=0.8)` — 0.85 rad IS 48.70 deg and 1/0.2 Hz IS the 5 s
window — and `:251` is `StaticPull(CH_HEAD_PITCH, -0.22, 0.4)`, where 0.22 rad
IS 12.61 deg and is not even oscillating. With one voice active at
`MAX_INTENSITY` and `my_factor=1.0`, the bus target CANNOT be anything else, so
recovering those values through the chain is a check that the chain is
CONNECTED, not a reading of what the head did. What this arm genuinely
establishes is the DISCRIMINATION — weight 0.0 on both facing channels with
`facing: false`, full authority without it — and the magnitude is the spec
restating itself. The two decimals came from the rad-to-deg conversion, not from
an instrument, which is the prose-qualifier fault wearing a measurement's
precision. The measured figure in this family is the achieved facing error,
**55.04 deg worst** (11 specs x 3 bearings at the real integrator at 47 Hz,
head seeded ON the face, worst over 6 s, `body/src/body/__init__.py:32-38`;
`:22` carries the same number with every method term stripped and is the
mention NOT to cite). **AND IT IS NOT COMPARABLE TO A LIVE PEAK EITHER**
(gx10-1, 21:1xZ): 55.04 is a worst over a CONSTRUCTED population of 33
spec-bearing pairs from a seeded start, and a live peak during replies is one
sample from an uncontrolled one — the head starts where the last tick left it,
the bearing is wherever his face is, one reply is one spec at one bearing.
Same unit, same name, different quantity, both real measurements. The 6 s is a
METHOD TERM too: it contains one full 5 s period from a KNOWN START, which a
live window at an arbitrary phase cannot. What the robot can answer is the
DISCRIMINATION (weight 0.0 while a reply is active, restored when not); the
magnitude comparison is an offline re-run of that sweep, which is task 164's
own arm.

This is the family CLAUDE.md records three times — `Gate.decide` with no
production caller, `box_census.sh` with no caller for ten days, *"a knob
declared and read is not a knob consulted"* — and it was found the same way, by
reading for a caller instead of inferring the wiring from the field's existence.
Pinned by `test_STAGE_2_THE_TWO_SITES_THAT_CAN_ANIMATE_NEVER_PASS_IN_CONVERSATION`
and `..._THE_ANSWER_PATH_CANNOT_REACH_AN_EMOTION_SO_THE_FLAG_IS_MOOT`, both of
which red the day it is wired.

**Not fixed here, and the reason is the window.** Wiring it means either passing
`episode_s` into the answer path (which changes which rung answers an opening,
i.e. whether the robot animates at all on an attentive episode) or passing
`in_conversation` into two initiate sites (which changes how every initiated act
moves the head). Both are behaviour changes on the head days before a window
whose purpose is confirming. §8 carries it as owed, with the two shapes named.

### 1.3 There is no periodic glance aside to drive.

Stage 3's *"a glance aside and back"* is design 3.1's *"follow, with a look
aside every 6-12 s"*, and `render`'s own comment says *"the looks aside are the
relay's glances, not a different policy"* (`moment.py:324-325`). The band those
glances would be drawn from is `glance_aside_period_s` — and **no code under
`brain/`, `mind/`, `perception/`, `body/` or `tools/` calls it.** It is exported
in `moment.__all__`, asserted by two lines of `tests/rules/test_social_moment.py`,
and consumed by nothing. The only `Glance` any production path constructs is
`bid._glance`'s, on a rung-0 act (`bid.py:531`).

**My first version of this pin was blind and said "no callers anywhere".** It
excluded lines starting with `moment.py` by substring, which also excludes
`test_social_moment.py`. One substring, two files, and the stronger claim — the
same shape as this morning's `box_census.sh` reading. The pin now names its
population by DIRECTORY, prints the full occurrence list in its message, and
carries a control asserting the two test callers ARE found, so a grep that
matched nothing cannot pass as "no production caller".

So stage 3 is driven as the glance the robot can actually perform: a glance TO a
face from Explore, and the next render taking the head back.

---

## 2. The sequence, stage by stage, as measured

`tests/rules/test_rearm_sequence.py`, **23 tests, all green**
(`.venv/bin/python -m pytest`, 2026-10-13T18:5xZ). One `Rig`, one hand-advanced
clock shared by every object, and `app.py`'s own construction line for line
(`app.py:2332-2337` for the relay and its policy driver, `:2437-2446` for the
moment, the answerer, the gate and the task) — because the fault this brief sits
under was a constructor that did not exist.

Every scene is built by the writer's own row constructors (`scene_row`,
`scene_person`, `conversation_block`, `opening_row`) and appended by
`SceneTask._emit`; every frame is built by `perception.gaze.build_target` and
published through `GazeDocument`; every stamp comes from
`perception.gaze.iso_ms`. The scene row's key set is asserted equal to
`scene_row`'s at both levels, and the conversation WORD is the writer's verdict
rather than a string typed in the test.

| stage | drive | reading, from `/health.social.moment` unless noted |
|---|---|---|
| 0 | the two knobs through `_on` / `_flag` | allowlist OFF on a typo (`_on('yse')` False), denylist **ON** on a typo (`_flag('yse', False)` True) |
| 0 | knob off | `enabled: false` with a reason, and **no counters** — an off layer and an idle one read differently |
| 0 | `BRAIN_GAZE_POLICY=0` / `=1` | boot `Follow(None)` / boot `Explore` |
| 0 | the key paths item 3 reads | `plainer` at `.answerer.plainer`, `views_held`/`period_s` under `.moment`, `hold_offers` on `body.gaze_relay.counters` — asserted as PATHS, never as a count (19 -> 18 -> 20 in three readings) |
| 1 | `Follow(id:Ryan)` + 5 frames labelled `Ryan` | `passed` 0 -> 5, `dropped` 0, `reaching.pair.open.passed >= 1` |
| 1 | the same policy, frames labelled `Rondeau` | `passed` 0, `dropped` 3, `counters.policy_dropped == 3`, relay's own `dropped` **0** |
| 1 | an unlabelled frame | `track:9` passes a `Follow('track:9')` and is dropped by `Follow('id:Ryan')` |
| 2 | the real tick, conversation in progress | policy `follow id:Ryan`, opening **declined**, `acts` 0, **0 emotion frames**, no act row (§1.2) |
| 2 | the same tick at idle (the control) | answered 1, rung 0, `parts ['glance']`, still 0 emotion frames |
| 2 | `episode_s` passed by hand, then the brain's frame through the real body | frame `facing: False`, `facing_off` 1, `facing_bad` 0, **weight 0.0 on both facing channels**, `body_yaw` and `ant_left` still pulled |
| 2 | the same act with nobody passing the flag (today's robot) | no `facing` key, `facing_off` 0, the facing channels pulled at full authority — peak bus target 0.8500 rad, **which is the spec's own amplitude** and not a reading of the head (corrected, §1.2) |
| 3 | a rung-0 act from Explore | relay `glance id:Ryan`, `dwell_s` 1.05; next tick `explore` — the head comes back |
| 1' | his turn again | `policy follow`, `best_f` **1.0**, openness `engaged` |
| 4 | `hold_window_s(1.0)` + 1 s of idle | **814.149 s**, then `explore`, `best_f` **0.2496** against `FOCUS_TRAILING_F` 0.25; the relay's Explore `period_s` equals the published one |
| 5 | a `mind.drives` row at restless 1.0, written through `mind.drives.levels` | published `restless` 1.0, `period_s` **(6.4, 16.0)** against (16.0, 40.0) — 2.5x sooner, the bands TILING at equality |
| 6 | one attentive episode EDGE | `best_f` 0.2475 -> **0.4433**, a rise greater than `FOCUS_LOOK`/2 |
| 7 | the same reading | `follow id:Ryan` from the **trailing** band, openness still `available` — one look is not a turn |
| 8 | 3.0 s of heartbeats at `HEARTBEAT_PERIOD_S` (0.1 s) | feed `relaying`, cursor **frozen at 1**, `unchanged` 30, `passed` unmoved, perception's `heartbeats` 30 / `frames` 1 |
| 8 | the same span with nobody writing | feed **`stale`** ("the document is not being rewritten: perception stopped, 1900 ms old against a 400 ms horizon") |
| 8 | writing every `HEARTBEAT_DIVISOR - 1` periods | still `relaying` — the claimed margin, driven |

**Three choices worth stating, as the owner.**

* **The idle window and the explore cadence are DERIVED in the test**, never
  typed: `moment_mod.hold_window_s(1.0)` and `moment_mod.explore_period_s(...)`.
  `moment.py:136` forbids typing 814 ("`FOCUS_HALF_LIFE_S` went 20.0 -> 407.07
  and `EXPLORE_PERIOD_S` went (8,20) -> (16,40) within four days, two tests went
  red on exactly that"), and the same argument applies to the bands. A guard
  asserts `810 < hold_window_s(1.0) < 820` so a change to either constant is
  read here rather than silently changing what the stage waits for.
* **The restless level comes from `mind.drives.levels`, the writer's own
  function**, and `quiet_hours` is asserted False for the chosen instant first —
  because `restless_level` returns 0.0 inside quiet hours whatever the ramp
  says, and a silent 0.0 would make stage 5 assert the band it was already in.
  This zone's rules have already moved under this suite once (America/Vancouver's
  permanent DST, 2026-10-01).
* **`MomentTask.tick()` returns None when the row did not change** ("Decay,
  decide, render, and write ON CHANGE", `moment.py:1199`), so two of these
  stages produce one. My first version asserted `tick() is not None` at every
  stage and went red on exactly those two — a reader taking "no change" for "did
  not run", the convincing-zero family in a return value. Every tick now goes
  through a helper that asserts the task's own `ticks` counter advanced.

---

## 3. The three reverse-applies, each alone

`bench/152/reverse_apply.py`, output in `bench/152/reverse-apply.log`. Each arm
runs the baseline first and stops if it is red, asserts its anchor appears
exactly once, drops the module's `.pyc` and pushes the source mtime forward,
restores in a `finally`, and then asserts `git diff --quiet` on the path —
every one of those paid for in this repo (task 112's entity pages, task 134's
four identical anchors, task 112 C.6's same-second bytecode, task 112 C.3's
restore that un-wrote landed work).

| fix | reverse-applied | red |
|---|---|---|
| **frame_who** (`3cf370a4`) | `return f"{ID_KEY_PREFIX}{label}"` -> `return label` | `AssertionError: a named Follow dropped the frames it was named for: passed 0 -> 0, dropped 5` — the 2026-10-09 shape exactly: passed frozen, dropped climbing, `/health` reading `policy: follow` |
| **the facing withhold** (156(b), replacing the reverted bound) | `facing=not in_conversation` -> `facing=True` | `KeyError: 'facing'` at the wire assertion, before the body is reached |
| **the heartbeat** (149 item 2) | `ok = self._write()` -> `ok = True` | `the feed read 'stale' after 3.0 s of heartbeats` — both stage-8 tests red |

Two honest notes. The `frame_who` arm reds **1 of its 2** tests: the
track-fallback test does not depend on the label line and the harness says so
rather than counting it. The facing arm reds at the WIRE rather than at the
pull, because the join test asserts the frame's field before feeding the body;
the pull consequence is the companion test, which is green **because that is
today's behaviour** (§1.2) — so for this fix the reverse-apply and the live arm
are the same reading from two directions.

The heartbeat anchor is the one case where the uniqueness assertion is not a
formality: `perception/gaze.py` has **two** `heartbeat` methods, and
`GazeStage.heartbeat` three hundred lines above writes nothing by design.

---

## 4. The simulated hour: no band moved, and the arm that says why

**Re-run as-is on this tree, `bench/136/simulate_hour.py` is byte-identical to
its 2026-10-05 baseline** — 74 of 74 summary fields equal against
`bench/141/simulate_hour-after-141-commit2.json`. All six band verdicts hold:
band 1 `in_band`, band 2 `non_increasing`, band 3 `direction_holds`, band 4
`never_more_than_one`, band 5 `in_band`, band 6 `in_band`. Output in
`bench/152/simulate_hour-152.json`.

**That answer is worth nothing on its own**, for the reason task 141 commit 2
wrote into this harness's own sibling: *"an instrument that cannot see its
subject is not evidence about it"*. 136's harness builds a fresh empty store per
hour, so `state.mind.drives` is absent in all 80 of them and
`Moment._restless_level()` returns its 0.5 default — which is exactly the old
`EXPLORE_PERIOD_S` constant Part 3 replaced. A reading that cannot move is not a
reading that did not move.

So `bench/152/simulate_hour_restless.py` seeds the drives row at the top of the
ramp through the `seed_store` hook 141 added, paired and interleaved with
identical seeds, reading the seeding back first (a `write_state` that silently
declined would leave the arm measuring the default under the restless label):

```
40 paired hours, settled against restless-1.0:  gate_counters_differing {}
cadence at the default 0.5 : (16.0, 40.0) s      render's own period_s: (16.0, 40.0)
cadence at restless 1.0    : ( 6.4, 16.0) s      render's own period_s: ( 6.4, 16.0)
```

**The gate is blind to the restless level by construction** — every counter
equal across 40 pairs — because the gate's arithmetic does not consult the
explore cadence at all. What Part 3 moves is the cadence, 2.5x sooner, and that
is **not one of 136's bands**; it is pinned in stage 5 above instead. Reported
as post hoc, replacing no reading: 136's bands were pre-registered at `637d47aa`
before the gate existed.

One record correction while comparing: `bench/136/simulate_hour.json` is the
**2026-10-02** output and the script changed at `64a31241` on 10-05 (additively,
proven byte-identical then). 45 of its 75 summary fields differ from today's,
and all of that movement is between 10-02 and 10-05 — not 152's. The baseline
for this item is the 141 file, and a comparison against the 136 file would have
been two instruments read as one quantity.

---

## 5. The arming script, driven to all three exits

`tools/rearm_read.py` (stdlib only), `tests/rules/test_rearm_read.py`,
**11 tests green**, over a real loopback `/health` on an ephemeral port
(`127.0.0.1:0`, allowlisted in `tests/conftest.py` with its reason) — not a
patched opener, because the one thing that can fail in a re-arm window is the
request itself, which a monkeypatched opener exercises never.

`--health-url` is REQUIRED with no code default (147 B.2: a service address in a
code default is a silent fallback to a dead host). `--store` defaults to
`~/.local/share/hexapod/hexapod.db`, which is the STORE and not
`~/.local/state/` (the log directory). Exits: **0** CLEAR, **1** a named clause
failed, **2** the read could not be taken — the third separate from the second
on purpose, because "I could not look" and "I looked and it is wrong" are
different answers.

Five clauses, each driven both ways: the layer is on; `passed` climbing with
`dropped` 0 across two samples; the head-speed cap against the explore slew with
nothing clamped while we watched; the policy naming him; `state.mute`. Plus
`Follow(None)` reported as **not a failure** (knob off is the behaviour that
tracks a face), a published `None` printed as `last_error: NoneType = None`
rather than read as absent, and a `MISSING` sentinel distinct from a published
null.

**Three corrections the script carries.**

* **Item 3's "pose stream's last 60 s peak deg/s and big-and-fast count" does
  not exist.** `state.body_pose` is a state row overwritten every frame
  (`telemetry.py:352-365`) and the `body.pose` ledger row is written **only on
  the moving edge** (`:367-385`, `if moving == self._moving: return`), so a
  difference between two edge rows is an average over an arbitrary interval and
  would understate a fast move. What is published is
  `/health.body.motion_detail.head_speed` — the body's own budget counters. The
  clause reads the cap against the slew and whether anything was clamped while
  we watched, and the output says **head.yaw ONLY**, because `clamped_ticks`,
  `clamped_moves` and `cap_deg_per_s` are head.yaw's alone (`budget.py:207`) and
  were quoted as general motion counters three times on 2026-10-13.
* **Four of the brief's `/health` key paths were wrong** and are corrected in
  §2's table.
* **The brief's `app.py:1331-1337` citation is three lines of tier URLs.** The
  knobs are at `:1352` (`_flag(…, False)`, the denylist) and `:1358` (`_on`, the
  allowlist).

**And two faults of my own, both caught by something that validates.**
`store.set("state", "mute", {"muted": False})` was refused by the store —
*"state has no column 'muted'"* — because `set` takes the row's COLUMNS and the
payload lives in `json`. And `mode=ro&immutable=1`, which I used to avoid taking
a lock, read *"no such table: state"*: `immutable=1` tells SQLite the file
cannot change so it **skips the WAL**, and `store.py:176` sets `journal_mode =
WAL`. Against the live store gx10-1 would have got an empty answer that read
clean — clause 5 failing for a reason with nothing to do with the robot.
`mode=ro` alone already avoids the lock and reads the WAL.

---

## 6. The knob set for the window, with and without the DoA sign

**There is no orient knob.** `app.py:2341-2347` constructs `OrientReflex` inside
`if cfg.gaze_policy:` and under no other condition, and the config carries no
orient field (`BRAIN_ORIENT` appears nowhere in `app.py`). So "arm the gaze
policy but leave orient off" is not expressible in the environment today, and
the brief's question has this answer instead:

| | knobs | what the head does |
|---|---|---|
| **DoA sign unmeasured** (recommended) | `BRAIN_SOCIAL_MOMENT=1`, `BRAIN_GAZE_POLICY=0`, `BRAIN_GAZE_RELAY` left at its default on | boots at `Follow(None)` — plain face tracking, what Ryan confirmed on 2026-10-09 — and the social layer still renders `Follow(id:Ryan)` the moment it names him, with the conversation hold in force. **No orient reflex is built.** |
| **sign measured** | both `=1` | as above, plus the Explore boot policy and the orient reflex |

**Driven, not read off `app.py`:** with `BRAIN_GAZE_POLICY=0` the rig boots
`Follow(None)`, the tick renders `Follow(id:Ryan)` after his turn, and 4 frames
pass with 0 dropped. The social layer reaches the head through
`GazeRelay.set_policy`, which that knob does not gate — it chooses the BOOT
policy and, in `app.py`, whether the reflex exists. What the first row costs is
the boot policy and nothing else, and for a confirming window that is the
cheaper default: the robot that boots tracking faces is the one Ryan already
approved.

Both rows are pinned (`test_ITEM_4_*`), including an AST assertion on the
reflex's single construction site and its guard, so the day a knob arrives this
section reds.

---

## 7. Findings this rehearsal produced

1. **156(b) has no production caller** (§1.2), two ways, with the robot
   animating the head during replies as the live consequence. Mine.
2. **`glance_aside_period_s` has no production caller** (§1.3); design 3.1's
   periodic aside does not exist on this robot.
3. **`episode_s` reaches `Answerer.answer` from nowhere**, so `RUNG_EMOTION` is
   unreachable from the answer path and an attentive episode can only ever
   produce a glance — or, while the head is already following, nothing. This is
   the same literal-where-a-quantity-belongs shape as 139.1's `pressure=0.0`.
4. **`CONVERSATION_TO_ROOM`'s missing writer** (gx10-2's older open item) was
   read inside this frame and is **not a fault**: `rows.py:101-108` records the
   absence deliberately, `CONVERSATION_ACTIVE_STATES` is DERIVED as "everything
   but idle", and `test_the_conversation_states_REACHABLE_BY_THE_WRITER_are_exactly_three`
   pins the reachable set so the day it gains a writer somebody must decide
   whether a conversation in the ROOM should flatten the facing channel. Closed,
   with nothing to build.
5. **The 136 simulated hour cannot see 142 Part 3** (§4), which is a property of
   the harness and not of Part 3.

---

## 8. Owed

* **Wiring 156(b)**, which is a behaviour change on the head and belongs in its
  own brief with Ryan's window behind it rather than in front. The two shapes:
  pass `in_conversation` at `perform.py:98` and `l4.py:558` (narrow, reaches
  every initiated act, needs the reading threaded from the tick to the gate), or
  pass `episode_s` into the answer path (wider: it changes which rung answers an
  opening at all). The first is the one the symptom asks for.
* **`glance_aside_period_s`**: wire it into the relay, or delete it and let
  design 3.1's line be a design line. Either is a decision, not a repair.
* The **DoA sign** stays Ryan's physical step (146 item 5).
* The re-arm itself is gx10-1's, in Ryan's window, running §5's script as its
  step line.

---

## 9. The receipt, and three readings taken with it

**GREEN, five gates, on the tree that carries this file's work.**

```
RECEIPT start 2026-10-13T18:57:52Z   HEAD b1a2f229  TREE 61ebe67181
dirty-lines-before 0 / dirty-lines-after 0
GATE lint          exit 0   18:57:52Z -> 18:57:55Z
GATE test          exit 0   18:57:55Z -> 19:05:38Z   8374 passed, 24 skipped, 1 xfailed
GATE test-overlay  exit 0   19:05:39Z -> 19:06:05Z   34 passed in 26.26s
GATE test-orders   exit 0   19:06:06Z -> 19:29:18Z   3 x 8374 (461.73 / 461.51 / 462.22 s)
GATE test-clock    exit 0   19:29:18Z -> 19:52:26Z   +30 / +180 / +400: "the 5 known
                                                     artefacts and nothing else"
RECEIPT end 2026-10-13T19:52:26Z sum-of-exits 0 over 5 gates
```

Read against its own log, not from the verdict line alone: `test-clock`'s three
offsets each carry their own `--check` verdict (the right instrument for that
gate, whose expected state is five failures and not zero), the collection census
printed `34 test(s) uncollected, 17 collected, of 300 test_*.py scanned` with
the interpreter named, and `test-overlay` then ran those 34. The census brackets
read `foreign=0 matched=0 own-cgroup=0 ps-lines=490/491` at all eleven readings.
NVRM: 0 in window with 2 kernel lines as the window's own denominator and
**1515 since boot** by the same `--since` mechanism as the non-zero control, so
the zero is a reading rather than a broken bound.

### 9.1 The total reconciled by name, two independent ways

8,374 = **8,334** (results 160's receipt at `ede416e5`) + **34** (this task:
`test_rearm_sequence.py` 23 and `test_rearm_read.py` 11, each measured with
`--collect-only`) + **6** (gx10-1's four incoming test files). The 6 is derived
by subtraction, so it is corroborated by a second route: `git diff ede416e5
5babf045` over those four files adds 8 and removes 2 `def test_` lines with no
`parametrize` change, which is +6 exactly.

### 9.2 The four `.pth` files did not move across a full receipt in the live tree

gx10-1 handed over a hazard at 19:1xZ: `push_gate.sh:156` and `:173` run a bare
`make lint` with neither `UV_PROJECT_ENVIRONMENT` nor `UV_NO_SYNC`, which on its
box built a 249 MB venv inside a worktree. On gx10-2 the same missing guard has
the opposite polarity — `.venv` here IS the live venv, so uv takes the checkout
as the project and syncs it. Measured:

```
9c46656d1ec4d330  _editable_impl_body.pth        2026-10-13T03:08:02Z
57854fbf2b5a81c3  _editable_impl_brain.pth       2026-09-07T10:07:10Z
1fd49e74d272c456  _editable_impl_mind.pth        2026-09-07T10:07:10Z
c5ba5ae4f4718076  _editable_impl_perception.pth  2026-09-12T22:16:33Z
```

All four name `/home/ryan/repos/Hexapod/<pkg>/src`, nothing is repointed, and
the four shas are **identical before and after this receipt** — so the gates'
own `uv run`s did not rewrite them either. The one that ever moved dates itself
to its cause: `body/pyproject.toml`'s 0.8.10 bump is `a5aef1ed` at
2026-10-13T03:05:27Z and that file's mtime is 03:08:02Z, 2 m 35 s later. **So
the guard's absence is invisible here until a member's metadata changes**, which
is the worst possible timing, because a version bump IS a publish: the one push
where a silently rewritten `.pth` would matter most is the one push that
rewrites it. gx10-1 took this as 162's item-5 arm ("the four shas are unchanged
across the push", which catches both boxes' polarities with one instrument).
What this cannot establish, since no prior sha was recorded on this box: "never
moved" rests on mtimes, and an absence check cannot tell "never rewritten" from
"rewritten identically". The four above are now the baseline that was missing.

### 9.3 The window's cost: gx10-2 has no instrument for it

CLAUDE.md requires every window to report its cost as Ryan's `role='user'` turns
AND the engine-side ERROR runs in the same bound, on the OUTAGE bound. **This box
cannot compute it**: `runs` and `turns` are the brain's store on gx10-1 and
nothing here touches it. And there was no outage to bound — five CPU gates, no
engine stopped, no unit installed, the speech units untouched, load `0.55` on 20
cores with `/proc/pressure/cpu` some avg10 `0.01` while Ryan was in the room and
talking (read at 19:2xZ, in the same call as the sentence). So the honest line is
that the cost is **unmeasurable from here and structurally zero**, not a zero I
measured. gx10-1 recorded the same shape from the other side for its own window:
0 of his turns AND 6 `TierUnavailable` runs, all six the robot's own, pairing
1:1 with six `social` turns against a 47-run control — and read without the
turns' `source`, those six are indistinguishable from the 06:55Z window that
really did cost him eight turns.

---

## 10. Corrections to this file, taken after it was written

1. **§6's knob set is already the running set**, confirmed from the live process
   rather than from `app.py` on both sides: gx10-1 read `BRAIN_SOCIAL_MOMENT=1`,
   `BRAIN_GAZE_POLICY=0`, `BRAIN_SOCIAL_ANSWER=1` off the brain's CHILD (the pid
   holding 3 fds on the store, not the `uv run` wrapper), child up since
   16:09:27 local. My driven reading and its live reading agree, so that row of
   the table needs no re-arm at all.
2. **AND THAT READING FOUND A FIDELITY GAP IN MY OWN RIG.** `app.py:2438-2441`
   builds the `Answerer` only `if cfg.social_answer`, inside the
   `if cfg.social_moment:` block; this rig built it under the moment knob alone
   while its docstring claimed `app.py`'s construction "line for line". Every
   assertion in this file is true of the live configuration (ANSWER=1, which is
   what gx10-1 measured), so nothing above is wrong — the gap was that the rig
   could not express the combination `app.py`'s own comment calls meaningful, "a
   moment that holds openness and focus and initiates, without answering".
   Fixed with task 164's commit: a third knob through the same parser, defaulting
   to the moment's value so no existing call site changes, and
   `test_THE_ANSWERER_SITS_UNDER_ITS_OWN_KNOB_AS_APP_PY_HAS_IT` driving both
   ways.
3. **§1.2's finding is the FOURTH of its family**, not a new shape (gx10-1's
   framing, and the right one): `Gate.decide` with no production caller,
   `MomentTask` never constructed, `box_census.sh` with no caller for ten days,
   and now `facing: false` with no caller. It is briefed as **task 164** and is
   wired in that commit; the publishing restart and the after-read against
   48.70 deg are gx10-1's — and that comparison needs the correction in §1.2
   first: 48.70 deg is a design constant, so an after-read must name whether it
   is reading the commanded amplitude (from the spec) or the achieved facing
   error (off the robot), never both in one column.
4. **The census in §9's brackets has a sharper limit than "the children have
   exited"** (gx10-1's own correction of its own wording): `own` increments
   INSIDE the `matched` loop (`four_gates.sh:220-222`) and `matched` read 0 at
   every call site, so **two of the three denominators are structurally zero**
   wherever the census is called, and the classifier ran over an empty candidate
   set. `own-cgroup` reads 1 only nested inside the harness's own pytest.
   `ps-lines` is the only live denominator, which is why it is the one quoted.
5. **A second "nobody here" exists and is NOT near this file's readings**
   (gx10-1, 2026-10-13): in a 46 s episode the roster held the `id:` key at
   `status=known` and the scene row's `who` at rung `id:`, while `n_present`,
   `people`, `names` and `identity_states` read empty for 38 of the 46 s — the
   `in_view` detection-gap path (`age_s <= 4.0`), not a key demotion. Every
   stage here reads `scene.people`, the ARRAY, which held the person throughout,
   so no reading in this file is affected; what that episode reaches is the
   brain's context block, which 159 scopes out explicitly.
