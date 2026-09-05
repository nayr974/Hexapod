#!/usr/bin/env python3
"""Materialise the far-field WAVs named by a manifest, and fill its sha256 column.

Standard library only, system ``python3``. This is the Part F counterpart of
Part A's ``bench/04/corpus/flac2wav.py``; the FLAC decoder it uses *is* that
file's ``SndFile`` ctypes binding to the system ``libsndfile.so.1``, imported
through ``flacwav.py`` rather than copied.

The two corpora need different source handling, so ``--corpus`` picks one:

``--corpus slurp``
    Source is a FLAC under ``--audio-root``, named by the manifest's
    ``recording_id`` column. Decoded with libsndfile to 16 kHz PCM16 mono.
    SLURP's ``slurp_real`` audio is already 16 kHz mono 16-bit, so this is a
    container change and is bit-exact; the script refuses anything that is not,
    rather than resampling silently.

``--corpus voices``
    Source is a WAV *inside* ``VOiCES_devkit.tar.gz``. The Lab41 S3 bucket
    publishes the corpus only as whole tarballs -- there are no per-file keys --
    so the members are pulled out by streaming the archive once
    (``tarfile`` mode ``r|gz``) and writing only the members the manifest names.
    Each extracted WAV's RIFF header is then checked to be 16 kHz / mono /
    PCM16; one that is not is re-encoded through libsndfile.

Both modes write ``<wav-dir>/<id>.wav``, check the written file's length
against the manifest's ``duration_s``, and rewrite the manifest's ``sha256``
column in place.

``--verify`` converts nothing and only re-checks: every WAV's SHA-256 against
the manifest, its RIFF header against 16 kHz mono PCM16, and its frame count
against ``duration_s``.

Usage
-----
    python3 to_wav.py --corpus slurp
    python3 to_wav.py --corpus voices
    python3 to_wav.py --corpus slurp  --verify
    python3 to_wav.py --corpus voices --verify
"""

import argparse
import os
import sys
import tarfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flacwav  # noqa: E402


HOME = os.path.expanduser("~")
HERE = os.path.dirname(os.path.abspath(__file__))

DEFAULTS = {
    "slurp": {
        "manifest": os.path.join(HERE, "slurp", "manifest.tsv"),
        "wav_dir": os.path.join(HOME, "corpora/slurp/wav"),
        "audio_root": os.path.join(HOME, "corpora/slurp/slurp_real"),
        "tarball": None,
    },
    "voices": {
        "manifest": os.path.join(HERE, "voices", "manifest.tsv"),
        "wav_dir": os.path.join(HOME, "corpora/voices/wav"),
        "audio_root": None,
        "tarball": os.path.join(HOME, "corpora/voices/VOiCES_devkit.tar.gz"),
    },
}


# --------------------------------------------------------------------------

def check_written(dst, row):
    nframes = flacwav.assert_target_format(dst)
    got = nframes / float(flacwav.TARGET_RATE)
    want = float(row["duration_s"])
    if abs(got - want) > 0.001:
        raise SystemExit("%s: WAV is %.3f s, manifest says %.3f s"
                         % (dst, got, want))
    return nframes


def convert_slurp(rows, wav_dir, audio_root, force, out):
    snd = flacwav.sndfile()
    out.write("backend   libsndfile %s\n" % snd.version())
    converted = skipped = 0
    frames = 0
    t0 = time.time()
    for i, row in enumerate(rows, 1):
        dst = os.path.join(wav_dir, row["id"] + ".wav")
        src = os.path.join(audio_root, row["recording_id"])
        if os.path.exists(dst) and not force:
            skipped += 1
        else:
            pcm, rate, _n = snd.read_pcm16_mono(src)
            flacwav.write_pcm16_wav(dst, pcm, rate)
            converted += 1
        frames += check_written(dst, row)
        row["path"] = dst
        row["sha256"] = flacwav.sha256_file(dst)
        if i % 50 == 0 or i == len(rows):
            out.write("  %3d/%d  %s\n" % (i, len(rows), row["id"]))
    return converted, skipped, frames, time.time() - t0


def convert_voices(rows, wav_dir, tarball, force, out):
    """One streaming pass over VOiCES_devkit.tar.gz, writing only what we need."""
    wanted = {}
    for row in rows:
        dst = os.path.join(wav_dir, row["id"] + ".wav")
        wanted.setdefault(row["source_member"], []).append((row, dst))

    todo = dict(wanted)
    skipped = 0
    if not force:
        for member, pairs in list(todo.items()):
            if all(os.path.exists(d) for _r, d in pairs):
                del todo[member]
                skipped += len(pairs)

    t0 = time.time()
    seen = 0
    if todo:
        out.write("streaming %s for %d members\n" % (tarball, len(todo)))
        with tarfile.open(tarball, mode="r|gz") as tar:
            for member in tar:
                seen += 1
                pairs = todo.get(member.name)
                if pairs is None:
                    continue
                data = tar.extractfile(member).read()
                for _row, dst in pairs:
                    with open(dst, "wb") as fh:
                        fh.write(data)
                del todo[member.name]
                out.write("  %3d left  %s\n" % (len(todo), os.path.basename(dst)))
                if not todo:
                    break
    if todo:
        raise SystemExit("not found in the archive after %d members: %s"
                         % (seen, sorted(todo)[:5]))
    elapsed = time.time() - t0

    frames = 0
    converted = 0
    snd = None
    for row in rows:
        dst = os.path.join(wav_dir, row["id"] + ".wav")
        rate, ch, width, _n = flacwav.wav_info(dst)
        if (rate, ch, width) != (flacwav.TARGET_RATE, flacwav.TARGET_CHANNELS,
                                 flacwav.TARGET_WIDTH):
            out.write("  re-encoding %s (%d Hz / %d ch / %d B)\n"
                      % (row["id"], rate, ch, width))
            if snd is None:
                snd = flacwav.sndfile()
            pcm, srate, _n = snd.read_pcm16_mono(dst)
            flacwav.write_pcm16_wav(dst, pcm, srate)
            converted += 1
        frames += check_written(dst, row)
        row["path"] = dst
        row["sha256"] = flacwav.sha256_file(dst)
    if converted:
        out.write("re-encoded %d files that were not 16 kHz mono PCM16\n" % converted)
    else:
        out.write("all %d extracted WAVs were already 16 kHz mono PCM16; "
                  "no re-encode\n" % len(rows))
    return len(wanted) - skipped, skipped, frames, elapsed


def verify(rows, wav_dir, out):
    missing = bad_sha = bad_fmt = bad_dur = 0
    frames = 0
    for row in rows:
        dst = row["path"] or os.path.join(wav_dir, row["id"] + ".wav")
        if not os.path.exists(dst):
            out.write("MISSING  %s\n" % dst)
            missing += 1
            continue
        got = flacwav.sha256_file(dst)
        if got != row["sha256"]:
            out.write("SHA256   %s: manifest %s, file %s\n"
                      % (row["id"], row["sha256"], got))
            bad_sha += 1
        try:
            n = flacwav.assert_target_format(dst)
        except ValueError as exc:
            out.write("FORMAT   %s\n" % exc)
            bad_fmt += 1
            continue
        frames += n
        if abs(n / float(flacwav.TARGET_RATE) - float(row["duration_s"])) > 0.001:
            out.write("DURATION %s: WAV %.3f s, manifest %s s\n"
                      % (row["id"], n / float(flacwav.TARGET_RATE),
                         row["duration_s"]))
            bad_dur += 1
    out.write("verified %d rows: %d missing, %d sha256 mismatches, %d format "
              "mismatches, %d duration mismatches\n"
              % (len(rows), missing, bad_sha, bad_fmt, bad_dur))
    out.write("total audio %.2f s (%.2f min)\n"
              % (frames / float(flacwav.TARGET_RATE),
                 frames / float(flacwav.TARGET_RATE) / 60.0))
    return 1 if (missing or bad_sha or bad_fmt or bad_dur) else 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corpus", required=True, choices=["slurp", "voices"])
    ap.add_argument("--manifest")
    ap.add_argument("--wav-dir")
    ap.add_argument("--audio-root", help="slurp: directory of slurp_real FLACs")
    ap.add_argument("--tarball", help="voices: VOiCES_devkit.tar.gz")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args(argv)

    d = DEFAULTS[args.corpus]
    manifest = os.path.abspath(os.path.expanduser(args.manifest or d["manifest"]))
    wav_dir = os.path.abspath(os.path.expanduser(args.wav_dir or d["wav_dir"]))
    os.makedirs(wav_dir, exist_ok=True)
    out = sys.stdout

    header, rows = flacwav.read_manifest(manifest)
    out.write("corpus    %s\n" % args.corpus)
    out.write("manifest  %s (%d rows)\n" % (manifest, len(rows)))
    out.write("wav dir   %s\n" % wav_dir)

    if args.verify:
        return verify(rows, wav_dir, out)

    if args.corpus == "slurp":
        audio_root = os.path.abspath(os.path.expanduser(
            args.audio_root or d["audio_root"]))
        out.write("audio     %s\n" % audio_root)
        conv, skip, frames, elapsed = convert_slurp(rows, wav_dir, audio_root,
                                                    args.force, out)
    else:
        tarball = os.path.abspath(os.path.expanduser(args.tarball or d["tarball"]))
        out.write("archive   %s\n" % tarball)
        for row in rows:
            row["source_member"] = voices_member(row)
        conv, skip, frames, elapsed = convert_voices(rows, wav_dir, tarball,
                                                     args.force, out)
        for row in rows:
            row.pop("source_member", None)

    flacwav.write_manifest(manifest, header, rows)
    dur = frames / float(flacwav.TARGET_RATE)
    out.write("\nmaterialised %d, already present %d, %d rows total\n"
              % (conv, skip, len(rows)))
    out.write("audio %.2f s (%.2f min), wall %.2f s, %.1fx realtime\n"
              % (dur, dur / 60.0, elapsed, dur / max(elapsed, 1e-9)))
    out.write("sha256 column filled in %s\n" % manifest)
    return 0


def voices_member(row):
    """Rebuild the tar member path of a VOiCES distant-16k speech WAV from its id.

    ``Lab41-SRI-VOiCES-rm4-babb-sp4899-ch032639-sg0029-mc01-stu-clo-dg160``
    -> ``VOiCES_devkit/distant-16k/speech/test/rm4/babb/sp4899/<id>.wav``

    ``select_voices.py`` checks this rule against the devkit index's own
    ``filename`` column for every selected row before writing the manifest, and
    ``convert_voices`` raises if a member is not in the archive. The ``test``
    element is the split the manifest is drawn from.
    """
    p = row["id"].split("-")
    room, distractor, speaker = p[3], p[4], p[5]
    return ("VOiCES_devkit/distant-16k/speech/test/%s/%s/%s/%s.wav"
            % (room, distractor, speaker, row["id"]))


if __name__ == "__main__":
    sys.exit(main())
