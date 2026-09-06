#!/usr/bin/env python3
"""Two turns on ONE NeMo-Speech.cpp /v1/realtime socket.

Task 09 Part B. The Pi holds one STT socket for the whole conversation, so the
gateway needs to know whether the socket survives input_audio_buffer.commit and
whether the second turn's transcript is clean of the first's. Feeds wav A,
commits, waits for the final, feeds wav B, commits, waits for the final --
all without reconnecting.
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
import wave

import websockets

URL = "ws://127.0.0.1:18801/v1/realtime"


def load(path: str) -> tuple[bytes, int]:
    with wave.open(path, "rb") as w:
        return w.readframes(w.getnframes()), w.getframerate()


async def main() -> int:
    wavs = sys.argv[1:3]
    t0 = time.monotonic()
    finals: asyncio.Queue = asyncio.Queue()

    async with websockets.connect(URL, max_size=None) as ws:
        async def reader() -> None:
            async for raw in ws:
                if isinstance(raw, bytes):
                    continue
                m = json.loads(raw)
                t = m.get("type", "?")
                if t.endswith(".delta"):
                    continue
                print(f"  {time.monotonic()-t0:7.3f}s  {t:58s} "
                      f"{(m.get('transcript') or m.get('error') or '')!r}")
                if t.endswith("transcription.completed"):
                    await finals.put(m.get("transcript", ""))
                if t == "error":
                    await finals.put(None)

        rt = asyncio.create_task(reader())
        for n, path in enumerate(wavs, 1):
            pcm, sr = load(path)
            step = int(sr * 0.08) * 2
            print(f"--- turn {n}: {path} ({len(pcm)/2/sr:.2f} s) ---")
            start = time.monotonic()
            fed = 0.0
            for off in range(0, len(pcm), step):
                await ws.send(pcm[off:off + step])
                fed += len(pcm[off:off + step]) / 2 / sr
                slack = start + fed - time.monotonic()
                if slack > 0:
                    await asyncio.sleep(slack)
            eos = time.monotonic()
            await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
            try:
                text = await asyncio.wait_for(finals.get(), timeout=15)
            except TimeoutError:
                print(f"  turn {n}: TIMEOUT waiting for the final")
                break
            print(f"  turn {n} final {time.monotonic()-eos:.3f}s after end of "
                  f"speech: {text!r}")
        rt.cancel()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
