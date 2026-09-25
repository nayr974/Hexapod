#!/usr/bin/env python3
"""Task 103 stage 1(a): the second pass's timing set at RYAN'S lengths.

gx10-1's distribution (n=3,104 user turns, session reachy, lengths only):
  min 1, p10 9, p25 18, p50 31, p75 61, p90 108, p95 186, p99 574, max 788
  mean 57.8, stdev 93.7 -- heavily right-skewed.

The brief says to size against p95 and p99, not p50: 69 turns are over 400
chars and a fixed bound meets a 788-char one eventually. So the set is built
at the percentiles, not at the lengths my own invented utterances happened to
have (2.7 to 3.9 s), which would have understated the cost.

NOT Ryan's voice and not his words: the text is filler built to length through
the same ref_voice TTS path task 82 used.
"""
import hashlib, json, pathlib, sys
import numpy as np
sys.path.insert(0, "/home/ryan/repos/Hexapod/bench/82/gx10-2")
import b1_build_utterances as b82

OUT = pathlib.Path.home() / "bench-archive/103"
IDX = pathlib.Path("/home/ryan/repos/Hexapod/bench/103/gx10-2")
SR = 16000
TARGETS = [("p25", 18), ("p50", 31), ("p75", 61), ("p90", 108),
           ("p95", 186), ("p99", 574), ("max", 788)]
BASE = ("please walk forward and then turn to the left and tell me what you can "
        "see in the room ahead of you before you stop and wait for me to speak ")


def text_of(n):
    s = ""
    while len(s) < n:
        s += BASE
    s = s[:n].rstrip()
    return s[0].upper() + s[1:] + "."


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, n in TARGETS:
        t = text_of(n)
        raw = b82.render(t)
        x24 = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        x16 = b82.resample_24k_to_16k(x24)
        pcm = np.clip(x16 * 32768.0, -32768, 32767).astype("<i2")
        path = OUT / f"len-{name}-{n}c.wav"
        b82.write_wav(path, pcm, SR)
        rows.append(dict(id=f"len-{name}", percentile=name, target_chars=n,
                         chars=len(t), file=str(path),
                         duration_s=round(len(pcm) / SR, 3),
                         sha256=hashlib.sha256(pcm.tobytes()).hexdigest()[:16]))
        print(f"  {name:4s} target {n:3d}c  actual {len(t):3d}c  "
              f"{rows[-1]['duration_s']:6.2f} s")
    (IDX / "B2-lengths-index.json").write_text(json.dumps(rows, indent=2) + "\n")
    print(f"\n  {len(rows)} utterances -> {OUT}")


main()
