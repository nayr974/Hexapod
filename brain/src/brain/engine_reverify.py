"""426: `engine_verification` re-verifies after an engine start.

**THE FAULT (424).** `/health.engine_verification` described the engine
start BEFORE the bench: `_verify_engine_boot` ran once, from the brain's own
boot, so a 12-minute window that stopped and started the container left the
brain reporting a boot it was no longer talking to until the brain itself was
restarted. `BootProbes` re-attempts only a verdict that is `unavailable` or
`pending`; a `verified` one was never asked again.

**THE KEY.** The verdict is keyed to the container's running identity, `Id`
and `StartedAt` from `docker inspect` -- the key `KeptBoot` already compares,
read by `engine_boot.read_key` (one inspect, never a log read, never `exec`).
Docker restarting the container changes `StartedAt`; a recreate changes `Id`.

**THE TWO TRIGGERS.** (1) The first successful Tier A request after a
connection failure: the gateway reports each request's transport outcome to
`note_transport`, a failure arms it and the next success spawns ONE check in a
task of its own, so the request that succeeded never waits on docker. (2) A
periodic check, `run`'s loop, never more often than every
`REVERIFY_MIN_INTERVAL_S`: the gate is measured from the LAST CHECK OF EITHER
KIND, so a reconnect check also defers the next periodic one.

**ONE ROW PER RE-VERIFICATION, NEVER ONE PER CHECK.** A check whose key equals
the verified one does nothing but count itself. A different key runs
`_verify_engine_boot`, which writes its one `engine_boot_verified` row as it
always has, carrying `reverify_trigger`.

**WHAT IT DOES NOT DO.** Nothing here stops or starts the container, or reads
its log outside `_verify_engine_boot`. It acts only on a `verified` verdict:
an `unavailable` or `pending` one is `BootProbes`' (whose own `_restarted`
re-arms a settled give-up on the same key), so the two never race.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

log = logging.getLogger("brain.engine_reverify")

#: The bound the brief sets: a periodic check no more often than this.
REVERIFY_MIN_INTERVAL_S = 60.0

#: The engine container is Tier A's (`BRAIN_ENGINE_CONTAINER`, `qwen38-flash`).
ENGINE_TIER = "a"

TRIGGER_RECONNECT = "reconnect"
TRIGGER_PERIODIC = "periodic"


class EngineReverify:
    """Re-run `_verify_engine_boot` when the running engine's key changes."""

    def __init__(self, brain: Any, *, min_interval_s: float = REVERIFY_MIN_INTERVAL_S,
                 tier: str = ENGINE_TIER, clock: Any = None) -> None:
        self.brain = brain
        self.min_interval_s = max(REVERIFY_MIN_INTERVAL_S, float(min_interval_s))
        self.tier = tier
        self.clock = clock or time.monotonic
        #: Re-verifications since the brain's boot: `/health.engine_verification
        #: .reverified`. Checks that found the same key are `checks`, not this.
        self.reverified = 0
        self.checks = 0
        self.errors = 0
        self._last_check: float | None = None
        self._failed = False
        self._check_task: asyncio.Task[bool] | None = None
        self._task: asyncio.Task[None] | None = None

    # -- trigger (1): the gateway's transport outcome ----------------------

    def note_transport(self, tier: str, ok: bool) -> None:
        """Called by `ModelGateway` once per request, synchronously and on its
        own path: so it only sets a flag or spawns a task, and never raises."""
        if tier != self.tier:
            return
        if not ok:
            self._failed = True
            return
        if not self._failed:
            return
        self._failed = False
        if self.pending() is not None:
            return
        try:
            self._check_task = asyncio.get_running_loop().create_task(
                self.check(TRIGGER_RECONNECT), name="engine-reverify")
        except RuntimeError:  # no running loop: a gateway outside the brain
            self._failed = True

    def pending(self) -> asyncio.Task[bool] | None:
        task = self._check_task
        return task if task is not None and not task.done() else None

    # -- the check ---------------------------------------------------------

    async def check(self, trigger: str) -> bool:
        """One `docker inspect`; a re-verification only on a different key.
        True when it re-verified. Never raises."""
        at = float(self.clock())
        if (trigger == TRIGGER_PERIODIC and self._last_check is not None
                and at - self._last_check < self.min_interval_s):
            return False
        brain = self.brain
        verdict = getattr(brain, "engine_verification", None) or {}
        if verdict.get("status") != "verified" or not verdict.get("container_id"):
            return False
        boot_task = getattr(brain, "_engine_verify_task", None)
        if boot_task is not None and not boot_task.done():
            return False
        self._last_check = at
        self.checks += 1
        try:
            key = await brain._engine_boot_key()
        except Exception:  # noqa: BLE001 - an unreadable key is not a restart
            self.errors += 1
            return False
        verified = (verdict.get("container_id"), verdict.get("started_at"))
        if key is None or tuple(key) == verified:
            return False
        log.info("engine verification: the engine's key changed (StartedAt %s "
                 "-> %s, on %s); re-verifying", verified[1], key[1], trigger)
        try:
            await brain._verify_engine_boot(trigger=trigger)
        except Exception:  # noqa: BLE001 - an instrument never stops the brain
            self.errors += 1
            log.warning("engine verification: the re-verification raised",
                        exc_info=True)
            return False
        self.reverified += 1
        return True

    # -- trigger (2): the periodic loop ------------------------------------

    async def run(self) -> None:
        """Check every `min_interval_s`. Cancellation is the only way out."""
        while True:
            await asyncio.sleep(self.min_interval_s)
            try:
                await self.check(TRIGGER_PERIODIC)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - `check` already swallows
                self.errors += 1

    def start(self) -> asyncio.Task[None]:
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(
                self.run(), name="engine-reverify-periodic")
        return self._task

    async def stop(self) -> None:
        for task in (self._task, self._check_task):
            if task is None or task.done():
                continue
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
        self._task = self._check_task = None
