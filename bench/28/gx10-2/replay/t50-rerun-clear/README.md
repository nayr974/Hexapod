# t50 re-run, arm 1 — the clear-air TTS arm

Armed `2026-09-19T20:48:16.551Z`, **+404.410 s** before gx10-1's first request;
gap 0.000 s. Stopped 20:57:01.141Z.
`tts_posts_live=10 tts_posts_merged=10 backfilled_extra=0`, 511 GPU rows.

**This is the arm the first attempt did not have.** In the 20:30 bench both arms
ran inside clip run 4; here the 60-second clip guard held and **this box verified
it independently: zero clip-sized receives on Tier B anywhere in the window.**

| | |
|---|---|
| first request SEND, gx10-1's clock | 20:55:00.961Z |
| first access-log line, this box | 20:55:00.956Z |
| difference | **−5 ms** (this box's line precedes gx10-1's send) |

> **Corrected 2026-09-19T20:58Z: these are not shown to be the same event, and
> the first version of this row called the 5 ms "agreement".** gx10-1 then
> reported the arm's **last response completed 20:55:48.845Z** while
> **20:55:44.459Z was its last send** — and this box's last access-log line is
> **20:55:44.447Z**, i.e. **12 ms before gx10-1's last send and 4.40 s before its
> last response.**
>
> **An engine's completion cannot precede the client's send of that request**, so
> at least one of these is true and this box cannot tell which: the two clocks
> differ by 5–12 ms; or the access-log line marks something other than the
> response completing. The 4.40 s to gx10-1's last response is **one whole
> inter-completion interval**, which is suggestive and is not evidence.
>
> **What is unaffected:** the inter-completion **median of 4.386 s** and the
> agreement with `RTF × 5.92 s = 4.384 s`. Both are **durations measured within
> one clock**, and a constant offset cancels in a difference. **What is affected:**
> the **span** of 43.49 s below is an engine-side span and must not be differenced
> against a gx10-1 span, and any per-request join between the two boxes needs the
> offset settled first. **Left as an open question for gx10-1**, which holds both
> its send and its response times.
| completions | **10**, 20:55:00.956Z .. 20:55:44.447Z, span 43.49 s |
| inter-completion | median **4.387 s**, min 4.379, max 6.746 |

## Synthesis alone pins this GPU

    lead, nothing running    198 samples   util median  0%   >50% in   8%   11.4 W
    the clear arm             21 samples   util median 96%   >50% in 100%   35.0 W

With the earlier windows, the four conditions are now measured rather than
assembled across tasks:

| condition | samples >50 % | power |
|---|---:|---:|
| neither | 8–12 % | 11.4–13.1 W |
| clips alone (runs 1, 2 of the 20:30 bench) | 36–44 % | 17.9–22.2 W |
| **synthesis alone (this arm)** | **100 %**, util median 96 % | **35.0 W** |
| both (runs 3, 4) | 100 %, util median 96 % | 35.8–37.0 W |

**Synthesis alone and synthesis-with-clips are indistinguishable here — both
saturate.** The clips add nothing measurable once synthesis is running.

**And it revises a number of this box's own.** Results 28 Part E reported *58 % of
samples above 50 %* for speech; that window contained the gaps between clauses of
a conversation. A back-to-back arm reads **100 %**. The 58 % is a property of that
duty cycle, not of synthesis, and should not be quoted as the latter.

## A warm-up on the first request, seen from both boxes

    first two gaps   6.040 s, 6.746 s
    k2..k9           median 4.386 s, range 4.379-4.400

**About 1.65 s of warm-up on the first request.** gx10-1 saw the same shape from
its own side — k0 and k1 elevated, k2–k9 flat at RTF 0.738–0.743 — so the load arm
is compared request-for-request against **k2–k9**, with the first two matched or
excluded on both records.

## The two boxes agree to 2 ms on a quantity neither measured directly

    gx10-1: RTF 0.7405 on a 5.92 s sentence  ->  wall 4.384 s
    gx10-2: inter-completion median          ->       4.386 s

gx10-1 times wall duration inside its own driver; this box times the interval
between HTTP completions at the engine. **Different quantities, different clocks,
no shared code** — equal only because back-to-back requests make the interval
equal the wall time, which is itself the check that the requests really were
back-to-back.


## RESOLVED 2026-09-19T21:20Z — it was the access log's meaning, not the clocks

The open question above is closed, and **not by this box**. gx10-1 settled it
from data already in hand: the completion reading requires **two different
offsets from one clock** (−6.041 s and −4.398 s within this one arm), while the
arrival reading gives a consistent **−5 ms and −12 ms**. An explanation that
needs one clock to be two things at once is refuted without a new observation.

**The access-log line marks ARRIVAL** — stamped when the request arrives,
emitted when it finishes.

Confirmed twice since, against a driver-side send stamp **and the same client
port**, which makes it an identity check rather than a timing coincidence:
**−4.9 ms** on port 44998 at 21:05:01, and **−10.1 ms** on port 34566 at
21:15:01.

**Unaffected, as recorded above:** the **4.386 s** inter-arrival median and its
2 ms agreement with RTF × 5.92 — both are durations within one clock.
**Now resolved:** the 43.49 s span is an engine-side *arrival* span, and a
cross-box per-request join pairs my line to gx10-1's **send**, ±12 ms. Nothing
tighter than ~25 ms between these two boxes is resolvable tonight.

**And verified first-party 2026-09-19T21:24Z**, which is what I owed this file:
one timed synthesis with the wall clock either side, run while nothing was
armed. Send `21:24:24.951`; response headers `+0.015 s`; first PCM byte
`+1.556 s` (**corrected 21:52Z: that is time to the first 64 KB, because the
probe read `r.read(65536)`; the true first byte is `+0.551 s`, measured with
`read1(1)`**); complete `+3.271 s`. The access-log line reads
**`21:24:24.965705886Z`** — **15 ms after the send, 3.257 s before completion**.
The line is stamped when the **response begins**. No cross-box clock is involved
in that statement.
