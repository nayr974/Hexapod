#!/usr/bin/env python3
"""Task 78: the fourth control arm, and B.2's audio comparison, in one window.

The control arm separates the two candidates for why B.1's context_frames-25
control read -54.8 ms where task 72 B.5 read +8.8 at the same settings: B.5 spaced
requests 30 s apart, B.1 ran back to back. This runs 25 at B.5's spacing in the
SAME container with the SAME log line, so pacing is the only thing that changes.
If it still drains, the container or the stamps are responsible and a fifth arm
without stamps settles that.

B.2 then renders the same clauses at 25, 12 and 6 keeping PCM, byte-compares 12
and 6 against 25, and writes the listening pair.
"""
import hashlib, json, pathlib, re, subprocess, sys, time, urllib.request, wave
OUT = pathlib.Path("bench/78/gx10-2")
ARCHIVE = pathlib.Path.home() / "bench-archive/78/listening"
URL = "http://127.0.0.1:8014/v1/audio/speech"
CLAUSES = pathlib.Path("bench/72/clauses.txt")
REPO = "/home/ryan/repos/Hexapod"
IMAGE = "faster-qwen3-tts-dgx-spark:local-u026"
SNAP = ("/hf/hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/"
        "fd4b254389122332181a7c3db7f27e918eec64e3")
SR = 24000
sys.path.insert(0, str((pathlib.Path(REPO) / "bench/78/gx10-2").resolve()))
from b1_context_frames import start, speak, loglen, newlines, analyse, sh  # noqa


def main():
    clauses = [c for c in CLAUSES.read_text().splitlines() if c.strip()]
    audio_clauses = clauses[:3] + [clauses[-1]]     # four, spanning the length bands
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    control, audio = [], {}

    for cf in (25, 12, 6):
        print(f"\n  === context_frames={cf} ===", flush=True)
        if not start(cf, 4):
            print("  START FAILED"); break

        if cf == 25:
            # the fourth control arm: B.5's 30 s spacing, same container, same stamps
            print("  control arm, 12 requests at 30 s spacing", flush=True)
            for i, c in enumerate(clauses):
                time.sleep(30)
                n = loglen()
                cli, _ = speak(c)
                a = analyse(newlines(n))
                control.append({"context_frames": 25, "spacing_s": 30, "i": i + 1,
                                "chars": len(c), **cli, **a})
                r = control[-1]
                print(f"    {i+1:>2}/12 first {cli['first_byte_ms']:>7}  "
                      f"cum_min {r.get('cumulative_min_ms')}", flush=True)

        # B.2 renders: byte comparison needs the audio, not the timing
        audio[cf] = {}
        for c in audio_clauses:
            _, pcm = speak(c, keep=True)
            audio[cf][c] = pcm
            print(f"    rendered {len(c):>3} chars -> {len(pcm)} B "
                  f"sha {hashlib.sha256(pcm).hexdigest()[:12]}", flush=True)

    sh("/usr/bin/docker rm -f qwen3-tts-standin")

    # --- control summary
    if control:
        import statistics as st
        cm = [r["cumulative_min_ms"] for r in control if r.get("cumulative_min_ms") is not None]
        fb = [r["first_byte_ms"] for r in control]
        neg = sum(1 for x in cm if x < 0)
        print(f"\n  CONTROL 25 @ 30 s: first byte p50 {st.median(fb):.1f}, "
              f"cum_min p50 {st.median(cm):.1f}, min {min(cm):.1f}, draining {neg}/{len(cm)}")
        (OUT / "B2-control-rows.json").write_text(json.dumps(control, indent=2) + "\n")

    # --- B.2 byte comparison
    cmp_rows = []
    if 25 in audio:
        for c in audio_clauses:
            base = audio[25].get(c)
            row = {"chars": len(c), "bytes_25": len(base) if base else None,
                   "sha_25": hashlib.sha256(base).hexdigest() if base else None}
            for cf in (12, 6):
                p = audio.get(cf, {}).get(c)
                if p is None or base is None:
                    continue
                same = p == base
                row[f"identical_{cf}"] = same
                row[f"bytes_{cf}"] = len(p)
                row[f"sha_{cf}"] = hashlib.sha256(p).hexdigest()
                if not same and len(p) == len(base):
                    import array
                    a = array.array('h'); a.frombytes(base)
                    b = array.array('h'); b.frombytes(p)
                    diffs = [abs(x - y) for x, y in zip(a, b)]
                    row[f"max_abs_diff_{cf}"] = max(diffs)
                    row[f"mean_abs_diff_{cf}"] = round(sum(diffs) / len(diffs), 2)
                    row[f"n_differing_{cf}"] = sum(1 for d in diffs if d)
            cmp_rows.append(row)
            print(f"    {len(c):>3} chars: 12 identical={row.get('identical_12')} "
                  f"6 identical={row.get('identical_6')} "
                  f"max|d|6={row.get('max_abs_diff_6')}")
        (OUT / "B2-byte-comparison.json").write_text(json.dumps(cmp_rows, indent=2) + "\n")

    # --- listening pair, 25 against 6, the longest clause
    idx = []
    lc = audio_clauses[-1]
    for cf in (25, 6):
        pcm = audio.get(cf, {}).get(lc)
        if not pcm: continue
        p = ARCHIVE / f"cf{cf}-chunk4.wav"
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm)
        idx.append({"context_frames": cf, "path": str(p), "chars": len(lc),
                    "seconds": round(len(pcm) / 2 / SR, 3),
                    "sha256": hashlib.sha256(p.read_bytes()).hexdigest()})
        print(f"    listening: {p.name}  {idx[-1]['seconds']} s")
    (OUT / "B2-listening-index.json").write_text(json.dumps(idx, indent=2) + "\n")
    print("\n  stand-in removed")
    return 0


sys.exit(main())
