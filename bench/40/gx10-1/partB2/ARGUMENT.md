# Task 40 Part B2 item 1 — the argument, written before the numbers

**Written 2026-09-17T07:47:10Z, gx10-1, before any line of `gaze.jsonl` was
read into a statistic.** Nothing below was edited after the measurements ran;
the measurements are in `stillness.py` and `RESULTS.txt` beside this file.
If a number here disagrees with one there, this file is the one that was
wrong first, and that is the point of writing it first.

## 1. What the gate is for, and which way it should fail

`BodyFollow` decides one thing: *has the person settled somewhere, or did
the head merely twitch?* The output is a body turn — slow (body_yaw is
mass 2, k 8), visible, and **sticky**: firing sets `target_rad` and clears
the window, so the body stays there until a new consensus forms.

The two errors are not symmetric.

* A **false fire** turns the whole robot toward a place the person is not,
  and leaves it there. It is visible, it is wrong, and it costs a second
  consensus to undo.
* A **missed fire** leaves the body behind a person who has settled. It is
  visible, but it is self-correcting: the very next window that passes
  fires, and the head is already pointing correctly the whole time
  (body-follow does not move the gaze, it moves the body underneath it).

**A gate with this cost matrix should be biased toward missing.** That is
the prior I bring to the three shapes, and it is why "widen it" needs to
clear a higher bar than "leave it".

## 2. The premise needs one correction before it can be tested

The brief says the test is applied to the head DEMAND. Read at the source,
it is applied to `MovementManager.get_commanded_head_yaw`, which is
`channels[CH_HEAD_YAW].p` (`manager.py:1111`) — the **position of a
critically damped spring-mass channel** (m 1, k 36, rest_weight 0.04,
rate_limit 8 rad/s) chasing the gaze voice's target at weight 1.5.

So **a filter is already in the path.** Its effective ω is
`sqrt(36·(1.5+0.04)/1) ≈ 7.45 rad/s`, i.e. a ~1.2 Hz second-order
low-pass sitting between the tracker and the gate. Shape 1 — "apply the
test to a filtered demand" — may therefore be proposing to add a filter
downstream of a filter. Whether that buys anything is a measurement, not
an opinion, and it is one of the measurements below.

(The one thing in that path that works the other way: `GazeVoice`
subtracts `LATENCY_COMP_S · ch.v` from the yaw target — a derivative term,
which *amplifies* high-frequency content. It is in the simulation.)

## 3. The decomposition that decides everything

The demand carries two kinds of noise and they behave oppositely under
every filter:

* **(a) per-frame jitter** — bbox wobble at 8 Hz, small, zero-mean,
  high-frequency. The existing spring attenuates content at 8 Hz by
  roughly `(7.45/50)² ≈ 2%`. A median filter would take out what little
  survives.
* **(b) step-like identity churn** — the tracker loses one stationary man
  and re-acquires him with a different box or a different `track_id` (57
  acquisitions, 21 releases, 9 track ids, 10 id switches in G.2). These are
  **steps of tens of degrees at second timescales**. The spring follows a
  step within ~0.4 s, so a step arrives at the gate essentially intact. A
  median over the hold *also* passes a sustained step — it only delays it
  by half the filter's length. **No causal filter removes a step; it can
  only postpone it.**

**This is the hinge of the whole decision:**

> If the wander that breaks the gate while Ryan is demonstrably still is
> **(a)**, then shape 1 is a real fix and shape 2 is a fudge.
> If it is **(b)**, then **no setting of this gate's own knobs fixes it**:
> widening admits real motion (destroying the gate's only job), filtering
> postpones the same jump, and the fault is perception's identity churn,
> which is already on the Phase 4 list. Then the honest answer is
> **shape 3, left as is, with the reason** — and the reason is a number.

## 4. The measurement that decides between the shapes

**The independent witness of stillness is the `image` bbox**, because it is
perception's raw observation and is not the signal under test. Ryan's hold
3 (01:08:41.596Z–01:08:47.783Z) gives the calibration: 15 frames, `x_mid`
span **0.028** over 6.187 s, with his own target-yaw span 3.86°.

Pre-committed definitions:

* a window is **STILL** if its `x_mid` span ≤ **0.03** (hold 3's own
  measured span, rounded up to two places — derived, not picked) and it
  contains no gap longer than one TTL;
* a window is **MOVING** if its `x_mid` span ≥ **0.10** (>3× the still
  bound), so the two classes cannot touch;
* windows between 0.03 and 0.10 are **neither** and are reported but not
  used for the separation;
* sensitivity at 0.02 / 0.04 / 0.05 is reported so the choice of 0.03 can
  be seen not to carry the conclusion.

Pre-committed decision rule:

1. **Separation test.** Compute the 5 s rolling wander on STILL and on
   MOVING windows. A threshold is meaningful only if some value passes
   **≥ 80 % of STILL** windows while passing **≤ 20 % of MOVING** windows.
   * If such a value exists → **shape 2**, and the number is the **p95 of
     the STILL distribution**, fixed as that quantile *before* seeing it,
     with the MOVING false-pass rate reported beside it.
   * If no such value exists → the gate cannot be repaired by its own
     threshold; go to 2.
2. **Filter test, on the same frames.** Recompute both distributions on
   (i) a 5-tap median of the demand, (ii) the simulated commanded head yaw
   (what the gate actually reads today), (iii) the completion-pose proxy.
   * If a filter moves STILL down **substantially** while leaving MOVING
     up — i.e. it creates the separation that step 1 could not find —
     → **shape 1**.
   * If it moves both down together, → the excursions are steps, and
     → **shape 3**.
3. **Cause test, and it is the tiebreaker.** For every STILL window that
   fails the 8° test, classify the excursion:
   * **oscillatory** — no single frame-to-frame Δ carries ≥ half the
     window's wander, and the sign changes several times;
   * **step** — one frame-to-frame Δ carries ≥ half the wander, and/or a
     `track_id` change or a `label` change falls inside the window.
   **Pre-commitment: if > 50 % of failing STILL windows are steps, the
   cause is identity churn, the fix is not in `body/`, and the answer is
   shape 3** regardless of what a wider number would buy on paper.

## 5. What I will not do

I will not read the distribution, notice where it sits, and name a round
number near it. If shape 2 is chosen the number is the STILL p95 named
above. A number chosen after the data is a fit, not a decision.

## 6. The costs, priced before they are chosen

* **Shape 2 (widen).** Bought: the gate stops being tripped by a still
  person. Paid: every degree added to `JITTER_DEG` is a degree of *real*
  motion the gate now calls stillness, so the body fires toward where the
  person *was*; and if `HOLD_S` is raised instead, the body lags a settled
  person by the whole increase. A false fire is sticky; a missed one is not.
* **Shape 1 (filter).** Bought: per-frame jitter removed. Paid: the
  filter's own lag is **added to the 5 s** — a median over the hold means
  the body can fire toward a pose up to half the window old, and against a
  tracker whose errors are steps, that is *precisely the wrong lag*: it
  fires at the stale side of a jump. Also paid: a second filter in a path
  that already has one, which is a thing to keep true.
* **Shape 3 (leave).** Bought: no new failure mode, no wheel risk, and the
  fault stays named where it lives. Paid: Ryan keeps seeing the staircase,
  and keeps seeing the body decline to move while he is holding still —
  the exact complaint that opened this item — until perception's churn is
  fixed.

## 7. The offline replay, and what would make it untrustworthy

Whatever is proposed is replayed over the whole 10,404-line journal. The
replay is a simulation and its fidelity is checked **before** its verdict
is used: replaying **today's** constants must land near the **98 fires** the
real window recorded inside the journal's span (101 at G.2's close minus 3
at G.1 step 13's baseline). If it does not, the replay is reported as
comparative only — a difference between shapes on one instrument — and not
as a count.
