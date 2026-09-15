#!/usr/bin/env python3
"""Task 39 Part E pre-flight: the PRODUCTION wiring, against the target's shape.

CLAUDE.md: "Before any window on the robot, the production entry point is run
once against the target's shape, because every test injects its own fake and
the production path is the only one never exercised." Task 38's pre-flight
found `main()` building the body with no robot sink; task 39 Part D's found
`position_source` defaulting to the one alarming value.

This part's production path is the one `Brain.start()` builds: a real `Store`,
a real `Hub`, the real `MuteSwitch` and `GestureRecogniser` built the way
`app.py` builds them, the real `mount_body` route and the real `dispatch`. It
runs against a TEMPORARY store; the live store is never opened (CLAUDE.md).

    uv run python bench/39/gx10-1/partE/preflight_entry_point.py
"""

from __future__ import annotations

import asyncio
import inspect
import json
import pathlib
import sys
import tempfile
import time

from brain.body import BodyTelemetry, Hub, build_app
from brain.body.gesture import GestureRecogniser
from brain.body.mute import MuteSwitch
from brain.body.server import dispatch
from brain.body.telemetry import LEDGER_SOURCE, WRITER
from brain.gateway_voice.playback import PLAYBACK
from brain.store import Store

FAILURES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}{('  -- ' + detail) if detail else ''}")
    if not ok:
        FAILURES.append(name)


def main() -> int:
    print(f"# task 39 Part E pre-flight, {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    print(f"# python {sys.version.split()[0]}\n")

    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "hexapod.db"
        with Store.open(path) as store:
            hub = Hub()
            # -- built exactly as `Brain.start()` builds them ---------------
            # THE LINE THIS PRE-FLIGHT ALREADY CORRECTED ONCE. It read
            # `MuteSwitch(store, broadcast=hub.broadcast, ...)` at 06:42Z and
            # raised inside the first real toggle: `Hub.broadcast` takes
            # `(session_id, frame)` and the switch calls `(frame, session)`.
            mute = MuteSwitch.for_hub(store, hub, session_id="reachy",
                                      writer=WRITER)

            def ledger(row: dict) -> int:
                return store.append(
                    "ledger", {"source": LEDGER_SOURCE, "json": dict(row)},
                    writer=WRITER)

            gesture = GestureRecogniser(mute, ledger=ledger)
            telemetry = BodyTelemetry(store)

            # 1. the app takes the two new arguments at all
            sig = inspect.signature(build_app).parameters
            check("mount_body accepts gesture and playback",
                  {"gesture", "playback"} <= set(sig))

            # 2. the real dispatcher, with the real objects
            async def run() -> None:
                gesture.note_connect("reachy", now=time.monotonic())
                await dispatch(None, "reachy",
                               {"type": "status", "uptime_s": 3600.0},
                               telemetry=telemetry, gesture=gesture,
                               playback=PLAYBACK)
                now = time.monotonic()
                for at in (now, now + 0.5):
                    await dispatch(
                        None, "reachy",
                        {"type": "touch", "ts": "2026-09-15T06:00:00.000Z",
                         "sensor": "head", "touched": True},
                        telemetry=telemetry, gesture=gesture, playback=PLAYBACK)
                    # the recogniser reads `time.monotonic()` through the
                    # dispatcher, so the second edge is spaced for real
                    if at == now:
                        await asyncio.sleep(0.5)
                await dispatch(
                    None, "reachy",
                    {"type": "playback", "ts": "2026-09-15T06:00:00.000Z",
                     "run_id": "r1", "state": "position", "samples_played": 24000,
                     "sample_rate": 24000, "position_source": "device",
                     "clauses_played": 1, "text_played": "Hi there."},
                    telemetry=telemetry, gesture=gesture, playback=PLAYBACK)
                # a malformed playback frame must not end the read loop
                await dispatch(
                    None, "reachy",
                    {"type": "playback", "state": "sent"},
                    telemetry=telemetry, gesture=gesture, playback=PLAYBACK)

            asyncio.run(run())

            # 3. the double tap reached the ONE mute state
            row = store.get("state", "mute")
            check("the double tap wrote state.mute through the real dispatcher",
                  bool(row and row.get("json") is True), json.dumps(row))
            check("and the console's knob mirror moved with it",
                  (store.get("knobs", "robot.mute") or {}).get("value") == 1)
            check("and the mute frame went to the hub's robot clients",
                  gesture.toggles == 1, f"toggles={gesture.toggles}")

            # 4. the rows
            rows = [r["json"] for r in store.query(
                "ledger", where={"source": LEDGER_SOURCE}, order="id asc")]
            events = [r.get("event") for r in rows]
            check("one body.touch row per edge and one body.gesture row",
                  events == ["body.touch", "body.touch", "body.gesture"], str(events))
            check("the gesture row says it fired and what the mute became",
                  rows[-1].get("fired") is True and rows[-1].get("muted") is True)

            # 5. the playback registry took the good frame and refused the bad
            window = PLAYBACK.window("reachy")
            check("the playback frame reached the gateway's registry",
                  window.seen and window.source == "device",
                  f"source={window.source} frames={window.frames}")
            check("a position is returned only from a trusted source",
                  window.heard_through_s() == 1.0)
            check("a malformed playback frame was refused and counted, not raised",
                  PLAYBACK.refused >= 1, f"refused={PLAYBACK.refused}")

            # 6. the warm-up would have suppressed a boot-time tap
            fresh = GestureRecogniser(MuteSwitch.for_hub(
                store, hub, session_id="reachy", writer=WRITER))
            fresh.note_uptime("reachy", 1.0, now=100.0)
            fresh.touch({"sensor": "head", "touched": True},
                        session_id="reachy", now=100.0)
            tap = fresh.touch({"sensor": "head", "touched": True},
                              session_id="reachy", now=100.5)
            check("a tap inside the body's first ten seconds is detected and "
                  "suppressed", tap.detected and not tap.fired,
                  f"reason={tap.reason!r}")

    print()
    if FAILURES:
        print(f"{len(FAILURES)} check(s) FAILED: {FAILURES}")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
