#!/usr/bin/env python3
"""Hold one silent voice socket open on a probe session, so a `/robot` text
turn on that session takes the pacing path.

WHY THIS EXISTS. `turn/engine.py:677` takes the paced/hold path only when the
session has a `SpeechProgress` attached, and `pacing.py` attaches one per
SESSION from the first voice socket that could lead to speech
(`gateway_voice/session.py:282-294` -> `driven.RunObservers.acquire` ->
`RunObserver.start`). A text-only `/robot` turn therefore degrades to
continuous decode and writes NO `decode_pacing` ledger row -- which is why the
first flip probes (`flip/probe.txt`) could not show the mode the process was
running in. This opens the missing socket, and nothing else.

It is deliberately inert:

* `?speak=0&drive=0` -- `session.py:_speaks` is then False, so this socket
  submits no turn and synthesises no audio. No TTS request is made and the
  robot is not involved: the Pi is on session `reachy` and this connects on
  `--session` (default `addendum-probe`).
* no binary frame is ever sent, so the lazy STT session (task 10 Part A.2) is
  never opened.

So the only effect on the brain is the `SpeechProgress` the observer attaches
for the probe session. With no speaker, `note_first_audio_sent` is never
called and `first_clause_hold`'s hold ends on its `hold_max_s` cap --
`hold_release: "cap"`, which is the honest reading for a session nobody is
speaking to.

    uv run python bench/11/addendum/flip/voice_hold.py --session addendum-probe &
    # ... run the probe turn ... then stop it BY PID:
    kill <pid>
"""
from __future__ import annotations

import argparse
import asyncio
import json
import pathlib
import time

import websockets

ENV_FILE = "~/.config/hexapod/brain.env"


def token(env_file: str) -> str:
    """`BRAIN_VOICE_TOKEN`, else `BRAIN_TOKEN` (`gateway_voice/config.py:112`).

    Read the way `bench/11/partF/one_turn.py` reads it, and never printed.
    """
    path = pathlib.Path(env_file).expanduser()
    found = {"BRAIN_VOICE_TOKEN": "", "BRAIN_TOKEN": ""}
    if path.is_file():
        for line in path.read_text().splitlines():
            line = line.strip()
            for key in found:
                if line.startswith(f"{key}="):
                    found[key] = line.split("=", 1)[1].strip().strip('"').strip("'")
    return found["BRAIN_VOICE_TOKEN"] or found["BRAIN_TOKEN"]


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", default="addendum-probe")
    ap.add_argument("--url", default="ws://127.0.0.1:18800/v1/realtime")
    ap.add_argument("--env-file", default=ENV_FILE)
    ap.add_argument("--seconds", type=float, default=180.0)
    a = ap.parse_args()

    tok = token(a.env_file)
    query = f"?session={a.session}&speak=0&drive=0"
    url = a.url + query + (f"&token={tok}" if tok else "")
    print(f"# voice_hold.py session={a.session} speak=0 drive=0")
    print(f"$ date -u -> {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    print(f"connect {a.url}{query}" + ("&token=<masked>" if tok else ""))
    async with websockets.connect(url, max_size=None) as ws:
        print("open: SpeechProgress is attached for this session", flush=True)
        deadline = time.monotonic() + a.seconds
        while time.monotonic() < deadline:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=5.0)
            except TimeoutError:
                continue
            if isinstance(raw, bytes):
                print(f"  <- {len(raw)} audio bytes (unexpected on speak=0)", flush=True)
                continue
            frame = json.loads(raw)
            print(f"  <- {frame.get('type')}", flush=True)
    print(f"closed at {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
