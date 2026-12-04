"""BRIEF 793: no store read on the loop between his commit and the Tier A request.

Two instances on 2026-12-04 (gx10-1): turn 52284 ("Good.", 20:20Z), a 526 ms
loop stall in `HistorySource.hold_tail`'s read while the reply was built
(commit to submit 759 ms); and the first turn after the 17:41:30Z boot, eight
`read_ahead` store reads on the loop and a 401 ms hold in the console's store
tap reading back a `jobs` row it had just written.

(1) `hold_tail`'s read is taken ahead with the build's other reads
    (`ContextAssembler.take_ahead`, awaited on a worker thread at the commit);
    the build takes the held rows, and when they are not there it keeps the
    hold it has and reads nothing (`test_490_no_store_read_on_the_loop` holds
    the engine's path; the not-ready arm is here).
(2) The read pool is opened and warmed at boot, on a worker thread, before
    the socket answers; the store tap reads back nothing it wrote.
(3) Every `loop.reply_hold` row names the store read that held it, where it
    was made, and that read's own wall.

Each arm here was seen RED on origin/main before the build.
"""

from __future__ import annotations

import asyncio
import dataclasses
import inspect
import json
import threading
import time
from typing import Any

import pytest
from brain.app import Brain, Config
from brain.store import Store
from brain.store.read_ahead import _on_loop

from tests.conftest import OFFLINE_TIER_A
from tests.contract.test_490_no_store_read_on_the_loop import (
    SESSION_793,
    ReadSpy,
    _two_turns_through_the_engine,
)
from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.test_616_a_hold_inside_a_reply_is_seen_and_the_tokenizer_call_leaves_the_loop import (  # noqa: E501
    _brain_with_a_reply_watch,
)

#: The slow read's own length: over one 32 ms audio block, under the 200 ms line.
READ_S = 0.06


# ------------------------------------------------- (1) the read not ready


@pytest.mark.asyncio
async def test_a_build_whose_held_tail_is_not_there_keeps_the_hold_and_loses_no_row(
        tmp_path) -> None:
    """The reads came back without the tail (its read raised, or the session's
    day boundary moved under it): the build does not read it on the loop. It
    keeps the hold it has -- the region, and so the warmed prefix, unchanged
    -- and every row since sits in the tail, so his turn still carries the
    whole conversation, each line once."""
    spy, asm = await _two_turns_through_the_engine(tmp_path)
    try:
        region = asm.histories[SESSION_793]
        hold = region.hold_from
        ahead = await asyncio.to_thread(asm.take_ahead, SESSION_793)
        ahead = dataclasses.replace(ahead, tail=None)
        spy.on_loop.clear()
        built = asm.build("And the shelf?", session_id=SESSION_793, ahead=ahead)
        held = [s for s in spy.on_loop if "hold_tail" in s]
        assert not held, f"the build read the tail on the loop: {held}"
        assert region.hold_from == hold, "a hold moved without its read"
        text = json.dumps(built.messages, ensure_ascii=False)
        for line in ("I fixed the desk lamp", "Good."):
            assert text.count(line) == 1, (line, text[-1500:])
    finally:
        spy._store.close()


# ----------------------------------------------------- (2) warm at boot


@pytest.mark.asyncio
async def test_the_boot_opens_and_warms_the_read_pool_off_the_loop(tmp_path,
                                                                   monkeypatch) -> None:
    """Live 17:41:48Z the first turn after the boot made its reads on fresh
    read connections (each one opened and `sqlite_vec` loaded on first use).
    The boot opens the pool's idle connections and reads each table the first
    turn read, on a worker thread; a read after it opens nothing."""
    from brain.store import store as store_mod

    opened: list[bool] = []
    real = Store._open_reader

    def recording(self: Any) -> Any:
        opened.append(_on_loop())
        return real(self)

    monkeypatch.setattr(Store, "_open_reader", recording)
    with Store.open(tmp_path / "bench-793.db") as store:
        brain = Brain(Config(tier_a_url=OFFLINE_TIER_A))
        brain.store = store
        warmed = await brain.warm_store_reads()
        assert warmed == store_mod.READ_POOL_IDLE
        assert len(opened) == store_mod.READ_POOL_IDLE
        assert not any(opened), "a read connection was opened on the loop thread"
        opened.clear()
        store.get("state", "room_now")
        store.query("ledger", order="id desc", limit=1)
        assert opened == [], "a read after the warm opened a connection"


def test_the_lifespan_warms_the_store_before_anything_else_starts() -> None:
    """`_lifespan` is not driven by a unit test, so its order is read: the
    warm is awaited (on its worker thread) before the first task starts and
    before the socket answers."""
    source = inspect.getsource(Brain._lifespan)
    warm = source.index("await self.warm_store_reads()")
    assert warm < source.index("self._engine_verify_task = ")
    assert warm < source.index("yield")


def test_the_store_tap_reads_back_nothing_it_wrote(tmp_path) -> None:
    """Live 17:41:53Z the loop was held 401 ms in `store.get` under the console
    tap (`events.py` hook <- `store.set` <- `ledger.start` <- `run_job`): the
    `jobs` row it had just written, read back. The row is the upsert's own
    (`Store.last_set`): the `job` and `knob` events read nothing."""
    from brain.console.events import EventBus, store_tap

    with Store.open(tmp_path / "bench-793.db") as store:
        spy = ReadSpy(store)
        bus = EventBus()
        hook = store_tap(bus, spy)
        before = bus.last_id
        store.set("jobs", "digest", {"last_status": "error"}, writer="test.793")
        hook("jobs", "digest")
        store.set("knobs", "gate.rest", {"value": "off"}, writer="test.793")
        hook("knobs", "gate.rest")
        published = list(bus.since(before))
        assert [e.name for e in published] == ["job", "knob"]
        assert published[0].data == store.get("jobs", "digest")
        assert published[1].data == {"name": "gate.rest", "value": "off",
                                     "writer": "test.793"}
        assert spy.reads == [], f"the tap read the store: {spy.reads}"


# --------------------------------------------- (3) the row names its read


def _a_slow_read(store: Any) -> None:
    """The reply's synchronous step: one keyed store read, `READ_S` long."""
    store.get("state", "room_now")


@pytest.mark.asyncio
async def test_a_reply_hold_row_names_the_read_that_held_it_and_its_wall(tmp_path) -> None:
    loop = asyncio.get_running_loop()
    with Store.open(tmp_path / "bench-793.db") as store:
        store.set("state", "room_now", {"json": {"gist": "x"}}, writer="test.793")
        decode = store._decode

        def slow(*args: Any, **kwargs: Any) -> Any:
            time.sleep(READ_S)
            return decode(*args, **kwargs)

        store._decode = slow  # type: ignore[method-assign]
        brain, hold, watch = _brain_with_a_reply_watch(loop)
        try:
            assert hold.reply_coming("run-793")

            async def step() -> None:
                await asyncio.sleep(0)
                _a_slow_read(store)

            await asyncio.create_task(step(), name="reply:the_read")
            await brain.store.wait_rows(1)
        finally:
            hold.reply_over("run-793", "test")
            watch.stop()

    from brain.row_keys import LOOP_REPLY_HOLD_WRITES

    row = brain.store.rows[0][1]["json"]
    assert set(row) == LOOP_REPLY_HOLD_WRITES
    assert row.get("read") == "get state", row
    assert str(row.get("read_site") or "").startswith("test_793_"), row
    assert "_a_slow_read" in row["read_site"], row
    assert row["read_ms"] >= READ_S * 1000 * 0.9, row
    #: `ms` is the beat's lateness: the hold less up to one tick (a quarter block).
    assert row["read_ms"] <= row["ms"] + row["floor_ms"], row
    assert threading.current_thread() is threading.main_thread()
