#!/usr/bin/env python3
"""Task 10 Part C.2: one real spoken-shaped turn, from the GX10, without Ryan.

Opens a **microphone** socket on the deployed gateway with `?drive=1`, streams
one LibriSpeech utterance at real time, and lets the gateway endpoint it and
submit the turn. Nothing about the reply happens here: the reply is spoken by
the **robot's** per-reply TTS socket, which the Pi opens on the first
`assistant_delta` it sees over `/robot` and which -- with
`TTS_DRIVEN_BY_GATEWAY=true` -- carries `{"type":"tts","driven":true}` and no
text at all. This script's only job is to be the mouth.

Why it closes its own socket a moment after `turn_end`
------------------------------------------------------
A `?drive=1` socket is *both* halves of contract 4.2: its `final` becomes the
`chat.send` **and** it speaks the reply itself
(`gateway_voice/session.py:_emit_final` -> `submit_turn`, and `_pump_brain` ->
`_on_delta` -> `_speak_clause`). Left open it would synthesise the same reply a
second time, concurrently with the robot's driven socket, on the one TTS
container -- which task 10 Part C already measured as the contended resource
(3.55 s to first chunk while Tier A decodes, against 0.6 s idle). That would
not invalidate the *shape* being verified, but it would corrupt every timing in
it and could starve the robot's playback.

So: submit, then get out of the way. `--close-after` seconds after `turn_end`
the socket closes, which unregisters its hub client and cancels its own TTS,
and leaves exactly one speaker on the session. The run is **not** affected --
`engine.submit()` has already handed the `Turn` to the run engine, the deltas
go to the hub either way, and the per-session `RunObserver` the driven socket
attaches to is reference-counted by the robot's own long-lived microphone
socket (`gateway_voice/driven.py`), not by this one. The default grace is
comfortably after the `user_message_ack` (~2 ms in the C.2 smoke) and
comfortably before the first clause (~1.2-2.1 s), so in practice this socket
never sends the engine anything.

The token is read in-process from ~/.config/hexapod/brain.env and is never
printed, logged or put in the URL: it goes on the handshake as
`Authorization: Bearer`, contract section 1's first carrier.

    .venv/bin/python bench/10/partC/drive_one_turn.py \
        ~/corpora/librispeech/wav/4077-13751-0019.wav
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import pathlib
import sys
import time
import wave

import websockets

BRAIN_ENV = pathlib.Path.home() / ".config" / "hexapod" / "brain.env"
CHUNK_MS = 80
UP_RATE = 16000  # contract 2.1: PCM16LE mono, undeclared on the wire


def read_voice_token(path: pathlib.Path) -> str:
    """`BRAIN_VOICE_TOKEN`, else `BRAIN_TOKEN` -- the gateway's own fallback
    order (`gateway_voice/config.py`). Returned, never printed."""
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip("'\"")
    token = values.get("BRAIN_VOICE_TOKEN") or values.get("BRAIN_TOKEN") or ""
    if not token:
        sys.exit(f"no BRAIN_VOICE_TOKEN or BRAIN_TOKEN in {path}")
    return token


def load_pcm(path: pathlib.Path) -> bytes:
    with wave.open(str(path)) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (UP_RATE, 1, 2):
            sys.exit(
                f"{path}: need 16 kHz mono PCM16, got {w.getframerate()} Hz "
                f"ch{w.getnchannels()} width{w.getsampwidth()}"
            )
        return w.readframes(w.getnframes())


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("wav", type=pathlib.Path)
    ap.add_argument("--url", default="ws://127.0.0.1:18800/v1/realtime?session=reachy&drive=1")
    ap.add_argument("--silence-s", type=float, default=1.0)
    ap.add_argument("--close-after", type=float, default=1.0,
                    help="seconds after turn_end before this socket closes")
    ap.add_argument("--deadline-s", type=float, default=30.0)
    args = ap.parse_args()

    token = read_voice_token(BRAIN_ENV)
    pcm = load_pcm(args.wav)
    step = UP_RATE * CHUNK_MS // 1000 * 2  # bytes per 80 ms chunk
    silence = b"\x00" * step

    print(f"wav          {args.wav}")
    print(f"pcm          {len(pcm)} bytes = {len(pcm)/2/UP_RATE:.3f} s at {UP_RATE} Hz")
    print(f"url          {args.url}")
    print(f"auth         Authorization: Bearer <masked:{len(token)} chars>  (never in the URL)")
    print(f"chunks       {CHUNK_MS} ms ({step} bytes) at real time, then {args.silence_s:.1f} s of silence")
    print()

    events: list[tuple[float, str]] = []
    got_turn_end = asyncio.Event()
    binary_frames = 0
    audio_bytes = 0
    wall0 = time.time()

    async with websockets.connect(
        args.url, additional_headers={"Authorization": f"Bearer {token}"},
        max_size=None,
    ) as ws:
        t0 = time.monotonic()

        def mark(label: str) -> float:
            ms = (time.monotonic() - t0) * 1000.0
            events.append((ms, label))
            print(f"  {ms:9.1f} ms  {label}")
            return ms

        mark("socket open")

        async def reader() -> None:
            nonlocal binary_frames, audio_bytes
            async for message in ws:
                if isinstance(message, bytes):
                    binary_frames += 1
                    audio_bytes += len(message)
                    continue
                frame = json.loads(message)
                kind = frame.get("type")
                if kind == "partial":
                    mark(f"partial   {frame.get('text')!r}")
                elif kind == "final":
                    mark(f"FINAL     {frame.get('text')!r}")
                elif kind == "turn_end":
                    mark("turn_end")
                    got_turn_end.set()
                else:
                    mark(f"{kind}  {json.dumps({k: v for k, v in frame.items() if k != 'type'})}")

        rx = asyncio.create_task(reader())

        mark("speech start (first chunk sent)")
        sent = 0
        next_at = time.monotonic()
        while sent < len(pcm):
            await ws.send(pcm[sent:sent + step])
            sent += step
            next_at += CHUNK_MS / 1000.0
            delay = next_at - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
        speech_end_ms = mark("speech end (last speech chunk sent)")

        n_sil = int(round(args.silence_s * 1000 / CHUNK_MS))
        for _ in range(n_sil):
            await ws.send(silence)
            next_at += CHUNK_MS / 1000.0
            delay = next_at - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
        mark(f"silence end ({n_sil} chunks)")

        try:
            await asyncio.wait_for(got_turn_end.wait(), timeout=args.deadline_s)
        except TimeoutError:
            mark(f"NO turn_end within {args.deadline_s:.0f} s")
        else:
            await asyncio.sleep(args.close_after)
            mark(f"closing (grace {args.close_after:.1f} s after turn_end)")

        rx.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await rx

    print()
    print(f"binary frames received on THIS socket: {binary_frames} ({audio_bytes} bytes)")
    print("  -- 0 is the intended result: this socket submitted the turn and left before")
    print("     the cutter handed it a clause, so the robot's driven socket is the only")
    print("     speaker and the only load on the TTS engine.")
    print()
    print(f"wall clock at socket open: {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(wall0))}")
    print(f"speech end at wall clock:  "
          f"{time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(wall0 + speech_end_ms / 1000))}"
          f".{int((wall0 + speech_end_ms / 1000) % 1 * 1000):03d}Z")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
