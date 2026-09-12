"""AdaFace IR-101 MS1MV2: the identity embedder. Task 31 Part B.1.

WHICH MODEL, AND THE DISCREPANCY THIS RESOLVES. The brief
(`docs/tasks/31-head-perception-slice-1.md` B.1) says "**ArcFace** embeddings for
identity". `docs/rules/perception.md` section 11, "Face embedder", says:

    "AdaFace IR-101 MS1MV2 `models/adaface_ir101.onnx`, 112x112 ArcFace-aligned
     tiles, 512-d L2-normalized, hflip TTA on, fixed batch of 2"

**The rules file is what is implemented**, and the two statements are not in
conflict once "ArcFace" is read as what rules 11 itself uses it for in that same
sentence: the *alignment*. Section 3 does the same -- the yaw ratio comes "from
the 5 **ArcFace** landmarks". The canonical ArcFace 112x112 five-point template
is in `align.py`; the network that consumes the tile is AdaFace. The brief's own
Part A preamble names `docs/rules/perception.md` as "the specification this slice
implements against", which settles it where the two disagree at all. Recorded in
`docs/results/31-head-perception-slice-1.md` rather than resolved silently.

(InsightFace's actual ArcFace, `w600k_r50.onnx`, arrived in the same buffalo_l
pack that supplied the detector and is on this box unused, so the alternative
reading can be tested against a gallery the day one exists.)

THE EXPORT. `bench/31/gx10-1/export_adaface.py`, from the AdaFace author's own
CVLface release of the MS1MV2 IR-101 weights:

    repo      https://huggingface.co/minchul/cvlface_adaface_ir101_ms1mv2
    revision  afdb94f8190f4cd8ea1467258ce65f1d76033b63

All 917 checkpoint tensors loaded with nothing missing and nothing unexpected;
the command, the sha256s and the versions are in the results file.

PRE-PROCESSING IS NOT GUESSED. That revision's `config.json` says
`color_space: RGB`, `input_size: [3,112,112]`, and its README's own snippet is
`Normalize(mean=[0.5]*3, std=[0.5]*3)` -- so RGB, `(x/255 - 0.5) / 0.5`, i.e.
[-1, 1]. `models/base/__init__.py` sets `input_color_flip` only when the config
says BGR, and this one says RGB, so the network takes RGB with no flip and
`_to_tensor` below converts once from the frame's BGR.

hflip TTA, AND WHY IT IS A SUM AND NOT A CONCATENATION. rules 11 asks for "hflip
TTA on, fixed batch of 2" AND for "512-d L2-normalized". Those two together
exclude the other common TTA form -- concatenating the tile's and the mirror's
embeddings, which gives 1024 -- so the two are summed and the sum is
re-normalised, which is the form that keeps the dimension and the unit norm.
The fixed batch of 2 is the tile and its mirror in one call, which is also
exactly the shape the TensorRT engine is built for
(`adaface_ir101_ms1mv2_b2.onnx`).

COST, MEASURED. `bench/31/gx10-1/faces-bench.json`, batch-2, device-resident:
TensorRT 5.73 ms p50, CUDA EP 6.90 ms p50. That is **per face**, so the
embedder, not the detector, is what sets the tick's cost in a room with several
people -- the number Part C needs when it decides the cadence.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from .align import TILE_SIZE, align_tile
from .onnx_runtimes import DEFAULT_MODEL_DIR, Runner, build_runner

log = logging.getLogger(__name__)

#: rules 11, "Face embedder": 512-d. CARRY.
EMBEDDING_DIM = 512

#: rules 11, same row: "fixed batch of 2" -- the tile and its mirror.
TTA_BATCH = 2

#: From the checkpoint's own `config.json` / README, not from the rules file:
#: RGB in [-1, 1].
PIXEL_MEAN = 0.5
PIXEL_STD = 0.5

#: rules 11, same row: "hflip TTA on". Off is a measurement, not a default.
HFLIP_TTA = os.environ.get("PERCEPTION_EMBED_TTA", "1").strip() not in ("0", "false", "no")

MODEL_BASENAME = "adaface_ir101_ms1mv2_b2.onnx"


def model_path(*, model_dir: str | Path = DEFAULT_MODEL_DIR) -> Path:
    return Path(model_dir) / MODEL_BASENAME


def l2_normalise(vec):
    import numpy as np

    arr = np.asarray(vec, dtype=np.float32)
    norm = np.linalg.norm(arr, axis=-1, keepdims=True)
    return arr / np.maximum(norm, 1e-12)


def to_tensor(tile_bgr):
    """One 112x112 BGR tile -> the network's `(1, 3, 112, 112)` RGB tensor."""
    import numpy as np

    tile = np.asarray(tile_bgr)
    if tile.shape[:2] != (TILE_SIZE, TILE_SIZE):
        raise ValueError(f"tile is {tile.shape[:2]}, want ({TILE_SIZE}, {TILE_SIZE})")
    rgb = tile[:, :, ::-1].astype(np.float32) / 255.0
    rgb = (rgb - PIXEL_MEAN) / PIXEL_STD
    return np.ascontiguousarray(rgb.transpose(2, 0, 1)[None], dtype=np.float32)


class FaceEmbedder:
    """AdaFace on whichever runtime built. One face per call, TTA inside it.

    The graph's batch is fixed at 2 because that is the TTA pair; several faces
    in one frame are several calls, not one bigger batch. A batched-over-faces
    graph is a real optimisation and a real re-export, and it belongs with the
    tick-budget measurement in Part C rather than being guessed at here.
    """

    def __init__(self, *, model_dir: str | Path = DEFAULT_MODEL_DIR,
                 runner: Runner | None = None, prefer: str = "auto",
                 tta: bool = HFLIP_TTA) -> None:
        self.onnx_path = model_path(model_dir=model_dir)
        self.tta = bool(tta)
        if runner is not None:
            self.runner, self.runtime_attempts = runner, ["supplied"]
        else:
            self.runner, self.runtime_attempts = build_runner(self.onnx_path, prefer=prefer)
        self.input_name = getattr(self.runner, "input_names", ["tile"])[0]

    def embed_tile(self, tile_bgr):
        """A 112x112 aligned BGR tile -> one L2-normalised 512-d vector."""
        import numpy as np

        tensor = to_tensor(tile_bgr)
        # The engine's batch is 2 whether or not TTA is on; with TTA off the
        # second row is the same tile and its output is discarded, which costs
        # a duplicated forward pass and keeps ONE engine instead of two.
        mirror = tensor[:, :, :, ::-1] if self.tta else tensor
        batch = np.ascontiguousarray(np.concatenate([tensor, mirror], axis=0))
        out = np.asarray(self.runner.run({self.input_name: batch})[0], dtype=np.float32)
        if not self.tta:
            return l2_normalise(out[0])
        # rules 11 asks for hflip TTA AND a 512-d result, so: sum, renormalise.
        return l2_normalise(out[0] + out[1])

    def embed_face(self, frame_bgr, landmarks):
        """The whole path: align the face out of the FULL frame, then embed."""
        return self.embed_tile(align_tile(frame_bgr, landmarks))

    def describe(self) -> dict[str, Any]:
        return {
            "model": str(self.onnx_path),
            "dim": EMBEDDING_DIM,
            "tta_hflip": self.tta,
            "tta_batch": TTA_BATCH,
            "tile": [TILE_SIZE, TILE_SIZE],
            "colour": "RGB",
            "normalisation": "(x/255 - 0.5) / 0.5",
            "runtime": self.runner.info.as_dict(),
            "runtime_attempts": list(self.runtime_attempts),
        }

    def close(self) -> None:
        self.runner.close()


__all__ = [
    "EMBEDDING_DIM", "HFLIP_TTA", "MODEL_BASENAME", "PIXEL_MEAN", "PIXEL_STD",
    "TTA_BATCH", "FaceEmbedder", "l2_normalise", "model_path", "to_tensor",
]
