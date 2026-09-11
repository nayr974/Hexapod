# rotation3 — the rotation reproduced, and the framing overhead shown to be a constant

Armed `2026-09-11T18:18:52.484Z` against the 18:47:08Z anchor gx10-1 supplied
explicitly after its 18:17:05Z restart. Lead **+1,696 s**.

**Fired on the second.** One discontinuity in 1,669 rows of 1 Hz sampling:

    18:47:08Z   stt_rx  58,037,331 -> 19,068
                stt_tx      10,227 -> 442
                socks        1 -> 1     (sub-second reopen; gx10-1 logged open 1.4 ms)

gx10-1's side: session 2 open at 18:47:07.951Z, audio clock reset from 1800.0 s
(57,600,000 B, 10.7 % of the 512 MiB cap). Interval **1,799.890 s** against
rotation1's **1,799.884 s** — the two agree to **6 ms across two independent
anchors**, the second of which exists only because a restart broke `rotation2`.

## The framing overhead is a stable constant, not a one-off explanation

`rotation1` resolved an apparent 0.9 % excess in this box's byte rate as TCP and
WebSocket framing carried on top of the audio. This window measures it a second
time, on a different session half an hour later carrying very different traffic:

| window | socket-lifetime rx | audio clock | ratio | over payload |
|---|---:|---:|---:|---:|
| rotation1 | 58,026,968 | 57,600,000 | 1.00741 | 0.74 % |
| rotation3 | 58,037,331 | 57,600,000 | 1.00759 | 0.76 % |

**0.02 percentage points apart.** So the gap between these two counters is a
constant and not drift; anyone comparing them in future should expect ~0.75 %
and treat its absence, not its presence, as the anomaly.

## An unplanned third check: return traffic tracks transcription work

`stt_tx` read **1,094** at rotation1 and **10,227** at rotation3. Not noise —
rotation1's session (17:20:03–17:50:03) carried almost no speech, while
rotation3's (18:17:08–18:47:08) carried the whole `elicit-engine-only` arm. The
two sessions are distinguishable by their return traffic alone, which is a weak
but free confirmation that each window held the work it is recorded as holding.

## Four open costs, and why the measurement has no decision content

12.5 ms (cold), 2.3, 6.3, 1.3 — a **9.6x spread**, every point between **0.2 %
and 2 %** of a 561–595 ms synthesis floor. It is not that the socket-open cost
turned out to be small; it is that **no outcome of this measurement could have
selected a design**. The choice between socket-per-utterance and a persistent
socket rested on three other reasons — no speech-onset signal to open on, the
VAD degrading to `None`, and a sticky failure on the critical path. Recorded here
so nobody re-runs it expecting it to decide something.

## Rotation, three for three

| window | event | socket gap | sampler saw | confirmed |
|---|---|---|---|---|
| rotation1 | reopen, open 2.4 ms | sub-second | `1 -> 1`, counters restart | yes |
| rotation2 | restart | ~2 s | `1 -> 0 -> 1`, counters restart | yes |
| rotation3 | reopen, open 1.4 ms | sub-second | `1 -> 1`, counters restart | yes |

The middle row is why the outer two can claim what they claim: it demonstrated
that this sampler resolves a socket transition when the gap is ≥ 1 s, so a
`1 -> 1` is evidence of a fast reopen rather than a blind spot.
