#!/usr/bin/env python3
"""Does `--asr.endpointing.enable=true` actually do anything? A behavioural test.

The server's recogniser-creation line reports left/center/right/step but says
NOTHING about endpointing, so unlike the other arms this one cannot be verified
from the log. The only honest check is behavioural: with endpointing on, a final
should arrive on detected silence WITHOUT a commit.

This streams one utterance followed by 4 s of digital silence and sends NO
commit. If a `...transcription.completed` arrives, endpointing is doing
something; if the stream runs dry in silence with nothing back, the flag is
accepted and inert -- the same trap `chunk_size` turned out to be.

Result on 2026-09-24, arm 5, u04 (2.48 s of audio, end of speech 2.38 s):
    FINAL ARRIVED WITHOUT COMMIT at 3.24 s -- 0.86 s after end of speech --
    transcript 'Tell me what you can see in front of you.', complete and correct.
"""
import asyncio, json, pathlib, sys, time

import numpy as np
import websockets

sys.path.insert(0, "/home/ryan/repos/Hexapod/bench/82/gx10-2")
from secrets_read import env_value, yaml_api_key

URL = "ws://127.0.0.1:18802/v1/realtime"
SR, SIL_S = 16000, 4.0


async def main():
    u = json.loads((pathlib.Path("/home/ryan/repos/Hexapod/bench/82/gx10-2")
                    / "B1-index.json").read_text())[3]
    b = pathlib.Path(u["file"]).read_bytes()
    pcm = b[b.find(b"data") + 8:]
    sil = np.zeros(int(SIL_S * SR), dtype="<i2").tobytes()
    key = env_value("BRAIN_VOICE_STT_KEY") or env_value("STT_API_KEY") or yaml_api_key()
    async with websockets.connect(
            URL, max_size=None, ping_interval=None,
            additional_headers={"Authorization": "Bearer " + key} if key else None) as ws:
        await asyncio.wait_for(ws.recv(), 15)
        await ws.send(json.dumps({"type": "session.update", "session": {
            "sample_rate": SR, "automatic_punctuation": True,
            "speaker_diarization": True}}))
        await asyncio.wait_for(ws.recv(), 15)
        got = {}

        async def rd():
            async for raw in ws:
                if isinstance(raw, (bytes, bytearray)):
                    continue
                m = json.loads(raw)
                if m.get("type", "").endswith("completed"):
                    got["t"] = time.monotonic()
                    got["text"] = m.get("transcript")
                    return

        rt = asyncio.create_task(rd())
        t0 = time.monotonic()
        data = pcm + sil
        for o in range(0, len(data), 640):
            await ws.send(data[o:o + 640])
            nx = t0 + (o + 640) / (SR * 2)
            s = nx - time.monotonic()
            if s > 0:
                await asyncio.sleep(s)
        eos = u["eos_s"]
        print(f"  {u['id']}: {len(pcm)/(SR*2):.2f} s audio (eos {eos:.2f} s) "
              f"+ {SIL_S:.2f} s silence, NO commit sent")
        if got:
            print(f"  FINAL WITHOUT COMMIT at {got['t']-t0:.2f} s "
                  f"({(got['t']-t0)-eos:+.2f} s vs end of speech) -> endpointing ACTIVE")
            print(f"    transcript: {got['text']!r}")
        else:
            print("  no final -> endpointing accepted but INERT")
        rt.cancel()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
