#!/usr/bin/env python3
"""Build the task 05 reference-voice clips from LibriSpeech test-clean.

Python standard library only. There is no ``ffmpeg``, ``sox`` or ``flac`` CLI
on this box and ``torchaudio`` cannot decode anything here (task 04, Part A),
so the FLAC decode goes through the *system* ``libsndfile.so.1`` by ctypes --
the same path ``bench/04/corpus/flac2wav.py`` established. Nothing is
installed and the system Python is not written to.

Writes, into this directory:

  ref-librispeech-5105.wav   speaker 5105 (M), one utterance, 29.140 s
                             -- the stand-in reference voice every engine
                             clones until Ryan's own clip arrives.
  same-5105.wav              speaker 5105, a *different* chapter, 26.140 s
                             -- the fidelity self-test's "same speaker,
                             different recording" case.
  other-7021.wav             speaker 7021 (M), 10.315 s
                             -- the fidelity floor: a different speaker of the
                             same sex, which is the conservative floor.

All three are 16 kHz PCM16 mono, which is what LibriSpeech already is; the
conversion is a container change and is bit-exact (verified against the FLAC
STREAMINFO MD5).

    python3 bench/05/ref/make_ref.py [--root ~/corpora/librispeech/test-clean]
    python3 bench/05/ref/make_ref.py --verify
"""

import argparse
import ctypes
import hashlib
import os
import sys
import wave

SFM_READ = 0x10
RATE = 16000

# id -> output basename. A list of ids is concatenated with 0.3 s of silence.
CLIPS = [
    ("ref-librispeech-5105.wav", ["5105-28241-0015"]),
    ("same-5105.wav", ["5105-28233-0007"]),
    ("other-7021.wav", ["7021-79740-0011"]),
]
GAP_S = 0.3


class SF_INFO(ctypes.Structure):
    _fields_ = [("frames", ctypes.c_int64), ("samplerate", ctypes.c_int),
                ("channels", ctypes.c_int), ("format", ctypes.c_int),
                ("sections", ctypes.c_int), ("seekable", ctypes.c_int)]


class SndFile(object):
    """The parts of libsndfile this script needs (see flac2wav.py)."""

    def __init__(self, soname="libsndfile.so.1"):
        self.lib = ctypes.CDLL(soname)
        self.lib.sf_open.argtypes = [ctypes.c_char_p, ctypes.c_int,
                                     ctypes.POINTER(SF_INFO)]
        self.lib.sf_open.restype = ctypes.c_void_p
        self.lib.sf_close.argtypes = [ctypes.c_void_p]
        self.lib.sf_readf_short.argtypes = [ctypes.c_void_p,
                                            ctypes.POINTER(ctypes.c_short),
                                            ctypes.c_int64]
        self.lib.sf_readf_short.restype = ctypes.c_int64
        self.lib.sf_strerror.argtypes = [ctypes.c_void_p]
        self.lib.sf_strerror.restype = ctypes.c_char_p
        self.lib.sf_command.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                        ctypes.c_void_p, ctypes.c_int]

    def version(self):
        buf = ctypes.create_string_buffer(128)
        self.lib.sf_command(None, 0x1000, buf, 128)   # SFC_GET_LIB_VERSION
        return buf.value.decode("ascii", "replace")

    def read_pcm16_mono(self, path):
        info = SF_INFO()
        h = self.lib.sf_open(path.encode("utf-8"), SFM_READ, ctypes.byref(info))
        if not h:
            raise IOError("%s: %s" % (path, self.lib.sf_strerror(None).decode()))
        try:
            if info.samplerate != RATE or info.channels != 1:
                raise ValueError("%s: %d Hz / %d ch, expected %d Hz mono"
                                 % (path, info.samplerate, info.channels, RATE))
            buf = (ctypes.c_short * int(info.frames))()
            got = self.lib.sf_readf_short(h, buf, ctypes.c_int64(info.frames))
            if got != info.frames:
                raise IOError("%s: read %d of %d frames" % (path, got, info.frames))
            return bytes(memoryview(buf).cast("B"))
        finally:
            self.lib.sf_close(h)


def flac_path(root, uid):
    a, b, _ = uid.split("-")
    return os.path.join(root, a, b, uid + ".flac")


def transcript(root, uid):
    a, b, _ = uid.split("-")
    trans = os.path.join(root, a, b, "%s-%s.trans.txt" % (a, b))
    with open(trans) as fh:
        for line in fh:
            i, text = line.rstrip("\n").split(" ", 1)
            if i == uid:
                return text
    raise KeyError(uid)


def streaminfo_md5(path):
    with open(path, "rb") as fh:
        if fh.read(4) != b"fLaC":
            raise ValueError("%s: not a FLAC file" % path)
        fh.read(4)
        return fh.read(34)[18:34].hex()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main(argv=None):
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=os.path.expanduser(
        "~/corpora/librispeech/test-clean"))
    ap.add_argument("--out-dir", default=here)
    ap.add_argument("--verify", action="store_true",
                    help="only re-check the written WAVs")
    args = ap.parse_args(argv)

    snd = SndFile()
    sys.stdout.write("libsndfile %s\n" % snd.version())
    gap = b"\x00\x00" * int(RATE * GAP_S)

    for name, uids in CLIPS:
        dst = os.path.join(args.out_dir, name)
        parts = []
        for uid in uids:
            src = flac_path(args.root, uid)
            pcm = snd.read_pcm16_mono(src)
            if hashlib.md5(pcm).hexdigest() != streaminfo_md5(src):
                raise IOError("%s: decoded PCM does not match the FLAC "
                              "STREAMINFO MD5" % uid)
            parts.append(pcm)
        pcm = gap.join(parts)
        if not args.verify:
            with wave.open(dst, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(RATE)
                w.writeframes(pcm)
        with wave.open(dst, "rb") as w:
            n = w.getnframes()
            assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (RATE, 1, 2)
        sys.stdout.write("%-28s %s  %7.3f s  %8d B  sha256=%s\n"
                         % (name, "+".join(uids), n / float(RATE),
                            os.path.getsize(dst), sha256_file(dst)))
        for uid in uids:
            sys.stdout.write("    %s  %s\n" % (uid, transcript(args.root, uid)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
