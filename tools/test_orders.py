#!/usr/bin/env python3
"""Task 97 D.2: run the tests several times in different orders, and prove
every order collected the same tests.

`make test-orders` is the front door; this is what it calls. Read the
Makefile's comment for why the target exists and
`tools/pytest_order_shuffle.py` for why the shuffle is at module granularity.

WHAT IT DOES, in order:

  0. THE FIXED-ORDER CASES (brief 838), from `tools/test_order_cases.txt`:
     each one pytest over its files in the order written, the shuffler off.
     A shuffle of items after one whole-tree collection cannot reproduce a
     fault in the order pytest is HANDED its paths; a case can. A red case
     makes the run red, after every random order has still run.
     `--cases-only` runs them alone.

  1. A BASELINE COLLECTION. `pytest --collect-only` with the shuffler loaded
     and its seed OFF, so the baseline goes through the same code path as the
     orders and differs from them only in the reordering. It costs about a
     second and produces the two numbers every order is then measured against:
     the number of tests and the number of files.

  2. ONE RUN PER ORDER, each with its own seed, each seed printed before its
     run starts and again in the summary.

  3. THE COLLECTION-COUNT CHECK, per order, and this is the part that makes
     the receipt honest: A TRUNCATED COLLECTION ALSO EXITS 0. If a reordering
     ever dropped items, three green runs would say nothing at all. The check
     is in two places on purpose. The plugin is told the baseline's numbers
     and refuses the run at collection time, so a mismatched order costs two
     seconds rather than six and a half minutes; and each run also writes its
     post-reorder count to a file (from `len(items)`, not scraped out of
     pytest's output, which `-q` wraps), which this driver compares -- so an
     order that wrote NO count at all is a failure too, and cannot pass by
     saying nothing.

  4. A SUMMARY. Every order's seed, exit code, collected count and wall time,
     plus the one-line command that replays any failing order on its own.

WHY IT IS PYTHON AND NOT A SHELL LOOP IN THE RECIPE. It reads JSON, compares
numbers and decides an exit code, and CLAUDE.md carries four separate shell
faults found in this repo by reading (`cmd | grep -q` returning 141 under
`pipefail` on a SUCCESSFUL match; backticks inside a double-quoted argument;
comment text executing inside an inline substitution; `bash -n` passing argv
that docker then rejects). None of those failure modes exist here. It is
stdlib-only and runs on the box's python3.

THE BOX IS NAMED WITH THE TIMINGS. A whole-tree run is ~6.5 minutes on gx10-1
and the crop-budget test's margin depends on what the GPU is doing (task 97
Part C), so each order prints `nvidia-smi utilization.gpu,power.draw` before
and after itself. A timing reported from this target carries those readings.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import secrets
import shutil
import subprocess
import sys
import tempfile
import time

TOOLS_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parent
PLUGIN = "pytest_order_shuffle"
SEED_ENV = "PYTEST_ORDER_SEED"
COUNT_ENV = "PYTEST_ORDER_COUNT_FILE"
DROP_ENV = "PYTEST_ORDER_DROP"
EXPECT_ENV = "PYTEST_ORDER_EXPECT"
#: Brief 838: the fixed-order cases, each one pytest over its files in the
#: order written. Read the file's own header for why a seed cannot stand in.
CASES_FILE = TOOLS_DIR / "test_order_cases.txt"
#: A case names its files, so the caller's paths (`ARGS`) never reach it; the
#: marker filter is the Makefile's own, stated here once for the cases.
CASE_MARKS = ["-m", "not replay and not live"]


class CaseFileError(Exception):
    """A case list this driver refuses to run, whole."""


def load_cases(path: pathlib.Path = CASES_FILE,
               root: pathlib.Path = REPO_ROOT) -> list[tuple[str, list[str]]]:
    """Parse the case list: `[name]` opens a case, each later line is a path.

    Refused WHOLE, never partly run: a typo'd path that quietly dropped out
    of a case would make it a different order, and green for nothing.
    """
    cases: list[tuple[str, list[str]]] = []
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            name = line[1:-1].strip()
            if not name or any(c == name for c, _ in cases):
                raise CaseFileError(f"{path.name}:{n}: case name {name!r} is empty or repeats")
            cases.append((name, []))
            continue
        if not cases:
            raise CaseFileError(f"{path.name}:{n}: path {line!r} before any [case]")
        if not line.startswith("tests/") or not (root / line).is_file():
            raise CaseFileError(f"{path.name}:{n}: {line!r} is not a file under tests/")
        cases[-1][1].append(line)
    for name, paths in cases:
        if not paths:
            raise CaseFileError(f"{path.name}: case [{name}] names no file")
    return cases


def run_case(name: str, paths: list[str], base_cmd: list[str], collect_only: bool,
             count_path: pathlib.Path) -> tuple[int, str, bool]:
    """One case: pytest over `paths` in the order written, the shuffler OFF.

    Green is pytest exit 0 AND a count file naming exactly the case's files
    with at least one test: a run that collected less is not that order.
    """
    cmd = base_cmd + (["--collect-only"] if collect_only else []) + CASE_MARKS + paths
    rc = _run(cmd, _env_for(None, count_path, 0))
    got = _read_count(count_path)
    if got is None:
        return rc, "NO COUNT FILE", False
    counted = f"{got['tests']} in {got['files']}"
    if got["files"] != len(paths) or got["tests"] < 1:
        return rc, f"COUNT MISMATCH ({counted}, case names {len(paths)} files)", False
    if rc != 0:
        return rc, f"tests failed ({counted})", False
    return rc, f"green ({counted})", True


def _uv() -> str:
    from_env = os.environ.get("UV")
    if from_env:
        return from_env
    found = shutil.which("uv")
    if found:
        return found
    # gx10-1 keeps uv in ~/.local/bin, which a non-login PATH does not carry.
    return str(pathlib.Path.home() / ".local" / "bin" / "uv")


def _gpu() -> str:
    exe = shutil.which("nvidia-smi")
    if exe is None:
        return "nvidia-smi absent"
    try:
        out = subprocess.run(
            [exe, "--query-gpu=utilization.gpu,power.draw", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"nvidia-smi failed: {exc}"
    return out.stdout.strip().replace("\n", " | ") or out.stderr.strip()


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _run(cmd: list[str], env: dict) -> int:
    """Run pytest with its output going straight to this terminal.

    Nothing is parsed out of it; the count file is the instrument.
    """
    return subprocess.run(cmd, cwd=REPO_ROOT, env=env).returncode


def _env_for(seed, count_path: pathlib.Path, drop: int, expect: str = "") -> dict:
    env = dict(os.environ)
    # The plugin is loaded with `-p`, which imports by module name before any
    # conftest has run, so tools/ has to be on PYTHONPATH -- not the repo root,
    # and no conftest.py is touched.
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = f"{TOOLS_DIR}:{existing}" if existing else str(TOOLS_DIR)
    env[SEED_ENV] = "off" if seed is None else str(seed)
    env[COUNT_ENV] = str(count_path)
    env[DROP_ENV] = str(drop)
    # The plugin enforces the count itself, so a mismatched order stops at
    # collection (~2 s) instead of running for six and a half minutes to
    # produce a green that proves nothing. The driver checks it again below
    # from the count file, which also catches a run that wrote none.
    env[EXPECT_ENV] = expect
    return env


def _read_count(path: pathlib.Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(
        prog="test-orders",
        description="run the test tree in several module orders and check that "
                    "each one collected the same tests",
    )
    ap.add_argument("--orders", type=int, default=3,
                    help="how many orders to run (default 3, matching task 97 B.2's receipt)")
    ap.add_argument("--seeds", default="",
                    help="comma- or space-separated seeds to use instead of fresh random ones; "
                         "this is how a failing order is replayed")
    ap.add_argument("--collect-only", action="store_true",
                    help="collect each order instead of running it (~1 s an order): proves the "
                         "machinery and the count check without a 20-minute run")
    ap.add_argument("--drop", type=int, default=0, metavar="N",
                    help="FAULT INJECTION: make the shuffler discard N items in every order, so "
                         "the collection-count check is seen to fail. Never a receipt.")
    ap.add_argument("--cases-only", action="store_true",
                    help="run the fixed-order cases (tools/test_order_cases.txt) and nothing "
                         "else: no baseline, no random order")
    ap.add_argument("--cases-file", default=str(CASES_FILE), help=argparse.SUPPRESS)
    ap.add_argument("pytest_args", nargs="*",
                    help="passed through to pytest (a path narrows the run to a subset)")
    args = ap.parse_args(argv)

    # This target's own lines have to interleave correctly with the pytest
    # child's, which writes to the same fd unbuffered; without this, a
    # twenty-minute run shows its progress in the wrong order at the end.
    sys.stdout.reconfigure(line_buffering=True)

    if args.orders < 1:
        print("test-orders: --orders must be at least 1", file=sys.stderr)
        return 2

    if args.seeds.strip():
        try:
            seeds = [int(s) for s in args.seeds.replace(",", " ").split()]
        except ValueError:
            print(f"test-orders: --seeds {args.seeds!r} is not a list of integers", file=sys.stderr)
            return 2
    else:
        seeds = [secrets.randbelow(2**31) for _ in range(args.orders)]

    try:
        cases = load_cases(pathlib.Path(args.cases_file))
    except (OSError, CaseFileError) as exc:
        print(f"test-orders: the case list is refused: {exc}", file=sys.stderr)
        return 2

    uv = _uv()
    #: TASK 207: `-q` EXPLICITLY. It used to arrive from `pyproject.toml`'s
    #: `addopts`, which 207 emptied of it -- so a caller that wanted quiet got
    #: it by accident and a caller that added its own silently got `-qq` and
    #: lost the summary count line. This command is built here, so its
    #: verbosity is stated here.
    base_cmd = [uv, "run", "pytest", "-q", "-p", PLUGIN]
    extra = list(args.pytest_args)
    run_cmd = base_cmd + (["--collect-only"] if args.collect_only else []) + extra

    # Tiny JSON receipts. /dev/shm when it exists: the scratchpad and /tmp on
    # gx10-1 sit on the engine's NVMe (CLAUDE.md), and tmpfs gives its pages
    # straight back.
    shm = pathlib.Path("/dev/shm")
    tmpdir = pathlib.Path(tempfile.mkdtemp(prefix="test-orders-",
                                           dir=str(shm) if shm.is_dir() else None))

    print("=" * 78)
    print(f"make test-orders -- {len(seeds)} order(s), started {_now()}")
    print(f"  repo      {REPO_ROOT}")
    print(f"  command   {' '.join(run_cmd)}")
    print(f"  seeds     {'(cases only)' if args.cases_only else ' '.join(str(s) for s in seeds)}")
    print(f"  cases     {len(cases)} fixed order(s) from {pathlib.Path(args.cases_file).name}")
    print(f"  gpu       {_gpu()}")
    if args.drop:
        print(f"  !! --drop {args.drop}: FAULT INJECTION RUN, not a receipt")
    print("=" * 78)

    try:
        # ---- 0. the fixed-order cases (838) --------------------------------
        case_rows = []
        for i, (name, paths) in enumerate(cases, 1):
            print(f"\n{'-' * 78}\n[case {name}] {len(paths)} file(s) in the order written, "
                  f"start {_now()}\n{'-' * 78}")
            rc, verdict, passed = run_case(name, paths, base_cmd, args.collect_only,
                                           tmpdir / f"case{i}.json")
            case_rows.append((name, rc, verdict, passed, paths))
            print(f"\n[case {name}] pytest exit {rc}: {verdict}")
        bad_cases = [r for r in case_rows if not r[3]]
        if args.cases_only:
            return _case_summary(case_rows, bad_cases, uv)

        # ---- 1. the baseline collection -----------------------------------
        base_path = tmpdir / "baseline.json"
        print(f"\n[baseline] unshuffled collection ({_now()})")
        rc = _run(base_cmd + ["--collect-only"] + extra, _env_for(None, base_path, 0))
        baseline = _read_count(base_path)
        if rc != 0 or baseline is None:
            print("\nFAILED: the unshuffled baseline collection did not complete "
                  f"(pytest exit {rc}, count file {'missing' if baseline is None else 'ok'}).")
            print("Nothing is comparable without it, so no order was run.")
            return 1
        want_tests, want_files = baseline["tests"], baseline["files"]
        print(f"[baseline] {want_tests} tests in {want_files} files -- "
              "every order below must match this exactly")

        # ---- 2. the orders -------------------------------------------------
        rows = []
        for n, seed in enumerate(seeds, 1):
            path = tmpdir / f"order{n}.json"
            gpu_before = _gpu()
            print(f"\n{'-' * 78}\n[order {n}/{len(seeds)}] seed={seed} start {_now()} "
                  f"gpu {gpu_before}\n{'-' * 78}")
            t0 = time.monotonic()
            rc = _run(run_cmd, _env_for(seed, path, args.drop,
                                        expect=f"{want_tests}:{want_files}"))
            secs = time.monotonic() - t0
            gpu_after = _gpu()
            got = _read_count(path)

            # ---- 3. the collection-count check ----------------------------
            if got is None:
                verdict = "NO COUNT FILE"
                ok = False
                counted = "?"
            else:
                counted = f"{got['tests']} in {got['files']}"
                ok = got["tests"] == want_tests and got["files"] == want_files
                verdict = "count ok" if ok else "COUNT MISMATCH"
            if ok and rc != 0:
                verdict = "tests failed"
            passed = ok and rc == 0
            rows.append((n, seed, rc, counted, secs, verdict, passed))

            print(f"\n[order {n}] seed={seed} pytest exit {rc}, collected {counted}, "
                  f"{secs:.1f} s, gpu before {gpu_before} / after {gpu_after}")
            if got is None:
                print(f"[order {n}] FAILED: the run wrote no collection count. The order was "
                      "never verified, so this order is not a receipt whatever pytest said.")
            elif not ok:
                print(f"[order {n}] FAILED THE COLLECTION-COUNT CHECK: this order collected "
                      f"{got['tests']} tests in {got['files']} files; the unshuffled baseline "
                      f"has {want_tests} in {want_files}.")
                print(f"[order {n}] A truncated collection also exits 0, which is why this check "
                      "exists. This run proves nothing about the tests it did not collect.")
                print(f"[order {n}] Two causes, and they are told apart by `git status`: the "
                      "shuffler dropped items, or A TEST FILE WAS ADDED OR REMOVED UNDER THE RUN "
                      "(an agent still editing the tree). Take the receipt on a tree nobody is "
                      "writing to.")
                if got.get("dropped"):
                    print(f"[order {n}] ({DROP_ENV}={got['dropped']} was set: this is the "
                          "fault injection, and the check caught it.)")

        # ---- 4. the summary ------------------------------------------------
        print("\n" + "=" * 78)
        print(f"make test-orders summary -- finished {_now()}")
        print(f"  baseline: {want_tests} tests in {want_files} files")
        print(f"  {'#':<3}{'seed':<12}{'exit':<6}{'collected':<18}{'secs':<9}verdict")
        # shadow-lint: ignore -- four of these reuse the run loop's own working
        # names on purpose, so the summary line reads like the run it summarises.
        # Every one of those loops has ended and nothing below reads them.
        for n, seed, rc, counted, secs, verdict, _p in rows:
            print(f"  {n:<3}{seed:<12}{rc:<6}{counted:<18}{secs:<9.1f}{verdict}")
        _case_summary(case_rows, bad_cases, uv, closing=False)
        bad = [r for r in rows if not r[6]]
        if bad_cases and not bad:
            print("\n  FAILED: a fixed-order case is red (above); every random order was green.")
            print("=" * 78)
            return 1
        if bad:
            print("\n  FAILED. Replay a failing order on its own with:")
            for _n, seed, *_ in bad:
                print(f"    make test-orders ORDERS=1 SEEDS={seed}")
            print("  or, to run one test file in that order:")
            print(f"    {SEED_ENV}={bad[0][1]} PYTHONPATH=tools \\")
            print(f"        {uv} run pytest -p {PLUGIN} tests/<the file>.py")
            print("=" * 78)
            return 1
        print(f"\n  OK: {len(case_rows)} fixed-order case(s) and {len(rows)} order(s), each "
              f"green; every order collected the same {want_tests} tests in {want_files} files.")
        print("=" * 78)
        return 0
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _case_summary(case_rows, bad_cases, uv, closing: bool = True) -> int:
    """The cases' lines; with `closing`, the whole summary of a cases-only run."""
    if closing:
        print("\n" + "=" * 78)
        print(f"make test-orders summary (cases only) -- finished {_now()}")
    for name, rc, verdict, _p, _paths in case_rows:
        print(f"  case {name}: exit {rc}, {verdict}")
    for name, _rc, _v, _p, paths in bad_cases:
        print(f"  FAILED case {name}. Replay it alone with `python3 tools/test_orders.py "
              "--cases-only`, or by hand:")
        print(f"    {uv} run pytest -q {' '.join(CASE_MARKS[:1])} \"{CASE_MARKS[1]}\" "
              f"{' '.join(paths)}")
    if not closing:
        return 1 if bad_cases else 0
    print(f"\n  {'FAILED' if bad_cases else 'OK'}: {len(case_rows) - len(bad_cases)} of "
          f"{len(case_rows)} fixed-order case(s) green.")
    print("=" * 78)
    return 1 if bad_cases else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
