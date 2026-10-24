# 265: the engine barrier's bound is set from the measured loads, not inherited

Box: gx10-1 (`deploy/`, the brain unit). Brief:
`docs/tasks/265-the-barrier-bound-from-the-measured-loads.md`.
Serves `docs/architecture/personality.md` section 12 (the body plan's boot: the
brain waits for its engines); no row moves. The engine is NOT stopped for any
part of this; no `docker exec`, no Pi, no other box. Worked 2026-10-24T00:50Z-.

**Trees.** Built from `origin/main` `5b808bda` (tree `b9781222`), branch `b265`
in `/home/ryan/b265/wt`. The live tree `/home/ryan/Repos/Hexapod` is
`5218e98b` (tree `ea043dae`) and is read-only here; every citation and every
record line below is read from `origin/main`, not from the live checkout.

> **AMENDED 2026-10-24 BY RESULTS 270 -- SEE SECTION 6, THE RETRACTION, AT THE
> END OF THIS FILE.** Nothing above or below it is altered or removed: every
> figure, every correction and every sentence of the original stands as
> written, which is this repo's house rule for a retraction. Section 6 records
> what was withdrawn (an attribution carried in session messages, **not** in
> this file), what this file said instead, and the one thing that did NOT
> change -- the bound.

---

## 1. THE RULE, WRITTEN BEFORE THE FIGURES

This section is **commit 1 of this branch**, and nothing below it existed when
it was committed. No maximum, mean, spread or quantile of the population had
been computed when this was written -- that is the whole point of the brief's
"written before the figure", because a rule chosen after seeing the
distribution is fitted to it and bounds nothing.

### 1.1 The one definition of a cold load

**A cold load is `serve line minus container start`:** the engine container's
own `.State.StartedAt` from `docker inspect` subtracted from the timestamp the
ENGINE itself prints on the line that says it is serving. Both ends are stamps
written by the subject -- the docker daemon for one, the engine's own logger
for the other -- and neither is a poll.

The two instruments I did NOT use, and why (243 found three "it's up" readings
disagreeing by hundreds of seconds, so naming one is half the task):

* `tools/four_gates.sh:932` is a `docker inspect` of container STATE. It does
  not wait for anything, so it cannot time a load at all.
* `tools/window_receipt.sh:373-382` does wait, on a serve line newer than the
  start, but `:373` prints `~$((i*6))s` -- a **poll grid, not a clock**. Any
  figure taken from it is quantised to 6 s. Where a figure below comes from
  that reader it is marked and its 6 s quantisation is named.

This definition is deliberately the **conservative** end of the three. The
barrier does not start when the container starts; it starts when
`brain.service` starts, which is at or after the container start. So
`serve - container_start` is greater than or equal to the wait the barrier
actually has to outlast, and a bound derived from it errs long, which is the
safe direction.

### 1.2 The bound rule

> **The bound is `ceil(1.5 x max(P))`, expressed in the barrier's own unit
> (probes), where `P` is the population of cold loads as defined in 1.1 --
> PROVIDED `P` is admissible by 1.3. It is not a quantile, and it is not
> `max + spread`.**

**Why that function and not a quantile.** A quantile below 1.0 is wrong by
construction here: every load above the quantile is a load the barrier kills.
A bound is a worst case, so the only statistic of `P` that can anchor it is
`max(P)`.

**Why a multiplier on the max and not the observed spread.** The spread
between loads taken in the SAME regime is sampling noise, and the barrier's
exposure is not sampling noise -- it is regime shift. The engine mmaps a
26.82 GiB PLE table under `VLLM_PLE_CPU_OFFLOAD=1`; a bulk NVMe write evicts
that table from the page cache, and a load that has to fault it back in is a
different process from a load that finds it resident. "Was the box loaded" and
"was the page cache warm" are two different columns, and a margin derived from
the spread of loads that all share one value of both columns is a margin
measured in the wrong regime. 1.5x is therefore a margin for the regime we
have never sampled, not for the noise we have.

**What it protects against:** killing a load that was going to succeed. That
is the expensive error.

**What it costs when the bound is too small:** the barrier refuses, the brain's
start fails, `Restart=on-failure` with `RestartSec=5s` tries again -- about ten
minutes of the robot absent per cycle, and because an attempt costs 603-1860 s
against `StartLimitIntervalSec=10s`, the limiter can never accumulate its five
attempts, so this LOOPS until an operator ends it (`deploy/brain.service`, THIS
CLOCK, NOT StartLimitBurst; the unit records exactly this happening on
2026-10-08, ended by an operator and not by systemd).

**What it costs when the bound is too large:** an engine that is genuinely dead
is waited on for longer before the barrier names it. The robot is absent either
way in that case, so this error costs delay in the diagnosis and nothing in
availability. It is bounded above by `TimeoutStartSec`.

The loss is therefore strongly asymmetric -- a false kill loops, an over-wait
only delays -- which is the second reason the function is `max x k` with
`k > 1` rather than any central or quantile statistic.

### 1.3 Admissibility: when the distribution may NOT set the bound

`max(P)` is only a worst case over the regimes `P` actually samples. So:

> **`P` is admissible only if it contains at least one load in each of the
> three regimes the barrier has to survive -- (a) idle box, page cache warm;
> (b) box under concurrent load; (c) page cache cold for the PLE table, i.e.
> after an eviction -- AND at least three loads in whichever of those regimes
> is the slowest, because a maximum over a single observation carries no
> information about its own variability.**
>
> **If `P` is not admissible, the distribution does not bound the barrier and
> THE BOUND IS NOT MOVED.** The result is then this rule, the stated `n` per
> regime, and the schedule that fills the empty regimes -- which is what the
> brief's step 2 asks for in that case.

### 1.4 What I already knew when I wrote this, stated plainly

Honesty about the pre-registration: I had NOT computed any statistic of `P`
when the above was written, but I was not blind to individual values. The task
prompt handed me 243's headline figures (five cold loads, worst 554.7 s,
tonight's 507.214 s), and `deploy/brain.service`'s `TimeoutStartSec` comment --
which I had to read to find the bound at all -- names 243 step 0's three loads
by value. So the claim this section makes is the narrower one: **the function,
its justification, the cost asymmetry and the admissibility clause were chosen
from the loss structure and from the regime list, and were fixed in git before
any summary statistic of the population was computed.** They were not fitted to
a distribution, because the distribution had not been assembled.

Section 2 and everything after it is commit 2.

---

## 2. THE POPULATION

### 2.1 The command, not a description of it

The engine's cold loads are in the engine's own container log. The container
(`qwen38-flash`) was created `2026-10-02T20:53:06.157913724Z` and has
**never been recreated** (`RestartCount 0`), so its json log is continuous
from its first start to now -- 499,524 lines. Each `docker start` re-execs the
API server as pid 1, so one vLLM banner line = one container run.

```
docker inspect -f '{{.State.StartedAt}} {{.State.Status}} {{.RestartCount}} {{.Created}}' qwen38-flash
  -> 2026-10-23T23:22:32.528095489Z running 0 2026-10-02T20:53:06.157913724Z

docker logs -t qwen38-flash 2>&1 | grep -c ''                    # 499524
docker logs -t qwen38-flash 2>&1 \
  | grep -nE 'api_utils\.py:272\] non-default args|INFO: +Application startup complete\.|weight_utils\.py:866\]|default_loader\.py:[0-9]+\] Loading weights took|model_runner\.py:[0-9]+\] Model loading took|core\.py:[0-9]+\] init engine|Multi-modal warmup completed in'
  -> 346 lines: 45 START, 42 SERVE, 90 RAM (2 a boot), 43 WLOAD, 42 init, 42 mm
```

`docker logs` is read-only. No `docker exec`, no engine stop, no restart of
anything; the engine was serving throughout and is serving now.

The record was searched too, narrowly, for loads of **this** engine not in
that log:

```
grep -rnE '(5[0-9]{2}|6[0-9]{2})\.[0-9]+ ?s' docs/results/243-*.md docs/results/194-*.md
grep -rn 'cold load' docs/results/243-*.md
```

### 2.2 n, and the three counts that are not n

| count | value | what it is |
|---|---|---|
| container runs in the log | **45** | one vLLM banner each |
| runs that reached the serve line | **42** | **this is n** |
| runs that never served | **3** | 2026-10-08T01:56:20, 2026-10-14T14:36:46, 2026-10-16T05:34:50 |

**n = 42.** 243 reported the population as five ("Five cold loads is the whole
population", `docs/results/243-the-brain-waits-for-its-engine-before-it-serves.md:638`).
It is 42. 243 was not wrong about what it measured -- it measured loads it
could pair with a container or journal start stamp -- but it was wrong that
those were the whole population, and the number it set the margin against was
drawn from a sample 12% the size of the record.

### 2.3 The table

Load = serve line minus container start (definition 1.1). **Bold** rows are
the six where BOTH ends exist as stamps; `*` rows add the largest measured
`StartedAt` -> banner offset (see 2.4) to the banner-to-serve span.

| # | container start (banner, UTC) | banner->serve | load (defn 1.1) | `Loading weights` | `init engine` | mm warmup | avail RAM GiB | box |
|---|---|---|---|---|---|---|---|---|
| 1 | 2026-10-02T20:55:12 | 578.415 | 584.464* | 446.58 | 76.75 | 15.48 | 32.71 | mid-session |
| 2 | 2026-10-08T01:56:20 | **never served** | -- | 476.04 | -- | -- | 41.02 | reboot +0.0 min |
| 3 | 2026-10-08T02:05:06 | 571.140 | 577.189* | 501.76 | 22.26 | 13.30 | 39.95 | reboot +8.8 min |
| 4 | 2026-10-10T00:17:01 | 530.988 | 537.037* | 451.15 | 24.90 | 19.47 | 30.86 | mid-session |
| 5 | 2026-10-10T03:54:02 | 547.651 | 553.700* | 473.40 | 23.74 | 15.14 | 37.02 | mid-session |
| 6 | 2026-10-12T21:26:20 | 530.232 | 536.281* | 459.40 | 22.01 | 14.16 | 37.44 | mid-session |
| 7 | 2026-10-12T21:46:10 | 507.095 | 513.144* | 434.64 | 22.23 | 15.38 | 37.35 | mid-session |
| 8 | 2026-10-13T00:27:23 | 534.201 | 540.250* | 458.72 | 24.91 | 16.46 | 38.95 | mid-session |
| 9 | 2026-10-13T02:55:51 | 546.399 | 552.448* | 472.51 | 24.58 | 15.51 | 39.16 | mid-session |
| 10 | 2026-10-13T05:23:58 | 522.295 | 528.344* | 453.55 | 22.56 | 12.66 | 39.25 | mid-session |
| 11 | 2026-10-13T07:44:31 | 546.517 | 552.566* | 474.84 | 23.80 | 14.20 | 39.49 | mid-session |
| 12 | 2026-10-13T09:38:36 | 534.010 | 540.059* | 464.08 | 22.65 | 13.25 | 39.23 | mid-session |
| 13 | 2026-10-13T12:15:15 | 529.194 | 535.243* | 461.45 | 22.00 | 12.27 | 39.8 | mid-session |
| 14 | 2026-10-13T15:51:50 | 555.405 | 561.454* | 481.70 | 25.03 | 14.27 | 38.96 | mid-session |
| 15 | 2026-10-13T18:14:44 | 544.864 | 550.913* | 475.31 | 22.91 | 12.34 | 39.63 | mid-session |
| 16 | 2026-10-13T20:38:25 | 553.300 | 559.349* | 479.56 | 25.91 | 13.33 | 39.64 | mid-session |
| 17 | 2026-10-13T22:54:17 | 541.481 | 547.530* | 467.97 | 24.15 | 15.04 | 38.95 | mid-session |
| 18 | 2026-10-14T01:27:43 | 526.184 | 532.233* | 455.18 | 22.45 | 15.09 | 38.7 | mid-session |
| 19 | 2026-10-14T03:27:09 | 526.819 | 532.868* | 453.87 | 23.81 | 14.39 | 38.9 | mid-session |
| 20 | 2026-10-14T08:01:58 | 524.054 | 530.103* | 454.58 | 22.43 | 13.84 | 39.23 | mid-session |
| 21 | 2026-10-14T14:16:39 | 521.564 | 527.613* | 452.16 | 22.21 | 13.49 | 37.95 | mid-session |
| 22 | 2026-10-14T14:36:46 | **never served** | -- | -- | -- | -- | 38.49 | mid-session |
| 23 | 2026-10-14T15:37:23 | 524.719 | 530.768* | 451.57 | 24.92 | 14.12 | 39.08 | mid-session |
| 24 | 2026-10-14T20:30:36 | 546.412 | 552.461* | 470.25 | 28.39 | 13.50 | 38.43 | mid-session |
| 25 | 2026-10-14T21:40:51 | 548.309 | 554.358* | 472.01 | 25.84 | 15.78 | 38.47 | mid-session |
| 26 | 2026-10-15T00:26:18 | 546.188 | 552.237* | 471.50 | 24.95 | 15.21 | 38.74 | mid-session |
| 27 | 2026-10-15T03:29:46 | 534.104 | 540.153* | 458.63 | 28.08 | 13.11 | 38.36 | mid-session |
| 28 | 2026-10-15T19:26:00 | 534.218 | 540.267* | 459.49 | 26.74 | 13.23 | 37.26 | mid-session |
| 29 | 2026-10-15T22:25:16 | 530.674 | 536.723* | 458.97 | 23.50 | 13.90 | 37.29 | mid-session |
| 30 | 2026-10-16T00:30:23 | 537.659 | 543.708* | 468.58 | 22.55 | 13.27 | 39.13 | mid-session |
| 31 | 2026-10-16T01:59:30 | 540.915 | 546.964* | 467.30 | 24.69 | 15.05 | 38.58 | mid-session |
| 32 | 2026-10-16T05:20:41 | 554.897 | 560.946* | 479.23 | 23.10 | 15.81 | 36.42 | mid-session |
| 33 | 2026-10-16T05:34:50 | **never served** | -- | -- | -- | -- | 36.75 | mid-session |
| 34 | 2026-10-16T05:51:13 | 540.226 | 546.275* | 468.46 | 22.50 | 13.79 | 37.67 | mid-session |
| 35 | 2026-10-16T10:51:44 | 526.372 | **531.999** | 453.34 | 25.44 | 13.26 | 38.07 | mid-session |
| 36 | 2026-10-16T20:11:40 | 540.131 | **545.485** | 468.60 | 24.49 | 13.82 | 35.74 | mid-session |
| 37 | 2026-10-18T21:15:04 | 537.869 | 543.918* | 463.15 | 24.73 | 14.91 | 41.35 | reboot +1.0 min |
| 38 | 2026-10-19T16:25:12 | 542.278 | 548.327* | 467.18 | 24.65 | 15.06 | 35.09 | mid-session |
| 39 | 2026-10-22T08:16:49 | 530.223 | **536.272** | 460.18 | 21.77 | 13.34 | 41.47 | reboot +0.4 min |
| 40 | 2026-10-22T11:15:08 | 537.554 | **542.841** | 467.28 | 23.07 | 13.83 | 37.59 | mid-session |
| 41 | 2026-10-22T13:01:44 | 526.745 | **532.213** | 452.86 | 24.36 | 15.33 | 38.22 | mid-session |
| 42 | 2026-10-22T16:25:34 | 531.564 | 537.613* | 458.38 | 25.23 | 14.00 | 37.15 | mid-session |
| 43 | 2026-10-23T05:00:58 | 549.565 | 555.614* | 474.08 | 24.86 | 16.53 | 37.6 | mid-session |
| 44 | 2026-10-23T08:17:35 | 528.321 | 534.370* | 452.95 | 23.25 | 17.52 | 38.21 | mid-session |
| 45 | 2026-10-23T23:22:37 | 502.210 | **507.213** | 433.50 | 21.62 | 14.04 | 38.65 | mid-session |

### 2.4 The one imputed term, and its size

Only the CURRENT run's container start is readable (`docker inspect` keeps one
`StartedAt`). For the other 44, the earliest stamp in hand is the engine's own
banner. The gap between them is measured where the record kept a start stamp:

| boot | `StartedAt` | banner | offset | source of the start stamp |
|---|---|---|---|---|
| 35 (10-16) | 10:51:39.036 | 10:51:44.663 | 5.627 s | `docs/results/194-the-qad-nvfp4-engine-swap.md:978` |
| 36 (10-16) | 20:11:35.336 | 20:11:40.690 | 5.354 s | `docs/results/194-the-qad-nvfp4-engine-swap.md:1447` |
| 39 (10-22) | 08:16:43.038 | 08:16:49.087 | 6.049 s | `docs/results/243-...:192` |
| 40 (10-22) | 11:15:02.834 | 11:15:08.121 | 5.287 s | `docs/results/243-...:193` |
| 41 (10-22) | 13:01:38.944 | 13:01:44.412 | 5.468 s | `docs/results/243-...:194` |
| 45 (10-23) | 23:22:32.528 | 23:22:37.531 | **5.003 s** | measured here, `docker inspect` |

Range **5.003-6.049 s** over 6 pairs. The **largest** is used for every
imputed row, because the imputation sits inside a bound and an imputation that
errs short is the dangerous direction. The error this introduces is at most
1.0 s on a ~550 s figure, **0.2%**.

Two checks that the imputation is sound, both against figures measured by
someone else from the other end:

* boot 45: 502.210 + 5.003 = **507.213 s**; 243 measured **507.214 s** from
  `StartedAt` (`docs/results/243-...:477`). Agreement to 1 ms.
* boot 36: 540.131 + 6.049 = **546.180 s** imputed; 194 measured **545.49 s**
  from the container's own stamps (`docs/results/194-...:1447`). The
  imputation is 0.69 s LONG, i.e. conservative, as designed.

### 2.5 What 243 named, re-derived here rather than copied

| 243's figure | 243's line | re-derived here | verdict |
|---|---|---|---|
| 507.214 s (2026-10-23) | `:477` | 507.213 s (boot 45) | **confirmed** |
| 536.27 s (2026-10-22 08:16) | `:192` | 536.272 s (boot 39, 530.223 + 6.049) | **confirmed** |
| 542.84 s (2026-10-22 11:15) | `:193` | 542.841 s (boot 40, 537.554 + 5.287) | **confirmed** |
| 532.21 s (2026-10-22 13:01) | `:194` | 532.213 s (boot 41, 526.745 + 5.468) | **confirmed** |
| 561.14 s (2026-10-10 00:25) | `:195` | not a load: span from a `docker stop` | 243 says so itself at `:672`; **excluded** |
| "worst measured cold load 554.7 s" | `:486`, `:1127` | **584.464 s** over n=42 | **CORRECTED** |
| "five cold loads is the whole population" | `:638` | 42 served loads, 45 starts | **CORRECTED** |

### 2.6 One load in the record EXCLUDED, with the reason

`docs/results/194-the-qad-nvfp4-engine-swap.md:970-971,1377` carries a
**624.963 s** load (10:40:09.444Z -> 10:50:34.406864934Z). It is **not in this
population**, and the reason is not its size: it is a **different model** --
the b12x candidate stand-in, whose phase profile is `init engine` 415.09 s and
`Loading weights` 116.86 s, the inverse of this engine's (~24 s and ~460 s).
It is a different subject, in a different container, and it is not the engine
`BRAIN_TIER_A_URL` dials.

**It is worth naming anyway, because it exceeds the bound this task is
setting.** 624.963 s is above the OLD bound of 603.6 s by 21.4 s and below the
new one. That candidate occupied Tier A's role while it ran, so had the brain
barriered on it, the barrier would have refused a load that completed.

### 2.7 Cold against warm: the discriminator is structural, and it is measured

This is the brief's warning -- a warm restart in the population biases the
bound DOWN. **There is no warm restart in this population, and there cannot
be one on this box.** The engine prints the discriminator itself, once per
boot, at `weight_utils.py:866`:

```
Filesystem type for checkpoints: EXT4. Checkpoint size: 98.57 GiB. Available RAM: 38.03 GiB
```

**Checkpoint 98.57 GiB; available RAM 30.86-41.47 GiB at every one of the 45
starts** (the `avail RAM` column above; 43 distinct values, none above
41.47). The checkpoint is 2.4x the largest available RAM ever recorded here,
so the page cache cannot hold it and **every load reads the weights off NVMe**.
That is why `Loading weights` is 433.50-501.76 s in every row and why the
total never drops below 507 s: the fast regime does not exist.

**This corrects a premise in the brief and in my own rule.** The brief (and
the prompt that carried it) says the 26.82 GiB PLE table is evicted by a bulk
NVMe write, so "a load after an eviction is the slow tail nobody has sampled."
The table is a 26.82 GiB mmap and can be resident; the 98.57 GiB checkpoint
cannot. So the post-eviction regime is not an unsampled tail -- **it is the
only regime, and all 42 loads are in it.** A bulk NVMe write cannot make the
read colder than it already is every time.

Weights are **76.4-86.9%** of each load (median **85.5%**), so the variation
in the total is almost entirely variation in one NVMe read. The 76.4% is boot
1 and the outlier is not the read -- it is that boot's 76.75 s of compilation
(3.1). CORRECTED IN DRAFT: I first wrote 85.8-87.9% here from three rows
instead of all 42, which is the pool-for-population fault, and the one row it
excluded is the row the bound is set from.

### 2.8 "Was the box loaded", honestly

Two columns, as the brief asks, not one:

* **Page cache warm?** NO, on all 45, measured per boot (2.7). A constant
  column, and it is the slow value.
* **Box under concurrent load?** **NOT RECORDED PER BOOT, and not
  reconstructible.** No instrument sampled CPU, GPU or NVMe contention during
  these 45 starts; the engine's own log does not carry it. What can be said
  from stamps: four starts are within minutes of a host reboot
  (`last -x reboot`: 2026-10-08 01:56, 10-12 19:26 and 20:12, 10-18 21:14,
  10-22 08:16), and three of those served -- boots 3, 37 and 39 at
  **577.189 / 543.918 / 536.272 s**. Those are starts with nothing else up at
  all, and they sit **inside the body of the distribution, not at its fast
  edge** -- 37 and 39 are near the median, 3 is the second slowest. So the
  population is not a sample of "idle only", and an idle box is not where the
  fast loads are.

I am not going to dress the mid-session rows up as a measured "under load"
arm. What they are is: the rest of the stack (brain, perception, the speech
arm) was up and the box was being worked on. That is the condition the robot
actually restarts under, and it is 38 of the 42 rows.

### 2.9 The arithmetic

```
n = 42                        (each row's own offset where measured, 6.049 s
                               imputed elsewhere -- section 2.4)
min  507.213 s (boot 45)      max  584.464 s (boot 1)
mean 543.179 s   sd 14.379 s  p50 541.554 s
p90  558.976    p95 561.429   p99 581.481
loads exceeding the old 603.6 s bound: 0
loads within 30 s of it: 2  (584.464, 577.189)
```

The two slowest loads are slow for **two different and independent reasons**,
which is what makes the tail wider than the sample:

* boot 1 (584.464 s) -- `init engine` **76.75 s** against a 21.62-28.39 s body
  everywhere else. That is a **cold torch.compile cache**: the first boot of
  this container paid the compilation, and 194 saw the same thing from the
  other side (`0 cached`, 2,350 compilations, `docs/results/194-...:1377`).
* boot 3 (577.189 s) -- `init engine` 22.26 s, ordinary, and the **slowest
  weight read in the record, 501.76 s**.

**So the component maxima, each from a real load in this record:**

```
weights       501.76 s   (boot 3)
init engine    76.75 s   (boot 1, cold compile cache)
mm warmup      19.47 s   (boot 4)
remainder      39.61 s   (total - the three above; range 33.05-39.61 over n=42)
                ------
               637.59 s  banner -> serve
  + 6.049 s container offset
              = 643.63 s
```

**643.63 s is 40.0 s ABOVE the old bound of 603.6 s.** Nothing has to get
worse for the barrier to kill a legitimate load; a load that is compile-cache
cold AND on the slowest weight read -- two things the record has each seen,
and which have no reason to be mutually exclusive -- is already over.

### 2.10 The margin, before

The barrier's wall bound is **603.6 s** (243 section 2.7, seven measured
cycles). Against the measured worst load:

```
603.6 - 584.464 = 19.136 s = 3.27%        measured here, n = 42
603.6 - 554.7   = 48.900 s = 8.82%        243, n = 5
```

**The margin 243 published is 2.7x the real one.** (CORRECTED IN DRAFT: I
first wrote 20.182 s / 3.46% here, which is this subtraction against an
earlier max of 583.418 s -- the figure before section 2.4 fixed the imputed
offset at the LARGEST measured value instead of the smallest. The max is
584.464 s and the margin is 19.136 s.)

---

## 3. THE RULE APPLIED

### 3.1 Admissibility (1.3), checked against the measurement

| regime the rule requires | n | verdict |
|---|---|---|
| (a) idle box, page cache warm | **0** | **cannot exist on this box**: checkpoint 98.57 GiB vs <=41.47 GiB available RAM (2.7) |
| (b) box under concurrent load | not identified | no instrument recorded it (2.8); 38 rows are mid-session, 4 are post-reboot |
| (c) page cache cold for the weights | **42** | all of them, measured per boot |
| >=3 in the slowest regime | **42** | satisfied |

**Read literally, my own clause fails, and I am recording that rather than
quietly dropping it.** It fails on (a) and (b), not on (c).

### 3.2 The revision, both versions visible

**ORIGINAL (committed in commit 1, section 1.3):** at least one load in each
of three regimes -- warm, under-load, evicted -- and >=3 in the slowest; else
the bound does not move.

**REVISED (here):** at least **3 loads in the slowest regime the box can
physically produce**, and no regime slower than the sampled one left
unsampled; else the bound does not move.

**Why the revision is justified, and why it is not fitting.** The clause's
stated purpose, written before the figures, was that "`max(P)` is only a worst
case over the regimes `P` actually samples" -- it exists to stop a bound being
set from a sample that MISSES THE SLOW TAIL. Regime (a) is the FAST regime;
its absence cannot make a bound unsafe, and it is absent because the box
physically cannot produce it, not because nobody sampled it. That is a
structural fact about the subject which I did not know when I wrote the clause
(2.7), and it is the kind of fact a pre-registration is allowed to be updated
by -- not the shape of the distribution, which is what fitting means.

**The bound FUNCTION is untouched.** `ceil(1.5 x max(P))` is exactly as
committed. The multiplier was not re-chosen after seeing the spread; if it had
been, the measured within-regime sd of 14.3 s would have argued for something
far tighter than 1.5x, and the 1.5x is what covers the 643.63 s component-wise
case that the sd does not.

**And the brief's own escape hatch does not apply.** Step 2 leaves the bound
alone "if the population is too small to set a rule on (state the n)". The
stated n is **42**, and the brief wrote that clause expecting 5. 42 served
loads over three weeks, spanning two model-free reboots, a cold compile cache
and the slowest weight read on the box, is not too small.

### 3.3 The bound

```
max(P)                = 584.464 s        (n = 42, section 2.9)
ceil(1.5 x 584.464)   = ceil(876.696)
                      = 877 s            <- the rule's output

probe wall cost       = 603.6 / 600 = 1.006 s   (243 2.7, loopback refusal:
                                                 5.4 ms connect + 1 s interval)
tries                 = ceil(877 / 1.006) = 872 probes
872 x 1.006           = 877.23 s         <- the applied bound, wall
```

**872, not 900.** A round number reads as chosen; 872 is the smallest probe
count that reaches the rule's 877 s, and it is written in the script beside
the arithmetic that produced it.

Coverage, stated as the thing it has to clear:

```
877.23 s applied bound
-  584.464 s worst measured load      = 292.8 s margin (50.1%)
-  643.63  s component-wise worst     = 233.6 s margin (36.3%)
```

### 3.4 `TimeoutStartSec`, re-derived from three probes at the new bound

`deploy/brain.service` has THREE barriers and systemd charges the whole
`ExecStartPre` chain to one clock:

```
BEFORE:  600 + 600 + 600 + 60 = 1860      (systemctl: TimeoutStartUSec=31min)
AFTER:   872 + 872 + 872 + 60 = 2676      (44.6 min)
```

The 60 is the brain's own start, **1 s measured** in task 09 Part B -- unchanged.

**What this costs, said plainly rather than buried.** A chain that is simply
down now sits in `activating` for 2676 s (44.6 min) instead of 1860 s
(31 min) before this clock ends the attempt. The robot is absent either way in
that case, so the cost is 13.6 min of extra delay before the journal says
which engine is at fault -- paid to stop the barrier killing a load that was
going to succeed, which loops a 10-minute absence that
`StartLimitIntervalSec=10s` cannot end (`deploy/brain.service`, THIS CLOCK NOT
StartLimitBurst; the unit records that happening on 2026-10-08).

**THE ALTERNATIVE I CONSIDERED AND DID NOT TAKE**, with its arithmetic, so the
next reader does not have to re-derive it: give Tier A its own `--tries 872`
on its `ExecStartPre` line (the flag already exists -- `wait-engine.sh:93` at `5b808bda`, `:120` here --
and `deploy/speech-arm.sh:125`/`:275` already uses it) and leave the default at 600 for
the two LAN barriers:

```
872 + 600 + 600 + 60 = 2132       (35.5 min, and no extra wait on a dead speech box)
```

Not taken, for two reasons and neither is that it is worse engineering: the
brief's step 2 asks for the clock "re-derived from three probes at the new
bound", which is `3 x 872 + 60`; and one nominal shared by three barriers is
the shape the existing pin was built to defend. **Nothing here measured
gx10-2's speech engines**, so if that per-barrier split is wanted, 2132 is the
number and the reason to prefer it is written above.

### 3.5 Per-probe ceiling: UNTOUCHED

243's pin. `--max-time "$probe_timeout"` at `deploy/wait-engine.sh:187` at
`origin/main` `5b808bda` and `:214` after (the line moved because the
derivation comment was inserted above `tries=`; the line itself is
byte-identical), with `probe_timeout=2` unchanged -- `:82` before, `:109`
after. 265 changed the probe COUNT and nothing
about what one probe costs.

---

## 4. WHAT CHANGED, AND THE PUBLISH STEP

### 4.1 The diff

| file | change |
|---|---|
| `deploy/wait-engine.sh` | `tries=600` -> `tries=872`, with the derivation beside it; four comment lines that stated 600 as a live figure updated; the two `"600 s"` strings that QUOTE the 2026-10-23 refusals left at 600 and marked as quotations |
| `deploy/brain.service` | `TimeoutStartSec=1860` -> `2676`; the bound prose, the arithmetic, the cost, and the rejected alternative |
| `tests/deploy/test_unit_barriers.py` | the nominal pin 600 -> 872; the asserted arithmetic string; one new arm |

### 4.2 `make units-install` is NOT run here, and why

**It is not a no-op -- it is a publish step that must not be run from a
worktree.** `Makefile:317` rewrites the installed units' `WorkingDirectory=`
and `Exec*=` paths to `$(CURDIR)`:

```
sed -i -E '/^(WorkingDirectory=|Exec[A-Za-z]*=|[[:space:]])/s|$(UNIT_REPO_PATH)|$(CURDIR)|g' $(INSTALLED_UNITS)
```

Run from `/home/ryan/b265/wt`, that would point the live brain unit's three
`ExecStartPre` barriers and its `ExecStart` at this branch's worktree -- a
live-system change from an unmerged branch. On gx10-1 the installed units are
copies (not gx10-2's symlinks into `deploy/gx10-2/`), so the publish is a real
`cp` and it belongs to the live tree after this branch lands.

**So: `make units-install` from `/home/ryan/Repos/Hexapod` after 265 is on
origin/main and the live checkout is updated.** It is a copy plus
`daemon-reload`; it enables and starts nothing, and the brain keeps its
current clock until it is next started.

### 4.3 The running unit's `TimeoutStartUSec`, read

```
systemctl --user show brain -p TimeoutStartUSec -p ActiveState -p SubState -p FragmentPath
  TimeoutStartUSec=31min
  ActiveState=active
  SubState=running
  FragmentPath=/home/ryan/.config/systemd/user/brain.service
grep -n 'TimeoutStartSec' /home/ryan/.config/systemd/user/brain.service
  527:TimeoutStartSec=1860
```

**31 min = 1860 s, before and after**, because `units-install` has not run.
The repo now says 2676; the running unit says 1860; the two agree once the
publish step in 4.2 runs. That gap is named here rather than implied, because
"the repo says it" is not "the box does it".

### 4.4 Tests

The new arm, `test_the_barrier_bound_covers_the_rule_over_the_measured_cold_loads`,
**was seen to fail against the pre-change code** -- `tries` put back to 600 in
the worktree, the file run, and the failure read:

```
AssertionError: 600 probes x 1.006 s = 603.6 s of bound, but the rule over
n=42 cold loads (worst 584.464 s) asks for 877 s
assert 603.6 >= 877
-> 2 failed, 57 passed in 11.96s
```

The second failure in that run is the existing arithmetic pin
(`test_the_three_barriers_are_in_chain_order_and_the_timeout_pays_for_them`),
which reds on the nominal and the derived timeout together -- that is its job,
and it means the two numbers cannot drift apart. **Both arms red against the
pre-change bound; neither is a green-anyway arm.**

---

## 5. WHAT THIS LEAVES, AND WHAT IS NOT MINE

### 5.1 The bound before and after

| | before | after |
|---|---|---|
| `deploy/wait-engine.sh` `tries=` | 600 probes | **872 probes** |
| barrier wall bound, loopback Tier A | 603.6 s | **877.2 s** |
| `deploy/brain.service` `TimeoutStartSec` | 1860 | **2676** |
| running unit `TimeoutStartUSec` | 31min | **31min** -- until `make units-install` (4.2) |
| per-probe ceiling `--max-time` | 2 | **2** (untouched, 243's pin) |
| margin over the worst measured load | 3.27% | **50.1%** |
| margin over the component-wise worst | **-6.2%** (over the bound) | **36.3%** |

### 5.2 The population keeps itself filled; no schedule is needed

The brief's step 2 asks for "the schedule that fills it" if n is too small.
n is 42 and **no schedule is needed, because the instrument is already
continuous**: the engine's container log is the population, every `docker
start` appends a row to it, and the engine restarted 45 times in 21 days. The
one thing that would destroy it is a `docker rm` of `qwen38-flash`, which
starts the log over -- so: **a recreate of this container should archive
`docker logs -t qwen38-flash` first**, and this census's command (2.1) is the
whole reader.

What a future reading should add that this one could not: a per-boot record of
box contention (2.8). The cheapest form is one line of `/proc/loadavg` and
`nvidia-smi --query-gpu=utilization.memory` written beside the start stamp by
whatever issues the `docker start`.

### 5.3 Not done here, and why

* **`make units-install`** -- a publish step that would repoint the live units
  at this worktree; 4.2 has the reason and the command for the live tree.
* **No push, no receipt.** gx10-2 holds a receipt window on origin until
  ~01:46:51Z. The commits are on branch `b265` in `/home/ryan/b265/wt`; the
  receipt and its reason line belong to whoever takes the window, and this
  file does not pretend to carry one. **For whoever does take it: this is a
  PUBLISH, not a docs-only change.** It touches `deploy/wait-engine.sh`,
  `deploy/brain.service` and `tests/deploy/test_unit_barriers.py` -- a changed
  unit AND a changed script -- so the brief's own step 3 applies in full, and
  `make units-install` on the live tree (4.2) is the step that makes the box
  agree with the repo.
* **No engine stop, no restart of anything, no outage.** The brief says none
  is needed and none was taken: the engine served throughout and the figures
  come from a log it had already written. Shown rather than asserted -- the
  container's `StartedAt` is the same at the end of this work as at the start
  of it, so nothing here restarted it:

  ```
  docker inspect -f '{{.State.StartedAt}} {{.State.Status}} {{.RestartCount}}' qwen38-flash
    2026-10-23T23:22:32.528095489Z running 0      (start of work, section 2.1)
    2026-10-23T23:22:32.528095489Z running 0      (end of work)
  systemctl --user is-active brain perception  ->  active / active
  ```

### 5.4 Three findings

1. **The record held 42 cold loads, not five**, and the worst is **584.464 s**,
   not 554.7 s -- so the margin 243 published (8.8%) was 2.7x the real one
   (3.27%).
2. **This engine cannot load warm on this box.** Its checkpoint is 98.57 GiB
   and `weight_utils.py:866` printed 30.86-41.47 GiB of available RAM at all
   45 starts. There is no warm regime to bias the bound down, and the
   post-eviction "slow tail nobody has sampled" is in fact every load.
3. **The record already licenses a load the old barrier would have killed.**
   The per-phase maxima -- weights 501.76 s, `init engine` 76.75 s on a cold
   compile cache, warmup 19.47 s, remainder 39.61 s -- sum to 643.63 s against
   a 603.6 s bound. Two independent causes, each seen, neither excluding the
   other.

### 4.5 `make lint` and `make test`, as the Makefile spells them

```
make lint   -> exit 0
  ruff check .                 All checks passed!
  tools/shadow_lint.py         662 files clean (tracked files only)
  tools/record_check.py        89 brief(s), 78 results file(s) 176+, clean
```

Run twice: once with section 1 alone, once with this file complete, because
`personality.md` and a 176+ results file are lint inputs since 179 -- so this
file is a lint subject and not just a report of one.

```
make test   -> exit 2   (Makefile:69, the "not replay and not live" half)
  row-keys-lint: 24 registered files clean
  2 failed, 10174 passed, 16 skipped, 17 deselected, 1 xfailed,
    253 warnings in 622.19s (0:10:22)

the replay gate, which the aborted recipe never reached, run alone after:
  5 passed, 2 skipped, 10203 deselected in 88.32s   -> exit 0
```

Full files, `-m "not replay and not live"`, **no `-k` and no subset**.

**THE TWO FAILURES ARE PRE-EXISTING AND NOT MINE.** They are

```
tests/test_four_gates.py::test_THE_MID_GATE_CENSUS_PASSES_WITH_A_REAL_PYTEST_ALIVE_DURING_THE_GATE
tests/test_four_gates.py::test_A_SECOND_PYTEST_ON_THE_BOX_DOES_NOT_CHANGE_THE_ARMS_VERDICT
```

and that is **settled by measurement, not by their subject looking unrelated**:
`tests/test_four_gates.py` was run in full in a SECOND worktree checked out at
`5b808bda`, this branch's parent, with none of my changes present --

```
/home/ryan/b265/wt   (b265)      2 failed, 122 passed in 45.43s
/home/ryan/b265/base (5b808bda)  2 failed, 122 passed in 55.66s
```

-- the same two arms, and the same assertions to the character apart from a
timestamp and the `HEAD` sha the gate prints:

```
assert 95 == 0
AssertionError: output dir: .../midpass DID NOT EXIST -- creating it
AssertionError: the pre-205 shape did NOT void with a second pytest alive, so
                this arm is not reproducing the defect
```

Checked for the other possible author too: `git diff --name-only
5b808bda..origin/main` over the two commits gx10-2 pushed while this ran
(`ce147ae1`, `7b3b11bb`) touches **none** of my four files and does not touch
`tests/test_four_gates.py` either. Neither arm is in the path of a probe count
or a unit timeout. **Not diagnosed further here -- it is not this brief's
subject, and both arms are about `tools/four_gates.sh`'s pytest census, which
this brief is told not to run.**

**The skip set, named, 16 of 16** (enumerated with `-rs` over every test file
containing `pytest.skip`/`skipif`/`importorskip`, which returned the same 16 --
so the count closes against the full run's 16 and the enumeration has its
denominator):

| n | cause | where |
|---|---|---|
| 12 | perception's `cv2` arrives as a `uv --with opencv-python-headless` overlay that a plain pytest does not have | `test_sev_speech_onset.py` (10), `test_perception_sev.py:81`, `test_perception_faces.py:618` |
| 3 | a declared model has no snapshot on this box (`Qwen/Qwen3.5-4B`, `unsloth/Qwen3.6-35B-A3B-NVFP4`, `unsloth/Qwen3.8-27B-NVFP4`) | `test_align_head_candidate.py:64` |
| 1 | no interpreter at the WORKTREE's own `.venv/bin/python`; the arm needs the real venv | `test_receipt_mode.py:449` |

The 17 deselected are the `live` set. The 2 skips in the replay gate are its
own absent recordings.

**Counts before and after, for the file the change lives in.**
`tests/deploy/test_unit_barriers.py` collects **59 arms** on this branch (50
`def test_`, 9 added by parametrize) and **all 59 pass**. With the bound alone
put back to `tries=600` and everything else left as it is, **2 of those 59
red** -- the new arm and the existing arithmetic pin -- which is the check in
4.4. The base file at `5b808bda` has 49 `def test_`, so the new arm is the
one added and nothing was removed.

A whole-suite count for the pre-change state is NOT given, because the only
pre-change state is `5b808bda` and a second full suite there costs another ten
minutes of a box that is also serving the robot. The two whole-suite failures
are instead pinned to that parent directly, by running the failing file there
(above), which is the narrower and stronger claim.

---

## 6. RETRACTION, added 2026-10-24 by results 270

**Nothing above is altered or deleted.** This section is additive; the original
is left visible, which is the house rule. Source:
`docs/results/270-one-cold-load-after-the-table-is-evicted.md`, one engine cold
load taken on gx10-1 inside an announced outage after the 26.82 GiB PLE table
was evicted to **0 of 7,031,284 pages**.

### 6.1 What is withdrawn

**The attribution of boot 1's ~54 s excess to a cold PLE table is withdrawn in
full.** It was carried in session messages, was relayed to gx10-2, and was used
to derive a figure that the start path touches "roughly 40-44%" of the table.
270 refutes it at its premise: between a fully evicted table and the serve line
the engine faulted in **130 pages -- 0.002% of 7,031,284**. The start path does
not read the table; it is faulted lazily during inference. The 40-44% figure
came from dividing 54 s by a rate derived from the **weights**, and was wrong in
what it was a rate of, not merely in its precision.

### 6.2 What this file actually said, and what therefore does NOT need retracting

**This file never made that attribution**, and the retraction is recorded here
because this is where the 54 s and the bound live, not because section 2.9 was
wrong:

* **Section 2.9** attributes boot 1's excess to a **cold `torch.compile`
  cache** -- "`init engine` **76.75 s** against a 21.62-28.39 s body everywhere
  else" -- citing 194's `0 cached` / 2,350 compilations. **270 did not test the
  compile cache and neither confirms nor refutes this.** It stands.
* **Section 2.7** had **already corrected** the eviction premise, in this
  file's own words: "the post-eviction regime is not an unsampled tail -- **it
  is the only regime, and all 42 loads are in it.**" Finding 2 in section 5.4
  says the same. 270's measurement **confirms** that correction from the other
  side.
* The figure "54 s" does not appear anywhere in this file.

So what 270 removes is a **competing** explanation that was being carried
alongside section 2.9's, in messages and in brief 270's own "Why" paragraph,
which restated the premise section 2.7 had corrected eight hours earlier.

### 6.3 What replaces it

Boot 1's excess is **located** rather than re-attributed. Measured in 270 over
all 43 boots in the container's log: boot 1's post-worker-ready phase
(`worker.py:235` to the serve line) is **99.050 s** against a **45.183 s**
median over the 41 ordinary earlier boots -- an excess of **53.867 s**, the
"54 s" -- and **52.94 s of it is in `core.py:354] init engine`** (76.75 s on
boot 1 against a 23.81 s median over 43), which is the component section 2.9
named. Its status is **attributed but not directly measured for boot 1**:
there is no `N cached` / `N compilations` line for boot 1 in this container's
log, so section 2.9's reading rests on boot 1 being the container's first boot,
on the engine's own `shm_broadcast.py:801` line naming compilation as a typical
cause at 21:04:13Z, and on 194's cold/warm contrast measured on a different
boot. It is **not** unattributed, and it is **not** proven. It sits inside the
**584.464 s** maximum from which the entire bound is derived, so it remains the
most interesting open question about this distribution -- more interesting than
the eviction was.

### 6.4 The bound is UNCHANGED, and its headroom is better supported than when it was set

`max(P)` is still **584.464 s** over n=42; `deploy/wait-engine.sh` `tries=872`;
the applied wall bound **877.23 s**; the margin over the worst measured load
292.8 s (50.1%). 270's load was **508.690 s** -- 1.477 s above the floor of 42,
**75.774 s below the worst**, and 368.540 s below the bound -- so it did not
become the new maximum and nothing in section 3 moves.

What **does** change is what the headroom rests on. Section 1.3's admissibility
clause required a load in regime (c), "page cache cold for the PLE table, i.e.
after an eviction", and section 2.7 argued that regime was not distinct because
the weights are never resident. **That argument is now backed by a direct
measurement instead of by inference**: the regime has been sampled once, with
the table at 0% resident, and it produced the second-fastest total load and the
second-fastest post-worker-ready phase of 43 boots. The 1.5x multiplier chosen
in section 1.2 as "a margin for the regime we have never sampled" now has one
sample of that regime below the median, which is a stronger position than the
one this file was written from.

**Two limits on that, stated so this section is not read more widely than its
input.** (1) **It is one load**: the eviction's effect on the start path is
established as "none measurable at n=1", not as "none". (2) **The cost moved
rather than vanished**: the table read 130 pages at the serve line and
172,639 pages (2.46%) after ~4 h of serving, so it becomes resident **during
inference**, and the ~0.65 GiB an eviction drops is re-faulted across the early
turns after a restart -- paid by whoever is talking to the robot, not by the
barrier. That is a turn-latency question, it is **unmeasured**, and results 270
sections 6.2 and 11 record it as owed to
`docs/rules/turn-latency-invariants.md` with the cheap read that would settle
it.
