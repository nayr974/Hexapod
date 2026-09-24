#!/usr/bin/env python3
"""Task 92 A.1: twelve clauses at chunk_size 4, 8 and 16 on the TTS stand-in.

Stand-in only, 127.0.0.1:8014, task 78's image and weights. The live TTS on
:8013 is never opened. Same seed (1234) and the image's context_frames (25) in
all three arms; only chunk_size differs, which is set in the stand-in's own
voices.json before each arm's container starts.

Per render it records first byte, every chunk's arrival, total ms, audio
seconds, and the CUMULATIVE BUFFER MINIMUM against real time -- results 78's
instrument, and the one that matters here: the least the buffer would ever
hold if playback started the instant the first byte arrived.
"""
import hashlib, json, pathlib, struct, subprocess, sys, time, urllib.request

REPO = "/home/ryan/repos/Hexapod"
IMAGE = "faster-qwen3-tts-dgx-spark:local-u026"
URL = "http://127.0.0.1:8014/v1/audio/speech"
OUT = pathlib.Path.home() / "bench-archive/92"
IDX = pathlib.Path(REPO) / "bench/92/gx10-2"
SR = 24000          # the TTS stream's rate (results 78: openai_server.py:74)
CHUNKS = (4, 8, 16)


def sh(c):
    return subprocess.run(c, shell=True, capture_output=True, text=True)


def snapshot():
    base = pathlib.Path("/home/ryan/.cache/huggingface/hub/"
                        "models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots")
    return ("/hf/hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/"
            + sorted(p.name for p in base.iterdir())[0])


def start(chunk_size):
    cfgp = pathlib.Path(REPO) / "deploy/tts-standin/voices.json"
    cfg = json.loads(cfgp.read_text())
    cfg["ref_voice"]["chunk_size"] = chunk_size
    cfgp.write_text(json.dumps(cfg, indent=2) + "\n")
    sh("/usr/bin/docker rm -f qwen3-tts-standin")
    cmd = (f"/usr/bin/docker run -d --rm --name qwen3-tts-standin "
           f"--device nvidia.com/gpu=all -p 127.0.0.1:8014:8000 "
           f"-e HOME=/tmp -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 "
           f"-e TTS_LOCK_MODE=whole -e TTS_T78_STAMPS=1 "
           f"-v /home/ryan/.cache/huggingface:/hf:ro "
           f"-v {REPO}/deploy/tts-standin:/voices:ro "
           f"-v {REPO}/deploy/tts-standin:/config:rw "
           f"-v {REPO}/deploy/tts-standin/model_patched.py:"
           f"/app/faster_qwen3_tts/model.py:ro "
           f"{IMAGE} python3 /config/run_server.py --model {snapshot()} "
           f"--voices /config/voices.json --port 8000 --max-seq-len 4096")
    if sh(cmd).returncode:
        return False
    for _ in range(150):
        if not sh("/usr/bin/docker ps -q -f name=qwen3-tts-standin").stdout.strip():
            print("  container died; last log:")
            for l in sh("/usr/bin/docker logs qwen3-tts-standin 2>&1").stdout.splitlines()[-8:]:
                print("   ", l[:150])
            return False
        try:
            with urllib.request.urlopen("http://127.0.0.1:8014/health", timeout=3) as h:
                if h.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(4)
    return False


def wav(path, pcm):
    path.write_bytes(b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " +
                     struct.pack("<IHHIIHH", 16, 1, 1, SR, SR * 2, 2, 16) +
                     b"data" + struct.pack("<I", len(pcm)) + pcm)


def render(text):
    """Stream one clause, stamping every read. Returns timings and PCM."""
    req = urllib.request.Request(
        URL, data=json.dumps({"model": "tts-1", "input": text,
                              "voice": "ref_voice",
                              "response_format": "pcm"}).encode(),
        headers={"Content-Type": "application/json"})
    buf = bytearray()
    arrivals = []          # (ms since request, cumulative bytes)
    t0 = time.monotonic()
    first = None
    with urllib.request.urlopen(req, timeout=600) as r:
        while True:
            b = r.read(8192)
            if not b:
                break
            if first is None:
                first = (time.monotonic() - t0) * 1000
            buf += b
            arrivals.append(((time.monotonic() - t0) * 1000, len(buf)))
    total = (time.monotonic() - t0) * 1000
    return dict(first_byte_ms=round(first or -1, 1),
                total_ms=round(total, 1),
                bytes=len(buf),
                audio_s=round(len(buf) / 2 / SR, 3),
                arrivals=[(round(a, 1), n) for a, n in arrivals]), bytes(buf)


def buffer_minimum(arrivals, first_ms):
    """The least lead the buffer ever holds, if playback starts at first byte.

    At wall time t, audio delivered is bytes/2/SR seconds; audio consumed is
    (t - first)/1000 seconds. The lead is delivered minus consumed. Its
    MINIMUM over the render is what a speaker buffer would have to survive.
    Negative means the stream fell behind playback.
    """
    lead_min, at = None, None
    for ms, nbytes in arrivals:
        delivered = nbytes / 2 / SR
        consumed = max(0.0, (ms - first_ms) / 1000.0)
        lead = delivered - consumed
        if lead_min is None or lead < lead_min:
            lead_min, at = lead, ms
    return (round(lead_min, 3) if lead_min is not None else None,
            round(at, 1) if at is not None else None)


def late_chunks(arrivals, first_ms):
    """Chunks arriving after the moment their audio would have been wanted."""
    late = 0
    prev_bytes = 0
    for ms, nbytes in arrivals:
        want_at = first_ms + (prev_bytes / 2 / SR) * 1000.0
        if ms > want_at + 1e-6:
            late += 1
        prev_bytes = nbytes
    return late


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    sel = json.loads((IDX / "selection.json").read_text())
    out = {}
    print(f"  T={time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}  "
          f"{len(sel)} clauses x {len(CHUNKS)} chunk sizes")
    try:
        for cs in CHUNKS:
            print(f"\n  === chunk_size {cs} ===", flush=True)
            if not start(cs):
                print("  start failed"); return 1
            rows = []
            for r in sel:
                t, pcm = render(r["text"])
                lead, at = buffer_minimum(t["arrivals"], t["first_byte_ms"])
                t.update(i=r["i"], chars=r["chars"],
                         opening_class=r["opening_class"], chunk_size=cs,
                         buffer_min_s=lead, buffer_min_at_ms=at,
                         late_chunks=late_chunks(t["arrivals"], t["first_byte_ms"]),
                         n_arrivals=len(t["arrivals"]),
                         sha256=hashlib.sha256(pcm).hexdigest()[:16])
                wav(OUT / f"raw-i{r['i']:02d}-cs{cs:02d}.wav", pcm)
                rows.append(t)
                print(f"    i{r['i']:02d} {r['chars']:3d}ch  first {t['first_byte_ms']:7.1f}  "
                      f"audio {t['audio_s']:5.2f}s  arrivals {t['n_arrivals']:3d}  "
                      f"bufmin {lead:+.3f}s  late {t['late_chunks']}", flush=True)
            out[str(cs)] = rows
    finally:
        sh("/usr/bin/docker rm -f qwen3-tts-standin")
        print("\n  stand-in removed")
    (IDX / "A1-renders.json").write_text(json.dumps(out, indent=2) + "\n")
    print(f"  wrote {IDX/'A1-renders.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
