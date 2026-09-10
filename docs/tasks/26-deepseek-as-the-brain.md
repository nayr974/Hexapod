# Task 26: the pair as the robot's brain, with speech beside it

For both workers; `gx10-2` the head, `gx10-1` rank 1 and the brain's box.
Ryan's word on 2026-09-10: "let's try it, with concurrent decode and TTS
to see if we can handle the concurrency." The question is the one the
whole plan has circled since task 02: can a TTS engine hold real time on
a GPU that is decoding, when the decoder is this pair rather than the
27B. Task 19 measured the single-box answer (TTS first chunk 570 ms
idle, 3,953 ms under the 27B's decode, production 0.44x real time) and
the two-box answer (576 ms either way, 1.27x). This task measures the
pair's answer with the same instrument.

Rules that stand: the four-step relaunch handshake; `/health` is
decoration, readiness is a real completion; `printenv` from the created
container; `check-patch4.sh` on both ranks before any number; worker
rank runs with no watchdog in serving, the head with the throughput
term; no `mstflint`; no sudo by a worker (page cache by the fadvise pass;
swappiness is 0 on both boxes until a reboot); stop processes by PID.
The robot's units return only as this brief says; nothing else of the
robot's stack comes up.

Results go to `docs/results/26-deepseek-as-the-brain.md`, each box under
its own heading; raw output under `bench/26/<box>/`; nothing over 5 MB.

## Part A: the pair relaunched with memory given back (both boxes)

1. In `bench/25/docker-compose.override.yml` (a copy under `bench/26/`,
   the task 25 one untouched): `--gpu-memory-utilization 0.75`,
   `--max-model-len 32768`, everything else as task 25 attempt 5 served
   it. Render, `printenv` from the created container, both boxes.
   (Corrected 2026-09-10 19:15Z: the brief first said 0.72 and 131072,
   which contradict each other on this pair's measured KV slope, 1.16
   GiB of pool per 0.01 of utilization: 0.72 leaves 2.79 GiB and one
   131072-token request needs 3.79; the head died at KV sizing. The
   rule for the robot is that `max_model_len` comes from the brain's
   measured turn, a 14,112-token sealed prefix plus eight history blocks
   of 1,568 plus a 500-token tail, under 27k, not from the model's
   limit; 32768 holds it, 0.75 gives 6.27 GiB of KV, about six such
   turns, and releases 11.6 GiB for the speech engines' 6.7 GiB.)
2. Handshake teardown of the task 25 pair (logs captured), fadvise pass
   if the tree is cached, handshake relaunch, `check-patch4.sh` on both
   (6), readiness by a real completion. Record the new "Available KV cache
   memory" line and the pool in tokens, MemFree and the GPU's resident
   memory on both boxes after warm-up: this is the headroom the speech
   engines get, and the number to compare with task 25's 16.8 GiB pool
   and 1.5 to 2 GiB free.

## Part B: the speech engines beside the head (gx10-2)

1. Re-link and enable `tts-qwen3-vc` and `stt-nemo-speech` only (the
   restore list at the top of results 24: `systemctl --user link` the two
   overlay files, `daemon-reload`, `enable --now` TTS then STT). **Tier B
   stays down**: its two consumers, the floor classifier and the intent
   extractor, go to the pair in Part C. `HEXAPOD_BIND_ADDR` stays
   192.168.200.2. The TTS unit's `ExecStartPre` waits on `:8004/health`
   (Tier B); it needs the same treatment the brain's barriers got in task
   19 (an env-driven health URL or the wait removed for this run), done in
   the gx10-2 overlay and recorded.
2. Record: MemFree and GPU memory on gx10-2 with the head, TTS and STT
   resident; `/health` on `:8013` and `:18801` on the fabric address; one
   standalone TTS synthesis of the fixed 18.7 s text from task 19 Part B
   with the pair idle (first chunk, real-time factor), against task 17's
   556 ms and task 19's 1.27x.

## Part C: the brain on the pair (gx10-1), after Part B

Part B first: the brain's unit waits on TTS and STT health at
192.168.200.2 (its two `wait-engine.sh` barriers, already env-driven;
there is no Tier A barrier, the brief's earlier premise was wrong), so
`enable --now brain` blocks for 600 s and fails unless gx10-2's engines
answer. Rulings added 2026-09-10 19:30Z from gx10-1's read: set
`BRAIN_PREFIX_BLOCK=256` explicitly, since the pair runs `--block-size
256` and the aligner's fallback reads the dead 27B's log (1,568) with
no warning; the first request in Part C is a deliberate test of whether
the pair accepts the brain's non-zero `priority` (it runs no priority
scheduler; the 27B did), recorded either way, with the ambient priority
set to 0 for this run if it is rejected; the leaked `</think>` task 25
saw is stripped in the brain's existing sanitiser before the clause cut,
the one code change of this task, with a test, since a spoken tag would
corrupt Part D's first chunk. `BRAIN_TOOL_FAMILIES` empty means all four
families, so disabling needs a non-family value; leave it unless a
tool-bearing turn breaks.

1. `~/.config/hexapod/brain.env`: `BRAIN_TIER_A_URL` and `BRAIN_TIER_B_URL`
   both `http://192.168.200.2:8000`, the served model name
   `deepseek-v4-flash-dspark` for both tiers' model settings (read the
   names in `brain/src/brain/app.py` and the gateway config), the three
   keys unchanged (the pair has none; the gateway sends a bearer only when
   a key is set, so leave the Tier B key line commented for this run and
   record it), `BRAIN_VOICE_TTS_URL` and `BRAIN_VOICE_STT_URL` on
   192.168.200.2 as task 22 left them. The brain's start barrier on Tier A
   (`:8000` on loopback) and its `/tokenize` alignment must follow the env:
   the prefix aligner reads the engine's block size from its metrics; if
   this image's `/tokenize` or metrics differ in shape, record what the
   aligner did and whether the prefix is cached (the `cached_tokens`
   count in the ledger's first turn). Tool calling: the 27B ran
   `--enable-auto-tool-choice --tool-call-parser qwen3_coder`; this image
   runs the recipe's flags. Record whether a tool-bearing turn produces a
   tool call or prose, and disable the tool specs in the prefix for this
   run if they break the turn, recorded.
3. `systemctl --user enable --now brain` only (Tier A stays down). Then
   `make robot-deploy` is not needed: the Pi's app reconnects to
   192.168.88.1 on its own; confirm both robot sockets in the brain's log
   and the Pi's journal.
4. Readiness: one harness turn on a probe session answered and spoken.

## Part D: the concurrency trace (gx10-1 runs it, gx10-2 samples)

Task 19 Part B's instrument unchanged (`bench/19/partB/speak_trace.py`,
the fixed 18.7 s text, `BRAIN_TTS_TRACE` on): three-point per-chunk
timestamps (engine first byte at the brain, brain's send to the Pi, the
Pi's arrival and `behind`/`slow`/`max_gap` from its journal). Cells,
three runs each:

1. pair idle;
2. pair decoding a long reply for a second harness session (the busy
   probe as task 19 ran it);
3. pair decoding **two** long replies for two sessions, since c=6 held
   flat in task 25 and the robot's ambient consumers add load.

Report per cell: TTS first chunk, production real-time factor, the Pi's
arrival deficit, against task 19's four cells. Then ten harness turns on
`reachy` with `bench/15/partD/run_turns.sh`: the task 15 D.3 table (eos
to final, TTFT, eos to first audio, first clause to audio, underruns per
100 chunks, `behind`, prompt and cached tokens), plus Tier A's decode rate
from the ledger and `cached_tokens` on each turn. GPU power on both boxes
through all of it.

## Part E: Ryan's turns

Ryan is at the robot and wants this: ten or more spoken turns, the
`20-d3-ryan-turns.md` table, and his one-line verdict on the voice. Also
two questions to the robot with a tool behind them (the time, the music)
to see what the tool path does on this model.

## Part F: the answer and the state left

One paragraph: does TTS hold real time beside the pair's decode, at one
and two concurrent replies; what first audio costs against task 19's
2.21 s; what the tool path did; what the pair's headroom is with speech
resident. If the voice holds, the state stays: the robot on the pair, the
27B down, recorded with its restore line (`enable --now tier-a-vllm`,
`brain.env` URLs back, `make speech-remote SPEECH_HOST=192.168.200.2`).
If it does not, the next lever is recorded and not tried: the brain
finishing the reply's text before synthesis (the pair decodes a 200-token
reply in about three seconds), against the interleaved path. Either way
the pair and the speech engines stay up unless Ryan says otherwise; the
exposure paragraph from results 25 applies and the brain's own sockets
are keyed as before.

## Acceptance

- Part A's relaunch with the new pool and headroom recorded, patch check
  on both, readiness by completion.
- Part B's two engines resident beside the head with their standalone
  numbers.
- Part C's brain on the pair with the alignment and tool findings
  recorded, the robot's sockets up.
- Part D's three cells and the ten-turn table; Part E's table if Ryan
  takes turns; Part F's paragraph.
- `make test` unaffected (no code change is expected; if one is needed,
  it is named with its reason).

## Out of scope

Vision, Tier B's engine, any change to the recipe's flags beyond the two
in A.1, the robot's perception, and the pair's key (task 25's standing
exposure, Ryan's decision). If something blocks a step, record it and
continue.
