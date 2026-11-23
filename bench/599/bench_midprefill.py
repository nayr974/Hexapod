"""BRIEF 599 bench: THE MID-PREFILL FLOOR. gx10-2's Tier B as a CLIENT only.

A Tier B completion with a long UNCACHED prompt (a fresh random nonce leads
every prompt, so no prefix-cache hit), streamed, is cancelled (client
disconnect, as `_Ambient.abort` does) while it is still in its prefill: the
cancel goes at CUT x the calibrated time-to-first-token and the run counts
only if no delta had arrived by then. Measured: ms from the cancel until
`vllm:num_requests_running` is back to what it read before the call (the
GPU-free time), polled every POLL_S. One calibration call first (its TTFT is
the prefill time). Stops if MemAvailable < 20 GiB. user=bench599, never the
robot's session.

Run: systemd-run --user --unit=bench599 --collect -p WorkingDirectory=<wt> \
  <venv>/bin/python bench/599/bench_midprefill.py bench/599/raw.txt
"""
import asyncio
import json
import random
import statistics
import sys
import time

import httpx

TIER_B = "http://192.168.88.3:8004"
RUNS = 8
WORDS = 9000          # ~12k tokens of prefill, under tier-b's 16384
CUT = 0.4             # the cancel lands at 40% of the measured prefill
POLL_S = 0.005
FLOOR_KIB = 20 * 1024 * 1024
VOCAB = ("garden river lantern copper meadow signal harbor quiet ember violet "
         "thunder marble falcon orchard canyon velvet prairie beacon cobalt ").split()


def key(name: str) -> str:
    """One key from the speech box env file, parsed, never printed."""
    for line in open("/home/ryan/.config/hexapod/speech-box.env", encoding="utf-8"):
        line = line.strip()
        if line.startswith(name + "="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def mem_ok() -> bool:
    for line in open("/proc/meminfo"):
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) >= FLOOR_KIB
    return False


def prompt() -> str:
    rng = random.Random()
    nonce = "%016x" % rng.getrandbits(64)
    return f"[{nonce}] Summarise these notes. " + " ".join(rng.choice(VOCAB) for _ in range(WORDS))


async def running(c: httpx.AsyncClient, h: dict) -> float:
    r = await c.get(f"{TIER_B}/metrics", headers=h, timeout=3)
    for line in r.text.splitlines():
        if line.startswith("vllm:num_requests_running"):
            return float(line.rsplit(" ", 1)[1])
    return -1.0


async def streamed(c: httpx.AsyncClient, h: dict, first: asyncio.Event) -> None:
    body = {"model": "tier-b", "messages": [{"role": "user", "content": prompt()}],
            "max_tokens": 200, "stream": True, "user": "bench599"}
    async with c.stream("POST", f"{TIER_B}/v1/chat/completions", json=body, headers=h,
                        timeout=120) as r:
        async for line in r.aiter_lines():
            if line.startswith("data:") and '"delta"' in line:
                first.set()


async def calibrate(c: httpx.AsyncClient, h: dict) -> float:
    first = asyncio.Event()
    t0 = time.perf_counter()
    task = asyncio.ensure_future(streamed(c, h, first))
    await asyncio.wait_for(first.wait(), 60)
    ttft = time.perf_counter() - t0
    task.cancel()
    try:
        await task
    except BaseException:  # noqa: BLE001
        pass
    return ttft


async def one(c: httpx.AsyncClient, h: dict, ttft: float, out) -> dict:
    base = await running(c, h)
    first = asyncio.Event()
    task = asyncio.ensure_future(streamed(c, h, first))
    await asyncio.sleep(CUT * ttft)
    in_prefill = not first.is_set()
    seen_running = await running(c, h)
    t_cancel = time.perf_counter()
    task.cancel()
    free_ms = None
    while (time.perf_counter() - t_cancel) < 30:
        if await running(c, h) <= base:
            free_ms = (time.perf_counter() - t_cancel) * 1000
            break
        await asyncio.sleep(POLL_S)
    try:
        await task
    except BaseException:  # noqa: BLE001
        pass
    row = {"in_prefill": in_prefill, "cut_s": round(CUT * ttft, 3),
           "running_before": base, "running_at_cut": seen_running,
           "gpu_free_ms": None if free_ms is None else round(free_ms, 1),
           "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    out.write(json.dumps(row) + "\n")
    out.flush()
    await asyncio.sleep(3.0)
    return row


async def main(path: str) -> None:
    h = {"Authorization": f"Bearer {key('VLLM_API_KEY')}"}
    rows = []
    with open(path, "a", encoding="utf-8") as out:
        out.write(f"# bench599 start {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} "
                  f"runs={RUNS} words={WORDS} cut={CUT} poll_s={POLL_S}\n")
        async with httpx.AsyncClient() as c:
            if not mem_ok():
                out.write("# STOP: MemAvailable under 20 GiB\n")
                return
            ttft = await calibrate(c, h)
            out.write(f"# calibration ttft_s={ttft:.3f} (uncached prefill)\n")
            await asyncio.sleep(3.0)
            for _ in range(RUNS):
                if not mem_ok():
                    out.write("# STOP: MemAvailable under 20 GiB\n")
                    break
                rows.append(await one(c, h, ttft, out))
        good = [r["gpu_free_ms"] for r in rows
                if r["in_prefill"] and r["running_at_cut"] > r["running_before"]
                and r["gpu_free_ms"] is not None]
        out.write(f"# mid-prefill gpu_free n={len(good)} median_ms="
                  f"{statistics.median(good) if good else None} min_ms={min(good) if good else None} "
                  f"max_ms={max(good) if good else None}\n")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
