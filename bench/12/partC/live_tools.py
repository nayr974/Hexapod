"""Task 12 Part C: the four live checks, once each, against the real things.

    uv run python bench/12/partC/live_tools.py camera     | tee 01-camera-live.txt
    uv run python bench/12/partC/live_tools.py deep_think | tee 02-deep-think-live.txt
    uv run python bench/12/partC/live_tools.py web        | tee 03-web-live.txt

What each one touches, and nothing else:

* `camera` -- one HTTP **GET** of `http://10.0.0.43:8765/camera/latest.jpg` on
  the real Pi (read-only; nothing is sent to the robot), then one
  `/v1/chat/completions` to the real Tier A with the downscaled frame as an
  image part.
* `deep_think` -- one `/v1/chat/completions` to Tier A with
  `chat_template_kwargs.enable_thinking: true` and `priority: 0`.
* `web` -- one live DuckDuckGo search through `ddgs` and one live HTTPS GET.
  Outbound internet, no credential.

Nothing is restarted, no unit is touched, and no store is opened. The gateway's
ledger is the in-memory default, so nothing is written to the database either.
The numbers printed are the ones `docs/results/12-brain-slice-3.md` Part C
records: bytes in and out, the downscale, the Tier A wall time, and the tokens
off the engine's own `usage`.
"""

from __future__ import annotations

import asyncio
import datetime
import importlib.metadata
import sys
import time

from brain.gateway import GatewayConfig, ModelGateway
from brain.tools import ToolContext, ToolsConfig
from brain.tools import camera as camera_tool
from brain.tools import deep_think as deep_think_tool
from brain.tools import web as web_tool

# The real environment, so a knob can be overridden on the command line
# (`BRAIN_DEEP_THINK_WALL_S=300 ... live_tools.py deep_think`).
CONFIG = ToolsConfig.from_env()


def stamp(label: str) -> None:
    now = datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")
    print(f"# {label}, {now}")
    print(
        f"# ddgs {importlib.metadata.version('ddgs')}, "
        f"pillow {importlib.metadata.version('pillow')}, "
        f"httpx {importlib.metadata.version('httpx')}"
    )
    print()


def usage_of(gateway: ModelGateway) -> str:
    rows = list(getattr(gateway.ledger, "rows", []))
    if not rows:
        return "(no ledger row)"
    return " ".join(f"{k}={v}" for k, v in rows[-1].items() if v not in (None, {}))


async def camera() -> None:
    stamp("camera: one live frame from the Pi, described by Tier A")
    print(f"url                {CONFIG.camera_url}")
    gateway = ModelGateway(GatewayConfig.default())
    try:
        t0 = time.monotonic()
        frame = await camera_tool.fetch_frame(CONFIG)
        fetch_ms = (time.monotonic() - t0) * 1000
        print(f"fetched            {len(frame)} bytes in {fetch_ms:.1f} ms")

        t1 = time.monotonic()
        jpeg, (sw, sh, ow, oh) = camera_tool.downscale(
            frame, max_px=CONFIG.camera_max_px, quality=CONFIG.camera_jpeg_quality
        )
        down_ms = (time.monotonic() - t1) * 1000
        print(
            f"downscaled         {sw}x{sh} -> {ow}x{oh}, {len(frame)} -> {len(jpeg)} bytes "
            f"in {down_ms:.1f} ms"
        )
        print(f"data url           {len(camera_tool.data_url(jpeg))} chars")

        tool = camera_tool.build(CONFIG)[0]
        print(
            f"tool               {tool.name}, timeout_s={tool.timeout_s}, "
            f"read_only={tool.read_only}"
        )
        t2 = time.monotonic()
        result = await tool.executor({}, ToolContext(gateway=gateway, run_id="bench-partC"))
        total_ms = (time.monotonic() - t2) * 1000
        print(f"tool call          {total_ms:.1f} ms end to end (fetch + downscale + Tier A)")
        print(f"ledger             {usage_of(gateway)}")
        print()
        print(f"ok                 {result.get('ok')}")
        print(f"frame              {result.get('frame')}")
        print("description        " + str(result.get("description") or result.get("error")))
    finally:
        await gateway.aclose()


async def deep_think() -> None:
    stamp("deep_think: one live Tier A call with thinking on")
    gateway = ModelGateway(GatewayConfig.default())
    tool = deep_think_tool.build(CONFIG)[0]
    # A SMALL prompt, per the brief. `02b-deep-think-thinking-length.txt` is
    # the same question at 3,072 tokens: it needed 1,683 to close `</think>`.
    question = "Why is a robot's own unspoken draft dangerous to quote back later?"
    print(f"tool               {tool.name}, timeout_s={tool.timeout_s}")
    print(f"wall_s             {CONFIG.deep_think_wall_s}")
    print(f"thinking_budget    {CONFIG.deep_think_thinking_budget}")
    print(f"max_tokens         {CONFIG.deep_think_max_tokens}")
    print(f"question           {question}")
    try:
        t0 = time.monotonic()
        result = await tool.executor(
            {"question": question}, ToolContext(gateway=gateway, run_id="bench-partC")
        )
        ms = (time.monotonic() - t0) * 1000
        print(f"tool call          {ms:.1f} ms")
        print(f"ledger             {usage_of(gateway)}")
        print()
        print(f"ok                 {result.get('ok')}")
        print("answer             " + str(result.get("answer") or result.get("error")))
    finally:
        await gateway.aclose()


async def web() -> None:
    stamp("web: one live search and one live fetch")
    tools = {t.name: t for t in web_tool.build(CONFIG)}
    ctx = ToolContext(run_id="bench-partC")

    print(
        f"search timeout_s   {CONFIG.web_search_timeout_s} (inner ddgs), "
        f"{tools['web_search'].timeout_s} (tool)"
    )
    query = "Reachy Mini robot Pollen Robotics"
    t0 = time.monotonic()
    found = await tools["web_search"].executor({"query": query, "max_results": 3}, ctx)
    print(f"web_search         {(time.monotonic() - t0) * 1000:.1f} ms, query={query!r}")
    print(f"ok                 {found.get('ok')}  count={found.get('count')}")
    print(str(found.get("text") or found.get("error")))
    print()

    url = "https://example.com/"
    print(
        f"fetch timeout_s    {CONFIG.web_fetch_timeout_s}, caps "
        f"{CONFIG.web_max_bytes} bytes / {CONFIG.web_max_text} chars"
    )
    t1 = time.monotonic()
    got = await tools["web_fetch"].executor({"url": url}, ctx)
    print(f"web_fetch          {(time.monotonic() - t1) * 1000:.1f} ms, url={url}")
    print(
        f"ok                 {got.get('ok')}  status={got.get('status')}  "
        f"content_type={got.get('content_type')}  truncated={got.get('truncated')}"
    )
    text = str(got.get("text") or got.get("error"))
    print(f"text               {len(text)} chars")
    print(text[:600])


MAIN = {"camera": camera, "deep_think": deep_think, "web": web}

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else ""
    if which not in MAIN:
        raise SystemExit(f"usage: live_tools.py {'|'.join(MAIN)}")
    asyncio.run(MAIN[which]())
