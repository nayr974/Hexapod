"""TASK 131 B1: the scene's feed, and the four things the design got wrong.

The feed is one hook and a queue, and every test here exists because the
obvious implementation of that line is broken in a way no casual test sees:

  * registered without `tables=`, it fires on every ledger append;
  * `room_now` is a KEY on `state`, not a table;
  * the hook gets `(table, key)` and never the row;
  * and it fires IN A WORKER THREAD whenever the memory tool remembers a fact,
    where `asyncio.Queue.put_nowait` is not threadsafe.

The last one is driven from a real `asyncio.to_thread` writing through the real
store, not asserted by reading the code, because that is the only version of
the test that would have failed against the original design.
"""

from __future__ import annotations

import asyncio
import threading
import time

import pytest
from brain.row_keys import ROOM_STATE_KEY
from brain.social import scene as scene_mod
from brain.store import Store

WRITER = "perception.room"


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def _room_row(n: int = 1) -> dict:
    """A `room_now` payload in the shape perception writes it."""
    return {"json": {"ts": "2026-10-02T06:00:00.000Z", "n_present": n,
                     "people": 0, "unknowns": n, "roster": [], "events": []}}


# --------------------------------------------------------------- registration


def test_the_hook_is_registered_on_state_only_and_a_ledger_append_does_not_fire_it(store):
    """**PLANNING'S ADDITION, and the must-fail is against `tables=None`.**

    Registered the way the design's line read -- `register_view_hook("room_now",
    hook)` with no `tables` -- the hook fires on EVERY write in the process,
    including every ledger append, thousands a day. This drives a ledger append
    and asserts the hook did not fire at all: not that it skipped the key, that
    the store never called it.
    """
    feed = scene_mod.SceneFeed()
    calls: list[tuple[str, str | None]] = []
    original = feed.hook

    def counting(table, key):            # wraps the real hook, counts the CALL
        calls.append((table, key))
        return original(table, key)

    feed.hook = counting                 # type: ignore[method-assign]
    scene_mod.register(store, feed)

    store.append("ledger", {"source": "perception", "json": {"event": "tick_summary"}},
                 writer=WRITER)
    assert calls == [], f"a ledger append fired the hook: {calls}"

    store.set("state", ROOM_STATE_KEY, _room_row(), writer=WRITER)
    assert calls == [("state", ROOM_STATE_KEY)], calls


def test_a_state_write_to_another_key_is_skipped_not_enqueued(store):
    """The table filter admits every `state` write -- the mute, the mood, the
    curiosities -- so the KEY comparison is what makes this the room's feed.
    Counted both ways so a census of `skipped` says the filter is working."""
    feed = scene_mod.SceneFeed()
    scene_mod.register(store, feed)

    store.set("state", "mute", {"json": True}, writer="brain.console")
    assert (feed.notified, feed.skipped) == (0, 1)

    store.set("state", ROOM_STATE_KEY, _room_row(), writer=WRITER)
    assert (feed.notified, feed.skipped) == (1, 1)


# ------------------------------------------------------- the enqueue's contract


def test_the_hook_enqueues_a_NOTIFICATION_and_never_the_row(store):
    """`_fire_view_hooks` calls `hook(table, key)`, so the row is not available
    to the hook and must not be invented. The drainer reads the store."""
    async def run():
        feed = scene_mod.SceneFeed()
        feed.bind_loop(asyncio.get_running_loop())
        scene_mod.register(store, feed)
        store.set("state", ROOM_STATE_KEY, _room_row(3), writer=WRITER)
        await asyncio.sleep(0)                      # let call_soon run
        item = feed.queue.get_nowait()
        assert item == ("state", ROOM_STATE_KEY)
        #: and the row is still readable from the store by the drainer
        assert store.get("state", ROOM_STATE_KEY)["json"]["n_present"] == 3
    asyncio.run(run())


def test_the_hook_does_not_compute_and_is_fast_under_a_SLOW_CONSUMER(store):
    """**The hook runs synchronously inside `Store.set`, on the loop for
    perception's writes**, so work there delays every brain task and
    perception's next write. Driven with nothing draining at all: the writes
    must not slow down as the queue grows.
    """
    async def run():
        feed = scene_mod.SceneFeed()
        feed.bind_loop(asyncio.get_running_loop())
        scene_mod.register(store, feed)
        t0 = time.perf_counter()
        for i in range(200):                        # nobody drains
            store.set("state", ROOM_STATE_KEY, _room_row(i), writer=WRITER)
        await asyncio.sleep(0)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        assert feed.queue.qsize() == 200, feed.describe()
        #: the whole point: 200 writes with a 200-deep backlog stay quick. The
        #: bound is loose because this asserts "it does not compute", not a
        #: latency figure -- the figure is the landing's measure.
        #: 313 KEPT IT, and the docstring above already gives the reason --
        #: it asserts "it does not compute", not a latency. Measured on gx10-2
        #: 2026-10-30: 2.5 ms quiet, 10.4 ms under 24 concurrent bandwidth
        #: hogs, 192x under the ceiling.
        assert elapsed_ms < 2000, f"{elapsed_ms:.0f} ms for 200 writes"
    asyncio.run(run())


def test_the_queue_is_unbounded_so_a_slow_consumer_cannot_raise_into_a_write(store):
    """A bounded queue would make a slow consumer into a DROPPED notification
    inside a write whose exceptions are logged and swallowed -- the quietest
    failure available. Asserted on the queue itself."""
    feed = scene_mod.SceneFeed()
    assert feed.queue.maxsize == 0


# ---------------------------------------------- the off-loop path, DRIVEN


def test_the_hook_is_threadsafe_because_the_memory_tool_writes_state_FROM_A_THREAD(store):
    """**PLANNING'S SECOND ADDITION, and the one that matters most.**

    `tools/memory.py:407` does `await asyncio.to_thread(write)` and that `write`
    calls `_upsert_state(ctx.store, …)` -- a `state` write from a WORKER THREAD.
    So this hook fires off the loop the first time Ryan's robot remembers a fact
    while the scene is running, and `asyncio.Queue.put_nowait` is not
    threadsafe there.

    Driven through a real `asyncio.to_thread` writing through the real store,
    not asserted by reading the source, because only this version fails against
    the original design.
    """
    async def run():
        feed = scene_mod.SceneFeed()
        feed.bind_loop(asyncio.get_running_loop())
        scene_mod.register(store, feed)

        # **A FOREIGN THREAD, AND A LOOP WITH NOTHING ELSE PENDING.** Both
        # halves are the discriminator, and it took two wrong versions of this
        # test to find that out -- the mutation audit killed both:
        #
        #   polling `qsize()`            : mutant SURVIVES. `put_nowait` from a
        #                                  thread still APPENDS (deque append is
        #                                  atomic under the GIL), so the item is
        #                                  there either way.
        #   awaiting, but via to_thread  : mutant SURVIVES. `await
        #                                  asyncio.to_thread(...)` leaves the
        #                                  loop awaiting its executor future, so
        #                                  the loop wakes when the thread ENDS
        #                                  and finds the waiter already resolved.
        #   a plain threading.Thread     : mutant DIES. Measured: the real code
        #                                  wakes the consumer in 201 ms, the
        #                                  mutant never wakes it in 3 s.
        #
        # So the bug is a MISSED WAKEUP, not a lost item: `put_nowait` calls
        # `_wakeup_next`, which calls `set_result` on the loop's future from the
        # wrong thread, and a loop genuinely blocked in `select` is never told.
        got: asyncio.Queue[tuple[str, str | None]] = asyncio.Queue()

        async def consumer() -> None:
            got.put_nowait(await feed.queue.get())

        task = asyncio.create_task(consumer())
        await asyncio.sleep(0)                      # the consumer is now WAITING

        def write_from_thread() -> None:
            time.sleep(0.2)                         # the loop blocks first
            store.set("state", ROOM_STATE_KEY, _room_row(2), writer=WRITER)

        threading.Thread(target=write_from_thread, daemon=True).start()
        try:
            item = await asyncio.wait_for(got.get(), timeout=3.0)
        except TimeoutError:                        # pragma: no cover - the mutant
            task.cancel()
            pytest.fail("the waiting consumer was never woken: the enqueue was "
                        "not threadsafe")
        assert item == ("state", ROOM_STATE_KEY)
        await task
    asyncio.run(run())


def test_the_production_off_loop_writer_is_to_thread_which_MASKS_this(store):
    """And the shape production actually uses cannot catch it, which is why the
    test above does not use it.

    `tools/memory.py:407` writes `state` through `await asyncio.to_thread`, and
    that await keeps the loop holding an executor future -- so the loop wakes
    when the thread ends and finds the queue's waiter already resolved. The hook
    is still called off the loop, so `call_soon_threadsafe` is still required:
    the masking depends on the loop having other work pending, which is a
    property of the caller and not of this feed.

    Driven because it is the production path and must work; named because a
    green here proves the path runs, not that the enqueue is threadsafe.
    """
    async def run():
        feed = scene_mod.SceneFeed()
        feed.bind_loop(asyncio.get_running_loop())
        scene_mod.register(store, feed)

        def write() -> None:                        # memory.py's shape
            store.set("state", ROOM_STATE_KEY, _room_row(4), writer=WRITER)

        await asyncio.to_thread(write)
        assert await asyncio.wait_for(feed.queue.get(), timeout=2.0) == (
            "state", ROOM_STATE_KEY)
    asyncio.run(run())


def test_a_fire_before_the_loop_is_bound_is_dropped_rather_than_raising(store):
    """Between `start()` and `_lifespan` nothing drains, and perception is
    already writing. A notification lost there costs nothing; an exception
    would reach the swallow-and-log handler and hide a real one later."""
    feed = scene_mod.SceneFeed()                    # no bind_loop
    scene_mod.register(store, feed)
    store.set("state", ROOM_STATE_KEY, _room_row(), writer=WRITER)  # must not raise
    assert feed.notified == 1
    assert feed.queue.qsize() == 0


def test_the_hooks_own_exception_cannot_cost_a_write(store):
    """The store logs and swallows a hook's exception (`store.py:410-417`), so a
    broken feed must not stop perception writing. Driven with a hook that
    raises, because this file's whole subject is a hook on the write path."""
    def boom(_table, _key):
        raise RuntimeError("a broken feed")

    store.register_view_hook("broken", boom, tables=("state",))
    store.set("state", ROOM_STATE_KEY, _room_row(), writer=WRITER)   # no raise
    assert store.get("state", ROOM_STATE_KEY)["json"]["n_present"] == 1
