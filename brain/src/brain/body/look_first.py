"""BRIEF 668: the close look taken before a thing seen is asked about.

`mind/sighting.py` holds the ground, the gate and what a look does to an item;
this is the ACT, and it is the body's looking: at an opening where the head
would otherwise look around (the gaze policy minting a new idle goal --
`GazePolicyDriver._explore_step`, the one idle chooser of a bearing, which
serves 640's explore, `Away` and the look aside), the scene item whose want
clears the looks' pressure (`sighting.next_look`) is looked at by 651's route:
the `camera` tool's own executor with the item's `thing` as its `target`
(gaze held, the head settled, the main camera's frame) and `detail` set, so
the main model (`camera_detail_tier`, Tier A) reads the frame with the item's
own question beside it. Never proposed by the inner voice: its want only made
the item exist.

NEVER DURING HIS TURN OR ITS OWN REPLY: an opening while either is live is
passed (`busy`). HIS VOICE CANCELS IT (decision 216): the camera's own onset
watch releases the hold and calls the describe off, and an aborted look
changes nothing on the item. A refused target (perception no longer places
the thing) or a failed frame is no look either. The frame is kept or dropped
exactly as the camera tool does; nothing here stores it.

One look at a time; no counter and no timer -- the pressure in `sighting`
is what paces it.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

log = logging.getLogger(__name__)

#: The camera result's reason for a look his voice called off
#: (`tools.camera.REASON_ABORTED_VOICE`, matched by substring as the ledger is).
ABORTED = "aborted_for_voice"


def _aborted(result: Mapping[str, Any]) -> bool:
    return result.get(ABORTED) is True


class LookFirst:
    """The close looks, bound to the store and the camera's executor.

    `camera` is a coroutine function of the tool's arguments (the executor
    with its context bound); `busy` says his turn or the robot's reply is
    live. `wall` is the clock seam the tests drive.
    """

    def __init__(self, store: Any, *, camera: Callable[[Mapping[str, Any]], Awaitable[Any]],
                 busy: Callable[[], bool] = lambda: False,
                 wall: Callable[[], float] = time.time,
                 loop: asyncio.AbstractEventLoop | None = None) -> None:
        self.store = store
        self.camera = camera
        self.busy = busy
        self.wall = wall
        self.loop = loop
        self._task: asyncio.Future[Any] | None = None
        self.counts: dict[str, int] = {"openings": 0, "looks": 0, "busy": 0,
                                       "none": 0, "cancelled": 0, "failed": 0,
                                       "unread": 0}
        self.last: dict[str, Any] | None = None

    # ---- the opening -------------------------------------------------

    def opening(self, at: float | None = None) -> bool:
        """The gaze policy's seam: an idle goal is being chosen. Schedules one
        look when none is in flight; never blocks, never reads the store."""
        self.counts["openings"] += 1
        if self._task is not None and not self._task.done():
            return False
        try:
            loop = self.loop or asyncio.get_running_loop()
        except RuntimeError:
            return False
        try:
            if loop.is_running() and _on(loop):
                self._task = loop.create_task(self.look_once())
            else:
                self._task = asyncio.run_coroutine_threadsafe(self.look_once(), loop)
        except Exception:  # noqa: BLE001 - an opening is never worth the head
            log.warning("look first: the look could not be scheduled", exc_info=True)
            return False
        return True

    # ---- one look ----------------------------------------------------

    async def look_once(self) -> dict[str, Any]:
        from mind import agenda, residents, sighting

        if not sighting.enabled():
            return self._done({"skipped": "off"})
        now = self.wall()
        if self.busy():
            self.counts["busy"] += 1
            return self._done({"skipped": "busy"})
        state = await asyncio.to_thread(agenda.load, self.store, now=now)
        pick = sighting.next_look(state, now=now)
        if pick is None or not pick.get("thing"):
            self.counts["none"] += 1
            return self._done({"skipped": "none"})
        question = await asyncio.to_thread(residents.note_for_key, self.store,
                                           str(pick.get("key") or ""))
        if self.busy():
            self.counts["busy"] += 1
            return self._done({"skipped": "busy"})
        try:
            result = await self.camera({
                "target": pick["thing"], "detail": True,
                "question": sighting.look_question(pick["thing"], question)})
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - a failed look is no look
            log.warning("look first: the camera raised", exc_info=True)
            result = {"ok": False, "error": "raised"}
        result = result if isinstance(result, Mapping) else {}
        if _aborted(result):
            self.counts["cancelled"] += 1
            return self._done({"skipped": "voice", "key": pick["key"]})
        if not result.get("ok"):
            self.counts["failed"] += 1
            return self._done({"skipped": "failed", "key": pick["key"],
                               "error": str(result.get("error") or "")[:200]})
        got = sighting.read_answer(str(result.get("description") or ""))
        if got is None:
            self.counts["unread"] += 1
            return self._done({"skipped": "unread", "key": pick["key"]})
        outcome, seen = got
        self.counts["looks"] += 1
        done = await asyncio.to_thread(sighting.record_look, self.store, pick, outcome,
                                       seen, now=self.wall())
        log.info("look first: looked at %r for %s: %s", pick["thing"], pick["key"], outcome)
        return self._done({"looked": outcome, **done})

    def _done(self, out: dict[str, Any]) -> dict[str, Any]:
        self.last = out
        return out

    def describe(self) -> dict[str, Any]:
        return {"counts": dict(self.counts), "last": self.last,
                "in_flight": self._task is not None and not self._task.done()}


def _on(loop: asyncio.AbstractEventLoop) -> bool:
    try:
        return asyncio.get_running_loop() is loop
    except RuntimeError:
        return False


def camera_executor(tools_config: Any, gateway: Any, close_look: Any, *,
                    transport: Any = None, timeout_s: float | None = None) -> Any:
    """The camera tool's OWN executor bound to a context of its own (no turn,
    its own run id), as `inner_life.camera_describe` binds it. One route."""
    import types

    from ..tools import camera

    (tool,) = camera.build(tools_config, transport=transport, close_look=close_look)
    ctx = types.SimpleNamespace(gateway=gateway, run_id="look-first", session_id="",
                                timeout_s=float(timeout_s or tool.timeout_s))

    async def look(arguments: Mapping[str, Any]) -> dict[str, Any]:
        return await tool.executor(dict(arguments), ctx)

    return look


__all__ = ["ABORTED", "LookFirst", "camera_executor"]
