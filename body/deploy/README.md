# `body/deploy/` — deploying the Pi app to the Reachy from the GX10

Task 09 Part A. Four stdlib-only scripts and three `make` targets that drive
RRRobot's own `robot/deploy_to_robot_mac.sh` rather than reimplementing it.
The one thing they take away from that script is the `.env`: the robot's live
file is pulled first, and what goes back is that file with two URLs, one flag
and one token changed — the token by reference, never as a value in this repo
(see **The secrets file**).

Nothing here imports RRRobot. Nothing here needs `uv sync` to have run — a
deploy has to work before and after the workspace is built, so `python3` on
`PATH` is enough.

```
robot_env.py       make robot-pull-env    read-only on the robot
robot_deploy.py    make robot-deploy      the only target that writes to it
robot_rollback.py  make robot-rollback    previous wheel + previous .env
masked_diff.py     (helper)               a unified diff that masks secrets
daemon_api.py      (helper)               wait for the daemon, start the app,
                                          wait for it to run (task 10 A.4)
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

## The secrets file

Task 10 Part B. `body/env/overrides.env` is **tracked**, and one of the keys it
now has to set is a credential: `REACHYD_TOKEN`, what the Pi presents on the
brain's `/robot` socket. The tracked file holds a *reference*, never a value:

```
REACHYD_TOKEN=@secret:REACHYD_TOKEN
```

`@secret:NAME` is resolved from `~/.config/hexapod/robot-secrets.env` — outside
the repository, mode 600 — in `robot-deploy`'s **preflight**, before the wheel
is built, so a broken reference costs nothing. Rules, all of them enforced in
code (`_common.check_no_literal_secrets`, `read_secrets`, `resolve_secret_refs`)
and pinned in `tests/deploy/test_secret_refs.py`:

| rule | what happens |
|---|---|
| only an anchored, whole-value `@secret:NAME` is a reference | anything else, `@` included, is data |
| the secrets file is missing | hard exit |
| it is group- or world-readable | hard exit, with the `chmod 600` to run |
| it does not define `NAME`, or defines it empty | hard exit, listing what it does define |
| a key matching `KEY\|TOKEN\|SECRET\|PASSWORD` in `overrides.env` carries a literal | hard exit |

The last row is the one that matters most: it turns `overrides.env`'s own first
line ("it never holds a secret") from a promise into a check.

**The resolved value is never printed.** It goes into exactly two files, both
0600 — `body/env/merged.env` and `body/env/history/<UTC>-deploy.env` — and onto
the robot at `<apps_venv>/lib/python3.x/.env`, also 0600. Every line the tools
print masks it, because `REACHYD_TOKEN` matches the masking rule and renders as
`<masked:43 chars>`. That is asserted, not assumed:
`test_the_resolved_value_is_masked_in_the_deploy_diff` runs the real
parse → resolve → merge → diff path with a known token and greps the output for
it. A dry run is no exception: `make robot-deploy DRY=1` writes `merged.env`
with the real value in it (0600, gitignored) and prints the same masked diff.

`$HEXAPOD_SECRETS_FILE` overrides the path; the tests use it rather than `$HOME`.

### Creating it

```bash
umask 077
mkdir -p ~/.config/hexapod
python3 -c 'import secrets; print("REACHYD_TOKEN=" + secrets.token_urlsafe(32))' \
    > ~/.config/hexapod/robot-secrets.env
chmod 600 ~/.config/hexapod/robot-secrets.env
```

Do not echo the value. To check it without printing it:

```bash
awk -F= '{print $1, "len=" length($2)}' ~/.config/hexapod/robot-secrets.env
```

### Rotating it

The `/robot` token is one value on **two** machines: `BRAIN_TOKEN` in
`~/.config/hexapod/brain.env` on the GX10 and `REACHYD_TOKEN` in the robot's
`.env`. They must match, and while they do not, the brain accepts the Pi's
socket and immediately closes it 4401 — which resets the Pi's backoff, so it
reconnects **once a second, forever**
(`bench/10/partB/00-token-carriers.md` section 4b). That is the symptom of a
half-done rotation, and it is why the two writes go together:

1. Generate one new value and write it to **both** files without printing it:

   ```bash
   python3 - <<'PY'
   import pathlib, re, secrets
   tok = secrets.token_urlsafe(32)
   cfg = pathlib.Path.home() / ".config" / "hexapod"
   brain = cfg / "brain.env"
   brain.write_text(re.sub(r"(?m)^BRAIN_TOKEN=.*$", "BRAIN_TOKEN=" + tok,
                           brain.read_text()))
   brain.chmod(0o600)
   sec = cfg / "robot-secrets.env"
   sec.write_text(re.sub(r"(?m)^REACHYD_TOKEN=.*$", "REACHYD_TOKEN=" + tok,
                         sec.read_text()))
   sec.chmod(0o600)
   print("both written, len =", len(tok))
   PY
   ```

   `BRAIN_VOICE_TOKEN` is a **different** secret and must not be touched:
   `gateway_voice/config.py` falls back `BRAIN_VOICE_TOKEN or BRAIN_TOKEN`, so
   clearing the voice one would silently hand the voice socket the body token
   and break the Pi's `CORTEX_AUTH_TOKEN`.

2. `make robot-pull-env` (never deploy from an unpulled file), then
   `make robot-deploy YES=1`. The robot's app restarts and reconnects.
3. `systemctl --user restart brain` on the GX10.

Between 2 and 3 the brain still holds the *old* token, so the socket is
refused and the Pi loops at 1 Hz; after 3 it reconnects. Doing 3 first inverts
the gap, with the same outcome. There is no zero-gap rotation on a single
token, and per Ryan's standing rule (below) the app restart needs no
coordination.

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

Restarting the daemon is not the same as restarting the app: pip swaps the
files on disk, but a running process keeps the old code in memory. The script
ends by telling you to relaunch RRRobot from the Reachy Mini Control app;
these tools do it for you — see **Restarts** below.

## Restarts

Ryan's standing rule, **2026-09-06**:

> the app can restart as needed, there are no users to consider

So no target here needs coordinating before it takes the robot's app down, and
`YES=1` is the normal way to run them. Nothing in this directory asks anyone's
permission beyond `_common.confirm`, which `--yes` answers.

What the restart actually costs, measured over two real rollback /
roll-forward round trips on 2026-09-06 (`bench/09/partD/05-rollback.txt`,
`06-rollforward.txt`, and `bench/10/partA/04-rollback-retest.txt`): the robot
drops off the brain ~10 s after the target starts, the body socket is back
~35–45 s in, and the voice socket ~56–66 s in. Each target now stays running
until the app is started, so `make` exiting 0 means the app was launched.

Three things follow from that, and they are the whole reason this section
exists:

1. **`systemctl restart reachy-mini-daemon` takes the app down and starts
   none.** No auto-start app is configured (`/api/apps/startup-app` is null),
   so after the restart the robot is running no app at all until something
   starts one. The launch button in the Reachy Mini Control app is
   `POST http://<robot>:8000/api/apps/start-app/rrrobot`.
2. **Both `robot-rollback` and `robot-deploy` issue that POST themselves**
   (task 10 Part A.4; the deploy gained it after task 09 found it was leaving
   the robot with no app). `--skip-start-app` suppresses it on either and
   leaves the robot with no app running. `--skip-daemon-restart` on the deploy
   skips it too: nothing took the app down, so nothing needs starting — and
   the process still running holds the *old* code.
3. **The POST used to race the daemon, and no longer does.** `systemctl
   restart` returns when systemd has the unit, not when the daemon's HTTP
   server is listening; measured, the API is 12–13 s behind it, and the
   rollback's first real POST came back `HTTP 000` into a closed port
   (task 09 finding 17). Both tools now go through `daemon_api`:

   | phase | route | knob | default |
   |---|---|---|---|
   | wait for the daemon | `GET /api/daemon/status` | `--daemon-timeout` | 60 s |
   | start the app | `POST /api/apps/start-app/rrrobot` | — | once, never before the wait succeeds |
   | wait for the app | `GET /api/apps/current-app-status` until `running` | `--app-timeout` | 90 s |

   `--poll-interval` (default 1 s) sets the gap between polls in both waits.
   If the daemon never answers, **no POST is issued** and the tool exits
   non-zero; if the app reaches `error`, the tool exits non-zero quoting the
   daemon's `error` field (masked — and it is a stderr *tail*, not a cause:
   the journal is the source of truth). Measured on 2026-09-06: 14 polls,
   13.2 s, then `HTTP 200`, in both directions
   (`bench/10/partA/04-rollback-retest.txt`).

   **`running` means the daemon spawned the process**, not that the app is
   healthy — its sockets come up 6 s and 28 s later, and an app on a bad
   `.env` can still die minutes afterwards. Check the brain side
   (`ss -tn | grep -E '18792|18800'`) for that.

   The tools are unit-tested against a stubbed HTTP transport and a fake
   clock, so `make test` covers all three waits with no robot on the LAN:
   `tests/deploy/test_daemon_api.py`.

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
URLs, a flag, a `@secret:` reference and no secret value, and it is the whole
record of what this repo changes on the robot. The value behind that reference
lives in `~/.config/hexapod/robot-secrets.env`, which is not in the repository
at all; see **The secrets file** above.
