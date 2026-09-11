#!/usr/bin/env python3
"""Task 31 Part A.1: which JPEG decode path builds on gx10-1, and what it costs.

Drives `perception.ingest_head.probe_decoders` -- the same code the tick uses --
once per backend, on a real 1920x1080 q65 frame pulled off the robot, and prints
one row per backend with its version and its p50/p95/max decode milliseconds.
A backend that does not import is recorded with its exception, because "no GPU
binding built" is a result the brief asks to be kept with what was tried.

The frame is read from a file, so this touches the robot only if `--url` is
given (one GET; nothing is posted).

    # GPU (nvJPEG) + the CPU fallback, as an overlay on the workspace venv so
    # the brain's environment is not changed:
    uv run --with nvidia-nvimgcodec-cu13 --with opencv-python-headless \
        python bench/31/gx10-1/decode_probe.py \
        --frame /tmp/frame.jpg --out bench/31/gx10-1/decode-probe.json

    # what the plain workspace venv can do, with no overlay at all:
    uv run python bench/31/gx10-1/decode_probe.py --frame /tmp/frame.jpg
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import pathlib
import platform
import statistics
import subprocess
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "perception" / "src"))

from perception.ingest_head import DECODER_ORDER, probe_decoders  # noqa: E402


def pct(values: list[float], q: float) -> float:
    s = sorted(values)
    if not s:
        return float("nan")
    if len(s) == 1:
        return s[0]
    idx = (len(s) - 1) * q
    lo = int(idx)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (idx - lo)


def versions() -> dict:
    out = {
        "at": _dt.datetime.now(_dt.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "python": sys.version.split()[0],
        "machine": platform.machine(),
        "kernel": platform.release(),
    }
    for label, cmd in (
        ("driver", ["nvidia-smi", "--query-gpu=name,driver_version", "--format=csv,noheader"]),
        ("nvcc", ["nvcc", "--version"]),
        ("uv", ["uv", "--version"]),
    ):
        try:
            text = subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout.strip()
        except Exception as exc:  # noqa: BLE001
            text = f"{type(exc).__name__}: {exc}"
        out[label] = text.splitlines()[-1] if text else ""
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frame", default="", help="a JPEG file to decode")
    ap.add_argument("--url", default="", help="pull one frame from here instead (GET only)")
    ap.add_argument("--iters", type=int, default=50)
    ap.add_argument("--warmup", type=int, default=5)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    if args.url:
        import urllib.request
        with urllib.request.urlopen(args.url, timeout=4) as resp:
            payload = resp.read()
            source = {"url": args.url, "etag": resp.headers.get("ETag")}
    else:
        payload = pathlib.Path(args.frame).read_bytes()
        source = {"file": str(args.frame)}
    source["bytes"] = len(payload)

    record = {"versions": versions(), "frame": source, "backends": []}

    for name, _factory in DECODER_ORDER:
        dec, tried = probe_decoders(name)
        row: dict = {"backend": name, "attempts": tried}
        if dec.info.name == "none":
            row["built"] = False
            record["backends"].append(row)
            print(f"{name:12s} NOT BUILT  {tried[0] if tried else ''}")
            continue
        row["built"] = True
        row["info"] = dec.info.as_dict()
        try:
            for _ in range(args.warmup):
                dec.decode(payload)
            ms = []
            for _ in range(args.iters):
                t0 = time.perf_counter()
                dec.decode(payload)
                ms.append((time.perf_counter() - t0) * 1000.0)
        except Exception as exc:  # noqa: BLE001
            row["error"] = f"{type(exc).__name__}: {exc}"
            record["backends"].append(row)
            print(f"{name:12s} BUILT BUT FAILED  {row['error']}")
            continue
        row["decode_ms"] = {
            "p50": round(pct(ms, 0.50), 3),
            "p95": round(pct(ms, 0.95), 3),
            "max": round(max(ms), 3),
            "mean": round(statistics.fmean(ms), 3),
            "n": len(ms),
        }
        record["backends"].append(row)
        print(f"{name:12s} {dec.info.device:3s} {dec.info.version:24s} "
              f"p50 {row['decode_ms']['p50']:7.3f} ms  p95 {row['decode_ms']['p95']:7.3f} ms")

    text = json.dumps(record, indent=2)
    if args.out:
        p = pathlib.Path(args.out)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text + "\n")
        print(f"\nwrote {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
