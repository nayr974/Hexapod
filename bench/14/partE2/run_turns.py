#!/usr/bin/env python3
"""Task 14 Part E.2: twelve turns on a per-turn-sealed region, and what each cost.

`bench/13/history/measure.py`'s ten inputs, unchanged and imported rather than
copied, plus two more (the script's own tail-repeat rule) so the twelve-turn
run contains the ceiling event. What this adds over `measure.py` is the three
columns the per-turn layout is about:

* **the seal**: `/health.history.blocks` for THIS session before and after the
  turn, so a turn that was served an un-sealed region is visible;
* **the background warm**: `/health.prefix_warm` is polled through the gap
  between two turns, so the seal's re-warm has a wall time and a verdict --
  did it finish before the next turn was sent, or did that turn pay the block;
* **the summary**: `/health.history_summary` (task 14 Part E.2), its tokens,
  its ms and the length of what it wrote, on the turn where the ceiling fires.

WHAT IT TOUCHES. One websocket to `/robot` on a session that is NOT the
robot's, exactly as `measure.py` does: the Pi is registered on `reachy` and
sees no frame of this. The store is opened read-only. `/health` is a GET.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "13" / "history"))
from measure import (  # noqa: E402
    TURNS,
    _said_once,
    health,
    one_turn,
    region_of,
    runs_row,
    token,
)

ENV_FILE = "~/.config/hexapod/brain.env"
STORE = "~/.local/share/hexapod/hexapod.db"
HEALTH = "http://127.0.0.1:18792/health"


def warm_of(body: dict) -> dict:
    return body.get("prefix_warm") or {}


def poll_gap(url: str, session: str, seconds: float, step: float = 0.1) -> dict:
    """Watch `/health` through the gap between two turns.

    Returns when the seal and its warm have both landed, or when `seconds` are
    up. The two verdicts are what the brief asks for: whether the region was
    re-sealed after the turn, and whether the background warm of the block that
    seal added finished before the next turn was sent.
    """
    t0 = time.monotonic()
    out: dict = {"seal_s": None, "warm_s": None, "polls": 0}
    start = health(url)
    blocks0 = region_of(start, session).get("blocks")
    warm0 = warm_of(start)
    out["blocks_before_gap"] = blocks0
    while time.monotonic() - t0 < seconds:
        time.sleep(step)
        body = health(url)
        out["polls"] += 1
        region = region_of(body, session)
        warm = warm_of(body)
        if out["seal_s"] is None and region.get("blocks") not in (None, blocks0):
            out["seal_s"] = round(time.monotonic() - t0, 3)
            out["blocks_after_seal"] = region.get("blocks")
            out["seal_reseeds"] = region.get("reseeds")
        if (out["warm_s"] is None and warm.get("session") == session
                and (warm.get("ms"), warm.get("cached_tokens")) !=
                (warm0.get("ms"), warm0.get("cached_tokens"))
                and out["seal_s"] is not None
                and warm.get("history_blocks") == out.get("blocks_after_seal")):
            out["warm_s"] = round(time.monotonic() - t0, 3)
            out["warm"] = {k: warm.get(k) for k in
                           ("ms", "prompt_tokens", "cached_tokens", "history_blocks",
                            "history_turns", "ok", "session")}
        if out["seal_s"] is not None and out["warm_s"] is not None:
            break
    body = health(url)
    out["region_at_send"] = region_of(body, session)
    out["warm_at_send"] = {k: warm_of(body).get(k) for k in
                           ("ms", "prompt_tokens", "cached_tokens", "history_blocks",
                            "ok", "session")}
    out["summary_at_send"] = body.get("history_summary")
    out["gap_s"] = round(time.monotonic() - t0, 3)
    return out


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", default="per-turn-8")
    ap.add_argument("--url", default="ws://127.0.0.1:18792/robot")
    ap.add_argument("--health", default=HEALTH)
    ap.add_argument("--env-file", default=ENV_FILE)
    ap.add_argument("--store", default=STORE)
    ap.add_argument("--timeout", type=float, default=240.0)
    ap.add_argument("--turns", type=int, default=12)
    ap.add_argument("--settle", type=float, default=1.5,
                    help="the gap between two turns; Part E's arms used 1.5")
    ap.add_argument("--json", default="")
    a = ap.parse_args()

    tok = token(a.env_file)
    url = f"{a.url}?session={a.session}" + (f"&token={tok}" if tok else "")
    shown = f"{a.url}?session={a.session}" + ("&token=<masked>" if tok else "")

    print("# bench/14/partE2/run_turns.py -- task 14 Part E.2, per-turn sealing")
    print(f"$ date -u -> {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    print(f"connect {shown}")
    start = health(a.health)
    block = int(((start.get("prefix_block") or {}).get("tokens")) or 1568)
    hist = {k: v for k, v in (start.get("history") or {}).items() if k != "others"}
    print(f"prefix_block: {block}   prefix_tokens: {start.get('prefix_tokens')}")
    print(f"history (primary) at start: {json.dumps(hist, sort_keys=True)}")
    print(f"history ({a.session}) at start: "
          f"{json.dumps(region_of(start, a.session), sort_keys=True)}")
    print(f"prefix_warm at start: {json.dumps(warm_of(start), sort_keys=True)}")
    print()

    texts = [TURNS[i] if i < len(TURNS) else TURNS[len(TURNS) - 1 - (i % 4)]
             for i in range(max(1, a.turns))]
    rows: list[dict] = []
    for index, text in enumerate(texts, start=1):
        pre = health(a.health)
        pre_region = region_of(pre, a.session)
        pre_warm = warm_of(pre)
        t0 = time.monotonic()
        run_id, reply = await one_turn(url, text, a.timeout)
        elapsed = time.monotonic() - t0
        gap = poll_gap(a.health, a.session, a.settle) if a.settle else {}
        after = health(a.health)
        post_region = region_of(after, a.session)
        row = {
            "n": index, "run_id": run_id, "text": text, "reply": reply,
            "wall_s": round(elapsed, 3),
            "blocks_at_send": pre_region.get("blocks"),
            "turns_at_send": pre_region.get("turns"),
            "warm_at_send": {k: pre_warm.get(k) for k in
                             ("ms", "cached_tokens", "history_blocks", "session", "ok")},
            "blocks_after": post_region.get("blocks"),
            "turns_after": post_region.get("turns"),
            "reseeds": post_region.get("reseeds"),
            "dropped": post_region.get("dropped"),
            "summaries": post_region.get("summaries"),
            "summarised": post_region.get("summarised"),
            "sealed_entries": post_region.get("sealed_entries"),
            "history_tokens": post_region.get("tokens"),
            "prefix_tokens": after.get("prefix_tokens"),
            "history_summary": after.get("history_summary"),
            "gap": gap,
            **runs_row(a.store, run_id or ""),
        }
        first = (row.get("per_request") or [{}])[0]
        row["request1_ttft_ms"] = first.get("ttft_ms")
        row["request1_prompt"] = first.get("prompt_tokens")
        row["request1_cached"] = first.get("cached_tokens")
        row["request1_uncached"] = (
            None if first.get("prompt_tokens") is None or first.get("cached_tokens") is None
            else first["prompt_tokens"] - first["cached_tokens"])
        row["said_once"] = _said_once(reply)
        rows.append(row)
        print(f"--- turn {index}: {text[:70]}...")
        print(f"    reply: {reply[:200]!r}")
        print(f"    run {run_id} requests={row.get('requests')} "
              f"request-1 prompt={row['request1_prompt']} cached={row['request1_cached']} "
              f"uncached={row['request1_uncached']} ttft={row['request1_ttft_ms']} ms  "
              f"total={row.get('total_ms')} ms")
        print(f"    region: blocks {row['blocks_at_send']} -> {row['blocks_after']}, "
              f"turns {row['turns_at_send']} -> {row['turns_after']}, "
              f"reseeds={row['reseeds']} dropped={row['dropped']} "
              f"summaries={row['summaries']}")
        if gap:
            print(f"    gap {gap.get('gap_s')} s: seal at {gap.get('seal_s')} s "
                  f"-> {gap.get('blocks_after_seal')} block(s); warm at "
                  f"{gap.get('warm_s')} s {json.dumps(gap.get('warm'), sort_keys=True)}")
        if row["history_summary"]:
            print(f"    history_summary: {json.dumps(row['history_summary'], sort_keys=True)}")

    print()
    print("| n | prompt | cached | uncached | req-1 TTFT ms | total ms | reqs | "
          "blocks at send | blocks after | turns | warm before next turn |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for row in rows:
        gap = row.get("gap") or {}
        warmed = "-" if not gap else ("yes" if gap.get("warm_s") is not None else "NO")
        print(f"| {row['n']} | {row['request1_prompt']} | {row['request1_cached']} | "
              f"{row['request1_uncached']} | {row['request1_ttft_ms']} | "
              f"{row.get('total_ms')} | {row.get('requests')} | {row['blocks_at_send']} | "
              f"{row['blocks_after']} | {row['turns_after']} | {warmed} |")

    ttfts = sorted(r["request1_ttft_ms"] for r in rows if r.get("request1_ttft_ms"))
    if ttfts:
        mid = len(ttfts) // 2
        p50 = ttfts[mid] if len(ttfts) % 2 else (ttfts[mid - 1] + ttfts[mid]) / 2
        print(f"\nrequest-1 ttft_ms n={len(ttfts)} p50={p50} min={ttfts[0]} max={ttfts[-1]}")
    unc = [r["request1_uncached"] for r in rows if r.get("request1_uncached") is not None]
    if unc:
        u = sorted(unc)
        print(f"request-1 uncached n={len(u)} p50={u[len(u) // 2]} min={u[0]} max={u[-1]}")

    end = health(a.health)
    print()
    print(f"history ({a.session}) at end: "
          f"{json.dumps(region_of(end, a.session), sort_keys=True)}")
    print(f"/health.history_reseed: {json.dumps(end.get('history_reseed'), sort_keys=True)}")
    print(f"/health.history_summary: {json.dumps(end.get('history_summary'), sort_keys=True)}")
    doubled = [r["n"] for r in rows if r.get("said_once") is False]
    print(f"turns whose reply is doubled (D-E2): {doubled or 'none'}")
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(rows, indent=2, sort_keys=True))
        print(f"rows -> {a.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
