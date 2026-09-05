#!/usr/bin/env python3
"""Round-trip intelligibility for the task 05 TTS bake-off.

Speak it, listen to it with the task 04 recogniser, score the words against
what we asked for. One listening folder in, one WER out.

    python3 bench/05/intelligibility.py \\
        --items bench/05/listen/<engine> \\
        --manifest bench/05/text/manifest.tsv \\
        --out bench/05/runs/<engine>/intelligibility

    python3 bench/05/intelligibility.py --self-test

Which recogniser, and why that one
----------------------------------
**The batch TDT role**: NeMo-Speech.cpp with NVIDIA's q8_0 GGUF of
``nvidia/parakeet-tdt-0.6b-v3``, through the task 04 adapter
``bench/04/adapters/nemo_speech_tdt.py`` -- *not* the cache-aware streaming
model ``nemo_speech_stream``. This instrument is measuring the TTS, so the
recogniser should be the most accurate one available and its latency is
irrelevant; the streaming model trades accuracy for a look-ahead budget we do
not need here, and with the endpointer off it still segments differently.
Task 04 measured both on the same corpus and the offline TDT is the accurate
role. The adapter is loaded from ``bench/04/`` unmodified.

It is invoked exactly the way ``bench/04/engines/nemo_speech/run.sh`` invokes
it: the prebuilt aarch64 + CUDA 13 release tree through its C ABI by ctypes,
so the *system* ``python3`` is enough -- no venv, no torch, nothing installed.
``NEMO_SPEECH_PREFIX`` and ``NEMO_SPEECH_TDT_MODEL`` default to what that
script sets and can be overridden.

Audio
-----
An engine's listening WAVs are at the engine's native rate (24 kHz for most).
The recogniser wants 16 kHz PCM16 mono, and this box has no ``ffmpeg``,
``sox`` or working ``torchaudio`` (task 04, Part A), so the resample happens in
process. If numpy is importable it is a band-limited FFT resample; otherwise a
stdlib polyphase windowed-sinc does the same job more slowly. Both are exact
enough that the choice does not move a WER.

Scoring
-------
``bench/04/wer.py`` is the scorer -- the same normalisation as the STT
bake-off, so the two tasks' numbers are comparable. This script writes the
Part A-shaped reference manifest it wants (columns ``id``, ``reference``,
``duration_s``) out of ``bench/05/text/manifest.tsv``'s ``text_plain``, writes
``hyps.tsv``, and calls ``wer.py`` as a subprocess.

Tags spoken aloud
-----------------
An engine that does not understand ``[whisper]`` may *say* the word. Every tag
name in the manifest is expanded to its words (``super happy`` -> ``super``,
``happy``) plus a few obvious spoken variants (``laughing``/``laugh``,
``sighs``/``sigh``), and an item is flagged when such a word appears in the
hypothesis and does *not* appear in ``text_plain``. That is a superset of real
tag leakage -- an engine that mangles a word into "happy" is flagged too -- so
the flag is a pointer at an item to listen to, and ``tags_spoken.csv`` names
the word and shows both strings.

Outputs, under ``--out``
------------------------
  ``hyps.tsv``          ``id<TAB>hypothesis``
  ``ref.tsv``           the Part A-format reference for ``wer.py``
  ``per_utt.csv``       ``wer.py``'s per-utterance output
  ``tags_spoken.csv``   ``id,word,text_plain,hyp`` for every flagged item
  ``summary.json``      corpus WER, the neutral/emotive split, the flag count,
                        the adapter's ``info()`` and the model path
"""

import argparse
import csv
import glob
import json
import math
import os
import re
import subprocess
import sys
import time
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
BENCH04 = os.path.join(REPO, "bench", "04")
TARGET_RATE = 16000

DEFAULT_PREFIX = "/home/ryan/build/nemo-speech/nemo-speech-0.1.0-linux-aarch64-cuda13"
DEFAULT_TDT = ("/home/ryan/build/nemo-speech/models/nvidia/parakeet-tdt-0.6b-v3/"
               "541d1f99c6b0c3cd0b11a95167540bb8edefd82b/"
               "parakeet-tdt-0.6b-v3.q8_0.gguf")

# tag word -> the spoken forms that count as the tag having been voiced
TAG_VARIANTS = {
    "laughing": ["laughing", "laugh", "laughs"],
    "sighs": ["sighs", "sigh", "sighing"],
    "whisper": ["whisper", "whispers", "whispering"],
}


# --------------------------------------------------------------------------
# audio
# --------------------------------------------------------------------------

def read_wav(path):
    """-> (list/array of float samples, rate). stdlib only."""
    with wave.open(path, "rb") as w:
        rate, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if width != 2:
        raise ValueError("%s: %d-byte samples; this instrument reads PCM16"
                         % (path, width))
    try:
        import numpy as np
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32)
        if ch > 1:
            x = x.reshape(-1, ch).mean(axis=1)
        return x, rate
    except ImportError:
        import array
        a = array.array("h")
        a.frombytes(raw)
        x = list(a)
        if ch > 1:
            x = [sum(x[i:i + ch]) / float(ch) for i in range(0, len(x), ch)]
        return x, rate


def resample_to_16k(x, rate_in):
    if rate_in == TARGET_RATE:
        return x
    try:
        import numpy as np
        n_in = len(x)
        n_out = int(round(n_in * TARGET_RATE / float(rate_in)))
        spec = np.fft.rfft(np.asarray(x, dtype=np.float64))
        keep = min(spec.size, n_out // 2 + 1)
        out = np.zeros(n_out // 2 + 1, dtype=complex)
        out[:keep] = spec[:keep]
        return np.fft.irfft(out, n=n_out) * (n_out / float(n_in))
    except ImportError:
        return _sinc_resample(x, rate_in, TARGET_RATE)


def _sinc_resample(x, rate_in, rate_out, half=16):
    """stdlib fallback: windowed-sinc interpolation with an anti-alias cutoff."""
    ratio = rate_out / float(rate_in)
    cutoff = min(1.0, ratio) * 0.95
    n_out = int(round(len(x) * ratio))
    out = [0.0] * n_out
    for i in range(n_out):
        centre = i / ratio
        i0 = int(math.floor(centre))
        acc = 0.0
        for k in range(i0 - half + 1, i0 + half + 1):
            if k < 0 or k >= len(x):
                continue
            t = centre - k
            if t == 0.0:
                w = 1.0
            else:
                arg = math.pi * cutoff * t
                w = math.sin(arg) / arg
            # Hann window over the 2*half support
            win = 0.5 * (1.0 + math.cos(math.pi * t / half)) if abs(t) < half else 0.0
            acc += x[k] * w * win
        out[i] = acc * cutoff
    return out


def to_pcm16(x):
    try:
        import numpy as np
        a = np.asarray(x)
        return np.clip(np.rint(a), -32768, 32767).astype("<i2").tobytes()
    except ImportError:
        import array
        return array.array("h", [max(-32768, min(32767, int(round(v))))
                                 for v in x]).tobytes()


# --------------------------------------------------------------------------
# recogniser
# --------------------------------------------------------------------------

def build_adapter(opts):
    if BENCH04 not in sys.path:
        sys.path.insert(0, BENCH04)
    from adapters import nemo_speech_tdt          # noqa: WPS433 (lazy on purpose)
    return nemo_speech_tdt.build(**opts)


def transcribe_dir(paths, opts, verbose=True):
    """-> (id -> hypothesis, meta dict). Every file through the adapter."""
    os.environ.setdefault("NEMO_SPEECH_PREFIX", DEFAULT_PREFIX)
    os.environ.setdefault("NEMO_SPEECH_TDT_MODEL", DEFAULT_TDT)

    ad = build_adapter(opts)
    t0 = time.monotonic()
    ad.load()
    load_s = time.monotonic() - t0

    hyps, audio_s, decode_s = {}, 0.0, 0.0
    try:
        for uid, path in paths:
            x, rate = read_wav(path)
            y = resample_to_16k(x, rate)
            pcm = to_pcm16(y)
            secs = len(pcm) / 2.0 / TARGET_RATE
            ad.open(uid)
            t1 = time.monotonic()
            ad.feed(pcm, secs)
            ad.end_of_speech()
            text = ""
            for ev in ad.events():
                if ev.get("type") == "final":
                    text = ev.get("text") or ""
            decode_s += time.monotonic() - t1
            ad.close()
            audio_s += secs
            hyps[uid] = text
            if verbose:
                sys.stdout.write("%-6s %6.2f s %5d Hz  %s\n"
                                 % (uid, secs, rate, text))
    finally:
        try:
            ad.shutdown()
        except Exception:                          # noqa: BLE001
            pass

    meta = {"adapter": "nemo_speech_tdt", "info": ad.info(),
            "load_s": round(load_s, 3), "audio_s": round(audio_s, 3),
            "decode_s": round(decode_s, 3),
            "rtf": round(decode_s / audio_s, 4) if audio_s else None}
    return hyps, meta


# --------------------------------------------------------------------------
# manifest, tags, scoring
# --------------------------------------------------------------------------

def read_manifest(path):
    with open(path, encoding="utf-8") as fh:
        return list(csv.DictReader(fh, delimiter="\t"))


def write_ref(rows, path, durations):
    """The Part A shape wer.py wants: id, reference (+ duration_s, carried)."""
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("id\treference\tduration_s\n")
        for r in rows:
            fh.write("%s\t%s\t%s\n" % (r["id"], r["text_plain"],
                                       "%.3f" % durations.get(r["id"], 0.0)))


def norm_words(text):
    """wer.py's normalisation, close enough for a word-membership test."""
    t = re.sub(r"[‘’ʼ`´]", "'", text).lower()
    t = t.replace("'", "")
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return set(t.split())


def tag_flags(rows, hyps):
    """Items where a tag word is in the hypothesis but not in the asked text."""
    out = []
    for r in rows:
        if not r["tags"]:
            continue
        hyp_words = norm_words(hyps.get(r["id"], ""))
        want_words = norm_words(r["text_plain"])
        spoken = set()
        for tag in r["tags"].split(","):
            for token in tag.split():
                for variant in TAG_VARIANTS.get(token, [token]):
                    v = variant.lower()
                    if v in hyp_words and v not in want_words:
                        spoken.add(v)
        for word in sorted(spoken):
            out.append({"id": r["id"], "word": word,
                        "text_plain": r["text_plain"],
                        "hyp": hyps.get(r["id"], "")})
    return out


def run_wer(ref_tsv, hyp_tsv, per_utt):
    cmd = [sys.executable, os.path.join(BENCH04, "wer.py"),
           "--ref", ref_tsv, "--hyp", hyp_tsv, "--out", per_utt]
    res = subprocess.run(cmd, capture_output=True, text=True)
    sys.stdout.write(res.stdout)
    if res.returncode != 0:
        sys.stderr.write(res.stderr)
        raise SystemExit("wer.py failed: %s" % " ".join(cmd))
    return res.stdout


def pooled_wer(per_utt_csv, ids=None):
    s = i = d = n = 0
    with open(per_utt_csv, newline="") as fh:
        for row in csv.DictReader(fh):
            if ids is not None and row["id"] not in ids:
                continue
            s += int(row["sub"]); i += int(row["ins"]); d += int(row["del"])
            n += int(row["n_ref"])
    return (s + i + d) / float(n) if n else float("nan"), n


# --------------------------------------------------------------------------
# commands
# --------------------------------------------------------------------------

def collect_items(items_dir, rows):
    """Match `NN-slug.wav` (or anything starting `NN-`/`NN.`) to manifest ids."""
    by_id = {r["id"]: r for r in rows}
    found = {}
    for path in sorted(glob.glob(os.path.join(items_dir, "*.wav"))):
        base = os.path.basename(path)
        m = re.match(r"^(\d{2})[-_.]", base)
        uid = m.group(1) if m else os.path.splitext(base)[0]
        if uid not in by_id:
            sys.stderr.write("skipping %s: no manifest id %r\n" % (base, uid))
            continue
        if uid in found:
            raise SystemExit("two files for id %s: %s and %s"
                             % (uid, found[uid], path))
        found[uid] = path
    missing = sorted(set(by_id) - set(found))
    if missing:
        sys.stderr.write("no audio for %d item(s): %s\n"
                         % (len(missing), ",".join(missing)))
    return [(uid, found[uid]) for uid in sorted(found)], missing


def run(args):
    rows = read_manifest(args.manifest)
    paths, missing = collect_items(args.items, rows)
    if not paths:
        raise SystemExit("no .wav in %s matched the manifest" % args.items)

    os.makedirs(args.out, exist_ok=True)
    hyps, meta = transcribe_dir(paths, args.adapter_opts)

    durations = {}
    for uid, path in paths:
        with wave.open(path, "rb") as w:
            durations[uid] = w.getnframes() / float(w.getframerate())

    hyp_tsv = os.path.join(args.out, "hyps.tsv")
    with open(hyp_tsv, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("id\thyp\n")
        for uid, _ in paths:
            fh.write("%s\t%s\n" % (uid, hyps[uid].replace("\t", " ")))

    ref_tsv = os.path.join(args.out, "ref.tsv")
    write_ref(rows, ref_tsv, durations)

    per_utt = os.path.join(args.out, "per_utt.csv")
    run_wer(ref_tsv, hyp_tsv, per_utt)

    flags = tag_flags(rows, hyps)
    flag_csv = os.path.join(args.out, "tags_spoken.csv")
    with open(flag_csv, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["id", "word", "text_plain", "hyp"])
        w.writeheader()
        for f in flags:
            w.writerow(f)

    neutral = {r["id"] for r in rows if r["kind"] == "neutral"}
    emotive = {r["id"] for r in rows if r["kind"] == "emotive"}
    all_wer, n_all = pooled_wer(per_utt)
    neu_wer, n_neu = pooled_wer(per_utt, neutral)
    emo_wer, n_emo = pooled_wer(per_utt, emotive)

    summary = dict(meta)
    summary.update({
        "items_dir": os.path.abspath(args.items),
        "manifest": os.path.abspath(args.manifest),
        "n_items": len(paths), "missing_ids": missing,
        "wer": round(all_wer, 5), "ref_words": n_all,
        "wer_neutral": round(neu_wer, 5), "ref_words_neutral": n_neu,
        "wer_emotive": round(emo_wer, 5), "ref_words_emotive": n_emo,
        "tags_spoken_items": sorted({f["id"] for f in flags}),
        "tags_spoken_n": len(flags),
    })
    with open(os.path.join(args.out, "summary.json"), "w") as fh:
        json.dump(summary, fh, indent=2, sort_keys=True)
        fh.write("\n")

    sys.stdout.write(
        "\nWER %.2f%% over %d manifest items, %d of them with audio "
        "(%d ref words)\n    neutral %.2f%%   emotive %.2f%%\n"
        "tags spoken aloud: %d item(s) %s\nwrote %s\n"
        % (100 * all_wer, len(rows), len(paths), n_all,
           100 * neu_wer, 100 * emo_wer,
           len({f["id"] for f in flags}),
           ",".join(sorted({f["id"] for f in flags})) or "-", args.out))
    return 0


def self_test(args):
    """Three LibriSpeech WAVs with their own references: WER should be ~2 %."""
    corpus = os.path.join(BENCH04, "corpus", "manifest.tsv")
    rows = read_manifest(corpus)[:args.n]
    paths = [(r["id"], r["path"]) for r in rows]
    out = args.out or os.path.join(HERE, "runs", "intelligibility-selftest")
    os.makedirs(out, exist_ok=True)

    hyps, meta = transcribe_dir(paths, args.adapter_opts)

    hyp_tsv = os.path.join(out, "hyps.tsv")
    with open(hyp_tsv, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("id\thyp\n")
        for uid, _ in paths:
            fh.write("%s\t%s\n" % (uid, hyps[uid].replace("\t", " ")))
    ref_tsv = os.path.join(out, "ref.tsv")
    with open(ref_tsv, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("id\treference\tduration_s\n")
        for r in rows:
            fh.write("%s\t%s\t%s\n" % (r["id"], r["reference"], r["duration_s"]))
    per_utt = os.path.join(out, "per_utt.csv")
    run_wer(ref_tsv, hyp_tsv, per_utt)
    wer, n = pooled_wer(per_utt)
    with open(os.path.join(out, "summary.json"), "w") as fh:
        json.dump(dict(meta, wer=round(wer, 5), ref_words=n,
                       corpus=corpus, n_items=len(paths)),
                  fh, indent=2, sort_keys=True)
        fh.write("\n")
    ok = wer <= 0.05
    sys.stdout.write("\nself-test WER %.2f%% over %d utterances (%d ref words)"
                     "\nself-test: %s (task 04 measured ~2 %% for this role)\n"
                     % (100 * wer, len(paths), n, "PASS" if ok else "FAIL"))
    return 0 if ok else 1


def parse_opts(pairs):
    out = {}
    for p in pairs or []:
        k, _, v = p.partition("=")
        if v.lower() in ("true", "false"):
            out[k] = v.lower() == "true"
        else:
            try:
                out[k] = int(v)
            except ValueError:
                try:
                    out[k] = float(v)
                except ValueError:
                    out[k] = v
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--items", help="a listening folder of WAVs")
    ap.add_argument("--manifest", default=os.path.join(HERE, "text", "manifest.tsv"))
    ap.add_argument("--out", help="output directory")
    ap.add_argument("--adapter-opt", action="append", metavar="k=v",
                    help="passed to the task 04 adapter (model=, gpu=, ...)")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("-n", type=int, default=3, help="--self-test: utterances")
    args = ap.parse_args(argv)
    args.adapter_opts = parse_opts(args.adapter_opt)

    if args.self_test:
        return self_test(args)
    if not args.items or not args.out:
        ap.error("--items and --out are required (or --self-test)")
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
