# t50 re-run, arm 2 of 2 — the LOAD arm (ten syntheses, each with a clip in flight)

Capture on gx10-2. Armed `2026-09-19T20:58:01.434Z`, stopped by hand
`2026-09-19T21:07:41.221Z`. Driver was gx10-1; this box only watched.

## Coverage first, before any finding

    tts_posts_live=10  tts_posts_merged=10  backfilled_extra=0
    gpu_rows=563  port_rows=561   collectors 3/3 alive, pid == pgid at stop

The live follower caught every synthesis in the window: the container's own
history adds **nothing** the tail missed. The GPU and port samplers are
point-in-time reads at ~2.1 s and ~1.0 s and **cannot** be backfilled, so their
coverage is stated per row below rather than assumed.

Lead over the first request: **+419.8 s**. The arm was armed 0.698 s after the
killed 21:02Z release and held empty until the gate opened.

## The stamp, and what it settles

gx10-1's first request, from its own `date -u`: **`21:05:01.259Z`, local port
44998.** This box's first access-log line: **`21:05:01.254090260Z`, port
44998** — the **same port**, **4.9 ms earlier**.

It did **not** land 4.4 s later. Had it, the log's meaning would have changed
between two captures eight minutes apart, and the question would have reopened.
It did not. The line is an **arrival** stamp, as gx10-1's two-offsets argument
concluded, and the port is an identity check rather than a timing coincidence.

## The ten arrivals

| # | arrival (this box) | client port | Δ from previous |
|---|---|---|---|
| 1 | 21:05:01.254 | 44998 | — |
| 2 | 21:05:13.829 | 55526 | 12.575 |
| 3 | 21:05:25.781 | 32802 | 11.952 |
| 4 | 21:05:37.664 | 59392 | 11.883 |
| 5 | 21:05:49.793 | 38170 | 12.129 |
| 6 | 21:06:01.631 | 42290 | 11.838 |
| 7 | 21:06:14.127 | 54990 | 12.496 |
| 8 | 21:06:25.877 | 51148 | 11.750 |
| 9 | 21:06:37.877 | 55944 | 12.000 |
| 10 | 21:06:50.103 | 46466 | 12.227 |

Ten distinct client ports, so ten distinct connections — no reuse.
**Inter-arrival median 12.000 s**, min 11.750, max 12.575, first→last span
**108.850 s**.

Against arm 1 (clear air) at an inter-arrival median of **4.387 s**: the same
sentence synthesised **2.74x further apart** under clip load. That ratio is a
property of gx10-1's pacing as much as of the engine, so the engine-side claim
belongs to gx10-1's RTF, not to this interval — see the note at the end.

## Tier B: a clip really was in flight for each request's whole window

`tierb_rx` is `bytes_received` summed over established sockets with `sport=:8004`
— i.e. **inbound to the engine**, which is the clip going up.

**The counter resets.** Each clip gets its own short-lived socket, so endpoint
differencing over the capture returns **0 bytes**, which is the same trap that
produced "Tier B is flat" twice in task 28. Every number below is a
**reset-aware sum of per-second increments**, and is therefore a **floor**: a
socket that opens and closes between two 1 Hz samples is invisible to it.

| # | port | rx floor | seconds with a socket open | max concurrent socks |
|---|---|---|---|---|
| 1 | 44998 | 1.39 MiB | 11/12 | 1 |
| 2 | 55526 | 1.85 MiB | 11/11 | 1 |
| 3 | 32802 | 1.56 MiB | 12/12 | 1 |
| 4 | 59392 | 1.27 MiB | 10/11 | 1 |
| 5 | 38170 | 0.68 MiB | 12/12 | 1 |
| 6 | 42290 | 1.38 MiB | 11/12 | 1 |
| 7 | 54990 | 0.83 MiB | 11/11 | 1 |
| 8 | 51148 | 0.90 MiB | 11/11 | 1 |
| 9 | 55944 | 0.95 MiB | 12/12 | 1 |
| 10 | 46466 | 0.55 MiB | 10/11 | 1 |

Load-window floor **11.49 MiB** over ten requests, ~1.15 MiB per clip.
Whole-capture floor 12.01 MiB.

**Two independent checks on gx10-1's description of the arm:**

- *"one clip in flight for its whole duration"* — a Tier B socket was visible
  for **10–12 of the 11–12 seconds** of every request's window, in all ten.
  Per the column bug below this is an **undercount**, so the true presence is
  at least this and the claim is corroborated in the safe direction.
- *"never concurrent"* — **NOT ESTABLISHED. See the correction below.** The
  column I would have used cannot support it.

### CORRECTION 2026-09-19T21:14Z — `tierb_socks` is not a socket count

Found while arming the next arm, before this file was committed.

`portbytes.py` derives `socks` from the number of **`bytes_sent:`** matches in
`ss` output. **`ss` omits `bytes_sent` entirely when it is zero.** Verified at
the socket itself at 21:14:05Z on a live `:8004` connection:

    bytes_received:64968 segs_out:4 segs_in:11 data_segs_in:9 lastsnd:47 ...

— `bytes_received` present, **no `bytes_sent` field at all**, and `ports.tsv`
duly recorded `tierb_rx=68560` beside `tierb_socks=0`.

So the column reads **zero during exactly the phase this task is about**: a clip
being uploaded before the engine has answered. Two simultaneous uploads with
nothing yet returned would both have read 0.

**What this costs:** the non-concurrency check. *"`tierb_socks` never exceeded
1"* means only *"never more than one socket that had already sent a byte"*,
which is not the claim. **It is withdrawn.**

**What survives:** every byte figure. `tierb_rx` sums `bytes_received:`, which
is present whenever it is nonzero, and the reset-aware sum is a floor. A floor
is safe in the direction it was used — "at least 1.15 MiB per clip", "a socket
was visible for at least 10 of 12 seconds".

**Third of this class this week**, after the 0-byte backfill and the per-socket
counter that returns to zero: *a name reported about the thing, trusted in place
of the thing.* Caught the same way as the others — by reading raw `ss` instead
of the column derived from it.

A replacement instrument, `bench/28/gx10-2/sockdetail.py`, records per-socket
`bytes_received` / `bytes_sent` / `lastrcv` / `lastsnd` at 5 Hz, one row per
socket, with an **absent** field written as blank rather than as `0`. It runs
from the abort arm onward. `portbytes.py` is left as it is for this arm's
record; its `socks` column should not be read by anyone.

## GPU

`nvidia-smi` read every ~2.1 s; 281 real reads of 562 rows (the rest are the
1 Hz memory-only rows, marked `-`).

| window | n | util median | >50% | W median | W max | °C max |
|---|---|---|---|---|---|---|
| pre-arm quiet | 205 | 0.0% | 7.3% | 11.43 | 34.64 | 53 |
| **load (10 syntheses + 10 clips)** | **58** | **96.0%** | **100.0%** | **35.83** | **38.35** | **65** |
| post (tail) | 18 | 0.0% | 11.1% | 12.51 | 36.88 | 64 |

Per request, all ten windows: util median 95–96%, **100% of samples above 50%**,
power median 33.31–36.84 W. No request is an outlier.

**Against arm 1 (synthesis alone): util median 96%, 100% above 50%, 35.0 W.**
The two are **indistinguishable on this instrument**. The +0.83 W is far under
this box's ~5 W detection floor (n=30, and that floor is scoped to this box's
sampler — it has already once been wrongly carried to gx10-1).

Resident GPU memory did **not** move: `tierb_mib` 22038 and `tts_mib` 5953,
median **and** max identical to the pre-arm quiet. Ten clips through the vision
path caused no observable allocation growth, which is what a vLLM instance at
`--gpu-memory-utilization 0.20` with a preallocated cache should do.

### The "quiet" baseline is not quiet, and this is the second time it matters

The pre-arm period carries a **60-second heartbeat**: 15 samples above 50% util,
at 20:58:06, 20:59:06, 21:00:06, 21:01:06, 21:02:06, 21:03:05, 21:04:05 —
spacing 55.7–59.9 s — each reaching **96% util and ~34.4 W**, paired with a
**62–74 kB inbound burst on `:8004`** at the same second. So this box's idle
GPU spends about 2 s of every minute at full utilisation.

When arm 1 was certified **"zero clip-sized Tier B receives"**, that was true as
worded — 62–74 kB is not 1.15 MiB — but "empty" would have been wrong, and I
should have named what was there rather than let the absence stand for silence.

## What this box could NOT see, said rather than inferred

- **TTS bytes are unobservable here, not zero.** The Qwen3-TTS container is
  published `-p 192.168.200.2:8013:8000`; the listening socket belongs to
  docker's DNAT, so an unprivileged `ss` sees the LISTEN and no established
  sockets. `portbytes.py` reports `-1` for all three TTS columns for exactly
  this reason.
- **Synthesis duration.** The access-log line marks arrival. This box has no
  engine-side completion stamp, so it cannot compute an RTF, and the
  inter-arrival figures above are **paced by gx10-1**, not by the engine.
- **Sub-second Tier B activity**, per the sampling limit above.

## The effect this box's gauge could not see — recorded because it could not

gx10-1 reports that clips in flight move synthesis **2.51x on the steady state
(RTF 1.85 against 0.74), two disjoint populations.**

This box's GPU gauge shows **the same util and the same power** in both arms.
That is not a contradiction and not a null result: **utilisation was already
saturated by synthesis alone**, so it had no room to report an increase, and a
per-sample power reading is the wrong instrument for a *throughput* effect. The
work took **2.5x longer at the same instantaneous draw** — which means the
energy per synthesis roughly 2.5x'd while every gauge I own sat still.

**A saturated gauge reports the ceiling, not the load.** The same class of error
as a counter that returns to zero: the instrument moved to a value that looks
like "no change" for a reason that has nothing to do with the thing measured.

> **WITHDRAWN 2026-09-19T21:52Z — the gauge is not blind; the STATISTIC was.**
> Power **p99** separates the arms completely, with no overlap: clear 36.17 W,
> warm clips 37.52 W, warm-abort 36.35 W — against **cold-abort 53.32 W** and
> **cold-complete 52.00 W** (maxima 36.43 / 38.35 / 36.63 vs **57.31 / 54.53**).
> Zero samples above 40 W in any warm arm; **seven and nine** in the two cold
> arms, falling **one per clip**, 0.55–1.45 s after each clip send — the vision
> prefill window. So this box's power gauge **does** detect Tier B clip work,
> and is a fourth coldness attestation independent of both timing and vLLM's
> counters. What is true is narrower than what I wrote: **util and median power
> cannot separate the arms**, because synthesis pins util at 96 % and the median
> near 35 W in every arm, and a median cannot see a ~2 s excursion once per
> 5–6 s cycle. I chose a summary that could not show the effect and concluded
> the instrument was blind; the tail of the same data had it throughout.


## Tier B's weights, confirmed from the running process

Read from `/proc/1022487/cmdline`, not from a self-report, and not from the
unit file on disk:

    vllm serve Qwen/Qwen3.5-4B
      --revision 851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a
      --served-model-name tier-b  --host 192.168.200.2 --port 8004
      --tensor-parallel-size 1 --gpu-memory-utilization 0.20
      --max-model-len 16384 --max-num-seqs 8 --enable-prefix-caching
      --scheduling-policy priority --limit-mm-per-prompt {"image":4}
      --reasoning-parser qwen3 --enable-auto-tool-choice
      --tool-call-parser qwen3_coder --enable-prompt-tokens-details

That revision **is on disk** at
`~/.cache/huggingface/hub/models--Qwen--Qwen3.5-4B/snapshots/851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`,
resolving to 5.0 GB + 3.8 GB of BF16 safetensors, and the snapshot carries both
`preprocessor_config.json` and `video_preprocessor_config.json`. The unit file's
revision matches the running argv. Running since **2026-09-10T21:24:15Z**,
9 days, no restart across any arm of this task.

**`/v1/models` on `127.0.0.1:8004` does not answer** — the engine binds
`192.168.200.2:8004` only. That is a property of my query, not a fault, and it
is recorded so the next reader does not read a refused connection as a dead
engine.
