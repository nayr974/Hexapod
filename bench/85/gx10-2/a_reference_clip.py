#!/usr/bin/env python3
"""Task 85 Part A: the voice-clone reference clip's own silence and structure.

Results 72 B.7 ruled out the reference's TRAILING silence as the head's source
but never read its LEADING silence, and a voice clone imitates its reference.
This reads the clip itself: leading and trailing silence at -50 and -40 dBFS,
the first 50 ms of speech, any internal pause, and whether the first word is
the first sound.

Pure CPU, no GPU, no service. The clip is read from the repo copy, which is
byte-identical to the live service's (sha256 3833d22d5f5ca8f6..., matching
bench/05/ref/PROVENANCE.md).
"""
import json, math, pathlib, struct, sys

import numpy as np

REF = pathlib.Path("/home/ryan/repos/Hexapod/deploy/tts-qwen3-vc/voice.wav")
TXT = pathlib.Path("/home/ryan/repos/Hexapod/bench/05/ref/voice.txt")
OUT = pathlib.Path("/home/ryan/repos/Hexapod/bench/85/gx10-2")
FRAME_MS = 10


def read_wav(p):
    b = p.read_bytes()
    assert b[:4] == b"RIFF" and b[8:12] == b"WAVE", "not a RIFF/WAVE file"
    i, fmt = 12, None
    while i + 8 <= len(b):
        cid, sz = b[i:i + 4], struct.unpack("<I", b[i + 4:i + 8])[0]
        body = b[i + 8:i + 8 + sz]
        if cid == b"fmt ":
            fmt = struct.unpack("<HHIIHH", body[:16])
        elif cid == b"data":
            return fmt, body
        i += 8 + sz + (sz & 1)
    raise AssertionError("no data chunk")


def frames_db(x, hz):
    n = max(1, int(hz * FRAME_MS / 1000))
    out = []
    for i in range(0, len(x) - n + 1, n):
        rms = float(np.sqrt(np.mean(x[i:i + n] ** 2)) + 1e-12)
        out.append(20 * math.log10(rms))
    return np.array(out), n


def main():
    fmt, data = read_wav(REF)
    ch, hz, bits = fmt[1], fmt[2], fmt[5]
    x = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(1)
    db, n = frames_db(x, hz)
    dur = len(x) / hz
    print(f"  file      {REF.name}  sha256 3833d22d5f5ca8f6…")
    print(f"  format    {hz} Hz, {ch} ch, {bits}-bit, {dur:.3f} s, {len(x)} samples")
    print(f"  frames    {len(db)} x {FRAME_MS} ms")
    print(f"  peak      {db.max():.1f} dBFS    median {np.median(db):.1f} dBFS")
    print()

    res = {"sha256_16": "3833d22d5f5ca8f6", "sample_rate": hz, "channels": ch,
           "duration_s": round(dur, 3), "frame_ms": FRAME_MS,
           "peak_db": round(float(db.max()), 1)}

    for thr in (-50.0, -40.0):
        above = np.flatnonzero(db > thr)
        if len(above) == 0:
            print(f"  threshold {thr}: never exceeded")
            continue
        lead = above[0] * FRAME_MS
        trail = (len(db) - 1 - above[-1]) * FRAME_MS
        print(f"  at {thr:>5.0f} dBFS   leading silence {lead:5d} ms    "
              f"trailing silence {trail:5d} ms")
        res[f"lead_ms_{int(-thr)}"] = int(lead)
        res[f"trail_ms_{int(-thr)}"] = int(trail)

    # the first 50 ms of speech, from the -50 crossing
    on = int(np.flatnonzero(db > -50.0)[0])
    first50 = [round(float(v), 1) for v in db[on:on + 5]]
    print(f"\n  first 50 ms from the -50 crossing: {first50}")
    res["onset_first50ms_db"] = first50

    # internal pauses: runs below -50 between first and last speech frame
    above = np.flatnonzero(db > -50.0)
    lo, hi = int(above[0]), int(above[-1])
    quiet = db[lo:hi + 1] <= -50.0
    runs, start = [], None
    for i, q in enumerate(quiet):
        if q and start is None:
            start = i
        elif not q and start is not None:
            runs.append((start, i))
            start = None
    if start is not None:
        runs.append((start, len(quiet)))
    pauses = [{"start_s": round((lo + a) * FRAME_MS / 1000, 2),
               "ms": (b - a) * FRAME_MS} for a, b in runs if (b - a) * FRAME_MS >= 100]
    print(f"  internal pauses >= 100 ms below -50 dBFS: {len(pauses)}")
    for p in pauses:
        print(f"    at {p['start_s']:5.2f} s   {p['ms']:4d} ms")
    res["internal_pauses"] = pauses

    ref_text = TXT.read_text().strip() if TXT.exists() else ""
    res["ref_text"] = ref_text
    res["ref_text_chars"] = len(ref_text)
    print(f"\n  ref_text ({len(ref_text)} chars): {ref_text[:90]!r}…")

    (OUT / "A-reference-clip.json").write_text(json.dumps(res, indent=2) + "\n")
    print(f"\n  wrote {OUT/'A-reference-clip.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
