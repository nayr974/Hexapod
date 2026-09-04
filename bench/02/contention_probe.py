#!/usr/bin/env python3
"""Part D follow-up: is the interactive TTFT regression in the split runs
caused by Tier B's *process* sharing the GPU, or by anything on Tier A?

`split-30m` and `split-60m` moved three of the four streams off Tier A and
interactive TTFT p50 got *worse* (3.271 s -> 4.874 s), with no queue on
either engine (`Waiting: 0` throughout both engine logs). This probe is the
controlled version of that comparison, in two phases against the same two
warm servers, ~2 minutes:

  phase A  Tier B idle.   N interactive-shaped fires at Tier A, 10 s apart.
  phase B  Tier B carrying exactly the split runs' background load (ambient
           every 10 s, scene every 20 s, floor every 30 s, the same prompt
           builders loadgen uses).  Same N fires at Tier A.

Tier A's own work is identical in both phases, so the difference between the
two TTFT medians is what a second resident CUDA context costs the big model.

    /home/ryan/venvs/vllm/bin/python bench/02/contention_probe.py \
        --n 6 --out bench/02/runs/contention-probe.txt
"""
from __future__ import annotations
import argparse, asyncio, os, statistics, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import loadgen as L  # noqa: E402

A_URL = "http://127.0.0.1:8000/v1/chat/completions"
B_URL = "http://127.0.0.1:8004/v1/chat/completions"


async def ttft(client, url, model, messages, max_tokens, priority):
    body = {"model": model, "messages": messages, "max_tokens": max_tokens,
            "temperature": 0.7, "stream": True,
            "stream_options": {"include_usage": True},
            "chat_template_kwargs": {"enable_thinking": False},
            "priority": priority}
    t0 = time.monotonic()
    first = None
    async with client.stream("POST", url, json=body, timeout=120.0) as r:
        if r.status_code != 200:
            await r.aread()
            return None
        async for line in r.aiter_lines():
            if not line.startswith("data:"):
                continue
            p = line[5:].strip()
            if p == "[DONE]":
                break
            import json as _j
            try:
                o = _j.loads(p)
            except ValueError:
                continue
            for ch in o.get("choices") or ():
                if (ch.get("delta") or {}).get("content") and first is None:
                    first = time.monotonic() - t0
    return first


async def interactive_fires(client, n, period, out):
    for k in range(n):
        t = time.monotonic()
        rng = L.Rng(L.stream_seed("interactive", 1000 + k))
        v = await ttft(client, A_URL, "tier-a",
                       L.build_interactive_messages(rng), 150, 0)
        out.append(v)
        print(f"    interactive fire {k}: TTFT {v:.3f} s" if v else
              f"    interactive fire {k}: no content", flush=True)
        d = period - (time.monotonic() - t)
        if d > 0 and k < n - 1:
            await asyncio.sleep(d)


async def bg_stream(client, stop, name, period, offset, build, maxtok):
    await asyncio.sleep(offset)
    k = 0
    img = L.scene_data_url()
    while not stop.is_set():
        t = time.monotonic()
        rng = L.Rng(L.stream_seed(name, 2000 + k))
        msgs = build(rng, img) if name == "scene" else build(rng)
        try:
            await ttft(client, B_URL, "tier-b", msgs, maxtok, 1)
        except Exception as exc:  # noqa: BLE001
            print(f"    bg {name} error: {type(exc).__name__}", flush=True)
        k += 1
        d = period - (time.monotonic() - t)
        if d > 0:
            try:
                await asyncio.wait_for(stop.wait(), timeout=d)
            except asyncio.TimeoutError:
                pass


async def main_async(a):
    import httpx
    lines = []
    async with httpx.AsyncClient(
            limits=httpx.Limits(max_connections=16)) as client:
        print("phase A: Tier B idle", flush=True)
        idle = []
        await interactive_fires(client, a.n, a.period, idle)

        print("phase B: Tier B carrying the split background load", flush=True)
        stop = asyncio.Event()
        bgs = [
            asyncio.create_task(bg_stream(client, stop, "ambient", 10.0, 0.0,
                                          L.build_ambient_messages, 60)),
            asyncio.create_task(bg_stream(client, stop, "scene", 20.0, 0.0,
                                          L.build_scene_messages, 80)),
            asyncio.create_task(bg_stream(client, stop, "floor", 30.0, 2.0,
                                          L.build_floor_messages, 24)),
        ]
        await asyncio.sleep(a.settle)  # let the background load settle
        busy = []
        await interactive_fires(client, a.n, a.period, busy)
        stop.set()
        for t in bgs:
            t.cancel()
        await asyncio.gather(*bgs, return_exceptions=True)

    def med(v):
        v = [x for x in v if x is not None]
        return statistics.median(v) if v else float("nan")

    lines.append(f"contention probe, {time.strftime('%Y-%m-%dT%H:%M:%S%z')}, "
                 f"n={a.n} interactive fires per phase, {a.period:g} s apart, "
                 f"phase-B settle {a.settle:g} s")
    lines.append(f"  phase A (Tier B idle)   TTFT: "
                 f"{[round(x, 3) for x in idle]}")
    lines.append(f"  phase B (Tier B loaded) TTFT: "
                 f"{[round(x, 3) for x in busy]}")
    lines.append(f"  median A {med(idle):.3f} s   median B {med(busy):.3f} s   "
                 f"delta {med(busy) - med(idle):+.3f} s "
                 f"({(med(busy) / med(idle) - 1) * 100:+.1f} %)")
    text = "\n".join(lines)
    print()
    print(text, flush=True)
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "a") as fh:
            fh.write(text + "\n")
        print(f"appended to {a.out}", flush=True)
    return 0


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=6)
    p.add_argument("--period", type=float, default=10.0,
                   help="seconds between interactive fires (30 = the split "
                        "runs' own cadence)")
    p.add_argument("--settle", type=float, default=12.0,
                   help="seconds of Tier B load before phase B starts timing")
    p.add_argument("--out", default=None)
    return asyncio.run(main_async(p.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
