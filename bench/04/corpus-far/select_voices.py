#!/usr/bin/env python3
"""Select the fixed VOiCES far-field subset for the task 04 STT bake-off (Part F).

Standard library only. No numpy, no soundfile, no ffmpeg.

Where the data comes from
-------------------------
The Lab41 VOiCES corpus (CC BY 4.0) is published in the public S3 bucket
``lab41openaudiocorpus``. That bucket holds **five objects and no directory
prefixes at all** -- there is no ``distant-16k/`` key space to list or GET from:

    VOiCES_competition.tar.gz   20,946,282,205 B
    VOiCES_devkit.tar.gz        29,543,349,376 B
    VOiCES_release.tar.gz      448,753,406,236 B
    recording_data.tar.gz           59,238,743 B
    test.txt                                 0 B

``distant-16k`` is a *directory inside* the tarballs. The devkit is the
smallest archive that carries both the distant recordings and their
transcripts, so it is the one this corpus is built from; the 448 GB full
release is the only place the other microphone positions live (see below).

The file-name scheme
--------------------
A VOiCES distant speech file is named with eleven dash-separated fields:

    Lab41-SRI-VOiCES-rm4-babb-sp4899-ch032639-sg0029-mc01-stu-clo-dg160.wav
    |__________|     |_| |__| |____| |_______| |___| |__| |_| |_| |___|
     corpus tag      room  |  speaker  chapter  seg   mic  |   |   loudspeaker
                           |                          num  |   |   rotation, deg
                           distractor: none / musi /       |   position
                           tele / babb                     mic type: stu / lav /
                                                           bar / mem

* ``rm1``..``rm4`` -- the four rooms VOiCES was recorded in.
* distractor -- the noise played in the room alongside the speech:
  ``none``, ``musi`` (music), ``tele`` (television), ``babb`` (babble).
* ``spNNNN`` / ``chNNNNNN`` -- the **LibriSpeech speaker and chapter** the
  source audio came from; ``sgNNNN`` is VOiCES's own segment number within
  that chapter, not a LibriSpeech utterance index.
* ``mcNN-<type>-<pos>`` -- the microphone. Position codes across the whole
  release are ``clo`` (close), ``mid``, ``far``, ``beh`` (behind an
  obstruction), ``wal`` (wall), ``ceo``/``cec`` (ceiling), ``tbo``/``tbc``
  (table), ``ds1``..``ds3``, ``sho``, ``ref``, ``obs``.
* ``dgNNN`` -- the rotation of the loudspeaker playing the source speech.

What could not be done as the brief asked
-----------------------------------------
The brief asked for a draw balanced over room x distractor x mic position with
``clo``, ``mid``, ``far`` and one obstructed position. **The devkit's speech
recordings only exist for two microphones**: ``mc01-stu-clo`` and
``mc05-stu-far``. ``mid``, ``beh`` and the rest appear in the devkit only for
the room-response sweeps and the distractor tracks, never for speech; getting
speech at those positions means the 448 GB ``VOiCES_release.tar.gz``. So the
mic-position axis here has two levels, not four, and the draw balances

    4 rooms x 4 distractors x 2 mic positions = 32 cells

instead of the 32 the brief had in mind (2 rooms x 4 x 4). Rooms 3 and 4 are
included, which the brief did not ask for but which widens the reverberation
range rather than narrowing it.

How the draw works
------------------
``references/test_index.csv`` in the devkit is a perfect factorial design: 200
distinct source segments x 32 cells = 6400 rows, one row per (segment, cell).
So instead of sampling rows -- which would draw the same sentence up to 32
times -- this script

1. lists the 200 source segments and the 32 cells,
2. builds a bag of 200 cell labels using each cell's quota (200 = 32*6 + 8, so
   eight randomly chosen cells get 7 rows and the other 24 get 6),
3. shuffles segments and the bag with ``random.Random(seed)`` and zips them.

The result is 200 rows with **200 distinct source segments and 200 distinct
transcripts**, every cell filled to within one row of every other.

Duration warning
----------------
VOiCES segments are long: the test index's 200 source segments run 3.67 to
24.80 s with a median of 15.95 s, and only **three** of them are under 8 s. The
under-8 s subset that task 04 reports every metric on is therefore three rows
here and is not usable on its own; SLURP is the far-field set that carries the
1-8 s case. A full pass over this manifest is about 52 minutes of audio.

Manifest columns (tab separated, one header row)
------------------------------------------------
The Part A six, then four more:

``id``           the VOiCES query name, i.e. the file name without ``.wav``
``path``         absolute path of the 16 kHz PCM16 mono WAV under --wav-dir
``duration_s``   ``noisy_length / noisy_sr`` from the index, 3 decimals
``reference``    the index's ``transcript`` column, lower case, no punctuation
``sha256``       SHA-256 of the WAV, ``PENDING`` until ``to_wav.py`` runs
``under_8s``     ``1`` when ``duration_s < 8.0``, else ``0``
``room``         ``rm1``..``rm4``
``distractor``   ``none`` / ``musi`` / ``tele`` / ``babb``
``mic``          mic *position*: ``clo`` or ``far`` (the stratum; the full
                 channel tag ``mc01-stu-clo`` is inside ``id``)
``source_id``    the source segment, e.g.
                 ``Lab41-SRI-VOiCES-src-sp4899-ch032639-sg0029`` -- LibriSpeech
                 speaker 4899, chapter 32639, VOiCES segment 29

Usage
-----
    python3 select_voices.py [--index ~/corpora/voices/devkit_meta/\\
                                      VOiCES_devkit__references__test_index.csv]
                             [--wav-dir ~/corpora/voices/wav]
                             [--out voices/manifest.tsv]
                             [--n 200] [--seed 20260905]
"""

import argparse
import collections
import csv
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flacwav  # noqa: E402


COLUMNS = flacwav.PART_A_COLUMNS + ["room", "distractor", "mic", "source_id"]

DEFAULT_INDEX = os.path.expanduser(
    "~/corpora/voices/devkit_meta/VOiCES_devkit__references__test_index.csv")

TAR_PREFIX = "VOiCES_devkit/"


def parse_query_name(q):
    """Lab41-SRI-VOiCES-<room>-<dist>-<sp>-<ch>-<sg>-<mc>-<type>-<pos>-<dg>."""
    p = q.split("-")
    if len(p) != 12 or p[0] != "Lab41":
        raise ValueError("unexpected VOiCES query name %r" % q)
    return {
        "room": p[3], "distractor": p[4], "speaker": p[5], "chapter": p[6],
        "segment": p[7], "mic_channel": "-".join(p[8:11]), "mic": p[10],
        "degrees": p[11],
    }


def load_index(path, out):
    rows = []
    with open(path, "r", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            f = parse_query_name(r["query_name"])
            f["query_name"] = r["query_name"]
            f["filename"] = r["filename"]
            f["source"] = r["source"]
            f["source_id"] = os.path.splitext(os.path.basename(r["source"]))[0]
            f["transcript"] = r["transcript"]
            f["duration_s"] = int(r["noisy_length"]) / float(r["noisy_sr"])
            f["sr"] = int(r["noisy_sr"])
            rows.append(f)
    out.write("index rows            %d\n" % len(rows))
    out.write("rooms                 %s\n"
              % sorted(set(r["room"] for r in rows)))
    out.write("distractors           %s\n"
              % sorted(set(r["distractor"] for r in rows)))
    out.write("mic channels          %s\n"
              % sorted(set(r["mic_channel"] for r in rows)))
    out.write("mic positions         %s\n"
              % sorted(set(r["mic"] for r in rows)))
    out.write("source segments       %d\n"
              % len(set(r["source_id"] for r in rows)))
    out.write("sample rates          %s\n" % sorted(set(r["sr"] for r in rows)))
    return rows


def draw(rows, n, seed, out):
    by_cell_seg = {}
    cells = set()
    segments = set()
    for r in rows:
        cell = (r["room"], r["distractor"], r["mic"])
        cells.add(cell)
        segments.add(r["source_id"])
        key = (cell, r["source_id"])
        if key in by_cell_seg:
            raise SystemExit("index is not a clean factorial: %r twice" % (key,))
        by_cell_seg[key] = r

    cells = sorted(cells)
    segments = sorted(segments)
    out.write("\ncells (room x distractor x mic position): %d\n" % len(cells))
    out.write("source segments available: %d\n" % len(segments))
    if len(by_cell_seg) != len(cells) * len(segments):
        out.write("WARNING: index is not fully crossed (%d rows vs %d x %d)\n"
                  % (len(by_cell_seg), len(cells), len(segments)))
    if n > len(segments):
        raise SystemExit("asked for %d rows but only %d distinct source "
                         "segments exist; a draw that big would repeat "
                         "transcripts" % (n, len(segments)))

    rng = random.Random(seed)
    counts = flacwav.quota(cells, n, rng)
    bag = []
    for cell in cells:
        bag.extend([cell] * counts[cell])
    rng.shuffle(bag)
    seg_order = list(segments)
    rng.shuffle(seg_order)
    seg_order = seg_order[:n]

    picked = []
    for seg, cell in zip(sorted(seg_order), bag):
        row = by_cell_seg.get((cell, seg))
        if row is None:
            raise SystemExit("no row for segment %s in cell %r" % (seg, cell))
        picked.append(row)
    picked.sort(key=lambda r: r["query_name"])

    out.write("quota per cell: %s\n" % sorted(collections.Counter(counts.values()).items()))
    got = collections.Counter((r["room"], r["distractor"], r["mic"]) for r in picked)
    out.write("\ndrawn per cell:\n")
    for cell in cells:
        out.write("  %-4s %-4s %-3s  %2d\n" % (cell[0], cell[1], cell[2], got[cell]))
    for axis, idx in (("room", "room"), ("distractor", "distractor"),
                      ("mic position", "mic")):
        c = collections.Counter(r[idx] for r in picked)
        out.write("marginal by %-12s %s\n" % (axis + ":", dict(sorted(c.items()))))
    out.write("distinct source segments in the draw: %d\n"
              % len(set(r["source_id"] for r in picked)))
    out.write("distinct transcripts in the draw:     %d\n"
              % len(set(r["transcript"] for r in picked)))
    out.write("distinct LibriSpeech speakers:        %d\n"
              % len(set(r["speaker"] for r in picked)))
    return picked


def main(argv=None):
    home = os.path.expanduser("~")
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--index", default=DEFAULT_INDEX)
    ap.add_argument("--wav-dir", default=os.path.join(home, "corpora/voices/wav"))
    ap.add_argument("--out", default=os.path.join(here, "voices", "manifest.tsv"))
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=20260905)
    args = ap.parse_args(argv)

    index = os.path.abspath(os.path.expanduser(args.index))
    wav_dir = os.path.abspath(os.path.expanduser(args.wav_dir))
    out_path = os.path.abspath(os.path.expanduser(args.out))
    out = sys.stdout

    out.write("index     %s\n" % index)
    out.write("wav dir   %s\n" % wav_dir)
    out.write("manifest  %s\n" % out_path)
    out.write("seed      %d\n" % args.seed)
    out.write("n         %d\n\n" % args.n)

    rows = load_index(index, out)
    picked = draw(rows, args.n, args.seed, out)

    manifest_rows = []
    for r in picked:
        # to_wav.py rebuilds this member path from the manifest; check it here.
        member = ("%sdistant-16k/speech/test/%s/%s/%s/%s.wav"
                  % (TAR_PREFIX, r["room"], r["distractor"], r["speaker"],
                     r["query_name"]))
        if member != TAR_PREFIX + r["filename"]:
            raise SystemExit("member path rule disagrees with the index:\n"
                             "  rule  %s\n  index %s" % (member, TAR_PREFIX + r["filename"]))
        dur = r["duration_s"]
        manifest_rows.append({
            "id": r["query_name"],
            "path": os.path.join(wav_dir, r["query_name"] + ".wav"),
            "duration_s": "%.3f" % dur,
            "reference": r["transcript"].replace("\t", " ").replace("\n", " "),
            "sha256": "PENDING",
            "under_8s": 1 if dur < 8.0 else 0,
            "room": r["room"],
            "distractor": r["distractor"],
            "mic": r["mic"],
            "source_id": r["source_id"],
        })

    durations = [float(r["duration_s"]) for r in manifest_rows]
    flacwav.describe(durations, "selection, full set", out)
    flacwav.describe([d for d in durations if d < 8.0],
                     "selection, under-8 s subset", out)
    out.write("\nNOTE: VOiCES segments are long; the under-8 s subset is %d "
              "rows. SLURP is the far-field set that covers 1-8 s speech.\n"
              % sum(1 for d in durations if d < 8.0))

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    flacwav.write_manifest(out_path, COLUMNS, manifest_rows)
    out.write("\nwrote %s (%d rows; sha256 is PENDING until to_wav.py runs)\n"
              % (out_path, len(manifest_rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
