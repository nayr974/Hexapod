# Task 108: a second transcription pass behind a flag (gx10-2 builds, gx10-1 lands and reads)

Written 2026-09-25 by the planning session from results 103 (a892da88).
Ryan's words: "I'm not entirely happy with the STT"; two Part A samples,
a proper-name substitution and a name split across an utterance boundary.

## Why

Results 103 stage 1: a second pass by Parakeet TDT 0.6b v3, already on
gx10-2, costs ~1.1 GiB resident beside a serving Tier B and 17 / 37 / 97
/ 116 ms warm at Ryan's p50 / p95 / p99 / max utterance lengths (180 ms
cold); on a constructed cut name it returns the whole name where the
streaming final lost it. It is the one lever with evidence. The honest
limit: neither of Ryan's real errors reproduces on clean audio, so
whether the pass fixes HIS errors is unknown until it runs on his turns.

## Part A: the service (gx10-2)

A.1. Parakeet served as its own `--user` unit on gx10-2 in the shape task
107 left the speech units (Restart=always / 5 s; a bounded readiness poll
on the bound p2p address; the key handling of the STT unit; never
0.0.0.0, never loopback), under the 1 Hz record; its memory and GPU share
read from the record over an hour beside TTS syntheses before the brain
is pointed at it. One request shape: committed PCM in, text out, a
deadline in the request. The model and revision in `deploy/models.lock`
and `models.md`.

## Part B: the gateway change (gx10-2 builds in the repo; tests seen to fail first)

B.1. Behind `BRAIN_VOICE_SECOND_PASS` (default OFF): on the endpointer's
commit, the committed utterance's audio is sent to the second pass with a
deadline of 250 ms (above the measured p99 warm of 97 and the cold 180,
stated); the reply the brain acts on is the second pass's text if it
arrives inside the deadline, else the streaming final, and the choice is
a field on the turn's marks row (`stt_source` in {streaming, second_pass,
second_pass_timeout, second_pass_error}) with the second pass's latency
and BOTH texts' char counts and a flag for whether they differ, never the
text. Fail-open on every error. The partials path untouched (the
streaming partials still drive onset, barge and the first clause).

B.2. Tests on the sequence: a second pass that returns inside the
deadline (its text used); one that returns after it (streaming used, the
late reply discarded, not applied to the NEXT turn); one that errors;
the flag off (no request made, asserted by the no-outbound-sockets
fixture). Each seen to fail first.

## Part C: the live read (gx10-1)

C.1. Landed at a gated brain restart with the flag OFF; then ON at the
next, with the step line naming both. Over the following day, on Ryan's
turns (session reachy, bench excluded): `stt_source` distribution, the
second pass's latency percentiles, how often the two texts differ, and
the eos-to-first-heard leg (task 95's instrument, by anchor) against the
day before, so the pass's cost on the one number he feels is stated.
C.2. Ryan's ear: whether the robot mishears him less, in his words, and
any new Part A samples with their turn ids read for which source served
them. A difference that the second pass gets wrong is the finding that
turns the flag back off.

## Ryan's word (2026-09-25 06:49Z), verbatim: "Let's build and enable the second-pass transcriber. Keep the silence threshold as a future option."

So task 108 is APPROVED to build and to ENABLE: gx10-2 starts Part A now
(ahead of 95 B.5, which follows), then Part B; gx10-1 lands at a gated
restart with the flag OFF for one restart's sanity (the unit answering,
the marks row shape, zero requests with the flag off), then ON at the
next gated restart, both step lines named; Part C's day read follows
with the flag ON. The flag stays the way back. The min-silence change
(0.5 to 0.7 s, results 103's trade) is recorded as a future option in
task 103 Part C, not taken.

## Hazards

A new service on the speech box is a load with an unknown transient: the
first start under the watchdog, in an announced outage if the record
says its load competes, per CLAUDE.md. No text of Ryan's in any row or
log (chars and a differ flag only). The flag defaults off, so a restart
without the step line changes nothing. The way back is the flag.

## Record

`docs/results/108-second-pass-stt.md`; the transcription term in
`docs/rules/turn-latency-invariants.md` gains the second pass's cost.
