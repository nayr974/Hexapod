"""Task 31 Part B.5: pull the served feed at 4 Hz and measure its staleness.

WHY THIS MOUNTS ITS OWN CONSOLE AND DOES NOT POLL THE LIVE BRAIN.
`GET /api/perception/faces.json` is a new route on the console router, and a
FastAPI router's routes are registered when the app is built. The brain is live
on this box serving Ryan and task 31's rules forbid restarting it, so the route
does not exist on port 8080 until somebody else restarts the unit. This script
therefore mounts **the brain's own `mount_console`** -- the same router, the
same `ConsoleAPI.read_faces_feed`, the same `authorize` -- on an ephemeral
loopback port over a throwaway store, and polls that. The only thing it cannot
prove is that the live process has been restarted, which is the one thing the
results file says is pending.

THE TOKEN IS GENERATED HERE AND NEVER PRINTED. `secrets.token_urlsafe(32)`,
held in a variable, sent as a bearer, and asserted absent from every line this
script writes. The live `CONSOLE_TOKEN` is not read and is not needed.

THE CLIENT IS THE ROBOT'S, WHEN YOU GIVE IT ONE. `--client <path>` imports
`parse_faces_json` out of a copy of the robot's own
`rrrobot/wide_face_client.py` and parses every response with it, so the
compatibility claim is executed rather than asserted. Copy it out of the robot
read-only first -- it is not in this repository and must not be committed to it:

    scp pollen@10.0.0.43:/venvs/apps_venv/lib/python3.12/site-packages/\\
        rrrobot/wide_face_client.py /tmp/<scratch>/wide_face_client.py

Without `--client` the script still runs and reports the same fields through a
local transcription, and says which of the two it used.

    uv run python bench/31/gx10-1/faces_feed_probe.py \\
        --faces /run/user/1000/hexapod/faces-bench.json --seconds 60 \\
        --client /tmp/<scratch>/wide_face_client.py \\
        --out bench/31/gx10-1/faces-feed-4hz.json
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import json
import pathlib
import secrets
import socket
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "perception" / "src"))

from perception.faces_feed import BODY_POLL_HZ, STALE_S  # noqa: E402


def _synthetic_writer(path: str, n: int, stop: threading.Event) -> threading.Thread:
    """An 8 Hz tick with `n` faces in it, and NO camera.

    Why this exists: at 02:07Z on 2026-09-12 nobody was in front of the robot's
    camera and no stored frame on this box holds a face, so the live cell above
    can only prove an empty room end to end. This cell proves the FACE ROW --
    seven fields, pixel bbox, five landmarks -- through the real
    `TrackManager`, the real `FacesFeed`, the real route and the robot's real
    parser. Everything is real except the pixels: the detections are built with
    the same `Detection` type `detect_faces` emits, and the tracker, the
    anonymous ledger and the document builder are the deployed ones.

    The staleness numbers from a `--synthetic` run are this writer's and not
    the camera's; the live cell is the one that measures staleness.
    """
    import numpy as np
    from perception.align import Pose
    from perception.detect_faces import Detection
    from perception.faces_feed import FacesFeed
    from perception.faces_stage import Face, FrameFaces
    from perception.ingest_head import FrameSlot
    from perception.people import PersonsStage

    class _Faces:
        def __init__(self):
            self.last = FrameFaces(fresh=False, camera="ok", age_s=float("inf"))
            self.frame = None

    def _face(i: int, t: float) -> Face:
        x = 300.0 + 600.0 * i + 40.0 * (t % 2.0)
        y, side = 400.0, 220.0
        lms = np.asarray([[x + 65, y + 75], [x + 155, y + 75], [x + 110, y + 120],
                          [x + 78, y + 168], [x + 142, y + 168]], dtype=np.float32)
        det = Detection(bbox=(x, y, x + side, y + side), score=0.92, landmarks=lms,
                        pose=Pose(yaw_ratio=0.12, eye_roll_deg=2.0),
                        admitted=True, identifiable=True)
        emb = np.zeros(8, dtype=np.float32)
        emb[i % 8] = 1.0
        return Face(detection=det, embedding=emb)

    faces_stage = _Faces()
    persons = PersonsStage(faces_stage, clock=time.monotonic)
    feed = FacesFeed(persons, faces_stage, path=path)

    def loop() -> None:
        period = 0.125
        next_at = time.monotonic()
        while not stop.is_set():
            now = time.monotonic()
            faces_stage.last = FrameFaces(fresh=True, camera="ok", age_s=0.0,
                                          faces=[_face(i, now) for i in range(n)],
                                          frame_wh=(1920, 1080))
            persons.assign_stage(None)
            persons.update_stage(None)
            feed(FrameSlot(frame=None, fresh=True, age_s=0.0, camera="ok",
                           camera_ok=True, dark_s=0.0, frozen_s=0.0))
            next_at += period
            stop.wait(max(0.0, next_at - time.monotonic()))

    thread = threading.Thread(target=loop, daemon=True)
    thread.start()
    return thread



def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _load_client(path: str):
    """Import the robot's own module from a copy, without installing it."""
    spec = importlib.util.spec_from_file_location("rrrobot_wide_face_client", path)
    module = importlib.util.module_from_spec(spec)
    # Registered BEFORE exec: `@dataclass(frozen=True)` resolves `cls.__module__`
    # through `sys.modules` and raises AttributeError on a module that is not
    # there yet. The robot's file has three such dataclasses.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)          # needs httpx, which the workspace has
    return module


def _fallback_parse(payload: dict):
    """The same control flow, for a run with no copy of the robot's file."""
    frame = payload.get("frame") or {}
    fw, fh = float(frame.get("w") or 0.0), float(frame.get("h") or 0.0)
    if fw <= 0.0 or fh <= 0.0:
        return (), float(payload.get("ts") or 0.0)
    out = []
    for entry in payload.get("faces") or []:
        x, y, w, h = (float(v) for v in entry["bbox"])
        out.append((str(entry.get("track_id") or ""), entry.get("label"),
                    str(entry.get("status") or "unknown"),
                    (x / fw, y / fh, w / fw, h / fh)))
    return tuple(out), float(payload.get("ts") or 0.0)


def _sample_face(ok: list, parse) -> dict | None:
    """One parsed face, as the ROBOT's dataclass holds it -- normalised bbox,
    normalised landmarks, track_id, status, pid. The proof that the row
    survived the wire and the deployed parser, in the report rather than only
    in an assertion."""
    for row in ok:
        if row.get("n_parsed"):
            faces, _ts = parse(row["_body"])
            face = faces[0]
            return {
                "track_id": face.track_id, "status": face.status,
                "label": face.label, "pid": face.pid,
                "bbox_norm": [round(v, 5) for v in face.bbox_norm],
                "landmarks_norm": ([[round(x, 5), round(y, 5)]
                                    for x, y in face.landmarks_norm]
                                   if face.landmarks_norm else None),
                "type": type(face).__name__,
            }
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--faces", required=True, help="the document the tick writes")
    ap.add_argument("--seconds", type=float, default=60.0)
    ap.add_argument("--hz", type=float, default=BODY_POLL_HZ)
    ap.add_argument("--client", default=None,
                    help="a copy of the robot's wide_face_client.py to parse with")
    ap.add_argument("--out", default=None)
    ap.add_argument("--synthetic", type=int, default=0,
                    help="write the document here from N synthetic faces instead "
                         "of reading a live tick's (see _synthetic_writer)")
    args = ap.parse_args()

    import uvicorn
    from brain.console import mount_console
    from brain.store.store import Store
    from fastapi import FastAPI

    parse, parser_name = _fallback_parse, "transcribed (no --client given)"
    if args.client:
        parse = _load_client(args.client).parse_faces_json
        parser_name = f"the robot's own parse_faces_json, from {args.client}"

    stop = threading.Event()
    writer = _synthetic_writer(args.faces, args.synthetic, stop) if args.synthetic else None

    token = secrets.token_urlsafe(32)        # never printed, never written
    port = _free_port()
    tmp = pathlib.Path(f"/tmp/faces-probe-{port}")
    tmp.mkdir(exist_ok=True)

    with Store.open(tmp / "probe.db") as store:
        store.day_boundary(writer="bench.31.b5", session_id="bench")
        app = FastAPI()
        mount_console(app, store=store, token=token, serve_static=False,
                      faces_path=args.faces)
        config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        while not server.started:
            time.sleep(0.02)

        url = f"http://127.0.0.1:{port}/api/perception/faces.json"
        request_headers = {"Authorization": f"Bearer {token}"}
        samples: list[dict] = []
        period = 1.0 / args.hz
        t_end = time.monotonic() + args.seconds
        next_at = time.monotonic()
        try:
            while time.monotonic() < t_end:
                arrival, status, body, err = None, None, None, None
                t0 = time.perf_counter()
                try:
                    req = urllib.request.Request(url, headers=request_headers)
                    with urllib.request.urlopen(req, timeout=1.0) as resp:
                        status = resp.status
                        body = json.loads(resp.read())
                except urllib.error.HTTPError as exc:
                    status, err = exc.code, exc.read().decode()[:200]
                except Exception as exc:  # noqa: BLE001
                    err = f"{type(exc).__name__}: {exc}"
                rtt_ms = (time.perf_counter() - t0) * 1000.0
                arrival = time.time()

                row = {"at": round(arrival, 3), "status": status,
                       "rtt_ms": round(rtt_ms, 3), "error": err}
                if body is not None:
                    faces, service_ts = parse(body)
                    row.update(
                        camera=body.get("camera"),
                        n_faces=len(body.get("faces") or []),
                        n_parsed=len(faces),
                        ts=service_ts,
                        staleness_s=round(arrival - service_ts, 4),
                        frame=body.get("frame"),
                    )
                    row["_body"] = body
                samples.append(row)
                next_at += period
                time.sleep(max(0.0, next_at - time.monotonic()))
        finally:
            server.should_exit = True
            thread.join(timeout=5)
            stop.set()
            if writer is not None:
                writer.join(timeout=5)

    with contextlib.suppress(OSError):
        (tmp / "probe.db").unlink()

    ok = [s for s in samples if s.get("status") == 200]
    stale = sorted(s["staleness_s"] for s in ok)
    rtts = sorted(s["rtt_ms"] for s in ok)

    def pct(values, q):
        if not values:
            return None
        return round(values[min(len(values) - 1, int(q * (len(values) - 1)))], 4)

    report = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "url": url.replace(f":{port}", ":<ephemeral>"),
        "parser": parser_name,
        "producer": (f"synthetic, {args.synthetic} face(s) at 8 Hz, no camera"
                     if args.synthetic else "the live tick"),
        "poll_hz": args.hz,
        "seconds": args.seconds,
        "polls": len(samples),
        "ok": len(ok),
        "non_200": [s["status"] for s in samples if s.get("status") != 200][:20],
        "faces_seen": sorted({s.get("n_faces") for s in ok}),
        "parsed_equals_served": all(s["n_parsed"] == s["n_faces"] for s in ok),
        "frame": ok[0]["frame"] if ok else None,
        "one_parsed_face": _sample_face(ok, parse),
        "camera_words": sorted({s.get("camera") for s in ok}),
        "staleness_s": {
            "p50": pct(stale, 0.50), "p90": pct(stale, 0.90),
            "p95": pct(stale, 0.95), "max": pct(stale, 1.0),
            "mean": round(statistics.fmean(stale), 4) if stale else None,
        },
        "route_rtt_ms": {"p50": pct(rtts, 0.50), "p95": pct(rtts, 0.95)},
        "old_service_claim_s": [0.3, 1.0],
        "stale_refused_after_s": STALE_S,
    }
    text = json.dumps(report, indent=2)
    assert token not in text, "the bench token must never be written"
    print(text)
    if args.out:
        pathlib.Path(args.out).write_text(text + "\n")
        raw = pathlib.Path(args.out).with_suffix(".samples.json")
        raw.write_text(json.dumps(
            [{k: v for k, v in r.items() if k != "_body"} for r in samples]) + "\n")
        print(f"\nwrote {args.out} and {raw}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
