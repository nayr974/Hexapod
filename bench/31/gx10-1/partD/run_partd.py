#!/usr/bin/env python3
"""Part D's cell, and its A/B control. Task 31, gx10-1, 2026-09-12.

TWO CELLS, BACK TO BACK, SAME ROOM, SAME MINUTE. C.1's table was taken at
03:19Z against a room that changed under it, and its own section says so ("These
two cells are NOT a decoder comparison ... They did not see the same room"). So
Part D does not difference itself against C.1: it takes its own control.

    cell 1   PERCEPTION_OBJECTS=0 PERCEPTION_GIST=0   the six Part B stages
    cell 2   both on                                  eight stages

EVERYTHING ELSE IS IDENTICAL AND IS NOT RE-DECIDED HERE:

* **The deployed entry point**, the ExecStart of `deploy/perception.service:187`
  verbatim, never a bench assembly -- Part E's third gate, which exists because
  a hand-assembled pipeline hid a no-stage tick for five parts. The launch line
  is `LAUNCH` below and it is the long one: the short one in results 31 line 348
  silently drops to the CPU execution provider.
* **The store sink is OFF** (`PERCEPTION_STORE_SOCKET=`), as Part C's own
  section requires of every cell and for its reason: a tick writing into the
  live brain while somebody is in frame re-creates the 02:38Z question loop.
* **The faces feed goes to a scratch path**, not `$XDG_RUNTIME_DIR/faces.json`:
  a bench run must not hand the robot a ROI hint.
* **8 Hz**, the deployed pull rate and `MAX_PULL_HZ`.
* The GPU sampler is `bench/05/gpu_sample.sh` at 1 Hz, the one C.2 used, and
  **power is computed over the cell's own window and over nothing else**. C.2's
  corrected subsection is why that sentence is in this file: its first power
  table was over a 7.7-minute sampler window beside a 62 s speech number.

Run:
    uv run python bench/31/gx10-1/partD/run_partd.py --seconds 120
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import signal
import statistics
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[3]
GPU_SAMPLE = REPO / "bench" / "05" / "gpu_sample.sh"

#: `deploy/perception.service:187`, VERBATIM. Not the short line.
LAUNCH = [
    "/home/ryan/.local/bin/uv", "run",
    "--with", "nvidia-nvimgcodec-cu13==0.9.0.20",
    "--with", "opencv-python-headless==5.0.0.93",
    "--with", "tensorrt==11.3.0.99",
    "--with", "cuda-python==13.4.1",
    "perception-tick",
]


def utcnow() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def say(msg: str) -> None:
    print(f"[{utcnow()}] {msg}", flush=True)


def pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    if len(s) == 1:
        return round(s[0], 3)
    i = (len(s) - 1) * q
    lo = int(i)
    hi = min(lo + 1, len(s) - 1)
    return round(s[lo] + (s[hi] - s[lo]) * (i - lo), 3)


def tier_b_key() -> str:
    """Read BRAIN_TIER_B_KEY out of the brain's env file. NEVER printed."""
    path = pathlib.Path.home() / ".config" / "hexapod" / "brain.env"
    for line in path.read_text().splitlines():
        line = line.strip()
        if line.startswith("BRAIN_TIER_B_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def tier_b_url() -> str:
    path = pathlib.Path.home() / ".config" / "hexapod" / "brain.env"
    for line in path.read_text().splitlines():
        line = line.strip()
        if line.startswith("BRAIN_TIER_B_URL="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def cell_env(*, part_d: bool, faces_path: pathlib.Path) -> dict[str, str]:
    env = dict(os.environ)
    env.update({
        # THE STORE SINK IS OFF. `tick.open_ledger`: an empty value is the
        # explicit "log (socket disabled)", not a missing-socket accident.
        "PERCEPTION_STORE_SOCKET": "",
        "PERCEPTION_FACES_PATH": str(faces_path),
        "PERCEPTION_PULL_HZ": "8.0",
        "PERCEPTION_STAGES": "full",
        "PERCEPTION_OBJECTS": "1" if part_d else "0",
        "PERCEPTION_GIST": "1" if part_d else "0",
        "PERCEPTION_LOG_LEVEL": "INFO",
        "PERCEPTION_GIST_URL": tier_b_url(),
        "PERCEPTION_GIST_KEY": tier_b_key(),
        "PERCEPTION_GIST_MODEL": "tier-b",
    })
    return env


def parse_log(path: pathlib.Path) -> dict:
    """`tick_started` and every `tick_summary`, out of the tick's own rows."""
    started, summaries, gists, objects, entities = None, [], [], [], []
    for line in path.read_text(errors="replace").splitlines():
        marker = "ledger[perception] writer="
        if marker in line:
            blob = line[line.index("{", line.index(marker)):]
            try:
                row = json.loads(blob)
            except json.JSONDecodeError:
                continue
            if row.get("event") == "tick_started":
                started = row
            elif row.get("event") == "tick_summary":
                summaries.append(row)
            elif row.get("event") in ("object.enter", "object.leave"):
                objects.append(row)
        elif "state[entities/" in line:
            entities.append(line.split("state[", 1)[1])
        elif "perception.gist: {" in line:
            # `raw_decode`, not `loads`: the row is one JSON object followed by
            # nothing, and a description that carries a newline would make
            # `loads` of the rest of the LINE fail silently. It did, on the
            # first run of this cell.
            blob = line[line.index("{", line.index("perception.gist:")):]
            try:
                gists.append(json.JSONDecoder().raw_decode(blob)[0])
            except json.JSONDecodeError as exc:
                gists.append({"parse_error": str(exc), "raw": blob[:200]})
    return {"tick_started": started, "summaries": summaries, "gists": gists,
            "object_events": objects, "entity_writes": entities}


def gpu_window(csv: pathlib.Path, start: float, end: float) -> dict:
    """C.2's own function, and C.2's own rule: THIS window and no other."""
    if not csv.exists():
        return {"rows": 0, "note": "no gpu.csv"}
    watts, utils = [], []
    for line in csv.read_text(errors="replace").splitlines()[1:]:
        parts = line.split(",")
        if len(parts) < 6:
            continue
        try:
            stamp = dt.datetime.fromisoformat(parts[0]).timestamp()
        except ValueError:
            continue
        if not (start <= stamp <= end):
            continue
        try:
            watts.append(float(parts[1]))
        except ValueError:
            pass
        try:
            utils.append(float(parts[5]))
        except ValueError:
            pass
    return {
        "rows": len(watts),
        "window": {"since": dt.datetime.fromtimestamp(start, dt.UTC).isoformat(),
                   "until": dt.datetime.fromtimestamp(end, dt.UTC).isoformat()},
        "power_w_p50": pct(watts, 0.5), "power_w_p95": pct(watts, 0.95),
        "power_w_max": round(max(watts), 3) if watts else None,
        "power_w_mean": round(statistics.fmean(watts), 3) if watts else None,
        "util_pct_p50": pct(utils, 0.5), "util_pct_p95": pct(utils, 0.95),
    }


def run_cell(name: str, *, part_d: bool, seconds: int, out_dir: pathlib.Path) -> dict:
    cell_dir = out_dir / name
    cell_dir.mkdir(parents=True, exist_ok=True)
    log_path = cell_dir / "tick.log"
    gpu_csv = cell_dir / "gpu.csv"
    faces_path = cell_dir / "faces.json"

    gpu_out = (cell_dir / "gpu_sample.stdout.txt").open("w", encoding="utf-8")
    gpu = subprocess.Popen(["bash", str(GPU_SAMPLE), str(seconds + 30), str(gpu_csv)],
                           stdout=gpu_out, stderr=subprocess.STDOUT)
    say(f"{name}: gpu sampler pid {gpu.pid} -> {gpu_csv}")
    time.sleep(2.0)

    handle = log_path.open("w", encoding="utf-8")
    cmd = [*LAUNCH, "--seconds", str(seconds)]
    say(f"{name}: {' '.join(cmd)}")
    started_wall = time.time()
    started_iso = utcnow()
    proc = subprocess.Popen(cmd, cwd=str(REPO), env=cell_env(part_d=part_d,
                                                             faces_path=faces_path),
                            stdout=handle, stderr=subprocess.STDOUT)
    (cell_dir / "launcher.pid.txt").write_text(f"{proc.pid}\n")
    say(f"{name}: launcher pid {proc.pid} (uv wrapper; the tick stops itself "
        f"after --seconds {seconds})")
    rc = proc.wait()
    ended_wall = time.time()
    ended_iso = utcnow()
    handle.close()
    say(f"{name}: exit {rc} after {ended_wall - started_wall:.1f} s")

    if gpu.poll() is None:
        os.kill(gpu.pid, signal.SIGTERM)
        try:
            gpu.wait(timeout=15)
        except subprocess.TimeoutExpired:
            gpu.kill()
    gpu_out.close()

    parsed = parse_log(log_path)
    return {
        "cell": name,
        "part_d": part_d,
        "launch": cmd,
        "returncode": rc,
        "window": {"since": started_iso, "until": ended_iso,
                   "seconds": round(ended_wall - started_wall, 3)},
        "store_sink": "OFF (PERCEPTION_STORE_SOCKET empty -> log)",
        "log": str(log_path),
        "gpu": gpu_window(gpu_csv, started_wall, ended_wall),
        **parsed,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=int, default=120)
    ap.add_argument("--out", default=str(HERE))
    ap.add_argument("--only", choices=["cell1", "cell2"], default=None)
    args = ap.parse_args()

    out_dir = pathlib.Path(args.out)
    record = {"at": utcnow(), "box": "gx10-1", "seconds_per_cell": args.seconds,
              "cells": []}
    plan = [("cell1-part-d-off", False), ("cell2-part-d-on", True)]
    if args.only == "cell1":
        plan = plan[:1]
    elif args.only == "cell2":
        plan = plan[1:]
    for name, part_d in plan:
        record["cells"].append(run_cell(name, part_d=part_d, seconds=args.seconds,
                                        out_dir=out_dir))
        time.sleep(3.0)

    path = out_dir / "partd-cells.json"
    with path.open("w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=2, default=str)
        fh.write("\n")
    say(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
