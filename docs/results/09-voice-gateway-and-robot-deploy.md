# Task 09 results: the voice gateway, and deploying to the robot from the GX10

Brief: `docs/tasks/09-voice-gateway-and-robot-deploy.md`. Box `gx10-1` (DGX OS,
Ubuntu 24.04 arm64, NVIDIA GB10), 2026-09-06. Raw output, scripts and logs are
under `bench/09/`.

The parts below were written in parallel, each by the agent that did it.
**Append to your own section; do not rewrite someone else's.**

## Part A: deploy tooling

Written by the Part A agent, 2026-09-06, 04:36–05:00 UTC. Code under
`body/deploy/`, tracked configuration in `body/env/overrides.env`, raw output in
`bench/09/partA/`. No dependency was added and nothing was installed: all five
modules are standard library only, so the targets run on the box's `python3`
without `uv sync` having happened. A deploy has to work before and after the
workspace is built.

**Nothing was deployed to the robot.** The real deploy is Part D, with Ryan
present, because it restarts the robot's app. What ran for real here: the SSH
check, one read-only `.env` pull, one local wheel build, and the dry runs.

| Module | Lines | What it is |
|---|---|---|
| `body/deploy/_common.py` | 312 | paths, defaults, masking, `.env` parsing and merging, the `ssh`/`scp` command builders, the dry-run `Runner` |
| `body/deploy/robot_env.py` | 135 | `make robot-pull-env` |
| `body/deploy/robot_deploy.py` | 337 | `make robot-deploy` and `make robot-build-wheel` |
| `body/deploy/robot_rollback.py` | 155 | `make robot-rollback` |
| `body/deploy/masked_diff.py` | 52 | a unified diff that masks secret values *including in context lines* |
| `body/deploy/README.md` | 166 | usage, the flags table, the Windows section |
| `body/env/overrides.env` | 26 | tracked, no secrets: the two URLs this task changes |

`Makefile` gained `robot-pull-env`, `robot-deploy`, `robot-rollback` and
`robot-build-wheel` (plus a `PY`/`DEPLOY_DIR`/`RRROBOT_SSH_KEY`/`ROBOT_FLAGS`
block); `.gitignore` gained `body/env/robot.env`, `body/env/merged.env`,
`body/env/history/` and `body/env/wheels/`.

**Lint** (`bench/09/partA/08-lint.txt`): `uv run ruff check body/deploy/` is
**All checks passed!**. Ruff's `extend-exclude` in `pyproject.toml` never
covered `body/`, so `body/deploy/` was already in scope and no config change
was needed. The whole-tree `make lint` at 04:50:08Z reports 2 findings, both in
`brain/src/brain/gateway_voice/` (`turn_end.py:376` UP031, `vad.py:193` E501) —
Part C's tree, which landed while this was being written. Part A neither
touched nor fixed it; that belongs to Part C's own acceptance.

### A.0 SSH check

Verbatim in `bench/09/partA/00-ssh-check.txt`. The first attempt, exactly as
the brief specifies it, **failed**:

```
$ ssh -o BatchMode=yes -o ConnectTimeout=15 -i ~/.ssh/id_ed25519 pollen@10.0.0.43 whoami
Host key verification failed.
exit=255
```

The cause is not authentication. `10.0.0.43` was absent from
`~/.ssh/known_hosts` — three entries, none of them the robot — and there is no
`~/.ssh/config` on this box at all. Trust-on-first-use had never happened from
the GX10, because the key was appended to the robot's `authorized_keys` from
the planning box, not from here. The host key was recorded and then accepted:

```
$ ssh-keyscan -t ed25519 10.0.0.43 | ssh-keygen -lf -
256 SHA256:AJbYmXN/ArsJUzM3Qkowvaxx8x/Acqb7/YeGrsveyJM 10.0.0.43 (ED25519)

$ ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new -i ~/.ssh/id_ed25519 pollen@10.0.0.43 whoami
Warning: Permanently added '10.0.0.43' (ED25519) to the list of known hosts.
pollen
exit=0
```

**SSH works.** No key was generated and no ssh config was written; the only
change is one `known_hosts` line, which is what `accept-new` means and what
`deploy_to_robot_mac.sh:114` itself passes on every connection. The fingerprint
above is recorded so Ryan can confirm it is the robot's.

Read-only facts collected over that connection, for Part D:

| | |
|---|---|
| Robot | `reachy-mini`, Debian 13 (trixie), Linux `6.12.62+rpt-rpi-v8` aarch64 |
| Apps venv | `/venvs/apps_venv`, resolving to `/venvs/apps_venv/lib/python3.12` |
| The file the app reads | `/venvs/apps_venv/lib/python3.12/.env`, 12771 bytes, mode `600`, 39 keys, last written 2026-07-12 |
| Installed app | `rrrobot` **0.2.556** |
| `sudo -n -l` | `(ALL) NOPASSWD: ALL` — so the script's `setcap` and `systemctl restart` will both succeed, unlike the failure modes its comments warn about |
| `reachy-mini-daemon` | `active`, `enabled` |
| `getcap` on the venv python | `…/uv/python/cpython-3.12.12-linux-aarch64-gnu/bin/python3.12 cap_sys_nice=eip` — already granted |
| EOU model on the robot | all three files present (`model_quantized.onnx`, `.opt.onnx`, `tokenizer.json`, ~325 MB) |

### A.1 Inventory: every side effect of the two scripts

`~/Repos/RRRobot/robot/deploy_to_robot_mac.sh` and `deploy_to_robot.bat` read at
commit **`fae7481`** ("remove headpet", 2026-07-10). Checked against the clone's
HEAD, **`eeebaf7`** (2026-07-15): `git diff fae7481 HEAD` over the five named
files touches **only `robot/pyproject.toml`**, and only its `version` line
(`0.2.542` → `0.2.556`). Both deploy scripts, `.env.sample` and the README
deploy section are byte-identical at the two commits, so every line number
below is valid at either.

Each side effect, its default, and the flag `body/deploy/robot_deploy.py` gives
it. **Every flag defaults to the script's own default**, so
`make robot-deploy` with no arguments reproduces `./deploy_to_robot_mac.sh`
exactly, less the two deliberate changes noted under the table.

| # | Side effect | `.sh` line | `.bat` line | Script default | Flag here |
|---|---|---|---|---|---|
| 1 | **Version bump.** `tools/bump_version.py` rewrites `version = "x.y.z"` in `robot/pyproject.toml` to `z+1` and prints it. Mutates RRRobot's working tree on **every** run. | 167-171 | 116-122 | always on, no flag | none — see note below |
| 2 | **Wheel build.** `rm -rf build/ dist/`, then `$PY -m pip wheel . --no-deps --wheel-dir dist/`. Newest `dist/rrrobot-*.whl` wins. | 164-181 | 112-135 | always on | `--python PATH` (exports `$PYTHON`, honoured at 125-126) |
| 3 | **Lint gate.** `compileall src/rrrobot`, then `pyflakes` filtered to `undefined name` / `referenced before assignment` / `redefinition of`. Installs pyflakes if missing. | 137-158 | *(absent)* | always on | none |
| 4 | **Wheel upload + install** into the apps venv, then `rm` the remote wheel. | 183-201 | 137-159 | `--force-reinstall --no-deps` | `--full-install` → `-FullInstall` (`--upgrade --upgrade-strategy only-if-needed --pre`), 188-195 |
| 5 | **Entry-point verify.** `entry_points(group="reachy_mini_apps")` must contain `rrrobot`; fatal if not. | 203-206 | 161-163 | always on | none (also re-run by `robot_rollback.py`) |
| 6 | **EOU model upload.** `~/.cache/livekit-eou/{model_quantized.onnx,tokenizer.json}` → `~/.cache/livekit-eou/` on the robot (~160 MB), only when the robot's copies are missing or zero-sized; then `pip install 'tokenizers>=0.15'`; then `model_quantized.onnx.opt.onnx` uploaded **unconditionally** if present locally (~150 MB) and its mtime stamped to match. | 208-261 | 165-238 | on | `--skip-eou` → `-SkipEou`; `--redeploy-eou` → `-RedeployEou` |
| 7 | **Motor PID patch.** `scp tools/patch_motor_pid.py` → `/tmp`, then `--discover --antenna-pid … --stewart-pid … --body-pid …` walks `/venvs` and `/opt` and rewrites every `reachy_mini` `hardware_config.yaml`. Idempotent; re-applied every deploy because `-FullInstall` overwrites the bundled YAML. | 263-283 | 240-289 | on; antenna `100,0,20`, stewart `300,0,0`, body `200,0,0` (63-65) | `--skip-antenna-pid` → `-SkipAntennaPid`; `--antenna-pid` / `--stewart-pid` / `--body-pid` |
| 8 | **`CAP_SYS_NICE` grant.** `sudo -n setcap cap_sys_nice=eip $(readlink -f <venv>/bin/python)`, for `MovementManager`'s `SCHED_RR` tick thread. Non-fatal on failure. | 285-308 | 291-343 | on | `--skip-cap` → `-SkipCap` |
| 9 | **Camera resolution override.** Four files (`daemon_main.py`, `daemon_launcher.sh`, `override.conf.template`, `install.sh`) staged in `/tmp`, then `bash /tmp/install_camera_override.sh <mode>` patches the daemon and restarts it *only if a file changed*. Fatal on failure. | 310-332 | 345-394 | on; `R2304x1296at30fps` (70) | `--skip-camera-override` → `-SkipCameraOverride`; `--camera-mode` |
| 10 | **Coral Edge-TPU runtime.** `tools/coral/install.sh` → `/tmp`, then `bash /tmp/install_coral.sh` installs libedgetpu + a `numpy<2` `coral-venv`. Idempotent, non-fatal. | 334-349 | 396-413 | on | `--skip-coral` → `-SkipCoral` |
| 11 | **`.env` sync.** Resolves `<apps_venv>/lib/python3.*` by remote glob, then `scp $REPO_ROOT/.env` over it and `chmod 600`. **This is the one that loses data** — see A.2. | 351-366 | 416-439 | on, when a repo `.env` exists | `-SkipEnv` passed **unconditionally**; the file is written by `robot_deploy.py` instead |
| 12 | **Daemon restart.** `sudo -n systemctl restart reachy-mini-daemon`, to clear accumulated daemon state and make the PID patch take effect. Non-fatal. | 368-381 | 443-463 | on | `-SkipDaemonRestart` passed **unconditionally**, then re-issued from here *after* the env write; `--skip-daemon-restart` drops it entirely |

Two rows above are not simple pass-throughs, and both are deliberate:

- **`-SkipEnv` is always passed** and the merged `.env` is written by this
  tooling. That is the point of Part A (A.2).
- **`-SkipDaemonRestart` is always passed, and the restart is then issued from
  `robot_deploy.py` after the env is in place.** The script restarts at line
  377, which is before this tooling would have written the new `.env`, and the
  app reads its env at startup. The restart is **moved, not dropped**: with
  default flags the daemon is still restarted exactly once per deploy.

Three further notes on the inventory:

- **The version bump (#1) has no flag because the script has none**, and it is
  a write to *RRRobot's* tree, not the robot's. `make robot-deploy` therefore
  leaves `~/Repos/RRRobot` dirty by one line. `make robot-build-wheel` exists
  precisely so a wheel can be built and recorded without that: it uses
  `uv build --wheel`, which does not bump. Confirmed clean before and after in
  `bench/09/partA/04-wheel-build.txt`.
- **Restarting the daemon is not restarting the app.** Both scripts end by
  saying to relaunch RRRobot from the Reachy Mini Control app; pip swaps files
  on disk but a running process keeps the old code in memory
  (`.sh:384`, `robot/README.md:223`). Part D must do this by hand.
- **`.bat` vs `.sh` differences that matter:** the `.bat` defaults
  `ROBOT_HOST` to `reachy-mini.local` (`.bat:35`) where the `.sh` defaults to
  `10.0.0.43` (`.sh:43`); the `.bat` has no `-SshKey` and no lint gate; and the
  `.bat` **requires** `%REPO_ROOT%\.venv\Scripts\python.exe` and exits without
  it (`.bat:101-105`) where the `.sh` falls back to `$PYTHON` then `python3`.

### A.2 `make robot-pull-env` — run for real

Read-only on the robot. `bench/09/partA/01-pull-env-dry-run.txt` (dry run) and
`bench/09/partA/02-pull-env-real.txt` (the real pull, 2026-09-06 04:41:10Z).

It resolves `<apps_venv>/lib/python3.x/.env` with the same remote glob the
script uses at line 360 (`ls -d /venvs/apps_venv/lib/python3.* | head -n1`,
unambiguous because the venv holds exactly one), which resolved to
**`/venvs/apps_venv/lib/python3.12/.env`**; `scp`s it to `body/env/robot.env`
(mode 600, gitignored) and `body/env/history/20260906T044110Z-pull.env`; diffs
against the previous pull; and compares key sets with `.env.sample`.
`robot-deploy` refuses outright when no pull exists —
`bench/09/partA/03-deploy-refuses-without-pull.txt`:

```
ERROR: no pull exists at /home/ryan/Repos/Hexapod/body/env/robot.env.
  Run `make robot-pull-env` first: a deploy must never write an .env
  that did not come off the robot (task 09 Part A.2).
```

**Masking.** Any key matching `KEY|TOKEN|SECRET|PASSWORD` renders as
`<masked:N chars>` — a length, and deliberately not a hash, since a short hash
of a low-entropy value is guessable and these strings land in a committed file.
Comparison runs on the real bytes, so "changed" is still reported; only the
rendering is masked. This was the first pull, so the diff is 39 additions:

| Key | Value |
|---|---|
| `AMBIENT_AUDIO_ENABLED` | `true` |
| `AMBIENT_WS_URL` | `ws://10.0.0.26:18801/v1/ambient` |
| `ASD_BINDER_ENABLED` | `true` |
| `ASD_BINDER_SHADOW` | `false` |
| `BEEP_VOLUME_SCALE` | `1.5` |
| `CHIRP_VOLUME_SCALE` | `0.5` |
| `COMMIT_GATE_MODE` | `shadow` |
| `CORTEX_AUTH_TOKEN` | `<masked:43 chars>` |
| `CORTEX_WS_URL` | `ws://10.0.0.26:18800/v1/realtime` |
| `ENABLE_BODY_CONTEXT_PROMPT` | `false` |
| `ENABLE_CAMERA` | `true` |
| `ENABLE_FACE_TRACKING` | `true` |
| `FACE_WIDE_SERVICE_TOKEN` | `<masked:48 chars>` |
| `FACE_WIDE_SERVICE_URL` | `http://10.0.0.6:18791/faces.json` |
| `HEAD_TRACKER_TYPE` | `coral` |
| `IDLE_REFRESH_ENABLED` | `true` |
| `LISTENING_HOLD_ENABLED` | `true` |
| `LOG_HTTPX_REQUESTS` | `false` |
| `MOTION_REACT_ENABLED` | `false` |
| `REACHYD_TOKEN` | `<masked:empty>` |
| `REACHYD_URL` | `ws://10.0.0.6:18792/robot` |
| `REFRESH_PERIOD_S` | `24` |
| `REFRESH_SLEW_DEG_PER_S` | `35` |
| `REFRESH_WEIGHT` | `0.85` |
| `REST_ENABLED` | `true` |
| `REST_PITCH_TARGET` | `-0.55` |
| `REST_TAU_MIN` | `5` |
| `ROBOT_NAME` | `Reacy` |
| `RRROBOT_OWN_CAMERA` | `1` |
| `SEMANTIC_ENDPOINTER_MODEL_PATH` | `/home/pollen/.cache/livekit-eou/model_quantized.onnx` |
| `SEMANTIC_ENDPOINTER_TOKENIZER_PATH` | `<masked:46 chars>` |
| `THINKING_VOLUME_SCALE` | `0.25` |
| `TOUCH_SHADOW` | `false` |
| `TRANSCRIBE_REQUIRE_FACE` | `true` |
| `TTS_INSTRUCTIONS_ENABLED` | `true` |
| `USE_SEMANTIC_ENDPOINTER` | `true` |
| `VAD_BEEP_VOLUME_SCALE` | `0.1` |
| `VOLUME_GATE_MODE` | `off` |
| `YUNET_NUM_THREADS` | `2` |

`SEMANTIC_ENDPOINTER_TOKENIZER_PATH` is masked because "TOKENIZER" contains
"TOKEN". It is a filesystem path, not a secret — a false positive, left in
place: over-masking a path costs nothing, and loosening the rule to fix it
could one day cost a token. Its sibling `SEMANTIC_ENDPOINTER_MODEL_PATH` shows
in full, so the directory is on the record anyway.

**Key-set comparison with `robot/.env.sample`** (key names only, from both
files; the sample documents 72 keys counting the commented-out defaults).

*Set on the robot but **not documented** in `.env.sample` — 18:*
`AMBIENT_AUDIO_ENABLED`, `AMBIENT_WS_URL`, `ASD_BINDER_ENABLED`,
`ASD_BINDER_SHADOW`, `CHIRP_VOLUME_SCALE`, `COMMIT_GATE_MODE`,
`IDLE_REFRESH_ENABLED`, `LISTENING_HOLD_ENABLED`, `MOTION_REACT_ENABLED`,
`REFRESH_PERIOD_S`, `REFRESH_SLEW_DEG_PER_S`, `REFRESH_WEIGHT`, `REST_ENABLED`,
`REST_PITCH_TARGET`, `REST_TAU_MIN`, `THINKING_VOLUME_SCALE`, `TOUCH_SHADOW`,
`TTS_INSTRUCTIONS_ENABLED`.

These are live settings the sample never caught up with — an ambient audio
socket, the ASD binder, the commit gate, the idle-refresh and rest posture
loops, three volume scales. The sample is behind the robot, which is exactly
the drift the pull exists to catch. **Point 1 for Ryan.**

*Documented in `.env.sample` but **not set** on the robot — 51:* every
`HALL_FILTER_*` (7), every `VAD_*` tuning knob (11), every `CORAL_*` (6), every
`RRROBOT_DIAG_*` (4), `VOLUME_GATE_{PRESENT,ABSENT}_PEAK`,
`VOLUME_GATE_FACE_DECAY_S`, `REACHY_ENABLE_LORES`, `REACHY_ENABLE_HW_JPEG`,
`REACHY_CAMERA_MODE`, `REACHY_MINI_CUSTOM_PROFILE`, `USE_CORTEX_STT`,
`USE_CORTEX_TTS`, `SEMANTIC_ENDPOINTER_THRESHOLD`, `F3_EARLY_COMMIT_ENABLE`,
`F3_STABILITY_PARTIALS`, `FACE_WIDE_POLL_HZ`, `TRANSCRIBE_FACE_DECAY_S`,
`RRROBOT_AUDIO_RT_PRIORITY`, `RRROBOT_DEBUG_API_PORT`,
`RRROBOT_ECHO_FRESHNESS_S`, `RRROBOT_MIN_BARGE_IN_SPEECH_RUN_S`,
`RYAN_MIC_GAIN`, `ENABLE_LOCAL_VISION`, `LOCAL_VISION_MODEL`, `VISION_DEVICE`,
`VISION_ACQUIRE_THROTTLE_HZ`, `HF_HOME`. All are optional in the sample and all
run at their built-in defaults; nothing here is a fault. Full list in
`bench/09/partA/02-pull-env-real.txt`.

### A.3 `make robot-deploy` — dry run only

`bench/09/partA/05-deploy-dry-run.txt`. The real deploy is Part D.

**The wheel, built for real** (`bench/09/partA/04-wheel-build.txt`,
`make robot-build-wheel`, local only — the robot was never contacted):

| | |
|---|---|
| Method | `uv build --wheel --out-dir body/env/wheels ~/Repos/RRRobot/robot`, uv **0.12.9** |
| Commit | `eeebaf7a264073e481499570624b155f3f9b9a63` (RRRobot HEAD, clean before **and after**) |
| Version | `0.2.556` |
| Filename | `rrrobot-0.2.556-py3-none-any.whl` |
| sha256 | `8501f89c6d6ce4cb8c1df27843cda06a3e285b0974dbce1003606d2d4b0e6d61` |
| Bytes | 3 241 557 |

That version equals what is installed on the robot right now (`pip show
rrrobot` → 0.2.556), because HEAD's `pyproject.toml` carries the version the
last real deploy bumped it to.

`uv build` is **not** what a deploy uses. A deploy takes the wheel
`deploy_to_robot_mac.sh` builds itself (#2 in the inventory, `pip wheel
--no-deps`), so the recorded artifact and the installed artifact cannot drift;
`robot_deploy.py` then copies that wheel out of `<RRRobot>/dist` into
`body/env/wheels/` and prunes to the last two. `uv build` is used only by
`robot-build-wheel`, whose whole reason to exist is producing a recordable
wheel **without** the patch-version bump (#1) dirtying RRRobot's tree.

**The dry run**, `make robot-deploy DRY=1`, prints every command and runs none.
The script invocation it would issue:

```
/home/ryan/Repos/RRRobot/robot/deploy_to_robot_mac.sh \
  -RobotHost 10.0.0.43 -RobotUser pollen -AppsVenv /venvs/apps_venv \
  -SshKey /home/ryan/.ssh/id_ed25519 -SkipEnv -SkipDaemonRestart \
  -AntennaPid 100,0,20 -StewartPid 300,0,0 -BodyPid 200,0,0 \
  -CameraMode R2304x1296at30fps
```

— every inventory value at the script's own default, plus the two flags
explained in A.1. Then, after the wheel store is stocked, the merge, the masked
diff, the confirmation prompt (skipped with `--yes` / `YES=1`), and:

```
scp  … body/env/merged.env  pollen@10.0.0.43:/venvs/apps_venv/lib/python3.12/.env
ssh  … 'chmod 600 /venvs/apps_venv/lib/python3.12/.env'
ssh  … 'sudo -n systemctl restart reachy-mini-daemon'
```

Under `--dry-run` the read-only remote lookups **do** run — resolving
`python3.x` under the apps venv is what lets a dry run print the true `scp`
path — and are labelled `read-only $` rather than `DRY-RUN $`.

**The merge.** `body/env/overrides.env` (tracked, 26 lines, no secrets) is
applied to the pulled file as line-level key replacements. Both keys already
existed as active lines, so both were rewritten in place at their original
line numbers, and the file is 232 lines before and after:

```
    replaced in place: REACHYD_URL (line 14)
    replaced in place: CORTEX_WS_URL (line 221)

==> Masked diff: the robot's live .env -> what would be written
  ~ CORTEX_WS_URL: 'ws://10.0.0.26:18800/v1/realtime' -> 'ws://10.0.0.44:18800/v1/realtime'
  ~ REACHYD_URL: 'ws://10.0.0.6:18792/robot' -> 'ws://10.0.0.44:18792/robot'
```

`10.0.0.44` is this box, `gx10-1`, on `wlP9s9`. The unified diff of the two
files is in `bench/09/partA/06-merged-env-masked-diff.txt` and confirms two
changed lines and nothing else — every comment, blank line, section banner and
unmentioned key byte-identical.

That file was produced by `body/deploy/masked_diff.py`, not by `diff(1)`. A
plain `diff -u` was run first and **discarded**: its three lines of context
printed `CORTEX_AUTH_TOKEN` in full, because that key sits on the line directly
below `CORTEX_WS_URL` in the robot's file. The masking rule covers context
lines too, so the helper masks before it diffs. The discarded file was deleted
and the tree grepped to confirm the value survives nowhere under `bench/`,
`docs/`, `body/deploy/`, the `Makefile` or `.gitignore`.

**Where the two override URLs come from.**

- `REACHYD_URL=ws://10.0.0.44:18792/robot`. Port from
  `brain/src/brain/app.py:48` (`DEFAULT_PORT = 18792`), which task 08's note 6
  fixed from the contract: the Pi's own `REACHYD_URL` default is
  `ws://localhost:18792/robot`. Path `/robot` per
  `docs/contracts/body-protocol-v1.md` and `brain/src/brain/body/server.py`.
  Solid.
- `CORTEX_WS_URL=ws://10.0.0.44:18800/v1/realtime`. Path and port from
  `docs/contracts/voice-protocol-v1.md` §1 ("Path | `WS /v1/realtime`";
  "Port | `PORT`, default `18800`"). **Provisional — Point 2 for Ryan.** Part C
  builds the gateway as a module *inside the brain process*
  (`REWRITE-PLAN.md` 6.2), and had not landed when this was written
  (`brain/src/brain/` has no `gateway_voice/`, and nothing in `brain/` or
  `deploy/` mentions 18800). It may end up sharing the brain's 18792 rather
  than binding 18800. **Part D must reconcile this line against the port Part C
  records before the real deploy.** The prompt prints the diff, so a mismatch
  is visible at the confirmation.

### A.4 `make robot-rollback` — dry run only

`bench/09/partA/07-rollback-dry-run.txt`. Two halves, either runnable alone
(`--wheel-only`, `--env-only`):

- **wheel** — `scp` the second-newest wheel in `body/env/wheels/` (the store
  keeps two), `pip install --force-reinstall --no-deps`, exactly the flags the
  fast-redeploy path uses (`.sh:194`), then re-run the script's own entry-point
  verification verbatim (`.sh:204-206`).
- **env** — `scp` the second-newest file in `body/env/history/` back to
  `<apps_venv>/lib/python3.x/.env` and `chmod 600`, then restart the daemon.

"Second newest" in both stores, because the newest is what is on the robot now:
`robot-deploy` appends its wheel to the store and its merged file to the
history as `<UTC>-deploy.env` (pulls are `<UTC>-pull.env`). With one wheel and
one history entry on record it refuses rather than invent a previous state:

```
ERROR: only 1 wheels on record; there is nothing to roll back to.
Deploy at least twice, or name one with the explicit flag.
```

Naming both artifacts explicitly (`--wheel`, `--env`) prints the full command
list; that output is in the same bench file.

Nothing about the motor PID patch, the `CAP_SYS_NICE` grant, the camera
override or the Coral runtime is rolled back. All four are idempotent
re-applications of a fixed configuration rather than versioned artifacts, so
there is no previous state to restore.

**The real rollback test is deferred to Part D**, with Ryan present, since it
needs two real deploys to have a previous wheel and a previous `.env`, and both
halves restart the robot's app. The brief's "Test it once" is therefore *not*
satisfied by Part A. **Point 3 for Ryan.**

> **CLOSED, and it did not need Ryan present.** The real rollback ran at
> 07:26:49Z and the roll-forward at 07:32:50Z on 2026-09-06 — **after** Part
> D's nine spoken turns, not before them — under Ryan's standing rule of
> 2026-09-06 (*"the app can restart as needed, there are no users to
> consider"*). The whole record is **A.6 point 5** below, from
> `bench/09/partD/05-rollback.txt` and `06-rollforward.txt`. The brief's
> "Test it once" is satisfied.

### A.5 What the deploy will do to this box's Python

The `.sh` resolves its build interpreter at 125-131: `$PYTHON`, else
`<RRRobot>/.venv/bin/python`, else `python3` on `PATH`. On `gx10-1` there is no
`~/Repos/RRRobot/robot/.venv`, so it lands on the **system** `python3` (3.12.3,
pip 24.0, wheel 0.42.0). That is safe on both counts CLAUDE.md cares about:

- `pip wheel --no-deps` builds in pip's own isolated environment and installs
  nothing into the system Python; it only writes the wheel to `dist/`.
- The lint gate's `pip install --quiet pyflakes` (line 146-147) is **refused**
  by PEP 668 — `/usr/lib/python3.12/EXTERNALLY-MANAGED` exists, verified with
  `pip install --dry-run` — and the error is swallowed by the line's `|| true`.
  So the gate degrades to `compileall` only, and prints so.

`robot_deploy.py --python PATH` exports `$PYTHON` for anyone who wants the full
undefined-name gate from a venv that has pip. Left unset by default so the
script's own resolution is what runs.

One more consequence of that resolution: **the GX10 has no
`~/.cache/livekit-eou`**, so inventory item #6 will print "No local EOU model
at /home/ryan/.cache/livekit-eou, skipping" and upload nothing. The robot
already has all three EOU files (A.0), and `USE_SEMANTIC_ENDPOINTER=true` in
its live env, so the semantic end-of-turn detector keeps working. Deploying
from the GX10 does not disturb it. The Windows box, which does have the cache,
would also skip the upload because the size check passes.

There is also no `.env` in `~/Repos/RRRobot/robot`, so even without `-SkipEnv`
the script would have skipped the sync. `-SkipEnv` is passed regardless, so
this is luck, not the mechanism.

### A.6 Points for Ryan

1. **`.env.sample` is 18 keys behind the robot** (A.2). The undocumented keys
   are all live features — the ambient socket, the ASD binder, the commit gate,
   idle refresh, rest posture. Worth a pass through `robot/.env.sample` in
   RRRobot, though nothing here is blocked by it.
2. **The gateway port in `body/env/overrides.env` is provisional** (A.3).
   `CORTEX_WS_URL` uses the contract's 18800; Part C may serve `/v1/realtime`
   on the brain's 18792 instead. Reconcile before Part D's deploy.
3. **`CORTEX_AUTH_TOKEN` is set on the robot** (43 characters), and the comment
   next to it in the robot's own file says it "MUST match the gateway
   `AUTH_TOKEN`". The new gateway must be given that same value or the Pi is
   closed with code 4401 before `accept()`
   (`docs/contracts/voice-protocol-v1.md` §1). The value is in
   `body/env/robot.env`, gitignored, and appears nowhere in this repo's
   tracked files. `REACHYD_TOKEN` is empty, so the brain socket needs no auth
   header — which matches task 08's brain.
4. **`AMBIENT_WS_URL` still points at the old host** —
   `ws://10.0.0.26:18801/v1/ambient` — and `AMBIENT_AUDIO_ENABLED=true`. The
   overrides deliberately do not touch it (the ambient consumers are out of
   scope for task 09), so after the deploy the robot will keep trying to reach
   a socket the GX10 does not serve. Expect reconnect noise in the Pi's log
   during Part D. Say the word and it becomes a third override, or an explicit
   `AMBIENT_AUDIO_ENABLED=false`.
5. **CLOSED. The real deploy and the real rollback both ran in Part D.** The
   deploy is `bench/09/partD/02-deploy.txt` (06:16Z). The rollback was tested
   in both directions on **2026-09-06**, `bench/09/partD/05-rollback.txt` and
   `06-rollforward.txt`; this point's worry — "neither is undoable from the
   GX10 alone if the app fails to come back" — was the thing under test, and
   the answer is that it *is* undoable from the GX10 alone, in about a minute,
   as long as the app is started again explicitly.

   **The standing rule that replaced "with Ryan present".** Ryan, 2026-09-06:

   > the app can restart as needed, there are no users to consider

   So no target needs coordinating before it takes the robot's app down, and
   `YES=1` is the normal way to run them. The same rule is now in
   `body/deploy/README.md` under "Restarts".

   **What the rollback restored.** `make robot-rollback YES=1`, 07:26:49Z,
   16 s, exit 0. Both halves: the wheel `rrrobot-0.2.557-py3-none-any.whl`
   (over the 0.2.558 that was installed) and the .env
   `body/env/history/20260906T061546Z-pull.env` — the robot's own pre-Hexapod
   file. Its masked diff, printed before anything was written, is the exact
   inverse of the deploy's three overrides:

   ```
   ~ AMBIENT_AUDIO_ENABLED: 'false' -> 'true'
   ~ CORTEX_WS_URL: 'ws://10.0.0.42:18800/v1/realtime' -> 'ws://10.0.0.26:18800/v1/realtime'
   ~ REACHYD_URL:   'ws://10.0.0.42:18792/robot'       -> 'ws://10.0.0.6:18792/robot'
   ```

   The wheel half is a version string, not a code rollback: `body/env/wheels/`
   held 0.2.557 and 0.2.558, both built from RRRobot commit `eeebaf7`, and
   0.2.556 (also `eeebaf7`) had been pruned by the accidental second deploy.
   **The store holds no genuinely earlier code**, and if one is ever needed
   the honest move is `ARGS=--env-only` plus a note saying the wheel could not
   be rolled back. Recorded rather than papered over.

   **"It connects wherever that .env points" — what that meant in practice.**
   Sharper than expected, because the two rolled-back URLs point at two
   *different* hosts and they behaved differently:

   - `REACHYD_URL=ws://10.0.0.6:18792/robot` — **10.0.0.6 is up and serving
     `/robot`.** The Pi opened the body socket to it and logged
     `BrainTransport connected` / `Brain (reachyd) connected` 7 s after
     launch. The rollback did not merely disconnect the robot; for ~90 s it
     handed the robot's body to a *different brain on this LAN*, with no
     credential asked for on either end (Part D FINDING 2: `/robot` has no
     token). A stale `.env` silently re-homes the robot.
   - `CORTEX_WS_URL=ws://10.0.0.26:18800/v1/realtime` — the Mac mini, not on
     the LAN (`ping` 0/2). `websockets`' 10 s `open_timeout` fired,
     `rrrobot.ipc` retried the audio subprocess 4 times, and the app exited 1
     with, verbatim: `RuntimeError: Audio subprocess error before ready:
     TimeoutError: timed out during opening handshake` — the same failure the
     app was in *before* Part D's deploy (§3c of `02-deploy.txt`).

   `current-app-status` read `running` (error `null`) at +10 s and +60 s from
   the start-app POST and `error` at +150 s. **Its `error` field is a stderr
   *tail*, so it carried the teardown noise (leaked semaphores, the
   `_CalibCamera.__del__` bug) and not the cause** — do not diagnose from it;
   the Pi's journal is the source of truth. Throughout, `ss -tn` on the GX10
   showed **no** connection from 10.0.0.43 on 18792 or 18800, and the brain
   logged `robot robot-952a2aa1 disconnected from session reachy` at
   07:26:59Z with nothing after it.

   **Rolling forward.** `make robot-deploy YES=1`, 07:32:50Z, 19 s, exit 0.
   It cannot reinstall a stored wheel — it drives `deploy_to_robot_mac.sh`,
   which bumps and builds — so it installed a **freshly built 0.2.559**
   (`e54d3015cdb0a6b3fe7042cf9721c9c2592e83c634a4a9f9888be37bbbc1525a`, same
   commit `eeebaf7`), re-applied the same three overrides in place, and wrote
   an .env byte-identical to the 06:16Z one (`sha256 24c185aa…`). After the
   start-app POST the brain logged `robot robot-b166bae8 connected to session
   reachy` (07:33:30Z), `voice: socket open on session reachy (drive=False,
   vad=True)` and `voice: STT session 12 open on
   ws://127.0.0.1:18801/v1/realtime` (both 07:33:51Z), and `ss -tn` showed
   10.0.0.43 on **both** 18792 and 18800 at +30, +60, +90 and +150 s with the
   app `running` and its error `null`.

   **Timings.** Rollback start → the app's own exit on the old `.env`:
   **2 min 22 s** (→ `error` in the daemon at 2 min 37 s). Roll-forward start
   → both sockets reconnected: **61 s**. Total disconnection 6 min 52 s, most
   of it this session deliberately watching the failed state.

   **Code change.** `robot_rollback.py` already had `--yes`; it had no
   start-app step and ended with the app down, because the daemon restart
   takes the app with it and no auto-start app is configured. It now POSTs
   `/api/apps/start-app/rrrobot` after the restart (`--skip-start-app` opts
   out). That step found a bug on its first real run: it fires ~1 s after
   `systemctl restart` returns and the daemon's HTTP server needs ~12 s, so it
   returned `HTTP 000`. Left unfixed and recorded — **`make robot-rollback`
   cannot yet be trusted to leave the app running; check
   `current-app-status` afterwards and re-POST if it is `null`.**
   `robot_deploy.py` still has no start-app step at all.
6. **`known_hosts` gained one line** for `10.0.0.43`, fingerprint
   `SHA256:AJbYmXN/ArsJUzM3Qkowvaxx8x/Acqb7/YeGrsveyJM` (A.0). Confirm it is
   the robot's if you want the trust-on-first-use closed properly.

## Part B: the STT unit and the brain unit

Box `gx10-1`, **2026-09-06 04:39–04:55 UTC**, no `sudo`. Tier A, Tier B and the
TTS container were up throughout and **not touched**: no tier fraction, no
engine flag, no `--gpu-memory-utilization`, no model revision of theirs was
changed. Every transcript below was produced by `bench/09/partB/rec.sh` (task
07 Part A's recorder: the `$ …` line is the command, `--- … ---` is when it
started, `[exit N]` is its status) and every timing by
`bench/09/partB/wait_health.sh`, 1 Hz from a single `t0` — the same instrument
task 07 used on the three engine units.

**Headline: both units are installed, started, enabled and running, and the
STT engine is a SERVER, not a library.** The chain is now five deep and the
whole of it answers.

### B.0 What was added or changed, with its record

| file | what | diff |
|---|---|---|
| `deploy/stt-nemo-speech.service` | **new**, 456 lines. `nemo-speech serve` on `127.0.0.1:18801` | full text as tested: `bench/09/partB/unit-diffs/stt-nemo-speech.service.as-tested` |
| `deploy/brain.service` | DRAFT → **TESTED**; second readiness barrier on `:18801`; `After=` gains `stt-nemo-speech.service`; `TimeoutStartSec` 660 → 1260; `EnvironmentFile` moved out of the repository | `bench/09/partB/unit-diffs/brain.task09-partB.diff` (185 lines) |
| `deploy/check-models.sh` | gains `--label PREFIX` so a unit can check only its own rows | `bench/09/partB/unit-diffs/check-models.add-label.diff` (81 lines) |
| `deploy/models.md` | rows **4**, **4b**, **4c** and their note; three manifest entries; the start-order line | `bench/09/partB/unit-diffs/models.md.stt-rows.diff` (176 lines) |
| `deploy/models.lock` | regenerated: 49 → **69** files, 35.40 → **36.80 GiB** | `bench/09/partB/unit-diffs/models.lock.regenerated.diff` (51 lines) |
| `.gitignore`, `deploy/brain.env.example` | `deploy/brain.env` ignored; the example says to copy to `~/.config/hexapod/` | `bench/09/partB/unit-diffs/gitignore-and-env-example.diff` (57 lines) |
| `bench/09/partB/ws_probe.py` (115 lines), `ws_two_turns.py` (76) | the WebSocket instruments | — |
| `bench/09/partB/cold-start-stt.sh` (61 lines) | the cold-start driver, derived from task 07's `cold-start-run4.sh` | — |
| `bench/09/partB/STT-GATEWAY-HANDOFF.md` (181 lines) | the Part C handoff: how the gateway talks to the STT unit | — |

No file under `bench/01`–`bench/07` and no earlier results file was touched
(`box-final.txt`, last block).

### B.1 The form of the STT unit, and why

**Task 04 said this engine had no server. It has one.**
`bench/04/engines/nemo_speech/BUILD.md` §6 lists "No `serve` / websocket path"
among the things that task did not do, and §5 records the C ABI
(`lib/libnemo_speech_asr_c.so.1`) as the route it used instead. Asked directly,
the binary on this box says otherwise:

```
$ bin/nemo-speech doctor
Features: asr backend_cuda diarization http integrated_vad model_pull
          punctuation realtime_websocket speech_translation translation tts

$ bin/nemo-speech serve --help
Start the local speech HTTP API and browser playground. …
          Realtime ASR: WebSocket /v1/realtime
```

It was exercised before anything was written down. Hand-started on :18801 with
the pinned English gguf, it reached `/health` 200 in under five seconds,
reported `{"capabilities":["asr"],"device":"cuda:0","ready":true}`, and
transcribed a 10.55 s LibriSpeech clip fed over the WebSocket at real time,
byte-perfect (`10-smoke-serve.txt`, `11-ws-probe.txt`). Stopped with SIGTERM it
logged `serve session finished`, released :18801 and gave back its 1,134 MiB
within four seconds.

So the unit is a server unit. The reason to prefer that over an in-process
library, now that both work, is **one CUDA context, owned by systemd**. Task 04
Finding 6 and task 07 Part A price a context on this layout at +0.03–0.07 s of
interactive TTFT and — the part that actually hurts — make context *creation*
the thing that fails when the page cache is high. A gateway that `dlopen()`s
the C ABI inside `brain.service` would create that context on every brain
restart, with no page-cache drop in front of it and no readiness barrier behind
it. This unit puts the drop and the barrier where they belong, and the brain
restarts for free.

**What that costs, measured rather than assumed** (details in B.5):

| | server (this unit) | in-process C ABI (task 04 §5.1) |
|---|---|---|
| final after end of speech | **0.015 s** | 0.010–0.015 s |
| partial cadence | one event per 80 ms push | one per 80 ms push |
| partials | **incremental fragments** | cumulative hypothesis |
| device memory | 1,094 MiB | 1,096 MiB |
| `force_endpoint` | not exposed | bound, unused |

Two of those need care from Part C and both are in
`bench/09/partB/STT-GATEWAY-HANDOFF.md` and the unit's own header: the
incremental partials, and the fact that the 0.015 s only holds with batching
off.

**The port is 18801.** Nothing in `docs/contracts/` names an STT port. :18800
is the *Pi's* — `CORTEX_WS_URL` defaults to `ws://<host>:18800/v1/realtime`
(`robot/src/rrrobot/config.py:28`, quoted in
`docs/results/07-phase2-box-kickoff.md`) and Part C's gateway serves that —
:18792 is the brain's `/robot`, so the engine takes the next port up and the
two stay one digit apart in every log. Note that **both** the gateway and the
engine serve a path called `/v1/realtime`; they are different protocols on
different ports.

### B.2 What the unit runs

```
nemo-speech serve
    --host 127.0.0.1
    --port 18801
    --no-ui
    --asr-model /home/ryan/build/nemo-speech/models/nvidia/nemotron-speech-streaming-en-0.6b/ebe59e5a817142986528bbbee5dba8db7b38ed50/nemotron-speech-streaming-en-0.6b.q8_0.gguf
    --device cuda:0
    --asr.batching.enabled=false
```

Four `ExecStartPre` lines, in this order and for these reasons:

1. `mkdir -p %h/.local/state/hexapod/log` — systemd opens the stdout file
   *before* the first Exec line, so this cannot create its own log directory
   (task 07 measured `status=209/STDOUT` when it was missing); it is a
   statement of the dependency, not a guard.
2. `deploy/check-models.sh --quiet --label stt-` — the analogue of the TTS
   unit's image-id pin. 20 lock lines, size-only, **0.03 s**. The `--label`
   option was added for this: a missing Tier A weight must not stop the
   microphone, and a swapped STT checkpoint must.
3. the readiness barrier on the TTS engine, `:8013/health`, written exactly as
   `tts-qwen3-vc.service`'s barrier on Tier B (`-m 2`, one probe a second, 600
   tries, nothing depending on `$i` surviving systemd's expansion, timeout =
   refusal to start).
4. **the page-cache drop, last on purpose**, `deploy/drop-pagecache.py` over
   the HF hub blob store *and* `/home/ryan/build/nemo-speech/models` (so a
   restart also drops the gguf it read last time), `-` prefixed so a failed
   drop cannot stop the engine.

`asr.endpointing.enable` is the tarball's default (false) and nothing on the
line changes it — see B.6. Everything else is a default: streaming
`chunk_size 0.16` / `rnnt_right_context 1` (the `left=70 center=1 right=1
attention=72 step=160ms` the engine logs, which is what task 04 measured),
greedy decoder, no VAD, no PnC, no ITN, no diarizer, `--threads 4`.

`systemd-analyze --user verify` is silent on both new units
(`17-units-install.txt`, `25-reinstall.txt`).

### B.3 Cold start of the STT unit

`bash bench/09/partB/cold-start-stt.sh` → `20-cold-start-stt.txt`,
`20-memfree-stt.tsv`. Tier A, Tier B and the TTS container up; this is a fourth
unit joining a live chain, not a chain cold start.

```
stt: /health 200 on :18801 at 2026-09-06T04:51:35+00:00, t+2 s from t0
```

| run | from | to `/health` 200 | record |
|---|---|---:|---|
| first start ever, chain live | `systemctl --user start` | **2 s** | `20-cold-start-stt.txt` |
| stop → start, chain live | `systemctl --user start` | **2 s** | `22-unit-ws-and-restart.txt` |

`NRestarts=0` on both. `systemctl --user stop` returned in under a second and
released the port and the device memory immediately. **Nothing in the unit had
to change to start it** — it reached `/health` 200 on the first attempt, with
no edit of any kind, the way Tier A and Tier B did in task 07 and the TTS unit
did not.

For scale, the other four units on the same instrument: Tier A 178–222 s, Tier
B ~100 s warm, the TTS container 34 s, the brain 1 s. `TimeoutStartSec=720`
(600 for the barrier + 120 for the engine) is a 60× margin on the engine.

**The page-cache drop was load-bearing on that first start, and the sampler
caught it.** `20-memfree-stt.tsv`, 1 Hz:

| time | MemFree | MemAvailable |
|---|---:|---:|
| 04:51:33 (the second before the drop) | **2.26 GiB** | 17.67 GiB |
| 04:51:34 (the second after) | **13.34 GiB** | 16.58 GiB |
| 04:51:35 (`/health` 200) | 13.08 GiB | 16.52 GiB |

The unit's own log records the same event from inside:

```
fadvise DONTNEED on 28 files, 68.4 GiB of file
MemFree  2.3 -> 14.9 GiB
Cached   15.8 -> 3.2 GiB
```

2.26 GiB is **inside** the band where task 07 Part A watched the TTS container
die of `cuDevicePrimaryCtxRetain` OOM three times (1.06–1.51 GiB failed,
2.57 GiB succeeded), and `MemAvailable` never moved — task 04 Finding 6 and
`bench/05` §6 for the fourth time on this box: on GB10 CUDA's free figure
follows `MemFree`, and reclaimable page cache is not available to a new
context. The drop turned 68.4 GiB of clean cache into ~12.6 GiB of `MemFree` in
under a second and the context was created in that window.

**Memory cost.** 1,094 MiB on the device under systemd, on both starts, beside
Tier A 58,925 MiB, Tier B 22,292 MiB, TTS 6,017 MiB. Task 04 §5.4 measured
1,096 MiB for the same model through the C ABI, so the server costs the same to
two significant figures. Host RSS is below `free -h`'s resolution; `MemFree`
moved 13.60 → 14.93 GiB when the unit was stopped, which is the device
allocation coming back out of the unified pool.

Enabled at **04:53:05Z** (`23-enable-stt.txt`), symlink in
`~/.config/systemd/user/default.target.wants/`. Linger is on. As with the other
four, that the chain comes up from an actual **boot** is still untested; every
start ever measured on this box is a `systemctl --user start`.

### B.4 The model manifest

`deploy/models.md` gains three rows and `deploy/models.lock` twenty lines
(`14-gen-models-lock.txt`, `15-check-models.txt`).

| lock label | what | files | req |
|---|---|---:|---|
| `stt-en-stream` | `nvidia/nemotron-speech-streaming-en-0.6b` @ `ebe59e5a817142986528bbbee5dba8db7b38ed50`, `…q8_0.gguf`, 699,872,960 B, sha256 `d9a01898…03812d`, NVIDIA Open Model License | 1 | **req** |
| `stt-tdt-rescore` | `nvidia/parakeet-tdt-0.6b-v3` @ `541d1f99c6b0c3cd0b11a95167540bb8edefd82b`, `…q8_0.gguf`, 713,975,456 B, sha256 `e3880d0a…7f4d32e`, CC-BY-4.0 | 1 | opt |
| `stt-runtime` | the NeMo-Speech.cpp 0.1.0 prebuilt tree: `bin/nemo-speech` sha256 `82a7178c…95a11bbc`, the 16 bundled `.so` files, and `share/nemo-speech/model-index.json` sha256 `97c55287…48662d91` | 18 | **req** |

Every hash was computed on 2026-09-06 by `deploy/gen-models-lock.py`; the two
gguf hashes are the ones task 04 recorded and both **verified** unchanged, and
the 18 runtime hashes are new. The manifest block's cross-check ("every hash
the JSON calls *recorded* must also appear in the prose") passes: 33 sha256-
shaped strings in the prose, all found.

The STT entries are `files` entries with an **absolute root**, not `models`
entries, because NeMo-Speech.cpp is not a `transformers` process and has no HF
cache: `nemo-speech pull` writes
`$NEMO_SPEECH_MODEL_DIR/<org>/<name>/<revision>/<file>`, and the unit names
that path outright. The `.lock` and `.verified` markers `pull` leaves beside
the gguf are excluded by an explicit `include` list; so are the tree's 26
unversioned symlinks, 4 headers, 24 doc files, 12 licence files and 6 config
examples, none of which is executed.

```
$ deploy/check-models.sh
check-models: 69/69 files OK (size only), 36.80 GiB, 0.09 s
$ deploy/check-models.sh --label stt-
check-models: 20/20 files OK (size only), 1.40 GiB, 0.03 s, label=stt-*
$ deploy/check-models.sh --full --label stt-
check-models: 20/20 files OK (size + sha256), 1.40 GiB, 0.76 s, label=stt-*
$ deploy/check-models.sh --label nope-
check-models: FAIL: no line … has a label starting with 'nope-' …   [rc 1]
```

**Three things the manifest now says out loud.** (a) One `serve` process loads
exactly one ASR model (`--asr-model` is singular; the HTTP routes use "its one
loaded ASR model"), so **there is no TDT rescoring path in this unit** — the
TDT gguf is locked `opt` because it is on disk, pinned and measured, and a
rescorer would be a second instance on a second port and one more CUDA context.
(b) A third checkpoint, `nvidia/nemotron-3.5-asr-streaming-0.6b` @
`1c8deaecc64b91f034d73e08dd8b64625eb3395d`, is on the disk from task 04 as the
multilingual stand-in; its pin is recorded in the prose and it is deliberately
**not** locked, because Part E recommends the English checkpoint and nothing in
`deploy/` references it. (c) The licence cells for rows 4/4b/4c are filled —
NVIDIA Open Model License for the recogniser, CC-BY-4.0 for TDT, Apache-2.0 for
the runtime — unlike the two open items task 07 left for Tier A and Tier B.

### B.5 The gateway's interface to the STT unit

Recorded in full in **`bench/09/partB/STT-GATEWAY-HANDOFF.md`** and in the
unit's own header, because Part C is being written in parallel. The short form:

```
ws://127.0.0.1:18801/v1/realtime      (alias /v1/audio/transcriptions/realtime)
```

connect → `session.created` → *optionally one* `session.update` before the
first audio frame → **binary little-endian PCM16, mono, 16 kHz** (which is
exactly the Pi's up-path, so frames are relayed, not transcoded) →
`input_audio_buffer.commit` → the final. Partials are
`conversation.item.input_audio_transcription.delta`; the final is
`…transcription.completed`, and it comes **only in reply to `commit`** — the
same contract cortex's engine already had (`docs/rules/voice-gateway.md` §1).

Three findings the gateway must be built around.

1. **`delta` is incremental; the contract's `partial` is cumulative.** On the
   10.55 s clip: 122 delta events, roughly 35 with text, arriving as
   `'The' '' '' '' '' '' '' '' ' dull' '' ' light' … ' its' '' ' wid' '' 'en'
   '' 'ing' … ' tail'` — sub-word fragments that concatenate to the transcript.
   The adapter keeps a per-turn accumulator, appends every delta, and emits a
   `partial` **only when the accumulated string grew**; it resets on
   `.completed`. This is not tidiness: turn-end path 5's 2.0 s stall timer and
   path 2's grace cancel both re-arm on **word growth**, and 87 empty events
   would give them the wrong signal. Task 04's C-ABI adapter returned the
   *cumulative* hypothesis, so a port of `bench/04/adapters/nemo_speech.py`
   will get this wrong.
2. **No EOU vote at all** (B.6). `engine_eou` / `eou_hint` has no source in
   this runtime and stays the stub Part C.3 already calls for.
3. **One socket survives many turns**, so it is one STT socket per gateway
   session. `12-ws-two-turns.txt`: 5.82 s → commit → final in 0.010 s → keep
   feeding 11.64 s on the same socket → commit → final in 0.056 s, both
   transcripts clean, no reconnect.

**Latency to budget with** (`11-ws-probe.txt`, `22-unit-ws-and-restart.txt`;
real-time feed, 80 ms chunks, all five units up):

| | |
|---|---|
| partial lag behind the audio it covers | **p50 0.136 s, p95 0.138 s, max 0.141 s** (n = 122) |
| final after the last audio frame | **0.015 s** |
| final after `commit` | **0.015 s** |

The 0.136 s is the encoder's own step, not the socket — the engine logs
`step=160ms` with a cache-aware right context of 1. Task 04 §5.1 reported
partial latency ≈ 0 for the same model because the C ABI returns the interim
synchronously inside `feed()` and the harness stamped it there; it is the same
audio covered at the same instant, and it is not a regression.
`COMMIT_TIMEOUT_S = 3.0` (rules §2) has two orders of margin over 0.015 s;
keep it, it is for a wedged socket, not a slow engine.

**`--asr.batching.enabled=false` is the one non-default on the run line, and it
is worth 37 ms of every turn.** The tarball's `config/asr.example.yaml` says of
that key: *"nemo-speech serve default; disable to minimize single-request
latency"* (`max_batch_size 1024`, `max_queue_delay_us 5000`). This box serves
one robot and one stream. Same clip, same binary, same model, same real-time
feed, minutes apart (`13-batching-ab.txt` against `11-ws-probe.txt`):

| batching | final after end of speech | partial lag p50 / p95 | transcript |
|---|---:|---|---|
| on (the `serve` default) | 0.052 s | 0.134 / 0.138 s | identical |
| **off (this unit)** | **0.015 s** | 0.134 / 0.136 s | identical |

0.015 s is task 04 §5.1's in-process number reproduced over the socket, so the
flag is what makes the server cost nothing against the library. It is not a
tuning experiment on top of a baseline; it is the setting that *restores* the
measured baseline, and it comes straight off the end-of-speech-to-first-audio
number Part D reports.

### B.6 The endpointer is off, and stays off

`asr.endpointing.enable` is false — the tarball's own default, so nothing is
passed to hold it there, and the unit carries a block saying why no one should
add one. Task 04 §5.5 and Part E measured it: on 200 utterances the 800 ms
token-silence rule fired 99 times at **−5.866 s p50 / −1.231 s p95** relative
to end of speech and **never once after it**, because on continuous speech an
800 ms silence rule finds the longest internal pause, not the end of the turn.
And it costs transcript — WER 2.68 % → 5.30 %, deletions 11 → 75, because each
cut restarts the RNN-T state and the word straddling the boundary is lost.

So this engine emits no end-of-utterance vote by choice, the gateway is the
endpointer of record (`docs/rules/voice-gateway.md` §1, carried from
`cortex/app/realtime.py:3`), and `session.update`'s `endpointing_ms` field —
the per-socket version of the same knob — must not be sent either.

### B.7 The brain unit

`deploy/brain.service` was task 08's draft: never started, never enabled, never
run by systemd. It is now **TESTED 2026-09-06** and running. Three things
changed, each recorded in `unit-diffs/brain.task09-partB.diff`.

**1. A second readiness barrier, on the STT unit's `:18801`,** and
`stt-nemo-speech.service` added to `After=`. The STT unit did not exist when
the draft was written. Both barriers are kept, in chain order, even though the
STT unit waits on `:8013` itself and so subsumes the first: they say different
things — the down-path engine answers, and the up-path engine answers — and the
voice gateway is a module inside *this* process, so it needs both before it can
serve the Pi one turn. Two probes against a healthy chain cost two curls. If
the gateway is ever split out, drop the TTS barrier and keep the STT one, not
the other way round.

**2. `TimeoutStartSec` 660 → 1260**, because systemd charges the whole
`ExecStartPre` chain to the same clock and there are now two 600 s barriers on
it (600 + 600 + 60).

**3. `EnvironmentFile` moved out of the repository**, to
`/home/ryan/.config/hexapod/brain.env`, mode 600.

> **The draft's claim was wrong and this is the bug.** Its comment said "copy
> `deploy/brain.env.example` to `deploy/brain.env` … `.env` and `.env.*` are
> gitignored". They are, and **neither pattern matches `deploy/brain.env`** —
> `.env` matches a file whose whole name is `.env`, `.env.*` one whose name
> starts `.env.`. On this box:
> ```
> $ git check-ignore -v deploy/brain.env ; echo $?
> 1
> ```
> i.e. *not ignored*. `BRAIN_TOKEN` is the Pi's bearer token (body contract
> section 1: an unauthorized socket is accepted and closed with 4401), so the
> file this unit reads will hold a secret the day the robot is not on a trusted
> LAN, and following the draft's instructions would have put it in a tracked
> file. Fixed twice over: the unit now reads `~/.config/hexapod/brain.env`,
> which no `git add -A` in this repo can reach, **and** `deploy/brain.env` was
> added to `.gitignore` so a copy left behind by anyone who followed the draft
> cannot be committed either. `deploy/brain.env.example` now says the same.
> Nothing reads `deploy/brain.env`; no such file exists on this box.

The environment file is `deploy/brain.env.example` copied verbatim, 66
non-comment lines, **no secret**: `BRAIN_TOKEN` is empty (every connection
accepted, which is right for a loopback socket that the Pi will reach over the
LAN only after Part D decides how). The values that matter:
`BRAIN_PORT=18792` (the body contract's — the Pi's `REACHYD_URL` default is
`ws://localhost:18792/robot`), `BRAIN_HOST=127.0.0.1`,
`BRAIN_STORE_PATH=/home/ryan/.local/share/hexapod/hexapod.db`,
`BRAIN_PROMPTS_ROOT=/home/ryan/Repos/Hexapod/prompts`, `BRAIN_ALIGN_PREFIX=1`,
`BRAIN_TIER_A_URL=http://127.0.0.1:8000`, `BRAIN_TIER_B_URL=http://127.0.0.1:8004`,
`BRAIN_SESSION_ID=reachy`, `BRAIN_DEBUG_FRAMES=0`.

> **On the store path.** `~/.local/share/hexapod/hexapod.db`, not
> `~/.local/state/`. That is `brain/src/brain/app.py`'s
> `DEFAULT_STORE_PATH`, what the unit's own `ExecStartPre` creates, and what
> task 08 tested; the *logs* are in `~/.local/state/hexapod/log/` with the
> other four units'. Moving the database would have diverged from the code
> default for no measured reason, so it was left alone and is recorded here
> instead. If it should move, it is a one-line change in three places
> (the code default, the unit's mkdir, the env file).

**Cold start: 1 s.** `21-cold-start-brain.txt`, same instrument.

```
brain: /health 200 on :18792 at 2026-09-06T04:53:19+00:00, t+1 s from t0
$ curl -s http://127.0.0.1:18792/health
{"status":"ok","version":"0.0.0","session_id":"reachy",
 "store":"/home/ryan/.local/share/hexapod/hexapod.db","schema_version":2,
 "prefix_tokens":14400,"store_socket":null}
```

Nothing in the unit had to change to start it either. `NRestarts=0`. The store
was created on first start (`hexapod.db`, `-shm`, `-wal`, schema version 2) and
the brain owns it — one process with the file open for writing, per
`docs/contracts/store.md`.

**The prefix alignment happened, against the live Tier A**, which is the line
the brief asks for:

```
2026-09-06 04:53:18,672 INFO brain.app: context: aligning the stable prefix (11344 tokens by word budget)
… POST http://127.0.0.1:8000/tokenize "HTTP/1.1 200 OK"   × 4, 04:53:18.701–.772
2026-09-06 04:53:18,773 INFO brain.context.assembly: prefix alignment: 13137 -> 14400 tokens, 1229 filler words, 4 token counts
2026-09-06 04:53:18,773 INFO brain.app: context: prefix aligned 13137 -> 14400 tokens (+1263 padding, 9 block(s))
2026-09-06 04:53:18,773 INFO brain.app: boot reconcile: 0 non-terminal run(s) closed as error
2026-09-06 04:53:18,782 INFO brain.app: brain: serving /robot on ws://127.0.0.1:18792/robot
```

14,400 tokens is the prefix task 08 Part C measured by hand; it is reached here
by systemd with no flag on the command line, in four `/tokenize` calls over
101 ms, and the socket is up 111 ms after the first log line. The one expected
warning is there and is not a fault:

```
WARNING brain.app: store socket directory /run/hexapod does not exist;
        the socket is not started (perception is a later slice)
```

Enabled at **04:53:29Z** (`24-enable-brain.txt`).

**The brain is left running and enabled.** Part C's agent will restart it to
load the voice gateway module; that is `systemctl --user restart brain`, it
costs about a second, and the STT engine will already be answering when it
comes back.

### B.8 The whole chain (`bench/09/partB/box-final.txt`)

```
UNIT                    LOAD   ACTIVE SUB     STATE
brain.service           loaded active running enabled
stt-nemo-speech.service loaded active running enabled
tier-a-vllm.service     loaded active running enabled
tier-b-vllm.service     loaded active running enabled
tts-qwen3-vc.service    loaded active running enabled

port   /health
8000   200      tier-a   pid 881698   since 02:50:39Z
8004   200      tier-b   pid 884817   since 02:53:50Z
8013   200      tts      pid 886773   since 02:55:38Z
18801  200      stt      pid 1041756  since 04:52:33Z
18792  200      brain    pid 1042345  since 04:53:18Z
```

All five `NRestarts=0`, all five listening on 127.0.0.1 only at that capture (the brain has listened on 127.0.0.1, 10.0.0.44 and 10.0.0.42 since 06:14Z — see Part C), `Linger=yes`.

```
               total        used        free      shared  buff/cache   available
Mem:           121Gi       105Gi        12Gi       328Mi       4.7Gi        16Gi
Swap:           15Gi       2.5Gi        13Gi

MemTotal 127,535,016 kB   MemFree 13,594,528 kB (12.96 GiB)
MemAvailable 17,218,824 kB (16.42 GiB)   Cached 4,036,984 kB   SwapFree 14,104,928 kB
```

| pid | process | device memory |
|---:|---|---:|
| 882001 | `VLLM::EngineCore` (Tier A) | 58,925 MiB |
| 885152 | `VLLM::EngineCore` (Tier B) | 22,292 MiB |
| 886822 | `python3` (TTS container) | 6,017 MiB |
| 1041756 | `nemo-speech` (**new**) | 1,094 MiB |
| 42621 | `gnome-remote-desktop-daemon` | 449 MiB |

The brain holds no device memory: it reaches the engines over loopback HTTP and
carries no weights.

`MemFree` was 10.05 GiB when Part B started and is **12.96 GiB** now, with the
STT engine's 1,094 MiB added — the difference is page cache the drops
converted, not memory that was found. `nvidia-smi --query-gpu=memory.*` returns
`[N/A]` on this part, as it has since task 01; the per-process table above is
the only device figure this box gives.

`deploy/check-models.sh` → 69/69 files OK, 36.80 GiB, 0.09 s.

### B.9 What is open

1. **Boot has still never been tested.** All five units are `enabled` under
   linger and every start ever measured on this box is a `systemctl --user
   start`. Carried forward from task 07 Part A, now with two more units on it.
2. **No TDT rescoring path**, by construction: one `serve` process, one ASR
   model. If the gateway wants a rescore, it is a second unit instance on a
   second port and one more CUDA context (~1.0 GiB and, per task 04 Part D,
   +0.03–0.07 s of interactive TTFT).
3. **The learned EOU is still missing** and this runtime cannot load it. Task
   04 Part E's two routes stand unchanged: convert
   `parakeet_realtime_eou_120m-v1` from `.nemo` to the `asr` GGUF dialect, or
   run the 120 M model in parakeet.cpp as a second process. Neither was
   attempted here.
4. **`asr.batching`'s other keys were not swept.** Only `enabled` was A/B'd,
   once, on one clip. `max_queue_delay_us` was not varied and the A/B was not
   repeated under concurrent load, because there is only ever one stream.
5. **Far-field was not re-measured through the socket.** Part E's SLURP and
   VOiCES numbers are the C ABI's; nothing here says the WebSocket path changes
   them, and nothing here proves it does not. Part D's ten spoken turns are the
   first real-room audio this unit will see.
6. **`/run/hexapod` still does not exist**, so the brain's store socket is
   skipped. That is task 08's documented behaviour and perception is a later
   slice; when it lands, either `RuntimeDirectory=hexapod` (which gives
   `/run/user/<uid>/hexapod`, *not* `/run/hexapod`) or a socket path under `%t`
   in both units.
7. **`bench/09/partB/*.log` and the `append:` unit logs are unbounded.** No
   rotation anywhere in `deploy/`, same as the other three units.

## Part C: the voice gateway

Written by the Part C agent, 2026-09-06, 04:30–05:20 UTC. Code under
`brain/src/brain/gateway_voice/` (**the module name**) plus one file in
`brain/src/brain/context/`; tests in `tests/contract/test_voice_protocol_v1.py`
and `tests/rules/test_turn_end.py`; the smoke and its client in
`bench/09/partC/smoke.txt` and `bench/09/partC/smoke_client.py`.

**The short version.** `/v1/realtime` is served by the brain process on
**:18800** (a second listener onto the same app; `/robot` keeps :18792), backed
by Part B's STT unit over its WebSocket and task 06's TTS container on :8013,
with the six turn-end paths of `docs/rules/voice-gateway.md` behind an
injected clock. **83 new tests pass** (35 contract, 48 rules), `make test` is
**273** across the repo and `make lint` is clean. End to end with the real
engines and Tier A live: end of speech to `final` **0.35 s**, three runs out
of three to the millisecond, and end of speech to first audio **2.9 / 4.6 /
5.2 s**, of which the run engine's TTFT was 243–257 ms and the rest was Tier A
decoding the first clause. `brain.service` **was restarted** (0.25 s) and now
serves the gateway; it needed no unit change.

### Modules and line counts

`wc -l`, and the same files with blank lines, comments and docstrings removed,
the convention Parts A, B and task 08 used.

> **This table is a snapshot at 05:20Z.** `session.py` and `server.py` were
> edited again by the cue pass and the token-masking pass, so the total is
> **2,722** at commit time, not 2,700. The Acceptance section's "Module line
> counts" carries the re-counted `wc -l` for every file and is the one to
> read; this one is left as Part C measured it.

| file | `wc -l` | code only | what |
|---|---:|---:|---|
| `brain/src/brain/gateway_voice/turn_end.py` | 533 | 320 | the six paths, their constants, the commit watchdog, the learned-EOU stub, the (off) hallucination-filter interface |
| `brain/src/brain/gateway_voice/session.py` | 516 | 374 | one socket: both roles, the audio accounting, the `final` → `chat.send` wiring |
| `brain/src/brain/gateway_voice/tts.py` | 401 | 244 | the :8013 streaming endpoint, the clause cutter, the text shaping, the stub |
| `brain/src/brain/gateway_voice/stt.py` | 342 | 207 | the Part B unit over its WebSocket, the cumulative accumulator, the stub |
| `brain/src/brain/gateway_voice/vad.py` | 276 | 175 | Silero v5 on CPU onnxruntime; `VadVote`, `SileroVad`, `ScriptedVad` |
| `brain/src/brain/gateway_voice/protocol.py` | 214 | 96 | every JSON frame in one place + the schema check at the boundary |
| `brain/src/brain/gateway_voice/server.py` | 175 | 127 | the route, the handshake, `mount_voice` |
| `brain/src/brain/gateway_voice/config.py` | 140 | 85 | the `BRAIN_VOICE_*` keys |
| `brain/src/brain/gateway_voice/__init__.py` | 103 | 68 | the public names |
| **`brain/gateway_voice/` total** | **2,700** | **1,696** | |
| `brain/src/brain/context/emotion_tags.py` | 258 | 126 | **the one emotion-tag table the brain owns** (plan 6.1), the action-tag strip, the `EmotionSpan` register stepping |
| `brain/src/brain/app.py` | 508 (+109) | — | `_mount_voice`, the second listener, the voice half of `/health` |
| `brain/src/brain/context/__init__.py` | +14 | — | the new exports |
| **Part C production total** | **2,958 new** | **1,822** | |
| `tests/contract/test_voice_protocol_v1.py` | 759 | 519 | 35 tests |
| `tests/rules/test_turn_end.py` | 473 | 318 | 48 tests |
| `bench/09/partC/smoke_client.py` | 189 | — | the smoke client |
| `bench/09/partC/smoke.txt` | 322 | — | the smoke record |

The public API:

```python
from brain.gateway_voice import (VoiceConfig, mount_voice,
                                 NemoSpeechWsEngine, Qwen3TtsEngine,
                                 StubSttEngine, StubTtsEngine, TurnEndpointer)

mount_voice(app, config=VoiceConfig.from_env(env),
            stt_engine=NemoSpeechWsEngine(url=...), tts_engine=Qwen3TtsEngine(url=...),
            engine=run_engine, hub=hub, default_session_id="reachy",
            vad_factory=None, clock=None)
```

`app.py` builds both engines and calls `mount_voice` after `build_app`;
nothing is contacted at startup, so a brain with no STT unit and no TTS
container still serves `/robot` and answers `/health`.

### The decisions the brief left to this part

1. **The port: 18800, as a second listener on the same app.** `REWRITE-PLAN.md`
   6.2 puts the gateway inside the brain process, and it is: one process, one
   event loop, one run engine, one `Hub`. But the *listener* is separate,
   because the voice contract's port is 18800, that is the Pi's own
   `CORTEX_WS_URL` default, and `body/env/overrides.env` already names
   `ws://10.0.0.44:18800/v1/realtime` (Part A wrote it provisionally and asked
   Part C to reconcile it — **it needs no change**). uvicorn takes both sockets
   from `app.py`, so there is no second server and no second process.
   Consequence, deliberate: every route answers on both ports —`/robot` on
   18800 and `/v1/realtime` on 18792. `BRAIN_VOICE_PORT=18792` (or `0`)
   collapses it to one listener.
2. **`BRAIN_HOST` is still `127.0.0.1`, and Part D must change it.** The
   gateway binds whatever the brain binds. The robot cannot reach either port
   until `BRAIN_HOST=0.0.0.0` (or the LAN address) is set in
   `~/.config/hexapod/brain.env` and the unit restarted. Not done here: it
   exposes the brain on the LAN and that is a deployment decision, not a
   Part C one.
3. **Auth is on.** `BRAIN_VOICE_TOKEN` was written into
   `~/.config/hexapod/brain.env` (gitignored, outside the repo, never printed)
   from `CORTEX_AUTH_TOKEN` in `body/env/robot.env`, so the robot's existing
   token works unchanged and `make robot-deploy` carries it through untouched.
   Verified against the live unit: a wrong token is refused at the handshake.
4. **Drive mode is off by default.** Part C.5's wiring — a `final` becomes a
   `chat.send` — is implemented, tested and smoked, but `BRAIN_VOICE_DRIVE_TURNS`
   defaults to `0` and the socket may ask for it with `?drive=1`. The reason is
   Part D: the deployed Pi already sends the turn to the brain as `chat.send`
   over `/robot` (contract 2.3, plan 5.2 "the barge-in decision stays on the
   Pi"), so a gateway that also submitted it would run every turn **twice**.
   With drive off the gateway still endpoints, still emits `final`/`turn_end`,
   and still synthesises every `tts` the Pi sends. Body protocol v2 makes drive
   mode the only mode.
5. **The STT adapter is a WebSocket client, not the C ABI.** The brief and
   task 04 said in-process C ABI; Part B's `bench/09/partB/STT-GATEWAY-HANDOFF.md`
   changed it to `stt-nemo-speech.service` on
   `ws://127.0.0.1:18801/v1/realtime`, so the CUDA context belongs to systemd
   with the page-cache drop in front of it and the brain opens none. Followed.

### Contract and rules, mapped to the tests

`tests/contract/test_voice_protocol_v1.py` (35). The route is the real one on
FastAPI, driven through Starlette's `TestClient`; only the engines are stubs;
`debug_frames=True` so every frame is validated inside the server as well as
in the test, against `voice-protocol-v1.schema.json` (root `oneOf`, the
direction's `oneOf`, and the per-type `$defs` with its `required` list).

| contract | test |
|---|---|
| 1 path, and the port decision | `test_the_route_is_the_contract_path` |
| 1 auth, both carriers | `test_a_token_is_accepted_on_either_carrier`, `test_no_token_configured_means_open` |
| 1 auth failure, close before accept | `test_a_bad_token_is_refused_before_accept` |
| 1 + 3.1 `engine_unavailable` then close 4502 | `test_an_unreachable_stt_engine_is_engine_unavailable_then_4502` |
| 2.1 odd byte dropped, empty frame ignored | `test_an_odd_length_frame_loses_its_trailing_byte_and_an_empty_one_is_ignored` |
| 2.2 24 kHz, `pcm16`, 20 ms frames | `test_a_tts_clause_is_audio_start_then_pcm_then_one_audio_end` |
| 2.3 the two sockets as the Pi uses them | `test_the_pi_topology_one_stt_socket_and_a_separate_tts_socket` |
| 2 unknown/unparseable frames ignored, 4.4 `configure`/`cancel` | `test_unknown_and_unparseable_client_frames_are_ignored` |
| 4.1 `commit` → one `final` + `turn_end` | `test_a_commit_yields_exactly_one_final_then_turn_end` |
| 4.2 `tts`, `flush`, `instructions` | `test_the_instructions_field_reaches_the_engine`, `test_flush_false_holds_the_trailing_partial_word` |
| 4.3 / 5.6 `tts_cancel` | `test_tts_cancel_after_audio_start_yields_audio_cancelled`, `test_tts_cancel_before_any_audio_start_says_nothing` |
| 5.1 `partial` is cumulative | `test_partials_are_forwarded_as_they_arrive_and_are_cumulative`, `test_incremental_deltas_accumulate_into_cumulative_partials` |
| 5.2 diarization fields absent; empty `final` legal | `test_final_carries_no_diarization_fields`, `test_an_empty_final_is_legal` |
| 5.8 all four error codes | `..._engine_unavailable_...`, `test_an_stt_failure_is_stream_begin_failed`, `test_a_non_200_backend_is_tts_backend_with_its_status`, `test_an_unreachable_tts_engine_is_tts_unavailable_and_then_silent` |
| 5.5 error still terminates the utterance | `test_a_mid_clause_failure_still_terminates_the_utterance` |
| ambiguity 8 sticky TTS failure | `test_an_unreachable_tts_engine_is_tts_unavailable_and_then_silent` |
| ambiguity 10 empty clause emits nothing | `test_a_clause_that_synthesises_to_nothing_emits_nothing` |
| every builder against the schema | `test_every_builder_produces_a_valid_frame` |
| Part C.5 wiring | `test_a_final_becomes_a_chat_send_and_the_reply_is_spoken`, `test_the_terminal_run_state_ends_the_tts_stream`, `test_the_drive_path_is_off_unless_asked` |
| 6.1 one tag table, tags stripped | `test_emotion_tags_are_stripped_and_become_instruct` |
| rules 6 pre-gate (non-lexical final) | `test_a_non_lexical_final_is_not_a_turn` |

`tests/rules/test_turn_end.py` (48), table-driven on `ManualClock` (the run
engine's own) and `ScriptedVad`; no socket, no model, no GPU.

| rule (`docs/rules/voice-gateway.md`) | test |
|---|---|
| the ten constants, each with its row | `test_constants_are_the_rules_values` (10 cases) |
| §1 path 1 VAD speech end | `..._each_path_...[1 VAD speech end]`, `test_a_long_enough_turn_commits_on_the_first_pause` |
| §1 min-turn guard 0.45 s | `test_min_turn_guard_holds_a_sub_second_turn`, `test_l2_endpointer_confidences` |
| §1 path 1b/3a fallback 2.0 s | `..._each_path_...[1b fallback after an incomplete pause]` |
| §1 path 2 EOU grace + word growth | `..._[2 EOU hint with grace]`, `test_word_growth_cancels_the_eou_grace`, `test_a_partial_that_does_not_grow_does_not_cancel_the_grace`, `test_zero_grace_commits_immediately` |
| §1 path 3b weak-run backstop | `..._[3b 2.0 s max silence]`, `test_turn_timeout_bypasses_the_min_turn_guard` |
| §1 path 4 12 s max speech | `..._[4 12 s max speech]` |
| §1 path 5 partial stall + empty guard | `..._[5 2.0 s partial stall]`, `test_partial_stall_is_rearmed_by_every_growing_partial`, `test_partial_stall_never_commits_an_empty_turn` |
| §1 path 6 client commit | `..._[6 client commit]` |
| §1 degraded: no VAD | `test_engine_eou_without_vad_finalizes_directly` |
| §1 degraded: engine send fails | `test_a_failing_commit_still_closes_the_turn` |
| §1 duplicate `final` ignored | inside `test_each_path_finalizes_once_with_its_reason` |
| §2 commit watchdog 3.0 s | `test_commit_watchdog_closes_the_turn_from_the_latest_partial`, `test_an_engine_final_inside_the_window_disarms_the_watchdog` |
| §2 `turn_seq` and stale timers | `test_turn_seq_advances_once_per_path` (7 cases), `test_stale_timers_from_a_finished_turn_do_nothing` |
| §2 one finalize in flight | `test_a_second_path_cannot_finalize_while_one_is_in_flight` |
| 6.2 hallucination filter off, constants absent | `test_no_hallucination_constants_are_declared`, `test_the_interface_is_present_and_off`, `test_the_filter_verdict_reaches_the_session` |
| Part C.3 learned EOU is a stub | `test_learned_eou_is_a_stub_with_no_signal` |
| contract 3.5 no final at disconnect | `test_close_cancels_every_timer_and_emits_nothing` |

One race is asserted rather than hidden:
`test_the_stall_and_the_fallback_share_one_deadline`. `TURN_MAX_SILENCE_S` and
`TURN_MAX_PARTIAL_STALL_S` are both 2.0 s, so a short pause with a partial
behind it has two timers due at the same instant and the earlier-armed one
(the stall) wins. The reason string is the only thing that tells the paths
apart in a log, so the test pins which one it is.

### Differences from the brief and from the contract

| # | what the brief or contract says | what was built | why |
|---|---|---|---|
| 1 | brief: "NeMo-Speech.cpp via the C-ABI in-process" | a WebSocket client to `ws://127.0.0.1:18801/v1/realtime` | Part B's handoff, mid-task: the unit owns the CUDA context and the page-cache drop; the brain opens none |
| 2 | contract 1: port `PORT`, default 18800, in a separate Cortex process | 18800, but as a second listener on the brain's own app | plan 6.2 puts the gateway in the brain; the Pi's default URL then needs only its host changed |
| 3 | contract 1: close 4401 "also when `AUTH_TOKEN` is unset" | an unset token means the socket is **open** | `brain/body/server.py`'s rule, so a loopback dev brain is reachable. In deployment the token IS set |
| 4 | contract ambiguity 2: "this doc did not verify which status the client sees" | **measured: HTTP 403** | recorded in `bench/09/partC/smoke.txt`; the 4401 close is carried anyway |
| 5 | brief: "`final` with … `speaker`/`speaker_epoch` null" | the four diarization fields are **absent** from `final`; the nulls ride `chat.send` | the schema types `speaker_epoch` as `string` and its `dependentRequired` forbids a partial set, so a null `final.speaker_epoch` fails validation. `chat.send.speaker` is typed `["string","null"]` and is where the null belongs |
| 6 | rules discrepancy 5: paths 3b and 4 share the reason `max_silence` | they are `max_silence` and `max_speech` | the rules ask for the fix: "Logs cannot tell them apart" |
| 7 | rules §5: the STT substitution table | **not built** | not in the brief's Part C list. Part B's handoff also flags the engine's `speech_contexts` word boosting as the biasing hook §5's port note asks about. Both are one task |
| 8 | rules §12: the 22 Fish bracket strings | the 11-name closed set × 2 registers → natural-language `instruct` | rules discrepancy 12: "The 11-name closed set carries; the 22 strings do not." 14 of the 22 phrasings come verbatim from `bench/05/adapters/qwen3_tts.py`'s `TAG_INSTRUCTIONS`; 8 had no row there and are marked `# derived` in the table |
| 9 | rules §7: `barge_in` on Silero onset during playback | implemented, `BRAIN_VOICE_BARGE_IN=1` | it can only fire on a socket that both hears and speaks, which the Pi's two-socket topology never produces (contract ambiguity 11). It will matter under body protocol v2 |
| 10 | rules §7: `TTS_PAUSE_SENTENCE_MS=200` after `.!?`, 0 after `,;:` | carried, keyed on the original mark before the dash rewrite | marked "re-derive" in the rules; not re-derived here, carried and left as a constant |

### Dependencies added

One, to `brain/pyproject.toml`, `uv add --package brain "onnxruntime>=1.23"`:

| package | version | why |
|---|---|---|
| `onnxruntime` | **1.29.0** (aarch64 wheel, CPU) | Silero v5 on the up-path, rules §3: "CPU `onnxruntime`, 1 intra-op thread, matching silero-vad's OnnxWrapper" |
| `numpy` | 2.5.2 | onnxruntime's own dependency; also used for the PCM16→float32 conversion |
| `protobuf` | 7.36.1 | onnxruntime's |
| `flatbuffers` | 25.12.19 | onnxruntime's |

**`silero-vad` itself was NOT added, and the brief preferred it.** Version
6.2.1 declares `torch>=1.12.0` and `torchaudio>=0.12.0` as *hard*
dependencies — its `onnx-cpu` extra only *adds* onnxruntime — so depending on
it puts torch inside the brain process, which is the thing the brief asks to
avoid and which `docs/rules/voice-gateway.md` §11 has a whole
arena-fragmentation rule about. Instead the model file was taken out of that
project's own wheel and nothing else:

```
$ curl -sL -o silero_vad-5.1.2-py3-none-any.whl \
    https://files.pythonhosted.org/packages/py3/s/silero-vad/silero_vad-5.1.2-py3-none-any.whl
$ python3 -c "import zipfile; zipfile.ZipFile('...').extract('silero_vad/data/silero_vad.onnx','.')"
$ sha256sum silero_vad-5.1.2-py3-none-any.whl silero_vad.onnx
93b41953d7774b165407fda6b533c119c5803864e367d5034dc626c82cfdf661  silero_vad-5.1.2-py3-none-any.whl
2623a2953f6ff3d2c1e61740c6cdb7168133479b267dfef114a4a3cc5bdd788f  silero_vad.onnx
```

Version **5.1.2** on purpose, not 6.x: the rules describe the **v5** ONNX I/O
(`input:[1,576]` = 64 context + 512 window, `state:[2,1,128]`, `sr` int64) and
the extracted file reports exactly that signature. It lives at
`/home/ryan/build/silero-vad/silero_vad.onnx` (2,327,524 B), config key
`BRAIN_VOICE_VAD_MODEL`. It is **not** in `deploy/models.lock`: that file is
Part B's and was not touched. Adding it there is a one-line follow-up.

A missing model or a missing `onnxruntime` degrades VAD off (rules §3,
`VAD_ENABLED` "If the model/onnxruntime is missing, VAD degrades off") and the
other five turn-end paths still stand.

### `make test` and `make lint`

```
$ make test
273 passed, 2 warnings in 15.80s
$ make lint
All checks passed!
```

83 of those 273 are new: 35 in `tests/contract/test_voice_protocol_v1.py`,
48 in `tests/rules/test_turn_end.py`. The other 190 are tasks 07 and 08's and
are unchanged.

### The smoke: real STT, real TTS, Tier A live

Full record, with every frame, in `bench/09/partC/smoke.txt`. A dev brain on
:18892 / :18893 with `BRAIN_VOICE_DEBUG_FRAMES=1` (so every emitted frame was
validated against the schema live), its own store, and
`bench/09/partC/smoke_client.py` feeding one LibriSpeech WAV as 80 ms PCM16
frames at real time. The dev process was stopped afterwards.

**End of speech** is Silero's own, logged by the gateway
(`voice: VAD speech_end at audio 5.344 s (end of speech 4.992 s, ...)`); the
client's independent energy anchor agreed to within 22 ms.

`1089-134686-0037.wav`, one utterance, three runs:

| | run 1 | run 2 | run 3 |
|---|---:|---:|---:|
| partials | 16 | 16 | 16 |
| end of speech → `final` | **+0.351 s** | **+0.351 s** | **+0.351 s** |
| end of speech → first audio | **+2.896 s** | **+5.247 s** | **+4.589 s** |
| run engine TTFT (from the store) | 257 ms | 243 ms | 253 ms |
| prompt / cached tokens | 14,453 / 14,112 | 14,453 / 14,112 | 14,453 / 14,112 |
| completion tokens | 82 | 108 | 15 |
| reply audio | 3.72 s | 3.60 s | 2.16 s |
| `audio.start` / `audio.end` | 2 / 2 | 1 / 1 | 1 / 1 |

Turn-end path 1 fired every time, reason `silence:0.35`. **0.35 s of the
0.351 s is `VAD_MIN_SILENCE_S`**: the engine's final is 0.015 s after the
commit (Part B) and the gateway's commit is 18–55 ms after the VAD event.
There is nothing else in the number, which is the point — the gap is a policy
choice, and it is a config key.

First audio is 2.9 to 5.2 s and **none of it is the gateway**: TTFT is a
quarter of a second, the TTS engine's own first audio is 0.35 s (task 06
Part B), and the 2.5 to 4.9 s in between is Tier A decoding the first clause
at about 13 tok/s. The spread is reply shape, not jitter (15 vs 108 completion
tokens).

A second clip, `1089-134686-0015.wav`, holds two sentences with a 0.4 s gap,
and the gateway ended **two** turns, each 0.35 s after its own end of speech,
each becoming its own `chat.send`; 6 `audio.start` and 6 `audio.end`, 22.72 s
of 24 kHz PCM, nothing unbalanced. That is the rules' recorded trade-off
appearing on the first clip that contains a sentence boundary.

Two things the smoke found, neither of them in the gateway:

1. **Reply text carries channels the tag grammar does not cover.** Tier A on
   task 08's prompt opened replies with `[EMOTION:thinking]` (stripped
   correctly, and it became the `instruct`), with a bare `[thinking]`, and once
   with a literal `SAY: `. The last two are not in the action-tag grammar
   (`audio_segments.py:28-40`, carried verbatim) and were **spoken aloud**.
   This is the "open bracketed-cue channel" of rules §12, which the rules
   already say the new gateway "must either close or specify". It is a prompt
   question, and it is left where the rules left it.
2. **The TTS container streams slower than real time under this load** — 3.72 s
   of audio over about 7 s of wall clock. Decision 17's own recorded caveat,
   reproduced with the brain in the loop; its fix is the 6.1 rule that ambient
   consumers yield during a spoken reply, which no slice has implemented.

### `brain.service`: restarted, and what Part D still needs

**Yes, the brain unit needed a restart, and it has had one.** The gateway is a
module inside the brain process, so the running unit did not have it. No unit
file change was needed: the keys go in the `EnvironmentFile` the unit already
reads.

```
$ date -u +%FT%TZ ; time systemctl --user restart brain
2026-09-06T05:15:16Z
real    0m0.254s
$ systemctl --user is-active brain
active
$ curl -s http://127.0.0.1:18792/health | python3 -m json.tool | tail -7
    "voice": {"path": "/v1/realtime", "enabled": true, "drive_turns": false,
              "port": 18800, "stt_url": "ws://127.0.0.1:18801/v1/realtime"}
$ curl -s http://127.0.0.1:18800/health          # the same JSON: one app, two listeners
```

Checked against the live unit afterwards: a wrong token is refused with HTTP
403 at the handshake, and one `tts` clause with `instruct` returned
`audio.start`, 120,960 B = **2.52 s of 24 kHz PCM**, `audio.end` — 1 start,
1 end, 0 cancelled.

Config lives in `~/.config/hexapod/brain.env` (gitignored, outside the repo).
`deploy/brain.env.example` gained the whole `BRAIN_VOICE_*` block, documented
key by key, with no value. The live file gained `BRAIN_VOICE_ENABLED=1`,
`BRAIN_VOICE_PORT=18800`, `BRAIN_VOICE_TOKEN=<the robot's CORTEX_AUTH_TOKEN>`,
`BRAIN_VOICE_STT_URL`, `BRAIN_VOICE_TTS_URL`, `BRAIN_VOICE_VAD_MODEL` and
`BRAIN_VOICE_DRIVE_TURNS=0`.

**Three things Part D must do before the robot talks:**

1. **`BRAIN_HOST=0.0.0.0`** (or the LAN address) in
   `~/.config/hexapod/brain.env`, then `systemctl --user restart brain`. Both
   listeners bind whatever the brain binds, and it is `127.0.0.1` today, so
   the robot can reach neither port. Not changed here: putting the brain on
   the LAN is a deployment decision.
2. **`body/env/overrides.env` needs no change.** `CORTEX_WS_URL` already reads
   `ws://10.0.0.44:18800/v1/realtime`, which is the port this part chose;
   Part A's "PROVISIONAL … Part D must reconcile this line against the port
   Part C records" is hereby reconciled. `REACHYD_URL` on 18792 is likewise
   right.
3. **Leave `BRAIN_VOICE_DRIVE_TURNS=0`.** With the deployed Pi the turn
   reaches the brain over `/robot`; drive mode would submit it a second time.

### Pre-Part-D changes

Three changes made on **2026-09-06 05:20-05:33 UTC**, after the Part C smoke
above and before Part D's deploy, each one closing a thing Part C left open.
`make test` 273 -> **286 passed**, `make lint` clean, nothing committed.
(The review pass below re-ran `make test` at 05:28Z and correctly saw 273:
the thirteen new tests of change 3 landed at 05:31Z, after it.)

**1. A third override: `AMBIENT_AUDIO_ENABLED=false`**
(`body/env/overrides.env`; record `bench/09/partA/09-dryrun-three-overrides.txt`).
Part A's follow-up 4 offered it and this takes it: the ambient sidecar lived
on the Mac mini, nothing on the GX10 serves `/v1/ambient`, and the ambient
consumers are outside this rewrite's scope, so after the deploy the Pi would
have spent CPU on a reconnect loop against a socket that does not exist.
`AMBIENT_WS_URL` is deliberately NOT overridden -- it is carried through as
pulled, so the old URL stays on the robot as the record of where it pointed
and the only edit needed the day an ambient consumer lands is this one flag.
`make robot-deploy DRY=1` now shows **three** replacements, all in place, no
key appended, and the diff is `masked_diff.py`'s so no secret is rendered
(`CORTEX_AUTH_TOKEN` sits on the line under `CORTEX_WS_URL` and is untouched):

```
    replaced in place: REACHYD_URL (line 14)
    replaced in place: CORTEX_WS_URL (line 221)
    replaced in place: AMBIENT_AUDIO_ENABLED (line 229)
  ~ AMBIENT_AUDIO_ENABLED: 'true' -> 'false'
  ~ CORTEX_WS_URL: 'ws://10.0.0.26:18800/v1/realtime' -> 'ws://10.0.0.44:18800/v1/realtime'
  ~ REACHYD_URL: 'ws://10.0.0.6:18792/robot' -> 'ws://10.0.0.44:18792/robot'
```

**2. The brain listens on the LAN: `BRAIN_HOST=127.0.0.1,10.0.0.44`**
(record `bench/09/partC/lan-reachability.txt`). This answers item 1 of "Three
things Part D must do" above, and it answers it with **neither** of the two
options that item named. `BRAIN_HOST` now takes a **comma-separated list**
and `brain/src/brain/app.py` binds one socket per (host, port) --
`_hosts()`, and `serve()` hands uvicorn all of them, so there is still one
app, one event loop and one run engine behind every socket.

Not LAN-only: loopback is load-bearing here. Both `ExecStartPre` readiness
barriers in `deploy/brain.service` curl `127.0.0.1`, so do
`deploy/check-models.sh` and Part E's tooling, and the engines are reached
BY the brain over loopback rather than the reverse -- a LAN-only bind would
have broken every local health check and bought nothing. Not `0.0.0.0`
either: that would also have published the brain on `docker0`
(172.17.0.1) and on every interface added later. Two named addresses say
exactly what is exposed. `deploy/brain.env.example` documents the key; the
live value is in `~/.config/hexapod/brain.env` (mode 600, outside the repo).

```
$ systemctl --user restart brain                 # issued 2026-09-06T05:26:13Z
health 200 after 1 s; a second restart at 05:32:57Z carried change 3, also 1 s
brain.app: brain: serving /robot and /v1/realtime on ws://127.0.0.1:18792,
           ws://10.0.0.44:18792, ws://127.0.0.1:18800, ws://10.0.0.44:18800
/health 200 on all four:  127.0.0.1:18792  127.0.0.1:18800
                          10.0.0.44:18792  10.0.0.44:18800
```

Reachability from the robot, read-only (`ssh pollen@10.0.0.43 'curl …'`):
`http://10.0.0.44:18792/health` and `:18800/health` both **200**, so the Pi
can reach both listeners. Two corrections to what was expected:

* **The GX10 is 10.0.0.44, not 10.0.0.42.** From the robot, 10.0.0.42:18800
  returns `000` (nothing there) while 10.0.0.44 answers. `overrides.env` has
  always said 10.0.0.44 and `ip -brief addr` on `wlP9s9` agrees.
  **[SUPERSEDED at 06:13:54Z.** The wired `enP7s7` came up with carrier and
  `10.0.0.42/24` before Part D's deploy, `BRAIN_HOST` gained it, and Part D
  deployed on **10.0.0.42** because it is 27× closer from the robot —
  3.286 ms against 88.470 ms. `bench/09/partD/00-interfaces.txt`, Part D
  finding 5. Both addresses answer; `.42` is the one in service.**]**
* **A plain GET to a WebSocket route is 404, not 403/426.** Starlette matches
  `/v1/realtime` and `/robot` for the `websocket` scope only, so an HTTP
  request never reaches the handler and therefore never reaches the token
  check. Auth was proven instead by real handshakes from the GX10 against
  **all four sockets**: `/v1/realtime` with no token -> HTTP 403, with a
  wrong token -> HTTP 403, with the real token -> open. Identical on both
  ports and both addresses, because there is one app behind all four sockets
  and a route's auth has nothing to do with the port it answered on. (The
  gateway's `close(4401)` is before `accept()`, which the client sees as an
  HTTP 403 -- contract ambiguity 2 predicted exactly this.)

**But `/robot` is open on the LAN.** `BRAIN_TOKEN` is empty in the live env
file, and an unset token means "accept every connection"
(`brain/body/server.py`), so a bare `websockets.connect` to
`ws://10.0.0.44:18792/robot` gets the live body socket and its first `mute`
frame. Until this change that was loopback-only. It is left open deliberately,
because closing it takes both sides at once: the robot's own `REACHYD_TOKEN`
is empty (Part A follow-up 3), so setting `BRAIN_TOKEN` here alone would lock
the Pi out at exactly the moment Part D points it at this box. Follow-up 2
below. `/health` is unauthenticated by design on every socket.

**3. The bracketed-cue channel is closed: bare `[thinking]` and a leading
`SAY:`** (`brain/src/brain/context/emotion_tags.py`, the brain's one table;
`brain/src/brain/gateway_voice/session.py`; `brain/src/brain/turn/engine.py`).
This is the smoke's finding 1 above, fixed on the brain side.
`parse_reply(text, head=…)` returns `(speech, action tags, stripped cues)`
and `parse_tags` / `strip_tags` are thin wrappers on it, so every existing
caller gets the strip; `rules/voice-gateway.md` section 12's "open
bracketed-cue channel" is now **specified** rather than open:

* **Bare cues** are a CLOSED, enumerated set: the eleven `EPISODE_TAGS` bare
  (an `[EMOTION:x]` that lost its label -- `prompts/AGENTS.md` calls the
  eleven "the COMPLETE AND ONLY valid set") and the five action labels bare.
  Nothing else. `AGENTS.md` "Voice delivery" makes every OTHER bracketed word
  a deliberate free-form voice cue -- `[whisper]`, `[laughing]`, `[long
  pause]`, "anything (open-ended, not a fixed list)" -- that is MEANT to reach
  the engine, so a blanket `\[\w+\]` strip would have silently deleted a
  feature. Cue matching is case-insensitive under a scoped flag; the action
  grammar stays case-sensitive and `[STOP]` is still the action tag it was.
* **`SAY:`** is stripped only at the head of a reply, never mid-sentence
  ("I'll say: nothing at all." keeps its verb). In the stream the head is the
  reply's, not the delta's: it survives a leading whitespace-only delta and
  is spent by the first delta with anything in it.
* **A cue is stripped and recorded, never executed.** A bare `[thinking]`
  does NOT arm an `EmotionSpan`: rules 12 is explicit that a tag outside the
  grammar "carries no direction", and inventing one would make the brain's
  one table two.

**Where the record goes, and why not on the `runs` row.**
`docs/contracts/store.md` gives `runs` a fixed column list -- `run_id`,
`session_id`, `state`, `admission_priority`, `gate`, `ttft_ms`, `total_ms`,
the three token counts, `error` -- and **no `json` or `metadata` column**
(`brain/store/schema.sql`). The closest documented place is `ledger`, the
contract's "every JSONL ledger", whose columns are `source` and `json`, with
`gateway` as the source. `RunEngine._finalize` writes one row per reply that
carried a cue and none for a clean one:

```json
{"event": "stripped_cues", "run_id": "…", "session_id": "reachy",
 "cues": ["SAY:", "[thinking]"]}
```

so `select json from ledger where source='gateway'` answers "is the prompt
still emitting these, and how often" with no migration. The alternative was a
new `runs.json` column, which is a schema change for a record that is per
reply, not per state transition. **The `turns` row keeps the reply
verbatim** -- what the model said and what the speaker hears are different
things and the store keeps both.

Thirteen tests, `tests/rules/test_emotion_tags.py`, all passing:

| test | what it holds |
|---|---|
| `test_a_bare_thinking_cue_is_stripped_and_recorded` | the smoke's `[thinking]`, stripped, recorded, not executed |
| `test_every_bare_episode_tag_is_a_cue` | all eleven, not just the one that was seen |
| `test_a_bare_cue_is_case_insensitive_but_the_action_grammar_is_not` | `[Thinking]`; `[STOP]` still an action tag, `[stop]` a cue |
| `test_a_free_form_voice_cue_is_not_touched` | `[whisper]`, `[laughing]`, `[long pause]` reach TTS |
| `test_the_say_prefix_is_stripped_at_the_head` | `SAY: Hey Ryan!` -> `Hey Ryan!` |
| `test_the_say_prefix_is_not_stripped_mid_sentence` | "I'll say: nothing at all." is untouched |
| `test_the_say_prefix_needs_head_to_be_asked_for` | a mid-stream delta never loses text to it |
| `test_cues_and_real_emotion_tags_survive_each_other` | `SAY:` + `[thinking]` + `[EMOTION:happy]` + `[LOOK:x]` + `[STOP]` in one reply, and `instruct` still comes out of the one table |
| `test_the_strip_is_idempotent` | a second pass finds nothing and eats nothing |
| `test_a_reply_with_no_cues_records_none` | the empty case, so the count means something |
| `test_the_run_engine_records_stripped_cues_in_the_ledger` | one `ledger` row, source `gateway`, real store |
| `test_a_clean_reply_writes_no_ledger_row` | no row for a reply the prompt got right |
| `test_the_assistant_turn_keeps_the_reply_verbatim` | the strip is a speech-path rule, not a storage one |

#### Follow-ups from this pass

1. **Prompt-side fix: `AGENTS.md`/`SOUL` placeholder emit `[thinking]` /
   `SAY:` — the old Pi stripped them; move the fix to the prompts when Ryan's
   real files arrive.** What landed here is a net under the speech path, not
   the cure: the reply should not carry a bare `[thinking]` in the first
   place, and `SAY:` is a wake-turn protocol the new brain has no wake turns
   for yet. The `ledger` rows are the instrument for deciding when the prompt
   is fixed (zero rows over a day of turns).
2. **`/robot` has no token on the LAN.** Set `BRAIN_TOKEN` in
   `~/.config/hexapod/brain.env` and the SAME value as `REACHYD_TOKEN` in the
   robot's `.env`, in one step, in Part D. Both are empty today. It is a home
   LAN, so this is a follow-up and not a blocker.
3. **`SAY:`'s full semantics are not implemented.** `AGENTS.md` says
   "anything before `SAY:` is private and is never spoken" and that
   `SAY: STAY_SILENT` means say nothing at all. This pass strips the prefix
   only: a private preamble BEFORE the `SAY:` line is still spoken, and
   `STAY_SILENT` is spoken aloud as a word. Both belong with the wake-turn
   path, which no slice has yet.
4. **A cue split across two deltas is not caught** — `"SAY"` then `":"`, or
   `"[think"` then `"ing]"`. That is the same limitation the carried
   `[EMOTION:x]` strip has always had, and the smoke saw neither; the real
   fix for both is prompt-side (1).

### Token masking (pre-restart fix)

One change made on **2026-09-06**, after Part D's verify and before the brain
is restarted for the spoken turns. `make test` 286 -> **303 passed**,
`make lint` clean, nothing committed.

It closes `bench/09/partD/03-verify.txt` FINDING 1: the voice token was
written in clear text into `~/.local/state/hexapod/log/brain.log`, once per
handshake, because uvicorn prints the request line verbatim and the voice
contract's second auth carrier is `?token=<token>`
(`docs/contracts/voice-protocol-v1.md` section 1, "Auth carrier").

**The filter.** `brain/src/brain/app.py` gains `mask_secrets`,
`TokenMaskingFilter` and `install_token_masking()`. The filter rewrites
`token=<value>` to `token=<masked>` and `Bearer <value>` to `Bearer <masked>`
in **both** halves of every record it sees -- `record.msg` and `record.args`
-- because uvicorn's line is a `%s` template and the path (with its query
string) arrives as an *arg*, not in the message. A template that ends in
`token=%s` is formatted once and masked after, so the mask cannot eat the
placeholder. `main()` installs it after `basicConfig`, and `serve()` installs
it again after the sockets are bound: `uvicorn.Config.__init__` runs uvicorn's
own `dictConfig` (`uvicorn/config.py:297`), which hands `uvicorn.error` fresh
handlers and `propagate = False`. Filters on a *logger* survive `dictConfig`;
handlers do not, and a filter on the root *logger* never sees a propagated
record at all, so the mask goes on the loggers **and** on their handlers.

**Why `uvicorn.error` and not only `uvicorn.access`.** The WebSocket request
line is logged through the *error* logger
(`uvicorn/protocols/websockets/websockets_impl.py:281`), which is why
`serve()`'s `access_log=False` never suppressed it. Both names are masked, and
so are `uvicorn` and `websockets`.

**Header-first auth.** No behaviour change was needed: `_authorized` in
`brain/src/brain/gateway_voice/server.py` already read `Authorization: Bearer`
first and fell back to `?token=`, both under `hmac.compare_digest`. The module
docstring now says so in the contract's own words, and records that the query
form stays supported because the Pi sends **both** carriers on every
connection (`robot/src/rrrobot/voice/cortex_client.py:67-74`) -- nothing on
the robot has to change, and nothing on the robot breaks.

**Tests** (+17). `tests/test_log_masking.py` (15): the finding's own line
formatted through a handler on `uvicorn.access` and `uvicorn.error`, the 403
line with `session` and `drive` around the token, a preformatted message, the
`token=%s` template, the `Bearer` carrier, a record with no token left
untouched, a seven-row `mask_secrets` table, and idempotent installation.
`tests/contract/test_voice_protocol_v1.py` (2):
`test_a_bad_bearer_header_is_refused_before_accept` and
`test_the_header_is_read_first_and_the_query_form_still_works`.

**When it takes effect, and the old log.** The code is on disk only. The
running `brain.service` keeps its current code in memory and was deliberately
not restarted (Ryan was about to speak to the robot), so the mask starts at
the **next brain restart**. The historical `brain.log` is outside the repo,
has an open fd, and was not touched here; it can be scrubbed when the brain is
not writing to it with

```
sed -i 's/token=[^ &"]*/token=<masked>/g' ~/.local/state/hexapod/log/brain.log
```

Nothing has leaked into git: the file is under `~/.local/state` and every log
line quoted in `bench/` and in this document was masked by hand.


## Review pass A-C (pre-commit)

Reviewer, gx10-1, 2026-09-06 05:20-05:40 UTC. Parts A-C only; Part D and
Acceptance are still pending and were not touched. Every number in Parts A, B
and C was re-derived from the raw files and the live box. **Raw wins**, so the
corrections below change the prose, never the measurement. Nothing was
restarted and no engine flag was touched.

**The tree was moving during this pass.** A second session was writing to the
same working tree throughout (the pre-Part-D LAN work in
`bench/09/partC/lan-reachability.txt`, `BRAIN_HOST`, `body/env/overrides.env`'s
third override, `tests/rules/test_emotion_tags.py`,
`brain/src/brain/turn/engine.py`). Line counts and test counts below are a
snapshot at the time given, not a frozen state.

### What was corrected

| where | said | raw says |
|---|---|---|
| B.0 table | `deploy/stt-nemo-speech.service` **456 lines** | `wc -l` **459** |
| C, module table | `bench/09/partC/smoke.txt` **322 lines** | `wc -l` **369** (the file was appended to after the table was written) |
| A.0 / A.6 point 6 | "the only change is **one** `known_hosts` line" | `ssh-keygen -F 10.0.0.43` finds **three** entries, lines 4-6: ED25519 `SHA256:AJbYmXN/ArsJUzM3Qkowvaxx8x/Acqb7/YeGrsveyJM` (the recorded one), RSA `SHA256:vtbi1Oh4k4qB1U6fKXRfSUyBj5NiolFXDl0DXWwtEPc`, ECDSA `SHA256:w0gmLL1QeY7jV9p+vG8p+e25X/qYOSp3aaPkyzMnwC4`. `known_hosts` went 3 lines -> 6. Still trust-on-first-use, still no key generated, still no `~/.ssh/config`; there are simply three host keys, not one. **Ryan should confirm all three, not just the ED25519 one.** |
| A table / A.3 | `body/env/overrides.env` **26 lines**, "the two URLs this task changes", "two changed lines" | **42 lines and three overrides** at this pass, **57 at commit time** (Part D added the 10.0.0.42-not-.44 rationale). `AMBIENT_AUDIO_ENABLED=false` was added after Part A was written, which is A.6 point 4 answered "yes". The dry run with all three is `bench/09/partA/09-dryrun-three-overrides.txt` (three in-place replacements: `REACHYD_URL` line 14, `CORTEX_WS_URL` line 221, `AMBIENT_AUDIO_ENABLED` line 229). A.6 point 4's "say the word and it becomes a third override" is therefore **closed**, not open. |
| C, decision 2 / "Three things Part D must do", item 1 | "`BRAIN_HOST` is still `127.0.0.1`, and Part D must change it" | **already done**, differently and better: `BRAIN_HOST=127.0.0.1,10.0.0.44` (a list, not `0.0.0.0`), brain restarted 05:26:13Z, four listeners. See `bench/09/partC/lan-reachability.txt`. B.8's "all five listening on 127.0.0.1 only" is stale for the brain in the same way. |
| C, smoke table | "end of speech to `final` **0.351 s**" | correct, but it is **anchor B** (Silero's own `speech_end`). `smoke.txt:65-67` gives both: **+0.373 s** on the client's energy anchor, **+0.351 s** on anchor B, which is the anchor the gateway acted on. Worth carrying both when Part D quotes a turn table. |

### What was verified unchanged

`make test` **273 passed** and `make lint` **All checks passed!** at 05:28Z,
which is Part C's number reproduced exactly. Re-run at 05:40Z after the second
session added `tests/rules/test_emotion_tags.py` (13 tests): **286 passed**,
lint still clean. 35 tests
in `tests/contract/test_voice_protocol_v1.py` and 48 in
`tests/rules/test_turn_end.py` by `--collect-only`, so the 83 is right. Every
other line count in Parts A, B and C matched `wc -l` exactly. `systemd-analyze
--user verify` is silent (rc 0) on both new units. All five units `active`,
`running`, `enabled`, `NRestarts=0`. The pull's 39 robot keys / 72 sample keys
/ **18 undocumented** / **51 unset** are all in
`bench/09/partA/02-pull-env-real.txt:48-70`. The wheel is
`rrrobot-0.2.556-py3-none-any.whl`, 3,241,557 B, sha256
`8501f89c6d6ce4cb8c1df27843cda06a3e285b0974dbce1003606d2d4b0e6d61`, `uv` 0.12.9,
RRRobot `eeebaf7a26…` clean. The STT cold start is `t+2 s` and the brain's
`t+1 s` in the two driver files; every MemFree figure in B.3 matches
`20-memfree-stt.tsv` to the digit (2,372,672 kB -> 13,987,996 kB -> 13,720,516 kB
= 2.26 -> 13.34 -> 13.08 GiB). `deploy/check-models.sh` and its new `--label`
behave as B.4 records, including the `rc 1` on an unknown label. The port
decision is consistent everywhere it appears: 18800 in `overrides.env`, in
`~/.config/hexapod/brain.env`, in `/health`'s `voice` block on both listeners,
and in Part C's decision 1.

### The secrets sweep

The whole commit candidate set — 2,624 files, `git ls-files` plus
`git ls-files --others --exclude-standard` — was searched for **every value**
in `body/env/robot.env` (39 keys) and in `~/.config/hexapod/brain.env`
(22 keys), and for the usual token shapes. No value was printed at any point;
only counts were recorded.

- **The three real secrets — the robot's `CORTEX_AUTH_TOKEN` (43 chars), its
  `FACE_WIDE_SERVICE_TOKEN` (48), and `BRAIN_VOICE_TOKEN` in
  `~/.config/hexapod/brain.env` — occur ZERO times** anywhere in the tree.
  `BRAIN_VOICE_TOKEN` is confirmed byte-equal to the robot's
  `CORTEX_AUTH_TOKEN`, which is Part C decision 3, and it lives only in the
  600-mode file outside the repository.
- `hf_*`, `ghp_*`/`github_pat_*`, `sk-*`, `AKIA…`, and PEM private-key headers:
  **0 hits**. One `Bearer …` hit, `tests/contract/test_model_gateway.py:771`,
  the literal `"Bearer loopback-token"` in an assertion. `CORTEX_AUTH_TOKEN=`
  with a value: 0. `BRAIN_TOKEN=` is empty everywhere it appears.
  `BRAIN_VOICE_TOKEN=` with a value: one, `bench/09/partC/smoke.txt:24`,
  `smoke-token-09c`, the dev brain's own throwaway.
- `git check-ignore -v` confirms `body/env/robot.env` (`.gitignore:21`),
  `body/env/merged.env` (22), `body/env/history/` (23), `body/env/wheels/` (24),
  `deploy/brain.env` (31) and `deploy/tts-qwen3-vc/speakers/*.pt` (34).
- **One thing was scrubbed.** Four files under `bench/09/partB/unit-diffs/`
  carried an absolute agent-scratchpad path in their `---` header (a
  `/tmp/...-<uid>/<session uuid>/scratchpad/<file>.orig`). Rewritten to
  `--- a/<file>.orig  (pre-task-09 copy)`, the convention
  `bench/05/logs/partC/adapter-fixes.diff` already uses. Diff bodies untouched.
  The tree now has 0 hits for that path prefix, its uid component, or the
  session id.
- No agent ids and no "subagent"/"Claude session" chatter in this task's files.
  The five `subagent` hits are RRRobot's own session-type vocabulary
  (`bootstrap.py:31`, `brain-core.md:161`), which is domain, not chatter.

### `silero_vad.onnx` is in the manifest now

Part C's "It is **not** in `deploy/models.lock` … Adding it there is a
one-line follow-up" is done, the way the manifest wants it: a `files` entry in
`deploy/models.md`'s JSON block, label **`vad-silero`**, root
`/home/ryan/build/silero-vad`, `include: ["silero_vad.onnx"]`, plus prose row 5
and a "Note on row 5" carrying the extraction command, the v5-not-6.x reason,
and the wheel's own sha256 as provenance.

```
$ deploy/gen-models-lock.py
wrote deploy/models.lock (70 files)
  cross-check: 35 sha256-shaped strings in the prose, every recorded manifest hash found among them
  hashed 70 files, 39,520,879,934 B (36.81 GiB) in 24.03 s wall = 1.64 GB/s

$ deploy/check-models.sh
check-models: 70/70 files OK (size only), 36.81 GiB, 0.09 s
$ deploy/check-models.sh --full --label vad-
check-models: 1/1 files OK (size + sha256), 0.00 GiB, 0.01 s, label=vad-*
```

`silero_vad.onnx`, 2,327,524 B, sha256
`2623a2953f6ff3d2c1e61740c6cdb7168133479b267dfef114a4a3cc5bdd788f` — the value
Part C recorded, re-verified. So **B.0's "49 -> 69" is now 49 -> 70** and
36.80 -> **36.81 GiB**. Locked `req`: `brain.service` runs no `check-models`
barrier so nothing can fail a boot on it, but a missing file silently costs
turn-end path 1, which is the path that fired on every smoke turn.

### Still open, not fixed here

1. **`deploy/models.md` row 4 disagrees with Part B about the STT engine.**
   The row says **1,134 MiB** on the device and **ready in 12 s**; those are the
   hand-started smoke's numbers (`10-smoke-serve.txt:48`). Under systemd it is
   **1,094 MiB** (`box-final.txt:129`, `20-cold-start-stt.txt:124`,
   `22-unit-ws-and-restart.txt:211`, three files agreeing) and **2 s**
   (`20-cold-start-stt.txt:72`). The row should say which start it is quoting.
2. **`deploy/models.md`'s task-07 text is stale.** Line 16 "All three units in
   `deploy/` are TESTED" and open item 4 "**None of the three units has ever
   been started**" — there are five units now and all five are started, enabled
   and running. Open item 4 also already contradicted line 16 before task 09.
3. **`docs/results/08-brain-slice-1.md`'s housekeeping list** (Part F) still
   says `gateway-live.txt` "now holds 23 blocks". Part B's note was corrected to
   **25** in this pass (`grep -c '^# gateway live smoke'` = 25; the medians and
   maxima it quotes all still hold over 25 — A TTFT median 0.117 s, max 0.298 s;
   B TTFT median 0.140 s, max 0.150 s; A total max 1.453 s, B total max 1.026 s).
   The Part F sentence was left for whoever owns that section.
4. **`make test` writes a new `bench/08/live/<UTC>/` directory on every run**
   whose tiers are up. That is the design (`tests/conftest.py`'s `live_out_dir`,
   `bench/08/README.md`), but it means the commit's contents grow by two files
   per verification run. Count before committing.
5. **Boot has still never been tested** (B.9 item 1). *(Part A.4's real
   rollback test was still deferred when this pass ran; it was run for real
   at 07:26–07:35Z, after Part D's turns — the record is **A.6 point 5**,
   `bench/09/partD/05-rollback.txt` and `06-rollforward.txt`.)*

## Part D: the robot talks

Written by the Part D agent, gx10-1, 2026-09-06. Raw output, the store
snapshot, the robot's own journal and the parsers are in `bench/09/partD/`;
the long form, with every quoted log line, is
**`bench/09/partD/SUMMARY.md`**, which opens with an index of that directory.
Read the index before the files: **`05-` and `06-` are each used twice**,
because the rollback (`05-rollback.txt`, `06-rollforward.txt`, the deploy
tooling's, written up in A.6 point 5) and the measurement
(`05-turn-table.txt`, `06-pi-playback.txt`, this part's) were numbered
independently. Nothing was overwritten.

**This part restarted nothing, committed nothing, and did not run
`make robot-rollback`.** The brain that spoke these turns is the one started at
06:14:10Z; the token-masking fix above is still on disk only, so the live
`brain.log` still carries the token in clear and every line quoted here and in
`bench/09/partD/` was masked by hand.

**The rollback did run afterwards, and not by this part.** At 07:26–07:35Z the
deploy tooling's own agent ran `robot_rollback.py --yes` and then
`robot_deploy.py --yes` on the same robot. Recorded here only because it moves
the robot out of the state these turns were measured in; the record belongs to
whoever ran it. What this part can verify independently, from the brain's own
log, is that the robot came back:

```
2026-09-06 07:33:30,283 INFO brain.body.server: robot robot-b166bae8 connected to session reachy
2026-09-06 07:33:51,901 INFO brain.gateway_voice.server: voice: socket open on session reachy (drive=False, vad=True)
2026-09-06 07:33:51,902 INFO brain.gateway_voice.stt: voice: STT session 12 open on ws://127.0.0.1:18801/v1/realtime
```

with `body/env/wheels/` now holding **0.2.559** (0.2.557 pruned), a fourth
history entry `20260906T073302Z-deploy.env`, and `body/deploy/robot_rollback.py`
grown a `--skip-start-app` flag and a `start_app_cmd` — because a rollback that
only restarts the daemon leaves the robot with no app at all, which is
`03-verify.txt` 4a's finding turned into code. **The record of that run is
Part A.6 point 5**, from `bench/09/partD/05-rollback.txt` and
`06-rollforward.txt`; nothing about it is left for anyone else to write.

**The measurements below are of version 0.2.558 with the 06:16:41Z `.env`,
which is what was on the robot from 07:13:36Z to 07:26Z.** The version string
is 0.2.558 and not the 0.2.557 D.1 records because a second, unintended
`make robot-deploy` at 06:23Z rebuilt and reinstalled the same source under
the script's own patch bump; it changed nothing else (`03-verify.txt` §4f —
the merged `.env` sha256, the daemon's start time and `NRestarts` are all
unmoved) and its only lasting effect was pruning the 0.2.556 wheel out of the
rollback store.

> Ryan, after the nine exchanges: **"a very solid hello world"**. Two
> complaints, both of which this part measures: **more delay in the response
> than he would like**, and **some skipping while the robot speaks**.

### D.1 The deploy record

Masked throughout: no `KEY|TOKEN|SECRET|PASSWORD` value appears here or in
`bench/09/partD/`.

| | |
|---|---|
| interfaces (`00-interfaces.txt`, 06:13:54Z) | `enP7s7` **10.0.0.42** wired, `wlP9s9` **10.0.0.44** Wi-Fi, both up. `BRAIN_HOST` became `127.0.0.1,10.0.0.44,10.0.0.42`; brain restarted 06:14:10Z; six `/health` 200 in 2 s; `NRestarts=0` |
| the address chosen, and why | from the robot, `ping 10.0.0.42` **2.353 / 3.286 / 4.354 ms**; `ping 10.0.0.44` **48.598 / 88.470 / 129.377 ms**. The robot's `eth0` is DOWN, so both go out over its `wlan0` — the difference is the GX10's own link. `.42` |
| pull (`01-pull.txt`, 06:15:45Z) | `make robot-pull-env` → `/venvs/apps_venv/lib/python3.12/.env` → `body/env/robot.env` + `body/env/history/20260906T061546Z-pull.env`. **No key-level change** against the 04:41:10Z pull (`cmp` exit 0). 39 keys set; 18 set-but-undocumented, 51 documented-but-unset against `.env.sample`'s 72 |
| deploy (`02-deploy.txt`, 06:16:10Z, `make robot-deploy YES=1`) | RRRobot commit **`eeebaf7a264073e481499570624b155f3f9b9a63`**, version bumped 0.2.556 → **0.2.557**, wheel `rrrobot-0.2.557-py3-none-any.whl`, 3,241,557 B, sha256 `a094748cbcc44f358e35b35f203339d9dbfbf185ee2a1cc68ce41d2e04ab0b62`, stocked to `body/env/wheels/` |
| the merged `.env` | three replacements, all in place, no key appended: `REACHYD_URL` → `ws://10.0.0.42:18792/robot` (line 14), `CORTEX_WS_URL` → `ws://10.0.0.42:18800/v1/realtime` (line 221), `AMBIENT_AUDIO_ENABLED` `true` → `false` (line 229). Diff rendered by `masked_diff.py`; `CORTEX_AUTH_TOKEN` sits on the line under `CORTEX_WS_URL` and is untouched and unprinted |
| verified on the robot | the written file's sha256 `24c185aa8df674bfe3cd328623a4abd473eae480e4a018b66fcc04847fc03e54` **equals** `body/env/merged.env`'s |
| daemon | `sudo -n systemctl restart reachy-mini-daemon`, exit 0, 06:16:48Z, `NRestarts=0`, control loop ~49.7 Hz, `nb_error 0` |
| app relaunch (`04-start-app.txt`, 07:13:36Z) | `POST /api/apps/start-app/rrrobot` → HTTP 200, `state: starting` → `running`. Authorised by Ryan through the planning session; it is the same call the Reachy Mini Control app makes after an update |

**Rollback: not run by this part**, and held out of the measurement window,
since running it there would have restarted the app in the middle of the turns.
It **was** run for real at 07:26Z — after these turns, by the deploy tooling's
agent — and **it is recorded in full in Part A.6 point 5**, from
`bench/09/partD/05-rollback.txt` (the rollback) and `06-rollforward.txt` (the
roll-forward). Nothing about it is outstanding; Ryan's standing rule of
2026-09-06, *"the app can restart as needed, there are no users to consider"*,
is what authorised it.

### D.2 The connect verification

From `04-start-app.txt` and `07-brain-log-window.txt`, at 07:14:

```
ESTAB 0 0   10.0.0.42:18800   10.0.0.43:38564      # the voice socket
ESTAB 0 0   10.0.0.42:18792   10.0.0.43:50278      # the body socket

2026-09-06 07:13:42,781 INFO brain.body.server: robot robot-952a2aa1 connected to session reachy
2026-09-06 07:14:04,661 INFO brain.gateway_voice.server: voice: socket open on session reachy (drive=False, vad=True)
2026-09-06 07:14:04,662 INFO brain.gateway_voice.stt: voice: STT session 2 open on ws://127.0.0.1:18801/v1/realtime
```

and from the robot's own side:

```
08:14:04.632 [INFO] rrrobot.audio_subprocess [audio]: STT via cortex -> ws://10.0.0.42:18800/v1/realtime
08:14:04.648 [INFO] rrrobot.voice.cortex_client [audio]: cortex STT WS connected (…?token=<masked>, sr=16000)
08:14:04.649 [INFO] rrrobot.audio_subprocess [audio]: TTS via cortex -> ws://10.0.0.42:18800/v1/realtime
08:14:04.655 [INFO] rrrobot.audio_subprocess [audio]: Audio subprocess ready (total init 7358 ms)
```

(BST; subtract one hour.) `/robot` connected, the converge push went out —
the earlier `probe42.py` run recorded the two frames it carries,
`{"type":"mute","muted":false}` and `{"type":"beeps","enabled":true}` — and the
STT socket opened. All three of step 2's checks pass.

**The gateway does not drive the turn, and that is correct.**
`drive=False`, so `_emit_final` returns before `submit_turn`: the gateway sends
`final` to the Pi, the Pi sends `chat.send` on `/robot`, the Pi cuts the
returning deltas with its own `clause_chunking`, and the Pi sends them back as
`tts` frames on a **second `/v1/realtime` socket it opens per reply**. Part C
chose this ("drive mode would submit it a second time") and it held. One
consequence to record: the gateway's own first-clause cutter — 6.1's "cut on
the first clause boundary, not the first sentence", `FIRST_CUT_MAX_CHARS = 70`
— is **inert on this path**; the Pi's sentence-only cut is what runs.

### D.3 The turns

**Nine, not ten.** Nine `voice: turn ended` lines, nine `runs` rows, nine Pi
`ws-speak summary` lines, all joining on `run_id`. Two of the nine were
refused by Tier A (D.5). Full table, both directions, in
`bench/09/partD/SUMMARY.md` and `05-turn-table.txt`.

`first audio *sent*` is **not recorded anywhere**: `VoiceSession.marks`
collects eight monotonic marks per turn including `first_audio` and
`last_audio`, and **nothing ever reads the dict**. The last gateway-side event
that exists is the `POST /v1/audio/speech` line; "first audio played" comes
from the robot's own 500 ms speaker-buffer sampler and is an upper bound with
500 ms of slack. Follow-up 1.

| # | run | transcript | TTFT | prompt / cached | tok | EOS→`final` | `final`→chat.send | TTFT→1st clause | EOS→1st TTS req | **EOS→1st audio played** | tail |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | `r0941a4448c2e` | Hello Reggie, how are you doing? | **6594 ms** | 14444 / **0** | 38 | 0.397 | 0.019 | 0.198 | 7.244 | **≤7.451** | 11.342 |
| 2 | `rb3456e21a3f8` | Testing one. | *400* | — | — | 0.395 | 0.013 | — | 0.496 | *never heard* | 0.439 |
| 3 | `r300ba2f51430` | Hey, how's it going? | *400* | — | — | 0.405 | 0.014 | — | 0.480 | *(overlapped t1)* | 5.379 |
| 4 | `r62452f0a90e9` | How's it going, Rich? | 244 ms | 14443 / 14112 | 32 | 0.395 | 0.009 | 1.564 | 2.220 | **≤4.778** | 5.165 |
| 5 | `r4162a735cd42` | What are you checking? | 248 ms | 14441 / 14112 | 17 | 0.392 | 0.009 | 1.262 | 1.922 | **≤3.275** | 4.789 |
| 6 | `rd74e8f322329` | You said you were going to check, so I was asking you to clarify. | 242 ms | 14452 / 14112 | 71 | 0.397 | 0.009 | 1.633 | 2.288 | **≤6.181** | 3.217 |
| 7 | `r018ef1cd6f16` | Did you figure it out? | 241 ms | 14442 / 14112 | 99 | 0.393 | 0.020 | 0.882 | 1.551 | **≤5.281** | 0.019 |
| 8 | `r27ae5cc1c759` | Help me a poem | 246 ms | 14440 / 14112 | 45 | 0.398 | 0.016 | 0.112 | 0.781 | **≤4.697** | 9.312 |
| 9 | `r217e445e60db` | I want you to write one from scratch. | 245 ms | 14445 / 14112 | 127 | 0.392 | 0.011 | 2.287 | 2.941 | **≤6.516** | 23.086 |

Seconds unless marked. `tail` is last token → last audio sent.
Every turn ended on **path 1**, reason `silence:0.35`; no turn ended early or
late by any other of the six paths, no commit watchdog fired, no `max_silence`
timeout, no barge-in was emitted by the gateway (`BRAIN_VOICE_BARGE_IN` is off;
the Pi ran its own clobber gate instead — D.5).

| | n | p50 | p95 |
|---|---:|---:|---:|
| EOS → first TTS request, all nine | 9 | 1.922 s | 5.523 s |
| EOS → first TTS request, six warm-cache turns | 6 | 2.071 s | 2.778 s |
| **EOS → first audio played on the robot** | 7 | **5.281 s** | **7.170 s** |
| EOS → first audio played, six warm-cache turns | 6 | 5.030 s | 6.432 s |

Against the brief's chain (task 06 Part C: ~0.7 s TTFT + first sentence +
~0.35 s engine), at the warm-cache p50:

| stage | reference | here |
|---|---:|---:|
| end of speech → `final` (0.350 s of it is `VAD_MIN_SILENCE_S`) | — | 0.395 s |
| `final` → chat.send (the whole Pi round trip) | — | 0.011 s |
| chat.send → TTFT | 0.700 s | **0.245 s** |
| TTFT → first clause complete | "first sentence" | 1.413 s |
| first clause → TTS request | — | 0.008 s |
| TTS request → first audio audible | 0.350 s | **≤3.653 s** |
| total | ~2.9 s | **5.030 s** |

Turn 1 is the cold-prefix outlier and nothing else: `cached 0`, TTFT 6594 ms,
against `cached 14112` and 241–248 ms on every turn after it. vLLM's own
`Prefix cache hit rate` climbs 0.0 % → 83.4 % across the window. The brain had
been restarted at 06:14:10Z and the first spoken turn paid for the whole 14.4k
prefix.

### D.4 Skipping

The Pi computes the same curve `bench/05/tts_feed.py` computed and logs it once
per utterance, keyed on the brain's `run_id`
(`audio_subprocess.py:766-772`): `behind` is the accumulated excess of chunk
arrival gap over the audio each chunk carried, `underrun_chunks` is the
PortAudio callback that found the buffer short.

| # | run | delivery window | `behind` | % | `slow`/`chunks` | `max_gap` | **underruns** |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 | `r0941a4448c2e` | 16.23 s | 1.95 s | 12 % | 3 / 114 | 1097 ms | 0 |
| 2 | `rb3456e21a3f8` | 0.37 s | 0.00 s | 0 % | 0 / 0 | 0 ms | 0 |
| 3 | `r300ba2f51430` | 5.33 s | 1.64 s | 31 % | 38 / 272 | 64 ms | 0 |
| 4 | `r62452f0a90e9` | 6.73 s | 4.18 s | 62 % | 9 / 336 | 539 ms | 0 |
| 5 | `r4162a735cd42` | 5.08 s | 3.84 s | 76 % | 9 / 298 | 557 ms | 0 |
| 6 | `rd74e8f322329` | 11.97 s | 7.97 s | 67 % | 12 / 404 | 1138 ms | 0 |
| 7 | `r018ef1cd6f16` | 11.29 s | 3.52 s | 31 % | 4 / 146 | 1122 ms | **2** |
| 8 | `r27ae5cc1c759` | 14.68 s | 10.11 s | 69 % | 34 / 630 | 2068 ms | **1** |
| 9 | `r217e445e60db` | 39.71 s | 30.19 s | **76 %** | 271 / 1618 | **3545 ms** | **4** |

**(a) The TTS container below real time — this is the cause.** The gateway's
clause queue is strictly sequential, so the wall gap between consecutive
`POST /v1/audio/speech` lines is the time to synthesise and stream one clause.
Per character, split on whether Tier A was decoding the same reply:

| Tier A | clauses | ms/char |
|---|---|---:|
| decoding | t6 c1 (69 ch, 9.76 s), t9 c2 (106, 11.60), t4 c1 (52, 5.12) | **98–141, p50 109** |
| idle | t9 c3 (135, 7.42), t9 c5 (108, 5.36), t8 c2 (106, 6.08), t8 c3 (76, 4.62), t6 c2 (38, 2.21), t5 c2 (50, 2.41) | **48–61, p50 56** |

**1.95×.** The robot's own speech rate is 13–17 chars/s, i.e. 59–77 ms/char is
real time, so the container ran at **RTF ≈ 1.4–2.4 while Tier A decoded and
RTF ≈ 0.6–0.9 once it stopped**. That is task 06 Part C's 1.62 loaded / 0.93
idle to within the noise, on the same `chunk_size: 4` image, reproduced with a
real robot. The starkest single pair is turn 9: clause 2 (106 chars) took
11.60 s with Tier A decoding; clause 3, **27 % more text** at 135 chars, took
7.42 s after it stopped.

**(b) Network — ruled out.** Ping 3.286 ms p50 over the wired `.42`; **zero**
`cortex tts audio_q full; dropping chunk` (a slow reader's signature); no
gateway send failure; `max_gap` of 0.5–3.5 s is not what a 3 ms LAN does while
dropping nothing; Pi IPC `p50 = 1575–2607 µs` throughout.

**(c) Pi playback — a symptom.** Verbatim:

```
08:17:33.279 [INFO] rrrobot.audio_subprocess [audio]: ws-speak summary seq=r217e445e60db-stream: wall=44.42s first_text_at=85ms spoken=544 chars underrun_chunks=4 buffered_at_end=0 ws_arrival[chunks=1618 slow=271 max_gap=3545ms behind=30189ms]
```

and the buffer riding the floor while the GPU is shared, then pinned at its
3000 ms high-water mark (`write()` blocking on backpressure) the moment Tier A
stops:

```
08:16:54.121 speaker-buffer: ~640 ms queued (10240 samples) | thinking=no streaming=1
08:17:06.658 speaker-buffer: ~44 ms queued (704 samples)    | thinking=no streaming=1
08:17:07.180 dispatch: stream end (seq=r217e445e60db-stream, runId=r217e445e60db)
08:17:15.679 speaker-buffer: ~3000 ms queued (48000 samples)| thinking=no streaming=0
```

No `SpeakerStream cleared`, no `predecessor wait timed out`, no `cortex tts
error`, no `MicStream input_overflow`. Caveat: PortAudio's own
`output_underflow` is DEBUG-only and a *fully* empty buffer is deliberately
neither counted nor logged (`audio/io.py:447-452`), so seven is a floor.

**No ambient load was running.** `pgrep -af loadgen` empty; no `gpu_sample.sh`,
no 1 Hz sampler, no bench process at all in `ps`. The `ledger` holds exactly
nine `model_gateway` rows in the window and every one is
`"tags": {"consumer": "turn", …}` — no ambient, no scene, no floor. Tier A's
`loggers.py:310` lines read `Running: 0` or `1`, `Waiting: 0` on every 10 s
sample from 07:14:52 to 07:17:22. **Tier B served nothing** — its log's last
line is 06:37:10. The newest `bench/08/live/` directory is `20260906T063654Z`,
forty minutes before the first turn.

**What the GPU was doing instead.** All four engines resident at once —
Tier A 55,849 MiB, Tier B 20,356 MiB, the TTS container 5,949 MiB, NeMo-Speech
1,106 MiB — and for most of every reply **Tier A was decoding the same reply
the TTS container was synthesising**. Tier A's decode splits on it too:
**10.2 and 10.9 tok/s** on the two turns where synthesis barely overlapped
against **6.7–8.2 tok/s** on the five where it did, the same sign and size as
task 06 Part C's −18.2 % and around task 08 Part E's 9.43 tok/s p50.

### D.5 Two turns Tier A refused, and one reply nobody heard

Turns 2 and 3 returned **HTTP 400 in 14 ms and 6 ms**:

```
EngineError: tier a: HTTP 400: {"error":{"message":"System message must be at the beginning.",
"type":"BadRequestError","param":null,"code":400}}
```

A defect in the brain, not in Tier A and not on the Pi.
`brain/src/brain/turn/engine.py:562-564` **appends** `system_context` as a
trailing `system` message, and Qwen3's chat template rejects a system message
that is not first (`vllm/renderers/hf.py:797` →
`chat_template_utils.py:479`, `<template>` line 110).
`docs/contracts/body-protocol-v1.md:136` specifies the field and
`body/server.py:233` reads it, so the contract and the model disagree and the
model wins.

Why those two: turn 2 is the barge-in. Ryan spoke over the robot mid-reply and
the Pi logged `clobber-gate: emit=True clobber=True tts_speech=True allow=True
reason=ok text='Testing one.'`, so
`AudioCoordinator._compose_system_context` attached a reconciliation directive
("The user spoke again while you were replying …"). The brain answered with a
run *error* rather than an exception, so the Pi's `_superseded` buffer was not
cleared and turn 3 carried the same directive into the same failure. Turn 4 was
clean and everything after it worked.

The Pi spoke its own fallback both times — `'Hmm, something hiccuped on my
end.'` / `' Mind saying that again?'` — and **the first of the two was never
heard**: `chunks=0`, and the gateway's socket for that run closed 366 ms after
the request, before any PCM came back.

### D.6 What the robot could not tell us

* **`/audio/events` on `:8765` is dead for this.** It tails the *ambient
  forwarder's* heartbeat JSONL — "RETIRED in v2" in its own docstring
  (`debug_api.py:315-331`) — whose newest row is **2026-07-15T15:00:25Z**,
  seven weeks old; and this deploy set `AMBIENT_AUDIO_ENABLED=false` anyway.
  Zero rows in the window. `/emotion/status` and `/movement/status` answer but
  are instantaneous snapshots with no timestamps and no history.
* **The Pi app has no log file.** `main.py:70-82` calls `logging.basicConfig`
  with no `filename`; everything goes to stderr and into **journald under
  `reachy-mini-daemon.service`**, double-wrapped and re-levelled to WARNING by
  the launcher, stamped `%H:%M:%S` with no date, in local time (BST). If that
  unit restarts or the journal rotates, the record is gone. Clock skew GX10 ↔
  robot measured at **< 50 ms**.
* **No per-chunk receive timestamp and no correlation id** on audio frames, so
  a Pi-side chunk cannot be matched to a specific gateway send; only the
  per-utterance aggregate exists.

### D.7 The two findings, one sentence each

**Delay.** End of speech to first audio out of the robot's speaker is a p50 of
**5.03 s** over the six warm-cache turns (5.28 s / 7.17 s p50 / p95 over all
seven turns that produced audio), and none of the three stages the GX10 owns is
at fault — the 0.35 s VAD hold plus commit is 0.395 s, the Pi round trip is
0.011 s and Tier A's TTFT is **0.245 s against task 06's 0.700 s reference** —
the overrun is **1.41 s waiting for the Pi's sentence-only cutter to complete a
first clause out of a 6.7–10.9 tok/s decode, plus ≤3.65 s of TTS engine
first-audio latency against the 0.35 s the chain reference budgets**, with one
6.59 s outlier on turn 1 that is the cold prefix cache (`cached 0` against
`cached 14112` on every turn after it).

**Skipping.** The robot's speaker ran dry **7 times across 3 of the 9 turns**,
all three the longest replies, because audio arrived behind the playback clock
by **12–76 % of every delivery window** (`behind` 30.19 s of a 39.71 s window
on turn 9, `max_gap` 3545 ms), and the deficit is the TTS container — not the
network and not the Pi: it needs **109 ms per character while Tier A decodes
the same reply and 56 ms per character once it stops** (1.95×, against a
59–77 ms/char real-time rate, i.e. RTF ≈ 1.4–2.4 versus 0.6–0.9), reproducing
task 06 Part C's shared-GPU finding (RTF 1.62 loaded, 0.93 idle, 9 of 10 turns
underrunning) on the live robot **with no ambient load running at all**.

## Acceptance

### The brief's five bullets

| # | criterion | verdict | evidence |
|---|---|---|---|
| 1 | **Part A**: both `make` targets work in dry-run; a real pull with its masked diff; a real deploy if the key existed, **with rollback tested once** | **PASS**, with the last clause recorded elsewhere | Dry runs: `bench/09/partA/03-dryrun-*`, `09-dryrun-three-overrides.txt`. Real pull ×2 (04:41:10Z, 06:15:45Z), masked diff in `partD/01-pull.txt`, byte-identical (`cmp` 0). Real deploy 06:16:10Z, wheel 0.2.557, sha256 `a094748c…04ab0b62`, robot `.env` sha256 matched `merged.env`. **The rollback was run once, at 07:26Z, after these turns and not by this part** — it reinstalled the stored wheel, restored `20260906T061546Z-pull.env`, restarted the daemon and started the app again; the re-deploy at 07:33Z put the robot back on 0.2.559 with the three overrides, and the brain logged the reconnect at 07:33:30Z. **That transcript is written up in Part A.6 point 5**, from `bench/09/partD/05-rollback.txt` and `06-rollforward.txt` |
| 2 | **Part B**: both units installed, enabled, cold start recorded | **PASS** | `stt-nemo-speech.service` **2 s** to `/health` 200 (twice), enabled; `brain.service` **1 s**, enabled 04:53:29Z, `NRestarts=0` on both, prefix aligned 13137 → 14400 by systemd with no flag |
| 3 | **Part C**: contract and rules tests pass; `make test` and `make lint` clean | **PASS** | `make test` **303 passed** after the token-masking pass (273 → 286 → 303), `make lint` **All checks passed!**. 35 contract + 48 rules + 13 emotion-tag + 17 masking tests |
| 4 | **Part D**: ten spoken turns recorded with the table | **PARTIAL** | **Nine spoken turns, not the brief's ten** — that is the whole reason this bullet is not a PASS. Ryan spoke nine exchanges 07:14:32–07:17:33Z and the session ended there; nine `voice: turn ended` lines, nine `runs` rows and nine Pi `ws-speak summary` lines all agree, joined on `run_id` (D.3). All nine are in the table, both directions, with the robot's own playback record beside them, and the p50/p95 are taken over the seven that produced audio rather than the ten the brief assumed. **Two of the nine were refused by Tier A** with an HTTP 400 the brain caused (D.5, finding 10) — so seven turns carry a full chain measurement. Follow-up 6 says what a tenth would take: fix the trailing `system_context` (follow-up 2) and re-run the two refusals |
| 5 | the results file names every module with its line count | **PASS** | the table below, plus Part A's and Part C's own |

### Module line counts

**`brain/src/brain/gateway_voice/`** — `wc -l`, and the same files with blank
lines, comments and docstrings removed:

| file | `wc -l` | code only |
|---|---:|---:|
| `turn_end.py` | 533 | 320 |
| `session.py` | 530 | 374 |
| `tts.py` | 401 | 244 |
| `stt.py` | 342 | 207 |
| `vad.py` | 276 | 175 |
| `protocol.py` | 214 | 96 |
| `server.py` | 183 | 127 |
| `config.py` | 140 | 85 |
| `__init__.py` | 103 | 68 |
| **total** | **2,722** | **1,696** |

Re-counted with `wc -l` at commit time. (`session.py` and `server.py` are 530
and 183 today against Part C's recorded 516 and 175: the token-masking pass and
the cue-strip pass both landed in them, taking the total from Part C's 2,700 to
**2,722**. Nothing was edited in Part D.) **The "code only" column is Part C's
own measurement carried forward and was NOT re-derived for the files edited
after it** — that convention (blank lines, comments and docstrings removed) is
not reproducible from the file alone, so `wc -l` is the authoritative column
here and the second one is a Part C snapshot.

Supporting, `wc -l` at commit time, with Part C's figure in brackets where it
has moved:

| file | `wc -l` |
|---|---:|
| `brain/src/brain/app.py` | **645** (Part C recorded 508 (+109); the token-masking pass added the rest) |
| `brain/src/brain/context/emotion_tags.py` | **350** (Part C's table said 258; the file as committed is 350) |
| `brain/src/brain/context/__init__.py` | +14 |
| `tests/contract/test_voice_protocol_v1.py` | **789** (Part C's 759 + the two masking tests) |
| `tests/rules/test_turn_end.py` | 473 |
| `tests/rules/test_emotion_tags.py` | **239** (the cue pass, 13 tests) |
| `tests/test_log_masking.py` | **159** (the token-masking pass, 15 tests) |

**`body/deploy/`**, from Part A:

| file | lines |
|---|---:|
| `_common.py` | 312 |
| `robot_deploy.py` | 337 |
| `robot_rollback.py` | **184** (Part A's 155 + the start-app step, A.6 point 5) |
| `robot_env.py` | 135 |
| `masked_diff.py` | 52 |
| `README.md` | **200** (Part A's 166 + the "Restarts" section) |
| `body/env/overrides.env` | **57** (3 overrides; Part A's table said 26 and the review pass 42 — the file gained the 10.0.0.42-not-.44 rationale in Part D) |
| **code total** | **1,020** |

Part D added no production code. It added
`bench/09/partD/parse_brain_log.py` (≈130), `parse_pi_log.py` (≈45) and
`turn_table.py` (≈75), all analysis-only.

### Ryan's parts

| | status |
|---|---|
| SSH access to `pollen@10.0.0.43` | **done** 2026-09-06. First use failed on `Host key verification failed` (10.0.0.43 absent from `known_hosts`, no `~/.ssh/config`), fixed by `StrictHostKeyChecking=accept-new` in the deploy tooling. No key was generated |
| present for the deploy, and the ten turns spoken (brief's Part D.3) | **done**. Deploy 06:16Z with his consent relayed through the planning session; app relaunch authorised and made 07:13:36Z; **nine** exchanges spoken 07:14:32–07:17:33Z |
| the persona files (task 08's ask) | **still outstanding**. The prompts under `prompts/` are the placeholders, which is why follow-up 1 of the cue pass is still open |
| the second restart (rollback test) | **answered and done**. Ryan's standing rule of 2026-09-06 — *"the app can restart as needed, there are no users to consider"* — replaced the ask; the rollback ran 07:26:49Z and the roll-forward 07:32:50Z (A.6 point 5, `bench/09/partD/05-rollback.txt`, `06-rollforward.txt`) |

### Findings for other briefs

1. **NeMo-Speech.cpp has a server mode.** Task 04 recorded that it had none.
   `deploy/stt-nemo-speech.service` runs `nemo-speech serve` on
   `127.0.0.1:18801` and reached `/health` 200 in **2 s**, twice, with no edit
   to the unit. Task 04's conclusion should be corrected where it is quoted.
2. **The gateway's `partial` frames are incremental in this runtime**, not
   cumulative as the contract writes them; the accumulator lives in
   `stt.py`. Recorded in Part C's "Differences from the brief and the
   contract"; anything reading the contract for a future consumer needs the
   accumulator too.
3. **The voice token was written in clear text to `brain.log`**, once per
   handshake, because uvicorn logs the WebSocket request line through the
   *error* logger with the path (query string included) as a `%s` **arg**.
   Fixed on disk (`mask_secrets`, `TokenMaskingFilter`, `install_token_masking`
   in `app.py`, filters on both the loggers and their handlers because
   `uvicorn.Config.__init__` runs its own `dictConfig`), **not yet in the
   running process** — it starts at the next brain restart, and the historical
   log still holds the token. Any brief that ships a token over a query string
   inherits this.
4. **`/robot` is open on the LAN.** `BRAIN_TOKEN` is empty and an unset token
   means "accept every connection", so a bare `websockets.connect` to
   `ws://10.0.0.42:18792/robot` gets the live body socket and its converge
   frames. Left open deliberately: the robot's `REACHYD_TOKEN` is also empty,
   so both sides must be set in one step. `/v1/realtime` **is** authenticated
   (no token and a wrong token are both HTTP 403 — `close(4401)` before
   `accept()`, which contract ambiguity 2 predicted).
5. **10.0.0.42 versus 10.0.0.44 is a 27× latency difference from the robot.**
   Wired `enP7s7` **3.286 ms** p50, Wi-Fi `wlP9s9` **88.470 ms** p50, both
   measured from `pollen@10.0.0.43` with `ping -c 5`. Every brief that names
   a GX10 address should name **10.0.0.42**; `overrides.env` had staged `.44`
   and Part D changed it.
6. **The Pi app does not restart with the daemon.** `deploy_to_robot_mac.sh`
   ends by restarting `reachy-mini-daemon`, which tears the app down and does
   **not** bring it back (`/api/apps/startup-app` → `{"startup_app": null}`).
   The app must be relaunched from the Reachy Mini Control app, or with
   `POST /api/apps/start-app/rrrobot` — a state change, so it needs Ryan.
   Any brief that deploys must budget for this step.
7. **`[thinking]` and a leading `SAY:` reach the speaker.** Closed on the brain
   side by the cue pass (a closed, enumerated set of bare cues; `SAY:` only at
   the reply's head; every *other* bracketed word is a deliberate free-form
   voice cue and is left alone), recorded as `ledger` rows with
   `source='gateway'`, `{"event": "stripped_cues", …}`. **Zero such rows in
   Part D's nine turns**, so the placeholder prompts did not emit one this
   time; the real fix is prompt-side and needs Ryan's persona files.
8. **The delay is the TTS engine's in-turn first-audio latency, not the brain**
   (D.7, sentence 1). Tier A's TTFT on a warm prefix is 0.245 s — 3× better
   than the chain reference and better than task 08's 0.558 s.
9. **The skipping is the TTS container below real time while Tier A shares the
   GPU** (D.7, sentence 2): 109 ms/char loaded against 56 ms/char idle, RTF
   ≈ 1.4–2.4 against 0.6–0.9. Decision 17's `chunk_size: 4` is still the
   configuration in service, and task 06 Part C's warning about it is now an
   observation on the robot.
10. **A trailing `system` message is fatal on Tier A.** `system_context` from
    `chat.send`, which `docs/contracts/body-protocol-v1.md:136` mandates, is
    appended by `engine.py:562-564` and Qwen3's chat template rejects it —
    HTTP 400, "System message must be at the beginning" (D.5). It costs a whole
    turn every time the user barges in, and it cost two here.
11. **A cold prefix costs 6.6 s on the first turn after a brain restart.**
    `cached 0` on turn 1 against `cached 14112` on every turn after it. Any
    brief that restarts the brain in front of a user should warm the prefix
    first.
12. **The gateway records nothing per turn beyond three log lines.**
    `VoiceSession.marks` is written and never read; there is no per-turn record
    in the store, and the brief's own "first audio sent, last audio sent" could
    not be answered from the GX10 at all. Every timing above that involves
    audio came from the *robot's* journal.
13. **The Pi opens a second `/v1/realtime` socket per reply**, and the gateway
    opens a full NeMo STT session for each one and never uses it — nine wasted
    sessions in three minutes.
14. **The robot's `/audio/events` debug endpoint is not an audio-event
    endpoint.** It tails the ambient forwarder's heartbeat file, retired in v2,
    stale since 2026-07-15. `bench/07/partB/endpoints.md` describes it
    correctly; anything planning to use it for playback telemetry cannot.
15. **A stale `.env` silently re-homes the robot to another brain, and one was
    listening.** The rollback restored `REACHYD_URL=ws://10.0.0.6:18792/robot`,
    and **10.0.0.6 is up and serving `/robot`**: the Pi opened the body socket
    to it 7 s after launch and logged `BrainTransport connected` /
    `Brain (reachyd) connected`, so for ~90 s the robot's body belonged to a
    *different* brain on this LAN — accepted **with no credential asked for on
    either end**, because `/robot` has no token (finding 4). The `.env` is the
    only thing deciding which brain owns this robot and there is no identity
    check on either side. `bench/09/partD/05-rollback.txt` §5f.
16. **The robot is still wired to 10.0.0.6 for wide-face detection.**
    `FACE_WIDE_SERVICE_URL=http://10.0.0.6:18791/faces.json` with
    `FACE_WIDE_SERVICE_TOKEN` set and `ENABLE_FACE_TRACKING=true`; the
    overrides deliberately do not touch it (like `AMBIENT_WS_URL`), so it
    survives every deploy, and after the roll-forward the Pi logged
    `WideFaceClient started (url=http://10.0.0.6:18791/faces.json, 4.0 Hz)`.
    10.0.0.6 answers, so this is not an error state — it is a second live
    dependency on the pre-Hexapod host that the rewrite has not yet taken
    over, and it polls at 4 Hz. `bench/09/partD/06-rollforward.txt` §6f.
17. **`make robot-rollback` cannot yet be trusted to leave the app running.**
    Its new start-app POST fires ~1 s after `systemctl restart` returns, and
    the daemon's HTTP server needs ~12 s, so it returned **HTTP 000** on its
    first real run. Recorded, not fixed. Follow-up 7.

### Follow-ups

1. **Emit `VoiceSession.marks`.** One `ledger` row per turn, `source='gateway'`,
   with the eight marks it already collects plus the PCM byte count — that
   alone would have made this whole part a SQL query instead of a journal
   archaeology exercise. It needs no schema change (`ledger` is `source` +
   `json`, the same door the cue record went through).
2. **Fix the trailing system message** (finding 10): merge `system_context`
   into the leading system message, or send it as a `user` turn. Add a test
   that submits a `chat.send` carrying `system_context` against live Tier A —
   the existing tests use a stub and never saw this.
3. **CLOSED. The rollback has a real transcript** (07:26–07:35Z) and it exposed
   a defect the dry run could not: a rollback that only restarts the daemon
   leaves the robot with **no app running**, because the daemon starts none of
   its own. `robot_rollback.py` gained `start_app_cmd` and `--skip-start-app`
   for it. The write-up is **A.6 point 5**; Part A.4's "deferred to Part D" and
   the review pass's "still open" item both point there now. What the run left
   open is follow-up 7 below (the start-app POST races the daemon).
4. **Set `BRAIN_TOKEN` and the robot's `REACHYD_TOKEN` to the same value in one
   step** (finding 4), and **restart the brain** to activate the token mask
   (finding 3) — one restart can carry both, and the scrub command for the
   historical log is in the token-masking section above.
5. **Decide what to do about the shared GPU during a reply.** The 6.1 rule that
   ambient consumers yield during a spoken reply does not help here: there were
   no ambient consumers, and the thing competing with the TTS container was
   Tier A decoding the same sentence. The levers are the TTS chunk size
   (task 06 Part C: "small chunks buy first audio and spend robustness, and
   this box has no headroom to spend"), a reply-length budget, or scheduling
   the two engines against each other.
6. **The tenth turn.** Nine were spoken. If ten matter, the two Tier A refusals
   should be re-run after follow-up 2 and the count re-taken.
7. **Make `robot_rollback.py`'s start-app POST wait for the daemon**
   (finding 17). It fires ~1 s after `systemctl restart reachy-mini-daemon`
   returns; the daemon's HTTP API was measured ~12 s behind that, so the POST
   came back `HTTP 000` and the app stayed down until a second POST was issued
   by hand at +41 s. Fix: poll `/api/daemon/status` (or
   `/api/apps/current-app-status`) until it answers, with a bounded deadline,
   before posting. Until then, `make robot-rollback` must be followed by
   `curl -s http://<robot>:8000/api/apps/current-app-status` and a re-POST if
   it is `null` — which is what `body/deploy/README.md` "Restarts" now says.
   The same race will bite `robot_deploy.py` the day a start-app step is added
   there; it has none today, which is why `04-start-app.txt`'s POST is a
   hand-issued step in the record rather than part of the tool.
   `bench/09/partD/05-rollback.txt` §5c and its follow-up 1.
8. **Emit a per-turn gateway record so the next Part D is a SQL query**
   (findings 12 and 13, follow-up 1) — and while that is being written, drop
   the unused NeMo STT session the gateway opens for every Pi TTS socket.

## Pre-commit gate

Run on `gx10-1`, 2026-09-06, on the tree exactly as it is being committed.
Nothing was restarted, no engine flag was touched, and no measurement above
was changed by it — this section only records that the gate was run.

**Tests and lint.**

```
$ make test
303 passed, 2 warnings in 16.07s
$ make lint
All checks passed!
```

303 is the number the token-masking pass left (273 → 286 → 303) and it is
reproduced here unchanged.

**Units.** `systemd-analyze --user verify` is silent (rc 0) on both
`deploy/brain.service` and `deploy/stt-nemo-speech.service`. All five units
are `active`/`running` with `NRestarts=0` and **none was restarted for this
pass**:

```
brain.service            active running   since 2026-09-06 06:14:10 UTC
stt-nemo-speech.service  active running   since 2026-09-06 05:57:07 UTC
tier-a-vllm.service      active running   since 2026-09-06 05:51:50 UTC
tier-b-vllm.service      active running   since 2026-09-06 05:54:53 UTC
tts-qwen3-vc.service     active running   since 2026-09-06 05:56:31 UTC
```

**What is on disk but not yet in the running process.** The brain's
`ActiveEnterTimestamp` is **06:14:10Z**, which is *before* both later passes,
so the running `brain.service` still carries the code Part D measured:

* **the token mask** (`mask_secrets`, `TokenMaskingFilter`,
  `install_token_masking` in `brain/src/brain/app.py`) is on disk and takes
  effect at the **next brain restart**; until then `~/.local/state/hexapod/log/`
  `brain.log` keeps writing the voice token in clear, and the historical file
  still holds it. The scrub command is in "Token masking (pre-restart fix)".
* **the rollback's start-app step** (`start_app_cmd`, `--skip-start-app` in
  `body/deploy/robot_rollback.py`) is on disk and already ran once for real —
  it is a script, not a service, so it has no restart to wait for.

Follow-up 4 still stands: one brain restart activates the mask, and the same
restart is where `BRAIN_TOKEN` should be set.

**Secrets.** The commit candidate set — `git ls-files` plus
`git ls-files --others --exclude-standard`, **2,691 files** — was re-swept for
**every value** in `body/env/robot.env` (39 keys) and
`~/.config/hexapod/brain.env` (22 keys). No value was printed at any point;
only counts were taken.

| | |
|---|---|
| `CORTEX_AUTH_TOKEN` (43 chars) | **0 hits** |
| `FACE_WIDE_SERVICE_TOKEN` (48 chars) | **0 hits** |
| `BRAIN_VOICE_TOKEN` (43 chars, `~/.config/hexapod/brain.env`) | **0 hits** |
| `REACHYD_TOKEN`, `BRAIN_TOKEN` | empty on both sides; nothing to leak |
| `token=<20+ chars>` | 0 real hits (2 false positives: `words_per_token=WORDS_PER_TOKEN` in `bench/05/tts_feed.py` and `bench/06/tts_feed.py`, neither modified by this commit) |
| `Bearer <20+ chars>`, `hf_*`, `ghp_*`/`github_pat_*`, `sk-*`, `AKIA…`, PEM private-key headers | **0 hits** |
| agent-id UUIDs, `/tmp/claude…`, scratchpad paths | **0 hits** in this task's files. The 48 UUID-shaped strings elsewhere are GPU and machine UUIDs in `bench/01`–`bench/03`, untouched by this commit; the one "scratchpad" string in this file is the review pass's own record of the path it scrubbed, written as a redacted shape |
| `subagent` / "Claude session" chatter | none in this task's files. The `subagent` hits are RRRobot's own session-type vocabulary (`bootstrap.py`, `docs/rules/brain-core.md`) and this file's record of that finding |

The non-secret values that *do* appear are the ones the record is made of: the
two robot URLs, the wide-face URL (finding 16), the EOU model path, the store
and prompts paths, and the tier URLs. All are in the masked-diff tables and the
bench transcripts by design; the masking rule covers `KEY|TOKEN|SECRET|PASSWORD`
and every such key rendered as `<masked:N chars>`.

`git check-ignore -v` confirms all six, unchanged: `body/env/robot.env`
(`.gitignore:21`), `body/env/merged.env` (22), `body/env/history/` (23),
`body/env/wheels/` (24), `deploy/brain.env` (31),
`deploy/tts-qwen3-vc/speakers/*.pt` (34).
