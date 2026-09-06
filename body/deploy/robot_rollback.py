#!/usr/bin/env python3
"""Undo the last deploy: the previous wheel, and the previous .env.

Task 09 Part A.4. Two independent halves, either of which can be run alone:

  wheel  reinstall the second-newest wheel in `body/env/wheels/` into the
         robot's apps_venv with the same pip flags the fast-redeploy path
         uses (`deploy_to_robot_mac.sh:194`, `--force-reinstall --no-deps`)
         and re-verify the `reachy_mini_apps` entry point exactly as the
         script does at line 204-206.

  env    push the second-newest file in `body/env/history/` back to
         `<apps_venv>/lib/python3.x/.env`.

"Second-newest" is the rule in both stores because the newest entry is what
is on the robot now: `robot-deploy` appends `<UTC>-deploy.env` to the history
and the wheel it installed to the wheel store. Pass --wheel / --env to name a
specific artifact instead.

Nothing about the motor PID patch, the CAP_SYS_NICE grant, the camera
override or the Coral runtime is rolled back -- all four are idempotent
re-applications of a fixed configuration, not versioned artifacts, so there
is no previous state to restore. The daemon restart is re-run at the end so
the restored env is picked up -- and, because that restart takes the app
down with it (task 09 Part D, bench/09/partD/03-verify.txt 4a), the app is
started again afterwards with the same POST the Reachy Mini Control app's
launch button issues. --skip-start-app leaves it down.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import (  # noqa: E402
    HISTORY_DIR,
    REPO_ROOT,
    WHEELS_DIR,
    Runner,
    add_common_args,
    apply_common_args,
    confirm,
    die,
    diff_env,
    note,
    parse_env,
    resolve_remote_env_path,
    scp_cmd,
    ssh_cmd,
)

#: The reachy-mini-daemon's HTTP API, and the app this repo deploys. A daemon
#: restart tears down whatever app it was holding and starts none of its own
#: (`/api/apps/startup-app` is null on this robot), so a rollback that only
#: restarted the daemon would leave the robot with no app running at all.
DAEMON_PORT = 8000
APP_NAME = "rrrobot"

VERIFY_PY = (
    'from importlib.metadata import entry_points; '
    'eps=[e.name for e in entry_points(group="reachy_mini_apps")]; '
    'print("reachy_mini_apps:", eps); '
    'assert "rrrobot" in eps, "rrrobot entry point not registered"'
)


def start_app_cmd(host: str) -> list[str]:
    """The POST the Reachy Mini Control app's launch button makes."""
    return ["curl", "-s", "-m", "15", "-X", "POST",
            f"http://{host}:{DAEMON_PORT}/api/apps/start-app/{APP_NAME}",
            "-w", "\\nHTTP %{http_code}\\n"]


def second_newest(paths: list[Path], what: str) -> Path:
    ordered = sorted(paths, key=lambda p: p.name)
    if len(ordered) < 2:
        die(f"only {len(ordered)} {what} on record; there is nothing to roll back to. "
            f"Deploy at least twice, or name one with the explicit flag.")
    return ordered[-2]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="robot-rollback",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    add_common_args(parser)
    parser.add_argument("--yes", action="store_true", help="do not ask before writing")
    parser.add_argument("--wheel", help="a specific wheel to reinstall")
    parser.add_argument("--env", help="a specific history .env to restore")
    parser.add_argument("--wheel-only", action="store_true", help="do not touch the .env")
    parser.add_argument("--env-only", action="store_true", help="do not reinstall a wheel")
    parser.add_argument("--skip-daemon-restart", action="store_true")
    parser.add_argument("--skip-start-app", action="store_true",
                        help="do not POST /api/apps/start-app/rrrobot after the "
                             "daemon restart; the robot is left with no app running")
    args = parser.parse_args(argv)
    apply_common_args(args)

    if args.wheel_only and args.env_only:
        die("--wheel-only and --env-only are mutually exclusive.")

    runner = Runner(args.dry_run)
    do_wheel = not args.env_only
    do_env = not args.wheel_only

    wheel = env = None
    if do_wheel:
        wheel = Path(args.wheel) if args.wheel else second_newest(
            sorted(WHEELS_DIR.glob("rrrobot-*.whl")), "wheels")
        if not wheel.is_file():
            die(f"wheel not found: {wheel}")
    if do_env:
        env = Path(args.env) if args.env else second_newest(
            sorted(HISTORY_DIR.glob("*.env")), "history entries")
        if not env.is_file():
            die(f"history entry not found: {env}")

    note("Rolling back")
    if wheel:
        print(f"    wheel -> {wheel.name}")
    if env:
        print(f"    env   -> {env.name}")
    print(f"    target   {args.robot_user}@{args.robot_host}:{args.apps_venv}")

    remote_env = resolve_remote_env_path(runner) if do_env else None

    if do_env and not runner.dry_run:
        current = sorted(HISTORY_DIR.glob("*.env"))[-1]
        note(f"Masked diff: {current.name} (on the robot now) -> {env.name}")
        for line in diff_env(parse_env(current.read_text(encoding="utf-8")),
                             parse_env(env.read_text(encoding="utf-8")),
                             old_label=current.name, new_label=env.name):
            print(line)

    if not runner.dry_run and not confirm(
            f"Roll back {args.robot_user}@{args.robot_host}?", args.yes):
        die("aborted by the operator; nothing was changed.")

    if do_wheel:
        remote_wheel = f"/tmp/{wheel.name}"
        note(f"Reinstalling {wheel.name}")
        runner.run(scp_cmd(str(wheel), remote_wheel))
        runner.run(ssh_cmd(
            f"{args.apps_venv}/bin/pip install --force-reinstall --no-deps '{remote_wheel}'"))
        runner.run(ssh_cmd(f"rm -f '{remote_wheel}'"), check=False)
        note("Verifying entry point (deploy_to_robot_mac.sh:204-206)")
        runner.run(ssh_cmd(f"{args.apps_venv}/bin/python -c '{VERIFY_PY}'"))

    if do_env:
        note(f"Restoring {env.name} -> {remote_env}")
        runner.run(scp_cmd(str(env), remote_env))
        runner.run(ssh_cmd(f"chmod 600 '{remote_env}'"))
        if not runner.dry_run:
            shutil.copy2(env, REPO_ROOT / "body" / "env" / "merged.env")

    if not args.skip_daemon_restart:
        note("Restarting reachy-mini-daemon")
        runner.run(ssh_cmd("sudo -n systemctl restart reachy-mini-daemon"), check=False)

    if not args.skip_start_app:
        note(f"Starting {APP_NAME} again (the daemon restart took it down)")
        runner.run(start_app_cmd(args.robot_host), check=False)

    print()
    if runner.dry_run:
        note("Dry run complete. Nothing was installed, written, restarted or started.")
    elif args.skip_start_app:
        print("Rolled back. (Re)launch RRRobot from the Reachy Mini Control app.")
    else:
        print("Rolled back, and the app was asked to start. Poll")
        print(f"  curl -s http://{args.robot_host}:{DAEMON_PORT}"
              f"/api/apps/current-app-status")
        print('until it leaves "starting": the restored .env is what it dials.')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
