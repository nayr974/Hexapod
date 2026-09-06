#!/usr/bin/env python3
"""Feed one recorded WAV to the voice gateway and time the whole chain.

Task 09 Part C.7. Speaks the Pi's side of `docs/contracts/voice-protocol-v1.md`
on one socket: binary LE PCM16 16 kHz up in 80 ms chunks at real time, JSON
control both ways, 24 kHz PCM down.

    uv run bench/09/partC/smoke_client.py <wav> --url ws://127.0.0.1:18893/v1/realtime \
        --token <token> --drive --tail-ms 1200

`--tail-ms` is silence appended after the clip. Some LibriSpeech utterances
end at the last word and leave no trailing silence (task 04 Part E), so
without it Silero never sees the gap that turn-end path 1 needs and the turn
would end by a timer instead.

**End of speech is the last sample with energy, not the last sample.** Some
clips carry up to a second of room tone after the last word, and the gateway
correctly ends the turn on that, so stamping "end of speech" at the end of
the file would credit the gateway with a negative latency. The client finds
the last 20 ms window above 1 % of the clip's peak and stamps end of speech
there; the end of the file is reported too, as the other reading.

Everything is stdlib except `websockets`, which is already in the workspace
and is what `bench/09/partB/ws_probe.py` uses.
"""
from __future__ import annotations

import argparse
import array
import asyncio
import json
import sys
import time
import wave

import websockets


def last_energy_s(pcm: bytes, sr: int, *, window_ms: int = 20, frac: float = 0.01) -> float:
    """Seconds to the last 20 ms window above `frac` of the clip's peak."""
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) - (len(pcm) % 2)])
    if sys.byteorder == "big":
        samples.byteswap()
    peak = max((abs(v) for v in samples), default=0)
    if peak == 0:
        return len(samples) / sr
    floor = peak * frac
    window = max(1, int(sr * window_ms / 1000))
    last = 0
    for start in range(0, len(samples) - window + 1, window):
        if max(abs(v) for v in samples[start : start + window]) >= floor:
            last = start + window
    return last / sr


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("--url", default="ws://127.0.0.1:18893/v1/realtime")
    ap.add_argument("--token", default="")
    ap.add_argument("--chunk-ms", type=int, default=80)
    ap.add_argument("--tail-ms", type=int, default=1200)
    ap.add_argument("--drive", action="store_true")
    ap.add_argument("--timeout", type=float, default=90.0)
    args = ap.parse_args()

    with wave.open(args.wav, "rb") as w:
        assert w.getsampwidth() == 2 and w.getnchannels() == 1, "want mono PCM16"
        sr = w.getframerate()
        pcm = w.readframes(w.getnframes())
    assert sr == 16000, f"the up-path is 16 kHz (contract 2.1), got {sr}"
    step = int(sr * args.chunk_ms / 1000) * 2
    tail = b"\x00\x00" * int(sr * args.tail_ms / 1000)
    speech_s = last_energy_s(pcm, sr)

    url = args.url + ("?" if "?" not in args.url else "&")
    url += f"drive={'1' if args.drive else '0'}"
    if args.token:
        url += f"&token={args.token}"
    headers = {"Authorization": f"Bearer {args.token}"} if args.token else {}

    print(f"# {args.wav}: {len(pcm) / 2 / sr:.2f} s ({speech_s:.2f} s to the last "
          f"energy), {args.chunk_ms} ms chunks, {args.tail_ms} ms tail, "
          f"drive={args.drive}")
    t0 = time.monotonic()
    marks: dict[str, float] = {}
    partials: list[tuple[float, str]] = []
    finals: list[tuple[float, str]] = []
    audio_bytes = 0
    audio_frames = 0
    counts = {"audio.start": 0, "audio.end": 0, "audio.cancelled": 0}
    done = asyncio.Event()
    end_of_speech = 0.0

    async with websockets.connect(url, additional_headers=headers, max_size=None) as ws:
        async def reader() -> None:
            nonlocal audio_bytes, audio_frames
            async for raw in ws:
                now = time.monotonic() - t0
                if isinstance(raw, (bytes, bytearray)):
                    audio_bytes += len(raw)
                    audio_frames += 1
                    marks.setdefault("first_audio", now)
                    marks["last_audio"] = now
                    continue
                msg = json.loads(raw)
                kind = msg.get("type")
                if kind == "partial":
                    partials.append((now, msg["text"]))
                    marks.setdefault("first_partial", now)
                    print(f"  {now:7.3f}s  partial   {msg['text']!r}")
                    continue
                print(f"  {now:7.3f}s  {kind:16s} "
                      f"{json.dumps({k: v for k, v in msg.items() if k != 'type'})}")
                marks.setdefault(kind, now)
                if kind in counts:
                    counts[kind] += 1
                if kind == "final":
                    finals.append((now, msg.get("text", "")))
                    marks["final_text"] = msg.get("text", "")
                if kind in ("audio.end", "audio.cancelled"):
                    marks["last_audio_end"] = now
                if kind == "error":
                    done.set()

        task = asyncio.create_task(reader())
        start = time.monotonic()
        fed = 0.0
        for off in range(0, len(pcm), step):
            chunk = pcm[off:off + step]
            await ws.send(chunk)
            fed += len(chunk) / 2 / sr
            slack = start + fed - time.monotonic()
            if slack > 0:
                await asyncio.sleep(slack)
        end_of_speech = time.monotonic() - t0
        print(f"  {end_of_speech:7.3f}s  <end of speech, {fed:.2f} s fed>")
        for off in range(0, len(tail), step):
            chunk = tail[off:off + step]
            await ws.send(chunk)
            fed += len(chunk) / 2 / sr
            slack = start + fed - time.monotonic()
            if slack > 0:
                await asyncio.sleep(slack)
        # Keep the microphone open, as the Pi does, until the reply is spoken.
        deadline = time.monotonic() + args.timeout
        while time.monotonic() < deadline:
            # The utterance is over when every started clause has terminated
            # (contract 5.4-5.6: one audio.end or audio.cancelled per
            # audio.start) and nothing new has arrived for a while.
            pending = counts["audio.start"] - counts["audio.end"] - counts["audio.cancelled"]
            idle = time.monotonic() - t0 - marks.get("last_audio", 0.0)
            if counts["audio.start"] and pending == 0 and idle > 2.0:
                break
            await ws.send(b"\x00\x00" * int(sr * args.chunk_ms / 1000))
            await asyncio.sleep(args.chunk_ms / 1000)
        task.cancel()

    eos = end_of_speech - (len(pcm) / 2 / sr - speech_s)

    def rel(key: str) -> str:
        value = marks.get(key)
        return "-" if not isinstance(value, float) else f"{value - eos:+.3f}s"

    print("\n# timings, relative to END OF SPEECH (last energy in the clip)")
    print(f"#   end of speech at t+{eos:.3f}s, end of file at t+{end_of_speech:.3f}s; "
          f"{len(partials)} partials")
    print(f"#   first partial            {rel('first_partial')}")
    print(f"#   final                    {rel('final')}")
    print(f"#   turn_end                 {rel('turn_end')}")
    print(f"#   audio.start              {rel('audio.start')}")
    print(f"#   FIRST AUDIO              {rel('first_audio')}")
    print(f"#   last audio               {rel('last_audio')}")
    print(f"#   last audio.end           {rel('last_audio_end')}")
    print(f"#   audio: {audio_frames} frames, {audio_bytes} B = "
          f"{audio_bytes / 2 / 24000:.2f} s at 24 kHz")
    print(f"#   accounting: {counts['audio.start']} audio.start, "
          f"{counts['audio.end']} audio.end, {counts['audio.cancelled']} audio.cancelled")
    for i, (when, text) in enumerate(finals):
        print(f"#   turn {i + 1}: final at t+{when:.3f}s ({when - eos:+.3f}s) {text!r}")
    if len(finals) > 1:
        print("#   NOTE: the clip held more than one utterance and the endpointer "
              "split it; the numbers above are anchored on the FIRST final.")
    return 0 if "final" in marks else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
