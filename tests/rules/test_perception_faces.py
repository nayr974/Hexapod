"""Task 31 Part B.1: the face detector, the identity embedder, and the two
constants that had to be re-derived rather than ported.

`docs/tasks/31-head-perception-slice-1.md` Part B.1, against
`docs/rules/perception.md` sections 2, 3, 4 and 11.

EVERYTHING HERE IS OFFLINE AND MODEL-FREE. No ONNX file is opened, no GPU is
touched, and neither TensorRT nor `onnxruntime-gpu` is importable in the
workspace venv by design (`perception/pyproject.toml`: the workspace `.venv` is
the LIVE brain's, and `onnxruntime-gpu` would install over the CPU
`onnxruntime` the brain's VAD runs on). The detector is driven through a stub
runner that returns tensors of exactly the shapes the real graph emits, which is
what lets the anchor decode be tested at all without a 17 MB model in `bench/`.
The measured, on-GPU numbers live in `bench/31/gx10-1/faces-bench.json` and the
results file; these tests pin the *rules*.

The six things these tests exist to pin:

  1. **The re-derivation is a resolution ratio, and it is not 140.** 140 px was
     measured at 2304x1296 and this box decodes 1920x1080; porting the number
     would raise the floor 20 %.
  2. **The floor is applied in decoded-frame pixels**, so the 1080p path and
     the 960x540 path admit exactly the same faces. A gate evaluated in network
     space would silently halve on the smaller input.
  3. The carries are the carried values: score 0.5, NMS 0.4, strides 8/16/32,
     2 anchors, roll 45 deg, yaw 0.7, cosine 0.4, top-3.
  4. The two angular gates decide `identifiable`, NOT whether a face is a face
     -- rules 4's own reason column separates them.
  5. **The gallery is empty and says why.** No enrolment path is invented.
  6. **Caveat 8 again, at the stage seam.** A stale slot reaches both stages and
     produces no detections and no embeddings, so the tracker ages instead of
     re-seeing the same faces forever.
"""

from __future__ import annotations

import math

import numpy as np
import pytest
from perception.align import (
    ARCFACE_112_TEMPLATE,
    MAX_EYE_ROLL_DEG,
    MAX_YAW_RATIO,
    head_pose,
    similarity_transform,
)
from perception.detect_faces import (
    INPUT_SIZES,
    NMS_IOU,
    NUM_ANCHORS,
    SCORE_THRESHOLD,
    STRIDES,
    Detection,
    FaceDetector,
    decode,
    nms,
)
from perception.embed_faces import EMBEDDING_DIM, TTA_BATCH, l2_normalise
from perception.gallery import MATCH_THRESHOLD, NO_ENROLMENT, SCORE_TOPK, Gallery, load_gallery
from perception.ingest_head import Frame, FrameSlot
from perception.pixel_scale import (
    DECODED_W,
    MIN_BBOX_MOTION_PX,
    MIN_BBOX_MOTION_PX_AT_2304,
    MIN_FACE_PIXELS,
    MIN_FACE_PIXELS_AT_2304,
    SOURCE_W,
    derivation_record,
    distance_for_face_px,
    rescale_px,
)

# ------------------------------------------------------------ the re-derive


def test_the_bbox_floor_is_re_derived_for_1920x1080_and_is_not_140():
    """rules 4, "Detection gates", port note: "re-derive the pixel floor per
    input resolution"; caveat 3: "A 140 px floor means a different physical face
    size on each path"."""
    assert MIN_FACE_PIXELS_AT_2304 == 140.0, "the number we derived FROM"
    assert MIN_FACE_PIXELS != MIN_FACE_PIXELS_AT_2304, (
        "porting 140 to a 1920-wide frame is the error the re-derive mark exists "
        "to prevent: it raises the floor by 20 %"
    )
    assert MIN_FACE_PIXELS == pytest.approx(140.0 * 1920 / 2304)
    assert MIN_FACE_PIXELS == pytest.approx(116.6667, abs=1e-3)


def test_the_motion_bar_is_re_derived_by_the_same_ratio():
    """rules 2, "`MIN_BBOX_MOTION_PX`", port note: "re-derive: pixel value is
    tied to the 2304-wide frame"."""
    assert MIN_BBOX_MOTION_PX_AT_2304 == 5.0
    assert MIN_BBOX_MOTION_PX == pytest.approx(5.0 * 1920 / 2304)
    assert MIN_BBOX_MOTION_PX == pytest.approx(4.1667, abs=1e-3)


def test_both_re_derivations_use_one_ratio_and_it_is_the_width_ratio():
    """The conversion is exact and carries no assumption about faces: both
    paths are 16:9 views of the same 98-degree field, so it is a scale."""
    ratio = DECODED_W / SOURCE_W
    assert rescale_px(1.0) == pytest.approx(ratio)
    assert MIN_FACE_PIXELS / MIN_FACE_PIXELS_AT_2304 == pytest.approx(ratio)
    assert MIN_BBOX_MOTION_PX / MIN_BBOX_MOTION_PX_AT_2304 == pytest.approx(ratio)


def test_the_floor_means_the_same_physical_face_on_both_paths():
    """The point of the derivation: the same person at the same distance is
    admitted or refused identically, whichever frame size the Pi serves."""
    at_2304 = distance_for_face_px(MIN_FACE_PIXELS_AT_2304, width_px=SOURCE_W)
    at_1920 = distance_for_face_px(MIN_FACE_PIXELS, width_px=DECODED_W)
    assert at_2304 == pytest.approx(at_1920, rel=1e-6)
    assert 1.0 < at_1920 < 1.3, "about 1.14 m for a 0.16 m face; see pixel_scale"


def test_the_derivation_record_carries_the_three_things_the_brief_asks_for():
    """"record *the number it was derived from*, *the new number*, and *why the
    original does not hold here*"."""
    record = derivation_record()
    names = {c["name"] for c in record["constants"]}
    assert names == {"MIN_FACE_PIXELS", "MIN_BBOX_MOTION_PX"}
    for c in record["constants"]:
        assert c["was"] and c["now"] and c["why"]
        assert c["was_at"] == "2304x1296"
        assert "1920x1080" in c["now_at"]
        assert c["rules_row"].startswith("section ")


# ------------------------------------------------------------- the carries


def test_the_detector_thresholds_are_the_rules_file_values():
    """rules 11, "Face detector (recommended)": score `0.5`, NMS `0.4`,
    strides 8/16/32, 2 anchors."""
    assert SCORE_THRESHOLD == 0.5
    assert NMS_IOU == 0.4
    assert STRIDES == (8, 16, 32)
    assert NUM_ANCHORS == 2


def test_the_angular_gates_are_the_rules_file_values():
    """rules 4, "Detection gates": eye-line roll `<= 45 deg`, yaw ratio
    `<= 0.7`. Carried, because a ratio of landmark distances does not change
    with frame resolution -- which is why only the pixel floor is marked."""
    assert MAX_EYE_ROLL_DEG == 45.0
    assert MAX_YAW_RATIO == 0.7


def test_the_gallery_match_rule_is_the_rules_file_value():
    """rules 2, "Gallery match": cosine `>= 0.4`, score = mean of top-3."""
    assert MATCH_THRESHOLD == 0.4
    assert SCORE_TOPK == 3


def test_the_embedder_shape_is_the_rules_file_value():
    """rules 11, "Face embedder": 512-d, hflip TTA on, fixed batch of 2."""
    assert EMBEDDING_DIM == 512
    assert TTA_BATCH == 2


def test_both_input_sizes_are_multiples_of_the_largest_stride():
    """SCRFD's heads are strides 8/16/32, so the letterbox must land on 32 or
    the anchor grid does not tile the input."""
    for label, (h, w) in INPUT_SIZES.items():
        assert h % max(STRIDES) == 0, label
        assert w % max(STRIDES) == 0, label
    assert INPUT_SIZES["1080p"] == (1088, 1920)
    assert INPUT_SIZES["540p"] == (544, 960)


def test_the_two_sizes_keep_the_frames_aspect_exactly():
    """1920x1080 -> 1920x1088 is pad, not stretch; the same at half scale. If
    either stretched, the yaw ratio (a y-over-x ratio) would be wrong."""
    for h, w in INPUT_SIZES.values():
        scale = min(w / 1920, h / 1080)
        assert scale in (1.0, 0.5)
        assert w == pytest.approx(1920 * scale)
        assert h >= 1080 * scale


# ------------------------------------------------------------- the geometry


def test_the_yaw_ratio_is_the_rules_file_formula():
    """rules 3, "Yaw ratio": `abs(nose_x - eye_centre_x) / (mouth_y - eye_y)`,
    "~0.3 at 30 deg, ~0.5 at 45 deg, ~0.8 at 60 deg"."""
    # A dead-centre nose on a 40 px eye-to-mouth span: ratio 0.
    frontal = [(40, 50), (80, 50), (60, 70), (45, 90), (75, 90)]
    assert head_pose(frontal).yaw_ratio == pytest.approx(0.0)
    assert head_pose(frontal).eye_roll_deg == pytest.approx(0.0)
    # Nose pushed 16 px off centre over a 40 px span: 0.4.
    turned = [(40, 50), (80, 50), (76, 70), (45, 90), (75, 90)]
    assert head_pose(turned).yaw_ratio == pytest.approx(0.4)
    assert head_pose(turned).passes_gates


def test_a_degenerate_face_fails_the_gate_instead_of_dividing_by_zero():
    flat = [(40, 50), (80, 50), (60, 50), (45, 50), (75, 50)]
    pose = head_pose(flat)
    assert pose.yaw_ratio == math.inf
    assert not pose.passes_gates


def test_the_eye_roll_is_signed_degrees_and_the_gate_is_on_its_magnitude():
    tilted = [(40, 40), (80, 80), (60, 80), (45, 100), (75, 100)]
    pose = head_pose(tilted)
    assert pose.eye_roll_deg == pytest.approx(45.0)
    assert pose.passes_gates          # exactly at the bar
    steeper = [(40, 40), (80, 90), (60, 80), (45, 110), (75, 110)]
    assert not head_pose(steeper).passes_gates


def test_the_alignment_is_a_similarity_and_recovers_one_exactly():
    """Rotate, scale and translate the template, and the fit must invert it --
    no shear, no per-axis scale, or the tile stops being what AdaFace was
    trained on."""
    template = np.asarray(ARCFACE_112_TEMPLATE)
    angle, scale, shift = math.radians(17.0), 2.3, np.array([61.0, -12.0])
    rot = np.array([[math.cos(angle), -math.sin(angle)],
                    [math.sin(angle), math.cos(angle)]])
    observed = (scale * template @ rot.T) + shift
    matrix = similarity_transform(observed, template)
    back = observed @ matrix[:, :2].T + matrix[:, 2]
    assert np.allclose(back, template, atol=1e-6)
    recovered = math.sqrt(abs(np.linalg.det(matrix[:, :2])))
    assert recovered == pytest.approx(1.0 / scale, rel=1e-6)


# --------------------------------------------------------------- the decode


class _StubRunner:
    """Returns tensors of exactly the shapes the exported graph emits.

    Nine outputs: scores, then bbox distances, then keypoints, one per stride.
    Everything zero except the rows the test plants, so the decode's anchor
    arithmetic is what is under test and nothing else is.
    """

    info = type("I", (), {"as_dict": staticmethod(lambda: {"name": "stub"})})()
    input_names = ["input.1"]

    def __init__(self, size: str, plants=()):
        self.size, self.plants, self.calls = size, list(plants), 0
        h, w = INPUT_SIZES[size]
        self.rows = [(h // s) * (w // s) * NUM_ANCHORS for s in STRIDES]
        self.output_names = [f"o{i}" for i in range(9)]

    def run(self, feed):
        self.calls += 1
        n = len(STRIDES)
        out = ([np.zeros((r, 1), np.float32) for r in self.rows]
               + [np.zeros((r, 4), np.float32) for r in self.rows]
               + [np.zeros((r, 10), np.float32) for r in self.rows])
        for stride_index, row, score, dist, kps in self.plants:
            out[stride_index][row, 0] = score
            out[n + stride_index][row] = dist
            out[2 * n + stride_index][row] = kps
        return out

    def close(self):
        pass


def _plant_square(size: str, stride_index: int, cell: int, half_px: float, score: float):
    """One detection, `2*half_px` on a side, centred on a grid cell."""
    stride = STRIDES[stride_index]
    d = half_px / stride
    # eyes, nose, mouth, in stride units around the same centre
    kps = np.array([-d / 3, -d / 3, d / 3, -d / 3, 0.0, 0.0,
                    -d / 4, d / 2, d / 4, d / 2], np.float32)
    return (stride_index, cell * NUM_ANCHORS, score, np.array([d, d, d, d], np.float32), kps)


def test_the_anchor_decode_lands_where_the_anchor_is():
    """Every value SCRFD emits is in stride units from its anchor centre, and
    the two anchors of a cell are adjacent rows. Get either wrong and boxes
    land plausibly but in the wrong place."""
    size = "1080p"
    h, w = INPUT_SIZES[size]
    stride_index, cell = 1, 500          # stride 16
    stride = STRIDES[stride_index]
    cols = w // stride
    cx, cy = (cell % cols) * stride, (cell // cols) * stride
    boxes, scores, kps = decode(
        _StubRunner(size, [_plant_square(size, stride_index, cell, 64.0, 0.9)]).run({}),
        size, scale=1.0)
    assert len(boxes) == 1
    assert scores[0] == pytest.approx(0.9)
    assert boxes[0] == pytest.approx([cx - 64, cy - 64, cx + 64, cy + 64])
    assert kps[0][1] == pytest.approx([cx + 64 / 3, cy - 64 / 3])   # right eye
    assert kps[0][2] == pytest.approx([cx, cy])                     # nose, dead centre


def test_the_letterbox_scale_is_undone_so_both_sizes_give_frame_pixels():
    """The 540p path runs at scale 0.5, so a box the network sees at 64 px is
    128 px in the frame. If this divide were missing, the pixel floor would mean
    two different things on the two paths -- which is exactly caveat 3's fault
    one level down."""
    boxes_full, _, _ = decode(
        _StubRunner("1080p", [_plant_square("1080p", 1, 500, 64.0, 0.9)]).run({}),
        "1080p", scale=1.0)
    boxes_half, _, _ = decode(
        _StubRunner("540p", [_plant_square("540p", 1, 500, 64.0, 0.9)]).run({}),
        "540p", scale=0.5)
    assert (boxes_half[0][2] - boxes_half[0][0]) == pytest.approx(
        2 * (boxes_full[0][2] - boxes_full[0][0]))


def test_scores_below_the_threshold_never_reach_the_decode():
    size = "540p"
    out = _StubRunner(size, [_plant_square(size, 0, 30, 40.0, SCORE_THRESHOLD - 0.01)]).run({})
    boxes, _, _ = decode(out, size, scale=1.0)
    assert len(boxes) == 0


def test_nms_keeps_the_higher_score_and_drops_the_overlap():
    boxes = np.array([[0, 0, 100, 100], [10, 10, 110, 110], [500, 500, 600, 600]],
                     dtype=np.float32)
    scores = np.array([0.7, 0.9, 0.6], dtype=np.float32)
    keep = nms(boxes, scores, NMS_IOU)
    assert keep[0] == 1                       # highest first
    assert 0 not in keep                      # IoU 0.68 > 0.4
    assert 2 in keep


# ---------------------------------------------------------------- the gates


def _detector_with(stub) -> FaceDetector:
    return FaceDetector(size=stub.size, runner=stub)


def _detect_offline(det: FaceDetector, scale: float = 1.0, *, keep_rejected=True):
    """`FaceDetector.detect` without its first line.

    `detect` calls `preprocess`, which is `cv2.resize` + `cv2.dnn.blobFromImage`,
    and **cv2 is deliberately not in the workspace venv** -- `perception`
    declares no runtime dependencies because that venv is the live brain's
    (`perception/pyproject.toml`). So the rules tests drive `infer -> decode ->
    gate` directly with a planted tensor, which is the part that carries the
    rules anyway; the one end-to-end test below skips when cv2 is absent.
    """
    boxes, scores, kps = decode(det.infer(None), det.size, scale)
    found = det.gate(boxes, scores, kps)
    return found if keep_rejected else [d for d in found if d.admitted]


def test_the_pixel_floor_drops_the_detection_and_the_angles_do_not():
    """rules 4's reason column gives the two gates different jobs: the floor is
    "so two people ... don't flicker in/out" (seen at all), roll and yaw are
    "purely to keep tracks ALIVE through head turns" (still a face, just not a
    vote)."""
    size = "1080p"
    small = _plant_square(size, 1, 500, MIN_FACE_PIXELS / 2 - 1, 0.9)
    big = _plant_square(size, 1, 2000, MIN_FACE_PIXELS / 2 + 20, 0.9)
    det = _detector_with(_StubRunner(size, [small, big]))
    every = _detect_offline(det)
    assert len(every) == 2
    assert sorted(d.admitted for d in every) == [False, True]
    kept = _detect_offline(det, keep_rejected=False)
    assert len(kept) == 1 and kept[0].admitted


def test_the_bbox_floor_is_the_same_at_both_input_sizes():
    """The floor is in decoded-frame pixels, so a face at the bar is admitted
    (or refused) identically whichever resolution the detector ran at."""
    on_the_bar = MIN_FACE_PIXELS / 2 + 4      # half-side, comfortably over
    just_under = MIN_FACE_PIXELS / 2 - 4
    for label, scale in (("1080p", 1.0), ("540p", 0.5)):
        # the plant is in NETWORK pixels, so scale it the way the frame was
        over = _plant_square(label, 1, 500, on_the_bar * scale, 0.9)
        under = _plant_square(label, 1, 2000, just_under * scale, 0.9)
        det = FaceDetector(size=label, runner=_StubRunner(label, [over, under]))
        gated = _detect_offline(det, scale)
        assert sorted(g.admitted for g in gated) == [False, True], label


def test_a_profile_is_still_a_face_but_is_not_identifiable():
    size = "1080p"
    stride_index, cell, half = 1, 500, 90.0
    stride = STRIDES[stride_index]
    d = half / stride
    # nose dragged far off centre: yaw ratio well past 0.7
    kps = np.array([-d / 3, -d / 3, d / 3, -d / 3, d * 0.9, 0.0,
                    -d / 4, d / 2, d / 4, d / 2], np.float32)
    plant = (stride_index, cell * NUM_ANCHORS, 0.9,
             np.array([d, d, d, d], np.float32), kps)
    det = FaceDetector(size=size, runner=_StubRunner(size, [plant]))
    found = _detect_offline(det, keep_rejected=False)
    assert len(found) == 1
    assert found[0].admitted, "a turned head is still a detection"
    assert not found[0].identifiable, "but it must not contribute an embedding"
    assert any("yaw ratio" in r for r in found[0].reasons)


# -------------------------------------------------------------- the gallery


def test_the_store_holds_no_enrolled_faces_and_the_gallery_says_why():
    """The brief: the enrolment set is whatever the store already holds;
    otherwise identity is anonymous for this slice, and no enrolment path is
    invented."""
    gallery = load_gallery(lambda *a, **k: [
        {"id": 1, "key": "person:ryan", "label": "Ryan", "kind": "person",
         "writer": "bench.11.partD.fixture"},
        {"id": 2, "key": "person:unknown-2", "label": "someone", "kind": "person",
         "writer": "bench.11.partD.fixture"},
    ])
    assert gallery.is_empty
    assert gallery.match(np.ones(EMBEDDING_DIM, np.float32)) is None
    described = gallery.describe()
    assert described["people"] == 0
    assert described["person_rows"] == 2
    assert described["reason"] == NO_ENROLMENT
    assert described["match_threshold"] == MATCH_THRESHOLD


def test_an_unreachable_store_is_not_reported_as_an_empty_one():
    def boom(*a, **k):
        raise OSError("no store socket")

    gallery = load_gallery(boom)
    assert gallery.is_empty
    assert gallery.describe()["queried"] is False
    assert "OSError" in gallery.describe()["error"]


def test_the_score_is_the_mean_of_the_top_three_not_the_best_one():
    """rules 2: "Top-K mean is more robust than max against a single outlier
    embedding in the gallery"."""
    query = l2_normalise(np.concatenate([[1.0], np.zeros(EMBEDDING_DIM - 1)]))
    near = l2_normalise(np.concatenate([[1.0], np.full(EMBEDDING_DIM - 1, 0.02)]))
    far = l2_normalise(np.concatenate([[0.05], np.full(EMBEDDING_DIM - 1, 0.2)]))
    # one excellent vector and four poor ones: max would name them, top-3 does not
    gallery = Gallery({"person:x": np.stack([near] + [far] * 4)}, {"person:x": "X"})
    match = gallery.match(query)
    assert match is None, "a single good vector must not carry four bad ones"
    # three good ones do
    good = Gallery({"person:x": np.stack([near] * 3 + [far] * 2)}, {"person:x": "X"})
    named = good.match(query)
    assert named is not None
    assert named.label == "X"
    assert named.score >= MATCH_THRESHOLD
    assert named.best >= named.score


def test_l2_normalise_makes_unit_vectors_and_survives_a_zero():
    vec = l2_normalise(np.arange(EMBEDDING_DIM, dtype=np.float32))
    assert float(np.linalg.norm(vec)) == pytest.approx(1.0, abs=1e-6)
    assert np.isfinite(l2_normalise(np.zeros(EMBEDDING_DIM, np.float32))).all()


# ------------------------------------------------------- the stage seam


class _StubDetector:
    """A detector with no model behind it, for the stage's own rules.

    `FaceDetector.detect` goes through `cv2`, which the workspace venv does not
    have (see `_detect_offline`); what these tests are about is the seam
    `tick.py` calls, not SCRFD, so the detector is stubbed and the call is
    counted -- because "was it called again on a frozen frame" IS the assertion.
    """

    size = "1080p"

    def __init__(self, detections=()):
        self.detections = list(detections)
        self.calls = 0

    def detect(self, bgr, *, keep_rejected: bool = False):
        self.calls += 1
        return [d for d in self.detections if keep_rejected or d.admitted]

    def describe(self):
        return {"model": "stub"}

    def close(self):
        pass


def _detection(*, identifiable: bool = True, admitted: bool = True) -> Detection:
    return Detection(
        bbox=(400.0, 300.0, 560.0, 480.0), score=0.9,
        landmarks=np.array([[440.0, 350.0], [520.0, 350.0], [480.0, 400.0],
                            [450.0, 440.0], [510.0, 440.0]], np.float32),
        pose=head_pose([[440, 350], [520, 350], [480, 400], [450, 440], [510, 440]]),
        admitted=admitted, identifiable=identifiable,
    )


def _slot(fresh: bool, image=None, camera="ok", age=0.0) -> FrameSlot:
    frame = None
    if image is not None:
        frame = Frame(etag='"salt-j1"', seq=1, salt="salt",
                      recv_ts="2026-09-12T00:00:00.000Z", recv_monotonic=0.0,
                      fetch_ms=1.0, decode_ms=2.0, bytes_len=10, image=image,
                      decoder="stub")
    return FrameSlot(frame=frame, fresh=fresh, age_s=age, camera=camera,
                     camera_ok=camera == "ok", dark_s=0.0, frozen_s=0.0)


def test_a_stale_slot_reaches_both_stages_and_produces_nothing():
    """Caveat 8 at the stage seam. `tick.py` calls every stage on every tick;
    a frozen camera must not re-assert the faces of the frame it froze on, or
    everyone stays present forever -- the fourteen-hour fault's shape."""
    from perception.faces_stage import FaceStage

    detector = _StubDetector([_detection()])
    stage = FaceStage(detector=detector, embed=False, gallery=Gallery())
    frame = np.zeros((1080, 1920, 3), np.uint8)

    stage.detect_stage(_slot(True, frame))
    stage.identify_stage(_slot(True, frame))
    assert len(stage.last.faces) == 1
    assert detector.calls == 1

    for camera, age in (("frozen", 20.0), ("dark", 40.0)):
        stage.detect_stage(_slot(False, frame, camera=camera, age=age))
        stage.identify_stage(_slot(False, frame, camera=camera, age=age))
        assert stage.last.faces == [], camera
        assert stage.last.fresh is False
        assert stage.last.camera == camera
        assert detector.calls == 1, "a stale frame must never be re-inferred"
    assert stage.counters()["stale_ticks"] == 2


def test_the_two_stages_carry_the_names_the_timing_ring_records():
    """`tick.py` reads `getattr(stage, "name", ...)` and keys the ring by it;
    rules 10's phase table is where `detect` and `identify` come from."""
    from perception.faces_stage import FaceStage

    stage = FaceStage(detector=_StubDetector(), embed=False, gallery=Gallery())
    assert [s.name for s in stage.stages()] == ["detect", "identify"]


def test_the_stage_never_embeds_a_face_the_angles_rejected():
    """rules 2, "Inline embed failure": "no None injection that could flip a
    known track to unknown_stable". A profile is tracked and not voted."""
    from perception.faces_stage import FaceStage

    class _Boom:
        def embed_face(self, *a):
            raise AssertionError("a rejected face must never reach the embedder")

        def describe(self):
            return {}

        def close(self):
            pass

    stage = FaceStage(detector=_StubDetector([_detection(identifiable=False)]),
                      embedder=_Boom(), gallery=Gallery())
    frame = np.zeros((1080, 1920, 3), np.uint8)
    stage.detect_stage(_slot(True, frame))
    stage.identify_stage(_slot(True, frame))
    assert len(stage.last.faces) == 1
    assert stage.last.faces[0].embedding is None
    assert stage.counters()["faces_embedded"] == 0


def test_a_frontal_face_does_reach_the_embedder_and_an_empty_gallery_names_nobody():
    """The other half of the previous test: the gate lets a frontal face
    through, and with no enrolment (the store holds none) it stays anonymous."""
    from perception.faces_stage import FaceStage

    class _Ones:
        def __init__(self):
            self.calls = 0

        def embed_face(self, frame, landmarks):
            self.calls += 1
            return l2_normalise(np.ones(EMBEDDING_DIM, np.float32))

        def describe(self):
            return {}

        def close(self):
            pass

    embedder = _Ones()
    stage = FaceStage(detector=_StubDetector([_detection()]), embedder=embedder,
                      gallery=load_gallery(None))
    stage.detect_stage(_slot(True, np.zeros((1080, 1920, 3), np.uint8)))
    stage.identify_stage(_slot(True, np.zeros((1080, 1920, 3), np.uint8)))
    assert embedder.calls == 1
    face = stage.last.faces[0]
    assert face.embedding is not None
    assert face.match is None, "anonymous: nothing is enrolled"
    assert stage.last.as_dict()["faces"][0]["identity"] is None


def test_as_bgr_passes_a_cv2_array_through_and_flips_a_pil_image():
    """The decoder Part A built could be any of four; the detector takes one
    shape. `ingest_head` records which built, and this is the adapter."""
    from perception.faces_stage import as_bgr

    assert as_bgr(None) is None
    array = np.zeros((4, 4, 3), np.uint8)
    assert as_bgr(array) is array

    class _Pil:
        def convert(self, mode):
            assert mode == "RGB"
            img = np.zeros((2, 2, 3), np.uint8)
            img[..., 0] = 255          # pure red in RGB
            return img

    out = as_bgr(_Pil())
    assert out[0, 0].tolist() == [0, 0, 255], "RGB red must arrive as BGR red"


def test_the_whole_path_runs_end_to_end_when_cv2_is_there():
    """The one test that needs a real letterbox. Skips in the workspace venv,
    which has no cv2 on purpose; the deployed unit's overlay supplies it and
    `bench/31/gx10-1/bench_faces.py` runs the real models against a real frame."""
    pytest.importorskip("cv2", reason="perception declares no runtime deps; "
                                      "the unit supplies cv2 as a uv --with overlay")
    size = "1080p"
    det = FaceDetector(size=size,
                       runner=_StubRunner(size, [_plant_square(size, 1, 500, 90.0, 0.95)]))
    found = det.detect(np.zeros((1080, 1920, 3), np.uint8))
    assert len(found) == 1
    assert found[0].short_side == pytest.approx(180.0)
    assert found[0].admitted and found[0].identifiable
