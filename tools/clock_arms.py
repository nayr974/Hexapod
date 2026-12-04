#!/usr/bin/env python3
"""Brief 776: `make test-clock`'s four arms AT ONCE.

Until 776 `make test-clock` ran +30, +180 and +400 days and then the edge arm
one after another -- four whole runs of the same files in series, 45 minutes
of a LIGHT land on gx10-2 for a span's own files. The arms share nothing but
the files they read (each is its own pytest process with its own shifted
clock), so this runs the four as four processes at the same time, each of
which may itself be sharded (`--shards N`, `tools/test_shards.py`).

EVERY ARM KEEPS ITS OWN LOG AND ITS OWN VERDICT, exactly as the serial loop
had them: `<log>.30.log`, `<log>.180.log`, `<log>.400.log`, `<log>.edge.log`;
each offset's verdict is `tools/pytest_clock_shift.py`'s `check()` over that
log (the five known artefacts and nothing else, each with its property
re-derived), and the edge arm still refuses a log with no `clock-edge:`
line. The output is printed in the serial loop's order after all four end,
so a reader -- and `tools/four_gates.sh`'s `CLOCK` grep -- reads the same
lines in the same order it always did.

A sharded arm's driver exits 3 when the RUN is not whole (a shard short or
crashed); like any exit but 0 and 1 that is red here, never "the artefacts".

A RED IN ANY ARM IS THE GATE'S RED: each arm ends with `clock arm <name>
GREEN|RED`, the unexpected test ids are `check()`'s own lines under it, and
the exit is 1 if any arm is red. A pytest exit other than 0 or 1 (a crash,
an interrupt, a usage error) is a red on its own: a run that did not finish
is not a run whose failures matched the artefact list.

THE SERIAL TAIL (776b). Planning's rule is one test run at a time, and four arms
at once would run every `serial_tail` test (the 337 family's `push_gate.sh --land`
under its own 90 s limit) four at once. So the arms' files are collected once
first; if any test in them is marked `serial_tail`, every arm deselects it
(`PYTEST_SHARD_TAIL=exclude`), and once ALL arms have ended it runs per arm, one
pytest after another, under that arm's clock and environment, its output appended
to that arm's own log -- so `check()` and the arm's verdict cover it as before.

Stdlib only; runs on the box's python3.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import pathlib
import shlex
import shutil
import signal
import subprocess
import sys
import time

TOOLS_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parent
OFFSETS = ("30", "180", "400")
EDGE_DAYS = "30"
MARKS = "not replay and not live"
PYTEST_OPTS = ["-p", "pytest_clock_shift", "-p", "no:warnings",
               "--tb=line", "-q", "-q", "-m", MARKS]


def _shift_module():
    spec = importlib.util.spec_from_file_location(
        "clock_shift_for_arms", TOOLS_DIR / "pytest_clock_shift.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _shards_module():
    spec = importlib.util.spec_from_file_location("test_shards_for_arms",
                                                  TOOLS_DIR / "test_shards.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def arm_plan(n_arms: int, shards: int, cap: int) -> tuple[int, int]:
    """(arms at once, shards per arm) inside `cap` processes: the shards first
    come down to the cap, then the arms run as many at once as the rest
    allows -- down to one after another."""
    per_arm = max(1, min(shards, cap))
    return max(1, min(n_arms, cap // per_arm)), per_arm


def _uv() -> str:
    return (os.environ.get("UV") or shutil.which("uv")
            or str(pathlib.Path.home() / ".local" / "bin" / "uv"))


def arm_command(runner: list[str], shards: int, tests: list[str], cwd: str,
                opts: list[str], tail_excluded: bool = False) -> list[str]:
    if shards <= 1:
        return runner + opts + tests
    #: 776b: a sharded arm's driver is TOLD the tail is the sweep's, never left to
    #: read it from an inherited environment
    return ([sys.executable, str(TOOLS_DIR / "test_shards.py"), "--shards", str(shards),
             "--pytest", shlex.join(runner), "--cwd", cwd]
            + (["--tail-excluded"] if tail_excluded else []) + tests + ["--"] + opts)


def tail_files(runner: list[str], opts: list[str], tests: list[str], cwd: str,
               base: dict, sh) -> dict[str, int]:
    """{real path: count} of the `serial_tail` tests in `tests`: ONE collection,
    with the clock unshifted and the tail not deselected (776b)."""
    import json
    import tempfile
    with tempfile.TemporaryDirectory(prefix="clock-tail-") as d:
        report = pathlib.Path(d) / "collect.json"
        env = {k: v for k, v in base.items()
               if k not in (sh.TAIL_ENV, "PYTEST_CLOCK_SHIFT_DAYS", "PYTEST_CLOCK_EDGE")}
        env[sh.REPORT_ENV] = str(report)
        cmd = runner + opts + ["-p", sh.PLUGIN, "--collect-only",
                               f"--basetemp={pathlib.Path(d) / 'basetemp'}"] + tests
        got = subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        try:
            doc = json.loads(report.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            #: said out loud: the arms then run any tail test in their own runs
            print(f"clock arms: the serial-tail collection wrote no report (pytest exit "
                  f"{got.returncode}); NO serial tail this sweep")
            return {}
    paths = doc.get("paths", {})
    return {str(pathlib.Path(cwd, paths.get(f, f)).resolve()): n
            for f, n in doc.get("tail", {}).items() if n}


def main(argv: list[str]) -> int:
    #: `[arms args and test paths] -- [pytest options]`: the Makefile states
    #: the options (its arms pin `--tb=line -q -q` and the selector there);
    #: with none given, `PYTEST_OPTS` is the same set.
    opts = PYTEST_OPTS
    if "--" in argv:
        i = argv.index("--")
        argv, opts = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(prog="clock-arms")
    ap.add_argument("--log", required=True, help="log prefix: <log>.<arm>.log")
    ap.add_argument("--shards", type=int, default=1, help="shards per arm (1: one pytest)")
    ap.add_argument("--cwd", default=str(REPO_ROOT))
    ap.add_argument("--pytest", default="", help="the pytest command (default `$UV run pytest`)")
    ap.add_argument("--only", default="", help="comma list of arms (30,180,400,edge); default all")
    ap.add_argument("tests", nargs="*", default=["tests/"])
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True)

    shift = _shift_module()
    runner = shlex.split(args.pytest) if args.pytest else [_uv(), "run", "pytest"]
    tests = args.tests or ["tests/"]
    #: the Makefile's `$(filter-out tests/,...)`: the whole tree expects every
    #: artefact; a narrowed run only its own files'.
    files = None if tests == ["tests/"] else tests
    want = set(args.only.split(",")) if args.only else set(OFFSETS) | {"edge"}

    #: the fault handler on in every arm (`test_shards.GATE_ENV`, its one owner).
    base = _shards_module().gate_env(dict(os.environ))
    pp = base.get("PYTHONPATH")
    base["PYTHONPATH"] = f"{TOOLS_DIR}:{pp}" if pp else str(TOOLS_DIR)

    arms = []
    for d in OFFSETS:
        if d in want:
            arms.append({"name": f"+{d}", "days": d, "edge": False, "tests": tests,
                         "log": pathlib.Path(f"{args.log}.{d}.log")})
    edge_files: list[str] = []
    if "edge" in want:
        edge_files = shift.edge_select(tests, repo=pathlib.Path(args.cwd))
        if edge_files:
            arms.append({"name": "edge", "days": EDGE_DAYS, "edge": True, "tests": edge_files,
                         "log": pathlib.Path(f"{args.log}.edge.log")})

    procs: list[subprocess.Popen] = []

    def _stop(signum, _frame):
        for p in procs:
            if p.poll() is None:
                p.terminate()
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    #: 776 (gx10-1): ARMS x SHARDS PROCESSES, CAPPED BY MemAvailable the way
    #: `tools/test_shards.py` caps a suite (its constants, its reading).
    sh = _shards_module()
    #: never two test runs at once (776): the same wait-then-refuse as a suite's
    refused = sh.wait_for_a_quiet_box("test-clock")
    if refused is not None:
        return refused
    cap = sh.memory_cap()
    at_once, per_arm = arm_plan(max(1, len(arms)), args.shards, cap.n)
    lowered = (f" -- CLOCK_SHARDS={args.shards} LOWERED to {per_arm}: the memory cap is "
               f"{cap.n} process(es)" if per_arm < args.shards else "")
    print(f"clock arms: {at_once} at once x {per_arm} shard(s) ({cap.why()}){lowered}")

    #: 776b: the serial tail, found by one collection; no tail, nothing changes.
    tail = tail_files(runner, opts, tests, args.cwd, base, sh)
    if tail:
        print(f"clock arms: serial tail of {sum(tail.values())} test(s), after every arm "
              f"ended, one arm's at a time ({len(tail)} file(s), marked serial_tail)")
    for arm in arms:
        mine = {str(pathlib.Path(args.cwd, t).resolve()) for t in arm["tests"]}
        arm["tail"] = sorted(f for f in tail
                             if f in mine or any(f.startswith(m + os.sep) for m in mine))

    def _env(arm):
        env = dict(base)
        env["PYTEST_CLOCK_SHIFT_DAYS"] = arm["days"]
        if arm["edge"]:
            env["PYTEST_CLOCK_EDGE"] = "1"
        else:
            env.pop("PYTEST_CLOCK_EDGE", None)
        #: the selector is SET here or scrubbed, never inherited (776b)
        env.pop(sh.TAIL_ENV, None)
        if tail:
            env[sh.TAIL_ENV] = "exclude"
        return env

    #: the plugin that reads the tail's selector: a sharded arm's driver loads it
    arm_opts = opts + ["-p", sh.PLUGIN] if tail and per_arm <= 1 else opts

    def _launch(arm):
        env = _env(arm)
        cmd = arm_command(runner, per_arm, arm["tests"], args.cwd, arm_opts, bool(tail))
        fh = open(arm["log"], "w", encoding="utf-8")
        arm["t0"] = time.monotonic()
        arm["proc"] = subprocess.Popen(cmd, cwd=args.cwd, env=env, stdout=fh,
                                       stderr=subprocess.STDOUT)
        fh.close()
        procs.append(arm["proc"])
        print(f"test-clock: arm {arm['name']} started, pid {arm['proc'].pid}")

    #: at most `at_once` arms run; the next starts when one ends. Each arm's wall
    #: time is ITS OWN, taken when it ends.
    queue, running = list(arms), []
    while queue or running:
        while queue and len(running) < at_once:
            arm = queue.pop(0)
            _launch(arm)
            running.append(arm)
        for arm in list(running):
            rc = arm["proc"].poll()
            if rc is not None:
                arm["rc"], arm["secs"] = rc, time.monotonic() - arm["t0"]
                running.remove(arm)
        if running:
            time.sleep(0.2)

    #: 776b: EVERY ARM HAS ENDED; now each arm's tail, one pytest at a time, under
    #: that arm's clock, appended to that arm's log. Its exit joins the arm's.
    for arm in arms:
        if not arm["tail"]:
            continue
        if arm["rc"] == 5:
            arm["rc"] = 0  # every test of this arm was in the tail: nothing collected
        env = _env(arm)
        env[sh.TAIL_ENV] = "only"
        cmd = runner + opts + ["-p", sh.PLUGIN] + arm["tail"]
        t0 = time.monotonic()
        with open(arm["log"], "a", encoding="utf-8") as fh:
            fh.write(f"\n--- clock arm {arm['name']}: the serial tail, every arm ended ---\n")
            fh.flush()
            proc = subprocess.Popen(cmd, cwd=args.cwd, env=env, stdout=fh,
                                    stderr=subprocess.STDOUT)
            procs.append(proc)
            print(f"test-clock: arm {arm['name']} serial tail started, pid {proc.pid}")
            trc = proc.wait()
        arm["secs"] += time.monotonic() - t0
        arm["tail_rc"] = trc
        if trc not in (0, 1):
            arm["rc"] = trc if arm["rc"] in (0, 1) else arm["rc"]
        elif trc == 1 and arm["rc"] == 0:
            arm["rc"] = 1

    rc = 0
    for arm in arms:
        text = arm["log"].read_text(encoding="utf-8", errors="replace")
        red = False
        if arm["edge"]:
            print("=== edge: 1 s before 04:00 local at +30 days, stepping across it ===")
            print(f"  edge arm: {len(edge_files)} file(s); log {arm['log']}")
            line = next((ln for ln in text.splitlines()
                         if ln.startswith("clock-edge: collected")), None)
            if line is None:
                print("  edge arm: the log has no clock-edge line, so the clock was NOT moved")
                red = True
            else:
                print(line)
            code, lines = shift.check(text, edge_files)
        else:
            print(f"=== {arm['name']} days ===")
            print(f"  per-offset log: {arm['log']} (--tb=line: one")
            print("  path:lineno: line per failure). The verdict is the next line.")
            code, lines = shift.check(text, files)
        for ln in lines:
            print(ln)
        if arm["rc"] not in (0, 1):
            print(f"  pytest exit {arm['rc']}: the run did not complete, so its failures "
                  "were never all reported")
            red = True
        elif arm["rc"] == 1 and not any(ln.startswith(("FAILED ", "ERROR "))
                                        for ln in text.splitlines()):
            #: exit 1 is "tests failed": one that names NO test is not the
            #: artefacts failing, whatever `check()` reads from nothing.
            print("  pytest exit 1 and the log names no failing test")
            red = True
        red = red or code != 0
        print(f"  clock arm {arm['name']} {'RED' if red else 'GREEN'} "
              f"(pytest exit {arm['rc']}, {arm['secs']:.1f} s"
              + (f", serial tail exit {arm['tail_rc']}" if "tail_rc" in arm else "") + ")")
        rc = rc or (1 if red else 0)
    if "edge" in want and not edge_files:
        print("=== edge: 1 s before 04:00 local at +30 days, stepping across it ===")
        print("  edge arm: none of these files touches a day helper or 04:00")

    if rc == 0:
        print("test-clock: no literal in tests/ is inside a window the clock is")
        print("  walking towards, out to 400 days.")
    else:
        print("test-clock: read the lines above -- a CALENDAR FINDING is a literal")
        print("  stamp a TTL, a window or an age is read against; a STALE artefact")
        print("  means tools/pytest_clock_shift.py's ARTEFACTS list needs re-deriving;")
        print("  a NETWORK FAILURE died on name resolution and is neither (647).")
    return rc


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
