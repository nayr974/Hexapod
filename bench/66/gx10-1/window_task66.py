"""GX1 Task66 live-window supervisor; the corrected GX2 runner is a pinned seam."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import sqlite3
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path("/home/ryan/Repos/Hexapod")
HERE = ROOT / "bench/66/gx10-1"
TASK60 = ROOT / "bench/60/gx10-1"
import sys
sys.path.insert(0, str(TASK60))
from run import CURRENT, DB, error, gate, identity, memory_margin, memory_snapshot, onset, serve, utc  # noqa:E402
from window import command, state  # noqa:E402

SERVICE = "hexapod-task66-window.service"
UNITS = ("brain.service", "perception.service")
HOLD_UNITS = ("perception.service",)
CAPS = {"generation_posts": 120, "tokenizer_posts": 32, "tts_requests": 80}
WINDOW_S = 900
REQUEST_S = 60
ENV_FILE = Path.home() / ".config/hexapod/brain.env"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def set_pacing(mode: str) -> None:
    if mode not in ("off", "first_clause_hold"):
        raise ValueError("invalid Task66 pacing mode")
    before = ENV_FILE.read_bytes()
    lines = before.splitlines(keepends=True)
    indexes = [i for i, line in enumerate(lines) if line.startswith(b"BRAIN_DECODE_PACING=")]
    if len(indexes) != 1:
        raise RuntimeError("expected exactly one BRAIN_DECODE_PACING anchor")
    ending = b"\n" if lines[indexes[0]].endswith(b"\n") else b""
    lines[indexes[0]] = b"BRAIN_DECODE_PACING=" + mode.encode() + ending
    st = ENV_FILE.stat()
    fd, name = tempfile.mkstemp(prefix=".brain.env.task66.", dir=ENV_FILE.parent)
    try:
        os.fchmod(fd, st.st_mode & 0o7777); os.fchown(fd, st.st_uid, st.st_gid)
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(b"".join(lines)); stream.flush(); os.fsync(stream.fileno())
        os.close(fd); fd = -1
        os.replace(name, ENV_FILE)
    finally:
        if fd >= 0: os.close(fd)
        if os.path.exists(name): os.unlink(name)


def health_mode(timeout_s: int = 300) -> str:
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        try:
            with urllib.request.urlopen("http://127.0.0.1:18792/health", timeout=2) as response:
                data = json.load(response)
            if data.get("status") == "ok":
                return (data.get("decode_pacing") or {}).get("mode", "")
        except OSError:
            pass
        time.sleep(1)
    raise TimeoutError("brain health did not return within 300 seconds")


def restore(path: Path) -> None:
    if not path.exists(): return
    saved = json.loads(path.read_text()); failures=[]
    if saved.get("pacing_pending") and not saved.get("pacing_committed"):
        try:
            set_pacing("first_clause_hold")
            command(["systemctl","--user","restart","brain.service"],timeout=300)
            if health_mode() != "first_clause_hold": failures.append("pacing rollback readback")
        except Exception as exc: failures.append("pacing rollback: "+type(exc).__name__)
    for unit in reversed(UNITS):
        try:
            if saved["units"][unit] == "active": command(["systemctl","--user","start",unit],timeout=300)
        except Exception as exc: failures.append(unit+": "+type(exc).__name__)
    for unit in UNITS:
        try:
            if state(unit) != saved["units"][unit]: failures.append("restore readback "+unit)
        except Exception as exc: failures.append(unit+": "+type(exc).__name__)
    if failures: raise RuntimeError("; ".join(failures))


def read_progress(path: Path) -> dict:
    if not path.exists():
        return {**{key: 0 for key in CAPS}, "active": [], "session_ids": [],
                "transport_errors": 0}
    data = json.loads(path.read_text())
    for key, cap in CAPS.items():
        value = data.get(key)
        if not isinstance(value, int) or value < 0 or value > cap:
            raise RuntimeError(f"dispatch cap violated: {key}")
    active = data.get("active", [])
    if not isinstance(active, list):
        raise RuntimeError("invalid active request list")
    now = time.time()
    for request in active:
        started = request.get("started_wall")
        if not isinstance(started, (int, float)) or now - started > REQUEST_S:
            raise RuntimeError("whole-request 60 second ceiling")
    if data.get("transport_errors", 0):
        raise RuntimeError("runner reported transport error")
    sessions=data.get("session_ids",[])
    if (not isinstance(sessions,list) or len(sessions)>8 or
            any(not isinstance(x,str) or not x.startswith("task66-") for x in sessions)):
        raise RuntimeError("runner session allowlist invalid")
    return data


def onset_detail() -> dict:
    try:
        data=json.loads(Path("/run/user/1000/hexapod/speech-onset.json").read_text())
        return {key:data.get(key) for key in ("seq","busy","deadline_wall","session_id","run_id")}
    except FileNotFoundError:
        return {"seq":None,"busy":False,"deadline_wall":None,"session_id":None,"run_id":None}


def account(aggregate: dict, current: dict, *, commit: bool = False) -> dict:
    combined={key:aggregate[key]+current[key] for key in CAPS}
    for key,cap in CAPS.items():
        if combined[key] > cap: raise RuntimeError(f"aggregate dispatch cap violated: {key}")
    if commit: aggregate.update(combined)
    return combined


def validate_runner_result(path: Path, phase: str) -> dict:
    result = json.loads((path / "summary.json").read_text())
    required_true = ("actual_private_path", "voice_session", "run_engine", "actual_tts")
    if any(result.get(key) is not True for key in required_true):
        raise RuntimeError("runner did not prove the private production speech path")
    if result.get("simulated_hold") is not False or result.get("phase") != phase:
        raise RuntimeError("runner used a simulated seam or mislabeled phase")
    if result.get("transport_errors", 0):
        raise RuntimeError("runner result contains transport errors")
    return result


def monitor(argv: list[str], out: Path, log: Path, *, boot: dict, since: str,
            latest: int, onset_start: tuple, deadline: float, aggregate: dict,
            expected_pacing: str) -> tuple[dict, dict]:
    out.mkdir(parents=True, exist_ok=False)
    progress = out / "progress.json"
    with log.open("w") as stream:
        child = subprocess.Popen(argv, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT,
            text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        try:
            while child.poll() is None:
                if time.monotonic() >= deadline:
                    raise TimeoutError("Task66 15 minute window ceiling")
                current = read_progress(progress)
                account(aggregate,current)
                memory = memory_snapshot(); memory_margin(memory)
                with (out.parent / "memory.jsonl").open("a") as trace:
                    trace.write(json.dumps(memory) + "\n"); trace.flush()
                if identity() != boot:
                    raise RuntimeError("engine boot identity changed")
                try:
                    with urllib.request.urlopen("http://127.0.0.1:18792/health", timeout=2) as response:
                        live_health=json.load(response)
                    if live_health.get("status") != "ok" or (live_health.get("decode_pacing") or {}).get("mode") != expected_pacing:
                        raise RuntimeError("brain health/pacing changed")
                except OSError as exc:
                    raise RuntimeError("brain health transport error") from exc
                live_onset=onset_detail()
                if live_onset["seq"] != onset_start[0] or live_onset["busy"]:
                    if live_onset.get("session_id") not in set(current["session_ids"]):
                        raise RuntimeError("foreign production onset changed")
                if any(state(unit) != "inactive" for unit in HOLD_UNITS):
                    raise RuntimeError("held producer restarted")
                with sqlite3.connect(DB, uri=True, timeout=1) as database:
                    allowed=set(current["session_ids"])
                    active=database.execute(CURRENT).fetchall()
                    if any(database.execute("SELECT session_id FROM runs WHERE id=?",(row[0],)).fetchone()[0]
                           not in allowed for row in active):
                        raise RuntimeError("foreign production run active")
                    transitions=database.execute("SELECT session_id FROM runs WHERE id>?",(latest,)).fetchall()
                    if any(row[0] not in allowed for row in transitions):
                        raise RuntimeError("foreign production run transition")
                    errors = sum(error(row[0]) for row in database.execute(
                        "SELECT error FROM runs WHERE state='ERROR' AND ts>=?", (since,)))
                    if errors:
                        raise RuntimeError("new engine error")
                time.sleep(1)
            if child.returncode:
                raise RuntimeError(f"runner exit {child.returncode}")
            current=read_progress(progress)
            account(aggregate,current,commit=True)
            return validate_runner_result(out, argv[argv.index("--phase") + 1]), aggregate
        finally:
            if child.poll() is None:
                child.terminate()
                try: child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill(); child.wait(timeout=10)
            if child.poll() is None:
                raise RuntimeError("runner child not reaped")


def plan() -> dict:
    return {"service": SERVICE, "private_production_path_required": True,
            "caps": CAPS, "window_s": WINDOW_S, "whole_request_s": REQUEST_S,
            "hold_units": HOLD_UNITS, "restore": "finally plus independent ExecStopPost",
            "runner_contract": "--phase qualify|post-change --out DIR --progress DIR/progress.json",
            "runner_status": "BLOCKED until corrected GX2 artifact and SHA are supplied"}


def execute(args) -> None:
    assert SERVICE in Path("/proc/self/cgroup").read_text() and os.environ.get("INVOCATION_ID")
    assert args.expected_head and command(["git", "rev-parse", "HEAD"], cwd=ROOT).stdout.strip() == args.expected_head
    assert args.runner.is_file() and sha(args.runner) == args.expected_runner_sha
    assert not command(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT).stdout
    assert not command(["git", "status", "--porcelain", "--untracked-files=all",
                        "--", "brain", "tests", "deploy"], cwd=ROOT).stdout
    assert state("hexapod-d9d10-policy.service") not in ("active", "activating")
    units = {unit: state(unit) for unit in UNITS}; assert all(v == "active" for v in units.values())
    readback = {}
    for unit in UNITS:
        assert (Path.home()/".config/systemd/user"/unit).read_bytes() == (ROOT/"deploy"/unit).read_bytes()
        readback[unit] = command(["systemctl", "--user", "show", unit,
            "-p", "FragmentPath", "-p", "DropInPaths", "-p", "ExecStart",
            "-p", "KillMode", "-p", "TimeoutStopUSec"]).stdout
        assert "DropInPaths=\n" in readback[unit]
    boot = identity(); since = serve(boot); initial = gate(since); assert initial["passed"]
    onset_start = onset(); assert onset_start[0] is not None and not onset_start[1]
    args.window.mkdir(parents=True, exist_ok=False)
    receipt = args.window/"original-units.json"
    receipt.write_text(json.dumps({"utc": utc(), "units": units, "readback": readback,
        "engine": boot, "gate": initial, "onset": onset_start, "head": args.expected_head,
        "runner": str(args.runner), "runner_sha256": args.expected_runner_sha}, indent=2)+"\n")
    deadline = time.monotonic() + WINDOW_S
    def interrupted(signum, _frame): raise RuntimeError(f"Task66 supervisor signal {signum}")
    signal.signal(signal.SIGTERM, interrupted); signal.signal(signal.SIGINT, interrupted)
    try:
        for unit in HOLD_UNITS:
            command(["systemctl", "--user", "stop", unit], timeout=300); assert state(unit) == "inactive"
        held_onset = onset()
        if held_onset != onset_start: raise RuntimeError("unexpected production onset transition")
        held = gate(since); assert held["passed"]
        base = [str(ROOT/".venv/bin/python"), str(args.runner)]
        aggregate={key:0 for key in CAPS}
        qualified, aggregate = monitor([*base, "--phase", "qualify", "--out", str(args.window/"qualify"),
            "--progress", str(args.window/"qualify/progress.json")], args.window/"qualify",
            args.window/"qualify.log", boot=boot, since=since, latest=held["latest"],
            onset_start=held_onset, deadline=deadline, aggregate=aggregate,
            expected_pacing="first_clause_hold")
        if qualified.get("qualification_pass") is not True:
            raise RuntimeError("actual-audio qualification did not pass; pacing unchanged")
        saved=json.loads(receipt.read_text()); saved["pacing_pending"]=True
        saved["pacing_committed"]=False; receipt.write_text(json.dumps(saved,indent=2)+"\n")
        set_pacing("off")
        command(["systemctl","--user","restart","brain.service"],timeout=300)
        if health_mode() != "off": raise RuntimeError("continuous pacing readback failed")
        post_onset=onset()
        if post_onset[0] is None or post_onset[1]: raise RuntimeError("post-change onset writer unavailable/busy")
        post_gate=gate(since); assert post_gate["passed"]
        changed, aggregate = monitor([*base, "--phase", "post-change", "--out", str(args.window/"post-change"),
            "--progress", str(args.window/"post-change/progress.json")], args.window/"post-change",
            args.window/"post-change.log", boot=boot, since=since, latest=post_gate["latest"],
            onset_start=post_onset, deadline=deadline, aggregate=aggregate,
            expected_pacing="off")
        if changed.get("post_change_pass") is not True or changed.get("effective_pacing") != "off":
            raise RuntimeError("post-change qualification/readback failed")
        saved=json.loads(receipt.read_text()); saved["pacing_committed"]=True
        receipt.write_text(json.dumps(saved,indent=2)+"\n")
        (args.window/"completed.json").write_text(json.dumps({"status":"completed","utc":utc(),
            "dispatch_totals":aggregate,"qualify":qualified,"post_change":changed},indent=2)+"\n")
    finally:
        restore(receipt)


def main() -> None:
    p=argparse.ArgumentParser(); p.add_argument("--execute",action="store_true")
    p.add_argument("--restore",action="store_true"); p.add_argument("--expected-head")
    p.add_argument("--runner",type=Path); p.add_argument("--expected-runner-sha")
    p.add_argument("--window",type=Path,required=True); a=p.parse_args()
    if a.restore: restore(a.window/"original-units.json")
    elif a.execute:
        assert a.runner and a.expected_runner_sha; execute(a)
    else: print(json.dumps(plan(),indent=2))

if __name__ == "__main__": main()
