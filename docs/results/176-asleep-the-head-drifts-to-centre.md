# Results 176: asleep, the head drifts to a centred sleep pose

Box gx10-1. Built 2026-10-14 17:0x-18:0xZ. Serves `docs/architecture/personality.md`
section **3.1**. Ruled by Ryan, RYAN-DECISIONS 68, verbatim: *"68: no, it should
drift into a sleep pose with head centered."*

## 1. What was wrong, and the half the brief did not name

`gaze_policy.py`'s resting stop covered `(Explore, Away, Orient)` only, so
`Follow` and `Glance` fell through to the tracking branches by the deliberate
2026-10-02 carve-out. `tick` now reads **`if resting:`** — the bare predicate,
not a widened isinstance tuple, because a tuple must list every member of
`Policy` and goes stale in silence when a class is added, while `resting` is the
predicate the rule is written in and the same boolean the quiet doors and the
eyes already use.

**AND THE STOP HAD TO GO INTO `on_frame` AS WELL — for `Follow`/`Glance` it
lives ONLY there.** A face-passing policy pushes no synthetic target; it returns
perception's own frame from `on_frame`. So a resting stop in `tick` alone
silences nothing: the head keeps tracking at perception's arrival rate with the
eyes off. This is not in the brief's five steps and the fix is incomplete
without it. Holds are untouched (`is_hold` returns first).

**`_asleep` HELD RATHER THAN DRIFTED.** Its docstring was "push nothing, move
nothing. Always None." Widening the stop alone would therefore have frozen the
head wherever the last face was — which is the 27.449 s frozen stare Ryan
reported on 2026-10-13. A stop that looks like a freeze is the fault, not the
fix.

## 2. The drift

`SLEEP_DRIFT_S = 6.0` (`:192`, beside `CHECKIN_DWELL_S`/`EXPLORE_PERIOD_S`) and
`SLEEP_SLEW_DEG_PER_S = YAW_MAX_DEG / SLEEP_DRIFT_S` = **10.0 deg/s** (`:195`),
derived so the two cannot disagree. 6.0 s over the 60 deg reach completes the
drift from anywhere the head can be inside one period, and 10.0 is **slower**
than `SLEW_DEG_PER_S` (17.5): a head falling asleep must not move faster than
the same head watching the room, which is Ryan's 2026-10-02 halving.

**The rate is passed EXPLICITLY** on a new `rate=` kwarg, because
`_step_and_push`'s default is `SLEW_DEG_PER_S * factor` and `factor` is
`1 - depth` ~ 0 at resting — taking the default would have given the drift a
rate of **zero** and frozen it exactly as before, silently.

The drift starts where the head is: on the resting edge only (a new
`_asleep_since` marker) it adopts the face bearing, then converges. Re-adopting
each tick would reset the drift to the face on every frame and never arrive.
Once arrived it is the old stop verbatim, and the body's 400 ms `SYNTH_TTL_MS`
releases the target so `RestingVoice` owns the doze pose.

## 3. THE REST PITCH: `SLEEP_PITCH_DEG = 0.0`, AND THIS CONTRADICTS THE BRIEFING I GAVE

I briefed the build to use **-5.0**, citing the body's wire rest pitch. **That
was wrong and the agent contradicted it with a measurement, which I then
re-verified myself** through the body's own functions:

| send `pitch_deg` | channel (rad) | commanded (rad) | `body.pose` reads back |
|---|---|---|---|
| **0.0** | -0.00000 (mechanical rest) | +0.08727 | **-5.000** |
| -5.0 | +0.08727 | +0.17453 | **-10.000** |
| 5.0 | -0.08727 | +0.00000 | -0.000 |

Head at channel rest with no voice pulling also reads **-5.000**. The offset
(`manager.py:147`, `HEAD_PITCH_OFFSET_RAD = radians(5.0)`) is applied on **one
side only**: `to_channels` does not subtract it, `commanded_pitch_rad` adds it.
So a gaze TARGET of `0.0` puts the head at rest, and the **-5.0 is the
READBACK**; sending -5.0 would command 5 deg BELOW rest — nodding into sleep
rather than centring.

**The lesson is mine:** a convention note is scoped to a DIRECTION. The record
I quoted is correct about reading `body.pose` and says nothing about writing a
target, and I used it for the second. The brain cannot import `body`, so the
constant carries the whole derivation in its comment with the counter-reading
spelled out. **One constant if Ryan wants it otherwise.**

## 4. Two findings that came out of the build

**4.1 THE PROMOTION RIG WAS BLIND IN ONE OF ITS FOUR ASSERTIONS, AND NOT THE
ONE DECISION 68 RESTS ON.** `test_social_gaze_promotion.py`'s `Rig` built
`ChainRig` first with nothing and passed `rest=self.rest` **only** to
`Moment(...)`, so the scalar reached the Moment and never the relay's
`GazePolicyDriver`, which therefore had `rest_read=None` — **awake by
construction**.

**I FIRST WROTE THAT AS "the measurement decision 68 was opened on was taken
off an awake driver", AND THAT OVERSTATES IT. gx10-2 read its own `Rig.__init__`
and narrowed it; the narrowing is correct and this is the corrected form:**

| assertion | read through | verdict |
|---|---|---|
| `asleep()` True, `rest_factor()` 0.0 | the **Moment**, which HAS the scalar | sound |
| `openness == "resting"`, `focus_of(RYAN_KEY) == 1.0` | the Moment | sound |
| **`policy == Follow(None)` asleep vs `Follow('id:Ryan')` awake** | the social layer's promotion, decided by the Moment and merely READ OFF the relay | **sound** |
| `one_frame(...)` passing, `counts == (before+1, before)` | the relay's driver, `rest_read=None` | **BLIND** |

**So decision 68's actual subject — asleep, the robot holds an UNTARGETED
follow — STANDS.** The Moment made that decision knowing it was asleep. What
does not stand is the clause after it, *"and his frames still reach the body"*,
which was measured on a driver that did not know the robot was asleep.

**And that clause is probably still TRUE and was certainly never TESTED**,
which is the distinction worth keeping. The carve-out at the old
`gaze_policy.py:730-742` says `Follow` and `Glance` are not scaled and not
silenced, so it PREDICTS the frames pass; the test cited that carve-out in its
own docstring and then asserted it against a driver with no rest input at all.
**A test that cannot distinguish "the carve-out holds" from "the driver has no
rest to apply" agrees with the carve-out without exercising it.**

That is why the half which was blind is exactly the half 176 changes. The rig
now wires the one scalar to both as `app.py` does and **asserts the wiring
before it asserts anything about frames** — without which the new test passes
either way, which is the same guard the old test needed and did not have. Ryan's
ruling is unaffected either way: he ruled what he wants the robot to do.

**4.2 `_present` CANNOT ANSWER "IS THE HEAD ON THE FACE".** The first cut
adopted the face bearing on the resting edge when `_present(at)` was true. A
driver **born resting** (a brain restart while the robot sleeps) renders
`Follow`, drops every frame, and so `_present` is true while the head has never
been sent anywhere — and a synthetic target 22 deg off centre went to the body:
a snap AWAY from the sleep pose followed by a slow return. Fixed with a
`last_sent_face_at` field set at the one place a face is returned, plus a
`_sent_a_face(at)` predicate, and pinned by the promotion test asserting
`last_sent_face_at is None` **and** `abs(last_face_yaw) > 1.0` — the second
assertion being what makes the first mean anything.

## 5. A DEVIATION FROM THE BRIEF, RECORDED

Step 2 asked the wake to "resume from the face's last known yaw the way the
check-in branch already does". **`_on_wake` deliberately does NOT assign
`self.yaw = last_face_yaw`.** The check-in may, because during a check-in the
head *was* on the face; after a sleep drift the head is at centre and
`self.yaw == 0.0` is the true reading. Assigning the face bearing would
teleport the slew's idea of the head onto a bearing it is nowhere near — the
2026-10-06 fault `_adopted_face_yaw` exists to close, re-armed on the wake
path. The resume happens by the only route `Follow`/`Glance` has: the
`on_frame` gate opens and perception's next frame passes verbatim, which is
what the acceptance asks for and what the wake test asserts.

(`_on_wake` is named so, not `_wake`, because `wake()` is the `RestScalar`'s own
method the head must never call — an existing test asserts that.)

## 6. Tests and the reverse-apply

`tests/rules/test_social_gaze_rest.py` (10 tests -> 13) and
`test_social_gaze_promotion.py`. Fixtures take the production path:
`awake_scalar()` then `decay_until(lambda s: s.resting)`, so `resting` comes
from the scalar's own `_recompute` with `w` **strictly below** `rest_at` and
never 171's boundary value; every bearing is synthesised; every helper takes an
**awake control arm** first, so a dropped frame reads as "sleep stopped it"
rather than "the policy drops everything". The drift test pins its arithmetic
as literals first (`SLEEP_SLEW_DEG_PER_S, DT == (10.0, 0.125)`, step 1.25 deg,
`FACE_YAW == 24.0`) so a constant change fails there instead of being followed.

One existing test **had to change**: `test_the_same_driver_stops_and_resumes…`
asserted `pushed == 0` for the whole resting window — which was the freeze. It
is split into a drift window (`pushed > 0`, last pushed yaw 0.0) and a 120 s
held window (`pushed == 0`). And the promotion test renamed from
`…_AND_FOLLOWS_NOBODY_BY_NAME` to `…_STOPS_TRACKING_ALTOGETHER`: its own
docstring had said *"If the ruling is the sleep pose, this test goes red and its
replacement asserts the pose"* — this is that replacement.

**Reverse-apply, each half separately, both RED:**
* **A**, the stop reverted and `on_frame`'s gate removed, drift kept: **4
  failed** — `a face passed to the body while the robot was asleep: 72 of 72
  frames`, and through the real chain `a face reached the body while the robot
  was asleep -- decision 68: (1, 0) (passed, dropped)`.
* **B**, `_asleep` reverted to the hold, widened stop kept: **3 failed** — `the
  head pushed nothing at all: a freeze, not a drift` and `the head froze on the
  resting edge instead of drifting to centre`.

A blanket revert of the whole file is reported as NOT an arm: it fails
collection on `ImportError: cannot import name 'SLEEP_DRIFT_S'`, which is not
an assertion and proves nothing behavioural.

## 7. A CROSSING, RECORDED AS A CROSSING

The build agent ran `pytest tests/rules` **twice without `-m "not live"`**, and
`tests/rules/test_context.py` and `test_enrolment_wake_replay.py` carry
`@pytest.mark.live`: they **POST to Tier A's `/tokenize` and GET `/v1/models`**.
My brief forbade calling the engine. The agent self-reported it before I asked;
it is recorded here as a crossing and not absorbed into the result.

**Assessed harm: none established.** `/tokenize` is a non-generating counting
endpoint — I had explicitly authorised exactly that call for a different agent
earlier the same day — and no generation, turn or tool call was triggered. The
artefacts are two 8 KB `bench/08/live/<ts>/` directories in the WORKTREE, which
is where those tests write by design (`tests/conftest.py:13-14,40`); the live
tree holds ~200 of them going back to 2026-09-06. No receipt was running on
this box.

**AND THE LARGER HALF IS MINE: THE BRIEF WAS SELF-CONTRADICTORY.** I wrote "DO
NOT CALL THE MODEL OR THE ENGINE … No POST anywhere" and, in the same brief,
"run the files you touch" — in a directory containing two tests that POST to the
engine by design, with **nothing deselecting the marker**
(`pyproject.toml:60`: `-m "not live"` skips them "without asking", i.e. only if
asked). Those two instructions cannot both be met, which is the fault CLAUDE.md
records from 2026-09-25, when a brief said both "only a committed green result
reaches the live tree" and "do not commit". **A brief's two rules are checked
against each other before it is sent**, and the agent was the one who noticed.
The repair for any future brief on this box: name the marker
(`-m "not live"`) in the command, rather than naming the prohibition and
leaving the selection to the agent.

## 8. The live read: FOUR TERMS CLOSED, THE DRIFT STILL PENDING

The step line reads the policy snapshot's `rest` block and `policy` kind, and
**the drift itself needs him in frame AND the robot asleep** — the fifth item on
that precondition. Derived prediction, to be checked rather than assumed:
`rest.resting: true`, `policy: follow`, `counts.asleep` climbing and
`counts.synthetic` **not** climbing once the drift has landed; and
`body.pose.pitch_deg` settling at the body's own doze pose (positive, chin-up,
~+25 via `RestingVoice`), **not** at -5.0, because the gaze target expires and
`RestingVoice` suppresses `AttentionVoice`.

**READ 2026-10-14, after the 22:31:52Z gated restart that put 176 on the robot.**
Four of those terms read as written, and one of them is the discriminator:

    /health body.policy : policy "follow", rest.resting true, rest.depth 1.0
                          counts: passed 0, dropped 117, asleep 393, synthetic 0
    reaching.verdict    : "withheld" -- "the POLICY is dropping them: the head
                          will not follow anybody"
    gates.asleep        : true
    body.pose (gateway) : 22:56:45.276Z moving=False pitch_deg=24.809 (chin-UP)
    body.rest (gateway) : 22:56:44.601Z resting=true depth=1.0

**`asleep: 393` under `policy: "follow"` could not have been produced by the old
code.** Before 176 the gate read `if resting and isinstance(policy, (Explore,
Away, Orient))` (`17fa525c:brain/src/brain/body/gaze_policy.py:741`); it now
reads `if resting:` at `:846`, and `counts.asleep` increments inside `_asleep`
at `:934`. `Follow` is not in that isinstance tuple, so a `follow` policy
reaching the sleep path is structurally impossible on the pre-176 tree. The
counter is therefore evidence and not merely a number that moved — which is the
property a live read needs and the one most easily assumed.

**TWO LIMITS, BOTH OF WHICH KEEP THIS SECTION OPEN.** First, `pitch_deg` is
identical to twelve decimal places at 22:31:57Z and 22:56:45Z, and 24.798 an
hour earlier: a static value cannot distinguish *driven to the doze pose* from
*left there*, so the reading is consistent with the prediction without being
evidence for it. Second, and more important, the doze pitch is `RestingVoice`'s
work — **176's own claim is about YAW going to centre from a face target**, and
with nobody in frame there is no face target to drift from. The stop half is
confirmed live; the drift half is not, and no reading taken on an empty room
can confirm it.

So: **the stop is LIVE and measured, the drift remains PENDING on him being in
frame.** Recording it this way rather than as "live read done" is the point —
four terms agreeing is exactly when a fifth gets waved through.
## 9. Stale citations this ruling creates

Three records quote the carve-out that is now gone, all citing
`gaze_policy.py:730-742`, which has moved and now says the opposite:
`docs/RYAN-DECISIONS.md:753`, `docs/results/171-asleep-means-no-initiative.md:332`,
`docs/HANDOFF-PLANNING-SESSION.md:43`. The handoff is the planning session's
file and is not touched here. `docs/tasks/176-…md:16` quotes it as history,
which is correct.
