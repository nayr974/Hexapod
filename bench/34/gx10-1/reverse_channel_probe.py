"""Task 34 Part A: run the DEPLOYED PI's own reverse-channel clients against
the two routes this slice serves.

WHY THIS EXISTS AND WHAT IT PROVES. `tests/contract/test_console_perception_
views.py` proves the documents match the shapes read out of RRRobot's
`debug_http.py` and `room_model.py`. It cannot prove the robot can read them:
a document that satisfies our tests and not the Pi's parser is worthless, and
the Pi's caller for both routes is `except Exception -> None` with one
`logger.debug` on a box that writes no log, so the failure would be silent.
This script therefore executes the robot's OWN code against our OWN routes.

WHY IT MOUNTS ITS OWN CONSOLE. Task 31 B.5's reason, unchanged: a FastAPI
router's routes are registered when the app is built, the brain is live on this
box serving Ryan, and the rules forbid restarting it, so
`/api/perception/object_bearing` does not exist on port 8080 until somebody
else restarts the unit. This mounts the brain's own `mount_console` -- the same
router, the same `perception_views`, the same `authorize` -- on an ephemeral
loopback port over a throwaway store seeded with task 31's object fixture.

THE TWO WAYS THE PI'S CODE IS LOADED, AND WHY THEY DIFFER.

  * `rrrobot/tools/core_tools.py` imports only json/logging/re/dataclasses/
    typing/httpx at module level, so it is loaded WHOLE, by
    `importlib.util.spec_from_file_location`, exactly as B.5 loaded
    `wide_face_client.py`. `_fetch_object_bearing` AND the full decision path
    `_try_object_look` both run -- including the `_OBJECT_LOOK_MIN_CONF = 0.25`
    floor and the `look_yaw_with_hold` call, which lands on a recorder.
  * `rrrobot/audio_coordinator.py` imports the whole `rrrobot` package
    (`audio_bridge`, `config`, `voice.turn_route`, `audio_ipc`, ...) and cannot
    be imported off-robot. Stubbing a dozen modules would mean the thing that
    ran was partly ours. Instead the exact source of
    `AudioCoordinator._fetch_refresh_target` -- and of the five lines of
    `_idle_refresh_loop` that read its answer -- is cut out of the copied file
    BY `ast`, at the byte level, compiled, and called. What runs is the Pi's
    text, and the report carries the file's sha256 and the line span so the cut
    can be checked.

THE COPIES ARE READ-ONLY AND ARE NOT COMMITTED. They are Ryan's other
repository's source, installed on Ryan's robot. Take them read-only first:

    scp pollen@10.0.0.43:/venvs/apps_venv/lib/python3.12/site-packages/\\
        rrrobot/tools/core_tools.py      <scratch>/core_tools.py
    scp pollen@10.0.0.43:/venvs/apps_venv/lib/python3.12/site-packages/\\
        rrrobot/audio_coordinator.py     <scratch>/audio_coordinator.py

THE TOKEN IS GENERATED HERE AND NEVER PRINTED. `secrets.token_urlsafe(32)`,
sent as a bearer, and asserted absent from the report before it is written.
The live `CONSOLE_TOKEN` is not read and is not needed.

    uv run python bench/34/gx10-1/reverse_channel_probe.py \\
        --pi-src <scratch> --out bench/34/gx10-1/reverse-channel-pi-parser.json
"""

from __future__ import annotations

import argparse
import ast
import asyncio
import hashlib
import importlib.util
import json
import pathlib
import secrets
import socket
import sys
import tempfile
import threading
import time
import types

SEED_TS = "2026-09-12T21:22:48.784Z"
PID = "450ed9"
ANON_KEY = f"anon:{PID}"
ID_KEY = "id:Ryan"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------- the fixture


def _seed(store) -> None:
    """Task 31's objects and task 32's enrolment, in the shapes they really
    are -- the same transcription `tests/contract/test_console_perception_
    views.py::_seed` carries, so the probe and the tests see one fixture."""
    store.set("entities", ANON_KEY, {
        "kind": "person", "label": "Ryan", "enrolled_by": "conversation",
        "face_person_id": PID, "yaw": -0.3493, "frame": "head_camera",
        "last_seen": SEED_TS, "confidence": 1.0, "source": "head",
    }, writer="perception.persons")
    store.set("entities", ID_KEY, {
        "kind": "person", "label": "Ryan", "yaw": -0.0447, "frame": "head_camera",
        "last_seen": "2026-09-12T21:22:56.294Z", "confidence": 1.0, "source": "head",
    }, writer="perception.room")
    for key, label, yaw, conf in (
        ("obj:shelf:156", "shelf", -0.6596, 0.9896),
        ("obj:desk:9", "desk", -0.5710, 0.7749),
        ("obj:bottle:6", "bottle", -0.7566, 0.5689),
    ):
        store.set("entities", key, {
            "kind": "object", "label": label, "yaw": yaw, "frame": "head_camera",
            "last_seen": SEED_TS, "confidence": conf, "source": "head",
        }, writer="perception.objects")
    store.set("state", "room_now", {"json": {
        "ts": SEED_TS, "camera_ok": True, "camera": "ok", "people": 1,
        "unknowns": 0, "names": ["Ryan"], "n_present": 1,
        "last_present_ts": SEED_TS, "roster_frame": "head_camera",
        "identity_states": {}, "gaze": {},
        "roster": [{
            "key": ID_KEY, "identity": "Ryan", "pid": PID, "status": "known",
            "attentive": True, "last_seen": SEED_TS, "last_seen_age_s": 0.4,
            "present_s": 597.5, "in_view": True, "confidence": 0.7046,
            "persistence": 1.0, "bearing_rad": -0.1026, "bearing_deg": -5.88,
            "frame": "head_camera",
        }],
        "objects": [{"key": "obj:shelf:156", "label": "shelf",
                     "confidence": 0.9896, "bearing_rad": -0.6596,
                     "bearing_deg": -37.79}],
        "events": [], "gist": None, "writer": "perception.room",
    }}, writer="perception.room")


# ------------------------------------------------------- loading the Pi's code


def _load_core_tools(path: pathlib.Path):
    """The whole module, as B.5 loaded `wide_face_client.py`."""
    spec = importlib.util.spec_from_file_location("pi_core_tools", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["pi_core_tools"] = module
    spec.loader.exec_module(module)
    return module


def _cut(path: pathlib.Path, class_name: str, func_name: str):
    """The exact source of one method, cut out of the Pi's file by `ast`.

    Returns `(callable, {"lines": [a, b], "source": <text>})`. The function is
    compiled from the Pi's own bytes with `httpx`, `config` and `logger` bound
    in its globals -- everything `_fetch_refresh_target` touches and nothing
    else.
    """
    import httpx

    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    node = None
    for top in tree.body:
        if isinstance(top, ast.ClassDef) and top.name == class_name:
            for item in top.body:
                if isinstance(item, ast.AsyncFunctionDef) and item.name == func_name:
                    node = item
    if node is None:
        raise SystemExit(f"{func_name} not found in {path}")
    source = ast.get_source_segment(text, node)
    dedented = "\n".join(
        line[4:] if line.startswith("    ") else line for line in source.split("\n"))
    namespace: dict = {"httpx": httpx}
    exec(compile(dedented, str(path), "exec"), namespace)      # noqa: S102
    return namespace[func_name], {"lines": [node.lineno, node.end_lineno],
                                  "source": source}


class _Recorder:
    """Stands in for the Pi's `MovementManager`. Records, turns nothing."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def look_yaw_with_hold(self, **kw) -> None:
        self.calls.append(kw)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pi-src", required=True, type=pathlib.Path,
                    help="directory holding the read-only copies from the Pi")
    ap.add_argument("--out", required=True, type=pathlib.Path)
    args = ap.parse_args()

    import uvicorn
    from brain.console import mount_console
    from brain.store.store import Store
    from fastapi import FastAPI

    core_path = args.pi_src / "core_tools.py"
    audio_path = args.pi_src / "audio_coordinator.py"
    core = _load_core_tools(core_path)
    fetch_refresh, refresh_cut = _cut(audio_path, "AudioCoordinator",
                                      "_fetch_refresh_target")

    token = secrets.token_urlsafe(32)        # never printed, never written
    port = _free_port()
    tmp = pathlib.Path(tempfile.mkdtemp(prefix=f"reverse-probe-{port}-"))

    report: dict = {
        "what": "the deployed Pi's own reverse-channel clients, against ours",
        "pi_source": {
            "core_tools.py": {"sha256": _sha256(core_path),
                              "loaded": "whole module, spec_from_file_location"},
            "audio_coordinator.py": {
                "sha256": _sha256(audio_path),
                "loaded": f"ast cut of AudioCoordinator._fetch_refresh_target, "
                          f"lines {refresh_cut['lines'][0]}-{refresh_cut['lines'][1]}"},
        },
        "object_look_min_conf": core._OBJECT_LOOK_MIN_CONF,
        "cells": {},
    }

    with Store.open(tmp / "probe.db") as store:
        store.day_boundary(writer="bench.34.a", session_id="bench")
        _seed(store)
        app = FastAPI()
        mount_console(app, store=store, token=token, serve_static=False)
        config = uvicorn.Config(app, host="127.0.0.1", port=port,
                                log_level="warning")
        server = uvicorn.Server(config)
        threading.Thread(target=server.run, daemon=True).start()
        while not server.started:
            time.sleep(0.02)

        faces_url = f"http://127.0.0.1:{port}/api/perception/faces.json"
        report["faces_url_given_to_the_pi"] = faces_url

        async def run() -> None:
            # --- cell 1: the Pi derives the object_bearing URL and fetches ---
            doc = await core._fetch_object_bearing(faces_url, token, "shelf")
            report["cells"]["1_object_bearing_fetch"] = {
                "how": "rrrobot.tools.core_tools._fetch_object_bearing, verbatim",
                "ref": "shelf", "document": doc,
            }

            # --- cell 2: the Pi's whole [LOOK:<object>] decision path -------
            recorder = _Recorder()
            deps = types.SimpleNamespace(
                object_bearing_url=faces_url, object_bearing_token=token,
                movement_manager=recorder)
            for ref in ("shelf", "water bottle", "obj:desk:9", "unicorn"):
                recorder.calls.clear()
                result = await core._try_object_look(deps, ref)
                report["cells"].setdefault("2_try_object_look", {})[ref] = {
                    "returned": result,
                    "movement_manager.look_yaw_with_hold": list(recorder.calls),
                }

            # --- cell 3: the Pi fetches refresh_target, short and long ------
            coordinator = types.SimpleNamespace()
            pi_config = types.SimpleNamespace(
                FACE_WIDE_SERVICE_URL=faces_url, FACE_WIDE_SERVICE_TOKEN=token)
            fetch_refresh.__globals__["config"] = pi_config
            fetch_refresh.__globals__["logger"] = _NullLogger()
            for long_ in (False, True):
                doc = await fetch_refresh(coordinator, long_)
                # The five lines of `_idle_refresh_loop` that read the answer
                # (`audio_coordinator.py:674-684`), transcribed here because
                # they live inside a `while True:` with a camera worker in it.
                import math as _math
                usable = bool(doc and doc.get("found")
                              and doc.get("yaw_deg") is not None)
                report["cells"].setdefault("3_refresh_target", {})[
                    "long" if long_ else "short"] = {
                    "how": "AudioCoordinator._fetch_refresh_target, ast-cut, verbatim",
                    "document": doc,
                    "the_loop_would_glance": usable,
                    "world_presence_confident": (bool(doc.get("presence_confident"))
                                                 if doc else None),
                    "yaw_rad_commanded": (_math.radians(float(doc["yaw_deg"]))
                                          if usable else None),
                    # The Pi's own `logger.info` format (audio_coordinator.py:682).
                    "log_line": (
                        "idle worldview-refresh glance -> {}:{} yaw={:+.0f}".format(
                            doc.get("mode"), doc.get("ref"), float(doc["yaw_deg"]))
                        if usable else None),
                }

            # --- cell 4: the path the rules file transcribed ----------------
            import httpx
            base = faces_url[:-len("/faces.json")]
            async with httpx.AsyncClient(timeout=2.0) as client:
                bad = await client.get(base + "/attention/object_bearing",
                                       params={"ref": "shelf"},
                                       headers={"Authorization": f"Bearer {token}"})
            report["cells"]["4_the_rules_files_path"] = {
                "url_path": "/api/perception/attention/object_bearing",
                "status": bad.status_code,
                "note": "docs/rules/perception.md section 12 writes this path for "
                        "a route debug_http.py:170 dispatches as /object_bearing",
            }

        asyncio.run(run())
        server.should_exit = True

    text = json.dumps(report, indent=2, sort_keys=True)
    assert token not in text, "the bearer reached the report"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


class _NullLogger:
    def debug(self, *a, **k) -> None: ...
    def info(self, *a, **k) -> None: ...
    def warning(self, *a, **k) -> None: ...


if __name__ == "__main__":
    raise SystemExit(main())
