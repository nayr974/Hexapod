#!/usr/bin/env python3
"""bench/15/partE/pull_frames.py -- task 15 Part E.2.

Pull `/camera/latest.jpg` from the robot's debug API at a requested frame
rate for a fixed duration and record, per frame: the request round trip
(connect / first byte / body complete), the body size, the ETag (which
carries the hardware JPEG encoder's capture sequence number, `"<salt>-j<seq>"`,
see RRRobot `debug_api.py:230`), and the GX10's Pillow decode time.

The frame carries **no capture timestamp** -- its EXIF is a Broadcom TIFF
block with Model/ImageWidth/ImageLength and no DateTime (measured,
`bench/15/partE/08-jpeg-headers.txt`), so per-frame latency here is the
request round trip, exactly as the brief's fallback says.

Requests are issued on a fixed schedule from one thread (a new TCP
connection per request, because the Pi's `BaseHTTPServer` is HTTP/1.0 and
closes); decoding runs on a small thread pool so a slow decode cannot
push the request schedule. Nothing is written to the robot: GET only.

    uv run --with pillow python bench/15/partE/pull_frames.py \
        --url http://192.168.88.2:8765/camera/latest.jpg \
        --fps 10 --seconds 60 --label link-10fps --out <dir>
"""

from __future__ import annotations

import argparse
import concurrent.futures
import io
import json
import pathlib
import statistics
import time
import urllib.request


def pct(values: list[float], q: float) -> float:
    if not values:
        return float("nan")
    s = sorted(values)
    if len(s) == 1:
        return s[0]
    idx = (len(s) - 1) * q
    lo = int(idx)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (idx - lo)


def decode(frame: bytes, max_px: int, quality: int) -> dict:
    """Mirror `brain.tools.camera.downscale`: decode, fit longest edge, re-encode."""
    from PIL import Image

    t0 = time.perf_counter()
    with Image.open(io.BytesIO(frame)) as image:
        image.load()
        src = (image.width, image.height)
        t_decode = time.perf_counter()
        converted = image.convert("RGB") if image.mode != "RGB" else image
        longest = max(converted.width, converted.height)
        if longest > max_px:
            scale = max_px / float(longest)
            size = (max(1, round(converted.width * scale)), max(1, round(converted.height * scale)))
            converted = converted.resize(size, Image.LANCZOS)
        buffer = io.BytesIO()
        converted.save(buffer, format="JPEG", quality=quality, optimize=True)
        out = buffer.getvalue()
    t1 = time.perf_counter()
    return {
        "decode_ms": (t_decode - t0) * 1000.0,
        "downscale_total_ms": (t1 - t0) * 1000.0,
        "src_w": src[0], "src_h": src[1],
        "sent_w": converted.width, "sent_h": converted.height,
        "sent_bytes": len(out),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--fps", type=float, required=True)
    ap.add_argument("--seconds", type=float, default=60.0)
    ap.add_argument("--label", required=True)
    ap.add_argument("--out", required=True, help="directory for the jsonl + summary")
    ap.add_argument("--archive", default="", help="directory for one sample frame")
    ap.add_argument("--max-px", type=int, default=640)
    ap.add_argument("--quality", type=int, default=80)
    ap.add_argument("--timeout", type=float, default=4.0)
    args = ap.parse_args()

    outdir = pathlib.Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)
    jsonl = outdir / f"{args.label}.jsonl"

    period = 1.0 / args.fps
    n_slots = int(round(args.seconds * args.fps))
    rows: list[dict] = []
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=3)
    futures: list[tuple[int, concurrent.futures.Future]] = []
    sample_saved = False

    t_start_wall = time.time()
    t0 = time.perf_counter()
    opener = urllib.request.build_opener()

    for slot in range(n_slots):
        target = t0 + slot * period
        now = time.perf_counter()
        late_ms = (now - target) * 1000.0
        if now < target:
            time.sleep(target - now)
            late_ms = 0.0
        t_req = time.perf_counter()
        row: dict = {"slot": slot, "t_req_s": t_req - t0, "schedule_late_ms": late_ms}
        try:
            req = urllib.request.Request(args.url, headers={"Accept": "image/jpeg"})
            with opener.open(req, timeout=args.timeout) as resp:
                t_hdr = time.perf_counter()
                body = resp.read()
                t_body = time.perf_counter()
                row["status"] = resp.status
                row["etag"] = resp.headers.get("ETag", "")
                row["bytes"] = len(body)
                row["ttfb_ms"] = (t_hdr - t_req) * 1000.0
                row["rtt_ms"] = (t_body - t_req) * 1000.0
        except Exception as exc:  # noqa: BLE001 -- a failed pull is a result
            row["status"] = 0
            row["error"] = f"{type(exc).__name__}: {exc}"
            row["rtt_ms"] = (time.perf_counter() - t_req) * 1000.0
            rows.append(row)
            continue

        if args.archive and not sample_saved:
            p = pathlib.Path(args.archive)
            p.mkdir(parents=True, exist_ok=True)
            (p / f"{args.label}-sample.jpg").write_bytes(body)
            sample_saved = True

        futures.append((slot, pool.submit(decode, body, args.max_px, args.quality)))
        rows.append(row)

    t_end = time.perf_counter()
    pool.shutdown(wait=True)
    by_slot = {r["slot"]: r for r in rows}
    for slot, fut in futures:
        try:
            by_slot[slot].update(fut.result())
        except Exception as exc:  # noqa: BLE001
            by_slot[slot]["decode_error"] = f"{type(exc).__name__}: {exc}"

    with jsonl.open("w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")

    ok = [r for r in rows if r.get("status") == 200]
    rtts = [r["rtt_ms"] for r in ok]
    ttfbs = [r["ttfb_ms"] for r in ok]
    sizes = [r["bytes"] for r in ok]
    decs = [r["decode_ms"] for r in ok if "decode_ms" in r]
    downs = [r["downscale_total_ms"] for r in ok if "downscale_total_ms" in r]
    etags = [r.get("etag", "") for r in ok]
    uniq = len({e for e in etags if e})
    # consecutive repeats: the endpoint served the same encoder sequence twice
    repeats = sum(1 for a, b in zip(etags, etags[1:]) if a and a == b)
    wall = t_end - t0

    summary = {
        "label": args.label,
        "url": args.url,
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t_start_wall)),
        "ended_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t_start_wall + wall)),
        "requested_fps": args.fps,
        "seconds": args.seconds,
        "slots": n_slots,
        "ok": len(ok),
        "errors": len(rows) - len(ok),
        "wall_s": round(wall, 3),
        "achieved_fps": round(len(ok) / wall, 3),
        "unique_etags": uniq,
        "unique_fps": round(uniq / wall, 3),
        "consecutive_repeats": repeats,
        "rtt_ms": {"p50": round(pct(rtts, .5), 2), "p95": round(pct(rtts, .95), 2),
                   "min": round(min(rtts), 2) if rtts else None,
                   "max": round(max(rtts), 2) if rtts else None,
                   "mean": round(statistics.fmean(rtts), 2) if rtts else None},
        "ttfb_ms": {"p50": round(pct(ttfbs, .5), 2), "p95": round(pct(ttfbs, .95), 2)},
        "bytes": {"p50": int(pct(sizes, .5)), "min": min(sizes) if sizes else None,
                  "max": max(sizes) if sizes else None,
                  "mean": int(statistics.fmean(sizes)) if sizes else None},
        "decode_ms": {"p50": round(pct(decs, .5), 2), "p95": round(pct(decs, .95), 2),
                      "mean": round(statistics.fmean(decs), 2) if decs else None},
        "downscale_total_ms": {"p50": round(pct(downs, .5), 2), "p95": round(pct(downs, .95), 2)},
        "schedule_late_ms_p95": round(pct([r["schedule_late_ms"] for r in rows], .95), 2),
        "mbps_on_the_wire": round(sum(sizes) * 8 / wall / 1e6, 2),
    }
    (outdir / f"{args.label}.summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
