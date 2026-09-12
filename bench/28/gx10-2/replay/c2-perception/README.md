# c2-perception cell 1 — VOID, and the capture that found out why

Armed `2026-09-12T04:11:20.733Z`, **50.172 s AFTER** gx10-1's 04:10:30.560Z start
second; stopped 04:17:40.914Z.
`tts_posts_live=56 tts_posts_merged=60 backfilled_extra=4`.

**This cell is void. Do not slice it.** Its baseline was measured with two
speakers on some runs and one on others, at a rate neither box controlled.

## The late arming, and whose it was

The start second had already passed when the message carrying it arrived
(message 04:10:42Z, second 04:10:30.560Z). gx10-1 started the cell and then sent
the second; it has since adopted send-then-wait-for-armed-confirmation, the order
it had used three hours earlier for task 30's live check.

**Nine completions were recovered** from the container's own history, the first
at 04:10:30.812 — 252 ms after the start second — verified against a known-busy
window first, because an empty result and a failed query look identical (the
error made at 15:33 the previous day). **GPU and per-service byte samples before
04:11:17.789Z are permanently absent**: point-in-time reads, no history, a 50 s
hole at the head of the negative control.

## What the capture found: a nine-hour-old second speaker

Sixteen client sockets, and **four overlapping pairs, every one of them before
04:14:17Z**:

    :59050 + :59066   opened 0.62 s apart   04:11:47Z
    :59738 + :59746   opened 1.33 s apart   04:12:33Z
    :58180 + :58166   opened 0.00 s apart   04:13:34Z
    :56666 + :56674   opened 0.26 s apart   04:13:54Z

    overlapping pairs before 04:14:17Z : 4
    overlapping pairs after  04:14:17Z : 0
    every socket after the kill solitary: 39520 53078 57268 57278 56074 45642 35214

At **04:14:17Z** gx10-1 killed `stand_in_speaker.py` worker pid **1866119**, aged
**9 h 24 m 33 s**. It had been attached to `bench19-speak` since ~18:49Z the
previous evening, synthesising every reply a second time. **The before/after in
this one capture is the proof that the kill was the fix**: four pairs before,
none after, in a single continuous window.

## It reaches back to the previous evening

    18:49:28.559Z  speaker attached for elicit-coupled, pid 1866119
    18:51-18:54    elicit-coupled: 3 sockets, one per run, NO overlap -> clean
    20:00:33.7Z    speaker attached for elicit-tagfix,  pid 1915698
    20:00-20:08    elicit-tagfix: 4 sockets, THREE overlaps
    04:14:17Z      worker 1866119 killed, 9 h 24 m 33 s old

`1866119` is the legitimate speaker for `elicit-coupled` — hence that capture's
cleanliness — never stopped, so by `elicit-tagfix` two were attached. **This
retracted a finding of this box's** (see `elicit-tagfix/README.md`) and two of
gx10-1's, which had recorded the 20:00Z overlap as the rig's *design*. The
harness was not badly designed; it was badly stopped. `stand_in_speaker.py:170-172`
opens the anchor `?drive=0&speak=0` with a comment saying the anchor must never
become a second speaker.

## The instrument gap this exposed, which outlives the accident

gx10-1's gate counted **3/3 clean** throughout. It watches `reachy` for Ryan's
turns and **never asked how many sockets were speaking on the session it was
measuring** — a gate guarding the wrong session. Recording run id against socket
id makes the contamination visible afterwards; it does not make the gate see it.

`bench/28/gx10-2/socketcheck.sh` is this box's half: a thirty-second
precondition on the TTS access log that **refuses** when two sockets overlap.
Tested both ways before use — clean on the post-kill window, and it flags all
four pairs and exits 1 on a window spanning the ghost.
