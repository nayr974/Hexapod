#!/usr/bin/env python3
"""Probe NeMo-Speech.cpp's WebSocket /v1/realtime the way the voice gateway will.

Task 09 Part B. Feeds one 16 kHz mono PCM16 WAV to the STT unit at real time in
80 ms chunks (the chunk the task 04 harness used), prints every server event with
the wall time since the first byte and the audio time fed so far, then sends
input_audio_buffer.commit and waits for the final.

    uv run bench/09/partB/ws_probe.py <wav> [--url ws://127.0.0.1:18801/v1/realtime]
                                            [--chunk-ms 80] [--no-pace]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
import wave

import websockets


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("--url", default="ws://127.0.0.1:18801/v1/realtime")
    ap.add_argument("--chunk-ms", type=int, default=80)
    ap.add_argument("--no-pace", action="store_true", help="feed as fast as possible")
    args = ap.parse_args()

    with wave.open(args.wav, "rb") as w:
        assert w.getsampwidth() == 2 and w.getnchannels() == 1, "want mono PCM16"
        sr = w.getframerate()
        pcm = w.readframes(w.getnframes())
    audio_s = len(pcm) / 2 / sr
    step = int(sr * args.chunk_ms / 1000) * 2
    print(f"# {args.wav}: {sr} Hz, {audio_s:.2f} s, {len(pcm)} B, "
          f"{args.chunk_ms} ms chunks ({step} B), pace={not args.no_pace}")

    events: list[tuple[float, float, str, str]] = []
    t0 = time.monotonic()
    fed = 0.0
    done = asyncio.Event()

    async with websockets.connect(args.url, max_size=None) as ws:
        async def reader() -> None:
            async for raw in ws:
                if isinstance(raw, bytes):
                    print(f"  {time.monotonic()-t0:7.3f}s  <binary {len(raw)} B>")
                    continue
                msg = json.loads(raw)
                typ = msg.get("type", "?")
                text = (msg.get("delta") or msg.get("transcript")
                        or (msg.get("error") or {}).get("message") or "")
                if isinstance(text, dict):
                    text = json.dumps(text)
                events.append((time.monotonic() - t0, fed, typ, text))
                print(f"  {time.monotonic()-t0:7.3f}s  fed={fed:6.2f}s  {typ:58s} {text!r}")
                if typ in ("conversation.item.input_audio_transcription.completed",
                           "error"):
                    done.set()

        rt = asyncio.create_task(reader())
        # 1. session.update before the first audio frame.
        await ws.send(json.dumps({
            "type": "session.update",
            "session": {"sample_rate": sr, "automatic_punctuation": True,
                        "word_timestamps": True},
        }))
        await asyncio.sleep(0.2)

        # 2. binary little-endian PCM16 frames, paced at real time.
        start = time.monotonic()
        for off in range(0, len(pcm), step):
            chunk = pcm[off:off + step]
            await ws.send(chunk)
            fed += len(chunk) / 2 / sr
            if not args.no_pace:
                slack = start + fed - time.monotonic()
                if slack > 0:
                    await asyncio.sleep(slack)
        end_of_speech = time.monotonic() - t0
        print(f"  {end_of_speech:7.3f}s  <end of audio, {fed:.2f} s fed>")

        # 3. commit -> the final.
        await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
        t_commit = time.monotonic() - t0
        print(f"  {t_commit:7.3f}s  -> input_audio_buffer.commit")
        try:
            await asyncio.wait_for(done.wait(), timeout=15)
        except TimeoutError:
            print("  TIMEOUT waiting for the final", file=sys.stderr)
        rt.cancel()

    partials = [e for e in events if e[2].endswith("transcription.delta")]
    finals = [e for e in events if e[2].endswith("transcription.completed")]
    print(f"\n# {len(partials)} partials, {len(finals)} finals")
    if partials:
        lags = [e[0] - e[1] for e in partials]
        lags.sort()
        p50 = lags[len(lags) // 2]
        p95 = lags[min(len(lags) - 1, int(0.95 * len(lags)))]
        print(f"# partial lag vs audio fed: p50 {p50:.3f}s  p95 {p95:.3f}s  "
              f"max {lags[-1]:.3f}s  (n={len(lags)})")
    if finals:
        print(f"# final at t+{finals[-1][0]:.3f}s = "
              f"{finals[-1][0]-end_of_speech:.3f}s after end of speech, "
              f"{finals[-1][0]-t_commit:.3f}s after commit")
        print(f"# transcript: {finals[-1][3]!r}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
