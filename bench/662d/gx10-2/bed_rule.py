#!/usr/bin/env python3
"""Brief 662d: derive (and re-derive) the clip-0 onset rule relative to the bed.

The rule under test is the SHIPPED class, `brain.gateway_voice.tts.
ClauseSilenceTrim`, with its `CLAUSE_TRIM_BED_*` / `CLAUSE_TRIM_PREROLL_MS`
constants; a sweep sets those module constants one at a time around the
shipped values, so the derivation and the code cannot disagree.

FIRST DERIVATION (stand-in, gx10-2):
  UV_PROJECT_ENVIRONMENT=/home/ryan/repos/Hexapod/.venv UV_NO_SYNC=1 \
  PYTHONPATH=brain/src:mind/src:body/src:perception/src \
  uv run python bench/662d/gx10-2/bed_rule.py > bench/662d/gx10-2/bed-rule.txt
  103 stored clips of task 78's stand-in (the 662c set), each with a seeded
  Gaussian bed ADDED at the levels in BEDS (none = the clip as stored). The
  live bed's level is bounded, not measured, from tts_trace (see bed-rule.txt
  header): over -70 dBFS within the first 40-50 ms and under -50 until the
  -50 onset on both cut-0 runs, so BEDS spans -70..-54.
  Speech loss is judged on the CLEAN clip (the bed is known): a dropped frame
  is speech if within 50 dB of the clean clip's peak (662c's test) and, for
  the bed-relative reading, at or above the bed's level (under the bed it is
  not audible over it).

RE-DERIVE (gx10-1, once the ring holds >= 30 of his replies), same command
plus `--ring ~/.local/state/hexapod/clause-heads`. A ring clip has no clean
copy, so speech ahead of the cut is a dropped frame within 50 dB of the clip's
own 1.6 s peak AND louder than the measured bed plus CLAUSE_TRIM_BED_STEADY_DB
(above the bed's band); the literal 50 dB count is printed beside it.
BAR (brief 662d): no speech ahead of the cut; near-silence shipped after the
trim (the -50 onset less the cut) under 120 ms on nine clips in ten.
"""
from __future__ import annotations

import argparse
import array
import glob
import json
import math
import os
import pathlib
import random
import wave

from brain.gateway_voice import tts

A = os.path.expanduser("~/bench-archive")
SETS = ["80", "72/b7b", "72/b7c", "72/b7d", "78/listening"]
BEDS = (None, -70.0, -66.0, -62.0, -58.0, -54.0)
#: The bed starts this far into the clip (live: within the first 40 ms).
BED_START_MS = (0, 30)
#: Two KINDS of bed: seeded Gaussian (steady), and a REAL one -- the stand-in's
#: own quiet bed, 60-490 ms of `80/t80-008-024chars.wav` (-62 to -85 dBFS per
#: 10 ms frame, the "quiet not silent" head 662c kept), looped and scaled to
#: the level. The real one is the nearer proxy for the live bed.
BED_KINDS = ("gauss", "real")
REAL_BED = ("80/t80-008-024chars.wav", 0.06, 0.49)
HEAD_KEEP_S = 2.4
SHIPPED = {
    "CLAUSE_TRIM_BED_RISE_DB": tts.CLAUSE_TRIM_BED_RISE_DB,
    "CLAUSE_TRIM_BED_HOLD_MS": tts.CLAUSE_TRIM_BED_HOLD_MS,
    "CLAUSE_TRIM_BED_STEADY_DB": tts.CLAUSE_TRIM_BED_STEADY_DB,
    "CLAUSE_TRIM_PREROLL_MS": tts.CLAUSE_TRIM_PREROLL_MS,
}
SWEEP = {
    "CLAUSE_TRIM_BED_RISE_DB": (3.0, 10.0),
    "CLAUSE_TRIM_BED_HOLD_MS": (10, 50),
    "CLAUSE_TRIM_BED_STEADY_DB": (6.0, 14.0),
    "CLAUSE_TRIM_PREROLL_MS": (20, 60),
}


def clips():
    for d in SETS:
        yield from sorted(glob.glob(f"{A}/{d}/*.wav"))
    yield from sorted(glob.glob(f"{A}/72/listening/*single.wav"))
    yield from sorted(glob.glob(f"{A}/92/listen/c*-[ABC]-*.wav"))


def read(path):
    with wave.open(path) as w:
        s = array.array("h")
        s.frombytes(w.readframes(w.getnframes()))
        return w.getframerate(), list(s)


def levels(s, rate):
    n = rate // 100
    out = []
    for i in range(0, len(s) - n + 1, n):
        t = sum(x * x for x in s[i : i + n]) / n
        out.append(-120.0 if t <= 0 else 10 * math.log10(t / 32768**2))
    return out


_REAL: list[float] = []


def real_bed(rate):
    if not _REAL:
        r, s = read(os.path.join(A, REAL_BED[0]))
        seg = s[int(r * REAL_BED[1]) : int(r * REAL_BED[2])]
        rms = math.sqrt(sum(x * x for x in seg) / len(seg))
        _REAL.extend(x / rms for x in seg)
    return _REAL


def mix(s, rate, bed, start_ms, seed, kind="gauss"):
    if bed is None:
        return array.array("h", s).tobytes()
    rng = random.Random(seed)
    sigma = 32768.0 * 10 ** (bed / 20)
    first = int(rate * start_ms / 1000)
    out = array.array("h", s)
    if kind == "real":
        unit = real_bed(rate)
        off = rng.randrange(len(unit))
        for i in range(first, len(out)):
            v = out[i] + sigma * unit[(off + i) % len(unit)]
            out[i] = max(-32768, min(32767, int(round(v))))
        return out.tobytes()
    for i in range(first, len(out)):
        out[i] = max(-32768, min(32767, int(round(out[i] + rng.gauss(0, sigma)))))
    return out.tobytes()


def speech_start(clean, peak, bed):
    """The first SPEECH frame of a clean clip: back from the first frame
    within 30 dB of its peak, over the contiguous frames within 50 dB of it
    (662c's test) and, with a bed added, at or above the bed. An isolated
    frame of the clip's own quiet bed 400 ms ahead of the word is not the
    word's start; the literal 50 dB count is printed beside this."""
    i = next(k for k, v in enumerate(clean) if v >= peak - 30)
    floor = peak - 50 if bed is None else max(peak - 50, bed)
    while i > 0 and clean[i - 1] >= floor:
        i -= 1
    return i


def trim_once(data, rate):
    t = tts.ClauseSilenceTrim(sample_rate=rate)
    for i in range(0, len(data), 14474):
        t.feed(data[i : i + 14474])
    t.flush()
    return t


def q(v):
    v = sorted(v)
    n = len(v)
    if not n:
        return "n=0"
    return f"n={n} min={v[0]:.0f} p50={v[n//2]:.0f} p90={v[int(.9*n)]:.0f} max={v[-1]:.0f}"


def judge(corpus, label):
    """corpus: list of (name, rate, mixed_bytes, clean_levels or None, peak,
    bed_or_None). Prints one line per bed level."""
    by_bed: dict = {}
    for name, rate, data, clean, peak, bed in corpus:
        t = trim_once(data, rate)
        cut = int(round(t.head_trim_ms / 10))
        if clean is not None:
            dropped = clean[:cut]
            lit = any(v >= peak - 50 for v in dropped)
            rel = cut > speech_start(clean, peak, bed[0] if bed else None)
        else:
            mixed = levels(array.array("h", data[: len(data) & ~1]).tolist(), rate)
            dropped = mixed[:cut]
            band = (t.bed_db if t.bed_db is not None else -120) + tts.CLAUSE_TRIM_BED_STEADY_DB
            lit = any(v >= peak - 50 for v in dropped)
            rel = any(v >= peak - 50 and v > band for v in dropped)
        ns = None if t.onset_ms is None else t.onset_ms - t.head_trim_ms
        b = by_bed.setdefault(bed, {"cut": [], "lit": [], "rel": [], "ns": [], "dec": {}})
        b["cut"].append(t.head_trim_ms)
        b["dec"][t.decision] = b["dec"].get(t.decision, 0) + 1
        if lit:
            b["lit"].append(name)
        if rel:
            b["rel"].append(name)
        if ns is not None:
            b["ns"].append(ns)
    for bed, b in by_bed.items():
        ns = b["ns"]
        under = sum(1 for v in ns if v < 120)
        tag = "none" if not bed or bed[0] is None else f"{bed[1]} {bed[0]:.0f}"
        print(f"  [{label}] bed {tag:>10}: cut {q(b['cut'])}; "
              f"speech dropped {len(b['rel'])} (literal 50 dB: {len(b['lit'])}); "
              f"near-silence shipped {q(ns)}, <120 ms {under}/{len(ns)}; decisions {b['dec']}")
        if b["rel"]:
            print(f"      losses: {b['rel'][:8]}")


def stand_in():
    corpus = []
    names = list(clips())
    print(f"stand-in clips {len(names)}; beds {BEDS} dBFS, kinds {BED_KINDS}, starting at {BED_START_MS} ms")
    for k, path in enumerate(names):
        rate, s = read(path)
        full = levels(s, rate)
        peak = max(full)
        s = s[: int(rate * HEAD_KEEP_S)]
        clean = levels(s, rate)
        for bed in BEDS:
            for kind in BED_KINDS if bed is not None else ("none",):
                for j, start in enumerate(BED_START_MS if bed is not None else (0,)):
                    corpus.append((os.path.relpath(path, A), rate,
                                   mix(s, rate, bed, start, 1000 * k + j, kind),
                                   clean, peak, (bed, kind)))
    print("\nSHIPPED", SHIPPED)
    judge(corpus, "shipped")
    for name, values in SWEEP.items():
        for value in values:
            setattr(tts, name, value)
            print(f"\n{name} = {value} (others shipped)")
            judge(corpus, f"{name}={value}")
            setattr(tts, name, SHIPPED[name])


def ring(directory):
    d = pathlib.Path(directory).expanduser()
    corpus = []
    for meta_path in sorted(d.glob("slot-*.json")):
        meta = json.loads(meta_path.read_text())
        wav = meta_path.with_suffix(".wav")
        if not wav.exists():
            continue
        rate, s = read(str(wav))
        peak = max(levels(s, rate) or [-120.0])
        corpus.append((meta.get("run_id"), rate, array.array("h", s).tobytes(), None, peak, None))
    print(f"ring {d}: {len(corpus)} clips (the bar wants >= 30)")
    print("SHIPPED", SHIPPED)
    judge(corpus, "ring shipped")
    for name, values in SWEEP.items():
        for value in values:
            setattr(tts, name, value)
            judge(corpus, f"ring {name}={value}")
            setattr(tts, name, SHIPPED[name])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--ring", help="re-derive from the head ring at this directory")
    args = ap.parse_args()
    ring(args.ring) if args.ring else stand_in()
