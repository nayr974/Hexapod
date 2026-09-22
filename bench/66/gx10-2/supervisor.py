"""Render the future reviewed Task66 systemd window; Phase 1 never executes it."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def argv() -> list[str]:
    repo = "/home/ryan/Repos/Hexapod"
    window = "/dev/shm/task66-gx2-<announced-utc>"
    supervisor = f"{repo}/bench/66/gx10-2/window_task66.py"
    runner_sha = hashlib.sha256(
        (Path(__file__).resolve().parent / "live_entry.py").read_bytes()
    ).hexdigest()
    return [
        "systemd-run",
        "--user",
        "--unit=hexapod-task66-gx2.service",
        "--property=Type=exec",
        "--property=KillMode=control-group",
        "--property=MemoryMax=768M",
        "--property=RuntimeMaxSec=960",
        "--property=TimeoutStopSec=240",
        f"--property=ExecStopPost={repo}/.venv/bin/python {supervisor} --restore --window {window}",
        f"{repo}/.venv/bin/python",
        supervisor,
        "--execute",
        "--expected-head",
        "<reviewed-published-head>",
        "--expected-runner-sha",
        runner_sha,
        "--window",
        window,
    ]


if __name__ == "__main__":
    print(json.dumps({"dry_run": True, "argv": argv(), "executed": False}, indent=2))
