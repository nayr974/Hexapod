# Task 83: the barge lag (gx10-1)

Box: **gx10-1** (the brain, the body package, the Pi over the head link
on Ryan's standing authorisation). Written 2026-09-24 from Ryan's words:
"I've noticed the barge lag, it would be good to fix that."

## What is known

- Body 0.8.3's `speaker_report` measured `behind_ms` at 2,945 to 3,086
  ms on every reply, a Pi-clock time from the gateway's `audio.end` to
  the device finishing playback, with `buffered_max` at the shell's
  `SPEAKER_HIGH_WATER_S = 3.0` (`audio.py:187`): the gateway outruns
  real time by at least the cap on every reply, so at any moment
  mid-reply about three seconds of audio sit in the Pi's buffer, and
  more sits in the socket (the back-pressure read put the downstream
  lead at up to ~8.6 s).
- The barge route (task 48) is live: the brain detects Ryan speaking
  over the robot and cancels the reply; body 0.8.0 clears the speaker
  buffer on cancel; 0.8.3 counts `cleared_samples` per reply. (CORRECTION 2026-09-24 04:17Z (planning session, docs sweep):
  the clear is a drop and is instant, and it is not the lag; Part A found
  the cancel ordered behind in-flight PCM on one FIFO socket and the Pi's
  reader parked on a no-timeout write, so seconds of already-sent audio
  play after the clear; see bench/83/gx10-1/in-flight.md.) What Ryan
  hears as lag is the time from his first word to the robot falling
  silent, and no instrument has measured that span end to end.

## Part A: measure the lag (reads)

A.1. For every barge in the store (the `chat.abort` or barge rows of
task 48, joined by `run_id` to `tts_trace`, `speaker_report` and the
Pi's `sfx`/`playback` frames): the stamps in order, each named by the
clock it is on: Ryan's speech onset as the Pi's VAD or the STT's first
partial saw it; the brain's barge decision; the cancel frame sent; the
Pi's clear (the `cleared_samples` row, or the `playback` frame that
carries the clear) and the device actually silent. Cross-box stamps
carry their host; the Pi-side spans are Pi-clock only.

A.2. The table: onset-to-decision, decision-to-cancel-sent,
cancel-sent-to-cleared, cleared-to-silent; p50, p90, max, n, query. Say
which term is the lag Ryan feels. If the Pi clears in tens of
milliseconds and the lag is the brain's decision, the fix is upstream;
if the clear itself is slow (a `clear()` that drains rather than drops,
a device buffer beyond the shell's, the 64 ms output latency plus a
period), it is the body's.

A.3. What a barge costs today even when everything is prompt: the
audio thrown away (`cleared_samples` per barge) and whether any speech
plays after the cancel was sent (the `playback` frames after the
cancel).

## Part B: the fix, chosen by A

B.1. If the decision is the term: its rule and constants (how many
partials or how much VAD energy, how long) by file:line at their live
values; the smallest change that shortens it without firing on the
robot's own voice or a cough; a test on the sequence seen to fail
first; the false-barge rate stated as the cost.

B.2. If the clear is the term: the body's clear path by file:line; a
drop instead of a drain, or a smaller high-water (`SPEAKER_HIGH_WATER_S`
at its live value; note what a lower cap does to the underrun margin
the buffer exists for, measured by 0.8.3's per-reply record after the
change); body 0.8.4 with the `is_speech` split of underruns already
owed.

B.3. If both: both, in one brain restart and one body deploy by the
routes in CLAUDE.md, with the way back named.

B.4. The measurement after: A.2's table on Ryan's next barges, same
query; he is asked, in plain words, to interrupt the robot a few times
and say whether it stops sooner.

## Hazards

The usual: a restart is a publish (clean tree, receipt, `git status` in
the restart's call, knobs printed); the Pi deploy by `uv build body
--wheel -o body/env/wheels`, scp, `pip install --force-reinstall
--no-deps`, the daemon's two-call way back, `pip show body`, app status
and camera; a barge test on the robot is Ryan's turn, never a harness's.

## Record

`docs/results/83-barge-lag.md`; queries and tables under `bench/83/`;
the finding into `docs/rules/turn-latency-invariants.md` as the stop's
latency, beside first audio.
