"""The object detector as one tick stage. Task 31 Part D; BRIEF 702b.

BRIEF 702b: THE MODEL IS YOLOE-26 s WITH ITS CLASS LIST AS A GRAPH INPUT
(`TPE_MODEL`), and the list is the three tiers of `vocabulary.py`, written
between ticks by `ObjectDetector.set_vocabulary`. Everything below about
YOLO-World is the LEGACY graph's, which is kept and is one env line back
(`LEGACY_MODEL`); the decode, the score, NMS, `person` and the aliases are
unchanged for both.

THE MODEL IS THE ONE THE RULES FILE NAMES, QUOTED. `docs/rules/perception.md`
section 11 ("Models as they exist"), row "Object detector":

    YOLO-World-v2 `models/yolo_world.onnx`, vocabulary baked at build
    (`scripts/build_yolo_world.py`, sidecar `.classes.json`), imgsz from
    sidecar (default 640), score `0.35`, class-aware NMS `0.45`; `person`
    ignored on ingest; aliases `laptop`/`monitor` -> `screen`,
    `water_bottle` -> `bottle`
    (`config.py:75-88`; `object_detector.py:31-250`; `room_model.py:311-353`)

Every number in that row is carried verbatim below and every one of them is
cited at its constant. Nothing here is chosen.

WHAT IS RE-DERIVED, AND WHY IT IS NOT A CHOICE EITHER. RRRobot's
`scripts/build_yolo_world.py` and its `models/yolo_world.onnx` are not in the
read-only checkout on this box -- `~/Repos/RRRobot` carries
`service/config/yolo_world_vocab.json` (40 classes, version 1) and has no
`service/` models directory at all -- so the graph was re-exported here with
ultralytics' own exporter from `yolov8s-worldv2.pt`, with that same vocabulary
baked in by `set_classes`. The export command, the weight's provenance and the
sha256 are in `bench/31/gx10-1/export_yolo_world.py` and the results file. The
exported graph is `[1,3,640,640] -> [1,44,8400]`: 4 box rows and one row per
class, which is `4 + 40`.

WHY THE VOCABULARY IS IN THE GRAPH. YOLO-World's open vocabulary is a CLIP text
embedding the head multiplies against. `set_classes` runs CLIP once at export
and writes the result into the weights, so at inference there is no text
encoder -- an ordinary closed-set head over 40 classes. That is what makes it
affordable as a tick stage, and it is why changing the vocabulary is a rebuild
and not a config line.

THE RUNTIME IS THE ONE PART B.1 MEASURED AND KEPT. `onnx_runtimes.build_runner`
-- TensorRT off a prebuilt plan, the ONNX Runtime CUDA EP behind it, CPU last --
and the plan is built offline, never in the tick (`onnx_runtimes`: "NO ENGINE IS
EVER BUILT INSIDE THE TICK").

THE FRAME IS THE ONE THE FACE DETECTOR ALREADY COPIED TO THE HOST. This module
takes a host BGR array and nothing else; `objects.ObjectsStage` hands it
`FaceStage._frame`, the array `as_bgr` already built for `detect`. A second
device-to-host copy of a 1920x1080 frame would cost more than this detector's
whole inference, and there is no second copy: Part B.1's note that the frame
"has to come back either way today" is what makes the objects stage nearly free
of ingest cost.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .onnx_runtimes import DEFAULT_MODEL_DIR, Runner, build_runner
from .persistence import OBJECT_SIGHTING_SCORE
from .vocabulary import FIXED_ALIASES, label_of

log = logging.getLogger(__name__)

#: rules 11, "Object detector": score `0.35`. BRIEF 702b: RE-DERIVED for
#: YOLOE-26 s on the recorded sequences, not carried, and it came out 0.35
#: (`persistence.OBJECT_SIGHTING_SCORE`, where the derivation is).
SCORE_THRESHOLD = OBJECT_SIGHTING_SCORE

#: rules 11, same row: class-aware NMS `0.45`. CARRY. "Class-aware" is the
#: whole of the difference from `detect_faces.nms`: suppression happens within
#: a class and never across classes, so a bottle standing in front of a monitor
#: does not delete the monitor.
NMS_IOU = 0.45

#: rules 11, same row: "imgsz from sidecar (default 640)".
DEFAULT_IMGSZ = 640

#: rules 11, same row: "`person` ignored on ingest". The face path owns people
#: (rules 1: two writers, "the tick loop for people, the object worker for
#: objects"), and an object-detector person entity beside a tracked, identified
#: one would be two rows for one human -- the phantom-flap fault B.2 keyed the
#: person rows to avoid.
IGNORED_CLASSES = frozenset({"person"})

#: rules 11, same row: "aliases `laptop`/`monitor` -> `screen`, `water_bottle`
#: -> `bottle`" (`room_model.py:311-353`). CARRY, applied after the name is
#: normalised, so the vocabulary's "water bottle" and a model that says
#: "water_bottle" land on the same row.
#: BRIEF 702b (d): DERIVED from `vocabulary.FIXED_ALIASES`, the one alias
#: table, in the label spelling; the same three entries as before.
ALIASES = {label_of(k): label_of(v) for k, v in FIXED_ALIASES.items()}

#: The letterbox pad value ultralytics' own `LetterBox` uses, and therefore the
#: value the exported graph was calibrated against.
PAD_VALUE = 114

#: BRIEF 702b (1): THE MODEL IS YOLOE-26 s, ITS CLASS LIST A GRAPH INPUT.
#: `yoloe26s_tpe160` takes `text_feats [1, 160, 512]` beside the image, so the
#: list is data the stage writes between ticks (`set_vocabulary`) and not a
#: rebuild. 702 measured it on gx10-1: 4.38 ms a frame QUIET for the fused s
#: plan against the live YOLO-World's 3.65, +0.86 ms for the 160-slot input,
#: and the fixed 40 through the input matching the fused plan on 739 of 741
#: boxes (`docs/results/702-a-newer-detector-and-a-living-list.md` (1), (2b)).
#: Built offline by `object_plans` into `~/models/hexapod/702b`.
#:
#: THE OLD PLAN IS KEPT, AND IS ONE ENV LINE BACK:
#: `PERCEPTION_OBJECT_MODEL=yolo_world_v2s_640` loads the baked-vocabulary
#: YOLO-World graph from `DEFAULT_MODEL_DIR` exactly as before 702b (its
#: sidecar has no `text_feats`, so `set_vocabulary` refuses and the 40 stand).
TPE_MODEL = "yoloe26s_tpe160"
LEGACY_MODEL = "yolo_world_v2s_640"
MODEL_NAME = os.environ.get("PERCEPTION_OBJECT_MODEL", TPE_MODEL)
#: Where the 702b graphs live: beside, not inside, task 31's directory, so the
#: old plan's directory is untouched by the swap.
TPE_MODEL_DIR = os.environ.get(
    "PERCEPTION_OBJECT_MODEL_DIR", os.path.expanduser("~/models/hexapod/702b"))


def default_model_dir(name: str = MODEL_NAME) -> str:
    """The legacy graph lives in task 31's directory; every other in 702b's."""
    return DEFAULT_MODEL_DIR if name == LEGACY_MODEL else TPE_MODEL_DIR


def model_path(*, model_dir: str | Path | None = None, name: str = MODEL_NAME) -> Path:
    return Path(model_dir or default_model_dir(name)) / f"{name}.onnx"


def classes_path(*, model_dir: str | Path | None = None, name: str = MODEL_NAME) -> Path:
    """rules 11: "sidecar `.classes.json`"."""
    return Path(model_dir or default_model_dir(name)) / f"{name}.classes.json"


def normalise(label: str) -> str:
    """"water bottle" -> "water_bottle", then the alias table.

    One function so the alias table is applied to exactly one spelling and the
    room model's keys cannot drift from the detector's output.
    """
    name = "_".join(str(label).strip().lower().split())
    return ALIASES.get(name, name)


@dataclass
class ObjectDetection:
    """One object, in decoded-frame pixels."""

    bbox: tuple[float, float, float, float]     # x1, y1, x2, y2
    score: float
    label: str                                  # normalised and aliased
    raw_label: str                              # the vocabulary's own spelling

    @property
    def centre(self) -> tuple[float, float]:
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)

    def as_dict(self) -> dict[str, Any]:
        x1, y1, x2, y2 = self.bbox
        return {
            "label": self.label,
            "raw_label": self.raw_label,
            "score": round(float(self.score), 4),
            "bbox": [round(float(v), 2) for v in (x1, y1, x2 - x1, y2 - y1)],
        }


# --------------------------------------------------------- pre-processing


def letterbox(bgr, imgsz: int = DEFAULT_IMGSZ):
    """Ultralytics' `LetterBox(auto=False, scaleFill=False)`, then the blob.

    Returns `(blob, ratio, pad_w, pad_h)`. The image is CENTRED, not pasted at
    the top-left the way `detect_faces.preprocess` does it, because that is what
    ultralytics' exporter assumes and the box decode has to invert the same
    transform it was trained under.
    """
    import cv2
    import numpy as np

    h, w = bgr.shape[:2]
    ratio = min(imgsz / h, imgsz / w)
    rw, rh = int(round(w * ratio)), int(round(h * ratio))
    resized = (cv2.resize(bgr, (rw, rh), interpolation=cv2.INTER_LINEAR)
               if (rw, rh) != (w, h) else bgr)
    canvas = np.full((imgsz, imgsz, 3), PAD_VALUE, dtype=np.uint8)
    pad_w, pad_h = (imgsz - rw) // 2, (imgsz - rh) // 2
    canvas[pad_h:pad_h + rh, pad_w:pad_w + rw] = resized
    blob = cv2.dnn.blobFromImage(canvas, 1.0 / 255.0, (imgsz, imgsz), (0, 0, 0), swapRB=True)
    return np.ascontiguousarray(blob, dtype=np.float32), ratio, float(pad_w), float(pad_h)


# ------------------------------------------------------------- the decode


def class_aware_nms(boxes, scores, labels, iou_threshold: float = NMS_IOU) -> list[int]:
    """Greedy IoU NMS **within each class**. rules 11: class-aware NMS `0.45`."""
    import numpy as np

    keep: list[int] = []
    for label in set(labels):
        idx = [i for i, lab in enumerate(labels) if lab == label]
        order = sorted(idx, key=lambda i: -scores[i])
        while order:
            best = order.pop(0)
            keep.append(best)
            if not order:
                break
            bx = np.asarray([boxes[i] for i in order], dtype=np.float32)
            b = np.asarray(boxes[best], dtype=np.float32)
            x1 = np.maximum(b[0], bx[:, 0])
            y1 = np.maximum(b[1], bx[:, 1])
            x2 = np.minimum(b[2], bx[:, 2])
            y2 = np.minimum(b[3], bx[:, 3])
            inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
            area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
            area_x = np.clip(bx[:, 2] - bx[:, 0], 0, None) * np.clip(bx[:, 3] - bx[:, 1], 0, None)
            iou = inter / np.maximum(1e-9, area_b + area_x - inter)
            order = [i for i, keep_it in zip(order, iou <= iou_threshold, strict=True) if keep_it]
    return keep


def decode(raw, classes: list[str], *, ratio: float, pad_w: float, pad_h: float,
           frame_wh: tuple[int, int], score_threshold: float = SCORE_THRESHOLD,
           slots: int | None = None) -> list[ObjectDetection]:
    """`[1, 4+C, A]` -> detections in decoded-frame pixels.

    The exported head is already decoded: rows 0..3 are `cx, cy, w, h` in
    letterboxed pixels and rows 4.. are per-class sigmoid scores, so there is no
    DFL and no anchor grid to rebuild here (unlike SCRFD).

    BRIEF 702b: with `slots` (the class-input graph), the graph carries `slots`
    class rows and then the seg head's 32 mask coefficients, and ONLY THE FIRST
    `len(classes)` CLASS ROWS ARE READ: an unused slot is fed zeros and can
    never be reported, because it is never looked at.
    """
    import numpy as np

    arr = np.asarray(raw)
    if arr.ndim == 3:
        arr = arr[0]
    arr = arr.T                                     # (anchors, 4 + C [+ 32])
    if slots is None:
        n_cls = arr.shape[1] - 4
        if n_cls != len(classes):
            raise ValueError(f"graph has {n_cls} classes, sidecar has {len(classes)}")
    elif len(classes) > slots or arr.shape[1] < 4 + slots:
        raise ValueError(f"{len(classes)} names for {slots} slots in a "
                         f"{arr.shape[1]}-row head")
    if not classes:
        return []
    cls = arr[:, 4:4 + len(classes)]
    best = cls.argmax(axis=1)
    score = cls[np.arange(cls.shape[0]), best]
    hit = score >= score_threshold
    if not hit.any():
        return []
    xywh, best, score = arr[hit, :4], best[hit], score[hit]

    cx, cy, bw, bh = xywh[:, 0], xywh[:, 1], xywh[:, 2], xywh[:, 3]
    x1 = (cx - bw / 2.0 - pad_w) / ratio
    y1 = (cy - bh / 2.0 - pad_h) / ratio
    x2 = (cx + bw / 2.0 - pad_w) / ratio
    y2 = (cy + bh / 2.0 - pad_h) / ratio
    w, h = frame_wh
    x1 = np.clip(x1, 0, w - 1)
    x2 = np.clip(x2, 0, w - 1)
    y1 = np.clip(y1, 0, h - 1)
    y2 = np.clip(y2, 0, h - 1)

    boxes = [(float(a), float(b), float(c), float(d))
             for a, b, c, d in zip(x1, y1, x2, y2, strict=True)]
    raw_labels = [classes[int(i)] for i in best]
    labels = [normalise(name) for name in raw_labels]
    scores = [float(s) for s in score]

    out: list[ObjectDetection] = []
    for i in class_aware_nms(boxes, scores, labels):
        # rules 11: "`person` ignored ON INGEST" -- after NMS, not before, so a
        # person box still suppresses the class it belongs to and only then is
        # dropped. Suppressing before would be a different filter.
        if labels[i] in IGNORED_CLASSES:
            continue
        out.append(ObjectDetection(bbox=boxes[i], score=scores[i],
                                   label=labels[i], raw_label=raw_labels[i]))
    out.sort(key=lambda d: -d.score)
    return out


class ObjectDetector:
    """The graph, its vocabulary, and one `detect(bgr)`.

    BRIEF 702b (1). With a class-input graph (a sidecar carrying
    `text_feats`), the vocabulary is `self.classes` plus `self._feats`, the
    `[1, slots, 512]` array fed beside the image on every call, and
    `set_vocabulary` replaces both between ticks. It starts from the sidecar's
    `seed` list and the plan's seed features (`<name>.seed.npz`), so the first
    tick has the fixed 40 before any encoder has run.
    """

    def __init__(self, *, model_dir: str | Path | None = None,
                 runner: Runner | None = None, prefer: str = "auto",
                 score_threshold: float = SCORE_THRESHOLD,
                 name: str = MODEL_NAME) -> None:
        self.onnx_path = model_path(model_dir=model_dir, name=name)
        self.classes_path = classes_path(model_dir=model_dir, name=name)
        self.score_threshold = score_threshold
        sidecar = json.loads(Path(self.classes_path).read_text())
        self.classes: list[str] = list(sidecar["classes"])
        #: rules 11: "imgsz from sidecar (default 640)".
        self.imgsz = int(sidecar.get("imgsz", DEFAULT_IMGSZ))
        self.sidecar = sidecar
        tpe = sidecar.get("text_feats") or {}
        #: The class-input graph's slot count; None for a baked vocabulary.
        self.slots: int | None = int(tpe["slots"]) if tpe else None
        self.feature_dim = int(tpe.get("dim", 512)) if tpe else 0
        self._feats = None
        self.vocabulary_sets = 0
        self.vocabulary_at: float | None = None
        if self.slots is not None:
            self._load_seed()
        if runner is not None:
            self.runner, self.runtime_attempts = runner, ["supplied"]
        else:
            self.runner, self.runtime_attempts = build_runner(self.onnx_path, prefer=prefer)
        names = list(getattr(self.runner, "input_names", ["images"]))
        self.input_name = "images" if "images" in names else names[0]
        self.frames = 0
        self.detections = 0

    def _load_seed(self) -> None:
        import numpy as np

        seed = self.onnx_path.with_name(self.onnx_path.stem + ".seed.npz")
        self._feats = np.zeros((1, self.slots, self.feature_dim), dtype=np.float32)
        if not seed.exists():
            # No seed features: an empty list, never a list with zero vectors
            # under real names (a zero row scores every anchor alike).
            self.classes = []
            return
        with np.load(seed, allow_pickle=False) as data:
            names = [str(n) for n in data["names"]]
            feats = np.asarray(data["feats"], dtype=np.float32)
        self.set_vocabulary(names[:self.slots], feats[:self.slots])

    @property
    def takes_vocabulary(self) -> bool:
        return self.slots is not None

    def set_vocabulary(self, names: list[str], feats) -> None:
        """Write a new list between ticks: names into `classes`, raw text
        features into the first `len(names)` slots, zeros in the rest.

        The NEXT `detect` looks for exactly these names; there is no build and
        no copy beyond the one host-to-device copy every call already makes.
        """
        import numpy as np

        if self.slots is None:
            raise ValueError("this graph's vocabulary is baked; it takes no list")
        feats = np.asarray(feats, dtype=np.float32)
        if len(names) > self.slots:
            raise ValueError(f"{len(names)} names for {self.slots} slots")
        if feats.shape != (len(names), self.feature_dim):
            raise ValueError(f"features {feats.shape} for {len(names)} names")
        out = np.zeros((1, self.slots, self.feature_dim), dtype=np.float32)
        out[0, :len(names)] = feats
        self._feats = out
        self.classes = list(names)
        self.vocabulary_sets += 1

    def _head(self, outputs: list[Any]):
        """The box-and-score output: `output0` by name, else the first 3-D one."""
        names = list(getattr(self.runner, "output_names", []) or [])
        if "output0" in names:
            return outputs[names.index("output0")]
        for out in outputs:
            if getattr(out, "ndim", 0) == 3:
                return out
        return outputs[0]

    def detect(self, bgr) -> list[ObjectDetection]:
        blob, ratio, pad_w, pad_h = letterbox(bgr, self.imgsz)
        feed = {self.input_name: blob}
        if self.slots is not None:
            feed["text_feats"] = self._feats
        outputs = self.runner.run(feed)
        h, w = bgr.shape[:2]
        found = decode(self._head(outputs), self.classes, ratio=ratio, pad_w=pad_w,
                       pad_h=pad_h, frame_wh=(w, h), score_threshold=self.score_threshold,
                       slots=self.slots)
        self.frames += 1
        self.detections += len(found)
        return found

    def describe(self) -> dict[str, Any]:
        return {
            "model": str(self.onnx_path),
            "classes_sidecar": str(self.classes_path),
            "classes": len(self.classes),
            "slots": self.slots,
            "vocabulary_sets": self.vocabulary_sets,
            "imgsz": self.imgsz,
            "runtime": self.runner.info.as_dict(),
            "runtime_attempts": list(self.runtime_attempts),
            "score_threshold": self.score_threshold,
            "nms_iou": NMS_IOU,
            "ignored": sorted(IGNORED_CLASSES),
            "aliases": dict(ALIASES),
            "rules_row": ('docs/rules/perception.md section 11, "Object detector": '
                          "score 0.35, class-aware NMS 0.45, person ignored on "
                          "ingest; the model is YOLOE-26 s with the class list "
                          "as a graph input (brief 702b), YOLO-World-v2 one env "
                          "line back"),
            "frames": self.frames,
            "detections": self.detections,
        }

    def close(self) -> None:
        self.runner.close()


__all__ = [
    "ALIASES", "DEFAULT_IMGSZ", "IGNORED_CLASSES", "NMS_IOU", "PAD_VALUE",
    "LEGACY_MODEL", "SCORE_THRESHOLD", "TPE_MODEL", "TPE_MODEL_DIR", "ObjectDetection",
    "ObjectDetector", "class_aware_nms", "classes_path", "decode", "default_model_dir",
    "letterbox", "model_path", "normalise",
]
