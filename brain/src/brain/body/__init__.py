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
"""

from __future__ import annotations

from . import frames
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
from .hub import ROBOT_QUEUE_MAX, WEB_QUEUE_MAX, Hub, HubClient, pump
from .server import (
    DEFAULT_SESSION_ID,
    UNAUTHORIZED_CLOSE_CODE,
    ConvergeState,
    build_app,
    dispatch,
)

__all__ = [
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
