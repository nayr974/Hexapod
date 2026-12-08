"""The connection pool's slots, per tier: bounded, preemptible for his turn,
counted for `/health`.

THE FAULT (2026-12-03 22:21:48Z-23:43Z, gx10-1). For 80 minutes the brain sent
no Tier A chat request: all eight connections of the tier's `httpx` pool were
held by streams nothing was reading, and a turn's wait for a free connection
was bounded only by its deadline, which a turn does not have (`deadline_s
None`). 29 runs ended on "no provider event in 120 s", nine of them his voice
turns, and every prefix warm failed on the pool.

So every call the gateway makes takes a SLOT here before it touches the pool,
and gives it back when its response is closed:

* the robot's own calls (a pass, a warm, a summary, a speculation nobody has
  adopted) wait at most `POOL_ACQUIRE_S` and then fail LOUDLY, with the count
  of slots held and by whom, as `PoolExhausted` -- a `TierUnavailable`, which
  every caller already handles -- never a silence;
* HIS turn (a voice or web turn, `HIS_TURN_TAG` on the request) does not wait:
  the oldest slot that is not his is taken from its holder at once (its
  response is closed, and the holder reads `PoolPreempted`); when every slot
  is his, or nothing comes free within `HIS_POOL_WAIT_S`, the tier gets a
  FRESH client, his request goes out on it, and the old client is closed
  behind it.

The slot count is the pool's own size (`POOL_MAX_CONNECTIONS`, also given to
`httpx.Limits`), so a call holding a slot always finds a connection, and the
`pool=` timeout `httpx` is given is only the backstop for a connection that
is still being handed back.

BRIEF 891, THE SECOND FAULT (2026-12-06 02:42-03:29Z, gx10-1). For 47 minutes
every Tier B call failed with `httpx.PoolTimeout` at 3 s while the engine sat
idle, every slot here free. httpcore 1.0.9 closes a cancelled request's
response in its `except` (shielded only against anyio's own cancel scopes);
a SECOND `Task.cancel` that lands while that close is awaiting leaves the
connection `ACTIVE` in the pool with no request on it, for ever. His turn
cancels a call twice a tick or two apart (the abort cancels the request; the
consumer's own cancellation reaches the same request through its awaiter),
and eight of those were the whole pool. So:

* a request task is cancelled at most ONCE (`cancel_once`), and is awaited
  through `guarded`, so the awaiter's own cancellation reaches it only as
  that one cancel and waits for its close to finish; a streamed response is
  closed on its own task (`closed`), which no cancel reaches;
* and a connection no request holds is closed before the next call takes a
  slot (`Pool.reap`), whatever path left it: no timer, the call is the event.
`Pool.health` carries the slots and httpx's own counts (connections in use
and idle, requests waiting, connections reaped), so a wedge reads as one.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Mapping
from typing import Any

import httpx

log = logging.getLogger("brain.gateway")

__all__ = [
    "HIS_POOL_WAIT_S",
    "HIS_TURN_TAG",
    "POOL_ACQUIRE_S",
    "POOL_MAX_CONNECTIONS",
    "Lease",
    "Pool",
    "cancel_once",
    "closed",
    "guarded",
    "is_his",
]

#: The connections one tier's client holds, and the slots this module hands
#: out. Eight since task 08 (`max_connections=8`); the number is unchanged.
POOL_MAX_CONNECTIONS = 8
#: How long one of the robot's own calls waits for a slot before it fails
#: loudly. A few seconds: a healthy pool frees a slot in milliseconds, and the
#: fault this bounds waited eighty minutes.
POOL_ACQUIRE_S = 3.0
#: How long his turn waits for the slot it took from a robot's call to be
#: handed back, or for any slot when every holder is his, before the tier gets
#: a fresh client.
HIS_POOL_WAIT_S = 1.5
#: The request tag that says a turn is HIS (a person on `voice` or `web`). Set
#: by `RunEngine` on his runs' requests; an adopted speculation is re-tagged
#: by the adoption, so the tag is read live, never cached.
HIS_TURN_TAG = "his_turn"


def is_his(req: Any) -> bool:
    """A priority-0 request carrying `HIS_TURN_TAG`."""
    try:
        tags: Mapping[str, Any] = req.tags or {}
        return int(req.priority) == 0 and str(tags.get(HIS_TURN_TAG) or "") == "1"
    except Exception:  # noqa: BLE001 - a request double without tags is not his
        return False


def cancel_once(fut: asyncio.Future[Any] | None) -> None:
    """BRIEF 891: cancel `fut` unless it is done or a cancel is already on
    its way to it (`Task.cancelling`). A second cancel landing inside
    httpcore's close of the first is what leaks a connection."""
    if fut is None or fut.done():
        return
    cancelling = getattr(fut, "cancelling", None)
    if callable(cancelling) and cancelling():
        return
    fut.cancel()


async def guarded(task: asyncio.Future[Any]) -> Any:
    """BRIEF 891: await a request task so that nothing but ONE cancel ever
    reaches it. The awaiter's own cancellation (its deadline, its consumer,
    his turn) becomes `cancel_once(task)`, and the awaiter then waits for the
    task's close to finish -- a further cancel of the awaiter is held until
    it has -- before it raises what it was raising."""
    task.add_done_callback(_retrieve)
    try:
        return await asyncio.shield(task)
    except BaseException:
        cancel_once(task)
        while not task.done():
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.wait({task})
        raise


async def closed(aw: Any) -> Any:
    """BRIEF 891: run a response's close to its end on its own task. A close
    is never cancelled: a cancel of the caller that lands while it awaits is
    held until it is done, and raised then. (httpcore's close interrupted by
    a cancel leaves the connection `ACTIVE` with its request still queued.)"""
    task = asyncio.ensure_future(aw)
    cancelled = False
    while not task.done():
        try:
            await asyncio.wait({task})
        except asyncio.CancelledError:
            cancelled = True
    if cancelled:
        raise asyncio.CancelledError
    return task.result()


def _retrieve(task: asyncio.Future[Any]) -> None:
    """Read a request task's end, so one nobody awaits any more does not log
    `Task exception was never retrieved`."""
    if not task.cancelled():
        task.exception()


def _core(client: httpx.AsyncClient) -> Any:
    """httpcore's pool behind `client` (httpx 0.28.1 / httpcore 1.0.9), or
    None for a client on another transport (a test's `MockTransport`)."""
    core = getattr(getattr(client, "_transport", None), "_pool", None)
    if core is None or not hasattr(core, "_connections") or not hasattr(core, "_requests"):
        return None
    return core


def _orphans(core: Any) -> list[Any]:
    """Connections in use that no request in the pool holds: a cancelled
    request's, left `ACTIVE` (BRIEF 891). A connection still being closed by
    its request is held by it until the close is done, so it is not here."""
    held = {id(r.connection) for r in list(core._requests) if r.connection is not None}
    return [c for c in list(core._connections)
            if not c.is_idle() and not c.is_closed() and id(c) not in held]


class Lease:
    """One slot, held by one call from before it is sent until its response
    is closed."""

    __slots__ = ("seq", "req", "consumer", "t0", "resp", "send", "preempted", "pool",
                 "_closing")

    def __init__(self, pool: Pool, seq: int, req: Any) -> None:
        self.pool = pool
        self.seq = seq
        self.req = req
        self.consumer = str((getattr(req, "tags", None) or {}).get("consumer") or "call")
        self.t0 = time.monotonic()
        #: The open streamed response, or the pending one-shot send: what
        #: `stop` closes.
        self.resp: httpx.Response | None = None
        self.send: asyncio.Future[Any] | None = None
        #: Set when his turn took this slot; the holder raises `PoolPreempted`.
        self.preempted = False
        self._closing: asyncio.Future[Any] | None = None

    @property
    def his(self) -> bool:
        return is_his(self.req)

    @property
    def stoppable(self) -> bool:
        return self.resp is not None or (self.send is not None and not self.send.done())

    def stop(self) -> None:
        """Close what this slot holds, from outside the call that holds it.
        The slot is handed back when the close is done. Never raises."""
        self.preempted = True
        send = self.send
        if send is not None and not send.done():
            cancel_once(send)
            self.pool.release(self)
            return
        resp = self.resp
        if resp is None:
            return

        async def close() -> None:
            try:
                with contextlib.suppress(Exception):
                    await resp.aclose()
            finally:
                self.pool.release(self)

        self._closing = asyncio.ensure_future(close())


class Pool:
    """One tier's client and its slots."""

    def __init__(self, tier: str, client: httpx.AsyncClient,
                 size: int = POOL_MAX_CONNECTIONS) -> None:
        self.tier = tier
        self.client = client
        self.size = size
        self.leases: dict[int, Lease] = {}
        self._seq = 0
        #: One future per waiter, made on the waiter's own loop, so a gateway
        #: a test drives from two loops never waits on the other's.
        self._waiters: list[asyncio.Future[None]] = []
        #: BRIEF 891: connections closed by `reap`, process-lifetime.
        self.reaped = 0

    @property
    def in_use(self) -> int:
        return len(self.leases)

    @property
    def full(self) -> bool:
        return self.in_use >= self.size

    def take(self, req: Any) -> Lease:
        self._seq += 1
        lease = Lease(self, self._seq, req)
        self.leases[lease.seq] = lease
        return lease

    def release(self, lease: Lease) -> None:
        """Idempotent: a slot given back twice is given back once."""
        if self.leases.pop(lease.seq, None) is not None:
            waiters, self._waiters = self._waiters, []
            for waiter in waiters:
                if not waiter.done():
                    waiter.set_result(None)

    async def wait_free(self, timeout_s: float) -> bool:
        """True once a slot is free, False when `timeout_s` passes first."""
        deadline = time.monotonic() + timeout_s
        while self.full:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            waiter = asyncio.get_running_loop().create_future()
            self._waiters.append(waiter)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(waiter, remaining)
        return True

    def oldest_not_his(self) -> Lease | None:
        """The slot his turn takes: the oldest held by a call that is not his
        and has something to close."""
        for seq in sorted(self.leases):
            lease = self.leases[seq]
            if not lease.preempted and not lease.his and lease.stoppable:
                return lease
        return None

    def holders(self) -> str:
        """`consumer:age_s` per held slot, oldest first, for the loud line."""
        now = time.monotonic()
        return ", ".join(
            f"{x.consumer}{'(his)' if x.his else ''}:{now - x.t0:.0f}s"
            for x in sorted(self.leases.values(), key=lambda x: x.seq))

    async def reap(self) -> int:
        """BRIEF 891: close every connection no request holds, before a call
        takes a slot. Loud when it finds one; never raises. The count."""
        core = _core(self.client)
        if core is None:
            return 0
        try:
            orphans = _orphans(core)
        except Exception:  # noqa: BLE001 - a pool that cannot be read is left
            return 0
        if not orphans:
            return 0
        log.warning("gateway: tier %s: %d connection(s) in use with no request on them "
                    "(a cancelled call's); closed before the next call", self.tier,
                    len(orphans))
        for conn in orphans:
            with contextlib.suppress(Exception):
                await conn.aclose()
        self.reaped += len(orphans)
        return len(orphans)

    def health(self) -> dict[str, int]:
        """`/health.gateway.pool` (Tier A) and `pool_b`: the slots held and
        their size, and BRIEF 891's httpx counts -- connections in use and
        idle, requests waiting (on a slot or on a connection), and the
        connections `reap` closed."""
        conn_in_use = conn_idle = queued = 0
        core = _core(self.client)
        if core is not None:
            with contextlib.suppress(Exception):
                for conn in list(core._connections):
                    if conn.is_closed():
                        continue
                    if conn.is_idle():
                        conn_idle += 1
                    else:
                        conn_in_use += 1
                queued = sum(1 for r in list(core._requests) if r.connection is None)
        waiting = queued + sum(1 for w in self._waiters if not w.done())
        return {"in_use": self.in_use, "max": self.size, "conn_in_use": conn_in_use,
                "conn_idle": conn_idle, "waiting": waiting, "reaped": self.reaped}
