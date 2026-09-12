#!/usr/bin/env python3
"""What the in-memory frame actually saves against an HTTP fetch. Task 31 Part D.

THE QUESTION, FROM THE BRIEF. "the brain's existing gist call, fed a frame
instead of a JPEG fetched over HTTP ... The saving is the point: C.1 measured
`fetch` at 19.3 ms p50 and results 31 records the camera pull at 20.91 ms p50 on
the head link. Measure what you actually save."

WHAT IS ACTUALLY BEING COMPARED, because the two paths are NOT the same length.
The camera tool's own timing split (`brain/src/brain/tools/camera.py`, which
times `fetch`, `downscale` and `look` separately) is the right decomposition:

    HTTP path (today)     fetch (GET)  +  downscale (Pillow decode + fit + encode)
    in-memory path        (nothing)    +  downscale_jpeg (cv2 fit + encode)

The `look` call -- Tier B -- is identical on both and is not in this comparison;
it is measured on its own in the cell.

**The in-memory path does not pay the JPEG DECODE either**, and that is the
larger half of the saving and the easier one to overlook: the tick has already
decoded this frame for the face detector (`ingest_head`, one `cv2.imdecode` or
nvJPEG per tick), so the gist reuses a decode that was going to happen anyway.
`camera.downscale` decodes a second time, in Pillow, on a worker thread.

BOTH HALVES ARE RUN HERE, ON THIS BOX, IN THE SAME MINUTE, AGAINST THE SAME
ENDPOINT -- `brain.tools.camera`'s own `fetch_frame` and `downscale`, imported,
not reimplemented, so the number is the deployed code's and not a model of it.

Run:
    uv run --with opencv-python-headless==5.0.0.93 python \
        bench/31/gx10-1/partD/fetch_vs_memory.py --n 30
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time


def pct(values: list[float], q: float) -> float:
    if not values:
        return float("nan")
    s = sorted(values)
    if len(s) == 1:
        return s[0]
    i = (len(s) - 1) * q
    lo = int(i)
    hi = min(lo + 1, len(s) - 1)
    return round(s[lo] + (s[hi] - s[lo]) * (i - lo), 3)


def table(name: str, values: list[float]) -> dict:
    return {"stage": name, "n": len(values), "p50_ms": pct(values, 0.5),
            "p95_ms": pct(values, 0.95), "max_ms": round(max(values), 3) if values else None,
            "mean_ms": round(statistics.fmean(values), 3) if values else None}


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--out", default="bench/31/gx10-1/partD/fetch-vs-memory.json")
    args = ap.parse_args()

    from brain.tools.camera import downscale, fetch_frame
    from brain.tools.config import ToolsConfig
    from perception.gist import downscale_jpeg

    cfg = ToolsConfig.from_env()
    print(f"camera_url: {cfg.camera_url}", flush=True)
    print(f"max_px {cfg.camera_max_px}, quality {cfg.camera_jpeg_quality}", flush=True)

    import cv2
    import numpy as np

    fetch_ms: list[float] = []
    downscale_ms: list[float] = []
    memory_ms: list[float] = []
    decode_ms: list[float] = []
    sizes: list[int] = []
    out_sizes: list[int] = []
    started = time.time()

    # warm both paths once; neither number below is a first call
    frame = await fetch_frame(cfg)
    downscale(frame, max_px=cfg.camera_max_px, quality=cfg.camera_jpeg_quality)
    bgr = cv2.imdecode(np.frombuffer(frame, dtype=np.uint8), cv2.IMREAD_COLOR)
    downscale_jpeg(bgr, max_px=cfg.camera_max_px, quality=cfg.camera_jpeg_quality)

    for _ in range(args.n):
        t0 = time.perf_counter()
        frame = await fetch_frame(cfg)
        fetch_ms.append((time.perf_counter() - t0) * 1000.0)
        sizes.append(len(frame))

        t1 = time.perf_counter()
        jpeg, wh = downscale(frame, max_px=cfg.camera_max_px,
                             quality=cfg.camera_jpeg_quality)
        downscale_ms.append((time.perf_counter() - t1) * 1000.0)
        out_sizes.append(len(jpeg))

        # the decode the TICK already did, timed so the saving can be split
        t2 = time.perf_counter()
        bgr = cv2.imdecode(np.frombuffer(frame, dtype=np.uint8), cv2.IMREAD_COLOR)
        decode_ms.append((time.perf_counter() - t2) * 1000.0)

        t3 = time.perf_counter()
        jpeg2 = downscale_jpeg(bgr, max_px=cfg.camera_max_px,
                               quality=cfg.camera_jpeg_quality)
        memory_ms.append((time.perf_counter() - t3) * 1000.0)

    http_total = [f + d for f, d in zip(fetch_ms, downscale_ms, strict=True)]
    record = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(started)),
        "camera_url": cfg.camera_url,
        "n": args.n,
        "frame_bytes_p50": int(statistics.median(sizes)),
        "sent_jpeg_bytes_p50_http": int(statistics.median(out_sizes)),
        "sent_jpeg_bytes_in_memory": len(jpeg2),
        "sent_wh": list(wh),
        "rows": [
            table("http: fetch (GET)", fetch_ms),
            table("http: downscale (Pillow decode + fit + encode)", downscale_ms),
            table("http: fetch + downscale", http_total),
            table("(reference) cv2.imdecode of the same frame", decode_ms),
            table("in memory: downscale_jpeg (fit + encode, no decode)", memory_ms),
        ],
        "saving_ms": {
            "p50": round(pct(http_total, 0.5) - pct(memory_ms, 0.5), 3),
            "p95": round(pct(http_total, 0.95) - pct(memory_ms, 0.95), 3),
        },
    }
    print(json.dumps(record, indent=2), flush=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=2)
        fh.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
