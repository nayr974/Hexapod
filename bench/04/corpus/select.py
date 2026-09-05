#!/usr/bin/env python3
"""Select the fixed LibriSpeech test-clean subset for the task 04 STT bake-off.

Standard library only. No numpy, no soundfile, no ffmpeg.

What it does
------------
1. Enumerates every utterance in a LibriSpeech split directory
   (``<root>/<speaker>/<chapter>/<speaker>-<chapter>.trans.txt`` plus the
   sibling ``.flac`` files).
2. Reads each FLAC's duration straight out of the STREAMINFO metadata block
   (sample rate + total samples), in pure Python -- the file is never decoded.
3. Draws a seeded random subset stratified across speakers: every speaker in
   the split contributes the same number of utterances (plus one each for a
   randomly chosen ``n % speakers`` of them when the counts do not divide).
4. Rejection-resamples the whole draw until the total duration falls inside
   the requested window (default 20-30 minutes).
5. Writes ``manifest.tsv`` and prints the duration distribution.

Manifest columns (tab separated, one header row)
------------------------------------------------
``id``          LibriSpeech utterance id, e.g. ``1089-134686-0000``
``path``        absolute path of the *converted 16 kHz PCM16 mono WAV*
``duration_s``  duration from the FLAC STREAMINFO header, 3 decimals
``reference``   the LibriSpeech transcript, uppercase exactly as shipped
``sha256``      SHA-256 of the converted WAV, or ``PENDING`` before conversion
``under_8s``    ``1`` when ``duration_s < 8.0``, else ``0``

The WAVs do not have to exist yet: ``flac2wav.py`` converts them and fills the
``sha256`` column in place afterwards.

Usage
-----
    python3 select.py [--root ~/corpora/librispeech/test-clean]
                      [--wav-dir ~/corpora/librispeech/wav]
                      [--out manifest.tsv] [--n 200] [--seed 20260905]
                      [--min-total-s 1200] [--max-total-s 1800]
"""

import argparse
import os
import random
import struct
import sys


# --------------------------------------------------------------------------
# FLAC STREAMINFO
# --------------------------------------------------------------------------

def flac_streaminfo(path):
    """Return (sample_rate, channels, bits_per_sample, total_samples).

    Parses only the FLAC STREAMINFO metadata block, which the format requires
    to be the first block after the ``fLaC`` magic:

        4 bytes  "fLaC"
        1 byte   block header: bit7 = last-block flag, bits6-0 = block type
        3 bytes  block length (big endian), 34 for STREAMINFO
        34 bytes STREAMINFO:
            16 bits  minimum block size
            16 bits  maximum block size
            24 bits  minimum frame size
            24 bits  maximum frame size
            20 bits  sample rate in Hz
             3 bits  channels - 1
             5 bits  bits per sample - 1
            36 bits  total samples in stream (0 = unknown)
           128 bits  MD5 of the unencoded audio
    """
    with open(path, "rb") as fh:
        magic = fh.read(4)
        if magic != b"fLaC":
            raise ValueError("%s: not a FLAC file (magic %r)" % (path, magic))
        header = fh.read(4)
        if len(header) != 4:
            raise ValueError("%s: truncated metadata block header" % path)
        block_type = header[0] & 0x7F
        length = struct.unpack(">I", b"\x00" + header[1:4])[0]
        if block_type != 0:
            raise ValueError("%s: first metadata block is type %d, not STREAMINFO"
                             % (path, block_type))
        if length < 34:
            raise ValueError("%s: STREAMINFO is %d bytes, expected >= 34"
                             % (path, length))
        block = fh.read(34)
        if len(block) != 34:
            raise ValueError("%s: truncated STREAMINFO" % path)

    # Bytes 10..17 hold sample rate / channels / bit depth / total samples,
    # packed as 20 + 3 + 5 + 36 = 64 bits.
    packed = struct.unpack(">Q", block[10:18])[0]
    total_samples = packed & ((1 << 36) - 1)
    bits_per_sample = ((packed >> 36) & 0x1F) + 1
    channels = ((packed >> 41) & 0x07) + 1
    sample_rate = (packed >> 44) & 0xFFFFF
    if sample_rate == 0:
        raise ValueError("%s: STREAMINFO reports sample rate 0" % path)
    return sample_rate, channels, bits_per_sample, total_samples


def flac_duration_s(path):
    rate, _channels, _bits, total = flac_streaminfo(path)
    if total == 0:
        raise ValueError("%s: STREAMINFO reports unknown length" % path)
    return total / float(rate)


# --------------------------------------------------------------------------
# corpus enumeration
# --------------------------------------------------------------------------

def enumerate_utterances(root):
    """Return a dict speaker -> list of dicts, one per utterance, sorted by id."""
    by_speaker = {}
    for speaker in sorted(os.listdir(root), key=_intkey):
        spk_dir = os.path.join(root, speaker)
        if not os.path.isdir(spk_dir):
            continue
        for chapter in sorted(os.listdir(spk_dir), key=_intkey):
            chap_dir = os.path.join(spk_dir, chapter)
            if not os.path.isdir(chap_dir):
                continue
            trans = os.path.join(chap_dir, "%s-%s.trans.txt" % (speaker, chapter))
            if not os.path.exists(trans):
                sys.stderr.write("warning: no transcript file %s\n" % trans)
                continue
            with open(trans, "r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.rstrip("\n")
                    if not line:
                        continue
                    uid, _, text = line.partition(" ")
                    flac = os.path.join(chap_dir, uid + ".flac")
                    if not os.path.exists(flac):
                        sys.stderr.write("warning: transcript for missing %s\n" % flac)
                        continue
                    rate, channels, bits, total = flac_streaminfo(flac)
                    by_speaker.setdefault(speaker, []).append({
                        "id": uid,
                        "speaker": speaker,
                        "chapter": chapter,
                        "flac": flac,
                        "duration_s": total / float(rate),
                        "sample_rate": rate,
                        "channels": channels,
                        "bits": bits,
                        "reference": text,
                    })
    for utts in by_speaker.values():
        utts.sort(key=lambda u: u["id"])
    return by_speaker


def _intkey(name):
    return (0, int(name)) if name.isdigit() else (1, name)


# --------------------------------------------------------------------------
# stratified draw
# --------------------------------------------------------------------------

def quota(speakers, n, rng):
    """Per-speaker counts: as equal as possible, remainder given out at random."""
    k = len(speakers)
    base, extra = divmod(n, k)
    counts = dict((s, base) for s in speakers)
    for s in rng.sample(speakers, extra):
        counts[s] += 1
    return counts


def draw(by_speaker, n, rng):
    speakers = sorted(by_speaker, key=_intkey)
    counts = quota(speakers, n, rng)
    picked = []
    for s in speakers:
        pool = by_speaker[s]
        k = counts[s]
        if k > len(pool):
            raise SystemExit("speaker %s has only %d utterances, need %d"
                             % (s, len(pool), k))
        picked.extend(rng.sample(pool, k))
    picked.sort(key=lambda u: u["id"])
    return picked, counts


# --------------------------------------------------------------------------
# stats
# --------------------------------------------------------------------------

def percentile(sorted_vals, q):
    """Nearest-rank percentile, q in [0, 100]."""
    if not sorted_vals:
        return float("nan")
    rank = max(1, min(len(sorted_vals), int(round(q / 100.0 * len(sorted_vals) + 0.5))))
    return sorted_vals[rank - 1]


def histogram(durations, bin_s=2.0):
    """Return a list of (lo, hi, count) in bin_s-wide bins covering the data."""
    if not durations:
        return []
    top = int(max(durations) // bin_s) + 1
    bins = [0] * top
    for d in durations:
        idx = min(int(d // bin_s), top - 1)
        bins[idx] += 1
    return [(i * bin_s, (i + 1) * bin_s, c) for i, c in enumerate(bins)]


def describe(rows, label, out):
    durations = sorted(r["duration_s"] for r in rows)
    total = sum(durations)
    out.write("\n%s: %d utterances, total %.2f s (%.2f min)\n"
              % (label, len(rows), total, total / 60.0))
    if not rows:
        return
    out.write("  min %.2f s  p50 %.2f s  mean %.2f s  p95 %.2f s  max %.2f s\n"
              % (durations[0], percentile(durations, 50),
                 total / len(durations), percentile(durations, 95), durations[-1]))
    out.write("  histogram, 2 s bins:\n")
    for lo, hi, count in histogram(durations, 2.0):
        out.write("    %5.1f - %5.1f s  %3d  %s\n" % (lo, hi, count, "#" * count))


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------

def main(argv=None):
    home = os.path.expanduser("~")
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=os.path.join(home, "corpora/librispeech/test-clean"),
                    help="LibriSpeech split directory")
    ap.add_argument("--wav-dir", default=os.path.join(home, "corpora/librispeech/wav"),
                    help="where flac2wav.py will write the converted WAVs")
    ap.add_argument("--out", default=os.path.join(here, "manifest.tsv"))
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=20260905)
    ap.add_argument("--min-total-s", type=float, default=20 * 60.0)
    ap.add_argument("--max-total-s", type=float, default=30 * 60.0)
    ap.add_argument("--max-attempts", type=int, default=1000)
    args = ap.parse_args(argv)

    root = os.path.abspath(os.path.expanduser(args.root))
    wav_dir = os.path.abspath(os.path.expanduser(args.wav_dir))
    out_path = os.path.abspath(os.path.expanduser(args.out))

    out = sys.stdout
    out.write("root      %s\n" % root)
    out.write("wav dir   %s\n" % wav_dir)
    out.write("manifest  %s\n" % out_path)
    out.write("seed      %d\n" % args.seed)
    out.write("n         %d\n" % args.n)
    out.write("window    %.0f - %.0f s total\n" % (args.min_total_s, args.max_total_s))

    by_speaker = enumerate_utterances(root)
    all_utts = [u for utts in by_speaker.values() for u in utts]
    out.write("\ncorpus: %d utterances, %d speakers, %.2f h total\n"
              % (len(all_utts), len(by_speaker),
                 sum(u["duration_s"] for u in all_utts) / 3600.0))
    rates = sorted(set(u["sample_rate"] for u in all_utts))
    chans = sorted(set(u["channels"] for u in all_utts))
    out.write("corpus: sample rates %s, channel counts %s\n" % (rates, chans))
    describe(all_utts, "corpus, all utterances", out)

    rng = random.Random(args.seed)
    attempt = 0
    picked = None
    counts = None
    out.write("\nrejection resampling until total duration is in the window:\n")
    while attempt < args.max_attempts:
        attempt += 1
        candidate, cand_counts = draw(by_speaker, args.n, rng)
        total = sum(u["duration_s"] for u in candidate)
        ok = args.min_total_s <= total <= args.max_total_s
        out.write("  attempt %3d  total %8.2f s (%5.2f min)  %s\n"
                  % (attempt, total, total / 60.0, "accept" if ok else "reject"))
        if ok:
            picked, counts = candidate, cand_counts
            break
    if picked is None:
        raise SystemExit("no draw landed in the window after %d attempts" % attempt)

    out.write("accepted on attempt %d\n" % attempt)
    per_speaker = sorted(set(counts.values()))
    out.write("speakers represented: %d of %d, per-speaker counts %s\n"
              % (len(set(u["speaker"] for u in picked)), len(by_speaker), per_speaker))

    describe(picked, "selection, full set", out)
    under = [u for u in picked if u["duration_s"] < 8.0]
    describe(under, "selection, under-8 s subset", out)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("id\tpath\tduration_s\treference\tsha256\tunder_8s\n")
        for u in picked:
            wav = os.path.join(wav_dir, u["id"] + ".wav")
            fh.write("%s\t%s\t%.3f\t%s\t%s\t%d\n"
                     % (u["id"], wav, u["duration_s"], u["reference"],
                        "PENDING", 1 if u["duration_s"] < 8.0 else 0))
    out.write("\nwrote %s (%d rows; sha256 column is PENDING until flac2wav.py runs)\n"
              % (out_path, len(picked)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
