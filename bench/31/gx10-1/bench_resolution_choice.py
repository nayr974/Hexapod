#!/usr/bin/env python3
"""Which of the brief's two input sizes the detector should default to.

Task 31 Part B.1. `bench_faces.py` times one runtime call; this answers the
question that follows from it -- 960x544 is 5x cheaper, but **does it cost
identity?** -- and it is the measurement the default in
`perception/detect_faces.DEFAULT_SIZE` rests on.

THE TEST. Detect the same faces at both input sizes, then embed each face
TWICE: once from the landmarks the 1080p path produced and once from the
landmarks the 540p path produced, both times aligning out of the SAME
full-resolution 1920x1080 frame (which is what `align_tile` does -- detections
are un-letterboxed before anything touches them). The cosine between the two
embeddings is what the downscale costs identity, in the units the gallery
threshold is in.

THE FRAME. InsightFace's own `t1.jpg` (six faces, the canonical smoke image),
resized and cropped into a real 1920x1080 frame and re-encoded at JPEG quality
65 -- the Pi's own quality (rules 10, "What the robot serves") -- so the tiles
carry the same compression the deployed path will. The live head camera looked
at an empty room every time this was run, which is a fine detector benchmark
and a useless identity one.

Run:
    ~/venvs/perception-faces/bin/python bench/31/gx10-1/bench_resolution_choice.py \
        --frame ~/bench-archive/31/t1-1920x1080.jpg \
        --out bench/31/gx10-1/resolution-choice.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "perception" / "src"))

from perception.detect_faces import (  # noqa: E402
    INPUT_MEAN,
    INPUT_SIZES,
    INPUT_STD,
    FaceDetector,
    preprocess,
)
from perception.embed_faces import FaceEmbedder  # noqa: E402
from perception.pixel_scale import MIN_FACE_PIXELS  # noqa: E402


def stats(ms):
    s = sorted(ms)
    return {"n": len(s), "p50_ms": round(s[len(s) // 2], 3),
            "p95_ms": round(s[min(len(s) - 1, int(len(s) * 0.95))], 3),
            "mean_ms": round(float(np.mean(s)), 3)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frame", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--iters", type=int, default=50)
    args = ap.parse_args()

    path = Path(os.path.expanduser(args.frame))
    raw = path.read_bytes()
    frame = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    report = {
        "at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "frame": {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest(),
                  "hw": list(frame.shape[:2])},
        "min_face_px": round(MIN_FACE_PIXELS, 3),
        "sizes": {}, "identity_cost": {}, "preprocess_breakdown": {},
    }

    found = {}
    for size in INPUT_SIZES:
        det = FaceDetector(size=size)
        for _ in range(10):
            det.detect(frame)
        timings = []
        for _ in range(args.iters):
            t = time.perf_counter()
            faces = det.detect(frame)
            timings.append((time.perf_counter() - t) * 1000.0)
        found[size] = sorted(faces, key=lambda d: d.bbox[0])
        report["sizes"][size] = {
            "runtime": det.runner.info.as_dict(),
            "input_hw": list(INPUT_SIZES[size]),
            "admitted": len(found[size]),
            "short_sides_px": [round(f.short_side, 1) for f in found[size]],
            "detect_stage_ms": stats(timings),
        }
        det.close()

    # ---- what the downscale costs identity
    embedder = FaceEmbedder()
    a, b = found["1080p"], found["540p"]
    n = min(len(a), len(b))
    if n:
        e_full = np.stack([embedder.embed_face(frame, f.landmarks) for f in a[:n]])
        e_half = np.stack([embedder.embed_face(frame, f.landmarks) for f in b[:n]])
        cos = (e_full * e_half).sum(1)
        report["identity_cost"] = {
            "faces": int(n),
            "cosine_per_face": [round(float(c), 4) for c in cos],
            "cosine_min": round(float(cos.min()), 4),
            "cosine_mean": round(float(cos.mean()), 4),
            "max_landmark_disagreement_px": [
                round(float(np.abs(np.asarray(x.landmarks) - np.asarray(y.landmarks)).max()), 2)
                for x, y in zip(a[:n], b[:n], strict=True)],
            "short_side_disagreement_pct": [
                round(100.0 * abs(x.short_side - y.short_side) / x.short_side, 2)
                for x, y in zip(a[:n], b[:n], strict=True)],
        }
    embedder.close()

    # ---- and where the host-side time actually goes
    for size, (h, w) in INPUT_SIZES.items():
        canvas = np.zeros((h, w, 3), np.uint8)
        scale = min(w / frame.shape[1], h / frame.shape[0])
        rw, rh = int(frame.shape[1] * scale), int(frame.shape[0] * scale)
        for _ in range(10):
            preprocess(frame, size)
        whole, fill, blob = [], [], []
        for _ in range(args.iters):
            t = time.perf_counter(); preprocess(frame, size)
            whole.append((time.perf_counter() - t) * 1000)
            t = time.perf_counter()
            canvas[:rh, :rw] = frame if scale == 1.0 else cv2.resize(frame, (rw, rh))
            fill.append((time.perf_counter() - t) * 1000)
            t = time.perf_counter()
            cv2.dnn.blobFromImage(canvas, 1.0 / INPUT_STD, (w, h), (INPUT_MEAN,) * 3,
                                  swapRB=True)
            blob.append((time.perf_counter() - t) * 1000)
        report["preprocess_breakdown"][size] = {
            "preprocess_ms": stats(whole), "resize_and_pad_ms": stats(fill),
            "blobFromImage_ms": stats(blob),
        }

    Path(args.out).write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
