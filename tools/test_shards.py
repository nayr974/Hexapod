#!/usr/bin/env python3
"""Brief 776: run the suite as N pytest processes at once, and prove the N
together ran exactly what one would have.

`make test SHARDS=N` is the front door (`SHARDS=1` is the one-process run
this replaced, and does not come here). Ryan: "These test runs seem rather
inefficient, is there a way to speed them up?" -- one pytest over ~18,000
tests is one core of a twenty-core box.

WHAT IT DOES, in order:

  1. COLLECT ONCE. `pytest --collect-only -p pytest_shard` with the caller's
     options and paths: the baseline, per FILE, after every deselection.
  2. SPLIT THE FILES, never the tests inside one (a module-scoped fixture is
     shared within a file; the same reason `pytest_order_shuffle` shuffles
     files). Longest-first onto the lightest shard, weighted by the KEPT
     timings file (`tools/test_shard_timings.json`); a file it does not know
     is weighted by its test count at the known files' mean per-test time.
  3. RUN N PROCESSES AT ONCE, each handed ITS files explicitly, each with its
     OWN room: `--basetemp` and `TMPDIR` (see ISOLATION below), each with
     its own log.
  4. SUM AND CHECK. Every shard's `pytest_shard` report is read; a shard with
     no report is a red (it crashed or was killed, and said nothing), a shard
     whose collected count differs from what it was handed is a COUNT
     MISMATCH, and the sum over shards must equal the baseline -- the check
     `tools/test_orders.py` makes, for the reason it makes it: A TRUNCATED RUN
     ALSO EXITS 0.
  4b. THE SERIAL TAIL (776b, planning's ruling after wb7's FULL of 2026-12-04).
     A test marked `serial_tail` (the 337 family in tests/test_push_gate.py,
     which drive `push_gate.sh --land` under their OWN 90 s limits) is
     deselected from every shard (`PYTEST_SHARD_TAIL=exclude`), and once EVERY
     shard has exited it runs as ONE pytest (`=only`), its own room and log,
     with nothing else of this run alive -- so its limits mean what they meant
     before the suite was sharded. No limit is raised. The count check covers
     shards plus tail: their sum must equal the one collection. The one-process
     `make test SHARDS=1` does not come here: there the tail is in the single
     run, in file order, which is alone by construction.
  5. PRINT. Each shard's whole log (so `-rs` skip lines, `--tb=line` entries
     and `clock-edge:` lines reach whatever reads this output), then every red
     id ANCHORED (`FAILED <id>` / `ERROR <id>`) unless that shard's log
     already carried it at column 0, then one pytest-shaped summary line and
     a `test-shards: OK|RED` verdict.

ISOLATION (what N concurrent sessions actually share, found by running them):
  * pytest's basetemp ROOT is per user (`$TMPDIR/pytest-of-<user>`) and every
    session prunes it to its newest three: N sessions delete each other's
    trees. Each shard gets `--basetemp=<room>/basetemp`.
  * `tempfile` and `mkdtemp`: `TMPDIR=<room>/tmp`, so a fixed name under the
    system temp dir is per shard too.
  Anything else that collides is a cross-file leak in a TEST and is fixed
  there: a shard-only failure is never pinned to a shard.

EXIT: 0 green; 1 red tests and nothing else; 4 REFUSED beside another test run
(nothing ran); 3 the RUN is not whole (a shard
with no report, a count mismatch, a pytest exit with no red test); 2 usage.

`--drop-shard K` is the FAULT INJECTION: shard K is planned and never
launched, so the count check is seen to fail. `--drop-tail` is the same for the
serial tail. Never a receipt.

Stdlib only; runs on the box's python3 like `tools/test_orders.py`.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from typing import NamedTuple

TOOLS_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parent
PLUGIN = "pytest_shard"
REPORT_ENV = "PYTEST_SHARD_REPORT"
#: 776b: the serial tail's selector, read by `pytest_shard` (its one owner of the
#: marker): "exclude" in every shard, "only" in the tail.
TAIL_ENV = "PYTEST_SHARD_TAIL"
#: Planning, after the three exit-139s of 12-03: every pytest a gate starts runs
#: with the fault handler on, so a SIGSEGV prints every thread's Python stack
#: instead of a bare 139. THE ONE OWNER for the Python drivers: each shard (and
#: its collection) here and each clock arm (`tools/clock_arms.py`) take it from
#: `gate_env`; the Makefile's `export PYTHONFAULTHANDLER` covers the recipes
#: that call pytest themselves (tests/test_gate_faulthandler.py).
GATE_ENV = {"PYTHONFAULTHANDLER": "1"}


def gate_env(base_env: dict) -> dict:
    """`base_env` with `GATE_ENV` over it: the environment of a gate's pytest."""
    return {**base_env, **GATE_ENV}
DEFAULT_TIMINGS = TOOLS_DIR / "test_shard_timings.json"

#: ---- THE SHARD COUNT IS THE BOX'S MEMORY'S, read at start (776, gx10-1).
#: gx10-1 serves Tier A and had ~18.5 GiB of 121.6 GiB available; three pytest
#: SIGSEGVs there came with several pytests at once and ~16 GiB free. A fixed 12
#: is a gx10-2 number, so: n = min(DEFAULT_SHARDS, floor((MemAvailable - MARGIN) /
#: PER_SHARD)), never below 1, and an explicit --shards is lowered to it too.
#:
#: DEFAULT_SHARDS: the fastest of 4, 8 and 12 measured on gx10-2 (12: 165 s against
#: 1643 s for one process; the largest single file, ~150 s, is the floor past it).
DEFAULT_SHARDS = 12
#: PER_SHARD_GIB: the PEAK RSS of ONE pytest running the WHOLE suite (1.40 GiB,
#: `make test SHARDS=1` sampled every 5 s on gx10-2). A shard holds fewer modules
#: (0.68-0.94 GiB measured at 4-12 shards), so the whole-suite figure is the
#: upper bound: it is what a shard COULD cost, and a cap is about the worst case.
PER_SHARD_GIB = 1.4
#: THE MARGIN, PER BOX: held back from the shards for everything that is NOT this
#: run. The 8 GiB every box keeps is the engine's and live units' growth while the
#: suite runs (a turn's buffers, an STT/TTS reload, a decision call) and the
#: kernel's own reserve -- half the ~16 GiB free at which gx10-1's three segfaults
#: came, so even a cap filled to the last shard leaves more free than it had then.
#: gx10-2 adds its Tier B watchdog's floor: below 16 GiB MemAvailable the watchdog
#: kills Tier B (2026-11-07 a bench balloon took TTS down that way), so a test run
#: there must never spend into it. An unknown host takes gx10-2's figure: a box
#: nobody has measured gets the safe side.
LIVE_GROWTH_MARGIN_GIB = 8.0
GX10_2_WATCHDOG_FLOOR_GIB = 16.0
MARGIN_GIB_BY_HOST = {
    "gx10-1": LIVE_GROWTH_MARGIN_GIB,
    "gx10-2": GX10_2_WATCHDOG_FLOOR_GIB + LIVE_GROWTH_MARGIN_GIB,
}
UNKNOWN_HOST_MARGIN_GIB = GX10_2_WATCHDOG_FLOOR_GIB + LIVE_GROWTH_MARGIN_GIB
MEMINFO_ENV = "TEST_SHARDS_MEMINFO"  # a test's seam; the box's is /proc/meminfo
HOST_ENV = "TEST_SHARDS_HOST"  # a test's seam; the box's is its hostname


def host_margin() -> tuple[str, float]:
    import socket
    host = os.environ.get(HOST_ENV) or socket.gethostname().split(".")[0]
    return host, MARGIN_GIB_BY_HOST.get(host, UNKNOWN_HOST_MARGIN_GIB)


class MemoryCap(NamedTuple):
    n: int
    avail_gib: float | None
    margin: float = UNKNOWN_HOST_MARGIN_GIB
    host: str = "?"

    def why(self) -> str:
        avail = "UNREAD" if self.avail_gib is None else f"{self.avail_gib:.1f} GiB"
        known = "" if self.host in MARGIN_GIB_BY_HOST else ", unknown host"
        return (f"MemAvailable {avail}, margin {self.margin:.1f} ({self.host}{known}), "
                f"per shard {PER_SHARD_GIB:.1f}")


def memory_cap(default: int = DEFAULT_SHARDS) -> MemoryCap:
    """How many pytest processes this box's MemAvailable allows, now.

    An UNREADABLE meminfo gives 1, never the default: a cap nobody could read
    is not a cap that allows twelve."""
    path = os.environ.get(MEMINFO_ENV) or "/proc/meminfo"
    host, margin = host_margin()
    try:
        with open(path, encoding="utf-8") as fh:
            kb = next(int(ln.split()[1]) for ln in fh if ln.startswith("MemAvailable:"))
    except (OSError, ValueError, StopIteration, IndexError):
        return MemoryCap(1, None, margin, host)
    avail = kb / (1024 * 1024)
    n = max(1, min(default, int((avail - margin) // PER_SHARD_GIB)))
    return MemoryCap(n, avail, margin, host)


#: ---- NEVER TWO TEST RUNS AT ONCE ON ONE BOX (776, planning's rule) -------------
#: A pytest that is not this run's (a scan of /proc for python processes running
#: pytest, outside this run's own process tree) makes this run WAIT, up to
#: `TEST_SHARDS_WAIT_S` (default 600 s, polled every 10 s), and then REFUSE at exit 4
#: naming each one by pid. "This run's own tree" is the subtree of the HIGHEST
#: ancestor that is itself a test process (pytest, test_shards.py, clock_arms.py):
#: so a sharded suite's shards, one clock sweep's arms, and a test that drives this
#: tool from inside pytest are all one run. `TEST_SHARDS_ALLOW_CONCURRENT=<reason>`
#: overrides it, printed with the reason and the pids; no gate script needs it
#: (four_gates, the nightly and push_gate --land run their gates one after another).
ALLOW_ENV = "TEST_SHARDS_ALLOW_CONCURRENT"
#: A TEST'S SEAM, as `TEST_SHARDS_MEMINFO` is for memory: a JSON file
#: `{"self": <pid>, "procs": [[pid, ppid, [argv...]], ...]}` read INSTEAD of /proc.
#: Every arm of this guard hands it one; none reads the box's real table (776's
#: own FULL receipt on gx10-1 went red when an arm did, beside the gate's arms).
PS_ENV = "TEST_SHARDS_PS"
WAIT_ENV = "TEST_SHARDS_WAIT_S"
DEFAULT_WAIT_S = 600.0
REFUSED_EXIT = 4


def _procs() -> dict[int, tuple[int, list[str]]]:
    out = {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open(f"/proc/{d}/stat", encoding="utf-8", errors="replace") as fh:
                ppid = int(fh.read().rsplit(")", 1)[1].split()[1])
            with open(f"/proc/{d}/cmdline", "rb") as fh:
                argv = [a.decode(errors="replace") for a in fh.read().split(b"\0") if a]
        except (OSError, ValueError, IndexError):
            continue
        out[int(d)] = (ppid, argv)
    return out


def _is_pytest(argv: list[str]) -> bool:
    if not argv or "python" not in os.path.basename(argv[0]):
        return False
    return any(os.path.basename(a) == "pytest" or (a == "pytest" and argv[i - 1] == "-m")
               for i, a in enumerate(argv[1:], 1))


def _is_test_process(argv: list[str]) -> bool:
    return _is_pytest(argv) or any(os.path.basename(a) in ("test_shards.py", "clock_arms.py")
                                   for a in argv[:3])


def _table() -> tuple[dict[int, tuple[int, list[str]]], int]:
    fake = os.environ.get(PS_ENV)
    if not fake:
        return _procs(), os.getpid()
    with open(fake, encoding="utf-8") as fh:
        doc = json.load(fh)
    return {int(p): (int(pp), list(argv)) for p, pp, argv in doc["procs"]}, int(doc["self"])


def foreign_pytests() -> list[tuple[int, str]]:
    """(pid, command) of every pytest on the box outside this run's own tree."""
    procs, me = _table()
    root, pid, seen = me, me, set()
    while pid in procs and pid not in seen and pid > 1:
        seen.add(pid)
        if _is_test_process(procs[pid][1]):
            root = pid
        pid = procs[pid][0]
    children: dict[int, list[int]] = {}
    for p, (pp, _) in procs.items():
        children.setdefault(pp, []).append(p)
    own, stack = {root}, [root]
    while stack:
        for c in children.get(stack.pop(), []):
            if c not in own:
                own.add(c)
                stack.append(c)
    return [(p, " ".join(argv)[:160]) for p, (_, argv) in sorted(procs.items())
            if p not in own and _is_pytest(argv)]


def wait_for_a_quiet_box(label: str = "test-shards") -> int | None:
    """None to proceed; REFUSED_EXIT when another run held the box past the bound."""
    allow = os.environ.get(ALLOW_ENV, "").strip()
    others = foreign_pytests()
    if allow:
        if others:
            print(f"{label}: CONCURRENT RUN ALLOWED ({ALLOW_ENV}={allow}) beside "
                  + "; ".join(f"pid {p}: {c}" for p, c in others))
        return None
    try:
        bound = float(os.environ.get(WAIT_ENV, "") or DEFAULT_WAIT_S)
    except ValueError:
        bound = DEFAULT_WAIT_S
    t0 = time.monotonic()
    said = False
    while others:
        waited = time.monotonic() - t0
        if waited >= bound:
            print(f"{label}: REFUSED: another test run is on this box after waiting "
                  f"{waited:.0f} s (bound {bound:.0f} s, {WAIT_ENV}); nothing was run. "
                  "Never two test runs at once:")
            for p, c in others:
                print(f"  pid {p}: {c}")
            print(f"  Wait for it to end, or set {ALLOW_ENV}=<reason> if this run is "
                  "part of it.")
            return REFUSED_EXIT
        if not said:
            print(f"{label}: WAITING up to {bound:.0f} s for another test run to end: "
                  + "; ".join(f"pid {p}" for p, _ in others))
            said = True
        time.sleep(min(10.0, max(0.1, bound - waited)))
        others = foreign_pytests()
    return None


def choose(asked: int | None) -> tuple[int, str]:
    """The shard count and the line that says how it was chosen."""
    cap = memory_cap()
    if asked is None:
        return cap.n, f"shards: {cap.n} ({cap.why()})"
    if asked > cap.n:
        return cap.n, (f"shards: {cap.n} ({cap.why()}) -- SHARDS={asked} LOWERED to {cap.n}: "
                       "the memory cap is the smaller")
    return asked, f"shards: {asked} ({cap.why()}) -- SHARDS={asked} as given"
#: a file the timings do not know, when no file is known at all
FALLBACK_PER_TEST_S = 0.05
#: pytest's own summary order, so the line reads like the one-process run's
SUMMARY_ORDER = ("failed", "passed", "skipped", "deselected", "xfailed",
                 "xpassed", "error")


def _uv() -> str:
    from_env = os.environ.get("UV")
    if from_env:
        return from_env
    return shutil.which("uv") or str(pathlib.Path.home() / ".local" / "bin" / "uv")


def split_argv(argv: list[str]) -> tuple[list[str], list[str]]:
    """`[driver args and paths] -- [pytest options]`."""
    if "--" in argv:
        i = argv.index("--")
        return argv[:i], argv[i + 1:]
    return argv, []


def load_timings(path: pathlib.Path | None) -> dict[str, float]:
    if path is None:
        return {}
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    files = doc.get("files", doc) if isinstance(doc, dict) else {}
    return {k: float(v) for k, v in files.items() if isinstance(v, (int, float))}


#: 776b: the kept file's key for the serial tail's measured wall seconds
SERIAL_TAIL_KEY = "serial_tail_s"


def _serial_tail_s(path: pathlib.Path | None) -> float | None:
    try:
        v = json.loads(path.read_text(encoding="utf-8")).get(SERIAL_TAIL_KEY)
    except (OSError, ValueError, AttributeError):
        return None
    return float(v) if isinstance(v, (int, float)) else None


def weights(counts: dict[str, int], timings: dict[str, float]) -> dict[str, float]:
    known = [(timings[f], counts[f]) for f in counts if f in timings and counts[f]]
    per_test = (sum(s for s, _ in known) / sum(n for _, n in known)
                if known else FALLBACK_PER_TEST_S)
    return {f: timings.get(f, n * per_test) for f, n in counts.items()}


def plan(counts: dict[str, int], timings: dict[str, float], n: int) -> list[list[str]]:
    """Files onto at most `n` shards, longest first onto the lightest.

    Deterministic: ties break on the file name, so the same tree and timings
    give the same shards (a shard-only red is replayable from its file list).
    """
    w = weights(counts, timings)
    n = max(1, min(n, len(counts)))
    shards: list[list[str]] = [[] for _ in range(n)]
    load = [0.0] * n
    for f in sorted(counts, key=lambda f: (-w[f], f)):
        k = min(range(n), key=lambda i: (load[i], i))
        shards[k].append(f)
        load[k] += w[f]
    return [sorted(s) for s in shards if s]


def room_env(base_env: dict, room: pathlib.Path, report: pathlib.Path,
             tail_mode: str = "") -> dict:
    """One child's environment: its own temp dir and report, and the tail selector
    SET BY THIS DRIVER, never inherited (776b, gx10-1's FULL on b36a6db8: a run
    nested in an outer shard inherited `exclude`, its one collection was filtered,
    its tail never ran and the count still read OK). "" scrubs it."""
    env = gate_env(base_env)
    env.pop(TAIL_ENV, None)
    if tail_mode:
        env[TAIL_ENV] = tail_mode
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = f"{TOOLS_DIR}:{existing}" if existing else str(TOOLS_DIR)
    (room / "tmp").mkdir(parents=True, exist_ok=True)
    env["TMPDIR"] = str(room / "tmp")
    env[REPORT_ENV] = str(report)
    return env


def _read(path: pathlib.Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _summary(outcomes: dict[str, int], secs: float) -> str:
    parts = []
    for key in SUMMARY_ORDER:
        n = outcomes.get(key, 0)
        if n:
            label = "errors" if key == "error" and n != 1 else key
            parts.append(f"{n} {label}")
    return f"{', '.join(parts) or 'no tests ran'} in {secs:.2f}s"


def run_tail(args, tail: dict[str, int], base: dict, rows: list[dict],
             procs: list[subprocess.Popen], top: pathlib.Path, runner: list[str],
             pytest_opts: list[str], cwd: pathlib.Path) -> dict:
    """776b: THE SERIAL TAIL, one pytest over the `serial_tail` tests, started only
    once every shard in `rows` has exited; a row shaped like a shard's."""
    files = sorted(tail)
    room, report, log = top / "tail", top / "tail.json", top / "tail.log"
    real = [base.get("paths", {}).get(f, f) for f in files]
    cmd = runner + pytest_opts + ["-p", PLUGIN, f"--basetemp={room / 'basetemp'}"] + real
    env = room_env(os.environ, room, report, "only")
    handed = sum(tail.values())
    out = {"k": "tail", "name": "the serial tail", "files": files, "handed": handed,
           "proc": None, "report": report, "log": log}
    #: nothing else of this run is alive: every shard was waited on
    assert all(r["proc"] is None or r["proc"].poll() is not None for r in rows)
    if args.drop_tail:
        print(f"  !! --drop-tail: the serial tail ({len(files)} files, {handed} tests) "
              "is NOT launched -- FAULT INJECTION, not a receipt")
    elif (refused := wait_for_a_quiet_box("test-shards tail")) is None:
        fh = open(log, "w", encoding="utf-8")
        out["proc"] = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=fh,
                                       stderr=subprocess.STDOUT)
        fh.close()
        procs.append(out["proc"])
        print(f"  serial tail: pid {out['proc'].pid}, {len(files)} files, {handed} tests, "
              f"every shard exited, basetemp {room / 'basetemp'}")
    else:
        print(f"  serial tail REFUSED (exit {refused}): another test run is on the box")
    out["t0"] = time.monotonic()
    out["rc"] = out["proc"].wait() if out["proc"] is not None else None
    out["secs"] = time.monotonic() - out["t0"]
    return out


def main(argv: list[str]) -> int:
    own, pytest_opts = split_argv(argv)
    ap = argparse.ArgumentParser(prog="test-shards", description=__doc__.split("\n")[0])
    ap.add_argument("--shards", type=int, default=None,
                    help="at most this many (default: the memory cap, at most "
                         f"{DEFAULT_SHARDS}); lowered to the memory cap, saying so")
    ap.add_argument("--timings", default=str(DEFAULT_TIMINGS),
                    help="the kept timings file the split balances on ('' for none)")
    ap.add_argument("--write-timings", default="",
                    help="write this run's per-file seconds here (merged over --timings)")
    ap.add_argument("--drop-shard", type=int, default=0, metavar="K",
                    help="FAULT INJECTION: plan shard K and never launch it")
    ap.add_argument("--drop-tail", action="store_true",
                    help="FAULT INJECTION: plan the serial tail and never launch it")
    ap.add_argument("--tail-excluded", action="store_true",
                    help="the serial_tail tests are the CALLER's to run (a clock arm): "
                         "collect and run without them")
    ap.add_argument("--cwd", default=str(REPO_ROOT))
    ap.add_argument("--pytest", default="",
                    help="the pytest command (default: `$UV run pytest`)")
    ap.add_argument("--keep", action="store_true", help="keep the shards' rooms")
    ap.add_argument("paths", nargs="*")
    args = ap.parse_args(own)
    sys.stdout.reconfigure(line_buffering=True)
    if args.shards is not None and args.shards < 1:
        print("test-shards: --shards must be at least 1", file=sys.stderr)
        return 2
    #: THE FIRST LINE: the count, and the memory reading it came from.
    n_shards, line = choose(args.shards)
    print(line)
    refused = wait_for_a_quiet_box()
    if refused is not None:
        return refused
    #: re-read after any wait: the memory the box has NOW is the one that counts
    n_shards, line2 = choose(args.shards)
    if line2 != line:
        print(line2)

    runner = shlex.split(args.pytest) if args.pytest else [_uv(), "run", "pytest"]
    cwd = pathlib.Path(args.cwd)
    timings_path = pathlib.Path(args.timings) if args.timings else None
    top = pathlib.Path(tempfile.mkdtemp(prefix="test-shards-"))
    procs: list[subprocess.Popen] = []

    def _stop(signum, _frame):
        #: our own children, by the PIDs we started -- never a pattern
        for p in procs:
            if p.poll() is None:
                p.terminate()
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    t0 = time.monotonic()
    try:
        # ---- 1. collect once -------------------------------------------------
        base_room = top / "collect"
        base_report = top / "collect.json"
        base_cmd = runner + pytest_opts + ["-p", PLUGIN, "--collect-only",
                                           f"--basetemp={base_room / 'basetemp'}"] + args.paths
        print(f"test-shards: collecting once: {shlex.join(base_cmd)}")
        #: THE ONE COLLECTION IS UNFILTERED unless the caller says the tail is its own
        #: (`--tail-excluded`, a clock arm, whose sweep runs the tail after all arms).
        base_mode = "exclude" if args.tail_excluded else ""
        rc = subprocess.run(base_cmd, cwd=cwd,
                            env=room_env(os.environ, base_room, base_report, base_mode),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        base = _read(base_report)
        if rc.returncode != 0 or base is None:
            print(rc.stdout)
            print(f"test-shards: RED -- the collection did not complete (pytest exit "
                  f"{rc.returncode}, report {'missing' if base is None else 'written'}); "
                  "nothing was run.")
            return 1
        #: AND IT IS CHECKED, not assumed: a collection the tail selector filtered is a
        #: count of the wrong thing, and every sum held to it would read OK.
        if base.get("tail_mode", "") != base_mode:
            print(f"test-shards: RED -- the one collection ran with {TAIL_ENV}="
                  f"{base.get('tail_mode')!r} (this driver set {base_mode!r}); "
                  f"{base.get('tail_deselected', '?')} serial_tail test(s) were filtered "
                  "out of the count, so it would count the wrong thing. Nothing was run.")
            return 3
        if args.tail_excluded and base.get("tail_deselected"):
            print(f"test-shards: {base['tail_deselected']} serial_tail test(s) EXCLUDED "
                  "(--tail-excluded): the caller runs them after this run")
        counts: dict[str, int] = base["collected"]
        want = sum(counts.values())
        #: 776b: the tail's tests are counted in the one collection and handed to
        #: no shard; a file whose every test is in the tail goes to no shard at all.
        tail: dict[str, int] = {f: n for f, n in base.get("tail", {}).items() if n}
        sharded = {f: n - tail.get(f, 0) for f, n in counts.items() if n - tail.get(f, 0)}
        shards = plan(sharded, load_timings(timings_path), n_shards)
        print(f"test-shards: {want} tests in {len(counts)} files, "
              f"{base.get('deselected', 0)} deselected; {len(shards)} shard(s) "
              f"(of {n_shards}), timings {timings_path or 'none'}")
        if tail:
            print(f"test-shards: serial tail: {sum(tail.values())} test(s) in {len(tail)} "
                  "file(s), after every shard exited (marked serial_tail)")

        # ---- 2+3. one process per shard, at once ----------------------------
        rows = []
        for k, files in enumerate(shards, 1):
            room = top / f"shard-{k}"
            report = top / f"shard-{k}.json"
            log = top / f"shard-{k}.log"
            #: each file by its REAL path (the baseline's), never its nodeid name:
            #: a path outside the rootdir does not resolve from the nodeid.
            real = [base.get("paths", {}).get(f, f) for f in files]
            cmd = runner + pytest_opts + ["-p", PLUGIN, f"--basetemp={room / 'basetemp'}"] + real
            env = room_env(os.environ, room, report, "exclude")
            handed = sum(sharded[f] for f in files)
            name = f"shard {k}/{len(shards)}"
            if k == args.drop_shard:
                print(f"  !! --drop-shard {k}: shard {k} ({len(files)} files, {handed} tests) "
                      "is NOT launched -- FAULT INJECTION, not a receipt")
                rows.append({"k": k, "name": name, "files": files, "handed": handed,
                             "proc": None, "report": report, "log": log,
                             "t0": time.monotonic()})
                continue
            fh = open(log, "w", encoding="utf-8")
            proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=fh, stderr=subprocess.STDOUT)
            fh.close()
            procs.append(proc)
            print(f"  {name}: pid {proc.pid}, {len(files)} files, "
                  f"{handed} tests, basetemp {room / 'basetemp'}")
            rows.append({"k": k, "name": name, "files": files, "handed": handed, "proc": proc,
                         "report": report, "log": log, "t0": time.monotonic()})
        for row in rows:
            if row["proc"] is not None:
                row["rc"] = row["proc"].wait()
            else:
                row["rc"] = None
            row["secs"] = time.monotonic() - row["t0"]

        # ---- 4b. the serial tail: every shard has exited, so it runs alone ----
        if tail:
            rows.append(run_tail(args, tail, base, rows, procs, top, runner, pytest_opts, cwd))

        # ---- 4. sum and check ------------------------------------------------
        total: dict[str, int] = {"deselected": int(base.get("deselected", 0))}
        ran = 0
        reds: list[str] = []
        problems: list[str] = []
        durations: dict[str, float] = {}
        for row in rows:
            k = row["name"].split("/")[0]
            log = row["log"]
            text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
            print(f"\n{'-' * 30} {row['name']}: {len(row['files'])} files, "
                  f"{row['handed']} tests, exit {row['rc']}, {row['secs']:.1f} s {'-' * 30}")
            if text:
                sys.stdout.write(text if text.endswith("\n") else text + "\n")
            rep = _read(row["report"])
            if rep is None:
                problems.append(f"{k}: NO REPORT (exit {row['rc']}) -- it ran nothing "
                                f"this driver can count, so its {row['handed']} tests are "
                                "unverified")
                continue
            got = sum(rep["collected"].values())
            ran += got
            mode = "only" if row["k"] == "tail" else "exclude"
            if rep.get("tail_mode", "") != mode:
                problems.append(f"{k}: ran with {TAIL_ENV}={rep.get('tail_mode')!r}, "
                                f"not {mode!r}: its selection is not the one it was handed")
            if got != row["handed"] or set(rep["collected"]) != set(row["files"]):
                problems.append(f"{k}: COUNT MISMATCH -- handed {row['handed']} tests in "
                                f"{len(row['files'])} files, collected {got} in "
                                f"{len(rep['collected'])}")
            for key, n in rep["outcomes"].items():
                total[key] = total.get(key, 0) + n
            for f, s in rep.get("durations", {}).items():
                durations[f] = durations.get(f, 0.0) + s
            anchored = {ln.split(" ", 2)[1] for ln in text.splitlines()
                        if ln.startswith(("FAILED ", "ERROR ")) and " " in ln}
            for kind, ids in (("FAILED", rep["failed"]), ("ERROR", rep["errors"])):
                for nid in ids:
                    reds.append(nid)
                    if nid not in anchored:
                        print(f"{kind} {nid}")
            if row["rc"] not in (0, None) and not rep["failed"] and not rep["errors"]:
                problems.append(f"{k}: pytest exit {row['rc']} with no red test "
                                "(a collection error, an internal error or an interrupt)")
        who = "the shards and the tail" if tail else "the shards"
        if ran != want:
            problems.append(f"COUNT MISMATCH: {who} ran {ran} tests; the one collection "
                            f"has {want}. A truncated run also exits 0.")

        # ---- 5. the verdict --------------------------------------------------
        secs = time.monotonic() - t0
        print("\n" + "=" * 78)
        for row in rows:
            print(f"  {row['name'].split('/')[0]}: exit {row['rc']}, {row['secs']:.1f} s, "
                  f"{row['handed']} tests in {len(row['files'])} files")
        n_sh = sum(1 for r in rows if r["k"] != "tail")
        also = f" and the serial tail ({sum(tail.values())})" if tail else ""
        print(f"  {want} collected, {ran} run over {n_sh} shard(s){also}")
        for p in problems:
            print(f"  {p}")
        for nid in reds:
            print(f"  red: {nid}")
        if args.write_timings:
            merged = load_timings(timings_path)
            merged.update({f: round(s, 3) for f, s in durations.items()})
            out = pathlib.Path(args.write_timings)
            doc = {"files": dict(sorted(merged.items()))}
            #: 776b: the serial tail's own wall seconds, which `tools/arm_watcher.sh`'s
            #: derived ceiling budgets (a tail is time no shard overlaps)
            tail_row = next((r for r in rows if r["k"] == "tail" and r["rc"] == 0), None)
            kept = _serial_tail_s(timings_path)
            if tail_row is not None:
                doc[SERIAL_TAIL_KEY] = round(tail_row["secs"], 1)
            elif kept is not None:
                doc[SERIAL_TAIL_KEY] = kept
            out.write_text(json.dumps(doc, indent=0) + "\n", encoding="utf-8")
            print(f"  timings: {len(durations)} file(s) written to {out}")
        print(_summary(total, secs))
        if problems:
            #: EXIT 3, NOT 1: a shard that crashed, collected short or never ran
            #: is not a test outcome, and a caller that expects some reds (the
            #: clock arms' artefacts) must never read it as one.
            print(f"test-shards: RED -- {len(problems)} problem(s) beside {len(reds)} red "
                  "test(s): the run itself is not whole")
            return 3
        if reds or any(r["rc"] not in (0,) for r in rows):
            print(f"test-shards: RED -- {len(reds)} red test(s), {len(problems)} problem(s)")
            return 1
        print(f"test-shards: OK -- {want} tests, {n_sh} shard(s){also}, every one green "
              "and every one counted")
        return 0
    finally:
        if args.keep:
            print(f"test-shards: rooms kept under {top}")
        else:
            shutil.rmtree(top, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
