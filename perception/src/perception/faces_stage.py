"""The detector and the embedder as two tick stages. Task 31 Part B.1.

REGISTERING WITH THE RING. `tick.py` times whatever it is given by name and
needs nothing else: "They attach as `Stage` objects -- a name and a call that
takes the tick's `FrameSlot` -- and the ring times them by name the moment they
exist, with no change to this file." So there are **two** stages here, not one:
`detect` and `identify`, because that is the split RRRobot's own phase table
kept (rules 10, "Tick phases": "fetch, decode, motion, detect, identify ...")
and because their costs scale with different things -- `detect` with the frame,
`identify` with the number of faces in it.

CAVEAT 8 IS THE CONTRACT, AND IT IS WHY A STALE FRAME COSTS NOTHING.
`tick.py`: "EVERY STAGE IS CALLED ON EVERY TICK ... A frozen camera and a dark
camera both reach every stage with `FrameSlot.fresh=False`". Both stages honour
that by being *called* and doing no inference: re-running SCRFD on a frame it
already saw would burn 10 ms to produce the same boxes and, far worse, would
re-assert those faces as if they were seen again -- which is the exact shape of
the fault caveat 8 names ("a camera that freezes on one frame keeps everyone
present until the fetch errors"). `FaceStage.last` carries `fresh=False` and the
age, and Part B.2's tracker ages on it exactly as it ages on no frame at all.

THE FRAME ARRIVES IN WHATEVER THE DECODER BUILT. `ingest_head.probe_decoders`
may hand back an `nvidia.nvimgcodec` device image, a torchvision CUDA tensor, a
`cv2` BGR array or a PIL image, and it records which. `as_bgr` below normalises
all four to one host BGR array. **On the two GPU paths that is a device-to-host
copy**, which is a real cost and is not hidden: the preprocessing in
`detect_faces.preprocess` is OpenCV on the host, so the frame has to come back
either way today. Removing the copy means doing the letterbox and the
mean/scale on the device (CV-CUDA or cupy), which is a dependency decision and
a later slice's; `bench/31/gx10-1/faces-bench.json` records what the round trip
costs so the decision has a number behind it.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

from .detect_faces import DEFAULT_SIZE, Detection, FaceDetector
from .embed_faces import FaceEmbedder
from .gallery import Gallery, Match, load_gallery
from .ingest_head import FrameSlot

log = logging.getLogger(__name__)


def _rgb_to_bgr(arr):
    """RGB HWC -> contiguous BGR, by the fast route when cv2 is here.

    MEASURED, `bench/31/gx10-1/asbgr-copy-probe.txt` (2026-09-12): the numpy
    reverse `np.ascontiguousarray(arr[:, :, ::-1])` costs **4.40 ms** on a
    1920x1080 frame and `cv2.cvtColor(arr, COLOR_RGB2BGR)` costs **0.073 ms** --
    sixty times less, for the same bytes. The slice was charged to the `detect`
    stage and was most of why the nvJPEG path measured ~10 ms slower per tick
    than the CPU decoder, which is the opposite of what a GPU decoder is for.

    cv2 is imported lazily and the slice kept as the fallback, because this
    module must stay importable in the brain's venv, which has no cv2 (the
    CLAUDE.md rule about `uv sync --all-extras`).
    """
    import numpy as np  # numpy is imported lazily in this module, as `as_bgr` does.

    try:
        import cv2
    except ModuleNotFoundError:
        return np.ascontiguousarray(arr[:, :, ::-1])
    return cv2.cvtColor(np.ascontiguousarray(arr), cv2.COLOR_RGB2BGR)


def as_bgr(image: Any):
    """Whatever the decoder built -> one host BGR `uint8` HWC array.

    Handles, in the order `ingest_head.DECODER_ORDER` tries them:
      * `nvidia.nvimgcodec` image -- RGB on the device, `.cpu()` brings it back
      * a torch CUDA tensor from `torchvision.io.decode_jpeg` -- CHW RGB
      * a `cv2.imdecode` array -- already HWC BGR, returned untouched
      * a PIL image -- HWC RGB
    Returns None for None, so a dark tick is not an exception.
    """
    import numpy as np

    if image is None:
        return None

    # cv2 already gives us exactly what we want.
    if isinstance(image, np.ndarray):
        if image.ndim == 3 and image.shape[2] == 3:
            return image
        raise ValueError(f"unexpected decoded array shape {image.shape}")

    # torch tensor: CHW, RGB, possibly on the device.
    if hasattr(image, "permute") and hasattr(image, "cpu"):
        arr = image.detach().cpu().permute(1, 2, 0).numpy()
        return _rgb_to_bgr(arr)

    # nvimgcodec: `.cpu()` returns a host image the buffer protocol reaches.
    if hasattr(image, "cpu"):
        arr = np.asarray(image.cpu())
        return _rgb_to_bgr(arr)

    # PIL.
    if hasattr(image, "convert"):
        arr = np.asarray(image.convert("RGB"))
        return _rgb_to_bgr(arr)

    raise TypeError(f"cannot turn {type(image)!r} into a BGR frame")


@dataclass
class Face:
    """One detected face and, when it was worth embedding, its identity."""

    detection: Detection
    embedding: Any = None
    match: Match | None = None
    embed_ms: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        row = self.detection.as_dict()
        row["embedded"] = self.embedding is not None
        row["identity"] = self.match.as_dict() if self.match else None
        return row


@dataclass
class FrameFaces:
    """What one tick saw. The row Part B.2's tracker consumes.

    `fresh` is `FrameSlot.fresh` unchanged: False means these faces are the
    PREVIOUS frame's and must age, never be counted as a new sighting.
    """

    fresh: bool
    camera: str
    age_s: float
    etag: str | None = None
    frame_wh: tuple[int, int] | None = None
    faces: list[Face] = field(default_factory=list)
    detect_ms: float = 0.0
    identify_ms: float = 0.0
    error: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "fresh": self.fresh, "camera": self.camera,
            "age_s": round(self.age_s, 3) if self.age_s != float("inf") else None,
            "etag": self.etag,
            "frame": ({"w": self.frame_wh[0], "h": self.frame_wh[1]}
                      if self.frame_wh else None),
            "faces": [f.as_dict() for f in self.faces],
            "detect_ms": round(self.detect_ms, 3),
            "identify_ms": round(self.identify_ms, 3),
            "error": self.error,
        }


class FaceStage:
    """Holds the models and the last result; exposes two `Stage` callables.

    One object owns both stages because they share the frame and the detection
    list; `detect_stage` and `identify_stage` are the two names the ring sees.
    """

    def __init__(self, *, detector: FaceDetector | None = None,
                 embedder: FaceEmbedder | None = None,
                 gallery: Gallery | None = None,
                 size: str = DEFAULT_SIZE,
                 embed: bool = True) -> None:
        self.detector = detector if detector is not None else FaceDetector(size=size)
        self.embedder = embedder
        if embedder is None and embed:
            self.embedder = FaceEmbedder()
        self.gallery = gallery if gallery is not None else load_gallery()
        self.last = FrameFaces(fresh=False, camera="ok", age_s=float("inf"))
        self.frames_detected = 0
        self.faces_seen = 0
        self.faces_embedded = 0
        self.stale_ticks = 0

    # ---- stage 1: detect ---------------------------------------------------

    def detect_stage(self, slot: FrameSlot) -> None:
        result = FrameFaces(fresh=slot.fresh, camera=slot.camera, age_s=slot.age_s,
                            etag=slot.frame.etag if slot.frame else None)
        if not slot.fresh or slot.frame is None:
            # Caveat 8: called, but nothing is re-asserted. The previous faces
            # stay on `self.last` only as history; this row's list is empty and
            # `fresh` is False, so the tracker ages instead of re-seeing them.
            self.stale_ticks += 1
            self.last = result
            return
        t0 = time.perf_counter()
        try:
            bgr = as_bgr(slot.frame.image)
            if bgr is None:
                result.error = "decoder produced no image"
            else:
                result.frame_wh = (int(bgr.shape[1]), int(bgr.shape[0]))
                self._frame = bgr
                result.faces = [Face(detection=d) for d in self.detector.detect(bgr)]
                self.frames_detected += 1
                self.faces_seen += len(result.faces)
        except Exception as exc:  # noqa: BLE001 -- a bad frame costs its own tick
            result.error = f"{type(exc).__name__}: {exc}"
            log.exception("perception.faces: detect failed")
        result.detect_ms = (time.perf_counter() - t0) * 1000.0
        self.last = result

    detect_stage.name = "detect"  # type: ignore[attr-defined]

    # ---- stage 2: identify -------------------------------------------------

    def identify_stage(self, slot: FrameSlot) -> None:
        result = self.last
        if not result.fresh or not result.faces or self.embedder is None:
            return
        t0 = time.perf_counter()
        frame = getattr(self, "_frame", None)
        for face in result.faces:
            # rules 4, "Detection gates": roll and yaw decide whether a face is
            # worth embedding, not whether it is a face. A profile keeps its
            # track and contributes no vote -- rules 2, "Inline embed failure":
            # "no None injection that could flip a known track to
            # unknown_stable".
            if not face.detection.identifiable or frame is None:
                continue
            t1 = time.perf_counter()
            try:
                face.embedding = self.embedder.embed_face(frame, face.detection.landmarks)
                face.match = self.gallery.match(face.embedding)
                self.faces_embedded += 1
            except Exception as exc:  # noqa: BLE001
                log.exception("perception.faces: embed failed")
                result.error = result.error or f"embed: {type(exc).__name__}: {exc}"
            face.embed_ms = (time.perf_counter() - t1) * 1000.0
        result.identify_ms = (time.perf_counter() - t0) * 1000.0

    identify_stage.name = "identify"  # type: ignore[attr-defined]

    # ---- what B.2 needs from the frame --------------------------------------

    @property
    def frame(self):
        """The host BGR frame this tick's detections came from, or None.

        Added by Part B.2 for one reason: `persons.prototype_bucket` buckets a
        prototype bank by (brightness, yaw, roll), and brightness is a property
        of the crop, not of the detection. `as_bgr` has already paid the
        device-to-host copy in `detect_stage`, so reading the mean luma of a
        bbox costs a slice and a mean. **None on a stale tick** -- there is no
        new crop to measure, and the tracker must not re-learn a prototype
        from a frame it already learned from (caveat 8).
        """
        return getattr(self, "_frame", None) if self.last.fresh else None

    # ---- what a run records ------------------------------------------------

    def stages(self) -> list[Any]:
        """The two callables, in order, for `PerceptionTick(stages=...)`."""
        return [self.detect_stage, self.identify_stage]

    def describe(self) -> dict[str, Any]:
        from .pixel_scale import derivation_record

        return {
            "detector": self.detector.describe(),
            "embedder": self.embedder.describe() if self.embedder else None,
            "gallery": self.gallery.describe(),
            "re_derived": derivation_record(),
        }

    def counters(self) -> dict[str, int]:
        return {
            "frames_detected": self.frames_detected,
            "faces_seen": self.faces_seen,
            "faces_embedded": self.faces_embedded,
            "stale_ticks": self.stale_ticks,
        }

    def close(self) -> None:
        self.detector.close()
        if self.embedder is not None:
            self.embedder.close()


__all__ = ["Face", "FaceStage", "FrameFaces", "as_bgr"]
