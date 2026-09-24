# What `behind_ms` is, read from the code before it was called a finding

Read 2026-09-24T02:5xZ on gx10-1, against body 0.8.3 live on the robot.
Prompted by the planning session's hypothesis that `behind_ms` is the
speaker buffer's depth at its high-water "by construction" — i.e. that it
restates `buffered_max` and therefore measures nothing.

## It is not the buffer's depth. It is a wall-clock measurement.

`body/src/body/shell/audio.py:3310-3346` and `frames.py:455-462`:

> the wall time between the gateway finishing SENDING this reply
> (`audio.end`, which sets `run.ended_at`) and the device finishing PLAYING
> it

computed as `max(0.0, (self.clock.mono() - run.ended_at) * 1000.0)`. Both
instants are `clock.mono()` **on the Pi**, so the ~3 s gx10-1/Pi skew cannot
enter it and no BST/UTC conversion applies. Two stated properties: it is
quantised by `POSITION_POLL_S` (0.1 s), so the true value is within one tick
BELOW the reported one; and `end_reason` decides whether it is a reading at
all — `drained` is a measurement, `deadline` is a **lower bound** on a device
that stopped consuming. All five observed rows are `drained`.

## Why it nonetheless equals the buffer's cap, and why that is the finding

| quantity | value | source |
| --- | --- | --- |
| `SPEAKER_HIGH_WATER_S` | 3.0 s | `audio.py:187` |
| `high_water_samples` | 48,000 | live `/status`, 16 kHz |
| `buffered_max` observed | 48,312 | the five `body.speaker` rows |
| `behind_ms` observed | 2,945.9 – 3,085.7 ms | the same five rows |

The overshoot of 312 samples is the write that crosses the line being
admitted whole: the block is `self._buffered >= self.high_water_samples`
(`audio.py:1054`), tested before the write, so one chunk may exceed it.

**The agreement is a result, not a tautology.** Two independent quantities —
a sample count and a wall-clock difference — land on the same 3 s because
**the buffer is genuinely full at the moment the gateway stops sending, on
every reply measured.** Had `behind_ms` been the buffer depth by
construction, it would have told us nothing; being a time measurement, it
says the gateway outruns realtime by at least the cap on every reply.

## What it does and does not mean

* **Not first-audio latency.** The buffer is empty at a reply's start
  (`buffered_samples` 0 between replies, confirmed live), and the prefill is
  80 ms. `behind_ms` says nothing about when the first word is heard.
* **It IS the latency of a STOP.** A barge-in or a cancel has to clear about
  three seconds of already-buffered audio, and body 0.8.0's `clear()` is what
  does it. Anything decided at the gateway — a pause, a cut, a mid-reply gap —
  is decided roughly **three seconds upstream of the ear**.
* It is the shell's half of the downstream lead the back-pressure read found;
  the rest is in the socket.

## Not established

Whether `behind_ms` would still read ~3 s if the high-water were raised or
lowered — i.e. whether the gateway's lead is *bounded by* the cap or merely
*larger than* it. One arm at a different `high_water_s` would answer it, and
five rows cannot. Recorded as the open question rather than assumed either
way.
