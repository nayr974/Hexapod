#!/usr/bin/env python3
"""Select the fixed SLURP far-field subset for the task 04 STT bake-off (Part F).

Standard library only. No numpy, no soundfile, no ffmpeg.

SLURP recorded each prompt twice or more: once on a close-talk headset and once
or more through far-field microphones in a room. The naming convention (SLURP
``README.md``, "Brief overview") is that **the ``-headset`` suffix marks the
close-talk variant**, so every recording whose file name does *not* end in
``-headset.flac`` is a far-field recording. This script only ever selects those.

What it does
------------
1. Reads ``dataset/slurp/test.jsonl`` (the test split, 2974 entries) and
   ``dataset/slurp/metadata.json`` from the SLURP repo.
2. For each entry, keeps the recordings without the ``-headset`` suffix whose
   FLAC actually exists under ``--audio-root``.
3. Draws a seeded stratified subset: the strata are the 18 SLURP *scenarios*
   (``calendar``, ``play``, ``qa``, ...), because that is the only balancing
   variable the SLURP metadata offers -- see "What the metadata does not have"
   below. Each scenario contributes ``n // 18`` entries, with the ``n % 18``
   remainder handed to randomly chosen scenarios.
4. For each drawn entry, picks exactly *one* of its far-field recordings with
   the same rng, so one utterance appears once.
5. Reads each FLAC's duration out of its STREAMINFO header (no decoding) and
   writes ``manifest.tsv``.

What the metadata does not have
-------------------------------
The brief asked to balance over recording position / headset type if the
metadata carries it. It does not. The only per-recording fields in
``metadata.json`` are ``ansid``, ``recid``, ``status`` and ``usrid``; the only
per-recording fields in ``test.jsonl`` are ``file``, ``wer``, ``ent_wer`` and
``status``. There is no microphone id, no distance, no room and no device
field. ``usrid`` encodes the speaker's gender and whether English is their
first language (``FE-488`` = female, native English), so the script reports the
gender / nativeness split of the draw for the record but does not stratify on
it. The far-field / close-talk distinction is the file-name suffix only.

The reference transcript
------------------------
``reference`` is the **``sentence`` field of ``dataset/slurp/test.jsonl``**.
That is SLURP's normalised transcript: lower case, no punctuation, numerals
spelled out, and it is the field every published SLURP ASR recipe scores
against. ``metadata.json`` also carries ``sentence_normalised`` (and
``sentence_original``, the raw prompt as typed). On the test split
``sentence`` equals ``sentence_normalised`` for 2685 of 2974 entries; where
they differ, ``sentence_normalised`` is often the worse reference (it drops
words -- ``"send email to"`` where the utterance is ``"send email to
jessica"`` -- and expands ``9:30`` as ``"nine hundred and thirty"``).
``--reference-field`` can select ``sentence_normalised`` or
``sentence_original`` instead; the default is ``sentence``, and the manifest
that is committed was built with the default.

Manifest columns (tab separated, one header row)
------------------------------------------------
The Part A six, then three more:

``id``            ``slurp-<slurp_id>-<recid>``, unique per row
``path``          absolute path of the converted 16 kHz PCM16 mono WAV
``duration_s``    from the source FLAC's STREAMINFO header, 3 decimals
``reference``     see above
``sha256``        SHA-256 of the converted WAV, ``PENDING`` before conversion
``under_8s``      ``1`` when ``duration_s < 8.0``, else ``0``
``scenario``      SLURP scenario, the stratification variable
``action``        SLURP action
``recording_id``  the source FLAC's file name, e.g. ``audio-1497872916.flac``

``to_wav.py --corpus slurp`` converts the FLACs and fills ``sha256``.

Usage
-----
    python3 select_slurp.py [--repo-meta ~/corpora/slurp/meta]
                            [--audio-root ~/corpora/slurp/slurp_real]
                            [--wav-dir ~/corpora/slurp/wav]
                            [--out slurp/manifest.tsv]
                            [--n 200] [--seed 20260905]
"""

import argparse
import collections
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flacwav  # noqa: E402


HEADSET_SUFFIX = "-headset.flac"

COLUMNS = flacwav.PART_A_COLUMNS + ["scenario", "action", "recording_id"]


def is_far_field(filename):
    """SLURP README: the ``-headset`` suffix marks the close-talk variant."""
    return not filename.endswith(HEADSET_SUFFIX)


def load_entries(test_jsonl, metadata_json, audio_root, reference_field, out):
    with open(metadata_json, "r", encoding="utf-8") as fh:
        meta = json.load(fh)

    entries = []
    n_lines = 0
    no_far = 0
    missing_audio = 0
    for line in open(test_jsonl, "r", encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        n_lines += 1
        rec = json.loads(line)
        sid = str(rec["slurp_id"])
        m = meta.get(sid, {})
        if reference_field == "sentence":
            reference = rec["sentence"]
        else:
            reference = m.get(reference_field)
        if not reference:
            continue

        far = []
        for r in rec["recordings"]:
            name = r["file"]
            if not is_far_field(name):
                continue
            src = os.path.join(audio_root, name)
            if not os.path.exists(src):
                missing_audio += 1
                continue
            rmeta = m.get("recordings", {}).get(name, {})
            far.append({
                "file": name,
                "src": src,
                "recid": rmeta.get("recid", ""),
                "usrid": rmeta.get("usrid", "UNK"),
                "status": r.get("status", ""),
                "wer": r.get("wer", ""),
            })
        if not far:
            no_far += 1
            continue
        far.sort(key=lambda d: d["file"])
        entries.append({
            "slurp_id": rec["slurp_id"],
            "scenario": rec["scenario"],
            "action": rec["action"],
            "intent": rec.get("intent", ""),
            "reference": reference,
            "far": far,
        })

    out.write("test.jsonl entries          %d\n" % n_lines)
    out.write("entries with far-field audio %d\n" % len(entries))
    out.write("entries with none            %d "
              "(no non-headset recording, or its FLAC is absent)\n" % no_far)
    out.write("far-field files listed but absent from --audio-root: %d\n"
              % missing_audio)
    return entries


def draw(entries, n, seed, out):
    rng = random.Random(seed)
    by_scenario = collections.defaultdict(list)
    for e in entries:
        by_scenario[e["scenario"]].append(e)
    for v in by_scenario.values():
        v.sort(key=lambda e: e["slurp_id"])

    scenarios = sorted(by_scenario)
    counts = flacwav.quota(scenarios, n, rng)
    out.write("\nstrata: %d scenarios, quota %s\n"
              % (len(scenarios), sorted(set(counts.values()))))
    picked = []
    for s in scenarios:
        pool = by_scenario[s]
        k = counts[s]
        if k > len(pool):
            raise SystemExit("scenario %s has %d entries, need %d" % (s, len(pool), k))
        chosen = rng.sample(pool, k)
        for e in chosen:
            rec = rng.choice(e["far"])
            picked.append((e, rec))
        out.write("  %-16s pool %4d  drawn %3d\n" % (s, len(pool), k))
    picked.sort(key=lambda er: (er[0]["slurp_id"], er[1]["file"]))
    return picked


def main(argv=None):
    home = os.path.expanduser("~")
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo-meta", default=os.path.join(home, "corpora/slurp/meta"),
                    help="directory holding test.jsonl and metadata.json")
    ap.add_argument("--audio-root", default=os.path.join(home, "corpora/slurp/slurp_real"))
    ap.add_argument("--wav-dir", default=os.path.join(home, "corpora/slurp/wav"))
    ap.add_argument("--out", default=os.path.join(here, "slurp", "manifest.tsv"))
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=20260905)
    ap.add_argument("--reference-field", default="sentence",
                    choices=["sentence", "sentence_normalised", "sentence_original"])
    args = ap.parse_args(argv)

    repo_meta = os.path.abspath(os.path.expanduser(args.repo_meta))
    audio_root = os.path.abspath(os.path.expanduser(args.audio_root))
    wav_dir = os.path.abspath(os.path.expanduser(args.wav_dir))
    out_path = os.path.abspath(os.path.expanduser(args.out))
    out = sys.stdout

    out.write("test.jsonl      %s\n" % os.path.join(repo_meta, "test.jsonl"))
    out.write("metadata.json   %s\n" % os.path.join(repo_meta, "metadata.json"))
    out.write("audio root      %s\n" % audio_root)
    out.write("wav dir         %s\n" % wav_dir)
    out.write("manifest        %s\n" % out_path)
    out.write("seed            %d\n" % args.seed)
    out.write("n               %d\n" % args.n)
    out.write("reference field %s\n\n" % args.reference_field)

    entries = load_entries(os.path.join(repo_meta, "test.jsonl"),
                           os.path.join(repo_meta, "metadata.json"),
                           audio_root, args.reference_field, out)
    n_far = sum(len(e["far"]) for e in entries)
    out.write("far-field recordings available %d across %d entries\n"
              % (n_far, len(entries)))

    picked = draw(entries, args.n, args.seed, out)

    rows = []
    durations = []
    bad_format = []
    for e, rec in picked:
        rate, channels, bits, total, _md5 = flacwav.flac_streaminfo(rec["src"])
        if (rate, channels, bits) != (16000, 1, 16):
            bad_format.append((rec["file"], rate, channels, bits))
        dur = total / float(rate)
        durations.append(dur)
        uid = "slurp-%d-%s" % (e["slurp_id"], rec["recid"] or
                               os.path.splitext(rec["file"])[0])
        rows.append({
            "id": uid,
            "path": os.path.join(wav_dir, uid + ".wav"),
            "duration_s": "%.3f" % dur,
            "reference": e["reference"].replace("\t", " ").replace("\n", " "),
            "sha256": "PENDING",
            "under_8s": 1 if dur < 8.0 else 0,
            "scenario": e["scenario"],
            "action": e["action"],
            "recording_id": rec["file"],
            "_usrid": rec["usrid"],
        })

    if bad_format:
        out.write("\nWARNING: %d selected FLACs are not 16 kHz mono 16-bit:\n"
                  % len(bad_format))
        for name, rate, ch, bits in bad_format[:10]:
            out.write("  %s: %d Hz, %d ch, %d bit\n" % (name, rate, ch, bits))

    if len(set(r["id"] for r in rows)) != len(rows):
        raise SystemExit("duplicate ids in the draw")

    flacwav.describe(durations, "selection, full set", out)
    flacwav.describe([d for d in durations if d < 8.0],
                     "selection, under-8 s subset", out)

    def _split_usrid(u):
        """FO-488 -> ('F', 'O'); UNK-323 -> ('UNK', 'UNK')."""
        head = u.split("-")[0]
        if head == "UNK" or len(head) != 2:
            return "UNK", "UNK"
        return head[0], head[1]

    gender = collections.Counter(_split_usrid(r["_usrid"])[0] for r in rows)
    native = collections.Counter(_split_usrid(r["_usrid"])[1] for r in rows)
    out.write("\nspeaker mix from usrid (not a stratum): gender %s, "
              "native-language %s\n" % (dict(gender), dict(native)))
    out.write("distinct speakers %d, distinct scenarios %d, distinct actions %d\n"
              % (len(set(r["_usrid"] for r in rows)),
                 len(set(r["scenario"] for r in rows)),
                 len(set(r["action"] for r in rows))))

    for r in rows:
        del r["_usrid"]
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    flacwav.write_manifest(out_path, COLUMNS, rows)
    out.write("\nwrote %s (%d rows; sha256 is PENDING until to_wav.py runs)\n"
              % (out_path, len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
