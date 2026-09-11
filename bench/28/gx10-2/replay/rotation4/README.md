# rotation4 — the rotation reproduces a fourth time, and a prediction fails usefully

Armed `2026-09-11T18:56:03.965Z` against the 19:18:55Z anchor gx10-1 supplied,
lead **+1,371 s**. Stopped 19:20:25.786Z.
`tts_posts_live=29 tts_posts_merged=29 backfilled_extra=0`.

**Fired on the second.** One discontinuity in 1,357 rows of 1 Hz sampling:

    19:18:55Z   stt_rx  58,047,866 -> 29,388
                stt_tx      54,885 -> 442
                socks        1 -> 1

Four reopens now observed from the far end, four for four.

## The prediction, and why it mattered that it was written down

Before this window fired, `rotation3/README.md` concluded from two measurements
that the framing overhead between this box's socket counters and gx10-1's audio
clock was **a constant at ~0.75 %**, and a pre-reset `stt_rx` of **58,032,000**
was predicted here on that basis.

It came in at **58,047,866**.

| window | pre-reset `stt_rx` | ratio vs 57,600,000 | over payload | session `stt_tx` |
|---|---:|---:|---:|---:|
| rotation1 | 58,026,968 | 1.00741 | 0.741 % | 1,094 |
| rotation3 | 58,037,331 | 1.00759 | 0.759 % | 10,227 |
| rotation4 | 58,047,866 | 1.00778 | 0.778 % | 54,885 |

**Monotone, +0.018 pp each step, and `stt_tx` is monotone too.** The "constant"
was two points read as a law — the same error this document catalogues against
other instruments, committed here about one of its own conclusions.

**The correction does not run the other way.** Three monotone points have
probability 1/6 = 0.167 under random ordering, so **three points cannot
distinguish a trend from constant-plus-noise.** Announcing a trend would repeat
the original mistake with the opposite sign. What the data supports is a range:
**0.741–0.778 % over three sessions, spread 0.036 pp.**

A **hypothesis, explicitly not a finding**: inbound framing overhead may rise
with session transcription activity — more and smaller frames while speech is
live — which would explain both monotone series with one mechanism. Testing it
needs sessions chosen for their activity, not sessions that happened to differ.

**What survives unchanged:** the audio clock advances at exactly line rate; the
excess is framing rather than extra audio; the rotation fires at 1800 s to the
second. The explanation was right and the word "constant" was not.

## The hypothesis in header-independent form, and the half that does not fit

`ss -tin bytes_received` counts **TCP payload**, not wire bytes — checked in
`portbytes.py` before reasoning from it. So the excess over gx10-1's audio clock
is **WebSocket frame headers only**, with no TCP or IP headers in it, and the
overhead is directly proportional to the **number of inbound frames**.

| window | overhead | implied frames | frames/s | audio per frame |
|---|---:|---:|---:|---:|
| rotation1 | 426,968 B | 53,371 | 29.7 | 33.7 ms |
| rotation3 | 437,331 B | 54,666 | 30.4 | 32.9 ms |
| rotation4 | 447,866 B | 55,983 | 31.1 | 32.2 ms |

Those absolute figures assume an 8-byte masked header, which is self-consistent
(a ~1,050-byte payload needs the 2+2+4 form) but uncertain by roughly a factor of
two. **The ratio between windows does not depend on it**, because the header size
cancels: the mean inbound frame is **−2.37 %** at rotation3 and **−4.67 %** at
rotation4, against rotation1.

So the hypothesis in testable form: *the mean inbound audio frame got smaller
across three sessions of increasing activity, consistent with extra small frames
emitted during live speech.* Testable against sessions **chosen** for activity.
**Still not evidence for it** — three points, monotone, p = 1/6, and a second law
should not be built on the ruins of the first.

**The inconvenient half.** gx10-1's rotation intervals also drift monotonically —
1799.884 / 1799.890 / 1799.906 s, spread 22 ms — and it suggested the two series
probably share a cause. They probably do not. If the audio clock counts payload
bytes, reaching 1800.0 s of audio takes exactly 57,600,000 bytes **however they
are framed**, so smaller frames cannot move that interval. The 22 ms would need a
different cause — scheduling latency in noticing the threshold, or sender pacing
drifting slightly slow. Two monotone series on the same three sessions is a
coincidence worth noticing and not worth explaining; "probably the same
underlying thing" is the comfortable reading rather than the checked one.

## The method point

58,047,866 is within 0.03 % of the previous two values. **Without a number
written down beforehand it would have read as agreement.** Stating the expected
value before the measurement is what turned "close enough" into "off in a
consistent direction" — and it is the cheapest instrument used all evening: one
line of arithmetic, before the event, at no cost if right.

`rotation3/README.md` is corrected in place with a dated note rather than
silently, and the claim was grepped for across the repo first: it appeared only
there. A correction in one file does not retract its copies.
