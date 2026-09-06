#!/usr/bin/env python3
"""bench/12/partE/stt_check.py -- do the five synthesised prompts survive STT?

`make_prompts.py` writes five WAVs the LibriSpeech corpus cannot supply. If the
STT engine mishears one of them the ten-turn run measures the wrong thing, so
each is fed once through the *real* microphone socket with **`?drive=0`**: the
gateway transcribes it and submits nothing, so no run is created, the model is
never called and nothing reaches the Pi (which is on session `reachy`; this
uses `parte-stt-check`).

    uv run python bench/12/partE/stt_check.py

It reuses `bench/10/mic_feed.py`'s Feeder, chunker and token reader unchanged.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import pathlib
import re
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "10"))
import mic_feed  # noqa: E402


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]", " ", (text or "").lower()).split() and " ".join(
        re.sub(r"[^a-z0-9 ]", " ", (text or "").lower()).split()) or ""


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompts", default=str(pathlib.Path(__file__).resolve().parent
                                             / "prompts" / "prompts.json"))
    ap.add_argument("--url", default="ws://127.0.0.1:18800/v1/realtime")
    ap.add_argument("--session", default="parte-stt-check")
    ap.add_argument("--env-file", default="~/.config/hexapod/brain.env")
    ap.add_argument("--chunk-ms", type=int, default=80)
    ap.add_argument("--lead-silence", type=float, default=1.0)
    ap.add_argument("--tail-silence", type=float, default=1.0)
    ap.add_argument("--final-timeout", type=float, default=25.0)
    ap.add_argument("--gap", type=float, default=2.0)
    a = ap.parse_args()

    rows = json.loads(pathlib.Path(a.prompts).read_text())
    token = mic_feed.read_token(pathlib.Path(a.env_file).expanduser())
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    url = f"{a.url}?session={a.session}&drive=0"
    print(f"# stt_check.py {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    print(f"connect {url}  (drive=0: transcribe only, nothing is submitted)")

    mic = mic_feed.Mic(a, url, headers)
    feeder = await mic.open()
    ok = 0
    for row in rows:
        pcm, _, secs = mic_feed.read_wav_pcm16(row["path"])
        feeder.arm()
        feeder.enqueue(pcm, {"id": row["id"]})
        feeder.enqueue(mic_feed.silence(a.tail_silence))
        heard = await feeder.wait_final(a.final_timeout + secs)
        exact = norm(heard) == norm(row["reference"])
        ok += 1 if exact else 0
        print(f"\n  {row['id']}  ({secs:.2f}s, invites {row['invites']})")
        print(f"    said:  {row['reference']!r}")
        print(f"    heard: {heard!r}")
        print(f"    exact after normalisation: {exact}")
        await asyncio.sleep(a.gap)
    await mic.close()
    print(f"\n{ok}/{len(rows)} transcribed exactly (case and punctuation normalised away)")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
