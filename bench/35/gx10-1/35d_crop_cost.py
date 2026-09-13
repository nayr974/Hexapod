"""What task 35 Part D's crop costs: the tick's milliseconds, the disk's bytes.

THE BRIEF'S STOP CONDITION IS THE REASON THIS EXISTS: "if writing a crop costs
the tick more than a millisecond at p95, say so and stop -- the tick's budget is
97 ms and Part D is the cheapest thing in it to drop". So the number has to be
measured on the DEPLOYED path, which means:

  * a real 1920x1080 frame off this box, not noise -- noise is the worst case a
    JPEG encoder ever sees and would overstate every byte count here;
  * a real face box, the one perception's own tracker produced for that frame
    (`faces-replay.json` beside the recording);
  * the overlay the unit runs with, so `cv2` is the one the robot has:

      uv run --with nvidia-nvimgcodec-cu13==0.9.0.20 \\
             --with opencv-python-headless==5.0.0.93 \\
             python bench/35/gx10-1/35d_crop_cost.py

    (the nvimgcodec pin is not needed here -- nothing in this script decodes on
    the GPU -- and is left out of the recorded command.)

The tick pays `MintCrops.capture` and nothing else: two array copies and a
`put`. The worker pays the encodes and the write, off the tick, and its numbers
are here so that "off the tick" is a measured claim rather than an assurance.
"""

from __future__ import annotations

import json
import pathlib
import statistics
import sys
import tempfile
import time

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3]
                       / "perception" / "src"))

from perception import mint_crops as mc  # noqa: E402

#: THE LAST frame of task 34 Part C.3's one-person sequence, on the box
#: (`~/bench-archive/31/`), and the box perception's own tracker produced for
#: it. The pair is not arbitrary: `faces-replay.json` beside the recording is
#: the LAST faces document that replay wrote, so its single `bbox` (x, y, w, h
#: -- the feed's shape, not `Track.bbox`'s) belongs to this frame and no other.
#: Ryan is the face in it, which is why nothing but byte counts comes out of
#: this script.
SEQUENCE = pathlib.Path("~/bench-archive/31/34-c3-one-person").expanduser()
FRAME = SEQUENCE / "frames" / "000557-j125000.jpg"
BBOX = (787.82, 415.38, 787.82 + 164.87, 415.38 + 241.7)
N = 200


def pct(values: list[float], q: float) -> float:
    values = sorted(values)
    return values[min(len(values) - 1, int(q * len(values)))]


def main() -> int:
    import cv2

    frame = cv2.imread(str(FRAME), cv2.IMREAD_COLOR)
    if frame is None:
        print(f"no frame at {FRAME}", file=sys.stderr)
        return 2
    root = pathlib.Path(tempfile.mkdtemp(prefix="35d-cost-"))
    crops = mc.MintCrops(root / "mints", queue_max=10 ** 6)
    crops._ensure_thread = lambda: None          # noqa: SLF001 - measure the caller

    # ---- what the TICK pays -------------------------------------------
    tick_ms: list[float] = []
    for i in range(N):
        t0 = time.perf_counter()
        crops.capture(f"{i:06x}", frame, BBOX, meta={"bearing_deg": 21.4})
        tick_ms.append((time.perf_counter() - t0) * 1000.0)

    # ---- what the WORKER pays, off it ---------------------------------
    job = crops._queue.get()                     # noqa: SLF001
    face_ms: list[float] = []
    frame_ms: list[float] = []
    for _ in range(20):
        t0 = time.perf_counter()
        face = mc.encode_jpeg(job.face, max_px=mc.FACE_MAX_PX)
        face_ms.append((time.perf_counter() - t0) * 1000.0)
        t0 = time.perf_counter()
        whole = mc.encode_jpeg(job.frame, max_px=mc.MAX_PX)
        frame_ms.append((time.perf_counter() - t0) * 1000.0)

    # ---- and what one mint costs the disk, end to end -----------------
    writer = mc.MintCrops(root / "real")
    t0 = time.perf_counter()
    writer.capture("abcdef", frame, BBOX, meta={"bearing_deg": 21.4})
    writer.flush()
    end_to_end_ms = (time.perf_counter() - t0) * 1000.0
    written = root / "real" / "abcdef"
    files = {p.name: p.stat().st_size for p in sorted(written.iterdir())}
    writer.close()

    report = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "frame": {"path": str(FRAME), "wh": [int(frame.shape[1]), int(frame.shape[0])],
                  "jpeg_bytes_on_disk": FRAME.stat().st_size},
        "bbox_xyxy": list(BBOX),
        "cv2": cv2.__version__,
        "numpy": np.__version__,
        "n": N,
        "tick_capture_ms": {
            "p50": round(statistics.median(tick_ms), 4),
            "p95": round(pct(tick_ms, 0.95), 4),
            "max": round(max(tick_ms), 4),
            "budget_ms": 1.0,
            "note": "two array copies and a put; the encode and the write are "
                    "the worker's. Each iteration here keeps its arrays (the "
                    "queue is never drained), so every allocation is a fresh "
                    "page and this OVERSTATES the deployed cost.",
        },
        "worker_ms": {
            "face_encode_p50": round(statistics.median(face_ms), 4),
            "frame_encode_p50": round(statistics.median(frame_ms), 4),
            "end_to_end_one_mint": round(end_to_end_ms, 4),
        },
        "bytes_per_mint": {**files, "total": sum(files.values())},
        "bound": {
            "max_mints": mc.MAX_MINTS,
            "max_total_bytes": mc.MAX_TOTAL_BYTES,
            "worst_case_at_the_count_bound": mc.MAX_MINTS * sum(files.values()),
            "at_the_bound": "the oldest mint directory is deleted, oldest "
                            "first, until both bounds hold (a ring)",
        },
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
