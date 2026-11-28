"""Brief 674: the second listen on the stand-in's clips.

Usage (venv python, for numpy): listen.py <scratch dir> <arm> [<arm> ...]
Route: bench/279/gx10-2/b1_latency.py's `post()` shape (reproduced below) -- production's multipart
shape to the second pass on 192.168.88.3:18804, one request at a time, as a
client only (that file's docstring: nothing is stopped, restarted or
reconfigured). The key is read by bench/82's non-executing parser, never
printed or put on an argv.

Per clip, two transcripts: `head` = the first 1.0 s from 100 ms before the
onset (clamped at 0), and `full` = the whole clip. Both resampled 24 -> 16 kHz
by FFT truncation. Appends to <scratch>/out/listen.jsonl.
"""
import urllib.error
import urllib.request
import json
import pathlib
import sys
import time
import wave

import numpy as np

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "bench/82/gx10-2"))
import secrets_read  # noqa: E402
# bench/279's loader of second_pass.py BY PATH no longer imports (the module
# gained `from .turn_end import ...`), so the package is imported normally
# (PYTHONPATH brain/src, the live venv) and 279's `post()` body
# (b1_latency.py:107-135) is reproduced field for field around production's _wav.
from brain.gateway_voice.second_pass import _wav  # noqa: E402

URL, MODEL = "http://192.168.88.3:18804/v1/audio/transcriptions", "parakeet-tdt"


def post(url, model, pcm, key, timeout_s):
    b = "----hexapod-second-pass"
    body = (f"--{b}\r\nContent-Disposition: form-data; "
            f"name=\"model\"\r\n\r\n{model}\r\n").encode()
    body += (f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; "
             f"filename=\"utterance.wav\"\r\nContent-Type: audio/wav\r\n\r\n").encode()
    body += _wav(pcm) + b"\r\n" + f"--{b}--\r\n".encode()
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={b}")
    req.add_header("Authorization", f"Bearer {key}")
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as r:
            return ((time.monotonic() - t0) * 1000, r.status,
                    str(json.loads(r.read().decode()).get("text") or ""), None)
    except (urllib.error.URLError, OSError, ValueError) as e:
        return (time.monotonic() - t0) * 1000, None, "", type(e).__name__


def to16k(x):
    n16 = len(x) * 2 // 3
    X = np.fft.rfft(x)[: n16 // 2 + 1]
    y = np.fft.irfft(X, n16) * (n16 / len(x))
    return np.clip(np.round(y), -32768, 32767).astype("<i2").tobytes()


def main():
    S = sys.argv[1]
    key = secrets_read.yaml_api_key()
    if not key:
        sys.exit("no key")
    rows = {(r["arm"], r["k"]): r for r in map(json.loads, open(f"{S}/out/rows.jsonl"))}
    with open(f"{S}/out/listen.jsonl", "a") as f:
        for arm in sys.argv[2:]:
            for k in range(10):
                with wave.open(f"{S}/wav/{arm}-{k}.wav") as w:
                    x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float64)
                on = rows[(arm, k)]["onset_ms"] or 0
                a = max(0, (on - 100) * 24)
                out = {"arm": arm, "k": k, "onset_ms": on}
                for name, seg in (("head", x[a:a + 24000]), ("full", x)):
                    ms, status, text, err = post(URL, MODEL, to16k(seg), key, 30.0)
                    out[name] = text
                    out[name + "_err"] = err
                    time.sleep(0.1)
                f.write(json.dumps(out) + "\n"); f.flush()
                print(arm, k, "|", out["head"], "|", out["full"], flush=True)


if __name__ == "__main__":
    main()
