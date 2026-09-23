#!/usr/bin/env python3
"""B.7b: is the ~480 ms head constant, or proportional to clause length?

B.7 measured it on clauses of 64-66 chars only, where constant and proportional
are indistinguishable. This runs twelve clauses from 17 to 191 characters at
chunk_size 8, keeps the PCM, and measures the head and tail the same way.

Back to back, not 30 s apart: Ryan is up and each request holds the service's
lock for the length of its synthesis. The spacing does not matter here because
this measures the shape of the audio, not a cadence distribution.
"""
from __future__ import annotations
import json, math, pathlib, sys, time, wave, array, hashlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from bench_chunk_size import api_key, speak, TierBSampler, OUT, VOICES, utc

SR = 24000
FRAME = SR * 10 // 1000          # 10 ms
ARCHIVE = pathlib.Path.home() / "bench-archive/72/b7b"
CLAUSES = pathlib.Path(__file__).resolve().parents[1] / "clauses-b7b.txt"


def frames_db(a):
    out = []
    for i in range(0, len(a) - FRAME + 1, FRAME):
        seg = a[i:i + FRAME]
        r = math.sqrt(sum(float(s) * s for s in seg) / len(seg))
        out.append(-120.0 if r <= 0 else 20 * math.log10(r / 32768.0))
    return out


def lead_trail(fr, thr):
    lead = 0
    for d in fr:
        if d < thr: lead += 1
        else: break
    trail = 0
    for d in reversed(fr):
        if d < thr: trail += 1
        else: break
    return lead * 10, trail * 10


def onset_shape(fr, lead_ms, thr=-40.0):
    """The first 50 ms at or above the threshold, frame by frame.

    An abrupt onset jumps from silence to full level in one frame; a ramped one
    climbs. The brain-side trim must not clip whichever it is, so the numbers go
    in the table rather than a verdict.
    """
    k = lead_ms // 10
    return [round(d, 1) for d in fr[k:k + 5]]


def main():
    clauses = [c for c in CLAUSES.read_text().splitlines() if c.strip()]
    key = api_key()
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    cs = json.loads(VOICES.read_text())["ref_voice"]["chunk_size"]
    print(f"  chunk_size {cs}, {len(clauses)} clauses, {min(len(c) for c in clauses)}-{max(len(c) for c in clauses)} chars")
    print(f"  START {utc()}  (back to back; Ryan is up)")
    sampler = TierBSampler(OUT / "B7b-tierb-1hz.tsv"); sampler.start(); time.sleep(2)
    rows = []
    try:
        for i, c in enumerate(clauses):
            cli, pcm = speak(c, key, want_pcm=True)
            idle, ns = sampler.idle_between(cli["wall_start"], cli["wall_end"])
            a = array.array('h'); a.frombytes(pcm)
            fr = frames_db(a)
            l50, t50 = lead_trail(fr, -50.0)
            l40, t40 = lead_trail(fr, -40.0)
            z600 = sum(1 for s in a[:SR * 600 // 1000] if s == 0)
            p = ARCHIVE / f"b7b-{len(c):03d}chars.wav"
            with wave.open(str(p), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm)
            rows.append({"chars": len(c), "audio_s": round(len(a)/SR, 3),
                         "lead_ms_50": l50, "trail_ms_50": t50,
                         "lead_ms_40": l40, "trail_ms_40": t40,
                         "exact_zero_first600ms": z600, "of_samples": SR*600//1000,
                         "onset_first50ms_db": onset_shape(fr, l40),
                         "first_byte_ms": cli["first_byte_ms"],
                         "tierb_idle": idle, "tierb_samples": ns,
                         "wav": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()})
            r = rows[-1]
            print(f"    {len(c):>4} chars  audio {r['audio_s']:>6.2f}s  lead50 {l50:>4}  trail50 {t50:>4}  "
                  f"lead40 {l40:>4}  zeros {z600:>6}/{SR*600//1000}  idle {idle}")
    finally:
        sampler.stop.set(); sampler.join(timeout=5); sampler.write()
        (OUT / "B7b-rows.json").write_text(json.dumps(rows, indent=2) + "\n")
        print(f"  END {utc()}  wrote {len(rows)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
