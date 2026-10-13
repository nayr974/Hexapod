# Results 164: `facing: false` now has a caller, at the one funnel every act passes

**Box:** gx10-2. **Brief:** `docs/tasks/164-facing-false-has-no-caller.md`
(planning session, 2026-10-13 19:1xZ, from results 152 §1.2 and §8).
**Worked:** 2026-10-13, 19:5xZ to 20:3xZ. **Raw:** `bench/164/`.

The robot took its head off Ryan's face during replies and the fix that was
supposed to stop it had no caller. §1 is the wiring and the one design choice in
it, §2 the three reverse-applies, §3 the walk that replaces two named files, §4
what the brief asked to be recorded and not changed, §5 three things found
alongside, §6 what is gx10-1's and what is still owed.

Nothing here touched the live brain store, no unit was installed, no engine was
stopped, nothing was deployed, and no restart was taken: on gx10-2 no live unit
imports `brain/` (task 111 OBJECT_CAP), so editing it in the live tree publishes
nothing. The publishing restart is gx10-1's.

---

## 1. The wiring: one keyword, at the one place every act passes through

`perform.perform` is the single funnel. Rungs 0 to 3 reach `bid.initiate` from
it directly (`perform.py:98`); rungs 4 and 5 reach it through `_words`
(`:85`) -> `l4.words` (`:161`) -> `bid.initiate` (`l4.py:558`). Those two were
exactly the production `.initiate(` callers that passed nothing, so one keyword
at `perform` reaches both and there is no third site to keep in step:

```
MomentTask.tick        computes in_conversation (moment.py:1790)   [unchanged]
  -> self._in_conversation                                         [164: stashed]
MomentTask._perform    passes it to perform                        [164]
  perform              -> bid.initiate(in_conversation=...)        [164]  rungs 0-3
  perform -> _words    -> l4.words(in_conversation=...)            [164]
                          -> bid.initiate(in_conversation=...)     [164]  rungs 4-5
```

It is threaded and **never re-derived**. `l4` has no scene row, and a second
reader of `conversation.state` would be the two-spellings fault; `moment.py`'s
own comment at `:1782-1789` already argues this for the first consumer ("never
re-derived from `speaking` and `runs_in_flight` here -- that would make this a
second speller of the writer's verdict, which is the fault both boxes paid for
on 2026-10-09").

**The default stays `False`.** 156(b)'s argument at `bid.py:299-302` is right —
"a missing reading must not quietly suppress an animation Ryan has asked to
keep" — and the fault was never the polarity. What 164 adds is a caller.

### 1.1 The one design choice: a stash, not a key on the decision

`_perform` runs **after** `tick` returns (`_run` awaits each decision in turn),
so the local at `:1790` is out of scope by then. Two ways to carry it, and the
choice is the owner's:

* **On the decision dict**, which would carry the state the gate DECIDED under.
  Rejected for two reasons. The act happens at `_perform`, so the honest
  question is whether a conversation is in progress **at the act**, not what was
  true when the gate chose; and a new key on a gate decision is a key on a
  declared row surface — `rows_act` already read one that has never existed on a
  gate decision and put `""` on 2,274 rows (results 158 §, the openness fix).
* **Stashed on the task**, which is what landed: one assignment beside the
  reading, and `_perform` reads it. The precedent is six hundred lines down —
  `self._best_who, self._best_f = who, best` at `moment.py:1213`, stashed with
  its own comment for the same kind of reason ("a reading taken only on the
  ticks that succeeded cannot show the ticks that did not").

The staleness this admits is bounded by one `await`: the scene row is only
re-read on the next tick, so the stashed value **is** the freshest reading that
exists. `False` until the first tick, which is the permissive default again — a
process that has never read the scene animates in full.

---

## 2. The three reverse-applies, each alone

`bench/152/reverse_apply.py` (one harness, two tasks — an instrument duplicated
per task is how `box_census.sh` came to carry a blind matcher in two places),
output in `bench/164/reverse-apply.log`. Six arms ran, all six restored.

| arm | reverse-applied | red |
|---|---|---|
| `moment_stash` | `self._in_conversation = in_conversation` -> `= False` | `the tick stashed False from a scene whose state is 'to_robot'` |
| `perform_site` | the `in_conversation=in_conversation` on `perform.py`'s `initiate` call | the walk names the site: `('perform.py', 114, ['beeps', 'rung', 'speaking', 'valence', 'who', 'why'])`, and the rung 0-3 arm reds |
| `l4_site` | the same on `l4.py`'s | the walk names `('l4.py', 564, ['rung', 'valence', 'who', 'why'])`, and the INSTEAD arm reds |

Each arm's anchor count is asserted 1 before the edit, which earned its place
here: **`in_conversation=in_conversation` appears three times in `perform.py`**
(the `_words` call, the `initiate` call and the `l4.words` call), so a one-line
anchor would have patched whichever came first — task 134's four-identical-
anchors fault, with three.

### 2.1 The harness's own post-condition was wrong, and 164's arms found it

152's version asserted `git diff --quiet` on the path after restoring. 152's
three files were **committed**, so "clean against HEAD" and "restored" were the
same thing. 164's three were uncommitted work, so `git diff` is non-empty before
the arm and after it, and all three arms reported **"THE FILE DID NOT COME BACK
CLEAN"** on a tree that was perfectly restored — a post-condition that named the
state it expected the world to be in rather than the state it was comparing to.

Now it checks two things: the bytes equal the snapshot, and `git diff` on that
path is byte-identical to what it was **before the arm**. It prints which it
saw (`dirty, 4693 diff bytes`), so a reader can tell a clean baseline from a
dirty one instead of inferring it.

---

## 3. The walk replaces two named files

`test_EVERY_PRODUCTION_INITIATE_CALLER_PASSES_IN_CONVERSATION` walks every
`*.py` under `brain/src`, `mind/src`, `perception/src` and `body/src` by AST and
asserts each `.initiate(` call passes the keyword. Two named files would pass the
day a third caller arrives without the reading — **which is exactly how this
fault got here**: 156(b) added the parameter and the two callers that existed
were never visited.

* **AST and not grep**, for the reason gx10-1 made concrete at 19:4xZ while
  this was being built: `grep -n agenda_id brain/src/brain/social/l4.py`
  returns two hits (`:496`, `:522`) which are the SUBMIT path forwarding a
  parameter, not the row's payload — so a grep-level answer to "does this module
  know the name" is **yes** and is wrong about the thing being asked. The
  question here is what a CALL passes.
* **The walk asserts its own denominator** (`>= 2` callers) because a walk that
  found nothing would pass silently. It is one `rglob` away from the
  empty-instrument shape.
* A companion test pins the caller SET to exactly `l4.py` and `perform.py`, so a
  third caller is named rather than quietly accepted by the first test.

**And 152's pin was inverted rather than deleted.**
`test_STAGE_2_THE_TWO_SITES_THAT_CAN_ANIMATE_NEVER_PASS_IN_CONVERSATION`
asserted the ABSENCE so it would red the day somebody wired it. It did red, as
designed, and is now
`..._NOW_PASS_IN_CONVERSATION` with the same control (`moment.py`'s `answer`
call, which passed it before 164, so a matcher that found nothing cannot pass).

### 3.1 Two test doubles had to mirror the real signature first

`tests/rules/test_social_perform.py:69` and `tests/rules/test_social_l4.py:357`
each carry an `_Answerer` double whose `initiate` did not take
`in_conversation`. Adding the keyword at the call sites would have raised
`TypeError` **inside the caller's own `except Exception`**, and the arms would
have read `act_failed` rather than crashing — task 136 D2's scheduler double,
where nine registrations went into an except and the count came out wrong. Both
doubles now mirror the real signature and **record** the value, so the threading
is assertable in those suites too; `test_social_initiate.py:55`'s double already
mirrored it (it was written for 156(b)). The one exact-equality assertion on the
recorded call (`test_social_l4.py:438`) now carries
`"in_conversation": False` — that arm passes none, so it reads the permissive
default, which is the documented behaviour and not an oversight.

---

## 4. The glance-only answer path: recorded, not changed

Brief step 3, and nothing here widens it. `Answerer.answer` is reached from
`moment.py:2298` with no `episode_s`, and `rung_for` needs
`episode_s >= EPISODE_RUNG1_S` for an emotion-bearing rung
(`bid.py:113-115`: "An episode length of None is NOT zero — it is 'the opening
row did not say' — so it declines rather than guessing short"). So:

* at a policy that is not `follow`, an attentive opening answers at
  `RUNG_GLANCE`, whose `compose` is `[glance]` — no animation;
* **in a conversation it answers with nothing at all**, because the same tick's
  `_hold_head` has already set `Follow(id:Ryan)` and `rung_for`'s `None` arm
  returns None at `follow` (a glance at someone the head already follows is a
  no-op the person cannot see). Measured through the real tick:
  `answered 0, acts 0, declined 1`, and no `social.act` row written.

Pinned by `test_STAGE_2_THE_ANSWER_PATH_CANNOT_REACH_AN_EMOTION_SO_THE_FLAG_IS_MOOT`
in `tests/rules/test_rearm_sequence.py`, with an idle control showing the same
opening IS answered (rung 0, `parts ['glance']`) so the decline is a fact about
the policy and not a broken fixture. **Proposing nothing**: whether an answer
should ever animate is a design question for 3.1's answer openings, and the
measurement is now in the record for whoever takes it.

---

## 5. Three things found alongside

1. **`glance_aside_period_s` has no production caller** (brief step 5). Design
   3.1's "follow, with a look aside every 6-12 s" has no implementation: the
   function is exported in `moment.__all__`, called by two lines of
   `tests/rules/test_social_moment.py`, and by nothing under `brain/`, `mind/`,
   `perception/`, `body/` or `tools/`. The pin lives in
   `tests/rules/test_rearm_sequence.py::test_STAGE_3_THE_PERIODIC_ASIDE_HAS_NO_PRODUCTION_CONSUMER`,
   written for 152, asserting the production caller set is EMPTY with its
   population named by directory, its denominator printed, and a control that the
   two test callers ARE found. **Not duplicated here**: a pin spelled twice is
   the two-spellings fault, and this file names the one that exists.
2. **Two production files carry `\w` in a non-raw string** and emit a
   `SyntaxWarning` on every `ast.parse`:
   `brain/src/brain/console/perception_views.py:1680` and
   `brain/src/brain/context/blocks.py:736`. Harmless at runtime (CPython keeps
   the literal) and **invisible to `make lint`**, because ruff's W605 is not
   among the enabled rules — a rule nobody enabled is a rule nobody is keeping.
   Suppressed inside 164's walk rather than fixed, because two unrelated files
   are not this task's scope and a walk that adds two warnings to every receipt
   from now on is noise the walk introduced. Enabling W605 is a lint-config
   decision for both boxes and is named here, not taken.
3. The rig fidelity gap from results 152 is fixed in the same commit — see §6.

---

## 6. What is gx10-1's, and what is owed

* **The publishing restart and the after-read are gx10-1's** (brief step 4),
  **and the after-read has no before-figure of its own shape — which is a
  correction of this file.** The brief asks for the peak `head.yaw` during
  replies against "the 48.70 deg before", and gx10-1's citation check (20:5xZ)
  establishes that 48.70 deg is **not a measurement**: `emotion_specs.py:257` is
  `OscillatingPull(CH_HEAD_YAW, amplitude=0.85, freq_hz=0.2, weight=0.8)`, so
  0.85 rad IS 48.70 deg and 1/0.2 Hz IS the 5 s window, and `:251`'s
  `StaticPull(CH_HEAD_PITCH, -0.22, 0.4)` is the 12.61 deg of pitch. With one
  voice at `MAX_INTENSITY` and `my_factor=1.0` the bus target cannot be anything
  else, so what
  `tests/rules/test_rearm_sequence.py::test_STAGE_2_THE_SAME_ACT_WITH_NOBODY_PASSING_THE_FLAG_AIMS_THE_HEAD`
  measures is that the chain is CONNECTED and that the discrimination works
  (weight 0.0 with the flag, full authority without), not what the head did.
  **CORRECTED AGAIN 2026-10-13 21:1xZ, TWICE, AND THE SECOND IS THE ONE THAT
  CHANGES THE WORK.** First the citation: the measurement with its method is at
  `body/src/body/__init__.py:32-38`, not `:33-36` and not the `:30-36` I gave
  the planning session — `:32` is "Measured after the revert, at the real
  integrator at 47 Hz, head seeded ON", `:33` "the face, worst |head - face|
  over 6 s, 11 specs x 3 bearings: worst", `:34` the 55.04 with the five other
  specs, through `:38`; `:30` is the tail of the 0.8.9 paragraph and `:36` cuts
  mid-sentence. **`:22` is the mention NOT to cite**, because it carries the
  number with every method term stripped ("taking the head 55.04 deg off a
  tracked face"), which is how the figure travels wrongly. I gave the range
  from memory of an earlier read, in the same hour I named that fault to two
  sessions; gx10-1 caught it by reading the lines.

  Second, and withdrawing what the paragraph above proposed: **a live
  `|head - face|` CANNOT be compared to 55.04 at all** (gx10-1's point, and it
  is right). 55.04 is a WORST OVER A CONSTRUCTED POPULATION — 33 spec-bearing
  pairs, head SEEDED ON the face, 6 s from a known start, offline at 47 Hz —
  and a live peak during replies is a SINGLE SAMPLE FROM AN UNCONTROLLED one:
  the head starts where the last tick left it, the bearing is wherever his face
  is, one reply is one spec at one bearing. Same unit, same name, different
  quantity, and both are real measurements, which is what makes this the
  subtlest turn of the fault rather than a new one. And **6 s is a METHOD TERM,
  not a duration to copy**: the sweep uses it to contain one full 5 s period
  FROM A KNOWN START, where a live 6 s window at an arbitrary phase contains a
  period from an unknown phase — enough to catch the excursion, not enough to
  make its worst comparable.

  So the after-read splits into three things, which is how brief 164 step 4 now
  reads and how gx10-1's step line will carry it:

  1. **The discrimination is what the robot can answer**, and it is decisive:
     weight 0.0 on both facing channels while a reply is active, restored when
     it is not, read off the live bus with the emotion known to have fired
     inside the window. A yes/no about the fix.
  2. **A live magnitude is telemetry BESIDE it**, with its own population named
     — how many replies, which spec each, the bearing at each instant, the
     bound — and it appears in no column with 55.04.
  3. **The magnitude comparison is an OFFLINE arm and it is gx10-2's**, inside
     this task: re-run `:32-38`'s own sweep after the fix by its own method
     (47 Hz integrator, head seeded on the face, worst over 6 s, 11 specs x 3
     bearings) with a reply ACTIVE, row for row against the table there, with
     the no-reply sweep reproducing the table as the control. **It rides as its
     own commit after this one**, because this task's receipt had already
     closed when it was ruled; the harness exists
     (`tests/body/motion/test_emotion_full_range.py`'s `_track`, gx10-1's
     156(a), whose before-table control is already green), so the arm is a
     `facing` parameter threaded into its `state.bump` and one sweep.

  gx10-2 does not need the box for any of the three.
* **TWO RESULTS FILES WILL CARRY THE NUMBER 164.** This one is the name brief
  164 gives (`docs/results/164-facing-false-has-no-caller.md`); gx10-1 has
  written `docs/results/165-the-in-room-reads.md` for the four in-room reads it
  took instead of its receipt window (**renumbered to 165 by the planning
  session's ruling at `896804ea`, a `git mv` so the history follows**; this
  file's first version pointed at `164-the-in-room-reads.md`, which would have
  landed as a dead citation — the rename half of the stale-citation fault,
  caught by gx10-1 before the push). CLAUDE.md's
  rule from task 148 applies — both are kept, each points at the other, and the
  brief's name is canonical for the work the brief names — and it is worth
  saying that gx10-1's grep for a yaw figure "in results 164" ran against its
  own file and was right about that file: the figure is at §6 of this one.
* **The answer path's design question** (§4) is unowned and recorded.
* **W605** (§5.2) is a lint-config decision for both boxes.
* **Nothing waits on Ryan.** Both wirings change head behaviour and his next
  window confirms the change; his standing word is that downtime and his own
  interactions are never to be waited on.

---

## 7. The offline sweep: 55.04 deg becomes 3.04, and every spec lands on the same row

The magnitude arm the planning session ruled at 21:0xZ, run after this task's
own receipt had closed, so it is **its own commit** as the ruling allowed.
Raw table: `bench/164/facing-sweep.txt`.

By `body/src/body/__init__.py:32-38`'s own method and not a new one — the real
integrator at **47 Hz**, head **seeded ON the face**, worst `|head - face|` over
**6 s** (282 ticks), **11 specs x 3 bearings = 33 rows**, bearings
`(0,0) / (40,10) / (60,15)` — with the only difference between the two runs
being the flag:

| spec at 60/15 | ON yaw | ON pitch | OFF yaw | OFF pitch |
|---|---|---|---|---|
| affectionate | 3.04 | 14.87 | **3.04** | **0.76** |
| angry | 30.14 | 5.23 | **3.04** | **0.76** |
| confused | 3.04 | 0.76 | **3.04** | **0.76** |
| curious | **55.04** | 9.78 | **3.04** | **0.76** |
| excited | 3.04 | 9.61 | **3.04** | **0.76** |
| focused | 3.04 | 30.95 | **3.04** | **0.76** |
| happy | 3.04 | 31.60 | **3.04** | **0.76** |
| sad | 3.04 | 1.45 | **3.04** | **0.76** |
| sleepy | 3.04 | 4.09 | **3.04** | **0.76** |
| surprised | 3.04 | 18.01 | **3.04** | **0.76** |
| thinking | 24.57 | 2.08 | **3.04** | **0.76** |

**Worst over the enumeration: 55.04 deg -> 3.04 deg, a factor of 18.1.**

**AND THE RESULT IS SHARPER THAN "NEAR ZERO", WHICH IS WHAT THE BRIEF ASKED
FOR.** Every one of the eleven specs lands on the `confused` row **to four
digits**. `confused` carries no motion rules at all, so its 3.04 / 0.76 IS the
floor with every emotion variable removed — `EMOTION_SUPPRESSION` 0.5 halving
the tracker to 0.75 against the channel's own `rest_weight` 0.1, which at a
60 deg bearing leaves exactly that. Under `facing: false` the emotion
contributes nothing to the two facing channels, so what remains cannot depend
on which spec fired, and measured, it does not.

That is a stronger claim than a small number would have been: **near zero is
also what a REDUCED pull looks like**, and a reduced pull is precisely what
0.8.9's 3.00 deg bound was and what flattened the eleven animations Ryan asked
to have back. "Every spec lands on the no-rules row" says the channel is given
up rather than rationed, by showing the spec no longer makes any difference to
it. The pin asserts it that way (`rel=1e-3` against the `confused` row) and not
against a threshold.

**The control is in the same call shape as the arm**, which is the half that
makes the pair a measurement: `test_the_no_reply_sweep_still_reproduces_the_before_table`
runs `_sweep(facing=True)` and reproduces the header's table row for row
(curious 55.04, happy pitch 31.60, focused pitch 30.95, angry 30.14, thinking
24.57), so the two runs differ only in the flag. Without it, a `_sweep` that
quietly passed `facing=False` both times would show a collapse and a
reproduction that were the same reading twice.

**Red on the pre-fix body**, as a fourth reverse-apply arm (`body_skip` in
`bench/152/reverse_apply.py`): `voices.py:134-136`'s
`FACING_CHANNELS if name in self.state.no_facing else ()` reduced to `()` —
the body taking the flag and withholding nothing — reds both this arm and
gx10-1's own `test_facing_off_contributes_zero_facing_pull`, with the defect's
own words: *"affectionate at 60/15 held 14.8687 deg of pitch against
`confused`'s 0.7595"*. Restored, bytes matching the snapshot, `git diff` clean.

**THE HARNESS IS GX10-1'S AND STAYS ONE COPY.** `_track` and the before-table
live in `tests/body/motion/test_emotion_full_range.py` (156(a)); 164 added one
additive keyword (`facing`, default True, so every pre-existing call measures
what it measured) threaded into `state.bump`. A second sweep in my own file
would have been the two-spellings fault with the table as its subject.

**What this arm is NOT.** It is not a reading of the robot, and it does not
make 55.04 comparable to a live peak — that is §6's correction and it stands.
It is the offline sweep re-run by its own method with one variable changed,
which is the only comparison the 55.04 figure can take part in.

