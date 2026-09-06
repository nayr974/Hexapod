"""Shared plumbing for the three robot deploy tools (task 09 Part A).

Standard library only, and deliberately so: these scripts run before and
after `uv sync`, from a plain `make` on the GX10, and their whole job is to
drive `ssh`, `scp` and RRRobot's own `deploy_to_robot_mac.sh`. Nothing here
imports RRRobot, and nothing here reimplements what that script does.

Masking rule (task 09 Part A.2): a value whose KEY matches KEY|TOKEN|SECRET|
PASSWORD is never printed, anywhere -- not in a diff, not in a log, not in
the results file. Comparison still happens on the real bytes; only the
rendering is masked, so "changed" is still reported, just not to what.
"""

from __future__ import annotations

import argparse
import os
import re
import shlex
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

#: <repo>/body/deploy/_common.py -> <repo>
REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_DIR = REPO_ROOT / "body" / "env"
ROBOT_ENV = ENV_DIR / "robot.env"          # last pull, gitignored
OVERRIDES = ENV_DIR / "overrides.env"      # tracked, no secrets
HISTORY_DIR = ENV_DIR / "history"          # <UTC>-pull.env / <UTC>-deploy.env
WHEELS_DIR = ENV_DIR / "wheels"            # last two deployed wheels
MERGED_ENV = ENV_DIR / "merged.env"        # last merge, gitignored

#: RRRobot's Pi package. Override with $RRROBOT_ROOT.
_DEFAULT_RRROBOT = Path.home() / "Repos" / "RRRobot" / "robot"
RRROBOT_ROOT = Path(os.environ.get("RRROBOT_ROOT", str(_DEFAULT_RRROBOT)))
DEPLOY_SCRIPT = RRROBOT_ROOT / "deploy_to_robot_mac.sh"
ENV_SAMPLE = RRROBOT_ROOT / ".env.sample"

# ---------------------------------------------------------------------------
# Defaults, all taken from deploy_to_robot_mac.sh's own defaults block
# (lines 43-46) so the tools and the script agree by construction.
# ---------------------------------------------------------------------------

ROBOT_HOST = os.environ.get("ROBOT_HOST", "10.0.0.43")      # script line 43
ROBOT_USER = os.environ.get("ROBOT_USER", "pollen")         # script line 44
APPS_VENV = os.environ.get("APPSVENV", "/venvs/apps_venv")  # script line 45
#: Task 09, "Ryan's parts": the GX10's existing key, already authorised.
#: The script's own default is ~/.ssh/reachy_robot (line 46), which does not
#: exist on this box; RRROBOT_SSH_KEY is the documented override.
SSH_KEY = os.environ.get("RRROBOT_SSH_KEY", str(Path.home() / ".ssh" / "id_ed25519"))

SECRET_RE = re.compile(r"KEY|TOKEN|SECRET|PASSWORD")
#: `KEY=` or `#KEY=` at the start of a line. The leading `#` must touch the
#: name, which is exactly how .env.sample documents an unset optional key
#: (`#CORTEX_AUTH_TOKEN=`) and never how it writes prose (`# Copy to ...`).
KEY_RE = re.compile(r"^(?P<hash>#?)(?P<key>[A-Za-z_][A-Za-z0-9_]*)\s*=(?P<value>.*)$")


def utc_stamp() -> str:
    """A filename-safe UTC timestamp; sorts lexically in time order."""
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


# ---------------------------------------------------------------------------
# .env parsing and masking
# ---------------------------------------------------------------------------

def is_secret(key: str) -> bool:
    return bool(SECRET_RE.search(key.upper()))


def mask(key: str, value: str) -> str:
    """Render a value for human eyes.

    Secret-looking keys render as a length only. Not a hash: a short hash of a
    low-entropy value (a password) is guessable, and these strings end up in a
    results file that is committed.
    """
    if is_secret(key):
        return f"<masked:{len(value)} chars>" if value else "<masked:empty>"
    return value


def split_value(raw: str) -> tuple[str, str]:
    """Split a raw right-hand side into (value, trailing comment).

    python-dotenv's rule for an unquoted value: a `#` preceded by whitespace
    starts a comment. The robot's live file uses this -- `ASD_BINDER_SHADOW`
    carries a long dated note after its `false` -- so without the split the
    note becomes part of the value and every diff shows it as prose. A quoted
    value is returned whole; `#` inside quotes is data.
    """
    raw = raw.strip()
    if raw[:1] in {'"', "'"}:
        quote = raw[0]
        end = raw.find(quote, 1)
        if end != -1:
            return raw[: end + 1], raw[end + 1 :].strip()
        return raw, ""
    m = re.search(r"\s#", raw)
    if m:
        return raw[: m.start()].strip(), raw[m.start() :].strip()
    return raw, ""


def parse_env(text: str) -> dict[str, str]:
    """Active `KEY=VALUE` assignments only. Commented keys are not set."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        m = KEY_RE.match(line.strip())
        if m and not m.group("hash"):
            out[m.group("key")] = split_value(m.group("value"))[0]
    return out


def documented_keys(text: str) -> set[str]:
    """Every key a sample file documents, set or commented out."""
    return {
        m.group("key")
        for line in text.splitlines()
        if (m := KEY_RE.match(line.strip()))
    }


def diff_env(old: dict[str, str], new: dict[str, str], *,
             old_label: str = "previous", new_label: str = "current") -> list[str]:
    """A masked, key-wise diff. Comparison is on real values; output is not."""
    lines: list[str] = []
    for key in sorted(set(new) - set(old)):
        lines.append(f"  + {key} = {mask(key, new[key])}")
    for key in sorted(set(old) - set(new)):
        lines.append(f"  - {key} = {mask(key, old[key])}")
    for key in sorted(set(old) & set(new)):
        if old[key] != new[key]:
            if is_secret(key):
                lines.append(f"  ~ {key}: {mask(key, old[key])} -> "
                             f"{mask(key, new[key])}  (changed)")
            else:
                lines.append(f"  ~ {key}: {old[key]!r} -> {new[key]!r}")
    if not lines:
        lines.append(f"  (no key-level change between {old_label} and {new_label})")
    return lines


def merge_overrides(base_text: str, overrides: dict[str, str]) -> tuple[str, list[str]]:
    """Apply override keys to a .env body as line-level replacements.

    An active `KEY=` line is rewritten in place, so its position and any
    surrounding comments survive. A key that is absent (or present only as a
    commented-out default) is appended in one marked block at the end, with
    the commented default left where it is. Keys not named in the overrides
    are never touched.
    """
    lines = base_text.splitlines()
    notes: list[str] = []
    seen: set[str] = set()
    for i, line in enumerate(lines):
        m = KEY_RE.match(line.strip())
        if not m or m.group("hash"):
            continue
        key = m.group("key")
        if key not in overrides or key in seen:
            continue
        seen.add(key)
        old, comment = split_value(m.group("value"))
        new = overrides[key]
        lines[i] = f"{key}={new}" + (f"  {comment}" if comment else "")
        if old != new:
            notes.append(f"replaced in place: {key} (line {i + 1})")
        else:
            notes.append(f"already correct: {key} (line {i + 1})")
    appended = [k for k in overrides if k not in seen]
    if appended:
        block = ["", "# --- Hexapod overrides (body/env/overrides.env, task 09 Part A) ---"]
        block += [f"{k}={overrides[k]}" for k in appended]
        lines += block
        notes += [f"appended: {k}" for k in appended]
    text = "\n".join(lines)
    if base_text.endswith("\n") and not text.endswith("\n"):
        text += "\n"
    return text, notes


# ---------------------------------------------------------------------------
# Command running
# ---------------------------------------------------------------------------

class Runner:
    """Runs commands, or in --dry-run prints every one of them and runs none.

    `read_only=True` marks a command that only reads the robot (an `ls`, a
    `test`); those still run under --dry-run, because a dry run that cannot
    resolve the remote python3.x directory cannot print the real scp it would
    have issued.
    """

    def __init__(self, dry_run: bool) -> None:
        self.dry_run = dry_run

    @staticmethod
    def _fmt(cmd: list[str]) -> str:
        return " ".join(shlex.quote(c) for c in cmd)

    def run(self, cmd: list[str], *, read_only: bool = False,
            check: bool = True, capture: bool = False) -> subprocess.CompletedProcess[str]:
        if self.dry_run and not read_only:
            print(f"  DRY-RUN $ {self._fmt(cmd)}")
            return subprocess.CompletedProcess(cmd, 0, "", "")
        prefix = "  read-only $ " if (self.dry_run and read_only) else "  $ "
        print(f"{prefix}{self._fmt(cmd)}", flush=True)
        proc = subprocess.run(cmd, check=False, text=True,
                              capture_output=capture)
        if check and proc.returncode != 0:
            if capture:
                sys.stderr.write(proc.stdout or "")
                sys.stderr.write(proc.stderr or "")
            die(f"command failed (exit {proc.returncode}): {self._fmt(cmd)}")
        return proc


def ssh_base() -> list[str]:
    """The ssh option set deploy_to_robot_mac.sh builds at lines 114-118."""
    return ["-o", "StrictHostKeyChecking=accept-new", "-o", "BatchMode=yes",
            "-i", SSH_KEY, "-o", "IdentitiesOnly=yes"]


def remote() -> str:
    return f"{ROBOT_USER}@{ROBOT_HOST}"


def ssh_cmd(command: str) -> list[str]:
    return ["ssh", *ssh_base(), remote(), command]


def scp_cmd(src: str, dst: str) -> list[str]:
    return ["scp", *ssh_base(), src, f"{remote()}:{dst}"]


def scp_from_cmd(src: str, dst: str) -> list[str]:
    return ["scp", *ssh_base(), f"{remote()}:{src}", dst]


def resolve_remote_env_path(runner: Runner) -> str:
    """`<apps_venv>/lib/python3.x/.env`, resolved on the robot.

    The same remote glob deploy_to_robot_mac.sh uses at line 360: exactly one
    python3.x directory exists inside the venv, so `head -n1` is unambiguous.
    """
    proc = runner.run(ssh_cmd(f"ls -d {APPS_VENV}/lib/python3.* 2>/dev/null | head -n1"),
                      read_only=True, capture=True)
    pydir = (proc.stdout or "").strip()
    if not pydir:
        die(f"could not resolve the remote python dir under {APPS_VENV}/lib "
            f"(is the robot up, and is the key at {SSH_KEY} authorised?)")
    return f"{pydir}/.env"


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def die(msg: str) -> None:
    sys.stderr.write(f"ERROR: {msg}\n")
    raise SystemExit(1)


def note(msg: str) -> None:
    print(f"==> {msg}", flush=True)


def confirm(prompt: str, assume_yes: bool) -> bool:
    if assume_yes:
        print(f"{prompt} [--yes]")
        return True
    if not sys.stdin.isatty():
        die(f"{prompt}\n  stdin is not a terminal and --yes was not given; refusing.")
    return input(f"{prompt} [y/N] ").strip().lower() in {"y", "yes"}


def git_commit(path: Path) -> tuple[str, bool]:
    """(full sha, dirty) for the repo containing `path`."""
    try:
        sha = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"],
                             check=True, text=True, capture_output=True).stdout.strip()
        st = subprocess.run(["git", "-C", str(path), "status", "--porcelain"],
                            check=True, text=True, capture_output=True).stdout.strip()
        return sha, bool(st)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "<not a git checkout>", False


def add_common_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--dry-run", action="store_true",
                        help="print every command instead of running it "
                             "(read-only lookups on the robot still run)")
    parser.add_argument("--robot-host", default=ROBOT_HOST, help=f"default {ROBOT_HOST}")
    parser.add_argument("--robot-user", default=ROBOT_USER, help=f"default {ROBOT_USER}")
    parser.add_argument("--apps-venv", default=APPS_VENV, help=f"default {APPS_VENV}")
    parser.add_argument("--ssh-key", default=SSH_KEY, help=f"default {SSH_KEY}")


def apply_common_args(args: argparse.Namespace) -> None:
    global ROBOT_HOST, ROBOT_USER, APPS_VENV, SSH_KEY
    ROBOT_HOST = args.robot_host
    ROBOT_USER = args.robot_user
    APPS_VENV = args.apps_venv
    SSH_KEY = args.ssh_key
