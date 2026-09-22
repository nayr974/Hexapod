# Task66 GX1 recovery and integration handoff

These files prepare, but do not run, the next live window.  Engine recovery is
separate from Task66 measurement.  Both entries refuse an interactive shell and
require their exact independent systemd user service.

## Recovery command (prepared, not run)

Run after these GX1 recovery files are published at the tested production HEAD.
Recovery does not depend on the corrected GX2 audio runner.  The 300-second stop
timeout is retained from the previously qualified window: brain shutdown,
watchdog stop and child cleanup have already exceeded short generic service
timeouts, so reducing it would weaken restoration during the failure path.

```sh
record="/dev/shm/task66-recovery-$(date -u +%Y%m%dT%H%M%SZ)"
install -d -m 700 "$record"
systemd-run --user --unit=hexapod-d9d10-policy --collect \
  --service-type=exec --expand-environment=no \
  --property=KillMode=control-group \
  --property=RuntimeMaxSec=2100 \
  --property=TimeoutStopSec=300 \
  --property=MemoryMax=256M \
  --property="ExecStopPost=/home/ryan/Repos/Hexapod/.venv/bin/python /home/ryan/Repos/Hexapod/bench/66/gx10-1/recovery_supervisor.py --restore --record $record" \
  /home/ryan/Repos/Hexapod/.venv/bin/python \
  /home/ryan/Repos/Hexapod/bench/66/gx10-1/recovery_supervisor.py \
  --execute --expected-head PUBLISHED_TASK66_HEAD \
  --record "$record"
```

The 2026-09-22 closeout launch omitted the `install` line above. systemd
refused both `ExecStart` and `ExecStopPost` with status `209/STDOUT` because
the append target's parent did not exist. The supervisor never entered, the
container was never started or changed, and the no-retry boundary left this
corrected command for the next session rather than attempting another launch.

The supervisor verifies the exact stopped source/candidate/image, qualified
plan and source hashes, current health/pacing, quiet database/onset state,
clean production paths, stopped writers and installed/effective producer units
in the same execution.  It saves original producer states before stopping
them, makes the required stopped `unless-stopped` to stopped `no` transition,
then calls the qualified boot actor.  That actor launches the unchanged pinned
watchdog at 6/2/10 GiB, five samples and 30-second grace, and restores and reads
back `unless-stopped` only after readiness.  Actor failure or watcher loss
stops the engine; `finally` and `ExecStopPost` independently restore producers.
After producer restoration it makes one bounded private local model completion,
then verifies brain health and retained pacing, live voice/microphone state,
STT and TTS health, both established head-link sockets, and 600 consecutive
seconds of running identity/restart-policy/watchdog/memory health with repeated
brain, remote speech and head-link checks.  It records
only response length and finish state, never response text.

## Task66 window command (blocked on the corrected GX2 runner)

Substitute only the reviewed runner path and SHA.  The runner must implement
the documented two-phase CLI and progress/result contract; the supervisor
refuses the previous canned-text/simulated-hold harness.

```sh
window="/dev/shm/task66-live-$(date -u +%Y%m%dT%H%M%SZ)"
runner="/home/ryan/Repos/Hexapod/bench/66/gx10-2/REVIEWED_REAL_RUNNER.py"
runner_sha="REVIEWED_SHA256"
systemd-run --user --unit=hexapod-task66-window --collect \
  --service-type=exec --expand-environment=no \
  --property=KillMode=control-group \
  --property=RuntimeMaxSec=960 \
  --property=TimeoutStopSec=300 \
  --property=MemoryMax=768M \
  --property="ExecStopPost=/home/ryan/Repos/Hexapod/.venv/bin/python /home/ryan/Repos/Hexapod/bench/66/gx10-1/window_task66.py --restore --window $window" \
  /home/ryan/Repos/Hexapod/.venv/bin/python \
  /home/ryan/Repos/Hexapod/bench/66/gx10-1/window_task66.py \
  --execute --expected-head PUBLISHED_TASK66_HEAD \
  --runner "$runner" --expected-runner-sha "$runner_sha" --window "$window"
```

The runner must write progress before each dispatch, including cumulative
generation/tokenizer/TTS counts, active request start times, transport errors
and its `task66-*` private session IDs.  It must prove actual `VoiceSession`,
`RunEngine`, TTS and private production-path use in each phase summary.  The
supervisor enforces aggregate caps of 120/32/80, 60 seconds per request and 15
minutes total while watching engine identity, health/pacing, memory, foreign
database/onset activity, engine errors and the held perception producer.

Only a passing first phase permits the atomic one-key change to
`BRAIN_DECODE_PACING=off` and the brain restart.  Failure before final
post-change acceptance restores `first_clause_hold`; this rollback is also in
`ExecStopPost`.  Every other byte of the operator environment is preserved.
On success, `off` is committed and the original producer states are restored.

The precise remaining seam is the corrected GX2 runner path, SHA, CLI contract
and progress/result fields.  GX1 cannot qualify or publish the live command
until that artifact exists at the reviewed Task66 HEAD.
