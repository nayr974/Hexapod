# Task 09: the voice gateway, and deploying to the robot from the GX10

The milestone: the Reachy talks through the new brain. That needs two
things this task builds. A way to build and deploy the existing Pi app to
the robot from the GX10, with the robot's own `.env` pulled first so nothing
on the device is lost; and the voice gateway, so the Pi's microphone audio
reaches the task 04 STT engine, the reply reaches the task 05 TTS engine,
and the audio comes back over the protocol the Pi already speaks.

Ryan set the deploy requirement on 2026-09-06: build and deploy from the
Spark if arm64 allows, otherwise from Windows; `.env` values are pulled from
the robot before anything is written. arm64 is not an obstacle. The Reachy's
CM4 is arm64, the Pi package is pure Python built as a wheel, and RRRobot's
`robot/deploy_to_robot_mac.sh` is already a Linux-capable bash port of the
Windows script. The GX10 is the primary deploy host; the Windows `.bat`
stays documented as the fallback.

Specification: `docs/contracts/voice-protocol-v1.md` and its schema,
`docs/rules/voice-gateway.md`, `REWRITE-PLAN.md` 5.2 and 6.2 as corrected,
decisions 16 and 17, task 04 and 05 results for the engines, task 08 for
the brain this plugs into. Where the brief and a contract differ, the
contract wins and the difference is recorded.

Results go to `docs/results/09-voice-gateway-and-robot-deploy.md`. Logs and
measurements under `bench/09/`. Code under `brain/gateway_voice/` (or the
module name the worker records), `body/deploy/`, `deploy/`, `tests/`.

## Goal

By the end of this task, from files in this repo:

1. `make robot-pull-env` fetches the robot's live `.env` into a gitignored
   local path with a timestamped backup and shows a diff against the last
   pull; `make robot-deploy` builds the Pi app wheel on the GX10, deploys
   it, and writes a `.env` that is the pulled file plus explicit overrides,
   never the repository's `robot/.env`. Both work from the GX10; the
   Windows path is documented.
2. The voice gateway serves `/v1/realtime` per the contract, backed by
   NeMo-Speech.cpp for STT and the task 06 TTS container, with the six
   turn-end paths implemented as the rules document describes them.
3. The Pi app, deployed with its two URLs pointing at the GX10, holds a
   spoken conversation with the new brain, and end of speech to first audio
   is measured on the robot.
4. An STT unit exists and the brain unit is started for real.

## Part A: deploy tooling

`body/deploy/` in this repository, driving RRRobot's own script rather than
reimplementing it:

1. **Inventory first.** Read `~/Repos/RRRobot/robot/deploy_to_robot_mac.sh`
   and `deploy_to_robot.bat` at commit fae7481 and record in the results
   file every side effect they have beyond installing the wheel: the `.env`
   sync path under the apps venv, the EOU model upload, the motor PID
   patch, the `CAP_SYS_NICE` grant, the camera resolution override, the
   Coral runtime, the daemon restart, the version bump. Each becomes a
   flag with the script's default preserved.
2. **`make robot-pull-env`**: `scp` the file the app reads at startup
   (`<apps_venv>/lib/python3.x/.env`, path resolved on the robot) into
   `body/env/robot.env` (gitignored) and `body/env/history/<UTC>.env`;
   print a diff against the previous pull; refuse to run `robot-deploy` if
   no pull exists. Also pull `.env.sample`'s key list from the RRRobot
   clone and report any key in the robot's file that the sample does not
   document, and vice versa. Never print secret values; the diff masks
   values of keys matching `KEY`, `TOKEN`, `SECRET`, `PASSWORD`.
3. **`make robot-deploy`**: build the wheel from `~/Repos/RRRobot/robot`
   at a recorded commit with `uv build` or the script's own method, then
   call `deploy_to_robot_mac.sh` with `-RobotHost 10.0.0.43`, the SSH key
   Ryan places on the GX10, and `-SkipEnv`; then write the merged `.env`
   yourself: the pulled file, with overrides from `body/env/overrides.env`
   (tracked, no secrets; this task's content is `REACHYD_URL` and
   `CORTEX_WS_URL` pointing at the GX10's brain and gateway ports) applied
   as key replacements, comments preserved, unknown keys left alone. Show
   the diff, ask for confirmation unless `--yes`, then `scp` it into place
   and restart the app the way the script does. Record the wheel version,
   the commit, and the merged file's masked diff in `bench/09/`.
4. **`make robot-rollback`**: reinstall the previous wheel and restore the
   previous `.env` from history. Test it once.
5. Dry-run mode for both, printing every command. Windows: a short
   `body/deploy/README.md` section saying the `.bat` performs the same
   steps from `C:\Repos\RRRobot\robot` and that the pulled `.env` must be
   copied into that tree's `.env` first, since the `.bat` syncs from there.

Ryan's step for this part: an SSH key on the GX10 that `pollen@10.0.0.43`
accepts. The worker's permission settings do not allow generating keys or
editing SSH config; if the key is not there, Part A stops at dry-run and
records it.

## Part B: the STT unit and the brain unit

1. `deploy/stt-nemo-speech.service`: NeMo-Speech.cpp as task 04 ran it,
   model dir and revision pinned in `deploy/models.md` and `models.lock`,
   page-cache drop as `ExecStartPre` (task 07's rule for any further CUDA
   context), ordered after the TTS unit with a readiness barrier, logging
   to the state directory. Install, start, measure cold start, enable.
2. `deploy/brain.service` from task 08: install, start, enable, and record
   its cold start after the STT unit. The brain owns the store file; the
   header already says so.

## Part C: the voice gateway

A module inside the brain process, per `REWRITE-PLAN.md` 6.2, serving
`/v1/realtime` on the port the Pi's `CORTEX_WS_URL` will name.

1. **Protocol**: binary PCM16 16 kHz up, JSON control both ways, 24 kHz PCM
   down, the messages and fields in the contract including `error` with its
   four codes, `partial` cumulative, `final` with the diarization fields
   absent, `speaker`/`speaker_epoch` null. Two sockets as the Pi uses them.
   Every emitted frame validated against the schema in tests.
2. **STT adapter**: NeMo-Speech.cpp over the interface task 04's harness
   used, one session per socket, partials forwarded as they arrive.
3. **Turn end**: the six paths from `docs/rules/voice-gateway.md` with the
   constants the rules give, `VAD_MIN_SILENCE_S` at the documented 0.35,
   the 0.45 s minimum-turn guard, the 2.0 s and 12 s timers, the commit
   watchdog, Silero VAD on the up-path as the vote the rules describe. The
   learned EOU signal is not available in this runtime (task 04) and is
   left as a stub vote. The hallucination filter is off, as decided in
   6.2, with its interface present and its constants absent.
4. **TTS adapter**: the task 06 container's streaming endpoint, the
   `instruct` field carried from the reply's emotion tags through the one
   tag table the brain owns (6.1 rule), sentences cut on the first clause
   boundary for the first audio and on sentence boundaries after, 24 kHz
   PCM to the Pi with the `audio.start`, `audio.end`, `audio.cancelled`
   accounting the contract lists, `tts_cancel` honoured.
5. **Wiring**: a `final` becomes a `chat.send` into the run engine on the
   session the Pi bound; deltas from the run engine are cut and fed to the
   TTS adapter; the brain's `run_state` terminal ends the TTS stream.

Tests: `tests/contract/test_voice_protocol_v1.py` with the engines stubbed,
`tests/rules/test_turn_end.py` table-driven over the six paths with a fake
clock and a scripted partial stream.

## Part D: the robot talks

1. `make robot-pull-env`, then `make robot-deploy` with the overrides,
   with Ryan present or informed, since the robot will restart its app.
2. Confirm from the brain's logs that the Pi connected to `/robot` and the
   converge push went out, and from the gateway's logs that the STT socket
   opened.
3. Ryan speaks to the robot. Ten exchanges. The gateway records, per turn:
   end of speech (last audio chunk before the final), `final` time, run
   TTFT, first sentence complete, first audio sent, last audio sent; and
   the STT transcript. The brain's `runs` table has the rest.
4. Report end of speech to first audio p50 and p95 over the ten turns,
   against task 06's measured chain (about 0.7 s TTFT plus first sentence
   plus 0.35 s engine), and where the time went. Report any turn the Pi
   ended early or late by the six paths' own reasons.

If the SSH key is absent, Part D is recorded as blocked and Parts B and C
are still measured on the GX10 with the task 04 harness feeding recorded
speech into the gateway instead of the Pi.

## Acceptance

- Part A: both `make` targets work in dry-run; a real pull was made and
  its masked diff recorded; a real deploy was made if the key existed,
  with rollback tested once.
- Part B: both units installed, enabled, cold-start recorded.
- Part C: contract and rules tests pass; `make test` and `make lint` clean.
- Part D: ten spoken turns recorded with the table, or the block recorded
  and the harness-fed measurement in its place.
- The results file names every module with its line count.

## Ryan's parts

- The SSH private key that `pollen@10.0.0.43` accepts, placed on the GX10
  at `~/.ssh/reachy_robot` with `chmod 600`, or the GX10's own public key
  added to the robot's `authorized_keys`. The worker cannot do either.
- Be at the robot for Part D's deploy and speak the ten turns.
- The persona files from task 08's ask, when convenient.

## Out of scope

Body protocol v2, gateway-owned barge-in (Phase 5), diarization, the
mind and the ambient consumers, the console API, tools, and any change to
the engines beyond adding the STT unit. If something blocks a step, record
it and continue.
