"""The producer's take record, one row per clause, at the LIVE rates.

Task 71 Part C.3. The sequence test
(`tests/rules/test_clause_lookahead.py::test_the_producer_runs_ahead_when_the_socket_drains_at_the_engines_rate`)
asserts three things and stops at the first that fails, so against the code
before the fix its other two -- the gate never bound, and the hold was empty
at every take -- are never reached. This drives the same three clauses through
the same harness at the same two rates and prints each take instead of
asserting on it, so all three can be read on either tree.

    # against this tree
    uv run python bench/71/gx10-1/take_probe.py

    # against a reverted copy (the method of task 70 and 71)
    D=/dev/shm/task71-head; git archive HEAD | tar -x -C "$D"
    cp tests/rules/test_clause_lookahead.py "$D/tests/rules/"
    cd "$D" && PYTHONPATH="$D/brain/src:$D/body/src:$D/mind/src:$D/perception/src" \
      /home/ryan/Repos/Hexapod/.venv/bin/python bench/71/gx10-1/take_probe.py
"""
import asyncio
import sys
from pathlib import Path

# The test harness this borrows lives in `tests/rules`, and the tree it is
# read out of is the tree this file sits in -- so a reverted copy on tmpfs
# runs its own tests and not the working tree's.
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tests"))

from rules.test_clause_lookahead import (  # noqa: E402
    DELTA_ONE,
    DELTA_THREE,
    DELTA_TWO,
    LIVE_ENGINE_RATE,
    LIVE_SINK_RATE,
    PacedTts,
    Reply,
    take_rows,
    until,
)

FIELDS = ("waited_on", "room_blocked", "text_empty", "ahead", "lookahead",
          "held_bytes", "budget_bytes", "room_set", "wait_room_ms")


async def main() -> None:
    print(f"tree: {ROOT}")
    events: list[tuple] = []
    engine = PacedTts(events, rate=LIVE_ENGINE_RATE)
    reply = Reply(trace=True, engine=engine, events=events)
    reply.sink.rate = LIVE_SINK_RATE
    try:
        await reply.deliver(DELTA_ONE, DELTA_TWO, DELTA_THREE)
        await reply.terminal()
        await until(lambda: reply.spoken_out(), timeout_s=20.0,
                    what="the reply never finished")
        takes = take_rows(reply)
        for index, take in enumerate(takes):
            print(index, {key: take[key] for key in FIELDS})
        print("room_blocked anywhere:", any(t["room_blocked"] for t in takes))
        print("held_bytes at the takes:", [t["held_bytes"] for t in takes])
    finally:
        await reply.close()


asyncio.run(main())
