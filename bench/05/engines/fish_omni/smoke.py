#!/usr/bin/env python3
"""Task 05 Part C candidate 2: the two-sentence smoke test for Fish s2-pro.

Not the pass -- `bench/05/tts_feed.py` is the pass. This is the minimum the
brief asks for before the harness exists: one neutral sentence with the cloned
reference voice and one carrying an inline tag, with the streaming behaviour
written down. Stdlib only, so it runs under any python on this box.

    python3 bench/05/engines/fish_omni/smoke.py [--url http://127.0.0.1:8010]

Writes `samples/*.wav` and `smoke.json` beside this file and prints a summary.

What it records, per sentence:
  * time to first audio byte, measured from just before the POST is written
  * every chunk's arrival time and size, so the granularity is a measurement
    and not a claim
  * real-time factor = synthesis wall time / audio duration
  * the engine's native sample rate, read out of a non-streaming WAV header
"""

import argparse
import json
import os
import sys
import time
import uuid
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
# Ryan's cloned-voice reference (bench/05/ref/PROVENANCE.md), with RRRobot's own
# speaker name and consent string: cortex/engines/fish-s2/run-fish-s2.sh:104,106.
REF_WAV = os.environ.get("FISH_REF_WAV",
                         os.path.join(REPO, "bench", "05", "ref", "voice.wav"))
REF_TXT = os.environ.get("FISH_REF_TXT",
                         os.path.join(REPO, "bench", "05", "ref", "voice.txt"))
REF_TEXT = open(REF_TXT, encoding="utf-8").read().strip()
VOICE = os.environ.get("FISH_VOICE", "sohee")
CONSENT = "Owner-provided reference for local TTS."

# manifest.tsv item 01 (neutral) and a whisper-tagged line in the same register.
# The tag syntax is Fish's own: lower-case free text in square brackets,
# prepended with one space (RRRobot cortex/engines/streaming_tts.py:151-196).
SENTENCES = [
    ("neutral", "Got it, I'm on my way."),
    ("tag-whisper", "[whisper] The others are still asleep, so I will keep this short."),
    ("tag-joyful", "[very excited] The whole loop ran clean on the first try!"),
]


def conn_for(url):
    import http.client
    import urllib.parse
    u = urllib.parse.urlsplit(url)
    return http.client.HTTPConnection(u.hostname, u.port or 80, timeout=300.0)


def upload_voice(url):
    with open(REF_WAV, "rb") as f:
        wav = f.read()
    b = "----hexapod%s" % uuid.uuid4().hex
    parts = []

    def field(n, v):
        parts.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n"
                      % (b, n, v)).encode())

    parts.append(("--%s\r\nContent-Disposition: form-data; name=\"audio_sample\"; "
                  "filename=\"%s\"\r\nContent-Type: audio/wav\r\n\r\n"
                  % (b, os.path.basename(REF_WAV))).encode())
    parts.append(wav)
    parts.append(b"\r\n")
    field("name", VOICE)
    field("ref_text", REF_TEXT)
    field("consent", CONSENT)
    parts.append(("--%s--\r\n" % b).encode())
    body = b"".join(parts)
    c = conn_for(url)
    c.request("POST", "/v1/audio/voices", body=body,
              headers={"Content-Type": "multipart/form-data; boundary=%s" % b,
                       "Content-Length": str(len(body))})
    r = c.getresponse()
    data = r.read()
    c.close()
    return r.status, data.decode("utf-8", "replace")[:800]


def speak(url, text, model, stream):
    body = {"model": model, "input": text, "voice": VOICE}
    if stream:
        body.update(stream=True, stream_format="audio", response_format="pcm")
    else:
        body.update(response_format="wav")
    c = conn_for(url)
    t0 = time.monotonic()
    c.request("POST", "/v1/audio/speech", body=json.dumps(body).encode(),
              headers={"Content-Type": "application/json"})
    r = c.getresponse()
    if r.status != 200:
        d = r.read().decode("utf-8", "replace")[:1500]
        c.close()
        raise RuntimeError("HTTP %d %s: %s" % (r.status, r.reason, d))
    chunks = []
    buf = []
    while True:
        b = r.read1(1 << 16)
        if not b:
            break
        chunks.append((time.monotonic() - t0, len(b)))
        buf.append(b)
    c.close()
    return b"".join(buf), chunks, time.monotonic() - t0


def write_wav(path, pcm, rate):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8010")
    ap.add_argument("--model", default="fishaudio/s2-pro")
    a = ap.parse_args()

    out = {"when": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "url": a.url,
           "model": a.model, "ref_wav": REF_WAV, "ref_txt": REF_TXT, "voice": VOICE}
    os.makedirs(os.path.join(HERE, "samples"), exist_ok=True)

    st, msg = upload_voice(a.url)
    out["upload_voice"] = {"status": st, "body": msg}
    print("upload voice -> %d %s" % (st, msg))
    if st != 200:
        json.dump(out, open(os.path.join(HERE, "smoke.json"), "w"), indent=2)
        return 1

    # native rate, from the engine's own WAV header
    t0 = time.monotonic()
    wav, _, _ = speak(a.url, "Reference check.", a.model, stream=False)
    with wave.open(__import__("io").BytesIO(wav), "rb") as w:
        rate = w.getframerate()
        nch, sw = w.getnchannels(), w.getsampwidth()
    out["native_rate"] = rate
    out["nonstreaming"] = {"channels": nch, "sample_width": sw,
                           "wall_s": round(time.monotonic() - t0, 3),
                           "bytes": len(wav)}
    print("native rate %d Hz, %d ch, %d-byte samples (non-streaming WAV header)"
          % (rate, nch, sw))

    # warm the streaming path once (RRRobot records a one-time Triton JIT)
    t0 = time.monotonic()
    pcm, ch, wall = speak(a.url, "Warming up.", a.model, stream=True)
    out["warmup"] = {"wall_s": round(wall, 3), "bytes": len(pcm),
                     "chunks": len(ch),
                     "ttfa_s": round(ch[0][0], 3) if ch else None}
    print("warm-up: %.3f s, %d chunks, %d B, ttfa %.3f s"
          % (wall, len(ch), len(pcm), ch[0][0] if ch else -1))

    out["items"] = []
    for slug, text in SENTENCES:
        pcm, ch, wall = speak(a.url, text, a.model, stream=True)
        dur = len(pcm) / (rate * 2.0)
        path = os.path.join(HERE, "samples", "%s.wav" % slug)
        write_wav(path, pcm, rate)
        rec = {
            "slug": slug, "text": text, "wav": os.path.relpath(path, REPO),
            "ttfa_s": round(ch[0][0], 4) if ch else None,
            "wall_s": round(wall, 4),
            "audio_s": round(dur, 4),
            "rtf": round(wall / dur, 3) if dur else None,
            "chunks": len(ch),
            "chunk_bytes": [n for _, n in ch],
            "chunk_ms_of_audio": [round(n / (rate * 2.0) * 1000, 1) for _, n in ch],
            "chunk_arrival_s": [round(t, 4) for t, _ in ch],
            "bytes": len(pcm),
        }
        out["items"].append(rec)
        print("%-12s ttfa %6.3f s  wall %6.3f s  audio %6.3f s  rtf %5.2fx  "
              "chunks %3d  first chunk %d B (%.0f ms)"
              % (slug, rec["ttfa_s"] or -1, wall, dur, rec["rtf"] or -1,
                 len(ch), ch[0][1] if ch else -1,
                 (ch[0][1] / (rate * 2.0) * 1000) if ch else -1))

    json.dump(out, open(os.path.join(HERE, "smoke.json"), "w"), indent=2)
    print("wrote %s and samples/*.wav" % os.path.join(HERE, "smoke.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
