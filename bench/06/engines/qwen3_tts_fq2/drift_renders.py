#!/usr/bin/env python3
"""Task 06 Part B step 2: item 31 three times at one seed, once at another.

Same procedure as task 05's fifth engine (`bench/05/runs/drift/qwen3_tts_fq/
README.md`), on the locally built image, **with `instruct` on** — manifest item
31 is `kind=emotive`, tag `very affectionate`, so the instruct path is the one
under test.

The seed is per *voice*, not per request: `POST /voice-seed` rewrites
`voices.json` under a lock and the server hot-reloads it on mtime. So "the same
seed three times" is three requests with the file unchanged.

Stdlib only. Writes seedA-{1,2,3}.wav, seedB-1.wav and renders.json into
bench/06/runs/drift/qwen3_tts_fq2/.

    python3 bench/06/engines/qwen3_tts_fq2/drift_renders.py [--no-instruct]
"""
import csv
import hashlib
import json
import os
import struct
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))
OUT = os.path.join(REPO, "bench", "06", "runs", "drift", "qwen3_tts_fq2")
MANIFEST = os.path.join(REPO, "bench", "05", "text", "manifest.tsv")
URL = os.environ.get("URL", "http://127.0.0.1:8013")
VOICE = "ref_voice"
SEED_A, SEED_B = 1234, 4321
RATE = 24000

sys.path.insert(0, os.path.join(REPO, "bench", "06"))
from adapters.qwen3_tts import TAG_INSTRUCTIONS          # noqa: E402


def post(path, obj):
    req = urllib.request.Request(
        URL + path, data=json.dumps(obj).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.status, r.read()


def set_seed(seed):
    st, body = post("/voice-seed", {"voice": VOICE, "seed": seed})
    print("  POST /voice-seed %r -> %s %s" % (seed, st, body.decode()))
    time.sleep(1.5)          # let the server notice the mtime change


def rewrite_wav(raw):
    """The server streams a RIFF header with 0xFFFFFFFF placeholders because it
    does not know the length. Return (pcm, a playable wav) over the same bytes."""
    assert raw[:4] == b"RIFF" and raw[8:12] == b"WAVE", raw[:16]
    pcm = raw[44:]
    hdr = (b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " +
           struct.pack("<IHHIIHH", 16, 1, 1, RATE, RATE * 2, 2, 16) +
           b"data" + struct.pack("<I", len(pcm)))
    return pcm, hdr + pcm


def main():
    use_instruct = "--no-instruct" not in sys.argv
    os.makedirs(OUT, exist_ok=True)

    rows = list(csv.DictReader(open(MANIFEST, encoding="utf-8"), delimiter="\t"))
    item = [r for r in rows if r["id"] == "31"][0]
    text = item["text_plain"]
    tag = item["tags"]
    instruct = TAG_INSTRUCTIONS[tag] if use_instruct else None
    print("item 31 kind=%s tag=%r instruct=%r" % (item["kind"], tag, instruct))
    print("text: %s" % text)

    plan = [("seedA-1", SEED_A, True), ("seedA-2", SEED_A, False),
            ("seedA-3", SEED_A, False), ("seedB-1", SEED_B, True)]
    out = {"url": URL, "voice": VOICE, "item": item, "instruct": instruct,
           "seed_a": SEED_A, "seed_b": SEED_B, "renders": []}
    for name, seed, set_it in plan:
        if set_it:
            set_seed(seed)
        body = {"model": "tts-1", "input": text, "voice": VOICE,
                "response_format": "wav"}
        if instruct:
            body["instruct"] = instruct
        t0 = time.monotonic()
        st, raw = post("/v1/audio/speech", body)
        wall = time.monotonic() - t0
        assert st == 200, (st, raw[:400])
        pcm, wav = rewrite_wav(raw)
        p = os.path.join(OUT, name + ".wav")
        open(p, "wb").write(wav)
        rec = {"name": name, "seed": seed, "wall_s": round(wall, 3),
               "http_bytes": len(raw), "pcm_bytes": len(pcm),
               "audio_s": round(len(pcm) / float(2 * RATE), 3),
               "sha256_http_response": hashlib.sha256(raw).hexdigest(),
               "sha256_pcm": hashlib.sha256(pcm).hexdigest(),
               "sha256_rewritten_wav": hashlib.sha256(wav).hexdigest(),
               "request_body": body}
        out["renders"].append(rec)
        print("  %-8s seed=%-5d %7d B http  %7d B pcm  %6.3f s audio  "
              "%5.2f s wall  pcm %s" %
              (name, seed, len(raw), len(pcm), rec["audio_s"], wall,
               rec["sha256_pcm"][:16]))

    # clear the seed again so voices.json is back in the pass's state
    st, body = post("/voice-seed", {"voice": VOICE, "seed": None})
    print("  POST /voice-seed null -> %s %s" % (st, body.decode()))

    r = {x["name"]: x for x in out["renders"]}
    ident = {}
    for a, b in (("seedA-1", "seedA-2"), ("seedA-1", "seedA-3"),
                 ("seedA-2", "seedA-3"), ("seedA-1", "seedB-1")):
        ident["%s==%s http" % (a, b)] = (r[a]["sha256_http_response"]
                                         == r[b]["sha256_http_response"])
        ident["%s==%s pcm" % (a, b)] = r[a]["sha256_pcm"] == r[b]["sha256_pcm"]
    out["byte_identity"] = ident
    for k, v in ident.items():
        print("  %-28s : %s" % (k, v))
    json.dump(out, open(os.path.join(OUT, "renders.json"), "w"), indent=2)
    print("wrote %s" % os.path.join(OUT, "renders.json"))


if __name__ == "__main__":
    main()
