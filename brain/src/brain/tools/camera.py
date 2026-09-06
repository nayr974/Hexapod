"""camera: one frame on demand, downscaled, described by Tier A.

Task 12 Part C.1 and `docs/rules/tools.md` section 3 (port note:
**re-derive**). RRRobot's `camera.py` is a 4 s HTTP GET of the Reachy's debug
API that returns up to 4 MB of base64 JPEG in the tool result, which the
caller then re-injects as a follow-up user image message
(`cortex_resident.py:176-185`). Three things change here, all named in the
port note:

1. **The frame is downscaled to 640 px** before it goes anywhere.
   `DESIGN-SUMMARY.md:467`: "Camera frames on demand, downscaled to 640 px, as
   the perception doctrine already specifies". RRRobot does no downscale.
2. **The tool returns the model's description**, not the base64. The image
   part is one Tier A call *inside* the executor, so the frame never rides the
   conversation and never enters the prefix. A picture that stays in the
   transcript is a picture re-sent on every later request of the turn.
3. **The transport is a knob** (`BRAIN_CAMERA_URL`). Today it is the Pi debug
   API's `/camera/latest.jpg`, confirmed answering on 2026-09-06 --
   `bench/12/partC/00-camera-probe.txt`, HTTP 200 `image/jpeg`, 1920x1080,
   ~200 KB in 30 ms. **GET only**: that server is a `BaseHTTP` and answers
   HEAD with 501, so nothing here ever probes with HEAD.

Carried verbatim: the **fail-soft rule**. `camera.py:1-11`, initial commit
2026-06-09: "Fail-soft: a dict with `ok=False` + reason, never a raised
exception (the model decides whether to retry / narrate)." A blind camera is a
fact for the model, never an exception -- so every failure below is a result
body, and the registry's own catch-all is the second line of defence, not the
first. Also carried: the 4 s fetch timeout, the 4 MB frame cap, the three
guards (non-200, empty body, too large), and the bearer that is sent even
though the endpoint ignores it ("so it keeps working once the robot adds
auth", `docs/rules/tools.md` section 3).

**Frames on demand only.** Nothing here polls, and nothing here is called by
the scheduler. `DESIGN-SUMMARY.md` 8.

**Read-only, and the only thing sent to the robot is a GET.** `read_only=True`
matches RRRobot's `mcp_ro` membership (`camera.py:63`, "read-only: visible to
the read-only IV proposer proc").
"""

from __future__ import annotations

import asyncio
import base64
import io
import logging
import time
from collections.abc import Mapping
from typing import Any

import httpx

from .config import ToolsConfig
from .registry import Tool

log = logging.getLogger(__name__)

FAMILY = "camera"

#: The system prompt of the describe call. Short on purpose: it is sent on
#: every camera call and shares no prefix with the turn's own stable prefix,
#: so every token of it is a token nobody caches.
DESCRIBE_SYSTEM = (
    "You are the robot's eyes. Describe what is in the frame in two or three "
    "plain sentences: the people and what they are doing, the objects, the "
    "setting and the light. Report only what is visible. No preamble, no "
    "speculation, no commentary about the image or the camera."
)

#: What the model is asked when the caller asks nothing in particular.
DEFAULT_QUESTION = "What is in front of you right now?"

#: The model-facing description. RRRobot's (`camera.py:59-60`) promised "a
#: base64 JPEG so you can see what is in front of Reachy right now", which is
#: no longer true of the result, and a description that lies to the model is
#: the same bug `docs/rules/tools.md` T8 records against `web_search`.
DESCRIPTION = (
    "Look through the robot's eyes: take one frame from the camera now and "
    "return a description of what is in front of you. Use it whenever what is "
    "actually in the room would change your reply -- someone says 'look at "
    "this', asks how something looks, or you are about to guess at the "
    "surroundings. It takes a moment, so say one short line first."
)

PARAMETERS: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "question": {
            "type": "string",
            "description": (
                "Optional: what to look for, e.g. 'is the desk lamp on?'. "
                "Omit for a general description of the scene."
            ),
        }
    },
    "required": [],
    "additionalProperties": False,
}


class CameraError(Exception):
    """Raised inside this module only; every caller turns it into a result."""


async def fetch_frame(
    config: ToolsConfig, *, transport: httpx.AsyncBaseTransport | None = None
) -> bytes:
    """GET one frame. Raises `CameraError` with the model-facing message.

    The three guards are `camera.py:36-42` verbatim in behaviour: a non-200 is
    "camera returned HTTP <code>", an empty body is "camera returned an empty
    frame", and a body over the cap is "frame too large (<n> bytes)".
    """
    headers = {"Accept": "image/jpeg"}
    if config.token:
        headers["Authorization"] = f"Bearer {config.token}"
    try:
        async with httpx.AsyncClient(
            timeout=config.camera_fetch_timeout_s, transport=transport
        ) as client:
            response = await client.get(config.camera_url, headers=headers)
    except (httpx.HTTPError, OSError) as exc:
        log.warning("camera unreachable at %s: %s", config.camera_url, exc)
        raise CameraError(f"camera unreachable: {exc}") from exc
    if response.status_code != 200:
        raise CameraError(f"camera returned HTTP {response.status_code}")
    frame = response.content
    if not frame:
        raise CameraError("camera returned an empty frame")
    if len(frame) > config.camera_max_bytes:
        raise CameraError(f"frame too large ({len(frame)} bytes)")
    return frame


def downscale(
    frame: bytes, *, max_px: int, quality: int
) -> tuple[bytes, tuple[int, int, int, int]]:
    """Decode, fit the longest edge to `max_px`, re-encode JPEG. Synchronous.

    Returns the encoded bytes and `(source_w, source_h, sent_w, sent_h)`. A
    frame already inside the box is still re-encoded, so the caller gets one
    format (baseline JPEG, no EXIF, RGB) whatever the body served -- the Pi's
    frame carries a Broadcom EXIF block that nothing downstream reads.

    Called on a worker thread: Pillow's decode of a 1920x1080 JPEG is tens of
    milliseconds of CPU and the event loop is a voice path.
    """
    from PIL import Image  # imported here so `import brain.tools` stays cheap

    with Image.open(io.BytesIO(frame)) as image:
        image.load()
        source = (image.width, image.height)
        converted = image.convert("RGB") if image.mode != "RGB" else image
        longest = max(converted.width, converted.height)
        if longest > max_px:
            scale = max_px / float(longest)
            size = (max(1, round(converted.width * scale)), max(1, round(converted.height * scale)))
            converted = converted.resize(size, Image.LANCZOS)
        buffer = io.BytesIO()
        converted.save(buffer, format="JPEG", quality=quality, optimize=True)
        return buffer.getvalue(), (source[0], source[1], converted.width, converted.height)


def data_url(jpeg: bytes) -> str:
    """The OpenAI `image_url` form the gateway counts and vLLM accepts."""
    return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")


def describe_messages(jpeg: bytes, question: str) -> list[dict[str, Any]]:
    """The two messages of the describe call: system, then text + image."""
    return [
        {"role": "system", "content": DESCRIBE_SYSTEM},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": question or DEFAULT_QUESTION},
                {"type": "image_url", "image_url": {"url": data_url(jpeg)}},
            ],
        },
    ]


def build(
    config: ToolsConfig, *, transport: httpx.AsyncBaseTransport | None = None
) -> list[Tool]:
    """The camera family: one tool.

    `transport` is for the tests (`httpx.MockTransport`); production passes
    nothing and each call opens its own client, as RRRobot's did.
    """
    from ..gateway import CompletionRequest

    async def camera(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        question = str(arguments.get("question") or "").strip()
        if ctx.gateway is None:
            return {"ok": False, "error": "camera unavailable (no model gateway)"}
        t0 = time.monotonic()
        try:
            frame = await fetch_frame(config, transport=transport)
        except CameraError as exc:
            return {"ok": False, "error": str(exc)}
        fetch_ms = int((time.monotonic() - t0) * 1000)

        t1 = time.monotonic()
        try:
            jpeg, (src_w, src_h, out_w, out_h) = await asyncio.to_thread(
                downscale,
                frame,
                max_px=config.camera_max_px,
                quality=config.camera_jpeg_quality,
            )
        except Exception as exc:  # noqa: BLE001 - a bad frame is a fact, not a crash
            log.warning("camera frame would not decode", exc_info=True)
            return {"ok": False, "error": f"camera frame would not decode: {exc}"}
        downscale_ms = int((time.monotonic() - t1) * 1000)

        t2 = time.monotonic()
        try:
            completion = await ctx.gateway.complete(
                CompletionRequest(
                    tier="a",
                    # The turn that called this is already waiting on it, and
                    # the placeholder has been spoken: this is interactive.
                    priority=0,
                    deadline_s=config.camera_deadline_s,
                    messages=describe_messages(jpeg, question),
                    max_tokens=config.camera_max_tokens,
                    thinking=False,
                    tags={"tool": "camera"},
                )
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - fail-soft, `camera.py:1-11`
            log.warning("camera describe call failed", exc_info=True)
            return {"ok": False, "error": f"could not look: {type(exc).__name__}: {exc}"}
        describe_ms = int((time.monotonic() - t2) * 1000)

        description = (completion.text or "").strip()
        if not description:
            return {"ok": False, "error": "the frame came back with no description"}
        return {
            "ok": True,
            "description": description,
            "frame": (
                f"{src_w}x{src_h} -> {out_w}x{out_h}, {len(frame)} -> {len(jpeg)} bytes, "
                f"fetch {fetch_ms} ms, downscale {downscale_ms} ms, look {describe_ms} ms"
            ),
        }

    return [
        Tool(
            name="camera",
            description=DESCRIPTION,
            parameters=PARAMETERS,
            executor=camera,
            # The fetch and the describe call each carry their own budget; the
            # registry's timeout is the backstop over both plus the decode.
            timeout_s=config.camera_fetch_timeout_s + config.camera_deadline_s + 3.0,
            family=FAMILY,
            read_only=True,
        )
    ]
