# Task 74, gx10-2: the four gaps are the model's text stalls, not the TTS engine

**Verdict: NOT TTS-starved.** The service answered normally in both windows —
lock wait ~0.02–0.06 ms, first chunk 589–598 ms, worst inter-chunk cadence
0.857–0.897, cumulative buffer minimum **+105.8 and +119.9 ms** (it never
approached draining). Ryan's "could also be a quirk of the TTS engine" is
answerable from this box, and the answer is no.

Read-only. No request sent, no service touched, no window needed. Ryan's text is
not on the service's timing lines and is not in this file; only clause lengths in
characters.

## The join

Symmetric ±5 s on the **accept** stamp, per the brief — the boxes skew by up to
~2.9 s and not by a constant, and a one-sided join lost 5 of 14 on the gist read.

| gx10-1 stamp | request found | accepted | chars | lock wait | first chunk | worst wall/audio | cumulative min |
|---|---|---|---|---|---|---|---|
| 15:17:35Z | `71da59a2` | 15:17:30.662Z | 90 | **0.018 ms** | 597.6 ms | 0.857 @ chunk 3 | **+119.9 ms** |
| 15:44:04Z | `65f5f66f` | 15:44:01.155Z | 41 | **0.055 ms** | 589.0 ms | 0.897 @ chunk 2 | **+105.8 ms** |

Both match the normal profile exactly: `chunk_size` 8, 640 ms of audio per chunk,
prefill ~30 ms, chunk-0 decode 433–476 ms. Nothing in either synthesis is slow.

## The decisive test, from gx10-2's clock

If the brain stalls on text, clause N+1's request **arrives late** — the service
sits idle between `tts.finished` and the next `tts.accepted`. If the service
stalls, the gap is *inside* a synthesis. Widening to −45/+25 s to see the whole
clause sequence:

**15:17 reply** — seven back-to-back clauses at 3–46 ms of idle, then:

    15:17:17.258Z  150 chars  9680 ms audio  finished 15:17:24.643Z
    15:17:27.837Z   46 chars                 accepted
                                             IDLE 3194 ms

**15:44 reply** — six consecutive idle gaps, every one a stall:

    1042, 1764, 3136, 892, 810, 1884 ms

The service was idle for every one of them. **The gap is between requests, not
inside them.**

## The stall count matches the gap count exactly

| reply | service idle gaps (ms) | ≥1700 ms | gaps Ryan reported |
|---|---|---|---|
| 15:17 | 3, 4, 5, 5, 12, 17, 46, **3194** | 1 | **1** |
| 15:44 | 810, 892, 1042, **1764**, **1884**, **3136** | 3 | **3** |

The smaller stalls in the 15:44 reply (810, 892, 1042 ms) were *not* reported,
which is what the Pi's buffer absorbing them would look like — the previous
clause's audio was still playing when they began.

That places the **audible threshold between 1042 and 1764 ms of service idle**.
This is a bound gx10-2 can state and gx10-1 cannot, because it is measured
between one synthesis finishing and the next being accepted, on the clock where
both events happen.

## Two honest caveats

**The reported gap was "about 500 ms"; the service idle is 1.7–3.2 s.** Those are
different quantities and both can be right. The audible silence is the idle gap
*minus* whatever audio was still buffered when it began, *plus* the next clause's
~0.59 s first-chunk latency. gx10-2 cannot see the playback position, so the
audible figure remains gx10-1's and the Pi's. What this box establishes is where
the time went, not how much of it reached the ear.

**No 1 Hz record exists for these windows** — none was running; that sampler only
ran during the B.4 and B.5 bench windows. Tier B's state below is from its own
`loggers.py:310` lines, which are **10-second averages**, not a 1 Hz record:

| window | Tier B |
|---|---|
| 15:17:45Z | prompt 55.1 tok/s, gen 5.7, Running 1, Waiting 0 |
| 15:44:15Z | prompt 11.6 tok/s, gen 1.8, Running 0, Waiting 0 |

Tier B was serving in the first window — unsurprising, since the brain's own
reply generation is Tier B work — but the TTS service's lock wait was 0.018 ms
and its cadence normal, so it cost this synthesis nothing. That is the
distinction B.6 drew: overlap is necessary, not sufficient.
