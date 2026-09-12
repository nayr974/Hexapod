"""SCRFD-10GF: the face detector. Task 31 Part B.1.

THE MODEL. SCRFD-10GF, "the one 6.3 keeps"
(`docs/tasks/31-head-perception-slice-1.md` B.1). **The 1920 variant is
dropped** -- `docs/rules/perception.md` section 14, "Dropped by the plan": "The
1920 SCRFD variant: `service/tools/make_scrfd_hires.py` ... '1920 -> ~93ms on
the Mac's CoreML'". So is YuNet (section 14 again), which was RRRobot's *code
default* while the comment recommended SCRFD; caveat 2 records that which of
the two actually ran there is not readable from the repo. Here there is one
detector and it is named in the unit's env file.

WHERE THE ONNX CAME FROM, AND WHAT COULD NOT BE DONE. The brief asks for SCRFD
exported to ONNX with "source repo, revision, and the exact export command". The
torch -> ONNX export could **not** be run on this box, and the attempt is
recorded in full in `bench/31/gx10-1/scrfd-export-attempt.txt`: InsightFace's
`detection/scrfd/tools/scrfd2onnx.py` needs the vendored mmdet 2.x stack, whose
`requirements/runtime.txt` does not resolve under Python 3.12 on aarch64, and --
independently of that -- the SCRFD_10G_KPS `.pth` is published only behind a
OneDrive interactive link, so there is no checkpoint to convert even with a
working toolchain. What runs is **InsightFace's own export of the same model**,
`det_10g.onnx` from the `buffalo_l` pack of release v0.7, specialised to the two
input sizes by `bench/31/gx10-1/export_scrfd.py`, which is the recorded export
command. Paths and sha256s are in the results file.

THE THRESHOLDS ARE CARRIES. rules 11, "Face detector (recommended)":
"letterbox `1280x1280`, score `0.5`, NMS `0.4`, strides 8/16/32, 2 anchors".
Score, NMS, the strides and the anchor count are carried verbatim below. The
`1280x1280` is the SCRFD-1280 variant's own input and is NOT a threshold; the
brief replaces it with its own two sizes ("on the 1080p frame and on a 960x540
downscale"), so what is carried from that cell is the *letterbox* -- aspect
preserved, padded, never stretched.

THE THREE DETECTION GATES ARE NOT ONE GATE, AND THE RULES FILE SAYS SO IN ITS
REASON COLUMN. rules 4, "Detection gates" lists "bbox short side `>= 140 px`;
eye-line roll `<= 45 deg`; yaw ratio `<= 0.7`" and gives two different reasons
for them:

  * the pixel floor: "Lowered 180->140 so two people standing back from the
    camera (faces ~180-260 px) **don't flicker in/out**" -- that is a gate on
    whether a face is *seen at all*, so it drops the detection.
  * roll and yaw: "purpose is **purely to keep tracks ALIVE through head
    turns**" (`presence.py:386-389`) -- a face turned past them is still a face
    and must keep its track; what it must not do is contribute an embedding,
    because a 60-degree profile warped to a frontal template is exactly the
    garbage vote rules 2's "Inline embed failure" row exists to keep out.

So the floor filters, and the two angles set `identifiable`. Both are recorded
on every detection either way, so Part B.2's tracker sees the same rows.

THE FLOOR ITSELF IS RE-DERIVED, NOT PORTED: 140 px was measured at 2304x1296 and
we decode 1920x1080. `pixel_scale.py` holds the derivation and the number.

COORDINATES. Everything this module returns is in **decoded-frame pixels
(1920x1080)** -- detections are un-letterboxed before any gate is evaluated, so
the 960x540 path and the 1080p path gate identically and `align_tile` cuts its
112x112 from the full-resolution frame either way.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .align import MAX_EYE_ROLL_DEG, MAX_YAW_RATIO, Pose, head_pose
from .onnx_runtimes import DEFAULT_MODEL_DIR, Runner, build_runner
from .pixel_scale import DECODED_H, DECODED_W, MIN_FACE_PIXELS

log = logging.getLogger(__name__)

# ------------------------------------------------------------- the carries

#: rules 11, "Face detector (recommended)": score `0.5`. CARRY.
SCORE_THRESHOLD = 0.5

#: rules 11, same row: NMS `0.4`. CARRY.
NMS_IOU = 0.4

#: rules 11, same row: strides 8/16/32. CARRY.
STRIDES: tuple[int, ...] = (8, 16, 32)

#: rules 11, same row: 2 anchors. CARRY. SCRFD stacks the two anchors of a grid
#: cell adjacently, so row `2*k` and `2*k+1` share centre `k`.
NUM_ANCHORS = 2

#: InsightFace's own pre-processing for this graph: `blobFromImage(img,
#: 1/128.0, size, (127.5,)*3, swapRB=True)`. Not a rules-file constant -- it is
#: part of the exported network's contract, and getting it wrong produces
#: detections that look plausible and score badly.
INPUT_MEAN = 127.5
INPUT_STD = 128.0

# --------------------------------------------------------------- the sizes

#: The two the brief names, letterboxed to a multiple of 32 (the largest
#: stride). 1920x1080 -> 1920x1088 is 8 rows of pad at scale 1.0; 960x540 ->
#: 960x544 is 4 rows at scale 0.5. Aspect is exact in both, so nothing is
#: stretched and the un-letterbox is a single divide.
INPUT_SIZES: dict[str, tuple[int, int]] = {   # label -> (height, width)
    "1080p": (1088, 1920),
    "540p": (544, 960),
}

#: THE DEFAULT IS 540p, AND IT WAS MEASURED, NOT PREFERRED.
#: `bench/31/gx10-1/bench_resolution_choice.py` on a 1920x1080 q65 frame with
#: six faces in it, TensorRT, 2026-09-12:
#:
#:   detect stage (preprocess + infer + decode + NMS + gates)
#:       1080p  25.70 ms p50 / 26.48 p95      540p  4.88 ms p50 / 5.07 p95
#:   same six faces embedded from each path's landmarks, aligned out of the
#:   SAME full-resolution frame:
#:       cosine  min 0.9919, mean 0.9941      landmarks within 1.7-3.7 px
#:
#: So the downscale is 5.3x cheaper and costs essentially nothing in the units
#: the gallery threshold is in (0.4): the 540p path's landmarks and the 1080p
#: path's produce the same person. That holds only because alignment cuts the
#: 112x112 tile out of the **full-resolution** frame either way -- the downscale
#: costs detection resolution, never tile quality -- which is the reason
#: everything here is un-letterboxed back to frame coordinates first.
#:
#: What the downscale DOES cost: the bbox short side disagrees by up to 4.2 %
#: between the paths, so a face sitting exactly on the re-derived 116.7 px floor
#: can cross it on one path and not the other. Part B.2's persistence and the
#: enter/leave hysteresis (rules 5) are what absorb a boundary flicker, and that
#: is their job; it is recorded here so nobody re-discovers it as a bug.
#:
#: `PERCEPTION_DETECT_SIZE=1080p` takes the other path with no code change, and
#: Part C flips it if the tick budget turns out to have room to spare.
DEFAULT_SIZE = os.environ.get("PERCEPTION_DETECT_SIZE", "540p")


def model_path(size: str = DEFAULT_SIZE, *, model_dir: str | Path = DEFAULT_MODEL_DIR) -> Path:
    h, w = INPUT_SIZES[size]
    return Path(model_dir) / f"scrfd_10g_{w}x{h}.onnx"


# ---------------------------------------------------------------- the rows


@dataclass
class Detection:
    """One face, in decoded-frame pixels.

    `admitted` is the pixel floor and `identifiable` the two angular gates; see
    the module docstring for why they are not the same decision.
    """

    bbox: tuple[float, float, float, float]      # x1, y1, x2, y2
    score: float
    landmarks: Any                                # (5, 2) float32, decoded-frame px
    pose: Pose
    admitted: bool
    identifiable: bool
    reasons: list[str] = field(default_factory=list)

    @property
    def short_side(self) -> float:
        x1, y1, x2, y2 = self.bbox
        return min(x2 - x1, y2 - y1)

    @property
    def centre(self) -> tuple[float, float]:
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)

    def as_dict(self) -> dict[str, Any]:
        x1, y1, x2, y2 = self.bbox
        return {
            "bbox": [round(v, 2) for v in (x1, y1, x2 - x1, y2 - y1)],   # x,y,w,h
            "score": round(float(self.score), 4),
            "landmarks": [[round(float(a), 2), round(float(b), 2)]
                          for a, b in self.landmarks],
            "short_side_px": round(self.short_side, 2),
            "admitted": self.admitted,
            "identifiable": self.identifiable,
            "reasons": list(self.reasons),
            **self.pose.as_dict(),
        }


# --------------------------------------------------------- pre-processing


def preprocess(bgr, size: str = DEFAULT_SIZE):
    """Letterbox and blob one BGR frame. Returns `(blob, scale)`.

    `scale` is what maps network pixels back to decoded-frame pixels: divide.
    Aspect is preserved and the image is pasted at the top-left of a zero
    canvas, which is InsightFace's own convention and the one the exported
    graph's anchors assume.

    WHERE THE TIME GOES, because it is not where it looks.
    `bench/31/gx10-1/resolution-choice.json`: at 1080p this costs 12.95 ms p50,
    of which the resize and the pad are 0.26 ms and **`cv2.dnn.blobFromImage` is
    12.02 ms** -- the BGR->RGB swap, the scale and the HWC->CHW transpose over
    25 MB of float32, single-threaded and memory-bound on this ARM core. At 540p
    the same call is 0.42 ms. So at 1080p the host pre-processing costs MORE than
    the TensorRT inference it feeds (10.03 ms), which is the other half of why
    the default is 540p, and it is also the thing a device-side resize would fix
    if a later slice wants the full-resolution path cheaply.
    """
    import cv2
    import numpy as np

    out_h, out_w = INPUT_SIZES[size]
    h, w = bgr.shape[:2]
    scale = min(out_w / w, out_h / h)
    rw, rh = int(round(w * scale)), int(round(h * scale))
    if (rw, rh) != (w, h):
        resized = cv2.resize(bgr, (rw, rh), interpolation=cv2.INTER_LINEAR)
    else:
        resized = bgr
    canvas = np.zeros((out_h, out_w, 3), dtype=np.uint8)
    canvas[:rh, :rw] = resized
    blob = cv2.dnn.blobFromImage(canvas, 1.0 / INPUT_STD, (out_w, out_h),
                                 (INPUT_MEAN, INPUT_MEAN, INPUT_MEAN), swapRB=True)
    return np.ascontiguousarray(blob, dtype=np.float32), scale


# ------------------------------------------------------------- the decode


def _anchor_centres(height: int, width: int, stride: int):
    """Grid centres for one stride, each repeated `NUM_ANCHORS` times.

    Cached per (h, w, stride): the grids never change for a fixed input size,
    and rebuilding a 65,280 x 2 array every tick is pure waste.
    """
    import numpy as np

    key = (height, width, stride)
    hit = _ANCHOR_CACHE.get(key)
    if hit is not None:
        return hit
    rows, cols = height // stride, width // stride
    ys, xs = np.mgrid[:rows, :cols]
    centres = np.stack([xs, ys], axis=-1).astype(np.float32).reshape(-1, 2) * stride
    if NUM_ANCHORS > 1:
        centres = np.repeat(centres, NUM_ANCHORS, axis=0)
    _ANCHOR_CACHE[key] = centres
    return centres


_ANCHOR_CACHE: dict[tuple[int, int, int], Any] = {}


def nms(boxes, scores, iou_threshold: float = NMS_IOU) -> list[int]:
    """Plain greedy IoU NMS, highest score first. rules 11: NMS `0.4`."""
    import numpy as np

    x1, y1, x2, y2 = boxes[:, 0], boxes[:, 1], boxes[:, 2], boxes[:, 3]
    areas = np.maximum(0.0, x2 - x1) * np.maximum(0.0, y2 - y1)
    order = scores.argsort()[::-1]
    keep: list[int] = []
    while order.size > 0:
        i = int(order[0])
        keep.append(i)
        if order.size == 1:
            break
        rest = order[1:]
        xx1 = np.maximum(x1[i], x1[rest])
        yy1 = np.maximum(y1[i], y1[rest])
        xx2 = np.minimum(x2[i], x2[rest])
        yy2 = np.minimum(y2[i], y2[rest])
        inter = np.maximum(0.0, xx2 - xx1) * np.maximum(0.0, yy2 - yy1)
        union = areas[i] + areas[rest] - inter
        iou = np.where(union > 0, inter / np.maximum(union, 1e-9), 0.0)
        order = rest[iou <= iou_threshold]
    return keep


def decode(outputs: list, size: str, scale: float, *,
           score_threshold: float = SCORE_THRESHOLD):
    """SCRFD's nine tensors -> boxes, scores and landmarks in FRAME pixels.

    The graph emits, in order, scores for strides 8/16/32, then bbox distances,
    then keypoints: nine tensors, three per head. Distances are in stride units
    from the anchor centre (left, top, right, bottom), keypoints are five
    (dx, dy) pairs in the same units -- so every value is multiplied by its
    stride and then divided by the letterbox `scale` to land in decoded-frame
    coordinates.
    """
    import numpy as np

    height, width = INPUT_SIZES[size]
    n = len(STRIDES)
    boxes_all, scores_all, kps_all = [], [], []
    for i, stride in enumerate(STRIDES):
        scores = np.asarray(outputs[i]).reshape(-1)
        keep = scores >= score_threshold
        if not keep.any():
            continue
        centres = _anchor_centres(height, width, stride)[keep]
        dist = np.asarray(outputs[n + i]).reshape(-1, 4)[keep] * stride
        kps = np.asarray(outputs[2 * n + i]).reshape(-1, 5, 2)[keep] * stride
        boxes = np.stack([
            centres[:, 0] - dist[:, 0], centres[:, 1] - dist[:, 1],
            centres[:, 0] + dist[:, 2], centres[:, 1] + dist[:, 3],
        ], axis=-1)
        kps = kps + centres[:, None, :]
        boxes_all.append(boxes)
        scores_all.append(scores[keep])
        kps_all.append(kps)

    if not boxes_all:
        empty = np.zeros((0, 4), dtype=np.float32)
        return empty, np.zeros((0,), dtype=np.float32), np.zeros((0, 5, 2), dtype=np.float32)

    boxes = np.concatenate(boxes_all).astype(np.float32) / scale
    scores = np.concatenate(scores_all).astype(np.float32)
    kps = np.concatenate(kps_all).astype(np.float32) / scale
    keep = nms(boxes, scores)
    return boxes[keep], scores[keep], kps[keep]


# ------------------------------------------------------------ the detector


class FaceDetector:
    """SCRFD on whichever runtime built, with the three gates applied.

    Construction builds the runtime (TensorRT, else the CUDA EP, else the CPU
    EP) and records the whole attempt log on `runtime_attempts`, so a box that
    fell back says so on its first minute summary instead of quietly running
    a detector eight times slower than the table says.
    """

    def __init__(self, *, size: str = DEFAULT_SIZE, model_dir: str | Path = DEFAULT_MODEL_DIR,
                 runner: Runner | None = None, prefer: str = "auto",
                 min_face_px: float = MIN_FACE_PIXELS) -> None:
        if size not in INPUT_SIZES:
            raise ValueError(f"unknown detect size {size!r}; have {sorted(INPUT_SIZES)}")
        self.size = size
        self.min_face_px = float(min_face_px)
        self.onnx_path = model_path(size, model_dir=model_dir)
        if runner is not None:
            self.runner, self.runtime_attempts = runner, ["supplied"]
        else:
            self.runner, self.runtime_attempts = build_runner(self.onnx_path, prefer=prefer)
        self.input_name = getattr(self.runner, "input_names", ["input.1"])[0]

    # -- the two halves, separable so the bench can time them apart ----------

    def infer(self, blob) -> list:
        return self.runner.run({self.input_name: blob})

    def gate(self, boxes, scores, kps) -> list[Detection]:
        out: list[Detection] = []
        for box, score, lm in zip(boxes, scores, kps, strict=True):
            pose = head_pose(lm)
            short_side = float(min(box[2] - box[0], box[3] - box[1]))
            reasons: list[str] = []
            admitted = short_side >= self.min_face_px
            if not admitted:
                reasons.append(f"short side {short_side:.1f} px < {self.min_face_px:.1f}")
            identifiable = True
            if abs(pose.eye_roll_deg) > MAX_EYE_ROLL_DEG:
                identifiable = False
                reasons.append(f"eye roll {pose.eye_roll_deg:.1f} deg > {MAX_EYE_ROLL_DEG}")
            if not (pose.yaw_ratio <= MAX_YAW_RATIO):
                identifiable = False
                reasons.append(f"yaw ratio {pose.yaw_ratio:.2f} > {MAX_YAW_RATIO}")
            out.append(Detection(
                bbox=(float(box[0]), float(box[1]), float(box[2]), float(box[3])),
                score=float(score), landmarks=lm, pose=pose,
                admitted=admitted, identifiable=identifiable, reasons=reasons,
            ))
        return out

    def detect(self, bgr, *, keep_rejected: bool = False) -> list[Detection]:
        """One frame in, faces out. Frame coordinates, gates applied."""
        blob, scale = preprocess(bgr, self.size)
        boxes, scores, kps = decode(self.infer(blob), self.size, scale)
        found = self.gate(boxes, scores, kps)
        return found if keep_rejected else [d for d in found if d.admitted]

    def describe(self) -> dict[str, Any]:
        """What a run records about the detector, once, at start."""
        return {
            "model": str(self.onnx_path),
            "size": self.size,
            "input_hw": list(INPUT_SIZES[self.size]),
            "decoded_frame": [DECODED_W, DECODED_H],
            "runtime": self.runner.info.as_dict(),
            "runtime_attempts": list(self.runtime_attempts),
            "score_threshold": SCORE_THRESHOLD,
            "nms_iou": NMS_IOU,
            "strides": list(STRIDES),
            "num_anchors": NUM_ANCHORS,
            "min_face_px": round(self.min_face_px, 3),
            "max_eye_roll_deg": MAX_EYE_ROLL_DEG,
            "max_yaw_ratio": MAX_YAW_RATIO,
        }

    def close(self) -> None:
        self.runner.close()


__all__ = [
    "DEFAULT_SIZE", "INPUT_MEAN", "INPUT_SIZES", "INPUT_STD", "NMS_IOU",
    "NUM_ANCHORS", "SCORE_THRESHOLD", "STRIDES", "Detection", "FaceDetector",
    "decode", "model_path", "nms", "preprocess",
]
