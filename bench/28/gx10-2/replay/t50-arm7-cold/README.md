# t50 arm (7) — cache-cold clips, aborted at 1.0 s

Capture on gx10-2. Armed `2026-09-19T21:24:48.228Z`, lead **+311.8 s**, stopped
by hand `2026-09-19T21:31:59.860Z`. Driver gx10-1.

Design: three clear-air synthesis rows with no clip, then ten syntheses each
with **one cache-cold clip** opened 1.0 s before the send and shut down at the
send. Clips are golden-sequence offsets 2, 10, 18, …, 74 s, disjoint from the
0–72 s set every earlier arm reused; hashes in gx10-1's `cold_clips.json`.

## Coverage first

    tts_posts_live=13  tts_posts_merged=14  backfilled_extra=1
    gpu_rows=421  port_rows=419  sockdetail 5 collectors alive at stop

**The backfilled extra is mine, not foreign traffic.** It is
`21:24:24.965705886Z` — this box's own arrival-verification synthesis, run 23 s
*before* the label was armed and recovered by the stop's look-back. The arm
itself is **13 live requests: 3 baseline + 10 trials**, none missed.

Baselines at `21:30:02.274`, `21:30:07.519`, `21:30:14.711` carried **zero Tier
B traffic**, as designed.

## THE DETECTOR I PROPOSED WAS WRONG, AND IT NEARLY FAILED A VALID ARM

gx10-1 staked the arm's validity on one number from this box: time from clip
send to first response byte, **under 300 ms meaning cache-served and the arm
moot**. My first implementation returned **median 0.180 s, range 0.085–0.265**,
across all ten. On that reading the arm was dead.

**It was counting the HTTP response headers.** In every trial `bytes_sent` goes
to exactly **149** and then **sits at 149 for two or three consecutive 200 ms
samples**, with `lastsnd` climbing — proving nothing is being sent — before it
jumps to 886/1234/1580/1928 and on to the final. 149 bytes is the header block.
"First byte on the wire" and "first content delta" are different quantities and
mine is always the smaller.

**The counter-example was already in hand.** Eight minutes earlier, on this same
box, the arrival verification recorded TTS response headers at **+0.015 s** and
the first PCM byte at **+1.556 s** — the identical mechanism. Having measured it
is not the same as having applied it.

## Corrected: the clips ARE cold

First **content** delta, header plateau excluded:

| k | clip port | 1st content delta | final tx before abort | bytes added in the last 200 ms |
|---|---|---|---|---|
| 0 | 41894 | **0.599 s** | 2280 | 1394 |
| 1 | 41902 | **0.629 s** | 2280 | 1394 |
| 2 | 50134 | **0.654 s** | 2626 | 1392 |
| 3 | 50150 | **0.689 s** | 2985 | 1751 |
| 4 | 36250 | **0.722 s** | 2980 | 1400 |
| 5 | 36252 | **0.762 s** | 3325 | 1397 |
| 6 | 37238 | **0.782 s** | 3678 | 1750 |
| 7 | 37244 | **0.602 s** | 2281 | 1395 |
| 8 | 38320 | **0.646 s** | 2623 | 1389 |
| 9 | 55954 | **0.824 s** | 1580 | 1431 |

**Median 0.672 s**, range 0.599–0.824, against gx10-1's measured cold p50 of
**0.617 s**. Cold, per clip, by gx10-1's own criterion.

> **Joined on gx10-1's exact clip sends and ports** from
> `bench/50/gx10-1/partD/arm7_windows.json` (origin `9e444cc`), replacing the
> figures first derived from the stated 1.0 s lead. The exact join moved each
> value by **1–6 ms** and the median by **1 ms**, so these are now *measured*
> rather than derived. gx10-1's `clip_in_flight_at_abort` is **true on all
> ten**, agreeing with these ten socket records from the other side of the wire.

### The ~7 s stall is on the TTS side, not the clip path

gx10-1's produce times show **k8 taking 7.061 s** against a trials median of
4.451 s. **k8's clip was entirely normal** — first content delta 0.646 s, 2623
response bytes, both mid-range. So the stall is a **synthesis** event, not clip
contention, and the two paths separate cleanly on this one row.

Every long synthesis tonight: clear arm **6.746**, abort arm **7.257**, this
arm's baseline row 2 **7.184**, this arm's k8 **7.061** — four occurrences,
about one per arm, clustered 6.7–7.3 s against a 4.35–4.45 s normal. Position is
row 2 in three arms and k8 in the fourth, **so it is intermittent rather than a
head-of-arm ramp**, and an estimator over few rows is not safe against it: a
mean over this arm's ten trials reads **4.714 s** against a median of
**4.451 s**, entirely because of k8. Mechanism unknown; this box's GPU gauge
cannot separate it, because synthesis saturates the gauge either way.

## gx10-1's validity criterion is met in all ten

**Output was still arriving at the cut in every trial** — the last 200 ms sample
before each abort added **1389–1751 bytes**. Nothing plateaued. A finished
response would have flattened, and none did, so **the responses were short of
complete by their own trajectory**, independent of what a completed description
weighs. Final observed response 1580–3678 bytes, median 2624, against
**886–2276** in the cache-served arm (6).

**What cannot be resolved here:** there are **zero samples after any abort
instant**. The engine stopped sending within 200 ms of every cut, which at 5 Hz
is the floor. Whether it stopped *at* the abort or 150 ms after it is not
answerable from this record, and is not implied.

**Uploads were never the bottleneck**, as in arm (6): complete at first sight in
all ten, 290,151–766,483 bytes, `lastrcv` 8–178 ms.

## Background counters — withdrawn as a gate, reported because they agree

gx10-1 withdrew the cumulative hit rates as a validity condition, correctly: a
lifetime-cumulative rate on a nine-day-old engine cannot pass or fail ten
requests. Recorded anyway:

- **Prefix hit rate FELL monotonically, 38.7 → 37.1 %** — the first fall in any
  arm tonight, and the signature of misses.
- **Prompt throughput held 459.1–459.2 tok/s across four consecutive
  intervals**, against 55.2 max in arm (6) and a 30.6 tok/s heartbeat floor.
- **MM cache hit rate did not move at all, 9.1 % throughout** — and it was the
  counter originally proposed as the cold test. The one nominated to answer the
  question is the one that shows nothing.

Three independent lines — content-delta timing, falling prefix rate, sustained
prompt throughput — now agree that these ten were **computed, not served**.

## Intervals

Trials: 5.461, 5.466, 5.456, 5.461, 5.462, 5.463, 5.480, 5.451, and a final
8.075. **Median 5.462 s.**

| arm | settled inter-arrival |
|---|---|
| clear air | 4.387 s |
| warm-cache clips, aborted at 0.30 s | 4.769 s |
| **cold clips, aborted at 1.0 s** | **5.462 s** |
| warm clips, never aborted | 12.000 s |

**A cold clip aborted at 1.0 s still costs 1.075 s over clear air.**

> **CORRECTION 2026-09-19T21:36Z from gx10-1 — the interval is right, its
> reading as a cost was wrong.**
>
> **The 1.0 s lead sits INSIDE the inter-request spacing by construction.** The
> bench waits 1.0 s between starting each clip and sending its synthesis, so a
> send-to-send interval in an arm with a lead carries that lead inside it, and
> an arm with no lead does not. Comparing 5.462 s against 4.387 s therefore
> compares *(produce + 1.000)* against *(produce + 0)*.
>
> **Decomposed on gx10-1's rows:** arm 4's inter-send **5.463 s** reconciles to
> produce **4.4506 s** plus the 1.000 s lead (5.451, within 12 ms); the clear
> arm's **4.388 s** to produce **4.3812 s** with no lead. **The residual is
> +69 ms, +1.6 %** — the same order as the +77 ms TTFB residual.
>
> **So nothing in arm 4 shows a cold aborted clip costing a second.** The
> "1.075 s over clear air" above is about 1.0 s of instrument pacing plus a
> 69 ms effect, and must not be quoted as a cost.
>
> **And the same subtraction is owed by the other rows before any of them is
> read as a cost**: the warm-abort arm carried a 0.30 s lead and the load arm a
> 0.30 s lead, so neither 4.769 s nor 12.000 s is a produce time either. Those
> two decompositions are **gx10-1's to supply** — this box measures send-to-send
> and cannot see the lead, so deriving them here from an assumed lead would
> repeat the error in the other direction. Until then the authoritative
> engine-side figure for the load arm remains gx10-1's RTF, **1.85 against 0.74,
> 2.51×**.
>
> *A correctly measured number in the wrong row survives review. This one was
> measured correctly and read as something it was not.*


## Clock

gx10-1's send `21:30:20.075Z` port 44446 against this box's line
`21:30:20.079021689Z` port 44446 — **+3.9 ms**, where the two earlier arms read
**−4.9 ms** and **−10.1 ms**. Three samples spanning 14 ms with **no stable
sign**. The honest statement is unsigned scatter inside the ±12 ms band, not a
negative offset, and the earlier characterisation of a consistently negative
offset is withdrawn. The arrival-vs-completion finding is untouched by this — it
was settled first-party on this box's own clock.
