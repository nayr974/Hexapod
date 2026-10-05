# Results 139: the initiate path, D2/D3/E3's missing consumer

**Box:** gx10-2 builds; gx10-1 lands. **Brief:**
`docs/tasks/139-initiate-path.md`. **Written:** 2026-10-03, this box's `date -u`.
**Raw:** `bench/139/`.

**NOTHING SPEAKS AND, UNTIL THIS TASK, NOTHING INITIATED EITHER.** `BRAIN_SOCIAL_MOMENT`
and `BRAIN_SOCIAL_SPEECH` are off in code and absent from gx10-1's `brain.env`.

## 1. Why this task existed: the knobs were declared and nothing was built

Found on 2026-10-03 while reading for E3.1's site: **`app.py` declared `social_moment`
and `social_answer`, read both from the env, and constructed nothing.** No `Moment`, no
`Answerer`, no social `Gate`, no `MomentTask` anywhere in `brain/src` — the only
`MomentTask(` in the repo was in a test file. So C1's openness and focus, C2's
answering, D2's gate, D3's acts, E1's agenda and E3's words were unreachable on every
box however the knobs were set, and **arming `BRAIN_SOCIAL_MOMENT=1` would have changed
nothing at all.**

I had told the planning session the opposite an hour earlier — that the answer path was
"wired and live behind the knob" — **inferred from the knob's existence rather than from
a constructor**, which is the fault this repo keeps catching in readers. The retraction
is the first thing in this file because two briefs had been written on it.

## 2. What is built

### 2a. The wiring (`app.py`)

`Moment`, the social `Gate` and `MomentTask` behind `BRAIN_SOCIAL_MOMENT`; `Answerer`
behind `BRAIN_SOCIAL_ANSWER`. Built in `start()` with the store — so the moment reloads
the openness, focus and cooldowns the previous process left — and attached in
`_lifespan` with `bind_loop`, `register` and `create_task`: the scene's own pattern, for
the scene's own reason, because the hook hands its notifications to that loop and
registering in `start()` would arm a queue nothing drains.

**ONE GATE PER PROCESS.** The gate is constructed by the app and PASSED to the task, not
built by it: `Gate._drawn` and the epsilon budget are per-instance state, so a second
gate would hand out a second draw per episode and a second exploration per person-day.
A test asserts the task holds the app's own gate object.

**The answerer behind its own knob**, inside the moment's block: answering without a
moment is a knob with nothing behind it (`from_env` already refuses that pair), while a
moment without answering is a real configuration — it holds openness and focus, and it
initiates.

**The build and attach halves are asserted on the SOURCE, and that is the weaker check,
named as such** — 131's own ruling for this file: `Brain.start()` opens the store,
builds the gateway and spends `/tokenize` POSTs on the live engine, so no test in this
tree drives it. What the source tests hold is the one property neither file shows alone,
and they are the tests that **would have failed** for the months the robot could not
initiate: a test that built the task itself would have passed throughout.

### 2b. The initiate path (`MomentTask._initiate`)

Run from the existing `tick` after the answer path. Seven fixed points, each with its
reason in the code:

* **The three sources, each by the signature it has**, none re-implemented: the agenda
  through its own `to_candidate`, curiosity through `candidates(store, now, scene)`, and
  rhythm through a new `candidates_from_row` over the **ripened** deviations
  `rhythm.tick` already writes — not by comparing again, which would be a second
  comparator and would bypass rhythm's own confidence gate (ruled 2026-10-03). One
  source raising costs its own candidates and not the tick.
* **The gate is asked only at an OPENING, or for an obligation.** Never on a bare tick:
  the bid rate has to be the posterior's and not the tick's (HRI 2).
* **The episode id is the opening's LEDGER ROW ID**, which is sound because the scene
  arms an attentive opening once per episode — *"the stamp moves forward so the next tick
  does not re-fire the same look"* (`scene.py:730-733`). So one opening row is one
  episode and `Gate._drawn`'s `(who, rung, episode)` key does its job.
* **The held queue is flushed FIRST, oldest first, every gate re-checked**, through a new
  `candidates.from_row`: without it the flush would re-implement the gate's reads against
  a dict or skip the re-check, and the re-check is the half of D1's rule that matters.
* **Held only when AVAILABILITY was the whole of the refusal** — a `cost` refusal with
  the availability penalty above 1. A `cost` refusal at penalty 1 is the candidate simply
  not being worth its rung, which no later opening changes; holding it would fill a
  five-deep queue with wants that can never pass. The audit found this untested and it
  now has its own test.
* **Answering comes first** (design 4): if an opening was answered this tick, no
  initiation is tried for that person — an initiation on top of the answer would be the
  robot talking over the exchange it just joined. The openings come from the answer
  path's OWN read, because that read advances the cursor and a second reader after it
  would find nothing and silently never initiate.
* **`tick` is synchronous and returns its decisions; `run()` awaits `perform` for each**
  (ruled 2026-10-03). The returned dict is a COPY of the moment row plus `decisions`:
  `_load` refuses a row whose key set is not exactly `MOMENT_KEYS`, so a polluted row
  would make the next boot's reload fail silently. A test asserts both halves.

**Every source counted by origin in `describe()`**, which is where "the robot is not
initiating" becomes answerable: `drained` empty means no faculty offered anything,
`decided` with `dropped` full means the gate is refusing, `held` means it is waiting.
Three silences that look identical from outside.

### 2c. The production caller of each entry point, read from the tree

The brief asks for this by name rather than from the brief, so:

| entry point | its production caller |
| --- | --- |
| `Gate.decide` | `social/moment.py:882`, `MomentTask._decide` — **one** |
| `social/perform.perform` | `social/moment.py:992`, `MomentTask._perform` — **one** |
| `l4.words` | `social/perform.py:120`, `perform._words` — **one** |
| `bid.Answerer.initiate` | `social/perform.py:87` (rungs 0-3) and `social/l4.py:473` (the `INSTEAD` reroute) — **two, both deliberate** |

`test_social_perform.py` asserts the first two are exactly one each, so a second decider
or a second performer fails a test rather than being discovered.

## 3. THE FINDING THE JUNCTION EXPOSED: no rung 0-3 candidate can clear its cost

**This was invisible until the junction existed**, because every earlier task tested its
own piece with values it chose. At a present lone person (gain 0.25, `act_p = 1.25 x
value`):

| source | value | rung | floor | act_p | |
| --- | --- | --- | --- | --- | --- |
| curiosity | <= 1.0 (`effective_salience`) | 2 | 3.0 | <= 1.25 | **never** |
| rhythm | 1.0 (flat) | 3 | 5.0 | 1.25 | **never** |
| agenda reverie / loom / becoming | 4 / 5 / 6 | 4 | 8.0 | 5.00 / 6.25 / 7.50 | **never** |
| agenda spool / ritual / intention | 7 / 9 / 12 | 4 | 8.0 | 8.75 / 11.25 / 15.00 | acts |
| obligation | 30 | 4 | 8.0 | 37.50 | acts |

**The cause is a value-scale mismatch, the same family as the 8/14 cost error.** Design
section 7 says *"`value` in cost units: ... curiosity 0-8 ..."*; `curiosity.candidates`
passes `effective_salience`, which starts at `ARM_SALIENCE = 0.5` and decays — **eight
times too small**. Results 136 recorded it as "valued at `effective_salience`" without
noticing the units. Rhythm's flat 1.0 is unanchored: section 7 gives rhythm no scale.

**Brief 139's point 6 was false** and is corrected: it said that with the speech knob off
"the initiate path's live effect is rungs 0-3, glances and antenna emotions, exactly
D3's". At these values there is no rung 0-3 effect at all, and the live effect with the
speech knob off is a ROW saying the robot chose to speak and could not. **Task 139.1
fixes the scales** (curiosity x 8 with the multiplier a named constant beside section 7's
line; rhythm given a scale derived from the ripened deviation's strength); the costs
stand, being Ryan's ruling.

### 3a. The simulated hour, re-run through `MomentTask.tick`

`bench/139/simulate_hour_tick.py`, 20 hours per arm, 40 in total, against **136's
pre-registered bands, not re-fitted** — the brief's rule: a band that moves is a finding
about the junction. 136's own harness is kept as the control and is not edited.

| 136's band | through the junction |
| --- | --- |
| 1: rung 0-2 acts per present hour inside [10, 99] | **0.0 — FAILS** |
| 2: counts non-increasing with rung | **rungs 0, 1, 2, 3 and 5 are ZERO; rung 4 is 240** |
| 3: fewer initiations (rungs 2-3) focused than idle | **0 against 0 — the question does not arise** |

The arithmetic underneath, which is what makes the result readable rather than alarming:
**12,000 candidates drained** (agenda 9,600, curiosity 2,400, rhythm 2,400), **1,440 gate
decisions** (240 openings x 6 candidates), **240 acts** — exactly one per opening — and
**1,200 refusals: 720 `drawn_this_episode` and 480 `cost`.**

Per opening: the agenda's highest-value item acts (intention, 12), the other three agenda
items are refused `drawn_this_episode` because **they all ask for rung 4 and the one-draw
rule is per (person, rung, episode)**, and curiosity and rhythm are refused on `cost`.
So the agenda is effectively "one item per opening, the most valuable one", which is
sensible; and the two faculties that could act at a wordless rung never do.

136's bench drew its rung uniformly and its value uniformly from 0 to 8 — the design's
scale — which is exactly why it measured a healthy pyramid and this one measures a
spike at rung 4. **The two benches disagree because one of them used the design's
numbers and the other used the code's.**

## 4. The audit

`bench/139/mutate_139.py`: **13 mutants, 0 holes**, anchors asserted 1 and the baseline
green before each. **Two mutants are named EQUIVALENT and left out** rather than closed
with a test that could not see them: the `if not openings and not obligations` early
return (the loop below it iterates an empty `occasions` in the same case, so removing it
changes nothing observable) and mutating the moment row in place instead of copying
(`write_state` has already serialised it, so the mutation cannot reach the stored row).

**The audit found four real gaps on its first run, and they were test gaps rather than
code faults**: a cost refusal at penalty 1 being held, rhythm's prose reaching a
candidate, the knob-off construction, and the hook's registration site. Three of the
seven first-run holes were my own mispairings — a mutant aimed at a test that could not
see it — which is worth recording because a mispaired mutant reads exactly like a hole.

## 5. Untested rules, named as untested

* **Nothing has run with `BRAIN_SOCIAL_MOMENT` on.** The wiring is asserted on the
  source, which cannot see a start-up, so the first real evidence is gx10-1's first
  knob-on boot. **The results of that boot should name the constructing line and the
  first `social.moment` row**, which is what the brief asks and what this file cannot
  provide.
* **`run()`'s performing loop is driven only through `_perform`**, not through the queue:
  a test that drove `run()` would have to cancel it, and the seam `run()` uses is
  `_perform`, which is driven.
* **No act has reached the body.** The performer is tested with a stand-in answerer; what
  reaches `broadcast_robot` is D3's own tested path and is not re-driven here.
* **The initiate path has never produced a rung 0-3 act**, for the reason in section 3 —
  which is 139.1's to fix, not a gap in this task's tests.

## 6. The union receipt went red on another box's record, which only this box could see

139's own receipt was green (`gates139`, tree `3147d9ce`, four exits 0, 7,550 passed) and
was voided by 8 code paths landing from gx10-1 — the `check_live.py` records ruling
(`d3b1c79b`, `cee41cad`). The union receipt then went **RED**: two of gx10-1's new
`tests/deploy/test_d9d10_records.py` failed, and **nothing of 139's was involved.**

**The new read-only `check_live.py` compares its rebuilt records against the ones
committed under `bench/model-performance-d9d10/<hostname>/` — the box it runs on.** On
gx10-2 those were the old ones: **36 cases where the new harness produces 43**, with no
`/box`, no `/recipe` and no `/gmu_baselines_replayed`, 39 differing keys in all. On
gx10-1 that directory is current, so **gx10-1's receipt was green and could not have
been anything else.**

**This is the cross-box blindness family, third instance in this phase**, and the sharpest
yet because it is a GATE rather than a skip: the replay recordings make `test` skip on
this box, the shadow-lint population differed by two untracked files on that one, and
here the same command passes on one box and fails on the other because each compares
against its own committed evidence. A green receipt is a statement about the box that
took it. Planning is passing this to gx10-1 as the tooling's owner.

**The resolution, ruled before it was taken:** `check_live.py --regenerate` on this box,
the tooling's own documented write path, run id `gx10-2-20261003T103811Z-pid309102`,
committed as its own commit naming the superseded record (`3a9ad747`, still readable
there). All 178 of `tests/deploy/` then pass. It is deliberately NOT the same act as the
side effect refused earlier the same day, when the identical files were rewritten merely
by reading a figure out of the harness — the difference is a ruling, a flag, and a commit
that says what it superseded.

One thing checked and found NOT to be a fault, recorded so nobody re-raises it:
`OUT = .../gx10-2` at `check_live.py:65` looks like a hard-coded cross-box write, and the
comment two lines above says it is gx10-2's INPUT record — the MTP0 baseline argv the
harness replays. `REPORT_DIR` at `:74` is the hostname-derived one. The design is sound.

### 6a. The receipt 139 stands on

`gates139c`, 10:38:52Z to 11:25:00Z, still tree, tree
`7065269c678895bb53d6129902ca0d04ccd7927b`, **all four exits 0**: lint 0; test 0 with
**7607 passed**, 24 skipped, 2 deselected, 1 xfailed; test-orders 0 across three seeds
each 7607; test-clock 0 with the 5 known artefacts at +30/+180/+400. 0 dirty lines either
side, cgroup outside the terminal scope, zero pytest at the start. Raw:
`bench/139/gates139c-receipt.txt`.

**Three chains for this task**, which is worth recording as a cost rather than a
complaint: `gates139` green and voided by 8 code paths arriving mid-run; `gates139b` RED
on the per-box record above; `gates139c` green and pushed. About 2 h 20 m of box time.
The replay gate reads 3 skipped, 0 passed on this box as it has all phase, and 139 touches
no perception code.

Pushed 11:25Z, each verified by `merge-base --is-ancestor` after the push: **`8f99b67f`**
(the wiring and the path), **`835ba217`** (gx10-2's regenerated records), **`d1d5577c`**
(this file's § 6).

## 7. Task 139.1: the two scales, and the table that is now a test

Ruled by the planning session after 139's finding (section 3): curiosity x 8, rhythm a
flat `RHYTHM_VALUE = 6.0`, both numbers and their reasons beside design section 7's line
and in the code, the arithmetic table as a test, **costs untouched**.

### 7a. What changed

| file | change |
|---|---|
| `mind/curiosity.py` | `VALUE_PER_SALIENCE = 8.0`; `candidates` multiplies by it, the `PRESSURE_FLOOR_VALUE` test staying on the raw SALIENCE so the pressure ledger's own floor does not move by eight |
| `mind/rhythm.py` | `RHYTHM_VALUE = 6.0`, flat, with the three facts it was chosen against and the conditional per-kind strength named |
| `docs/architecture/social-autonomy-design.md` § 7 | "rhythm 6.0 flat" in the starting values, then both conversions with their reasons, and the per-kind magnitude named as what to build IF the arming shows rhythm never or always acting |
| `tests/rules/test_social_value_scales.py` | the table, 5 tests |

### 7b. The table, printed by the test (`-s`), at penalty 1.0 and no dampers

```
source               rung         value  act_p @0 act_p @.25   floor  acts?
curiosity               2   0.40-8.00        8.00      10.00    3.00    yes   armed at 4.00
rhythm                  3   6.00-6.00        6.00       7.50    5.00    yes
agenda:becoming         4   6.00-6.00        6.00       7.50    8.00  NEVER
agenda:intention        4  12.00-12.00      12.00      15.00    8.00    yes
agenda:loom             4   5.00-5.00        5.00       6.25    8.00  NEVER
agenda:reverie          4   4.00-4.00        4.00       5.00    8.00  NEVER
agenda:ritual           4   9.00-9.00        9.00      11.25    8.00    yes
agenda:spool            4   7.00-7.00        7.00       8.75    8.00    yes
agenda:obligation       4  30.00-30.00      30.00      37.50    8.00    yes
```

Curiosity and rhythm now act, which is what 139.1 was for: an armed question (salience
0.5, value 4.0) reaches `act_p` 5.00 against rung 2's 3.00 and one decayed below salience
0.3 does not, and a ripened deviation reaches 6.00 against rung 3's 5.00 while staying
under rung 4's 8.00 at a lone present person's gain, so rhythm alone can never buy speech.

### 7c. A NEW FINDING, from the table the ruling asked for: three agenda origins can never act

**`agenda:becoming` (6.0), `agenda:loom` (5.0) and `agenda:reverie` (4.0) ask for
`RUNG_RAISE` 4, which costs 8.0, and cannot clear it at any gain the gate applies** (best
7.50, 6.25, 5.00 at a lone present person's 0.25). Three of six origins are refused on
`cost` every time, for ever — the same shape as curiosity's bug, one layer up, found by
the same instrument within minutes of its existing. `agenda:spool` (7.0) clears only WITH
a lone present person (8.75) and never at gain 0, which is a threshold nobody chose.

It is **pinned, not fixed**: `VALUE_ALONE_UNREACHABLE` in the test asserts the set EQUAL,
so a fourth unreachable source goes red and so does a fix. The ruling said costs are
untouched and said nothing about these values, and there are three different fixes, each
somebody else's call:

1. raise the three origins' values (design section 7 prices an agenda item 4-12 and rung 4
   costs 8, so the lower half of the stated band is unspendable as priced — the band and
   the cost disagree);
2. give a cheap item a lower `lowest_rung`, which means a non-speech way to raise an agenda
   item, and there is none designed;
3. wire D1's pressure, below.

**And the reason it is "never" rather than "slow": the gate passes `pressure=0.0`.**
`moment.py:1234` is the only production call of `drive_net` and passes the literal, so D1's
pressure (route's 300 s half-life, the 0.05 floor, the 20.0 cap, `candidates.add_pressure`)
reaches no decision on any box. Value alone meets cost on every tick. That is the third
complete-but-unreachable piece this phase has turned up, after the words job and the whole
social stack, and it is exactly the mechanism that would let a quiet faculty eventually
clear its floor. `test_the_gate_passes_NO_pressure_so_value_alone_has_to_clear_the_floor`
pins the literal so the table is re-derived the day it becomes a quantity.

### 7d. 139.2 PRE-REGISTERED, before the code and before the bench exist

Ruled 2026-10-03: the gate's `pressure=0.0` literal (`moment.py:1234`) is replaced by the
candidates' own pressure, accrued per unit TIME through route's existing `add_pressure` /
`decay_pressure` (300 s half-life, 0.05 floor, 20.0 cap); values and costs do not move; the
loader tolerates a pre-139.2 row. **Everything below is written before the implementation
and before any bench, so the numbers cannot be chosen to match what a run produced.**

**THE ONE FREE CHOICE IS THE RATE, and it is `PRESSURE_RATE_PER_S = 0.02`** (1.2 cost units
a minute of being refused on cost). With route's 300 s half-life the time constant is
`tau = 300 / ln 2 = 432.8 s` and the steady state is `rate x tau = 8.66`, so:

- **a want that keeps being refused for about five minutes gets expressed even at the
  bottom of design section 7's agenda band** (`p(300 s) = 4.33`, which is exactly reverie's
  shortfall of 4.0 at gain 0). That is the sentence the number was chosen for.
- **the 20.0 cap never binds**, so pressure is a clock and not a ratchet, and every origin
  clears rather than three of six waiting on a cap they reach at different times.
- **8.66 sits below the three largest dampers** (told_silent 26, rest 22 x depth, recency
  40), so accumulated pressure can never outlast a person who said be quiet. `drive =
  max(0, value + pressure - dampers)` lets pressure offset a damper by design; this is why
  the rate matters more than the cap.

**Predicted time to clear rung 4's floor of 8.0 from zero pressure,** `t = -tau x ln(1 -
need / 8.66)`, with `need = 8.0 / (1 + gain) - value`:

| origin | value | need @ gain 0 | **t @ gain 0** | need @ 0.25 | **t @ 0.25** |
|---|---|---|---|---|---|
| becoming | 6.0 | 2.000 | **113.7 s** | 0.400 | **20.5 s** |
| loom | 5.0 | 3.000 | **184.2 s** | 1.400 | **76.4 s** |
| reverie | 4.0 | 4.000 | **268.4 s** | 2.400 | **140.5 s** |
| spool | 7.0 | 1.000 | **53.1 s** | 0 | **0 s** (clears today) |
| ritual 9.0, intention 12.0, obligation 30.0 | | 0 | **0 s** | 0 | **0 s** |

**THE READING RULE, so the table can fail.** Time is measured as WALL SECONDS ACROSS TICKS
THAT OFFERED THE CANDIDATE AND REFUSED IT ON `cost`, not elapsed time in a quiet room: the
task is event-driven off `register`'s store hook, so a candidate nobody offers accrues
nothing, and a per-tick increment would have made every number here a function of how busy
the room is. The bench drives a clock-shifted sequence of ticks and records the first tick
at which `act_p > floor`.

1. **PASS** when each measured first-admitting tick is within **one tick interval or 10 %,
   whichever is larger**, of the predicted time, for all six origins, and the two zeros are
   admitted on the FIRST tick.
2. **FAIL, implementation** if any origin's measured time differs by more than that, or if
   an origin never clears: the integration does not match the curve it was derived from.
3. **FAIL, design** if clearing requires the 20.0 cap to bind (it must not be reached) or if
   a told_silent damper of 26 is ever outlasted by pressure alone.
4. Degeneracy clause, from 138's lesson: a PASS in which fewer than three origins actually
   needed pressure (that is, the gate admits nearly everything on the first tick) is
   reported as **passing by degeneracy** and recommended against, because the table would
   then be measuring the gain rather than the integration.

**EVERY DAMPER BESIDE THE STEADY STATE** (asked for before the bench, and the enumeration
found something). `Gate._dampers` (`moment.py:1281-1304`) applies **two** of design section
7's six. The other four are computed in `mind/gate.py:136-176` for the MIND LOOP and are not
read by the social path at all: `grep -rn 'TOLD_SILENT|W_QUIET|W_RECENCY|W_RESTING'
brain/src/brain/social/` returns **nothing**.

| section 7's damper | magnitude in code | applied by the social gate? | can pressure (8.66) outlast it? | what else stops the act |
|---|---|---|---|---|
| post-unmute / muted, 1800 s | `POST_UNMUTE_DAMPER = 10.0` (`moment.py:1173`) | **yes** | **no**, 10.0 > 8.66 at steady state and the steady state is an asymptote | and rungs 4-5 need `BRAIN_SOCIAL_SPEECH` |
| conversing 20 | `gate_math.W_CONVERSING = 20.0` | **yes**, while speaking | **no**, 20.0 > 8.66 | doubly covered: `_refuse` returns `speaking` BEFORE the cost test, and `_initiate` returns `[]` while speaking |
| rest 22 x depth | `W_RESTING = 22.0` | **no** | **yes** below depth 0.394 (6.6 at depth 0.3) | COVERED BY HARD GATES: `_refuse` returns `resting` at ANY depth > 0, `_initiate` returns `[]` at `rest_factor() <= 0`, and D2's gain clamp zeroes the gain at depth > 0 |
| told_silent 26, 600 s half-life | `W_TOLD_SILENT = 26.0`, `TOLD_SILENT_HL_S = 600.0`, floor 0.1 | **no** | moot while absent; if applied, 26 decays under 8.66 after about **952 s** | **NOTHING in the social path.** A FINDING, below |
| quiet hours 8 on rungs >= 2 | `W_QUIET = 22.0` (the mind loop's) | **no** | n/a | by ruling, not by damper: RYAN-DECISIONS 26.2, "night is energy, not a gate" (design 3.4) -- night reaches this gate through the rest scalar, which is the row above |
| recency 40, 600 s | `W_RECENCY = 40.0`, `ACT_RECOVER_S = 600.0` | **no** | n/a | covered by different mechanisms the social gate does have: `REFRACTORY_S` 60 s per (person, rung) BY QUERY, and one `welcome` draw per (person, rung, episode) |

**THE FINDING: a person who has said "not now" does not damp the initiate path at all.**
`TOLD_SILENT_RE` and its 26-unit damper live in the mind loop, and the social gate the robot
would initiate through has never read them. Pressure does not need to outlast told_silent
because told_silent is not there -- which is worse than a damper pressure could erode, and it
is a fact about the path as built TODAY, before 139.2 changes anything. It is not in 139.2's
scope (the ruling was pressure, values and costs untouched) and it is not mine to decide:
recorded here, and the arming brief needs it, because "the robot kept bidding after I told it
to be quiet" is the shape of complaint it predicts. Named beside it, a smaller one: section
7's quiet-hours figure is 8 and the mind loop's constant is 22 -- not a contradiction in one
consumer, because the social gate applies neither, but the next reader to wire quiet hours
into this path has two numbers to choose between and should be sent to RYAN-DECISIONS first.

**So clause 3 of the reading rule reads:** pressure alone never outlasts the dampers the
social gate APPLIES (post-unmute 10, conversing 20; both above the 8.66 steady state, which
is an asymptote never reached), and every section 7 damper it can outlast is either covered
by a named hard gate (rest, three ways) or is not applied at all and is recorded above as a
finding. **It is a TEST, not a paragraph** (section 7b's lesson): the test asserts the set of
dampers `_dampers` can return, each one's magnitude against the steady state, and the hard
gates that cover rest -- so wiring a new damper in without re-deriving this table goes red.

**What will also be asserted, not timed:** an obligation (30.0) is admitted on the first
tick at every gain, unchanged by pressure; a pre-139.2 moment row reloads intact with
`pressure` absent reading 0 and openness, held and episodes all preserved; the pressure dict
is bounded (the 0.05 floor drops a forgotten want, and the key count has its own cap); and
`VALUE_ALONE_UNREACHABLE` in `tests/rules/test_social_value_scales.py` becomes the EMPTY
set, which is the one-line statement that section 7c's finding is closed.

### 7f. 139.2 built: the pressure wired, and what the pre-registration got wrong

The literal at `moment.py:1234` is gone. Per-want pressure (`source:target:why`, the
agenda's `ident()` grammar) lives on the `Moment`, rides its row, and is accrued through
route's own `add_pressure` / `decay_pressure` — the 300 s half-life, the 0.05 floor and the
20.0 cap are route's, not restated. **Section 7c's finding is closed**: every origin now
clears by asking, and `VALUE_ALONE_UNREACHABLE` in `test_social_value_scales.py` is the
empty set, asserted equal so a new source priced under its own rung goes red.

| file | change |
|---|---|
| `mind/candidates.py` | `PRESSURE_RATE_PER_S = 0.02`, `PRESSURE_STEADY_STATE` (8.656), `PRESSURE_GAP_CAP_S = 60`, `PRESSURE_KEYS_CAP = 32`, `PRESSURE_STAMP_TTL_S` (8 half-lives), `pressure_key`, `press`, `trim_pressure` |
| `brain/social/rows.py` | `MOMENT_KEYS` gains `pressure`; new `MOMENT_OPTIONAL_KEYS` |
| `brain/social/moment.py` | the row carries the pressure DECAYED to its own `ts`; the loader ages it by the wall gap and tolerates a pre-139.2 row; `_decayed` / `pressure_of` / `press`; the gate passes the quantity and accrues on `cost` alone; `_same_moment` compares whole cost units |
| `tests/rules/test_social_pressure.py` | 25 tests, including the table driven through the real gate |
| `bench/139/mutate_139_2.py` | **17 mutants, 0 holes**, two named equivalent |

**CLAUSE 1 OF s7d'S READING RULE FAILS AS WRITTEN, and the band was not moved.** s7d
predicted the CONTINUOUS integral; the gate runs a DISCRETE one, so every measured time is
late. Five of the seven timed cells are outside the pre-registered "one tick or 10 %":

```
origin     gain  s7d cont  discrete  measured    late  clause 1 as written
becoming   0.00     113.7     130.0     130.0   +16.3  OUTSIDE
becoming   0.25      20.5      40.0      40.0   +19.5  OUTSIDE
loom       0.00     184.2     200.0     200.0   +15.8  within
loom       0.25      76.4      90.0      90.0   +13.6  OUTSIDE
reverie    0.00     268.4     290.0     290.0   +21.6  within
reverie    0.25     140.5     160.0     160.0   +19.5  OUTSIDE
spool      0.00      53.1      70.0      70.0   +16.9  OUTSIDE
spool 0.25, ritual, intention, an obligation: admitted on the FIRST offering, as predicted.
```

Two structural reasons, both of them right and neither in s7d's arithmetic: **the first
offering has no interval to integrate** (it plants the stamp), and **a refusal's accrual is
first seen one offering later and decayed once** (the gate reads before it decides and
writes after). What replaces the band is stricter, not looser: the test asserts an EXACT
match against the discrete scheme `seen(n+1) = (seen(n) + rate x tick) x 0.5 ** (tick /
halflife)`, written out from the published constants rather than imported from the subject,
and separately asserts the lateness is one to three ticks so a genuinely different curve
still fails. Clauses 2 to 4 pass; the degeneracy clause has its own test (three origins must
need pressure, and they do).

**THE BOUND I GOT WRONG, found by the audit.** The last-seen stamps were capped by COUNT at
the same 32 as the values, and the eviction drops the oldest-SEEN want — which in a
round-robin of more wants than the cap is always the one about to be offered next.
**Measured: 40 wants in rotation accrued NOTHING**, for every want rather than for the
excess, and the gate offers `queued + fresh` with `fresh` one candidate per open curiosity,
so dozens is realistic on Ryan's store. The stamps are bounded by AGE now
(`PRESSURE_STAMP_TTL_S`, eight half-lives: a value carried from then would be 1/256 of the
cap, far under the floor), so the excess loses its VALUE to the trim and keeps its interval:
the same 40 wants reach 1.20 / 1.96 / 2.43 over three rounds with 32 values held.

It was hidden by a **vacuous cap test** — it pressed each key several times at ONE instant,
so every gap was 0, nothing accrued, and `len(_pressure) <= CAP` passed against an empty
dict: a cap test that could not see the cap removed, the "all >= 3.0 s over an empty list"
family. The mutant for the count-cap is now in the harness by name.

**Two more faults of mine, recorded because the shape keeps recurring.** `pressure_of`
dropped a sub-floor key as a side effect of READING it, and the gate reads before it decides
and writes after, so the read kept deleting the stamp the accrual measures its gap against:
nothing accrued through 900 s of simulated asking. A reader with a side effect — the day's
family, destroying what it reported on rather than merely reporting nothing. And the
assertion that pins how many cells miss the pre-registered band read FIVE where I had
written four from a hand count of the same run: a number in an assertion beats a number in
prose.

**Also recorded: I ran two pytest suites on this box at once**, 14:51 to 14:56 — a
rules-plus-console run I believed had finished and a duplicate `tests/rules/` run started on
top of it. Neither was a receipt, so nothing was voided, but it is the serialisation fault
CLAUDE.md records against gx10-1's 19:3xZ event, and the cause was a `grep -c` printing `0`
from the FIRST command of a chain that I read as the second's verdict. Stopped by task id
after a census found both; census 0 before the audit and before the receipt.

### 7g. 139.2's receipt, and the first NVRM control reading

**`gates1392`**, 15:02:54Z to 15:49:19Z, HEAD `d93accf5`, tree
`b592f8c45db29091243a0a0022664f3b357bafb4`, **four exits 0** — lint 0; test 0 with **7659
passed**, 24 skipped, 2 deselected, 1 xfailed; test-orders 0 across three orders each 7659;
test-clock 0 with the 5 known artefacts at +30/+180/+400. 0 dirty lines either side, census 0
at the start, the unit's cgroup outside the terminal scope. Raw:
`bench/139/gates1392-receipt.txt`. Pushed at 15:49:48Z as **`ea4650dc`**, verified by
`merge-base --is-ancestor` after the push.

7659 against 7630 is 139.2's 25 new tests plus gx10-1's 4 from `cdfae6f9`. **One receipt, not
three:** `cdfae6f9` removed `test_quiet_gate.py`'s two prose reads, so CLAUDE.md and the
handoff stopped being code paths, and this union's read-dependency check returned ZERO for
the first time today — the first push of the day that needed no reasoning about its union.

**THE NVRM CONTROL, adopted from gx10-1's template and now in this box's receipt**:
`nvrm-before 0`, `nvrm-window-start 2026-10-03T15:02:54Z`, `nvrm-in-window 0` over the whole
47 minutes, `gpu 0 %, 11.13 W` at the end. This box serves no engine, so a zero here is the
expected reading and the instrument's value is comparative: gx10-1's 12-line
`NV_ERR_NO_MEMORY` burst at 14:30:38Z sits beside a zero taken on the same model of box with
the same kernel and no engine. A burst count argued from two incidents is an argument;
bounded per receipt on both boxes it is a rate, and this is the first row of it.

**The offer-side cost question is CLOSED on gx10-1's real-store figures, and I did not spend
box time re-measuring it.** I had flagged `_initiate`'s uncapped `queued + fresh` with a
ledger query per targeted candidate as urgent at 207 open curiosities. Measured on that box's
990 MB / 1,038,046-row ledger: **0.048 ms per refractory read, 10.4 ms for 207 candidates at
one opening**, cheap because `ledger.id` is `INTEGER PRIMARY KEY`, so `order by id desc limit
40` is a 40-row walk of the rowid and the table's size does not enter. The denominator is per
OPENING, not per tick — five openings in the scene's first real hour — so ~52 ms of query
time an hour, three orders of magnitude from mattering. Their bound, stated: the figure
touches `length(json)` rather than materialising the text, because `ledger.json` is
text-bearing. A synthetic 207 on this box would have been a worse instrument than real rows,
so the planned measurement was dropped rather than run for completeness.

**139.2b is ruled and is the next commit** (before 139.3): the pressure dict bounded by the
same eight half-lives as the stamps, so every want in a rotation of any size climbs;
`PRESSURE_KEYS_CAP` gone; the only count left a **1,024 safety ceiling that logs a WARNING
row carrying the dict's size and oldest age and never trims silently** — silence being the
whole fault of the 32-cap. At the realistic rotation the row is 207 keys ≈ 9 KB and at the
ceiling ≈ 46 KB, and the 0.05 floor already drops a decayed value at ~2,220 s, so the 2,400 s
bound agrees with the floor rather than fighting it.

### 7h. 139.2b: the bound by age, the loud ceiling, and a duplicate constant beside it

**Ruled after gx10-1 measured its own store: 207 open curiosities against 139.2's 32-key
cap.** That cap dropped the SMALLEST on every press, so about 85 % of that robot's wants
were structurally unreachable — each adding ~0.2 an offering, trimmed to nothing, re-adding,
tied at the bottom for ever, while the 32 slots went to whoever was already highest. An
unreachable want and a slow one write identical rows. Defensible as a policy and nobody
chose it: it fell out of a memory bound.

| change | |
|---|---|
| `PRESSURE_KEYS_CAP` | **gone.** Both dicts are bounded by the same eight half-lives (2,400 s) the stamps already used, so a rotation of any size climbs and a want unoffered that long is forgotten. The 0.05 floor drops a decayed value at ~2,220 s, so the two agree rather than fight |
| `prune_pressure` | replaces `trim_pressure` and returns a READING instead of logging — pure, so a test drives it with no store and the caller decides what is worth saying |
| `PRESSURE_KEYS_CEILING = 1024` | a safety net far above any rotation that is **never silent**: a WARNING plus a `social.pressure_ceiling` row carrying size, oldest age, dropped and stale. Counts and ages, **never the keys** — a warning that listed them would be a census of what the robot wants, which is his |

**Two orderings nobody specified, decided here and written into the code:** stale keys are
pruned BEFORE the ceiling is tested, so a rotation that merely grew never reaches it and the
ceiling only ever fires with every key fresh (the one shape that means something is minting
them); and at the ceiling the OLDEST go, not the smallest, because dropping the smallest is
exactly what starved the 207.

**The ruled tests, and the one that would have failed 139.2:** a **300-want rotation in which
EVERY want reaches s7f's discrete clearing time** — 139.2's cap would have starved about 268
of them — a want forgotten past the TTL, and the ceiling seen to log and to drop the oldest.
**20 mutants, 0 holes.** The ceiling test's first fixture made age and value run TOGETHER, so
"drop the oldest" and "drop the smallest" removed the same keys and the audit found the
smallest-first mutant alive: a fixture sitting exactly where a wrong rule and a right one
agree, which is where the tidiest input usually sits. They now run opposite ways.

**`ACT_KEYS` WAS DEFINED TWICE** in `brain/social/rows.py`, 60 lines apart with identical
contents, found while editing that file for this task. Nothing was broken and the two could
not diverge visibly — but the last assignment wins in Python, so the copy carrying 138 E3.1's
explanatory comment was the dead branch and an edit to the documented declaration would have
vanished with nothing failing. Worse than a pair that disagrees at runtime, which at least
shows somewhere; the same family as gx10-1's three copies of `"no_event_line"` and
`"model_none"`, where `MIRRORED` held the last two equal under a comment claiming "named
once" that was false of the pair it sat above.

`tests/rules/test_row_shapes.py` parses every tracked `.py` outside `bench/` — **558 files of
1,323** — and refuses a module-level constant assigned twice. Its population is `git
ls-files`, never a disk walk, because a gate's population is a property of the repository or
it differs between the boxes; `__all__` is excluded BY NAME with `scene.py`'s "extended
below" idiom as the stated reason; only `tree.body` is walked, so a fallback definition inside
a module-level `if` or `try/except ImportError` is deliberately not seen (said rather than
silently relied on, and gx10-1's three-hit scan is recorded as a FLOOR for the same reason);
the checker is driven against a planted duplicate; the denominator is asserted, because a
checker whose population collapses reports clean for ever; and `bench/`'s two duplicates are
NAMED with a test that re-checks they are still that shape, so an exclusion nobody looks at
again cannot become a silence.

**The receipt.** `gates1392b`, 16:51:18Z to 17:37:54Z, HEAD `ffdc0e67`, tree
`45a261eeabd44c70bb9863f8ebd08430da108a93`, **four exits 0** — lint 0; test 0 with **7664
passed**, 24 skipped, 2 deselected, 1 xfailed; test-orders 0 across three orders each 7664;
test-clock 0 with the 5 known artefacts. Census 0, 0 dirty lines either side, **`nvrm-before
0` / `nvrm-in-window 0`** across the window, `gpu 0 %, 11.21 W`. Raw:
`bench/139/gates1392b-receipt.txt`. Pushed 17:38:19Z as **`2816e53f`** (139.2b) and
**`a5165178`** (the duplicate guard), each verified by `merge-base --is-ancestor` after.

**The NVRM control's first pair, both zero:** this box 15:02:54→15:49:42Z with no engine and
gx10-1's 16:01:57→16:49:53Z with 84,119 MiB across four apps, against the 12-line
`NV_ERR_NO_MEMORY` burst at 14:30:38Z. Their reading, shared: the 0.700 change is **partial
with a bursty residual rather than a rate** — and that is now falsifiable, where this morning
two incidents could only be argued about. The row is taken on every receipt from here whether
or not anything is expected of it, because a control that runs only when somebody suspects
something is not a control.

### 7i. The read-dependency check becomes a tracked tool

`tools/union_check.py` and `tests/test_union_check.py`, on origin as **`42248b68`** and
**`9fc8a263`** (verified by `merge-base --is-ancestor` after the push). Receipt
**`gatesast`**, 18:31:19Z to 19:18:07Z, tree `59b3a664628cc737beb8b26b9814f5f912afcef2`,
**four exits 0** — lint 0; test 0 with **7696 passed**, 24 skipped; test-orders 0 across
three orders each 7696; test-clock 0 with the 5 known artefacts. `nvrm-before 0`,
`nvrm-in-window 0`, `gpu 0 %, 11.53 W`. Raw: `bench/139/gatesast-receipt.txt`.

**Why it is a tool and not a habit.** The docs-only exception turns on whether any tracked
file under `tests/` or `tools/` READS an incoming docs path, and the check I had run by hand
all day was blind: it matched a path and a read call on the SAME line, and
`tests/test_quiet_gate.py:1587-1588` splits `(REPO_ROOT / "docs" /
"HANDOFF-PLANNING-SESSION.md").read_text()` across two. It gave a clean verdict on the
CLAUDE.md read one line above and never saw the handoff read at all, which would have passed
a prose push through the narrow route. gx10-1 found the line; the check could not have.

Measured on that same incoming set:

| shape | hits | what it got wrong |
|---|---|---|
| path and call on ONE line | 1 | **missed the wrapped read**; failed OPEN with a clean verdict |
| the filename alone | 69 files for CLAUDE.md | all but one a citation; 71 once printed above a push that ran in the same chain |
| whitespace-normalised window | 5 | 4 of them citations in docstrings |
| **AST, read calls only** | **2** | the two real reads |

**THE DENOMINATOR, from gx10-1's own misread the same evening.** Their receipt template's
`sed` had a target string that was never present; their verification counted the string the
substitution was meant to REMOVE, printed `stale refs: 0`, and read it as clean — zero
because it had never been there, not because it had been removed. My tool had the identical
hole: `READ DEPENDENCIES (0)` over an empty population is a confident zero, so a wrong cwd or
a broken `ls-files` would have let a prose push through. It now prints **how many tracked
files it scanned, before the verdict** (299 today) and exits 2 below `--min-tracked` rather
than answering at all.

**Its authority is the four-shape test, not its design** — planning's sentence, and the right
one: this is the SECOND implementation of this check written today and the first was blind,
so the comparison above is what makes the tool trustworthy. Anyone who changes the
hit-matching has to keep it passing.

**Two faults its own tests found before it ever gated a push:** `docs/../brain/x.py`
classified docs-only by prefix (a traversal is refused outright — `git diff --name-only`
normalises, so nothing here reaches it, but a classifier whose correctness depends on its
input never being adversarial has a hole in it), and a plain `Path("x").read_text()` reported
twice because both nested calls match.

**And one slip of mine, recorded because the shape is the day's:** the push chain ran
`union_check` (exit 0, correctly) and then `git push` in the same `&&` chain **without a
rebase between them**, and git rejected it as non-fast-forward. No harm — the rejection IS
the gate — but the check had answered about a union that was not the one I was pushing, which
is the printed-listing fault in a new costume: the verdict was true of the range I asked
about and not of the range the push would create.

### 7j. 139.3: told_silent on the initiate path, and the instrument thread it closed

**`gates1393`**, 19:38:43Z to 20:25:27Z, HEAD `9f180d76`, tree
`bdfca494f5ddde3b2f1d2f6fe06801485d8443c1`, **four exits 0** — lint 0; test 0 with **7704
passed**, 24 skipped, 2 deselected, 1 xfailed; test-orders 0 across three orders each 7704;
test-clock 0 with the 5 known artefacts. Census 0, 0 dirty lines either side, `gpu 0 %,
11.41 W`. Raw: `bench/139/gates1393-receipt.txt`. On origin at 20:26:07Z as **`b92f7618`**
(139.3), **`6564c668`** (the six comment sites) and **`371c5a34`** (`union_check`'s
docstring sentence), each verified by `merge-base --is-ancestor` after the push. 7704 is
7696 + 139.3's 8 new tests; the six corrections add none.

**What landed.** `Gate._dampers` reads route's one `told_silent_at` and applies the mind
loop's own 26 with its own 600 s half-life and 0.1 floor — one spelling, imported, never
restated. GLOBAL by ruling, because the data cannot carry a person: a heard row's speaker is
a diarizer tag, `turns.speaker` keeps the raw tag by contract, `speaker_bindings` is
per-turn evidence rather than a standing map. Per-person is the named conditional, built
only if the arming shows the damper suppressing bids to somebody who never said it, with its
own census of the three-hop join.

| the piece | and why it is that way |
|---|---|
| aged against `self._wall()` | the stamp is epoch seconds (`loop.py:292` is `clock or time.time`) and `_clock` is monotonic; a monotonic read makes a fresh boot see the stamp as decades old, underflow the half-life and **silently have no damper** |
| one state read per tick, memoised on the monotonic instant | 207 candidates on gx10-1's store would otherwise be 207 `route.load` reads |
| `damper_why = "told_silent"` whenever present | it is the largest the gate applies (26 against 20 and 10) and a refusal blamed on `post_unmute` would send a reader to the wrong rule |
| accrual still on `cost` alone | a want must not bank drive during a silence to spend the moment the damper decays, which would make "not now" into "in ten minutes, louder" |

**Clause 3 is the crossing, measured**: 26 falls under pressure's 8.66 steady state after
`600 x log2(26/8.656) = 952 s`, asserted as the equality at the crossing rather than as a
verdict about it. Inside that window no accumulated pressure buys an act; after it the
damper has decayed by design rather than been defeated.

**9 mutants, 0 holes, two named equivalent** (`bench/139/mutate_139_3.py`), the clock mutant
first in the list because it is green in every frozen-clock test and absent in the field.

**THREE FAULTS OF MINE IN ONE TASK, all in instruments rather than in the code.**

1. **My own test fixture had the clock bug first.** It used a literal wall base, and
   `capture_told_silent` passed anyway because a `turns` row's `ts` is SQLite's, so `now -
   ts` came out NEGATIVE and a negative age is inside any window. It worked by the sign of a
   mistake; a base a year in the future would have failed. The base now comes from the
   store's own clock.
2. **My edit script could not see a line break.** The pattern rewriting the six comment
   blocks required `at 15.` on one line and the wrapped text had `and at` / `15.`, so it
   matched one file of five and **silently did nothing in four, after rewriting the first**.
   Caught by asserting a per-file match count rather than trusting the exit — in the script
   fixing comments about blind matchers.
3. **`nvrm-before` was 0 by construction in every receipt I published today**, including
   `gates1393`'s own line: the window was `[now, now]`, so the field could never be
   non-zero. **The `nvrm-before 0` in `bench/139/gates1393-receipt.txt` is therefore not a
   reading and must not be read as one.** Found while checking gx10-1's `date -u -d "...
   +1 minute"` trap (which parses `+1` as a timezone and inverts the window) against my own
   scripts. It is now `nvrm-prior-hour` by epoch arithmetic, with `nvrm-this-boot`, the
   kernel-line total and the boot's start printed as the denominator.

**AND THE NVRM CONTROL IS WITHDRAWN AS EVIDENCE ABOUT THE ENGINE** (gx10-1's retraction,
re-derived here before agreeing). At 7 bursts in 19.83 h = 0.353/h, P(no burst in a
48-minute window) = 0.754 and **P(four windows empty) = 0.323**; at the boot-wide 0.174/h it
is 0.573, and **21.5 windows** are needed for a 95 % chance of one burst. Four zeros were
more likely than not whatever the receipts were doing: **UNTESTED**, by the power rule, not
refuted. Then both of us mis-labelled a **boot-scoped** `journalctl -k` count as "all-time"
within four minutes of each other — their 810 omits 346 lines in three prior boots, my 73
omits 170 in boot −1. What the data does say, across four boots and two boxes, is that the
bursts **cluster on days of heavy GPU work** (their 36 on the night of seven engine boots,
158 and 182 in the two-day bring-up boots; my 68 of 73 on the single 27B stand-in day, none
in the eight idle days since): **the covariate is the load, not the clock**, and a rate has
no referent here. Ruled: the per-receipt row stays the replay arm's detector, which the
re-run rule needs; the engine question becomes events per hour against the all-day base
rate, per box, never pooled.

### 7k. 139.4, the rung wording, 139.6 and 139.5

Four items, in the order ruled, with the deviations each turned up.

**139.4 — the rungs pinned (`tests/rules/test_social_rungs.py`, 7 tests).** The set of rungs
any PRODUCER requests is asserted equal to `{2, 3, 4}` — curiosity 2, rhythm 3, the agenda 4,
with `RUNG_RAISE == RUNG_OBLIGATION == 4`, so an obligation's 30 buys certainty at rung 4 and
never a higher rung — beside `5 in rows.BUILT_RUNGS`. A second test walks `mind/`'s AST for
every `Candidate(lowest_rung=…)` so a fourth producer cannot appear unseen, and a third
asserts **`rung` is assigned exactly once** in `Gate.decide`, by AST (and no `AugAssign`), so
an escalation path reds a test instead of changing behaviour. Affordability is PRINTED and
not asserted, by ruling: a rung-5 candidate needs own-value ≥ **5.344** at gain 0 and **2.544**
at a lone present person's 0.25 — correct arithmetic about a comparison the gate never makes.

**The wording commit.** `RUNG_MAX_BUILT` is **deleted**: it read 3 against `BUILT_RUNGS`'
max of 5, its comment described the `rung_not_built` refusal of rungs 4 and 5 that 138 E3
removed, its only use was `min(2, RUNG_MAX_BUILT)` — a no-op at any value ≥ 2 — and it was in
`__all__`, so a new producer could have imported it and been wrong by two rungs. It survived
because nothing in `brain/` imports it, so the widening had no reason to come to the file.
`curiosity.py` now reads `lowest_rung=2`, which is what it always computed. **The build set
lives in one place and `mind` keeps no copy** (ruled: if the mind needs it, it is handed it as
a parameter — the rule the two `row_keys` modules exist to warn about); a test asserts no
module in `mind/` restates it. Design measure 5's "expected a pyramid" is reworded: **the gate
cannot escalate, so the rung distribution is the faculty mix wearing escalation's name**, and
what is readable is the share of rung 4 preceded by an answer or carrying an obligation.
`lowest_rung`'s floor-versus-equality is settled **beside the field**, which had no comment at
all: three descriptions said floor (design 3.4, the module docstring, the name) and
`moment.py` implemented equality 1,200 lines away, which is why it misled three readers at
once rather than one.

**139.6 — a row for a non-act, and the skip rescoped.** `social.initiate` is written once per
OCCASION carrying `occasion`, `opening`, `who`, `skipped_answered`, `drained` by origin,
`decided`, `refused` by reason and `held` — counts and slugs only, no want's key or words.
Until it existed, **"the gate refused" and "the gate was never asked" were the same reading
from outside**: those counters live only in `describe()`, the log carries two `social moment:`
lines with no periodic describe, `/health` has no social block, and a refusal writes nothing
because `perform.py:66` returns `not_chosen` before any act row. gx10-1 nearly filed "nothing
is flowing" from the arming's zeros when the truth was that every occasion was discarded
before the gate was asked.

And the skip is now the **person's**, not the occasion's: `continue` had discarded the whole
occasion, taking with it an obligation, a want aimed at somebody else in the room and every
untargeted candidate (rhythm's `target=None`) — none of which can talk over the exchange the
robot just joined. On gx10-1's store, where the answerer answers every attentive opening whose
policy is not already `follow`, that starved the initiate path completely: four openings, four
answers, `Gate.decide` never called. Design section 4's sentence is scoped to match, and the
ruled sequence test drives it — an answered opening with a lone person skips his want and
admits an untargeted rhythm candidate, with the row asserting `skipped_answered == 1`.

**139.5 — the focus term wired (RYAN-DECISIONS 38, "looser").** `Gate.decide` has taken
`availability_penalty` since 136 and **no caller ever passed one**, so every floor was
`cost(rung) x 1.0` and the focused state cost a want nothing — the `pressure=0.0` family
again, a term the design priced and the code defaulted away. `MomentTask._penalty_for` now
reads the moment's own focus BAND for the candidate's target and passes design section 7's own
figures, named for the first time as `rows.AVAILABILITY_IDLE = 1.0` and
`AVAILABILITY_FOCUSED = 3.0` (not new constants: section 7 has carried 1 and 3 since it was
written). Focus is the PERSON'S, so an untargeted want is never in focus — there is nobody to
interrupt.

His ruling falls out of that figure rather than out of a constant chosen to produce it: a
full-strength curiosity is 8.0 after 139.1, so `act_p` is 10.0 at a lone present person;
rung 2's focused floor is 9.0 (**afforded**) and rung 3's is 15.0 (**refused**). The
admissible band is `2.0 ≤ penalty < 3.333`, pinned, so a later change to the penalty that
would invert his ruling reds a test.

### 7k.1 The simulated hour re-run: the bands that moved are 139.2's, not 139.5's

`bench/139/simulate_hour-after-139_5.json`, 136's bench unchanged against its pre-registered
bands (`bench/136/simulate_hour.py`, 40 hours per arm, 30 days):

| band | results 136 | now | reading |
|---|---|---|---|
| 1 rung 0-2 acts/hour in [10, 99] | mean 14.06, [13.50, 14.63] | mean **15.91**, [15.59, 16.23] | **moved, still IN BAND** |
| 2 non-increasing with rung | 440 / 428 / 257 / 179; `0>=1` p 0.168 | **440 / 452 / 381 / 200**; `0>=1` p **0.996** | **moved: `0>=1` now INVERTS** (rung 1 above rung 0); `1>=2` and `2>=3` still p < 1e-5 |
| 3 fewer initiations when focused | idle 9.62, focused 1.27, p 9.1e-13 | idle **10.4**, focused **4.12**, p 9.09e-13 | **moved, direction still IN BAND** (focused mean 3.2x) |
| 4 exactly one draw per (person, rung, episode) | 0 of 1810 over one | 0 of 1810 over one | unchanged, IN BAND |
| 5 refractory hits 0 | 0 | 0 | unchanged, IN BAND |
| 6 epsilon > 0 and < 1 per person-day | 4 / 60 = 0.0667 | 4 / 60 = 0.0667 | unchanged, IN BAND |

**THE MOVEMENT IS NOT THIS RULING'S EFFECT, and saying so is the point of the re-run.** The
bench has always passed `availability_penalty=3.0` in its focused column from its own local
constants, so **139.5 changes nothing the bench can see** — what 139.5 changed is production,
which had been running at penalty 1.0 while the bench simulated 3.0. The three bands moved
because of **139.2's pressure**, which the bench's gate now applies: a candidate refused on
cost accrues and is offered again, so more acts per hour (band 1), rungs 1 to 3 lifted toward
rung 0 until `0>=1` inverts (band 2), and the focused arm more than tripled because pressure
eventually overcomes a tripled floor (band 3). Band 2's inversion is the one to watch: the
design's pyramid was already "two pairs in band, `0>=1` not established" at 136, and pressure
has now pushed that pair the wrong way — which is consistent with measure 5's rewording, since
the distribution is the faculty mix and the bench's mix is its own.

**And the bench's local `PENALTY_IDLE` / `PENALTY_FOCUS` are now a second spelling of
`rows.AVAILABILITY_*`.** They agree (1.0 and 3.0) and the bench is a frozen record, so they
are left alone and named here: a future bench reads the constants.

### 7l. The receipt for 139.4, the wording pair, 139.6 and 139.5

**`gates1394`**, 23:18:37Z to 2026-10-05T00:05:17Z, HEAD `09040c99`, tree
`1cef2fb4bd7ec888f9f42d9cbf496551778edc1e`, **four exits 0** — lint 0; test 0 with **7785
passed**, 24 skipped, 2 deselected, 1 xfailed; test-orders 0 across three orders each 7785;
test-clock 0 with the 5 known artefacts at +30/+180/+400. Census 0, 0 dirty lines either
side, cgroup outside the terminal scope. Raw: `bench/139/gates1394-receipt.txt`. On origin
at 00:06:00Z as **`40b09eef`** (139.4), **`e56f9618`** (the `candidates.py` wording pair),
**`d9e563f0`** (139.6 + 139.5) and **`38b276bc`** (design and results), each verified by
`merge-base --is-ancestor` after the push.

**12 mutants, 0 holes** (`bench/139/mutate_139_456.py`), two named equivalent. Both holes
found on the first run were mine and both were fixtures that could not discriminate:

* **no test drove the gate's CALL SITE**, so `availability_penalty=self._penalty_for(
  candidate)` reverting to `=1.0` survived — every test exercised `_penalty_for` directly.
  The new one drives a real decision and reads `penalty` and `floor` off it.
* **every focus fixture sat at `f = 0` or `f = 1`**, where `band(f) == HIGH` and `f > 0`
  agree. A TRAILING person (`0.25 <= f < 0.6`, reached by decaying through the moment's own
  20 s half-life rather than by writing a number) is where the two part.

**THREE INSTRUMENT FAULTS OF MINE IN THIS STRETCH, all caught by a count rather than a
verdict:**

1. **I measured a tree I was writing to.** `tests/rules/` was running when I edited
   `moment.py`'s comment, and `test_the_GATE_ASSIGNS_rung_EXACTLY_ONCE` reads that file from
   disk through `inspect.getsource` — so it sliced a method by line offsets that had just
   shifted and went red. Re-run on a still tree: exit 0, 0 anchored failures. The rule is
   CLAUDE.md's own ("a receipt taken from a tree an agent is writing to is a claim about no
   tree at all"), with me as both writer and measurer.
2. **`inspect.cleandoc` cannot dedent a method.** It dedents from the second line, so the
   source came back with `def` at column 0 and its body indented, `ast.parse` raised
   IndentationError, and the failure read like a finding about the gate. `textwrap.dedent`.
3. **My own `nvrm-zero-check` could not discriminate.** It printed the window's kernel-line
   count and said "0 here means the BOUND is broken" — but an idle box logs no kernel lines
   in 47 minutes, so 0 is ambiguous between a broken bound and a quiet kernel, which is the
   exact ambiguity the line exists to resolve. `gates1394` printed that 0. It now counts
   with the same `--since` mechanism over a span that MUST have lines (since boot): 2,608
   there against 0 in-window, so the bound works and the window really was quiet. **The
   `nvrm-zero-check` line in `bench/139/gates1394-receipt.txt` is the old wording and is not
   evidence of a broken bound.**

**The skip list, for gx10-1's 7705/22 against 7704/24 reconciliation** — 26 skipped in a
full `tests/` run here with `-rs`: 12 the cv2 overlay, 6 Tier A not answering, 5 live decode
(`--live`), **2 the golden replays** (no recording in `~/bench-archive/31` on this box), **1
`test_d9d10_records.py:936`** ("this box reproduces the generation evidence; nothing is
not-run"). The `+1 passed / -2 skipped` is two mechanisms rather than one swap: they RUN the
replays (+2 passed, −2 skipped there) and the d9d10 test takes the OPPOSITE branch on each
box, skipping where the record lags and passing where it is current.

**And a correction to how I have been reading my own receipts:** `make test` and
`make test-orders` each run the replay cases in their own invocation on BOTH boxes, so my
receipts have been running that gate all along and reporting `3 skipped, 0 passed`. I had
been reading that as "the gate does not run here"; the honest statement is "the gate runs
here and can collect nothing, because the recordings are on gx10-1". Same number, different
fact.

### 7e. The receipt, and three of them for one unchanged tree

**`gates1391c`** is the one 139.1 stands on: 13:13:15Z to 13:59:42Z, HEAD `6c009d44`, tree
`380845f18e8e4cdea3b97bd80c262dd6a98281b9`, **all four exits 0** — lint 0; test 0 with
**7630 passed**, 24 skipped, 2 deselected, 1 xfailed; test-orders 0 across three orders each
7630; test-clock 0 with the 5 known artefacts at +30/+180/+400. 0 dirty lines either side,
the unit's cgroup outside the terminal scope, a pytest census of 0 printed at the start.
Raw, with the narrowing appended: `bench/139/gates1391c-receipt.txt`.

**Three full receipts for a tree whose code never changed.** `gates1391` (tree `82f39418`,
7613 passed, four exits 0) and `gates1391b` (tree `87f247a4`, 7613, four exits 0) were both
green and both overtaken before the push; `git diff --name-only` between the three receipted
trees over `brain/ mind/ perception/ body/ tests/ tools/ Makefile pyproject.toml` is 0 paths
for the first two, and the third differs only by gx10-1's own `tests/deploy/` commit (hence
7630 against 7613, its 17 new cases). About 1 h 35 m of box time. Recorded as a cost, not a
complaint, and NOT as an argument for a coordination window — CLAUDE.md already rejected
that as the weakest kind of rule. What came of it instead is the standing practice below.

**The narrowing (ruled, verified before use).** After `gates1391c`, origin gained
`b7f9e428`, one path, `docs/HANDOFF-PLANNING-SESSION.md`. That is a read dependency rather
than a free docs path: `tests/test_quiet_gate.py:1587-1588` reads the handoff and `:1575`
reads CLAUDE.md, asserting phrases in both, and those two lines are the only reads of either
file anywhere under `tests/` or `tools/`. So for a union that touches nothing but files that
one test reads, the four exits stand and the requirement is `make lint` plus that test:
both green at 14:00:24Z on union tree `55733b57`, named on the receipt with the reason. Any
other incoming code path voids as before.

**AND THE CHECK THAT WAS SUPPOSED TO CATCH IT WAS BLIND.** My union check matched a path and
an `open(`/`Path(`/`read_text(` on ONE line; the handoff read wraps across two, so it
returned a clean verdict on the CLAUDE.md read it could see and never saw the handoff read
at all — the wrapped-call fault CLAUDE.md records for a production reader, this time in the
gate that guards the push, and it would have let a prose push past the docs-only route
unchecked. The replacement normalises the file's whitespace before matching and accepts
segmented spellings (`REPO_ROOT / "docs" / "HANDOFF-PLANNING-SESSION.md"`); against the real
range it exits 4 where the old one exited 0. **It belongs in `tools/` with a test of its
own, like the box census: a named task, deliberately not smuggled into this push.**

**Standing from 2026-10-03** (planning's ruling, started with this receipt): a box beginning
a four-gate receipt messages the other box directly with the tree and the due time, and the
other holds CODE pushes until "receipt done" or the due time plus 15 minutes; the planning
session holds all its pushes during an announced receipt until the two prose reads in
`test_quiet_gate.py` are removed.
