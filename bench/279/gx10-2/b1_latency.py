"""Task 279 step 2: Granite Speech against the live Parakeet second pass,
interleaved from one client, in production's exact request shape.

**THE SHAPE IS IMPORTED, NOT RE-IMPLEMENTED.** `second_pass._wav` writes the
44-byte canonical PCM16 header the gateway sends, and `_post`'s multipart
body -- boundary `----hexapod-second-pass`, a `model` part, a `file` part
named `utterance.wav` with `Content-Type: audio/wav` -- is reproduced field
for field below. A re-implementation that differed by a header byte or a
boundary would measure a shape production never sends, and the question this
run answers is whether the stand-in can stand in.

**THE CONTROL IS INTERLEAVED AND ITS ORDER ALTERNATES.** Running all of one
engine and then all of the other measures the box's drift as if it were the
engines' difference. Back-to-back pairs remove the drift; alternating which
engine leads removes the advantage the second of a pair gets from a warm page
cache on the clip it just read.

**WHAT THIS RUN DOES NOT MEASURE.** Production's client is the brain on
gx10-1 dialling `10.0.0.45:18804` across the LAN; this client is on gx10-2
and dials `192.168.88.3:18804`. Both engines here are measured from the same
box, so the COMPARISON between them is clean, but neither number carries the
cross-box hop production pays. Every figure from this file is therefore a
LOWER BOUND on the latency the gateway sees, and the 250 ms deadline must be
read against it as such.

**THE LIVE PARAKEET IS THE ROBOT'S EAR.** It is dialled here as a client, at
production's own concurrency of one, which is a load it already serves on
every turn. Nothing here stops, restarts or reconfigures it.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import statistics
import sys
import time
import urllib.error
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "bench" / "82" / "gx10-2"))

import secrets_read  # noqa: E402


def _load_second_pass():
    """`brain.gateway_voice.second_pass` loaded BY PATH, not by package import.

    `import brain.gateway_voice.second_pass` runs the package `__init__`,
    which reaches `brain.context.tokenizer` and `import httpx` -- a
    dependency this measurement does not need and that is absent from the
    bare interpreter. The module itself imports nothing but the standard
    library, so loading the file directly gets production's `_wav` with none
    of the chain. Importing the package instead would have forced either a
    venv this file does not otherwise need or a hand-copied header, and the
    hand-copied header is the thing the docstring above refuses.
    """
    import importlib.util
    path = REPO / "brain/src/brain/gateway_voice/second_pass.py"
    spec = importlib.util.spec_from_file_location("hx_second_pass", path)
    mod = importlib.util.module_from_spec(spec)
    #: REGISTERED BEFORE EXECUTION, and not a formality. `@dataclass` on
    #: `SecondPassResult` resolves its annotations through
    #: `sys.modules[cls.__module__]`, so a module executed without being
    #: registered raises `AttributeError: 'NoneType' object has no attribute
    #: '__dict__'` from inside `dataclasses`, several frames from the cause.
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


second_pass = _load_second_pass()
_wav = second_pass._wav
DEADLINE_MS = second_pass.DEADLINE_MS

#: Production's literal. NOT the server's model id, which is
#: `parakeet-tdt-0.6b-v3.oss-align.q8_0` -- read from `/v1/models` on
#: 2026-10-24. The engine accepts the short name anyway, and this file sends
#: what the gateway sends rather than what the catalogue says.
PARAKEET_MODEL = "parakeet-tdt"
GRANITE_MODEL = "granite-speech-4.1-2b"

ENGINES = {
    "granite": ("http://127.0.0.1:18806/v1/audio/transcriptions", GRANITE_MODEL),
    "parakeet": ("http://192.168.88.3:18804/v1/audio/transcriptions", PARAKEET_MODEL),
}


def pcm_of(path: str) -> bytes:
    """The clip's samples, header stripped, so `_wav` re-writes production's.

    Asserted rather than assumed: a non-44-byte header, a rate that is not
    16000, or anything but mono PCM16 raises here instead of being measured.
    """
    import struct
    raw = pathlib.Path(path).read_bytes()
    if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise ValueError(f"{path}: not a RIFF/WAVE file")
    fmt, nch, rate, bits = struct.unpack("<HHI", raw[20:28])[0:2] + (
        struct.unpack("<I", raw[24:28])[0], struct.unpack("<H", raw[34:36])[0])
    if (fmt, nch, rate, bits) != (1, 1, 16000, 16):
        raise ValueError(f"{path}: want PCM16 mono 16000, got "
                         f"fmt={fmt} ch={nch} rate={rate} bits={bits}")
    if raw[36:40] != b"data":
        raise ValueError(f"{path}: header is not the canonical 44 bytes")
    return raw[44:]


def post(url: str, model: str, pcm: bytes, key: str, timeout_s: float):
    """One transcription, in the gateway's own multipart shape.

    Returns `(latency_ms, status, text, error)`. The key goes in a header and
    never on an argv, in a log line or into the returned record.
    """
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
            payload = r.read().decode()
            ms = (time.monotonic() - t0) * 1000.0
            return ms, r.status, str(json.loads(payload).get("text") or ""), None
    except urllib.error.HTTPError as e:
        return ((time.monotonic() - t0) * 1000.0, int(e.code), "",
                f"HTTPError {e.code}")
    except (urllib.error.URLError, OSError, ValueError,
            json.JSONDecodeError) as e:
        return ((time.monotonic() - t0) * 1000.0, None, "",
                f"{type(e).__name__}")


def pct(xs, p):
    if not xs:
        return None
    s = sorted(xs)
    #: Nearest-rank, the same convention results 103 stage 1(a) quoted its
    #: p50/p95/p99 under, so these numbers are comparable with that table.
    k = max(1, min(len(s), int(-(-p * len(s) // 100))))
    return s[k - 1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default=str(REPO / "bench/103/gx10-2/B4-index.json"))
    ap.add_argument("--repeats", type=int, default=10)
    ap.add_argument("--warmup", type=int, default=2)
    ap.add_argument("--timeout", type=float, default=30.0)
    ap.add_argument("--gap-ms", type=float, default=150.0)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    key = secrets_read.yaml_api_key()
    if not key:
        print("no api key from the yaml parser; refusing to run", file=sys.stderr)
        return 2
    clips = json.loads(pathlib.Path(a.index).read_text())
    pcm = {c["id"]: pcm_of(c["file"]) for c in clips}

    #: **THERE IS NO RNG AND THERE WAS NOT ONE BEFORE.** This file carried a
    #: `--seed` and a `random.Random(a.seed)` that nothing ever drew from --
    #: caught by ruff F841, after two runs had already been launched with
    #: different `--seed` values in the belief that they differed. They did
    #: not: the clip order is the index's, and the engine order alternates
    #: on a counter. Both runs executed the identical deterministic
    #: procedure, which is still a reproducibility check on the ENGINES and
    #: is not one on order sensitivity. The flag is removed rather than
    #: wired up, so that nobody reads a seed in the argv of an archived run
    #: and concludes the orders were shuffled.
    records = []
    #: WARM-UP IS RECORDED AND EXCLUDED, not discarded silently. A cold first
    #: call is a real number a reader may want; it is just not a p50.
    for name, (url, model) in ENGINES.items():
        for i in range(a.warmup):
            c = clips[i % len(clips)]
            ms, st, text, err = post(url, model, pcm[c["id"]], key, a.timeout)
            records.append(dict(phase="warmup", engine=name, clip=c["id"],
                                rep=i, latency_ms=round(ms, 2), status=st,
                                text=text, error=err,
                                duration_s=c["duration_s"]))
            print(f"  warmup {name:9s} {c['id']} {ms:8.1f} ms  status={st}",
                  file=sys.stderr)

    order_flip = 0
    for rep in range(a.repeats):
        for c in clips:
            names = list(ENGINES)
            if order_flip % 2:
                names.reverse()
            order_flip += 1
            for name in names:
                url, model = ENGINES[name]
                t_send = time.time()
                ms, st, text, err = post(url, model, pcm[c["id"]], key, a.timeout)
                records.append(dict(
                    phase="measure", engine=name, clip=c["id"], rep=rep,
                    t_send_unix=round(t_send, 3),
                    t_send_iso=time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                             time.gmtime(t_send)),
                    latency_ms=round(ms, 2), status=st, text=text, error=err,
                    duration_s=c["duration_s"], shape=c["shape"],
                    reference=c["text"], led=(name == names[0])))
                time.sleep(a.gap_ms / 1000.0)
        print(f"  rep {rep + 1}/{a.repeats} done", file=sys.stderr)

    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(records, indent=1) + "\n")

    print(f"\nwrote {len(records)} records to {out}\n")
    print(f"{'engine':10s} {'n':>4s} {'ok':>4s} {'p50':>8s} {'p95':>8s} "
          f"{'p99':>8s} {'max':>8s}   over 250 ms")
    for name in ENGINES:
        ok = [r["latency_ms"] for r in records
              if r["phase"] == "measure" and r["engine"] == name
              and r["status"] == 200]
        n = sum(1 for r in records
                if r["phase"] == "measure" and r["engine"] == name)
        over = sum(1 for v in ok if v > 250.0)
        print(f"{name:10s} {n:4d} {len(ok):4d} "
              f"{pct(ok, 50):8.1f} {pct(ok, 95):8.1f} {pct(ok, 99):8.1f} "
              f"{max(ok):8.1f}   {over}/{len(ok)}")
        print(f"{'':10s} mean {statistics.mean(ok):.1f} ms, "
              f"stdev {statistics.stdev(ok):.1f} ms" if len(ok) > 1 else "")
    return 0


if __name__ == "__main__":
    sys.exit(main())
