"""844: nothing leaves the two boxes, and the engines send no usage reports.

vLLM's usage-stats reporter is ON by default. Both live engines run under host
networking, so both have been writing reports: Tier A on gx10-1 and Tier B on
gx10-2. vLLM documents two off switches, `VLLM_NO_USAGE_STATS=1` and
`DO_NOT_TRACK=1`, and every vLLM engine sets both:

* every vLLM unit under deploy/. A container unit sets them as `-e` on its
  `docker run`, because a container does not inherit the unit's environment. A
  host-venv unit sets them as `Environment=`;
* Tier A, recreated ONLY through `live_plan.py`: its `ENV_ALLOW` has both, and
  `ENV_INTRODUCED` lets a plan add them to a live container that lacks them.
  Every other check stays exactly as strict, and the arms below drive that;
* every `SUCCESSOR_SPECS` engine.

The other live units were audited for a telemetry switch of the same kind (the
table is in the hand-back for brief 844):

* tts-qwen3-vc (gx10-2): huggingface_hub telemetry. Set as `-e` on the
  container: HF_HUB_DISABLE_TELEMETRY=1 and DO_NOT_TRACK=1, beside the offline
  keys it already had.
* decision-d3-flash: llama.cpp's model download. `Environment=LLAMA_ARG_OFFLINE=1`.
* brain and perception (gx10-1): huggingface_hub is in the venv and never
  called. Their .env.example files set HF_HUB_OFFLINE, HF_HUB_DISABLE_TELEMETRY
  and DO_NOT_TRACK.
* stt-nemo-speech, stt-second-pass: nothing at run time (`pull` is the only
  fetch). No switch.
* hexapod-1hz, hexapod-nightly-receipt: our own code, local HTTP only. No switch.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
DEPLOY = REPO / "deploy"
LIVE_PLAN = DEPLOY / "model-performance-d9d10/live_plan.py"
INSPECT = REPO / "bench/194/stage2/live_inspect.json"
OFF = {"VLLM_NO_USAGE_STATS": "1", "DO_NOT_TRACK": "1"}


def _load():
    spec = importlib.util.spec_from_file_location("live_plan_844", LIVE_PLAN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


lp = _load()


# ------------------------------------------------------------------ the units


def _directives(path: Path) -> list[tuple[str, str]]:
    """(key, value) per directive, comments dropped, continuations joined."""
    out, buf = [], ""
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not buf and (not line or line.startswith(("#", ";"))):
            continue
        if buf and line.startswith("#"):
            continue
        if line.endswith("\\"):
            buf += line[:-1] + " "
            continue
        line, buf = buf + line, ""
        key, sep, value = line.partition("=")
        if sep:
            out.append((key.strip(), value.strip()))
    return out


def _is_vllm_engine(path: Path) -> bool:
    text = " ".join(v for k, v in _directives(path) if k == "ExecStart")
    return ("vllm/vllm-openai" in text or "hexapod-vllm-audio" in text
            or "/venvs/vllm/bin/" in text)


def _is_container(path: Path) -> bool:
    return any("docker run" in v for k, v in _directives(path) if k == "ExecStart")


VLLM_UNITS = sorted(p for p in DEPLOY.rglob("*.service") if _is_vllm_engine(p))


def _sets(path: Path, name: str, value: str) -> bool:
    d = _directives(path)
    if _is_container(path):
        argv = " ".join(v for k, v in d if k == "ExecStart")
        return re.search(r"(^|\s)-e\s+" + re.escape(name + "=" + value) + r"(\s|$|')", argv) \
            is not None
    return (name + "=" + value) in [v for k, v in d if k == "Environment"]


def test_the_vllm_engine_units_are_the_ones_known():
    """The discovery is not vacuous: every engine unit named in brief 844 is found."""
    names = {str(p.relative_to(DEPLOY)) for p in VLLM_UNITS}
    for known in ("gx10-2/tier-b-qwen36-a3b.service", "gx10-2/tier-b-qwen4-a3b.service",
                  "gx10-2/tier-b-vllm.service", "tier-a-vllm.service", "tier-b-vllm.service",
                  "gx10-2/stt-granite.service"):
        assert known in names, (known, sorted(names))


@pytest.mark.parametrize("unit", VLLM_UNITS, ids=lambda p: str(p.relative_to(DEPLOY)))
@pytest.mark.parametrize("name", sorted(OFF))
def test_every_vllm_engine_unit_turns_usage_reports_off(unit, name):
    assert _sets(unit, name, OFF[name]), f"{unit.relative_to(REPO)} does not set {name}=1"


def test_a_container_unit_setting_it_only_on_the_host_is_not_enough(tmp_path):
    """The container does not inherit the unit's environment: `Environment=`
    alone on a `docker run` unit is refused by the same reader."""
    unit = tmp_path / "x.service"
    unit.write_text("[Service]\nEnvironment=DO_NOT_TRACK=1\n"
                    "ExecStart=/usr/bin/docker run --rm \\\n    vllm/vllm-openai:x m\n")
    assert _is_vllm_engine(unit) and not _sets(unit, "DO_NOT_TRACK", "1")


# --------------------------------------------------------------- live_plan


def test_env_allow_and_the_introduced_table_carry_both_at_1():
    for name, value in OFF.items():
        assert lp.ENV_ALLOW[name] == value
    assert lp.ENV_INTRODUCED == OFF
    assert lp.SPECS[lp.D9D10_DIGEST].env_introduce == OFF


@pytest.mark.parametrize("name", sorted(lp.SUCCESSOR_SPECS))
def test_every_successor_spec_turns_usage_reports_off(name):
    env = lp.SUCCESSOR_SPECS[name].env
    assert {k: env.get(k) for k in OFF} == OFF


def _live():
    raw = json.loads(INSPECT.read_text())
    source = copy.deepcopy(raw[0] if isinstance(raw, list) else raw)
    image = {"Id": source["Image"], "Config": {"Env": list(source["Config"]["Env"])}}
    return source, image, source["Image"]


def _created(plan, source, image):
    """What Docker returns for the plan's payload (the 435 test's shape)."""
    payload = plan["payload"]
    env = lp.env_map(image["Config"]["Env"])
    env.update(lp.env_map(payload["Env"]))
    cand = copy.deepcopy(source)
    cand.update(Id="c" * 64, Name="/" + plan["candidate_name"], Image=plan["image_id"],
                Path="vllm", Args=["serve"] + payload["Cmd"], State={"Running": False})
    cand["Config"] = {k: copy.deepcopy(v) for k, v in payload.items() if k != "HostConfig"}
    cand["Config"]["Env"] = [k + "=" + v for k, v in env.items()]
    cand["HostConfig"] = copy.deepcopy(payload["HostConfig"])
    if cand["HostConfig"].get("OomKillDisable") is None:
        cand["HostConfig"]["OomKillDisable"] = False
    return cand


def test_a_source_without_them_gets_both_introduced_and_the_candidate_passes():
    source, image, image_id = _live()
    assert not set(OFF) & set(lp.env_map(source["Config"]["Env"])), "fixture predates 844"
    plan = lp.make_plan(source, image, image_id, "fixture-owner")
    assert plan["env_introduced"] == OFF
    env = lp.env_map(plan["payload"]["Env"])
    assert {k: env[k] for k in OFF} == OFF
    lp.compare_candidate(source, _created(plan, source, image), plan)


def test_a_candidate_without_them_is_refused():
    source, image, image_id = _live()
    plan = lp.make_plan(source, image, image_id, "fixture-owner")
    cand = _created(plan, source, image)
    cand["Config"]["Env"] = [e for e in cand["Config"]["Env"] if not e.startswith("DO_NOT_TRACK=")]
    with pytest.raises(ValueError, match="outside the reviewed delta"):
        lp.compare_candidate(source, cand, plan)


def test_a_plan_introducing_anything_else_is_refused():
    source, image, image_id = _live()
    plan = lp.make_plan(source, image, image_id, "fixture-owner")
    bent = copy.deepcopy(plan)
    bent["env_introduced"]["HF_HUB_OFFLINE"] = "0"
    with pytest.raises(ValueError, match="outside the reviewed table"):
        lp.compare_candidate(source, _created(bent, source, image), bent)


def test_a_source_carrying_both_introduces_nothing():
    source, image, image_id = _live()
    source["Config"]["Env"] += ["VLLM_NO_USAGE_STATS=1", "DO_NOT_TRACK=1"]
    plan = lp.make_plan(source, image, image_id, "fixture-owner")
    assert "env_introduced" not in plan
    env = lp.env_map(plan["payload"]["Env"])
    assert {k: env[k] for k in OFF} == OFF
    lp.compare_candidate(source, _created(plan, source, image), plan)


def test_a_source_carrying_one_at_another_value_is_refused():
    source, image, image_id = _live()
    source["Config"]["Env"].append("DO_NOT_TRACK=0")
    with pytest.raises(ValueError, match="allowlisted environment drift: DO_NOT_TRACK"):
        lp.make_plan(source, image, image_id, "fixture-owner")


def test_every_other_required_key_is_still_required():
    """The introduction is the two names only: an absent loopback key refuses as before."""
    source, image, image_id = _live()
    source["Config"]["Env"] = [e for e in source["Config"]["Env"]
                               if not e.startswith("GLOO_SOCKET_IFNAME=")]
    image["Config"]["Env"] = list(source["Config"]["Env"])  # not "removed from the image"
    with pytest.raises(ValueError, match="required environment absent: GLOO_SOCKET_IFNAME"):
        lp.make_plan(source, image, image_id, "fixture-owner")


# ------------------------------------------------- the other audited units


def test_tts_container_turns_hub_telemetry_off():
    unit = DEPLOY / "gx10-2/tts-qwen3-vc.service"
    for name in ("HF_HUB_OFFLINE", "HF_HUB_DISABLE_TELEMETRY", "DO_NOT_TRACK"):
        assert _sets(unit, name, "1"), name


def test_decision_engine_is_offline():
    assert _sets(DEPLOY / "gx10-2/decision-d3-flash.service", "LLAMA_ARG_OFFLINE", "1")


@pytest.mark.parametrize("example", ["brain.env.example", "perception.env.example"])
def test_brain_and_perception_env_examples_turn_the_hub_off(example):
    lines = (DEPLOY / example).read_text(encoding="utf-8").splitlines()
    for name in ("HF_HUB_OFFLINE", "HF_HUB_DISABLE_TELEMETRY", "DO_NOT_TRACK"):
        assert name + "=1" in lines, (example, name)
