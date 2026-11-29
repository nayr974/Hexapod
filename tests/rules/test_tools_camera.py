"""The camera family: fetch, downscale, describe, and every way it fails soft.

Task 12 Part C.1 and `docs/rules/archive/tools-rrrobot-2026-09-06.md` section 3. The rule under test
in almost every case is the one carried verbatim from `camera.py:1-11`
(2026-06-09): "Fail-soft: a dict with `ok=False` + reason, never a raised
exception (the model decides whether to retry / narrate)." A blind camera is a
fact for the model.

Everything is offline: the Pi is an `httpx.MockTransport` and Tier A is a
scripted gateway that records the request it was given. The one live check is
`bench/12/partC/camera_live.py`, run once against the real Pi and the real
engine and recorded in `bench/12/partC/01-camera-live.txt`.
"""

from __future__ import annotations

import asyncio
import dataclasses
import io
import time

import httpx
import pytest
from brain.gateway import Completion, Usage
from brain.gateway.types import count_images
from brain.tools import ToolContext, ToolRegistry
from brain.tools import camera as camera_tool
from brain.tools.config import ToolsConfig

from brain import speech_onset
from tests.rules.live_state import no_live_state_dir  # noqa: F401

pytestmark = pytest.mark.asyncio


# --------------------------------------------------------------------------
# doubles
# --------------------------------------------------------------------------


def jpeg(width: int = 1920, height: int = 1080, mode: str = "RGB") -> bytes:
    """A real JPEG (or PNG, for the mode cases) of the given size."""
    from PIL import Image

    image = Image.new(mode, (width, height), color=(40, 90, 140) if mode == "RGB" else 128)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG" if mode in ("RGBA", "P") else "JPEG")
    return buffer.getvalue()


class ScriptedGateway:
    """Records every `complete` request; answers with `text` or raises."""

    def __init__(self, text: str = "A desk, a lamp, and one person.", error=None) -> None:
        self.text = text
        self.error = error
        self.requests: list[object] = []

    async def complete(self, req):
        self.requests.append(req)
        if self.error is not None:
            raise self.error
        return Completion(
            text=self.text,
            usage=Usage(prompt_tokens=1200, cached_tokens=0, completion_tokens=30),
            finish_reason="stop",
        )


def transport_for(response: httpx.Response | Exception) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if isinstance(response, Exception):
            raise response
        return response

    return httpx.MockTransport(handler)


def config(**overrides) -> ToolsConfig:
    return dataclasses.replace(ToolsConfig.from_env({}), **overrides)


def build(transport, **overrides):
    cfg = config(**overrides)
    return camera_tool.build(cfg, transport=transport)[0], cfg


async def run(tool, arguments, gateway):
    return await tool.executor(arguments, ToolContext(gateway=gateway, run_id="r1"))


# --------------------------------------------------------------------------
# the tool's own shape
# --------------------------------------------------------------------------


async def test_the_tool_is_one_read_only_no_required_argument_tool():
    tool, _ = build(transport_for(httpx.Response(200, content=jpeg())))
    assert tool.name == "camera"
    assert tool.family == "camera"
    assert tool.read_only is True
    assert tool.parameters["required"] == []
    assert tool.parameters["additionalProperties"] is False
    spec = tool.spec()
    assert spec["type"] == "function"
    assert spec["function"]["name"] == "camera"


async def test_the_description_no_longer_promises_a_base64_jpeg():
    """`docs/rules/archive/tools-rrrobot-2026-09-06.md` T8's rule: a stale description is a lie."""
    tool, _ = build(transport_for(httpx.Response(200, content=jpeg())))
    assert "base64" not in tool.description.lower()
    assert "describ" in tool.description.lower() or "description" in tool.description.lower()


# --------------------------------------------------------------------------
# the happy path
# --------------------------------------------------------------------------


async def test_one_frame_is_fetched_downscaled_and_described():
    gateway = ScriptedGateway("Ryan at the desk, the lamp is on.")
    tool, _ = build(transport_for(httpx.Response(200, content=jpeg())))
    result = await run(tool, {}, gateway)
    assert result["ok"] is True
    assert result["description"] == "Ryan at the desk, the lamp is on."
    assert "1920x1080 -> 640x360" in result["frame"]


async def test_the_frame_reaches_the_tier_as_one_image_part_at_priority_zero():
    gateway = ScriptedGateway()
    tool, cfg = build(transport_for(httpx.Response(200, content=jpeg())))
    await run(tool, {}, gateway)
    req = gateway.requests[0]
    assert req.tier == "b"
    assert req.priority == 0
    assert req.thinking is False
    assert req.deadline_s == cfg.camera_deadline_s
    assert req.max_tokens == cfg.camera_max_tokens
    # One image part, which is inside the gateway's four (`MAX_IMAGES`).
    assert count_images(req.messages) == 1
    parts = req.messages[1]["content"]
    assert parts[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


async def test_the_question_argument_becomes_the_prompt_and_the_default_fills_in():
    gateway = ScriptedGateway()
    tool, _ = build(transport_for(httpx.Response(200, content=jpeg())))
    await run(tool, {"question": "is the lamp on?"}, gateway)
    assert gateway.requests[0].messages[1]["content"][0]["text"] == "is the lamp on?"
    await run(tool, {}, gateway)
    assert gateway.requests[1].messages[1]["content"][0]["text"] == camera_tool.DEFAULT_QUESTION


# --------------------------------------------------------------------------
# the tier policy (task 12, closing addition 2)
# --------------------------------------------------------------------------


async def test_the_default_look_goes_to_tier_b():
    """The decision, verbatim: "the camera tool runs on Tier B by default,
    which is a vision model and is the tier the plan gives the scene gist
    (REWRITE-PLAN 6.4)" -- `REWRITE-PLAN.md:637`, "Scene gist and enrichment
    on Tier B, as today"."""
    assert ToolsConfig.from_env({}).camera_tier == "b"
    gateway = ScriptedGateway()
    tool, _ = build(transport_for(httpx.Response(200, content=jpeg())))
    result = await run(tool, {}, gateway)
    assert gateway.requests[0].tier == "b"
    assert result["tier"] == "b"
    assert "on tier b" in result["frame"]


async def test_detail_true_is_the_only_thing_that_routes_to_tier_a():
    """"Tier A vision only when the tool is called with a detail flag the
    prompt reserves for explicit requests."

    A literal `true` and nothing else: the model writes `"detail": "false"`
    and `"detail": 0` often enough that a truthy test would route half the
    ordinary looks to the tier this policy exists to keep them off.
    """
    gateway = ScriptedGateway()
    tool, _ = build(transport_for(httpx.Response(200, content=jpeg())))
    assert (await run(tool, {"detail": True}, gateway))["tier"] == "a"
    for not_detail in ({}, {"detail": False}, {"detail": "true"}, {"detail": 1},
                       {"detail": None}, {"detail": "false"}):
        assert (await run(tool, not_detail, gateway))["tier"] == "b", not_detail
    assert [r.tier for r in gateway.requests] == ["a", "b", "b", "b", "b", "b", "b"]


async def test_both_tiers_are_knobs_and_a_bad_value_is_the_default():
    """`BRAIN_CAMERA_TIER` / `BRAIN_CAMERA_DETAIL_TIER`. A typo would send
    every look at a tier `GatewayConfig.for_tier` has no config for, so it is
    refused at the knob rather than at the call."""
    assert ToolsConfig.from_env({"BRAIN_CAMERA_TIER": "a"}).camera_tier == "a"
    assert ToolsConfig.from_env({"BRAIN_CAMERA_TIER": " B "}).camera_tier == "b"
    assert ToolsConfig.from_env({"BRAIN_CAMERA_TIER": "tier-b"}).camera_tier == "b"
    assert ToolsConfig.from_env({"BRAIN_CAMERA_DETAIL_TIER": "b"}).camera_detail_tier == "b"
    gateway = ScriptedGateway()
    tool, _ = build(transport_for(httpx.Response(200, content=jpeg())),
                    camera_tier="a", camera_detail_tier="b")
    assert (await run(tool, {}, gateway))["tier"] == "a"
    assert (await run(tool, {"detail": True}, gateway))["tier"] == "b"


async def test_the_request_shape_is_the_same_on_either_tier():
    """`gateway._body` does not branch on `tier` at all, so the only thing
    `detail` changes is where the identical request is posted. Asserted here
    against the messages the tool builds, because that is what the tool
    controls."""
    gateway = ScriptedGateway()
    tool, cfg = build(transport_for(httpx.Response(200, content=jpeg())))
    await run(tool, {"question": "what is on the desk?"}, gateway)
    await run(tool, {"question": "what is on the desk?", "detail": True}, gateway)
    b, a = gateway.requests
    assert (b.tier, a.tier) == ("b", "a")
    assert b.messages == a.messages
    assert count_images(b.messages) == count_images(a.messages) == 1
    for req in (b, a):
        assert req.priority == 0
        assert req.thinking is False
        assert req.deadline_s == cfg.camera_deadline_s
        assert req.max_tokens == cfg.camera_max_tokens
    assert a.tags["detail"] == "1" and b.tags["detail"] == "0"


async def test_detail_is_an_optional_boolean_in_the_schema():
    tool, _ = build(transport_for(httpx.Response(200, content=jpeg())))
    detail = tool.parameters["properties"]["detail"]
    assert detail["type"] == "boolean"
    assert "detail" not in tool.parameters["required"]
    assert tool.parameters["additionalProperties"] is False
    # and the schema still renders into an OpenAI function definition whole
    assert tool.spec()["function"]["parameters"]["properties"]["detail"] == detail


async def test_the_description_carries_the_decisions_two_conditions_and_its_ban():
    """The decision: "The tool description says the camera is for when the
    user asks about what is visible or the room block is older than the
    freshness window, never to decorate an answer."

    The freshness window is `blocks.ROOM_FRESH_S`, 360 s, and the description
    names the number rather than gesturing at it -- the model can see the
    window has passed, because past it its own `Room model (live)` block says
    so in those words.
    """
    from brain.context.blocks import ROOM_FRESH_S

    tool, _ = build(transport_for(httpx.Response(200, content=jpeg())))
    text = tool.description.lower()
    assert "asks about what is visible" in text
    assert "room model" in text and "stale" in text
    assert str(int(ROOM_FRESH_S)) in tool.description, "name the freshness window"
    assert "decorate an answer" in text
    assert "detail=true" in text


async def test_the_camera_is_announced_before_it_runs():
    """Closing addition 3: `expected_s` over `SLOW_TOOL_S`, so the engine
    speaks a line if the model gave none. Part C measured the describe call at
    6.7-14.2 s live."""
    from brain.tools import SLOW_TOOL_S

    tool, _ = build(transport_for(httpx.Response(200, content=jpeg())))
    assert tool.expected_s > SLOW_TOOL_S
    assert tool.announced is True
    assert tool.spoken_placeholder == "Let me take a look."


# --------------------------------------------------------------------------
# the fetch
# --------------------------------------------------------------------------


async def test_the_bearer_is_sent_when_there_is_one_and_the_method_is_get():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, content=jpeg(64, 64))

    tool, _ = build(httpx.MockTransport(handler), token="s3cret")
    await run(tool, {}, ScriptedGateway())
    assert seen[0].method == "GET"
    assert seen[0].headers["authorization"] == "Bearer s3cret"

    seen.clear()
    tool, _ = build(httpx.MockTransport(handler), token="")
    await run(tool, {}, ScriptedGateway())
    assert "authorization" not in seen[0].headers


async def test_the_fetch_line_names_the_frame_the_url_and_how_long_it_took(caplog):
    """Task 31: the ETag, and the fetch time on the same line.

    The ETag settles WHICH frame the tool looked at, against the sequence
    perception records for the same instant. The milliseconds settle what the
    route costs: this tool has always pulled the Pi over Wi-Fi
    (results 15 B: RTT p50 51.72 ms, max 2,107) while perception pulls the same
    endpoint over the head link (21.06 ms, max 235), and moving it is one env
    value -- so the same instrument has to read on both sides of the move.
    """
    import logging

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=jpeg(64, 64),
                              headers={"ETag": '"6aa488c3-j102793"'})

    tool, _ = build(httpx.MockTransport(handler))
    with caplog.at_level(logging.INFO, logger="brain.tools.camera"):
        await run(tool, {}, ScriptedGateway())

    line = next(r.getMessage() for r in caplog.records
                if "camera tool fetched frame" in r.getMessage())
    assert 'etag="6aa488c3-j102793"' in line
    assert "fetch_ms=" in line
    # One value, a real duration, and the URL it belongs to.
    ms = float(line.split("fetch_ms=")[1].split()[0])
    assert 0.0 <= ms < 5_000.0
    assert "url=http" in line


# --------------------------------------------------------------------------
# the downscale
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ((1920, 1080), (640, 360)),
        ((1080, 1920), (360, 640)),
        ((640, 640), (640, 640)),
        ((320, 240), (320, 240)),  # already inside the box: not upscaled
    ],
)
async def test_the_longest_edge_lands_on_640(source, expected):
    out, (src_w, src_h, w, h) = camera_tool.downscale(
        jpeg(*source), max_px=640, quality=85
    )
    assert (src_w, src_h) == source
    assert (w, h) == expected
    assert out.startswith(b"\xff\xd8")  # a JPEG, whatever went in


async def test_a_png_with_alpha_comes_out_as_rgb_jpeg():
    out, (_, _, w, h) = camera_tool.downscale(jpeg(800, 600, "RGBA"), max_px=640, quality=85)
    assert out.startswith(b"\xff\xd8")
    assert (w, h) == (640, 480)


async def test_the_downscale_is_what_makes_the_frame_small():
    """The whole reason for the rule (`DESIGN-SUMMARY.md:467`)."""
    big = jpeg(1920, 1080)
    small, _ = camera_tool.downscale(big, max_px=640, quality=85)
    assert len(small) < len(big)


# --------------------------------------------------------------------------
# every failure is a result
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("response", "fragment"),
    [
        (httpx.Response(404, content=b"nope"), "camera returned HTTP 404"),
        (httpx.Response(500, content=b""), "camera returned HTTP 500"),
        (httpx.Response(200, content=b""), "camera returned an empty frame"),
        (httpx.Response(200, content=b"x" * 5000), "frame too large"),
        (httpx.ConnectError("connection refused"), "camera unreachable"),
        (httpx.ReadTimeout("timed out"), "camera unreachable"),
    ],
)
async def test_a_failed_fetch_is_a_result_body(response, fragment):
    tool, _ = build(transport_for(response), camera_max_bytes=4000)
    result = await run(tool, {}, ScriptedGateway())
    assert result["ok"] is False
    assert fragment in result["error"]


async def test_a_frame_that_will_not_decode_is_a_result_body():
    tool, _ = build(transport_for(httpx.Response(200, content=b"not a jpeg at all")))
    result = await run(tool, {}, ScriptedGateway())
    assert result["ok"] is False
    assert "would not decode" in result["error"]


async def test_a_failing_describe_call_is_a_result_body():
    tool, _ = build(transport_for(httpx.Response(200, content=jpeg(320, 240))))
    result = await run(tool, {}, ScriptedGateway(error=RuntimeError("tier a is down")))
    assert result["ok"] is False
    assert "could not look" in result["error"]
    assert "tier a is down" in result["error"]


async def test_an_empty_description_is_a_result_body():
    tool, _ = build(transport_for(httpx.Response(200, content=jpeg(320, 240))))
    result = await run(tool, {}, ScriptedGateway(text="   "))
    assert result["ok"] is False
    assert "no description" in result["error"]


async def test_no_gateway_is_a_result_body_and_no_frame_is_fetched():
    fetched = []

    def handler(request: httpx.Request) -> httpx.Response:
        fetched.append(request)
        return httpx.Response(200, content=jpeg(64, 64))

    tool, _ = build(httpx.MockTransport(handler))
    result = await tool.executor({}, ToolContext(gateway=None))
    assert result == {"ok": False, "error": "camera unavailable (no model gateway)"}
    assert fetched == []


# --------------------------------------------------------------------------
# through the registry
# --------------------------------------------------------------------------


async def test_through_the_registry_a_slow_camera_is_a_timeout_result():
    """`docs/rules/archive/tools-rrrobot-2026-09-06.md` T3: RRRobot has no per-tool timeout; this
    does."""
    import asyncio

    tool, _ = build(transport_for(httpx.Response(200, content=jpeg(64, 64))))
    slow = tool.__class__(
        name=tool.name,
        description=tool.description,
        parameters=tool.parameters,
        executor=_never_returns,
        timeout_s=0.05,
        family=tool.family,
        read_only=True,
    )
    registry = ToolRegistry()
    registry.register_family("camera", [slow])
    result = await registry.execute("camera", "{}", ToolContext())
    assert result.ok is False
    assert result.timed_out is True
    assert "timed out after 0.05 s" in result.error
    assert isinstance(result.result, dict) and "error" in result.result
    await asyncio.sleep(0)


async def _never_returns(arguments, ctx):
    import asyncio

    await asyncio.sleep(30)


async def test_the_result_is_json_serialisable_for_the_tool_message():
    """`ToolResult.content` is what the model reads; it must not raise."""
    tool, _ = build(transport_for(httpx.Response(200, content=jpeg(320, 240))))
    registry = ToolRegistry()
    registry.register_family("camera", [tool])
    result = await registry.execute("camera", "{}", ToolContext(gateway=ScriptedGateway()))
    assert result.ok is True
    body = result.content()
    assert "description" in body
    assert "base64" not in body


# --------------------------------------------------------------------------
# task 88 B.1: the detailed description, and the one placeholder left open
# --------------------------------------------------------------------------


async def test_the_describe_prompt_asks_for_a_thorough_description_question_first():
    """**TASK 88 PART B.1.** Ryan, 2026-09-24, verbatim: "I think the camera
    tool should return a much more detailed description."

    The order is the part that is easy to lose in a later edit and expensive
    when it goes: a person who asks "is the lamp on?" waits through the whole
    look for three words, and the reply the brain speaks is built from the
    front of this text. So the prompt says ANSWER IT FIRST, and this test says
    the instruction comes before the scenery in the prompt itself.
    """
    prompt = camera_tool.DESCRIBE_SYSTEM
    lowered = prompt.lower()
    assert "thoroughly" in lowered
    assert "answer it first" in lowered
    # the question-first instruction really is first: before the person/object
    # sweep it introduces.
    assert lowered.index("answer it first") < lowered.index("cover each person")
    # the sweep itself, each thing the brief named
    for asked in ("posture", "holding", "expression", "clothing",
                  "text you can read", "colours", "materials", "setting", "light"):
        assert asked in lowered, asked
    # paragraphs, not a list
    assert "rather than a list" in lowered
    # the three prohibitions survive the rewrite
    assert "only what is visible" in lowered
    assert "no preamble" in lowered
    assert "no speculation" in lowered
    assert "no commentary about the image or the camera" in lowered


async def test_the_ceiling_is_six_hundred_and_the_deadline_is_what_binds():
    """The ceiling rose with the ask; the deadline did not move, and at Tier
    B's measured rate the deadline is now the smaller of the two.

    ~20.4 tok/s (`bench/85/gx10-2/TIER-B-GIST-LATENCY.md`, 3,898 requests)
    means 600 tokens is ~29 s of decode against a 25 s deadline. A reply that
    actually ran to this ceiling on Tier B would come back as "could not look",
    not as a long description. That is recorded here rather than fixed: the
    ceiling is the model's stopping point and not a length to aim at, and the
    measurement that would justify moving the deadline is task 88 B.3's.
    """
    from brain.tools.config import DEFAULT_CAMERA_MAX_TOKENS

    tool, cfg = build(transport_for(httpx.Response(200, content=jpeg())))
    assert DEFAULT_CAMERA_MAX_TOKENS == 600
    assert cfg.camera_max_tokens == 600
    assert cfg.camera_deadline_s == 25.0
    tier_b_tok_per_s = 20.4
    assert cfg.camera_max_tokens / tier_b_tok_per_s > cfg.camera_deadline_s, (
        "if this ever stops being true the note on DEFAULT_CAMERA_MAX_TOKENS "
        "is stale and should be re-read")
    # ... and the ceiling is the one that reaches the request.
    gateway = ScriptedGateway()
    await run(tool, {}, gateway)
    assert gateway.requests[0].max_tokens == 600


async def test_the_knob_still_overrides_the_new_ceiling():
    """`BRAIN_CAMERA_MAX_TOKENS`. It is unset on this box, so the live value is
    the source value; the knob is asserted so that stays a fact about the
    environment and not about the code."""
    from brain.tools.config import ToolsConfig

    assert ToolsConfig.from_env({"BRAIN_CAMERA_MAX_TOKENS": "900"}).camera_max_tokens == 900
    assert ToolsConfig.from_env({}).camera_max_tokens == 600


async def test_the_model_facing_texts_say_what_comes_back():
    """`docs/rules/archive/tools-rrrobot-2026-09-06.md` T8: a description that no longer matches the
    result is a lie to the model, and B.1 changed the result."""
    import pathlib

    tool, _ = build(transport_for(httpx.Response(200, content=jpeg())))
    text = tool.description.lower()
    assert "detailed description" in text
    assert "answered first" in text
    assert "readable text" in text
    tools_md = pathlib.Path(__file__).resolve().parents[2] / "prompts" / "TOOLS.md"
    assert "detailed description" in tools_md.read_text(encoding="utf-8").lower()


# ==========================================================================
# BRIEF 430: the duration the model reads is DERIVED from the tool's own looks
# ==========================================================================
#
# The median `look_ms` of the last 20 successful `camera` rows in
# `tool_calls`, whole seconds, floor 2, read ONCE at boot above the seal; no
# row says "a few seconds". The tool description and the rendered
# `prompts/TOOLS.md` take the same phrase, and `expected_s` the same median.
# Every store here is a fixture under `tmp_path`.

PROMPTS_ROOT = __import__("pathlib").Path(__file__).resolve().parents[2] / "prompts"


@pytest.fixture()
def look_store(tmp_path):
    from brain.store import Store

    #: NOT `hexapod.db`: this box must never hold a file by that name.
    with Store.open(tmp_path / "test-430.db") as handle:
        yield handle


def seed_look(store, look_ms, *, ok=True, error=None, name="camera"):
    """One `tool_calls` row shaped the way the engine writes it."""
    if ok:
        result = {"ok": True, "description": "a lighthouse lamp", "tier": "b",
                  "look_ms": look_ms}
    else:
        result = camera_tool.aborted_result({}, look_ms=look_ms)
    store.append("tool_calls", {"run_id": "r430", "name": name,
                                "arguments": {}, "result": result,
                                "ms": look_ms + 150, "error": error},
                 writer="test")


def rendered_tools_md(look_ms):
    """`prompts/TOOLS.md` as the boot seal renders it, with this look median."""
    from brain.context.bootstrap import load_bootstrap, render_bootstrap

    files = [f for f in load_bootstrap(PROMPTS_ROOT, state_dir=PROMPTS_ROOT / "_none")
             if f.name == "TOOLS"]
    assert files, "prompts/TOOLS.md loads"
    return render_bootstrap(files, camera_tool.prompt_variables(look_ms))


async def test_430_the_rendered_texts_carry_no_token():
    """No `__` token in the description the model is handed, and no unfilled
    variable in the TOOLS.md it reads, with or without a measurement."""
    tools_md = (PROMPTS_ROOT / "TOOLS.md").read_text(encoding="utf-8")
    assert "__" not in camera_tool.DESCRIPTION
    assert "__" not in tools_md
    for look_ms in (None, 7_400.0):
        tool = camera_tool.build(config(), transport=transport_for(
            httpx.Response(200, content=jpeg())), look_ms=look_ms)[0]
        assert "__" not in tool.description
        body = rendered_tools_md(look_ms)
        assert "__" not in body
        assert "{{" not in body and "}}" not in body
    assert not hasattr(camera_tool, "LOOK_S_PLACEHOLDER")


async def test_430_no_look_recorded_says_a_few_seconds(look_store):
    """0 rows (and rows that are not a successful look) yield the words."""
    assert camera_tool.look_median_ms(look_store) is None
    seed_look(look_store, 9_000, ok=False)              # an aborted look
    seed_look(look_store, 9_000, error="timed out")     # a failed call
    seed_look(look_store, 9_000, name="web_search")     # not the camera
    median = camera_tool.look_median_ms(look_store)
    assert median is None
    tool = camera_tool.build(config(), transport=transport_for(
        httpx.Response(200, content=jpeg())), look_ms=median)[0]
    assert "takes a few seconds and the person waits" in tool.description
    body = rendered_tools_md(median)
    assert body.count("a few seconds") == 2, "the table row and the Camera section"


async def test_430_twenty_rows_yield_their_median(look_store):
    """The LAST 20 successful looks, whole seconds: older and failed rows do
    not count."""
    for _ in range(5):
        seed_look(look_store, 60_000)                   # older than the last 20
    looks = [3_000 + 500 * i for i in range(20)]        # 3.0 .. 12.5 s
    for i, ms in enumerate(looks):
        seed_look(look_store, ms)
        if i % 4 == 0:
            seed_look(look_store, 90_000, ok=False)     # aborts interleaved
    median = camera_tool.look_median_ms(look_store)
    assert median == 7_750.0                            # (7500 + 8000) / 2
    assert camera_tool.look_seconds(median) == 8
    tool = camera_tool.build(config(), transport=transport_for(
        httpx.Response(200, content=jpeg())), look_ms=median)[0]
    assert "takes about 8 seconds and the person waits" in tool.description
    assert rendered_tools_md(median).count("about 8 seconds") == 2
    # The floor: a look faster than two seconds still says two.
    assert camera_tool.look_seconds(400.0) == 2


async def test_430_expected_s_follows_the_median_and_defaults_to_6_7(look_store):
    """(2): the announce rule reads the same median; 6.7 when nothing is
    recorded. Either way the camera stays over `SLOW_TOOL_S`."""
    from brain.tools import SLOW_TOOL_S

    def expected(look_ms):
        return camera_tool.build(config(), transport=transport_for(
            httpx.Response(200, content=jpeg())), look_ms=look_ms)[0].expected_s

    assert expected(camera_tool.look_median_ms(look_store)) == 6.7
    for ms in [11_000] * 20:
        seed_look(look_store, ms)
    assert expected(camera_tool.look_median_ms(look_store)) == 11.0
    assert expected(400.0) == 2.0 > SLOW_TOOL_S


async def test_430_the_assembler_seals_the_phrase_it_was_handed(tmp_path):
    """The bootstrap the prefix is aligned on carries the phrase, rendered once
    at construction; a later store change does not reach it."""
    from brain.context.assembly import ContextAssembler

    def words(text):
        # `test_context.stub_tokens`' convention: deterministic, reaches 1,600.
        return int(round(len(text.split()) / 0.75))

    asm = ContextAssembler(PROMPTS_ROOT, block=1600, count_tokens=words,
                           prompt_vars=camera_tool.prompt_variables(5_200.0))
    assert asm.bootstrap_prefix.count("about 5 seconds") == 2
    assert "{{" not in asm.bootstrap_prefix
    aligned = asm.align()
    assert aligned.tokens_after % 1600 == 0, "the seal still lands on the block"
    bare = ContextAssembler(PROMPTS_ROOT, block=1600, count_tokens=words)
    assert bare.bootstrap_prefix.count("a few seconds") >= 2
    assert "{{" not in bare.bootstrap_prefix


# ==========================================================================
# TASK 93 PART B.1: the look is called off when the person starts to speak
# ==========================================================================
#
# THE SEQUENCE IS THE SUBJECT, NOT THE PREDICATES. The abort is a composition
# -- he speaks, the state says so, the request is cancelled, a result body
# comes back, and the turn that called the tool still has something to say --
# and a test per predicate would pass with the composition broken. Each case
# below walks the whole of it through the real executor.
#
# THE ONSET CHANNEL IS THE REAL ONE. `speech_onset.OnsetWriter` is the object
# `gateway_voice/vad.py:278` calls on every onset and `turn/engine.py` clears
# at the run's terminal; the fixture points it at the case's own tmp directory
# and swaps it back, so nothing here can read or write the live robot's state.


@pytest.fixture()
def onset(tmp_path):
    """The gateway's own onset writer, pointed at this case's tmp directory."""
    writer = speech_onset.OnsetWriter(str(tmp_path / "speech-onset.json"))
    writer.start()
    previous = speech_onset.set_writer(writer)
    try:
        yield writer
    finally:
        speech_onset.set_writer(previous)


def he_speaks(writer, session_id: str = "reachy") -> None:
    """One onset, exactly as `vad.py:278` delivers one."""
    now = time.time()
    writer.note_onset(first_voiced_wall=now - 0.096, open_wall=now, session_id=session_id)


class SlowGateway:
    """A describe call that would run to its deadline, and says if it was cut.

    The live shape it stands in for is Part C's measurement of the Tier A look
    at **6.7-14.2 s** with a 25 s deadline behind it. Nothing here sleeps for
    that long: the point is only that the call has not returned when the mouth
    opens, which is every case this part is about.
    """

    def __init__(self) -> None:
        self.requests: list[object] = []
        self.started = asyncio.Event()
        self.cancelled = False
        self.returned = False

    async def complete(self, req):
        self.requests.append(req)
        self.started.set()
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        self.returned = True
        return Completion(
            text="the look nobody interrupted",
            usage=Usage(prompt_tokens=1200, cached_tokens=0, completion_tokens=30),
            finish_reason="stop",
        )


async def test_a_look_in_flight_is_called_off_at_onset_and_the_turn_still_answers(onset):
    """[B.1] **THE WHOLE SEQUENCE.** A look is out on the tier, Ryan starts to
    speak, the request is cancelled, and what comes back is a result body the
    calling turn can answer from -- not an exception, not a timeout, and not
    25 s of deadline.

    The last assertion is the one the part exists for: `ToolResult.error` is
    None, so this is a RESULT and the run's tool loop carries on and replies.
    A turn that asked "what can you see?" and gets a tool error is worse than
    one that gets a short honest line, and this line is one the model can say
    as it stands.
    """
    gateway = SlowGateway()
    tool, _ = build(transport_for(httpx.Response(200, content=jpeg())))
    registry = ToolRegistry()
    registry.register_family("camera", [tool])
    call = asyncio.create_task(
        registry.execute("camera", "{}", ToolContext(gateway=gateway, run_id="r1"))
    )
    await asyncio.wait_for(gateway.started.wait(), 5)

    he_speaks(onset)
    result = await asyncio.wait_for(call, 5)

    assert gateway.cancelled is True, "the request on the tier was cancelled"
    assert gateway.returned is False
    assert result.result["ok"] is False
    assert result.result["error"] == camera_tool.ABORTED_ERROR
    assert result.result[camera_tool.REASON_ABORTED_VOICE] is True, (
        "the gist's word, so one query over the ledger finds both consumers")
    assert result.error is None, (
        "a result body and not an error: the turn answers from what it has")
    assert result.ms < 5_000, "and it came back in a tick, not at the deadline"


async def test_the_looks_own_turn_is_not_an_interruption(onset):
    """[B.1] **THE FAULT THIS WOULD BE WITHOUT THE `seq` RULE.**

    The tool is called inside a run that Ryan's own utterance started, and
    `speech_onset`'s state stays busy for the whole of that run -- the end
    point is `END_FINAL` by default (`BRAIN_SPEECH_ONSET_END` is unset on the
    running brain), and the run's terminal is after the tool loop, not before
    it. An abort keyed on `busy` would therefore fire on EVERY look ever taken,
    with a plausible reason on every row.

    Here the state is busy from the turn's own onset and nothing else happens:
    the look completes and the description comes back.
    """
    he_speaks(onset)
    assert onset.snapshot()["busy_effective"] is True, "the turn's own onset, still standing"

    gateway = ScriptedGateway("Ryan at the desk, the lamp is on.")
    tool, _ = build(transport_for(httpx.Response(200, content=jpeg())))
    result = await run(tool, {}, gateway)

    assert result["ok"] is True
    assert result["description"] == "Ryan at the desk, the lamp is on."
    assert camera_tool.REASON_ABORTED_VOICE not in result
    assert len(gateway.requests) == 1, "the describe call was sent, not withheld"


async def test_a_quiet_room_never_calls_a_look_off(onset):
    """[B.1] The other direction, on the live channel: nobody speaks at all, so
    the watcher runs for the length of the call and decides nothing."""
    gateway = ScriptedGateway()
    tool, _ = build(transport_for(httpx.Response(200, content=jpeg())))
    result = await run(tool, {}, gateway)

    assert result["ok"] is True
    assert onset.snapshot()["busy_effective"] is False


async def test_an_onset_inside_the_fetch_stops_the_describe_being_sent_at_all(onset):
    """[B.1] `speech_onset`'s own header asks for both halves -- "do not submit
    a clip once he has begun to speak, and abort one already running". The
    fetch and the decode are 100-200 ms he can start talking inside, and a
    request never sent costs the tier nothing at all.
    """
    gateway = ScriptedGateway()

    def handler(request: httpx.Request) -> httpx.Response:
        he_speaks(onset)
        return httpx.Response(200, content=jpeg())

    tool, _ = build(httpx.MockTransport(handler))
    result = await run(tool, {}, gateway)

    assert result["ok"] is False
    assert result["error"] == camera_tool.ABORTED_ERROR
    assert result["look_ms"] == 0
    assert gateway.requests == [], "nothing was sent to the tier"


async def test_an_onset_channel_that_is_off_never_aborts_a_look(onset):
    """[B.1] `BRAIN_SPEECH_ONSET=0`, a writer that never started, a snapshot
    that raises: every unknown is NOT BUSY, which is `speaking_verdict`'s rule
    and `OnsetReader.read`'s. The failure that matters is a look that is never
    taken."""
    off = speech_onset.OnsetWriter(enabled=False)
    busy, seq, state = camera_tool.onset_state(off)
    assert (busy, seq) == (False, None)
    assert state["reason"] == camera_tool.NOT_BUSY_OFF

    class Broken:
        def snapshot(self):
            raise RuntimeError("the writer went away mid-read")

    busy, seq, state = camera_tool.onset_state(Broken())
    assert (busy, seq) == (False, None)
    assert state["reason"] == camera_tool.NOT_BUSY_UNREADABLE
    assert camera_tool.is_new_onset(True, 4, None) is False, (
        "no baseline is no discrimination, and it fails towards taking the look")
