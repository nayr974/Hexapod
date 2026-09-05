#!/usr/bin/env python3
"""Speaker-embedding cosine similarity: the task 05 clone-fidelity instrument.

One reference clip, one folder of synthesised items, one number per item.

    /home/ryan/venvs/nemo/bin/python bench/05/fidelity.py \\
        --ref bench/05/ref/ref-librispeech-5105.wav \\
        --items bench/05/listen/<engine> \\
        --out bench/05/runs/<engine>/fidelity.csv

    /home/ryan/venvs/nemo/bin/python bench/05/fidelity.py --self-test

Model
-----
NVIDIA NeMo ``EncDecSpeakerLabelModel``,
``nvidia/speakerverification_en_titanet_large``, pinned to HF revision
``0dc382f40121a5fbd34db10a2bb04d826c2be6a8`` (the single artefact
``speakerverification_en_titanet_large.nemo``). Chosen in
``bench/05/fidelity-scoping.md``: it is the only candidate already installable
on this arm64 box -- ``/home/ryan/venvs/nemo`` has nemo_toolkit 3.0.0 and torch
2.14+cu130 from task 04, so there is no new build and no new wheel to find.
The 192-dimensional TitaNet-L embedding is the model's own speaker-verification
output; similarity is plain cosine, which is what the model's verification
threshold is defined on.

Audio
-----
Everything is done in process with the stdlib ``wave`` module and numpy. There
is no ``ffmpeg``, ``sox`` or working ``torchaudio`` on this box (task 04, Part
A), and TitaNet wants 16 kHz mono, so:

* PCM16 (and PCM8/24/32) WAV is read with ``wave`` and converted to float32 in
  [-1, 1];
* stereo is averaged to mono;
* any sample rate is resampled to 16 kHz by band-limited FFT resampling
  (``rfft`` -> truncate/zero-pad -> ``irfft``), which is exact for a whole
  clip and needs no filter design. 24 kHz -> 16 kHz, an engine's native rate,
  is the common case.

Nothing is written to disk except the CSV and its summary JSON.

CUDA
----
Task 04's finding: create the CUDA context *before* loading weights. ``load()``
touches the device with a one-element tensor first, and any ``cudaSetDevice``
failure is printed verbatim with ``free -h`` beside it.

Output
------
``--out FILE`` is a CSV with one row per item::

    file,seconds,rate_in,cosine

and ``FILE`` with ``.csv`` replaced by ``.summary.json`` holds ``n``, ``p50``,
``mean``, ``min``, ``max``, the model revision and the load time. Both are
printed to stdout as well.
"""

import argparse
import glob
import json
import math
import os
import subprocess
import sys
import time
import wave

REPO_ID = "nvidia/speakerverification_en_titanet_large"
REVISION = "0dc382f40121a5fbd34db10a2bb04d826c2be6a8"
FILENAME = "speakerverification_en_titanet_large.nemo"
TARGET_RATE = 16000


# --------------------------------------------------------------------------
# audio
# --------------------------------------------------------------------------

def read_wav(path):
    """-> (float32 mono numpy array, original sample rate). stdlib + numpy."""
    import numpy as np

    with wave.open(path, "rb") as w:
        rate = w.getframerate()
        ch = w.getnchannels()
        width = w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if width == 2:
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 1:                       # WAV PCM8 is unsigned
        x = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif width == 4:
        x = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    elif width == 3:
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        v = (b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16))
        v = np.where(v & 0x800000, v - 0x1000000, v)
        x = v.astype(np.float32) / 8388608.0
    else:
        raise ValueError("%s: %d-byte samples are not supported" % (path, width))
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return np.ascontiguousarray(x), rate


def resample(x, rate_in, rate_out=TARGET_RATE):
    """Band-limited resample by FFT. Exact for a whole clip, no filter design."""
    import numpy as np

    if rate_in == rate_out or x.size == 0:
        return x
    n_in = x.size
    n_out = int(round(n_in * rate_out / float(rate_in)))
    spec = np.fft.rfft(x)
    keep = min(spec.size, n_out // 2 + 1)
    out_spec = np.zeros(n_out // 2 + 1, dtype=complex)
    out_spec[:keep] = spec[:keep]
    y = np.fft.irfft(out_spec, n=n_out) * (n_out / float(n_in))
    return y.astype(np.float32)


def load_audio(path):
    x, rate = read_wav(path)
    return resample(x, rate), rate


# --------------------------------------------------------------------------
# model
# --------------------------------------------------------------------------

class Embedder(object):
    def __init__(self, device="cuda", cache_dir=None):
        self.device = device
        self.cache_dir = cache_dir
        self.model = None
        self.load_s = None
        self.nemo_path = None

    def load(self):
        import torch

        t0 = time.monotonic()
        if self.device.startswith("cuda"):
            # Task 04: the CUDA context first, the weights after.
            try:
                torch.zeros(1, device=self.device)
                torch.cuda.synchronize()
            except Exception as exc:                 # noqa: BLE001
                free = subprocess.run(["free", "-h"], capture_output=True,
                                      text=True).stdout
                sys.stderr.write("CUDA context failed: %r\n%s\n" % (exc, free))
                raise
        from huggingface_hub import hf_hub_download
        from nemo.collections.asr.models import EncDecSpeakerLabelModel

        self.nemo_path = hf_hub_download(repo_id=REPO_ID, filename=FILENAME,
                                         revision=REVISION,
                                         cache_dir=self.cache_dir)
        model = EncDecSpeakerLabelModel.restore_from(self.nemo_path,
                                                     map_location=self.device)
        model.eval()
        self.model = model
        self.load_s = time.monotonic() - t0
        return self.load_s

    def embed(self, x):
        """float32 mono 16 kHz numpy array -> 1-D numpy embedding."""
        import numpy as np
        import torch

        if x.size < TARGET_RATE // 10:
            raise ValueError("clip shorter than 100 ms (%d samples)" % x.size)
        with torch.no_grad():
            sig = torch.as_tensor(np.ascontiguousarray(x, dtype=np.float32),
                                  device=self.device).unsqueeze(0)
            length = torch.tensor([sig.shape[1]], device=self.device)
            _, emb = self.model.forward(input_signal=sig, input_signal_length=length)
        return emb.squeeze(0).float().cpu().numpy()

    def embed_file(self, path):
        x, rate = load_audio(path)
        return self.embed(x), x.size / float(TARGET_RATE), rate


def cosine(a, b):
    import numpy as np

    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na == 0.0 or nb == 0.0:
        return float("nan")
    return float(np.dot(a, b) / (na * nb))


def percentile(values, q):
    if not values:
        return float("nan")
    s = sorted(values)
    if len(s) == 1:
        return s[0]
    pos = (len(s) - 1) * q
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


# --------------------------------------------------------------------------
# commands
# --------------------------------------------------------------------------

def run(args):
    items = sorted(glob.glob(os.path.join(args.items, "**", "*.wav"),
                             recursive=True))
    if not items:
        raise SystemExit("no .wav under %s" % args.items)

    emb = Embedder(device=args.device, cache_dir=args.cache_dir)
    load_s = emb.load()
    sys.stdout.write("titanet_large %s@%s loaded in %.2f s on %s\n"
                     % (REPO_ID, REVISION[:12], load_s, args.device))

    ref_vec, ref_secs, ref_rate = emb.embed_file(args.ref)
    sys.stdout.write("reference %s  %.3f s  %d Hz\n"
                     % (args.ref, ref_secs, ref_rate))

    rows, scores = [], []
    for path in items:
        try:
            vec, secs, rate = emb.embed_file(path)
            c = cosine(ref_vec, vec)
        except Exception as exc:                      # noqa: BLE001
            sys.stderr.write("%s: %s\n" % (path, exc))
            rows.append((os.path.basename(path), "", "", ""))
            continue
        rows.append((os.path.basename(path), "%.3f" % secs, str(rate), "%.4f" % c))
        scores.append(c)
        sys.stdout.write("%-40s %6.3f s %6d Hz  cos=%.4f\n"
                         % (os.path.basename(path), secs, rate, c))

    floor = None
    if args.floor:
        fvec, _, _ = emb.embed_file(args.floor)
        floor = cosine(ref_vec, fvec)
        sys.stdout.write("floor (%s): cos=%.4f\n"
                         % (os.path.basename(args.floor), floor))

    summary = {
        "model": REPO_ID, "revision": REVISION, "device": args.device,
        "load_s": round(load_s, 3), "ref": os.path.abspath(args.ref),
        "ref_seconds": round(ref_secs, 3),
        "items_dir": os.path.abspath(args.items),
        "n": len(scores), "n_failed": len(rows) - len(scores),
        "p50": percentile(scores, 0.5), "mean": (sum(scores) / len(scores))
        if scores else float("nan"),
        "min": min(scores) if scores else float("nan"),
        "max": max(scores) if scores else float("nan"),
        "floor": floor, "floor_file": args.floor,
    }

    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", newline="\n") as fh:
            fh.write("file,seconds,rate_in,cosine\n")
            for r in rows:
                fh.write(",".join(r) + "\n")
        sjson = os.path.splitext(args.out)[0] + ".summary.json"
        with open(sjson, "w") as fh:
            json.dump(summary, fh, indent=2, sort_keys=True)
            fh.write("\n")
        sys.stdout.write("wrote %s and %s\n" % (args.out, sjson))

    sys.stdout.write("n=%d  p50=%.4f  mean=%.4f  min=%.4f  max=%.4f%s\n"
                     % (summary["n"], summary["p50"], summary["mean"],
                        summary["min"], summary["max"],
                        "" if floor is None else "  floor=%.4f" % floor))
    return 0


def self_test(args):
    """ref vs itself, ref vs the same speaker elsewhere, ref vs another speaker."""
    here = os.path.dirname(os.path.abspath(__file__))
    ref = args.ref or os.path.join(here, "ref", "ref-librispeech-5105.wav")
    same = args.same or os.path.join(here, "ref", "same-5105.wav")
    other = args.floor or os.path.join(here, "ref", "other-7021.wav")

    emb = Embedder(device=args.device, cache_dir=args.cache_dir)
    load_s = emb.load()
    sys.stdout.write("model      %s\nrevision   %s\nartefact   %s\n"
                     "load       %.2f s on %s\n"
                     % (REPO_ID, REVISION, emb.nemo_path, load_s, args.device))

    vecs = {}
    for label, path in (("ref", ref), ("same", same), ("other", other)):
        v, secs, rate = emb.embed_file(path)
        vecs[label] = v
        sys.stdout.write("%-6s %-34s %7.3f s  %5d Hz  dim=%d\n"
                         % (label, os.path.basename(path), secs, rate, v.size))

    out = [
        ("ref vs itself", cosine(vecs["ref"], vecs["ref"])),
        ("ref vs same speaker, other recording", cosine(vecs["ref"], vecs["same"])),
        ("ref vs a different speaker (the floor)", cosine(vecs["ref"], vecs["other"])),
    ]
    sys.stdout.write("\n")
    for label, value in out:
        sys.stdout.write("%-40s %.4f\n" % (label, value))

    ok = (out[0][1] > 0.999 and out[1][1] > out[2][1] + 0.15)
    sys.stdout.write("\nself-test: %s\n" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ref", help="reference WAV")
    ap.add_argument("--items", help="directory of synthesised WAVs (recursive)")
    ap.add_argument("--out", help="per-file CSV to write")
    ap.add_argument("--floor", help="a different speaker's WAV, scored too")
    ap.add_argument("--same", help="--self-test: same speaker, other recording")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--cache-dir", default=None, help="HF cache directory")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)

    if args.self_test:
        return self_test(args)
    if not args.ref or not args.items:
        ap.error("--ref and --items are required (or --self-test)")
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
