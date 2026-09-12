"""The ArcFace 5-point alignment, and the two angular gates read off it.

Task 31 Part B.1, against `docs/rules/perception.md` sections 3, 4 and 11.

THIS MODULE IS WHY THE BRIEF SAYS "ArcFace" AND THE RULES FILE SAYS "AdaFace".
`docs/tasks/31-head-perception-slice-1.md` B.1 asks for "ArcFace embeddings for
identity"; rules 11, "Face embedder", says the embedder is **AdaFace IR-101
MS1MV2**, on "112x112 **ArcFace-aligned** tiles". The two name different things:
*ArcFace* here is the canonical 112x112 five-point template every modern face
embedder is trained against -- RRRobot's own `align.py`, which rules 3 cites for
the yaw ratio as "the 5 **ArcFace** landmarks" -- and *AdaFace* is the network
that consumes the tile. So the alignment is ArcFace's and the model is AdaFace's,
and both halves of the brief are satisfied at once. `embed_faces.py` carries the
model half; the resolution is written out in the results file.

THE TEMPLATE. The 112x112 canonical five points, in the order SCRFD emits them
(left eye, right eye, nose, left mouth corner, right mouth corner). "Left" is
the image's left, not the subject's. These five numbers are the alignment: an
embedder trained on tiles warped to them will not match tiles warped to anything
else, which is why they are a constant here and not a tunable.

THE WARP. A similarity transform (rotation, uniform scale, translation -- no
shear, no aspect change) fitted least-squares to the five correspondences, by
Umeyama's method. Implemented in numpy rather than pulled from `skimage`,
because `perception` declares no runtime dependencies (see
`perception/pyproject.toml`) and the whole estimator is twenty lines.

THE TWO ANGULAR GATES ARE CARRIES, AND THAT IS NOT AN OVERSIGHT. rules 4,
"Detection gates" lists three: "bbox short side `>= 140 px`; eye-line roll
`<= 45 deg`; yaw ratio `<= 0.7`", with the port note "re-derive **the pixel
floor** per input resolution". Only the pixel one is marked, and the reason is
structural: roll and the yaw ratio are **angles and ratios of landmark
positions**, so they are invariant to how many pixels the frame has. A ratio of
two distances measured in the same image does not change when the image is
scaled. The pixel floor is the one that does, and it is re-derived in
`pixel_scale.py`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

# ------------------------------------------------------------- the template

#: The canonical ArcFace 112x112 five-point template, (x, y), in SCRFD's
#: landmark order: left eye, right eye, nose, left mouth, right mouth.
#: rules 11, "Face embedder": "112x112 ArcFace-aligned tiles". CARRY -- these
#: are the coordinates the AdaFace checkpoint was trained against.
ARCFACE_112_TEMPLATE: tuple[tuple[float, float], ...] = (
    (38.2946, 51.6963),
    (73.5318, 51.5014),
    (56.0252, 71.7366),
    (41.5493, 92.3655),
    (70.7299, 92.2041),
)

#: The tile the embedder takes. rules 11, same row.
TILE_SIZE = 112

# ------------------------------------------------------------- the gates

#: rules 4, "Detection gates" (`presence.py:390`, `807-841`): eye-line roll
#: `<= 45 deg`. CARRY -- an angle between two landmarks, invariant to frame
#: resolution. Its recorded purpose is "purely to keep tracks ALIVE through head
#: turns" (`presence.py:386-389`).
MAX_EYE_ROLL_DEG = 45.0

#: rules 4, same row (`presence.py:397`): yaw ratio `<= 0.7`. CARRY, same
#: reason -- a ratio of two landmark distances in one image.
#: rules 3, "Yaw ratio", gives the scale: "~0.3 at 30 deg, ~0.5 at 45 deg,
#: ~0.8 at 60 deg", so 0.7 is a head turned a little past 50 degrees.
MAX_YAW_RATIO = 0.7


@dataclass(frozen=True)
class Pose:
    """What the five landmarks say about how the head is held.

    `yaw_ratio` and `eye_roll_deg` are the two gates; `attention` is not decided
    here -- rules 3 makes it the MEDIAN yaw ratio over a window with hysteresis,
    which is a track property and therefore Part B.2's.
    """

    yaw_ratio: float
    eye_roll_deg: float

    @property
    def passes_gates(self) -> bool:
        return (abs(self.eye_roll_deg) <= MAX_EYE_ROLL_DEG
                and self.yaw_ratio <= MAX_YAW_RATIO)

    def as_dict(self) -> dict[str, Any]:
        return {"yaw_ratio": round(self.yaw_ratio, 4),
                "eye_roll_deg": round(self.eye_roll_deg, 3)}


def head_pose(landmarks) -> Pose:
    """The yaw ratio and the eye-line roll from the five landmarks.

    rules 3, "Yaw ratio" (`align.py:71-99`, `presence.py:2830-2832`):

        abs(nose_x - eye_centre_x) / (mouth_y - eye_y)

    with `eye_centre_x` and `eye_y` the midpoint of the two eyes and `mouth_y`
    the midpoint of the two mouth corners. A degenerate face (eyes and mouth on
    one line, which a bad detection can produce) has no defined ratio; it is
    returned as `inf` so it fails the gate rather than dividing by zero.
    """
    import numpy as np

    lm = np.asarray(landmarks, dtype=np.float64).reshape(5, 2)
    left_eye, right_eye, nose, left_mouth, right_mouth = lm
    eye_centre_x = (left_eye[0] + right_eye[0]) / 2.0
    eye_y = (left_eye[1] + right_eye[1]) / 2.0
    mouth_y = (left_mouth[1] + right_mouth[1]) / 2.0
    span = mouth_y - eye_y
    ratio = float("inf") if span <= 1e-6 else abs(nose[0] - eye_centre_x) / span
    roll = math.degrees(math.atan2(right_eye[1] - left_eye[1],
                                   right_eye[0] - left_eye[0]))
    return Pose(yaw_ratio=ratio, eye_roll_deg=roll)


def similarity_transform(src, dst):
    """Least-squares similarity (rotation + uniform scale + translation).

    Umeyama 1991, "Least-squares estimation of transformation parameters
    between two point patterns", restricted to the similarity case. Returns the
    2x3 matrix `cv2.warpAffine` wants.

    No shear and no per-axis scale, deliberately: the template defines a rigid
    face shape and letting the fit stretch it would hand the embedder a tile
    the network was never trained on.
    """
    import numpy as np

    src = np.asarray(src, dtype=np.float64).reshape(-1, 2)
    dst = np.asarray(dst, dtype=np.float64).reshape(-1, 2)
    n = src.shape[0]
    src_mean, dst_mean = src.mean(axis=0), dst.mean(axis=0)
    src_c, dst_c = src - src_mean, dst - dst_mean
    cov = dst_c.T @ src_c / n
    u, s, vt = np.linalg.svd(cov)
    d = np.ones(2)
    if np.linalg.det(u) * np.linalg.det(vt) < 0:
        # A reflection fits the points better than a rotation, which for a face
        # means the landmarks are mirrored or garbage. Force a rotation.
        d[-1] = -1.0
    rotation = u @ np.diag(d) @ vt
    var = (src_c ** 2).sum() / n
    scale = 1.0 if var < 1e-12 else float((s * d).sum() / var)
    translation = dst_mean - scale * rotation @ src_mean
    matrix = np.zeros((2, 3), dtype=np.float64)
    matrix[:, :2] = scale * rotation
    matrix[:, 2] = translation
    return matrix


def align_tile(image, landmarks, *, size: int = TILE_SIZE):
    """Warp one face to the canonical 112x112 tile. BGR in, BGR out.

    `image` is the WHOLE decoded frame at 1920x1080 and `landmarks` are in that
    frame's coordinates, never the detector's letterboxed input -- so the tile
    is cut at full resolution whatever resolution the detector ran at. That is
    the reason `detect_faces` maps everything back before returning it: running
    the detector at 960x540 must cost detection recall, not tile quality.
    """
    import cv2
    import numpy as np

    matrix = similarity_transform(np.asarray(landmarks).reshape(5, 2),
                                  np.asarray(ARCFACE_112_TEMPLATE))
    return cv2.warpAffine(image, matrix, (size, size), flags=cv2.INTER_LINEAR,
                          borderValue=0.0)


__all__ = [
    "ARCFACE_112_TEMPLATE", "MAX_EYE_ROLL_DEG", "MAX_YAW_RATIO", "Pose",
    "TILE_SIZE", "align_tile", "head_pose", "similarity_transform",
]
