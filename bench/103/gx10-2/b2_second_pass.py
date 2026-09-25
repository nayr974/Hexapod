#!/usr/bin/env python3
"""Task 103 B.2: the committed utterance re-transcribed by Parakeet TDT 0.6b v3.

WER of the streaming final (nemotron q8_0, the live model) against WER of the
second pass, per shape, with the second pass's added wall-clock per utterance
measured on a WARM model (the server is already up and has served one request).
The cost is stated in ms per turn beside the gain, as the brief asks.
"""
import json, pathlib, statistics, sys, time, urllib.request, re
sys.path.insert(0, "/home/ryan/repos/Hexapod/bench/82/gx10-2")
from secrets_read import env_value, yaml_api_key

IDX = pathlib.Path("/home/ryan/repos/Hexapod/bench/103/gx10-2")
URL = "http://127.0.0.1:18803/v1/audio/transcriptions"


def toks(s):
    return [w for w in re.sub(r"[^a-z0-9' ]", " ", s.lower()).split() if w]


def wer(ref, hyp):
    r, h = toks(ref), toks(hyp)
    if not r:
        return None
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = d[j]
            d[j] = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev = cur
    return d[len(h)] / len(r)


def transcribe(path, key):
    data = open(path, "rb").read()
    b = "----b2"; body = b""
    body += f"--{b}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\nparakeet-tdt\r\n".encode()
    body += (f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.wav\"\r\n"
             f"Content-Type: audio/wav\r\n\r\n").encode() + data + b"\r\n"
    body += f"--{b}--\r\n".encode()
    req = urllib.request.Request(URL, data=body, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={b}")
    req.add_header("Authorization", f"Bearer {key}")
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=120) as r:
        out = json.loads(r.read().decode())
    return out.get("text", ""), (time.monotonic() - t0) * 1000.0


def main():
    key = env_value("BRAIN_VOICE_STT_KEY") or env_value("STT_API_KEY") or yaml_api_key()
    stream = {r["id"]: r for r in json.loads((IDX / "B3-rc2-rows.json").read_text())}
    rows = json.loads((IDX / "B4-index.json").read_text())
    transcribe(rows[0]["file"], key)          # warm the model; discarded
    out = []
    print(f"  {'id':5s} {'shape':6s} {'WER stream':>10s} {'WER 2nd':>8s} {'2nd ms':>7s}  second-pass text")
    for row in rows:
        txt, ms = transcribe(row["file"], key)
        w2 = wer(row["text"], txt)
        w1 = stream[row["id"]]["wer_off"]
        out.append(dict(id=row["id"], shape=row["shape"], ref=row["text"],
                        stream=stream[row["id"]]["off"], second=txt,
                        wer_stream=w1, wer_second=round(w2, 4), ms=round(ms, 1)))
        mark = "  <-- BETTER" if w2 < w1 else ("  <-- WORSE" if w2 > w1 else "")
        print(f"  {row['id']:5s} {row['shape']:6s} {w1:10.3f} {w2:8.3f} {ms:7.0f}  {txt[:44]!r}{mark}")
    (IDX / "B2-second-pass.json").write_text(json.dumps(out, indent=2) + "\n")
    for shape in ("names", "homo", "cut"):
        g = [r for r in out if r["shape"] == shape]
        if g:
            print(f"\n  {shape:6s} n={len(g)}  WER stream "
                  f"{statistics.mean(r['wer_stream'] for r in g):.3f} -> second "
                  f"{statistics.mean(r['wer_second'] for r in g):.3f}   "
                  f"better {sum(r['wer_second'] < r['wer_stream'] for r in g)}/{len(g)}")
    ms = [r["ms"] for r in out]
    print(f"\n  second pass cost, warm: mean {statistics.mean(ms):.0f} ms  "
          f"median {statistics.median(ms):.0f} ms  min {min(ms):.0f}  max {max(ms):.0f}")
    print(f"  overall WER  stream {statistics.mean(r['wer_stream'] for r in out):.3f}"
          f"  second {statistics.mean(r['wer_second'] for r in out):.3f}")

main()
