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

EXIT: 0 green; 1 red tests and nothing else; 3 the RUN is not whole (a shard
with no report, a count mismatch, a pytest exit with no red test); 2 usage.

`--drop-shard K` is the FAULT INJECTION: shard K is planned and never
launched, so the count check is seen to fail. Never a receipt.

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

TOOLS_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parent
PLUGIN = "pytest_shard"
REPORT_ENV = "PYTEST_SHARD_REPORT"
DEFAULT_TIMINGS = TOOLS_DIR / "test_shard_timings.json"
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


def room_env(base_env: dict, room: pathlib.Path, report: pathlib.Path) -> dict:
    """One shard's environment: its own temp dir and report."""
    env = dict(base_env)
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


def main(argv: list[str]) -> int:
    own, pytest_opts = split_argv(argv)
    ap = argparse.ArgumentParser(prog="test-shards", description=__doc__.split("\n")[0])
    ap.add_argument("--shards", type=int, required=True)
    ap.add_argument("--timings", default=str(DEFAULT_TIMINGS),
                    help="the kept timings file the split balances on ('' for none)")
    ap.add_argument("--write-timings", default="",
                    help="write this run's per-file seconds here (merged over --timings)")
    ap.add_argument("--drop-shard", type=int, default=0, metavar="K",
                    help="FAULT INJECTION: plan shard K and never launch it")
    ap.add_argument("--cwd", default=str(REPO_ROOT))
    ap.add_argument("--pytest", default="",
                    help="the pytest command (default: `$UV run pytest`)")
    ap.add_argument("--keep", action="store_true", help="keep the shards' rooms")
    ap.add_argument("paths", nargs="*")
    args = ap.parse_args(own)
    sys.stdout.reconfigure(line_buffering=True)
    if args.shards < 1:
        print("test-shards: --shards must be at least 1", file=sys.stderr)
        return 2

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
        rc = subprocess.run(base_cmd, cwd=cwd, env=room_env(os.environ, base_room, base_report),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        base = _read(base_report)
        if rc.returncode != 0 or base is None:
            print(rc.stdout)
            print(f"test-shards: RED -- the collection did not complete (pytest exit "
                  f"{rc.returncode}, report {'missing' if base is None else 'written'}); "
                  "nothing was run.")
            return 1
        counts: dict[str, int] = base["collected"]
        want = sum(counts.values())
        shards = plan(counts, load_timings(timings_path), args.shards)
        print(f"test-shards: {want} tests in {len(counts)} files, "
              f"{base.get('deselected', 0)} deselected; {len(shards)} shard(s) "
              f"(asked {args.shards}), timings {timings_path or 'none'}")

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
            env = room_env(os.environ, room, report)
            handed = sum(counts[f] for f in files)
            if k == args.drop_shard:
                print(f"  !! --drop-shard {k}: shard {k} ({len(files)} files, {handed} tests) "
                      "is NOT launched -- FAULT INJECTION, not a receipt")
                rows.append({"k": k, "files": files, "handed": handed, "proc": None,
                             "report": report, "log": log, "t0": time.monotonic()})
                continue
            fh = open(log, "w", encoding="utf-8")
            proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=fh, stderr=subprocess.STDOUT)
            fh.close()
            procs.append(proc)
            print(f"  shard {k}/{len(shards)}: pid {proc.pid}, {len(files)} files, "
                  f"{handed} tests, basetemp {room / 'basetemp'}")
            rows.append({"k": k, "files": files, "handed": handed, "proc": proc,
                         "report": report, "log": log, "t0": time.monotonic()})
        for row in rows:
            if row["proc"] is not None:
                row["rc"] = row["proc"].wait()
            else:
                row["rc"] = None
            row["secs"] = time.monotonic() - row["t0"]

        # ---- 4. sum and check ------------------------------------------------
        total: dict[str, int] = {"deselected": int(base.get("deselected", 0))}
        ran = 0
        reds: list[str] = []
        problems: list[str] = []
        durations: dict[str, float] = {}
        for row in rows:
            k = row["k"]
            log = row["log"]
            text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
            print(f"\n{'-' * 30} shard {k}/{len(rows)}: {len(row['files'])} files, "
                  f"{row['handed']} tests, exit {row['rc']}, {row['secs']:.1f} s {'-' * 30}")
            if text:
                sys.stdout.write(text if text.endswith("\n") else text + "\n")
            rep = _read(row["report"])
            if rep is None:
                problems.append(f"shard {k}: NO REPORT (exit {row['rc']}) -- it ran nothing "
                                f"this driver can count, so its {row['handed']} tests are "
                                "unverified")
                continue
            got = sum(rep["collected"].values())
            ran += got
            if got != row["handed"] or set(rep["collected"]) != set(row["files"]):
                problems.append(f"shard {k}: COUNT MISMATCH -- handed {row['handed']} tests in "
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
                problems.append(f"shard {k}: pytest exit {row['rc']} with no red test "
                                "(a collection error, an internal error or an interrupt)")
        if ran != want:
            problems.append(f"COUNT MISMATCH: the shards ran {ran} tests; the one collection "
                            f"has {want}. A truncated run also exits 0.")

        # ---- 5. the verdict --------------------------------------------------
        secs = time.monotonic() - t0
        print("\n" + "=" * 78)
        for row in rows:
            print(f"  shard {row['k']}: exit {row['rc']}, {row['secs']:.1f} s, "
                  f"{row['handed']} tests in {len(row['files'])} files")
        print(f"  {want} collected, {ran} run over {len(rows)} shard(s)")
        for p in problems:
            print(f"  {p}")
        for nid in reds:
            print(f"  red: {nid}")
        if args.write_timings:
            merged = load_timings(timings_path)
            merged.update({f: round(s, 3) for f, s in durations.items()})
            out = pathlib.Path(args.write_timings)
            out.write_text(json.dumps({"files": dict(sorted(merged.items()))}, indent=0) + "\n",
                           encoding="utf-8")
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
        print(f"test-shards: OK -- {want} tests, {len(rows)} shard(s), every one green "
              "and every one counted")
        return 0
    finally:
        if args.keep:
            print(f"test-shards: rooms kept under {top}")
        else:
            shutil.rmtree(top, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
