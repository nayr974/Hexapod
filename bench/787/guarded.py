"""Run one bench arm (a child command) under tools/benchguard.py.

  python3 -I bench/787/guarded.py LOG -- CMD ...

The start check waits for 10 quiet minutes (benchguard.QUIET_S), retrying every
60 s. PLANNING 2026-12-05: that wait exists only to keep the arm's TIMING
columns clean and is bounded at 30 min; past it the arm runs anyway under the
guard (which still stops it at his onset) and LOG says
`beside_turns: true`, so the results mark its timing "run beside his turns".
At his onset the guard stops and the child is terminated by its own handle
(never by pattern); the exit is nonzero and the arm is rerun (the harness
resumes after its written rows).
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
import benchguard  # noqa: E402

WAIT_BOUND_S = 1800.0
POLL_S = 60.0


def utc() -> str:
    return benchguard.utc(time.time())


def main() -> int:
    log = pathlib.Path(sys.argv[1])
    cmd = sys.argv[sys.argv.index("--") + 1:]
    t0 = time.time()
    beside = False
    while True:
        try:
            g = benchguard.start(quiet_s=0 if beside else benchguard.QUIET_S)
            break
        except benchguard.Stopped:
            raise
        except SystemExit as e:
            if not str(e.code).startswith("REFUSED"):
                raise
            print(f"guarded: {e.code}", flush=True)
            if time.time() - t0 >= WAIT_BOUND_S:
                if "could not be read" in str(e.code):
                    raise
                beside = True
                continue
            time.sleep(POLL_S)
    rec = {"cmd": cmd[-3:], "start": utc(), "last_turn": g.last_turn,
           "age_s": round(g.age_s or 0), "beside_turns": beside}
    child = subprocess.Popen(cmd)
    rc = None
    while rc is None:
        if g.wait_stopped(1.0):
            child.terminate()  # our own child, by its handle
            try:
                child.wait(10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            rec.update({"end": utc(), "stopped": g.stopped, "rc": "stopped"})
            break
        rc = child.poll()
    else:
        pass
    if "end" not in rec:
        rec.update({"end": utc(), "rc": rc, "stopped": None})
    g.close()
    with open(log, "a") as fh:
        fh.write(json.dumps(rec) + "\n")
    print(f"guarded: {json.dumps(rec)}", flush=True)
    return 0 if rec["rc"] == 0 else 3


if __name__ == "__main__":
    sys.exit(main())
