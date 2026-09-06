"""The camera family: fetch, downscale, describe, and every way it fails soft.

Task 12 Part C.1 and `docs/rules/tools.md` section 3. The rule under test in
almost every case is the one carried verbatim from `camera.py:1-11`
(2026-06-09): "Fail-soft: a dict with `ok=False` + reason, never a raised
exception (the model decides whether to retry / narrate)." A blind camera is a
fact for the model.

Everything is offline: the Pi is an `httpx.MockTransport` and Tier A is a
scripted gateway that records the request it was given. The one live check is
`bench/12/partC/camera_live.py`, run once against the real Pi and the real
engine and recorded in `bench/12/partC/01-camera-live.txt`.
"""

from __future__ import annotations

import dataclasses
import io

import httpx
import pytest
from brain.gateway import Completion, Usage
from brain.gateway.types import count_images
from brain.tools import ToolContext, ToolRegistry
from brain.tools import camera as camera_tool
from brain.tools.config import ToolsConfig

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
    """`docs/rules/tools.md` T8's rule: a stale description is a lie."""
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


async def test_the_frame_reaches_tier_a_as_one_image_part_at_priority_zero():
    gateway = ScriptedGateway()
    tool, cfg = build(transport_for(httpx.Response(200, content=jpeg())))
    await run(tool, {}, gateway)
    req = gateway.requests[0]
    assert req.tier == "a"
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
    """`docs/rules/tools.md` T3: RRRobot has no per-tool timeout; this does."""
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
