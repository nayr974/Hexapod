"""The broadcast hub: one bounded queue per client, one pump, the overflow rule.

`docs/contracts/body-protocol-v1.md` 2.6 and `docs/rules/brain-core.md`
section 1. The rules this implements, each with the line that fixed it:

* One bounded queue per client and one pump task, so ordering within a
  connection is FIFO (invariant 6; `hub.py:41,60-65,137-143`).
* Robot queue 256 frames, web queue 512 (`hub.py:20-21`). Both are marked
  "re-derive" in the rules; they are carried at the measured values and named
  here so the re-derivation has one place to happen.
* Broadcast is fire-and-forget per client: "The hub NEVER awaits a slow
  robot" (`hub.py:4-6`).
* On a full robot queue the frame is dropped, the client's overflow latch is
  set **once per run**, and the engine aborts the active run with reason
  `robot-overflow` (`hub.py:114-134`, `engine.py:1385-1389`).
* A `run_state` frame is the exception: the hub evicts the oldest queued
  frames until it fits, "so the terminal always reaches the robot"
  (`hub.py:25-33,107,115-118`, H4).
* `broadcast_web` skips every client whose kind is not `"web"`, which is what
  keeps `inner_voice` and `iv_proposal` off `/robot` (`hub.py:85-96`,
  contract 4.13).
* `broadcast_robot` is its mirror for the robot clients and is the ONLY way to
  put a frame on a robot queue without arming the overflow abort above. Task 38
  Part E.4 added it for `gaze`, which is lossy by declaration (4.10.5) and must
  never be able to abort a run by backing up.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
from collections import deque
from collections.abc import Callable
from typing import Any

log = logging.getLogger(__name__)

Frame = dict[str, Any]

#: `hub.py:20`, verbatim rule, value marked re-derive.
ROBOT_QUEUE_MAX = 256
#: `hub.py:21`, "drop-OK".
WEB_QUEUE_MAX = 512

#: Pushed into a client's queue by `unregister`; the pump exits on it.
CLOSE = object()

OverflowHook = Callable[[str, str | None], None]


class HubClient:
    """One connected socket's queue, latch and identity."""

    __slots__ = ("id", "kind", "session_id", "queue", "maxsize", "overflowed", "dropped", "_wake")

    def __init__(self, session_id: str, kind: str, maxsize: int) -> None:
        # `hub.py:60-65`: id is the kind plus 8 hex.
        self.id = f"{kind}-{secrets.token_hex(4)}"
        self.kind = kind
        self.session_id = session_id
        self.maxsize = maxsize
        self.queue: deque[Any] = deque()
        #: H5: "so overflow fires exactly once PER RUN, not once per connection".
        self.overflowed = False
        self.dropped = 0
        self._wake = asyncio.Event()

    # deque + an Event rather than asyncio.Queue, because the terminal-frame
    # rule needs to evict from the *left* of a full queue, which asyncio.Queue
    # does not offer.
    def _notify(self) -> None:
        self._wake.set()

    def put(self, frame: Any, *, guaranteed: bool = False) -> bool:
        """Queue one frame. False when it was dropped for overflow."""
        if len(self.queue) >= self.maxsize:
            if not guaranteed:
                self.dropped += 1
                return False
            while len(self.queue) >= self.maxsize and self.queue:
                self.queue.popleft()
                self.dropped += 1
        self.queue.append(frame)
        self._notify()
        return True

    async def get(self) -> Any:
        while not self.queue:
            self._wake.clear()
            await self._wake.wait()
        return self.queue.popleft()


class Hub:
    """Every connected client of every session."""

    def __init__(
        self,
        *,
        on_robot_overflow: OverflowHook | None = None,
        robot_queue_max: int = ROBOT_QUEUE_MAX,
        web_queue_max: int = WEB_QUEUE_MAX,
    ) -> None:
        self._clients: dict[str, list[HubClient]] = {}
        self.on_robot_overflow = on_robot_overflow
        self.robot_queue_max = robot_queue_max
        self.web_queue_max = web_queue_max
        #: Set by the engine at the start of each run so the latch resets
        #: (`hub.py:129-134`, `engine.py:809`).
        self.active_run_id: dict[str, str | None] = {}

    def register(self, session_id: str, kind: str = "robot") -> HubClient:
        maxsize = self.robot_queue_max if kind == "robot" else self.web_queue_max
        client = HubClient(session_id, kind, maxsize)
        self._clients.setdefault(session_id, []).append(client)
        return client

    def unregister(self, client: HubClient) -> None:
        """Drop the client and push the close sentinel so its pump ends."""
        clients = self._clients.get(client.session_id, [])
        if client in clients:
            clients.remove(client)
        if not clients:
            self._clients.pop(client.session_id, None)
        client.put(CLOSE, guaranteed=True)

    def clients(self, session_id: str) -> tuple[HubClient, ...]:
        return tuple(self._clients.get(session_id, ()))

    def reset_overflow(self, session_id: str, run_id: str | None = None) -> None:
        """Clear the per-run latch. Called at the start of each run."""
        self.active_run_id[session_id] = run_id
        for client in self.clients(session_id):
            client.overflowed = False

    def broadcast(self, session_id: str, frame: Frame) -> None:
        """Deliver to every client of the session; never awaits (`hub.py:98-127`)."""
        terminal = frame.get("type") == "run_state"
        run_id = frame.get("run_id")
        if frame.get("type") == "user_message_ack" and run_id:
            self.reset_overflow(session_id, str(run_id))
        for client in self.clients(session_id):
            if client.put(frame, guaranteed=terminal):
                continue
            if client.kind != "robot":
                continue  # web overflow is drop-and-count (`hub.py:119`)
            if client.overflowed:
                continue
            client.overflowed = True
            log.warning(
                "robot client %s overflowed at %d frames; aborting the run",
                client.id,
                client.maxsize,
            )
            if self.on_robot_overflow is not None:
                self.on_robot_overflow(session_id, self.active_run_id.get(session_id))

    def broadcast_robot(self, session_id: str, frame: Frame) -> tuple[int, int]:
        """Robot clients only, LOSSY, and no run is ever aborted for a drop.

        Task 38 Part E.4, for the `gaze` relay. `broadcast_web`'s shape with
        the other `kind`, and the difference from `broadcast` is the whole
        reason it exists: `broadcast` sets the client's overflow latch on a
        full robot queue and calls `on_robot_overflow`, which **aborts the
        active run** (`engine.py:1385-1389`). That is right for a turn's
        frames, where a dropped `assistant_delta` is a reply the person never
        hears. It is wrong for `gaze`, which contract 4.10.5 declares lossy --
        "no frame, no change", invariant 18 -- and where a backlogged socket
        would otherwise abort Ryan's reply because the head missed a target.

        Returns `(queued, dropped)` so the caller can count both. A caller
        that ignores the pair still cannot abort anything, which is the
        property this method is for.
        """
        queued = dropped = 0
        for client in self.clients(session_id):
            if client.kind != "robot":
                continue
            if client.put(frame):
                queued += 1
            else:
                dropped += 1
        return queued, dropped

    def broadcast_web(self, session_id: str, frame: Frame) -> None:
        """Web clients only. `inner_voice` and `iv_proposal` ride this and
        therefore never reach `/robot` (contract 4.13)."""
        for client in self.clients(session_id):
            if client.kind == "web":
                client.put(frame)


async def pump(client: HubClient, send: Callable[[Frame], Any]) -> None:
    """Drain one client's queue to its socket, in FIFO order (`hub.py:137-143`)."""
    while True:
        frame = await client.get()
        if frame is CLOSE:
            return
        try:
            await send(frame)
        except Exception:
            log.debug("pump for %s stopped: send failed", client.id, exc_info=True)
            return
