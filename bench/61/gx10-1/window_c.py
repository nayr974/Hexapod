"""Task 61 C supervisor.  The separately reviewed c_run.py owns request caps."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TASK60 = ROOT / "bench/60/gx10-1"
sys.path.insert(0, str(TASK60))
from run import gate, identity, onset, serve, utc  # noqa: E402
from window import UNITS, command, restore, state  # noqa: E402
from window_ab import held_onset_baseline, run_child  # noqa: E402

RUNNER = HERE / "c_run.py"
MEASURE_CEILING_S = 600


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plan() -> dict:
    return {
        "window": "C only",
        "runner": str(RUNNER.relative_to(ROOT)),
        "runner_must_exist_and_match_hash_before_stop": True,
        "generation_post_ceiling": 90,
        "tokenizer_post_ceiling": 20,
        "onset_to_foreground_lead_s": 3.0,
        "measure_ceiling_s": MEASURE_CEILING_S,
        "unit_ceiling_s": 840,
        "memory_max_mib": 768,
        "restoration": "finally plus independent ExecStopPost",
        "engine_changed": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--restore", action="store_true")
    parser.add_argument("--expected-head")
    parser.add_argument("--expected-runner-sha")
    parser.add_argument("--window", type=Path, required=True)
    args = parser.parse_args()
    receipt = args.window / "original-units.json"
    if args.restore:
        restore(receipt)
        return
    if not args.execute:
        print(json.dumps(plan(), indent=2))
        return

    assert "hexapod-task61-c.service" in Path("/proc/self/cgroup").read_text()
    assert os.environ.get("INVOCATION_ID")
    assert args.expected_runner_sha and RUNNER.is_file(), "reviewed C runner missing"
    assert sha(RUNNER) == args.expected_runner_sha, "C runner hash mismatch"
    assert args.expected_head
    head = command(["git", "rev-parse", "HEAD"], cwd=ROOT).stdout.strip()
    assert head == args.expected_head, "expected tested HEAD"
    assert not command(["git", "status", "--porcelain", "--untracked-files=no"],
                       cwd=ROOT).stdout, "tracked tree dirty"
    assert not command(["git", "status", "--porcelain", "--untracked-files=all",
                        "--", "brain", "tests"], cwd=ROOT).stdout, (
                            "production tree has untracked files")
    tests = json.loads((TASK60 / "tests-receipt.json").read_text())
    assert tests["passed"] and tests["exit_code"] == 0
    assert not command(["git", "diff", tests["source"], "HEAD", "--", "brain",
                        "tests", "pyproject.toml", "uv.lock"], cwd=ROOT).stdout
    assert state("hexapod-task60-tests.service") not in ("active", "activating")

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
    assert onset_start[0] is not None and not onset_start[1]

    args.window.mkdir(parents=True, exist_ok=False)
    receipt.write_text(json.dumps({"utc": utc(), "units": units,
        "readback": readback, "gate": initial_gate, "engine": boot,
        "revision": head, "onset": onset_start,
        "runner_sha256": sha(RUNNER), "manifest_sha256": sha(HERE / "MANIFEST.md"),
    }, indent=2))

    def interrupted(signum, _frame):
        raise RuntimeError(f"supervisor signal {signum}")

    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    try:
        for unit in UNITS:
            command(["systemctl", "--user", "stop", unit])
            assert state(unit) == "inactive"
        time.sleep(3)
        held_onset = held_onset_baseline(onset_start, onset())
        held_gate = gate(since)
        assert held_gate["passed"], held_gate
        saved = json.loads(receipt.read_text())
        saved["post_stop_onset"] = held_onset
        saved["post_stop_gate"] = held_gate
        receipt.write_text(json.dumps(saved, indent=2))
        run_child([str(ROOT / ".venv/bin/python"), str(RUNNER),
                   "--out", str(args.window / "measurement")],
                  args.window / "measurement.log", timeout_s=MEASURE_CEILING_S,
                  boot=boot, onset_start=held_onset,
                  trace=args.window / "memory.jsonl", serve_at=since,
                  initial_latest=held_gate["latest"])
        final_gate = gate(since)
        assert final_gate["passed"], final_gate
        (args.window / "completed.json").write_text(json.dumps({
            "status": "completed", "utc": utc(), "final_gate": final_gate,
        }, indent=2))
    finally:
        restore(receipt)


if __name__ == "__main__":
    main()
