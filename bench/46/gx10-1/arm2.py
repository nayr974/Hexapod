#!/usr/bin/env python3
"""Task 46 gx10-1 arm 2 -- the SAME ten calls through the gateway's own path.

`ModelGateway.stream_turn` (gateway.py:690) with the `TurnRequest` that
`RunEngine._burst_request` builds (engine.py:3017-3040), tier a, priority 0,
on a bench session id the Pi does not speak.  In-process: the live brain is
not touched, no session is spoken to, nothing is started or stopped.

Measured, both terms on the same clock as arm 1:
  wall_s     around the async for -- send -> first delta, client side
  ttft_ms    the gateway's OWN ledger number (`_Call.first_token`,
             gateway.py:166), which starts at gateway entry, BEFORE connect,
             and fires on a reasoning or content delta only.
"""
from __future__ import annotations
import asyncio, json, pathlib, statistics as st, sys, time
from datetime import datetime, timezone

sys.path.insert(0, "/home/ryan/Repos/Hexapod/brain/src")
HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
from probe import metrics, hist_delta, log_tail_stamp, pct, iso, utc  # noqa: E402

from brain.gateway.gateway import ModelGateway  # noqa: E402
from brain.gateway.types import GatewayConfig, TierConfig, TurnRequest  # noqa: E402

SESSION = "bench-46-gx10-1"


async def main():
    spec = json.load(open(HERE / "prompt.json"))
    tools, prefix, tails = spec["tools"], spec["prefix"], spec["tails"]
    cfg = GatewayConfig(
        a=TierConfig(base_url="http://127.0.0.1:18300",
                     served_model_name="qwen3.8-flash-next"),
        b=TierConfig(base_url="http://127.0.0.1:18301", served_model_name="tier-b"))
    gw = ModelGateway(cfg)   # ambient_hold=None: outside the brain process

    log = []
    def say(s):
        print(s, flush=True)
        log.append(s)

    def req_for(tail, burst=1):
        return TurnRequest(
            tier="a", priority=0, deadline_s=None, thinking=False,
            thinking_budget=21,
            messages=[{"role": "system", "content": prefix},
                      {"role": "user", "content": tail}],
            tools=tools, max_tokens=512,
            tags={"consumer": "turn", "run_id": f"bench{burst:02d}",
                  "session": SESSION, "burst": "1"})

    async def one(tail):
        t0 = time.monotonic()
        wall = None
        gen = gw.stream_turn(req_for(tail))
        try:
            async for d in gen:
                txt = getattr(d, "text", None) or getattr(d, "reasoning", None)
                if txt or getattr(d, "tool_calls", None) or getattr(d, "name", None):
                    wall = time.monotonic() - t0
                    break
        finally:
            await gen.aclose()
        return wall

    say(f"# task 46 arm 2 (gateway path, session {SESSION})  {iso(utc())}")
    say("warm-up (discarded) ...")
    w = await one(spec["warm_tail"])
    say(f"  warm-up wall={w:.3f}s")

    m0 = metrics()
    _, t_before, _ = log_tail_stamp()
    walls = []
    for i, tail in enumerate(tails[:10]):
        wall = await one(tail)
        walls.append(wall)
        say(f"  run {i}: wall={wall:.3f}s")
        await asyncio.sleep(1.0)
    _, t_after, _ = log_tail_stamp()
    m1 = metrics()

    # the gateway's own ledger rows for these calls
    rows = []
    led = getattr(gw.ledger, "rows", None) or getattr(gw.ledger, "_rows", None) or []
    for r in list(led):
        d = r if isinstance(r, dict) else getattr(r, "__dict__", {}) or {}
        if d.get("ttft_ms") is not None:
            rows.append({k: d.get(k) for k in
                         ("method", "tier", "ttft_ms", "total_ms", "prompt_tokens",
                          "cached_tokens", "completion_tokens", "status")})
    eng = hist_delta(m0, m1)
    out = {"arm": "2", "session": SESSION, "n": len(walls), "walls_s": walls,
           "p50_s": st.median(walls), "p90_s": pct(walls, 0.9),
           "min_s": min(walls), "max_s": max(walls),
           "warmup_s": w, "ledger_rows": rows, "engine_metric": eng,
           "metrics_before": m0, "metrics_after": m1,
           "brain_turns_in_window": t_after - t_before}
    say(f"\narm 2: n={len(walls)}  p50={st.median(walls)*1000:.0f} ms  "
        f"p90={pct(walls,0.9)*1000:.0f}  min={min(walls)*1000:.0f}  max={max(walls)*1000:.0f}")
    lt = [r["ttft_ms"] for r in rows[-10:] if r["ttft_ms"] is not None]
    say(f"gateway ledger ttft_ms (last {len(lt)}): p50="
        f"{st.median(lt):.0f} ms" if lt else "gateway ledger: no ttft_ms rows")
    say(f"engine histogram delta: n={eng['n']} mean={eng['mean_s'] and round(eng['mean_s'],3)} s "
        f"buckets={eng['per_bucket']}")
    say(f"brain first-token lines inside the window: {t_after - t_before}")
    json.dump(out, open(HERE / "arm2.json", "w"), indent=1)
    open(HERE / "arm2.log", "w").write("\n".join(log) + "\n")
    say("wrote arm2.json")
    await gw.aclose() if hasattr(gw, "aclose") else None


asyncio.run(main())
