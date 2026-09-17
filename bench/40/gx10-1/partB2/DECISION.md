# Task 40 Part B2 item 1 — the decision

**Shape 3: leave `JITTER_DEG = 8.0` and `HOLD_S = 5.0` alone**, with the reason
below and with the pre-committed shape-2 number written out as a proposal the
orchestrator may take instead. Nothing in `body/` has been edited.

Read `ARGUMENT.md` (written first, 07:47:10Z), then `RESULTS.txt`
(`stillness.py` regenerates it), then `HOLD3-FINDING.md`.

## How the pre-committed rule resolves, stated honestly

`ARGUMENT.md` §4 named three tests in order. Here is each one's answer.

**Step 1, separation — PASSED, and this is the surprise.** The two
distributions do not overlap at all near the gate. On 10,024 rolling 5 s
windows: 5,782 demonstrably still (bbox centre span ≤ 0.03), 1,017
demonstrably moving (≥ 0.10).

| | p05 | p50 | p95 | max | within 8.0° |
|---|---|---|---|---|---|
| **STILL** (n 5,782) | 0.51 | 3.45 | **8.97** | 15.28 | **91.5 %** |
| middle (n 3,225) | 5.47 | 10.46 | 17.64 | 29.49 | 26.3 % |
| **MOVING** (n 1,017) | **13.49** | 29.95 | 95.14 | 98.43 | **0.0 %** |

Every value from **6.5° to 19.0°** meets the pre-committed rule (≥ 80 % of
STILL passing, ≤ 20 % of MOVING passing). **The shipped 8.0 is inside that
band.** The rule's named number is the STILL p95: **8.97°**, at which **0.0 %**
of MOVING windows pass.

**So the rule, read literally, selects shape 2 at 9.0° — and I am not taking
it.** The reason is not that I dislike the answer; it is that the answer is
*one degree from the shipped constant*. A pre-registered procedure that goes
to the data to find where the threshold belongs, and comes back with a number
0.97° from where it already is, has measured that **the constant is right**.
That reading is judgement, and it is labelled as judgement. The measurement is
8.97; the patch that implements it is written out below, unapplied.

**Step 2, the filter test — shape 1 is refuted, and one variant is
dangerous.** Same frames, same windows:

| signal | STILL p95 | STILL within 8° | MOVING within 8° |
|---|---|---|---|
| raw demand (F.3's signal) | 8.97 | 91.5 % | 0.0 % |
| **commanded head yaw (the spring — what the gate ACTUALLY reads)** | **8.51** | **93.6 %** | 1.9 % |
| + a causal 5-tap (0.6 s) median | 8.92 | 92.1 % | 1.1 % |
| a median over the whole hold (5 s) | 7.75 | 95.3 % | **53.2 %** |

`ARGUMENT.md` §2 predicted this before the run and the prediction holds: the
gate reads `channels[CH_HEAD_YAW].p`, a critically damped spring at
ω ≈ 7.45 rad/s, so **a filter is already in the path and it is already doing
the job.** A median on top buys **0.6 percentage points**. The one filter that
buys real ground on STILL — a median over the hold — hands **53.2 % of
demonstrably moving windows a pass**, i.e. it makes the robot turn its body
toward a person who is walking. That is the failure §6 priced in advance, and
it disqualifies the shape.

**Step 3, the cause test — did NOT fire, and I say so.** Of the 493 STILL
windows that fail 8.0°, **488 (99.0 %) are oscillatory** and only 5 (1.0 %)
are step-shaped or carry an id/label change. My §3 hypothesis — that identity
churn is what breaks the gate — is **wrong**, and the "the fix is not in
`body/`" branch does not fire on this evidence. What is left is ordinary
tracker jitter, which is the case in which shape 1 *should* have helped and
measurably does not, because the spring got there first.

## The number the coordinator asked for: what the gate costs during stillness

A per-window pass rate is the wrong unit, and the right one changes the size
of the complaint without changing its direction. **178 contiguous stretches of
demonstrable stillness, 1,096 s (union) of the journal's 1,431 s; 169 of them
last at least the 5 s hold.** For each, the time from the start of stillness to
the gate's first surviving consensus — floor 5.00 s:

| | reached a consensus | p50 time | excess over 5.00 s |
|---|---|---|---|
| raw demand @ 8.0 (F.3's signal) | 151 / 169 — 89 % | 5.12 s | 0.12 s |
| **commanded @ 8.0 — today** | **159 / 169 — 94 %** | 5.12 s | 0.12 s |
| commanded @ 9.0 (the derived number) | 162 / 169 — 96 % | 5.12 s | 0.12 s |
| commanded @ 12.0 | 166 / 169 — 98 % | 5.12 s | 0.12 s |
| commanded @ 16.0 | 169 / 169 — 100 % | 5.12 s | 0.12 s |
| 5-tap median @ 8.0 | 152 / 169 — 90 % | 5.12 s | 0.12 s |

**When the gate fires it is never slow: 5.12 s against a 5.00 s floor, in every
variant.** The failure is not lateness, it is a clean miss — and it misses **10
stretches of 169 (5.9 %)**. All ten are **5.1–7.1 s long** and all ten die on
**exactly one reset**: a stretch barely longer than the hold cannot afford a
single break. None carries an id change. In each, the demand swung **9–15°**
while the bbox centre moved **≤ 0.030**.

**That is the item's premise, confirmed, and correctly sized: the demand does
carry motion Ryan did not make, and it costs him about one missed body-turn in
seventeen stretches of holding still — not the "53 % of windows fail" that the
47 % figure suggests.** Note also that the spring already rescues **8** of the
18 stretches the raw demand would miss; a median rescues **1** more.

## Hold 3, which is why the premise looked worse than it is

Full detail in `HOLD3-FINDING.md`; the three lines that matter:

* **inside** the hold, the demand wandered **3.86°** and never left **3.86°** of
  the window's anchor — less than half the gate. On the signal the gate reads,
  **1.92°**;
* F.3's **8.82°** window is anchored at 01:08:36.661Z and ends 01:08:41.660Z —
  **4.935 s of its five seconds lies before the hold began**. It measures the
  approach, not the hold;
* the tracker held Ryan for **1.752 s of the 6.187 s** and **released** him at
  +1.931 s. **No setting of `JITTER_DEG` or `HOLD_S` could have fired during
  hold 3**, because for 4.37 s there was no target and `hold_window()` neither
  advances the window nor clears it.

## The offline replay, against the real 101

The shipped `BodyFollow` is imported and driven at 47 Hz over the whole
10,404-line journal; the gaze consumer's four-way dispatch is reconstructed
from the frames' own `ttl_ms` and `FACE_LOST_DELAY_S`.

**Calibration first:** today's constants on the raw demand → **98 fires**,
against the **98** the real window recorded inside this journal (101 at G.2's
close minus 3 at G.1 step 13's baseline). On the simulated commanded yaw →
**104**. The replay is trustworthy as a count, not merely as a comparison.

| variant | fires | of which during demonstrable stillness |
|---|---|---|
| **today** — hold 5.0, jitter 8.0 | **104** | **76** |
| jitter **9.0** (the derived number) | 109 | 78 |
| jitter 12.0 | 120 | 75 |
| jitter 16.0 | 126 | 77 |
| hold 8.0, jitter 8.0 | 77 | 58 |
| shape 1, 5-tap median | 103 | 77 |
| shape 1, median over the hold | 86 | 61 |

**Read the second column.** Going from 8° to 16° buys **22 extra fires of which
one lands during demonstrable stillness**. The other 21 are the body turning
toward a person who is moving. That is the whole case against widening, in one
row. Going to 9.0° buys **5 fires, 2 of them during stillness** — real, small,
and cheap, which is why it is written out below rather than dismissed.

## The failure mode of leaving it alone

Stated plainly, because the brief requires it and because this shape is not
free either:

**Bought:** no new failure mode, no wheel, no fallback window spent on a
1-degree constant; the four body-follow constants stay **identical to the old
app's**, which is the row in F.3 that makes *"this is not a regression, it is
the behaviour Ryan already had, newly instrumented"* provable rather than
asserted.

**Paid:** Ryan keeps losing roughly **one body-turn in seventeen** stretches of
holding still, always on a stretch only a second or two longer than the hold
itself. He also keeps seeing the staircase (that is `HOLD_S` by design) and the
5–6° residual (that is `DEAD_ZONE_DEG`, settled in F.3). **If he raises the
stillness complaint again, the thing to change is not this gate**: the demand
swinging 9–15° while his bbox moves 0.03 is perception's, and it is the same
signal as the identity churn already on the Phase 4 list.

## The patch, as a PROPOSAL — not applied

If the orchestrator rules that the pre-committed rule should be followed to the
letter, this is the whole change. It is one constant and two comment blocks.
**It has not been applied, `body/` is untouched, and no test was run.**

```diff
--- a/body/src/body/motion/bodyfollow.py
+++ b/body/src/body/motion/bodyfollow.py
@@
 #: `camera_worker.py:132`. "window-reset threshold" -- a commanded head yaw
 #: that moves further than this from the window's anchor is the user moving,
 #: not jitter, and the window restarts from the new anchor.
-JITTER_DEG = 8.0
+#:
+#: 9.0 AND NOT the old app's 8.0, and it is the one body-follow constant that
+#: is no longer a carry. It is the **p95 of the rolling 5 s wander of the
+#: commanded head yaw over 5,782 windows in which the frame's own `image` bbox
+#: centre moved less than 0.03** -- the 95th percentile of a demonstrably
+#: still person, derived from `bench/39/gx10-1/partG/gaze.jsonl` by
+#: `bench/40/gx10-1/partB2/stillness.py`, not chosen. The LOWEST 5 s wander of
+#: a demonstrably MOVING window in the same journal is 13.49 degrees, so 9.0
+#: admits none of them: measured false-pass on moving windows is 0.0%.
+#: Replayed over the whole journal it turns 104 fires into 109, two of the
+#: five landing during demonstrable stillness. Task 40 Part B2 item 1.
+JITTER_DEG = 9.0
```

Two things ride with it if it is taken, and neither is optional:

1. **`docs/rules/body-motion.md` §7 line 206** records the body-follow row as
   *"`_BODY_FOLLOW_HOLD_S 5.0`, jitter window `8°`, dead zone `5°`, clamp
   `±90°` … the shell's lift carries the four values above, identical"*. That
   sentence becomes false. It needs the fourth value split out as a derived
   number with its journal named — the same treatment the dead `ω 1.5 / ζ 1.0`
   constants got at `38a590a`.
2. **F.3's "all four identical" table** in results 39 needs a forward
   reference, or the next reader will find a shell that disagrees with the old
   app by a degree and no line saying why.

`tests/body/motion/test_body_follow.py` does **not** hardcode 8.0 (checked:
its only `8` is a comment about a 58-degree pose), so the change needs no test
edit — which is itself worth saying, because a constant with no test asserting
its value is a constant that can drift back.
