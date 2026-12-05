"""BRIEF 796: a hold of the event loop of one second or more writes every
thread's stack, once, while it holds, and its final length when it ends.

On 12-04 the loop was held 1 to 9 s 61 times, 35 of them in the minute after
the brain's 600 s job batch starts, while the store read each hold named took
under 2 ms (`docs/results/794-store-health.md` section 3): the holder is in the
process but not on the loop's own stack -- another thread holding the GIL, a
collection, or the writer lock -- and the 200 ms line names only the loop
thread. So `loop_watch.LoopLagWatch`'s thread, once the loop has not run for
`HOLD_DUMP_S`, takes `sys._current_frames()` for every thread and logs it as
one line (`loop watch: hold N: ...`), and the beat that ends the hold queues
one more (`loop watch: hold N ended after M ms`), written by the same thread.

Seen to fail first: before this the watch sampled the loop thread alone, and
no line named any other thread or the hold's number.
"""

from __future__ import annotations

import asyncio
import logging
import re
import threading
import time

import pytest

from tests.rules.live_state import no_live_state_dir  # noqa: F401

DUMP = re.compile(r"^loop watch: hold (\d+): the event loop has not run for")
ENDED = re.compile(r"^loop watch: hold (\d+) ended after (\d+) ms")


def _holds_the_loop_796(seconds: float) -> None:
    """The stand-in for the holder on the loop thread."""
    time.sleep(seconds)


def _another_thread_waits_796(release: threading.Event) -> None:
    """A second thread, idle in its own frame while the loop is held."""
    release.wait(10.0)


async def _a_job(seconds: float) -> None:
    await asyncio.sleep(0)
    _holds_the_loop_796(seconds)


async def _run_a_hold(caplog, seconds: float) -> tuple[list[str], list[str]]:
    from brain.loop_watch import LoopLagWatch

    release = threading.Event()
    other = threading.Thread(target=_another_thread_waits_796, args=(release,),
                             name="holder-796", daemon=True)
    other.start()
    watch = LoopLagWatch(threshold_ms=300, report_min_s=0.0)
    assert watch.start()
    try:
        await asyncio.sleep(0.25)
        with caplog.at_level(logging.INFO, logger="brain.loop_watch"):
            await asyncio.create_task(_a_job(seconds), name="job:mind_agenda")
            await asyncio.sleep(0.4)
    finally:
        watch.stop()
        release.set()
        other.join(2.0)
    texts = [r.getMessage() for r in caplog.records if r.name == "brain.loop_watch"]
    return [t for t in texts if DUMP.match(t)], [t for t in texts if ENDED.match(t)]


@pytest.mark.asyncio
async def test_a_loop_held_past_a_second_writes_every_threads_stack_once(caplog):
    dumps, ended = await _run_a_hold(caplog, 1.8)
    assert len(dumps) == 1, dumps
    text = dumps[0]
    # The loop thread's holding frame, named as the callee and in its stack.
    assert "in _holds_the_loop_796 (" in text, text
    assert "_holds_the_loop_796" in text.split("every thread", 1)[1], text
    assert "job:mind_agenda" in text, text
    # Every thread: the other one, in its own frame.
    assert "[holder-796 " in text and "_another_thread_waits_796" in text, text
    # Its final length, under the same hold number.
    assert len(ended) == 1, ended
    hold, ms = ENDED.match(ended[0]).groups()
    assert hold == DUMP.match(text).group(1)
    assert 1700 <= int(ms) < 4000, ended


@pytest.mark.asyncio
async def test_a_hold_under_a_second_writes_no_stacks(caplog):
    dumps, ended = await _run_a_hold(caplog, 0.7)
    assert dumps == [] and ended == [], (dumps, ended)
    # The 200 ms line still names it, as it always did.
    assert any("event loop was held" in r.getMessage() for r in caplog.records)


@pytest.mark.asyncio
async def test_a_healthy_loop_never_takes_every_threads_frames(monkeypatch):
    """Cheap when healthy: no `sys._current_frames()` while the loop runs."""
    import sys

    from brain import loop_watch

    calls: list[int] = []
    real = sys._current_frames

    def counted():
        calls.append(1)
        return real()

    monkeypatch.setattr(loop_watch.sys, "_current_frames", counted)
    watch = loop_watch.LoopLagWatch(threshold_ms=300, tick_s=0.02)
    watch.start()
    try:
        for _ in range(20):
            await asyncio.sleep(0.02)
    finally:
        watch.stop()
    assert calls == []
