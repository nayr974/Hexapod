"""860 STT arm: the load, run in a second container on the bench's own netns.

Every 10 s for BENCH_SECONDS: one utterance streamed over the WebSocket
(/v1/realtime, PCM16 in 100 ms frames, commit, wait for the final) to the
streaming engine on 127.0.0.1:18891 (as the voice gateway does), then the same
WAV POSTed to the second pass on 127.0.0.1:18894 /v1/audio/transcriptions.
The key is a bench key, not the live one.
"""
import asyncio
import json
import os
import sys
import time
import wave

import httpx
import websockets

KEY = "bench860"
wav_path = sys.argv[1]
seconds = float(os.environ.get("BENCH_SECONDS", "900"))
with wave.open(wav_path, "rb") as w:
    rate = w.getframerate()
    pcm = w.readframes(w.getnframes())
wav_bytes = open(wav_path, "rb").read()


async def wait_ready(url: str) -> None:
    async with httpx.AsyncClient() as c:
        for _ in range(300):
            try:
                if (await c.get(url, timeout=2)).status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            await asyncio.sleep(1)
    raise SystemExit(f"not ready: {url}")


async def one_ws() -> str:
    uri = f"ws://127.0.0.1:18891/v1/realtime?api_key={KEY}"
    async with websockets.connect(uri, max_size=None) as ws:
        await ws.recv()
        await ws.send(json.dumps({"type": "session.update", "session": {"sample_rate": rate}}))
        step = rate // 10 * 2
        for i in range(0, len(pcm), step):
            await ws.send(pcm[i:i + step])
            await asyncio.sleep(0.1)
        await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
        while True:
            ev = json.loads(await asyncio.wait_for(ws.recv(), 30))
            if ev.get("type", "").endswith(".completed"):
                return ev.get("transcript") or ev.get("text") or ""


async def main() -> None:
    await wait_ready("http://127.0.0.1:18891/health")
    await wait_ready("http://127.0.0.1:18894/health")
    print(time.strftime("%H:%M:%SZ", time.gmtime()), "both ready", flush=True)
    t0 = time.monotonic()
    n_ws = n_post = errs = 0
    async with httpx.AsyncClient() as c:
        while time.monotonic() - t0 < seconds:
            try:
                text = await one_ws()
                n_ws += 1
                r = await c.post("http://127.0.0.1:18894/v1/audio/transcriptions",
                                 headers={"Authorization": f"Bearer {KEY}"},
                                 files={"file": ("u.wav", wav_bytes, "audio/wav")}, timeout=60)
                r.raise_for_status()
                n_post += 1
                if n_ws == 1:
                    print("ws:", text[:80], "| post:", r.json().get("text", "")[:80], flush=True)
            except Exception as exc:  # noqa: BLE001 -- a bench counts failures
                errs += 1
                print("error", type(exc).__name__, str(exc)[:120], flush=True)
            await asyncio.sleep(10)
    print("ws", n_ws, "post", n_post, "errors", errs,
          "seconds", round(time.monotonic() - t0, 1), flush=True)


asyncio.run(main())
