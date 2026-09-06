#!/usr/bin/env python3
"""Deploy the RRRobot Pi app to the robot from the GX10.

Task 09 Part A.3. This tool drives RRRobot's own `deploy_to_robot_mac.sh`
rather than reimplementing it: every side effect that script has -- the EOU
model upload, the motor PID patch, the CAP_SYS_NICE grant, the camera
resolution override, the Coral runtime, the daemon restart, the pyproject
patch-version bump -- is kept at the script's own default and exposed here
as a pass-through flag. The inventory table in
`docs/results/09-voice-gateway-and-robot-deploy.md` maps each flag to its
line in the script.

The two things this tool does that the script does not:

  1. `-SkipEnv` is always passed, and the `.env` is written here instead, as
     the pulled robot file plus `body/env/overrides.env` applied key by key.
     The script would otherwise sync the *repository's* `.env` over the
     robot's live one (`deploy_to_robot_mac.sh:351-366`) and lose every
     value that exists only on the Pi.

  2. `-SkipDaemonRestart` is passed to the script and the daemon is restarted
     here, after the merged `.env` is in place. The script restarts the
     daemon at line 373-381, which is before this tool would have written the
     env; the restart is not skipped, only moved, so the script's default
     behaviour is preserved end to end. Use --skip-daemon-restart to drop it
     entirely.

  3. The app is started again at the end. Task 09 Part D found that the
     deploy leaves the robot with NO app running: `systemctl restart
     reachy-mini-daemon` takes the app down and the daemon starts none of
     its own (`/api/apps/startup-app` is null), so 04-start-app.txt's POST
     had to be issued by hand after every deploy. Task 10 Part A.4 moves it
     into the tool, behind the wait that stops it racing the daemon's HTTP
     server (~12 s behind the restart; see `daemon_api`). --skip-start-app
     leaves the robot with no app, as before.

Order of operations: refuse without a pull -> record the RRRobot commit ->
run the script (build, upload, install, all the side effects) -> stock the
rollback wheel store -> merge the env -> show the masked diff -> confirm ->
scp + chmod 600 -> restart the daemon -> wait for the daemon, start the app,
wait for it to be running.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import daemon_api  # noqa: E402
from _common import (  # noqa: E402
    DEPLOY_SCRIPT,
    ENV_DIR,
    HISTORY_DIR,
    MERGED_ENV,
    OVERRIDES,
    REPO_ROOT,
    ROBOT_ENV,
    RRROBOT_ROOT,
    SECRET_REF_RE,
    SECRETS_FILE,
    WHEELS_DIR,
    Runner,
    add_common_args,
    apply_common_args,
    confirm,
    die,
    diff_env,
    git_commit,
    load_overrides,
    merge_overrides,
    note,
    parse_env,
    resolve_remote_env_path,
    scp_cmd,
    ssh_cmd,
    utc_stamp,
)

#: How many deployed wheels the rollback store keeps (task 09 Part A.5).
KEEP_WHEELS = 2


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def script_args(args: argparse.Namespace) -> list[str]:
    """The flag list handed to deploy_to_robot_mac.sh.

    Everything here is the script's own default unless the operator asked
    otherwise. -SkipEnv and -SkipDaemonRestart are unconditional; see the
    module docstring for why neither loses a side effect.
    """
    argv = [
        str(DEPLOY_SCRIPT),
        "-RobotHost", args.robot_host,
        "-RobotUser", args.robot_user,
        "-AppsVenv", args.apps_venv,
        "-SshKey", args.ssh_key,
        "-SkipEnv",            # the env is written by this tool, after the script
        "-SkipDaemonRestart",  # moved to after the env write, not dropped
    ]
    if args.full_install:
        argv.append("-FullInstall")
    if args.skip_eou:
        argv.append("-SkipEou")
    if args.redeploy_eou:
        argv.append("-RedeployEou")
    if args.skip_antenna_pid:
        argv.append("-SkipAntennaPid")
    argv += ["-AntennaPid", args.antenna_pid,
             "-StewartPid", args.stewart_pid,
             "-BodyPid", args.body_pid]
    if args.skip_cap:
        argv.append("-SkipCap")
    if args.skip_camera_override:
        argv.append("-SkipCameraOverride")
    else:
        argv += ["-CameraMode", args.camera_mode]
    if args.skip_coral:
        argv.append("-SkipCoral")
    return argv


def stock_wheel(runner: Runner) -> Path | None:
    """Copy the wheel the script just built into the rollback store.

    The script builds into `<RRROBOT_ROOT>/dist` (line 109) after clearing it
    (line 165), so the newest wheel there is the one that was installed. It
    is copied, not moved, and the store is pruned to the last KEEP_WHEELS.
    """
    dist = RRROBOT_ROOT / "dist"
    wheels = sorted(dist.glob("rrrobot-*.whl"), key=lambda p: p.stat().st_mtime)
    if not wheels:
        if runner.dry_run:
            print(f"    DRY-RUN: would copy the newest {dist}/rrrobot-*.whl into "
                  f"{WHEELS_DIR.relative_to(REPO_ROOT)} and prune to {KEEP_WHEELS}")
            return None
        die(f"no wheel in {dist}: did deploy_to_robot_mac.sh build?")
    built = wheels[-1]
    WHEELS_DIR.mkdir(parents=True, exist_ok=True)
    dest = WHEELS_DIR / built.name
    if runner.dry_run:
        print(f"    DRY-RUN: would copy {built.name} -> {dest.relative_to(REPO_ROOT)}")
        return built
    shutil.copy2(built, dest)
    print(f"    stored {dest.relative_to(REPO_ROOT)}  sha256 {sha256(dest)}")
    keep = sorted(WHEELS_DIR.glob("rrrobot-*.whl"), key=lambda p: p.stat().st_mtime)
    for stale in keep[:-KEEP_WHEELS]:
        stale.unlink()
        print(f"    pruned {stale.name}")
    return dest


def build_only(runner: Runner) -> int:
    """`uv build --wheel` straight into the rollback store, robot untouched.

    Not what a deploy uses -- a deploy takes the wheel the script itself
    builds, so the artifact and the install cannot drift. This exists to
    record a wheel's version, commit and sha256 without a deploy and without
    the script's patch-version bump touching RRRobot's pyproject.toml.
    """
    sha, dirty = git_commit(RRROBOT_ROOT)
    note(f"Building from {RRROBOT_ROOT} at {sha}{' (DIRTY)' if dirty else ''}")
    WHEELS_DIR.mkdir(parents=True, exist_ok=True)
    uv = shutil.which("uv") or str(Path.home() / ".local" / "bin" / "uv")
    runner.run([uv, "build", "--wheel", "--out-dir", str(WHEELS_DIR), str(RRROBOT_ROOT)])
    if runner.dry_run:
        return 0
    wheels = sorted(WHEELS_DIR.glob("rrrobot-*.whl"), key=lambda p: p.stat().st_mtime)
    built = wheels[-1]
    print(f"    wheel   {built.name}")
    print(f"    version {built.name.split('-')[1]}")
    print(f"    commit  {sha}{' (DIRTY)' if dirty else ''}")
    print(f"    sha256  {sha256(built)}")
    print(f"    bytes   {built.stat().st_size}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="robot-deploy",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    add_common_args(parser)
    parser.add_argument("--yes", action="store_true",
                        help="do not ask before writing the merged .env to the robot")
    parser.add_argument("--build-only", action="store_true",
                        help="uv build the wheel into body/env/wheels and stop; "
                             "the robot is not contacted")
    parser.add_argument("--skip-daemon-restart", action="store_true",
                        help="do not restart reachy-mini-daemon after the env write "
                             "(this also skips the start-app step: nothing took the "
                             "app down, so nothing needs starting)")
    daemon_api.add_start_app_args(parser)
    parser.add_argument("--python",
                        help="interpreter the script builds the wheel with; exported as "
                             "$PYTHON, which deploy_to_robot_mac.sh:125-126 honours. "
                             "Default: the script's own resolution -- <RRRobot>/.venv/bin/"
                             "python if it exists, else python3 on PATH. On gx10-1 there is "
                             "no such .venv, so it lands on the system python3. That is "
                             "safe: `pip wheel --no-deps` builds in pip's own isolated "
                             "environment and installs nothing into the system Python, and "
                             "the gate's `pip install pyflakes` (line 146) is refused by "
                             "PEP 668 and swallowed by its `|| true`, so the gate degrades "
                             "to compileall-only. Point this at a venv with pip to get the "
                             "full undefined-name gate.")
    # --- pass-through flags: every one defaults to the script's own default ---
    g = parser.add_argument_group(
        "deploy_to_robot_mac.sh pass-through (defaults are the script's)")
    g.add_argument("--full-install", action="store_true",
                   help="-FullInstall: pip install with deps (script line 188-195)")
    g.add_argument("--skip-eou", action="store_true",
                   help="-SkipEou: leave the EOU model alone (script line 212-261)")
    g.add_argument("--redeploy-eou", action="store_true",
                   help="-RedeployEou: force the ~160 MB EOU re-upload")
    g.add_argument("--skip-antenna-pid", action="store_true",
                   help="-SkipAntennaPid: no motor PID patch (script line 268-283)")
    g.add_argument("--antenna-pid", default="100,0,20", help="-AntennaPid (script line 63)")
    g.add_argument("--stewart-pid", default="300,0,0", help="-StewartPid (script line 64)")
    g.add_argument("--body-pid", default="200,0,0", help="-BodyPid (script line 65)")
    g.add_argument("--skip-cap", action="store_true",
                   help="-SkipCap: no CAP_SYS_NICE grant (script line 290-308)")
    g.add_argument("--skip-camera-override", action="store_true",
                   help="-SkipCameraOverride (script line 315-332)")
    g.add_argument("--camera-mode", default="R2304x1296at30fps",
                   help="-CameraMode (script line 70)")
    g.add_argument("--skip-coral", action="store_true",
                   help="-SkipCoral: no Edge-TPU runtime (script line 341-349)")
    args = parser.parse_args(argv)
    apply_common_args(args)

    runner = Runner(args.dry_run)

    if args.build_only:
        return build_only(runner)

    # --- preflight ----------------------------------------------------------
    if not ROBOT_ENV.is_file():
        die(f"no pull exists at {ROBOT_ENV}.\n"
            f"  Run `make robot-pull-env` first: a deploy must never write an .env\n"
            f"  that did not come off the robot (task 09 Part A.2).")
    if not OVERRIDES.is_file():
        die(f"no overrides at {OVERRIDES}.")
    # Resolved HERE, in preflight, and not at merge time: a missing secrets
    # file or a dangling `@secret:` reference must stop the deploy before the
    # script builds and installs a wheel, not after (task 10 Part B.1). The
    # returned values are never printed -- every key that can carry a
    # reference matches the masking rule.
    overrides_text = OVERRIDES.read_text(encoding="utf-8")
    overrides = load_overrides(overrides_text)
    resolved = sorted(k for k, v in parse_env(overrides_text).items()
                      if SECRET_REF_RE.match(v))
    if not DEPLOY_SCRIPT.is_file():
        die(f"RRRobot's deploy script is not at {DEPLOY_SCRIPT} "
            f"(set $RRROBOT_ROOT).")
    if not Path(args.ssh_key).is_file():
        die(f"ssh key not found at {args.ssh_key} (set $RRROBOT_SSH_KEY).")

    sha, dirty = git_commit(RRROBOT_ROOT)
    note("Preflight")
    print(f"    RRRobot     {RRROBOT_ROOT}")
    print(f"    commit      {sha}{'  (DIRTY WORKING TREE)' if dirty else ''}")
    print(f"    pulled env  {ROBOT_ENV.relative_to(REPO_ROOT)} "
          f"({len(parse_env(ROBOT_ENV.read_text(encoding='utf-8')))} keys)")
    print(f"    target      {args.robot_user}@{args.robot_host}:{args.apps_venv}")
    print(f"    ssh key     {args.ssh_key}")
    print(f"    overrides   {OVERRIDES.relative_to(REPO_ROOT)} "
          f"({len(overrides)} keys)")
    if resolved:
        print(f"    secrets     {SECRETS_FILE} -> {', '.join(resolved)} "
              f"(values never printed)")

    # --- the script does the build, the upload, the install, the side effects
    note("Running RRRobot's deploy_to_robot_mac.sh (it builds the wheel and "
         "bumps the patch version in RRRobot's pyproject.toml)")
    if args.python:
        os.environ["PYTHON"] = args.python
        print(f"    PYTHON={args.python}")
    runner.run(script_args(args))

    note("Stocking the rollback wheel store")
    stock_wheel(runner)

    # --- the merged .env ----------------------------------------------------
    note("Merging body/env/overrides.env over the pulled .env")
    base_text = ROBOT_ENV.read_text(encoding="utf-8")
    merged_text, notes = merge_overrides(base_text, overrides)
    for line in notes:
        print(f"    {line}")

    print()
    note("Masked diff: the robot's live .env -> what would be written")
    for line in diff_env(parse_env(base_text), parse_env(merged_text),
                         old_label="robot", new_label="merged"):
        print(line)
    print()

    remote_env = resolve_remote_env_path(runner)
    stamp = utc_stamp()

    if runner.dry_run:
        note("Dry run: writing the merged file locally for inspection only")
        MERGED_ENV.write_text(merged_text, encoding="utf-8")
        MERGED_ENV.chmod(0o600)
        print(f"    {MERGED_ENV.relative_to(REPO_ROOT)}")
        runner.run(scp_cmd(str(MERGED_ENV), remote_env))
        runner.run(ssh_cmd(f"chmod 600 '{remote_env}'"))
        if not args.skip_daemon_restart:
            runner.run(ssh_cmd("sudo -n systemctl restart reachy-mini-daemon"))
            if not args.skip_start_app:
                daemon_api.start_app_after_restart(
                    daemon_api.config_from_args(args), dry_run=True)
        print()
        note("Dry run complete. Nothing was built, uploaded, installed, restarted "
             "or started.")
        return 0

    if not confirm(f"Write this .env to {args.robot_user}@{args.robot_host}:{remote_env} "
                   f"and restart the daemon?", args.yes):
        die("aborted by the operator; the wheel is installed but the .env is unchanged.")

    ENV_DIR.mkdir(parents=True, exist_ok=True)
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    MERGED_ENV.write_text(merged_text, encoding="utf-8")
    MERGED_ENV.chmod(0o600)
    hist = HISTORY_DIR / f"{stamp}-deploy.env"
    shutil.copy2(MERGED_ENV, hist)
    hist.chmod(0o600)
    print(f"    history: {hist.relative_to(REPO_ROOT)}")

    note(f"Writing {remote_env}")
    runner.run(scp_cmd(str(MERGED_ENV), remote_env))
    runner.run(ssh_cmd(f"chmod 600 '{remote_env}'"))

    started = False
    if args.skip_daemon_restart:
        note("Skipping the daemon restart (--skip-daemon-restart), and with it the "
             "start-app step: nothing took the app down, so it is still running the "
             "OLD code in memory. Relaunch it yourself to pick up the new wheel.")
    else:
        note("Restarting reachy-mini-daemon (moved here from the script's own "
             "line 377 so it happens after the env write)")
        proc = runner.run(ssh_cmd("sudo -n systemctl restart reachy-mini-daemon"),
                          check=False)
        if proc.returncode != 0:
            print("    Daemon restart failed (non-fatal). Restart it by hand:")
            print(f"      ssh {args.robot_user}@{args.robot_host} "
                  f"'sudo systemctl restart reachy-mini-daemon'")
        if args.skip_start_app:
            note("Skipping the start-app POST (--skip-start-app). The daemon restart "
                 "took the app down and starts none of its own, so the robot is "
                 "running NO app until something starts one.")
        else:
            daemon_api.start_app_after_restart(daemon_api.config_from_args(args))
            started = True

    print()
    if started:
        print(f"Done. {daemon_api.APP_NAME} is running on the new wheel and the "
              f"merged .env.")
        print("Verify from the brain side that both sockets came back:")
        print("  ss -tn | grep -E '18792|18800'")
    else:
        print("Done. (Re)launch RRRobot from the Reachy Mini Control app to pick up")
        print("the new code -- pip swapped the files on disk, but a running process")
        print("keeps the old code in memory (RRRobot README, deploy section).")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as exc:  # pragma: no cover
        die(str(exc))
