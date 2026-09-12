#!/usr/bin/env python3
"""Is the AdaFace embedding the same one the 0.40 threshold was set in?

Task 31 Part B.1. Four questions, all of which have to be yes before
`gallery.MATCH_THRESHOLD = 0.4` can be CARRIED rather than re-derived:

  1. Is the output 512-d and unit-norm, as rules 11 says?
  2. **Does the runtime change move the embedding space?** rules 2's "Strict
     entry" row says "carry; re-measure the 0.40 floor on the new embedder" --
     but the embedder is NOT new (rules 11 names AdaFace IR-101 MS1MV2 and that
     is exactly what runs). What changed is CoreML/CPU -> TensorRT, and the only
     thing a runtime swap can move is numerics. So: the same tiles through
     TensorRT and through the ONNX Runtime CUDA EP, compared.
  3. Where do DIFFERENT people actually sit, against a 0.4 bar?
  4. How stable is one face under landmark jitter, and what does hflip TTA do?

Six distinct people, from InsightFace's own `t1.jpg`. This is not a substitute
for re-measuring the floor on a real gallery -- that needs labelled faces and
this box has none (see the results file, B.1.7) -- it is the evidence that the
space itself did not move.

Run:
    ~/venvs/perception-faces/bin/python bench/31/gx10-1/bench_embedder_agreement.py \
        --frame ~/bench-archive/31/insightface-t1.jpg \
        --out bench/31/gx10-1/embedder-agreement.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "perception" / "src"))

from perception.align import align_tile  # noqa: E402
from perception.detect_faces import FaceDetector  # noqa: E402
from perception.embed_faces import EMBEDDING_DIM, FaceEmbedder  # noqa: E402
from perception.gallery import MATCH_THRESHOLD  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frame", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    path = Path(os.path.expanduser(args.frame))
    raw = path.read_bytes()
    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)

    det = FaceDetector(size="1080p")
    faces = sorted(det.detect(img, keep_rejected=True), key=lambda f: f.bbox[0])
    det.close()

    trt = FaceEmbedder(prefer="tensorrt")
    cuda = FaceEmbedder(prefer="cuda")
    no_tta = FaceEmbedder(prefer="tensorrt", tta=False)

    tiles = [align_tile(img, f.landmarks) for f in faces]
    e_trt = np.stack([trt.embed_tile(t) for t in tiles])
    e_cuda = np.stack([cuda.embed_tile(t) for t in tiles])
    agree = (e_trt * e_cuda).sum(1)
    sims = e_trt @ e_trt.T
    off = sims[~np.eye(len(faces), dtype=bool)]

    # one face, landmarks nudged 1.5 px: what detector jitter costs identity
    nudged = align_tile(img, np.asarray(faces[0].landmarks) + np.array([1.5, -1.0]))
    jitter = float(e_trt[0] @ trt.embed_tile(nudged))
    tta_off = float(e_trt[0] @ no_tta.embed_tile(tiles[0]))

    report = {
        "at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "frame": {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest(),
                  "hw": list(img.shape[:2]), "faces": len(faces)},
        "dim": int(e_trt.shape[1]),
        "dim_expected": EMBEDDING_DIM,
        "norms": [round(float(n), 6) for n in np.linalg.norm(e_trt, axis=1)],
        "runtimes": {"a": trt.runner.info.as_dict(), "b": cuda.runner.info.as_dict()},
        "trt_vs_cuda_cosine": [round(float(c), 7) for c in agree],
        "trt_vs_cuda_cosine_min": round(float(agree.min()), 7),
        "match_threshold": MATCH_THRESHOLD,
        "cross_person_offdiag_max": round(float(off.max()), 4),
        "cross_person_offdiag_mean": round(float(off.mean()), 4),
        "matrix": [[round(float(v), 4) for v in row] for row in sims],
        "same_face_landmark_jitter_1_5px_cosine": round(jitter, 4),
        "tta_on_vs_off_cosine": round(tta_off, 4),
    }
    for e in (trt, cuda, no_tta):
        e.close()
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "matrix"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
