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
