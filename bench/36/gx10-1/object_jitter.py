"""Task 36 Part C.1: what a static object's bearing and size actually do
between two detector frames, measured on a recording rather than guessed.

WHY THIS EXISTS. Part C.1 asks for an association tolerance "derived from
something real -- the detector's box jitter on a static object across the
recording, the bearing formula's own resolution -- rather than picking a round
number". This is that measurement.

THE ONE THING THAT MAKES IT HONEST. The head MOVES in both recordings
(`meta.json`: "Pi following from the brain's faces feed; head-pose as it
happens"), so a raw frame-to-frame bearing delta is camera pan plus detector
jitter and says nothing about either. Camera pan is COMMON MODE: every object
in the frame shifts by the same angle. So for each consecutive pair of detector
frames this takes the MEDIAN bearing delta over every object matched across the
pair as the pan, and each object's RESIDUAL -- its own delta minus that median
-- is what the detector did that the camera did not. The residual distribution
is the jitter the tolerance has to cover.

Matching across a pair, for the measurement only, is nearest-bearing within the
same class (and only when the class has exactly one instance in both frames, so
a pairing can never be ambiguous). That is deliberately NOT the association
rule being derived -- deriving a tolerance with the tolerance would be circular.

RUN IT UNDER THE UNIT'S OVERLAY. The workspace venv has no cv2 and no
TensorRT; a run without the overlay detects nothing and would report a
beautifully tight zero-jitter distribution off an empty list. The overlay flags
come out of `deploy/perception.service`'s ExecStart line:

    uv run --no-sync $(overlay) python bench/36/gx10-1/object_jitter.py \
        ~/bench-archive/31/34-c3-one-person --out bench/36/gx10-1/jitter-34-c3-one-person.json

It exits 2 with no report if the detector ran on no frame or found nothing,
for the reason `tick.py::_replay` does.
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib
import statistics
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "perception" / "src"))

from perception.detect_objects import ObjectDetector  # noqa: E402
from perception.pixel_scale import focal_px  # noqa: E402
from perception.room import bearing_rad  # noqa: E402


def frames(seq: pathlib.Path, every: int) -> list[tuple[float, pathlib.Path]]:
    out: list[tuple[float, pathlib.Path]] = []
    with (seq / "manifest.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            if row.get("kind") != "fresh" or not row.get("file"):
                continue
            out.append((float(row["t"]), seq / row["file"]))
    return out[::every]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("recording", type=pathlib.Path)
    ap.add_argument("--out", type=pathlib.Path, required=True)
    ap.add_argument("--every", type=int, default=8,
                    help="take every Nth fresh frame; 8 at 8 Hz is the "
                         "detector's own 1.0 fps cadence (rules 10)")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    import cv2

    picked = frames(args.recording, args.every)
    if args.limit:
        picked = picked[:args.limit]
    det = ObjectDetector()

    per_frame: list[dict] = []
    for t, path in picked:
        bgr = cv2.imread(str(path))
        if bgr is None:
            continue
        h, w = bgr.shape[:2]
        found = det.detect(bgr)
        rows = []
        for d in found:
            x1, _, x2, _ = d.bbox
            rows.append({
                "label": d.label,
                "score": round(d.score, 4),
                "bearing_deg": math.degrees(bearing_rad((x1 + x2) / 2.0, w)),
                # angular width of the box, the "size" half of the rule
                "width_deg": math.degrees(
                    bearing_rad(x2, w) - bearing_rad(x1, w)),
                "width_px": x2 - x1,
            })
        per_frame.append({"t": t, "file": path.name, "w": w, "h": h, "dets": rows})

    if not per_frame or not any(f["dets"] for f in per_frame):
        print("the detector ran on no frame, or found nothing on every frame: "
              "no report written. Run this under the unit's `uv run --with` "
              "overlay (deploy/perception.service, ExecStart).", file=sys.stderr)
        return 2

    # ---- pan-removed residuals, pair by pair ----------------------------
    residual_bearing: list[float] = []
    residual_ratio: list[float] = []
    pans: list[float] = []
    pairs = 0
    for a, b in zip(per_frame, per_frame[1:], strict=False):
        # only classes with exactly one instance in BOTH frames: an unambiguous
        # pairing, so the residual is never a mis-pairing in disguise
        ca = {}
        for d in a["dets"]:
            ca.setdefault(d["label"], []).append(d)
        cb = {}
        for d in b["dets"]:
            cb.setdefault(d["label"], []).append(d)
        shared = [(ca[k][0], cb[k][0]) for k in set(ca) & set(cb)
                  if len(ca[k]) == 1 and len(cb[k]) == 1]
        if len(shared) < 3:            # too few to estimate a common mode
            continue
        deltas = [y["bearing_deg"] - x["bearing_deg"] for x, y in shared]
        pan = statistics.median(deltas)
        pans.append(pan)
        pairs += 1
        for (x, y), delta in zip(shared, deltas, strict=True):
            residual_bearing.append(delta - pan)
            if x["width_deg"] > 0 and y["width_deg"] > 0:
                residual_ratio.append(y["width_deg"] / x["width_deg"])

    def spread(values: list[float]) -> dict:
        if not values:
            return {"n": 0}
        s = sorted(values)
        def pct(p: float) -> float:
            if len(s) == 1:
                return s[0]
            i = min(len(s) - 1, max(0, int(round(p * (len(s) - 1)))))
            return s[i]
        return {
            "n": len(s), "min": round(s[0], 4), "max": round(s[-1], 4),
            "median": round(statistics.median(s), 4),
            "p50": round(pct(0.50), 4), "p90": round(pct(0.90), 4),
            "p95": round(pct(0.95), 4), "p99": round(pct(0.99), 4),
            "stdev": round(statistics.pstdev(s), 4) if len(s) > 1 else 0.0,
        }

    abs_bearing = [abs(v) for v in residual_bearing]
    ratio_dev = [max(r, 1.0 / r) for r in residual_ratio if r > 0]

    w = per_frame[0]["w"]
    report = {
        "recording": str(args.recording),
        "frames_run": len(per_frame),
        "every_nth_fresh_frame": args.every,
        "detections": sum(len(f["dets"]) for f in per_frame),
        "pairs_used": pairs,
        "detector": det.describe(),
        "bearing_resolution": {
            "decoded_w": w,
            "focal_px": round(focal_px(w), 3),
            "one_px_on_axis_deg": round(math.degrees(math.atan(1.0 / focal_px(w))), 4),
            "detector_grid_px_on_axis_deg": round(
                math.degrees(math.atan((w / 640.0) / focal_px(w))), 4),
            "note": (f"the detector sees a 640-wide letterbox of a {w}-wide "
                     f"frame, so its smallest expressible box step is "
                     f"{w / 640.0:.3f} decoded px"),
        },
        "pan_deg_between_frames": spread([abs(p) for p in pans]),
        "residual_bearing_deg_abs": spread(abs_bearing),
        "residual_width_ratio": spread(ratio_dev),
        "per_frame": per_frame,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items()
                      if k not in ("per_frame", "detector")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
