"""Brief 894 (c): the brain starts `body` while the antennas are out.

THE FAULT. The Pi's daemon now runs with `--mockup-sim` (the antennas are out
while they are replaced), and its startup app launches `body` only on an
ANTENNA TOUCH, which cannot fire. So after every daemon start nothing starts
the robot's app; on 2026-12-07 it was started by hand with
`POST /api/apps/start-app/body`.

THE RULE. While the console's `body.antennas_present` is false, this starts
`body` by that same documented route when all three hold:

  * the daemon is running (`GET /api/daemon/status`, `state == "running"`);
  * no app is current (`GET /api/apps/current-app-status` is the bare null);
  * no robot client is attached to this brain.

ONCE PER DAEMON START, with one ledger row each time it posts. With the
setting true this does nothing at all: not a read, not a row.

THE DAEMON-START IDENTITY. The recorded `daemon/status` body
(`{"type": "daemon_status", ..., "version": ...}`, results 10) names no start
time or pid. So the identity is the first of `DAEMON_START_KEYS` the status
carries, and when it carries none, a DOWN-TO-RUNNING EDGE seen by this loop: a
read that is unreachable or not running, followed by one that is running, is
a new daemon start. The first running read after a brain start is a start
too, so a brain restart may start `body` once more -- harmless, because the
three conditions above still have to hold. Every row says which identity it
used.

THE CADENCE. The only daemon reader on a loop today is the camera heal watcher
(`WATCH_PERIOD_S`, 30 s), and it is built only under `BRAIN_CAMERA_HEAL`, so it
cannot carry a rule that must hold whatever that switch says. This is its own
loop at the same 30 s, built under `BRAIN_BODY_APP_START`. Every call goes
through an injected `call` with `console/danger.py:_call`'s signature, so a
test drives a fake daemon and never the Pi.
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
#: The camera heal watcher's period, the brain's existing daemon cadence.
PERIOD_S = 30.0
DAEMON_STATUS = "/api/daemon/status"
APPS = "/api/apps"
APP = "body"
#: Fields a daemon status might carry that name its start. None is recorded.
DAEMON_START_KEYS = ("start_time", "started_at", "pid")


class BodyAppStarter:
    """One check per period; posts `start-app/body` at most once a daemon start."""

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
        #: The daemon-start identity `body` was last started for.
        self._started_for: str | None = None
        #: The down-to-running edge: True after a read that was not running.
        self._was_down = False
        self._epoch = 0
        self.starts = 0
        self.last: dict[str, Any] | None = None
        self._task: asyncio.Task | None = None

    def _identity(self, status: dict[str, Any]) -> str:
        for key in DAEMON_START_KEYS:
            value = status.get(key)
            if value is not None:
                return f"{key}={value}"
        if self._was_down:
            self._epoch += 1
            self._was_down = False
        return f"edge#{self._epoch}"

    def check(self) -> dict[str, Any] | None:
        """One pass. Returns the row when it posted, else None. Never raises."""
        try:
            if bool(self._setting()):
                return None
            code, status = self._call(self.base, DAEMON_STATUS, "GET")
            if code != 200 or not isinstance(status, dict) or status.get("state") != "running":
                self._was_down = True
                return None
            identity = self._identity(status)
            if identity == self._started_for:
                return None
            if int(self._attached() or 0) > 0:
                return None
            code, current = self._call(self.base, f"{APPS}/current-app-status", "GET")
            if code != 200 or current is not None:
                return None
            self._started_for = identity
            code, answer = self._call(self.base, f"{APPS}/start-app/{APP}", "POST")
        except Exception:  # noqa: BLE001 -- a loop pass must not end the loop
            log.exception("body app start: the pass raised")
            return None
        self.starts += 1
        row = {
            EVENT: STARTED_EVENT,
            "session_id": self.session_id,
            "app": APP,
            "daemon_start": identity,
            "status": code,
            "answer": answer if isinstance(answer, (dict, list)) else str(answer)[:300],
            "why": "body.antennas_present is false: the daemon's startup app waits "
                   "on an antenna touch that cannot fire",
        }
        self.last = row
        log.warning("body app start: started %s for daemon start %s (HTTP %s)",
                    APP, identity, code)
        if self._ledger is not None:
            try:
                self._ledger(row)
            except Exception:  # noqa: BLE001
                log.exception("body app start: the ledger row was not written")
        return row

    def snapshot(self) -> dict[str, Any]:
        return {"starts": self.starts, "started_for": self._started_for,
                "period_s": self.period_s, "last": self.last}

    async def run(self) -> None:
        while True:
            await asyncio.to_thread(self.check)
            await asyncio.sleep(self.period_s)

    def start(self) -> None:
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


__all__ = ["BodyAppStarter", "DAEMON_START_KEYS", "PERIOD_S", "STARTED_EVENT", "WRITER"]
