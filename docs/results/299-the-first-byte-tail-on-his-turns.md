# 299: the first byte of speech on his turns, and where the 427 ms tail is

Brief: `docs/tasks/299-the-first-byte-tail-on-his-turns.md`, planning session
2026-10-29 16:16Z. Box: **gx10-2**, read-only throughout: no unit was
restarted, no configuration changed, nothing was played, the mic was never
unmuted, and no request was sent to any live service by this task. Every
number below comes from a record the box was already keeping.

Serves `docs/architecture/personality.md` section 12 (the body plan: speech as
expression) and `docs/rules/turn-latency-invariants.md`, which this push amends
in the same commit (invariant 19).

no-row-moved: this task only read records that already existed; no faculty,
output or expression of the robot differs from before it ran, so section 12's
audit row claims exactly what it claimed yesterday.

---

## 1. Verdict

**The 427 ms is not an overlap. On Ryan's 30 turns nothing that this box runs
was observed on the GPU during the TTS first-chunk window often enough or
hard enough to carry it: a Granite second pass ENDED inside that window on
0 of 30 turns, the decision service overlapped 2 of 30 and both of those are
at the median, and the single Tier B overlap that both instruments agree on is
one turn. What the tail is made of instead, read off the service's own timing
fields and the brain's own stamps:**

| piece | p50 | p95 | max | what it is |
|---|---|---|---|---|
| L3, brain-side (291's figure) | 583.2 | 1,027.8 | 1,133.3 | reproduced to 0.1 ms |
| the service's own first chunk | 576.5 | 966.1 | 1,022.2 | `since_accept_ms` at `idx=0` |
| **outside the service** | **4.5** | **134.7** | **544.6** | L3 minus the line above |
| of which: the service's lock | 0.1 | 0.2 | 410.1 | one clause queued behind another |
| of which: chunk-0 decode | 428.3 | 612.5 | 823.2 | the GPU work itself |

Three sentences hold the finding. **(a)** 291 compared a BRAIN-side three-hop
quantity (1,029.4 ms) against a SERVICE-side one-hop quantity (602.3 ms); like
for like, his p95 is 966.1, so **62 ms of the 427 was never inside the service
at all** — and on the slowest turn in the population it is 544.6 ms of 1,133.3.
**(b)** The bench's 639 clauses are **not** a control that excludes his turns:
all 30 are members of it, and the 609 that are not his still reach **1,840.6 ms**,
higher than anything he was served. **(c)** n=30 at p95 is one and a half
observations — his p95 is interpolated between his second and third slowest
clauses — and read as a rate instead, the difference is 4/30 against 28/609,
Fisher two-sided **p = 0.057**. Section 7 says what to measure next.

## 2. The population, and that every turn was found

The 30 turns are the rows of `bench/291/legs-his-turns.csv` that carry an L3.
The file has 32 rows; the other two (`rc00a45c9bcb1`, `rd7c6779a399e`) carry an
EMPTY `t_tts_request` and `t_tts_first_byte`, so they have no TTS leg to time
and are excluded by absence of the subject rather than by value.

Each turn was matched to one request of the live TTS service by the service's
own `tts.accepted` stamp (within 5 s) and `chars`. **30 of 30 matched, none
ambiguously.** The CSV's `first_chunk_bytes` is NOT a key and was not used as
one: it is the brain's first HTTP read (14,474 bytes on the first turn) and the
service's `pcm_bytes` is a whole chunk (30,720), so a reader who joins on it
matches 6 of 30 and silently loses the rest. That was the first thing this task
got wrong and the count is what caught it.

**The clocks.** The brain's `t_tts_request` and the service's `tts.accepted`
differ by a median of **5 ms** and a minimum of **−6 ms** across the 30, so the
two boxes were aligned to a few ms in this window and the "~3 s skew" is not in
these numbers. No single-sided figure is quoted anyway: `outside the service`
is `L3 − since_accept_ms`, in which any constant offset between the boxes
cancels exactly, because the subtracted stamps are both the brain's.

## 3. The splits the brief asked for

`bench/299/splits.py`, from `bench/299/turns.json`:

```
Granite second pass       overlap n= 3 p50= 588.2 p95= 982.0 | none n=27 p50= 582.2 p95= 991.7
decision service          overlap n= 2 p50= 573.0 p95= 586.7 | none n=28 p50= 583.2 p95=1028.1
Tier B (journal)          overlap n= 2 p50= 966.6 p95=1023.1 | none n=28 p50= 581.7 p95= 933.1
Tier B (1 Hz record)      overlap n= 1 p50= 903.7 p95= 903.7 | none n=29 p50= 582.2 p95=1028.0
Granite requests ENDING inside a TTS first-chunk window: 0 of 30
```

**Neither named split separates the tail.** The Granite side is the clearest:
its three "overlaps" are the 17:51 cluster of 2026-10-27, their L3 is 588.2,
1,025.8 and 557.8 — two of the three are AT the median — and the slow one is
explained by the service's lock (section 5), not by Granite. The decision
service's two are 588.2 and 557.8, both ordinary. The "no overlap" side holds
the maximum in every row of the table.

**And the Granite overlap figure is weaker than it looks, in the honest
direction.** The second pass's START is not observable on this box: uvicorn
logs one line per request at the RESPONSE, so the only stamp is the end. The
overlap above reads each request as the span `[end − 1,000 ms, end]`, where
1,000 ms is the second pass's DEADLINE, a bound taken from the brief and not a
measurement. Under the true durations the overlap can only be smaller. Read
directly — did a second pass end inside the window — the answer is **0 of 30**.
The nearest Granite completion to each turn's TTS accept is **BEFORE** it on 27
of 30 turns, median **−2.2 s**: the second pass is structurally upstream of the
reply, which is what the chain says it should be.

## 4. The three states, named, including the one that cannot be read

| source | record | state on these 30 turns |
|---|---|---|
| Granite second pass | `stt-granite.service` journal, end stamps only | observable as END; 0/30 ended in-window, 3/30 under a 1,000 ms bound |
| decision service | `decision-d3-flash.log`, llama.cpp slot lines | observable as a true SPAN (launch → release); 2/30 |
| Tier B | journal end stamps AND the 1 Hz record | observable twice, and the two reads DISAGREE (section 6) |
| **Nemotron streaming STT** | — | **UNOBSERVABLE** |
| GPU as a whole | 1 Hz record, `gpu_util_pct` | observable but **cannot discriminate** |

**Nemotron.** `stt-nemo-speech.service` writes to
`~/.local/state/hexapod/log/stt-nemo-speech.log`, whose last write is
**2026-10-22 07:59** local — the serve banner — and whose journal is empty for
the whole window (`-- No entries --`). The unit emits no per-request line at
all. **This is not evidence that no streaming segment overlapped; it is the
absence of an instrument**, and the brief's third split cannot be taken on this
box as it stands. Section 7 says the cheapest way to get it.

**The GPU as a whole does not help.** `gpu_util_pct` in the 1 Hz record is 0
for 81,602 seconds of 2026-10-26 and 96 for 1,165, and its maximum inside the
TTS first-chunk window is 94–96 on **all 30** turns — because the TTS decode is
itself what saturates the GPU. An instrument whose reading the subject sets
cannot report on the subject's neighbours, which is the same shape as the rule
about an instrument sharing a clock with what it measures.

## 5. Where the 427 ms actually is, in three pieces

**(a) Outside the service: p50 4.5 ms, p95 134.7 ms, max 544.6 ms.** The
slowest turn in the whole population, `rf5dc2a059a33` / rid `a9009dd2` at
2026-10-28T15:25, had an L3 of **1,133.3 ms** of which the service accounts for
**588.7 ms** — an entirely ordinary first chunk, lock wait 0.096 ms, decode
430.8 ms. **The turn that motivated this brief is not a GPU-contention event.**
The 544.6 ms was spent between the brain stamping the request and the first
byte reaching it. On 25 of 30 turns this piece is ≤ 15 ms; on 5 it exceeds
50 ms (544.6, 138.2, 130.4, 78.2, 67.9), and **4 of those 5 are the first
clause of a conversation block** (no TTS traffic for over 300 s). Split that
way, `first` n=11 p95 341.4 max 544.6 against `later` n=19 p95 14.4 max 67.9.
A cold connection is the obvious reading and this box cannot confirm it: the
HTTP client is the brain's, on gx10-1, and nothing on gx10-2 records a
connection open. **It is stated as a candidate with its cost, not as a cause.**

**(b) The service serialises, and a new turn waits for the old turn's whole
reply.** `tts.lock_acquired` carries `lock_wait_ms`: over the container's 752
requests it is p50 0.05 ms and exceeds 10 ms on **4**, but its maximum is
**1,031.2 ms**. In this population it fired once, on rid `ae4b22fa`
(2026-10-27T17:51:06.754Z, L3 1,025.8 ms), which waited **410.1 ms** and
acquired the lock at 17:51:07.164Z — **the same millisecond** the previous
clause `09d3459d` logged `tts.finished` at `since_accept_ms=3451.187`. The lock
is held for the WHOLE synthesis, not for the first chunk, so when Ryan speaks
again while the robot is still talking, his next turn's first byte waits for
the remainder of the last one. This is a real mechanism on real turns and it
is invisible on a single-clause bench arm.

**(c) Chunk-0 decode, which is GPU contention but is not his alone.** Over the
639-clause window chunk-0 decode is p50 424.6, p95 450.9, max 823.2 ms, and
exceeds 600 ms on **6 of 639**. Two of those six are his (823.2 on `27cc88ec`,
701.7 on `15df914f`) — 2 of 6 from a group that is 30 of 639 — and both are the
two turns with a Tier B completion adjacent to the window. That is the one
place the brief's hypothesis survives, **at n = 2**, and it is reported as two
observations, not as a split.

## 6. Two reads of the same quantity, and the one disagreement

Four quantities were read twice on purpose.

1. **The TTS rows**, from `docker logs qwen3-tts-vc` and independently from the
   unit's appended file `~/.local/state/hexapod/log/tts-qwen3-vc.log`: 30 of 30
   turns matched in both, **0 rows differing** on rid, `lock_wait_ms`,
   `prefill_ms`, `decode_ms` or `since_accept_ms`.
2. **The Granite request count**, from the container log (566 since its
   2026-10-26T02:12:25Z start) and from the journal bounded to the same instant
   (**566**). The journal's unbounded 711 includes a previous container life
   that ended 01:58:39Z, outside this window.
3. **L3 itself**, as the CSV's column and as `t_tts_first_byte − t_tts_request`
   recomputed from the CSV's own stamps: **0 of 30 rows differ by more than
   1 ms.**
4. **Tier B occupancy**, from the journal's completion stamps and from the 1 Hz
   record's `tierb_running`. **These disagree**, on one of the two turns. On
   `15df914f` they agree (completion 04:27:38.809Z, `tierb_running` 1). On
   `27cc88ec` the journal has a completion at 05:58:13.316Z, inside the window
   [05:58:12.369, 05:58:13.392], and the 1 Hz record reads 0 at both 12.533Z
   and 13.533Z. **The 1 Hz record is the one that is wrong**, and by
   construction: a request shorter than a second between two samples is
   invisible to it, so its zeros are not absences at this timescale. The
   journal is primary for presence, the 1 Hz record for duration, and the
   disagreement is the reason the table in section 3 carries both rows.

**A trap in the instrument, for the next reader.** `idx` in `tts.chunk` resets
to 0 at every SENTENCE inside one request, not once per request: 5 of the 639
have two `idx=0` lines (rid `a9009dd2` has four chunks, `is_final=True`, then a
second run of six). Counting `idx=0` lines gives 644 where counting accepted
requests gives 639. `bench/291/chunk_read.py` and `bench/299/overlap_read.py`
both take the FIRST `idx=0` per rid and agree at 639; a reader who greps the
line count does not.

## 7. What to measure next, with its cost

Nothing here is built and nothing is proposed for the live services. In cost
order:

1. **The outside-the-service piece, from gx10-1.** It is the largest single
   contribution to the worst turn (544.6 of 1,133.3 ms) and the cheapest to
   settle: the brain's TTS client either reuses a connection or does not, and
   its own record says so. This box cannot see it. If it is a cold connect, a
   kept-alive pool is a brain-side change with no bearing on the GPU.
2. **An instrument for Nemotron.** The streaming unit emits no per-request
   line; until it does, the brief's third split cannot be taken. The unit
   already writes to a file, so a request line is a logging change on this box,
   gated and restartable, and no part of this task needed one.
3. **The service's lock, if barge-in matters.** The 410 ms is real and the
   mechanism is certain, but it fired once in 30. A count over a longer window
   of his turns tells whether it is worth a priority or a semaphore at the
   service boundary — the brief's candidate (a) — before anything is built.
4. **Not the Granite second pass.** On the evidence here, candidates (a), (b)
   and (c) of the brief's step 3 are all answers to a question whose premise
   did not hold: the second pass finishes a median 2.2 s before the TTS request
   and ended inside the window on none of the 30 turns.

**What would change these numbers.** A population of his turns with n ≥ 100, or
any window in which he barges in repeatedly. Both are his to produce; he has
not spoken to the robot since 2026-10-29T04:30:03Z.

## 8. Commands, versions, raw material

```
python3 bench/299/overlap_read.py --csv bench/291/legs-his-turns.csv \
  --tts <docker logs qwen3-tts-vc> --granite <journalctl stt-granite> \
  --tierb <journalctl tier-b-qwen36-a3b> --decision <decision-d3-flash.log> \
  --decision-t0 2026-10-22T08:20:22Z --nemo <stt-nemo-speech.log> \
  --hz1 ~/.local/state/hexapod/1hz --table bench/299/turns.csv \
  --json bench/299/turns.json
python3 bench/291/chunk_read.py <tts log> --until 2026-10-29T04:30:11Z   # n=639
python3 bench/299/splits.py --turns bench/299/turns.json \
  --control bench/299/control-639.json
```

Read at 2026-10-29T16:28:41Z on gx10-2 (`America/Vancouver`; all stamps above
are UTC). TTS container `faster-qwen3-tts-dgx-spark:local-u026`, started
2026-10-22T08:20:22.933Z, `chunk_size` 8 on all 639 (`steps=8` on every row).
Granite `hexapod-vllm-audio:v0.28.0`, started 2026-10-26T02:12:25.191Z.
Decision engine llama.cpp b11577, process started 2026-10-22T08:20:22Z (the
anchor for its relative stamps; its last line resolves to 16:14:03Z against a
file mtime of 16:14, which is how the anchor was checked). Driver 580.173.02,
kernel 6.17.0-1032-nvidia.

`bench/299/`: `overlap_read.py`, `splits.py`, `turns.csv` (the per-turn table
the brief asked for: turn, L3, every timing field, every overlap in ms),
`turns.json`, `summary.txt`, `splits.txt`, `control-639.json`,
`granite-completions.txt`, `tierb-completions-window.txt`,
`tail-turn-traces.txt`, `archive-sha256.txt`. The four raw logs are too large
for the repo and live in `~/bench-archive/299/` with their sha256 in
`archive-sha256.txt` (`tierb-journal.log` alone is 48 MB).
