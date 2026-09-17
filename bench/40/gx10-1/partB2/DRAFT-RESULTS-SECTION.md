> DRAFT for `docs/results/40-thin-body-app-slice-4.md`, written by the gx10-1
> worker for Part B2 item 1. Not inserted — the orchestrator owns that file.
> Every table below is regenerable from `bench/40/gx10-1/partB2/stillness.py`
> against `bench/39/gx10-1/partG/gaze.jsonl`. Measurement and judgement are
> labelled where they part company.

## Part B2 item 1: the stillness test is not broken, and hold 3 was not the hold

**Decided 2026-09-17 from G.2's frozen journal, offline, on gx10-1. No robot
contact, no wheel, no edit to `body/`.** The argument was written first and
timestamped (`bench/40/gx10-1/partB2/ARGUMENT.md`, 07:47:10Z) before a single
line of the journal was read into a statistic, because a number chosen after
the data is a fit and not a decision.

**The ruling: leave `JITTER_DEG = 8.0` and `HOLD_S = 5.0` alone.** The
pre-committed rule's own number is **8.97°**, and a procedure that goes to the
data to find where the threshold belongs and returns a value **0.97° from the
shipped constant** has measured that the constant is right. The patch that
would implement 9.0 is written out, unapplied, in
`bench/40/gx10-1/partB2/DECISION.md`, with the two documentation rows that
would have to ride with it.

### The premise, corrected by the frames it was drawn from

Results 39 F.3 reads: *"during hold 3, when he was genuinely still by two
independent measures, the rolling wander still reached 8.8° — over the
threshold, with the subject motionless."* Hold 3 is the only window in the
record bounded at both ends by receipt stamps, **01:08:41.596Z →
01:08:47.783Z**, and it is the window the whole item rests on. Read frame by
frame:

| reading | value |
|---|---|
| journal lines inside the hold | **16** — 15 targets, **1 release** |
| first / last target frame | **+0.064 s** / **+1.817 s** from the start stamp |
| **tracked span** | **1.752 s of the 6.187 s** |
| the release | **+1.931 s**, and no target frame after it |
| target frame rate inside the hold | **2.42 Hz** against the journal's 7.26 Hz |
| track ids / labels inside | **{5} / {Ryan}** — no churn |
| target yaw span | **3.86°** — F.3's number, reproduced |
| x_mid | **0.480–0.508**, span **0.028** — F.3's numbers, reproduced |
| **max \|demand − the window's anchor\|** | **3.86°** — *inside* the 8.0 gate |
| max \|commanded head yaw − anchor\| | **1.92°** |

**The 8.82° window is real and it is not the hold.** It is anchored at
01:08:36.661Z and ends at 01:08:41.660Z: **4.935 s of its five seconds lies
before the hold began.** It measures the approach — the head still converging,
his own bbox still moving — and the arithmetic of a rolling window carried it
forward onto a stamp it does not cover. Inside the hold the demand wandered
**3.86°**, less than half the gate.

**And hold 3 could not have fired under any setting of either constant.** For
**4.37 of its 6.19 s the tracker had released him**; `gaze._drive_body_follow`
was in `BodyFollow.hold_window()`, which by construction neither advances the
window nor clears it. F.3 credits the zero fires to `DEAD_ZONE_DEG` and that is
true as far as it goes — head-body was 0.6° and 2.1° — but the larger half of
the answer is that for most of the hold there was nothing to fire on. **The
correction owed to the record is to a reading, not to a measurement**: every
number in F.3's hold-3 paragraph reproduces exactly.

### The two distributions, and the witness that is not the signal under test

The independent witness of stillness is the frame's own `image` bbox centre —
perception's raw observation, not the demand. The bound is **not chosen**: it
is hold 3's own measured `x_mid` span, 0.028, rounded to **0.03**, with 0.10
(>3×) as "demonstrably moving" so the classes cannot touch. Measured on the
same journal, a unit of `x_mid` is worth **94.1°** of demand, so the still
bound is **2.82°** wide and the moving bound **9.41°**.

Note what a near-constant bbox centre asserts: the camera rides the head, so it
means **the person is still AND the head has settled** — the conjunction, and
the stricter reading, which is the one favourable to the gate. Those are
exactly the windows in which the gate ought to pass.

**10,024 rolling 5 s windows, one anchored at every target frame:**

| | n | p05 | p50 | p95 | max | within `JITTER_DEG` 8.0 |
|---|---|---|---|---|---|---|
| **demonstrably STILL** | 5,782 | 0.51 | 3.45 | **8.97** | 15.28 | **91.5 %** |
| middle | 3,225 | 5.47 | 10.46 | 17.64 | 29.49 | 26.3 % |
| **demonstrably MOVING** | 1,017 | **13.49** | 29.95 | 95.14 | 98.43 | **0.0 %** |

**The distributions do not overlap anywhere near the gate.** Every threshold
from **6.5° to 19.0°** passes ≥ 80 % of still windows and ≤ 20 % of moving
ones, and **8.0 is inside that band**. The still bound carries none of this:
at 0.02 / 0.03 / 0.04 / 0.05 the STILL p95 reads 7.54 / 8.97 / 10.54 / 12.06.

**This is what F.3's 47 % was measuring.** Fewer than half the session's
windows passed the 8° test because **fewer than half the session's windows are
a still person** — 58 % of the whole journal's windows are still, 32 % are
mid-motion and 10 % are unambiguous movement, and the last two *should* fail.
The 47 % is a fact about the session, not a verdict on the gate.

### One instrument correction: the gate does not use the statistic F.3 used

`BodyFollow.update` compares each sample to the window's **anchor**. A rolling
max-minus-min is the stricter statistic: a window whose span is 8.5° trips the
gate only if some sample is more than 8.0 from the *first* one.

| thr 8.0, raw demand | span ≤ 8 | the gate's own anchor rule holds 5 s |
|---|---|---|
| STILL | 91.5 % | **92.8 %** |
| middle | 26.3 % | **43.7 %** |
| MOVING | 0.0 % | 2.2 % |
| all | 61.2 % | **67.8 %** |

And the gate does not read the demand at all. It reads
`MovementManager.get_commanded_head_yaw`, which is `channels[CH_HEAD_YAW].p`
(`manager.py:1111`) — **the position of a critically damped spring at
ω ≈ 7.45 rad/s.** On that signal the still windows pass at **93.6 %** by span
and **94.1 %** by the anchor rule. **A filter was already in the path before
this item proposed adding one.**

### The three shapes, each priced on the same frames

**Shape 1, a filtered demand — refuted, and one variant is actively unsafe.**

| signal | STILL p95 | STILL within 8° | **MOVING within 8°** |
|---|---|---|---|
| raw demand (F.3's signal) | 8.97 | 91.5 % | 0.0 % |
| **commanded head yaw — today's actual signal** | 8.51 | **93.6 %** | 1.9 % |
| + a causal 5-tap (0.6 s) median | 8.92 | 92.1 % | 1.1 % |
| a median over the whole hold | 7.75 | 95.3 % | **53.2 %** |

A median on top of the spring buys **0.6 percentage points**. The only filter
that buys real ground gives **53.2 % of demonstrably moving windows a pass** —
it teaches the robot to turn its body toward someone who is walking. That was
priced in the argument before the run and it disqualifies the shape.

**Shape 2, a wider window — the number exists, and the second column kills
it.** The shipped `BodyFollow` was imported and driven at 47 Hz over the whole
10,404-line journal, the consumer's four-way dispatch reconstructed from each
frame's own `ttl_ms` and `FACE_LOST_DELAY_S`. **Calibration first: today's
constants on the raw demand replay to 98 fires against the 98 the window
really recorded** inside this journal (101 at G.2's close, 3 at G.1 step 13);
on the simulated commanded yaw, 104. The replay is good as a count.

| variant | fires | **of which during demonstrable stillness** |
|---|---|---|
| **today** — hold 5.0, jitter 8.0 | **104** | **76** |
| jitter 9.0 — the derived number | 109 | 78 |
| jitter 12.0 | 120 | 75 |
| jitter 16.0 | 126 | 77 |
| hold 8.0, jitter 8.0 | 77 | 58 |
| shape 1, 5-tap median | 103 | 77 |
| shape 1, median over the hold | 86 | 61 |

**Read the second column down.** Widening from 8° to 16° buys **22 extra fires,
of which one lands while he is demonstrably still.** The other twenty-one are
the body turning toward a person who is moving — the sticky, visible, wrong
error the consensus exists to prevent. Lengthening the hold to 8 s instead
costs 27 fires and 18 of the still ones.

**Shape 3, left as is — taken.**

### What the gate actually costs Ryan, which is the number the complaint needs

A per-window pass rate is the wrong unit: the window has to survive the whole
five seconds, and a break does not cost one window, it costs every second
already banked. Measured as **178 contiguous stretches of demonstrable
stillness, 1,096 s (union) of the journal's 1,431 s, 169 of them at least as
long as the hold** — time from the start of stillness to the first surviving
consensus, floor 5.00 s:

| | reached a consensus | p50 | excess |
|---|---|---|---|
| raw demand @ 8.0 | 151 / 169 — 89 % | 5.12 s | 0.12 s |
| **commanded @ 8.0 — today** | **159 / 169 — 94 %** | 5.12 s | 0.12 s |
| commanded @ 9.0 | 162 / 169 — 96 % | 5.12 s | 0.12 s |
| commanded @ 12.0 | 166 / 169 — 98 % | 5.12 s | 0.12 s |
| commanded @ 16.0 | 169 / 169 — 100 % | 5.12 s | 0.12 s |

**When the gate fires it is never late — 5.12 s against a 5.00 s floor, in
every variant.** Its failure is a clean miss, and it misses **10 stretches in
169**. All ten are **5.1–7.1 s long**; all ten die on **exactly one reset** — a
stretch barely longer than the hold cannot afford a single break. None carries
an id change. In each, the demand swung **9–15°** while his bbox centre moved
**≤ 0.030**.

**That is Ryan's complaint, confirmed and correctly sized.** The demand does
carry motion he did not make. It costs him about **one body-turn in seventeen**
stretches of holding still — not the one-in-two the 47 % figure implies. The
spring already in the path rescues **8** of the 18 stretches the raw demand
would lose; a median rescues **1** more; the whole remaining ten cost 16° and
twenty-one wrong turns.

### What was bought and what was paid

**Bought:** no new failure mode and no wheel spent on a one-degree constant,
and the four body-follow constants stay **identical to the old app's** — which
is the row in F.3 that makes *"this is the behaviour Ryan already had, newly
instrumented"* provable rather than asserted.

**Paid:** he keeps losing roughly one body-turn in seventeen stretches of
holding still, always on a stretch only a second or two longer than the hold.
He also keeps the staircase (`HOLD_S`, by design) and the 5–6° residual
(`DEAD_ZONE_DEG`, settled in F.3). **If he raises stillness again, this gate is
not the thing to change:** a demand that swings 9–15° while his bbox moves
0.030 is perception's, and it is the same signal as the identity churn already
on the Phase 4 list.

### Where the judgement is, stated plainly

**Measured:** every table above; the 98-fire calibration; hold 3's frames; the
distributions and their separation; the filter comparison; the 10 missed
stretches; the 8.97° p95.

**Judgement, and reversible by the orchestrator:** that 8.97 being 0.97° from
8.0 is a finding that the constant is right rather than an instruction to move
it. The pre-committed rule, read to the letter, selects 9.0°; its measured cost
on this journal is **zero** moving-window false-passes and its measured benefit
is **five fires, two of them during stillness, in twenty-four minutes**. The
patch is written out in `bench/40/gx10-1/partB2/DECISION.md` and can be taken
as-is if that trade is judged worth a wheel — it is one constant, one comment,
and two documentation rows (`docs/rules/body-motion.md` §7's "identical" claim,
and F.3's four-constant table) that must move with it.

**One hypothesis of mine was wrong and is recorded as wrong:** the argument
predicted that identity churn would be what breaks the gate during stillness.
It is not — **488 of the 493 failing still windows (99.0 %) are oscillatory**,
and only 5 carry a step or an id change. The churn is real and it is what
silenced hold 3; it is not what trips the jitter test.
