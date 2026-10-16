"""Stage 4's own thin producer-hold window. R4.

Why task 60's `window.py` and `swap.py` are not reused
-----------------------------------------------------
`bench/60/gx10-1/swap.py:90` asserts that
`git diff <tests-receipt.source> HEAD -- brain tests pyproject.toml uv.lock`
is EMPTY. The receipt's source is `756f9f7e` (2026-09-23T09:15:48Z); against
today's HEAD that diff is many hundreds of files. `window.py` carries the same
clean-tree and receipt gates (`window.py:52-58`), additionally requires that
it be running inside `hexapod-task60-window.service` with an `INVOCATION_ID`
(`window.py:49`, i.e. `systemd-run`), compares the installed unit files
byte-for-byte against `deploy/` (`window.py:66`), and hardcodes task 60's own
`run.py`/`isolated.py` invocations and labels (`window.py:76`). `swap.py` is
additionally hardwired to the d9d10 container pair (`:7-8`), to
`boot_actor.py` (`:39`) and to `systemd-run`.

So stage 4 writes this instead, and DECLARES the substitution as a deviation
in `manifest.md` §4 in task 69's shape. What is kept from task 60's window:
the saved original unit states, the restore-in-`finally`, the aggregated
restore failures, the state read-back after every unit action, and the
terminate/reap of the child before restoration.

The rules this script is held to
--------------------------------
  * a CEILING on the whole window AND a separate ceiling on the arm child;
  * it EXITS ON EVERY TERMINAL STATE, each with its own exit code (below);
  * NO busy-wait: the poll loop sleeps `--poll-s` between polls;
  * an instrument's output is NEVER redirected to /dev/null -- the child's
    stdout+stderr go to a named file under `--window`, and its size and tail
    are read back and printed;
  * verdicts come from READ-BACKS, not from exit codes: every unit action is
    followed by `systemctl --user show -p ActiveState --value` and the value
    is printed, and the arm's verdict is read from its own `status.json` and
    `rows.json`, not from the child's return code alone.

  --plan       print the exact ordered commands and exit. Changes nothing.
  --self-test  exercise the child runner's terminal states on harmless
               children, with NO producer hold. Changes nothing.
  --execute    do it.

Exit codes
  0 arm completed and producers restored, both read back
  2 preflight refused; nothing was stopped
  3 producer stop failed, or its read-back disagreed
  4 arm child exited non-zero
  5 arm child hit --child-timeout-s and was terminated and reaped
  6 the window ceiling was reached
  7 RESTORE FAILED -- an active recovery blocker, never a silent completion
  8 signalled
"""

from __future__ import annotations

import argparse
import datetime
import json
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
UNITS = ("brain.service", "perception.service")
VENV = Path("/home/ryan/Repos/Hexapod/.venv/bin/python3")

_SIGNALLED = {"n": None}


def _handle(signum, _frame):
    _SIGNALLED["n"] = signum


def utc() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat()


def systemctl(*argv: str, timeout: float = 90.0) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["systemctl", "--user", *argv], text=True, capture_output=True, timeout=timeout
    )


def active_state(unit: str) -> str:
    result = systemctl("show", unit, "-p", "ActiveState", "--value", timeout=30)
    if result.returncode != 0:
        return f"UNREADABLE rc={result.returncode} {result.stderr.strip()[:120]}"
    return result.stdout.strip() or "EMPTY"


def arm_command(container: str, out: Path, label: str) -> list[str]:
    return [
        str(VENV), str(HERE / "run_arm.py"),
        "--container", container, "--out", str(out), "--label", label,
    ]


def plan(args) -> dict:
    return {
        "arm": args.label,
        "container": args.container,
        "out": str(args.out),
        "window_dir": str(args.window),
        "window_ceiling_s": args.ceiling_s,
        "child_timeout_s": args.child_timeout_s,
        "poll_s": args.poll_s,
        "ordered": [
            "READ   systemctl --user show {brain,perception}.service -p ActiveState --value",
            "READ   /proc/meminfo MemAvailable/MemFree against run.py:43's floor",
            "READ   engine_identity.assert_serving(container, base)",
            f"WRITE  {args.window}/original-units.json",
            "STOP   systemctl --user stop brain.service",
            "STOP   systemctl --user stop perception.service",
            "READ   ActiveState of both, expect inactive, PRINTED",
            "SLEEP  --drain-s bounded drain, no inference retry",
            "RUN    " + " ".join(arm_command(args.container, args.out, args.label)),
            f"       stdout+stderr -> {args.window}/{args.label}.log (never /dev/null)",
            f"       polled every {args.poll_s}s; child ceiling {args.child_timeout_s}s; "
            f"window ceiling {args.ceiling_s}s",
            "READ   <out>/status.json and <out>/rows.json row count",
            "START  systemctl --user start perception.service   (finally)",
            "START  systemctl --user start brain.service         (finally)",
            "READ   ActiveState of both against the saved values, failures AGGREGATED",
        ],
        "not_done_here": [
            "no docker verb (the engine swap is the orchestrator's, outside this script)",
            "no systemd-run supervision (task 60's window.py:49 requirement, declared "
            "as a deviation in manifest.md)",
            "no tests-receipt gate (task 60's swap.py:90, infeasible; manifest.md)",
        ],
    }


def run_child(argv: list[str], log: Path, child_timeout_s: float,
              window_deadline: float, poll_s: float) -> tuple[int | None, str]:
    """Run the arm, polling with a sleep. Returns (returncode, reason).

    NOTE on a terminated child: SIGTERM loses whatever the child had buffered
    and not flushed. Task 60's harness prints each row with `flush=True`
    (`run.py:145`), so a timed-out arm still leaves every completed row in the
    log; a child that does not flush leaves nothing, and this script's
    self-test demonstrates both.
    """
    if str(log) in ("/dev/null", "/dev/zero"):
        raise ValueError(
            "REFUSED: an instrument's output may not be redirected to "
            f"{log}. Give the arm log a named path under --window."
        )
    log.parent.mkdir(parents=True, exist_ok=True)
    handle = log.open("w")
    start = time.monotonic()
    proc = subprocess.Popen(argv, cwd=str(REPO), stdout=handle, stderr=subprocess.STDOUT, text=True)
    reason = "completed"
    last_size = -1
    try:
        while True:
            code = proc.poll()
            if code is not None:
                reason = "completed"
                break
            now = time.monotonic()
            if _SIGNALLED["n"] is not None:
                reason = f"signal {_SIGNALLED['n']}"
                break
            if now - start >= child_timeout_s:
                reason = "child ceiling"
                break
            if now >= window_deadline:
                reason = "window ceiling"
                break
            size = log.stat().st_size if log.exists() else 0
            if size != last_size:
                print(f"    [{round(now - start)}s] {log.name} {size} bytes", flush=True)
                last_size = size
            time.sleep(poll_s)  # never a busy-wait
    finally:
        if proc.poll() is None:
            print(f"    terminating child (reason={reason})", flush=True)
            proc.terminate()
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                print("    child did not terminate in 20s; killing", flush=True)
                proc.kill()
                proc.wait(timeout=20)
        handle.close()
        assert proc.poll() is not None, "child not reaped"
    return proc.poll(), reason


def restore(saved: dict) -> list[str]:
    """Idempotent, aggregates failures, and reads back. Never silent."""
    failures: list[str] = []
    for unit in reversed(UNITS):
        want = saved["units"].get(unit)
        if want != "active":
            print(f"    {unit} was {want!r} before the window; not started", flush=True)
            continue
        result = systemctl("start", unit, timeout=180)
        print(f"    systemctl start {unit} rc={result.returncode} "
              f"{result.stderr.strip()[:160]}", flush=True)
        if result.returncode != 0:
            failures.append(f"{unit}: start rc={result.returncode}")
    for unit in UNITS:
        got = active_state(unit)
        want = saved["units"].get(unit)
        print(f"    READ-BACK {unit} ActiveState={got!r} (was {want!r})", flush=True)
        if got != want:
            failures.append(f"{unit}: read-back {got!r} != saved {want!r}")
    return failures


def meminfo_floor() -> tuple[bool, dict]:
    fields = {
        line.split(":")[0]: int(line.split()[1])
        for line in Path("/proc/meminfo").read_text().splitlines()
    }
    available, free = fields["MemAvailable"], fields["MemFree"]
    # run.py:43, restated so the window stops BEFORE the arm aborts mid-row.
    refuse = available < 4 * 1024 ** 2 or (free < 2.5 * 1024 ** 2 and available < 11 * 1024 ** 2)
    return (not refuse), {
        "MemAvailable_GiB": round(available / 1048576, 2),
        "MemFree_GiB": round(free / 1048576, 2),
        "floor": "available>=4GiB, or free>=2.5GiB with available>=11GiB (run.py:43)",
        "passes": not refuse,
    }


def self_test(args) -> int:
    print("### MARKER window.py --self-test: the child runner's terminal states, no hold")
    tmp = args.window
    tmp.mkdir(parents=True, exist_ok=True)
    failures = []

    cases = [
        ("clean exit 0", [sys.executable, "-c",
                          "import time,sys;print('child alive');sys.stdout.flush();time.sleep(2);print('child done')"],
         30.0, "completed", 0),
        ("non-zero exit", [sys.executable, "-c",
                           "import sys;print('child failing');sys.exit(9)"],
         30.0, "completed", 9),
        ("child ceiling fires and the child is reaped", [sys.executable, "-c",
                                                         "import sys,time;print('child sleeping');"
                                                         "sys.stdout.flush();time.sleep(600)"],
         3.0, "child ceiling", None),
        ("an UNFLUSHED child loses its output on SIGTERM (stated, not fixed)",
         [sys.executable, "-c", "import time;print('never flushed');time.sleep(600)"],
         3.0, "child ceiling", None),
    ]
    for name, argv, child_timeout, want_reason, want_code in cases:
        print(f"  -- case: {name}")
        log = tmp / ("selftest-" + name.split()[0] + ".log")
        deadline = time.monotonic() + 3600
        code, reason = run_child(argv, log, child_timeout, deadline, 0.5)
        size = log.stat().st_size
        tail = log.read_text().strip().splitlines()[-1:] or ["(empty)"]
        print(f"     returncode={code} reason={reason!r} log={size}B tail={tail[-1]!r}")
        if reason != want_reason:
            failures.append(f"{name}: reason {reason!r} != {want_reason!r}")
        if want_code is not None and code != want_code:
            failures.append(f"{name}: code {code} != {want_code}")
        if size == 0 and "UNFLUSHED" not in name:
            failures.append(f"{name}: log is EMPTY -- output was lost")
        if size == 0 and "UNFLUSHED" in name:
            print("     log is 0B, as expected: the child never flushed. "
                  "Task 60's run.py:145 flushes per row, so a timed-out arm "
                  "keeps every completed row.")

    print("  -- case: window ceiling fires even when the child ceiling has not")
    log = tmp / "selftest-windowceiling.log"
    code, reason = run_child(
        [sys.executable, "-c", "import sys,time;print('child sleeping');"
                               "sys.stdout.flush();time.sleep(600)"],
        log, 3600.0, time.monotonic() + 3.0, 0.5)
    print(f"     returncode={code} reason={reason!r} log={log.stat().st_size}B")
    if reason != "window ceiling":
        failures.append(f"window ceiling: reason {reason!r}")

    print("  -- case: the memory floor read")
    ok, detail = meminfo_floor()
    print(f"     {json.dumps(detail)}")

    print("  -- case: /dev/null is refused as a child log")
    try:
        run_child([sys.executable, "-c", "pass"], Path("/dev/null"), 5.0,
                  time.monotonic() + 10, 0.5)
        failures.append("/dev/null was accepted as a child log")
    except Exception as exc:
        print(f"     refused: {type(exc).__name__}: {str(exc)[:120]}")

    print()
    print(f"  SELF-TEST {'PASS' if not failures else 'FAIL'}")
    for failure in failures:
        print(f"    {failure}")
    return 0 if not failures else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--self-test", action="store_true")
    mode.add_argument("--execute", action="store_true")
    parser.add_argument("--container", help="REQUIRED with --execute; no default")
    parser.add_argument("--out", type=Path, help="REQUIRED with --execute; absolute; must not exist")
    parser.add_argument("--label", help="REQUIRED with --execute")
    parser.add_argument("--window", type=Path, required=True, help="receipt/log directory")
    parser.add_argument("--ceiling-s", type=float, default=3600.0, help="whole-window ceiling")
    parser.add_argument("--child-timeout-s", type=float, default=1900.0,
                        help="the arm's own ceiling; run.py's internal one is 1800s (run.py:67)")
    parser.add_argument("--poll-s", type=float, default=5.0)
    parser.add_argument("--drain-s", type=float, default=3.0)
    args = parser.parse_args()

    if args.self_test:
        return self_test(args)

    if args.plan:
        print("### MARKER window.py --plan (nothing executed)")
        print(json.dumps(plan(args), indent=2))
        return 0

    for name in ("container", "out", "label"):
        if not getattr(args, name):
            parser.error(f"--{name} is REQUIRED with --execute; there is no default")
    if not args.out.is_absolute():
        parser.error("--out must be absolute")
    if args.out.exists():
        parser.error(f"--out {args.out} exists; run.py:52 refuses it and so does this")

    signal.signal(signal.SIGTERM, _handle)
    signal.signal(signal.SIGINT, _handle)

    print(f"### MARKER window.py --execute arm={args.label} container={args.container} "
          f"ceiling={args.ceiling_s}s", flush=True)
    args.window.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + args.ceiling_s

    units = {unit: active_state(unit) for unit in UNITS}
    print(f"  producer states BEFORE: {units}", flush=True)
    ok, memory = meminfo_floor()
    print(f"  memory floor: {json.dumps(memory)}", flush=True)
    if not ok:
        print("  REFUSED: below run.py:43's floor. Nothing stopped.", flush=True)
        return 2

    sys.path.insert(0, str(HERE))
    import engine_identity  # noqa: E402

    try:
        binding = engine_identity.assert_serving(args.container, "http://127.0.0.1:18300")
        print(f"  serving binding: pid {binding['matching_pids']} of "
              f"{binding['container_id'][:16]}, delta {binding['delta_s_best']}s", flush=True)
    except Exception as exc:
        print(f"  REFUSED: {exc}", flush=True)
        return 2

    receipt = args.window / f"original-units-{args.label}.json"
    receipt.write_text(json.dumps(
        {"utc": utc(), "units": units, "memory": memory, "binding": binding,
         "arm": args.label, "container": args.container}, indent=2) + "\n")
    print(f"  wrote {receipt} ({receipt.stat().st_size} bytes)", flush=True)

    exit_code = 0
    try:
        for unit in UNITS:
            result = systemctl("stop", unit, timeout=180)
            got = active_state(unit)
            print(f"  systemctl stop {unit} rc={result.returncode}; READ-BACK "
                  f"ActiveState={got!r}", flush=True)
            if got != "inactive":
                print("  STOP READ-BACK DISAGREED; aborting before any request.", flush=True)
                return 3
        time.sleep(args.drain_s)

        log = args.window / f"{args.label}.log"
        code, reason = run_child(arm_command(args.container, args.out, args.label),
                                 log, args.child_timeout_s, deadline, args.poll_s)
        print(f"  arm child returncode={code} reason={reason!r}", flush=True)
        print(f"  read-back {log} {log.stat().st_size} bytes", flush=True)
        for line in log.read_text().strip().splitlines()[-12:]:
            print(f"    | {line}", flush=True)

        status_path, rows_path = args.out / "status.json", args.out / "rows.json"
        status = json.loads(status_path.read_text()) if status_path.exists() else None
        rows = len(json.loads(rows_path.read_text())) if rows_path.exists() else None
        print(f"  READ-BACK status.json={status} rows.json rows={rows}", flush=True)

        if reason == "child ceiling":
            exit_code = 5
        elif reason == "window ceiling":
            exit_code = 6
        elif reason.startswith("signal"):
            exit_code = 8
        elif code != 0:
            exit_code = 4
        elif status is None or status.get("status") != "completed" or rows != 144:
            print("  the child exited 0 but the READ-BACK is not a complete arm.", flush=True)
            exit_code = 4
    finally:
        print("  RESTORE (finally):", flush=True)
        failures = restore(json.loads(receipt.read_text()))
        if failures:
            print("  *** RESTORE FAILED -- an active recovery blocker: "
                  + "; ".join(failures), flush=True)
            exit_code = 7
        else:
            print("  restore read back clean.", flush=True)

    print(f"  WINDOW EXIT {exit_code}", flush=True)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
