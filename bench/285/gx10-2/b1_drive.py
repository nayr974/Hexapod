"""Task 285 step 3: one turn through the gateway's OWN second pass, against
`stt-granite.service`, with nothing re-implemented.

**THIS IS NOT A RE-IMPLEMENTATION OF THE REQUEST, IT IS THE REQUEST.** Results
279's `b1_latency.py` reproduced `_post`'s multipart body field for field,
which was right then because the model name was a literal inside `_post` and
could not be steered. Task 285 made it a parameter, so this file calls
production's `transcribe()` itself: the deadline branch, the fail-open
branches, the `SecondPassResult` and the model field are the shipped code and
not a copy of it. CLAUDE.md: "before any window on the robot the production
entry point runs once against the target's shape".

**THE 401 IS ASSERTED BEFORE THE KEYED CALL.** An ASR engine on the LAN that
answers an unauthenticated request is the part a reader should doubt, so the
unkeyed probe runs first and a 200 there aborts the run.

**THE KEY NEVER REACHES AN ARGV OR A RECORD.** It is read by
`bench/82/gx10-2/secrets_read.py`, a parser that does not execute the file,
and goes into an `Authorization` header. Nothing here prints it, and the JSON
this writes carries transcripts and latencies only.

**NOTHING HERE TOUCHES THE LIVE PATH.** The brain on gx10-1 is not dialled,
not restarted and not reconfigured; `stt-second-pass.service` on :18804 keeps
serving the robot throughout and is only ever read as a control.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "bench" / "82" / "gx10-2"))

import secrets_read  # noqa: E402


def load_second_pass():
    """`second_pass` loaded BY PATH, with the worktree asserted.

    `import brain.gateway_voice.second_pass` runs the package `__init__`,
    which reaches `brain.context.tokenizer` and `httpx` -- dependencies this
    measurement does not need. The module itself imports nothing but the
    standard library. The loaded file's path is asserted to sit inside THIS
    tree, because a bench that silently measured the live tree's copy is the
    fault CLAUDE.md names for every worktree probe.
    """
    import importlib.util
    path = REPO / "brain/src/brain/gateway_voice/second_pass.py"
    spec = importlib.util.spec_from_file_location("hx_second_pass", path)
    mod = importlib.util.module_from_spec(spec)
    #: REGISTERED BEFORE EXECUTION: `@dataclass` resolves its annotations
    #: through `sys.modules[cls.__module__]`, and a module executed unregistered
    #: raises from inside `dataclasses`, several frames from the cause.
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    assert str(pathlib.Path(mod.__file__).resolve()).startswith(str(REPO)), (
        f"loaded {mod.__file__}, which is not under {REPO}")
    return mod


def pcm_of(path: str) -> bytes:
    """The clip's samples, header stripped, so `_wav` re-writes production's."""
    import struct
    raw = pathlib.Path(path).read_bytes()
    if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise ValueError(f"{path}: not a RIFF/WAVE file")
    fmt, nch = struct.unpack("<HH", raw[20:24])
    rate = struct.unpack("<I", raw[24:28])[0]
    bits = struct.unpack("<H", raw[34:36])[0]
    if (fmt, nch, rate, bits) != (1, 1, 16000, 16):
        raise ValueError(f"{path}: want PCM16 mono 16000, got "
                         f"fmt={fmt} ch={nch} rate={rate} bits={bits}")
    if raw[36:40] != b"data":
        raise ValueError(f"{path}: header is not the canonical 44 bytes")
    return raw[44:]


def http_code(url: str, key: str | None, timeout: float = 5.0):
    req = urllib.request.Request(url, method="GET")
    if key:
        req.add_header("Authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return int(e.code), ""
    except (urllib.error.URLError, OSError) as e:
        return None, f"{type(e).__name__}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://192.168.88.3:18806")
    ap.add_argument("--model", default="granite-speech-4.1-2b")
    ap.add_argument("--deadline-ms", type=float, default=1000.0)
    ap.add_argument("--index", default=str(REPO / "bench/103/gx10-2/B4-index.json"))
    ap.add_argument("--clip", default="n01")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    sp = load_second_pass()
    key = secrets_read.yaml_api_key()
    if not key:
        print("no api key from the yaml parser; refusing to run", file=sys.stderr)
        return 2

    models_url = f"{a.base}/v1/models"
    unkeyed, _ = http_code(models_url, None)
    print(f"unkeyed GET {models_url} -> {unkeyed}")
    if unkeyed != 401:
        print("FAILED: the engine must answer 401 unkeyed before any keyed "
              f"call; it answered {unkeyed}", file=sys.stderr)
        return 1
    keyed, body = http_code(models_url, key)
    print(f"keyed   GET {models_url} -> {keyed}")
    if keyed != 200:
        print(f"FAILED: keyed /v1/models answered {keyed}", file=sys.stderr)
        return 1
    served = [m["id"] for m in json.loads(body).get("data", [])]
    print(f"served model ids: {served}")

    clips = {c["id"]: c for c in json.loads(pathlib.Path(a.index).read_text())}
    clip = clips[a.clip]
    pcm = pcm_of(clip["file"])
    #: The STREAMING text the second pass is asked to improve on. Results 103
    #: B.1's own recorded streaming output for this clip would be ideal; what
    #: matters for step 3 is that `transcribe` is handed a non-empty final and
    #: a real utterance, which is production's shape.
    streaming = clip["text"]

    url = f"{a.base}/v1/audio/transcriptions"
    t0 = time.time()
    r = asyncio.run(sp.transcribe(
        pcm, streaming, url=url, api_key=key,
        deadline_ms=a.deadline_ms, model=a.model))
    rec = dict(
        t_unix=round(t0, 3),
        t_iso=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t0)),
        base=a.base, model_sent=a.model, deadline_ms=a.deadline_ms,
        clip=clip["id"], clip_duration_s=clip["duration_s"],
        unkeyed_status=unkeyed, keyed_status=keyed, served=served,
        source=r.source, latency_ms=r.latency_ms,
        streaming_chars=r.streaming_chars,
        second_pass_chars=r.second_pass_chars, differs=r.differs,
        http_status=r.http_status, model_on_result=r.model,
        reference=clip["text"], text=r.text,
    )
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec, indent=1) + "\n")
    print(json.dumps({k: v for k, v in rec.items() if k != "text"}, indent=1))
    print(f"\ntranscript: {r.text!r}")
    print(f"reference : {clip['text']!r}")
    print(f"\nwrote {out}")
    return 0 if r.source == sp.SOURCE_SECOND_PASS else 1


if __name__ == "__main__":
    sys.exit(main())
