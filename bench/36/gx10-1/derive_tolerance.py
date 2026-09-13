"""Task 36 Part C.1: the association tolerance, derived from the two jitter
reports `object_jitter.py` wrote. Reads the reports, writes `tolerance.json`.

THE QUESTION THIS ANSWERS. How far may a static object's bearing and box size
move between two detector frames with the head still? Anything inside that is
the same instance seen again; anything outside it is either a different
instance or a head that moved -- and with no head-pose frame in the body
contract (rules 12) those two are the same thing to us, which is the cost
stated in `objects.py`.

"STILL" IS THE BEARING FORMULA'S OWN RESOLUTION, not a round number: the
detector sees a 640-wide letterbox of the 1920-wide decoded frame, so the
smallest box step it can express is 3.0 decoded px, which on the optical axis
is atan(3/834.515) = 0.206 deg. A pair of frames whose common-mode pan is
below that is a pair the detector itself cannot tell apart from a still head.

WHAT IS EXCLUDED AND WHY IT IS NAMED. `glasses` is on Ryan's face in both
recordings (`meta.json`: "Ryan seated and natural for about a minute"), so it
is not a static object; its numbers are printed beside the static ones rather
than dropped silently.
"""

from __future__ import annotations

import json
import math
import pathlib
import statistics
import sys
from collections import defaultdict

#: A detector grid pixel on the optical axis -- see the docstring.
GRID_STEP_DEG = math.degrees(math.atan((1920.0 / 640.0) / 834.515))

#: Worn, not furniture. Named, not dropped quietly.
WORN = {"glasses"}

#: The two boxes of a pair must be THE SAME BOX before their difference can be
#: called jitter. 1-D IoU on the two angular intervals, at rules 1's own
#: `OBJECT_MATCH_IOU` -- a region test, independent of the bearing and size
#: thresholds being derived, so the derivation is not circular. It is what
#: separates a box that wobbled (the shelf, IoU 0.91) from a box that changed
#: meaning (the toy aeroplane at 13.4 deg wide in one frame and 2.9 in the
#: next, IoU 0.0, 14.7 deg of "residual" that is not jitter at all).
SAME_BOX_IOU = 0.25


def pairs(report: dict, quiet_max_deg: float):
    per = report["per_frame"]
    for a, b in zip(per, per[1:], strict=False):
        ca: dict[str, list] = defaultdict(list)
        cb: dict[str, list] = defaultdict(list)
        for x in a["dets"]:
            ca[x["label"]].append(x)
        for x in b["dets"]:
            cb[x["label"]].append(x)
        shared = [(k, ca[k][0], cb[k][0]) for k in set(ca) & set(cb)
                  if len(ca[k]) == 1 and len(cb[k]) == 1]
        if len(shared) < 3:
            continue
        deltas = [y["bearing_deg"] - x["bearing_deg"] for _, x, y in shared]
        pan = statistics.median(deltas)
        if abs(pan) > quiet_max_deg:
            continue
        for (label, x, y), delta in zip(shared, deltas, strict=True):
            ax1, ax2 = x["bearing_deg"] - x["width_deg"] / 2, x["bearing_deg"] + x["width_deg"] / 2
            bx1, bx2 = y["bearing_deg"] - y["width_deg"] / 2, y["bearing_deg"] + y["width_deg"] / 2
            inter = max(0.0, min(ax2, bx2) - max(ax1, bx1))
            union = (ax2 - ax1) + (bx2 - bx1) - inter
            yield {
                "iou": inter / union if union > 0 else 0.0,
                "label": label, "pan": pan, "residual_deg": abs(delta - pan),
                "width_ratio": max(y["width_deg"] / x["width_deg"],
                                   x["width_deg"] / y["width_deg"]),
                "frame": a["file"], "recording": report["recording"],
                "width_a": x["width_deg"], "width_b": y["width_deg"],
            }


def spread(values: list[float]) -> dict:
    s = sorted(values)
    def p(q: float) -> float:
        return s[int(round(q * (len(s) - 1)))]
    return {"n": len(s), "median": round(statistics.median(s), 4),
            "p90": round(p(0.90), 4), "p95": round(p(0.95), 4),
            "p99": round(p(0.99), 4), "max": round(s[-1], 4),
            "mean": round(statistics.fmean(s), 4),
            "stdev": round(statistics.pstdev(s), 4)}


def main() -> int:
    out = pathlib.Path(sys.argv[1])
    reports = [json.loads(pathlib.Path(p).read_text()) for p in sys.argv[2:]]
    if not reports:
        print("no jitter reports given", file=sys.stderr)
        return 2

    rows = [r for rep in reports for r in pairs(rep, GRID_STEP_DEG)]
    static = [r for r in rows if r["label"] not in WORN and r["iou"] >= SAME_BOX_IOU]
    worn = [r for r in rows if r["label"] in WORN]
    if not static:
        print("no quiet pairs in these reports", file=sys.stderr)
        return 2

    per_label = {}
    for label in sorted({r["label"] for r in rows}):
        mine = [r for r in rows if r["label"] == label]
        per_label[label] = {
            "worn": label in WORN,
            "bearing_deg": spread([r["residual_deg"] for r in mine]),
            "width_ratio": spread([r["width_ratio"] for r in mine]),
        }

    bearing = spread([r["residual_deg"] for r in static])
    ratio = spread([r["width_ratio"] for r in static])

    # THE TWO NUMBERS.
    #
    # BEARING: the smallest whole number of the detector's own resolution steps
    # that covers both the 3-sigma bound and every static-object jitter
    # measured. Whole steps, because the grid step is the only quantum this
    # measurement has; and the max as well as the sigma, because the
    # distribution is not Gaussian (see the toy aeroplane's breathing box).
    three_sigma = bearing["mean"] + 3.0 * bearing["stdev"]
    need = max(three_sigma, bearing["max"])
    steps = math.ceil(need / GRID_STEP_DEG)
    bearing_tol = round(steps * GRID_STEP_DEG, 3)

    # SIZE: the widest a single object's box was measured to change with the
    # head still, or the 3-sigma bound, whichever is larger. Its job is not to
    # catch jitter (the bearing clause does that) but to keep two instances of
    # one class at nearly one bearing and very different apparent size -- a
    # bottle on the desk in front of a bottle across the room -- apart.
    ratio_tol = round(max(ratio["mean"] + 3.0 * ratio["stdev"], ratio["max"]), 3)

    report = {
        "quiet_definition_deg": round(GRID_STEP_DEG, 4),
        "quiet_definition_why": ("one detector grid pixel on the optical axis: "
                                 "atan((1920/640)/834.515). A pair whose "
                                 "common-mode pan is below this is a pair the "
                                 "detector cannot tell from a still head."),
        "recordings": [r["recording"] for r in reports],
        "object_pairs_all": len(rows),
        "object_pairs_static": len(static),
        "excluded_worn": {"labels": sorted(WORN), "object_pairs": len(worn),
                          "why": "on Ryan's face in both recordings, so not a "
                                 "static object; shown in per_label"},
        "static_bearing_residual_deg": bearing,
        "static_width_ratio": ratio,
        "per_label": per_label,
        "BEARING_TOL_DEG": bearing_tol,
        "BEARING_TOL_RAD": round(math.radians(bearing_tol), 6),
        "SIZE_RATIO_TOL": ratio_tol,
        "same_box_iou": SAME_BOX_IOU,
        "grid_step_deg": round(GRID_STEP_DEG, 4),
        "derivation": {
            "bearing": (f"max(mean {bearing['mean']} + 3*sd {bearing['stdev']} = "
                        f"{round(three_sigma, 4)}, observed max {bearing['max']}) "
                        f"= {round(need, 4)} deg -> ceil({round(need, 4)}/"
                        f"{round(GRID_STEP_DEG, 4)}) = {steps} detector grid "
                        f"steps = {bearing_tol} deg"),
            "size": (f"max(mean {ratio['mean']} + 3*sd {ratio['stdev']} = "
                     f"{round(ratio['mean'] + 3.0 * ratio['stdev'], 4)}, observed "
                     f"max {ratio['max']}) = {ratio_tol}"),
        },
        "worst_static_observed": max(
            (r["residual_deg"], r["label"], r["frame"]) for r in static),
    }
    pathlib.Path(out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "per_label"}, indent=2))
    for label, v in per_label.items():
        print(f"{label:16s} {'WORN' if v['worn'] else 'static':6s} "
              f"n={v['bearing_deg']['n']:3d} bearing med={v['bearing_deg']['median']:.3f} "
              f"max={v['bearing_deg']['max']:7.3f} | ratio med={v['width_ratio']['median']:.3f} "
              f"max={v['width_ratio']['max']:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
