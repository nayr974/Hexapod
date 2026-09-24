"""camera: one frame on demand, downscaled, described by Tier B.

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
   part is one model call *inside* the executor, so the frame never rides the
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

**Which tier looks: Tier B, unless the call asks for detail.** Task 12's
closing addition 2, the planning session's decision verbatim:

    "Camera policy: the camera tool runs on Tier B by default, which is a
    vision model and is the tier the plan gives the scene gist (REWRITE-PLAN
    6.4); Tier A vision only when the tool is called with a detail flag the
    prompt reserves for explicit requests."

`REWRITE-PLAN.md:637`, in 6.4: "Scene gist and enrichment on Tier B, as
today". Three things make it work as written:

* Tier B is a vision model. `deploy/tier-b-vllm.service` serves
  `Qwen/Qwen3.5-4B` with `--limit-mm-per-prompt '{"image":4}'`, the same four
  image parts per request Tier A takes.
* **The request shape is identical.** `gateway._body` does not branch on
  `tier` at any point -- it builds `model`, `messages`, `priority`,
  `chat_template_kwargs` and the optional fields from the request object and
  posts them to that tier's client -- and `_check_images` applies one
  `MAX_IMAGES` to both. So `CompletionRequest(tier="b", ...)` with an
  `image_url` part is the Tier A call with one field changed.
* **The cost of getting it wrong is on the interactive turn.** A describe call
  on Tier A time-slices with the decode of the very turn that is waiting for
  it, on the engine holding the 15,680-token interactive prefix. Part C
  measured that call at 6.7-14.2 s live.

`detail: true` routes to `camera_detail_tier` (Tier A). The description
reserves it for "read this" and "look closely at this", which is what the
decision means by "explicit requests"; every other call, including every
unprompted one, is Tier B's.

**Tier B's own look time is not measured yet.** `bench/12/camera/look_time.py`
times one frame through each tier with the same question and records the
tokens and both descriptions; it is the orchestrator's to run after the live
pass, and until it has, `camera_deadline_s` is still Part C's Tier A number.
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

#: The system prompt of the describe call.
#:
#: **TASK 88 PART B.1, 2026-09-24: this was three sentences long until today,
#: and it was three sentences because it was ALSO the scene gist's prompt.**
#: `perception/src/perception/gist.py` carried this constant spelled out word
#: for word, so that task 31 Part D's number was "the same call with a
#: different frame source". The comparison is made and the reason is spent, and
#: the two callers want opposite things. Ryan ruled it, 2026-09-24 05:0xZ,
#: verbatim:
#:
#:     "I think the camera tool should return a much more detailed
#:      description."
#:
#: So this prompt got longer and the gist's got shorter (`gist.GIST_SYSTEM`,
#: one sentence, `GIST_MAX_TOKENS` 60). The two constants must not be
#: re-unified by a later tidy-up; `tests/rules/test_perception_part_d.py`
#: holds them apart, and that test is the regression guard for this whole
#: task because the coupling is what created the problem.
#:
#: **THE QUESTION IS ANSWERED FIRST, AND THAT ORDER IS THE POINT.** A person
#: who asks "is the lamp on?" waits through the whole look for three words;
#: putting the scenery first spends their patience before the answer arrives,
#: and the reply the brain speaks is built from the front of this text. When
#: no question was asked, `DEFAULT_QUESTION` stands in and the description is
#: the whole answer.
#:
#: IT IS NO LONGER SHORT, AND THE COST OF THAT IS KNOWN: this shares no prefix
#: with the turn's own stable prefix, so every token of it is a token nobody
#: caches. It is ~150 prompt tokens against the frame's ~300 and a reply of up
#: to `DEFAULT_CAMERA_MAX_TOKENS`; the decode is what the person waits on, not
#: this.
DESCRIBE_SYSTEM = (
    "You are the robot's eyes. Describe the frame thoroughly, in plain "
    "paragraphs rather than a list. If a question was asked, ANSWER IT FIRST, "
    "directly and in full, before anything else; then describe the rest. "
    "Cover each person -- where they are, their posture, what they are "
    "holding, where they are looking, their expression, their clothing -- "
    "then every object you can make out and where it sits, any text you can "
    "read, the colours and materials, the setting, and the light. Report only "
    "what is visible. No preamble, no speculation about what is out of frame, "
    "no commentary about the image or the camera."
)

#: What the model is asked when the caller asks nothing in particular.
DEFAULT_QUESTION = "What is in front of you right now?"

#: **TASK 88 B.1: THE ONE PLACEHOLDER THIS TASK LEAVES OPEN.**
#:
#: The model-facing texts have to say how long a look takes, and after B.1 a
#: look is a much longer reply than the number below was measured on. **No
#: duration is invented here.** B.3 measures five frames on each tier through
#: this module's own executor and the orchestrator fills the figure in at the
#: gate. Until then this exact token stands in the two places a reader of the
#: tool sees a duration -- `DESCRIPTION` below and `prompts/TOOLS.md`'s Camera
#: section -- so filling it is one grep and CANNOT half-land:
#: `tests/rules/test_tools_camera.py` fails if one file carries the token and
#: the other does not.
LOOK_S_PLACEHOLDER = "__B3_LOOK_P50_S__"

#: How long a look takes, for the announce rule (`Tool.expected_s`,
#: `SLOW_TOOL_S`). Part C's five live looks ran 6.7-14.2 s on Tier A
#: (`bench/12/partC/01-camera-live.txt`); 6.7 is the low end of that and the
#: only thing it decides is that the camera is over the one-second line.
#:
#: **STALE SINCE TASK 88 B.1 AND KNOWN TO BE**: 6.7 s was measured on task
#: 12's engine, which this box no longer runs, against a three-sentence prompt
#: this module no longer sends. B.4 replaces it with B.3's measured Tier B look
#: p50. It is left at 6.7 rather than guessed upward because the only decision
#: it makes is `expected_s > SLOW_TOOL_S`, and that decision is right at any
#: value a longer look could take.
EXPECTED_S = 6.7

#: The dead-air backstop, spoken by the engine only when the turn has said
#: nothing at all. `prompts/TOOLS.md` gives this exact line for the camera --
#: 'It takes a moment, so say a short line first ("let me take a look")' --
#: so the backstop and the model's own habit say the same thing.
PLACEHOLDER = "Let me take a look."

#: The model-facing description. RRRobot's (`camera.py:59-60`) promised "a
#: base64 JPEG so you can see what is in front of Reachy right now", which is
#: no longer true of the result, and a description that lies to the model is
#: the same bug `docs/rules/tools.md` T8 records against `web_search`.
#:
#: **Rewritten by task 12's closing addition 2**, to the decision's own two
#: conditions and its one prohibition:
#:
#:     "The tool description says the camera is for when the user asks about
#:     what is visible or the room block is older than the freshness window,
#:     never to decorate an answer."
#:
#: The freshness window is named, not alluded to: `ROOM_FRESH_S` in
#: `brain/context/blocks.py:53`, 360 s, carried from
#: `docs/rules/brain-core.md` section 8 ("Room model freshness",
#: `ROOM_NOW_FRESH_S` 360 s). The model can *see* that window has passed --
#: past it the `Room model (live)` block in its own tail is replaced by
#: "Blind: the room model is stale (..., the freshness window is 360 s). The
#: roster is withheld." -- so this is a condition it can check, not a number
#: it has to keep. Part E is the reason the prohibition is in the text: the
#: camera was called unprompted on 4 of 10 turns, including for "is the
#: kitchen light on right now?", which is a room-model question and not a
#: look. **That is a QUOTED RECORD of a real bench call and is kept verbatim
#: for that reason** (`docs/results/12-brain-slice-3.md:1921`, the
#: `parte-homeassistant` turn). **It is not an example to copy (2026-09-24):**
#: the repo's example fixture is the **lighthouse lamp**, because task 77
#: found a real-sounding household fixture named in a prompt was taken for a
#: fact about the room and talked about for days -- `prompts/TOOLS.md:118-122`
#: carries the convention with that parenthesis, and
#: `tests/rules/test_prompt_examples.py` guards it. The guard scans only
#: `prompts/*.md`, so it cannot reach this file or the tool spec below.
#: **TASK 88 B.1 added the two sentences about what comes back and how long it
#: takes.** `docs/rules/tools.md` T8's rule is that a description which no
#: longer matches the result is a lie to the model, and B.1 changed the result:
#: the tool used to return two or three sentences and now returns a thorough
#: paragraph description, with the `question` answered first when one is given.
#: A model told "a description" and handed six times as much text will pad its
#: reply with the scenery; told what it is getting, it can pick the answer out.
#: The duration is `LOOK_S_PLACEHOLDER` until B.3 measures it.
DESCRIPTION = (
    "Look through the robot's eyes: take one frame from the camera now and "
    "return a detailed description of what is in it -- every person and what "
    "they are doing, the objects and where they sit, any readable text, the "
    "setting and the light. If you pass a question, it is answered first and "
    "in full, then the rest of the scene. Two reasons to call it, and no "
    "others: (1) the person asks about what is visible -- 'look at this', "
    "'what am I holding', 'how does this look' -- or (2) your Room model "
    "block says it is blind or stale (the freshness window is 360 seconds) "
    "and the answer depends on who or what is actually here. Do NOT call it "
    "to decorate an answer, to confirm something the Room model already "
    "says, or because a reply would sound better with a detail in it. It "
    f"takes about {LOOK_S_PLACEHOLDER} seconds and the person waits through "
    "them, so say a short line before you call it. Set detail=true "
    "only when asked to look closely at something small or to read text in "
    "the scene."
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
        },
        "detail": {
            "type": "boolean",
            "description": (
                "Look closely, with the larger model. Only when the person "
                "has asked you to read something in the scene or to examine "
                "something small; it is slower. Default false."
            ),
        },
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
            t0 = time.monotonic()
            response = await client.get(config.camera_url, headers=headers)
            fetch_ms = (time.monotonic() - t0) * 1000.0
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
    # Task 31: name the FRAME, not just the fetch. The Pi's ETag carries the
    # hardware encoder's capture sequence ("<salt>-j<seq>"), and perception
    # records the same counter for every frame it pulls -- so when the model
    # says "an empty room" while perception reports a face, the two paths can
    # be compared by sequence number instead of by argument. 2026-09-12: the
    # first live wake produced exactly that disagreement and nothing stored
    # said which frame the tool had looked at.
    #
    # AND HOW LONG THE FETCH TOOK, on the same line and on the same
    # instrument either side of a change of route. `config.camera_url` was
    # found on 2026-09-12 to be the Wi-Fi address (10.0.0.43) while perception
    # pulls the identical endpoint over the head link (192.168.88.2), which
    # results 15 B measured at RTT p50 51.72 ms against 21.06 ms, max 2,107 ms
    # against 235. Moving the tool to the link is one env value; this number is
    # what says whether the move did what the measurement predicted, with no
    # new instrument on either side of it. It times the `client.get` and
    # nothing else -- connect, request, response -- not the decode, not the
    # downscale, not the describe call, each of which `look()` already times
    # separately.
    log.info(
        "camera tool fetched frame: etag=%s bytes=%d fetch_ms=%.1f url=%s",
        response.headers.get("ETag", "-"),
        len(frame),
        fetch_ms,
        config.camera_url,
    )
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
        # `detail` is the one argument that changes where the frame goes. Only
        # a literal `true` counts: the model writes `"detail": "false"` often
        # enough that treating any truthy value as detail would route half the
        # ordinary looks to Tier A, which is the thing this policy is for.
        detail = arguments.get("detail") is True
        tier = config.camera_detail_tier if detail else config.camera_tier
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
                    tier=tier,
                    # The turn that called this is already waiting on it, and
                    # the placeholder has been spoken: this is interactive.
                    priority=0,
                    deadline_s=config.camera_deadline_s,
                    messages=describe_messages(jpeg, question),
                    max_tokens=config.camera_max_tokens,
                    thinking=False,
                    tags={"tool": "camera", "tier": tier,
                          "detail": "1" if detail else "0"},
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
            "tier": tier,
            "frame": (
                f"{src_w}x{src_h} -> {out_w}x{out_h}, {len(frame)} -> {len(jpeg)} bytes, "
                f"fetch {fetch_ms} ms, downscale {downscale_ms} ms, "
                f"look {describe_ms} ms on tier {tier}"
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
            # Task 12, closing addition 3: well over `SLOW_TOOL_S`, so the
            # engine announces it. The number is Part C's own live
            # measurement of the describe call on Tier A -- 6.7-14.2 s over
            # five looks (`bench/12/partC/01-camera-live.txt`) -- taken at its
            # low end, because Tier B's look time is not measured yet and the
            # only thing this number decides is "is it over a second".
            expected_s=EXPECTED_S,
            placeholder=PLACEHOLDER,
        )
    ]
