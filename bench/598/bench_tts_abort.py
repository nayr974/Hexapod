"""BRIEF 598 bench (decision 215), gx10-2 as a CLIENT only, light.

TTS first byte (POST /v1/audio/speech, pcm, streamed; request -> first byte)
while a Tier B completion is in flight, with and without aborting that
completion (client disconnect) at the moment the TTS request goes. Arms
alternate per pair. Also: after each abort, the time until vLLM's
`vllm:num_requests_running` is back to what it read before the call
(the GPU-free time). Stops if MemAvailable < 20 GiB. No session of the
robot's; the Tier B request carries user=bench598.

Run: systemd-run --user --unit=bench598 --collect -p WorkingDirectory=<wt> \
  <venv>/bin/python bench/598/bench_tts_abort.py bench/598/raw.txt
"""
import asyncio
import json
import statistics
import sys
import time

import httpx

TIER_B = "http://192.168.88.3:8004"
TTS = "http://192.168.88.3:8013"
PAIRS = 8
TEXT = "Hello there, this is a short bench line for the speech engine."
PROMPT = ("You are summarising a long day of notes. " * 700)  # ~6k tokens of prefill
LEAD_S = 0.30   # the Tier B call is this far in when the reply's TTS request goes
FLOOR_KIB = 20 * 1024 * 1024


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


async def running(c: httpx.AsyncClient, h: dict) -> float:
    r = await c.get(f"{TIER_B}/metrics", headers=h, timeout=3)
    for line in r.text.splitlines():
        if line.startswith("vllm:num_requests_running"):
            return float(line.rsplit(" ", 1)[1])
    return -1.0


TTS_H: dict = {}


async def tts_first_byte(c: httpx.AsyncClient) -> float:
    t0 = time.perf_counter()
    async with c.stream("POST", f"{TTS}/v1/audio/speech", timeout=30, headers=TTS_H, json={
            "model": "tts-1", "input": TEXT, "voice": "ref_voice",
            "response_format": "pcm"}) as r:
        if r.status_code != 200:
            raise RuntimeError(f"TTS answered {r.status_code}")
        async for chunk in r.aiter_bytes():
            if chunk:
                fb = (time.perf_counter() - t0) * 1000
                break
        else:
            fb = float("nan")
    return fb


async def one(c: httpx.AsyncClient, h: dict, abort: bool, out) -> dict:
    base = await running(c, h)
    body = {"model": "tier-b", "messages": [{"role": "user", "content": PROMPT}],
            "max_tokens": 300, "user": "bench598"}
    call = asyncio.ensure_future(c.post(f"{TIER_B}/v1/chat/completions", json=body,
                                        headers=h, timeout=120))
    await asyncio.sleep(LEAD_S)
    free_ms = None
    if abort:
        t_cancel = time.perf_counter()
        call.cancel()
        fb_task = asyncio.ensure_future(tts_first_byte(c))
        while (time.perf_counter() - t_cancel) < 30:
            if await running(c, h) <= base:
                free_ms = (time.perf_counter() - t_cancel) * 1000
                break
            await asyncio.sleep(0.05)
        fb = await fb_task
    else:
        fb = await tts_first_byte(c)
        call.cancel()   # the bench does not keep the GPU busy past the measurement
    try:
        await call
    except BaseException:  # noqa: BLE001
        pass
    row = {"abort": abort, "tts_first_byte_ms": round(fb, 1), "gpu_free_ms":
           None if free_ms is None else round(free_ms, 1), "running_before": base,
           "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    out.write(json.dumps(row) + "\n")
    out.flush()
    await asyncio.sleep(3.0)   # let the box settle between arms
    return row


async def main(path: str) -> None:
    h = {"Authorization": f"Bearer {key('VLLM_API_KEY')}"}
    TTS_H["Authorization"] = f"Bearer {key('TTS_API_KEY')}"
    rows = []
    with open(path, "a", encoding="utf-8") as out:
        out.write(f"# bench598 start {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} "
                  f"pairs={PAIRS} lead_s={LEAD_S} prompt_chars={len(PROMPT)}\n")
        async with httpx.AsyncClient() as c:
            for i in range(PAIRS):
                for abort in ((False, True) if i % 2 == 0 else (True, False)):
                    if not mem_ok():
                        out.write("# STOP: MemAvailable under 20 GiB\n")
                        return
                    rows.append(await one(c, h, abort, out))
        for arm in (False, True):
            fbs = [r["tts_first_byte_ms"] for r in rows if r["abort"] is arm]
            out.write(f"# abort={arm} n={len(fbs)} median_tts_first_byte_ms="
                      f"{statistics.median(fbs) if fbs else None}\n")
        frees = [r["gpu_free_ms"] for r in rows if r["abort"] and r["gpu_free_ms"] is not None]
        out.write(f"# gpu_free n={len(frees)} median_ms="
                  f"{statistics.median(frees) if frees else None} max_ms={max(frees) if frees else None}\n")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
