"""Reviewed independent supervisor for the future Task66 GX2 live window."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
LIVE_ENTRY = HERE / "live_entry.py"
MANIFEST = HERE / "manifest.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def memory() -> dict[str, int]:
    rows = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1)
        rows[key] = int(value.strip().split()[0]) * 1024
    return {"free": rows["MemFree"], "available": rows["MemAvailable"]}


def memory_ok(row: dict[str, int]) -> bool:
    gib = 1024**3
    return row["available"] >= 4 * gib and not (
        row["free"] < 2.5 * gib and row["available"] < 11 * gib
    )


def stop_known_pid(window: Path) -> None:
    pid_file = window / "child.pid"
    if not pid_file.exists():
        return
    try:
        pid = int(pid_file.read_text().strip())
        os.kill(pid, signal.SIGTERM)
    except (ValueError, ProcessLookupError):
        pass


def service_identity() -> dict[str, str]:
    keys = ["ActiveState", "SubState", "MainPID", "ExecMainStartTimestamp", "FragmentPath"]
    cmd = ["systemctl", "--user", "show", "tts-qwen3-vc.service", *[f"-p{k}" for k in keys]]
    out = subprocess.check_output(cmd, text=True, timeout=10)
    return dict(line.split("=", 1) for line in out.splitlines() if "=" in line)


def telemetry(window: Path, stop_file: Path) -> None:
    path = window / "gx2-load.jsonl"
    while not stop_file.exists():
        row = {
            "wall": time.time(),
            "mono": time.monotonic(),
            "memory": memory(),
            "loadavg": Path("/proc/loadavg").read_text().strip(),
            "tts": service_identity(),
        }
        with path.open("a") as f:
            f.write(json.dumps(row, sort_keys=True) + "\n")
            f.flush()
            os.fsync(f.fileno())
        time.sleep(1)


def execute(args: argparse.Namespace) -> int:
    if os.environ.get("TASK66_OFFLINE_LIVE"):
        raise SystemExit("refusing TASK66_OFFLINE_LIVE in supervised live mode")
    if (
        subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        != args.expected_head
    ):
        raise SystemExit("HEAD mismatch")
    if sha(LIVE_ENTRY) != args.expected_runner_sha:
        raise SystemExit("live entry hash mismatch")
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True).strip():
        raise SystemExit("live window requires a clean published tree")
    first_memory = memory()
    if not memory_ok(first_memory):
        raise SystemExit(f"memory gate failed: {first_memory}")
    window = Path(args.window)
    window.mkdir(parents=True, exist_ok=False)
    (window / "original-state.json").write_text(
        json.dumps({"tts": service_identity(), "memory": first_memory}, indent=2) + "\n"
    )
    stop_file = window / "telemetry.stop"
    monitor = subprocess.Popen(
        [
            sys.executable,
            str(Path(__file__).resolve()),
            "--telemetry",
            "--window",
            str(window),
            "--stop-file",
            str(stop_file),
        ]
    )
    cmd = [
        sys.executable,
        str(LIVE_ENTRY),
        "--execute-live",
        "--output",
        str(window / "report.json"),
        "--scratch",
        str(window / "pcm"),
    ]
    child = subprocess.Popen(cmd)
    (window / "child.pid").write_text(f"{child.pid}\n")
    try:
        return child.wait(timeout=900)
    finally:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=30)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        stop_file.write_text("stop\n")
        try:
            monitor.wait(timeout=10)
        except subprocess.TimeoutExpired:
            monitor.terminate()
            monitor.wait(timeout=5)
        (window / "final-state.json").write_text(
            json.dumps({"tts": service_identity(), "memory": memory()}, indent=2) + "\n"
        )


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--execute", action="store_true")
    p.add_argument("--restore", action="store_true")
    p.add_argument("--telemetry", action="store_true")
    p.add_argument("--expected-head", default="")
    p.add_argument("--expected-runner-sha", default="")
    p.add_argument("--window", required=True)
    p.add_argument("--stop-file", default="")
    args = p.parse_args()
    window = Path(args.window)
    if args.restore:
        stop_known_pid(window)
        if args.stop_file:
            Path(args.stop_file).write_text("stop\n")
        return 0
    if args.telemetry:
        telemetry(window, Path(args.stop_file))
        return 0
    if not args.execute:
        raise SystemExit("choose --execute, --restore, or --telemetry")
    return execute(args)


if __name__ == "__main__":
    raise SystemExit(main())
