#!/usr/bin/env python3
"""Task 04, Part C candidate 4: first-transcription probe for
Whisper large-v3-turbo through CTranslate2 CUDA (faster-whisper), batch-only.

This is the "does it run at all, and what does one transcription cost" script
that the build log quotes. It is NOT the bake-off pass; the bake-off pass is
`bench/04/stream_feed.py --engine ct2` through
`bench/04/adapters/ctranslate2_whisper.py`.

What it records, per compute type:
  - model load wall time
  - host RSS and `free -h`-equivalent delta across the load
  - GPU memory used, before and after load, from nvidia-smi
  - first-transcription latency (cold, i.e. including CUDA kernel autotune)
  - warm transcription latency, median of N repeats
  - the transcript itself, next to the manifest reference

It also settles which audio decode path works on this box. There is no
ffmpeg, sox or flac binary here, so:
  - "pyav"  : hand faster-whisper the WAV path and let it decode with the
              ffmpeg libraries bundled in the `av` wheel
  - "stdlib": decode the WAV with the standard library `wave` module into a
              float32 numpy array and hand that over instead
Both are attempted and both results are printed.

Run it with the task 04 venv. The venv has a .pth that preloads the
self-built CUDA libctranslate2, so no environment is needed:

    /home/ryan/venvs/ct2/bin/python bench/04/engines/ct2/run.py

If that preload is ever removed, the equivalent is:

    LD_LIBRARY_PATH=/home/ryan/build/ct2-install/lib:\
    /home/ryan/venvs/ct2/lib/python3.12/site-packages/nvidia/cudnn/lib:\
    /usr/local/cuda/lib64 /home/ryan/venvs/ct2/bin/python ...
"""

import argparse
import json
import os
import statistics
import subprocess
import sys
import time
import wave

MODEL_REPO = "mobiuslabsgmbh/faster-whisper-large-v3-turbo"
MODEL_REVISION = "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf"
MANIFEST = "/home/ryan/Repos/Hexapod/bench/04/corpus/manifest.tsv"


# ---------------------------------------------------------------- measurement

def meminfo_kb():
    """MemAvailable and MemFree in kB, the same numbers `free -h` prints."""
    out = {}
    with open("/proc/meminfo") as fh:
        for line in fh:
            k, _, v = line.partition(":")
            if k in ("MemTotal", "MemFree", "MemAvailable", "Cached"):
                out[k] = int(v.split()[0])
    return out


def rss_kb():
    with open("/proc/self/status") as fh:
        for line in fh:
            if line.startswith("VmRSS:"):
                return int(line.split()[1])
    return 0


def gpu_mem_mib():
    """Used GPU memory in MiB, or None if nvidia-smi will not say.

    On GB10 the memory is unified and `memory.total` reports [N/A]; the used
    figure is still reported and is the one that matters here.
    """
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=20, check=True,
        ).stdout.strip().splitlines()[0].strip()
        return float(out)
    except Exception:
        return None


def human_gib(kb):
    return round(kb / 1024.0 / 1024.0, 3)


# --------------------------------------------------------------------- audio

def read_wav_stdlib(path):
    """Decode a 16 kHz mono PCM16 WAV with the standard library only.

    Returns (float32 numpy array in [-1, 1), sample_rate, duration_s).
    This is the fallback the Part A note asks about: no ffmpeg, no sox, no
    flac binary, no torchaudio.
    """
    import numpy as np

    with wave.open(path, "rb") as wf:
        n_ch = wf.getnchannels()
        width = wf.getsampwidth()
        rate = wf.getframerate()
        frames = wf.getnframes()
        raw = wf.readframes(frames)
    if width != 2:
        raise ValueError(f"{path}: expected PCM16, got sampwidth={width}")
    pcm = np.frombuffer(raw, dtype="<i2")
    if n_ch != 1:
        pcm = pcm.reshape(-1, n_ch).mean(axis=1)
    audio = (pcm.astype("float32") / 32768.0)
    return audio, rate, len(audio) / float(rate)


def make_tone_wav(path, seconds=3.0, rate=16000, freq=440.0):
    """A 3 s tone via the standard library, for when the corpus is absent.

    Whisper on a pure tone produces junk or nothing; the point of this file is
    only to prove the pipeline moves audio end to end.
    """
    import array
    import math

    n = int(seconds * rate)
    buf = array.array("h", (int(12000 * math.sin(2 * math.pi * freq * i / rate))
                            for i in range(n)))
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(buf.tobytes())
    return path


def pick_utterance(manifest, want_id=None):
    """One manifest row, preferring a short one so the number is comparable
    with the robot's 1-8 s utterances."""
    if not os.path.exists(manifest):
        return None
    rows = []
    with open(manifest) as fh:
        header = fh.readline().rstrip("\n").split("\t")
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) != len(header):
                continue
            rows.append(dict(zip(header, parts)))
    if not rows:
        return None
    if want_id:
        for r in rows:
            if r["id"] == want_id:
                return r
    under = [r for r in rows if r.get("under_8s") == "1"]
    pool = under or rows
    # deterministic: the first short utterance in manifest order
    return pool[0]


# ----------------------------------------------------------------------- main

def transcribe_once(model, audio, **kw):
    """One full transcription. faster-whisper's `transcribe` returns a lazy
    generator, so the list() is where the work actually happens; timing
    without it measures nothing."""
    t0 = time.monotonic()
    segments, info = model.transcribe(audio, **kw)
    segs = list(segments)
    dt = time.monotonic() - t0
    text = " ".join(s.text.strip() for s in segs).strip()
    return dt, text, info, len(segs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--compute-type", action="append", default=None,
                    help="repeatable; default float16 then int8_float16")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--wav", default=None, help="override the WAV to use")
    ap.add_argument("--utt-id", default=None, help="manifest id to use")
    ap.add_argument("--repeats", type=int, default=5,
                    help="warm transcriptions after the cold one")
    ap.add_argument("--beam-size", type=int, default=1,
                    help="1 = greedy, which is what a voice gateway would use")
    ap.add_argument("--language", default="en")
    ap.add_argument("--json-out", default=None)
    args = ap.parse_args()

    compute_types = args.compute_type or ["float16", "int8_float16"]

    print("=" * 72)
    print("task 04 part C candidate 4 - CTranslate2 CUDA / faster-whisper")
    print("=" * 72)

    import ctranslate2
    print(f"ctranslate2           {ctranslate2.__version__}")
    print(f"cuda_device_count     {ctranslate2.get_cuda_device_count()}")
    print(f"cuda compute types    {sorted(ctranslate2.get_supported_compute_types('cuda'))}")
    print(f"libctranslate2        {getattr(ctranslate2, '__file__', '?')}")

    import faster_whisper
    print(f"faster_whisper        {getattr(faster_whisper, '__version__', 'n/a')}")
    print(f"model repo            {MODEL_REPO}")
    print(f"model revision        {MODEL_REVISION}")
    print()

    # ---- audio -----------------------------------------------------------
    row = pick_utterance(MANIFEST, args.utt_id)
    reference = None
    if args.wav:
        wav = args.wav
        source = "explicit --wav"
    elif row and os.path.exists(row["path"]):
        wav = row["path"]
        reference = row["reference"]
        source = f"manifest row {row['id']} ({row['duration_s']} s)"
    else:
        wav = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tone_3s.wav")
        make_tone_wav(wav)
        source = "generated 3 s 440 Hz tone (no corpus present)"
    audio_np, rate, dur = read_wav_stdlib(wav)
    print(f"audio                 {wav}")
    print(f"  source              {source}")
    print(f"  {rate} Hz, {dur:.3f} s, {audio_np.shape[0]} samples")
    if reference:
        print(f"  reference           {reference}")
    print()

    results = {
        "ctranslate2": ctranslate2.__version__,
        "faster_whisper": getattr(faster_whisper, "__version__", None),
        "cuda_device_count": ctranslate2.get_cuda_device_count(),
        "model_repo": MODEL_REPO,
        "model_revision": MODEL_REVISION,
        "wav": wav,
        "audio_source": source,
        "duration_s": dur,
        "reference": reference,
        "device": args.device,
        "beam_size": args.beam_size,
        "runs": [],
    }

    from faster_whisper import WhisperModel

    for ct in compute_types:
        print("-" * 72)
        print(f"compute_type = {ct}")
        print("-" * 72)

        mem0 = meminfo_kb()
        rss0 = rss_kb()
        gpu0 = gpu_mem_mib()

        t0 = time.monotonic()
        model = WhisperModel(
            MODEL_REPO,
            revision=MODEL_REVISION,
            device=args.device,
            compute_type=ct,
        )
        load_s = time.monotonic() - t0

        mem1 = meminfo_kb()
        rss1 = rss_kb()
        gpu1 = gpu_mem_mib()

        print(f"load_s                {load_s:.3f}")
        print(f"host RSS             {human_gib(rss0)} -> {human_gib(rss1)} GiB "
              f"(delta {human_gib(rss1 - rss0)} GiB)")
        print(f"MemAvailable         {human_gib(mem0['MemAvailable'])} -> "
              f"{human_gib(mem1['MemAvailable'])} GiB "
              f"(delta {human_gib(mem1['MemAvailable'] - mem0['MemAvailable'])} GiB)")
        if gpu0 is not None and gpu1 is not None:
            print(f"GPU memory.used      {gpu0:.0f} -> {gpu1:.0f} MiB "
                  f"(delta {gpu1 - gpu0:+.0f} MiB)")

        kw = dict(language=args.language, beam_size=args.beam_size,
                  vad_filter=False, condition_on_previous_text=False)

        run = {
            "compute_type": ct,
            "load_s": load_s,
            "rss_before_gib": human_gib(rss0),
            "rss_after_gib": human_gib(rss1),
            "rss_delta_gib": human_gib(rss1 - rss0),
            "mem_available_before_gib": human_gib(mem0["MemAvailable"]),
            "mem_available_after_gib": human_gib(mem1["MemAvailable"]),
            "mem_available_delta_gib": human_gib(
                mem1["MemAvailable"] - mem0["MemAvailable"]),
            "gpu_used_before_mib": gpu0,
            "gpu_used_after_mib": gpu1,
            "decode_paths": {},
        }

        # --- decode path A: hand over the path, faster-whisper uses PyAV ---
        print()
        print("  decode path 'pyav' (WAV path -> faster-whisper -> av/ffmpeg libs)")
        try:
            dt_cold, text_cold, info, n = transcribe_once(model, wav, **kw)
            print(f"    cold latency      {dt_cold:.3f} s "
                  f"(RTF {dt_cold / dur:.3f}, {n} segment(s))")
            print(f"    text              {text_cold!r}")
            warm = []
            for _ in range(args.repeats):
                d, _t, _i, _n = transcribe_once(model, wav, **kw)
                warm.append(d)
            print(f"    warm latency      p50 {statistics.median(warm):.3f} s, "
                  f"min {min(warm):.3f} s, max {max(warm):.3f} s "
                  f"(RTF p50 {statistics.median(warm) / dur:.3f})")
            run["decode_paths"]["pyav"] = {
                "ok": True,
                "cold_s": dt_cold,
                "warm_s": warm,
                "warm_p50_s": statistics.median(warm),
                "rtf_p50": statistics.median(warm) / dur,
                "text": text_cold,
                "language": getattr(info, "language", None),
                "language_probability": getattr(info, "language_probability", None),
            }
        except Exception as e:
            import traceback
            print(f"    FAILED            {type(e).__name__}: {e}")
            traceback.print_exc()
            run["decode_paths"]["pyav"] = {
                "ok": False,
                "error": f"{type(e).__name__}: {e}",
            }

        # --- decode path B: stdlib wave -> float32 numpy ------------------
        print()
        print("  decode path 'stdlib' (wave module -> float32 numpy -> faster-whisper)")
        try:
            dt_cold, text_cold, info, n = transcribe_once(model, audio_np, **kw)
            print(f"    cold latency      {dt_cold:.3f} s "
                  f"(RTF {dt_cold / dur:.3f}, {n} segment(s))")
            print(f"    text              {text_cold!r}")
            warm = []
            for _ in range(args.repeats):
                d, _t, _i, _n = transcribe_once(model, audio_np, **kw)
                warm.append(d)
            print(f"    warm latency      p50 {statistics.median(warm):.3f} s, "
                  f"min {min(warm):.3f} s, max {max(warm):.3f} s "
                  f"(RTF p50 {statistics.median(warm) / dur:.3f})")
            run["decode_paths"]["stdlib"] = {
                "ok": True,
                "cold_s": dt_cold,
                "warm_s": warm,
                "warm_p50_s": statistics.median(warm),
                "rtf_p50": statistics.median(warm) / dur,
                "text": text_cold,
                "language": getattr(info, "language", None),
                "language_probability": getattr(info, "language_probability", None),
            }
        except Exception as e:
            import traceback
            print(f"    FAILED            {type(e).__name__}: {e}")
            traceback.print_exc()
            run["decode_paths"]["stdlib"] = {
                "ok": False,
                "error": f"{type(e).__name__}: {e}",
            }

        results["runs"].append(run)
        del model
        print()

    if args.json_out:
        with open(args.json_out, "w") as fh:
            json.dump(results, fh, indent=2)
        print(f"wrote {args.json_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
