"""490 (2) bench: TTS first byte cold vs after three barge cancels in 12 s.

Uses the brain's own Qwen3TtsEngine.stream() and cancels the task iterating it,
as the session's tts_cancel does. Audio is discarded in memory; nothing plays.
Bench only: no session, no store, no robot. Key read from env files by a
non-executing parser; only its name is printed. 11 requests at the defaults.

Run from a worktree W on gx10-2 (check gx10-1 /health gates.asleep first):
  PYTHONPATH=$W/brain/src:$W/mind/src:$W/body/src:$W/perception/src \
  UV_PROJECT_ENVIRONMENT=/home/ryan/repos/Hexapod/.venv UV_NO_SYNC=1 \
  uv run python $W/bench/490/gx10-2/tts_barge_bench.py
The service side of each request is in ~/.local/state/hexapod/log/tts-qwen3-vc.log
(tts.accepted / tts.lock_acquired / tts.cancelled / tts.finished).
"""
import argparse, asyncio, os, time
from pathlib import Path

from brain.gateway_voice.tts import Qwen3TtsEngine

ENV_FILES = ["/home/ryan/repos/Hexapod/deploy/gx10-2/box.env",
             str(Path.home() / ".config/hexapod/speech-box.env")]
SHORT = "Sure, I can tell you that."
LONG = ("Well, that is a long story, and it started a few years ago when I first "
        "learned to walk on six legs, which was harder than you might think, because "
        "every leg wanted to go its own way and none of them listened to me at all.")


def read_key(name="TTS_API_KEY"):
    for f in ENV_FILES:
        try:
            for line in Path(f).read_text().splitlines():
                line = line.strip()
                if line.startswith("export "):
                    line = line[7:]
                if line.startswith(name + "="):
                    v = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if v:
                        print(f"key {name}: found in {f}")
                        return v
        except OSError:
            pass
    print(f"key {name}: not found")
    return ""


async def first_byte(eng, text, cancel_after_ms=None):
    """ms to the first PCM byte; drains (or cancels cancel_after_ms after it)."""
    t0 = time.perf_counter()
    fb = asyncio.get_running_loop().create_future()
    total = 0

    async def run():
        nonlocal total
        async for pcm in eng.stream(text):
            if not fb.done():
                fb.set_result((time.perf_counter() - t0) * 1000)
            total += len(pcm)

    task = asyncio.create_task(run())
    ms = await asyncio.wait_for(asyncio.shield(fb), 60)
    if cancel_after_ms is None:
        await task
        return ms, total, (time.perf_counter() - t0) * 1000
    await asyncio.sleep(cancel_after_ms / 1000)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    return ms, total, None


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://192.168.88.3:8013")
    ap.add_argument("--cold", type=int, default=3)
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--gap", type=float, default=3.5, help="s between barge starts")
    ap.add_argument("--after", type=float, default=1.3, help="s from 3rd cancel to start")
    a = ap.parse_args()
    eng = Qwen3TtsEngine(url=a.url, api_key=read_key())
    print("health", await eng.health())
    for i in range(a.cold):
        ms, n, tot = await first_byte(eng, SHORT)
        print(f"cold {i}: first_byte_ms={ms:.0f} bytes={n} total_ms={tot:.0f}", flush=True)
        await asyncio.sleep(4)
    for r in range(a.rounds):
        t_round = time.perf_counter()
        for k in range(3):
            ms, n, _ = await first_byte(eng, LONG, cancel_after_ms=250)
            print(f"round {r} barge {k}: first_byte_ms={ms:.0f} cancelled at +250 ms "
                  f"t={time.perf_counter()-t_round:.1f}s", flush=True)
            if k < 2:
                await asyncio.sleep(a.gap)
        await asyncio.sleep(a.after)
        ms, n, tot = await first_byte(eng, SHORT)
        print(f"round {r} AFTER 3 CANCELS ({time.perf_counter()-t_round:.1f}s in round): "
              f"first_byte_ms={ms:.0f} total_ms={tot:.0f}", flush=True)
        await asyncio.sleep(15)
    await eng.aclose()

asyncio.run(main())
