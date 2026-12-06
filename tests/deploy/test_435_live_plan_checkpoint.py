"""435: `live_plan.py` plans a CHECKPOINT, and ends with the engine named
`qwen38-flash`.

Planning's ruling on 435 (a): the model argument (`Cmd[0]`, a repo id or a
snapshot path) and `VLLM_PLE_PACKED_TABLE_DIR` are PLAN FIELDS, chosen from a
reviewed table (`live_plan.CHECKPOINTS`), never a literal inside the code that
plans, receipts or compares. A plan that changes the checkpoint names its diff
from the live argv as exactly those two; the NVFP4 plan is still made by the
same code, byte-identical to before, and is the way back. The cutover renames
(old -> `qwen38-flash-rollback-<id12>`, candidate -> `qwen38-flash`) and the
way back renames the other way; nothing is ever removed.

THE FIXTURE IS THE REAL LIVE CONTAINER (`bench/194/stage2/live_inspect.json`),
with the image's env reduced so the allowlisted overrides are carried, as on
the box. Nothing touches Docker or gx10-1.
"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
LIVE_PLAN = REPO / "deploy/model-performance-d9d10/live_plan.py"
INSPECT = REPO / "bench/194/stage2/live_inspect.json"
TABLE = "VLLM_PLE_PACKED_TABLE_DIR"
REV = "7c4f1bc1" + "a2d6847e0cbc01ac6b823f00251de8dd"
FP8_MODEL = ("/root/.cache/huggingface/hub/models--local-inference-lab--"
             "Qwen3.8-Flash-Next-NVFP4/snapshots/" + REV + "-fp8engram")
FP8_TABLE = "/root/.cache/vllm/ple_cache/local-inference-lab--Qwen3.8-Flash-Next-NVFP4-fp8engram"
NVFP4_TABLE = "/root/.cache/vllm/ple_cache/local-inference-lab--Qwen3.8-Flash-Next-NVFP4"

#: `make_plan` on this fixture under live_plan.py at 104ed61b (before 435),
#: `sha256(json.dumps(plan, sort_keys=True))`, both image-env shapes. The NVFP4
#: plan made today must be these bytes: the way back is reproducible.
PRE_435 = {"image-env-equal": "019f5d20e09697c4f8d90b91c16320bc1005a6d5fa8623c382c7d65b98dcd328",
           "overrides-carried": "0ead2afeb58caea967c08925882a87e9e590b3f366bc71de7fd2504198053f68"}


def _load():
    spec = importlib.util.spec_from_file_location("live_plan_435", LIVE_PLAN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


lp = _load()


def _sha(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def _pre_844(plan):
    """The plan with 844's reviewed delta taken back out: the fixture predates
    the two usage-stats keys, so today's plan introduces them and names them
    under `env_introduced`; everything else must still be the pre-435 bytes."""
    plan = copy.deepcopy(plan)
    assert plan.pop("env_introduced") == lp.ENV_INTRODUCED
    plan["payload"]["Env"] = [e for e in plan["payload"]["Env"]
                              if e.split("=", 1)[0] not in lp.ENV_INTRODUCED]
    return plan


def _live(shape: str = "overrides-carried"):
    raw = json.loads(INSPECT.read_text())
    source = copy.deepcopy(raw[0] if isinstance(raw, list) else raw)
    env = list(source["Config"]["Env"])
    if shape == "overrides-carried":
        env = [e for e in env if e.split("=", 1)[0] not in lp.ENV_ALLOW]
    image = {"Id": source["Image"], "Config": {"Env": env}}
    return source, image, source["Image"]


def _created(plan, source, image, cid="c" * 64):
    """What Docker returns for the plan's payload: the image env with the
    payload's overrides on top, the payload's Cmd, everything else as sent."""
    payload = plan["payload"]
    env = lp.env_map(image["Config"]["Env"])
    env.update(lp.env_map(payload["Env"]))
    cand = copy.deepcopy(source)
    cand.update(Id=cid, Name="/" + plan["candidate_name"], Image=plan["image_id"],
                Path="vllm", Args=["serve"] + payload["Cmd"], State={"Running": False})
    cand["Config"] = {k: copy.deepcopy(v) for k, v in payload.items() if k != "HostConfig"}
    cand["Config"]["Env"] = [k + "=" + v for k, v in env.items()]
    cand["HostConfig"] = copy.deepcopy(payload["HostConfig"])
    if cand["HostConfig"].get("OomKillDisable") is None:
        cand["HostConfig"]["OomKillDisable"] = False
    return cand


# ------------------------------------------------------ the NVFP4 way back


@pytest.mark.parametrize("shape", sorted(PRE_435))
def test_435_the_nvfp4_plan_is_byte_identical_to_before(shape):
    source, image, image_id = _live(shape)
    plan = lp.make_plan(source, image, image_id, "fixture-owner")
    assert _sha(_pre_844(plan)) == PRE_435[shape]
    named = lp.make_plan(source, image, image_id, "fixture-owner", checkpoint="nvfp4-7c4f1bc1")
    assert _sha(named) == _sha(plan), "naming the source's own checkpoint is no delta"


def test_435_the_checkpoints_are_a_reviewed_table_of_both_fields():
    nv, fp8 = lp.CHECKPOINTS["nvfp4-7c4f1bc1"], lp.CHECKPOINTS["fp8engram-435"]
    assert (nv.model, nv.table_dir) == ("local-inference-lab/Qwen3.8-Flash-Next-NVFP4", NVFP4_TABLE)
    assert (fp8.model, fp8.table_dir) == (FP8_MODEL, FP8_TABLE)
    assert (nv.table_bytes, fp8.table_bytes) == (28_800_138_240, 51_200_245_760)


# ------------------------------------------------------ the FP8 plan


def test_435_the_fp8_plan_differs_from_live_in_cmd0_and_the_table_dir_only():
    source, image, image_id = _live()
    nv = lp.make_plan(source, image, image_id, "fixture-owner")
    fp8 = lp.make_plan(source, image, image_id, "fixture-owner", checkpoint="fp8engram-435")
    live_cmd = source["Config"]["Cmd"]
    assert fp8["payload"]["Cmd"][0] == FP8_MODEL
    assert fp8["payload"]["Cmd"][1:] == live_cmd[1:]
    assert len(fp8["payload"]["Cmd"]) == len(live_cmd)
    a, b = lp.env_map(nv["payload"]["Env"]), lp.env_map(fp8["payload"]["Env"])
    assert {k for k in set(a) | set(b) if a.get(k) != b.get(k)} == {TABLE}
    assert b[TABLE] == FP8_TABLE
    assert fp8["checkpoint"] == {"name": "fp8engram-435", "model": FP8_MODEL,
                                 "ple_table_dir": FP8_TABLE}
    assert fp8["delta"] == [
        {"field": "Cmd[0]", "live": live_cmd[0], "plan": FP8_MODEL},
        {"field": "Env." + TABLE, "live": NVFP4_TABLE, "plan": FP8_TABLE},
    ]
    strip = {"checkpoint", "delta", "payload"}
    assert {k: v for k, v in fp8.items() if k not in strip} == \
        {k: v for k, v in nv.items() if k not in strip}


def test_435_the_fp8_candidate_compares_equal_and_a_third_change_is_refused():
    source, image, image_id = _live()
    plan = lp.make_plan(source, image, image_id, "fixture-owner", checkpoint="fp8engram-435")
    cand = _created(plan, source, image)
    lp.compare_candidate(source, cand, plan)
    bent = copy.deepcopy(cand)
    bent["Config"]["Cmd"][2] = "other"
    bent["Args"] = ["serve"] + bent["Config"]["Cmd"]
    with pytest.raises(ValueError):
        lp.compare_candidate(source, bent, plan)
    #: and the NVFP4 plan does not accept the FP8 candidate
    with pytest.raises(ValueError):
        lp.compare_candidate(source, cand, lp.make_plan(source, image, image_id, "fixture-owner"))


def test_435_both_plans_round_trip():
    """NVFP4 live -> FP8 plan -> the FP8 engine as live -> the NVFP4 plan,
    which proposes the original container again; and capturing the FP8 live
    with no checkpoint named proposes it unchanged."""
    source, image, image_id = _live()
    fp8 = lp.make_plan(source, image, image_id, "fixture-owner", checkpoint="fp8engram-435")
    live2 = _created(fp8, source, image, cid="d" * 64)
    live2.update(Name="/qwen38-flash", State={"Running": True})
    live2["HostConfig"]["RestartPolicy"] = {"Name": "unless-stopped", "MaximumRetryCount": 0}
    back = lp.make_plan(live2, image, image_id, "fixture-owner", checkpoint="nvfp4-7c4f1bc1")
    orig = lp.make_plan(source, image, image_id, "fixture-owner")
    assert back["payload"]["Cmd"] == orig["payload"]["Cmd"] == source["Config"]["Cmd"]
    assert lp.env_map(back["payload"]["Env"]) == lp.env_map(orig["payload"]["Env"])
    assert [d["field"] for d in back["delta"]] == ["Cmd[0]", "Env." + TABLE]
    lp.compare_candidate(live2, _created(back, live2, image), back)
    same = lp.make_plan(live2, image, image_id, "fixture-owner")
    assert "delta" not in same and same["payload"]["Cmd"] == live2["Config"]["Cmd"]


def test_435_an_unreviewed_model_or_a_mismatched_pair_is_refused():
    source, image, image_id = _live()
    s = copy.deepcopy(source)
    s["Config"]["Cmd"][0] = "/root/.cache/huggingface/hub/x/snapshots/y"
    s["Args"] = ["serve"] + s["Config"]["Cmd"]
    with pytest.raises(ValueError, match="model mismatch"):
        lp.make_plan(s, image, image_id, "fixture-owner")
    s["Config"]["Cmd"][0] = FP8_MODEL  # the FP8 model beside the NVFP4 table
    s["Args"] = ["serve"] + s["Config"]["Cmd"]
    with pytest.raises(ValueError, match="checkpoint"):
        lp.make_plan(s, image, image_id, "fixture-owner")
    with pytest.raises(ValueError, match="checkpoint"):
        lp.make_plan(source, image, image_id, "fixture-owner", checkpoint="nope")


# ------------------------------------------------------ receipts


def _tree(tmp_path: Path, source):
    """Host dirs for the two binds, laid out as gx10-1's: both snapshots, the
    ref, both tables (sparse files of the reviewed sizes)."""
    hf, cache = tmp_path / "hf", tmp_path / "vllm"
    hub = hf / "hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4"
    (hub / "refs").mkdir(parents=True)
    (hub / "refs/main").write_text(REV)
    for snap in (REV, REV + "-fp8engram"):
        d = hub / "snapshots" / snap
        d.mkdir(parents=True)
        for n in ("config.json", "chat_template.jinja", "tokenizer_config.json"):
            (d / n).write_text(snap + n)
    for name, size in ((NVFP4_TABLE, 28_800_138_240), (FP8_TABLE, 51_200_245_760)):
        t = cache / name.split("/root/.cache/vllm/", 1)[1] / lp.PLE_TABLE_FILE
        t.parent.mkdir(parents=True)
        with open(t, "wb") as f:
            f.truncate(size)
    s = copy.deepcopy(source)
    for m in s["Mounts"]:
        if m["Destination"] == "/root/.cache/huggingface":
            m["Source"] = str(hf)
        if m["Destination"] == "/root/.cache/vllm":
            m["Source"] = str(cache)
    return s, hub


def test_435_the_checkpoint_receipts_follow_the_plan_fields(tmp_path):
    source, image, image_id = _live()
    s, hub = _tree(tmp_path, source)
    nv = lp.make_plan(s, image, image_id, "fixture-owner")
    fp8 = lp.make_plan(s, image, image_id, "fixture-owner", checkpoint="fp8engram-435")
    nv_paths, nv_table = lp.checkpoint_receipt_paths(nv, s)
    fp8_paths, fp8_table = lp.checkpoint_receipt_paths(fp8, s)
    assert nv_paths == [hub / "refs/main"] + [hub / "snapshots" / REV / n for n in
                                              ("config.json", "chat_template.jinja",
                                               "tokenizer_config.json")]
    assert fp8_paths == [hub / "snapshots" / (REV + "-fp8engram") / n for n in
                         ("config.json", "chat_template.jinja", "tokenizer_config.json")]
    assert nv_table == (tmp_path / "vllm" / NVFP4_TABLE.split("/root/.cache/vllm/")[1]
                        / lp.PLE_TABLE_FILE, 28_800_138_240)
    assert fp8_table == (tmp_path / "vllm" / FP8_TABLE.split("/root/.cache/vllm/")[1]
                         / lp.PLE_TABLE_FILE, 51_200_245_760)


def test_435_the_receipt_carries_both_fields_and_names_the_diff():
    source, image, image_id = _live()
    fp8 = lp.make_plan(source, image, image_id, "fixture-owner", checkpoint="fp8engram-435")
    r = lp.candidate_receipt(fp8, "c" * 64)
    assert r["candidate_id"] == "c" * 64 and r["plan_sha256"] == lp.digest(fp8)
    assert (r["model"], r["ple_table_dir"]) == (FP8_MODEL, FP8_TABLE)
    assert r["delta"] == fp8["delta"] and len(r["delta"]) == 2
    nv = lp.make_plan(source, image, image_id, "fixture-owner")
    rn = lp.candidate_receipt(nv, "c" * 64)
    assert (rn["model"], rn["ple_table_dir"], rn["delta"]) == (
        source["Config"]["Cmd"][0], NVFP4_TABLE, [])


# ------------------------------------------------------ the renames


class Docker:
    def __init__(self, items):
        self.items = items
        self.calls = []

    def container(self, ident):
        for c in self.items.values():
            if ident in (c["Id"], c["Name"].lstrip("/")):
                return copy.deepcopy(c)
        raise ValueError("no such container")

    def call(self, method, path, body=None):
        self.calls.append((method, path))
        assert method == "POST", "nothing but POST stop/rename is ever sent"
        cid, _, rest = path[len("/containers/"):].partition("/")
        c = self.items[cid]
        if rest.startswith("stop"):
            c["State"]["Running"] = False
        elif rest.startswith("rename?name="):
            new = rest.split("=", 1)[1]
            assert all(o["Name"] != "/" + new for o in self.items.values()), "name taken"
            c["Name"] = "/" + new
        else:
            raise AssertionError(path)


def _pair():
    source, image, image_id = _live()
    plan = lp.make_plan(source, image, image_id, "fixture-owner", checkpoint="fp8engram-435")
    cand = _created(plan, source, image)
    receipt = lp.candidate_receipt(plan, cand["Id"])
    return Docker({source["Id"]: source, cand["Id"]: cand}), plan, receipt, source, cand


def test_435_the_cutover_renames_and_never_removes(monkeypatch):
    docker, plan, receipt, source, cand = _pair()
    monkeypatch.setattr(lp, "recheck", lambda d, p, h, **k: d.container(p["source_id"]))
    names = lp.cutover(docker, plan, receipt, "fixture-owner")
    assert names == {"source": "qwen38-flash-rollback-" + source["Id"][:12],
                     "candidate": "qwen38-flash"}
    assert docker.calls == [
        ("POST", "/containers/" + source["Id"] + "/stop?t=30"),
        ("POST", "/containers/" + source["Id"] + "/rename?name=qwen38-flash-rollback-"
         + source["Id"][:12]),
        ("POST", "/containers/" + cand["Id"] + "/rename?name=qwen38-flash"),
    ]
    assert docker.items[cand["Id"]]["Name"] == "/qwen38-flash"
    assert not docker.items[cand["Id"]]["State"]["Running"], "the boot actor starts it"


def test_435_the_cutover_refuses_a_candidate_that_differs(monkeypatch):
    docker, plan, receipt, source, cand = _pair()
    monkeypatch.setattr(lp, "recheck", lambda d, p, h, **k: d.container(p["source_id"]))
    docker.items[cand["Id"]]["Config"]["Cmd"][3] = "x"
    with pytest.raises(ValueError):
        lp.cutover(docker, plan, receipt, "fixture-owner")
    assert docker.calls == [], "nothing is stopped or renamed on a refusal"


def test_435_the_way_back_renames_the_other_way_and_refuses_a_running_engine(monkeypatch):
    docker, plan, receipt, source, cand = _pair()
    monkeypatch.setattr(lp, "recheck", lambda d, p, h, **k: d.container(p["source_id"]))
    lp.cutover(docker, plan, receipt, "fixture-owner")
    docker.items[cand["Id"]]["State"]["Running"] = True
    with pytest.raises(ValueError, match="stopped"):
        lp.rollback_rename(docker, plan, receipt, "fixture-owner")
    docker.items[cand["Id"]]["State"]["Running"] = False
    docker.calls.clear()
    names = lp.rollback_rename(docker, plan, receipt, "fixture-owner")
    assert names == {"candidate": "qwen38-flash-rejected-" + cand["Id"][:12],
                     "source": "qwen38-flash"}
    assert docker.calls == [
        ("POST", "/containers/" + cand["Id"] + "/rename?name=qwen38-flash-rejected-"
         + cand["Id"][:12]),
        ("POST", "/containers/" + source["Id"] + "/rename?name=qwen38-flash"),
    ]
    assert docker.items[source["Id"]]["Name"] == "/qwen38-flash"
