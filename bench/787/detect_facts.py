"""787 A1/A2's detector facts: person and object boxes on each item's frame.

  python -I bench/787/detect_facts.py ROWS_JSON FRAMES_DIR DET_DIR OUT_JSONL

The frame is a gist item's one frame, and a clip's middle frame (index n//2).
The detector is perception's own `ObjectDetector` on the LEGACY baked-vocabulary
YOLO-World graph (`yolo_world_v2s_640`, 40 classes incl. person; the live
YOLOE-26s graph takes its vocabulary as a tensor input this bench does not
rebuild), on CPU (onnxruntime), with `person` kept (perception drops it on
ingest; here it is the point). Named faces are not re-run: the item's
`candidate.names` is what the room row held at that tick.
OUT holds ids, labels, scores and pixel boxes only.
"""
from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "perception/src"))


def main(rows_json: str, frames_dir: str, det_dir: str, out: str) -> int:
    import cv2
    from perception import detect_objects as d

    d.IGNORED_CLASSES = frozenset()
    det = d.ObjectDetector(model_dir=det_dir, prefer="cpu", name=d.LEGACY_MODEL)
    s = json.load(open(rows_json))["sample"]
    with open(out, "w") as fh:
        for cid in s["clip_ids"]:
            held = s["clips"][cid]
            files = held["files"]
            k = len(files) // 2
            path = pathlib.Path(frames_dir) / held["day"] / pathlib.PurePath(files[k]).name
            bgr = cv2.imread(str(path))
            h, w = bgr.shape[:2]
            found = det.detect(bgr)
            boxes = [{"label": o.label, "score": round(float(o.score), 3),
                      "xyxy": [int(round(v)) for v in o.bbox]} for o in found]
            fh.write(json.dumps({"clip": cid, "frame": k, "w": w, "h": h,
                                 "names": (held.get("candidate") or {}).get("names") or [],
                                 "boxes": boxes}, sort_keys=True) + "\n")
    print("runtime", det.runtime_attempts)
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:5]))
