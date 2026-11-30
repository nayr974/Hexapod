"""704b: render the three listening sentences through a running voice server and
compare them, byte for byte, with the 704 clips (r50 = 50 reference frames of
codec context, live8 = the whole reference, upstream's call).

Uncollected (bench/). Run it before and after applying the drop-in:

    python3 -I bench/704b/live_check.py                 # the LIVE unit, 192.168.88.3:8013
    python3 -I bench/704b/live_check.py --url http://127.0.0.1:8015 --keyfile none   # a bench copy

The key is TTS_API_KEY from ~/.config/hexapod/speech-box.env, read by a parser
and never printed. Each request is what the brain sends for a clause: voice
ref_voice, response_format pcm, the voice's own seed/chunk/sampling. The clips
are each sentence's PCM followed by 400 ms of zeros (bench/704/clips.py.txt).
Before the drop-in the live render should equal live8.wav; after, r50.wav.
The reference clips are read from review/704 by git (they are not on main).
"""
import argparse
import json
import os
import subprocess
import time
import urllib.request

TEXTS = [
    "Karaoke. I have been sitting here philosophizing about a goose"
    " while you were warming up your voice.",
    "I would pick something with a chorus I could get wrong convincingly.",
    "I will back you up. But I am doing it lying down.",
]
GAP = b"\0" * (2 * 24000 * 400 // 1000)
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def key_from(path):
    if path == "none":
        return ""
    for line in open(os.path.expanduser(path)):
        if line.startswith("TTS_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def clip_pcm(ref, path):
    wav = subprocess.run(["git", "-C", REPO, "show", f"{ref}:{path}"], check=True,
                         capture_output=True).stdout
    i = wav.index(b"data") + 8  # the RIFF data chunk written by the stdlib wave module
    return wav[i:]


def render(url, key, text):
    body = json.dumps({"model": "tts-1", "input": text, "voice": "ref_voice",
                       "response_format": "pcm"}).encode()
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(f"{url}/v1/audio/speech", data=body, headers=headers)
    t0 = time.perf_counter()
    first = None
    out = b""
    with urllib.request.urlopen(req, timeout=120) as r:
        while True:
            b = r.read(4096)
            if not b:
                break
            if first is None:
                first = (time.perf_counter() - t0) * 1000.0
            out += b
    return out, first, (time.perf_counter() - t0) * 1000.0


def snr_db(a, b):
    import array
    import math
    x, y = array.array("h", a), array.array("h", b)
    n = min(len(x), len(y))
    s = sum(float(v) * v for v in x[:n])
    e = sum((float(x[i]) - y[i]) ** 2 for i in range(n))
    return float("inf") if e == 0 else 10 * math.log10(s / e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://192.168.88.3:8013")
    ap.add_argument("--keyfile", default="~/.config/hexapod/speech-box.env")
    ap.add_argument("--ref", default="origin/review/704")
    a = ap.parse_args()
    key = key_from(a.keyfile)
    got = b""
    for i, t in enumerate(TEXTS):
        pcm, fb, total = render(a.url, key, t)
        audio_s = len(pcm) / 48000.0
        print(f"s{i}: first byte {fb:.0f} ms, {audio_s:.2f} s audio in {total:.0f} ms "
              f"({audio_s / (total / 1000.0):.2f}x real time)")
        got += pcm + GAP
    for name, path in (("r50", "bench/704/clips2/r50.wav"), ("live8", "bench/704/clips/live8.wav")):
        want = clip_pcm(a.ref, path)
        same = got == want
        print(f"against {name}.wav: {'BYTE-EQUAL' if same else 'differs'} "
              f"({len(got)} vs {len(want)} bytes; SNR {snr_db(want, got):.1f} dB)")


if __name__ == "__main__":
    main()
