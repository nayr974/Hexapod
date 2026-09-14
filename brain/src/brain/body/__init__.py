"""Body protocol v1 over FastAPI: `docs/contracts/body-protocol-v1.md`.

    from brain.body import ConvergeState, Hub, build_app

    hub = Hub(on_robot_overflow=engine.on_robot_overflow)
    app = build_app(engine=engine, hub=hub,
                    converge=ConvergeState(store), debug_frames=False)

Layout:

* `frames.py`  every frame the contract lists, built in one place, plus the
               schema validator used at the socket boundary in debug mode
* `hub.py`     one bounded queue per client, the pump, the overflow rule
* `server.py`  `/robot`, `/health`, the converge push and the receive loop

Body protocol v2 (`docs/contracts/body-protocol-v2.md`), task 37 Part A and
task 38 Part B:

* `v2.py`        every v2 frame built and parsed in one place, plus the v2
                 schema validator
* `identity.py`  contract 2.0's `brain_id` and `instance_id`
* `telemetry.py` what `pose`, `touch` and `imu_event` become in the store
* `look.py`      `[LOOK:<ref>]` resolved into one `look_at` (contract 4.11)
"""

from __future__ import annotations

from . import frames, gaze_relay, identity, look, telemetry, v2
from .frames import (
    CONVERGE_ORDER,
    MOOD_FRESH_S,
    SCHEMA_PATH,
    Frame,
    FrameSchemaError,
    schema_available,
    validate_in,
    validate_out,
)
from .gaze_relay import GazeRelay, check_gaze_frame
from .hub import ROBOT_QUEUE_MAX, WEB_QUEUE_MAX, Hub, HubClient, pump
from .identity import BrainIdentity
from .look import LookAtTap, look_at_for, look_at_tap
from .server import (
    BODY_TELEMETRY_FRAMES,
    DEFAULT_SESSION_ID,
    UNAUTHORIZED_CLOSE_CODE,
    ConvergeState,
    build_app,
    dispatch,
)
from .telemetry import BodyTelemetry, body_pose_row

__all__ = [
    "BODY_TELEMETRY_FRAMES",
    "BodyTelemetry",
    "BrainIdentity",
    "GazeRelay",
    "check_gaze_frame",
    "gaze_relay",
    "LookAtTap",
    "body_pose_row",
    "identity",
    "look",
    "look_at_for",
    "look_at_tap",
    "telemetry",
    "v2",
    "CONVERGE_ORDER",
    "DEFAULT_SESSION_ID",
    "MOOD_FRESH_S",
    "ROBOT_QUEUE_MAX",
    "SCHEMA_PATH",
    "UNAUTHORIZED_CLOSE_CODE",
    "WEB_QUEUE_MAX",
    "ConvergeState",
    "Frame",
    "FrameSchemaError",
    "Hub",
    "HubClient",
    "build_app",
    "dispatch",
    "frames",
    "pump",
    "schema_available",
    "validate_in",
    "validate_out",
]
