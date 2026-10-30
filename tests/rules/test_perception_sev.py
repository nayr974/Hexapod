"""Task 42 Part B: the SEV detector's four rules, each seen to fail first.

WHAT IS ASSERTED HERE AND WHY EACH ONE IS A TEST AND NOT A COMMENT.

  1. **The ego-compensation drops a head-turn clip and PASSES a person-moves
     clip.** Both halves, in one file, deliberately: "it drops everything" is
     what a broken guard looks like from the drop side alone, and
     `docs/rules/sev-detector.md` section 8 records exactly that failure in
     production -- `sev_egomotion_px` 25 "dropped every head-tracking clip",
     the feed went silent, and nothing alerted. CLAUDE.md's rule for a "never"
     result is the same shape: a claim is checked against a case built to
     succeed before it is believed. So the pass case is not a courtesy, it is
     the control that makes the drop case mean anything.
  2. **A one-frame clip is dropped before the request.** Results 42 A.1
     measured a 1-frame mp4 as an HTTP 400 from this engine, not a soft drop.
     The control is the two-frame clip, which must reach the client.
  3. **Novelty on an empty ring is 1.0** (section 9), with the control that a
     written-then-repeated phrase scores below it -- otherwise "always 1.0"
     passes the first assertion perfectly.
  4. **The emit threshold** is 0.3 and `emitted` is a FIELD, not a filter
     (section 6): the sub-threshold row is still written.
  5. **The clip's long edge is 960 and its token count predicts** -- results
     50 Part B's measured downscale from the 1280 that shipped. The token half
     is the point: it is re-derived from the built clip (groups from the frame
     count, grid from the 32-px factor), so a silent change to the size or to
     the frame count moves the number and the test says so.

Every test runs offline. `cv2` is the one overlay dependency and the file is
run with it in the command, never assumed:

    uv run --with opencv-python-headless==5.0.0.93 pytest \\
        tests/rules/test_perception_sev.py
"""

from __future__ import annotations

import json
import time

import numpy as np
import pytest
from perception.row_keys import (
    SEV_DROPPED,
    SEV_EVENT,
    SEV_LOWFIRE_FAILOPEN,
    SEV_PRESENCE_COUNTERS,
    SEV_RECOVERED,
    SEV_SILENT,
    SEV_SKIPPED_LOWMOTION_ABSENT,
)
from perception.sev import (
    CLIP_JPEG_Q,
    CLIP_MAX_EDGE,
    DROP_EGOMOTION,
    DROP_SHORT,
    EGOMOTION_PX,
    EMIT_THRESHOLD,
    GRAY_H,
    GRAY_W,
    LOWFIRE_FAILOPEN,
    LOWMOTION_INTERVAL_S,
    MIN_CLIP_FRAMES,
    MOTION_THRESH,
    NOVELTY_MIN_RING,
    PRESENCE_OCCUPANCY,
    SAMPLE_HZ,
    SILENT_AFTER_S,
    W_MOTION,
    W_NOVELTY,
    ClipBuffer,
    MotionScore,
    NoveltyRing,
    SevStage,
    build_clip,
    filter_event,
    parse_reply,
    salience,
    score_sequence,
)

cv2 = pytest.importorskip("cv2", reason="the detector's overlay: "
                          "uv run --with opencv-python-headless==5.0.0.93")


# =====================================================================
# the synthetic world: two sequences that differ in ONE thing
# =====================================================================


def _canvas(w: int = 640, h: int = 200, seed: int = 7):
    """Textured noise. A FLAT frame is not a control, it is a hole: phase
    correlation on a flat image returns a garbage shift at a garbage response,
    which is the very case section 8's confidence floor exists for."""
    rng = np.random.default_rng(seed)
    return rng.integers(0, 255, (h, w), dtype=np.uint8)


def head_turn(n: int = 5, step: int = 60) -> list[tuple[float, object]]:
    """THE CAMERA MOVES AND THE WORLD DOES NOT. A rigid pan: the same content,
    translated `step` gray-pixels per 0.5 s frame. This is the head tracking a
    face, and section 8's slew guard exists to drop it."""
    canvas = _canvas()
    out = []
    for i in range(n):
        x = 10 + i * step
        out.append((i / SAMPLE_HZ, canvas[:GRAY_H, x:x + GRAY_W].copy()))
    return out


def person_moves(n: int = 5, step: int = 16) -> list[tuple[float, object]]:
    """THE WORLD MOVES AND THE CAMERA DOES NOT. The identical background in
    every frame, with one bright block walking across it. Section 8's whole
    argument is that this must survive a guard that the pan above does not."""
    background = _canvas()[:GRAY_H, :GRAY_W].copy()
    out = []
    for i in range(n):
        frame = background.copy()
        x = 8 + i * step
        frame[25:75, x:x + 22] = 250
        out.append((i / SAMPLE_HZ, frame))
    return out


def _jpegs(grays: list[tuple[float, object]], *, scale: int = 4) -> list[tuple[float, bytes]]:
    """The same sequence as JPEG bytes, at a camera-ish size."""
    out = []
    for ts, gray in grays:
        big = cv2.resize(gray, (GRAY_W * scale, GRAY_H * scale),
                         interpolation=cv2.INTER_NEAREST)
        bgr = cv2.cvtColor(big, cv2.COLOR_GRAY2BGR)
        ok, buf = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 65])
        assert ok
        out.append((ts, bytes(buf)))
    return out


# =====================================================================
# the doubles
# =====================================================================


class _Store:
    def __init__(self) -> None:
        self.appended: list[dict] = []

    def append(self, value, *, writer=""):
        self.appended.append(value)

    def rows(self, event: str) -> list[dict]:
        return [r for r in self.appended if r.get("event") == event]


class _Client:
    """The engine, scripted. `calls` is the assertion for the guards: a clip
    that must be dropped must never reach it."""

    def __init__(self, text: str = "DOING: sitting at a desk\n"
                                   "EVENT: stands up\nSIGNIFICANCE: 0.9") -> None:
        self.text = text
        self.calls: list[list[dict]] = []

    def complete(self, messages, *, on_sent=None):
        self.calls.append(messages)
        if on_sent is not None:
            on_sent()
        return self.text, {"prompt_tokens": 3615, "completion_tokens": 21}

    def describe(self):
        return {"url": "http://127.0.0.1:18300", "model": "test"}


class _Faces:
    def __init__(self, frame=None, fresh: bool = True) -> None:
        self._frame = frame
        self.last = type("L", (), {"fresh": fresh, "etag": "e1",
                                   "frame_wh": (1920, 1080)})()


class _Pose:
    """A `PoseReader` double whose `shift()` FAILS THE TEST IF CALLED.

    `body_pose.HeadPoseMotion.shift()` consumes its delta and `TrackManager`
    owns the only instance; a second caller silently steals the face tracker's
    camera-motion compensation. The rule is easier to assert than to remember.
    """

    def __init__(self, poses=()) -> None:
        self._poses = list(poses)
        self.shift_calls = 0

    def at(self, when):
        if not self._poses:
            return None
        return min(self._poses, key=lambda p: abs(p.received_at - float(when)))

    def shift(self, now):  # pragma: no cover -- calling this IS the failure
        self.shift_calls += 1
        raise AssertionError("sev must never call HeadPoseMotion.shift()")


def _stage(tmp_path, *, client=None, store=None, pose=None, **kw) -> SevStage:
    return SevStage(_Faces(), client=client or _Client(), store=store or _Store(),
                    pose=pose, start=False, yield_to_speech=False,
                    keyframe_dir=str(tmp_path / "kf"), **kw)


def _job(grays, jpegs, *, trigger="motion", fire_at=1.0):
    return {"fire_at": fire_at, "trigger": trigger,
            "gate": MotionScore(), "jpegs": jpegs,
            "clip_score": score_sequence(grays), "at": "2026-09-18T09:00:00.000Z"}


# =====================================================================
# 1. THE EGO-COMPENSATION: the drop AND the pass
# =====================================================================


def test_the_two_synthetic_sequences_differ_only_in_who_moved():
    """The premise, asserted before anything is concluded from it.

    If the pan and the walk both produced a large global shift the next two
    tests would agree for the wrong reason -- which is the fault CLAUDE.md
    records from 2026-09-18: three instruments agreeing on an input that made
    the answer inevitable.
    """
    pan = score_sequence(head_turn())
    walk = score_sequence(person_moves())
    assert pan.shift_px >= EGOMOTION_PX, (
        f"the synthetic pan is not a pan: confident shift {pan.shift_px:.1f} px")
    assert walk.shift_px < EGOMOTION_PX, (
        f"the synthetic walk translated the whole frame: {walk.shift_px:.1f} px")
    # And the walk is a real motion signal, not merely a small shift: a clip
    # that would never have fired is not a control for a clip that was dropped.
    assert walk.motion >= MOTION_THRESH, (
        f"the walk would not have fired the trigger: motion {walk.motion:.2f}")


def test_a_head_turn_clip_is_dropped_and_never_reaches_the_engine(tmp_path):
    grays = head_turn()
    client, store = _Client(), _Store()
    stage = _stage(tmp_path, client=client, store=store)
    stage._do(_job(grays, _jpegs(grays)))
    stage._drain_rows()
    dropped = store.rows(SEV_DROPPED)
    assert [r["reason"] for r in dropped] == [DROP_EGOMOTION]
    assert dropped[0]["egomotion"]["shift_px"] >= EGOMOTION_PX
    assert client.calls == [], "a slewed clip must not be paid for"
    assert store.rows(SEV_EVENT) == []


def test_a_person_moves_clip_survives_the_same_guard(tmp_path):
    """THE CONTROL. Same stage, same guard, same code path -- one thing
    different, which is whether the camera or the world moved."""
    grays = person_moves()
    client, store = _Client(), _Store()
    stage = _stage(tmp_path, client=client, store=store)
    stage._do(_job(grays, _jpegs(grays)))
    stage._drain_rows()
    assert store.rows(SEV_DROPPED) == []
    assert len(client.calls) == 1
    rows = store.rows(SEV_EVENT)
    assert len(rows) == 1
    assert rows[0]["text"] == "stands up"
    assert rows[0]["egomotion"]["shift_px"] < EGOMOTION_PX


def test_the_detector_never_calls_shift(tmp_path):
    """`_Pose.shift` raises. The stage reads the ring through `at()`."""
    grays = person_moves()
    pose = _Pose()
    stage = _stage(tmp_path, pose=pose)
    stage._do(_job(grays, _jpegs(grays)))
    assert pose.shift_calls == 0


# =====================================================================
# 2. THE TWO-FRAME FLOOR
# =====================================================================


def test_a_one_frame_clip_is_dropped_before_the_request(tmp_path):
    """Results 42 A.1: a 1-frame mp4 is an HTTP 400, not a soft drop."""
    grays = person_moves(n=2)
    client, store = _Client(), _Store()
    stage = _stage(tmp_path, client=client, store=store)
    stage._do(_job(grays, _jpegs(grays)[:1]))
    stage._drain_rows()
    dropped = store.rows(SEV_DROPPED)
    assert [r["reason"] for r in dropped] == [DROP_SHORT]
    assert dropped[0]["frames"] == 1
    assert client.calls == [], "the engine would have answered 400"


def test_a_two_frame_clip_is_the_control_and_is_sent(tmp_path):
    grays = person_moves(n=2)
    client, store = _Client(), _Store()
    stage = _stage(tmp_path, client=client, store=store)
    stage._do(_job(grays, _jpegs(grays)))
    assert len(client.calls) == 1
    assert MIN_CLIP_FRAMES == 2


def test_the_clip_is_one_mp4_at_two_fps():
    grays = person_moves()
    clip = build_clip(_jpegs(grays))
    assert clip.mp4[:12].find(b"ftyp") > 0, "not an mp4 container"
    assert clip.fps == SAMPLE_HZ
    assert len(clip.frames) == len(grays)
    # Results 42 A.1's cost model, on the clip that was actually built.
    assert clip.billed_frames == max(4, int(clip.duration_s * SAMPLE_HZ))
    parts = [p["type"] for p in __import__(
        "perception.sev", fromlist=["x"]).clip_messages(clip.mp4)[0]["content"]]
    assert parts == ["video_url", "text"]


def _camera_jpegs(n: int = 10, w: int = 1920, h: int = 1080) -> list[tuple[float, bytes]]:
    """The moving-block sequence at the HEAD CAMERA's own 1920x1080, which is
    the shape results 50 Part B's arms were built from. Only the geometry is
    under test here, so the content is the same synthetic world as above."""
    out = []
    for ts, gray in person_moves(n=n):
        bgr = cv2.cvtColor(cv2.resize(gray, (w, h), interpolation=cv2.INTER_NEAREST),
                           cv2.COLOR_GRAY2BGR)
        ok, buf = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), CLIP_JPEG_Q])
        assert ok
        out.append((ts, bytes(buf)))
    return out


def test_the_clip_long_edge_is_960_and_its_token_count_predicts():
    """Results 50 Part B: 960 is the licensed size, and the prompt it makes
    costs 2,814 tokens. BOTH HALVES, because "the long edge is 960" alone does
    not say what was bought -- the saving is a token count, and the token count
    is ARITHMETIC here, re-derived from the clip that was actually built.
    640 is NOT licensed by that result (it invented a forbidden detail and
    disagreed at 2 of 5 quality windows), so this asserts 960 exactly.
    """
    clip = build_clip(_camera_jpegs(n=10))
    # the BUILT clip, first -- what shipped puts (1280, 720) here
    assert (clip.width, clip.height) == (960, 540), (clip.width, clip.height)
    assert CLIP_MAX_EDGE == 960
    assert max(clip.width, clip.height) == CLIP_MAX_EDGE

    # ---- the visual-token model, DERIVED, not recalled -------------------
    # The served snapshot's own `video_preprocessor_config.json` carries
    # patch_size 16, merge_size 2, temporal_patch_size 2 (results 42, "Sampling
    # rate -- VERIFIED"), so one visual token covers 16*2 = 32 px of each edge
    # and temporal_patch_size frames.
    PATCH, MERGE, TEMPORAL_PATCH = 16, 2, 2
    factor = PATCH * MERGE                                  # 32

    # FRAME -> GROUP, and this is the part that must not be hard-coded: the
    # "5" in results 50 Part B is this clip's frame count, not a constant.
    # `Qwen3VLVideoProcessor.patchify` pads the frame count UP to a multiple of
    # temporal_patch_size by repeating the last frame
    # (`if pad := -num_frames % temporal_patch_size`) and then takes
    # `grid_t = num_frames // temporal_patch_size` --
    # transformers 5.16.1, `models/qwen3_vl/video_processing_qwen3_vl.py:236-242`
    # (the copy this tree resolves, `~/.cache/uv/archive-v0/.../qwen3_vl/`).
    # So groups = ceil(frames / 2): a 10-frame clip gives 5 AND SO DOES A
    # 9-FRAME ONE (9 pads to 10). THIS TEST ASSERTS THE 10-FRAME CASE, which
    # is what SEV sends and what Part B measured.
    frames_sent = len(clip.frames)
    assert frames_sent == 10, frames_sent
    groups = -(-frames_sent // TEMPORAL_PATCH)              # ceil(10 / 2)
    assert groups == 5, groups

    # Each edge rounds to the nearest multiple of `factor`
    # (`h_bar = round(height / factor) * factor`, same file, :95-96), which is
    # Python's round -- 540/32 = 16.875 -> 17, i.e. 544 px, the whole of Part
    # B's "540p excess" over the pixel ratio.
    grid_w = round(clip.width / factor)                     # 960/32 = 30
    grid_h = round(clip.height / factor)                    # 540/32 -> 17
    assert (grid_w, grid_h) == (30, 17), (grid_w, grid_h)

    # Part B's text constant, measured on a 10-frame clip with SEV's own PROMPT
    # -- hence the frame-count assertion above, which is what makes it apply.
    TEXT_TOKENS = 264
    predicted = groups * grid_w * grid_h + TEXT_TOKENS
    assert predicted == 5 * 30 * 17 + 264
    assert predicted == 2814, predicted          # results 50 Part B, measured

    # and the same arithmetic reproduces WHAT SHIPPED, 1280x720 -> 4,664
    # (round(720/32) = round(22.5) = 22, i.e. 704 px), so the model is not a
    # fit to one point: the change is 4,664 -> 2,814, -39.7 %.
    was = groups * round(1280 / factor) * round(720 / factor) + TEXT_TOKENS
    assert was == 5 * 40 * 22 + 264 == 4664
    assert round(1 - predicted / was, 3) == 0.397


# =====================================================================
# 3. NOVELTY
# =====================================================================


def test_novelty_on_an_empty_ring_is_one():
    ring = NoveltyRing()
    assert len(ring) == 0
    assert ring.score("a man drinks from a cup", now=1000.0).novelty == 1.0


def test_and_a_repeat_is_not_one_which_is_what_makes_that_mean_anything():
    ring = NoveltyRing()
    ring.write("a man drinks from a cup", now=1000.0)
    again = ring.score("a man drinks from a cup", now=1001.0)
    assert again.novelty < 1.0
    assert again.prior == "a man drinks from a cup"
    # and the decay brings it back up
    later = ring.score("a man drinks from a cup", now=1000.0 + ring.decay_s * 4)
    assert later.novelty > again.novelty


def test_the_ring_dedups_on_write_rather_than_appending():
    """Section 9: a flood of idle repeats must not evict genuine events."""
    ring = NoveltyRing()
    for i in range(10):
        ring.write("a man fidgets with his hands", now=1000.0 + i)
    assert len(ring) == 1


# =====================================================================
# 4. THE EMIT THRESHOLD
# =====================================================================


def test_the_emit_threshold_is_a_field_and_not_a_filter(tmp_path):
    low = _Client("DOING: sitting still\nEVENT: shifts in the chair\n"
                  "SIGNIFICANCE: 0.05")
    store = _Store()
    stage = _stage(tmp_path, client=low, store=store)
    # A REPEAT, not a first sighting, and the distinction is section 9's
    # flagged one: an EMPTY ring is novelty 1.0, which is 0.25 of salience on
    # its own, so the first event after a restart clears 0.3 on almost any
    # motion. A fidget that has already happened is what a sub-threshold row
    # actually looks like in a running detector.
    stage.ring.write("shifts in the chair", now=time.time())
    grays = person_moves()
    stage._do(_job(grays, _jpegs(grays)))
    stage._drain_rows()
    rows = store.rows(SEV_EVENT)
    assert len(rows) == 1, "a sub-threshold event is still a row"
    assert rows[0]["emitted"] is False
    assert rows[0]["salience"] < EMIT_THRESHOLD
    assert rows[0]["keyframe"] is None


def test_the_same_clip_over_the_threshold_emits_and_keeps_a_keyframe(tmp_path):
    store = _Store()
    stage = _stage(tmp_path, store=store)
    grays = person_moves()
    stage._do(_job(grays, _jpegs(grays)))
    stage._drain_rows()
    row = store.rows(SEV_EVENT)[0]
    assert row["emitted"] is True
    assert row["salience"] >= EMIT_THRESHOLD
    assert row["keyframe"] and row["keyframe"].endswith(f"{row['id']}.jpg")


def test_the_threshold_is_the_only_thing_between_the_two():
    """The arithmetic on its own, so the two stage tests above are not the only
    witness. Every term rides the answer (section 10)."""
    # EVERY CALL HERE NAMES A POPULATED RING, and that is the change results
    # 42 A.3 made to this test rather than to section 9: `ring_held` defaults
    # to 0 and 0 is fail-closed, so the pure-arithmetic view of the blend has
    # to say which memory it is scoring against (`NOVELTY_MIN_RING`).
    full = NOVELTY_MIN_RING
    hot = salience(novelty=0.1, motion=10.0, vl_score=0.9, ring_held=full)
    cold = salience(novelty=0.1, motion=10.0, vl_score=0.0, ring_held=full)
    assert cold["salience"] == pytest.approx(0.25 * 0.1 + 0.15 * 0.1, abs=1e-6)
    assert hot["emitted"] is True and cold["emitted"] is False
    assert hot["salience"] - cold["salience"] == pytest.approx(0.6 * 0.9, abs=1e-6)
    # SECTION 10'S BUG, ASSERTED: a low-novelty, high-motion, high-VL action --
    # "lifting weights, motion 111" -- must be able to emit. The old rule gated
    # every mode on novelty >= 0.35 and this row could never surface.
    weights = salience(novelty=0.0, motion=111.0, vl_score=0.85, ring_held=full)
    assert weights["passed_floor"] is False
    assert weights["emitted"] is True, "the floor is telemetry, never a gate"
    # AND THE CONSEQUENCE OF AN EMPTY RING, WHICH THIS TEST USED TO ASSERT AS
    # A COST AND NOW ASSERTS AS A FIX (results 42 A.3, decision 3). It read
    # `first = salience(novelty=1.0, motion=50.0, vl_score=0.0)` /
    # `assert first["emitted"] is True` -- novelty 1.0 is 0.25 of the 0.3 bar
    # by itself, so the first sighting after a restart emitted on motion
    # alone and the threshold was nearly vacuous. A.3 settled section 9's
    # "an empty ring is maximally novel" against the activity gate's "blind
    # is not novel" FAIL-CLOSED, so the same call is now the drop, and the
    # premise the test asserted is the premise it now refutes.
    first = salience(novelty=1.0, motion=50.0, vl_score=0.0, ring_held=0)
    assert first["emitted"] is False, "an empty ring may not buy 0.25"
    assert first["novelty"] == 1.0, "section 9's VALUE is untouched"
    assert first["novelty_term"] == 0.0 and first["novelty_gated"] is True
    # a missing model score renormalises rather than substituting one
    missing = salience(novelty=1.0, motion=50.0, vl_score=None, ring_held=full)
    assert missing["compose"] == "blend_no_vl"
    assert missing["vl_score"] is None


def test_an_empty_ring_cannot_clear_the_emit_bar_on_motion_alone(tmp_path):
    """RESULTS 42 A.3, DECISION 3, AND IT IS THE RESTART CASE.

    The weights make 0.25 x novelty five sixths of the 0.3 threshold, and
    section 9 hands an EMPTY ring novelty 1.0 -- so before this gate every
    first clip after a restart emitted on any motion past ~33, whatever the
    model thought of it. Here the model says SIGNIFICANCE 0.0 and the clip
    still carries real motion, which is the exact shape of the vacuous emit:
    nothing but an unpopulated memory put it over the line.
    """
    silent = _Client("DOING: sitting at a desk\n"
                     "EVENT: stands up\nSIGNIFICANCE: 0.0")
    store = _Store()
    stage = _stage(tmp_path, client=silent, store=store)
    assert len(stage.ring) == 0, "the premise: this is a restart"
    grays = person_moves()
    stage._do(_job(grays, _jpegs(grays)))
    stage._drain_rows()
    row = store.rows(SEV_EVENT)[0]
    assert row["motion"] >= MOTION_THRESH, "the premise: there IS motion"
    assert row["vl_score"] == 0.0
    assert row["salience"] < EMIT_THRESHOLD
    assert row["emitted"] is False
    # the row still reports what novelty SAID (section 9), so the gate is
    # visible in the data rather than hidden by it
    assert row["novelty"] == 1.0


def test_and_the_same_clip_with_three_priors_in_the_ring_emits(tmp_path):
    """THE PASS CASE, AND IT IS NOT A COURTESY.

    CLAUDE.md's rule after 2026-09-18: a "never" result is checked against a
    case built to succeed. The clip, the reply and the motion are identical to
    the test above; the only difference is that the ring now holds
    `NOVELTY_MIN_RING` priors, so the novelty term is worth its 0.25 again and
    the behaviour above the gate is UNCHANGED.
    """
    silent = _Client("DOING: sitting at a desk\n"
                     "EVENT: stands up\nSIGNIFICANCE: 0.0")
    store = _Store()
    stage = _stage(tmp_path, client=silent, store=store)
    now = time.time()
    for i, prior in enumerate(("a cat naps on the rug", "the kettle boils",
                               "somebody plays guitar")):
        stage.ring.write(prior, now=now - 10.0 + i)
    assert len(stage.ring) == NOVELTY_MIN_RING
    grays = person_moves()
    stage._do(_job(grays, _jpegs(grays)))
    stage._drain_rows()
    row = store.rows(SEV_EVENT)[0]
    assert row["novelty"] == 1.0, "none of the priors is this event"
    assert row["salience"] == pytest.approx(
        W_NOVELTY * 1.0 + W_MOTION * row["motion_norm"], abs=1e-3)
    assert row["salience"] >= EMIT_THRESHOLD
    assert row["emitted"] is True


def test_the_gate_is_on_the_term_and_never_on_the_novelty_value():
    """Section 9's number is NOT what changed, and this is what says so.

    A.3 gated the TERM's contribution to salience; `NoveltyRing.score()` still
    returns 1.0 on an empty ring and the salience dict still carries that 1.0
    for the row. `novelty_term` is what it was actually worth. Both sides of
    the boundary are asserted, because "it always drops" and "it drops below
    three" are different rules and only one of them is this one.
    """
    assert NoveltyRing().score("stands up", now=1000.0).novelty == 1.0
    empty = salience(novelty=1.0, motion=50.0, vl_score=0.0, ring_held=0)
    assert empty["novelty"] == 1.0          # the record, section 9
    assert empty["novelty_term"] == 0.0     # what it bought, A.3
    assert empty["novelty_gated"] is True
    assert empty["novelty_ring_held"] == 0
    assert empty["salience"] == pytest.approx(W_MOTION * 0.5, abs=1e-6)
    assert empty["emitted"] is False
    below = salience(novelty=1.0, motion=50.0, vl_score=0.0,
                     ring_held=NOVELTY_MIN_RING - 1)
    assert below["novelty_gated"] is True and below["emitted"] is False
    at = salience(novelty=1.0, motion=50.0, vl_score=0.0,
                  ring_held=NOVELTY_MIN_RING)
    assert at["novelty_gated"] is False
    assert at["novelty_term"] == 1.0
    assert at["salience"] == pytest.approx(W_NOVELTY + W_MOTION * 0.5, abs=1e-6)
    assert at["emitted"] is True


# =====================================================================
# the buffer: the two rates, and what it actually costs
# =====================================================================


def test_the_buffer_holds_jpegs_at_two_hz_and_grays_at_the_pull_rate():
    buf = ClipBuffer()
    gray = np.zeros((GRAY_H, GRAY_W), dtype=np.uint8)
    payload = b"x" * 235_000                      # results 38 window 4
    pull_hz, seconds = 14.7, 8.0
    ticks = int(pull_hz * seconds)
    for i in range(ticks):
        t = i / pull_hz
        buf.push_gray(t, gray)
        buf.push_jpeg(t, payload)
    held = buf.bytes_held()
    assert held["jpeg_frames"] == pytest.approx(buf.buffer_s * SAMPLE_HZ, abs=2)
    assert held["gray_frames"] == pytest.approx(buf.buffer_s * pull_hz, abs=2)
    # The number the results file quotes, from the buffer's own accounting.
    assert held["total_bytes"] < 6_500_000, held
    print("SEV BUFFER HELD:", json.dumps(held))


def test_the_buffer_span_cannot_be_shrunk_below_the_clip_it_must_cut():
    buf = ClipBuffer(buffer_s=1.0, preroll_s=2.0, postroll_s=2.5)
    assert buf.clamped is True
    assert buf.buffer_s == pytest.approx(2.0 + 2.5 + 1.0 / SAMPLE_HZ)


# =====================================================================
# the parse, and section 7's filters
# =====================================================================


def test_the_parse_survives_a_prose_reply():
    lines = parse_reply("DOING: typing on a laptop\nEVENT: stands up\n"
                        "SIGNIFICANCE: 0.7")
    assert (lines.doing, lines.event, lines.vl_score, lines.form) == (
        "typing on a laptop", "stands up", 0.7, "lines")
    loose = parse_reply("Sure! DOING: typing on a laptop. EVENT: stands up. "
                        "SIGNIFICANCE 0.4 -- hope that helps")
    assert loose.form == "loose" and loose.vl_score == 0.4
    prose = parse_reply("A man is sitting at a desk. He is typing.")
    assert prose.form == "prose"
    assert prose.doing == "A man is sitting at a desk."
    assert prose.event is None, "prose must not invent a transition"
    thinking = parse_reply("<think>The user wants three lines</think>\n"
                           "DOING: eating\nEVENT: NONE\nSIGNIFICANCE: 0.1")
    assert thinking.doing == "eating" and thinking.event == "NONE"


def test_the_four_text_filters():
    assert filter_event("NONE", None)[1] == "non_event"
    assert filter_event("no real change", None)[1] == "non_event"
    assert filter_event("the camera pans left", None)[1] == "camera_narration"
    assert filter_event("the robot turns its head", None)[1] == "ego_narration"
    # THE SUBJECT/OBJECT DISTINCTION: the robot as an OBJECT is a real event.
    assert filter_event("hands the robot a mug", None)[0] == "hands the robot a mug"
    # the static onset: you cannot put on what the state says you wear
    assert filter_event("puts on headphones",
                        "wearing headphones at a desk")[1] == "static_onset"
    assert filter_event("puts on a jacket", "wearing headphones")[0] == "puts on a jacket"


# =====================================================================
# section 15.9: the silent detector
# =====================================================================


def test_a_describe_rate_of_zero_for_three_intervals_is_a_fault(tmp_path):
    now = [1000.0]
    store = _Store()
    stage = _stage(tmp_path, store=store, wall=lambda: now[0])
    assert stage.rates()["fault"] is False
    now[0] += stage.silent_after_s + 1.0
    stage._check_silence(now[0])
    silent = store.rows(SEV_SILENT)
    assert len(silent) == 1
    assert silent[0]["ever_described"] is False
    assert stage.rates()["fault"] is True
    # and the two rates are separate numbers, which is the whole rule
    rates = stage.rates()
    assert "describe_per_min" in rates and "emit_per_min" in rates
    # a describe clears it
    stage._last_describe_at = now[0]
    stage._check_silence(now[0])
    assert len(store.rows(SEV_RECOVERED)) == 1
    assert stage.rates()["fault"] is False


def test_an_emitting_detector_and_a_quiet_room_are_different_readings(tmp_path):
    """The control for the fault: a detector that describes and never emits is
    HEALTHY -- that is a quiet room -- and must not fault."""
    now = [1000.0]
    store = _Store()
    stage = _stage(tmp_path, store=store, wall=lambda: now[0])
    for _ in range(4):
        now[0] += stage.silent_after_s - 1.0
        stage.counters.described += 1
        stage._last_describe_at = now[0]
        stage._check_silence(now[0])
    assert store.rows(SEV_SILENT) == []
    rates = stage.rates()
    assert rates["describe_per_min"] > 0 and rates["emit_per_min"] == 0
    assert rates["fault"] is False


# =====================================================================
# the row, against its declaration
# =====================================================================


def test_the_event_row_is_exactly_what_row_keys_declares(tmp_path):
    from perception.row_keys import SEV_EVENT_READS, SEV_EVENT_WRITES

    store = _Store()
    stage = _stage(tmp_path, store=store)
    grays = person_moves()
    stage._do(_job(grays, _jpegs(grays)))
    stage._drain_rows()
    row = store.rows(SEV_EVENT)[0]
    assert set(row) == set(SEV_EVENT_WRITES), (
        f"undeclared {sorted(set(row) - SEV_EVENT_WRITES)}, "
        f"declared-but-absent {sorted(SEV_EVENT_WRITES - set(row))}")
    assert SEV_EVENT_READS <= set(row)
    # section 15.7's three additions, on the row
    assert row["id"].startswith("sev_")
    assert set(row["actor"]) == {"name", "confidence", "source"}
    assert set(row["interval"]) == {"onset", "end", "fired_at", "clip_s"}
    # the actor fails closed with no persons stage attached
    assert row["actor"]["name"] is None


def test_the_tick_side_is_cheap_and_the_trigger_arms(tmp_path):
    """The stage's own loop, with a real gray pushed per tick."""
    now = [1000.0]
    frames = person_moves(n=3)
    # 1920x1080, the DECODED size, because the tick's cost is the resize off
    # the real frame and a 640 px stand-in would under-report it.
    faces = _Faces(cv2.cvtColor(cv2.resize(frames[0][1], (1920, 1080)),
                                cv2.COLOR_GRAY2BGR))
    store = _Store()
    stage = SevStage(faces, client=_Client(), store=store, start=False,
                     yield_to_speech=False, wall=lambda: now[0],
                     keyframe_dir=str(tmp_path / "kf"))
    slot = type("S", (), {"frame": type("F", (), {"payload": b"\xff\xd8jpeg"})()})()
    t0 = time.perf_counter()
    for _ in range(3):
        stage(slot)
        now[0] += 1.0 / 14.7
    per_tick_ms = (time.perf_counter() - t0) * 1000.0 / 3
    assert stage.counters.grays == 3
    assert stage.buffer.bytes_held()["gray_frames"] == 3
    # The first tick has no `_last_fire_at`, so the low-motion trigger arms it.
    assert stage._armed is not None
    #: 313 LOOKED AT THIS ONE AND LEFT IT, WITH THE REASON STATED RATHER
    #: THAN THE FIX APPLIED. It is the crop budget's closest sibling -- a
    #: per-tick cost against a wall clock -- and it is a candidate for the
    #: ratio treatment `test_perception_mint_crops` now carries. It was not
    #: done here because the whole module is `importorskip("cv2")` and so has
    #: never run on gx10-2 at all, which means the loaded run that would
    #: establish the baseline cannot be taken on this box; 313's span is the
    #: crop test and a rig this box cannot measure is not one to land blind.
    assert per_tick_ms < 10.0, f"{per_tick_ms:.2f} ms on the tick thread"
    print(f"SEV TICK MS: {per_tick_ms:.3f}")


# =====================================================================
# 6. TASK 47: THE LOW-MOTION FIRE IS GATED ON PRESENCE
#
# WHY EACH OF THESE FIVE IS A TEST. Results 42 Part D's night read measured
# the 11Z and 12Z hours at exactly 144 lowmotion fires each -- one per 25.0 s,
# all described, all filtered, ZERO events -- in an empty room. The gate that
# removes them makes the detector STOP LOOKING when it believes the room is
# empty, so the tests are written in pairs around that risk rather than around
# the saving: the empty room (1) is worthless without the occupied room (2),
# which is the control that separates "the gate works" from "the low-fire is
# broken"; the transition (3) is the only test that can see a gate that
# latches; and the fail-open case (4) is the one that decides whether a
# failure of the presence signal costs a clip or costs the night.
#
# (5) is the CLAUDE.md rule that a reader and a writer share the key as one
# constant: the counter is read back off the same surface a health reader
# uses, through `row_keys.SEV_SKIPPED_LOWMOTION_ABSENT`, never off the
# writer's own return value.
# =====================================================================


class _Persons:
    """A `PersonsStage` double with the one method the gate reads.

    `n_present()` is `PersonsStage.n_present` (`people.py`), which is
    `PeopleModel.occupancy(now).n_present` -- the single pass `room` publishes
    as `state.room_now.n_present` one stage later. `raises` is the unreadable
    case; `calls` proves the gate asked at all.
    """

    def __init__(self, n: int = 0, raises: bool = False) -> None:
        self.n = n
        self.raises = raises
        self.calls = 0

    def n_present(self, now=None) -> int:
        self.calls += 1
        if self.raises:
            raise RuntimeError("the room model is unreadable")
        return self.n


def _quiet_stage(tmp_path, persons, *, store=None, wall=None, **kw):
    """A stage whose gate scores BELOW `MOTION_THRESH` on every tick, so the
    only trigger that can fire is the low-motion one."""
    frame = cv2.cvtColor(cv2.resize(_canvas(), (1920, 1080)), cv2.COLOR_GRAY2BGR)
    if wall is not None:
        kw["wall"] = wall
    return SevStage(_Faces(frame), client=_Client(),
                    store=store if store is not None else _Store(),
                    persons=persons, start=False, yield_to_speech=False,
                    keyframe_dir=str(tmp_path / "kf"), **kw)


def _run_intervals(stage, now, *, intervals: int, hz: float = 8.0):
    """Tick a still scene for `intervals` x LOWMOTION_INTERVAL_S.

    The clip is assembled on the tick thread, so a fire that arms also has to
    be allowed to disarm; `_armed` is cleared by the post-roll exactly as it
    is in production.
    """
    slot = type("S", (), {"frame": type("F", (), {"payload": b"\xff\xd8jpeg"})()})()
    ticks = int(intervals * LOWMOTION_INTERVAL_S * hz)
    for _ in range(ticks):
        stage(slot)
        now[0] += 1.0 / hz
    return stage.counters


def test_an_empty_room_takes_no_low_fire_clip_across_ten_intervals(tmp_path):
    """THE FINDING, INVERTED. 144 fires an hour became this many."""
    now = [1000.0]
    persons = _Persons(n=0)
    stage = _quiet_stage(tmp_path, persons, wall=lambda: now[0])
    c = _run_intervals(stage, now, intervals=10)
    # ONE clip, and it is the restart's own: absence is measured from the
    # first tick with a frame, so the stage always takes exactly one -- which
    # is the only thing that proves the engine is reachable -- and then stops.
    assert c.fires_lowmotion == 1, f"{c.fires_lowmotion} low fires in an empty room"
    assert c.fires_motion == 0
    # Nine intervals refused, counted once each and NEVER once per tick.
    assert c.skipped_lowmotion_absent == 9, c.skipped_lowmotion_absent
    assert c.lowfire_failopen == 0
    assert persons.calls > 0, "the gate never asked the presence signal"


def test_a_present_person_takes_one_low_fire_per_interval(tmp_path):
    """THE CONTROL, and without it test (1) cannot tell a working gate from a
    low-motion trigger that has simply stopped firing."""
    now = [1000.0]
    persons = _Persons(n=1)
    stage = _quiet_stage(tmp_path, persons, wall=lambda: now[0])
    c = _run_intervals(stage, now, intervals=10)
    assert c.skipped_lowmotion_absent == 0
    assert c.fires_motion == 0, "the scene must be still, or this proves nothing"
    # Ten intervals, ten fires (the tenth lands on the last tick of the run).
    assert c.fires_lowmotion >= 10, f"{c.fires_lowmotion} low fires with a person present"


def test_the_transition_both_ways(tmp_path):
    """present -> absent STOPS it, absent -> present RESUMES it.

    The only test here that can see a gate that latches: a gate that refused
    for ever after the first absence passes (1) and (2) perfectly.
    """
    now = [1000.0]
    persons = _Persons(n=1)
    stage = _quiet_stage(tmp_path, persons, wall=lambda: now[0])

    _run_intervals(stage, now, intervals=4)
    fired_while_present = stage.counters.fires_lowmotion
    assert fired_while_present >= 4, fired_while_present
    assert stage.counters.skipped_lowmotion_absent == 0

    persons.n = 0                      # the room empties
    _run_intervals(stage, now, intervals=6)
    # The first interval after they leave still fires: presence is a DURATION,
    # and they were in view less than one interval ago.
    stopped_at = stage.counters.fires_lowmotion
    assert stopped_at - fired_while_present <= 1, "the gate did not stop it"
    skipped = stage.counters.skipped_lowmotion_absent
    assert skipped >= 4, skipped

    persons.n = 1                      # and they come back, sitting still
    _run_intervals(stage, now, intervals=3)
    assert stage.counters.fires_lowmotion >= stopped_at + 3, (
        "the gate latched: it never resumed")
    # And it resumed with NO motion at all -- a returning person who simply
    # sits down is never starved for more than one interval.
    assert stage.counters.fires_motion == 0
    assert stage.counters.skipped_lowmotion_absent == skipped, (
        "it went on counting skips after the room filled")


def test_an_unreadable_presence_signal_fires_as_it_did_before_the_gate(tmp_path):
    """FAIL OPEN, and it is the requirement this whole change stands on.

    A closed failure is the robot going blind with a person present, which is
    exactly the state the presence signal is least able to contradict. The
    assertion is against the SAME still scene test (1) reduced to one fire:
    with presence unreadable the count goes back to one per interval, which is
    RRRobot's behaviour (`sev_detector.py:552`).
    """
    now = [1000.0]
    persons = _Persons(raises=True)
    stage = _quiet_stage(tmp_path, persons, wall=lambda: now[0])
    c = _run_intervals(stage, now, intervals=10)
    assert c.skipped_lowmotion_absent == 0, "an unreadable signal must not gate"
    assert c.fires_lowmotion >= 10, f"{c.fires_lowmotion} low fires when blind"
    assert c.lowfire_failopen >= 10, c.lowfire_failopen
    assert stage.presence()["readable"] is False
    assert stage.presence()["why"] == LOWFIRE_FAILOPEN

    # And the same stage with NO presence signal at all -- `persons=None`,
    # which is every replay and every other test in this file -- behaves
    # identically. A stage that cannot ask is a stage that fires.
    now2 = [1000.0]
    blind = _quiet_stage(tmp_path, None, wall=lambda: now2[0])
    c2 = _run_intervals(blind, now2, intervals=10)
    assert c2.skipped_lowmotion_absent == 0
    assert c2.fires_lowmotion >= 10


def test_the_skipped_low_fire_counter_reaches_health_under_its_declared_key(tmp_path):
    """READ BACK OFF THE SURFACE, not off the writer's return value.

    task 34's `pcm_sec` against `pcm_seconds` and task 35's
    `present_duration_s` against `present_s` are what this test is made of: a
    reader whose key has no writer reports a null for ever and passes. Both
    surfaces are asserted -- `describe()["health"]`, which is what the stage
    calls health, and `describe()["counters"]`, which `tick.stage_counters`
    puts on every `tick_summary` row -- and both are addressed through the
    constant in `row_keys`, never through a string spelled here.
    """
    now = [1000.0]
    stage = _quiet_stage(tmp_path, _Persons(n=0), wall=lambda: now[0])
    _run_intervals(stage, now, intervals=10)

    described = stage.describe()
    health = described["health"]
    counters = described["counters"]

    # The writer must exist. A key absent from the surface is the failure this
    # test is for, and `.get(...) or 0` would hide it.
    assert SEV_SKIPPED_LOWMOTION_ABSENT in health, sorted(health)
    assert SEV_SKIPPED_LOWMOTION_ABSENT in counters, sorted(counters)
    assert SEV_LOWFIRE_FAILOPEN in health
    assert SEV_LOWFIRE_FAILOPEN in counters
    for key in SEV_PRESENCE_COUNTERS:
        assert key in health and key in counters, key

    assert health[SEV_SKIPPED_LOWMOTION_ABSENT] == 9
    assert counters[SEV_SKIPPED_LOWMOTION_ABSENT] == 9
    # `tick.stage_counters` takes SCALARS from `counters` and drops the rest,
    # so a counter that is not a number never reaches a `tick_summary` row.
    assert all(isinstance(counters[k], (int, float)) for k in SEV_PRESENCE_COUNTERS)

    # And the gate says what it is, where a reader of the running stage sees
    # it: the setting, its default, and the old app's behaviour.
    trigger = described["trigger"]
    assert trigger["lowfire_needs_presence"] is True
    assert trigger["lowfire_needs_presence_default"] is True
    assert trigger["lowfire_env"] == "PERCEPTION_SEV_LOWFIRE_PRESENCE"
    assert "regardless of presence" in trigger["lowfire_presence"]["old_app"]


def test_the_setting_off_restores_the_old_apps_behaviour(tmp_path):
    """The A/B cell, asserted rather than assumed.

    This is also the mutant test for the gate itself: with the switch off the
    empty-room run must produce EXACTLY what results 42 Part D measured -- one
    low fire per interval, nobody in the room -- so test (1)'s result cannot
    be an artefact of the harness's still scene.
    """
    now = [1000.0]
    stage = _quiet_stage(tmp_path, _Persons(n=0), wall=lambda: now[0],
                         lowfire_needs_presence=False)
    c = _run_intervals(stage, now, intervals=10)
    assert c.skipped_lowmotion_absent == 0
    assert c.fires_lowmotion >= 10, f"{c.fires_lowmotion} with the gate off"
    assert stage.describe()["trigger"]["lowfire_needs_presence"] is False


def test_an_empty_room_does_not_make_the_silence_watcher_scream(tmp_path):
    """THE INTERACTION, and it is the one a test had to find rather than a
    reader.

    `SILENT_AFTER_S` is three low-motion intervals and its premise, written
    into `_check_silence`'s own docstring, was that the low-motion trigger
    "fires every 25 s regardless of the world". The gate removes that floor,
    so without this change an empty room would write a `sev_silent` row every
    60 s all night about a stage working exactly as designed.
    """
    now = [1000.0]
    store = _Store()
    stage = _quiet_stage(tmp_path, _Persons(n=0), store=store,
                         wall=lambda: now[0])
    _run_intervals(stage, now, intervals=10)
    assert store.rows(SEV_SILENT) == [], "the gate made the heartbeat scream"

    # THE CONTROL, and it is what stops this from asserting "silence rows are
    # never written": a stage whose tick has STOPPED still faults, because the
    # skip stamp stops advancing with it.
    now[0] += 4 * SILENT_AFTER_S
    stage._check_silence(now[0])
    assert len(store.rows(SEV_SILENT)) == 1, "a dead tick must still fault"

    # THE SECOND CONTROL, and it is the one that stops the first from being an
    # artefact of a harness with no worker thread: the SAME stage, the same
    # absent describes, with a person in the room. Nothing is skipped, so
    # nothing resets the clock, and a producer that has stopped describing
    # while somebody is present faults exactly as it did before task 47.
    busy_now = [1000.0]
    busy_store = _Store()
    busy = _quiet_stage(tmp_path, _Persons(n=1), store=busy_store,
                        wall=lambda: busy_now[0])
    _run_intervals(busy, busy_now, intervals=10)
    assert busy.counters.skipped_lowmotion_absent == 0
    assert busy_store.rows(SEV_SILENT), (
        "an occupied room that describes nothing must still fault")


def test_the_gate_reads_the_real_persons_stage_and_not_only_a_double(tmp_path):
    """THE PRODUCTION SEAM, because every test above injects its own fake.

    CLAUDE.md, task 38's pre-flight: "the production entry point is run once
    against the target's shape, because every test injects its own fake and
    the production path is the only one never exercised". The object
    `tick.build_stages` hands `SevStage` is a `PersonsStage`, not `_Persons`
    -- so this test drives the real one, over the real `PeopleModel`, and the
    assertion is that the two answers move together.

    It is also the only test here that can see the CLOCK fault: the room
    model's `in_view` is measured on `PersonsStage.now`, the ONE monotonic
    reading the tick took, while the SEV tick counts in wall time. A gate that
    read a fresh `time.monotonic()` instead would call a person present or
    absent by an interval nobody took.
    """
    from perception.people import PeopleModel, PersonEntity, PersonsStage

    people = PeopleModel()
    persons = PersonsStage(_Faces(), people=people, clock=lambda: 500.0)
    persons._now = 500.0

    # Empty room: the real object's answer, and `room_now.n_present`'s.
    assert persons.n_present() == 0
    assert persons.snapshot(500.0)["n_present"] == 0

    stage = _quiet_stage(tmp_path, persons)
    assert stage._presence() == (0, PRESENCE_OCCUPANCY)

    # One entity, sighted now, inside the 4 s in-view grace.
    people.entities["k1"] = PersonEntity(key="k1", track_id="t1",
                                         first_seen=498.0, last_seen=500.0,
                                         identity="Ryan")
    assert persons.n_present() == 1
    assert persons.snapshot(500.0)["n_present"] == 1, (
        "the two accessors must return the SAME Occupancy value")
    assert stage._presence() == (1, PRESENCE_OCCUPANCY)

    # And out of it: the grace is `people.IN_VIEW_GRACE_S`, read from the
    # module rather than spelled here, so this test moves when it does.
    from perception.people import IN_VIEW_GRACE_S

    persons._now = 500.0 + IN_VIEW_GRACE_S + 0.1
    assert persons.n_present() == 0
    assert stage._presence() == (0, PRESENCE_OCCUPANCY)


def test_a_moving_person_fires_while_the_room_model_still_reads_empty(tmp_path):
    """THE CLAIM THE WHOLE DESIGN RESTS ON, and it was a comment until here.

    "The motion path is unaffected -- a moving person still fires it." That
    matters most in the case the gate is worst at: somebody has just walked in
    and `n_present` is STILL 0, because the room model wants
    `persons.MINT_FRAMES` 8 consistent hits inside `MINT_WINDOW_S` 5 s before
    it admits an entity at all. If the gate had been put on the trigger rather
    than on the low-motion branch, that person would be invisible for the
    seconds it takes presence to catch up -- and those are the seconds an
    arrival happens in.

    So: presence pinned at 0, a MOVING scene, and the motion branch must fire
    anyway -- and the fire must restart the low-motion interval, which is what
    "the first motion fire when someone returns resumes it" means.
    """
    now = [1000.0]
    persons = _Persons(n=0)
    frames = person_moves(n=40, step=16)
    faces = _Faces(cv2.cvtColor(cv2.resize(frames[0][1], (1920, 1080)),
                                cv2.COLOR_GRAY2BGR))
    stage = SevStage(faces, client=_Client(), store=_Store(), persons=persons,
                     start=False, yield_to_speech=False, wall=lambda: now[0],
                     keyframe_dir=str(tmp_path / "kf"))
    slot = type("S", (), {"frame": type("F", (), {"payload": b"\xff\xd8jpeg"})()})()
    # 20 s of wall clock, so the run outlives the restart's own first
    # low-motion clip and the `COOLDOWN_S` 6.0 s refractory behind it -- a
    # five-second run would assert nothing but the cooldown.
    for i in range(int(20 * 8)):
        gray = frames[i % len(frames)][1]
        faces._frame = cv2.cvtColor(cv2.resize(gray, (1920, 1080)),
                                    cv2.COLOR_GRAY2BGR)
        stage(slot)
        now[0] += 1.0 / 8.0
    assert stage.counters.fires_motion >= 1, (
        "a moving person did not fire the motion branch with n_present 0")
    # And the motion fire is what resumes the cadence: `_last_fire_at` moved,
    # so the low-motion interval is measured from it and not from the skip.
    assert stage._last_fire_at is not None
    assert stage._lowfire_due(stage._last_fire_at + LOWMOTION_INTERVAL_S) is True
    assert stage._lowfire_due(stage._last_fire_at + LOWMOTION_INTERVAL_S - 1) is False
