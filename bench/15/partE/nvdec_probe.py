#!/usr/bin/env python3
"""bench/15/partE/nvdec_probe.py -- task 15 Part E.3, the GX10 half only.

The robot exposes **no** H.264 or RTP path without a patch (E.1), so the
brief's E.3 session cannot be run against the real stream. This measures the
half that does not need the robot: what NVDEC on the GB10 costs to decode a
720p15 H.264 elementary stream shaped like the one a CM4 `v4l2h264enc` tee
branch would produce -- baseline profile, **no B-frames** (the CM4 encoder
reports `video_b_frames min=0 max=0`), 60-frame GOP, 4 Mbps VBR
(`bench/15/partE/11-pi-h264-encoder-limits.txt`).

The source is synthetic (PyAV/libx264 on this box), so this is the decode
floor, not the link's end-to-end latency. It says whether the GX10 side of
`REWRITE-PLAN.md` 3.2's 100-150 ms budget is ever going to be the problem.

    uv run --no-project --with av --with PyNvVideoCodec \
        python bench/15/partE/nvdec_probe.py --out <dir> --archive <dir>
"""

from __future__ import annotations

import argparse
import json
import pathlib
import statistics
import time


def pct(v: list[float], q: float) -> float:
    s = sorted(v)
    if not s:
        return float("nan")
    i = (len(s) - 1) * q
    lo = int(i)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (i - lo)


def encode(path: pathlib.Path, w: int, h: int, fps: int, frames: int, kbps: int) -> dict:
    import av
    import numpy as np

    container = av.open(str(path), mode="w", format="h264")
    stream = container.add_stream("h264", rate=fps)
    stream.width, stream.height = w, h
    stream.pix_fmt = "yuv420p"
    stream.bit_rate = kbps * 1000
    stream.options = {
        "preset": "veryfast", "tune": "zerolatency",
        "bf": "0", "g": "60", "profile": "baseline",
    }
    rng = np.random.default_rng(15)
    base = rng.integers(0, 255, size=(h, w, 3), dtype=np.uint8)
    t0 = time.perf_counter()
    for i in range(frames):
        # a moving block over a fixed noise field: real motion, real residuals
        img = base.copy()
        x = (i * 11) % max(1, w - 200)
        y = (i * 7) % max(1, h - 200)
        img[y:y + 200, x:x + 200] = ((i * 3) % 255)
        frame = av.VideoFrame.from_ndarray(img, format="rgb24").reformat(format="yuv420p")
        for packet in stream.encode(frame):
            container.mux(packet)
    for packet in stream.encode():
        container.mux(packet)
    container.close()
    return {"encode_wall_s": round(time.perf_counter() - t0, 2),
            "bytes": path.stat().st_size,
            "mbps": round(path.stat().st_size * 8 / (frames / fps) / 1e6, 2)}


def decode(path: pathlib.Path) -> dict:
    import PyNvVideoCodec as nvc

    demux = nvc.CreateDemuxer(filename=str(path))
    dec = nvc.CreateDecoder(gpuid=0, codec=demux.GetNvCodecId(), usedevicememory=True,
                            latency=nvc.DisplayDecodeLatencyType.LOW)
    per: list[float] = []
    n = 0
    t0 = time.perf_counter()
    prev = t0
    for packet in demux:
        for _frame in dec.Decode(packet):
            now = time.perf_counter()
            per.append((now - prev) * 1000.0)
            prev = now
            n += 1
    wall = time.perf_counter() - t0
    # frame 0 carries the decoder session setup; report it separately
    first = per[0] if per else float("nan")
    rest = per[1:] if len(per) > 1 else per
    return {
        "frames": n,
        "wall_s": round(wall, 3),
        "fps": round(n / wall, 1),
        "first_frame_ms": round(first, 2),
        "per_frame_ms": {"p50": round(pct(rest, .5), 3), "p95": round(pct(rest, .95), 3),
                         "max": round(max(rest), 3), "mean": round(statistics.fmean(rest), 3)},
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--archive", required=True)
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--fps", type=int, default=15)
    ap.add_argument("--seconds", type=int, default=60)
    ap.add_argument("--kbps", type=int, default=4000)
    args = ap.parse_args()

    arch = pathlib.Path(args.archive)
    arch.mkdir(parents=True, exist_ok=True)
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    clip = arch / f"synthetic-{args.width}x{args.height}p{args.fps}-{args.seconds}s.h264"

    enc = encode(clip, args.width, args.height, args.fps, args.fps * args.seconds, args.kbps)
    dec = decode(clip)
    import hashlib
    sha = hashlib.sha256(clip.read_bytes()).hexdigest()
    result = {
        "when_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "note": "synthetic source encoded on the GX10 with libx264; the robot has no "
                "H.264 path without a patch (E.1). Decode side only.",
        "clip": {"path": str(clip), "sha256": sha, **enc},
        "geometry": f"{args.width}x{args.height}@{args.fps} baseline, bf=0, g=60",
        "nvdec": dec,
    }
    (out / "nvdec-probe.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
