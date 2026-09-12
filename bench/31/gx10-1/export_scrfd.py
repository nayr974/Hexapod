#!/usr/bin/env python3
"""SCRFD-10GF to two fixed-shape ONNX graphs. Task 31 Part B.1.

WHAT THIS IS, AND WHAT IT IS NOT. The brief asks for SCRFD-10GF "exported to
ONNX". The torch -> ONNX export could not be run on this box and the attempt is
recorded in full in `bench/31/gx10-1/scrfd-export-attempt.txt`: InsightFace's
`detection/scrfd/tools/scrfd2onnx.py` needs the vendored mmdet 2.x stack, whose
`requirements/runtime.txt` does not resolve on Python 3.12 / aarch64 (it dies on
`mmpycocotools`' undeclared numpy build dep, then on `configspace==0.4.11`'s
invalid `python_requires`), and -- independently -- the SCRFD_10G_KPS `.pth` is
published only behind a OneDrive interactive link, so there is no checkpoint to
convert even with a working toolchain.

So the ONNX used here is **InsightFace's own export of the same model**:

    repo      https://github.com/deepinsight/insightface
    revision  1480e705287bc5d59f923b46c260ec6e3e4150f6 (the tree read for the
              export attempt above; the release asset is not tied to it)
    asset     https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip
    member    det_10g.onnx  -- SCRFD-10GF with the 5 keypoints
    producer  pytorch 1.6, opset 11, input `input.1` [1,3,?,?] (dynamic H,W)

and THIS script is the export command that produced the two graphs actually
benchmarked. It specialises the dynamic H,W to the two input sizes the brief
names, because a fixed profile is what TensorRT builds an engine from and
because the shipped graph carries stale 640x640 output shapes that shape
inference must be made to recompute.

THE TWO SIZES. The brief: "on the 1080p frame and on a 960x540 downscale". The
decoded frame is 1920x1080 (rules 10, "What the robot serves"); SCRFD's strides
are 8/16/32, so the input must be a multiple of 32. Letterboxing to 1920x1088
(8 rows of pad) keeps the aspect exactly at scale 1.0, and 960x544 (4 rows) at
scale 0.5. That is the "letterbox input" of rules 11 at the brief's two
resolutions; the 1280x1280 in that row is the SCRFD-1280 variant's own input and
the 1920 variant it sat beside is dropped by rules 14.

Run:
    ~/venvs/perception-faces/bin/python bench/31/gx10-1/export_scrfd.py \
        --src ~/models/hexapod/31/buffalo_l/det_10g.onnx \
        --out ~/models/hexapod/31
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

#: (name, height, width). Height first because that is the ONNX NCHW order.
SIZES = (("1080p", 1088, 1920), ("540p", 544, 960))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def specialise(src, height: int, width: int):
    import onnx
    from onnx import shape_inference

    model = onnx.load(str(src))
    inp = model.graph.input[0]
    dims = inp.type.tensor_type.shape.dim
    dims[0].dim_value = 1
    dims[2].ClearField("dim_param")
    dims[2].dim_value = height
    dims[3].ClearField("dim_param")
    dims[3].dim_value = width
    # The shipped graph records output shapes from a 640x640 export. Left alone
    # they are simply WRONG for any other input, and TensorRT's parser trusts
    # the declared shapes. Clearing them makes shape inference recompute.
    for out in model.graph.output:
        out.type.tensor_type.ClearField("shape")
    model.graph.ClearField("value_info")
    model = shape_inference.infer_shapes(model, strict_mode=True)
    return model


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    import onnx

    src = Path(os.path.expanduser(args.src))
    out = Path(os.path.expanduser(args.out))
    out.mkdir(parents=True, exist_ok=True)

    report = {
        "source": {
            "repo": "https://github.com/deepinsight/insightface",
            "revision_read": "1480e705287bc5d59f923b46c260ec6e3e4150f6",
            "asset": "releases/download/v0.7/buffalo_l.zip",
            "member": "det_10g.onnx",
            "path": str(src),
            "sha256": sha256(src),
            "bytes": src.stat().st_size,
        },
        "onnx": onnx.__version__,
        "outputs": [],
    }

    for label, h, w in SIZES:
        model = specialise(src, h, w)
        path = out / f"scrfd_10g_{w}x{h}.onnx"
        onnx.save(model, str(path))
        shapes = {
            o.name: [d.dim_value for d in o.type.tensor_type.shape.dim]
            for o in model.graph.output
        }
        report["outputs"].append({
            "label": label, "path": str(path), "input_hw": [h, w],
            "sha256": sha256(path), "bytes": path.stat().st_size,
            "output_shapes": shapes,
        })
        print("wrote", path)

    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
