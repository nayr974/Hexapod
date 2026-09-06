# Task 10: turn latency and hardening

Task 09 put the robot on the new brain and measured the live chain
(`docs/results/09-voice-gateway-and-robot-deploy.md`, Part D): 5.0 s from
end of speech to first audio, of which the GX10's own stages are 0.65 s; the
rest is the Pi waiting for a whole first sentence and the TTS engine's first
audio while Tier A decodes beside it. Long replies skipped because the TTS
engine ran below real time under that decode. Two of nine turns died on a
brain defect. The body socket has no token and a stale `.env` handed the
robot to another brain.

This task fixes the defects, closes the security gap, applies the levers
that are already decided, and measures the one lever that is not. No model
changes, no engine flags beyond the TTS chunk size decision 17 already
carries. Ryan is optional for the measurements: the task 08 conformance
client and the task 09 gateway records carry the numbers; spoken turns are
a bonus if he is at the robot.

Results go to `docs/results/10-turn-latency-and-hardening.md`. Logs and
measurements under `bench/10/`.

## Goal

By the end of this task, from files in this repo:

1. Every turn completes: no trailing-system-message failures, a warm prefix
   at brain start, per-turn marks in the ledger so the chain is a SQL query.
2. The body socket and the robot share a token, set in one deploy, and the
   old log with the clear-text voice token is scrubbed.
3. First audio moves earlier by gateway-driven speech with the first-clause
   cut on the GX10 and the chunk-8 setting actually in service, measured.
4. Whether decode paced to speech removes the underruns without costing
   first audio, measured against continuous decode, with a decision.

## Part A: defects and records

1. **Trailing system message.** `system_context` from `chat.send` is merged
   into the leading system message (as a final section, delimited), never
   appended as a second `system` turn. Test against live Tier A with a
   `chat.send` carrying `system_context`, the case the stub never saw.
   Record the contract note in `docs/contracts/body-protocol-v1.md`: the
   field is carried; how it reaches the model is the brain's business.
2. **Per-turn gateway record.** Emit `VoiceSession.marks` as one `ledger`
   row per turn, `source='gateway'`, with the eight marks, the PCM byte
   count sent, and the run id. Also stop opening a NeMo STT session for the
   Pi's per-reply TTS socket.
3. **Prefix warm at start.** One synthetic turn on the aligned prefix before
   the brain's `/health` reports ready; record the time it adds to cold
   start.
4. **Rollback race.** `robot_rollback.py` polls the daemon's status with a
   bounded deadline before its start-app POST. Test it once for real.
5. **Correct task 04's claim** where it is quoted that NeMo-Speech.cpp has
   no server mode: a one-line note in `docs/results/04-stt-bakeoff.md`'s
   findings pointing at task 09 B.1. This is the one edit to an earlier
   results file this task may make.

## Part B: tokens

1. Generate a random token on the GX10, store it in
   `~/.config/hexapod/brain.env` as `BRAIN_TOKEN` (600), and add
   `REACHYD_TOKEN` to `body/env/overrides.env` as a reference to a local
   secrets file, not a value; the deploy tool reads the value from
   `~/.config/hexapod/robot-secrets.env` and never prints it. Confirm the
   robot's app sends it on `/robot` (read the Pi app's client for the
   header or query field it uses) and that the brain rejects a connection
   without it.
2. Deploy with the token in the merged `.env`, restart the brain so the
   token-masking filter is active, verify from the robot that both sockets
   reconnect, and verify from a third host that a bare `websockets.connect`
   to `/robot` is refused.
3. Scrub the historical `brain.log` with the command task 09 recorded, and
   confirm with a grep that no token value remains in any log under the
   state directory.

## Part C: the free levers, applied and measured

1. **Chunk 8 in service.** Task 09 found the container still on chunk 4.
   Apply the committed `deploy/tts-qwen3-vc/voices.json` for real (the unit
   mounts it; restart the TTS unit and read the served config back), and
   record it.
2. **Gateway-driven speech; the Pi plays only.** Ryan's direction on
   2026-09-06: the robot does not orchestrate TTS chunking; the GX10 does.
   Turn the gateway's drive mode on: the gateway cuts the run engine's
   deltas at the first clause boundary (comma, semicolon, colon, dash, or a
   sentence end; minimum eight words) and at sentence boundaries after,
   synthesises, and pushes the audio. A minimal patch to the existing Pi
   app in `~/Repos/RRRobot/robot`, on a branch named `hexapod/play-only`,
   behind a new `.env` flag `TTS_DRIVEN_BY_GATEWAY=true`: when a reply
   starts, the Pi opens its TTS socket and sends one `tts` request with no
   text and `driven: true` (an addition the contract records), then plays
   every chunk until `audio.end`; it issues no per-sentence `tts` requests
   and keeps its playback accounting, filler cadence and barge-in clobber
   as they are. The flag off restores today's behaviour, so rollback is a
   flag flip plus the previous wheel. Record the diff in the results file
   and in `bench/10/`, deploy with the tooling, keep the branch in the
   RRRobot clone (do not push RRRobot; it is Ryan's repository), and add
   the `driven` field and the play-only mode to
   `docs/contracts/voice-protocol-v1.md` as a v1.1 addition. If the Pi
   patch turns out larger than about 150 lines, stop, record why, and fall
   back to patching the Pi's own cutter to the same clause rule.
3. **Measure.** Ten conformance-client turns through the voice path is not
   possible without audio, so: ten spoken turns if Ryan is at the robot;
   otherwise feed ten recorded LibriSpeech utterances from task 04's
   manifest into the gateway with the task 04 harness as the microphone,
   with the Pi's real TTS socket left in place, and take the timings from
   the new ledger rows. Report end of speech to first TTS request and to
   first audio sent, p50 and p95, against task 09's 2.07 s and 5.03 s.

## Part D: decode paced to speech, the experiment

The lever the plan has not decided (`REWRITE-PLAN.md` 6.1, last bullet).
Implement behind a knob, `turn.decode_pacing`, default off:

- Continuous (today): one streaming request, `max_tokens` at the reply cap.
- Paced: the brain requests the reply in bursts. Each burst is one
  streaming request with `max_tokens` sized to about one sentence (a knob,
  default 40 tokens) that stops at a sentence boundary via `stop` or
  post-hoc truncation; the next burst is issued as a continuation on the
  same prefix plus the text so far (cached by Tier A) when the unspoken
  text buffer falls under a threshold (a knob, default 6 s of speech at
  the measured 15 chars/s). The turn's frames to the Pi are unchanged; the
  Pi sees the same deltas, later.

Measure both modes on the same ten inputs from Part C.3, gateway records
and the Pi's per-utterance summary from its journal: first TTS request,
first audio, underrun count, `behind` percentage, total turn time, Tier A
tokens per second while TTS runs, and the number of bursts. Ten turns each
mode; the effect sizes in task 09 were seconds, so ten resolve them.

State in one sentence which mode wins on underruns and what it costs in
first audio and total time, and whether the paced mode becomes the 6.1
rule. If paced wins, leave it on; if it loses, leave it off and say why.

## Acceptance

- Part A's five items done, with the live Tier A test for the system
  message and the rollback re-test recorded.
- Part B: the token is required on `/robot`, the robot reconnects with it,
  a bare connect is refused, and the log grep is clean.
- Part C: chunk 8 confirmed in service; the Pi patch recorded and deployed;
  the ten-turn measurement table with the comparison to task 09.
- Part D: both modes measured on the same inputs, the sentence written,
  the knob left in the winning position.
- `make test` and `make lint` clean; new tests for the system-context
  merge, the ledger marks, and the paced-decode burst boundary.

## Ryan's parts, none blocking

- Be at the robot for spoken turns if convenient; otherwise the harness
  stands in.
- The persona files, still open from task 08.
- Consider stopping the old reachyd on the Mac after Part B, since it still
  accepts the robot's body socket without a credential.

## Out of scope

The mind and ambient consumers, tools, gates, the console API, body
protocol v2, the wide-face dependency on the Mac (Phase 4), the second GX10,
and any engine or model change. If something blocks a step, record it and
continue.
