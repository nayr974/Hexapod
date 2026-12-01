"""714b: render the r50 three sentences and the ten short openings through a
running voice server, and compare them byte for byte with brief 714's clips
(review/714, bench/714/clips3): `*_live.wav` (the prompt before 714b) and
`*_tailother.wav` (the re-ordered prompt). Uncollected (bench/).

    python3 -I bench/714b/live_check.py                     # the LIVE unit, 192.168.88.3:8013
    python3 -I bench/714b/live_check.py --url http://127.0.0.1:8016 --keyfile none   # a bench copy

Before the apply the live server should match the `live` clips; after it, the
`tailother` ones. Each request is what the brain sends: voice ref_voice,
response_format pcm, and for each opening the instruct it was sent with live
(review/714 bench/714/raw3/openings10.json). The clips are each render's PCM
then 400 ms (sentences) or 600 ms (openings) of zeros (bench/714/round3.py.txt).
The key is TTS_API_KEY from ~/.config/hexapod/speech-box.env, read by a parser
and never printed. It holds the voice's lock for about 15 s of rendering.
"""
import argparse
import json
import os
import subprocess
import time
import urllib.request

SENT = [
    "Karaoke. I have been sitting here philosophizing about a goose"
    " while you were warming up your voice.",
    "I would pick something with a chorus I could get wrong convincingly.",
    "I will back you up. But I am doing it lying down.",
]
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def key_from(path):
    if path == "none":
        return ""
    for line in open(os.path.expanduser(path)):
        if line.startswith("TTS_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def git_show(ref, path):
    return subprocess.run(["git", "-C", REPO, "show", f"{ref}:{path}"],
                          check=True, capture_output=True).stdout


def pcm_of(wav):
    return wav[wav.index(b"data") + 8:]  # the RIFF data chunk written by the stdlib wave module


def render(url, key, text, instruct=None):
    body = {"model": "tts-1", "input": text, "voice": "ref_voice", "response_format": "pcm"}
    if instruct:
        body["instruct"] = instruct
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(f"{url}/v1/audio/speech", data=json.dumps(body).encode(),
                                 headers=headers)
    t0 = time.perf_counter()
    first, out = None, b""
    with urllib.request.urlopen(req, timeout=120) as r:
        while True:
            b = r.read(4096)
            if not b:
                break
            if first is None:
                first = (time.perf_counter() - t0) * 1000.0
            out += b
    return out, first


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://192.168.88.3:8013")
    ap.add_argument("--keyfile", default="~/.config/hexapod/speech-box.env")
    ap.add_argument("--ref", default="origin/review/714")
    a = ap.parse_args()
    key = key_from(a.keyfile)
    openings = json.loads(git_show(a.ref, "bench/714/raw3/openings10.json"))
    sent = b""
    for t in SENT:
        p, fb = render(a.url, key, t)
        print(f"sentence {t[:40]!r}: first byte {fb:.0f} ms, {len(p) / 48000:.2f} s")
        sent += p + b"\0" * (2 * 24000 * 400 // 1000)
    ops = b""
    for o in openings:
        p, fb = render(a.url, key, o["text"], o["style"])
        print(f"opening {o['text']!r:24s} ({o['style']}): first byte {fb:.0f} ms, "
              f"{len(p) / 48000:.2f} s")
        ops += p + b"\0" * (2 * 24000 * 600 // 1000)
    for prompt in ("live", "tailother"):
        r = pcm_of(git_show(a.ref, f"bench/714/clips3/r50_{prompt}.wav"))
        o = pcm_of(git_show(a.ref, f"bench/714/clips3/openings10_{prompt}.wav"))
        same_s = "BYTE-EQUAL" if sent == r else "differ"
        print(f"against the {prompt:9s} clips: sentences {same_s}, "
              f"openings {'BYTE-EQUAL' if ops == o else 'differ'}")


if __name__ == "__main__":
    main()
