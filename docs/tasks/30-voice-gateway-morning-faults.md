# Task 30: the first word of the morning, the gate's reason, and one voice

For `gx10-1` (the brain's box; code in `brain/src/brain/gateway_voice/`,
`brain/src/brain/turn/`, the store's ledger writer, tests), with one
read-only item for `gx10-2`. Ryan's decisions on 2026-09-11 (16:10Z),
after task 28's morning: "Never mind on the mute. Fix the upload limit.
Record the gate. Overlapping replies queue, but a barge clears the
queue." Results 28 (`docs/results/28-qwen-single-box.md`, gx10-1's
"Fault 1" and "Fault 2" and Part G's class 2) hold the evidence.

Order across the two open briefs, because Part A here bites every
morning and Part C touches the same path task 29 changes: **Part A and
Part B of this task first, then task 29, then Part C of this task.**
Results `docs/results/30-voice-gateway-morning-faults.md`, raw under
`bench/30/`. No mute is built (Ryan's word).

## Part A: the first utterance after a long idle is lost

Results 28: the realtime audio session opened 06:35Z had an audio clock
of 31,302 s when Ryan spoke at 15:16Z, and the STT commit failed with
"realtime audio exceeds the configured upload limit"; the utterance was
dropped and the turn closed from a partial. Once in the log, on the
first word after 8.7 hours of quiet. The string is not in this repo's
Python; it is the STT service's (`stt-nemo-speech.service` on gx10-2).

1. **gx10-2, read-only:** in the STT service's code and unit
   environment, what the limit is (bytes, seconds, or samples), what it
   is measured against (the session's cumulative audio, the audio since
   the last commit, or the buffered audio), its value, and whether the
   service exposes a per-session reset. Report the exact lines. No
   change on gx10-2.
2. **gx10-1:** from that read, the smallest fix at the right layer. If
   the limit is on cumulative session audio, the gateway keeps the
   audio clock from growing across silence: reopen or reset the STT
   session after idle beyond a threshold (well under the limit at 16
   kHz mono 16-bit, with the arithmetic recorded), or reset it on each
   turn end, whichever the service supports. If the limit is on the
   audio of one commit, the gateway is committing the whole idle period
   and must not; say why it did. The fix is not raising the limit.
   Read (gx10-2, results 30, c196677): the cap is 512 MiB of
   cumulative audio per realtime WebSocket, the built-in default with
   no override set, 4 h 27 m at 16 kHz mono PCM16 under the stricter
   reading; no event resets it, `input_audio_buffer.clear` discards
   only buffered audio; the only reset is closing and reopening the
   socket, which the vendor's own playground client does on every
   `input_audio_buffer.committed`. So one socket per utterance is the
   reference behaviour, and the choice is between that and reopening
   after idle beyond a threshold well under 4 h 27 m; take the one
   whose cost on the first word's latency is smaller, measured.
3. Test: a session idle past the threshold, then an utterance,
   transcribed; a session with two utterances an hour apart; the
   existing STT tests unchanged. Live: the brain restarted by its unit
   in a window Ryan gives, left idle for longer than the threshold,
   then one spoken sentence from Ryan, transcribed and answered,
   recorded with the log lines.

## Part B: every turn that produced no run says why

Results 28: 91 of 214 `turn_marks` today carried a null run id, 87 of
them clean finals of a median 4 words, and no ledger row says which
gate dropped them. "Hey Rich." (Ryan's "Hey Reachy") was one.

1. Every path that ends a turn without a run writes one ledger row
   (`source` `gateway`, the existing value; no migration) with
   `gate` (the deciding gate's name from `brain/turn/gates.py`,
   `GateStack`'s vocabulary), `reason` (the gate's own reason string),
   the transcript's characters and words, `n_present` and its
   freshness as the gate saw them, and the `turn_marks` row's id, so
   the two join. The gate's decision is not changed by this task.
2. A test per gate outcome, on the fixture day; the console's "a day's
   speech" view (task 23) shows the gate and reason beside each turn
   that produced no run (the route is already in the contract; add the
   two fields to its row, contract line updated with the OpenAPI test).
   The same shape on run termination (added 2026-09-11 16:30Z from
   results 29 item 7): a run that ends `ABORTED` writes one ledger row
   with `why` (a Pi barge-in, a drive socket closing, the abort for a
   voice turn, a watchdog, a cancel from the console), the run id, and
   whether it had streamed; today 193 aborted runs since 09-06 carry
   only the effect (`tts_cancel` on 55, nothing on 136) and no cause.
3. Report: over the first live day, the breakdown of null-run turns by
   gate and reason, the breakdown of aborted runs by `why`, and the ten shortest transcripts that were
   answered against the ten longest that were not. The name gate's
   behaviour on a mis-heard name is a finding to state, not to fix
   here.

## Part C: one voice at a time (after task 29)

Results 28 Part G: two spoken runs on one session stream into the one
TTS engine and both starve; the brain's "last speaker wins" governs
only which socket paces decode, and each driven socket keeps its own
TTS connection and queue. Ryan's rule: **a new reply admitted while
the robot is speaking waits for the current reply to finish (queue);
a barge-in cancels the speaking reply and clears the queue.**

1. Admission at the driven-speech attach (`session.py`, the path the
   brain speaks on): a run whose speech would start while another run
   on the same session is speaking (a socket attached and not yet at
   its terminal, or a `speech_outcome` unwritten) is queued, not
   started; its text accumulates; it starts when the current run's
   last audio is sent. The queue is per session and bounded (two;
   the third replaces the second, recorded).
2. A barge-in, as the Pi delivers it today (a user final during
   playback that the Pi's rules admit; `docs/rules/voice-gateway.md`
   section 4), cancels the speaking run through the existing cancel
   path, marks it `cancelled`, and drops every queued run with its own
   `speech_outcome` `cancelled` and a ledger row saying `barge`. The
   new turn is then the only speaker.
3. What does not change: the ambient yield rule (priority-1 calls abort
   for a voice turn), the first-clause hold, the cutter, the
   spoken-outcome recorder's existing outcomes. Tests: two runs
   admitted 2 s apart (second queued, starts at the first's last
   audio, both `spoken`); a barge during the first with one queued
   (both `cancelled`, the barge's run `spoken`); a queue of three
   (third replaces second). Live: two harness turns on a bench
   session the Pi does not speak (`bench19-speak`), traced with task
   28's overlap column, zero overlap; then Ryan's own barge-in on the
   robot, in a window he gives.

## Rules

The robot's live session is never a bench (CLAUDE.md); every live check
that speaks runs on `bench19-speak` unless Ryan gives a window. `make
test` and `make lint` clean; the brain restarted by its unit only; stop
by PID; no engine or `deploy/` change; nothing over 5 MB under
`bench/30/`; one UTC step line per boundary, clock read in the same
command; every number with its command. If a part cannot be completed
as written, do the rest, record the block, and stop.
