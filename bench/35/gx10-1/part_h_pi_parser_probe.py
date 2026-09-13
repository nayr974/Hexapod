"""Task 35 Part H: the DEPLOYED PI's own `[LOOK:<x>]` path, against a person.

Task 34 Part A's precedent (`bench/34/gx10-1/reverse_channel_probe.py`), which
is why this needs no restart: a FastAPI router's routes are registered when the
app is built, the live brain predates Part H, and restarting it is a publish.
So this mounts the brain's own `mount_console` -- the same router, the same
`perception_views` -- on an ephemeral loopback port over a throwaway store
seeded with a ROSTER, and runs the Pi's own `core_tools._try_object_look`
against it. The token is generated here, never printed, and asserted absent
from the report.

Take the Pi's file read-only first (it is Ryan's other repository, installed on
the robot):

    scp pollen@10.0.0.43:/venvs/apps_venv/lib/python3.12/site-packages/\\
        rrrobot/tools/core_tools.py  <scratch>/core_tools.py

    uv run --no-sync python bench/35/gx10-1/part_h_pi_parser_probe.py \\
        --pi-src <scratch> --out bench/35/gx10-1/part-h-pi-parser.json

WHAT IT CANNOT SHOW. `_try_object_look` is only half of `_handle_look`: a
`found: false` falls through to the wide-attention selector, which needs the
robot's own `faces.json` poller and its movement stack. The fall-through is
read here off the return value (None means "the person path runs"), not
executed.
"""

from __future__ import annotations

import argparse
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

SEED_TS = "2026-09-13T21:06:15.939Z"
PID = "450ed9"
ID_KEY = "id:Ryan"


def _sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _load_core_tools(path: pathlib.Path):
    spec = importlib.util.spec_from_file_location("pi_core_tools", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["pi_core_tools"] = module
    spec.loader.exec_module(module)
    return module


class _Recorder:
    """Stands in for the Pi's `MovementManager`. Records, turns nothing."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def look_yaw_with_hold(self, **kw) -> None:
        self.calls.append(kw)


def _seed(store) -> None:
    """The live room of 2026-09-13T21:06Z: one named person on the roster, one
    object. The roster row is the live one, transcribed (`bearing_rad -0.0045`
    was the live value; -0.1026 is the fixture's and is used here so the turn
    is a visible number rather than a zero)."""
    store.set("entities", ID_KEY, {
        "kind": "person", "label": "Ryan", "yaw": -0.0447, "frame": "head_camera",
        "last_seen": SEED_TS, "confidence": 1.0, "source": "head",
    }, writer="perception.room")
    store.set("entities", "obj:shelf:156", {
        "kind": "object", "label": "shelf", "yaw": -0.6596, "frame": "head_camera",
        "last_seen": SEED_TS, "confidence": 0.9896, "source": "head",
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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pi-src", required=True, type=pathlib.Path)
    ap.add_argument("--out", required=True, type=pathlib.Path)
    args = ap.parse_args()

    import uvicorn
    from brain.console import mount_console
    from brain.console import perception_views as pv
    from brain.store.store import Store
    from fastapi import FastAPI

    core_path = args.pi_src / "core_tools.py"
    core = _load_core_tools(core_path)

    token = secrets.token_urlsafe(32)        # never printed, never written
    port = _free_port()
    tmp = pathlib.Path(tempfile.mkdtemp(prefix=f"part-h-probe-{port}-"))

    report: dict = {
        "what": "the deployed Pi's own [LOOK:<x>] path, against a PERSON, in "
                "both states of PERCEPTION_OBJECT_BEARING_PERSONS",
        "flag_default_in_this_tree": pv.OBJECT_BEARING_PERSONS,
        "pi_source": {"core_tools.py": {
            "sha256": _sha256(core_path),
            "loaded": "whole module, spec_from_file_location"}},
        "object_look_min_conf": core._OBJECT_LOOK_MIN_CONF,
        "track_id_re": core._TRACK_ID_RE.pattern,
        "cells": {},
    }

    with Store.open(tmp / "probe.db") as store:
        store.day_boundary(writer="bench.35.h", session_id="bench")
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
            recorder = _Recorder()
            deps = types.SimpleNamespace(
                object_bearing_url=faces_url, object_bearing_token=token,
                movement_manager=recorder)
            # Both states of `PERCEPTION_OBJECT_BEARING_PERSONS`. OFF is what
            # the brain restart publishes: the person refs answer `found:
            # false`, `_try_object_look` returns None, and `_handle_look` falls
            # through to the wide-attention selector -- the tracker the robot
            # has today, kept. ON is what flipping the flag would do: one
            # `look_yaw_with_hold`, and no fall-through.
            for enabled in (False, True):
                pv.OBJECT_BEARING_PERSONS = enabled
                cell = report["cells"].setdefault(
                    f"try_object_look_persons_{'on' if enabled else 'off'}", {})
                for ref in ("ryan", "Ryan", PID, "shelf", "gavin"):
                    recorder.calls.clear()
                    doc = await core._fetch_object_bearing(faces_url, token, ref)
                    result = await core._try_object_look(deps, ref)
                    cell[ref] = {
                        "document": doc,
                        "returned": result,
                        "movement_manager.look_yaw_with_hold": list(recorder.calls),
                        # `_handle_look` (core_tools.py:344-346): None here is
                        # the fall-through to the wide-attention selector.
                        "falls_through_to_the_person_selector": result is None,
                        # The Pi's own track-id test, which decides WHICH
                        # selector call the fall-through makes (`:358`).
                        "would_be_read_as_a_track_id": bool(
                            core._TRACK_ID_RE.fullmatch(ref.lower())),
                    }

        asyncio.run(run())
        server.should_exit = True
        time.sleep(0.2)

    text = json.dumps(report, indent=2, sort_keys=True)
    assert token not in text, "the token reached the report"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
