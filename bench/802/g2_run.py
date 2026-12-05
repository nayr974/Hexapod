"""BRIEF 802 Part B, arm G2 unfitted: MediaPipe hand + pose landmarks, the
pretrained gesture head, and the committed rules in `g2_rules.py`.

Run in the bench venv on gx10-2, on CPU, under strace (what it opens and
connects to is logged beside the output):

  python -I bench/802/g2_run.py ROWS_JSON SESSION_DIR MODEL_DIR OUT_JSONL

ROWS_JSON is the read-only dump of the `yardstick.gesture` rows; SESSION_DIR the
mode-700 copy of session S2's frames (`frames.jsonl` + jpgs). Frames are read
into memory only. OUT_JSONL holds ids, labels, counts and times: no frame, no
crop, no landmark array.
"""
from __future__ import annotations

import json
import pathlib
import statistics
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import g2_rules  # noqa: E402

S2 = "g-20261205T222055Z"


def main(rows_json: str, session_dir: str, model_dir: str, out: str) -> int:
    import cv2
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions
    from mediapipe.tasks.python import vision

    holds = [g for g in json.load(open(rows_json))["gestures"] if g["session"] == S2]
    sd = pathlib.Path(session_dir)
    frames = [json.loads(line) for line in (sd / "frames.jsonl").read_text().splitlines() if line]
    md = pathlib.Path(model_dir)
    rec = vision.GestureRecognizer.create_from_options(vision.GestureRecognizerOptions(
        base_options=BaseOptions(model_asset_path=str(md / "gesture_recognizer.task")),
        running_mode=vision.RunningMode.IMAGE, num_hands=2))
    pose = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(md / "pose_landmarker_lite.task")),
        running_mode=vision.RunningMode.IMAGE, num_poses=1))
    with open(out, "w") as fh:
        for h in holds:
            span = [f for f in frames if h["t_start"] <= f["captured_at"] <= h["t_end"]]
            per, ms, decode_ms, hand_sc, head_sc, vis = [], [], [], [], [], []
            for f in span:
                t0 = time.perf_counter()
                bgr = cv2.imread(str(sd / f["file"]))
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                t1 = time.perf_counter()
                img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                g = rec.recognize(img)
                p = pose.detect(img)
                hands = []
                for i, lms in enumerate(g.hand_landmarks or []):
                    head = (g.gestures[i][0].category_name, g.gestures[i][0].score) \
                        if g.gestures and g.gestures[i] else (None, 0.0)
                    hands.append({"lm": [(q.x, q.y, q.z) for q in lms], "head": head})
                    hand_sc.append(g.handedness[i][0].score)
                    head_sc.append(head[1])
                pl = None
                if p.pose_landmarks:
                    pl = [(q.x, q.y, q.z, q.visibility) for q in p.pose_landmarks[0]]
                    vis.append(statistics.median(q[3] for q in pl[:13]))
                fr = {"hands": hands, "pose": pl}
                per.append(fr)
                # the frame's own decision: the static label of its best hand
                if hands:
                    best = max(hands, key=lambda x: x["head"][1])
                    g2_rules.static_label(best, pl)
                t2 = time.perf_counter()
                ms.append((t2 - t1) * 1000.0)
                decode_ms.append((t1 - t0) * 1000.0)
            label, ev = g2_rules.hold_label(per)
            heads = {}
            for fr in per:
                for hd in fr["hands"]:
                    heads[hd["head"][0]] = heads.get(hd["head"][0], 0) + 1
            n = len(span)
            row = {"row": h["id"], "prompt": h["prompt"], "truth": h["gesture"],
                   "distance": h["distance"], "frames": n, "g2": label, "evidence": ev,
                   "head_categories": heads,
                   "hand_frames": sum(1 for fr in per if fr["hands"]),
                   "pose_frames": sum(1 for fr in per if fr["pose"] is not None),
                   "handedness_score_median": round(statistics.median(hand_sc), 3) if hand_sc else None,
                   "head_score_median": round(statistics.median(head_sc), 3) if head_sc else None,
                   "pose_face_visibility_median": round(statistics.median(vis), 3) if vis else None,
                   "infer_ms": [round(x, 1) for x in ms], "decode_ms_median":
                       round(statistics.median(decode_ms), 1) if decode_ms else None}
            fh.write(json.dumps(row, sort_keys=True) + "\n")
            print(h["prompt"], "done", n, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:5]))
