# Tiny clauses — the task whose premise did not survive contact with its own data

gx10-2, 2026-09-11T19:44Z. Source: `bench/30/gx10-1/clause_rows_all_history.tsv`
(2,374 clause rows, 446 `tts_trace` rows, record only — `run_id`,
`clause_index`, `chars`, `audio_ms`, `ts`). **Read
`clause_rows_all_history.md` first**: the span begins 2026-09-07T10:18Z, which
is where instrumentation begins and not where the system begins, and tracing is
conditional so coverage is uneven across days.

## The premise, and why it is withdrawn

I proposed this task on the figure *"today's ~83 tiny clauses cost roughly 58
seconds of synthesis buying almost no audio"*. **Both factors were wrong.**

**1. The wrong constant.** 698 ms is the affine **audio** intercept — how much
audio a zero-length clause would notionally produce. It is not a synthesis cost.
Synthesis cost is this box's own measured floor: **575.4 ms** for 5–176
characters and **237.2 / 242.6 / 233.8 ms** for 1-character clauses, both in
results 28, both measured here. I took a coefficient out of someone else's fit,
renamed it "fixed engine cost", and multiplied it by a count.

**2. The intercept is not real at the low end.** Measured 1-character audio,
n=182: **median 160 ms** against the fit's predicted 758 ms.

| chars | n | measured audio min / median / max | affine predicts |
|---:|---:|---|---:|
| 1 | 182 | 0 / **160** / 1,200 | 758 |
| 2 | 19 | 0 / 1,040 / 1,280 | 818 |
| 3 | 61 | 160 / 1,120 / 1,520 | 878 |
| 5 | 99 | 0 / 960 / 1,760 | 999 |

The fit's lowest calibration is thin and its intercept below ~5 characters is
extrapolation. This is the 2–4 character gap named earlier in the day, now
filled with data that says the model does not hold there.

## What tiny clauses actually cost

    1-char (n=182): synthesis ~238 ms, audio bought mean   296 ms  ->  +58 ms
    2-3    (n=80) : synthesis ~575 ms, audio bought mean 1,072 ms  -> +497 ms

**Near break-even, in both directions positive.** There is no wasted minute a
day and no task here. Withdrawn rather than written up.

## Three things the export turned up — all three now resolved

**Resolved 2026-09-11T19:46Z by gx10-1 against the ledger.** Two were benign and
the third found a second bias in the fit. Kept in full below with the resolutions
attached, because what they turned out to be is the point.

**1. Thirty-two clauses produced zero audio — one of them 117 characters long.**
**RESOLVED: cancellations, not faults.** All 32 sit in rows whose terminal
`reason` is `tts_cancel` (29) or `closed` (3); **not one is in an `audio_end`
row**. Clause rows are written for work that was never performed — the clause was
queued, the turn cancelled, the engine never asked. The 117-character silence is
a queued clause, not a failed synthesis, and the 09-07 concentration is the
coverage note rather than a bad day.
A clause the speaker was handed that made no sound. By character count:
1 char ×13, 2 ×1, 5 ×5, and singles at 7, 9, 11, 13, 14, 15, 25, 27, 38, 43,
117, plus 22 ×2. 28 of the 32 fall on 09-07. Given the coverage note that may
reflect tracing volume rather than a bad day, but **a 117-character clause
producing silence is not a rounding artefact**, and unlike the rest of tonight's
open questions it needs no clause text to be alarming.

**2. The 160.0 ms value is a quantum, not a measurement.**
**RESOLVED: the engine's minimum emission.** 138 clauses measure exactly 7,680
bytes and **136 of them are 1-character clauses delivered in exactly one chunk**.
Generic chunks run 14,474 / 16,246 / 30,720, so 7,680 is not the chunk size — it
is the floor a minimal input produces. A quantum, and the quantum is one minimum
buffer. 136 of 182
1-character rows sit at **exactly** 160.0 ms, with a second cluster of 31 at
880–1,200 ms — bimodal, not scattered. Since `audio_ms` is
`bytes / (2 × sample_rate) × 1000`, that is one exact byte count recurring 136
times. Either the engine emits a fixed minimum buffer or something truncates;
worth one look at whether 160 ms is a floor rather than a duration.

**3. Position is structural and dies by index 3.** **KEPT as a finding.**

| clause index | ≤3 chars / all | share |
|---:|---|---:|
| 0 | 87 / 446 | 19.5 % |
| 1 | **139 / 373** | **37.3 %** |
| 2 | 28 / 356 | 7.9 % |
| 3 | 3 / 315 | 1.0 % |
| 4+ | 0 / 678 | 0.0 % |

Tiny clauses are a property of the **first two clauses of a reply** and
essentially do not exist beyond index 3. That is the shape of something in the
opening cut, not of clause behaviour in general.

## On the sample frame

Per-day rates were computed first and are **not** reported. The export's
provenance note explains why: tracing is conditional, 09-07 traced roughly a
quarter of its turns against most of them on later days, and a per-day rate
therefore describes the turns that happened to be traced. Every figure above is
pooled over the whole export. The objection was in the file before the analysis
started, which is why it cost nothing.


## What checking these actually bought: a second bias, pointing the other way

Verifying the 160 ms quantum led gx10-1 to a contamination of the affine fit that
is independent of the tag one and **points in the opposite direction**.

**Truncation.** Today 14 clauses are incomplete — `t_end_ms` unset, audio cut
mid-clause. `closed` rows run **69.8 ms/char** against `audio_end`'s **74.0**.
The fit took **833** of 898 clauses while only **795** clean ones exist, so **at
least 38 came from rows that did not end in `audio_end`**. Truncated clauses
carry less audio than their characters earned, so they bias `a` and `b` **down**,
the fit **under**-predicts audio per character, and a floor inverted from it
**over**-asks.

**This kills "37 is conservative under both fits."** That sentence rested on the
tag bias alone, which pushes the floor up when removed. Truncation pushes it
down. With two biases in opposite directions and neither quantified, **the margin
is unestablished in direction, not merely in size** — a stronger and less
comfortable statement than the one recorded earlier in this session.

The truncation filter is **record and available today**, unlike the tag filter
which waits on the `text` field. So half the question can be settled before the
restart: refit on clean rows only and compare.

---

# Independent refit, 2026-09-11T19:52Z

`refit_check.py` was written without reading gx10-1's `refit_truncation.py`, so
the two are a genuine cross-check rather than one implementation run twice.
Output in `refit_check-2026-09-11.txt`.

## The coefficients reproduce exactly

| population | filter | n | a | b | sd |
|---|---|---:|---:|---:|---:|
| clause 0 | baseline | 165 | 878.6 | 57.225 | 580.3 |
| clause 0 | truncated excluded | 163 | 864.7 | 58.574 | 512.5 |
| all | baseline | 896 | 702.3 | 60.223 | 828.0 |
| all | truncated excluded | 882 | 693.2 | 61.138 | 689.5 |

Identical to gx10-1's to four significant figures. Two independent
implementations, same data, same estimator — the check passes.

**Reaching it needed one frame decision neither of us had stated.** A first pass
gave n = 167 / 165 / 898 / 884, two rows high in every cell. They are the two
`tts_cancel` clause 0s with `audio_ms = 0` (03:42:47Z, 5 chars; 04:48:20Z, 22
chars). They carry `complete = 1`, so the truncation filter leaves them, but they
were queued and never synthesised. Dropping them reconciles the two fits.

## The floor does not reproduce, and the cause is a convention

On a residual vector now known to be byte-identical, gx10-1's clause-0 baseline
`p5` is **−676.5** and this one is **−551.7**. Six conventions on that vector:

| convention | p5 | floor |
|---|---:|---:|
| linear interpolation, (n−1) basis (numpy default) | −551.7 | 30 |
| nearest-rank, ceil(0.05n)−1 | −552.1 | 30 |
| `int(0.05n)` | −552.1 | 30 |
| **`int(0.05n) − 1`** | **−676.5** | **32** |
| `statistics.quantiles` n=20 exclusive | −639.2 | 31 |
| `statistics.quantiles` n=20 inclusive | −551.7 | 30 |

`int(0.05n) − 1` is an off-by-one against every standard convention and is the
one that produced the clause-0 floor of 32. Five of six give 30 or 31.

*Corrected 2026-09-11T19:58Z: this first read "the **published** clause-0 floor",
which claimed more than the evidence. The 32 appeared in gx10-1's report of half
an hour earlier, not in anything deployed. gx10-1 confirmed the line is at
`refit_truncation.py:56`, written today, neither inherited nor deliberate — "written
without thinking about the convention at all", which is worse than either option
allowed for above. It is now corrected to linear interpolation, and with that
**truncation moves no floor on either population**: the 32 → 30 in that report
was the estimator moving, not the filter.*

**Nothing shipped is wrong**: the all-clause floor is **37 under all six
conventions**, and the clause-0 fit is not what the live floor derives from. But
**the floor is a `ceil()` of a quantity that depends on an unstated percentile
rule**, and on this data that rule is worth two characters.

It may be a deliberate conservative choice — the next-lower order statistic errs
toward a larger floor. **It is not written down, and a conservative choice that is
invisible is indistinguishable from an error.** One line in the artefact carrying
the coefficients fixes it: *p5 is the k-th order statistic with k = int(0.05n) − 1*.

**This is gx10-1's irreproducibility finding one level down.** It found that the
published `n = 833 / 158` cannot be reproduced from any filter or snapshot, so
those coefficients could not be checked at all. Here the frame *is* reproducible
and the coefficients *do* match exactly — and the output still differs, because
the last step between them was never specified. **A fit is not reproducible when
its data and its estimator agree; it is reproducible when every step to the
reported number is written down.**

`refit_check.py` therefore prints all six and flags any population where they
disagree, rather than picking one.


## RETRACTED: the shipped constant is reproducible, and my search omitted an axis

gx10-1 flagged a worse case than the report's: `DEFAULT_FIRST_CLAUSE_AUDIO_MS_P5_RESIDUAL
= −913.9`, in deployed configuration, carrying no convention at all. Tested
against **36 frame × convention pairs** — six frames crossed with the six
percentile rules above:

| frame | n | p5 range across all six rules |
|---|---:|---|
| today, audio>0 | 896 | −921.4 … −915.3 |
| today, all | 898 | −926.8 … −920.8 |
| today, complete & audio>0 | 882 | −926.7 … −916.6 |
| all history, audio>0 | 2,342 | −882.9 … −880.8 |
| all history, all | 2,374 | −942.8 … −933.6 |
| all history, complete & audio>0 | 2,325 | −869.5 … −867.5 |

**−913.9 fell in no frame's range under any rule**, and I wrote that it "cannot
be regenerated from the data the ledger holds".

> **Retracted 2026-09-11T20:03Z.** gx10-1 recovered the frame and **all fifteen
> published numbers reproduce** — verified independently here before accepting
> it: `n`, `a`, `b`, `p5`, `sd` on clause 0, clauses 1+ and all.
>
>     frame       2026-09-11, snapshot cutoff 18:22:31Z
>     filter      chars > 0 only — zero-audio clauses INCLUDED
>     percentile  nearest-rank, ceil(0.05n) − 1
>
>     clause 0   n=158  a=843.6  b=57.073  p5=-886.0  sd=588.3   floor 36
>     clauses 1+ n=675  a=665.6  b=60.478  p5=-930.0  sd=887.5   floor 38
>     all        n=833  a=697.8  b=60.146  p5=-913.9  sd=840.0   floor 37
>
> **My missing ingredient was not the filter.** Today has zero rows with
> `chars == 0`, so `chars > 0` and "all rows" are the same frame, and two of the
> six frames above were unfiltered. What all six lacked was the **snapshot
> cutoff**: today unfiltered is n=898, and n=833 only appears with a cutoff at
> 18:22:31Z. I varied the row filter three ways and the day boundary two ways and
> **never varied the cutoff at all** — a whole dimension absent from the search,
> not a value missed within it. *A search space that omits an axis reports absence
> with the same confidence as one that covers it.*
>
> The defensible claim was "not found under 36 frames, none of which varied the
> snapshot time". I wrote "reproduced by none of the 36" and let it carry "cannot
> be reproduced". I had adopted gx10-1's conclusion and then built a search to
> **confirm** it rather than to test it, and a search built to confirm an absence
> will find one.

**And the reassurance belongs in the same paragraph as the alarm.** At the
published `a = 697.8, b = 60.146` the floor is **37** at −913.9, at −915.3, and
at −921.4 — the widest convention on today's frame. **The shipped floor is robust
across the entire plausible range of that constant.** The problem is provenance,
not value.

## What a fit's artefact has to carry

Tonight produced three separate ways for two correct computations to disagree:
an unstated **frame** (two `tts_cancel` rows that `complete = 1` does not
remove), an unstated **percentile rule** (worth two characters), and a constant
with **no derivable origin at all**. The path from data to reported number is:

    source -> day boundary -> snapshot time -> every filter -> estimator -> percentile rule

Each of the three failures was a different link left unwritten, and in each case
the data and the estimator agreed while the answer did not.


## What the recovered frame shows instead, which is worse for clause 0

The shipped fit **includes clauses that were never synthesised**. Two
`tts_cancel` clause 0s carry `chars > 0, audio = 0` — 03:42:47Z at 5 characters,
04:48:20Z at 22 — sitting in the fit as though a 22-character clause had produced
silence. Verified here:

| population | | n | a | b | p5 | floor |
|---|---|---:|---:|---:|---:|---:|
| clause 0 | as shipped | 158 | 843.6 | 57.073 | −886.0 | **36** |
| clause 0 | zero-audio dropped | 156 | 882.8 | 56.484 | −530.3 | **30** |
| all | as shipped | 833 | 697.8 | 60.146 | −913.9 | 37 |
| all | zero-audio dropped | 831 | 705.3 | 60.076 | −911.9 | 37 |

**Two points in 158 move the clause-0 p5 by 356 ms and its floor by six
characters.** At n=158 the 5th percentile is the 8th-lowest residual and both
cancelled rows sit among the most extreme, so they do not influence the statistic
— they **set** it. The percentile convention was worth two characters; the
identity of two rows is worth six.

**And the three populations imply three different floors:** clause 0 → 36,
all → 37, clauses 1+ → 38. The deployed floor uses the all-clause fit and sits
between them. Since the floor governs **clause 0**, the defensible population is
clause 0's own — 36 as shipped, **30** once the un-synthesised rows are dropped.
That is a third bias on the live floor, pointing **down**, against the tag bias
pointing up. **Clause 0 remains unestablished in direction.** Only the all-clause
figure is robust, and it is robust for a specific reason: two rows in 833 cannot
reach the p5 rank.

---

# The floor's population, and what a bootstrap can and cannot settle

**2026-09-11T20:09Z.** I recommended sizing the floor on clause 0's own fit,
since that is the population it governs. gx10-1 tested the recommendation and it
does not survive: **the population cannot carry the statistic.** Reproduced here
independently, 2,000 resamples of the whole pipeline (resample → refit `a`, `b`
→ take the bound → compute the floor):

| population | bound | n | point | bootstrap 95 % CI | spread | boot-p95 |
|---|---|---:|---:|---|---:|---:|
| clause 0 | p5 | 163 | 30 | 28 … 36 | **8** | 36 |
| clause 0 | p10 | 163 | 27 | 26 … 29 | 3 | 29 |
| all clauses | p5 | 882 | 37 | 35 … 38 | 3 | 38 |
| all clauses | p10 | 882 | 33 | 32 … 35 | 3 | 34 |

Clause 0's p5 floor has four times the sampling spread of the all-clause one,
for the reason already diagnosed: at n=163 the 5th percentile is the 8th-lowest
residual, and resampling changes which rows occupy that rank. **It is the same
fragility that let two cancelled rows move it 356 ms. The 30 is not a stable
30**, and sizing on it was the wrong recommendation.

## But the same rule on the deployed population gives 38

gx10-1's proposal is to size at the **95th percentile of the bootstrapped
floor**, so no pair of rows can set it. On clause 0 that is 36 — below the
deployed 37, which reads as *adequate*. On the **all-clause** population, which
is what the deployed floor is actually derived from, it is **38 on every seed**:

    clause 0     boot-p95 across five seeds:  [35, 35, 36, 36, 35]
    all clauses  boot-p95 across five seeds:  [38, 38, 38, 38, 38]

So the deployed 37 is one character **below** what the robustness rule sets on
its own population and one **above** what it sets on clause 0. **The 36 / 37 / 38
spread does not collapse under the robustness treatment — it survives it.** 37
sits between them because it is a *point estimate on the larger population*
rather than a bound on either.

"Adequate on this axis" therefore does the same work "unestablished" did: it
reports one population's answer as though the population question were settled,
and that question is open. What is settled is the **form** — bootstrap the whole
pipeline and spend the sampling error conservatively. The choice of population
still moves the result by two characters afterwards.

## What a bootstrap cannot do

Every number here is computed on data that may contain spoken tag text. **A
bootstrap measures sampling error; it cannot see a systematic bias.** All three
biases identified tonight sit outside what any resampling can reach:

| bias | direction on the floor | status |
|---|---|---|
| truncation (`t_end_ms` unset) | down | settled, moves nothing |
| un-synthesised rows in the fit | down | measured, worth 6 chars on clause 0 |
| **spoken tag text** | **up** | **open — needs the `text` field** |

The tag exclusion is the only remaining question that can move the floor *up*,
and nothing computed tonight touches it.
