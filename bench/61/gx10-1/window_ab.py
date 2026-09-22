"""Task 61 A/B supervised producer hold with independent restoration."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import sqlite3
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TASK60 = ROOT / "bench/60/gx10-1"
import sys
sys.path.insert(0, str(TASK60))
from run import (CURRENT, DB, error, gate, identity, memory_margin,
                 memory_snapshot, onset, serve, utc)  # noqa: E402
from window import UNITS, command, restore, state  # noqa: E402

EXPECTED_ADAPTER_SHA = "621be2dc37f969d2d02ca494abebc9daceb2573797fa75fc53ef46ca087d1724"
MAX_WINDOW_S = 1500


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def held_onset_baseline(initial: tuple, stopped: tuple) -> tuple:
    """Allow only the verified RuntimeDirectory cleanup at producer stop."""
    if initial[0] is None or initial[1]:
        raise RuntimeError("initial onset writer missing or busy")
    if stopped == initial:
        return stopped
    if stopped == (None, False):
        return stopped
    raise RuntimeError(f"unexpected onset transition at producer stop: {stopped!r}")


def run_child(argv: list[str], log: Path, *, timeout_s: float, boot: dict,
              onset_start: tuple, trace: Path, serve_at: str,
              initial_latest: int) -> None:
    started = time.monotonic()
    with log.open("w") as output:
        process = subprocess.Popen(argv, cwd=ROOT, stdout=output,
                                   stderr=subprocess.STDOUT, text=True,
                                   env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        try:
            while process.poll() is None:
                if time.monotonic() - started >= timeout_s:
                    raise TimeoutError(f"child wall ceiling {timeout_s}s")
                memory = memory_snapshot()
                memory_margin(memory)
                with trace.open("a") as stream:
                    stream.write(json.dumps(memory) + "\n")
                    stream.flush()
                with sqlite3.connect(DB, uri=True, timeout=1) as database:
                    if database.execute(CURRENT).fetchall():
                        raise RuntimeError("production run active during hold")
                    if database.execute("SELECT 1 FROM runs WHERE id>? LIMIT 1",
                                        (initial_latest,)).fetchone():
                        raise RuntimeError("production run transition during hold")
                    errors = sum(error(row[0]) for row in database.execute(
                        "SELECT error FROM runs WHERE state='ERROR' AND ts>=?", (serve_at,)))
                    if errors:
                        raise RuntimeError("new engine error during hold")
                if identity() != boot:
                    raise RuntimeError("engine boot identity changed")
                if onset() != onset_start:
                    raise RuntimeError("production onset changed")
                if any(state(unit) != "inactive" for unit in UNITS):
                    raise RuntimeError("producer restarted during hold")
                time.sleep(1)
            if process.returncode:
                raise RuntimeError(f"child exit {process.returncode}: {log.read_text()[-2000:]}")
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
            if process.poll() is None:
                raise RuntimeError("child was not reaped")


def plan() -> dict:
    return {
        "window": "A/B only",
        "steps": ["same-call exact HEAD/test/unit/gate checks",
                  "save active producers; stop brain and perception",
                  "Task62 balanced transport measure: exactly 144 POSTs",
                  "real assembly align/build/reseal: hard cap 56 POSTs",
                  "prospective B: hard cap 80 generation POSTs",
                  "restore every originally active producer"],
        "tokenizer_post_ceiling": 200,
        "generation_post_ceiling": 80,
        "wall_ceiling_s": MAX_WINDOW_S,
        "per_transport_arm_wall_s": 60,
        "engine_changed": False,
        "ExecStopPost": "direct interpreter window_ab.py --restore",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--restore", action="store_true")
    parser.add_argument("--expected-head")
    parser.add_argument("--window", type=Path, required=True)
    args = parser.parse_args()
    receipt = args.window / "original-units.json"
    if args.restore:
        restore(receipt)
        return
    if not args.execute:
        print(json.dumps(plan(), indent=2))
        return
    assert "hexapod-task61-ab.service" in Path("/proc/self/cgroup").read_text()
    assert os.environ.get("INVOCATION_ID")
    started = time.monotonic()
    args.window.mkdir(parents=True, exist_ok=False)

    assert args.expected_head
    head = command(["git", "rev-parse", "HEAD"], cwd=ROOT).stdout.strip()
    assert head == args.expected_head, "expected tested HEAD"
    assert not command(["git", "status", "--porcelain", "--untracked-files=no"],
                       cwd=ROOT).stdout, "tracked tree dirty"
    assert not command(["git", "status", "--porcelain", "--untracked-files=all",
                        "--", "brain", "tests"], cwd=ROOT).stdout, (
                            "production tree has untracked files")
    test_receipt = json.loads((TASK60 / "tests-receipt.json").read_text())
    assert test_receipt["passed"] and test_receipt["exit_code"] == 0
    assert not command(["git", "diff", test_receipt["source"], "HEAD", "--",
                        "brain", "tests", "pyproject.toml", "uv.lock"], cwd=ROOT).stdout
    assert state("hexapod-task60-tests.service") not in ("active", "activating")
    adapter = ROOT / "bench/62/gx10-2/transport_adapter.py"
    assert sha(adapter) == EXPECTED_ADAPTER_SHA
    assert sha(ROOT / "bench/60/gx10-1/fixture.json") == "079aa4141b556cf01badb8b5f19e38b28463488b16106ea2f5e8b8ca4a2eb9eb"
    units = {unit: state(unit) for unit in UNITS}
    assert all(value == "active" for value in units.values())
    readback = {}
    for unit in UNITS:
        installed = Path.home() / ".config/systemd/user" / unit
        assert installed.read_bytes() == (ROOT / "deploy" / unit).read_bytes()
        readback[unit] = command(["systemctl", "--user", "show", unit,
            "-p", "FragmentPath", "-p", "DropInPaths", "-p", "ExecStart",
            "-p", "KillMode", "-p", "TimeoutStopUSec"]).stdout
        assert "DropInPaths=\n" in readback[unit]
    boot = identity()
    since = serve(boot)
    initial_gate = gate(since)
    assert initial_gate["passed"], initial_gate
    onset_start = onset()
    assert not onset_start[1]
    receipt.write_text(json.dumps({"utc": utc(), "units": units,
        "readback": readback, "gate": initial_gate, "engine": boot,
        "revision": head, "onset": onset_start,
        "hashes": {path.name: sha(path) for path in
                   (adapter, HERE / "transport_live.py", HERE / "assembly.py",
                    HERE / "prospective.py", HERE / "MANIFEST.md")}}, indent=2))

    def interrupted(signum, _frame):
        raise RuntimeError(f"supervisor signal {signum}")

    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    try:
        for unit in UNITS:
            command(["systemctl", "--user", "stop", unit])
            assert state(unit) == "inactive"
        time.sleep(3)
        # Stopping the sole OnsetWriter removes its tmpfs file.  Establish the
        # measurement baseline after that expected cleanup; any subsequent
        # tuple change is still fatal.  The same post-drain gate also excludes
        # terminal rows flushed by producer shutdown from the measured epoch.
        held_onset = held_onset_baseline(onset_start, onset())
        held_gate = gate(since)
        assert held_gate["passed"], held_gate
        saved = json.loads(receipt.read_text())
        saved["post_stop_onset"] = held_onset
        saved["post_stop_gate"] = held_gate
        receipt.write_text(json.dumps(saved, indent=2))
        commands = [
            ("transport", [str(ROOT / ".venv/bin/python"), str(HERE / "transport_live.py"),
                           "--out", str(args.window / "transport")], 400),
            ("assembly", [str(ROOT / ".venv/bin/python"), str(HERE / "assembly.py"),
                          "--out", str(args.window / "assembly")], 60),
            ("prospective", [str(ROOT / ".venv/bin/python"), str(HERE / "prospective.py"),
                             "--out", str(args.window / "prospective"),
                             "--label", "task61-ab"], 780),
        ]
        for label, argv, ceiling in commands:
            remaining = MAX_WINDOW_S - (time.monotonic() - started)
            if remaining <= 0:
                raise TimeoutError("A/B window ceiling")
            run_child(argv, args.window / f"{label}.log",
                      timeout_s=min(ceiling, remaining), boot=boot,
                      onset_start=held_onset, trace=args.window / "memory.jsonl",
                      serve_at=since, initial_latest=held_gate["latest"])
            after = gate(since)
            assert after["passed"], after
        (args.window / "completed.json").write_text(json.dumps({
            "status": "completed", "utc": utc(),
            "elapsed_s": time.monotonic() - started,
        }, indent=2))
    finally:
        restore(receipt)


if __name__ == "__main__":
    main()
