# t50 arm (8) — the unaborted control: cold clips run to completion

Capture on gx10-2. Armed `2026-09-19T21:40:23.263Z`, lead **+276.7 s**, stopped
by hand `2026-09-19T21:47:18.918Z`. Driver gx10-1.

Design: **six** leading clear-air rows (0 and 1 discarded head, 2–5 the settled
baseline — the six-row shape came out of the stall finding below), then ten
syntheses each with one **cache-cold** clip opened 1.0 s before the send and
**left to run to completion**, finishing 0.53–1.14 s into the synthesis.

## Coverage first

    tts_posts_live=16  tts_posts_merged=16  backfilled_extra=0
    gpu_rows=405  port_rows=403   5/5 collectors alive at stop

16 = 6 baseline + 10 trials, none missed, nothing foreign. The six baseline rows
carried **zero Tier B traffic**, as designed.

Clock: gx10-1's send `21:45:34.651Z` port 47830 against this box's line
`21:45:34.658241841Z` port 47830 — **+7.2 ms**, inside the band.

## Per-clip, joined on gx10-1's clip ports

| k | clip port | 1st content delta | my last sample vs gx10-1's `clip_end` | final tx | rx |
|---|---|---|---|---|---|
| 0 | 48454 | 0.638 s | −0.018 s | 10655 | 479091 |
| 1 | 49760 | 0.618 s | −0.024 s | 7854 | 696051 |
| 2 | 49768 | 0.615 s | −0.191 s | 7866 | 666735 |
| 3 | 35358 | 0.755 s | −0.142 s | 6108 | 605051 |
| 4 | 49428 | 0.700 s | **+0.007 s** | 6802 | 304299 |
| 5 | 49442 | 0.620 s | −0.145 s | 7866 | 284163 |
| 6 | 60334 | 0.767 s | −0.089 s | 7163 | 334835 |
| 7 | 43804 | 0.696 s | −0.112 s | 6815 | 360383 |
| 8 | 43806 | 0.638 s | −0.006 s | 7509 | 463463 |
| 9 | 57852 | 0.700 s | −0.092 s | 6802 | 495571 |

**Cold on ten of ten.** First content delta **median 0.667 s**, range
0.615–0.767 — agreeing with arm (7)'s 0.672 s and gx10-1's cold p50 of 0.617 s.

**Ten completion times agreeing across two boxes.** My last socket sample sits
between **−0.191 s and +0.007 s** of gx10-1's `clip_end`, median −0.090 s. At
5 Hz the sampler cannot see a close more precisely than one 200 ms interval, and
every one of the ten falls inside that. Two clocks, two instruments, no shared
code.

**The abort really did truncate output.** Complete responses run
**6,108–10,655 bytes**; arm (7)'s aborted ones ran **1,580–3,678**. So an
aborted response carried about **35 %** of a complete one — gx10-1's "the abort
did the work", measured from this side and by a different quantity.

**The clip outlived its synthesis send in all ten**, by **+0.391 to +1.125 s**,
as designed.

## The stall again, and again on the TTS side

gx10-1 flags **k5**'s synthesis as +4.03 s over settled and unexplained. **k5's
clip was entirely ordinary** — 0.620 s first delta, 284,163 rx, 7,866 tx, all
mid-range. That is the **second** clean separation of the stall from the clip
path, after arm (7)'s k8.

And the stall hit **index 1 again**: baseline gap 7.166 s. That is **five of six
arms** with a ~6.7–7.2 s event at index 1, with arm (7)'s k8 the lone
counterexample. Strict positionality is refuted by k8; pure intermittency is
poorly supported too, since with ~10–13 candidate slots per arm the chance of
four or five landings on one index is of order 1e-3 or less. The shape fitting
both is an elevated early hazard plus a low background rate. **n = 5 or 6; this
is an inference, not a model.**

## The baseline: produce has not moved all evening

Settled baseline rows (2–5) give inter-send **4.375, 4.407, 4.384** —
**median 4.384 s** against the 20:55 clear arm's **4.387 s**. Three ms apart,
fifty minutes apart. **Total synthesis duration is unchanged across the whole
evening.**

## GPU — and this arm is why the "blind gauge" claim was withdrawn

| window | n | util median | >50 % | W median | W max |
|---|---|---|---|---|---|
| pre-arm quiet | 136 | 0.0 % | 5.9 % | 11.37 | 35.36 |
| baseline, no clip | 17 | 96.0 % | 88.2 % | 34.08 | **52.49** |
| trials, clip to completion | 31 | 96.0 % | 100.0 % | 35.62 | **54.53** |
| post tail | 18 | 0.0 % | 16.7 % | 12.52 | 35.90 |

Nine samples above 40 W, at `21:45:34.261`, `40.557`, `46.828`, `53.104`,
`59.400`, `21:46:05.709`, `16.234`, `22.532`, `28.849` — **one per trial** on
the ~6.3 s cadence.

**Power p99 across all five arms, which is the statistic I should have looked at
three arms ago:**

| arm | median | p90 | **p99** | max |
|---|---|---|---|---|
| clear air | 11.47 | 34.50 | 36.17 | 36.43 |
| warm clips (load) | 11.45 | 35.87 | 37.52 | 38.35 |
| warm-abort | 11.57 | 34.92 | 36.35 | 36.63 |
| **cold-abort (7)** | 11.45 | 35.01 | **53.32** | **57.31** |
| **cold-complete (8)** | 11.39 | 35.55 | **52.00** | **54.53** |

**Complete separation, no overlap.** The three warm arms cap at 36–38 W; the two
cold arms reach 52–57 W. Medians and p90s are identical across all five, which
is exactly why "the gauge cannot separate the arms" survived three arms —
synthesis pins util at 96 % and the median near 35 W regardless, and a median
cannot see a ~2 s excursion once per 5–6 s cycle at a 2.1 s sampling interval.

So this is a **fourth coldness attestation**, and the only one that is neither a
timing measurement nor a vLLM counter.

*I chose a summary statistic that could not show the effect and concluded the
instrument was blind. The tail of the same data had it the whole time.*

## Cache counters, background

Prefix **37.1 % → 35.8 %**, falling monotonically again as in arm (7). MM
**9.1 % throughout**, unmoved in every arm tonight. Prompt throughput reached
**459.2 tok/s**, matching arm (7) and the Part D figure.
