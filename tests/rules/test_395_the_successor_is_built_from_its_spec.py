"""395 stage (ii): the successor engine is created by `live_plan.py` from its
reviewed spec, started by `boot_actor.py` under its own name, and the
`qwen38-flash*` containers are never renamed, removed or recreated.

Brief `docs/tasks/395-gemma4-nvfp4a16-as-the-live-model.md`, stage (ii), and
the migration checklist's item 3 (`docs/rules/turn-latency-invariants.md`):
the new engine's argv is THE DIFF FROM THE LIVE ARGV, every dropped flag
named. Stage (i) found `live_plan.py` could only copy the live container with a
reviewed delta, so a different image, model and argv could not be planned at
all; these arms are the route that replaced that gap.

THE FIXTURES ARE RECORDS, NOT INVENTIONS:
  * the baseline is `bench/194/stage2/live_inspect.json`, gx10-1's own inspect
    of `/qwen38-flash` (its argv is token-for-token the one `docker inspect`
    returned on 2026-11-08T02:00Z, 41 tokens);
  * the argv the successor must reproduce is stage (i)'s arm B as it SERVED,
    `bench/395/gx10-1/a2-dflash5.start.txt`, parsed with `shlex`.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import shlex
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PKG = REPO / "deploy/model-performance-d9d10"
INSPECT = REPO / "bench/194/stage2/live_inspect.json"
ARM_B = REPO / "bench/395/gx10-1/a2-dflash5.start.txt"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


lp = _load("live_plan_395", PKG / "live_plan.py")
# boot_actor imports `live_plan` by its bare name; give it this same module.
sys.modules.setdefault("live_plan", lp)
ba = _load("boot_actor_395", PKG / "boot_actor.py")


def _source() -> dict:
    raw = json.loads(INSPECT.read_text())
    return copy.deepcopy(raw[0] if isinstance(raw, list) else raw)


def _image() -> dict:
    return {"Id": lp.GEMMA4_DIGEST,
            "Config": {"Entrypoint": ["vllm", "serve"],
                       "Env": ["PATH=/usr/local/bin:/usr/bin:/bin",
                               "VLLM_USAGE_SOURCE=production-docker-image"]}}


def _plan() -> dict:
    plan = lp.make_successor_plan(_source(), _image(), lp.GEMMA4_DIGEST, "gx10-1", "gemma4")
    plan["files"] = {"stub": ["receipts are disk reads; not in a unit test"]}
    return plan


def _arm_b_argv() -> list[str]:
    line = next(x for x in ARM_B.read_text().splitlines() if x.startswith("docker run"))
    words = shlex.split(line)
    return words[words.index("vllm/vllm-openai:v0.33.0") + 1:]


def _pairs(argv: list[str]) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    i = 1
    while i < len(argv):
        if i + 1 < len(argv) and not argv[i + 1].startswith("--"):
            out[argv[i]] = argv[i + 1]
            i += 2
        else:
            out[argv[i]] = None
            i += 1
    return out


# ------------------------------------------------------------ the argv itself


def test_the_successor_argv_is_stage_one_arm_b_with_two_named_moves():
    """The served argv, except the port (from the LIVE argv) and the gmu."""
    plan = _plan()
    served = _pairs(_arm_b_argv())
    ours = _pairs(plan["payload"]["Cmd"])
    assert plan["payload"]["Cmd"][0] == "nvidia/Gemma-4-26B-A4B-NVFP4"
    moved = {k for k in served if served[k] != ours.get(k)} | (set(ours) - set(served))
    assert moved == {"--port", "--gpu-memory-utilization"}, moved
    assert served["--port"] == "18395" and ours["--port"] == "18300"
    assert ours["--gpu-memory-utilization"] == "0.33"
    assert json.loads(ours["--speculative-config"]) == json.loads(served["--speculative-config"])


def test_the_port_and_host_come_from_the_live_argv_not_the_spec():
    source = _source()
    cmd = source["Config"]["Cmd"]
    cmd[cmd.index("--port") + 1] = "18777"
    plan = lp.make_successor_plan(source, _image(), lp.GEMMA4_DIGEST, "gx10-1", "gemma4")
    assert _pairs(plan["payload"]["Cmd"])["--port"] == "18777"
    assert plan["port"] == 18777


def test_every_flag_of_the_live_argv_is_kept_changed_or_named_dropped():
    """Invariant 5 / checklist item 3, as an equality, not a reading."""
    live = _pairs(_source()["Config"]["Cmd"])
    ours = _pairs(_plan()["payload"]["Cmd"])
    dropped = set(live) - set(ours)
    assert dropped == {"--mamba-ssm-cache-dtype", "--compilation-config",
                       "--enable-log-requests"}, dropped
    changed = {k for k in live if k in ours and live[k] != ours[k]}
    assert changed == {"--served-model-name", "--gpu-memory-utilization",
                       "--max-num-batched-tokens", "--reasoning-parser",
                       "--tool-call-parser"}, changed
    for kept in ("--scheduling-policy", "--max-model-len", "--kv-cache-dtype",
                 "--max-num-seqs", "--mm-processor-cache-gb", "--host", "--port",
                 "--enable-prompt-tokens-details", "--enable-chunked-prefill"):
        assert ours[kept] == live[kept], kept


def test_the_payload_carries_nothing_of_the_qwen_runtime():
    plan = _plan()
    blob = json.dumps(plan["payload"])
    assert "qwen38-mia-runtime" not in blob and "Qwen3.8" not in blob
    hc = plan["payload"]["HostConfig"]
    assert hc["Binds"] == ["/home/ryan/bench-archive/395/hf:/root/.cache/huggingface",
                           "/home/ryan/bench-archive/395/templates:/templates:ro"]
    assert hc["RestartPolicy"] == {"Name": "no", "MaximumRetryCount": 0}
    assert hc["Memory"] == hc["MemorySwap"] == 48 * 1024**3
    assert hc["LogConfig"] == lp.LOG_CONFIG
    #: 844: and vLLM's usage-stats reporter off by both of its own switches.
    assert sorted(plan["payload"]["Env"]) == ["DO_NOT_TRACK=1", "GLOO_SOCKET_IFNAME=lo",
                                               "HF_HUB_OFFLINE=1", "VLLM_HOST_IP=127.0.0.1",
                                               "VLLM_NO_USAGE_STATS=1"]
    assert plan["expected_block"] == 32
    assert not plan["candidate_name"].startswith("qwen38-flash")


@pytest.mark.parametrize("mutate,why", [
    (lambda s, i: s.update(Name="/qwen38-flash-rollback-x"), "named baseline"),
    (lambda s, i: s["State"].update(Running=False), "running named baseline"),
    (lambda s, i: s.update(Image="sha256:" + "b" * 64), "d9d10"),
    (lambda s, i: i.update(Id="sha256:" + "c" * 64), "image identity"),
    (lambda s, i: s["Config"]["Cmd"].__setitem__(
        s["Config"]["Cmd"].index("--host") + 1, "0.0.0.0"), "loopback"),
])
def test_the_capture_refuses(mutate, why):
    source, image = _source(), _image()
    mutate(source, image)
    with pytest.raises(ValueError, match=why):
        lp.make_successor_plan(source, image, lp.GEMMA4_DIGEST, "gx10-1", "gemma4")


# ------------------------------------------------------- the stopped candidate


def _as_docker_creates(plan: dict, image: dict, cid: str = "c" * 64) -> dict:
    """What `docker inspect` returns for this payload (the shape of gx10-1's)."""
    p = plan["payload"]
    env = list(image["Config"]["Env"]) + list(p["Env"])
    mounts = []
    for bind in p["HostConfig"]["Binds"]:
        parts = bind.split(":")
        mounts.append({"Type": "bind", "Source": parts[0], "Destination": parts[1],
                       "RW": not (len(parts) > 2 and parts[2] == "ro"), "Mode": "",
                       "Propagation": "rprivate"})
    hc = copy.deepcopy(p["HostConfig"])
    hc.update(Privileged=False, AutoRemove=False, PortBindings={}, CapAdd=None,
              VolumesFrom=None, OomKillDisable=False)
    return {"Id": cid, "Name": "/" + plan["candidate_name"], "Image": plan["image_id"],
            "Path": "vllm", "Args": ["serve"] + p["Cmd"], "State": {"Running": False},
            "Config": {"Image": plan["image_id"], "Entrypoint": p["Entrypoint"],
                       "Cmd": list(p["Cmd"]), "Env": env},
            "HostConfig": hc, "Mounts": mounts}


def test_a_faithful_candidate_compares_clean():
    plan, image = _plan(), _image()
    lp.compare_successor(_as_docker_creates(plan, image), plan, image)


@pytest.mark.parametrize("mutate,why", [
    (lambda c: c.update(Name="/qwen38-flash"), "name"),
    (lambda c: c["Config"]["Cmd"].append("--enable-log-requests"), "argv"),
    (lambda c: c["Config"]["Env"].append("VLLM_MTP_DRAFT_VOCAB=/x"), "environment"),
    (lambda c: c["Mounts"].append({"Type": "bind", "Source": "/home/ryan/.cache/vllm",
                                   "Destination": "/root/.cache/vllm", "RW": True}), "mount"),
    (lambda c: c["HostConfig"].update(RestartPolicy={"Name": "always",
                                                     "MaximumRetryCount": 0}), "restart"),
    (lambda c: c["HostConfig"].update(Memory=96 * 1024**3), "memory"),
    (lambda c: c["HostConfig"].update(PortBindings={"18300/tcp": [{}]}), "port"),
    (lambda c: c["State"].update(Running=True), "stopped"),
])
def test_a_drifted_candidate_is_refused(mutate, why):
    plan, image = _plan(), _image()
    cand = _as_docker_creates(plan, image)
    mutate(cand)
    with pytest.raises(ValueError, match=why):
        lp.compare_successor(cand, plan, image)


# ------------------------------------------------------------ the boot actor


class FakeDocker:
    def __init__(self, plan, image):
        self.plan, self._image = plan, image
        src = _source()
        src["State"]["Running"] = False
        self.items = {plan["source_id"]: src,
                      "c" * 64: _as_docker_creates(plan, image)}
        self.calls: list[tuple[str, str]] = []

    def container(self, ident):
        if ident in self.items:
            return copy.deepcopy(self.items[ident])
        for item in self.items.values():
            if item["Name"] == "/" + ident:
                return copy.deepcopy(item)
        raise ValueError("no such container")

    def image(self, ident):
        return copy.deepcopy(self._image)

    def call(self, method, path, body=None):
        self.calls.append((method, path))
        cid = path.split("/")[2]
        item = self.items[cid]
        if path.endswith("/start"):
            item["State"]["Running"] = True
        elif path.endswith("/update"):
            item["HostConfig"]["RestartPolicy"] = body["RestartPolicy"]
        elif "/stop" in path:
            item["State"]["Running"] = False
        else:
            raise AssertionError((method, path))


class FakeHost:
    def __init__(self, plan, *, ready=True, baseline_watch=False):
        self.container, self.port = plan["candidate_name"], plan["port"]
        self.ready, self.baseline_watch = ready, baseline_watch
        self.watching = False
        self.t = 0
        self.watch_args = None

    def unit_active(self, unit):
        assert unit == "hexapod-memwatch-qwen38-flash"
        return self.baseline_watch

    def active(self):
        return self.watching

    def memory_gate(self):
        pass

    def listeners(self):
        return {"127.0.0.1:22"} | ({"127.0.0.1:18300"} if self.watching else set())

    def start_watch(self, plan, log):
        self.watch_args = (plan["memwatch"], self.container)
        self.watching = True

    def stop_watch(self):
        self.watching = False

    def models_ready(self):
        return self.ready

    def clock(self):
        return self.t

    def sleep(self, s):
        self.t += s


def _receipt(plan, docker):
    return {"candidate_id": "c" * 64, "plan_sha256": lp.digest(plan),
            "candidate_behavior_sha256": lp.digest(lp.behavior(docker.items["c" * 64]))}


@pytest.fixture
def no_disk(monkeypatch):
    def recheck(docker, plan, host):
        return docker.container(plan["source_id"]), docker.image(plan["image_id"])
    monkeypatch.setattr(ba, "recheck_successor", recheck)


def test_the_boot_starts_the_candidate_under_its_own_name_and_never_the_baseline(
        no_disk, tmp_path):
    plan, image = _plan(), _image()
    docker = FakeDocker(plan, image)
    host = FakeHost(plan)
    ba.boot_successor(docker, host, plan, _receipt(plan, docker), "gx10-1", tmp_path)
    cand = docker.items["c" * 64]
    assert cand["State"]["Running"] is True
    assert cand["HostConfig"]["RestartPolicy"] == {"Name": "unless-stopped",
                                                   "MaximumRetryCount": 0}
    assert host.watch_args == (plan["memwatch"], "gemma4-a4b")
    assert all(plan["source_id"] not in path for _, path in docker.calls), docker.calls
    assert docker.items[plan["source_id"]]["State"]["Running"] is False


def test_a_boot_that_never_serves_stops_the_candidate_with_restart_no(no_disk, tmp_path):
    plan, image = _plan(), _image()
    docker = FakeDocker(plan, image)
    host = FakeHost(plan, ready=False)
    with pytest.raises(ValueError, match="ceiling"):
        ba.boot_successor(docker, host, plan, _receipt(plan, docker), "gx10-1", tmp_path,
                          ceiling=20)
    cand = docker.items["c" * 64]
    assert cand["State"]["Running"] is False
    assert cand["HostConfig"]["RestartPolicy"]["Name"] == "no"
    assert all(plan["source_id"] not in path for _, path in docker.calls)


def test_the_boot_refuses_while_the_baseline_runs_or_its_memwatch_does(no_disk, tmp_path):
    plan, image = _plan(), _image()
    docker = FakeDocker(plan, image)
    docker.items[plan["source_id"]]["State"]["Running"] = True
    with pytest.raises(ValueError, match="baseline must be stopped"):
        ba.boot_successor(docker, FakeHost(plan), plan, _receipt(plan, docker), "gx10-1",
                          tmp_path)
    docker.items[plan["source_id"]]["State"]["Running"] = False
    with pytest.raises(ValueError, match="baseline memwatch"):
        ba.boot_successor(docker, FakeHost(plan, baseline_watch=True), plan,
                          _receipt(plan, docker), "gx10-1", tmp_path)
    assert docker.calls == []


def test_the_real_host_watches_the_candidate_by_name_in_boot_actors_form(tmp_path):
    calls = []

    class CommandHost(ba.Host):
        def command(self, argv, check=True):
            calls.append(argv)
            from types import SimpleNamespace
            return SimpleNamespace(returncode=0, stdout="active\n")

    plan = _plan()
    CommandHost("gemma4-a4b", 18300, 52).start_watch(plan, tmp_path / "memwatch.log")
    argv = calls[0]
    assert "--unit=hexapod-memwatch-gemma4-a4b" in argv
    assert argv[-3:] == ["gemma4-a4b", "6", "5"]
    for env in ("MEMWATCH_MIN_FREE_GIB=2", "MEMWATCH_FREE_GATE_GIB=10", "MEMWATCH_GRACE=30"):
        assert "--setenv=" + env in argv
    # and the d9d10 default is byte-for-byte what it was
    calls.clear()
    CommandHost().start_watch(plan, tmp_path / "memwatch.log")
    assert calls[0][-3:] == ["qwen38-flash", "6", "5"]
    assert "--unit=hexapod-memwatch-qwen38-flash" in calls[0]
