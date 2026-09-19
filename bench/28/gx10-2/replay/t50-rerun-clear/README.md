# t50 re-run, arm 1 — the clear-air TTS arm

Armed `2026-09-19T20:48:16.551Z`, **+404.410 s** before gx10-1's first request;
gap 0.000 s. Stopped 20:57:01.141Z.
`tts_posts_live=10 tts_posts_merged=10 backfilled_extra=0`, 511 GPU rows.

**This is the arm the first attempt did not have.** In the 20:30 bench both arms
ran inside clip run 4; here the 60-second clip guard held and **this box verified
it independently: zero clip-sized receives on Tier B anywhere in the window.**

| | |
|---|---|
| first request, gx10-1's clock | 20:55:00.961Z |
| first completion, this box | 20:55:00.956Z |
| agreement | **5 ms** |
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
