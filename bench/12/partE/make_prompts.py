#!/usr/bin/env python3
"""bench/12/partE/make_prompts.py -- the five tool-inviting utterances, as WAVs.

Task 12 Part E feeds ten turns through `bench/10/mic_feed.py`, which is a
*microphone* stand-in: its inputs are WAV files, not text. Task 10's ten inputs
are LibriSpeech sentences from `bench/04/corpus/manifest.tsv`, and no sentence
in that corpus invites a tool. Five of the ten inputs therefore have to be
spoken audio that does not exist yet.

They are synthesised here on the box's own TTS engine (`tts-qwen3-vc`, the
locally built faster-qwen3-tts container on 127.0.0.1:8013, the same engine the
gateway speaks replies with) and written as **mono PCM16 at 16 kHz**, which is
what voice contract 2.1 and `mic_feed.read_wav_pcm16` require. Nothing is sent
to the robot: this only POSTs `/v1/audio/speech` on localhost and writes files.

    uv run python bench/12/partE/make_prompts.py --out bench/12/partE/prompts

Each utterance is written once, its sha256 recorded, and read back thereafter,
the same discipline `mic_feed.write_inputs` uses for the LibriSpeech ten.
"""
from __future__ import annotations

import argparse
import audioop
import hashlib
import io
import json
import pathlib
import time
import urllib.request
import wave

URL = "http://127.0.0.1:8013/v1/audio/speech"
VOICE = "ref_voice"
TARGET_RATE = 16000

#: id -> (text, what the tool families should make of it)
PROMPTS = [
    ("parte-camera",
     "What do you see right now?",
     "camera"),
    ("parte-memory",
     "Remember that the spare key is in the blue tin on the kitchen shelf.",
     "memory"),
    ("parte-deepthink",
     "Think hard about whether we should move the router into the hallway, "
     "and tell me the main trade-off.",
     "deep_think"),
    ("parte-homeassistant",
     "What is the light in the kitchen doing right now?",
     "home_assistant (not live)"),
    ("parte-web",
     "What's the weather in Vancouver right now?",
     "web_search"),
]


def synth(text: str, timeout: float) -> bytes:
    body = json.dumps({"model": "tts-1", "input": text, "voice": VOICE,
                       "response_format": "wav"}).encode()
    req = urllib.request.Request(URL, data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def to_mono16k(raw: bytes) -> tuple[bytes, int, float, dict]:
    with wave.open(io.BytesIO(raw), "rb") as handle:
        channels, width, rate = (handle.getnchannels(), handle.getsampwidth(),
                                 handle.getframerate())
        pcm = handle.readframes(handle.getnframes())
    src = {"channels": channels, "sample_width": width, "rate": rate,
           "seconds": round(len(pcm) / (channels * width * rate), 3)}
    if width != 2:
        raise SystemExit(f"engine returned {width}-byte samples, expected PCM16")
    if channels != 1:
        pcm = audioop.tomono(pcm, 2, 0.5, 0.5)
    if rate != TARGET_RATE:
        pcm, _ = audioop.ratecv(pcm, 2, 1, rate, TARGET_RATE, None)
    return pcm, TARGET_RATE, len(pcm) / 2.0 / TARGET_RATE, src


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(pathlib.Path(__file__).resolve().parent / "prompts"))
    ap.add_argument("--timeout", type=float, default=300.0)
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    print(f"# make_prompts.py  {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    print(f"engine {URL}, voice {VOICE}, target {TARGET_RATE} Hz mono PCM16")
    rows = []
    for pid, text, why in PROMPTS:
        path = out / f"{pid}.wav"
        t0 = time.monotonic()
        raw = synth(text, a.timeout)
        pcm, rate, secs, src = to_mono16k(raw)
        with wave.open(str(path), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(rate)
            handle.writeframes(pcm)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        rows.append({"id": pid, "path": str(path), "duration_s": round(secs, 3),
                     "reference": text, "sha256": digest, "invites": why,
                     "engine_wav": src, "synth_s": round(time.monotonic() - t0, 2)})
        print(f"  {pid:22s} {secs:6.2f}s  synth {rows[-1]['synth_s']:5.2f}s  "
              f"engine {src['rate']} Hz {src['channels']}ch  {digest[:16]}  {text!r}")
    (out / "prompts.json").write_text(json.dumps(rows, indent=1) + "\n")
    print(f"\nwrote {len(rows)} wav(s) and prompts.json into {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
