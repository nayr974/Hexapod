#!/usr/bin/env python3
"""YOLO-World-v2 to a fixed-shape ONNX graph with the vocabulary baked in.
Task 31 Part D.

THE MODEL IS THE ONE THE RULES FILE NAMES. `docs/rules/perception.md` section
11, "Object detector": "YOLO-World-v2 `models/yolo_world.onnx`, vocabulary
baked at build (`scripts/build_yolo_world.py`, sidecar `.classes.json`), imgsz
from sidecar (default 640), score `0.35`, class-aware NMS `0.45`; `person`
ignored on ingest; aliases `laptop`/`monitor` -> `screen`, `water_bottle` ->
`bottle`".

RRRobot's own `scripts/build_yolo_world.py` is NOT in the read-only checkout on
this box (`~/Repos/RRRobot` has `service/config/yolo_world_vocab.json` and no
`service/models/` at all), so this is the re-derivation of that build step with
ultralytics' own exporter, and the vocabulary is read verbatim from that vocab
file -- 40 classes, version 1.

WHY THE VOCABULARY IS BAKED AND NOT A RUNTIME ARGUMENT. YOLO-World's open
vocabulary lives in CLIP text embeddings that the head multiplies against;
`set_classes` runs CLIP once, writes the embeddings into the graph, and the
exported ONNX is then an ordinary closed-set detector with `4 + len(classes)`
rows per anchor. That is what makes it cheap enough for a tick stage: no text
encoder at inference, and the class list is a sidecar file instead of a second
model.

Run (its own venv, never the workspace's -- `perception/pyproject.toml`):
    ~/venvs/perception-objects/bin/python bench/31/gx10-1/export_yolo_world.py \
        --out ~/models/hexapod/31
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

VOCAB = Path("/home/ryan/Repos/RRRobot/service/config/yolo_world_vocab.json")
WEIGHTS = "yolov8s-worldv2.pt"
IMGSZ = 640


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/home/ryan/models/hexapod/31")
    ap.add_argument("--imgsz", type=int, default=IMGSZ)
    ap.add_argument("--weights", default=WEIGHTS)
    args = ap.parse_args()

    out_dir = Path(args.out).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    classes = list(json.loads(VOCAB.read_text())["classes"])
    print(f"vocabulary: {len(classes)} classes from {VOCAB}", flush=True)

    from ultralytics import YOLOWorld

    model = YOLOWorld(args.weights)
    model.set_classes(classes)
    print("set_classes done", flush=True)

    path = model.export(format="onnx", imgsz=args.imgsz, opset=17, simplify=False)
    src = Path(path)
    dst = out_dir / "yolo_world_v2s_640.onnx"
    shutil.copy2(src, dst)

    sidecar = dst.with_suffix(".classes.json")
    sidecar.write_text(json.dumps({
        "source_vocab": str(VOCAB),
        "vocab_version": json.loads(VOCAB.read_text()).get("version"),
        "weights": args.weights,
        "imgsz": args.imgsz,
        "classes": classes,
    }, indent=2) + "\n")

    print(json.dumps({
        "onnx": str(dst),
        "sha256": sha256(dst),
        "bytes": dst.stat().st_size,
        "classes": len(classes),
        "imgsz": args.imgsz,
        "sidecar": str(sidecar),
    }, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
