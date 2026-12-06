"""Brief 839: what every 839 script shares. Stdlib only (runs under `python -I`).

- `start_guard(tag)`: `tools/benchguard.start()` with planning's bound. The
  10-quiet-minute wait keeps the TIMING columns clean only; after 30 min of
  refusals the arm runs anyway under the guard (which still stops it at his
  onset) and the record says `beside_turns: true`.
- `note(msg)`: one timestamped line (gx10-2's clock, UTC) to stdout and to
  `bench/839/raw/window.txt`.
- `env_value(name)`: ONE name read from speech-box.env by a non-executing
  parse, never printed.
- Paths: RAW (`bench/839/raw`, ids and text only), SCR (the mode-700 scratch
  for frames and the store dump, never in git).
"""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import time

D = pathlib.Path(__file__).resolve().parent
REPO = D.parent.parent
RAW = D / "raw"
sys.path.insert(0, str(REPO / "tools"))
import benchguard  # noqa: E402

SCR = pathlib.Path(os.environ.get(
    "BENCH839_SCRATCH",
    "/tmp/claude-1000/-home-ryan/e4d14523-303e-4486-b396-5ac43f029c2b/scratchpad/839/work"))
ENV = pathlib.Path("/home/ryan/.config/hexapod/speech-box.env")
WAIT_BOUND_S = 1800.0
POLL_S = 60.0
BENCH_PORT = 18404
BENCH_BASE = f"http://127.0.0.1:{BENCH_PORT}"
LIVE_BASE = "http://192.168.88.3:8004"
SEED = 839


def utc() -> str:
    return benchguard.utc(time.time())


def note(msg: str, log: str = "window.txt") -> None:
    RAW.mkdir(exist_ok=True)
    line = f"{utc()} {msg}"
    print(line, flush=True)
    with open(RAW / log, "a") as fh:
        fh.write(line + "\n")


def env_value(name: str) -> str:
    for line in ENV.read_text().splitlines():
        s = line.strip()
        if s.startswith("export "):
            s = s[7:]
        if s.startswith(name + "="):
            return s.split("=", 1)[1].strip().strip("'\"")
    return ""


def mem_avail_kib() -> int:
    for line in open("/proc/meminfo"):
        if line.startswith("MemAvailable"):
            return int(line.split()[1])
    return 0


def start_guard(tag: str):
    """benchguard.start, retried every 60 s; past 30 min it runs beside his turns."""
    t0, beside = time.time(), False
    while True:
        try:
            g = benchguard.start(quiet_s=0 if beside else benchguard.QUIET_S)
        except benchguard.Stopped:
            raise
        except SystemExit as e:
            if not str(e.code).startswith("REFUSED") or "could not be read" in str(e.code):
                raise
            print(f"{tag}: {e.code}", flush=True)
            if time.time() - t0 >= WAIT_BOUND_S:
                beside = True
                continue
            time.sleep(POLL_S)
            continue
        rec = {"tag": tag, "at": utc(), "last_turn": g.last_turn,
               "age_s": round(g.age_s or 0), "beside_turns": beside}
        RAW.mkdir(exist_ok=True)
        with open(RAW / "guards.jsonl", "a") as fh:
            fh.write(json.dumps(rec) + "\n")
        return g, beside


def sh(*argv: str, check: bool = True) -> str:
    r = subprocess.run(list(argv), capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(f"{argv[:4]} -> {r.returncode}: {r.stderr[-300:]}")
    return (r.stdout or "").strip()
