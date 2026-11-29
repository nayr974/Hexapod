"""BRIEF 488 (2): what holds the brain's event loop is named, with its time.

Two boots running (2026-11-15, gx10-1) the brain's log went silent for about
2.6 s in its second minute -- `mind_presence`, a one-second job, wrote nothing
from 04:19:05.954 to 04:19:08.921Z and from 05:25:09.117 to 05:25:12.352Z;
the ten-second mind jobs in flight at 05:25:09.68 read `success in 2676 ms`
-- and each silence ended on the gaze relay's stale line. The log could not
name the callee, so the loop now names it: `loop_watch.LoopLagWatch`,
armed first thing in `Brain.start` (`_start_loop_watch`).

Seen to fail first: before this the brain had no such watch (`brain.loop_watch`
did not exist and `Brain._start_loop_watch` was not there to arm one), so a
2.6 s hold wrote nothing at all.
"""

from __future__ import annotations

import asyncio
import logging
import time

import pytest

from tests.conftest import OFFLINE_TIER_A
from tests.rules.live_state import no_live_state_dir  # noqa: F401


def _holds_the_loop(seconds: float) -> None:
    """The stand-in for the unknown synchronous callee."""
    time.sleep(seconds)


async def _a_job() -> None:
    await asyncio.sleep(0)
    _holds_the_loop(0.7)


@pytest.mark.asyncio
async def test_a_held_loop_is_named_with_its_callee_task_and_time(caplog):
    from brain.loop_watch import LoopLagWatch

    watch = LoopLagWatch(threshold_ms=300, tick_s=0.02, report_min_s=0.0)
    assert watch.start()
    try:
        await asyncio.sleep(0.1)
        with caplog.at_level(logging.INFO, logger="brain.loop_watch"):
            await asyncio.create_task(_a_job(), name="job:mind_the_slow_one")
            await asyncio.sleep(0.1)
    finally:
        watch.stop()
    lines = [r for r in caplog.records if "event loop was held" in r.getMessage()]
    assert len(lines) == 1, [r.getMessage() for r in caplog.records]
    line = lines[0]
    assert line.levelno == logging.WARNING, "after ready, a hold is a fault"
    text = line.getMessage()
    assert "_holds_the_loop" in text, text
    assert "job:mind_the_slow_one" in text, text
    assert watch.stalls == 1 and 600 <= watch.worst_ms < 2000, watch.snapshot()
    assert watch.last["callee"].startswith("_holds_the_loop")


@pytest.mark.asyncio
async def test_a_loop_that_keeps_moving_writes_nothing(caplog):
    from brain.loop_watch import LoopLagWatch

    watch = LoopLagWatch(threshold_ms=300, tick_s=0.02, report_min_s=0.0)
    watch.start()
    try:
        with caplog.at_level(logging.INFO, logger="brain.loop_watch"):
            for _ in range(10):
                _holds_the_loop(0.03)
                await asyncio.sleep(0.02)
    finally:
        watch.stop()
    assert watch.stalls == 0
    assert not [r for r in caplog.records if "event loop was held" in r.getMessage()]


@pytest.mark.asyncio
async def test_before_ready_a_hold_is_a_boot_trace_not_a_warning(caplog):
    from brain.loop_watch import LoopLagWatch

    watch = LoopLagWatch(threshold_ms=200, tick_s=0.02, report_min_s=0.0,
                         ready=lambda: False)
    watch.start()
    try:
        await asyncio.sleep(0.05)
        with caplog.at_level(logging.INFO, logger="brain.loop_watch"):
            _holds_the_loop(0.4)
            await asyncio.sleep(0.1)
    finally:
        watch.stop()
    (line,) = [r for r in caplog.records if "event loop was held" in r.getMessage()]
    assert line.levelno == logging.INFO


@pytest.mark.asyncio
async def test_the_brain_arms_the_watch_from_its_knob():
    from brain.app import Brain, Config

    assert Config.from_env({}).loop_lag_ms == 200.0  # brief 490 (1)
    assert Config.from_env({"BRAIN_LOOP_LAG_MS": "0"}).loop_lag_ms == 0.0
    brain = Brain(Config(tier_a_url=OFFLINE_TIER_A, loop_lag_ms=250.0))
    watch = brain._start_loop_watch()
    try:
        assert watch is brain.loop_watch
        assert watch.snapshot()["threshold_ms"] == 250
        assert watch._thread is not None and watch._thread.is_alive()
    finally:
        watch.stop()
    off = Brain(Config(tier_a_url=OFFLINE_TIER_A, loop_lag_ms=0.0))
    assert off._start_loop_watch()._thread is None, "0 turns it off"
