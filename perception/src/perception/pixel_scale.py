"""What a pixel is worth on this camera path -- and the two constants that had
to be re-derived because of it. Task 31 Part B.1.

`docs/rules/perception.md` marks every constant **carry**, **re-derive** or
**drop**. Two of the ones this slice touches are marked re-derive for the same
reason, so they are derived together, here, once:

    MIN_FACE_PIXELS   140 px bbox short side   rules 4, "Detection gates"
    MIN_BBOX_MOTION_PX  5.0 px centre range    rules 2, "MIN_BBOX_MOTION_PX"

Both are documented "at 2304x1296 source" (`presence.py:348`), and caveat 3 is
explicit about what that means:

    "**Two frame sizes.** `MIN_FACE_PIXELS` is documented 'at 2304x1296 source'
     ... the daemon's hardware JPEG branch serves 1920x1080 ... A 140 px floor
     means a different physical face size on each path."

**We decode 1920x1080.** `docs/rules/perception.md` section 10, "What the robot
serves": "hardware-encoded JPEG, 1920x1080, quality 65". Porting 140 unchanged
would silently raise the floor by 20 % -- the robot would stop seeing people
about 20 % nearer than the rule intends -- which is exactly the error the
re-derive mark exists to prevent.

--------------------------------------------------------------------------
THE DERIVATION
--------------------------------------------------------------------------

**Step 1: the two paths are the same field of view, so the conversion is a pure
resolution ratio.** The Pi runs ONE GStreamer graph: `libcamerasrc` at
2304x1296 (sensor mode `R2304x1296at30fps`, IMX708 wide, 2x2 binned, HFOV 98
degrees -- rules 10, "Sensor mode") into three appsinks, of which the 1920x1080
JPEG branch is one (`camera_pipeline.py:321-358`, quoted in
`docs/tasks/31-head-perception-slice-1.md`). 2304/1296 and 1920/1080 are both
exactly 16:9, so that branch is a **scale of the whole frame, not a crop**: the
same 98 degrees across fewer pixels.

    SCALE = 1920 / 2304 = 0.8333...

That is the entire conversion, and it is exact. It carries no assumption about
faces, lenses or distance. (The one thing that would break it is the Pi ever
cropping instead of scaling; `assert_same_field_of_view` below is the check --
a known object's pixel size must fall by exactly this ratio between paths.)

**Step 2: what it means physically**, which is what the brief asks to be stated
and which *does* carry an assumption. Using a pinhole intrinsic from the
documented 98 degree HFOV -- the same model the robot's own `look_at_image`
uses ("K from 98 deg HFOV", rules 12, "Head command"):

    f_x = (W / 2) / tan(HFOV / 2)
        = 960 / tan(49 deg) = 834.5 px   at 1920 wide
        = 1152 / tan(49 deg) = 1001.4 px at 2304 wide

A face whose real width is `Wf` metres at distance `d` covers `f_x * Wf / d`
pixels. Taking a SCRFD bbox short side to be about face width, `Wf = 0.16 m`:

    140.0 px at 2304 -> d = 1001.4 * 0.16 / 140.0   = 1.14 m
    116.7 px at 1920 -> d =  834.5 * 0.16 / 116.7   = 1.14 m   (the same face)

So the 140 px floor meant "a face no further than about 1.14 m", and 116.7 px
at 1920x1080 means the same thing. `Wf` is the only assumption and it moves the
distance proportionally (0.14 m -> 1.00 m, 0.18 m -> 1.29 m); it does NOT move
the derived pixel value, which is Step 1's ratio alone.

**Why the original does not hold here, in one line each:**

  * `MIN_FACE_PIXELS = 140` -- its stated reason is a *physical* one, "so two
    people standing back from the camera ... don't flicker in/out"
    (`presence.py:348-351`). A physical reason expressed in pixels is only
    valid at the resolution it was measured on. Ours is 0.8333x of that.
  * `MIN_BBOX_MOTION_PX = 5.0` -- "picture frames and other static YuNet
    hallucinations never cross this bar" (`presence.py:1146-1150`). Same form:
    a bar on how far a real head drifts in the *world*, written in pixels of a
    2304-wide frame.

**What did NOT need a time correction.** `MIN_BBOX_MOTION_PX` is the range of
the bbox centre over the identity voting window, which rules 2 carries as
`WINDOW_SECONDS = 10.0` (a duration, not a frame count -- rules 3 says the same
of the attention window, "carry as seconds"). A range over a fixed wall-clock
window is a physical quantity; our 8 Hz tick against RRRobot's 4 Hz changes
only the sample count, and 8 Hz clears the ">= 4 samples" requirement sooner,
not later. So the pull rate does not enter the derivation.

**Where the gates are applied, and why it matters.** Both numbers are in
**decoded-frame pixels (1920x1080)**, never in network-input pixels. The
detector runs letterboxed at either 1920x1088 or 960x544
(`detect_faces.py`), so a gate applied in network space would silently halve
on the 960 path and the two resolutions would admit different people. Detections
are mapped back to decoded-frame coordinates before any gate is evaluated.
`tests/rules/test_perception_faces.py::test_the_bbox_floor_is_the_same_at_both_input_sizes`
pins that.
"""

from __future__ import annotations

import math

# ---------------------------------------------------------------- the paths

#: The sensor mode every branch of the Pi's graph comes from. Rules 10,
#: "Sensor mode": `R2304x1296at30fps`, IMX708 wide, 2x2 binned, HFOV 98 deg.
SOURCE_W, SOURCE_H = 2304, 1296

#: What we actually decode. Rules 10, "What the robot serves": the daemon's
#: `v4l2video31jpegenc` tee branch, 1920x1080 quality 65.
DECODED_W, DECODED_H = 1920, 1080

#: Rules 10, "Sensor mode" (`spatial.py:34-38`); the same figure the body's
#: `look_at_image` builds its K from (rules 12, "Head command").
HFOV_DEG = 98.0

#: Step 1. Exact, because both paths are 16:9 views of the same 98 degrees.
SCALE_2304_TO_1920 = DECODED_W / SOURCE_W  # 0.8333...

#: The assumed real width of a face inside a SCRFD bbox, for the *physical*
#: reading only. Nothing in the code depends on it; it exists so the results
#: file can say what the floor means in metres and so the assumption is one
#: named number rather than a sentence in a report.
ASSUMED_FACE_WIDTH_M = 0.16


def focal_px(width_px: int = DECODED_W, hfov_deg: float = HFOV_DEG) -> float:
    """Pinhole f_x for a frame this wide. See the module docstring, Step 2."""
    return (width_px / 2.0) / math.tan(math.radians(hfov_deg) / 2.0)


def face_px_at(distance_m: float, *, width_px: int = DECODED_W,
               face_width_m: float = ASSUMED_FACE_WIDTH_M) -> float:
    """How many pixels wide a face is at this distance, on this frame width."""
    return focal_px(width_px) * face_width_m / distance_m


def distance_for_face_px(face_px: float, *, width_px: int = DECODED_W,
                         face_width_m: float = ASSUMED_FACE_WIDTH_M) -> float:
    """The inverse: what distance a face of this pixel width sits at."""
    return focal_px(width_px) * face_width_m / face_px


def lateral_m_for_px(px: float, distance_m: float, *, width_px: int = DECODED_W) -> float:
    """How far something at `distance_m` moved in the world, given `px` of
    lateral image movement. The inverse of `face_px_at`, for a displacement
    rather than a size."""
    return distance_m * px / focal_px(width_px)


def rescale_px(value_px: float, *, from_w: int = SOURCE_W, to_w: int = DECODED_W) -> float:
    """Step 1, as a function. A pixel length carried between two scalings of
    one field of view is multiplied by the width ratio and by nothing else."""
    return value_px * (to_w / from_w)


def assert_same_field_of_view(src_wh: tuple[int, int] = (SOURCE_W, SOURCE_H),
                              dst_wh: tuple[int, int] = (DECODED_W, DECODED_H),
                              *, tol: float = 1e-3) -> None:
    """The one premise Step 1 rests on: same aspect ratio => scale, not crop.

    Raises if the two paths are not the same view. If a future Pi patch ever
    crops to 1920x1080 out of the 2304x1296 frame instead of scaling it, the
    aspect stays 16:9 and this check passes -- so the *field* check is the
    ratio of a known object's pixel size across the two paths, which is
    `SCALE_2304_TO_1920` under a scale and `1.0` under a crop. That measurement
    belongs in the results file, not in an assert; this guards the cheap half.
    """
    src_aspect = src_wh[0] / src_wh[1]
    dst_aspect = dst_wh[0] / dst_wh[1]
    if abs(src_aspect - dst_aspect) > tol:
        raise ValueError(
            f"the 1920x1080 branch is not the same view as {src_wh}: aspect "
            f"{dst_aspect:.4f} vs {src_aspect:.4f}. The pixel re-derivations in "
            "perception.pixel_scale assume a scale of the whole frame, and a "
            "crop invalidates them -- re-derive against the real field of view."
        )


assert_same_field_of_view()


# ------------------------------------------------------- the two re-derived

#: RRRobot's value, kept only so the derivation is legible and testable.
#: rules 4, "Detection gates": bbox short side `>= 140 px`, port note
#: "re-derive the pixel floor per input resolution".
MIN_FACE_PIXELS_AT_2304 = 140.0

#: RE-DERIVED, not ported. 140 * (1920/2304) = 116.666..., in decoded-frame
#: pixels. The same physical face -- about 0.16 m wide at 1.14 m -- as the
#: original meant at 2304x1296.
MIN_FACE_PIXELS = rescale_px(MIN_FACE_PIXELS_AT_2304)

#: RRRobot's value. rules 2, "`MIN_BBOX_MOTION_PX`": `5.0` px range of the bbox
#: centre over the window, `>= 4` samples, once set stays set; port note
#: "re-derive: pixel value is tied to the 2304-wide frame".
MIN_BBOX_MOTION_PX_AT_2304 = 5.0

#: RE-DERIVED. 5.0 * (1920/2304) = 4.1666..., in decoded-frame pixels. At the
#: floor distance above that is about 5.7 mm of real lateral head movement over
#: the 10 s voting window -- unchanged from what 5.0 px meant at 2304.
#:
#: THE PREMISE THIS INHERITS, AND WHO OWNS IT. The bar only separates a real
#: head from a picture of one while the CAMERA is still: if the head moves, the
#: whole frame moves and everything clears the bar. RRRobot handled that with a
#: sparse-LK camera-motion estimate (rules 4, "Camera-motion compensation",
#: port note "re-derive: the plan's head pose comes from the body"), and that
#: re-derivation is **Part B.2's**, not this one's. The failure mode is safe in
#: the meantime -- an uncompensated pan validates motion that is really the
#: camera's, which admits a track rather than dropping one -- but it is a
#: premise, and it is recorded here rather than left implicit.
MIN_BBOX_MOTION_PX = rescale_px(MIN_BBOX_MOTION_PX_AT_2304)

#: rules 2, same row: "needs `>= 4` samples; once set stays set". Carried --
#: it is a count of observations, not a pixel length.
MIN_BBOX_MOTION_SAMPLES = 4


def _floor_distance_lateral_m() -> float:
    """`MIN_BBOX_MOTION_PX` in metres, at the distance the floor admits."""
    return lateral_m_for_px(MIN_BBOX_MOTION_PX, distance_for_face_px(MIN_FACE_PIXELS))


def derivation_record() -> dict[str, object]:
    """The three things the brief asks of every re-derive, as data.

    "record *the number it was derived from*, *the new number*, and *why the
    original does not hold here*" -- so the results file and the ledger quote
    one source, and a reader can check the arithmetic without reading prose.
    """
    return {
        "source_frame": [SOURCE_W, SOURCE_H],
        "decoded_frame": [DECODED_W, DECODED_H],
        "hfov_deg": HFOV_DEG,
        "scale": round(SCALE_2304_TO_1920, 6),
        "focal_px_decoded": round(focal_px(), 2),
        "assumed_face_width_m": ASSUMED_FACE_WIDTH_M,
        "constants": [
            {
                "name": "MIN_FACE_PIXELS",
                "rules_row": 'section 4, "Detection gates" (presence.py:347)',
                "port_note": "re-derive the pixel floor per input resolution",
                "was": MIN_FACE_PIXELS_AT_2304,
                "was_at": "2304x1296",
                "now": round(MIN_FACE_PIXELS, 3),
                "now_at": "1920x1080 decoded frame",
                "why": (
                    "the reason recorded for 140 is physical -- 'so two people "
                    "standing back from the camera don't flicker in/out' "
                    "(presence.py:348-351) -- and we decode 0.8333x the width "
                    "the measurement was made on, same 98 deg field, same 16:9"
                ),
                "means": (
                    f"a {ASSUMED_FACE_WIDTH_M} m face at "
                    f"{distance_for_face_px(MIN_FACE_PIXELS):.2f} m"
                ),
            },
            {
                "name": "MIN_BBOX_MOTION_PX",
                "rules_row": 'section 2, "MIN_BBOX_MOTION_PX" (presence.py:421)',
                "port_note": "re-derive: pixel value is tied to the 2304-wide frame",
                "was": MIN_BBOX_MOTION_PX_AT_2304,
                "was_at": "2304x1296",
                "now": round(MIN_BBOX_MOTION_PX, 3),
                "now_at": "1920x1080 decoded frame",
                "why": (
                    "same form: a bar on real head drift written in pixels of a "
                    "2304-wide frame. The window is carried in SECONDS (rules 2, "
                    "WINDOW_SECONDS 10.0), so the 8 Hz tick needs no time term"
                ),
                "means": (
                    f"about {1000 * _floor_distance_lateral_m():.1f} mm of lateral "
                    "head movement over the 10 s window, at the floor distance"
                ),
            },
        ],
    }


__all__ = [
    "ASSUMED_FACE_WIDTH_M", "DECODED_H", "DECODED_W", "HFOV_DEG",
    "MIN_BBOX_MOTION_PX", "MIN_BBOX_MOTION_PX_AT_2304", "MIN_BBOX_MOTION_SAMPLES",
    "MIN_FACE_PIXELS", "MIN_FACE_PIXELS_AT_2304", "SCALE_2304_TO_1920", "lateral_m_for_px",
    "SOURCE_H", "SOURCE_W", "assert_same_field_of_view", "derivation_record",
    "distance_for_face_px", "face_px_at", "focal_px", "rescale_px",
]
