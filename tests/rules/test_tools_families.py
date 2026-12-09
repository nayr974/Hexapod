"""`register_core_families` and `ToolsConfig`: the wiring point and its knobs.

Task 12 Part C. `register_core_families(registry, *, store, gateway, config)`
is the contract Part D calls from `brain/src/brain/app.py`; what is asserted
here is that signature, what it returns, what it does when a capability is
missing, and that every knob in `deploy/brain.env.example`'s "THE TOOLS"
section is read.
"""

from __future__ import annotations

import pathlib

import pytest
from brain.tools import (
    CORE_FAMILIES,
    ToolRegistry,
    ToolsConfig,
    build_core_families,
    register_core_families,
)

REPO = pathlib.Path(__file__).resolve().parents[2]


class FakeAppConfig:
    """Stands in for `brain.app.Config`: two attributes are read off it."""

    def __init__(self, token: str = "", tools=None) -> None:
        self.token = token
        self.tools = tools


# --------------------------------------------------------------------------
# the wiring point
# --------------------------------------------------------------------------


def test_all_five_families_register_and_the_names_come_back():
    """Four until task 32 Part B added `enrolment` (`enrol_face`)."""
    registry = ToolRegistry()
    names = register_core_families(
        registry, store=object(), gateway=object(), config=FakeAppConfig()
    )
    assert names == ["camera", "deep_think", "enrolment", "memory", "web"]
    assert list(CORE_FAMILIES) == names
    assert registry.families() == ("camera", "deep_think", "enrolment", "memory", "web")
    assert registry.names() == (
        "camera",
        "deep_think",
        "enrol_face",
        #: 447: the robot takes a fact back.
        "forget_fact",
        #: 445: the robot's own "when X, do Y".
        "intend",
        "mark_moment",
        "note_curiosity",
        #: 641 (3): the memory family's second READ.
        "on_my_mind",
        #: 254: the memory family's fourth and its first READ.
        "recall_memory",
        "remember_fact",
        #: 915: he hands it a project.
        "start_project",
        #: 513: tasks with a time.
        "task",
        #: 859: his ask to think something over.
        "think_over",
        "web_fetch",
        "web_search",
    )


def test_every_tool_renders_a_well_formed_function_definition():
    registry = ToolRegistry()
    register_core_families(registry, store=object(), gateway=object(), config=FakeAppConfig())
    specs = registry.specs()
    assert len(specs) == 15, ("254 added recall_memory, 445 intend, 447 forget_fact, 513 task, "
                              "641 on_my_mind, 859 think_over, 915 start_project")
    for spec in specs:
        assert spec["type"] == "function"
        function = spec["function"]
        assert set(function) == {"name", "description", "parameters"}
        assert function["description"].strip()
        assert function["parameters"]["type"] == "object"
        assert function["parameters"]["additionalProperties"] is False


def test_the_read_only_surface_is_camera_web_and_now_memory():
    """`REWRITE-PLAN.md:471-472`, the inner-voice proposer's family.

    **254 PUT A MEMORY TOOL ON THIS SURFACE AND THAT IS THE POINT OF IT.**
    The read-only set is what a robot-started turn may call, because the
    forbidden set is about ACTS. `recall_memory` changes nothing in the
    world, so the inner voice can look something up before proposing --
    which is the case Ryan's ask covers that the automatic recall does not,
    since a proposer's turn has no utterance to retrieve against.
    """
    registry = ToolRegistry()
    register_core_families(registry, store=object(), gateway=object(), config=FakeAppConfig())
    names = [s["function"]["name"] for s in registry.specs(read_only=True)]
    #: 641 (3): `on_my_mind` reads what is on its own mind; it changes nothing.
    assert names == ["camera", "on_my_mind", "recall_memory", "web_fetch", "web_search"]


@pytest.mark.parametrize(
    ("store", "gateway", "expected"),
    [
        (object(), object(), ["camera", "deep_think", "enrolment", "memory", "web"]),
        (None, object(), ["camera", "deep_think", "web"]),
        (object(), None, ["enrolment", "memory", "web"]),
        (None, None, ["web"]),
    ],
)
def test_a_family_that_cannot_work_is_not_registered(store, gateway, expected):
    """`REWRITE-PLAN.md:494-498`: absent, rather than clean-failing per call."""
    registry = ToolRegistry()
    names = register_core_families(
        registry, store=store, gateway=gateway, config=FakeAppConfig()
    )
    assert names == expected


def test_brain_tool_families_selects_a_subset():
    config = FakeAppConfig(tools=ToolsConfig.from_env({"BRAIN_TOOL_FAMILIES": "memory,web"}))
    registry = ToolRegistry()
    names = register_core_families(
        registry, store=object(), gateway=object(), config=config
    )
    assert names == ["memory", "web"]
    assert "camera" not in registry


def test_an_unknown_family_name_is_ignored_with_a_warning(caplog):
    config = FakeAppConfig(tools=ToolsConfig.from_env({"BRAIN_TOOL_FAMILIES": "web,roon"}))
    registry = ToolRegistry()
    with caplog.at_level("WARNING"):
        names = register_core_families(
            registry, store=object(), gateway=object(), config=config
        )
    assert names == ["web"]
    assert "roon" in caplog.text


def test_registering_twice_is_idempotent():
    """A family is replaced wholesale, so a re-register leaves no duplicates."""
    registry = ToolRegistry()
    register_core_families(registry, store=object(), gateway=object(), config=FakeAppConfig())
    register_core_families(registry, store=object(), gateway=object(), config=FakeAppConfig())
    assert len(registry) == 15, ("254 added recall_memory, 445 intend, 447 forget_fact, "
                                 "513 task, 641 on_my_mind, 859 think_over, "
                                 "915 start_project")


def test_build_core_families_answers_without_a_registry():
    built = build_core_families(ToolsConfig.from_env({}))
    assert sorted(built) == ["camera", "deep_think", "enrolment", "memory", "web"]
    assert [t.name for t in built["memory"]] == [
        #: 254: the READ is first in the family's list, which is the order
        #: the model sees them in. Deliberate: a tool that answers "what do
        #: I already know" belongs before the three that write.
        "recall_memory",
        "remember_fact",
        #: 447: beside the write it takes back.
        "forget_fact",
        "mark_moment",
        "note_curiosity",
        #: 859: his ask to think something over, beside the question.
        "think_over",
        #: 915: he hands it a project, beside his ask (which is not one).
        "start_project",
        #: 641 (3): a second read, after the memory writes.
        "on_my_mind",
        #: 445: a write like the three before it.
        "intend",
        #: 513: tasks with a time, last.
        "task",
    ]


def test_the_families_do_not_close_over_the_store_or_the_gateway():
    """They arrive per call on the `ToolContext`, so a re-opened store is seen.

    The proof is that a family built with `store=None` for the *decision* still
    works when a store is handed to the executor -- which is what the memory
    tests do throughout.
    """
    registry = ToolRegistry()
    register_core_families(registry, store=object(), gateway=object(), config=FakeAppConfig())
    tool = registry.get("remember_fact")
    assert tool is not None
    assert "store" not in tool.executor.__code__.co_freevars


# --------------------------------------------------------------------------
# the knobs
# --------------------------------------------------------------------------


def test_the_defaults_are_the_documented_ones():
    cfg = ToolsConfig.from_env({})
    assert cfg.camera_url == "http://192.168.88.2:8765/camera/latest.jpg"
    assert cfg.camera_max_px == 640
    assert cfg.camera_fetch_timeout_s == 4.0
    assert cfg.camera_max_bytes == 4_000_000
    # Measured, not guessed: bench/12/partC/01-camera-live.txt.
    assert cfg.camera_deadline_s == 25.0
    # TASK 88 PART B.1, 2026-09-24: 220 -> 600. The tool's prompt now asks for
    # a thorough paragraph description (Ryan: "I think the camera tool should
    # return a much more detailed description"), and 220 would cut it off
    # mid-sentence. It is a CEILING, not a target -- see the note on
    # `DEFAULT_CAMERA_MAX_TOKENS`, which is why the deadline above and not this
    # number is what binds a long look on Tier B.
    assert cfg.camera_max_tokens == 600
    # Re-derived by the 6.1 additions of 2026-09-06: the wall cap replaces
    # Part C's deadline (the 120 s watchdog it was sized against did not in
    # fact cap a tool), and the thinking budget is vLLM's own
    # `thinking_token_budget`, measured live in
    # bench/12/deep-think-6.1/00-reasoning-stream-probe.txt.
    assert cfg.deep_think_wall_s == 180.0
    assert cfg.deep_think_thinking_budget == 1_200
    assert cfg.deep_think_max_tokens == 1_600
    assert cfg.web_fetch_timeout_s == 10.0
    assert cfg.web_max_results == 5
    # `memory` since migration 0005 widened the CHECK on `ledger.source`
    # (docs/results/12-brain-slice-3.md "Migration 0005"); `gateway` until then.
    assert cfg.memory_ledger_source == "memory"
    # Task 32 Part B. The path is empty by default, meaning "the same default
    # perception computes"; 1.5 s is rules 12's face-snapshot window and
    # `perception/faces_feed.py:STALE_S`; 600 s is rules 6's identity linger.
    assert cfg.enrolment_faces_path == ""
    assert cfg.enrolment_stale_s == 1.5
    assert cfg.enrolment_provisional_ttl_s == 600.0
    assert cfg.families == CORE_FAMILIES


def test_every_knob_is_read_from_the_environment():
    env = {
        "BRAIN_TOOL_FAMILIES": "camera, web",
        "BRAIN_CAMERA_URL": "http://10.0.0.9:9000/frame.jpg",
        "BRAIN_CAMERA_TIMEOUT_S": "2.5",
        "BRAIN_CAMERA_DEADLINE_S": "9",
        "BRAIN_CAMERA_MAX_PX": "512",
        "BRAIN_CAMERA_MAX_BYTES": "8000000",
        "BRAIN_CAMERA_MAX_TOKENS": "300",
        "BRAIN_CAMERA_JPEG_QUALITY": "70",
        "BRAIN_DEEP_THINK_WALL_S": "60",
        "BRAIN_DEEP_THINK_THINKING_BUDGET": "700",
        "BRAIN_DEEP_THINK_MAX_TOKENS": "4096",
        "BRAIN_WEB_FETCH_TIMEOUT_S": "6",
        "BRAIN_WEB_SEARCH_TIMEOUT_S": "4",
        "BRAIN_WEB_MAX_BYTES": "500000",
        "BRAIN_WEB_MAX_TEXT": "1500",
        "BRAIN_WEB_MAX_RESULTS": "8",
        "BRAIN_MEMORY_LEDGER_SOURCE": "gateway",
        "BRAIN_ENROLMENT_FACES_PATH": "/run/elsewhere/faces.json",
        "BRAIN_ENROLMENT_STALE_S": "2",
        "BRAIN_ENROLMENT_PROVISIONAL_TTL_S": "90",
        "BRAIN_TOKEN": "shhh",
    }
    cfg = ToolsConfig.from_env(env)
    assert cfg.families == ("camera", "web")
    assert cfg.camera_url == "http://10.0.0.9:9000/frame.jpg"
    assert (cfg.camera_fetch_timeout_s, cfg.camera_deadline_s) == (2.5, 9.0)
    assert (cfg.camera_max_px, cfg.camera_max_bytes) == (512, 8_000_000)
    assert (cfg.camera_max_tokens, cfg.camera_jpeg_quality) == (300, 70)
    assert (cfg.deep_think_wall_s, cfg.deep_think_max_tokens) == (60.0, 4096)
    assert cfg.deep_think_thinking_budget == 700
    assert (cfg.web_fetch_timeout_s, cfg.web_search_timeout_s) == (6.0, 4.0)
    assert (cfg.web_max_bytes, cfg.web_max_text, cfg.web_max_results) == (500_000, 1500, 8)
    assert cfg.memory_ledger_source == "gateway"
    assert cfg.enrolment_faces_path == "/run/elsewhere/faces.json"
    assert (cfg.enrolment_stale_s, cfg.enrolment_provisional_ttl_s) == (2.0, 90.0)
    assert cfg.token == "shhh"


@pytest.mark.parametrize(
    ("env", "field", "expected"),
    [
        ({"BRAIN_CAMERA_TIMEOUT_S": "not a number"}, "camera_fetch_timeout_s", 4.0),
        ({"BRAIN_CAMERA_MAX_PX": ""}, "camera_max_px", 640),
        ({"BRAIN_WEB_MAX_RESULTS": "500"}, "web_max_results", 20),
        ({"BRAIN_CAMERA_JPEG_QUALITY": "500"}, "camera_jpeg_quality", 95),
        ({"BRAIN_CAMERA_MAX_PX": "-4"}, "camera_max_px", 32),
        ({"BRAIN_CAMERA_URL": ""}, "camera_url", "http://192.168.88.2:8765/camera/latest.jpg"),
        # `PERCEPTION_FACES_PATH` is the fallback name on purpose: both env
        # files already carry it and a box should pin the path once.
        ({"PERCEPTION_FACES_PATH": "/run/p/faces.json"},
         "enrolment_faces_path", "/run/p/faces.json"),
        ({"BRAIN_ENROLMENT_STALE_S": "nope"}, "enrolment_stale_s", 1.5),
    ],
)
def test_a_nonsense_value_falls_back_rather_than_crashing_the_process(env, field, expected):
    assert getattr(ToolsConfig.from_env(env), field) == expected


def test_resolve_prefers_the_app_configs_tools_and_takes_its_token():
    tools = ToolsConfig.from_env({"BRAIN_CAMERA_MAX_PX": "480"})
    resolved = ToolsConfig.resolve(FakeAppConfig(token="from-the-app", tools=tools))
    assert resolved.camera_max_px == 480
    assert resolved.token == "from-the-app"


def test_resolve_falls_back_to_the_environment_when_the_app_has_no_tools_field():
    resolved = ToolsConfig.resolve(FakeAppConfig(token="t"), env={"BRAIN_CAMERA_MAX_PX": "480"})
    assert resolved.camera_max_px == 480
    assert resolved.token == "t"


def test_every_knob_appears_in_the_env_example():
    """The knobs are only a contract if they are written down."""
    text = (REPO / "deploy" / "brain.env.example").read_text()
    for name in (
        "BRAIN_TOOL_FAMILIES",
        "BRAIN_CAMERA_URL",
        "BRAIN_CAMERA_TIMEOUT_S",
        "BRAIN_CAMERA_DEADLINE_S",
        "BRAIN_CAMERA_MAX_PX",
        "BRAIN_CAMERA_MAX_BYTES",
        "BRAIN_CAMERA_MAX_TOKENS",
        "BRAIN_CAMERA_JPEG_QUALITY",
        "BRAIN_DEEP_THINK_WALL_S",
        "BRAIN_DEEP_THINK_THINKING_BUDGET",
        "BRAIN_DEEP_THINK_MAX_TOKENS",
        "BRAIN_WEB_FETCH_TIMEOUT_S",
        "BRAIN_WEB_SEARCH_TIMEOUT_S",
        "BRAIN_WEB_MAX_BYTES",
        "BRAIN_WEB_MAX_TEXT",
        "BRAIN_WEB_MAX_RESULTS",
        "BRAIN_MEMORY_LEDGER_SOURCE",
        # task 12, the closing additions
        "BRAIN_CAMERA_TIER",
        "BRAIN_CAMERA_DETAIL_TIER",
        "BRAIN_TOOL_REALIGN",
        "BRAIN_TOOL_REALIGN_MIN_S",
        # task 32 Part B
        "BRAIN_ENROLMENT_FACES_PATH",
        "BRAIN_ENROLMENT_STALE_S",
        "BRAIN_ENROLMENT_PROVISIONAL_TTL_S",
    ):
        assert name in text, f"{name} is not in deploy/brain.env.example"
