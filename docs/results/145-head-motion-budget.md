# Results 145: the head's angular speed is bounded at the body

**Box:** gx10-1. **Worktree:** `/dev/shm/claude-gz145/wt`, branch
`task-145-motion-budget` off `fb5ea164`. **Brief:**
`docs/tasks/145-head-motion-budget.md`. **The incident:**
`docs/results/144-head-motion-incident.md`.

**SCOPE OF THIS PASS: the core, in a worktree, committed and not pushed.**
No wheel was built, nothing was deployed to the Pi, nothing was restarted,
and `BRAIN_GAZE_POLICY` is untouched and still 0. Items 2, 3 and 4 of the
brief are built. **Item 1 is not built, and the brief's own arithmetic is why**
— the designed cadences allow 19.75 move starts a minute and the storm ran at
19.3, at the ceiling and not above it, so a start-rate cap would not have
refused 2026-10-06. That arithmetic was re-checked and stands: 60/16 + 60/6 +
60/10 = 3.75 + 10 + 6 = 19.75.

## Ryan's question and the one-line answer

> "why would the head movement and speed not be throttled?" (2026-10-06 01:3xZ)

It was throttled. **The throttle lived entirely in the asker, and the asker
can be lied to about where the head is.** `gaze_policy.slew()` is the only
angular-velocity bound in the system and it computes from the slew's own
internal yaw, which `_enter` was teleporting to the last face bearing. The
body caught nothing, because the body's only velocity bound is a per-channel
`rate_limit` of 8.0 rad/s = 458 deg/s that a spring peaking at `A·ω/e` on a
head clamped to ±91.67° can never reach.

**There is now a bound in a place no caller can reach.**

## What was built

| item | state |
|---|---|
| 2, the angular-speed cap at the body | built, `body/src/body/motion/budget.py` |
| 3, the refusals as counters | built, `status.motion_detail.head_speed`, contract 3.10 |
| 4, the two-writer sequence test | built, red on the pre-cap body by reverse-apply |
| 1, the move-start cap | NOT built, deferred by the brief's own arithmetic |
| 5a, the commanded goal instrument | NOT built; refused here on privacy grounds, see below |

### The cap

`max(SLEW_DEG_PER_S, ORIENT_SLEW_DEG_PER_S) * HEADROOM`, **never the
product** — asserted over the module's AST, so a typed `61.250` fails the
test and the prose may still quote the number. The two brain constants are
spelled again on the body side under the `MOTION_DETAIL_REQUIRED` discipline
(the body does not import the brain) and a conformance test asserts the two
spellings equal; without it they are a copy, and a copy drifts silently —
which is exactly how a declared 35.0 came to be exceeded by 2.6x with no test
going red.

**HEADROOM = 1.75 → 61.25 deg/s → 1.069014 rad/s on head.yaw.**

### The headroom's reason, and its THREE pinned bounds

| bound | value | what it is |
|---|---|---|
| floor 1 | **1.0** | below it the cap refuses the orients the design intends: 60° at 35 deg/s is 1.714 s inside a 3.0 s `ORIENT_TTL_S` |
| floor 2 | **1.574** | the fastest CONTINUOUS-target path measured at the body — `curious`'s yaw pull at 55.10 deg/s. **This is the bound that chose 1.75** |
| ceiling | **2.606** | at or above it the cap passes 2026-10-06 as the LEDGER measured it (91.2 / 35.0) and does nothing |
| ceiling (instantaneous) | **4.125** | the same bound re-derived from the integrator (144.37 / 35.0). Looser, so the ledger's binds |

All three are pinned by `tests/body/motion/test_head_speed_budget.py` and
each is driven at a refusing value as well as a passing one. A single-value
pin would have gone green on a number nobody could re-derive.

### Every number here was measured, not assumed

Peak |head.yaw velocity| over the real integrator at 47 Hz, 2026-10-06:

| path | peak deg/s | capped? |
|---|---|---|
| gaze step 63° (the incident's shape) | **144.37** | yes |
| gaze step 60° (the design's reach) | 137.49 | yes |
| gaze ramp at 35 deg/s (orient as designed) | 33.95 | no, 1.80x margin |
| gaze ramp at 17.5 deg/s (idle slew as designed) | 17.05 | no |
| `EmotionVoice` `curious` | **55.10** | no, 11% margin |
| `EmotionVoice` `angry` / `thinking` | 14.64 / 12.54 | no |
| every other emotion spec | 0.00 | — |
| `LookVoice("left")` (40°) | **125.75** | **leased** |
| `ConfusedShakeVoice(α=1.0)` | **335.43** | **leased** |
| `DirectedTurnVoice(60°, 0.5 s ramp)` | **173.42** | yes |
| `DirectedTurnVoice(92°, 0.5 s ramp)` | 265.90 | yes |

## THE BRIEF'S LARGEST FACTUAL GAP, found by measuring

**Brief 145 derives the headroom's interval from `follow` alone and never
measured the body's own one-shot gestures. Two of them are above the TOP of
that entire interval**, so the brief's "anywhere strictly inside leaves the
legitimate case alone" is false for them: `LookVoice` at 125.75 deg/s is
2.1x the interval's ceiling and `ConfusedShakeVoice` at 335.43 is 5.5x.
Capping them would not slow them, it would delete them — a 1.8 Hz ±20°
shake needs ~230 deg/s to exist at all.

So those two hold a **lease**: `speed_cap_lease` names the channels a voice
is exempt on, the lease covers exactly the ticks the voice is alive, the
exempt voice runs **bit-for-bit as it did before the budget** (asserted on
both the peak and the landing position), and every lifted tick is counted as
`leased_ticks`. The lease is a checkable property and not a trusted writer: a
finite, self-terminating gesture with a fixed amplitude the wire cannot name.
`[LOOK:left]` picks one of five directions; it cannot pick a bearing.

**THE RESIDUAL, NAMED.** A lease moves those two paths' protection from a
speed cap to a START-RATE cap, which is item 1 and is deferred. A brain
storming `[LOOK:left]`/`[LOOK:right]` or `confused` would get 125 and 335
deg/s past this budget. It is written in `budget.py`, in the voice classes,
in the contract and here.

**`DirectedTurnVoice` is deliberately NOT leased** although it is the fastest
thing in the system, and the absence is asserted by a test. Its amplitude IS
a bearing the wire names (`look_at` with `kind != "person"` →
`look_yaw_with_hold`), the DoA input behind it has an open sign question
(brief 145 item 5c) and rose 35-fold before the disarm. It is exactly the
storming writer the budget exists for. **That is a real behaviour change on a
live wire path**, on a voice that has never turned a real head from this
package (`motion/consumer.py:62`).

## Face-following: UNCHANGED, and here is the check

The brief asks loudly whether the cap changes Ryan's "look at me". **It does
not, at any speed perception has ever reported.** `follow` at depth 0
produced 109.5 moves/h, mean 33.2°, **0 moves over 35 deg/s** (results 144),
and the cap is 61.25. The path was driven directly as well as argued: a gaze
ramp at either declared slew peaks at 17.05 and 33.95 deg/s and the budget's
`clamped_ticks` is **0** with `moving_ticks > 0` — the denominator asserted
before the verdict, so a blind instrument cannot report clean.

**The one caveat, and it is a unit caveat.** results 144's "0 over 35 deg/s"
is an AVERAGE (amplitude over `held_s` from the `body.pose` completion row);
this cap binds on the INSTANTANEOUS post-integration velocity, which on a
critically damped move is ~1.58x larger. A follow move whose ledger average
was 35 deg/s would peak near 55 instantaneous — still under 61.25, but with
11% rather than 75% of margin. **If a face-follow step is ever measured above
39 deg/s in the ledger, this cap will begin to touch face-following.** That
threshold is written here so the next reader does not have to derive it.

## Two downstream consumers see a LONGER window, not a different one

A capped move is not a smaller move; it is a longer one. Two gates on the
body read instantaneous channel speed with thresholds BELOW the cap, so both
still fire — they just stay fired for longer while a large head move is
stretched out:

* `touch.py:493`, `MAX_CMD_SPEED = 0.6` rad/s (34.4 deg/s): "any channel
  faster = the robot is moving itself". The cap is 1.069 rad/s, above it, so
  the touch gate still closes during a capped move — for longer. A tap landing
  during a big head turn is ignored for a somewhat longer stretch.
* `manager.py`'s motion self-noise report, `any(abs(ch.v) > 0.8 ...)`
  (45.8 deg/s). Same shape: still reported, reported for longer.

Neither is broken by the cap and neither needed changing. They are written
down because "the move got slower" and "the move got shorter" are different
facts, and a reader who assumes the second would expect these two to fire
less rather than more.

## Where it is enforced, and where I disagree with the brief

**`integrator.py`, after the `rate_limit` clamp and before the position
integration** — `body/src/body/motion/integrator.py:199-200` (the `if budget
is not None` block), with `rate_limit`'s own clamp immediately above at
`:187-192` and the lease collected at `:128` and `:134-136`. `rate_limit` and `stiffness_base` are untouched: this is a
distinct bound beside `rate_limit`, which is the SDK daemon's clamp mirrored
so the daemon's own clamp is not visible as a ratchet.

**Brief 145 says the bound goes "where the command enters the motion system".
I did not do that, and the reason is the brief's own item 4:** "A cap tested
per writer is two green tests and an unbounded head. The composition is the
subject." A cap at each writer's entry is a cap in each writer — the same
shape as the fault it exists to close, one layer down.

**Demonstrated, not argued.** `test_a_cap_at_each_writers_entry_is_satisfied_
while_the_head_exceeds_it` drives two writers whose targets NEVER move — each
one's entry rate is exactly zero, so any entry cap is satisfied with room to
spare — while the head reaches **352.94 deg/s**, because what moves is the
WEIGHT. `ForceBus.weighted_target` resolves two fixed targets through
changing weights, and an emotion onset IS a weight ramp.

`integrator.step` is the only place in `body/src/` that assigns `Channel.p`
or `Channel.v` (verified by grep over the whole package), which is what makes
"regardless of writer" a true statement rather than a hope.

**A MEASURED SURPRISE, recorded because I asserted the opposite first.** I
first wrote a test claiming the composition is faster than either writer
alone. It is not: driven through the manager at 60 goals a minute each, the
gaze writer alone peaked at **282.44** deg/s and the two together at
**261.94** — the emotion pull partly DAMPED the gaze step by dragging the
weighted target short of it. "Two writers are faster than one" is false. The
test was replaced with the true statement above.

## The counters, and what they may not say

On `status.motion_detail.head_speed` (contract 3.10, CHANGE-LOG 2026-10-06),
written once in `MotionHealth.detail()` so it reaches **both** the wire and
the shell's local `/status` from one place. It passes
`motion/consumer.py:32-38`'s own test — that file declined the `sfx` counters
because the frozen-contract procedure "is the right price for a health
surface that will outlive the slice ... the wrong price for a counter whose
entire purpose is to disappear" — because a head-motion budget's refusals do
not disappear: the budget is permanent, and the counters are how anyone ever
learns that a writer is storming. The full procedure was paid: schema, prose,
conformance tests in both directions, a CHANGE-LOG line.

`cap_deg_per_s`, `headroom`, `moving_ticks` (**the denominator**),
`clamped_ticks`, `clamped_moves` (**episodes, not ticks** — at 47 Hz a tick
count is not comparable with results 144's moves/h and this one is),
`leased_ticks`, `peak_refused_deg_per_s`, `last_reason`.

**PRIVACY.** Every field is a magnitude or a reason and none is a position.
`gaze_policy.describe()` refuses a person's bearing in its own row because "a
second copy in the ledger is a second place to wipe", and **a person's
bearing is their position**. A test asserts the schema's own property list
contains none of nineteen position spellings, so a future key is caught by
the suite rather than by a reader.

**Brief 145 item 5a — the commanded goal has no record — is NOT fixed here,
and that is a decision, not an omission.** The budget's enforcement point is
the one line that sees the commanded goal, the applied goal and the refusal
together, and it is therefore also the one line that could put a bearing on
the wire under a health field. It does not. The instrument item 5a wants
needs the goal/bearing distinction settled first, on the brain side.

**A bound cap is NOT a `motion` fault**, and that is the owner's call
recorded: `motion` is the one field a reader consults for "is the motion
system working", and a budget that is refusing is a budget that is working.
`fault` would make it indistinguishable from a dead tick — the three-valued
enum's own rule read backwards.

## The sequence test, and its red on the pre-cap body

`tests/body/motion/test_two_writer_sequence.py`. Two live writers — the
brain's gaze stream through `AttentionVoice`'s `camera_worker` seam and the
emotion path through `manager.queue_emotion` — each changing its goal **60
times a minute** (the stricter of the brief's two readings; 120 changes a
minute between them, 3.1x the measured storm from each of two writers at
once), over a 60 s window, 2820 ticks, through the real `MovementManager`
tick. The gaze writer alternates ±63°, which reproduces results 144's worked
example once a second and the 126° reversal the alternating policy entries
produced.

**With the budget:** peak **61.25 deg/s** exactly, **0 of 2820 ticks** over
the cap, 1812 clamped ticks in **64 episodes**, `peak_refused` 206.5 deg/s.
Both writers' change counts asserted at 60 before the verdict.

**RED ON THE PRE-CAP BODY, by reverse-applying the source.** The two
enforcement hunks were cut out of the diff into `enforcement.patch` and
`git apply -R`'d into a copy of `body/` in the scratchpad; `body.__file__`
and `body.motion.integrator.__file__` were asserted to resolve inside that
copy and `budget.apply` asserted absent from it before anything ran. Seven
tests went red. Verbatim:

```
>       assert r["over_cap_ticks"] == 0, (
E       AssertionError: head.yaw exceeded the 61.25 deg/s cap on 1143 of 2820 ticks; peak 261.94 deg/s at t=34.04s
E       assert 1143 == 0
```

```
>       assert bounded <= bud.HEAD_YAW_CAP_DEG_PER_S + 1e-9
E       assert 352.94112128908887 <= (61.25 + 1e-09)
E        +  where 61.25 = bud.HEAD_YAW_CAP_DEG_PER_S
```

```
FAILED tests/body/motion/test_two_writer_sequence.py::test_two_writers_at_sixty_goals_a_minute_each_stay_inside_the_cap
FAILED tests/body/motion/test_two_writer_sequence.py::test_a_cap_at_each_writers_entry_is_satisfied_while_the_head_exceeds_it
FAILED tests/body/motion/test_head_speed_budget.py::test_the_incident_is_refused_by_the_budget
FAILED tests/body/motion/test_head_speed_budget.py::test_the_designed_slews_pass_the_budget_untouched
FAILED tests/body/motion/test_head_speed_budget.py::test_a_leased_gesture_runs_exactly_as_it_did_before_the_budget
FAILED tests/body/motion/test_head_speed_budget.py::test_the_lease_dies_with_the_voice_and_the_cap_comes_straight_back
FAILED tests/body/motion/test_head_speed_budget.py::test_the_directed_turn_is_capped_and_holds_no_lease
```

The defect is reproduced, not a mutant caught: the fix was never edited.

## A THIRD UNIT TRAP, in a field name

`peak_refused_deg_per_s` is **what the cap was ASKED for**, not what the head
would have reached without one: the cap acts on every tick, so the velocity
never accumulates to its unbounded peak. The same 2026-10-06 step reads
**144.4** deg/s (unbounded trajectory), **106.7** (single-tick offer against
a holding cap) and **91.2** (the ledger's amplitude over `held_s`) in three
honest instruments. I wrote the test asserting 144.4 and it failed at 106.7;
the field is spelled "refused" rather than "peak" for that reason, and the
contract's prose carries all three numbers so a reader cannot mix them
silently. This is the label-is-not-the-arithmetic family in a field name.

## The four gates, and the one red one accounted for

| gate | exit | instrument |
|---|---|---|
| `make lint` | **0** | `All checks passed!`; shadow-lint 554 files clean |
| `make test` | **0** | 7870 passed, 22 skipped, 1 xfailed; anchored `^FAILED ` count **0**. Replay gate alone: 2 passed, 1 skipped |
| `make test-orders` | **0** | three seeds (310968566, 329137795, 1093302878), each collecting **7894 tests in 280 files** against the unshuffled baseline's 7894/280, 7870 passed each; anchored `^FAILED ` count **0** |
| `make test-clock` | **2** | +30: `1 CALENDAR FINDING(S)`. +180: `OK: the 5 known artefacts and nothing else`. +400: `OK: the 5 known artefacts and nothing else` |

A pytest census of 0 was taken before each gate, from a `/proc` walk that
excludes self by PID and prints every match with its ppid. The four `.pth`
sha256 prefixes were `ecf7a632328ca39b` / `74a52cf07e20ad19` /
`30109e33ee9b1501` / `52d413a589a5e3b7` before and after every gate.

### THE CLOCK GATE'S ONE FINDING IS NOT A CALENDAR FINDING, AND THE TOOL'S OWN STRUCTURE SAYS SO

The finding at +30 days is
`tests/contract/test_model_gateway.py::test_an_abort_and_a_deferral_together_still_drops_the_deferral`,
failing `DID NOT RAISE AmbientAborted` at `tests/contract/test_model_gateway.py:1315`.

**THE CLOCK ONLY WALKS FORWARD.** A literal the clock has walked past at +30
days is still past at +180 and +400, and both of those offsets came back
clean with exactly the five known artefacts. So this cannot be a literal the
clock has walked past, and
`tools/pytest_clock_shift.py`'s label — "a literal the clock has walked past"
— is wrong for this one. **It is an intermittent**, in the model gateway's
ambient-abort race (`response_delay_s = 5.0`, a `_wait_for`, and an abort
expected to raise), in a subsystem this change does not touch.

Measured rather than asserted, five ways:

| run | tree | clock | result |
|---|---|---|---|
| `make test` | this worktree | real | green (7870 passed) |
| three shuffled orders | this worktree | real | green x3 (7870 passed each) |
| whole `test_model_gateway.py` x3 | this worktree | +30 | green x3, 0 anchored FAILED |
| the one test x5 | **pristine `fb5ea164`** | +30 | green x5 |
| whole `test_model_gateway.py` | **pristine `fb5ea164`** | +30 | green |
| **whole suite** (the direct control) | **pristine `fb5ea164`** | +30 | `OK: the 5 known artefacts and nothing else` |
| **whole suite, re-run a** | this worktree | +30 | `OK: the 5 known artefacts and nothing else` |
| **whole suite, re-run b** | this worktree | +30 | `OK: the 5 known artefacts and nothing else` |

**ONE OCCURRENCE IN THREE WHOLE-SUITE RUNS AT +30 ON THIS TREE, zero in one
on pristine, zero in four at the real clock.** Both re-runs were taken on this
tree with the change in place, both printed
`tools/pytest_clock_shift.py --check`'s own verdict line
`OK: the 5 known artefacts and nothing else` with exit 0, and the pristine
control printed the same. The verdict line is the instrument, not an anchored
`^FAILED ` count, which reads 5 both when the five artefacts fail and when
five others do — the Makefile says so in as many words and I used the tool.

**So the clock gate's red is a known-shape intermittent, reproduced zero
times out of three retries, in a subsystem this change does not touch. I am
reporting it rather than re-running until green and calling the gate clean:
the gate exited 2 and that is what the record says.** What the retries
establish is that it is not the change, not a calendar literal, and not
repeatable. Its proper home is task 97's intermittent list, not this one.

**AND A HAZARD WORTH NAMING, found while reading the evidence.**
`make test-clock` writes `/tmp/test-clock.$d.log` — a FIXED path, shared by
every worktree and every session on this box. When I first read the three
logs, `/tmp/test-clock.400.log` was already populated and timestamped
**03:02:41Z**, over an hour before my run started and long before my run
reached +400. Reading it as mine would have produced a confident verdict about
a run that had not happened yet. Two concurrent `make test-clock` invocations
on this box silently overwrite each other's evidence. The per-offset log's
mtime is the only thing that catches it, and I only checked because the brief
told me to print the denominator before the verdict.

## The version

**0.8.7 → 0.8.8**, in all four places: `body/pyproject.toml`,
`body/src/body/__init__.py`'s header and `__version__`,
`tests/test_import_smoke.py`'s `VERSIONS` map, and `uv.lock` (regenerated
with `uv lock --offline`, body v0.8.7 → v0.8.8). **Why bump:** this changes
what the robot's head does and adds a field to a frozen contract. The wheel
built from this commit must be distinguishable from 0.8.7 by `pip show body`
on the Pi, which is the deploy's own check.

## UNTESTED RULES: what this has NOT been seen to do

**A rule that cannot be exercised yet is recorded as untested, not as
implemented** (CLAUDE.md). gx10-2 asked for this section by name, and the
precedent is the arrival wake: a docstring saying "never fires on this slice" is
what made that fault an hour's find instead of a week's.

1. **THE CAP IS ON ORIGIN AND INERT.** It is enforced in `body/`, which runs on
   the Pi, and the Pi is still on **body 0.8.7**. Nothing in this commit has
   bounded a single real head movement. **The first session to deploy the 0.8.8
   wheel is the FIRST TO EXERCISE IT**, and everything below is a prediction
   until that deploy's step line reads otherwise.
2. **THE LEASE'S COUNTER HAS NO READER YET, which is why the wheel is held.**
   `leased_ticks` is written (`budget.py:305`), carried (`health.py:360`,
   `frames.py`), and parsed (`v2.py:1076`) — and read by NOBODY: the brain's
   `/health` body block has 12 keys and `motion_detail` is not among them, there
   are **0** consumers of `motion_detail` in `brain/src` outside the parser, and
   **0** renderers in the console. Measured 2026-10-06 ~05:2xZ with those
   denominators. **The exemption's whole justification is that the hole is
   counted; until a reader exists it is just a hole**, which is why the deploy
   waits for the `/health` surface rather than following this commit.
3. **The three bounds and the `HEADROOM` choice are measured at the integrator in
   a test rig, not on the robot.** `curious`'s 55.10 deg/s — the floor that chose
   1.75 — is a rig figure; the first live reading of it comes from the deploy.
4. **The contract's `..._intact_or_is_absent` arm cannot fail when the writer
   stops** (gx10-2's catch). It was written while the field was optional and is
   now the pin behind a load-bearing field, so its "absent" arm passes for ever
   the day `budget.py:305` stops writing. **The split lands with the `/health`
   surface, using the version as the discriminator: absent is honest for a Pi on
   an older body; absent WHILE `pip show body` reports 0.8.8 is a fault.**
5. **`DirectedTurnVoice` is now capped and that is a live behaviour change, not a
   guard** — unexercised, because the DoA-driven turn behind it only fires with
   `BRAIN_GAZE_POLICY=1`, which is 0 since 01:11:43Z.

## THE CLOCK GATE, CORRECTED: the leg I led with was the weaker one

Section "THE CLOCK GATE'S ONE FINDING IS NOT A CALENDAR FINDING" above argues
from the sweep's structure — the clock only walks forward, so a literal passed at
+30 is still passed at +180. **That holds only for a PAST literal under a
monotone predicate and it is NOT general**, and this repo records both shapes
that break it (gx10-2's correction, 2026-10-06 ~05:3xZ):

* **a FUTURE-dated fixture**: at +30 the clock reaches the stamp and something
  goes stale (red); at +180 the stamp is far behind and a different branch is
  taken that passes. CLAUDE.md records eight future wall bases due red on
  2027-01-29, and a 2027 literal that made every frame read not-yet-stale.
* **a ZONE-dependent offset**: +30, +180 and +400 land in different DST states,
  and `America/Vancouver` has had no transition since 2026-03-08 (the tzdata
  2026c finding) — a shape this project has already paid for once.

**The leg that carries it is the traceback, not the pattern:** the failing
assertion is `DID NOT RAISE AmbientAborted` in the ambient-abort race, a path
this change does not touch, and "CALENDAR FINDING" is the sweep's own phrasing
for any red it did not expect, with the attribution checked against the
unshifted run. **Read the traceback, not the offset pattern.**

**AND THE UNION RECEIPT ANSWERED IT: `make test-clock` EXIT=0, "OK: the 5 known
artefacts and nothing else" at +30, +180 AND +400.** It did not reproduce.

**THE POWER LINE, so this does not read as cleared: that is 8 clean
observations.** At a true rate of 1 in 20, eight clean runs are the expected
outcome about **66%** of the time; at 1 in 50, about **85%**. **Eight does not
distinguish "fixed" from "fires every twentieth run."** The same arithmetic
CLAUDE.md spells out for the 0.4% case (30 solo runs see one failure 11% of the
time; 750 for 95%). It goes to task 97's intermittent list with the 8 and this
arithmetic beside it, **not as an absence**.

## Not in scope, carried forward

* **Item 1, the move-start cap.** Deferred by the brief's arithmetic, which
  was re-derived and stands. The lease makes it more wanted than before, not
  less: it is now the only protection the two leased gestures have.
* **The DoA sign (5c).** Untouched. The known-bearing measurement is the gate
  and has not been taken. `DirectedTurnVoice` being capped does not fix it:
  a reflex that can only aim positive of where the head already is still
  aims the wrong way, just slower.
* **`AGREE_DEG`'s width (5d), `glance_aside_period_s`'s missing writer
  (5e).** Named, unchanged.
* **Re-arming `BRAIN_GAZE_POLICY`.** Still 0. This budget is not a licence to
  re-arm: the brief's condition is the teleport fix AND the 35-fold
  sound-bearing rate being understood, and only the first is done.
* **head.pitch, head.roll and body_yaw are unbudgeted.** There is no declared
  angular slew for any of them anywhere in either package, and a cap invented
  for a channel nobody has measured is a number waiting through a green
  receipt. Asserted as a fact (`test_an_unbudgeted_channel_is_not_capped`)
  rather than left implied.

---

## DEPLOYED 2026-10-08 06:26:55Z — body 0.8.8 is ON THE ROBOT and the budget is ARMED

Run from gx10-1 by `~/bench-archive/body088-20261006/deploy.sh` with `DRY_RUN=0`.
Ryan's standing authorisation covers it ("I authorize any and all deploys to the
robot", "go ahead with any resets without waiting for my confirmation").

### Preconditions, all read before anything was written

| precondition | reading |
|---|---|
| wheel built from a **receipted** tree | `body/` subtree at `1a5073e1` is **byte-identical** to the gated tree `c63485d9`; 0 `body/` files changed since |
| rollback artefact **exists** | `/tmp/body-0.8.7-py3-none-any.whl` on the Pi, 471,673 B — so §7's way back is real, not theoretical |
| daemon reports the right app | `{"info":{"name":"body"},"state":"running"}` **before** the stop |
| disk headroom | **56% used, 5.9 G free** — the script's "~91% full" premise is **dated**; `--no-deps` stays right for other reasons |

### The deploy

`uv build` → `body-0.8.8-py3-none-any.whl`; scp; `pip install --force-reinstall
--no-deps` (uninstalled 0.8.7, installed 0.8.8); stop confirmed `null` **between**
the two calls, per task 38 window 5; `start-app/body` → `starting` → `running`.

### The budget is armed, read from the brain's own `motion_detail`

| counter | before | after |
|---|---|---|
| `app_version` | `0.8.7` | **`0.8.8`** |
| `head_speed_expected` | `False` | **`True`** |
| `head_speed` block | **absent** | present |
| `cap_deg_per_s` | — | **61.25** = `max(17.5, 35.0) × 1.75`, exactly as predicted |
| `head_speed_frames` | 0 | 6 and climbing (`head_speed_age_s` 2.286) |
| `head_speed_missing` | `False` | `False` |
| camera | — | 3 fetches: 200 / 178,227 B, 200 / 176,364 B, 200 / 176,104 B, **all three sha256 different** |

`head_speed_expected False` before the deploy was the instrument being honest: it
declines to expect counters the running app predates. That is the shape every reader
in this project should have.

### WHAT IS NOT YET EVIDENCE — the denominator is zero

`moving_ticks` is **0**, and the script's own note is the right rule: *"0 here makes
the rest meaningless."* So `clamped_ticks 0`, `clamped_moves 0`, `leased_ticks 0`,
`head_speed_refused 0`, `peak_refused_deg_per_s 0.0` and `last_refusal None` are
**not** a clean bill — the head has not moved since the deploy, because
`BRAIN_GAZE_POLICY` and `BRAIN_SOCIAL_MOMENT` are both still **0** (task 146's
re-arm has not happened). The first real reading of this budget comes with the
re-arm, not with this deploy.

### TWO FAULTS IN THE DEPLOY SCRIPT'S OWN CHECKS, found by running it

Both would have been reported as deploy failures by a reader who trusted the step.
The script uses `set -uo pipefail` **without `-e`**, so neither aborted it.

1. **`camera http=000`.** The camera was fetched **0–2 s after the app started**,
   before its server had bound. Re-read at 06:27:28Z it is plainly live (three
   differing frames above). *The check needs a wait-and-retry, not a single
   immediate fetch; as written it reports a healthy camera as dead.*
2. **`curl .../api/status` → `{"detail":"Not Found"}`.** **`/api/status` is not a
   route on the daemon** (404, confirmed alongside `/status` 404 and
   `/api/robot/status` 404; `/api/apps/current-app-status` is 200). So the step
   that exists to read the lease counters **read nothing**, and its four-counter
   block never ran. This is the same family as `/api/apps/list-apps` not being a
   route: a route named from expectation rather than from the daemon.
   **The counters live on the brain's `/health` → `body.motion_detail`**, which is
   where the table above was read, and that is the canonical reader.

Both are in a script under `~/bench-archive/`, untracked — so this record is the
only place they are written down. Fixing them belongs with whoever next tracks that
script.

### THE READER FIXED, AND THE HOLE NOW ACTUALLY READ — 06:3xZ, before 146's flip

gx10-2's objection, which is the right one and sharper than "a script bug": the
argument that makes `speed_cap_lease` acceptable at all is **"the hole is
counted"** — and a counter nobody reads does not make that true. As of the deploy
the hole was counted and **still unread**, which is the exact state the `/health`
ruling existed to end.

Both checks in `~/bench-archive/body088-20261006/deploy.sh` step 6 are fixed, and
**both now assert and exit** rather than printing past a failure. The script keeps
`-uo pipefail` **without `-e`** deliberately, so that one failed gate does not
abandon the rest — which means any check that should stop the run has to say so
itself, or the step line is prose rather than a gate.

1. **The lease read now goes to the canonical reader.** Was
   `http://192.168.88.2:8000/api/status` — not a route. Now the brain's
   `http://127.0.0.1:18792/health` → `body.motion_detail`. It prints the six
   counters, **fails** when `head_speed` is absent while the robot reports the
   version that introduces it (the contract's optional arm is for a Pi on an
   *older* body, and that is not this), notes when `cap_deg_per_s` disagrees with
   the `max(17.5, 35.0) × 1.75` prediction, and prints the zero-denominator
   warning when `moving_ticks` is 0.
2. **The camera check is a bounded retry** (ceiling 30 s) printing **code AND
   bytes** per attempt, then liveness by **two differing sha256** 3 s apart — and
   exits non-zero on either failure. Presence is a 200; liveness is two different
   frames.

**The first real reading, taken with the script's own extracted code against live
`/health`:**

```
       app_version          0.8.8   (expected 0.8.8)
       head_speed_expected  True
       head_speed_frames    89
       cap_deg_per_s          61.25
       moving_ticks           0
       clamped_ticks          0
       clamped_moves          0
       leased_ticks           0
       peak_refused_deg_per_s 0.0
  THE DENOMINATOR IS ZERO: moving_ticks is 0, so clamped_moves, leased_ticks and
  the refusals below it are MEANINGLESS, not clean. The head has not moved yet.
```

`head_speed_frames` 6 → **89** over those minutes is the positive reading: the
body is publishing the block on its own cadence. Camera at the same moment:
200 / 245,233 B, two fetches 3 s apart with differing sha256.

**One more fault of mine inside this fix.** To prove the reader was the script's
own code I extracted it with `awk` — and got **0 lines**, whose sha256 was
`e3b0c442…`, **the empty-input hash**, which I had quoted as that exact signature
two sections earlier. Running an empty file exits 0, so my step line read
*"reader exit: 0 — the counters were read"* **above an output that contained
nothing at all.** Re-extracted with a line-marker parser: 31 lines,
sha `9a9d9be3…`, and the reading above is that code's output. *An exit code from
an empty instrument is the cheapest false pass there is, and printing the
empty-input hash beside it is what caught it.*
