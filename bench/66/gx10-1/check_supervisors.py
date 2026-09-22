"""Bounded offline positive/negative checks for the GX1 Task66 supervisors."""
from __future__ import annotations

import importlib.util
import json
import os
import stat
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


window = load("task66_window_check", "window_task66.py")
recovery = load("task66_recovery_check", "recovery_supervisor.py")
passed=[]


with tempfile.TemporaryDirectory(prefix="task66-check-") as raw:
    tmp=Path(raw)
    progress=tmp/"progress.json"
    progress.write_text(json.dumps({"generation_posts":60,"tokenizer_posts":16,
        "tts_requests":40,"transport_errors":0,"active":[]}))
    assert window.read_progress(progress)["tts_requests"] == 40
    passed.append("valid progress accepted")
    progress.write_text(json.dumps({"generation_posts":121,"tokenizer_posts":0,
        "tts_requests":0,"transport_errors":0,"active":[]}))
    try: window.read_progress(progress); raise AssertionError("generation cap accepted")
    except RuntimeError as exc: assert "dispatch cap" in str(exc)
    progress.write_text(json.dumps({"generation_posts":0,"tokenizer_posts":0,
        "tts_requests":0,"transport_errors":0,
        "active":[{"started_wall":time.time()-61}]}))
    try: window.read_progress(progress); raise AssertionError("request timeout accepted")
    except RuntimeError as exc: assert "60 second" in str(exc)
    progress.write_text(json.dumps({"generation_posts":0,"tokenizer_posts":0,
        "tts_requests":0,"transport_errors":1,"active":[]}))
    try: window.read_progress(progress); raise AssertionError("transport error accepted")
    except RuntimeError as exc: assert "transport error" in str(exc)
    passed.append("dispatch/request/transport negatives refused")
    aggregate={"generation_posts":70,"tokenizer_posts":20,"tts_requests":45}
    try:
        window.account(aggregate,{"generation_posts":51,"tokenizer_posts":0,"tts_requests":0})
        raise AssertionError("cross-phase cap accepted")
    except RuntimeError as exc: assert "aggregate" in str(exc)
    window.account(aggregate,{"generation_posts":50,"tokenizer_posts":12,"tts_requests":35},commit=True)
    assert aggregate==window.CAPS
    passed.append("cross-phase aggregate caps enforced and committed")

    result=tmp/"runner"; result.mkdir()
    good={"phase":"qualify","actual_private_path":True,"voice_session":True,
          "run_engine":True,"actual_tts":True,"simulated_hold":False,
          "transport_errors":0,"qualification_pass":True}
    (result/"summary.json").write_text(json.dumps(good))
    assert window.validate_runner_result(result,"qualify")["qualification_pass"]
    good["simulated_hold"]=True; (result/"summary.json").write_text(json.dumps(good))
    try: window.validate_runner_result(result,"qualify"); raise AssertionError("canned seam accepted")
    except RuntimeError as exc: assert "simulated" in str(exc)
    passed.append("private VoiceSession/RunEngine/TTS proof required; canned seam refused")

    env=tmp/"brain.env"; env.write_bytes(b"A=one\nBRAIN_DECODE_PACING=first_clause_hold\nZ=two\n")
    env.chmod(0o600); old=window.ENV_FILE; window.ENV_FILE=env
    window.set_pacing("off")
    assert env.read_bytes()==b"A=one\nBRAIN_DECODE_PACING=off\nZ=two\n"
    assert stat.S_IMODE(env.stat().st_mode)==0o600
    window.set_pacing("first_clause_hold")
    window.ENV_FILE=old
    passed.append("atomic allowlisted pacing edit preserves other bytes and mode")

    receipt=tmp/"restore.json"; receipt.write_text(json.dumps({
        "units":{"brain.service":"active","perception.service":"active"},
        "pacing_pending":True,"pacing_committed":False}))
    env2=tmp/"brain2.env"; env2.write_bytes(b"BRAIN_DECODE_PACING=off\nX=y\n"); env2.chmod(0o600)
    old_env,old_cmd,old_health,old_state=window.ENV_FILE,window.command,window.health_mode,window.state
    calls=[]; window.ENV_FILE=env2
    window.command=lambda argv,**kw: calls.append(argv)
    window.health_mode=lambda *a,**k:"first_clause_hold"
    window.state=lambda unit:"active"
    window.restore(receipt)
    assert env2.read_bytes().startswith(b"BRAIN_DECODE_PACING=first_clause_hold\n")
    assert any(x[:3]==["systemctl","--user","restart"] for x in calls)
    window.ENV_FILE,window.command,window.health_mode,window.state=old_env,old_cmd,old_health,old_state
    passed.append("independent restore rolls pending pacing back and restores producers")

record=recovery.plan_record()
assert record["plan_sha256"]==record["receipt_plan_sha256"]
assert record["timeout_stop_s"]==300 and record["watchdog"]["samples"]==5
passed.append("recovery pins qualified plan and original watchdog/300s stop policy")

with tempfile.TemporaryDirectory(prefix="task66-verify-") as raw:
    verify_dir=Path(raw)
    old_json,old_command,old_sleep=recovery.json_url,recovery.command,recovery.time.sleep
    def fake_json(url,*,body=None,timeout=5):
        if body is not None: return {"choices":[{"message":{"content":"READY"},"finish_reason":"stop"}]}
        if url.endswith(":18792/health"):
            return {"status":"ok","decode_pacing":{"mode":"first_clause_hold"},
                    "voice":{"enabled":True,"mic_ingest":{"open_mics":1}}}
        return {"status":"ok"}
    class Result: stdout="a b c 10.0.0.42:18792\na b c 10.0.0.42:18800\n"
    class Docker:
        def container(self,_): return {"State":{"Running":True},"RestartCount":0,
            "HostConfig":{"RestartPolicy":{"Name":"unless-stopped","MaximumRetryCount":0}}}
    class Host:
        def active(self): return True
    recovery.json_url=fake_json; recovery.command=lambda *a,**k:Result(); recovery.time.sleep=lambda _:None
    recovery.post_restore_verify(verify_dir,Docker(),Host())
    verified=json.loads((verify_dir/"recovery-verified.json").read_text())
    assert verified["watchdog_samples"]==600 and verified["brain_health_checks"]==60
    class DeadHost:
        def active(self): return False
    refused=False
    try: recovery.post_restore_verify(verify_dir,Docker(),DeadHost())
    except AssertionError: refused=True
    assert refused,"dead watcher accepted"
    recovery.json_url,recovery.command,recovery.time.sleep=old_json,old_command,old_sleep
    passed.append("600-s recovery verification positive and dead-watch negative qualified offline")

old_preflight,old_restore,old_command,old_state=recovery.preflight,recovery.restore,recovery.command,recovery.state
old_docker,old_boot=recovery.lp.Docker,recovery.actor.boot
events=[]
class FakeDocker:
    def call(self,*args): events.append(("update",args))
    def container(self,_): return {"HostConfig":{"RestartPolicy":{"Name":"no","MaximumRetryCount":0}}}
recovery.preflight=lambda head,record: ({},{},{"path":Path("/tmp/receipt")})
recovery.restore=lambda path: events.append(("restore",str(path)))
recovery.command=lambda argv,**kw: events.append(("command",argv))
recovery.state=lambda unit:"inactive"
recovery.lp.Docker=lambda:FakeDocker()
def dead_watch(*args,**kwargs): raise RuntimeError("watcher died")
recovery.actor.boot=dead_watch
try:
    recovery.execute("head",Path("/tmp/record")); raise AssertionError("watch death accepted")
except RuntimeError as exc: assert "watcher died" in str(exc)
assert any(e[0]=="restore" for e in events)
recovery.preflight,recovery.restore,recovery.command,recovery.state=old_preflight,old_restore,old_command,old_state
recovery.lp.Docker,recovery.actor.boot=old_docker,old_boot
passed.append("watcher-death negative restores producers")

print(json.dumps({"status":"passed","checks":passed},indent=2))
