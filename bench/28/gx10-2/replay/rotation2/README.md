# rotation2 — armed for a rotation that never came, and worth more than one that did

Armed `2026-09-11T17:53:08.263Z` against a rotation due 18:21:55.144Z (gx10-1's
17:51:55.144Z session open + 1800 s). Stopped 18:18:34.426Z. **That rotation
never happened**: gx10-1 restarted the brain at 18:17:05Z for the engine-knob
proof run, which resets the STT session and moved the next rotation to 18:47:08Z.

It told me within a minute, unprompted. The window was armed on a dead anchor
for about that long and reported nothing false. **What would have failed is
silence, not lateness** — see the near-miss entry in `rotation1/README.md`, where
the same trap was caught *before* the change rather than just after it.

## What it caught instead: the restart, from the far end

    18:17:06Z   socks 1 -> 0   stt_rx 48,714,006 -> 0
    18:17:08Z   socks 0 -> 1   stt_rx          0 -> 21,132

Independently confirms gx10-1's 18:17:05Z restart and 18:17:08.061Z session open,
to the second, from the box holding the other end of the socket.

## And it closed a caveat rotation1 could not

`rotation1` observed `socks 1 -> 1` across the 17:50:03Z reopen and **declined to
claim a 1 -> 2 transition it had not seen** — the close and the open fell inside
one 1 Hz sample, so only the counter restart was evidence. That left open whether
this sampler can resolve a socket transition at all.

It can:

| window | event | socket gap | what the sampler saw |
|---|---|---|---|
| rotation1 | reopen, gx10-1 open cost 2.4 ms | sub-second | `1 -> 1`, counters restarted |
| rotation2 | restart | ~2 s | **`1 -> 0 -> 1`**, counters restarted |

So rotation1's `1 -> 1` was a genuine sub-second reopen, not a blind spot that
would have hidden any transition whatsoever. The caveat was right to state and is
now closed by evidence rather than by assumption — from a negative control that
was not planned and arrived only because the restart landed at the wrong moment.

## Also in the window

29 speech POSTs, 17:55:09.212Z .. 17:57:37.178Z — the `elicit-both-floors` arm,
which ran underneath this one on its own label. They are that window's record,
not this one's; see `elicit-both-floors/README.md`. `backfilled_extra=0`.
