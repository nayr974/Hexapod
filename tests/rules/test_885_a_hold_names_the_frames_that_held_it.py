"""BRIEF 885 (2): a hold of the event loop names the frames that held it.

On 12-07 gx10-1 wrote 2,701 `loop watch` WARNINGs; 725 of them read `(task
none) in unsampled; stack: unsampled` and most of the rest named the idle
`select` or the next callback, not the holder. The watch's thread took ONE
sample, and only once the floor was past, so a hold that moved through two
frames was named by the first, and a hold run in C under the GIL (a
collection, a C call) left the thread nothing to read until it was over.
Now the thread samples the loop thread's stack at every wake-up while the beat
is overdue, a quarter tick apart, and the line names each frame it saw with
`file:line function` and its count, the outermost frames of ours, and the CPU
the loop's own thread spent in the hold (a C hold on the loop spends it; a
loop that waited on the GIL or a blocking call does not).

Seen to fail first: before this the line named `_first_half_885` alone (one
sample), never `_second_half_885`, and carried no CPU reading.

No order here is decided by a sleep: each half of the hold blocks until the
watch has sampled it, and the C hold is a fixed piece of work.
"""

from __future__ import annotations

import asyncio
import logging
import re
import threading

import pytest

from tests.rules.live_state import no_live_state_dir  # noqa: F401

#: How many samples each half of the hold waits for.
SEEN = 3
#: A bound that only ends a test whose sampler never comes; never an order.
NEVER_S = 5.0

first_seen = threading.Event()
second_seen = threading.Event()


def _first_half_885() -> None:
    first_seen.wait(NEVER_S)


def _second_half_885() -> None:
    second_seen.wait(NEVER_S)


def _holds_the_loop_885() -> None:
    _first_half_885()
    _second_half_885()


async def _a_job_885() -> None:
    await asyncio.sleep(0)
    _holds_the_loop_885()


def _held_lines(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if "event loop was held" in r.getMessage()]


@pytest.mark.asyncio
async def test_a_hold_through_two_frames_names_both_with_file_line_and_count(caplog):
    from brain.loop_watch import LoopLagWatch

    first_seen.clear()
    second_seen.clear()
    watch = LoopLagWatch(threshold_ms=10, tick_s=0.02, report_min_s=0.0)
    take = watch._take
    seen = {"_first_half_885": 0, "_second_half_885": 0}

    def counted(frame=None):
        sample = take(frame)
        stack = " ".join(sample.get("stack") or [])
        for name, ev in (("_first_half_885", first_seen), ("_second_half_885", second_seen)):
            if name in stack:
                seen[name] += 1
                if seen[name] >= SEEN:
                    ev.set()
        return sample

    watch._take = counted
    assert watch.start()
    try:
        await asyncio.sleep(0.05)
        with caplog.at_level(logging.INFO, logger="brain.loop_watch"):
            await asyncio.create_task(_a_job_885(), name="job:the_two_halves")
            await asyncio.sleep(0.05)
    finally:
        watch.stop()
    lines = [t for t in _held_lines(caplog) if "_first_half_885" in t]
    assert lines, _held_lines(caplog)
    text = lines[0]
    me = re.escape(__file__.rsplit("/", 1)[-1])
    for name in ("_first_half_885", "_second_half_885"):
        assert re.search(rf"frames: .*{me}:\d+ {name} x\d+", text), text
    assert re.search(r"frames: .*\(\d+ samples\)", text), text
    assert re.search(rf"ours: {me}:\d+ _a_job_885", text), text
    assert "job:the_two_halves" in text, text
    assert re.search(r"the loop's thread ran \d+ ms of CPU", text), text


def _c_hold_885() -> int:
    """Work done in one C call: `sum` over a range never yields the GIL."""
    return sum(range(20_000_000))


async def _a_c_job_885() -> None:
    await asyncio.sleep(0)
    _c_hold_885()


@pytest.mark.asyncio
async def test_a_hold_in_c_on_the_loop_says_the_loop_spent_it(caplog):
    from brain.loop_watch import LoopLagWatch

    watch = LoopLagWatch(threshold_ms=20, tick_s=0.02, report_min_s=0.0)
    assert watch.start()
    try:
        await asyncio.sleep(0.05)
        with caplog.at_level(logging.INFO, logger="brain.loop_watch"):
            await asyncio.create_task(_a_c_job_885(), name="job:the_c_call")
            await asyncio.sleep(0.05)
    finally:
        watch.stop()
    lines = _held_lines(caplog)
    assert lines, "the C call held the loop past 20 ms"
    text = max(lines, key=lambda t: int(re.search(r"held (\d+) ms", t).group(1)))
    held = int(re.search(r"held (\d+) ms", text).group(1))
    cpu = re.search(r"the loop's thread ran (\d+) ms of CPU", text)
    assert cpu, text
    assert int(cpu.group(1)) >= held // 2, text
