#!/usr/bin/env python3
"""Task 82 B.1: the twelve bench utterances.

NOT Ryan's voice. Rendered by the live TTS whose only voice is `ref_voice`,
which `bench/05/ref/PROVENANCE.md` records as the RRRobot stack's "sohee"
speaker -- an owner-provided TTS reference copied from
`cortex/engines/fish-s2/ref/`, not a recording of Ryan. That is what makes a
TTS render admissible under the brief's hazard ("No recording of Ryan's voice
is used or copied").

The TTS stream is 24 kHz (results 78; `openai_server.py:74`). The Pi sends 16
kHz mono LE PCM16 (`stt.py:16-17`, `SAMPLE_RATE = 16000` at `:84`), so each
render is resampled 24k -> 16k here: a 64-tap windowed-sinc low-pass at 7.2
kHz (0.9 x the 8 kHz Nyquist of the 16 kHz sink) then linear interpolation at
2/3 spacing. Stated rather than assumed, because a resample that aliases would
show up as word error and be blamed on the recogniser.

End-of-speech is MEASURED, not assumed: the last sample whose 10 ms frame
exceeds -45 dBFS. TTS renders carry trailing silence, and "end of speech" has
to be where the speech stops, not where the file stops.

Writes WAVs to ~/bench-archive/82/ and the index to bench/82/gx10-2/.
"""
import hashlib, json, math, pathlib, struct, sys, time, urllib.request

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from secrets_read import env_value

TTS = "http://127.0.0.1:8013/v1/audio/speech"
OUT = pathlib.Path.home() / "bench-archive/82"
IDX = pathlib.Path("/home/ryan/repos/Hexapod/bench/82/gx10-2")
SRC_HZ, DST_HZ = 24000, 16000

SENTENCES = [
    "Move forward three steps and then stop.",
    "What is the battery level right now?",
    "Turn to your left and look at the doorway.",
    "Tell me what you can see in front of you.",
    "Please wait here until I come back from the other room.",
    "How long have you been running since the last restart?",
    "Set the walking speed to slow and keep it there for now.",
    "Is there anything blocking the path ahead of you at the moment?",
    "Stand up.",
    "Report your current position and the heading you are facing.",
    "If the floor is uneven, take shorter steps and keep your balance.",
    "I would like you to follow me down the hallway and wait by the stairs.",
]


def _tts_headers():
    h = {"Content-Type": "application/json"}
    k = env_value("BRAIN_VOICE_TTS_KEY") or env_value("TTS_API_KEY")
    if k:
        h["Authorization"] = "Bearer " + k   # never logged
    return h


def render(text):
    req = urllib.request.Request(
        TTS, data=json.dumps({"model": "tts-1", "input": text,
                              "voice": "ref_voice", "response_format": "pcm"}).encode(),
        headers=_tts_headers())
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def resample_24k_to_16k(x):
    """Anti-aliased 3:2 decimation. x is float32 in [-1, 1]."""
    n_taps, cutoff = 64, 7200.0 / SRC_HZ  # cycles/sample
    m = np.arange(n_taps) - (n_taps - 1) / 2.0
    h = np.sinc(2 * cutoff * m) * np.hamming(n_taps)
    h /= h.sum()
    y = np.convolve(x, h, mode="same")
    n_out = int(len(y) * DST_HZ / SRC_HZ)
    src_idx = np.arange(n_out) * (SRC_HZ / DST_HZ)
    return np.interp(src_idx, np.arange(len(y)), y).astype(np.float32)


def end_of_speech_sample(x, hz, floor_db=-45.0, frame_ms=10):
    """Last sample of the last frame above floor_db. -1 if silent throughout."""
    n = max(1, int(hz * frame_ms / 1000))
    last = -1
    for i in range(0, len(x) - n + 1, n):
        rms = float(np.sqrt(np.mean(x[i:i + n] ** 2)) + 1e-12)
        if 20 * math.log10(rms) > floor_db:
            last = i + n
    return min(last, len(x))


def write_wav(path, pcm16, hz):
    d = pcm16.tobytes()
    path.write_bytes(
        b"RIFF" + struct.pack("<I", 36 + len(d)) + b"WAVEfmt " +
        struct.pack("<IHHIIHH", 16, 1, 1, hz, hz * 2, 2, 16) +
        b"data" + struct.pack("<I", len(d)) + d)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    IDX.mkdir(parents=True, exist_ok=True)
    rows = []
    print("  T=" + time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + "  B.1 START")
    for i, text in enumerate(SENTENCES, 1):
        raw = render(text)
        x24 = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        x16 = resample_24k_to_16k(x24)
        eos = end_of_speech_sample(x16, DST_HZ)
        pcm = np.clip(x16 * 32768.0, -32768, 32767).astype("<i2")
        name = f"u{i:02d}.wav"
        write_wav(OUT / name, pcm, DST_HZ)
        row = dict(id=f"u{i:02d}", file=str(OUT / name), text=text,
                   words=len(text.split()),
                   sr=DST_HZ, samples=int(len(pcm)),
                   duration_s=round(len(pcm) / DST_HZ, 3),
                   eos_sample=int(eos), eos_s=round(eos / DST_HZ, 3),
                   trailing_silence_s=round((len(pcm) - eos) / DST_HZ, 3),
                   sha256=hashlib.sha256(pcm.tobytes()).hexdigest()[:16])
        rows.append(row)
        print(f"  {row['id']}  {row['words']:2d} w  {row['duration_s']:5.2f} s  "
              f"eos {row['eos_s']:5.2f} s  trail {row['trailing_silence_s']:4.2f} s  "
              f"sha {row['sha256'][:12]}")
    (IDX / "B1-index.json").write_text(json.dumps(rows, indent=2) + "\n")
    tot = sum(r["duration_s"] for r in rows)
    print(f"\n  12 utterances, {tot:.1f} s total, "
          f"{sum(r['words'] for r in rows)} words; index -> {IDX/'B1-index.json'}")
    print(f"  audio under {OUT} (not committed; bench/ holds the index only)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
