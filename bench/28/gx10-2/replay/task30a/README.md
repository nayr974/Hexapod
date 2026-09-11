# task30a — a window that recorded a null, and why the null is trustworthy

Armed `2026-09-11T17:21:05.241Z`, stopped `17:30:21.143Z`. gx10-1 drove its
elicit replay at 17:21:45Z on `bench19-speak`.

    armed      17:21:05.241Z
    start      17:21:45.000Z
    LEAD       +39.759 s   ->  GAP 0.000 s

**Nothing was synthesised.** Not zero speech POSTs — zero lines of any kind in
the TTS container log. `tts_posts_live=0 tts_posts_merged=0 backfilled_extra=0`.

**Why the zero is trustworthy rather than merely observed.** The instrument was
verified before its silence was reported: the same `docker logs` query over the
known-busy 15:29-15:30Z window returns 7 lines, and over this window returns 0.
And `backfilled_extra=0` means the live capture and the container's own history
agree — without that, "nothing arrived" and "armed late" are the same
observation. That confusion cost three completions in Part E.2 this afternoon.

**What the box did and did not do:**

| signal | over the window |
|---|---|
| TTS | 0 lines |
| Tier B | `tx 0 -> 0`, `rx 0 -> 0`, `socks 0 -> 0` |
| GPU | 0-4 % at ~11.9 W; three isolated 96 % samples with no request beside them |
| **STT rx** | **9,688,626 B over 300 s = 32,295 B/s, one socket throughout** |

**The cause was on gx10-1 and this box could not have found it.** The runs fired
and the model replied — six turns, two opening exactly `"Ryan."` — but
`bench19-speak` has no speaker attached, so `speech_outcome` was null on every
one and nothing was ever asked of gx10-2. Zero here is equally consistent with
"the driver never ran" and "the driver ran and asked nothing of me"; only
gx10-1's ledger separates them. **This instrument can prove a negative about
this box, never about the path that leads to it.**

**The run is not evidence about task 29's floor in either direction.** gx10-1
found zero `decode_pacing` rows: no speaker means no `first_clause_hold`, which
means `cut_at_first_clause` was never called, which means the floor was never
exercised. The stated acceptance — three of three openers at 30+ characters,
zero gaps before clause 1 — was never reached, and a run that never reaches a
criterion has not failed it. Recorded as a null, not as a negative.

**What did land.** The STT byte counters are the independent confirmation, from
this side rather than gx10-1's log, that **keepalive silence advances the audio
clock at line rate**: 32,295 B/s is 1.0092 of 16 kHz mono PCM16's 32,000 B/s,
with one socket throughout. At that rate 1800 s of clock is 55.4 MiB against the
54.9 MiB predicted in results 30 Part A.1 — 0.9 % apart. That is the arithmetic
the `BRAIN_VOICE_STT_MAX_SESSION_S=1800` rotation rests on, measured rather than
assumed, and it holds under both readings of the 512 MiB/MB ambiguity.
