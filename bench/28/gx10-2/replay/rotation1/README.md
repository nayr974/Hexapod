# rotation1 — the STT session rotation, confirmed from the far end

Armed `2026-09-11T17:30:32.353Z`, stopped after the event. Armed for a rotation
predicted at 17:50:03Z, **1,171 s of lead**.

**Why this window exists.** gx10-1 said the rotation needed nothing from gx10-2
because it is a line in its own log. That is the reasoning this whole results
set argues against: a log line saying a session rotated is *configuration
asserting*; a socket visibly turning over on the far end is *behaviour
demonstrating*. The two boxes share no code, so if they agree the rotation is
confirmed twice over.

**They agree.** Exactly one discontinuity in 1,200 s of 1 Hz sampling:

| utc | socks | stt_rx | stt_tx |
|---|---|---|---|
| 17:49:58Z | 1 | 57,892,808 | 1,094 |
| 17:50:02Z | 1 | 58,026,968 | 1,094 |
| **17:50:03Z** | 1 | **8,748** | **442** |
| 17:50:04Z | 1 | 42,804 | 442 |

Both counters restart from a fresh socket's baseline in the same second
gx10-1's line fired (`17:50:03,267 STT session reopened: audio clock reset from
1800.0 s (57600000 B, 10.7% of the 512 MiB cap), open 2.4 ms`). Nothing else in
the window moves **on the socket counters** — the box was not idle, and the
next section says what else it did.

## The window also caught gx10-1's verification turn, and it anchors both clocks

Four syntheses at 17:36:04.284, 17:36:05.597, 17:36:10.333 and 17:36:16.476Z —
turn `rbca4b25d2703`, the turn that showed the engine floor working while the
session cutter re-cut its head. Taking gx10-1's per-clause `first_byte` figures
and subtracting them from these completions gives the turn's t0 twice, from two
different clauses:

    clause 0 (their 584.2 ms)  -> t0 = 17:36:03.700Z
    clause 1 (their 1895.3 ms) -> t0 = 17:36:03.702Z
    the two anchors disagree by 1.7 ms

A Python driver's wall clock on gx10-1 and a container's HTTP access log on
gx10-2, agreeing to under two milliseconds with no clock coordination between
them. That is the same anchoring that made Part E.2 readable, and it means
gx10-1's per-clause timings can be placed on this box's timeline directly rather
than correlated by eye.

gx10-1 reported clauses 0 and 1; there were **four**. The spacing between
completions was +1.313 s, +4.736 s, +6.143 s.

**One limitation, stated rather than glossed:** the socket *count* stayed 1 → 1.
The old socket closed and the new one opened inside the same 1-second sample, so
this instrument never saw two at once. No 1 → 2 transition is claimed, because
none was observed. The counter restart is the evidence, and a live socket's byte
counters do not go backwards.

**The 0.9 % discrepancy resolved, and it resolved as overhead.** Part A.1
predicted 54.9 MiB per 1800 s at a nominal 32,000 B/s; these counters measured
32,260–32,295 B/s, an apparent 0.8–0.9 % excess flagged at the time as "a check
on both". It checks out:

    socket-lifetime rx at 17:50:02Z : 58,026,968 B
    gx10-1's audio clock at reset   : 57,600,000 B   (1800.0 s x 32,000)
    difference                      :    426,968 B = 0.74 % over payload

The excess is TCP and WebSocket framing carried on top of the audio, not extra
audio. **The audio clock advances at exactly line rate.** Two numbers that
looked like a small conflict were the same number plus framing.

**Timing:** session open 17:20:03.383Z, rotation 17:50:03.267Z = **1,799.884 s**
against a 1800.0 s threshold, at 10.7 % of the cap — the figure predicted from
the A.1 read at 17:03Z, before any of it ran.

**A near-miss worth recording, which is not an instrument lying.** gx10-1 was
told to restart immediately; a restart resets the STT session, moving the
rotation to ~18:10Z while this window was armed for 17:50:03Z. This box would
have reported "no rotation at the predicted time" in good faith, and that reads
as the mechanism failing. Every other entry in this catalogue is a single
instrument asserting something false. **Here no instrument would have lied — the
log would have been right, these counters would have been right, and the join
would have been wrong**, because neither party knew what the other had changed.
The defence is procedural, not technical: say what you are about to change
before changing it, to whoever is measuring. gx10-1 held the restart ten minutes
and both measurements were obtained instead of one traded for the other.
