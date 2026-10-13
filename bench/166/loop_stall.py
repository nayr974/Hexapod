#!/usr/bin/env python3
"""TASK 166 step 3: the loop stall, before and after, against the real unit.

**WHAT IT MEASURES AND WHY A TICKER.** The quantity 166 is about is not the
decision engine's latency — results 157 measured that (p50 109 ms, p95 114 ms at
274 input tokens) and it does not change here. It is how long the brain's EVENT
LOOP is unable to run, which is what a turn in flight, the voice gateway and
every HTTP route actually pay. A 10 ms ticker on the loop makes that visible as
the worst gap between two consecutive ticks: under the synchronous client the
gap is the socket work, and after 166 it is scheduling noise.

**INTERLEAVED, NOT TWO BLOCKS** (CLAUDE.md, task 94): the before and after calls
alternate in one sequence against the same engine, so the arms cannot differ by
the engine's own state, its cache, or anything else that drifts over a run.

**NO ROBOT AND NO RYAN**, and nothing here speaks: one local HTTP call per
iteration to the decision unit on this box. The engine's own units are untouched
and the box's load is read before and after so the cost of the bench itself is
on the record rather than assumed.

**THE ADDRESS AND THE KEY ARE NOT INVENTED.** `--url` is required with no code
default (147 B.2: a service address in a code default is a silent fallback to a
dead host). The key is read by NAME from an env file by a parser that does not
execute it, never echoed, never passed on a command line — sourcing that exact
file is what printed the STT key into a transcript on 2026-09-20.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import pathlib
import statistics
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "brain" / "src"))

from brain.decision.client import DecisionClient  # noqa: E402
from brain.decision.questions import WORTH  # noqa: E402

TICK_S = 0.010
#: A state of the shape the worth question really carries, sized near the
#: measured bench (results 157's 274 input tokens) rather than a token.
STATE = ("the person has been present for 40 s and attentive for 12 s; the "
         "robot last spoke 95 s ago; the candidate is a curiosity at rung 2 "
         "with salience 0.42; the room is quiet and the light is steady. ") * 4


def _key_from(path: pathlib.Path, name: str) -> str:
    """One named key out of an env file, by a parser that does not execute it."""
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        if key.strip() == name:
            return value.strip().strip('"').strip("'")
    raise SystemExit(f"REFUSING: {name} is not in {path}")


async def _arm(client: DecisionClient, *, n: int, blocking: bool) -> dict:
    """`n` calls beside a 10 ms ticker. Returns the gap distribution."""
    ticks: list[float] = []
    stop = asyncio.Event()

    async def ticker() -> None:
        while not stop.is_set():
            ticks.append(time.monotonic())
            await asyncio.sleep(TICK_S)

    task = asyncio.ensure_future(ticker())
    await asyncio.sleep(0.05)
    answers = 0
    t0 = time.monotonic()
    #: **THE MARK THAT MAKES THE STALL MEASURABLE AT ALL.** The first version
    #: of this bench reported `max_gap_ms` 11.06 ms for the synchronous arm
    #: across a 1.25 s stall, because a ticker that is never SCHEDULED appends
    #: nothing: the gap between the last tick before the calls and the first
    #: one after them was never in the list, so the only gaps measured were
    #: the warm-up's. The tick COUNT gave it away -- 5 against 130 for the
    #: same wall -- which is the empty-instrument shape in my own instrument.
    #: The loop marks its own time here and again below, so the stall is
    #: BOUNDED BY TWO OBSERVATIONS instead of falling between them.
    ticks.append(t0)
    for _ in range(n):
        if blocking:
            #: THE PRE-166 SHAPE, on purpose: the synchronous primitive called
            #: straight from the coroutine, which is what `decide.py` did at
            #: both consumers until this task.
            got = client.decide(STATE, WORTH)
        else:
            got = await client.decide_async(STATE, WORTH)
        answers += int(got is not None)
    wall = time.monotonic() - t0
    #: The other end of the bound: the loop is running again HERE.
    ticks.append(time.monotonic())
    stop.set()
    await task

    gaps = sorted(b - a for a, b in zip(ticks, ticks[1:], strict=False))
    expected = max(1, int(wall / TICK_S))
    return {
        "calls": n, "answered": answers, "wall_s": round(wall, 3),
        "ticks": len(ticks),
        #: **THE ROBUST INSTRUMENT**, and the one that caught the blind gap
        #: above: how much of the loop's own time it was able to run at all.
        #: A stall cannot hide from a denominator.
        "ticks_expected": expected,
        "tick_delivery": round(len(ticks) / expected, 3),
        "max_gap_ms": round(gaps[-1] * 1000.0, 2),
        "p50_gap_ms": round(statistics.median(gaps) * 1000.0, 2),
        "p95_gap_ms": round(gaps[int(len(gaps) * 0.95)] * 1000.0, 2),
        "gaps_over_50ms": sum(1 for g in gaps if g > 0.050),
    }


def _box() -> dict:
    load = pathlib.Path("/proc/loadavg").read_text().split()[:3]
    mem = {}
    for line in pathlib.Path("/proc/meminfo").read_text().splitlines():
        if line.startswith(("MemAvailable", "MemFree")):
            k, v = line.split(":", 1)
            mem[k] = v.strip()
    cpu = pathlib.Path("/proc/pressure/cpu").read_text().splitlines()[0]
    return {"loadavg": load, **mem, "pressure_cpu": cpu.strip()}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", required=True,
                    help="the decision unit's base URL; NO default on purpose")
    ap.add_argument("--env-file", default=str(
        pathlib.Path.home() / ".config" / "hexapod" / "speech-box.env"))
    ap.add_argument("--key-name", default="LLAMA_API_KEY")
    ap.add_argument("--calls", type=int, default=200)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    key = _key_from(pathlib.Path(args.env_file), args.key_name)
    client = DecisionClient(args.url, key)
    before_box = _box()

    async def run() -> dict:
        #: ONE WARM CALL FIRST, outside both arms: the first call pays the
        #: connection and whatever the server does once, and attributing that
        #: to whichever arm ran first is the single-arm-on-a-fresh-process
        #: fault (task 78 B.1).
        warm = await client.decide_async(STATE, WORTH)
        out: dict = {"warm_answered": warm is not None, "pairs": []}
        half = max(1, args.calls // 20)
        for i in range(20):
            #: INTERLEAVED: one short block of each, alternating, so neither
            #: arm owns a stretch of the engine's life.
            first = await _arm(client, n=half, blocking=(i % 2 == 0))
            second = await _arm(client, n=half, blocking=(i % 2 == 1))
            before, after = ((first, second) if i % 2 == 0 else (second, first))
            out["pairs"].append({"before": before, "after": after})
        return out

    try:
        runs = asyncio.run(run())
    finally:
        client.close()

    def agg(which: str, field: str) -> float:
        return max(p[which][field] for p in runs["pairs"])

    summary = {
        "unit": args.url, "calls_per_arm": args.calls,
        "tick_period_ms": TICK_S * 1000.0,
        "state_chars": len(STATE),
        "warm_answered": runs["warm_answered"],
        "BEFORE_synchronous_on_the_loop": {
            "worst_tick_gap_ms": agg("before", "max_gap_ms"),
            "worst_tick_delivery": min(p["before"]["tick_delivery"]
                                       for p in runs["pairs"]),
            "worst_p95_gap_ms": agg("before", "p95_gap_ms"),
            "gaps_over_50ms": sum(p["before"]["gaps_over_50ms"]
                                  for p in runs["pairs"]),
            "answered": sum(p["before"]["answered"] for p in runs["pairs"]),
        },
        "AFTER_off_the_loop": {
            "worst_tick_gap_ms": agg("after", "max_gap_ms"),
            "worst_tick_delivery": min(p["after"]["tick_delivery"]
                                       for p in runs["pairs"]),
            "worst_p95_gap_ms": agg("after", "p95_gap_ms"),
            "gaps_over_50ms": sum(p["after"]["gaps_over_50ms"]
                                  for p in runs["pairs"]),
            "answered": sum(p["after"]["answered"] for p in runs["pairs"]),
        },
        "client_counters": {"calls": client.calls, "abandoned": client.abandoned,
                            "deferred": client.deferred,
                            "fallbacks": dict(client.fallbacks)},
        "box_before": before_box, "box_after": _box(),
    }
    print(json.dumps(summary, indent=1))
    if args.out:
        pathlib.Path(args.out).write_text(
            json.dumps({"summary": summary, "pairs": runs["pairs"]}, indent=1))
        print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
