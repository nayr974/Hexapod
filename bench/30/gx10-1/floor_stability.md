# Which population and which bound can the floor be sized on

Run 2026-09-11T19:56Z by `floor_stability.py` (read-only, seed 20260911 stated so the
numbers reproduce). Planning's question: the clause-0 p5 at n=158 is *set* by its
two lowest points, so size the floor on something a couple of rows cannot move.

The whole pipeline is bootstrapped — resample, refit `a` and `b`, take the bound,
compute the floor — so the spread below is the spread of **the number we ship**,
not of an intermediate. Frame 2026-09-11; exclusions `chars>0`, `audio>0`
(cancelled rows out), `t_end_ms` set (truncated rows out); 2,000 resamples.

| population | bound | n | point | boot p5 | boot p95 | spread |
|---|---|---:|---:|---:|---:|---:|
| clause 0 | p5 | 163 | 30 | 28 | 36 | **8** |
| clause 0 | p5 trimmed | 163 | 29 | 27 | 31 | 4 |
| clause 0 | p10 | 163 | 27 | 26 | 29 | 3 |
| all clauses | p5 | 882 | **37** | 36 | 38 | **2** |
| all clauses | p5 trimmed | 882 | 36 | 35 | 38 | 3 |
| all clauses | p10 | 882 | 33 | 32 | 34 | 2 |

## The tension, and it is real

**gx10-2 is right in principle: the floor governs clause 0, so clause 0's own fit
is the defensible population.** It is also the one that cannot carry a 5th
percentile — **a bootstrap spread of 8 characters**, four times the all-clause
population's 2. At n=163 the 5th percentile is the 8th-lowest residual and
resampling moves which rows occupy that rank, which is the same fragility that let
two cancelled rows shift it by 356 ms.

So the choice is not "correct population versus large population". It is: **use the
right population and a bound it can support, or the wrong population and a bound it
can.**

## Recommendation, in one sentence as asked

**Size on clause 0 — the population the floor governs — at the 95th percentile of
the bootstrapped floor rather than at the point estimate, so that no pair of rows
can set it and the sampling error is spent in the conservative direction: that is
36, against 37 from the all-clause fit.**

Everything needed to check that sentence: frame 2026-09-11, snapshot at run time,
exclusions `chars>0` + `audio>0` + `t_end_ms` set, residual bound = 5th percentile
by linear interpolation on the (n−1) basis, floor = 95th percentile of 2,000
bootstrap resamples of the full pipeline, seed 20260911.

## What it says about the deployed 37

**37 ≥ 36, so the live floor is adequate on this axis** — it is not below what
clause 0's own population asks for once that ask is made robustly.

It is on the *high* side, which costs first-word latency rather than safety:
clause 0's clean point estimate is 30, and gx10-2 is right that this is a **third**
bias and that it points **down**, against the tag bias pointing up. Both remain
open, they oppose, and the arm measures audio directly.

**Not decided here:** the tag exclusion is still missing, so every number above is
computed on data that may contain spoken tag text. This file answers the population
and bound question only.
