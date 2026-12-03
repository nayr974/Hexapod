"""754 (2): the STT first pass on recorded TTS audio, the "against none" arm.

Planning's ruling (2026-12-03): the repo's TTS WAVs, never a clip of his. That
answers CONTENTION, not accuracy on his voice. The "Tier B in flight" arm needs
Tier B's key, whose read was denied tonight, so it is not run.

The live STT on gx10-2 (ws://192.168.88.3:18801/v1/realtime), on this bench's
OWN socket (never the brain's), one clip at a time, streamed in 20 ms frames at
real time after one `session.update`, then 0.5 s of zeros, then `commit`.
The key is read by a non-executing parser from the STT's own key file and is
never printed. Per clip: audio seconds; the first non-empty delta and every
delta's time from the first audio frame; `commit` -> `completed` ms; the final
text; GPU utilisation sampled before the clip.

usage: python -I stt_bench.py <out.jsonl> <wav>...
"""
import asyncio
import json
import pathlib
import re
import subprocess
import sys
import time
import wave

import numpy as np
import websockets

URL = "ws://192.168.88.3:18801/v1/realtime"
KEY_FILE = pathlib.Path("/home/ryan/.config/hexapod/stt-api-key.yaml")
FRAME_S = 0.02
TAIL_S = 0.5


def key() -> str:
    m = re.search(r'^\s*api-key:\s*"([^"]+)"', KEY_FILE.read_text(), re.M)
    if not m:
        raise SystemExit("no api-key in the key file")
    return m.group(1)


def pcm16k(path: str) -> bytes:
    w = wave.open(path)
    assert w.getnchannels() == 1 and w.getsampwidth() == 2
    x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
    sr = w.getframerate()
    if sr != 16000:
        n = int(len(x) * 16000 / sr)
        x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x)
    return np.clip(x, -32768, 32767).astype(np.int16).tobytes()


def gpu() -> str:
    try:
        return subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu",
                               "--format=csv,noheader,nounits"], capture_output=True,
                              text=True, timeout=5).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


async def one(path: str, k: str) -> dict:
    pcm = pcm16k(path)
    util = gpu()
    ws = await websockets.connect(URL, max_size=None,
                                  additional_headers={"Authorization": f"Bearer {k}"})
    await asyncio.wait_for(ws.recv(), 5)  # session.created
    await ws.send(json.dumps({"type": "session.update", "session": {
        "sample_rate": 16000, "automatic_punctuation": True, "word_timestamps": False}}))
    deltas: list[tuple[float, str]] = []
    done: asyncio.Future = asyncio.get_running_loop().create_future()
    t0 = [None]

    async def read() -> None:
        async for raw in ws:
            if isinstance(raw, bytes):
                continue
            msg = json.loads(raw)
            kind = msg.get("type", "")
            now = time.monotonic()
            if kind.endswith("transcription.delta") and t0[0] is not None:
                if str(msg.get("delta") or ""):
                    deltas.append((round((now - t0[0]) * 1000, 1), msg["delta"]))
            elif kind.endswith("transcription.completed"):
                if not done.done():
                    done.set_result((now, msg.get("transcript", "")))
            elif kind == "error" and not done.done():
                done.set_exception(RuntimeError(str(msg.get("error"))[:200]))

    reader = asyncio.create_task(read())
    step = int(16000 * FRAME_S) * 2
    frames = [pcm[i:i + step] for i in range(0, len(pcm), step)]
    frames += [b"\x00" * step] * int(TAIL_S / FRAME_S)
    t0[0] = time.monotonic()
    for i, fr in enumerate(frames):
        await ws.send(fr)
        wait = t0[0] + (i + 1) * FRAME_S - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
    t_commit = time.monotonic()
    await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
    t_final, text = await asyncio.wait_for(done, 15)
    reader.cancel()
    await ws.close()
    audio_s = len(pcm) / 32000
    return {"clip": path, "audio_s": round(audio_s, 2), "gpu_util_before": util,
            "first_delta_ms": deltas[0][0] if deltas else None,
            "deltas": len(deltas), "delta_ms": [d[0] for d in deltas],
            "send_overrun_ms": round((t_commit - t0[0] - len(frames) * FRAME_S) * 1000, 1),
            "commit_to_final_ms": round((t_final - t_commit) * 1000, 1), "final": text}


async def main() -> None:
    k = key()
    with open(sys.argv[1], "w") as out:
        for path in sys.argv[2:]:
            try:
                row = await one(path, k)
            except Exception as exc:  # noqa: BLE001 - a failure is a row
                row = {"clip": path, "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
            out.write(json.dumps(row) + "\n")
            out.flush()


if __name__ == "__main__":
    asyncio.run(main())
