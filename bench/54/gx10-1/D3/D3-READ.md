# Task 54 D.3 — the collision arm with the behaviour on (gx10-1)

**Window 2026-09-20T21:43:34Z → 21:49:35Z**, three invocations of one harness
(`collide54.py`, `--preflight`, the twelve, `--rerun=52,60,68`, `--rerun=76`).
Raw: this directory. Engine `qwen38-flash`, `127.0.0.1:18300`, model
`qwen3.8-flash-next`, container `StartedAt 2026-09-20T10:27:25Z`,
`RestartCount 0` before and after. Brain and perception units active
throughout; **no turn of Ryan's in the window** — `select count(*) from runs
where ts >= '2026-09-20T21:40:00Z'` → 0, same for `turns`, last turn
`2026-09-20T21:02:36.909Z` (read 21:52:43Z).

## The registered prediction, and the verdict

Written into `collide54.py`'s `PREDICTION` constant and printed at the head of
every run **before any request left**:

| | registered | measured | verdict |
|---|---|---|---|
| **HOLD arm** | clear air (F.3's 511.5 ms) | **median 509.8 ms** (n=9), 511.7 ms over the first six | **HELD** — 1.7 ms from F.3's figure, 8.2 ms from this box's own baseline today |
| **ABORT arm worst** | "about the first chunk's time", unmeasured | **1,328.4 ms**, against a first chunk derived at **1,086 ms** | **HELD IN KIND, 242 ms high** — the arm prices the first chunk and not the whole prefill, but the turn also pays its own path after the chunk ends |

Nothing in the result contradicts the registration. The one thing it adds is
the second term: `first_chunk + clear_air − lead = 1086.4 + 501.6 − 300 =
1288.0 ms` sits **18.2 ms from the measured median and 40.4 ms from the
measured worst**, so the worst case is the first chunk *plus the turn's own
clear-air path*, not the chunk alone.

## The two arms

| | **ABORT** | **HOLD** | F.3 pixels (2026-09-20 11:31Z) |
|---|---|---|---|
| **worst probe delay** | **1,328.4 ms** | **527.2 ms** | **2,539.8 ms** |
| median | 1,306.2 | 509.8 | 1,767.0 |
| best | 1,269.7 | 495.3 | 1,677.6 |
| n kept | 6 | 9 (first six: worst 527.2, median 511.7) | 6 |

Clear air, the probe alone, **this box today**: **median 501.6 ms, n=4 kept of
9** (495.9, 501.4, 501.8, 518.6) against F.3's 511.5 — **9.9 ms apart**, which
is what makes the two days' arms comparable at all.

**Worst against worst the abort saves 1,211.4 ms (47.7 %). Median against
median it saves 460.8 ms (26.1 %).**

### Against Ryan's one-second bound

* **The hold arm clears it on every row.** Worst 527.2 ms is **472.8 ms under**.
* **The abort arm misses it on every row.** Worst is **+328.4 ms over**, best
  **+269.7 ms over**. Six of six.

So the lever closes the bound only where the clip **has not yet been sent**. A
describe already in its first chunk still costs the turn about **800 ms over
clear air** (1,306.2 − 501.6 = **804.6 ms**), and that is the residual the task
brief named before the build.

## Every trial, with the detector that kept or dropped it

Full table: `D3-table.txt` (produced by `analyse.py`). Twenty trials, ten per
arm; the keep rule was registered in the harness before the run.

| run | arm | clip | delay ms | mm q/h | cnt | ptc_exc | verdict |
|---|---|---|---:|---|---|---|---|
| run1 | abort | off004 | 1315.3 | 1/0 | 1,1,1 | 0 | KEEP |
| run1 | abort | off012 | 1102.6 | **2**/0 | 1,1,1 | 0 | DROP — a second clip request in the window |
| run1 | abort | off020 | 1311.4 | 1/0 | **2,2,2** | **15200** | DROP — somebody else's request finished |
| run1 | abort | off028 | 1274.2 | 1/0 | 1,1,1 | 0 | KEEP |
| run1 | abort | off036 | 1297.2 | 1/0 | 1,1,1 | 0 | KEEP |
| run1 | abort | off044 | 1279.5 | **2**/0 | 1,1,1 | 0 | DROP |
| rerun | abort | off052 | 1328.4 | 1/0 | 1,1,1 | 0 | KEEP |
| rerun | abort | off060 | 1321.7 | 1/0 | 1,1,1 | 0 | KEEP |
| rerun | abort | off068 | 770.0 | **2**/0 | 1,1,1 | 0 | DROP |
| rerun76 | abort | off076 | 1269.7 | 1/0 | 1,1,1 | 0 | KEEP |
| run1 | hold | off004 | 527.2 | 0/0 | 1,1,1 | 0 | KEEP |
| run1 | hold | off012 | 509.3 | 0/0 | 1,1,1 | 0 | KEEP |
| run1 | hold | off020 | 514.0 | 0/0 | 1,1,1 | 0 | KEEP |
| run1 | hold | off028 | 514.2 | 0/0 | 1,1,1 | 0 | KEEP |
| run1 | hold | off036 | 493.5 | **1**/0 | 1,1,1 | 0 | DROP — a live describe in the window |
| run1 | hold | off044 | 508.5 | 0/0 | 1,1,1 | 0 | KEEP |
| rerun | hold | off052 | 509.4 | 0/0 | 1,1,1 | 0 | KEEP |
| rerun | hold | off060 | 517.2 | 0/0 | 1,1,1 | 0 | KEEP |
| rerun | hold | off068 | 495.3 | 0/0 | 1,1,1 | 0 | KEEP |
| rerun76 | hold | off076 | 509.8 | 0/0 | 1,1,1 | 0 | KEEP |

**Four abort trials dropped and one hold trial dropped, every one on a
detector and none on its value.** Three of the four abort drops and the one
hold drop are the same event: **the live SEV sent a describe of its own inside
the window** — `mm_cache_queries` 2 on an abort row, 1 on a hold row — and in
each case this bench's own onset then aborted it (the robot's ledger carries
those rows). The fourth (off020) failed three detectors at once, F.2's row-4
signature exactly. **The dropped values are 1102.6, 1311.4, 1279.5, 770.0 and
493.5 — they do not point one way**, which is what a contamination signature
should look like.

### The hold-arm witness that nothing was sent

`mm_cache_queries == 0` on every kept hold row: **the describe never reached
multimodal preprocessing**, which is stronger than "the client did not raise".
And on every kept abort row `mm_cache_queries == 1`, `mm_cache_hits == 0`,
`ptc_excess == 0` — the clip was cold on Tier A by the ledger **and** by the
engine's own counters, both halves of the cold check.

## The abort itself, from SEV's own rows

Every abort row is SEV's own `_aborted()` output (the live method, bound into
the bench, not a copy), so the row shape is production's:

    regime                 post_admission on 6 of 6 kept rows (and on all 10 sent)
    elapsed_since_send_ms  301.860, 302.203, 302.671, 303.105, 303.3, 303.5,
                           304.0, 305.4, 352.293  (one at 352 ms, the rest 302-306)
    onset_to_read_ms       1.179, 1.521, 2.149, 3.591, 4.027, 50.924
    counters               aborted 1 per trial; aborts_missed 0; calls_failed 0;
                           aborts_unattributed 0  (bench SEV, every trial)

**The watcher's latency is what its 50 ms period says it is**: the onset was
written at ~0.305 s and the socket went down at ~0.303 s after send completion,
which is one poll period at most. `onset_to_read_ms` is the channel's own
latency per event and sits at **1.2–4.0 ms on five of six**, with one 50.9 ms —
one watcher period, the worst case the design predicts.

**No abort counted `calls_failed`.** Neither did the robot's own: the live
stage's `calls_failed` is 0 across the whole window.

## The free gap counter: it did not move, and that is the point

`time_to_first_token_seconds_count − request_queue_time_seconds_count` read
**13 before and 13 after every one of the twenty trials**, and 13 before and
after the preflight. It is a lower bound on aborts and it counts only aborts
that landed **after** a first token; every abort here landed in the first
chunk, before any token existed. **Ten aborts, zero of them visible to the free
counter** — so on the robot this counter will undercount exactly the aborts the
feature is for, and SEV's own `sev_aborted` row is the only record there is
(results 54 A.4 said so; this is the arm that shows it).

## The first chunk — the number this arm prices, and how much to trust it

**1,086 ms**, by two routes that agree to 8 ms and neither of which is a
stopwatch on the chunk itself:

1. **By difference of two arms in the same shape.** F.3's pixel median probe
   delay 1,767.0 ms (no abort: the turn waits for both chunks) minus this arm's
   1,306.2 ms (abort: the turn waits for the first chunk only) = **460.8 ms**,
   which is what the second chunk costs. F.2's total pixel prefill is
   1,547.2 ms, so the first chunk is **1,086.4 ms**.
2. **By token share, which was arithmetic before the run.** The prefill splits
   1,600 + 696 at block size 800; 696/2,296 × 1,547.2 = **469.1 ms** for the
   second chunk (8.3 ms from the measured 460.8) and **1,078.4 ms** for the
   first.

**Confidence.** *High* that the abort saves the second chunk and not the first:
the two routes agree, the six kept rows span only 58.7 ms, and every detector
is clean. *Moderate* on the 1,086 ms as an absolute duration: it is a
difference of medians taken **ten hours apart with two different harnesses**
(F.3 streamed its load; this arm sends through SEV's own non-streaming client,
so the describe's own TTFT does not exist on these rows). The anchor that makes
the subtraction fair is clear air — 501.6 ms today against 511.5 ms in F.3,
9.9 ms apart. *Low* on any finer decomposition: see the open item below.

## One reading that does not fit the F.3 mechanism, recorded rather than smoothed

F.3 concluded that the priority-0 turn **waits** for the describe's prefill to
end. On these rows the probe's own `request_queue_time` delta is
**0.005–0.030 ms** — it is not queued at all — while its own
`request_prefill_time` delta rises from **449–474 ms** on hold rows to
**722–762 ms** on abort rows. (Both numbers are the probe's alone: an aborted
request contributes nothing to any finished-request counter, which
`bench/54/gx10-1/D-abort/counters.txt` measured on this container, and the
`_count` deltas of exactly 1 confirm it per row.)

So of the 804.6 ms the colliding turn pays over clear air, **about 280 ms
appears inside the engine as the probe's own lengthened prefill**, and the
remaining **~525 ms is before the engine's queue stamp** — the API server's
own path, which this arm does not decompose. **Open item**, and the first place
to look is the one F.3 named: `renderers/base.py:90`'s single-worker
ThreadPoolExecutor, which the clip's decode and preprocess run on.

## What the arm settles, and what it does not

**Settles:**
* The hold path removes the collision entirely: a turn that arrives before the
  clip is sent pays **clear air**, on 9 of 9 kept rows, under the bound on all.
* The abort path removes **the second chunk and the decode**: 460.8 ms of the
  median collision, 1,211.4 ms of the worst case against F.3's worst.
* An abort in the first chunk still costs the turn **~800 ms over clear air**
  and **misses Ryan's one-second bound on every row**.
* The behaviour does not misfire: 20 trials, 10 aborts, `calls_failed` 0,
  `aborts_missed` 0, `aborts_unattributed` 0, on the bench's SEV and on the
  robot's.

**Does not settle:**
* The first chunk's absolute duration as a direct measurement — 1,086 ms is
  derived (two routes, 8 ms apart), not stopwatched.
* Where the ~525 ms of front-end cost comes from.
* Whether 4 frames halves the residual: the token count of the first chunk goes
  1,600 → 800, but this arm prices the chunk, not the halving. That measurement
  is a 4-frame abort arm in this shape.
* What a describe landing in a turn's **decode** costs — untouched here, and it
  is what the `first_delta` end point would need.

## The robot's own stage, which was a second instrument the whole time

The bench's onsets went into the live `/run/user/1000/hexapod/speech-onset.json`,
so the **robot's** SEV read them too. Its ledger for the window
(`select ts,json from ledger where ts >= '2026-09-20T21:43:00Z' and (json like
'%sev_held%' or json like '%sev_aborted%')`, 26 rows incl. `tick_summary`):

    12 sev_held    all where=assemble, onset.busy true, reason speech
     4 sev_aborted 3 post_admission (503.2, 754.9, 1361.0 ms since send),
                   1 admission (50.4 ms since send)

and the newest `tick_summary` at 21:52:34.767Z carries
`sev_held 12, sev_aborted 4, held_assemble 12, held_send 0, clips_dropped 4,
dropped_speech_abort 4, calls_failed 0, aborts_missed 0,
aborts_unattributed 0, onset_reads 602, onset_busy 16, onset_errors 0,
onset_watch_reads 16300, onset_to_read_ms_p50 768.1, max 3062.8`.

**That is the published behaviour firing on the robot, on a live stage, for the
first time** — sixteen clips held or aborted, none failed, none unattributed.
The p50 latency of 768 ms is **not** the channel's latency: it is measured from
this bench's onset stamp, which stands for hours-old wall stamps a real VAD
would set milliseconds earlier; the channel's own latency is the bench SEV's
1.2–4.0 ms above.

**The cost of this arm to the robot, stated plainly:** sixteen of its own clips
were dropped, because the bench published onsets while it was watching. Ryan's
rule is that event loss is acceptable; no turn of his was in the window.

## Provenance and honesty notes

* **Ten cold clips were spent on Tier A** (offsets 4, 12, 20, 28, 36, 44, 52,
  60, 68, 76), each marked SPENT in `bench/53/clip-ledger.md` **before its POST
  left**, by the harness itself, in the same motion as the send. Offsets 84 and
  92 remain UNSPENT. The hold arm spent nothing: it re-used the clip its paired
  abort trial had already spent, so a defect in the hold path could not burn a
  cold one.
* **The preflight** ran the whole mechanism once on `off054`, a clip the record
  already shows spent, before any cold clip was touched; its note was appended
  to that row. Raw: `D3-preflight.json`.
* **The first run's raw JSON was overwritten** by a later invocation's baseline
  dump; the headline and every detector survive in `D3-run.log`, and
  `FIRST-RUN-READBACK.md` says exactly what was lost, what stands in its place,
  and that it is a readback and not a record. The harness bug is fixed with the
  incident in the comment.
* **The harness was amended once mid-arm** (21:52Z), between the twelve and the
  re-runs: `mget()` and `brain_turns()` moved to before the busy state is
  cleared, so the live SEV is held during them. The amendment is in the
  docstring; the twelve rows are kept as they were measured.
