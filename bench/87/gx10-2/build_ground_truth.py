#!/usr/bin/env python3
"""Task 87: the constructed-silence clip, whose word boundaries are KNOWN.

Three words rendered separately and joined by exactly 600 ms of digital
silence, so every boundary is known by construction rather than by an ASR.
This exists because results 82's B.5 retraction established that the ASR's own
word times run +340 to +480 ms late on starts and +90 to +300 ms on ends, so
they cannot clock a partial. This clip is the only clock on this box that can.

Brief GPU use: three short renders on the live TTS. Writes the clip and its
boundaries so every later arm reuses the same bytes.
"""
import hashlib, json, pathlib, struct, sys, urllib.request

import numpy as np

sys.path.insert(0, "/home/ryan/repos/Hexapod/bench/82/gx10-2")
from secrets_read import env_value

TTS = "http://127.0.0.1:8013/v1/audio/speech"
OUT = pathlib.Path.home() / "bench-archive/87"
IDX = pathlib.Path("/home/ryan/repos/Hexapod/bench/87/gx10-2")
WORDS = ["Alpha", "Bravo", "Charlie"]
GAP_S, SR = 0.600, 16000


def tts(text):
    h = {"Content-Type": "application/json"}
    k = env_value("BRAIN_VOICE_TTS_KEY") or env_value("TTS_API_KEY")
    if k:
        h["Authorization"] = "Bearer " + k          # never logged
    r = urllib.request.Request(TTS, data=json.dumps(
        {"model": "tts-1", "input": text, "voice": "ref_voice",
         "response_format": "pcm"}).encode(), headers=h)
    with urllib.request.urlopen(r, timeout=300) as f:
        return f.read()


def to16k(raw):
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    nt, cut = 64, 7200.0 / 24000
    m = np.arange(nt) - (nt - 1) / 2.0
    h = np.sinc(2 * cut * m) * np.hamming(nt); h /= h.sum()
    y = np.convolve(x, h, mode="same")
    n = int(len(y) * SR / 24000)
    return np.interp(np.arange(n) * (24000 / SR), np.arange(len(y)), y).astype(np.float32)


def trim(x, db=-45.0):
    n, thr = 160, 10 ** (db / 20)
    keep = [i for i in range(0, len(x) - n + 1, n)
            if float(np.sqrt(np.mean(x[i:i + n] ** 2))) > thr]
    return x[keep[0]:keep[-1] + n] if keep else x


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    segs = [trim(to16k(tts(w))) for w in WORDS]
    gap = np.zeros(int(GAP_S * SR), dtype=np.float32)
    parts, bounds, t = [], [], 0.0
    for i, s in enumerate(segs):
        if i:
            parts.append(gap); t += GAP_S
        bounds.append({"word": WORDS[i], "start_s": round(t, 4),
                       "end_s": round(t + len(s) / SR, 4)})
        parts.append(s); t += len(s) / SR
    x = np.concatenate(parts)
    pcm = np.clip(x * 32768, -32768, 32767).astype("<i2")
    d = pcm.tobytes()
    p = OUT / "gt-alpha-bravo-charlie.wav"
    p.write_bytes(b"RIFF" + struct.pack("<I", 36 + len(d)) + b"WAVEfmt " +
                  struct.pack("<IHHIIHH", 16, 1, 1, SR, SR * 2, 2, 16) +
                  b"data" + struct.pack("<I", len(d)) + d)
    meta = {"file": str(p), "sr": SR, "gap_s": GAP_S,
            "duration_s": round(len(pcm) / SR, 4),
            "sha256": hashlib.sha256(d).hexdigest()[:16],
            "text": " ".join(WORDS), "words": bounds}
    (IDX / "gt-index.json").write_text(json.dumps(meta, indent=2) + "\n")
    for b in bounds:
        print(f"  {b['word']:8} {b['start_s']:6.3f} -> {b['end_s']:6.3f} s")
    print(f"  total {meta['duration_s']} s  sha {meta['sha256'][:12]}")
    print(f"  wrote {p} and {IDX/'gt-index.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
