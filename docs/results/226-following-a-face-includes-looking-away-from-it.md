# Results 226: following a face includes looking away from it

Box: **gx10-2** (build); **gx10-1** publishes and takes step 4. Worker: the
gx10-2 session, 2026-10-19 13:0xZ to 19:5xZ. Brief:
`docs/tasks/226-following-a-face-includes-looking-away-from-it.md`. Serves
`docs/architecture/personality.md` **sections 3.1 and 3.2**.

**Audit row moved:** 3.2 openness, **BUILT-OFF → LIVE**, with the note carrying
226 IS IN THE TREE, NOT YET LIVE. Step 4's publish read is gx10-1's and is OWED.

---

## 0. The four things driving the code found that reasoning did not

Recorded first because they are the transferable part. Every one was found by
running the driver and printing what moved, not by the arms the brief asked
for — and each would have shipped.

1. **Half of all asides drew TWO targets.** `_explore_step` schedules its next
   goal at `at + uniform(band)`, and the first cut handed it the DWELL BAND;
   dwell and goal interval came from the same (0.6, 1.5), so whenever the goal
   draw came out shorter the aside got a second target. Seed 7 over 120 s:
   asides 1, 2 and 4 took one goal, **aside 3 took two** (−50.0 and 50.0). An
   arm asserting "a target was pushed" passes on two; a push COUNT is wrong
   either way because `_explore_step` legitimately pushes many slew steps
   toward one goal. **The discriminating quantity is DISTINCT GOALS**, which
   only appeared because they were printed.
2. **`robot_speaking` is not retained on the `Moment`.** Step 1 says "the
   moment passes `f`, `robot_speaking` and `rest_factor`". It is a keyword
   threaded from the scene's `conversation.get("speaking")` into the decision
   pass and discarded — no `self._robot_speaking` exists. A wiring that read
   it off the moment reads a value that is not there.
3. **The two refusal counters double-counted.** A throwing seam incremented
   `asides_no_band` AND `asides_band_error`, so a reader saw 600 and 600 and
   could not tell 600 events from 1,200 — an ambiguity inside the counter
   added to remove one. They are mutually exclusive now and sum to the tick
   count, so they can be added.
4. **The seam was asked at 10 Hz while the band said none.** In the healthy
   path it is asked once per aside (7 calls for 6 asides over 180 s), but a
   `None` advanced nothing, so a quiet `Explore` would have cost a store read
   ten times a second — the wiring behind it reads the scene's conversation
   row — to be told "no asides" each time.

---

## 1. The fault

`moment.render` returns `Follow(who)` for the engaged band under a comment
promising "a look aside every 6-12 s". `glance_aside_period_s` owned the
cadence and **had no production caller**, pinned as such by
`test_STAGE_3_THE_PERIODIC_ASIDE_HAS_NO_PRODUCTION_CONSUMER` with its own
reason ("not this brief's item", results 152 stage 3). And `tick` had **no
`Follow` branch at all**: a face-passing policy pushes nothing from there, so
nothing ever interrupted the face.

gx10-1's measurement, 22:1xZ: `follow` in force unbroken **18 m 43 s**, 9,868
of 9,876 frames passed (99.92 %), `glances 0`, no `away`, no `explore`;
`best_f` 0.9416 against `FOCUS_FOLLOW_F` 0.6, so the band was
`GLANCE_ASIDE_HIGH_S` and **28 to 75 asides were due over the span, 0 taken**.
Ryan: *"have we disabled the robot's idle behavior? It now is just looking at
me 100% of the time"*. Nothing was disabled; it had never been built.

---

## 2. Step 0: the premises

Every cited NAME resolves; every cited LINE NUMBER had moved. The brief was
written against origin `3fee7678` and 227/229/225 landed in between.

| brief | actual | |
|---|---|---|
| `render` :300-337 | `:422` | +122 |
| the look-aside comment :323-326 | `:444` | +121 |
| `glance_aside_period_s` :339-360 | `:459` | +120 |
| `GLANCE_ASIDE_DWELL_S` rows:479-485 | `rows.py:558` | +79 |
| the pin :1080-1125 | `:1098` | +18 |
| `on_frame` :871-873 | `:867` | **wrong before any landing** |
| `_explore_step` :1048-1051 | `:1134` | **wrong before any landing** |

The last two were wrong when the brief was written: `gaze_policy.py` was
untouched by 227, 229 and 225. And the cadence BANDS are in `rows.py:559-560`,
not in `moment.py` as the brief states — only the function is there.

`bid.py:118,123-124` reproduces exactly, so the double lock is real: the aside
had no caller, and the rung-0 glance that could have stood in is refused
outright while the policy is already `follow`.

---

## 3. What was built, and why the shape was forced

**An aside is a TIMED STATE INSIDE ONE `Follow`, never a policy swap.** The
brief says so; the reason is stronger than the brief gives. `set` reassigns the
glance/orient return target, bumps the boot-wide `changes`, and routes through
`_adopted_face_yaw` — the repair for Ryan's *"the robot's head has started
making large fast movements randomly"*, where moving the slew's idea of the
head to `last_face_yaw` on the wrong transition produced a teleport executed in
ONE frame at ~86 deg/s, 2.5× this module's declared slew. An aside every
15-40 s would re-enter that path several times a minute, on exactly its
`last_face_yaw`-is-fresh-and-far precondition.

**The cadence arrives through a READER SEAM, and that was forced four times
over.** The brief offered "passed beside the policy on each `set`" or "a seam
the worker names" as alternatives. They are not alternatives:

1. **The import is a cycle.** `social/moment.py:62` already imports from
   `body/gaze_policy.py`, so the driver cannot import `glance_aside_period_s`.
2. **Values passed at `set` go stale.** `set` fires only on a policy CHANGE and
   an aside fires repeatedly inside one `Follow`, so `f` would freeze while it
   decays on a 407 s half-life — and step 2's speaking clause could never fire,
   a knob wired to a constant.
3. **Construction order.** `Moment` is built at `app.py:2719`, the relay at
   `:2586`. A constructor argument could not have dereferenced it; a late-bound
   reader can, and does.
4. **The rest factor must be the DRIVER's.** It already computed
   `rest_factor(depth)` this tick, and the cadence and the slew that executes
   it must scale by the same number or the aside stretches while the head does
   not. The seam takes it as an argument.

This is the second time in one day a brief offered import-or-inject as
equivalent when the import was impossible (230's `room_sight` leaf was the
first). Held at two rather than put to the planning session as a pattern; the
cheap guard either way is one `grep -n "^from"` before the sentence is drafted.

**One synthetic target per aside, by construction.** The drawn dwell is kept
and handed to `_explore_step` as a degenerate band, so `_next_goal_at` lands
exactly at `_aside_until` and the dwell-expiry check — which runs first — ends
the aside instead of redrawing. Section 0 item 1 is why this is not left to
luck.

**The bearing is the `Away` machinery**: `coldest(exclude=...)` with his own
last bearing excluded, and only when it is HIS (`Follow(None)` has no
particular person to avoid). Measured clearance 38.0 deg against
`AWAY_CLEAR_DEG` 35.0 across 41 asides.

**Step 2: while HE speaks a due aside is DEFERRED, not dropped.** Re-drawing
would mean the more he talks the less the robot ever looks away, which inverts
the design's own reason. Driven: he speaks 15.0-25.0 s, the aside was due at
18.8 s, it fired at **25.0 s**. The instrument is `his_turn_live`, task 227
step 1's own function, reused rather than retyped.

**Counted boot-wide on `DriverCounts`**, never on the policy instance, so
210's per-instance `glances`/`glances_refused` are untouched.

**The row**: one `social.gaze_policy` of kind `aside` with its dwell and
bearing, numbers only — what the head did, never who it looked away from. It
goes through a NEW `on_aside` callback because an aside is deliberately not a
policy change and cannot ride `on_change`, and it fires AFTER the step so the
row carries the bearing actually chosen rather than the one about to be.

### 3.1 Five distinguishable zeros

`asides 0` alone cannot say why, and one of the reasons is reachable in
production: the cadence reads `f` off `self.social_moment`, which `app.py`
builds only under `BRAIN_SOCIAL_MOMENT`. With that knob off the asides vanish
and the robot is back to staring with nothing saying so — the
fail-open-below-ERROR family, five instances in CLAUDE.md.

```
knob off / no seam   asides=0 unwired=600 no_band=0   err=0    sum=600 (ticks=600)
band says none       asides=0 unwired=0   no_band=600 err=0    sum=600
band throws          asides=0 unwired=0   no_band=0   err=600  sum=600
he is speaking       asides=0 ... asides_deferred high
wired and working    asides=2 unwired=0   no_band=0   err=0    sum=0
```

The refusals are mutually exclusive and sum to the tick count. And the backoff
(`ASIDE_RECHECK_S` 2.0, under a third of the shortest band's 6 s floor) throttles
the QUESTION without shrinking the SYMPTOM: `asides_no_band` still counts ticks
without a cadence, not enquiries.

---

## 4. Tests

`tests/rules/test_gaze_aside.py`, **17 arms, all passing**. The no-consumer pin
is FLIPPED to `test_STAGE_3_THE_PERIODIC_ASIDE_NOW_HAS_ITS_PRODUCTION_CONSUMER`
and asserts the caller exists in `app.py` and does NOT exist in
`gaze_policy.py` — a hit there would mean somebody copied the bands past the
cycle.

**The flipped pin's own first cut was red for the fault its predecessor
recorded.** It asserted the name was absent from `gaze_policy.py` and matched
that module's COMMENTS explaining why it cannot import the cadence: the
grep-denominator-matches-the-docstring shape, committed inside the arm whose
own docstring describes the same shape two paragraphs up. It now matches calls
and imports, never mentions.

**Reverse-apply**: `test_THE_PRE_226_DRIVER_PASSES_EVERY_FRAME_AND_TAKES_NO_ASIDE`
drives the production class with its seams unwired — which IS the pre-226 path
— and asserts 600 of 600 frames passed with 0 asides and 0 withheld, the live
defect, then asserts the wired driver differs on the same fixture.

**And the real ordering was mutated out**: with `tick`'s `Follow` branch
deleted, **14 of 17 arms go red**, the three survivors being the ones that
assert no aside (resting, non-`Follow`, and the reverse-apply's own first
half). Restored and asserted byte-identical by sha256.

---

## 4.1 The receipt went RED first, and the whole tree is why

`gates226`'s first run: **1 failed, 9,643 passed**, `sum-of-exits 2`.
`tests/rules/test_body_gaze_relay.py::test_the_snapshot_key_set_is_pinned_in_both_directions`

```
policy.counts drifted: +['asides', 'asides_band_error', 'asides_deferred',
                         'asides_no_band', 'asides_unwired'] -[]
```

**Not a defect in 226, and not noise: the declared-surface pin doing its job.**
`GazeRelay.snapshot()` nests `policy.counts` on `/health`, so a counter added
to `DriverCounts` becomes a published key, and that key set is pinned EQUAL --
the same bargain `HEALTH_WRITES` takes for `/health`'s top level. Five new
counters, five undeclared keys, one red.

**Every targeted run was green.** `test_gaze_aside.py` 17 passed, and the four
suites I ran together before committing were 115 passed. The pin lives in a
file 226 does not touch and had no reason to be in my selection. This is
exactly the 2026-09-18 rule earned at the cost of four hours and a degraded
recall path: *a publish is preceded by the whole tree's tests, never only the
changed module's*, and a required field added to a shared type is followed by
a grep for every construction site. A counter added to a dataclass that a
`/health` surface nests is the same shape as a field added to a shared type.

Fixed by declaring the five, with the note that `asides` is the event and the
other four are why one did not happen. The cost was one 9.5-minute LIGHT
receipt, which is the cheap end of this fault -- it is the same shape that cost
a 58-minute FULL receipt on 2026-10-16.

## 5. Owed

* **Step 4, the publish read — gx10-1's**, at its next gated brain restart:
  the first `aside` row, asides per minute over ten minutes against the band's
  expectation, the relay's `passed` dipping per dwell, and the pose row's `who`
  set share falling toward the band's fraction. Counts with queries.
* **`BRAIN_SOCIAL_MOMENT`'s live value, read from the running child's environ**
  and not from memory or a default (the 2026-09-23 rule: three agents carried
  "both knobs are off today" about knobs that had been on through three
  restarts). If it is off, 226 is correct and inert, and `asides_unwired` will
  say so rather than the robot going quiet about it.
* **The unnamed-`Follow` branch is UNMEASURED, by exposure.** On post-224 code
  a `Follow` on an unnamed person carries `anon:`/`tr:` and `frame_who` passes
  it straight through, so the branch is observable in principle — but the Pi
  has been off since 03:47:52Z and 224's keyed frames have never run. Not a
  namespace problem: an earlier reading of mine blamed a `track:`/`tr:`
  mismatch and was wrong, withdrawn the same day.
* **If an aside's only witness is a `social.gaze_policy` row, a store-side
  outage makes a working aside and an absent one identical** (gx10-1's own
  instrument hit that shape on 2026-10-19). The five counters are the
  in-process witness that does not depend on the store.
