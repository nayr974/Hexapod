"""Tier B against Tier A on one camera frame: how long does a look take?

Task 12, closing addition 2. The planning session's decision ends "measure
Tier B's look time once", and this is that measurement. **It is the
orchestrator's to run, after the live pass** -- it sends two chat completions,
one to each tier, and nothing may go to either while the pass is running.

    $ pgrep -a pytest                      # and check the live pass is done
    $ uv run python bench/12/camera/look_time.py \
        | tee bench/12/camera/00-look-time.txt

    # the same frame, a detail question, and the question the tool sends when
    # the model asks nothing in particular:
    $ uv run python bench/12/camera/look_time.py \
        --question "is the desk lamp on?" \
        | tee bench/12/camera/01-look-time-question.txt

What it touches, and nothing else:

* **one read-only HTTP GET** of `BRAIN_CAMERA_URL`
  (`http://10.0.0.43:8765/camera/latest.jpg` by default), exactly as
  `bench/12/partC/live_tools.py camera` does. GET only: that server is a
  `BaseHTTP` and answers HEAD with 501.
* **one `/v1/chat/completions` per tier**, with the same downscaled frame, the
  same `DESCRIBE_SYSTEM`, the same question and the same `max_tokens`. The
  frame is fetched and downscaled ONCE, so the two calls differ in the tier
  and in nothing else.

It opens no store, starts nothing, restarts nothing, and never speaks to the
brain. `--tier` runs just one of them; `--repeat` runs the pair N times on the
same frame, which is how a warm-cache number is told from a cold one.

What to read off it, and what it decides:

* `look_ms` per tier. `BRAIN_CAMERA_DEADLINE_S` is 25 s today, sized on Part
  C's Tier A measurement of 9.4 s (`bench/12/partC/01-camera-live.txt`); if
  Tier B is comfortably faster the deadline can come down, and the tool's
  `Tool.timeout_s` with it.
* `prompt_tokens`. Part C measured 306 on Tier A for a 640x360 frame plus the
  system line. The two tiers tokenize an image differently, and Tier B is
  served with `--max-model-len 16384`, so this is also the check that a
  640 px frame is nowhere near it.
* **the two descriptions, side by side.** The number is not the decision on
  its own: a 4B model that is three times faster and cannot tell a mug from a
  thermos is not the tier for this. Both are printed in full.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime
import importlib.metadata
import statistics
import sys
import time

from brain.gateway import CompletionRequest, GatewayConfig, ModelGateway
from brain.tools import ToolsConfig
from brain.tools import camera as camera_tool

CONFIG = ToolsConfig.from_env()


def stamp() -> None:
    now = datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")
    print(f"# camera look time, tier B vs tier A, {now}")
    print(f"# pillow {importlib.metadata.version('pillow')}, "
          f"httpx {importlib.metadata.version('httpx')}")
    print(f"# camera_tier={CONFIG.camera_tier} "
          f"camera_detail_tier={CONFIG.camera_detail_tier} "
          f"max_px={CONFIG.camera_max_px} quality={CONFIG.camera_jpeg_quality} "
          f"max_tokens={CONFIG.camera_max_tokens} "
          f"deadline_s={CONFIG.camera_deadline_s}")
    print()


def ledger_row(gateway: ModelGateway) -> dict:
    rows = list(getattr(gateway.ledger, "rows", []))
    return dict(rows[-1]) if rows else {}


async def look(gateway: ModelGateway, tier: str, jpeg: bytes, question: str) -> dict:
    """One describe call on one tier. The tool's own request, field for field."""
    t0 = time.monotonic()
    completion = await gateway.complete(
        CompletionRequest(
            tier=tier,
            priority=0,
            deadline_s=CONFIG.camera_deadline_s,
            messages=camera_tool.describe_messages(jpeg, question),
            max_tokens=CONFIG.camera_max_tokens,
            thinking=False,
            tags={"tool": "camera", "tier": tier, "consumer": "bench"},
        )
    )
    ms = (time.monotonic() - t0) * 1000
    row = ledger_row(gateway)
    return {
        "tier": tier,
        "look_ms": ms,
        "prompt_tokens": row.get("prompt_tokens"),
        "cached_tokens": row.get("cached_tokens"),
        "completion_tokens": row.get("completion_tokens"),
        "description": (completion.text or "").strip(),
    }


async def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--question", default=camera_tool.DEFAULT_QUESTION,
                    help="what to ask of the frame; the tool's default is used otherwise")
    ap.add_argument("--tier", choices=("a", "b", "both"), default="both")
    ap.add_argument("--repeat", type=int, default=1,
                    help="how many times to run the pair on the SAME frame")
    args = ap.parse_args(argv)

    stamp()
    print(f"url                {CONFIG.camera_url}")
    print(f"question           {args.question}")
    print()

    t0 = time.monotonic()
    frame = await camera_tool.fetch_frame(CONFIG)
    fetch_ms = (time.monotonic() - t0) * 1000
    print(f"fetched            {len(frame)} bytes in {fetch_ms:.1f} ms")

    t1 = time.monotonic()
    jpeg, (sw, sh, ow, oh) = camera_tool.downscale(
        frame, max_px=CONFIG.camera_max_px, quality=CONFIG.camera_jpeg_quality
    )
    down_ms = (time.monotonic() - t1) * 1000
    print(f"downscaled         {sw}x{sh} -> {ow}x{oh}, "
          f"{len(frame)} -> {len(jpeg)} bytes in {down_ms:.1f} ms")
    print(f"data url           {len(camera_tool.data_url(jpeg))} chars")
    print()

    tiers = ["b", "a"] if args.tier == "both" else [args.tier]
    gateway = ModelGateway(GatewayConfig.default())
    runs: dict[str, list[dict]] = {tier: [] for tier in tiers}
    try:
        for round_no in range(1, max(1, args.repeat) + 1):
            for tier in tiers:
                try:
                    result = await look(gateway, tier, jpeg, args.question)
                except Exception as exc:  # noqa: BLE001 - a tier that is down is a result
                    print(f"round {round_no} tier {tier}: FAILED "
                          f"{type(exc).__name__}: {exc}")
                    continue
                runs[tier].append(result)
                print(f"round {round_no} tier {tier}: {result['look_ms']:.0f} ms, "
                      f"prompt {result['prompt_tokens']} "
                      f"(cached {result['cached_tokens']}), "
                      f"completion {result['completion_tokens']}")
    finally:
        await gateway.aclose()

    print()
    print("| tier | looks | look ms (min/median/max) | prompt | completion |")
    print("|---|---|---|---|---|")
    for tier in tiers:
        got = runs[tier]
        if not got:
            print(f"| {tier} | 0 | - | - | - |")
            continue
        times = [r["look_ms"] for r in got]
        print(f"| {tier} | {len(got)} | "
              f"{min(times):.0f} / {statistics.median(times):.0f} / {max(times):.0f} | "
              f"{got[-1]['prompt_tokens']} | {got[-1]['completion_tokens']} |")

    print()
    for tier in tiers:
        if runs[tier]:
            print(f"--- tier {tier} description ---")
            print(runs[tier][-1]["description"])
            print()

    if len(tiers) == 2 and all(runs[t] for t in tiers):
        b = statistics.median(r["look_ms"] for r in runs["b"])
        a = statistics.median(r["look_ms"] for r in runs["a"])
        print(f"tier B is {a / b:.2f}x FASTER than tier A on look time "
              f"({b:.0f} ms against {a:.0f} ms).")
        print("Read the two descriptions before believing the ratio: the policy "
              "is Tier B only while Tier B can name what is in the room.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1:])))
