#!/usr/bin/env python3
"""Does the STT service accept the gateway's new `session.update`, and what
does it answer with? Task 34 D.2, gx10-1.

**No audio is sent.** One WebSocket, the exact `session.update` the gateway
now builds (`NemoSpeechWsEngine.session_update`), whatever comes back inside a
short window, then close. The question is narrow and could not be answered by
reading: `api.md` says the update is "answered with `session.updated`" and
does NOT say whether that reply echoes the session, and the gateway's
acceptance record wants to resolve at open when it can rather than waiting for
the first turn's words.

    uv run python bench/34/gx10-1/session_update_probe.py [--seconds 2]

The key is read from `~/.config/hexapod/brain.env` and never printed.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "brain" / "src"))
from brain.gateway_voice.stt import NemoSpeechWsEngine  # noqa: E402


def env(path: pathlib.Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            out[key.strip()] = value.strip()
    return out


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=2.0)
    a = ap.parse_args()
    conf = env(pathlib.Path(os.path.expanduser("~/.config/hexapod/brain.env")))
    engine = NemoSpeechWsEngine(
        url=conf.get("BRAIN_VOICE_STT_URL", ""),
        api_key=conf.get("BRAIN_VOICE_STT_KEY", ""),
        diarization=True,
    )
    import websockets

    url, headers = engine.authorized()
    update = engine.session_update()
    print(f"# url {engine.url}   auth header: {'yes' if headers else 'no'}")
    print(f"# sending {json.dumps(update)}")
    async with websockets.connect(url, max_size=None,
                                  additional_headers=headers or None) as ws:
        seen: list[str] = []

        async def reader() -> None:
            async for raw in ws:
                if isinstance(raw, (bytes, bytearray)):
                    continue
                seen.append(raw)

        task = asyncio.create_task(reader())
        await ws.send(json.dumps(update))
        await asyncio.sleep(a.seconds)
        task.cancel()
    print(f"# {len(seen)} message(s) in {a.seconds:.1f} s, no audio sent")
    for raw in seen:
        print("   ", raw[:400])
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
