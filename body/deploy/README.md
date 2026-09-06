# `body/deploy/` — deploying the Pi app to the Reachy from the GX10

Task 09 Part A. Four stdlib-only scripts and three `make` targets that drive
RRRobot's own `robot/deploy_to_robot_mac.sh` rather than reimplementing it.
The one thing they take away from that script is the `.env`: the robot's live
file is pulled first, and what goes back is that file with two URLs changed.

Nothing here imports RRRobot. Nothing here needs `uv sync` to have run — a
deploy has to work before and after the workspace is built, so `python3` on
`PATH` is enough.

```
robot_env.py       make robot-pull-env    read-only on the robot
robot_deploy.py    make robot-deploy      the only target that writes to it
robot_rollback.py  make robot-rollback    previous wheel + previous .env
masked_diff.py     (helper)               a unified diff that masks secrets
_common.py         (helper)               paths, masking, .env parsing, ssh
```

## Why the `.env` is pulled first

`deploy_to_robot_mac.sh:351-366` syncs **the repository's** `.env` over the
robot's live one on every run unless `-SkipEnv` is passed. RRRobot's own
README says so in as many words (`robot/README.md:259-261`, "Env gotcha"):
anything set only on the Pi dies at the next deploy. The robot's file has 39
keys; RRRobot's `.env.sample` documents 72, only 21 of which the robot sets, and 18 of
the robot's keys are in neither. So:

1. `make robot-pull-env` copies `<apps_venv>/lib/python3.x/.env` down.
2. `make robot-deploy` always passes `-SkipEnv`, and writes the merged file
   itself: the pulled file, with `body/env/overrides.env` applied as key
   replacements. Comments, blank lines, section banners and every unmentioned
   key survive byte for byte.
3. `robot-deploy` refuses to run at all if no pull exists.

## Masking

A value whose key matches `KEY|TOKEN|SECRET|PASSWORD` is never printed — not
in a diff, not in a log, not in the results file. Comparison still runs on the
real bytes, so "changed" is reported; only the rendering is masked, as
`<masked:43 chars>`. A length, deliberately, and not a hash: a short hash of a
low-entropy value is guessable, and these strings end up in a committed file.

Do not reach for `diff -u` on these files. Its three lines of context print
neighbouring keys in full, and in the robot's file `CORTEX_AUTH_TOKEN` sits on
the line directly under `CORTEX_WS_URL`. Use `masked_diff.py`, which masks
before it diffs.

Two keys mask that arguably should not: `SEMANTIC_ENDPOINTER_TOKENIZER_PATH`
and `SEMANTIC_ENDPOINTER_MODEL_PATH`'s sibling — "TOKENIZER" contains "TOKEN".
Over-masking a path costs nothing; loosening the rule to fix it could cost a
token, so the rule stays literal.

## Usage

```bash
export PATH=$HOME/.local/bin:$PATH        # uv, for robot-build-wheel

make robot-pull-env                        # read-only; do this first, always
make robot-deploy DRY=1                    # prints every command, runs none
make robot-deploy                          # asks before writing the .env
make robot-deploy YES=1                    # no prompt (CI / scripted)
make robot-rollback DRY=1
make robot-build-wheel                     # uv build only; robot untouched

make robot-deploy ARGS="--full-install"    # any pass-through flag
```

`DRY=1` → `--dry-run`, `YES=1` → `--yes`, `ARGS=…` → anything else.
`RRROBOT_SSH_KEY` defaults to `~/.ssh/id_ed25519` (the GX10 key authorised for
`pollen@10.0.0.43`); the script's own default, `~/.ssh/reachy_robot`, does not
exist on this box. `RRROBOT_ROOT` defaults to `~/Repos/RRRobot/robot`.

Under `--dry-run`, read-only lookups on the robot **still run** — resolving
`python3.x` under the apps venv is what lets the dry run print the real `scp`
path it would have used. They are labelled `read-only $` instead of `DRY-RUN $`.

## Flags

Every pass-through flag below is off by default, which is `deploy_to_robot_mac.sh`'s
own default. Line numbers are that script at `fae7481` (byte-identical at
`eeebaf7`).

| Flag | Script flag | Line | What it stops |
|---|---|---|---|
| `--full-install` | `-FullInstall` | 188-195 | (opt **in**) pip with deps instead of `--no-deps` |
| `--skip-eou` | `-SkipEou` | 212-261 | the 160 MB EOU model + `.opt.onnx` upload and the `tokenizers` install |
| `--redeploy-eou` | `-RedeployEou` | 223-224 | (opt **in**) forces the upload even when the robot has it |
| `--skip-antenna-pid` | `-SkipAntennaPid` | 268-283 | the `hardware_config.yaml` motor-PID patch |
| `--antenna-pid P,I,D` | `-AntennaPid` | 63 | default `100,0,20` |
| `--stewart-pid P,I,D` | `-StewartPid` | 64 | default `300,0,0` (upstream) |
| `--body-pid P,I,D` | `-BodyPid` | 65 | default `200,0,0` (upstream) |
| `--skip-cap` | `-SkipCap` | 290-308 | the `sudo setcap cap_sys_nice=eip` on the venv python |
| `--skip-camera-override` | `-SkipCameraOverride` | 315-332 | the four-file daemon camera-resolution override |
| `--camera-mode NAME` | `-CameraMode` | 70 | default `R2304x1296at30fps` |
| `--skip-coral` | `-SkipCoral` | 341-349 | the libedgetpu + `coral-venv` install |
| `--skip-daemon-restart` | `-SkipDaemonRestart` | 373-381 | the `systemctl restart reachy-mini-daemon` |
| `--robot-host` / `--robot-user` / `--apps-venv` / `--ssh-key` | same | 43-46 | — |
| `--python PATH` | `$PYTHON` | 125-126 | the interpreter the wheel is built with |

Two flags this tool sets on its own and does not expose:

- **`-SkipEnv`, always.** The `.env` is written here instead. See above.
- **`-SkipDaemonRestart`, always** — and then the restart is issued from here,
  after the env write. The script restarts at line 377, which is *before* this
  tool would have written the new `.env`, and the app reads the env at startup.
  The restart is **moved, not dropped**; `--skip-daemon-restart` drops it.

Restarting the daemon is not the same as restarting the app. Both the script
and this tool end by telling you to relaunch RRRobot from the Reachy Mini
Control app — pip swaps the files on disk, but a running process keeps the old
code in memory.

## Restarts

Ryan's standing rule, **2026-09-06**:

> the app can restart as needed, there are no users to consider

So no target here needs coordinating before it takes the robot's app down, and
`YES=1` is the normal way to run them. Nothing in this directory asks anyone's
permission beyond `_common.confirm`, which `--yes` answers.

What the restart actually costs, measured over a real rollback and
roll-forward on 2026-09-06 (`bench/09/partD/05-rollback.txt`,
`06-rollforward.txt`): the robot drops off the brain ~10 s after the target
starts, and it is back on both sockets ~60 s after the next deploy starts.

Three things follow from that, and they are the whole reason this section
exists:

1. **`systemctl restart reachy-mini-daemon` takes the app down and starts
   none.** No auto-start app is configured (`/api/apps/startup-app` is null),
   so after the restart the robot is running no app at all until something
   starts one. The launch button in the Reachy Mini Control app is
   `POST http://<robot>:8000/api/apps/start-app/rrrobot`.
2. **`robot-rollback` issues that POST itself**; `--skip-start-app` suppresses
   it and leaves the robot with no app. `robot-deploy` does **not** — it still
   ends by telling you to relaunch, so a deploy needs the POST (or the app) by
   hand.
3. **The POST races the daemon.** `systemctl restart` returns when systemd has
   the unit, not when the daemon's HTTP server is listening; measured, the API
   was ~12 s behind it, and the rollback's own POST came back `HTTP 000` on its
   first real run. Always check `curl -s http://<robot>:8000/api/apps/current-app-status`
   afterwards and re-POST if it is `null`. Fixing this properly — wait for
   `/api/daemon/status` before posting — is an open follow-up.

## Rollback

`body/env/wheels/` keeps the last two wheels actually deployed;
`body/env/history/` keeps every `.env` ever pulled (`<UTC>-pull.env`) or
deployed (`<UTC>-deploy.env`). `make robot-rollback` takes the **second
newest** of each, because the newest is what is on the robot now. It refuses
when only one is on record rather than inventing a previous state; name one
explicitly with `--wheel` / `--env`. `--wheel-only` and `--env-only` split the
two halves.

The motor PID patch, the `CAP_SYS_NICE` grant, the camera override and the
Coral runtime are **not** rolled back. All four are idempotent re-applications
of a fixed configuration rather than versioned artifacts, so there is no
previous state to restore.

## Windows fallback

`robot/deploy_to_robot.bat` performs the same steps from `C:\Repos\RRRobot\robot`
and takes the same PascalCase flags — same defaults, same order, same side
effects, minus `-SshKey` (it uses whatever the agent offers) and with
`ROBOT_HOST` defaulting to `reachy-mini.local` instead of `10.0.0.43`
(`.bat:35`, vs `.sh:43`). Line numbers there: `.env` sync 416-439, EOU 165-238,
motor PID 261-289, `CAP_SYS_NICE` 291-343, camera override 345-394, Coral
396-413, daemon restart 443-463, version bump 116-122.

**The pulled `.env` must be copied into that tree first.** The `.bat` has no
equivalent of this repo's merge step: it syncs `%REPO_ROOT%\.env` — the file
next to `pyproject.toml` — over the robot's live one (`.bat:416-439`). Running
it against a stale or absent repo `.env` is exactly the loss `robot-pull-env`
exists to prevent.

```bat
REM 1. On the GX10: make robot-pull-env, then merge and copy the result over.
REM    body\env\merged.env is what make robot-deploy would have written.
copy \path\to\Hexapod\body\env\merged.env C:\Repos\RRRobot\robot\.env

REM 2. Then deploy WITHOUT -SkipEnv, so the .bat syncs the file you just placed.
cd C:\Repos\RRRobot\robot
deploy_to_robot.bat -RobotHost 10.0.0.43

REM Or, to leave the robot's .env completely alone:
deploy_to_robot.bat -RobotHost 10.0.0.43 -SkipEnv
```

The `.bat` needs `%REPO_ROOT%\.venv\Scripts\python.exe` and exits if it is
absent (`.bat:101-105`); the `.sh` falls back to `$PYTHON` then `python3`.

## What is gitignored

`body/env/robot.env`, `body/env/merged.env`, `body/env/history/` and
`body/env/wheels/`. `body/env/overrides.env` is **tracked** — it holds two
URLs and no secret, and it is the whole record of what this repo changes on
the robot.
