#!/usr/bin/env python3
"""Pull the robot's live `.env` -- the file the Pi app reads at startup.

Task 09 Part A.2. The reason this exists: RRRobot's own deploy script syncs
the *repository's* `.env` over the robot's live one on every run unless
`-SkipEnv` is passed (`deploy_to_robot_mac.sh:351-366`, and the README's own
"Env gotcha" at line 259). Anything set only on the Pi dies at the next
deploy. So: pull first, keep a timestamped history, and never let a deploy
run from a file that was not pulled.

What it does, in order:

  1. resolves `<apps_venv>/lib/python3.x/.env` on the robot with the same
     remote glob the script uses (`deploy_to_robot_mac.sh:360`),
  2. `scp`s it to `body/env/robot.env` (gitignored) and to
     `body/env/history/<UTC>-pull.env`,
  3. prints a key-wise diff against the previous pull, with the values of
     keys matching KEY|TOKEN|SECRET|PASSWORD masked,
  4. compares the key set with RRRobot's `.env.sample` in both directions,
     by key name only.

Read-only on the robot. Nothing is written to the Pi by this tool.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import (  # noqa: E402
    ENV_DIR,
    ENV_SAMPLE,
    HISTORY_DIR,
    ROBOT_ENV,
    Runner,
    add_common_args,
    apply_common_args,
    diff_env,
    documented_keys,
    note,
    parse_env,
    resolve_remote_env_path,
    scp_from_cmd,
    utc_stamp,
)


def previous_pull() -> Path | None:
    """The newest history entry, whether it came from a pull or a deploy."""
    if not HISTORY_DIR.is_dir():
        return None
    entries = sorted(HISTORY_DIR.glob("*.env"))
    return entries[-1] if entries else None


def key_report(robot_keys: set[str], sample_path: Path) -> list[str]:
    """Key names only, both directions. No values, from either file."""
    if not sample_path.is_file():
        return [f"  (no .env.sample at {sample_path} -- key comparison skipped)"]
    sample_keys = documented_keys(sample_path.read_text(encoding="utf-8"))
    out = [f"  sample: {sample_path}  ({len(sample_keys)} keys documented)",
           f"  robot:  {len(robot_keys)} keys set"]
    undocumented = sorted(robot_keys - sample_keys)
    unset = sorted(sample_keys - robot_keys)
    out.append(f"  set on the robot but NOT documented in .env.sample ({len(undocumented)}):")
    out += [f"    ! {k}" for k in undocumented] or ["    (none)"]
    out.append(f"  documented in .env.sample but NOT set on the robot ({len(unset)}):")
    out += [f"    . {k}" for k in unset] or ["    (none)"]
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="robot-pull-env",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    add_common_args(parser)
    parser.add_argument("--no-history", action="store_true",
                        help="write body/env/robot.env only, no history copy")
    args = parser.parse_args(argv)
    apply_common_args(args)

    runner = Runner(args.dry_run)
    ENV_DIR.mkdir(parents=True, exist_ok=True)
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)

    prev = previous_pull()
    prev_env = parse_env(prev.read_text(encoding="utf-8")) if prev else {}

    note("Resolving the .env path on the robot")
    remote_env = resolve_remote_env_path(runner)
    print(f"    {remote_env}")

    stamp = utc_stamp()
    note(f"Pulling {remote_env} -> {ROBOT_ENV.relative_to(ENV_DIR.parents[1])}")
    runner.run(scp_from_cmd(remote_env, str(ROBOT_ENV)))

    if args.dry_run:
        note("Dry run: no file was fetched, so no diff or key report follows.")
        if prev:
            print(f"    the previous pull that would be diffed against: {prev.name}")
        return 0

    ROBOT_ENV.chmod(0o600)
    hist = HISTORY_DIR / f"{stamp}-pull.env"
    if not args.no_history:
        shutil.copy2(ROBOT_ENV, hist)
        hist.chmod(0o600)
        print(f"    history: {hist.relative_to(ENV_DIR.parents[1])}")

    current = parse_env(ROBOT_ENV.read_text(encoding="utf-8"))

    note(f"Diff against the previous pull ({prev.name if prev else 'none -- first pull'})")
    if prev is None:
        print(f"  (first pull: {len(current)} keys, listed below as additions)")
    for line in diff_env(prev_env, current,
                         old_label=prev.name if prev else "nothing",
                         new_label="this pull"):
        print(line)

    note("Key-set comparison with RRRobot's .env.sample")
    for line in key_report(set(current), ENV_SAMPLE):
        print(line)

    note("Pull complete. `make robot-deploy` will now run.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
