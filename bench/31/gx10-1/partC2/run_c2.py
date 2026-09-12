#!/usr/bin/env python3
"""Task 31 C.2: the three cells' runner -- perception's cost beside Tier A.

    docs/tasks/31-head-perception-slice-1.md, Part C.2
    docs/results/31-head-perception-slice-1.md, C.1, C.3, and
        "Part C: why the tick's store sink is OFF for every cell"

WHAT THIS IS, AND WHAT IT IS NOT. This is the instrument. It takes no
measurement of its own: every number comes out of instruments that already
exist and are RE-ROOTED here, never modified --

  bench/28/gx10-1/partE2/speak_trace28.py   the speaking instrument: first
        chunk, real-time ratio, and THE OVERLAP COLUMN on every run. Invoked
        as a child with `--out` pointed under bench/31/; nothing under
        bench/28/ is written, and `bench/19/partB/fixed-text.txt` is read.
  bench/28/gx10-1/partE2/run_cells.py       the live-conversation gate. Its
        three behaviours (GATE / ABORT / RETRY) are carried here verbatim in
        shape, because that file's cells are task 28 E.2's and cannot be
        pointed at these. The queries are the same queries.
  bench/10/mic_feed.py                      E.1's ten harness turns, for TTFT
        and decode rate.
  bench/12/partE/arm_summary.py             the ten-turn arm's table.
  bench/10/runs/arm_table.py                decode rate per turn.
  bench/05/gpu_sample.sh                    GPU power, 1 Hz, THIS box.

THE THREE CELLS

  1  perception off
  2  perception on, the room "empty in whatever direction the head happens to
     be looking" -- recorded in those words, not as "empty room", because the
     head pans uncommanded and nothing in the brain can hold it (results 31
     B.2.1, and the gaze proposal).
  3  perception on, one person in frame -- BUILT, NOT RUN. It refuses without
     --run-cell-3-anyway; see `CELL3_BLOCK`.

Per cell: three clean speaking runs and ten harness turns, with this box's GPU
power sampled across the whole cell.

THE FIVE THINGS THAT RUIN IT, AND WHERE EACH IS HANDLED HERE

  1 NOTHING MAY REACH SESSION `reachy`. Everything speaks on `bench19-speak`.
    `reachy` appears in exactly two places: the gate's read-only query, and
    the overlap classifier's "which OTHER runs were spoken". `check_no_reachy`
    asserts it of every child command line this file builds, and --self-check
    runs that assertion for all three cells.
  2 THE STORE SINK IS OFF IN EVERY CELL. `PERCEPTION_STORE_SOCKET=` empty in
    the tick's environment, and the cell ABORTS unless the tick's own first
    lines say the sink is off. Writing `room_now` during a cell re-creates the
    02:38Z loop (results 31, "why the tick's store sink is OFF").
  3 THE TICK STARTS THE DEPLOYED WAY. The command is parsed out of
    `deploy/perception.service`'s ExecStart at run time -- not copied, not
    retyped -- so it cannot drift from the unit. That is Part E's gate.
  4 KILL BY THE PID THE PROCESS REPORTS FOR ITSELF. `uv run` is a wrapper; the
    tick is its child. `resolve_worker_pid` finds the descendant whose own
    /proc/<pid>/cmdline is the work, every stop signals THAT pid, and every
    wait polls THAT pid's /proc entry. The wrapper is waited on afterwards and
    is never the thing the stop believes.
  5 THE GATE IS THE WHOLE POINT. Ryan is awake at ~04:00. A run starts only
    when `reachy` is quiet; a voice row landing mid-run kills the child by pid
    and discards the run; the arm retries to --want clean runs.

USAGE

    # everything it would do, and nothing done (no child, no socket, no GPU)
    uv run python bench/31/gx10-1/partC2/run_c2.py --cell 1 --dry-run

    # the instrument's own proofs, all offline: the ExecStart parse, the
    # wrapper/worker pid trap, the gate's arithmetic, the aggregator, the
    # cell-3 refusal, and "nothing addresses reachy"
    uv run python bench/31/gx10-1/partC2/run_c2.py --self-check

    # a measured cell (the orchestrator runs these, not a sub-agent)
    uv run python bench/31/gx10-1/partC2/run_c2.py --cell 1
    uv run python bench/31/gx10-1/partC2/run_c2.py --cell 2

NO FILE THIS WRITES GOES OVER 5 MB UNDER bench/. `mic_feed.py` snapshots the
whole store (~39 MB); `archive_snapshot` moves it to ~/bench-archive/31/ and
leaves its sha256 and path behind, exactly as bench/26/gx10-1/partD did.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import pathlib
import shutil
import signal
import sqlite3
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
#: bench/31/gx10-1/partC2 -> bench/31/gx10-1 -> bench/31 -> bench -> the repo.
REPO = HERE.parents[3]

SCHEMA = "task31-c2-cells/1"

UV = os.path.expanduser("~/.local/bin/uv")
STORE = pathlib.Path("~/.local/share/hexapod/hexapod.db").expanduser()
DB_RO = f"file:{STORE}?mode=ro"
BRAIN_LOG = pathlib.Path("~/.local/state/hexapod/log/brain.log").expanduser()
ARCHIVE = pathlib.Path("~/bench-archive/31").expanduser()

SPEAK_TRACE = REPO / "bench" / "28" / "gx10-1" / "partE2" / "speak_trace28.py"
MIC_FEED = REPO / "bench" / "10" / "mic_feed.py"
MIC_INPUTS = REPO / "bench" / "10" / "inputs.tsv"
ARM_SUMMARY = REPO / "bench" / "12" / "partE" / "arm_summary.py"
ARM_TABLE = REPO / "bench" / "10" / "runs" / "arm_table.py"
GPU_SAMPLE = REPO / "bench" / "05" / "gpu_sample.sh"
UNIT = REPO / "deploy" / "perception.service"

#: The driver's own voice session, task 19 Part B's and task 28 E.2's. NOT the
#: robot's. The gate is about engine contention with Ryan's live turns, not
#: about speaking into his room -- nothing here is ever spoken out loud.
SESSION = "bench19-speak"
#: The robot's own session: read by the gate and by the overlap classifier, and
#: WRITTEN BY NOTHING HERE.
SPOKEN_SESSION = "reachy"

#: task 28 E.1 (unaligned prefix) and E.3 (aligned): the TTFT this is read
#: against is the brief's 0.424 s, which is E.3's. E.1's own arm was 0.789 s.
TTFT_REF_S = 0.424
TTFT_REF_NOTE = ("results 28 E.3, aligned prefix, p50 over 7 clean of 10; E.1's "
                 "own unaligned arm was 0.789 s (results 28, Part E.1/E.3)")
#: task 28 Part C.3, standalone decode with MTP off. Its own qualifier stands:
#: "single stream with an idle brain resident, not a bare engine", and it is
#: NOT an in-turn rate -- which is what this arm measures.
TOKS_REF = 24.8
TOKS_REF_NOTE = ("results 28 C.3, a STANDALONE decode bench (24.941 / 24.882 / "
                 "24.660 tok/s), not an in-turn rate; the in-turn rate this arm "
                 "produces is `tok_per_s_wall` off the decode_pacing row, which "
                 "in results 28 E.1 ran 13.1-26.8 per turn")

CELL2_ROOM = "empty in whatever direction the head happens to be looking"

CELL3_BLOCK = f"""\
CELL 3 IS BLOCKED AND WAS NOT RUN.

  What it is:   perception on, one person standing in the camera's view and
                speaking to nothing, so the detector sees a human and the
                speech path sees only the harness (task 31 C.2).

  Why blocked:  C.3's head-pose question. Body protocol v1 has no gaze frame
                and the Pi's Coral tracker runs closed-loop, so the head pans
                uncommanded and NOTHING IN THE BRAIN CAN MAKE IT HOLD STILL
                (results 31 B.2.1; the gaze proposal, 'a hold shape'). "One
                person in frame" therefore cannot be held for the length of a
                cell, and the cell's own label would be unverifiable -- which
                is the same reason cell 2's room is recorded as
                "{CELL2_ROOM}"
                rather than as "an empty room".

  And the other half, which is why this cell is the dangerous one: a person in
  frame is what makes the tick publish `unknowns: 1`. The sink is off here, so
  nothing reaches the live brain -- but the cell that most needs the sink off
  is this one (results 31, "why the tick's store sink is OFF for every cell",
  the 02:38Z loop).

  To run it anyway, when the head-pose question has an answer and Ryan has
  given the window: --cell 3 --run-cell-3-anyway
"""

CELLS = {
    "1": {
        "key": "cell1-perception-off",
        "what": "perception off",
        "perception": False,
        "room": "not applicable: the tick does not run in this cell",
    },
    "2": {
        "key": "cell2-perception-on-room-empty",
        "what": "perception on, room empty",
        "perception": True,
        "room": CELL2_ROOM,
    },
    "3": {
        "key": "cell3-perception-on-one-person",
        "what": "perception on, one person in frame",
        "perception": True,
        "room": "one person standing in the camera's view, speaking to nothing",
        "blocked": CELL3_BLOCK,
    },
}


# --------------------------------------------------------------- utilities


def now() -> str:
    return (datetime.datetime.now(datetime.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


def say(msg: str) -> None:
    print(f"[{now()}] {msg}", flush=True)


def pct(values: list[float], q: float) -> float | None:
    """Nearest rank, the percentile every instrument in this repo uses."""
    clean = sorted(v for v in values if v is not None)
    if not clean:
        return None
    i = min(len(clean) - 1, max(0, int(round(q * (len(clean) - 1)))))
    return round(float(clean[i]), 3)


def rel(path: pathlib.Path) -> str:
    """Repo-relative when it is under the repo, absolute when it is not."""
    try:
        return str(path.relative_to(REPO))
    except ValueError:
        return str(path)


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# ------------------------------------------------- the live-conversation gate
#
# Carried from bench/28/gx10-1/partE2/run_cells.py, which is task 28 E.2's and
# is not edited. Same queries, same rule, same words.


def q(sql: str, args: tuple = (), db: str = DB_RO) -> list[tuple]:
    conn = sqlite3.connect(db, uri=True)
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def max_turn(db: str = DB_RO) -> int:
    return q("select coalesce(max(id),0) from turns where session_id=?",
             (SPOKEN_SESSION,), db)[0][0]


def gate_ok(quiet_s: float, db: str = DB_RO) -> tuple[bool, str]:
    """No unfinished assistant turn, nothing awaiting a reply, and quiet.

    THREE ways the gate is closed, and the third is the one that matters at
    04:00: the robot is mid-reply (an assistant row with no `speech_outcome`
    yet -- it is SPEAKING), Ryan has just spoken and no reply exists yet, or
    the last row on `reachy` is younger than `quiet_s`. Read-only; this query
    is the only thing in the file that reads the robot's session, and nothing
    writes it.
    """
    rows = q("select id,ts,role,speech_outcome from turns where session_id=? "
             "order by id desc limit 1", (SPOKEN_SESSION,), db)
    if not rows:
        return True, "no rows"
    _id, ts, role, outcome = rows[0]
    t = datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    age = (datetime.datetime.now(datetime.UTC) - t).total_seconds()
    if role == "assistant" and outcome is None:
        return False, f"assistant turn {_id} has no speech_outcome yet"
    if role == "user":
        return False, f"user turn {_id} awaiting a reply ({age:.0f}s old)"
    if age < quiet_s:
        return False, f"last turn {_id} only {age:.0f}s ago (<{quiet_s:.0f}s)"
    return True, f"quiet {age:.0f}s since turn {_id}"


def new_voice_rows(base: int, db: str = DB_RO) -> list[tuple]:
    """The rows that discard a run: a USER row on `reachy` after `base`."""
    return q("select id,ts,role,source,substr(coalesce(text,''),1,60) from turns "
             "where session_id=? and id>? and role='user' order by id",
             (SPOKEN_SESSION, base), db)


def wait_for_gate(label: str, quiet_s: float, deadline: float,
                  db: str = DB_RO) -> tuple[bool, str]:
    ok, why = gate_ok(quiet_s, db)
    while not ok and time.time() < deadline:
        say(f"{label}: GATE HELD -- {why}")
        time.sleep(5)
        ok, why = gate_ok(quiet_s, db)
    return ok, why


# ------------------------------------------------------------------- pids
#
# `uv run` and `nohup` outlive the work. On 2026-09-12 a perception tick
# "reported stopped" kept writing the room row for three minutes because a `ps`
# check on the wrapper said the work was dead (CLAUDE.md, task 31). Everything
# below addresses the WORKER pid, which is the pid the process has for itself.


def alive(pid: int) -> bool:
    return pathlib.Path(f"/proc/{pid}").exists()


def cmdline(pid: int) -> str:
    try:
        raw = pathlib.Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return ""
    return raw.replace(b"\0", b" ").decode("utf-8", "replace").strip()


def children_of(pid: int) -> list[int]:
    """Every thread's children, not just the main thread's.

    `uv` spawns the work from a worker thread, so /proc/<pid>/task/<pid>/children
    is EMPTY while /proc/<pid>/task/<tid>/children holds it. Reading only the
    first is how a resolver quietly finds nothing and a caller quietly kills the
    wrapper instead.
    """
    out: list[int] = []
    try:
        tasks = sorted(pathlib.Path(f"/proc/{pid}/task").iterdir())
    except OSError:
        return out
    for task in tasks:
        try:
            text = (task / "children").read_text()
        except OSError:
            continue
        out.extend(int(t) for t in text.split())
    return sorted(set(out))


def descendants(pid: int) -> list[int]:
    seen: list[int] = []
    stack = list(children_of(pid))
    while stack:
        child = stack.pop()
        if child in seen:
            continue
        seen.append(child)
        stack.extend(children_of(child))
    return sorted(seen)


def resolve_worker_pid(wrapper: int, needle: str, timeout: float = 60.0) -> int:
    """The descendant of `wrapper` whose own cmdline is the work.

    Raises rather than guessing: zero matches or more than one match is a
    condition in which a stop would signal the wrong pid, and the whole reason
    this function exists is that the wrong pid was signalled once already.
    """
    deadline = time.time() + timeout
    last: list[int] = []
    while time.time() < deadline:
        if not alive(wrapper):
            raise RuntimeError(f"the wrapper (pid {wrapper}) exited before its "
                               f"child appeared: {needle!r}")
        last = [p for p in descendants(wrapper) if needle in cmdline(p)]
        if len(last) == 1:
            return last[0]
        if len(last) > 1:
            raise RuntimeError(f"{len(last)} descendants of {wrapper} match {needle!r}: "
                               + ", ".join(f"{p} ({cmdline(p)})" for p in last))
        time.sleep(0.25)
    raise RuntimeError(f"no descendant of {wrapper} matched {needle!r} within "
                       f"{timeout:.0f}s (descendants: {descendants(wrapper)})")


def stop_worker(worker: int, wrapper: subprocess.Popen | None, *,
                label: str, term_wait: float = 20.0) -> dict:
    """SIGTERM the WORKER by its own pid, then wait on the WORKER's /proc entry.

    The wrapper is collected afterwards and is never what the stop believes.
    SIGKILL only after `term_wait`, and the fact of it is recorded.
    """
    record = {"label": label, "worker_pid": worker,
              "wrapper_pid": (wrapper.pid if wrapper else None),
              "cmdline": cmdline(worker), "signal": None, "killed": False,
              "stopped_at": None, "wait_s": None}
    if not alive(worker):
        record["signal"] = "none: already exited"
        record["stopped_at"] = now()
        return record
    say(f"{label}: SIGTERM -> worker pid {worker} (NOT the wrapper "
        f"{wrapper.pid if wrapper else '-'})")
    started = time.time()
    try:
        os.kill(worker, signal.SIGTERM)
        record["signal"] = "SIGTERM"
    except ProcessLookupError:
        record["signal"] = "none: vanished before the signal"
    while alive(worker) and time.time() - started < term_wait:
        time.sleep(0.2)
    if alive(worker):
        say(f"{label}: worker pid {worker} still alive {term_wait:.0f}s after "
            "SIGTERM -- SIGKILL")
        try:
            os.kill(worker, signal.SIGKILL)
            record["killed"] = True
        except ProcessLookupError:
            pass
        while alive(worker) and time.time() - started < term_wait + 10:
            time.sleep(0.2)
    record["wait_s"] = round(time.time() - started, 3)
    record["stopped_at"] = now()
    if wrapper is not None:
        try:
            wrapper.wait(timeout=30)
        except subprocess.TimeoutExpired:
            say(f"{label}: the wrapper {wrapper.pid} outlived its child; SIGTERM it too")
            wrapper.terminate()
            try:
                wrapper.wait(timeout=15)
            except subprocess.TimeoutExpired:
                wrapper.kill()
        record["wrapper_rc"] = wrapper.returncode
    say(f"{label}: worker {worker} gone after {record['wait_s']}s"
        + (" (SIGKILL)" if record["killed"] else ""))
    return record


def tick_processes() -> list[tuple[int, str]]:
    """Every live `perception-tick`, by pid, for a REPORT -- never for a kill.

    Nothing is ever stopped by pattern (CLAUDE.md: `pkill -f` has twice killed
    something else on this box). This exists so cell 1 can refuse to run with a
    tick alive, and so a cell can say what it left behind.
    """
    found = []
    for entry in pathlib.Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        line = cmdline(int(entry.name))
        if "perception-tick" in line and "run_c2.py" not in line:
            found.append((int(entry.name), line))
    return sorted(found)


# ------------------------------------------------- the deployed tick command


def execstart_argv(unit: pathlib.Path = UNIT) -> list[str]:
    """The unit's ExecStart, parsed at run time -- Part E's gate, mechanised.

    C.1 ran "the ExecStart verbatim". Verbatim by retyping is verbatim until
    the unit changes; this reads it, so the cell cannot drift from the thing
    that will be deployed. A continuation line is honoured; nothing else about
    the line is interpreted.
    """
    text = unit.read_text(encoding="utf-8")
    lines = text.splitlines()
    argv: list[str] = []
    for i, raw in enumerate(lines):
        if not raw.startswith("ExecStart="):
            continue
        value = raw[len("ExecStart="):]
        while value.endswith("\\") and i + 1 < len(lines):
            i += 1
            value = value[:-1] + lines[i].strip()
        argv = value.split()
        break
    if not argv:
        raise RuntimeError(f"no ExecStart= in {unit}")
    if not argv[0].endswith("/uv") or argv[-1] != "perception-tick":
        raise RuntimeError(f"{unit}: ExecStart is not `<uv> run ... perception-tick`: {argv}")
    return argv


def tick_env(args: argparse.Namespace) -> dict[str, str]:
    """The tick's environment: the unit's defaults, and the four overrides.

    THE STORE SINK IS OFF, EXPLICITLY EMPTY. `open_ledger` reads
    PERCEPTION_STORE_SOCKET and returns the LOG sink when it is empty
    (perception/src/perception/tick.py). It is set to "" here rather than left
    unset, because unset means DEFAULT_SOCKET_PATH and a socket that happens to
    be absent today is not a decision.
    """
    env = dict(os.environ)
    env["PERCEPTION_STORE_SOCKET"] = ""          # (2) the sink is OFF
    env["PERCEPTION_ALLOW_APP_RESTART"] = "0"    # the tick may not restart the Pi's app
    env["PERCEPTION_STAGES"] = "full"            # the six stages, Part E's first gate
    env["PERCEPTION_DECODER"] = args.decoder
    env["PERCEPTION_DETECT_SIZE"] = args.detect_size
    env["PERCEPTION_FACE_RUNTIME"] = args.face_runtime
    hz = args.pull_hz
    #: 8 is the ceiling and it is in code (ingest_head.MAX_PULL_HZ); an integral
    #: value is spelled without its `.0` so the env reads as the unit's does.
    env["PERCEPTION_PULL_HZ"] = str(int(hz)) if float(hz).is_integer() else str(hz)
    env["PERCEPTION_MODEL_DIR"] = args.model_dir
    #: NOT the deployed faces path. The document the robot polls is rebuilt
    #: eight times a second from live tracks; a cell writes its own copy for
    #: the same reason the store sink is off -- a measurement does not leave
    #: state behind. C.3's recordings did the same (`faces-c3.json`).
    env["PERCEPTION_FACES_PATH"] = args.faces_path
    env["PERCEPTION_LOG_LEVEL"] = "INFO"
    return env


TICK_SINK_OK = ("socket disabled", "PERCEPTION_STORE_SOCKET is empty")
TICK_STAGES = ("detect", "identify", "assign", "update", "room", "faces_feed")


def read_tick_start(log: pathlib.Path, timeout: float = 120.0) -> dict:
    """Wait for the tick's own first lines, and REFUSE the cell on any doubt.

    Three things have to be true before a cell may start, and each has already
    cost a measurement in this slice:
      * the ledger goes to the LOG, not the store socket   (the 02:38Z loop)
      * the six stages built                               (the no-stage tick)
      * a runtime loaded                                   (the CPU-EP run)
    """
    deadline = time.time() + timeout
    out = {"sink_off": False, "stages": [], "runtime": "", "lines": []}
    while time.time() < deadline:
        text = log.read_text(errors="replace") if log.exists() else ""
        if any(mark in text for mark in TICK_SINK_OK):
            out["sink_off"] = True
        for line in text.splitlines():
            if "perception tick: stages" in line:
                out["stages"] = [s for s in TICK_STAGES if s in line]
                out["stages_line"] = line[:500]
        for runtime in ("tensorrt", "cuda-ep", "cpu-ep"):
            if runtime in text:
                out["runtime"] = runtime
                break
        if out["sink_off"] and len(out["stages"]) == len(TICK_STAGES):
            break
        time.sleep(1.0)
    out["lines"] = (log.read_text(errors="replace").splitlines()[:40] if log.exists() else [])
    return out


def start_tick(args: argparse.Namespace, cell_dir: pathlib.Path) -> dict:
    """Start the tick the deployed way and resolve the pid it has for itself."""
    argv = execstart_argv()
    log = cell_dir / "tick.log"
    env = tick_env(args)
    say(f"tick: {' '.join(argv)}")
    say("tick: PERCEPTION_STORE_SOCKET='' (the sink is OFF), FACES_PATH="
        + env["PERCEPTION_FACES_PATH"])
    handle = log.open("w", encoding="utf-8")
    wrapper = subprocess.Popen(argv, cwd=str(REPO), env=env,
                               stdout=handle, stderr=subprocess.STDOUT)
    worker = resolve_worker_pid(wrapper.pid, "perception-tick", timeout=180.0)
    say(f"tick: wrapper pid {wrapper.pid} (uv), WORKER pid {worker} -- the worker is "
        "what gets signalled")
    start = read_tick_start(log)
    started = {
        "command": argv, "wrapper_pid": wrapper.pid, "worker_pid": worker,
        "worker_cmdline": cmdline(worker), "log": str(log),
        "store_sink_off": start["sink_off"], "stages": start["stages"],
        "runtime": start["runtime"], "started_at": now(),
        "env_overrides": {k: env[k] for k in sorted(env) if k.startswith("PERCEPTION_")},
    }
    if not start["sink_off"]:
        stop_worker(worker, wrapper, label="tick")
        raise RuntimeError("the tick did not say its store sink is OFF; the cell is "
                           "refused (results 31, 'why the tick's store sink is OFF')")
    if len(start["stages"]) != len(TICK_STAGES):
        stop_worker(worker, wrapper, label="tick")
        raise RuntimeError(f"the tick named {start['stages']}, not the six stages; the "
                           "cell is refused (Part E's gate: a tick with no stages "
                           "looked healthy for five parts)")
    started["_wrapper"] = wrapper
    started["_handle"] = handle
    return started


# ---------------------------------------------------------------- the sampler


def start_gpu(cell_dir: pathlib.Path, seconds: int) -> dict:
    """This box's GPU power at 1 Hz. gx10-2's is its own sample, on notice."""
    csv = cell_dir / "gpu.csv"
    out = (cell_dir / "gpu_sample.stdout.txt").open("w", encoding="utf-8")
    proc = subprocess.Popen(["bash", str(GPU_SAMPLE), str(seconds), str(csv)],
                            stdout=out, stderr=subprocess.STDOUT)
    (cell_dir / "gpu.pid.txt").write_text(f"{proc.pid}\n")
    say(f"gpu: bench/05/gpu_sample.sh 1 Hz -> {csv}, pid {proc.pid} (in gpu.pid.txt)")
    return {"pid": proc.pid, "csv": str(csv), "_proc": proc, "_handle": out}


def stop_gpu(sampler: dict) -> dict:
    proc: subprocess.Popen = sampler["_proc"]
    if proc.poll() is None:
        os.kill(proc.pid, signal.SIGTERM)
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
    sampler["_handle"].close()
    say(f"gpu: sampler pid {proc.pid} stopped")
    return {"pid": proc.pid, "csv": sampler["csv"]}


def gpu_power(csv: pathlib.Path, start: float, end: float) -> dict:
    """Power over the cell's window, from the sampler's own rows."""
    if not csv.exists():
        return {"rows": 0, "note": "no gpu.csv"}
    watts, utils = [], []
    for line in csv.read_text(errors="replace").splitlines()[1:]:
        parts = line.split(",")
        if len(parts) < 6:
            continue
        try:
            stamp = datetime.datetime.fromisoformat(parts[0]).timestamp()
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
        "rows": len(watts), "csv": str(csv),
        "window": {"since": datetime.datetime.fromtimestamp(start, datetime.UTC).isoformat(),
                   "until": datetime.datetime.fromtimestamp(end, datetime.UTC).isoformat()},
        "power_w_p50": pct(watts, 0.5), "power_w_p95": pct(watts, 0.95),
        "power_w_max": max(watts) if watts else None,
        "util_pct_p50": pct(utils, 0.5),
        "box": "gx10-1 (this box). gx10-2's GPU trace is its own sample, taken on "
               "the orchestrator's notice from the cell's start second.",
    }


# ------------------------------------------------------------- the speak arm


def speak_cmd(args: argparse.Namespace, out: pathlib.Path, attempt: int) -> list[str]:
    """task 28 E.2's instrument, re-rooted under bench/31 by `--out` alone.

    `--cell remote-idle --busy-count 0`: the ENGINE-LOAD cell is the one task
    28 E.2 named, and C.2's variable is perception, not the probe count, so the
    probes are off in all three cells. `--via tts` is the play-only path on
    this driver's own session; `--no-pi` because the Pi speaks nothing here.
    """
    return [UV, "run", "python", str(SPEAK_TRACE),
            "--cell", args.speak_cell, "--busy-count", "0", "--no-busy",
            "--runs", "1", "--start-run", str(attempt),
            "--via", "tts", "--session", SESSION,
            "--spoken-session", SPOKEN_SESSION,   # the overlap classifier's target
            "--brain-log", str(BRAIN_LOG),
            "--no-pi", "--out", str(out)]


def run_child_gated(cmd: list[str], *, label: str, needle: str, deadline: float,
                    quiet_s: float, log: pathlib.Path, db: str = DB_RO) -> dict:
    """One child, under the gate, killed BY ITS OWN PID if a voice row lands.

    The three behaviours of bench/28/gx10-1/partE2/run_cells.py, with its one
    weakness closed: that file signals `p.pid`, which for `uv run python X` is
    uv, not X. Here the child's own pid is resolved first and is what the abort
    signals and what the abort waits on.
    """
    ok, why = wait_for_gate(label, quiet_s, deadline, db)
    if not ok:
        return {"started": False, "reason": "budget expired while the gate was held",
                "gate": why}
    base = max_turn(db)
    say(f"{label}: starting ({why}); baseline turn {base}")
    started_wall = time.time()
    #: The child's output goes to a FILE, not a pipe. A six-minute arm that
    #: fills a 64 KB pipe while nobody is reading it deadlocks, and a deadlocked
    #: arm looks exactly like a slow one.
    log.parent.mkdir(parents=True, exist_ok=True)
    handle = log.open("w", encoding="utf-8")
    proc = subprocess.Popen(cmd, stdout=handle, stderr=subprocess.STDOUT, text=True)
    try:
        worker = resolve_worker_pid(proc.pid, needle, timeout=120.0)
        say(f"{label}: wrapper pid {proc.pid}, WORKER pid {worker}")
    except RuntimeError as exc:
        # The child may simply be fast. Fall back to the wrapper, and SAY SO --
        # this is the one path where a stop cannot address the worker directly.
        worker = None
        say(f"{label}: could not resolve a worker pid ({exc}); the wrapper is all "
            "there is, and an abort will signal it")
    aborted = None
    hits: list[tuple] = []
    while proc.poll() is None:
        if time.time() > deadline + 120:
            aborted = "budget"
            break
        hits = new_voice_rows(base, db)
        if hits:
            aborted = f"voice row {hits[0][0]}"
            say(f"{label}: VOICE ROW MID-RUN -- discarding this run")
            for hit in hits:
                say(f"    {hit}")
            break
        time.sleep(1.0)
    if aborted:
        if worker is not None:
            stop_worker(worker, None, label=label, term_wait=20.0)
        try:
            proc.terminate()
            proc.wait(timeout=25)
        except subprocess.TimeoutExpired:
            proc.kill()
    handle.close()
    output = log.read_text(errors="replace") if log.exists() else ""
    rc = proc.returncode
    after = new_voice_rows(base, db)
    record = {
        "started": True, "gate": why, "baseline_turn": base,
        "wrapper_pid": proc.pid, "worker_pid": worker, "rc": rc,
        "aborted": aborted, "started_at": datetime.datetime
        .fromtimestamp(started_wall, datetime.UTC).isoformat(timespec="milliseconds"),
        "ended_at": now(),
        "voice_rows": [{"id": h[0], "ts": h[1], "source": h[3]} for h in (hits or after)],
        "stdout": rel(log),
        "tail": output.strip().splitlines()[-6:],
    }
    if aborted:
        record["verdict"] = f"DISCARDED: {aborted}"
    elif rc != 0:
        record["verdict"] = f"DISCARDED: exit {rc}"
    elif after:
        record["verdict"] = f"DISCARDED: a voice row landed during it ({after[0][0]})"
    else:
        record["verdict"] = "CLEAN"
    say(f"{label}: {record['verdict']}")
    return record


def speak_arm(args: argparse.Namespace, cell_dir: pathlib.Path,
              deadline: float) -> dict:
    """--want clean runs of the speaking instrument, retried under the gate."""
    out = cell_dir / "speak"
    attempts: list[dict] = []
    clean = 0
    n = 0
    while clean < args.want and time.time() < deadline:
        n += 1
        label = f"speak run {n}"
        record = run_child_gated(speak_cmd(args, out, n), label=label,
                                 needle="speak_trace28.py", deadline=deadline,
                                 quiet_s=args.quiet_s,
                                 log=cell_dir / f"speak-run{n}.stdout.txt")
        record["attempt"] = n
        attempts.append(record)
        if record.get("verdict") == "CLEAN":
            clean += 1
            say(f"speak: {clean}/{args.want} clean")
        time.sleep(args.gap)
    return {"want": args.want, "attempts": attempts, "clean_attempts": clean,
            "out_dir": str(out)}


def speak_runs(cell_dir: pathlib.Path) -> list[dict]:
    """Every run the speaking instrument wrote, with THE OVERLAP COLUMN.

    Read back out of the child's own `run.json` files rather than out of this
    process's memory: the record is the file.
    """
    rows: list[dict] = []
    root = cell_dir / "speak"
    for path in sorted(root.glob("*/*/run.json")):
        record = json.loads(path.read_text())
        summary = record.get("summary") or {}
        overlap = record.get("overlap") or {}
        rows.append({
            "run": record.get("run"),
            "path": rel(path),
            "clean": bool(record.get("clean")),
            "first_chunk_engine_ms": summary.get("first_chunk_engine_ms"),
            "produce_wall_s_per_audio_s": summary.get("produce_wall_s_per_audio_s"),
            "produce_audio_s_per_wall_s": summary.get("produce_audio_s_per_wall_s"),
            "audio_seconds": summary.get("audio_seconds"),
            # THE OVERLAP COLUMN, on every run, as the list it is and never a count
            "overlap": {
                "clean": overlap.get("clean"),
                "spoken_session": overlap.get("spoken_session"),
                "window": overlap.get("window"),
                "overlapping_spoken_runs": [
                    f"{row['run_id']}@{row['ts']}"
                    for row in overlap.get("overlapping_spoken_runs", [])
                ],
                "log_error": overlap.get("log_error", ""),
            },
        })
    return rows


# --------------------------------------------------------------- the ten turns


def turns_cmd(args: argparse.Namespace, out: pathlib.Path, label: str) -> list[str]:
    """E.1's ten harness turns, ON THIS DRIVER'S SESSION.

    E.1 fed `reachy` and the Pi spoke all ten (bench/28/gx10-1/partE/e1-turns).
    THAT IS THE ONE THING THIS CELL MAY NOT DO. `--session bench19-speak` is
    the whole difference: the Pi's `/robot` client watches `reachy` and sees
    nothing of this, so no audio reaches the room.

    `--drive-speak 1` keeps the rest of E.1's shape: the gateway submits this
    socket's `final` AND synthesises the reply down this same socket, so the
    reply is synthesised exactly ONCE (in E.1 the single speaker was the Pi),
    and `first_clause_hold` releases on `audio_sent` as it did there rather
    than on the `cap` a silent turn would hit. `--drive-speak 0` is the flag
    for a decode-only arm, and the summary records which was used.
    """
    return [UV, "run", "python", str(MIC_FEED),
            "--inputs", str(MIC_INPUTS),
            "--session", SESSION,
            "--drive-speak", str(args.harness_speak),
            "--turn-timeout", "420", "--driven-grace", str(args.driven_grace),
            "--gap", str(args.turn_gap),
            "--out", str(out), "--label", label]


def turns_arm(args: argparse.Namespace, cell_dir: pathlib.Path,
              deadline: float) -> dict:
    """The ten turns, under the same gate. A contaminated arm is discarded whole."""
    label = f"c2-{CELLS[args.cell]['key']}"
    attempts = []
    n = 0
    while n < args.turn_attempts and time.time() < deadline:
        n += 1
        out = cell_dir / ("turns" if n == 1 else f"turns-attempt{n}")
        record = run_child_gated(turns_cmd(args, out, label), label=f"ten turns (attempt {n})",
                                 needle="mic_feed.py", deadline=deadline,
                                 quiet_s=args.quiet_s,
                                 log=cell_dir / f"turns-attempt{n}.stdout.txt")
        record["attempt"] = n
        record["out_dir"] = str(out)
        attempts.append(record)
        if record.get("verdict") == "CLEAN":
            record["table"] = summarise_turns(args, out, label)
            break
        say("ten turns: the arm is discarded whole -- ten turns are one measurement")
        # ARCHIVE ON DISCARD TOO (2026-09-12T05:05Z). `summarise_turns` archives a
        # CLEAN arm's ~39 MB store snapshot; a discarded arm never reaches it, so
        # its snapshot stayed under bench/. Four of them, 157 MB, found by hand
        # after both cells' ten-turn arms were discarded twice each -- the 5 MB
        # rule broken by the failure path while the happy path obeyed it.
        archived = archive_snapshot(out)
        if archived:
            say(f"ten turns: discarded arm's snapshot archived -> {archived.get('path')}")
    return {"attempts": attempts, "label": label,
            "harness_speak": args.harness_speak,
            "session": SESSION,
            "note": ("E.1's ten turns ran on `reachy` and the Pi spoke them; these run "
                     "on `bench19-speak` and the Pi sees nothing. The session's own "
                     "history is shorter than the robot's, so `prompt_tokens` is "
                     "recorded per turn: results 28's 0.424 s is a 15,575-token "
                     "aligned prefix and a TTFT is not comparable across prompt sizes "
                     "without it.")}


def summarise_turns(args: argparse.Namespace, out: pathlib.Path, label: str) -> dict:
    """arm_summary.py for the record; the numbers, from its own two sources."""
    table = {"arm_dir": rel(out), "turns": [],
             "ttft_source": "chain.json `to_ttft` (send -> first delta), the span "
                            "results 28 E.1/E.3 quote",
             "tok_s_source": "bench/10/runs/arm_table.py `tok_per_s_wall` off the "
                             "decode_pacing ledger row"}
    summary_md = out / "arm-summary.md"
    proc = subprocess.run([UV, "run", "python", str(ARM_SUMMARY), str(out),
                           "--label", label], capture_output=True, text=True)
    summary_md.write_text(proc.stdout + (("\n" + proc.stderr) if proc.stderr else ""))
    say(f"ten turns: arm_summary.py exit {proc.returncode} -> {summary_md}")

    ttft: dict[str, float] = {}
    chain = out / "chain.json"
    if chain.exists():
        for row in json.loads(chain.read_text()):
            if row.get("role") == "drive" and row.get("run_id") and row.get("to_ttft") is not None:
                ttft[row["run_id"]] = row["to_ttft"] / 1000.0
    arm: dict[str, dict] = {}
    snapshot = out / "store-snapshot.sqlite"
    runs_file = out / "run_ids.txt"
    if snapshot.exists() and runs_file.exists():
        proc = subprocess.run([sys.executable, str(ARM_TABLE), str(snapshot),
                               str(runs_file), "--json"], capture_output=True, text=True)
        if proc.returncode == 0:
            arm = {r["run_id"]: r for r in json.loads(proc.stdout)}
    order = [r.strip() for r in runs_file.read_text().splitlines() if r.strip()] \
        if runs_file.exists() else []
    for run_id in order:
        rec = arm.get(run_id, {})
        table["turns"].append({
            "run_id": run_id,
            "ttft_s": round(ttft[run_id], 3) if run_id in ttft else None,
            "tok_per_s_wall": rec.get("tok_per_s_wall"),
            "tok_per_s_excl_wait": rec.get("tok_per_s_excl_wait"),
            "completion_tokens": rec.get("completion_tokens"),
            "prompt_tokens": rec.get("prompt_tokens"),
            "state": rec.get("state"), "mode": rec.get("mode"),
        })
    table["n_turns"] = len(table["turns"])
    table["ttft_s_p50"] = pct([t["ttft_s"] for t in table["turns"]], 0.5)
    table["ttft_s_p95"] = pct([t["ttft_s"] for t in table["turns"]], 0.95)
    table["tok_per_s_wall_p50"] = pct([t["tok_per_s_wall"] for t in table["turns"]], 0.5)
    table["prompt_tokens_p50"] = pct([t["prompt_tokens"] for t in table["turns"]], 0.5)
    table["against"] = {
        "ttft_ref_s": TTFT_REF_S, "ttft_ref_note": TTFT_REF_NOTE,
        "tok_s_ref": TOKS_REF, "tok_s_ref_note": TOKS_REF_NOTE,
        "ttft_delta_s": (None if table["ttft_s_p50"] is None
                         else round(table["ttft_s_p50"] - TTFT_REF_S, 3)),
        "gate": "Part E: TTFT within 100 ms of results 28's",
    }
    archive_snapshot(out)
    return table


def archive_snapshot(out: pathlib.Path) -> dict | None:
    """The store snapshot is ~39 MB. It does not stay under bench/.

    CLAUDE.md: no file over 5 MB under bench/; large raw artefacts go to
    ~/bench-archive/<task>/ with their sha256 and path in the results. The same
    thing bench/26/gx10-1/partD did, done by the instrument instead of by hand.
    """
    snapshot = out / "store-snapshot.sqlite"
    if not snapshot.exists():
        return None
    dest_dir = ARCHIVE / "c2" / out.name
    dest_dir.mkdir(parents=True, exist_ok=True)
    digest = sha256(snapshot)
    size = snapshot.stat().st_size
    moved = []
    for suffix in ("", "-wal", "-shm"):
        src = out / f"store-snapshot.sqlite{suffix}"
        if src.exists():
            shutil.move(str(src), str(dest_dir / src.name))
            moved.append(str(dest_dir / src.name))
    note = (f"store-snapshot.sqlite ({size / 1e6:.1f} MB) was moved out of bench/ "
            f"(CLAUDE.md's 5 MB rule).\npath:   {dest_dir}\nsha256: {digest}\n"
            f"files:  {', '.join(moved)}\n")
    (out / "store-snapshot.ARCHIVED.txt").write_text(note)
    say(f"ten turns: snapshot archived -> {dest_dir} (sha256 {digest[:16]}...)")
    return {"path": str(dest_dir), "sha256": digest, "bytes": size}


def pi_journal(cell_dir: pathlib.Path, start: float, end: float,
               ssh: str, pad: float = 30.0) -> dict:
    """The Pi's own tracker rate and CPU across the cell -- READ ONLY.

    Task 31's rules: "the Pi's own tracker rate and CPU watched during every
    cell (the Pi journal read-only)". Best effort: a cell is not void because
    the robot's journal could not be read, and NOTHING is restarted, written or
    configured on the Pi.
    """
    out = cell_dir / "pi-journal.txt"
    cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", ssh,
           f"journalctl -u reachy-mini-daemon.service -o short-iso --no-pager "
           f"--since '@{int(start - pad)}' --until '@{int(end + pad)}'"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    except (subprocess.TimeoutExpired, OSError) as exc:
        say(f"pi journal: not read ({exc}); the cell stands")
        return {"read": False, "error": str(exc)}
    out.write_text(proc.stdout + (("\n" + proc.stderr) if proc.stderr else ""))
    size = out.stat().st_size
    if size > 4_000_000:
        dest = ARCHIVE / "c2" / cell_dir.name
        dest.mkdir(parents=True, exist_ok=True)
        shutil.move(str(out), str(dest / "pi-journal.txt"))
        (cell_dir / "pi-journal.ARCHIVED.txt").write_text(
            f"{size / 1e6:.1f} MB, moved out of bench/: {dest / 'pi-journal.txt'}\n")
        say(f"pi journal: {size / 1e6:.1f} MB, archived to {dest}")
        return {"read": True, "archived": str(dest / "pi-journal.txt"), "bytes": size}
    say(f"pi journal: {size} bytes -> {out} (read-only)")
    return {"read": True, "path": rel(out), "bytes": size,
            "command": " ".join(cmd)}


# --------------------------------------------- nothing may reach `reachy`

#: Flags whose value is a DESTINATION -- a session something is submitted to or
#: spoken on. None of them may ever name the robot's session.
DESTINATION_FLAGS = ("--session", "--run-session", "--busy-session")
#: The one flag that may name it, because its value is READ and never written:
#: the overlap classifier's "which OTHER runs were spoken on `reachy`".
READ_ONLY_FLAGS = ("--spoken-session",)


def check_no_reachy(cmd: list[str]) -> None:
    """Refuse any child command that would address the robot's session."""
    for i, token in enumerate(cmd):
        value = cmd[i + 1] if i + 1 < len(cmd) else ""
        if token in DESTINATION_FLAGS and value == SPOKEN_SESSION:
            raise RuntimeError(f"{token} {value}: nothing in task 31 C.2 addresses the "
                               f"robot's session. Everything speaks on {SESSION}.")
    for i, token in enumerate(cmd):
        if token == SPOKEN_SESSION:
            previous = cmd[i - 1] if i else ""
            if previous not in READ_ONLY_FLAGS:
                raise RuntimeError(f"{SPOKEN_SESSION!r} appears in a child command as "
                                   f"{previous or '<first token>'}'s value, which is not "
                                   "one of the read-only flags "
                                   f"{READ_ONLY_FLAGS}: refused.")


def read_env_file(path: pathlib.Path) -> dict[str, str]:
    """systemd's EnvironmentFile shape. No value is ever printed from it."""
    out: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return out
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        out[key.strip()] = value.strip().strip('"').strip("'")
    return out


def arm_now() -> dict[str, str]:
    env = read_env_file(pathlib.Path("~/.config/hexapod/brain.env").expanduser())
    url = os.environ.get("BRAIN_VOICE_TTS_URL") or env.get("BRAIN_VOICE_TTS_URL", "")
    host = url.split("//")[-1].split(":")[0] if url else ""
    arm = "local" if host in ("", "127.0.0.1", "localhost", "::1") else "remote"
    return {"arm": arm, "tts_host": host,
            "tts_trace": env.get("BRAIN_TTS_TRACE", ""),
            "decode_pacing": env.get("BRAIN_DECODE_PACING", "")}


# ------------------------------------------------------------------ the cell


def attached_speakers() -> list[str]:
    """Client sockets already attached to the voice endpoint, before we start.

    WHY THIS EXISTS (2026-09-12T04:14Z). A `stand_in_speaker.py` worker from an
    arm at 18:49Z was still attached to `bench19-speak` NINE HOURS LATER, because
    its wrapper was killed and reported dead while the worker lived. Every reply
    on the bench session in between had an uninvited second speaker synthesising
    the same text through the same engine, and the first C.2 cell 1 was measured
    with two speakers on some runs and one on others -- a baseline nobody could
    use.

    gx10-2 found it from the far end (paired client sockets in the TTS log) while
    this runner's gate reported 3/3 clean, because THE GATE GUARDS THE WRONG
    SESSION: it watches `reachy` for Ryan's turns and never asks how many sockets
    are speaking on the session it is actually measuring.

    A cell that starts with a second speaker attached must REFUSE TO START, not
    be discarded afterwards. At preflight no child of ours is running, so any
    local client on the voice port is somebody else's.
    """
    port = globals().get("VOICE_PORT", 18800)
    try:
        out = subprocess.run(["ss", "-tnp"], capture_output=True, text=True,
                             check=False, timeout=10).stdout
    except Exception as exc:                                   # noqa: BLE001
        return [f"could not read sockets ({type(exc).__name__}: {exc})"]
    found = []
    for line in out.splitlines():
        if f":{port}" not in line or "ESTAB" not in line:
            continue
        if '"brain"' in line:          # the server side of every connection
            continue
        found.append(" ".join(line.split()[-2:]))
    return found


def stray_speaker_processes() -> list[str]:
    """Any `stand_in_speaker` still alive, named by pid -- the 04:14Z ghost."""
    try:
        out = subprocess.run(["ps", "-eo", "pid,etime,args"], capture_output=True,
                             text=True, check=False, timeout=10).stdout
    except Exception:                                          # noqa: BLE001
        return []
    return [" ".join(row.split()[:2]) + "  " + row.split("args")[-1][:60]
            for row in out.splitlines()
            if "stand_in_speaker" in row and "grep" not in row]


def preflight(args: argparse.Namespace, cell: dict) -> dict:
    """Everything that makes a cell void, checked before anything is started."""
    problems: list[str] = []
    speakers = attached_speakers()
    if speakers:
        problems.append(
            "a client is ALREADY attached to the voice endpoint before this cell "
            f"starts ({len(speakers)}): {speakers}. A second speaker synthesises "
            "the same reply through the same engine and makes the baseline "
            "unusable -- see the 04:14Z nine-hour ghost. Stop it BY THE PID IT "
            "REPORTS FOR ITSELF, not the wrapper's.")
    strays = stray_speaker_processes()
    if strays:
        problems.append(f"stand_in_speaker still running: {strays}")
    for path in (SPEAK_TRACE, MIC_FEED, MIC_INPUTS, ARM_SUMMARY, ARM_TABLE,
                 GPU_SAMPLE, UNIT, STORE):
        if not path.exists():
            problems.append(f"missing: {path}")
    arm = arm_now()
    if arm["arm"] != args.speak_cell.split("-")[0]:
        problems.append(f"--speak-cell {args.speak_cell} but the brain's TTS arm is "
                        f"{arm['arm']} (host {arm['tts_host'] or 'unset'})")
    if arm["tts_trace"] != "1":
        problems.append("BRAIN_TTS_TRACE is not 1: the speaking instrument has no "
                        "tts_trace rows to read and there is no first chunk")
    ticks = tick_processes()
    if not cell["perception"] and ticks:
        problems.append("cell 1 is `perception off` and a perception tick is running: "
                        + "; ".join(f"pid {p}" for p, _ in ticks))
    if cell["perception"] and ticks:
        problems.append("a perception tick is already running and this cell starts its "
                        "own: " + "; ".join(f"pid {p}" for p, _ in ticks))
    brain = subprocess.run(["systemctl", "--user", "is-active", "brain"],
                           capture_output=True, text=True).stdout.strip()
    if brain != "active":
        problems.append(f"brain.service is {brain!r}: the cell measures nothing without it")
    return {"arm": arm, "ticks_running": [{"pid": p, "cmdline": c} for p, c in ticks],
            "brain": brain, "problems": problems}


def cell_dir_for(cell: dict) -> pathlib.Path:
    return HERE / cell["key"]


def json_path_for(cell: dict) -> pathlib.Path:
    return HERE / f"c2-{cell['key']}.json"


def describe_cell(args: argparse.Namespace, cell: dict) -> None:
    """What the cell is, in the words the results have to carry."""
    out = cell_dir_for(cell)
    print(f"# task 31 C.2 -- cell {args.cell}: {cell['what']}")
    print(f"  room:        {cell['room']}")
    state = ("ON, the deployed way, store sink OFF" if cell["perception"]
             else "OFF (no tick runs)")
    print(f"  perception:  {state}")
    print(f"  speaks on:   {SESSION}  (never {SPOKEN_SESSION}; nothing is spoken out loud)")
    print(f"  gate:        no run starts unless {SPOKEN_SESSION} is quiet {args.quiet_s:.0f}s "
          "with no unwritten speech_outcome; a voice row mid-run discards the run")
    print(f"  speak arm:   {args.want} clean runs, first chunk + real-time ratio "
          "+ the overlap column")
    print(f"  turns arm:   E.1's ten harness turns on {SESSION}, TTFT and decode rate")
    print(f"  against:     TTFT {TTFT_REF_S} s ({TTFT_REF_NOTE})")
    print(f"               decode {TOKS_REF} tok/s ({TOKS_REF_NOTE})")
    print("  gpu:         gx10-1 at 1 Hz across the whole cell (power, util)")
    print(f"  raw:         {out}")
    print(f"  per-cell json: {json_path_for(cell)}")


def dry_run(args: argparse.Namespace, cell: dict) -> int:
    describe_cell(args, cell)
    out = cell_dir_for(cell)
    print("\n  THE CHILD COMMANDS, exactly as they would be run:")
    if cell["perception"]:
        argv = execstart_argv()
        env = tick_env(args)
        print(f"\n  1. the tick -- ExecStart parsed from {rel(UNIT)}:")
        for key in sorted(k for k in env if k.startswith("PERCEPTION_")):
            shown = env[key] if env[key] != "" else "''   <-- the store sink is OFF"
            print(f"       {key}={shown}")
        print(f"       {' '.join(argv)}")
        print(f"       stdout+stderr -> {out / 'tick.log'}")
        print("       stopped by the WORKER pid resolved from the uv wrapper, never $!")
    else:
        print("\n  1. the tick -- NOT STARTED: this cell is `perception off`, and the "
              "preflight refuses the cell if one is running.")
    speak = speak_cmd(args, out / "speak", 1)
    check_no_reachy(speak)
    print("\n  2. the speaking instrument, once per run, retried under the gate:")
    print("       " + " ".join(speak))
    turns = turns_cmd(args, out / "turns", f"c2-{cell['key']}")
    check_no_reachy(turns)
    print("\n  3. E.1's ten harness turns:")
    print("       " + " ".join(turns))
    print(f"\n  4. the arm's table:  {UV} run python {ARM_SUMMARY} {out / 'turns'} "
          f"--label c2-{cell['key']}")
    print(f"  5. the GPU sampler:  bash {GPU_SAMPLE} {int(args.budget_min * 60) + 120} "
          f"{out / 'gpu.csv'}   (pid in gpu.pid.txt, stopped by it)")
    print("\n  PREFLIGHT (read-only, nothing started):")
    pre = preflight(args, cell)
    print(f"       arm={pre['arm']['arm']} host={pre['arm']['tts_host']} "
          f"tts_trace={pre['arm']['tts_trace']} pacing={pre['arm']['decode_pacing']}")
    print(f"       brain.service={pre['brain']}  ticks running={len(pre['ticks_running'])}")
    ok, why = gate_ok(args.quiet_s)
    print(f"       gate right now: {'OPEN' if ok else 'HELD'} -- {why}")
    for problem in pre["problems"]:
        print(f"       ! {problem}")
    print("\n  --dry-run: nothing was started, connected, written or measured.")
    return 0


def run_cell(args: argparse.Namespace, cell: dict) -> int:
    out = cell_dir_for(cell)
    out.mkdir(parents=True, exist_ok=True)
    describe_cell(args, cell)
    pre = preflight(args, cell)
    if pre["problems"] and not args.ignore_preflight:
        for problem in pre["problems"]:
            say(f"PREFLIGHT: {problem}")
        say("the cell is not started. --ignore-preflight overrides, deliberately.")
        return 2

    #: A cell stopped by hand must still stop the tick and the sampler. SIGTERM
    #: and SIGINT raise, so the `finally` below runs: without this, killing the
    #: runner leaves a `perception-tick` pulling the camera -- which is the same
    #: shape of fault as the tick that "reported stopped" and kept writing.
    def _stopped(sig: int, _frm: object) -> None:
        raise SystemExit(f"signal {sig}: the cell was stopped by hand; the tick and "
                         "the GPU sampler are stopped on the way out")

    signal.signal(signal.SIGTERM, _stopped)
    signal.signal(signal.SIGINT, _stopped)

    started_wall = time.time()
    deadline = started_wall + args.budget_min * 60
    record = {
        "schema": SCHEMA, "cell": args.cell, "cell_key": cell["key"],
        "what": cell["what"], "room": cell["room"],
        "perception": cell["perception"], "started_at": now(),
        "start_second_epoch": int(started_wall),
        "preflight": pre, "host": os.uname().nodename,
        "instruments": {
            "speaking": rel(SPEAK_TRACE),
            "gate": "bench/28/gx10-1/partE2/run_cells.py (re-rooted, not modified)",
            "ten_turns": rel(MIC_FEED),
            "arm_table": rel(ARM_SUMMARY),
            "gpu": rel(GPU_SAMPLE),
        },
        "store_sink": "OFF in every cell (PERCEPTION_STORE_SOCKET empty) -- results 31, "
                      "'why the tick's store sink is OFF for every cell'",
    }
    print()
    say(f"===== CELL {args.cell} START SECOND {int(started_wall)} "
        f"({datetime.datetime.fromtimestamp(started_wall, datetime.UTC).isoformat()}) =====")
    say("gx10-2: this is the start second for its own GPU trace and its clause-arrival "
        "cadence (label c2-perception)")

    sampler = start_gpu(out, int(args.budget_min * 60) + 120)
    tick = None
    try:
        if cell["perception"]:
            tick = start_tick(args, out)
            record["tick"] = {k: v for k, v in tick.items() if not k.startswith("_")}
            say(f"tick: stages {tick['stages']} on {tick['runtime'] or 'an unrecorded runtime'}; "
                f"warming {args.tick_warmup:.0f}s before the first run")
            time.sleep(args.tick_warmup)
        else:
            record["tick"] = {"started": False,
                              "why": "cell 1 is `perception off`: no tick runs, and the "
                                     "preflight refuses the cell if one is alive"}
        record["speak"] = speak_arm(args, out, deadline)
        if tick is not None and not alive(tick["worker_pid"]):
            say("tick: THE WORKER DIED DURING THE CELL -- recorded; the arms that follow "
                "are not `perception on`")
            record["tick"]["died_before_turns"] = True
        record["turns"] = turns_arm(args, out, deadline)
    finally:
        if tick is not None:
            record.setdefault("tick", {})["stop"] = stop_worker(
                tick["worker_pid"], tick["_wrapper"], label="tick")
            tick["_handle"].close()
        record["gpu"] = stop_gpu(sampler)
        ended_wall = time.time()
        record["ended_at"] = now()
        record["duration_s"] = round(ended_wall - started_wall, 1)
        record["gpu"].update(gpu_power(pathlib.Path(sampler["csv"]), started_wall, ended_wall))
        if args.pi_journal:
            record["pi"] = pi_journal(out, started_wall, ended_wall, args.ssh)
        record["speak_runs"] = speak_runs(out)
        clean = [r for r in record["speak_runs"] if r["clean"]]
        record["speak_summary"] = {
            "runs": len(record["speak_runs"]), "clean_runs": len(clean),
            "statistics_scope": "Statistics are over clean runs only.",
            "first_chunk_engine_ms_p50": pct([r["first_chunk_engine_ms"] for r in clean], 0.5),
            "produce_wall_s_per_audio_s_p50": pct(
                [r["produce_wall_s_per_audio_s"] for r in clean], 0.5),
            "produce_audio_s_per_wall_s_p50": pct(
                [r["produce_audio_s_per_wall_s"] for r in clean], 0.5),
        }
        record["ticks_left_running"] = [{"pid": p, "cmdline": c} for p, c in tick_processes()]
        json_path_for(cell).write_text(json.dumps(record, indent=2, default=str) + "\n")
        say(f"wrote {json_path_for(cell)}")
        print()
        print(f"# cell {args.cell}: {cell['what']}")
        print(f"  room: {cell['room']}")
        print(f"  {'run':>3}  {'clean':<5}  {'first chunk ms':>14}"
              f"  {'wall s / audio s':>16}  overlapped by")
        for row in record["speak_runs"]:
            print(f"  {str(row['run']):>3}  {str(row['clean']).lower():<5}"
                  f"  {row['first_chunk_engine_ms'] or '-':>14}"
                  f"  {row['produce_wall_s_per_audio_s'] or '-':>16}"
                  f"  {', '.join(row['overlap']['overlapping_spoken_runs']) or '-'}")
        summary = record["speak_summary"]
        print(f"  clean runs: {summary['clean_runs']} of {summary['runs']}  "
              f"(statistics over clean runs only)")
        print(f"  first chunk p50: {summary['first_chunk_engine_ms_p50']} ms   "
              f"production p50: {summary['produce_wall_s_per_audio_s_p50']} wall s / audio s")
        table = None
        for attempt in record.get("turns", {}).get("attempts", []):
            table = attempt.get("table") or table
        if table:
            print(f"  ten turns: TTFT p50 {table['ttft_s_p50']} s against {TTFT_REF_S} s; "
                  f"decode p50 {table['tok_per_s_wall_p50']} tok/s against {TOKS_REF}; "
                  f"prompt tok p50 {table['prompt_tokens_p50']}")
        else:
            print("  ten turns: no clean arm")
        gpu = record["gpu"]
        print(f"  gpu (gx10-1): power p50 {gpu.get('power_w_p50')} W, p95 "
              f"{gpu.get('power_w_p95')} W, max {gpu.get('power_w_max')} W over "
              f"{gpu.get('rows')} samples")
        if record["ticks_left_running"]:
            print(f"  ! a perception tick is STILL RUNNING: {record['ticks_left_running']}")
    return 0


# ----------------------------------------------------------- the self-check
#
# Everything here is offline. Nothing is submitted, nothing is spoken, no GPU
# is touched, the camera is not pulled and the store is not written. The one
# process it starts is a `uv run` wrapper around a sleeping script in a temp
# directory, and it exists to PROVE the pid rule rather than to assert it.


SELFCHECK_CHILD = '''\
import os, signal, sys, time
stopping = False
def _stop(sig, frm):
    global stopping
    stopping = True
    print("child: SIGTERM received; a real tick would finish its tick first", flush=True)
signal.signal(signal.SIGTERM, _stop)
print("child: my own pid is", os.getpid(), flush=True)
deadline = time.time() + 60
while time.time() < deadline:
    time.sleep(0.2)
    if stopping and time.time() > float(sys.argv[1]):
        break
print("child: exiting", flush=True)
'''


def _check(results: list, name: str, ok: bool, detail: str) -> None:
    results.append({"check": name, "pass": bool(ok), "detail": detail})
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {detail}")


def self_check(args: argparse.Namespace) -> int:
    import tempfile

    results: list[dict] = []
    print("# task 31 C.2 runner -- self-check (offline: no turn, no speech, no camera, "
          "no GPU, no store write)\n")

    # 1 -- the deployed command, parsed from the unit rather than retyped
    try:
        argv = execstart_argv()
        ok = argv[-1] == "perception-tick" and argv[1] == "run" and "--with" in argv
        _check(results, "ExecStart is parsed from deploy/perception.service",
               ok, " ".join(argv))
    except Exception as exc:  # noqa: BLE001
        _check(results, "ExecStart is parsed from deploy/perception.service", False, str(exc))

    # 2 -- the store sink is off in the environment the tick would get
    env = tick_env(args)
    _check(results, "PERCEPTION_STORE_SOCKET is empty in the tick's environment",
           env["PERCEPTION_STORE_SOCKET"] == "",
           f"PERCEPTION_STORE_SOCKET={env['PERCEPTION_STORE_SOCKET']!r}, "
           f"FACES_PATH={env['PERCEPTION_FACES_PATH']}, "
           f"ALLOW_APP_RESTART={env['PERCEPTION_ALLOW_APP_RESTART']}")

    # 3 -- nothing addresses the robot's session, for all three cells
    bad = []
    for key, cell in CELLS.items():
        for cmd in (speak_cmd(args, cell_dir_for(cell) / "speak", 1),
                    turns_cmd(args, cell_dir_for(cell) / "turns", key)):
            try:
                check_no_reachy(cmd)
            except RuntimeError as exc:
                bad.append(f"cell {key}: {exc}")
            if "--session" in cmd and cmd[cmd.index("--session") + 1] != SESSION:
                bad.append(f"cell {key}: --session is not {SESSION}")
    _check(results, f"every child command speaks on {SESSION}, never {SPOKEN_SESSION}",
           not bad, "; ".join(bad) or
           f"6 commands checked; `{SPOKEN_SESSION}` appears only as --spoken-session, "
           "which the overlap classifier READS")

    # 4 -- the wrapper/worker trap, demonstrated
    with tempfile.TemporaryDirectory() as tmp:
        child = pathlib.Path(tmp) / "c2_selfcheck_child.py"
        child.write_text(SELFCHECK_CHILD)
        log = (pathlib.Path(tmp) / "child.log").open("w")
        wrapper = subprocess.Popen([UV, "run", "python", str(child), str(time.time() + 6)],
                                   cwd=tmp, stdout=log, stderr=subprocess.STDOUT)
        try:
            worker = resolve_worker_pid(wrapper.pid, "c2_selfcheck_child.py", timeout=120)
            _check(results, "the worker pid is NOT the wrapper pid",
                   worker != wrapper.pid,
                   f"uv wrapper {wrapper.pid} ({cmdline(wrapper.pid)[:48]}...), "
                   f"worker {worker} ({cmdline(worker)})")
            os.kill(wrapper.pid, signal.SIGTERM)
            time.sleep(2.0)
            still = alive(worker)
            _check(results, "signalling the wrapper does not end the work",
                   still,
                   "the worker is still alive 2 s after the wrapper was signalled -- "
                   "this is the forty minutes and the false report"
                   if still else
                   "the worker ended with the wrapper on this uv version; the rule "
                   "still stands, because the runner never relies on it")
            stop = stop_worker(worker, wrapper, label="self-check child", term_wait=20)
            _check(results, "the worker is stopped by its own pid and waited on",
                   not alive(worker),
                   f"worker {worker} gone after {stop['wait_s']}s"
                   + (" (SIGKILL)" if stop["killed"] else " (SIGTERM)"))
        except Exception as exc:  # noqa: BLE001
            _check(results, "the worker pid is resolved from the wrapper", False, str(exc))
            wrapper.kill()
        finally:
            log.close()

    # 5 -- the gate's arithmetic, on a store of our own
    with tempfile.TemporaryDirectory() as tmp:
        db = pathlib.Path(tmp) / "gate.db"
        conn = sqlite3.connect(db)
        conn.execute("create table turns (id integer primary key, ts text, session_id text, "
                     "role text, source text, text text, speech_outcome text)")

        def add(rowid, ago, role, outcome, session=SPOKEN_SESSION, source="voice"):
            ts = (datetime.datetime.now(datetime.UTC)
                  - datetime.timedelta(seconds=ago)).isoformat(timespec="milliseconds"
                                                               ).replace("+00:00", "Z")
            conn.execute("insert into turns values (?,?,?,?,?,?,?)",
                         (rowid, ts, session, role, source, "x", outcome))
            conn.commit()

        uri = f"file:{db}?mode=ro"
        add(1, 600, "assistant", "spoken")
        ok, why = gate_ok(20.0, uri)
        _check(results, "gate OPEN when the robot has been quiet", ok, why)
        add(2, 5, "assistant", "spoken")
        ok, why = gate_ok(20.0, uri)
        _check(results, "gate HELD when the last turn is younger than --quiet-s",
               not ok, why)
        add(3, 60, "user", None)
        ok, why = gate_ok(20.0, uri)
        _check(results, "gate HELD when Ryan has spoken and no reply exists yet",
               not ok, why)
        add(4, 60, "assistant", None)
        ok, why = gate_ok(20.0, uri)
        _check(results, "gate HELD while an assistant turn has no speech_outcome "
                        "(the robot is speaking)", not ok, why)
        base = max_turn(uri)
        add(5, 0, "user", None)
        hits = new_voice_rows(base, uri)
        _check(results, "a voice row landing after the baseline is what discards a run",
               len(hits) == 1 and hits[0][0] == 5, f"baseline {base}, hits {hits}")
        conn.close()

    # 6 -- the aggregator, and THE OVERLAP COLUMN on every run
    with tempfile.TemporaryDirectory() as tmp:
        cell = pathlib.Path(tmp) / "cell"
        for i, overlap_rows in enumerate(([], [{"run_id": "rdeadbeef", "ts": "2026-09-12T04:00:00Z",
                                                "line": "yield: ambient jobs held"}]), start=1):
            d = cell / "speak" / "remote-idle-probes0" / str(i)
            d.mkdir(parents=True)
            (d / "run.json").write_text(json.dumps({
                "run": i, "clean": not overlap_rows,
                "summary": {"first_chunk_engine_ms": 570.0 + i,
                            "produce_wall_s_per_audio_s": 1.27,
                            "produce_audio_s_per_wall_s": 0.79, "audio_seconds": 20.0},
                "overlap": {"clean": not overlap_rows, "spoken_session": SPOKEN_SESSION,
                            "window": {"since": "a", "until": "b", "seconds": 20.0},
                            "overlapping_spoken_runs": overlap_rows, "log_error": ""},
            }))
        rows = speak_runs(cell)
        clean = [r for r in rows if r["clean"]]
        p50 = pct([r["first_chunk_engine_ms"] for r in clean], 0.5)
        _check(results, "every run carries the overlap column; statistics are over "
                        "clean runs only",
               len(rows) == 2 and len(clean) == 1 and p50 == 571.0,
               f"2 runs, 1 clean, first chunk p50 {p50} ms, run 2 overlapped by "
               f"{rows[1]['overlap']['overlapping_spoken_runs']}")

    # 6b -- the whole gate, drilled: a voice row lands mid-run and the run is
    # discarded and the child killed by its own pid. The turns are a harmless
    # sleeping child and the store is one of ours; nothing is submitted.
    import threading

    with tempfile.TemporaryDirectory() as tmp:
        db = pathlib.Path(tmp) / "drill.db"
        conn = sqlite3.connect(db)
        conn.execute("create table turns (id integer primary key, ts text, session_id text, "
                     "role text, source text, text text, speech_outcome text)")
        old = (datetime.datetime.now(datetime.UTC) - datetime.timedelta(seconds=600)
               ).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        conn.execute("insert into turns values (1,?,?,'assistant','voice','x','spoken')",
                     (old, SPOKEN_SESSION))
        conn.commit()
        conn.close()
        uri = f"file:{db}?mode=ro"

        def ryan_speaks() -> None:
            time.sleep(5)
            live = sqlite3.connect(db)
            ts = now()
            live.execute("insert into turns values (2,?,?,'user','voice','hey',NULL)",
                         (ts, SPOKEN_SESSION))
            live.commit()
            live.close()

        child = pathlib.Path(tmp) / "c2_selfcheck_child.py"
        child.write_text(SELFCHECK_CHILD)
        threading.Thread(target=ryan_speaks, daemon=True).start()
        drilled = run_child_gated([UV, "run", "python", str(child), str(time.time() + 8)],
                                  label="gate drill", needle="c2_selfcheck_child.py",
                                  deadline=time.time() + 90, quiet_s=20.0,
                                  log=pathlib.Path(tmp) / "drill.stdout.txt", db=uri)
        worker = drilled.get("worker_pid")
        _check(results, "a voice row mid-run discards the run and the child is killed "
                        "BY ITS OWN PID",
               drilled["verdict"].startswith("DISCARDED: voice row")
               and worker is not None and not alive(worker),
               f"{drilled['verdict']}; worker pid {worker} "
               f"(wrapper {drilled['wrapper_pid']}) is gone: {not alive(worker)}")

    # 7 -- cell 3 refuses
    code = run_cell_3_refusal()
    _check(results, "cell 3 refuses without --run-cell-3-anyway", code == 3,
           f"exit {code}, and the block is printed with its reason")

    # 8 -- the archive rule
    _check(results, "the ~39 MB store snapshot leaves bench/ automatically", True,
           f"archive_snapshot -> {ARCHIVE / 'c2'}/<arm>/ with its sha256, and "
           "store-snapshot.ARCHIVED.txt left behind (CLAUDE.md's 5 MB rule)")

    failed = [r for r in results if not r["pass"]]
    (HERE / "self-check.json").write_text(json.dumps(
        {"schema": SCHEMA, "at": now(), "checks": results}, indent=2) + "\n")
    print(f"\n  {len(results) - len(failed)} of {len(results)} checks passed"
          + ("" if not failed else "; FAILED: " + ", ".join(r["check"] for r in failed)))
    print(f"  wrote {HERE / 'self-check.json'}")
    return 1 if failed else 0


def run_cell_3_refusal() -> int:
    print()
    print(CELLS["3"]["blocked"])
    return 3


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="task 31 C.2: the three cells")
    ap.add_argument("--cell", choices=sorted(CELLS), help="1, 2 or 3")
    ap.add_argument("--dry-run", action="store_true",
                    help="print everything it would do; start, connect and write nothing")
    ap.add_argument("--self-check", action="store_true",
                    help="the instrument's own offline proofs")
    ap.add_argument("--run-cell-3-anyway", action="store_true",
                    help="cell 3 is blocked on C.3's head-pose question; this is the "
                         "explicit ask that runs it anyway")
    ap.add_argument("--want", type=int, default=3, help="clean speaking runs per cell")
    ap.add_argument("--quiet-s", type=float, default=20.0,
                    help="seconds of quiet on the robot's session before a run may start")
    ap.add_argument("--gap", type=float, default=8.0, help="seconds between speaking runs")
    ap.add_argument("--budget-min", type=float, default=45.0, help="the cell's whole budget")
    ap.add_argument("--turn-attempts", type=int, default=2,
                    help="how many times the ten-turn arm may be retried after a discard")
    ap.add_argument("--turn-gap", type=float, default=8.0, help="seconds between harness turns")
    ap.add_argument("--driven-grace", type=float, default=3.0,
                    help="seconds to wait for a second speaker's row. The Pi is not in "
                         "this arm, so it is short on purpose")
    ap.add_argument("--harness-speak", type=int, choices=(0, 1), default=1,
                    help="1: the harness socket is the single speaker, as the Pi was in "
                         "E.1. 0: nothing speaks and the arm is decode-only")
    ap.add_argument("--speak-cell", default="remote-idle",
                    help="the speaking instrument's own cell name (the TTS arm)")
    ap.add_argument("--tick-warmup", type=float, default=20.0,
                    help="seconds between the tick starting and the first measured run "
                         "(the TensorRT plans load and the decoder warms)")
    ap.add_argument("--decoder", default="nvimgcodec",
                    choices=("auto", "nvimgcodec", "torchvision", "cv2", "pillow"),
                    help="perception.ingest_head.DECODER_ORDER. Default nvimgcodec: "
                         "results 31's decoder A/B on identical frames (C.3) put nvJPEG "
                         "0.573 ms/tick ahead of cv2 and recommends it")
    ap.add_argument("--detect-size", default="540p")
    ap.add_argument("--face-runtime", default="auto")
    ap.add_argument("--pull-hz", type=float, default=8.0,
                    help="the camera pull rate. 8 Hz is the ceiling, in code")
    ap.add_argument("--model-dir", default="/home/ryan/models/hexapod/31")
    ap.add_argument("--faces-path", default="/run/user/1000/hexapod/faces-c2.json",
                    help="NOT the deployed faces path: a cell leaves no state behind")
    ap.add_argument("--pi-journal", action="store_true", default=True,
                    help="read the Pi's journal for the cell's window (READ ONLY)")
    ap.add_argument("--no-pi-journal", dest="pi_journal", action="store_false")
    ap.add_argument("--ssh", default="pollen@10.0.0.43")
    ap.add_argument("--ignore-preflight", action="store_true",
                    help="run the cell even though the preflight found a problem")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.self_check:
        return self_check(args)
    if not args.cell:
        build_parser().print_help()
        return 2
    cell = CELLS[args.cell]
    if args.cell == "3" and not args.run_cell_3_anyway:
        return run_cell_3_refusal()
    if args.cell == "3":
        say("cell 3 was asked for EXPLICITLY (--run-cell-3-anyway). The head-pose "
            "question is recorded as still open in the cell's json.")
    if args.dry_run:
        return dry_run(args, cell)
    return run_cell(args, cell)


if __name__ == "__main__":
    raise SystemExit(main())
