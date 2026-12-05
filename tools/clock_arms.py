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

BRIEF 804: EVERY ARM IS SHARDED, THROUGH `make test`'S OWN RUNNER. One
pytest per arm took about 685 s over a 441-file span on gx10-2 while `make
test`'s twelve shards ran the whole suite in 154 s. So each arm is
`tools/test_shards.py` -- its one collection, its files split longest-first
over its shards, the count held (every test collected once runs exactly
once), its verdict line -- and:

  * THE SHARDS ARE SIZED TOGETHER (`allot`): the arms that run at once share
    ONE MemAvailable cap (`test_shards.memory_cap`, its margin and per-shard
    figure), so four arms never take four caps; the spare shards go to the
    arm with the most files per shard, an arm never gets more shards than
    files, and short of room for one process per arm the arms run fewer at
    once at one shard each. `--shards N` (CLOCK_SHARDS) is a per-arm ceiling.
  * THE OFFSET IS SET PER SHARD: the runner's `--env` puts
    PYTEST_CLOCK_SHIFT_DAYS (and the edge arm's PYTEST_CLOCK_EDGE) on the
    collection and on each shard by name, each shard's line prints it, and
    the names are removed from what the arm inherits, so a shard has no other
    way to get an offset. The edge arm needs one `clock-edge:` line PER SHARD.
  * THE NIGHT ARM (planning, after 803): the arm's files (the span's, like
    the offsets) with "now" at 01:30 local on the +30-day date, whatever the
    wall clock reads -- inside 00:00-04:00, where the calendar date is a day
    ahead of the note day (`mind.daynotes.NOTE_DAY_START_HOUR`). 803's test
    took its day as the calendar date and was red only in that window; the
    offset arms keep the wall clock's hour and the edge arm starts at 03:59:59
    over the day-helper files only. Each shard must end inside the window
    (`clock-night:` line), or the arm is red.
  * 800's PRIORITY: this process yields first (nice 19, idle I/O class) and
    every runner, collection and shard is its child.

A sharded arm's driver exits 3 when the RUN is not whole (a shard short or
crashed); like any exit but 0 and 1 that is red here, never "the artefacts".

A RED IN ANY ARM IS THE GATE'S RED: each arm ends with `clock arm <name>
GREEN|RED`, the unexpected test ids are `check()`'s own lines under it, and
the exit is 1 if any arm is red. A pytest exit other than 0 or 1 (a crash,
an interrupt, a usage error) is a red on its own: a run that did not finish
is not a run whose failures matched the artefact list.

Stdlib only; runs on the box's python3.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import pathlib
import re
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
#: 804: the night arm: the arm's files at local 01:30 on the +30-day date
NIGHT_DAYS = "30"
ARM_NAMES = (*OFFSETS, "edge", "night")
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


def allot(sizes: list[int], cap: int, asked: int = 0) -> tuple[int, list[int]]:
    """(arms at once, shards per arm) for arms of `sizes` test files inside ONE
    cap of `cap` processes (804).

    Every arm gets one shard; with room for fewer processes than arms, the
    arms run `cap` at once (at least one) at one shard each. Otherwise all run
    at once and the spare shards go one at a time to the arm with the most
    files per shard (ties to the earlier arm), never past an arm's file count
    and never past `asked` when it is given (> 0)."""
    n = len(sizes)
    if n == 0:
        return 1, []
    shards = [1] * n
    if cap < n:
        return max(1, cap), shards
    ceiling = [max(1, min(size, asked) if asked > 0 else size) for size in sizes]
    for _ in range(cap - n):
        room = [i for i in range(n) if shards[i] < ceiling[i]]
        if not room:
            break
        k = max(room, key=lambda i: (sizes[i] / shards[i], -i))
        shards[k] += 1
    return n, shards


def _test_files(paths: list[str], cwd: pathlib.Path) -> int:
    """How many test files `paths` name (a directory: its `test_*.py`)."""
    n = 0
    for p in paths:
        path = pathlib.Path(p) if pathlib.Path(p).is_absolute() else cwd / p
        n += len(list(path.rglob("test_*.py"))) if path.is_dir() else 1
    return max(1, n)


def _uv() -> str:
    return (os.environ.get("UV") or shutil.which("uv")
            or str(pathlib.Path.home() / ".local" / "bin" / "uv"))


#: the names an arm's offset travels in: set per shard, never inherited (804)
CLOCK_ENV = ("PYTEST_CLOCK_SHIFT_DAYS", "PYTEST_CLOCK_EDGE", "PYTEST_CLOCK_NIGHT")


def arm_command(runner: list[str], shards: int, tests: list[str], cwd: str,
                opts: list[str], setenv: dict | None = None,
                drop_shard: int = 0) -> list[str]:
    """One arm: `tools/test_shards.py` (`make test`'s runner) at `shards`, its
    offset handed as `--env` for the runner to set on every shard (804)."""
    cmd = [sys.executable, str(TOOLS_DIR / "test_shards.py"), "--shards", str(shards),
           "--pytest", shlex.join(runner), "--cwd", cwd]
    for k, v in (setenv or {}).items():
        cmd += ["--env", f"{k}={v}"]
    if drop_shard:
        cmd += ["--drop-shard", str(drop_shard)]
    return cmd + tests + ["--"] + opts


#: test_shards.py's own count line: `  <want> collected, <ran> run over <n> shard(s)`
_COUNT = re.compile(r"^  (\d+) collected, (\d+) run over (\d+) shard\(s\)$", re.M)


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
    ap.add_argument("--shards", type=int, default=0,
                    help="at most this many shards per arm (0, the default: sized "
                         "from MemAvailable over all the arms at once)")
    ap.add_argument("--drop-shard", type=int, default=0, metavar="K",
                    help="FAULT INJECTION: each arm plans shard K and never launches it")
    ap.add_argument("--cwd", default=str(REPO_ROOT))
    ap.add_argument("--pytest", default="", help="the pytest command (default `$UV run pytest`)")
    ap.add_argument("--only", default="", help="comma list of arms (30,180,400,edge); default all")
    ap.add_argument("tests", nargs="*", default=["tests/"])
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True)
    #: BRIEF 800 (b): the arms yield to the live units, as the shards do.
    print(_shards_module().yield_to_live("clock-arms"))

    shift = _shift_module()
    runner = shlex.split(args.pytest) if args.pytest else [_uv(), "run", "pytest"]
    tests = args.tests or ["tests/"]
    #: the Makefile's `$(filter-out tests/,...)`: the whole tree expects every
    #: artefact; a narrowed run only its own files'.
    files = None if tests == ["tests/"] else tests
    want = set(args.only.split(",")) if args.only else set(ARM_NAMES)
    if want - set(ARM_NAMES):
        #: an unknown name ran NOTHING and read green before 804
        print(f"clock-arms: --only names no arm: {','.join(sorted(want - set(ARM_NAMES)))} "
              f"(the arms: {','.join(ARM_NAMES)})", file=sys.stderr)
        return 2

    #: the fault handler on in every arm (`test_shards.GATE_ENV`, its one owner).
    base = _shards_module().gate_env(
        {k: v for k, v in os.environ.items() if k not in CLOCK_ENV})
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
    if "night" in want:
        arms.append({"name": "night", "days": NIGHT_DAYS, "edge": False, "night": True,
                     "tests": tests, "log": pathlib.Path(f"{args.log}.night.log")})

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
    #: 804: ONE cap over the arms at once, never one cap per arm
    at_once, shards = allot([_test_files(a["tests"], pathlib.Path(args.cwd)) for a in arms],
                            cap.n, args.shards)
    for arm, n in zip(arms, shards, strict=True):
        arm["shards"] = n
    lowered = (f" -- CLOCK_SHARDS={args.shards} LOWERED to {min(shards)}: the memory cap is "
               f"{cap.n} process(es)" if shards and args.shards > min(shards) else "")
    print(f"clock arms: {at_once} at once, {sum(shards)} shard(s) in all of a cap of "
          f"{cap.n} ({cap.why()}): "
          + " ".join(f"{a['name']}={a['shards']}" for a in arms) + lowered)

    def _launch(arm):
        setenv = {"PYTEST_CLOCK_SHIFT_DAYS": arm["days"]}
        if arm["edge"]:
            setenv["PYTEST_CLOCK_EDGE"] = "1"
        if arm.get("night"):
            setenv["PYTEST_CLOCK_NIGHT"] = "1"
        cmd = arm_command(runner, arm["shards"], arm["tests"], args.cwd, opts,
                          setenv, args.drop_shard)
        env = dict(base)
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

    rc = 0
    for arm in arms:
        text = arm["log"].read_text(encoding="utf-8", errors="replace")
        red = False
        if arm["edge"]:
            print("=== edge: 1 s before 04:00 local at +30 days, stepping across it ===")
            print(f"  edge arm: {len(edge_files)} file(s); log {arm['log']}")
            moved = [ln for ln in text.splitlines() if ln.startswith("clock-edge: collected")]
            m = _COUNT.search(text)
            if not moved:
                print("  edge arm: the log has no clock-edge line, so the clock was NOT moved")
                red = True
            else:
                print(moved[0])
                if m and len(moved) < int(m.group(3)):
                    print(f"  edge arm: {len(moved)} clock-edge line(s) for {m.group(3)} "
                          "shard(s), so the clock was NOT moved in every shard")
                    red = True
            code, lines = shift.check(text, edge_files)
        elif arm.get("night"):
            h, mi = shift.NIGHT_AT
            print(f"=== night: the arm's files at {h:02d}:{mi:02d} local on the +{NIGHT_DAYS}-day "
                  f"date, inside 00:00-{shift.EDGE_HOUR:02d}:00 ===")
            print(f"  night arm: log {arm['log']}")
            ends = [ln for ln in text.splitlines() if ln.startswith("clock-night: the run ended")]
            m = _COUNT.search(text)
            inside = [ln for ln in ends if ", inside " in ln]
            if ends:
                print(ends[-1])
            if not m or len(inside) < int(m.group(3)):
                print(f"  night arm: {len(inside)} shard(s) of {m.group(3) if m else '?'} ended "
                      "inside the window, so the run was NOT held inside 00:00-04:00 local")
                red = True
            code, lines = shift.check(text, files)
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
        m = _COUNT.search(text)
        count = (f", {m.group(1)} tests collected once, {m.group(2)} run, "
                 f"{m.group(3)} shard(s)" if m else ", NO COUNT LINE from the runner")
        red = red or m is None
        print(f"  clock arm {arm['name']} {'RED' if red else 'GREEN'} "
              f"(exit {arm['rc']}, {arm['secs']:.1f} s{count})")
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
