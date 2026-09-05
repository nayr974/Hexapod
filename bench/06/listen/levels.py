#!/usr/bin/env python3
"""Per-item level report for the task 05 listening set.

The brief is explicit that the listening set is **not** normalised — Ryan has
to hear each engine's actual output level, because level *is* part of what an
engine does with an emotive tag (CosyVoice 3's instruct path was measured
rendering ~12 dB hotter than its neutral path and clipping,
`bench/05/engines/cosyvoice/BUILD.md` §7). So nothing here changes a WAV. It
only measures every file in every `bench/05/listen/<engine>/` folder and writes
one row per item to `bench/05/listen/levels.tsv`.

    python3 bench/05/listen/levels.py            # -> bench/05/listen/levels.tsv

Stdlib only: `wave` + `math`, no numpy, no ffmpeg (there is none on this box).

Columns
-------
engine, id, file, rate, seconds, rms_dbfs, peak, peak_dbfs, clipped_samples,
clipped_pct, clipping

* ``rms_dbfs``   20*log10(rms) with the sample scale normalised to 1.0 for full
  scale, i.e. a full-scale sine is -3.01 dBFS and digital silence is reported
  as ``-inf``.
* ``peak``       the largest absolute sample, 0..1.
* ``clipped_samples`` samples at or beyond full scale (|s| >= 32767/32768 for
  PCM16). A run of these is what clipping looks like in a PCM file; a single
  isolated one is not audible.
* ``clipping``   ``yes`` when peak is full scale AND at least 0.01 % of the
  samples are, which is the threshold that separated CosyVoice 3's clipped
  emotive renders (0.06-0.17 %) from its clean neutral ones (0.00 %).
"""

import math
import os
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "levels.tsv")
CLIP_PCT = 0.01          # per cent of samples at full scale to call it clipping


def read_samples(path):
    """-> (list of ints, rate, width, frames). stdlib only."""
    with wave.open(path, "rb") as w:
        rate = w.getframerate()
        ch = w.getnchannels()
        width = w.getsampwidth()
        n = w.getnframes()
        raw = w.readframes(n)
    if width != 2:
        raise ValueError("%s: sample width %d, expected PCM16" % (path, width))
    import array
    a = array.array("h")
    a.frombytes(raw)
    if sys.byteorder == "big":
        a.byteswap()
    if ch > 1:                                  # average to mono
        a = array.array("h", [int(sum(a[i:i + ch]) / ch)
                              for i in range(0, len(a), ch)])
    return a, rate, width, len(a)


def measure(path):
    a, rate, width, n = read_samples(path)
    full = 32768.0
    clip_at = 32767
    acc = 0.0
    peak = 0
    clipped = 0
    for s in a:
        acc += float(s) * float(s)
        v = -s if s < 0 else s
        if v > peak:
            peak = v
        if v >= clip_at:
            clipped += 1
    rms = math.sqrt(acc / n) / full if n else 0.0
    pk = peak / full
    rms_db = 20.0 * math.log10(rms) if rms > 0 else float("-inf")
    pk_db = 20.0 * math.log10(pk) if pk > 0 else float("-inf")
    pct = 100.0 * clipped / n if n else 0.0
    clipping = "yes" if (peak >= clip_at and pct >= CLIP_PCT) else "no"
    return {
        "rate": rate,
        "seconds": n / float(rate) if rate else 0.0,
        "rms_dbfs": rms_db,
        "peak": pk,
        "peak_dbfs": pk_db,
        "clipped_samples": clipped,
        "clipped_pct": pct,
        "clipping": clipping,
    }


def fmt(x):
    if x == float("-inf"):
        return "-inf"
    return "%.2f" % x


def main(argv):
    engines = sorted(d for d in os.listdir(HERE)
                     if os.path.isdir(os.path.join(HERE, d))
                     and not d.startswith("."))
    if len(argv) > 1:
        engines = argv[1:]
    rows = []
    for eng in engines:
        d = os.path.join(HERE, eng)
        wavs = sorted(f for f in os.listdir(d) if f.endswith(".wav"))
        if not wavs:
            continue
        for f in wavs:
            m = measure(os.path.join(d, f))
            rows.append((eng, f.split("-", 1)[0], f, m))
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("engine\tid\tfile\trate\tseconds\trms_dbfs\tpeak\tpeak_dbfs"
                 "\tclipped_samples\tclipped_pct\tclipping\n")
        for eng, iid, f, m in rows:
            fh.write("%s\t%s\t%s\t%d\t%.3f\t%s\t%.4f\t%s\t%d\t%.4f\t%s\n"
                     % (eng, iid, f, m["rate"], m["seconds"],
                        fmt(m["rms_dbfs"]), m["peak"], fmt(m["peak_dbfs"]),
                        m["clipped_samples"], m["clipped_pct"], m["clipping"]))
    print("wrote %s (%d rows)" % (OUT, len(rows)))

    # per-engine summary, printed only
    def pct(v, q):
        s = sorted(v)
        if not s:
            return float("nan")
        if len(s) == 1:
            return s[0]
        k = (len(s) - 1) * q
        f, c = math.floor(k), math.ceil(k)
        return s[int(k)] if f == c else s[f] * (c - k) + s[c] * (k - f)

    print("%-12s %5s  %9s %9s  %8s  %7s  %s"
          % ("engine", "n", "rms p50", "rms min", "peak p50", "clip", "clipped ids"))
    for eng in engines:
        er = [m for (e, _i, _f, m) in rows if e == eng]
        if not er:
            continue
        rms = [m["rms_dbfs"] for m in er if m["rms_dbfs"] != float("-inf")]
        ids = [i for (e, i, _f, m) in rows
               if e == eng and m["clipping"] == "yes"]
        print("%-12s %5d  %9.2f %9.2f  %8.3f  %7d  %s"
              % (eng, len(er), pct(rms, 0.5), min(rms),
                 pct([m["peak"] for m in er], 0.5), len(ids),
                 ",".join(ids) if ids else "-"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
