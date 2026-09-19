# t50 arm (6) — the ABORT arm, and why it cannot test what it was built to test

Capture on gx10-2. Armed `2026-09-19T21:09:53.167Z`, lead **+306.8 s**, stopped
by hand `2026-09-19T21:16:35.251Z`. Driver was gx10-1.

Design (gx10-1): ten syntheses of one fixed sentence; each with one Tier B clip
opened **0.30 s before** the synthesis send and shut down client-side **at** the
send. The question: does Tier B keep working on a clip after the client closes?

## Coverage first

    tts_posts_live=10  tts_posts_merged=10  backfilled_extra=0
    gpu_rows=392  port_rows=391  sockdetail_rows=548  vllm_log_lines=30
    5/5 collectors alive at stop, pid == pgid

Capture verified empty at arm time: 0 TTS POSTs, 0 clip-sized Tier B receives.

Clock: first access-log line `21:15:01.892922413Z` port 34566 against gx10-1's
send `21:15:01.903Z` port 34566 — **−10.1 ms, same port**, inside the −5/−12 ms
band. Arrival stamp, third independent confirmation.

## THE RESULT: there was nothing in flight at 300 ms to abort

Joined to gx10-1's ten windows **by time** (this arm's per-socket rows lost the
peer port — see the instrument note at the end), from 5 Hz per-socket sampling:

| k | clip send | abort instant | first response bytes seen | at | clip socket samples after the abort |
|---|---|---|---|---|---|
| 0 | 21:15:01.602 | 21:15:01.903 | 149 | **−0.256 s** | 0 |
| 1 | 21:15:07.783 | 21:15:08.083 | 1234 | **−0.093 s** | 0 |
| 2 | 21:15:15.041 | 21:15:15.341 | 1234 | **−0.142 s** | 0 |
| 3 | 21:15:19.812 | 21:15:20.112 | 149 | **−0.264 s** | 0 |
| 4 | 21:15:24.573 | 21:15:24.873 | 1234 | **−0.162 s** | 0 |
| 5 | 21:15:29.347 | 21:15:29.647 | 1580 | **−0.083 s** | 0 |
| 6 | 21:15:34.101 | 21:15:34.401 | 886 | **−0.195 s** | 0 |
| 7 | 21:15:38.855 | 21:15:39.155 | 1580 | **−0.105 s** | 0 |
| 8 | 21:15:43.624 | 21:15:43.925 | 149 | **−0.227 s** | 0 |
| 9 | 21:15:48.395 | 21:15:48.696 | 1580 | **−0.128 s** | 0 |

**All ten negative.** The engine had begun answering **83–264 ms before** every
abort instant.

**And the upload was never the blind spot the design assumed.** Every clip's
`bytes_received` was already final at my first sample, with **`lastrcv` 3–79 ms**
— 308,915 to 715,539 bytes fully received within ~80 ms of the clip send, not
300 ms. The 0.30 s lead did not land inside the upload phase. It landed after
the response had started.

So arm (6) is **moot, not unresolvable**. That distinction matters: an
unresolvable arm asks for a better instrument, a moot arm asks for a different
arm.

Total response sizes **886–2276 bytes**; vLLM's own access log records
**`200 OK` for all ten**.

## The engine was near-idle here and continuously busy in the load arm

Same instrument, same 10 s cadence, same payload, eight minutes apart, from
`~/.local/state/hexapod/log/tier-b-vllm.log`:

| arm | `Running: 1` samples | avg prompt throughput |
|---|---|---|
| load (21:05–21:07) | **13 of 13 consecutive** intervals | 55–122 tok/s |
| abort (21:15–21:16) | **1 of 5** intervals | 18–55 tok/s |
| heartbeat only (idle) | 0 | 30.6–33.7 tok/s |

The abort arm barely rises above the idle heartbeat.

## Two readings, and this box cannot choose between them

1. The engine genuinely completed each clip in **under 300 ms** — which
   contradicts the load arm's 2.37 s `call_ms` p50 for the same payload.
2. These ten were **served from cache** and never did the clip's work.

**The caches are live and were being hit in both arms**, from the engine's own
cumulative counters: prefix hit rate **36.5% → 38.9%** and MM cache hit rate
**8.2% → 9.1%** across arm (6), having climbed **17.5% → 36.4%** and
**3.0% → 8.1%** across the load arm.

gx10-1's client-side `call_ms` discriminates it in one number: ~2.37 s means the
1–2 kB at −0.1 s is not a completion; ~200 ms means cache-served.

## What this says about arm (7)

A 1.5–2.0 s lead **does not help by itself**. On this box's record the engine
answered in under 300 ms, so a 2.0 s abort lands after the response just as the
0.30 s one did, only by more. **Arm (7) needs a payload the prefix and MM caches
have not seen** — a distinct clip per request — or it repeats arm (6) with a
bigger lead and the same moot result.

## Intervals and GPU

Inter-arrival: 6.181, 7.257, then **4.771, 4.761, 4.774, 4.753, 4.756, 4.769,
4.771**. Settled median (last seven) **4.769 s**; span 46.792 s.

| arm | settled inter-arrival |
|---|---|
| clear air | 4.387 s |
| **abort** | **4.769 s** |
| clips in flight | 12.000 s |

Aborting recovers most of the penalty and leaves **~0.38 s, 8.7%,** above clear
air. The pacing is gx10-1's, so this is a driver-side interval, not an
engine-side duration — the RTF claim is gx10-1's to make.

GPU: util median **96.0%**, 96.0% of samples above 50%, **35.43 W** median /
36.41 W max against an **11.53 W** floor, 61 °C max. `tierb_mib` flat at 22038,
`tts_mib` at 5953, `stt_mib` at 1335 — median and max identical to the pre-arm
quiet, as in every arm. The GPU gauge cannot separate any of the three arms
(96% / 35.0 W clear, 96% / 35.83 W load, 96% / 35.43 W abort): synthesis alone
saturates it.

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


## Instrument notes

**The new per-socket collector resolved concurrency the old column could not.**
At `21:15:07.778` it recorded two established sockets in the same sample: the
clip at 529,351 bytes with `lastrcv` **3 ms**, beside a lingering 54,812-byte
heartbeat socket at `lastrcv` **2693 ms**. `portbytes.py`'s withdrawn `socks`
column would have called that at most one socket, and possibly zero.

**Peer port missing from this arm.** `ss -tinH` *with a state filter* drops the
State column, so the socket line is `Recv-Q Send-Q Local Peer` — **four**
fields, and the peer is field 4. `sockdetail.py` read field 5, the layout
*without* the filter, and wrote `?` for every row. Verified and fixed
`21:17:34Z` against a live socket. **The join above is therefore by time, not by
gx10-1's clip port** — adequate here because at most one clip was in flight at a
time and the heartbeat is separable by size and by `lastrcv`, but it is a weaker
join than the data should have supported, and arm (7) will join on the port.

**The 10 s running gauge cannot resolve a sub-second event.** Nothing above
rests on it doing so: the per-socket record carries the sub-second claims, and
the gauge is used only for the busy/idle contrast between arms.
