"""371: the engine's docker log is bounded, and NOTHING ELSE in the plan moves.

Decision 145 ("The engine can restart at any point in time.") and 365's
finding: the qwen38-flash container ran with `LogConfig.Config == {}`, so its
json-file log grew without bound. `live_plan.py`'s payload now carries
json-file `max-size` 100m and `max-file` 5.

**THE BEFORE IS A FIXTURE, NOT A SENTENCE.**
`fixtures/live_plan_pre371_render.json` is `make_plan`'s render of the real
captured container (`bench/194/stage2/live_inspect.json`) by the pre-371 tree
(origin/main 2f74e032), serialised `json.dumps(indent=2, sort_keys=True)`.
The arm below renders the same input with today's tree, puts the old
LogConfig back, and asserts the bytes are equal: argv, image, mounts, port,
env and every other key exactly as before.
"""
from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
LIVE_PLAN = REPO / "deploy/model-performance-d9d10/live_plan.py"
INSPECT = REPO / "bench/194/stage2/live_inspect.json"
BEFORE = Path(__file__).resolve().parent / "fixtures/live_plan_pre371_render.json"

BOUNDED = {"Type": "json-file", "Config": {"max-size": "100m", "max-file": "5"}}


def _load():
    spec = importlib.util.spec_from_file_location("live_plan_371", LIVE_PLAN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


lp = _load()


def _render(plan) -> str:
    return json.dumps(plan, indent=2, sort_keys=True) + "\n"


@pytest.fixture
def live():
    raw = json.loads(INSPECT.read_text())
    source = copy.deepcopy(raw[0] if isinstance(raw, list) else raw)
    image = {"Id": source["Image"], "Config": {"Env": list(source["Config"]["Env"])}}
    return source, image, source["Image"]


def _candidate(source, plan, log_config):
    """What docker would hand back for the plan's payload: the source's shape
    with the reviewed deltas applied and the given LogConfig."""
    cand = copy.deepcopy(source)
    cand["Id"] = "c" * 64
    cand["Name"] = "/" + plan["candidate_name"]
    cand["State"] = dict(cand["State"], Running=False)
    cand["Config"]["Image"] = plan["image_id"]
    cand["HostConfig"]["RestartPolicy"] = {"Name": "no", "MaximumRetryCount": 0}
    cand["HostConfig"]["LogConfig"] = copy.deepcopy(log_config)
    #: 844: the keys the plan introduces arrive on the candidate too
    cand["Config"]["Env"] = cand["Config"]["Env"] + [
        k + "=" + v for k, v in plan.get("env_introduced", {}).items()]
    return cand


def test_THE_RENDERED_PLAN_CARRIES_THE_BOUNDED_LOG(live):
    source, image, image_id = live
    plan = lp.make_plan(source, image, image_id, "fixture-owner")
    assert plan["payload"]["HostConfig"]["LogConfig"] == BOUNDED
    #: and the line `capture` prints says so
    line = lp.captured_line(plan)
    assert "json-file max-size=100m max-file=5" in line, line


def test_THE_REST_OF_THE_RENDERED_PLAN_IS_BYTE_EQUAL_TO_BEFORE(live):
    source, image, image_id = live
    before_text = BEFORE.read_text()
    before = json.loads(before_text)
    plan = lp.make_plan(source, image, image_id, "fixture-owner")
    #: the fixture really is the pre-371 shape, not today's render saved again
    assert before["payload"]["HostConfig"]["LogConfig"] != BOUNDED
    assert plan["payload"]["HostConfig"]["LogConfig"] != \
        before["payload"]["HostConfig"]["LogConfig"]
    rest = copy.deepcopy(plan)
    rest["payload"]["HostConfig"]["LogConfig"] = \
        before["payload"]["HostConfig"]["LogConfig"]
    #: 844's reviewed delta, taken back out the same way: the two introduced
    #: keys (the source predates them) and the field that names them.
    assert rest.pop("env_introduced") == lp.ENV_INTRODUCED
    rest["payload"]["Env"] = [e for e in rest["payload"]["Env"]
                              if e.split("=", 1)[0] not in lp.ENV_INTRODUCED]
    assert _render(rest) == before_text
    #: named, so a failure says which of the four moved
    for key in ("Cmd", "Image", "Entrypoint"):
        assert plan["payload"][key] == before["payload"][key], key
    assert plan["payload"]["HostConfig"]["Binds"] == before["payload"]["HostConfig"]["Binds"]
    cmd = plan["payload"]["Cmd"]
    assert cmd[cmd.index("--port") + 1] == before["payload"]["Cmd"][
        before["payload"]["Cmd"].index("--port") + 1]


def test_A_CANDIDATE_WITH_THE_BOUNDED_LOG_PASSES_THE_STOPPED_COMPARISON(live):
    """`create-stopped` compares every field; without the delta named there,
    the very candidate this plan creates would be refused and deleted."""
    source, image, image_id = live
    plan = lp.make_plan(source, image, image_id, "fixture-owner")
    lp.compare_candidate(source, _candidate(source, plan, BOUNDED), plan)


def test_A_CANDIDATE_WHOSE_LOG_OPTIONS_WERE_DROPPED_IS_REFUSED(live):
    source, image, image_id = live
    plan = lp.make_plan(source, image, image_id, "fixture-owner")
    unbounded = copy.deepcopy(source["HostConfig"]["LogConfig"])
    with pytest.raises(ValueError, match="outside the reviewed delta"):
        lp.compare_candidate(source, _candidate(source, plan, unbounded), plan)


def test_THE_RECREATED_ENGINE_CAN_ITSELF_BE_CAPTURED_AND_ONLY_IT(live):
    """After the recreate the live source carries the bound; the next capture
    must accept exactly that, plan the same payload, and still refuse any
    other log option."""
    source, image, image_id = live
    first = lp.make_plan(source, image, image_id, "fixture-owner")
    source["HostConfig"]["LogConfig"] = copy.deepcopy(BOUNDED)
    again = lp.make_plan(source, image, image_id, "fixture-owner")
    assert again["payload"] == first["payload"]
    other = copy.deepcopy(BOUNDED)
    other["Config"]["max-file"] = "50"
    source["HostConfig"]["LogConfig"] = other
    with pytest.raises(ValueError, match="custom log options"):
        lp.make_plan(source, image, image_id, "fixture-owner")
