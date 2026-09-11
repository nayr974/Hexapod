# Truncation-excluded refit — report only, the floor is not changed

Run 2026-09-11T19:46Z by `refit_truncation.py` (read-only). Planning's
instruction: report beside the current coefficients, leave **37** for the arm
because the arm measures audio directly.

## RETRACTED: the published coefficients ARE reproducible (recovered 2026-09-11T19:53Z)

An earlier version of this file said no filter and no snapshot reproduces the
published `n=833` and `n=158`, and gx10-2 independently reported the shipped
`P5_RESIDUAL = -913.9` unreproducible across 36 frame x convention pairs. **Both
conclusions were wrong, and both came from searches that did not contain the right
frame.** Sweeping snapshot cutoffs against four percentile rules recovers it exactly:

    frame       2026-09-11, snapshot cutoff 18:22:31Z
    filter      chars > 0 ONLY -- zero-audio clauses INCLUDED
    percentile  nearest-rank, ceil(0.05n)-1  (int(0.05n) is identical here)

| population | n | a | b | p5 | sd | published |
|---|---:|---:|---:|---:|---:|---|
| clause 0 | 158 | 843.6 | 57.073 | −886.0 | 588.3 | **all five match** |
| clauses 1+ | 675 | 665.6 | 60.478 | −930.0 | 887.5 | **all five match** |
| all | 833 | 697.8 | 60.146 | −913.9 | 840.0 | **all five match** |

Fifteen of fifteen. The missing ingredient was that the original fit **did not
exclude zero-audio clauses** — my searches all required `bytes > 0`, so the frame
was unreachable by construction.

**Absence of evidence was read as evidence of absence, independently, by both
boxes, within twenty minutes.** Neither of us said "not found under the frames I
tried"; both said "cannot be reproduced".

## What the recovered frame exposes: two cancelled clauses set the clause-0 floor

The shipped fit includes **two `tts_cancel` clause 0s with zero audio** — 03:42:47Z
at 5 characters and 04:48:20Z at 22 — points at (chars > 0, audio = 0) for speech
that was never synthesised.

| population | fit | n | a | b | p5 | floor |
|---|---|---:|---:|---:|---:|---:|
| clause 0 | as shipped | 158 | 843.6 | 57.073 | −886.0 | **36** |
| clause 0 | zero-audio dropped | 156 | 882.8 | 56.484 | **−530.3** | **30** |
| all | as shipped | 833 | 697.8 | 60.146 | −913.9 | **37** |
| all | zero-audio dropped | 831 | 705.3 | 60.076 | −911.9 | **37** |

**Two points in 158 move the clause-0 p5 by 356 ms and its floor from 36 to 30**,
because at n=158 the 5th percentile is the 8th-lowest residual and both cancelled
points sit among the most extreme. The p5 statistic is not robust at this n: a
handful of cancelled rows can set it outright.

**The deployed floor is unaffected — 37 either way** — because 2 points in 833 never
reach the p5 rank. As with the percentile convention, the problem is provenance,
not the value in the config.

**And the clause-0 intercept claim survives and strengthens.** Dropping the two
raises `a` from 843.6 to 882.8, so the gap over clauses 1+ (665.6) widens from
178 ms to **217 ms**. That argument was never resting on the contaminated points.

## The two fits

`audio_ms = a + b × chars`, clauses with `bytes > 0` and `chars > 0`, 2026-09-11.
Floor is `ceil((2000 − (a + p5)) / b)`, the arithmetic in `PacingConfig`.

| population | filter | n | a (ms) | b (ms/char) | p5 | sd | floor |
|---|---|---:|---:|---:|---:|---:|---:|
| clause 0 | baseline | 165 | 878.6 | 57.225 | −551.7 | 580.3 | **30** |
| clause 0 | truncated excluded | 163 | 864.7 | 58.574 | −575.8 | 512.5 | **30** |
| clauses 1+ | baseline | 731 | 659.3 | 60.618 | −936.8 | 872.4 | 38 |
| clauses 1+ | truncated excluded | 719 | 647.5 | 61.542 | −956.1 | 721.3 | 38 |
| all | baseline | 896 | 702.3 | 60.223 | −915.3 | 828.0 | **37** |
| all | truncated excluded | 882 | 693.2 | 61.138 | −916.6 | 689.5 | **37** |

`p5` is the **5th percentile by linear interpolation on the (n−1) basis**
(numpy's default). That sentence is part of the result — see below.

**The truncation bias is real, runs in the predicted direction, and does not move
the floor.** Excluding the 14 incomplete clauses lowers `a` and raises `b` — exactly
what dropping clauses whose audio was cut short should do — and the all-clause floor
is **37 either way**. Clause 0 is **30 either way**. Residual `sd` falls sharply
(828.0 → 689.5), so the truncated rows were contributing variance rather than signal.

All 14 excluded clauses are in `closed` rows, none in `tts_cancel`, at
29–174 characters.

## What this settles and what it leaves

**Settled:** the truncation half of "the margin is unestablished in direction". It
is quantified, it moves **nothing** on either population once the percentile
convention is fixed, and it can be set aside.

## The percentile convention is a lever, and it was unstated (added by gx10-2)

gx10-2 fitted this data independently, reproduced `a`, `b` and `sd` **to four
significant figures on every population**, and still got a different floor. The
residual vector was byte-identical; the disagreement was entirely in how the 5th
percentile is taken:

| convention | clause-0 p5 | floor |
|---|---:|---:|
| linear interpolation, (n−1) basis — numpy default | −551.7 | 30 |
| nearest-rank, `ceil(0.05n)−1` | −552.1 | 30 |
| index `int(0.05n)` | −552.1 | 30 |
| **index `int(0.05n)−1`** — the off-by-one, first reported here | **−676.5** | **32** |
| `statistics.quantiles` n=20 exclusive (gx10-2) | −639.2 | 31 |
| `statistics.quantiles` n=20 inclusive (gx10-2) | −551.7 | 30 |

**`int(0.05n)−1` is an off-by-one against every standard rule**, it was introduced
in this script on 2026-09-11, and it produced the clause-0 floor of **32** in this
report's first version. Corrected to linear interpolation, clause 0 is **30** and
is 30 under all three standard rules. **The all-clause floor is 37 under all six**,
so nothing deployed depends on it.

**The general point is larger than the bug.** The floor is a `ceil` of a quantity
derived from a percentile, so an unstated percentile rule is an unstated lever
worth two characters. A fit is not reproducible when its data and its estimator
match — it is reproducible when **every step to the reported number** is written
down. The shipped `DEFAULT_FIRST_CLAUSE_AUDIO_MS_P5_RESIDUAL = −913.9` carries no
convention, and this refit's all-clause baseline is −915.3 under linear
interpolation, so which rule produced the shipped value **cannot be determined**.
Any coefficient set stated from here names its frame, its exclusions, and its
percentile rule.

A conservative choice that is invisible is indistinguishable from an error.

**Not settled, and it is the half that matters:** the tag bias. It pushes the other
way — spoken tag text adds audio without adding recorded characters, so the fit
over-predicts and a floor inverted from it **under**-asks. **Decontaminating it
would RAISE the requirement above 37.** So 37 is not "conservative"; on the only
bias still live it is potentially too *low*. That cannot be measured until the
clause row carries text.

**Correcting my own earlier claim once more:** I said at least 38 fitted clauses
came from rows not ending in `audio_end`. True, but most are *complete* clauses in
`closed` rows, which are sound points. The clauses actually truncated number **14**.
The inference "not `audio_end` therefore suspect" was the wrong test; `t_end_ms` is
the right one.

## Method note, which the published fit needed and did not have

Any future fit states its frame and its exclusions in the artefact that carries the
coefficients: day boundary, snapshot time, and every filter. A coefficient whose
selection cannot be reproduced cannot be checked, corrected, or refitted against.
