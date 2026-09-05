#!/usr/bin/env python3
"""Convert the selected LibriSpeech FLACs to 16 kHz PCM16 mono WAV.

Python standard library only -- no pip package is installed for this. Neither
``ffmpeg`` nor ``sox`` nor the ``flac`` CLI exists on this box (recorded in
``CORPUS.md``), so the FLAC decode is done by calling the *system* shared
library ``libsndfile.so.1`` through :mod:`ctypes`. libsndfile is already
installed as a distribution package (``libsndfile1``, which pulls in
``libFLAC``); nothing is added to any Python environment, and the system
Python is not written to.

A ``--backend torchaudio`` path exists as the fallback the brief names, using
``/home/ryan/venvs/vllm/bin/python`` out of process (that venv has torchaudio
but not soundfile). ``--backend auto`` prefers libsndfile.

The WAV is written with the stdlib :mod:`wave` module: 1 channel, 2 bytes per
sample, 16000 frames per second, little-endian PCM -- i.e. the exact format the
streaming harness feeds. LibriSpeech is already 16 kHz mono 16-bit, so the
conversion is a container change and is bit-exact; the script refuses any file
that is not 16 kHz mono rather than silently resampling.

After conversion it rewrites the manifest's ``sha256`` column in place with the
SHA-256 of each converted WAV.

Usage
-----
    python3 flac2wav.py [--manifest manifest.tsv]
                        [--root ~/corpora/librispeech/test-clean]
                        [--wav-dir ~/corpora/librispeech/wav]
                        [--backend auto|libsndfile|torchaudio]
                        [--force]
"""

import argparse
import ctypes
import hashlib
import os
import subprocess
import sys
import time
import wave


SFM_READ = 0x10
TARGET_RATE = 16000
TARGET_CHANNELS = 1


class SF_INFO(ctypes.Structure):
    _fields_ = [
        ("frames", ctypes.c_int64),
        ("samplerate", ctypes.c_int),
        ("channels", ctypes.c_int),
        ("format", ctypes.c_int),
        ("sections", ctypes.c_int),
        ("seekable", ctypes.c_int),
    ]


class SndFile(object):
    """Minimal ctypes binding to the parts of libsndfile we need."""

    def __init__(self, soname="libsndfile.so.1"):
        self.lib = ctypes.CDLL(soname)
        self.lib.sf_open.argtypes = [ctypes.c_char_p, ctypes.c_int,
                                     ctypes.POINTER(SF_INFO)]
        self.lib.sf_open.restype = ctypes.c_void_p
        self.lib.sf_close.argtypes = [ctypes.c_void_p]
        self.lib.sf_close.restype = ctypes.c_int
        self.lib.sf_readf_short.argtypes = [ctypes.c_void_p,
                                            ctypes.POINTER(ctypes.c_short),
                                            ctypes.c_int64]
        self.lib.sf_readf_short.restype = ctypes.c_int64
        self.lib.sf_strerror.argtypes = [ctypes.c_void_p]
        self.lib.sf_strerror.restype = ctypes.c_char_p
        self.lib.sf_command.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                        ctypes.c_void_p, ctypes.c_int]
        self.lib.sf_command.restype = ctypes.c_int

    def version(self):
        buf = ctypes.create_string_buffer(128)
        self.lib.sf_command(None, 0x1000, buf, 128)  # SFC_GET_LIB_VERSION
        return buf.value.decode("ascii", "replace")

    def read_pcm16_mono(self, path):
        """Return (bytes of little-endian PCM16, sample_rate, frames)."""
        info = SF_INFO()
        handle = self.lib.sf_open(path.encode("utf-8"), SFM_READ,
                                  ctypes.byref(info))
        if not handle:
            raise IOError("%s: %s" % (path, self.lib.sf_strerror(None).decode()))
        try:
            if info.samplerate != TARGET_RATE or info.channels != TARGET_CHANNELS:
                raise ValueError(
                    "%s: %d Hz / %d ch, expected %d Hz mono; this script does "
                    "not resample" % (path, info.samplerate, info.channels,
                                      TARGET_RATE))
            buf = (ctypes.c_short * int(info.frames))()
            got = self.lib.sf_readf_short(handle, buf, ctypes.c_int64(info.frames))
            if got != info.frames:
                raise IOError("%s: read %d of %d frames" % (path, got, info.frames))
            return bytes(memoryview(buf).cast("B")), info.samplerate, int(got)
        finally:
            self.lib.sf_close(handle)


TORCHAUDIO_SNIPPET = r"""
import sys, wave, torch, torchaudio
src, dst = sys.argv[1], sys.argv[2]
wav, sr = torchaudio.load(src)
assert sr == 16000 and wav.shape[0] == 1, (sr, tuple(wav.shape))
pcm = (wav[0] * 32768.0).clamp(-32768, 32767).to(torch.int16).numpy().tobytes()
w = wave.open(dst, "wb"); w.setnchannels(1); w.setsampwidth(2)
w.setframerate(16000); w.writeframes(pcm); w.close()
print(len(pcm) // 2)
"""


def torchaudio_convert(venv_python, src, dst):
    out = subprocess.run([venv_python, "-c", TORCHAUDIO_SNIPPET, src, dst],
                         capture_output=True, text=True,
                         env=dict(os.environ, CUDA_VISIBLE_DEVICES=""))
    if out.returncode != 0:
        raise IOError("torchaudio backend failed on %s: %s" % (src, out.stderr.strip()))
    return int(out.stdout.strip())


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def flac_path_for(root, uid):
    """1089-134686-0000 -> <root>/1089/134686/1089-134686-0000.flac"""
    parts = uid.split("-")
    if len(parts) != 3:
        raise ValueError("unexpected utterance id %r" % uid)
    return os.path.join(root, parts[0], parts[1], uid + ".flac")


def streaminfo_md5(flac):
    """The MD5 of the *unencoded* audio, stored in the FLAC STREAMINFO block."""
    with open(flac, "rb") as fh:
        if fh.read(4) != b"fLaC":
            raise ValueError("%s: not a FLAC file" % flac)
        fh.read(4)                      # metadata block header
        return fh.read(34)[18:34].hex()


def verify(rows, root):
    """Check every WAV against the manifest sha256 and the FLAC's own MD5."""
    bad_sha = bad_md5 = missing = 0
    total_frames = 0
    for row in rows:
        dst = row["path"]
        if not os.path.exists(dst):
            sys.stdout.write("MISSING  %s\n" % dst)
            missing += 1
            continue
        got = sha256_file(dst)
        if got != row["sha256"]:
            sys.stdout.write("SHA256   %s: manifest %s, file %s\n"
                             % (row["id"], row["sha256"], got))
            bad_sha += 1
        with wave.open(dst, "rb") as w:
            pcm = w.readframes(w.getnframes())
            total_frames += w.getnframes()
        want = streaminfo_md5(flac_path_for(root, row["id"]))
        if hashlib.md5(pcm).hexdigest() != want:
            sys.stdout.write("MD5      %s: decoded PCM does not match the FLAC "
                             "STREAMINFO MD5\n" % row["id"])
            bad_md5 += 1
    sys.stdout.write("verified %d rows: %d missing, %d sha256 mismatches, "
                     "%d PCM MD5 mismatches\n"
                     % (len(rows), missing, bad_sha, bad_md5))
    sys.stdout.write("total audio %.2f s (%.2f min)\n"
                     % (total_frames / float(TARGET_RATE),
                        total_frames / float(TARGET_RATE) / 60.0))
    return 1 if (missing or bad_sha or bad_md5) else 0


def main(argv=None):
    home = os.path.expanduser("~")
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", default=os.path.join(here, "manifest.tsv"))
    ap.add_argument("--root", default=os.path.join(home, "corpora/librispeech/test-clean"))
    ap.add_argument("--wav-dir", default=os.path.join(home, "corpora/librispeech/wav"))
    ap.add_argument("--backend", default="auto",
                    choices=["auto", "libsndfile", "torchaudio"])
    ap.add_argument("--venv-python", default="/home/ryan/venvs/vllm/bin/python")
    ap.add_argument("--force", action="store_true",
                    help="reconvert even when the WAV already exists")
    ap.add_argument("--verify", action="store_true",
                    help="convert nothing: check every WAV against the manifest's "
                         "sha256 and against the source FLAC's STREAMINFO MD5")
    args = ap.parse_args(argv)

    manifest = os.path.abspath(os.path.expanduser(args.manifest))
    root = os.path.abspath(os.path.expanduser(args.root))
    wav_dir = os.path.abspath(os.path.expanduser(args.wav_dir))
    os.makedirs(wav_dir, exist_ok=True)

    backend = args.backend
    snd = None
    if backend in ("auto", "libsndfile"):
        try:
            snd = SndFile()
            backend = "libsndfile"
        except OSError as exc:
            if args.backend == "libsndfile":
                raise SystemExit("libsndfile not loadable: %s" % exc)
            sys.stdout.write("libsndfile not loadable (%s), falling back\n" % exc)
            backend = "torchaudio"

    sys.stdout.write("manifest  %s\n" % manifest)
    sys.stdout.write("flac root %s\n" % root)
    sys.stdout.write("wav dir   %s\n" % wav_dir)
    sys.stdout.write("backend   %s%s\n"
                     % (backend, " " + snd.version() if snd else " via " + args.venv_python))

    with open(manifest, "r", encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    header = lines[0].split("\t")
    rows = [dict(zip(header, ln.split("\t"))) for ln in lines[1:] if ln]
    for col in ("id", "path", "duration_s", "reference", "sha256", "under_8s"):
        if col not in header:
            raise SystemExit("manifest is missing the %r column" % col)

    if args.verify:
        return verify(rows, root)

    t0 = time.time()
    converted = skipped = 0
    total_frames = 0
    for i, row in enumerate(rows, 1):
        uid = row["id"]
        src = flac_path_for(root, uid)
        dst = row["path"] or os.path.join(wav_dir, uid + ".wav")
        if os.path.dirname(dst) != wav_dir:
            dst = os.path.join(wav_dir, uid + ".wav")
        if os.path.exists(dst) and not args.force:
            skipped += 1
        else:
            if backend == "libsndfile":
                pcm, rate, frames = snd.read_pcm16_mono(src)
                out = wave.open(dst, "wb")
                out.setnchannels(TARGET_CHANNELS)
                out.setsampwidth(2)
                out.setframerate(rate)
                out.writeframes(pcm)
                out.close()
            else:
                frames = torchaudio_convert(args.venv_python, src, dst)
            converted += 1
        with wave.open(dst, "rb") as chk:
            if (chk.getnchannels(), chk.getsampwidth(), chk.getframerate()) != \
                    (TARGET_CHANNELS, 2, TARGET_RATE):
                raise SystemExit("%s: wrong WAV format %s" %
                                 (dst, (chk.getnchannels(), chk.getsampwidth(),
                                        chk.getframerate())))
            nframes = chk.getnframes()
        total_frames += nframes
        wav_dur = nframes / float(TARGET_RATE)
        if abs(wav_dur - float(row["duration_s"])) > 0.001:
            raise SystemExit("%s: WAV is %.3f s, manifest says %s s"
                             % (dst, wav_dur, row["duration_s"]))
        row["path"] = dst
        row["sha256"] = sha256_file(dst)
        if i % 25 == 0 or i == len(rows):
            sys.stdout.write("  %3d/%d  %s  %.2f s\n"
                             % (i, len(rows), uid, wav_dur))
    elapsed = time.time() - t0

    with open(manifest, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\t".join(header) + "\n")
        for row in rows:
            fh.write("\t".join(row[c] for c in header) + "\n")

    sys.stdout.write("\nconverted %d, already present %d, %d rows total\n"
                     % (converted, skipped, len(rows)))
    sys.stdout.write("audio %.2f s (%.2f min), wall %.2f s, %.1fx realtime\n"
                     % (total_frames / float(TARGET_RATE),
                        total_frames / float(TARGET_RATE) / 60.0,
                        elapsed,
                        (total_frames / float(TARGET_RATE)) / max(elapsed, 1e-9)))
    sys.stdout.write("sha256 column filled in %s\n" % manifest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
