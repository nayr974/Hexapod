"""Brief 894 (c): the brain starts `body` while the antennas are out.

THE FAULT. The Pi's daemon now runs with `--mockup-sim` (the antennas are out
while they are replaced), and its startup app launches `body` only on an
ANTENNA TOUCH, which cannot fire. So after every daemon start nothing starts
the robot's app; on 2026-12-07 it was started by hand with
`POST /api/apps/start-app/body`.

THE RULE (planning's ruling on 894 (c)). No env flag: the console's
`body.antennas_present` governs. While it is false this poll:

  * runs only while NO robot client is attached to this brain -- attached, a
    pass makes no call at all (the attached body is proof its app runs);
  * detects the daemon running (`GET /api/daemon/status`, `state ==
    "running"`) with no current app (`GET /api/apps/current-app-status` is
    the bare null);
  * makes ONE `POST /api/apps/start-app/body` per such state, with a ledger
    row. The state ends when a read sees the daemon not running, an app
    current, or a robot attached; the next no-app state gets one more call.

With the setting true a pass does nothing at all: not a read, not a row.

NO EXISTING WATCHER RUNS ON DETACH. The hub has no detach hook, and the only
daemon reader on a loop (the camera heal watcher) is built only under
`BRAIN_CAMERA_HEAL`, so it cannot carry a rule that holds whatever that switch
says. This is its own loop.

A TEST BRAIN NEVER ADDRESSES THE PI: with no injected `call` (the real daemon
route), `start()` builds no loop under a test run (`camera_heal.under_test`).
A test drives `check()` with a fake daemon behind `call`, which has
`console/danger.py:_call`'s signature.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import Any

log = logging.getLogger("brain.body.app_start")

WRITER = "brain.body.app_start"
EVENT = "event"
STARTED_EVENT = "body.app_started_by_brain"
#: 30 s: the no-app state it waits on arises once per daemon start (days
#: apart), so 30 s bounds how long the robot sits without `body` after one,
#: at the camera heal watcher's cadence against the same daemon; a pass is
#: two LAN GETs while detached and nothing while attached.
PERIOD_S = 30.0
DAEMON_STATUS = "/api/daemon/status"
APPS = "/api/apps"
APP = "body"


class BodyAppStarter:
    """One check per period; one `start-app/body` per running-with-no-app state."""

    def __init__(
        self,
        *,
        setting: Callable[[], bool],
        attached: Callable[[], int],
        ledger: Callable[[dict[str, Any]], Any] | None = None,
        call: Callable[..., tuple[int | None, Any]] | None = None,
        base: str | None = None,
        period_s: float = PERIOD_S,
        session_id: str = "",
    ) -> None:
        from ..console import danger  # local: the console package pulls fastapi

        self._setting = setting
        self._attached = attached
        self._ledger = ledger
        self._call = call if call is not None else danger._call
        self.base = (base or danger.daemon_base()).rstrip("/")
        self.period_s = max(1.0, float(period_s))
        self.session_id = session_id
        self._injected = call is not None
        #: True once this no-app state has had its one start call.
        self._fired = False
        self.starts = 0
        self.last: dict[str, Any] | None = None
        self._task: asyncio.Task | None = None

    def check(self) -> dict[str, Any] | None:
        """One pass. Returns the row when it posted, else None. Never raises."""
        try:
            if bool(self._setting()):
                return None
            if int(self._attached() or 0) > 0:
                self._fired = False  # attached: the app ran; that state ended
                return None
            code, status = self._call(self.base, DAEMON_STATUS, "GET")
            if code != 200 or not isinstance(status, dict) or status.get("state") != "running":
                self._fired = False
                return None
            code, current = self._call(self.base, f"{APPS}/current-app-status", "GET")
            if code != 200:
                return None
            if current is not None:
                self._fired = False
                return None
            if self._fired:
                return None
            self._fired = True
            code, answer = self._call(self.base, f"{APPS}/start-app/{APP}", "POST")
        except Exception:  # noqa: BLE001 -- a loop pass must not end the loop
            log.exception("body app start: the pass raised")
            return None
        self.starts += 1
        row = {
            EVENT: STARTED_EVENT,
            "session_id": self.session_id,
            "app": APP,
            "status": code,
            "answer": answer if isinstance(answer, (dict, list)) else str(answer)[:300],
            "why": "body.antennas_present is false: the daemon's startup app waits "
                   "on an antenna touch that cannot fire",
        }
        self.last = row
        log.warning("body app start: daemon running with no app, started %s (HTTP %s)",
                    APP, code)
        if self._ledger is not None:
            try:
                self._ledger(row)
            except Exception:  # noqa: BLE001
                log.exception("body app start: the ledger row was not written")
        return row

    def snapshot(self) -> dict[str, Any]:
        return {"starts": self.starts, "fired": self._fired,
                "period_s": self.period_s, "last": self.last}

    async def run(self) -> None:
        while True:
            await asyncio.to_thread(self.check)
            await asyncio.sleep(self.period_s)

    def start(self) -> None:
        if not self._injected:
            from . import camera_heal

            if camera_heal.under_test():
                log.info("body app start: under a test run, no loop on the real daemon")
                return
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(
                self.run(), name="body-app-start")

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task is None or task.done():
            return
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):  # noqa: BLE001
            pass


__all__ = ["BodyAppStarter", "PERIOD_S", "STARTED_EVENT", "WRITER"]
