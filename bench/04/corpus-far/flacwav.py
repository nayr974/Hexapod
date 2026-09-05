#!/usr/bin/env python3
"""Shared audio helpers for the task 04 far-field corpora.

Standard library only. The FLAC decode is the one Part A already wrote
(``bench/04/corpus/flac2wav.py``): its ``SndFile`` ctypes binding to the system
``libsndfile.so.1`` is imported from there rather than copied, so there is one
decoder in the repo and Part A's file is not modified.

What is different here from Part A:

* Part A's ``flac2wav.py`` hard-codes the LibriSpeech ``<spk>/<chap>/<id>.flac``
  layout and refuses anything that is not already 16 kHz mono. The far-field
  sets need a source-path rule per corpus and, for SLURP, a real check that the
  source is 16 kHz mono before the container change.
* VOiCES ships WAV, not FLAC, so it needs a verify-and-copy path rather than a
  decode.

Everything writes the same target format the streaming harness feeds:
16000 Hz, 1 channel, PCM signed 16-bit little-endian.
"""

import hashlib
import importlib.util
import os
import struct
import sys
import wave

TARGET_RATE = 16000
TARGET_CHANNELS = 1
TARGET_WIDTH = 2

_HERE = os.path.dirname(os.path.abspath(__file__))
_PART_A = os.path.join(_HERE, os.pardir, "corpus", "flac2wav.py")


def _load_part_a():
    """Import bench/04/corpus/flac2wav.py by path (its directory is not a package)."""
    spec = importlib.util.spec_from_file_location("part_a_flac2wav",
                                                  os.path.abspath(_PART_A))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_part_a = None


def sndfile():
    """Return a Part A ``SndFile`` instance (system libsndfile through ctypes)."""
    global _part_a
    if _part_a is None:
        _part_a = _load_part_a()
    return _part_a.SndFile()


# --------------------------------------------------------------------------
# FLAC STREAMINFO (same parse Part A's select.py uses; duplicated here only
# because select.py is a script, not an importable module, in the sibling dir)
# --------------------------------------------------------------------------

def flac_streaminfo(path):
    """Return (sample_rate, channels, bits_per_sample, total_samples, md5hex)."""
    with open(path, "rb") as fh:
        if fh.read(4) != b"fLaC":
            raise ValueError("%s: not a FLAC file" % path)
        header = fh.read(4)
        if len(header) != 4 or (header[0] & 0x7F) != 0:
            raise ValueError("%s: first metadata block is not STREAMINFO" % path)
        block = fh.read(34)
        if len(block) != 34:
            raise ValueError("%s: truncated STREAMINFO" % path)
    packed = struct.unpack(">Q", block[10:18])[0]
    total = packed & ((1 << 36) - 1)
    bits = ((packed >> 36) & 0x1F) + 1
    channels = ((packed >> 41) & 0x07) + 1
    rate = (packed >> 44) & 0xFFFFF
    if rate == 0:
        raise ValueError("%s: STREAMINFO reports sample rate 0" % path)
    return rate, channels, bits, total, block[18:34].hex()


def flac_duration_s(path):
    rate, _c, _b, total, _md5 = flac_streaminfo(path)
    if total == 0:
        raise ValueError("%s: STREAMINFO reports unknown length" % path)
    return total / float(rate)


# --------------------------------------------------------------------------
# WAV
# --------------------------------------------------------------------------

def wav_info(path):
    """Return (rate, channels, sampwidth, nframes) of a RIFF/WAVE file."""
    with wave.open(path, "rb") as w:
        return (w.getframerate(), w.getnchannels(), w.getsampwidth(),
                w.getnframes())


def wav_duration_s(path):
    rate, _ch, _w, n = wav_info(path)
    return n / float(rate)


def write_pcm16_wav(path, pcm, rate=TARGET_RATE):
    out = wave.open(path, "wb")
    out.setnchannels(TARGET_CHANNELS)
    out.setsampwidth(TARGET_WIDTH)
    out.setframerate(rate)
    out.writeframes(pcm)
    out.close()


def assert_target_format(path):
    rate, ch, width, nframes = wav_info(path)
    if (rate, ch, width) != (TARGET_RATE, TARGET_CHANNELS, TARGET_WIDTH):
        raise ValueError("%s: %d Hz / %d ch / %d-byte samples, expected "
                         "%d Hz mono PCM16" % (path, rate, ch, width,
                                               TARGET_RATE))
    return nframes


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


# --------------------------------------------------------------------------
# manifest I/O -- the Part A TSV format plus whatever extra columns a corpus adds
# --------------------------------------------------------------------------

PART_A_COLUMNS = ["id", "path", "duration_s", "reference", "sha256", "under_8s"]


def read_manifest(path):
    with open(path, "r", encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    header = lines[0].split("\t")
    for col in PART_A_COLUMNS:
        if col not in header:
            raise ValueError("%s: manifest is missing the %r column" % (path, col))
    rows = [dict(zip(header, ln.split("\t"))) for ln in lines[1:] if ln]
    return header, rows


def write_manifest(path, header, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\t".join(header) + "\n")
        for row in rows:
            fh.write("\t".join(str(row[c]) for c in header) + "\n")


# --------------------------------------------------------------------------
# stats, printed the same way Part A's select.py prints them
# --------------------------------------------------------------------------

def percentile(sorted_vals, q):
    if not sorted_vals:
        return float("nan")
    rank = max(1, min(len(sorted_vals),
                      int(round(q / 100.0 * len(sorted_vals) + 0.5))))
    return sorted_vals[rank - 1]


def histogram(durations, bin_s=2.0):
    if not durations:
        return []
    top = int(max(durations) // bin_s) + 1
    bins = [0] * top
    for d in durations:
        bins[min(int(d // bin_s), top - 1)] += 1
    return [(i * bin_s, (i + 1) * bin_s, c) for i, c in enumerate(bins)]


def describe(durations, label, out=sys.stdout, bin_s=2.0):
    durations = sorted(durations)
    total = sum(durations)
    out.write("\n%s: %d utterances, total %.2f s (%.2f min)\n"
              % (label, len(durations), total, total / 60.0))
    if not durations:
        return
    out.write("  min %.2f s  p50 %.2f s  mean %.2f s  p95 %.2f s  max %.2f s\n"
              % (durations[0], percentile(durations, 50),
                 total / len(durations), percentile(durations, 95),
                 durations[-1]))
    out.write("  histogram, %.0f s bins:\n" % bin_s)
    for lo, hi, count in histogram(durations, bin_s):
        out.write("    %5.1f - %5.1f s  %3d  %s\n"
                  % (lo, hi, count, "#" * min(count, 60)))


def quota(keys, n, rng):
    """Per-stratum counts: as equal as possible, remainder handed out at random."""
    k = len(keys)
    base, extra = divmod(n, k)
    counts = dict((s, base) for s in keys)
    for s in rng.sample(sorted(keys), extra):
        counts[s] += 1
    return counts
