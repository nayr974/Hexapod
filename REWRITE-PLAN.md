# RRRobot on the GX10: rewrite plan

Written 2026-09-04 from a full survey of `C:\Repos\RRRobot` (about 117k lines
of Python across four hosts), revised the same day after Ryan's goal list.
Companion documents: `DESIGN-SUMMARY.md` (hardware, power, compute) and
`RRROBOT-ONDEVICE-REVIEW.md` (the earlier port-in-place review, superseded by
this plan where they differ).

Decision recorded here: this is a **rewrite that keeps the rules and the wire
contracts**, not a port. The current code was refactored through OpenClaw,
ElevenLabs, LM Studio, Claude CLI and Cortex eras and carries each of them.
What survives is the behaviour it learned: the thresholds, the gates, the
state machines, the failure modes written down in comments. Those are about
two thousand lines of rules buried in a hundred thousand lines of
implementation.

Design stance, stated once: everything running on the Reachy's Pi is a
compromise. The target is a state-of-the-art conversational agent, which
means the best STT, TTS and LLM that run on the GB10 at streaming latency,
with the Pi reduced to a microphone, a speaker, a camera and a set of
motors. Pi-side VAD was tried and was not good enough; that is why the
whole voice stack moved to Cortex, and the rewrite keeps it off the Pi.

## 1. Goals and non-goals

Goals:

1. One brain host (GX10, Ubuntu 24.04 arm64, CUDA) running everything that is
   not on the Reachy CM4 or the Teensy. Cognition never depends on a network:
   no cloud model, no subscription CLI, no LAN service in the turn path.
2. Voice quality and latency at least as good as today's Cortex path, with
   the model choices decided by a bake-off on the GX10, not inherited.
3. Same felt behaviour as today at the desk: turn-taking, silence, barge-in,
   the personality engines, presence, the nightly consolidation.
4. Home integrations kept: Roon, Home Assistant, the briefing fetch (weather,
   feeds, calendars) and the music-to-mood wire. They run when the home LAN
   or internet is reachable and degrade cleanly when it is not.
5. A full console: state views, runs and jobs, knobs, perception frames and
   galleries, voice settings, robot control. Same scope as today's, on the
   new data plane.
6. Two bodies, one brain: the Reachy Mini is the conversational body (face,
   head, mics, speaker, expression); the hexapod is the mobile body (depth
   camera, lidar, IMU, legs), with its sensors wired directly to the GX10.
7. Map-frame spatial memory and a navigation tool surface from day one.
8. Smaller. Target under 40k lines of Python for the whole stack, with the
   rules extracted into pure functions that have tests.
9. The existing Reachy app keeps working against the new brain during the
   transition, so the robot never goes dark for weeks.

Nice to have, if the measurements allow:

- Speaker diarization, on the GPU this time (it was CPU-only on the
  workstation for memory reasons that do not apply on 128 GB).
- The Coral Edge TPU, already in hand with a working face model, as the
  Reachy's local gaze tracker fallback and possibly as a low-power presence
  detector.

Non-goals:

- Byte-parity with today's prompts, ROOM.md layout or console markup.
  Parity of behaviour is checked by golden tests and a replay harness.
- Earshot, every Claude CLI path, macOS and Windows anywhere in the runtime.

## 2. What the survey found, in one screen

| Tree | Lines | Verdict |
|---|---|---|
| `brain/reachyd` | 11.9k Py + 5.1k JS | Turn engine rules are excellent and portable. Four provider families, three resident processes, an MCP server, a read-only prover, an R6 pool tracker and a breaker per backend all exist to drive the Claude CLI. All of that goes. Four independent config systems. Six dead stub modules. The `web2` console SPA is real and its feature list is the spec for the new one. |
| `workspace-engines` | 33k | The personality model (`docs/personality-architecture.md`) is accurate and is the single most valuable artifact in the repo. The implementation is 59 scripts that each hand-roll load, save, lock and atomic-write, four invocation paths, a self-block composer duplicated in the brain, eight `.bak` files in git, and a 3,000-line daemon that grew five idle faculties. Almost no third-party dependencies, which is worth keeping. |
| `service` | 16.7k | The belief model (persistence, decay, ego-motion check), the two-tier identity gate, the embedding-keyed anonymous ledger and the wake vocabulary are the keepers. `presence.py` is 3,520 lines with a 465-line tick. The whole performance story is CoreML on an M2 and evaporates. The spatial model assumes the robot never translates; that is the one real architectural break. |
| `cortex` | 6.7k | The realtime voice protocol and its six-way turn-end backstop are battle-scarred and carry as rules. Engines are Windows, WSL2 and Docker specific. Priority scheduling is configured in vLLM and never forwarded by the gateway, so it is inert today. |
| `robot` (Pi) | 31k src + 8k tests | The motion integrator, force bus, voices and emotion specs are clean, well tested, and dimension-agnostic. `audio_subprocess.py` is 4,604 lines with two 500-line functions. Three camera ingest paths coexist. Ghost vocabulary from three retired STT vendors. |

Two hygiene items independent of the rewrite. `robot/.env.cleanup-bak` is
tracked with live tokens (known). New: `workspace-engines/scripts/calendars.txt`
is tracked, its own header says it is gitignored, it is not, and it contains
a private Google Calendar iCal URL, which is a bearer-equivalent secret.
Rotate that URL in Google Calendar settings and add the file to `.gitignore`.

## 3. Target topology

```
                         home LAN / internet (optional, GX10 Wi-Fi 7 client)
                                   | Roon . Home Assistant . feeds . console
 GX10                              |
 +---------------------------------+------------------------------------+
 | engines (systemd, one venv or container each)                        |
 |   vllm-a  Tier A LLM (27B class)  :8002 priority on                  |
 |   vllm-b  Tier B VLM (4B class)   :8004 ambient                      |
 |   stt . tts . (diarizer)          unix sockets                       |
 +----------------------------------------------------------------------+
 | brain (one Python process, asyncio)                                  |
 |   turn engine . tools . context . scheduler . mind jobs . console API|
 |   store: one SQLite (WAL) + rendered markdown views                  |
 |   voice gateway: VAD, endpointer, barge-in, STT/TTS adapters         |
 |   integrations: roon . home_assistant . briefing (fail-soft)         |
 |   nav bridge: ROS 2 client, goals, pose, map queries                 |
 +----------------------------------------------------------------------+
 | perception (one Python process, CUDA)                                |
 |   head: faces . identity . attention . gaze . gist                   |
 |   body: depth camera . obstacles . floor objects . people in map     |
 |   room model in the map frame, fused from both                       |
 +----------------------------------------------------------------------+
 | ROS 2 Jazzy: slam_toolbox . nav2 . depth driver . lidar . TF         |
 |   base_bridge <-> Teensy 4.1 (USB CDC, 100 Hz, CRC)                  |
 +---+------------------+------------------+---------------------------+
     | USB Ethernet     | USB 3             | USB
     | (or Wi-Fi via    | depth camera,     | lidar, Teensy
     |  Pi Zero AP)     | on the base       |
 +---+----------------+
 | Reachy Mini (CM4)  |   conversational body: mics, speaker, head,
 |   thin body app    |   antennas, face camera stream, touch, eyes,
 |   (Coral optional) |   filler banks, motion voices
 +--------------------+
```

Three application processes instead of the current nine-plus across four
hosts. The brain absorbs reachyd, the Cortex gateway, the scheduler, the
workspace engines, the qmd daemon and the integrations. Perception absorbs
the presence daemon, FRS, the SEV detector, scene gist, gaze tracking, and
gains the body's depth camera. Engines stay separate because they are native
processes that can wedge, OOM, or need a different CUDA stack.

Task 02 measured what two engines cost on GB10. There is no MPS or MIG, so
two CUDA contexts time-slice, and a busy Tier B roughly doubles Tier A's
prefill time for the interactive turn. Task 03 found the layout that works:
the floor classifier alone on Tier B, at a 2 percent duty cycle, costs the
interactive turn 0.2 s; the appraiser and the gist stay on Tier A, where
the scheduler folds them into its own steps. Cutting the ambient cadence or
reply length with everything on Tier B did not help, because Tier B being
busy at all is the cost. So `vllm-b` carries the floor classifier and other
sub-second verdicts only, and every ambient consumer with a multi-second
reply goes to Tier A at priority 1. Engines start sequentially: a
simultaneous start sizes the second engine's KV pool against a half-loaded
first engine and fails. Any further CUDA context, STT and TTS included, is
subject to the same tax and must be measured against the interactive turn
before it is admitted. Task 04 priced a streaming STT context at 0.03 to
0.07 s of interactive TTFT, and found that a new CUDA context can fail to
create when page cache is high even with 30 GiB reported available, because
CUDA follows `MemFree`; engines therefore create their context first, while
small, and load weights afterwards. Anything that loads audio needs its own
decoder: the box has no ffmpeg, sox or flac, and torchaudio cannot decode
without them; `libsndfile` through ctypes works. Task 05 added the TTS
engine's share: synthesis costs Tier A's decode 30 to 40 % while the reply
is still streaming and its TTFT nothing, and only one vLLM-Omni TTS engine
fits beside the two tiers, so `deploy/` pins one resident TTS engine with
its memory fraction and starts it after both tiers are healthy.

Task 19 (`docs/results/19-two-box-speech.md`, 2026-09-07) measured the
same chain with STT, TTS and Tier B on the second box over the LAN (Wi-Fi
at both ends, task 17) and Tier A alone on the first. Pooled over two
passes of each arm: end of speech to first audio 3.26 s local against
2.21 s remote, underruns 0.31 against 0.07 per 100 chunks, Tier A decode
6.1 against 11.3 tokens/s, box power 35 W against 12 W; end of speech to
final transcript unchanged at 0.39 to 0.40 s. With the text held constant
a concurrent Tier A decode costs the local TTS engine's first chunk 6.9
times (570 ms to 3,953 ms) and its production falls below real time; on
the remote arm the same decode costs 0.6 ms. The LAN hop is about 20 ms
of first audio and its tail (task 17's 75 ms p95, a 191 ms ping max in
the run) never showed in a turn's audio. So the contention tax above is
not paid when the speech engines have their own GPU, and the brain runs
that way now (decision 19). What runs where on the robot is still open,
since it is a mass and power question as much as a latency one; the
measurement to repeat when the wired path or the cable exists is Part C
as written, and it is expected to move variance, not the median.

### 3.1 The two bodies

The Reachy Mini is the face. It owns everything about talking to a person:
the microphone array, the speaker, the head and antennas, the wide face
camera, touch. It is reactive to people: it looks up at faces and at
objects above the ground. Its camera never feeds terrain, obstacles or
navigation. It does not know where it is.

The hexapod is the body. It owns locomotion and situational awareness: a
depth camera on the base wired straight to the GX10 over USB 3, looking
forward and down at the terrain, the lidar, the IMU and leg odometry
through the Teensy, and the map. Its sensors never feed identity or
attention. It does not talk.

Perception fuses them: the head camera answers "who is here and are they
looking at me", the body sensors answer "where is everything, including the
people, in the map". The room model lives in the map frame and takes entries
from both. Gaze targets go back to the head; navigation goals go to the base.

### 3.2 The head link

The Reachy Mini Wireless has only Wi-Fi and a USB 2.0 host port. The link
carries the voice socket, the body control socket, and the face camera
stream. Bandwidth is not the constraint once the CM4 encodes; latency is.

| Stream | Needs | USB 2 gigabit adapter (~250 to 300 Mbps real) | Pi Zero 2 W AP (~40 Mbps real) |
|---|---|---|---|
| H.264 720p at 15 fps | 3 to 5 Mbps | fits | fits |
| H.264 1080p at 15 fps | 6 to 10 Mbps | fits | fits |
| MJPEG 720p at 15 fps | 25 to 40 Mbps | fits | marginal |
| Raw 720p BGR at 15 fps | ~330 Mbps | no | no |

Preferred: a USB Ethernet adapter on the Reachy's USB-C host port to a
powered hub on the GX10. Wired, deterministic, no radio contention with the
home LAN. Measured 2026-09-06, task 15, with the adapter cabled straight
to the GX10's Ethernet port: from the robot, 1.8 ms p50, 2.4 ms p95, no
loss, against 5.9 ms and a 13 ms tail on Wi-Fi that night and the 88 ms
Wi-Fi figure of task 09; 178 Mbps toward the robot and 147 Mbps toward
the GX10, since the robot's adapter is USB 2.0 behind two hubs sharing the
bus with the audio device. The table's H.264 720p and 1080p rows and the
MJPEG 720p row clear with three to six times to spare; raw video does not.
The "250 to 300 Mbps real" above was 40 percent high for this chain. Both
ends needed a static IPv4 address on a private subnet, since neither took
link-local and the robot's daemon and camera API are IPv4 only.

The camera premise of this section was wrong and task 15 Part E corrected
it: Pollen's daemon runs with media off and owns no camera pipeline. The
RRRobot app owns the camera in-process, a libcamera source at 2304 by
1296 into a tee with a tracker branch, a hardware JPEG branch at 1080p
that the debug API serves, and a face branch. There is no H.264 or RTP
path without a patch, and the patch site is the app's tee, not the
daemon, so the branch is the thin body app's work in Phase 5 (queue,
convert, the hardware H.264 encoder at 720p, RTP payload, UDP), and the
encoder is not exercised on the live pipeline until then because it
shares the codec block. Measured over the link: JPEG frames at 20 ms round
trip p50 and 32 ms p95 at 5, 10 and 15 fps under live conversation, the
CM4's JPEG branch capping fresh frames near 7 per second, one CPU point on
the CM4, the app's own sinks flat, no audio drops; fetch, decode and
downscale on the GX10 about 36 ms p50 against this section's 100 to 150 ms
gaze budget; NVDEC on the GX10 decodes a 720p frame in 2.4 ms. The encode
half is unmeasurable until frames carry a capture timestamp, which the
body app's stream will. Fallback: Wi-Fi to the Pi Zero AP, or to the GX10 itself: task 01
Part A measured that the GX10's MT7925 radio reports AP mode, so the box can
host the fallback access point without the Pi Zero. Decision 4 stands until
Ryan chooses. For Phase 2, decided 2026-09-05, the Reachy stays on its own
Wi-Fi on the home LAN and the GX10 is reached over the LAN; the head-link
measurement waits for the USB Ethernet adapter and does not gate the brain
build. The CM4's hardware H.264
encoder tops out at 1920 wide, which is why the SDK's WebRTC branch was
fakesinked; a dedicated H.264 tee branch at 1280x720 or 1920x1080 from the
2304 sensor mode, sent as RTP to the GX10 and decoded with NVDEC, is the
path. Two things to measure in Phase 1: encode-plus-decode latency for the
gaze loop (budget 100 to 150 ms round trip), and whether adding the branch
wedges the shared pipeline the way the hardware JPEG branch did.

The GX10's own Wi-Fi 7 joins the home LAN as a client for Roon, Home
Assistant, the briefing fetch and the console. When the robot is out of
range, those degrade; nothing in the turn path notices.

## 4. Repository layout

New repo (recommended) rather than a branch; the old one stays as the
reference for rules and contracts. It is not a behavioural oracle
(decision 18).

```
hexapod/
  brain/          turn engine, context, tools, scheduler, store, voice
                  gateway, integrations, nav bridge, console API
  mind/           the personality engines as a library
  perception/     ingest (head stream, body depth), faces, tracker, room
                  model, objects, depth, spatial (map frame), gaze, wakes
  console/        the SPA, fed by the brain's API and event stream
  body/           the thin Reachy CM4 app
  base/
    firmware/     Teensy 4.1 PlatformIO project
    ros2_ws/      base_bridge, launch files, nav2 and slam params
    sim/          MuJoCo model, Isaac Lab env, actuator ID scripts
  prompts/        AGENTS/SOUL/IDENTITY/USER/TOOLS/MEMORY + inner-voice prompt
  deploy/         systemd units, udev rules, netplan, model manifest
  docs/           personality-architecture.md (carried), contracts/, rules/
  tests/          golden, replay, rules, contract, sim
```

One `pyproject.toml` per package, `uv` for environments, and a
`deploy/models.lock` manifest listing every model file with its hash and
expected path so the image can be built offline and checked at boot.

## 5. Contracts that are frozen before any code

These are the seams. Write them first as documents plus a JSON schema or a
struct definition, and test against them from both sides.

### 5.1 Body protocol (brain to Reachy CM4)

Carry the current `/robot` WebSocket protocol as version 1, unchanged, so the
existing Pi app talks to the new brain on day one. Frames in:
`chat.send`, `chat.abort`, `chat.overheard`, `chat.bind`. Frames out:
`user_message_ack`, `user_message`, `assistant_delta`, `tool_call`,
`run_state`, `mood`, `mute`, `beeps`, `rest`, `speaker_relabel`,
`session_reset`, `wake`. The invariants stay: exactly one terminal
`run_state` per run, incremental deltas, abort is authoritative.

Extraction against RRRobot commit fae7481 on 2026-09-05
(`docs/contracts/body-protocol-v1.md` and its schema) corrected this
section in three ways that the new brain must honour or the existing Pi
misbehaves. First, only the four terminal states ever reach the wire
(`final`, `silent`, `aborted`, `error`); `PENDING` and `STREAMING` are
engine-internal, and the 120 s stall watchdog produces `aborted` with reason
`stall-timeout`, not `error`. Second, "one ack per send" is not what the
code does: a queued turn is acked only when promoted, a turn dropped by the
30 s age cap gets an `aborted` run_state for a run id the Pi never saw and no
ack, a coalesced send is never acked at all, and a gate-dropped turn gets an
ack with a null run id and no run_state. Third, the socket carries a shared
session: on connect the brain pushes `mood`, `mute`, `beeps` and `rest` as
absolute state before anything else, and the Pi receives every broadcast
frame for the session including runs it did not start, with delivery of
`run_state` guaranteed by evicting older frames and aborting on overflow.
Two web-only frames, `inner_voice` and `iv_proposal`, exist in the family
and never reach the robot socket. The contract document is the source of
truth for v1; this section is the summary.

Task 09 added a security rule. During the rollback test a stale `.env`
re-homed the robot to the old brain still running on the Mac, which
accepted the body socket with no credential on either side, and the robot
belonged to another brain for ninety seconds. The `.env` is the only thing
deciding which brain owns the robot. From task 10 the brain's `/robot`
requires a token and the robot carries the same token, set in one deploy;
v2 adds a brain identity in the converge push that the body verifies.

Version 2, for the thin body app, moves decisions to the brain. Body to
brain: `pose` (measured head pose, timestamp), `touch`, `imu_event` (bump,
tilt), `playback` (what has been heard so far, for echo and barge-in
accounting), `sensors` (DoA angle, battery). Brain to body: `gaze` (target
in image or head-frame coordinates at 10 to 15 Hz, from perception),
`look_at` (head-frame, already resolved by the brain from the map), `sfx`
(which filler bank to play and when), `emotion` (replacing tag parsing on
the Pi), `base_state` (moving or still, heading, for the gates in the motion
voices). The Pi stops parsing text and stops knowing about the base beyond
that one frame.

### 5.2 Voice protocol (body to brain gateway)

Carry the Cortex `/v1/realtime` protocol as is: binary PCM16 16 kHz up,
JSON control both ways, 24 kHz PCM down, `partial`/`final`/`turn_end`,
`tts`/`tts_cancel`/`commit`, `audio.start`/`audio.end`/`audio.cancelled`,
`barge_in`. The Pi already streams continuously and ends the turn on the
gateway's `final`; under the rewrite that is the only mode. The Pi does no
VAD, no endpointing, no hallucination filtering, no wake matching. It
forwards microphone audio, plays what it is sent, and reports playback
position. Diarization, if it lands, adds `speaker` and `speaker_epoch` to
`final` and `turn_end` exactly as the current protocol already defines.

Extraction against RRRobot commit fae7481 on 2026-09-05
(`docs/contracts/voice-protocol-v1.md` and its schema) corrected this
section. As deployed, the Pi opens one socket for STT and a separate socket
per TTS run, mutes its microphone only for a 1.5 s window at TTS start and
keeps it hot for the rest of playback behind the firmware AEC, never sends
`commit`, and reports no playback position; `turn_seq` is a
server-internal guard, not a wire field; `partial.text` is cumulative;
`final.text` may be empty; an `error` message exists with four codes and is
fatal to the Pi's STT socket. Barge-in works today and is fed by Cortex:
the gateway's partials during playback drive the Pi's own six-gate
barge-in, while the gateway's `barge_in` message is ignored by the Pi and
the gateway performs no echo check of its own. Consequence for the phases:
in Phase 2 the gateway carries v1 exactly as the Pi speaks it, two sockets,
and the barge-in decision stays on the Pi, fed by the gateway's partials. Barge-in and echo accounting in the gateway
become real only with body protocol v2 in Phase 5, which mandates one
duplex socket, continuous microphone audio during playback, and the
`playback` frame. A single-socket client must discriminate on the `error`
code so a TTS backend error does not drop the STT session.

### 5.3 Base protocol (brain to Teensy)

As in `DESIGN-SUMMARY.md` section 7.1: fixed binary packets with CRC at
100 Hz over USB CDC. Commands: velocity, body height and tilt, gait mode,
sit and stand, torque enable, joint-target mode. Telemetry: joint state,
IMU, foot contacts, leg odometry, faults. The ROS 2 `base_bridge` node is
the only consumer; the brain talks to ROS 2, never to the serial port.

### 5.4 Model gateway

The brain calls engines through one internal client with three methods:
`stream_turn`, `complete`, `complete_json`, each taking `tier` (`a` or `b`),
`priority` (0 interactive, 1 ambient, 2 nightly), an optional prefix id, and
a deadline. The client forwards `priority` to vLLM. That is the whole
provider abstraction; there is no router, no fallback chain, no breaker
matrix. One model per tier, on this box, or nothing.

### 5.5 Store

One SQLite file in WAL mode owned by the brain, with a small typed API
(`Store.get/set/append/query`) and per-table schemas. Tables: `turns`,
`runs`, `tool_calls`, `speaker_bindings`, `jobs`, `state` (key, json,
updated_at, writer), `ledger` (source, ts, json) replacing the JSONL files,
`embeddings` (via sqlite-vec) replacing qmd, `knobs` (name, type, value,
bounds) replacing `reachyd.env`, `vision_knobs.json`, `backend_prefs.json`
and `model_prefs.json`, and `entities` (map-frame poses for people, objects
and places). The markdown surfaces the model reads (`SELF.md`, `STORY.md`,
`ROOM.md`, `memory/*.md`) become rendered views written by the brain, never
sources of truth. Perception writes through the same API over a unix socket,
so there is exactly one writer process for the database.

### 5.6 Console API

One authenticated HTTP API plus one server-sent event stream, both served by
the brain: state views (every table, read-only), the run and job ledgers,
knobs with their declared bounds (the only write path for tuning), voice
settings and voice-clone management, perception frames, galleries and the
room snapshot (proxied from perception over the socket), integration
status, and robot control (start, stop, deploy, volume, mute). This replaces
the reachyd `/web/*` routes, the FRS reverse proxy, the perception debug
HTTP server, and the Cortex settings endpoints, which today are four
separate surfaces with three token names.

## 6. Subsystem by subsystem: keep, re-derive, drop

### 6.1 Brain core (from `brain/reachyd`)

Keep as rules, re-implement. Every constant below is extracted with its
source line, dated reason and port note in `docs/rules/brain-core.md`
(174 rules, 14 discrepancies with this section, resolved inline below):

- The run state machine: `PENDING, STREAMING, FINAL, SILENT, ABORTED, ERROR`,
  one terminal frame per run, generation guard at the single emit chokepoint,
  depth-1 queue with coalesce, age cap 30 s, stall watchdog 120 s. Extraction
  (`docs/rules/brain-core.md`, D6): today's watchdog is one fixed 120 s sleep
  from launch, never reset by provider activity, ending the run `ABORTED`
  with reason `stall-timeout`; it kills any tool-heavy turn over two minutes.
  The rewrite makes it an inactivity timer, 120 s since the last provider
  event, terminal `ABORTED`, so long turns that are still producing survive.
- Admission priorities: voice and web 100, inner-voice proposal 40, presence
  30, proactive and ritual 20, proposal delivery 15.
- Ambient consumers yield while the robot is speaking. Task 06 measured
  that on one GB10 the interactive decode plus the appraiser and gist hold
  the GPU at 96 % during a reply, and the TTS engine then cannot keep up
  with its own output; with the ambient streams paused it keeps up. The
  scheduler holds the appraiser, gist and enrichment from the first
  streamed token until the last audio chunk is out, then resumes them. The
  floor classifier is exempt, since it runs on Tier B at 2 % duty. Built
  and measured in task 14: the hold is one scheduler-level gate on every
  priority-1 Tier A call, and with the appraiser at its 10 s cadence first
  audio was 6.4 s with the hold against 9.8 s without. Two additions from
  the hour on the robot: a voice turn arriving while a priority-1 call is
  already in flight aborts that call rather than waiting behind it, since
  the straddle cost 3.0 s of first token against 0.57 s; and the history
  summary is written in the robot's own register with its last replies
  kept verbatim and the newest sealed block never folded, after a summary
  that described only the user's side collapsed the robot's replies to
  "I hear you" for a stretch of turns. A third, from the audit of Ryan's
  cut-outs on 2026-09-07: nothing the brain issues at the turn's own
  priority may straddle a reply's audio except the turn's own request. The
  per-turn seal's background warm had been doing exactly that on about
  half of all replies, a Tier A prefill sharing the GPU with the speech
  engine, invisible to the hold and the abort because it carried priority
  0; it now runs at the held priority and waits for the last audio chunk.
  Test traffic was ruled out as a cause by the same audit.
  **Final form (task 14 Part D.10, after D.9 measured what the job-shaped
  rule could not reach): the hold applies to every Tier A request at
  priority 1 or worse, whoever issues it — the appraiser and the intent
  extractor as scheduler jobs, the history summariser as a store view hook,
  the scene gist, enrichment and the nightly jobs when they exist — and it
  is enforced at the gateway, on `tier` and `priority`, as well as at
  `Scheduler.run_job`. The turn path is priority 0 and is never held; Tier B
  is never held, which is what makes the floor classifier's exemption
  structural rather than an entry left off a list. Held at the fire and at
  the call, never mid-call. `docs/rules/brain-core.md` section 10 has the
  table; the defect that forced it is D-D1 in
  `docs/results/14-mind-slice-1.md` D.9.6.**
  **Second half (task 14 Part F.6, 2026-09-07): a voice turn arriving while a
  priority-1 Tier A call is in flight ABORTS that call instead of waiting
  behind it, and the job retries after the reply.** Part F.3.7 measured the
  gap the "never mid-call" rule leaves: over one hour on the robot, 16 of 41
  turns met a priority-1 Tier A call already in flight and their first-token
  time was **3,017 ms at the median against 571 ms** for the 25 that met none.
  The abort is `ModelGateway.abort_ambient`, called from `RunEngine.submit`
  the moment a turn at admission priority 100 is admitted; it cancels the
  awaited future, which closes the connection — the stream close task 11
  already used, and, for `complete`/`complete_json`, the pending POST.
  Measured on Tier A (`bench/14/partF6/`, 2026-09-07 02:04–02:06Z): a
  300-token priority-1 request runs 48.8 s uncancelled and, cancelled at
  1.0 s, `vllm:num_requests_running` is back to baseline in 2.5–3.6 s, so
  vLLM aborts a cancelled non-streaming request and the appraiser and
  summariser stay on the non-streaming path. The aborted call raises
  `AmbientAborted` (`aborted_for_voice`), is never counted as a failure or a
  backoff, and retries: the appraiser at its own ten-second cadence once the
  hold releases on the last audio chunk, the summariser through its own
  armed retry. Only a person aborts anything — every mind-side trigger is
  priority 40 or lower — and Tier B and priority-0 calls are outside the
  registry by construction. `docs/rules/brain-core.md` section 10 has the
  table. **Measured on the robot** (ten turns, 2026-09-07 02:39–02:44Z, over
  the head link): TTFT p50 **1,424 ms with a priority-1 call in flight against
  1,539 ms without**, where F.3.7 measured 3,017 against 571 — the straddle
  penalty is gone. Nine calls aborted, every one retried, zero failures, zero
  Tier A errors. The cost measured with it: a ~20 s summary call whose retry
  waits 5 s is aborted by every next turn, so under continuous speech the
  history region never compacts (seven summaries in the fifteen minutes before
  the change, none in the eleven after). Recorded in
  `docs/results/14-mind-slice-1.md` F.6.2.3 as the next thing to decide.
  **Third addition (task 18, ruled 2026-09-07 on the engine-contention
  audit): the per-turn seal's background prefix warm runs at the held
  priority (1) and the hold DEFERS it — not skips it, not aborts it — until
  the last audio chunk is out; and the hold now covers priority ≥ 1 on Tier B
  as well as Tier A.** The audit of Ryan's spoken sessions
  (`docs/results/18-mind-slice-2.md`, "Engine contention during Ryan's spoken
  sessions") found no external engine traffic in the sessions he complained
  about and two of the brain's own calls straddling the audio instead: the
  `warm`, on **tier a at priority 0** — the turn's own priority, so neither
  the hold nor the abort could see it — straddling roughly half the replies at
  p50 3.5–4.7 s and up to 12.4 s, 76–77 a session; and `mind.intent`, on
  **tier b at priority 1**, exempt because the hold was Tier A only,
  straddling a third of them at p50 ~2.2 s. Both tiers decode on the one GB10,
  so the tier-shaped exemption was exempting the contention this rule exists
  for. What stays exempt is the turn's own path, which is what "the floor
  classifier is exempt" always meant: it is a gate call a person is waiting
  on, and it is now named as such (`HOLD_EXEMPT_TAG`, and the `kind` the floor
  gate already stamps) rather than by its tier. A deferred warm is re-issued
  once when the hold releases, one per session with the latest winning, and a
  voice turn arriving first drops it — the turn's own prefill warms the same
  prefix. `docs/rules/brain-core.md` section 10 has the table.
- The three gates in order: voice-presence gate (drop when the room is fresh,
  camera ok, and empty), rest name-gate (`wake` on name, `stir` otherwise),
  floor gate (name or solo bypass, else the Tier B classifier's verdict under
  a 1 s deadline; task 11 measured that call at about 0.8 s on the path to
  the first TTS request when the room is occupied, which is why the solo
  bypass matters, with the deterministic `floor_score` margin deciding only
  when the classifier is unavailable, late, unparseable, or the robot is
  mid-reply). Extraction D3: this is the code's precedence, the classifier is
  the arbiter and the margin the fallback, and it is carried as such; the
  earlier wording had it inverted.
- Structural silence: `STAY_SILENT` head-hold classify, 512-char fail-open.
- Persist, ack, stream, finalize ordering. The store is the log.
- Rest as a continuous scalar with hysteresis, not an enum. Floor engagement
  decay and busyness bar. Both with their constants.
- Context assembly: static bootstrap in fixed order, daily prelude once per
  session, live blocks (`Now`, `Room model`, `Self`), recall, then the user
  message. Stable prefix first, volatile tail last, for cache residency.
  Task 02 measured what the tail costs on this box: the interactive turn
  carries about 4,100 uncached tokens behind an 11,200-token cached prefix,
  and prefilling them is the whole of the 3.3 s TTFT, about 0.8 s per
  1,000 uncached tokens. The hybrid model caches in 1,600-token blocks, so
  the stable prefix must end on a block boundary and the volatile tail must
  be as short as the rules allow. The block is whatever the engine reports,
  not a constant: Tier A's is 1,568 tokens, and task 11 found the 1,600
  constant had left 320 prefix tokens uncached on every turn; the brain
  reads the block size from the engine's metrics at start. Uncached tokens per turn is a budgeted
  number, not an outcome. Task 03 priced it: about 1 ms of TTFT per
  uncached token on this box, from pairs that share no run. Aligning the
  stable prefix to the 1,600-token block and cutting the tail to 500 tokens
  took the turn from 4,125 uncached tokens to 2,214 and TTFT from 3.1 s to
  2.2 s; with no speculator the last block caches too, 898 uncached tokens
  and 1.0 s TTFT. The budget for the brain is therefore: stable prefix
  padded to a block boundary, volatile tail at or under 500 tokens, and the
  tail's contents (room, self, recall, clock, user text) sized to that.
  Recall is the vector memory (`embeddings` in the store, above), and
  Ryan's rule for it (2026-09-10) is that it runs **before decode and
  before TTS, as part of prompt generation**: the retrieval, and any
  embedding call it needs, sits inside the turn's prefill budget and
  never overlaps the reply's audio. Its cost is therefore first-token
  time, not underruns, and it is measured there when it is built.
  The first emission's minimum length (task 28, 2026-09-11): the
  opening clause must cover the next clause's decode plus one synthesis
  (575 ms on the voice engine beside an idle GPU, a constant over the
  measured range of 5 to 176 characters: 561 to 595 ms over 19 clauses,
  measured on gx10-2's completion log with the clause counts matching
  gx10-1's trace run for run; a one-character clause costs about 240
  ms, and 2 to 4 characters are unmeasured), or the player
  starts with no reserve and runs dry for exactly the decode wait; a
  6-character opening produced an 815 ms silence on Qwen with the
  drafter off. The cutter could not express the rule: its word floor
  guards clause marks only and a sentence mark cuts unconditionally
  (task 10's design), and its first-cut-chars knob is a maximum. Task 28
  adds a character floor on the sentence-mark path behind a default-off
  knob (`BRAIN_VOICE_TTS_FIRST_CUT_MIN_CHARS`, about 20 characters or
  960 ms of audio, which with the 560 ms synthesis floor gives the
  player its 1.5 s); a short whole reply still flushes at end of stream
  and the forced cut still fires when no mark arrives. First audio is
  set by the first clause's synthesis, a flat floor regardless of
  length, so the floor's cost is about one token of decode; the measured
  risk is a long opening sentence pushing the cut to the forced limit.
  The constant states the mechanism as a trade: a clause costs 575 ms
  to synthesise whatever its length, and the audio it buys scales with
  length (5 characters bought 960 ms, 63 about 4,850 ms), so the short
  opener is the worst trade the cutter can make, and "a short clause is
  quick, so an early cut is cheap" is false on this engine. Of the two
  terms the opening must cover, synthesis is the constant and the
  continuation's first-token wait is the variable (495 to 1,594 ms and
  lengthening with each sample); task 29 sizes the floor from that
  distribution and the constant.
  Task 29 (2026-09-11) built it: one knob, `BRAIN_FIRST_CLAUSE_MIN_S`,
  sets the floor at both cutters (the engine's `cut_at_first_clause`
  and the driven session's, which re-cuts the engine's head on the
  same path; set by halves, each is defeated by the other's absence);
  the floor counts spoken characters after `parse_tags`, since tags
  buy no audio and hid a 15-character opener behind 78 raw; and the
  conversion from seconds to characters is an affine fit of audio on
  spoken characters with clause 0 as its own population (intercept
  about 844 ms, later clauses 666, n=158), sized on the fit's lower
  bound. The coefficients are one day's fit on one model and one TTS
  engine, carried as config defaults naming results 29; they are
  re-fitted from `tts_trace` whenever Tier A or the voice engine
  changes, by the script results 29 records, because nothing
  re-measures them on its own. The check is anchored at the last
  consumer: the speaker's clause 0 in `tts_trace`, its margin against
  clause 1's first byte, and the emitter that produced it; four times
  in one day a criterion anchored a layer short passed a failing arm.
  Live on the robot since 2026-09-11 19:59Z with the tag hold-back (an
  unterminated tag is held back from every cut and re-joined): Ryan's
  own 26 minutes that evening ran 1.8 % dry gaps against 7.7 % before,
  first byte unchanged, and no first clause carried a bracket, read from
  the clause text the trace now stores (results 29).
  The second underrun class is not the cutter's and not the robot's
  (task 28, 2026-09-11 06:31Z): of 86 traced turns, every one of the
  multi-gap turns (several gaps, up to 20 s of dead air, openers of 44
  to 51 characters) overlapped another spoken run on the one voice
  engine, and every overlap was the measuring harness: a drive-mode
  harness turn started on the `reachy` session while another reply was
  still being spoken, and the Pi's per-reply driven socket then spoke
  the harness reply too, so two runs streamed into one TTS engine.
  Three pairs, identical signature, all inside the harness windows; no
  member was a Pi utterance, no pair was ambient against ambient. With
  the overlapped turns excluded, zero multi-gap turns remain of 74, and
  class 1's split sharpens to 48 % against 3 % (non-overlapped, more
  than one clause): the two classes are exhaustive on the day's data.
  Two rules follow. The harness paces on the session's spoken terminal,
  not on its own turn's ledger rows: `mic_feed.py` waits for its drive
  and driven rows and cannot see a run it did not start, so the next
  utterance is sent only when no run on the session has an unwritten
  `speech_outcome`, or the harness drives a session the Pi does not
  speak. And the brain still owes one voice at a time per output (a
  spoken run is not started while another is speaking on that output;
  an ambient speak waits or yields; a user turn barges in and cancels
  rather than overlaps), which today's data never needed but two
  ambient turns could: its own brief, after the harness fix, and a
  behaviour decision of Ryan's about who is cut off.
  On the pair (task 26), the engine's `max_model_len` is set from this
  budget, not from the model's context limit: a 32k window holds the
  full turn about six times over in a 6.3 GiB KV pool at 0.75 of memory,
  where the model's own 1M ceiling at 0.85 held 17.9 GiB of pool the
  robot never touched (task 25's c=6 used 1 % of it) and left no room
  for the speech engines beside the head.
  Task 08 measured the budget in practice: 355 uncached tokens per turn
  and 0.57 s to first token with a `Now` block and user text as the tail,
  and about 145 tokens of tail headroom left. The daily prelude, about 700
  tokens, therefore does not live in the tail. It is stable for the whole
  session, so it sits in the stable prefix immediately after the bootstrap
  files, and the prefix is re-padded to the 1,600-token boundary at each
  04:00 boundary when the prelude changes; the cache re-warms once a day.
- The 04:00 reset as a boundary, not a delete. Extraction D9: today's job
  has `misfire: skip`, so a brain that is down at 04:00 never resets that
  day. The rewrite runs the missed boundary at boot catch-up.
- The scheduler rules: misfire policy per job, after-guards, boot catch-up
  that skips jobs killed mid-run, one instance per job, wall-clock caps.

Re-derive differently:

- Tool loop is always engine-driven (OpenAI-style function calling). Eight
  iterations max. Tool errors are results, never exceptions. Task 12 added
  four rules from the live tools. The rendered tool specs are part of the
  stable prefix: the chat template puts them at the head of the system
  message, so the registry is built before the prefix is aligned, and no
  `tools` field is sent when the registry is empty, since the engine's
  tool parser will otherwise invent a call. Slow tools are announced:
  anything expected to take over a second (camera, deep_think, web) gets
  the spoken placeholder before it runs, so the tool's time is never
  silence. The camera runs on Tier B, the vision tier the plan gives the
  scene gist, and only on request or a stale room block; Tier A vision is
  reserved for an explicit detail request, since a Tier A look cost 7 to
  14 s and the model called it unprompted on four of ten turns. deep_think
  has its own wall cap (180 s) and thinking budget (1,200 tokens) as knobs,
  uses the engine's native thinking budget, and on the cap asks once
  without thinking for an answer from what it has; the inactivity watchdog
  counts reasoning deltas and ticks while a tool runs.
- The first spoken sentence is short. Task 05 measured end of prompt to
  first audio at 2.7 to 3.3 s, of which the engine was 0.4 to 1.1 s and the
  rest was Tier A producing the first complete sentence at 7 to 10 tok/s.
  The reply template opens with a short clause the gateway can hand to TTS
  at once, and the gateway cuts on the first clause boundary, not the first
  sentence. Task 09 measured the cost of not having this on the live robot:
  the Pi's sentence-only cutter waited 1.4 s for a first clause at 7 to 11
  tok/s. Until the thin body app exists, the cut moves to the existing Pi
  app by a small deployable patch (task 10).
- The prefix is warmed at brain start. Task 09's first spoken turn after a
  restart paid 6.6 s for a cold 14.4k prefix; every later turn paid 0.25 s.
  The brain issues one synthetic turn on the aligned prefix before it
  reports healthy.
- The reply's own decode yields to its speech. Task 09 measured the live
  chain with no ambient load at all: the TTS engine ran at 1.4 to 2.4 times
  real time while Tier A decoded the same reply and at 0.6 to 0.9 once
  decode stopped, and the speaker ran dry on the long replies. Decode at
  7 to 11 tok/s outruns speech at about 3 tok/s, so the brain does not need
  the whole reply early. Task 10 measured decode in sentence-sized bursts
  paced to playback against continuous decode, three arms on the same ten
  inputs (`docs/results/10-turn-latency-and-hardening.md`, addendum). Not adopted: pacing did not
  remove the underruns (33 against 7 for continuous, the waits land as
  gaps) and each burst re-prefills modulo the 1,568-token cache block, two
  to three times the prompt tokens per turn. One variant is worth keeping
  on record: ending the first burst at the first clause and holding decode
  until the first audio chunk is out cut first audio from 5.65 s to 3.66 s
  and finished every turn, at the same underrun rate and twice the tokens.
  It exposed the next item: even with decode held, the TTS engine's first
  chunk for a driven clause took 2.1 s against 0.56 s measured standalone,
  so the remaining lever is inside the TTS request path, not in decode
  scheduling. Continuous decode stays the rule; the knob is off. Task 11
  Part A then found that lever is not ours either: the container writes
  nothing until eight codec frames exist, and under Tier A's decode it
  makes them at a fifth of real time; the brain's whole path adds one
  millisecond. What remains is holding decode from the instant the first
  clause is cut so the engine's eight frames are made on a free GPU; task
  11's first attempt sized the first request at 40 tokens and the hold
  never engaged. The addendum sized it at the clause, aborting the stream
  on the cut and continuing after first audio: first audio 3.8 s against
  5.8 s continuous, first clause to first audio 0.9 s against 3.7 s, with
  underruns up from 0.17 to 0.26 per hundred chunks and total turn time up.
  Adopted on 2026-09-06 as the rule, by decision 16's priority on time to
  first audio; the underrun rise is the continuation's re-prefill landing
  mid-stream and is the next lever (task 12).
- The inner-voice proposer is the Tier A model with a read-only tool family,
  declared in the registry. No process, no prover.
- `deep_think` becomes a Tier A call with thinking enabled and a larger
  budget, behind the same spoken placeholder.
- History compaction is append-only with periodic reseed so the cached prefix
  extends past the system prompt. Extraction D1: "reseed at 12 turns or 6k
  chars, as today" has no referent; those numbers shape a per-turn history
  window on one provider path, and the only real reseed is the resident's
  respawn priming (14 turns, 4,000 chars). The cadence is designed here, not
  carried: reseed when the appended history crosses one 1,600-token
  attention block (task 01's cache granularity), so the cached prefix grows
  in whole blocks and the volatile tail stays under its 500-token budget.
  Built and measured in task 13: history sits above the prelude boundary
  in the stable region, reseals one block higher at 96 tokens of headroom,
  kept at most eight blocks (four for task 14 Part E's `spend_down` arms,
  back to eight under E.2's `per_turn` layout) dropping the
  oldest whole one, and is scoped
  to the session and the day boundary; cached tokens stepped up by exactly
  one block under live speech and follow-ups were answered from it. Its
  price is the unsealed part, re-read every turn: Tier A's first token
  went from 0.24 s without history to 1.2 to 1.4 s with it on live turns.
  That is the cost of short-term memory at this engine's block size and is
  accepted; it is why the first-clause hold matters. The task 13 addendum
  then measured a second cost: fully cached tokens are not free on the
  first token. With the history region the cached prefix went from 15,680
  to 28,224 tokens and the model's own first-token time from 0.37 s to
  0.77 s as it will run and 1.57 s like for like, on the same engine. So
  the history ceiling is a latency knob, not just a memory one: the
  default drops from eight blocks to four. Task 14 Part E measured that
  on 2026-09-06 with the region full at its ceiling on ten harness turns
  an arm -- post-gate first-token p50 213 ms with no history, then
  1,127 / 1,619 / 2,202 / 2,331 ms at two / four / six / eight blocks, of
  which only 15-50 ms a block is the cached prefix itself and the rest is
  the one block the append-only region re-reads on every turn at any
  ceiling -- so four was the largest ceiling within 0.5 s of the cheapest
  region that still remembers anything. Part E.2 then removed the thing
  that cost the second rather than tuning the knob that did not. Under the
  `per_turn` layout the region is re-sealed after every terminal turn with
  the padding interleaved -- each turn's lines followed by the filler that
  closes their own block -- so the seal only ever appends, a request built
  between two seals is byte-for-byte what the last seal produced, and the
  block that seal added is warmed in the background behind it. Twelve turns
  twice on the same ten inputs: uncached tokens **201-227** at every block
  count against the no-history baseline's 222, and request-1 TTFT 216 ms
  with no region, 831 ms at four blocks and **972 ms at eight**, against
  spend_down's 1,127 ms at *two*. A held block costs 45 ms, as Part E's
  paired contrasts said. The trade is that the ceiling now counts turns and
  the verbatim memory is shorter, and it is paid twice: one background warm
  of about one block after every turn, and, at the ceiling, ONE summary
  block written by Tier A at priority 1 in the background (16 turns in,
  ~1,000 prompt / ~260 completion tokens, 26-29 s, ~1.2 kB out) replacing
  the sealed blocks, with no drop-oldest anywhere -- Part E.6 measured the
  turn after a drop paying 8.2 s, where the turn that straddles a summary
  pays 1.5 s. `per_turn` and a ceiling of **eight** are the defaults since
  2026-09-06 (`docs/results/14-mind-slice-1.md` Part E and E.2).
  **That summary call is the one thing E.2 shipped that did not survive
  contact with the robot** (Part D.9, defect D-D1: 34 calls on `reachy`, 34
  `DeadlineExceeded` at 30 s, because a 462-turn region sends 16,590 prompt
  tokens and 384 output tokens is 37 s of decode at the ~10 tok/s every
  completed summary has measured). Part D.10 sizes the deadline from the call
  (a floor plus an allowance per input and per output token), caps the output
  at 256 tokens with thinking off, folds in **the oldest half** of the region
  so the prompt is bounded and the newest half stays verbatim, allows one call
  in flight per process, backs a failure off 60 s to 10 min instead of
  retrying every turn, persists the summary so a restart adopts it rather than
  re-paying for it, and makes the call yield to speech like every other
  ambient Tier A call.
  **And the summary carries the robot's register (task 14 Part F.6,
  2026-09-07).** Part F.0 diagnosed the "I hear you." collapse on the robot:
  the first persisted summary landed at 00:12:56Z and the next nine replies
  were "I hear you.", 2-5 completion tokens each. Its ten lines were every one
  of them about what Ryan said — the prompt asked for facts, and on that
  corpus the facts were all his — and it had replaced several hundred verbatim
  exchanges, the only examples in the prompt of how this robot answers; the
  fold then shortened the verbatim tail until every exchange left was
  `fragment` -> `"I hear you."`. So the summary prompt now asks for a
  **first-person recap of both sides** in the robot's own voice, the block
  carries a **register line** rendered by the brain, it keeps the robot's
  **last two quotable replies verbatim inside it** (the silence marker and
  fragments of superseded replies are passed over — the first live fold kept
  both), and the fold takes the oldest half
  of the *blocks* with the **newest sealed block never folded**, so the model
  always sees recent examples of its own voice. The placeholder persona made
  it worse and Ryan's `SOUL.md` is the durable anchor: with `prompts/SOUL.md`
  a filler placeholder (`prompts/PROVENANCE.md`), the transcript was carrying
  the whole of the robot's register and the summary took the whole of it away.
- Recall is one in-process call against sqlite-vec plus FTS5 with a 0.4 s
  voice deadline; no node, no qmd daemon, no CLI fallback.
- Emotion and look tags are parsed once, in the brain, from the assistant
  stream, and sent to the body as typed frames. Today the Pi parses them.
  Task 06 measured two consequences for the voice path. The tag vocabulary
  Tier A emits (`[EMOTION:curious]` and its eleven siblings) must be the one
  the TTS instruction table maps, or the tag survives the strip and carries
  no direction; the brain owns that single table. And a reply that is only a
  tag (1 turn in 30 under the robot-shaped load) leaves nothing to speak; the
  turn engine treats it as a silent turn with a typed frame to the body, not
  as an empty synthesis request.
- Integrations are one module each (`roon`, `home_assistant`, `briefing`)
  behind a common shape: a reachability probe with backoff, a tool family
  that is registered only while reachable, and a status row the console and
  the self block can read. The model sees "music control unavailable" as a
  fact, not an error.
- One config: a typed settings object from one env file plus the `knobs`
  table with declared types and bounds.

Drop: every Claude CLI path (`resident.py`, `claude_cli.py`,
`dual_resident.py`, `ro_assert.py`, `r6.py`, `mcp_server.py`), LM Studio,
OpenRouter, the breaker and per-backend health matrix, the `HEARTBEAT_OK`
alias, the ssh robot-control routes (replaced by the console API's robot
control over the body socket), macOS alerts, the dead `memory/`,
`perception/` and `web/server.py` stubs.

### 6.2 Voice gateway (from `cortex/app`)

This is where the state-of-the-art goal lives, so it gets the most careful
treatment. The gateway is the single endpointer of record, on the GX10.

Keep as rules: the six turn-end paths (VAD speech end, EOU hint with
0.35 s grace cancelled by word growth, 2.0 s max silence, 12 s max speech,
2.0 s partial stall, client commit), the 3 s commit watchdog, monotonic
`turn_seq`, barge-in on Silero onset during TTS with the echo check against
the playback position, the STT substitution table, the hallucination filter
cascade (moved here from the Pi: four tiers, ten constants, today untested),
24 kHz down-path with polyphase resample, the speaker prefill cushion, the
thinking-sound cadence, the diarizer's 2 s frame and speaker-epoch scheme,
`MALLOC_ARENA_MAX=2` for any torch CPU sidecar.

Every constant above is extracted with its source line, dated reason and
port note in `docs/rules/voice-gateway.md` (131 rules, 14 discrepancies
with this list). Four of those discrepancies change what "keep as rules"
means here. The hallucination filter cascade is inert today, not untested:
its RMS gates are compiled out because they dropped real speech on the
quieter Cortex microphone path, and its logprob and density gates are
vacuously false because Cortex sends no per-word data; all ten constants
were tuned on a different STT engine in May and June 2026, so they are
re-derived against the task 04 engine, not carried. The barge-in rule as
written describes no unit of code: the gateway fires on Silero onset with
no echo check and the Pi ignores it; what runs today is the Pi's own
six-gate transcript-driven barge-in (trust words 3, VAD speech run 0.4 s,
text-substring echo check within a 5 s window, 2.5 s cooldown, wake-name
gate in company), and those six gates are what the gateway reuses as votes
when Phase 5 gives it the microphone during playback. The "2.0 s max
silence" is two mechanisms on one constant, and the path the plan calls
"VAD speech end" depends on `VAD_MIN_SILENCE_S`, code default 0.60 and
live 0.35, with a 0.45 s minimum-turn guard; both belong in the list, and
task 04's finding that timer endpointers fire inside utterances bears on
them. The thinking-sound delay of 1.0 s was sized for a 0.7 s median reply
and this box measures 1.0 s TTFT, so it is re-sized from the measured
distribution. The 24 kHz down-path has no recorded reason and is two
resample stages today; the rewrite picks the TTS engine's native rate and
resamples once, on the Pi.

Speech is driven from the GX10 as of task 10: the gateway cuts the run
engine's deltas at the first clause and at sentences, synthesises, and
pushes audio; the existing Pi app plays only, behind a flag, on a 57-line
patch (voice protocol v1.1, `tts {driven: true}`). The Pi's own cutter is
no longer in the loop, and its 10 s driven grace held through gaps that v1's
3 s backstop would have cut.

Measured on the robot, 2026-09-06, task 09 (`docs/results/09-voice-gateway-and-robot-deploy.md`):
end of speech to first audio out of the speaker, 5.0 s p50 on warm turns.
The stages the gateway owns are fine: 0.40 s from end of speech to the
final transcript, of which 0.35 s is the VAD gap; 0.01 s round trip to the
brain; 0.25 s to Tier A's first token. The overrun is 1.4 s of the Pi waiting
for a whole first sentence, and up to 3.7 s of TTS first-audio latency while
Tier A decodes beside it. Skipping on the three longest replies was the TTS
engine below real time for the same reason; the wired link and the Pi's
playback were clean. Two more findings: NeMo-Speech.cpp has a server mode,
which task 04 missed, and the STT unit cold-starts in 2 s; and the gateway
must record its own per-turn marks, since every audio timing in task 09 had
to come from the robot's journal.

Re-derive: the gateway is a module inside the brain process, because it
shares no CUDA state and the LAN hop it existed to bridge is gone. It talks
to STT and TTS over unix sockets, forwards `priority` on every LLM call, and
owns barge-in and echo logic outright, using the body's `playback` frames
instead of Pi-side estimates. Moving the decision to the gateway is a
Phase 5 capability: the current Pi keeps its microphone hot during
playback, so the gateway already hears the interruption and produces the
partials the Pi decides on, but it reports no playback position and
ignores the gateway's `barge_in` message, so until body protocol v2 lands
the decision and the echo check stay on the Pi (5.2, extraction note). Filler sounds stay pre-rendered on the Pi but
are triggered by `sfx` frames from the gateway, so the cadence rules live in
one place. Voice-clone management moves to the console API.

**Engine bake-off, Phase 1.** Nothing below is assumed; each candidate is
measured on the GX10 for time to first token or first audio, streaming
throughput, memory, and wall power, then the best that fits alongside Tier A
is chosen. The current engines are the baseline to beat.

| Role | Baseline (today) | Candidates to measure | Notes |
|---|---|---|---|
| STT | parakeet.cpp, nemotron streaming 0.6B cache-aware, TDT 0.6B rescore | the same on an arm64 ggml-cuda build; NVIDIA's newer streaming and Canary-class models via NeMo or ONNX; Whisper-class large-turbo via CTranslate2 CUDA for the offline rescore | Streaming with a learned end-of-utterance hint matters more than raw WER; keep the cache-aware streaming family unless something beats it on both. **Task 04 (`docs/results/04-stt-bakeoff.md`): every candidate built without sudo. NVIDIA's NeMo-Speech.cpp, a prebuilt arm64 CUDA 13 binary, beats the baseline on both criteria (final 13 ms after end of speech, 3.3 % WER on short clean speech, 22 % on far-field assistant requests against the baseline's 32 %) and is the recommended runtime; the baseline runtime cannot read NVIDIA's GGUF of the English streaming checkpoint, so its row was a model gap. Runtime and model are separate decisions and the model is not chosen. The only learned end-of-utterance signal on the box is the 120M model through parakeet.cpp: fires after end of speech, never before, no timestamp, no GGUF for the recommended runtime yet. Timer endpointers fired inside utterances and one doubled WER; they are not a turn-end vote. A streaming STT session costs the interactive turn 0.03 to 0.07 s of TTFT.** |
| TTS (decided, decision 17: Qwen3-TTS on faster-qwen3-tts) | Fish s2-pro on vLLM-Omni, Sohee clone, inline tags | the same on an arm64 vLLM-Omni build; the best open streaming TTS with voice cloning at the time of the test (candidates change monthly; pick by first-audio latency under 250 ms and clone fidelity) | Kokoro is the floor, not a goal: it is what runs if nothing better builds on arm64 in week one. **Task 05 (`docs/results/05-tts-bakeoff.md`): five engines built without sudo. Ryan ranked the listening set Fish first, Qwen3-TTS second, Kokoro third, CosyVoice 3 fourth. Fish on vLLM-Omni's default recipe is compute-bound at about half real time on GB10 (95 % GPU, bf16 transformer, float32 codec, eager second stage) and cannot keep up with its own output; the vendor's fp16-codec recipe is untested and its SGLang path rejects sm_121 by allowlist. Qwen3-TTS meets 250 ms first audio but drifts voice between renders on vLLM-Omni; the same weights on faster-qwen3-tts render byte-identically per seed. Synthesis costs Tier A's TTFT nothing and its decode 30 to 40 %. Only one vLLM-Omni TTS engine fits beside the two tiers. End of prompt to first audio is 2.7 to 3.3 s and the language model's first sentence is most of it.** |
| LLM Tier A | Qwen3.6-27B INT8 with MTP | Qwen3.8-27B NVFP4 with MTP (task 01: loads on vLLM 0.28.0 on GB10, every flag passes; 13.6 tok/s decode and 3.2 s warm TTFT on the 16k robot prompt, see `docs/results/01-gx10-baseline-and-tier-a.md`); DeepSeek V4 Flash 3-bit single box or FP8 across the docked pair | Chosen by TTFT under real prefix load, not by benchmark score. See `DESIGN-SUMMARY.md` 6.3 and 8. |
| LLM Tier B | none (Tier A does everything) | a small VLM; the slot is a placeholder until Ryan calls a bake-off (task 02 used Qwen3.5-4B BF16 to measure the mechanism, not as a choice) | Must handle the appraiser, gist, floor classifier and enrichment at priority 1 without moving Tier A TTFT. Task 02: it clears the floor deadline; it moves Tier A TTFT by +1.6 s while busy, so its duty cycle is the constraint. |
| VAD | Silero v5 ONNX CPU | the same; a learned turn detector (Smart Turn v3 was never deployed) as the EOU vote | VAD is a vote, not the decision. |
| Diarization (nice to have) | Sortformer 4-speaker streaming, CPU, off | the same on GPU via NeMo arm64; lighter streaming diarizers if NeMo will not build | Ship it if it costs under 1 GB and adds under 50 ms to `final`; the protocol already has the fields. |

Every one of the Blackwell workarounds in the current launch scripts
(`VLLM_USE_DEEP_GEMM=0`, the MTP config patch, ONNX Runtime on CPU, the KV
pin, the sequential engine start) is re-tested on the GX10, not inherited.
Task 01 retested three: `VLLM_USE_DEEP_GEMM=0` is not needed, the MTP
config patch is not needed with the `unsloth` NVFP4 checkpoint, and
`--kv-cache-dtype fp8` is a no-op because that checkpoint's KV scheme is
already FP8. Two new GB10 requirements replaced them: `--gpu-memory-utilization`
must be set below about 0.90 because unified memory is host memory, and the
venv's `bin` must be on `PATH` for the FlashInfer NVFP4 JIT to find `ninja`.

### 6.3 Perception (from `service`, plus the body's sensors)

Keep as rules: persistence ramp +0.25 per sighting with linear decay
(objects 300 s, people 60 s), admit at 0.35, forget below 0.10 and only after
absence across two viewpoints; strict identity entry (age 2 s, share 0.70,
mean 0.40) and hysteresis hold (0.50, 0.30); unknown-stable at 3 s and 0.70;
the motion-validated guard applied to unknowns only; attention as median
yaw ratio 0.35 with 0.12 hysteresis; four-phase association with its
weights; identity merge 300 s and embedding merge 0.5 cosine within 120 s;
the embedding-keyed anonymous ledger with one wake per person at 20 s dwell;
identity linger 600 s; the wake vocabulary (`arrival:<name>`,
`unknown:<pid>:dwell`) and the four event types that reach the model; the
characterization cache; rendering as a pure function of a snapshot with the
VLM gist folded in only at publish time.

Re-derive, in two halves that share one room model:

**Head perception** (from the Reachy's camera stream):

- Faces, identity, attention, the anonymous ledger, and gaze targets. The
  stream is decoded once with NVDEC; the detector runs at full rate; `gaze`
  frames go back to the body at 10 to 15 Hz. The body's spring-mass voices
  smooth and lead the target, so they tolerate the update rate and the
  link jitter. If measured round trip is worse than the Pi's local loop, the
  Coral tracker on the Pi is the fallback behind a flag.
- Scene gist and enrichment on Tier B, as today, but from the decoded frame
  in memory rather than a JPEG fetched over HTTP.
- The SEV detector, the old app's motion-triggered temporal events, as a
  port (2026-09-18 03:09Z, `docs/rules/sev-detector.md`): a passive frame buffer,
  an ego-compensated motion trigger, a short clip muxed as one video to
  the VLM so the model takes its temporal path, one record per event
  with what is going on, what changed, a composed salience and a
  novelty score, keyframes, confirmation and a refractory period; the
  events feed the activity-novelty job (mind-faculties section 23) and
  the room model's happening block. Ryan's examples for its acceptance
  shape: "a man sat down at a desk", "a man drinks from a cup", "a man
  is lifting weights", with the novelty assessment. Absorbed into
  perception in section 3 and never given a slice; it is the first
  perception slice after Phase 5 (task 42), with the single-box budget
  of results 28 and the clip cadence re-decided (the old knob file
  read 16 frames at 4 fps; Ryan remembers 2 Hz, and adds on the 18th
  that Qwen3.8-Flash-Next samples video at 2 fps whatever the input
  rate, so frames above that are muxed and never seen; task 42 reads
  the model's video processor config for its sampling rate before
  choosing the clip's, since a clip at the model's rate costs nothing
  it does not use).

**Body perception** (from the depth camera on the base, wired to the GX10):

- The depth camera is the OAK 4 D Pro W (ordered 2026-09-07, decision 20):
  a global-shutter stereo pair, an IMU, and depth computed on the camera's
  own RVC4 so the GX10's GPU stays out of it; DepthAI v3 and the RVC4
  branch of `depthai-ros`, which task 16 built on this box under ROS 2
  Jazzy arm64. Point cloud to nav2's costmap for obstacle avoidance; floor-level
  object detection (YOLO-World) with metric depth, so "the shoe by the door"
  gets a map pose, not a bearing; people as map-frame entities with a
  position even when the head is looking elsewhere, which is what makes
  `follow(person)` and "walk over to Ryan" possible.
- Head and body observations of the same person are joined by position
  agreement plus, when the head has one, identity. The room model holds one
  entity with two evidence streams.

**Spatial model in the map frame.** Entities carry a pose in the ROS 2 `map`
frame via TF from the base pose plus head kinematics. Bearings are computed
on demand from the current pose. "Absent across two head positions" becomes
"absent across two viewpoints" with a translation term. Look-at resolves
through TF into a head-frame target for the body. This replaces
`spatial.py`, `bump_head_position`, the explore buckets and
`command_yaw_deg`. Places (kitchen, desk, door) are named map poses in the
`entities` table and are the arguments of `go_to`.

One module each: `ingest_head`, `ingest_body`, `faces`, `tracker`,
`persons`, `room`, `objects`, `depth`, `pose` (off by default), `gaze`,
`spatial`, `render`, `wakes`. The 465-line tick becomes a 40-line loop over
those. Every model re-exported to ONNX and benchmarked on TensorRT and the
CUDA EP from zero. Writes go through the brain's store API.

Drop: YuNet, the 1920 SCRFD variant, the CoreML depth path, the semantic
keyword stoplists in the pose worker, the debug HTTP server (its surface
moves to the console API), FRS as a separate HTTP service (enrollment
becomes a brain tool calling perception over the socket),
`config.py.pre-rewrite`, both plists and the stale systemd unit.

### 6.4 Mind (from `workspace-engines`)

Keep as rules, verbatim constants: the mood model (core affect with
circadian baseline and three-clock offsets, eleven emotion episodes with
per-source half-lives, boredom then frustration ramps that activate rather
than deflate, saturating adds, the `stance` vector as a deviation from the
boredom-free baseline, the like/dislike association ledger, the music track
change nudge); soma's five vitals with hysteresis, anesthesia reset,
refractory and intent ledger; drives as pure functions of the ledgers; taste
as one store with confidence-gated resolve; the route pressure formula with
its weights, dampers and hard gates; the appraiser's JSON output contract
and its six-step prompt; the brief section order and the reorder fence; the
becoming digest schema and run order with the resume-only-missing guard;
the rituals lifecycle with deterministic privileged firing; episodic L1 to
L3; people tiers; intentions; predict with Brier scoring against the rhythm
null; the reflective faculties (loom, reverie, replay, preoccupation,
belief) on their refractories; the briefing digest schedule.

Re-derive:

- A library, not scripts. Each engine is a module with `tick(store, now)`
  and, where it has one, `nightly(store, digest)`. No argv parsing, no
  `/usr/bin/python3` fan-out, no symlinked workspace, no CLIs on the model's
  PATH. Model-facing writes (`remember_fact`, `mark_moment`, `note_curiosity`)
  are brain tools calling the same functions.
- One `Store` base for state and ledgers, one `atomic`, one `clamp`, one
  `quiet_hours`, one `slug`. Today there are five to thirteen copies of each.
- The inner-voice daemon becomes a scheduler job at 10 s with a brief-key
  dedupe, plus one job per reflective faculty. The 3,000-line orchestrator
  splits into brief, appraise, route, effects, deliver.
- The self block is composed once, in the brain, from the store. The
  contract-mirrored duplicate disappears.
- Nightly jobs run in a process pool with timeouts for crash isolation, not
  as shell subprocesses that call back over HTTP.
- Model calls carry `tier` and `priority`: appraiser, gist, floor, taste
  verdicts, predict on Tier B at priority 1; becoming and the weekly jobs on
  Tier A at priority 2 in the 01:45 to 04:45 window.
- Music scrobbling and the briefing fetch are scheduler jobs that consult
  the integration's reachability first and record "skipped, unreachable"
  in the ledger instead of failing. The briefing summarize job runs on Tier
  A at priority 2 when there is a fresh cache and writes "no news today"
  otherwise.

Drop: the MLX and LM Studio backends, `mood_sim`, `maintenance_scrub`,
`vl_ab_eval`, `funnel`, all `.bak-*` files, the `attention` faculty
references, `INNER_VOICE_README.md`.

Extraction against RRRobot fae7481 on 2026-09-06 (`docs/rules/mind-affect.md`,
`mind-inner-voice.md`, `mind-faculties.md`: 689 rules, 35 discrepancies with
this section) corrects the list above in these ways, and the rules documents
are the source of truth where they differ from it.

- The like/dislike association ledger is legacy since June: the tick still
  writes it, nothing forms taste from it, and the migrator refuses it. Taste
  ports with its four live sources; the ledger is dropped; the
  dislike-capture episode write stays.
- Soma's transition machine carries verbatim, but all five vital readers
  are Mac-bound (a macOS sysctl, a probe of the old gateway on another
  host, a disk floor sized to the Mac, the Mac daemon's room files). Every
  reader is re-derived for the GX10 and the "mind" vital becomes a
  self-probe of the brain's own engines.
- The rhythm null that predict's Brier gate scores against is partly a
  constant in the default branch; the port defines the null explicitly.
- Every core mood tunable arrived in one June snapshot with no rationale
  in the repository, and the spec it cites is absent. They carry verbatim
  without reasons; the rules table is where one changes.
- The 10 s inner-voice job covers only the appraiser while someone is
  present. The daemon loop runs ten other things every tick regardless
  (utterance mining, intent extraction, the rhythm comparator, rest beats,
  curiosity decay, the need lane, five reflective schedulers, two drains,
  the idle proposal push); `mind-inner-voice.md` section 1.2 assigns each
  an owner in the split, and the brief-key dedupe is a normalisation list,
  not a hash of the brief.
- The proposer runs on its own session so it never meets a voice turn,
  persists and reseeds its reasoning so thoughts chain across wakes, gets
  an engine-injected grammar frame and a grounding block of what the
  actuator just said. Delivery reconciles with a live turn by consuming a
  proposal only on a committed terminal; reflective proposals survive two
  silent declines and moment proposals die at 45 s. The read-only tool
  family is a flag on the registry, not a separate registry.
- Several documented behaviours never ran: the feel effect's deltas, the
  notes file, one wake kind, one hard gate. There is no robot-speaking
  check anywhere, so the 6.1 yield rule is new, not carried.
- The nightly window is a dependency chain, not a pool: becoming runs only
  if two jobs succeeded within 26 h, its target day is computed at run
  time so a late catch-up summarises the wrong day, and its eleven
  children share one tree kill. The rewrite passes the target date from
  the scheduler into `nightly(store, digest)` and every faculty uses it
  (today people.py decays a visitor's familiarity on the day they
  visited), defines what a failed dependency means, and gives each
  faculty its own timeout in the pool.
- Tier and priority are new design: the nightly scripts hard-code a
  hosted model and no priority exists. The five reflective faculties are
  default-off knobs whose live state lives outside the repository; belief
  graduation is measured inert. The "skipped, unreachable" ledger and the
  "no news today" output are new behaviour.
- Two bugs the plan did not list: the daily digest filters music rows on a
  field the scrobbler never writes, so its music row is always empty; and
  rituals count an unspoken proposal as an honoured day. Both are fixed in
  the port, not carried.

The first real night on the robot (2026-09-07, `docs/results/18-mind-slice-2.md`
Part F) corrects two more, both recorded as differences from the rules rather
than as bugs in them:

- **becoming's 90 s call deadline does not fit this box.** `mind-faculties.md`
  s4 carries `call_model_json(..., timeout=90)` verbatim, and the night of
  2026-09-06 measured what it means here: ~34 s of prefill for the corpus s4.2
  defines, then ~10 tokens/s of decode, so the 90 s bought roughly 560 of the
  digest's 1,600 tokens and the night has no digest. The corpus and the prompt
  are unchanged; the **deadline is sized from the input** the way task 14
  Part D.10 sized the history summariser's (floor + per input token + per
  output token, every term a knob), and the call moves to the **streaming**
  path so the yield rule's past-prefill exemption can apply to it -- on a
  non-streaming call there is no moment at which a prefill can be said to have
  ended. Finding F3 and the ruling of 2026-09-07.
- **A nightly faculty that returns `ok: false` is a gap, not a success.** The
  pool stamped "did this faculty run", so a faculty that ran and failed at its
  job satisfied the resume guard and put nothing in `digest.gaps` for its
  dependants. It now stamps `error`, appears in every dependant's gaps, and is
  retried on the next window for the same target date. Finding F2, and a
  correction to Part A.4's stamping shape.
- **A knob-off reflective job arms at its refractory, not at the floor.**
  The re-arm computed its next fire from a stamp a refused pass never
  advances, floored it at 1 s, and two default-off faculties fired every
  second for ever: 77 % of the brain's log on the night. Finding F4; the
  rate fell from 117 lines a minute to 0.35.
- **The re-run for the same date (F.8) measured the sized deadline**: for
  a 52,083-token corpus the formula gave 326.9 s and the call used 65 s
  with 99 % of the prompt served from the prefix cache; a cold
  comprehension adds the night's ~34 s of prefill and still sits inside
  it three times over. The ~10 tokens/s decode is now three independent
  measurements. The digest exists in the robot's words; its persona field
  carries the placeholder note, since the persona files are still not
  Ryan's.
- **becoming's corpus is turns, and turns do not carry what happened to
  the audio.** The first digest read the collapse day's repetition as
  Ryan's and never reached the possibility that the robot's own replies
  were looping and mostly cancelled before they were spoken. An honest
  reading of the transcript and a wrong reading of the day; the fix is a
  corpus that carries each reply's spoken outcome (spoken, cancelled,
  cut), which the voice gateway already knows. Built in task 20
  (`docs/results/20-mind-slice-3.md`, code and tests on gx10-2): migration
  0009 puts `speech_outcome`, `spoken_ms` and `chunks` on the turn from
  what the gateway sees at `audio.end` or `audio.cancelled`; the corpus
  marks cancelled and cut replies; `daily_digest` counts spoken against
  attempted per session; episodic writes a beat when 0.8 or less of at
  least five attempts were heard (a new constant, recorded as such); the
  writeback drain counts only spoken and cut replies as voiced, so a
  realization nobody heard does not become a memory of having said it.
  The Pi's own underrun counts never reach the brain, since voice
  protocol v1 has no frame for them and is frozen. Task 20 also removed
  four nightly stubs that duplicated faculties already built, built
  rhythm's, added the two weekly jobs, and sized the eight integration
  deadlines with the rules' number as each one's floor. Live on gx10-1 in
  task 21.

### 6.5 Console (from `brain/reachyd/web2` and four other surfaces)

Keep as the spec: the `web2` SPA's feature list. Overview, live transcript
and run stream, runs and jobs ledgers with the after-guard state, the knob
editor with types and bounds, state views for every engine, mood and soma
history, perception frame and gallery views, enrollment, voice settings and
clone management, STT substitutions, robot control, integration status,
health. The parked wall dashboard and the legacy hash redirects go.

Amendment 2026-09-25 (Ryan): the `web2` SPA IS the "Organism View" (RRRobot
`docs/build-notes/console-v2-spec-2026-06-12.md`; the v1 console was removed
2026-06-15 and it became the only console), and this section kept its
FEATURE LIST while leaving out its ARCHITECTURE, which is the part Ryan
asked after: a home screen that is a live map of the organism's six stages
(WORLD, PERCEIVE, FEEL, THINK, ACT, REMEMBER) with a heartbeat per node and
events pulsing along the edges; drill-down rather than tabs (map, domain,
collection, entity, URL-routed and deep-linkable); every rendered name a
link to its entity page (a person, an object instance, a curiosity, a run,
a job); raw JSON kept at the bottom of every page; three modes, Home (the
organism), Live (the debugging wall, which is what the rewrite's console
is today) and Settings. The spec is the spec for Phase 7's console, in
full, not the feature list alone.

Re-derive: one SPA against the section 5.6 API and event stream. Whether to
carry the 5,100 lines of vanilla JS or rebuild is decided by how much of it
is data-plane plumbing against the old routes; the survey suggests most of
the views can be re-pointed. No build step is a property worth keeping.
Served by the brain on the home LAN and on the robot's own link, same token.

### 6.6 Body app (from `robot`, on the Reachy CM4)

The Pi becomes a thin endpoint. It keeps only what has to touch hardware:
microphone capture and speaker playback, the pre-rendered filler banks, the
motion integrator and its voices, touch and IMU polling, the LED eyes, and
the camera stream. Every decision it makes today moves to the GX10: VAD,
endpointing, hallucination filtering, wake-name matching, barge-in
arbitration, face detection for gaze, tag parsing, and the choice of when to
play a filler sound.

Keep as code, with a fresh package around it: the motion integrator, force
bus, channels, voices and emotion specs, and their tests (3,039 lines and
163 functions by `wc -l robot/tests/motion/test_*.py` on 2026-09-14,
`docs/rules/body-motion.md`; this paragraph said 2,400 until then).
They are dimension-agnostic. Keep the camera override daemon patches (the
2304x1296 mode, the WebRTC fakesink, the lores tee, the intrinsics fix); they
are hardware facts, not cruft. Keep the raw ALSA path through PortAudio with
the real-time priority split between audio and motion; the firmware AEC
finding stands. Keep the Coral sidecar and its face model as the gaze
fallback behind a flag.

Keep as rules, but implement on the GX10: the hallucination filter cascade,
the echo and barge-in gates, the TTS self-mute window, the prefix pad, the
listening-hold and idle refresh timings, the touch shadow thresholds. The
velocity lead and edge gain in tracking stay in the body's voices, since
they smooth the `gaze` target.

Re-derive:

- Audio is one module: capture to socket, socket to speaker, playback
  position reporting, filler bank playback on `sfx` frames. No consumer
  loops, no filters, no STT client state. The 4,600-line subprocess becomes
  a few hundred lines.
- One camera path: the daemon's tee, with a new hardware H.264 branch to the
  GX10 over RTP. Delete `camera_pipeline.py`, `jpeg_camera.py`, the 6 Hz
  `/camera/latest.jpg` poll and the unauthenticated debug server.
- The head no longer knows about the base except through the `base_state`
  frame. Body yaw is head yaw relative to the Reachy's own base plate.
  Directed turns and body-follow that today command an absolute yaw become
  `look_at` requests the brain resolves against the map and, when the head
  cannot reach, turns into a base yaw goal. `motion_react` and touch gate on
  `base_state.moving`, so walking vibration and parallax are not read as
  touch or scene motion.
- Config collapses to one prefix and one documented env file.

Drop: Gradio, SmolVLM, the YOLO and mediapipe trackers, `prompts.py`, the
ElevenLabs and Scribe vocabulary, `spike_alsa_aec.py`, the committed probe
JPEGs and the twelve exported TFLite models (keep the one shipped Coral
model), the `build/`, `dist/` and `.venv/` trees, both sets of `.bat`/`.sh`
wrappers.

Measured 2026-09-06 (task 07 Part B addendum): the current Pi app exits two
minutes after start if the voice gateway is unreachable, because its audio
subprocess must complete the realtime handshake before the app's own debug
API and camera path even bind; the whole robot goes dark when the brain host
is down. The thin body app does not inherit that ordering. It comes up, serves
its local functions (camera, motion voices, filler sounds, the debug surface)
and reports "brain unreachable" over the body protocol's status, reconnecting
with backoff, so a brain restart or a LAN flap never takes the body down.

### 6.7 Base (new)

Scope, Ryan 2026-09-15: "from my perspective the rewrite wasn't intended
to cover the development of the hexapod robot, just the Reachy Mini
brain/cortex functionality. If the teensy helps solidify some contracts
as part of this, fine, but there is no leg rig or robot balance intended
at this time." This section and Phase 6's base half are therefore a
design that the rewrite's contracts may name and nothing in the rewrite
builds; the Reachy Mini's body-yaw servo is the Mini's own, so
body-follow belongs to the thin body app (Phase 5), not to a base.

Per `DESIGN-SUMMARY.md` sections 7 and 8.1. Teensy firmware with IK, gait,
IMU balance, both Feetech buses, foot contacts, watchdog and the joint-target
mode for a learned policy. ROS 2 `base_bridge`, slam_toolbox, nav2, the
depth camera driver, lidar driver, TF tree (map, odom, base, head, cameras).
Brain tools: `go_to(place|person|map pose)`, `follow(person)`, `explore`,
`look_at(target)`, `sit`, `stand`, `stop`. The language model publishes
goals; nav2 makes velocities; the Teensy makes legs.

Candidate for the accelerated half of the base stack, noted 2026-09-05:
NVIDIA Isaac ROS lists DGX Spark as a supported platform from release 4.2.0
(February 2026, ROS 2 Humble) with caveats that matter here: cuVSLAM is not
supported on DGX Spark, the H.264 encoder may fail to open, and RealSense
cameras were not yet supported for SDK and kernel reasons. Its packages of
interest are nvblox for 3D costmaps, TensorRT-backed depth and DNN inference,
and AprilTag. It is Humble-based where this plan says Jazzy, and it ships as
Docker dev containers, which task 02 showed work on this box through CDI.
Decide in Phase 6 by measuring one package against the slam_toolbox and
nav2 baseline; the depth camera is decided (OAK 4 D Pro W, decision 20),
so Phase 6's perception half starts when it arrives.

## 7. Phases

Each phase ends with something running on the desk and a flag to fall back.
Line counts are targets, not estimates of effort.

**Phase 0, hygiene (before the GX10 arrives).** Rotate and untrack the two
secret files. Write the six contracts in section 5 as documents and schemas.
Extract the rules: every constant and gate listed in section 6 into
`docs/rules/*.md` with its source line and the dated reason from the
comments. Port the model-free golden tests and the motion tests. (The replay corpora
this paragraph once asked for were dropped by decision 18.)
Order the USB Ethernet adapter and the depth camera.

**Phase 1, GX10 bring-up and the bake-offs.** The 28 V power test. Engines
one at a time: vLLM Tier A with MTP and priority, Tier B, then the STT, TTS
and diarization candidates in the section 6.2 table. The head link: H.264
tee branch on the Reachy, RTP to the GX10, NVDEC, measured round trip for
gaze, and the pipeline-stability check. Record TTFT, first-audio latency,
prefill, decode, WER on the recorded corpus, wall power and SoC temperature
per engine and for the full set idle. Deliverable: `deploy/` units and the
model manifest; the box boots into all engines with no network.

**Phase 2 gate as stated in task 13 (2026-09-06).** Golden tests hold: 157
ported from 402 inventoried, 156 pass, one expected failure by ruling.
Rules tests hold, 552. Contract tests hold on both sides, the deployed
play-only Pi serving live turns against the brain. TTFT at the desk is
not called: 1.42 s p50 as it will run, inside the bar by 76 ms with a
2.6 s p90, pending Ryan's ten spoken turns. The addendum corrected the
earlier attribution: the floor classifier did not run on those turns; it
runs only for a room row under 90 s old with two or more people, so it is
off the one-on-one path with or without perception, and costs about 0.8 s
when it does run. Roon and Home Assistant: gone-when-unreachable is live,
present-when-reachable is stub-proven until credentials exist. The console
is live at the brain's port under a token.

**Phase 2, brain core with the voice gateway and a minimal console.** Store,
model client, turn engine, context, tools, scheduler skeleton, body protocol
v1, voice gateway with the endpointing rules and the hallucination filter,
integrations with reachability probes, the console API and the transcript,
runs, jobs and knobs views. Run it against the **existing** Pi app with
`REACHYD_URL` and `CORTEX_WS_URL` pointed at the GX10. Gate: golden tests
pass; the rules tests in `docs/rules/` pass; the contract tests pass on
both sides against the existing Pi app; TTFT at the desk is at or under
today's 1.5 s; Roon and Home Assistant tools work when the GX10 is on the home LAN
and vanish cleanly when it is not. Target 7k lines.

**Phase 3, mind.** The engine library with mood, soma, drives, taste, route,
brief, appraise, becoming, briefing and the rest, on the store, on the
scheduler. Gate: the engines' rules tests pass and a week of the nightly window
runs clean; the nightly window completes on Tier A at priority 2 without
moving interactive TTFT. (First night 2026-09-07, task 18: 18 faculties in
93 s, no timeout, 1.3 Wh, robot idle; the digest came on the re-run after
becoming's deadline was sized. The week starts there.) Mood and route behaviour is judged by Ryan from the
console's history views, not against the old ledgers. Target 8k lines.

**Phase 4, head perception with gaze.** Ingest from the Reachy stream,
faces, tracker, persons, room model, objects from the head camera, gaze,
render, wakes. Spatial in the map frame from the start, with a fixed
identity TF while the base does not exist yet. The console gains its
perception views. Gate: presence and wake behave to the rules in `docs/rules/` on
recorded frame sequences from the new stack; gaze round-trip measured against the Pi's local
loop; p50 tick latency under today's 97 ms on CoreML. Target 6k lines.

Closed 2026-09-14 00:30Z (tasks 31 to 36, 2026-09-11 22:50Z to
2026-09-14 00:20Z; results 31 to 36). Gates: tick p50 34.9 ms and p95
51.0 ms over 942 camera-healthy windows with none over 97 ms (results
33 A.3.1; an undivided day fails the gate because the 3 s fetch
timeout during a five-hour power cut dominates it); presence and wake
rules pass on both recorded person sequences under the unit's overlay
(results 35 Part E, re-run); gaze against the Pi's local loop met by
judgement, not measurement: Ryan watched the head follow him from the
brain's feed and judged it good, no numbers were taken and none should
be inferred, because the Pi carries no frame timestamp and no tracker
telemetry (task 33 B.2, carried in results 34's table; the pushed frame
is Phase 5's); the console's perception views (results 33 Part C); the greeting by name on return, the phase's last gate, met at
2026-09-13 23:44:43Z with "Hey, Ryan." on a measured absence of 2822 s
(results 36), after three independent blockers were found and fixed in
one day (the arrival check suppressed by its own same-tick stamp, the
check never re-run when an anonymous row is named, and the brain's
ledger consumer wedged for twenty-five hours on fifty unowned rows).
One gate is not claimed: "one shelf is one shelf" needs head pose,
which is Phase 5's; what is met is re-found rather than re-minted, and
history no longer answering. Size against the target: `perception/`
16,562 insertions, 2.8 times the 6k; `brain/` 11,557, `tests/` 23,263
against 28,056 of source (results 36 G.3). The reading is that the 6k
described the pipeline and this is the pipeline plus the instruments
that let anything true be said about it (the recorder and replayer
with eleven asserted rules, the mint crops, the stage counters, the
provenance key, the contamination rule, the keys modules and their
lint); six checks were found measuring nothing in the closing week,
which is the case for the instruments and for the tests-to-source
ratio. Whether it is over-build is Ryan's to judge from that sentence.
The untested-rules list (eight rows, each saying whether its zero is
correct or untested) is results 36 G.1.

**Phase 5, thin body app.** The rewritten Pi package against body protocol
v2 and the perception gaze feed, Coral fallback behind a flag. Gate: motion
tests pass, a scripted conversation with barge-in matches the recorded one,
tracking feels no worse than today, and the old app can still be started as
a fallback. Target 4k lines.

Opened 2026-09-14 with task 37 (results 37): body protocol v2 frozen
(`docs/contracts/body-protocol-v2.md`), and a shell installed beside the
old app that ran on the robot for 3 min 41 s, 3.50 percent of one core
and 25.5 MB in one process against the old app's 84.65 percent and 220.9
MB in two. Slice order corrected on task 37 B.1's read: there is no
daemon tee, the old app owns camera, microphone and speaker and the
daemon runs one app at a time, so the camera joins the neck in slice 2
(task 38, the eyes and the neck, since a motion slice without the camera
has no gaze to drive) and audio is slice 3; the H.264 stream to the GX10
is a later measurement against section 9's wedge row.

Closed 2026-09-18 (tasks 37 to 40, results 37 to 40). The gate's four items
(results 40 E.1): motion tests pass (160 of 163 unchanged on the lift,
the other three red against the unlifted source, results 38 D.1); the
scripted conversation with barge-in ran live on the robot rather than
as a replay, since a recording can only be injected at the gateway and
would exercise none of the robot's own microphone, speaker and echo
path (results 39 F.2, 2026-09-15: three asks, three replies, one barge
that cancelled and cleared with the next reply spoken on the same
socket, the echo gate silent while the robot counted to twenty into
its own live microphone, the first-clause floor held; Ryan: "it felt
natural"); tracking no worse than today (results 38 window 5, Ryan:
"slightly better than the old app"; the edge hunting he described
collapsed at proper sampling, the reversal rate flat at 24 to 30
percent across four bands where window 4's "doubles beyond 30 degrees"
rested on n 17 and 8, results 39 F.3); the old app startable as a
fallback, proved once in both directions (results 40 B.5, 1 min 37 s,
the old app taking about 32 s from running to camera where the shell
takes 4 to 8). Size against the 4k target (results 40 E.2): 22,618
lines in `body/src` by `wc -l`, 5.65 times the target, of which 8,951
are code (2.24 times) and 10,749 are docstring and comment, where the
provenance lives that found several of the phase's faults; 756 tests in
16,953 lines. Ryan's judgement after 27 turns in six sittings on the
shipped shell (results 40 E.4): "The robot behaves as I would expect it
now." What ships: `body` 0.7.0 as the robot's running app since
2026-09-15 with the old app installed as the fallback only, camera at
15 fps with perception pulling at 14 (10.8 of about 14.9 frames a second
captured against 7.3 at the old ceiling of 8, results 40 A), neck,
eyes, one duplex audio socket with the playback frame from the device's
position, body-follow on the old app's five-second consensus, the ack
chirp and the filler, the emotion frame's sender, gain floors asserted
at start after the microphone was found at -60 dB from a dashboard
write (results 40 B3), the shell's HTTP bound to the head link, an
eleven-step teardown inside 3.4 s of a 10 s budget, the daemon starting
the shell at boot. Body protocol v2 gained the `volume` frame and the
one-socket-many-replies amendment to the voice contract, both landed
because the first audio window found the gateway speaking one reply per
socket. Open at the close: the 22-row untested list (results 39 close,
re-read in results 40 E.3), the Pi-side list closed by citation or
moved with its home (results 40 D), the next shell wheel's items (the
filler's rendering carried in the old app's numbers, the eyes' idle
cue, teardown step 5 on a closed SDK socket, a rate limit on motion
faults, the gains block's first second), and the two findings of the
brain inventory that outrank them: the scene gist is described every
minute and folded into nothing the model reads, and the old SEV
detector's temporal events are a port with no slice (the handoff's
next-slice items 15 and 16). The thinking experiment (a 21-token
reasoning budget against a 3-in-10 spoken-deliberation leak on long
turns) was tried for 45 minutes and deferred on Ryan's word for its
latency (results 40). A QAD NVFP4 checkpoint of the same model is
deferred until after this close (task 41 from results 40's read). The
perception slices Phase 4 left and Phase 5 named are scheduled next in
this order (2026-09-18 03:09Z): the SEV detector's port (task 42, section 6.3's
new item, Ryan on the 18th: "I just wanted to ensure it's in the plan,
since it seemed missing"), the bearing fill so the roster lines carry
where things are, and the tracker's identity churn. And one brain
slice found the same day when Ryan asked where sleeping fits (2026-09-18 04:11Z,
results 41's read): sleeping is half-built and does not run. The
body's full doze consumer shipped in task 38 (the rest voice with its
pose, the depth-scaled suppression of the attending voices, nod-off
cycles, the 240 s antenna surrender, staleness failing awake at 300 s,
the eyes fading with depth), but the brain has no periodic rest tick:
the old app's 20 s rest watcher was never lifted, `RestScalar.tick`
advances only inside a turn, and every surviving frame-taking site is
preceded by a `wake()`, so `depth 0.0` is the only rest frame the
brain can emit (a known gap at results 11:491, never picked up). The
arrival wake was not lifted either (arrivals come as
`trigger="presence"` and the early wake fires only for voice and web),
`gate.rest` is in shadow as the old app shipped it, and there is no
`body.rest` ledger row type. The old app slept by decay of wakefulness
(tau 60 min, halved 23:00 to 08:00) and by a "take a nap" tool, never
by the hour alone; it woke on its name, any admitted turn, or a person
arriving; and while asleep a voice turn without its name earned only a
stir. The task (43, brain-side, small since the body is done): the
rest watcher, the arrival wake, `gate.rest` out of shadow or not, a
`body.rest` row, and Ryan's decision on the speech gating while asleep.
Ryan's decision (2026-09-18 04:14Z): "I want feature parity." So task 43 lifts the
old app's sleeping whole: the decay of wakefulness with its night
halving, the nap tool, the rest gate active, the wake on its name, on
an admitted turn and on an arrival, and the speech gating while
asleep (a turn without its name earns a stir), each as the rules
carry them with the old values, plus the touch poller in the shell
(the old app's touch toggled mute) as the next wheel's item.
Two more of the family found on the way: `ConvergeState._mood_frame`
reads `state.mood` where the mood loop writes `state.mind.mood`, so
the converge mood frame is never built; and `build_mood` has no
caller. Touch is a separate missing feature: the shell has no touch
poller (the old app's `TouchSensor` toggled mute), so `body.touch` has
never been written.

**Phase 6, body perception and the base.** The depth camera on the GX10
with its ROS 2 driver, body-side ingest, obstacles into the costmap,
floor-level objects and people in the map, the fusion join. Firmware and the
single-leg rig, then the ROS 2 stack with the Teensy, then nav tools in the
brain and the spatial model on a real base pose. Gate: the robot walks to a
named place in the map, looks at a person who called it, follows a person
across a room, and the room model survives a translation. This is the
`DESIGN-SUMMARY.md` next-steps list and the sim work in section 8.1.
Out of the rewrite's scope as of 2026-09-15 by Ryan's word (6.7): no leg
rig, no balance, no base; the depth-camera half stays a possible later
slice; contracts may name the base's frames as placeholders.

Direction 2026-09-25 (Ryan, after the performance push of 09-21 to 09-25):
"Let's work to close out Phase 5, the housekeeping items, then switch over
to the remaining console views. The console is a substantial project. What
we have now is okay for debugging, but the RRRobot project had a second
view that was structured around the robot as an organism, showing the
robot systems, different layers, and interactions between them." So the
order from here: Phase 5's residue and the Phase 4 leftovers as a closure
brief; the housekeeping items found in the push; then Phase 7's console
with the Organism View's architecture (6.5's amendment) as its spec, the
present console becoming its Live mode.

**Phase 7, full console and decommission.** The remaining console views
(galleries, enrollment, voice clone, STT substitutions, robot control,
integration status). Workstation, M2 mini and Windows gateway retired; the
old repo archived. Moved here from Phase 5 (2026-09-18): the console shows
the diarizer's raw tag where the bound name rides beside it in the frame
(contract 4.2/4.10; results 40), and its health line still says no
perception process exists (`console/health.py:372`); a play-beep control
behind the token for testing the speaker path.

Phases 2 through 4 can overlap because they are separate packages with the
store and the contracts between them. Phase 5 waits for 2 and 4. Phase 6's
perception half can start as soon as the depth camera arrives; its base half
waits for hardware and can run its firmware and sim tracks at any time.

## 8. Test strategy

- **Rules tests.** Every extracted pure function gets table-driven tests
  from the recorded reason: floor score, route pressure, identity gates,
  persistence decay, hallucination filter, silence classifier, admission,
  the six turn-end paths.
- **Golden tests.** The existing model-free suites, ported.
- **Replay harness, scoped down.** Recordings made by the new stack (its
  own `turns`, `ledger` and frame captures) are replayed through later
  versions of the new code to catch regressions. Nothing is replayed from
  the old robot; see decision 18.
- **Contract tests.** Both sides of each protocol in section 5 against the
  schema, including the old Pi app against the new brain.
- **Integration tests.** Each integration against a recorded fixture of its
  API and against "unreachable", so degradation is a tested path.
- **Soak.** A week of the nightly window; a day of ambient load with
  interactive TTFT sampled every minute; thermal in the enclosure mock.
- **Sim.** MuJoCo and Isaac Lab for the base, per `DESIGN-SUMMARY.md` 8.1.

## 9. Risks and the fallback for each

| Risk | Fallback |
|---|---|
| The best TTS has no arm64 build | Measured in task 05: every candidate built. The real risk is different: the best-sounding engine, Fish s2-pro, runs at half real time on GB10 in its default recipe. Fallbacks in order: the vendor's fp16-codec recipe if it reaches real time; Qwen3-TTS on faster-qwen3-tts with per-voice seeding; Kokoro. The adapter stays backend-agnostic. |
| ONNX Runtime CUDA EP unusable on sm_121 | Cleared in task 04: `onnxruntime-gpu` 1.29.0 has an aarch64 CUDA 13 wheel and its CUDA provider creates a session and runs on sm_121. TensorRT export is no longer forced. |
| Streaming STT model conversion breaks on arm64 | Measured in task 04: nothing broke; NeMo, NeMo-Speech.cpp, ONNX Runtime and a patched CTranslate2 all run the candidates. sherpa-onnx has no usable CUDA build for GB10 but runs on the CPU at 15 ms finals, so it remains the fallback. |
| Adding an H.264 branch wedges the Reachy's camera pipeline | Closed by measurement, not by building the branch (2026-09-18, results 40 A.3): the shell's encoder holds about 14.9 frames a second at 1080p under full load, and a poll at 14 captures 10.8 of them; a push would deliver every frame, about 3.8 more a second, against a tracking gate met at 7.3 (results 38 window 5). The branch is not built in Phase 5 and stays a later item with that benefit and this row's risk written beside it. The original fallback (MJPEG over the head link, or a lores tee for the Coral tracker) stands if it is ever built. |
| Gaze over the link is worse than the Pi's local loop | Measured and not worse (2026-09-18): the tracking gate was met over the link at 15 fps with Ryan's judgement "slightly better than the old app" (results 38 window 5), and the hunting he described at the edges collapsed at proper sampling (results 39 F.3, reversal rate 24 to 30 percent in every band). The Coral tracker was never needed and is not built; the flag and the fallback shape remain in the contract. |
| NeMo will not build on arm64 for the diarizer | Cleared in task 04: `nemo_toolkit[asr]` 3.0.0 installs from wheels into a venv and runs on the GPU. The streaming Sortformer diarizer is also pinned in NeMo-Speech.cpp's model index, so there is a no-Python route too. Unmeasured. |
| Two vLLM processes contend for memory or thermal headroom | Measured in tasks 01 to 03. All on Tier A: the floor classifier needs a 3 s deadline. Full split: the floor classifier passes 1 s, but a busy Tier B costs the interactive turn 1.6 s of TTFT because the two contexts time-slice. Resolved layout (task 03 r6): only the floor classifier on Tier B, appraiser and gist on Tier A, aligned prefix, 500-token tail: floor p95 0.38 s and interactive TTFT p50 2.2 s with the MTP drafter, 1.0 s without it. Memory and heat were never the problem; GPU time is. |
| A constant measured once is quoted as a fact after it has drifted | Three in one day (task 26): the 1,568-token block size read by the prefix aligner from a dead engine's log with no warning; the 2 GiB watchdog floor carried from GLM onto a configuration that sits below it permanently; the 14,112-token prefix quoted twice in `app.py` from task 12 when the measured prefix is 11,520. Each was found by measuring, never by reading, and each had been quoted confidently meanwhile. Rule: any constant that depends on the engine, the model or the layout is read from the running thing (`/metrics`, `/tokenize`, the unit's env) or set explicitly in the env with its source; a comment that states a number states the date and the task it was measured in; a fallback that reads an old artefact warns loudly. |
| A watchdog kills what it guards | Three times in tasks 24 to 26 a watchdog nearly or actually destroyed a healthy engine: a tick-counting hold starved with the engine (task 24); a staleness term fired on a headless worker that is silent because it is working, with a memory floor that this configuration hovers at permanently (task 26, the c=6 "hang"); a watchdog that outlived its dead container fired during the next boot and only missed by caching a stale id (task 26). Rules: a worker rank runs no watchdog in serving; the head's serving watchdog reads the one signal that means work (generation throughput with running requests), never log age or free memory; every hold is wall clock; a watchdog exits when its subject stops existing and verifies the armed id against the name before firing; `/health` is decoration and readiness is a real completion. Check every detector's normal case, not only its abnormal one. |
| The instrument speaks over the subject | Task 28 (2026-09-11): the six worst speech turns of the day, every multi-gap starvation in 86 traces, were the harness starting a turn on the robot's session while its previous reply was still playing, and the Pi speaking the harness reply on a second socket into the one TTS engine. `mic_feed.py` paces on its own turn's ledger rows and cannot see a run it did not start. The contamination inflated the long-opener gap rate from 3 % to 9 % and hid that the two underrun classes are exhaustive. Rules: a harness that shares the robot's session sends its next utterance only when no run on that session has an unwritten `speech_outcome`, or it drives a session the Pi does not speak; a trace is checked for overlapping runs on its engine before any per-turn number is quoted; and a defect found under the harness is attributed to the robot only after the same signature is seen without it. |
| A knob exists and is inert further down | Four times in one night (task 28, 2026-09-11): the first cut's word floor bypassed by sentence marks; a new knob read into `VoiceConfig` and never consumed; the env file's value losing to the unit's; and the character floor wired into the session cutter while the opening clause is cut by a second, bare `ClauseCutter` in `brain/turn/pacing.py`, so the decisive replay at floor 20 returned a 7-character opener. Each time the knob reached a site and a config object agreed, and each time the thing it governs was decided elsewhere. Rule: a knob is verified when a live trace shows it decided the thing at every site that can decide it; a test scans for bare constructions of the governed object; and a positive claim about a knob's effect is not made until that trace exists, only claims about its cost. |
| The bench talks to the robot's owner | Task 28 (2026-09-11): four replay arms drove the robot's live session, so thirteen benchmark prompts were spoken aloud through the Pi and sit in Ryan's history as `voice` user rows the robot answered (one reply opens with its own name, having read "my name" in the prompt), and the worker's reading that the robot was speaking on its own every 3 to 11 minutes was Ryan, talking in the room, whose fragments the robot was answering. Rules: the robot's live session is never a bench (CLAUDE.md); a claim that nobody is speaking is checked against user rows, not a grep of one log; the rows a bench put into the owner's history are listed for him, never deleted by a worker. |
| The running service is destroyed before its replacement is known to start | Task 28 (2026-09-11 15:39Z): the Tier A container was stopped and removed, then the relaunch failed on "checkpoint not found" because `HF_CACHE` is not in the container's banner and the recipe defaults it to `$HOME/.cache/huggingface` while this deployment keeps the weights at `/var/tmp/hf-qwen28`; every visible parameter was right and the one invisible one was wrong, and three `find` passes too shallow for an HF cache path did not locate 76 GiB. Cost 81 s that time; indefinite had the weights not been found. Rules: before stopping anything the robot depends on, prove the replacement's launch line (the checkpoint path resolves under the cache it will be passed, the image is present, the port is free), one `ls` each; the exact launch line with every environment variable it needs is written in the results' restore section, never reconstructed from a banner; and a `--restart unless-stopped` container is noted as the state a reboot returns to, so an arm launched that way is put back before the worker stops. |
| A restart policy turns a fast failure into a silent permanent outage | Task 28 (2026-09-11 15:40 to 15:53Z): the recipe's `serve.sh` launches with `--restart unless-stopped`; the MTP=2 arm failed at engine init ("4.05 GiB KV cache is needed, which is larger than the available KV cache memory" at CTX 131072, GPU_MEM 0.70, the drafter resident), Docker restarted it, and each attempt spent eight minutes loading 76 GiB before failing the same way, six loads in the log while the banner said `mtp=2` and `docker ps` said `Up`. Caught only because the engine pid changed and the shard counter went backwards. Rules: readiness is a real completion (already a rule) and a container that has not completed one within the recipe's stated boot time is inspected for a restart count, never waited on; `RestartCount` is read before any "still loading" is reported; an arm that fails to boot is recorded as the negative it is, not made to fit by moving a second variable; and `--restart unless-stopped` on anything the robot depends on is noted as the state a reboot returns to. |
| An instrument reports a property of itself as a property of the system | Three in one evening (tasks 29 and 30, 2026-09-11): a bench rig whose own two sockets both attached as speakers produced 68 % dry gaps that were reported as a regression of the code under test and escalated to a revert; a percentile off-by-one in a refit script produced a different floor from the same data and coefficients; a replay driver's 30 s row-wait expired before long replies wrote their trace row, so every attempt was discarded and the arm was reported as stopped incomplete. Rules: anchor the check at the last consumer, then verify that consumer records what is to be read off it; before attributing a change in a measurement to the code, run the instrument alone against the unchanged code; a caveat does not expire when someone offers an explanation; and a bench session with more than one speaker is the harness rule of section 9's earlier row, wherever the second speaker came from. |
| A correctly measured number lands in the wrong row | Task 31 (2026-09-12): four times in one night a number was right and its window was not: a runner's 20 s warm-up beside first-chunk figures, a blocked arm's Tier B load counted inside a control, an STT rate difference that vanished to 3 % when the windows were matched, and a ghost speaker's overlaps attributed to a code change (the last caught only after publication). Such a number survives review because anyone re-deriving it gets the same value. Rules: say which window a number belongs to before computing it, with the window's start and end in the row; a control reports its coverage before its finding, so an absence is a measured absence and not a missing instrument; and the guard measures the layer it protects, not one layer away (a gate watching the live session while the bench session was measured; a criterion reading the engine's cut while the speaker starved), which is section 6.1's anchor rule stated as a risk. |
| A unit restart runs the cached definition | Task 34 (2026-09-12): the STT unit's ExecStart gained `--diar-model`, `systemctl --user restart` printed once that the unit file had changed on disk and to run `daemon-reload`, the worker read past it, systemd restarted its cached definition, and the service came back active, healthy and transcribing with the old arguments; 14 s of deafness bought nothing. `systemctl status` reads in sync once the restart has re-stat'd the file, so the warning appears exactly once. Rules: after any unit edit, `daemon-reload` before `restart`, checking first which other units the reload would re-read; readiness is a real completion and the running process's argv is compared with the file before anything is claimed; the engine's own start line is the proof that a flag took. Strengthened 2026-09-15 from task 39 (gx10-2's third STT restart): systemd's "unit file changed on disk, run daemon-reload" warning is mtime-based, not content-based; it fired on a file a `git pull` had rewritten with identical content three days earlier, and it clears after a restart, so it was absent when it mattered and present when nothing had changed. The warning is neither necessary nor sufficient. The check, always, is the running process's argv against the unit file flag for flag, with the engine's own start line as the second witness; a reload is done because the file's content changed, never because the warning appeared, and not skipped because it did not. |
| A results file is not a source | Three times in two days a wrong sentence in a results or contract file propagated into briefs and code: `store.md`'s "next migration is 0009" (0009 and 0010 were taken) produced a wrong migration number in task 32's brief; prompt citations of `ROOM.md` headings outlived the block they named and sent the model to a section nobody renders; and results 30, 31 and 33 all said the Pi app writes no log, so three briefs planned around an absence, while the app's stdout sat in the daemon's journal under the launcher's PID and carried a per-branch frame counter that recorded every camera death. Rules: a claim that something does not exist is checked against the running system before a brief is written on it (the absence of a row in one journal is not the absence of a log); a results file's factual claims carry their command and date, and a later task that finds one wrong corrects it in place with the date rather than beside it; the "next" pointers in contracts are verified against the tree at brief-writing time; and the planning session's rule to quote only numbers from results files stands, with the corollary that the number's command is re-run when a decision rests on it. |
| A worker session's load on the brain's box degrades speech while Ryan talks | Observed by Ryan on 2026-09-07: with the agents idle, no skips and no underruns; with them building or testing on gx10-1, cut-outs. The two-box layout (decision 19) removes the GPU contention; CPU and memory pressure from test suites and builds on the brain's box remain. The fallback is procedural, not code: heavy work runs on the other box or when the robot is not in use, and any audit of a spoken session lists the worker's processes beside the engines'. |
| The body app silences the robot on its own camera | Happened 2026-09-07 (recorded in the handoff's 2026-09-07 entry, not in results 21 as this row once said; recurred 2026-09-11 with the camera dark about fourteen hours while the app reported running, restored by the daemon's restart-current-app route): the Pi app's camera pipeline died in the morning while the app kept reporting running, and its transcript gate, which requires a face, then dropped every utterance for ten hours; the brain transcribed everything and never received a turn, and the robot's own nightly digest had already said "my camera has been black". A deploy-path restart of the app restored it. Phase 5's body app must not gate speech on its own perception (the brain owns presence from Phase 4), must report a dead pipeline as a fault the daemon and the console can see, and the brain should raise a wake when the voice socket carries transcripts that never become turns. Phase 5 (2026-09-18): the shell gates nothing on its own perception and reports its camera as a fault on `/status` (task 38); the perception unit's self-heal restart was retired for the shell because its one production firing could not tell whether it had healed anything (results 40 C.1), and its dark-camera alarm stays; the shell's own stop is bounded at 10 s in eleven steps. The brain-side wake on transcripts that never become turns was not exercised in this phase and stays on the brain's list. |
| Home LAN flaps while the robot roams | Integrations are probe-gated with backoff; nothing in the turn path awaits them. Tested as a path, not hoped. |
| The rewrite drifts in behaviour | The rules tests are the gate: every extracted rule in `docs/rules/` has a table-driven test, and a behaviour Ryan dislikes is fixed by changing the rule doc and the test together. Drift from the old robot is not a defect; the old robot was not the target. |
| A reader names a key the writer does not write, and the check passes for ever | Six times in one week of Phase 4 (tasks 34 to 36): `pcm_sec` against `pcm_seconds`; a replay rule reading `present_duration_s` where the row says `present_s` (a real key borrowed from the wrong surface one hop away), printing "all >= 3.0 s" over an empty list and reported as a pass twice; a detector that raised on every frame behind a stage that swallows errors by design, the run exiting 0 with a complete report of zeros; stage counters published into a `describe()` only a replay ever called; an instrument's `HEALTH_KEYS` naming five `/health` keys that never existed since task 19, trimmed quietly; a store idle probe reading the newest row of any state from an append-only table, never idle since its first run. Rules: a check is seen to fail before it is trusted; a reader and a writer share the key as one constant, enforced by a keys module per surface, a lint on literals and a round-trip fixture in `make test` (task 36 J); a tool under an environment overlay runs with the overlay in the command and fails loudly when it could not work; a report is read against its own log before it is believed; a counter that reads zero says whether the zero is correct or untested. |
| A rule written for a state that cannot yet occur is wrong the first night it can | The arrival wake was written when the gallery was empty, with a docstring saying it could never fire on that slice; the first night the gallery held a person it suppressed itself by reading a last-seen stamp written three lines earlier in the same tick, and a second reason (the enter pass never re-running when an anonymous row is named) covered nine entries in three hundred and eighty (task 35 A and C). The consumer that would have carried it had been parked for twenty-five hours on fifty rows it did not own, reporting success on every spin (task 35 F). Rules: a rule that cannot be exercised yet is recorded as untested, not implemented, and the results list it; a consumer's cursor advances past rows it does not own; a job that succeeds while consuming nothing reports what it scanned and consumed. |
| A repair green on its fixture does harm against the live table | Twice in two days (tasks 35 and 36): the one-bank repair would have deleted six of Ryan's prototypes because "resolved" meant one event name and a re-mint under an already-named row emits no fresh resolution; the object consolidation seeded by the route's own order proposed 48 merges that retired a live row into an older one, because `confidence` is frozen at whatever a dead process last wrote. Both were caught by the dry run's printed plan against the live table, neither by a test. Rules: a repair is dry-run against the live table and its plan is read before it is believed; the archive copy precedes every write; an invariant that refuses the plan is part of the repair; a repair's effect is read back by a different mechanism in a different process (rehydrated 390, skipped 323). |
| Two services share one GPU and the background one starves the timely one | The 60 s scene gist calls Tier B on gx10-2, where the TTS also runs; the first byte of speech is untouched, but a gist call sitting inside a reply takes synthesis from 1.24 to 0.96 audio seconds per wall second, below real time (results 33 A.3.6, nine runs, a threshold not a slope; three runs would have said the opposite). Rule: the background service yields to the timely one (task 36 B: no gist call starts while a run is speaking or queued, the skip recorded and the fold going stale is the accepted cost), and the bench instrument marks a run contaminated when any turn it did not start overlaps its window as a closed interval. |
| The manifest describes a unit that is not serving | `deploy/models.lock` pinned task 01's model while Tier A was served by a Docker container launched from another checkout, and the four engine units in `deploy/` were all inactive, so nothing in the repository had to change when the model changed and nothing did; the divergence never touched a turn because the brain's env named the right model, but every results line that cited "the model" from the manifest cited the wrong thing, and one standing threshold (`DISK_MIN_GB`) argued from a stale largest-file figure (task 36 K). Rule: the engine is the record, not the manifest; the brain writes a `brain_started` row carrying `/v1/models`' answer beside its own commit, a warning row when the lock and the engine disagree, and the manifest's generator reproduces the correction rather than undoing it. |
| A service that can only be stopped by being killed | The brain had never been stopped by its unit until 2026-09-13; SIGTERM was ignored for the 30 s default and SIGKILL took three processes, because the store's socket server awaited `wait_closed()` while perception held a client connection open for as long as it ran: the brain could not stop because perception was working (task 36 A). Four suspected holders were cleared with evidence first. Fixed by closing client connections from the brain's side: a clean stop measures 0.2 s with perception connected, the teardown 0.006 s against a 3 s budget, `TimeoutStopSec=10` as the alarm and `KillMode=control-group` stated because the unit's main process is a wrapper. Rules: a shutdown path is tested by stopping the unit twice; the unit file is part of the publish (`make units-install` before the stop, the loaded settings read from `systemctl show`, never the file). |
| A record derived rather than read | The planning session's handoff headings ran up to two hours ahead of the clock on 2026-09-13, derived by adding minutes to the previous entry; fifteen headings were corrected from each commit's author time after a worker's row read exposed it. The same shape as the reconstruction-as-record rule of 2026-09-11, in a new place. Rule: every time in a heading or step line is pasted from the clock read in the same turn; a worker's time is quoted as the worker's. |

## 10. Decisions taken in this plan

Recorded so they are not re-litigated. Each can be reopened with a reason.

1. New repository, contracts first, old repo as reference for rules and
    contracts.
2. Two bodies, one brain. The Reachy is the conversational body; the
   hexapod carries the sensors and the legs, wired directly to the GX10.
3. The Pi is a thin endpoint. No VAD, no endpointing, no filtering, no tag
   parsing on the Pi. Tracking on the Pi only as the Coral fallback.
4. Head link is USB Ethernet from the Reachy's host port, H.264 encoded on
   the CM4; Wi-Fi via the Pi Zero AP is the fallback. The GX10's Wi-Fi joins
   the home LAN for integrations and the console.
5. STT, TTS and diarization are chosen by a bake-off on the GX10 in
   Phase 1, with today's engines as the baseline to beat.
6. One SQLite store owned by the brain; markdown is a rendered view.
7. sqlite-vec plus bge-small replaces qmd and node.
8. Two model tiers, two vLLM processes, priority forwarded. (Task 01:
    forwarding `priority` changed nothing at the robot's load because the
    engine never queues; it stays because it is free. Task 02: the second
    process clears the floor deadline and costs the interactive turn 1.6 s
    while Tier B is busy. Task 03: Tier B carries only the floor classifier
    and other sub-second verdicts; the multi-second ambient consumers stay
    on Tier A. With that, an aligned prefix and a 500-token tail, both
    budgets are met.)
16. The interactive engine's speculative decoder is chosen by reply
    length, not by decode rate. Task 03 measured that on this box the MTP
    drafter keeps the last 1,600-token prefix block out of the cache and
    costs 1.2 s of TTFT for 3 tok/s of decode; the two finish level at
    about 45 output tokens. Spoken replies are consumed by TTS at roughly
    3 tok/s, so decode above that rate is not heard, and the turn engine's
    tool-call iterations are short. Decided by Ryan, 2026-09-05: the focus
    is time to first audio, so a second off TTFT beats 3 tok/s of decode.
    Tier A runs without a speculator for the interactive path; the nightly
    window may restart with one. This is a stance, not a tuning: it holds
    for whatever model sits in the slot, and nothing is tuned further until
    the model question is reopened.
17. TTS is Qwen3-TTS 1.7B on the faster-qwen3-tts runtime, built locally
    from the DGX Spark packaging repo with per-request instruction and a
    4-frame first chunk, cloning Ryan's reference voice with a per-voice
    seed. Decided by Ryan on 2026-09-05 from the task 06 listening folder
    ("this sounds great, I think that's the winner"), after task 05 ranked
    Fish s2-pro first on voice and task 06 showed Fish cannot speak live
    on a GB10 in any shipped vLLM-Omni recipe. Measured: first audio
    0.35 s paced, real time with margin, byte-identical renders per seed,
    6 GiB resident. Fish returns to consideration only if a serving path
    reaches real time on this box. Caveat measured in the same task: inside
    the live turn under the ambient load the engine falls behind real time
    at every chunk size (first audio 5.7 to 6.4 s, 9 of 10 turns underrun),
    because Tier A's decode plus the ambient consumers already hold the GPU
    at 96 % in every second of a decode window; with no ambient load it
    keeps up. Chunk 8 is the least bad and is what `deploy/` carries. Task
    09 on the robot, with no ambient load at all: still 1.4 to 2.4 times
    real time while Tier A decodes the same reply and 0.6 to 0.9 after, so
    the contention is the reply's own decode; the 6.1 rules that decode is
    paced to speech and that ambient consumers yield are the fix, measured
    in task 10 and settled in tasks 11 and 14; the same weights on vLLM-Omni were twice as fast
    per second of audio but not deterministic, and the pair would give
    speech its own GPU.
18. No replay of the old robot. Decided by Ryan on 2026-09-05: copying the
    old brain's databases and ledgers to the GX10 is not a reasonable ask,
    and the old robot was not a model of behaviour to reproduce. The old
    stack supplies rules and contracts, extracted with source lines into
    `docs/rules/` and `docs/contracts/`; the tests are the golden, rules
    and contract suites plus the measured latency budgets; behaviour is
    judged by Ryan on the running robot.
19. The speech engines and Tier B run on the second box when it is
    reachable; Tier A stays with the brain. Measured in task 19
    (2026-09-07): first audio 3.26 s to 2.21 s, underruns down 78 %, Tier
    A decode up 86 %, transcript latency unchanged, at a 20 ms hop. The
    switch is one env file and a restart in either direction (`make
    speech-remote` / `speech-local`), the three engines on the second box
    carry keys (task 22), and the layout on the robot itself is decided
    with the hexapod's mass and power budget, not by this measurement.
20. The base's depth camera is the Luxonis OAK 4 D Pro W. Ordered by Ryan
    on 2026-09-07 after task 16 showed both candidate drivers build on
    Jazzy arm64; the OAK 4's on-camera compute (depth, and later on-camera
    models) is the reason, since the GX10's GPU has no spare time, and
    the wide field of view suits a low camera on a walking base. Caveats
    carried: rolling-shutter colour on this model and a newer driver
    (DepthAI v3, `depthai-ros` RVC4 branch, released for Kilted and built
    here on Jazzy). Calibration, the depth pipeline and on-camera models
    are verified when the unit arrives (task 16 Part D).
9. The voice gateway is a brain module, not a process.
10. Perception writes through the brain's store socket, owns gaze, and
    ingests both the head stream and the body depth camera.
11. Map-frame spatial model from the first line of perception code.
12. Body protocol v1 carried verbatim as the migration bridge; v2 is thin.
13. Roon, Home Assistant, briefing and the music-to-mood wire stay, as
    probe-gated integrations that degrade cleanly.
14. One console over one API, same scope as today's.
15. Earshot, every Claude CLI path, macOS and Windows are gone.
