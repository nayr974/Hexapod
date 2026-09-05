#!/usr/bin/env python3
"""One-request probe against a running CosyVoice 3 server (serve.sh, :8011).

Uses bench/05/adapters/cosyvoice.py so the probe exercises exactly the request
shape the harness will. Prints chunk arrival times, TTFA, RTF and the native
rate, and writes the assembled WAV.

  python3 probe.py --text "..." [--tags "super happy,laughing"] [--out x.wav]
"""
import argparse
import os
import sys
import time
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))

from adapters import cosyvoice as cv          # noqa: E402
from adapters import base                     # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=cv.DEFAULT_URL)
    ap.add_argument("--text", required=True, help="manifest text_tagged form")
    ap.add_argument("--tags", default="")
    ap.add_argument("--out", default=None)
    ap.add_argument("--no-warmup", action="store_true")
    ap.add_argument("--no-upload", action="store_true")
    a = ap.parse_args()

    ad = cv.build(url=a.url, warmup=not a.no_warmup, upload=not a.no_upload)
    t0 = time.monotonic()
    info = ad.load()
    print("load_s      : %.3f" % (time.monotonic() - t0))
    print("load info   : %s" % info)

    tm = ad.tag_map(a.tags)
    mapped = ad.map_text(a.text, None)
    print("tags        : %r" % a.tags)
    print("instruct    : %r" % tm.get("instruct"))
    print("applied     : %s" % tm.get("applied"))
    print("input sent  : %r" % mapped)

    ad.open({"tags": a.tags})
    t_send = time.monotonic()
    ad.feed_text(mapped, True)

    pcm = bytearray()
    first = None
    chunks = []
    done = False
    deadline = t_send + 180.0
    while not done and time.monotonic() < deadline:
        for e in ad.events():
            if e["type"] == "audio":
                w = e["wall_s"] - t_send
                if first is None:
                    first = w
                chunks.append((w, len(e["pcm"]),
                               len(e["pcm"]) / (2.0 * e["sample_rate"]),
                               "silence" if "adapter_silence_ms" in e else "engine"))
                pcm.extend(e["pcm"])
            elif e["type"] == "done":
                done = True
        time.sleep(0.005)
    total = time.monotonic() - t_send
    ad.close()

    rate = ad.native_rate
    audio_s = len(pcm) / (2.0 * rate)
    print("native rate : %d Hz" % rate)
    print("chunks      : %d" % len(chunks))
    for i, (w, n, d, kind) in enumerate(chunks):
        print("  [%2d] t=%7.3f s  %7d B  %6.3f s audio  %s" % (i, w, n, d, kind))
    if chunks:
        gaps = [chunks[i][0] - chunks[i - 1][0] for i in range(1, len(chunks))]
        print("chunk dt    : min %.3f  median %.3f  max %.3f"
              % (min(gaps) if gaps else 0.0,
                 sorted(gaps)[len(gaps) // 2] if gaps else 0.0,
                 max(gaps) if gaps else 0.0))
    print("TTFA        : %s" % ("%.3f s" % first if first is not None else "NO AUDIO"))
    print("audio       : %.3f s" % audio_s)
    print("wall        : %.3f s" % total)
    print("RTF         : %s" % ("%.3f" % (total / audio_s) if audio_s else "n/a"))
    print("done event  : %s" % done)

    if a.out and pcm:
        with wave.open(a.out, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(bytes(pcm))
        print("wrote       : %s" % a.out)
    ad.shutdown()


if __name__ == "__main__":
    main()
