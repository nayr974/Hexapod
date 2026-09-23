# Task 72 A.3 — the first service-side measurement of the 560 ms

Bench clause, production shape (`POST /v1/audio/speech`, `model tts-1`,
`voice ref_voice`, `response_format pcm`, `Authorization: Bearer`, streamed),
47 characters: *"The second drawer is where the spare keys live."*

**Warm request, 2026-09-23T08:42:07Z** (service up ~1 min, after warm-up settled):

    tts.accepted      rid=8a8b78b4 at=08:42:07.390Z voice=ref_voice chars=47 speed=1.0
    tts.lock_acquired rid=8a8b78b4 lock_wait_ms=0.05   since_accept_ms=0.414
    tts.chunk idx=0 steps=8 prefill_ms=28.703 decode_ms=436.947 pcm_bytes=30720 audio_ms=640.0 since_accept_ms=557.125
    tts.chunk idx=1 steps=8 prefill_ms=0.0   decode_ms=433.743 pcm_bytes=30720 audio_ms=640.0 since_accept_ms=1086.514
    tts.chunk idx=2 steps=8 prefill_ms=0.0   decode_ms=470.351 pcm_bytes=30720 audio_ms=640.0 since_accept_ms=1648.984
    tts.chunk idx=3 steps=8 prefill_ms=0.0   decode_ms=432.048 pcm_bytes=30720 audio_ms=640.0 since_accept_ms=2185.395
    tts.chunk idx=4 steps=7 prefill_ms=0.0   decode_ms=378.096 pcm_bytes=26880 audio_ms=560.0 is_final=True since_accept_ms=2586.824
    tts.finished      rid=8a8b78b4 since_accept_ms=2587.108

Client side, this box's clock: first byte **563.0 ms**, last byte 2593.5 ms,
149,760 B = **3.12 s** of audio at 24 kHz.

All four line kinds present with a non-zero `prefill_ms` on idx 0 — which is the
check that the rebinding took and that the logger reaches the unit's log, not an
assumption that it did. Wrapper sha256 read from disk at restart time matched the
pin in the unit header before either restart.

## THE SPLIT — what the 560 ms actually is

| component | ms | share |
|---|---|---|
| accept → lock acquired | 0.414 | — (nothing else was running) |
| setup before generation (seed, split, voice-clone prompt) | ~91.5 | 16 % |
| prefill | 28.703 | 5 % |
| chunk-0 decode | 436.947 | **78 %** |
| **accept → first chunk** | **557.1** | |
| client first byte | 563.0 | + transport |

gx10-1 measured 559.3–595.2 ms from its own clock. 557.1 ms here, from the
service's own record, is the same number seen from the other end — and it is
**overwhelmingly chunk-0 decode**, not prefill and not lock contention.

That is the fact the fix brief needs: `chunk_size` scales the 78 %. The lock
contributes nothing at all when only one request is in flight (0.05 ms), so the
lock arm is about *concurrency*, not about this 560 ms.

Cadence, for reference: 640 ms of audio produced in 432–470 ms of wall — about
**0.68 s of wall per second of audio**, comfortably ahead of real time.

## Two corrections this measurement forced on me

**1. The stream is 24 kHz, not 16 kHz.** My first A.3 reading reported "4.68 s of
audio" by dividing bytes at 16 kHz. `openai_server.py:74` is
`SAMPLE_RATE = 24000`, confirmed by running the module in the image. The real
figure is 3.12 s. I carried 16 kHz from tasks 66/67, where the *body's*
sample-clock sink runs at 16 kHz after the resampler — a number true of a
different pipeline.

**2. `8 steps = 640 ms` is right, and my contradiction of it was the same error.**
From the first reading I computed 39 steps over "4.68 s" = 8.33 steps/s, implying
960 ms per chunk, and flagged the brief and the task-70 ledger as inconsistent.
They were not. At 24 kHz the same bytes are 3.12 s, giving exactly 12.5 steps/s
and 640.0 ms per 8-step chunk. `pcm_bytes=30720, audio_ms=640.0` on every full
chunk now says so directly.

I raised it as a discrepancy rather than quietly assuming — which was right — but
the discrepancy was mine. It was found only because I added `pcm_bytes`/`audio_ms`
to the instrument instead of continuing to infer audio from a step rate. Inferring
was what produced the error; measuring is what removed it.

## A warm-up caveat that Part B must respect

The request taken ~10 s after `/health` 200 gave **first byte 2003.5 ms** with
`decode_ms` of only 432.9 — so ~1.5 s went somewhere before decoding began, while
the lifespan warm-up and the background embedding precompute were still running.
The warm request a minute later gave 563.0 ms with the same decode cost.

B.1 rows taken too soon after a restart will measure warm-up, not `chunk_size`.
Arms must start only after the service has settled, and the first row of each arm
should be checked against this.
