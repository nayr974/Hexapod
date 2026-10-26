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

from .align import align_tile
from .detect_faces import DEFAULT_SIZE, Detection, FaceDetector
from .embed_faces import FaceEmbedder
from .faces_instruments import N_ZERO_FACE_FRAMES, FacesInstruments, dominant_why
from .gallery import Gallery, Match, MatchOutcome, load_gallery
from .ingest_head import FrameSlot
from .row_keys import (
    FACES_DIV_WHY_EMBED_ERROR,
    FACES_DIV_WHY_NO_EMBEDDER,
    FACES_DIV_WHY_NO_FRAME,
    FACES_DIV_WHY_NOT_IDENTIFIABLE,
)

log = logging.getLogger(__name__)

#: The 4-neighbour Laplacian `cv2.Laplacian(..., ksize=1)` applies. Spelled out
#: so the numpy fallback below is the SAME operator and not a near relative.
_LAPLACIAN_K1 = ((0.0, 1.0, 0.0), (1.0, -4.0, 1.0), (0.0, 1.0, 0.0))

#: BGR -> grey, the ITU-R 601 weights `cv2.COLOR_BGR2GRAY` uses.
_GREY_BGR = (0.114, 0.587, 0.299)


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


def tile_sharpness(tile_bgr) -> float | None:
    """Laplacian variance of one aligned tile. Task 32 Part A.2's `quality`.

    THE MEASURE IS A PORT; THE FLOOR IS NOT. The old service gated an anonymous
    crop on `crop_sharpness(...) >= 40` -- "Laplacian variance on aligned tile"
    (`~/Repos/RRRobot/service/app/presence.py:866-868`, `442-447`,
    `2527-2531`), with 100 for a known person and the note that it "scales
    ~quadratically with linear resolution (30 x 1.8**2 ~ 100)". Hexapod had no
    sharpness measure at all, so the OPERATOR is carried here verbatim -- grey,
    4-neighbour Laplacian, variance -- and **neither floor is**: 40 and 100 were
    measured on that service's variable-size padded crop from a different
    camera, and a detection floor does not travel between boxes. Nothing in
    this slice compares `quality` to a number; it is written to
    `face_prototypes.quality` so the distribution on THIS box can be read off
    the rows before anyone picks a floor (migration 0011 put no CHECK on the
    column for the same reason).

    WHY THE ALIGNED TILE AND NOT THE CROP. The tile is always 112x112
    (`align.TILE_SIZE`), so the resolution term the old note had to correct for
    is gone: one number, comparable across frames, distances and input sizes.
    The units are squared 8-bit grey levels and the scale is open-ended --
    single digits for a badly blurred face, hundreds for a sharp one.

    cv2 when it is here, numpy when it is not, exactly as `_rgb_to_bgr` does:
    this module must stay importable in the brain's venv, which has no cv2.
    None when the tile is missing or malformed -- `quality` is a record, never
    a gate, so it has no fallback value to guess.
    """
    import numpy as np

    if tile_bgr is None:
        return None
    try:
        arr = np.asarray(tile_bgr)
        if arr.ndim != 3 or arr.shape[2] != 3 or arr.shape[0] < 3 or arr.shape[1] < 3:
            return None
        try:
            import cv2
        except ModuleNotFoundError:
            grey = (arr[:, :, 0] * _GREY_BGR[0] + arr[:, :, 1] * _GREY_BGR[1]
                    + arr[:, :, 2] * _GREY_BGR[2])
            grey = np.rint(grey).astype(np.float64)
            k = np.asarray(_LAPLACIAN_K1, dtype=np.float64)
            # `cv2.Laplacian` replicates the border; the interior is the whole
            # of the variance for a 112x112 tile either way, so the fallback
            # convolves the interior and leaves the one-pixel frame out rather
            # than inventing a different border rule.
            out = sum(k[i, j] * grey[i:grey.shape[0] - 2 + i, j:grey.shape[1] - 2 + j]
                      for i in range(3) for j in range(3))
            return float(np.var(out))
        grey = cv2.cvtColor(np.ascontiguousarray(arr), cv2.COLOR_BGR2GRAY)
        return float(cv2.Laplacian(grey, cv2.CV_64F).var())
    except Exception:  # noqa: BLE001 -- a record, never a gate
        return None


@dataclass
class Face:
    """One detected face and, when it was worth embedding, its identity."""

    detection: Detection
    embedding: Any = None
    match: Match | None = None
    #: TASK 237: THE REFUSAL'S OWN NUMBER, for a frame where `match` is None.
    #: `best_below` is the best top-K mean that did not clear
    #: `gallery.MATCH_THRESHOLD` and `below_gap` is its distance to the next
    #: LABEL, both straight off the one `MatchOutcome` the gallery returned --
    #: never re-derived here, because a second derivation of a number whose
    #: whole purpose is to be compared against 0.4 is two answers to one
    #: question. Both None on a winning frame and both None when the gallery
    #: had nothing to score (see `MatchOutcome`). No label and no key: brief
    #: 237's privacy requirement, and the reason this is two floats and not
    #: the losing `Match`.
    best_below: float | None = None
    below_gap: float | None = None
    embed_ms: float = 0.0
    #: `tile_sharpness` of the aligned tile this embedding came from, or None.
    #: Carried to `persons.Prototype.quality` and on to the store row.
    quality: float | None = None

    def as_dict(self) -> dict[str, Any]:
        row = self.detection.as_dict()
        row["embedded"] = self.embedding is not None
        row["identity"] = self.match.as_dict() if self.match else None
        row["quality"] = (None if self.quality is None else round(self.quality, 2))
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
                 query: Any = None,
                 size: str = DEFAULT_SIZE,
                 embed: bool = True,
                 store: Any = None,
                 clock: Any = None,
                 zero_face_n: int = N_ZERO_FACE_FRAMES) -> None:
        self.detector = detector if detector is not None else FaceDetector(size=size)
        self.embedder = embedder
        if embedder is None and embed:
            self.embedder = FaceEmbedder()
        # `query` IS THE WHOLE OF WHY THE GALLERY WAS EMPTY. Until task 32 Part
        # A.2 this line read `load_gallery()` with no argument, so
        # `gallery.py`'s "if query is None" branch returned an empty gallery
        # with `provenance["queried"] = False` on EVERY run -- the store was
        # never asked. `tick.build_stages` passes the store socket's `query`
        # here; a sink that cannot read (the log fallback) passes None and the
        # reason lands on the provenance, as it always did.
        self._query = query if callable(query) else None
        self._gallery_fixed = gallery is not None
        self.gallery = gallery if gallery is not None else load_gallery(self._query)
        self.gallery_reloads = 0
        self.last = FrameFaces(fresh=False, camera="ok", age_s=float("inf"))
        self.frames_detected = 0
        self.faces_seen = 0
        # Task 35: a detector that threw on every frame left NO mark -- the
        # per-tick swallow below is deliberate, but `counters()` reported only
        # successes, so a 100 %-failed run and a run that saw an empty room
        # were the same five numbers. Count the failures and keep the last
        # one's words.
        self.detect_errors = 0
        self.last_error: str | None = None
        self.faces_embedded = 0
        self.stale_ticks = 0
        self._tile_warned = False
        # TASK 241 STEP 3. `store` is the ledger sink, threaded in by
        # `tick.build_stages`; **None means no row is appended and every other
        # line here behaves identically**, which is what keeps the four bench
        # scripts and the eight test call sites that construct a bare
        # `FaceStage` unchanged. `clock` is the tick's own monotonic clock so a
        # replay's episode durations come off the recorded receive times, as
        # the tracker's and the room model's already do.
        self.instruments = FacesInstruments(
            store=store,
            clock=clock if callable(clock) else time.monotonic,
            n=zero_face_n,
        )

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
            # TASK 241: counted inside an open episode and never an advance of
            # it. A tick with no new frame is not an observation of zero faces
            # on a live frame, and if it advanced the counter a dead feed would
            # read as this fault -- which the 739 samples below 4.0 Hz, all
            # `frames_in 0`, say would be a real reading and the wrong one.
            self.instruments.zero_face.observe_stale()
            return
        t0 = time.perf_counter()
        # TASK 241: did the detector RUN and return a list on this frame? A
        # detect that threw and a decoder that produced no image both leave
        # `result.faces` empty while having observed nothing, so neither may
        # advance the zero-face counter nor reset it.
        ran = False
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
                ran = True
        except Exception as exc:  # noqa: BLE001 -- a bad frame costs its own tick
            result.error = f"{type(exc).__name__}: {exc}"
            log.exception("perception.faces: detect failed")
            self.detect_errors += 1
            self.last_error = result.error
        result.detect_ms = (time.perf_counter() - t0) * 1000.0
        self.last = result
        # TASK 241 STEP 3, THE FIRST INSTRUMENT, and it is deliberately the
        # LAST statement of the stage: everything above runs exactly as it did
        # before this landed, whatever the latch does or fails to do.
        if ran:
            self.instruments.zero_face.observe_fresh(
                faces=len(result.faces), slot=slot)
        else:
            self.instruments.zero_face.observe_error()

    detect_stage.name = "detect"  # type: ignore[attr-defined]

    # ---- stage 2: identify -------------------------------------------------

    def identify_stage(self, slot: FrameSlot) -> None:
        result = self.last
        if not result.fresh or not result.faces:
            return
        if self.embedder is None:
            # TASK 241: THE SAME EARLY RETURN, SPLIT OUT AND COUNTED. The
            # condition was `not fresh or not faces or embedder is None` in one
            # `or`; the control flow is unchanged and the third arm now says so
            # on a row, because a build that CANNOT embed must not read like a
            # run that merely saw no embeddable face.
            self.instruments.divergence.observe(
                seen=len(result.faces), embedded=0,
                why=FACES_DIV_WHY_NO_EMBEDDER,
                seen_total=self.faces_seen,
                embedded_total=self.faces_embedded, slot=slot)
            return
        t0 = time.perf_counter()
        frame = getattr(self, "_frame", None)
        # TASK 241 STEP 3, THE SECOND INSTRUMENT'S INPUT: this tick's
        # embeddings, and which way each unembedded detection failed. Counted
        # here because this is the only place that knows; `track.py:1715`'s
        # `else` for a detection with no embedding is a COMMENT with no
        # statement under it, so downstream of here the fact is gone.
        embedded_here = 0
        why_counts: dict[str, int] = {}
        for face in result.faces:
            # rules 4, "Detection gates": roll and yaw decide whether a face is
            # worth embedding, not whether it is a face. A profile keeps its
            # track and contributes no vote -- rules 2, "Inline embed failure":
            # "no None injection that could flip a known track to
            # unknown_stable".
            if not face.detection.identifiable or frame is None:
                why = (FACES_DIV_WHY_NO_FRAME if frame is None
                       else FACES_DIV_WHY_NOT_IDENTIFIABLE)
                why_counts[why] = why_counts.get(why, 0) + 1
                continue
            t1 = time.perf_counter()
            try:
                # ONE alignment, two consumers. The tile is what the embedder
                # takes and what `quality` is measured on, so building it here
                # costs the warp once instead of twice; `embed_face` is kept as
                # the path for an embedder with no `embed_tile` (the stubs) and
                # for a venv with no cv2, where `align_tile` cannot run at all.
                tile = self._tile(frame, face.detection.landmarks)
                if tile is not None and hasattr(self.embedder, "embed_tile"):
                    face.embedding = self.embedder.embed_tile(tile)
                else:
                    face.embedding = self.embedder.embed_face(frame, face.detection.landmarks)
                face.quality = tile_sharpness(tile)
                #: TASK 237: `match_detail` and not `match`, so a vote that
                #: LOSES leaves its number on the face instead of nowhere.
                #: One call, one scoring loop; `Gallery.match` is the thin
                #: projection of this answer and is what every other caller
                #: still reads.
                outcome: MatchOutcome = self.gallery.match_detail(face.embedding)
                face.match = outcome.match
                face.best_below = outcome.best_below
                face.below_gap = outcome.below_gap
                self.faces_embedded += 1
                embedded_here += 1
            except Exception as exc:  # noqa: BLE001
                log.exception("perception.faces: embed failed")
                result.error = result.error or f"embed: {type(exc).__name__}: {exc}"
                why_counts[FACES_DIV_WHY_EMBED_ERROR] = (
                    why_counts.get(FACES_DIV_WHY_EMBED_ERROR, 0) + 1)
            face.embed_ms = (time.perf_counter() - t1) * 1000.0
        result.identify_ms = (time.perf_counter() - t0) * 1000.0
        # The last statement of the stage, for the reason `detect_stage`'s is:
        # the identify work above is finished and timed before an instrument
        # can touch anything.
        self.instruments.divergence.observe(
            seen=len(result.faces), embedded=embedded_here,
            why=dominant_why(why_counts),
            seen_total=self.faces_seen,
            embedded_total=self.faces_embedded, slot=slot)

    identify_stage.name = "identify"  # type: ignore[attr-defined]

    def _tile(self, frame, landmarks):
        """The aligned 112x112 tile, or None if this venv cannot warp one."""
        try:
            return align_tile(frame, landmarks)
        except Exception:  # noqa: BLE001 -- no cv2, or landmarks that will not warp
            if not self._tile_warned:
                self._tile_warned = True
                log.warning("perception.faces: cannot align a tile here; the embedder's "
                            "own path is used and quality is not measured", exc_info=True)
            return None

    # ---- the gallery, re-read while the process runs ------------------------

    def reload_gallery(self) -> bool:
        """Re-read the named gallery from the store. Task 32 Part B.

        WITHOUT THIS THE ENROLMENT TOOL IS A NO-OP UNTIL THE NEXT RESTART.
        `load_gallery` was called once, in `__init__`, and never again, so a
        name written into `entities` mid-session -- which is exactly what
        `enrol_face` does -- could not reach `Gallery.match` and no track could
        ever become `known` on it. The robot would have agreed to learn a name
        and then gone on not knowing the face for the rest of the day.

        WHY IT HANGS OFF THE 60 s CONSOLIDATE PASS AND NOT THE TICK. Two store
        queries (`entities`, then `face_prototypes`) cost up to ~25 ms each over
        the socket (task 31 B.3), which is a fifth of the 125 ms tick and is not
        a thing to spend eight times a second on a row that changes when a human
        says their name. `tick.build_stages` chains this to
        `AnonLedger.on_consolidate`, **after** the ledger's own save, so the pass
        that writes a newly banked person's vectors is the pass that reads them
        back: a person enrolled in their first minute is named and banked in the
        same 60 s, not in two.

        Fail-soft like everything else this file does: an unreadable store keeps
        the gallery it has (`load_gallery` returns an EMPTY gallery on a query
        failure, which would silently un-know everyone, so the swap happens only
        when the new gallery has entries or the old one had none).
        """
        if self._query is None or self._gallery_fixed:
            return False
        try:
            fresh = load_gallery(self._query)
        except Exception:  # noqa: BLE001 -- a reload must never cost a tick
            log.warning("perception.faces: gallery reload failed", exc_info=True)
            return False
        if fresh.is_empty and not self.gallery.is_empty:
            log.warning("perception.faces: gallery reload came back empty; keeping "
                        "the %d entries already loaded (%s)",
                        len(self.gallery), fresh.describe().get("reason"))
            return False
        self.gallery = fresh
        self.gallery_reloads += 1
        return True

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
            # TASK 241 STEP 3, AND IT IS ONE KEY FOR SIX NUMBERS THAT HAD
            # NEVER REACHED A ROW. `tick.stage_counters()` collects, by its own
            # documented contract, "every dict named `counters`" found by
            # walking each stage owner's `describe()`: "The one thing a stage
            # must do to be visible here is put its counters in a dict called
            # `counters`. That is the whole contract." This method returned
            # four keys and none of them was that dict, so `frames_detected`,
            # `detect_errors`, `faces_seen`, `faces_embedded`, `stale_ticks`
            # and `gallery_reloads` were computed on every tick since task 35
            # and read **0 of 857,606** perception rows all-time (results 241
            # section 4.1, each zero against a 49,453-row positive control of
            # the same query shape). The faces stage is the FOURTH stage to
            # pay this exact cost, after task 35 Part G's
            # `wakes_withheld_labelled`, `absorbs` and `bank_withheld`.
            #
            # `FaceStage.counters()` was NOT an instrument about the live robot
            # before this line: its one consumer in the tree is
            # `perception/src/perception/tick.py`'s `_replay` detector
            # guard that refuses a replay whose
            # detector never ran.
            #
            # NO DOT IN THE PATH. `_stage_path` turns `FaceStage` into `faces`,
            # so these land at `$.stage_counters.faces.<name>` and are
            # reachable by `json_extract`; a sub-dict here would be keyed
            # `faces.<something>` and unreachable that way for ever, which is
            # the trap `persons.tracker` already pays.
            "counters": self.counters(),
        }

    def counters(self) -> dict[str, int]:
        """The six, unchanged, plus task 241's seven. All on `tick_summary`.

        THE SIX ARE NOT RENAMED AND NOT RE-SCOPED. Every one is the same
        quantity, cumulative for the life of the process, that it was before
        the `counters` key above existed -- including `stale_ticks`, which is
        the faces stage's own and is NOT `gaze.ticks_stale` (results 241
        section 2.4 corrects four names the brief attributed to this stage).
        The seven new ones are the instruments' own, and `instrument_rows_lost`
        is there so that `instrument_rows` has a state beside it that would
        change if the sink were refusing every append.
        """
        return {
            "frames_detected": self.frames_detected,
            "detect_errors": self.detect_errors,
            "faces_seen": self.faces_seen,
            "faces_embedded": self.faces_embedded,
            "stale_ticks": self.stale_ticks,
            "gallery_reloads": self.gallery_reloads,
            **self.instruments.as_dict(),
        }

    def close(self) -> None:
        self.detector.close()
        if self.embedder is not None:
            self.embedder.close()


__all__ = ["Face", "FaceStage", "FrameFaces", "as_bgr", "tile_sharpness"]
