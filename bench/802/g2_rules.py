"""BRIEF 802 Part B, arm G2 UNFITTED: the fixed rules over the landmarks.

Planning 2026-12-05: S2 has one NEAR hold per prompt and no FAR pass, so no
fitted classifier can be scored. G2 runs unfitted:
  * the package's own pretrained gesture head (MediaPipe Gesture Recognizer's
    canned classes) where it has a class for the gesture;
  * fixed geometric rules on the hand and body landmarks for the rest.
THESE RULES ARE WRITTEN AND COMMITTED BEFORE ANY OUTPUT ON HIS FRAMES IS LOOKED
AT. No threshold below was tuned on his holds; every number is a round guess
stated here first, and a later change would be a new commit that says so.

Inputs per frame (image-normalised x, y in [0, 1], y down):
  hand: {"lm": 21 x (x, y, z), "head": (category, score)}  (0..2 hands)
  pose: 33 x (x, y, z, visibility) or None
Output per hold: one of GESTURES or "none".
"""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence

GESTURES = ("stop", "shh", "one_moment", "phone_to_ear", "cupped_ear", "thumbs_up",
            "thumbs_down", "nod", "head_shake", "shrug", "wave", "beckon", "point_object",
            "point_robot", "point_self", "peace")
NONE = "none"

#: The pretrained head's classes mapped onto the session's gestures. The head
#: has no class for the others; ILoveYou, Closed_Fist and None map to nothing.
HEAD_MAP = {"Open_Palm": "stop", "Thumb_Up": "thumbs_up", "Thumb_Down": "thumbs_down",
            "Victory": "peace", "Pointing_Up": "one_moment"}
HEAD_MIN_SCORE = 0.5

# hand landmark indices
WRIST = 0
THUMB = (1, 2, 3, 4)
INDEX = (5, 6, 7, 8)
MIDDLE = (9, 10, 11, 12)
RING = (13, 14, 15, 16)
PINKY = (17, 18, 19, 20)
# pose landmark indices
NOSE, L_EAR, R_EAR, MOUTH_L, MOUTH_R = 0, 7, 8, 9, 10
L_SH, R_SH, L_HIP, R_HIP = 11, 12, 23, 24

#: A finger is extended when its tip is this much farther from the wrist than
#: its PIP joint.
EXTEND_RATIO = 1.15
#: The thumb is extended when its tip is this far from the index MCP, in palm
#: lengths (wrist to middle MCP).
THUMB_OUT_PALMS = 0.6
#: "Near" a face point, in shoulder widths.
NEAR_MOUTH_SW = 0.45
NEAR_EAR_SW = 0.55
NEAR_CHEST_SW = 0.6
#: Pointing at the camera foreshortens the index: its 2D length (MCP to tip)
#: under this fraction of the palm length reads as "at the robot".
FORESHORTEN = 0.55
#: Within this many degrees of straight up is "raised finger".
UP_DEG = 35.0
#: A static label stands for the hold when it is at least this share of the
#: frames in which a hand was found (and at least MIN_FRAMES frames).
STATIC_SHARE = 0.30
MIN_FRAMES = 3
#: Oscillation: at least this many direction reversals whose swing exceeds
#: the amplitude (in shoulder widths, or palm lengths for the hand).
REVERSALS = 2
NOD_AMP_SW = 0.06
SHAKE_AMP_SW = 0.06
WAVE_AMP_SW = 0.10
#: Shrug: shoulders rise this far (shoulder widths) above the hold's first
#: fifth, with no hand at the face.
SHRUG_RISE_SW = 0.08
#: Beckon: the count of extended fingers (index..pinky) swings between >= 3
#: and <= 1 at least this many times.
BECKON_SWINGS = 2


def _d(a: Sequence[float], b: Sequence[float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def finger_extended(lm, finger) -> bool:
    mcp, pip, _dip, tip = finger
    return _d(lm[tip], lm[WRIST]) > EXTEND_RATIO * _d(lm[pip], lm[WRIST])


def palm_len(lm) -> float:
    return max(_d(lm[WRIST], lm[MIDDLE[0]]), 1e-6)


def thumb_out(lm) -> bool:
    return _d(lm[THUMB[3]], lm[INDEX[0]]) > THUMB_OUT_PALMS * palm_len(lm)


def extended(lm) -> dict[str, bool]:
    return {"thumb": thumb_out(lm), "index": finger_extended(lm, INDEX),
            "middle": finger_extended(lm, MIDDLE), "ring": finger_extended(lm, RING),
            "pinky": finger_extended(lm, PINKY)}


def n_fingers(ext: dict[str, bool]) -> int:
    return sum(ext[k] for k in ("index", "middle", "ring", "pinky"))


def index_only(ext: dict[str, bool]) -> bool:
    return ext["index"] and not (ext["middle"] or ext["ring"] or ext["pinky"])


def shoulder_width(pose) -> float | None:
    if pose is None:
        return None
    return max(_d(pose[L_SH], pose[R_SH]), 1e-6)


def static_label(hand, pose) -> str:
    """One frame, one hand: a label or NONE. The head first, then the rules."""
    lm = hand["lm"]
    cat, score = hand.get("head") or (None, 0.0)
    ext = extended(lm)
    sw = shoulder_width(pose)
    tip = lm[INDEX[3]]
    wrist = lm[WRIST]
    if pose is not None and sw is not None:
        mouth = ((pose[MOUTH_L][0] + pose[MOUTH_R][0]) / 2, (pose[MOUTH_L][1] + pose[MOUTH_R][1]) / 2)
        ears = (pose[L_EAR], pose[R_EAR])
        chest = ((pose[L_SH][0] + pose[R_SH][0]) / 2,
                 (pose[L_SH][1] + pose[R_SH][1]) / 2 + 0.5 * sw)
        # 1. finger to lips
        if ext["index"] and _d(tip, mouth) < NEAR_MOUTH_SW * sw:
            return "shh"
        # 2. a hand at the ear: open (>= 3 fingers) is cupped, else a phone
        hand_c = lm[MIDDLE[0]]
        if min(_d(hand_c, e) for e in ears) < NEAR_EAR_SW * sw:
            return "cupped_ear" if n_fingers(ext) >= 3 else "phone_to_ear"
        # 3. pointing at himself: index alone, tip at the chest
        if index_only(ext) and _d(tip, chest) < NEAR_CHEST_SW * sw:
            return "point_self"
    # 4. the pretrained head where it has the class
    if cat in HEAD_MAP and score >= HEAD_MIN_SCORE:
        return HEAD_MAP[cat]
    # 5. index alone: up, at the camera, or at something
    if index_only(ext):
        vx, vy = tip[0] - lm[INDEX[0]][0], tip[1] - lm[INDEX[0]][1]
        if math.hypot(vx, vy) < FORESHORTEN * palm_len(lm):
            return "point_robot"
        ang_from_up = math.degrees(math.atan2(abs(vx), -vy)) if vy < 0 else 180.0
        if ang_from_up <= UP_DEG:
            return "one_moment"
        return "point_object"
    # 6. index and middle out alone with the head silent: peace
    if ext["index"] and ext["middle"] and not ext["ring"] and not ext["pinky"]:
        return "peace"
    # 7. a full open hand with the head silent: stop
    if n_fingers(ext) == 4 and ext["thumb"]:
        return "stop"
    _ = wrist
    return NONE


def reversals(series: Sequence[float], amp: float) -> int:
    """Direction reversals whose swing from the last extreme exceeds amp."""
    if len(series) < 3:
        return 0
    n, direction, extreme = 0, 0, series[0]
    for v in series[1:]:
        if direction >= 0 and v < extreme - amp:
            n += direction > 0
            direction, extreme = -1, v
        elif direction <= 0 and v > extreme + amp:
            n += direction < 0
            direction, extreme = 1, v
        elif (direction > 0 and v > extreme) or (direction < 0 and v < extreme):
            extreme = v
    return n


def hold_label(frames: Sequence[dict]) -> tuple[str, dict]:
    """The hold's label from its frames, and the evidence (counts only).

    Order: wave, beckon, head_shake, nod, shrug (the temporal rules), then the
    static majority, else NONE.
    """
    sws = [shoulder_width(f.get("pose")) for f in frames if f.get("pose") is not None]
    sw = sorted(sws)[len(sws) // 2] if sws else None
    statics: list[str] = []
    wrist_x: list[float] = []
    open_hand: list[bool] = []
    fingers: list[int] = []
    nose_x: list[float] = []
    nose_y: list[float] = []
    sh_y: list[float] = []
    for f in frames:
        hands = f.get("hands") or []
        pose = f.get("pose")
        if hands:
            h = max(hands, key=lambda h: (h.get("head") or ("", 0.0))[1])
            statics.append(static_label(h, pose))
            ext = extended(h["lm"])
            wrist_x.append(h["lm"][WRIST][0])
            open_hand.append(n_fingers(ext) >= 3)
            fingers.append(n_fingers(ext))
        if pose is not None:
            mid_x = (pose[L_SH][0] + pose[R_SH][0]) / 2
            mid_y = (pose[L_SH][1] + pose[R_SH][1]) / 2
            nose_x.append(pose[NOSE][0] - mid_x)
            nose_y.append(pose[NOSE][1] - mid_y)
            sh_y.append(mid_y)
    ev = {"frames": len(frames), "hand_frames": len(statics),
          "statics": dict(Counter(statics))}
    if sw:
        if (len(wrist_x) >= MIN_FRAMES and sum(open_hand) >= 0.5 * len(open_hand)
                and reversals(wrist_x, WAVE_AMP_SW * sw) >= REVERSALS):
            return "wave", ev
        swings = reversals([float(n) for n in fingers], 1.5)
        if len(fingers) >= MIN_FRAMES and swings >= BECKON_SWINGS:
            return "beckon", ev
        rx = reversals(nose_x, SHAKE_AMP_SW * sw)
        ry = reversals(nose_y, NOD_AMP_SW * sw)
        ev.update({"rev_x": rx, "rev_y": ry})
        if rx >= REVERSALS and rx >= ry:
            return "head_shake", ev
        if ry >= REVERSALS:
            return "nod", ev
        if len(sh_y) >= 5:
            k = max(1, len(sh_y) // 5)
            base = sorted(sh_y[:k])[k // 2]
            rise = base - min(sh_y)          # y is down: up is smaller y
            ev["rise_sw"] = round(rise / sw, 3)
            face = {"shh", "phone_to_ear", "cupped_ear"}
            if rise > SHRUG_RISE_SW * sw and not any(s in face for s in statics):
                return "shrug", ev
    named = [s for s in statics if s != NONE]
    if named and len(statics) >= MIN_FRAMES:
        top, n = Counter(named).most_common(1)[0]
        if n >= STATIC_SHARE * len(statics):
            return top, ev
    return NONE, ev
