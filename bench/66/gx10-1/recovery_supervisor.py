"""Supervised restart of the unchanged qualified Task64 engine.

The live entry is intentionally dormant unless ``--execute`` is supplied and
the process belongs to the named systemd user service.  The service's
ExecStopPost invokes ``--restore`` against the receipt written before either
producer is stopped.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import signal
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path("/home/ryan/Repos/Hexapod")
HERE = ROOT / "bench/66/gx10-1"
PLAN = ROOT / "bench/model-performance-d9d10/gx10-1/qualification-20260922T0630Z/plan.json"
RECEIPT = ROOT / "bench/model-performance-d9d10/gx10-1/qualification-20260922T0630Z/candidate-reviewed.json"
TOOL = ROOT / "deploy/model-performance-d9d10"
UNITS = ("brain.service", "perception.service")
SERVICE = "hexapod-d9d10-policy.service"
EXPECTED_IMAGE = "sha256:d464f3b466fa9c45ddbff8a812e80564503b6879a9fd95c1a47514f3f0df5a4a"
EXPECTED_CANDIDATE = "7908ecbe0d0a4f2c7c8dfc4282b9711f6f830a2a51228571abe0b53147a43762"
EXPECTED_SOURCE = "654c40bdb5f6dd08c98ee9ccc7ea47a26829d29e91898c0de1d67a84eadfb176"
EXPECTED_HASHES = {
    "boot_actor.py": "8ea67705103716e4c206c850a2e043be11ad573d0b4aeffb4dde9429bd2bd44a",
    "live_plan.py": "ac565a8e6577b035e194e8a9a2081d3d6ef0f347ae4b3dc5edd0086802687f1e",
    "plan.json": "843cf5c1ec85417ab9767b5ade528941c92a634e17ecb029fa4eacad39a6407c",
    "candidate-reviewed.json": "36ff741db902770232da5ce4b4bed5e00ab80d75dd3a1c6ec83dbd946ae9a804",
}
DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
ONSET = Path("/run/user/1000/hexapod/speech-onset.json")
CURRENT = "WITH latest AS (SELECT run_id,max(id) id FROM runs GROUP BY run_id) SELECT r.id,r.state FROM runs r JOIN latest l ON r.id=l.id WHERE r.state IN ('PENDING','STREAMING')"


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sys.path.insert(0, str(TOOL))
lp = load("task66_live_plan", TOOL / "live_plan.py")
actor = load("task66_boot_actor", TOOL / "boot_actor.py")


def command(argv: list[str], *, timeout: int = 40, cwd: Path | None = None):
    return subprocess.run(argv, cwd=cwd, text=True, capture_output=True,
                          check=True, timeout=timeout)


def state(unit: str) -> str:
    result=subprocess.run(["systemctl", "--user", "show", unit,
        "-p", "ActiveState", "--value"],text=True,capture_output=True,timeout=40)
    return result.stdout.strip() or "not-found"


def restore(path: Path) -> None:
    if not path.exists():
        return
    saved = json.loads(path.read_text())
    failures: list[str] = []
    for unit in reversed(UNITS):
        try:
            if saved["units"][unit] == "active":
                command(["systemctl", "--user", "start", unit], timeout=300)
        except Exception as exc:
            failures.append(f"{unit}: {type(exc).__name__}")
    for unit in UNITS:
        try:
            if state(unit) != saved["units"][unit]:
                failures.append(f"restore readback {unit}")
        except Exception as exc:
            failures.append(f"{unit}: {type(exc).__name__}")
    if failures:
        raise RuntimeError("; ".join(failures))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def json_url(url: str, *, body: dict | None = None, timeout: int = 5) -> dict:
    data=None if body is None else json.dumps(body).encode()
    request=urllib.request.Request(url,data=data,
        headers={"Content-Type":"application/json"} if data is not None else {},
        method="POST" if data is not None else "GET")
    with urllib.request.urlopen(request,timeout=timeout) as response:
        assert response.status == 200
        return json.load(response)


def post_restore_verify(record: Path, docker, host) -> None:
    brain=json_url("http://127.0.0.1:18792/health")
    assert brain.get("status")=="ok"
    assert (brain.get("decode_pacing") or {}).get("mode")=="first_clause_hold"
    voice=brain.get("voice") or {}; mic=voice.get("mic_ingest") or {}
    assert voice.get("enabled") is True and mic.get("open_mics",0)>=1
    stt=json_url("http://192.168.200.2:18801/health")
    tts=json_url("http://192.168.200.2:8013/health")
    assert stt.get("status")=="ok" and tts.get("status")=="ok"
    sockets=command(["ss","-Htn","state","established"]).stdout.splitlines()
    peers=[line.split()[3] for line in sockets if len(line.split())>=4]
    assert any(peer.endswith(":18792") and peer.startswith("10.0.0.42:") for peer in peers)
    assert any(peer.endswith(":18800") and peer.startswith("10.0.0.42:") for peer in peers)
    reply=json_url("http://127.0.0.1:18300/v1/chat/completions",body={
        "model":"qwen3.8-flash-next","messages":[{"role":"user","content":"Reply with one word: READY"}],
        "max_tokens":8,"temperature":0},timeout=60)
    choices=reply.get("choices") or []; content=((choices[0].get("message") or {}).get("content") if choices else None)
    assert isinstance(content,str) and content.strip()
    samples=[]; brain_checks=remote_checks=head_checks=0
    for index in range(600):
        current=docker.container(EXPECTED_CANDIDATE)
        assert current["State"]["Running"] and current["RestartCount"]==0
        assert current["HostConfig"]["RestartPolicy"]=={"Name":"unless-stopped","MaximumRetryCount":0}
        assert host.active()
        fields={line.split(":")[0]:int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()}
        assert fields["MemAvailable"]>=6*1024**2
        samples.append({"available_kib":fields["MemAvailable"],"free_kib":fields["MemFree"]})
        if index % 10 == 0:
            current_brain=json_url("http://127.0.0.1:18792/health")
            assert current_brain.get("status")=="ok"
            assert (current_brain.get("decode_pacing") or {}).get("mode")=="first_clause_hold"
            brain_checks+=1
        if index % 60 == 0:
            assert json_url("http://192.168.200.2:18801/health").get("status")=="ok"
            assert json_url("http://192.168.200.2:8013/health").get("status")=="ok"
            remote_checks+=1
            live_sockets=command(["ss","-Htn","state","established"]).stdout
            assert "10.0.0.42:18792" in live_sockets and "10.0.0.42:18800" in live_sockets
            head_checks+=1
        time.sleep(1)
    (record/"recovery-verified.json").write_text(json.dumps({
        "verified":True,"engine_id":EXPECTED_CANDIDATE,"image":EXPECTED_IMAGE,
        "pacing":"first_clause_hold","private_model_response":{"nonempty":True,"chars":len(content),
            "finish_reason":choices[0].get("finish_reason")},
        "brain":"ok","voice":True,"stt":stt.get("status"),"tts":tts.get("status"),
        "head_links":{"18792":True,"18800":True},"watchdog_samples":len(samples),
        "brain_health_checks":brain_checks,"remote_health_checks":remote_checks,
        "head_link_checks":head_checks,
        "memory_first":samples[0],"memory_last":samples[-1]},indent=2)+"\n")


def plan_record() -> dict:
    plan = json.loads(PLAN.read_text())
    receipt = json.loads(RECEIPT.read_text())
    return {
        "service": SERVICE,
        "candidate": EXPECTED_CANDIDATE,
        "source": EXPECTED_SOURCE,
        "image": EXPECTED_IMAGE,
        "plan_sha256": lp.digest(plan),
        "receipt_plan_sha256": receipt["plan_sha256"],
        "pre_boot_policy_transition": "stopped unless-stopped -> stopped no",
        "ready_policy": "unless-stopped",
        "watchdog": {"min_available_gib": 6, "min_free_gib": 2,
                     "free_gate_gib": 10, "samples": 5, "grace_s": 30},
        "runtime_max_s": 2100,
        "memory_max_mib": 256,
        "timeout_stop_s": 300,
        "restore": "finally and independent ExecStopPost",
    }


def preflight(expected_head: str, record: Path) -> tuple[dict, dict, dict]:
    assert SERVICE in Path("/proc/self/cgroup").read_text()
    assert os.environ.get("INVOCATION_ID")
    assert command(["git", "rev-parse", "HEAD"], cwd=ROOT).stdout.strip() == expected_head
    assert not command(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT).stdout
    assert not command(["git", "status", "--porcelain", "--untracked-files=all",
                        "--", "brain", "tests", "deploy"], cwd=ROOT).stdout
    for writer in ("hexapod-task61-c.service", "hexapod-task66-window.service"):
        assert state(writer) not in ("active", "activating")
    active_units=command(["systemctl","--user","list-units","--type=service",
        "--state=active","--no-legend","--plain"]).stdout.splitlines()
    active_names={line.split()[0] for line in active_units if line.split()}
    assert not {name for name in active_names if name.startswith("hexapod-task")}, "benchmark writer active"
    watch=subprocess.run(["systemctl","--user","is-active","hexapod-memwatch-qwen38-flash.service"],
        text=True,capture_output=True,timeout=10)
    assert watch.stdout.strip() != "active", "old memory watchdog still active"
    listeners=command(["ss","-Hltn"]).stdout.splitlines()
    assert not any(line.split()[3].endswith(":18300") for line in listeners if len(line.split())>=4)
    memory={line.split(":")[0]:int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()}
    assert memory["MemAvailable"]>=100*1024**2, "below qualified 100 GiB boot gate"
    for path, expected in ((TOOL/"boot_actor.py", EXPECTED_HASHES["boot_actor.py"]),
                           (TOOL/"live_plan.py", EXPECTED_HASHES["live_plan.py"]),
                           (PLAN, EXPECTED_HASHES["plan.json"]),
                           (RECEIPT, EXPECTED_HASHES["candidate-reviewed.json"])):
        assert sha(path) == expected, f"qualified source drift: {path.name}"
    with sqlite3.connect(DB, uri=True, timeout=1) as database:
        current = database.execute(CURRENT).fetchall()
    assert not current, "production run active before recovery"
    onset = json.loads(ONSET.read_text())
    assert not (onset.get("busy") and onset.get("deadline_wall", 0) > time.time()), "speech onset busy"
    with urllib.request.urlopen("http://127.0.0.1:18792/health", timeout=3) as response:
        health = json.load(response)
    assert health.get("status") == "ok"
    assert (health.get("decode_pacing") or {}).get("mode") == "first_clause_hold"
    units = {unit: state(unit) for unit in UNITS}
    assert all(value == "active" for value in units.values())
    readback = {}
    for unit in UNITS:
        installed = Path.home() / ".config/systemd/user" / unit
        assert installed.read_bytes() == (ROOT / "deploy" / unit).read_bytes()
        readback[unit] = command(["systemctl", "--user", "show", unit,
            "-p", "FragmentPath", "-p", "DropInPaths", "-p", "ExecStart",
            "-p", "KillMode", "-p", "TimeoutStopUSec"]).stdout
        assert "DropInPaths=\n" in readback[unit]
    assert "argv[]=/home/ryan/.local/bin/uv run brain" in readback["brain.service"]
    assert "KillMode=control-group" in readback["brain.service"] and "TimeoutStopUSec=10s" in readback["brain.service"]
    assert "perception-tick" in readback["perception.service"]
    assert "KillMode=control-group" in readback["perception.service"] and "TimeoutStopUSec=15s" in readback["perception.service"]
    plan = json.loads(PLAN.read_text())
    receipt = json.loads(RECEIPT.read_text())
    assert lp.digest(plan) == receipt["plan_sha256"]
    assert plan["source_id"] == EXPECTED_SOURCE
    assert receipt["candidate_id"] == EXPECTED_CANDIDATE
    docker = lp.Docker()
    source = lp.recheck(docker, plan, socket.gethostname())
    candidate = docker.container(EXPECTED_CANDIDATE)
    assert source["Id"] == EXPECTED_SOURCE and not source["State"]["Running"]
    assert candidate["Id"] == EXPECTED_CANDIDATE and not candidate["State"]["Running"]
    assert candidate["Image"] == source["Image"] == EXPECTED_IMAGE
    assert candidate["RestartCount"] == 0 and not candidate["State"]["OOMKilled"]
    assert candidate["HostConfig"]["RestartPolicy"] == {
        "Name": "unless-stopped", "MaximumRetryCount": 0}
    normalized = json.loads(json.dumps(candidate))
    normalized["HostConfig"]["RestartPolicy"] = {"Name": "no", "MaximumRetryCount": 0}
    lp.compare_candidate(source, normalized, plan)
    record.mkdir(parents=True, exist_ok=False)
    restore_receipt = record / "original-units.json"
    restore_receipt.write_text(json.dumps({"units": units, "readback": readback,
        "head": expected_head, "plan": plan_record(),
        "health": {"status": health.get("status"), "decode_pacing": health.get("decode_pacing")},
        "onset": {"seq": onset.get("seq"), "busy": False},
        "hashes": EXPECTED_HASHES}, indent=2) + "\n")
    return plan, receipt, {"units": units, "path": restore_receipt}


def execute(expected_head: str, record: Path) -> None:
    plan, receipt, saved = preflight(expected_head, record)
    def interrupted(signum, _frame):
        raise RuntimeError(f"recovery supervisor signal {signum}")
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    try:
        for unit in UNITS:
            command(["systemctl", "--user", "stop", unit], timeout=300)
            assert state(unit) == "inactive"
        docker = lp.Docker()
        docker.call("POST", f"/containers/{EXPECTED_CANDIDATE}/update", {
            "RestartPolicy": {"Name": "no", "MaximumRetryCount": 0}})
        assert docker.container(EXPECTED_CANDIDATE)["HostConfig"]["RestartPolicy"] == {
            "Name": "no", "MaximumRetryCount": 0}
        host=actor.Host()
        actor.boot(docker, host, plan, receipt, socket.gethostname(),
                   str(record), ceiling=1200)
        restore(saved["path"])
        post_restore_verify(record,docker,host)
    finally:
        restore(saved["path"])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--restore", action="store_true")
    parser.add_argument("--expected-head")
    parser.add_argument("--record", type=Path, required=True)
    args = parser.parse_args()
    receipt = args.record / "original-units.json"
    if args.restore:
        restore(receipt)
    elif args.execute:
        assert args.expected_head
        execute(args.expected_head, args.record)
    else:
        print(json.dumps(plan_record(), indent=2))


if __name__ == "__main__":
    main()
