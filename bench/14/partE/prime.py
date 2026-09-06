#!/usr/bin/env python3
"""Task 14 Part E: fill one probe session's history region to the ceiling.

WHY THIS EXISTS. Part E asks for ten harness turns at ceilings of two, four,
six and eight blocks "after enough turns to fill the region". A ceiling only
costs anything when the region is actually at it: a fresh probe session starts
with no region at all and would measure the same thing at every ceiling. So
each arm gets its own session (`ceiling-2` ... `ceiling-8`), primed here until
`/health.history` reports `blocks == ceiling` AND at least one drop-oldest has
happened (`dropped > 0`) -- which is the state the ceiling rule describes and
the state the ten measured turns then run in.

HOW IT FILLS. One long user line per turn (just under `HISTORY_TURN_CHARS`,
1,200 chars, so nothing is clipped) asking for a one-word answer, so the
transcript grows by ~250 tokens an exchange while the decode stays short. Six
or so exchanges fill one 1,568-token block.

WHAT IT TOUCHES. One websocket to `/robot` on a session that is NOT the
robot's, exactly as `bench/13/history/measure.py` does: the Pi is registered on
`reachy` and sees no frame of this, nothing is spoken, no robot action runs.
The store is opened READ-ONLY for the `runs` rows; `/health` is a GET.

    uv run python bench/14/partE/prime.py --session ceiling-4 --ceiling 4 \\
        --json bench/14/partE/ceiling-4/priming.json \\
        > bench/14/partE/ceiling-4/priming.txt
"""
from __future__ import annotations

import argparse
import asyncio
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "13" / "history"))
import measure  # noqa: E402  -- the task 13 harness: token/health/region_of/runs_row/one_turn

#: Eleven topics, cycled with the turn number so no two lines are identical and
#: the region cannot be shortened by a deduplicating anything. Each rendered
#: line lands at ~1,150 chars, under the 1,200-char clip.
TOPICS: tuple[str, ...] = (
    "leg kinematics and the inverse solution for a three-degree-of-freedom limb",
    "gait scheduling and how duty factor changes with commanded body speed",
    "foot contact sensing and what a missed touchdown does to the body pose estimate",
    "battery chemistry, sag under a stall current, and why a brownout looks like a reboot",
    "servo horn backlash, and how it shows up as drift in an open-loop trajectory",
    "the difference between a body-frame and a world-frame velocity command",
    "thermal derating on a small compute module and what throttling does to a control loop",
    "microphone array beamforming, and why a reflective room ruins a direction estimate",
    "the trade between camera exposure time and motion blur on a walking robot",
    "why a stability margin computed from a support polygon is optimistic on soft ground",
    "path replanning cadence, and the cost of replanning faster than the body can turn",
)

FILLER = (
    "I am filling the conversation history on purpose, so this message is long "
    "and the answer must be short. Do not explain, do not elaborate, do not use "
    "a tool, and do not ask me anything back. Treat this as a bookkeeping turn "
    "in a benchmark and nothing else. For the record, the subject of this "
    "bookkeeping turn is {topic}, which I am noting here only so that this line "
    "is distinct from every other line in the transcript and takes its own room "
    "in the block. The measurement this belongs to is the history-ceiling curve: "
    "first-token time against the number of cached tokens the region puts in the "
    "stable prefix, at ceilings of two, four, six and eight engine blocks, with "
    "a no-history baseline. Nothing in this turn is a question about you, the "
    "room, the robot or the world, and nothing in it should be remembered as a "
    "fact about me. Bookkeeping turn number {n} of the priming run for the "
    "session named {session}."
)

REPLY_RULE = " Answer with the single word OK and nothing else."


def line_for(n: int, session: str) -> str:
    text = FILLER.format(topic=TOPICS[n % len(TOPICS)], n=n, session=session) + REPLY_RULE
    return text


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", required=True, help="NOT the robot's session")
    ap.add_argument("--ceiling", type=int, required=True,
                    help="BRAIN_HISTORY_MAX_BLOCKS the brain is running with")
    ap.add_argument("--url", default="ws://127.0.0.1:18792/robot")
    ap.add_argument("--health", default=measure.HEALTH)
    ap.add_argument("--env-file", default=measure.ENV_FILE)
    ap.add_argument("--store", default=measure.STORE)
    ap.add_argument("--timeout", type=float, default=240.0)
    ap.add_argument("--max-turns", type=int, default=120)
    ap.add_argument("--settle", type=float, default=1.0)
    ap.add_argument("--json", default="")
    a = ap.parse_args()

    tok = measure.token(a.env_file)
    url = f"{a.url}?session={a.session}" + (f"&token={tok}" if tok else "")
    shown = f"{a.url}?session={a.session}" + ("&token=<masked>" if tok else "")

    print("# bench/14/partE/prime.py -- fill the region to the ceiling")
    print(f"$ date -u -> {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    print(f"connect {shown}")
    print(f"ceiling: {a.ceiling} block(s); stop when blocks == {a.ceiling} and dropped > 0")

    start = measure.health(a.health)
    block = int(((start.get("prefix_block") or {}).get("tokens")) or measure.BLOCK)
    print(f"prefix_block: {block}  prefix_tokens: {start.get('prefix_tokens')}")
    print(f"history at start ({a.session}): "
          f"{json.dumps(measure.region_of(start, a.session), sort_keys=True)}")
    primary = {k: v for k, v in (start.get("history") or {}).items() if k != "others"}
    print(f"history at start (primary): {json.dumps(primary, sort_keys=True)}")
    print()

    rows: list[dict] = []
    reseals: list[dict] = []
    seen_reseal: set[float] = set()
    seed = (start.get("history_reseed") or {}).get("reseed") or {}
    if seed.get("at"):
        seen_reseal.add(float(seed["at"]))
    t_arm = time.monotonic()
    done = False
    for n in range(1, a.max_turns + 1):
        text = line_for(n, a.session)
        t0 = time.monotonic()
        run_id, reply = await measure.one_turn(url, text, a.timeout)
        elapsed = time.monotonic() - t0
        after = measure.health(a.health)
        hist = measure.region_of(after, a.session)
        row = {
            "n": n, "run_id": run_id, "chars": len(text), "reply": reply[:120],
            "wall_s": round(elapsed, 3),
            "history_turns": hist.get("turns"), "history_tokens": hist.get("tokens"),
            "history_blocks": hist.get("blocks"), "reseeds": hist.get("reseeds"),
            "dropped": hist.get("dropped"), "filler_words": hist.get("filler_words"),
            **measure.runs_row(a.store, run_id or ""),
        }
        row.pop("per_request", None)
        row.pop("reply_stored", None)
        rows.append(row)
        rec = after.get("history_reseed") or {}
        seal = rec.get("reseed") or {}
        if seal.get("at") and float(seal["at"]) not in seen_reseal:
            seen_reseal.add(float(seal["at"]))
            warm = rec.get("warm") or {}
            event = {
                "after_turn": n, "session": seal.get("session_id"),
                "reason": seal.get("reason"), "dropped": seal.get("dropped"),
                "blocks_before": seal.get("blocks_before"),
                "blocks_after": seal.get("blocks_after"),
                "prefix_before": seal.get("prefix_tokens_before"),
                "prefix_after": seal.get("prefix_tokens_after"),
                "align_ms": rec.get("align_ms"), "ok": rec.get("ok"),
                "warm_ms": warm.get("ms"), "warm_session": warm.get("session"),
                "warm_prompt": warm.get("prompt_tokens"),
                "warm_cached": warm.get("cached_tokens"),
            }
            reseals.append(event)
            print(f"    * reseal after turn {n}: {json.dumps(event, sort_keys=True)}")
        print(f"turn {n:3d} wall={row['wall_s']:6.2f}s ttft={row.get('ttft_ms')} "
              f"prompt={row.get('prompt_tokens')} cached={row.get('cached_tokens')} "
              f"uncached={row.get('uncached')} reqs={row.get('requests')} "
              f"| region turns={row['history_turns']} tokens={row['history_tokens']} "
              f"blocks={row['history_blocks']} reseeds={row['reseeds']} "
              f"dropped={row['dropped']} filler={row['filler_words']} "
              f"| reply={row['reply']!r}")
        if (row.get("history_blocks") or 0) >= a.ceiling and (row.get("dropped") or 0) > 0:
            done = True
            print(f"\nFULL: blocks={row['history_blocks']} == ceiling {a.ceiling} "
                  f"and dropped={row['dropped']} > 0 after {n} priming turn(s)")
            break
        if a.settle:
            await asyncio.sleep(a.settle)

    wall = time.monotonic() - t_arm
    print()
    print(f"priming turns: {len(rows)}, wall {wall:.1f}s, "
          f"{'FULL' if done else 'NOT FULL -- the cap was hit'}")
    print(f"reseals during priming: {len(reseals)}")
    for event in reseals:
        print(f"  {json.dumps(event, sort_keys=True)}")
    warms = [e["warm_ms"] for e in reseals if e.get("warm_ms")]
    if warms:
        print(f"re-warm ms during priming: n={len(warms)} total={sum(warms)} "
              f"min={min(warms)} max={max(warms)}")
    aligns = [e["align_ms"] for e in reseals if e.get("align_ms")]
    if aligns:
        print(f"align ms during priming: n={len(aligns)} total={sum(aligns)} "
              f"min={min(aligns)} max={max(aligns)}")
    end = measure.health(a.health)
    print(f"history at end ({a.session}): "
          f"{json.dumps(measure.region_of(end, a.session), sort_keys=True)}")

    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(
            {"session": a.session, "ceiling": a.ceiling, "full": done,
             "wall_s": round(wall, 1), "turns": rows, "reseals": reseals,
             "history_at_end": measure.region_of(end, a.session)},
            indent=2, sort_keys=True))
        print(f"rows -> {a.json}")
    return 0 if done else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
