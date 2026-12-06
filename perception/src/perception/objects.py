"""Objects as a tick stage: the detector, the object half of the room model,
and the `entities` rows with bearings. Task 31 Part D.

WHAT THE BRIEF ASKS. `docs/tasks/31-head-perception-slice-1.md`, Part D:
"objects from the head camera (YOLO-World or the model the rules file names)
into `entities` with bearings".

THE MODEL AND THE CADENCE ARE BOTH THE RULES FILE'S, QUOTED AT THEIR
CONSTANTS -- the detector's row is `detect_objects`' docstring (section 11),
and the rate is section 10, "Worker cadences":

    object detector `1.0` fps, gated on a person seen within `300 s`; pose
    `4` fps ceiling ...; depth demand-driven, `>= 2.0 s` apart
    (`presence.py:126-136`; `config.py:108-110`, `170`)

1.0 fps is CARRIED. The person gate is implemented and **off by default**, with
its constant kept; see `PERSON_GATE_S`.

THE PERSISTENCE RULES ARE ALREADY DERIVED AND ARE NOT RE-DECIDED HERE.
`persistence.py` carried every object number in Part B.2 and said, at the top of
its object half: "Nothing detects an object this slice (that is Part D); these
are here so the numbers have a home." This is that home being used --
`OBJECT_SIGHTING_BOOST` 0.25, `OBJECT_ADMIT_TH` 0.35, `OBJECT_FORGET_TH` 0.10,
`OBJECT_TTL_S` 60 s (re-derived from 300 in B.2.3: the raise's recorded reason
is "the robot is stationary", which the hexapod is not),
`OBJECT_BOOST_ONCE_PER_FRAME`, `OBJECT_MATCH_IOU` 0.25 and `OBJECT_MATCH_GRID`
4. Not one of them is chosen again in this file.

TASK 36 PART C.1 CHANGED TWO OF THOSE SENTENCES AND NOTHING ELSE.

  * **`OBJECT_MATCH_GRID` is no longer read.** The 4x4 grid cell was a pan
    tolerance with hard edges -- 480 px, a fifth of the field of view, merging
    two real objects a quarter of the frame apart and forking one object whose
    centre drifted over a boundary. It is replaced by a MEASURED bearing and
    size tolerance, `OBJECT_MATCH_BEARING_DEG` 1.236 deg and
    `OBJECT_MATCH_SIZE_RATIO` 1.774, derived in `persistence.py` from the
    detector's own box jitter on both recorded sequences
    (`bench/36/gx10-1/object_jitter.py`, `derive_tolerance.py`,
    `tolerance.json`). rules 1's IoU clause is kept verbatim beside it.
  * **The model is rehydrated from `entities` at startup** (`_rehydrate_once`).
    Association across ticks is worth nothing if the model starts empty at
    every restart, which is how one shelf became 64 rows: `_mint` counts from
    1 in each process, so a restart re-minted the room and `obj:shelf:1` meant
    a different shelf every day.

TASK 151 CLOSED THAT SEAM FOR THE MATCHER, AND ONLY WHILE A POSE IS REPORTED.
The paragraph that stood here said "there is no head-pose frame, so a head pan
is indistinguishable from an object moving: beyond the tolerance, 'the same
shelf, from a head that turned' and 'another shelf' are one input". A pose feed
exists now (task 38 E.2's `body_pose.PoseReader`, 689,176 `body.pose` ledger
rows on gx10-1), and that sentence was the live fault rather than a limitation:
with the head following a face, a stored CAMERA-FRAME bearing exceeded the
matcher's own 1.236 deg tolerance in a **median 2.54 s** and 90.2% of stores
were stale before the 22.8 s forget horizon, so the room was re-minted at
**12.34 new keys per 1,000 detections against 1.63 with the head still -- same
code, same room, 7.6x** (results 151 section M). `ObjectModel._match` now
compares the BODY-FRAME angle, each side formed with the pose that belongs to
it; the derivation, the trap and the no-pose arm are in its docstring.

WHAT STILL CANNOT BE DONE HERE. Two things, and neither is the pan any more:

  * **With no pose reported the pan is still one input with an object moving**,
    and the matcher says so by comparing in the camera frame rather than
    pretending a pose of zero. That is most runs before a body reports, and the
    rows it produces are bounded as they always were -- the shelf is re-found
    when the head comes back (`_rehydrate_once`), and they are not served as
    directions (`ObjectModel.located`, and the route's own forget rule).
  * **The base cannot move.** Every angle here, camera or body, is measured
    from the ROBOT; `body_yaw_deg` survives a head turn and not a step.
    `OBJECT_TTL_S`' own comment is where that lands, and it is why 60 s stays
    60 s: see `persistence.py`. `Viewpoints`' seam is FILLED (task 38 E.2)
    and `object.leave` closes through it.

`object.leave` DOES FIRE, AND THE PARAGRAPH THAT STOOD HERE SAYING IT COULD NOT
WAS TRUE BEFORE TASK 38 E.2 AND FALSE AFTER IT (corrected 274 step 6).
`persistence.object_should_leave` needs `head_positions_since_seen >= 2`, and
`ObjectModel.bump_viewpoint` is the call that moves that counter off 0 --
driven by `body_pose.HeadPoseMotion._maybe_bump` off a real head-pose delta.
So an admitted object IS declared gone once the head has moved twice without
seeing it. The other half of the same rules row still has no viewpoint clause:
"never-admitted entities below 0.10 drop silently" (`room_model.py:59-60`).

THE BEARING IS RE-USED, NOT RE-DERIVED. `room.bearing_rad` and
`pixel_scale.focal_px`: `f_x = (W/2) / tan(HFOV/2) = 960 / tan(49 deg) =
834.52 px` on the decoded 1920x1080 frame at the documented 98 deg HFOV, and
`theta = atan((cx - W/2) / f_x)`, +right, 0 on the optical axis. It is a bearing
in the camera's own optical frame (`room.IDENTITY_TF` = `head_camera`) because
nothing on this slice knows where the head was pointing -- the same statement,
for the same hardware reason, that Part B.3 made about people.

NO SECOND FRAME COPY. The stage reads the host BGR array `FaceStage` already
built for `detect` (`faces_stage.as_bgr`, the device-to-host copy Part B.1
measured and recorded). If the face stage did not produce one -- a stale tick, a
detector that did not build -- this stage does nothing, because there is nothing
new to look at.

WHAT REACHES THE STORE, AND WHAT THE ACL LETS THROUGH.
`brain/src/brain/store/acl.py`, `PERCEPTION`: `entities` takes any key with
`kind` in `{person, object}` and the columns `{kind, label, x, y, z, yaw,
frame, last_seen, confidence, source}`. So an object row carries its class in
`label`, its persistence in `confidence` (rules 13: "`entities` kind `object`,
`confidence` = persistence"), its bearing in `yaw`, `head_camera` in `frame`,
and nothing else. The score, the bbox, the sighting count and the grid cell are
NOT columns the ACL admits and are not written -- they stay in memory and on the
`object.enter` ledger row. `x`/`y`/`z` are never written, for `IDENTITY_TF`'s
reason: `blocks.py:282-305` reads them as metres in the map frame.
"""

from __future__ import annotations

import contextlib
import dataclasses
import logging
import math
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from .body_pose import SOURCE_SENT, FramePose
from .detect_objects import DEFAULT_IMGSZ, ObjectDetection, ObjectDetector, normalise
from .gaze import frame_instant
from .ingest_head import FrameSlot
from .persistence import (
    OBJECT_ADMIT_TH,
    OBJECT_BOOST_ONCE_PER_FRAME,
    OBJECT_FORGET_TH,
    OBJECT_MATCH_BEARING_DEG,
    OBJECT_MATCH_BEARING_RAD,
    OBJECT_MATCH_GRID,
    OBJECT_MATCH_IOU,
    OBJECT_MATCH_SIZE_RATIO,
    OBJECT_TTL_S,
    decay,
    object_is_located,
    object_should_leave,
    sight_object,
)
from .pixel_scale import DECODED_H, DECODED_W, HFOV_DEG, focal_px
from .room import (
    BODY_FRAME,
    ENTITY_SOURCE,
    HEARTBEAT_S,
    IDENTITY_TF,
    _iso,
    bearing_rad,
)
from .row_keys import (
    OBJECT_ENTER,
    OBJECT_LEAVE,
    OBJECT_NAMES_STATE_KEY,
    OBJECT_RE_MINT,
    OBJECT_RENAME,
    OBJECTS_REHYDRATED,
    STAGE_BLIND,
)
from .thing_crops import BEARING_BIN_DEG, Thing
from .vocabulary import (
    MAX_LOOK_OBJECTS,
    SLOT_SHARES,
    TRIAL,
    NameJudge,
    TierBook,
    VocabularyWorker,
    clean_name,
    cosine,
    exchange,
)
from .vocabulary import POLL_S as VOCAB_POLL_S

log = logging.getLogger(__name__)

#: BRIEF 414 (4): a gap between two sightings at least this long is written as
#: one `stage.blind` row. Five minutes: 419's spans already join a gap under
#: 15 minutes, so a shorter row would bridge nothing, and the 11-08 gap the
#: brief names (15:02 to 16:28Z, ~1 detection per 600 runs in the dark) is far
#: above it. A seed, recorded as one.
STAGE_BLIND_MIN_S = 300.0
#: The `state` row that carries the open interval across a restart (the ACL
#: allows `perception.` keys), written at most this often.
BLIND_STATE_KEY = "perception.objects.blind"
BLIND_PERSIST_S = 60.0

#: rules 10, "Worker cadences": "object detector `1.0` fps". CARRY.
OBJECT_FPS = 1.0

#: rules 10, same row: "gated on a person seen within `300 s`". The constant is
#: carried; the gate is **off by default on this slice** and the reason is a
#: measurement, not a preference. RRRobot's gate exists because its object
#: detector is ONNX Runtime on a Mac CPU beside a 4 Hz face loop, and an empty
#: room is the case it cannot afford. Here the detector is TensorRT on the
#: GB10 and its measured cost is on the cell in the results file; gating it on
#: a person would also mean the room model knows nothing about a room until
#: somebody walks into it, which is the opposite of what "the shoe by the door"
#: is for (REWRITE-PLAN 6.4). Set `ObjectsStage(person_gate_s=300.0)` to carry
#: it verbatim.
PERSON_GATE_S = 300.0

#: rules 11, "Object detector", by way of the sidecar: the detector's own
#: input size, used only for the describe row.
DEFAULT_INPUT = DEFAULT_IMGSZ

#: `entities.kind` for these rows (`store.md`; ACL `kinds={person, object}`).
ENTITY_KIND = "object"

#: The key prefix. `room.py` keys people `id:<name>` / `anon:<pid>` /
#: `tr:<track_id>` (rules 5); objects get their own prefix so one table's keys
#: say which writer minted them and a class name can never collide with a
#: person's name.
KEY_PREFIX = "obj"

#: `store.md`: "`writer` is the process or module name". rules 1 opens with
#: "Two writers: the tick loop for people, the object worker for objects", so
#: the two are two names on the row and not one.
OBJECT_WRITER = "perception.objects"

#: THE WRITE CADENCE, AND IT IS B.3'S DECISION RE-USED RATHER THAN A NEW ONE.
#: An object's `confidence` IS its persistence, which decays on every tick, so a
#: row keyed on "has anything changed" would write at the full pull rate for as
#: long as the object is remembered -- 8 writes a second per object into a live
#: brain, each firing the markdown view hook. That is precisely the fault
#: `RoomStage._signature_of` is written against ("a bearing and an age move on
#: EVERY tick"), and the first Part D cell reproduced it: `obj:shelf:1` was
#: written at 0.4748, 0.4728, 0.4712 on three consecutive ticks. So the same
#: rule applies here: a row is written when something a CONSUMER DECIDES ON
#: changes -- the label, the bearing bucket, admission -- and otherwise at
#: `RoomStage`'s own 5 s heartbeat, which is what carries the decayed
#: confidence.
ENTITY_HEARTBEAT_S = HEARTBEAT_S

# =========================================================================
# BRIEF 702b PART B: AN OBJECT IS A THING IN A PLACE, NOT A LABEL
# =========================================================================
#
# With the list changing under it (part A's three tiers), a label is no longer
# an identity. So:
#
# * (a) THE MATCHER FINDS A THING BY ITS PLACE. A detection with no match of
#   its own label lands on an entity of ANOTHER label when it is the same
#   thing in the same place: the bearing-and-size clause (the body-frame angle
#   within `OBJECT_MATCH_BEARING_DEG`, the width within
#   `OBJECT_MATCH_SIZE_RATIO`, both MEASURED for task 36) AND the box's IoU
#   at `RENAME_IOU` -- 702's own flip definition ("a box whose best IoU >=
#   0.5 match on the next tick carries the other name"; BRIEF 702e removed
#   it from the vocabulary, where it joined NAMES, and it stays here, where
#   it is about one thing)
#   -- which is waived only when the head has moved between the two sightings
#   (the camera boxes are then in two frames and the body angle is the only
#   comparison). A rehydrated row, which has no width, is never renamed until
#   it is seen once under its own name. The label is an ATTRIBUTE with its
#   history (`ObjectEntity.names`, sightings under each; `renames`), the
#   leader is the label, and a name overtakes only by out-counting it -- or at
#   once when the old name is an alias of the new one (`resolve_label`, the
#   book's table). BRIEF 702e (3): the detector and the look disagreeing at a
#   place is about that one thing, never the vocabulary. BRIEF 702f (4) and
#   its revision (C): ONE WEIGHT TABLE, NOT THE LOOK'S LAST WORD (702e's "the
#   look's latest name wins" renamed things 365 times in its first live hour,
#   model_airplane -> spaceship_model 71 times): the look's namings
#   (`LOOK_WEIGHT`) and the detector's sightings (`DETECT_WEIGHT`) add
#   decaying weight to a name on the thing, the label is the heaviest name
#   and moves only when another passes it by `RENAME_MARGIN`; of two names
#   related by kind (the book's relations) the more specific is kept; the
#   other names stay on the thing as `also_called`. 702b's out-count rename
#   is gone into the table. A rename writes one `object.rename` row and mints NOTHING;
#   the key keeps the name it was minted under, as identity and never as label
#   (`obj:<first name>:<n>`, the format every existing row already carries).
#   Two boxes of two names on one frame at `SAME_FRAME_IOU` (BRIEF 702e:
#   0.9, was `RENAME_IOU`) are one thing named twice: the second is a vote
#   for the first's entity, never a key. And a box never lands on another
#   name's thing while that thing's own name is on the same frame.
# * (b) A MISS COUNTS ONLY WHEN IT WAS LOOKED FOR (`ObjectModel.looked_for`,
#   set by the stage): an entity decays, and its viewpoint counter moves, only
#   on ticks when its name (its label, an alias of it, or any name in its
#   history) was on the detector's list AND its place was in view (its body
#   angle inside the camera's half field, `VIEW_HALF_FOV_DEG`, of the head's
#   last read yaw). No pose, either side, is the old arm: in view. No list (a
#   baked detector, no detector) is the old arm: looked for.
# * (c) NEW MEANS A NEW THING: `ObjectEntity.thing_new` is what `room_now`
#   says of each object -- minted at a place where no admitted thing was known
#   (`_dropped`, the admitted things this process let go), never renamed, and
#   its name not a TRIAL name (the stage asks the book). The brain's
#   curiosity reads it (`brain/social/moment.py:interesting_view`).
RENAME_IOU = 0.5
#: BRIEF 702e: two boxes of two names on ONE frame are one thing named twice
#: only when they coincide. In 702b's 133 frames (`bench/702b/raw/per-frame-
#: tpe40.json`, every pair of different names at score >= 0.35 in one frame),
#: the overlaps of two things ran to 0.5 (89 pairs; glasses/headphones,
#: desk/keyboard, bottle/model rocket), lamp/lamp shade sat at 0.6-0.7, and
#: one thing named twice clustered at or above 0.9 (29 pairs, 25 of them the
#: rocket called "toy airplane"); 0.5 to 0.9 held two pairs. At 0.5 a cup in
#: front of a bottle was a vote for the bottle, and enough of them renamed it.
SAME_FRAME_IOU = 0.9
#: BRIEF 768: how long a never-admitted key is kept for its place after the
#: decay drops it, and how many are kept. One TTL: past it a box there is a
#: first sighting again.
TENTATIVE_KEEP_S = 60.0
TENTATIVE_KEEP = 256
#: The camera's half field: an object's place is in view within it.
VIEW_HALF_FOV_DEG = HFOV_DEG / 2.0
#: How old the head pose read on the detect path may be and still say where
#: the head is looking: two detector periods. Older, and in-view is unknown,
#: which is the old arm (the object is charged).
VIEW_POSE_MAX_S = 2.0
#: How many let-go admitted things the model remembers the places of. BRIEF
#: 830: one restart's whole rehydration (`OBJECT_REHYDRATE_LIMIT`, 1000), which
#: the first two viewpoints let go in one tick newest first -- at 256 the cap
#: kept the OLDEST quarter of them and the room's newest things were forgotten
#: as places.
DROPPED_PLACES = 1000
#: BRIEF 830: A THING SEEN AGAIN IN ITS PLACE IS THE ROW IT WAS. The place is
#: the bin `thing_crops` already names a fixture by (`BEARING_BIN_DEG`, 10 deg
#: of body-frame bearing), held as a tolerance of half a bin around the thing
#: itself so it has no edge to fork on. Live, 12-04 13:56Z to 12-05 23:13Z
#: (`object.re_mint` rows joined to the `entities` rows they became): of the
#: five largest labels' new rows, 2,021 of 3,048 were minted while a thing of
#: the same name was HELD, last seen under 10 s before, refused as `far` by the
#: 1.236 deg tracking clause -- 1,416 of them within 5 deg. The 1.236 deg
#: clause is frame-to-frame jitter (task 36) and stays the matcher's; this is
#: the second question, asked only when it refuses and before any mint. 151's
#: own reading of a static store's body-frame angle, a median 4.78 deg over
#: 300 s, sits inside it.
PLACE_DEG = BEARING_BIN_DEG / 2.0
#: The history of names is carried across a restart in one `state` row,
#: written at most this often, for at most this many things (the newest).
NAMES_PERSIST_S = 60.0
NAMES_KEEP = 1000
#: Renames kept per thing.
RENAMES_KEEP = 20
#: BRIEF 702f (4) and its revision (C): ONE WEIGHT TABLE FOR A THING'S LABEL.
#: Each naming of a thing by the look adds `LOOK_WEIGHT` to that name on that
#: thing (`ObjectModel.look`), each detector sighting under a name adds
#: `DETECT_WEIGHT` (`ObjectModel._vote`, the same-frame twin included), and
#: every weight halves every `WEIGHT_HALF_LIFE_S`. The label is the heaviest
#: name and changes only when another name's weight passes the label's by
#: `RENAME_MARGIN`. No count, cap or timer beyond the decay; 702b's out-count
#: rename is gone into this table.
#:
#: THE NUMBERS. The margin is ONE look naming: a look that alternates two
#: names for one thing leaves them within 1/(1+d) < 1 of each other (d the
#: decay between two looks), so it never renames; a detector that alternates
#: two names (the arm cluster: lamp_arm / monitor_arm) leaves them within one
#: sighting's weight. The half-life is ten minutes: 702e's first live hour had
#: 23 looks (one every ~2.6 min), so about four namings make a half-life, and
#: a name the look stopped giving is outweighed by a steady new one in about
#: five looks. The detector's weight is a hundredth of a look's: that hour's
#: detector made ~37,600 detections, ~10 a second over the twenty-odd things
#: in view, ~0.4 a second each, which holds a name steady near 0.01 x 0.4 x
#: 866 s = 3.5 (866 s = the half-life / ln 2), below a name the look gives
#: every 2.6 min (steady 6.1); the detector alone moves a label only by
#: calling a thing by another name for about 1.5 half-lives (15 min).
LOOK_WEIGHT = 1.0
DETECT_WEIGHT = 0.01
WEIGHT_HALF_LIFE_S = 600.0
RENAME_MARGIN = 1.0
#: BRIEF 702f revision (B)(ii): a name counts as ON a thing, for "two related
#: names on one thing keep the more specific", once its weight reaches this:
#: five detector sightings within a half-life, or one look naming. A stray box
#: is not a name the thing carries.
PRESENT_WEIGHT = 0.05

#: The bearing bucket the signature uses. `room_renderer`'s off-camera recall
#: speaks in 15/50/105/165-degree buckets (rules 9), so a bearing change below a
#: degree cannot change any sentence a consumer produces. One degree in radians.
BEARING_EPS_RAD = 0.0175


def _epoch(value: Any) -> float | None:
    """An ISO stamp from `entities.last_seen` back to epoch seconds.

    Local rather than imported from `persons_store` (which has one, `parse_iso`)
    so this stage keeps the dependency it had: the objects half of the room
    model does not need the anonymous ledger's module to read a timestamp.
    """
    if not isinstance(value, str) or not value:
        return None
    try:
        import datetime as _dt
        return _dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def grid_cell(bbox: tuple[float, float, float, float], frame_wh: tuple[int, int],
              n: int = OBJECT_MATCH_GRID) -> tuple[int, int]:
    """Which cell of the `n x n` grid the box's centre falls in. rules 1."""
    w, h = frame_wh
    cx = (bbox[0] + bbox[2]) / 2.0
    cy = (bbox[1] + bbox[3]) / 2.0
    col = min(n - 1, max(0, int(cx / max(1.0, w / n))))
    row = min(n - 1, max(0, int(cy / max(1.0, h / n))))
    return (row, col)


def iou(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    return inter / max(1e-9, area_a + area_b - inter)


def bearing_and_width(bbox: tuple[float, float, float, float],
                      frame_w: float) -> tuple[float, float]:
    """The two quantities the association rule is written in: the bearing of
    the box centre and the ANGULAR width of the box, both in radians.

    Angular and not pixel width because the bearing formula is an `atan`: the
    same 100 px box subtends 6.85 deg on the optical axis and 3.9 deg at the
    edge of the 98 deg field, and a size clause in pixels would call one object
    two as it crossed the frame.
    """
    x1, _, x2, _ = bbox
    left, right = bearing_rad(x1, frame_w), bearing_rad(x2, frame_w)
    return bearing_rad((x1 + x2) / 2.0, frame_w), max(0.0, right - left)


def elevation_deg(bbox: tuple[float, float, float, float],
                  frame_w: float) -> float:
    """BRIEF 830b: the box centre's elevation, degrees, +DOWN, 0 on the
    optical axis -- `bearing_rad`'s pinhole on the other axis, square pixels
    (`f_y = f_x`, `pixel_scale.focal_px` at this width) and the decoded
    frame's 16:9 aspect for its height.

    THE CAMERA FRAME: a head that pitched between two sightings moves this by
    its pitch, so `_in_place` compares it only with each side's head pitch
    added (830c), and not at all when either side has none."""
    w = float(frame_w) if frame_w and frame_w > 0 else float(DECODED_W)
    h = w * DECODED_H / DECODED_W
    cy = (bbox[1] + bbox[3]) / 2.0
    return math.degrees(math.atan((cy - h / 2.0) / focal_px(int(round(w)))))


def body_frame_yaw_deg(head_yaw_deg: float | None,
                       camera_bearing_rad: float) -> float | None:
    """A camera-frame bearing THROUGH the head pose: degrees, positive LEFT,
    `room.BODY_FRAME`. The quantity written as `body_yaw_deg`.

    ONE SPELLING, WHICH IS THE POINT OF THE FUNCTION. `entity_rows` and
    `_match` are two consumers of one geometry, and `entity_rows`' own comment
    already says why that may not be typed twice: "two spellings of one
    geometry is how an axis ended up mirrored in one place only". `bearing_rad`
    is positive RIGHT and contract 3.5's `yaw_deg` is positive LEFT, so the
    body-frame angle is `head_yaw - bearing` -- the same subtraction as
    `room.py:1079-1080` and `gaze.head_frame_target`, which a test asserts
    equal on one input.

    **`None` IN IS `None` OUT, AND THAT IS NOT A CONVENIENCE.** With no pose
    the compensated angle DOES NOT EXIST; it is not zero.
    `brain/row_keys.py:998-1000`: a consumer "must be able to tell 'the head was
    at zero' from 'nobody told me where the head was'". Substituting 0.0 here
    would turn the second into the first and compare a body-frame angle against
    a camera-frame one, which is the fault task 151 exists to remove.
    """
    if head_yaw_deg is None:
        return None
    return float(head_yaw_deg) - math.degrees(camera_bearing_rad)


def head_pitch_down_deg(head: Any) -> float | None:
    """BRIEF 832: the head pitch of a pose, in `elevation_deg`'s sense
    (degrees, positive DOWN), or None when the pose has no pitch.

    `head` is the `body_pose.FramePose` the yaw beside it came from -- the
    SAME reading, so the pitch is the measured head's forward kinematics
    interpolated to the instant its yaw was (or the sent pose's, marked
    `source` `sent`, as the yaw is). Contract 3.5's `pitch_deg` is positive
    UP, so the sign is turned here and only here. A pose with no pitch (or
    a non-finite one) is None, never 0.0: `_in_place` then compares azimuth
    alone, as with no pose. The pose row carries no roll (the body decomposes
    yaw and pitch only, `body.motion.headframe.head_angles_from_matrix`), so
    there is none to carry."""
    pitch = None if head is None else getattr(head, "pitch_deg", None)
    if pitch is None or isinstance(pitch, bool):
        return None
    try:
        down = -float(pitch)
    except (TypeError, ValueError):
        return None
    return down if math.isfinite(down) else None


@dataclass
class ObjectEntity:
    """One remembered object. rules 13, "Object entity (in memory)", minus the
    fields whose producers do not exist on this slice (the instance gallery,
    the DINOv2 encoder, depth/foregroundness, the characterization).

    **`bbox` and `width` may be None, and that is the rehydration seam.** An
    entity rebuilt from its `entities` row (task 36 C.1) knows its bearing --
    the ACL admits `yaw` -- and cannot know its box, because the ACL admits no
    box column and never will (the module docstring's last paragraph). Such an
    entity matches on bearing alone until it is seen again, which is the one
    honest thing to do with a size nobody recorded.
    """

    key: str
    label: str
    first_seen: float                    # monotonic
    last_seen: float                     # monotonic
    persistence: float
    #: radians, IDENTITY_TF. `None` means "read it off the bbox", which is
    #: what every caller that has a box does and what keeps this constructor
    #: the one task 31 wrote.
    bearing: float | None = None
    bbox: tuple[float, float, float, float] | None = None
    width: float | None = None           # radians, the box's angular width
    score: float = 0.0
    cell: tuple[int, int] | None = None
    sightings: int = 1
    admitted: bool = False
    head_positions_since_seen: int = 0
    frame_w: float = float(DECODED_W)
    #: True when this row came back from `entities` rather than from a
    #: detection this process saw. Reported, never used as a rule.
    rehydrated: bool = False
    #: BRIEF 414 (4): True when the row came back ALREADY BELOW THE FORGET LINE
    #: (`OBJECT_FORGET_TH`) -- the previous process had already let it go. Its
    #: forget in this process is a RE-LEAVE and writes no `object.leave` row
    #: unless this process sights it first (`sightings` > 0).
    left_before: bool = False
    #: TASK 151. The head yaw -- degrees, positive LEFT, `room.BODY_FRAME`,
    #: contract 3.5's `yaw_deg` -- that applied WHEN `bearing` ABOVE WAS
    #: TAKEN. Not the current pose, and not a pose from any other moment.
    #:
    #: IT IS SET IN EXACTLY THE PLACES `bearing` IS SET AND MUST STAY THAT
    #: WAY. The pair is the body-frame angle (`body_frame_yaw_deg`); a head yaw
    #: from one instant beside a bearing from another is the frame mismatch
    #: this field exists to remove, one layer out. The three places are this
    #: constructor, `see` (a new sighting: new bearing, new pose) and
    #: `ObjectModel.adopt` (the rehydration, which reads the row's own
    #: `head_yaw_deg` back).
    #:
    #: `None` means "nobody told me where the head was when this bearing was
    #: taken" -- NOT "the head was at zero" (`brain/row_keys.py:998-1000`). The
    #: matcher reads it as the first and falls back to the camera frame.
    head_yaw_deg: float | None = None
    #: TASK 151 STEP 3. How old the pose in `head_yaw_deg` ABOVE was when it
    #: was read, in seconds on gx10-1's clock -- the `pose_age_s` the row
    #: carries (`row_keys.ROSTER_POSE_AGE_S`: "how old that pose was ... a row
    #: that carried the bearing without it would be a confident angle with no
    #: way to judge it").
    #:
    #: IT IS THE AGE OF *THIS* POSE AND NOT OF THE CURRENT ONE, which is the
    #: whole of step 3 applied to the third column. The row used to carry the
    #: age of the pose read at WRITE time beside a `head_yaw_deg` from the same
    #: write and a `yaw` from an older sighting; now all three describe one
    #: moment, so `head_yaw_deg - degrees(yaw)` is checkable from the row and
    #: `pose_age_s` is the number that says how well.
    #:
    #: Set in exactly the places `head_yaw_deg` is set, for the same reason,
    #: and `None` whenever that is `None`.
    head_pose_age_s: float | None = None
    #: BRIEF 639c: what `head_yaw_deg` was taken from -- `measured`, `sent`
    #: (the fallback, marked) or None (no pose, or a rehydrated row, whose
    #: `entities` columns do not say).
    head_pose_source: str | None = None
    #: BRIEF 830c: the head PITCH that applied when `bbox` above was taken,
    #: degrees, positive DOWN (the sense of `elevation_deg`), or None when
    #: the pose said no pitch (832: `ObjectsStage` feeds the pose's pitch,
    #: `head_pitch_down_deg`, from the reading the yaw came from).
    #: Set with the box and never apart from it, as `head_yaw_deg` is with
    #: the bearing; a place's height is compared only when both sides have it.
    head_pitch_deg: float | None = None
    #: BRIEF 837: the instant the FRAME that `bbox` above was taken from was
    #: captured, gx10-1's `time.time()` (`gaze.frame_instant`: the arrival less
    #: the Pi's `X-Frame-Age-Ms`), and how it was known (`header`, or
    #: `arrival` when the Pi stated no age). The head pose above is the one AT
    #: this instant and `head_pose_age_s` is against it. Set with the box and
    #: never apart from it; None on a rehydrated row (the columns do not say).
    frame_at: float | None = None
    frame_at_source: str | None = None
    #: BRIEF 702b (a): the names this thing was detected under, sightings
    #: under each; `label` is the leader. A rename never mints.
    names: dict[str, int] = field(default_factory=dict)
    #: `[iso, from, to]`, the newest `RENAMES_KEEP`.
    renames: list[list[Any]] = field(default_factory=list)
    #: BRIEF 702f (C): the weight per name on this thing, `[weight, wall]` as
    #: of that wall (the look's namings and the detector's sightings); decays.
    weights: dict[str, list[float]] = field(default_factory=dict)
    #: BRIEF 702f: how often the look named this thing by each name (its
    #: `look` credit), for the record and the replay; never a rule.
    look_names: dict[str, int] = field(default_factory=dict)
    #: BRIEF 702b (c): minted where an admitted thing had been let go.
    known_place: bool = False
    #: BRIEF 702b (c): came back from `entities`, so known before this run.
    carried: bool = False

    @property
    def thing_new(self) -> bool:
        """BRIEF 702b (c): a thing at a place where none was known: never
        carried from the store, not minted at a let-go thing's place, and
        never renamed (a new word for it is not a new thing). The stage adds
        the last clause, that its name is not a trial name."""
        return not (self.carried or self.known_place or self.renames)

    def weight(self, name: str, wall: float) -> float:
        """BRIEF 702f (C): the weight on `name` now."""
        got = self.weights.get(name)
        if not got:
            return 0.0
        w, at = float(got[0]), float(got[1])
        return w * 0.5 ** (max(0.0, wall - at) / WEIGHT_HALF_LIFE_S)

    def add_weight(self, name: str, w: float, wall: float) -> None:
        self.weights[name] = [self.weight(name, wall) + w, wall]

    @property
    def also_called(self) -> list[str]:
        """BRIEF 702f (4): the thing's other names, kept: every name it was
        detected or looked at under except its label, most sighted first."""
        return sorted((n for n in self.names if n != self.label),
                      key=lambda n: (-self.names.get(n, 0), n))

    def __post_init__(self) -> None:
        if not self.names:
            self.names = {self.label: max(0, int(self.sightings))}
        if self.bearing is None:
            if self.bbox is None:
                raise ValueError("an ObjectEntity needs a bearing or a bbox")
            self.bearing, width = bearing_and_width(self.bbox, self.frame_w)
            if self.width is None:
                self.width = width

    @property
    def bearing_rad(self) -> float:
        return float(self.bearing)

    def see(self, det: ObjectDetection, now: float, frame_wh: tuple[int, int],
            *, head_yaw_deg: float | None,
            head_pose_age_s: float | None = None,
            head_pose_source: str | None = None,
            head_pitch_deg: float | None = None,
            frame_at: float | None = None,
            frame_at_source: str | None = None) -> None:
        """One sighting, bookkeeping only. The ramp is the caller's.

        `head_yaw_deg` is keyword-only and has NO DEFAULT on purpose (task
        151): it is the pose that belongs to the bearing set two lines below
        it, and a caller that forgot to pass one must be a `TypeError` here
        rather than an entity that silently drops back to the camera frame.
        Passing `None` is the honest no-pose arm and is allowed; omitting it is
        not a way to ask for that.

        TASK 151 STEP 3: `head_pose_age_s` is how old that pose was when it was
        read, carried with it so the ROW can describe one moment. It DOES have
        a default, and the asymmetry is deliberate: a missing pose age costs a
        reader its judgement of an angle, while a missing POSE costs the
        matcher the frame it compares in -- the second is a wrong answer, the
        first is a less well described right one.
        """
        self.last_seen = now
        self.sightings += 1
        self.bbox = det.bbox
        self.frame_w = float(frame_wh[0])
        self.bearing, self.width = bearing_and_width(det.bbox, self.frame_w)
        #: With the bearing, never apart from it. See the field's comment.
        self.head_yaw_deg = head_yaw_deg
        self.head_pose_age_s = head_pose_age_s
        self.head_pose_source = head_pose_source
        self.head_pitch_deg = head_pitch_deg
        self.frame_at = frame_at
        self.frame_at_source = frame_at_source
        self.cell = grid_cell(det.bbox, frame_wh)
        self.score = max(self.score, det.score)
        self.head_positions_since_seen = 0
        self.rehydrated = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "persistence": round(self.persistence, 4),
            "sightings": self.sightings,
            "admitted": self.admitted,
            "located": object_is_located(self.persistence),
            "cell": list(self.cell) if self.cell is not None else None,
            "score": round(self.score, 4),
            "bearing_rad": round(self.bearing_rad, 4),
            "bearing_deg": round(self.bearing_rad * 180.0 / 3.141592653589793, 2),
            "width_deg": (None if self.width is None
                          else round(self.width * 180.0 / 3.141592653589793, 2)),
            "rehydrated": self.rehydrated,
            "names": dict(self.names),
            "also_called": self.also_called,
        }


#: How many remembered object rows are read back at startup. Task 36 C.1.
#: The whole table, in practice -- gx10-1 held 662 object rows before the
#: consolidation and expects some hundreds after it -- and a ceiling anyway,
#: because a rehydration that reads an unbounded table into a 125 ms tick is a
#: hang waiting for a slow week. Rows come back `last_seen desc`, so the cap
#: drops the oldest first, which is the right thing to lose.
OBJECT_REHYDRATE_LIMIT = 1000


@dataclass
class ObjectCounters:
    runs: int = 0                # frames the detector actually ran on
    skipped_cadence: int = 0     # ticks inside the 1 fps period
    skipped_stale: int = 0       # ticks with no fresh host frame (caveat 8)
    skipped_gate: int = 0        # ticks the person gate held (off by default)
    detections: int = 0
    admitted: int = 0
    dropped: int = 0
    entity_writes: int = 0
    write_failures: int = 0
    errors: int = 0
    rehydrated: int = 0          # rows read back from `entities` at startup
    rehydrate_skipped: int = 0   # rows there but unusable (no yaw, retired)
    #: TASK 151 STEP 4. Keys minted for a label this model ALREADY holds -- or
    #: has held -- a key for: the RE-MINT fault, which is not a first sighting.
    #: `ObjectModel.re_mints` is the count; `ObjectsStage._drain_events`
    #: mirrors it here so it rides `tick_summary.stage_counters.objects`
    #: (`row_keys.OBJECT_RE_MINTS`, `row_keys.TICK_STAGE_OBJECTS`). See
    #: `ObjectModel._mint` for what distinguishes it from a mint.
    re_mints: int = 0
    #: TASK 151 STEP 4. The subset of `re_mints` above whose prior keys for
    #: that label were REHYDRATED and never sighted by this process -- the
    #: 78,967-row arm, and the one that can dominate the FIRST `tick_summary`
    #: after a restart because `_rehydrate_once` adopts the whole table on the
    #: first tick. Beside the total and never instead of it
    #: (`row_keys.OBJECT_RE_MINTS_REHYDRATED`).
    re_mints_rehydrated: int = 0
    #: BRIEF 639c: detector runs composed with the measured head / with the
    #: sent pose (the fallback), one per `_head_pose` call.
    poses_measured: int = 0
    poses_sent: int = 0
    #: BRIEF 414 (4): `ObjectModel.releaves_suppressed`, mirrored -- keys that
    #: came back already forgotten and were forgotten again with no row.
    releaves_suppressed: int = 0
    #: BRIEF 414 (4): `stage.blind` rows written (`ObjectsStage._blind_*`).
    blind_rows: int = 0
    #: BRIEF 702b: new lists written into the detector between ticks.
    vocabulary_sets: int = 0
    #: BRIEF 702b (a): things renamed, never minted (`object.rename`).
    renames: int = 0
    #: BRIEF 830: `ObjectModel.in_place`, mirrored -- detections that landed
    #: on a thing already known in their place instead of a new key.
    in_place: int = 0


class ObjectModel:
    """The object half of rules 1: match, ramp, admit, decay, drop."""

    def __init__(self) -> None:
        self.entities: dict[str, ObjectEntity] = {}
        self._next_id = 1
        self.last_tick: float | None = None
        self.enters: list[dict[str, Any]] = []
        self.leaves: list[dict[str, Any]] = []
        #: TASK 38 E.2. How many distinct head positions this model has seen.
        #: 0 for the life of a run with no head pose, which is every run before
        #: this part -- see `bump_viewpoint` and `persistence.Viewpoints`.
        self.viewpoint = 0
        #: BRIEF 414 (4): rehydrated keys forgotten again with no row written.
        self.releaves_suppressed = 0
        #: TASK 151 STEP 4 -- THE RE-MINT INSTRUMENT. How many keys this model
        #: has minted for a label it ALREADY had one for, and one record per
        #: occurrence for `ObjectsStage._drain_events` to write
        #: (`row_keys.OBJECT_RE_MINT`). `_mint` is the only writer of both.
        self.re_mints = 0
        #: The subset of the above whose prior keys for that label came back
        #: from the store and were never sighted here. See `_sighted_labels`.
        self.re_mints_rehydrated = 0
        self.re_mint_events: list[dict[str, Any]] = []
        #: HOW MANY KEYS THIS MODEL HAS EVER HELD PER LABEL, which is what
        #: makes a re-mint distinguishable from a first sighting. It must
        #: SURVIVE `tick`'s forget, because the forget IS the dominant cause
        #: (results 151 section 1.3: forgotten at ~22.8 s, re-detected at a
        #: median 57.59 s) -- counting only labels still in `entities` would
        #: read zero on exactly the fault this counts, which is CLAUDE.md's
        #: false-ZERO shape. Keyed by LABEL, so it is bounded by the detector's
        #: class vocabulary (80 COCO classes) and not by the 78,967 rows.
        self._keys_per_label: dict[str, int] = {}
        #: The monotonic `last_seen` of the most recent key DROPPED for a
        #: label, so `since_last_seen_s` on the row can still be formed after
        #: the entity is gone. Also keyed by label, same bound.
        self._forgotten_last_seen: dict[str, float] = {}
        #: LABELS THIS PROCESS HAS ACTUALLY SEEN, which is a different question
        #: from `_keys_per_label` and the one the first minute after a restart
        #: turns on. `adopt` does NOT add to this -- a rehydrated row is a key
        #: the model holds and not a thing it has looked at (`sightings=0`,
        #: `rehydrated=True`) -- so a label here but not there means every
        #: prior key for it came out of the store. `held` cannot say this: a
        #: freshly adopted row is LIVE, so `held` is true for a rehydration
        #: re-mint and for a matcher refusal alike.
        self._sighted_labels: set[str] = set()
        #: BRIEF 702b (b): the stage's "was this thing looked for on this
        #: tick" -- its name on the list AND its place in view. None is the
        #: pre-702b arm: every entity is charged every tick.
        self.looked_for: Callable[[ObjectEntity], bool] | None = None
        #: BRIEF 702b (a): a label through the book's alias table.
        self.resolve_label: Callable[[str], str] = lambda label: label
        #: BRIEF 702f revision (B): the book's kind relations, label spelling,
        #: `(specific, general)` pairs (the stage sets them).
        self.relations: frozenset[tuple[str, str]] = frozenset()
        self.wall: Callable[[], float] = time.time
        self.renames = 0
        self.rename_events: list[dict[str, Any]] = []
        #: Two names on one box on one frame, counted as one thing's votes.
        self.same_frame_votes = 0
        #: Entity-ticks whose decay was withheld: not looked for.
        self.misses_withheld = 0
        #: BRIEF 702b (c): the admitted things let go, newest last.
        self._dropped: list[ObjectEntity] = []
        #: BRIEF 768: the `now` of the previous and of this detection run, so
        #: "matched last frame" is a fact the matcher can test.
        self._prev_sight_now: float | None = None
        self._sight_now: float | None = None
        #: BRIEF 768 (3): why `_match` last returned None, and the nearest
        #: same-name thing's bearing delta; `_mint` writes both on the row.
        self._refusal: tuple[str, float | None] = ("none", None)
        #: BRIEF 768: detections kept as the same thing by continuity alone.
        self.continued = 0
        #: BRIEF 768: never-admitted keys dropped silently by the decay,
        #: newest last, `(entity, monotonic drop time)`, so a box that flickers
        #: back to the same place takes its key back (`_revive`).
        self._tentative: list[tuple[ObjectEntity, float]] = []
        self.revived = 0
        #: BRIEF 830: detections that landed on a thing already known in
        #: their place (`_in_place`), held or let go, instead of a new key.
        self.in_place = 0

    def _mint(self, label: str, now: float | None = None) -> str:
        """A new key for `label` -- and the RE-MINT record when that is what it
        is. TASK 151 STEP 4.

        **A RE-MINT IS NOT A FIRST SIGHTING, AND THAT DISTINCTION IS THE WHOLE
        INSTRUMENT.** Every call here mints a key; only some of those calls are
        the fault. Incrementing on all of them would measure the DETECTOR --
        how many classes it has ever put a box around -- and would read as a
        large number on a perfectly behaved process. What results 151 section
        1.3 measured is narrower and is this: a key minted for a label this
        model ALREADY HAS a key for. The tracker forgets an object after ~22.8 s
        of non-sighting while the same object is next detected after a median
        57.59 s, so a fresh key is minted on more than half of all
        re-detections, and gx10-1 holds **78,967 durable `obj:` rows for 30
        labels**. 30 is the number of first sightings; the rest is this counter.

        **"ALREADY HOLDS" IS READ OVER THE LABELS THIS MODEL HAS EVER HELD, NOT
        OVER `self.entities`.** The dominant cause deletes the entity first
        (`tick` -> `OBJECT_FORGET_TH`) and mints second, so a test of
        `self.entities` alone would be blind to it and would report ZERO for
        the fault it was built to measure -- CLAUDE.md's false-zero shape, and
        the reason `_keys_per_label` is not cleared by the forget. Both arms
        are still distinguishable on the row: `held` is true when a live entity
        for the label is in the model (section M's arm -- the matcher refused a
        row it HAS, which is what step 2 repaired) and false when the label had
        been forgotten first (section 1.3's arm).

        **AND `held` IS NOT THE REHYDRATION AXIS, WHICH IS WHY THERE ARE TWO.**
        A row adopted by `_rehydrate_once` is LIVE in `self.entities`, so
        `held` reads true for a re-mint over a rehydrated row exactly as it
        does for a matcher refusal of a row this process watched itself. The
        two are told apart by `prior_sighted` -- whether any prior key for this
        label was ever SIGHTED here (`_sighted_labels`) -- and by
        `re_mints_rehydrated` beside the total. That matters for one reading in
        particular: the FIRST `tick_summary` after a restart, written minutes
        after the whole table was adopted on the first tick.

        `now` is the model's monotonic clock, for `since_last_seen_s` alone. It
        is optional because it is a diagnostic and not a rule: a caller without
        a clock gets a row saying None rather than a number from the wrong
        domain.
        """
        prior = self._keys_per_label.get(label, 0)
        key = f"{KEY_PREFIX}:{label}:{self._next_id}"
        self._next_id += 1
        while key in self.entities:
            # Only reachable after `adopt`: the counter is continued past the
            # highest id rehydrated, and a key it nevertheless collides with
            # would be one row meaning two things -- which is the whole fault
            # this slice is repairing, in miniature.
            key = f"{KEY_PREFIX}:{label}:{self._next_id}"
            self._next_id += 1
        self._keys_per_label[label] = prior + 1
        if prior:
            prior_sighted = label in self._sighted_labels
            self.re_mints += 1
            if not prior_sighted:
                self.re_mints_rehydrated += 1
            last_seen = self._last_seen_of(label)
            self.re_mint_events.append({
                "event": OBJECT_RE_MINT,
                "key": key,
                "label": label,
                "prior_keys": prior,
                "held": any(e.label == label for e in self.entities.values()),
                #: False means every prior key for this label came out of the
                #: store and was never looked at here: a rehydration-driven
                #: re-mint. `held` does not say this; see the docstring.
                "prior_sighted": prior_sighted,
                "since_last_seen_s": (
                    None if (now is None or last_seen is None)
                    else round(max(0.0, now - last_seen), 3)),
                #: BRIEF 768 (3): why the matcher refused (`_match`):
                #: `claimed` (every thing of the name was taken this frame),
                #: `far` / `size` (the nearest's clause that failed, with its
                #: bearing delta), `renamed_refused` (the name is another
                #: thing's, not in its place), `none`.
                "refusal": self._refusal[0],
                "nearest_deg": self._refusal[1],
            })
        return key

    def _last_seen_of(self, label: str) -> float | None:
        """When a key for `label` was last SEEN -- monotonic, or None.

        The live entities first, because one of them is authoritative while it
        exists; the drop record only when none is left. Both are needed: the
        re-mint that matters most happens after the forget, when there is no
        live entity to ask.
        """
        live = [e.last_seen for e in self.entities.values() if e.label == label]
        if live:
            return max(live)
        return self._forgotten_last_seen.get(label)

    def adopt(self, key: str, label: str, bearing: float, persistence: float,
              *, now: float, age_s: float = 0.0,
              head_yaw_deg: float | None = None,
              head_pose_age_s: float | None = None) -> ObjectEntity:
        """Put a remembered object back in the model. Task 36 C.1.

        No sighting, no ramp, no `object.enter`: this row was admitted once
        already and is being re-read, not re-seen. `age_s` is how long ago the
        row says it was last seen, so the model's own decay carries on from
        where the previous process left it rather than restarting at 1.0.

        TASK 151: `head_yaw_deg` is the row's own `head_yaw_deg` column, the
        pose the row's `body_yaw_deg` was formed with, so a rehydrated entity
        is comparable in the SAME frame as a live one -- without it the
        matcher's fix would last exactly until the next restart. `None` (a row
        written with no pose, or a row from before migration 0017) is the
        camera-frame arm, which is what that row honestly supports.

        TASK 151 STEP 3: `head_pose_age_s` is the row's own `pose_age_s`, which
        belongs to that same pose, so a rehydrated row re-written on the
        heartbeat describes the moment it was SEEN and not the moment it was
        re-written.
        """
        entity = ObjectEntity(
            key=key, label=label, first_seen=now - age_s, last_seen=now - age_s,
            persistence=max(0.0, min(1.0, persistence)), bearing=bearing,
            admitted=True, sightings=0, rehydrated=True,
            head_yaw_deg=head_yaw_deg, head_pose_age_s=head_pose_age_s,
            left_before=persistence < OBJECT_FORGET_TH,
        )
        #: BRIEF 702b (a): a carried row is a thing whose one name is its
        #: label until the names row says otherwise (`ObjectsStage`).
        entity.names = {label: 0}
        entity.carried = True
        self.entities[key] = entity
        # TASK 151 STEP 4. A ROW THAT CAME BACK IS A KEY THIS MODEL HOLDS, so
        # the next mint for this label is a re-mint and must count as one. This
        # is the 78,967-row arm: the restart reads the shelf back, the stale
        # bearing refuses it, and a second shelf is minted -- which is a re-mint
        # whether or not this process ever SAW the first one.
        self._keys_per_label[label] = self._keys_per_label.get(label, 0) + 1
        tail = key.rsplit(":", 1)[-1]
        if tail.isdigit():
            self._next_id = max(self._next_id, int(tail) + 1)
        return entity

    def _match(self, det: ObjectDetection, frame_wh: tuple[int, int],
               claimed: set[str],
               head_yaw_deg: float | None = None,
               frame_labels: frozenset[str] = frozenset(),
               frame_counts: dict[str, int] | None = None) -> ObjectEntity | None:
        """Task 36 C.1. Same class AND (the same bearing and size, OR the same
        box). The 4x4 grid cell is gone; `persistence.OBJECT_MATCH_BEARING_DEG`
        carries the whole derivation and the cost.

        TASK 151: THE BEARING CLAUSE COMPARES THE BODY-FRAME ANGLE, AND THE
        TWO SIDES ARE FORMED WITH THE POSE THAT BELONGS TO EACH.

        What was measured (results 151 section M): with the head following a
        face, a STORED CAMERA-FRAME bearing exceeds this clause's own 1.236 deg
        tolerance in a median **2.54 s**, 90.2% of stores going stale inside
        the 22.8 s forget horizon -- so the clause that is supposed to re-find
        a static shelf instead minted a new row for it, at **12.34 new keys per
        1,000 detections with the head tracking against 1.63 with the head
        still, same code and same room, 7.6x**. The body-frame angle of the
        same stores moves a median 4.78 deg over 300 s, 0 of 332 past the 49
        deg out-of-frame bound. A head pan is not an object moving, and only
        the body-frame angle knows the difference.

        **THE TRAP, WHICH IS WHY `entity.head_yaw_deg` EXISTS.** `body_yaw_deg`
        on the row at `entity_rows` is formed at WRITE time from the pose of
        that moment. Comparing THAT against a fresh detection's camera-frame
        bearing -- or against a body-frame angle formed with today's pose --
        would pit an angle from one instant against an angle from another: the
        same frame mismatch one layer out. So each side is formed here, at
        match time, with its own pose:

          * the DETECTION's body-frame angle, from the bearing read off this
            frame's box and `head_yaw_deg`, the pose read on this tick by the
            one reader that judges staleness (`ObjectsStage._head_pose`);
          * the ENTITY's body-frame angle, from the bearing it recorded at its
            last sighting and `entity.head_yaw_deg`, the pose that applied at
            that sighting -- set beside the bearing and never apart from it.

        Both are therefore "where this thing is, measured from the BODY", and
        for a static object both are the SAME number however far the head
        turned in between. That is the whole fix.

        **NO POSE IS NOT A POSE OF ZERO.** When either side's pose is missing
        the body-frame angle does not exist on that side
        (`body_frame_yaw_deg` returns `None`), and the clause falls back to the
        camera-frame comparison -- which is exactly today's behaviour and the
        only frame the two angles then share. A missing pose read as 0.0 would
        compare a body-frame angle against a camera-frame one;
        `brain/row_keys.py:998-1000` is the same discipline on the row.

        **THE TOLERANCE IS NOT RETUNED.** `OBJECT_MATCH_BEARING_DEG` 1.236 deg
        and `OBJECT_MATCH_BEARING_RAD` 0.021572 rad are two spellings of ONE
        measured number (`degrees(0.021572) = 1.23599`, and
        `test_the_association_tolerance_is_the_one_that_was_measured` holds
        both against `tolerance.json`); the degree spelling is read here only
        so that the body-frame arm, the camera-frame arm and the greedy sort
        key are all in one unit. What it bounds is unchanged in the case it was
        derived from: with the head held, the two head yaws are equal and the
        body-frame delta reduces ALGEBRAICALLY to the camera-frame delta, which
        is the still-head detector jitter the 1.236 deg was measured against.
        With the head moved it now also carries the head's motion inside
        `body_pose.POSE_STALE_S` (0.3 s) on each side, in place of the head's
        whole unbounded excursion between the two sightings -- strictly less of
        the quantity it was never meant to carry, so there is nothing to retune.

        The two clauses are not alternatives for the sake of it. The bearing
        clause is what re-finds a static object frame after frame and across a
        restart, measured at 1.236 deg. The IoU clause is rules 1's own, kept
        verbatim at 0.25, and it is the SCALE-AWARE half: a shelf 39 deg wide
        stays matched through a head pan that carries it several degrees, a
        bottle 2 deg wide does not, which is exactly the difference between
        "the same thing, seen from slightly elsewhere" and "something else of
        the same class".

        `claimed` is rules 4's Phase 1 in one word: greedy, one detection per
        entity per frame. Without it two bottles in one frame both land on the
        nearest row and the room forgets it can see two things.
        """
        bearing, width = bearing_and_width(det.bbox, float(frame_wh[0]))
        bearing_deg = math.degrees(bearing)
        #: This frame's detection, in the body frame, with THIS tick's pose.
        det_body_deg = body_frame_yaw_deg(head_yaw_deg, bearing)
        candidates: list[tuple[float, ObjectEntity]] = []
        #: BRIEF 702b (a): the same thing under another name.
        renamed: list[tuple[float, ObjectEntity]] = []
        #: BRIEF 768 (3): what the refusal was, if it comes to one.
        same_name_claimed = False
        nearest: tuple[float, bool] | None = None   # (delta deg, size ok)
        for entity in self.entities.values():
            if entity.key in claimed:
                if entity.label == det.label:
                    same_name_claimed = True
                continue
            if entity.label != det.label:
                if entity.label in frame_labels and not (
                        self.related(det.label, entity.label)
                        or self.related(entity.label, det.label)):
                    # BRIEF 702e: the thing's own name is on THIS frame, so a
                    # box of another name near it is another thing (a cup in
                    # front of a bottle), never this one renamed. BRIEF 702f
                    # revision (B)(ii): unless the two names are related by
                    # kind (a mug and a coffee mug): then it may be one thing
                    # named twice, if it is in its place.
                    continue
                delta = self._same_thing(entity, det, bearing_deg, width,
                                         det_body_deg, head_yaw_deg)
                if delta is not None:
                    renamed.append((delta, entity))
                continue
            #: The entity, in the body frame, with the pose of the sighting its
            #: bearing came from -- not this tick's.
            entity_body_deg = body_frame_yaw_deg(entity.head_yaw_deg,
                                                 entity.bearing_rad)
            if det_body_deg is None or entity_body_deg is None:
                # One side has no pose, so the camera frame is the only frame
                # both angles are in. Today's comparison, unchanged.
                delta = abs(math.degrees(entity.bearing_rad) - bearing_deg)
            else:
                delta = abs(entity_body_deg - det_body_deg)
            same_place = delta <= OBJECT_MATCH_BEARING_DEG and self._same_size(entity, width)
            same_box = (entity.bbox is not None
                        and iou(entity.bbox, det.bbox) >= OBJECT_MATCH_IOU)
            if same_place or same_box:
                candidates.append((delta, entity))
            elif nearest is None or delta < nearest[0]:
                nearest = (delta, self._same_size(entity, width))
        candidates = candidates or renamed
        if not candidates:
            kept = self._continuing(det, bearing, det_body_deg, claimed, frame_counts)
            if kept is not None:
                self.continued += 1
                return kept
            if nearest is not None:
                why = ("size" if nearest[0] <= OBJECT_MATCH_BEARING_DEG and not nearest[1]
                       else "far")
                self._refusal = (why, round(nearest[0], 3))
            elif same_name_claimed:
                self._refusal = ("claimed", None)
            else:
                self._refusal = ("renamed_refused" if any(
                    det.label in e.names or det.label in e.weights
                    for e in self.entities.values()) else "none", None)
            return None
        # Nearest in bearing wins, which is rules 4's "the greedy sort takes
        # the highest-scoring matches first so close-but-similar pairs never
        # displace correct matches", with bearing as the score. `delta` is
        # DEGREES on both arms above, so the sort is over one unit however the
        # candidates divide between them; and on a held head the two arms are
        # the same number, so the ordering does not change with the pose.
        candidates.sort(key=lambda pair: pair[0])
        return candidates[0][1]

    def _revive(self, det: ObjectDetection, frame_wh: tuple[int, int],
                head_yaw_deg: float | None, now: float) -> str | None:
        """BRIEF 768: a box back at the place of a never-admitted key dropped
        within `TENTATIVE_KEEP_S` takes that key back instead of a new one.

        The recorded shape (bench/768/replay768.txt, the live detector's own
        boxes on two recorded sequences): a name put on a spot once, unseen for
        longer than its 0.25 lasts (9 s at the 60 s TTL), then back in the same
        box -- 53 of 80 and 19 of 71 re-mints. Same NAME and the measured
        same-place clauses only (`_match`'s, bearing and size or the 0.25 box),
        so decision 330 is untouched. Persistence starts again at 0.25: what is
        revived is the key, not a belief that the thing was there."""
        bearing, width = bearing_and_width(det.bbox, float(frame_wh[0]))
        det_body = body_frame_yaw_deg(head_yaw_deg, bearing)
        for n in range(len(self._tentative) - 1, -1, -1):
            old, at = self._tentative[n]
            if now - at > TENTATIVE_KEEP_S:
                continue
            if old.label != det.label or old.key in self.entities:
                continue
            old_body = body_frame_yaw_deg(old.head_yaw_deg, old.bearing_rad)
            delta = (abs(math.degrees(old.bearing_rad - bearing))
                     if det_body is None or old_body is None else abs(old_body - det_body))
            if ((delta <= OBJECT_MATCH_BEARING_DEG and self._same_size(old, width))
                    or (old.bbox is not None and iou(old.bbox, det.bbox) >= OBJECT_MATCH_IOU)):
                del self._tentative[n]
                self.revived += 1
                return old.key
        return None

    def _in_place(self, det: ObjectDetection, frame_wh: tuple[int, int],
                  claimed: set[str],
                  head_yaw_deg: float | None,
                  head_pitch_deg: float | None = None) -> ObjectEntity | None:
        """BRIEF 830: the thing of this name already known IN THIS PLACE, held
        or let go, when the tracking clause refused every one -- so a sighting
        of it is the row it was and a mint is a new thing or a new place.

        Asked after `_match` returns None and before any mint. The place is
        `PLACE_DEG` of bearing (half a `thing_crops` place bin) around the
        thing, in the body frame when both sides have the pose their bearing
        was taken at, else the camera frame (the matcher's own rule), and the
        size clause (`_same_size`; a row read back from the store has no
        width and does not refuse). BRIEF 830b: the distance is ONE angle
        over azimuth and the box centre's elevation (`elevation_deg`, camera
        frame plus the head pitch), so one bearing at two heights is two
        places -- only when BOTH sightings carry a head pitch (830c; the
        stage feeds it since 832); otherwise, and for a row with no box,
        azimuth alone. The name is
        the thing's label or a name it has already been called (768's
        reading of decision 330: never a join of two names by place).

        Looked for in two places, nearest first:
          * a thing HELD and not claimed on this frame (the live arm: a held
            thing refused as `far` a few degrees off, its box jittered past
            the 1.236 deg clause while out of view or between runs);
          * a thing LET GO (`_dropped`: admitted, then forgotten -- including
            every row a restart read back and let go): it is put back under
            its own key, at no standing (the caller's sighting starts it at
            0.25 and admission writes its row again, as a return).
        A second thing of the name in one frame stays a second thing: the
        first box claims the thing, and the second finds nothing unclaimed.
        A moved thing is 702's rule unchanged: at another place it is a new
        key, and its old row stays where it was for when it is back."""
        bearing, width = bearing_and_width(det.bbox, float(frame_wh[0]))
        det_body = body_frame_yaw_deg(head_yaw_deg, bearing)
        det_el = elevation_deg(det.bbox, float(frame_wh[0]))

        def delta(e: ObjectEntity) -> float | None:
            if not (e.label == det.label or det.label in e.names):
                return None
            if not self._same_size(e, width):
                return None
            e_body = body_frame_yaw_deg(e.head_yaw_deg, e.bearing_rad)
            d_az = (abs(math.degrees(e.bearing_rad - bearing))
                    if det_body is None or e_body is None else abs(e_body - det_body))
            # BRIEF 830b/c: THE PLACE HAS A HEIGHT, compared only in the
            # body frame. One angular distance over azimuth and elevation, so
            # a thing on the shelf and a thing on the floor at one bearing are
            # two -- but only when BOTH sightings carry the head pitch their
            # box was taken at, so the pitch is removed. With no pitch on
            # either side the camera-frame elevation moves by the whole of a
            # nod (more than the 5 deg place), and comparing it would re-mint
            # the room on every nod: azimuth alone, as before 830b. A row
            # read back from the store has no box and is azimuth alone too.
            d_el = 0.0
            if (e.bbox is not None and e.head_pitch_deg is not None
                    and head_pitch_deg is not None):
                d_el = abs((e.head_pitch_deg + elevation_deg(e.bbox, e.frame_w))
                           - (head_pitch_deg + det_el))
            d = math.hypot(d_az, d_el)
            return d if d <= PLACE_DEG else None

        best: tuple[float, float, ObjectEntity, bool] | None = None
        for e in self.entities.values():
            if e.key in claimed:
                continue
            d = delta(e)
            if d is not None and (best is None or (d, -e.last_seen) < best[:2]):
                best = (d, -e.last_seen, e, False)
        for e in self._dropped:
            if e.key in self.entities:
                continue
            d = delta(e)
            if d is not None and (best is None or (d, -e.last_seen) < best[:2]):
                best = (d, -e.last_seen, e, True)
        if best is None:
            return None
        entity, let_go = best[2], best[3]
        if let_go:
            self._dropped = [e for e in self._dropped if e is not entity]
            entity.persistence = 0.0
            entity.admitted = False
            entity.left_before = False
            entity.head_positions_since_seen = 0
            entity.known_place = True
            self.entities[entity.key] = entity
        self.in_place += 1
        return entity

    def _continuing(self, det: ObjectDetection, bearing: float,
                    det_body_deg: float | None, claimed: set[str],
                    frame_counts: dict[str, int] | None) -> ObjectEntity | None:
        """BRIEF 768: a thing in view and matched on the LAST detection run is
        the same thing on this one, unless something says otherwise.

        The thing qualifies when it was sighted on the previous run, is not
        yet claimed on this one, and carries `det`'s name -- as its label or as
        a name it has already been called (its own weight table; 702f) -- so a
        name flapping within one thing is a vote and never a new key. Decision
        330 is untouched: no two names are joined by place, the name must
        already be this thing's.

        What says otherwise:
          * A SECOND THING OF THAT NAME: the frame holds more boxes of the name
            than there are things of it seen last run, so this box may be the
            other one and the measured clauses alone decide it;
          * A JUMP NO HEAD MOTION EXPLAINS: the box's centre, in the body frame
            when both sides have a pose (the head's turn removed), else the
            camera frame, is outside the thing's last box's angular span (half
            its width, never under the measured 1.236 deg), or its centre's
            height is outside that box's (a bottle on the shelf and one on the
            floor at one bearing stay two; the pose carries no pitch here).
        Size is not asked: a box that shrinks to part of the thing (a toy
        airplane's box inside the rocket's) is what this is for. Nearest
        centre wins among several."""
        if self._prev_sight_now is None:
            return None
        last = [e for e in self.entities.values()
                if e.last_seen == self._prev_sight_now and e.key not in claimed
                and (e.label == det.label or det.label in e.names or det.label in e.weights)]
        if not last:
            return None
        if frame_counts is not None:
            had = sum(1 for e in self.entities.values()
                      if e.last_seen == self._prev_sight_now
                      and (e.label == det.label or det.label in e.names))
            if frame_counts.get(det.label, 0) > max(1, had):
                return None
        best: tuple[float, ObjectEntity] | None = None
        for e in last:
            e_body = body_frame_yaw_deg(e.head_yaw_deg, e.bearing_rad)
            if det_body_deg is None or e_body is None:
                delta = abs(math.degrees(e.bearing_rad) - math.degrees(bearing))
            else:
                delta = abs(e_body - det_body_deg)
            span = max(OBJECT_MATCH_BEARING_DEG,
                       math.degrees(e.width) / 2.0 if e.width else 0.0)
            cy = (det.bbox[1] + det.bbox[3]) / 2.0
            inside_v = e.bbox is not None and e.bbox[1] <= cy <= e.bbox[3]
            if delta <= span and inside_v and (best is None or delta < best[0]):
                best = (delta, e)
        return None if best is None else best[1]

    def _same_thing(self, entity: ObjectEntity, det: ObjectDetection,
                    bearing_deg: float, width: float, det_body_deg: float | None,
                    head_yaw_deg: float | None) -> float | None:
        """BRIEF 702b (a): is `det`, under another name, `entity`'s thing in
        `entity`'s place? The bearing delta when it is, else None.

        The bearing-and-size clause, with a width on BOTH sides (a rehydrated
        row has none and is never renamed blind), AND the box at `RENAME_IOU`
        unless the head moved between the two sightings."""
        if entity.width is None or entity.width <= 0.0 or width <= 0.0:
            return None
        entity_body_deg = body_frame_yaw_deg(entity.head_yaw_deg, entity.bearing_rad)
        if det_body_deg is None or entity_body_deg is None:
            delta = abs(math.degrees(entity.bearing_rad) - bearing_deg)
            head_moved = False
        else:
            delta = abs(entity_body_deg - det_body_deg)
            head_moved = abs(float(entity.head_yaw_deg) - float(head_yaw_deg)
                             ) > OBJECT_MATCH_BEARING_DEG
        if delta > OBJECT_MATCH_BEARING_DEG or not self._same_size(entity, width):
            return None
        if not head_moved and (entity.bbox is None
                               or iou(entity.bbox, det.bbox) < RENAME_IOU):
            return None
        return delta

    def _place_known(self, det: ObjectDetection, frame_wh: tuple[int, int],
                     head_yaw_deg: float | None) -> bool:
        """BRIEF 702b (c): was an admitted thing let go at this place?"""
        bearing, width = bearing_and_width(det.bbox, float(frame_wh[0]))
        det_body_deg = body_frame_yaw_deg(head_yaw_deg, bearing)
        bearing_deg = math.degrees(bearing)
        for entity in self._dropped:
            if entity.label == det.label:
                entity_body_deg = body_frame_yaw_deg(entity.head_yaw_deg,
                                                     entity.bearing_rad)
                delta = (abs(math.degrees(entity.bearing_rad) - bearing_deg)
                         if det_body_deg is None or entity_body_deg is None
                         else abs(entity_body_deg - det_body_deg))
                if ((delta <= OBJECT_MATCH_BEARING_DEG and self._same_size(entity, width))
                        or (entity.bbox is not None
                            and iou(entity.bbox, det.bbox) >= OBJECT_MATCH_IOU)):
                    return True
            elif self._same_thing(entity, det, bearing_deg, width, det_body_deg,
                                  head_yaw_deg) is not None:
                return True
        return False

    def _vote(self, entity: ObjectEntity, name: str) -> None:
        """BRIEF 702b (a): one sighting of `entity` under `name`. The label
        changes, minting nothing, at once when the label is an alias of the
        name; otherwise by the weight table (BRIEF 702f (C), `_relabel`), in
        which this sighting adds `DETECT_WEIGHT`."""
        entity.names[name] = entity.names.get(name, 0) + 1
        wall = self.wall()
        entity.add_weight(name, DETECT_WEIGHT, wall)
        if name != entity.label and self.resolve_label(entity.label) == name:
            self._rename(entity, name, "alias", wall)
            return
        self._relabel(entity, wall, "detector")

    def related(self, a: str, b: str) -> bool:
        """BRIEF 702f revision: is every `a` a kind of `b` (label spelling)?"""
        return (a, b) in self.relations

    def _relabel(self, entity: ObjectEntity, wall: float, cause: str) -> None:
        """BRIEF 702f revision (B)(ii)(C): the label is the heaviest name.

        Two names on the thing related by kind (`relations`) are one thing
        named twice, and it keeps the MORE SPECIFIC: a name that is the
        general of another name ON the thing (weight at `PRESENT_WEIGHT`) is
        no candidate, and a general name's weight counts for its specific
        ones (a coffee mug is a mug). Among the candidates the label changes
        only when another passes it by `RENAME_MARGIN`; a label that is the
        general of a name now on the thing gives way at once (why
        `specific`)."""
        names = [n for n in dict.fromkeys([*entity.names, *entity.weights])
                 if self.resolve_label(n) == n]
        if len(names) < 2:
            return
        w = {n: entity.weight(n, wall) for n in names}
        on = [n for n in names if w[n] >= PRESENT_WEIGHT or n == entity.label]

        def eff(n: str) -> float:
            return w[n] + sum(w[g] for g in names if g != n and self.related(n, g))

        def general_of_one_on(n: str) -> bool:
            return any(self.related(x, n) and w[x] >= PRESENT_WEIGHT for x in on if x != n)

        candidates = [n for n in on if not general_of_one_on(n)]
        if not candidates:
            return
        best = max(candidates, key=lambda n: (eff(n), n == entity.label, n))
        old = entity.label
        if best == old:
            return
        if old not in candidates:
            self._rename(entity, best, "specific", wall)
        elif eff(best) > eff(old) + RENAME_MARGIN:
            self._rename(entity, best, "look" if cause == "look" else "weight", wall)

    def _rename(self, entity: ObjectEntity, name: str, why: str, wall: float) -> None:
        old = entity.label
        if why == "alias" and old in entity.weights:
            # The old name is now a spelling of this one: its weight is this
            # name's, or the old spelling would outweigh its own name.
            w = entity.weight(old, wall) + entity.weight(name, wall)
            del entity.weights[old]
            entity.weights[name] = [w, wall]
        entity.label = name
        at = _iso(wall)
        entity.renames = (entity.renames + [[at, old, name]])[-RENAMES_KEEP:]
        self.renames += 1
        self._keys_per_label[name] = self._keys_per_label.get(name, 0) + 1
        self.rename_events.append({
            "event": OBJECT_RENAME, "key": entity.key, "from": old, "to": name,
            "names": dict(entity.names), "why": why,
            "weights": {n: round(entity.weight(n, wall), 3) for n in entity.weights},
        })

    def look(self, labels: Iterable[str], *,
             in_view: Callable[[ObjectEntity], bool] | None = None) -> int:
        """BRIEF 702f (4)(C): one look's names (in the label spelling, through
        the book's alias table). Each name is a naming of ONE thing: of the
        things in view that carry it (detected under it, or labelled it), the
        one the detector has seen under it most (all of them at a tie). That
        thing's weight on the name grows by `LOOK_WEIGHT` and its label is
        settled by the table (`_relabel`). A name no thing carries weighs
        nothing: the look's word reaches a thing only through the detector's
        box of that name on it. Returns how many things were weighed."""
        wall = self.wall()
        weighed = 0
        for lab in dict.fromkeys(str(x) for x in labels):
            carriers = [e for e in self.entities.values()
                        if (lab in e.names or e.label == lab)
                        and (in_view is None or in_view(e))]
            if not carriers:
                continue
            top = max(e.names.get(lab, 0) for e in carriers)
            for e in carriers:
                if e.names.get(lab, 0) != top:
                    continue
                e.add_weight(lab, LOOK_WEIGHT, wall)
                e.names.setdefault(lab, 0)
                e.look_names[lab] = e.look_names.get(lab, 0) + 1
                weighed += 1
                self._relabel(e, wall, "look")
        return weighed

    @staticmethod
    def _same_size(entity: ObjectEntity, width: float) -> bool:
        """The size half. A width nobody recorded cannot refuse a match --
        that is the rehydrated row, which has a bearing and no box."""
        if entity.width is None or entity.width <= 0.0 or width <= 0.0:
            return True
        ratio = max(entity.width / width, width / entity.width)
        return ratio <= OBJECT_MATCH_SIZE_RATIO

    def sight(self, detections: list[ObjectDetection], now: float,
              frame_wh: tuple[int, int],
              head_yaw_deg: float | None = None,
              head_pose_age_s: float | None = None,
              head_pose_source: str | None = None,
              head_pitch_deg: float | None = None,
              frame_at: float | None = None,
              frame_at_source: str | None = None) -> None:
        """One detector frame. rules 1, "Per-frame boost once".

        TASK 151: `head_yaw_deg` is the head pose THESE detections were taken
        at -- degrees, positive LEFT, from `ObjectsStage._head_pose` on this
        tick. It goes to `_match` as the detection side's pose and is recorded
        on whatever entity the detection lands on, beside the bearing it was
        taken with. `None` -- the default, which every caller with no pose
        feed takes -- is the honest no-pose arm: the matcher compares in the
        camera frame and the entity records no pose. It is not a zero.

        TASK 151 STEP 3: `head_pose_age_s` rides with it, recorded on the
        entity so the `entities` row it is written to describes ONE moment --
        the sighting's -- in all three of its pose columns.

        BRIEF 837: `frame_at` (and `frame_at_source`) is the instant the frame
        was captured, which the pose above was read AT; it rides with the box.
        """
        boosted: set[str] = set()
        claimed: set[str] = set()
        frame_labels = frozenset(d.label for d in detections)
        frame_counts: dict[str, int] = {}
        for d in detections:
            frame_counts[d.label] = frame_counts.get(d.label, 0) + 1
        #: BRIEF 768: the previous run is the one before THIS call.
        if self._sight_now != now:
            self._prev_sight_now, self._sight_now = self._sight_now, now
        #: BRIEF 702b (a): the boxes this frame has landed, and on what.
        landed: list[tuple[tuple[float, float, float, float], ObjectEntity, str]] = []
        for det in detections:
            self._refusal = ("none", None)
            entity = self._match(det, frame_wh, claimed, head_yaw_deg, frame_labels,
                                 frame_counts)
            if entity is None:
                # BRIEF 702f revision: a twin is a box of ANOTHER NAME than the
                # box that landed (the thing's label may by now be this name).
                twin = next((e for box, e, said in landed if said != det.label
                             and iou(box, det.bbox) >= SAME_FRAME_IOU), None)
                if twin is not None:
                    # One thing named twice on one frame: a vote, not a key.
                    self.same_frame_votes += 1
                    self._vote(twin, det.label)
                    continue
                # BRIEF 830: the thing already known in this place, held or
                # let go, before any new key.
                entity = self._in_place(det, frame_wh, claimed, head_yaw_deg,
                                        head_pitch_deg)
            boost = not (OBJECT_BOOST_ONCE_PER_FRAME and det.label in boosted)
            boosted.add(det.label)
            if entity is None:
                # rules 1: "a new entity starts at 0.25" -- `sight_object(0.0)`.
                bearing, width = bearing_and_width(det.bbox, float(frame_wh[0]))
                revived = self._revive(det, frame_wh, head_yaw_deg, now)
                entity = ObjectEntity(
                    key=revived or self._mint(det.label, now), label=det.label,
                    first_seen=now, last_seen=now,
                    persistence=sight_object(0.0) if boost else 0.0,
                    bearing=bearing, width=width,
                    bbox=det.bbox, score=det.score,
                    cell=grid_cell(det.bbox, frame_wh),
                    frame_w=float(frame_wh[0]),
                    head_yaw_deg=head_yaw_deg,
                    head_pose_age_s=head_pose_age_s,
                    head_pose_source=head_pose_source,
                    head_pitch_deg=head_pitch_deg,
                    frame_at=frame_at, frame_at_source=frame_at_source,
                    known_place=self._place_known(det, frame_wh, head_yaw_deg),
                )
                entity.add_weight(det.label, DETECT_WEIGHT, self.wall())
                self.entities[entity.key] = entity
            else:
                entity.see(det, now, frame_wh, head_yaw_deg=head_yaw_deg,
                           head_pose_age_s=head_pose_age_s,
                           head_pose_source=head_pose_source,
                           head_pitch_deg=head_pitch_deg,
                           frame_at=frame_at, frame_at_source=frame_at_source)
                self._vote(entity, det.label)
                if boost:
                    entity.persistence = sight_object(entity.persistence)
            claimed.add(entity.key)
            landed.append((det.bbox, entity, det.label))
            #: TASK 151 STEP 4. This process has now SEEN this label, whether
            #: the detection landed on a new key or an existing one. Recorded
            #: after the mint above, so a re-mint on this same detection still
            #: reads `prior_sighted` off the PRIOR sightings and not off this
            #: one. `adopt` deliberately does not touch this set.
            self._sighted_labels.add(entity.label)
            if not entity.admitted and entity.persistence >= OBJECT_ADMIT_TH:
                entity.admitted = True
                self.enters.append({"event": OBJECT_ENTER, "key": entity.key,
                                    "label": entity.label,
                                    "sightings": entity.sightings,
                                    "persistence": round(entity.persistence, 4),
                                    "bearing_rad": round(entity.bearing_rad, 4)})

    def bump_viewpoint(self) -> int:
        """A new viewpoint: every unseen object's counter goes up. TASK 38 E.2.

        rules 1, "What counts as a new viewpoint" (`presence.py:2695-2702`;
        `room_model.py:1282-1304`): `bump_head_position()` increments
        `head_position_index` and "every object's `head_positions_since_seen`
        **unless it was just seen**". The estimator is now the head-pose delta
        rather than the LK median vector (`body_pose.HeadPoseMotion`), which is
        the port note's "the plan uses TF pose, not optical flow"; the
        threshold and this bookkeeping are carried unchanged.

        **"Just seen" is `ObjectEntity.see`, which already sets the counter to
        0** (`:283`), so this walks everything and the just-seen entities were
        zeroed on this same tick before it ran. The order matters and it is the
        tick's: detect, see, then bump. Bumping first would count the
        viewpoint against an object the head is looking straight at.

        THIS IS THE CALL `persistence.object_should_leave` HAS BEEN WAITING
        FOR. Until now `head_positions_since_seen` was 0 for every entity for
        ever (`persistence.Viewpoints`: "nothing calls it"), so the second
        clause of rules 1's object-forget rule -- `< 0.10` **and** at least two
        distinct head positions -- was unsatisfiable and an admitted object was
        never declared gone. `objects.py`'s own docstring records that as "what
        one viewpoint costs". It stops being free the moment the head moves.
        """
        self.viewpoint += 1
        for entity in self.entities.values():
            # BRIEF 702b (b): a viewpoint that did not look for it is no miss.
            if self.looked_for is not None and not self.looked_for(entity):
                continue
            entity.head_positions_since_seen += 1
        return self.viewpoint

    def tick(self, now: float) -> list[str]:
        """Linear decay, then the two forget clauses. Returns dropped keys."""
        if self.last_tick is None:
            self.last_tick = now
            return []
        dt = max(0.0, now - self.last_tick)
        self.last_tick = now
        dropped: list[str] = []
        for key, entity in list(self.entities.items()):
            # BRIEF 702b (b): A MISS COUNTS ONLY WHEN IT WAS LOOKED FOR. A
            # thing whose name was off the list, or whose place was out of
            # view, is not a thing gone: it keeps what it had.
            if self.looked_for is not None and not self.looked_for(entity):
                self.misses_withheld += 1
                continue
            entity.persistence = decay(entity.persistence, dt, OBJECT_TTL_S)
            if entity.persistence >= OBJECT_FORGET_TH:
                continue
            # TASK 151 STEP 4. The forget is where the re-mint's clock starts,
            # so the moment is kept before the entity goes. Recorded for BOTH
            # drop arms below and whatever the reason, because what the row
            # reports is "how long since anything with this label was seen",
            # not why it stopped being held.
            self._forgotten_last_seen[entity.label] = max(
                self._forgotten_last_seen.get(entity.label, float("-inf")),
                entity.last_seen)
            if not entity.admitted:
                # rules 1, forget row: "never-admitted entities below 0.10 drop
                # silently" -- no viewpoint clause on this half.
                del self.entities[key]
                dropped.append(key)
                # BRIEF 768: its key is kept for its place, a while.
                self._tentative = (self._tentative + [(entity, now)])[-TENTATIVE_KEEP:]
            elif object_should_leave(entity.persistence,
                                     entity.head_positions_since_seen):
                #: **THE SOLE WRITER OF THE `object.leave` ROWS, AND REACHABLE.**
                #: "Unreachable on this slice; `Viewpoints` is frozen at one"
                #: stood here; `bump_viewpoint` is the call that falsifies it.
                del self.entities[key]
                dropped.append(key)
                # BRIEF 702b (c): its place is remembered as a known one.
                self._dropped = (self._dropped + [entity])[-DROPPED_PLACES:]
                if entity.left_before and entity.sightings == 0:
                    #: BRIEF 414 (4): A RE-LEAVE WRITES NOTHING. On 2026-11-08
                    #: every perception restart (00:18, 03:07 ... 12:00, 12:33,
                    #: 13:02Z, and 16:06Z for the 14:25 restart's, held until
                    #: the head moved twice) adopted the newest ~1,000 object
                    #: rows -- `OBJECT_REHYDRATE_LIMIT` -- nearly all decayed
                    #: to 0 by age, and the first viewpoint change forgot them
                    #: in one tick: ~1,000 `object.leave` rows for keys the
                    #: previous process had already let go (`obj:shelf:1022693`
                    #: left at all four). The entity is still dropped, as
                    #: before; only the row is withheld, and counted.
                    self.releaves_suppressed += 1
                    continue
                self.leaves.append({"event": OBJECT_LEAVE, "key": key,
                                    "label": entity.label})
        return dropped

    def admitted(self) -> list[ObjectEntity]:
        return [e for e in self.entities.values() if e.admitted]

    def located(self) -> list[ObjectEntity]:
        """The admitted objects the model still believes are THERE.

        `persistence.object_is_located`: admitted, and above rules 1's forget
        threshold. The sentence that stood here -- "an admitted object is never
        declared gone" -- was the pre-E.2 world; `tick`'s leave branch declares
        it gone once the head has moved twice. `admitted` is "everything I
        still hold" and this is "what I would turn my head to now".
        """
        return [e for e in self.admitted() if object_is_located(e.persistence)]


SLOT_SHARES_TRIAL = SLOT_SHARES[TRIAL]


def _name_judge(store: Any) -> NameJudge | None:
    """BRIEF 702e (2): the name judgement on Tier B through the gist's own
    client (its address, key, model, priority and the 721 JUDGING row read
    through `store`), with a one-word reply's ceiling. None when no Tier B
    address is set: the band is then not asked."""
    from .gist import TierBClient
    from .vocabulary import JUDGE_MAX_TOKENS

    client = TierBClient()
    if not client.url:
        return None
    client.store = store
    client.max_tokens = JUDGE_MAX_TOKENS
    return NameJudge(client)


def _build_vocabulary(detector: ObjectDetector, store: Any) -> tuple[TierBook, VocabularyWorker]:
    """BRIEF 702b: the tiers seeded with the detector's list, the feature cache
    seeded with the plan's seed features, and the off-tick worker whose
    encoder is the offline-built plan beside the detector's."""
    import numpy as np

    from .text_encoder import FeatureCache, TextEncoder

    cache = FeatureCache()
    seed = detector.onnx_path.with_name(detector.onnx_path.stem + ".seed.npz")
    cache.load(seed)
    try:
        cache.load()
    except Exception:  # noqa: BLE001 -- a lost cache is re-encoded, never fatal
        log.warning("perception.objects: the text-feature cache could not be read",
                    exc_info=True)
    if detector._feats is not None:
        cache.put(list(detector.classes),
                  np.asarray(detector._feats[0, :len(detector.classes)]))
    model_dir = detector.onnx_path.parent
    book = TierBook(detector.classes, similar=cosine(cache))
    worker = VocabularyWorker(store, cache,
                              encoder_factory=lambda: TextEncoder(model_dir=model_dir),
                              judge=_name_judge(store))
    return book, worker


class ObjectsStage:
    """One `Stage`, named `objects`. Detect at 1 fps, remember, write rows."""

    name = "objects"

    def __init__(self, faces: Any, *, detector: ObjectDetector | None = None,
                 store: Any = None, clock: Callable[[], float] = time.monotonic,
                 wall: Callable[[], float] = time.time,
                 fps: float = OBJECT_FPS, person_gate_s: float | None = None,
                 persons: Any = None, pose: Any = None, writer: str = OBJECT_WRITER,
                 heartbeat_s: float = ENTITY_HEARTBEAT_S,
                 entities: bool = True, build: bool = True,
                 rehydrate: bool = True,
                 rehydrate_limit: int = OBJECT_REHYDRATE_LIMIT,
                 vocabulary: Any = None, start_worker: bool = True,
                 crops: Any = None) -> None:
        self.faces = faces
        #: BRIEF 765: `thing_crops.ThingCrops`, or None. Fed each detect's
        #: admitted sightings with the frame and the pose; it queues, its own
        #: thread writes (736's instrument, ended by one setting).
        self.crops = crops
        self.persons = persons
        #: TASK 111 D.1. `body_pose.PoseReader`, or None. With one, every object
        #: row carries the bearing THROUGH the head pose beside the camera-frame
        #: one, and the pose it used. Without one the four columns are NULL and
        #: `yaw_frame` says `head_camera`, which is the truth about that row.
        #: The same reader `room.py` takes, and read here exactly as it reads it
        #: -- `PoseReader.latest` is the ONE place the staleness judgement is
        #: made, so the roster and the object rows cannot disagree about whether
        #: there was a pose this tick.
        self.pose = pose
        self.store = store
        self._clock = clock
        self._wall = wall
        self.period_s = 1.0 / float(fps) if fps > 0 else 0.0
        self.person_gate_s = person_gate_s
        self.writer = writer
        self.write_entities = entities
        self.heartbeat_s = float(heartbeat_s)
        self.model = ObjectModel()
        #: BRIEF 702b PART B: the model asks the stage what was looked for
        #: and what a label resolves to; see the block above `RENAME_IOU`.
        self.model.looked_for = self._looked_for
        self.model.resolve_label = self._resolve_label
        self.model.wall = wall
        self._listed_labels: frozenset[str] | None = None
        self._listed_from: tuple[str, ...] | None = None
        self._label_aliases: dict[str, str] = {}
        self._label_tiers: dict[str, str] = {}
        self._label_relations: list[list[str]] = []
        #: `(head yaw deg, wall)` read on the detect path, or None.
        self._view_head: tuple[float, float] | None = None
        self._names_saved_at: float | None = None
        self._names_dirty = False
        self.counters = ObjectCounters()
        self.last: list[ObjectDetection] = []
        self.last_run_at: float | None = None
        self.detect_ms: float = 0.0
        self.detector: ObjectDetector | None = detector
        self.build_error: str | None = None
        self.runtime_attempts: list[str] = ["supplied"] if detector is not None else []
        self._written: dict[str, tuple] = {}
        self._written_at: dict[str, float] = {}
        self._written_located: dict[str, bool] = {}
        self._last_etag: str | None = None
        self.rehydrate = rehydrate
        self.rehydrate_limit = int(rehydrate_limit)
        self.rehydrated_at: str | None = None
        self.rehydrate_error: str | None = None
        self._rehydrated = not rehydrate
        #: BRIEF 414 (4): the blind-interval tracker. Wall clock throughout,
        #: because the row's `start` and `end` are read against other rows.
        self._last_saw_wall: float | None = None
        self._blind_s: dict[str, float] = {}
        self._blind_prev_wall: float | None = None
        self._blind_saved_at: float | None = None
        self.last_blind: dict[str, Any] | None = None
        if self.detector is None and build:
            try:
                self.detector = ObjectDetector()
                self.runtime_attempts = list(self.detector.runtime_attempts)
            except Exception as exc:  # noqa: BLE001 -- a detector that will not build IS the record
                self.build_error = f"{type(exc).__name__}: {exc}"
                log.exception("perception.objects: detector did not build; "
                              "the stage is a no-op and says so on tick_started")
        #: BRIEF 702b: what the detector looks for. A `(book, worker)` pair is
        #: supplied by a test; otherwise built here whenever the detector takes
        #: a list (the YOLOE class-input graph), and absent for a baked one.
        self.book: Any = None
        self.worker: Any = None
        self.vocabulary_error: str | None = None
        self._vocab_restored = False
        self._vocab_published_at: float | None = None
        if vocabulary is not None:
            self.book, self.worker = vocabulary
        elif self.detector is not None and getattr(self.detector, "takes_vocabulary", False):
            try:
                self.book, self.worker = _build_vocabulary(self.detector, store)
            except Exception as exc:  # noqa: BLE001 -- no tiers is the fixed seed, said so
                self.vocabulary_error = f"{type(exc).__name__}: {exc}"
                log.exception("perception.objects: the vocabulary did not build; "
                              "the detector keeps its seed list")
        if self.worker is not None and start_worker:
            self.worker.start()

    # ---- the stage ---------------------------------------------------

    def _rehydrate_once(self) -> None:
        """Read the remembered objects back out of `entities`. Task 36 C.1.

        THE FAULT THIS CLOSES, WITH ITS QUERY. `_mint` counts from 1 in each
        process and the model started every process empty, so every restart
        minted the room again: `obj:shelf:1` on Sunday and `obj:shelf:1` on
        Monday are two different shelves under one key, and the union of the
        counters over a weekend is the 662 rows
        (`SELECT COUNT(*), COUNT(DISTINCT label) FROM entities WHERE
        kind='object'`, gx10-1, 2026-09-13T21:56Z) that C.1 exists to stop
        growing. Association can only ever be as durable as the model it runs
        against, so the model is made durable first.

        WHAT COMES BACK, AND WHAT DOES NOT. Rows with a `yaw` and no
        `merged_into` and no `retired_reason`: a retired row must not be
        re-adopted, or the consolidation would be undone by the restart that
        lands it -- task 35 Part C's lesson, one table over. The persistence
        comes back DECAYED by the row's own age, so a shelf last seen
        yesterday returns at 0.0: remembered, matchable, and not `located`.

        Never fatal. A store with no `query` (the log fallback, `tick.py`), a
        socket that is down, a malformed row: the stage runs exactly as it did
        before this method existed and says so in `describe()`.
        """
        self._rehydrated = True
        self._blind_restore()
        query = getattr(self.store, "query", None)
        if self.store is None or not callable(query):
            self.rehydrate_error = ("the store has no query: the room's objects "
                                    "are not read back on this run (the log "
                                    "fallback is in use, or there is no store)")
            self._record_rehydration()
            return
        try:
            rows = query("entities", {"kind": ENTITY_KIND}, "last_seen desc",
                         self.rehydrate_limit)
        except Exception as exc:  # noqa: BLE001 -- a read that fails costs nothing
            self.rehydrate_error = f"{type(exc).__name__}: {exc}"
            log.warning("perception.objects: could not rehydrate from entities: %s",
                        exc, exc_info=True)
            self._record_rehydration()
            return
        now, wall = self._clock(), self._wall()
        for row in rows or []:
            key, label = row.get("key"), row.get("label")
            yaw = row.get("yaw")
            if (not key or not label or yaw is None
                    or str(row.get("merged_into") or "").strip()
                    or str(row.get("retired_reason") or "").strip()):
                self.counters.rehydrate_skipped += 1
                continue
            seen = _epoch(row.get("last_seen"))
            age = max(0.0, wall - seen) if seen is not None else OBJECT_TTL_S
            confidence = row.get("confidence")
            persistence = decay(
                float(confidence) if isinstance(confidence, (int, float)) else 0.0,
                age, OBJECT_TTL_S)
            # TASK 151. The pose this row's body-frame angle was formed with,
            # read back so the entity is comparable in the same frame as a live
            # one. `yaw_frame` is what says WHICH angle the row carries
            # (`brain/row_keys.py:998-1001`, and `look.py:235-239` reads it the
            # same way): a row whose frame names the camera has no pose,
            # whatever its `head_yaw_deg` column happens to hold -- and a row
            # written before migration 0017 has neither.
            head_yaw = row.get("head_yaw_deg")
            # TASK 151 STEP 3: and the AGE of that pose, gated by the same
            # frame and dropped with it -- a pose the row does not really have
            # has no age either, and an age without a pose would be a number
            # describing nothing.
            pose_age = row.get("pose_age_s")
            if str(row.get("yaw_frame") or "") != BODY_FRAME:
                head_yaw = None
                pose_age = None
            entity = self.model.adopt(
                str(key), str(label), float(yaw), persistence, now=now, age_s=age,
                head_yaw_deg=(float(head_yaw)
                              if isinstance(head_yaw, (int, float)) else None),
                head_pose_age_s=(float(pose_age)
                                 if isinstance(pose_age, (int, float)) else None))
            self.counters.rehydrated += 1
            # Seeded, so the heartbeat does not rewrite the whole table on the
            # first tick of every restart: nothing here is news to the store.
            self._written[entity.key] = self._mark_of(entity.label, entity.bearing_rad)
            self._written_at[entity.key] = now
            self._written_located[entity.key] = object_is_located(persistence)
        self._names_restore()
        self.rehydrated_at = _iso(wall)
        self._record_rehydration()

    def _record_rehydration(self) -> None:
        """One line in the log and one row in the ledger, every time.

        `tick_started` carries `describe()` as it was BEFORE the first tick, so
        the rehydration -- which happens on that first tick -- cannot appear in
        it. A restart is a publish (CLAUDE.md), and "how much of the room came
        back" is exactly the question the publish has to be able to answer
        afterwards, so it is written where a publish can be read: the ledger.
        """
        row = {"event": OBJECTS_REHYDRATED,
               "rows": self.counters.rehydrated,
               "skipped": self.counters.rehydrate_skipped,
               "limit": self.rehydrate_limit,
               "error": self.rehydrate_error}
        log.info("perception.objects: rehydrated %d remembered objects from "
                 "entities (%d skipped)%s", self.counters.rehydrated,
                 self.counters.rehydrate_skipped,
                 "" if self.rehydrate_error is None
                 else f"; {self.rehydrate_error}")
        if self.store is None:
            return
        try:
            self.store.append({**row, "at": _iso(self._wall())}, writer=self.writer)
        except Exception:  # noqa: BLE001
            log.warning("perception.objects: rehydration ledger append failed",
                        exc_info=True)

    def __call__(self, slot: FrameSlot) -> None:
        called = time.perf_counter()
        if not self._rehydrated:
            self._rehydrate_once()
        now = self._clock()
        # BRIEF 702b (b): the list as the detector now holds it, before the
        # model is charged for this tick (`_looked_for`).
        classes = getattr(self.detector, "classes", None)
        if classes is not None and tuple(classes) != self._listed_from:
            self._refresh_list()
        # The model ages on EVERY tick, detector or not -- caveat 8's rule, the
        # same one `FaceStage` and the tracker keep: a frozen camera must decay
        # the room, not hold it.
        self.model.tick(now)
        self._drain_events()
        if self.write_entities:
            self._write_entities()
        if self.detector is None:
            return
        if not self._due(now):
            return
        if self.book is not None:
            self._vocabulary_step()
        frame = getattr(self.faces, "_frame", None)
        last = getattr(self.faces, "last", None)
        fresh = bool(getattr(last, "fresh", False))
        etag = getattr(last, "etag", None)
        if frame is None or not fresh or etag == self._last_etag:
            # Nothing new was copied to the host this tick. Re-running the
            # detector on a frame it already saw would re-assert the same
            # objects as freshly seen, which is the shape of caveat 8's fault.
            self.counters.skipped_stale += 1
            self._blind_account("camera")
            return
        if self._gated(now):
            self.counters.skipped_gate += 1
            self._blind_account("gated")
            return
        t0 = time.perf_counter()
        try:
            found = self.detector.detect(frame)
        except Exception as exc:  # noqa: BLE001 -- a bad frame costs its own tick
            self.counters.errors += 1
            log.exception("perception.objects: detect failed: %s", exc)
            self._blind_account("error")
            return
        self.detect_ms = (time.perf_counter() - t0) * 1000.0
        if self.book is not None:
            # BRIEF 702b (4b): a miss counts only for a name that WAS on the list.
            self.book.observe(found, list(self.detector.classes))
            # BRIEF 702b (d): an alias's box carries the confirmed name.
            found = [d if d.label == self.book.label(d.raw_label)
                     else dataclasses.replace(d, label=self.book.label(d.raw_label))
                     for d in found]
        self._refresh_list()
        self.last = found
        self.last_run_at = now
        self._last_etag = etag
        self.counters.runs += 1
        self.counters.detections += len(found)
        h, w = frame.shape[:2]
        # TASK 151. The pose THESE detections were taken at, read through the
        # one place the `POSE_STALE_S` judgement is made (`_head_pose`), so the
        # matcher forms the detection's body-frame angle with the pose of this
        # tick and the entity's with the pose of its own last sighting. The
        # pose is read here and not inside the model because the model has no
        # reader -- the same division as `entity_rows`.
        # TASK 151 STEP 3: the AGE comes too, and is recorded on whatever
        # entity the detection lands on. `entity_rows` no longer reads a pose
        # of its own, so this is the only place a pose enters an object row.
        # BRIEF 832: the PITCH too, off the same `head` -- one reading, one
        # instant, one source with the yaw -- so `_in_place` compares a
        # place's height in the body frame and a nod moves nothing.
        # BRIEF 837: THAT INSTANT IS THE FRAME'S, NOT THE TICK'S. The tick's
        # wall time is after the detect, and the frame was captured before it
        # arrived; a head that moved in between put every box of the frame at
        # the wrong body bearing and elevation, which 830's place test read
        # as another place. The frame's instant is gaze's (`frame_instant`:
        # the arrival less the Pi's stated age, or the arrival, or this wall
        # time when the slot carries neither), and `frame_pose` interpolates
        # the measured head to it -- or falls back, as it always did, to the
        # sent pose (marked) or None. `head_age` is then against the frame.
        wall = self._wall()
        frame_at, frame_at_source = frame_instant(slot, wall=lambda: wall)
        head, head_age = self._head_pose(frame_at)
        self._view_head = None if head is None else (float(head.yaw_deg), wall)
        self.model.sight(found, now, (int(w), int(h)),
                         head_yaw_deg=None if head is None else head.yaw_deg,
                         head_pose_age_s=None if head is None else head_age,
                         head_pose_source=None if head is None else head.source,
                         head_pitch_deg=head_pitch_down_deg(head),
                         frame_at=frame_at, frame_at_source=frame_at_source)
        if found and any(e.last_seen == now and (len(e.names) > 1 or e.renames)
                         for e in self.model.entities.values()):
            #: BRIEF 731: a sighting moves the weight table (`_vote`'s
            #: `DETECT_WEIGHT`), and the weights ride the names row; without
            #: this only a look or a rename wrote it, so a detector-only
            #: weight was never written and a restart read `weights {}`.
            #: Only a thing the row carries (`_names_persist`'s filter) dirties
            #: it; `NAMES_PERSIST_S` still throttles the write.
            self._names_dirty = True
        if self.crops is not None:
            self._offer_crops(frame, now, head, called)
        # BRIEF 414 (4): THE STAGE SAW SOMETHING when an ADMITTED object was
        # sighted on this run -- not on a raw detection: in the 11-08 dark
        # (15:02 to 16:28Z) the detector returned a sparse low-confidence box
        # every few runs and none of them admitted or held anything.
        if any(e.admitted and e.last_seen == now for e in self.model.entities.values()):
            self._blind_close()
        else:
            self._blind_account("nothing_seen")
        self._drain_events()
        if self.write_entities:
            self._write_entities()

    def _offer_crops(self, frame: Any, now: float, head: Any, called: float) -> None:
        """BRIEF 765: this run's admitted sightings to the crop collector.
        Never raises into the tick; the collector skips when the tick is
        already behind (`spent_ms`) and writes on its own thread."""
        try:
            things = []
            for e in self.model.entities.values():
                if not (e.admitted and e.last_seen == now and e.bbox is not None):
                    continue
                cam = math.degrees(e.bearing_rad)
                things.append(Thing(
                    key=e.key, label=e.label, bbox=tuple(e.bbox), camera_bearing_deg=cam,
                    body_yaw_deg=body_frame_yaw_deg(
                        None if head is None else head.yaw_deg, e.bearing_rad)))
            self.crops.offer(frame, things, wall=self._wall(), head=head,
                             spent_ms=(time.perf_counter() - called) * 1000.0)
        except Exception:  # noqa: BLE001 -- an instrument never costs the tick
            log.warning("perception.objects: the thing crops failed", exc_info=True)

    # ---- BRIEF 702b PART B: what was looked for, and the names ---------

    def _refresh_list(self) -> None:
        """The labels the detector's list covers (each name's own label and
        the label it resolves to), the alias table and each label's tier.
        Once a detect, between ticks: a dict pass over the list."""
        classes = getattr(self.detector, "classes", None)
        if classes is None:
            self._listed_labels = None
            return
        self._listed_from = tuple(classes)
        labels = {normalise(n) for n in classes}
        if self.book is not None:
            labels |= {self.book.label(n) for n in classes}
            self._label_aliases = self.book.label_aliases()
            self._label_tiers = self.book.label_tiers()
            # BRIEF 702f revision (B): the kind relations, label spelling.
            self._label_relations = [list(r) for r in self.book.label_relations()]
            self.model.relations = frozenset(tuple(r) for r in self._label_relations)
        self._listed_labels = frozenset(labels)

    def _resolve_label(self, label: str) -> str:
        return self._label_aliases.get(label, label)

    def label_relations(self) -> list[list[str]]:
        """BRIEF 702f revision (B)(i): the kind relations, `[specific,
        general]`, label spelling. `room_now.object_relations`."""
        return [list(r) for r in self._label_relations]

    def label_aliases(self) -> dict[str, str]:
        """BRIEF 702b (d): the one alias table, label spelling: the fixed
        entries and the book's joins. `room_now.object_aliases`."""
        from .detect_objects import ALIASES

        return {**ALIASES, **self._label_aliases}

    def thing_new(self, entity: ObjectEntity) -> bool:
        """BRIEF 702b (c): `ObjectEntity.thing_new`, and its name confirmed
        (not a trial name; a stage with no book has no trial)."""
        return entity.thing_new and self._label_tiers.get(entity.label) != TRIAL

    def _looked_for(self, entity: ObjectEntity) -> bool:
        """BRIEF 702b (b): on this tick, was this thing looked for? Its name
        -- the label, what it resolves to, or a name in its history -- on the
        detector's list, AND its place in view."""
        listed = self._listed_labels
        if listed is not None and not (
                entity.label in listed or self._resolve_label(entity.label) in listed
                or any(n in listed for n in entity.names)):
            return False
        return self._in_view(entity)

    def _in_view(self, entity: ObjectEntity) -> bool:
        """Its body-frame angle within the half field of the head's last read
        yaw. No pose on either side, or a pose older than `VIEW_POSE_MAX_S`,
        is the pre-702b arm: in view."""
        if self._view_head is None:
            return True
        yaw, at = self._view_head
        if self._wall() - at > VIEW_POSE_MAX_S:
            return True
        body = body_frame_yaw_deg(entity.head_yaw_deg, entity.bearing_rad)
        if body is None:
            return True
        return abs(yaw - body) <= VIEW_HALF_FOV_DEG

    def _names_restore(self) -> None:
        """The history of names, carried across a restart from its row."""
        getter = getattr(self.store, "get", None)
        if not callable(getter):
            return
        try:
            row = getter("state", OBJECT_NAMES_STATE_KEY)
        except Exception:  # noqa: BLE001 -- a lost history costs only itself
            return
        payload = row.get("json") if isinstance(row, dict) else None
        things = payload.get("things") if isinstance(payload, dict) else None
        if not isinstance(things, dict):
            return
        for key, rec in things.items():
            entity = self.model.entities.get(key)
            if entity is None or not isinstance(rec, dict):
                continue
            names = rec.get("names")
            if isinstance(names, dict):
                entity.names = {str(k): int(v) for k, v in names.items()
                                if isinstance(v, (int, float)) and not isinstance(v, bool)}
                entity.names.setdefault(entity.label, 0)
            renames = rec.get("renames")
            if isinstance(renames, list):
                entity.renames = [list(r) for r in renames if isinstance(r, list)][-RENAMES_KEEP:]
            weights = rec.get("weights")
            if isinstance(weights, dict):
                # BRIEF 702f (C): the weight table, `[weight, wall]` each.
                entity.weights = {
                    str(k): [float(v[0]), float(v[1])] for k, v in weights.items()
                    if isinstance(v, list) and len(v) == 2
                    and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v)}

    def _names_persist(self, *, force: bool = False) -> None:
        """The things with more than one name, the newest `NAMES_KEEP`, in
        one `state` row at most every `NAMES_PERSIST_S`."""
        if not self._names_dirty or self.store is None:
            return
        wall = self._wall()
        if (not force and self._names_saved_at is not None
                and wall - self._names_saved_at < NAMES_PERSIST_S):
            return
        things = sorted((e for e in self.model.entities.values()
                         if len(e.names) > 1 or e.renames),
                        key=lambda e: -e.last_seen)[:NAMES_KEEP]
        payload = {"at": _iso(wall), "things": {
            e.key: {"label": e.label, "names": dict(e.names), "renames": e.renames,
                    "also_called": e.also_called,
                    "weights": {n: [round(w, 4), at] for n, (w, at) in e.weights.items()}}
            for e in things}}
        try:
            self.store.set("state", OBJECT_NAMES_STATE_KEY, {"json": payload},
                           writer=self.writer)
            self._names_saved_at = wall
            self._names_dirty = False
        except Exception:  # noqa: BLE001
            log.warning("perception.objects: the names row could not be written",
                        exc_info=True)

    # ---- BRIEF 702b: the list the detector is given ------------------

    def _vocabulary_step(self) -> None:
        """Between ticks: the look's names, the nightly's set, the tiers'
        transitions, and -- when the list changed and every name on it is
        encoded -- one `set_vocabulary`. Pure Python and one array copy; the
        encoder runs on the worker's thread, never here."""
        import numpy as np

        book, worker, det = self.book, self.worker, self.detector
        if not self._vocab_restored:
            self._vocab_restored = True
            row = worker.read_state() if worker is not None else None
            if row:
                book.restore(row)
        if worker is not None:
            looks, standing = worker.take()
            for names in looks:
                book.propose(names)
                # BRIEF 702f (4): each name the look gave weighs on the one
                # thing in view that carries it (its label spelling).
                self.model.look([book.label(n) for n in
                                 (clean_name(x) for x in names[:MAX_LOOK_OBJECTS]) if n],
                                in_view=self._in_view)
                self._names_dirty = True
            if standing:
                # BRIEF 702e: the nightly's set; it joins nothing.
                book.apply_standing(standing.get("names") or (), built=standing.get("at"))
            exchange(book, worker)
        book.step()
        listed = book.listed()
        if worker is not None:
            worker.want(listed + book.candidates()[:SLOT_SHARES_TRIAL])
        cache = getattr(worker, "cache", None)
        ready = [n for n in listed if cache is not None and cache.get(n) is not None]
        if ready and ready != list(det.classes):
            det.set_vocabulary(ready, np.stack([cache.get(n) for n in ready]))
            self.counters.vocabulary_sets += 1
        wall = self._wall()
        if worker is not None and (self._vocab_published_at is None
                                   or wall - self._vocab_published_at >= VOCAB_POLL_S):
            self._vocab_published_at = wall
            worker.publish(book.snapshot())

    # ---- BRIEF 414 (4): the stage's blind intervals ------------------

    def _blind_account(self, reason: str) -> None:
        """Charge the seconds since the last due tick to `reason`, and persist
        the open interval at most every `BLIND_PERSIST_S`, so a restart carries
        it (`_blind_restore`)."""
        wall = self._wall()
        if self._blind_prev_wall is not None:
            dt = max(0.0, wall - self._blind_prev_wall)
            self._blind_s[reason] = self._blind_s.get(reason, 0.0) + dt
        self._blind_prev_wall = wall
        self._blind_persist(wall)

    def _blind_close(self) -> None:
        """A sighting: the gap since the last one closes. At least
        `STAGE_BLIND_MIN_S` of it is one `stage.blind` row (start, end, reason,
        `reasons_s`), and a shorter one is nothing -- 419's spans already join a
        gap under 15 minutes."""
        wall = self._wall()
        last = self._last_saw_wall
        if self._blind_prev_wall is not None:
            dt = max(0.0, wall - self._blind_prev_wall)
            if dt > 0.0:
                self._blind_s["nothing_seen"] = (
                    self._blind_s.get("nothing_seen", 0.0) + dt)
        if last is not None and (wall - last) >= STAGE_BLIND_MIN_S:
            reasons = {k: round(v, 1) for k, v in sorted(self._blind_s.items()) if v > 0}
            reason = (max(self._blind_s.items(), key=lambda kv: kv[1])[0]
                      if self._blind_s else "unrecorded")
            row = {"event": STAGE_BLIND, "stage": self.name,
                   "start": _iso(last), "end": _iso(wall),
                   "s": round(wall - last, 1), "reason": reason,
                   "reasons_s": reasons}
            self.counters.blind_rows += 1
            self.last_blind = row
            log.info("perception.objects: blind %s to %s (%.0f s, %s)",
                     row["start"], row["end"], row["s"], reason)
            if self.store is not None:
                try:
                    self.store.append({**row, "at": _iso(wall)}, writer=self.writer)
                except Exception:  # noqa: BLE001
                    log.warning("perception.objects: stage.blind append failed",
                                exc_info=True)
        wrote = self.last_blind is not None and self.last_blind.get("end") == _iso(wall)
        self._last_saw_wall = wall
        self._blind_s = {}
        self._blind_prev_wall = wall
        # At most once a minute while the stage is seeing (1 Hz sightings must
        # not become 1 Hz state writes); at once when a row was just written.
        self._blind_persist(wall, force=wrote)

    def _blind_persist(self, wall: float, *, force: bool = False) -> None:
        if self.store is None or self._last_saw_wall is None:
            return
        if (not force and self._blind_saved_at is not None
                and (wall - self._blind_saved_at) < BLIND_PERSIST_S):
            return
        self._blind_saved_at = wall
        setter = getattr(self.store, "set", None)
        if not callable(setter):
            return
        payload = {"last_saw": _iso(self._last_saw_wall), "ts": _iso(wall),
                   "reasons_s": {k: round(v, 1) for k, v in self._blind_s.items()}}
        try:
            setter("state", BLIND_STATE_KEY, {"json": payload}, writer=self.writer)
        except Exception:  # noqa: BLE001 -- a lost heartbeat costs one interval's start
            log.warning("perception.objects: %s write failed", BLIND_STATE_KEY,
                        exc_info=True)

    def _blind_restore(self) -> None:
        """At startup: the previous process's last sighting and the seconds it
        had charged, plus its downtime charged to `restart` -- so the interval
        that spans a restart is ONE row whose start is the last thing the stage
        saw, not the moment this process came up."""
        getter = getattr(self.store, "get", None)
        if self.store is None or not callable(getter):
            return
        try:
            row = getter("state", BLIND_STATE_KEY)
        except Exception:  # noqa: BLE001
            return
        payload = row.get("json") if isinstance(row, dict) else None
        if not isinstance(payload, dict):
            return
        last, ts = _epoch(payload.get("last_saw")), _epoch(payload.get("ts"))
        if last is None:
            return
        wall = self._wall()
        carried = payload.get("reasons_s")
        self._blind_s = {str(k): float(v) for k, v in (carried or {}).items()
                         if isinstance(v, (int, float)) and not isinstance(v, bool)}
        down = max(0.0, wall - (ts if ts is not None else last))
        self._blind_s["restart"] = self._blind_s.get("restart", 0.0) + down
        self._last_saw_wall = last
        self._blind_prev_wall = wall

    def _due(self, now: float) -> bool:
        if self.period_s <= 0.0:
            return True
        if self.last_run_at is not None and (now - self.last_run_at) < self.period_s:
            self.counters.skipped_cadence += 1
            return False
        return True

    def _gated(self, now: float) -> bool:
        """rules 10: "gated on a person seen within 300 s". Off unless asked."""
        if self.person_gate_s is None or self.persons is None:
            return False
        last = getattr(self.persons.people, "last_person_seen", None)
        if last is None:
            return True
        return (now - float(last)) > self.person_gate_s

    # ---- the rows ----------------------------------------------------

    def _head_pose(self, wall: float) -> tuple[Any, float | None]:
        """The pose to compensate with, and how old it is. TASK 111 D.1.

        `room.RoomStage._head_pose`, verbatim in behaviour and for its reason:
        `PoseReader.frame_pose` is the one place the pose is chosen (BRIEF
        639c) -- the MEASURED head, since the camera sees from where the head
        is and with the head frozen the SENT pose is wrong by every degree it
        failed to follow; else the sent pose, MARKED (`FramePose.source`, on
        `ObjectEntity.head_pose_source` and the `room_now.objects[]` row's
        `pose_source`, counted `poses_measured` / `poses_sent`) -- and
        `POSE_STALE_S` is judged inside it. A second rule here is how the
        roster and the object rows end up disagreeing about which pose there
        was on a tick.

        `wall` is a `time.time()` reading on gx10-1 and is the ONLY clock that
        may be differenced against the row's `received_at`; see `body_pose.py`.
        BRIEF 837: the caller passes the FRAME's instant (`frame_instant`), so
        the pose is the head's when the frame was taken and its age is
        against that instant.
        """
        if self.pose is None:
            return None, None
        reader = getattr(self.pose, "frame_pose", None)
        if callable(reader):
            head = reader(wall)
        else:
            sent = self.pose.latest(now=wall)
            head = (None if sent is None else FramePose(
                yaw_deg=sent.yaw_deg, pitch_deg=sent.pitch_deg, source=SOURCE_SENT,
                age_s=sent.age_s(now=wall)))
        if head is None:
            return None, None
        if head.source == SOURCE_SENT:
            self.counters.poses_sent += 1
        else:
            self.counters.poses_measured += 1
        return head, round(head.age_s, 4)

    def entity_rows(self) -> dict[str, dict[str, Any]]:
        """One row per ADMITTED object. Columns: exactly what the ACL allows.

        TASK 111 D.1: the compensated bearing rides beside the camera one.
        `yaw` and `frame` keep their meaning for ever -- camera-relative
        radians, `head_camera` -- so no consumer's reading of an existing key
        changes on the day a pose first arrives. The compensated angle has its
        own keys and its own frame name, which is `room.py`'s rule and the
        reason the roster row is shaped the way it is.

        **Why the compensation is here and not at the brain's call site.** The
        brain has the CURRENT head yaw at best, and the bearing it would be
        compensating may have been taken at another head yaw entirely -- an
        object answer with `located: false` is an answer from memory. Adding
        today's yaw to a bearing recorded during another pan swaps one silent
        frame error for another. Here, both numbers are in hand at once. And
        `state.body_pose` is one replaced row with no history, so nothing can
        ask afterwards what the head was doing when this bearing was taken;
        that is why `head_yaw_deg` and `pose_age_s` are written down rather
        than looked up.

        **TASK 151 STEP 3: THE ROW'S TWO ANGLES COME FROM ONE MOMENT, AND
        UNTIL NOW THEY DID NOT.** This method used to read the CURRENT pose
        (`self._head_pose(wall)`) and pair it with `entity.bearing_rad`, which
        is the bearing of the entity's LAST SIGHTING -- a heartbeat write five
        minutes after a head turn put today's head yaw beside a bearing taken
        at another one and called the difference `body_yaw_deg`. Three
        consequences, all measured or read in results 151 finding 3:

          * the compensated angle was wrong by the whole head excursion
            between the sighting and the write, which under face tracking is
            the excursion that made a stored camera bearing stale in a median
            2.54 s (section M);
          * `head_yaw_deg` on the row claimed to be "the pose the compensation
            used" and was, but the compensation itself was of the wrong
            bearing, so the arithmetic checked out and the answer did not --
            the paragraph above says a frame error can be swapped for another
            silently, and this was the one inside the house;
          * `_rehydrate_once` reads this very row back as "the pose that
            applied when this bearing was taken" (step 2's `head_yaw_deg`
            field), so **the rehydrated arm inherited it** and a restart
            handed the repaired matcher a pose from the wrong instant.

        The fix is the PERSON ROW's arrangement, which has always been right:
        `room.py:entity_rows` forms a person's `body_yaw_deg` from the bearing
        off `entity.bbox` and the pose of that same tick, and its own comment
        says why -- "splitting them would leave two angles from two different
        moments on one row". An object's bearing is older than the tick, so the
        pose has to travel WITH it: `ObjectEntity.head_yaw_deg` and
        `head_pose_age_s`, recorded at the sighting in `see`, and nothing here
        asks the reader for a pose at all. The fold in `room.py:_objects` takes
        the same three off the same entity, so the row and the snapshot are one
        reading of one object and not two.

        It is self-correcting at the next sighting, which is why the
        instrument for it is a test and not a count.
        """
        wall = self._wall()
        now = self._clock()
        rows: dict[str, dict[str, Any]] = {}
        for entity in self.model.admitted():
            #: `bearing_rad` is positive RIGHT and contract 3.5's `yaw_deg` is
            #: positive LEFT, so the body-frame angle is `head_yaw - bearing`.
            #: The same subtraction, for the same reason, as
            #: `room.py:830-832` and `gaze.head_frame_target`; the three are
            #: asserted equal on one input, because two spellings of one
            #: geometry is how an axis ends up mirrored in one place only.
            #: TASK 151 moved the arithmetic into `body_frame_yaw_deg` and
            #: changed NOTHING about it: same subtraction, same rounding, same
            #: value. `_match` is now the second consumer of this geometry and
            #: the comment above is the reason it may not be typed twice.
            #: STEP 3 changed only WHICH POSE goes in: the entity's own, from
            #: the sighting `bearing_rad` was taken at, so both arguments are
            #: one moment's. See this method's docstring.
            body_yaw = body_frame_yaw_deg(entity.head_yaw_deg, entity.bearing_rad)
            body_yaw = None if body_yaw is None else round(body_yaw, 2)
            rows[entity.key] = {
                "kind": ENTITY_KIND,
                "label": entity.label,
                "confidence": round(max(0.0, min(1.0, entity.persistence)), 4),
                "last_seen": _iso(wall - (now - entity.last_seen)),
                "source": ENTITY_SOURCE,
                "frame": IDENTITY_TF,
                "yaw": round(entity.bearing_rad, 4),
                # Migration 0017. All four NULL with no pose, and `yaw_frame`
                # then names the camera -- a consumer reads THAT to know which
                # angle it has, never the presence of a number.
                "body_yaw_deg": body_yaw,
                "yaw_frame": IDENTITY_TF if body_yaw is None else BODY_FRAME,
                "head_yaw_deg": (None if entity.head_yaw_deg is None
                                 else round(entity.head_yaw_deg, 2)),
                "pose_age_s": entity.head_pose_age_s,
            }
        return rows

    @staticmethod
    def _mark_of(label: str, yaw: float) -> tuple:
        """What a CONSUMER decides on: the class and the bearing bucket.

        TASK 111 D.1 DELIBERATELY LEAVES THIS ON THE CAMERA FRAME. The
        compensated angle moves whenever the HEAD moves, so bucketing on it
        would rewrite every admitted object on every pan -- a stationary shelf
        re-written tens of times a minute because the robot looked around it.
        What a consumer acts on is still "this class, at about this angle in
        front of the camera", and that is what decides whether the row changed.
        The compensated columns ride along on the writes this rule allows.
        """
        return (label, round(float(yaw) / BEARING_EPS_RAD))

    def _write_entities(self) -> None:
        """On change, and -- while the row is still located -- every
        `heartbeat_s`. See `ENTITY_HEARTBEAT_S`.

        **The heartbeat stops at the forget threshold (task 36 C.1), and it has
        to.** The heartbeat exists to carry a decaying confidence into the
        table; once the confidence has decayed below `OBJECT_FORGET_TH` there
        is nothing left to carry, and the row is no longer one any reader will
        act on. Before this, every admitted object was rewritten every 5 s for
        the life of the process whatever its confidence -- 13 writes a second
        on a model holding 65 of them, and with C.1's rehydration reading
        hundreds of remembered rows back in it would have been ten times that,
        for rows saying 0.0 over and over.
        `_written_located` buys the one write that matters: the row IS written
        the first time it falls below the threshold, so the table always ends
        up holding the number the route's own forget rule reads.
        """
        if self.store is None:
            return
        now = self._clock()
        for key, row in self.entity_rows().items():
            # NOT `confidence`: it decays every tick and is never a reason to
            # write. It rides whatever write happens, as the bearing does on a
            # person's row (`RoomStage._signature_of`).
            mark = self._mark_of(row["label"], row["yaw"])
            located = object_is_located(float(row["confidence"]))
            due = (located and (now - self._written_at.get(key, float("-inf")))
                   >= self.heartbeat_s)
            # The one write on the way down: it was located when last written
            # and is not now.
            forgotten = self._written_located.get(key, False) and not located
            if self._written.get(key) == mark and not due and not forgotten:
                continue
            self._written[key] = mark
            self._written_at[key] = now
            self._written_located[key] = located
            try:
                self.store.set("entities", key, row, writer=self.writer)
                self.counters.entity_writes += 1
            except Exception:  # noqa: BLE001
                self.counters.write_failures += 1
                log.warning("perception.objects: entities[%s] write failed", key,
                            exc_info=True)

    def _drain_events(self) -> None:
        # TASK 151 STEP 4. THE MODEL COUNTS, THE STAGE REPORTS -- and the mirror
        # happens before the store check, so a run on the log fallback still
        # carries the number on `tick_summary` and in `describe()`. Assignment
        # and not `+=`: the model's count is cumulative for the life of the
        # process and so is this counter, and adding a cumulative total to
        # itself every tick is the fault this line is one keystroke away from.
        self.counters.re_mints = self.model.re_mints
        self.counters.re_mints_rehydrated = self.model.re_mints_rehydrated
        self.counters.releaves_suppressed = self.model.releaves_suppressed
        self.counters.renames = self.model.renames
        self.counters.in_place = self.model.in_place
        if self.model.rename_events:
            self._names_dirty = True
        if self.store is None:
            self.model.enters.clear()
            self.model.leaves.clear()
            self.model.re_mint_events.clear()
            self.model.rename_events.clear()
            if self.book is not None:
                self.book.refusal_events.clear()
            return
        #: BRIEF 702f (2): a refused join is a ledger row naming the pair
        #: that blocked it (the book records it once).
        refused = list(self.book.refusal_events) if self.book is not None else []
        if self.book is not None:
            self.book.refusal_events.clear()
        for event in (*self.model.enters, *self.model.leaves,
                      *self.model.re_mint_events, *self.model.rename_events, *refused):
            if event["event"] == OBJECT_ENTER:
                self.counters.admitted += 1
            try:
                self.store.append({**event, "at": _iso(self._wall())},
                                  writer=self.writer)
            except Exception:  # noqa: BLE001
                log.warning("perception.objects: ledger append failed", exc_info=True)
        self.model.enters.clear()
        self.model.leaves.clear()
        self.model.re_mint_events.clear()
        self.model.rename_events.clear()
        self._names_persist()

    # ---- the record --------------------------------------------------

    def describe(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "fps": round(1.0 / self.period_s, 3) if self.period_s else None,
            "fps_rules_row": ('docs/rules/perception.md section 10, "Worker '
                              'cadences": object detector 1.0 fps'),
            "person_gate_s": self.person_gate_s,
            "bearing": {
                "frame": IDENTITY_TF,
                "focal_px_at_1920": 834.52,
                "hfov_deg": 98.0,
                "formula": "theta = atan((cx - W/2) / f_x), f_x = (W/2)/tan(HFOV/2)",
                "source": ("docs/results/31-head-perception-slice-1.md, Part B.1 "
                           "pixel_scale; reused, not re-derived"),
            },
            "entities": {"kind": ENTITY_KIND, "key_prefix": KEY_PREFIX,
                         "writer": self.writer},
            "association": {
                "rule": ("same class AND (|d bearing| <= "
                         f"{OBJECT_MATCH_BEARING_DEG} deg AND size ratio <= "
                         f"{OBJECT_MATCH_SIZE_RATIO}) OR box IoU >= "
                         f"{OBJECT_MATCH_IOU}; one detection per entity per "
                         "frame"),
                # TASK 151. WHICH FRAME THE BEARING CLAUSE COMPARED IN, on this
                # boot, from the thing that decides it -- the presence of a
                # pose reader -- and not from a sentence. `tick_started`
                # carries `describe()`, so a restart can be read afterwards for
                # whether the matcher was frame-true on it.
                "bearing_frame": (BODY_FRAME if self.pose is not None
                                  else IDENTITY_TF),
                "bearing_frame_fallback": IDENTITY_TF,
                "bearing_frame_rule": (
                    "per candidate and per detection: the body frame when BOTH "
                    "sides have the pose their bearing was taken at, else the "
                    "camera frame; a missing pose is never read as zero"),
                "bearing_tol_deg": OBJECT_MATCH_BEARING_DEG,
                "bearing_tol_rad": OBJECT_MATCH_BEARING_RAD,
                "size_ratio_tol": OBJECT_MATCH_SIZE_RATIO,
                "iou": OBJECT_MATCH_IOU,
                "grid_cell": "dropped (task 36 C.1); see persistence.py",
                # BRIEF 830: asked only when the clauses above refuse, before
                # any new key: the thing of the name known in its place.
                "place_deg": PLACE_DEG,
                "derivation": "bench/36/gx10-1/tolerance.json",
            },
            "rehydrate": {
                "enabled": self.rehydrate,
                "at": self.rehydrated_at,
                "limit": self.rehydrate_limit,
                "error": self.rehydrate_error,
                "rows": self.counters.rehydrated,
                "skipped": self.counters.rehydrate_skipped,
            },
            "counters": vars(self.counters),
            "located": len(self.model.located()),
            # BRIEF 414 (4): the open interval, if any, and the last row.
            "blind": {
                "min_s": STAGE_BLIND_MIN_S,
                "last_saw": (None if self._last_saw_wall is None
                             else _iso(self._last_saw_wall)),
                "open_reasons_s": {k: round(v, 1) for k, v in self._blind_s.items()},
                "last_row": self.last_blind,
            },
        }
        out["vocabulary"] = (
            {"error": self.vocabulary_error} if self.book is None else
            {"size": len(self.book.listed()), "shares": dict(SLOT_SHARES),
             "worker": self.worker.describe() if self.worker is not None else None})
        out["thing_crops"] = (None if self.crops is None else self.crops.describe())
        if self.detector is not None:
            out["detector"] = self.detector.describe()
        else:
            out["detector"] = {"error": self.build_error,
                               "runtime_attempts": list(self.runtime_attempts)}
        return out

    def close(self) -> None:
        # BRIEF 414 (4): the stop's own moment, so the next process charges
        # the downtime to `restart` from here and not from the last heartbeat.
        with contextlib.suppress(Exception):
            self._blind_persist(self._wall(), force=True)
        with contextlib.suppress(Exception):
            self._names_persist(force=True)
        if self.worker is not None:
            with contextlib.suppress(Exception):
                self.worker.close()
        if self.crops is not None:
            with contextlib.suppress(Exception):
                self.crops.close()
        if self.detector is not None:
            self.detector.close()


__all__ = [
    "ENTITY_KIND", "KEY_PREFIX", "OBJECT_FPS", "OBJECT_REHYDRATE_LIMIT",
    "PERSON_GATE_S", "ObjectCounters", "ObjectEntity", "ObjectModel",
    "ObjectsStage", "bearing_and_width", "body_frame_yaw_deg", "grid_cell",
    "iou",
]
