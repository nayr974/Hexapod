# Task 19: the speech engines on the second box

For `gx10-1`, after task 18's write-up is pushed and never inside a
nightly window (01:45 to 04:45 local). Tasks 10, 13, 14 and 15 all ended
at the same wall: on one GPU the TTS engine produces audio below real time
while Tier A decodes the reply, and that is where the remaining first-audio
latency and the underruns Ryan hears come from. Task 17 put the STT, TTS
and Tier B engines on `gx10-2`, reachable on the LAN, with their standalone
numbers recorded. This task points `gx10-1`'s brain at them and measures
the same turns on two arms, so that the two-box question has numbers before
the 200G cable arrives and before any decision about what runs where.

The path between the boxes today is Wi-Fi at both ends: `gx10-1`'s wired
port is the robot's head link, and `gx10-2`'s wired port has no carrier
(task 17 Part A). Task 17 A.2 measured that hop from `gx10-2`: ping p50
6.7 ms, p95 75 ms, five of sixty over 50 ms; 33 Mbit/s on one stream and
176 on eight. Bandwidth is not the constraint (24 kHz PCM is 0.4 Mbps); the
latency tail is, and the measurement is designed so that transport and GPU
contention are told apart rather than assumed. When the wired port or the
cable exists, Part C runs again on that path and the two are compared.

The engine addresses are in `bench/17/speech-box.env`, committed:

```
BRAIN_VOICE_STT_URL=ws://10.0.0.46:18801/v1/realtime
BRAIN_VOICE_TTS_URL=http://10.0.0.46:8013
BRAIN_TIER_B_URL=http://10.0.0.46:8004
```

Model names, voice and sample rate are unchanged. `BRAIN_TIER_A_URL` stays
local. Two things task 17 found that apply here: Tier B and STT on that box
answer on `10.0.0.46` only, not loopback; and Tier B with thinking left on
and a short budget returns `content: null`, so any hand-written probe sends
`chat_template_kwargs {"enable_thinking": false}` as the brain already does.

Results go to `docs/results/19-two-box-speech.md`. Raw output under
`bench/19/`; nothing over 5 MB.

## Part A: the switch, as a one-line change

1. The brain already reads the three URLs from `~/.config/hexapod/brain.env`.
   Its unit does not: `deploy/brain.service`'s two readiness barriers curl
   `127.0.0.1:8013` and `127.0.0.1:18801`. Make the barriers follow the env
   file (a health URL per engine, defaulting to loopback, or whatever
   mechanism systemd expands cleanly; record the one chosen and why), so
   that switching arms is an edit to `brain.env` and one restart, with the
   local engine units stopped or started as the arm needs.
2. The remote arm stops `tts-qwen3-vc`, `stt-nemo-speech` and `tier-b-vllm`
   on this box, so its GPU holds Tier A alone. Record what the unit
   dependency graph does when they are stopped (whether the brain stays up
   on Tier A alone, or needs a drop-in for the measurement), and the memory
   the box reports with them down. Do not change Tier A's fraction; the
   baseline is measured first and tuning is not this task.
3. From task 17's finding: `make units-install` creates
   `~/.local/state/hexapod/log` before copying the units, so a clean box's
   first start does not die at `209/STDOUT`. One line in the Makefile; the
   units and their comments are left as they are.
4. Two `make` targets or one script, `speech-local` and `speech-remote`,
   that do the whole switch and print the resulting `/health` of the brain
   and the four engines it is using. Verify each direction once before
   measuring.

## Part B: the trace that separates transport from production

Task 15 D.3.3 said what would separate the network from the gateway's
failure to produce chunks at real time: a per-chunk arrival trace under a
fixed synthetic reply, and it did not take one. Take it here.

1. A fixed text of about 20 s of speech (the same text every run), driven
   through the brain's own speak path to the Pi (the mechanism task 10's
   `--drive-speak` or the console uses; not a direct call to the engine),
   with per-chunk timestamps at three points: the engine's first byte as
   the brain's TTS adapter sees it, the brain's send to the Pi, and the
   Pi's arrival and playback deficit from its journal (`behind`, `slow`,
   `max_gap`, as task 15 read them).
2. Four cells: local arm and remote arm, each with the GPU idle and with
   Tier A decoding a long reply for a second harness session at the same
   time. Three runs per cell. Report per cell: first chunk, real-time
   factor of production, the arrival deficit at the Pi, and the difference
   between the brain-side and Pi-side traces, which is the head link's
   share and should be the same in every cell.
3. On the remote arm, the gap between the engine's standalone first chunk
   on `gx10-2` (556 ms, task 17 Part C) and what the brain sees is the LAN
   hop's share; state it.

## Part C: the turns

The ten harness turns of `bench/15/partD/run_turns.sh`, unchanged, on each
arm, twice each in ABAB order so that drift is visible. The table is task
15 D.3's: eos to final, TTFT, eos to first audio, first clause to audio,
total, underruns per 100 chunks, `behind` as a share of the reply's wall,
prompt and cached tokens, hold seconds. Add per arm: Tier A's decode rate
from the ledger, GPU power at 1 Hz on this box, and the STT path's own
first-partial and final latency, since on the remote arm the microphone
stream crosses the Wi-Fi hop upstream. Ask the planning session for the
window before each remote run; `gx10-2`'s worker logs its own GPU and
engine lines for the same window and those numbers are reported with its
box named.

The reverse-direction transfer task 17 left open, this box pulling a 10 MB
file served from `gx10-2`, three times, goes here as one line, and closes
task 17 A.2.

## Part D: Ryan's turns

If Ryan is at the robot: ten spoken turns on the remote arm, the table of
task 15's `20-d3-ryan-turns.md`, and his one-line verdict on the cut-outs.
Not blocking.

## Part E: end state and the answer

End on the local arm unless the remote arm is better on both underruns and
first audio in Part C, in which case end on the remote arm and say so; the
flip back is the one edit and a restart either way. Then one paragraph:
what the second GPU buys on this path, what the Wi-Fi tail costs, and what
the measurement would be on the wired or 200G path, with the table row that
supports each sentence.

## Acceptance

- Part A's switch works in both directions with the barriers following the
  env file; the Makefile creates the log directory.
- Part B's four cells, three runs each, with the three-point traces under
  `bench/19/`.
- Part C's ABAB tables, both boxes' power and engine lines for the remote
  runs, and the reverse transfer.
- Part E written; the brain left in the state it names.
- `make test` and `make lint` clean.

## Ryan's parts, none blocking

- Ten spoken turns on the remote arm when convenient.
- `gx10-2`'s wired port: it lost carrier at the 23:30 boot on 2026-09-06;
  when it is back, Part C runs again on that path as an addendum.

## Out of scope

Anything on `gx10-2` beyond using its engines (its worker owns it), the
cable and the pair, any change to Tier A's fraction or any model, and body
protocol v2. If something blocks a step, record it and continue.
