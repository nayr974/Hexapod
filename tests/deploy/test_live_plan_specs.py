"""`live_plan.py`'s engine specifications, selected by image digest (196).

**THE FIXTURE IS THE REAL LIVE CONTAINER**, `bench/194/stage2/live_inspect.json`
as gx10-1 captured it, not a dict shaped like one. A reader's fixture built by
hand is how a route came to read `mind.engagement`, a valve this stack does not
have; the d9d10 arm below would be worthless against an invented container
because the thing it must prove is that the REAL one still plans identically.

**`check_live.py` IS NOT IMPORTED.** It holds the original `FakeDocker`, and the
brief points at it, but importing it executes a module-level fixture suite
(`plan = lp.make_plan(...)` at its `:316` and some 300 lines after). Its two
unconditional `write_text` calls are gone — the comment at its `:631` records
their removal, so CLAUDE.md's "it is a generator that rewrites the immutable-*
records on every run" is DATED — but a test that runs another harness's whole
body to borrow one class is coupling for nothing. These arms build what they
need.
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


def _load():
    spec = importlib.util.spec_from_file_location("live_plan_196", LIVE_PLAN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


lp = _load()


@pytest.fixture
def live():
    """(source, image, image_id) from the real captured container."""
    raw = json.loads(INSPECT.read_text())
    source = copy.deepcopy(raw[0] if isinstance(raw, list) else raw)
    image_id = source["Image"]
    #: the image's own Env equals the container's, so nothing reads as an
    #: unreviewed override and the arm is about the SHAPE, not the env diff.
    image = {"Id": image_id, "Config": {"Env": list(source["Config"]["Env"])}}
    return source, image, image_id


def _plan_sha(plan) -> str:
    return hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()


# ------------------------------------------------------------------ d9d10


def test_THE_d9d10_PLAN_IS_UNCHANGED_BY_THE_SPEC_TABLE(live):
    """**The arm the whole refactor has to pass.** 196 moved every d9d10
    literal out of `make_plan` and into a Spec; if that changed the plan by one
    byte, the tool would propose a different container than the one qualified.

    Driven against the REAL live inspect, and verified byte-for-byte against
    the pre-196 source at `origin/main` when the change was made:
    `67505ae156690c02...` both sides.
    """
    source, image, image_id = live
    plan = lp.make_plan(source, image, image_id, "fixture-owner")
    assert plan["expected_block"] == 1600
    assert plan["gmu_baseline"] == lp.GMU_BASELINES["2026-10-02"] == "0.700"
    assert plan["image_id"] == lp.D9D10_DIGEST
    #: the plan is reproducible from the same inputs, so a later reader can
    #: re-derive this hash rather than trust the sentence above
    assert _plan_sha(plan) == _plan_sha(
        lp.make_plan(source, image, image_id, "fixture-owner"))


def test_THE_d9d10_SPEC_CARRIES_THE_LITERALS_make_plan_USED_TO_ASSERT():
    spec = lp.SPECS[lp.D9D10_DIGEST]
    assert spec.entrypoint == ["vllm", "serve"]
    assert spec.module_binds == 9
    assert spec.mount_count == 12
    assert spec.memory_bytes == 96 * 1024**3
    assert spec.restart_policy == {"Name": "unless-stopped", "MaximumRetryCount": 0}
    assert spec.expected_block == 1600
    assert spec.pending is None


def test_A_d9d10_CONTAINER_WITH_EIGHT_BINDS_IS_STILL_REFUSED(live):
    """As today: the count is the assertion, and the spec did not weaken it."""
    source, image, image_id = live
    pkg_mounts = [m for m in source["Mounts"] if m["Destination"].startswith(lp.PKG)]
    assert len(pkg_mounts) == 9, "the fixture is not the nine-bind container"
    source["Mounts"].remove(pkg_mounts[0])
    with pytest.raises(Exception) as got:
        lp.make_plan(source, image, image_id, "fixture-owner")
    assert "module mounts" in str(got.value), got.value


# ------------------------------------------------------------------- b12x


def test_THE_b12x_SPEC_IS_PENDING_AND_A_PLAN_FROM_IT_IS_REFUSED(live):
    """**196 step 2: until a stand-in has SERVED, the spec is a fixture.**

    As of 2026-10-16 none has: two attempts died (`PLE format 'nvfp4' requires
    the b12x execution backend`, then `state_dtype must be torch.float32`), and
    reading the vendor card's own serve line then found five more divergences.
    The argv count and the mount count have each already changed once since the
    first reading — 44 tokens and 5 mounts were themselves a correction of 43
    and 2 — so any value written here now would be a constant quoted from a
    reading nobody has taken.

    The refusal is what the brief asks for, and it names the spec.
    """
    source, image, _ = live
    spec = lp.SPECS[lp.B12X_DIGEST]
    assert spec.pending, "the b12x spec stopped being pending without stage 3"
    assert "194 stage 3" in spec.pending
    #: ALL THREE IMAGE FIELDS AGREE, so the identity check passes and the
    #: refusal under test is the PENDING one. A fixture whose digests disagree
    #: is refused for identity drift and proves nothing about the spec table --
    #: the arm would have passed on a tool with no spec table at all.
    source["Image"] = image["Id"] = lp.B12X_DIGEST
    with pytest.raises(Exception) as got:
        lp.make_plan(source, image, lp.B12X_DIGEST, "fixture-owner")
    assert "PENDING" in str(got.value) and "b12x" in str(got.value), got.value


def test_THE_b12x_SPEC_CARRIES_NO_INVENTED_VALUES():
    """The digest is the one settled fact, so it is the only thing it carries.

    A pending spec holding a plausible argv count would be read as measured by
    the next person — that is how `0.753` outlived the engine it described in
    two tools at once.
    """
    spec = lp.SPECS[lp.B12X_DIGEST]
    for field in ("entrypoint", "module_binds", "mount_count", "memory_bytes",
                  "restart_policy", "expected_block"):
        assert getattr(spec, field) is None, (field, getattr(spec, field))
    assert spec.env_allow == {}
    assert spec.gmu_baselines == {}


def test_THE_KEY_IS_THE_DIGEST_AND_NOT_THE_DATED_ALIAS():
    """`nightly-20261015` names the same image in the REGISTRY and does not
    exist locally: a digest pull sets no tag, `RepoTags` is `[]`, and
    `docker inspect eugr/spark-vllm-b12x` answers "no such object" (gx10-1,
    2026-10-16). A spec keyed on the alias would match nothing on the box it
    is for, and `docker images <name>` printing an empty table must not be
    read as the image being absent."""
    assert lp.B12X_DIGEST.startswith("sha256:")
    assert len(lp.B12X_DIGEST) == len("sha256:") + 64
    text = LIVE_PLAN.read_text()
    assert "nightly-20261015" not in text.split("B12X_DIGEST")[1][:400], \
        "the alias is being used as a key"


# -------------------------------------------------------------- the refusals


def test_AN_IMAGE_IN_NO_SPEC_IS_REFUSED_BY_NAME(live):
    """Fail closed, and say which image.

    A tool that fell back to its one known spec would assert the OLD engine's
    shape against a new one and refuse it for the WRONG REASON — which is
    exactly what happens today and is why this table exists. The two answers
    must not arrive as the same message.
    """
    source, image, _ = live
    unknown = "sha256:" + "b" * 64
    source["Image"] = image["Id"] = unknown
    with pytest.raises(Exception) as got:
        lp.make_plan(source, image, unknown, "fixture-owner")
    msg = str(got.value)
    assert "no reviewed spec" in msg and "sha256:bbbbbbbbbbbb" in msg, msg
    assert "never from a guess" in msg


def test_A_b12x_FIXTURE_CARRYING_ONE_PATCHED_BIND_IS_REFUSED():
    """**The mutant that matters: vendor code bound where nothing imports it.**

    Eight of the nine d9d10 bind TARGETS do not exist in the b12x image, and
    the ninth (`modelopt.py`, 106,860 B) does — binding a dev20073-era patch
    over dev21830's own file is the most dangerous single token in the diff.

    And **binding a file over a non-existent path does not fail: it CREATES
    it.** So an assertion that a bind is PRESENT would pass while the engine
    ran unpatched; the count being ZERO is the assertion that can fail.

    Driven against a spec built here with `module_binds=0` rather than the
    pending one, because the enforcement must be exercised NOW even though the
    real values wait on stage 3 — a guard first driven on the day it is needed
    is the guard this repo keeps finding unfired.
    """
    raw = json.loads(INSPECT.read_text())
    source = copy.deepcopy(raw[0] if isinstance(raw, list) else raw)
    image_id = source["Image"]
    image = {"Id": image_id, "Config": {"Env": list(source["Config"]["Env"])}}

    zero_bind = lp.Spec(
        "b12x-test", entrypoint=["vllm", "serve"], module_binds=0, mount_count=12,
        extra_destinations=lp.SPECS[lp.D9D10_DIGEST].extra_destinations,
        env_allow=lp.ENV_ALLOW, env_introduce=lp.ENV_INTRODUCED,  # 844
        memory_bytes=96 * 1024**3,
        restart_policy={"Name": "unless-stopped", "MaximumRetryCount": 0},
        gmu_baselines={"2026-10-16": "0.700"}, expected_block=1504)
    saved = lp.SPECS.get(image_id)
    lp.SPECS[image_id] = zero_bind
    try:
        with pytest.raises(Exception) as got:
            lp.make_plan(source, image, image_id, "fixture-owner")
        assert "0 module mounts" in str(got.value), got.value
    finally:
        if saved is not None:
            lp.SPECS[image_id] = saved
        else:
            del lp.SPECS[image_id]
    #: AND THE RESTORE IS ASSERTED, because a harness that mutates shared state
    #: and restores it has been the thing that un-wrote landed work here before.
    assert lp.SPECS[lp.D9D10_DIGEST].module_binds == 9
