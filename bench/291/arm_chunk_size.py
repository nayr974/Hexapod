#!/usr/bin/env python3
"""291 step 2: the interleaved `chunk_size` arm against the LIVE TTS service.

WHY AN ARM AT ALL. Step 2 asks for the first-chunk latency and the per-clause
underrun count before and after, over real clauses. The before window exists
(the container's whole life, 639 real clauses, all `steps=8`); the after window
cannot: the robot has spoken no clause since 2026-10-29T04:30:10Z and Ryan talks
to it only when directed to test, so a reading taken after the change would have
no subject. This arm supplies the comparison the revert gate needs -- "any
clause underruns that did not before" -- on clauses whose TEXT is held fixed
across the two sizes, which the real windows could never do.

INTERLEAVED, because n is under 40 (CLAUDE.md): the two sizes alternate clause
by clause inside each round, and the leading size swaps every round, so neither
arm owns a stretch of the box's time. `chunk_size` is per voice in the live
`voices.json` and hot-reloaded on mtime per request, so the flip is the write.

THE LIVE SERVICE, NOT A STAND-IN: a stand-in's container START costs the live
voice +145 ms a clause (invariants, task 78). These are ordinary requests on the
production route and shape (`POST /v1/audio/speech`, `response_format: pcm`,
`Authorization: Bearer`), to the address the robot uses.

THE KEY IS NEVER PRINTED and never reaches an argv: a non-executing parser reads
one name out of the unit's env file.

Usage: arm_chunk_size.py <rounds> <final_chunk_size> [outdir]
"""
import json
import pathlib
import sys
import time
import urllib.request

#: The unit's two `EnvironmentFiles`, in the unit's own order; the key lives
#: in whichever has it and is read out of neither by eye.
ENVS = (pathlib.Path("/home/ryan/repos/Hexapod/deploy/gx10-2/box.env"),
        pathlib.Path.home() / ".config/hexapod/speech-box.env")
VOICES = pathlib.Path("/home/ryan/.local/state/hexapod/tts-voices/voices.json")
URL = "http://192.168.88.3:8013"
CLAUSES = pathlib.Path("/home/ryan/build/wt-269/bench/291/clauses.txt")
VOICE = "ref_voice"


def api_key():
    """One name out of the env file, by a parser that executes nothing."""
    for env in ENVS:
        if not env.exists():
            continue
        for line in env.read_text().splitlines():
            line = line.strip()
            if line.startswith("TTS_API_KEY="):
                value = line.split("=", 1)[1].strip().strip('"').strip("'")
                if value:
                    return value
    return ""


def set_chunk_size(n):
    """Rewrite the live voice's chunk_size. Read, close, modify, write."""
    cfg = json.loads(VOICES.read_text())
    cfg[VOICE]["chunk_size"] = n
    VOICES.write_text(json.dumps(cfg, indent=2) + "\n")
    back = json.loads(VOICES.read_text())[VOICE]["chunk_size"]
    assert back == n, f"voices.json holds {back}, not {n}"
    return back


def speak(text, key):
    body = json.dumps({"model": "tts-1", "input": text, "voice": VOICE,
                       "response_format": "pcm"}).encode()
    req = urllib.request.Request(
        f"{URL}/v1/audio/speech", data=body, method="POST",
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {key}"})
    t0 = time.perf_counter()
    first = None
    nbytes = 0
    with urllib.request.urlopen(req, timeout=180) as r:
        while True:
            b = r.read(8192)
            if not b:
                break
            if first is None:
                first = time.perf_counter()
            nbytes += len(b)
    return {"client_first_byte_ms": round((first - t0) * 1000, 1),
            "client_last_byte_ms": round((time.perf_counter() - t0) * 1000, 1),
            "pcm_bytes": nbytes}


def main():
    rounds = int(sys.argv[1])
    final = int(sys.argv[2])
    out = pathlib.Path(sys.argv[3] if len(sys.argv) > 3
                       else "/home/ryan/bench-archive/291")
    key = api_key()
    if not key:
        print("NO KEY in the env file; refusing to drive a keyed service")
        return 2
    with urllib.request.urlopen(f"{URL}/health", timeout=10) as h:
        print(f"health {h.status} at {URL}")
    clauses = [c for c in CLAUSES.read_text().splitlines() if c.strip()]
    print(f"{len(clauses)} clauses, {rounds} rounds, interleaved 4/8")
    rows = []
    try:
        for rnd in range(rounds):
            order = (4, 8) if rnd % 2 == 0 else (8, 4)
            for i, c in enumerate(clauses):
                for cs in order:
                    set_chunk_size(cs)
                    t_req = time.time()
                    cli = speak(c, key)
                    rows.append({"round": rnd, "i": i, "chunk_size": cs,
                                 "chars": len(c), "req_epoch": t_req, **cli})
                    print(f"  r{rnd} {i + 1:>2}/{len(clauses)} cs={cs} "
                          f"first {cli['client_first_byte_ms']:>7} ms "
                          f"{cli['pcm_bytes']} B", flush=True)
    finally:
        held = set_chunk_size(final)
        print(f"voices.json left at chunk_size={held}")
        p = out / "arm-client-rows.json"
        p.write_text(json.dumps(rows, indent=1) + "\n")
        print(f"{len(rows)} rows -> {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
