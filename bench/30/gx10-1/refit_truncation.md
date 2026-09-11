# Truncation-excluded refit — report only, the floor is not changed

Run 2026-09-11T19:46Z by `refit_truncation.py` (read-only). Planning's
instruction: report beside the current coefficients, leave **37** for the arm
because the arm measures audio directly.

## The published coefficients cannot be reproduced, and that is the first finding

Results 29 publishes `n=833` (all clauses) and `n=158` (clause 0). **No filter and
no snapshot boundary reproduces both.** Today's ledger holds 898 clauses, 896 with
audio and text; clause-0 counts pass 157 at 18:36:15Z and 158 at 18:52:23Z, where
the cumulative clause count is 846, not 833. The published fit was computed on an
earlier snapshot with a selection that was never written down.

So the published numbers are shown **for reference only and are not the baseline**.
The comparison below is baseline-versus-filtered **on one identical frame**, which
is the only version of this comparison that means anything.

## The two fits

`audio_ms = a + b × chars`, clauses with `bytes > 0` and `chars > 0`, 2026-09-11.
Floor is `ceil((2000 − (a + p5)) / b)`, the arithmetic in `PacingConfig`.

| population | filter | n | a (ms) | b (ms/char) | p5 | sd | floor |
|---|---|---:|---:|---:|---:|---:|---:|
| clause 0 | baseline | 165 | 878.6 | 57.225 | −676.5 | 580.3 | **32** |
| clause 0 | truncated excluded | 163 | 864.7 | 58.574 | −589.1 | 512.5 | **30** |
| clauses 1+ | baseline | 731 | 659.3 | 60.618 | −941.3 | 872.4 | 38 |
| clauses 1+ | truncated excluded | 719 | 647.5 | 61.542 | −974.0 | 721.3 | 38 |
| all | baseline | 896 | 702.3 | 60.223 | −921.4 | 828.0 | **37** |
| all | truncated excluded | 882 | 693.2 | 61.138 | −926.7 | 689.5 | **37** |

**The truncation bias is real, runs in the predicted direction, and does not move
the floor.** Excluding the 14 incomplete clauses lowers `a` and raises `b` — exactly
what dropping clauses whose audio was cut short should do — and the all-clause floor
is **37 either way**. Clause 0 moves 32 → 30. Residual `sd` falls sharply
(828.0 → 689.5), so the truncated rows were contributing variance rather than signal.

All 14 excluded clauses are in `closed` rows, none in `tts_cancel`, at
29–174 characters.

## What this settles and what it leaves

**Settled:** the truncation half of "the margin is unestablished in direction". It
is quantified, it is ~1 character on clause 0 and 0 on the population the floor is
derived from, and it can be set aside.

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
