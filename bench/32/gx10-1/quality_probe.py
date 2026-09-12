#!/usr/bin/env python3
"""Task 32 Part A.2: the two things `pytest` on this box cannot reach.

WHY THIS EXISTS, AND WHY IT IS NOT A SECOND PIPELINE. The workspace venv has no
`cv2` and no GPU runtime by design (`perception/pyproject.toml`: installing
`onnxruntime-gpu` there would break the live brain's VAD), so the test suite
runs `tile_sharpness`'s **numpy fallback** and never builds an aligned tile at
all. Two claims therefore have no test:

  1. `FaceStage.identify_stage`'s new path -- one `align_tile`, then
     `embed_tile` on that tile, then `tile_sharpness` on the same tile -- runs
     on this box with the real SCRFD/AdaFace TensorRT engines.
  2. `quality` has a scale worth writing to a column: what a REAL face's tile
     actually measures here.

Neither is a pipeline assembly: this drives `perception.faces_stage.FaceStage`
itself, the same object `tick.build_stages` builds, and asserts nothing about
cadence. C.3's replay would have been the better home for both, and it cannot
be: the three recorded sequences hold **no face** -- results 31, C.3, "Nothing
here was recorded with a person in frame" -- so a replay embeds nothing and
`quality` is never computed. The frame used instead is InsightFace's own
six-face sample at 1920x1080, already on this box from task 31 B.1
(`~/bench-archive/31/t1-1920x1080.jpg`, results 31 line 701). No camera is
touched and nothing is written to the live store.

It also round-trips those REAL 512-d AdaFace vectors through a scratch
`brain.store.Store` and asserts they come back bit-identical, which the unit
tests do with hand-built vectors.

Run (the faces overlay, exactly as the replay is run -- results 31 C.3):

    PERCEPTION_MODEL_DIR=/home/ryan/models/hexapod/31 \
    /home/ryan/.local/bin/uv run \
        --with nvidia-nvimgcodec-cu13==0.9.0.20 \
        --with opencv-python-headless==5.0.0.93 \
        --with tensorrt==11.3.0.99 --with cuda-python==13.4.1 \
        python bench/32/gx10-1/quality_probe.py \
        --frame ~/bench-archive/31/t1-1920x1080.jpg \
        --out bench/32/gx10-1/quality-probe.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import statistics
import tempfile
from pathlib import Path

import cv2
import numpy as np


def utcnow() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frame", default="~/bench-archive/31/t1-1920x1080.jpg")
    ap.add_argument("--out", default="bench/32/gx10-1/quality-probe.json")
    args = ap.parse_args()

    from perception.align import TILE_SIZE, align_tile
    from perception.faces_stage import FaceStage
    from perception.ingest_head import Frame, FrameSlot
    from perception.persons import AnonLedger, Person, Prototype, prototype_bucket
    from perception.persons_store import LedgerStore, vector_bytes

    path = Path(args.frame).expanduser()
    bgr = cv2.imread(str(path))
    if bgr is None:
        raise SystemExit(f"cannot read {path}")

    stage = FaceStage()
    slot = FrameSlot(
        frame=Frame(etag='"probe"', seq=None, salt=None, recv_ts=utcnow(),
                    recv_monotonic=0.0, fetch_ms=0.0, decode_ms=0.0,
                    bytes_len=int(path.stat().st_size), image=bgr, decoder="cv2"),
        fresh=True, age_s=0.0, camera="ok", camera_ok=True, dark_s=0.0, frozen_s=0.0,
    )
    stage.detect_stage(slot)
    stage.identify_stage(slot)
    faces = stage.last.faces

    # The numpy fallback the test suite runs, on the same tiles, so the two
    # implementations of the same operator can be compared where both exist.
    fallback = []
    for face in faces:
        tile = align_tile(bgr, face.detection.landmarks)
        grey = (tile[:, :, 0] * 0.114 + tile[:, :, 1] * 0.587
                + tile[:, :, 2] * 0.299)
        grey = np.rint(grey).astype(np.float64)
        k = np.asarray(((0.0, 1.0, 0.0), (1.0, -4.0, 1.0), (0.0, 1.0, 0.0)))
        out = sum(k[i, j] * grey[i:grey.shape[0] - 2 + i, j:grey.shape[1] - 2 + j]
                  for i in range(3) for j in range(3))
        fallback.append(float(np.var(out)))

    rows = []
    for i, face in enumerate(faces):
        emb = face.embedding
        rows.append({
            "i": i,
            "bbox": [round(v, 1) for v in face.detection.bbox],
            "score": round(float(face.detection.score), 4),
            "px": round(float(face.detection.bbox[2] - face.detection.bbox[0]), 1),
            "identifiable": bool(face.detection.identifiable),
            "yaw_ratio": round(float(face.detection.pose.yaw_ratio), 4),
            "eye_roll_deg": round(float(face.detection.pose.eye_roll_deg), 3),
            "quality_cv2": None if face.quality is None else round(face.quality, 3),
            "quality_numpy_fallback": round(fallback[i], 3),
            "embedded": emb is not None,
            "embedding_norm": None if emb is None else round(float(np.linalg.norm(emb)), 6),
            "embedding_dtype": None if emb is None else str(emb.dtype),
            "embedding_bytes": None if emb is None else len(vector_bytes(emb) or b""),
        })

    # The round trip, on the real vectors.
    from brain.store.store import Store

    ledger = AnonLedger(now=1000.0)
    person = Person(pid="probe01", first_seen=940.0, last_seen=1000.0,
                    visit_start=970.0, observations=len(faces),
                    wake_fired=True, wake_fired_at=990.0)
    for face in faces:
        if face.embedding is None:
            continue
        person.prototypes.append(Prototype(
            bucket=prototype_bucket(0.5, face.detection.pose.yaw_ratio,
                                    face.detection.pose.eye_roll_deg),
            vector=face.embedding, ts=1000.0, quality=face.quality))
    ledger.persons[person.pid] = person

    class Sink:
        def __init__(self, store):
            self.store = store

        def set(self, table, key, value, *, writer):
            self.store.set(table, key, value, writer=writer)

        def get(self, table, key):
            return self.store.get(table, key)

        def query(self, table, where=None, order=None, limit=None):
            return self.store.query(table, where, order, limit)

    with tempfile.TemporaryDirectory() as tmp:
        with Store.open(Path(tmp) / "probe.db") as store:
            sink = Sink(store)
            saved = LedgerStore(sink).save(ledger, 1000.0)
            fresh = AnonLedger()
            loaded = LedgerStore(sink).load(fresh, 5.0)
            back = fresh.persons.get("probe01")
            identical = (
                back is not None
                and len(back.prototypes) == len(person.prototypes)
                and all(a.vector.tobytes() == b.vector.tobytes()
                        for a, b in zip(person.prototypes, back.prototypes, strict=True))
            )

    qualities = [r["quality_cv2"] for r in rows if r["quality_cv2"] is not None]
    report = {
        "task": "32 A.2",
        "at": utcnow(),
        "frame": {"path": str(path), "hw": [int(bgr.shape[0]), int(bgr.shape[1])]},
        "tile": [TILE_SIZE, TILE_SIZE],
        "stage": stage.describe(),
        "counters": stage.counters(),
        "faces": rows,
        "quality": {
            "measure": ("Laplacian variance (cv2.Laplacian ksize=1, CV_64F) of the "
                        "grey aligned 112x112 tile; units are squared 8-bit grey "
                        "levels, unbounded, no floor applied anywhere"),
            "n": len(qualities),
            "min": min(qualities) if qualities else None,
            "p50": round(statistics.median(qualities), 3) if qualities else None,
            "max": max(qualities) if qualities else None,
            "old_service_anon_floor": 40.0,
            "old_service_known_floor": 100.0,
            "floor_applied_here": None,
        },
        "round_trip": {
            "saved": saved, "loaded": loaded,
            "bit_identical": bool(identical),
            "wake_fired_survived": bool(back is not None and back.wake_fired),
        },
    }
    out = Path(args.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, default=str))
    print(f"\nreport: {out}")
    stage.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
