"""Brief 768: re-mints per enter, before and after, on recorded detector output.

No frame and no model: bench/702b/raw/per-frame-tpe40.json is the live YOLOE
detector's output (label, score, box) on the two recorded sequences of
~/bench-archive/31 (34-c3-one-person, 47 frames; 34-c3-enter-dwell-leave, 86
frames), taken by 702b on 2026-11-30. Each frame is fed to `ObjectModel.sight`
at one detect a second (the live cadence), at the detector's 0.35 bar, labels
through `detect_objects.normalise`, no head pose (the camera was still). The
model is whichever `perception` is first on PYTHONPATH, so the same script is
run against w765 (before) and w768 (after):

    PYTHONPATH=<w765>/perception/src python3 bench/768/replay768.py   # before
    PYTHONPATH=perception/src python3 bench/768/replay768.py           # after
"""
import json
import sys
from collections import Counter
from pathlib import Path

from perception import objects as obj
from perception.detect_objects import ObjectDetection, normalise

RAW = Path(__file__).resolve().parents[1] / "702b" / "raw" / "per-frame-tpe40.json"
FAMILY = ("toy_airplane", "model_rocket")
print("objects module:", obj.__file__)
for name, frames in json.loads(RAW.read_text()).items():
    m = obj.ObjectModel()
    m.wall = lambda: 1_800_000_000.0
    gone = []          # (label, bbox, admitted, frame) of every key forgotten
    returning = Counter()
    for i, frame in enumerate(frames):
        dets = [ObjectDetection(bbox=tuple(b), score=s, label=normalise(lab), raw_label=lab)
                for lab, s, b in frame if s >= 0.35]
        before = dict(m.entities)
        for k in m.tick(float(i)):
            e = before[k]
            gone.append((e.label, e.bbox, e.admitted, i))
        n0 = len(m.re_mint_events)
        m.sight(dets, float(i), (1920, 1080))
        for ev in m.re_mint_events[n0:]:
            new = m.entities[ev["key"]]
            back = [g for g in gone if g[0] == new.label and g[1] is not None
                    and obj.iou(g[1], new.bbox) >= 0.25]
            returning["returns to a forgotten key's box" if back else "a new place"] += 1
            if back:
                returning["  that key was never admitted"] += (not back[-1][2])
                returning["  gap frames p50<=5"] += (i - back[-1][3] <= 5)
    enters = Counter(e["label"] for e in m.enters)
    remints = Counter(e["label"] for e in m.re_mint_events)
    why = Counter(e.get("refusal", "-") for e in m.re_mint_events)
    fam_r, fam_e = sum(remints[f] for f in FAMILY), sum(enters[f] for f in FAMILY)
    print(f"{name}: frames {len(frames)} re-mints {sum(remints.values())} enters "
          f"{sum(enters.values())} per-enter {sum(remints.values()) / max(1, sum(enters.values())):.2f}"
          f" | airplane family {fam_r}/{fam_e} = {fam_r / max(1, fam_e):.2f}"
          f" | continued {getattr(m, 'continued', '-')} | refusals {dict(why)}")
    print("   by name:", dict(remints.most_common(6)))
    print("   re-mints:", dict(returning))
sys.exit(0)
